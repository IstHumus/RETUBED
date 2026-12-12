"""ConfiguR.DoInitialize: the per-tab input enumerator copy and the iterator's fault handler (see port/REPAIRS.md #170).
RUNTIME.

The settings app (VendOS ConfiguR) builds its widgets in the iterator DoInitialize (<DoInitialize>d__32.MoveNext,
0x4F5952C): for each tab it does `foreach (InputData data in _inputs[tab])`. The machine code gets the
List<InputData>.Enumerator into sp+8 (0x4F5987C, List.GetEnumerator), copies its 72 bytes to sp+0x50 and from there to
this+0x50 (<>7__wrap3) - two `bl 0x9D9AF60` memcpy calls of 0x48 bytes at 0x4F5988C / 0x4F598A0. Rewind left the
first copy as `__Rewind.Effect("__Memcpy(...)")` and turned the second into `CG__7__wrap3 = enumerator;` from a local
that is never assigned (lost assignment): the Effect threw on the first tab, so the app never got a single widget.
Repaired: `CG__7__wrap3 = enumerator2;` (the enumerator GetEnumerator returned).

The exception that Effect raised then hit the second gap: the landing pad at 0x4F59EF0 keeps the exception
(__cxa_begin_catch, stored at sp+0x98), calls the fault lambda 0x410F3A8 - `ldr x8,[x0]; ldr x0,[x8];
b 0x4F59480`, i.e. this.System.IDisposable.Dispose() - and rethrows (0x48A13D0). That is the C# compiler's
`fault { Dispose(); }` around an iterator body; Rewind printed it as `__native_0x4100180(...)`, a second
NotSupportedException that replaced the first. Repaired: `((IDisposable)this).Dispose();` before the existing
`throw ex4;`.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/VendOS/ConfiguR/ConfiguR.cs'
if not os.path.exists(path(P)):
    print('170: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #170)'
if _resolve(s, TAG) in s:
    print('170: already applied'); sys.exit(0)

old1 = _anchor('A1:228:3:0:95:825393cb81e02bbf:2f58c68c623162171194d377:672c8c3d305a1038800f725f')  # anchor: 3 line(s) of ConfiguR.cs, CG_DoInitialize_d__32.MoveNext
if s.count(_resolve(s, old1)) != 1: raise SystemExit(f'170: enumerator copy x{s.count(_resolve(s, old1))}')
s = s.replace(_resolve(s, old1), f'''						CG__7__wrap3 = enumerator2; {TAG}: the 72-byte enumerator copy sp+8 -> sp+0x50 -> <>7__wrap3
''')

i = s.find(_resolve(s, _anchor('A1:353:1:0:51:5128ace4b3d1f8b6:5128ace4b3d1f8b69cbc934c:bebeb984e3286c1cf2af560d')))  # anchor: 1 line(s) of ConfiguR.cs, CG_DoInitialize_d__32.MoveNext
if i < 0 or s.count(_resolve(s, _anchor('A1:353:1:21:19:5128ace4b3d1f8b6:5128ace4b3d1f8b69cbc934c:c817caf40e66ce8a3220ae51'))) != 1: raise SystemExit('170: fault handler not found')  # anchor: 1 line(s) of ConfiguR.cs, CG_DoInitialize_d__32.MoveNext
j = s.index('\n', i)
if not s.startswith('\n				throw ex4;', j): raise SystemExit('170: fault handler is not followed by `throw ex4;`')
s = s[:i] + f'				((IDisposable)this).Dispose(); {TAG}: the iterator fault handler (lambda 0x410F3A8 -> Dispose 0x4F59480), then rethrow' + s[j:]
write(P, s)
print('170: ConfiguR.DoInitialize enumerator copy and fault handler')
