"""Renumber a newer game build's build-specific numbers to the reference build's (see port/REPAIRS.md #000).

Rewind's source carries numbers that differ between builds of libil2cpp.so while meaning the same thing: addresses of
functions it could not name (`__native_0x4BEFBB0`) and of IL2CPP metadata-usage slots (`__load8(174290376L)`,
`*(string*)174349600L`, `long num = 173643472L`). Every later patch and hand edit was written against the reference
build v200551, so for any other build this first patch rewrites the numbers to v200551's using
000_build_map.<build>.tsv (made by _analysis/tools/buildmap/make_build_map.py from the two builds' unchanged code; each
pair checked one-to-one, string-literal slots checked to hold the same text). Numbers only in new or changed code keep
the build's own values. The numbers are labels of placeholders, not live addresses, so renumbering changes no
behavior; to look one up in the newer binary, map it back with the table.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, gamever

if gamever.VERSION == gamever.LEGACY:
    print(f'000: reference build {gamever.VERSION}, nothing to renumber')
    raise SystemExit(0)
p = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'000_build_map.{gamever.VERSION}.tsv')
if not os.path.exists(p):
    raise SystemExit(f'000: no build map for {gamever.VERSION}; run _analysis/tools/buildmap/make_build_map.py')
native, slot = {}, {}
for line in open(p, encoding='utf-8').read().split('\n'):
    if line:
        k, n, r = line.split('\t'); (native if k == 'native' else slot)[n] = r
# also the hex spellings in Rewind's notes ("unidentified native function 0x4BEFBB0", "absolute address 0xA5A1910")
TOK = re.compile(r'__native_0x([0-9A-F]+)|(?<![\w.])(\d{9,10})(?=L?(?![\w.]))|(?<![\w.])0x([0-9A-F]{6,9})(?![\w.])')
counts = {'native': 0, 'slot': 0, 'hex': 0}


def rep(m):
    if m.group(1):
        r = native.get(m.group(1))
        if r is None: return m.group(0)
        counts['native'] += 1; return '__native_0x' + r
    if m.group(3):
        h = m.group(3)
        r = native.get(h)
        if r is None:
            d = slot.get(str(int(h, 16)))
            r = None if d is None else f'{int(d):X}'
        if r is None: return m.group(0)
        counts['hex'] += 1; return '0x' + r
    r = slot.get(m.group(2))
    if r is None: return m.group(0)
    counts['slot'] += 1; return r


files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    t = TOK.sub(rep, s)
    if t != s:
        open(f, 'w', encoding='utf-8', newline='').write(t); files += 1
print(f'000: {gamever.VERSION} -> {gamever.LEGACY} numbering: {counts["native"]} native addresses, {counts["slot"]} slots, '
      f'{counts["hex"]} hex addresses in notes, {files} files')
