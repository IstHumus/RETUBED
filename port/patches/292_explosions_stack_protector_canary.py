"""ForceExplosion.Explode / FragExplosion.Explode / GravSinkExplosion.Update (and four more, below): the stack-protector
canary loads on the failure paths (see port/REPAIRS.md #292). RUNTIME (exception paths only).

The three methods are stack-protected (ForceExplosion.Explode: `mrs x25, tpidr_el0; ldr x8, [x25, #0x28]` at
0x4E4A830..0x4E4A83C, the guard saved on the frame). Before each IL2CPP throw helper (0x48A13D8 NRE, 0x48A13E0
IndexOutOfRange) the guard is loaded again and compared with the saved copy; only on a mismatch does the code call
__stack_chk_fail (0x9D9AF80). #215 already gave the saved copy its constant (`long num = 6004495994766836050L`, Rewind's
canary stand-in); the re-loads were left as `__Rewind.Opaque<long>("__load8((__undefined() + 40L))")`, so a null /
bounds failure inside these methods (a destroyed rigidbody or sosig in the blast set, ...) threw NotSupportedException
instead of the game's NullReferenceException / IndexOutOfRangeException. The guard cannot change within a run, so the
re-load equals the saved value: repaired by giving the re-loads the same constant. The normal explosion paths are
unchanged. The `__StackCheckFail` effects stay: they are the stack-smashing handler (abort) and are only reached on a
canary mismatch.

The same re-loads, also only on null / bounds failure paths, in KinematicCharacterMotor.UpdatePhase1 (player
movement), ObjectImpacts.LateUpdate (impact sounds), FacilityScoreboard.Start and the SimpleDestructible coroutine;
all of them compare with the same constant. Not included here (other owners' files): ProjectileCbHitSend.Distribute
(ballistics, 9), TurretBase.Fire (2), SosigGun / SosigBody (Sosig*).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '/* REPAIRED (port/REPAIRS.md #292): stack guard re-load = saved guard */'
LOAD = '__Rewind.Opaque<long>("__load8((__undefined() + 40L))")'
for P, n_expect in (('Footlong/Footlong/ForceExplosion.cs', 7), ('Footlong/Footlong/FragExplosion.cs', 2),
                    ('Footlong/Footlong/GravSinkExplosion.cs', 14),
                    ('Footlong/KinematicCharacterController/KinematicCharacterMotor.cs', 3),
                    ('Footlong/Footlong/ObjectImpacts.cs', 10), ('Footlong/Footlong/FacilityScoreboard.cs', 3),
                    ('Footlong/Footlong/SimpleDestructible.cs', 1)):
    if not os.path.exists(path(P)):
        print(f'292: {P} not in this tree'); continue
    s = read(P)
    if 'REPAIRED (port/REPAIRS.md #292)' in s:
        print(f'292: {P} already applied'); continue
    n = s.count(LOAD)
    if n != n_expect: raise SystemExit(f'292: {P} canary re-loads x{n} (expected {n_expect})')
    s = s.replace(LOAD, '6004495994766836050L ' + TAG)
    write(P, s)
    print(f'292: {P} {n} canary re-loads')
