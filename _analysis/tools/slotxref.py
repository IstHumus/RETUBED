"""Functions that load a given pointer slot (ADRP page + 64-bit LDR offset, within 5 instructions), whole code segment.
usage: python slotxref.py <slot VA hex>   e.g. a class slot (0xA3E5270 = OnlineServices) -> every function using the class,
       including inlined static-field reads. Prints caller name (dump VA index), hit count, first hit VA."""
import os, sys, struct, bisect
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'literals'))
import numpy as np
import lit, dtdis
slot = int(sys.argv[1], 16)
d = lit.data
# executable segment: take the segment containing 0x4ffb1c4
for vaddr, o, sz in lit.segs:
    if vaddr <= 0x4ffb1c4 < vaddr + sz:
        break
w = np.frombuffer(d, dtype='<u4', count=sz // 4, offset=o)
pcs = vaddr + 4 * np.arange(len(w), dtype=np.int64)
isadrp = (w & 0x9F000000) == 0x90000000
idx = np.nonzero(isadrp)[0]
ww = w[idx].astype(np.int64)
immlo = (ww >> 29) & 3; immhi = (ww >> 5) & 0x7FFFF
imm = (immhi << 2) | immlo
imm = np.where(imm & (1 << 20), imm - (1 << 21), imm)
page = (pcs[idx] & ~0xFFF) + (imm << 12)
hit = idx[page == (slot & ~0xFFF)]
names = dtdis.va_index(); starts = sorted(names)
off12 = (slot & 0xFFF)
res = {}
for i in hit:
    rd = int(w[i]) & 31
    for j in range(1, 6):
        if i + j >= len(w): break
        ins = int(w[i + j])
        if (ins & 0x9F000000) == 0x90000000 and (ins & 31) == rd:
            break   # rd re-loaded by another ADRP: not this page
        # LDR (unsigned imm, 64-bit): 0xF9400000 | imm12<<10 | rn<<5 | rt
        if (ins & 0xFFC00000) == 0xF9400000 and ((ins >> 5) & 31) == rd and ((ins >> 10) & 0xFFF) * 8 == off12:
            va = int(pcs[i])
            k = bisect.bisect_right(starts, va) - 1
            res.setdefault(names[starts[k]] if k >= 0 else '?', []).append(hex(va))
            break
for n, v in sorted(res.items()):
    print(f'{n}: {len(v)}  {v[0]}')
