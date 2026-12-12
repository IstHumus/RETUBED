"""Player.AutoRecenter on PC: what the OVRManager calls do there, without OVRManager's type initializer. RUNTIME, PORT.
After 069. Independent of the haptics patches (it is here because the haptics package explains the OVR type
initializers that throw on PC; see _analysis/work/haptics/REPORT.md).

On PC Oculus.VR is Rewind's stub: every body is `throw null`, so OVRManager's static constructor throws and every use of
an OVRManager static member raises TypeInitializationException ("OVRManager..cctor", 7-10 per run). The one use whose
loss matters is Player.AutoRecenter (started from Player's start-up when resetTrackerOnStart): its MoveNext
(0x4D15A8C) state 3 does `if (OVRManager.instance != null) {}` (the op_Inequality result is unused), then
`OVRManager.display?.RecenterPose()`, then `OVRManager.GetCurrentInputSubsystem()?.TryRecenter()`, then
XRInputSubsystem.TrySetTrackingOriginMode(Device); states 4 and 5 TryRecenter() and TrySetTrackingOriginMode(Floor).
On PC the exception ends the coroutine at state 3, so the start-of-scene recenter and the Device -> Floor origin reset
never happen.
What the real OVRManager members return on PC (no OVRPlugin, OVRManager never initialized): `instance` and `display`
are auto-properties set only by OVRManager's own initialization - null; GetCurrentInputSubsystem() (0x8B27554) is
s_inputSubsystems ??= new List<XRInputSubsystem>(); SubsystemManager.GetSubsystems(list); list.Count >= 1 ? list[0] :
null. So on PC the state-3 block is exactly: the first XRInputSubsystem (OpenXR's), TryRecenter(). The Quest path is
unchanged.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #193)'
P = 'Footlong/Footlong/Player.cs'
if not os.path.exists(path(P)):
    print('193: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('193: already applied'); sys.exit(0)
old = _anchor('A1:955:6:0:200:422886fa2ab46a30:9e2079c097b7b43dacd79696:9e2079c097b7b43dacd79696')  # anchor: 6 line(s) of Player.cs, CG_AutoRecenter_d__162.MoveNext
new = f'''							if (Application.isMobilePlatform) {TAG}: PORT - OVRManager is Rewind's stub on PC (its cctor throws)
							{{
								_ = OVRManager.instance != null;
								if (OVRManager.display != null)
								{{
									OVRManager.display.RecenterPose();
								}}
								OVRManager.GetCurrentInputSubsystem()?.TryRecenter();
							}}
							else
							{{
								{TAG}: the same members on PC - instance / display null, GetCurrentInputSubsystem() (0x8B27554) the first XRInputSubsystem
								List<XRInputSubsystem> pcInputSubsystems = new List<XRInputSubsystem>();
								SubsystemManager.GetSubsystems(pcInputSubsystems);
								if (pcInputSubsystems.Count >= 1)
								{{
									pcInputSubsystems[0].TryRecenter();
								}}
							}}'''
if s.count(_resolve(s, old)) != 1:
    raise SystemExit(f'193: AutoRecenter OVRManager block x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), new)
write(P, s)
print('193: Player.AutoRecenter - the OVRManager block on PC (first XRInputSubsystem TryRecenter)')
