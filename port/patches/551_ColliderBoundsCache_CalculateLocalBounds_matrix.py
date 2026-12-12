"""ColliderBoundsCache.CalculateLocalBounds multiplies the WHOLE body matrix with the collider's. RUNTIME.

CalculateLocalBounds(collider, bodyWorldToLocal, out bounds) takes a 64-byte Matrix4x4 by value and computes
bodyWorldToLocal * collider.transform.localToWorldMatrix. Rewind split the by-value copy of the argument in two: the
first 24 bytes (m00, m10, m20, m30, m01, m11 - the size of a Bounds) went into a dead local `bounds2`
(`bounds2.center = new Vector3(bodyWorldToLocal.m00, .m10, .m20); bounds2.extents = new Vector3(.m30, .m01, .m11);`)
and only the other ten fields into the matrix that is multiplied, so six fields of it were 0: the local x and y of
every collider bound lost the terms with the body's world x / y. Harmless while LocalBounds was never stored; since
#509 stores it, LocalBounds.center was wrong by roughly the object's world position, and IStorage.
CheckForHoveringOverStorage (the box a held item is tested with against slots: Physics.OverlapBoxNonAlloc at
transform.TransformPoint(LocalBounds.center)) landed meters away: no slot highlighted, vibrated or took an item, and
wearables could not be put on by dropping them at the body (user report 2026-12-09, first headset session with #509).
Fix: multiply the argument itself.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 551
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/ColliderBoundsCache.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(REL)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = '\t\t\tMatrix4x4 matrix4 = matrix4x * localToWorldMatrix;\n'
NEW = f'\t\t\tMatrix4x4 matrix4 = bodyWorldToLocal * localToWorldMatrix; {TAG}: the by-value argument, all 16 fields (Rewind sent the first 24 bytes into a dead Bounds local)\n'
if s.count(OLD) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(OLD)}')
write(REL, s.replace(OLD, NEW))
print(f'{N}: ColliderBoundsCache.CalculateLocalBounds multiplies the whole body matrix')
