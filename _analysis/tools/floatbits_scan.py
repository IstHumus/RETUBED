"""Find float BIT PATTERNS used as NUMBERS (int->float implicit conversion of re-assembled float bits).

Rewind writes register moves of floats as `(byte)BitConverter.SingleToInt32Bits(x) | ((byte)(... >> 8) << 8) | ...`
(an int holding the float's bits); the value is meant to be read back with BitConverter.Int32BitsToSingle. Where the
int is instead used directly as a float (C# converts int->float implicitly, numerically), 1.0f becomes 1065353216f:
HandTrackingDriver's right hand flew off (y/z), MagazineWell's directions were ~1e9. This lists:
  * int locals initialized from SingleToInt32Bits(...) whose later uses are not Int32BitsToSingle(...) / bitwise /
    integer casts / comparisons with other bit patterns.
usage: python floatbits_scan.py <src root>
"""
import os, re, sys

root = sys.argv[1]
DECL = re.compile(r'\bint (\w+) = ([^;]*SingleToInt32Bits[^;]*);')
OK_BEFORE = re.compile(r'(Int32BitsToSingle\(\s*\(?|\(u?int\)\s*\(?|\(ulong\)\s*\(?|\(long\)\s*\(?|\(byte\)\s*\(?|[|&^~]\s*\(?|<<\s*|>>\s*|\bint \w+ = \(?|\bnum\d* = \(?)$')
OK_AFTER = re.compile(r'^\s*\)?\s*(>>|<<|[|&^]|\)\s*>>|\)\s*<<|\)\s*[|&^])')
hits = []
for dp, _, fs in os.walk(root):
    for f in fs:
        if not f.endswith('.cs'): continue
        p = os.path.join(dp, f)
        s = open(p, encoding='utf-8', errors='replace').read()
        for m in DECL.finditer(s):
            var = m.group(1)
            # the enclosing method: scan forward to the next method-level closing brace (2 tabs)
            end = s.find('\n\t\t}\n', m.end())
            body = s[m.end(): end if end > 0 else len(s)]
            for u in re.finditer(r'(?<![\w.])' + var + r'(?![\w])', body):
                before = body[max(0, u.start() - 40):u.start()]
                after = body[u.end():u.end() + 12]
                ls = body.rfind('\n', 0, u.start()) + 1
                line = body[ls:body.find('\n', u.end())].strip()
                if re.search(r'\bint ' + var + r'\b', line) and line.startswith('int '): continue  # re-declaration
                if OK_BEFORE.search(before) or OK_AFTER.search(after): continue
                if re.match(r'^\s*=[^=]', after): continue        # assigned to (not read)
                if re.match(r'^\s*[;,)]', after) and re.search(r'\bint \w+ = $|= $', before) and 'float' not in line and '.x' not in line and '.y' not in line and '.z' not in line and 'Vector' not in line and 'Quaternion' not in line:
                    continue
                hits.append((os.path.relpath(p, root), s.count('\n', 0, m.end()) + body.count('\n', 0, u.start()) + 1, var, line[:160]))
seen = set()
for h in hits:
    k = (h[0], h[1])
    if k in seen: continue
    seen.add(k); print(f'{h[0]}:{h[1]}  {h[2]}  | {h[3]}')
print(len(seen), 'suspicious uses')
