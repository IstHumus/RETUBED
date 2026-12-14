"""GlitchyMapDisplay.InitMap: each deterioration spot sits on one vertex of the map mesh (see port/REPAIRS.md #569). RUNTIME.

InitMap places deteriorationAmount spots on the map display's mesh (a random vertex each, radius
Range(0.5, 1) * deteriorationRadius) that the display's glitch effect works from. The machine code (v200596 0x4E16D90)
picks the vertex once and copies it whole:

    bl   UnityEngine.Random.Range(0, vertices.Length)   0x4E16E7C   the only Range for the spot's position
    smaddl x8, index, #12, vertices                     0x4E16E98
    ldr  d0, [x8, #0x20] / ldr s1, [x8, #0x28]          0x4E16EA0 / 0x4E16EA4   the whole Vector3

Rewind wrote the copy as three component reads, each with its own Random.Range (z first, then x, then y): every spot sat
at a point made of three different vertices' coordinates, mostly off the map's surface, so the glitch spots were not on
the map as on Quest. UnityEngine.Random is the global generator; nothing else depends on the extra draws.

Repaired: one index, the whole vertex. Nothing is quoted from the recovered code: the three component reads of one array
element whose index is a Random.Range over the array's length, stored into one Vector3 field (one through a temporary),
are found by their shape inside InitMap.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 569
P = 'Footlong/Footlong/GlitchyMapDisplay.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: GlitchyMapDisplay not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

ms = list(re.finditer(r'private void InitMap\(Renderer \w+\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: GlitchyMapDisplay.InitMap x{len(ms)}')
a = ms[0].end() - 1
b = _block_end(s, a)
body = s[a:b]

W = r'[A-Za-z_]\w*'
ELEM = rf'(?P<arr>{W})\[(?P<rng>(?:UnityEngine\.)?Random\.Range)\(0, (?P<n>{W})\)\]\.(?P<c>[xyz])'
temp_rx = re.compile(rf'^(?P<i>[ \t]*)float (?P<t>{W}) = {ELEM};[ \t]*\n', re.M)
store_rx = re.compile(rf'^[ \t]*(?P<dst>{W}\[{W}\]\.{W})\.(?P<d>[xyz]) = {ELEM};[ \t]*\n', re.M)
temps, stores = list(temp_rx.finditer(body)), list(store_rx.finditer(body))
if len(temps) != 1 or len(stores) != 2:
    raise SystemExit(f'{N}: expected one temporary and two stores of a random vertex component, found {len(temps)} and {len(stores)}')
t = temps[0]
if len({m['dst'] for m in stores}) != 1 or len({(m['arr'], m['n']) for m in stores + [t]}) != 1:
    raise SystemExit(f'{N}: the reads do not go to one Vector3 from one array')
dst = stores[0]['dst']
if {m['d'] for m in stores} | {t['c']} != {'x', 'y', 'z'} or any(m['d'] != m['c'] for m in stores):
    raise SystemExit(f'{N}: the components do not pair up x/y/z')
last = re.compile(rf'^[ \t]*{re.escape(dst)}\.{t["c"]} = {re.escape(t["t"])};[ \t]*\n', re.M).search(body, stores[-1].end())
if not last or body[stores[-1].end():last.start()].strip() or not (t.start() < stores[0].start() < stores[1].start() < last.start()):
    raise SystemExit(f'{N}: the four statements are not one run')
if re.search(rf'(?<![\w.]){re.escape(t["t"])}\b', body[last.end():]):
    raise SystemExit(f'{N}: the temporary is used again')
idx = 'vertexIndex'
if re.search(rf'(?<![\w.]){idx}\b', body):
    raise SystemExit(f'{N}: {idx} already used')
i = t['i']
new = (f'{i}int {idx} = {t["rng"]}(0, {t["n"]}); {TAG}: one vertex (Range 0x4E16E7C), the whole Vector3 (0x4E16EA0)\n'
       f'{i}{dst} = {t["arr"]}[{idx}];\n')
body = body[:t.start()] + new + body[last.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: GlitchyMapDisplay.InitMap puts each deterioration spot on one vertex (one Random.Range, the whole vertex)')
