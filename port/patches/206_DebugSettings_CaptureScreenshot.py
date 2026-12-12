"""DebugSettings.CaptureScreenshot: the end-of-frame wait (see port/REPAIRS.md #206). Not reached in the shipped game.

<CaptureScreenshot>d__15.MoveNext (0x4CF8144, bl 0x4D024B4 at 0x4CF821C): the same call as ChallengeSelectionButton.
Refresh's (#204) - 0x4D024B4 is a copy of Awaitable.EndOfFrameAsync (0x9A27DB0: Add to _endOfFrameAwaitables, +0x28,
frame -1) - with a default CancellationToken. So `await Awaitable.EndOfFrameAsync()`, then the head camera renders a
2048x2048 PNG. Rewind's `__Rewind.Reference<Awaitable>(__native_0x4CFA8D4(...))` threw.
Reach: the only caller is SendDebugReport (the Discord-webhook bug report), and SendDebugReport has no caller in the
shipped binary (_analysis/tools/callers.py 0x4CF7E2C: none; no field or delegate in DebugSettings refers to it). Fixed
for completeness; no player-visible change expected.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #206)'
P = os.path.join('Footlong', 'Footlong', 'DebugSettings.cs')
if not os.path.exists(path(P.replace(_resolve(P, os.sep), '/'))):
    print('206: DebugSettings not in the tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('206: already applied'); sys.exit(0)
old = _anchor('A1:45:2:0:162:212a90040cf5629a:6eb83e99a115fa135bb07cf0:6eb83e99a115fa135bb07cf0')  # anchor: 2 line(s) of DebugSettings.cs, CG_CaptureScreenshot_d__15.MoveNext
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'206: CaptureScreenshot wait: {s.count(_resolve(s, old))} matches')
s = s.replace(_resolve(s, old), f'''						Awaitable.Awaiter awaiter = Awaitable.EndOfFrameAsync().GetAwaiter(); {TAG}: 0x4D024B4 = a copy of EndOfFrameAsync''')
write(P, s)
print('206: DebugSettings.CaptureScreenshot (EndOfFrameAsync)')
