"""Explosions and the laser turret: the static sets cleared at the end of Explode, ForceExplosion's damage source,
GravSinkExplosion's and LaserTurret's damage summaries (see port/REPAIRS.md #215). RUNTIME.

StunExplosion.Explode (0x4E40D80), CryoExplosion.Explode (0x4E38054), ChaffExplosion.Explode (0x4E37120) end by
clearing the static sets they filled (klass->static_fields (+0xB8) + field offset, null check, HashSet.Clear
0x67FF3DC): Stun `_sosigs` (+0x8, 0x4E41288), Cryo `_sosigs` (+0x38, 0x4E389CC), Chaff `_overlapRBs` (+0x8,
0x4E37760) then `_overlapMachines` (+0x10, 0x4E37780) - the offsets are the dump's for those fields. Rewind left the
static loads opaque (`__load8((__load8((mN + 184L)) + K))`), so each of these grenades threw after applying its
effect and the sets kept every sosig / rigidbody they had ever touched (the next explosion re-applied to all of them).

ForceExplosion.Explode (0x4E4A804): this.damageSource (+0x4C, 0x108 bytes) is copied to the frame (0x4E4AE38) and
from there into the DamageSummary's source for DepleteMustard (0x4E4AF1C) and for DamageIntegrity (0x4E4AF84).
Rewind left both copies as `__Memcpy` Effects: overpressure damage to a sosig threw. Repaired: `.source = damageSource`.

GravSinkExplosion.Update (0x4E3A3A0..0x4E3A3D4): damage.amount = 100f, then memset(&damage + 4, 0, 0x13C) - every
other field zero - before DamageIntegrity. Repaired: damage = default with amount 100.

LaserTurret.Update (0x4DF6684..0x4DF66B0): the same block for the player - amount = damagePerSecond (+0x4C) *
damagePeriod (+0x50), memset(&damage + 4, 0, 0x13C), Player.Damage(damage). A turret laser on the player threw
instead of hurting. Repaired the same way.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// REPAIRED (port/REPAIRS.md #215)'
if not os.path.exists(path('Footlong/Footlong/StunExplosion.cs')):
    print('215: Footlong not in this tree'); sys.exit(0)
done = 0


def edit(rel, pairs):
    global done
    s = read(rel)
    if TAG in s:
        return
    for old, new, what in pairs:
        if s.count(old) != 1: raise SystemExit(f'215: {rel}: {what} x{s.count(old)}')
        s = s.replace(old, new)
    write(rel, s)
    done += 1


edit('Footlong/Footlong/StunExplosion.cs', [('''			long num12 = 173620904L;
			long num13 = __Rewind.Opaque<long>("__load8(m3)");
			if (__Rewind.Opaque<int>("__load4((t39 + 228L))") == 0)
			{
				long num14 = __Rewind.Opaque<long>("__load8(m3)");
			}
			else
			{
				long num14 = num13;
			}
			__Rewind.Opaque<HashSet<Sosig>>("__load8((__load8((m4 + 184L)) + 8L))").Clear();
''', f'''			_sosigs.Clear(); {TAG}: statics+0x8 (0x4E41288)
''', 'Stun _sosigs.Clear')])
edit('Footlong/Footlong/CryoExplosion.cs', [('''			long num12 = 173582576L;
			long num13 = __Rewind.Opaque<long>("__load8(m5)");
			if (__Rewind.Opaque<int>("__load4((t63 + 228L))") == 0)
			{
				long num14 = __Rewind.Opaque<long>("__load8(m5)");
			}
			else
			{
				long num14 = num13;
			}
			__Rewind.Opaque<HashSet<Sosig>>("__load8((__load8((m6 + 184L)) + 56L))").Clear();
''', f'''			_sosigs.Clear(); {TAG}: statics+0x38 (0x4E389CC)
''', 'Cryo _sosigs.Clear')])
edit('Footlong/Footlong/ChaffExplosion.cs', [('''			long num13 = 173579840L;
			long num14 = __Rewind.Opaque<long>("__load8(m4)");
			if (__Rewind.Opaque<int>("__load4((t45 + 228L))") == 0)
			{
				long num15 = __Rewind.Opaque<long>("__load8(m4)");
			}
			else
			{
				long num15 = num14;
			}
			__Rewind.Opaque<HashSet<Rigidbody>>("__load8((__load8((m5 + 184L)) + 8L))").Clear();
			__Rewind.Opaque<HashSet<IDamagableMachine>>("__load8((__load8((__load8(m4) + 184L)) + 16L))").Clear();
''', f'''			_overlapRBs.Clear(); {TAG}: statics+0x8 (0x4E37760)
			_overlapMachines.Clear(); {TAG}: statics+0x10 (0x4E37780)
''', 'Chaff Clear')])
edit('Footlong/Footlong/ForceExplosion.cs', [('''										value.amount = amount;
										__Rewind.Effect("__Memcpy((__frame() | 4L), __frame(), 264L)");
''', f'''										value.amount = amount;
										value.source = damageSource; {TAG}: this+0x4C, 0x108 bytes (0x4E4AF1C)
''', 'Force DepleteMustard source'), ('''												damage.amount = amount;
												__Rewind.Effect("__Memcpy((__frame() | 4L), __frame(), 264L)");
''', f'''												damage.amount = amount;
												damage.source = damageSource; {TAG}: this+0x4C, 0x108 bytes (0x4E4AF84)
''', 'Force DamageIntegrity source')])
edit('Footlong/Footlong/GravSinkExplosion.cs', [('''													damage.amount = 100f;
													__Rewind.Effect("__Memset((__frame() | 4L), 0L, 316L)");
''', f'''													damage = default(DamageSummary); {TAG}: memset(&damage + 4, 0, 0x13C) after amount (0x4E3A3BC)
													damage.amount = 100f;
''', 'GravSink damage')])
rel = 'Footlong/Footlong/LaserTurret.cs'
s = read(rel)
if TAG not in s:
    old = '__Rewind.Effect("__Memset((__frame() | 4L), 0L, 316L)");'
    prev = 'damage.amount = damagePerSecond * damagePeriod;'
    if s.count(old) != 1 or s.count(prev) != 1: raise SystemExit('215: LaserTurret damage block not found')
    i = s.index(prev)
    ls = s.rfind('\n', 0, i) + 1
    ind = s[ls:i]
    j = s.index(old)
    je = s.index('\n', j)
    if s[s.index('\n', i) + 1:j].strip() != '': raise SystemExit('215: LaserTurret block not contiguous')
    s = s[:ls] + f'{ind}damage = default(DamageSummary); {TAG}: memset(&damage + 4, 0, 0x13C) after amount (0x4DF66A0)\n{ind}{prev}' + s[je:]
    write(rel, s)
    done += 1
print(f'215: explosions and laser turret: {done} file(s) patched')
