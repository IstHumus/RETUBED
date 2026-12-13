"""RETUBED mods: optional BepInEx 5 support, off by default.

The window's Options has the switch ("Mods (BepInEx)"); gui.py `mods on|off` does the work, and rl_play.py asks
start() what the game start needs. With mods off (the default, and whenever this folder has no mods state) nothing
changes anywhere: no file beside the game program, the same command line as without this module.

Turning mods on the first time downloads the official BepInEx release named in PIN from its own release page on
github.com (nothing of BepInEx is in a RETUBED release), checks its size and SHA-256, and unpacks it into the data
folder, outside the game folder (a rebuild deletes and makes <data>\\game again; this folder stays):

  <data>\\mods\\mods.json                    the state: {"on": true|false, "bepinex": "<version unpacked>"}
  <data>\\mods\\BepInEx\\core\\...            BepInEx, HarmonyX, MonoMod, Mono.Cecil (from the zip)
  <data>\\mods\\BepInEx\\plugins\\            the player's plugins (.dll files)
  <data>\\mods\\BepInEx\\patchers\\           preloader patchers
  <data>\\mods\\BepInEx\\config\\BepInEx.cfg  written once, when it is not there (console off, log file on); the
                                          player's own is never written over
  <data>\\mods\\BepInEx\\LogOutput.log       BepInEx's log of the last start (BepInEx writes it)
  <data>\\mods\\doorstop\\winhttp.dll        UnityDoorstop from the zip, kept here
The download itself waits in <data>\\cache\\downloads (a part continues where it stopped; a whole one that is already
there is not downloaded again; once unpacked, turning mods off and on again downloads nothing).

At the start of the game (rl_play.py, start()): with mods on, winhttp.dll is copied beside the game program when it is
not there or is another file, and the game gets `--doorstop-enabled true --doorstop-target-assembly
<data>\\mods\\BepInEx\\core\\BepInEx.Preloader.dll` (UnityDoorstop reads them from the command line, so no
doorstop_config.ini is needed; BepInEx takes the folder above `core` as its own). With mods off, a winhttp.dll beside
the game program that RETUBED put there (the same bytes as the kept one, or as the pinned one) is removed, and nothing
is added.
For tests: the environment variable RETUBED_MODS_SOURCE (or gui.py mods on --source) is another address or a local
file to take the zip from; it is checked against PIN all the same.
"""
import hashlib
import json
import os
import shutil
import time
import urllib.error
import urllib.request
import zipfile

# the one BepInEx release RETUBED uses: BepInEx 5.4.23.6 for Windows x64 (Unity Mono games), with UnityDoorstop 4.
# winhttp_sha256: the zip's winhttp.dll, so a copy beside the game program is known as RETUBED's even without the kept one
PIN = {
    'version': '5.4.23.6',
    'url': 'https://github.com/BepInEx/BepInEx/releases/download/v5.4.23.6/BepInEx_win_x64_5.4.23.6.zip',
    'zip': 'BepInEx_win_x64_5.4.23.6.zip',
    'size': 642076,
    'sha256': '6c57a714a892efb4e9e1fef63d608a3391f30ec984031c465404e4ee381a0755',
    'winhttp_sha256': '0f39399eba05dea9419781187ae2a6b0555afcdf1859f1319b6213be7729013b',
}
PAGE = 'https://github.com/BepInEx/BepInEx/releases/tag/v5.4.23.6'
AGENT = 'RETUBED-setup'
STATE = 'mods.json'
PROXY = 'winhttp.dll'
SOURCE_ENV = 'RETUBED_MODS_SOURCE'

# BepInEx.cfg as written at the first enable: only what differs from a game started by hand, keys of BepInEx 5's own
# [Logging.Console] Enabled and [Logging.Disk] Enabled. BepInEx adds every other key with its default when it starts.
CONFIG = """## BepInEx settings, written by RETUBED when mods were turned on. RETUBED does not write this file again.
## The game runs in a headset and is started from a window: no console window, and the log goes to LogOutput.log.

[Logging.Console]

## Enables showing a console for log output.
# Setting type: Boolean
# Default value: false
Enabled = false

[Logging.Disk]

## Enables writing log messages to disk.
# Setting type: Boolean
# Default value: true
Enabled = true
"""


