"""BoxGridRenderer: its BoxRenderer[,,] grid (see port/REPAIRS.md #117). RUNTIME. Runs after 099.

The box-grid visual of inventory grids keeps one BoxRenderer per cell in a 3D array. Rewind translates neither the
allocation (GenArrayNew) nor the indexing (element (i, j, k) at data + 32 + (k + len2 * (j + len1 * i)) * 8), so
UpdateRenderers threw when a grid storage was built - including when a Facility encounter sosig stored its loot,
which aborted level generation's post pass (the player was never placed) - and GetRenderer threw every frame.
Re-lifted from the recovered loops (x, y, z = num11, num15, num20 in UpdateRenderers; num, num2, num3 in
ClearRenderers; a BoxRenderer's first field, +16, is its gameObject):
* UpdateRenderers: renderers = new BoxRenderer[m_grid.x, m_grid.y, m_grid.z]; renderers[x, y, z] = boxRenderer
* GetRenderer: renderers?[x, y, z]
* ClearRenderers: every cell's gameObject destroyed, then renderers = null
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #117)'
P = os.path.join('Footlong', 'Footlong', 'BoxGridRenderer.cs')
s = read(P)

s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:223:1:2:51:a14a3c9a2f3cefa1:a14a3c9a2f3cefa17956876d:fdb3a22260c0ab46c1e49cf9'))), f'''		public BoxRenderer GetRenderer(int x, int y, int z)
		{{
			{TAG}
			BoxRenderer[,,] array = renderers;
			return (array != null) ? array[x, y, z] : null;
		}}
''')  # anchor: 1 line(s) of BoxGridRenderer.cs, BoxRenderer.GetRenderer
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:245:1:2:29:a090a81cb4363bea:a090a81cb4363bea72e68788:1a971f7576b3c15443708887'))), f'''		private void ClearRenderers()
		{{
			{TAG}
			BoxRenderer[,,] array = renderers;
			if (array != null)
			{{
				for (int i = 0; i < array.GetLength(0); i++)
				{{
					for (int j = 0; j < array.GetLength(1); j++)
					{{
						for (int k = 0; k < array.GetLength(2); k++)
						{{
							if ((bool)array[i, j, k].gameObject)
							{{
								UnityEngine.Object.DestroyImmediate(array[i, j, k].gameObject);
							}}
						}}
					}}
				}}
			}}
			renderers = null;
		}}
''')  # anchor: 1 line(s) of BoxGridRenderer.cs, BoxRenderer.ClearRenderers
old = _anchor('A1:353:2:4:132:3cbd9dc877ea0c93:c4e139d1bc96e72d3a998f29:72d2759e4bc790723618b8bf')  # anchor: 2 line(s) of BoxGridRenderer.cs, BoxRenderer.UpdateRenderers
if s.count(_resolve(s, old)) != 1: raise SystemExit('117: allocation not found')
s = s.replace(_resolve(s, old), f'renderers = new BoxRenderer[m_grid.x, m_grid.y, m_grid.z]; {TAG}')
s, n = re.subn(r'(?m)^([ \t]*)long num22 = __Rewind\.Opaque<long>\("__load8\(__address\(__reference_arithmetic\(\(t71 \+ 16L\)\)\)\)"\);\n[ \t]*__Rewind\.Effect\("__store8\(__address\(\(__address\(__reference_arithmetic\(\(t71 [^\n]*\n',
               r'\1array[(int)num11, (int)num15, (int)num20] = boxRenderer; ' + TAG + '\n', s)
if n != 1: raise SystemExit(f'117: store: {n}')
write(P, s)
left = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', s))
print(f'117: BoxGridRenderer renderers grid; placeholders left: {left}')
