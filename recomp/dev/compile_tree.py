"""Developer tool: compile an already repaired source tree (e.g. port/src) the way convert.py's compile stage does.

usage: python recomp/dev/compile_tree.py <tree> <out> --roslyn DIR --player DIR [--extra DIR] [--gen-entities DIR]
                                         [--gen-unity DIR] [--only Asm1,Asm2] [--keep-going]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
from recomplib import compile as C, dotnet  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('tree'); ap.add_argument('out')
    ap.add_argument('--roslyn', required=True); ap.add_argument('--player', required=True)
    ap.add_argument('--extra', action='append', default=[])
    ap.add_argument('--netstandard', action='append', default=[])
    ap.add_argument('--project', help='folder source paths are made relative to (tree = <project>/Assets/Recovered)')
    ap.add_argument('--gen-entities'); ap.add_argument('--gen-unity')
    ap.add_argument('--only'); ap.add_argument('--keep-going', action='store_true')
    a = ap.parse_args()
    csc = dotnet.find_csc(a.roslyn); dotnet.check_csc(csc)
    os.makedirs(a.out, exist_ok=True)
    gens = {'entities': a.gen_entities and os.path.abspath(a.gen_entities), 'unity': a.gen_unity and os.path.abspath(a.gen_unity)}
    compiled, res = C.compile_tree(os.path.abspath(a.tree), os.path.abspath(a.out), csc, os.path.abspath(a.player),
                                   [os.path.abspath(x) for x in a.extra], gens,
                                   only=a.only.split(',') if a.only else None, stop_on_error=not a.keep_going,
                                   core_dirs=[os.path.abspath(x) for x in a.netstandard],
                                   project=os.path.abspath(a.project) if a.project else None)
    bad = [k for k, v in res.items() if v['rc'] or v['errors']]
    print(f'{len(compiled)} compiled, {len(bad)} failed: {", ".join(bad) or "-"}')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
