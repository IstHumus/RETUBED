"""Unrecovered interface calls on collection interfaces (see REPAIRS.md #085).

IL2CPP dispatches an interface method through the object's interface-offset table; Rewind did not recover which
interface method was called and left
    long a = __Rewind.Opaque<long>("__load8(__undefined())");
    long b = __Rewind.Opaque<long>("__call_indirect(tN, tM, __load8((__undefined() + 8L)), ...)");
which throws. The receiver is the interface-typed local just above (or, for a bare `while` loop, the enumerator
whose .Current the loop reads). By the receiver's type and how the result is used:
  * IEnumerator<T>: result tested with `& 1`        -> MoveNext()
                    result used as an object (bits) -> Current
  * IEnumerable<T>: result used as IEnumerator<T>   -> GetEnumerator()
  * IList<T>:       result compared with an index   -> Count;  with the index as argument -> this[index]
  * IStorage (SosigBody): GetStored().GetEnumerator()
Found by the content system's ContinueWhenCompleted (IContentLoadRequest.Completed - every awaited content load
threw; fixed by hand) and Player's stored-item / pocket / wearable scans, PneumaticContainer, level generation.
Sites that do not fit are reported, not guessed. RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

LOAD = r'(?P<ind>\t+)long \w+ = __Rewind\.Opaque<long>\("__load8\(__undefined\(\)\)"\);\n'
CALL = r'(?P=ind)long (?P<res>\w+) = __Rewind\.Opaque<long>\("__call_indirect\(t\d+, t\d+, (?P<args>[^"]*)\)"\);\n'
SITE = re.compile(LOAD + CALL)
R = ' /* REPAIRED (port/REPAIRS.md #085): interface call */'
DECL = re.compile(r'(?P<type>I(?:Enumerator|Enumerable|List)<[\w.<>]+>|IStorage) (?P<var>\w+) = [^;\n]+;')

n = 0
report = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__call_indirect(t' not in s or '__load8(__undefined())' not in s:
        continue
    changed = False
    while True:
        m = None
        for cand in SITE.finditer(s):
            if '__undefined() + 8L' in cand['args']:
                m = cand; break
        if m is None:
            break
        res = m['res']; ind = m['ind']
        before = s[max(0, m.start() - 1500):m.start()]
        after = s[m.end():m.end() + 1500]
        decls = list(DECL.finditer(before))
        recv = decls[-1] if decls else None
        rel = os.path.relpath(f, SRC); line = s.count('\n', 0, m.start()) + 1
        repl = None; after_new = None
        use_bool = re.search(r'\(\(int\)' + res + r' & 1\) (!=|==) 0', after[:300])
        use_ref = re.search(r'__Rewind\.Reference<(?P<t>[\w.<>]+)>\(' + res + r'\)', after[:1200])
        use_cmp = re.search(r'< \(int\)' + res + r'\b', after[:200])
        # the bare loop case: enumerator named by the .Current read that follows
        if recv is None or recv['type'].startswith('IEnumerable') and use_bool:
            cur = re.search(r'(\w+)\.Current', after[:600])
            if cur and use_bool:
                recv = type('M', (), {'__getitem__': lambda self, k, v=cur.group(1): {'type': 'IEnumerator<>', 'var': v}[k]})()
        if recv is None:
            report.append(f'{rel}:{line} no receiver'); s = s[:m.start()] + s[m.start():].replace('__call_indirect(t', '__call_indirect_unresolved(t', 1); changed = True; continue
        rtype, rvar = recv['type'], recv['var']
        if rtype.startswith('IEnumerator') and use_bool:
            repl = f'{ind}bool {res}_ok = {rvar}.MoveNext();{R}\n'
            after_new = after.replace(use_bool.group(0), f'{res}_ok' if use_bool.group(1) == '!=' else f'!{res}_ok', 1)
        elif rtype.startswith('IEnumerator') and use_ref:
            repl = f'{ind}object {res}_obj = {rvar}.Current;{R}\n'
            after_new = re.sub(r'__Rewind\.Reference<(?P<t>[\w.<>]+)>\(' + res + r'\)', lambda k: f'(({k["t"]}){res}_obj)', after)
        elif rtype.startswith('IEnumerable') and use_ref and use_ref['t'].startswith('IEnumerator'):
            repl = f'{ind}object {res}_obj = {rvar}.GetEnumerator();{R}\n'
            after_new = re.sub(r'__Rewind\.Reference<(?P<t>[\w.<>]+)>\(' + res + r'\)', lambda k: f'(({k["t"]}){res}_obj)', after)
        elif rtype.startswith('IList') and use_cmp:
            repl = f'{ind}long {res} = {rvar}.Count;{R}\n'
            after_new = after
        elif rtype.startswith('IList') and use_ref:
            idx = re.match(r'conv\.u8\((?P<i>[^)]*)\)', m['args'])
            if idx:
                i_expr = idx['i'].replace('this.<i>5__2', 'CG_i_5__2')
                repl = f'{ind}object {res}_obj = {rvar}[{i_expr}];{R}\n'
                after_new = re.sub(r'__Rewind\.Reference<(?P<t>[\w.<>]+)>\(' + res + r'\)', lambda k: f'(({k["t"]}){res}_obj)', after)
        elif rtype == 'IStorage':
            # two chained calls: GetStored(), then GetEnumerator() on its result
            m2 = SITE.match(after)
            ref2 = m2 and re.search(r'__Rewind\.Reference<(?P<t>[\w.<>]+)>\(' + m2['res'] + r'\)', after[m2.end():m2.end() + 300])
            if m2 and ref2:
                repl = f'{ind}object {m2["res"]}_obj = {rvar}.GetStored().GetEnumerator();{R}\n'
                after_new = after[m2.end():]
                after_new = re.sub(r'__Rewind\.Reference<(?P<t>[\w.<>]+)>\(' + m2['res'] + r'\)', lambda k: f'(({k["t"]}){m2["res"]}_obj)', after_new)
        if repl is None:
            report.append(f'{rel}:{line} receiver {rtype} {rvar}: use not recognized')
            s = s[:m.start()] + s[m.start():].replace('__call_indirect(t', '__call_indirect_unresolved(t', 1); changed = True
            continue
        s = s[:m.start()] + repl + after_new + s[m.end() + 1500:]
        n += 1; changed = True
    if changed:
        s = s.replace('__call_indirect_unresolved(t', '__call_indirect(t')
        open(f, 'w', encoding='utf-8', newline='').write(s)
print(f'085: interface calls restored {n}' + (f'; not resolved ({len(report)}): ' + '; '.join(report) if report else ''))
