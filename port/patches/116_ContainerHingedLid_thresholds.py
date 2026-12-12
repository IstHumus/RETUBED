"""ContainerHingedLid.OnUpdate: the lid's open / fully-open thresholds (see port/REPAIRS.md #116). RUNTIME. After 099.

Two constant tables in libil2cpp's read-only data indexed by a bool, which Rewind left as raw loads (thrown every
frame by every hinged loot container: ~400,000 exceptions a minute in a Facility level). Read from the shipped binary
(v200584: 26921264 / 26924480; v200596: 26933536 / 26936744 - same contents): {0.01, 0.02} indexed by !isOpen,
{0.98, 0.99} indexed by !isFullyOpen (`flag`) - hysteresis: a lid opens past 0.02 and counts as closed again below
0.01; it becomes fully open past 0.99 and stops being so below 0.98.
The rodata address is not a native / metadata number (patch 000 does not map it) and the temporaries renumber, so
both loads are found by shape: the one indexed by a negated temporary just before `bool <flag> = !isFullyOpen;`, and
the one indexed by a plain temporary.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, SRC
import glob

TAG = '// REPAIRED (port/REPAIRS.md #116): rodata threshold table'
P = os.path.relpath(glob.glob(os.path.join(SRC, '**', 'ContainerHingedLid.cs'), recursive=True)[0], SRC)
s = read(P)
if TAG in s:
    print('116: already applied'); sys.exit(0)
LOAD = r'__Rewind\.Opaque<int>\("__load4\(\(\(conv\.u8\({idx}\) << 2\) \+ \d+L\)\)"\);'
# open threshold: table[!isOpen], followed by `bool <flag> = !isFullyOpen;`
pat1 = re.compile(r'int (\w+) = ' + LOAD.format(idx=r'!\(\w+\)') + r'(\n[ \t]*bool (\w+) = !isFullyOpen;)')
ms = list(pat1.finditer(s))
if len(ms) != 1: raise SystemExit(f'116: open-threshold load x{len(ms)}')
m = ms[0]
flag = m.group(3)
s = s[:m.start()] + f'int {m.group(1)} = BitConverter.SingleToInt32Bits(isOpen ? 0.01f : 0.02f); {TAG}' + m.group(2) + s[m.end():]
# fully-open threshold: table[flag]
pat2 = re.compile(r'int (\w+) = ' + LOAD.format(idx=r'\w+'))
ms = list(pat2.finditer(s))
if len(ms) != 1: raise SystemExit(f'116: fully-open-threshold load x{len(ms)}')
m = ms[0]
s = s[:m.start()] + f'int {m.group(1)} = BitConverter.SingleToInt32Bits({flag} ? 0.99f : 0.98f); {TAG}' + s[m.end():]
write(P, s)
print('116: ContainerHingedLid thresholds')
