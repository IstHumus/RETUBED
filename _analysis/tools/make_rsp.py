"""Write the csc response files of the Cecil tools (_analysis/tools/cecil/*.rsp) and of the corlib patcher
(_analysis/compile_gate/corlib_patch/*.rsp) for THIS machine. They name the local .NET runtime's reference assemblies
(and quiet.rsp the local Mono.Cecil.dll), so they are generated here instead of kept in the repository.

usage: python _analysis/tools/make_rsp.py [--runtime <dotnet>/shared/Microsoft.NETCore.App/<version>] [--out DIR] [--check]
  default runtime: the newest Microsoft.NETCore.App 10.x that `dotnet --list-runtimes` reports (else the newest)
  --out DIR: write the files under DIR (same relative paths) instead of in place
  --check:   only compare with the files in place (ignoring the runtime version) and report
"""
import os, re, subprocess, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
REFS = ['System.Runtime.dll', 'System.Console.dll', 'System.Private.CoreLib.dll', 'System.Linq.dll',
        'System.Collections.dll', 'netstandard.dll']
CECIL_ABS = ROOT.replace(os.sep, '/') + '/_analysis/tools/cecil/Mono.Cecil.dll'
# response file -> (output, extra references, sources)
RSP = {
    '_analysis/compile_gate/corlib_patch/asmrefs.rsp': ('AsmRefs.dll', ['Mono.Cecil.dll'], []),
    '_analysis/compile_gate/corlib_patch/build.rsp': ('PatchCorlib.dll', ['Mono.Cecil.dll'], ['PatchCorlib.cs']),
    '_analysis/tools/cecil/apidiff.rsp': ('ApiDiff.dll', ['Mono.Cecil.dll'], []),
    '_analysis/tools/cecil/asmattrscs.rsp': ('AsmAttrsCs.dll', ['Mono.Cecil.dll'], []),
    '_analysis/tools/cecil/asminfo.rsp': ('AsmInfo.dll', ['Mono.Cecil.dll'], []),
    '_analysis/tools/cecil/callclosure.rsp': ('CallClosure.dll', ['Mono.Cecil.dll'], []),
    '_analysis/tools/cecil/memberrefs.rsp': ('MemberRefs.dll', ['Mono.Cecil.dll'], []),
    '_analysis/tools/cecil/methodattrs.rsp': ('MethodAttrs.dll', ['Mono.Cecil.dll'], []),
    '_analysis/tools/cecil/quiet.rsp': ('QuietStubs.dll', [CECIL_ABS], []),
}


def runtime_dir():
    out = subprocess.run(['dotnet', '--list-runtimes'], capture_output=True, text=True).stdout
    rts = [(tuple(int(x) for x in v.split('.')), os.path.join(d, v))
           for v, d in re.findall(r'^Microsoft\.NETCore\.App (\d+\.\d+\.\d+) \[(.+)\]$', out, re.M)]
    if not rts:
        raise SystemExit('no Microsoft.NETCore.App runtime found (dotnet --list-runtimes)')
    tens = [r for r in rts if r[0][0] == 10]
    return max(tens or rts)[1]


def text(rt, out, refs, srcs):
    rt = rt.replace(os.sep, '/')
    lines = [f'-nologo -nostdlib+ -out:{out}'] + [f'-r:"{rt}/{r}"' for r in REFS] + [f'-r:"{r}"' for r in refs] + srcs
    return '\n'.join(lines) + '\n'


def main():
    rt = sys.argv[sys.argv.index('--runtime') + 1] if '--runtime' in sys.argv else runtime_dir()
    base = os.path.abspath(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else ROOT
    bad = 0
    for rel, (out, refs, srcs) in RSP.items():
        new = text(rt, out, refs, srcs)
        p = os.path.join(ROOT, *rel.split('/'))
        if '--check' in sys.argv:
            old = open(p, encoding='utf-8').read() if os.path.exists(p) else ''
            same = re.sub(r'App/[0-9.]+/', 'App/X/', old) == re.sub(r'App/[0-9.]+/', 'App/X/', new)
            bad += not same
            print(('same  ' if same else 'DIFF  ') + rel)
            continue
        q = os.path.join(base, *rel.split('/'))
        os.makedirs(os.path.dirname(q), exist_ok=True)
        with open(q, 'w', encoding='utf-8', newline='\n') as f:
            f.write(new)
        print('wrote', os.path.relpath(q, base))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
