"""Global (see port/REPAIRS.md #022): `where T : unmanaged` came back as `where T : struct`.

C# encodes `unmanaged` as `struct` + modreq(UnmanagedType) on the generic parameter; the rebuilt metadata lost the
modreq, so the decompiler wrote `struct`. Real Unity reports CS8377 where such a T is passed to a container that
requires `unmanaged` (NativeList/NativeQueue/NativeHashMap/Unsafe*/...; NativeArray only needs `struct`).
Rule: in a method or type signature, `where T : struct` becomes `where T : unmanaged` when the same signature uses T
as an argument of one of those containers or of a pointer type (T*).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

NEEDS = r'(?:NativeList|NativeQueue|NativeHashMap|NativeHashSet|NativeParallelHashMap|NativeParallelMultiHashMap|' \
        r'NativeParallelHashSet|NativeStream|NativeReference|NativeRingQueue|UnsafeList|UnsafeQueue|UnsafeHashMap|' \
        r'UnsafeHashSet|UnsafeParallelHashMap|UnsafeParallelMultiHashMap|UnsafePtrList|FixedList\w*)'
# the lookahead only makes the first alternative fail fast on a line without `where ` (it took 83 s over the tree
# without it, 1.6 s with it); the matches are the same
SIG = re.compile(r'^(?=[^\n]*\bwhere )[ \t]*[^\n;{}]*\([^\n]*\)[^\n]*\bwhere [^\n]*$|^[ \t]*[^\n;{}(]*\b(?:struct|class)\s+\w+<[^\n]*\bwhere [^\n]*$', re.M)

n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    def fix(m):
        global n
        line = m.group(0)
        def one(c):
            global n
            t = c.group(1)
            if re.search(NEEDS + r'<(?:[^<>]*,\s*)?' + re.escape(t) + r'\b', line) or re.search(r'\b' + re.escape(t) + r'\*', line):
                n += 1
                return f'where {t} : unmanaged'
            return c.group(0)
        return re.sub(r'where (\w+) : struct\b', one, line)
    s = SIG.sub(fix, s)
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print(f'022: struct -> unmanaged constraints {n}')
