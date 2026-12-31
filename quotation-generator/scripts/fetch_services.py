#!/usr/bin/env python3
"""Fetch and normalize ShanhaiMap service data from the aiCode API.

Uses markdownify for robust HTML-to-Markdown conversion (replaces the
hand-written regex converter), and outputs structured JSON on failure
so the Agent can handle errors gracefully.

Usage:
  python3 scripts/fetch_services.py '交通影响分析-2072516766550704130' '儿童玩具-SNI认证-2072304344749555713'
"""
import argparse
import html
import json
import re
import sys
import urllib.parse
import urllib.request
import urllib.error
import time
from collections import Counter
from pathlib import Path

if __package__:
    from .query_source import metadata, read_query, checked_path
else:
    from query_source import metadata, read_query, checked_path


ENDPOINT = "https://server.shanhaimap.com/apis/jeecg-app/app/product/aiCode/resolve"
MAX_RETRIES = 3
MAX_AI_CODES_PER_REQUEST = 20
TIMEOUT_SECONDS = 15
AI_CODE_PATTERN = re.compile(r'^.+-\d{19}$')
PURE_CODE_PATTERN = re.compile(r'^\d{19}$')


# ====== HTML-to-Markdown converter (using markdownify) ======

def html_to_markdown(raw_html):
    """Convert HTML content to Markdown using markdownify library.

    Falls back to a simple regex-based cleaner if markdownify is unavailable.
    markdownify handles: headings, bold/italic, lists (with nesting),
    tables, paragraphs, line breaks, and all common HTML elements reliably.
    """
    if not raw_html:
        return ""

    # Fast path: if no HTML tags, just normalize whitespace
    if not re.search(r'<[^>]+>', raw_html):
        text = html.unescape(raw_html).replace('\xa0', ' ')
        text = re.sub(r'[ \t]+', ' ', text)
        text = re.sub(r'\n{3,}', '\n\n', text).strip()
        return text

    try:
        from markdownify import markdownify as md
        # Use markdownify with options that preserve semantic structure:
        # - Convert headings, bold, italic, lists, tables
        # - Strip tags that don't have Markdown equivalents
        result = md(
            raw_html,
            heading_style='ATX',          # # style headings
            bullets='-',                   # - for unordered lists
            strong_em_symbol='**',         # **bold**, *italic*
            strip=['img', 'script', 'style'],  # strip non-content tags
            newline_style='BACKSLASH',     # line breaks within cells
            code_language='',              # no language hint for code blocks
        )
        # Normalize whitespace: remove excessive blank lines
        result = re.sub(r'\n{3,}', '\n\n', result)
        # Remove trailing whitespace on each line
        result = '\n'.join(line.rstrip() for line in result.split('\n'))
        return result.strip()

    except ImportError:
        # Fallback: simple regex-based cleaner (no external dependency)
        print("⚠️  markdownify not available, using fallback HTML cleaner", file=sys.stderr)
        return _html_to_markdown_fallback(raw_html)


def _html_to_markdown_fallback(raw_html):
    """Fallback HTML-to-Markdown converter when markdownify is unavailable.

    Handles: headings, bold/italic, line breaks, paragraph breaks.
    Does NOT handle: nested lists, complex tables, strike/underline.
    """
    if not raw_html:
        return ""

    text = raw_html

    # Headings
    for level in range(1, 7):
        prefix = '#' * level
        text = re.sub(rf'</\s*h{level}\s*>', '\n\n', text, flags=re.I)
        text = re.sub(rf'<\s*h{level}\s*(?:[^>]*)?\s*>', f'\n{prefix} ', text, flags=re.I)

    # Bold: <strong>, <b> → **text**
    text = re.sub(r'<\s*(strong|b)\s*(?:[^>]*)?\s*>(.*?)</\s*(strong|b)\s*>',
                  r'**\2**', text, flags=re.I)

    # Italic: <em>, <i> → *text*
    text = re.sub(r'<\s*(em|i)\s*(?:[^>]*)?\s*>(.*?)</\s*(em|i)\s*>',
                  r'*\2*', text, flags=re.I)

    # <br> → newline
    text = re.sub(r'<\s*br\s*/?\s*>', '\n', text, flags=re.I)

    # <p>, <div>, <section> → paragraph break
    text = re.sub(r'</\s*(p|div|section)\s*>', '\n\n', text, flags=re.I)
    text = re.sub(r'<\s*(p|div|section)\s*(?:[^>]*)?\s*>', '', text, flags=re.I)

    # Strip all remaining tags
    text = re.sub(r'<[^>]+>', '', text)

    # Decode entities and normalize
    text = html.unescape(text).replace('\xa0', ' ')
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    return text


