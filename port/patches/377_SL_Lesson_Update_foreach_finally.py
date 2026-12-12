"""SL_Lesson.Update: the ammo count loop's `foreach` finally (see port/REPAIRS.md #377). RUNTIME (Hub lessons with
spawnAmmoIfPlayerRunsOut).

0x4D337DC: `foreach (GameObject o in spawnedObjects)` counts unfired rounds, loaded magazines and unpinned grenades
(0x4D33BD0..0x4D33D10). IL2CPP's try/finally: the frame pair at sp+0x20 is {exception = null, &enumerator}
(0x4D33BCC: stp xzr, x8, [sp,#0x20]); the catch-all landing pad (0x4D33D7C) stores the caught exception in the first
word; both exits call the finally lambda 0x40FD770 = List<T>.Enumerator.Dispose (0x85B6BA4, a no-op) and, if the stored
exception is not null, rethrow it (0x48A13D0). Then, with no ammo left, the fallback round is spawned at the bay's
Weapon4 point (0x4D33DA4..).
Rewind took the exception slot for the enumerator's list field (`catch (Exception e) { enumerator._list = e; }` -
an exception in the loop was swallowed) and left the finally lambda as `__Rewind.Effect("__native_0x40EE8A0(...)")`,
which threw every frame of such a lesson step. Rebuilt as the finally: Dispose, and rethrow from the catch.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 377
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/SL_Lesson.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD_CATCH = (_anchor('A1:1192:5:0:146:90e6c32c900c3f33:e1e1ac94161e0ddacfd551c2:b4acf6069bb1e58b654b4308'))  # anchor: 5 line(s) of SL_Lesson.cs, CG_delayed_SceneRestore_d__35.Update
NEW_CATCH = (f'\t\t\tcatch (Exception) {TAG}: the landing pad keeps the exception for the finally, which rethrows it\n\t\t\t{{\n'
             '\t\t\t\tenumerator2.Dispose();\n'
             '\t\t\t\tthrow;\n'
             '\t\t\t}\n')
if s.count(_resolve(s, OLD_CATCH)) != 1: raise SystemExit(f'{N}: the loop catch is not there exactly once')
s = s.replace(_resolve(s, OLD_CATCH), NEW_CATCH)
lines = [l for l in s.split('\n') if _resolve(l, _anchor('A1:1200:1:2:36:a948bf8c9160bbf0:a948bf8c9160bbf0bc865f7d:60bd08aa8a2e2e329a3228d2')) in l]  # anchor: 1 line(s) of SL_Lesson.cs, CG_delayed_SceneRestore_d__35.Update
if len(lines) != 1: raise SystemExit(f'{N}: the finally placeholder is not there exactly once')
ind = re.match(r'\t*', lines[0]).group(0)
s = s.replace(_resolve(s, lines[0]), f'{ind}enumerator2.Dispose(); {TAG}: the finally lambda 0x40FD770 (List<T>.Enumerator.Dispose)')
write(P, s)
print(f'{N}: SL_Lesson.Update: foreach finally rebuilt')
