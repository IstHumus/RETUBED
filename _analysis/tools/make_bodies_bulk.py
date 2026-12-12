"""Write the #135 body table for a whole recovered assembly: every gapped method with exactly one reference
counterpart, except constructors (field initializers), compiler-generated members and a hand list.

usage: python _analysis/tools/make_bodies_bulk.py <asm dir in the tree> <reference root> [--skip File.Method/n,...]
       [--skip-file File,...] [--table PATH] [--append]
The hand list is for methods whose game version differs from the reference (checked with sbs_check / sbs_refstrings /
the API diff); they are recovered by hand in their own patches.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from side_by_side import methods
from make_bodies import ptypes_of, preprocess, rename, sig_regex, ROOT, static_initializers, class_span
from sbs_survey import ref_index
sys.path.insert(0, os.path.join(ROOT, 'port'))
import gamever


def gen_arity(body, name):
    """Number of generic parameters of a method (from its signature)."""
    sig = body.split('{', 1)[0]
    m = re.search(re.escape(name) + r'\s*<([^>(]*)>\s*\(', sig)
    return 0 if not m else m.group(1).count(',') + 1


def nested_types(text):
    """Names of the nested types declared in a recovered file (their constructors are by hand)."""
    names = re.findall(r'(?m)^\t\t(?:(?:public|private|internal|protected|static|sealed|abstract|readonly)\s+)*(?:class|struct)\s+(\w+)', text)
    return set(names)


def enclosing(text, body):
    """The innermost type declaration that contains body."""
    pos = text.find(body)
    best = None
    sys.path.insert(0, os.path.join(ROOT, 'port', 'patches'))
    from _lib import _block_end
    for m in re.finditer(r'\b(?:class|struct)\s+(\w+)[^{;]*\{', text):
        if m.start() > pos: break
        end = _block_end(text, m.end() - 1)
        if end > pos: best = m.group(1)
    return best


def main():
    a = sys.argv[1:]
    asm_dir, ref_root = a[0], a[1]
    skip = set(a[a.index('--skip') + 1].split(',')) if '--skip' in a else set()
    skipf = set(a[a.index('--skip-file') + 1].split(',')) if '--skip-file' in a else set()
    table = a[a.index('--table') + 1] if '--table' in a else os.path.join(ROOT, 'port', 'patches', f'135_sirenix_bodies.{gamever.VERSION}.cs.txt')
    tree = os.path.normpath(os.path.join(asm_dir, '..'))
    idx = ref_index(ref_root)
    # --errlog LOG: also take methods with compile errors (lines from a ugate log of a tree with the same text)
    errlines = {}
    for i, x in enumerate(a):
        if x == '--errlog':
            for l in open(a[i + 1], encoding='utf-8', errors='replace'):
                m = re.match(r'^(.+?)\((\d+),\d+\): error', l.strip())
                if m:
                    rel_e = os.path.relpath(os.path.abspath(m.group(1)), os.path.abspath(tree)).replace(os.sep, '/')
                    errlines.setdefault(rel_e, set()).add(int(m.group(2)))
    out = []; stats = {'taken': 0, 'ctor': 0, 'noref': 0, 'skipped': 0, 'cg': 0}
    for f in sorted(glob.glob(os.path.join(asm_dir, '**', '*.cs'), recursive=True)):
        name = os.path.splitext(os.path.basename(f))[0]
        cls = name.split('_')[0]
        arity = int(name.split('_')[1]) if '_' in name and name.split('_')[1].isdigit() else 0
        if name in skipf or cls in skipf: continue
        rec = open(f, encoding='utf-8').read()
        rel = os.path.relpath(f, tree).replace(os.sep, '/')
        el = errlines.get(rel, set())

        def has_err(b):
            if not el: return False
            start = rec.find(b); first = rec.count('\n', 0, start) + 1; last = first + b.count('\n')
            return any(first <= x <= last for x in el)
        allm = methods(rec)
        gm = [(n, c, b) for (n, c, b) in allm if '__Rewind' in b or has_err(b)]
        # a gapped iterator class (CG_Name_d__N) or lambda (CG_Name_b__N) is fixed by taking its owner method Name from the
        # reference (yield / lambda form); the recovered class is then unreferenced and dropped by the table applier
        owners = set()
        for (n, c, b) in gm:
            enc = enclosing(rec, b) or ''
            mm = re.match(r'CG_(\w+?)_d__\d+$', enc)
            if mm: owners.add(mm.group(1))
            mm = re.match(r'CG_(\w+?)_b__\d+(?:_\d+)?$', n)
            if mm: owners.add(mm.group(1))
        gm += [(n, c, b) for (n, c, b) in allm
               if n in owners and (n, c, b) not in gm and not (enclosing(rec, b) or '').startswith('CG_')]
        if not gm: continue
        refm = []
        for rf in idx.get(cls, []):
            rt = rename(preprocess(open(rf, encoding='utf-8-sig').read()))
            sp = class_span(rt, cls, arity)          # only the class's own members (a file may hold several classes)
            refm += methods(rt[sp[0]:sp[1]] if sp else rt)
        for n, c, b in gm:
            key = f'{cls}.{n}/{c}'
            if key in skip or f'{cls}.{n}' in skip: stats['skipped'] += 1; continue
            if n == cls:
                sigline = b.split('{', 1)[0]
                if re.search(r'\bstatic\b', sigline) and c == 0 and f'{cls}.cctor' not in skip:
                    # static constructor = the reference's static field initializers (in order) + its static ctor body
                    reftext = '\n'.join(rename(preprocess(open(rf, encoding='utf-8-sig').read())) for rf in idx.get(cls, []))
                    inits = static_initializers(reftext, cls, arity)
                    rcc = [rb for (rn, rc, rb) in refm if rn == n and rc == 0 and re.search(r'\bstatic\b', rb.split('{', 1)[0])]
                    if len(rcc) > 1: stats['noref'] += 1; continue
                    inner = ''
                    if rcc:
                        rb = rcc[0]; inner = rb[rb.index('{') + 1:rb.rindex('}')]
                    if not inits and not inner.strip(): stats['noref'] += 1; continue
                    rx = sig_regex(b)
                    if len(re.findall(rx, rec)) != 1: stats['noref'] += 1; continue
                    text = f'static {cls}()\n{{\n' + ''.join(f'\t{x}\n' for x in inits) + inner + '\n}'
                    # guard: every static field the game's cctor assigns must be assigned by the new one too
                    sfields = set(re.findall(r'(?m)^\t\t(?:(?:private|public|internal|protected|static|readonly)\s+)*static\s+(?:readonly\s+)?[\w.<>\[\], ?]+?\s+(\w+)\s*;', rec))
                    got = set(re.findall(r'(?m)^\s*(\w+)\s*=[^=]', b)) & sfields
                    new = set(re.findall(r'\b(\w+)\s*=[^=]', text)) & sfields
                    if got - new:
                        print(f'  cctor {rel}: the game assigns {sorted(got - new)} that the reference does not - hand repair')
                        stats['noref'] += 1; continue
                    text = re.sub(r'(?m)^((?: {4})+)', lambda m: '\t' * (len(m.group(1)) // 4), text)
                    out.append(f'//== FILE {rel}\n//== METHOD {rx}\n{text.rstrip()}\n')
                    stats['cctor'] = stats.get('cctor', 0) + 1
                    continue
                stats['ctor'] += 1; continue
            if n.startswith('CG_') or n.startswith('CG__'): stats['cg'] += 1; continue
            if n in nested_types(rec):
                stats['ctor'] += 1; print(f'  nested-type constructor, by hand: {rel} {n}/{c}'); continue
            if n in ('MoveNext', 'Dispose', 'Reset', 'GetEnumerator', 'Current') and enclosing(rec, b) != cls:
                stats['cg'] += 1; print(f'  member of nested type {enclosing(rec, b)}, by hand: {rel} {n}/{c}'); continue
            cands = [rb for (rn, rc, rb) in refm if rn == n and rc == c]
            if len(cands) > 1: cands = [rb for rb in cands if ptypes_of(rb) == ptypes_of(b)]
            if len(cands) > 1: cands = [rb for rb in cands if gen_arity(rb, n) == gen_arity(b, n)]
            if len(cands) != 1:
                stats['noref'] += 1; print(f'  {len(cands)} reference candidates: {rel} {n}/{c}'); continue
            rx = sig_regex(b)
            if len(re.findall(rx, rec)) != 1: stats['noref'] += 1; print(f'  ambiguous signature: {rel} {n}/{c}'); continue
            text = cands[0]
            text = re.sub(r'(?m)^((?: {4})+)', lambda m: '\t' * (len(m.group(1)) // 4), text)
            out.append(f'//== FILE {rel}\n//== METHOD {rx}\n{text.rstrip()}\n')
            stats['taken'] += 1
    mode = 'a' if '--append' in a else 'w'
    with open(table, mode, encoding='utf-8', newline='\n') as fh:
        for o in out: fh.write(o)
    print(stats, '->', table)


if __name__ == '__main__':
    main()
