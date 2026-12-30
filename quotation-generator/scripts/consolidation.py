"""Lossless grouping for customer-facing multi-service quotations."""
import re
from collections import defaultdict
from scripts.quotation_schema import clean_text_field

FEE_HEADER = ('适用服务', '费用包含', '费用不含')
ALIASES = {
    '资料快递费（国际快递）': '国际快递费',
    '资料快递费（国际）': '国际快递费',
    '资料快递费（本地）': '本地快递费',
    '文件翻译费用': '文件翻译费',
}
# Only independent company documents may cross rows. Never merge arbitrary
# leaves under e.g. shareholder, parent, director or individual headings.
COMPANY = {'公司章程及变更（如有）', '司法部批文及变更（如有）', '商业登记证',
           '公司税卡及税务登记证', '公司税卡', '公司营业执照', '公司章程'}

def label(s):
    return s['code'].strip() + '-' + s['name'].strip()

def scope(indices, services):
    if len(indices) == len(services):
        return '全部服务'
    if len(indices) == 1:
        i = indices[0]
        return f'{i+1}. {services[i]["name"]}'
    return '第 ' + '、'.join(str(i+1) for i in indices) + ' 项'

def fee_rows(services):
    owners = defaultdict(set)
    for i, s in enumerate(services):
        for kind in ('include', 'exclude'):
            for raw in s['fees'].get(kind, []):
                text = clean_text_field(raw.strip())
                owners[kind, ALIASES.get(text, text)].add(i)
    groups = defaultdict(lambda: {'include': [], 'exclude': []})
    for (kind, text), ids in owners.items():
        groups[tuple(sorted(ids))][kind].append(text)
    rows = []
    for ids in sorted(groups, key=lambda x: (-len(x), x)):
        group = groups[ids]
        rows.append((scope(ids, services), *( '；'.join(group[k]) or '—'
                                             for k in ('include','exclude'))))
    return rows

def _legacy_compact_lines(lines):
    """Keep explicit headings, join adjacent list items in reading order."""
    out = []
    for text in lines:
        if not out or text.endswith(('：', ':')) or len(out[-1])+len(text)>135:
            out.append(text)
        else:
            out[-1] += ('' if out[-1].endswith(('：', ':')) else '；') + text
    return out

def document_rows(services, legacy=False):
    blocks = []
    owners = defaultdict(set)
    for i, s in enumerate(services):
        lines = [clean_text_field(x.strip()) for x in s['documents']]
        flat = all(re.match(r'^\d+[.、](?!\d)\s*', x) and not x.endswith(('：',':')) for x in lines)
        group = ''
        entries = []
        for raw,x in zip(s["documents"],lines):
            text = re.sub(r'^(?:\d+[.、]|[（(]\d+[）)])\s*', '', x)
            if x.endswith(('：', ':')):
                group = text
            if group == '公司证件：' and re.match(r'^[（(]\d+',x) and text=='税卡及税务登记证':
                text = '公司税卡及税务登记证'
            eligible = (flat or (group=='公司证件：' and re.match(r'^[（(]\d+', x)))
            key = text if eligible and text in COMPANY else None
            if not legacy and raw.startswith("　"):
                key = None
            if key:
                owners[key].add(i)
            if group == '公司证件：' and re.match(r'^[（(]\d+', x):
                x = text
            if not legacy:
                x = clean_text_field(raw.strip())
                if raw.strip().startswith('- ') and not x.startswith('- '):
                    x = '- ' + x
                x = '　' * (len(raw)-len(raw.lstrip('　'))) + x
            entries.append((key, (text if flat else x) if legacy else x))
        blocks.append(entries)
    shared = defaultdict(list)
    for key, ids in owners.items():
        if len(ids)>1:
            shared[tuple(sorted(ids))].append(key)
    rows = [('共用', scope(ids,services), ['；'.join(items)] if legacy else items) for ids,items in shared.items()]
    for i, entries in enumerate(blocks):
        remaining = [x for key,x in entries if not key or len(owners[key])==1]
        if any(key and len(owners[key])>1 for key,_ in entries):
            for j,x in enumerate(remaining):
                if x.endswith('公司证件：') and (j+1==len(remaining) or remaining[j+1].endswith('：')):
                    remaining[j] += '见共用资料'
        rows.append((str(i+1), label(services[i]), (_legacy_compact_lines(remaining) if legacy else remaining) or ['见共用资料']))
    return rows

def fee_notes(services):
    return [f"第 {i+1} 项补充说明：{s['fees']['note'].strip()}"
            for i,s in enumerate(services) if s['fees'].get('note','').strip()]

def check_tables(fees, docs, services):
    issues = []
    if fees != fee_rows(services):
        issues.append('合并费用表的适用服务、包含项或不含项与原始数据不一致')
    expected = [(no, name, ''.join(lines)) for no,name,lines in document_rows(services, legacy=True)]
    if docs != expected:
        issues.append('共用或专项资料与原始数据不一致')
    return issues

HEADINGS = ('1、费用包含', '2、费用不含', '3、各项服务的特殊费用')

def clean_note(text):
    """Remove only the redundant price explanation, even on reissued quotes."""
    return re.sub(r'各项价格均为所列数量的合计金额\s*[，,]\s*PPN\s*在汇总栏单列[。.]?', '', text).strip()

def clauses(services):
    """Each pair contains a bold prefix and regular text, in document order."""
    names = [clean_text_field(s['name'].strip()) for s in services]
    names = [f'{n}（第{i+1}项）' if names.count(n)>1 else n for i,n in enumerate(names)]
    items = defaultdict(list)
    special = [[] for _ in services]
    for i,s in enumerate(services):
        for kind in ('include','exclude'):
            for raw in s['fees'].get(kind, []):
                text = clean_text_field(raw.strip())
                key = (kind, ALIASES.get(text, text))
                if i not in items[key]:
                    items[key].append(i)
    grouped = defaultdict(list)
    for (kind,text),indices in items.items():
        grouped[kind,tuple(indices)].append(text)
    result = []
    for kind,heading,verb in zip(('include','exclude'),HEADINGS,('包含','不含')):
        shared = []
        for (side,ids),texts in sorted(grouped.items(), key=lambda pair:-len(pair[0][1])):
            if side != kind:
                continue
            phrase = verb + '、'.join(texts).rstrip('。') + '。'
            if len(ids)==1:
                special[ids[0]].append(phrase)
            else:
                subject = '全部服务均' if len(ids)==len(names) else '、'.join(names[i] for i in ids) + '均'
                shared.append(subject+phrase)
        if shared:
            result.extend([(heading,''),('', ''.join(shared))])
    details = []
    for name,parts,s in zip(names,special,services):
        note = (s['fees'].get('note') or '').strip()
        if parts or note:
            details.append((name+'　', ''.join(parts)+note))
    if details:
        result.append((HEADINGS[2],''))
        result.extend(details)
    # Keep section numbers consecutive when no shared items exist.
    number = 0
    for prefix,text in result:
        if prefix in HEADINGS:
            number += 1
            prefix = str(number) + prefix[1:]
        yield prefix,text
