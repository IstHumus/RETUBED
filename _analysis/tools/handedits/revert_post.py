"""The capture target: port/src WITHOUT the post-hand-edit patches' (100+) effects, for capture.py.

The capture base (make_base.py) stops before patch 100; port/src has 100+ applied after the hand edits (099). 100+
patches rewrite single lines, whole methods (relifts) and add files, sometimes next to hand-edited code, so they are
not undone by text matching. Instead a three-way merge per file:
    ours   = R   = base + 099 (the committed hand edits)             - port/src as it was, without 100+
    base   = R1  = R + every 1xx patch                                - port/src as it was
    theirs = port/src                                                  - with any NEW hand edits
  -> R + the new hand edits (git merge-file). Files only in port/src that R1 has too (created by 1xx) are dropped;
  new files only in port/src are kept. Conflicts are reported (resolve by hand).
usage:  python revert_post.py <dir>     <dir>/base_v200584 = make_base output; writes <dir>/R, <dir>/R1, <dir>/target
then:   python capture.py <dir>/base_v200584 <dir>/target port/patches/069_hand_edits.<build>.txt
"""
import os, sys, glob, shutil, subprocess, filecmp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
S = sys.argv[1]
base = os.path.join(S, 'base_v200584')
R, R1, tgt = (os.path.join(S, x) for x in ('R', 'R1', 'target'))
src = os.path.join(ROOT, 'port', 'src')
patches = os.path.join(ROOT, 'port', 'patches')

for d in (R, R1, tgt):
    if os.path.exists(d): shutil.rmtree(d)
shutil.copytree(base, R)
env = dict(os.environ, PORT_SRC=R)
subprocess.run([sys.executable, os.path.join(patches, '099_Footlong_hand_edits.py')], env=env, check=True, capture_output=True)
shutil.copytree(R, R1)
env = dict(os.environ, PORT_SRC=R1)
for p in sorted(glob.glob(os.path.join(patches, '1[0-9][0-9]_*.py'))):
    subprocess.run([sys.executable, p], env=env, check=True, capture_output=True)
shutil.copytree(src, tgt)

merged = kept = dropped = 0
conflicts = []
for root, _, files in os.walk(tgt):
    for fn in files:
        pt = os.path.join(root, fn); rel = os.path.relpath(pt, tgt)
        pr, pr1 = os.path.join(R, rel), os.path.join(R1, rel)
        if not os.path.exists(pr):
            if os.path.exists(pr1): os.remove(pt); dropped += 1     # created by a 1xx patch
            else: kept += 1                                        # a genuinely new file
            continue
        if not os.path.exists(pr1) or filecmp.cmp(pt, pr1, shallow=False):
            shutil.copyfile(pr, pt); continue                      # no new hand edits in this file: R's text
        r = subprocess.run(['git', 'merge-file', '-p', pr, pr1, pt], capture_output=True)
        if r.returncode != 0:
            conflicts.append(rel)
        open(pt, 'wb').write(r.stdout); merged += 1
print(f'target: {merged} files merged (new hand edits), {dropped} 1xx-created files dropped, {kept} new files kept'
      + (f'; CONFLICTS ({len(conflicts)}): ' + ', '.join(conflicts) if conflicts else ''))
