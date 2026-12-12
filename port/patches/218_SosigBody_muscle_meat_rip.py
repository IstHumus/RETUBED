"""SosigBody.BodyPhysics: the muscle-meat rip (see port/REPAIRS.md #218). RUNTIME.

0x500DEC4. When both of the player's hands hold links of the sosig (count == 2, 0x500E598), the machine calls
SosigBody.get_PlayerHasMuscleMeat (0x500E5A0, a private instance property of the same class; x0 is not set because
the getter does not read `this`) and then tests muscleMeatRipCooldown. Rewind took the stale register for the
receiver (`__Rewind.Reference<SosigBody>(isBeingHeld ? 1 : 0)`), so every frame a player held a sosig with both
hands threw. The only receiver C# can have is this body.

When a joint's force exceeds the rip force, the damage for SeverLink is: source = Singleton<Player>.I.GetDamageSource()
(0x4D0FBA8, sret sp+0x220, copied to the frame at 0x500E734 and into damage+4 at 0x500E7B0), amount = 100,
position = the link's position, collider / normal / direction zero. Rewind discarded the GetDamageSource result and
left the copy as a `__Memcpy` Effect. Repaired: damage.source = that source.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/AI/SosigBody.cs'
if not os.path.exists(path(P)):
    print('218: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #218)'
if _resolve(s, TAG) in s:
    print('218: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'218: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:3052:2:0:129:6b1515fc9aae71d1:e509955c38b3d5d3cc8d28fb:bcd4fcb0d6ed1d40635ca545'), f'''							if (num49 != 2 || !PlayerHasMuscleMeat || (bool)muscleMeatRipCooldown) {TAG}: get_PlayerHasMuscleMeat on this body (0x500E5A0)
''', 'muscle meat receiver')  # anchor: 2 line(s) of SosigBody.cs, of.BodyPhysics
sub(_anchor('A1:3142:2:0:33:cb2398a8db655619:d50cd83492b3a1f3b15b953f:48c7bcf0ff1d39f9535cba91'), f'''												DamageSource ripSource = i.GetDamageSource(); {TAG}: sret sp+0x220 (0x500E724)
''', 'GetDamageSource')  # anchor: 2 line(s) of SosigBody.cs, of.BodyPhysics
sub(_anchor('A1:3176:3:0:110:fbfe63fae40bac6f:6ee4a4422c36dd8a01eebb0d:8246727bf91e18e8ad9808e9'), f'''												damage.amount = 100f;
												damage.source = ripSource; {TAG}: memcpy(damage + 4, source, 0x108) (0x500E7B0)
''', 'damage source')  # anchor: 3 line(s) of SosigBody.cs, of.BodyPhysics
write(P, s)
print('218: SosigBody.BodyPhysics muscle-meat rip')
