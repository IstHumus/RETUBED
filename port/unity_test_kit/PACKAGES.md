# What the shipped build was made with

Recovered 2026-12-04 from the APK only (no project files exist). "Hash" = Unity 6 `Library/PackageCache` folder
suffix found in the game's metadata; `tools/verify_package_hashes.py --project <proj>` checks an installed package
against it (same hash ⇒ same package build).

## Engine

| Item | Value | Evidence |
|---|---|---|
| Unity | **6000.3.3f1** | every bundle header, metadata |
| Render pipeline | URP (version is locked to the editor) | `Unity.RenderPipelines.Universal.*` assemblies |
| Quest boot flags | Vulkan, fragment density map on, gfx jobs, linear | `boot.config` |

## UPM packages

| Package | Version | Confidence | Evidence / hash | Needed for |
|---|---|---|---|---|
| com.unity.inputsystem | **1.17.0** | exact | `InputSystem.kAssemblyVersion`; `02433b2481ab` | T3 |
| com.unity.xr.interaction.toolkit | 3.3.x | minor | help URL `@3.3`; `8a8cfde33e41` | T3 (31 scripts in assets) |
| com.unity.xr.core-utils | 2.0.x | minor | help URL; `f0450cbac8d6` | T3 |
| com.unity.xr.legacyinputhelpers | 2.1.x | minor | help URL; `9535ff2c27ac` | T3 (`TrackedPoseDriver`) |
| com.unity.xr.openxr | 1.16.0 | likely | `libUnityOpenXR.so` string; `ef0033a586bf` | T3, VR |
| com.unity.xr.management | ? | — | `e3a3882b360a` | T3 |
| com.unity.ai.navigation | 2.0.x | minor | help URL; `c33a115e9883` | T3 |
| com.unity.ugui (incl. TextMeshPro) | 2.0.x | minor | help URL; `8873725e650d` | T1 (UI in scenes), T3 |
| com.unity.render-pipelines.core / universal | editor-locked | exact by editor | `b5371ec5a8ac` | T1, T3 |
| com.unity.entities | 1.x | — | `8cc175c78756`; serialization format 78 | T3 |
| com.unity.entities.graphics | 1.x | — | `b5621cc7bc48` | T3 |
| com.unity.burst / collections / mathematics | ? | — | `973857688024` / `14e905e9bd30` / `19a9377c4ffa` | T3 |
| com.unity.serialization / profiling.core / timeline / memoryprofiler | ? | — | `c463b52e88d7` / `8a49f7027d06` / `7f8b2fb101b6` / `34fef3cbda0a` | T3 (memoryprofiler: no) |
| com.vendor.xr.sdk.core (`Vendor.VR`) | v83-era | medium | OVRPlugin **1.115.0** in `libOVRPlugin.so` | T3 (PC: stub or replace) |
| com.vendor.xr.sdk.platform (`Vendor.Platform`) | **83.0.0** | high | `ovr-version:platform-sdk-android:83.0.0`; `9e2d6d5fa75b` | T3 (PC: stub) |
| com.vendor.xr.sdk.haptics (`Haptics`) | ? | — | `c3494ba5707d` | T3 |
| com.bitheads.braincloud | ? | — | `8a23258ce867` | T3 |
| com.vendor.spatialaudio-audio | ? (2.2.1 works) | — | `e422cb6f88b7`; native `libspatialAudio.so`. Windows build: spatial-audio plugin download (2.2.1: `_Runtimes.zip` windows/x86_64 DLL, `_UnityIntegration.zip` UPM tgz) — **all 14 dependent banks load with it** | T2 (done), T3 |

## Non-UPM (Asset Store / vendor) — must be licensed by you

| Item | Version | Evidence | Needed for |
|---|---|---|---|
| audio-engine integration (`AudioUnity`, + Resonance, Haptics plugins) | **2.03.12** | `AUDIO.VERSION.number = 0x20312` | T2, T3 — must be 2.03.x from the project's site: the Asset Store's 2.02.35 rejects every bank (`ERR_VERSION`) |
| the tweening library (+ `Tween.Modules`) | not recoverable (latest is fine) | assemblies | T3 |
| Odin Inspector / Serializer (`Sirenix.*`) | not recoverable | assemblies | T3 |
| the localization library (`Loc.Runtime`) | not recoverable | assembly (asmdef'd in the project) | T3 |
| LoopScrollRect (`LoopScrollRect.Runtime`) | not recoverable | assembly | T3 |
| PhysicsCreator | not recoverable | assembly, 1 script in assets | T3 |
| the Markdown component MarkdownSupport (+ Markdig, Highlight) | not recoverable | assemblies | T3 |
| Newtonsoft.Json | `com.unity.nuget.newtonsoft-json` (any 3.x) | assembly | T3 |

## Studio assemblies

Recovered (in `port/src`): Footlong, FootlongAI, Footlong.Ballistics, Footlong.Content.Definitions,
Footlong.Content.System, Footlong.Damage, Footlong.Save, Footlong.Platforms.Meta.
**Not yet recovered:** `Assembly-CSharp` (contains `GraphicsSetter`, referenced by the assets), `BallisticTesting`,
`FootAITesting` (test assemblies; likely not needed). Their references are in `tools/recovered_assembly_refs.tsv`.

## Third-party code recovered from the game itself (2026-12-06)

| Assembly | State |
|---|---|
| Loc.Runtime | compiled from Rewind's recovered source (REPAIRS #102): 87 types, 23 methods with gaps, repaired; RTL letter shaping returns text unshaped |
| the tweening library, Tween.Modules | compiled from the game's own copy (REPAIRS #121-#126, 2026-12-07): `rewind decompile --assembly the tweening library --assembly Tween.Modules` (source merged into `_analysis/v200584/rewind_out/src`), then the pipeline; every placeholder and compile error re-lifted against the machine code (fully shared generics, TweenManager.FilteredOperation, Shake, SetOrientation, exception handlers), plus the silent decompile defects found by sweeping for them (memory reinterpretations through longs, a long unboxed as Color?, null receivers, lost assignments). 0 errors, 0 placeholders. Staged as asmdef assemblies (the game's assemblies reference them by name; the Rewind stubs are dropped). Behavior checks: `-porttest-tween` (kit TweenParity) |
| Sirenix (Odin) | compiled from the game's own copy (REPAIRS #132-#142, 2026-12-07): `rewind decompile --assembly Sirenix.Serialization --assembly Sirenix.Utilities --assembly Sirenix.OdinInspector.Attributes --assembly Sirenix.Serialization.Config` (source merged into `_analysis/v200584/rewind_out/src`), then the pipeline. Gaps in Sirenix.Serialization filled from Odin Serializer's open source (Apache-2.0, license in `port/patches/135_odin_serializer_LICENSE.txt`) at the game-era revision ba19025, method by method after checks against the game build; Sirenix.Utilities' shared classes likewise. Odin Inspector itself is commercial: only the runtime parts the game ships are here, recovered from the game. Left: 407 placeholders in Sirenix.Utilities (Odin Inspector editor / utility code the game never runs); Serialization, Config, and Attributes have none |
