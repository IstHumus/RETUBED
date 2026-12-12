"""Decode IL2CPP string-literal slot addresses (as in `__load8(174104056L)`) straight to their text.

usage: python lit.py 174104056 174061376 ...
"""
import struct, sys
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'port')); import gamever  # game build (port/gamever.py)
SO = gamever.LIBIL2CPP
MD = gamever.METADATA
data = open(SO, 'rb').read()
e_phoff, = struct.unpack_from('<Q', data, 0x20); e_phentsize, e_phnum = struct.unpack_from('<HH', data, 0x36)
segs = []
for i in range(e_phnum):
    p_type, _, p_offset, p_vaddr, _, p_filesz, _, _ = struct.unpack_from('<IIQQQQQQ', data, e_phoff + i * e_phentsize)
    if p_type == 1: segs.append((p_vaddr, p_offset, p_filesz))
md = open(MD, 'rb').read()
lit_off, lit_size, lit_count, dat_off, dat_size, dat_count = struct.unpack_from('<6I', md, 8)
idx = struct.unpack_from(f'<{lit_count}I', md, lit_off)


def text(i):
    a = idx[i]; b = idx[i + 1] if i + 1 < lit_count else dat_size
    return md[dat_off + a:dat_off + b].decode('utf-8', 'replace')


def slot(va):
    for v, o, fs in segs:
        if v <= va < v + fs:
            raw = struct.unpack_from('<Q', data, o + (va - v))[0]
            if raw & 1 and (raw >> 29) == 5: return text((raw & 0x1FFFFFFF) >> 1)
            return None
    return None


if __name__ == '__main__':
    for a in sys.argv[1:]:
        print(a, repr(slot(int(a.rstrip('L')))))
