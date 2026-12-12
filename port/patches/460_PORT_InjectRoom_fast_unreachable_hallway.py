"""PORT, default OFF: LevelLayoutUtils.InjectRoom skips its A* when the hallway provably cannot exist. RUNTIME.

NOT recovered code, and NOT a repair: the recovered InjectRoom is the game's (checked instruction by instruction against
0x4D7B0D4, see _analysis/work/levelgen2/NOTES.md). This adds a result-identical shortcut that a switch turns on.

What the game does (Quest and port alike). LevelLayoutModifierTrappedNPC.ModifyLayout (Bunker1 UpperReach /
InfectedReach: StarterMeat, probability 1.0, while flag FoundMerchant_0_StarterMeat == 1; Bunker2/3/5 with lower
probabilities) calls TryPlaceSideRoom (64 tries) and, when that fails, InjectRoom (0x4D7B0D4): up to 1000 tries
(`add w21,w21,#1; cmp w21,#0x3e9; b.ge` -> `Failed to inject room {0}`, return null), each placing the room at a
radius 3 + 0.25 * try from a random hallway cell, walking it <= 128 steps toward the nearest hallway, stamping it,
and calling CreateHallway(grid, entrance, nearest hallway, hall, false, DefaultHallwayCost, 0.5) (bl 0x4D79D6C at
0x4D7B6B8); on failure RemoveRoomFootprint and the next try. DefaultHallwayCost.GetCost (0x4D8DF6C) is +inf for
Room and RoomBorder (`and w8,w8,#0xfe; cmp w8,#2; fcsel ... #0x7f800000`), and Pathfind fails when the path's summed
cost is infinite (0x4D7E9CC..0x4D7E9E0). In a layout whose hallways are walled in by rooms and their borders
(seed 733981073 on UpperReach; 66 of 100,000 seeds there) no try can succeed, and because every stamp grows the grid
(Grid.WriteCell expands, RemoveRoomFromGrid does not shrink), each failing A* (List.Contains + OrderBy per step)
gets slower: 1000 tries took 45 s in the offline harness and roughly 6 minutes in the PC player, with the main
thread blocked (the loading screen stalls). Then generation goes on without the NPC room.

The shortcut (PortLevelGen.FastInjectRoomHallwayCheck, default false; `-port-fast-inject-room` turns it on): before
each try's CreateHallway, a breadth-first search over the same 4 neighbors (VectorExtensions.AdjacentDirections),
the same bounds (Grid.CoordToID) and the same cost function decides whether a finite-cost path exists. The game's A*
never revisits a node and expands every finite-key node before any infinite one, so it returns true exactly when
such a path exists (start and end in bounds, start != end). When none exists the try logs the same
`Failed to create hallway from {start} to {end}` warning CreateHallway logs (0x4D7DC1C.. path) and fails, without
Pathfind; all other tries call CreateHallway as before. Same tries, same random numbers, same stamps and removals,
same grid growth, same log, same result - only the wait goes (45 s -> ~1 s in the harness).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 460
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/LevelLayoutUtils.cs'
NEW = 'Footlong/Footlong/PortCompat/PortLevelGen.cs'
if not os.path.exists(path(P)):
    print(f'{N}: no Footlong in the tree - nothing to do'); sys.exit(0)

SHIM = f'''// Port-added (port/REPAIRS.md #{N}) - NOT recovered code. PORT, default OFF.
// A result-identical shortcut for LevelLayoutUtils.InjectRoom's hallway tries: see port/patches/460_*.py.
using Footlong.PCG;
using System.Collections.Generic;
using UnityEngine;

namespace Footlong.PortCompat
{{
	public static class PortLevelGen
	{{
		// PORT switch, default ON (user decision 2026-12-08): identical result and log, without the game's minutes-long stall on a walled-in layout.
		// Off (the game's own timing): `-port-no-fast-inject-room` on the command line.
		public static bool FastInjectRoomHallwayCheck = !HasArg("-port-no-fast-inject-room");

		private static bool HasArg(string name)
		{{
			try
			{{
				foreach (string a in System.Environment.GetCommandLineArgs())
				{{
					if (a == name)
					{{
						return true;
					}}
				}}
			}}
			catch
			{{
			}}
			return false;
		}}

		// Whether LevelLayoutUtils.Pathfind(grid, start, end, cost, straightness, useConnectivity: false) can return
		// true: a path of finite-cost cells through the same neighbors and bounds. (Pathfind's A* expands every
		// finite-key node before an infinite one and never re-parents, so it succeeds exactly when one exists.)
		// Call only with start != end and both coordinates in the grid's bounds.
		public static bool FiniteCostPathExists(Grid<Cell> grid, Vector2Int start, Vector2Int end, LevelLayoutUtils.IPathfindCost cost)
		{{
			if (float.IsPositiveInfinity(cost.GetCost(start)) || float.IsPositiveInfinity(cost.GetCost(end)))
			{{
				return false;
			}}
			int n = grid.size.y * grid.size.x;
			int startId = grid.CoordToID(start);
			int endId = grid.CoordToID(end);
			if (startId < 0 || startId >= n || endId < 0 || endId >= n)
			{{
				return true;
			}}
			bool[] seen = new bool[n];
			Queue<Vector2Int> queue = new Queue<Vector2Int>();
			seen[startId] = true;
			queue.Enqueue(start);
			Vector2Int[] dirs = VectorExtensions.AdjacentDirections;
			while (queue.Count > 0)
			{{
				Vector2Int c = queue.Dequeue();
				for (int i = 0; i < dirs.Length; i++)
				{{
					Vector2Int next = new Vector2Int(c.x + dirs[i].x, c.y + dirs[i].y);
					int id = grid.CoordToID(next);
					if (id < 0 || id >= n || seen[id])
					{{
						continue;
					}}
					seen[id] = true;
					if (float.IsPositiveInfinity(cost.GetCost(next)))
					{{
						continue;
					}}
					if (id == endId)
					{{
						return true;
					}}
					queue.Enqueue(next);
				}}
			}}
			return false;
		}}
	}}
}}
'''

OLD = _anchor('A1:4938:6:0:213:6e6abbc2d34d596c:c6ac6a678099aa13f2a92116:d3d15dcf6a6cdccebe17a694')  # anchor: 6 line(s) of LevelLayoutUtils.cs, CG_RelaxGraph_d__50.InjectRoom
NEW_CALL = f'''						DefaultHallwayCost costFunction = new DefaultHallwayCost(grid3);
						if (global::Footlong.PortCompat.PortLevelGen.FastInjectRoomHallwayCheck && entranceCoord != nearestCoord && grid2.IsCoordInBounds(entranceCoord) && grid2.IsCoordInBounds(nearestCoord) && !global::Footlong.PortCompat.PortLevelGen.FiniteCostPathExists(grid2, entranceCoord, nearestCoord, costFunction)) {TAG}: PORT, default off - no finite-cost path, so CreateHallway would fail
						{{ {TAG}
							object arg = entranceCoord; {TAG}
							Debug.LogWarning($"Failed to create hallway from {{arg}} to {{nearestCoord}}"); {TAG}: CreateHallway's own warning
						}} {TAG}
						else if (CreateHallway(grid2, entranceCoord, nearestCoord, hall, overwriteTileset: false, costFunction, 0.5f)) {TAG}: else
						{{
							break;
						}}
'''

s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: InjectRoom already patched')
else:
    if s.count(_resolve(s, OLD)) != 1:
        raise SystemExit(f'{N}: InjectRoom CreateHallway anchor x{s.count(_resolve(s, OLD))}')
    write(P, s.replace(_resolve(s, OLD), NEW_CALL))
    print(f'{N}: InjectRoom: fast unreachable-hallway check (default off)')

cur = open(path(NEW), encoding='utf-8').read() if os.path.exists(path(NEW)) else None
if cur != SHIM:
    os.makedirs(os.path.dirname(path(NEW)), exist_ok=True)
    with open(path(NEW), 'w', encoding='utf-8', newline='') as f:
        f.write(SHIM)
    print(f'{N}: wrote {NEW}')
else:
    print(f'{N}: {NEW} already current')
