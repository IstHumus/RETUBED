"""Code that loads a string literal: finds the literal's metadata-usage slot(s), then every ADRP+LDR pair in the code
that reads such a slot, and the function (from the dump's VA index) each one is in.

usage: python _analysis/tools/litxref.py "<literal text>" [--prefix]
  --prefix  match literals that start with the text
Unnamed hits (no dump entry: shared generic instances, lambdas of generics) print the nearest named function before
them; use dtdis.py <VA> --start to walk back to the real start.
"""
import os, sys, struct, bisect, array
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'literals'))
import lit

want = sys.argv[1]
prefix = '--prefix' in sys.argv
d = lit.data

# 1. slots: 8-byte words in the data segments that encode a metadata string-literal usage
slots = set()
for v, o, fs in lit.segs:
    n = fs // 8
    words = struct.unpack_from(f'<{n}Q', d, o)
    for i, raw in enumerate(words):
        if raw & 1 and (raw >> 29) == 5:
            idx = (raw & 0x1FFFFFFF) >> 1
            if idx < lit.lit_count:
                t = lit.text(idx)
                if (t.startswith(want) if prefix else t == want):
                    slots.add(v + 8 * i)
print(f'{len(slots)} slot(s): ' + ' '.join(hex(s) for s in sorted(slots)))
if not slots: sys.exit(0)
# code reaches a usage slot through a relocated pointer (GOT-like): [ptr] -> slot. Collect those pointers too.
import relocs
ptrs = {va for va, tgt in relocs.table().items() if tgt in slots}
print(f'{len(ptrs)} pointer(s) to them: ' + ' '.join(hex(p) for p in sorted(ptrs)))
slots |= ptrs
pages = {s & ~0xFFF for s in slots}

# 2. code: ADRP Xn, page ; (within 8 instructions) LDR Xt, [Xn, #off] with page+off a slot
# the executable segment: the first PT_LOAD with flags R+X
e_phoff, = struct.unpack_from('<Q', d, 0x20)
e_phentsize, e_phnum = struct.unpack_from('<HH', d, 0x36)
code = None
for i in range(e_phnum):
    p_type, p_flags, p_offset, p_vaddr, _, p_filesz, _, _ = struct.unpack_from('<IIQQQQQQ', d, e_phoff + i * e_phentsize)
    if p_type == 1 and p_flags & 1:
        code = (p_vaddr, p_offset, p_filesz)
cv, co, cf = code
ins = array.array('I'); ins.frombytes(d[co:co + (cf // 4) * 4])
hits = []
for k in range(len(ins)):
    w = ins[k]
    if (w & 0x9F000000) != 0x90000000: continue
    immlo = (w >> 29) & 3; immhi = (w >> 5) & 0x7FFFF
    imm = (immhi << 2) | immlo
    if imm & (1 << 20): imm -= 1 << 21
    pc = cv + 4 * k
    page = (pc & ~0xFFF) + (imm << 12)
    if page not in pages: continue
    rd = w & 31
    for j in range(k + 1, min(k + 9, len(ins))):
        w2 = ins[j]
        if (w2 & 0xFFC00000) == 0xF9400000 and ((w2 >> 5) & 31) == rd:
            off = ((w2 >> 10) & 0xFFF) * 8
            if page + off in slots: hits.append(cv + 4 * j)
            break

# 3. functions
import pickle
idx_path = os.path.join(HERE, '..', 'v200584', 'dump_va_index.pickle')
names = None
if os.path.exists(idx_path):
    try:
        names = pickle.load(open(idx_path, 'rb'))
    except Exception:
        names = None
starts = []
if isinstance(names, dict):
    starts = sorted(names)
for h in hits:
    nm = ''
    if starts:
        i = bisect.bisect_right(starts, h) - 1
        if i >= 0: nm = f'after {names[starts[i]]} (+0x{h - starts[i]:X})'
    print(f'  0x{h:X}  {nm}')
