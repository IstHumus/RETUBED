"""Footlong one-off repairs, batch 1 (see port/REPAIRS.md #060).

global:
* string -> ReadOnlySpan<char> conversions inlined from the BCL: `ref text.GetRawStringData()` ->
  `ref MemoryMarshal.GetReference(text.AsSpan())`; `s._pointer._value = (nint)Unsafe.AsPointer(ref r); s._length = n;`
  -> `s = MemoryMarshal.CreateReadOnlySpan(ref r, n);` (Span<T>: CreateSpan) - the same span, built through public API.
* awaiter copies whose `_op` line carries a cast (#039 matched only cast-free pairs) -> `a = b;`
files:
* WearableMenuSlot: the explicit interface property `IWearableMenuSlot.Occupied` used without a receiver -> on `this`.
* MagazinePalming: `((QuaternionTweenableVariable)null).Lerp(a, b, t)` - XRI's protected override, inlined; the
  package source: `return Quaternion.Slerp(from, to, t);` -> `Quaternion.Slerp(a, b, t)` (also drops the
  Unity.XR.CoreUtils dependency, CS0012).
* CarouselScrollRect: ScrollRect's protected `m_Velocity` through a ScrollRect-typed qualifier -> public `velocity`.
* RollingBlock: `__Rewind.Reference<FirearmModule>(..).PlaySound(..)` - the module playing its own sound (protected
  FirearmModule.PlaySound, so the receiver is `this`; CS1540).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, read, write

stats = dict(span=0, awaiter=0, files=0)
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); o = s
    if 'GetRawStringData()' in s:
        s, k = re.subn(r'ref ([\w@.]+)\.GetRawStringData\(\)', r'ref System.Runtime.InteropServices.MemoryMarshal.GetReference(\1.AsSpan())', s); stats['span'] += k
    if '._pointer._value = ' in s:
        def span_rep(m):
            v = m['v']
            decl = re.search(r'\b(ReadOnlySpan|Span)<[^>\n]+> ' + re.escape(v) + r'\b', s)
            fn = 'CreateSpan' if decl and decl.group(1) == 'Span' else 'CreateReadOnlySpan'
            stats['span'] += 1
            return f"{m['i']}{v} = System.Runtime.InteropServices.MemoryMarshal.{fn}(ref {m['r']}, {m['n']}); // REPAIRED (port/REPAIRS.md #060)\n"
        s = re.sub(r'(?m)^(?P<i>[ \t]*)(?P<v>[\w@]+)\._pointer\._value = \(nint\)System\.Runtime\.CompilerServices\.Unsafe\.AsPointer\(ref (?P<r>[\w@]+)\);\n[ \t]*(?P=v)\._length = (?P<n>[^;\n]+);\n', span_rep, s)
    s, k = re.subn(r'(?m)^(?P<i>[ \t]*)(?P<a>[\w@]+)\._awaitable = (?P<b>[\w@]+)\._awaitable;\n[ \t]*(?P=a)\._op = (?:\([^()\n]+\))?(?:\(object\))?(?P=b)\._op;\n',
                   r'\g<i>\g<a> = \g<b>;\n', s); stats['awaiter'] += k
    if s != o: open(f, 'w', encoding='utf-8', newline='').write(s)

EDITS = [
    ('Footlong/Footlong/WearableMenuSlot.cs', r'(?<![\w.])(?<!bool )(?:Footlong\.)?IWearableMenuSlot\.Occupied\b(?! =>)', '((Footlong.IWearableMenuSlot)this).Occupied'),
    ('Footlong/Footlong/MagazinePalming.cs', r'\(\(QuaternionTweenableVariable\)null\)\.Lerp\(', 'Quaternion.Slerp('),
    ('Footlong/Footlong/SharedUI/CarouselScrollRect.cs', r'\.m_Velocity\b', '.velocity'),
    ('Footlong/Footlong/FirearmModules/RollingBlock.cs', r'__Rewind\.Reference<FirearmModule>\([^()]*(?:\([^()]*\))?[^()]*\)\.PlaySound\(', 'PlaySound('),
]
for rel, rx, rep in EDITS:
    s = read(rel)
    t, k = re.subn(rx, rep, s)
    if k: write(rel, t); stats['files'] += k
print('060:', stats)
