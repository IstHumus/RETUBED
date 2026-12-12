"""Sirenix.Utilities (Odin Inspector's utility library, recovered from the game): see port/REPAIRS.md #138. RUNTIME.
After 137.

The game runs these Sirenix.Utilities members: GlobalConfig<GlobalSerializationConfig> (Instance / HasInstanceLoaded /
LoadInstanceIfAssetExists, called by the serializer) with GlobalConfigUtility<T>, UnityExtensions.SafeIsUnityNull
(SerializedScriptableObject), ColorExtensions.NormalizeRGB (Footlong), UnityVersion's static constructor and the
attribute constructors. Of those only GlobalConfig.ConfigAttribute had gaps.

* Table 138_sirenix_utilities_bodies.<build>.cs.txt (made by _analysis/tools/make_bodies_bulk.py, applied like #135):
  the classes Sirenix.Utilities shares with Odin Serializer's internal copy of them (TypeExtensions,
  MemberInfoExtensions, EmitUtilities' non-emit paths, ImmutableList, UnsafeUtilities ...), taken from the game-era
  Odin Serializer source (rev ba19025) under the same checks as #135 (unique counterpart by class / name / parameter
  types / generic arity, its literals in the game build's metadata, the recovered skeleton's calls).
* GlobalConfig<T>.ConfigAttribute: the cached attribute, else typeof(T)'s GlobalConfigAttribute, else a new one named
  after the type (Rewind left the static field reads as klass loads).
* LinqExtensions' 24 iterators (Examine, Convert, FilterCast, PrependWith / PrependIf / AppendWith / AppendIf):
  Rewind kept the state machine classes with their bodies mostly opaque (and their finally blocks disposing `this`
  instead of the wrapped enumerator). Re-written as the iterators they compile from. The recovered skeletons give the
  order where it matters: Examine invokes the action before yielding the item, FilterCast yields `(T)obj` for
  `obj is T`, the Append forms drain the source first. Odin Inspector's own API contract (Sirenix docs) for the
  Prepend / Append forms: the condition is evaluated once, when enumeration reaches the insertion point. Not on the
  game's runtime path (neither the game nor the serializer calls them).
* GUILayoutOptions (editor GUI options; the bool overloads store `value ? 1f : 0f`, IL conv.r4 of a bool).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, build_table_path, SRC
from _sirenix_tables import apply_table

TAG = '// REPAIRED (port/REPAIRS.md #138)'
if not os.path.isdir(os.path.join(SRC, 'Sirenix.Utilities')):
    print('138: no Sirenix in the tree'); sys.exit(0)
U = os.path.join('Sirenix.Utilities', 'Sirenix', 'Utilities')

n, nf, removed = apply_table(open(build_table_path('138_sirenix_utilities_bodies', 'cs.txt'), encoding='utf-8').read(),
                             TAG + ': Odin Serializer source (its copy of this utility class), checked against the game build', '138')


def sub(s, old, new, what, count=1):
    if s.count(old) != count: raise SystemExit(f'138: {what} x{s.count(old)}')
    return s.replace(old, new)


# GlobalConfig<T>.ConfigAttribute
P = os.path.join(U, 'GlobalConfig_1.cs'); s = read(P)
m = re.search(r'(?ms)^(?P<i>[ \t]*)public static GlobalConfigAttribute ConfigAttribute\n(?P=i)\{\n.*?\n(?P=i)\}\n', s)
if not m: raise SystemExit('138: GlobalConfig.ConfigAttribute not found')
i = m.group('i')
s = s[:m.start()] + f'''{i}public static GlobalConfigAttribute ConfigAttribute {TAG}
{i}{{
{i}	get
{i}	{{
{i}		if (configAttribute == null)
{i}		{{
{i}			configAttribute = typeof(T).GetCustomAttribute<GlobalConfigAttribute>();
{i}			if (configAttribute == null)
{i}			{{
{i}				configAttribute = new GlobalConfigAttribute(typeof(T).GetNiceName());
{i}			}}
{i}		}}
{i}		return configAttribute;
{i}	}}
{i}}}
''' + s[m.end():]
write(P, s)

# GUILayoutOptions: bool -> float stores
P = os.path.join(U, 'GUILayoutOptions.cs'); s = read(P)
s = sub(s, 'gUILayoutOptionsInstance.value = (float)expand;', f'gUILayoutOptionsInstance.value = expand ? 1f : 0f; {TAG}', 'ExpandX', 2)
s = sub(s, 'this.value = (float)value;', f'this.value = value ? 1f : 0f; {TAG}', 'SetValue(bool)')
write(P, s)

# ArrayUtilities.CreateNewArrayWithAddedElement: null -> a one-element array (SzArrayNew 1, [0] = value); otherwise a
# copy one longer (SzArrayNew Length + 1, element loop bounded by array.Length) with value last ([Length - 1] of the new)
P = os.path.join(U, 'ArrayUtilities.cs'); s = read(P)
s = replace_method(s, r'public unsafe static T\[\] CreateNewArrayWithAddedElement<T>\(T\[\] array, T value\)', f'''		public static T[] CreateNewArrayWithAddedElement<T>(T[] array, T value) {TAG}
		{{
			if (array == null)
			{{
				return new T[1] {{ value }};
			}}
			T[] newArray = new T[array.Length + 1];
			for (int i = 0; i < array.Length; i++)
			{{
				newArray[i] = array[i];
			}}
			newArray[newArray.Length - 1] = value;
			return newArray;
		}}''')
write(P, s)

# LinqExtensions iterators
ITER = {
    'public static IEnumerable<T> Examine<T>(this IEnumerable<T> source, Action<T> action)':
        'foreach (T item in source)\n{\n\taction(item);\n\tyield return item;\n}',
    'public static IEnumerable<T> Convert<T>(this IEnumerable source, Func<object, T> converter)':
        'foreach (object item in source)\n{\n\tyield return converter(item);\n}',
    'public static IEnumerable<T> FilterCast<T>(this IEnumerable source)':
        'foreach (object obj in source)\n{\n\tif (obj is T)\n\t{\n\t\tyield return (T)obj;\n\t}\n}',
}
SRCLOOP = 'foreach (T item in source)\n{\n\tyield return item;\n}'
for kind, val in (('Func<T>', 'prepend()'), ('T', 'prepend')):
    ITER[f'public static IEnumerable<T> PrependWith<T>(this IEnumerable<T> source, {kind} prepend)'] = f'yield return {val};\n' + SRCLOOP
ITER['public static IEnumerable<T> PrependWith<T>(this IEnumerable<T> source, IEnumerable<T> prepend)'] = \
    'foreach (T item in prepend)\n{\n\tyield return item;\n}\n' + SRCLOOP
for ctype, cval in (('bool', 'condition'), ('Func<bool>', 'condition()'), ('Func<IEnumerable<T>, bool>', 'condition(source)')):
    for kind, val in (('Func<T>', 'prepend()'), ('T', 'prepend')):
        ITER[f'public static IEnumerable<T> PrependIf<T>(this IEnumerable<T> source, {ctype} condition, {kind} prepend)'] = \
            f'if ({cval})\n{{\n\tyield return {val};\n}}\n' + SRCLOOP
    ITER[f'public static IEnumerable<T> PrependIf<T>(this IEnumerable<T> source, {ctype} condition, IEnumerable<T> prepend)'] = \
        f'if ({cval})\n{{\n\tforeach (T item in prepend)\n\t{{\n\t\tyield return item;\n\t}}\n}}\n' + SRCLOOP
for kind, val in (('Func<T>', 'append()'), ('T', 'append')):
    ITER[f'public static IEnumerable<T> AppendWith<T>(this IEnumerable<T> source, {kind} append)'] = SRCLOOP + f'\nyield return {val};'
ITER['public static IEnumerable<T> AppendWith<T>(this IEnumerable<T> source, IEnumerable<T> append)'] = \
    SRCLOOP + '\nforeach (T item in append)\n{\n\tyield return item;\n}'
for ctype, cval in (('bool', 'condition'), ('Func<bool>', 'condition()')):
    for kind, val in (('Func<T>', 'append()'), ('T', 'append')):
        ITER[f'public static IEnumerable<T> AppendIf<T>(this IEnumerable<T> source, {ctype} condition, {kind} append)'] = \
            SRCLOOP + f'\nif ({cval})\n{{\n\tyield return {val};\n}}'
    ITER[f'public static IEnumerable<T> AppendIf<T>(this IEnumerable<T> source, {ctype} condition, IEnumerable<T> append)'] = \
        SRCLOOP + f'\nif ({cval})\n{{\n\tforeach (T item in append)\n\t{{\n\t\tyield return item;\n\t}}\n}}'
table = []
for sig, body in ITER.items():
    rx = r'(?m)^[ \t]*' + re.escape(sig) + r'[ \t]*$'
    ind = '\n'.join('\t\t\t' + l if l else l for l in body.split('\n'))
    table.append(f'//== FILE {U.replace(os.sep, "/")}/LinqExtensions.cs\n//== METHOD {rx}\n\t\t{sig}\n\t\t{{\n{ind}\n\t\t}}\n')
k, _, removed2 = apply_table(''.join(table), TAG + ': the iterator', '138')
print(f'138: {n} table bodies in {nf} files ({removed} compiler-generated types dropped); GlobalConfig.ConfigAttribute, '
      f'GUILayoutOptions x3, {k} LinqExtensions iterators ({removed2} state machines dropped)')
