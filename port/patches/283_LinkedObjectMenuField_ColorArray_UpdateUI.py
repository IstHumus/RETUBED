"""LinkedObjectMenuField_ColorArray.UpdateUI: the color of each new color element (see port/REPAIRS.md #283). RUNTIME.

0x4D5AE98, the loop that spawns the missing color swatches of a linked-object color menu (reticle colors):
x8 = _colorData (+0x58).Colors (+0x28), bounds check x26 < Length, element at x8 + (x24 asr 28) + 0x20 with
x24 = index << 32 (16-byte Color), r / g / b loaded (`ldp s0, s1, [x8, #0x20]; ldr s2, [x8, #0x28]`), alpha
`fmov s3, #1.0`, then Image.color (virtual, +0x2A8). Rewind left the element address and the three loads as opaques;
the expression after them (new Color(r, g, b), alpha 1) was right. Opening a color menu with more colors than
existing swatches threw. Repaired: _colorData.Colors[index] with index = count + k (the num9 >> 32 counter).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/LinkedObjectMenuField_ColorArray.cs'
if not os.path.exists(path(P)):
    print('283: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #283)'
if _resolve(s, TAG) in s:
    print('283: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'283: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:221:3:0:414:ea8b50e448ae28b7:d8cb4fc4619ce694df78e8b8:3eecc744301ebe582f5c9040'), f'''				Color colorElement = _colorData.Colors[(int)(num9 >> 32)]; {TAG}: 16-byte element at Colors + 0x20 + 16 * index
				Color color2 = new Color(colorElement.r, colorElement.g, colorElement.b); {TAG}: alpha 1 (fmov s3, #1.0)
''', 'element color')  # anchor: 3 line(s) of LinkedObjectMenuField_ColorArray.cs, LinkedObjectMenuField_ColorArray.UpdateUI
sub(_anchor('A1:103:2:0:226:1eb519c0ec8c5adb:264cfbb59ec2c32ae051afa5:64d602e3fc3654a42efd108a'), '', 'note')  # anchor: 2 line(s) of LinkedObjectMenuField_ColorArray.cs, LinkedObjectMenuField_ColorArray.UpdateUI
write(P, s)
print('283: LinkedObjectMenuField_ColorArray.UpdateUI element color')
