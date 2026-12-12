"""Hit receivers and damage-over-time effects: WeenieComponent.OnHit, SosigWearableDamageTransfer.OnHit,
BleedStatusEffect.Tick, HurtingStatusEffect.Tick (see port/REPAIRS.md #216). RUNTIME.

WeenieComponent.OnHit (0x4DA4E3C): momentum = sum of hit.Hits[i].MomentumImparted (memmove of each 0x78-byte event to
the frame, then get_MomentumImparted, 0x4DA4EDC..0x4DA4F10); the DamageSummary's source is hit.Source (get_Source
0x4FFE4B4 -> memcpy 0x108 into summary+4, 0x4DA4FB0) - Rewind discarded it (`_ = hit.Source;`). Shooting a Weenie
threw on the first hit.

SosigWearableDamageTransfer.OnHit (0x4DDE680): over the hits, memmove(frame, buffer + i * 0x78) then
MassAfter (+0x34) == 0 or |VelocityAfter|^2 (frame+0x20..0x28, (x^2 + y^2) + z^2) == 0 ends the scan; else the
smallest squared length's index is kept (fcsel/csel mi). Then the chosen event is copied again (0x4DDE8B0) for
get_Position. Rewind left both copies as Effects and lost the vector. Shooting a sosig's armor threw.

BleedStatusEffect.Tick (0x4DDEC78) / HurtingStatusEffect.Tick: a DamageSummary block zeroed (memset 0x13C after
amount), source.name (+0x8 of the source, summary+0xC) = (FixedString128Bytes)CommonDamageSources.Bleeding / .Unknown
.ID (0x91FAEB4 then memcpy 0x80), amount = Magnitude, then entity.Bleed(Magnitude, damage) (IEntityHealth slot 7) /
entity.Damage(damage) (slot 3). Rewind discarded the name (`_ = (FixedString128Bytes)...ID`) and left the zeroing and
the copy as Effects: every bleed / hurt tick threw.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #216)'
if not os.path.exists(path('Footlong/Footlong/WeenieComponent.cs')):
    print('216: Footlong not in this tree'); sys.exit(0)
done = 0


def edit(rel, pairs):
    global done
    s = read(rel)
    if _resolve(s, TAG) in s:
        return
    for old, new, what in pairs:
        if s.count(_resolve(s, old)) != 1: raise SystemExit(f'216: {rel}: {what} x{s.count(_resolve(s, old))}')
        s = s.replace(_resolve(s, old), new)
    write(rel, s)
    done += 1


edit('Footlong/Footlong/WeenieComponent.cs', [
    ('''					__Rewind.Effect("__Memcpy(__frame(), (*hit.Hits.m_Buffer + (m2 * 120)), 120L)");
''', f'''					projectileEvent = hit.Hits[(int)num2]; {TAG}: memmove(frame, buffer + i * 0x78, 0x78)
''', 'momentum copy'),
    (_anchor('A1:85:2:0:19:89746691045c86ab:b6203c8adab2222ee6d0b7bc:9b85642089da2f5923c090b1'), f'''			damageSummary.source = hit.Source.Source; {TAG}: get_Source -> memcpy(summary + 4, 0x108)
''', 'source'),  # anchor: 2 line(s) of WeenieComponent.cs, WeenieComponent.OnHit
])
edit('Footlong/Footlong/SosigWearableDamageTransfer.cs', [
    (_anchor('A1:49:2:0:56:8376b9dd1b6a3440:897baaa4f6f329cf4d9ac5e6:4913088fa8b2ebb482380bce'), f'''					Vector3 velocityAfter = hit.Hits[(int)num4].VelocityAfter; {TAG}: memmove(frame, t16, 0x78), frame+0x20..0x28
''', 'scan copy'),  # anchor: 2 line(s) of SosigWearableDamageTransfer.cs, SosigWearableDamageTransfer.OnHit
    (_anchor('A1:54:4:0:332:a1abf4a4ff3a30a4:f61cb06959273685b4fa2c9e:53de091783916b04edf4c6ef'), f'''					float num6 = velocityAfter.x * velocityAfter.x + velocityAfter.y * velocityAfter.y + velocityAfter.z * velocityAfter.z; {TAG}
''', 'scan length'),  # anchor: 4 line(s) of SosigWearableDamageTransfer.cs, SosigWearableDamageTransfer.OnHit
    (_anchor('A1:89:2:0:54:e3c22e2ad9ffabce:0df0ea464f5810ae75126add:73540eec0f30dcc9b13a240b'), f'''			projectileEvent = hit.Hits[num10]; {TAG}: memmove(frame, t30, 0x78) for get_Position
''', 'chosen copy'),  # anchor: 2 line(s) of SosigWearableDamageTransfer.cs, SosigWearableDamageTransfer.OnHit
])
for rel, src in (('Footlong/Footlong/BleedStatusEffect.cs', 'bleeding'), ('Footlong/Footlong/HurtingStatusEffect.cs', 'unknown')):
    edit(rel, [
        ('''			__Rewind.Effect("__Memset(__frame(), 0L, 316L)");
''', f'''			{TAG}: memset(summary + 4, 0, 0x13C) - `damage` is default
''', 'memset'),
        (f'''				_ = (FixedString128Bytes){src}.ID;
''', f'''				damage.source.name = (FixedString128Bytes){src}.ID; {TAG}: memcpy(summary + 0xC, name, 0x80)
''', 'name'),
        ('''					__Rewind.Effect("__Memcpy(__frame(), __frame(), 316L)");
''', f'''					{TAG}: memcpy(arg + 4, block, 0x13C) - `damage` already holds it
''', 'copy'),
    ])
print(f'216: {done} file(s) patched')
