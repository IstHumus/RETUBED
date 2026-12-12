"""HandGrenade.Update: the threaded cap gets the same held grab point as the pins (see port/REPAIRS.md #210). RUNTIME.

HandGrenade.Update (0x4E3B380) re-read against the machine code. The method finds the held main grab point
(0x4E3B434..0x4E3B490: first mainGrab[i] whose IsBeingHeld, grenadeHeld = i < mainGrab.Length), then calls
safetyPin.Update(held, grabPoint, true) and spoonPin.Update(held, grabPoint, !hasSafetyPin || safetyPin.Pulled)
(Pin.Update 0x4E3C00C, x2 = x20 = grabPoint), then cap.Update(held, ...) (ThreadedCap.Update 0x4E3CA4C) with x2 not set
at the call (0x4E3B508..0x4E3B518): ThreadedCap.Update never reads x2 (it keeps x0/w1 only; every later use of x2
is a write), so the compiler dropped the dead argument. Rewind read the stale register as an object
(`__Rewind.Reference<GrabPoint>(bits)`, "a number used as an object") and threw every frame for every grenade with a
cap - 36,270 times in boot_rg_fac.log. The C# argument is the held grab point, as for the pins; since the callee
ignores it, the value has no effect.

The rest of Update matches the machine code (checked): the spoon spring / MoveTowards and clamp, the fuze engage and
spoon-detach sign tests (fccmp), the detached spoon's Rigidbody (mass 0xDC; velocity = rotation * (cross(com, axis) *
v * Deg2Rad (0x19AE94C) * 0.5) + grenade velocity; angular = rotation * axis * same), the ribbon pin (timer 0x28C vs
0x7C, threshold 0x80 on |v| + |w|; detached pin velocity v - cross(fwd, w) / 2pi (0x19AE200), spin (axis . w) * 0.5),
EngageFuze on every detach path, the timer fuze (MoveTowards to 0, Detonate at <= 0) and the impact fuze timer.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/HandGrenade.cs'
if not os.path.exists(path(P)):
    print('210: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #210)'
if _resolve(s, TAG) in s:
    print('210: already applied'); sys.exit(0)
old = _anchor('A1:1396:2:0:71:7522cf49f7e16111:b4575b9b5428e81e92056aa4:1bdb6a0dc62c47ba36a67488')  # anchor: 2 line(s) of HandGrenade.cs, CG_BounceCoroutine_d__63.Update
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'210: cap call x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''				cap.Update(num4 + -4 < num5, grenadeHeldGrabPoint); {TAG}: x2 is dead in ThreadedCap.Update (0x4E3CA4C)
''')
write(P, s)
print('210: HandGrenade.Update cap argument')
