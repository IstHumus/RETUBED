# Unity test kit — the first Unity session

Everything needed to answer, in one sitting, the questions the offline analysis cannot:

| # | Question | Tier | Decides |
|---|---|---|---|
| Q1 | Does a Windows player load the Quest bundles once they are patched for PC? | T1 | whether the shipped content can be reused at all |
| Q2 | Do the **shipped shader programs** render on a Windows **Vulkan** player? | T1 | re-author ~51 shaders, or not |
| Q3 | Do the 45 audio-engine banks load and play in the Windows audio-engine runtime? | T2 | audio needs nothing, or a rebuild |
| Q4 | How many real compile errors does the recovered C# have against the real packages, and do the scripts bind? | T3 | the size of the code work |

T1 needs only Unity. T2 adds audio-engine integration. T3 needs all packages in `PACKAGES.md`, including licensed ones.

## What is in here

| Path | What |
|---|---|
| `tools/build_test_content.py` | builds a PC test container from the shipped `footlong.base.hdog` (default: StartScreen + Sandbox_IndoorRange, ≈ 3 min, 723 MB) |
| `tools/pc_transcode.py` | per-bundle patch: ASTC → BC7, HDR lightmaps/probes → RGBAHalf, Android → StandaloneWindows64 |
| `tools/run_smoke.py` | runs the built player for every scene / graphics API, gathers reports |
| `tools/audio_key.py` | finds the bank key in the game's own data at run time (never printed or stored) |
| `tools/stage_recovered_code.py` | T3: copies `port/src` into a project as asmdef assemblies with the right references |
| `tools/verify_package_hashes.py` | T3: checks installed packages against the exact builds the game used |
| `Assets/PortTest/Runtime` | the smoke test (`ContentSmokeTest`, `FlyCamera`) — compiles against the game's reference DLLs |
| `Assets/PortTest/Audio` | audio-engine bank test, compiled only with define `PORTTEST_AUDIO` |
| `Assets/PortTest/Editor` | "Port Test" menu: configure project, build player (also callable in batch mode with `-executeMethod`) |
| `tools/extract_unitypackage.py` | unpacks a `.unitypackage` into a project (batch-mode `ImportPackage` is lost on `-quit`) |
| `PACKAGES.md` | recovered package list / versions / evidence |
| `RESULTS.md` | **what the runs found** (T1 passed 2026-12-05) |

The test content is generated, not stored: `python tools/build_test_content.py --out ../unity_test_kit_out`
(already built once on the analysis laptop at `port/unity_test_kit_out/`).

## Step 0 — install (the downloads this kit cannot avoid)

