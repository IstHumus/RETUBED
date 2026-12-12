"""VaultLoadoutLoadPanel.GetLoadoutData: the four placeholder lines of its MoveNext, from the machine code. RUNTIME.

The coroutine lists a saved vault loadout (wearable slots, each slot's root item and attached items) in the item
spawner's vault page. Rewind left placeholders on the path every non-empty slot takes, so the listing threw at the
first slot.

<GetLoadoutData>d__9.MoveNext (0x4F4D698); SavedWearableSlot: +0x10 Slot (ItemWearableDef.Slot), +0x18 State:
  0x4F4D924..0x4F4D964  the slot enum boxed on the stack (klass from slot 0xA3EB508, monitor -1, value [slot+0x10]),
                        Enum.ToString, String.Concat(_, " Slot:"), sb.AppendLine
                        -> sb.AppendLine(savedWearableSlot.Slot.ToString() + " Slot:")
                        Rewind's `enumerator._list = Opaque(__load8(0xA59ADE8))` (line before) is that enum klass load
                        mis-attached to the List enumerator, which is assigned from list.GetEnumerator() before use:
                        dropped.
  0x4F4D990..0x4F4D9A8  root = Objects[0].ItemDef.GetAsset(); `ldr x9, [x0]; cmp x9, [0xA3E2C78]; csel` - an exact
                        class compare: `as ItemDef` (ItemDef is sealed, dump.cs TypeDefIndex 18880)
  0x4F4DAA0..0x4F4DAB8  the same test for each attached item (Objects[i], i >= 1): `is ItemDef`, else skipped
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #310)'
P = 'Footlong/Footlong/VendOS/ItemSpawner/VaultLoadoutLoadPanel.cs'
if not os.path.exists(path(P)):
    print('310: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('310: already applied'); sys.exit(0)


def once(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'310: {what}: expected once, found {s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


once(_anchor('A1:111:2:0:223:34cac70c7e22fcc3:82396530989da1378c043590:82396530989da1378c043590'),  # anchor: 2 line(s) of VaultLoadoutLoadPanel.cs, CG_GetLoadoutData_d__9.MoveNext
     f'''						stringBuilder2.AppendLine(savedWearableSlot.Slot.ToString() + " Slot:"); {TAG}: the slot enum boxed on the stack (0x4F4D924); the enumerator line was its klass load''',
     'slot heading')
once(_anchor('A1:121:1:0:132:5566798bf5a7438c:5566798bf5a7438c9ed74751:5566798bf5a7438c9ed74751'),  # anchor: 1 line(s) of VaultLoadoutLoadPanel.cs, CG_GetLoadoutData_d__9.MoveNext
     f'''							referencableAsset = asset as ItemDef; {TAG}: exact klass compare with ItemDef (sealed), 0x4F4D9A4''',
     'root item type test')
once(_anchor('A1:136:1:0:124:609188e588757b66:609188e588757b660971f508:609188e588757b660971f508'),  # anchor: 1 line(s) of VaultLoadoutLoadPanel.cs, CG_GetLoadoutData_d__9.MoveNext
     f'''								if ((object)asset2 != null && asset2 is ItemDef) {TAG}: 0x4F4DAB4''',
     'attached item type test')
write(P, s)
print('310: VaultLoadoutLoadPanel.GetLoadoutData - slot heading and ItemDef tests')
