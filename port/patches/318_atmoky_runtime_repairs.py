"""atmoky.truespatialfmod.runtime (atmoky trueSpatial for FMOD, the managed side): what Rewind's recovery got wrong.
Needs the assembly in the tree (rewind decompile --assembly atmoky.truespatialfmod.runtime, as Oculus.Haptics #190);
exits quietly without it. Rewind: 25 bodies with native code, 24 recovered completely, 1 with gaps.

1. AtmokyOcclusionProbeGroup..ctor (0x49978B4): field initializers (maxNumberOfHits 100 at +0x3C, occlusionLayerMask
   -1 via LayerMask.op_Implicit at +0x40, parameterMaxValue 1.0 at +0x54, occlusionSensitivity 50.0 at +0x68), the
   MonoBehaviour constructor, then `if (probes == null)` a list of eight probes. Each probe is
   `new AtmokyOcclusionProbe(position)` with the constructor (0x499766C: object ctor, store position) inlined: the
   object constructor, then the position stored at +0x10/+0x18 (e.g. 0x49979A0..0x49979AC: (1, 1) and 1.0). Rewind
   wrote a parameterless `new AtmokyOcclusionProbe()` plus a position store; the class has no parameterless
   constructor (CS7036 x8). Same eight positions, through the real constructor.
2. AtmokyVersionCheck.OnRuntimeInitialized (0x4998A14): the three catch handlers (LSDA: one landing pad 0x4998C9C;
   class checks 0xA3C3798 DllNotFoundException, 0xA3C37B0 EntryPointNotFoundException, 0xA3C37C8 Exception) store the
   caught exception into IL2CPP's active-exception slots (`str w8, [sp, #0x28]` counter, an indexed frame store) -
   bookkeeping for a rethrow that none of the handlers does; Rewind left it as three __Rewind.Effect stores and a
   counter. Written as the three catch clauses with the same messages (literals 0xA3C37A0/7A8, 0xA3C37B8/7C0,
   0xA3C37D0) and Debug.LogError (0x99DC9D4). The try block is unchanged: Debug.Log of the runtime version, and
   Debug.LogWarning (0x99D8664) unless it is exactly 2.1.6 (cmp w21,#2 / w20,#1 / w19,#6 at 0x4998B28..0x4998B3C).
AtmokyOcclusionProbeGroup.Update (0x4997F2C) was compared at the arithmetic: per probe the summed AtmokyOccluder
occlusion clamped to [0, 1], Math.Min / Math.Max (0x4998500 / 0x4998514), the mean over Enumerable.Count(probes)
(scvtf at 0x4998548), and the sensitivity blend picked with fcsel hi at 0x4998598 - as recovered. The remaining small
bodies (AtmokyOccluder, AtmokyOcclusionProbe accessors, updateReferenceObject, activeAudioListener, the
Atmoky.Platform P/Invokes into "atmokyTrueSpatial") were read, not compared instruction by instruction.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

N = 318
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
ASM = 'atmoky.truespatialfmod.runtime'
if not os.path.isdir(path(ASM)):
    print(f'{N}: no {ASM} in the tree - nothing to do'); sys.exit(0)

# 1. the probe group's default probes
P = f'{ASM}/AtmokyOcclusionProbeGroup.cs'
s = read(P)
if _resolve(s, TAG) not in s:
    pat = re.compile(r'(\t+)AtmokyOcclusionProbe (\w+) = new AtmokyOcclusionProbe\(\);\n\t+\2\.position = (new Vector3\([^;]*\));\n')
    hits = pat.findall(s)
    if len(hits) != 8:
        raise SystemExit(f'{N}: expected 8 default probes in AtmokyOcclusionProbeGroup, found {len(hits)}')
    s = pat.sub(lambda m: f'{m.group(1)}AtmokyOcclusionProbe {m.group(2)} = new AtmokyOcclusionProbe({m.group(3)}); {TAG}: the inlined constructor\n', s)
    write(P, s)
    print(f'{N}: AtmokyOcclusionProbeGroup - default probes through AtmokyOcclusionProbe(Vector3)')
else:
    print(f'{N}: AtmokyOcclusionProbeGroup already applied')

# 2. the version check's catch handlers
P = f'{ASM}/AtmokyVersionCheck.cs'
s = read(P)
if _resolve(s, TAG) not in s:
    if s.count('__Rewind.Effect(') != 3 or _resolve(s, _anchor('A1:25:1:1:42:fc47e26ed1ca227c:fc47e26ed1ca227c3ffa63b9:a7069509b55de9f26aee7d54')) not in s:  # anchor: 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized
        raise SystemExit(f'{N}: AtmokyVersionCheck.OnRuntimeInitialized is not the recovered text')
    for lit in (_anchor('A1:39:1:15:52:f3239707a1e2e093:f3239707a1e2e093073c9954:a51c61a6ee4e8af982d28d48'), _anchor('A1:66:1:13:46:054a65586fca11e4:054a65586fca11e421bf6256:941a69431f26cdba9b202f17'),  # anchor: 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized; 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized
                _anchor('A1:68:1:13:67:50b754ed83099dbb:50b754ed83099dbb4fafc622:ef4f98dee330cbb50951eb92'),  # anchor: 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized
                _anchor('A1:86:1:13:69:d39df4967fa8a63d:d39df4967fa8a63d1fd4435f:74c4979b842fb53082eb08c8'),  # anchor: 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized
                _anchor('A1:88:1:13:107:ca29c4ca378d9475:ca29c4ca378d9475f81630cb:5151e36ffd2b790a01a36cbe'),  # anchor: 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized
                _anchor('A1:78:1:22:30:f2d5cabbaa1c4643:f2d5cabbaa1c4643ffc64d3a:85d5bfa5f7b49492b24331a3'), _anchor('A1:40:1:3:40:46a7f38d2690c8c3:46a7f38d2690c8c34d5dfaf6:98d7544ec727d4253d2ca58b')):  # anchor: 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized; 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized
        if s.count(_resolve(s, lit)) != 1:
            raise SystemExit(f'{N}: AtmokyVersionCheck: {lit!r} x{s.count(_resolve(s, lit))}')
    body = f'''	[RuntimeInitializeOnLoadMethod]
	private static void OnRuntimeInitialized()
	{{
		try
		{{
			int num2 = atmokyTrueSpatialFMOD_GetMajorVersion();
			int num3 = atmokyTrueSpatialFMOD_GetMinorVersion();
			int num4 = atmokyTrueSpatialFMOD_GetPatchVersion();
			Debug.Log($"Atmoky TrueSpatial FMOD Version: {{num2}}.{{num3}}.{{num4}}");
			if (num2 != 2 || num3 != 1 || num4 != 6)
			{{
				Debug.LogWarning("Atmoky TrueSpatial FMOD version mismatch. Expected version: " + $"{{2}}.{{1}}.{{6}}, but found runtime version: " + $"{{num2}}.{{num3}}.{{num4}}. Please make sure you have the correct version of the " + "Atmoky TrueSpatial FMOD runtimes imported. You can reimport the runtimes via atmoky -> Import Runtimes.");
			}}
		}}
		catch (DllNotFoundException ex) {TAG}: three catch clauses; IL2CPP's active-exception slots dropped
		{{
			Debug.LogError("Failed to load the atmokyTrueSpatial library: " + ex.Message + ". Make sure you imported the Runtimes via atmoky -> Import Runtimes");
		}}
		catch (EntryPointNotFoundException ex2)
		{{
			Debug.LogError("Failed to find a required function in the atmokyTrueSpatial library: " + ex2.Message + ". You might have older version of the runtimes, please re-import the runtimes via atmoky -> Import Runtimes");
		}}
		catch (Exception ex3)
		{{
			Debug.LogError("An unexpected error occurred: " + ex3.Message);
		}}
	}}
'''
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:25:1:1:42:fc47e26ed1ca227c:fc47e26ed1ca227c3ffa63b9:a7069509b55de9f26aee7d54'))), body)  # anchor: 1 line(s) of AtmokyVersionCheck.cs, AtmokyVersionCheck.OnRuntimeInitialized
    write(P, s)
    print(f'{N}: AtmokyVersionCheck - catch clauses')
else:
    print(f'{N}: AtmokyVersionCheck already applied')
