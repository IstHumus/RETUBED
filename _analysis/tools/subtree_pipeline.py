"""Replay apply_all --fresh into a scratch tree (never touches port/src or compile_gate/src_fixed).

usage: python _analysis/tools/subtree_pipeline.py OUT [--src DIR]... [--only-src] [--upto NNN] [--skip NNN]... [--keep-going]
  OUT          the tree to build (deleted first); OUT.log gets every patch's output
  --src DIR    extra Rewind src roots to sanitize in (e.g. _analysis/v200584/rewind_sirenix/src)
  --only-src   sanitize only the --src roots (a third-party-only tree, like the DOTween / Sirenix scratch work)
  --upto NNN   stop after patch NNN; --skip NNN leaves a patch out
  --keep-going run every patch even if one fails (a third-party-only tree lacks the files studio patches edit)
Sanitize uses _analysis/compile_gate/sanitize.py's own functions; patches run with PORT_SRC=OUT, cwd = repo root.
Patches 007/024/027/042 write their report files to OUT.reports (PORT_REPORTS), not into port/patches.
"""
import os, sys, glob, subprocess, time, shutil
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))
sys.path.insert(0, os.path.join(ROOT, 'port'))
import gamever
import sanitize


def main():
    a = sys.argv[1:]
    out = os.path.abspath(a[0])
    srcs = [os.path.abspath(a[i + 1]) for i, x in enumerate(a) if x == '--src']
    if '--only-src' not in a:
        srcs.insert(0, os.path.join(gamever.REWIND_OUT, 'src'))
    upto = int(a[a.index('--upto') + 1]) if '--upto' in a else 999
    skip = {int(a[i + 1]) for i, x in enumerate(a) if x == '--skip'}
    if os.path.exists(out): shutil.rmtree(out)
    n = 0
    for src in srcs:
        for dp, _, fns in os.walk(src):
            for fn in fns:
                if not fn.endswith('.cs'): continue
                p = os.path.join(dp, fn)
                text = open(p, encoding='utf-8', errors='surrogateescape').read()
                res = ''.join(sanitize.fix_code(ch) if code else ch for code, ch in sanitize.split_code(text))
                q = os.path.join(out, os.path.relpath(p, src))
                os.makedirs(os.path.dirname(q), exist_ok=True)
                open(q, 'w', encoding='utf-8', errors='surrogateescape', newline='').write(res)
                n += 1
    log = open(out + '.log', 'w', encoding='utf-8')
    log.write(f'sanitized {n} files from {srcs}\n'); log.flush()
    env = dict(os.environ, PORT_SRC=out, PORT_REPORTS=out + '.reports')   # reports of a scratch replay stay with it
    tmp = out + '.tmp'; os.makedirs(tmp, exist_ok=True)
    env.update(TMPDIR=tmp, TEMP=tmp, TMP=tmp)   # the compiler-guided patches' gate folders: one set per replay (parallel replays)
    keep = '--keep-going' in a
    if keep: env['PORT_KEEP_GOING'] = '1'
    failed = []
    t0 = time.time()
    for p in sorted(glob.glob(os.path.join(ROOT, 'port', 'patches', '[0-9][0-9][0-9]_*.py'))):
        num = int(os.path.basename(p)[:3])
        if num > upto: break
        if num in skip: continue
        log.write(f'== {os.path.basename(p)}\n'); log.flush()
        rc = subprocess.call([sys.executable, p], env=env, stdout=log, stderr=subprocess.STDOUT, cwd=ROOT)
        if rc:
            log.write(f'!! {os.path.basename(p)} exit {rc}\n'); log.flush()
            if not keep:
                print('FAILED at', os.path.basename(p)); sys.exit(1)
            failed.append(os.path.basename(p)[:3])
    log.write(f'done in {time.time() - t0:.0f}s\n')
    print('done', out, f'{time.time() - t0:.0f}s' + (f'; patches that did not apply: {" ".join(failed)}' if failed else ''))


if __name__ == '__main__':
    main()
