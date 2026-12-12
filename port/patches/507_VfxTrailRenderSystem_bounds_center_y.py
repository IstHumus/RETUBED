"""VfxTrailRenderSystem.OnUpdate: each trail's draw bounds keep their real center.y. RUNTIME.

Bullet / tracer trails (Footlong.Ballistics) are drawn from _activeTrails with the bounds read from the entity's
VfxTrailBounds (VfxTrailRenderData.Draw(camera, trail, bounds, segmentCount)). Machine code
VfxTrailRenderSystem::OnUpdate 0x4BCEC80:
  4bcf090  ldr q0, [x0]           ; center.x, center.y, center.z, extents.x  (16 bytes at once)
  4bcf09c  ldr x8, [x0, #0x10]    ; extents.y, extents.z
  4bcf0c4  str q0, [sp, #0x150] ; 4bcf0d0 str x8, [sp, #0x160]   -> the tuple's Bounds, copied whole
Rewind rebuilt the center through a reused int local: `Int32BitsToSingle((int)((uint)entityStartIndex >> 32))`
where entityStartIndex held center.x's bits. A C# shift of a 32-bit value by 32 is a shift by 0 (#083 class), so
the bounds' center.y was center.x: trails could be culled while on screen (or drawn while off screen). Fix:
center.y from the bounds.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 507
TAG = f'// REPAIRED (port/REPAIRS.md #{N}): ldr q0, [x0] @0x4BCF090 copies center.y'
REL = 'Footlong.Ballistics/Footlong/Ballistics/VfxTrailRenderSystem.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong.Ballistics not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = (_anchor('A1:357:2:7:149:73f8b2a181304c6d:437d18f27572e38b07b18506:3d6171342d95728d625293b0'))  # anchor: 2 line(s) of VfxTrailRenderSystem.cs, TypeHandle.OnUpdate
NEW = ('item.center = new Vector3(BitConverter.Int32BitsToSingle(entityStartIndex), '
       f'valueRO.Value.center.y, z); {TAG}\n')
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, OLD))}')
write(REL, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: VfxTrailRenderSystem.OnUpdate keeps each trail bounds center.y')
