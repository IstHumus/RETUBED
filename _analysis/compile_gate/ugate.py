"""Unity compile gate ("ugate") — the real compiler, references and source generators, without the editor.

Reuses the response files Unity's build system wrote for the T3 project (unity/PortT3, made by
port/unity_test_kit/tools/stage_recovered_code.py --packages --stubs and opened once in the editor), but:
  * sources come straight from port/src (minus code Unity's generators re-create, same rule as staging),
  * each recovered assembly is compiled in dependency order into compile_gate/<tag>/,
  * a recovered dependency that failed is replaced by Rewind's rebuilt DLL (_analysis/rewind_out/assemblies), so every
    assembly is measured even when the ones below it still have errors (Unity itself stops at the first failure).
Compiler: Unity's own Roslyn (Editor/Data/DotNetSdkRoslyn/csc.dll), Entities/Properties source generators as analyzers.

usage: python ugate.py [tag] [--only Asm]   (default tag: ugate)  -> <tag>/<asm>.log, summary printed
"""
import os, re, sys, glob, subprocess, collections, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
# PORT_SRC (as port/patches/_lib.py): the compiler-guided patches (028, 029, 054, ...) must compile the tree they edit
SRC = os.environ.get('PORT_SRC') or os.path.join(ROOT, 'port', 'src')
PROJ = os.path.join(ROOT, 'unity', 'PortT3')
sys.path.insert(0, os.path.join(ROOT, 'port')); import localpaths  # machine-specific folders (local_paths.env)
UNITY = localpaths.get('UNITY_EDITOR_DATA', required=False)   # the Unity editor's Editor/Data folder
CSC = os.path.join(UNITY or '<UNITY_EDITOR_DATA not set: see port/localpaths.py>', 'DotNetSdkRoslyn', 'csc.dll')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'port')); import gamever  # game build (port/gamever.py)
REWIND = os.path.join(gamever.REWIND_OUT, 'assemblies')
# third-party assemblies recovered from source (I2.Runtime, REPAIRS #102) come first: the studio's code references them
THIRD_PARTY = ['I2.Runtime', 'DOTween', 'DOTween.Modules', 'Sirenix.OdinInspector.Attributes', 'Sirenix.Utilities',
               'Sirenix.Serialization.Config', 'Sirenix.Serialization', 'TechniePhysicsCreator', 'Oculus.Haptics',
               'LoopScrollRect.Runtime', 'BrewedInk.MarkdownSupport.Markdig', 'BrewedInk.MarkdownSupport.Highlight',
               'BrewedInk.MarkdownSupport', 'atmoky.truespatialfmod.runtime']   # recovered from source when port/src has them
# UGATE_THIRD_PARTY=Asm1,Asm2 (dependency order): more third-party assemblies under recovery, for a scratch tree, without
# editing this list (work packages run in parallel; the lead adds an assembly here when it is integrated)
THIRD_PARTY += [a for a in os.environ.get('UGATE_THIRD_PARTY', '').split(',') if a and a not in THIRD_PARTY]
ALL = THIRD_PARTY + ['Footlong.Content.System', 'Footlong.Save', 'Footlong.Damage', 'FootlongAI', 'Footlong.Ballistics',
       'Footlong.Content.Definitions', 'Footlong', 'Footlong.Platforms.Meta', 'Assembly-CSharp']   # what `ugate.py` gates
# ORDER is what the compiler-guided patches (028 029 030 032 033 035 036 054 055 056 058) compile and rewrite. Pinned
# to the 16 assemblies of their last from-scratch replay (baseline d719965): third-party assemblies integrated later get
# their repairs from their own patches, and growing this list changes what those patches do on a fresh replay
# (028 then writes PortRaw.cs into Markdig and patch 181 stops: recomp/SPIKES.md S4).
ORDER = ['I2.Runtime', 'DOTween', 'DOTween.Modules', 'Sirenix.OdinInspector.Attributes', 'Sirenix.Utilities',
         'Sirenix.Serialization.Config', 'Sirenix.Serialization', 'Footlong.Content.System', 'Footlong.Save',
         'Footlong.Damage', 'FootlongAI', 'Footlong.Ballistics', 'Footlong.Content.Definitions', 'Footlong',
         'Footlong.Platforms.Meta', 'Assembly-CSharp']
ERR = re.compile(r'^(.+?)\((\d+),(\d+)\): error ([A-Z]+\d+): (.*)$')   # CS and analyzer (EA, SGxxx) errors


def unity_generated(path):
    n = os.path.basename(path)
    return (n == 'UnitySourceGeneratedAssemblyMonoScriptTypes_v1.cs' or n.startswith('__UnmanagedPostProcessorOutput__')
            or n.startswith('__JobReflectionRegistrationOutput__')
            or (n == 'AssemblyTypeRegistry.cs' and path.replace(os.sep, '/').endswith('Unity/Entities/CodeGeneratedRegistry/AssemblyTypeRegistry.cs')))


def dag_dir():
    d = glob.glob(os.path.join(PROJ, 'Library', 'Bee', 'artifacts', '*.dag'))
    d = [x for x in d if os.path.exists(os.path.join(x, 'Footlong.rsp'))]
    if not d: sys.exit('no Unity response files: open unity/PortT3 in the editor once (batch mode is fine)')
    return d[0]


