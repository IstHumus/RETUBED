"""SosigHands.Hand: the aim direction and the de-occlusion scan of a sosig hand that holds something (see
port/REPAIRS.md #177). RUNTIME. After 175 (reached once sosigs spawned by SpawnSosigAsync hold weapons).

Hand.FixedUpdate (0x4DCD2C0) returns at once when the hand holds nothing, so none of this ran while #175 was open.
Three defects on the holding path:

1. De-occlusion state (0x4DCD41C..0x4DCD494): posture 1 (HipFire) passes x1 = this + 0x74 (hipFireDeocclusionScan),
   posture 2 (Aimed) x1 = this + 0xA4 (aimingDeocclusionScan), with the static Pose[] at offset 0 / 8 of the class
   statics, to EvaluateDeocclusion(ref state, poses, ref pos, ref rot). Rewind copied the field into a local and
   passed the copy, so the scan's counters / best index / smoothed offset were thrown away every step (silent:
   struct copied). Repaired: `ref hipFireDeocclusionScan` / `ref aimingDeocclusionScan`.

2. Aim vector (0x4DCD820..0x4DCD964), postures 1 and 2 when not concussed: if Holding.Gun, Math.GetTrajectoryWithSpeed
   (muzzle position, hands.GetAimTarget(), gun.MuzzleVelocity, Physics.gravity, out trajectory @sp+0xC0, false) and
   x20 = &trajectory; else x20 = &(GetAimTarget() - Holding.transform.position) @sp+0xB0 (three fsub). Then
   `bl 0x4D41994` - Vector3.get_normalized inlined, on [x20]. Rewind left x20 as `__Rewind.Opaque<long>("__frame()")`
   (threw every physics step while aiming) and dropped the z of the second vector. Repaired: aimVector = trajectory
   or the full difference, then aimVector.normalized.

3. EvaluateDeocclusion (0x4DD0D3C), the scan step: offset position = index >= 0 ? poses[index].position (x negated
   for the left hand) : Vector3.zero - the no-index path reads x then [x8+4] (y, z) from the statics of the Vector3
   class (slot 0xA5C3628, offset 0 = Vector3.zero). Rewind left it as a Pose reference to `__statics()`; with 1.
   repaired this path is reached at the start of every scan cycle (counter reset to -1). Repaired: the Pose the
   reference points to holds Vector3.zero (only its position.y / .z are read).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/SosigHands.cs'
if not os.path.exists(path(P)):
    print('177: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #177)'
if _resolve(s, TAG) in s:
    print('177: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'177: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:633:13:0:376:0aad5ed3e216a730:691323e4c64e3760d5857db2:5f2f0c86119be59b627abe53'), f'''				case Posture.HipFire:
					EvaluateDeocclusion(ref hipFireDeocclusionScan, hipFireDeocclusionOffsets, ref pos, ref rot); {TAG}: ref this+0x74, not a copy
					break;
				case Posture.Aimed:
					EvaluateDeocclusion(ref aimingDeocclusionScan, aimingDeocclusionOffsets, ref pos, ref rot); {TAG}: ref this+0xA4, not a copy
					break;
''', 'de-occlusion calls')  # anchor: 13 line(s) of SosigHands.cs, receiver

sub(_anchor('A1:725:22:0:1012:321730f5591263c1:f2ad612cb3c85de36a950433:29f3c9aa61a91fdd28d757ad'), f'''							Vector3 aimVector; {TAG}: the vector at [x20] that the inlined get_normalized (0x4D41994) reads
							if ((bool)Holding.Gun)
							{{
								Vector3 position = Holding.Gun.Muzzle.position;
								Vector3 aimTarget = hands.GetAimTarget();
								float muzzleVelocity = Holding.Gun.MuzzleVelocity;
								Vector3 gravity = Physics.gravity;
								Math.GetTrajectoryWithSpeed(position, aimTarget, muzzleVelocity, gravity, out trajectory);
								aimVector = trajectory; {TAG}: x20 = &trajectory (sp+0xC0)
							}}
							else
							{{
								Vector3 aimTarget2 = hands.GetAimTarget();
								Vector3 position2 = Holding.transform.position;
								aimVector = new Vector3(aimTarget2.x - position2.x, aimTarget2.y - position2.y, aimTarget2.z - position2.z); {TAG}: x20 = sp+0xB0, three fsub
							}}
							Vector3 normalized = aimVector.normalized; {TAG}
''', 'aim vector')  # anchor: 22 line(s) of SosigHands.cs, receiver

sub(_anchor('A1:1011:2:0:67:5e98d054b3e9fd47:0f8907b245cef706921d8a0d:0b423471b4a722ed03da3599'), f'''					reference__unset.position = Vector3.zero; {TAG}: no index -> Vector3.zero (statics of slot 0xA5C3628), y and z read below
					reference = ref reference__unset; {TAG}
''', 'de-occlusion zero offset')  # anchor: 2 line(s) of SosigHands.cs, receiver.EvaluateDeocclusion
write(P, s)
print('177: SosigHands.Hand de-occlusion state, aim vector, zero offset')
