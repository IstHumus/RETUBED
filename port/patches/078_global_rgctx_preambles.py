"""Remove IL2CPP's runtime-generic-context lookup preambles (see port/REPAIRS.md #078). A RUNTIME fix.

Shared generic methods (one body for every reference-type T) start by resolving their runtime generic context:
    if (__Rewind.Opaque<long>("__rgctx()") == 0L) { [if (...) { long num = __Rewind.Opaque<long>("__rgctx()"); } else
    { ... }] } else { long num = __Rewind.Opaque<long>("__rgctx()"); }
In C# that is the JIT's business (typeof(T) etc. are already in the recovered body), but every placeholder in it threw:
ItemDef.HasProperty<T> / TryGetProperty<T> / GetProperty<T> (every "is this item a firearm / round / ..." check),
AddProperty<T>, RemoveProperty<T>, ... An if/else construct is removed only when every statement in it is such a
lookup (`long numN = __Rewind.Opaque<long>("__rgctx()");`) and every condition tests __rgctx().
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

HEAD = re.compile(r'(?m)^[ \t]*if \(__Rewind\.Opaque<long>\("__rgctx\(\)"\) [=!]= 0L(?: \|\| __Rewind\.Opaque<long>\("__rgctx\(\)"\) [=!]= 0L)?\)\s*\{')
LEAF = re.compile(r'long \w+ = __Rewind\.Opaque<long>\("__rgctx\(\)"\);')
COND = re.compile(r'if \(__Rewind\.Opaque<long>\("__rgctx\(\)"\) [=!]= 0L(?: \|\| __Rewind\.Opaque<long>\("__rgctx\(\)"\) [=!]= 0L)?\)')


def construct_end(s, m):
    """end of `if (...) {...} [else {...} | else if ...]`"""
    end = _block_end(s, m.end() - 1)
    while True:
        rest = re.match(r'\s*else\s*\{', s[end:])
        if not rest: return end
        end = _block_end(s, end + rest.end() - 1)


n = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__rgctx()' not in s: continue
    o = s
    pos = 0
    while True:
        m = HEAD.search(s, pos)
        if not m: break
        start = s.rfind('\n', 0, m.start()) + 1
        end = construct_end(s, m)
        body = s[m.start():end]
        rest = COND.sub('', LEAF.sub('', body))
        if re.fullmatch(r'[\s{}]*(?:else[\s{}]*)*', rest):
            if s.startswith('\n', end): end += 1
            s = s[:start] + s[end:]; n += 1
            pos = start
        else:
            pos = m.end()
    if s != o:
        open(f, 'w', encoding='utf-8', newline='').write(s); files += 1
print(f'078: runtime-generic-context preambles removed {n} in {files} files')
