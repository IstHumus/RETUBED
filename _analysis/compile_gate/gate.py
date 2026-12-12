"""Proxy compile gate, v2 — measures METHOD-BODY errors too.

Why v2: csc does not bind method bodies of an assembly that has declaration-level errors (verified with a 3-line
test: a CS0617 on an attribute hides a CS0029 in a body). v1 numbers were therefore an under-count for every assembly
with stripped-reference artifacts. v2 removes those artifacts in a GATE-ONLY copy:
  * references: Rewind's rebuilt assemblies, but mscorlib replaced by corlib_patch/mscorlib.dll
    (adds RuntimeFeature.DefaultImplementationsOfInterfaces/PortablePdb, which Unity 6 Mono supports)
  * source: port/src copied to gate_src/, then named attribute arguments that hit stripped setters (CS0617) removed,
    iterating until none are left.
Nothing here touches port/src.

usage: python gate.py [tag]   (default tag: gate)  -> compile_gate/<tag>/<asm>.log, summary printed
"""
import os, re, sys, shutil, subprocess, glob

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'port', 'src')
GSRC = os.path.join(HERE, 'gate_src')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'port')); import gamever  # game build (port/gamever.py)
REFS = os.path.join(gamever.REWIND_OUT, 'assemblies')
CORLIB = os.path.join(HERE, 'corlib_patch', 'mscorlib.dll')
CSC = os.path.join(HERE, '..', 'tools', 'roslyn', 'pkg', 'tasks', 'netcore', 'bincore', 'csc.dll')
SHIM = os.path.join(HERE, 'shim', 'PseudoAttributes.cs')
tag = sys.argv[1] if len(sys.argv) > 1 else 'gate'
OUT = os.path.join(HERE, tag)
NOWARN = 'CS0436,CS0108,CS0114,CS0162,CS0168,CS0169,CS0219,CS0414,CS0649,CS0067,CS8019'
ERR = re.compile(r'^(.+?\.cs)\((\d+),(\d+)\): error (CS\d+): (.*)$')


def compile_asm(asm):
    rsp = os.path.join(OUT, asm + '.rsp')
    with open(rsp, 'w', encoding='utf-8') as o:
        o.write(f'-nologo -nostdlib+ -target:library -langversion:9 -unsafe+ -nowarn:{NOWARN} -warnaserror-\n')
        o.write(f'-out:"{os.path.join(OUT, asm + ".dll")}"\n')
        for r in sorted(glob.glob(os.path.join(REFS, '*.dll'))):
            b = os.path.splitext(os.path.basename(r))[0]
            if b == asm: continue
            o.write(f'-r:"{CORLIB if b == "mscorlib" else r}"\n')
        for f in glob.glob(os.path.join(GSRC, asm, '**', '*.cs'), recursive=True): o.write(f'"{f}"\n')
        o.write(f'"{SHIM}"\n')
    log = os.path.join(OUT, asm + '.log')
    with open(log, 'w', encoding='utf-8') as lf:
        subprocess.run(['dotnet', CSC, '@' + rsp], stdout=lf, stderr=subprocess.STDOUT)
    return [ERR.match(l.strip()) for l in open(log, encoding='utf-8', errors='replace')]


def strip_named_arg(path, line, col):
    """Remove the named attribute argument that starts at (line, col) in the gate copy."""
    L = open(path, encoding='utf-8').read().split('\n')
    s = L[line - 1]; i = col - 1
    m = re.match(r'(\w+)\s*=\s*("(?:[^"\\]|\\.)*"|[^,)\]]+)', s[i:])
    if not m: return False
    a, z = i, i + m.end()
    rest = s[z:]
    if rest.lstrip().startswith(','):
        z += len(rest) - len(rest.lstrip()) + 1          # "x = 1, "  -> drop trailing comma
    else:
        pre = s[:a].rstrip()
        if pre.endswith(','): a = len(pre) - 1              # ", x = 1" -> drop leading comma
    L[line - 1] = s[:a] + s[z:]
    open(path, 'w', encoding='utf-8', newline='').write('\n'.join(L))
    return True


def main():
    if os.path.isdir(GSRC): shutil.rmtree(GSRC)
    shutil.copytree(SRC, GSRC)
    os.makedirs(OUT, exist_ok=True)
    total = 0
    for asm in sorted(os.listdir(GSRC)):
        stripped = 0
        for _ in range(4):
            errs = [m for m in compile_asm(asm) if m]
            hits = [(m.group(1), int(m.group(2)), int(m.group(3))) for m in errs if m.group(4) == 'CS0617']
            if not hits: break
            for f, l, c in sorted(set(hits), key=lambda x: (x[0], -x[1], -x[2])):
                stripped += strip_named_arg(f if os.path.isabs(f) else os.path.join(os.getcwd(), f), l, c)
        n = len(errs); total += n
        print(f'{asm:32s} errors={n:6d}   (gate-stripped {stripped} attribute args)')
    print(f'TOTAL errors={total}')

main()
