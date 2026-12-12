"""ResourcePooper.TryAdvanceCursorForItem: the left-edge test uses the table's minimum X on both paths. RUNTIME.

The Facility Vendo's resource extraction ("withdraw" 200 Meat / Mustard / Metal into a physical cube) places each
cube on the spawn-shelf table through TryAdvanceCursorForItem; when it returns false the pooper refunds the
amount, marks the table full and shows "could not export everything". Machine code 0x4E093AC:
  s17 = _tableBounds.center.x [x0+0x58], s18 = _tableBounds.extents.x [x0+0x64]
  row-wrap path   4e09434  fsub s5, s17, s18      ; minX
  no-wrap path    4e0944c  fsub s5, s17, s18      ; minX (the same value on this path too)
  4e09470  fadd s5, s5, s0  (s0 = -1e-5)
  4e09454.. fcmp s19, s6 ; 4e0947c fccmp s1, s5, #8, ls ; cset w9, ge   -> (cursor+size.x <= maxX+eps) && (cursorX >= minX-eps)
Rewind declared `float num = 0f` and assigned `num = num5 - num6` (minX) on the wrap path only, so on the no-wrap
path (every first cube of a layer, and every cube that fits in the current row) the test became
`cursorX >= -1e-5`. The table is centered on the pooper, so the first cursor (minX) is negative: the test failed,
TryPoopModule returned false, the currency was refunded and nothing was ever withdrawn. Fix: assign minX on the
no-wrap path as well (lost assignment).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 491
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/ResourcePooper.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = (_anchor('A1:1360:8:0:97:ddf2825ae4319932:0afee653481d0d5aa3532aa7:861f739fe26792b661176e4f'))  # anchor: 8 line(s) of ResourcePooper.cs, CG_TryPoopModule_d__45.TryAdvanceCursorForItem
NEW = ('\t\t\telse\n\t\t\t{\n'
       f'\t\t\t\tnum = num5 - num6; {TAG}: 0x4e0944c fsub s5, s17, s18 (minX on this path too; was 0)\n'
       '\t\t\t\tnum12 = _cursorZ;\n\t\t\t\tnum11 = num8;\n\t\t\t\tnum13 = num7;\n\t\t\t}\n'
       '\t\t\t_cursorX = num13;\n')
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: TryAdvanceCursorForItem anchor x{s.count(_resolve(s, OLD))}')
write(REL, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: ResourcePooper.TryAdvanceCursorForItem tests the cursor against the table minX on both paths')
