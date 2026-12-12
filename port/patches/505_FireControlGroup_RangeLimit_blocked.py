"""FireControlGroup.SelectorProperty.RangeLimit: a Blocked property limits its range by the clamped strength. RUNTIME.

RangeLimit(strength, fcg) returns the (min, max) range a fire-control property (trigger, selector, safety...) may
move in. Machine code 0x4F117C0 (s8 = strength, s1 = 1, s0 = s2 = 0; state = [x19, #4]):
  state 2 Blocked      4f118a0: fcmp s8, s1 ; fcsel s0, s1, s8, gt ; fcmp s8, #0.0 ; fcsel s0, s2, s0, mi  -> t = clamp01
                       s4 = Position, s3 = Position - 1 ; min = t * Position, max = t * (Position - 1) + 1
  state 5 ClampedRange 4f11880: the same t with PositionRange.x / .y - 1
Rewind kept `num = min(strength, 1)` and `flag = strength < 0` (t = flag ? 0 : num) in the ClampedRange arm only;
the Blocked arm reached the shared tail with num = 0, so t = 0 and the range was (0, 1): a Blocked property was not
held at its position at all. Fix: the same two assignments in the Blocked arm (one-path assignment, #491 class).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 505
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/FirearmModules/FireControlGroup.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = (_anchor('A1:2339:7:0:159:fbec03256bd0c763:b6e31bddf985ceef2b1bf08c:236689d00985530099f8b8ea'))  # anchor: 7 line(s) of FireControlGroup.cs, SelectorProperty.RangeLimit
NEW = ('\t\t\t\t\t\tif (state == PropertyState.Blocked)\n\t\t\t\t\t\t{\n'
       '\t\t\t\t\t\t\tfloat position = Position;\n'
       '\t\t\t\t\t\t\tnum2 = position + -1f;\n'
       '\t\t\t\t\t\t\tnum3 = position;\n'
       f'\t\t\t\t\t\t\tnum = ((!(1f < strength)) ? strength : 1f); {TAG}: fcsel s0, s1, s8, gt @0x4F118B0\n'
       f'\t\t\t\t\t\t\tflag = strength < 0f; {TAG}: fcsel s0, s2, s0, mi @0x4F118BC\n'
       '\t\t\t\t\t\t\tgoto IL_00f9;\n')
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, OLD))}')
write(REL, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: FireControlGroup.SelectorProperty.RangeLimit limits a Blocked property')
