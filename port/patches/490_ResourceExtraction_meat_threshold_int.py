"""ResourceExtractionSection.Update: the meat buttons compare the 32-bit Meat amount. RUNTIME.

The Facility Vendo's RecyclR "extract" section reads the currencies as two packed registers (x0 = Meat | Metal<<32,
x1 = Mustard | Money<<32) and Rewind kept the first pair as one long, `num = Meat | Metal<<32`. Wherever the machine
code compares the low 32 bits (Meat), the recovered code compared the whole long, so any Metal > 0 made the meat test
true with too little Meat.

v200584 (ResourceExtractionSection::Update 0x4F382F0): a pair of buttons (one cube / all) per resource, enabled when
its OWN resource is >= 200 (`> 199`) and the pooper is not busy:
  bl VendOS::GetCurrency (or EconomyManager::GetCurrencies)  -> x0 = Meat | Metal<<32, x1 = Mustard | Money<<32
  mov x20, x0 ; mov x21, x1
  4f38418  cmp  w20, #0xc7        ; w20 = Meat (32-bit)
  4f3841c  csel w22, wzr, w24, le ; Meat <= 199 -> false, else !IsPooping
           set_interactable(_allMeatButton 0x38, w22) ; set_interactable(_oneCubeMeatButton 0x30, w22)
  4f3844c  cmp  w21, #0xc7        ; Mustard (32-bit)  -> 0x48, 0x40
  4f38484  cmp  w20, #0xc7        ; after lsr x20, x20, #32: Metal -> 0x58, 0x50
Rewind: `num > 199` on both meat buttons; with Meat < 200 they stayed enabled (red) and a press found too little meat
(BuildMinimalModulePlan of < 200 is empty) and did nothing. Fix: `(int)num` (the low half = Meat).

v200596 (ResourceExtractionSection::Update 0x4F42644; the update added the amount slider - 200 / 500 / 1000 / all -
and one button per resource): x21 = Meat | Metal<<32, x20 = Mustard | Money<<32, x23 = x21 >> 32 (Metal):
  4f42798  ldr w8, [x19, #0x64] ; cmp w8, w21 ; cset w1, le   -> _meatButton (0x38) = _currentExtractionValue <= Meat
  4f427b4  ... cmp w8, w20 (Mustard) -> _mustardButton (0x40); 4f427c8 cmp w8, w23 (Metal) -> _metalButton (0x48)
  4f427e8  cmp w21, #0xc7 ; b.gt / cmp w23, #0xc7 ; b.gt / cmp w20, #0xc7 ; cset gt  -> _extractEverythingButton (0x50)
           (while the pooper is busy the three resource buttons are off: 4f42758..4f42788)
Rewind: `_currentExtractionValue <= num` and `199 < num || ...` - the same long compare on the meat button and on the
first term of the extract-everything test. Fix: `(int)num` in both. The mustard / metal terms were already 32-bit.

Both shapes are found by regular expression over the long's name (read from the packing line), not by text.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 490
MARK = f'(port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/VendOS/RecyclR/ResourceExtractionSection.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if MARK in s:
    print(f'{N}: already applied'); sys.exit(0)

m = list(re.finditer(r'\bvoid Update\(\)', s))
if len(m) != 1: raise SystemExit(f'{N}: Update x{len(m)}')
a = s.index('{', m[0].end()); e = _block_end(s, a)
b = s[a:e]
# the packed pair: L = (long)((uint)c.Meat | ((ulong)(uint)c.Metal << 32))
names = set(re.findall(r'(\w+) = \(long\)\(\(uint\)\w+\.Meat \| \(\(ulong\)\(uint\)\w+\.Metal << 32\)\);', b))
if len(names) != 1: raise SystemExit(f'{N}: packed Meat | Metal << 32 long: {sorted(names) or "not found"}')
L = re.escape(names.pop())

# v200584: `X.interactable = (byte)((L > 199) ? ((byte)busy) : 0) != 0;` (both meat buttons)
OLD = re.compile(r'(?m)^(\t+\w+\.interactable = \(byte\)\(\()(' + L + r') > 199\)( \? \(\(byte\)\w+\) : 0\) != 0;)$')
# v200596: `X.interactable = _currentExtractionValue <= L;` and `... (199 < L || ...`
NEW1 = re.compile(r'(?m)^(\t+\w+\.interactable = [\w.]+ <= )(' + L + r');$')
NEW2 = re.compile(r'(?m)^(\t+\w+ \w+ = \(\(199 < )(' + L + r')( \|\| .*;)$')
n_old, n1, n2 = len(OLD.findall(b)), len(NEW1.findall(b)), len(NEW2.findall(b))
if (n_old, n1, n2) == (2, 0, 0):
    b = OLD.sub(lambda m: f'{m[1]}(int){m[2]} > 199){m[3]} /* REPAIRED {MARK}: cmp w20, #0xc7 (32-bit Meat) */', b)
    what = 'meat buttons compare the 32-bit Meat amount'
elif (n_old, n1, n2) == (0, 1, 1):
    b = NEW1.sub(lambda m: f'{m[1]}(int){m[2]}; /* REPAIRED {MARK}: cmp w8, w21 (32-bit Meat) */', b)
    b = NEW2.sub(lambda m: f'{m[1]}(int){m[2]}{m[3]} /* REPAIRED {MARK}: cmp w21, #0xc7 (32-bit Meat) */', b)
    what = 'meat button and extract-everything test compare the 32-bit Meat amount'
else:
    raise SystemExit(f'{N}: Update: meat compares of the long not found as expected '
                     f'(two-button pairs x{n_old}, slider meat button x{n1}, extract-everything x{n2})')
write(REL, s[:a] + b + s[e:])
print(f'{N}: ResourceExtractionSection.Update {what}')
