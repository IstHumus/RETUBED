"""BoltActionFirearm.TryLoad: hand-loading a round into an open bolt's breech (see port/REPAIRS.md #243). RUNTIME.

0x4E2FB64, manualLoadType == Breech (1) and boltAction.FullyOpen (0x4E2FD50..0x4E2FECC). x22 = the chosen breech
(starts null), s11 = float.MaxValue, w23 = i over this.boltAction.breeches (re-read each step):
  - if breeches[i].CanHoldRound(round):
      roundTransform == null (Object.op_Equality) -> x22 = breeches[i]  (no break: the last eligible breech wins)
      else d = (roundTransform.position - breeches[i].breechTransform (+0x30).position).sqrMagnitude;
           if d < s11 (`b.pl` skips when not less) -> s11 = d, x22 = breeches[i]
  - after the loop: x22 != null (cbz, a plain class) -> x22.LoadRound(round, [x22+0x28] == 0) - ejectorType == Fixed
    (`ldr w8, [x22, #0x28]; cset w2, eq`; BoltActionBreech +0x28 is ejectorType) -> return true.
Rewind kept the breech as a `ref breeches[i - 4]` (the array header read as an index) and a load of +32 from it, and the
call as a reference from that number plus an opaque load - TryLoad threw whenever a round was pushed into a
breech-loaded bolt action (single-shot / top-loaded bolt guns loaded one round at a time). Repaired: the branch as
above. The chamber branch (manualLoadType == Chamber) was checked and is right.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = 'Footlong/Footlong/BoltActionFirearm.cs'
if not os.path.exists(path(P)):
    print('243: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #243)'
if TAG in s:
    print('243: already applied'); sys.exit(0)

start = _anchor('A1:687:6:0:116:4c2d9f9f36dabfc4:9fe0775e91b4bc9c0b03a0cd:a910d9798f754cccc9aab437')  # anchor: 6 line(s) of BoltActionFirearm.cs, SavedState.TryLoad
end = '''					if (num9 != 0L)
					{
						__Rewind.Reference<BoltAction.BoltActionBreech>(num9).LoadRound(round, __Rewind.Opaque<int>("__load4((m10 + 40L))") == 0);
						goto IL_0363;
					}
				}
'''
if s.count(_resolve(s, start)) != 1 or s.count(end) != 1: raise SystemExit(f'243: breech branch x{s.count(_resolve(s, start))}/{s.count(end)}')
i = s.index(_resolve(s, start)); j = s.index(end, i) + len(end)
s = s[:i] + f'''				else
				{{
					BoltAction.BoltActionBreech breech = null; {TAG}: x22
					float num8 = 3.4028235E+38f; {TAG}: s11
					for (int num10 = 0; num10 < this.boltAction.breeches.Length; num10++) {TAG}: breeches re-read each step
					{{
						if (!this.boltAction.breeches[num10].CanHoldRound(round))
						{{
							continue;
						}}
						if (roundTransform == null)
						{{
							breech = this.boltAction.breeches[num10]; {TAG}: no break, the last eligible breech wins
							continue;
						}}
						Vector3 position3 = roundTransform.position;
						Vector3 position4 = this.boltAction.breeches[num10].BreechTransform.position;
						float num12 = position3.x - position4.x;
						float num13 = position3.y - position4.y;
						float num14 = position3.z - position4.z;
						float num15 = num14 * num14 + (num12 * num12 + num13 * num13);
						if (num15 < num8)
						{{
							num8 = num15;
							breech = this.boltAction.breeches[num10]; {TAG}
						}}
					}}
					if (breech != null)
					{{
						breech.LoadRound(round, breech.ejectorType == BoltAction.BoltActionBreech.EjectorType.Fixed); {TAG}: [x22+0x28] == 0
						goto IL_0363;
					}}
				}}
''' + s[j:]
s = s.replace(_resolve(s, _anchor('A1:617:3:0:268:e1be72116f3d3976:e22ea8d98192d90725324467:6c2ce0d3c116d3ca41b91048')), '''			if (this.manualLoadType != ManualLoadType.None && this.boltAction.FullyOpen)
''')  # anchor: 3 line(s) of BoltActionFirearm.cs, SavedState.TryLoad
write(P, s)
print('243: BoltActionFirearm.TryLoad breech branch')
