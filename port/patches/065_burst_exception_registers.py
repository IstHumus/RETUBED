"""Burst types: the leftover pending-exception local of a removed landing pad -> gone (see port/REPAIRS.md #065).

#042 removed the catch landing pads from Burst code, but the method still ends with Rewind's re-throw tail:
    Exception ex2;  ...  ex2 = null;  ...  if (ex2 == null) { return; } throw ex2;
Burst cannot hold a managed object, and the `ex2 == null` test makes it emit a compare of a pointer against a
zero-size value - a Burst INTERNAL compiler error ("Both operands to ICmp instruction are not of the same type",
seen in the real Unity compile for BackwardRayJob and ProjectileCbHitSend). The local is only ever null, so the tail
is `return;` and the declaration and null stores go.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'BurstCompile' not in s: continue
    o_s = s
    for m in list(re.finditer(r'\[BurstCompile[^\]]*\]\s*(?:\[[^\]]*\]\s*)*(?:\w+\s+)*(?:struct|class)\s+\w+', s))[::-1]:
        o = s.index('{', m.end()); e = _block_end(s, o); body = s[o:e]
        for v in set(re.findall(r'(?m)^[ \t]*Exception (\w+);\n', body)):
            if re.search(r'\b' + v + r' = (?!null;)', body): continue   # assigned something real: leave for a human
            tail = re.compile(r'(?m)^(?P<i>[ \t]*)if \(' + v + r' == null\)\n(?P=i)\{\n(?P=i)\treturn;\n(?P=i)\}\n(?P=i)throw ' + v + r';\n')
            if not tail.search(body): continue
            body = tail.sub(lambda t: f"{t['i']}return; // REPAIRED (port/REPAIRS.md #065): re-throw tail of a removed landing pad (Burst)\n", body)
            body = re.sub(r'(?m)^[ \t]*Exception ' + v + r';\n', '', body)
            body = re.sub(r'(?m)^[ \t]*' + v + r' = null;\n', '', body)
            n += 1
        s = s[:o] + body + s[e:]
    if s != o_s: open(f, 'w', encoding='utf-8', newline='').write(s)
print(f'065: Burst re-throw tails removed: {n}')
