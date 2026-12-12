"""GridLevelGenerator.FixHallTransitions: the cell written back is the cell read, not its neighbor (see port/REPAIRS.md
#226). RUNTIME. After 106.

Called for every layer between CreateHallChunks and PopulateHallTiles (GenerateAsync, "Populating hall tiles"). For each
grid cell it clears a connection bit (N 0x80, E 0x40, S 0x20, W 0x10) whose neighbor has a different hall tileset and
sets the matching transition bit (8 / 4 / 2 / 1), then writes the cell back. Machine code (0x4F7EEF8): the cell is read
into the stack buffer [sp+8..+0x20] (0x4F7F014: Grid<Cell>.ReadCell(x, y)); its first 8 bytes (GridValue `value` +
padding) and its tileset go to x25 / x24, its edges to w28; each neighbor is read into the same buffer (0x4F7F050 /
0x4F7F088 / 0x4F7F0C4 / 0x4F7F100) and only its tileset is used (DoHallsMatch(neighbor.hallTileset, tileset),
0x4F7F19C); at the end `stp x25, x24, [sp, #8]; strb w28, [sp, #0x18]` rebuilds the ORIGINAL cell with the new edges and
WriteCell(x, y, cell, expand: true) (0x4F7F15C) stores it.
Rewind reused one local for the cell and the neighbors (#106 dropped the two stores that restored it as "dead"), so the
cell written back carried the GridValue of the last neighbor read (W, else S, else E, else N - only neighbors on a set
connection bit are read). A hall cell whose last-read neighbor is not a Hallway cell (a room's entrance / a hall-insert
room) was turned into that GridValue: PopulateHallTiles then skipped it (value != Hallway), so no floor, walls or
colliders were built there - a black void the player falls through. A chunk made only of such cells logs "Creating hall
chunk with no mesh data!" (HallChunk.Create), which most port Facility runs that reach the hall pass log (0-13 times,
e.g. 13 in boot_w2a_habs.log, 10 in port/unity_test_kit_out_full/boot_play_1207_170307.log); hall cells in chunks that
also hold good cells go missing without any message. Re-lifted as compiled.
The method is found by its signature, the #106 shape by #106's own two markers, the local function DoHallsMatch by its
compiler name with any ordinal (FixHallTransitions is unchanged in v200596).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method, _block_end

P = os.path.join('Footlong', 'Footlong', 'PCG', 'GridLevelGenerator.cs')
if not os.path.exists(path(P)):
    print('226: GridLevelGenerator not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #226)'
if TAG in s:
    print('226: already applied'); sys.exit(0)
SIG = r'private static void FixHallTransitions\(GeneratedLevel\.Layer layer\)'
ms = list(re.finditer(SIG, s))
if len(ms) != 1: raise SystemExit(f'226: FixHallTransitions x{len(ms)}')
body = s[ms[0].start():_block_end(s, s.index('{', ms[0].end()))]
if body.count('// (dead store of an unrecovered value dropped) // REPAIRED (port/REPAIRS.md #106)') != 2:
    raise SystemExit('226: FixHallTransitions not in the expected (#106) shape')
names = set(re.findall(r'\bCG_FixHallTransitions_g__DoHallsMatch_\d+_\d+\b', body))
if len(names) != 1: raise SystemExit(f'226: DoHallsMatch local function: {sorted(names)}')
MATCH = names.pop()
s = replace_method(s, SIG, f'''		private static void FixHallTransitions(GeneratedLevel.Layer layer)
		{{
			{TAG}: re-lifted (0x4F7EEF8) - neighbors are read into their own local, the cell itself is written back
			for (int x = layer.grid.min.x; layer.grid.max.x >= x; x++)
			{{
				for (int y = layer.grid.min.y; layer.grid.max.y >= y; y++)
				{{
					Cell cell = layer.grid.ReadCell(x, y);
					HallwayTileset hallTileset = cell.hallTileset;
					byte edges = cell.edges;
					if ((edges & 0x80) != 0 && !{MATCH}(layer.grid.ReadCell(x, y + 1).hallTileset, hallTileset))
					{{
						edges = (byte)((edges & 0x7F) | 8);
					}}
					if ((edges & 0x40) != 0 && !{MATCH}(layer.grid.ReadCell(x + 1, y).hallTileset, hallTileset))
					{{
						edges = (byte)((edges & 0xBB) | 4);
					}}
					if ((edges & 0x20) != 0 && !{MATCH}(layer.grid.ReadCell(x, y - 1).hallTileset, hallTileset))
					{{
						edges = (byte)((edges & 0xDD) | 2);
					}}
					if ((edges & 0x10) != 0 && !{MATCH}(layer.grid.ReadCell(x - 1, y).hallTileset, hallTileset))
					{{
						edges = (byte)((edges & 0xEE) | 1);
					}}
					cell.edges = edges;
					layer.grid.WriteCell(x, y, cell);
				}}
			}}
		}}
''')
write(P, s)
print('226: GridLevelGenerator.FixHallTransitions (writes back the cell, not the last neighbor)')
