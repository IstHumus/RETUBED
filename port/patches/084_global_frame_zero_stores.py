"""Zero stores into stack slots: `__Rewind.Effect("__store8(__frame(), 0L)");` removed (see REPAIRS.md #084).

IL2CPP zeroes 8 bytes of a struct local before its fields are written (a TypeHandle about to be overwritten by
`new ...TypeHandle(ref state)`, a job struct about to be filled field by field); Rewind could not name the slot and
left a placeholder that throws. In the generated `__AssignHandles` of BallisticFreezeSystem, EndUpdates and
SelectUpdatesSystem (and BallisticFreezeSystem's OnCreate) it threw once at start-up and left the systems' type
handles unassigned - those systems never worked; in ProjectileResolveSystem.ScheduleBackward it threw (silently, in
Burst) every frame a projectile flew. Every site's slot is overwritten by the next statements, so the store is
dropped. RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

LINE = re.compile(r'^\t+__Rewind\.Effect\("__store8\(__frame\(\), 0L\)"\);\n', re.M)

n = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__store8(__frame(), 0L)' not in s:
        continue
    t, k = LINE.subn('', s)
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(t)
        n += k; files += 1
print(f'084: stack-slot zero stores removed {n} in {files} files')
