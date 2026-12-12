"""Oculus.Haptics on PC: the callback backend (keep its delegate alive; deliver its pulses). RUNTIME, PORT. After 190.
Matters only when Meta's haptics_sdk.dll is installed with the PC player (option (a) of the haptics REPORT); without the
native library nothing here runs.

Haptics.EnsureInitialized (0x8A671BC) first tries Ffi.initialize_with_ovr_plugin("Unity", Application.unityVersion,
"83"); when that fails (no OVRPlugin session - Steam Link, or Link without Meta's XR Core SDK) it passes
`new Ffi.HapticsSdkPlayCallback(PlayCallback)` to Ffi.initialize_with_callback_backend and then stores
SynchronizationContext.Current in `syncContext` (0x8A6737C..0x8A673A0). The native runtime then renders each clip on its
own thread with its "simple" (amplitude-only) driver and calls PlayCallback(context, controller, duration, amplitude)
for every pulse (export haptics_sdk_initialize_with_callback_backend; strings "haptic_runtime::backend_callback",
"Sending amplitude value to backend during update at"). Two PC facts:
1. Under IL2CPP the [MonoPInvokeCallback] static method has a fixed native thunk; under Mono (the PC player) the
   thunk belongs to the delegate object, which nothing keeps - the GC collects it and the next native call jumps into
   freed memory (as the FMOD callbacks did, REPAIRS #068). Kept in a static field.
2. PlayCallback's body in the Quest build is empty (0x8A67110 is a bare `ret`: Android never uses this backend). The
   Windows body is in Meta's SDK source, not in the game. PORT body, to be checked against Meta's Haptics.cs when the
   package is obtained: the call comes from a native thread, so it is posted to the main thread through the captured
   `syncContext` (why the SDK captures it), and there sent as one OpenXR haptic impulse of `amplitude` for `duration`
   seconds on the left, right or both controllers (Ffi.Controller Left 0, Right 1, Both 2).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #191)'
H = 'Oculus.Haptics/Oculus/Haptics/Haptics.cs'
if not os.path.exists(path(H)):
    print('191: no Oculus.Haptics in the tree - nothing to do'); sys.exit(0)
h = read(H)
if _resolve(h, TAG) in h:
    print('191: already applied'); sys.exit(0)


def once(old, new, what):
    global h
    if h.count(_resolve(h, old)) != 1:
        raise SystemExit(f'191: {what}: expected once, found {h.count(_resolve(h, old))}')
    h = h.replace(_resolve(h, old), new)


once(_anchor('A1:64:2:0:144:80c9596cbacd1c79:bfcbd7e040597bb915695002:bfcbd7e040597bb915695002'), f'''				Ffi.HapticsSdkPlayCallback playCallback = PlayCallback;
				playCallbackKeepAlive = playCallback; {TAG}: PORT - Mono: the native runtime keeps calling it
				Ffi.Result result = Ffi.initialize_with_callback_backend((nint)0, playCallback);''', 'EnsureInitialized callback')  # anchor: 2 line(s) of Haptics.cs, Haptics.EnsureInitialized

h = replace_method(h, _re.escape(_resolve(h, _anchor('A1:46:1:2:108:cb7c3c6149451d59:cb7c3c6149451d59ec42196a:79e1daf64202064c00448ac0'))), f'''		{TAG}: PORT - the delegate handed to the native runtime (Mono collects an unreferenced one)
		private static Ffi.HapticsSdkPlayCallback playCallbackKeepAlive;

		[MonoPInvokeCallback(typeof(Ffi.HapticsSdkPlayCallback))]
		private static void PlayCallback(IntPtr context, Ffi.Controller controller, float duration, float amplitude)
		{{
			{TAG}: PORT - empty in the Quest build (0x8A67110: ret); on PC the callback backend's pulses, on the main thread
			SynchronizationContext context2 = syncContext;
			if (context2 == null)
			{{
				return;
			}}
			context2.Post(delegate
			{{
				SendCallbackPulse(controller, duration, amplitude);
			}}, null);
		}}

		{TAG}: PORT - one OpenXR haptic impulse per pulse
		private static void SendCallbackPulse(Ffi.Controller controller, float duration, float amplitude)
		{{
			if (controller != Ffi.Controller.Right)
			{{
				UnityEngine.XR.InputDevice left = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(UnityEngine.XR.XRNode.LeftHand);
				if (left.isValid)
				{{
					left.SendHapticImpulse(0u, amplitude, duration);
				}}
			}}
			if (controller != Ffi.Controller.Left)
			{{
				UnityEngine.XR.InputDevice right = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(UnityEngine.XR.XRNode.RightHand);
				if (right.isValid)
				{{
					right.SendHapticImpulse(0u, amplitude, duration);
				}}
			}}
		}}''')  # anchor: 1 line(s) of Haptics.cs, Haptics.PlayCallback
write(H, h)
print('191: Oculus.Haptics - callback delegate kept alive, PC PlayCallback (OpenXR impulse on the main thread)')
