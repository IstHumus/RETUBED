"""RaycastCharacterController.TeleportFall: the null / bounds failure paths throw NRE / IndexOutOfRange (see
port/REPAIRS.md #288). RUNTIME (exception paths only).

0x4CEA820 (stack-protected: `mrs x21, tpidr_el0` at 0x4CEA84C). As in #245, the canary is re-checked before IL2CPP's
noreturn throw helpers (0x48A13D8 NullReferenceException at 0x4CEAE18 / 0x4CEAF6C, 0x48A13E0 IndexOutOfRange at
0x4CEAE30, __stack_chk_fail 0x9D9AF80 at 0x4CEAE44). Rewind lifted the canary loads as
`__Rewind.Opaque<long>("__load8((__undefined() + 40L))")`, so the failure paths (a missing motor / capsule /
transform, an empty sorted death-plane array) threw NotSupportedException instead. The normal paths - the grounding
ray scan and teleport down, the death plane, Player.Kill when there is none - were not affected and are unchanged.
Repaired: IL_04e2 / the final fall-through -> NullReferenceException, IL_0509 / the empty death-plane array ->
IndexOutOfRangeException.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/RaycastCharacterController.cs'
if not os.path.exists(path(P)):
    print('288: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #288)'
if TAG in s:
    print('288: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(old) != 1: raise SystemExit(f'288: {what} x{s.count(old)}')
    s = s.replace(old, new)


sub('''			long num10 = 6004495994766836050L;
			goto IL_04ef;
			IL_04ef:
			if (num10 == 6004495994766836050L)
			{
				throw new NullReferenceException();
			}
			goto IL_054d;
			IL_0509:
			long num11 = __Rewind.Opaque<long>("__load8((__undefined() + 40L))");
			goto IL_0516;
			IL_04e2:
			num10 = __Rewind.Opaque<long>("__load8((__undefined() + 40L))");
			goto IL_04ef;
			IL_0516:
			if (num11 == 6004495994766836050L)
			{
				throw new IndexOutOfRangeException();
			}
			goto IL_054d;
''', f'''			throw new NullReferenceException(); {TAG}: canary intact -> bl 0x48A13D8
			IL_0509:
			throw new IndexOutOfRangeException(); {TAG}: canary intact -> bl 0x48A13E0
			IL_04e2:
			throw new NullReferenceException(); {TAG}: canary intact -> bl 0x48A13D8
''', 'failure blocks')
sub('''							if (array4.Length == 0)
							{
								num11 = __Rewind.Opaque<long>("__load8((__undefined() + 40L))");
								goto IL_0516;
							}
''', f'''							if (array4.Length == 0)
							{{
								throw new IndexOutOfRangeException(); {TAG}: array4[0]
							}}
''', 'empty death planes')
sub('''			num10 = __Rewind.Opaque<long>("__load8((__undefined() + 40L))");
			goto IL_04ef;
			IL_054d:
			__Rewind.Effect("__StackCheckFail()");
			__Rewind.Effect("__noreturn()");
		}
''', f'''			throw new NullReferenceException(); {TAG}: canary intact -> bl 0x48A13D8
		}}
''', 'tail')
sub('''			__Rewind.Note("5 part(s) of this method were not recovered: load: address without a typed base; runtime helper StackCheckFail not translated");
			Vector3 position = default;
			Ray ray = default;
			KinematicCharacterMotor motor = _motor;
''', '''			Vector3 position = default;
			Ray ray = default;
			KinematicCharacterMotor motor = _motor;
''', 'note')
write(P, s)
print('288: RaycastCharacterController.TeleportFall throw paths')
