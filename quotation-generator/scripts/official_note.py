#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""「备注根据官网」：从本次 queried_services.json 抽各服务行的 note。

规则（与 SKILL.md「基本信息 / 备注」那条一致）：
  - 基本信息＝「基本信息」标题到「办理时间及流程」标题之间的原文（保留编号、去星号）；
  - 备注＝**行首锚定** `^[ \t\u3000]*\**\s*备注[：:]?` 起、到「付款方式」或下一节标题为止。
    正文里常夹着露天的 `*****备注：****需额外加上「宣誓翻译」`，不锚行首会把其后整段
    （含后续 5～9 条要点）一起吞进备注（实测 660 字 → 1,455 字）。

用法:
    python3 scripts/official_note.py <queried_services.json> [服务编码 ...]
    python3 scripts/official_note.py <queried_services.json> --json > notes.json

输出：每个编码的分节标题、字数与全文；字数 > 700 或备注里出现「办理时间」「交付文件」
时打印 ⚠️（多半是串节/吞段，按 SKILL.md 的行首锚定与切段规则重取）。
"""
import json
import re
import sys

if __package__:
    from .query_source import read_query
else:
    from query_source import read_query

HEAD_END = '办理时间及流程'


def _clean(t):
    return re.sub(r'[ \t\u3000]+', ' ', t.strip().strip('*').strip())


def official_note(content: str) -> str:
    """基本信息全文 +（若有）行首备注节，逐行清理后以换行连接。"""
    c = (content or '').replace('\\', ' ')
    parts = []
    i, j = c.find('基本信息'), c.find(HEAD_END)
    if i >= 0 and j > i:
        parts.append(c[i + len('基本信息'):j])
    m = re.search(r'(?m)^[ \t\u3000]*\**\s*备注\s*[：:]?\s*\**(.*?)(?:\n\s*付款方式|$)', c, re.S)
    if m:
        tail = re.split(r'\n\s*交付文件', re.sub(r'[*\\]+', ' ', m.group(1)))[0]
        if tail.strip():
            parts.append('备注：' + tail)
    txt = '\n'.join(parts)
    return '\n'.join(t for t in (_clean(ln) for ln in txt.split('\n')) if t)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    path = argv[0]
    args = argv[1:]
    as_json = '--json' in args
    codes = [a for a in args if not a.startswith('--')]
    try:
        recs = read_query(path, fresh=True)[0]['services']
    except (OSError, ValueError) as exc:
        print(f'❌ {exc}', file=sys.stderr)
        return 2
    out = {}
    for rec in recs:
        code = rec.get('服务编码')
        if codes and code not in codes:
            continue
        note = official_note(rec.get('服务内容', ''))
        out[code] = note
        if as_json:
            continue
        flags = []
        if len(note) > 700:
            flags.append('字数 %d > 700，检查是否吞段' % len(note))
        if '备注：' in note and note.count('备注：') > 1:
            flags.append('出现多个「备注：」')
        if re.search(r'办理时间\s*[：:]', note.split('备注：')[-1] if '备注：' in note else ''):
            flags.append('备注节里混进了办理时间（串节）')
        print('### %s %s | %d 字%s' % (code, rec.get('服务名称', ''), len(note), ('  ⚠️ ' + '；'.join(flags)) if flags else ''))
        print(note)
        print()
    if as_json:
        json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write('\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
