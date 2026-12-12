"""Throwable.OnUpdate: dropping one item from a held multi-grab stack (see port/REPAIRS.md #219). RUNTIME.

0x4C96C60, after the Primary button drops the held item (ForceDrop, doNotScoop.Set(0.1)):
- over a storage: IStorage.CheckForHoveringOverStorage(...) true -> helper 0x4103314 with w0 = 8, x1 = IStorage,
  x2 = hoveringStorage (null-checked), x3 = Storable, w4 = 1, w5 = 0, w6 = 0: IStorage slot 8 is
  Store(Storable storable, bool easeIn, bool ignoreTransform = false, bool isPlayerInput = false) (dump), i.e.
  hoveringStorage.Store(Storable, easeIn: true). Rewind printed it as `__native_0x40F4444(...)`.
- else MultiGrabInstance.CanTransferHands(mainHoldingHand, otherHand (+0x30), x2 not set, multiGrabProfile (+0x48))
  (0x4C96F24) and TransferHands(x0 not set, otherHand, this, multiGrabProfile) (0x4C96F50): CanTransferHands never
  reads its third argument (no read of x2) and TransferHands never reads its first (x0 is overwritten by metadata
  initialization before any use), so the compiler left those registers stale; Rewind made them
  `__Rewind.Reference<Throwable>` / `__Rewind.Opaque<InteractionHand>("__klass()")`. The C# arguments are this
  throwable and mainHoldingHand (as in the other parameters); the callees ignore them.
Every "drop one" from a stack of rounds or similar threw.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/Throwable.cs'
if not os.path.exists(path(P)):
    print('219: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #219)'
if _resolve(s, TAG) in s:
    print('219: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'219: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:2005:2:0:104:7f3da9d8d05b2b2d:aa804c4a659e3e3dcb9b0ddc:223a50ed309613421fb178ca'), f'''					hoveringStorage.Store(Storable, easeIn: true); {TAG}: IStorage slot 8 via helper 0x4103314
''', 'Store')  # anchor: 2 line(s) of Throwable.cs, ColliderIndexPair.OnUpdate
sub(_anchor('A1:2009:4:0:287:40d2977cafac34dc:b42e22935589d66e9cd89f38:7247b0425b63653cfa5559a8'), f'''			if (MultiGrabInstance.CanTransferHands(mainHoldingHand, mainHoldingHand.otherHand, this, multiGrabProfile)) {TAG}: argument 3 unused by the callee
			{{
				MultiGrabInstance.TransferHands(mainHoldingHand, mainHoldingHand.otherHand, this, multiGrabProfile); {TAG}: argument 1 unused by the callee
''', 'transfer hands')  # anchor: 4 line(s) of Throwable.cs, ColliderIndexPair.OnUpdate
write(P, s)
print('219: Throwable.OnUpdate drop-one')
