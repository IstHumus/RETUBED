"""McDrag.EvaluateDragCoefficient: the base-drag term divides by Mach squared on every path (lost assignment). RUNTIME.

McDRAG's base drag is CD_base = 1.4286 (1 - PB4) * D_base^2 / M^2. Rewind kept the divisor in a local `value` (the
bits of M^2, `num4`) that it assigns only on the subsonic branch (`num2 <= 1f`), so for every supersonic Mach number
`num44 / BitConverter.Int32BitsToSingle(0)` = +inf, the total `num80` is not finite and the method's own clamp returns
0: on PC a supersonic projectile had zero drag (no velocity loss, no extra drop) and DropCalculator's scope tables
were computed without drag above Mach 1.

Machine code (EvaluateDragCoefficient, 0x4BAAFE4..0x4BABD94):
  0x4BAB084..0x4BAB094  fmul s1, s15, s15 ; str q1, [sp, #0x30]   M^2 (s15 = Mach clamped to [0.5, 5]) stored once
  [sp, #0x30] is only re-loaded afterwards (0x4BAB0A4, 0x4BAB1CC, ... 0x4BABADC), never stored again.
  0x4BABCD4 ldr q1, [sp, #0x30] ; 0x4BABCF4 fdiv s1, s14, s1   base drag = s14 / M^2, after the sub/supersonic join
  0x4BABD04 cmp w19, #4 ; b.eq 0x4BABD64 -> fmov s0, s1          component 4 (BluntBase) returns that quotient
So the divisor is M^2 on both branches: `num4` (BitConverter.SingleToInt32Bits(num2 * num2), line 116 of the
decompiled body) - the same value the subsonic branch copies into `value`.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #300)'
P = 'Footlong.Ballistics/Footlong/Ballistics/McDrag.cs'
if not os.path.exists(path(P)):
    print('300: no Footlong.Ballistics in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('300: already applied'); sys.exit(0)
old = _anchor('A1:319:1:0:63:e7ad57a09b22fae6:e7ad57a09b22fae666498508:e7ad57a09b22fae666498508')  # anchor: 1 line(s) of McDrag.cs, McDrag.EvaluateDragCoefficient
new = f'''			float num79 = num44 / BitConverter.Int32BitsToSingle((int)num4); {TAG}: M^2 on every path ([sp+0x30], 0x4BABCF4); `value` was set on the subsonic branch only'''
if s.count(_resolve(s, old)) != 1:
    raise SystemExit(f'300: base-drag division x{s.count(_resolve(s, old))}')
if s.count(_resolve(s, _anchor('A1:116:1:4:50:e9c2f88dd14b293c:e9c2f88dd14b293cc111e155:0acdd8fb2cec74cabafb537a'))) != 1 or s.count(_resolve(s, _anchor('A1:115:1:4:25:77e4656f9b0e418d:77e4656f9b0e418d5fb50042:91977521821458d7d0f6224a'))) != 1:  # anchor: 1 line(s) of McDrag.cs, McDrag.EvaluateDragCoefficient; 1 line(s) of DOCurve.cs, CubicBezier.GetPointOnSegment
    raise SystemExit('300: num4 is no longer the bits of num2 * num2')
s = s.replace(_resolve(s, old), new)
write(P, s)
print('300: McDrag.EvaluateDragCoefficient - base drag / M^2 on the supersonic path too')
