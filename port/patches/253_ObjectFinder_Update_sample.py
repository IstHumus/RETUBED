"""ObjectFinder<T>.Update(Vector3): the second NavMesh.SamplePosition writes the static `sample` (see port/REPAIRS.md
#253). RUNTIME.

The shared instantiation (ObjectFinder<__Canon>.Update, 0x74251A4; its only direct call into AIManager.GetPathLength
is at 0x74257FC) samples both ends of the path into the same static NavMeshHit: both calls pass
x0 = rgctx(klass)->static_fields (klass +0xC0 -> +0x40 -> +0xB8), i.e. &sample (the class's only static, offset 0):
  0x74254AC  NavMesh.SamplePosition(myPosition, out sample, 3f, -1)      (x0 = [klass + 0xB8], 0x7425498)
  0x7425514  NavMesh.SamplePosition(position, out sample, 3f, -1)        (x0 = [klass + 0xB8], 0x7425500)
and reads sample.position back from the same address after each (0x74254D4, 0x7425538). Rewind wrote the second
`out` argument as a dereference of an opaque load (`*(NavMeshHit*)__Rewind.Opaque<long>("__load8(...)")`) and kept
the class-initialization checks as `long num43/num44 = __Rewind.Opaque<long>("__klass()")` locals nobody reads; both
throw. Every ObjectFinder with requireNavMeshPath (SosigBehaviorTriggerAlarm, EnterGrinder, Plinking) failed there.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/AI/ObjectFinder_1.cs'
if not os.path.exists(path(P)):
    print('253: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #253)'
if _resolve(s, TAG) in s:
    print('253: already applied'); sys.exit(0)
EDITS = [
    (_anchor('A1:257:1:4:146:763a016558c3bd85:763a016558c3bd85afd32cea:6b010c3c1b403e7fb655dd28'),  # anchor: 1 line(s) of ObjectFinder_1.cs, ObjectFinder.Update
     f'if (NavMesh.SamplePosition(position, out sample, 3f, -1)) {TAG}: x0 = &sample, the class static (0x7425500)'),
    (_anchor('A1:241:1:5:140:9bd0d206fe4f066e:9bd0d206fe4f066e6c1228cd:f096fb9c5f3fc2b05023ba48'),  # anchor: 1 line(s) of ObjectFinder_1.cs, ObjectFinder.Update
     f'{TAG}: class-initialization check (klass +0x135) dropped'),
    (_anchor('A1:245:1:5:19:a433c4f7002c3457:a433c4f7002c3457e839014a:6f12cdfce0d4b664d2a838b5'), f'{TAG}: (unused)'),  # anchor: 1 line(s) of ObjectFinder_1.cs, ObjectFinder.Update
    (_anchor('A1:249:1:5:48:1cd76ffbbbe0f633:1cd76ffbbbe0f6335762eac4:781a111f7c0e459e10d251e6'), f'{TAG}: class-initialization check dropped'),  # anchor: 1 line(s) of ObjectFinder_1.cs, ObjectFinder.Update
]
for old, new in EDITS:
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'253: expected text not found exactly once: {old[:60]}')
    s = s.replace(_resolve(s, old), new)
write(P, s)
print('253: ObjectFinder<T>.Update samples the target into the static NavMeshHit')