def clean_detail(value):
    """Clean HTML detail content, preserving semantic structure as Markdown."""
    text = value or ""
    if not re.search(r'<[^>]+>', text):
        text = html.unescape(text).replace('\xa0', ' ')
        text = re.sub(r'[ \t]+', ' ', text)
        text = re.sub(r'\n{3,}', '\n\n', text).strip()
        return text
    return html_to_markdown(text)


def parse_ai_code_arg(value):
    """Return the API aiCode exactly as provided, e.g. 服务名-19位编码."""
    raw = str(value).strip()
    if not raw:
        raise ValueError(f'Cannot parse aiCode from input: {value}. Expected non-empty 服务名-19位编码.')
    if PURE_CODE_PATTERN.fullmatch(raw):
        raise ValueError(f'不支持纯19位数字编码查询: {raw}. 请提供完整的 服务名-19位编码。')
    if not AI_CODE_PATTERN.fullmatch(raw):
        raise ValueError(f'Cannot parse aiCode from input: {value}. Expected 服务名-19位编码。')
    return raw


def parse_ai_codes(values):
    """Split comma-separated/independent args, validate, and de-duplicate in order."""
    parsed = []
    seen = set()
    for value in values:
        for part in str(value).split(','):
            ai_code = parse_ai_code_arg(part)
            if ai_code not in seen:
                seen.add(ai_code)
                parsed.append(ai_code)
    if not parsed:
        raise ValueError('至少需要提供一个 aiCode。')
    return parsed


class BatchError(Exception):
    def __init__(self, payload):
        self.payload = payload


def _request_services_once(ai_codes):
    """POST to the resolve endpoint with retry logic.

    Returns a dict with:
      - success: bool (True if any data was retrieved)
      - partial_failure: bool (True if some aiCodes failed)
      - services: list of normalized records
      - errors: list of error descriptions (if any failures)

    Raise BatchError on network failure so successful batches are retained.
    """
    body = json.dumps({"aiCodes": ",".join(ai_codes)}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        ENDPOINT,
        data=body,
        headers={"Content-Type": "application/json; charset=UTF-8"},
        method="POST",
    )

    last_error = None
    failure_message = "无法获取服务详情，请检查网络"
    error_type = "network_timeout"
    for attempt in range(1, MAX_RETRIES + 1):
        should_retry = True
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                payload = json.loads(response.read().decode("utf-8"))
                if payload.get("success") is False:
                    api_msg = payload.get("message") or "unknown error"
                    print(f"⚠️  API returned failure: {api_msg}", file=sys.stderr)
                return payload
        except urllib.error.HTTPError as exc:
            last_error = exc
            error_type = "http_error"
            failure_message = f"HTTP {exc.code} {exc.reason}"
            try:
                error_body = exc.read().decode('utf-8')
                api_error = json.loads(error_body)
                failure_message = api_error.get('message') or failure_message
            except Exception:
                pass
            print(f"⚠️  Request attempt {attempt}/{MAX_RETRIES} failed: HTTP {exc.code} {exc.reason}", file=sys.stderr)
            # 408/429 and server errors may recover. Other 4xx errors are
            # deterministic request failures and must not waste retries.
            should_retry = exc.code in (408, 429) or 500 <= exc.code <= 599
        except urllib.error.URLError as exc:
            last_error = exc
            reason = exc.reason if hasattr(exc, 'reason') else str(exc)
            print(f"⚠️  Request attempt {attempt}/{MAX_RETRIES} failed: {reason}", file=sys.stderr)
        except Exception as exc:
            last_error = exc
            print(f"⚠️  Request attempt {attempt}/{MAX_RETRIES} failed: {exc}", file=sys.stderr)

        if not should_retry:
            break
        # At most three total attempts, with 1s then 2s backoff.
        if attempt < MAX_RETRIES:
            time.sleep(2 ** (attempt - 1))

    # All retries exhausted — output structured error JSON for Agent consumption.
    # The upstream API itself does not provide an errors field; this is our
    # normalized wrapper so agents can surface the message consistently.
    error_output = {
        "success": False,
        "code": -1,
        "message": failure_message,
        "error_type": error_type,
        "last_error": str(last_error) if last_error else "unknown",
        "services": [],
        "errors": [{
            "aiCode": None,
            "message": failure_message,
        }],
    }
    raise BatchError(error_output)


