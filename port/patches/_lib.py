"""Helpers for port/patches/NNN_*.py repair scripts.

Every patch edits port/src in place, checks its anchors first, and refuses to run twice.
Run all of them in order on a fresh tree with:  python port/patches/apply_all.py
"""
import os, re, sys

# PORT_SRC overrides the tree (used to replay patches on a snapshot, e.g. when capturing hand edits)
SRC = os.environ.get('PORT_SRC') or os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')))
import gamever  # noqa: E402  (port/gamever.py: which game build)


# Tables that hold game data are not kept here: the converter's derive stage (recomp/derive) writes them from the
# player's own APK and Rewind output, and passes the folder in RECOMP_DERIVED.
DERIVED = {'050_string_literals', '064_string_literal_loads', '074_hand_poses', '134_sirenix_assembly_attributes',
           '184_markdig_assembly_attributes', '185_highlight_resources', '284_humanizer_literals'}
HERE = os.path.dirname(os.path.abspath(__file__))


def _derive_locally(fn):
    """Developer default when RECOMP_DERIVED is unset: derive once into _analysis/work/derived/<build> (git-ignored)
    from this machine's APK and Rewind output (gamever; RECOMP_APK / RECOMP_REWIND_OUT in port/localpaths.py override)."""
    cache = os.path.join(gamever.ROOT, '_analysis', 'work', 'derived', gamever.VERSION)
    if not os.path.exists(os.path.join(cache, fn)):
        import localpaths
        sys.path.insert(0, gamever.ROOT)
        from recomp.derive import derive
        apk = localpaths.get('RECOMP_APK', required=False) or gamever.APK
        rewind = localpaths.get('RECOMP_REWIND_OUT', required=False) or gamever.REWIND_OUT
        if not os.path.exists(apk):
            raise SystemExit(f'{fn}: RECOMP_DERIVED is not set and there is no APK to derive it from ({apk})')
        derive(apk, rewind, cache, build_map=os.path.join(HERE, f'000_build_map.{gamever.VERSION}.tsv'),
               build=gamever.VERSION)
    return os.path.join(cache, fn)


def build_table_path(name, ext):
    """Path of a per-game-build data file <name>.<version>.<ext>: in RECOMP_DERIVED (game data, written by the derive
    stage), next to the patches (tables without game data: build map, third-party reference sources), or, for a
    derived table with RECOMP_DERIVED unset, derived on demand from this machine's files (_derive_locally)."""
    fn = f'{name}.{gamever.VERSION}.{ext}'
    derived = os.environ.get('RECOMP_DERIVED')
    if derived and os.path.exists(os.path.join(derived, fn)):
        return os.path.join(derived, fn)
    p = os.path.join(HERE, fn)
    if os.path.exists(p):
        return p
    if name in DERIVED:
        if derived:
            raise SystemExit(f'{name}: {fn} is not in RECOMP_DERIVED ({derived}); run the derive stage (recomp/derive)')
        return _derive_locally(fn)
    raise SystemExit(f'{name}: no data for game build {gamever.VERSION} ({p})')


def build_table(name):
    """Path of a per-game-build .tsv table (see build_table_path)."""
    return build_table_path(name, 'tsv')


def report_path(name):
    """Where a patch writes its report file: port/patches, or PORT_REPORTS for a scratch replay (so parallel scratch
    runs do not rewrite the tracked reports of the real tree)."""
    d = os.environ.get('PORT_REPORTS') or os.path.dirname(os.path.abspath(__file__))
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def path(rel):
    return os.path.join(SRC, *rel.split('/'))


def read(rel):
    return open(path(rel), encoding='utf-8').read()


def write(rel, text):
    open(path(rel), 'w', encoding='utf-8', newline='').write(text)


def _block_end(s, open_brace):
    """Index just past the '}' matching the '{' at open_brace (ignores braces in strings/chars/comments)."""
    depth, i, n = 0, open_brace, len(s)
    while i < n:
        c = s[i]
        if c == '/' and s.startswith('//', i):
            i = s.find('\n', i); i = n if i < 0 else i; continue
        if c == '/' and s.startswith('/*', i):
            i = s.find('*/', i) + 2; continue
        if c == '"':
            verbatim = i > 0 and s[i-1] == '@'
            i += 1
            while i < n:
                if not verbatim and s[i] == '\\': i += 2; continue
                if s[i] == '"':
                    if verbatim and i + 1 < n and s[i+1] == '"': i += 2; continue
                    break
                i += 1
            i += 1; continue
        if c == "'":
            i += 1
            while i < n and s[i] != "'":
                i += 2 if s[i] == '\\' else 1
            i += 1; continue
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0: return i + 1
        i += 1
    raise ValueError('unbalanced braces')


def remove_type(s, decl):
    """Remove a nested type (with its leading attribute lines) whose declaration line contains `decl`."""
    i = s.find(decl)
    if i < 0: raise KeyError(decl)
    line_start = s.rfind('\n', 0, i) + 1
    # swallow preceding attribute lines ([StructLayout], [CompilerGenerated], ...)
    while True:
        prev_end = line_start - 1
        prev_start = s.rfind('\n', 0, prev_end) + 1
        if s[prev_start:prev_end].strip().startswith('['): line_start = prev_start
        else: break
    end = _block_end(s, s.index('{', i))
    # drop the line break after the closing brace and one following blank line
    if s.startswith('\n', end): end += 1
    if s.startswith('\n', end): end += 1
    return s[:line_start] + s[end:]


