"""Footlong.PCG.Grid<T>: the T[,] it stores (see port/REPAIRS.md #104). RUNTIME. Runs after 099.

Rewind translates neither IL2CPP's multi-dimensional array allocation (GenArrayNew: the lengths are on the stack) nor
indexed access into a T[,] (it is address arithmetic over the array's bounds block): Grid<T>'s constructor threw
`__GenArrayNew(__klass(), __frame())`, so the Facility's level layout (LevelLayoutCreator*) failed before the first
room. Re-lifted from the recovered address arithmetic - element (i, j) at data + 32 + (j + i * bounds[1].length) * size,
with i = x - offset.x checked against size.x and j = y - offset.y against size.y, i.e. `data[x - offset.x, y - offset.y]`
in a `new T[size.x, size.y]`:
  * Grid(size, offset): data = new T[size.x, size.y]
  * ReadCell(x, y): default outside the grid; WriteCell(x, y, ...): the recovered expand logic, then the store
  * Expand(x, y): a new [size.x + |x|, size.y + |y|] array, old cells shifted by (-min(x, 0), -min(y, 0)), offset moved
  * GetData1D: row-major by y (array[x + y * size.x]), as the recovered loop
  * the Vector2Int overloads and CoordToID / max ("UnityEngine.Vector2Int used as a number")
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method

REL = os.path.join('Footlong', 'Footlong', 'PCG', 'Grid_1.cs')
s = read(REL)
if '#104' in s:
    print('104: already applied'); sys.exit(0)
TAG = '// REPAIRED (port/REPAIRS.md #104)'

M = {
r'public Vector2Int max\s*\n\s*\{': None,   # property: handled below
r'public T\[\] GetData1D\(\)': f'''		public T[] GetData1D()
		{{
			{TAG}
			T[] array = new T[size.y * size.x];
			for (int y = 0; y < size.y; y++)
			{{
				for (int x = 0; x < size.x; x++)
				{{
					array[x + y * size.x] = data[x, y];
				}}
			}}
			return array;
		}}
''',
r'public void Expand\(Vector2Int amount\)': f'''		public void Expand(Vector2Int amount)
		{{
			{TAG}
			Expand(amount.x, amount.y);
		}}
''',
r'public void Expand\(int x, int y\)': f'''		public void Expand(int x, int y)
		{{
			{TAG}
			int width = ((0 > x) ? (-x) : x) + size.x;
			int height = ((0 > y) ? (-y) : y) + size.y;
			T[,] array = new T[width, height];
			int shiftX = x & (x >> 31);
			int shiftY = y & (y >> 31);
			for (int i = 0; i < size.x; i++)
			{{
				for (int j = 0; j < size.y; j++)
				{{
					array[i - shiftX, j - shiftY] = data[i, j];
				}}
			}}
			data = array;
			int x3 = offset.x;
			int y3 = offset.y;
			size = new Vector2Int(width, height);
			offset = new Vector2Int(shiftX + x3, shiftY + y3);
		}}
''',
r'public T ReadCell\(Vector2Int coord\)': f'''		public T ReadCell(Vector2Int coord)
		{{
			{TAG}
			return ReadCell(coord.x, coord.y);
		}}
''',
r'public T ReadCell\(int x, int y\)': f'''		public T ReadCell(int x, int y)
		{{
			{TAG}
			int i = x - offset.x;
			int j = y - offset.y;
			if (i < 0 || j < 0 || size.x <= i || size.y <= j)
			{{
				return default(T);
			}}
			return data[i, j];
		}}
''',
r'public void WriteCell\(Vector2Int coord, T value, bool expand = true\)': f'''		public void WriteCell(Vector2Int coord, T value, bool expand = true)
		{{
			{TAG}
			WriteCell(coord.x, coord.y, value, expand);
		}}
''',
r'public Grid\(Vector2Int size, Vector2Int offset\)': f'''		public Grid(Vector2Int size, Vector2Int offset)
		{{
			{TAG}
			this.size = size;
			this.offset = offset;
			data = new T[size.x, size.y];
		}}
''',
}
for sig, new in M.items():
    if new is None: continue
    s = replace_method(s, sig, new)

# WriteCell(int x, int y, ...): keep the recovered expand logic, restore the store
s, n = re.subn(r'T\[,\] array = data;\n(\s*)__Rewind\.Effect\("__store8\(__address\(\(__address\(__reference_arithmetic\(\(t21 [^\n]*\n',
               r'\1' + TAG + r'\n\1data[num7, num8] = value;\n', s)
if n != 1: raise SystemExit(f'104: WriteCell store: {n} matches')

# CoordToID: (coords.x - offset.x) + size.x * (coords.y - offset.y)
s, n = re.subn(r'return coords\.x - vector2Int\.x \+ vector2Int2\.x \* \(int\)\(\(ulong\)\(__Rewind\.Opaque<long>\("__struct_bits\(coords\)"\)[^\n]*;',
               'return coords.x - vector2Int.x + vector2Int2.x * (coords.y - vector2Int.y); ' + TAG, s)
if n != 1: raise SystemExit(f'104: CoordToID: {n} matches')

# max: offset + (max(1, size.x - 1), max(1, size.y - 1)), as the recovered x half and the shifted y half say
s, n = re.subn(r'return new Vector2Int\(\(int\)\(\(\(__Rewind\.Opaque<long>\("__struct_bits\(t0\)"\)[^\n]*;',
               'return new Vector2Int(((1 >= num) ? 1 : num) + vector2Int.x, ((1 >= num2) ? 1 : num2) + vector2Int.y); ' + TAG, s)
if n != 1: raise SystemExit(f'104: max: {n} matches')

write(REL, s)
left = s.count('__Rewind.Opaque') + s.count('__Rewind.Effect') + s.count('__Rewind.Reference')
print(f'104: Grid<T> re-lifted; __Rewind placeholders left in Grid_1.cs: {left}')
