"""Print the LSDA call-site table (C++ exception try regions -> landing pads) of the function containing a VA in the
game's libil2cpp.so: .eh_frame_hdr binary-search table -> FDE -> CIE augmentation (L) -> .gcc_except_table.
usage: python lsda.py <VA hex>
Each line: [start, end) of a call-site region, its landing pad (0 = none: an exception there leaves the function) and
action. IL2CPP gives every call site in a try its own landing-pad stub (`b <handler>`); follow the stub to see which
handler (inner catch / the async builder's outer catch) covers the call. Used for #261 (ChallengeScorePanel)."""
import os, sys, struct, bisect
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'port'))
import gamever

SO = gamever.LIBIL2CPP
d = open(SO, 'rb').read()

# ELF64 section headers
e_shoff = struct.unpack_from('<Q', d, 0x28)[0]
e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHH', d, 0x3A)
secs = []
for i in range(e_shnum):
    o = e_shoff + i * e_shentsize
    name, typ, flags, addr, off, size = struct.unpack_from('<IIQQQQ', d, o)
    secs.append((name, addr, off, size))
stro = secs[e_shstrndx][2]
def sname(n):
    e = d.index(b'\0', stro + n)
    return d[stro + n:e].decode()
S = {sname(n): (addr, off, size) for n, addr, off, size in secs}

# program headers for VA -> file offset
e_phoff = struct.unpack_from('<Q', d, 0x20)[0]
e_phentsize, e_phnum = struct.unpack_from('<HH', d, 0x36)
segs = []
for i in range(e_phnum):
    o = e_phoff + i * e_phentsize
    p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz = struct.unpack_from('<IIQQQQ', d, o)
    if p_type == 1:
        segs.append((p_vaddr, p_offset, p_filesz))
def off(va):
    for v, o, sz in segs:
        if v <= va < v + sz:
            return o + va - v
    raise KeyError(hex(va))

def uleb(o):
    r = s = 0
    while True:
        b = d[o]; o += 1
        r |= (b & 0x7f) << s; s += 7
        if not b & 0x80: return r, o
def sleb(o):
    r = s = 0
    while True:
        b = d[o]; o += 1
        r |= (b & 0x7f) << s; s += 7
        if not b & 0x80:
            if b & 0x40: r -= 1 << s
            return r, o

def read_enc(enc, o, va_of_o):
    if enc == 0xff: return None, o
    fmt = enc & 0x0f; app = enc & 0x70
    if fmt == 0x00: v = struct.unpack_from('<Q', d, o)[0]; n = 8
    elif fmt == 0x01: v, o2 = uleb(o); n = o2 - o
    elif fmt == 0x02: v = struct.unpack_from('<H', d, o)[0]; n = 2
    elif fmt == 0x03: v = struct.unpack_from('<I', d, o)[0]; n = 4
    elif fmt == 0x04: v = struct.unpack_from('<Q', d, o)[0]; n = 8
    elif fmt == 0x09: v, o2 = sleb(o); n = o2 - o
    elif fmt == 0x0a: v = struct.unpack_from('<h', d, o)[0]; n = 2
    elif fmt == 0x0b: v = struct.unpack_from('<i', d, o)[0]; n = 4
    elif fmt == 0x0c: v = struct.unpack_from('<q', d, o)[0]; n = 8
    else: raise ValueError(hex(enc))
    if app == 0x10: v += va_of_o
    return v, o + n

hdr_va, hdr_off, _ = S['.eh_frame_hdr']
ver, ptr_enc, cnt_enc, tab_enc = d[hdr_off:hdr_off + 4]
o = hdr_off + 4
_, o = read_enc(ptr_enc, o, hdr_va + (o - hdr_off))
n, o = read_enc(cnt_enc, o, hdr_va + (o - hdr_off))
tab = []
for i in range(n):
    a, o = read_enc(tab_enc, o, hdr_va)
    f, o = read_enc(tab_enc, o, hdr_va)
    if tab_enc & 0x70 == 0x30:  # datarel
        pass
    tab.append((a, f))
# table encoding is datarel sdata4 (0x3b): values relative to eh_frame_hdr start
if tab_enc == 0x3b:
    tab = [(a + hdr_va, f + hdr_va) for a, f in [(struct.unpack_from('<i', d, hdr_off + 12 + 8 * i)[0], struct.unpack_from('<i', d, hdr_off + 16 + 8 * i)[0]) for i in range(n)]]
target = int(sys.argv[1], 16)
starts = [a for a, f in tab]
i = bisect.bisect_right(starts, target) - 1
fstart, fde_va = tab[i]
fo = off(fde_va)
length = struct.unpack_from('<I', d, fo)[0]
cie_ptr = struct.unpack_from('<I', d, fo + 4)[0]
cie_o = fo + 4 - cie_ptr
# CIE
clen = struct.unpack_from('<I', d, cie_o)[0]
co = cie_o + 8
ver = d[co]; co += 1
aug_end = d.index(b'\0', co); aug = d[co:aug_end].decode(); co = aug_end + 1
_, co = uleb(co); _, co = sleb(co); _, co = uleb(co)
lsda_enc = 0xff; fde_enc = 0
if aug.startswith('z'):
    al, co = uleb(co)
    p = co
    for ch in aug[1:]:
        if ch == 'L': lsda_enc = d[p]; p += 1
        elif ch == 'R': fde_enc = d[p]; p += 1
        elif ch == 'P':
            penc = d[p]; p += 1
            _, p = read_enc(penc, p, fde_va)  # approx
        elif ch == 'S': pass
# FDE
p = fo + 8
def va_of(o_):
    # inverse of off for eh_frame segment
    for v, o2, sz in segs:
        if o2 <= o_ < o2 + sz: return v + o_ - o2
pc_begin, p = read_enc(fde_enc, p, va_of(p))
pc_range, p = read_enc(fde_enc & 0x0f, p, va_of(p))
lsda = None
if aug.startswith('z'):
    al, p = uleb(p)
    if lsda_enc != 0xff:
        lsda, _ = read_enc(lsda_enc, p, va_of(p))
print(f'function {pc_begin:#x}..{pc_begin + pc_range:#x}  lsda {lsda and hex(lsda)}')
if lsda is None: sys.exit()
lo = off(lsda)
lpstart_enc = d[lo]; lo += 1
lpstart = pc_begin
if lpstart_enc != 0xff:
    lpstart, lo = read_enc(lpstart_enc, lo, va_of(lo))
ttype_enc = d[lo]; lo += 1
if ttype_enc != 0xff:
    ttoff, lo = uleb(lo); ttbase = lo + ttoff
cs_enc = d[lo]; lo += 1
cslen, lo = uleb(lo)
end = lo + cslen
acts = end
while lo < end:
    st, lo = read_enc(cs_enc, lo, 0)
    ln, lo = read_enc(cs_enc, lo, 0)
    lp, lo = read_enc(cs_enc, lo, 0)
    ac, lo = uleb(lo)
    print(f'  [{pc_begin + st:#x}, {pc_begin + st + ln:#x})  lp {(lpstart + lp) if lp else 0:#x}  action {ac}')