def request_services(ai_codes, preserve=False):
    """Query all aiCodes in batches of at most 20 and merge API results."""
    batches = []
    for batch_index, start in enumerate(
            range(0, len(ai_codes), MAX_AI_CODES_PER_REQUEST), start=1):
        chunk = ai_codes[start:start + MAX_AI_CODES_PER_REQUEST]
        try:
            payload = _request_services_once(chunk)
        except BatchError as exc:
            if preserve and len(ai_codes) <= MAX_AI_CODES_PER_REQUEST:
                raise
            if len(ai_codes) <= MAX_AI_CODES_PER_REQUEST:
                json.dump(exc.payload, sys.stdout, ensure_ascii=False, indent=2)
                print()
                sys.exit(1)
            payload = exc.payload
        result = payload.get('result')
        if isinstance(result, dict) and isinstance(result.get('items'), list):
            batch_items = result['items']
        elif isinstance(result, dict):
            batch_items = [{
                'aiCode': result.get('aiCode'),
                'success': payload.get('success'),
                'message': payload.get('message'),
                'data': result,
            }]
        else:
            batch_items = []
        if payload.get('success') is not True:
            # Never promote records returned by a failed batch to valid cache entries.
            batch_items = []
        batches.append({
            'batch': batch_index,
            'requested_ai_codes': list(chunk),
            'success': payload.get('success'),
            'code': payload.get('code'),
            'message': payload.get('message'),
            'returned_ai_codes': [item.get('aiCode') for item in batch_items],
            '_items': batch_items,
        })

    items = []
    failure_messages = []
    first_failure_code = None
    for batch in batches:
        if batch['success'] is not True:
            failure_messages.append(
                f"batch {batch['batch']}: {batch['message'] or 'unknown error'}")
            if first_failure_code is None:
                first_failure_code = batch['code']
        items.extend(batch.pop('_items'))

    all_success = not failure_messages
    return {
        'success': all_success,
        'code': 200 if all_success else first_failure_code,
        'message': 'ok' if all_success else '; '.join(failure_messages),
        'result': {'items': items},
        'batch_results': batches,
    }


def iter_service_records(payload):
    result = payload.get("result")
    if isinstance(result, dict) and isinstance(result.get("items"), list):
        for item in result["items"]:
            data = item.get("data") or {}
            yield item.get("aiCode"), item.get("success"), item.get("message"), data
    elif isinstance(result, dict):
        yield result.get("aiCode"), payload.get("success"), payload.get("message"), result


