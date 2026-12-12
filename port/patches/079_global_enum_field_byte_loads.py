"""Single-byte loads from inside an enum field (see REPAIRS.md #079).

IL2CPP tests one flag bit of a 4-byte [Flags]-style enum by loading the byte that holds it: `(byte)*(obj + field
offset + k) & mask`. Rewind could not express a load from inside a field and left
`__Rewind.Opaque<byte>("__load1(__address(__reference_arithmetic((this + N))))")`, which throws. The byte is
`(byte)((uint)field >> 8k)` (little-endian):
  * CyclicBolt.type (BoltType, offset 0x18): +27 = byte 3 -> bit 28 marks the bolt types driven by a barrel
    (UsesMovingBarrel / UsesCyclingBarrel / ... - 16 sites). SelfLoadingFirearm.Awake threw in
    Breech.CreateChamberPosArray, the firearm never initialized (fire control without a firearm, component
    disabled): no gun could fire.
  * CyclicBolt.recoilType (RecoilOperationType, offset 0x1C): +31 = byte 3 (bit 30 = Short/LongRecoil).
  * ItemRoundDef._properties (TagRoundProperty, offset 0x30): +49 = byte 1 (`& 2` = Blank, 0x200) in the item
    spawner's round list.
Field offsets from the Rewind notes ("offset 0x1B is inside field type of ...") and 4-byte enum alignment.
RUNTIME fix.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

OP = '__Rewind.Opaque<byte>("__load1(__address(__reference_arithmetic(({base} + {n}L))))")'
SITES = [
    (os.path.join('Footlong', 'Footlong', 'FirearmModules', 'CyclicBolt.cs'), 'this', 27, '(byte)((uint)type >> 24)'),
    (os.path.join('Footlong', 'Footlong', 'FirearmModules', 'CyclicBolt.cs'), 'this', 31, '(byte)((uint)recoilType >> 24)'),
    (os.path.join('Footlong', 'BladeMenu_ItemSpawner.cs'), 't76.GetProperty<ItemRoundDef>()', 49,
     '(byte)((uint)current.GetProperty<ItemRoundDef>().Properties >> 8)'),
]
total = 0
for rel, base, n, expr in SITES:
    p = os.path.join(SRC, rel)
    s = open(p, encoding='utf-8').read()
    old = OP.format(base=base, n=n)
    k = s.count(old)
    if k == 0:
        raise SystemExit(f'079: {rel}: no byte load at {base} + {n}')
    s = s.replace(old, f'{expr} /* REPAIRED (port/REPAIRS.md #079) */')
    open(p, 'w', encoding='utf-8', newline='').write(s)
    total += k
print(f'079: byte loads from inside enum fields {total}')
