"""Developer spike: run Unity's IL post-processors over DLLs compiled by convert.py, with recomp/tools/ilpp/IlppHost.

usage: python recomp/dev/run_ilpp.py <compile dir> <out dir> --host <IlppHost.dll> --ilpp <CodeGen.dll>... --probe <dir>...
                                     [--only Asm1,Asm2]
The compile dir holds <Asm>.dll, <Asm>.pdb and the <Asm>.rsp convert.py wrote (its -r: lines are the references).
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
from recomplib import compile as C  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('compiled'); ap.add_argument('out')
    ap.add_argument('--host', required=True)
    ap.add_argument('--ilpp', action='append', default=[])
    ap.add_argument('--probe', action='append', default=[])
    ap.add_argument('--only')
    a = ap.parse_args()
    desc = C.load_description()
    os.makedirs(a.out, exist_ok=True)
    rc_all = 0
    for entry in desc['assemblies']:
        asm = entry['name']
        if a.only and asm not in a.only.split(','):
            continue
        dll = os.path.join(a.compiled, asm + '.dll')
        rsp = os.path.join(a.compiled, asm + '.rsp')
        if not os.path.exists(dll):
            continue
        refs = [m.group(1) for m in re.finditer(r'^-r:"(.+)"$', open(rsp, encoding='utf-8').read(), re.M)]
        defines = [d for d in desc['defines'] if d not in entry.get('defines_remove', [])] + entry.get('defines_add', [])
        rf = os.path.join(a.out, asm + '.refs'); open(rf, 'w', encoding='utf-8').write('\n'.join(refs) + '\n')
        df = os.path.join(a.out, asm + '.defines'); open(df, 'w', encoding='utf-8').write('\n'.join(defines) + '\n')
        cmd = ['dotnet', a.host, '--in', dll, '--pdb', os.path.join(a.compiled, asm + '.pdb'), '--out', a.out,
               '--refs-file', rf, '--defines-file', df]
        for x in a.ilpp: cmd += ['--ilpp', x]
        for x in a.probe: cmd += ['--probe', x]
        r = subprocess.run(cmd, capture_output=True, text=True)
        print(f'== {asm} exit {r.returncode}')
        print((r.stdout + r.stderr).strip())
        rc_all |= r.returncode
    sys.exit(rc_all)


if __name__ == '__main__':
    main()
