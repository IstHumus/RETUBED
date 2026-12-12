"""VendOS: run-currency add / subtract and the item spawner's "fill" panel (see port/REPAIRS.md #295). RUNTIME.

1. VendOS.AddCurrency (0x4F23930) / SubtractCurrency (0x4F239FC), outside the hub: the new totals are written with
   `b 0x4F21AB0` (VendOS.set_InternalCurrency) with x1 / x2 = the new Currencies and x0 left holding the first return
   register of get_InternalCurrency. x0 is a dead argument: set_InternalCurrency (0x4F21AB0..0x4F21B18) calls the
   static ValidateState and stores x1 / x2 into the static `_sharedInternalCurrency` (`[klass+0xB8]`, 0x4F21B0C) and
   never reads x0. Rewind turned the stale x0 into `__Rewind.Reference<VendOS>(meat | metal << 32)`, so every vendor
   purchase or pickup of run currency threw. Repaired: `InternalCurrency = internalCurrency`.
2. ItemSpawnerFillableInfo.Update (0x4F43640), the "fill with rounds" panel of the item spawner (rescans every
   _scanInterval): after the capacity of a compatible round holder is added, the current load is
   `_currentLoad = Loadable.LoadableRoundHolders[i].RoundHolder.RoundCount() + _currentLoad`: x21 = [this+0x68]
   (Loadable), w22 = [this+0x7C] (_currentLoad), ILoadable slot 2 (get_LoadableRoundHolders) through the inline
   interface-offset search / 0x48DB630, bounds check, `madd x8, x24, x26 (24), x0; ldr x0, [x8, #0x20]` (element.
   RoundHolder at +0), RoundHolder.RoundCount (0x4E9B694), `add w8, w0, w22; str w8, [x19, #0x7C]`
   (0x4F43D18..0x4F43DA0; the length-based branch joins it from 0x4F43C00). Rewind left the interface search and the
   element load as placeholders, so the panel threw on every scan. Repaired in both branches.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #295)'


def sub(s, old, new, what, n=1):
    if s.count(_resolve(s, old)) != n: raise SystemExit(f'295: {what} x{s.count(_resolve(s, old))}')
    return s.replace(_resolve(s, old), new)


P = 'Footlong/Footlong/VendOS/VendOS.cs'
if os.path.exists(path(P)):
    s = read(P)
    if _resolve(s, TAG) in s:
        print('295: VendOS already applied')
    else:
        s = sub(s, _anchor('A1:704:2:0:152:b7e0249b3e67bcb4:b310ab1cab10dc0f39c85a5c:c886580393d61548d00a0c53'), f'''			InternalCurrency = internalCurrency; {TAG}: set_InternalCurrency writes the static _sharedInternalCurrency; x0 is never read
''', 'currency setters', 2)  # anchor: 2 line(s) of VendOS.cs, VendOsSaveData.AddCurrency
        write(P, s)
        print('295: VendOS.AddCurrency / SubtractCurrency')
else:
    print(f'295: {P} not in this tree')

P = 'Footlong/Footlong/VendOS/ItemSpawner/ItemSpawnerFillableInfo.cs'
if os.path.exists(path(P)):
    s = read(P)
    if _resolve(s, TAG) in s:
        print('295: ItemSpawnerFillableInfo already applied')
    else:
        a = _anchor('A1:227:3:0:88:378b8ffcde99c5f3:a89e144ee2980527f856f71a:2cc5a09dcb715e8ef6c13d81')  # anchor: 3 line(s) of ItemSpawnerFillableInfo.cs, ItemSpawnerFillableInfo.Update
        b = _anchor('A1:257:2:0:37:e17c9439cdbe54f1:0ad14bb272a764c3f356ffcd:97fde525e870dc2cf8ef750d')  # anchor: 2 line(s) of ItemSpawnerFillableInfo.cs, ItemSpawnerFillableInfo.Update
        if s.count(_resolve(s, a)) != 1 or s.count(_resolve(s, b)) != 1: raise SystemExit(f'295: fill branch 1 x{s.count(_resolve(s, a))} x{s.count(_resolve(s, b))}')
        i = s.index(_resolve(s, a)); j = s.index(_resolve(s, b))
        if not i < j: raise SystemExit('295: fill branch 1 order')
        s = s[:i] + f'''					currentLoad = _currentLoad;
					_currentLoad = loadable8.LoadableRoundHolders[num8].RoundHolder.RoundCount() + currentLoad; {TAG}: ILoadable slot 2, element +0x20, RoundCount (0x4F43C00 -> 0x4F43D5C)
					continue;
				}}
''' + s[j:]
        a = _anchor('A1:294:3:0:91:f70475282848885b:84aff055a46b49e6a4776c46:7cda49e2dff7a3d4f1be2d7f')  # anchor: 3 line(s) of ItemSpawnerFillableInfo.cs, ItemSpawnerFillableInfo.Update
        b = '''			_checkedRoundHolders.Clear();
'''
        if s.count(_resolve(s, a)) != 1 or s.count(_resolve(s, b)) != 1: raise SystemExit(f'295: fill branch 2 x{s.count(_resolve(s, a))} x{s.count(_resolve(s, b))}')
        i = s.index(_resolve(s, a)); j = s.index(_resolve(s, b))
        if not i < j: raise SystemExit('295: fill branch 2 order')
        s = s[:i] + f'''				int currentLoad2 = _currentLoad;
				_currentLoad = loadable12.LoadableRoundHolders[num8].RoundHolder.RoundCount() + currentLoad2; {TAG}: 0x4F43D18..0x4F43DA0
				continue;
				IL_0341:
				double num37 = num23;
				double num38 = (((b & 1L) != 0L) ? num25 : num37);
				num27 = num38;
				goto IL_03a3;
			}}
''' + s[j:]
        lines = s.split('\n')
        k = [n for n, l in enumerate(lines) if l.startswith(_resolve(l, _anchor('A1:173:1:0:146:6c82ea59168e205f:6c82ea59168e205fd4805ea0:c7b812cc04b4ff125e054756')))]  # anchor: 1 line(s) of ItemSpawnerFillableInfo.cs, ItemSpawnerFillableInfo.Update
        if len(k) != 1: raise SystemExit(f'295: fill note x{len(k)}')
        del lines[k[0]]
        s = '\n'.join(lines)
        write(P, s)
        print('295: ItemSpawnerFillableInfo.Update current load')
else:
    print(f'295: {P} not in this tree')
