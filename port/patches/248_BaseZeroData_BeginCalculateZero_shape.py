"""IMenuLinkableObject.BaseZeroData.BeginCalculateZero: the projectile shape passed to the zero calculation (see
port/REPAIRS.md #248). RUNTIME. Discarded value (silent) + placeholders.

0x4D6466C (the zeroing menu of an optic starts a zero calculation). After _baseZeroCalc?.Cancel() (0x4D64CE4):
`bl ItemRoundDef::get_ProjectileDef; add x1, x0, #0x50; add x0, sp, #0xC0; mov w2, #0x74; bl 0x9D9AF60` - memcpy of
the 116-byte ProjectileShape ProjectileDefinition.Shape (+0x50) to the frame; then get_Range; then the same 116 bytes
are copied through sp+0x240 (zeroForHorizontalOptic, which also sets the drop direction to Vector3.down via
0x4D6AD98) or sp+0x1C0, to sp+0x140 and sp+0x4C, and x1 = sp+0x4C is the shape argument of
CalculateZero_InternalAsync (0x4D64E58). Rewind turned the first copy into `_ = property.ProjectileDef.Shape;` (value
discarded), the staging copies into `__frame()` opaques and a Memcpy effect, and passed `projectileShape`, which
stayed `default` - so the calculation threw at the opaques, and with them removed would have run on an empty shape.
Repaired: projectileShape = property.ProjectileDef.Shape; the staging copies dropped (they copy the same value).
The rest of the method was read: the drop / muzzle directions normalized by 0x4D6ACC8, which is Vector3.Normalize
(sqrt, > 1e-5 (0x19AE914) ? v / mag : Vector3.zero) - Rewind's Color.NormalizeRGB() (Sirenix ColorExtensions) computes
the same r, g, b; muzzle position / velocity divided by the barrel count (scvtf w22).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/IMenuLinkableObject.cs'
if not os.path.exists(path(P)):
    print('248: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #248)'
if TAG in s:
    print('248: already applied'); sys.exit(0)
NL = chr(10)


def lines_sub(needle, new, what):
    global s
    nl = needle.split(NL)
    nw = new.split(NL) if new else []
    L = s.split(NL)
    hits = [k for k in range(len(L) - len(nl) + 1) if all(L[k + m].strip() == nl[m] for m in range(len(nl)))]
    if len(hits) != 1: raise SystemExit(f'248: {what} x{len(hits)}')
    k = hits[0]
    ind = L[k][:len(L[k]) - len(L[k].lstrip())]
    L[k:k + len(nl)] = [ind + x for x in nw]
    s = NL.join(L)


lines_sub('_ = property.ProjectileDef.Shape;',
          f'projectileShape = property.ProjectileDef.Shape; {TAG}: memcpy(sp+0xC0, ProjectileDef + 0x50, 0x74), was discarded', 'shape')
lines_sub(NL.join(['Vector3 down2 = Vector3.down;', 'long num70 = __Rewind.Opaque<long>("__frame()");']),
          'Vector3 down2 = Vector3.down;', 'staging copy 1')
lines_sub(NL.join(['long num70 = __Rewind.Opaque<long>("__frame()");', 'y3 = num67;']),
          'y3 = num67;', 'staging copy 2')
lines_sub('__Rewind.Effect("__Memcpy(__frame(), m134, 116L)");', '', 'memcpy effect')
lines_sub('__Rewind.Note("4 part(s) of this method were not recovered: Frame value used as data (%8257 Add); Frame value used as data (%8562 Add); runtime helper Memcpy not translated; Frame value used as data (%8701 Add)");',
          '', 'note')
write(P, s)
print('248: BaseZeroData.BeginCalculateZero projectile shape')
