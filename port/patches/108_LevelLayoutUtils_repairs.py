"""LevelLayoutUtils: the Facility layout's helpers (see port/REPAIRS.md #108). RUNTIME. Runs after 099 and 105.

Every Facility layout creator calls these; each placeholder below threw, so no level got past layout. Field offsets
from Rewind's own dump (_analysis/<build>/rewind_dump/dump.cs): RoomPlan depenetratePosition 0x28, position 0x30;
LootPoint autoSpawnLoot 0x40. Temporaries are read off the surrounding code and given their real bits through #105's
PortBits_Footlong.Of, so the recovered packed-Vector2Int arithmetic around them computes what the game computed.
* CompressRooms / DepenetrateRooms: RoomPlan fields read and written through raw offsets. CompressRooms pulls a room
  (t247 = current3) toward the centroid: depenetratePosition += push + jitter, position = its rounding; if it then
  touches another room both go back (t250 = num93 the old position, t271 / t272 = num95 / num96). DepenetrateRooms
  pushes two rooms (t154 / t162 = current2 / current3) apart in proportion to each other's area (t199/t200,
  t205/t206; positions t202, t208 - the last store sat after a label outside the scope of its value: moved to just
  before the jump, nothing happens in between).
* temporaries: WriteHallway (t9/t10, t16/t17: the previous / next path cell and this one), the prop spawner's
  adjacent coordinate (t37 = the direction offset), DoesRoomPlanOverlap (t11 = max, t29 = entranceCoord),
  TryPlaceSideRoomInternal (t6 = position, t16 = vector2Int, t17 = entranceCoord), Pathfind (t38 = the current
  cell, t39 = the direction, t49 / t50 = the parent's and grandparent's coordinates: the straightness penalty)
* DirectionToOffset: a constant table in libil2cpp's read-only data (up, right, down, left - read from the binary,
  the same as VectorExtensions.AdjacentDirections), Vector2Int.zero otherwise
* OpenRoomEntrance: two dead stores of an unrecovered value (the cell is written back from `value`)
* the loot-room spawner: `autoSpawnLoot` (+0x40); its debug log's boxed numbers print "?" (Rewind lost which values)
* a state machine's completion through its own address (local151): state -2 and builder SetException / SetResult
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = '// REPAIRED (port/REPAIRS.md #108)'
BITS = 'global::Footlong.PortCompat.PortBits_Footlong.Of'
P = os.path.join('Footlong', 'Footlong', 'LevelLayoutUtils.cs')
s = read(P)
done = []


def line(needle, new, tag, count=1):
    global s
    hits = list(re.finditer(r'(?m)^([ \t]*)[^\n]*' + re.escape(needle) + r'[^\n]*$', s))
    if len(hits) != count: raise SystemExit(f'108: {tag}: {len(hits)} lines contain {needle!r}')
    for m in reversed(hits):
        ind = m.group(1)
        s = s[:m.start()] + ind + new.replace('\n', '\n' + ind) + ' ' + TAG + s[m.end():]
    done.append(tag)


def temps(sig, mapping, tag):
    """inside the method whose signature matches `sig`: __struct_bits(<temp>) -> the variable's real bits"""
    global s
    ms = list(re.finditer(sig, s))
    if len(ms) != 1: raise SystemExit(f'108: {tag}: {len(ms)} methods match')
    a = ms[0].start(); b = _block_end(s, s.index('{', ms[0].end()))
    body = s[a:b]
    for t, expr in mapping.items():
        n = 0
        for typ in ('long', 'ulong'):
            pat = f'__Rewind.Opaque<{typ}>("__struct_bits({t})")'
            n += body.count(pat)
            body = body.replace(pat, f'(({typ}){BITS}({expr}))')
        if not n: raise SystemExit(f'108: {tag}: no {t}')
    s = s[:a] + body + s[b:]
    done.append(tag)


