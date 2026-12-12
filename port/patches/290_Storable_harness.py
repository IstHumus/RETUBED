"""Storable: re-storing a harnessed item and splitting a compound (see port/REPAIRS.md #290). RUNTIME.

1. OnUpdate (0x4CC4C9C), an item harnessed to a storage (sling / holster) that is let go:
   - with enableHarnessDelay, during the first second: `foreach (GrabPoint gp in interactable.Root.GrabPoints)`, if
     a grab point is within 0.25 m (sqr <= 0.0625) of the left or the right hand's hover position -> return (wait).
     The foreach's finally is 0x40EA220 (Rewind's source: v200551 0x40DB350): it disposes the enumerator through
     IDisposable (0xA5BB860) and rethrows a pending exception; it runs before the `return` (0x4CC5208 -> 0x4CC4D64) and
     after the loop ends, which continues into the store path (0x4CC5274 -> 0x4CC4DAC). Rewind kept a
     `catch (Exception) {}` and two effects for the finally, so every harnessed item threw here each frame of the
     delay.
   - the store path: `_harnessedTo.Store(this, easeIn: true, ignoreTransform: false, isPlayerInput: false)` - IStorage
     slot 8 through the interface-dispatch thunk 0x4103314 (v200551 0x40F4444) with w4 = 1, w5 = w6 = 0
     (0x4CC4EC4..0x4CC4ED8), between OnBeforeHarnessStored (slot 15) and OnAfterHarnessStored (slot 16). Rewind left
     it as an effect: a let-go harnessed item was never put back into its sling.
2. CompoundSplit (0x4CC53D8): when both parts can be harnessed and neither is the compound root, the part kept
   harnessed is the heavier one: `fcmp s8 (child2 mass), s0 (child mass); csel x8, &component3, &component, gt`
   (0x4CC5624..0x4CC5640), then _harnessedTo.SetHarnessed(...) (IStorage slot 14). Rewind left the select as frame
   addresses. Repaired: (child mass < child2 mass) ? component3 : component (NaN -> component, as `gt`).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/Storable.cs'
if not os.path.exists(path(P)):
    print('290: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #290)'
if _resolve(s, TAG) in s:
    print('290: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'290: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


start = _anchor('A1:803:2:0:87:2a3f6938849a533f:024270a8d1f01c4b5431c726:8e431c15fff29fb16316922d')  # anchor: 2 line(s) of Storable.cs, Storable.OnUpdate
i = s.find(_resolve(s, start))
if i < 0 or s.count(_resolve(s, start)) != 1: raise SystemExit(f'290: grab point loop x{s.count(_resolve(s, start))}')
endmark = _anchor('A1:850:1:5:100:2eef77e1f07f629d:2eef77e1f07f629da50153b4:ccd65c45663f9c22d3d3898d')  # anchor: 1 line(s) of Storable.cs, Storable.OnUpdate
j = s.index(_resolve(s, endmark), i)
j = s.index('\n', j) + 1
s = s[:i] + f'''					foreach (GrabPoint current in interactable.Root.GrabPoints) {TAG}: foreach; the finally (0x40EA220) is IDisposable.Dispose + rethrow
					{{
						Vector3 position3 = current.transform.position;
						float num21 = position3.x - hoverPosition.x;
						float num22 = position3.y - hoverPosition.y;
						float num23 = position3.z - hoverPosition.z;
						float num24 = num23 * num23 + (num21 * num21 + num22 * num22);
						if (num24 <= 0.0625f)
						{{
							return;
						}}
						Vector3 position4 = current.transform.position;
						float num27 = position4.x - hoverPosition2.x;
						float num28 = position4.y - hoverPosition2.y;
						float num29 = position4.z - hoverPosition2.z;
						float num30 = num29 * num29 + (num27 * num27 + num28 * num28);
						if (num30 <= 0.0625f)
						{{
							return;
						}}
					}}
''' + s[j:]
sub(_anchor('A1:860:2:0:83:43ff89afb020c878:1fcff54e7578f821b3bbe6a9:08c9879e11bcd70c26ab77d5'), f'''				_harnessedTo.Store(this, easeIn: true, ignoreTransform: false, isPlayerInput: false); {TAG}: IStorage slot 8 via 0x4103314, w4 = 1, w5 = w6 = 0
''', 'store')  # anchor: 2 line(s) of Storable.cs, Storable.OnUpdate
sub(_anchor('A1:751:2:0:237:9b65390d843e7816:0815aaf7857e80f57877278b:9ce5b88c910d0000dc0b021e'), '', 'OnUpdate note')  # anchor: 2 line(s) of Storable.cs, Storable.OnUpdate
sub(_anchor('A1:946:3:0:199:afd39dfbdce7a5a8:14c50a9c7dd8ecb5265cdee5:7c45e4534901147e0f18f699'), f'''						harnessed = ((baseItemMassGrams2 < baseItemMassGrams) ? component3 : component); {TAG}: csel &component3 (child2), &component (child), gt on child2 mass > child mass
''', 'split select')  # anchor: 3 line(s) of Storable.cs, Storable.CompoundSplit
sub(_anchor('A1:905:2:0:177:e346a652022ea361:f956990d70d6fd13bea58441:5d97b38e8851de80c1159ce7'), '', 'CompoundSplit note')  # anchor: 2 line(s) of Storable.cs, Storable.CompoundSplit
write(P, s)
print('290: Storable OnUpdate re-store, CompoundSplit heavier part')
