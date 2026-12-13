"""RETUBED self-test: the desktop probes against an assembled game folder, one command, one summary.

    python selftest.py <assembled folder> [--only boot,bootflow,fade,strings,withdraw,lodrender,comparers] [--report <dir>]
                       [--list] [--launcher-data <dir>]

Runs the player (no headset: the OpenXR runtime is hidden from it, as the kit's run_boot.py does) once per probe, with
the game's own boot and the kit's probes (port/unity_test_kit/Assets/PortTest/Game):
  boot       60 s from the game's opening: a scene becomes active, no crash
  bootflow   the opening as a player goes through it (save slot, Continue, Hub)       "bootflow: N passed, 0 failed"
  fade       Hub: ViewFade / scene-transition fades on the rendered picture          "fade: 9 passed, 0 failed" (today)
  strings    Hub, indoor range, StartScreen: localized texts                          "strings: N passed, 0 failed"
  withdraw   a Facility run's Vendo resource withdraw buttons                          "withdraw: N passed, 0 failed"
  lodrender  a Facility run: LOD / mip rendering of props at distances                "lodrender: RESULT p/t PASS"
  comparers  the projectile hit comparer agrees with itself, sorts without throwing    "comparers: 3 passed, 0 failed"
Each probe passes when its summary line says 0 failed (lodrender: p == t), the player exits without "Crash!!!", and
(boot) a scene became active. Exceptions in the log are counted and shown.

Saves: the player writes its saves under %USERPROFILE%/AppData/LocalLow/<company>/<product>. So that a self-test never
touches the player's own saves, it runs a test copy of the folder (<folder>_selftest, hard links; only
globalgamemanagers is a real copy) whose product name is changed to one of the same length (e.g. RETZTST): its
saves go to their own folder, which is left in place (this tool never deletes anything under AppData).
RECOMPLAUNCHER_DATA is removed from the player's environment; --launcher-data <dir> sets it to <dir> instead, as
RecompLauncher does: the saves then go to <dir>/userdata (port/REPAIRS.md #550), and an extra "userdata" row checks
that the game wrote SaveData there and nothing under the test product's LocalLow folder.
Logs and probe images: <report> (default <folder>_selftest/report). The FMOD bank key is derived as the launcher does
and passed in the player's environment only.
"""
import os, re, sys, json, time, shutil, struct, argparse, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))

HUB = 'extref://footlong.base/SceneDef_Hub'
PROBES = {   # name: (scene ref or None, extra flags, seconds, timeout, summary regex)
    'boot': (None, [], 60, 300, None),
    'bootflow': (None, ['-porttest-bootflow'], 150, 330, r'\[PortTest\] bootflow: (\d+) passed, (\d+) failed'),
    'fade': (HUB, ['-porttest-fade'], 60, 300, r'\[PortTest\] fade: (\d+) passed, (\d+) failed'),
    'strings': (HUB, ['-porttest-strings'], 600, 900, r'\[PortTest\] strings: (\d+) passed, (\d+) failed'),
    'withdraw': (HUB, ['-porttest-facility', '-porttest-withdraw'], 300, 480, r'\[PortTest\] withdraw: (\d+) passed, (\d+) failed'),
    'lodrender': (HUB, ['-porttest-facility', '-porttest-lodrender'], 300, 480, r'\[PortTest\] lodrender: RESULT (\d+)/(\d+)'),
    'comparers': (None, ['-porttest-comparers'], 40, 240, r'\[PortTest\] comparers: (\d+) passed, (\d+) failed'),
}
EXC = re.compile(r'^[A-Za-z.]+Exception\b|^[A-Za-z.]+Exception:')


