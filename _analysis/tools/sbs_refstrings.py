"""For every gapped method whose reference body has string literals the recovered body lacks: are those literals in
the game's metadata at all? Absent -> a real version difference (the reference is newer/older); present -> most
likely the recovered body lost them (catch handlers Rewind could not rebuild, opaque parts).

usage: python _analysis/tools/sbs_refstrings.py <tree>/<asm> <reference root>
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'literals'))
from side_by_side import methods
from make_bodies import ptypes_of, RENAME, preprocess, rename
from sbs_survey import ref_index, info
import lit

all_lits = set(lit.text(i) for i in range(lit.lit_count))


def main():
    asm_dir, ref_root = sys.argv[1], sys.argv[2]
    idx = ref_index(ref_root)
    for f in sorted(glob.glob(os.path.join(asm_dir, '**', '*.cs'), recursive=True)):
        name = os.path.splitext(os.path.basename(f))[0]
        rec = open(f, encoding='utf-8').read()
        gm = [(n, c, b) for (n, c, b) in methods(rec) if '__Rewind' in b]
        if not gm: continue
        refm = []
        for rf in idx.get(name.split('_')[0], []):
            t = preprocess(open(rf, encoding='utf-8-sig').read())
            t = rename(t)
            refm += methods(t)
        for n, c, b in gm:
            cands = [rb for (rn, rc, rb) in refm if rn == n and rc == c]
            if len(cands) > 1: cands = [rb for rb in cands if ptypes_of(rb) == ptypes_of(b)]
            if len(cands) != 1: continue
            s1, _ = info(b); s2, _ = info(cands[0])
            miss = sorted(s2 - s1)
            if not miss: continue
            absent = [s for s in miss if bytes(s, 'utf-8').decode('unicode_escape') not in all_lits and s not in all_lits]
            tag = 'VERSION-DIFF' if absent else 'lost-in-recovery'
            print(f'{tag:16s} {name}.{n}/{c}: absent {absent[:4]}  (missing {len(miss)}, absent {len(absent)})')


if __name__ == '__main__':
    main()
