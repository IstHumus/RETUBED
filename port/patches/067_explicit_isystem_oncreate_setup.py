"""ISystem structs with an explicit `void ISystem.OnCreate`: the query set-up never ran (see port/REPAIRS.md #067).

#021 hooks the recovered generator set-up (__PortOnCreateForCompiler: EntityQuery / TypeHandle creation) into the
system's OnCreate. Where the system implements `ISystem.OnCreate` explicitly, #021 found no public OnCreate and added
one - but Entities calls the interface method, so the added public OnCreate never ran and the queries stayed default.
Found by the first player run (unity_test_kit, 2026-12-06): ClearSourceCollidersSystem's OnUpdate removed a component
by an invalid query -> native crash in Burst code. Fix: call the set-up first thing in the explicit ISystem.OnCreate
and drop #021's dead public wrapper (ApplySpawnPositionSystem, ClearSourceCollidersSystem, ProjectileResolveGroup).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

CALL = '__PortOnCreateForCompiler(ref state); // REPAIRED (port/REPAIRS.md #021): recovered generator set-up, was OnCreateForCompiler'
n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if CALL not in s or 'void ISystem.OnCreate(ref SystemState state)' not in s: continue
    # the wrapper #021 added: public void OnCreate(ref SystemState state) { <CALL> }
    t, k = re.subn(r'(?m)^(?P<i>[ \t]*)public void OnCreate\(ref SystemState state\)\n(?P=i)\{\n(?P=i)\t' + re.escape(CALL) + r'\n(?P=i)\}\n\n?', '', s)
    if k != 1: raise SystemExit('067: wrapper shape not found in ' + f)
    t, k = re.subn(r'(?m)^(?P<i>[ \t]*)(?P<sig>(?:unsafe )?void ISystem\.OnCreate\(ref SystemState state\))\n(?P=i)\{\n',
                   lambda m: f"{m['i']}{m['sig']}\n{m['i']}{{\n{m['i']}\t__PortOnCreateForCompiler(ref state); // REPAIRED (port/REPAIRS.md #067): the set-up must run in the OnCreate Entities calls\n", t)
    if k != 1: raise SystemExit('067: explicit ISystem.OnCreate not found once in ' + f)
    open(f, 'w', encoding='utf-8', newline='').write(t); n += 1
print(f'067: explicit ISystem.OnCreate now runs the query set-up: {n} systems')
