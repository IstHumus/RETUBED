# wp-player spikes: the empty player, content from the player's own files, assembly

Status 2026-12-08. Nothing here ran Unity or the game player. Scratch output: `_analysis/work/player/` (ignored).

## P1 What is in the built player (unity/PortRun/Builds/PortTest, build of 2026-12-08)

`python recomp/player/check_player.py <player dir> [--empty]` classifies every file (pe_meta.py reads the assemblies;
serialized files are scanned for game assembly names stored as Unity strings). Result for the developer build
(248 files, 137.8 MB):

| Class | Files | MB | What | Empty player |
|---|---:|---:|---|---|
| unity-runtime | 130 | 80.8 | PortTest.exe, UnityPlayer.dll, UnityCrashHandler64.exe, MonoBleedingEdge (20), Mono class libraries in Managed (mscorlib, System.*, netstandard), 82 UnityEngine.*Module.dll (identical in size to the editor's `win64_player_nondevelopment_mono` variation: no stripping), `unity default resources`, `unity_builtin_extra` | ship |
| unity-package | 63 | 20.1 | Unity.* package assemblies (Entities, Collections, Burst, URP, XRI, OpenXR, InputSystem ...), UnityEngine.UI / SpatialTracking / XR.LegacyInputHelpers, DLLs the packages bundle (Newtonsoft.Json, System.IO.Hashing and System.Runtime.CompilerServices.Unsafe from com.unity.collections, Unity.Burst.Unsafe, Unity.Collections.LowLevel.ILSupport, Antlr3), UnityOpenXR.dll, openxr_loader.dll (Khronos, Apache-2.0), D3D12Core.dll | ship (Entities/Collections carry the port's InternalsVisibleTo; URP carries the port's render patch, see P2.6) |
| ours | 3 | 0.1 | PortTest.Runtime, PortTest.OpenXR, PortTest.Entities | ship |
| ours-needs-game | 1 | 0.6 | PortTest.Game.dll (references Footlong, Footlong.Ballistics, Footlong.Content.*, the tweening library, LoopScrollRect, Sirenix.*) | leave out: the converter compiles it with the game DLLs |
| game-code | 27 | 9.7 | studio: Footlong, FootlongAI, Footlong.Ballistics/.Content.Definitions/.Content.System/.Damage/.Save/.Platforms.Meta, Assembly-CSharp; third-party recovered from the game: Tween(+Modules), Sirenix (4), Loc.Runtime, PhysicsCreator, LoopScrollRect.Runtime, the Markdown component (3), Haptics, spatialaudio.spatialaudio.runtime; Rewind signature stubs: BrainCloud, BrainCloudPlugin, Vendor.Platform, Vendor.VR | never |
| vendor-code | 3 | 0.3 | AudioUnity, AudioUnityResonance, AudioUnityHaptics (audio-engine integration C#, patched by port/vendor_patches) | license question (below) |
| vendor-native | 5 | 8.1 | audiostudio.dll (x86_64 + an unused ARM64 copy), resonanceaudio.dll, spatialAudio.dll, haptics_sdk.dll | license question (below) |
| burst | 1 | 3.6 | lib_burst_generated.dll: 906 Burst entry points, 72 of them game code or package generics over game types | ship the empty build's (package code only) |
| player-data | 14 | 14.0 | globalgamemanagers(+.assets/.resS), resources.assets(+.resS), sharedassets0, level0, boot.config, app.info, the two JSON lists, EntityScenes/scene_info.bin, UnitySubsystems manifest | ship the empty build's, see below |
| build-debug | 1 | 0.8 | PortTest_BurstDebugInformation_DoNotShip | never |

Game-derived content inside the serialized player data (what an empty build must not / may carry):
- **globalgamemanagers.assets: 5,878 MonoScript records** (assembly + namespace + class name), ~2,300 of them for game
  assemblies (Footlong alone 1,294). Names only, no code - but only because the game assemblies were in the build.
  An empty build has none (they are not needed: see P2.3).
- **ScriptingAssemblies.json / RuntimeInitializeOnLoads.json** name the game assemblies and 73 of their methods.
  assemble.py writes those entries on the player's machine.
- **Settings values from the APK** (kit Editor JSONs applied by GameSettingsImport / RenderParity): the TagManager's 22
  layer names ("CharacterController", "InteractionTrigger" ... "PostProcessing", "VROverlay"), the physics collision
  matrix and parameters (gravity -5), the 1/72 s fixed step, the Quest URP asset / renderer / quality values, and the
  GT tonemapping values of the default volume profile, bundleVersion 20261204E. Facts, not expression, but copied from
  the game. They must be in the empty build: layer names cannot be set at run time (the game calls LayerMask by name and
  content stores layer numbers), and URP shader variant stripping happens at build time. **Decision for the user:** ship
  these values (recommended; ~2 KB of settings), or transplant TagManager / PhysicsManager / TimeManager from the
  player's APK into globalgamemanagers at assembly time (UnityPy, untested) and keep only URP values in the build.
- The audio-engine settings object (resources.assets, AudioUnity.Settings + 12 platform objects): our configuration, plugin
  names only; EncryptionKey empty in the project (checked by field length, value not read). Exists only in the vendor variant.
- BuildSettings carries an `m_AuthToken` written by the editor in every build (not game-derived; the export scanner
  should know it is there).

Hard to remove: nothing structural. The only game-derived things an empty build still needs are the settings values above.

## P2 Editor-free: what a Mono player needs to run assemblies it was not built with

### 2.1 Verdict
Feasible, with one real piece of work (2.5). Evidence gathered offline:
- `pe_meta.py` reproduces Unity's RuntimeInitializeOnLoads.json **exactly** from the Managed DLLs (135/135 entries,
  same order: assembly file name case-insensitive, then metadata order; `_analysis/work/player/check_riol.py`).
- Swap test step 0 (`swap_test.py`, done): a stand-in empty player (the dev build minus its 28 game-derived DLLs and
  their JSON entries) + `assemble.py` with those DLLs gives ScriptingAssemblies.json and RuntimeInitializeOnLoads.json
  **equal** to Unity's (135 entries, 73 added, same order), and every reference of the added DLLs resolves.
- No managed stripping on this Mono build (engine modules byte-size equal to the editor variation); the empty build sets
  it Disabled explicitly, so engine / package APIs the game calls are all present whatever the build contained.
- Precedent: Unity Mono players load and AddComponent MonoBehaviours from assemblies unknown at build time (every
  BepInEx / H3VR mod does). Not yet proven for *this* game: that is swap test step 3.

### 2.2 What the player reads
- `<Data>/ScriptingAssemblies.json`: every managed assembly Unity loads at start (type 2 engine module, 16 user/package).
  Added game DLLs: type 16 (assemble.py appends them).
- `<Data>/RuntimeInitializeOnLoads.json`: every `[RuntimeInitializeOnLoadMethod]` (assemblyName, nameSpace, className
  with nested types as Outer/Inner, methodName, loadTypes = RuntimeInitializeLoadType value, isUnityClass = true for
  Unity package assemblies). Not found by reflection at run time: a method missing here never runs. The game's DLLs have 24
  (FLSceneManager, UpdateManager, LaserRaycasts, ItemDb, AddDefaultConverters, the tweening library, the localization library x10, Sirenix x3 ...) plus
  8 ILPP registrations (2.5); PortTest.Game 41 (the dev build's count changes with the kit).
- engine modules are listed in the JSON but their own RuntimeInitialize methods are not (4 exist; Unity registers them natively).

### 2.3 Scripts in bundles, MonoScripts in the player
Content bundles carry their own MonoScript objects (assembly, namespace, class) and type trees, so a MonoBehaviour in a
bundle resolves against the loaded assemblies (ScriptingAssemblies.json) - the player's MonoScript records are for
the player's own scenes / Resources, which in the empty build reference only ours and Unity's (ContentSmokeTest,
URP / XR / TMP settings, audio-engine settings in the vendor variant). The game's MonoManager script hashes (m_ScriptHashes) only
matter for bundles WITHOUT type trees; the game's bundles have them (the kit's bundle tools rely on it). AddComponent /
CreateInstance of game types by the kit (GameBoot, QuestLoadingScene) are expected to need no MonoScript record on Mono
(mods do this routinely; unverified for this build).
To prove in step 3: no new "referenced script ... is missing" lines compared with the dev build.

### 2.4 Stripping
PlayerSettings managedStrippingLevel is empty (default) in PortRun and the build shows no stripping; RecompEmptyPlayer
sets `ManagedStrippingLevel.Disabled` for Standalone. stripEngineCode applies to IL2CPP only. No link.xml needed on Mono.
UnityPlayer.dll is the prebuilt full engine on Windows Mono (no native module stripping).

### 2.5 IL post-processing (the real work)
The build log lists three IL post-processors on every assembly: `Unity.Entities.CodeGen.EntitiesILPostProcessors`,
`Unity.Jobs.CodeGen.JobsILPostProcessor` (com.unity.collections), `zzzUnity.Burst.CodeGen.BurstILPostProcessor`.
What they added to the game (Library/Bee raw vs post-processed DLLs, `_analysis/work/player/ilpp_diff.py`):

| Assembly | Added by ILPP |
|---|---|
| FootlongAI | 28 `__codegen__On*` ISystem forwarders, 16 Burst direct-call wrappers, `__UnmanagedPostProcessorOutput__` + `__JobReflectionRegistrationOutput__` + `$BurstDirectCallInitializer` (EarlyInit, AfterAssembliesLoaded), AssemblyTypeRegistry |
| Footlong.Ballistics | 55 forwarders, 37 Burst wrappers, the same registrations |
| Footlong | 5 Burst wrappers, registrations, AssemblyTypeRegistry |
| Footlong.Content.Definitions, Assembly-CSharp, PortTest.Game, PortTest.Entities | AssemblyTypeRegistry (+ shared-component Equals / GetHashCode forwarders) |
| Content.System, Damage, Save, Platforms.Meta, all recovered third-party | nothing |

Needed at run time, and how the converter gets it without the editor:
1. **ISystem forwarders + registration (required).** `SystemBaseRegistry.AddUnmanagedSystemType` must be called with
   `__codegen__OnCreate/OnUpdate/OnDestroy/OnStartRunning/OnStopRunning/OnCreateForCompiler` of every ISystem, or no
   unmanaged system can be created. The recovered source already has the registration classes
   (`port/src/<asm>/__UnmanagedPostProcessorOutput__*.cs`, today dropped by stage_recovered_code / ugate because the
   editor regenerates them) - only the forwarders are missing (no `__codegen__` anywhere in port/src). Each forwarder is
   `static void __codegen__OnUpdate(IntPtr self, IntPtr state)` = call the struct's OnUpdate on `*(T*)self` with
   `ref *(SystemState*)state` (ISystemPostProcessor.cs AddStaticForwarders: ldarga/ToPointer x2, call). **Route B
   (recommended):** a converter step (wp-pipeline) that keeps the recovered registration file and inserts these
   forwarders as C# into each system named in it (constrained generic call for explicit interface implementations).
   Route A: run Unity's three processors headless - their DLLs are built by the editor (Library/Bee/artifacts/
   StandaloneWindows64_CodeGen) and reference editor-only assemblies (Unity.CompilationPipeline.Common,
   UnityEditor.CoreModule) that we would have to shim; identical output, more risk, Unity Companion License question.
