"""RETUBED window: the work behind the window of RETUBED.exe (launcher/Retubed.cs).

The window does nothing itself but show and ask. For everything else it runs this script with the release's own
Python, hidden, one command per run, and reads what it prints: every line on stdout is one JSON object.

  <app>\\python\\python.exe -E -s <app>\\converter\\recomp\\release\\gui.py COMMAND --data <data> [options]

  status [--start]        what is here: the release, whether the game is built (and by which release), the game files
                          it can be built from, the update setting and a newer release an earlier look found, whether
                          VR software is set up. --start (the window has just opened) also starts the background look
                          for a newer release when that is wanted and due (update.py start_check).
  quest [--saves]         copy the game files from the connected Quest into <data>\\game_files (headset.py extract),
                          only when the game on it is the build this release converts; --saves then brings the saves
                          over as well (headset.py import-saves: every slot into the same slot, the Vault merged; saves
                          on this PC are backed up first and newer ones are never replaced)
  venture [--saves]       the game files are in the Venture emulator on this PC (it downloads the Quest game itself):
                          they are found below its data folder and used where they are
  pick --path P [...] [--saves]
                          the game files are on this PC: a folder, or one or both of the files
With --saves, quest, venture and pick also bring over the saves the Venture emulator on this PC has of the game
(headset.py import-venture --only-empty: only into slots that are still empty here, so nothing is replaced).
  build [--apk A --content C]
                          build the game (rl_build.py) from the given files, else from the ones status names;
                          continues where an earlier build stopped
  update [--zip Z]        get a newer RETUBED (update.py run, without questions): leaves it staged, exit code 30, and
                          the window puts it in place
  check                   look on the release page now
  set --updates on|off    the update setting
quest, pick and build also take --updates on|off (the window's first page asks it once, with the setup).

What is printed (ASCII JSON, one object per line):
  {"e": "line", "text": ...}                  something to read (the window keeps these under Details)
  {"e": "progress", "pct": 0-100 or null, "text": ...}
  {"e": "result", "ok": true|false, ...}      the last line: the outcome, with "lines" to show when it is not ok
It never waits for an answer and never prints or writes the FMOD bank key (it never reads it). The window stops a
command by ending this process and everything it started; a build then continues where it stopped the next time.
Exit code: 0 when ok, 30 update staged, else the step's own code.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))                 # <app>\converter\recomp\release
RECOMP = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, RECOMP)
import first_run as FR  # noqa: E402
import headset as H  # noqa: E402
import rl_build as RB  # noqa: E402
import rl_play as RP  # noqa: E402
import update as U  # noqa: E402

OUT = None      # tests: a list that collects the objects instead of stdout


def emit(e, **kw):
    doc = dict(e=e, **kw)
    if OUT is not None:
        OUT.append(doc)
        return
    sys.stdout.write(json.dumps(doc, ensure_ascii=True) + '\n')
    sys.stdout.flush()


def line(*texts):
    for t in texts:
        for part in str(t).splitlines() or ['']:
            emit('line', text=part.rstrip())


def percent(text):
    m = re.search(r'(\d{1,3})%', text)
    return min(100, int(m.group(1))) if m else None


def progress(text, pct=None):
    text = text.strip()
    if text:
        emit('progress', pct=percent(text) if pct is None else pct, text=text)


def result(ok, code=None, **kw):
    code = (0 if ok else 1) if code is None else code
    emit('result', ok=bool(ok), code=code, **kw)
    return code


def hook_headset():
    """headset.py talks to a console; here its lines and its progress go to the window, and it never asks"""
    H.GUIDED = True
    H.IS_TTY = False
    H.say = line
    H.progress_line = lambda text, end=False: progress(text)


# ------------------------------------------------------------------------------------------------- what is here
def release_here():
    return RB.load_json(os.path.join(FR.APP, 'release.json'), {}) or {}


def build_state(data):
    """(built, stale): the game is built; it was built by another release than the one here"""
    game = os.path.join(data, 'game')
    stamp = RB.load_json(os.path.join(game, RB.STAMP), None)
    built = isinstance(stamp, dict) and os.path.isfile(os.path.join(game, 'recomp_player.json'))
    made, here = (stamp or {}).get('release_id') if built else None, release_here().get('build_id')
    return built, bool(built and made and here and made != here)


def files_now(setup, stale=False):
    """the game files a build would use -> (apk, content, how), or None.
    how: 'copied' (from the Quest, checked as this release's game build), 'built' (the files the game here was built
    from, still the same and this release's game build), 'picked' (chosen on this PC; the build checks them)"""
    if H.game_files_ready(setup.files_dir):
        return setup.default_files() + ('copied',)
    b = setup.built_from()
    if b:
        return b + ('built',)
    prev = setup.state.get('files') or {}
    if not stale and prev.get('apk') and prev.get('content') and os.path.isfile(prev['apk']) \
            and os.path.isfile(prev['content']):
        return prev['apk'], prev['content'], 'picked'       # after an update these would be the earlier game build
    return None


def free_gb(path):
    try:
        p = path
        while not os.path.isdir(p) and os.path.dirname(p) != p:
            p = os.path.dirname(p)
        return round(shutil.disk_usage(p).free / 2**30, 1)
    except OSError:
        return None


def status(data, start=False):
    setup = FR.Setup(data)
    rel = release_here()
    built, stale = build_state(data)
    files = files_now(setup, stale)
    accepted = (RB.load_json(os.path.join(data, 'update', U.ACCEPTED), {}) or {}).get('build_id')
    offer = U.pending(data, FR.APP)
    if start:
        U.start_check(data)
    need = FR.BUILD_GB + (0 if files else FR.FILES_GB)
    free = free_gb(data)
    return {
        'release': {'version': str(rel.get('version', '?')), 'game_build': H.SUPPORTED.get('build') or '?'},
        'built': built, 'stale': stale,
        'accepted': bool(accepted and accepted == rel.get('build_id')),
        'files': {'apk': files[0], 'content': files[1], 'how': files[2]} if files else None,
        'updates': {'asked': U.asked(data), 'on': U.wanted(U.settings(data)),
                    'offer': U.offer_view(offer, U.here_now(FR.APP)) if offer else None},
        'runtime': bool(RP.openxr_runtime()),
        'saves': setup.state.get('saves'),
        'venture': bool(H.venture_folders()),
        'space': {'free_gb': free, 'need_gb': need, 'low': free is not None and not built and free < need},
        'build_minutes': FR.BUILD_MINUTES,
        'logs': os.path.join(data, 'logs'),
    }


def cmd_status(a):
    emit('result', ok=True, code=0, **status(a.data, a.start))
    return 0


def apply_setting(a):
    if getattr(a, 'updates', None) in ('on', 'off'):
        U.save_settings(a.data, check=a.updates == 'on')


def cmd_set(a):
    apply_setting(a)
    return result(True, on=U.wanted(U.settings(a.data)))


# ------------------------------------------------------------------------------------------------- the game files
def bring_saves(setup, a, serial):
    """after the copy: the saves too, as far as that is safe without a question. Never the reason the setup stops."""
    if setup.state.get('saves') == 'imported':
        return
    try:
        code = H.cmd_import(FR.headset_args(adb=a.adb, serial=serial, all=True, yes=True, vault=True, glob=False))
    except H.Fail as e:
        if e.code == H.EXIT_NOTHING:
            emit('note', text='Your Quest has no saves of the game yet.')
            return
        line(*e.lines)
        code = e.code
    if code == H.EXIT_OK:
        setup.save_state(saves='imported')
        emit('note', text='Your saves were brought over from the Quest.')
    else:
        emit('note', text='Your saves were not brought over. "Saves" in this window does it when you like.')


def bring_venture(a):
    """the saves Venture has of the game, into the slots that are empty here. Never the reason the setup stops."""
    try:
        if not H.venture_folders():
            return
        code = H.cmd_import_venture(FR.headset_args(yes=True, only_empty=True, vault=True, venture=None, replace_newer=False))
    except H.Fail as e:
        if e.code != H.EXIT_NOTHING:
            line(*e.lines)
        return
    except OSError as e:
        line(f'Venture saves not read: {e}')
        return
    if code == H.EXIT_OK:
        emit('note', text='Your saves from Venture were brought over.')


def cmd_quest(a):
    hook_headset()
    setup = FR.Setup(a.data)
    try:
        progress('Looking for your Quest...')
        adb, dev = H.connect(FR.headset_args(adb=a.adb), quiet=True)
        info = H.game_info(adb)
        if not info['installed'] or not H.version_supported(info):
            lines = [ln.strip() for ln in H.describe_game(info)]
            line(*lines)
            return result(False, H.EXIT_NOT_INSTALLED if not info['installed'] else H.EXIT_BUILD, why='game',
                          lines=[re.sub(r'^Game: ', 'The game on your Quest: ', ln) for ln in lines])
        code = H.cmd_extract(FR.headset_args(adb=a.adb, serial=adb.serial, out=setup.files_dir, yes=True))
        if code != H.EXIT_OK:
            return result(False, code, why='copy', lines=['The game files could not be copied from the Quest.'])
        apk, content = setup.default_files()
        setup.save_state(files={'apk': apk, 'content': content})
        if a.saves:
            progress('Bringing your saves over...')
            bring_saves(setup, a, adb.serial)
            bring_venture(a)
        return result(True, apk=apk, content=content)
    except H.Fail as e:
        line(*e.lines)
        return result(False, e.code, why='headset' if e.code in (H.EXIT_NO_DEVICE, H.EXIT_NO_ADB) else 'copy',
                      lines=[ln.strip() for ln in e.lines] or ['The game files could not be copied from the Quest.'])
    finally:
        H.Adb.stop_started_server()


def cmd_venture(a):
    setup = FR.Setup(a.data)
    hook_headset()
    progress('Looking for the game in Venture...')
    apk, content = H.venture_game_files()
    if not apk or not content:
        missing = ' and '.join(w for w, got in (('the game (an .apk file)', apk), (f'the content file ({H.CONTENT_NAME})', content))
                               if not got)
        return result(False, lines=[f'Not found in Venture on this PC: {missing}.',
                                    'Looked in: ' + ', '.join(H.venture_roots()) + '.',
                                    'In Venture, install the game and start it once so it downloads everything. If Venture '
                                    'keeps its games in another folder, press "From this PC..." and choose that folder.'])
    line(f'In Venture: {apk}', f'and {content}')
    setup.save_state(files={'apk': apk, 'content': content})
    if a.saves:
        bring_venture(a)
    return result(True, apk=apk, content=content)


def cmd_pick(a):
    setup = FR.Setup(a.data)
    apk = content = None
    near = []
    for raw in a.path:
        p = FR.clean_path(raw)
        if os.path.isdir(p):
            fa, fc = FR.find_in(p)
            apk, content = apk or fa, content or fc
            near.append(p)
        elif os.path.isfile(p):
            k = FR.kind_of(p)
            if k == 'apk':
                apk = apk or p
            elif k == 'content':
                content = content or p
            else:
                return result(False, lines=[f'{p} is neither the game (an .apk file) nor the content file '
                                            f'({H.CONTENT_NAME}).'])
            near.append(os.path.dirname(p))
        else:
            return result(False, lines=[f'There is nothing at {p}.'])
    for d in near:                       # one of the two was given: the other is usually beside it
        if apk and content:
            break
        fa, fc = FR.find_in(d, depth=2)
        apk, content = apk or fa, content or fc
    missing = [what for what, got in ((f'the game ({H.APK_NAME})', apk),
                                      (f'the content file ({H.CONTENT_NAME}, about 2.8 GB)', content)) if not got]
    if missing:
        return result(False, lines=['Not found there: ' + ' and '.join(missing) + '.',
                                    'Choose the folder that holds both files. They come from your Quest: '
                                    '"From my Quest" gets them for you.'])
    setup.save_state(files={'apk': apk, 'content': content})
    if a.saves:
        hook_headset()
        bring_venture(a)
    return result(True, apk=apk, content=content)


# ------------------------------------------------------------------------------------------------- the build
def cmd_build(a):
    setup = FR.Setup(a.data)
    if a.apk and a.content:
        apk, content = a.apk, a.content
    else:
        files = files_now(setup, build_state(a.data)[1])
        if not files:
            return result(False, RB.EXIT['wrong_input'], need_files=True,
                          lines=['The game files to build from are not here (any more).'])
        apk, content = files[:2]
    try:
        os.remove(os.path.join(a.data, 'update', U.ACCEPTED))      # said once
    except OSError:
        pass
    cmd = [sys.executable, '-E', '-s', FR.RL_BUILD, '--apk=' + apk, '--data=' + content, '--install', FR.APP,
           '--datadir', a.data]
    env = {k: v for k, v in os.environ.items() if k.upper() not in ('RECOMPLAUNCHER', 'RECOMPLAUNCHER_DATA')}
    line(f'Building from {apk}', f'and {content}')
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         encoding='utf-8', errors='replace', env=env, cwd=FR.APP if os.path.isdir(FR.APP) else None,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    wrong, said = [], []
    try:
        for ln in p.stdout:
            ln = ln.rstrip('\r\n')
            m = re.match(r'^progress ([0-9.]+) (.*)$', ln)
            if m:
                progress(m.group(2), int(float(m.group(1)) * 100))
                continue
            m = re.match(r'^wrong-input (\S+) (.*)$', ln)
            if m:
                wrong.append(f'{FR.INPUT_LABEL.get(m.group(1), m.group(1))}: {FR.plain(m.group(2))}')
                continue
            if ln.strip():
                said.append(FR.plain(ln).strip())
                line(said[-1])
        rc = p.wait()
    finally:
        RB.kill_tree(p)
        p.stdout.close()
    if rc == RB.EXIT['ok']:
        return result(True)
    if rc == RB.EXIT['wrong_input'] and wrong:
        setup.save_state(files=None)
        return result(False, rc, need_files=True, lines=wrong)
    return result(False, rc, log=FR.newest_log(a.data),
                  lines=said[-3:] or [f'The build stopped (code {rc}).'])


# ------------------------------------------------------------------------------------------------- a newer RETUBED
def feed_of(a):
    return a.feed or os.environ.get('RETUBED_UPDATE_FEED') or U.FEED.format(repo=U.REPO)


def cmd_check(a):
    try:
        offer = U.find_offer(feed_of(a))
    except U.Stop as e:
        return result(False, lines=[str(e)])
    U.save_settings(a.data, last_check=time.time())
    path = os.path.join(a.data, 'update', U.OFFER)
    have = U.here_now(FR.APP)
    if offer and U.newer(offer, have):
        U.write_json(path, dict(offer, found=time.time()))
        return result(True, offer=U.offer_view(offer, have))
    if os.path.exists(path):
        os.remove(path)
    return result(True, offer=None, lines=[f'This is the newest version ({have.get("version", "?")}).'])


def cmd_update(a):
    said = []

    def say(*lines):
        for ln in lines:
            if str(ln).strip():
                said.append(str(ln).strip())
        line(*lines)
    U.say = say
    U.show_progress = lambda text, end=False: progress(text)
    ns = argparse.Namespace(app=FR.APP, data=a.data, zip=a.zip, feed=feed_of(a), yes=True, accepted=True, full=False)
    try:
        code = U.run(ns)
    except U.Stop as e:
        line(str(e))
        return result(False, U.EXIT_FAILED, lines=[str(e)])
    if code == U.EXIT_STAGED:
        return result(True, code, staged=True)
    return result(True, code, staged=False, lines=said[-1:] or ['Nothing to do.'])


# ------------------------------------------------------------------------------------------------- main
def parser():
    ap = argparse.ArgumentParser(prog='gui.py', description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)

    def add(name, fn, **kw):
        p = sub.add_parser(name, **kw)
        p.set_defaults(fn=fn)
        p.add_argument('--data', help='the data folder (default: recompdata next to RETUBED.exe)')
        p.add_argument('--updates', choices=('on', 'off'), help='look for a newer RETUBED by itself, or not')
        return p
    add('status', cmd_status).add_argument('--start', action='store_true')
    p = add('quest', cmd_quest)
    p.add_argument('--saves', action='store_true')
    p.add_argument('--adb', help='tests: this adb')
    add('venture', cmd_venture).add_argument('--saves', action='store_true')
    p = add('pick', cmd_pick)
    p.add_argument('--path', action='append', required=True)
    p.add_argument('--saves', action='store_true')
    p = add('build', cmd_build)
    p.add_argument('--apk')
    p.add_argument('--content')
    p = add('update', cmd_update)
    p.add_argument('--zip')
    p.add_argument('--feed', help='tests: the address of the list of releases')
    add('check', cmd_check).add_argument('--feed')
    add('set', cmd_set)
    return ap


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass
    a = parser().parse_args(sys.argv[1:] if argv is None else argv)
    a.data = os.path.abspath(a.data or H.data_dir() or os.path.join(FR.TOP, 'recompdata'))
    try:
        if a.cmd not in ('status', 'set'):
            apply_setting(a)
        return a.fn(a)
    except KeyboardInterrupt:
        return result(False, RB.EXIT['stopped'], lines=['Stopped.'])
    except Exception as e:  # noqa: BLE001
        import traceback
        lines = [f'Something unexpected went wrong: {e.__class__.__name__}: {e}']
        try:
            os.makedirs(os.path.join(a.data, 'logs'), exist_ok=True)
            p = os.path.join(a.data, 'logs', 'window_' + time.strftime('%Y%m%d_%H%M%S') + '.log')
            with open(p, 'w', encoding='utf-8') as f:
                f.write(traceback.format_exc())
            lines.append(f'Details: {p}. Report it on the project page with that file.')
        except OSError:
            pass
        line(*lines)
        return result(False, 1, lines=lines)


if __name__ == '__main__':
    sys.exit(main())
