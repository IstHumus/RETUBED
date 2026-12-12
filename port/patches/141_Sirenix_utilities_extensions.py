"""Sirenix.Utilities: Odin Inspector-only helpers not in the open-source serializer (see port/REPAIRS.md #141). After 140.

Not on the game's runtime path (neither the game nor the serializer calls them); re-lifted from the recovered
skeletons, which keep every check, message, branch and call but left the generic element moves opaque:
* ListExtensions.SetLength x4: argument checks in the machine code's order (list, length >= 0, newElement); the
  `ref IList<T>` forms resize an array in place (Array.Resize, list = the new array) and leave it alone when the length
  already matches; the extension forms refuse arrays; lists grow with default(T) / newElement() through
  ICollection<T>.Add and shrink with RemoveAt(Count - 1).
* LinqExtensions: ToImmutableList (a T[] source is used as is, else ToArray), IsNullOrEmpty, Populate (every index of
  the list's count set through IList<T>.set_Item), AddRange (HashSet: foreach Add; IList: List<T>.AddRange for a
  List<T>, else foreach Add), Sort x2 (List<T>.Sort for a List<T>, else a sorted copy written back by index).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC

TAG = '// REPAIRED (port/REPAIRS.md #141)'
U = os.path.join('Sirenix.Utilities', 'Sirenix', 'Utilities')
if not os.path.isdir(os.path.join(SRC, U)):
    print('141: no Sirenix in the tree'); sys.exit(0)
NEG = 'Length must be larger than or equal to 0.'
ARR = ('Cannot use the SetLength extension method on an array. Use Array.Resize or the '
       'ListUtilities.SetLength(ref IList<T> list, int length) overload.')

P = os.path.join(U, 'ListExtensions.cs'); s = read(P)


def setlength(sig_rx, sig, ref, new_element):
    global s
    checks = ['if (list == null)\n{\n\tthrow new ArgumentNullException("list");\n}',
              f'if (length < 0)\n{{\n\tthrow new ArgumentException("{NEG}");\n}}']
    if new_element:
        checks.append('if (newElement == null)\n{\n\tthrow new ArgumentNullException("newElement");\n}')
    add = 'newElement()' if new_element else 'default(T)'
    if ref:
        arr = ('if (list.GetType().IsArray)\n{\n\tif (list.Count == length)\n\t{\n\t\treturn;\n\t}\n'
               '\tT[] array = (T[])list;\n\tArray.Resize(ref array, length);\n\tlist = array;\n\treturn;\n}')
    else:
        arr = f'if (list.GetType().IsArray)\n{{\n\tthrow new ArgumentException("{ARR}");\n}}'
    body = '\n'.join(checks + [arr, f'while (list.Count < length)\n{{\n\tlist.Add({add});\n}}',
                               'while (list.Count > length)\n{\n\tlist.RemoveAt(list.Count - 1);\n}'])
    ind = '\n'.join('\t\t\t' + l for l in body.split('\n'))
    s = replace_method(s, sig_rx, f'\t\t{sig} {TAG}\n\t\t{{\n{ind}\n\t\t}}')


setlength(r'public static void SetLength<T>\(ref IList<T> list, int length\)',
          'public static void SetLength<T>(ref IList<T> list, int length)', True, False)
setlength(r'public static void SetLength<T>\(ref IList<T> list, int length, Func<T> newElement\)',
          'public static void SetLength<T>(ref IList<T> list, int length, Func<T> newElement)', True, True)
setlength(r'public static void SetLength<T>\(this IList<T> list, int length\)',
          'public static void SetLength<T>(this IList<T> list, int length)', False, False)
setlength(r'public static void SetLength<T>\(this IList<T> list, int length, Func<T> newElement\)',
          'public static void SetLength<T>(this IList<T> list, int length, Func<T> newElement)', False, True)
write(P, s)

# LinqExtensions helpers
P = os.path.join(U, 'LinqExtensions.cs'); s = read(P)
LX = {
    r'public static ImmutableList<T> ToImmutableList<T>\(this IEnumerable<T> source\)':
        ('public static ImmutableList<T> ToImmutableList<T>(this IEnumerable<T> source)',
         'T[] innerList = source as T[];\nif (innerList == null)\n{\n\tinnerList = source.ToArray();\n}\nreturn new ImmutableList<T>(innerList);'),
    r'public static bool IsNullOrEmpty<T>\(this IList<T> list\)':
        ('public static bool IsNullOrEmpty<T>(this IList<T> list)', 'return list == null || list.Count == 0;'),
    r'public unsafe static void Populate<T>\(this IList<T> list, T item\)':
        ('public static void Populate<T>(this IList<T> list, T item)',
         'int count = list.Count;\nfor (int i = 0; i < count; i++)\n{\n\tlist[i] = item;\n}'),
    r'public unsafe static void AddRange<T>\(this HashSet<T> hashSet, IEnumerable<T> range\)':
        ('public static void AddRange<T>(this HashSet<T> hashSet, IEnumerable<T> range)',
         'foreach (T item in range)\n{\n\thashSet.Add(item);\n}'),
    r'public static void AddRange<T>\(this IList<T> list, IEnumerable<T> collection\)':
        ('public static void AddRange<T>(this IList<T> list, IEnumerable<T> collection)',
         'if (list is List<T>)\n{\n\t((List<T>)list).AddRange(collection);\n\treturn;\n}\n'
         'foreach (T item in collection)\n{\n\tlist.Add(item);\n}'),
    r'public static void Sort<T>\(this IList<T> list, Comparison<T> comparison\)':
        ('public static void Sort<T>(this IList<T> list, Comparison<T> comparison)',
         'if (list is List<T>)\n{\n\t((List<T>)list).Sort(comparison);\n\treturn;\n}\n'
         'List<T> sorted = new List<T>(list);\nsorted.Sort(comparison);\nfor (int i = 0; i < list.Count; i++)\n{\n\tlist[i] = sorted[i];\n}'),
    r'public static void Sort<T>\(this IList<T> list\)':
        ('public static void Sort<T>(this IList<T> list)',
         'if (list is List<T>)\n{\n\t((List<T>)list).Sort();\n\treturn;\n}\n'
         'List<T> sorted = new List<T>(list);\nsorted.Sort();\nfor (int i = 0; i < list.Count; i++)\n{\n\tlist[i] = sorted[i];\n}'),
}
for rx, (sig, body) in LX.items():
    ind = '\n'.join('\t\t\t' + l for l in body.split('\n'))
    s = replace_method(s, rx, f'\t\t{sig} {TAG}\n\t\t{{\n{ind}\n\t\t}}')
write(P, s)
print(f'141: ListExtensions.SetLength x4, LinqExtensions x{len(LX)}')
