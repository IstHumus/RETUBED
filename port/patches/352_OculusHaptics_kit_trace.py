"""Oculus.Haptics: kit trace hooks for the PC callback backend (no behavior change). PORT (kit). After 191 and 194.

The PC haptics chain is: clip player -> Meta's native runtime (haptics_sdk.dll, callback backend) -> PlayCallback on the
runtime's engine thread -> SynchronizationContext.Post -> SendCallbackPulse on the main thread ->
InputDevice.SendHapticImpulse. Nothing in it logs, so a headset session cannot tell which link drops a pulse. Two
hooks, null unless a kit test sets them (_analysis/work/vrinput/kit/VrInputProbe.cs):
  * Haptics.PortTrace(string): one line per PlayCallback (controller, duration, amplitude, whether a context was
    captured; called on the native thread - the sink must be thread-safe) and one per SendCallbackPulse with the bool
    SendHapticImpulse returned (main thread). SendCallbackPulse keeps #194's switch; the result was discarded before.
  * Haptics.PortEnableNativeLog(Action<string>): routes the native runtime's own log (haptics_sdk_initialize_logging,
    Ffi.initialize_logging; the delegate is kept alive for Mono) to the sink, e.g. its "Initialization of Callback
    backend complete." and the simple driver's per-update "Sending amplitude value to backend during update at ..."
    lines (haptics_sdk.dll 0x37912, log level 5 = trace) if the runtime's logger passes them.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #352)'
P = 'Oculus.Haptics/Oculus/Haptics/Haptics.cs'
if not os.path.exists(path(P)):
    print('352: no Oculus.Haptics in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('352: already applied'); sys.exit(0)
if _resolve(s, _anchor('A1:64:1:112:22:99cf1bdb4298f398:99cf1bdb4298f398cf926123:bf2ade11548db0e84d328316')) not in s:  # anchor: 1 line(s)
    raise SystemExit('352: needs #194 (SendCallbackPulse as Meta\'s Windows source)')


def once(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'352: {what}: expected once, found {s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


once(_anchor('A1:52:5:0:96:05676449ca281ab1:23167a8882464d8ca548e23e:23167a8882464d8ca548e23e'), f'''			SynchronizationContext context2 = syncContext;
			PortTrace?.Invoke($"callback {{controller}} duration {{duration:F4}} amplitude {{amplitude:F3}} context {{(context2 != null)}}"); {TAG}: kit trace (native thread)
			if (context2 == null)
			{{
				return;
			}}''', 'PlayCallback trace')  # anchor: 5 line(s)

s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:64:1:2:97:99cf1bdb4298f398:99cf1bdb4298f398cf926123:27e82b1aa177b15417dc44cd'))),  # anchor: 1 line(s)
                   f'''		private static void SendCallbackPulse(Ffi.Controller controller, float duration, float amplitude) // REPAIRED (port/REPAIRS.md #194): as Meta's Windows source
		{{
			bool sent = false; {TAG}: the result, for the kit trace
			switch (controller)
			{{
			case Ffi.Controller.Left:
				sent = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(UnityEngine.XR.XRNode.LeftHand).SendHapticImpulse(0u, amplitude, duration);
				break;
			case Ffi.Controller.Right:
				sent = UnityEngine.XR.InputDevices.GetDeviceAtXRNode(UnityEngine.XR.XRNode.RightHand).SendHapticImpulse(0u, amplitude, duration);
				break;
			}}
			PortTrace?.Invoke($"impulse {{controller}} duration {{duration:F4}} amplitude {{amplitude:F3}} sent {{sent}} frame {{Time.frameCount}}"); {TAG}: kit trace
		}}

		{TAG}: PORT (kit) - trace sink, null unless a kit test sets it (called on the runtime's thread and on the main thread)
		public static Action<string> PortTrace;

		{TAG}: PORT (kit) - the native runtime's log to a sink (kept alive: Mono collects an unreferenced delegate)
		private static Ffi.LogCallback portLogKeepAlive;

		public static bool PortEnableNativeLog(Action<string> sink)
		{{
			if (sink == null || portLogKeepAlive != null)
			{{
				return false;
			}}
			portLogKeepAlive = delegate(Ffi.LogLevel level, string message)
			{{
				sink(level.ToString() + " " + message);
			}};
			return Ffi.initialize_logging(portLogKeepAlive) >= Ffi.Result.Success;
		}}''')
write(P, s)
print('352: Oculus.Haptics - kit trace hooks (PlayCallback / SendCallbackPulse / native log)')