2. **Type registry.** Without AssemblyTypeRegistry the TypeManager must find components by reflection: compile the
   empty player with the official Entities define `DISABLE_TYPEMANAGER_ILPP` (TypeManager.cs / TypeManagerSystems.cs
   reflection paths). RecompEmptyPlayer: `RECOMP_TYPEMANAGER_REFLECTION=1`. Unity-built DLLs still work with it (their
   registries are simply ignored). The developer build should switch too, so the shipped configuration is the tested one.
3. **Job reflection EarlyInit: not required on Mono** - job reflection data is created lazily on first schedule when the
   ISystem runs managed (it is required only for Burst-compiled scheduling code).
4. **Burst: not required.** In a player, a [BurstCompile] function the AOT library lacks falls back to the managed
   delegate (Burst Runtime/BurstCompiler.cs, `#else` player branch: "use the managed function directly"); jobs are
   expected to run their managed Execute the same way (not checked in native code; swap step 4 shows it).
   Cost: 72 of 906 Burst entry points (game code + package generics over game types) run on Mono's JIT. Later option:
   the converter runs bcl.exe from com.unity.burst 1.8.27 (Unity's public package registry) over the final assembly set.
   **Correction after swap step 3 (StackOverflowException in ProjectileInitSystem `__codegen__OnUpdate_00000183$BurstDirectCall.Invoke`):**
   true for code WITHOUT Burst's IL post-processing, false for Unity-built DLLs. Mechanism (com.unity.burst 1.8.27):
   Burst ILPP (Unity.Burst.CodeGen/ILPostProcessing.cs ~677-830) moves a [BurstCompile] static method's body to
   `X$BurstManaged` and makes `X` call `X_RID$BurstDirectCall.Invoke`, which does `if (BurstCompiler.IsEnabled &&
   (p = GetFunctionPointer()) != 0) calli p; else X$BurstManaged()`. GetFunctionPointerDiscard calls
   `BurstCompiler.CompileFunctionPointer` on **X itself** in player builds (the `$BurstManaged` target is used only for the
   editor or when UNITY_BURST_ENABLE_MANAGED_FALLBACKS_IN_PLAYER_BUILDS=1 was set during ILPP). In the player,
   BurstCompiler.Compile (Runtime/BurstCompiler.cs, `#else` branch ~436-480) looks X up in lib_burst_generated; on a miss
   it returns `Marshal.GetFunctionPointerForDelegate` of X = the stub. IsEnabled is true because the empty player's own
   lib_burst_generated.dll exists (IsBurstGenerated), so Invoke -> calli X -> Invoke -> ... The ISystem forwarders got
   [BurstCompile] from OnUpdate (ISystemPostProcessor transfers it), hence 17 stubs (Ballistics 11, AI 5, Footlong 1).
   **Fix (spec for wp-pipeline's convert.py):** never run Burst's IL post-processor on game assemblies (no
   `$BurstDirectCall` / `$BurstManaged` / `$BurstDirectCallInitializer` in the output). Route B forwarders are plain C#,
   so this holds by construction; if Unity's processors are ever used (route A), run only the Entities one, or run Burst's
   with UNITY_BURST_ENABLE_MANAGED_FALLBACKS_IN_PLAYER_BUILDS=1 in its environment. Result: [BurstCompile] methods and
   game jobs run on Mono; Entities' SelectBurstFn/SelectManagedFn take the managed forwarder when the lookup misses;
   package Burst code (Entities, Transforms, Entities.Graphics, GPU-driven URP, XRI) stays Burst-compiled.
   Safety net in assemble.py: it counts `$BurstDirectCall` types in the added DLLs; if any and no `--burst-lib`, the
   launcher sets UNITY_BURST_DISABLE_COMPILATION=1 (BurstCompilerOptions static ctor: ForceDisableBurstCompilation ->
   BurstCompiler._IsEnabled false -> Invoke takes `$BurstManaged`; cost: all Burst code managed, package systems included).
   Option (c), bcl.exe from com.unity.burst on the player's machine: later optimization only. lib_burst_generated.txt
   gives the options (`--platform=Windows --backend=burst-llvm-19 --target=X64_SSE2` and AVX2, `--float-precision=Standard`,
   `--global-safety-checks-setting=Off`, `--target-framework=NetFramework`), not the full invocation (assembly folders and
   the 906 entry points are computed by the editor); the package bundles burst-llvm-19.dll and burst-lld-19-hostwin.exe
   (no MSVC seen in the build log); 26 s on this machine; Unity Companion License. What runs managed without it: the
   game's ballistics systems (ProjectileInit / PhysicsMove / CbHitSend, freeze, follow, links), the AI update systems
   (DeleteDeadAIEntities, EndUpdates ...) and their jobs - 72 of 906 entry points.
5. Source generators (Entities SystemGenerator, JobEntity, Unity's MonoScriptTypes generator) are a compile-time matter
   for wp-pipeline; their output is already in the recovered source. `UnitySourceGeneratedAssemblyMonoScriptTypes_v1`
   is not needed at run time.

### 2.6 The URP in the empty player
`Packages/com.unity.render-pipelines.universal` = Unity's URP 17.3.0 + kit/tools/urp_port_patch.py, which adds about 100
lines written by us from the game's code and its SPIR-V: TonemappingMode.GT and five GT parameters (names, defaults,
ranges), ColorAdjustments.colorFade, keyword `_TONEMAP_GT`, color filter moved from the LUT pass to the uber pass as
`_Color_Tint`, `_Color_Fade`, the GT curve (Uchimura's published formula) in UberPost / Common.hlsl. The compiled
UberPost shader needs Unity's shader compiler, so the patch cannot be applied on the player's machine: it ships compiled
inside the empty player. Same risk class as the patches (R1), much smaller. Entities / Collections are embedded with
InternalsVisibleTo the studio assembly names and a few widened fields (embed_packages_ivt.py) - names only.

### 2.7 The empty player design (built by the lead) - updated in R2.1 below
- Project: `prepare_empty_project.py --from unity/PortRun --to unity/RecompEmpty --vendor --settings apk|shipped`.
- Build: `-executeMethod Recomp.Editor.RecompEmptyPlayer.Build` with RECOMP_VENDOR=strip (public) / 1 (private) / 0,
  RECOMP_GAME_SETTINGS=apk|shipped, RECOMP_TYPEMANAGER_REFLECTION=0|1.

### 2.8 Swap test for the lead
`python recomp/player/swap_test.py plan` prints the current steps (public variant, R2.4). Lead's result 2026-12-08
(vendor variant + Unity-built DLLs, UNITY_BURST_DISABLE_COMPILATION=1): lists 143/143 equal, boots, fade 9/0,
Facility generates, 0 exceptions; identical with the dev lib_burst copied in.

## R2 Round 2 (2026-12-08 evening): release tool, tested offline

### R2.1 Empty-player recipe for today's kit
- `prepare_empty_project.py` (tested into scratch, both settings modes: 8,177 / 8,175 files, 5 s): the whole kit except
  the C# under `Assets/PortTest/Game`, but WITH `Game/Resources` (RecompSpectatorEffects.asset VolumeProfile,
  RecompObjectMotionVectors.mat, RecompObjectMotion.shader: Unity data and our shader, loaded by name at run time; the
  .meta files from the dev project keep their GUIDs), all Editor scripts (RecompEffectsProfile, RenderParity,
  GameSettingsImport, AudioPluginsSetup, XriStarterAssetsImport), PortTest.OpenXR (the four kit profiles) and XrEditor
  (XrSetup enables them). Checks that the embedded URP carries the render patch and Entities / Collections carry the
  InternalsVisibleTo before copying; fails if any C# under Game/ or any game-named DLL / asmdef is left.
- `RecompEmptyPlayer.Build` runs the kit's `PortTestSetup.Configure()` unchanged (TMP, GameSettingsImport, RenderParity,
  **RecompEffectsProfile.Ensure**, AudioPluginsSetup, XRI starter assets, boot scene), then XrSetup; preflight now also
  checks Tonemapping.gtContrast (URP patch) and InternalsVisibleTo("Footlong") on Unity.Entities, and the settings mode
  against the project; after the build it writes `recomp_empty_player.json` and exports `<out>_buildtools/`
  (ilpp-codegen: Unity.{Burst,Collections,Entities}.CodeGen.dll; ilpp-probe: Mono.Cecil*, Unity.Burst.Cecil*,
  Unity.Cecil.Awesome; gen-entities: the Entities source generators) = convert.py's --ilpp-codegen / --ilpp-probe /
  --gen-entities, so a player needs no Unity project for those. Offline compile check: 0 errors.
- **RECOMP_VENDOR=strip** (the public variant): built WITH audio-engine integration / spatial-audio plugin / haptics so that our audio-engine settings
  asset (plugin list, no key) is serialized against AudioUnity.Settings, then every vendor binary is deleted from the
  output (`vendorRemoved` in recomp_empty_player.json). The player's own build_vendor.py output puts them back. No kit
  change needed. (RECOMP_VENDOR=0 needs `kit_changes/Game/AudioPluginsRuntime.cs`, compiled with PortTest.Game: OK.)
- **PortTest.Game** is compiled editor-free by `build_kit_game.py` (wp-pipeline's convert.py does not build it):
  Roslyn with recomp/assemblies.json's defines and options, references = player Managed + game DLLs + AudioUnity; the kit
  Game code has no ISystem / job / [BurstCompile] (checked by the tool), so no generator or ILPP is needed (its only ILPP
  output in the dev build is an empty-ish type registry; it has no IComponentData). Proof: compiled in 6 s against the
  dev build's DLLs; type / method lists equal to Unity's PortTest.Game.dll except members added to the kit after that
  build (Sweep*), compiler-numbered lambdas and Unity's generated registry / MonoScript table. Kit sources ship in the
  public tree (port/unity_test_kit/Assets/PortTest/Game) and are compiled on the player's machine.

### R2.2 Vendor-free player
- What the game does without audio-engine: AudioUnity is referenced by Footlong / Content.Definitions / PortTest.Game, so its
  managed DLL must exist; without audiostudio.dll `RuntimeManager.Instance` stores the init failure and every later access
  throws SystemNotInitializedException (RuntimeManager.cs 147-221) - the game's sound calls are on normal code paths
  (menus, items), so "silent but running" needs audio-engine's native library anyway (silence = audio-engine present, no bank key: the
  game already behaves so when the key is missing). Decision implemented: **audio-engine is required; assemble.py refuses with
  instructions**; spatial-audio plugin and the haptics SDK are optional (assemble.py notes what is lost).
- `build_vendor.py` makes the vendor folder from the player's OWN downloads, all checked by SHA-256 (inputs and the
  DLLs the dev build uses): audiostudio20312.unitypackage (unpacked in pure Python, patch_audio_for_unity.py applied,
  AudioUnity / AudioUnityResonance / AudioUnityHaptics compiled with Roslyn: type / method lists identical to Unity's builds,
  15 s), spatialAudio_AUDIO_v2.2.1.zip (windows/x86_64 DLL), the haptics SDK 83.0.4 (local tgz or
  `--fetch-haptics` from Meta's public registry, no account). The native DLLs come out byte-identical to the dev build's.
- Where users get them: recomp/docs/REQUIREMENTS.md (audio-engine: the project's site, free account, "audio-engine integration" 2.03.12;
  spatial-audio plugin: the project's site download form; haptics: fetched).

### R2.3 Settings values, both paths, one switch
- (a) shipped: `--settings shipped` + RECOMP_GAME_SETTINGS unset (as today).
- (b) from the APK: `--settings apk` (ProjectSettings get Unity's defaults: user layers empty, gravity -9.81, full
  matrix, 1/50 s, bundleVersion placeholder 000000000; game_settings.json left out) + RECOMP_GAME_SETTINGS=apk; then
  `assemble.py --game-settings-from-apk <apk>` (refused without it) runs `game_settings.py`: reads TagManager /
  PhysicsManager / TimeManager / PlayerSettings.bundleVersion from the APK's globalgamemanagers (UnityPy), writes the
  same fields GameSettingsImport sets into the player's globalgamemanagers (UnityPy serializes the three objects; our
  own writer keeps Unity's header, object table, and 16-byte alignment; the version string is replaced in place, same
  padded length), re-reads and checks every other object is unchanged.
- Proof: dev build globalgamemanagers -> `neutral` -> `apply` from the APK = **byte-identical to the Unity-built file**;
  and in the end-to-end assembly below the assembled globalgamemanagers is byte-identical to the dev build's.
- Risk of (b): Unity's player reads this file unchanged in layout but our writer is new; the byte-identical result
  for this build is the evidence; a different game build or Unity version must re-prove it (the tool refuses a
  SerializedFile other than version 22). URP values stay baked in either way (shader stripping).

### R2.4 End to end on this machine (public-variant stand-in; Unity not run)
Stand-in empty player = dev build minus game DLLs and vendor binaries, settings neutralized (`swap_test.py simulate
--strip-vendor --neutral-settings`). Parts: game DLLs = the dev build's (wp-pipeline's conv_release_out did not exist
yet), stubs = the converter's recover/stubs through `quiet_stubs.py` (BrainCloud, BrainCloudPlugin, Vendor.Platform
byte-identical to the dev build's; Vendor.VR same type / method lists, bytes differ: the dev project's stub came from an
older Rewind run), PortTest.Game = build_kit_game.py, vendor = build_vendor.py, content = convert_content.py run 3.
`assemble.py ... --game-settings-from-apk` (26 s): 31 assemblies, 88 RuntimeInitializeOnLoad entries;
**ScriptingAssemblies / RuntimeInitializeOnLoads equal to the dev build's (150/150, same order)**; of the assembled
folder's files, **239 byte-identical to the dev build**, different only: the two JSON lists (same content), AudioUnity*
(rebuilt from the package), Vendor.VR (stub, above), PortTest.Game (editor-free, newer kit source). Launcher: --help,
unknown option, missing value: refused, nothing started; --check: "game folder OK, audio-engine bank key: derivable".
Content run 3 with today's kit (#480 mip chains, loclanguages in the resources stage): 318 s, 8.19 GB; every file
byte-identical to port/unity_test_kit_out_full (loclanguages.json included) except the two gzip MTIME bytes groups.

