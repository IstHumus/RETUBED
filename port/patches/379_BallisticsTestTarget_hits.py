"""BallisticsTestTarget: IGetHit.OnHit / OnExit pass each projectile event (see port/REPAIRS.md #379). RUNTIME (the
shipped content has BallisticsTestTarget: _analysis/asset_spike/all_monoscripts.json).

Both walk hit.Hits from the last event to the first: the byte offset starts at (Length - 1) * 0x78 and drops by 0x78
until it has done offset 0, and each step copies the 0x78-byte ProjectileEvent at Hits.m_Buffer + offset into the
frame for ProcessHit / ProcessExit. Rewind left the copy as `__Rewind.Effect("__Memcpy(__frame(), (*hit.Hits.m_Buffer
+ m0), 120L)")`, so every bullet that hit a test target threw (or, skipped, processed a default event). The copy is
hit.Hits[offset / 0x78], as #212 / #216 write the same 0x78-byte copies.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 379
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/BallisticsTestTarget.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = '__Rewind.Effect("__Memcpy(__frame(), (*hit.Hits.m_Buffer + m0), 120L)");'
if s.count(OLD) != 2: raise SystemExit(f'{N}: expected the two event copies')
s = s.replace(OLD, f'hit2 = hit.Hits[(int)(num2 / 120uL)]; {TAG}: memcpy(frame, Hits.m_Buffer + offset, 0x78)')
write(P, s)
print(f'{N}: BallisticsTestTarget OnHit / OnExit copy each event')
