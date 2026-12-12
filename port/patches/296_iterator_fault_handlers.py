"""Iterator / coroutine fault handlers left as native effects (see port/REPAIRS.md #296). RUNTIME (exception paths).

A C# iterator whose body has a try/finally gets `fault { this.Dispose(); }` around MoveNext. In this build each fault
block is a small out-of-line function that receives the frame, loads `this` from it and runs the (inlined) Dispose:
either a tail call to the iterator's IDisposable.Dispose, or `ldr w8, [this, #0x10]` (<>1__state) and a state test
before a tail call to <>m__Finally1. Rewind kept them as `__Rewind.Effect("__native_0x...")` right before the rethrow,
so when one of these coroutines failed the cleanup did not run and NotSupportedException replaced the real exception.
Addresses below: Rewind's (v200551) -> this build (v200584, port/patches/000_build_map.v200584.tsv), and what it does.
Only the two marked * are patched here: the others were repaired meanwhile by #251 / #252 (the same handlers, written
as `((System.IDisposable)this).Dispose()`); they stay in the table as a cross-check.

  Player GetAllStorables RecursiveScan  0x40F6E04 -> 0x4105A7C  b 0x4D150BC (IDisposable.Dispose)
  Player GetAllStorables                0x40F6E10 -> 0x4105A88  b 0x4D163B8 (IDisposable.Dispose)
  Player GetAllStoredItems              0x40F6E1C -> 0x4105A94  state in {-3, 1, 2} -> <>m__Finally1 (0x4D178CC)
  TweenRunner                           0x410014C -> 0x410F374  state in {-3, 1, 2} -> <>m__Finally1 (0x4F53678)
* WienRpediaPageView                    0x40FF9AC -> 0x410EBAC  state in {-3, 1, 2} -> <>m__Finally1 (0x4F2D170)
* WristMenuNotificationPanel            0x40F7FC0 -> 0x4107094  state == 1 or -3   -> <>m__Finally1 (0x4D70304)
  VaultListItemSpawnerPage              0x410010C -> 0x410F334  state == 2 or -3   -> <>m__Finally1 (0x4F4D27C)
  VaultLoadoutSavePanel                 0x410012C -> 0x410F354  state == 2 or -3   -> <>m__Finally1 (0x4F4E804)
  CertificationCategoryPanelCategory    0x41005B0 -> 0x410F810  state == 1 or -3   -> <>m__Finally1 (0x4F65F50)
  ReflectorProbe RefreshFace            0x4103348 -> 0x411187C  state == 1 or -3   -> <>m__Finally1 (0x4FDA434)
  ReflectorProbe RefreshOvertime        0x4103368 -> 0x411189C  state == 1 or -3   -> <>m__Finally1 (0x4FDAAF4)

The {-3, 1, 2} test is `add w9, w9, #3; lsl w8, 1, w9; and w8, w8, #0x31; cmp w9, #5; ccmp ...` (bits 0, 4, 5); the
two-value tests are `cmp w8, #k; ccmn w8, #3, #4, ne; b.ne ret`.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// REPAIRED (port/REPAIRS.md #296)'
S3 = 'if (CG__1__state == -3 || CG__1__state == 1 || CG__1__state == 2) { CG__m__Finally1(); }'
S1 = 'if (CG__1__state == 1 || CG__1__state == -3) { CG__m__Finally1(); }'
SITES = {
    'Footlong/Footlong/VendOS/WienRpedia/WienRpediaPageView.cs': [('40FF9AC', '410EBAC', S3)],
    'Footlong/Footlong/WristMenuNotificationPanel.cs': [('40F7FC0', '4107094', S1)],
}
for P, sites in SITES.items():
    if not os.path.exists(path(P)):
        print(f'296: {P} not in this tree'); continue
    s = read(P)
    if TAG in s:
        print(f'296: {P} already applied'); continue
    lines = s.split('\n')
    for old, new, code in sites:
        k = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith(f'__Rewind.Effect("__native_0x{old}(__frame(),')]
        if len(k) != 1: raise SystemExit(f'296: {P} 0x{old} x{len(k)}')
        ind = lines[k[0]][:len(lines[k[0]]) - len(lines[k[0]].lstrip('\t'))]
        lines[k[0]] = f'{ind}{code} {TAG}: fault handler 0x{new} (Rewind 0x{old})'
    s = '\n'.join(lines)
    write(P, s)
    print(f'296: {P} {len(sites)} fault handler(s)')
