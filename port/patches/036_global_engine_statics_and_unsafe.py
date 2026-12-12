"""Global (see port/REPAIRS.md #036): engine private statics / internal calls, missing `unsafe`.

* Vector2/Vector3 `zeroVector`, `upVector`, ... are the private static fields behind the public `zero`, `up`, ...
  properties (inlined getters) -> the properties (CS0117).
* Matrix4x4.Internal_TRS / Vector3.Internal_Slerp / Internal_RotateTowards (inlined public wrappers) -> TRS / Slerp /
  RotateTowards, `in` argument modifiers dropped (same as #011 for Quaternion).
* CS0214 (pointer use outside an unsafe context): `unsafe` added to the enclosing method/property/constructor
  (compiler-guided; the IL had no such notion, the decompiler emits pointers where the native code used them).
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
stats = dict(statics=0, internal_calls=0, unsafe=0)
CALLS = {'Matrix4x4.Internal_TRS': 'Matrix4x4.TRS', 'Vector3.Internal_Slerp': 'Vector3.Slerp',
         'Vector3.Internal_RotateTowards': 'Vector3.RotateTowards', 'Vector3.Internal_SlerpUnclamped': 'Vector3.SlerpUnclamped'}


def drop_in_modifiers(s, open_paren):
    """Remove `in ` at the start of each top-level argument of the call whose '(' is at open_paren."""
    depth, i, out, arg_start = 0, open_paren, [], True
    while i < len(s):
        c = s[i]
        if c in '([{': depth += 1
        elif c in ')]}':
            depth -= 1
            if depth == 0: out.append(c); return ''.join(out), i + 1
        if depth == 1 and arg_start and s.startswith('in ', i):
            i += 3; arg_start = False; continue
        if not c.isspace(): arg_start = (depth == 1 and c in '(,')
        elif depth == 1 and out and out[-1] == ',': arg_start = True
        out.append(c); i += 1
    return None, None


for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    # `ref Vector3.upVector...` needs a field: the PortRaw_<asm> copy (#028 template); everything else: the property
    asm = os.path.relpath(f, SRC).split(os.sep)[0]
    cls = 'global::Footlong.PortCompat.PortRaw_' + re.sub(r'\W', '_', asm)
    s, n = re.subn(r'\bref Vector([23])\.(zero|one|up|down|left|right|forward|back)Vector\b', lambda m: f'ref {cls}.Vector{m.group(1)}_{m.group(2)}', s)
    stats['statics'] += n
    s, n = re.subn(r'\bVector([23])\.(zero|one|up|down|left|right|forward|back|positiveInfinity|negativeInfinity)Vector\b', r'Vector\1.\2', s)
    stats['statics'] += n
    for old, new in CALLS.items():
        while old + '(' in s:
            i = s.index(old + '(')
            args, end = drop_in_modifiers(s, i + len(old))
            if args is None: break
            s = s[:i] + new + args + s[end:]; stats['internal_calls'] += 1
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)

# compiler-guided: CS0214 -> add `unsafe` to the enclosing member
SIG = re.compile(r'^(?P<ind>\t+)(?:\[[^\n]*\]\s*)*(?P<mods>(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|extern|async|new|readonly)\s+)*)'
                 r'(?!(?:while|if|for|foreach|switch|using|lock|catch|fixed|return|else|do|try|unsafe)\b)(?P<rest>[\w<>\[\],.? ]+?\s+\w+\s*(?:<[^>\n]*>)?\s*\([^\n]*\)|\w+\s*\([^\n]*\)|[\w<>\[\],.? ]+\s+\w+)\s*(?:where [^\n]*)?\n(?P=ind)\{', re.M)
if os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
    import ugate
    out = os.path.join(tempfile.gettempdir(), 'port036_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    dag = ugate.dag_dir(); ok = set(); sites = {}
    for asm in ugate.ORDER:
        rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
        if rc == 0 and not errs: ok.add(asm)
        for fn, ln, col, code, msg in errs:
            if code == 'CS0214': sites.setdefault(fn, set()).add(int(ln))
    for fn, lines in sites.items():
        s = open(fn, encoding='utf-8').read()
        starts = [s.count('\n', 0, 0)]
        line_off = [0]
        for k, ch in enumerate(s):
            if ch == '\n': line_off.append(k + 1)
        spans = []
        for m in SIG.finditer(s):
            try: spans.append((m, _block_end(s, m.end() - 1)))
            except ValueError: pass
        targets = set()
        for ln in lines:
            pos = line_off[ln - 1]
            enc = [(m, z) for m, z in spans if m.start() <= pos < z]
            if enc: targets.add(max(enc, key=lambda t: t[0].start())[0].start())
        for st in sorted(targets, reverse=True):
            m = SIG.match(s, st)
            if 'unsafe' in m['mods'].split(): continue
            ins = m.start('mods') + len(m['mods'])
            s = s[:ins] + 'unsafe ' + s[ins:]; stats['unsafe'] += 1
        open(fn, 'w', encoding='utf-8', newline='').write(s)
print('036:', stats)
