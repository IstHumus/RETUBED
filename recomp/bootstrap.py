"""RETUBED dependency bootstrap: put the pinned third-party tools the converter needs into a cache folder, checked.

usage:
  python recomp/bootstrap.py --cache <dir> [--local NAME=PATH ...] [--download] [--status]

Tools (recomp/pins.json): rewind (Rewind 0.1.240 release zip), roslyn (Microsoft.Net.Compilers.Toolset 4.3.1; 5.12.0 is
accepted in its place), netstandard-ref (NETStandard.Library.Ref 2.1.0), and the Unity packages com.unity.entities
1.4.2, com.unity.collections 2.6.2, com.unity.nuget.mono-cecil 1.11.6 (com.unity.burst 1.8.27 optional).

Where a tool comes from, in order:
  1. already in the cache and checked before (<cache>/<name>/.recomp_pin.json) -> kept
  2. --local NAME=PATH: an archive (zip / nupkg / tgz; its SHA-256 must equal the pin) or an unpacked folder (the parts
     the converter uses must match the pinned folder digest; for netstandard-ref the Unity editor's NetStandard folder)
  3. --download: the pinned URL, only when the archive's SHA-256 is pinned (an unpinned download is refused)
Nothing is downloaded without --download. Writes <cache>/tools.json, which convert.py reads with --tools.
Standard library only. Exit code 0 when every required tool is in place.
"""
import argparse
import json
import os
import shutil
import sys
import tarfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from recomplib.manifest import file_sha256  # noqa: E402
from recomplib.pins import parts_digest  # noqa: E402

with open(os.path.join(HERE, 'pins.json'), encoding='utf-8') as _f:
    PINS = json.load(_f)['tools']
PIN_FILE = '.recomp_pin.json'


def dest_of(cache, name):
    if name.startswith('com.unity.'):
        return os.path.join(cache, 'unity-packages', name)
    return os.path.join(cache, name)


def safe_join(root, rel):
    p = os.path.normpath(os.path.join(root, rel))
    if os.path.commonpath([os.path.abspath(root), os.path.abspath(p)]) != os.path.abspath(root):
        raise SystemExit(f'archive member escapes the target folder: {rel}')
    return p


def extract(archive, kind, dest, strip=''):
    tmp = dest + '.part'
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp)
    if kind in ('zip', 'nupkg'):
        with zipfile.ZipFile(archive) as z:
            for m in z.infolist():
                if m.is_dir():
                    continue
                name = m.filename.replace('\\', '/')
                if kind == 'nupkg' and (name.startswith(('_rels/', 'package/')) or name == '[Content_Types].xml'):
                    continue
                p = safe_join(tmp, name)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with z.open(m) as s, open(p, 'wb') as d:
                    shutil.copyfileobj(s, d, 1 << 20)
    elif kind == 'tgz':
        with tarfile.open(archive, 'r:gz') as t:
            for m in t.getmembers():
                if not m.isfile():
                    continue
                name = m.name.replace('\\', '/')
                if strip and name.startswith(strip):
                    name = name[len(strip):]
                p = safe_join(tmp, name)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with t.extractfile(m) as s, open(p, 'wb') as d:
                    shutil.copyfileobj(s, d, 1 << 20)
    else:
        raise SystemExit(f'unknown archive kind {kind}')
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.replace(tmp, dest)


def copy_parts(src, dest, parts):
    """Copy only the parts of an unpacked folder the converter uses."""
    tmp = dest + '.part'
    if os.path.isdir(tmp):
        shutil.rmtree(tmp)
    for sub, suffixes in parts:
        s = os.path.join(src, *sub.split('/')) if sub else src
        for dp, _, fns in os.walk(s):
            for fn in fns:
                if suffixes and not fn.endswith(tuple(suffixes)):
                    continue
                rel = os.path.relpath(os.path.join(dp, fn), src)
                q = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(q), exist_ok=True)
                shutil.copy2(os.path.join(dp, fn), q)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.replace(tmp, dest)


def folder_pins(pin):
    """[(key, parts, digest)] the tool accepts for an unpacked local folder."""
    res = []
    for key in ('folder', 'folder_editor'):
        if key in pin:
            res.append((key, pin[key]['parts'], pin[key]['digest']))
    return res


def check_installed(cache, name, pin):
    d = dest_of(cache, name)
    f = os.path.join(d, PIN_FILE)
    if not os.path.exists(f):
        return None
    with open(f, encoding='utf-8') as fh:
        rec = json.load(fh)
    if rec.get('version') != pin['version']:
        return None
    for key, parts, digest in folder_pins(pin):
        if rec.get('layout') == key:
            got, _ = parts_digest(d, parts)
            return rec if got == digest else None
    return rec   # installed from a pinned archive with no folder pin: trust the record


