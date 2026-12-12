"""HeaderResourceBar.Update: the meat counter compares the 32-bit Meat amount with its cached value. RUNTIME.

Every VendOS screen header shows Meat / Mustard / Metal and flashes a number (0.5 s color tween) when it changes.
Machine code HeaderResourceBar::Update 0x4F5126C:
  bl VendOS::GetCurrency (0x4F238C8) / EconomyManager::GetCurrencies   -> x0 = Meat | Metal<<32 ; mov x20, x0
  4f51384  ldr  w8, [x0, #0x28]!     ; _previousMeat
  4f51388  cmp  w8, w20              ; 32-bit: _previousMeat != Meat
  4f5138c  b.eq ...                  ; unchanged -> skip
  4f513a0  str  w20, [x19, #0x28]    ; _previousMeat = Meat
Rewind kept the packed pair as one long (`num = Meat | Metal<<32`, ILSpy: "IL_0081: Expected I4, but got I8") and
compared `_previousMeat != num` (the int widened to 64 bits). With any Metal > 0 the test is always true: the meat
text was rewritten and its highlight tween stopped and restarted every frame, so the meat number stayed in the
flash color and allocated a string per frame. Fix: compare the low half, `(int)num` (same class as #490).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 500
TAG = f'// REPAIRED (port/REPAIRS.md #{N}): cmp w8, w20 (32-bit Meat) @0x4F51388'
REL = 'Footlong/Footlong/VendOS/Header/HeaderResourceBar.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = _anchor('A1:52:2:0:29:f4c92fdefe7c2067:9f23b3e9f841c2f3fd30e5a0:347807638430a91d64e0ff9a')  # anchor: 2 line(s) of HeaderResourceBar.cs, HeaderResourceBar.Update
NEW = f'\t\t\tif (_previousMeat != (int)num) {TAG}\n'
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, OLD))}: {OLD.strip()}')
write(REL, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: HeaderResourceBar.Update compares the 32-bit Meat amount')
