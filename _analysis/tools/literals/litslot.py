import struct, sys
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'port')); import gamever  # game build (port/gamever.py)
SO = gamever.LIBIL2CPP
f = open(SO, 'rb'); data = f.read()
e_phoff, = struct.unpack_from('<Q', data, 0x20); e_phentsize, e_phnum = struct.unpack_from('<HH', data, 0x36)
segs = []
for i in range(e_phnum):
    p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from('<IIQQQQQQ', data, e_phoff + i * e_phentsize)
    if p_type == 1: segs.append((p_vaddr, p_offset, p_filesz, p_memsz))
# relocations: the slots may be filled by R_AARCH64_RELATIVE relocs (addend) - parse .rela.dyn via dynamic section
def va2off(va):
    for v, o, fs, ms in segs:
        if v <= va < v + fs: return o + (va - v)
    return None
rel = {}
# dynamic segment
for i in range(e_phnum):
    p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from('<IIQQQQQQ', data, e_phoff + i * e_phentsize)
    if p_type == 2:
        dyn = {}
        for j in range(0, p_filesz, 16):
            tag, val = struct.unpack_from('<qQ', data, p_offset + j)
            if tag == 0: break
            dyn.setdefault(tag, val)
        rela, relasz = dyn.get(7), dyn.get(8)
        if rela:
            ro = va2off(rela)
            for j in range(0, relasz, 24):
                r_off, r_info, r_add = struct.unpack_from('<QQq', data, ro + j)
                rel[r_off] = (r_info & 0xffffffff, r_add)
for a in sys.argv[1:]:
    va = int(a)
    off = va2off(va)
    raw = struct.unpack_from('<Q', data, off)[0] if off is not None else None
    print(a, hex(va), 'off', off, 'raw', hex(raw) if raw is not None else None, 'rel', rel.get(va))
