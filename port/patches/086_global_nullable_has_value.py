"""Nullable<T>.HasValue read as a raw byte (see REPAIRS.md #086).

`Nullable<T>` keeps `hasValue` in its first byte; IL2CPP tests it with a byte load and Rewind, unable to treat the
struct as a number, left `(__Rewind.Opaque<long>("__struct_bits(X)") & 0xFF[L])`, which throws. X is the nullable
itself when it is a named local / parameter declared `T?`; when it is a temporary (tN, localN, mN), the nullable is
the one the same statement reads through `.GetValueOrDefault()` / `.Value`. -> `(V.HasValue ? 1 : 0)`.
Sites that do not fit are reported. (Player.WearableSlots.GetSlot's was fixed by hand, #069.)
ListExtensions (shuffles with an optional seed), Door / FacilityLevelExit costs, StoreBox, SecCardSlot, SosigExtruder,
CHIPSocket, BraincloudLeaderboardConfig, FacilityDailyRunStatus, VaultSceneSavePanel. RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

SITE = re.compile(r'__Rewind\.Opaque<(?P<t>long|int)>\("__struct_bits\((?P<x>\w+)\)"\) & 0xFF(?P<l>L?)\b')
n = 0
report = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__struct_bits(' not in s or '& 0xFF' not in s:
        continue
    out = []; last = 0; k = 0
    for m in SITE.finditer(s):
        x = m['x']
        ls = s.rfind('\n', 0, m.start()) + 1; le = s.find('\n', m.end())
        line = s[ls:le]
        before = s[max(0, m.start() - 6000):m.start()]
        v = None
        if re.search(r'\b[\w.<>]+\? ' + re.escape(x) + r'\b', before) or re.search(r'[\w.<>]+\? ' + re.escape(x) + r'\b', s[:m.start()][-20000:]):
            v = x
        else:
            g = re.search(r'\b(\w+)\.(?:GetValueOrDefault\(\)|Value\b)', line)
            if g:
                v = g.group(1)
        if v is None:
            report.append(f'{os.path.relpath(f, SRC)}:{s.count(chr(10), 0, m.start()) + 1} ({x})')
            continue
        one = '1L' if m['l'] else '1'; zero = '0L' if m['l'] else '0'
        out.append(s[last:m.start()]); out.append(f'({v}.HasValue ? {one} : {zero}) /* REPAIRED (port/REPAIRS.md #086): Nullable.HasValue */')
        last = m.end(); k += 1
    if k:
        out.append(s[last:])
        open(f, 'w', encoding='utf-8', newline='').write(''.join(out))
        n += k
print(f'086: Nullable.HasValue byte reads restored {n}' + (f'; not resolved ({len(report)}): ' + ', '.join(report) if report else ''))
