"""Run every desktop probe against the current build and print one line per probe (the lead's regression suite).

    python port/unity_test_kit/tools/run_regression.py [--only name,name] [--exe <PortTest.exe>]

Desktop only (run_boot.py hides the XR runtime). Refuses to start while the game is running. Results are appended to
port/unity_test_kit_out_full/regression_<time>.txt. A probe's line shows its own "N passed, M failed" summary (or the
line matching its pattern) and the player log's exception count.
"""
import os, re, subprocess, sys, time, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(ROOT, 'port', 'unity_test_kit_out_full')
HUB = 'extref://footlong.base/SceneDef_Hub'
RANGE = 'extref://footlong.base/Scene/Sandbox_IndoorRange'
# name, scene, seconds, extra flags, regex of the result line(s)
PROBES = [
    ('boot_hub',     HUB,   60,  '', r'\[PortTest\] boot: scene .* active'),
    ('odin',         HUB,   90,  '-porttest-odin', r'odin.*passed|Odin.*passed|odin: \d+'),
    ('save',         HUB,   120, '-porttest-save', r'save.*passed'),
    ('offline',      HUB,   120, '-porttest-offline', r'offline.*passed'),
    ('weapons',      HUB,   200, '-porttest-weapons', r'weapons.*passed'),
    ('lostassign',   HUB,   150, '-porttest-lostassign', r'lostassign.*passed'),
    ('overlay',      HUB,   120, '-porttest-overlay', r'overlay.*passed'),
    ('render',       HUB,   150, '-porttest-render', r'render:.*(passed|checks)'),
    ('fade',         HUB,   70,  '-porttest-fade -porttest-fade-scene ' + RANGE, r'fade: \d+ passed'),
    ('strings',      HUB,   900, '-porttest-strings', r'strings: \d+ passed'),
    ('recomp',       HUB,   500, '-porttest-recomp', r'recomp: \d+ passed'),
    ('controllers',  HUB,   120, '-porttest-controllers', r'controllers: SUMMARY'),
    ('combat',       HUB,   300, '-porttest-facility -porttest-combat', r'combat: \d+ passed'),
    ('logfix',       HUB,   200, '-porttest-facility -porttest-logfix', r'logfix: \d+ passed'),
    ('withdraw',     HUB,   300, '-porttest-facility -porttest-withdraw', r'withdraw: \d+ passed'),
    ('lodrender',    HUB,   200, '-porttest-facility -porttest-lodrender', r'lodrender: RESULT'),
    ('comparers',    HUB,   40,  '-porttest-comparers', r'comparers: \d+ passed'),
    ('mbcost',       HUB,   900, '-porttest-recomp-mbcost -porttest-facility', r'mbcost: (CameraAndObjects|done)'),
    ('facility_gen', HUB,   150, '-porttest-facility -porttest-force-level extref://footlong.base/FLevel_Bunker1_UpperReach 733981073', r'facility: run started'),
]

def running():
    out = subprocess.run('tasklist', capture_output=True, text=True, shell=True).stdout
    return 'PortTest.exe' in out or 'RETUBED.exe' in out

ap = argparse.ArgumentParser()
ap.add_argument('--only', default='')
ap.add_argument('--exe', default=os.path.join(ROOT, 'unity', 'PortRun', 'Builds', 'PortTest', 'PortTest.exe'))
a = ap.parse_args()
only = [x for x in a.only.split(',') if x]
report = os.path.join(OUT, 'regression_' + time.strftime('%m%d_%H%M%S') + '.txt')
lines = []
for name, scene, secs, extra, pat in PROBES:
    if only and name not in only:
        continue
    if running():
        lines.append(f'{name}: SKIPPED (the game is running)'); print(lines[-1]); break
    tag = 'reg_' + name
    cmd = [sys.executable, os.path.join(HERE, 'run_boot.py'), '--exe', a.exe, '--content', OUT, '--scene-ref', scene,
           '--seconds', str(secs), '--timeout', str(secs + 200), '--tag', tag,
           '--extra=' + (extra + ' -porttest-gap-continue').strip()]
    t0 = time.time()
    subprocess.run(cmd, capture_output=True, text=True)
    log = os.path.join(OUT, f'boot_{tag}.log')
    res, fails, exc = [], 0, '?'
    if os.path.exists(log):
        for l in open(log, encoding='utf-8', errors='replace'):
            if re.search(pat, l, re.I): res.append(l.strip()[:200])
            if re.search(r'\[PortTest\] [a-z-]+: FAIL', l): fails += 1
        summ = log + '.summary.txt'
        if os.path.exists(summ):
            m = re.search(r'exceptions: (\d+) \((\d+) distinct\)', open(summ, encoding='utf-8', errors='replace').read())
            if m: exc = f'{m.group(1)} ({m.group(2)} distinct)'
    line = f'{name}: {res[-1] if res else "NO RESULT LINE"} | FAIL lines {fails} | exceptions {exc} | {time.time() - t0:.0f} s'
    lines.append(line); print(line, flush=True)
    open(report, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
print('report:', report)