def normalize_record(query_ai_code, ok, message, record, original_input=None):
    execute_unit = record.get("executeUnit") or {}
    usd_rate = record.get("rateToUsd")
    if usd_rate is None:
        usd_rate = record.get("usdRate")
    return {
        "原始输入": original_input,
        "查询aiCode": query_ai_code,
        "查询成功": ok,
        "查询消息": message,
        "服务名称": record.get("productName"),
        "服务编码": record.get("productCode"),
        "服务币种": record.get("currencyCode"),
        "服务价格": record.get("totalPrice"),
        "人民币兑换服务币种汇率": record.get("rateToCny"),
        "美元兑换服务币种汇率": usd_rate,
        "服务数量": execute_unit.get("quantity"),
        "服务单位": execute_unit.get("unitName"),
        "服务内容": clean_detail(record.get("detail")),
    }


def resume_records(path, requested):
    previous, _ = read_query(path, partial=True, fresh=True)
    if previous.get('success') is not False or not previous.get('partial_failure'):
        raise ValueError('仅可续查当前报价中部分失败的查询文件')
    rows = previous['services']
    counts = Counter(r.get('原始输入') for r in rows)
    kept = {}
    for r in rows:
        full = r.get('原始输入')
        if (full in requested and counts[full] == 1 and r.get('查询成功') is True
                and r.get('服务内容') and r.get('服务编码')
                and str(r.get('查询aiCode')) in (full, full.rsplit('-', 1)[1])):
            kept[full] = r
    return kept, previous['_query_meta']


