"""Iterator fault handlers: Dispose, then rethrow (see port/REPAIRS.md #173). RUNTIME (on the error path). After 170.

The C# compiler wraps an iterator body that holds a try/finally (a foreach) in `fault { this.Dispose(); }`. IL2CPP
emits it as a landing pad that keeps the exception (__cxa_begin_catch, stored on the frame), calls a small fault
lambda with the frame slot that holds `this`, and rethrows (0x48A13D0). Rewind printed the lambda call as
`__Rewind.Effect("__native_0x41.....(__frame(), ...)")` - which throws NotSupportedException and replaces the real
exception - followed by `throw exN;`. Same pattern as ConfiguR.DoInitialize (#170); the other sites in Footlong whose
lambda is this iterator's Dispose:

  ChipR <LoadContents>d__30.MoveNext 0x4F5B544: pad 0x4F5C294, lambda 0x410F3B4 = the body of its Dispose (0x4F5B518:
      state+3 <= 7 and (1 << (state+3)) & 0xE1 -> <>m__Finally1), inlined;
  UploadPanel <DoUpload>d__12.MoveNext 0x4F5CCD0: outer pad 0x4F5D7C4, lambda 0x410F804 -> b 0x4F5CB9C (its Dispose);
  VaultItemLoadPanel <GetItemData>d__18.MoveNext 0x4F49918: pad 0x4F4A64C, lambda 0x410F314 = its Dispose body
      (0x4F498FC: state == 3 || state == -3 -> <>m__Finally1), inlined;
  CertificationCategoryPanelCategory <ShowChildren>d__21.MoveNext 0x4F66090: pad 0x4F6633C, lambda 0x410F830 ->
      b 0x4F65FE4 (its Dispose).

These run only when something in the iterator body throws, but then the port reported a NotSupportedException about
`__native_...` instead of the real error and skipped the Dispose (the enumerators of the foreach were never released).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

SITES = [  # file, the native address Rewind printed, MoveNext VA, fault lambda -> Dispose
    ('Footlong/Footlong/VendOS/ChipR/ChipR.cs', '0x4100570', '0x4F5B544', '0x410F3B4 = Dispose 0x4F5B518 inlined'),
    ('Footlong/Footlong/VendOS/ChipR/UploadPanel.cs', '0x41005A4', '0x4F5CCD0', '0x410F804 -> Dispose 0x4F5CB9C'),
    ('Footlong/Footlong/VendOS/ItemSpawner/VaultItemLoadPanel.cs', '0x41000EC', '0x4F49918', '0x410F314 = Dispose 0x4F498FC inlined'),
    ('Footlong/Footlong/StructuredLearning/CategoryPanel/CertificationCategoryPanelCategory.cs', '0x41005D0', '0x4F66090', '0x410F830 -> Dispose 0x4F65FE4'),
]
TAG = '// REPAIRED (port/REPAIRS.md #173)'
if not os.path.exists(path(SITES[0][0])):
    print('173: Footlong not in this tree'); sys.exit(0)
done = 0
for rel, native, movenext, fault in SITES:
    s = read(rel)
    if TAG in s:
        continue
    head = f'				__Rewind.Effect("__native_{native}(__frame(), '
    if s.count(head) != 1: raise SystemExit(f'173: {rel}: fault handler x{s.count(head)}')
    i = s.index(head)
    j = s.index('\n', i)
    if not s.startswith('\n				throw ex3;', j): raise SystemExit(f'173: {rel}: fault handler is not followed by `throw ex3;`')
    s = s[:i] + f'				((IDisposable)this).Dispose(); {TAG}: iterator fault handler of MoveNext {movenext} (lambda {fault}), then rethrow' + s[j:]
    write(rel, s)
    done += 1
print(f'173: iterator fault handlers: {done} applied, {len(SITES) - done} already')
