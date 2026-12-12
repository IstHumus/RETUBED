"""Player.ProjectileHit's damage summary and Player.StatusEffectAdded's call (see port/REPAIRS.md #214). RUNTIME.

ProjectileHit (0x4D0EF90): `HitToDamageSummary(hs)` (0x4D0F0C8, sret sp+0x2E8), then memcpy 0x13C bytes from
sret+4 into a zeroed frame block (0x4D0F0D4: everything after `amount` - source, collider, position, normal,
direction); later, when the scaled damage is > 0, that block is copied to the DamageSummary passed to Damage (memcpy
0x13C at 0x4D0F264) and its amount set to the damage (str s12 at 0x4D0F280). Rewind discarded the HitToDamageSummary
result and left both copies as `__Memcpy` Effects, so every bullet that reached a player hitbox threw before the
player took damage. Repaired: damage = the summary, then damage.amount = the damage.

StatusEffectAdded (0x4D11564): when the effect's def has HandsVfx (InternalReference != null and AssetGuid not empty)
it tail-calls AddStatusEffectVfx (`b 0x4D115C0`, an async void method whose state machine stores neither `this` nor
its argument, so x0/x1 are left as they are). Rewind turned the receiver into `__Rewind.Reference<Player>(...)` and the
argument into null. The C# call is `AddStatusEffectVfx(statusEffect)` on this player.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/Player.cs'
if not os.path.exists(path(P)):
    print('214: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #214)'
if _resolve(s, TAG) in s:
    print('214: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'214: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:3513:4:0:129:7ca08e4e6c5446ee:530ed70992c101c40c30ebf7:d369bb1265d316f38a61d10e'), f'''			HitSummary hit = hs;
			DamageSummary hitDamageSummary = DamageCalculator.HitToDamageSummary(hit); {TAG}: sret sp+0x2E8, its 0x13C bytes after amount kept
''', 'summary')  # anchor: 4 line(s) of Player.cs, of.ProjectileHit
sub(_anchor('A1:3578:3:0:87:d54477f55627464f:c607bdf429763e5a361e2b75:c441d6d84a4f628585f59b44'), f'''				damage = hitDamageSummary; {TAG}: memcpy(damage + 4, kept, 0x13C)
				damage.amount = num9;
''', 'damage copy')  # anchor: 3 line(s) of Player.cs, of.ProjectileHit
sub(_anchor('A1:4606:2:0:72:fc578c0969e85f17:b661a1b9174e6665f2279ee7:717f8b09a2613d515cdb8b07'), f'''					AddStatusEffectVfx(statusEffect); {TAG}: tail call b 0x4D115C0 on this player
''', 'AddStatusEffectVfx')  # anchor: 2 line(s) of Player.cs, of.StatusEffectAdded
write(P, s)
print('214: Player.ProjectileHit damage summary, StatusEffectAdded call')
