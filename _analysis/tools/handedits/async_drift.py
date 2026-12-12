"""Which async/iterator rebuilds in a hand-edit file now describe changed code? (see port/REPAIRS.md #069)

usage: python async_drift.py <hand_edits.txt> [--show NAME]
A hand-edit block that deletes a compiler-made state machine (`struct CG_<Method>_d__N`) goes with a block that
rewrites <Method> as an `async` method from that state machine. On a newer game build the stub that starts the state
machine looks the same even if the logic inside changed, so the rewrite would apply cleanly with stale logic.
For each such state machine this decompiles it from Rewind's rebuilt assemblies of the reference build and of the
selected build (ilx, ILSpy's engine, async transforms off), normalizes the d__N numbering, and compares.
"""
import os, re, sys, subprocess, difflib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'port'))
import gamever  # noqa: E402
sys.path.insert(0, os.path.join(gamever.ROOT, 'port', 'patches'))
from _handedits import parse  # noqa: E402

ILX = os.path.join(gamever.ROOT, '_analysis', 'tools', 'ilx', 'bin', 'ilx.dll')
REF_ASM = os.path.join(gamever.ROOT, '_analysis', 'rewind_out', 'assemblies')
NEW_ASM = os.path.join(gamever.REWIND_OUT, 'assemblies')
blocks = parse(open(sys.argv[1], encoding='utf-8', newline='').read())


def namespace_of(rel, cls):
    # the type's namespace from the reference build's Rewind source
    p = os.path.join(gamever.ROOT, '_analysis', 'rewind_out', 'src', *rel.split('/'))
    s = open(p, encoding='utf-8', errors='replace').read() if os.path.exists(p) else ''
    m = re.search(r'(?m)^namespace ([\w.]+)', s)
    return m.group(1) if m else None


def outer_class(rel):
    return os.path.splitext(os.path.basename(rel))[0]


def raw_types(asm_dir, asm, full_outer):
    """state-machine nested types of a class: '<Method>d__N' names"""
    out = subprocess.run(['dotnet', ILX, os.path.join(asm_dir, asm + '.dll'), asm_dir, full_outer], capture_output=True,
                         text=True, encoding='utf-8').stdout
    return out


def norm(text):
    t = re.sub(r'<(\w+)>d__\d+', r'<\1>d__N', text)
    t = re.sub(r'//IL_[0-9a-f]+.*', '', t)
    return [l.rstrip() for l in t.split('\n') if l.strip()]


def extract(src, method):
    m = re.search(r'(?m)^(\t*)(?:\[[^\n]*\]\n\1)*(?:private|internal|public)[^\n]*(?:struct|class) <' + re.escape(method) + r'>d__\d+\b[^\n]*\n\1\{\n.*?\n\1\}\n', src, re.S)
    return m.group(0) if m else None


asm_of = lambda rel: rel.split('/')[0] if not rel.startswith('Footlong/') else 'Footlong'
seen = set()
results = []
for rel, old, new in blocks:
    for name in re.findall(r'(?:struct|class) CG_(\w+?)_d__\d+\b', old):
        if re.search(r'(?:struct|class) CG_' + name + r'_d__\d+\b', new) or (rel, name) in seen: continue
        seen.add((rel, name))
        ns = namespace_of(rel, outer_class(rel))
        full = (ns + '.' if ns else '') + outer_class(rel)
        asm = 'Footlong' if rel.startswith('Footlong/') else rel.split('/')[0]
        a = extract(raw_types(REF_ASM, asm, full), name)
        b = extract(raw_types(NEW_ASM, asm, full), name)
        if a is None or b is None:
            results.append((rel, name, 'NOT FOUND in ' + ('reference' if a is None else gamever.VERSION), None)); continue
        na, nb = norm(a), norm(b)
        if na == nb:
            results.append((rel, name, 'same', None))
        else:
            d = [l for l in difflib.unified_diff(na, nb, lineterm='', n=0) if l[:1] in '+-' and not l.startswith(('+++', '---'))]
            results.append((rel, name, f'CHANGED ({len(d)} lines)', d))
for rel, name, st, d in results:
    print(f'{st:22} {name:40} {rel}')
    if d and ('--show' in sys.argv and sys.argv[sys.argv.index('--show') + 1] in (name, 'all')):
        print('\n'.join('      ' + l[:160] for l in d[:80]))
