"""GridLevelGenerator.CreateLightProbes: the bounds of the probe cage (see port/REPAIRS.md #560). RUNTIME. After every
other patch on GridLevelGenerator.cs (106, 107, 220, 221, 226, 255, the 069 hand edits).

v200596 added a cage of light probes around the level's probes: Bounds b = new Bounds(probes[0].position,
Vector3.zero); b.Encapsulate(p.position) for every probe; then 8 probes at b.center + (b.extents + Vector3.one * 100)
* (+-1, +-1, +-1) + a jitter (Unity.Mathematics.Random, state 0x84042, NextFloat3 * 20 - 10) with the ambient probe,
before the probes are placed (later each placed probe is nudged by NextFloat3 * 0.01 - 0.005 from nudgeRandom, state
0x42021). Machine code (MoveNext 0x4F906F0, libil2cpp v200596): the bounds' x and y travel as one 64-bit d-register
pair, z as a single:
  0x4F90AF4 `ldr d0, [x9, #0x20]` / 0x4F90B00 `str d0, [sp, #0x48]`: center.xy = probes[0].position.xy (z: 0x4F90B04
  `ldr s0, [x9, #0x28]` -> [sp+0x44]); 0x4F90B58..0x4F90B6C: extents = Vector3.zero * 0.5 (xy `fmul v2.2s` ->
  [sp+0x38], z -> [sp+0x34]); the loop 0x4F90B80..0x4F90C00 (count = array length, from element 0): min.xy =
  center.xy - extents.xy (0x4F90BA8 `fsub v4.2s`), max.xy = extents.xy + center.xy (0x4F90BAC), p.xy = 0x4F90BB0
  `ldur d7, [x10, #-8]`, min.xy = p > min ? min : p (0x4F90BBC fcmgt + 0x4F90BCC bif), max.xy = max > p ? max : p
  (0x4F90BC0 + 0x4F90BD0), z the same with fcsel (0x4F90BC4 mi, 0x4F90BD4 gt); extents = (max - min) * 0.5 (0x4F90BD8,
  0x4F90BE0), center = min + extents (0x4F90BE8) - Bounds.Encapsulate; stored back to [sp+0x38] / [sp+0x48]
  (0x4F90BEC, 0x4F90BF8). The cage position (0x4F90CF8..0x4F90D50) reads them back as pairs: (extents.xy + one.xy * 100)
  * (x, y) + center.xy + jitter.xy.
Rewind declared the two pair registers as `float` (ILSpy: "Expected F4, but got I8" at IL_02f2 / IL_0316 / IL_0d06 /
IL_0d1e) and assigned the packed 64-bit integer to them, so the loop worked on garbage and the cage's x / y center and
extents were wrong: 8 probes with the ambient probe placed far off before LightProbes.Tetrahedralize. Re-lifted with
named floats (the same comparisons and operation order as the machine code); the cage position reads them directly.
The rest of the method (cage loops -1 / +1 on each axis: 0x4F90E18 adds / b.mi, 0x4F90E30 / 0x4F90E48 unsigned
compares; jitter and nudge xorshift; nudge constants 0.01 / -0.005 at rodata 0x19B160C / 0x19B1510) was recovered
correctly.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

P = os.path.join('Footlong', 'Footlong', 'PCG', 'GridLevelGenerator.cs')
if not os.path.exists(path(P)):
    print('560: GridLevelGenerator not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #560)'
ms = list(re.finditer(r'private struct CG_CreateLightProbes_d__\d+ : IAsyncStateMachine', s))
if len(ms) != 1: raise SystemExit(f'560: CreateLightProbes state machine x{len(ms)}')
a = ms[0].start(); b = _block_end(s, s.index('{', ms[0].end()))
body = s[a:b]
if TAG in body:
    print('560: already applied'); sys.exit(0)

# the four results of the bounds pass: extents.z, extents.xy (pair), center.z, center.xy (pair), then `if (count >= 1)`
m = re.search(r'(?m)^([ \t]*)float (\w+);\n[ \t]*long (\w+);\n[ \t]*float (\w+);\n[ \t]*long (\w+);\n[ \t]*if \((\w+) >= 1\)[ \t]*\n', body)
if not m: raise SystemExit('560: the bounds pass (float / long / float / long, if (count >= 1)) not found')
ind, EZ, EXY, CZ, CXY, COUNT = m.groups()
i1 = body.index('{', m.end()); e1 = _block_end(body, i1)
m2 = re.compile(r'\s*else\s*').match(body, e1)
if not m2 or body[m2.end()] != '{': raise SystemExit('560: the bounds pass has no else branch')
e2 = _block_end(body, m2.end())
loop, other = body[i1:e1], body[m2.end():e2]
if not re.search(r'\bfloat \w+ = \(long\)\(', loop):
    raise SystemExit('560: the bounds pass has no float register pair typed as float (shape changed?)')
arr = re.search(r'\b(\w+)\[\w+\]\.position\.z\b', loop)
ez0 = re.search(r'\b' + EZ + r' = (\w+);', other)
cz0 = re.search(r'\b' + CZ + r' = (\w+);', other)
exy0 = re.search(r'\b' + EXY + r' = [^\n]*SingleToInt32Bits\((\w+) \* 0\.5f\)[^\n]*SingleToInt32Bits\((\w+) \* 0\.5f\)[^\n]*;', other)
cxy0 = re.search(r'\b' + CXY + r' = [^\n]*SingleToInt32Bits\((\w+)\)[^\n]*SingleToInt32Bits\((\w+)\)[^\n]*;', other)
if not (arr and ez0 and cz0 and exy0 and cxy0):
    raise SystemExit(f'560: the bounds pass initial values not found ({bool(arr)} {bool(ez0)} {bool(cz0)} {bool(exy0)} {bool(cxy0)})')
ARR = arr.group(1)
for v in ('CG_cageCx', 'CG_cageCy', 'CG_cageEx', 'CG_cageEy', 'CG_cageI', 'CG_cageP'):
    if re.search(r'\b' + v + r'\b', body): raise SystemExit(f'560: {v} already used')

T = ind
new = f'''{T}{TAG}: Bounds(probes[0].position, Vector3.zero), Encapsulate(every probe) - x / y were one register pair
{T}float CG_cageCx = {cxy0.group(1)};
{T}float CG_cageCy = {cxy0.group(2)};
{T}float {CZ} = {cz0.group(1)};
{T}float CG_cageEx = {exy0.group(1)} * 0.5f;
{T}float CG_cageEy = {exy0.group(2)} * 0.5f;
{T}float {EZ} = {ez0.group(1)};
{T}for (int CG_cageI = 0; CG_cageI < {COUNT}; CG_cageI++)
{T}{{
{T}	Vector3 CG_cageP = {ARR}[CG_cageI].position;
{T}	float minX = CG_cageCx - CG_cageEx;
{T}	float minY = CG_cageCy - CG_cageEy;
{T}	float minZ = {CZ} - {EZ};
{T}	float maxX = CG_cageEx + CG_cageCx;
{T}	float maxY = CG_cageEy + CG_cageCy;
{T}	float maxZ = {EZ} + {CZ};
{T}	minX = (CG_cageP.x > minX) ? minX : CG_cageP.x;
{T}	minY = (CG_cageP.y > minY) ? minY : CG_cageP.y;
{T}	minZ = (minZ < CG_cageP.z) ? minZ : CG_cageP.z;
{T}	maxX = (maxX > CG_cageP.x) ? maxX : CG_cageP.x;
{T}	maxY = (maxY > CG_cageP.y) ? maxY : CG_cageP.y;
{T}	maxZ = (maxZ > CG_cageP.z) ? maxZ : CG_cageP.z;
{T}	CG_cageEx = (maxX - minX) * 0.5f;
{T}	CG_cageEy = (maxY - minY) * 0.5f;
{T}	{EZ} = (maxZ - minZ) * 0.5f;
{T}	CG_cageCx = minX + CG_cageEx;
{T}	CG_cageCy = minY + CG_cageEy;
{T}	{CZ} = minZ + {EZ};
{T}}}'''
line0 = body.rfind('\n', 0, m.start()) + 1
rest = body[e2:]
# the cage position reads the pairs' halves
for pair, lo, hi in ((CXY, 'CG_cageCx', 'CG_cageCy'), (EXY, 'CG_cageEx', 'CG_cageEy')):
    rest, n_hi = re.subn(r'BitConverter\.Int32BitsToSingle\(\(int\)\(\(ulong\)' + pair + r' >> 32\)\)', hi, rest)
    rest, n_lo = re.subn(r'BitConverter\.Int32BitsToSingle\(\(int\)' + pair + r'\)', lo, rest)
    if n_hi != 1 or n_lo != 1: raise SystemExit(f'560: cage position: halves of {pair} read {n_lo} / {n_hi} times')
    if re.search(r'\b' + pair + r'\b', rest): raise SystemExit(f'560: {pair} still used after the cage position')
body = body[:line0] + new + rest
# ILSpy's notes on the four mistyped stores
body, n = re.subn(r'(?m)^[ \t]*//IL_\w+: Expected F4, but got I8[ \t]*\n', '', body)
s = s[:a] + body + s[b:]
write(P, s)
print(f'560: GridLevelGenerator.CreateLightProbes probe cage bounds re-lifted ({n} ILSpy notes dropped)')
