"""Oculus.Haptics (Meta Haptics SDK for Unity, sdk version "83"): what Rewind's otherwise complete recovery got wrong.
RUNTIME. Needs the Oculus.Haptics assembly in the tree (rewind decompile --assembly Oculus.Haptics, as I2.Runtime,
REPAIRS #102); exits quietly without it.

Rewind recovered all 91 bodies of the assembly "completely", but four silent defects remain (machine code read with
_analysis/tools/dtdis.py; the full listing is _analysis/work/haptics/ref/oculus_haptics_disasm.txt):

1. Lost receiver, HapticClipPlayer -> Haptics. Every HapticClipPlayer wrapper is `ldr x8, [x0, #0x18]` (_haptics),
   `cbz x8 -> NullReferenceException`, then a tail call into the Haptics method with x0 left as the HapticClipPlayer:
   the Haptics methods never read their receiver, so the whole-program build did not load it, and Rewind took x0 for
   the receiver and wrote `((Haptics)(object)this)` (an InvalidCastException at run time) - 15 sites. The null check
   is on _haptics, so the receiver is `_haptics`. E.g. Play 0x8A65EC4, Pause 0x8A65FEC, get_isLooping 0x8A664E4,
   get_clipDuration 0x8A6665C (passes _clipId, +0x10), set_amplitude 0x8A667D8.
2. set_clip (0x8A65D78): `_haptics.LoadClip(value.json)` (+0x18 of HapticClip), `_haptics.SetHapticPlayerClip(
   _playerId, id)` (Rewind: __Rewind.Reference<Haptics>(id), a null receiver), and the previous clip released through
   the inlined `_haptics.ReleaseClip(_clipId)` (null check on +0x18 at 0x8A65DC4, then Ffi.release_clip).
   The constructors (0x8A65C80, 0x8A65D04): fields -1/-1, SetHaptics() (vtable slot 5), then the inlined
   `_haptics.CreateHapticPlayer()` (null check on +0x18 at 0x8A65CAC, player_id = -1, Ffi.create_player).
   Dispose(bool) (0x8A66FB0): both inlined Release calls go through `_haptics` (null checks at 0x8A66FF4 / 0x8A67004),
   release_clip then release_player are both called, and the error is logged when the clip release failed
   (tbz w20, #31 -> skip) and the player release succeeded (tbnz w0, #31 -> skip) - Rewind's condition, as bools.
3. Finalizers (HapticClipPlayer 0x8A67080, Haptics 0x8A686D8): virtual Dispose(false), then object.Finalize - a C#
   destructor. Rewind wrote `finally { Finalize(); }` (CS0245).
4. Haptics.MapPriority (0x8A68118): `tbnz w19, #31` is checked((int)input) (an OverflowException for input > int.Max);
   Rewind wrote `if (input >= 0)` on the uint, which is always true. Then Utils.Map inlined (float), modf and the
   half-to-even rounding of Math.Round(double), `> 4294967295.0` -> OverflowException, caught and rethrown as
   ArgumentOutOfRangeException, and fcvtzu (a negative value converts to 0, not the wrapped value C# gives).
   Also Haptics.PlayHapticPlayer (0x8A65EE0): Utils.ControllerToFfiController(controller) is the argument of
   Ffi.player_play (it validates 0..2 and returns the same value, so the build passed the original register) - Rewind
   discarded the call's value.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #190)'
if not os.path.isdir(path('Oculus.Haptics')):
    print('190: no Oculus.Haptics in the tree - nothing to do'); sys.exit(0)

P = 'Oculus.Haptics/Oculus/Haptics/HapticClipPlayer.cs'
H = 'Oculus.Haptics/Oculus/Haptics/Haptics.cs'
s = read(P)
h = read(H)
if _resolve(s, TAG) in s and _resolve(h, TAG) in h:
    print('190: already applied'); sys.exit(0)


def once(text, old, new, what):
    if text.count(_resolve(text, old)) != 1:
        raise SystemExit(f'190: {what}: expected once, found {text.count(_resolve(text, old))}')
    return text.replace(_resolve(text, old), new)


# 1. receivers
n = s.count('((Haptics)(object)this).')
if n != 15:
    raise SystemExit(f'190: HapticClipPlayer receivers: expected 15, found {n}')
s = s.replace('((Haptics)(object)this).', '_haptics.')

# 2. set_clip
s = once(s, '''				int num = _haptics.LoadClip(value.json);
				if (num != -1)
				{
					__Rewind.Reference<Haptics>(num).SetHapticPlayerClip(_playerId, num);
					int clipId = _clipId;
					if (clipId != -1)
					{
						Ffi.release_clip(clipId);
					}
					_clipId = num;
				}''', f'''				int num = _haptics.LoadClip(value.json); {TAG}: the receivers are _haptics (null checks on +0x18)
				if (num != -1)
				{{
					_haptics.SetHapticPlayerClip(_playerId, num);
					int clipId = _clipId;
					if (clipId != -1)
					{{
						_haptics.ReleaseClip(clipId); {TAG}: inlined Haptics.ReleaseClip
					}}
					_clipId = num;
				}}''', 'set_clip')

# constructors: the inlined _haptics.CreateHapticPlayer()
old_ctor = _anchor('A1:84:6:0:132:59d03cf960476dc6:56672c933b8098bb580e0204:56672c933b8098bb580e0204')  # anchor: 6 line(s) of HapticClipPlayer.cs, HapticClipPlayer
if s.count(_resolve(s, old_ctor)) != 2:
    raise SystemExit(f'190: constructors: expected 2, found {s.count(_resolve(s, old_ctor))}')
s = s.replace(_resolve(s, old_ctor), f'''			SetHaptics();
			int player_id = _haptics.CreateHapticPlayer(); {TAG}: inlined, with the _haptics null check
			if (player_id != -1)
			{{
				_playerId = player_id;''')

s = once(s, _anchor('A1:145:3:0:176:3e23047dd9eafd7b:1059f5bc5bff9457857848c2:1059f5bc5bff9457857848c2'), f'''				bool clipReleased = _haptics.ReleaseClip(_clipId); {TAG}: both inlined Release calls go through _haptics
				bool playerReleased = _haptics.ReleaseHapticPlayer(_playerId);
				if (!clipReleased && playerReleased)''', 'HapticClipPlayer.Dispose(bool)')  # anchor: 3 line(s) of HapticClipPlayer.cs, HapticClipPlayer.Dispose

# 3. finalizers
s = once(s, _anchor('A1:156:11:0:114:1680aa12bd9cb19f:d3828517b8e7c3325c28b721:d3828517b8e7c3325c28b721'), f'''		~HapticClipPlayer()
		{{
			Dispose(disposing: false); {TAG}: a destructor (virtual Dispose(false), then object.Finalize)
		}}''', 'HapticClipPlayer finalizer')  # anchor: 11 line(s) of HapticClipPlayer.cs, HapticClipPlayer.Dispose
h = once(h, _anchor('A1:514:11:0:105:75acd65b2399baa3:4eb7dd62c8c132efa27973ce:4eb7dd62c8c132efa27973ce'), f'''		~Haptics()
		{{
			Dispose(disposing: false); {TAG}: a destructor (virtual Dispose(false), then object.Finalize)
		}}''', 'Haptics finalizer')  # anchor: 11 line(s) of Haptics.cs, Haptics.Dispose

# 4. MapPriority, PlayHapticPlayer
h = replace_method(h, _re.escape(_resolve(h, _anchor('A1:393:1:2:89:afc38d78b01b327a:afc38d78b01b327a39a9d85d:854050dbef86e7eab17ba727'))), f'''		private static uint MapPriority(uint input, int inMin, int inMax, int outMin, int outMax)
		{{
			{TAG}: 0x8A68118 - checked((int)input), Utils.Map, Math.Round (half to even), the uint range check;
			// a negative result converts to 0 (fcvtzu), as on Quest
			double rounded;
			try
			{{
				if ((int)input < 0)
				{{
					throw new OverflowException();
				}}
				rounded = Math.Round((double)Utils.Map((int)input, inMin, inMax, outMin, outMax));
				if (4294967295.0 < rounded)
				{{
					throw new OverflowException();
				}}
			}}
			catch (OverflowException)
			{{
				string paramName = $"Invalid priority value: {{input}}. " + "Make sure the value is within the range 0 to 255 (inclusive).";
				ArgumentOutOfRangeException ex2 = new ArgumentOutOfRangeException(paramName);
				throw ex2;
			}}
			return (0.0 < rounded) ? ((uint)rounded) : 0u;
		}}''')  # anchor: 1 line(s) of Haptics.cs, Haptics.MapPriority
h = once(h, _anchor('A1:150:3:0:137:4f140cc9ae790021:e3f08c59f34c616b7528a0fe:e3f08c59f34c616b7528a0fe'), f'''			SystemException ex2;
			switch (Ffi.player_play(playerId, Utils.ControllerToFfiController(controller))) {TAG}: the validated value is the argument''', 'PlayHapticPlayer')  # anchor: 3 line(s) of Haptics.cs, Haptics.PlayHapticPlayer

write(P, s)
write(H, h)
print('190: Oculus.Haptics - HapticClipPlayer receivers (_haptics), set_clip / constructors / Dispose, finalizers, MapPriority, PlayHapticPlayer')
