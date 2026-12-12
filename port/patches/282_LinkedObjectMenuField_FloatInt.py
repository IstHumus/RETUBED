"""LinkedObjectMenuField_FloatInt: the value suffix and the linked object's update call (see port/REPAIRS.md #282).
RUNTIME.

The single-value slider fields of a gun's linked-object menu. Fields: _valueLabel +0x28, _linkedObject +0x38,
_linkedObjectFieldIndex +0x40, _floatData +0x48, _intData +0x50.
- Unit suffix, all three methods: SuffixDict.TryGetValue(Unit, out (string, string)) (default ("", "")), then
  `cmp w8, #1` / `fcmp s1, 1.0` on the data's _value (+0x20) and `csel x8, Item1, Item2, eq` (OnSliderValueChanged
  0x4D5B9D4, OnSliderIndexChanged 0x4D5BC9C / 0x4D5BDF4, UpdateLabel 0x4D5C074 / 0x4D5C144): Value == 1 ? Item1 :
  Item2 (singular / plural). Rewind left the select as frame-address opaques.
- OnSliderIndexChanged (0x4D5BB24), re-lifted: int: Value = max(Increment, 1) * newIndex (`csinc w8, w8, wzr, gt`;
  set_Value 0x4D5BEC8); float: Increment (+0x30) <= 0 -> return, else Value = Increment * newIndex; label = value
  text + suffix; then _linkedObject (raw null check -> return) gets IMenuLinkableObject slot 4 (interface offset + 4,
  0x4D5BE60) = OnDataUpdated(_linkedObjectFieldIndex). No data -> "N/A". Rewind left the interface dispatch as raw
  table walks and an indirect call. Moving one of these sliders threw.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/LinkedObjectMenuField_FloatInt.cs'
if not os.path.exists(path(P)):
    print('282: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #282)'
if _resolve(s, TAG) in s:
    print('282: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'282: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


# OnSliderValueChanged
sub(_anchor('A1:104:2:1:187:56769a4fd30bfebb:f4c925010f6bfbdc766c89b1:9e02fa2fbc969dce203be9b5'), f'''				string text = floatData2.Value.ToString(formatString, CultureInfo.CurrentCulture) + ((_floatData.Value == 1f) ? value.Item1 : value.Item2); {TAG}: csel Item1 / Item2 on Value == 1f
''', 'value changed suffix')  # anchor: 2 line(s) of LinkedObjectMenuField_FloatInt.cs, LinkedObjectMenuField_FloatInt.OnSliderValueChanged
sub(_anchor('A1:84:2:0:177:91f9f7dadf73a7ac:48340132f9e8c66aa18a2ab5:dce56f14d4406eb57cad2cb8'), '', 'value changed note')  # anchor: 2 line(s) of LinkedObjectMenuField_FloatInt.cs, LinkedObjectMenuField_FloatInt.OnSliderValueChanged

# OnSliderIndexChanged
s = replace_method(s, r'private void OnSliderIndexChanged\(int newIndex\)', f'''		private void OnSliderIndexChanged(int newIndex)
		{{
			{TAG}: re-lifted from 0x4D5BB24 (suffix select, IMenuLinkableObject.OnDataUpdated through the interface)
			(string, string) value = default;
			(string, string) value2 = default;
			IMenuLinkableObject.IntData intData = _intData;
			if (intData != null)
			{{
				int increment = intData.Increment;
				intData.Value = ((1 >= increment) ? 1 : increment) * newIndex;
				if (!IMenuLinkableObject.SuffixDict.TryGetValue(_intData.Unit, out value))
				{{
					value = ("", "");
				}}
				TMP_Text valueLabel = _valueLabel;
				valueLabel.text = _intData.Value.ToString(CultureInfo.CurrentCulture) + ((_intData.Value == 1) ? value.Item1 : value.Item2);
			}}
			else
			{{
				IMenuLinkableObject.FloatData floatData = _floatData;
				if (floatData == null)
				{{
					_valueLabel.text = "N/A";
					return;
				}}
				float increment2 = floatData.Increment;
				if (!(0f < increment2))
				{{
					return;
				}}
				floatData.Value = increment2 * (float)newIndex;
				if (!IMenuLinkableObject.SuffixDict.TryGetValue(_floatData.Unit, out value2))
				{{
					value2 = ("", "");
				}}
				IMenuLinkableObject.FloatData floatData2 = _floatData;
				TMP_Text valueLabel2 = _valueLabel;
				string formatString = floatData2.FormatString;
				valueLabel2.text = floatData2.Value.ToString(formatString, CultureInfo.CurrentCulture) + ((_floatData.Value == 1f) ? value2.Item1 : value2.Item2);
			}}
			IMenuLinkableObject linkedObject = _linkedObject;
			if (linkedObject != null)
			{{
				linkedObject.OnDataUpdated(_linkedObjectFieldIndex); {TAG}: IMenuLinkableObject slot 4, w1 = +0x40
			}}
		}}''')

# UpdateLabel
sub(_anchor('A1:266:4:0:65:327bd61e98e99204:f12fe9c121e67377ed823b15:f7e1e37a4b3aae0a9af288f4'), f'''			TMP_Text valueLabel;
			string text2;
			string suffix; {TAG}
			if (intData != null)
''', 'UpdateLabel suffix decl')  # anchor: 4 line(s) of LinkedObjectMenuField_FloatInt.cs, LinkedObjectMenuField_FloatInt.UpdateLabel
sub(_anchor('A1:276:2:0:114:a7d143f3d4353d00:14e70e62dc927ef70e7d448e:7f23ea63b607782b9ab72fc7'), f'''				suffix = ((_intData.Value == 1) ? value.Item1 : value.Item2); {TAG}: csel on _value == 1 (0x4D5C074)
''', 'UpdateLabel int suffix')  # anchor: 2 line(s) of LinkedObjectMenuField_FloatInt.cs, LinkedObjectMenuField_FloatInt.UpdateLabel
sub(_anchor('A1:296:2:0:117:93efef1e8cdc6317:835cbf51e8a0ff595576e3e9:32b02d92853731ac7ffa4c14'), f'''				suffix = ((_floatData.Value == 1f) ? value2.Item1 : value2.Item2); {TAG}: csel on _value == 1f (0x4D5C144)
''', 'UpdateLabel float suffix')  # anchor: 2 line(s) of LinkedObjectMenuField_FloatInt.cs, LinkedObjectMenuField_FloatInt.UpdateLabel
sub(_anchor('A1:299:2:0:66:a4bb558fc07dc642:8e1a7ecf3b57e4236a9643c1:ab09f1d5e38d33885e2d8847'), f'''			string text4 = text2 + suffix; {TAG}
''', 'UpdateLabel concat')  # anchor: 2 line(s) of LinkedObjectMenuField_FloatInt.cs, LinkedObjectMenuField_FloatInt.UpdateLabel
sub(_anchor('A1:262:2:0:212:3f2fd7d692c906a7:57c2b8c407a288f1e56b4132:8e2652830b71d06ed3b9a2b2'), '', 'UpdateLabel note')  # anchor: 2 line(s) of LinkedObjectMenuField_FloatInt.cs, LinkedObjectMenuField_FloatInt.UpdateLabel
write(P, s)
print('282: LinkedObjectMenuField_FloatInt suffixes, OnSliderIndexChanged')
