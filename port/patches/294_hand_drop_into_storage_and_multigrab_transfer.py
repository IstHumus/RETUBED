"""InteractionHand.Drop into a hovered storage, MultiGrabInstance hand transfer (see port/REPAIRS.md #294). RUNTIME.

1. InteractionHand.Drop (0x4C8986C), a player letting go of a storable item over a storage (holster, sling, bag,
   quick-belt slot) that accepts it: `hoveringStorage.Store(HoldingStorable, easeIn: true, ignoreTransform: false,
   isPlayerInput: true)` - IStorage slot 8 through the interface-dispatch thunk 0x4103314 (v200551 0x40F4444):
   0x4C89BD0 x2 = [this+0x238] (hoveringStorage, re-read), 0x4C89BE0 w0 = 8, x3 = x21 (= [this+0x160],
   <HoldingStorable>k__BackingField, loaded at 0x4C89928), w4 = 1, w5 = 0, w6 = 1; then the holster sound and haptics.
   Rewind left the call as an effect: dropping an item onto a holster never stored it.
2. MultiGrabInstance.Update (0x4C8D9B0), dropping one item out of a multi-grab with the other hand free:
   CanTransferHands(mainHoldingHand, otherHand, <x2>, profile) (0x4C8DE54) and TransferHands(<x0>, otherHand, throwable,
   profile) (0x4C8DE80). The two arguments Rewind could not name are dead: x2 is whatever the earlier code left there
   (CanTransferHands 0x4C8E698 never reads x2 - its first use is `mov x2, xzr` - and its C# body never uses `item`),
   and x0 still holds the class pointer from the class-init test at 0x4C8DE5C (TransferHands 0x4C8E8E4 overwrites x0
   before reading it; its body never uses `thisHand`). Repaired with the values the C# passes in the matching
   positions (throwable, mainHoldingHand); behavior does not depend on them.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #294)'


def sub(s, old, new, what):
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'294: {what} x{s.count(_resolve(s, old))}')
    return s.replace(_resolve(s, old), new)


P = 'Footlong/Footlong/InteractionHand.cs'
if os.path.exists(path(P)):
    s = read(P)
    if _resolve(s, TAG) in s:
        print('294: InteractionHand already applied')
    else:
        s = sub(s, _anchor('A1:2486:2:0:70:6e627d97cb478c79:d0069ac08142a8f8202fa64b:53c31acfd3b9dbf6ff6939d6'), f'''						storage2.Store(holdingStorable, easeIn: true, ignoreTransform: false, isPlayerInput: true); {TAG}: IStorage slot 8 via 0x4103314, x3 = HoldingStorable, w4 = 1, w5 = 0, w6 = 1
''', 'Drop store')  # anchor: 2 line(s) of InteractionHand.cs, CG_PlayHapticTaps_d__147.Drop
        s = sub(s, _anchor('A1:2441:2:0:157:2cd3fcc625d2436a:99f7f16ae1cfa36623f49344:3e1cb6f8a4b0ffd0778b59a2'), '', 'Drop note')  # anchor: 2 line(s) of InteractionHand.cs, CG_PlayHapticTaps_d__147.Drop
        write(P, s)
        print('294: InteractionHand.Drop store')
else:
    print(f'294: {P} not in this tree')

P = 'Footlong/Footlong/MultiGrabInstance.cs'
if os.path.exists(path(P)):
    s = read(P)
    if _resolve(s, TAG) in s:
        print('294: MultiGrabInstance already applied')
    else:
        s = sub(s, _anchor('A1:449:4:0:247:4f792bd380d2552f:ac57fae4fcdbf04e5bfb1874:471618649ce3053b3630a49d'), f'''						if (CanTransferHands(mainHoldingHand, mainHoldingHand.otherHand, throwable, profile)) {TAG}: x2 (item) is never read by CanTransferHands
						{{
							TransferHands(mainHoldingHand, mainHoldingHand.otherHand, throwable, profile); {TAG}: x0 (thisHand) is never read by TransferHands
''', 'transfer')  # anchor: 4 line(s) of MultiGrabInstance.cs, CG_DelayAndDissolve_d__37.Update
        s = sub(s, _anchor('A1:398:2:0:110:1dbd4f4562223bfe:2c6a71946d45284abf8fcd5b:dfe827c450462b07c2532978'), '', 'MultiGrab note')  # anchor: 2 line(s) of MultiGrabInstance.cs, CG_DelayAndDissolve_d__37.Update
        write(P, s)
        print('294: MultiGrabInstance.Update transfer arguments')
else:
    print(f'294: {P} not in this tree')
