"""Compiler-guided (see port/REPAIRS.md #029): small structs that traveled in registers, written as integers.

ARM64 passes/returns structs of up to 16 bytes in registers, so Rewind often saw a struct as raw bits:
    x.Index = (int)e;  x.Version = e >> 32;         (Entity = two ints in one 64-bit register)   -> x = e;
    x.Index = (int)p;  x.Version = p >> 32;         (p: Parent, whose only field is an Entity)     -> x = p.Value;
    new Entity { Index = (int)s, Version = s >> 32 }  (s wraps one Entity)                         -> s.<field>
    BitConverter.Int32BitsToSingle((int)this)       (struct whose only field is a float)          -> this.<field>
    (int)w / (uint)w / (long)w                      (struct whose only field is that integer)      -> w.<field>
    (nint)em, (T*)(nint)a                           (struct whose only field is a pointer)         -> (nint)em.<field>
The compiler's CS0030/CS0019 errors give the source struct type at each site; field lists come from the studio
sources and a table of Unity types. Anything that does not match these exact shapes is left alone.
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
import ugate

# Unity types: single field (name, type) or the two 32-bit halves of an 8-byte struct
SINGLE = {'EntityManager': ('m_EntityDataAccess', 'ptr'), 'EntityArchetype': ('Archetype', 'ptr'),
          'Parent': ('Value', 'Entity'), 'Child': ('Value', 'Entity'), 'EntityId': ('m_Data', 'int'), 'SystemHandle': None}
PAIRS = {'Entity': ('Index', 'Version'), 'Vector2Int': ('x', 'y'), 'int2': ('x', 'y')}
FPAIRS = {'Vector2': ('x', 'y'), 'float2': ('x', 'y')}   # two floats in one register (#029 extended)
CONV = re.compile(r"Cannot convert type '(?P<src>[^']+)' to '(?P<dst>[^']+)'")
OPER = re.compile(r"Operator '(?P<op>[^']+)' cannot be applied to operands of type '(?P<a>[^']+)' and '(?P<b>[^']+)'")


def simple(t):
    t = re.sub(r'<.*>', '', t)
    return t.split('.')[-1].rstrip('?')


def studio_single_fields():
    out = {}
    decl = re.compile(r'\bstruct\s+(\w+)(?:<[^>\n]*>)?[^{\n]*\n?\s*\{')
    fld = re.compile(r'^\t+(?:\[[^\n]*\]\s*)*(?:(?:public|private|internal|protected|readonly)\s+)*([\w.<>\[\]*?]+)\s+(\w+)\s*(?:=[^;]*)?;\s*$', re.M)
    for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
        s = open(f, encoding='utf-8').read()
        for m in decl.finditer(s):
            o = s.index('{', m.end() - 1)
            try: z = _block_end(s, o)
            except ValueError: continue
            body = s[o + 1:z - 1]
            # top level of the body only: drop nested blocks
            flat, depth = [], 0
            for ch in body:
                if ch == '{': depth += 1
                elif ch == '}': depth -= 1
                elif depth == 0: flat.append(ch)
            flat = ''.join(flat)
            fields = [(t, n) for t, n in fld.findall(flat) if t not in ('const', 'static', 'return', 'using', 'event')
                      and not re.search(r'\b(static|const)\b[^\n]*\b' + re.escape(n) + r'\b', flat)]
            if len(fields) == 1: out[m.group(1)] = (fields[0][1], fields[0][0])
    return out


def gate_sites():
    out = os.path.join(tempfile.gettempdir(), 'port029_gate')
    shutil.rmtree(out, ignore_errors=True); os.makedirs(out, exist_ok=True)
    dag = ugate.dag_dir(); ok = set(); res = {}
    for asm in ugate.ORDER:
        rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
        if rc == 0 and not errs: ok.add(asm)
        for f, ln, col, code, msg in errs:
            if code == 'CS0030':
                m = CONV.search(msg)
                if m: res.setdefault(f, {}).setdefault(int(ln), []).append(('conv', simple(m['src']), simple(m['dst']), int(col)))
            elif code == 'CS0019':
                m = OPER.search(msg)
                if m and m['op'] in ('>>', '>>>'): res.setdefault(f, {}).setdefault(int(ln), []).append(('shr', simple(m['a']), None, int(col)))
    return res


def rewrite_line(line, src_t, single, col):
    """Rewrite only the cast that starts at the compiler's column (1-based)."""
    n = 0
    info = single.get(src_t)
    at = col - 1
    def only_at(pat, fn, s):
        for m in re.finditer(pat, s):
            if m.start() <= at < m.end():
                return s[:m.start()] + fn(m) + s[m.end():], 1
        return s, 0
    # BitConverter.Int32BitsToSingle((int)E) with E a one-float struct  -> E.f
    if info and info[1] in ('float', 'single'):
        line, k = only_at(r'BitConverter\.Int32BitsToSingle\(\(int\)(\(?[\w.@]+\)?)\)', lambda m: f'{m.group(1)}.{info[0]}', line); n += k
    # BitConverter.Int64BitsToDouble((long)E) with E a one-double struct  -> E.f
    if info and info[1] == 'double':
        line, k = only_at(r'BitConverter\.Int64BitsToDouble\(\(long\)(\(?[\w.@]+\)?)\)', lambda m: f'{m.group(1)}.{info[0]}', line); n += k
    # (Dst)E with E a one-field wrapper of Dst (e.g. (Entity)parentLookup[e] -> parentLookup[e].Value)
    if info and info[1] not in ('ptr',):
        line, k = only_at(r'\((?:[\w.]+\.)?' + re.escape(info[1].split('.')[-1]) + r'\)((?:[\w.@]|\[[^\]\n]*\])+)',
                          lambda m: f'{m.group(1)}.{info[0]}', line); n += k
    # two floats in one 64-bit register (Vector2, float2): the halves are float bits
    if src_t in FPAIRS:
        f1, f2 = FPAIRS[src_t]
        line, k = only_at(r'BitConverter\.Int32BitsToSingle\(\(int\)\(\(?(?:ulong|long)?\)?\(?([\w.@]+)\s*>>\s*32\)\)', lambda m: f'{m.group(1)}.{f2}', line); n += k
        if not k:
            line, k = only_at(r'BitConverter\.Int32BitsToSingle\(([\w.@]+) >> 32\)', lambda m: f'{m.group(1)}.{f2}', line); n += k
        if not k:
            line, k = only_at(r'BitConverter\.Int32BitsToSingle\(\(int\)([\w.@]+)\)', lambda m: f'{m.group(1)}.{f1}', line); n += k
        if not k:
            line, k = only_at(r'(?<![\w.])([\w.@]+) >> 32\b', lambda m: f'BitConverter.SingleToInt32Bits({m.group(1)}.{f2})', line); n += k
        if not k:
            line, k = only_at(r'\((?:int|uint)\)([\w.@]+)(?![\w.(])', lambda m: f'BitConverter.SingleToInt32Bits({m.group(1)}.{f1})', line); n += k
        return line, n
    # an 8-byte two-field struct read as its two 32-bit halves: (int)E -> E.f1, (int)(E >> 32) / E >> 32 -> E.f2
    if src_t in PAIRS:
        f1, f2 = PAIRS[src_t]
        line, k = only_at(r'\(int\)\(\(?(?:ulong|long)?\)?\(?([\w.@]+)\s*>>\s*32\)', lambda m: f'{m.group(1)}.{f2}', line); n += k
        if not k:
            line, k = only_at(r'(?<![\w.])([\w.@]+) >> 32\b', lambda m: f'{m.group(1)}.{f2}', line); n += k
        if not k:
            line, k = only_at(r'\((?:int|uint)\)([\w.@]+)(?![\w.(])', lambda m: f'{m.group(1)}.{f1}', line); n += k
    # (nint)E / (T*)(nint)E with E a one-pointer struct
    if info and info[1] == 'ptr':
        line, k = only_at(r'\(nint\)((?:[\w.@]|\(\))+)', lambda m: f'(nint){m.group(1)}.{info[0]}', line); n += k
    # (int)E / (uint)E / (long)E with E a one-integer struct
    if info and info[1] in ('int', 'uint', 'long', 'ulong', 'short', 'ushort', 'byte'):
        line, k = only_at(r'\((?:int|uint|long|ulong)\)((?:[\w.@])+)(?![\w.(])', lambda m: f'{m.group(1)}.{info[0]}', line); n += k
    return line, n


