"""Map a game build's build-specific numbers onto the reference build's (v200551) - for port/patches/000.

usage: PORT_GAME_VERSION=v200584 python make_build_map.py
Rewind's output carries numbers that change with every build of libil2cpp.so although they mean the same thing:
  native  `__native_0x4BEFBB0`         addresses of runtime / shared-generic functions Rewind could not name
  slot    `__load8(174290376L)`, `*(string*)174349600L`, `long num = 173643472L` ...   addresses of IL2CPP
          metadata-usage slots (class, method, field, string-literal) in libil2cpp.so's data segment
The patches and hand edits (port/patches) were written against the reference build's numbers. This tool aligns the
two builds' Rewind sources file by file (files present in both whose sequence of such numbers has the same length,
i.e. unchanged code) and derives new -> reference pairs. Checks: a number must pair with exactly one other number in
every aligned file (else it is dropped and reported), and a string-literal slot must decode to the same text in both
builds. Writes port/patches/000_build_map.<ver>.tsv: kind <TAB> new <TAB> reference.
"""
import os, re, sys, struct, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'port'))
import gamever  # noqa: E402

REF = gamever.LEGACY
if gamever.VERSION == REF: raise SystemExit('the reference build needs no map')
ROOT = gamever.ROOT
REF_SRC = os.path.join(ROOT, '_analysis', 'rewind_out', 'src')
NEW_SRC = os.path.join(gamever.REWIND_OUT, 'src')
REF_BIN = os.path.join(ROOT, '_analysis', 'game')
# BUILDMAP_VIA=<build>: map through an intermediate build (the build the port worked on last). The repairs written
# for that build's NEW code use its own numbers where the reference build has none; aligning the new build with it
# directly maps those too. Numbers the intermediate build's own map sends to the reference numbering are composed
# (new -> via -> reference); the others end as the intermediate build's numbers.
VIA = os.environ.get('BUILDMAP_VIA')
VIA_MAP = {}
if VIA:
    REF_SRC = os.path.join(ROOT, '_analysis', VIA, 'rewind_out', 'src')
    REF_BIN = os.path.join(ROOT, '_analysis', 'game_' + VIA)
    for line in open(os.path.join(ROOT, 'port', 'patches', f'000_build_map.{VIA}.tsv'), encoding='utf-8'):
        kind, a, b = line.rstrip('\n').split('\t')
        VIA_MAP[(kind, int(a, 16) if kind == 'native' else int(a))] = int(b, 16) if kind == 'native' else int(b)


class Build:
    def __init__(self, bindir):
        self.so = open(os.path.join(bindir, 'libil2cpp.so'), 'rb').read()
        self.md = open(os.path.join(bindir, 'global-metadata.dat'), 'rb').read()
        phoff, = struct.unpack_from('<Q', self.so, 0x20); phentsize, phnum = struct.unpack_from('<HH', self.so, 0x36)
        self.segs = []
        for i in range(phnum):
            t, flags, off, va, _, filesz, memsz, _ = struct.unpack_from('<IIQQQQQQ', self.so, phoff + i * phentsize)
            if t == 1: self.segs.append((va, off, filesz, memsz, flags))
        # data: writable PT_LOAD segments (flags & 2), incl. .bss (memsz)
        self.data = [(va, va + memsz) for va, off, fs, memsz, fl in self.segs if fl & 2]
        lo, ls, lc, do, ds, dc = struct.unpack_from('<6I', self.md, 8)
        self.lit = (struct.unpack_from(f'<{lc}I', self.md, lo), do, ds, lc)

    def in_data(self, a):
        return any(s <= a < e for s, e in self.data)

    def literal(self, va):
        idx, do, ds, lc = self.lit
        for v, off, fs, ms, fl in self.segs:
            if v <= va < v + fs:
                raw = struct.unpack_from('<Q', self.so, off + (va - v))[0]
                if raw & 1 and (raw >> 29) == 5:
                    i = (raw & 0x1FFFFFFF) >> 1; a = idx[i]; b = idx[i + 1] if i + 1 < lc else ds
                    return self.md[do + a:do + b].decode('utf-8', 'replace')
                return None
        return None


ref, new = Build(REF_BIN), Build(gamever.GAME_BIN)
TOK = re.compile(r'__native_0x([0-9A-F]+)|(?<![\w.])(\d{9,10})L?(?![\w.])')


def tokens(text, b):
    out = []
    for m in TOK.finditer(text):
        if m.group(1): out.append(('native', int(m.group(1), 16)))
        else:
            v = int(m.group(2))
            if b.in_data(v): out.append(('slot', v))
    return out


