"""Barrel.UpdateMuzzles: the muzzle-device property list and the muzzle point of the last device (see
port/REPAIRS.md #238). RUNTIME.

0x4ED28EC, run when a barrel's muzzle attachments change (a suppressor, brake or other muzzle device mounted).
1. The fill loop (0x4ED2B40..0x4ED2C20): x25 = num << 32 (num = 1 when the default muzzle takes slot 0), and per
   device i: attachedMuzzles[i] = list[i]; then x24 = [list[i] + 0x40] (MuzzleDevice.muzzleProperties, the
   MuzzleProperties getter inlined), bounds check (num - 1) + (i + 1) < length, store at
   attachedMuzzleProperties + (x25 asr 29) + 0x20, x25 += 1 << 32 - i.e. attachedMuzzleProperties[num + i] =
   list[i].MuzzleProperties. Rewind left the store as an effect, which threw as soon as a muzzle device was attached.
2. After the pose walk (0x4ED31B8..0x4ED32A0): x20 = attachedMuzzles[Length - 1] (`add x9, -1 << 32, len << 32;
   add x8, x8, x9 asr #29; ldr x20, [x8, #0x20]`); transform = x20.transform; the point is
   x20.muzzleTransform ([x20+0x20], MuzzleDevice.MuzzleTransform).position, transformed by
   transform.InverseTransformPoint; Inverse(x20.transform.rotation); x20.muzzleTransform.rotation. Rewind left the
   device and its muzzle transform as opaques. Repaired: the last device and MuzzleTransform.
The rest of the method (default-muzzle slot, mount pose accumulation, SetLocalPositionAndRotation, recoil vector blend)
follows the same ranges; only the parts above were compared instruction by instruction.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/FirearmModules/Barrel.cs'
if not os.path.exists(path(P)):
    print('238: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #238)'
if _resolve(s, TAG) in s:
    print('238: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'238: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:467:2:0:149:3740917db0e2222a:4debb4040f042b353c9dfb78:c557e6c1b38c3c6ddcaf0aae'), f'''					array2[(int)(num4 + num)] = list[(int)num4].MuzzleProperties; {TAG}: index (num << 32 + i << 32) >> 32, value [list[i] + 0x40]
''', 'properties store')  # anchor: 2 line(s) of Barrel.cs, SavedState.UpdateMuzzles
sub(_anchor('A1:620:4:0:320:68fcf93a4619d3b2:938863582f41c3e70780dd11:24bd8213937477eb7a5d6957'), f'''					MuzzleDevice lastMuzzle = array4[array4.Length - 1]; {TAG}: attachedMuzzles[Length - 1] (the loop exits with num16 = array4.Length)
					Transform transform = lastMuzzle.transform; {TAG}
					Vector3 position3 = lastMuzzle.MuzzleTransform.position; {TAG}: [x20 + 0x20]
''', 'last muzzle')  # anchor: 4 line(s) of Barrel.cs, SavedState.UpdateMuzzles
sub(_anchor('A1:626:3:0:196:cea892193ef5656a:9ffc30ee01b94f6076df5c33:b9b4e2f04d0ee46a09361bbe'), f'''					Quaternion quaternion6 = Quaternion.Inverse(lastMuzzle.transform.rotation); {TAG}
					Quaternion rotation3 = lastMuzzle.MuzzleTransform.rotation; {TAG}
''', 'last muzzle rotation')  # anchor: 3 line(s) of Barrel.cs, SavedState.UpdateMuzzles
sub(_anchor('A1:410:2:0:283:14cebd87bc66f632:b88470412d64eaeb3291b829:467deb66f35c815efa77ccf3'), '', 'note')  # anchor: 2 line(s) of Barrel.cs, SavedState.UpdateMuzzles
write(P, s)
print('238: Barrel.UpdateMuzzles muzzle properties and last muzzle point')
