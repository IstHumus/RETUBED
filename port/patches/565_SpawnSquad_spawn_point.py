"""LevelLayoutUtils.SpawnSquad: a patrol squad spawns on one point of its patrol route (see port/REPAIRS.md #565). RUNTIME.

SpawnSquad (the Facility's patrolling squad: LevelLayoutCreatorLinear2Layer's boss squad, Squad_Boss_Warehouse on
FLevel_Bunker3_Warehouses) builds the squad's route from the points GetPatrolRouteThroughRooms found (each one sampled
on the nav mesh and checked to be connected to the others by NavMesh.CalculatePath), creates the squad, and spawns the
leader, the followers, and the bots at JitteredSpawnPos: the squad's spawn point plus a whole-meter jitter of -2..1 in
x and z. The machine code picks the spawn point once (v200596 SpawnSquad 0x4D8B484; v200584 0x4D82794):

    bl   CreatePatrolRoute                           0x4D8B614  (v200584 0x4D82924)
    blr  System.Random.Next(0, points.Length)        0x4D8B64C  (v200584 0x4D8295C)   one call
    smaddl x8, w0, #12, points                       0x4D8B664                        element = points[that index]
    ldr  d0, [x8, #0x20] / ldr s1, [x8, #0x28]       0x4D8B670 / 0x4D8B674 (v200584 0x4D82980 / 0x4D82984)
    str  d0, [sp, #0x70] / str s1, [sp, #0x78]       the whole Vector3 into the closure's spawnPos (+0x0)
    bl   AIManager.CreateSquad                       0x4D8B69C

Rewind wrote the 12-byte element copy as three component reads and repeated the index expression, call included, in
each: three calls to Random.Next, so the spawn point took its x, y, and z from three different route points (a place in
none of the rooms the route goes through: in a wall, the void between rooms, or a nav mesh island the route is not
connected to), and every later draw of the squad's DeterministicRandom (the jitter, the seeds of every member) was
shifted by two. A squad that spawns away from its route cannot reach the route: the leader waits for followers that
cannot follow, and the squad stands where it spawned until a threat moves it.

Repaired: one index from the same Random, the whole point copied into the spawn point. Nothing else in SpawnSquad was
found to differ from the machine code (the leader / follower / bot loops, AddToSquad leader true / false, the bots'
follow target and distance * Range(0.5, 1.5)); JitteredSpawnPos (0x4D8BDD8: Next(-2, 2) for x then z, y + 0) and
AddPatrolBehavior (0x4D8BE68) match it.

Nothing is quoted from the recovered code: the statements are found by their shape (component reads of one array
element whose index is a Random.Next over the array's length, stored into one Vector3 field of the closure, all three
components, one of them through a temporary), and the replacement is built from the names they use.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 565
P = 'Footlong/Footlong/LevelLayoutUtils.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: LevelLayoutUtils not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

W = r'[A-Za-z_]\w*'
ms = list(re.finditer(r'public static void SpawnSquad\(\w+ \w+, \w+ \w+, Vector3\[\] (?P<pts>\w+), int \w+\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: LevelLayoutUtils.SpawnSquad x{len(ms)}')
pts = ms[0]['pts']
a = ms[0].end() - 1
b = _block_end(s, a)
body = s[a:b]

# ARR[RND.Next(0, ARR.Length)].c  - a component read of a random element of the route points
ELEM = rf'{re.escape(pts)}\[(?P<rnd>{W})\.Next\(0, {re.escape(pts)}\.Length\)\]\.(?P<c>[xyz])'
temp_rx = re.compile(rf'^(?P<i>[ \t]*)float (?P<t>{W}) = {ELEM};[ \t]*\n', re.M)
store_rx = re.compile(rf'^[ \t]*(?P<dst>{W}\.{W})\.(?P<d>[xyz]) = {ELEM};[ \t]*\n', re.M)
temps = list(temp_rx.finditer(body))
stores = list(store_rx.finditer(body))
if len(temps) != 1 or len(stores) != 2:
    raise SystemExit(f'{N}: expected one temporary and two stores of a random route point component, '
                     f'found {len(temps)} and {len(stores)}')
t = temps[0]
dst = {m['dst'] for m in stores}
rnd = {m['rnd'] for m in stores} | {t['rnd']}
if len(dst) != 1 or len(rnd) != 1:
    raise SystemExit(f'{N}: the reads do not go to one Vector3 field from one Random ({dst}, {rnd})')
dst, rnd = dst.pop(), rnd.pop()
comps = {m['d'] for m in stores} | {t['c']}
if comps != {'x', 'y', 'z'} or any(m['d'] != m['c'] for m in stores):
    raise SystemExit(f'{N}: the components read and stored do not pair up x/y/z ({comps})')
# the temporary's own store, right after the two others
last = re.compile(rf'^[ \t]*{re.escape(dst)}\.{t["c"]} = {re.escape(t["t"])};[ \t]*\n', re.M).search(body, stores[-1].end())
if not last or body[stores[-1].end():last.start()].strip():
    raise SystemExit(f'{N}: no store of the temporary right after the component stores')
start, end = t.start(), last.end()
if not (start < stores[0].start() < stores[1].start() < end) or re.search(rf'(?<![\w.]){re.escape(t["t"])}\b', body[end:]):
    raise SystemExit(f'{N}: the four statements are not one run, or the temporary is used again')
idx = 'spawnPointIndex'
if re.search(rf'(?<![\w.]){idx}\b', body):
    raise SystemExit(f'{N}: {idx} already used')
i = t['i']
new = (f'{i}int {idx} = {rnd}.Next(0, {pts}.Length); {TAG}: one route point, one Next (0x4D8B64C), the whole Vector3 (0x4D8B670)\n'
       f'{i}{dst} = {pts}[{idx}];\n')
body = body[:start] + new + body[end:]
s = s[:a] + body + s[b:]
write(P, s)
print(f'{N}: LevelLayoutUtils.SpawnSquad spawns the squad on one point of its route (one Random.Next, the whole point)')
