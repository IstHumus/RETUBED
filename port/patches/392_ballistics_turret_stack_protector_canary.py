"""ProjectileCbHitSend.Distribute and TurretBase.Fire: stack-guard re-loads on the failure paths (see port/REPAIRS.md
#392; the #292 treatment). RUNTIME (exception paths only).

Both methods are stack-protected: Distribute (0x4FFED8C) loads the guard with `mrs x8, tpidr_el0` (0x4FFEDB8) and
calls __stack_chk_fail (0x9D9AF80) at 0x4FFFA80; TurretBase.Fire (0x4D281E8) with `mrs x23, tpidr_el0` (0x4D28210),
__stack_chk_fail at 0x4D28738. Before each throw helper the guard ([tpidr_el0 + 0x28]) is loaded again and compared
with the saved copy; Rewind left the re-loads as `__Rewind.Opaque<long>("__load8((__undefined() + 40L))")`, so a
null / bounds failure in these methods (projectile hit distribution: every projectile hit callback; turret firing)
threw NotSupportedException instead of the game's NullReferenceException / IndexOutOfRangeException. The guard does
not change within a run, so the re-load equals the saved value, which Rewind already wrote as the constant
6004495994766836050L (Distribute: `long num`; Fire: the comparisons). The `__StackCheckFail` effects stay (stack-
smashing handler only).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '/* REPAIRED (port/REPAIRS.md #392): stack guard re-load = saved guard */'
LOAD = '__Rewind.Opaque<long>("__load8((__undefined() + 40L))")'
for P, n_expect in (('Footlong/Footlong/Ballistics/ProjectileCbHitSend.cs', 9), ('Footlong/Footlong/TurretBase.cs', 2)):
    if not os.path.exists(path(P)):
        print(f'392: {P} not in this tree'); continue
    s = read(P)
    if 'REPAIRED (port/REPAIRS.md #392)' in s:
        print(f'392: {P} already applied'); continue
    n = s.count(LOAD)
    if n != n_expect: raise SystemExit(f'392: {P} canary re-loads x{n} (expected {n_expect})')
    if '6004495994766836050L' not in s: raise SystemExit(f'392: {P} has no saved-guard constant')
    s = s.replace(LOAD, '6004495994766836050L ' + TAG)
    write(P, s)
    print(f'392: {P} {n} canary re-loads')