- Unity Hub + **Unity 6000.3.3f1** with *Windows Build Support (Mono)* (the Windows editor includes it). Several GB.
- T2: **audio-engine integration 2.03.12** (the project's site account).
- T3: everything in `PACKAGES.md`.
- A GPU/driver with Vulkan (any recent NVIDIA/AMD/Intel desktop GPU).

## Step 1 — T1: bundles + shaders (Q1, Q2)

1. Unity Hub → New project → **Universal 3D** template → editor 6000.3.3f1.
2. Copy `Assets/PortTest/` from this kit into the project's `Assets/`.
3. Menu **Port Test → 1. Configure project**. Accept the restart prompt if it appears (input handling → Both).
   Then by hand, Project Settings → Player → Windows → Other Settings: **Lightmap Encoding = High Quality** and
   **HDR Cubemap Encoding = High Quality** (the converted lightmaps/probes are full-HDR RGBAHalf, as on Quest).
4. Menu **Port Test → 2. Build Windows player** → `Builds/PortTest/PortTest.exe`.
5. Run it over both scenes on Vulkan and, for comparison, D3D11:
   ```
   python tools/run_smoke.py --exe <project>/Builds/PortTest/PortTest.exe --content <unity_test_kit_out> --api both
   ```
   Interactive instead: `PortTest.exe -force-vulkan -porttest-content <dir> -porttest-scene footlong.base_Sandbox_IndoorRange`
   then fly with right mouse + WASD/QE, F12 writes a report + screenshots.

**Reading the result** (`porttest_report_*.txt` + `porttest_shots/` in the content folder, player logs next to them):

| You see | Means | Next |
|---|---|---|
| `bundles loaded N/N`, scene loads | Q1 yes | — |
| `LOAD FAILED` / "not compatible with this platform" in the log | the re-target is not enough | send the log; patch more header fields |
| Vulkan: `UNSUPPORTED 0` (or a few) and screenshots look right | **Q2 yes** — shipped shaders reusable | plan around Vulkan on PC |
| Vulkan: many `BAD` shaders / pink screenshots | Q2 no (or URP keyword mismatch: try matching URP settings — Forward/Forward+, MSAA, HDR — before concluding) | re-author route, `_analysis/asset_spike/REPORT.md` |
| D3D11: custom shaders `BAD` | expected baseline | — |
| `missing-script slots` > 0 | expected in T1 (no recovered code in the project) | baseline for T3 |

Lighting is baked into the bundles (lightmaps, probes, reflection probes are converted). There is no VR rig in T1 —
the scene's own player/rig scripts are missing on purpose.

## Step 2 — T2: audio (Q3)

1. Import audio-engine integration **2.03.12 from the project's site** into the same project (not the Asset Store's 2.02: `ERR_VERSION`;
   no audio-engine project needed; skip its setup wizard's bank step). Put spatial-audio plugin's Windows runtime
   (`spatialAudio.dll`, from spatial-audio plugin's download) in `Assets/Plugins/spatialaudio/x86_64/` as a Win64 plugin — 14 banks
   need the "spatial-audio plugin Spatializer" DSP.
2. Menu **Port Test → Enable audio-engine bank test**, rebuild (step 1.4).
3. `python tools/run_smoke.py --exe ... --content ... --audio` — the key is passed to the player via environment only.
4. `porttest_audio_*.txt`: expect `banks loaded 45/45`, an event count, and played events reaching `PLAYING`.

## Step 3 — T3: real compile + script binding (Q4)

Shortcut used on 2026-12-05 (no licensed packages needed for the compile):
`python tools/stage_recovered_code.py --project <proj> --packages --stubs` — adds the game's UPM packages at the
versions bundled with the editor and drops Rewind's rebuilt DLLs in `Assets/Plugins/RewindStubs` for the tweening library, Odin,
the localization library, audio-engine integration, the headset vendor, BrainCloud, … (signatures only; replace each by the real package before running).

1. Install the packages in `PACKAGES.md` (matching versions where known), then
   `python tools/verify_package_hashes.py --project <proj>` — `MATCH` = exact package the game used.
2. `python tools/stage_recovered_code.py --project <proj>` (copies `port/src` → `Assets/Recovered/` with asmdefs and
   lists any package assembly still missing). Regenerate `port/src` first with `python port/patches/apply_all.py --fresh`.
3. Let Unity compile; save the Console / `Editor.log` error list. Compare with the proxy gate
   (`_analysis/compile_gate`, 2,624 errors at 2026-12-04) — the difference is what the proxy could not see.
4. When it compiles (or with failing assemblies temporarily removed): rebuild the T1 player and rerun — the
   `missing-script slots` should fall to the non-studio remainder, and `bound … Footlong*` lines appear. New
   exceptions now come from recovered code running (`__Rewind` gaps throw `NotSupportedException` with a location).

## What to bring back

Reports (`porttest_report_*`, `porttest_audio_*`), `porttest_shots/`, `player_*.log`, Editor.log from T3,
`verify_package_hashes.py` output. Those files are enough to plan the next phase without access to the machine.

## Known limits

- HDR textures are RGBAHalf (4× BC6H size) — fine for testing.
- Normal maps are left in the mobile RGB layout (matches the shipped Vulkan programs; a D3D11 rebuild must swizzle).
- The patched container keeps the original u32 offsets: a full-game container (≈ 6 GB) will not fit one file; the
  port has to change `PackedFile` to 64-bit offsets or split modules (both are in recovered code we control).
- Batch mode only: TMP Essentials must be unpacked with `tools/extract_unitypackage.py "<project>/Library/PackageCache/com.unity.ugui@*/Package Resources/TMP Essential Resources.unitypackage" <project>`.

## T3 player run (recovered code in a player) — see RESULTS.md "T3 run 1"

Project `unity/PortRun` (copy of the compile-check project + real audio-engine / spatial-audio plugin + this kit). After changing port/src:
```
python port/unity_test_kit/tools/stage_recovered_code.py --project unity/PortRun --stubs
python port/vendor_patches/patch_audio_for_unity.py unity/PortRun        # once per audio-engine import
Unity.exe -batchmode -quit -nographics -projectPath unity/PortRun -executeMethod PortTest.Editor.PortTestSetup.Build -logFile unity/portrun_build.log
python port/unity_test_kit/tools/run_smoke.py --exe unity/PortRun/Builds/PortTest/PortTest.exe --content port/unity_test_kit_out --api vulkan --seconds 30
python port/unity_test_kit/tools/summarize_player_log.py port/unity_test_kit_out/player_*_vulkan.log
```
Extra player flags: `-porttest-gcstress` (forced GC at every player-loop phase, logged) and `-porttest-gcstress-sub`
(before every sub-system) for hunting memory corruption; `-job-worker-count 0` runs jobs on the main thread.

### Bisecting an intermittent crash (see RESULTS.md "T3 run 2")
```
python port/unity_test_kit/tools/crash_bisect.py --exe <PortTest.exe> --content port/unity_test_kit_out --runs 6 --tag base
    [--api vulkan|d3d11|d3d12] [--scene footlong.base_StartScreen] [--disable "Footlong.AI.,Footlong.Ballistics."]
    ["--extra=-porttest-drop-render-callbacks InfoTrailRenderSystem"] ["--extra=-force-gfx-direct"]
```
Runs the player N times and counts crashes (log `Crash!!!` or a non-zero exit); logs go to `bisect_<tag>_<i>.log`.
- `-porttest-disable-systems A,B` (`Assets/PortTest/Entities/SystemSwitch.cs`, compiled only with com.unity.entities):
  disables ECS systems whose name contains a string; `-porttest-list-systems` logs them all. A disabled system's own
  callbacks (e.g. RenderPipelineManager subscriptions made in OnCreate) still run.
- `-porttest-drop-render-callbacks A,B` (`Assets/PortTest/Runtime/RenderCallbackSwitch.cs`): removes
  RenderPipelineManager begin/end camera/context subscribers whose `Type.Method` contains a string;
  `-porttest-list-render-callbacks` logs them. Subscribers run in order and one that throws stops the rest.
- Unity's `-force-gfx-direct` (single-threaded rendering) and `--api` separate engine/threading effects from game code.

### Whole-game content and the game's own boot
```
python port/unity_test_kit/tools/build_test_content.py --all --out port/unity_test_kit_out_full      # ~4 min, ~8.2 GB, 3 files
python port/unity_test_kit/tools/run_boot.py --exe unity/PortRun/Builds/PortTest/PortTest.exe --content port/unity_test_kit_out_full [--scene-ref extref://footlong.base/SceneDef_Hub]
```
The game reads every `*.hdog` in the content folder (PCVRPlatform: `-footlong-content <dir>`, default `<game dir>/Content`).
Build the player with `PORTTEST_RELEASE=1` (see RESULTS "T3 run 3"). Two Claude sessions share unity/PortRun: announce
builds and player runs before starting them.

### the tweening library and hand diagnostics
- `--extra=-porttest-tween` (Game/TweenParity.cs): behavior checks of the recovered the tweening library (REPAIRS #121-#126),
  all in one frame with manually stepped tweens; logs `[PortTest] the tweening library parity: N passed, M failed` and each failure.
  It kills every tween between checks (the game's too): run it on its own.
- `--extra=-porttest-hand-jitter` (Game/HandJitterProbe.cs): every 5 s per hand the physical hand's lag and jitter near /
  away from colliders, near-collider frames whose velocity did not change while lagging (REPAIRS #127), the hand anchor's
  jitter against the controller, physics steps per frame, the fixed step, and the XR refresh rate it comes from.

### Odin (Sirenix) diagnostics
- `--extra=-porttest-odin` (Game/OdinParity.cs): the Odin Serializer recovered from the game (REPAIRS #132-#139).
  Round trips (binary and JSON) of every value kind it has a formatter / serializer for, then every loaded
  WorkOrderMatrix (the game's only Odin-serialized asset; Hub content): its Matrix, whether every cell comes from the
  asset's referenced objects, and whether re-serializing it with the recovered writer gives the asset's bytes exactly.
  Logs `[PortTest] Odin parity: N passed, M failed` and `[PortTest] Odin WorkOrderMatrix: ...`. Run it in the Hub
  (`--content port/unity_test_kit_out_full --scene-ref extref://footlong.base/SceneDef_Hub`).

### Facility runs
`--extra=-porttest-facility` (Game/FacilityAutopilot.cs) starts a campaign run from the Hub the way a player does and
reports level generation. The game's portal occlusion culling runs as on Quest (PROcclusionWorld re-lifted, REPAIRS
#130/#131; the PC stopgap #119 is retired). `-porttest-occlusion-stats` (Game/OcclusionStats.cs) logs the camera's room,
rooms visible, occludables hidden, and the camera room's portals every 2 s; `-porttest-occlusion-open` holds every portal
open (to check the traversal); `-porttest-no-occlusion` (Game/OcclusionOff.cs) still switches it off, as a diagnostic.