R3 = '((RoomPlan)current3)'
R2 = '((RoomPlan)current2)'
# --- CompressRooms ------------------------------------------------------------------------------------------------
line('__load4(__address(__reference_arithmetic((t247 + 40L))))', f'int value2 = BitConverter.SingleToInt32Bits({R3}.depenetratePosition.x);', 'compress read x')
line('__load4(__address(__reference_arithmetic((t247 + 44L))))', f'int value3 = BitConverter.SingleToInt32Bits({R3}.depenetratePosition.y);', 'compress read y')
line('__load8(__address(__reference_arithmetic((t247 + 48L))))', f'long num93 = {BITS}({R3}.position);', 'compress read position')
line('__store4(__address(__reference_arithmetic((t247 + 40L))), t259)', f'{R3}.depenetratePosition.x = x;', 'compress write x')
line('__store4(__address(__reference_arithmetic((t247 + 44L))), t260)', f'{R3}.depenetratePosition.y = y;', 'compress write y')
line('__store8(__address(__reference_arithmetic((t247 + 48L))), VectorExtensions.RoundToVector2Int(s261))', f'{R3}.position = VectorExtensions.RoundToVector2Int(vector2);', 'compress write position')
line('__store8(__address(__reference_arithmetic((t247 + 48L))), t250)', f'{R3}.position = new Vector2Int((int)num93, (int)((ulong)num93 >> 32));', 'compress restore position')
line('__store4(__address(__reference_arithmetic((t247 + 40L))), t271)', f'{R3}.depenetratePosition.x = num95;', 'compress restore x')
line('__store4(__address(__reference_arithmetic((t247 + 44L))), t272)', f'{R3}.depenetratePosition.y = num96;', 'compress restore y')

# --- DepenetrateRooms ---------------------------------------------------------------------------------------------
line('__load8(__address(__reference_arithmetic((t154 + 40L))))', f'long num62 = {BITS}({R2}.depenetratePosition);', 'depenetrate read a')
line('__store8(__address(__reference_arithmetic((t154 + 40L))), (conv.u8(conv.u4(BitConverter.SingleToInt32Bits(t199)))',
     f'{R2}.depenetratePosition = new Vector2(value, value2);', 'depenetrate write a')
line('__store8(__address(__reference_arithmetic((t154 + 48L))), t202)', f'{R2}.position = vector2Int;', 'depenetrate position a')
line('__load8(__address(__reference_arithmetic((t162 + 40L))))', f'long num64 = {BITS}({R3}.depenetratePosition);', 'depenetrate read b')
line('__store8(__address(__reference_arithmetic((t162 + 40L))), (conv.u8(conv.u4(BitConverter.SingleToInt32Bits(t205)))',
     f'{R3}.depenetratePosition = new Vector2(x, y);', 'depenetrate write b')
line('__store8(__address(__reference_arithmetic((t162 + 48L))), t208)', '// (the position store moved before the jump to IL_04c5)', 'depenetrate position b moved')
line('Vector2Int vector2Int2 = v2.RoundToVector2Int();', f'Vector2Int vector2Int2 = v2.RoundToVector2Int();\n{R3}.position = vector2Int2;', 'depenetrate position b')

# --- temporaries --------------------------------------------------------------------------------------------------
temps(r'public static void WriteHallway\(List<Vector2Int> path, Grid<Cell> grid, HallwayTileset tileset, bool overwriteTileset\)',
      {'t9': 'vector2Int', 't10': 'vector2Int2', 't16': 'vector2Int3', 't17': 'vector2Int4'}, 'WriteHallway')
line('ulong num7 = (ulong)((((__Rewind.Opaque<long>("__struct_bits(t37)") & -4294967296L) + (long)num4)',
     'ulong num7 = (ulong)(((((' + BITS + '(vector2Int)) & -4294967296L) + (long)num4) & -4294967296L) | (uint)(vector2Int.x + i));', 'prop spawner adjacent')
temps(r'public static bool DoesRoomPlanOverlap\(RoomPlan room, int margin, LevelLayout layout',
      {'t11': 'max', 't29': 'entranceCoord'}, 'DoesRoomPlanOverlap')
temps(r'private static bool TryPlaceSideRoomInternal\(',
      {'t6': 'position', 't16': 'vector2Int', 't17': 'entranceCoord'}, 'TryPlaceSideRoomInternal')
temps(r'public static bool Pathfind\(Grid<Cell> grid, Vector2Int startCoord, Vector2Int endCoord',
      {'t38': 'vector2Int', 't39': 'vector2Int2', 't49': 'coord2', 't50': 'coord3'}, 'Pathfind')