def test_copy(folder, cfg):
    """<folder>_selftest: hard links of the player files (copies if the volume refuses), a real copy of
    globalgamemanagers with the product name changed (same length) so saves go to a folder of their own"""
    dst = os.path.normpath(folder) + '_selftest'
    exe = cfg['exe']; product = exe[:-4]; data = product + '_Data'
    for dp, dns, fns in os.walk(folder):
        rel = os.path.relpath(dp, folder)
        if rel.split(os.sep)[0] in ('Content', 'logs'): continue
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in fns:
            s, d = os.path.join(dp, f), os.path.join(dst, rel, f)
            if os.path.exists(d): os.remove(d)
            if f == 'globalgamemanagers' and os.path.basename(dp) == data:
                shutil.copy2(s, d); continue
            try: os.link(s, d)
            except OSError: shutil.copy2(s, d)
    ggm = os.path.join(dst, data, 'globalgamemanagers')
    raw = bytearray(open(ggm, 'rb').read())
    old = product.encode('utf-8')
    new = (product[:max(1, len(product) - 4)] + 'ZTST')[:len(product)].encode('utf-8')
    pat = struct.pack('<I', len(old)) + old
    hits = [m.start() for m in re.finditer(re.escape(pat), bytes(raw))]
    if not hits: sys.exit(f'{ggm}: product name {product!r} not found')
    # PlayerSettings stores companyName before productName: with company == product the second hit is the product
    i = hits[1] if len(hits) >= 2 else hits[0]
    raw[i + 4:i + 4 + len(new)] = new
    open(ggm, 'wb').write(bytes(raw))
    return dst, new.decode()


def fmod_key(cfg):
    try:
        sys.path.insert(0, cfg['kit_tools'])
        import fmod_key as fk
        return fk.read_key(cfg['apk'], cfg['container']).encode('latin1').decode('utf-8')
    except Exception as e:
        print('FMOD key not available (silent run):', e.__class__.__name__)
        return None


def run_probe(name, exe, content, report, env):
    scene, extra, seconds, timeout, rx = PROBES[name]
    log = os.path.join(report, f'boot_selftest_{name}.log')
    cmd = [exe, '-force-vulkan', '-porttest-boot', '-footlong-content', content, '-porttest-content', report,
           '-porttest-auto', str(seconds), '-logFile', log, '-screen-fullscreen', '0', '-screen-width', '960',
           '-screen-height', '540', '-porttest-gap-continue'] + (['-porttest-scene-ref', scene] if scene else []) + extra
    # add-on modules in the content folder (the pre-order pack), as launcher.py names them to the game
    addons = sorted(m.group(1) for m in (re.match(r'^(footlong\.[a-z_]+)\.hdog$', f.lower()) for f in os.listdir(content))
                    if m and m.group(1) != 'footlong.base')
    if addons and '-footlong-modules' not in cmd: cmd += ['-footlong-modules', ','.join(addons)]
    t0 = time.time()
    try:
        rc = subprocess.run(cmd, env=env, timeout=timeout).returncode
    except subprocess.TimeoutExpired:
        rc = 'TIMEOUT'
    txt = open(log, encoding='utf-8', errors='replace').read() if os.path.exists(log) else ''
    crash = 'Crash!!!' in txt
    exc = sum(1 for l in txt.splitlines() if EXC.match(l.strip()))
    scene_ok = bool(re.search(r"\[PortTest\] boot: scene '.*' active", txt))
    m = re.findall(rx, txt) if rx else []
    if rx:
        a_, b_ = (int(x) for x in m[-1]) if m else (0, -1)
        ok = bool(m) and (a_ == b_ if name == 'lodrender' else b_ == 0)
        result = (f'{a_}/{b_} PASS' if name == 'lodrender' else f'{a_} passed, {b_} failed') if m else 'no summary line'
    else:
        ok, result = scene_ok, 'scene active' if scene_ok else 'no scene became active'
    ok = ok and not crash and rc != 'TIMEOUT'
    return dict(probe=name, ok=ok, result=result, rc=rc, crash=crash, exceptions=exc, seconds=round(time.time() - t0),
                log=log)


