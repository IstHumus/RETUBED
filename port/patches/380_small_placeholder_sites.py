"""Six one-placeholder sites, each read off Rewind's own decoding of the instruction it could not type
(see port/REPAIRS.md #380). RUNTIME.

1. SimpleItemSpawner.SpawnItem (Hub/range spawners): `doNotAutoStore2 = __Rewind.Reference<DoNotAutoStore>(bits)` on the
   branch that adds no DoNotAutoStore - a register Rewind merged into a local that is never read afterwards; it threw
   on every spawn without addDoNotAutoStore. -> null.
2. HoldRoom.FindNearbyCellRecursive (PCG): the neighbor coordinate is coord + DirectionToOffset(dir); Rewind built it
   as 64-bit halves, `((struct_bits(offset) & hi) + bits(coord)) & hi | (uint)(offset.x + coord.x)`, with the offset's
   bits opaque. -> the same halves from offset.y + coord.y and offset.x + coord.x.
3. GridLightmap.RecordMarkActiveTiles, its readback callback: `__load4(t3.m_Buffer)` is the first uint of the
   NativeArray<uint> it just read (the active-tile counter copied into args[0] by CopyCounterValue). -> (int)data[0].
4. RawSphericalHarmonicsL2.Equals(object) (0x4E1DFC8): `__Memcpy(__frame(), __unboxed(), 108L)` copies the unboxed
   0x6C-byte struct into the local compared with `this`. -> b = (RawSphericalHarmonicsL2)obj.
5. SosigBrain.ScavengableWeapon.Null(): a struct holding one Entity, built from Entity.Null ("could not rebuild
   ScavengableWeapon from a Unity.Entities.Entity"). -> new ScavengableWeapon(Entity.Null).
6. ChallengeSO.CreateNewChallenge(string) (content-authoring helper; called only by CreateNewChallenge(LocalizedString)):
   after Array.Resize the store at Challenges + (Length - 1) * 8 + 0x20 is the new definition (t0, CreateInstance's
   result). -> Challenges[Challenges.Length - 1] = challengeDefinition.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 380
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
SITES = [
    ('Footlong/Footlong/SimpleItemSpawner.cs',
     _anchor('A1:241:1:5:59:64c412e9d3724721:64c412e9d3724721bf24231f:35c4ecb8dbb301816942e298'),  # anchor: 1 line(s) of SimpleItemSpawner.cs, CG_SpawnItemAsync_d__15.SpawnItem
     f'doNotAutoStore2 = null; {TAG}: no DoNotAutoStore on this branch; the local is never read'),
    ('Footlong/Footlong/HoldRoom.cs',
     _anchor('A1:455:1:5:195:97e52c3e759d4699:97e52c3e759d4699a9a6550a:0d4b09241e19dda67b5d7ef8'),  # anchor: 1 line(s)
     f'ulong num6 = ((ulong)(uint)(vector2Int.y + coord.y) << 32) | (uint)(vector2Int.x + coord.x); {TAG}: coord + offset, as 64-bit halves'),
    ('Footlong/Footlong/PCG/GridLightmap.cs',
     _anchor('A1:782:1:5:56:4fb064de7d5d5b4a:4fb064de7d5d5b4ac7f42f2a:bd64441201d722e9cf5cecf5'),  # anchor: 1 line(s) of GridLightmap.cs, CG_SampleHallLightmap_d__56.RecordMarkActiveTiles
     f'int num5 = (int)data[0]; {TAG}: the first uint of the readback'),
    ('Footlong/SHTools/RawSphericalHarmonicsL2.cs',
     _anchor('A1:1403:1:4:58:90f1e47c728fac9c:90f1e47c728fac9cc3b7a329:865f1bd788f24c2b6c18ed83'),  # anchor: 1 line(s) of RawSphericalHarmonicsL2.cs, RawSphericalHarmonicsL2.Equals
     f'b = (RawSphericalHarmonicsL2)obj; {TAG}: the unboxed 0x6C bytes'),
    ('Footlong/Footlong/AI/SosigBrain.cs',
     _anchor('A1:299:1:4:84:9dac60325787bacd:9dac60325787bacdb710e3ec:530446ff51815b79c3246200'),  # anchor: 1 line(s) of SosigBrain.cs, ScavengableWeapon.Null
     f'return new ScavengableWeapon(Entity.Null); {TAG}'),
    ('Footlong/Footlong/ChallengeSO.cs',
     _anchor('A1:283:1:3:172:8e0e31017eda23ae:8e0e31017eda23ae6edb86ee:1af35a194015155227b7b38b'),  # anchor: 1 line(s) of ChallengeSO.cs, PrefabDefinition.CreateNewChallenge
     f'Challenges[Challenges.Length - 1] = challengeDefinition; {TAG}: the slot Array.Resize added'),
]
if not os.path.exists(path(SITES[0][0])):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
done = 0
for rel, old, new in SITES:
    s = read(rel)
    if _resolve(s, new) in s:
        continue
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'{N}: {rel}: expected text not found once: {old[:60]}')
    write(rel, s.replace(_resolve(s, old), new))
    done += 1
print(f'{N}: {done} small placeholder sites')
