"""Sirenix (Odin, recovered from the game): the remaining compile errors (see port/REPAIRS.md #133). RUNTIME. After 132.

Each body below is read from the game's machine code (VAs from the dump):
* ColumnGroupAttribute.GetSubGroupAttributes (0x8BDDB70): ColumnSubGroupAttribute's constructor was inlined (base(groupId,
  order) + Size = column.Size); Rewind kept the side effects but printed calls to a constructor that does not exist.
  The first sub-group is (this, groupId, 0f), the others (column, groupId, num) (scvtf w28 = the order).
* SelfValidationResult.Add(ResultItem) (0x8BE3364): growing the 88-byte struct array: new ResultItem[Length * 2]
  (lsl w1, w9, #1), element copy, items = the new array.
* ValueDropdownItem<T>: the generic twin of ValueDropdownItem (0x8BE233C...): Text = text, Value = value;
  GetText / GetValue return the fields; ToString = Text ?? Value?.ToString() ?? "" (WouldBoxToNonNull + constrained call).
* ValueDropdownList<T>.Add(text, value) / Add(value): List.Add(new ValueDropdownItem<T>(text or value.ToString(), value))
  (constrained ToString on value, no null check).
* GarbageFreeIterators.GFIterator(List / HashSet) and GFValueIterator: construct the iterator struct over the
  collection and return it (Rewind printed IL2CPP's fully shared generic type, which no compiler knows).
  Both copies: Sirenix.Utilities and Sirenix.Serialization's internal Sirenix.Serialization.Utilities.
* DerivedDictionaryFormatter<TDictionary, TKey, TValue>: the same shared type, for Dictionary<TKey, TValue> (the
  TDictionary constraint) and IEqualityComparer<TKey>.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #133)'
if not os.path.isdir(os.path.join(SRC, 'Sirenix.Serialization')):
    print('133: no Sirenix in the tree'); sys.exit(0)

A = os.path.join('Sirenix.OdinInspector.Attributes', 'Sirenix', 'OdinInspector')


def sub(s, old, new, what, count=1):
    if s.count(_resolve(s, old)) != count: raise SystemExit(f'133: {what} x{s.count(_resolve(s, old))}')
    return s.replace(_resolve(s, old), new)


# ColumnGroupAttribute
P = os.path.join(A, 'ColumnGroupAttribute.cs'); s = read(P)
s = sub(s, _anchor('A1:79:2:0:130:3f8e3c13a76a434d:a1cbad3deaa718c50c9cfb6b:a1cbad3deaa718c50c9cfb6b'),  # anchor: 2 line(s) of ColumnGroupAttribute.cs, ColumnSubGroupAttribute.GetSubGroupAttributes
        f'''			ColumnSubGroupAttribute columnSubGroupAttribute = new ColumnSubGroupAttribute(this, groupId, 0f); {TAG}: the inlined ctor''',
        'GetSubGroupAttributes first sub-group')
s = sub(s, _anchor('A1:88:2:0:149:b16b8c408cac47bb:cb841f51cd2d0dc5b2f7f515:cb841f51cd2d0dc5b2f7f515'),  # anchor: 2 line(s) of ColumnGroupAttribute.cs, ColumnSubGroupAttribute.GetSubGroupAttributes
        f'''					ColumnSubGroupAttribute columnSubGroupAttribute2 = new ColumnSubGroupAttribute(column, groupId2, num); {TAG}''',
        'GetSubGroupAttributes other sub-groups')
write(P, s)

# SelfValidationResult.Add(ResultItem)
P = os.path.join(A, 'SelfValidationResult.cs'); s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:144:1:2:49:4e29d8757de82fa8:4e29d8757de82fa892d27505:165ef03387065d2ee46f31a1'))), f'''		public ref ResultItem Add(ResultItem item) {TAG}
		{{
			if (items == null)
			{{
				items = new ResultItem[2];
			}}
			if (itemsCount + 1 >= items.Length)
			{{
				ResultItem[] array = new ResultItem[items.Length * 2];
				for (int i = 0; i < items.Length; i++)
				{{
					array[i] = items[i];
				}}
				items = array;
			}}
			items[itemsCount] = item;
			return ref items[itemsCount++];
		}}''')  # anchor: 1 line(s) of SelfValidationResult.cs, ResultItemMetaData.Add
write(P, s)

# ValueDropdownItem<T>
P = os.path.join(A, 'ValueDropdownItem_1.cs'); s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:9:1:2:53:43eb46b4c69e2bee:43eb46b4c69e2bee6212a300:42cefa6e380f801a8a5ac6c5'))), f'''		public ValueDropdownItem(string text, T value) {TAG}
		{{
			Text = text;
			Value = value;
		}}''')  # anchor: 1 line(s) of ValueDropdownItem_1.cs, ValueDropdownItem.ValueDropdownItem
s = replace_method(s, r'string IValueDropdownItem\.GetText\(\)', f'''		string IValueDropdownItem.GetText() {TAG}
		{{
			return Text;
		}}''')
s = replace_method(s, r'object IValueDropdownItem\.GetValue\(\)', f'''		object IValueDropdownItem.GetValue() {TAG}
		{{
			return Value;
		}}''')
s = replace_method(s, r'public (?:unsafe )?override string ToString\(\)', f'''		public override string ToString() {TAG}
		{{
			return Text ?? Value?.ToString() ?? "";
		}}''')
write(P, s)

# ValueDropdownList<T>
P = os.path.join(A, 'ValueDropdownList_1.cs'); s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:8:1:2:44:7d0350600becac37:7d0350600becac3706319f5f:bbe4aae71c3c0ff018d8e523'))), f'''		public void Add(string text, T value) {TAG}
		{{
			Add(new ValueDropdownItem<T>(text, value));
		}}''')  # anchor: 1 line(s) of ValueDropdownList_1.cs, ValueDropdownList.Add
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:44:1:2:31:571f1065f680ddd3:571f1065f680ddd3ffacfd06:65428d3a1c7342554df46241'))), f'''		public void Add(T value) {TAG}
		{{
			Add(new ValueDropdownItem<T>(value.ToString(), value));
		}}''')  # anchor: 1 line(s) of ValueDropdownList_1.cs, ValueDropdownList.Add
write(P, s)

# GarbageFreeIterators (both copies)
for asm, ns in (('Sirenix.Utilities', os.path.join('Sirenix', 'Utilities')),
                ('Sirenix.Serialization', os.path.join('Sirenix', 'Serialization', 'Utilities'))):
    P = os.path.join(asm, ns, 'GarbageFreeIterators.cs'); s = read(P)
    s = replace_method(s, r'public unsafe static ListIterator<T> GFIterator<T>\(this List<T> list\)', f'''		public static ListIterator<T> GFIterator<T>(this List<T> list) {TAG}
		{{
			return new ListIterator<T>(list);
		}}''')
    s = replace_method(s, r'public unsafe static DictionaryValueIterator<T1, T2> GFValueIterator<T1, T2>\(this Dictionary<T1, T2> dictionary\)', f'''		public static DictionaryValueIterator<T1, T2> GFValueIterator<T1, T2>(this Dictionary<T1, T2> dictionary) {TAG}
		{{
			return new DictionaryValueIterator<T1, T2>(dictionary);
		}}''')
    s = replace_method(s, r'public unsafe static HashsetIterator<T> GFIterator<T>\(this HashSet<T> hashset\)', f'''		public static HashsetIterator<T> GFIterator<T>(this HashSet<T> hashset) {TAG}
		{{
			return new HashsetIterator<T>(hashset);
		}}''')
    write(P, s)

# DerivedDictionaryFormatter<TDictionary, TKey, TValue>
P = os.path.join('Sirenix.Serialization', 'Sirenix', 'Serialization', 'DerivedDictionaryFormatter_3.cs'); s = read(P)
SH = 'Unity.IL2CPP.Metadata.__Il2CppFullySharedGenericType'
s = sub(s, f'Dictionary<{SH}, {SH}>', 'Dictionary<TKey, TValue>', 'DerivedDictionaryFormatter Dictionary<shared>', 3)
s = sub(s, f'IEqualityComparer<{SH}>', 'IEqualityComparer<TKey>', 'DerivedDictionaryFormatter comparer<shared>')
write(P, s)
print('133: Sirenix compile errors repaired (Attributes x4 files, iterators x2, DerivedDictionaryFormatter)')
