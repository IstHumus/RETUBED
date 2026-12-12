"""Shared by the TechniePhysicsCreator body-table patches (#150-#159): apply a table of whole-member replacements.

Table format (one entry per member):
    //== FILE <tree-relative path>
    //== METHOD <regex matching the recovered signature line (unique in the file)>
    <member text>
`//== TYPE <regex>` replaces a whole (nested) type instead, `//== FIELD <exact old line>` replaces one declaration line
(the member text is then the new line). Lines '//== USING <namespace>' after a FILE line add a using directive.
The first line of every replaced member gets the patch's tag. A member whose text is already in the file (tagged) is
skipped, so a table can be applied twice. Every regex must match exactly once, else the patch fails loudly.
"""
import os, re
from _lib import read, write, replace_method, _block_end, SRC

ASM = 'TechniePhysicsCreator'


def have_assembly():
    return os.path.isdir(os.path.join(SRC, ASM))


def _tag_first_line(body, tag):
    lines = body.rstrip('\n').split('\n')
    for i, l in enumerate(lines):
        if l.strip() and not l.strip().startswith('['):
            lines[i] = l + ' ' + tag
            break
    return '\n'.join(lines)


def parse(text):
    out = []   # (file, kind, rx, body, usings)
    for f, rest in re.findall(r'(?ms)^//== FILE (?P<f>[^\n]+)\n(?P<rest>.*?)(?=^//== FILE |\Z)', text):
        usings = re.findall(r'(?m)^//== USING ([^\n]+)\n', rest)
        rest = re.sub(r'(?m)^//== USING [^\n]+\n', '', rest)
        items = re.findall(r'(?ms)^//== (?P<kind>METHOD|TYPE|FIELD) (?P<rx>[^\n]+)\n(?P<body>.*?)(?=^//== (?:METHOD|TYPE|FIELD) |\Z)', rest)
        out.append((f.strip(), usings, items))
    return out


def apply_table(text, tag, label):
    n = skipped = 0
    for f, usings, items in parse(text):
        s = read(f)
        for u in usings:
            if f'using {u};' not in s:
                s = re.sub(r'(?m)^(using [^\n]+;\n)(?!using )', r'\1' + f'using {u};\n', s, count=1)
        for kind, rx, body in items:
            new = _tag_first_line(body, tag)
            if new.strip() and new.strip() in s:
                skipped += 1; continue
            if kind == 'FIELD':
                old = rx.rstrip('\n')
                if s.count(old + '\n') != 1: raise SystemExit(f'{label}: {f}: field line {old.strip()!r}: {s.count(old)} matches')
                s = s.replace(old + '\n', new + '\n')
            elif kind == 'TYPE':
                ms = list(re.finditer(rx, s))
                if len(ms) != 1: raise SystemExit(f'{label}: {f}: type {rx!r}: {len(ms)} matches')
                st = s.rfind('\n', 0, ms[0].start()) + 1
                while True:
                    pe = st - 1; ps = s.rfind('\n', 0, pe) + 1
                    if s[ps:pe].strip().startswith('['): st = ps
                    else: break
                end = _block_end(s, s.index('{', ms[0].end()))
                s = s[:st] + new + s[end:]
            else:
                try:
                    s = replace_method(s, rx, new)
                except KeyError as e:
                    raise SystemExit(f'{label}: {f}: {e}')
            n += 1
        write(f, s)
    print(f'{label}: {n} members replaced, {skipped} already present')
    return n


def table_path(here, name):
    p = os.path.join(here, name)
    if not os.path.exists(p): raise SystemExit(f'missing table {p}')
    return p