def scan(root, b):
    res = {}
    for dp, _, fs in os.walk(root):
        for f in fs:
            if f.endswith('.cs'):
                p = os.path.join(dp, f)
                res[os.path.relpath(p, root)] = tokens(open(p, encoding='utf-8', errors='replace').read(), b)
    return res


A, B = scan(REF_SRC, ref), scan(NEW_SRC, new)
pairs = collections.defaultdict(collections.Counter)   # (kind, new) -> Counter(ref)
aligned = 0
for k in A.keys() & B.keys():
    a, b = A[k], B[k]
    if not b or len(a) != len(b) or any(x[0] != y[0] for x, y in zip(a, b)): continue
    aligned += 1
    for (kind, ra), (_, nb) in zip(a, b): pairs[(kind, nb)][ra] += 1

# second pass, changed files: diff the lines with the numbers masked; pair the numbers of lines that match
import difflib  # noqa: E402
MASK = re.compile(r'__native_0x[0-9A-F]+|\d{9,10}L?')


def lines_with_tokens(path, b):
    out = []
    for l in open(path, encoding='utf-8', errors='replace').read().split('\n'):
        out.append((MASK.sub('#', l.strip()), tokens(l, b)))
    return out


partial = 0
for k in A.keys() & B.keys():
    a, b = A[k], B[k]
    if not b or not a or (len(a) == len(b) and all(x[0] == y[0] for x, y in zip(a, b))): continue
    la = lines_with_tokens(os.path.join(REF_SRC, k), ref); lb = lines_with_tokens(os.path.join(NEW_SRC, k), new)
    sm = difflib.SequenceMatcher(None, [x[0] for x in la], [x[0] for x in lb], autojunk=False)
    used = False
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'equal': continue
        for i, j in zip(range(i1, i2), range(j1, j2)):
            ta, tb = la[i][1], lb[j][1]
            if ta and len(ta) == len(tb) and all(x[0] == y[0] for x, y in zip(ta, tb)):
                for (kind, ra), (_, nb) in zip(ta, tb): pairs[(kind, nb)][ra] += 1
                used = True
    partial += used
print(f'line-aligned changed files: {partial}')

rev = collections.defaultdict(set)
for (kind, nb), c in pairs.items():
    for ra in c: rev[(kind, ra)].add(nb)
rows, dropped, lit_bad, lit_ok = [], [], [], 0
for (kind, nb), c in sorted(pairs.items()):
    if len(c) != 1 or len(rev[(kind, next(iter(c)))]) != 1:
        dropped.append((kind, nb, dict(c))); continue
    ra = next(iter(c))
    if kind == 'slot':
        tn, tr = new.literal(nb), ref.literal(ra)
        if (tn is None) != (tr is None) or tn != tr:
            lit_bad.append((nb, ra, tn, tr)); continue
        if tn is not None: lit_ok += 1
    rows.append((kind, nb, VIA_MAP.get((kind, ra), ra)))
if VIA:
    print(f'through {VIA}: {sum(1 for k, n, r in rows if (k, r) in set((kk, vv) for (kk, _), vv in VIA_MAP.items()))} numbers end in the reference numbering, the rest in {VIA}\'s own')
ident = sum(1 for k, n, r in rows if n == r)
out = os.path.join(ROOT, 'port', 'patches', f'000_build_map.{gamever.VERSION}.tsv')
with open(out, 'w', encoding='utf-8', newline='\n') as f:
    for kind, nb, ra in rows:
        f.write(f'{kind}\t{nb:X}\t{ra:X}\n' if kind == 'native' else f'{kind}\t{nb}\t{ra}\n')
kinds = collections.Counter(k for k, _, _ in rows)
total_new = collections.Counter(k for t in B.values() for k, _ in set(t))
print(f'{gamever.VERSION}: aligned {aligned} files; mapped {dict(kinds)} ({ident} unchanged numbers); '
      f'string literal slots verified {lit_ok}; dropped (ambiguous) {len(dropped)}; literal text mismatches {len(lit_bad)}')
uniq_new = {(k, v) for t in B.values() for k, v in t}
mapped = {(k, n) for k, n, _ in rows}
print(f'distinct numbers in the new source: {len(uniq_new)}, mapped {len(uniq_new & mapped)}, unmapped {len(uniq_new - mapped)}')
for d in dropped[:10]: print('  dropped', d)
for d in lit_bad[:10]: print('  literal mismatch', d)
print('wrote', out)
