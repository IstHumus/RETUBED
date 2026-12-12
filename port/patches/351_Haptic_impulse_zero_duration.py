"""Haptic.PlayHaptic(float, float, Handedness) on PC: a zero duration goes to the OpenXR runtime as the Quest build
sends it (the runtime's shortest pulse), not as #069's fixed 15 ms. RUNTIME, PORT. After 069 and 192 (it edits the PC
branch #069 wrote into Haptic.cs).

The Quest code (0x4D043FC, #069's rewrite keeps it for Android) sends SendHapticImpulseCommand.Create(0, amplitude,
duration) to the hand's Input System XRController. Most callers pass duration 0 (hover / holster ticks of Pocket,
WearableSlot, GridStorage, StoreBox, InteractionHand.PlayHapticTaps, InteractionAphysical notches, ContainerHingedLid).
The command reaches the Unity OpenXR provider's haptic callback (game's libUnityOpenXR.so, provider 1.16.0-18-gc7a9defb,
0xB92D0 -> 0xB4F48; the PC player runs the same provider version, see the OpenXR diagnostic report), which builds the
XrHapticVibration: amplitude clamped to 0..1, frequency 0 = XR_FREQUENCY_UNSPECIFIED, duration < 0 rejected, and
`fcmp s2, #0.0 ; fcvtzs x10, (duration * 1e9) ; csinv x10, x10, xzr, hi` (0xB5084..0xB5094): a duration of 0 becomes -1
= XR_MIN_HAPTIC_DURATION ("the runtime must produce a short haptics pulse of minimal supported duration").
On PC #069 sends through UnityEngine.XR.InputDevice.SendHapticImpulse, which ends in the same provider callback, but
raised every duration below 15 ms to 15 ms ("OpenXR runtimes may skip it" - a guess). Passing the game's duration
unchanged makes the PC request the one the Quest build makes.
PORT (kit): the bool SendHapticImpulse returns goes to Haptic.PortTrace (#192's hook, null unless a kit test sets it), so
a headset run shows whether the runtime took each direct impulse (_analysis/work/vrinput/kit/VrInputProbe.cs).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #351)'
P = 'Footlong/Footlong/Haptic.cs'
if not os.path.exists(path(P)):
    print('351: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('351: already applied'); sys.exit(0)
old = _anchor('A1:215:2:0:184:bd5dcb9b52d4b216:a7daf5025cb16902e43770d5:a7daf5025cb16902e43770d5')  # anchor: 2 line(s)
new = f'''					{TAG}: the game's duration as on Quest - 0 reaches the runtime as XR_MIN_HAPTIC_DURATION (Unity OpenXR provider 0xB4F48)
					bool sent = xrDevice.SendHapticImpulse(0u, num, duration);
					PortTrace?.Invoke($"impulse sent {{sent}} amplitude {{num}} duration {{duration}} hand {{handedness}}"); {TAG}: kit trace'''
if s.count(_resolve(s, old)) != 1:
    raise SystemExit(f'351: PC impulse line x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), new)
write(P, s)
print('351: Haptic.PlayHaptic(amplitude, duration) on PC - duration unchanged (0 = the runtime\'s shortest pulse, as on Quest)')
