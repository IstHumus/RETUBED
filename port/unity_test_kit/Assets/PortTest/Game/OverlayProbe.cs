using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Footlong;
using Footlong.Content;
using UnityEngine;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // -porttest-overlay [-porttest-overlay-scene <extref>]: the scene-transition loading overlay on PC (port/REPAIRS.md
    // #316). Start in a content scene (e.g. the Hub); the probe runs one transition (to the given scene, else the current
    // one again) and checks, against the Quest build:
    //  1. The scene manager in charge has the loading screen prefab (every content scene's SceneManager has one; the
    //     LoadingScene's has none). Fails while the kit's own SceneManager is kept across scenes (GameBoot
    //     dontDestroyOnLoad = true; the shipped LoadingScene's is false), because each content scene's manager then
    //     destroys itself in Singleton.Awake.
    //  2. FLSceneManager._loadingScreen appears 0.3 s after the transition starts (WaitForSecondsAsync(0.3f) after the
    //     0.25 s fade, SceneTransitionAsync MoveNext), with its OverlayRenderer showing.
    //  3. Its GameObject is where OverlayRenderer.Show puts the Quest quad layer: 2 m (prefab distance) ahead of the head
    //     sampled that frame, along the horizontal forward, at head height, facing that way; lossyScale 0.5 (prefab size).
    //  4. PC stand-in present: a PCOverlayQuad on it, a quad child at the same world pose (so 0.5 m x 0.5 m), on a layer
    //     the overlay's own camera does not render, with the overlay's RenderTexture as its texture.
    //  5. Drawn after post-processing: a URP Overlay camera (no post-processing) that renders the quad's layer is in the
    //     camera stack of every enabled camera rendering to the headset (base, no target texture).
    //  6. Hidden 0.5 s after the new scene is activated (FinishLoadingScreen: WaitForSecondsAsync(0.5f), then Destroy when
    //     there is no Facility), and everything the PC stand-in added is gone (camera object, stack entries).
    // Oracle: positions and sizes come from the head transform and the prefab's serialized values (size 0.5, distance 2),
    // times from the game's await constants; none is computed by PCOverlayQuad. Not checked: the image on the headset
    // (look for the icon and "Retubing..." 2 m ahead on a black view during the load).
    // Logs "[PortTest] overlay: PASS|FAIL <check> | <detail>" and "[PortTest] overlay: N passed, M failed".
    public sealed class OverlayProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-overlay") < 0) return;
            var go = new GameObject("PortTest.OverlayProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<OverlayProbe>();
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        int passed, failed;

        void Check(string what, bool ok, object detail = null)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] overlay: {(ok ? "PASS" : "FAIL")} {what}" + (detail != null ? " | " + detail : ""));
        }

        static void Log(string s) => Debug.Log("[PortTest] overlay: " + s);

        static object Static(Type t, string name)
        {
            var f = t.GetField(name, Any);
            if (f != null) return f.GetValue(null);
            var p = t.GetProperty(name, Any);
            return p?.GetValue(null);
        }

        static List<Camera> HeadsetCameras()
        {
            var list = new List<Camera>();
            foreach (var c in Camera.allCameras)
            {
                if (c.targetTexture != null || c.stereoTargetEye == StereoTargetEyeMask.None) continue;
                if (!c.TryGetComponent(out UniversalAdditionalCameraData d) || d.renderType != CameraRenderType.Base) continue;
                list.Add(c);
            }
            return list;
        }

        float activatedAt = -1f;

        IEnumerator Start()
        {
            SceneManager.activeSceneChanged += (a, b) => activatedAt = Time.time;
            // a content scene with a player, not mid-transition
            float t0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null || Static(typeof(FLSceneManager), "_loadingScene") != null || FLSceneManager._loadingScreen != null)
            {
                if (Time.realtimeSinceStartup - t0 > 300f) { Log("no content scene with a player after 300 s - giving up"); yield break; }
                yield return null;
            }
            yield return new WaitForSecondsRealtime(3f);

            var mgr = Singleton<FLSceneManager>.I;
            var prefab = mgr != null ? typeof(FLSceneManager).GetField("loadingScreenPrefab", Any)?.GetValue(mgr) as GameObject : null;
            Check("1 scene manager in charge has the loading screen prefab", prefab != null,
                mgr == null ? "no FLSceneManager" : $"manager '{mgr.name}' in scene '{mgr.gameObject.scene.name}', prefab {(prefab != null ? prefab.name : "null")}");

            SceneDef target = null;
            var targetRef = Arg("-porttest-overlay-scene");
            if (!string.IsNullOrEmpty(targetRef))
            {
                if (!ExternalReference<SceneDef>.Create(targetRef).TryGetAsset(out target)) target = null;
            }
            else target = Static(typeof(FLSceneManager), "_currentScene") as SceneDef;
            if (target == null) { Log("no scene to go to (" + (targetRef ?? "current scene") + ")"); Summary(); yield break; }

            Type quadType = Type.GetType("Footlong.PortCompat.PCOverlayQuad, Footlong");
            float start = Time.time;
            activatedAt = -1f;
            Log($"transition to {target.name} at t={start:0.000}");
            _ = FLSceneManager.SceneTransitionAsync(target, keepPlayerState: false, keepPlayerHealth: false);

            // 2. the loading screen appears
            LoadingScreen ls = null;
            Vector3 headPos = default, headFwd = default;
            while (Time.time - start < 10f)
            {
                yield return null;
                ls = FLSceneManager._loadingScreen;
                if (ls != null)
                {
                    // the frame OverlayRenderer.Show ran in (an Awaitable continuation before this coroutine)
                    var head = Singleton<Player>.I != null ? Singleton<Player>.I.Head : null;
                    if (head != null) { headPos = head.position; headFwd = head.forward; }
                    break;
                }
            }
            if (ls == null)
            {
                Check("2 loading screen shown", false, "FLSceneManager._loadingScreen stayed null for 10 s (see check 1)");
                Summary(); yield break;
            }
            float shownAfter = Time.time - start;
            var overlay = ls.overlay;
            bool showing = overlay != null && (bool)typeof(OverlayRenderer).GetField("isShowing", Any).GetValue(overlay);
            Check("2 loading screen shown 0.3 s after the transition starts", showing && shownAfter >= 0.25f && shownAfter <= 0.6f,
                $"after {shownAfter:0.000} s, isShowing {showing}");
            if (overlay == null) { Summary(); yield break; }

            // 3. where OverlayRenderer.Show puts it (the Quest layer's pose), checked before the scene changes
            yield return new WaitForEndOfFrame();
            var flat = new Vector3(headFwd.x, 0f, headFwd.z);
            flat = flat.sqrMagnitude > 1e-10f ? flat.normalized : Vector3.zero;
            var expectPos = headPos + flat * 2f;
            var tr = overlay.transform;
            float posErr = Vector3.Distance(tr.position, expectPos);
            float angErr = flat == Vector3.zero ? 0f : Quaternion.Angle(tr.rotation, Quaternion.LookRotation(flat));
            Check("3 overlay 2 m ahead of the head, facing its horizontal forward, 0.5 m", posErr < 0.05f && angErr < 2f && Mathf.Abs(tr.lossyScale.x - 0.5f) < 1e-3f && Mathf.Abs(tr.lossyScale.y - 0.5f) < 1e-3f,
                $"pos {tr.position} expected {expectPos} (err {posErr:0.000} m), angle err {angErr:0.0} deg, lossyScale {tr.lossyScale}");

            // 4. the PC stand-in
            Component pc = quadType != null ? overlay.GetComponent(quadType) : null;
            MeshRenderer quad = null;
            foreach (var r in overlay.GetComponentsInChildren<MeshRenderer>(true))
                if (r.name.StartsWith("PC overlay quad")) quad = r;
            int rtMask = overlay.camera != null ? overlay.camera.cullingMask : 0;
            bool quadOk = quad != null && Vector3.Distance(quad.transform.position, tr.position) < 1e-4f && Quaternion.Angle(quad.transform.rotation, tr.rotation) < 0.01f
                          && (quad.transform.lossyScale - tr.lossyScale).sqrMagnitude < 1e-8f && (rtMask & (1 << quad.gameObject.layer)) == 0
                          && quad.sharedMaterial != null && quad.sharedMaterial.mainTexture == overlay.RenderTexture && overlay.RenderTexture != null;
            Check("4 PC quad at the overlay's pose and size, with its RenderTexture", pc != null && quadOk,
                quadType == null ? "PCOverlayQuad type not in Footlong (316 not integrated)" :
                pc == null ? "no PCOverlayQuad on the overlay" : quad == null ? "no quad child" :
                $"layer {quad.gameObject.layer} (overlay camera mask 0x{rtMask:X}), lossyScale {quad.transform.lossyScale}, texture {(quad.sharedMaterial != null ? quad.sharedMaterial.mainTexture : null)}");

            // 5. stacked over every camera rendering to the headset
            var cams = HeadsetCameras();
            var detail = new List<string>();
            bool allStacked = cams.Count > 0;
            foreach (var c in cams)
            {
                var stack = c.GetComponent<UniversalAdditionalCameraData>().cameraStack;
                Camera ov = null;
                if (stack != null)
                    foreach (var s in stack)
                        if (s != null && quad != null && (s.cullingMask & (1 << quad.gameObject.layer)) != 0 && s.TryGetComponent(out UniversalAdditionalCameraData sd)
                            && sd.renderType == CameraRenderType.Overlay && !sd.renderPostProcessing) ov = s;
                allStacked &= ov != null;
                detail.Add($"'{c.name}' ({c.gameObject.scene.name}): {(ov != null ? ov.name : "none")}");
            }
            Check("5 overlay camera (no post-processing) stacked on the headset cameras", allStacked, string.Join("; ", detail));

            // 6. hidden 0.5 s after activation; nothing left behind
            while (FLSceneManager._loadingScreen != null && Time.time - start < 60f) yield return null;
            float hiddenAt = Time.time;
            yield return null;
            yield return null;
            bool facility = Singleton<Facility>.I != null;
            float afterActivation = activatedAt >= 0f ? hiddenAt - activatedAt : -1f;
            bool leftovers = GameObject.Find("PC overlay camera (port)") != null;
            int nullEntries = 0;
            foreach (var c in HeadsetCameras())
            {
                var stack = c.GetComponent<UniversalAdditionalCameraData>().cameraStack;
                if (stack != null) foreach (var s in stack) if (s == null || s.name.StartsWith("PC overlay camera")) nullEntries++;
            }
            Check("6 hidden 0.5 s after the scene is activated, nothing left behind",
                (facility || (afterActivation >= 0.45f && afterActivation <= 0.8f)) && !leftovers && nullEntries == 0,
                $"{(facility ? "Facility (hidden when generation is done) " : "")}hidden {afterActivation:0.000} s after activation, overlay camera left {leftovers}, stale stack entries {nullEntries}");
            Summary();
        }

        void Summary() => Log($"{passed} passed, {failed} failed");
    }
}