class Stop(Exception):
    """mods could not be turned on: the message says why, in a sentence for the window"""


# ------------------------------------------------------------------------------------------------- where things are
def folder(data):
    return os.path.join(data, 'mods')


def bepinex_dir(data):
    return os.path.join(folder(data), 'BepInEx')


def preloader(data):
    return os.path.join(bepinex_dir(data), 'core', 'BepInEx.Preloader.dll')


def kept_proxy(data):
    """RETUBED's own copy of UnityDoorstop's winhttp.dll, outside the game folder"""
    return os.path.join(folder(data), 'doorstop', PROXY)


def download_dir(data):
    return os.path.join(data, 'cache', 'downloads')


def state(data):
    try:
        with open(os.path.join(folder(data), STATE), encoding='utf-8') as f:
            doc = json.load(f)
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(data, **kw):
    doc = dict(state(data), **kw)
    path = os.path.join(folder(data), STATE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=1)
    os.replace(path + '.tmp', path)
    return doc


def installed(data):
    """BepInEx of the pinned version is unpacked here, with the kept winhttp.dll"""
    return (state(data).get('bepinex') == PIN['version'] and os.path.isfile(preloader(data))
            and os.path.isfile(kept_proxy(data)))


def is_on(data):
    """the player turned mods on, and BepInEx is here to start with"""
    return state(data).get('on') is True and installed(data)


def view(data):
    """what the window shows (gui.py status)"""
    return {'on': is_on(data), 'folder': bepinex_dir(data), 'version': PIN['version']}


# ------------------------------------------------------------------------------------------------- turning it on
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def source_of(source=None):
    return source or os.environ.get(SOURCE_ENV) or PIN['url']


def _open(source, offset):
    """(stream, resumed): an http(s) address with a Range request when a part is there, or a local file (tests)"""
    if source.lower().startswith(('http://', 'https://')):
        req = urllib.request.Request(source, headers={'User-Agent': AGENT, **({'Range': f'bytes={offset}-'} if offset else {})})
        r = urllib.request.urlopen(req, timeout=60)
        return r, bool(offset) and r.status == 206
    path = source[len('file:///'):] if source.lower().startswith('file:///') else source
    f = open(path, 'rb')
    f.seek(offset)
    return f, bool(offset)


def fetch(data, source=None, progress=None):
    """the pinned zip in <data>\\cache\\downloads: there already (checked), else downloaded, continuing a part ->
    (path, downloaded)"""
    os.makedirs(download_dir(data), exist_ok=True)
    dst = os.path.join(download_dir(data), PIN['zip'])
    if os.path.isfile(dst):
        if os.path.getsize(dst) == PIN['size'] and sha256_file(dst) == PIN['sha256']:
            return dst, False
        os.remove(dst)
    part = dst + '.part'
    have = os.path.getsize(part) if os.path.isfile(part) else 0
    if have >= PIN['size']:
        os.remove(part)                 # as long as the whole file or longer, and not it: start over
        have = 0
    try:
        stream, resumed = _open(source_of(source), have)
        with stream:
            if not resumed:
                have = 0
            with open(part, 'ab' if have else 'wb') as f:
                done = have
                while True:
                    b = stream.read(1 << 16)
                    if not b:
                        break
                    f.write(b)
                    done += len(b)
                    if progress:
                        progress(done, PIN['size'])
                    if done > PIN['size']:
                        break
    except (OSError, ValueError) as e:
        raise Stop('BepInEx could not be downloaded from its release page. Check the internet connection and try '
                   'again. Mods stay off.') from e
    size = os.path.getsize(part)
    if size < PIN['size']:
        raise Stop('The download of BepInEx is incomplete. Try again: it continues where it stopped. Mods stay off.')
    if size != PIN['size'] or sha256_file(part) != PIN['sha256']:
        os.remove(part)
        raise Stop(f'The downloaded file is not the BepInEx {PIN["version"]} release RETUBED expects (its SHA-256 '
                   'differs). It was deleted. Mods stay off.')
    os.replace(part, dst)
    return dst, True


