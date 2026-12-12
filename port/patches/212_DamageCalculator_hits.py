"""DamageCalculator: the per-hit ProjectileEvent reads, CalculateBallisticSosigDamage's result, and
CalculateShockwaveSosigDamage (see port/REPAIRS.md #212). RUNTIME.

1. Per-hit reads. Every `hit.Hits[i].X` in HitToDamageSummary (0x5064264), CalculateBallisticDamage (0x5064410),
   CalculateBallisticDamageWithShell (0x50646F4), CalculateBallisticPlayerDamage (0x5064A80) and
   CalculateBallisticSosigDamage (0x5064D1C) is compiled as `memmove(frame, Hits.m_Buffer + i * 0x78, 0x78)` (bl
   0x9D9AF70) followed by the property getter on that frame slot (get_KineticEnergyImparted / ...Core / ...Shell,
   get_MomentumImparted..., get_HitCollider), with the buffer reloaded each time. Rewind left each copy as a
   `__Memcpy` Effect, so the first bullet that hit anything with a damage receiver threw. Repaired: `local =
   hit.Hits[(int)i];` before each read (the #069 precedent for ProjectileCbHitSend). The fifth copy in the sosig loop
   (0x506503C) feeds VelocityAfter (frame+0x20..0x28) squared-length < 0.01 (0x19AE618) or MassAfter (+0x34) == 0 ->
   the "all hits passed through" flag clears; Rewind had lost the vector (`value`/`num` never assigned).

2. CalculateBallisticSosigDamage's result (0x5065298..0x50654B0). The machine builds the SosigDamage in a zeroed frame
   block: summary = HitToDamageSummary(hit) (0x5065344, sret = the block), ignored = 0, exitWound (+0x141) = the
   pass-through flag, integrityDamage (+0x144), staggerDamage (+0x148) = scale * (s * linkStats.staggerDamageMultiplier)
   and headTrauma (+0x154) = scale * (s * linkStats.headTraumaDamageMultiplier) where s is the stagger impulse
   (7.5 sqrt(momentum) + 3 e^1.5, zeroed when not finite), mustardLossInstant (+0x14C), mustardBleed (+0x150) =
   penetrated ? damage * 0.1 (0x19AE78C) * linkStats.mustardBleedMultiplier : 0, impactStrengthNormalized (+0x158) =
   sqrt(clamp01(energy / 115)), hasVisualDamage (+0x15C) = 1; then copies 0x15C bytes of it after summary.amount into
   the result (`memcpy(result + 4, block + 4, 0x15C)`) and stores amount and the visual fields. Rewind kept only the
   amount and the visual fields: bullets left sosigs with no integrity damage, stagger, head trauma, bleeding, impact
   strength, damage source, collider, position or direction. Repaired: the block's fields are set.

3. CalculateShockwaveSosigDamage (0x5065968): amount < DamageThreshold (+0x58) -> { ignored = true }; else f = (amount -
   threshold) / amount, summary = damage, integrityDamage = amount * f, staggerDamage = amount * (f *
   staggerDamageMultiplier), headTrauma = amount * (f * headTraumaDamageMultiplier), impactStrengthNormalized =
   sqrt(clamp01(integrity / 115)). Rewind packed the values into longs and dropped them (`__Memcpy(&result0, ...)`).
   Re-lifted.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

P = 'Footlong/Footlong/DamageCalculator.cs'
if not os.path.exists(path(P)):
    print('212: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #212)'
if _resolve(s, TAG) in s:
    print('212: already applied'); sys.exit(0)


def sub(old, new, what, count=1):
    global s
    if s.count(_resolve(s, old)) != count: raise SystemExit(f'212: {what} x{s.count(_resolve(s, old))} (expected {count})')
    s = s.replace(_resolve(s, old), new)


# 1. per-hit copies: the Effect line is followed by a read of the frame local; index = the method's loop counter
sub(_anchor('A1:63:3:0:118:75a390ec81617f54:9492d28a1b85b10d2f3d8581:e23ced3a345966a9d42d7cd2'), f'''			projectileEvent = hit.Hits[0]; {TAG}: memmove(frame, Hits.m_Buffer, 0x78)
			result.collider = projectileEvent.HitCollider;
''', 'HitToDamageSummary')  # anchor: 3 line(s) of DamageCalculator.cs, SosigDamage.HitToDamageSummary
INDEX = {'m3': 'num3', 'm5': 'num5', 'm7': 'num9'}
pat = re.compile(r'^(\t+)__Rewind\.Effect\("__Memcpy\(__frame\(\), \((?:hit\.Hits\.m_Buffer|m2) \+ \((m\d) \* 120\)\), 120L\)"\);\n(\1.*?\b(projectileEvent\d*)\.\w+;\n)', re.M)
n = 0
def rep(m):
    global n
    n += 1
    ind, idx, nxt, local = m.group(1), m.group(2), m.group(3), m.group(4)
    return f'{ind}{local} = hit.Hits[(int){INDEX[idx]}]; {TAG}: memmove(frame, Hits.m_Buffer + i * 0x78, 0x78)\n{nxt}'
s = pat.sub(rep, s)
if n != 12: raise SystemExit(f'212: per-hit copies x{n} (expected 12)')

# the fifth copy in the sosig loop: VelocityAfter
sub(_anchor('A1:439:5:0:495:73d5a7435c73dda8:b94407b758d40364808e8dc5:1d9c2485234d3a39044010e1'), f'''						Vector3 velocityAfter = hit.Hits[(int)num9].VelocityAfter; {TAG}: memmove(frame, t53, 0x78), frame+0x20..0x28
						b2 = (byte)((!(velocityAfter.x * velocityAfter.x + velocityAfter.y * velocityAfter.y + velocityAfter.z * velocityAfter.z < 0.01f) && BitConverter.Int32BitsToSingle(*(int*)((nint)buffer2 + num9 * 120 + 52)) != 0f) ? b : 0); {TAG}
''', 'sosig loop velocity')  # anchor: 5 line(s) of DamageCalculator.cs, SosigDamage.CalculateBallisticSosigDamage

# 2. CalculateBallisticSosigDamage result
sub(_anchor('A1:521:15:0:554:2cb1190ea0d212bb:456c4c824ab0be2c0965cba5:c4d18b0eae145d6db24ca0ea'), f'''				float num42;
				float mustardBleed = 0f; {TAG}: +0x150
				if (0f < num32)
				{{
					float num37 = (float)System.Math.Sqrt(num32 / 0.02f * 0.02f);
					float num38 = (float)System.Math.Sqrt(num26 + num25 * num23) * 7.5f + num37 * (float)System.Math.Sqrt(num37) * 3f;
					float num39 = (((System.Math.Abs(num38) <= 1f / 0f) & ((~BitConverter.SingleToInt32Bits(num38) & 0x7F800000) != 0)) ? num38 : 0f);
					float num40 = num35 * num39;
					float num41 = num40 * sosigLinkStats.mustardLossMultiplier;
					num42 = num41; {TAG}: mustardLossInstant (+0x14C)
					if (num28 != 0)
					{{
						mustardBleed = num40 * 0.1f * sosigLinkStats.mustardBleedMultiplier; {TAG}: 0x506526C (0.1 at 0x19AE78C)
					}}
				}}
				else
				{{
					num42 = 0f;
				}}
''', 'mustard block')  # anchor: 15 line(s) of DamageCalculator.cs, SosigDamage.CalculateBallisticSosigDamage
sub(_anchor('A1:538:6:0:179:d14bf3f71b241dd3:bb8520903b291d5dc90f86b5:d2ad86b66cb67e51ac2ca7c7'), f'''				float staggerImpulse = ((1f / 0f >= System.Math.Abs(value6) && (~BitConverter.SingleToInt32Bits(value6) & 0x7F800000) != 0) ? value6 : 0f); {TAG}: 0x50652E0..0x5065300
				result.summary = HitToDamageSummary(hit); {TAG}: sret = the frame block (0x5065344)
''', 'stagger / summary')  # anchor: 6 line(s) of DamageCalculator.cs, SosigDamage.CalculateBallisticSosigDamage
sub(_anchor('A1:554:2:0:113:7b0dfed23e7b42f9:1697749dd789db06caaaa092:a60a26b562b7be729f920bd7'), f'''				result.impactStrengthNormalized = (float)System.Math.Sqrt((num46 < 0f) ? 0f : ((!(1f < num46)) ? num46 : 1f)); {TAG}: +0x158
''', 'impact strength')  # anchor: 2 line(s) of DamageCalculator.cs, SosigDamage.CalculateBallisticSosigDamage
sub(_anchor('A1:587:3:0:111:b4954c2540963275:1a7087b50abe96ba5e555893:3c8c0d8d0341441f75539dea'), f'''				result.summary.amount = amount;
				result.ignored = false; {TAG}: the 0x15C bytes copied from the frame block (0x506549C)
				result.exitWound = (b4 & 1) != 0; {TAG}: +0x141 = the pass-through flag
				result.integrityDamage = num36; {TAG}: +0x144
				result.staggerDamage = num35 * (staggerImpulse * sosigLinkStats.staggerDamageMultiplier); {TAG}: +0x148
				result.mustardLossInstant = num42; {TAG}: +0x14C
				result.mustardBleed = mustardBleed; {TAG}: +0x150
				result.headTrauma = num35 * (staggerImpulse * sosigLinkStats.headTraumaDamageMultiplier); {TAG}: +0x154
				result.hasVisualDamage = true; {TAG}: +0x15C
''', 'result block')  # anchor: 3 line(s) of DamageCalculator.cs, SosigDamage.CalculateBallisticSosigDamage

# 3. CalculateShockwaveSosigDamage
NEW = f'''		public static SosigDamage CalculateShockwaveSosigDamage(DamageSummary damage, SosigStatsProfile sosigStats, SosigLinkStatsProfile.SosigLinkStats sosigLinkStats)
		{{
			{TAG}: re-lifted from 0x5065968
			SosigDamage result = default;
			float amount = damage.amount;
			float damageThreshold = sosigStats.DamageThreshold;
			if (amount < damageThreshold)
			{{
				result.ignored = true;
				return result;
			}}
			float num = (amount - damageThreshold) / amount;
			float num2 = amount * num;
			result.summary = damage;
			result.ignored = false;
			result.integrityDamage = num2;
			result.staggerDamage = amount * (num * sosigLinkStats.staggerDamageMultiplier);
			result.headTrauma = amount * (num * sosigLinkStats.headTraumaDamageMultiplier);
			float num3 = num2 / 115f;
			result.impactStrengthNormalized = (float)System.Math.Sqrt((num3 < 0f) ? 0f : ((!(1f < num3)) ? num3 : 1f));
			return result;
		}}
'''
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:715:1:2:56:180256fde44a37aa:180256fde44a37aabc0c388e:f357ea09175a105cae061a66'))), NEW)  # anchor: 1 line(s) of DamageCalculator.cs, SosigDamage.CalculateShockwaveSosigDamage
if '__Rewind.Effect(' in s: raise SystemExit('212: an Effect is left in DamageCalculator')
write(P, s)
print('212: DamageCalculator per-hit reads, ballistic sosig result, shockwave damage')
