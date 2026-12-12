"""Build the public RETUBED tree from an explicit allow-list.

usage: python recomp/export/export_public.py --out <dir> [--allowlist recomp/export/allowlist.txt] [--clean]
                                              [--dry-run]

Rules (recomp/export/allowlist.txt, one per line, `#` starts a comment):
  <glob>                    copy every matching file to the same relative path
  <glob> => <dest>          copy, replacing the glob's literal leading folders with <dest> (a folder, ending in '/');
                            for a glob without wildcards <dest> may name the file itself
  !<glob>                   never copy matching files (put exclusions BEFORE the rules they cut from)
  also <path> => <dest>     an additional copy of one file (e.g. a license text into LICENSES/)
Globs are relative to the repository root, '/'-separated; `**` matches any number of folders, `*` / `?` stay within
one folder. The first rule that matches a file decides it. Only files git tracks or would track (not ignored) are
candidates, so ignored game files, logs and build output can never be selected by a broad glob.

Guarantees:
  * nothing outside the allow-list is copied; a rule that matches no file is an error (the list cannot rot silently);
  * files are copied byte for byte: nothing is rewritten, renamed silently or generated, except MANIFEST.tsv
    (path, size, sha256, source path) written at the root of --out;
  * --out must be empty or absent (or --clean, which empties it after checking it holds a previous export:
    a MANIFEST.tsv at its root); --out may not lie inside the repository except under _analysis/work/;
  * two files mapped to the same destination is an error.
Run recomp/export/scan_public.py on the result before anything is published.
"""
import argparse, fnmatch, hashlib, os, re, shutil, subprocess, sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
MANIFEST = 'MANIFEST.tsv'


class AllowListError(Exception):
    pass



def glob_to_re(g):
    """Translate a '/'-separated glob with ** into a regex over relative paths."""
    i, out = 0, ''
    while i < len(g):
        c = g[i]
        if g.startswith('**/', i):
            out += '(?:.*/)?'; i += 3; continue
        if g.startswith('**', i):
            out += '.*'; i += 2; continue
        if c == '*':
            out += '[^/]*'
        elif c == '?':
            out += '[^/]'
        elif c == '[':
            j = g.index(']', i)
            out += g[i:j + 1]; i = j
        else:
            out += re.escape(c)
        i += 1
    return re.compile(out + r'\Z')


def literal_prefix(g):
    """The leading folders of a glob that hold no wildcard ('a/b/*.py' -> 'a/b/')."""
    parts = g.split('/')
    keep = []
    for p in parts[:-1]:
        if any(ch in p for ch in '*?['):
            break
        keep.append(p)
    return '/'.join(keep) + ('/' if keep else '')


def parse_allowlist(text):
    rules = []
    for n, line in enumerate(text.split('\n'), 1):
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        kind = 'include'
        if line.startswith('!'):
            kind, line = 'exclude', line[1:].strip()
        elif line.startswith('also '):
            kind, line = 'also', line[5:].strip()
        src, dest = (line.split('=>', 1) + [None])[:2]
        src, dest = src.strip(), dest.strip() if dest else None
        if kind == 'exclude' and dest:
            raise AllowListError(f'line {n}: an exclusion has no destination')
        if kind == 'also' and (not dest or any(ch in src for ch in '*?[')):
            raise AllowListError(f'line {n}: "also" needs one file and a destination')
        if src.startswith('/') or '..' in src.split('/') or re.match(r'^[A-Za-z]:', src):
            raise AllowListError(f'line {n}: globs are relative to the repository root')
        if dest and (dest.startswith('/') or '..' in dest.split('/') or re.match(r'^[A-Za-z]:', dest)):
            raise AllowListError(f'line {n}: destinations are relative to the public tree')
        rules.append({'line': n, 'kind': kind, 'glob': src, 're': glob_to_re(src), 'dest': dest, 'hits': 0})
    return rules


def candidates(root):
    """Files git tracks or would track (not ignored), '/'-separated, relative to root."""
    try:
        out = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '-z'], cwd=root, capture_output=True,
                             check=True).stdout.decode('utf-8')
    except (OSError, subprocess.CalledProcessError) as e:
        raise SystemExit(f'git ls-files failed ({e}); the export needs a git work tree to know what is ignored')
    return sorted(p for p in out.split('\0') if p and os.path.isfile(os.path.join(root, p)))


def destination(rule, path):
    if not rule['dest']:
        return path
    d = rule['dest']
    if not d.endswith('/'):
        if any(ch in rule['glob'] for ch in '*?['):
            raise AllowListError(f"line {rule['line']}: a glob's destination must be a folder ending in '/'")
        return d
    g = rule['glob']
    if any(ch in g for ch in '*?['):
        pre = literal_prefix(g)
    else:
        pre = g.rsplit('/', 1)[0] + '/' if '/' in g else ''
    return d + path[len(pre):]


