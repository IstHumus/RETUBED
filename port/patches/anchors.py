"""Show the recovered text behind the anchors of a patch, from YOUR local trees (see ANCHORS.md).

usage: python port/patches/anchors.py <patch.py | 069_hand_edits.<build>.txt> [--src TREE ...] [--quiet]
  TREE  folders of recovered C# to search, default: the converter's pre-patch tree if RECOMP_WORK is set
        (<work>/sanitize/src), then PORT_SRC or port/src. An anchor names its text by SHA-256 of the text and of the
        whole lines around it; the text is looked up by those hashes, first with its lines around it (exact place),
        then by the text alone (its line context may have been changed by an earlier patch).
Prints, per anchor: where it was found (file:line) and the text. Nothing is written.
"""
import hashlib, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = re.compile(r"A1:\d+:\d+:\d+:\d+:[0-9a-f]{16}:[0-9a-f]{24}:[0-9a-f]{24}")


def _h(s, n):
    return hashlib.sha256(s.encode('utf-8', 'surrogatepass')).hexdigest()[:n]


def parse(spec):
    p = spec.split(':')
    return {'line': int(p[1]), 'lines': int(p[2]), 'offset': int(p[3]), 'length': int(p[4]),
            'first': p[5], 'block': p[6], 'text': p[7]}


def files_of(trees):
    for t in trees:
        for base, _, names in os.walk(t):
            for n in names:
                if n.endswith('.cs'):
                    yield os.path.join(base, n)


def locate(spec, trees, _cache={}):
    """(path, 1-based line, text, exact) or None"""
    a = parse(spec)
    loose = None
    for p in files_of(trees):
        for nl in ('', None):              # as the hand-edit applier reads (raw) and as patches read (universal newlines)
            key = (p, nl)
            if key not in _cache:
                with open(p, encoding='utf-8', errors='replace', newline=nl) as f:
                    s = f.read()
                if nl is None and (p, '') in _cache and _cache[(p, '')][0] == s:
                    _cache[key] = None     # no CRLF: same text
                else:
                    lines = s.split('\n')
                    starts = [0]
                    for l in lines:
                        starts.append(starts[-1] + len(l) + 1)
                    _cache[key] = (s, lines, starts)
            if _cache[key] is None:
                continue
            s, lines, starts = _cache[key]
            r = _scan(a, s, lines, starts)
            if r and r[1]:
                return (p,) + r[0:1] + r[2:3] + (True,)
            if r and loose is None:
                loose = (p, r[0], r[2], False)
    return loose


def _scan(a, s, lines, starts):
    """(1-based line, exact, text) of the first match in one text, exact matches first"""
    loose = None
    for i, l in enumerate(lines):
        if len(l) < a['offset']:
            continue
        cand = s[starts[i] + a['offset']:starts[i] + a['offset'] + a['length']]
        if len(cand) == a['length'] and _h(cand, 24) == a['text']:
            block = '\n'.join(lines[i:i + a['lines']])
            if _h(block, 24) == a['block']:
                return i + 1, True, cand
            loose = loose or (i + 1, False, cand)
    return loose


class Index:
    """Fast lookup for many anchors: every line of the trees by the hash an anchor keeps of its block's first line."""
    def __init__(self, trees):
        self.by_first = {}
        for p in files_of(trees):
            for nl in ('', None):
                with open(p, encoding='utf-8', errors='replace', newline=nl) as f:
                    s = f.read()
                if nl is None and '\r' not in s:
                    continue
                lines = s.split('\n')
                for i, l in enumerate(lines):
                    self.by_first.setdefault(_h(l, 16), []).append((p, lines, i))

    def locate(self, spec):
        a = parse(spec)
        for p, lines, i in self.by_first.get(a['first'], []):
            block = '\n'.join(lines[i:i + a['lines']])
            text = block[a['offset']:a['offset'] + a['length']]
            if _h(block, 24) == a['block'] and _h(text, 24) == a['text']:
                return p, i + 1, text, True
        return None


def default_trees():
    out = []
    w = os.environ.get('RECOMP_WORK')
    if w:
        out.append(os.path.join(w, 'sanitize', 'src'))
    out.append(os.environ.get('PORT_SRC') or os.path.normpath(os.path.join(HERE, '..', 'src')))
    return [t for t in out if os.path.isdir(t)]


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__); return 0
    target, trees, quiet = argv[0], [], '--quiet' in argv
    for i, x in enumerate(argv):
        if x == '--src':
            trees.append(argv[i + 1])
    trees = trees or default_trees()
    if not os.path.exists(target):
        target = os.path.join(HERE, target)
    with open(target, encoding='utf-8') as f:
        specs = SPEC.findall(f.read())
    print(f'{os.path.basename(target)}: {len(specs)} anchors; searching {", ".join(trees)}')
    for spec in specs:
        r = locate(spec, trees)
        if r is None:
            print(f'--- {spec}\n    not found in these trees (search the tree as it is just before this patch runs)')
            continue
        p, line, text, exact = r
        print(f'--- {spec}\n    {os.path.relpath(p)}:{line}' + ('' if exact else '  (text only; its surrounding lines differ)'))
        if not quiet:
            print('\n'.join('    | ' + l for l in text.split('\n')))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