# WriteHallway: the walk over the path advanced (num = num2 + 1) only on its last cell - Rewind kept the increment in
# one branch of a shared register - so any path longer than one cell looped forever (found with a loop sentinel)
a = s.index(_resolve(s, _anchor('A1:5050:1:2:118:0987242b69f10961:0987242b69f10961e240ae7a:d9960d8089b0400bc4f5b010')))  # anchor: 1 line(s) of LevelLayoutUtils.cs, CG_RelaxGraph_d__50.WriteHallway
b = _block_end(s, s.index('{', a))
body = s[a:b]
old = '\t\t\t\tif (num >= path.Count)\n\t\t\t\t{\n\t\t\t\t\tbreak;\n\t\t\t\t}\n\t\t\t\tnum2 = num;\n'
if body.count(old) != 1: raise SystemExit('108: WriteHallway loop end not found')
body = body.replace(old, '\t\t\t\tnum = num2 + 1; ' + TAG + ': the next path cell\n' + old)
s = s[:a] + body + s[b:]
done.append('WriteHallway walk')

# --- DirectionToOffset ------------------------------------------------------------------------------------------
s = replace_method(s, r'public static Vector2Int DirectionToOffset\(int direction\)', f'''		public static Vector2Int DirectionToOffset(int direction)
		{{
			{TAG}: the table at libil2cpp rodata 27336288 (up, right, down, left)
			switch (direction)
			{{
			case 0:
				return new Vector2Int(0, 1);
			case 1:
				return new Vector2Int(1, 0);
			case 2:
				return new Vector2Int(0, -1);
			case 3:
				return new Vector2Int(-1, 0);
			default:
				return Vector2Int.zero;
			}}
		}}
''')
done.append('DirectionToOffset')

# --- OpenRoomEntrance -------------------------------------------------------------------------------------------
n0 = len(s)
s, n = re.subn(r'(?m)^([ \t]*)num = \(num & -[0-9]+L\) \| \(long\)\([^\n]*__Rewind\.Opaque<int>\("__undefined\(\)"\)[^\n]*$',
               r'\1// (dead store of an unrecovered value dropped) ' + TAG, s)
if n != 2: raise SystemExit(f'108: OpenRoomEntrance: {n} dead stores')
done.append('OpenRoomEntrance')

# --- loot-room spawner --------------------------------------------------------------------------------------------
line('if (__Rewind.Opaque<byte>("__load1(__address(__reference_arithmetic((t328 + 64L))))") != 0)',
     'if (((LootPoint)current).autoSpawnLoot)', 'loot autoSpawnLoot')
s, n = re.subn(r'long (bits\d+) = __Rewind\.Opaque<long>\("__Box\(__load8\(177435280L\), [^"]*\)"\);',
               r'object \1 = "?"; ' + TAG + ': a boxed debug number Rewind lost', s)
if n != 7: raise SystemExit(f'108: loot debug boxes: {n}')
s, k = re.subn(r'__Rewind\.Reference<object>\((bits[2-8])\)', r'\1', s)
done.append(f'loot debug ({n} boxes, {k} uses)')

# --- state machine completion through its address -----------------------------------------------------------------
i = s.index(_resolve(s, _anchor('A1:2330:1:6:51:d318bc9367f3765e:d318bc9367f3765e4c5648df:d07882b22c961bd29cb24cb3')))  # anchor: 1 line(s) of LevelLayoutUtils.cs, CG_Generate_d__4.MoveNext
c = s.rindex('catch (Exception)', 0, i)
s = s[:c] + 'catch (Exception CG_ex)' + s[c + len('catch (Exception)'):]
line('__Rewind.Effect("__native_0x4BDFA50((local151 + 8L)', 'CG__t__builder.SetException(CG_ex);', 'completion SetException')
line('__Rewind.Effect("__native_0x4BDFB20((local151 + 8L)', 'CG__t__builder.SetResult();', 'completion SetResult')
line('__Rewind.Effect("__store4(local151, -2)");', 'CG__1__state = -2;', 'completion state', count=2)

write(P, s)
left = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', s))
print(f'108: LevelLayoutUtils repaired: {len(done)} groups; __Rewind placeholders left: {left}')
