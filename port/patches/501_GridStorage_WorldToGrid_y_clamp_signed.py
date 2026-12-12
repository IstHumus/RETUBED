"""GridStorage.WorldToGrid: the inlined ClampToGrid tests the row's sign on the signed 64-bit value. RUNTIME.

WorldToGrid rounds a local position to a cell and clamps it into [0, gridSize] (ClampToGrid inlined). Machine code
GridStorage::WorldToGrid 0x4CB492C:
  4cb4b1c  lsl  x8, x8, #0x20          ; x8 = row << 32 (0x8000000000000000 when the rounded value was infinite)
  4cb4b58  cmp  x8, #0                 ; SIGNED 64-bit compare = row >= 0
  4cb4b60  csel x8, xzr, x10, lt       ; row < 0 -> 0, else min(row, gridSize.y)
Rewind typed the register `ulong num15`, so `num15 >= 0L` is always true and a negative row was passed through
unclamped (a world point below a grid inventory gave row -1, -2, ...) where Quest gives row 0. The column test was
already 32-bit (`cmp w9, #0`). Fix: `(long)num15 >= 0L` at both uses on the line (#061 fixed the same test in the
non-inlined ClampToGrid).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 501
TAG = f'// REPAIRED (port/REPAIRS.md #{N}): cmp x8, #0 / csel lt @0x4CB4B58 (signed row test)'
REL = 'Footlong/Footlong/GridStorage.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
HEAD = _anchor('A1:1142:1:0:113:9b09b4fdd478905c:9b09b4fdd478905cd1ac3d4c:e277aaae9a23db68bd04f09d')  # anchor: 1 line(s) of GridStorage.cs, CG_UpdateAnimsDelayed_d__65.WorldToGrid
i = s.find(_resolve(s, HEAD))
if i < 0 or s.count(_resolve(s, HEAD)) != 1:
    raise SystemExit(f'{N}: WorldToGrid return anchor x{s.count(_resolve(s, HEAD))}')
j = s.index('\n', i)
line = s[i:j]
if line.count('(num15 >= 0L)') != 2:
    raise SystemExit(f'{N}: expected 2 sign tests on the line, found {line.count("(num15 >= 0L)")}')
new = line.replace('(num15 >= 0L)', '((long)num15 >= 0L)') + ' ' + TAG
write(REL, s[:i] + new + s[j:])
print(f'{N}: GridStorage.WorldToGrid clamps a negative row to 0')
