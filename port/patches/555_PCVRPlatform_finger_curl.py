"""PCVRPlatform: each finger of the free hand can be curled by its own value (finger tracking). RUNTIME, PORT.
After 074 (it edits 074's port-added PCVRPlatform.cs; no recovered code is touched).

The Quest build's free hand (MetaPlatform.DoFallbackHandAnim, and 074's copy of it) blends the open hand towards the
game's "ClosedHand" pose with three values: thumb (a touched face button / stick / thumbrest), index (trigger) and one
value for middle, ring and little finger together (grip). Controllers that sense every finger (Valve Index; SteamVR
gives the joints through XR_EXT_hand_tracking) can do better with the same two poses: one curl value per finger.

PCVRPlatform.FingerCurlSource is the seam: a function that fills five values (thumb, index, middle, ring, little;
0 = the open hand, 1 = ClosedHand) and answers true while it has them for that hand. The kit's PortTest.RecompFingers
sets it by itself for hands holding such a controller (no menu entry); unset, or answering false, the hand is exactly 074's. The change between
the two is blended over about a tenth of a second, and the tracked values are smoothed like the trigger's.
Held items are not affected: a held item's hand is the item's own grab pose (HandAnimator.UpdateHand), as on Quest.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// PORT (port/REPAIRS.md #555)'
P = 'Footlong/Footlong/Platforms/PCVRPlatform.cs'
if not os.path.exists(path(P)):
    print('555: no PCVRPlatform in the tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print('555: already applied'); sys.exit(0)


def once(old, new, what):
    global s
    if s.count(old) != 1:
        raise SystemExit(f'555: {what}: expected once, found {s.count(old)}')
    s = s.replace(old, new)


once('''			public float gripCurlSmooth;
		}
''', f'''			public float gripCurlSmooth;

			{TAG}: the tracked fingers (thumb, index, middle, ring, little) and how far they have taken over
			public float tracked0, tracked1, tracked2, tracked3, tracked4;

			public float trackedBlend;
		}}

		/// <summary>{TAG[3:]}: per-finger curl for the free hand. Fills five values (thumb, index, middle, ring,
		/// little; 0 = the open hand, 1 = the game's ClosedHand pose) and answers true while it has them for that hand.
		/// Null or false: the three-value hand of the Quest build.</summary>
		public static Func<Input.XRHand, float[], bool> FingerCurlSource;

		private static readonly float[] fingerCurl = new float[5];
''', 'state fields')

once('''			HandPose fist = (hand != Input.XRHand.Left) ? FistRight : FistLeft;
			for (int i = 0; i < 26; i++)
			{
				float curl;
				switch (HandPose.GetFingerFromBone(i))
				{
				case -1:
					continue;
				case 0:
					curl = state.thumbTouchSmooth;
					break;
				case 1:
					curl = state.indexCurlSmooth;
					break;
				case 2:
				case 3:
				case 4:
					curl = state.gripCurlSmooth;
					break;
				default:
					curl = 0f;
					break;
				}
''', f'''			{TAG}: finger tracking, when the kit's source has this hand's fingers
			Func<Input.XRHand, float[], bool> source = FingerCurlSource;
			bool tracked = source != null && source(hand, fingerCurl);
			if (tracked)
			{{
				bool first = state.trackedBlend <= 0f;   // nothing to smooth from: start at the measured values
				state.tracked0 = first ? Mathf.Clamp01(fingerCurl[0]) : Smooth(state.tracked0, Mathf.Clamp01(fingerCurl[0]), 50f);
				state.tracked1 = first ? Mathf.Clamp01(fingerCurl[1]) : Smooth(state.tracked1, Mathf.Clamp01(fingerCurl[1]), 50f);
				state.tracked2 = first ? Mathf.Clamp01(fingerCurl[2]) : Smooth(state.tracked2, Mathf.Clamp01(fingerCurl[2]), 50f);
				state.tracked3 = first ? Mathf.Clamp01(fingerCurl[3]) : Smooth(state.tracked3, Mathf.Clamp01(fingerCurl[3]), 50f);
				state.tracked4 = first ? Mathf.Clamp01(fingerCurl[4]) : Smooth(state.tracked4, Mathf.Clamp01(fingerCurl[4]), 50f);
			}}
			state.trackedBlend = Mathf.MoveTowards(state.trackedBlend, tracked ? 1f : 0f, HandAnimator.HandDeltaTime * 10f);
			HandPose fist = (hand != Input.XRHand.Left) ? FistRight : FistLeft;
			for (int i = 0; i < 26; i++)
			{{
				float curl;
				float trackedCurl;
				switch (HandPose.GetFingerFromBone(i))
				{{
				case -1:
					continue;
				case 0:
					curl = state.thumbTouchSmooth;
					trackedCurl = state.tracked0;
					break;
				case 1:
					curl = state.indexCurlSmooth;
					trackedCurl = state.tracked1;
					break;
				case 2:
					curl = state.gripCurlSmooth;
					trackedCurl = state.tracked2;
					break;
				case 3:
					curl = state.gripCurlSmooth;
					trackedCurl = state.tracked3;
					break;
				case 4:
					curl = state.gripCurlSmooth;
					trackedCurl = state.tracked4;
					break;
				default:
					curl = 0f;
					trackedCurl = 0f;
					break;
				}}
				if (0f < state.trackedBlend)
				{{
					curl = Mathf.Lerp(curl, trackedCurl, state.trackedBlend);
				}}
''', 'the per-bone curl')

write(P, s)
print('555: PCVRPlatform.FingerCurlSource (per-finger curl of the free hand)')
