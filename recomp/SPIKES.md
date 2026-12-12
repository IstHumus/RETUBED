# RETUBED converter: spikes S1 / S3 / S4 (wp-pipeline)

Machine: 16 logical CPUs, 96 GB RAM, Windows 11, Python 3.12, .NET runtimes 8/9/10 (no .NET SDK). Scratch outputs are in
`_analysis/work/pipeline/` (git-ignored). Rewind measurements: `_analysis/work/pipeline/spike_rewind.py`, one JSON line per
run in `runs.jsonl`, table by `runs_table.py`. Other agents were working at the same time, so wall times are upper bounds.

## S1 Determinism: PASS (Rewind output is byte-identical; one path leak, pinned)

How the tracked `_analysis/v200584/rewind_out/src` was made:
- Tool: Rewind 0.1.240 (`rewind.exe` ProductVersion `0.1.240+bf1fba362e460f25f073bc2e0f61ee553490935b`), GitHub release
  `v0.1.240`, asset `Rewind-main-Portable.zip` (73,569,451 bytes, SHA-256 `230E4CDE...4778`, = `_analysis/rewind.zip`),
  unpacked to `_analysis/rewind/`; the CLI is `current/rewind.exe` (SHA-256 `E91B2C30...FA93`).
- Input: the APK itself (`v200584/com.rustltd.h3vr2.apk`, 111,035,720 bytes, SHA-256 `E2859C07...8363`); Rewind reads
  `lib/arm64-v8a/libil2cpp.so` and `global-metadata.dat` inside it. (`game files/` holds the older v200551 APK.)
- Command per group, cwd = the Rewind folder: `rewind decompile <apk> -o <dir> --csharp 9 --assembly A [--assembly B ...]`
  - 8 studio assemblies in one run (HANDOFF §5) -> `rewind_out`; `--assembly Assembly-CSharp` -> `rewind_out_acs`;
  - third-party scoped runs: the tweening library + Modules, the four Sirenix, Loc.Runtime, PhysicsCreator, Haptics,
    LoopScrollRect.Runtime, the three the Markdown component, spatial-audio plugin; each run's `src/<Assembly>/` copied into `rewind_out/src`.
  - no post-step, no hand edit on the Rewind tree (proved below).

Results (fresh runs into scratch, every file compared byte for byte with the tracked tree):

| Test | Result |
|---|---|
| Footlong.Damage alone (small, 7 files), twice | identical to tracked, identical run to run |
| Footlong.Content.Definitions alone (mid, 205 files), twice | identical, identical run to run |
| Footlong alone (1,336 files), default threads and `--threads 4` | identical (thread count does not change output) |
| the 8-assembly studio group in one run (1,761 files) | identical |
| each of the other 18 assemblies alone | identical, except Markdig (3 of 321 files) |
| rebuilt stub DLLs (BrainCloud, the headset vendor.*) from three different scoped runs | byte-identical |

- Scoping does not change an assembly's output: an assembly decompiled alone equals the same assembly from a group run.
  So the converter may group or split assemblies freely (memory / time trade-off only).
- No timestamps, GUIDs, or ordering differences anywhere.
- The one difference: where ILSpy (inside Rewind) fails on a method it writes a comment naming the rebuilt DLL by its
  absolute path, i.e. the `-o` folder (4 lines in 3 Markdig files: `LinkHelper.cs`, `FencedBlockParserBase_1.cs`,
  `CharIteratorHelper.cs`). The tracked tree has the path of an old work folder (with the user name) there. Pinned:
  `convert.py` replaces the run folder with the token `<rewind-out>` after each run. No effect downstream: patch 181
  replaces every Markdig file, and port/src has no such comment.
- Locale: this machine is en-US. A run with `DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1` (Footlong + Content.Definitions,
  1,541 files) is byte-identical too, so `convert.py` runs Rewind in invariant culture: a German or French Windows
  cannot turn `1.5f` into `1,5f`. Not tested: another physical machine / CPU (Rewind is managed code; nothing seen
  that depends on the machine).
- To pin: Rewind version by exe hash (done in `supported.json`), `--csharp 9`, invariant culture, any thread count.

## S3 Resources: a scoped Rewind run needs about 5 GB; the whole recovery fits a 16 GB machine

Every scoped run, whatever the assembly, peaks at 3.4 to 4.8 GB private memory (Rewind loads and analyzes the whole
169 MB binary and 21 MB metadata each time; the per-assembly part is small). Threads hardly matter (Footlong: 4.7 GB at
16 threads, 4.5 GB at 4). The 8-assembly group peaks at 4.65 GB, the same as Footlong alone.

