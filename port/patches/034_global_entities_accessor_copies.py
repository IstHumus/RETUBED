"""Global (see port/REPAIRS.md #034): inlined Entities accessor copies; ref readonly; Bounds.Contains.

* IL2CPP inlined copies of Entities accessor structs as "read every field, call the field-wise constructor":
      byte* p = acc.m_BasePointer; int n = acc.m_Length; int s = acc.m_Stride;
      x = new BufferAccessor<T>(p, n, s, acc.m_InternalCapacity);          -> x = acc;
      BufferHeader* b = buf.m_Buffer;  ... new DynamicBuffer<T>(b, buf.m_InternalCapacity)  -> buf
      ulong* p = m.EnableBit.m_Ptr; int* c = m.m_PtrChunkDisabledCount;
      new EnabledMask(new SafeBitRef(p, m.EnableBit.m_OffsetInBits), c)   -> m
  Those constructors take extra safety handles when ENABLE_UNITY_COLLECTIONS_CHECKS is on (editor, dev players), so
  the copy is the only form that is exact in every build. Folded only when each argument is a local read from the
  same source field in the preceding lines.
* `ref T v = ref r.ValueRO;` -> `ref readonly T v = ...` (ValueRO is a ref readonly property).
* `b.Internal_Contains(in ILSpyHelper_AsRefReadOnly(p))` (inlined Bounds.Contains) -> `b.Contains(p)`.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

stats = dict(buffer_accessor=0, dynamic_buffer=0, enabled_mask=0, ref_readonly=0, contains=0)

def local_src(s, pos, name, field):
    """Is `name` declared in the 12 lines before pos as `<T> name = <X>.<field>;`? Returns X or None."""
    window = s[max(0, s.rfind('\n', 0, max(0, pos - 1500))):pos]
    m = list(re.finditer(r'\b' + re.escape(name) + r' = ([\w.@]+)\.' + re.escape(field) + r';', window))
    return m[-1].group(1) if m else None

for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    def ba(m):
        a, b, c, x = m['a'], m['b'], m['c'], m['x']
        if local_src(s, m.start(), a, 'm_BasePointer') == x and (local_src(s, m.start(), b, 'm_Length') == x or local_src(s, m.start(), b, 'Length') == x) and local_src(s, m.start(), c, 'm_Stride') == x:
            stats['buffer_accessor'] += 1; return x
        return m.group(0)
    s = re.sub(r'new BufferAccessor<[^>\n]+>\((?P<a>\w+), (?P<b>\w+), (?P<c>\w+), (?P<x>[\w.@]+)\.m_InternalCapacity\)', ba, s)
    def db(m):
        if local_src(s, m.start(), m['a'], 'm_Buffer') == m['x']:
            stats['dynamic_buffer'] += 1; return m['x']
        return m.group(0)
    s = re.sub(r'new DynamicBuffer<[^>\n]+>\((?P<a>\w+), (?P<x>[\w.@]+)\.m_InternalCapacity\)', db, s)
    def em(m):
        x = m['x']
        if local_src(s, m.start(), m['p'], 'EnableBit.m_Ptr') == x and local_src(s, m.start(), m['c'], 'm_PtrChunkDisabledCount') == x:
            stats['enabled_mask'] += 1; return x
        return m.group(0)
    s = re.sub(r'new EnabledMask\(new SafeBitRef\((?P<p>\w+), (?P<x>[\w.@]+)\.EnableBit\.m_OffsetInBits\), (?P<c>\w+)\)', em, s)
    s, n = re.subn(r'\bref (?!readonly )([\w.<>]+) (\w+) = ref ([\w.@\[\]]+)\.ValueRO;', r'ref readonly \1 \2 = ref \3.ValueRO;', s); stats['ref_readonly'] += n
    s, n = re.subn(r'\.Internal_Contains\(in ILSpyHelper_AsRefReadOnly\(([^()]*(?:\([^()]*\))?[^()]*)\)\)', r'.Contains(\1)', s); stats['contains'] += n
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print('034:', stats)
