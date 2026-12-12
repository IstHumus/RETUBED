"""ChallengeSelectionButton.Refresh: the challenge card's wait (see port/REPAIRS.md #204). RUNTIME.
Needs #165 (save package: Challenge_Manager.GetChallengeScore / IsChallengeComplete), which Refresh calls.

The challenge-selection carousel (the shooting-range challenge terminal) calls Refresh on every challenge card it shows
(SetChallenge). Refresh waits for the end of the frame, then sets the card's lock icon, personal best, bronze / silver /
gold medal and "completed" badges from the save data.
* <Refresh>d__22.MoveNext (0x4FFC1A0, 0x4FFC230..0x4FFC238): the awaited call takes nothing but a default
  CancellationToken; its target 0x4D024B4 is a copy of Awaitable.EndOfFrameAsync (0x9A27DB0): both
  ThrowIfCancellationRequested, EnsureDelayedCallWiredUp, NewManagedAwaitable, then Add(awaitable, -1) to the static
  list at +0x28 (_endOfFrameAwaitables; NextFrameAsync's copy 0x4BFEF50 adds to +0x20 with Time.frameCount + 1). So
  `await Awaitable.EndOfFrameAsync()`. Rewind's `__Rewind.Reference<Awaitable>(__native_0x4CFA8D4(...))` threw on the
  first step: every card stayed in its prefab state (no lock, no score, no medals) and nothing was logged.
The rest of the state machine was checked against the machine code: locked = no score thresholds, or no target groups
and not IPSC, or a prerequisite not completed (Challenge_Manager.CompletedAllChallenges); when id.mTerm != "-": the
score (GetChallengeScore with the panel's ipsecMode), the three threshold texts, personal best (score > 0), completed /
bronze / silver / gold by threshold unless locked; finally "unlocked" when nothing else is shown.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #204)'
P = os.path.join('Footlong', 'Footlong', 'Challenge', 'ChallengeSelection', 'ChallengeSelectionButton.cs')
if not os.path.exists(path(P.replace(_resolve(P, os.sep), '/'))):
    print('204: ChallengeSelectionButton not in the tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('204: already applied'); sys.exit(0)
old = _anchor('A1:38:2:0:162:212a90040cf5629a:6eb83e99a115fa135bb07cf0:6eb83e99a115fa135bb07cf0')  # anchor: 2 line(s) of DebugSettings.cs, CG_CaptureScreenshot_d__15.MoveNext
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'204: Refresh wait: {s.count(_resolve(s, old))} matches')
s = s.replace(_resolve(s, old), f'''						Awaitable.Awaiter awaiter = Awaitable.EndOfFrameAsync().GetAwaiter(); {TAG}: 0x4D024B4 = a copy of EndOfFrameAsync''')
write(P, s)
print('204: ChallengeSelectionButton.Refresh (EndOfFrameAsync)')
