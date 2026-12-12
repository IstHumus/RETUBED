"""Vector2Int arithmetic Rewind left as 64-bit numbers, on the level generator's path (see port/REPAIRS.md #106).
RUNTIME. Runs after 099 and after 105 (which gives named operands their real bits through PortBits_<asm>.Of).

IL2CPP keeps a Vector2Int in one 64-bit register (x in the low half, y in the high half) and adds / subtracts / negates
both halves at once, masking the halves apart; Rewind prints that register as `__struct_bits(v)`. #105 handles named
operands mechanically; here are the sites whose operand is a temporary (`t5`), a register (`m0`) or a call, each
mapped by reading the method: the x half is always printed as plain code, and the y half is the same operation on
the other half of the same vectors (not mechanically: a 3D size projects z onto y, e.g. RoomPlan.Bounds2D).
* temporaries -> the variable they hold, through PortBits_Footlong.Of(...): the recovered arithmetic around them
  then computes what the game computed (CreateHallChunks, GetAdjacentWall, GenerateOcclusionPortals,
  GeneratePortalsOnEdge: m0 is the edge walk's `coord`)
* re-lifted where the method was clearer rewritten: VectorExtensions.Rotate (case 2, and `around`), GridBounds
  (center, size, Move, CheckOverlap's y depenetration, Rotate: the bounds of both corners rotated about `around`),
  RoomPlan (Bounds2D: min = position + (gridOffset.x, gridOffset.z), max = min + (gridSize.x, gridSize.z) - one;
  ExpandedBounds; GetEntranceCoord; IsInFrontOfEntranceDoor compared two boxed Vector2Ints by reference: never equal)
* GridLevelGenerator: GetRandomPointInHallway's `max.x`; FixHallTransitions' two dead stores of `__undefined()`;
  GenerateAsync's `__load8(<klass>)` before `new RoomLoader` is added to the loading list (a class-initialization
  read) dropped; CreateLightProbes' `await` of the light-probe dummy scene load (0x4BFC330 =
  Awaitable.FromAsyncOperation, REPAIRS table) and its catch's SetException (0x4BDFA50; #004 needs a catch variable,
  this catch had none) - found inside the CreateLightProbes state machine by shape, any temporary (v200596 rewrote
  that method: probe cage, nudge random; the two sites are unchanged)
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = '// REPAIRED (port/REPAIRS.md #106)'
BITS = 'global::Footlong.PortCompat.PortBits_Footlong.Of'
done = []
# the last two files written: GridLevelGenerator carries the tag, HallChunk (temporaries only, no tag) its mapping
if (TAG in read(os.path.join('Footlong', 'Footlong', 'PCG', 'GridLevelGenerator.cs'))
        and f'({BITS}(max3))' in read(os.path.join('Footlong', 'Footlong', 'PCG', 'HallChunk.cs'))):
    print('106: already applied'); sys.exit(0)


def line(s, needle, new, tag):
    """replace the whole (single) line containing `needle`, keeping its indentation"""
    hits = [m for m in re.finditer(r'(?m)^([ \t]*)[^\n]*' + re.escape(needle) + r'[^\n]*$', s)]
    if len(hits) != 1: raise SystemExit(f'106: {tag}: {len(hits)} lines contain {needle!r}')
    m = hits[0]
    done.append(tag)
    return s[:m.start()] + m.group(1) + new + ' ' + TAG + s[m.end():]


def method(s, sig, new, tag):
    done.append(tag)
    return replace_method(s, sig, new)


def temps(s, sig, mapping, tag):
    """inside the method whose signature matches `sig`: __struct_bits(<temp>) -> the variable's real bits"""
    ms = list(re.finditer(sig, s))
    if len(ms) != 1: raise SystemExit(f'106: {tag}: {len(ms)} methods match')
    a = ms[0].start(); b = _block_end(s, s.index('{', ms[0].end()))
    body = s[a:b]
    for t, expr in mapping.items():
        pat = '__Rewind.Opaque<long>("__struct_bits(' + t + ')")'
        if pat not in body: raise SystemExit(f'106: {tag}: no {t}')
        body = body.replace(pat, f'({BITS}({expr}))')
    done.append(tag)
    return s[:a] + body + s[b:]