def compile_asm(asm, out, dag, ok, order=None):
    order = order or ORDER   # main() passes ALL; the compiler-guided patches get the pinned ORDER
    rsp_in = os.path.join(dag, asm + '.rsp')
    derived = not os.path.exists(rsp_in)
    if derived:
        # an assembly Unity's project still has as a precompiled stub (no response file): Footlong's references and
        # defines, without the source generators and without the recovered assemblies and itself
        rsp_in = os.path.join(dag, 'Footlong.rsp')
    lines = open(rsp_in, encoding='utf-8').read().split('\n')
    o = []
    fallback = []
    for l in lines:
        if l.startswith('-out:'): o.append(f'-out:"{os.path.join(out, asm + ".dll")}"'); continue
        if l.startswith('-refout:') or l.startswith('"Assets/Recovered/'): continue
        if derived and (l.startswith('-analyzer:') or l.startswith('-generatedfilesout')): continue
        m = re.match(r'-r:"Assets/Plugins/RewindStubs/(.+)\.dll"', l)
        if m and m.group(1) in order:
            dep = m.group(1)
            # a derived response file keeps the recovered assemblies before this one (DOTween.Modules -> DOTween)
            if dep == asm or (derived and order.index(dep) > order.index(asm)): continue
            if dep in ok: o.append(f'-r:"{os.path.join(out, dep + ".dll")}"')
            else: o.append(l); fallback.append(dep)
            continue
        m = re.match(r'-r:"Library/Bee/artifacts/[^"/]+/(.+)\.ref\.dll"', l)
        if m and m.group(1) in order:
            dep = m.group(1)
            if derived: continue
            if dep in ok: o.append(f'-r:"{os.path.join(out, dep + ".dll")}"')
            else: o.append(f'-r:"{os.path.join(REWIND, dep + ".dll")}"'); fallback.append(dep)
            continue
        o.append(l)
    srcs = [f for f in glob.glob(os.path.join(SRC, asm, '**', '*.cs'), recursive=True) if not unity_generated(f)]
    if len(srcs) < 2:   # an empty assembly "compiles" - never report that as OK
        return 1, [('(sources)', '0', '0', 'FAIL', f'no source files under port/src/{asm}')], []
    o += [f'"{f}"' for f in srcs]
    gen_dir = os.path.join(out, 'generated', asm); os.makedirs(gen_dir, exist_ok=True)
    o.append(f'-generatedfilesout:"{gen_dir}"')
    rsp = os.path.join(out, asm + '.rsp')
    open(rsp, 'w', encoding='utf-8').write('\n'.join(o) + '\n')
    log = os.path.join(out, asm + '.log')
    with open(log, 'w', encoding='utf-8') as lf:
        rc = subprocess.run(['dotnet', CSC, '@' + rsp], cwd=PROJ, stdout=lf, stderr=subprocess.STDOUT).returncode
    errs = set()
    for l in open(log, encoding='utf-8', errors='replace'):
        m = ERR.match(l.strip())
        if m: errs.add(m.groups())
    if rc != 0 and not errs:   # e.g. a missing reference DLL: csc fails with a non-CS diagnostic or none at all
        errs.add(('(compiler)', '0', '0', 'FAIL', f'csc exit {rc} without CS errors - see {log}'))
    return rc, sorted(errs), fallback


def main():
    args = sys.argv[1:]
    only = args[args.index('--only') + 1] if '--only' in args else None
    tag = next((a for a in args if not a.startswith('--') and a != only), 'ugate')
    out = os.path.join(HERE, tag); os.makedirs(out, exist_ok=True)
    dag = dag_dir()
    ok, total, by_code = set(), 0, collections.Counter()
    for asm in ALL:
        if asm in THIRD_PARTY and not os.path.isdir(os.path.join(SRC, asm)):
            continue   # a tree without it (v200551, or before #102): Footlong keeps the stub reference
        if only and asm != only:
            if os.path.exists(os.path.join(out, asm + '.dll')) and os.path.exists(os.path.join(out, asm + '.ok')): ok.add(asm)
            continue
        t0 = time.time()
        rc, errs, fb = compile_asm(asm, out, dag, ok, ALL)
        marker = os.path.join(out, asm + '.ok')
        if rc == 0 and not errs: ok.add(asm); open(marker, 'w').close()
        elif os.path.exists(marker): os.remove(marker)
        total += len(errs)
        codes = collections.Counter(e[3] for e in errs); by_code.update(codes)
        gen = sum(1 for e in errs if 'GeneratedCode' in e[0] or e[0].endswith('.g.cs'))
        print(f'{asm:30s} errors={len(errs):5d} (source-generated {gen:4d})  {time.time() - t0:5.1f}s'
              + (f'  [Rewind DLL for: {", ".join(fb)}]' if fb else '') + ('  OK' if asm in ok else ''))
        if codes: print('    ' + '  '.join(f'{k}:{v}' for k, v in codes.most_common(10)))
    print(f'TOTAL errors={total}   ' + '  '.join(f'{k}:{v}' for k, v in by_code.most_common(12)))


if __name__ == '__main__':
    main()
