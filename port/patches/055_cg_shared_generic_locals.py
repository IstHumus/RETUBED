"""Compiler-guided (see port/REPAIRS.md #055): locals/fields typed with the shared `<object>` instantiation.

Rewind types a variable that holds e.g. a List<StoreShelf>.Enumerator with the shared code's type
List<object>.Enumerator and casts on assignment: `enumerator = (List<object>.Enumerator)shelves.GetEnumerator();`
(CS0030). The variable's real type is the one the compiler reports as the source type: the declaration (local or
state-machine field) is re-typed and the cast dropped. Skipped when the variable receives two different real types
(a reused stack slot - hand repair) or the reported type is an IL2CPP artifact (System.Int32Enum, tuples).
"""
import os, re, sys, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
MSG = re.compile(r"Cannot convert type '(?P<A>[^']+)' to '(?P<B>[^']+)'")


def qualify(t):
    """Compiler type name -> source text that binds anywhere: namespace-qualified names get `global::`."""
    return re.sub(r'(?<![\w.:])(?=(?:System|Footlong|UnityEngine|Unity|Habrador_Computational_Geometry|TMPro|FMOD|FMODUnity|I2|DG|Sirenix)\.)', 'global::', t)


def main():
    if not os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
        print('055: SKIPPED - needs unity/PortT3'); return
    import ugate
    out = os.path.join(tempfile.gettempdir(), 'port055_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    dag = ugate.dag_dir(); ok = set(); sites = {}
    for asm in ugate.ORDER:
        rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
        if rc == 0 and not errs: ok.add(asm)
        for fn, ln, col, code, msg in errs:
            if code != 'CS0030': continue
            m = MSG.search(msg)
            if not m or '<object' not in m['B'] or 'Int32Enum' in m['A'] or m['A'].startswith('('): continue
            sites.setdefault(fn, []).append((int(ln), int(col), m['A'], m['B']))
    n = 0
    for fn, items in sites.items():
        s = open(fn, encoding='utf-8').read()
        L = s.split('\n')
        by_var = {}
        for ln, col, A, B in items:
            line = L[ln - 1]; c = col - 1
            mm = re.compile(r'\((?P<cast>[^()]*(?:\([^()]*\))?[^()]*)\)').match(line, c)
            if not mm: continue
            pre = line[:c]
            vm = re.search(r'(?:(?P<decl>[\w.<>, ]+) )?(?P<v>[\w@]+) = $', pre)
            if not vm: continue
            by_var.setdefault(vm['v'], []).append((ln, c, mm.end(), A, mm['cast'], vm['decl']))
        for v, uses in by_var.items():
            reals = {u[3] for u in uses}
            if len(reals) != 1: continue        # a reused slot: two real types
            A = qualify(reals.pop()); cast = uses[0][4]
            # declaration: on one of the lines, or elsewhere as `cast v;` / `cast v = ...;` / a field
            decl_done = False
            for ln, c, e, _, _, decl in uses:
                if decl and decl.strip() == cast:
                    line = L[ln - 1]; k = line.rfind(decl, 0, c)
                    L[ln - 1] = line[:k] + A + line[k + len(decl):]; decl_done = True
            if not decl_done:
                pat = re.compile(r'(?m)^(?P<pre>[ \t]*(?:(?:public|private|internal|protected)\s+)?)' + re.escape(cast) + r'(?P<post> ' + re.escape(v) + r'\s*[;=])')
                text = '\n'.join(L)
                text, k = pat.subn(lambda mm: mm['pre'] + A + mm['post'], text, count=1)
                if not k: continue
                L = text.split('\n')
            for ln, c, e, _, _, _ in sorted(uses, key=lambda u: (u[0], u[1]), reverse=True):
                line = L[ln - 1]
                # drop the cast `(cast)` at column c (the declaration rewrite above may have shifted the column)
                k = line.find('(' + cast + ')', max(0, c - 200))
                if k >= 0: L[ln - 1] = line[:k] + line[k + len(cast) + 2:]; n += 1
        open(fn, 'w', encoding='utf-8', newline='').write('\n'.join(L))
    print(f'055: shared-generic variables re-typed, casts dropped {n}')


if __name__ == '__main__':
    main()
