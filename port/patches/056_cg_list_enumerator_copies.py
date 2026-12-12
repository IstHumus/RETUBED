"""List<T>.Enumerator copies done field by field (see port/REPAIRS.md #056), compiler-guided re-typing.

A foreach over a List<T> copies the GetEnumerator() result into the enumerator variable; IL2CPP inlined that struct
copy and Rewind wrote it through the List enumerator mirror (#028):
    S = (List<object>.Enumerator)list.GetEnumerator();      // optional: S a scratch slot
    List<X> l = Of(ref S)._list; int i = Of(ref S)._index; int v = Of(ref S)._version;
    Of(ref D)._current = S.Current; Of(ref D)._list = (List<object>)(object)l; Of(ref D)._index = i; Of(ref D)._version = v;
-> `D = S;` (or `D = list.GetEnumerator();` when S was only a scratch copy of it). D is often declared with the
shared `List<object>.Enumerator` type; the compiler then reports the real type (CS0029 at the new assignment) and the
declaration of D is re-typed to it.
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
TAG = '// REPAIRED (port/REPAIRS.md #056)'
OF = r'global::Footlong\.PortCompat\.PortRaw_\w+\.Of\(ref (?P<{n}>[\w@.]+)\)'
DSTORE = re.compile(r'(?m)^[ \t]*' + OF.format(n='D') + r'\.(?P<f>_list|_index|_version|_current) = (?P<val>[^;\n]+);[ \t]*\n')
stats = dict(folds=0, scratch=0, retyped=0)


def source_of(val, field, lines_text):
    """The enumerator S a stored value comes from: `Of(ref S)._f`, `S.Current`, or a temp initialized from them."""
    val = re.sub(r'^\((?:List<object>|object)\)(?:\(object\))?', '', val.strip())
    m = re.fullmatch(OF.format(n='S') + r'\._\w+', val)
    if m: return m['S']
    m = re.fullmatch(r'([\w@.]+)\.Current', val)
    if m: return m.group(1)
    if re.fullmatch(r'[\w@]+', val):
        t = re.search(r'(?m)^[ \t]*[\w.<>, ]+ ' + re.escape(val) + r' = (?P<rhs>[^;\n]+);', lines_text)
        if t: return source_of(t['rhs'], field, '')
    return None


def fold_file(s):
    out = s; pos = 0
    while True:
        m = DSTORE.search(out, pos)
        if not m: return out
        D = m['D']
        # the run of stores into D (4 fields) within the next lines
        start = m.start(); i = start; stores = []
        window_end = start
        for _ in range(12):
            mm = DSTORE.match(out, i)
            if mm and mm['D'] == D: stores.append(mm); i = mm.end(); window_end = i; continue
            e = out.find('\n', i)
            if e < 0: break
            i = e + 1
        fields = {x['f'] for x in stores}
        if fields != {'_list', '_index', '_version', '_current'}:
            pos = m.end(); continue
        before = out[max(0, start - 1500):start]
        srcs = {source_of(x['val'], x['f'], before) for x in stores}
        srcs.discard(None)
        if len(srcs) != 1:
            pos = m.end(); continue
        S = srcs.pop()
        rhs = S
        # S only a scratch copy of `(shared)EXPR` assigned just before: use EXPR
        sm = list(re.finditer(r'(?m)^(?P<i>[ \t]*)' + re.escape(S) + r' = \((?P<cast>[\w.<>, ]*<object[\w.<>, ]*)\)(?P<expr>[^;\n]+);[ \t]*\n', before))
        cut = None
        if sm:
            last = sm[-1]
            between = before[last.end():]
            if re.search(r'^(?:[ \t]*[^\n]*\n){0,6}$', between):
                rhs = last['expr']; cut = (max(0, start - 1500) + last.start(), max(0, start - 1500) + last.end())
                stats['scratch'] += 1
        ind = re.match(r'[ \t]*', out[start:]).group(0)
        new_lines = out[start:window_end]
        for x in reversed(stores):
            a, b = x.start() - start, x.end() - start
            new_lines = new_lines[:a] + new_lines[b:]
        rep = f'{ind}{D} = {rhs}; {TAG}\n' + new_lines
        out = out[:start] + rep + out[window_end:]
        if cut:   # the scratch assignment `S = (shared)EXPR;` is gone: D now takes EXPR directly
            out = out[:cut[0]] + out[cut[1]:]
        stats['folds'] += 1
        pos = 0


VAR_DECL = re.compile(r'(?m)^(?P<i>[ \t]*)[\w.]+<object(?:, object)*>(?:\.\w+)*\.Enumerator (?P<v>\w+) = \([\w.]+<object(?:, object)*>(?:\.\w+)*\.Enumerator\)(?P<e>[^;\n]+\.GetEnumerator\(\));')


def main():
    for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
        s = open(f, encoding='utf-8').read()
        # `List<object>.Enumerator e = (List<object>.Enumerator)list.GetEnumerator();` -> `var e = list.GetEnumerator();`
        s2, k = VAR_DECL.subn(lambda m: f"{m['i']}var {m['v']} = {m['e']}; {TAG}", s)
        if k: stats['var'] = stats.get('var', 0) + k; open(f, 'w', encoding='utf-8', newline='').write(s2); s = s2
        if '._version = ' not in s: continue
        t = fold_file(s)
        if t != s: open(f, 'w', encoding='utf-8', newline='').write(t)
    if os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
        import ugate
        out = os.path.join(tempfile.gettempdir(), 'port056_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
        dag = ugate.dag_dir(); ok = set(); sites = {}
        for asm in ugate.ORDER:
            rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
            if rc == 0 and not errs: ok.add(asm)
            for fn, ln, col, code, msg in errs:
                m = re.search(r"Cannot implicitly convert type '(?P<A>[^']+)' to '(?P<B>[^']+)'", msg)
                if code == 'CS0029' and m and '<object' in m['B']:
                    sites.setdefault(fn, []).append((int(ln), m['A'], m['B']))
        for fn, items in sites.items():
            s = open(fn, encoding='utf-8').read(); L = s.split('\n')
            for ln, A, B in items:
                line = L[ln - 1]
                if TAG not in line: continue
                D = re.match(r'[ \t]*([\w@.]+) = ', line).group(1).split('.')[-1]
                Bsrc = re.sub(r'(?:System\.Collections\.Generic\.)', '', B)
                Asrc = re.sub(r'(?<![\w.:])(?=(?:System|Footlong|UnityEngine|Unity|Habrador_Computational_Geometry)\.)', 'global::', A)
                text = '\n'.join(L)
                text, k = re.subn(r'(?m)^(?P<p>[ \t]*(?:(?:public|private|internal|protected)\s+)?)' + re.escape(Bsrc) + r'(?P<q> ' + re.escape(D) + r'\s*[;=])', lambda mm: mm['p'] + Asrc + mm['q'], text, count=1)
                if k: stats['retyped'] += 1; L = text.split('\n')
            open(fn, 'w', encoding='utf-8', newline='').write('\n'.join(L))
    print('056:', stats)


if __name__ == '__main__':
    main()
