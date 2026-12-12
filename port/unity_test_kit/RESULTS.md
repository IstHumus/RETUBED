# Unity test kit — results

## T1 — bundles + shaders (2026-12-05, analysis laptop)

Machine: Intel Arc 130V (8 GB shared), Windows 11, Unity 6000.3.3f1 Windows player (Mono, Development),
project `unity/PortTest` (Universal 3D template + `Assets/PortTest`, TMP Essentials). Content: `port/unity_test_kit_out`
(StartScreen + Sandbox_IndoorRange closures, PC-patched by `tools/build_test_content.py`).

| Question | Answer | Evidence |
|---|---|---|
| **Q1** Does a Windows player load the patched Quest bundles? | **Yes.** 110/110 (IndoorRange) and 63/63 (StartScreen) bundles load straight out of the HDOG container with `LoadFromFileAsync(container, 0, offset)`; both scenes load in ≈1 s | `porttest_report_*_Vulkan_*.txt` |
| **Q2** Do the shipped shader programs render on Windows **Vulkan**? | **Yes.** All 17 game/stock shaders used by the two scenes run unchanged (Footlong Standard on 498 renderers, LightRecessed*, VertexShadow, Sosig, FakeSkybox, LedSign, MustardSplash, particles, UI, TMP). 0 % magenta, 0 exceptions. Baked lightmaps (2) and the HDR→RGBAHalf conversion render correctly | screenshots `porttest_shots/*_Vulkan_*` |
| D3D11 baseline | Everything magenta, as expected: the bundles hold Vulkan programs only. (`Shader.isSupported` still reports *true* there, so the report now also measures magenta pixels) | `*_Direct3D11_*` |

**Consequence:** the PC port can ship the game's own shader programs by running on Vulkan. Re-authoring the ~51 game
shaders (FEASIBILITY §5's biggest art-pipeline cost) is **not needed** for a Vulkan PC build. A D3D11/12 build would
still need them.

Leftovers, none blocking:

| Item | Cause | Action |
|---|---|---|
| `Hidden/InternalErrorShader` on 3 renderers: `controllerPreview` on the Quest controller models; the `Ground` plane | the shipped materials have a **null** `m_Shader` (checked in the bundles) — identical on Quest; the controller models are Meta-SDK preview meshes | none (PC controllers differ anyway) |
| 1 null material on `VFX_Vendo_SlotsDisabled` | same on Quest (particle system with no material) | none |
| 864 / 472 missing-script slots | expected: no recovered code in T1 | T3 |
| `Hidden/Universal Render Pipeline/DBufferClear not supported` at start | the test project's own URP asset (decals); not game content | none |
| TMP glyph warnings (``, ``) | icon-font fallback assets not in this closure | none |

Kit fixes made during the run: the player now lifts an untracked XR camera to eye height (`-porttest-eye`, default 1.6 m;
without it the camera sat at floor level and looked under the floor); reports name the renderers/materials behind bad
shaders and measure magenta pixels; screenshot names carry a timestamp, and a locked file or a failure no longer leaves the
player running (120 s watchdog); `run_smoke.py` accepts a relative `--exe`; `tools/extract_unitypackage.py` installs
TMP Essentials because batch-mode `AssetDatabase.ImportPackage` is deferred and lost on `-quit`.

Reproduce (batch mode, no editor UI):
```
Unity.exe -batchmode -quit -projectPath unity/PortTest -executeMethod PortTest.Editor.PortTestSetup.Build -logFile build.log
python port/unity_test_kit/tools/run_smoke.py --exe unity/PortTest/Builds/PortTest/PortTest.exe --content port/unity_test_kit_out --api both
```

## T2 — audio-engine banks: PASSED (2026-12-05, RTX 5090 desktop)

| Run | Runtime | Result |
|---|---|---|
| 1 | audio-engine integration 2.02.35 (Asset Store) | 0/45, all `ERR_VERSION` — headers decrypt and parse with the game's key, but the bank format is 2.03 |
| 2 | audio-engine integration **2.03.12** (the project's site, the shipped version) | 31/45; 14 `ERR_PLUGIN_MISSING` (incl. `Master.bank`, so nothing played) |
| 3 | 2.03.12 + **spatial-audio plugin 2.2.1** Windows runtime (`spatialAudio.dll`, loaded with `loadPlugin`) | **45/45 banks, 1,360 events**; 7 of 8 sample events reach `PLAYING` (VO, weapon shot, turret, UI, case latch, casing, module loop) |

The one that did not play (`dstr_WoodClatter`, length 0 ms) is parameter-driven, not a load failure.
The 14 banks need the **"spatial-audio plugin Spatializer"** DSP (spatial-audio plugin; the game ships `com.vendor.spatialaudio-audio`,
only its Android build is in the APK). The Windows build comes from spatial-audio plugin's download form
(the project's site; 2.2.1 provides `_Runtimes.zip` with windows/x86_64 and
`_UnityIntegration.zip` with the UPM package). Licensing it for a release is the user's decision with spatial-audio plugin.

**Consequence:** audio needs no rebuild — the shipped banks, unchanged and still encrypted, run on Windows with
audio-engine 2.03.12 + spatial-audio plugin. Not checked yet: the game's own audio-engine set-up (RuntimeManager settings, buses/VCAs,
3D attributes from the recovered `Audio` code) — that comes with T3.

Setup used: `Assets/Plugins/spatialaudio/x86_64/spatialAudio.dll` (Win64 + Editor plugin) in `unity/PortTest`;
`AudioBankSmokeTest` loads it from `<exe>_Data/Plugins/x86_64` before loading banks. audio-engine and spatial-audio plugin folders are
git-ignored (vendor code).

## T3 — recovered code in real Unity (in progress)

Project `unity/PortT3`: the game's UPM packages at the editor-bundled versions (Input System, URP core, ugui, Timeline,
Burst, Mathematics are the exact builds the game used) + Rewind stub DLLs for the licensed third-party assemblies.
Measured with `_analysis/compile_gate/ugate.py` (see `port/REPAIRS.md`, "Unity gate"). 2026-12-05: 3,489 errors;
Footlong.Damage, Footlong.Save and Assembly-CSharp compile. The player run with bound scripts comes after the compile.

