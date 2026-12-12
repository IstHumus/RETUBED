"""LinkedObjectMenuField_FloatIntArray: the value suffix, the linked object's update call and the slider count (see
port/REPAIRS.md #281). RUNTIME.

The slider fields of a gun's linked-object menu (wrist / attached menus: float and int array settings).
1. OnSliderIndexChanged (0x4D5C9E4), re-lifted. Per branch (IntArrayData +0x58, FloatArrayData +0x50):
   Index setter inlined (store +0x20, invoke OnValueChanged +0x18 when it changes); ValueLabels (+0x30)[newIndex] when
   in range (`b.le` / `b.ls` bounds check), else the value text: Int32.ToString(CurrentCulture) (0x4D5CB8C) /
   Single.ToString(FormatString +0x40, CurrentCulture) (0x4D5CD5C), concatenated with the unit suffix from
   IMenuLinkableObject.SuffixDict (TryGetValue, default ("", "")): `cmp w0, #1` / `fcmp s0, 1.0; csel x8, sp+0x20,
   sp+0x28, eq` - Value == 1 ? Item1 : Item2 (singular / plural). No data at all -> "N/A". Then (0x4D5CBE0 /
   0x4D5CDB4) _linkedObject (+0x40, raw null check -> return) gets IMenuLinkableObject slot 4 (interface offset + 4,
   0x4D5CE08) = OnDataUpdated(int index) with w1 = _linkedObjectFieldIndex (+0x48). Rewind left the suffix select as
   a frame-address opaque and the interface dispatch as raw table walks / an indirect call, so changing such a
   setting threw.
2. UpdateUI (0x4D5D004): the slider's index count is (_floatData != null ? _floatData : _intData).Values.Length
   (`ldr x8, [x8, #0x28]` - Values of FloatArrayData / IntArrayData; `ldr w8, [x8, #0x18]`), re-read from the field
   after the label is set. Rewind left it as an opaque load (boot_w2b_gun.log line 881).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/LinkedObjectMenuField_FloatIntArray.cs'
if not os.path.exists(path(P)):
    print('281: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #281)'
if _resolve(s, TAG) in s:
    print('281: already applied'); sys.exit(0)

s = replace_method(s, r'private void OnSliderIndexChanged\(int newIndex\)', f'''		private void OnSliderIndexChanged(int newIndex)
		{{
			{TAG}: re-lifted from 0x4D5C9E4 (suffix select, IMenuLinkableObject.OnDataUpdated through the interface)
			(string, string) value = default;
			(string, string) value2 = default;
			IMenuLinkableObject.IntArrayData intData = _intData;
			if (intData != null)
			{{
				IMenuLinkableObject.IntArrayData intArrayData;
				if (intData.Index != newIndex)
				{{
					Action onValueChanged = intData.OnValueChanged;
					intData._index = newIndex;
					if (onValueChanged != null)
					{{
						onValueChanged();
						intArrayData = _intData;
					}}
					else
					{{
						intArrayData = intData;
					}}
				}}
				else
				{{
					intArrayData = intData;
				}}
				string[] valueLabels = intArrayData.ValueLabels;
				if (valueLabels != null && valueLabels.Length > newIndex)
				{{
					_valueLabel.text = valueLabels[newIndex];
				}}
				else
				{{
					if (!IMenuLinkableObject.SuffixDict.TryGetValue(intArrayData.Unit, out value))
					{{
						value = ("", "");
					}}
					TMP_Text valueLabel = _valueLabel;
					string text = _intData.Value.ToString(CultureInfo.CurrentCulture);
					valueLabel.text = text + ((_intData.Value == 1) ? value.Item1 : value.Item2); {TAG}: csel sp+0x20 / sp+0x28 on Value == 1
				}}
			}}
			else
			{{
				IMenuLinkableObject.FloatArrayData floatData = _floatData;
				if (floatData == null)
				{{
					_valueLabel.text = "N/A";
					return;
				}}
				IMenuLinkableObject.FloatArrayData floatArrayData;
				if (floatData.Index != newIndex)
				{{
					Action onValueChanged2 = floatData.OnValueChanged;
					floatData._index = newIndex;
					if (onValueChanged2 != null)
					{{
						onValueChanged2();
						floatArrayData = _floatData;
					}}
					else
					{{
						floatArrayData = floatData;
					}}
				}}
				else
				{{
					floatArrayData = floatData;
				}}
				string[] valueLabels2 = floatArrayData.ValueLabels;
				if (valueLabels2 != null && valueLabels2.Length > newIndex)
				{{
					_valueLabel.text = valueLabels2[newIndex];
				}}
				else
				{{
					if (!IMenuLinkableObject.SuffixDict.TryGetValue(floatArrayData.Unit, out value2))
					{{
						value2 = ("", "");
					}}
					TMP_Text valueLabel2 = _valueLabel;
					float num = _floatData.Value;
					string text2 = num.ToString(_floatData.FormatString, CultureInfo.CurrentCulture);
					valueLabel2.text = text2 + ((_floatData.Value == 1f) ? value2.Item1 : value2.Item2); {TAG}: csel on Value == 1f
				}}
			}}
			IMenuLinkableObject linkedObject = _linkedObject;
			if (linkedObject != null)
			{{
				linkedObject.OnDataUpdated(_linkedObjectFieldIndex); {TAG}: IMenuLinkableObject slot 4, w1 = +0x48
			}}
		}}''')

old = _anchor('A1:375:2:0:112:52b73f6858bb07d5:37b527ec10ff6b953c161995:23ba01f7121ec63161ee5744')  # anchor: 2 line(s) of LinkedObjectMenuField_FloatIntArray.cs, LinkedObjectMenuField_FloatIntArray.UpdateUI
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'281: UpdateUI count x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''			int num2 = ((_floatData != null) ? _floatData.Values.Length : _intData.Values.Length); {TAG}: [[data + 0x28] + 0x18], data re-read (+0x50 / +0x58)
''')
old = _anchor('A1:337:2:0:282:207926e5c35f3ff9:d93fef2d5701987a6859343f:c97aad44fabd4740f7a3f97f')  # anchor: 2 line(s) of LinkedObjectMenuField_FloatIntArray.cs, LinkedObjectMenuField_FloatIntArray.UpdateUI
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'281: UpdateUI note x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), '')
write(P, s)
print('281: LinkedObjectMenuField_FloatIntArray OnSliderIndexChanged / UpdateUI')
