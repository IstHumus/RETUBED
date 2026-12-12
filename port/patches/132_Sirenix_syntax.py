"""Sirenix (Odin, recovered from the game): BinaryDataReader's pinned copy (see port/REPAIRS.md #132). RUNTIME. After 099.

BinaryDataReader.ReadPrimitiveArray<T>, little-endian fast path: the bytes at buffer[bufferIndex] are copied into the
pinned array, then the handle is freed (`__native_0x4121E74` = GCHandle.Free). The source pointer is a `fixed` block
over the buffer, which Rewind printed in its lowered form (a conditional ref to buffer[0]) plus byte-ref arithmetic;
sanitize.py makes that arithmetic parse (so the compiler-guided patches before 099 see Sirenix), and this patch puts
the `fixed` back: without it the buffer is not pinned during the copy.
(The other parse-level shape, DictionaryIterator.GetEnumerator's `Unsafe.As(ref this)` -> `return this`, is in sanitize.)
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #132)'
if not os.path.isdir(os.path.join(SRC, 'Sirenix.Serialization')):
    print('132: no Sirenix in the tree'); sys.exit(0)

P = os.path.join('Sirenix.Serialization', 'Sirenix', 'Serialization', 'BinaryDataReader.cs')
s = read(P)
if _resolve(s, TAG) in s:
    print('132: already applied'); sys.exit(0)
old = _anchor('A1:625:5:0:444:f623191a6981f3e8:7a46d385d493b7babab978a7:7a46d385d493b7babab978a7')  # anchor: 5 line(s) of BinaryDataReader.cs, Struct256Bit.ReadPrimitiveArray
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'132: ReadPrimitiveArray copy x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''									{TAG}: copy from the pinned buffer at bufferIndex, then free the handle
									IntPtr to = gCHandle2.AddrOfPinnedObject();
									fixed (byte* fromBase = array7)
									{{
										UnsafeUtilities.MemoryCopy(fromBase + bufferIndex, (void*)to, num17);
									}}
									gCHandle2.Free();''')
write(P, s)
print('132: BinaryDataReader.ReadPrimitiveArray pinned copy restored')
