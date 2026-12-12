"""Per gapped method: string literals and numeric constants that differ between the recovered body and the reference
(a version-difference detector for side_by_side pairs). Calls are listed only when the reference calls something the
recovered body never mentions AND that is not one of the known inlined helpers.

usage: python _analysis/tools/sbs_check.py <recovered .cs> <reference .cs> [--all] [--inlined a,b,c]
"""
import re, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from side_by_side import methods

STR = re.compile(r'"((?:[^"\\]|\\.)*)"')
NUM = re.compile(r'(?<![\w.])(\d+)(?:L|UL|u|f)?(?![\w.])')
CALL = re.compile(r'\b([A-Z]\w*)\s*(?:<[^<>()]*>)?\(')


def info(body):
    b = re.sub(r'__Rewind\.\w+\("[^"]*"\)', '', body)
    b = re.sub(r'//[^\n]*', '', b)
    strs = set(STR.findall(b))
    nums = {int(n) for n in NUM.findall(b) if 1 < int(n) < 10**12 and int(n) != 6004495994766836050}
    calls = set(CALL.findall(b))
    return strs, nums, calls


def main():
    a = sys.argv[1:]
    inl = set(a[a.index('--inlined') + 1].split(',')) if '--inlined' in a else set()
    rec = open(a[0], encoding='utf-8').read(); ref = open(a[1], encoding='utf-8-sig').read()
    refm = methods(ref)
    for name, n, body in methods(rec):
        if '--all' not in a and '__Rewind' not in body: continue
        cands = [b for (rn, rc, b) in refm if rn == name and rc == n]
        if len(cands) != 1:
            print(f'?? {name}/{n}: {len(cands)} reference candidates'); continue
        s1, n1, c1 = info(body); s2, n2, c2 = info(cands[0])
        out = []
        if s1 != s2: out.append(f'strings rec-only {sorted(s1 - s2)} ref-only {sorted(s2 - s1)}')
        miss = {c for c in c2 - c1 if c not in inl}
        if miss: out.append(f'ref calls not in rec {sorted(miss)}')
        extra = {c for c in c1 - c2 if c not in ('NullReferenceException', 'InvalidCastException', 'IndexOutOfRangeException')}
        if extra: out.append(f'rec calls not in ref {sorted(extra)}')
        print(('OK ' if not out else 'DIFF ') + f'{name}/{n}' + ''.join('\n      ' + o for o in out))


if __name__ == '__main__':
    main()
