"""Unity Awaitable waits Rewind left as unidentified native calls -> the API calls (see port/REPAIRS.md #073). RUNTIME.

`long bitsN = __Rewind.Opaque<long>("__native_0x4C6431C(<token>, <seconds>, ...)");` followed by
`... = __Rewind.Reference<Awaitable>(bitsN).GetAwaiter();` threw NotSupportedException at every wait - the game's boot
(Platform.InitializePlatformAsync, StartupLoadingScreen.LoadingSequence), scene transitions (FLSceneManager), fades, AI
and level generation all wait this way.
* 0x4C6431C = Awaitable.WaitForSecondsAsync(float seconds, CancellationToken token) (v200551 numbering; #000 maps other
  builds): ARM64 passes the token (one reference field) in x0 and the seconds in s0, which Rewind prints as its first
  and second argument. The seconds come as a double whose low 32 bits are the float (5.180653787E-315 -> 0.25f): Rewind
  prints 10 significant digits, so the float is the shortest one within +-2 ulp of the decoded bits.
* 0x4BEEDD4 = Awaitable.NextFrameAsync(CancellationToken token) (#053: the level generator's debug-step pauses).
Token `0L` = default (omitted). A wait whose seconds Rewind only had as a register (`BitConverter.Int64BitsToDouble(...
m26 ...)`) is left for a hand repair.
"""
import os, re, sys, glob, struct
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

WAIT, NEXT = '4C6431C', '4BEEDD4'
DECL = re.compile(r'(?m)^(?P<i>[ \t]*)long (?P<v>bits\d*) = __Rewind\.Opaque<long>\("__native_0x(?P<f>' + WAIT + '|' + NEXT +
                  r')\((?P<tok>[^,()]*), (?P<sec>BitConverter\.Int64BitsToDouble\(\(conv\.u8\(conv\.u4\(BitConverter\.SingleToInt32Bits\(Random\.Range\([^()]*\)\)\)\) \| \(0L << 32\)\)\)|[^,]*?), [^"]*\)"\);\n')
LIT = re.compile(r'^[0-9.]+E-3\d\dd$')


FIELD = re.compile(r'^BitConverter\.Int64BitsToDouble\(\(conv\.u8\(conv\.u4\(BitConverter\.SingleToInt32Bits\((?P<e>this\.\w+|t\d+\.(?P<f>\w+))\)\)\) \| \(0L << 32\)\)\)$')
RANGE = re.compile(r'^BitConverter\.Int64BitsToDouble\(\(conv\.u8\(conv\.u4\(BitConverter\.SingleToInt32Bits\(Random\.Range\(t\d+\.(?P<a>\w+), t\d+\.(?P<b>\w+)\)\)\)\) \| \(0L << 32\)\)\)$')
CTX = {'file': ''}
CONST = re.compile(r'^BitConverter\.Int64BitsToDouble\(\(conv\.u8\(conv\.u4\(__load4\((?P<va>\d+)L\)\)\) \| \(0L << 32\)\)\)$')
_ELF = {}


def rodata_float(va):
    """The float at virtual address va of the selected game build's libil2cpp.so (PT_LOAD segments)."""
    import gamever
    if 'd' not in _ELF:
        try: _ELF['d'] = open(gamever.LIBIL2CPP, 'rb').read()
        except OSError: _ELF['d'] = None
    d = _ELF['d']
    if d is None: return None
    phoff, = struct.unpack_from('<Q', d, 0x20); phentsize, phnum = struct.unpack_from('<HH', d, 0x36)
    for i in range(phnum):
        typ, flags, off, vaddr, paddr, filesz, memsz, align = struct.unpack_from('<IIQQQQQQ', d, phoff + i * phentsize)
        if typ == 1 and vaddr <= va < vaddr + filesz:
            return struct.unpack_from('<f', d, off + va - vaddr)[0]
    return None


def outer_field(x):
    # a temporary's field (tN.X) is the outer object's (CG__4__this) when the file declares a field X
    if 'CG__4__this' in CTX['file'] and re.search(r'(?m)^\t+(?:\[[^\]]*\]\s*)*(?:public|private|internal|protected)[^;\n(=]*\b' + x + r'\s*[;=]', CTX['file']):
        return 'CG__4__this.' + x
    return None


