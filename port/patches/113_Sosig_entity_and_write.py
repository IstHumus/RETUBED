"""Sosig: its AI entity and what it writes there (see port/REPAIRS.md #113). RUNTIME. Runs after 099.

* Sosig.Start builds the sosig's AI entity: AISystem.Spawn().WithComponent(...).WithWriter(...)...WithComponent(ArmedComp)
  .WithThink(...).WithChild(sensors). Two placeholders threw halfway through - the AIVisual copy
  (`__struct_bits(t31)`, t31 = aiVisual: a one-float struct) and the finished build's entity
  (`__struct_from_value(t52.Entity...)`, t52 = the last build) - after the writer was registered but before
  ArmedComp was added, so every AI write tick then threw "A component with type:null has not been added to the
  entity" (~2,000 per minute with a few sosigs in a Facility level) and the sosigs had no brain or sensors.
* Sosig.Write: three bools the call `CheckForWeapons(out melee, out firearm)` and the aim struct left side by side
  were read as one register: armedFirearm = holdingFirearm, firearmAimA.present = aim.present (they were read as
  bits 8 and 32 of holdingMelee).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #113)'
P = os.path.join('Footlong', 'Footlong', 'Sosig.cs')
s = read(P)
reps = [
    (_anchor('A1:348:1:4:65:f868f0a29c4d14df:f868f0a29c4d14df76e01159:e3d38e841b2a368f53317329'), 'visual = aIVisual; ' + TAG),  # anchor: 1 line(s) of Sosig.cs, SavedState.Start
    (_anchor('A1:369:1:5:141:0b14f1376d94166f:0b14f1376d94166ffff19459:a083bff103e3f47e4819a0e0'),  # anchor: 1 line(s) of Sosig.cs, SavedState.Start
     'entity = aIBuild10.Entity; ' + TAG),
    (_anchor('A1:563:1:3:72:46a1d24892d0d802:46a1d24892d0d802a621c385:ccda298b29690a7c0a43fae1'), 'componentData.armedFirearm = holdingFirearm; ' + TAG),  # anchor: 1 line(s) of Sosig.cs, SavedState.Write
    (_anchor('A1:564:1:3:80:f40fcea266729c38:f40fcea266729c3800857c95:61f641fdcb3c227afa0e56e1'), 'componentData.firearmAimA.present = aim.present; ' + TAG),  # anchor: 1 line(s) of Sosig.cs, SavedState.Write
]
for old, new in reps:
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'113: not found: {old[:60]}')
    s = s.replace(_resolve(s, old), new)
write(P, s)
print(f'113: Sosig entity build and Write: {len(reps)} sites')
