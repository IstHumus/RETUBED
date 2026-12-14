"""ScopeMagnificationWheel.Update: the twist of the zoom ring moves the ring again (see port/REPAIRS.md #563). RUNTIME.

The variable scopes' zoom ring (Scope_VRZ_1_6x24mm, Scope_VRZ_6_36x56mm) is turned by the holding hand: each frame
the hand's twist about the ring's axis plus its orbit around the ring give a step (the recovered scalar code for both
is right). The step passes a 5 degree deadzone before it moves the ring, as the grenade cap's twist does
(HandGrenade.ThreadedCap.Update, scalar there):

    target    = clamp(posNrm - sign(step) * dz, -dz, 1 + dz)          dz = 5 / |rotation|
    rest      = MoveTowards(step, 0, |deadzoneCenter - target|)        what is left of the step past the deadzone
    center    = MoveTowards(deadzoneCenter, target, |step|) + rest
    posNrm    = clamp01(posNrm + rest);  deadzoneCenter = clamp(center, -5, 6)

The two MoveTowards run side by side in one register pair (machine code, Update 0x4DBB698 in v200596; 0x4DB29B0 in
v200584): 0x4DBBBF4 `fsub v2.2s` = (target - center, 0 - step), 0x4DBBBFC `fcmge v4.2s, v2.2s, #0` (the signs, lifted
right), 0x4DBBC00 `facge v2.2s, v7.2s, v2.2s` = (|step| >= |target - center|, |center - target| >= |step|),
0x4DBBC08 `bif` (+-|step|, +-|center - target|), 0x4DBBC14 `bit v0.8b, v6.8b, v2.8b` takes (target, 0) where the
facge lanes are true, 0x4DBBC18 `mov s2, v0.s[1]` = rest, 0x4DBBC1C `faddp` = center + rest. Rewind could not lift
facge ("Vector: instruction not modelled (0x2E22ECE2)") and used the raw float bits of (target - center, -step) as
the select masks: rest became the bits of the fallback ANDed with the bits of -step, a number around 1e-37, so
posNrm never moved. The ring did not turn and the magnification stayed at the low end on PC, with nothing in the log.

Repaired: the two selects with the facge comparisons. Everything else in the method was compared with the machine
code (the hand axes through Transform.InverseTransformDirections, the twist term with 1/(4 pi) at 0x19B14B4, the orbit
term with pi at 0x19B17D8, 360 / |rotation|, the sign of rotation, -0.75, the clamps -dz / 1 + dz, 0 / 1, -5 / 6,
the ring's local rotation startRot * Euler(axis * posNrm * rotation), Magnification = curve(posNrm)) and is right.

Nothing is quoted from the recovered code: the two statements are found by their shape (a float select whose masks
are SingleToInt32Bits of locals, inside ScopeMagnificationWheel.Update), and the locals they need are read from the
declarations in front of them.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 563
P = 'Footlong/Footlong/ScopeMagnificationWheel.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: ScopeMagnificationWheel not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

W = r'[A-Za-z_]\w*'
F2I = r'BitConverter\.SingleToInt32Bits'
I2F = r'BitConverter\.Int32BitsToSingle'


def one(rx, what, text=None, flags=re.M):
    ms = list(re.finditer(rx, s if text is None else text, flags))
    if len(ms) != 1:
        raise SystemExit(f'{N}: {what}: expected one, found {len(ms)}')
    return ms[0]


# the gap note Rewind left for the facge it could not lift (the address differs per game build)
note = one(r'^[ \t]*__Rewind\.Note\("1 part\(s\) of this method were not recovered: lift: 0x[0-9A-F]+ Vector: '
           r'instruction not modelled \(0x2E22ECE2\)"\);[ \t]*\n', 'the facge gap note')

# center + (sign mask ? |step| : -|step|): the bif lane 0, lifted right; its fallback feeds the broken selects
v2 = one(rf'^(?P<i>[ \t]*)float (?P<fallback>{W}) = (?P<center>{W}) \+ {I2F}\(\({F2I}\((?P<abs>{W})\) & (?P<mask>{W})\) \| '
         rf'\({F2I}\((?P<neg>{W})\) & ~(?P=mask)\)\);[ \t]*\n', 'the deadzone center fallback')
# the next statement: `int <rest> = (int)(<one 64-bit select, masked by the float bits of two locals>);`
rest = re.compile(rf'(?P<i>[ \t]*)int (?P<rest>{W}) = \(int\)\((?P<body>[^\n]*)\);[ \t]*\n').match(s, v2.end())
if not rest:
    raise SystemExit(f'{N}: the step past the deadzone (int select) does not follow the center fallback')
masks = re.findall(rf'& ~\(\(uint\){F2I}\(({W})\) \| \(\(ulong\)\(uint\){F2I}\(({W})\) << 32\)\)', rest['body'])
if len(set(masks)) != 1:
    raise SystemExit(f'{N}: the step select is not masked by the bits of two locals ({masks})')
d19, d20 = masks[0]
# the next statement: `float <c> = Int32BitsToSingle((bits(fallback) & ~bits(d19)) | (bits(target) & bits(d19))) + Int32BitsToSingle(rest);`
cen = re.compile(rf'(?P<i>[ \t]*)float (?P<newc>{W}) = {I2F}\(\({F2I}\({v2["fallback"]}\) & ~{F2I}\({d19}\)\) \| '
                 rf'\({F2I}\((?P<target>{W})\) & {F2I}\({d19}\)\)\) \+ {I2F}\({rest["rest"]}\);[ \t]*\n').match(s, rest.end())
if not cen:
    raise SystemExit(f'{N}: the new deadzone center (float select) does not follow the step select')
before = s[:v2.start()]
center, target, absd = v2['center'], cen['target'], v2['abs']
# the locals the selects stand on: d19 = target - center, d20 = 0 - step, abs = |step|, |center - target|
one(rf'^[ \t]*float {d19} = {target} - {center};', 'target - center', before)
step = one(rf'^[ \t]*float {d20} = 0f - ({W});', '0 - step', before).group(1)
one(rf'^[ \t]*float {absd} = System\.Math\.Abs\({step}\);', '|step|', before)
dist = one(rf'^[ \t]*float ({W}) = System\.Math\.Abs\({center} - {target}\);', '|center - target|', before).group(1)
ind = rest['i']
new_rest = (f'{ind}int {rest["rest"]} = {F2I.replace(chr(92), "")}(({dist} >= {absd}) ? 0f : ({step} + ((0f <= {d20}) ? '
            f'{dist} : (0f - {dist})))); {TAG}: facge 0x2E22ECE2 lane 1, |center - target| >= |step| -> 0, '
            f'else MoveTowards(step, 0, |center - target|)\n')
new_cen = (f'{cen["i"]}float {cen["newc"]} = (({absd} >= System.Math.Abs({d19})) ? {target} : {v2["fallback"]}) + '
           f'{I2F.replace(chr(92), "")}({rest["rest"]}); {TAG}: facge lane 0, |step| >= |target - center| -> target, '
           f'else the center moved by |step| (MoveTowards); faddp adds the rest\n')
s = s[:note.start()] + s[note.end():v2.end()] + new_rest + new_cen + s[cen.end():]
write(P, s)
print(f'{N}: ScopeMagnificationWheel.Update deadzone selects (facge) repaired, gap note dropped')