def seconds_literal(sec):
    # a state-machine field (the float in the low half of the double register): the field itself; a temporary's
    # field (tN.X) is the outer object's (CG__4__this) when the file declares a field X
    rm = RANGE.match(sec)
    if rm:
        # Random.Range(tN.A, tN.B) of the outer object's fields (KioskPanelGlitchController's glitch timing)
        a, b = outer_field(rm.group('a')), outer_field(rm.group('b'))
        return f'UnityEngine.Random.Range({a}, {b})' if a and b else None
    fm = FIELD.match(sec)
    if fm:
        if fm.group('f') is None: return fm.group('e')
        x = fm.group('f')
        if 'CG__4__this' in CTX['file'] and re.search(r'(?m)^\t+(?:\[[^\]]*\]\s*)*(?:public|private|internal|protected)[^;\n(=]*\b' + x + r'\s*[;=]', CTX['file']):
            return 'CG__4__this.' + x
        return None
    cm = CONST.match(sec)
    if cm:
        # a float constant loaded from libil2cpp's read-only data (__load4(<VA>)): its value from the game build
        f = rodata_float(int(cm.group('va')))
        if f is None: return None
        r = next(r for p in range(1, 10) for r in [f'{f:.{p}g}'] if struct.unpack('<f', struct.pack('<f', float(r)))[0] == f)
        return (r if ('.' in r or 'e' in r) else r + '.0') + 'f'
    if not LIT.match(sec): return None
    v = float(sec[:-1])
    n = round(v / 2.0 ** -1074)   # denormal double: mantissa = the float's bits
    best = None
    for k in range(n - 2, n + 3):
        bits = k & 0xffffffff
        f = struct.unpack('<f', struct.pack('<I', bits))[0]
        for p in range(1, 10):   # shortest decimal that round-trips through float32
            r = f'{f:.{p}g}'
            if struct.unpack('<I', struct.pack('<f', float(r)))[0] == bits: break
        if best is None or len(r) < len(best): best = r
    if 'e' not in best and '.' not in best: best += '.0'
    return best + 'f'


def token(t):
    t = t.strip()
    if t in ('0L', '0', '0d'): return ''
    if re.fullmatch(r'this\.\w+|\w+', t): return t
    return None


stats = {'wait': 0, 'next': 0, 'skipped_register_seconds': 0, 'skipped_token': 0, 'skipped_use': 0}
files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__native_0x' + WAIT not in s and '__native_0x' + NEXT not in s: continue
    CTX['file'] = s
    o = s
    pos = 0
    while True:
        m = DECL.search(s, pos)
        if not m: break
        v = m.group('v')
        tail = s[m.end():m.end() + 400]
        use = re.match(r'([ \t]*[^\n]*?)__Rewind\.Reference<(?:UnityEngine\.)?Awaitable>\(' + v + r'\)', tail)
        tok = token(m.group('tok'))
        if m.group('f') == WAIT:
            sec = seconds_literal(m.group('sec').strip())
            if sec is None:
                stats['skipped_register_seconds'] += 1; pos = m.end(); continue
            call = f'Awaitable.WaitForSecondsAsync({sec}' + (f', {tok}' if tok else '') + ')'
            kind = 'wait'
        else:
            call = 'Awaitable.NextFrameAsync(' + (tok or '') + ')'
            kind = 'next'
        if tok is None:
            stats['skipped_token'] += 1; pos = m.end(); continue
        if not use or re.search(r'\b' + v + r'\b', tail[use.end():]):
            stats['skipped_use'] += 1; pos = m.end(); continue
        # drop the bits declaration, call the API where the placeholder object was used
        start_use = m.end() + use.start()
        end_use = m.end() + use.end()
        s = s[:m.start()] + s[m.end():start_use] + use.group(1) + call + ' /* REPAIRED (port/REPAIRS.md #073) */' + s[end_use:]
        stats[kind] += 1
        pos = m.start()
    if s != o:
        open(f, 'w', encoding='utf-8', newline='').write(s); files += 1
print(f'073: Awaitable waits restored {stats} in {files} files')
