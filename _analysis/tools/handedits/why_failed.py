"""Explain failed hand edits: for each block of a *_failed_hand_edits.txt report, find where its OLD text best lines up
in the current file and print the first line that differs.

usage: python why_failed.py <failed_hand_edits.txt> <src root> [--full]
"""
import os, sys, difflib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'port', 'patches'))
from _handedits import parse  # noqa: E402

rep, root = sys.argv[1], sys.argv[2]
full = '--full' in sys.argv
text = open(rep, encoding='utf-8', newline='').read()
# the report's FILE lines carry a "   (why)" suffix
text = '\n'.join(l.split('   (')[0] if l.startswith('### FILE: ') else l for l in text.split('\n'))
for k, (rel, old, new) in enumerate(parse(text)):
    p = os.path.join(root, *rel.split('/'))
    print(f'--- [{k}] {rel}')
    if not os.path.exists(p): print('    file missing'); continue
    cur = open(p, encoding='utf-8', newline='').read().split('\n')
    ol = old.rstrip('\n').split('\n')
    cs = [l.strip() for l in cur]; os_ = [l.strip() for l in ol]
    sm = difflib.SequenceMatcher(None, cs, os_, autojunk=False)
    m = max(sm.get_matching_blocks(), key=lambda b: b.size)
    if m.size == 0:
        print('    no line of OLD found'); continue
    start = m.a - m.b
    shown = 0
    for i, ln in enumerate(ol):
        j = start + i
        c = cur[j] if 0 <= j < len(cur) else '<EOF>'
        if c.strip() != ln.strip():
            print(f'    line {j + 1}: OLD  {ln.strip()[:150]}')
            print(f'    {" " * len(str(j + 1))}       NOW  {c.strip()[:150]}')
            shown += 1
            if not full and shown >= 2: break
    if shown == 0:
        print(f'    OLD matches at line {start + 1} ignoring indentation/whitespace')
