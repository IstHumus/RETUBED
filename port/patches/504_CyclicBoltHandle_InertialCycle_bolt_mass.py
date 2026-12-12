"""CyclicBoltHandle.BoltInertialCycle: the bolt mass is read on every path, so gravity acts on a resting bolt. RUNTIME.

BoltInertialCycle computes the force on a bolt from the gun's acceleration (only while the bolt is already moving
inertially) minus gravity * bolt mass (always). Machine code CyclicBoltHandle::BoltInertialCycle 0x4F06314:
  4f063e4  ldr x0, [x20, #0x20] ; ldr w1, [x20, #0x28] ; blr (vtable +0x2B8)   ; firearm.GetCyclicBolt(boltIndex)
  4f0640c  bl  CyclicBolt::get_MassKg      ; 4f06418 str q0, [sp, #0x20]   (unconditional, before the stiction test)
  4f06558  ldrb w8, [x20, #0x134] ; cbz w8 -> 4f06584                       ; inertialMoving?
  join 4f065cc: 4f065d0 fmul s13, s3, s13 (gravity.z * mass) ; 4f065d8 fmul v15.2s, v0.2s, v3.s[0] (gravity.xy * mass)
           q3 = [sp, #0x20] = the mass on BOTH paths (0x4F06560 / 0x4F06588)
Rewind kept `num = firearmBase.GetCyclicBolt(boltIndex).MassKg` inside the inertialMoving branch, with num = 0f on
the other, so a bolt at rest felt no gravity (force and friction from gravity were 0 until something else started
it moving). Fix: read the mass where the machine code does (after CompoundItemMassKg, before transform.rotation)
and drop the in-branch read (one-path assignment, #491 class).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 504
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/FirearmModules/CyclicBoltHandle.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
A_OLD = (_anchor('A1:2117:4:0:158:c6572f2c42160163:6b3235c4fb6d0f03b554a140:338637d718cec572c2fb127b'))  # anchor: 4 line(s) of CyclicBoltHandle.cs, CyclicEvent.BoltInertialCycle
A_NEW = ('\t\t\tfloat compoundItemMassKg = firearm.virtualRigidbody.CompoundItemMassKg;\n'
         '\t\t\tFirearmBase firearmBase = firearm;\n'
         f'\t\t\tnum = firearmBase.GetCyclicBolt(boltIndex).MassKg; {TAG}: get_MassKg @0x4F0640C on every path\n'
         '\t\t\tQuaternion rotation = transform.rotation;\n')
B_OLD = (_anchor('A1:2146:4:0:83:73fedc282c2d1912:164273706e0a2b506337f44c:257fc4e54e00cadf48e05fef'))  # anchor: 4 line(s) of CyclicBoltHandle.cs, CyclicEvent.BoltInertialCycle
B_NEW = ('\t\t\tif (inertialMoving)\n\t\t\t{\n'
         f'\t\t\t\t{TAG}: the mass is read above (q3 at the join 0x4F065CC on both paths)\n')
for old, new in ((A_OLD, A_NEW), (B_OLD, B_NEW)):
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, old))}: {old.strip()[:100]}')
    s = s.replace(_resolve(s, old), new)
write(REL, s)
print(f'{N}: CyclicBoltHandle.BoltInertialCycle reads the bolt mass on every path')
