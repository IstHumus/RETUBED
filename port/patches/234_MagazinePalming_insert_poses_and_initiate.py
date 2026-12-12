"""MagazinePalming: the insertion poses of a palmed magazine pair and the start of a mag palm (see
port/REPAIRS.md #234). RUNTIME.

1. Update (0x4E61228), the interaction UsesInsertionPoses (+0x4B) and an insert position is non-zero
   (0x4E61E1C..0x4E625B4). The start pose: x8 = x9 = the LocalPoint field of the MagPalmInteraction (x27) selected by
   (other magazine inserted ? (Left ? +0x90 : +0x98) : (Left ? +0x70 : +0x78)) - the insert start secondary / primary
   positions, i.e. InsertSecondaryStartPosition(hand) / InsertPrimaryStartPosition(hand) inlined; position from
   [x8+0x10..0x18], rotation from [x9+0x1C..0x28] (LocalPoint.localPosition +0x10, localRotation +0x1C), then
   Pose(position, rotation). The end pose the same with +0xA0/+0xA8 and +0x80/+0x88. Rewind kept the call for the
   position and left the rotation as loads from an unknown base, which threw every frame while a palmed pair was being
   inserted. Repaired: the rotation of the same LocalPoint. The lerps and the two Quaternion.Slerp calls after it
   (0x4E72854 -> QuaternionScripting::Slerp, raw _appliedInsertStartPos / _appliedInsertEndPos) were checked.

2. InitiateMagPalm (0x4E6439C; x21 = this, w24 = interactionIndex, w20 = transitionGrabPointIndex, x19 = secondary,
   w23 = secondaryInteractionIndex, w22 = reverseGrab). After the state writes and SaveRelativePose x2 (checked), the
   grab point is `[x8 + 0x30]` (MagPalmInteraction._magazinePalmGrabPoint) of secondary._magPalmingInteractions
   [secondaryInteractionIndex] when reverseGrab, else this._magPalmingInteractions[interactionIndex]
   (`add x8, x8, wN, sxtw #3; ldr x8, [x8, #0x20]` - Rewind read the 0x20 array header as an index - 4). Every hand
   holding the transition grab point, from the last down to index 0 (the list re-read each step, the count once), is
   ForceGrab(root, grabPoint, Generic) (w3 = 0), then _magazine.CompoundAffix(secondary._magazine, true). Rewind left
   the grab point as a reference from an unknown load, which threw when a mag palm started, so magazines could not be
   palmed. Repaired: that grab point.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/MagazinePalming.cs'
if not os.path.exists(path(P)):
    print('234: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #234)'
if TAG in s:
    print('234: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(old) != 1: raise SystemExit(f'234: {what} x{s.count(old)}')
    s = s.replace(old, new)


sub('''					long num19 = __Rewind.Opaque<long>("__load8(__address(__reference_arithmetic((t90 + (t111 ? conv.u8(m12) : conv.u8(m13))))))");
					Quaternion rotation4 = new Quaternion(BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t113 + 28L))")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t113 + 32L))")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t113 + 36L))")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t113 + 40L))")));
''', f'''					Quaternion rotation4 = localPoint3.localRotation; {TAG}: [x9+0x1C], x9 = the same LocalPoint field (+0x70/+0x78/+0x90/+0x98 by hand)
''', 'start rotation')
sub('''					long num22 = __Rewind.Opaque<long>("__load8(__address(__reference_arithmetic((t90 + (t116 ? conv.u8(m15) : conv.u8(m16))))))");
					Quaternion rotation5 = new Quaternion(BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t118 + 28L))")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t118 + 32L))")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t118 + 36L))")), BitConverter.Int32BitsToSingle(__Rewind.Opaque<int>("__load4((t118 + 40L))")));
''', f'''					Quaternion rotation5 = localPoint4.localRotation; {TAG}: [x9+0x1C], x9 = the same LocalPoint field (+0x80/+0x88/+0xA0/+0xA8 by hand)
''', 'end rotation')
sub('''			__Rewind.Note("18 part(s) of this method were not recovered: load: indexed access into Footlong.MagazinePalming.MagPalmInteraction; address computation: indexed access into Footlong.MagazinePalming.MagPalmInteraction; a reference used as a number; load: address without a typed base");
''', '', 'Update note')

sub('''			Interactable interactable;
			if (reverseGrab)
			{
				Interactable root = secondaryMagazine._magazine.VirtualRigidbody.interactable.Root;
				ref MagPalmInteraction reference = ref secondaryMagazine._magPalmingInteractions[secondaryInteractionIndex + -4];
				interactable = root;
			}
			else
			{
				Interactable root2 = _magazine.VirtualRigidbody.interactable.Root;
				ref MagPalmInteraction reference = ref _magPalmingInteractions[interactionIndex + -4];
				interactable = root2;
			}
			long num = __Rewind.Opaque<long>("__load8((m0 + 32L))");
			int count = _magPalmingTransitionGrabs[transitionGrabPointIndex].TransitionGrabPoint.holdingHands.Count;
			if (count + -1 >= 0)
			{
				long bits = __Rewind.Opaque<long>("__load8((t6 + 48L))");
				int num2 = count;
''', f'''			Interactable interactable;
			GrabPoint magazinePalmGrabPoint; {TAG}: [element + 0x30] of the interaction (element at +0x20 + 8 * index)
			if (reverseGrab)
			{{
				interactable = secondaryMagazine._magazine.VirtualRigidbody.interactable.Root;
				magazinePalmGrabPoint = secondaryMagazine._magPalmingInteractions[secondaryInteractionIndex].MagazinePalmGrabPoint; {TAG}
			}}
			else
			{{
				interactable = _magazine.VirtualRigidbody.interactable.Root;
				magazinePalmGrabPoint = _magPalmingInteractions[interactionIndex].MagazinePalmGrabPoint; {TAG}
			}}
			int count = _magPalmingTransitionGrabs[transitionGrabPointIndex].TransitionGrabPoint.holdingHands.Count;
			if (count + -1 >= 0)
			{{
				int num2 = count;
''', 'InitiateMagPalm grab point')
sub('''					_magPalmingTransitionGrabs[transitionGrabPointIndex].TransitionGrabPoint.holdingHands[num3].ForceGrab(interactable, __Rewind.Reference<GrabPoint>(bits));
''', f'''					_magPalmingTransitionGrabs[transitionGrabPointIndex].TransitionGrabPoint.holdingHands[num3].ForceGrab(interactable, magazinePalmGrabPoint); {TAG}
''', 'ForceGrab')
sub('''			__Rewind.Note("3 part(s) of this method were not recovered: load: indexed access through a ref; address computation: indexed access through a ref; load: address without a typed base");
			if (0 <= ActiveMagPalmIndex || secondaryMagazine.ActiveMagPalmIndex >= 0)
''', '''			if (0 <= ActiveMagPalmIndex || secondaryMagazine.ActiveMagPalmIndex >= 0)
''', 'InitiateMagPalm note')
write(P, s)
print('234: MagazinePalming insertion pose rotations, InitiateMagPalm grab point')
