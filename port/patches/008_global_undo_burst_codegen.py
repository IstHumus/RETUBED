"""Global: undo Burst's direct-call code generation (see port/REPAIRS.md #008).

For each `[BurstCompile]` static method X, Burst's IL post-processor produced, and Rewind recovered:
  * `X_BurstManaged(...)`               — the ORIGINAL body
  * `X(...)` { X_<id>_BurstDirectCall.Invoke(...) }  + [MonoPInvokeCallback(typeof(X_<id>_PostfixBurstDelegate))]
  * `class X_<id>_BurstDirectCall`, `delegate X_<id>_PostfixBurstDelegate`
  * callers inlined to `X_<id>_BurstDirectCall.Invoke(...)`
Restored to the source form (body back in X, generated members deleted, callers call X). Also deletes the
`__JobReflectionRegistrationOutput__*.cs` files. Unity's Burst/Entities tooling regenerates all of this in a real project;
keeping the recovered copies would produce duplicate definitions there (and they reference internal Unity types).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end, remove_type

def span_with_attrs(s, start):
    """Start of the line at `start`, extended upward over attribute lines."""
    ls = s.rfind('\n', 0, start) + 1
    while True:
        pe = ls - 1; ps = s.rfind('\n', 0, pe) + 1
        if pe > 0 and s[ps:pe].strip().startswith('['): ls = ps
        else: return ls

def cut_member(s, start):
    """Remove the member whose declaration starts at `start` (attrs + braces/semicolon) and one trailing blank line."""
    a = span_with_attrs(s, start)
    brace = s.find('{', start); semi = s.find(';', start)
    z = semi + 1 if semi != -1 and (brace == -1 or semi < brace) else _block_end(s, brace)
    while z < len(s) and s[z] in ' \t': z += 1
    for _ in range(2):
        if s.startswith('\n', z): z += 1
    return s[:a] + s[z:]

removed_files = 0
for f in glob.glob(os.path.join(SRC, '**', '__JobReflectionRegistrationOutput__*.cs'), recursive=True) + glob.glob(os.path.join(SRC, '**', '_BurstDirectCallInitializer.cs'), recursive=True):
    os.remove(f); removed_files += 1

restored = 0; problems = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '_BurstDirectCall' not in s: continue
    rel = os.path.relpath(f, SRC)
    for dm in list(re.finditer(r'class (\w+?)_([0-9A-F]{8})_BurstDirectCall\b', s)):
        name, bid = dm.group(1), dm.group(2)
        direct = f'{name}_{bid}_BurstDirectCall'; deleg = f'{name}_{bid}_PostfixBurstDelegate'
        mm = re.search(r'^[ \t]*(?:\[[^\n]*\]\s*)*((?:\w+ )*?)[\w<>\[\],. ]+ ' + re.escape(name) + r'_BurstManaged\(', s, re.M)
        sm = re.search(r'^[ \t]*((?:\w+ )*?)[\w<>\[\],. ]+ ' + re.escape(name) + r'\([^\n]*\)\s*\n[ \t]*\{\s*\n[ \t]*(?:return )?' + re.escape(direct) + r'\.Invoke\(', s, re.M)
        if not mm or not sm:
            problems.append(f'{rel}: {name}: managed={bool(mm)} stub={bool(sm)}'); continue
        mbody_open = s.index('{', mm.end()); mbody = s[mbody_open:_block_end(s, mbody_open)]
        managed_unsafe = 'unsafe' in mm.group(1).split()
        # 1) stub X: new body, drop [MonoPInvokeCallback], add unsafe if the managed body needed it
        sbody_open = s.index('{', sm.end() - len(direct) - 20)
        sbody_end = _block_end(s, sbody_open)
        sig_line_start = s.rfind('\n', 0, sm.start(1) if sm.start(1) >= 0 else sm.start()) + 1
        header = s[sig_line_start:sbody_open]
        if managed_unsafe and 'unsafe' not in header.split():
            header = re.sub(r'\bstatic\b', 'unsafe static', header, count=1)
        s = s[:sig_line_start] + header + mbody + s[sbody_end:]
        a = span_with_attrs(s, sig_line_start)
        attrs = re.sub(r'^[ \t]*\[MonoPInvokeCallback\([^\n]*\)\]\n', '', s[a:sig_line_start], flags=re.M)
        s = s[:a] + attrs + s[sig_line_start:]
        # 2) delete X_BurstManaged, the direct-call class, the delegate
        mm2 = re.search(r'[\w>\]] ' + re.escape(name) + r'_BurstManaged\(', s)
        s = cut_member(s, mm2.start())
        s = remove_type(s, f'class {direct}')
        dl = re.search(r'delegate [^\n]* ' + re.escape(deleg) + r'\(', s)
        if dl: s = cut_member(s, dl.start())
        # 3) callers
        s = s.replace(f'{direct}.Invoke(', f'{name}(')
        restored += 1
    open(f, 'w', encoding='utf-8', newline='').write(s)
    if '_BurstDirectCall' in s or '_PostfixBurstDelegate' in s:
        problems.append(f'{rel}: generated Burst names remain')
print(f'008: Burst methods restored {restored}, JobReflectionRegistration files deleted {removed_files}, problems {len(problems)}')
for p in problems: print('   ', p)
