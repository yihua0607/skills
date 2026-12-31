"""Quote-local query access, provenance and freshness. No history search."""
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from functools import lru_cache

HELPER = Path('/opt/data/scripts/quotation_workspace.py')
SAMPLE = Path(__file__).resolve().parents[1] / 'examples/queried_services.sample.json'


def owner():
    uid = os.environ.get('HERMES_SESSION_USER_ID', '').strip()
    return 'hermes:' + uid if uid else 'local:' + str(os.getuid())


@lru_cache(maxsize=8)
def _root(identity, today):
    # The installed runtime resolves the authenticated session's workspace.
    # Neither user-provided JSON nor a directory named after the UID is trusted.
    try:
        result = subprocess.run([sys.executable, str(HELPER), 'out', '--kind', 'quotation',
                                 '--quote-date', today, '--json'], capture_output=True,
                                text=True, timeout=10, check=True)
        info = json.loads(result.stdout)
        month = Path(info['dir'])
        if (info.get('ok') is not True or not month.is_absolute()
                or month.name != today[:7] or month.parent.name != 'quotation'
                or month.resolve() != month.absolute()):
            raise ValueError
        return month.parent
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        raise ValueError('无法确认当前会话的报价目录，禁止读取查询记录') from exc


def checked_path(path):
    path = Path(path).absolute()
    real = path.resolve()
    if owner().startswith('hermes:'):
        root = _root(owner(), date.today().isoformat())
        if root not in real.parents or root not in path.parents:
            raise ValueError('禁止访问当前会话报价目录外的文件')
    elif (Path('/opt/data') in real.parents or Path('/opt/data') in path.parents
          or os.environ.get('HERMES_SESSION_PLATFORM') in ('wecom', 'wecom_callback')):
        raise ValueError('缺少服务端会话身份，禁止读取服务器工作目录')
    elif path.exists() and real.stat().st_uid != os.getuid():
        raise ValueError('文件不属于当前本地用户')
    if path.is_file() and real.stat().st_nlink > 1:
        raise ValueError('不允许通过硬链接读取报价文件')
    if path.is_symlink():
        raise ValueError('报价数据文件不能是符号链接')
    return real


def query_path(name, data_path=None, sample=False):
    if not isinstance(name, (str, Path)) or not str(name).strip():
        raise ValueError('查询文件路径无效')
    if data_path:
        base = checked_path(data_path).parent
        target = base / name
    else:
        target = Path(name)
        base = target.absolute().parent.resolve()
    if '..' in Path(name).parts or target.resolve().parent != base:
        raise ValueError('查询文件必须位于本单工作目录')
    if sample and str(name) == SAMPLE.name and not target.exists() and not target.is_symlink():
        return SAMPLE
    return checked_path(target)


def metadata():
    return dict(source='official_api', workspace_owner=owner(),
                fetched_at=datetime.now(timezone.utc).isoformat(), request_id=uuid.uuid4().hex)


def read_query(name, data_path=None, *, sample=False, partial=False, fresh=False):
    path = query_path(name, data_path, sample)
    with path.open(encoding='utf-8') as f:
        payload = json.load(f)
        stamp = os.fstat(f.fileno()).st_mtime
    if not isinstance(payload, dict) or not isinstance(payload.get('services'), list):
        raise ValueError('查询结果缺少 services 列表')
    rows = payload['services']
    if any(not isinstance(r, dict) for r in rows):
        raise ValueError('查询记录格式无效')
    if '_query_meta' in payload:
        meta = payload['_query_meta']
        if (not isinstance(meta, dict) or meta.get('source') != 'official_api'
                or meta.get('workspace_owner') != owner() or not meta.get('request_id')):
            raise ValueError('查询记录来源或所属用户不匹配')
        if 'workdir' in meta and meta['workdir'] != str(path.parent):
            raise ValueError('查询记录不属于本单工作目录')
        try:
            moment = datetime.fromisoformat(meta['fetched_at'].replace('Z', '+00:00'))
            if moment.tzinfo is None:
                raise ValueError
            stamp = moment.timestamp()
        except (ValueError, AttributeError, TypeError, KeyError, OverflowError) as exc:
            raise ValueError('查询时间无效') from exc
        if stamp > time.time() + 60:
            raise ValueError('查询时间晚于当前时间')
        if not partial and (payload.get('success') is not True or not rows
                            or any(r.get('查询成功') is not True for r in rows)):
            raise ValueError('查询不完整，请补齐失败项')
    elif partial:
        raise ValueError('旧文件缺少查询来源，不可用于自动续查')
    elif path != SAMPLE and not sample:
        print('⚠️ 旧格式查询文件无来源时间，仅按本单文件时间兼容核对，不能证明是新查询。', file=sys.stderr)
    if not partial and (payload.get('success') is False or payload.get('partial_failure')
                        or payload.get('errors') or any(r.get('查询成功') is False for r in rows)):
        raise ValueError('查询失败或未完成：' + str(payload.get('message') or '请先补齐失败项'))
    if fresh and path != SAMPLE and not -60 <= time.time() - stamp <= 86400:
        raise ValueError('查询结果过期或时间异常，请重新查询')
    return payload, stamp
