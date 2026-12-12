"""ColliderBoundsCache.Rebuild stores the computed local bounds into LocalBounds. RUNTIME.

ColliderBoundsCache (GetOrAdd(gameObject)) caches an object's collider bounds; WorldBounds is built from the eight
corners of LocalBounds and is read by GridStorage (storable placement, GridStorage.cs `ColliderBoundsCache.GetOrAdd(
storable.gameObject).WorldBounds`) and InteractionHand (distance grab). Machine code ColliderBoundsCache::Rebuild
0x4D45980 ends (both the colliders loop exit, b.ge 0x4D45D30 @0x4D45C08, and the no-collider path) with
  4d45d30  str  d11, [x19, #0x20]   ; <LocalBounds>k__BackingField.center.xy
  4d45d38  str  s12, [x19, #0x28]   ;                              center.z
  4d45d40  stur d10, [x19, #0x2c]   ;                              extents.xy
  4d45d48  str  s13, [x19, #0x34]   ;                              extents.z
Rewind wrote the two member stores into local copies of the property (`Bounds localBounds = LocalBounds;
localBounds.center = ...;`) that are never written back, so LocalBounds stayed default (zero) and every WorldBounds
collapsed to a point at the object's origin. Fix: write each copy back through the setter (struct modified on a
copy, class J).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 509
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/ColliderBoundsCache.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = (_anchor('A1:375:5:0:175:4a938e1fc2c06b68:105d1406e059fdc689965310:d80e1d96882c144b3a449a06'))  # anchor: 5 line(s) of ColliderBoundsCache.cs, ColliderBounds.Rebuild
NEW = ('\t\t\tBounds localBounds = LocalBounds;\n'
       '\t\t\tlocalBounds.center = new Vector3(x7, y7, z5);\n'
       f'\t\t\tLocalBounds = localBounds; {TAG}: str d11 / str s12 -> [x19, #0x20] @0x4D45D30\n'
       '\t\t\tBounds localBounds2 = LocalBounds;\n'
       '\t\t\tlocalBounds2.extents = new Vector3(x8, y8, z6);\n'
       f'\t\t\tLocalBounds = localBounds2; {TAG}: stur d10 / str s13 -> [x19, #0x2c] @0x4D45D40\n')
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, OLD))}')
write(REL, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: ColliderBoundsCache.Rebuild stores LocalBounds')
