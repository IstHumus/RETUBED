"""LevelLayoutUtils.CivilianSpawner <Spawn>g__SpawnGroup|12_0: the placement-attempt counter advances on both paths. RUNTIME.

SpawnGroup places a group of civilian sosigs: up to 16 attempts, each re-centers the group on the average of its
nav-mesh-raycast positions. Machine code 0x4D8C76C, the attempt counter is w25:
  group non-empty  4d8ca94  add w25, w25, #1 ; 4d8ca98 cmp w25, #0x10 ; b.ne next attempt
  group empty      4d8caa8  add w25, w25, #1 ; 4d8caac cmp w25, #0x10 ; b.eq exit (0x4D8CD44)
Rewind declared `int num = 0` and assigned `num = num12 + 1` on the non-empty path only; the empty path tested
`num12 + 1 == 16` but carried `num12 = num` (the stale value) into the next attempt, so with a group size of 0
(groupSizeMin = 0 and Range(min, max + 1) returning 0) the loop never reached 16 and level generation hung. Fix: the
same increment on that path (one-path assignment, #491 class).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 508
TAG = f'// REPAIRED (port/REPAIRS.md #{N}): add w25, w25, #1 @0x4D8CAA8 (empty-group path)'
REL = 'Footlong/Footlong/LevelLayoutUtils.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
OLD = (_anchor('A1:2748:8:0:99:3c69c35d041e5017:ca219172bfae3691c7fb2d19:b058195d65c059233c52abfa'))  # anchor: 8 line(s) of LevelLayoutUtils.cs, CG__c__DisplayClass12_1.CG_Spawn_g__SpawnGroup_12_0
NEW = ('\t\t\t\t\telse\n\t\t\t\t\t{\n'
       f'\t\t\t\t\t\tnum = num12 + 1; {TAG}\n'
       '\t\t\t\t\t\tif (num == 16)\n'
       '\t\t\t\t\t\t{\n\t\t\t\t\t\t\tbreak;\n\t\t\t\t\t\t}\n'
       '\t\t\t\t\t\tnum36 = x2 / num8;\n')
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, OLD))}')
write(REL, s.replace(_resolve(s, OLD), NEW))
print(f'{N}: CivilianSpawner.SpawnGroup advances its attempt counter on the empty-group path')
