"""OnboardingQuest.woScript: isPlayerLookingAtHands() on the quest itself (see port/REPAIRS.md #144). RUNTIME. After 143.

The iterator's states 4 / 5 poll `isPlayerLookingAtHands()` (a private instance method of OnboardingQuest) until the
player looks at their hands. Rewind lost the receiver ("an instance method called on an object the code did not
keep") and wrote `__Rewind.Reference<OnboardingQuest>((uint)num)` with num = 0, which throws; the receiver is the
state machine's <>4__this (the only OnboardingQuest the method has). Reached once the onboarding work order runs - with
Odin recovered (#132-#143) the Hub's work orders now load, and this threw on the first poll.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'OnboardingQuest.cs')
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #144)'
if _resolve(s, TAG) in s:
    print('144: already applied'); sys.exit(0)
old = _anchor('A1:91:1:0:81:18c8a32e13dade7f:18c8a32e13dade7fe7043b75:18c8a32e13dade7fe7043b75')  # anchor: 1 line(s) of OnboardingQuest.cs, CG_woScript_d__0.MoveNext
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'144: receiver x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'					if (onboardingQuest.isPlayerLookingAtHands()) {TAG}: the quest itself (<>4__this)')
write(P, s)
print('144: OnboardingQuest.woScript isPlayerLookingAtHands receiver')
