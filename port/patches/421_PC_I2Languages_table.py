"""PORT: the game's I2 Localization table ("I2Languages") on PC. RUNTIME.

On the Quest the table is the Resources asset "I2Languages" (I2.Loc.LanguageSourceAsset in data.unity3d /
resources.assets, path id 1667: 832 terms x 33 columns - English, French, German, Italian, Portuguese, Spanish, the
Title_* / Desc_* columns the game's StringExtension.Title() / Desc() read, VOToken, Category, ...). I2 loads it in
LocalizationManager.RegisterSourceInResources (0x86C35DC) through ResourceManager.pInstance.GetAsset<LanguageSourceAsset>(
"I2Languages"), which looks in ResourceManager.Assets (FindAsset) and then Resources.Load. A PC player built from our
project has no such Resource, and the kit's builtin_resources.unity3d leaves MonoBehaviours out (builtin_resources.json
lists "i2languages" as skipped), so LocalizationManager.Sources stayed empty and every lookup returned its term.

PORT (not recovered code): Footlong.PortCompat.PortI2Languages, before the first scene loads, reads
<content dir>/i2languages.json (written by port/unity_test_kit/tools/build_i2_languages.py from the APK: the same
object, field for field) into a LanguageSourceAsset named "I2Languages" with JsonUtility.FromJsonOverwrite and adds
it to I2's ResourceManager.pInstance.Assets. I2's own code then finds it exactly where it finds the Quest asset
(GetAsset -> FindAsset by name): RegisterSourceInResources marks it global, sets its owner and AddSource builds the
dictionary - no I2 code changes. The content directory comes from PCVRPlatform (static ContentDirectory, the rule
ContentLoadPath already used: -footlong-content, else <player>/Content). Logs one line:
"[PortI2Languages] <path>: N terms, M languages" (or a warning naming the tool when the file is missing).
Needs #420 (InitializeIfNeeded calls UpdateSources again), without which no source is registered at all.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 421
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
PLAT = 'Footlong/Footlong/Platforms/PCVRPlatform.cs'
SHIM = 'Footlong/Footlong/PortCompat/PortI2Languages.cs'
if not os.path.exists(path(PLAT)):
    print(f'{N}: no Footlong PCVRPlatform in the tree - nothing to do'); sys.exit(0)

CODE = f'''// Port-added (port/REPAIRS.md #{N}) - NOT recovered code: the game's I2 Localization table on PC.
using System.IO;
using System.Text;
using I2.Loc;
using UnityEngine;

namespace Footlong.PortCompat
{{
	// The Quest player loads the Resources asset "I2Languages" (LanguageSourceAsset); the PC player has no such
	// Resource. This builds the same asset from <content dir>/i2languages.json (tools/build_i2_languages.py) and puts it
	// in I2's ResourceManager.Assets, where ResourceManager.GetAsset finds it before trying Resources.Load.
	internal static class PortI2Languages
	{{
		public const string FileName = "i2languages.json";

		// LocalizationManager.GlobalSources[0] (LocalizationManager's static constructor)
		public const string AssetName = "I2Languages";

		public static string LoadedFrom {{ get; private set; }}

		[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
		private static void RegisterAtStartup()
		{{
			if (Application.isMobilePlatform)
			{{
				return;
			}}
			Register(global::Footlong.Platforms.PCVRPlatform.ContentDirectory);
		}}

		public static void Register(string contentDir)
		{{
			if (LoadedFrom != null)
			{{
				return;
			}}
			string file = Path.Combine(contentDir ?? "", FileName);
			if (!File.Exists(file))
			{{
				Debug.LogWarning("[PortI2Languages] no " + file + ": the game's I2 Localization table is missing, texts show their terms (port/unity_test_kit/tools/build_i2_languages.py)");
				return;
			}}
			LanguageSourceAsset asset = ScriptableObject.CreateInstance<LanguageSourceAsset>();
			asset.name = AssetName;
			asset.hideFlags = HideFlags.DontUnloadUnusedAsset;
			JsonUtility.FromJsonOverwrite(File.ReadAllText(file, Encoding.UTF8), asset);
			I2.Loc.ResourceManager manager = I2.Loc.ResourceManager.pInstance;
			UnityEngine.Object[] assets = manager.Assets ?? new UnityEngine.Object[0];
			UnityEngine.Object[] withTable = new UnityEngine.Object[assets.Length + 1];
			assets.CopyTo(withTable, 0);
			withTable[assets.Length] = asset;
			manager.Assets = withTable;
			LoadedFrom = file;
			Debug.Log("[PortI2Languages] " + file + ": " + asset.mSource.mTerms.Count + " terms, " + asset.mSource.mLanguages.Count + " languages");
		}}
	}}
}}
'''

s = read(PLAT)
if _resolve(s, TAG) not in s:
    OLD = _anchor('A1:32:12:0:252:611a0fb30e005fb3:347aa126367fba471190e752:347aa126367fba471190e752')  # anchor: 12 line(s) of PCVRPlatform.cs, PCVRPlatform.Arg
    NEW = f'''		public override string ContentLoadPath => ContentDirectory; {TAG}

		// {TAG.lstrip('/ ')}: static, for code that runs before the platform object exists (PortI2Languages)
		internal static string ContentDirectory
		{{
			get
			{{
				string dir = Arg("-footlong-content");
				if (string.IsNullOrEmpty(dir))
				{{
					dir = Path.Combine(Path.GetDirectoryName(Application.dataPath), "Content");
				}}
				return dir;
			}}
		}}'''
    if s.count(_resolve(s, OLD)) != 1:
        raise SystemExit(f'{N}: PCVRPlatform.ContentLoadPath anchor x{s.count(_resolve(s, OLD))}')
    write(PLAT, s.replace(_resolve(s, OLD), NEW))
    print(f'{N}: PCVRPlatform.ContentDirectory')
else:
    print(f'{N}: PCVRPlatform already patched')

if os.path.exists(path(SHIM)) and read(SHIM) == CODE:
    print(f'{N}: PortI2Languages already present')
else:
    write(SHIM, CODE)
    print(f'{N}: PortI2Languages written')
