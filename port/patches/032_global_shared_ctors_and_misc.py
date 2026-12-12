"""Global (see port/REPAIRS.md #032): fully-shared generic constructors, mis-parenthesized operands, padding stores.

* Generic struct constructors compiled with full generic sharing (QueryAnd/QueryOr/QueryNot/SortedWith/...): their
  bodies are only Rewind noise (klass/frame/Memcpy/WriteInstanceFieldData) - the real work is storing each parameter
  into the field of the same name (`a` -> `_a`, `query` -> `_query`, `comparer` -> `Comparer`). Rebuilt when every
  parameter maps to exactly one field and the body has no other statement (CS0171 in the real compile).
* `(x < s).F` / `(x / s).F` where s is a struct: Rewind put the member access outside the parentheses -> `x < s.F`
  (compiler-guided: only CS0019 sites, `(a + b).magnitude` elsewhere is legitimate).
* `u.padding = ...;` on UnsafeList: an always-zero alignment field (readonly); the field-wise copy's store is dropped.
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
TAG = 'REPAIRED (port/REPAIRS.md #032)'
NOISE = re.compile(r'^\s*(?:__Rewind\.(?:Note|Effect)\(.*\);|(?:long|ulong|int|byte|uint) \w+(?: = .*)?;|\w+ = .*__Rewind\.Opaque.*;|'
                   r'if \(.*__Rewind\.Opaque.*\)|if \(\(\w+ & 1\) == 0\)|else|\{|\}|)\s*$')
CTOR = re.compile(r'^(?P<ind>\t+)public (?P<name>\w+)\((?P<params>[^)]*)\)\n(?P=ind)\{', re.M)
FIELD = re.compile(r'^\t+(?:(?:public|private|internal|readonly)\s+)+(?P<type>[\w.<>\[\]]+)\s+(?P<name>\w+);', re.M)

stats = dict(ctors=0, padding=0, parens=0)
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    if 'shared' in s or 'Klass value used as data' in s or 'WriteInstanceFieldData' in s:
        fields = [m['name'] for m in FIELD.finditer(s)]
        for m in reversed(list(CTOR.finditer(s))):
            o = m.end() - 1; z = _block_end(s, o)
            body = s[o + 1:z - 1]
            if '__Rewind.Note' not in body or not all(NOISE.match(l) for l in body.split('\n')): continue
            params = [p.strip().split()[-1] for p in m['params'].split(',') if p.strip()]
            norm = lambda n: n.lower().lstrip('_')
            mapping = []
            for p in params:
                cand = [fl for fl in fields if norm(fl) == norm(p)]
                if len(cand) != 1: mapping = None; break
                mapping.append((cand[0], p))
            if not mapping: continue
            ind = m['ind'] + '\t'
            new = f'\n{ind}// {TAG}: fully-shared generic constructor rebuilt (stores its parameters)\n' + \
                  ''.join(f'{ind}this.{fl} = {p};\n' for fl, p in mapping) + m['ind']
            s = s[:o + 1] + new + s[z - 1:]
            stats['ctors'] += 1
    s, n = re.subn(r'(?m)^[ \t]*[\w.@]+\.padding = [^;\n]+;[^\n]*\n', '', s); stats['padding'] += n
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)

if os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
    import ugate
    out = os.path.join(tempfile.gettempdir(), 'port032_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    dag = ugate.dag_dir(); ok = set(); sites = {}
    for asm in ugate.ORDER:
        rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
        if rc == 0 and not errs: ok.add(asm)
        for fn, ln, col, code, msg in errs:
            if code == 'CS0019': sites.setdefault(fn, set()).add(int(ln))
    for fn, lines in sites.items():
        L = open(fn, encoding='utf-8').read().split('\n')
        for ln in lines:
            new, n = re.subn(r'\((?P<x>[\w.@]+|\d+(?:\.\d+)?f?) (?P<op><=|>=|<|>|==|!=|\*|/|\+|-) (?P<y>[\w@]+)\)\.(?P<f>[A-Za-z_]\w*)\b(?!\()',
                             lambda m: f"{m['x']} {m['op']} {m['y']}.{m['f']}", L[ln - 1])
            if n: L[ln - 1] = new; stats['parens'] += n
        open(fn, 'w', encoding='utf-8', newline='').write('\n'.join(L))
print('032:', stats)
