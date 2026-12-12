"""Attachment: the screw-on dead zone and the snap-to-mount rotation (see port/REPAIRS.md #244). RUNTIME.

1. ThreadingDeadzoneTurns (0x4C98468): `ldr s0, [x0, #0xD8]; fcmp s0, #0; cset w8, eq; ldr s0, [0x19AD900 + w8*4]` -
   _mountState.ThreadedTurns (+0xA0 + 0x38) == 0 ? 0.2f : 0.05f (table 0x19AD900 = { 0.05f, 0.2f }, as in #236).
   Attachment.Update (0x4C998C4) inlines it twice: 0x4C9A7F0..0x4C9A7FC on the current ThreadedTurns and
   0x4C9A9D8..0x4C9A9E8 on the clamped value just stored. Rewind left all three as opaques: screwing a threaded
   attachment (suppressor, threaded optic) on or off threw every frame it was turned.
2. AttachmentAlignPoseMod (0x4C9D490), the hover snap toward a mount (NearLerp > 0, 0x4C9D90C..0x4C9DA84):
   q5 = q4 * Inverse(...) (0x4C9E734, kept in s12/[sp+0x90]/s8/s9), then `bl 0x4C9E6F8` with a = *rotation
   ([x19]), b = q5, and the stack argument t = fsqrt(_hovering.NearLerp) (0x4C9DA0C, unclamped; the position lerp
   uses the clamped value). 0x4C9E6F8 (v200584; Rewind's source names it by the v200551 address 0x4C8CBE4, see
   000_build_map.v200584.tsv) packs a and b on the stack and calls QuaternionScripting::Lerp (0x9A1B424) - i.e.
   Quaternion.Lerp(a, b, t). The result is stored to *rotation. Rewind lost b and t and the result: an attachment
   hovered near a mount threw every frame instead of easing onto it. Repaired: rotation = Quaternion.Lerp(rotation,
   quaternion5, Mathf.Sqrt(nearLerp2)) (single-precision sqrt; Mathf.Sqrt's double sqrt rounds to the same float).

v200596: the code is the same; the constant table moved (0x19B08E0, still { 0.05f, 0.2f }: read from that build's
libil2cpp.so) and data addresses are not renumbered by 000, so every site is found by shape, not by text: the table
address, temporaries (t79 / t93) and local names are matched by pattern.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/Attachment.cs'
if not os.path.exists(path(P)):
    print('244: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #244)'
if TAG in s:
    print('244: already applied'); sys.exit(0)

NOTE_LOAD = r'__Rewind\.Note\("\d+ part\(s\) of this method were not recovered: load: address without a typed base"\);\n'
TABLE = r'__Rewind\.Opaque<int>\("__load4\(\(\(conv\.u8\(\((?:t\d+|this\._mountState\.ThreadedTurns) == 0f\)\) << 2\) \+ \d+L\)\)"\)'


def sub(rx, new, what):
    """Replace the one match of rx (new: a function of the match)."""
    global s
    ms = list(re.finditer(rx, s))
    if len(ms) != 1: raise SystemExit(f'244: {what} x{len(ms)}')
    m = ms[0]
    s = s[:m.start()] + new(m) + s[m.end():]


# 1. ThreadingDeadzoneTurns: the getter, then its two inlined copies in Update
sub(r'(?m)(private float ThreadingDeadzoneTurns\n\t\t\{\n\t\t\tget\n\t\t\t\{\n)(\t\t\t\t)' + NOTE_LOAD
    + r'\t\t\t\treturn BitConverter\.Int32BitsToSingle\(' + TABLE + r'\);\n',
    lambda m: f'{m.group(1)}{m.group(2)}return (_mountState.ThreadedTurns == 0f) ? 0.2f : 0.05f; {TAG}: table '
              f'{{0.05f, 0.2f}}[ThreadedTurns == 0] (0x19AD900 on v200584)\n', 'ThreadingDeadzoneTurns')
sub(r'(?m)^(\t+)float (\w+) = _mountState\.ThreadedTurns;\n\1int (\w+) = ' + TABLE + r';\n',
    lambda m: f'{m.group(1)}float {m.group(2)} = _mountState.ThreadedTurns;\n{m.group(1)}int {m.group(3)} = '
              f'BitConverter.SingleToInt32Bits(({m.group(2)} == 0f) ? 0.2f : 0.05f); {TAG}: ThreadingDeadzoneTurns inlined\n',
    'Update dead zone 1')
sub(r'(?m)^(\t+)_mountState\.ThreadedTurns = (\w+);\n\1int (\w+) = ' + TABLE + r';\n',
    lambda m: f'{m.group(1)}_mountState.ThreadedTurns = {m.group(2)};\n{m.group(1)}int {m.group(3)} = '
              f'BitConverter.SingleToInt32Bits(({m.group(2)} == 0f) ? 0.2f : 0.05f); {TAG}: ThreadingDeadzoneTurns '
              f'inlined (on the stored value)\n', 'Update dead zone 2')
if re.search(TABLE, s): raise SystemExit('244: a dead-zone table load is left')
# Update's note: its two parts were the two inlined loads
sub(r'(?m)(\n\t\tprivate (?:unsafe )?void Update\(\)\n\t\t\{\n(?:\t\t\t//[^\n]*\n)*)\t\t\t' + NOTE_LOAD.replace(r'\d+', '2'),
    lambda m: m.group(1), 'Update note')

# 2. AttachmentAlignPoseMod: the lost Quaternion.Lerp (0x4C8CBE4 in the patches' numbering, mapped by 000)
ms = list(re.finditer(r'\n\t\tprivate void AttachmentAlignPoseMod\(Interactable interactable, ref Vector3 position, '
                      r'ref Quaternion rotation\)\n\t\t\{\n', s))
if len(ms) != 1: raise SystemExit(f'244: AttachmentAlignPoseMod x{len(ms)}')
a = ms[0].end()
from _lib import _block_end
b = _block_end(s, a - 2)
body = s[a:b]
note = '\t\t\t__Rewind.Note("1 part(s) of this method were not recovered: call to unidentified native function 0x4C8CBE4");\n'
if not body.startswith(note): raise SystemExit('244: align note not found')
q = list(re.finditer(r'(?m)^\t+Quaternion (\w+) = \w+ \* \w+;\n\t+Vector3 \w+ = new Vector3\(\w+, \w+, \w+\);\n'
                     r'\t+Vector3 \w+ = \1 \* \w+;\n\t+float (\w+) = _hovering\.NearLerp;\n', body))
if len(q) != 1: raise SystemExit(f'244: the snap rotation q5 / NearLerp x{len(q)}')
q5, near = q[0].group(1), q[0].group(2)
eff = list(re.finditer(r'(?m)^\t+__Rewind\.Effect\("__native_0x4C8CBE4\(0L, [^\n]*\*rotation\.w[^\n]*"\);\n', body))
if len(eff) != 1 or eff[0].start() < q[0].end(): raise SystemExit(f'244: Lerp effect x{len(eff)}')
body = body[:eff[0].start()] + body[eff[0].end():]
U = r'BitConverter\.Int32BitsToSingle\(__Rewind\.Opaque<int>\("__undefined\(\)"\)\)'
res = list(re.finditer(r'(?m)^(\t+)rotation = new Quaternion\(' + ', '.join([U] * 4) + r'\);\n', body))
if len(res) != 1 or res[0].start() < q[0].end(): raise SystemExit(f'244: Lerp result x{len(res)}')
body = (body[:res[0].start()] + f'{res[0].group(1)}rotation = Quaternion.Lerp(rotation, {q5}, Mathf.Sqrt({near})); {TAG}: '
        f'0x4C9E6F8 (v200584) = QuaternionScripting::Lerp; b = q5, t = fsqrt(NearLerp)\n' + body[res[0].end():])
body = body[len(note):]
if '__Rewind.' in body: raise SystemExit('244: Rewind placeholders left in AttachmentAlignPoseMod')
s = s[:a] + body + s[b:]
write(P, s)
print('244: Attachment threading dead zone, align-pose rotation lerp')