## T3 run 1 — recovered code in a player (2026-12-06)

Project `unity/PortRun` = copy of `unity/PortT3_check` (all 9 recovered assemblies, Rewind stubs for the tweening library, Odin, the localization library,
the headset vendor, BrainCloud, ...) + the real audio-engine integration 2.03.12 and spatial-audio plugin from `unity/PortTest` (audio-engine stubs removed,
`port/vendor_patches/patch_audio_for_unity.py` applied) + this kit. Built with `-executeMethod PortTest.Editor.PortTestSetup.Build`
(the kit now registers the OpenXR settings before building - batch builds otherwise fail every time with "OpenXR
Settings found in project but not yet loaded"). The player build compiles all 9 assemblies and Burst AOT
(`lib_burst_generated.dll`) without errors.

| Run | Result |
|---|---|
| 1 | both scenes: native crash in the first frames - ClearSourceCollidersSystem removed a component by a never-built query (REPAIRS #067) |
| 2 | scenes load (110/110, 63/63 bundles), ~1,480 MonoBehaviours bound, game scripts' Awake/Start run; crash in InstanceLink.AddGlobalLink (a Bake threw on a placeholder before adding the buffer; #069) |
| 3 | the game loop runs (systems update, cameras render) with ~1,400 (IndoorRange) / ~660 (StartScreen) logged exceptions, then a crash inside the Mono GC after a few seconds - managed heap corruption, most likely from recovered unsafe code; not yet located |

Most frequent exceptions in run 3 (`tools/summarize_player_log.py` writes `<log>.summary.txt`): six ECS systems throw
every frame on unrecovered struct copies (`__Memcpy(__frame(), __frame(), N)`: ProjectilePhysicsMoveSystem,
GameObjectFollowSystem, VfxTrailRenderSystem, GatherAllNewEvents, UpdateThinkingSystem; SensorRaycastSystem
`__struct_bits`); "The content system is still initializing" (the smoke test loads scenes directly, without the game's
boot sequence that initializes ContentLoadManager); static constructors of the stub DLLs (the tweening library, the localization library, Odin, OVR,
BrainCloud) - expected until the real packages are installed.

Reproduce:
```
python port/unity_test_kit/tools/stage_recovered_code.py --project unity/PortRun --stubs
Unity.exe -batchmode -quit -nographics -projectPath unity/PortRun -executeMethod PortTest.Editor.PortTestSetup.Build -logFile unity/portrun_build.log
python port/unity_test_kit/tools/run_smoke.py --exe unity/PortRun/Builds/PortTest/PortTest.exe --content port/unity_test_kit_out --api vulkan
python port/unity_test_kit/tools/summarize_player_log.py port/unity_test_kit_out/player_*_vulkan.log
```

### T3 run 1, continued — the memory corruption (2026-12-06)

Run 3's crash ("inside the Mono GC") was Unity's unused-asset sweep, not the GC: `mono_unity_liveness_calculation_from_root`
on the AssetGarbageCollectorHelper thread dereferenced `0x0000000100000000` taken from a reference field. Located with:
1. `-porttest-gcstress` (new, `Assets/PortTest/Runtime/GcStress.cs`): a forced, blocking GC at the start of every
   player-loop phase (`-porttest-gcstress-sub`: before every sub-system), each announced in the log - the crash point
   became deterministic (frame 74, early update) and independent of job workers (`-job-worker-count 0`).
2. cdb (Windows SDK) on the player with a first-chance handler for exactly that instruction, printing the object being
   walked, its vtable, and class: `System.Collections.Generic.List`1` with `_syncRoot = 0x00000001_00000000`.
Cause: the recovered code's inlined List.Add writes `_size`/`_version` through PortRaw's lookalike `ListRaw<T>`, which
Mono laid out differently from the real List<T> (REPAIRS #070). Also fixed on the way: audio-engine file callbacks kept alive
(#068), two Pose-into-Quaternion stack overwrites (#069).

| Check after the fix | Result |
|---|---|
| StartScreen, IndoorRange, 30 s each (`run_smoke.py --seconds 30`) | no crash; reports + screenshots written |
| IndoorRange, 120 s | no crash; the asset sweep that used to crash runs ("Unloading 994 unused Assets") |
| both scenes with `-porttest-gcstress`, 30 s (~14-16k forced collections, ~1,800-2,200 frames) | no crash |

Debugging recipe (kept for the next native crash): `cdb -cf cmds.txt PortTest.exe <args>` with
`sxe -c ".if (@rip == <module>!<symbol>+<off>) { r; dq @rsi L30; dpa poi(poi(@rsi) & 0xfffffffffffffffe) L4; ... ; q } .else { gn }" av`
(Mono raises many first-chance access violations for null checks; the .if keeps only the crash). In a Mono object
the first qword is the vtable (Unity's sweep sets bit 0 as its visited mark), vtable->klass, and the class name is a
char* ~0x48 into the MonoClass (`dpa` prints it). Full `.dump /ma` failed (Win32 error 299), live inspection works.

### T3 run 2 — the Vulkan native-heap crash (2026-12-06)

After #071 made the ECS query loops run, IndoorRange crashed in ~60% of 30 s runs: access violation on the Vulkan
render thread in `GfxVersionManager::GarbageCollect -> GfxVersionList::Entry::Dispose -> tlsf_free` /
`MemoryProfiler::GetAllocationRoot` (a corrupted native heap). Bisected with `tools/crash_bisect.py`:

| Condition (IndoorRange, 30 s) | Crashed |
|---|---|
| baseline, Vulkan (split graphics jobs) | 3/4, 3/4, 3/6 |
| all game ECS systems disabled (`-porttest-disable-systems Footlong.`) | 3/4 |
| D3D11 / D3D12 | 0/4 / 0/4 |
| Vulkan, single-threaded rendering (`-force-gfx-direct`) | 0/4 |
| StartScreen, Vulkan | 0/4 |
| InfoTrailRenderSystem's beginCameraRendering callback dropped (`-porttest-drop-render-callbacks`) | 0/8 |
| **after REPAIRS #072** (callback rebuilt), nothing dropped | **0/8** |

Every crash came one frame after the harness's manual `Camera.Render()` into a RenderTexture (screenshot). The callback
threw NotSupportedException on every render (a misread IL2CPP rethrow helper, `__native_0x40ECC64`); thrown inside
URP during a manual render on Vulkan + split graphics jobs it corrupted the native heap. It also stopped the later
subscribers (MuzzleFlash, Scope, PROcclusion, Fog), which now run for the first time. Disabling the ECS system did not
help because the callback is registered in OnCreate. After the fix: ~51k exceptions / 30 s run (InfoTrail's ~4.7k gone;
"content system still initializing" now ~5k/run, from Player.IAIWrite.Write -> CommonStatusEffects.Ghost - the missing
boot path). Test-kit change: screenshot RenderTexture released a few frames after use (hygiene, not the cause).

### T3 run 3 — the game's own boot, walking, and firing (v200584, 2026-12-06)

The player now boots the way the game does (`-porttest-boot`, PortTest.Game GameBoot: the APK's LoadingScene objects
rebuilt at run time - XR origin, Platform, FLSceneManager, ViewFade, StartupLoadingScreen): Platform picks PCVRPlatform
(REPAIRS #074), ContentLoadManager loads the PC test container, and FLSceneManager.SceneTransitionAsync opens the
initial scene (`-porttest-scene-ref extref://footlong.base/Scene/Sandbox_IndoorRange`; StartScreen by default). Run it
with `tools/run_boot.py`. Builds for these tests are release builds (`PORTTEST_RELEASE=1`) with `UNITY_DOTS_DEBUG`:
the recovered code copies Entities/Collections structs in IL2CPP's release layout (no collections-safety fields), and
the DOTS debug checks turn a write to a missing component into an exception instead of entity-store corruption.

| Check (IndoorRange, desktop, no headset) | Result |
|---|---|
| boot: platform -> content -> scene | scene active after ~9-11 s; the level's own player rig renders |
| native crash in LocalToWorldSystem (after the boot) | fixed: AIBuild.WithComponent was all placeholders, so AI entities lacked their components and Player.Write's SetComponentData<ArmedComp> overwrote entity-store memory |
| `-porttest-walk 2` (left stick forward through Input's raw fields) | grounded on the floor, 2.5 m/s, stops at the booth wall; snap turn 45 degrees |
| `-porttest-gun` (M1911 spawned with Items.SpawnItemAsync, right controller on its grab point via PCVRPlatform.ControllerPoseOverride, grip + trigger) | held; Shoot events; projectiles start at ~250 m/s, move, and hit (IGetHit SurfaceMaterial); the slide cycles |
| per-frame exceptions | none (only one-off start-up exceptions in stubbed third-party packages) |

Impact effects (r46): the inlined NativeArray enumerators in ProjectileCbHitSend.GenerateHitMaps / ProjectileCbImpact
never set their `value` (the element copy was a 120-byte Memcpy placeholder), so every event read as type Start and no
hit reached SurfaceMaterial.OnHit; with the copy restored the sparks / impact sounds play (same fix in the range targets,
ComplexTarget and ConfigurableRespawningBullseye, whose copies still threw).
Open: the remaining start-up exceptions
(the tweening library / the localization library / Odin / the headset vendor stubs), StartScreen -> Hub flow, a PC content container for the whole game (> 4 GiB:
needs the multi-file module layout).

### T3 run 3, continued — the whole game from a PC container (v200584, 2026-12-06)

`tools/build_test_content.py --all --out port/unity_test_kit_out_full`: every bundle of footlong.base transcoded for
Windows (parallel, 3.6 min: 2,770 bundles, 3,105 BC7 textures, 1,695 HDR) into three files - footlong.base.hdog,
footlong.base.1.hdog (4.0 GB each, under the u32-offset limit) and footlong.base.2.hdog - the game's own multi-file
module layout (each file has an INFO manifest; FileIndex 0 carries the catalog). ContentLoadManager loads them as one
module.

| Boot (`run_boot.py --content port/unity_test_kit_out_full`) | Result |
|---|---|
| default (SceneDef_StartScreen) | active after 10.6 s, save-slot menu renders; 0 "asset not found" |
| `--scene-ref extref://footlong.base/SceneDef_Hub` | active after 12.9 s, Hub renders; 0 "asset not found"; found SoundZoneController (per frame) and SimpleItemSpawner (#100) cast errors |

### T3 run 4 - a Facility run, start to finish (v200584, 2026-12-06)

`run_boot.py --content port/unity_test_kit_out_full --scene-ref extref://footlong.base/SceneDef_Hub --extra=-porttest-facility`
(kit Game/FacilityAutopilot.cs: the Hub's FacilityPanel, campaign screen, GoToFacility -> grinder -> Facility.StartRun ->
SceneDef_Facility; reports the generator's status every 5 s, screenshots). With REPAIRS #101-#117 (and the other session's
fixes in the same tree):

| Step | Result |
|---|---|
| Hub -> grinder -> Facility scene | the game's own flow; run config campaign FCampaign_Main, loadout Scavenger |
| built-in Resources (#101) | builtin_resources.unity3d loads (needs type trees, the AssetBundle object at id 1, no script types) |
| level generation | complete: layout (rooms, hallways, depenetration), hallway lightmaps (compute shaders), 2,400 light probes, 15 reflection probes, navmesh, hall meshes - ~1.6 s |
| post-generation | vendors, doors, loot rooms (13), enemy encounters, hall patrols, civilians |
| player | spawned in the FacilitySpawnRoom; Facility.State = Playing |
| screen | black by default: PROcclusionWorld.Cull (portal occlusion) throws every frame, so nothing it hides is shown again. With `-porttest-no-occlusion` (kit Game/OcclusionOff.cs: occlusion cameras off, every PROccludable restored once a second) the level renders - bunker entrance, spawn room, the lit hangar with fog (porttest_shots/facility_232623_*.png) |

Open (per-frame): PROcclusionWorld.Cull, DoorSlidingPhysical.Panel.IsAtTargetPos (a rodata table), an AI entity still missing
a component, SosigBrain.SuppressionPerception (`local52`), ambient particles (#109, temporary skip), the tweening library stub.
Diagnostics that found the hangs: a loop sentinel (staged copy only: every loop ticks a counter that logs past N
iterations) and the generator status line.

Update (#118, #119): with occlusion off by default on PC (#119, temporary until PROcclusionWorld is re-lifted) the level renders without any kit flag, and a 2-minute Facility run logs 164 exceptions in total - all one-off start-up warnings from stubbed third-party packages (the physics-hull tool, the headset vendor, the tweening library, LoopScrollRect); no per-frame exceptions. Ambient dust particles are still skipped (#109).

### T3 run 5 - the tweening library from the game's own copy; the hands (v200584, 2026-12-07)

**the tweening library** (REPAIRS #121-#126, #129) is now compiled from the game's own copy instead of Rewind's stub (whose bodies did
nothing: `Tween..cctor` threw at start-up and every game tween was dead). The source comes from a scoped Rewind run,
merged into `_analysis/v200584/rewind_out/src`. A scratch replay of the whole pipeline, with and without it, gave trees
identical outside the tweening library / Tween.Modules and the tweening library identical to the one built and checked here. The gate is 0
errors for every assembly. `-porttest-tween` (Sandbox_IndoorRange, 2026-12-07 run dt2) gives **260 passed, 0 failed**:
- the 31 Penner eases at 4 points each, plus the end values;
- delays, the three loop types, and infinite loops, From / relative / speed-based tweens, Change*Value;
- sequences (append / insert / callbacks / intervals / yoyo / join / prepend);
- every TweenManager.FilteredOperation path: string / int / target / all-except ids, Pause / Play / Complete / Kill, counts;
- axis constraint and snapping (banker's rounding);
- the four rotate modes and quaternion slerp, color and string tweens;
- punch / shake (determinism under `Random.InitState`, bounds, return to start), linear and Catmull-Rom paths with waypoint callbacks and orient-to-path;
- LookAt with an up vector, the blendables, the circle plugin's From, safe mode.

The first run found InOutCubic's first half stuck at 0 (#129). Total exceptions in the scene went from 64 to 55.

**Hands** ("shaky and sticky", vr5). Near colliders the physical hand (HandCollider) is velocity-driven, and the visible
hand is posed to it. Rewind had left the linear velocity limit at 0 on the common path (REPAIRS #127), so the hand kept
its old velocity: it coasted past its target and stuck. `-porttest-hand-sweep -porttest-hand-jitter` drives both
controllers in 12 cm circles at 0.5 Hz without a headset (desktop; fixed step from the #128 fallback). Same scene, same
sweep, the only difference being #127:

| phase | metric | before #127 | after #127 |
|---|---|---|---|
| hover 15 cm above a surface (velocity-driven, no contact) | frames whose velocity did not change while lagging | ~40 % | 0 |
| | physical hand lag avg / max | 6-26 / 30-635 mm | 3-4 / 21 mm |
| | jitter (2nd difference of the offset), rms | 6-42 mm | 1.1-2.0 mm |
| palms on the surface | frames with an unchanged velocity | ~18 % | 0 |
| open air (no colliders within 0.2 m) | lag | 0 (snaps to target) | 0 |

The rest of ExecuteFixedUpdate was checked against the machine code (0x4C7E02C).

**Fixed step:** the game derives it from the XR display's refresh rate. Meta's runtime reports one. SteamVR / no headset
do not, and #128 supplies a fallback there.

**Occlusion** (REPAIRS #130 / #131; #119 retired): PROcclusionWorld - the portal culler: room graph, portal traversal,
PVS, culling jobs - re-lifted from the machine code. A first test with every portal held open showed no traversal at
all. The cause was PROcclusion.View(Camera), which had lost its projection matrix (an all-zero worldToClip, #131).

Facility runs (`-porttest-facility -porttest-occlusion-stats`, final build, occlusion on by default) were checked three ways:
- *Culling:* the camera is in the spawn room, whose only portal (a door) is closed. The hall behind it is culled; 193 of
  206 occludables are hidden, and there are no occlusion exceptions.
- *Nothing wrongly hidden:* the four autopilot views are identical with occlusion on (210 / 222 hidden) and off. 1-14
  of 296,228 sampled pixels differ: particles.
- *Traversal:* with `-porttest-occlusion-open` the door portal, in view at the center of the screen, makes the hall
  visible (2 / 31 rooms).

A scratch replay of the whole pipeline (fresh sanitize of the Rewind output with the tweening library, patches 000-131 without 119)
is identical to port/src. Regressions on the final build:
- `-porttest-gun`: grab, then shots on pulls 2 and 3, as in r48 / r51;
- `-porttest-tween`: 260 / 0;
- Facility: the exception types match the pre-change run fac22, less `Tween..cctor`.

### T3 run 6 - Odin (Sirenix) from the game's own copy (v200584, 2026-12-07)

**Sirenix** (REPAIRS #132-#144) is now compiled from the game's own copy instead of Rewind's stubs. With the stubs,
Odin's start-up type initializers threw, every WorkOrderMatrix threw in its constructor and in OnAfterDeserialize, and
the Hub's story work orders never loaded. The source comes from a scoped Rewind run of the four assemblies, merged into
`_analysis/v200584/rewind_out/src`.

Gaps in Sirenix.Serialization were filled from Odin Serializer's open source (Apache-2.0), method by method, at the
revision that matches the game: ba19025, 2026-07-21. Its compiled API matches the game's metadata entry for entry, and
each method was checked against the game build's literals and call skeleton.

| Assembly | Compile errors | Placeholders before | Placeholders now |
|---|---|---|---|
| Sirenix.Serialization | 479 → 0 | ~3,250 | 0 |
| Sirenix.Serialization.Config | 0 | 0 | 0 |
| Sirenix.OdinInspector.Attributes | 8 → 0 | 115 | 0 |
| Sirenix.Utilities | 39 → 0 | 3,248 | 407 (Odin Inspector editor and utility code the game never runs) |

The gate is 0 errors for every assembly.

A fresh scratch replay of the whole pipeline through #144 reproduces port/src. The one exception is
`Footlong.Ballistics/.../ProjectileEvent.cs`, which port/src has as `readonly struct`. That is an edit made in port/src
on 2026-12-06 that no patch captures; it was left as is.

`-porttest-odin` (Hub, run odin3) gives **117 passed, 0 failed**. It covers binary and JSON round trips of:
- primitives at their edge values, and 8-bit and 16-bit packed strings;
- enums and nullables;
- primitive, reference, jagged, and 2D/3D arrays;
- List, HashSet, Queue, Stack, LinkedList, ArrayList, and KeyValuePair;
- dictionaries, including Vector3 keys, a kept comparer, and SortedDictionary;
- the Unity structs, AnimationCurve, and Gradient;
- Type, DateTime, DateTimeOffset, TimeSpan, and Version;
- object graphs with cycles and shared references, polymorphic members, and Unity object references by index.

The game's own data was checked separately: the Hub's WorkOrderMatrix asset (844 bytes, 22 referenced work orders)
deserializes to a 100x6 Matrix with 22 cells set, every one of them from the asset's references. Re-serializing it
with the recovered writer gives **the asset's bytes exactly**.

The first run had 5 JSON failures. Four were primitives at the JSON root, which read back as default in the
open-source reference too (`_analysis/tools/odin_diff` runs the same calls against both builds on .NET; wherever both
run, they agree byte for byte). The fifth was a wrong text oracle. The test now puts the primitives in an object.

With the matrix real, two later game gaps showed up and were fixed:
- StoryWorkOrderManager.GetStoryWorkOrders' column scan (#143);
- OnboardingQuest's look-at-hands poll (#144).

`GetStoryWorkOrders` now runs for every Hub NPC (Canned Meat: wo_qualification1; Fore Meat: its 16 onboarding orders).

Regressions on the final build:
- **`-porttest-tween`:** 260 / 0. Exceptions in the scene went from 55 to 50.
- **`-porttest-gun`:** pulls 2 and 3 fire, as before. Exceptions went from 55 to 50; the five gone are the Odin ones, and nothing is new.
- **Facility from the Hub:** level generated, Playing. Exceptions went from 167 (26 distinct) to 162 (20 distinct); the six types gone are the Odin / work order ones, and nothing is new.
