"""Write the #137 hand table from a recipe of reference pieces that were compared with the recovered code by hand.

usage: python _analysis/tools/make_hand_bodies.py <tree> <recipe.txt> [--table PATH]
Recipe lines (blank / # lines ignored):
    METHOD <tree-relative file> <reference class>[`arity] <Name>[/paramcount][:ParamTypes]
    TYPE   <tree-relative file> <reference class>[`arity] <NestedTypeName>
The recovered signature regex / nested type declaration regex is built from the tree's current text.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from side_by_side import methods
from make_bodies import preprocess, rename, sig_regex, class_span, ptypes_of, ROOT
from sbs_survey import ref_index
sys.path.insert(0, os.path.join(ROOT, 'port'))
import gamever
sys.path.insert(0, os.path.join(ROOT, 'port', 'patches'))
from _lib import _block_end


def main():
    a = sys.argv[1:]
    tree, recipe = a[0], a[1]
    table = a[a.index('--table') + 1] if '--table' in a else os.path.join(ROOT, 'port', 'patches', f'137_sirenix_hand_bodies.{gamever.VERSION}.cs.txt')
    idx = ref_index(os.path.join(ROOT, '_analysis', 'reference', 'rev_ba19025', 'OdinSerializer'))   # the game-era revision
    out = []
    for line in open(recipe, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'): continue
        parts = line.split(None, 3)
        kind, rel, refcls = parts[:3]
        what = parts[3] if len(parts) > 3 else ''
        cls, _, ar = refcls.partition('`')
        arity = int(ar) if ar else None
        rec = open(os.path.join(tree, rel), encoding='utf-8').read()
        reftext = None
        for rf in idx.get(cls, []):
            t = rename(preprocess(open(rf, encoding='utf-8-sig').read()))
            if class_span(t, cls, arity): reftext = t; break
        if reftext is None: raise SystemExit(f'no reference class {refcls}')
        sp = class_span(reftext, cls, arity)
        body = reftext[sp[0]:sp[1]]
        if kind == 'CLASS':
            # a whole top-level class: the reference declaration (from its first modifier) through its closing brace
            ms = [m for m in re.finditer(r'(?m)^[ \t]*(?:(?:public|private|internal|static|sealed|abstract|unsafe)\s+)*(?:class|struct)\s+'
                                         + re.escape(cls) + r'\b(\s*<[^>{]*>)?[^{;]*\{', reftext)
                  if (0 if not m.group(1) else m.group(1).count(',') + 1) == (arity or 0)]
            if len(ms) != 1: raise SystemExit(f'reference class {refcls}: {len(ms)} matches')
            end = _block_end(reftext, ms[0].end() - 1)
            text = reftext[ms[0].start():end].strip('\n')
            rm = [m for m in re.finditer(r'(?m)^[ \t]*(?:(?:public|private|internal|static|sealed|abstract|unsafe)\s+)*(?:class|struct)\s+'
                                         + re.escape(cls) + r'\b(\s*<[^>{]*>)?[^{;\n]*', rec)
                  if (0 if not m.group(1) else m.group(1).count(',') + 1) == (arity or 0)]
            if len(rm) != 1: raise SystemExit(f'recovered class {refcls} in {rel}: {len(rm)} matches')
            rx = r'(?m)^[ \t]*' + re.escape(rm[0].group(0).strip())
            # keep the game's accessibility / modifiers (e.g. the game's non-generic ImmutableList is internal)
            rec_mods = re.match(r'[ \t]*((?:(?:public|private|internal|static|sealed|abstract|unsafe)\s+)*)', rm[0].group(0)).group(1)
            text = re.sub(r'^[ \t]*(?:(?:public|private|internal|static|sealed|abstract|unsafe)\s+)*', '\t' + rec_mods, text, count=1)
            text = re.sub(r'(?m)^((?: {4})+)', lambda mm: '\t' * (len(mm.group(1)) // 4), text)
            out.append(f'//== FILE {rel}\n//== TYPE {rx}\n{text}\n')
            continue
        if kind == 'TYPE':
            m = re.search(r'(?m)^[ \t]*(?:(?:public|private|internal|protected|static|sealed|readonly)\s+)*(?:class|struct)\s+' + re.escape(what) + r'\b[^{]*\{', body)
            if not m: raise SystemExit(f'reference type {what} not in {refcls}')
            end = _block_end(body, m.end() - 1)
            text = body[m.start():end].strip('\n')
            rm = re.search(r'(?m)^[ \t]*(?:(?:public|private|internal|protected|static|sealed|readonly)\s+)*(?:class|struct)\s+' + re.escape(what) + r'\b', rec)
            if not rm: raise SystemExit(f'recovered type {what} not in {rel}')
            rx = r'(?m)^[ \t]*' + re.escape(rm.group(0).strip()) + r'\b'
            if len(re.findall(rx, rec)) != 1: raise SystemExit(f'{rel}: type {what}: {len(re.findall(rx, rec))} matches')
            text = re.sub(r'(?m)^((?: {4})+)', lambda mm: '\t' * (len(mm.group(1)) // 4), text)
            out.append(f'//== FILE {rel}\n//== TYPE {rx}\n{text}\n')
            continue
        name, _, pt = what.partition(':')
        name, _, cnt = name.partition('/')
        cands = [(n, c, b) for (n, c, b) in methods(body) if n == name and (not cnt or c == int(cnt))]
        recs = [(n, c, b) for (n, c, b) in methods(rec) if n == name and (not cnt or c == int(cnt))]
        if pt:
            want = pt.split(',')
            cands = [x for x in cands if ptypes_of(x[2]) == want]
            recs = [x for x in recs if ptypes_of(x[2]) == want]
        if len(cands) != 1 or len(recs) != 1:
            raise SystemExit(f'{rel} {refcls} {what}: reference {len(cands)}, recovered {len(recs)} candidates')
        rx = sig_regex(recs[0][2])
        if len(re.findall(rx, rec)) != 1: raise SystemExit(f'{rel} {what}: signature regex matches {len(re.findall(rx, rec))}x')
        text = re.sub(r'(?m)^((?: {4})+)', lambda mm: '\t' * (len(mm.group(1)) // 4), cands[0][2])
        out.append(f'//== FILE {rel}\n//== METHOD {rx}\n{text.rstrip()}\n')
    with open(table, 'w', encoding='utf-8', newline='\n') as fh:
        for o in out: fh.write(o)
    print(f'{len(out)} entries -> {table}')


if __name__ == '__main__':
    main()
