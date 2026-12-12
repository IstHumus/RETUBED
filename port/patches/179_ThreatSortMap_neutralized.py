"""ThreatSortMap.Value: a neutralized combat target scores 0 (see port/REPAIRS.md #179). RUNTIME. After 175 (sosigs
with behaviors rank threats).

0x5000F60: entity = result.LastObs.Entity (ObsResults.get_LastObs, first 8 bytes); x0 =
manager.GetComponentData<CombatTargetableComp>(entity) (0x5E7E318, the 8-byte struct returned in x0);
`tbnz x0, #32, 0x500121C` -> return 0f. CombatTargetableComp (dump) is { UnityObjectRef<Transform> targetTransform
@0; bool neutralized @4 }, so bit 32 of the returned value is `neutralized`. Rewind kept the struct as a number
(`__struct_bits(...) & 0x100000000`) behind an Opaque, so ranking any observed target threw.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/AI/ThreatSortMap.cs'
if not os.path.exists(path(P)):
    print('179: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #179)'
if _resolve(s, TAG) in s:
    print('179: already applied'); sys.exit(0)
old = _anchor('A1:28:2:0:121:169bcdf8001a52d5:4fb71f7f0d0b1023cc601b21:21e94d0de68df1a0d64f26cc')  # anchor: 2 line(s) of ThreatSortMap.cs, ThreatSortMap.Value
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'179: neutralized test x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''			if (!entityManager.GetComponentData<CombatTargetableComp>(entity).neutralized) {TAG}: tbnz x0, #32 (bool at offset 4)
''')
write(P, s)
print('179: ThreatSortMap.Value neutralized test')
