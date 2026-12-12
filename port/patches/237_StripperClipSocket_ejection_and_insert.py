"""StripperClipSocket: the clip pushed out by a self-loading bolt, and the trigger reset on insert (see
port/REPAIRS.md #237). RUNTIME.

1. UpdateClipEjectionByBolt (0x4EA8D3C), the cyclic-bolt branch (0x4EA8E80..0x4EA8EF0): when the bolt's normalized
   position puts the clip below its current position and dt > 0, `_clipVelNrm = Min((pos - _clipPosNrm) / dt,
   _clipVelNrm)` through `bl 0x4EAA8B4`. 0x4EAA8B4 (v200584; Rewind's source names it by the v200551 address
   0x4E85E84, see 000_build_map.v200584.tsv) is an out-of-line copy that initializes a class and tail-calls
   System.Math.Min(float, float) (0x88FE874) - the bolt-action branch of the same method calls 0x88FE874 directly
   (0x4EA8E60) and Rewind already lifted that one as System.Math.Min. Rewind left this call as an effect with an
   `__undefined()` result, which threw every frame a self-loading rifle's bolt pushed a stripper clip out (SKS-type
   guns). Repaired: System.Math.Min.

2. TryInsertClip (0x4EA79F4, 0x4EA7F8C..0x4EA8020): `foreach (StripperClipSocketTrigger t in _triggers)
   t.HoveringClips.Clear();` - HashSet enumerator at sp+0x68, MoveNext 0x85B63F8, Current [sp+0x78], HoveringClips
   [+0x28], and the finally helper 0x410D028 (v200551 0x40FDE28) on the normal exit and the landing pad: it calls
   HashSet<T>.Enumerator.Dispose (0x85B63F4, a bare `ret`) and rethrows a pending exception. Rewind kept a
   `catch (Exception) {}` and an effect for the finally that threw on every successful insert, so a stripper clip
   never seated (no velocity, no Affix, no collision sensor). Repaired: the foreach. The rest of TryInsertClip was
   checked from 0x4EA7F44 on (initial insert pose, timestamp, extract threshold = min(pos, 0) - margin / distance,
   insert velocity, Affix(…, true), holding state reset, UpdateHoldingAndMovement(0), AddCollisionSensor,
   _clipPosTransform = -1).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/StripperClipSocket.cs'
if not os.path.exists(path(P)):
    print('237: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #237)'
if _resolve(s, TAG) in s:
    print('237: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'237: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


i = s.find(_resolve(s, _anchor('A1:725:1:0:42:5d2b63c9fe7034fb:5d2b63c9fe7034fb833d33d1:0c9d42d033dcbf2c3b3ca055')))  # anchor: 1 line(s) of StripperClipSocket.cs, SavedState.UpdateClipEjectionByBolt
if i < 0: raise SystemExit('237: ejection Min effect not found')
j = s.index('\n', i) + 1
s = s[:i] + s[j:]
sub(_anchor('A1:726:2:0:91:134d2e9277b8aad7:e1bad962cb266997b5712cc0:d9d2193b472ab4a735ca6c97'), f'''						_clipVelNrm = System.Math.Min((num16 - clipPosNrm2) / dt, _clipVelNrm); {TAG}: 0x4EAA8B4 -> System.Math.Min(float, float)
''', 'ejection Min result')  # anchor: 2 line(s) of StripperClipSocket.cs, SavedState.UpdateClipEjectionByBolt
sub(_anchor('A1:662:2:0:113:5abadf7f66040bb2:a3a20fbca0665f66e4fb2d52:506fbf2850d733568679279b'), '', 'ejection note')  # anchor: 2 line(s) of StripperClipSocket.cs, SavedState.UpdateClipEjectionByBolt

i = s.find(_resolve(s, _anchor('A1:958:18:0:340:38e93e6bb43cee91:e7b52c1f727641fa37a9b8ac:8f4452514c046092232e3583')))  # anchor: 18 line(s) of StripperClipSocket.cs, SavedState.TryInsertClip
if i < 0: raise SystemExit('237: trigger foreach not found')
j = s.index(_resolve(s, _anchor('A1:975:1:3:36:7026585add38a57c:7026585add38a57c850abd11:385765d8142b45cd1ca80e42')), i)  # anchor: 1 line(s) of StripperClipSocket.cs, SavedState.TryInsertClip
j = s.index('\n', j) + 1
s = s[:i] + f'''			foreach (StripperClipSocketTrigger trigger in triggers) {TAG}: foreach; the finally (0x410D028) is Enumerator.Dispose + rethrow
			{{
				trigger.HoveringClips.Clear();
			}}
''' + s[j:]
sub(_anchor('A1:823:2:0:259:3c1583909a0ab58c:3048095c6d104b8644af0084:6dd499d2e87b17d7e71c1942'), '', 'TryInsertClip note')  # anchor: 2 line(s) of StripperClipSocket.cs, SavedState.TryInsertClip
write(P, s)
print('237: StripperClipSocket ejection velocity Min, TryInsertClip trigger foreach')
