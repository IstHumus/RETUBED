"""Append reference method bodies for a recovered file to the #135 body table.

usage: python _analysis/tools/make_bodies.py <tree-relative recovered .cs> <reference .cs> (--gapped | --only N1,N2/paramcount,...)
       [--table port/patches/135_sirenix_bodies.<build>.cs.txt] [--tree DIR]
Each method is written as
    //== FILE <tree-relative path>
    //== METHOD <regex matching the recovered signature line>
    <reference method text, OdinSerializer namespaces renamed to the game's>
The recovered methods are matched by name and parameter count (name/n in --only picks one overload). Use
_analysis/tools/sbs_check.py first: only methods whose reference body agrees with the recovered skeleton belong here.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from side_by_side import methods
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'port'))
import gamever

RENAME = [(r'\bOdinSerializer\.Utilities\b', 'Sirenix.Serialization.Utilities'), (r'\bOdinSerializer\b', 'Sirenix.Serialization')]
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
import sanitize


def rename(text):
    """The namespace rename, in code only: string literals keep their text (FormatterLocator compares the assembly
    name with the literal "OdinSerializer")."""
    out = []
    for code, ch in sanitize.split_code(text):
        if code:
            for x, y in RENAME: ch = re.sub(x, y, ch)
        out.append(ch)
    return ''.join(out)

# The game ships Sirenix's prebuilt AOT variant (Android IL2CPP: no editor, no emit) inside the Odin Inspector package.
GAME_SYMBOLS = {'ENABLE_IL2CPP', 'ODIN_INSPECTOR', 'UNITY_5_6_OR_NEWER', 'UNITY_ANDROID'}   # no CSHARP_7_3_OR_NEWER: EnumSerializer is its pre-7.3 form


def preprocess(text, symbols=GAME_SYMBOLS):
    """Evaluate #if/#elif/#else/#endif (and #define) with the game build's symbols; drop the directive lines."""
    syms = set(symbols)
    out = []
    stack = []   # (parent_active, this_active, taken)

    def ev(expr):
        expr = re.sub(r'//.*$', '', expr).strip()
        py = re.sub(r'\b([A-Za-z_]\w*)\b', lambda m: 'True' if m.group(1) in syms else ('False' if m.group(1) not in ('True', 'False') else m.group(1)), expr)
        py = py.replace('&&', ' and ').replace('||', ' or ')
        py = re.sub(r'!(?!=)', ' not ', py)
        return bool(eval(py))

    active = True
    for line in text.split('\n'):
        s = line.strip()
        m = re.match(r'#(if|elif|else|endif|define|undef|region|endregion|pragma)\b(.*)', s)
        if m:
            d, rest = m.group(1), m.group(2)
            if d == 'if':
                stack.append((active, False)); cond = active and ev(rest); active = cond; stack[-1] = (stack[-1][0], cond); continue
            if d == 'elif':
                parent, taken = stack[-1]; cond = parent and not taken and ev(rest); active = cond; stack[-1] = (parent, taken or cond); continue
            if d == 'else':
                parent, taken = stack[-1]; active = parent and not taken; stack[-1] = (parent, True); continue
            if d == 'endif':
                parent, _ = stack.pop(); active = parent; continue
            if d == 'define':
                if active: syms.add(rest.strip())
                continue
            if d == 'undef':
                if active: syms.discard(rest.strip())
                continue
            if d in ('region', 'endregion', 'pragma'):
                if active: out.append(line)
                continue
        if active: out.append(line)
    return '\n'.join(out)


def split_params(params):
    """Split a parameter list on the commas that are not inside <...>, (...) or [...]."""
    out, depth, cur = [], 0, ''
    for ch in params:
        if ch in '<([': depth += 1
        elif ch in '>)]': depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur); cur = ''
        else:
            cur += ch
    if cur.strip(): out.append(cur)
    return out


def sig_regex(body):
    first = body.split('{', 1)[0]
    decl_lines = [l.strip() for l in first.split('\n') if l.strip() and not l.strip().startswith('[')]
    if decl_lines and '(' not in decl_lines[0]:
        # a property / indexer: its declaration line, exactly
        return r'(?m)^[ \t]*' + re.escape(decl_lines[0]) + r'[ \t]*$'
    first = ' '.join(l.strip() for l in first.split('\n') if l.strip() and not l.strip().startswith('['))
    m = re.search(r'([\w.]+(?:<[^>]*>)?)\s*\(([^)]*)\)', first)
    name, params = m.group(1), m.group(2)
    name = re.sub(r'<[^>]*>', '', name)
    ptypes = [re.sub(r'\s+\w+(\s*=.*)?$', '', p.strip()) for p in split_params(params) if p.strip()]
    prefix = first[:m.start()]                       # the exact modifiers / return type of the recovered signature
    rx = r'(?m)^[ \t]*' + re.escape(prefix) + re.escape(name) + r'(?:<[^>]*>)?\(' + \
         r',\s*'.join(re.escape(t) + r'\s+\w+(?:\s*=[^,)]*)?' for t in ptypes) + r'\)'
    return rx