def replace_method(s, signature_regex, new_text):
    """Replace a whole method (attributes + signature + body) whose signature matches the regex (must be unique)."""
    ms = list(re.finditer(signature_regex, s))
    if len(ms) != 1: raise KeyError(f'{signature_regex!r}: {len(ms)} matches')
    i = ms[0].start()
    line_start = s.rfind('\n', 0, i) + 1
    while True:
        prev_end = line_start - 1
        prev_start = s.rfind('\n', 0, prev_end) + 1
        if s[prev_start:prev_end].strip().startswith('['): line_start = prev_start
        else: break
    end = _block_end(s, s.index('{', ms[0].end()))
    return s[:line_start] + new_text.rstrip('\n') + s[end:]


def relift(rel, state_machine_decl, kickoff_regex, new_method, tag):
    s = read(rel)
    if state_machine_decl not in s:
        print(f'{tag}: already applied'); return False
    s = remove_type(s, state_machine_decl)
    s = replace_method(s, kickoff_regex, new_method)
    write(rel, s)
    print(f'{tag}: applied')
    return True


# --- anchors by hash (staged for port/patches/_lib.py; wp-export) ---------------------------------------------------
# A published patch must not quote the recovered game source it edits. Instead of the old text it carries an ANCHOR:
#     A1:<line>:<lines>:<offset>:<length>:<first line hash>:<block hash>:<text hash>
# = the old text is `length` characters at `offset` inside the block of `lines` whole lines that starts at line `line`
# (1-based, a hint) of the file as the patch reads it; the hashes are SHA-256 (hex, truncated to 16 / 24 / 24 digits)
# of the block's first line, of the whole block and of the old text itself. resolve(text, anchor) finds that block in
# `text` (at the hinted line first, else wherever its first line occurs: earlier patches may have moved it), checks
# both hashes, and returns the old text taken from the player's own file, so the patch then works on real text:
#     s.count(resolve(s, OLD)) / s.replace(resolve(s, OLD), new) / resolve(s, OLD) in s
# A patch that cannot find its anchor sees text that occurs nowhere (count 0), so its own "x0" check fails loudly;
# resolve also says on stderr which anchor did not match and why (a different game build or an earlier patch changed).
import hashlib as _hashlib


class Anchor:
    __slots__ = ('spec', 'line', 'lines', 'offset', 'length', 'first', 'block', 'text')

    def __init__(self, spec):
        parts = spec.split(':')
        if len(parts) != 8 or parts[0] != 'A1':
            raise ValueError(f'not an anchor: {spec!r}')
        self.spec = spec
        self.line, self.lines, self.offset, self.length = (int(x) for x in parts[1:5])
        self.first, self.block, self.text = parts[5:8]

    def __repr__(self):
        return f'anchor({self.spec})'

    __str__ = __repr__

    def __getitem__(self, k):            # error messages slice the old text (old[:80]): show the anchor instead
        return repr(self)[k]


def anchor(spec):
    return Anchor(spec)


def _h(s, n):
    return _hashlib.sha256(s.encode('utf-8', 'surrogatepass')).hexdigest()[:n]


_MISS = '\0anchor-not-found\0'
_resolved = {}


def resolve(text, a):
    """The original text an anchor names inside `text` (see above); a plain str is returned unchanged."""
    if not isinstance(a, Anchor):
        return a
    key = (a.spec, len(text), _hashlib.sha1(text.encode('utf-8', 'surrogatepass')).digest())
    if key in _resolved:
        return _resolved[key]
    lines = text.split('\n')

    def at(i):
        if i < 0 or i + a.lines > len(lines):
            return None
        block = '\n'.join(lines[i:i + a.lines])
        if _h(block, 24) != a.block:
            return None
        old = block[a.offset:a.offset + a.length]
        return old if len(old) == a.length and _h(old, 24) == a.text else None

    found = at(a.line - 1)
    if found is None:
        for i, l in enumerate(lines):
            if _h(l, 16) == a.first:
                found = at(i)
                if found is not None:
                    break
    if found is None:
        import sys as _sys
        _sys.stderr.write(f'anchor {a.spec}: no {a.lines}-line block with these hashes in the text this patch read '
                          f'(hinted at line {a.line}); the recovered source is not the one this patch was written for\n')
        found = _MISS
    _resolved[key] = found
    return found


def make_anchor(text, pos, length):
    """The anchor of text[pos:pos + length] (used by the tool that converts patches, not by patches)."""
    ls = text.rfind('\n', 0, pos) + 1
    line = text.count('\n', 0, ls)
    end = text.find('\n', pos + length)
    end = len(text) if end < 0 else end
    block = text[ls:end]
    nlines = block.count('\n') + 1
    first = block.split('\n', 1)[0]
    old = text[pos:pos + length]
    return f'A1:{line + 1}:{nlines}:{pos - ls}:{length}:{_h(first, 16)}:{_h(block, 24)}:{_h(old, 24)}'
