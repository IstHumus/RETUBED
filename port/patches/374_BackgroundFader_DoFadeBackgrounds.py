"""BackgroundFader.DoFadeBackgrounds: the scroll positions use Vector3.zero (see port/REPAIRS.md #374). RUNTIME.

<DoFadeBackgrounds>d__23.MoveNext (0x4C64AC4). With _scrollBackgrounds, every position read Rewind left opaque is the
same static: x20 = class slot [0xA3C3750] -> 0xA5C3628 (0x4C64B20) - UnityEngine.Vector3, the slot whose statics
(+0xB8) Rewind itself names Vector3.zero elsewhere (ForceExplosion, SosigLink.TakeHitDamage's normalize fallback) -
and the loads are its first 12 bytes, Vector3.zero:
  0x4C64CDC: inactiveRect.localPosition = (x,y,z) at [statics+0..8]                       -> Vector3.zero
  0x4C64DF4: inactiveRect.localPosition = zero + (maxDownPosition - zero) * t (z: zero.z - t*zero.z)
  0x4C64E60: activeRect.localPosition   = maxUpPosition + (zero - maxUpPosition) * t (z: t * zero.z)
  0x4C64F48: activeRect.localPosition   = the same with t clamped at 0
The method's landing pad (-> 0x410293C -> bl 0x4102AF4) is Roslyn's iterator fault handler: state 1 / -3 ->
<>m__Finally1, the same test as Dispose (0x4C64AA8); it replaces the placeholder before `throw`, as in #251.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 374
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/BackgroundFader.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
I7 = '\t' * 7
STATIC = '__Rewind.Opaque<long>("__load8((__load8(173627352L) + 184L))");'
EDITS = [
    (f'{I7}long num36 = {STATIC}\n'
     f'{I7}localPosition.x = BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4(t95)"));\n'
     f'{I7}localPosition.y = BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t95 + 4L))"));\n'
     f'{I7}localPosition.z = BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t95 + 8L))"));\n',
     f'{I7}localPosition = Vector3.zero; {TAG}: Vector3 statics +0 (0x4C64CDC)\n'),
    (f'{I7}long num44 = {STATIC}\n'
     f'{I7}long num45 = __Rewind.Opaque<long>("__load8(t107)");\n'
     f'{I7}int value = (int)num45;\n'
     f'{I7}int value2 = (int)((ulong)num45 >> 32);\n'
     f'{I7}int value3 = __Rewind.Opaque<int>("__load4((t107 + 8L))");\n',
     f'{I7}Vector3 zero = Vector3.zero; {TAG}: Vector3 statics +0 (0x4C64DF4)\n'
     f'{I7}int value = BitConverter.SingleToInt32Bits(zero.x);\n'
     f'{I7}int value2 = BitConverter.SingleToInt32Bits(zero.y);\n'
     f'{I7}int value3 = BitConverter.SingleToInt32Bits(zero.z);\n'),
    (f'{I7}long num46 = {STATIC}\n'
     f'{I7}long num47 = __Rewind.Opaque<long>("__load8(t117)");\n'
     f'{I7}localPosition2.x = x + (BitConverter.Int32BitsToSingle((int)num47) - x) * num43;\n'
     f'{I7}localPosition2.y = y + (BitConverter.Int32BitsToSingle((int)((ulong)num47 >> 32)) - y) * num43;\n'
     f'{I7}localPosition2.z = num43 * BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t117 + 8L))")) + 0f;\n',
     f'{I7}Vector3 zero2 = Vector3.zero; {TAG}: Vector3 statics +0 (0x4C64E60)\n'
     f'{I7}localPosition2.x = x + (zero2.x - x) * num43;\n'
     f'{I7}localPosition2.y = y + (zero2.y - y) * num43;\n'
     f'{I7}localPosition2.z = num43 * zero2.z + 0f;\n'),
    (f'{I7}long num48 = {STATIC}\n'
     f'{I7}long num49 = __Rewind.Opaque<long>("__load8(t124)");\n',
     f'{I7}Vector3 zero3 = Vector3.zero; {TAG}: Vector3 statics +0 (0x4C64F48)\n'),
    (f'{I7}localPosition3.x = x2 + (BitConverter.Int32BitsToSingle((int)num49) - x2) * num50;\n'
     f'{I7}localPosition3.y = y2 + (BitConverter.Int32BitsToSingle((int)((ulong)num49 >> 32)) - y2) * num50;\n'
     f'{I7}localPosition3.z = num50 * BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t124 + 8L))")) + 0f;\n',
     f'{I7}localPosition3.x = x2 + (zero3.x - x2) * num50;\n'
     f'{I7}localPosition3.y = y2 + (zero3.y - y2) * num50;\n'
     f'{I7}localPosition3.z = num50 * zero3.z + 0f;\n'),
]
for old, new in EDITS:
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'{N}: expected text not found once: {old.strip()[:70]}')
    s = s.replace(_resolve(s, old), new)
i = s.find(_resolve(s, _anchor('A1:276:1:0:50:03f5495a0b9b1c1d:03f5495a0b9b1c1d84ecd713:307a0ac51609498683a0ea93')))  # anchor: 1 line(s) of BackgroundFader.cs, CG_DoFadeBackgrounds_d__23.MoveNext
if i < 0 or s.count(_resolve(s, _anchor('A1:276:1:21:19:03f5495a0b9b1c1d:03f5495a0b9b1c1d84ecd713:7c16ac0c37d2cdf7ffc9a4af'))) != 1: raise SystemExit(f'{N}: fault placeholder not found')  # anchor: 1 line(s) of BackgroundFader.cs, CG_DoFadeBackgrounds_d__23.MoveNext
j = s.index('\n', i)
s = s[:i] + f'\t\t\t\t((System.IDisposable)this).Dispose(); {TAG}: fault handler (lambda 0x4102AF4 = Dispose 0x4C64AA8)' + s[j:]
write(P, s)
print(f'{N}: BackgroundFader.DoFadeBackgrounds scrolls from Vector3.zero')
