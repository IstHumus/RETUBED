"""LootPoint.AreItemsIntersecting: three lost assignments in the separating-axis test (see port/REPAIRS.md #225).
RUNTIME. Found by _analysis/tools/lostassign.py in a file this package touches (#223).

The loot layout tests two item footprints (4-corner polygons) for overlap: for each edge of each polygon, project both
polygons on the edge normal, keep min/max per polygon (double?), and report "no overlap" when maxA < minB or
maxB < minA. Machine code (0x4FC2C18): minA [sp+0x30], maxA [sp+0x20], minB [sp+0x10], maxB [sp]; the projection s10
is converted (fcvt d0, s10) on both paths of every update and stored with the Nullable<double> constructor
(0x72F6428):
  maxA (0x4FC2DC8..0x4FC2DF0): no value -> fcvt at 0x4FC2DE4 -> set; value < projection (b.mi) -> set
  minB (0x4FC2E58..0x4FC2E7C): no value -> fcvt at 0x4FC2E70 -> set; value > projection (b.gt) -> set
  maxB (0x4FC2E80..0x4FC2EA8): no value -> fcvt at 0x4FC2E9C -> set; value < projection (b.mi) -> set
Rewind kept the conversion on the has-value path only and stored a stale local on the other (`num9 = num;`,
`num16 = num2;`, `num17 = num3;` - 0.0 on the first edge, the previous edge's projection after), so the first point of
each polygon seeded maxA / minB / maxB with a wrong value. minA was right. Effect: the overlap test answered "overlap"
for item placements that do not overlap (and the reverse), so loot points refused or stacked items differently from
the Quest build - "Failed! Could not find a place to spawn ..." is frequent in the facility logs (not proven to be
this). Fix: the projection on both paths.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'PCG', 'LootPoint.cs')
if not os.path.exists(path(P.replace(_resolve(P, os.sep), '/'))):
    print('225: LootPoint not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #225)'
if _resolve(s, TAG) in s:
    print('225: already applied'); sys.exit(0)
i = s.find(_resolve(s, _anchor('A1:1051:1:2:59:b74332ba2d1be52f:b74332ba2d1be52f3b5c6bcf:988aeb243027bdff6ad80c39')))  # anchor: 1 line(s) of LootPoint.cs, CG_SpawnLootAsync_d__23.AreItemsIntersecting
j = s.find(_resolve(s, _anchor('A1:1183:1:2:39:3280f9f4673d0383:3280f9f4673d038324f92b57:0083c7b821edae96c9e37a25')), i)  # anchor: 1 line(s) of LootPoint.cs, CG_SpawnLootAsync_d__23.CreatePolygon
if i < 0 or j < 0: raise SystemExit('225: AreItemsIntersecting not found')
body = s[i:j]
for old, new, what in [
    ('\t\t\t\t\t\t\t\tnum9 = num;\n', f'\t\t\t\t\t\t\t\tnum9 = num13; {TAG}: maxA = the projection when it has no value yet (was a stale local)\n', 'maxA'),
    (_anchor('A1:1128:2:0:22:958dada3558e4df8:1e68d0d44e76c129cf597e7a:3be418839924baedb814ce8d'), f'\t\t\t\t\t\t\t\tnum16 = num19; {TAG}: minB, the same\n', 'minB'),  # anchor: 2 line(s) of LootPoint.cs, CG_SpawnLootAsync_d__23.AreItemsIntersecting
    (_anchor('A1:1147:2:0:22:b87b427fa541c486:82e32187ddf1f68485a851b7:ca0009860599ec79910b1a17'), f'\t\t\t\t\t\t\t\tnum17 = num19; {TAG}: maxB, the same\n', 'maxB'),  # anchor: 2 line(s) of LootPoint.cs, CG_SpawnLootAsync_d__23.AreItemsIntersecting
]:
    if body.count(_resolve(body, old)) != 1: raise SystemExit(f'225: {what}: {body.count(_resolve(body, old))} matches')
    body = body.replace(_resolve(body, old), new)
s = s[:i] + body + s[j:]
write(P, s)
print('225: LootPoint.AreItemsIntersecting (maxA / minB / maxB seeds)')