def unsafe_name(name):
    name = name.replace('\\', '/')
    return name.startswith('/') or '..' in name.split('/') or ':' in name


def unpack(zpath, data):
    """BepInEx\\core and UnityDoorstop's files from the zip into <data>\\mods. Only `core` and `doorstop` are
    replaced: plugins, patchers, config and the log stay as they are. The zip's doorstop_config.ini is left out (the
    game start names everything on the command line)."""
    top = folder(data)
    new = os.path.join(top, '.new')
    shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = info.filename.replace('\\', '/')
            if info.is_dir() or unsafe_name(name):
                continue
            if name.startswith('BepInEx/core/'):
                out = os.path.join(new, 'core', *name[len('BepInEx/core/'):].split('/'))
            elif name in (PROXY, '.doorstop_version', 'changelog.txt'):
                out = os.path.join(new, 'doorstop', name)
            else:
                continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(info) as src, open(out, 'wb') as dst:
                shutil.copyfileobj(src, dst)
    if not os.path.isfile(os.path.join(new, 'core', 'BepInEx.Preloader.dll')) or \
            not os.path.isfile(os.path.join(new, 'doorstop', PROXY)):
        shutil.rmtree(new, ignore_errors=True)
        raise Stop('The BepInEx zip does not hold what RETUBED needs (BepInEx.Preloader.dll, winhttp.dll). Mods stay off.')
    for part, dest in ((os.path.join(new, 'core'), os.path.join(bepinex_dir(data), 'core')),
                       (os.path.join(new, 'doorstop'), os.path.dirname(kept_proxy(data)))):
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        os.replace(part, dest)
    shutil.rmtree(new, ignore_errors=True)


def write_config(data):
    """BepInEx.cfg, only when there is none: True when it was written"""
    path = os.path.join(bepinex_dir(data), 'config', 'BepInEx.cfg')
    if os.path.exists(path):
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write(CONFIG)
    return True


def enable(data, source=None, progress=None):
    """mods on: BepInEx downloaded and unpacked when it is not here yet, its folders made, the state saved last (so a
    stop on the way leaves mods off) -> {'downloaded': bool, 'config': bool}. Raises Stop with the reason."""
    downloaded = False
    if not installed(data):
        zpath, downloaded = fetch(data, source, progress)
        try:
            unpack(zpath, data)
        except (OSError, zipfile.BadZipFile) as e:
            raise Stop(f'BepInEx could not be unpacked into {folder(data)}. Close the game if it is running, '
                       'then try again. Mods stay off.') from e
        save_state(data, bepinex=PIN['version'])
    try:
        for sub in ('plugins', 'patchers', 'config'):
            os.makedirs(os.path.join(bepinex_dir(data), sub), exist_ok=True)
        config = write_config(data)
        save_state(data, on=True, bepinex=PIN['version'], changed=time.time())
    except OSError as e:
        raise Stop(f'The mods folder {folder(data)} could not be written. Mods stay off.') from e
    return {'downloaded': downloaded, 'config': config}


def disable(data, game=None):
    """mods off: the state says so, and RETUBED's winhttp.dll is taken from beside the game program now (it would be
    at the next start otherwise). BepInEx, the plugins and their settings stay in <data>\\mods for later."""
    if os.path.isfile(os.path.join(folder(data), STATE)) or os.path.isdir(folder(data)):
        save_state(data, on=False, changed=time.time())
    where = exe_dir(game or os.path.join(data, 'game'))
    try:
        return remove_proxy(where, kept_proxy(data)) if where else False
    except OSError:
        return False                 # in use (the game runs): the next start removes it