| Assembly (scoped run) | Wall | Peak private | Source out |
|---|---|---|---|
| Footlong | 63 s | 4.71 GB | 14.4 MB |
| 8 studio assemblies, one run | 70 s | 4.65 GB | 16.5 MB |
| Footlong.Content.Definitions | 38-39 s | 3.96-4.30 GB | 0.70 MB |
| FootlongAI | 40 s | 4.16 GB | 0.46 MB |
| Footlong.Ballistics | 37 s | 4.49 GB | 0.70 MB |
| Footlong.Content.System | 36 s | 4.79 GB | 0.18 MB |
| Footlong.Save / .Damage / .Platforms.Meta | 35-38 s | 3.4-4.5 GB | < 0.1 MB |
| Assembly-CSharp | 35 s | 4.45 GB | 0.02 MB |
| the tweening library / Tween.Modules | 40 s / 68 s* | 4.34 / 3.81 GB | 0.74 / 0.09 MB |
| Loc.Runtime | 78 s* | 3.82 GB | 0.54 MB |
| Sirenix.Serialization / Utilities / Attributes / Config | 56* / 34 / 34 / 30 s | 4.2-4.5 GB | 1.62 / 0.82 / 0.17 / 0.01 MB |
| PhysicsCreator / Haptics / LoopScrollRect | 35 / 30 / 37 s | 4.2 / 3.6 / 4.7 GB | 0.45 / 0.04 / 0.17 MB |
| the Markdown component Markdig / Highlight / MarkdownSupport | 36 / 33 / 34 s | 4.1-4.4 GB | 1.48 / 0.03 / 0.07 MB |
| spatialaudio.spatialaudio.runtime | 35 s | 3.84 GB | 0.02 MB |

(* = measured while a compile ran beside it.) Disk: each run also writes all 138 rebuilt DLLs (14 MB); the converter
keeps only what it needs and deletes the run folder.

Estimate for a 16 GB machine: no assembly needs scoping beyond one assembly per run; the largest (Footlong) needs
< 5 GB, so even with a browser open it fits. The whole game in one run does not (> 86 GB). With the 10 groups of
`supported.json` the recovery is 10 runs: measured 489 s (8.1 min) here, peaks 3.6-4.6 GB; on a 4-core laptop expect
2-3x (15-25 minutes). The `--min-free-gb` watchdog (default 1.5 GB) stops Rewind before the machine starts swapping,
with a clear message. Rest of the pipeline, measured in `convert.py`: sanitize 17 s, patch 486 s (8.1 min; the
compiler-guided patches take 6 of it: 022 86 s, 029 57 s, 028 56 s ...), compile 26 s, ilpp 10 s. Whole code half:
about 17 minutes here, so roughly 35-50 minutes on a 16 GB / 4-core machine (target "< 1 hour": met, not measured on
such a machine). Peak memory of the later stages is far below Rewind's (csc compiling Footlong: 1.87 GB peak, 6 s).
Disk: work folder about 0.5 GB (recovered + sanitized + patched trees ~ 3 x 25 MB, rebuilt DLLs, compile output).

## S4 Hidden state

### Finding 1: port/src is not reproducible from a fresh run at HEAD (fails at patch 181)

A fresh replay into scratch with today's tools (`_analysis/tools/subtree_pipeline.py`, the real Unity gate) stops at
`181_Markdig_reference_source.py`: "types of the recovered assembly the source lacks: [... PortRaw_MarkdownLib_...]".
Cause: the compiler-guided patch 028 writes `Footlong/PortCompat/PortRaw.cs` into every assembly in `ugate.ORDER`.
At the last from-scratch replay (baseline `d719965`, BOARD.md) ORDER held 16 assemblies; the waves since added
the physics-hull tool, Haptics, LoopScrollRect, the three the Markdown component, and spatial-audio plugin to `ugate.THIRD_PARTY` and patched port/src
incrementally, so 028 never ran on them in port/src (they have no PortRaw.cs there), but a fresh run gives them one and
181 refuses it. The converter pins the list the compiler-guided patches see to the baseline 16
(`supported.json` `patch.guided_order`, `recomplib/ugate_shim.py`). Proper fix for the lead: give the
compiler-guided patches (028 ... 058) that fixed list instead of `ugate.ORDER` (e.g. a `GUIDED_ORDER` constant in
ugate.py that they use), so a later third-party assembly never changes what they do; then `apply_all.py --fresh`
works again.

### Finding 2: with that pin, the editor-free pipeline reproduces port/src exactly

`convert.py` from the APK (Rewind -> sanitize -> all 272 patches, the 11 compiler-guided ones through
`recomplib/ugate_shim.py` with no Unity project) into `_analysis/work/pipeline/conv/patch/project/Assets/Recovered`:
**2,917 files, byte-identical to port/src** (0 only-in-one, 0 differ). So there is no uncaptured hand edit in port/src,
none in the Rewind tree (S1), and the compiler-guided patches give the same result with the player's references,
player defines, and the .NET Standard reference set as with the editor project's response files.


### Inventory (every input that is not the APK and not a file we wrote)

