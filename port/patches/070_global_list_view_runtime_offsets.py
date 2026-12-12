"""PortRaw: the List<T> mirror -> a view at the RUNTIME field offsets (see port/REPAIRS.md #070). A RUNTIME fix.

#028 viewed a List<T> through a lookalike class `ListRaw<T> { T[] _items; int _size; int _version; object _syncRoot; }`
(Unsafe.As<ListRaw<T>>(list)) for the recovered code's inlined List.Add/Insert/Clear (`Of(list)._version++;
Of(list)._size = count + 1; ...`, 355 uses in 39 files). The declarations are identical, but Mono does not lay the two
classes out alike: in the player List<T> has its references first (_items, _syncRoot, _size, _version) while the
mirror kept declaration order, so `_size`/`_version` writes through the mirror landed in the list's `_syncRoot`
reference. Found by the first player runs: Unity's unused-asset sweep (mono_unity_liveness_calculation_from_root,
thread "AssetGarbageCollectorHelper") followed a List whose _syncRoot held 0x00000001_00000000 (_size 0, _version 1)
and crashed; Boehm's conservative GC had tolerated it. Struct mirrors are unaffected (sequential on both sides).

`Of(list)` now returns a ListView<T> whose `_items`, `_size`, `_version` are ref properties at the offsets the runtime
actually uses (UnsafeUtility.GetFieldOffset on List<T>'s own fields, relative to the first field of a probe class, so
the object-header size cancels). Call sites compile unchanged. Applied to every generated PortRaw.cs.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

MARK = 'ListView<T>'
OLD_CLASS = re.compile(r'(?m)^(?P<i>[ \t]*)// BCL collections \(Unity\'s Mono corlib field lists.*?\n(?P=i)public sealed class ListRaw<T>\n(?P=i)\{\n(?:(?P=i)\t[^\n]*\n)*?(?P=i)\}\n', re.S)
OLD_OF = re.compile(r'(?m)^(?P<i>[ \t]*)public static ListRaw<T> Of<T>\(System\.Collections\.Generic\.List<T> x\) => Unsafe\.As<ListRaw<T>>\(x\);\n')

NEW_CLASS = '''{i}// BCL collections (Unity's Mono corlib field lists, read from MonoBleedingEdge/lib/mono/4.5). The STRUCT mirrors
{i}// below match (sequential on both sides). List<T> is a class and Mono lays it out its own way (references first), so
{i}// it is NOT mirrored by a lookalike class (port/REPAIRS.md #070: that wrote _size/_version over _syncRoot): ListView
{i}// gives refs at the offsets the runtime uses.
{i}public readonly struct ListView<T>
{i}{{
{i}\tprivate readonly System.Collections.Generic.List<T> _list;
{i}\tpublic ListView(System.Collections.Generic.List<T> list) {{ _list = list; }}
{i}\tpublic ref T[] _items => ref FieldRef<T[]>(_list, ListOffsets<T>.Items);
{i}\tpublic ref int _size => ref FieldRef<int>(_list, ListOffsets<T>.Size);
{i}\tpublic ref int _version => ref FieldRef<int>(_list, ListOffsets<T>.Version);
{i}}}

{i}private static class ListOffsets<T>
{i}{{
{i}\tpublic static readonly int Items = Offset("_items"), Size = Offset("_size"), Version = Offset("_version");
{i}\tprivate static int Offset(string name)
{i}\t{{
{i}\t\tvar f = typeof(System.Collections.Generic.List<T>).GetField(name, System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
{i}\t\tif (f == null) throw new System.MissingFieldException("List`1", name);
{i}\t\treturn UnsafeUtility.GetFieldOffset(f) - ProbeOffset;
{i}\t}}
{i}}}

{i}// The first field of a class sits right after the object header: offsets are taken relative to it.
{i}private sealed class Probe {{ public byte first; }}

{i}private static readonly int ProbeOffset = UnsafeUtility.GetFieldOffset(typeof(Probe).GetField("first"));

{i}private static ref TField FieldRef<TField>(object o, int offsetFromFirstField)
{i}{{
{i}\treturn ref Unsafe.As<byte, TField>(ref Unsafe.AddByteOffset(ref Unsafe.As<Probe>(o).first, (System.IntPtr)offsetFromFirstField));
{i}}}
'''
n = 0
for f in glob.glob(os.path.join(SRC, '**', 'PortCompat', 'PortRaw.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if MARK in s: continue
    m = OLD_CLASS.search(s)
    if not m: raise SystemExit('070: ListRaw class not found in ' + f)
    s = s[:m.start()] + NEW_CLASS.format(i=m['i']) + s[m.end():]
    s, k = OLD_OF.subn(lambda m: f"{m['i']}public static ListView<T> Of<T>(System.Collections.Generic.List<T> x) => new ListView<T>(x);\n", s)
    if k != 1: raise SystemExit('070: Of(List<T>) not found in ' + f)
    open(f, 'w', encoding='utf-8', newline='').write(s); n += 1
print(f'070: List<T> view at runtime offsets in {n} PortRaw.cs files')
