"""NavMeshLinkExtension.Traverse_Drop: the out direction is end - start on every path. RUNTIME.

A sosig dropping down a nav-mesh link (ledge drop) gets position, direction and onGround from Traverse_Drop each
tick. Machine code NavMeshLinkExtension::Traverse_Drop 0x5002C64 (start in s0..s2 kept in q0/q1/s9, end in
s3..s5 kept in q3/q4/s8 on the stack): all three paths (step-off < 0.1, fall < 0.9, recovery) join at
  5002f70  fsub s2, s5, s7     ; end.x - start.x
  5002f78  fsub s0, s4, s6     ; end.y - start.y
  5002f80  fsub s1, s8, s9     ; end.z - start.z
  5002f90  stp  s2, s0, [x19] ; 5002f98 str s1, [x19, #8]   -> direction
(paths 2 and 3 reload q5 = end.x, q4 = end.y, q6 = start.y, q7 = start.x from [sp] before the join, 0x5002E40..
0x5002E48 / 0x5002F10..0x5002F40 / 0x5002F6C). Rewind kept start.x, start.y, end.x, end.y in locals assigned on the
first path only (`num`..`num4 = 0f`), so after the first 10% of the drop the direction was (0, 0, end.z - start.z).
Fix: direction = end - start, read from the parameters as the machine code does.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 502
TAG = f'// REPAIRED (port/REPAIRS.md #{N}): end - start on every path (join 0x5002F70)'
REL = 'Footlong/Footlong/AI/NavMeshLinkExtension.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = _anchor('A1:591:2:0:70:e9ffb962dee5c53b:8c651a4429b88497f3d242bd:f15569b72b3d01c6f5a3cf8e')  # anchor: 2 line(s) of NavMeshLinkExtension.cs, NavMeshLinkExtension.Traverse_Drop
NEW = f'\t\t\tdirection = new Vector3(end.x - start.x, end.y - start.y, end.z - start.z); {TAG}\n'
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, OLD))}: {OLD.strip()}')
write(REL, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: NavMeshLinkExtension.Traverse_Drop direction = end - start on every path')
