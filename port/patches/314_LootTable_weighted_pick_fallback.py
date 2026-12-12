"""LootTable.GetWeightedRandomEntry: the fall-through pick is the last entry (placeholder). RUNTIME (rare path).

The weighted pick walks the entries subtracting weights from total * random; when float rounding leaves the value
at or above the last weight the loop falls through to IL_00dd, which Rewind left as an address placeholder - a
NotSupportedException from loot generation (LootTable.GenerateLoot, Facility loot points) on that roll.

GetWeightedRandomEntry (0x4BEBFF8):
  0x4BEC098..0x4BEC0C4  for each entry: if (weight > value) return entry; value -= weight
  0x4BEC0C8  cbz w9 -> 0x4BEC0FC (raise IndexOutOfRange) when the array is empty
  0x4BEC0CC..0x4BEC0D8  entry = array[(len << 32) - (1 << 32) >> 29 = (len - 1) * 8] (the same array register)
  0x4BEC0DC  null -> NullReferenceException; 0x4BEC0E0 return entry.asset (+0x10, 32 bytes)
so the fall-through returns loot[loot.Length - 1] (an empty table throws IndexOutOfRangeException; the field is not
written in between, so reading `loot` again is the same array).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #314)'
P = 'Footlong.Content.Definitions/Footlong/Content/LootTable.cs'
if not os.path.exists(path(P)):
    print('314: no Footlong.Content.Definitions in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('314: already applied'); sys.exit(0)
old = _anchor('A1:118:1:0:173:18104ad7787062d9:18104ad7787062d97b62dfa1:18104ad7787062d97b62dfa1')  # anchor: 1 line(s) of LootTable.cs, LootTableEntry.GetWeightedRandomEntry
new = f'''			lootTableEntry2 = loot[loot.Length - 1]; {TAG}: the last entry (0x4BEC0CC..0x4BEC0D8)'''
if s.count(_resolve(s, old)) != 1:
    raise SystemExit(f'314: fall-through placeholder x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), new)
write(P, s)
print('314: LootTable.GetWeightedRandomEntry - fall-through returns the last entry')
