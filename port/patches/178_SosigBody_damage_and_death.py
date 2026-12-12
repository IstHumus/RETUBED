"""SosigBody.TookDamage pain scale and SosigBody.Die array stores (see port/REPAIRS.md #178). RUNTIME. After 175 (once
sosigs are complete, the player fights them).

TookDamage (0x500E9A0, 0x500EDB8..0x500EDF0): `ldr w8, [x20, #0x78]` (BodyState) / `cmp w8, #2` / `cset w22, eq`,
then `ldr s0, [0x19AC5B0 + w22*4]` and PainShudder(pain * s0, linkIndex). The two floats at 0x19AC5B0 are 0.2f and
0.05f (read from libil2cpp.so), so the factor is BodyState == Dead (2) ? 0.05f : 0.2f. Rewind left the table load
opaque: every hit on a sosig threw there, before the hands / brain reactions that follow.

Die (0x500F450): `object[] array = new object[2]` (0x48A121C), then before each store IL2CPP's stelem.ref check -
IsInst(value, array->klass->element_class) (0x48A12B0, element class read at [klass+0x40]) and ArrayTypeMismatchException
when it fails. The element type of object[] is System.Object, so the check holds for every non-null value (both
are tested for null first); the CLR repeats it on the C# store itself. Rewind left both IsInst calls opaque, so every
sosig death threw before EventTracker.Track(Kill), the demoralizing event and the brain's last words.

v200596: same code; the pain table moved to 0x19AF5A0 (still {0.2f, 0.05f}, read from that build's libil2cpp.so). Data
addresses are not renumbered by 000, so the TookDamage site is found by shape (any address, any temporary).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/AI/SosigBody.cs'
if not os.path.exists(path(P)):
    print('178: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #178)'
if _resolve(s, TAG) in s:
    print('178: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'178: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


# TookDamage: the opaque load of the pain table. Found by shape, not by text: the table's address (a data address, not
# mapped by 000; 0x19AC5B0 on v200584, 0x19AF5A0 on v200596 - both hold {0.2f, 0.05f}) and the temporaries renumber.
_pain = list(re.finditer(r'(?m)^([ \t]*)(EBodyState (\w+) = BodyState;\n[ \t]*int\? (\w+) = linkIndex;\n[ \t]*)'
                         r'PainShudder\((\w+) \* BitConverter\.Int32BitsToSingle\(__Rewind\.Opaque<int>\("__load4\(\(\('
                         r'conv\.u8\(\(t\d+ == 2\)\) << 2\) \+ \d+L\)\)"\)\), \4\);\n', s))
if len(_pain) != 1: raise SystemExit(f'178: pain table x{len(_pain)}')
_m = _pain[0]
s = (s[:_m.start()] + f'{_m.group(1)}{_m.group(2)}PainShudder({_m.group(5)} * (({_m.group(3)} == EBodyState.Dead) ? 0.05f : '
     f'0.2f), {_m.group(4)}); {TAG}: float[2] {{0.2f, 0.05f}} (0x19AC5B0 on v200584), index BodyState == 2\n'
     + s[_m.end():])
sub(_anchor('A1:1617:2:0:55:495dd786ee9b85de:c481cba8bcc37bfaa6e01cf8:07675329bf783b1df6da1d4c'), f'''					long num = 1L; {TAG}: stelem.ref check against object[] (always true for a non-null value)
''', 'IsInst profile')  # anchor: 2 line(s) of SosigBody.cs, of.Die
sub(_anchor('A1:1633:2:0:58:268992663d23e50a:e93bf8586edbc6c1d7f66c2a:76d3957609a1b6a7cfda82bf'), f'''						long num2 = 1L; {TAG}: stelem.ref check against object[] (always true for a non-null value)
''', 'IsInst source')  # anchor: 2 line(s) of SosigBody.cs, of.Die
write(P, s)
print('178: SosigBody.TookDamage pain factor, SosigBody.Die array stores')
