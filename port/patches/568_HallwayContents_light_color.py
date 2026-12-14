"""HallwayContents.SpawnInvisibleLights: each transit hall light takes one color of the palette (see port/REPAIRS.md #568).
RUNTIME.

SpawnInvisibleLights puts a "transit hall light" (a HallLight, intensity 0.2, softness 1) into hall cells, each cell with
the chance invisibleLights.amount drawn from the layer's DeterministicRandom(seed), and gives it a color picked from
invisibleLights.colors with the same random. The machine code (v200596 0x4D81580) picks the color once and copies it whole:

    blr  System.Random.Next(0, colors.Length)   0x4D81800   the only Next for the color
    add  x8, colors, index, lsl #4               0x4D81810
    ldr  q0, [x8, #0x20]                         0x4D81814   the whole Color (r, g, b, a)
    str  q0, [light, #0x20]                      0x4D8181C   HallLight.color

Rewind wrote the 16-byte copy as four channel reads, each with its own Next: every light's r, g, b, and a came from
four different palette colors (colors the palette does not have), and every light drew three numbers too many from the
layer's random, so the cells that get a light after the first one (the amount test is a NextDouble of the same random)
were not the cells the original lights for the same seed.

Repaired: one index, the whole color. Nothing is quoted from the recovered code: the four channel reads of one array
element whose index is a Next over the array's length, combined into one new Color, are found by their shape inside
SpawnInvisibleLights.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 568
P = 'Footlong/Footlong/HallwayContents.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: HallwayContents not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

ms = list(re.finditer(r'public void SpawnInvisibleLights\(GeneratedLevel \w+, \w+ \w+, int \w+\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: HallwayContents.SpawnInvisibleLights x{len(ms)}')
a = ms[0].end() - 1
b = _block_end(s, a)
body = s[a:b]

W = r'[A-Za-z_]\w*'
rx = re.compile(rf'^(?P<i>[ \t]*)float (?P<v>{W}) = (?P<arr>{W})\[(?P<rnd>{W})\.Next\(0, (?P=arr)\.Length\)\]\.(?P<c>[rgba]);[ \t]*\n', re.M)
reads = list(rx.finditer(body))
if len(reads) != 4 or [m['c'] for m in reads] != ['r', 'g', 'b', 'a'] or len({(m['arr'], m['rnd']) for m in reads}) != 1:
    raise SystemExit(f'{N}: expected the four channel reads r, g, b, a of one random color, found {[m["c"] for m in reads]}')
for x, y in zip(reads, reads[1:]):
    if body[x.end():y.start()].strip():
        raise SystemExit(f'{N}: the four channel reads are not one run')
arr, rnd, i = reads[0]['arr'], reads[0]['rnd'], reads[0]['i']
names = [m['v'] for m in reads]
use = re.compile(rf'(?P<lhs>{W}\.color) = new Color\({re.escape(names[0])}, {re.escape(names[1])}, {re.escape(names[2])}, {re.escape(names[3])}\);')
u = list(use.finditer(body, reads[-1].end()))
if len(u) != 1:
    raise SystemExit(f'{N}: no single new Color(r, g, b, a) of the four reads after them ({len(u)})')
for v in names:
    if len(re.findall(rf'(?<![\w.]){re.escape(v)}\b', body)) != 2:
        raise SystemExit(f'{N}: {v} is used elsewhere')
idx = 'colorIndex'
if re.search(rf'(?<![\w.]){idx}\b', body):
    raise SystemExit(f'{N}: {idx} already used')
u = u[0]
body = body[:u.start()] + f'{u["lhs"]} = {arr}[{idx}];' + body[u.end():]
body = body[:reads[0].start()] + f'{i}int {idx} = {rnd}.Next(0, {arr}.Length); {TAG}: one Next (0x4D81800), the whole Color (ldr q0 0x4D81814)\n' + body[reads[-1].end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: HallwayContents.SpawnInvisibleLights gives each light one palette color (one Next, the whole Color)')
