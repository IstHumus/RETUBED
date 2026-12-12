"""SosigBehavior.WeaponChooser.FindBestWeapon: WeaponPriority on the chooser itself (see port/REPAIRS.md #176). RUNTIME.
After 175 (reached once sosigs spawned by SpawnSosigAsync get their weapons and behaviors).

0x5004848 (an instance method of the nested class WeaponChooser: x20 = this, `ldrb w8, [x20, #0x10]` is gunsOnly):
for each of brain.GetMyWeapons() (skipping non-firearms when gunsOnly) it copies the 80-byte CombatContext into a
CombatContext? on the frame and calls WeaponChooser.WeaponPriority (0x50049EC, a private instance method of the same
class) with x1 = weapon, x2 = &context?. x0 at the call is left holding the memcpy result (a frame address) because
WeaponPriority never reads `this`; Rewind took that for the receiver and wrote `__Rewind.Opaque<WeaponChooser>(
"__frame()").WeaponPriority(...)` (a lost receiver, as in #144). The only receiver C# can have here is `this`.
Without it every combat behavior's weapon choice threw, so an armed sosig never picked a weapon.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/AI/SosigBehavior.cs'
if not os.path.exists(path(P)):
    print('176: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #176)'
if _resolve(s, TAG) in s:
    print('176: already applied'); sys.exit(0)
old = _anchor('A1:232:2:0:98:cbd24a580c738c74:3f31834b621e17f05f9c5ae1:792bc3efe38eef6084004f3f')  # anchor: 2 line(s) of SosigBehavior.cs, WeaponChooser.FindBestWeapon
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'176: receiver x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''							float num3 = WeaponPriority(weapon, context2); {TAG}: the chooser itself (x20)
''')
write(P, s)
print('176: SosigBehavior.WeaponChooser.FindBestWeapon WeaponPriority receiver')
