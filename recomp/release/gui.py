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
  logs --out ZIP          the logs of the last 5 play sessions and the newest setup as one zip under 20 MB, to send
  addons                  look in Venture and on the connected Quest for the pre-order pack the game here was set up
                          without, and put it beside the game files (a build then adds it)
  venture-look            what Venture has of the game on this PC (installed, game, build, saves): reads only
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


def path_room(data):
    """Is this folder's path short enough for the build (rl_build.check_path stops it otherwise)? Said on the first
    page, before anything is copied. folder: the one to move (the RETUBED folder when the data folder is inside it)."""
    data = os.path.abspath(data)
    folder = os.path.dirname(data) if os.path.basename(data).lower() == 'recompdata' else data
    most = RB.MAX_PATH - RB.WORK_PATH_TAIL - 1 - len(os.path.join('cache', 'work')) - 1 - (len(data) - len(folder))
    return {'folder': folder, 'length': len(folder), 'most': most,
            'long': len(folder) > most and not RB.long_paths_enabled()}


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
        'release': {'version': str(rel.get('version', '?')), 'game_build': H.SUPPORTED.get('build') or '?',
                    'game_version': H.SUPPORTED.get('version_name') or ''},
        'built': built, 'stale': stale,
        'accepted': bool(accepted and accepted == rel.get('build_id')),
        'files': {'apk': files[0], 'content': files[1], 'how': files[2]} if files else None,
        'updates': {'asked': U.asked(data), 'on': U.wanted(U.settings(data)),
                    'last_check': float(U.settings(data).get('last_check') or 0),      # 0: never
                    'offer': U.offer_view(offer, U.here_now(FR.APP)) if offer else None},
        'runtime': bool(RP.openxr_runtime()),
        'saves': setup.state.get('saves'),
        'venture': bool(H.venture_folders()),
        'space': {'free_gb': free, 'need_gb': need, 'low': free is not None and not built and free < need},
        'path': path_room(data),
        'addons': [H.ADDONS[n]['label'] for n in H.addons_beside(files[1] if files else None, addons_dir(data))],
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
        else:
            emit('note', text='Your Venture saves were not brought over: those slots already hold saves on this PC. '
                              '"Saves" in this window can replace them.')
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
        if not info['installed'] or not (H.version_supported(info) or a.any_build):
            lines = [ln.strip() for ln in H.describe_game(info)]
            line(*lines)
            return result(False, H.EXIT_NOT_INSTALLED if not info['installed'] else H.EXIT_BUILD, why='game',
                          wrong_build=bool(info['installed']),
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


def cmd_venture_look(a):
    """What Venture has of the game on this PC, for the "Coming from Venture?" page. Reads only."""
    hook_headset()
    roots = [r for r in H.venture_roots() if os.path.isdir(r)]
    apk = content = build = None
    build_ok = False
    saves = []
    if roots:
        apk, content = H.venture_game_files()
        if apk:
            try:
                build_ok = os.path.getsize(apk) == H.SUPPORTED.get('apk_size')
            except OSError:
                pass
            folder = os.path.basename(os.path.dirname(apk))          # Venture keeps a game in games/<package>/<build>
            build = folder if folder.isdigit() else None
        try:
            folders = H.venture_folders()
            if folders:
                saves = [{'slot': s['slot'], 'saved': s['saved']}
                         for s in H.describe_slots(H.pc_saves(folders[0]), lambda n: None) if not s['empty']]
        except OSError as e:
            line(f'Venture saves not read: {e}')
    line(f'Venture: installed {bool(roots)}, game {apk} / {content}, build {build} (fits: {build_ok}), saves {saves}')
    addons = [H.ADDONS[n]['label'] for n in H.addons_beside(content, addons_dir(a.data))] if content else []
    return result(True, installed=bool(roots), game=bool(apk and content), build=build, build_ok=build_ok, saves=saves,
                  addons=addons,
                  wanted_build=str(H.SUPPORTED.get('build') or '?'), looked=H.venture_roots())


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
    for n, p in H.addons_beside(content, addons_dir(a.data)).items():
        line(f'with {H.ADDONS[n]["label"]}: {p}')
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


# ------------------------------------------------------------------------------------------- the logs, to send
LOGS_SESSIONS = 5                    # the last so many play sessions go into the zip
LOGS_MAX_BYTES = 20 * 1000 * 1000    # the zip stays under this (what a chat or mail attachment takes)


def log_sessions(data, game_logs=None):
    """The play sessions there are logs of, newest first: [{'when': seconds, 'files': [(path, name in the zip)]}].
    A session is one start of the game: the window's play_<stamp>.log, the engine's game/player_<stamp>.log (and its
    summary) of the same stamp, and the game's own log_<UTC time>.txt that was begun right after (they are in the
    Windows user folder, shared by every RETUBED on this PC; one that no play log goes with is a session too)."""
    logs = os.path.join(data, 'logs')
    game_logs = game_logs or os.path.join(H.locallow_dir(), 'Logs')
    sessions = []
    try:
        names = os.listdir(logs)
    except OSError:
        names = []
    for n in names:
        m = re.match(r'^play_(\d{8}_\d{6})\.log$', n)
        if not m:
            continue
        try:
            when = time.mktime(time.strptime(m.group(1), '%Y%m%d_%H%M%S'))
        except ValueError:
            continue
        files = [(os.path.join(logs, n), 'launcher/' + n)]
        for extra in (f'player_{m.group(1)}.log', f'player_{m.group(1)}.log.summary.txt'):
            p = os.path.join(logs, 'game', extra)
            if os.path.isfile(p):
                files.append((p, 'engine/' + extra))
        sessions.append({'when': when, 'files': files})
    own = []
    try:
        for n in os.listdir(game_logs):
            m = re.match(r'^log_(\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d)\.txt$', n)
            if m:
                import calendar
                own.append((calendar.timegm(time.strptime(m.group(1), '%Y-%m-%d_%H-%M-%S')), os.path.join(game_logs, n), n))
    except (OSError, ValueError):
        pass
    for when, path, n in sorted(own):
        # the game writes its first line a moment after the window started it
        near = [s for s in sessions if -5 <= when - s['when'] <= 180 and not any(z.startswith('game/') for _, z in s['files'])]
        if near:
            min(near, key=lambda s: abs(when - s['when']))['files'].append((path, 'game/' + n))
        else:
            sessions.append({'when': when, 'files': [(path, 'game/' + n)]})
    return sorted(sessions, key=lambda s: -s['when'])


def cmd_logs(a):
    """"Zip my logs": the last LOGS_SESSIONS play sessions and the newest setup log as one zip at --out, to send with
    a report. The zip stays under LOGS_MAX_BYTES: when it would not, the oldest sessions are left out one by one (and
    said: dropped). Reads the logs only."""
    import zipfile, io
    logs = os.path.join(a.data, 'logs')
    sessions = log_sessions(a.data)[:LOGS_SESSIONS]
    always = []
    try:
        builds = sorted(n for n in os.listdir(logs) if re.match(r'^build_\d{8}_\d{6}\.log$', n))
        always += [(os.path.join(logs, n), 'setup/' + n) for n in builds[-2:]]          # the newest setup, and the one before
    except OSError:
        pass
    for p, z in ((os.path.join(H.locallow_dir(), 'recomp_settings.json'), 'recomp_settings.json'),
                 (os.path.join(a.data, 'setup.json'), 'setup.json')):
        if os.path.isfile(p):
            always.append((p, z))
    rel = release_here()
    limit = a.max_bytes or LOGS_MAX_BYTES

    def build(keep):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            about = [f'RETUBED {rel.get("version", "?")} for game build {H.SUPPORTED.get("build") or "?"} '
                     f'({H.SUPPORTED.get("version_name") or "?"})',
                     f'Zipped {time.strftime("%Y-%m-%d %H:%M:%S")}',
                     f'Play sessions in this zip: {len(keep)} (the last {LOGS_SESSIONS} are taken; '
                     f'{len(sessions) - len(keep)} left out to stay under {limit // 1000000} MB)', '']
            for i, s in enumerate(keep, 1):
                about.append(f'session {i}: started {time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s["when"]))}')
                for p, name in s['files']:
                    about.append(f'    {name}')
            z.writestr('about.txt', '\n'.join(about) + '\n')
            for p, name in always:
                try:
                    z.write(p, name)
                except OSError:
                    pass
            for i, s in enumerate(keep, 1):
                folder = f'session {i} ({time.strftime("%Y-%m-%d %H.%M", time.localtime(s["when"]))})/'
                for p, name in s['files']:
                    try:
                        z.write(p, folder + name)
                    except OSError:
                        pass
        return buf.getvalue()

    keep = list(sessions)
    blob = build(keep)
    while len(blob) >= limit and len(keep) > 1:
        keep.pop()                                   # the oldest of what is left
        blob = build(keep)
    if len(blob) >= limit:
        return result(False, lines=[f'Even the newest session alone is larger than {limit // 1000000} MB zipped. '
                                    'Send the newest files of the log folder by hand (Options, Open the log folder).'])
    try:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, 'wb') as f:
            f.write(blob)
    except OSError as e:
        return result(False, lines=[f'The zip could not be written: {e}'])
    line(f'logs: {len(keep)} of {len(sessions)} sessions, {len(blob)} bytes -> {a.out}')
    return result(True, path=os.path.abspath(a.out), size=len(blob), sessions=len(keep), found=len(sessions),
                  dropped=len(sessions) - len(keep), wanted=LOGS_SESSIONS, limit_mb=limit // 1000000)


# ------------------------------------------------------------------------------------------- the pre-order pack
def addons_dir(data):
    """where RETUBED keeps add-on files that were found later or chosen by hand (rl_build.py names it to the build)"""
    return os.path.join(data, 'addons')


def cmd_addons(a):
    """The pre-order pack for someone whose game files came without it.
    Options > "Look for the pre-order pack": looks in Venture and on the connected Quest for the add-on files
    (headset.ADDONS) the game here would be built without, and copies them into <data>\\addons (checked by SHA-256;
    the game files, Venture's and the Quest's are only read).
    --file PATH ("Browse this PC..."): that file in place of looking; also before the game files are here.
    rebuild: the game here is built without what is there now, so "build" adds it (minutes: only the changed parts)."""
    setup = FR.Setup(a.data)
    hook_headset()
    files = files_now(setup, build_state(a.data)[1])
    content = files[1] if files else None
    kept = addons_dir(a.data)
    stamp = RB.load_json(os.path.join(a.data, 'game', RB.STAMP), {}) or {}
    built = sorted(x[0] for x in (stamp.get('addons') or []))
    new, looked = [], []

    def missing():
        return [n for n in sorted(H.ADDONS) if n not in H.addons_beside(content, kept)]

    def take(name, src, where, pull=None):
        """a candidate file -> <data>/addons when it is the add-on of this game build"""
        os.makedirs(kept, exist_ok=True)
        tmp = os.path.join(kept, name + '.part')
        try:
            pull(tmp) if pull else shutil.copyfile(src, tmp)
            if H.sha256_file(tmp) != H.ADDONS[name]['sha256']:
                line(f'{name} {where}: another version than this RETUBED converts, left out')
                return False
            os.replace(tmp, os.path.join(kept, name))
            new.append(H.ADDONS[name]['label'])
            return True
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    if a.file:
        name = os.path.basename(a.file).lower()
        if name not in H.ADDONS or not os.path.isfile(a.file):
            return result(False, lines=[f'{a.file} is not the pre-order pack. Its file is named {", ".join(sorted(H.ADDONS))}.'])
        try:
            if not take(name, a.file, 'chosen', None):
                return result(False, lines=['That file is another version of the pre-order pack than this RETUBED converts '
                                            f'(game build {H.SUPPORTED.get("build") or "?"}). Update the game where the '
                                            'file came from, then choose it again.'])
        except OSError as e:
            return result(False, lines=[f'The file could not be copied: {e}'])
    elif not files:
        return result(False, need_files=True, lines=['The game files this game was built from are not here any more.',
                                                     'Use "Set up the game again": the pre-order pack comes along then.'])
    else:
        if missing():                                   # Venture on this PC
            try:
                vcontent = H.venture_game_files()[1]
                vhave = H.addons_beside(vcontent) if vcontent else {}
                for n in missing():
                    if n in vhave:
                        take(n, vhave[n], 'in Venture')
                looked.append('Venture: ' + ('found there.' if vhave else 'not there.' if vcontent
                                             else 'the game is not in Venture on this PC.'))
            except OSError as e:
                looked.append(f'Venture: could not be read ({e}).')
        if missing():                                   # the connected Quest
            try:
                progress('Looking for your Quest...')
                adb, dev = H.connect(FR.headset_args(adb=getattr(a, 'adb', None)), quiet=True)
                remote_content = H.find_content(adb)
                found = False
                for n in missing():
                    remote = (remote_content.rsplit('/', 1)[0] + '/' + n) if remote_content else None
                    if remote and adb.exists(remote):
                        found = True
                        progress('Copying ' + H.ADDONS[n]['label'] + ' from your Quest...')
                        take(n, None, 'on the Quest', lambda tmp, r=remote, n=n: adb.pull(r, tmp, adb.size(r), H.ADDONS[n]['label']))
                looked.append('Quest: ' + ('found there.' if found else 'not there.'))
            except H.Fail as e:
                looked.append('Quest: ' + (e.lines[0].strip() if e.lines else 'not connected.'))
            except OSError as e:
                looked.append(f'Quest: could not be copied ({e}).')
            finally:
                H.Adb.stop_started_server()
    now = sorted(H.addons_beside(content, kept))
    line(f'add-ons for {content}: {now}; built with {built}; new {new}; {" ".join(looked)}')
    return result(True, have=[H.ADDONS[n]['label'] for n in now], new=new,
                  rebuild=bool(files) and build_state(a.data)[0] and now != built, lines=looked)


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
           '--datadir', a.data] + (['--any-build'] if a.any_build else [])
    env = {k: v for k, v in os.environ.items() if k.upper() not in ('RECOMPLAUNCHER', 'RECOMPLAUNCHER_DATA')}
    line(f'Building from {apk}', f'and {content}')
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         encoding='utf-8', errors='replace', env=env, cwd=FR.APP if os.path.isdir(FR.APP) else None,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    wrong, said, wrong_build = [], [], None
    try:
        for ln in p.stdout:
            ln = ln.rstrip('\r\n')
            m = re.match(r'^progress ([0-9.]+) (.*)$', ln)
            if m:
                progress(m.group(2), int(float(m.group(1)) * 100))
                continue
            m = re.match(r'^wrong-build (\d+) (.*)$', ln)       # another build of the game: the window offers the bypass
            if m:
                wrong_build = {'code': int(m.group(1)), 'name': m.group(2).strip()}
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
        # apk / content: the files that were refused, for the window's bypass (build --any-build --apk --content)
        return result(False, rc, need_files=True, lines=wrong, wrong_build=wrong_build, apk=apk, content=content)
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
    now = time.time()
    U.save_settings(a.data, last_check=now)
    path = os.path.join(a.data, 'update', U.OFFER)
    have = U.here_now(FR.APP)
    if offer and U.newer(offer, have):
        U.write_json(path, dict(offer, found=now))
        return result(True, offer=U.offer_view(offer, have), last_check=now)
    if os.path.exists(path):
        os.remove(path)
    return result(True, offer=None, last_check=now, lines=[f'This is the newest version ({have.get("version", "?")}).'])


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
    p.add_argument('--any-build', action='store_true', help='copy the game files even when the game is another build')
    add('venture', cmd_venture).add_argument('--saves', action='store_true')
    add('venture-look', cmd_venture_look)
    p = add('logs', cmd_logs)
    p.add_argument('--out', required=True, help='the zip to write')
    p.add_argument('--max-bytes', type=int, help='tests: another size limit')
    p = add('addons', cmd_addons)
    p.add_argument('--adb', help='tests: this adb')
    p.add_argument('--file', help='the pre-order pack file chosen on this PC')
    p = add('pick', cmd_pick)
    p.add_argument('--path', action='append', required=True)
    p.add_argument('--saves', action='store_true')
    p = add('build', cmd_build)
    p.add_argument('--apk')
    p.add_argument('--content')
    p.add_argument('--any-build', action='store_true', help='build from another build of the game (unsupported)')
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
