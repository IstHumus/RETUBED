"""GeneratedLevel.GetPropPoints: the iterator's fault handler (see port/REPAIRS.md #224). RUNTIME (error path). After 173.

The same pattern as #173 (runtime-gaps), at a site #173 does not list: <GetPropPoints>d__8.MoveNext (0x4F796EC) walks
every layer's prop points with an inner foreach; its landing pad (0x4F79998) parks the exception, calls the fault
lambda 0x4110228 and rethrows it (bl 0x48A13D0). The lambda reads the iterator from the frame and, when its state is 1
or -3, tail-calls <>m__Finally1 (0x4F799E0) - the body of the iterator's own Dispose (0x4F796D0: state == 1 ||
state == -3 -> <>m__Finally1), inlined. Rewind printed the call as `__Rewind.Effect("__native_0x4100E5C(__frame(),
...)")`, which throws NotSupportedException in place of the real exception and skips the Dispose. Fix:
`((IDisposable)this).Dispose();` before the existing `throw;`. GetPropPoints feeds the prop spawning of every level
(HallwayContents.SpawnProps, LevelLayoutUtils' prop passes); this only matters when a prop point throws.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'PCG', 'GeneratedLevel.cs')
if not os.path.exists(path(P.replace(_resolve(P, os.sep), '/'))):
    print('224: GeneratedLevel not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #224)'
if _resolve(s, TAG) in s:
    print('224: already applied'); sys.exit(0)
old = _anchor('A1:176:2:0:96:ad862217c164d61d:d58474403699292ba93d1097:d58474403699292ba93d1097')  # anchor: 2 line(s) of GeneratedLevel.cs, call
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'224: fault handler x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''						((IDisposable)this).Dispose(); {TAG}: fault lambda 0x4110228 = the iterator's Dispose (0x4F796D0), inlined
						throw;''')
write(P, s)
print('224: GeneratedLevel.GetPropPoints fault handler')