# --- VectorExtensions -------------------------------------------------------------------------------------------
P = os.path.join('Footlong', 'Footlong', 'VectorExtensions.cs')
s = read(P)
s = line(s, f'2 => (int)((ulong)(-(({BITS}(coord)) & -4294967296L)) >> 32),', '2 => -coord.y,', 'Rotate case 2')
s = method(s, r'public static Vector2Int Rotate\(this Vector2Int coord, int amount, Vector2Int around\)', f'''		public static Vector2Int Rotate(this Vector2Int coord, int amount, Vector2Int around)
		{{
			{TAG}
			Vector2Int coord2 = new Vector2Int(coord.x - around.x, coord.y - around.y);
			Vector2Int vector2Int = coord2.Rotate(amount);
			return new Vector2Int(vector2Int.x + around.x, vector2Int.y + around.y);
		}}
''', 'Rotate around')
write(P, s)

# --- GridBounds -------------------------------------------------------------------------------------------------
P = os.path.join('Footlong', 'Footlong', 'PCG', 'GridBounds.cs')
s = read(P)
s = method(s, r'public Vector2 center\s*\n', f'''		public Vector2 center
		{{
			get
			{{
				{TAG}
				return new Vector2((float)(max.x + min.x) * 0.5f, (float)(max.y + min.y) * 0.5f);
			}}
		}}
''', 'GridBounds.center')
s = method(s, r'public Vector2Int size\s*\n', f'''		public Vector2Int size
		{{
			get
			{{
				{TAG}
				Vector2Int one = Vector2Int.one;
				return new Vector2Int(one.x + (max.x - min.x), one.y + (max.y - min.y));
			}}
		}}
''', 'GridBounds.size')
s = method(s, r'public void Move\(Vector2Int amount\)', f'''		public void Move(Vector2Int amount)
		{{
			{TAG}
			min = new Vector2Int(min.x + amount.x, min.y + amount.y);
			max = new Vector2Int(max.x + amount.x, max.y + amount.y);
		}}
''', 'GridBounds.Move')
# CheckOverlap: the y depenetration (the x branch above it is recovered)
i = s.index('vector2Int.x = (int)((' + BITS + '(depenetrate))')
j = s.index(_resolve(s, _anchor('A1:180:1:6:25:a554a7ceef1dbed6:a554a7ceef1dbed66d7e8df6:b6ef930ee3d96b9671d8630d')), i)  # anchor: 1 line(s) of GridBounds.cs, GridBounds.CheckOverlap
s = s[:i] + f'''{TAG}
						vector2Int.x = depenetrate.x;
						vector2Int.y = (((float)(other.max.y + other.min.y) * 0.5f < (float)(max.y + min.y) * 0.5f) ? (-num4) : num4) + depenetrate.y;
						''' + s[j:]
done.append('GridBounds.CheckOverlap')
s = method(s, r'public GridBounds Rotate\(int amount, Vector2Int around\)', f'''		public GridBounds Rotate(int amount, Vector2Int around)
		{{
			{TAG}: the bounds of both corners rotated about `around`
			Vector2Int a = min.Rotate(amount, around);
			Vector2Int b = max.Rotate(amount, around);
			GridBounds result = default;
			result.min = new Vector2Int(Mathf.Min(a.x, b.x), Mathf.Min(a.y, b.y));
			result.max = new Vector2Int(Mathf.Max(a.x, b.x), Mathf.Max(a.y, b.y));
			return result;
		}}
''', 'GridBounds.Rotate')
write(P, s)

