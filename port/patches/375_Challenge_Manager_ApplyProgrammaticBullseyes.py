"""Challenge_Manager.ApplyProgrammaticBullseyes writes each move behavior's phase (see port/REPAIRS.md #375). RUNTIME.

Called by Challenge.StartChallenge (0x4C0E288), Challenge_Manager.UnloadChallenge (0x4C14AF4) and ChallengeSO.Apply.
0x4C0F644, the loop over a bullseye's MoveBehaviors (x8 = the current TargetMovement.MoveBehavior, a class:
IndexOffsetFraction +0x18, Tick +0x44):
  0x4C0F980..0x4C0F994  IndexOffsetFraction = 1f / set.amount * (float)bullseyeIndex
  0x4C0F998..0x4C0F9C4  IndexOffsetFraction = that + 1f / MoveBehaviors.Count * (float)behaviourIndex
  0x4C0F9C0..0x4C0F9CC  Tick = (IndexOffsetFraction + IndexOffsetFraction) * pi
Rewind left the three stores as `__Rewind.Effect("__store4(...)")` on the loop's `object current`; they are written
on the MoveBehavior it is. (The first store is overwritten by the second, as in the game.)
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 375
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Challenge_Manager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
EDITS = [
    (_anchor('A1:2519:1:9:81:f8a7cfd2e767a0e8:f8a7cfd2e767a0e869e0a0ba:40deb44b82b36537dc97a3b3'),  # anchor: 1 line(s) of Challenge_Manager.cs, of.ApplyProgrammaticBullseyes
     f'((TargetMovement.MoveBehavior)current).IndexOffsetFraction = num6; {TAG}: +0x18 (0x4C0F994)'),
    (_anchor('A1:2522:1:9:81:5ba05acb7a0ffbcb:5ba05acb7a0ffbcb4ade928e:8baa0ec2d7a3c8ba4ced0fbe'),  # anchor: 1 line(s) of Challenge_Manager.cs, of.ApplyProgrammaticBullseyes
     f'((TargetMovement.MoveBehavior)current).IndexOffsetFraction = num8; {TAG}: +0x18 (0x4C0F9C4)'),
    (_anchor('A1:2523:1:9:104:0b195548eb156e97:0b195548eb156e9738aeb51a:99343dab640a62f97192747b'),  # anchor: 1 line(s) of Challenge_Manager.cs, of.ApplyProgrammaticBullseyes
     f'((TargetMovement.MoveBehavior)current).Tick = (num8 + num8) * 3.1415927f; {TAG}: +0x44 (0x4C0F9CC)'),
]
i = s.find(_resolve(s, _anchor('A1:2463:1:1:47:e71ca09963d04b6c:e71ca09963d04b6cbd1d1556:eb17aeacbff6881d091b2c4a')))  # anchor: 1 line(s) of Challenge_Manager.cs, of.ApplyProgrammaticBullseyes
if i < 0: raise SystemExit(f'{N}: ApplyProgrammaticBullseyes not found')
for old, new in EDITS:
    if s.count(_resolve(s, old)) != 1 or s.find(_resolve(s, old)) < i: raise SystemExit(f'{N}: expected text not found once: {old[:60]}')
    s = s.replace(_resolve(s, old), new)
write(P, s)
print(f'{N}: Challenge_Manager.ApplyProgrammaticBullseyes writes IndexOffsetFraction / Tick')
