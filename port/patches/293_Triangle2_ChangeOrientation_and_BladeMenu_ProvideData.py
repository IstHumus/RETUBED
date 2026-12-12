"""Triangle2.ChangeOrientation and BladeMenu_OptionsCategory.ProvideData (see port/REPAIRS.md #293). RUNTIME.

1. Habrador Triangle2.ChangeOrientation (0x4FCFB88): `ldr q0, [x0]; ext v0.16b, v0.16b, v0.16b, #8; str q0, [x0]` -
   swaps the two 8-byte halves of the struct's first 16 bytes, i.e. p1 <-> p2 (MyVector2 = two floats). Rewind
   rebuilt the floats from `__struct_bits` opaques; repaired: the swap.
2. BladeMenu_OptionsCategory.ProvideData (0x4C54820), the options menu's scroll-list cell callback: for
   settingsForMenu[idx] (List<KeyValuePair<string, Setting>>.get_Item 0x6B52358 returns key / value in x0 / x1, read
   three times) it calls SettingsMenuItem.Setup(value.settingType (+0x34), value.name (+0x18), value.key (+0x10))
   (Setup(SettingType settingsType, string label, string settingsKey)). Rewind left the three field loads of the
   pair's value as opaques, so every options-menu cell threw while being filled. Repaired: the fields.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #293)'

P = 'Footlong/Habrador_Computational_Geometry/Triangle2.cs'
if os.path.exists(path(P)):
    s = read(P)
    if _resolve(s, TAG) in s:
        print('293: Triangle2 already applied')
    else:
        s = replace_method(s, r'public void ChangeOrientation\(\)', f'''		public void ChangeOrientation()
		{{
			MyVector2 myVector = p1; {TAG}: ext v0.16b, v0.16b, v0.16b, #8 - p1 <-> p2
			p1 = p2;
			p2 = myVector;
		}}''')
        write(P, s)
        print('293: Triangle2.ChangeOrientation swap')
else:
    print(f'293: {P} not in this tree')

P = 'Footlong/BladeMenu_OptionsCategory.cs'
if os.path.exists(path(P)):
    s = read(P)
    if _resolve(s, TAG) in s:
        print('293: BladeMenu_OptionsCategory already applied')
    else:
        old = _anchor('A1:48:9:0:839:7bdf11101937931d:46bced158744d9dc14c1e258:f48ea0144d8baf10a4d681d6')  # anchor: 9 line(s) of BladeMenu_OptionsCategory.cs, BladeMenu_OptionsCategory.ProvideData
        if s.count(_resolve(s, old)) != 1: raise SystemExit(f'293: ProvideData x{s.count(_resolve(s, old))}')
        s = s.replace(_resolve(s, old), f'''		SettingsMenuItem component = transform.gameObject.GetComponent<SettingsMenuItem>();
		KeyValuePair<string, SettingsSO.Setting> keyValuePair = settingsForMenu[idx];
		SettingsSO.Setting.SettingType settingsType = keyValuePair.Value.settingType; {TAG}: value + 0x34
		KeyValuePair<string, SettingsSO.Setting> keyValuePair2 = settingsForMenu[idx];
		string label = keyValuePair2.Value.name; {TAG}: value + 0x18
		KeyValuePair<string, SettingsSO.Setting> keyValuePair3 = settingsForMenu[idx];
		component.Setup(settingsType, label, keyValuePair3.Value.key); {TAG}: value + 0x10
''')
        write(P, s)
        print('293: BladeMenu_OptionsCategory.ProvideData setting fields')
else:
    print(f'293: {P} not in this tree')