# --- RoomPlan ---------------------------------------------------------------------------------------------------
P = os.path.join('Footlong', 'Footlong', 'PCG', 'RoomPlan.cs')
s = read(P)
s = line(s, 'Vector2Int min = new Vector2Int((int)(((__Rewind.Opaque<long>("__struct_bits(t4)") + (long)((ulong)(uint)z << 32))',
         'Vector2Int min = new Vector2Int(num, vector2Int.y + z);', 'Bounds2D min')
s = line(s, 'Vector2Int max = new Vector2Int((int)(((__Rewind.Opaque<long>("__struct_bits(t4)") + (long)((ulong)(uint)(z + roomProfile2.gridSize.z) << 32)',
         'Vector2Int max = new Vector2Int(roomProfile2.gridSize.x + num - one.x, vector2Int.y + (z + roomProfile2.gridSize.z) - one.y);', 'Bounds2D max')
s = line(s, 'Vector2Int min = new Vector2Int((int)(((((uint)bounds2D.Min.x | ((ulong)(uint)bounds2D.Min.y << 32))',
         'Vector2Int min = new Vector2Int(bounds2D.Min.x - Vector2Int.one.x * expansion, bounds2D.Min.y - Vector2Int.one.y * expansion);', 'ExpandedBounds min')
s = line(s, 'Vector2Int max2 = new Vector2Int((int)(((__Rewind.Opaque<long>("__struct_bits(t5)")',
         'Vector2Int max2 = new Vector2Int(max.x + Vector2Int.one.x * expansion, max.y + Vector2Int.one.y * expansion);', 'ExpandedBounds max')
s = line(s, 'Vector2Int coord = new Vector2Int((int)((((__Rewind.Opaque<long>("__struct_bits(t2)") & -4294967296L) + __Rewind.Opaque<long>("__struct_bits(t1)"))',
         'Vector2Int coord = new Vector2Int(directionVec.x + vector2Int2.x, directionVec.y + vector2Int2.y);', 'GetEntranceCoord coord')
s = line(s, 'return new Vector2Int((int)((((__Rewind.Opaque<long>("__struct_bits(t4)") & -4294967296L) + __Rewind.Opaque<long>("__struct_bits(t0)"))',
         'return new Vector2Int(vector2Int3.x + vector2Int.x, vector2Int3.y + vector2Int.y);', 'GetEntranceCoord return')
s = line(s, 'if ((object)((uint)(x - num * vector2Int.x) | ((ulong)(uint)(y - num * vector2Int.y) << 32)) == (object)GetEntranceCoord(current))',
         'if (new Vector2Int(x - num * vector2Int.x, y - num * vector2Int.y) == GetEntranceCoord(current))', 'IsInFrontOfEntranceDoor')
write(P, s)

# --- GridLevelGenerator -----------------------------------------------------------------------------------------
P = os.path.join('Footlong', 'Footlong', 'PCG', 'GridLevelGenerator.cs')
s = read(P)
s = temps(s, r'private void CreateHallChunks\(GeneratedLevel\.Layer layer, Vector3 offset\)',
          {'t7': 'size', 't9': 'one', 't10': 'offset2'}, 'CreateHallChunks')
s = temps(s, r'private static uint GetAdjacentWall\(Grid<Cell> grid, Vector2Int coord, DeterministicRandom random\)',
          {'t4': 'vector2Int'}, 'GetAdjacentWall')
s = line(s, '__Rewind.Opaque<int>("__struct_bits(t7.grid.get_max())")',
         'num2 = UnityEngine.Random.Range(layer.grid.min.x, layer.grid.max.x);', 'GetRandomPointInHallway')
s, n = re.subn(r'(?m)^([ \t]*)num = \(num & -[0-9]+L\) \| \(long\)\([^\n]*__Rewind\.Opaque<int>\("__undefined\(\)"\)[^\n]*$',
               r'\1// (dead store of an unrecovered value dropped) ' + TAG, s)
