"""Projectile-hit copies in three hit receivers, and DeathTrigger's kill damage (see port/REPAIRS.md #297). RUNTIME.

1. Each `hit.Hits[i]` read is compiled as memmove(frame, Hits.m_Buffer + i * 0x78, 0x78) and then a getter on the
   frame copy (the #212 / #216 precedent): NaniteCube.OnHit (0x4D2C5D4: 0x4D2C75C..0x4D2C770, then
   get_KineticEnergyImparted, x21 += 0x78), PaperTarget.IGetHit.OnHit (0x4DF107C: 0x4DF119C..0x4DF11B4, then
   get_Position, x23 += 0x78), GetHitToUISpace.OnHit (0x4F6C944: two copies of Hits[0], 0x4F6C9E0 and 0x4F6CA34).
   Rewind left the copies as Memcpy effects, so shooting a nanite cube, a paper target or a shootable UI panel threw.
2. DeathTrigger.OnTriggerEnter (0x508EBCC), the player falling into a kill volume: after damageSource.GetAsset() the
   summary after `amount` is zeroed (memset(sp+0x2EC, 0, 0x13C), 0x508ECB0); unless lenient respawn applies, a
   DamageSource is zeroed (memset(sp+0x1E4, 0, 0x108)), its name (+0x8) gets (FixedString128Bytes)asset.ID
   ([asset+0x38], 0x91FAEB4, memcpy 0x80) and it is copied into summary.source (memcpy(sp+0x2EC, sp+0x1E4, 0x108));
   then amount = 100f (0x42C80000) and the summary is copied for the by-value Player.Kill(damage) (0x508EDA4..
   0x508EDD4). Rewind left the three copies as effects and discarded the name: every kill volume threw instead of
   killing the player.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// REPAIRED (port/REPAIRS.md #297)'


def patch(P, subs, note_prefixes, what):
    if not os.path.exists(path(P)):
        print(f'297: {P} not in this tree'); return
    s = read(P)
    if TAG in s:
        print(f'297: {P} already applied'); return
    for old, new in subs:
        if s.count(old) != 1: raise SystemExit(f'297: {P} x{s.count(old)}: {old.strip()[:60]}')
        s = s.replace(old, new)
    lines = s.split('\n')
    for pre in note_prefixes:
        k = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith(pre)]
        if len(k) != 1: raise SystemExit(f'297: {P} note x{len(k)}: {pre[:60]}')
        del lines[k[0]]
    write(P, '\n'.join(lines))
    print(f'297: {what}')


patch('Footlong/Footlong/NaniteCube.cs', [(
    '''							__Rewind.Effect("__Memcpy(__frame(), (*hit.Hits.m_Buffer + (m2 * 120)), 120L)");
''', f'''							projectileEvent = hit.Hits[(int)num2]; {TAG}: memmove(frame, buffer + i * 0x78, 0x78)
''')], ['__Rewind.Note("2 part(s) of this method were not recovered: runtime helper Memcpy not translated; Frame value used as data (%50 Add)");'],
    'NaniteCube.OnHit hit copy')

patch('Footlong/Footlong/PaperTarget.cs', [(
    '''						__Rewind.Effect("__Memcpy(__frame(), (*hitSummary.Hits.m_Buffer + (m2 * 120)), 120L)");
''', f'''						projectileEvent = hitSummary.Hits[(int)num2]; {TAG}: memmove(frame, buffer + i * 0x78, 0x78)
''')], ['__Rewind.Note("2 part(s) of this method were not recovered: runtime helper Memcpy not translated; Frame value used as data (%1466 Add)");'],
    'PaperTarget.OnHit hit copy')

patch('Footlong/Footlong/SharedUI/GetHitToUISpace.cs', [(
    '''			__Rewind.Effect("__Memcpy(__frame(), *hit.Hits.m_Buffer, 120L)");
			if (!(projectileEvent.Importance < _minHitImportance))
''', f'''			projectileEvent = hit.Hits[0]; {TAG}: memmove(frame, Hits.m_Buffer, 0x78)
			if (!(projectileEvent.Importance < _minHitImportance))
'''), (
    '''				__Rewind.Effect("__Memcpy(__frame(), *hit.Hits.m_Buffer, 120L)");
				Vector3 position = projectileEvent2.Position;
''', f'''				projectileEvent2 = hit.Hits[0]; {TAG}: memmove(frame, Hits.m_Buffer, 0x78)
				Vector3 position = projectileEvent2.Position;
''')], ['__Rewind.Note("4 part(s) of this method were not recovered: runtime helper Memcpy not translated; Frame value used as data (%3 Add); Frame value used as data (%1906 Add)");'],
    'GetHitToUISpace.OnHit hit copies')

patch('Footlong/Footlong/DeathTrigger.cs', [(
    '''				__Rewind.Effect("__Memset(__frame(), 0L, 316L)");
''', f'''				damage = default; {TAG}: memset(summary + 4, 0, 0x13C) (amount is set before the only use)
'''), (
    '''						__Rewind.Effect("__Memset(__frame(), 0L, 264L)");
						_ = (FixedString128Bytes)asset.ID;
						__Rewind.Effect("__Memcpy(__frame(), __frame(), 264L)");
''', f'''						damage.source = default; {TAG}: memset(source, 0, 0x108)
						damage.source.name = (FixedString128Bytes)asset.ID; {TAG}: memcpy(source + 8, name, 0x80); memcpy(summary + 4, source, 0x108)
'''), (
    '''				__Rewind.Effect("__Memcpy(__frame(), __frame(), 316L)");
				component.Kill(damage);
''', f'''				component.Kill(damage); {TAG}: the memcpy (0x13C) is the by-value argument copy
''')], ['__Rewind.Note("10 part(s) of this method were not recovered: runtime helper Memset not translated; Frame value used as data (%1381 Add)'],
    'DeathTrigger.OnTriggerEnter kill damage')
