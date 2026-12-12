"""LevelLayoutCreatorStilts.CreateLevelLayout: the Stilts level's layout (see port/REPAIRS.md #200). RUNTIME.
After 108 (LevelLayoutUtils) and 103 (GenerateSafe).

Used by FLevel_Bunker5_Stilts (campaign level 5, also in the daily-run level pool; the level asset's [SerializeReference]
layout is a LevelLayoutCreatorStilts). Its state machine (MoveNext 0x4FB3C24, <CreateLevelLayout>d__35) had seven
placeholders on the path every Stilts layout takes, so the level never got past layout:
* the end room's vertical position (0x4FB54D8..0x4FB550C): this.layout (+0x1F0) .layers (+0x18), element
  Length - 1 (`add x9, -1<<32, len<<32; add x8, x8, x9 asr #29`, +0x20), .verticalPosition (+0x18) - the fourth
  argument (w2) of LevelLayoutUtils.CreateRoomPlan:
      endRoom = CreateRoomPlan(profile, pos, level, layout.layers[layout.layers.Length - 1].verticalPosition, 0)
* each stilt room's placement (0x4FB52BC..0x4FB52E4): the packed Vector2Int arithmetic Rewind printed as
  `__struct_bits(tN)` is position (+0x30) + (WorldPosToGridCoord(worldPos, cellSize) - entranceCoord): low half
  `sub w10, w0, w21; add w9, w10, w9`, high half the same on the masked upper words; stored back to +0x30:
      roomPlan.position += WorldPosToGridCoord(worldPos, cellSize) - GetEntranceCoord(entrances[0])
* the method's catch (Rewind: "exception handling not reconstructed: try region entered in several places"): the
  landing pads (0x4FB6EC8.. -> 0x4FB4740) catch System.Exception, set state -2, null <>8__1 (+0x38), <random>5__2
  (+0x40) and <hallCoords>5__6 (+0x58) and call the builder's SetException (0x708C108) - Roslyn's async lowering.
  Without it an exception escaped MoveNext instead of completing the Awaitable<LevelLayout>.
The rest of the state machine was checked against the machine code: every value carried across an await is a field
(<s>5__7, <intermediatePos>5__8, <nextRoom>5__9, <roomBufferSize>5__5, <lastDoorPos>5__3, ...), the layer set-up
(Layer(0), 9x9 grid at (-4, -4), debugDraw), the four progress reports (0, 0.625, 0.75, 1), DepenetrateRooms /
CompressRooms (bufferSize = roomPadding * 2 + 1), the hall pass, the supply-room pass and the lambda <>c__DisplayClass35_1
.<CreateLevelLayout>b__3 (ReadCell(c).value == Hallway) match.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = os.path.join('Footlong', 'Footlong', 'PCG', 'LevelLayoutCreatorStilts.cs')
if not os.path.exists(path(P.replace(os.sep, '/'))):
    print('200: LevelLayoutCreatorStilts not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #200)'
if TAG in s:
    print('200: already applied'); sys.exit(0)


def one(old, new, what):
    global s
    if s.count(old) != 1: raise SystemExit(f'200: {what}: {s.count(old)} matches')
    s = s.replace(old, new)


# 1. the end room's vertical position: the last layer's
one('''levelLayoutCreatorStilts.endRoom = LevelLayoutUtils.CreateRoomPlan(roomProfile, worldPosition3, level3, __Rewind.Opaque<int>("__load4((__load8(__address((__address(__reference_arithmetic((t505 + (((conv.u8(t505.Length) << 32) + -4294967296L) >> 29)))) + 32L))) + 24L))"), 0);''',
    f'''levelLayoutCreatorStilts.endRoom = LevelLayoutUtils.CreateRoomPlan(roomProfile, worldPosition3, level3, layers3[layers3.Length - 1].verticalPosition, 0); {TAG}: the last layer's verticalPosition''',
    'end room vertical position')

# 2. the stilt room moved so its first entrance sits on the planned door position
i = s.find(_resolve(s, _anchor('A1:823:1:6:90:8409954cd47a9c20:8409954cd47a9c202c1af638:7a920e17848e2c035741f735')))  # anchor: 1 line(s) of LevelLayoutCreatorStilts.cs, CG_CreateLevelLayout_d__35.MoveNext
if i < 0: raise SystemExit('200: stilt room position: not found')
ls = s.rfind('\n', 0, i) + 1
le = s.find('\n', i) + 1
nxt = s.find('\n', le) + 1
if s[le:nxt].strip() != 'roomPlan9.position = position2;': raise SystemExit('200: stilt room position: store not found')
ind = s[ls:i]
s = s[:ls] + f'{ind}roomPlan9.position = position + (vector2Int - entranceCoord); {TAG}: position += WorldPosToGridCoord(...) - entranceCoord\n' + s[nxt:]

# 3. the outer catch of the async lowering
d = s.find(_resolve(s, _anchor('A1:44:1:2:62:925851d1ac76a42e:925851d1ac76a42e833a300f:c9d902d324e77d9f5b9dd2ae')))  # anchor: 1 line(s) of LevelLayoutCreatorHabs.cs, CG_CreateLevelLayout_d__35
if d < 0: raise SystemExit('200: state machine not found')
sw = s.find(_resolve(s, _anchor('A1:212:2:0:26:b45326c6c0970179:039526f65d719b1183331d76:7865ce5f6f81c55b1a531538')), d)  # anchor: 2 line(s) of LevelLayoutCreatorStilts.cs, CG_CreateLevelLayout_d__35.MoveNext
end_sm = _block_end(s, s.index('{', d))
if sw < 0 or sw > end_sm: raise SystemExit('200: switch not found')
sw_end = _block_end(s, s.index('{', sw))
if not s.startswith('\n\t\t\t\tthrow new NullReferenceException();', sw_end): raise SystemExit('200: switch end not where expected')
body = s[sw:sw_end]
body = '\n'.join(('\t' + l) if l.strip() else l for l in body.split('\n'))
s = s[:sw] + f'''				try {TAG}: Roslyn's outer catch (landing pads -> 0x4FB4740)
				{{
{body}
				}}
				catch (Exception CG_ex)
				{{
					CG__1__state = -2;
					CG__8__1 = null;
					CG_random_5__2 = null;
					CG_hallCoords_5__6 = null;
					CG__t__builder.SetException(CG_ex);
					return;
				}}''' + s[sw_end:]
write(P, s)
print('200: LevelLayoutCreatorStilts.CreateLevelLayout (end room layer, stilt room position, outer catch)')