def class_span(text, cls, arity=None):
    """(start, end) of the body (inside the braces) of the class/struct named cls; with arity, the one with that many
    generic parameters (a file may hold Foo and Foo<T>)."""
    m = None
    for mm in re.finditer(r'\b(?:class|struct)\s+' + re.escape(cls) + r'\b(\s*<[^>{]*>)?[^{;]*\{', text):
        n = 0 if not mm.group(1) else mm.group(1).count(',') + 1
        if arity is None or n == arity:
            m = mm; break
    if not m: return None
    sys.path.insert(0, os.path.join(ROOT, 'port', 'patches'))
    from _lib import _block_end
    end = _block_end(text, m.end() - 1)
    return m.end(), end - 1


def static_initializers(text, cls, arity=None):
    """The class's static field initializers as assignment statements, in declaration order (C# runs them, in this
    order, before the static constructor body)."""
    sp = class_span(text, cls, arity)
    if not sp: return []
    sys.path.insert(0, os.path.join(ROOT, 'port', 'patches'))
    from _lib import _block_end
    body = text[sp[0]:sp[1]]
    out = []; i = 0; stmt_start = 0
    while i < len(body):
        c = body[i]
        if c in '"\'':
            q = c; i += 1
            while i < len(body) and body[i] != q:
                i += 2 if body[i] == '\\' else 1
            i += 1; continue
        if body.startswith('//', i):
            j = body.find('\n', i); i = len(body) if j < 0 else j; continue
        if c == '{':
            stmt = body[stmt_start:i]
            j = _block_end(body, i)
            if '=' in re.sub(r'\([^)]*\)', '', stmt) and not re.search(r'\b(class|struct|interface|enum)\b', stmt):
                i = j; continue                     # a lambda / initializer block inside a field initializer
            i = j; stmt_start = i; continue         # a member body or nested type: skip it
        if c == ';':
            stmt = body[stmt_start:i].strip()
            stmt_start = i + 1
            s1 = re.sub(r'(?s)^(\s*\[[^\]]*\]\s*)+', '', stmt)
            s1 = re.sub(r'(?m)^\s*//.*$', '', s1).strip()
            m = re.match(r'(?s)((?:(?:public|private|internal|protected|static|readonly|volatile|new)\s+)+)([\w.<>\[\], ?]+?)\s+(\w+)\s*=\s*(.*)$', s1)
            if m and 'static' in m.group(1).split() and 'const' not in m.group(1).split():
                out.append(f'{m.group(3)} = {m.group(4).strip()};')
        i += 1
    return out


def ptypes_of(body):
    first = body.split('{', 1)[0]
    m = re.search(r'\(([^)]*)\)', ' '.join(l.strip() for l in first.split('\n') if not l.strip().startswith('[')))
    if not m: return []                              # a property
    out = []
    for p in split_params(m.group(1)):
        p = re.sub(r'\s*=.*$', '', p.strip())
        if not p: continue
        t = re.sub(r'\s+\w+$', '', p)
        out.append(re.sub(r'\b[\w]+\.', '', t).replace(' ', ''))
    return out


def main():
    a = sys.argv[1:]
    rel, ref = a[0], a[1]
    tree = a[a.index('--tree') + 1] if '--tree' in a else os.path.join(ROOT, '_analysis', 'v200584', 'scratch_sirenix', 'tree')
    table = a[a.index('--table') + 1] if '--table' in a else os.path.join(ROOT, 'port', 'patches', f'135_sirenix_bodies.{gamever.VERSION}.cs.txt')
    rec = open(os.path.join(tree, rel), encoding='utf-8').read()
    reft = preprocess(open(ref, encoding='utf-8-sig').read())
    reft = rename(reft)
    refm = methods(reft)
    only = a[a.index('--only') + 1].split(',') if '--only' in a else None
    skip = a[a.index('--skip') + 1].split(',') if '--skip' in a else []
    cls = os.path.splitext(os.path.basename(rel))[0].split('_')[0]
    out = []
    for name, n, body in methods(rec):
        if name in skip or f'{name}/{n}' in skip: continue
        if only is not None:
            if name not in only and f'{name}/{n}' not in only: continue
        elif '__Rewind' not in body: continue
        if name == cls and only is None:
            print(f'  {name}/{n}: constructor - field initializers need a hand repair, skipped'); continue
        cands = [b for (rn, rc, b) in refm if rn == name and rc == n]
        if len(cands) > 1:
            cands = [b for b in cands if ptypes_of(b) == ptypes_of(body)]
        if len(cands) != 1: raise SystemExit(f'{rel}: {name}/{n}: {len(cands)} reference candidates')
        rx = sig_regex(body)
        if len(re.findall(rx, rec)) != 1: raise SystemExit(f'{rel}: {name}/{n}: signature regex {rx!r} matches {len(re.findall(rx, rec))}x')
        text = '\n'.join(l.replace('    ', '\t') if l.startswith('    ') else l for l in cands[0].split('\n'))
        text = re.sub(r'(?m)^((?:\t)*)((?: {4})+)', lambda m: m.group(1) + '\t' * (len(m.group(2)) // 4), text)
        out.append(f'//== FILE {rel}\n//== METHOD {rx}\n{text.rstrip()}\n')
    existing = open(table, encoding='utf-8').read() if os.path.exists(table) else ''
    for o in out:
        key = o.split('\n', 2)[:2]
        if '\n'.join(key) in existing: raise SystemExit(f'already in the table: {key[1]}')
    with open(table, 'a', encoding='utf-8', newline='\n') as f:
        for o in out: f.write(o)
    print(f'{len(out)} methods appended for {rel}')


if __name__ == '__main__':
    main()