def install_local(cache, name, pin, path, log):
    d = dest_of(cache, name)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    if os.path.isfile(path):
        h = file_sha256(path)
        if not pin.get('sha256'):
            return f'{name}: {path} is an archive, but no archive hash is pinned yet (SHA-256 {h}); give an unpacked folder or pin it'
        if h != pin['sha256']:
            return f'{name}: {path} has SHA-256 {h}, the pin is {pin["sha256"]}'
        extract(path, pin['kind'], d, pin.get('strip', ''))
        layout = 'archive'
        for key, parts, digest in folder_pins(pin):
            if key == 'folder':
                got, _ = parts_digest(d, parts)
                if got != digest:
                    return f'{name}: unpacked archive does not match the folder pin ({got})'
                layout = 'folder'
        rec = {'version': pin['version'], 'source': 'local archive', 'sha256': h, 'layout': layout}
    elif os.path.isdir(path):
        for key, parts, digest in folder_pins(pin):
            got, n = parts_digest(path, parts)
            if got == digest:
                copy_parts(path, d, parts)
                rec = {'version': pin['version'], 'source': 'local folder', 'layout': key, 'files': n}
                break
        else:
            return f'{name}: {path} does not match any folder pin of {name} {pin["version"]}'
    else:
        return f'{name}: {path} does not exist'
    with open(os.path.join(d, PIN_FILE), 'w', encoding='utf-8') as fh:
        json.dump(rec, fh, indent=1)
    log(f'{name}: installed from {rec["source"]} ({rec["layout"]})')
    return None


def download(cache, name, pin, log):
    if not pin.get('sha256'):
        return f'{name}: not downloaded: no archive SHA-256 is pinned for {pin["url"]}'
    dl = os.path.join(cache, 'downloads')
    os.makedirs(dl, exist_ok=True)
    f = os.path.join(dl, os.path.basename(pin['url']))
    if not (os.path.exists(f) and file_sha256(f) == pin['sha256']):
        log(f'{name}: downloading {pin["url"]}')
        req = urllib.request.Request(pin['url'], headers={'User-Agent': 'retubed-bootstrap'})
        with urllib.request.urlopen(req, timeout=120) as r, open(f + '.part', 'wb') as out:
            shutil.copyfileobj(r, out, 1 << 20)
        os.replace(f + '.part', f)
    return install_local(cache, name, pin, f, log)


def tools_json(cache, status):
    """What convert.py needs, from the tools in place."""
    t = {}
    if status.get('rewind'):
        t['rewind'] = dest_of(cache, 'rewind')
    for name in ('roslyn', 'roslyn-5.12'):
        if status.get(name) and 'roslyn' not in t:
            t['roslyn'] = os.path.join(dest_of(cache, name), *PINS[name]['provides']['roslyn'].split('/'))
    rec = status.get('netstandard-ref')
    if rec:
        prov = PINS['netstandard-ref']['provides_editor' if rec.get('layout') == 'folder_editor' else 'provides']
        t['netstandard'] = [os.path.join(dest_of(cache, 'netstandard-ref'), *p.split('/')) for p in prov['netstandard']]
    if all(status.get(n) for n in ('com.unity.entities', 'com.unity.collections', 'com.unity.nuget.mono-cecil')):
        t['unity_packages'] = os.path.join(cache, 'unity-packages')
    return t


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument('--cache', required=True)
    ap.add_argument('--local', action='append', default=[], help='NAME=PATH')
    ap.add_argument('--download', action='store_true')
    ap.add_argument('--status', action='store_true', help='only report what is in place')
    a = ap.parse_args()
    cache = os.path.abspath(a.cache)
    os.makedirs(cache, exist_ok=True)
    local = {}
    for x in a.local:
        if '=' not in x or x.split('=', 1)[0] not in PINS:
            raise SystemExit(f'--local {x}: expected NAME=PATH with NAME one of {", ".join(PINS)}')
        k, v = x.split('=', 1)
        local[k] = os.path.abspath(v)
    log = lambda m: print(m, flush=True)  # noqa: E731
    status, problems = {}, []
    for name, pin in PINS.items():
        rec = check_installed(cache, name, pin)
        if rec is None and not a.status:
            err = None
            if name in local:
                err = install_local(cache, name, pin, local[name], log)
            elif a.download:
                err = download(cache, name, pin, log)
            else:
                err = f'{name}: missing (give --local {name}=<archive or folder>, or --download once its hash is pinned)'
            if err:
                problems.append(err)
            rec = check_installed(cache, name, pin)
        status[name] = rec
        log(f'{name:28s} {pin["version"]:8s} ' + (f'ok ({rec["source"]}, {rec["layout"]})' if rec else 'MISSING'))
    t = tools_json(cache, status)
    with open(os.path.join(cache, 'tools.json'), 'w', encoding='utf-8') as fh:
        json.dump(t, fh, indent=1)
    required = ['rewind', 'netstandard', 'roslyn', 'unity_packages']
    missing = [r for r in required if r not in t]
    if 'roslyn' in t and not status.get('roslyn'):
        log('note: Roslyn 4.3.1 (Unity\'s compiler) is not in place; using 5.12.0 (same source result, compiler-private '
            'differences in the DLLs)')
    for p in problems:
        if not (p.startswith('roslyn:') and 'roslyn' in t) and not p.startswith('com.unity.burst'):
            log('  ' + p)
    log(f'tools.json: {os.path.join(cache, "tools.json")}; ' + ('complete' if not missing else f'missing: {", ".join(missing)}'))
    sys.exit(0 if not missing else 1)


if __name__ == '__main__':
    main()
