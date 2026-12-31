"""Extractive service notes. Only use the matching query's basic information."""
import re

START = re.compile(r'^(?:基本|基础)信息\s*[:：]?\s*(.*)$')
END = re.compile(r'^(?:办理时间及流程|办理时间|办理流程|所需资料(?:及信息)?|所需材料|交付文件|服务完成后交付文件|费用包含|费用不包含|费用不含|付款方式|退款条款|售后服务|发票说明|服务费用)(?:\s*[:：].*)?$')
MONEY = re.compile(r'收费|收取|付费|加收|另收|费用|费率|免费|价格|报价|单价|定价|询价|金额|成本|款项|税率|押金|保证金|资本|资金|印尼盾|人民币|美元|新币|港币|泰铢|越南盾|马币|林吉特|欧元|元[/／]|[金务证理请续审工译官税本代运邮款询]费|[¥￥$€£]|\d\s*(?:万|亿|元|%)|\b(?:IDR|RMB|CNY|USD|SGD|MYR|VND|THB|Rp)\b', re.I)
RULE = re.compile(r'不能|不得|禁止|只限|仅限|有效期|到期|必须|至少|需要|须|前提|之前|不超过|仅适用|方可|才能|限于|超出')
NUMBER = re.compile(r'^(?:[（(][a-zA-Z0-9一二三四五六七八九十]+[)）]|\d+[、.](?!\d)|[a-zA-Z][.)]\s+)\s*')


def size(text):
    return len(text.strip())


def basic_lines(content):
    inside = False
    for line in (content or '').splitlines():
        line = re.sub(r'\s+', ' ', line.replace('\\', '').replace('*', '').strip())
        line = NUMBER.sub('', line.lstrip('#•- ').strip()).strip()
        if not inside:
            match = START.match(line)
            if not match:
                continue
            inside = True
            line = match[1]
        elif END.fullmatch(line):
            break
        if line:
            yield line


def sentences(text):
    for part in re.split(r'(?<=[。！？])|(?<=\.)\s+(?=[A-Z])', text):
        part = part.strip()
        if part:
            yield part if part.endswith(('。','！','？','；','.','!','?')) else part + '。'


def summarize(content, existing='', prefix=''):
    """Pick whole sentences by budget, retaining their source order."""
    lines = list(basic_lines(content))
    if not lines:
        return existing, ['未提取到基本信息，请复核原备注']
    if any('|' in line for line in lines):
        parsed = []
        header = None
        for line in lines:
            if '|' not in line:
                parsed.append(line)
                header = None
                continue
            cells = [v.strip() for v in line.strip('|').split('|')]
            if all(re.fullmatch(r':?-+:?', v) for v in cells):
                continue
            if header is None:
                header = cells
            elif len(cells) == len(header):
                parsed.append('，'.join(f'{k}：{v}' for k, v in zip(header, cells) if v))
            else:
                raise ValueError('基本信息表格列不一致，请逐项核对价格后用 manual 填写')
        lines = parsed
    # Retain short legacy specifications, including unit prices and scope.
    if not prefix and size(existing) < 150 and re.search(
            r'本次|本项|规格|每人|单价|区内|区外|适用于|[\d,]+\s*(?:平方米|印尼盾|元[/／])', existing):
        prefix = existing
    lead = list(sentences(prefix))
    if size(''.join(lead)) > 200:
        raise ValueError('规格说明超过200字，请缩短或使用 manual')
    if not lead:
        plain = ''.join(line if line.endswith(('：', ':')) else ''.join(sentences(line))
                        for line in lines)
        if plain and len(plain) <= 200:
            return plain, []
    parts = []
    heading = ''
    messages = []
    branch = ''
    for line in lines:
        if re.match(r'^(?:备注|注)[：:]', line):
            branch = heading = ''
        if line.endswith(('：', ':')):
            if re.search('区内|区外|地区|情形|情况下|若|如果|适用于', line):
                branch = line
            head, sep, tail = line.rpartition('，以下')
            if sep:
                parts.extend(sentences(head))
            heading = ('以下' + tail) if sep else line
            continue
        for s in sentences(line):
            if branch and heading:
                if not MONEY.search(s):
                    continue
                s = branch + (heading if heading != branch else '') + s
            elif heading and len(s) < 16 and not RULE.search(s) and not MONEY.search(s):
                if '资料' in heading or '如下' in heading:
                    continue
                s = heading + s
            if s.startswith(('然而', '但不同', '但具体', '但实际')) and parts:
                parts[-1] += s
                continue
            if s.startswith('备注：') and '每增加' in s and '每增加' in prefix:
                amounts = re.findall(r'[0-9][0-9,]*(?:[.]\d+)?\s*印尼盾', s)
                if amounts and all(a in prefix for a in amounts):
                    messages.append('同金额加收规则已按规格列出，请核对：' + s)
                    continue
            if s not in parts and not any(re.sub(r'\s+', '', s).rstrip('。') in
                                         re.sub(r'\s+', '', p) for p in lead):
                parts.append(s)
    budget = 200 - size(''.join(lead))
    # Knapsack over at most 201 lengths. Prefer complete fee clauses, then
    # restrictions. Never truncate numbers, conditions or currency units.
    options = {0: (0, ())}
    for i, s in enumerate(parts):
        weight = size(s)
        priority = (10000 if MONEY.search(s) else 0) + (100 if RULE.search(s) else 0)
        priority += 90 if re.search('分为|分成', s) else 0
        priority += 120 if i == 0 and not lead else 1
        for length, (score, chosen) in list(options.items()):
            new = length + weight
            if new <= budget and score + priority > options.get(new, (-1, ()))[0]:
                options[new] = score + priority, chosen + (i,)
    best = max(options, key=lambda n: (budget-n <= 50, options[n][0], n))
    chosen = options[best][1]
    result = ''.join(lead + [parts[i] for i in chosen])
    warnings = messages
    for i, s in enumerate(parts):
        if i not in chosen and MONEY.search(s):
            warnings.append('请复核未纳入备注的金额或费用条款：' + s)
    if not result:
        raise ValueError('未提取到可用句子，请按原文手动整理')
    if not chosen and parts and size(''.join(lines)) >= 150:
        raise ValueError('无法在200字内保留完整基本信息句，请核对后用 manual 填写摘要')
    if size(result) < 150 and size(''.join(lines)) >= 150:
        warnings.append('完整句无法组成150–200字摘要，请人工复核')
    return result, warnings
