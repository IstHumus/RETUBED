"""FirearmBase.Fire / SimpleGun.Fire: the null-check and bounds-check failure paths throw NRE / IndexOutOfRange (see
port/REPAIRS.md #245). RUNTIME (exception paths only).

Both functions are compiled with the stack protector (FirearmBase.Fire 0x4E44E48: `mrs x24, tpidr_el0; ldr x8,
[x24, #0x28]; str x8, [sp, #0x488]`; SimpleGun.Fire 0x4EA1CCC the same through x23). Before every call to IL2CPP's
noreturn throw helpers the epilogue's canary check is repeated (FirearmBase.Fire 0x4E465C8..0x4E465FC):
    canary == [sp+0x488] ? bl 0x48A13D8 (raise NullReferenceException) / bl 0x48A13E0 (raise IndexOutOfRange)
                         : bl 0x9D9AF80 (__stack_chk_fail).
Rewind lifted the canary load as `__Rewind.Opaque<long>("__load8((__undefined() + 40L))")` compared with a placeholder
constant, so every null-check failure in Fire (a gun without a muzzle, a round without internal ballistics, a missing
Haptic / Audio / EventTracker singleton, ...) threw NotSupportedException from the placeholder instead of the
NullReferenceException (or IndexOutOfRangeException) the game raises. The canary cannot differ in a managed program,
so the paths are: IL_1d23 / IL_1cda -> throw NullReferenceException, IL_1d01 -> throw IndexOutOfRangeException
(FirearmBase.Fire); IL_05a5 / IL_0391 -> throw NullReferenceException (SimpleGun.Fire). No normal path reaches them.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #245)'


def patch(P, subs, label):
    if not os.path.exists(path(P)):
        print(f'245: {P} not in this tree'); return
    s = read(P)
    if _resolve(s, TAG) in s:
        print(f'245: {label} already applied'); return
    for old, new, what in subs:
        if s.count(_resolve(s, old)) != 1: raise SystemExit(f'245: {label} {what} x{s.count(_resolve(s, old))}')
        s = s.replace(_resolve(s, old), new)
    write(P, s)
    print(f'245: {label} stack-protector throw paths')


patch('Footlong/Footlong/FirearmBase.cs', [
    (_anchor('A1:984:15:0:330:02f41fea0889fe50:3dc10f7647800b2d5bc6c867:2eacc2c7014e7ac1643e1d6b'), f'''			IL_1d23:
			throw new NullReferenceException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13D8
''', 'IL_1d23'),  # anchor: 15 line(s) of FirearmBase.cs, FirearmBase.Fire
    (_anchor('A1:1232:4:0:97:139c8b2e755418af:93765a32c3b3e837cd2e5cdb:210aacc11e56a0f40fbca237'), f'''			IL_1cda:
			throw new NullReferenceException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13D8
''', 'IL_1cda'),  # anchor: 4 line(s) of FirearmBase.cs, FirearmBase.Fire
    (_anchor('A1:1311:7:0:169:252a6823bca9daf4:0028d30756b1b4581f9acb16:8367f558f0bebf2883cef48e'), f'''			IL_1d01:
			throw new IndexOutOfRangeException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13E0
''', 'IL_1d01'),  # anchor: 7 line(s) of FirearmBase.cs, FirearmBase.Fire
    (_anchor('A1:197:2:0:147:801f9d31ec40b1e8:d9ff79f927274af2978fe878:038b7947dfeeec379180ac9b'), '', 'note'),  # anchor: 2 line(s) of FirearmBase.cs, FirearmBase.Fire
], _anchor('A1:162:1:47:16:50437500e5d8daab:50437500e5d8daab30242be6:650e522d9a1f4a152fa7aaa0'))  # anchor: 1 line(s)

patch('Footlong/Footlong/SimpleGun.cs', [
    (_anchor('A1:325:4:0:101:6c59a6bf5d6f2265:02f3a54a331703d798095b65:4292e677bf29ad48005eff70'), f'''			IL_05a5:
			throw new NullReferenceException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13D8
''', 'IL_05a5'),  # anchor: 4 line(s) of SimpleGun.cs, CG_delayedDespawn_d__25.Fire
    (_anchor('A1:478:12:0:284:dcab7aa39f49c49c:ad1e154582d4e31d0856e1ac:9b664e4c046fb4d569b556d1'), f'''			IL_0391:
			throw new NullReferenceException(); {TAG}: stack-protector check (canary intact) then bl 0x48A13D8
''', 'IL_0391'),  # anchor: 12 line(s) of SimpleGun.cs, CG_delayedDespawn_d__25.Fire
    ('''			__Rewind.Note("3 part(s) of this method were not recovered: load: address without a typed base; runtime helper StackCheckFail not translated");
''', '', 'note'),
], 'SimpleGun.Fire')
