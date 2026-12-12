"""TeleportArc.Subdivide: the subdivision buffer's length is 2n - 1 on the first call too (lost assignment). RUNTIME.

Subdivide(line) reuses `subdivisionBuffer` when its length is 2 * line.Length - 1 and allocates a new one otherwise.
Rewind computed that length into `num` only inside `if (array != null)`, so on the very first call (buffer still
null) it allocated `new Vector3[0]` and the midpoint loop's first store threw IndexOutOfRangeException out of
UpdateLineRenderer (the teleport arc's first frame); the next call found a non-null buffer and recovered.

Machine code (TeleportArc.Subdivide, 0x4CEE4B0):
  0x4CEE4F0 ldr x10, [x20, #0x128]   subdivisionBuffer
  0x4CEE4F4 lsl w9, w8, #1           2 * line.Length
  0x4CEE4F8 cbz x10, 0x4CEE510       null buffer ->
  0x4CEE510 sub w1, w9, #1           length = 2n - 1
  0x4CEE520 bl 0x48A121C             new Vector3[length]  (il2cpp_array_new)
so the null path allocates 2n - 1 elements, as the non-null path does.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #301)'
P = 'Footlong/Footlong/TeleportArc.cs'
if not os.path.exists(path(P)):
    print('301: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('301: already applied'); sys.exit(0)
old = _anchor('A1:710:6:0:147:05ada9fd770df453:a3737138addd0a1d6e350a22:a3737138addd0a1d6e350a22')  # anchor: 6 line(s) of TeleportArc.cs, ArcPoint.Subdivide
new = f'''				Vector3[] array = subdivisionBuffer;
				int num3 = num2 << 1;
				num = num3 + -1; {TAG}: 2n - 1 on the null-buffer path too (0x4CEE510)
				if (array != null)
				{{
					if (num == array.Length)'''
if s.count(_resolve(s, old)) != 1:
    raise SystemExit(f'301: Subdivide buffer-size block x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), new)
write(P, s)
print('301: TeleportArc.Subdivide - buffer length 2n - 1 on the first call')
