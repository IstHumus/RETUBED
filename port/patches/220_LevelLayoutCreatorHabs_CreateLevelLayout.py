"""LevelLayoutCreatorHabs.CreateLevelLayout: the Habs level's layout (see port/REPAIRS.md #220). RUNTIME. After 069, 107.

Used by FLevel_Bunker4_Habs (campaign level 4, daily pool). Three layers (0, -layerSpacing, -2 * layerSpacing): start
room, a vertical connector, start-branch habs, a hub with two side habs, two more connectors, the end habs and the end
room; then depenetrate / compress / finalize, twelve halls, a Perlin mix of the lower tileset into the middle layer,
supply rooms and bathrooms. The kit probe (-porttest-layouts) failed every seed with InvalidCastException, thrown
synchronously out of CreateLevelLayout. Two defects, neither marked by a placeholder:
* eleven of the twelve CreateHall calls passed `(HallwayTileset)(object)levelLayoutCreatorHabs.hallTilesetUpper /
  Lower`: the ExternalReference<HallwayTileset> struct boxed into object and cast to the class - an InvalidCastException
  at the first such hall (Rewind: "which instantiation of ExternalReference`1.op_Implicit is called was not recovered",
  so it kept the value untyped). The machine code (MoveNext 0x4F9C670) copies the 32-byte field to the stack
  (`add x8, x28, #0x118|#0x138; ldp q0, q1, [x8]`), calls op_Implicit (0x65C62D8) and passes the result as the
  tileset (x4) of <>c__DisplayClass35_0.<CreateLevelLayout>g__CreateHall|1 (0x4F9C05C). Each call was checked
  (layer, roomA, roomB, field) and Rewind's choice of field is right every time:
    0x4F9E18C layer0 start -> verticalRoom0 Upper (+0x118)   0x4F9E88C layer0 verticalRoom0 -> startBranch[b] Upper
    0x4F9E91C layer1 verticalRoom0 -> hub Upper               0x4F9E994 layer1 hub -> sideHabA Upper
    0x4F9EA0C layer1 hub -> sideHabB Upper                    0x4F9EA84 layer1 hub -> verticalRoom1Center Upper
    0x4F9EAFC layer1 sideHabB -> verticalRoom1Side Upper      0x4F9EB70 layer2 verticalRoom1Side -> Center Lower (+0x138)
    0x4F9EC08 layer2 Center -> endHab[0] Lower                0x4F9EE38 layer2 Center -> end room Lower (no end habs)
    0x4F9F0B4 layer2 endHab[b-1] -> endHab[b] Lower           0x4F9F15C layer2 endHab[^1] -> end room Lower
  Fix: `(HallwayTileset)levelLayoutCreatorHabs.hallTilesetX` - the user-defined conversion, as compiled.
* the outer catch (Rewind: "the landing pads of one try region set up registers differently"): the pads (-> 0x4FA0000)
  set state -2, null <>8__1 (+0x38), <layer0>5__2 .. <endHabRooms>5__10 (+0x40 .. +0x80) and <hallCoords>5__12 (+0x90)
  - the same fields the SetResult path nulls - and call the builder's SetException (0x708C108). Without it the
  exception escaped MoveNext (the probe saw it "synchronously") instead of completing the Awaitable<LevelLayout>.
Also checked against the machine code: the vertical connector local function (0x4F9BDB0: FindGoodVerticalPosForRoom
over {layer.verticalPosition, layer.verticalPosition - layerSpacing}), the middle-layer tileset mix (0x4F9F340..: Perlin
at (cellSize * x / wavelength, cellSize * y / wavelength + Range(-1000, 1000)), > 0.5 -> hallTilesetLower (+0x138)),
the end-hab loop, the values carried across awaits (all fields, <b>5__13 included).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'PCG', 'LevelLayoutCreatorHabs.cs')
if not os.path.exists(path(P.replace(_resolve(P, os.sep), '/'))):
    print('220: LevelLayoutCreatorHabs not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #220)'
if _resolve(s, TAG) in s:
    print('220: already applied'); sys.exit(0)

# 1. the boxed tileset casts
pat = re.compile(r'^([^\n]*)\(HallwayTileset\)\(object\)levelLayoutCreatorHabs\.(hallTilesetUpper|hallTilesetLower)([^\n]*)$', re.M)
n = len(pat.findall(s))
if n != 11: raise SystemExit(f'220: boxed tileset casts: {n}, expected 11')
s = pat.sub(lambda m: f'{m.group(1)}(HallwayTileset)levelLayoutCreatorHabs.{m.group(2)}{m.group(3)} {TAG}: op_Implicit, not a boxed cast', s)

# 2. the outer catch of the async lowering
d = s.find(_resolve(s, _anchor('A1:74:1:2:62:925851d1ac76a42e:925851d1ac76a42e833a300f:c9d902d324e77d9f5b9dd2ae')))  # anchor: 1 line(s) of LevelLayoutCreatorHabs.cs, CG_CreateLevelLayout_d__35
if d < 0: raise SystemExit('220: state machine not found')
end_sm = _block_end(s, s.index('{', d))
sw = s.find(_resolve(s, _anchor('A1:220:2:0:19:bd17a784fc0e3dce:da0063e76374cc4fd7c05e54:f67553ecdc2c098540bd0f6a')), d)  # anchor: 2 line(s) of GridLevelGenerator.cs, CG_ComputeHallLightProbesGPU_d__73.MoveNext
if sw < 0 or sw > end_sm: raise SystemExit('220: switch not found')
sw_end = _block_end(s, s.index('{', sw))
if not s.startswith('\n\t\t\t\tthrow new NullReferenceException();', sw_end): raise SystemExit('220: switch end not where expected')
body = s[sw:sw_end]
body = '\n'.join(('\t' + l) if l.strip() else l for l in body.split('\n'))
s = s[:sw] + f'''				try {TAG}: Roslyn's outer catch (landing pads -> 0x4FA0000)
				{{
{body}
				}}
				catch (Exception CG_ex)
				{{
					CG__1__state = -2;
					CG__8__1 = null;
					CG_layer0_5__2 = null;
					CG_layer2_5__3 = null;
					CG_verticalRoom0_5__4 = null;
					CG_startBranchRooms_5__5 = null;
					CG_sideHabRoomA_5__6 = null;
					CG_sideHabRoomB_5__7 = null;
					CG_verticalRoom1Center_5__8 = null;
					CG_verticalRoom1Side_5__9 = null;
					CG_endHabRooms_5__10 = null;
					CG_hallCoords_5__12 = null;
					CG__t__builder.SetException(CG_ex);
					return;
				}}''' + s[sw_end:]
write(P, s)
print('220: LevelLayoutCreatorHabs.CreateLevelLayout (11 tileset conversions, outer catch)')
