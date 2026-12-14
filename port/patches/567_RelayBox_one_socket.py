"""RelayBox.PopulateRelaysIE: each relay the box starts with goes into one socket (see port/REPAIRS.md #567). RUNTIME.

A relay box (the Facility's power relay puzzle; fixcontrolbox.AllRelayBoxesReady waits for every box) starts with
RelaysOnStart relays already plugged in: until the box is ready or that many are spawned, the coroutine picks a socket
at random, and if that socket is free it spawns the relay item at the socket's position and rotation, turns its gravity
off, parents it to the socket, and waits 0.1 s. The machine code (the iterator's MoveNext, 0x4CEB850 in v200596) draws
the socket once:

    bl   UnityEngine.Random.Range(0, sockets.Length)   0x4CEB904   w21 = index (the only Range call)
    ldr  x0, [sockets + 0x20 + index * 8]               0x4CEB928   -> DetachablePlugSocket.IsReady   (busy: loop again)
    same element                                        0x4CEB954 / 0x4CEB98C   transform.position, transform.rotation
    same element                                        0x4CEBA50   transform for Transform.set_parent

Rewind kept the first call as a statement whose value it dropped and wrote the element read in each of the four uses
with its own Random.Range: the free-socket test, the position, the rotation, and the parent were four different random
sockets. A relay was spawned at one socket's position with another's rotation, under a third socket, after testing a
fourth; it was not plugged into the socket it sat in front of, so the box's IsReady (every socket ready) was not what the
original reaches, and the loop went on spawning relays up to RelaysOnStart into sockets that were already taken.

Repaired: one index from the first Random.Range, used by all four reads. UnityEngine.Random is the global generator, so
the level's own deterministic randomness is not affected either way.

Nothing is quoted from the recovered code: the dropped Random.Range statement over the sockets array and the element
reads with their own Random.Range over the same array are found by their shape inside PopulateRelaysIE.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 567
P = 'Footlong/Footlong/RelayBox.cs'
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
if not os.path.exists(path(P)):
    print(f'{N}: RelayBox not in this tree - skipped'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

ms = list(re.finditer(r'public IEnumerator PopulateRelaysIE\(\)\s*\{', s))
if len(ms) != 1:
    raise SystemExit(f'{N}: RelayBox.PopulateRelaysIE x{len(ms)}')
a = ms[0].end() - 1
b = _block_end(s, a)
body = s[a:b]

drop = list(re.finditer(r'^(?P<i>[ \t]*)(?P<rng>(?:UnityEngine\.)?Random\.Range)\(0, (?P<arr>\w+)\.Length\);[ \t]*\n', body, re.M))
if len(drop) != 1:
    raise SystemExit(f'{N}: expected one Random.Range statement whose value is dropped, found {len(drop)}')
d = drop[0]
arr = d['arr']
read_rx = re.compile(rf'{re.escape(arr)}\[{re.escape(d["rng"])}\(0, {re.escape(arr)}\.Length\)\]')
uses = list(read_rx.finditer(body, d.end()))
if len(uses) != 4:
    raise SystemExit(f'{N}: expected four element reads with their own Random.Range (free test, position, rotation, '
                     f'parent), found {len(uses)}')
idx = 'socketIndex'
if re.search(rf'(?<![\w.]){idx}\b', body):
    raise SystemExit(f'{N}: {idx} already used')
new_body = body[:d.start()] + f'{d["i"]}int {idx} = {d["rng"]}(0, {arr}.Length); {TAG}: one socket (Range 0x4CEB904) for the test, the pose, and the parent\n' + \
    read_rx.sub(f'{arr}[{idx}]', body[d.end():])
s = s[:a] + new_body + s[b:]
write(P, s)
print(f'{N}: RelayBox.PopulateRelaysIE uses one random socket per relay (test, position, rotation, parent)')
