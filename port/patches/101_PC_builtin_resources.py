"""The game's built-in Resources on PC (see port/REPAIRS.md #101). A PORT change. Runs AFTER the hand edits.

The Quest player ships them in its own player data (data.unity3d/resources.assets), which a PC player built from our
project does not have, so Resources.Load returned null: GridLightmap's constructor threw (the level generator's
lightmap compute shaders Lightmap2D / HallMaskSDF / LightmapSampleCompute), and so would LightProbeCompute, HallMask,
ProcGenBlack, SpecSphere (SpecularProbeLight) and billboardQuad (GlowBillboard).
port/unity_test_kit/tools/build_resources_bundle.py repackages them as a Windows AssetBundle in the content folder
(builtin_resources.unity3d); the game's Resources.Load sites call PortResources.Load (port-added,
Footlong/Footlong/PortCompat/PortResources.cs), which tries Resources first and then that bundle (by the Resources
name, lower case: the bundle's index keys). Numbered 101 so it runs after 099: a hand edit quotes the
LightProbeCompute load.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

SHIM = r'''// Port-added (port/REPAIRS.md #101) - NOT recovered code: the game's built-in Resources on PC.
using System;
using System.IO;
using UnityEngine;

namespace Footlong.PortCompat
{
	internal static class PortResources
	{
		public const string BundleFile = "builtin_resources.unity3d";

		private static AssetBundle _bundle;

		private static bool _tried;

		private static AssetBundle Bundle
		{
			get
			{
				if (!_tried && Platform.Current != null)
				{
					_tried = true;
					string path = Path.Combine(Platform.Current.ContentLoadPath ?? "", BundleFile);
					if (File.Exists(path))
					{
						_bundle = AssetBundle.LoadFromFile(path);
						Debug.Log("[PortResources] " + (_bundle != null ? "loaded " : "could not load ") + path);
					}
					else
					{
						Debug.LogWarning("[PortResources] no " + path + ": the game's built-in Resources are missing (port/unity_test_kit/tools/build_resources_bundle.py)");
					}
				}
				return _bundle;
			}
		}

		public static T Load<T>(string path) where T : UnityEngine.Object
		{
			T found = Resources.Load<T>(path);
			if (found != null)
			{
				return found;
			}
			AssetBundle bundle = Bundle;
			return bundle != null ? bundle.LoadAsset<T>(path.ToLowerInvariant()) : null;
		}

		public static UnityEngine.Object Load(string path, Type type)
		{
			UnityEngine.Object found = Resources.Load(path, type);
			if (found != null)
			{
				return found;
			}
			AssetBundle bundle = Bundle;
			return bundle != null ? bundle.LoadAsset(path.ToLowerInvariant(), type) : null;
		}

		public static UnityEngine.Object Load(string path)
		{
			return Load(path, typeof(UnityEngine.Object));
		}
	}
}
'''

shim = os.path.join(SRC, 'Footlong', 'Footlong', 'PortCompat', 'PortResources.cs')
open(shim, 'w', encoding='utf-8', newline='').write(SHIM)

CALL = re.compile(r'(?<![\w.])(?:UnityEngine\.)?Resources\.Load(?=(?:<[\w.]+>)?\()')
n = files = 0
for f in glob.glob(os.path.join(SRC, 'Footlong', '**', '*.cs'), recursive=True):
    if f == shim: continue
    s = open(f, encoding='utf-8').read()
    t, k = CALL.subn('global::Footlong.PortCompat.PortResources.Load', s)
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(t); n += k; files += 1
print(f'101: PortResources shim; {n} Resources.Load sites in {files} files')