def fold_pairs(L, i, src_t, single):
    """L[i] is `X.A = (int)E;` or `A = (int)E,` and the next line the `>> 32` half. Returns number of folds."""
    a = re.match(r'^(?P<ind>[ \t]*)(?P<x>[\w.@\[\]]+)\.(?P<f1>\w+) = \((?:int|uint)\)(?P<e>[\w.@\[\]()]+);\s*$', L[i])
    if a and i + 1 < len(L):
        b = re.match(r'^[ \t]*' + re.escape(a['x']) + r'\.(?P<f2>\w+) = \(?(?:\((?:int|uint)\))?\(?' + re.escape(a['e']) + r'\s*>>\s*32\)?\)?;\s*$', L[i + 1])
        if b:
            pair = (a['f1'], b['f2'])
            tgt = next((t for t, p in PAIRS.items() if p == pair), None)
            if tgt:
                rhs = a['e'] if src_t == tgt else (f"{a['e']}.{single[src_t][0]}" if src_t in single and simple(single[src_t][1]) == tgt else None)
                if rhs:
                    L[i] = f"{a['ind']}{a['x']} = {rhs}; // REPAIRED (port/REPAIRS.md #029): {tgt} held in one register"
                    del L[i + 1]
                    return 1
    # object initializer:  Index = (int)E,  /  Version = E >> 32
    c = re.match(r'^(?P<ind>[ \t]*)(?P<f1>\w+) = \((?:int|uint)\)(?P<e>[\w.@]+),\s*$', L[i])
    if c and i + 1 < len(L):
        d = re.match(r'^[ \t]*(?P<f2>\w+) = \(?(?:\((?:int|uint)\))?' + re.escape(c['e']) + r'\s*>>\s*32\)?\s*$', L[i + 1])
        if d:
            pair = (c['f1'], d['f2'])
            tgt = next((t for t, p in PAIRS.items() if p == pair), None)
            # `new T { ... }` around it: replace the whole initializer expression
            j = i - 1
            while j >= 0 and L[j].strip() in ('{',): j -= 1
            hdr = re.search(r'new (\w+)\s*$', L[j]) if j >= 0 else None
            if tgt and hdr and hdr.group(1) == tgt and i + 2 < len(L) and L[i + 2].strip().startswith('}'):
                rhs = c['e'] if src_t == tgt else (f"{c['e']}.{single[src_t][0]}" if src_t in single and simple(single[src_t][1]) == tgt else None)
                if rhs:
                    close = L[i + 2].strip()[1:]
                    L[j] = L[j][:hdr.start()] + rhs + close
                    del L[j + 1:i + 3]
                    return 1
    return 0


