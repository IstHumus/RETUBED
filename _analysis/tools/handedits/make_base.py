"""Build the capture base for a hand-edit patch: the tree every OTHER patch leaves, from the current game build.

usage: python make_base.py <out dir> [--except 099_Footlong_hand_edits.py]
Seeds <out dir> from _analysis/compile_gate/src_fixed (run sanitize.py first, or `apply_all.py --fresh` once, so it is
the selected game build's) and runs every port/patches/NNN_*.py except the hand-edit patch, in order, with
PORT_SRC=<out dir>. Then record hand edits made in port/src with:
    python _analysis/tools/handedits/capture.py <out dir> port/src port/patches/069_hand_edits.<build>.txt
(The hand-edit patch, 099, runs last, so "every other patch" is exactly the tree it is replayed on.)
"""
import os, sys, glob, shutil, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
out = os.path.abspath(sys.argv[1])
skip = sys.argv[sys.argv.index('--except') + 1] if '--except' in sys.argv else '099_Footlong_hand_edits.py'
if os.path.exists(out): shutil.rmtree(out)
shutil.copytree(os.path.join(ROOT, '_analysis', 'compile_gate', 'src_fixed'), out)
env = dict(os.environ, PORT_SRC=out)
for p in sorted(glob.glob(os.path.join(ROOT, 'port', 'patches', '[0-9][0-9][0-9]_*.py'))):
    if os.path.basename(p) == skip: continue
    # patches numbered 100+ run AFTER the hand edits (convention, REPAIRS.md): the capture base is the tree the
    # hand-edit patch is replayed on, so it must not include them (else captured blocks quote their rewritten text)
    if int(os.path.basename(p)[:3]) >= 100: continue
    r = subprocess.run([sys.executable, p], env=env, capture_output=True, text=True)
    print(f'{os.path.basename(p)}: {(r.stdout.strip().splitlines() or ["(no output)"])[-1][:110]}' + (f'  EXIT {r.returncode}' if r.returncode else ''), flush=True)
    if r.returncode: raise SystemExit(r.stderr[-2000:])
print('base ready:', out)
