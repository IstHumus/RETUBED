"""RETUBED start for RecompLauncher: start the game built by rl_build.py, without a console window.

RecompLauncher runs this as recomplauncher.json's `start` (through RETUBED.exe, which starts the release's own
pythonw.exe with it):

  <install>\\app\\python\\pythonw.exe -E -s <install>\\app\\converter\\recomp\\release\\rl_play.py --game <data>\\game
        [--desktop] [--hub | --range] [--no-sound] [--check] [-- <player flags>]
  ... rl_play.py --game <data>\\game --key-check     (rl_build.py: can the FMOD key be read? prints yes/no only)

What it does before handing over to the game folder's own launcher (launch.py, written by recomp/player/assemble.py):
  * the game is built: <game>\\rl_build_stamp.json and the player program exist, else exit 20;
  * an OpenXR runtime is registered (Quest Link / Air Link, Virtual Desktop, SteamVR), else exit 21; --desktop skips
    this and starts the game as on a PC without a headset (looking around only);
  * recomp_player.json points at this folder's own files (the launcher moves game folders): the APK copy in
    <game>\\source, the converted content's footlong.base.1.hdog, the kit tools of this release;
  * recomp/player/hdog.py is installed as the `hdog` module the FMOD key reader imports.
Then launch.py runs in this process: it derives the FMOD bank key in memory and passes it to the player in the
player's environment only (never on a command line, never printed or written), and returns the game's exit code.
Under RecompLauncher (RECOMPLAUNCHER=1) nothing is ever downloaded or updated; there is no self-update at all.
A newer RETUBED is the window's business (RETUBED.exe, gui.py): nothing here looks for one.
Exit codes: the game's own (0 = quit normally), 1 the game folder is incomplete, 2 unknown option, 20 not built yet,
21 no OpenXR runtime. A log of this wrapper: <data>\\logs\\play_<time>.log (the game's own: <game>\\logs).
"""
import json
import os
import runpy
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONVERTER = os.path.normpath(os.path.join(HERE, '..', '..'))
STAMP = 'rl_build_stamp.json'
APK_COPY = os.path.join('source', 'com.rustltd.h3vr2.apk')
CONTAINER = os.path.join('Content', 'footlong.base.1.hdog')   # the usual part with the FMOD banks; see bank_container()
EXIT_NOT_BUILT, EXIT_NO_RUNTIME = 20, 21

_log = None


def log(msg, also_stderr=True):
    line = time.strftime('%H:%M:%S ') + msg
    if _log:
        _log.write(line + '\n')
        _log.flush()
    if also_stderr and sys.stderr is not None:
        try:
            sys.stderr.write(msg + '\n')
        except (OSError, ValueError):
            pass


def top_folder(converter=CONVERTER):
    """the release folder with RETUBED.exe in it: <top>\\app\\converter -> <top>; the earlier layout (everything at the
    top, <top>\\converter) -> <top>"""
    app = os.path.dirname(os.path.abspath(converter))
    up = os.path.dirname(app)
    if os.path.basename(app).lower() == 'app' and os.path.isfile(os.path.join(up, 'RETUBED.exe')):
        return up
    return app


def bank_container(game):
    """The converted content part that holds the FMOD banks unchanged (the key reader needs four bytes of one). Which
    of the parts that is depends on where the converter's 4 GiB split falls: it was footlong.base.1.hdog for v200584
    and footlong.base.2.hdog for v200596, so it is looked up, not named."""
    folder = os.path.join(os.path.abspath(game), 'Content')
    sys.path.insert(0, os.path.join(CONVERTER, 'recomp', 'player'))
    try:
        import hdog
        for fn in sorted(os.listdir(folder)):
            if not fn.endswith('.hdog'):
                continue
            path = os.path.join(folder, fn)
            try:
                if any(e['fourcc'] == 'FMBK' and e['size'] >= 4096 for e in hdog.manifest(path)):
                    return path
            except Exception:  # noqa: BLE001  (not a container this reader knows: try the next)
                continue
    except OSError:
        pass
    return os.path.join(os.path.abspath(game), CONTAINER)

def fix_player_json(game, converter=CONVERTER):
    """recomp_player.json with this game folder's and this release's paths (absolute, as launch.py expects them).
    Returns True when the file changed."""
    path = os.path.join(game, 'recomp_player.json')
    with open(path, encoding='utf-8') as f:
        cfg = json.load(f)
    want = dict(cfg)
    want['apk'] = os.path.join(os.path.abspath(game), APK_COPY)
    want['container'] = bank_container(game)
    want['kit_tools'] = os.path.join(os.path.abspath(converter), 'port', 'unity_test_kit', 'tools')
    if want == cfg:
        return False
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(want, f, indent=1)
    os.replace(tmp, path)
    return True


