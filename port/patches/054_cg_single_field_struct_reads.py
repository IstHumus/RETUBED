"""Compiler-guided (see port/REPAIRS.md #054): a one-field studio struct read as the primitive held in its register.

IL2CPP keeps a struct with one field in a register, and Rewind casts the struct to the register's type:
`(byte)P_1` where P_1 is a `ref <>c__DisplayClass40_0 { bool value; }` (a local function's closure), `(uint)obj` for a
closure holding an int. The cast is CS0030; the value is the field: `(byte)P_1` -> `(P_1.value ? (byte)1 : (byte)0)`,
`(uint)obj` -> `(uint)obj.f`. Only structs declared in the recovered source with exactly one instance field, only at
the reported column. (#029 does the same for a fixed list of engine/ECS structs.)
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
PRIM = {'byte', 'sbyte', 'short', 'ushort', 'int', 'uint', 'long', 'ulong', 'float', 'double', 'nint', 'nuint', 'char'}
MSG = re.compile(r"Cannot convert type '(?P<A>[^']+)' to '(?P<B>[^']+)'")
STRUCT = re.compile(r'(?m)^(?P<i>\t+)(?:\[[^\n]*\]\s*)*(?:(?:public|private|internal|protected|readonly|unsafe|partial)\s+)*struct (?P<n>\w+)[^\n{]*\n(?P=i)\{')
FIELD = re.compile(r'(?m)^\t+(?:\[[^\n]*\]\s*)*(?:(?:public|private|internal|protected|readonly|volatile)\s+)+(?!static|const)(?P<t>[\w.<>\[\],? ]+?) (?P<f>\w+)(?: = [^;\n]+)?;')


def one_field_structs():
    from _lib import _block_end
    res = {}
    for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
        s = open(f, encoding='utf-8').read()
        if 'struct ' not in s: continue
        for m in STRUCT.finditer(s):
            try: end = _block_end(s, m.end() - 1)
            except ValueError: continue
            body = s[m.end():end - 1]
            # only the struct's own members (drop nested type bodies)
            depth, own, i = 0, [], 0
            for line in body.split('\n'):
                if depth == 0: own.append(line)
                depth += line.count('{') - line.count('}')
            fields = [x for x in FIELD.finditer('\n'.join(own)) if not re.search(r'\bstatic\b|\bconst\b', x.group(0))]
            if len(fields) == 1:
                res.setdefault(m['n'], set()).add((fields[0]['t'].strip(), fields[0]['f']))
    return {k: v.pop() for k, v in res.items() if len(v) == 1}


def main():
    if not os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
        print('054: SKIPPED - needs unity/PortT3'); return
    import ugate
    structs = one_field_structs()
    total = 0
    for rnd in range(3):
        out = os.path.join(tempfile.gettempdir(), 'port054_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
        dag = ugate.dag_dir(); ok = set(); sites = {}
        for asm in ugate.ORDER:
            rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
            if rc == 0 and not errs: ok.add(asm)
            for fn, ln, col, code, msg in errs:
                if code != 'CS0030': continue
                m = MSG.search(msg)
                if not m or m['B'] not in PRIM: continue
                sname = re.sub(r'<.*>', '', m['A']).split('.')[-1]
                if sname not in structs: continue
                sites.setdefault(fn, []).append((int(ln), int(col), m['B'], structs[sname]))
        n = 0
        for fn, items in sites.items():
            L = open(fn, encoding='utf-8').read().split('\n')
            for ln, col, B, (ftype, fname) in sorted(set(items), reverse=True):
                line = L[ln - 1]; c = col - 1
                mm = re.compile(r'\(' + re.escape(B) + r'\)(?P<v>[\w@]+(?:\.[\w@]+)*)(?![\w.(\[])').match(line, c)
                if not mm: continue
                v = mm['v']
                if ftype == 'bool': new = f'({v}.{fname} ? ({B})1 : ({B})0)'
                elif ftype == 'float' and B not in ('float', 'double'): new = f'({B})(uint)BitConverter.SingleToInt32Bits({v}.{fname})'   # float in an int register: its bits
                elif ftype == 'double' and B not in ('float', 'double'): new = f'({B})BitConverter.DoubleToInt64Bits({v}.{fname})'
                else: new = f'({B}){v}.{fname}'
                L[ln - 1] = line[:c] + new + line[mm.end():]; n += 1
            open(fn, 'w', encoding='utf-8', newline='').write('\n'.join(L))
        total += n
        if n == 0: break
    print(f'054: one-field struct register reads {total}')


if __name__ == '__main__':
    main()