if n != 2: raise SystemExit(f'106: FixHallTransitions: {n} dead stores')
done.append('FixHallTransitions')
s = line(s, '__Rewind.Effect("__load8(173788848L)");', '// (class-initialization read dropped)', 'RoomLoader klass read')
# CreateLightProbes (the light-probe dummy scene loads): found by name and shape, not by temporary (t33 / e15 on
# v200584, t115 / e33 on v200596, whose CreateLightProbes added the probe cage and the nudge random)
ms = list(re.finditer(r'private struct CG_CreateLightProbes_d__\d+ : IAsyncStateMachine', s))
if len(ms) != 1: raise SystemExit(f'106: CreateLightProbes state machine x{len(ms)}')
a = ms[0].start(); b = _block_end(s, s.index('{', ms[0].end()))
body = s[a:b]
ms = list(re.finditer(r'(?m)^([ \t]*)long (\w+) = __Rewind\.Opaque<long>\("__native_0x4BFC330\(\w+, 0d, 0L, 0d, 0L, 0d, 0L, 0d\)"\);[ \t]*$', body))
if len(ms) != 1: raise SystemExit(f'106: CreateLightProbes await scene: FromAsyncOperation x{len(ms)}')
m = ms[0]; bits = m.group(2)
# its argument: the AsyncOperation the scene-load awaiter just returned (`result.allowSceneActivation = true;` between)
ops = list(re.finditer(r'AsyncOperation (\w+) = [^\n]*GetResult\(\);', body[:m.start()]))
if not ops or body.count('\n', ops[-1].end(), m.start()) > 2:
    raise SystemExit('106: CreateLightProbes await scene: no AsyncOperation just before FromAsyncOperation')
op = ops[-1].group(1)
body = body[:m.start()] + f'{m.group(1)}Awaitable {bits} = Awaitable.FromAsyncOperation({op}); {TAG}' + body[m.end():]
ms = list(re.finditer(r'(?m)^([ \t]*)Awaitable\.Awaiter (\w+) = __Rewind\.Reference<Awaitable>\(' + bits + r'\)\.GetAwaiter\(\);[ \t]*$', body))
if len(ms) != 1: raise SystemExit(f'106: CreateLightProbes await scene: GetAwaiter x{len(ms)}')
m = ms[0]
body = body[:m.start()] + f'{m.group(1)}Awaitable.Awaiter {m.group(2)} = {bits}.GetAwaiter(); {TAG}' + body[m.end():]
done.append('CreateLightProbes await scene')
ms = list(re.finditer(r'(?m)^([ \t]*)__Rewind\.Effect\("__native_0x4BDFA50\(&this\.<>t__builder, 0d, e\d+, [^"\n]*\)"\);[ \t]*$', body))
if len(ms) != 1: raise SystemExit(f'106: CreateLightProbes SetException x{len(ms)}')
m = ms[0]
c = body.rindex('catch (Exception)', 0, m.start())
if body.find('{', c) > m.start() or body.count('catch', c + 1, m.start()):
    raise SystemExit('106: CreateLightProbes SetException: not in the outer catch')
body = (body[:c] + 'catch (Exception CG_ex)' + body[c + len('catch (Exception)'):m.start()]
        + f'{m.group(1)}CG__t__builder.SetException(CG_ex); {TAG}' + body[m.end():])
done.append('CreateLightProbes SetException')
s = s[:a] + body + s[b:]
write(P, s)

# --- HallChunk ----------------------------------------------------------------------------------------------------
P = os.path.join('Footlong', 'Footlong', 'PCG', 'HallChunk.cs')
s = read(P)
s = temps(s, r'public void GenerateOcclusionPortals\(Grid<Cell> grid, Grid<HallChunk> chunks\)',
          {'t5': 'max', 't9': 'min', 't19': 'max3'}, 'GenerateOcclusionPortals')
s = temps(s, r'private void GeneratePortalsOnEdge\(Grid<Cell> grid, Grid<HallChunk> chunks, Vector2Int start, Vector2Int end, Vector2Int direction, Vector2Int normal\)',
          {'m0': 'coord'}, 'GeneratePortalsOnEdge')
write(P, s)

print(f'106: Vector2Int math re-lifted: {len(done)} sites ({", ".join(done)})')
