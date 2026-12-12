"""DoorSlidingPhysical.Panel.IsAtTargetPos: the arrival tolerance (see port/REPAIRS.md #118). RUNTIME. Runs after 099.

A constant table in libil2cpp's read-only data indexed by !targetOpen, left as a raw load (thrown every frame by every
sliding door panel in a Facility level: ~58,000 exceptions a run). Read from the shipped binary (v200584: 26921976,
v200596: 26934232 - same contents): {0.00625, 0.0001} - a squared distance: an opening panel counts as arrived within
0.079 m, a closing one within 0.01 m. The rodata address is not mapped by patch 000, so the load is found by shape
(a table load indexed by !targetOpen) with any address.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, SRC

TAG = '/* REPAIRED (port/REPAIRS.md #118): rodata table */'
P = os.path.relpath(glob.glob(os.path.join(SRC, '**', 'DoorSlidingPhysical.cs'), recursive=True)[0], SRC)
s = read(P)
if TAG in s:
    print('118: already applied'); sys.exit(0)
pat = re.compile(r'BitConverter\.Int32BitsToSingle\(__Rewind\.Opaque<int>\("__load4\(\(\(conv\.u8\(!\(this\.targetOpen\)\) << 2\) \+ \d+L\)\)"\)\)')
ms = list(pat.finditer(s))
if len(ms) != 1: raise SystemExit(f'118: not found (x{len(ms)})')
s = s[:ms[0].start()] + '(targetOpen ? 0.00625f : 0.0001f) ' + TAG + s[ms[0].end():]
write(P, s)
print('118: DoorSlidingPhysical arrival tolerance')
