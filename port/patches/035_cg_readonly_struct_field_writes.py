"""Compiler-guided (see port/REPAIRS.md #035): readonly studio structs written field by field -> constructor call.

IL2CPP inlined the constructors of the studio's readonly structs (ProjectileEvent, ...), so the recovered code
builds them with one store per field - CS0191/CS1648/CS0192 in C#. A run of consecutive stores to one variable
    v.A = a;  v.B = b;  v.Hit.point = p;  PortRaw.Of(ref v.Hit).m_UV = uv;  ...
becomes
    RaycastHit v__Hit = v.Hit;  v__Hit.point = p;  ...Of(ref v__Hit).m_UV = uv;
    v = new T(a, b, ..., v__Hit, ...);          // fields not stored in the run keep their value: v.F
when T has a constructor that only copies each parameter into the field of the same name (checked) and the stored
field names identify T uniquely. Only runs containing a line the compiler reports are touched.
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
TAG = 'REPAIRED (port/REPAIRS.md #035)'
CODES = {'CS0191', 'CS1648', 'CS0192'}
norm = lambda n: n.lower().replace('_', '')


def readonly_structs():
    out = {}
    decl = re.compile(r'\breadonly struct (\w+)')
    for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
        s = open(f, encoding='utf-8').read()
        for m in decl.finditer(s):
            name = m.group(1)
            o = s.index('{', m.end()); z = _block_end(s, o); body = s[o:z]
            fields = re.findall(r'^\t+(?:public|internal|private) readonly ([\w.<>\[\]]+) (\w+);', body, re.M)
            if not fields: continue
            fnames = [n for _, n in fields]
            best = None
            for cm in re.finditer(r'public ' + name + r'\(([^)]*)\)\s*\{', body):
                params = [p.strip().split()[-1] for p in cm.group(1).split(',') if p.strip()]
                if len(params) != len(fnames): continue
                cb = body[cm.end():_block_end(body, cm.end() - 1) - 1]
                stmts = [l.strip() for l in cb.split('\n') if l.strip()]
                pairs = {}
                ok = True
                for st in stmts:
                    mm = re.match(r'^(?:this\.)?(\w+) = (\w+);$', st)
                    if not mm or mm.group(1) not in fnames or mm.group(2) not in params: ok = False; break
                    pairs[mm.group(1)] = mm.group(2)
                if ok and len(pairs) == len(fnames) and all(norm(f) == norm(p) for f, p in pairs.items()):
                    best = [next(f for f, p in pairs.items() if p == prm) for prm in params]   # field per parameter, in order
            if best: out[name] = dict(order=best, types=dict((n, t) for t, n in fields))
    return out


def gate_lines():
    import ugate
    out = os.path.join(tempfile.gettempdir(), 'port035_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    dag = ugate.dag_dir(); ok = set(); res = {}
    for asm in ugate.ORDER:
        rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
        if rc == 0 and not errs: ok.add(asm)
        for fn, ln, col, code, msg in errs:
            if code in CODES: res.setdefault(fn, set()).add(int(ln))
    return res


STORE = re.compile(r'^(?P<ind>[ \t]*)(?:(?P<raw>global::Footlong\.PortCompat\.PortRaw_\w+)\.Of\(ref (?P<v1>[\w@]+)\.(?P<f1>\w+)\)\.(?P<s1>\w+)'
                   r'|(?P<v>[\w@]+)\.(?P<f>\w+)(?:\.(?P<s>\w+))?) = (?P<e>.+);\s*(?://.*)?$')


def main():
    if not os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
        print('035: SKIPPED - needs unity/PortT3'); return
    types = readonly_structs()
    total = 0
    for rnd in range(3):
        changed = 0
        for fn, lines in gate_lines().items():
            L = open(fn, encoding='utf-8').read().split('\n')
            done_runs = set()
            for ln in sorted(lines, reverse=True):
                i = ln - 1
                m = STORE.match(L[i]) if i < len(L) else None
                if not m: continue
                var = m['v'] or m['v1']
                # extend the run over consecutive stores to the same variable
                a = i
                while a - 1 >= 0 and (STORE.match(L[a - 1]) and (STORE.match(L[a - 1])['v'] or STORE.match(L[a - 1])['v1']) == var): a -= 1
                z = i
                while z + 1 < len(L) and (STORE.match(L[z + 1]) and (STORE.match(L[z + 1])['v'] or STORE.match(L[z + 1])['v1']) == var): z += 1
                if (a, z) in done_runs: continue
                stores = [STORE.match(L[k]) for k in range(a, z + 1)]
                fields = {(x['f'] or x['f1']) for x in stores}
                cands = [t for t, d in types.items() if fields <= set(d['order'])]
                if len(cands) != 1: continue
                T = types[cands[0]]
                ind = stores[0]['ind']
                pre, args = [], {}
                temps = {}
                for x in stores:
                    f = x['f'] or x['f1']; sub = x['s'] or x['s1']
                    if sub is None:
                        args[f] = x['e']
                    else:
                        t = temps.setdefault(f, f'{var}__{f}')
                        if len(temps) and t not in [p.split(' ')[1] for p in pre if p.startswith(T['types'][f] + ' ')]:
                            pre.append(f'{T["types"][f]} {t} = {var}.{f};')
                        pre.append(f'{x["raw"]}.Of(ref {t}).{sub} = {x["e"]};' if x['raw'] else f'{t}.{sub} = {x["e"]};')
                for f, t in temps.items(): args[f] = t
                call = f'{var} = new {cands[0]}(' + ', '.join(args.get(f, f'{var}.{f}') for f in T['order']) + f'); // {TAG}: inlined constructor'
                L[a:z + 1] = [ind + p for p in pre] + [ind + call]
                done_runs.add((a, z)); changed += 1
            open(fn, 'w', encoding='utf-8', newline='').write('\n'.join(L))
        total += changed
        print(f'035: round {rnd + 1}: {changed}')
        if not changed: break
    print(f'035: readonly struct field-wise stores folded into constructors {total}')


if __name__ == '__main__':
    main()
