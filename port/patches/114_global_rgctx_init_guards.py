"""Shared-generic class-initialization guards -> dropped (see port/REPAIRS.md #114). RUNTIME. Runs after 099.

Shared generic code (one body for every reference-type instantiation) looks its class up through the runtime
generic context and checks it is initialized before touching a static; Rewind printed that as
    if ((__Rewind.Opaque<int>("__undefined()") & 1) == 0) { }
    if ((__Rewind.Opaque<int>("__undefined()") & 1) == 0) { long num = __Rewind.Opaque<long>("__rgctx()"); }
    else { long num = __Rewind.Opaque<long>("__rgctx()"); }
- an empty block, or two branches that only declare a local nobody reads. The placeholders throw, so the method
never got past them (the AI's CortexQuery HasComponent<T..> checks, PROcclusionWorld, the objective humanizer).
Only those exact shapes are removed; a guard with anything else in its body stays for a hand repair.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

G = r'if \(\(__Rewind\.Opaque<int>\("__undefined\(\)"\) & 1\) == 0\)'
EMPTY = re.compile(r'(?m)^[ \t]*' + G + r'\n[ \t]*\{\n[ \t]*\}\n')
RGCTX = re.compile(r'(?m)^[ \t]*' + G + r'\n[ \t]*\{\n[ \t]*long (\w+) = __Rewind\.Opaque<long>\("__rgctx\(\)"\);\n[ \t]*\}\n'
                   r'[ \t]*else\n[ \t]*\{\n[ \t]*long \1 = __Rewind\.Opaque<long>\("__rgctx\(\)"\);\n[ \t]*\}\n')
n1 = n2 = files = 0
left = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__undefined()") & 1) == 0)' not in s: continue
    t, b = RGCTX.subn('', s)
    t, a = EMPTY.subn('', t)
    left += t.count('__undefined()") & 1) == 0)')
    if a or b:
        open(f, 'w', encoding='utf-8', newline='').write(t); n1 += a; n2 += b; files += 1
print(f'114: rgctx init guards dropped: {n1} empty, {n2} rgctx-only, in {files} files; {left} left for hand repair')
