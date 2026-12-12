"""PCVRPlatform.GetControllerTracking: the pose the Quest build gives the game (Meta's OVR controller pose) instead of
the OpenXR aim pose. RUNTIME, PORT. After 074 (it edits 074's port-added PCVRPlatform.cs).

What the Quest build does (all from the game's own binaries, v200584):
  * MetaPlatform.GetControllerTracking (libil2cpp.so 0x4C24260) = OVRInput.GetLocalControllerPosition / Rotation
    (0x8B19BCC / 0x8B1A68C) of OVRInput.GetActiveControllerForHand(hand); no offset of its own. No other game code reads
    a controller pose, velocity or angular velocity (callers of every OVRInput.GetLocalController* are MetaPlatform and
    OVR samples / Immersive Debugger only).
  * Every scene's CoreSystems/Player carries an OVRManager (content scan, _analysis/work/vrinput/tools/
    scan_ovr_components.py), whose Update calls SetCurrentXRDevice: loadedXRDevice = Oculus once OVRPlugin is up. So
    OVRInput takes its Oculus branch: LTouch / RTouch -> OVRPlugin.GetNodePose(Node.ControllerLeft 12 / ControllerRight
    13, Render).ToOVRPose() (position z negated, rotation x, y negated: OpenXR -> Unity axes).
  * libOVRPlugin.so (APK, "ovrplugin-android-openxr:83.0.0.333.349"): ovrp_GetNodePoseState (0x2506C0) -> 0x2B9650,
    node 12 -> the per-frame hand state +0xCB0, node 13 -> +0xD10. Those are copied (0x284274.., 0x28443C..) from the
    states filled at 0x284150 / 0x28431C by 0x288D50 from xrLocateSpace(m_xrHandSpace[hand], m_xrAppSpace) - the action
    space of m_xrGetHandGripPoseAction (+0x1A10, suggested binding /user/hand/{left,right}/input/grip/pose at 0x25BE6C;
    created at 0x278E34 with an identity poseInActionSpace). 0x288D50 composes the located grip pose with a constant
    pose built at 0x2840BC: orientation (-0.5, -0, -0, 0.8660254) [rodata 0x12F900] and position
    (0, -0.019641016 [rodata 0x12E3E4], -0.045980763 [movk 0xBD3C5653]): result.rot = grip.rot * c.rot,
    result.pos = grip.pos + grip.rot * c.pos (the quaternion product and vector rotation decoded instruction by
    instruction). Same constant for both hands and for the detached-controller spaces.
  => In Unity axes the Quest's controller pose is grip * (rotation (0.5, 0, 0, 0.8660254) = Euler(60, 0, 0),
     position (0, -0.019641016, 0.045980763)). The three literals reproduce the binary's float bits exactly.
On PC the Unity OpenXR plugin's legacy device usages give the grip pose as devicePosition / deviceRotation (Oculus Touch
profile, action "devicePose" bound to /input/grip/pose) and the aim pose as PointerPosition / PointerRotation.

#074 used the aim pose. Measured under Virtual Desktop (port/unity_test_kit_out_v200584/boot_vr5.log, HandProbe): aim =
grip * (Euler(60, 0, 0), (0, -0.0673, 0.0735)), i.e. the same rotation as the OVR pose and an origin 5.50 cm further
along the controller's forward axis (0, 0.0000, 0.0550 in the OVR pose's frame). So the PC hands sat 5.5 cm forward of
where the Quest build puts them, rotation right - the "hands off from the controllers" of the first headset session.

The switch `-pcvr-controller-pose` keeps the alternatives for A/B tests: ovr (default, the Quest pose), aim (#074),
grip45 (DeckardPlatform's grip x Euler(45, 0, 0)), grip (raw OpenXR grip).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #350)'
P = 'Footlong/Footlong/Platforms/PCVRPlatform.cs'
if not os.path.exists(path(P)):
    print('350: no PCVRPlatform in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('350: already applied'); sys.exit(0)


def once(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'350: {what}: expected once, found {s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


once(_anchor('A1:164:9:0:710:431ad3f204f2cbae:279251ba034b1b224ec6e924:2e0ee0e8bbd682be3bb0264e'), f'''		{TAG}: -pcvr-controller-pose ovr (default: the Quest build's pose) | aim (#074) | grip45 (DeckardPlatform) | grip
		private static readonly string ControllerPoseMode = Arg("-pcvr-controller-pose") ?? "ovr";

		{TAG}: the Quest build's controller pose is Meta's OVR pose: MetaPlatform.GetControllerTracking (0x4C24260) ->
		// OVRInput.GetLocalController* -> OVRPlugin node ControllerLeft / ControllerRight, which libOVRPlugin.so (83.0.0)
		// computes as the OpenXR grip pose composed with a constant pose (0x2840BC, applied by 0x288D50): rotation
		// (-0.5, 0, 0, 0.8660254), position (0, -0.019641016, -0.045980763) in OpenXR axes = in Unity axes rotation
		// Euler(60, 0, 0), position (0, -0.019641016, 0.045980763) in the grip's frame. Same for both hands.
		private static readonly Quaternion OvrPoseFromGripRotation = new Quaternion(0.5f, 0f, 0f, 0.8660254f);

		private static readonly Vector3 OvrPoseFromGripPosition = new Vector3(0f, -0.019641016f, 0.045980763f);

''', 'pose mode fields')  # anchor: 9 line(s) of PCVRPlatform.cs, FallbackHandState.MakePose

s = replace_method(s, r'public override Pose GetControllerTracking\(Input\.XRHand hand\)', f'''		public override Pose GetControllerTracking(Input.XRHand hand)
		{{
			Pose? overridden = ControllerPoseOverride?.Invoke(hand);
			if (overridden.HasValue)
			{{
				return overridden.Value;
			}}
			InputDevice device = InputDevices.GetDeviceAtXRNode((hand != Input.XRHand.Left) ? XRNode.RightHand : XRNode.LeftHand);
			if (ControllerPoseMode == "aim" && device.TryGetFeatureValue(PointerPosition, out Vector3 aimPosition) && device.TryGetFeatureValue(PointerRotation, out Quaternion aimRotation))
			{{
				return new Pose(aimPosition, aimRotation); {TAG}: #074's mapping, on request
			}}
			device.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 position);
			if (!device.TryGetFeatureValue(CommonUsages.deviceRotation, out Quaternion rotation))
			{{
				rotation = Quaternion.identity;
			}}
			switch (ControllerPoseMode)
			{{
			case "grip45":
				return new Pose(position, rotation * Quaternion.Euler(45f, 0f, 0f));
			case "grip":
				return new Pose(position, rotation);
			default:
				{TAG}: the OVR controller pose, as on Quest: grip * (OvrPoseFromGripPosition, OvrPoseFromGripRotation)
				return new Pose(position + rotation * OvrPoseFromGripPosition, rotation * OvrPoseFromGripRotation);
			}}
		}}''')
write(P, s)
print('350: PCVRPlatform - controller pose = OpenXR grip x OVRPlugin\'s legacy offset (the Quest build\'s OVR pose)')
