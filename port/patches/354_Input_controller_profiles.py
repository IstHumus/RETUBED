"""Footlong.Input.GetInput through ControllerProfiles.ReadInput: every PC controller reaches every game action. RUNTIME,
PORT. After 353 (needs Footlong/Footlong/PortCompat/ControllerProfiles.cs).

The recovered GetInput (libil2cpp.so Footlong.Input::GetInput) reads, from InputDevices.GetDevicesAtXRNode(hand)[0],
the legacy usages Primary2DAxis, Trigger, Grip, PrimaryButton, SecondaryButton, Primary2DAxisClick, MenuButton (left
device only), PrimaryTouch, SecondaryTouch, TriggerTouch, ThumbrestTouch into the *_raw fields, and leaves the
fields alone for a hand without a device. ControllerProfiles.ReadInput does exactly that (same device, usages,
order, menu rule) and then fills the gaps of the controller's interaction profile (Unity OpenXR 1.16.1 usage tables,
_analysis/work/controllers/unity_profiles.md):
  * Oculus Touch / Touch Plus / Touch Pro: nothing (values identical to the recovered method).
  * Vive wand: trackpad press down = Primary, up = Secondary, center/sides = stick click; trackpad touch (held 0.2 s,
    not pressed) = stick; menu from either hand.
  * Windows MR: trackpad press lower half = Primary, upper half = Secondary; thumbstick unchanged; menu either hand.
  * Index: grab on grip force >= 0.5, hold until the hand opens (squeeze value < 0.35) (squeeze/value follows finger
    curl); game menu = squeeze the left trackpad (left system = SteamVR dashboard).
  * KHR simple: select = trigger; menu either hand.
  * Devices without a touch usage: touch follows the click (StickyShoe reach, finger animation).
A test hook (ControllerProfiles.TestSource) lets the kit feed fake devices.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// PORT (port/REPAIRS.md #354)'
P = 'Footlong/Footlong/Input.cs'
if not os.path.exists(path(P)):
    print('354: no Footlong Input in the tree - nothing to do'); sys.exit(0)
if not os.path.exists(path('Footlong/Footlong/PortCompat/ControllerProfiles.cs')):
    raise SystemExit('354: ControllerProfiles.cs missing - apply 353 first')
s = read(P)
if _resolve(s, TAG) in s:
    print('354: already applied'); sys.exit(0)

# the recovered body, checked so a changed source is noticed
for anchor in (_anchor('A1:527:1:3:63:cfccfd852f9a53c6:cfccfd852f9a53c6d00a812f:fc865b8d23dacbb362848518'),  # anchor: 1 line(s) of Input.cs, ConsumableKey.GetInput
               _anchor('A1:538:1:4:83:c11e7067de6bf3d1:c11e7067de6bf3d198e2e81e:40eab78aca08ccecc874a2d1'),  # anchor: 1 line(s) of Input.cs, ConsumableKey.GetInput
               _anchor('A1:545:1:4:79:bcc12a4e89f32c30:bcc12a4e89f32c307a90e850:0fb16ff87a6578db66b42238')):  # anchor: 1 line(s) of Input.cs, ConsumableKey.GetInput
    if _resolve(s, anchor) not in s:
        raise SystemExit(f'354: GetInput anchor missing: {anchor}')
if s.count('rightHandDevices[0].TryGetFeatureValue(CommonUsages.menuButton') != 0:
    raise SystemExit('354: recovered GetInput reads a right-hand menu button - ReadInput would differ')

s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:524:1:2:23:d10501b50b1d5c8c:d10501b50b1d5c8c796ab61b:d60d24188c6cf08d7e65e048'))), f'''		private void GetInput()
		{{
			{TAG}: the recovered reads (device [0] per hand node, the same usages, menu from the left device) plus the
			// gaps of non-Touch controllers, in Footlong.PortCompat.ControllerProfiles.ReadInput; Touch values unchanged
			global::Footlong.PortCompat.ControllerProfiles.ReadInput(this, leftHandDevices, rightHandDevices);
		}}''')  # anchor: 1 line(s) of Input.cs, ConsumableKey.GetInput
write(P, s)
print('354: Input.GetInput -> ControllerProfiles.ReadInput (per-profile gaps)')
