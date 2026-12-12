"""Disassemble a method of the selected game build's libil2cpp.so (ARM64), to check what a lift lost.

usage: python _analysis/tools/disasm.py <VA hex, from rewind_dump/dump.cs> [max bytes, default 0x600]
Stops at the first `ret` past the first 16 bytes. Needs capstone (pip install capstone).
"""
import os, sys, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'port'))
import gamever, capstone

d = open(gamever.LIBIL2CPP, 'rb').read()
phoff, = struct.unpack_from('<Q', d, 0x20)
phentsize, phnum = struct.unpack_from('<HH', d, 0x36)


def off(va):
    for i in range(phnum):
        typ, flags, o, vaddr, paddr, filesz, memsz, align = struct.unpack_from('<IIQQQQQQ', d, phoff + i * phentsize)
        if typ == 1 and vaddr <= va < vaddr + filesz:
            return o + va - vaddr


va = int(sys.argv[1], 16)
n = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x600
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
o = off(va)
for ins in md.disasm(d[o:o + n], va):
    print(f'{ins.address:x}  {ins.mnemonic:8s} {ins.op_str}')
    if ins.mnemonic == 'ret' and ins.address > va + 16:
        break