def select(rules, files):
    plan, dests = [], {}
    for path in files:
        for r in rules:
            if r['kind'] == 'also':
                continue
            if r['re'].match(path):
                r['hits'] += 1
                if r['kind'] == 'include':
                    plan.append((path, destination(r, path)))
                break
    present = set(files)
    for r in rules:
        if r['kind'] == 'also':
            if r['glob'] in present:
                r['hits'] += 1
                plan.append((r['glob'], r['dest']))
    unused = [r for r in rules if r['hits'] == 0 and r['kind'] != 'exclude']
    if unused:
        raise AllowListError('rules that match no file (fix or remove them): ' +
                             ', '.join(f"line {r['line']} {r['glob']}" for r in unused))
    # an exclusion that matches nothing is a harmless safety net; one whose files an earlier rule already took is a
    # mistake (the file would be published although the list says it is not)
    shadowed = [r for r in rules if r['kind'] == 'exclude' and r['hits'] == 0 and any(r['re'].match(p) for p in files)]
    if shadowed:
        raise AllowListError('exclusions that come after the rule that takes their files (move them up): ' +
                             ', '.join(f"line {r['line']} {r['glob']}" for r in shadowed))
    for src, dst in plan:
        if dst in dests:
            raise AllowListError(f'{dst}: both {dests[dst]} and {src} map there')
        dests[dst] = src
    return sorted(plan, key=lambda p: p[1])


def check_out(out, clean):
    out_abs = os.path.abspath(out)
    root = os.path.abspath(ROOT)
    work = os.path.join(root, '_analysis', 'work') + os.sep
    if (out_abs + os.sep).startswith(root + os.sep) and not (out_abs + os.sep).startswith(work):
        raise SystemExit(f'--out inside the repository must be under _analysis/work/ (got {os.path.relpath(out_abs, root)})')
    if os.path.isdir(out_abs) and os.listdir(out_abs):
        if not clean:
            raise SystemExit('--out is not empty (use --clean to replace a previous export)')
        if not os.path.isfile(os.path.join(out_abs, MANIFEST)):
            raise SystemExit(f'--clean refuses: --out has no {MANIFEST}, so it is not a previous export')
        shutil.rmtree(out_abs)
    os.makedirs(out_abs, exist_ok=True)
    return out_abs


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main(argv=None):
    global ROOT
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', required=True)
    ap.add_argument('--allowlist', default=os.path.join(ROOT, 'recomp', 'export', 'allowlist.txt'))
    ap.add_argument('--root', default=ROOT, help=argparse.SUPPRESS)  # tests point this at a fixture repository
    ap.add_argument('--clean', action='store_true')
    ap.add_argument('--dry-run', action='store_true', help='print the plan, copy nothing')
    ap.add_argument('--hook', help='a command run with the output folder as its last argument after the files are '
                    'copied and before the manifest is written')
    a = ap.parse_args(argv)
    ROOT = os.path.abspath(a.root)
    with open(a.allowlist, encoding='utf-8') as f:
        rules = parse_allowlist(f.read())
    plan = select(rules, candidates(ROOT))
    if a.dry_run:
        for src, dst in plan:
            print(f'{dst}\t<= {src}')
        print(f'{len(plan)} files')
        return 0
    out = check_out(a.out, a.clean)
    rows = []
    for src, dst in plan:
        s = os.path.join(ROOT, *src.split('/'))
        d = os.path.join(out, *dst.split('/'))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
        if sha256(s) != sha256(d):
            raise SystemExit(f'{src}: copy differs from the source')
        rows.append((dst, d, src))
    if a.hook:
        # a local step on the finished tree (line endings, signing, ...): the manifest below describes its result
        import shlex
        import subprocess
        r = subprocess.run(shlex.split(a.hook, posix=(os.name != 'nt')) + [out])
        if r.returncode:
            raise SystemExit(f'--hook failed (exit {r.returncode})')
    rows = [(dst, os.path.getsize(d), sha256(d), src) for dst, d, src in rows]
    with open(os.path.join(out, MANIFEST), 'w', encoding='utf-8', newline='\n') as f:
        f.write('path\tsize\tsha256\tsource\n')
        for r in rows:
            f.write('\t'.join(str(x) for x in r) + '\n')
    total = sum(r[1] for r in rows)
    print(f'exported {len(rows)} files, {total:,} bytes, manifest {MANIFEST}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except AllowListError as e:
        sys.exit(f'allow-list: {e}')