### R2.5 Self-test (for the lead)
`python recomp/player/selftest.py <assembled folder>`: boot, bootflow, fade, strings, withdraw, lodrender, comparers, one summary.
It runs a hard-linked test copy (`<folder>_selftest`) whose product name is patched to the same length
(RETUBED -> RETZTST), so its saves and recomp_settings.json live in their own LocalLow folder - the player's
saves are never touched and nothing under AppData is deleted. Copy step tested here (patch read back by UnityPy); the
player runs are the lead's.

## P5 Content from the player's own files

### 5.1 Today, step by step (how port/unity_test_kit_out_full was made)
| Step | Tool | Reads | Editor? |
|---|---|---|---|
| bundles | kit `build_test_content.py --all` + `pc_transcode.py` | `v200584/com.rustltd.h3vr2/footlong.base.hdog` via `_analysis/asset_spike/hdog.py` (gamever paths; **hdog.py is untracked**) | no: UnityPy re-targets Android -> StandaloneWindows64, ASTC LDR -> BC7 (etcpak), ASTC HDR -> RGBAHalf (astc-encoder), LZ4 |
| audio-engine banks | same tool | the 45 FMBK entries of the container, copied unchanged | no |
| resources | kit `build_resources_bundle.py` | APK `assets/bin/Data/data.unity3d` (resources.assets, globalgamemanagers) + container (template AssetBundle object, type trees) | no (pure Python bundle writing); ComputeShader type tree from UnityPy's database |
| loading scene | kit `build_loadingscene_bundle.py` (play.py's docstring still names the old `_analysis/work/bootflow` copy) | APK data.unity3d (level0, sharedassets0) + container (StartScreen script type trees) | no |
| audio-engine key | kit `audio_key.py` at every start (run_boot / play.py) | APK data.unity3d + a bank of the container | no; never written |
| shaders | none | - | none: the player runs the shipped Vulkan SPIR-V programs (`-force-vulkan`); spv2hlsl is analysis only (D3D unsupported) |
| fonts | none at conversion | - | PortTmpFonts builds TMP font assets at run time from the Font inside builtin_resources |
| spatial-audio plugin / resonance DSP | none | - | vendor DLLs in the player |

The APK alone is not enough: footlong.base.hdog (2.78 GB) is downloaded by the game to the headset's storage
(`com.rustltd.h3vr2/`), not shipped in the 111 MB APK. Inputs are the APK + that container (the release plan's "+ OBB").
`footlong.preorder_meta.hdog` (14 MB, preorder gloves module) is not converted, as today.
Editor-dependent content steps: **none**. Editor-dependent things live in the player (2.6/2.7).

### 5.2 convert_content.py (built)
`python recomp/player/convert_content.py <apk or unpacked apk dir> --out <dir> [--container ...] [--jobs N]` runs the
kit tools in child processes with `recomp/player/hdog.py` installed as their `hdog` (container from the command line,
also in the transcoding workers), an unpacked APK folder served in place of the zip, SHA-256 checks of APK, data.unity3d
and container against v200584 (stop otherwise), stages inputs / bundles / resources / loadingscene / audiokey resumable via
`<out>/recomp_content.json` (tool hashes, input hashes, output sizes + SHA-256; `--verify` re-hashes).
Gzip member times of the INFO entries are pinned to 0 (the kit tool writes the run's time: the only nondeterminism found).

### 5.3 Proof on this machine
- Run 1 (`_analysis/work/player/content_out`, 16 jobs): **296 s wall** (inputs 5 s, bundles 256 s, resources 22 s,
  loading scene 12 s, key 1 s), **8.23 GB** output (footlong.base.hdog 4.02 GB, .1 4.02 GB, .2 0.17 GB, the rest 12 MB)
  + 2.9 GB inputs. Rerun: every stage "up to date" in 6 s.
- Against port/unity_test_kit_out_full (`_analysis/work/player/compare_content.py`): 10 of 12 files byte-identical
  (footlong.base.hdog, porttest_index.json, builtin_resources.*, builtin_loadingscene*.*). footlong.base.1/.2.hdog:
  1,595 / 126 entries identical; only the 120-byte INFO entry differs, in bytes 4-6 = the gzip header's MTIME.
- Run 2 (`content_out_j4`, `--jobs 4`, gzip times pinned, `measure_convert.ps1`): **695 s wall** (bundles 648 s),
  **peak working set 3.69 GB** summed over its 7 Python processes; same 2,818 entries byte-identical to run 1 and to
  out_full apart from the INFO MTIME bytes - the output does not depend on the job count.

### 5.4 Resources for S3
16 logical cores: ~5 min; 4 jobs: ~12 min and < 4 GB RAM, so a 16 GB machine is fine with `--jobs 4` (the 16-job peak
was not sampled). Disk: 2.9 GB inputs + 8.23 GB content (+ the player ~0.15 GB); assemble.py hard-links the content
(`--content-mode link`), so the playable folder adds no second copy on the same volume.

## Licenses (sources; not legal advice)
- Unity runtime: Unity Software terms §2.2 - the Unity Runtime may be distributed "as an integrated part of your
  Projects", "solely as embedded or incorporated into your Projects"; §1.1 Personal threshold USD 200,000; §2.12 credits
  notice if the project shows credits (https://unity.com/legal/terms-of-service/software). Splash: Unity 6 lets Personal
  turn it off (https://support.unity.com/hc/en-us/articles/212165803). Open point: whether an "empty" player that others
  complete counts as our Project - we argue yes (it is the converter's player, with our kit code).
- URP / Entities / packages: Unity Companion License, compiled into the Project: as Unity's runtime.
- audio-engine (audiostudio.dll, audio-engine integration C#, resonanceaudio.dll from its package): audio-engine EULA - the Engine run-time libraries
  may be redistributed only integrated in a Product, not as part of an engine or tool set; downloads need an the project's site
  account, so no automatic fetch (the project's site, the project's site). Ask sales@the project's site, or the player
  downloads audio-engine integration 2.03.12 and build_vendor.py takes the DLLs from it and compiles AudioUnity (R2.2; done).
- spatial-audio plugin (spatialAudio.dll; 14 banks need it): trial "No public distribution"; non-commercial use must be
  registered, with attribution, not integrated into middleware; download only via a form with a personal link
  (the project's site, the project's site). Ask
  spatial-audio plugin; otherwise the player downloads it. Without it those banks fail.
- the vendor's haptics_sdk.dll (CORRECTED in R2): the DLL the port uses is from the Unity package com.vendor.xr.sdk.haptics
  83.0.4 (byte-identical), whose LICENSE.md is the **the SDK's license agreement**, not MIT (the MIT repository
  github.com/facebook/meta-haptics-sdk is the source, not this binary). The package is on Meta's public registry
  (the project's site, no account), so build_vendor.py --fetch-haptics gets it at install: no redistribution by us.
- Python packages: UnityPy, astc-encoder-py MIT, fetched from PyPI (requirements-content.txt). Nothing vendored.
  Note audio_toolkit (a UnityPy dependency) bundles audio-engine libraries; unused by us.
- Burst compiler (optional AOT step): bcl.exe inside com.unity.burst (Unity Companion License), fetchable from Unity's
  public package registry.

## Blockers and changes needed outside recomp/player (R2)
1. wp-pipeline: converter DLLs without Burst direct-call stubs (no-Burst ILPP rule, in progress) and either the
   Entities ILPP (type registry + ISystem forwarders; their IlppHost) or RECOMP_TYPEMANAGER_REFLECTION=1 in the empty
   player. Their output must also include the quieted stubs (quiet_stubs.py here) and PortTest.Game (build_kit_game.py).
2. Vendor: none shipped. audio-engine is required and only obtainable by the player (account); spatial-audio plugin by form. Both are now a
   user step, documented and hash-checked.
3. User decision still open: settings path (a) or (b) - both implemented, one switch.
4. Kit (optional): derive the audio-engine key in C# so the launcher needs no Python packages at every start;
   `kit_changes/Game/AudioPluginsRuntime.cs` only if RECOMP_VENDOR=0 is ever wanted.
5. Kit: `build_test_content.py` gzip mtime=0 (convert_content.py pins it already); kit tools import the untracked
   `_analysis/asset_spike/hdog.py` (convert_content.py substitutes recomp/player/hdog.py).
6. Docs: recomp/docs/REQUIREMENTS.md and TROUBLESHOOTING.md (drafts); the controller-offset option's number format
   must be documented from the controller notes before release.
