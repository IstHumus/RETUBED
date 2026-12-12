using System;
using System.Reflection;
using Footlong;
using Unity.XR.CoreUtils;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SpatialTracking;

namespace PortTest
{
    // The game's own boot, as its built-in LoadingScene (APK data.unity3d level0) sets it up - see
    // _analysis/asset_spike/apkscenes.py and _analysis/work/bootflow/NOTES.md:
    //   voxelEnvGrid Startup (27 planes, VoxelEnv material), CoreSystems/Player (XROrigin) / Playspace / Head (Camera,
    //   URP camera data, TrackedPoseDriver, FMOD StudioListener), CoreSystems/Managers/Platform (Footlong.Platform),
    //   CoreSystems/Managers/SceneManager (Footlong.FLSceneManager), CoreSystems/ViewFade (Volume + ViewFade), and the
    //   "Loading Screen" canvas whose StartupLoadingScreen runs the sequence (three logo screens):
    //   platform -> ContentLoadManager.Initialize(platform content path, owned modules) -> SceneDef_StartScreen (the main
    //   menu and save selector; StartupOptions -> SceneDef_Hub). That is the Quest app's opening.
    // The voxel grid and the Loading Screen come from the shipped level0 (QuestLoadingScene: bundles + JSON written by
    // _analysis/work/bootflow/tools/build_loadingscene_bundle.py into the content folder); without those files the old
    // placeholder screens (TextMesh) are used.
    // Only built with recovered code (asmdef PortTest.Game). Command line:
    //   -porttest-boot                    run the game's boot instead of the bundle smoke test
    //   -porttest-scene-ref <extref>      initial scene instead of StartScreen (the shortcut for automated tests), e.g.
    //                                     extref://footlong.base/SceneDef_Sandbox_IndoorRange (BuildDebugOverrides)
    //   -footlong-content <dir>           read by PCVRPlatform (REPAIRS #074): the folder with the .hdog files
    public static class GameBoot
    {
        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        public static bool Enabled => Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-boot") >= 0;

        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        // the game's layer 30 "PostProcessing" (TagManager, globalgamemanagers): ViewFade and the player's post volumes
        public const int PostProcessingLayer = 30;

