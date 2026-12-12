"""SosigLink.TakeHitDamage: the link stats and the hit passed to CalculateBallisticSosigDamage (see port/REPAIRS.md
#213). RUNTIME. With #212.

0x5052180, 0x5052680..0x50527EC: LinkStats (the SosigLinkStatsProfile) null-checked, then
`SosigLinkStatsProfile.LinkStats(linkIndex (+0x50))` (0x4F694A0) returns the 0x38-byte SosigLinkStats struct into
sp+0xB28 (x8 = sret); it is copied to the frame and passed by reference as the third argument (x2 = sp+0x80). The
HitSummary argument is the method's own `hit` (x19) copied with memcpy 0x48 (0x505266C, 0x5052794..0x50527A4).
shellPassthrough / OnPenetration / stagger strength are 1, 1, passthroughStaggerStrength (s10 = the 2nd float
parameter) when isPassthrough, else the fields +0x68 / +0x6C / +0x70. Rewind discarded the LinkStats return value
and rebuilt the struct from opaque loads (`__load8(m3)` ...) and the hit from a `__Memcpy` Effect into an unused
local, so every bullet that hit a sosig threw before any damage was applied.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/AI/SosigLink.cs'
if not os.path.exists(path(P)):
    print('213: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #213)'
if _resolve(s, TAG) in s:
    print('213: already applied'); sys.exit(0)
start = _anchor('A1:329:2:0:36:67851569b017f61a:976304ef9f6e3d2f3e2b3ada:8be7e753f87a34aaece35941')  # anchor: 2 line(s) of SosigLink.cs, CutState.TakeHitDamage
end_marker = _anchor('A1:363:1:4:104:49be2a399402f2c0:49be2a399402f2c02dd9056b:5b4194ff456df86b6e593ef0')  # anchor: 1 line(s) of SosigLink.cs, CutState.TakeHitDamage
if s.count(_resolve(s, start)) != 1 or s.count(_resolve(s, end_marker)) != 1: raise SystemExit('213: anchors not found')
i = s.index(_resolve(s, start))
j = s.index('\n', s.index(_resolve(s, end_marker))) + 1
old = s[i:j]
for must in ('__Rewind.Opaque<long>("__frame()")', _anchor('A1:356:1:4:48:07ca325a38b2b8ff:07ca325a38b2b8ffde8a7ea6:691c6b9f45a71d8aa24d65f9'), _anchor('A1:357:1:4:29:e7f9209686392bd7:e7f9209686392bd751a6bd9a:429b9926d3c0d9cc58ea16af')):  # anchor: 1 line(s) of SosigLink.cs, CutState.TakeHitDamage; 1 line(s) of WeenieComponent.cs, WeenieComponent.OnHit
    if _resolve(old, must) not in old: raise SystemExit(f'213: unexpected block ({must} missing)')
new = f'''				sosigLinkStats = linkStats.LinkStats(linkIndex); {TAG}: the 0x38-byte struct returned by LinkStats (0x4F694A0)
				float shellPassthrough;
				float shellPassthroughOnPenetration;
				float num13;
				if (isPassthrough)
				{{
					shellPassthrough = 1f;
					shellPassthroughOnPenetration = 1f;
					num13 = passthroughStaggerStrength;
				}}
				else
				{{
					shellPassthrough = shellDamagePassthrough;
					shellPassthroughOnPenetration = shellDamagePassthroughOnPenetration;
					num13 = shellStaggerStrength;
				}}
				HitSummary hit2 = hit; {TAG}: memcpy(frame, hit, 0x48)
'''
s = s[:i] + new + s[j:]
write(P, s)
print('213: SosigLink.TakeHitDamage link stats and hit argument')
