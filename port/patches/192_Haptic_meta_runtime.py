"""Footlong.Haptic: run the Quest code whenever Meta's haptics runtime is there; the #069 OpenXR fallback only without
it. RUNTIME. After 069 (it edits 069's hand-edited Haptic.cs) and 190 (Oculus.Haptics recovered).

Machine code (dtdis.py; Haptic is Footlong 0x4D03F80..0x4D04604):
  OnAwake 0x4D03F80: clipDictionary = new Dictionary<string, HapticClip>(); every hapticsClipsSO.clips[i] added under
    its name (Dictionary.Add, 0x832B218: no null check - the clip assets must load); supported = platform is
    WindowsPlayer (2) or WindowsEditor (7) or Android (11) - WINDOWS INCLUDED: the studio ran the clip haptics on
    Windows (the editor over Link) with Meta's Windows runtime; on those platforms player = new HapticClipPlayer().
  PlayHaptic(string, Controller) 0x4D0416C: player.clip = clipDictionary[name]; player.Play(controller).
  PlayHaptic(HapticClip, Controller) 0x4D041FC: player.clip = clip; player.Play(controller).
  PlayHaptic(FootlongHapticClip, Handedness) 0x4D0423C: if (clip != null) PlayHaptic(clip.hapticClip, handedness).
  PlayHaptic(HapticClip, Handedness) 0x4D042D4: if (handedness != None && clip != null && supported):
    player = new HapticClipPlayer(); player.clip = clip; Play(Left 1 -> 0, Right 2 -> 1, Both 3 -> 2).
  PlayHaptic(float, float, Handedness) 0x4D043FC: #069's rewrite matches it (clamp 0..1, Both = Left then Right,
    Input System XRController + SendHapticImpulseCommand on Quest) except that the Quest code throws a
    NullReferenceException when the hand's XRController is missing (cbz x19 -> 0x48A13D8); left as #069 has it.
#069 made every clip path a fixed OpenXR pulse on PC because Oculus.Haptics was Rewind's stub (every HapticClip asset
failed to load and every call threw). With Oculus.Haptics recovered (#190) the only thing PC lacks is Meta's native
runtime `haptics_sdk` (libhaptics_sdk.so in the APK; on Windows haptics_sdk.dll from Meta's Haptics SDK package, which
the port does not ship). So:
  * PORT: `UseMetaRuntime` - on Quest always; on PC when Haptics.Instance initializes (the native library loads and
    initializes, with OVRPlugin or with its callback backend). Probed once; logged. Any exception = absent.
  * Exits quietly when the tree has no recovered Oculus.Haptics (with the stub, #069's PC paths are the right ones).
  * with it, the Quest code above runs unchanged on PC; without it, #069's fallback pulses, exactly as #069 wrote them.
  * OnAwake adds the clips with Dictionary.Add as the Quest build does (#069's null guard was for the stub's null clips).
  * PORT (kit): `Haptic.PortTrace`, null unless a test sets it, receives one line per haptic request (the public
    PlayHaptic / StopHaptics entries, with their parameters) - _analysis/work/haptics/kit/HapticsProbe.cs.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #192)'
P = 'Footlong/Footlong/Haptic.cs'
if not os.path.exists(path(P)):
    print('192: no Footlong in the tree - nothing to do'); sys.exit(0)
if not os.path.isdir(path('Oculus.Haptics')):
    # with Rewind's stub Oculus.Haptics every call throws NullReferenceException: #069's PC paths are the right ones
    print('192: Oculus.Haptics is not recovered in this tree (stub) - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('192: already applied'); sys.exit(0)


def once(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'192: {what}: expected once, found {s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


# OnAwake: the Quest dictionary fill, and the player whenever the runtime is there
once(_anchor('A1:34:4:0:235:acfa6971b946e7c4:51beaff90bdbef0a93c8fcea:51beaff90bdbef0a93c8fcea'), f'''					dictionary2.Add(hapticClip.name, hapticClip); {TAG}: as on Quest (0x832B218); the clips load with Oculus.Haptics recovered''',  # anchor: 4 line(s)
     'OnAwake dictionary')
once(_anchor('A1:59:5:0:222:390084222e5a559d:236784841ca4d8709bdbe6ca:236784841ca4d8709bdbe6ca'), f'''			if (!UseMetaRuntime)
			{{
				return; {TAG}: PC without Meta's haptics runtime: the #069 fallback pulses
			}}
			HapticClipPlayer hapticClipPlayer = new HapticClipPlayer();''', 'OnAwake player')  # anchor: 5 line(s)

# the clip overloads: the fallback only without the runtime
once(_anchor('A1:67:4:0:111:28d0863d7df4743e:fe0410ad237235f7a8eb2b6f:fe0410ad237235f7a8eb2b6f'), f'''		public void PlayHaptic(string clipName, Controller controller)
		{{
			PortTrace?.Invoke($"clip name {{clipName}} controller {{controller}}"); {TAG}: kit trace
			if (!UseMetaRuntime) {TAG}: was !Application.isMobilePlatform
			{{''', 'PlayHaptic(string, Controller)')  # anchor: 4 line(s)
once(_anchor('A1:79:4:0:111:0ce57edb0b1f63e1:e9ab5e29f9f55c94b4868f1e:e9ab5e29f9f55c94b4868f1e'), f'''		public void PlayHaptic(HapticClip clip, Controller controller)
		{{
			PortTrace?.Invoke($"clip {{(clip != null ? clip.name : "null")}} controller {{controller}}"); {TAG}: kit trace
			if (!UseMetaRuntime) {TAG}: was !Application.isMobilePlatform
			{{''', 'PlayHaptic(HapticClip, Controller)')  # anchor: 4 line(s)
once(_anchor('A1:106:4:0:70:9c44274af005d1ed:6c53d7c3a093578815235242:6c53d7c3a093578815235242'), f'''			PortTrace?.Invoke($"footlong clip {{(clip != null ? clip.name : "null")}} -> {{((clip != null && clip.hapticClip != null) ? clip.hapticClip.name : "null")}} hand {{handedness}}"); {TAG}: kit trace
			if (clip != null)
			{{
				if (!UseMetaRuntime) {TAG}: was !Application.isMobilePlatform
				{{''', 'PlayHaptic(FootlongHapticClip, Handedness)')  # anchor: 4 line(s)
once(_anchor('A1:122:4:0:126:643d1f1632e1891b:4ef5e7ee3091753f7c66e3e2:4ef5e7ee3091753f7c66e3e2'), f'''			PortTrace?.Invoke($"clip {{(clip != null ? clip.name : "null")}} hand {{handedness}} supported {{supported}}"); {TAG}: kit trace
			if (handedness != Player.Handedness.None && !(clip == null) && supported)
			{{
				if (!UseMetaRuntime) {TAG}: was !Application.isMobilePlatform
				{{''', _anchor('A1:92:1:61:34:1da5e40be3cf3745:1da5e40be3cf3745859348cc:ac0ebc88b560effb8b78ef80'))  # anchor: 4 line(s); 1 line(s)
once(_anchor('A1:163:5:0:107:761a1f38da1d7d93:4f4cb46f344c6416fe0bb77d:4f4cb46f344c6416fe0bb77d'), f'''			PortTrace?.Invoke($"impulse amplitude {{amplitude}} duration {{duration}} hand {{handedness}}"); {TAG}: kit trace
			if (handedness == Player.Handedness.None)
			{{
				return;
			}}
			float num = Mathf.Clamp01(amplitude);''', 'PlayHaptic(float, float, Handedness)')  # anchor: 5 line(s)
once(_anchor('A1:192:2:0:31:110f18d36572b715:5d5f6fbd5f38168c08d39952:5d5f6fbd5f38168c08d39952'), f'''		public void StopHaptics()
		{{
			PortTrace?.Invoke("stop"); {TAG}: kit trace''', 'StopHaptics')  # anchor: 2 line(s) of Haptic.cs, Haptic.StopHaptics

# the runtime probe and the trace hook
once(_anchor('A1:20:2:0:26:2bc257620600ea37:f0e49bae45ff6bd17d043b61:f0e49bae45ff6bd17d043b61'), f'''		private bool supported;

		{TAG}: PORT - Meta's native haptics runtime (haptics_sdk). The Quest build ships it (libhaptics_sdk.so); on PC it
		// is haptics_sdk.dll from Meta's Haptics SDK package, present only if installed with the player. Without it every
		// Oculus.Haptics call throws DllNotFoundException, so the #069 OpenXR pulses stand in.
		private static int metaRuntime = -1;

		public static Action<string> PortTrace;

		private static bool UseMetaRuntime
		{{
			get
			{{
				if (Application.isMobilePlatform)
				{{
					return true;
				}}
				if (metaRuntime < 0)
				{{
					string why;
					try
					{{
						metaRuntime = (global::Oculus.Haptics.Haptics.Instance != null) ? 1 : 0;
						why = (metaRuntime == 1) ? ("initialized, " + (global::Oculus.Haptics.Haptics.IsPCMHaptics ? "OVRPlugin backend" : "callback backend")) : "did not initialize";
					}}
					catch (Exception ex)
					{{
						metaRuntime = 0;
						why = ((ex is DllNotFoundException || ex is EntryPointNotFoundException) ? "not installed (" : "failed (") + ex.GetType().Name + ": " + ex.Message + ")";
					}}
					Debug.Log("[Haptic] Meta haptics runtime: " + why + ((metaRuntime == 1) ? "; clip haptics as on Quest" : "; OpenXR pulse fallback (#069)"));
				}}
				return metaRuntime == 1;
			}}
		}}
''', 'fields')  # anchor: 2 line(s) of Haptic.cs, Haptic

write(P, s)
print('192: Haptic - Quest clip path whenever Meta\'s haptics runtime initializes, #069 fallback otherwise; kit trace')
