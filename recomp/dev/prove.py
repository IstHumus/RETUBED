"""Developer proofs for the converter: re-run them after any change to the pipeline, the patches or the player.

usage:
  python recomp/dev/prove.py --all --work <convert work dir> --roslyn <csc folder> --port-src port/src
         --managed <Managed folder of a Unity-built player> [--pre-ilpp <Bee player dag folder>]
         [--rewind <Rewind folder> --apk <apk> --tracked <tracked rewind_out/src>] [--no-tests]

  1 tests      the unit tests (recomp/tests)
  2 rewind     one scoped Rewind run (Footlong.Damage) into scratch, byte for byte against the tracked Rewind tree,
               with the converter's path normalization (needs --rewind --apk --tracked)
  3 tree       the patched tree (<work>/patch/project/Assets/Recovered) against port/src, every file byte for byte
  4 surface    every DLL of <work>/dlls against the same-named DLL in --managed: full metadata surface (types, fields,
               methods with signatures, properties, events, private and compiler-generated included). Each difference
               must belong to a known, explained class, else the proof fails:
                 burst     members Burst's IL post-processor adds (the converter does not run it, by design)
                 template  Assembly-CSharp's `Readme` (Unity's project template, not game code) and its MonoScript entry
                 monoscript  the MonoScript table type (and its data blobs) when Unity's generator was not given
                 changed   types named by --changed: code newer than the reference player (patches or kit code that
                           landed after it was built); reported, not failed
               and against --pre-ilpp for the compile stage's own output (only `template` expected)
  5 ilpp       no Burst direct-call member in any DLL; ISystem forwarders: the same count per assembly as --managed
  6 stubs      the 4 quieted stubs byte-identical to --managed's
Exit code 0 when every proof passes. The older form (--work --out ...) without --all runs 3 and 4 only.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RECOMP = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, RECOMP)
from recomplib import compile as C, dotnet  # noqa: E402

BURST = re.compile(r'\$BurstDirectCall|\$BurstManaged|\$BurstDirectCallInitializer|\$PostfixBurstDelegate')
FORWARDER = re.compile(r' method static \S+ __codegen__On\w*\(')


def surface(tool, dll):
    out = subprocess.run(['dotnet', tool, 'surface', dll, '--all'], capture_output=True, encoding='utf-8', errors='replace', check=True).stdout
    lines = out.splitlines()
    return set(lines[1:])


def classify(line, asm):
    if BURST.search(line):
        return 'burst'
    if asm == 'Assembly-CSharp' and (line.startswith('Readme') or ' Readme' in line or '<PrivateImplementationDetails>' in line):
        return 'template'   # Unity's Readme.cs is in Unity's Assembly-CSharp; its MonoScript entry changes the table data
    if 'UnitySourceGeneratedAssemblyMonoScriptTypes_v1' in line:
        return 'monoscript'
    return None


def compare_dirs(tool, mine, ref, names, label, allowed, changed=()):
    ok = True
    for n in names:
        a, b = os.path.join(mine, n + '.dll'), os.path.join(ref, n + '.dll')
        if not os.path.exists(b):
            print(f'  {n:38s} (no reference DLL)'); continue
        sa, sb = surface(tool, a), surface(tool, b)
        diff = [(l, 'A') for l in sa - sb] + [(l, 'B') for l in sb - sa]
        classes = {}
        unexplained = []
        # without Unity's MonoScript generator the table type is missing, and with it the <PrivateImplementationDetails>
        # blobs that hold its data
        no_table = any('UnitySourceGeneratedAssemblyMonoScriptTypes_v1' in l for l, _ in diff)
        for l, side in diff:
            k = classify(l, n)
            if k is None and no_table and '<PrivateImplementationDetails>' in l:
                k = 'monoscript'
            if k is None and changed and l.replace('type ', '', 1).startswith(tuple(changed)):
                k = 'changed'   # a type the reference build predates (patches / kit code newer than it)
            if k in allowed:
                classes[k] = classes.get(k, 0) + 1
            else:
                unexplained.append(f'{side}: {l}')
        state = 'SAME' if not diff else ('explained' if not unexplained else 'DIFF')
        extra = ', '.join(f'{k} {v}' for k, v in sorted(classes.items()))
        print(f'  {n:38s} {state:9s} lines {len(sa)}/{len(sb)}' + (f'  [{extra}]' if extra else ''))
        for u in unexplained[:10]:
            print('      ' + u)
        ok &= not unexplained
    print(f'  {label}: {"PASS" if ok else "FAIL"}')
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--work', required=True); ap.add_argument('--out')
    ap.add_argument('--roslyn', required=True); ap.add_argument('--port-src', required=True)
    ap.add_argument('--managed', required=True); ap.add_argument('--pre-ilpp')
    ap.add_argument('--rewind'); ap.add_argument('--apk'); ap.add_argument('--tracked')
    ap.add_argument('--no-tests', action='store_true')
    ap.add_argument('--changed', default='', help='comma list of type-name prefixes the reference player predates '
                    '(patches or kit code that landed after it was built): their differences are reported, not failed')
    a = ap.parse_args()
    work = os.path.abspath(a.work)
    results = {}
    tool = dotnet.build_tool('MetaSurface', dotnet.find_csc(a.roslyn), os.path.join(work, 'tools'))

    if a.all and not a.no_tests:
        print('== 1 tests')
        r = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', os.path.join(RECOMP, 'tests')],
                           capture_output=True, encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
        print('  ' + (r.stderr.strip().splitlines() or ['?'])[-1])
        results['tests'] = r.returncode == 0

    if a.all and a.rewind and a.apk and a.tracked:
        print('== 2 rewind (Footlong.Damage, scoped, invariant culture)')
        import convert
        tmp = tempfile.mkdtemp(prefix='recomp_prove_')
        try:
            exe = os.path.join(a.rewind, 'current', 'rewind.exe')
            out = os.path.join(tmp, 'run')
            subprocess.run([exe, 'decompile', os.path.abspath(a.apk), '-o', out, '--csharp', '9', '--assembly', 'Footlong.Damage'],
                           cwd=os.path.dirname(exe), capture_output=True, env=dict(os.environ, DOTNET_SYSTEM_GLOBALIZATION_INVARIANT='1'))
            convert.normalize_paths(os.path.join(out, 'src'), out)
            rc = subprocess.call([sys.executable, os.path.join(HERE, 'tree_compare.py'), os.path.join(out, 'src', 'Footlong.Damage'),
                                  os.path.join(a.tracked, 'Footlong.Damage')])
            results['rewind'] = rc == 0
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    print('== 3 tree: patched tree vs port/src')
    tree = os.path.join(work, 'patch', 'project', 'Assets', 'Recovered')
    results['tree'] = subprocess.call([sys.executable, os.path.join(HERE, 'tree_compare.py'), tree, a.port_src]) == 0

    dlls = os.path.join(work, 'dlls') if a.all else os.path.abspath(a.out or os.path.join(work, 'dlls'))
    names = [n for n in C.load_description()['order'] if os.path.exists(os.path.join(dlls, n + '.dll'))]
    changed = [x for x in a.changed.split(',') if x]
    print(f'== 4 surface: {dlls} vs {a.managed}')
    results['surface'] = compare_dirs(tool, dlls, a.managed, names, 'final DLLs vs player', {'burst', 'template', 'monoscript', 'changed'}, changed)
    if a.pre_ilpp:
        print(f'== 4b surface: compile stage vs {a.pre_ilpp} (before IL post-processing)')
        results['surface_pre_ilpp'] = compare_dirs(tool, os.path.join(work, 'compile'), a.pre_ilpp, names,
                                                   'compile vs Unity compile', {'template', 'monoscript', 'changed'}, changed)

    if a.all:
        print('== 5 ilpp: Burst stubs and ISystem forwarders')
        ok = True
        for n in names:
            sa = surface(tool, os.path.join(dlls, n + '.dll'))
            burst = sum(1 for l in sa if BURST.search(l))
            fwd = sum(1 for l in sa if FORWARDER.search(l))
            ref = os.path.join(a.managed, n + '.dll')
            rfwd = sum(1 for l in surface(tool, ref) if FORWARDER.search(l)) if os.path.exists(ref) else None
            if fwd or burst or rfwd:
                print(f'  {n:38s} forwarders {fwd} (reference {rfwd}), Burst members {burst}')
            ok &= burst == 0 and (rfwd is None or fwd == rfwd)
        results['ilpp'] = ok
        print(f'  ilpp: {"PASS" if ok else "FAIL"}')
        print('== 6 stubs: quieted stubs vs the reference player\'s')
        from recomplib.manifest import file_sha256
        ok = True
        for n in ('BrainCloud', 'BrainCloudPlugin', 'Oculus.Platform', 'Oculus.VR'):
            same = file_sha256(os.path.join(dlls, n + '.dll')) == file_sha256(os.path.join(a.managed, n + '.dll'))
            print(f'  {n:38s} {"byte-identical" if same else "DIFFERS"}')
            ok &= same
        results['stubs'] = ok

    print('RESULT: ' + ', '.join(f'{k} {"pass" if v else "FAIL"}' for k, v in results.items()))
    sys.exit(0 if all(results.values()) else 1)


if __name__ == '__main__':
    main()