# ------------------------------------------------------------------------------------------------- the game start
def exe_dir(game):
    """the folder of the game program (recomp_player.json's exe), or None when the game folder is not there"""
    try:
        with open(os.path.join(game, 'recomp_player.json'), encoding='utf-8') as f:
            exe = json.load(f).get('exe') or 'RETUBED.exe'
    except (OSError, ValueError, AttributeError):
        return None
    return os.path.dirname(os.path.join(os.path.abspath(game), exe))


def same_file(a, b):
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, 'rb') as fa, open(b, 'rb') as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def ours(path, kept):
    """is the winhttp.dll at path one RETUBED put there: the same bytes as the kept copy, or as the pinned one"""
    if not os.path.isfile(path):
        return False
    if os.path.isfile(kept) and same_file(path, kept):
        return True
    try:
        return sha256_file(path) == PIN['winhttp_sha256']
    except OSError:
        return False


def place_proxy(where, kept):
    """kept winhttp.dll beside the game program, when it is not there or is another file -> 'placed' or 'there'"""
    dst = os.path.join(where, PROXY)
    if os.path.isfile(dst) and same_file(dst, kept):
        return 'there'
    shutil.copyfile(kept, dst + '.tmp')
    os.replace(dst + '.tmp', dst)
    return 'placed'


def remove_proxy(where, kept):
    """a winhttp.dll beside the game program that RETUBED put there is removed (another one is left alone) -> True
    when one was removed"""
    dst = os.path.join(where, PROXY)
    if not ours(dst, kept):
        return False
    os.remove(dst)
    return True


def doorstop_args(target):
    """what UnityDoorstop reads from the game's command line: on, and the assembly it loads (an absolute path)"""
    return ['--doorstop-enabled', 'true', '--doorstop-target-assembly', os.path.abspath(target)]


def start(data, game, log=None):
    """for rl_play.py, right before the game starts: the arguments to add for mods ([] with mods off), with
    winhttp.dll put beside the game program or taken away to match"""
    say = log or (lambda msg: None)
    where = exe_dir(game)
    if not where:
        return []
    kept = kept_proxy(data)
    if not is_on(data):
        try:
            if remove_proxy(where, kept):
                say(f'mods are off: removed RETUBED\'s {PROXY} beside the game program')
        except OSError as e:
            say(f'mods are off; {PROXY} beside the game program could not be removed: {e}')
        if state(data).get('on') is True:
            say(f'mods are on, but BepInEx {PIN["version"]} is not complete in {folder(data)}: started without mods. '
                'Turn mods off and on again in Options to get it again.')
        return []
    how = place_proxy(where, kept)
    say(f'mods are on: BepInEx {PIN["version"]} from {bepinex_dir(data)}; {PROXY} {how} beside the game program')
    return doorstop_args(preloader(data))


# ------------------------------------------------------------------------------------------------- the logs zip
def plugins(data):
    """[(name relative to plugins, size)] of every file in BepInEx\\plugins"""
    root = os.path.join(bepinex_dir(data), 'plugins')
    out = []
    for dp, dns, fns in os.walk(root):
        dns.sort()
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            try:
                out.append((os.path.relpath(p, root).replace(os.sep, '/'), os.path.getsize(p)))
            except OSError:
                pass
    return out


def log_files(data):
    """BepInEx's log of the last start, for the logs zip: [(path, name in the zip)]"""
    p = os.path.join(bepinex_dir(data), 'LogOutput.log')
    return [(p, 'mods/LogOutput.log')] if os.path.isfile(p) else []


def about_lines(data):
    """what about.txt in the logs zip says of mods: on or off, and the plugin files (names and sizes only)"""
    if not os.path.isdir(folder(data)):
        return ['Mods: off (never turned on)']
    lines = [f'Mods: {"on" if is_on(data) else "off"} (BepInEx {state(data).get("bepinex") or "not unpacked"})']
    files = plugins(data)
    lines.append(f'Plugin files in {os.path.join("mods", "BepInEx", "plugins")}: {len(files)}')
    lines += [f'    {n} ({s:,} bytes)' for n, s in files]
    return lines