def main():
    if not os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
        print('029: SKIPPED - needs unity/PortT3'); return
    single = dict(SINGLE); single.update(studio_single_fields())
    single = {k: v for k, v in single.items() if v}
    total = 0
    for rnd in range(1, 5):
        changed = 0
        for f, lines in gate_sites().items():
            if not os.path.isabs(f) or not os.path.exists(f): continue
            L = open(f, encoding='utf-8').read().split('\n')
            for ln in sorted(lines, reverse=True):
                i = ln - 1
                if i >= len(L): continue
                for kind, src_t, dst_t, col in lines[ln]:
                    if kind == 'conv' and dst_t in ('int', 'uint'):
                        k = fold_pairs(L, i, src_t, single)
                        if not k and i > 0: k = fold_pairs(L, i - 1, src_t, single)
                        if k: changed += k; break
                    if kind == 'shr':
                        k = fold_pairs(L, i - 1, src_t, single) if i > 0 else 0
                        if k: changed += k; break
                        new, k = rewrite_line(L[i], src_t, single, col)
                        if k: L[i] = new; changed += k; break
                    if kind == 'conv':
                        new, k = rewrite_line(L[i], src_t, single, col)
                        if k: L[i] = new; changed += k; break
            open(f, 'w', encoding='utf-8', newline='').write('\n'.join(L))
        total += changed
        print(f'029: round {rnd}: {changed}')
        if not changed: break
    print(f'029: register-struct sites rewritten {total}')


if __name__ == '__main__':
    main()
