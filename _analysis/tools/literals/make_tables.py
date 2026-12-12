"""Build the per-game-build string-literal tables used by port/patches 050 and 064 (see port/gamever.py).

usage: python make_tables.py [--check]      (game build from PORT_GAME_VERSION / port/GAME_VERSION)
Scans the build's Rewind output (<gamever.REWIND_OUT>/src) for literal-slot references and decodes each slot from the
build's libil2cpp.so + global-metadata.dat (lit.py):
  050_string_literals.<ver>.tsv       `*(string*)174160328L`                       address <TAB> raw text
  064_string_literal_loads.<ver>.tsv  `__Rewind.Opaque<string>("__load8(N L)")`    address <TAB> JSON-quoted text
Slot addresses change with every build, so a table only fits the build it was made from.
--check: compare with the tables already in port/patches instead of writing (reports differences).
"""
import os, re, sys, glob, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lit  # noqa: E402  (loads the build's binaries)
gamever = lit.gamever
PATCHES = os.path.join(gamever.ROOT, 'port', 'patches')

RE050 = re.compile(r'\*\(string\*\)(\d+)L')
RE064 = re.compile(r'__Rewind\.Opaque<(?:string|object)>\("__load8\((\d+)L\)"\)')
a050, a064 = set(), set()
for f in glob.glob(os.path.join(gamever.REWIND_OUT, 'src', '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8', errors='replace').read()
    a050.update(RE050.findall(s))
    if '__load8(' in s: a064.update(RE064.findall(s))

t050, t064, bad = {}, {}, []
for a in a050:
    t = lit.slot(int(a))
    if t is None: bad.append(('050', a))
    else: t050[a] = t
for a in a064:
    t = lit.slot(int(a))
    if t is not None: t064[a] = t   # not every __load8 of a string-typed slot is a literal (statics, fields): skip those


# A newer build's source is renumbered to the reference build's by port/patches/000 before 050/064 run: key the
# tables the same way (mapped slots -> reference numbers; slots only in new code keep their own number).
if gamever.VERSION != gamever.LEGACY:
    mp = os.path.join(PATCHES, f'000_build_map.{gamever.VERSION}.tsv')
    if not os.path.exists(mp): raise SystemExit(f'no build map {mp}: run _analysis/tools/buildmap/make_build_map.py first')
    smap = {}
    for line in open(mp, encoding='utf-8').read().split('\n'):
        if line.startswith('slot\t'):
            _, n, r = line.split('\t'); smap[n] = r
    targets = set(smap.values())
    # a mapped slot is taken only if the reference build's table has it: the reference pipeline (incl. the 069 hand
    # edits, whose OLD text may hold an unresolved load) must see exactly what it saw on the reference build
    def ref_keys(name):
        p = os.path.join(PATCHES, f'{name}.{gamever.LEGACY}.tsv')
        return {l.partition('\t')[0].strip() for l in open(p, encoding='utf-8-sig').read().split('\n') if l.strip()}
    for tbl, name in ((t050, '050_string_literals'), (t064, '064_string_literal_loads')):
        allowed = ref_keys(name)
        re_keyed = {}
        for a, t in tbl.items():
            if a not in smap and a in targets:
                raise SystemExit(f'slot {a} of {gamever.VERSION} is unmapped but equals a reference slot number: ambiguous')
            if a in smap:
                if smap[a] in allowed: re_keyed[smap[a]] = t
            else:
                re_keyed[a] = t   # only in new or changed code
        tbl.clear(); tbl.update(re_keyed)


def path(name):
    return os.path.join(PATCHES, f'{name}.{gamever.VERSION}.tsv')


def write(name, rows):
    open(path(name), 'w', encoding='utf-8', newline='\n').write(''.join(f'{a}\t{v}\n' for a, v in rows))


rows050 = sorted(t050.items(), key=lambda kv: int(kv[0]))
rows064 = sorted(((a, json.dumps(t, ensure_ascii=False)) for a, t in t064.items()), key=lambda kv: int(kv[0]))
print(f'{gamever.VERSION}: 050 slots {len(a050)} ({len(bad)} undecodable), 064 loads {len(a064)} -> {len(t064)} string literals')
if '--check' in sys.argv:
    for name, rows in (('050_string_literals', rows050), ('064_string_literal_loads', rows064)):
        p = os.path.join(PATCHES, name + '.tsv')
        old = {}
        for line in open(p, encoding='utf-8-sig').read().split('\n'):
            if line.strip():
                a, _, v = line.partition('\t'); old[a.strip()] = v
        new = dict(rows)
        same = sum(1 for a in old if new.get(a) == old[a])
        print(f'  {name}: existing {len(old)}, generated {len(new)}, identical {same}, '
              f'missing {len(set(old) - set(new))}, extra {len(set(new) - set(old))}, '
              f'different text {sum(1 for a in old if a in new and new[a] != old[a])}')
        for a in sorted(set(old) - set(new))[:5]: print('    missing', a, old[a][:60])
        for a in [a for a in old if a in new and new[a] != old[a]][:5]: print('    differs', a, repr(old[a][:50]), repr(new[a][:50]))
else:
    write('050_string_literals', rows050); write('064_string_literal_loads', rows064)
    print('wrote', path('050_string_literals'), 'and', path('064_string_literal_loads'))
