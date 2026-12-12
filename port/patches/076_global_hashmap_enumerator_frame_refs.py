"""Inlined NativeHashMap enumerators: MoveNextSearch's ref/out arguments were stack addresses (see REPAIRS.md #076).

IL2CPP inlined NativeHashMap<K,V>.Enumerator.MoveNext (HashMapHelper<K>.Enumerator) into the caller, keeping the
enumerator in the frame; the out-of-line HashMapHelper.MoveNextSearch(ref bucketIndex, ref nextIndex, out index) got
the addresses of its fields: `ref *(int*)(__frame() | 0xC)` = m_BucketIndex (+12), `out *(int*)(__frame() | 8)` =
m_Index (+8) (Unity.Collections HashMapHelper.Enumerator: m_Data +0, m_Index +8, m_BucketIndex +12, m_NextIndex +16;
the call already names m_NextIndex of the same enumerator). ProjectileCbHitSend.Distribute threw on every frame with
hits pending. RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

PAT = re.compile(r'MoveNextSearch\(ref \*\(int\*\)\(__Rewind\.Opaque<long>\("__frame\(\)"\) \| 0xCL\), '
                 r'ref (?P<e>[A-Za-z0-9_]+)\.m_Enumerator\.m_NextIndex, '
                 r'out \*\(int\*\)\(__Rewind\.Opaque<long>\("__frame\(\)"\) \| 8L\)\)')
n = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'MoveNextSearch(ref *(int*)' not in s: continue
    t, k = PAT.subn(lambda m: f'MoveNextSearch(ref {m["e"]}.m_Enumerator.m_BucketIndex, ref {m["e"]}.m_Enumerator.m_NextIndex, '
                              f'out {m["e"]}.m_Enumerator.m_Index) /* REPAIRED (port/REPAIRS.md #076) */', s)
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(t); n += k; files += 1
print(f'076: inlined hash-map enumerator MoveNextSearch frame refs {n} in {files} files')
