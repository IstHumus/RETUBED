"""List gap sites per method for one recovered file (brace-depth method finder; good enough for Rewind's layout).
usage: python gapmap.py FILE [--top N]"""
import re, sys
f = sys.argv[1]; top = int(sys.argv[3]) if len(sys.argv) > 3 else 40
L = open(f, encoding='utf-8', errors='replace').read().split('\n')
sig = re.compile(r'^\s*(?:\[[^\]]*\]\s*)*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|extern|async|new|readonly)\s+)+[\w<>\[\],.? ]+?\s+(\w+)\s*(?:<[^>]*>)?\s*\(')
cls = re.compile(r'\b(?:class|struct|interface)\s+(\w+)')
stack = []; depth = 0; cur = None; out = {}
for i, line in enumerate(L, 1):
    m = sig.match(line); c = cls.search(line)
    if c and not m: stack.append((depth, c.group(1)))
    if m and cur is None: cur = (depth, '.'.join(s[1] for s in stack) + '.' + m.group(1), i)
    n = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference|Unset)\b', line))
    if n and cur: k = (cur[1], cur[2]); out[k] = out.get(k, 0) + n
    depth += line.count('{') - line.count('}')
    if cur and depth <= cur[0] and '}' in line: cur = None
    while stack and depth <= stack[-1][0] and '}' in line: stack.pop()
for (name, ln), n in sorted(out.items(), key=lambda x: -x[1])[:top]:
    print(f'{n:4d}  {name}  (line {ln})')
print(f'{sum(out.values())} gap sites in {len(out)} methods')
