"""Re-lift ContentLoadManager.GetAssetsOfType<T> + its local iterator (see port/REPAIRS.md #003).

Gaps were: rgctx lookups + ObjectNew of the generic iterator class (generic sharing plumbing), and __IsInst(current, T)
which is `current as T`. The iterator walks ReferencableAssetsByType[typeof(T)].
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, remove_type, replace_method

F = 'Footlong.Content.System/Footlong/Content/ContentLoadManager.cs'
s = read(F)
decl = 'private sealed class CG_CG_GetAssetsOfType_g__EnumerateAssetsOfType_24_0_d<T>'
if decl not in s:
    print('003: already applied'); sys.exit()
s = remove_type(s, decl)
s = replace_method(s, r'public static IEnumerable<T> GetAssetsOfType<T>\(\) where T : ReferencableAsset', '''		// REPAIRED (port/REPAIRS.md #003): re-lifted from the iterator class CG_CG_GetAssetsOfType_g__EnumerateAssetsOfType_24_0_d<T>.
		public static IEnumerable<T> GetAssetsOfType<T>() where T : ReferencableAsset
		{
			return EnumerateAssetsOfType();
			static IEnumerable<T> EnumerateAssetsOfType()
			{
				if (ReferencableAssetsByType.TryGetValue(typeof(T), out List<ReferencableAsset> assets))
				{
					foreach (ReferencableAsset asset in assets)
					{
						yield return asset as T;
					}
				}
			}
		}
''')
write(F, s)
print('003: applied')
