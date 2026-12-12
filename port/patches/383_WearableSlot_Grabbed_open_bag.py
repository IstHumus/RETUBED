"""WearableSlot.Grabbed opens a bag taken off the body (see port/REPAIRS.md #383). RUNTIME.

0x4CCBD58: after RemoveFromSlot, `if (wearable.TryGetComponent<Bag>(out bag)) StartCoroutine(DelayAndOpenBag(bag));`
(TryGetComponent 0x4CCBE28; DelayAndOpenBag 0x4CCBFC4; StartCoroutine 0x4CCBE44 with x0 = this, x19). The iterator
method does not capture `this` (its state machine stores only the bag: `str x19 (= x1, bag), [x0, #0x20]`, 0x4CCC018,
and never reads x0), so the call site left x0 holding TryGetComponent's result (true = 1); Rewind turned that register
into the receiver, `__Rewind.Reference<WearableSlot>(flag2 ? 1 : 0).DelayAndOpenBag(component)`, which threw. Taking a
bag off its wearable slot therefore aborted Grabbed after the bag left the slot: no auto-open, and the bag was not
moved to the player's unoccluded position, had no grab haptics and no unholster sound. The receiver is `this`.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 383
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/WearableSlot.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = _anchor('A1:810:1:5:91:3c61ff450e000aae:3c61ff450e000aaecc1348a3:4e4d0cbb5b184a983bdac981')  # anchor: 1 line(s) of WearableSlot.cs, CG_GetStored_d__42.Grabbed
if s.count(_resolve(s, OLD)) != 1: raise SystemExit(f'{N}: the call is not there exactly once')
s = s.replace(_resolve(s, OLD), f'StartCoroutine(DelayAndOpenBag(component)); {TAG}: x0 at the call is junk (the iterator ignores this)')
write(P, s)
print(f'{N}: WearableSlot.Grabbed starts DelayAndOpenBag')