def main():
    parser = argparse.ArgumentParser(description="Fetch and normalize ShanhaiMap service data.")
    parser.add_argument("ai_code", nargs="+", help="One or more values like 服务名-19位编码.")
    parser.add_argument('--resume', help='上次部分失败的查询文件，仍须传本单完整的目标编码列表')
    parser.add_argument('--allow-subset', action='store_true',
                        help='用户明确要求只保留部分项目时允许缩减续查清单')
    parser.add_argument('--workdir', help='将本次查询绑定到报价工作目录')
    args = parser.parse_args()

    try:
        parsed_ai_codes = parse_ai_codes(args.ai_code)
        meta = metadata()
        kept = {}
        meta['requested'] = parsed_ai_codes
        if args.workdir:
            directory = checked_path(Path(args.workdir) / 'queried_services.json').parent
            meta['workdir'] = str(directory)
        if args.resume:
            if not args.workdir or checked_path(args.resume).parent != directory:
                raise ValueError('续查必须指定 --workdir 且查询文件必须在本单目录')
            kept, old = resume_records(args.resume, parsed_ai_codes)
            if old.get('workdir') != str(directory):
                raise ValueError('续查文件未绑定本单目录')
            if not args.allow_subset and (len(parsed_ai_codes) < len(old.get('requested', ()))
                    or not set(old.get('retained_codes', ())).issubset(parsed_ai_codes)):
                raise ValueError('不得静默删减原报价服务，请补齐完整清单')
            if kept:
                meta['resumed_from'] = old['request_id']
                meta['fetched_at'] = old['fetched_at']  # oldest retained result wins
    except (ValueError, OSError) as exc:
        output = {
            "success": False,
            "code": -2,
            "message": str(exc),
            "services": [],
            "errors": [{"aiCode": None, "message": str(exc)}],
        }
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        print(f"❌ {exc}", file=sys.stderr)
        sys.exit(1)

    original_by_code = {}
    for parsed in parsed_ai_codes:
        original_by_code[parsed] = parsed
        suffix = parsed.rsplit('-', 1)[-1]
        original_by_code[suffix] = parsed
    missing = [c for c in parsed_ai_codes if c not in kept]
    if missing and kept:
        # Single-batch network errors must not discard the retained entries.
        try:
            payload = request_services(missing, preserve=True)
        except BatchError as exc:
            payload = exc.payload
    elif missing:
        payload = request_services(missing)
    else:
        payload = {'success': True, 'code': 200, 'message': 'ok'}

    # Check for partial failures
    services = [
        normalize_record(query_ai_code, ok, message, record, original_by_code.get(str(query_ai_code)))
        for query_ai_code, ok, message, record in iter_service_records(payload)
    ]

    services.extend(kept.values())
    order = {c: i for i, c in enumerate(parsed_ai_codes)}
    services.sort(key=lambda row: order.get(row.get('原始输入'), len(order)))
    for row in services:
        detail = row.get('服务内容') or ''
        if row.get('查询成功') and (not detail.strip() or detail.strip(' 。！.！*\n') == '点击对应规格查看业务完整详情'):
            row['查询成功'] = False
            row['查询消息'] = '服务详情为空或仅有引导语，请核对编码'
    failed_services = [s for s in services if s.get("查询成功") is not True]
    has_item_failure = bool(failed_services)
    top_level_failure = payload.get("success") is False
    no_services = not services
    requested_by_suffix = {code.rsplit('-', 1)[-1]: code for code in parsed_ai_codes}
    returned_suffixes = [str(s.get('查询aiCode')).rsplit('-', 1)[-1]
                         for s in services if s.get('查询aiCode') is not None]
    returned_counts = Counter(returned_suffixes)
    missing_ai_codes = [full for suffix, full in requested_by_suffix.items()
                        if returned_counts[suffix] == 0]
    unexpected_ai_codes = sorted({suffix for suffix in returned_counts
                                  if suffix not in requested_by_suffix})
    duplicate_ai_codes = sorted(suffix for suffix, count in returned_counts.items() if count > 1)
    coverage_failure = bool(missing_ai_codes or unexpected_ai_codes or duplicate_ai_codes)
    should_abort = top_level_failure or has_item_failure or no_services or coverage_failure
    errors = [
        {
            "aiCode": fs.get("查询aiCode"),
            "message": fs.get("查询消息") or "未知错误",
        }
        for fs in failed_services
    ]

    if failed_services:
        print(f"❌ {len(failed_services)}/{len(services)} 个服务查询失败，已中断报价单生成:", file=sys.stderr)
        for fs in failed_services:
            print(f"  - {fs.get('查询aiCode', '?')}: {fs.get('查询消息', '未知错误')}", file=sys.stderr)

    if no_services:
        no_services_message = payload.get("message") or "未查询到任何服务"
        print(f"❌ 未查询到任何服务，已中断报价单生成: {no_services_message}", file=sys.stderr)
        errors.append({"aiCode": None, "message": no_services_message})

    for ai_code in missing_ai_codes:
        errors.append({'aiCode': ai_code, 'message': 'API 未返回该 aiCode 的查询结果'})
    for ai_code in unexpected_ai_codes:
        errors.append({'aiCode': ai_code, 'message': 'API 返回了未请求的 aiCode'})
    for ai_code in duplicate_ai_codes:
        errors.append({'aiCode': ai_code, 'message': 'API 重复返回该 aiCode'})
    if coverage_failure:
        print('❌ aiCode 请求与返回结果不一致，已中断报价单生成', file=sys.stderr)

    meta['retained_codes'] = [r.get('原始输入') for r in services
                              if r.get('查询成功') is True and r.get('原始输入')]
    output = {
        "_query_meta": meta,
        "success": False if should_abort else payload.get("success"),
        "code": payload.get("code"),
        "message": payload.get("message") or ("未查询到任何服务" if no_services else None),
        "partial_failure": has_item_failure or coverage_failure,
        "services": services,
        "errors": errors,
        "batch_results": payload.get('batch_results', []),
    }
    json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
    print()

    if top_level_failure:
        api_message = payload.get("message") or "未知错误"
        print(f"❌ API message: {api_message}", file=sys.stderr)
        sys.exit(1)

    if has_item_failure or no_services or coverage_failure:
        sys.exit(1)


if __name__ == "__main__":
    main()
