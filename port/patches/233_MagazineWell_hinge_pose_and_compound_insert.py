"""MagazineWell: the wrist-matched hinge grab point and the compound-magazine insert (see port/REPAIRS.md #233). RUNTIME.

1. Update (0x4E6A2F8), hinge insertion while the magazine is held by a grab point whose poseMatching is Wrist
   (0x4E6B354..0x4E6B3B0): HandPose hp = grabPoint.ReadBlendedPose(hand.xrHand); x8 = hp.bonePositions (+0x18,
   length checked > 1), bonePositions[1] read at +0x2C/+0x30/+0x34; x0 = hp.boneRotations (+0x20), w1 = 1,
   `bl 0x410C2C0`. 0x410C2C0 (v200584; Rewind's source names it by the v200551 address 0x40FD0C0, see
   000_build_map.v200584.tsv) is the Quaternion[] element getter: bounds check against [x0+0x18], then
   `add x8, x0, x1, lsl #4; ldp s0, s1, [x8, #0x20]; ldp s2, s3, [x8, #0x28]`. Its result is multiplied by
   (0, 0, 0.08f) (0x19AE710 = 0x3DA3D70A) and added to bonePositions[1]. Rewind left the call as an effect and the
   quaternion as four `__undefined()` loads, which threw every frame while such a magazine was held in its well.
   Repaired: `Quaternion quaternion2 = handPose.boneRotations[1];`.

2. TryInsertMagazine (0x4E6EF60), a compound magazine (0x4E6F7A0..0x4E6F830): `foreach (Magazine m in
   _currentMagazine.Parent.Magazines) RemoveMagazineFromTriggerHovering(m);` - the enumerator at sp+0x38, MoveNext
   0x85B6BA8, Current [sp+0x48], and the finally helper 0x410AA28 (v200551 0x40FB1F4) on both the normal exit
   (0x4E6F82C) and the landing pad (0x4E6F898): it calls List<T>.Enumerator.Dispose (0x85B6BA4, a bare `ret`) and
   rethrows a pending exception ([x0] != 0 -> 0x48A13D0). Rewind kept a `catch (Exception) {}` that swallowed
   exceptions from the loop, and an effect for the finally that threw after every compound insert, so a coupled
   magazine never finished inserting (no collision sensor, no moment of inertia, no OnMagazineInsert). Repaired: the
   foreach.

The rest of TryInsertMagazine was checked against the machine code (the rotation limits, the insertion margin and
hinge-extraction gates, integrator reset, extract threshold min, initial insert pose, delegate combine, the linear
drop-free velocity with its Inf/NaN clear, Affix(…, true), SetTriggers, AddCollisionSensor, UpdateMagazineTransform when
forceInsertPos > 0, hinge moments of inertia, OnMagazineInsert). In Update only the hinge branch around the gap was
compared.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/MagazineWell.cs'
if not os.path.exists(path(P)):
    print('233: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #233)'
if TAG in s:
    print('233: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(old) != 1: raise SystemExit(f'233: {what} x{s.count(old)}')
    s = s.replace(old, new)


sub('''			__Rewind.Note("1 part(s) of this method were not recovered: call to unidentified native function 0x40FD0C0");
			GrabPoint grabPoint = null;
''', '''			GrabPoint grabPoint = null;
''', 'Update note')
sub('''								__Rewind.Effect("__native_0x40FD0C0(t327.boneRotations, 0d, 1L, 0d, 0L, 0d, 0L, 0d)");
								Quaternion quaternion2 = new Quaternion(BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__undefined()")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__undefined()")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__undefined()")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__undefined()")));
''', f'''								Quaternion quaternion2 = handPose.boneRotations[1]; {TAG}: 0x410C2C0 = the Quaternion[] element getter, index 1
''', 'bone rotation')

old_loop_start = '''				List<Magazine>.Enumerator enumerator = _currentMagazine.Parent.Magazines.GetEnumerator();
				while (true)
				{
					try
					{
						if (!enumerator.MoveNext())
						{
							break;
						}
						RemoveMagazineFromTriggerHovering(enumerator.Current);
						continue;
					}
					catch (Exception)
					{
					}
					break;
				}
				__Rewind.Effect("__native_0x40FB1F4('''
i = s.find(old_loop_start)
if i < 0 or s.count(old_loop_start) != 1: raise SystemExit(f'233: compound foreach x{s.count(old_loop_start)}')
j = s.index('\n', i + len(old_loop_start)) + 1
s = s[:i] + f'''				foreach (Magazine magazine2 in _currentMagazine.Parent.Magazines) {TAG}: foreach; the finally (0x410AA28) is Enumerator.Dispose + rethrow
				{{
					RemoveMagazineFromTriggerHovering(magazine2);
				}}
''' + s[j:]
sub('''			__Rewind.Note("4 part(s) of this method were not recovered: a reference stored over the fields of a struct; call to unidentified native function 0x40FB1F4; Frame value used as data (%13319 Add); stack memory seen as two different objects (long and long)");
''', '', 'TryInsertMagazine note')
write(P, s)
print('233: MagazineWell hinge wrist pose rotation, compound insert foreach')