        static void Set(object target, string field, object value)
        {
            var t = target is Type tt ? tt : target.GetType();
            FieldInfo f = null;
            for (var x = t; x != null && f == null; x = x.BaseType) f = x.GetField(field, Any);
            if (f == null) { Debug.LogError($"[PortTest] boot: no field {t.Name}.{field}"); return; }
            f.SetValue(target is Type ? null : target, value);
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            if (!Enabled) return;
            var sceneRef = Arg("-porttest-scene-ref");
            if (!string.IsNullOrEmpty(sceneRef))
            {
                var o = ScriptableObject.CreateInstance<BuildDebugOverrides>();
                o.InitialSceneRef = sceneRef;
                Set(typeof(BuildDebugOverrides), "_instance", o);
                Set(typeof(BuildDebugOverrides), "_hasSearched", true);
            }
            Debug.Log("[PortTest] boot: the game's LoadingScene set-up, initial scene " + (sceneRef ?? "(StartScreen)"));

            var core = new GameObject("CoreSystems");
            core.SetActive(false);

            // Player: XR origin with the tracked head
            var player = new GameObject("Player"); player.transform.SetParent(core.transform, false);
            var playspace = new GameObject("Playspace"); playspace.transform.SetParent(player.transform, false);
            var head = new GameObject("Head"); head.transform.SetParent(playspace.transform, false);
            var cam = head.AddComponent<Camera>();
            cam.nearClipPlane = 0.01f; cam.farClipPlane = 1000f; cam.tag = "MainCamera";
            cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = Color.black;
            var camData = head.AddComponent<UniversalAdditionalCameraData>();
            // as level0's Head (wp-fade, _analysis/work/fade/level0_fade.py): post-processing on, volumes from layer 30 only
            camData.renderPostProcessing = true;
            camData.volumeLayerMask = 1 << PostProcessingLayer;
            var tpd = head.AddComponent<TrackedPoseDriver>();
            tpd.SetPoseSource(TrackedPoseDriver.DeviceType.GenericXRDevice, TrackedPoseDriver.TrackedPose.Center);
            head.AddComponent<FMODUnity.StudioListener>();
            var origin = player.AddComponent<XROrigin>();
            origin.Origin = player;
            origin.CameraFloorOffsetObject = playspace;
            origin.Camera = cam;
            origin.RequestedTrackingOriginMode = XROrigin.TrackingOriginMode.Floor;

            // Managers
            var managers = new GameObject("Managers"); managers.transform.SetParent(core.transform, false);
            var platformGo = new GameObject("Platform"); platformGo.transform.SetParent(managers.transform, false);
            var platform = platformGo.AddComponent<Platform>();
            platform.dontDestroyOnLoad = true;
            var sceneMgrGo = new GameObject("SceneManager"); sceneMgrGo.transform.SetParent(managers.transform, false);
            var sceneMgr = sceneMgrGo.AddComponent<FLSceneManager>();
            // ChallengesHelper: level0 carries it under CoreSystems since v200596 (MainMenuController.Start reads
            // Singleton<ChallengesHelper>.I; before, each content scene brought its own). Its shipped values
            // (dontDestroyOnLoad on, ipsecMode 1, workorderAdjacent off) are applied by QuestLoadingScene.
            var challengesGo = new GameObject("ChallengesHelper"); challengesGo.transform.SetParent(core.transform, false);
            var challenges = challengesGo.AddComponent<ChallengesHelper>();
            challenges.dontDestroyOnLoad = true;
            sceneMgr.dontDestroyOnLoad = false;   // as the shipped LoadingScene SceneManager (level0 #167): each content scene brings its own, with the loading-screen prefab (#316)

            // ViewFade: as level0's CoreSystems/ViewFade (wp-fade, _analysis/work/fade/level0_fade.py). It outlives every
            // scene (dontDestroyOnLoad) and each content scene's own ViewFade destroys itself in Singleton.Awake, so this
            // volume is the one every Head camera must see: GameObject on layer 30 "PostProcessing" (the Head cameras' volume
            // mask is 0x40000000: level0, the Hub, the shared CoreSystems prefabs; scene_cams.py), global, priority 100, weight 1, profile "ViewFade Profile"
            // = one ColorAdjustments with ONLY colorFade overridden (the other parameters left to the scene's volumes and
            // to the pause menu's layer-30 volume, priority 10, saturation -90).
            var fadeGo = new GameObject("ViewFade"); fadeGo.transform.SetParent(core.transform, false);
            fadeGo.layer = PostProcessingLayer;
            var volume = fadeGo.AddComponent<UnityEngine.Rendering.Volume>();
            volume.isGlobal = true; volume.priority = 100f; volume.weight = 1f;
            var profile = ScriptableObject.CreateInstance<VolumeProfile>();
            profile.name = "ViewFade Profile";
            var colorAdjustments = profile.Add<ColorAdjustments>(false);
            colorAdjustments.colorFade.overrideState = true;   // value (0, 0, 0, 0) as shipped; ViewFade.OnEnable sets it
            volume.sharedProfile = profile;
            var fade = fadeGo.AddComponent<ViewFade>();
            fade.dontDestroyOnLoad = true;
            Set(fade, "effectVolume", volume);

            // level0's own voxel grid and Loading Screen (wp-bootflow): the logo screens the Quest app shows, with the
            // values level0 has for the camera, the XR origin, the pose driver, the listener, Platform and FLSceneManager
            // (Platform.dontDestroyOnLoad is false in level0: StartScreen's CoreSystems brings the next one)
            var quest = QuestLoadingScene.TryLoad(Arg("-footlong-content"));
            bool built = false;
            if (quest != null)
            {
                try { built = quest.Build(core); }
                catch (Exception e) { Debug.LogError("[PortTest] boot: Quest LoadingScene failed: " + e); built = false; }
                if (built)
                {
                    quest.ApplyCamera(cam);
                    quest.ApplyRenderSettings();
                }
                else foreach (var r in quest.Roots) UnityEngine.Object.Destroy(r);
            }
            if (!built)
            {
                // placeholder: the loading screen that runs the boot sequence
                var loadingGo = new GameObject("StartupLoadingScreen"); loadingGo.transform.SetParent(core.transform, false);
                var screens = new GameObject[3];
                string[] texts = { "H3VR2 PC  -  starting", "loading content", "loading scene" };
                for (int i = 0; i < 3; i++)
                {
                    screens[i] = new GameObject("Screen" + i);
                    screens[i].transform.SetParent(loadingGo.transform, false);
                    var tm = screens[i].AddComponent<TextMesh>();
                    tm.text = texts[i]; tm.anchor = TextAnchor.MiddleCenter; tm.characterSize = 0.05f; tm.fontSize = 64;
                }
                var loading = loadingGo.AddComponent<StartupLoadingScreen>();
                Set(loading, "_playerHead", head.transform);
                Set(loading, "screens", screens);
            }

            core.SetActive(true);   // Awake order: Platform (InitializePlatform), FLSceneManager, ViewFade[, placeholder loading screen]
            if (built)
                foreach (var r in quest.Roots) r.SetActive(true);   // level0's roots in its order: voxelEnvGrid Startup, Loading Screen (StartupLoadingScreen.Awake)
        }
    }
}
