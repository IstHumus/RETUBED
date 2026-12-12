"""Facility runtime: room occlusion and laser raycasts (see port/REPAIRS.md #111). RUNTIME. Runs after 099 and 105.

* PROcclusionRoom.DoesBoundsTouchRoom: the cached world bounds (a Nullable<Bounds> at 0x44, dump.cs) were copied
  through a raw read at this+69 and a lost chunk (`__chunk()`): both threw for every occludable in a generated level.
  `num` (the center's x and y, as one 64-bit value) now comes from the cached bounds; the chunk marker is dropped.
* LaserRaycasts.Schedule (every frame a laser sight exists): IL2CPP's inlined store of each RaycastCommand into the
  native buffer, printed as raw writes at offsets 0..48 of a 52-byte stride -> `commands[i] = raycastCommand` (the
  same copy, in the engine's own layout); an empty `if (__undefined() == 0) {}` dropped; the sub-array length picks
  between num5 and scheduledCount, which are equal when the loop exits -> scheduledCount.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #111)'
done = []

P = os.path.join('Footlong', 'Footlong', 'PROcclusion', 'PROcclusionRoom.cs')
if not os.path.exists(os.path.join(os.environ.get('PORT_SRC') or os.path.join(os.path.dirname(__file__), '..', 'src'), P)):
    import glob
    from _lib import SRC
    P = os.path.relpath(glob.glob(os.path.join(SRC, '**', 'PROcclusionRoom.cs'), recursive=True)[0], SRC)
s = read(P)
old = _anchor('A1:111:1:3:76:0923cd1d005c9c6d:0923cd1d005c9c6d9d7d3846:99e8c0cc52fd1adcb30aba1a')  # anchor: 1 line(s) of PROcclusionRoom.cs, PROcclusionRoom.DoesBoundsTouchRoom
if s.count(_resolve(s, old)) != 1: raise SystemExit('111: PROcclusionRoom raw read not found')
s = s.replace(_resolve(s, old), 'num = global::Footlong.PortCompat.PortBits_Footlong.Of(cachedWorldBounds.GetValueOrDefault().center); ' + TAG)
old = '__Rewind.Effect("__chunk()");'
if s.count(_resolve(s, old)) != 1: raise SystemExit('111: PROcclusionRoom chunk marker not found')
s = s.replace(_resolve(s, old), '// (lost-chunk marker dropped: the copy is the line above) ' + TAG)
write(P, s); done.append('PROcclusionRoom.DoesBoundsTouchRoom')

P = os.path.join('Footlong', 'Footlong', 'LaserRaycasts.cs')
s = read(P)
s, n = re.subn(r'\n[ \t]*if \(__Rewind\.Opaque<int>\("__undefined\(\)"\) == 0\)\n[ \t]*\{\n[ \t]*\}', '', s)
if n != 1: raise SystemExit(f'111: LaserRaycasts empty guard: {n}')
lines = s.split('\n')
idx = [i for i, l in enumerate(lines) if 'PortRaw_Footlong.Of(ref commands).m_Buffer + num4 * 52' in l]
if len(idx) != 7 or idx[-1] - idx[0] != 6: raise SystemExit(f'111: LaserRaycasts raw stores: {idx}')
ind = re.match(r'[ \t]*', lines[idx[0]]).group(0)
lines[idx[0]:idx[-1] + 1] = [ind + 'commands[(int)num4] = raycastCommand; ' + TAG + ': the struct store IL2CPP inlined']
s = '\n'.join(lines)
old = _anchor('A1:129:1:3:85:72be1384d25f1486:72be1384d25f148626e04fe9:75710bc2aa7d6de14fe83669')  # anchor: 1 line(s) of LaserRaycasts.cs, CompleteStep.Schedule
if s.count(_resolve(s, old)) != 1: raise SystemExit('111: LaserRaycasts length not found')
s = s.replace(_resolve(s, old), 'int length2 = scheduledCount; ' + TAG + ' (num5 == scheduledCount after the loop)')
write(P, s); done.append('LaserRaycasts.Schedule')
print(f'111: {", ".join(done)}')
