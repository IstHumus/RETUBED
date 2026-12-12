"""Direct callers (bl / b) into a VA range, grouped by calling function, excluding callers inside the range.
usage: python blxref.py <lo VA hex> <hi VA hex>   e.g. the BrainCloud assembly 0x499C91C..0x4A72000 -> which game
       functions call into it. Callee names come from the dump VA index (unnamed stubs print as '?')."""
import os, sys, bisect
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'literals'))
import numpy as np
import lit, dtdis
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
d = lit.data
for vaddr, o, sz in lit.segs:
    if vaddr <= 0x4ffb1c4 < vaddr + sz: break
w = np.frombuffer(d, dtype='<u4', count=sz // 4, offset=o)
pcs = vaddr + 4 * np.arange(len(w), dtype=np.int64)
isbl = ((w & 0xFC000000) == 0x94000000) | ((w & 0xFC000000) == 0x14000000)
idx = np.nonzero(isbl)[0]
imm = (w[idx] & 0x03FFFFFF).astype(np.int64)
imm = np.where(imm & (1 << 25), imm - (1 << 26), imm)
tgt = pcs[idx] + imm * 4
m = (tgt >= lo) & (tgt < hi) & ((pcs[idx] < lo) | (pcs[idx] >= hi))
names = dtdis.va_index(); starts = sorted(names)
res = {}
for i, t in zip(idx[m], tgt[m]):
    va = int(pcs[i]); k = bisect.bisect_right(starts, va) - 1
    caller = names[starts[k]] if k >= 0 else '?'
    kt = bisect.bisect_right(starts, int(t)) - 1
    callee = names[starts[kt]] if kt >= 0 else '?'
    res.setdefault(caller, set()).add(callee)
for c, v in sorted(res.items()):
    print(f'{c}  ->  {", ".join(sorted(v))}')
