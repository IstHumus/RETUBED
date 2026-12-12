"""QDMuzzleInteraction.ThreadedComponent: the screw-thread step and dead-zone tables (see port/REPAIRS.md #236). RUNTIME.

Screwing a muzzle device on or off (ThreadedComponent.Update 0x4CAEBC0 while its grab point is held, and UpdateTransform
0x4CAF97C, which Update and SetTurns call). IL2CPP turned three selects into loads from two-entry float tables:
    T1 = 0x19AC920 = { 0.1f (0x3DCCCCCD), -0.1f }      index = (delta < 0)   (`fcmp s1, #0; cset lt`)
    T2 = 0x19ADB50 = { 0.025f (0x3CCCCCCD), -0.025f }  index = (delta < 0)
    T3 = 0x19AD900 = { 0.05f (0x3D4CCCCD), 0.2f (0x3E4CCCCD) }  index = (turns == total turns)  (`cset eq`)
(total turns = rotationDegrees / 360 when spinsInPlace, else threadPitch == 0 ? 0 : threadLength / threadPitch.)

Update (0x4CAEED8..0x4CAF058), delta = the hand's twist in turns (num5):
  - turns == 0: offset = T1[delta < 0] (0x4CAEEE4..0x4CAEEF4);
  - turns != 0: offset = (turns == total) ? T1[delta < 0] : T2[delta < 0] (`csel x10, x11, x10, eq`,
    0x4CAEF60 / 0x4CAEFEC), dead zone = T3[turns == total] (0x4CAEF74 / 0x4CAF020).
UpdateTransform (0x4CAFA50..0x4CAFAD0): dead zone = T3[turns == total], both branches.
`lt` is also true for an unordered compare, matching `!(0f <= delta)`. Rewind left all five table loads as opaques:
Update threw on every frame a threaded muzzle device was held, and UpdateTransform whenever turns != 0, so a
suppressor or muzzle brake could not be screwed on or off. Repaired: the selects. The surrounding arithmetic (the
-1/(4 pi) twist scale at 0x19AE544, the 0.1 / 0.025 margins at 0x19AE78C / 0x19AE3D8, the clamp and the dead-zone
MoveTowards) was checked against the same ranges.

(Addresses above are v200584's. v200596 moved the tables to T1 0x19AF910, T2 0x19B0B38, T3 0x19B08E0, same contents.)
The tables are read-only data: their addresses move with every build and are not in the build map (000 maps code
addresses and metadata slots only), and the temporaries (tNN, mN) renumber whenever a method changes. So each load is
found by its shape, the locals the selects need (delta, turns, total, sign flag) are read from the lines around it,
and the addresses written into the repair comments are the ones found in the tree.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

P = 'Footlong/Footlong/QDMuzzleInteraction.cs'
if not os.path.exists(path(P)):
    print('236: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #236)'
if TAG in s:
    print('236: already applied'); sys.exit(0)

OPQ = r'__Rewind\.Opaque<int>\("__load4\('
NOTE = r'(?m)^\t+__Rewind\.Note\("\d+ part\(s\) of this method were not recovered: load: address without a typed base"\);\n'
LOAD_IDX = OPQ + r'\(\(conv\.u8\(\(\w+ == \w+\)\) << 2\) \+ (?P<t3>\d+)L\)\)"\);\n'   # T3[a == b]


def one(rx, b, what):
    ms = list(re.finditer(rx, b))
    if len(ms) != 1: raise SystemExit(f'236: {what} x{len(ms)}')
    return ms[0]


def edit_method(sig, what, fn):
    global s
    ms = list(re.finditer(sig, s))
    if len(ms) != 1: raise SystemExit(f'236: {what} method x{len(ms)}')
    a = s.index('{', ms[0].end()); e = _block_end(s, a)
    b = fn(s[a:e])
    if '__Rewind.Opaque' in b: raise SystemExit(f'236: {what}: a table load is left')
    s = s[:a] + b + s[e:]


def sub1(rx, b, repl, what):
    one(rx, b, what)
    return re.sub(rx, repl, b)


def update(b):
    b = sub1(NOTE + r'(?=\t+bool \w+ = grabPoint\.IsBeingHeld;)', b, '', 'Update note')
    d = one(r'(\w+) = \(.+\) \* \(-1f / \(4f \* \(float\)System\.Math\.PI\)\) \* \w+;', b, 'Update delta')[1]
    tu = one(r'(\w+) = turns;', b, 'Update turns')[1]
    m = one(r'int (\w+) = ' + OPQ + r'\(\(conv\.u8\(!\(\(0f <= \w+\)\)\) << 2\) \+ (\d+)L\)\)"\);\n', b, 'Update T1')
    t1 = int(m[2])
    b = b[:m.start()] + (f'int {m[1]} = BitConverter.SingleToInt32Bits((0f <= {d}) ? 0.1f : (-0.1f)); '
                         f'{TAG}: T1 0x{t1:X}[delta < 0]\n') + b[m.end():]
    # spinsInPlace: total = rotationDegrees / 360
    m = one(r'bool (?P<f>\w+) = !\(0f <= ' + re.escape(d) + r'\);\n\t+float (?P<tot>\w+) = rotationDegrees / 360f;\n'
            r'\t+\w+ = System\.Math\.Abs\((?P=tot)\);\n(?P<ind>\t+)int (?P<v3>\w+) = ' + OPQ
            + r'\(\(\w+ == \w+\) \? \(\(conv\.u8\(\w+\) << 2\) \+ (?P<t1>\d+)L\) : \(\(conv\.u8\(\w+\) << 2\) \+ (?P<t2>\d+)L\)\)\)"\);\n'
            r'\t+int (?P<v4>\w+) = ' + LOAD_IDX, b, 'Update spins tables')
    if int(m['t1']) != t1: raise SystemExit(f'236: Update spins tables: T1 {m["t1"]} != {t1}')
    t2, t3 = int(m['t2']), int(m['t3'])
    f, tot, ind = m['f'], m['tot'], m['ind']
    b = b[:m.start('ind')] + (
        f'{ind}int {m["v3"]} = BitConverter.SingleToInt32Bits(({tu} == {tot}) ? ((!{f}) ? 0.1f : (-0.1f)) : ((!{f}) ? '
        f'0.025f : (-0.025f))); {TAG}: (turns == total) ? T1 : T2 (0x{t2:X}), [delta < 0]\n'
        f'{ind}int {m["v4"]} = BitConverter.SingleToInt32Bits(({tu} == {tot}) ? 0.2f : 0.05f); {TAG}: T3 0x{t3:X}[turns == total]\n'
    ) + b[m.end():]
    # threaded: the table address is computed into a long, then loaded
    m = one(r'(?m)^\t+long (\w+) = \(long\)\(\(\w+ != \w+\) \? \(\(\(\w+ \? 1uL : 0uL\) << 2\) \+ (\d+)L\) : '
            r'\(\(\(\w+ \? 1uL : 0uL\) << 2\) \+ (\d+)L\)\);\n', b, 'Update table address')
    if (int(m[2]), int(m[3])) != (t2, t1): raise SystemExit('236: Update table address: other tables')
    b = b[:m.start()] + b[m.end():]
    m = one(r'float (?P<tot>\w+) = \(\(\w+ == 0f\) \? 0f : \(threadLength / \w+\)\);\n\t+bool (?P<f>\w+) = !\(0f <= '
            + re.escape(d) + r'\);\n', b, 'Update thread total')
    f, tot = m['f'], m['tot']
    m = one(r'(?P<ind>\t+)int (?P<v5>\w+) = ' + OPQ + r'\w+\)"\);\n\t+int (?P<v6>\w+) = ' + LOAD_IDX, b,
            'Update thread tables')
    if int(m['t3']) != t3: raise SystemExit('236: Update thread tables: other T3')
    ind = m['ind']
    b = b[:m.start()] + (
        f'{ind}int {m["v5"]} = BitConverter.SingleToInt32Bits(({tu} != {tot}) ? ((!{f}) ? 0.025f : (-0.025f)) : ((!{f}) ? '
        f'0.1f : (-0.1f))); {TAG}: (turns == total) ? T1 : T2, [delta < 0]\n'
        f'{ind}int {m["v6"]} = BitConverter.SingleToInt32Bits(({tu} == {tot}) ? 0.2f : 0.05f); {TAG}: T3[turns == total]\n'
    ) + b[m.end():]
    return b


def update_transform(b):
    b = sub1(NOTE + r'(?=\t+EventReference \w+ = default;)', b, '', 'UpdateTransform note')
    tu = one(r'\bturns = (\w+);', b, 'UpdateTransform turns')[1]
    m = one(r'float (?P<tot>\w+) = rotationDegrees / 360f;\n\t+\w+ = System\.Math\.Abs\((?P=tot)\);\n(?P<ind>\t+)int '
            r'(?P<v>\w+) = ' + LOAD_IDX, b, 'UpdateTransform spins T3')
    b = b[:m.start('ind')] + (f'{m["ind"]}int {m["v"]} = BitConverter.SingleToInt32Bits(({tu} == {m["tot"]}) ? 0.2f : '
                              f'0.05f); {TAG}: T3 0x{int(m["t3"]):X}[turns == total]\n') + b[m.end():]
    p = one(r'float (\w+) = threadPitch;\n\t+if \(\1 != 0f\)\n', b, 'UpdateTransform pitch')[1]
    m = one(r'(?P<ind>\t+)int (?P<v>\w+) = ' + LOAD_IDX + r'(?=\t+if \(' + re.escape(p) + r' == 0f\))', b,
            'UpdateTransform thread T3')
    b = b[:m.start()] + (f'{m["ind"]}int {m["v"]} = BitConverter.SingleToInt32Bits(({tu} == (({p} == 0f) ? 0f : '
                         f'(threadLength / {p}))) ? 0.2f : 0.05f); {TAG}: T3[turns == total]\n') + b[m.end():]
    return b


edit_method(r'public void Update\(\)', 'Update', update)
edit_method(r'\bvoid UpdateTransform\(bool playAudio = true\)', 'UpdateTransform', update_transform)
write(P, s)
print('236: QDMuzzleInteraction.ThreadedComponent thread step / dead-zone tables')
