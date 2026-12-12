"""Statements that only read an absolute address -> dropped (see port/REPAIRS.md #107). RUNTIME. Runs after 099.

`__Rewind.Effect("__load8(173720328L)");` on its own: IL2CPP reading a class's static-fields pointer or klass (the
class-initialization check before a static access) whose value the code never uses. The placeholder throws, so the
statement killed every path through it - LevelLayoutUtils.DepenetrateRooms (Facility level layout), the Stilts and
Habs layout creators, Challenge_Manager, AIManager, ... Dropping it changes nothing else: the static access that
follows is printed as plain C#, and the runtime initializes the class itself.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

PAT = re.compile(r'(?m)^([ \t]*)__Rewind\.Effect\("__load[1248]\(\d+L\)"\);[ \t]*$')
n = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__Rewind.Effect("__load' not in s: continue
    t, k = PAT.subn(r'\1// (unused class-initialization read dropped: port/REPAIRS.md #107)', s)
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(t); n += k; files += 1
print(f'107: unused absolute loads dropped: {n} in {files} files')
