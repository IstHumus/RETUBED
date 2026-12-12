"""StripperClip.FixedUpdate: the round collider's z size moves back to its original size by 0.0025 per physics step
(see port/REPAIRS.md #232). RUNTIME.

0x4EA3658: s13 = _roundColliderOriginalZSize (+0x1DC), s11 = _roundCollider.size.z. At 0x4EA3728..0x4EA3758:
`fsub s0, s13, s11; fcmp s0, #0.0; cset w8, lt; ldr s2, [0x19AD0B8 + w8*4]` picks the step from a two-entry float
table, 0x19AD0B8 = { 0.0025f (0x3B23D70A), -0.0025f (0xBB23D70A) }: +0.0025 when original - size.z >= 0, -0.0025 when
it is < 0 (or NaN: `lt` is true for an unordered compare, as is Rewind's `!(0f <= x)`). Then
`fcsel s12, size.z + step, original, hi` against the threshold 0.0025f (0x19AE868) - Mathf.MoveTowards(size.z,
original, 0.0025f). Rewind left the table load as an opaque, which threw on every FixedUpdate of every stripper clip
whose collider was not at its original size (62,644 times in boot_w1_stilts.log). Repaired: the step selected by the
same comparison.

The rest was checked: the guard (_roundCollider != null, enabled, size.z != original), set_size(x, y, new z), and
center.z = _roundColliderOriginalZCenter (+0x1E0) + (new z - original) * 0.5 with center x / y kept. No other defect.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/StripperClip.cs'
if not os.path.exists(path(P)):
    print('232: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #232)'
if TAG in s:
    print('232: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(old) != 1: raise SystemExit(f'232: {what} x{s.count(old)}')
    s = s.replace(old, new)


sub('''			__Rewind.Note("1 part(s) of this method were not recovered: load: address without a typed base");
			if (_roundCollider != null && _roundCollider.enabled && _roundCollider.size.z != _roundColliderOriginalZSize)
''', '''			if (_roundCollider != null && _roundCollider.enabled && _roundCollider.size.z != _roundColliderOriginalZSize)
''', 'note')
# The table's address is read-only data: it moves with every build and is not in the build map (000 maps code
# addresses and metadata slots only), and the temporaries renumber, so the load is found by its shape. The locals
# (original, size) are taken from the MoveTowards test in front of it.
_STEP = re.compile(r'\(System\.Math\.Abs\((\w+) - (\w+)\.z\) <= 0\.0025f\) \? \1 : \(\2\.z \+ '
                   r'BitConverter\.Int32BitsToSingle\(__Rewind\.Opaque<int>\("__load4\(\(\(conv\.u8\(!\(\(0f <= '
                   r'\(\w+ - \w+\.z\)\)\)\) << 2\) \+ (\d+)L\)\)"\)\)\)\);\n')
_m = _STEP.findall(s)
if len(_m) != 1: raise SystemExit(f'232: step table x{len(_m)}')
s = _STEP.sub(lambda m: (f'(System.Math.Abs({m[1]} - {m[2]}.z) <= 0.0025f) ? {m[1]} : ({m[2]}.z + ((0f <= {m[1]} - '
                         f'{m[2]}.z) ? 0.0025f : (-0.0025f)))); {TAG}: table 0x{int(m[3]):X} = {{0.0025f, -0.0025f}}, '
                         f'index = (original - size.z < 0)\n'), s)
write(P, s)
print('232: StripperClip.FixedUpdate collider size step')
