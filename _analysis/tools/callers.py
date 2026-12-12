"""Direct callers (bl / b) of a VA in the selected build's libil2cpp.so, with the calling function's start.
usage: python _analysis/tools/callers.py <VA hex> [...]   (scans the executable segment; caches the bl index)"""
import os, sys, struct, pickle, re, array
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'literals')); sys.path.insert(0, HERE)
import lit
d = lit.data
e_phoff, = struct.unpack_from('<Q', d, 0x20)
e_phentsize, e_phnum = struct.unpack_from('<HH', d, 0x36)
text = None
for i in range(e_phnum):
    p_type, p_flags, p_offset, p_vaddr, _, p_filesz, _, _ = struct.unpack_from('<IIQQQQQQ', d, e_phoff + i * e_phentsize)
    if p_type == 1 and p_flags & 1: text = (p_offset, p_vaddr, p_filesz)
o, va0, sz = text
words = array.array('I'); words.frombytes(d[o:o + sz - sz % 4])


def callers(target):
    res = []
    for i, w in enumerate(words):
        top = w & 0xFC000000
        if top == 0x94000000 or top == 0x14000000:
            imm = w & 0x3FFFFFF
            if imm & 0x2000000: imm -= 0x4000000
            if va0 + i * 4 + imm * 4 == target: res.append((va0 + i * 4, 'bl' if top == 0x94000000 else 'b'))
    return res


def func_start(va):
    # the closest preceding pre-indexed store to sp (stp/str ..., [sp, #-N]!)
    k = (va - va0) // 4
    while k > 0:
        w = words[k]
        # stp (64-bit, pre-index): 0xA9800000 mask 0xFFC00000 with Rn=sp(31); str (pre-index) x/d: 0xF8000C00 / 0xFC000C00
        if ((w & 0xFFC003E0) == 0xA98003E0 or (w & 0xFFE00FE0) in (0xF8000FE0, 0xFC000FE0) or (w & 0xFFC003E0) == 0x6D8003E0):
            return va0 + k * 4
        k -= 1


if __name__ == '__main__':
    import dtdis
    idx = dtdis.va_index()
    for a in sys.argv[1:]:
        t = int(a, 16)
        for va, kind in callers(t):
            fs = func_start(va)
            print(f'{va:#x} {kind}  in {fs:#x} {idx.get(fs, "(no dump VA: shared generic / stub)")}')
