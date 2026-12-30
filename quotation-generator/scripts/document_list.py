"""Required-document lists shared by all quotation templates."""
import re
from typing import NamedTuple
from scripts.consolidation import document_rows
from scripts.quotation_common import xml_safe_text

MARK = re.compile(r'^(?:(\d+[.．、](?!\d)|\d+[)）])|([（(]\d+[）)])|([a-zA-Z][.、)）](?![a-zA-Z]))|([-•●] ))\s*(?=\S)')
GROUP = re.compile(r'^(?:个人|公司|法人|自然人|企业)(?:作为|为)?股东[：:]?$')

class Item(NamedTuple):
    level: int
    marker: str
    text: str
    heading: bool

def items(lines):
    counters = [0]*7
    stack = []
    pending = ''
    parent = False
    for i,raw in enumerate(lines):
        indent = min(6, len(raw)-len(raw.lstrip('　')))
        text = raw.strip()
        if text in ('或：','或:') and i+1<len(lines):
            pending = text
            continue
        match = MARK.match(text)
        kind = match.lastindex if match else 0
        if match:
            text = text[match.end():]
        heading = text.endswith(('：',':')) or bool(GROUP.match(text))
        if indent:
            level = indent
        elif kind in stack:
            level = stack.index(kind)
        elif not stack or not kind:
            level = 0
        elif kind == 1 and stack[0] != 0:
            level = 0
        elif parent or kind in (2,4) or (kind==3 and stack[-1]==2):
            level = min(6,len(stack))
        else:
            level = len(stack)-1
        stack = (stack+[None]*level)[:level]+[kind]
        parent = heading
        counters[level] += 1
        counters[level+1:] = [0]*(6-level)
        n = counters[level]
        if level == 0:
            marker = f'{n}.'
        elif level == 1:
            marker = f'（{n}）'
        else:
            letters = ''
            while n:
                n,r = divmod(n-1,26)
                letters = chr(97+r)+letters
            marker = letters+'.' if level==2 else f'({letters})'
        yield Item(level,marker,pending+text,heading)
        pending = ''

def rows(services):
    for no,name,lines in document_rows(services):
        split = [part for line in lines for part in xml_safe_text(line).splitlines() if part.strip()]
        yield no,xml_safe_text(name),list(items(split))
