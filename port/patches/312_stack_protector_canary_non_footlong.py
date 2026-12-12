"""Stack-protector canary placeholders in Footlong.Ballistics and Footlong.Damage. RUNTIME (exception paths only).

The same pattern as #245 (FirearmBase.Fire): functions compiled with the stack protector reload the canary
(tpidr_el0 + 0x28 - Rewind's `__Rewind.Opaque<long>("__load8((__undefined() + 40L))")`) and compare it with the saved
copy (Rewind's sentinel 6004495994766836050L) before every call to IL2CPP's noreturn throw helpers:
    canary intact ? bl 0x48A13D8 / 0x48A13E0 (raise NullReference / IndexOutOfRange) : bl __stack_chk_fail.
The canary cannot change in a managed program, so the load is the sentinel: each `!= sentinel` test is false and each
`== sentinel` test true, i.e. the failure paths throw the NullReferenceException / IndexOutOfRangeException the game
raises instead of NotSupportedException from the placeholder; the __stack_chk_fail tails become unreachable.
Sites (all on null-check / bounds-check failure paths; no normal path reaches them):
  Footlong.Ballistics: ApplySpawnPositionSystem.__AssignHandles, InfoTrailRenderSystem.OnUpdate,
  ProjectilePhysicsMoveSystem.OnUpdate (per-frame; the null paths of a projectile's source-collider list),
  VfxTrailInitializationSystem.OnUpdate, VfxTrailRenderSystem.OnUpdate;
  Footlong.Damage: IInheritDamageSource.SetInChildren (its tests were already constant; only the tail).
Each canary load becomes the sentinel; each `__StackCheckFail(); __noreturn();` tail becomes a throw (unreachable).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = 'REPAIRED (port/REPAIRS.md #312)'
FILES = [
    'Footlong.Ballistics/Footlong/Ballistics/ApplySpawnPositionSystem.cs',
    'Footlong.Ballistics/Footlong/Ballistics/InfoTrailRenderSystem.cs',
    'Footlong.Ballistics/Footlong/Ballistics/ProjectilePhysicsMoveSystem.cs',
    'Footlong.Ballistics/Footlong/Ballistics/VfxTrailInitializationSystem.cs',
    'Footlong.Ballistics/Footlong/Ballistics/VfxTrailRenderSystem.cs',
    'Footlong.Damage/Footlong/Damage/IInheritDamageSource.cs',
]
LOAD = '__Rewind.Opaque<long>("__load8((__undefined() + 40L))")'
TAIL = re.compile(r'(?m)^(\t+)__Rewind\.Effect\("__StackCheckFail\(\)"\);\n\1__Rewind\.Effect\("__noreturn\(\)"\);\n')
done = 0
for P in FILES:
    if not os.path.exists(path(P)):
        print(f'312: {P} not in this tree'); continue
    s = read(P)
    if _resolve(s, TAG) in s:
        print(f'312: {os.path.basename(P)} already applied'); continue
    n_load = s.count(_resolve(s, LOAD))
    n_tail = len(TAIL.findall(s))
    if n_load == 0 and n_tail == 0:
        raise SystemExit(f'312: {P}: no canary load or stack-check tail')
    s = s.replace(_resolve(s, LOAD), f'6004495994766836050L /* {TAG}: stack-protector canary, intact */')
    s = TAIL.sub(lambda m: f'{m.group(1)}throw new InvalidOperationException("__stack_chk_fail"); // {TAG}: unreachable (the canary is intact)\n', s)
    if _resolve(s, _anchor('A1:1:1:0:13:f622329f717c750f:f622329f717c750ffc8fe0c4:f622329f717c750ffc8fe0c4')) not in s:  # anchor: 1 line(s) of GraphicsSetter.cs, ?
        raise SystemExit(f'312: {P}: no `using System;` for InvalidOperationException')
    write(P, s)
    done += 1
    print(f'312: {os.path.basename(P)} - {n_load} canary loads, {n_tail} stack-check tails')
