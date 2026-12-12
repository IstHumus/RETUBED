"""Annotated ARM64 disassembly of one libil2cpp method (selected game build), for checking re-lifts.

usage: python _analysis/tools/dtdis.py <VA hex inside the method> [--start] [--max 0x4000]
  * finds the method start (scans back for the function prologue unless --start says the VA is the start)
  * names direct call targets (bl) from rewind_dump/dump.cs VAs
  * decodes adrp+ldr / adrp+add pairs: string-literal slots -> their text (via literals/lit.py), other dump VAs
  * stops after the last ret / tail branch that is followed by another function's prologue
Needs capstone.
"""
import os, re, sys, struct, pickle
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'port'))
sys.path.insert(0, os.path.join(HERE, 'literals'))
import gamever, capstone
import lit
import relocs

d = lit.data
segs = lit.segs


def off(va):
    for vaddr, o, sz in segs:
        if vaddr <= va < vaddr + sz:
            return o + va - vaddr
    return None


def va_index():
    cache = os.path.join(gamever.ROOT, '_analysis', gamever.VERSION if gamever.VERSION != gamever.LEGACY else '', 'dump_va_index.pickle')
    dump = os.path.join(os.path.dirname(gamever.REWIND_OUT), 'rewind_dump', 'dump.cs')
    if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(dump):
        return pickle.load(open(cache, 'rb'))
    idx = {}; cls = '?'; pending = None
    for l in open(dump, encoding='utf-8', errors='replace'):
        m = re.match(r'^(?:public|internal|private|protected)?[^/]*?\b(?:class|struct|interface|enum)\s+([\w.<>`, ]+?)\s*(?::|//|$)', l)
        if m and not l.startswith('\t'): cls = m.group(1).strip()
        m = re.search(r'// RVA: (0x[0-9A-Fa-f]+) .*?VA: (0x[0-9A-Fa-f]+)|// VA: (0x[0-9A-Fa-f]+)', l)
        if m:
            pending = int(m.group(2) or m.group(3), 16); continue
        if pending is not None:
            s = l.strip()
            mm = re.search(r'([\w.<>`]+)\s*\(', s)
            idx[pending] = f'{cls}::{mm.group(1) if mm else s[:60]}'
            pending = None
    pickle.dump(idx, open(cache, 'wb'))
    return idx


def main():
    a = sys.argv[1:]
    va = int(a[0], 16)
    mx = int(a[a.index('--max') + 1], 16) if '--max' in a else 0x4000
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    md.detail = False
    idx = va_index()
    start = va
    if '--start' not in a:
        # scan back: the method starts right after the previous method's last instruction (ret / b) and begins with
        # a stack-frame prologue (stp ..., [sp, #-N]! or sub sp, sp)
        probe = va
        start = None
        while probe > va - 0x10000:
            probe -= 4
            o = off(probe)
            ins = list(md.disasm(d[o:o + 4], probe))
            if ins and ins[0].mnemonic in ('stp', 'str') and re.search(r'\[sp, #-0x[0-9a-f]+\]!$', ins[0].op_str):
                start = probe; break
        if start is None:
            print('start not found; disassembling from the given VA'); start = va
    if start in idx: print(f'// {idx[start]}')
    print(f'// start 0x{start:x}')
    o = off(start)
    page = {}
    last_end = None
    out = []
    for ins in md.disasm(d[o:o + mx], start):
        note = ''
        ops = ins.op_str
        if ins.mnemonic == 'adrp':
            r, imm = ops.split(', ')
            page[r] = int(imm.replace('#', ''), 16)
        elif ins.mnemonic in ('ldr', 'add') and '[' in ops or ins.mnemonic == 'add':
            m = re.match(r'(\w+), \[(\w+), #(0x[0-9a-f]+|\d+)\]', ops) if ins.mnemonic == 'ldr' else re.match(r'(\w+), (\w+), #(0x[0-9a-f]+|\d+)$', ops)
            if m and m.group(2) in page:
                tgt = page[m.group(2)] + int(m.group(3), 0)
                if ins.mnemonic == 'ldr':
                    try:
                        t = lit.slot(tgt)
                        if t is not None: note = f'  ; literal {ascii(t)}'
                    except Exception:
                        pass
                    if not note:
                        rv = relocs.reloc(tgt)   # a pointer filled in at load time (metadata usage / literal slot)
                        t = lit.slot(rv) if rv else None
                        note = (f'  ; *[0x{tgt:x}] literal {ascii(t)}' if t is not None
                                else f'  ; [0x{tgt:x}]' + (f' -> 0x{rv:x}' if rv else '') + (f' {idx[tgt]}' if tgt in idx else ''))
                else:
                    try:
                        t = lit.slot(tgt)
                    except Exception:
                        t = None
                    note = (f'  ; literal {ascii(t)}' if t is not None else f'  ; 0x{tgt:x}' + (f' {idx[tgt]}' if tgt in idx else ''))
        elif ins.mnemonic in ('bl', 'b') and ops.startswith('#'):
            t = int(ops[1:], 16)
            if t in idx: note = f'  ; {idx[t]}'
        if ins.mnemonic != 'adrp' and not ins.mnemonic.startswith(('st', 'cb', 'tb', 'b', 'cmp', 'cmn', 'tst', 'fcmp', 'ret')):
            dst = ops.split(',')[0].strip()
            if ins.mnemonic in ('ldp', 'ldnp'): page.pop(ops.split(',')[1].strip(), None)
            page.pop(dst, None)   # the register no longer holds an adrp page
        out.append(f'{ins.address:x}  {ins.mnemonic:8s} {ops}{note}')
        if ins.address > start + 16:
            # the method ends where the next one starts (a pre-indexed stp to sp)
            nxt = list(md.disasm(d[off(ins.address + 4):off(ins.address + 4) + 4], ins.address + 4))
            if nxt and nxt[0].mnemonic in ('stp', 'str') and re.search(r'\[sp, #-0x[0-9a-f]+\]!$', nxt[0].op_str):
                break
    print('\n'.join(out))


if __name__ == '__main__':
    main()