| Input | Used by | Today on this machine | User's machine gets it from | Only here? |
|---|---|---|---|---|
| Rewind 0.1.240 | recover | `_analysis/rewind` (unpacked release zip) | pinned GitHub release zip, hash-checked | no |
| `libil2cpp.so`, `global-metadata.dat` | patch 073 (`gamever.LIBIL2CPP`), literal tables | `_analysis/game_v200584/` | the APK (unpack stage; same bytes) | no |
| Response files `unity/PortT3/Library/Bee/.../*.rsp` | compiler-guided patches 028 029 030 032 033 035 036 054 055 056 058 (via `ugate.py`) | written by the Unity editor | not needed: `recomplib/ugate_shim.py` + `recomp/assemblies.json` (derived once from the player build's rsp, names only) | yes (editor output) |
| Unity's csc (Roslyn 4.3.1, `Editor/Data/DotNetSdkRoslyn`) | ugate, Unity build | editor install | NuGet `Microsoft.Net.Compilers.Toolset` 4.3.1 (proposed, not yet fetched) or 5.12.0 (on disk, tested) | editor copy only |
| .NET Standard 2.1 reference set (`Editor/Data/NetStandard`) | compile (one CS0165 without it) | editor install | NuGet `NETStandard.Library.Ref` 2.1.0 (proposed) | editor copy only |
| UnityEngine modules + package DLLs (Entities, Collections, URP, Input System, XRI, ...) | compile references | `unity/PortRun/Builds/PortTest/PortTest_Data/Managed` | the prebuilt player we ship (its Managed folder) | no |
| IVT-widened Entities / Collections / URP | compile (CS0122 without) | `unity/PortRun/Packages/*` (untracked; made by `embed_packages_ivt.py` from the package cache) | inside the prebuilt player's DLLs | the package sources: yes |
| Stub assemblies BrainCloud, BrainCloudPlugin, Vendor.Platform, Vendor.VR | compile references; player | `Assets/Plugins/RewindStubs` (Rewind DLLs + QuietStubs) | the APK via Rewind (recover stage keeps them in `recover/stubs`); QuietStubs needs Mono.Cecil | no |
| Rewind's rebuilt DLLs of the game assemblies | ugate fallback when a dependency does not compile yet | `_analysis/v200584/rewind_out/assemblies` | the APK via Rewind (`recover/assemblies`) | no |
| AudioUnity, AudioUnityResonance, AudioUnityHaptics | compile references (Footlong, Content.Definitions ...) | player Managed (built from audio-engine integration 2.03.12 + `port/vendor_patches/patch_audio_for_unity.py`) | prebuilt player, if audio-engine's license allows shipping it; else the user installs audio-engine integration (account) | no |
| Entities source generators (`com.unity.entities` 1.4.2) | compile of FootlongAI, Ballistics (and the analyzers of 7 studio assemblies) | `unity/PortRun/Packages/com.unity.entities/Unity.Entities/SourceGenerators` | the package tarball from Unity's public registry, pinned (proposed) | no |
| `Unity.SourceGenerators` (MonoScript table) | compile (internal class `UnitySourceGeneratedAssemblyMonoScriptTypes_v1`, 2 methods, per studio assembly) | editor install | none outside the editor; without `--gen-unity` that one internal type is missing. Whether a player needs it: lead's swap test. Fallback: generate the same table in Python (format is simple), or keep Rewind's recovered copy | yes |
| IL post-processors: `Unity.Burst.CodeGen`, `Unity.Collections.CodeGen`, `Unity.Entities.CodeGen` | ilpp stage | `unity/PortRun/Library/ScriptAssemblies` (the editor compiled them from the packages' source) | compile them from the package tarballs (source is in com.unity.burst / collections / entities) - not done yet | the DLLs: yes |
| `Unity.CompilationPipeline.Common` (the ILPP interface) + Unity's ILPP runner | ilpp stage | editor install | our host `recomp/tools/ilpp/IlppHost.cs` + a stand-in written from the API names (`CompilationPipelineCommon.cs`) + a one-attribute `UnityEditor.CoreModule` stand-in | no longer needed |
| Mono.Cecil (com.unity.nuget.mono-cecil 1.11.6), Unity.Burst.Cecil (com.unity.burst 1.8.27), Unity.Cecil.Awesome (com.unity.entities) | loaded by the post-processors | package cache / embedded package | the same package tarballs (pinned) | no |
| Odin Serializer source rev ba19025 | patches 135/137/138 (bodies already in `port/patches/*.cs.txt`) | `_analysis/v200584/scratch_sirenix/oss_*` | our repo (tables) | not needed at run time |
| Markdig 8e22754, LoopScrollRect cb18906 | patches 181/184, 180 (source in tables) | tables in `port/patches` | our repo | no |
| the haptics SDK 83 source | patch 194 (one method body, in the patch) | in the patch | our repo | no |
| Game-derived data committed in `port/patches` | 050/064 string literal tables, 284 literals, 185 Highlight resource (205,962 APK bytes, base64), 074 hand poses, 134/184 assembly attributes, 069 hand edits, 150/151 the physics-hull tool bodies | `port/patches` | today our repo; could be generated from the APK by the converter (the generators exist: `make_tables.py`, `handposes.py`, `AsmAttrsCs`) - an export question for the lead | no |
| Python, .NET runtime | everything | 3.12 / 8-10 | user installs: Python 3.8+ (stdlib only; tested 3.12), .NET 6+ runtime for csc 4.3.1 (10+ for 5.12) | no |

## Compile without the editor: works, API-identical to Unity's own compile

`recomp/dev/compile_tree.py` (same code as convert.py's compile stage) compiled the current `port/src` with:
csc from Unity's DotNetSdkRoslyn (Roslyn 4.3.1), references from the player's Managed folder, the .NET Standard 2.1
reference set, the Entities source generators, Unity's MonoScript generator, and the tree placed at
`<project>/Assets/Recovered` as Unity has it. Compared with the DLLs the Unity player build compiled (before IL
post-processing, `unity/PortRun/Library/Bee/artifacts/1900b0aP.dag/*.dll`) by `recomp/tools/MetaSurface.cs`
(System.Reflection.Metadata): **22 of 23 assemblies have an identical full metadata surface** (every type, field,
method with signature, property, event, private, and compiler-generated ones included; same method counts). The 23rd,
Assembly-CSharp, differs only by `Readme` / `Readme.Section`, Unity's project-template script in
`unity/PortRun/Assets/TutorialInfo`, which is not game code. Bytes differ (the PDB path in the debug directory).

Findings:
- Unity's source order is ordinal ignore-case; with another order the MonoScript table's bytes differ.
- **Reference set matters**: against the player's Mono class libraries (mscorlib.dll ...) instead of the .NET
  Standard 2.1 reference assemblies, one error appears: `Footlong/Footlong/VendOS/WienRpedia/WienRPediaTextGlitcher.cs(188,69):
  CS0165 unassigned local 'enumerator5'` (definite assignment of an imported struct depends on its private fields).
  So the converter needs Microsoft's netstandard 2.1 reference set (NuGet `NETStandard.Library.Ref` 2.1.0, MIT; the
  editor's copy is from dotnet/standard commit a5b5f2e1).
- Roslyn 5.12.0 (`Microsoft.Net.Compilers.Toolset`, already on disk) also compiles all 23 with 0 errors; differences
  from Unity's compile are compiler-private only: `<PrivateImplementationDetails>` nested types `assembly` instead of
  `private`, string-switch hashing (`ComputeStringHash` gone in 2 assemblies), `modreq(InAttribute)` on ref-readonly
  local functions (87 in Footlong). Same public API. Roslyn 4.3.1 is the faithful choice. A whole conversion with
  5.12.0 as the only compiler (patch stage included, so the compiler-guided patches saw 5.12's diagnostics) still
  gives a patched tree **byte-identical to port/src** (`_analysis/work/pipeline/conv512`), so the toolset version only
  affects those private details of the DLLs, not the source.
- **IL post-processing (ILPP), reproduced without the editor.** Unity runs IL post-processors after csc. Pre- vs
  post-ILPP (both Unity's): 18 assemblies unchanged; changed: FootlongAI +72 methods, Footlong.Ballistics +144,
  Footlong +16, Footlong.Content.Definitions +5, Assembly-CSharp +5 (Entities `AssemblyTypeRegistry`, job reflection
  `__JobReflectionRegistrationOutput__*.EarlyInit`, Burst direct-call wrappers, `$BurstDirectCallInitializer`).
  `recomp/tools/ilpp/IlppHost.cs` loads the three post-processor assemblies (Burst, Collections, Entities CodeGen),
  sorts them by type name (Unity names Burst's `zzz...` so it runs last), and runs them in a chain; it needs only our
  stand-in for `Unity.CompilationPipeline.Common` (same public API, 80 of 80 surface lines, written from the names),
  a one-attribute stand-in for `UnityEditor.CoreModule`, Cecil from the packages, and the player's Managed folder - no
  editor files. Result: **all 23 DLLs in the converter's output have the same full metadata surface and method counts
  as the player's shipped Managed DLLs** except Assembly-CSharp's template `Readme`; 20 of 23 have the same file size.

### End-to-end result (convert.py, this machine)

Final run from an empty work folder (`_analysis/work/pipeline/conv_final`, 1,030 s: recover 421, sanitize 15, patch 550,
compile 31, ilpp 10), checked by `recomp/dev/prove.py`:

| Check | Result |
|---|---|
| recover vs tracked `rewind_out/src` | 2,897 files, identical except the 4 normalized path comments (S1) |
| patch vs `port/src` | 2,917 files, byte-identical |
| compile vs Unity's pre-ILPP DLLs (Bee `1900b0aP.dag`) | 22/23 identical full surface; Assembly-CSharp: template `Readme` only |
| compile + ilpp vs `PortTest_Data/Managed` | 22/23 identical full surface and method counts; Assembly-CSharp: `Readme` only |
| compile twice | 23 DLLs byte-identical (deterministic) |
| re-run with nothing changed | every stage "up to date" in 4 s (manifest hashes) |
| output DLLs | no local path inside (paths mapped to `/recomp/...`; source paths `Assets/Recovered/...` as Unity's) |
| wrong APK (v200551 in `game files/`) | refused at verify with both hashes |

"User" configuration, also from an empty work folder (`conv_user`, 1,063 s): Roslyn 5.12.0 only, no Unity MonoScript
generator (the two pieces a user cannot get the editor's copy of). Patched tree: **byte-identical to port/src** again.
DLLs: same public API; the full surface differs only by (a) the missing internal MonoScript table type (2 methods per
assembly), (b) Roslyn 5.12's private codegen details (above), (c) the numeric suffix of Burst's generated wrapper
names (`__codegen__OnUpdate_00000086$BurstDirectCall`), which comes from metadata tokens and so moves with (a)/(b).
With Roslyn 4.3.1 and a MonoScript table generator of our own, the user's output should equal the editor's exactly.

## convert.py today

```
python recomp/convert.py <apk> --work <dir> --out <dir> --rewind <unpacked Rewind zip> --player <player Managed>
    --roslyn <csc folder> --netstandard <ref dir> [--netstandard ...] --gen-entities <dir> [--gen-unity <dir>]
    [--ilpp-codegen <dir> --ilpp-probe <dir> ...] [--stages a,b] [--force a,b] [--threads N] [--min-free-gb G]
```
Stages verify, unpack, recover, sanitize, patch, compile, ilpp; each records its input fingerprint and output digest in
`<work>/manifest.json` and is skipped when both still hold. Files:
- `recomp/convert.py` the CLI and the stages; `recomp/supported.json` APK hash, Rewind pin, and groups, the guided order;
  `recomp/assemblies.json` per-assembly compile description (made by `recomp/dev/derive_assemblies.py` from a Unity
  player build's response files: defines, options, reference names, generator groups - no paths).
- `recomp/recomplib/`: `procmon.py` (time, peak memory, low-memory watchdog), `manifest.py`, `compile.py`,
  `ugate_shim.py` + `patchrun.py` (runs each port patch unmodified, with `PORT_SRC` / `PORT_REPORTS` and `gamever`
  pointed at the work folder; no change to port/patches or `_lib.py` was needed: `_lib.py` already honors
  `PORT_SRC`), `dotnet.py` (finds the runtime and csc, builds our helper tools without an SDK).
- `recomp/tools/`: `MetaSurface.cs` (metadata comparer, System.Reflection.Metadata only), `ilpp/` (IL post-processor host
  and the two stand-ins).
- `recomp/dev/`: `compile_tree.py`, `tree_compare.py`, `run_ilpp.py`, `prove.py` (the checks above), `derive_assemblies.py`.

The proof on this machine (`_analysis/work/pipeline/run_conv.sh` holds the long argument list with this machine's
folders; Git Bash):
```
bash _analysis/work/pipeline/run_conv.sh <work> verify,unpack,recover,sanitize,patch,compile,ilpp
python recomp/dev/prove.py --work _analysis/work/pipeline/<work> --out _analysis/work/pipeline/<work>_out \
    --roslyn "<Unity 6000.3.3f1>/Editor/Data/DotNetSdkRoslyn" --port-src port/src \
    --managed unity/PortRun/Builds/PortTest/PortTest_Data/Managed --pre-ilpp unity/PortRun/Library/Bee/artifacts/1900b0aP.dag
```

Requirements for a user: Windows (Rewind's portable build), Python 3.8+ standard library (tested 3.12), the .NET 6+
runtime (csc 4.3.1 runs on it; the 5.12 toolset needs .NET 10), about 6 GB free RAM, 1 GB disk for the work folder.
No .NET SDK and no Unity editor.

## Licenses (not legal advice)

| Item | License (as found) | Redistribute in our repo? | Plan |
|---|---|---|---|
| Rewind 0.1.240 | Apache-2.0 + NOTICE (`_analysis/rewind/current/licenses`) | allowed with NOTICE, but 73 MB | fetch the pinned release zip at install, hash-checked |
| Roslyn `Microsoft.Net.Compilers.Toolset` | MIT | allowed | fetch pinned from NuGet |
| `NETStandard.Library.Ref` 2.1.0 | MIT | allowed | fetch pinned from NuGet |
| com.unity.entities / collections / burst, com.unity.nuget.mono-cecil (generators, CodeGen sources, Cecil) | Unity Companion License (Mono.Cecil itself MIT) | not ours to host; use with Unity projects | fetch pinned tarballs from Unity's public registry |
| Unity.SourceGenerators, Unity.ILPP.Runner, Unity.CompilationPipeline.Common | Unity editor EULA | no | not used: optional generator skipped, ILPP host + stand-in are ours |
| Unity runtime + package DLLs in the player | Unity terms (T3) | as part of the prebuilt player only | wp-player |
| audio-engine integration (AudioUnity*.dll references) | audio-engine EULA | open question | needed as compile references; prebuilt player or user download (needs an the project's site account) |
| Odin Serializer (patches 135-138) | Apache-2.0 (license kept in port/patches) | yes, with license | in patches |
| Markdig (181/184) | BSD-2-Clause | yes, with notice | in patches |
| LoopScrollRect (180) | MIT | yes, with notice | in patches |
| the haptics SDK 83 (one body in 194) | MIT according to recomp/player/SPIKES.md (facebook/meta-haptics-sdk); the Unity package's own license file not checked here | likely yes | confirm in the patch audit (R1) |
| the physics-hull tool, spatial-audio plugin managed, Sirenix / tweening / localization libraries recovered bodies, hand edits, literal tables, Highlight resource bytes | the game's / vendors' | no (R1) | patch audit; tables could be generated from the APK at convert time |
| Our code (recomp/, patches' logic, tools) | ours | yes | license choice pending (RELEASE_PLAN §9) |

## Blockers and asks

1. Fix (or bless) the pinned guided order: change `ugate.py` / the compiler-guided patches to a fixed 16-assembly list
   (Finding 1). Until then `apply_all.py --fresh` fails at 181 for everyone, including us.
2. Downloads to approve (pinned, public, into `_analysis/work/pipeline/`): `Microsoft.Net.Compilers.Toolset` 4.3.1 and
   `NETStandard.Library.Ref` 2.1.0 (NuGet, to prove they equal the editor's copies), and the com.unity.entities 1.4.2 /
   collections 2.6.2 / burst 1.8.27 / nuget.mono-cecil 1.11.6 tarballs (to build the generators' and the three
   CodeGen DLLs' source without the editor). Today those come from this machine's Unity install / PortRun project.
3. The runtime swap test (lead): our `--out` DLLs are surface-identical to the shipped ones; the run that matters is
   the player with them swapped in. Candidates: `_analysis/work/pipeline/conv_final_out/` (editor's csc + generators,
   the faithful set) and `_analysis/work/pipeline/conv_user_out/` (Roslyn 5.12, no MonoScript table: tells whether a
   player needs that table).
4b. Next code work (mine, if wanted): a MonoScript-table generator in Python (removes the last editor-only compile
   input), compiling the three CodeGen DLLs from package source, the tool bootstrap (fetch + hash-check Rewind, Roslyn,
   NETStandard.Library.Ref, the Unity package tarballs).
4. Stub assemblies for the player (BrainCloud, the headset vendor.*) come from the APK (recover keeps them in `recover/stubs`) and
   need QuietStubs (Mono.Cecil) before they go into a player: an "assemble" stage, with wp-player.
5. AudioUnity*.dll: decide where a user's compile references come from (license).

## Round 2 (2026-12-08 evening): HEAD re-validation, fresh-replay fix, no-Burst ILPP, bootstrap, one command, tests

HEAD moved three times during this round (282 -> 293 -> 294 patches: #500-508, #540-541, #509); each proof below was
re-run against the HEAD of its time, the last ones at `4b6f72b` (294 patches).

### 1. HEAD re-validation from the APK: PASS
- `conv_head` (developer player as references, 282 patches): 2,920 files byte-identical to port/src.
- `conv_release` (the release configuration: empty player, bootstrap tools, 294 patches): **2,920 files
  byte-identical to port/src at 4b6f72b**; patch stage 622 s. The new patches needed no converter change (353's
  helper file, 421's table text, 500-509 are plain patches); the converter picks up new patches and re-runs from the
  patch stage on its own (the patch-stage fingerprint covers port/patches).
- One converter bug found and fixed (hidden state, below).

**Finding (hidden state):** the compiler-guided patches need references for the recovered third-party assemblies they
do not compile themselves (the physics-hull tool, Haptics, LoopScrollRect, the Markdown component, spatial-audio plugin). In round 1 they silently came
from the *developer* player's Managed folder, which holds Unity-built game DLLs. Against the empty player (no game DLLs)
Footlong's guided compiles fail on `using Haptics` (CS0234), patch 028 skips MeshCombiner's `List<T>._version`
rewrite and patch 099's hand edit stops ("OLD occurs 0 times"). Fixed in `recomplib/ugate_shim.py`: those references
come from Rewind's rebuilt DLLs of the APK (`<work>/recover/assemblies`), as the editor project's RewindStubs do.

### 2. `apply_all --fresh` fix: `recomp/dev/ugate_guided_order.diff` (for the lead to apply)
ugate.py only (`git apply --check` passes at 4b6f72b): `ORDER` (what the 11 compiler-guided patches import) becomes the
pinned 16-assembly list of their last from-scratch replay; the full list becomes `ALL`, used by `python ugate.py`
itself; `compile_asm(..., order=None)` defaults to `ORDER`, `main()` passes `ALL`. No patch changes.
Proof: a full replay with the **real Unity gate** (unity/PortT3 response files, Unity's csc) and the modified ugate.py
run in its place (`convert.py --ugate file:<modified ugate.py>`; `recomplib/patchrun.py` executes it as
`_analysis/compile_gate/ugate.py`): all **294** patches applied, none failed; **2,920 files byte-identical to port/src** at 4b6f72b, and again at b3e3193 with the diff regenerated against ugate.py's new local-paths header (patch stage 520-675 s; the tree digest 9954775E... equals the editor-free run's). Without the change the same replay stops at patch 181 (round 1).

### 3. No-Burst IL post-processing; the swap-test DLL set
- Choice: **run only the Entities and Collections post-processors; never Burst's** (default; `--ilpp-burst fallback`
  runs Burst's with UNITY_BURST_ENABLE_MANAGED_FALLBACKS_IN_PLAYER_BUILDS=1 for whoever wants it). Why: Burst's adds
  nothing the game needs on Mono (its direct-call stubs only redirect to Burst code that the empty player's
  lib_burst_generated.dll does not contain), and with it a player without matching Burst code recurses (wp-player
  2.5.4); the fallback variant keeps a stub layer and a call-time check for no gain. Entities' adds the ISystem
  forwarders and type registries the game needs; Collections' adds the job reflection registration Unity's build has.
- Verified on every DLL (MetaSurface, in the ilpp stage and in prove.py): **0** Burst members (`$BurstDirectCall`,
  `$BurstManaged`, `$BurstDirectCallInitializer`, `$PostfixBurstDelegate`); ISystem forwarders `__codegen__On*`:
  FootlongAI **23**, Footlong.Ballistics **47** = **70**, the same per assembly as the Unity-built DLLs. (The "83" of the
  brief counts Unity's 13 `__codegen__OnUpdate$BurstManaged` copies too: 28 + 55 = 83 = 70 + 13.)
- The two post-processor assemblies are **built from the packages' source without the editor**
  (`recomplib/codegen.py`; Unity.Entities.CodeGen 20 files, Unity.Collections.CodeGen 4): same metadata surface as the
  editor's `Library/ScriptAssemblies` copies except the MonoScript table.
- Stubs: our QuietStubs (`recomp/tools/QuietStubs.cs`, built against Mono.Cecil from the package) gives the 4 stubs
  **byte-identical** to the developer build's when only the engine modules are on its resolver path (with the package
  DLLs visible too, Vendor.VR got 11 more inert constructors).
- **Swap-test set**: `_analysis/work/pipeline/conv_release/dlls/` (28 DLLs: 23 game + PortTest.Game + 4 quieted stubs),
  assembled into the playable folder **`_analysis/work/pipeline/conv_release_out/`** (assemble.py: 28 assemblies added,
  86 RuntimeInitializeOnLoad entries, 0 unresolved references, 0 Burst stubs, so no UNITY_BURST_DISABLE_COMPILATION).
  Compiled against **`unity/RecompEmpty/Builds/RETUBED/RETUBED_Data/Managed`** (the empty vendor player built
  2026-12-08 12:24), the .NET Standard 2.1 reference set, Roslyn 4.3.1 (Unity's own csc; the NuGet 4.3.1 is not
  fetched yet), the Entities source generators and post-processor sources from the bootstrap cache; no Unity MonoScript
  generator (editor-only; not needed at run time per wp-player 2.5.5).
- prove.py against the developer player (PortRun, built 19:33, i.e. before #500-509/#540-541 and before the kit's latest
  probes): all 24 assemblies equal in full metadata surface except explained classes: burst (FootlongAI 57 lines,
  Ballistics 123, Footlong 13), monoscript (13-14 per assembly), template (Assembly-CSharp's Readme), changed (types the
  reference predates: PneumaticStation and ResourcePooper 94 lines from #540/#541; PortTest.Game 1,716 lines of newer
  kit code). Compile stage vs Unity's pre-ILPP compile: the same, without burst.

### 4. Bootstrap: `recomp/bootstrap.py` + `recomp/pins.json`
- Pins: Rewind zip (SHA-256 + unpacked-folder digest), Microsoft.Net.Compilers.Toolset 4.3.1 (URL, hash not yet
  pinned), 5.12.0 (hash pinned; fallback), NETStandard.Library.Ref 2.1.0 (URL; editor-folder digest as a local
  alternative), com.unity.entities 1.4.2 / collections 2.6.2 / burst 1.8.27 (optional) / nuget.mono-cecil 1.11.6 (URLs;
  digests of the parts the converter uses). An archive needs its pinned SHA-256; an unpacked folder its pinned part
  digest; a download is refused while the archive hash is unpinned; tgz/zip extraction rejects paths outside the target.
- Offline test (local copies only, nothing downloaded): all required tools in place in 5 s
  (`_analysis/work/pipeline/bootstrap_cache/tools.json`); convert.py `--tools` reads it.
- **Missing for end users (lead: approve and pin):** the archives of Toolset 4.3.1, NETStandard.Library.Ref 2.1.0,
  com.unity.entities 1.4.2, com.unity.collections 2.6.2, com.unity.burst 1.8.27, com.unity.nuget.mono-cecil 1.11.6
  (their SHA-256 can only be pinned after one approved download). Only the Rewind zip and the 5.12 nupkg are pinned by
  archive hash today.

### 5. One command
`python recomp/convert.py <apk> --data <footlong.base.hdog> --work <dir> --out <dir> --tools <tools.json>
--empty-player <player>` runs verify ... stubs, then wp-player's `recomp/player/convert_content.py` (stage `content`)
and `assemble.py` (stage `assemble`), all resumable, and prints a summary (stage, seconds, output hash; also
`<work>/summary.json`).
Proof from an empty work folder (`_analysis/work/pipeline/conv_onecmd`, HEAD 4b6f72b, 294 patches): **1,605 s** =
recover 549, sanitize 19, patch 531, compile 29, ilpp 14, stubs 3, content 438 (8 workers, 8.19 GB), assemble 20;
result a playable folder `conv_onecmd_out/` (263 files; 28 assemblies added, 86 RuntimeInitializeOnLoad entries, 0
unresolved references, 0 Burst stubs). Patched tree byte-identical to port/src; prove.py all pass. A second identical
command: all 10 stages "up to date" in 4.7 s. A kit edit (AsyncGapsProbe.cs) re-ran compile onwards only (66 s).
Determinism note: the DLLs of two work folders differ in about 70 bytes (PE timestamp/MVID, PDB id and checksum) for
the 7 assemblies the Entities source generators touch: the generators name their output after the full source path,
so the PDB (kept in `<work>`, not shipped) differs; metadata and IL are identical (MetaSurface, IL byte counts). The
same work folder gives byte-identical DLLs.

### 6. Tests and proofs
- `recomp/tests/test_recomp.py`: 27 unit tests (manifest, pins, compile description and reference order, path
  normalization, APK refusal, guided order, the patch runner's shim, procmon, bootstrap extraction / pin checks /
  refusals, derive, make_diff); with the other packages' tests 64 pass (`python -m unittest discover -s recomp/tests`).
- `recomp/dev/prove.py --all` reruns: tests, a scoped Rewind run against the tracked tree, the tree proof, the metadata
  proof (explained classes only), the ilpp checks, the stubs check. On `conv_release`: all pass.

### Round 2: open points and asks
- Apply `recomp/dev/ugate_guided_order.diff` (item 2); after that `apply_all.py --fresh` and convert.py's `--ugate real`
  work at HEAD.
- Approve and pin the six archives listed in 4 (one download each); until then end users cannot bootstrap.
- Rebuild the developer player (PortRun) for reference proofs: it predates #500-509, #540/541, and the kit's newest
  probes (prove.py's `--changed` lists what it lacks). Rebuild the empty player too if the kit's non-Game assemblies
  changed since 12:24 (PortTest.Game compiled against it without errors, so its APIs are present).
- Overlap with wp-player: `recomp/player/build_kit_game.py` and `quiet_stubs.py` do what convert.py's compile (PortTest.Game)
  and stubs stages do; convert.py uses its own (one description, one compiler set, Entities post-processing also on
  PortTest.Game like Unity's build). Either can be dropped; both give assemble.py the same file set.
- Cosmetic: Assembly-CSharp's compile logs "missing refs: PortTest.Game" (Unity's response file lists it; it is compiled
  after Assembly-CSharp here and nothing in Assembly-CSharp uses it). Re-deriving with PortTest.Game first would re-run
  every conversion's patch stage, so left for the next description change.
- Not done: running Unity's MonoScript generator outside the editor (not needed at run time per wp-player); Burst AOT
  (bcl.exe) for the game's [BurstCompile] code; a machine with 16 GB / 4 cores for the S3 estimate.

## Round 3 (2026-12-09): the public (vendor-stripped, settings-from-APK) empty player
- Cause of the lead's patch-099 failure: the stripped player has no AudioUnity*.dll, so the compiler-guided patches'
  Footlong compiles failed differently. convert.py now takes audio-engine integration's managed DLLs from `--vendor` when the
  player lacks them (patch and compile stages; also in both fingerprints), and stops before recovery with a clear message
  when neither has them. It reads `recomp_empty_player.json` (settings apk -> applies the APK's settings at assembly
  automatically) and uses `<player>_buildtools` (gen-entities, ilpp-codegen, ilpp-probe) as defaults when no bootstrap
  package folder is given. New `derive` stage (wp-export's recomp/derive) before patch: 7 tables in 1.4 s, all
  byte-identical to port/patches' copies; the patch stage passes them as RECOMP_DERIVED.
- Proof (`conv_decisive`, resumed from patch, HEAD 9a7c17b, 294 patches): patched tree **2,920 files identical to
  port/src**; 0 Burst stub members, 70 forwarders; stubs byte-identical; prove.py all pass; assemble: 31 assemblies
  (28 + 3 audio-engine managed), 4 native vendor DLLs, 0 unresolved references, 0 Burst stubs; game settings from the APK:
  TagManager / PhysicsManager / TimeManager bytes and bundleVersion **identical to the Unity-built PortRun data file**
  (`recomp/dev/compare_settings.py`). Playable folder: `_analysis/work/pipeline/conv_decisive_out`.
