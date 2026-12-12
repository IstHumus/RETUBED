"""Shader.Find on PC: the game's built-in "Hidden/..." shaders through the built-in Resources bundle (see port/REPAIRS.md
#222). RUNTIME. Port-added, NOT recovered code. After 101.

SosigDamageRenderer.InitSkin creates its four blit materials with Shader.Find("Hidden/SosigDamageBaker" / "Hidden/AddBlit"
/ "Hidden/Dilate" / "Hidden/SubtractBlit"). On the Quest build these resolve through the player's ScriptMapper
(APK data.unity3d / globalgamemanagers: SosigDamageBaker -> resources.assets path 182, AddBlit 204, Dilate 176,
SubtractBlit 188; they are the Resources entries "sosigdamagebaker", "addblit", "dilate", "subtractblit"). Our PC player
has no such entries, so Shader.Find returned null and `new Material(null)` threw ArgumentNullException ("Parameter name:
shader") - on every first damage to a sosig (SosigLink.TakeHitDamage -> SosigDamageRenderer.AddDamage ->
PrepareDamageRendering -> InitSkin) and, through GrillWeather.SosigSpawned -> AddDamageTexture, while a Grill-weather
level spawns its enemies: port/unity_test_kit_out_full/boot_w1_stilts.log line 15846 (forced Stilts run, weather
FW_Grill), which stopped the level in post-generation.
The same shaders are already in <content dir>/builtin_resources.unity3d (#101's bundle of the Quest player's Resources,
tools/build_resources_bundle.py), next to Hidden/CubeBlurOdd and Hidden/ReflectorProbe/Mirror (ReflectorProbe's
Shader.Find calls). PortResources.FindShader is Shader.Find first and, only when that returns null, the bundle's shader
of that name (LoadAllAssets<Shader>, indexed by Shader.name once) - the #101 pattern for Resources.Load. Every
Shader.Find call of the Footlong assembly goes through it; a shader the PC player has is found exactly as before.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, SRC

TAG = '// REPAIRED (port/REPAIRS.md #222)'
PR = 'Footlong/Footlong/PortCompat/PortResources.cs'
if not os.path.exists(path(PR)):
    print('222: PortResources (#101) not in the tree'); sys.exit(0)
s = read(PR)
if 'FindShader' in s:
    print('222: already applied'); sys.exit(0)

old_using = 'using System.IO;\n'
if s.count(old_using) != 1: raise SystemExit('222: PortResources usings not as expected')
s = s.replace(old_using, 'using System.Collections.Generic; ' + TAG + '\nusing System.IO;\n')
anchor = '''		public static UnityEngine.Object Load(string path)
		{
			return Load(path, typeof(UnityEngine.Object));
		}
'''
if s.count(anchor) != 1: raise SystemExit('222: PortResources.Load(string) not found')
s = s.replace(anchor, anchor + f'''
		{TAG}: Shader.Find, falling back to the built-in Resources bundle's shader of that name (the Quest
		// player's ScriptMapper resolves its "Hidden/..." blit shaders from its Resources; our PC player has none of them).
		private static Dictionary<string, Shader> _bundleShaders;

		public static Shader FindShader(string name)
		{{
			Shader found = Shader.Find(name);
			if (found != null)
			{{
				return found;
			}}
			AssetBundle bundle = Bundle;
			if (bundle == null)
			{{
				return null;
			}}
			if (_bundleShaders == null)
			{{
				_bundleShaders = new Dictionary<string, Shader>();
				foreach (Shader shader in bundle.LoadAllAssets<Shader>())
				{{
					if (shader != null && !_bundleShaders.ContainsKey(shader.name))
					{{
						_bundleShaders.Add(shader.name, shader);
					}}
				}}
			}}
			_bundleShaders.TryGetValue(name, out Shader fromBundle);
			if (fromBundle == null)
			{{
				Debug.LogWarning("[PortResources] shader '" + name + "' is neither in the player nor in " + BundleFile);
			}}
			return fromBundle;
		}}
''')
write(PR, s)

n = 0
root = os.path.join(SRC, 'Footlong')
for f in sorted(glob.glob(os.path.join(root, '**', '*.cs'), recursive=True)):
    if os.path.basename(f) == 'PortResources.cs': continue
    t = open(f, encoding='utf-8').read()
    t2, k = re.subn(r'(?m)^([^\n]*?)\bShader\.Find\(("[^"\n]*")\)([^\n]*)$',
                    lambda m: f'{m.group(1)}global::Footlong.PortCompat.PortResources.FindShader({m.group(2)}){m.group(3)} {TAG}', t)
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(t2); n += k
if n < 7: raise SystemExit(f'222: only {n} Shader.Find sites (expected the 4 SosigDamageRenderer ones and more)')
print(f'222: PortResources.FindShader + {n} Shader.Find sites')
