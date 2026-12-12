"""R_AARCH64_RELATIVE relocations of the selected build's libil2cpp.so: what a pointer slot holds at run time.

usage: python _analysis/tools/relocs.py <VA hex> ...      (prints the relocated value; for metadata-usage pointers
       also the string literal it leads to). As a module: reloc(va) -> value or None.
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'literals'))
import lit

d = lit.data
e_phoff, = struct.unpack_from('<Q', d, 0x20)
e_phentsize, e_phnum = struct.unpack_from('<HH', d, 0x36)
_dyn = None
for i in range(e_phnum):
    p_type, _, p_offset, p_vaddr, _, p_filesz, _, _ = struct.unpack_from('<IIQQQQQQ', d, e_phoff + i * e_phentsize)
    if p_type == 2: _dyn = (p_offset, p_filesz)


def off(va):
    for v, o, fs in lit.segs:
        if v <= va < v + fs: return o + va - v
    return None


_rel = None


def table():
    global _rel
    if _rel is not None: return _rel
    tags = {}
    o, sz = _dyn
    for k in range(0, sz, 16):
        tag, val = struct.unpack_from('<qQ', d, o + k)
        if tag == 0: break
        tags.setdefault(tag, val)
    rela, relasz = tags.get(7), tags.get(8)       # DT_RELA, DT_RELASZ
    _rel = {}
    ro = off(rela)
    for k in range(0, relasz, 24):
        r_offset, r_info, r_addend = struct.unpack_from('<QQq', d, ro + k)
        if (r_info & 0xffffffff) == 1027:          # R_AARCH64_RELATIVE
            _rel[r_offset] = r_addend
    return _rel


def reloc(va):
    return table().get(va)


if __name__ == '__main__':
    for a in sys.argv[1:]:
        va = int(a, 16)
        v = reloc(va)
        t = lit.slot(v) if v else None
        print(f'{va:#x} -> {v:#x}' if v is not None else f'{va:#x} -> (no relocation)', ascii(t) if t is not None else '')
