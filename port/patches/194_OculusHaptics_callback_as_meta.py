"""Oculus.Haptics.PlayCallback on Windows: the body Meta ships (see port/REPAIRS.md #194). RUNTIME, PORT. After 191.

#191 wrote the callback backend's Windows body from the machine-code evidence alone (the Quest build's body is an
empty `ret`). The body is in Meta's own source for this SDK release: com.meta.xr.sdk.haptics 83.0.x (Meta's public
package registry; its Android libhaptics_sdk.so has the same executable segment, byte for byte, as the one in the
game's APK), Runtime/Haptics.cs, under `#if (UNITY_STANDALONE_WIN && USING_XR_SDK_OPENXR)`:
    syncContext.Post(_ => { switch (controller) {
        case Left:  InputDevices.GetDeviceAtXRNode(XRNode.LeftHand).SendHapticImpulse(0, amplitude, duration); break;
        case Right: InputDevices.GetDeviceAtXRNode(XRNode.RightHand).SendHapticImpulse(0, amplitude, duration); break; } }, null);
So: Left and Right only (#191 also pulsed both hands for Controller.Both, which Meta's code ignores) and no validity
test (SendHapticImpulse on an invalid device returns false). The null guard on syncContext stays: it is a port safety
for a callback that arrives before EnsureInitialized stored the context.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #194)'
P = os.path.join('Oculus.Haptics', 'Oculus', 'Haptics', 'Haptics.cs')
if not os.path.exists(os.path.join(SRC, P)):
    print('194: no Oculus.Haptics in the tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('194: already applied'); sys.exit(0)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:64:1:2:97:c04fd39f70efceaf:c04fd39f70efceaf377b6f28:27e82b1aa177b15417dc44cd'))),  # anchor: 1 line(s)
                   f'''		private static void SendCallbackPulse(Ffi.Controller controller, float duration, float amplitude) {TAG}: as Meta's Windows source
		{{
			switch (controller)
			{{
			case Ffi.Controller.Left:
				UnityEngine.XR.InputDevices.GetDeviceAtXRNode(UnityEngine.XR.XRNode.LeftHand).SendHapticImpulse(0u, amplitude, duration);
				break;
			case Ffi.Controller.Right:
				UnityEngine.XR.InputDevices.GetDeviceAtXRNode(UnityEngine.XR.XRNode.RightHand).SendHapticImpulse(0u, amplitude, duration);
				break;
			}}
		}}''')
write(P, s)
print('194: Oculus.Haptics.PlayCallback pulses as in Meta\'s Windows source (Left / Right only)')
