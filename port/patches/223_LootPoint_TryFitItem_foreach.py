"""LootPoint.LayoutColumn.TryFitItem: the rotate-and-fit branch's foreach (see port/REPAIRS.md #223). RUNTIME.

Loot layout on a loot point (GenericLootSpawner -> LootPoint, every Facility level's post-generation): a column takes an
item when it fits; failing that, when rotating the item and the column's rotatable items makes it fit, it rotates the
item, rotates each of those items, and adds it. Machine code (0x4FC173C, the branch at 0x4FC1AB8):
`layoutItem.LayoutRotate()` (0x4FC1D90), List<LayoutItem>.GetEnumerator over the collected items, MoveNext /
Current.LayoutRotate() until done, then the finally helper 0x4110A24 (Enumerator.Dispose (0x85B6BA4) and rethrow of a
pending exception - the landing pad at 0x4FC1B2C only parks the exception for it), then Items.Add(layoutItem)
(0x40EAEB8) and return true: a plain foreach. Rewind printed the finally helper as `__Rewind.Effect("__native_0x4101844(
__frame(), ...)")`, which throws, and the landing pad as a `catch (Exception) { }` that swallowed exceptions; every item
that needed this branch threw NotSupportedException out of the loot pass (GenericLootSpawner.Spawn ->
PostGenerateLevel -> GenerateAsync), which stops the level in post-generation the way #221 describes. The other branch
(add, then rotate the collected items) was already a foreach with its finally.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = os.path.join('Footlong', 'Footlong', 'PCG', 'LootPoint.cs')
if not os.path.exists(path(P.replace(os.sep, '/'))):
    print('223: LootPoint not in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #223)'
if TAG in s:
    print('223: already applied'); sys.exit(0)
start = '''							layoutItem.LayoutRotate();
							enumerator = list.GetEnumerator();
							enumerator2 = enumerator;
							while (true)
							{
								try
								{
									if (!enumerator2.MoveNext())
									{
										break;
									}
									enumerator2.Current.LayoutRotate();
									continue;
								}
								catch (Exception)
								{
								}
								break;
							}
							__Rewind.Effect("__native_0x4101844(__frame(), '''
i = s.find(start)
if i < 0 or s.count(start) != 1: raise SystemExit('223: rotate branch not found')
j = s.find('\n', i + len(start)) + 1
if not s.startswith('\t\t\t\t\t\t\tItems.Add(layoutItem);\n', j): raise SystemExit('223: Items.Add not where expected')
s = s[:i] + f'''							layoutItem.LayoutRotate();
							foreach (LayoutItem item in list) {TAG}: foreach with its finally (Dispose), not a swallowing catch + Effect
							{{
								item.LayoutRotate();
							}}
''' + s[j:]
write(P, s)
print('223: LootPoint.LayoutColumn.TryFitItem (rotate-and-fit foreach)')
