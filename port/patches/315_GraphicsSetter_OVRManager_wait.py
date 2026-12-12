"""GraphicsSetter.delayedSetting: skip the OVRManager wait on PC. RUNTIME (logging only), PORT. After 018.

GraphicsSetter (Assembly-CSharp, used by shipped scenes) applies the render scale / anti-aliasing settings and then
polls `OVRManager.instance` up to ten times, only to log "[GraphicsSetter] OVRManager not initialized yet, waiting..."
or "... gave up!"; nothing after the wait depends on it. On PC Oculus.VR is Rewind's stub: the access threw
TypeInitializationException (OVRManager..cctor) and ended the coroutine - after the settings, so with no effect
beyond the error in the log; with quieted stubs (see the report, QuietStubs) the getter would still throw
NullReferenceException. OVRManager is Meta's XR manager and is never initialized on PC (PCVRPlatform is the platform,
#074; #193 reads its members as null on PC), so on PC the wait is skipped. The Quest path is unchanged.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #315)'
P = 'Assembly-CSharp/GraphicsSetter.cs'
if not os.path.exists(path(P)):
    print('315: no Assembly-CSharp in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('315: already applied'); sys.exit(0)
old = _anchor('A1:44:2:0:77:03a816dda9f1feac:dc6097ad9cf4ad2939e79524:dc6097ad9cf4ad2939e79524')  # anchor: 2 line(s) of GraphicsSetter.cs, GraphicsSetter.delayedSetting
new = f'''		Debug.Log("[GraphicsSetter] Set Unity graphics settings");
		if (!Application.isMobilePlatform) {TAG}: PORT - OVRManager (Meta's XR manager) is never initialized on PC; the wait below only logs
		{{
			yield break;
		}}
		int tries = 0;'''
if s.count(_resolve(s, old)) != 1:
    raise SystemExit(f'315: GraphicsSetter wait anchor x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), new)
write(P, s)
print('315: GraphicsSetter - no OVRManager wait on PC')