def userdata_check(data, product, since):
    """--launcher-data: the game wrote into <data>/userdata, and nothing under LocalLow/<company>/<product> (the test
    product's own folder) was made or changed during the run"""
    userdata = os.path.join(data, 'userdata')
    wrote = sorted(n for n in os.listdir(userdata)) if os.path.isdir(userdata) else []
    locallow = os.path.join(os.environ.get('USERPROFILE', os.path.expanduser('~')), 'AppData', 'LocalLow')
    touched = []
    for d in (os.path.join(locallow, c, product) for c in (os.listdir(locallow) if os.path.isdir(locallow) else [])):
        if not os.path.isdir(d):
            continue
        for dp, dns, fns in os.walk(d):
            for x in [dp] + [os.path.join(dp, f) for f in fns]:
                try:
                    if os.path.getmtime(x) >= since - 1:
                        touched.append(x)
                except OSError:
                    pass
    ok = 'SaveData' in wrote and not touched
    result = (f'userdata has {", ".join(wrote) or "nothing"}; LocalLow/*/{product}: '
              + (f'{len(touched)} path(s) written, e.g. {touched[0]}' if touched else 'untouched'))
    return dict(probe='userdata', ok=ok, result=result, rc=0, crash=False, exceptions=0, seconds=0, log='')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folder'); ap.add_argument('--only', default=''); ap.add_argument('--report')
    ap.add_argument('--list', action='store_true', help='print the probes and exit (starts nothing)')
    ap.add_argument('--launcher-data', metavar='DIR',
                    help='run as RecompLauncher does (RECOMPLAUNCHER_DATA=DIR): the saves go to DIR/userdata, and the '
                         'test product\'s LocalLow folder must stay untouched (port/REPAIRS.md #550)')
    a = ap.parse_args()
    if a.list:
        for k, v in PROBES.items(): print(f'{k:10s} scene={v[0] or "(opening)"} flags={" ".join(v[1]) or "-"} {v[2]} s')
        return
    folder = os.path.abspath(a.folder)
    cfg_path = os.path.join(folder, 'recomp_player.json')
    if not os.path.exists(cfg_path): sys.exit(f'{folder}: no recomp_player.json (not an assemble.py output)')
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    names = [n for n in a.only.split(',') if n] or list(PROBES)
    bad = [n for n in names if n not in PROBES]
    if bad: sys.exit(f'unknown probe(s) {bad}; known: {", ".join(PROBES)}')
    content = os.path.normpath(os.path.join(folder, cfg['content']))
    test_dir, test_product = test_copy(folder, cfg)
    report = os.path.abspath(a.report or os.path.join(test_dir, 'report')); os.makedirs(report, exist_ok=True)
    env = dict(os.environ); env.update(cfg.get('env', {}))
    # a self-test never writes into a RecompLauncher folder by accident (#550: the game follows RECOMPLAUNCHER_DATA)
    env.pop('RECOMPLAUNCHER_DATA', None)
    if a.launcher_data:
        env['RECOMPLAUNCHER_DATA'] = os.path.abspath(a.launcher_data)
        os.makedirs(env['RECOMPLAUNCHER_DATA'], exist_ok=True)
    env['XR_RUNTIME_JSON'] = os.path.join(report, 'no_openxr_runtime_for_automated_runs.json')   # missing file: no headset
    k = fmod_key(cfg)
    if k: env['PORTTEST_FMOD_KEY'] = k
    exe = os.path.join(test_dir, cfg['exe'])
    print(f'self-test of {folder}\n  test copy {test_dir} (product {test_product}: saves in LocalLow/<company>/{test_product})\n'
          f'  content {content}\n  report {report}')
    results = []
    t_start = time.time()
    for n in names:
        print(f'[{n}] running ...', flush=True)
        r = run_probe(n, exe, content, report, env); results.append(r)
        print(f'[{n}] {"PASS" if r["ok"] else "FAIL"}: {r["result"]}; rc={r["rc"]} crash={r["crash"]} '
              f'exceptions={r["exceptions"]} {r["seconds"]} s')
    if a.launcher_data:
        r = userdata_check(env['RECOMPLAUNCHER_DATA'], test_product, t_start); results.append(r)
        print(f'[userdata] {"PASS" if r["ok"] else "FAIL"}: {r["result"]}')
    json.dump(results, open(os.path.join(report, 'selftest_summary.json'), 'w'), indent=1)
    print('\nRETUBED self-test summary')
    for r in results:
        print(f'  {r["probe"]:10s} {"PASS" if r["ok"] else "FAIL"}  {r["result"]:28s} exceptions {r["exceptions"]:3d}  {r["seconds"]:4d} s')
    failed = [r['probe'] for r in results if not r['ok']]
    print('ALL PASS' if not failed else f'FAILED: {", ".join(failed)}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
