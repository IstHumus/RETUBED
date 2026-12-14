"""Challenge.StartGroup: each spawned challenge target takes its definition's score type, hit type, multi-hit type and
score target (see port/REPAIRS.md #564). RUNTIME.

StartGroup spawns the targets of a challenge group: one ConfigurableRespawningBullseye per BullseyeDefinition of the
group (`Bullseyes`) and of each of its sets (`BullseyeSets[].BullseyeDefinitions`), placed at the bay, scaled, logged,
its OnHitAction joined to Challenge.OnBullseyeHit, UpdateRenderer, its MoveBehaviors copied. Between the log line and
the OnHitAction the machine code copies the definition's four target settings into the new target with one NEON store
(v200596 StartGroup 0x4C14250; v200584 0x4C0E530):

    ldur q0, [def, #0x38]                      scoreType 0x38, hitType 0x3C, multiHitType 0x40, scoreTarget 0x44
    ext  v1.16b, v0.16b, v0.16b, #8
    st2  {v0.2s, v1.2s}, [target + 0x38]       target: scoreType 0x38, multiHitType 0x3C, hitType 0x40, scoreTarget 0x44

(0x4C14780 / 0x4C14784 for the group's own targets, 0x4C14C60 / 0x4C14C64 for the sets' targets; 0x4C0EA64 /
0x4C0EF44 in v200584.) st2 interleaves the two halves, which is the swap of hitType and multiHitType between the two
classes' field orders: a plain field-by-field copy. Rewind could not lift st2 ("Vector: instruction not modelled
(0x0C008900)") and left the copy out, so every target kept the prefab's values (BullsEye_Configurable: Shoot, Single,
Centroid, 0). In the content all 99 targets of the 11 range challenges that have targets match the prefab except the four no-shoot
targets of rollingblockaccuracy: on PC they were drawn and scored as ordinary targets (UpdateRenderer picks the
material from scoreType, ConfigurableRespawningBullseye.OnHit negates the score of a no-shoot target, which fails the
challenge, and OnBullseyeHit waits for every target that is not no-shoot), so the group only ended once they were shot
too and shooting them never failed the challenge.

Repaired: the four assignments, from the same definition the method reads MoveBehaviors from, before the OnHitAction
is read (where the store is). The gap note goes (both of its parts are this store).

Nothing is quoted from the recovered code: the two places are found by their shape (a ConfigurableRespawningBullseye
made with Object.Instantiate, its OnHitAction read, and the definition whose MoveBehaviors are copied to it after).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 564
P = 'Footlong/Challenge.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: Challenge not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

W = r'[A-Za-z_]\w*'
ms = list(re.finditer(r'private void StartGroup\(int \w+\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: Challenge.StartGroup x{len(ms)}')
a = ms[0].end() - 1
b = _block_end(s, a)
body = s[a:b]

notes = list(re.finditer(r'^[ \t]*__Rewind\.Note\("2 part\(s\) of this method were not recovered: lift: 0x[0-9A-F]+ Vector: '
                         r'instruction not modelled \(0x0C008900\); lift: 0x[0-9A-F]+ Vector: instruction not modelled '
                         r'\(0x0C008900\)"\);[ \t]*\n', body, re.M))
if len(notes) != 1:
    raise SystemExit(f'{N}: the st2 gap note x{len(notes)}')

reads = list(re.finditer(rf'^(?P<i>[ \t]*)Action<float, Vector3> {W} = (?P<t>{W})\.OnHitAction;[ \t]*\n', body, re.M))
if len(reads) != 2:
    raise SystemExit(f'{N}: expected the OnHitAction read of two spawned targets, found {len(reads)}')
edits = []
for r in reads:
    t = r['t']
    if not re.search(rf'ConfigurableRespawningBullseye {t} = UnityEngine\.Object\.Instantiate\(', body[:r.start()]):
        raise SystemExit(f'{N}: {t} is not a ConfigurableRespawningBullseye made by Instantiate')
    mb = re.compile(rf'TargetMovement\.MoveBehavior\[\] {W} = (?P<d>{W})\.MoveBehaviors\.ToArray\(\);').search(body, r.end())
    if not mb or body[r.end():mb.start()].count('.OnHitAction;') or re.search(r'\bwhile \(|\bforeach \(', body[r.end():mb.start()]):
        raise SystemExit(f'{N}: no definition whose MoveBehaviors are copied right after the OnHitAction read of {t}')
    d = mb['d']
    i = r['i']
    edits.append((r.start(), f'{i}{t}.scoreType = {d}.scoreType; {TAG}: st2 0x0C008900 - the definition\'s target settings\n'
                             f'{i}{t}.hitType = {d}.hitType;\n'
                             f'{i}{t}.multiHitType = {d}.multiHitType;\n'
                             f'{i}{t}.scoreTarget = {d}.scoreTarget;\n'))
for pos, text in sorted(edits, reverse=True):
    body = body[:pos] + text + body[pos:]
n = notes[0]
body = body[:n.start()] + body[n.end():]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: Challenge.StartGroup copies the target settings into both kinds of spawned target, gap note dropped')
