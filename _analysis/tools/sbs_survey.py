"""Survey: for every recovered file with gapped methods, find the reference file of its type and classify each gapped
method (sbs_check rules, Rewind placeholder strings ignored).

usage: python _analysis/tools/sbs_survey.py <tree>/<asm> <reference root> [--verbose] [--file NAME]
  OK    reference strings all present, reference calls all present (or inlined helpers), recovered strings all in ref
  DIFF  something differs (printed with --verbose)
  NOREF no reference method / file
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from side_by_side import methods
from make_bodies import ptypes_of, RENAME, preprocess, rename

STR = re.compile(r'"((?:[^"\\]|\\.)*)"')
CALL = re.compile(r'\b([A-Z]\w*)\s*(?:<[^<>()]*>)?\(')
NOISE_CALLS = {'NullReferenceException', 'InvalidCastException', 'IndexOutOfRangeException', 'Opaque', 'Effect', 'Reference',
               'Note', 'MethodImpl', 'AsPointer', 'Add', 'Equals', 'Fail', 'ReadEntireStreamToBuffer', 'Concat', 'ToString',
               'Int32BitsToSingle', 'Int64BitsToDouble', 'SingleToInt32Bits', 'DoubleToInt64Bits', 'GetTypeFromHandle',
               'DebuggerHidden', 'CompilerGenerated', 'IteratorStateMachine', 'Dispose', 'MoveNext', 'GetEnumerator',
               'Enter', 'Exit', 'ReferenceEquals'}


def info(body):
    b = re.sub(r'__Rewind\.\w+(?:<[^>]*>)?\("(?:[^"\\]|\\.)*"\)', '', body)
    b = re.sub(r'//[^\n]*', '', b)
    b = re.sub(r'(?s)/\*.*?\*/', '', b)
    strs = {x for x in STR.findall(b)}
    calls = set(CALL.findall(b))
    return strs, calls


def ref_index(root):
    idx = {}
    for f in glob.glob(os.path.join(root, '**', '*.cs'), recursive=True):
        t = open(f, encoding='utf-8-sig').read()
        for m in re.finditer(r'\b(?:class|struct|interface)\s+(\w+)', t):
            if f not in idx.setdefault(m.group(1), []): idx[m.group(1)].append(f)
    return idx


def main():
    a = sys.argv[1:]
    asm_dir, ref_root = a[0], a[1]
    verbose = '--verbose' in a
    onlyf = a[a.index('--file') + 1] if '--file' in a else None
    idx = ref_index(ref_root)
    tot = {'OK': 0, 'DIFF': 0, 'NOREF': 0}
    for f in sorted(glob.glob(os.path.join(asm_dir, '**', '*.cs'), recursive=True)):
        name = os.path.splitext(os.path.basename(f))[0]
        if onlyf and name != onlyf: continue
        rec = open(f, encoding='utf-8').read()
        gm = [(n, c, b) for (n, c, b) in methods(rec) if '__Rewind' in b]
        if not gm: continue
        cls = name.split('_')[0]
        reffiles = idx.get(cls, [])
        refm = []
        for rf in reffiles:
            t = preprocess(open(rf, encoding='utf-8-sig').read())
            t = rename(t)
            refm += methods(t)
        res = {'OK': [], 'DIFF': [], 'NOREF': []}
        for n, c, b in gm:
            cands = [rb for (rn, rc, rb) in refm if rn == n and rc == c]
            if len(cands) > 1: cands = [rb for rb in cands if ptypes_of(rb) == ptypes_of(b)]
            if len(cands) != 1:
                res['NOREF'].append(f'{n}/{c}'); continue
            s1, c1 = info(b); s2, c2 = info(cands[0])
            d = []
            if s2 - s1: d.append(f'ref-only strings {sorted(s2 - s1)[:4]}')
            if s1 - s2: d.append(f'rec-only strings {sorted(s1 - s2)[:4]}')
            mc = {x for x in c2 - c1 if x not in NOISE_CALLS and not x.startswith('UNSAFE_')}
            if mc: d.append(f'ref-only calls {sorted(mc)[:6]}')
            xc = {x for x in c1 - c2 if x not in NOISE_CALLS}
            if xc: d.append(f'rec-only calls {sorted(xc)[:6]}')
            (res['DIFF'] if d else res['OK']).append(f'{n}/{c}' + (('  ' + '; '.join(d)) if d else ''))
        for k in tot: tot[k] += len(res[k])
        print(f'{name:40s} gapped {len(gm):3d}  OK {len(res["OK"]):3d}  DIFF {len(res["DIFF"]):3d}  NOREF {len(res["NOREF"]):3d}'
              + ('' if reffiles else '   (no reference file)'))
        if verbose:
            for k in ('DIFF', 'NOREF'):
                for x in res[k]: print(f'    {k:5s} {x[:260]}')
    print('TOTAL', tot)


if __name__ == '__main__':
    main()
