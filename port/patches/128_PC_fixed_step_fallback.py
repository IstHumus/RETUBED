"""PORT (PC): TimeManager's fixed step when the XR runtime reports no display refresh rate (see port/REPAIRS.md #128).

TimeManager.Update sets the physics step from XRDisplaySubsystem.TryGetDisplayRefreshRate (FixedUnscaledDeltaTime =
1 / rate, rates under 71 Hz doubled; Time.fixedDeltaTime = game time scale * that). On Quest - and on PC with Meta's
OpenXR runtime (XR_FB_display_refresh_rate) - the rate is always there. Runtimes without that extension (SteamVR's
OpenXR, no headset at all) return false: FixedUnscaledDeltaTime stayed 0, Unity's default 50 Hz physics step stayed in
place, and HandCollider.ExecuteFixedUpdate - which only drives the physical hand while FixedUnscaledDeltaTime > 0 -
left both physical hands behind (and every user of FixedUnscaledDeltaTime saw 0).
Fallback, only when the call fails: the active XR device's nominal 90 Hz, else the monitor's refresh rate (desktop),
through the game's own doubling rule. Where the runtime reports a rate nothing changes.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = os.path.join('Footlong', 'Footlong', 'TimeManager.cs')
s = read(P)
TAG = '// PORT (port/REPAIRS.md #128)'
if TAG in s:
    print('128: already applied'); sys.exit(0)
old = _anchor('A1:453:2:0:127:afcdf4db272d2db3:de297650f6cd5ca51e668400:de57afed29b20dd47c4a6bda')  # anchor: 2 line(s) of TimeManager.cs, CG__c__DisplayClass50_1.Update
if s.count(_resolve(s, old)) != 1: raise SystemExit('128: TimeManager refresh-rate condition not found')
new = ('			if ((xRDisplaySubsystem != null && xRDisplaySubsystem.running && xrDisplay.TryGetDisplayRefreshRate(out displayRefreshRate))\n'
       '				|| PortFallbackRefreshRate(out displayRefreshRate)) ' + TAG + ': runtimes without a reported refresh rate\n')
s = s.replace(_resolve(s, old), new)
# the helper, after Update
anchor = '\t\tpublic void Pause()\n'
if s.count(anchor) != 1: raise SystemExit('128: TimeManager.Pause anchor not found')
helper = f'''		{TAG}: the fixed step's source when the XR runtime reports no display refresh rate (SteamVR's OpenXR, no
		// headset): the XR device's nominal 90 Hz, else the monitor's rate; the game's doubling rule applies after
		private static bool PortFallbackRefreshRate(out float rate)
		{{
			if (UnityEngine.XR.XRSettings.isDeviceActive)
			{{
				rate = 90f;
				return true;
			}}
			double monitor = Screen.currentResolution.refreshRateRatio.value;
			rate = (monitor >= 30.0 && monitor <= 500.0) ? (float)monitor : 60f;
			return true;
		}}

'''
s = s.replace(anchor, helper + anchor)
write(P, s)
print('128: TimeManager fixed-step fallback for runtimes without a refresh rate')
