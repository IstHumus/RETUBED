"""Global: fold IL2CPP-inlined List<T>.Add back into `list.Add(v)` (see port/REPAIRS.md #009).

Inlined shape (statement order varies):
    T[] items = L._items;            L._version++;            int c = L.Count;   (or L._size)
    if ((uint)items.Length > (uint)c) { L._size = c + 1; items[c] = V; } else { L.AddWithResize(V); }
  -> L.Add(V);   and the three helper statements are removed when their temps are not used anywhere else in scope.
Opaque variant (Rewind could not type the list): the fast path is raw `__store4/__store8` effects and the slow path is
`X.AddWithResize(V)` -> `X.Add(V);` (drops the two store gaps and the opaque condition).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

TYPED = re.compile(r'if \(\(uint\)(?P<items>\w+)\.Length > \(uint\)(?P<c>\w+)\)\s*\{\s*(?P<L>[\w.]+)\._size = (?P=c) \+ 1;\s*'
                   r'(?P=items)\[(?P=c)\] = (?P<v>[^;]+);\s*\}\s*else\s*\{\s*(?P=L)\.AddWithResize\((?P=v)\);\s*\}')
GEN_IF = re.compile(r'if \(\(uint\)(?P<items>\w+)\.Length > \(uint\)(?P<c>\w+)\)\s*\{')
OPAQUE = re.compile(r'if \(\(uint\)__Rewind\.Opaque<int>\("[^"]*"\) > \(uint\)\w+\)\s*\{\s*'
                    r'__Rewind\.Effect\("__store4\([^"]*"\);\s*__Rewind\.Effect\("__store8\([^"]*"\);\s*\}\s*else\s*\{\s*'
                    r'(?P<L>[^;{}]+?)\.AddWithResize\((?P<v>[^;]+)\);\s*\}')

def scope_end(s, pos):
    """End of the innermost block that contains pos."""
    depth = 0
    for i in range(pos, len(s)):
        if s[i] == '{': depth += 1
        elif s[i] == '}':
            if depth == 0: return i
            depth -= 1
    return len(s)

def drop_helpers(s, start, L, names):
    """Remove helper statements in the ~8 lines before `start` that only feed the inlined Add."""
    win_start = start
    for _ in range(8): win_start = s.rfind('\n', 0, win_start - 1) + 1 if win_start > 0 else 0
    window = s[win_start:start]
    pats = [r'[ \t]*' + re.escape(L) + r'\._version\+\+;\n',
            r'[ \t]*' + re.escape(L) + r'\._version = ' + re.escape(L) + r'\._version \+ 1;\n']
    for n in names:
        # whole line only; the element type may be a tuple: (A, B)[] items = L._items;
        pats.append(r'(?m)^[ \t]*[\w.<>\[\], ()]+ ' + re.escape(n) + r' = ' + re.escape(L) + r'\.(?:_items|_size|Count);\n')
    new = window
    for p in pats: new = re.sub(p, '', new, count=1)
    # `if (items != null)` guarding the inlined Add: List<T>._items is never null -> keep the block, drop the guard
    for n in names:
        if not re.search(r'\b' + re.escape(n) + r' = ', new):
            new = re.sub(r'(?m)^[ \t]*if \(' + re.escape(n) + r' != null\)\n', '', new)
    return s[:win_start] + new + s[start:], len(window) - len(new)

counts = dict(typed=0, opaque=0, general=0, manual=0, typed_left=0)
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'AddWithResize' not in s: continue
    orig = s
    while True:
        m = TYPED.search(s)
        if not m: break
        rep = f"{m['L']}.Add({m['v']});"
        end = scope_end(s, m.end())
        rest = s[m.end():end]
        names = [n for n in (m['items'], m['c']) if not re.search(r'\b' + re.escape(n) + r'\b', rest)]
        s = s[:m.start()] + rep + s[m.end():]
        s, _ = drop_helpers(s, m.start(), m['L'], names)
        counts['typed'] += 1
    s, n = OPAQUE.subn(lambda m: f"{m['L'].strip()}.Add({m['v']});", s); counts['opaque'] += n
    # general form: fast path only bumps _size and writes items[c] (possibly field by field); the slow path builds
    # the full value -> the if/else equals the slow path with AddWithResize -> Add.
    pos = 0
    while True:
        m = GEN_IF.search(s, pos)
        if not m: break
        pos = m.end()
        items, c = m['items'], m['c']
        then_open = s.index('{', m.end() - 1); then_end = _block_end(s, then_open)
        after = s[then_end:]
        em = re.match(r'\s*else\s*\{', after)
        if not em: continue
        else_open = then_end + em.end() - 1; else_end = _block_end(s, else_open)
        then_stmts = [x.strip() for x in s[then_open + 1:then_end - 1].split(';') if x.strip()]
        lm = re.match(r'([\w.]+)\._size = ' + re.escape(c) + r' \+ 1$', then_stmts[0]) if then_stmts else None
        if not lm or not all(re.match(re.escape(items) + r'\[' + re.escape(c) + r'\]', x) for x in then_stmts[1:]):
            counts['manual'] += 1; continue
        L = lm.group(1)
        else_body = s[else_open + 1:else_end - 1]
        if (L + '.AddWithResize(') not in else_body or else_body.count('AddWithResize') != 1:
            counts['manual'] += 1; continue
        ind = s[s.rfind('\n', 0, m.start()) + 1:m.start()]
        lines = [x.strip() for x in else_body.strip().split('\n') if x.strip()]
        # `T item = expr; L.AddWithResize(item);` -> `L.Add(expr);` (several folds in one method would otherwise
        # redeclare the same local - CS0128/CS0136)
        if len(lines) == 2:
            dm = re.match(r'^[\w.<>\[\](), ]+? (\w+) = (.+);$', lines[0])
            if dm and lines[1] == f'{L}.AddWithResize({dm.group(1)});':
                lines = [f'{L}.Add({dm.group(2)});']
        rep = ('\n' + ind).join(lines).replace(L + '.AddWithResize(', L + '.Add(')
        rest = s[else_end:scope_end(s, else_end)]
        names = [n for n in (items, c) if not re.search(r'\b' + re.escape(n) + r'\b', rest)]
        s = s[:m.start()] + rep + s[else_end:]
        s, _ = drop_helpers(s, m.start(), L, names)
        counts['general'] += 1
        pos = m.start()
    counts['typed_left'] += s.count('AddWithResize')
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print('009:', counts)