def install_hdog(container):
    """the FMOD key reader (port/unity_test_kit/tools/fmod_key.py) imports `hdog`; give it recomp/player/hdog.py"""
    sys.path.insert(0, os.path.join(CONVERTER, 'recomp', 'player'))
    import hdog
    hdog.install(container)


def openxr_runtime():
    """the active OpenXR runtime's manifest path, or None (XR_RUNTIME_JSON wins, as in the OpenXR loader)"""
    env = os.environ.get('XR_RUNTIME_JSON')
    if env:
        return env if os.path.isfile(env) else None
    if sys.platform != 'win32':
        return None
    import winreg
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, r'SOFTWARE\Khronos\OpenXR\1') as k:
                v = winreg.QueryValueEx(k, 'ActiveRuntime')[0]
                if v and os.path.isfile(os.path.expandvars(v)):
                    return v
        except OSError:
            continue
    return None


def key_check(game):
    """rl_build.py's check: prints only whether the key can be derived"""
    cfg = json.load(open(os.path.join(game, 'recomp_player.json'), encoding='utf-8'))
    install_hdog(cfg['container'])
    sys.path.insert(0, cfg['kit_tools'])
    try:
        import fmod_key
        ok = bool(fmod_key.read_key(cfg['apk'], cfg['container']))
    except Exception as e:  # noqa: BLE001
        print('FMOD bank key: NOT derivable (' + e.__class__.__name__ + ')')
        return 1
    print('FMOD bank key: derivable (not shown)' if ok else 'FMOD bank key: NOT derivable')
    return 0 if ok else 1


def main(argv=None):
    global _log
    argv = list(sys.argv[1:] if argv is None else argv)
    game = None
    if '--game' in argv:
        i = argv.index('--game')
        if i + 1 >= len(argv):
            log('--game needs the game folder')
            return 2
        game = argv[i + 1]
        del argv[i:i + 2]
    data = os.environ.get('RECOMPLAUNCHER_DATA')
    if not game:
        game = os.path.join(data, 'game') if data else os.path.join(top_folder(), 'recompdata', 'game')
    game = os.path.abspath(game)
    data = os.path.dirname(game)
    if '--key-check' in argv:
        return key_check(game)
    try:
        os.makedirs(os.path.join(data, 'logs'), exist_ok=True)
        _log = open(os.path.join(data, 'logs', 'play_' + time.strftime('%Y%m%d_%H%M%S') + '.log'), 'w', encoding='utf-8')
    except OSError:
        _log = None
    log(f'RETUBED start; RECOMPLAUNCHER={os.environ.get("RECOMPLAUNCHER", "")} '
        f'mode={os.environ.get("RECOMPLAUNCHER_MODE", "")}; game folder {game}', also_stderr=False)
    if not (os.path.isfile(os.path.join(game, STAMP)) and os.path.isfile(os.path.join(game, 'recomp_player.json'))):
        log('RETUBED is not built yet: press Set Up in RecompLauncher (it builds the game from your APK and '
            'content file, about half an hour).')
        return EXIT_NOT_BUILT
    flags = [x for x in argv if x != '--']
    if '--desktop' not in flags and '--check' not in flags and '--help' not in flags:
        rt = openxr_runtime()
        if not rt:
            log('No OpenXR runtime is set up on this PC. Start Quest Link / Air Link, Virtual Desktop, or SteamVR '
                '(and make it the active OpenXR runtime), put the headset on, then press Play again. To look around '
                'without a headset, choose "Without a headset" in the game\'s settings.')
            return EXIT_NO_RUNTIME
        log(f'OpenXR runtime: {rt}', also_stderr=False)
    if fix_player_json(game):
        log('recomp_player.json updated with this folder\'s paths', also_stderr=False)
    cfg = json.load(open(os.path.join(game, 'recomp_player.json'), encoding='utf-8'))
    install_hdog(cfg['container'])
    launch = os.path.join(game, 'launch.py')
    sys.argv = [launch] + argv
    log('handing over to ' + launch + ' ' + ' '.join(argv), also_stderr=False)
    try:
        os.environ.setdefault('RETUBED_LOGS', os.path.join(data, 'logs', 'game'))
        runpy.run_path(launch, run_name='__main__')
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        log(f'game finished with exit code {code}', also_stderr=False)
        return code
    return 0


if __name__ == '__main__':
    sys.exit(main())
