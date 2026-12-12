"""StripperClipSocket.Update: the previous position is the socket's position on every path. RUNTIME.

The stripper-clip socket of a rifle (SKS, Mosin...) differentiates its position each frame into _vel / _accel
(clip inertia, ejection). Machine code StripperClipSocket::Update 0x4EA75D4:
  4ea767c  bl Transform::get_position ; 4ea7684 stp q0, q1, [sp] ; 4ea7688 fmov s8, s2   (x, y saved; z in s8)
  clip removed   4ea7858 bl RemoveClip -> b 4ea795c
  no clip        TryInsertClip loop -> 4ea7918 b 4ea795c
  clip seated    4ea7928 ldp q1, q0, [sp] -> 4ea7960
  4ea795c  ldp q1, q0, [sp]
  4ea7960  stp s1, s0, [x19, #0xa8] ; 4ea7964 str s8, [x19, #0xb0]      ; _posPrev = position (all paths)
Rewind declared x = 0f, y = 0f and assigned them on the seated-clip path only, so with no clip (and on the frame a
clip came out) _posPrev became (0, 0, z): the next frame's velocity and acceleration jumped by position / dt (a
spike the frame a clip goes in). Fix: _posPrev = the position read at the top (one-path assignment, #491 class).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 506
TAG = f'// REPAIRED (port/REPAIRS.md #{N}): stp s1, s0 / str s8 @0x4EA7960 on every path'
REL = 'Footlong/Footlong/StripperClipSocket.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = _anchor('A1:405:2:0:45:986587c878bea15c:509fc4665e647c1201fdcfc2:d7beb243c4cd44fa2563b7ff')  # anchor: 2 line(s) of StripperClipSocket.cs, SavedState.Update
NEW = f'\t\t\t_posPrev = new Vector3(position.x, position.y, position.z); {TAG}\n'
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, OLD))}: {OLD.strip()}')
write(REL, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: StripperClipSocket.Update stores the socket position as _posPrev on every path')
