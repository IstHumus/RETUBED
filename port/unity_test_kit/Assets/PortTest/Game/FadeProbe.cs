using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Footlong;
using Footlong.Content;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // -porttest-fade [-porttest-fade-scene <extref>] [-porttest-fade-black <lum>]: the ViewFade fade to black (wp-fade).
    // Start in a content scene with a player (e.g. the Hub). Once it has run 3 s the probe renders, every frame, an
    // offscreen copy of the headset camera (the Player's Head camera: same pose, culling mask, clear, HDR, MSAA,
    // post-processing and volume layer mask; no XR, 160x90) and reads its mean luminance (Rec.709 weights on the 8-bit
    // output, 0..1). It does not see the loading overlay quad (layer 20-29, outside the Head's culling mask), as the
    // Quest compositor layer is not in the eye buffer either.
    //  K1 the ViewFade volume is visible to the headset camera (its GameObject layer is in the camera's volume mask).
    //  K2 the ViewFade volume is set up as shipped (APK level0 CoreSystems/ViewFade and every content scene's: layer 30,
    //     global, priority 100, weight 1, profile with one ColorAdjustments whose only overridden parameter is colorFade).
    //  K3 the headset camera has post-processing on (level0 and Hub Head: renderPostProcessing 1, volume mask 0x40000000).
    //  A  ViewFade.FadeToColor(black, 0.25) alone: A1 the picture is black (luminance below -porttest-fade-black,
    //     default 0.02) 0.15-0.40 s after the call, with an in-between frame first (a fade, not a cut); A2 stays black for
    //     0.5 s; A3 FadeToColor(clear, 0.25) brings it back to at least 80 % of the baseline within 0.5 s.
    //  B  a real transition, FLSceneManager.SceneTransitionAsync(target, false, false) (target: -porttest-fade-scene,
    //     else the current scene again; the game's own fade: FadeToColor(black, 0.25), WaitForSecondsAsync(0.3), load,
    //     FadeInAfterDelay = black, wait 0.6 s, FadeToColor(clear, 0.5)): B1 black 0.15-0.40 s after the start with an
    //     in-between frame first; B2 every frame black from then until 0.5 s after the new scene is activated; B3 the
    //     picture comes back 0.5-1.5 s after activation and the last frames are not black.
    // Oracle: the rendered image (independent of how the fade is wired); times are the game's constants (FLSceneManager
    // SceneTransitionAsync / FadeInAfterDelay, ViewFade.FadeToColor). The baseline must be brighter than 0.03, else A/B
    // are reported as inconclusive. The game's pause on focus loss is blocked while the probe runs (Pause.BlockPauseUnpause).
    // Images (mirror camera, PNG): <-porttest-content dir>/porttest_fade_<moment>.png.
    // Logs "[PortTest] fade: PASS|FAIL <check> | <detail>", the luminance curves, and "[PortTest] fade: N passed, M failed".
    [DefaultExecutionOrder(32002)]
    public sealed class FadeProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        const int ShippedLayer = 30;          // "PostProcessing" (TagManager)
        const float ShippedPriority = 100f;   // level0 / Hub ViewFade Volume
        const float MinBaseline = 0.03f;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-fade") < 0) return;
            var go = new GameObject("PortTest.FadeProbe");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<FadeProbe>();
            p.blackThreshold = Num(args, "-porttest-fade-black", 0.02f);
            int i = Array.IndexOf(args, "-porttest-content");
            p.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
        }

        static float Num(string[] a, string k, float dflt)
        {
            int i = Array.IndexOf(a, k);
            return i >= 0 && i + 1 < a.Length && float.TryParse(a[i + 1], System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : dflt;
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        static void Log(string s) => Debug.Log("[PortTest] fade: " + s);

        static object Static(Type t, string name)
        {
            var f = t.GetField(name, Any);
            if (f != null) return f.GetValue(null);
            return t.GetProperty(name, Any)?.GetValue(null);
        }

        int passed, failed;
        float blackThreshold;
        string outDir;

        void Check(string what, bool ok, object detail = null)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] fade: {(ok ? "PASS" : "FAIL")} {what}" + (detail != null ? " | " + detail : ""));
        }

        void Inconclusive(string what, object detail) => Log($"INCONCLUSIVE {what} | {detail}");

        // ---------------------------------------------------------------- mirror camera

        Camera mirror, lastHead;
        RenderTexture rt;
        Texture2D readback;
        bool running;

        static Camera HeadCamera(Camera exclude)
        {
            try
            {
                var p = Singleton<Player>.I;
                if (p != null && p.Head != null && p.Head.TryGetComponent(out Camera c) && c.isActiveAndEnabled) return c;
            }
            catch (Exception) { }
            var m = Camera.main;
            return m != null && m != exclude ? m : null;
        }

        void BuildMirror()
        {
            rt = new RenderTexture(160, 90, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "PortTest fade mirror" };
            rt.Create();
            readback = new Texture2D(rt.width, rt.height, TextureFormat.RGBA32, false);
            var go = new GameObject("PortTest fade mirror camera");
            DontDestroyOnLoad(go);
            mirror = go.AddComponent<Camera>();
            mirror.stereoTargetEye = StereoTargetEyeMask.None;
            mirror.targetTexture = rt;
            go.AddComponent<UniversalAdditionalCameraData>();
            Sync();
        }

        // pose every frame; settings whenever the headset camera changes (each scene brings its own Player / Head)
        void Sync()
        {
            if (mirror == null) return;
            var h = HeadCamera(mirror);
            if (h == null) return;   // between scenes: keep the last pose and settings
            mirror.transform.SetPositionAndRotation(h.transform.position, h.transform.rotation);
            if (h == lastHead) return;
            lastHead = h;
            mirror.cullingMask = h.cullingMask;
            mirror.clearFlags = h.clearFlags;
            mirror.backgroundColor = h.backgroundColor;
            mirror.allowHDR = h.allowHDR;
            mirror.allowMSAA = h.allowMSAA;
            mirror.nearClipPlane = h.nearClipPlane;
            mirror.farClipPlane = h.farClipPlane;
            mirror.fieldOfView = UnityEngine.XR.XRSettings.enabled ? 90f : h.fieldOfView;
            var md = mirror.GetComponent<UniversalAdditionalCameraData>();
            var hd = h.GetComponent<UniversalAdditionalCameraData>();
            md.renderPostProcessing = hd != null && hd.renderPostProcessing;
            md.volumeLayerMask = hd != null ? hd.volumeLayerMask : (LayerMask)1;
            md.renderShadows = hd == null || hd.renderShadows;
            md.stopNaN = hd != null && hd.stopNaN;
            md.dithering = hd != null && hd.dithering;
            md.antialiasing = AntialiasingMode.None;
            Log($"mirror follows camera '{h.name}' (scene '{h.gameObject.scene.name}'): cullingMask 0x{h.cullingMask:X}, postProcessing {md.renderPostProcessing}, " +
                $"volumeMask 0x{md.volumeLayerMask.value:X}, hdr {h.allowHDR}, clear {h.clearFlags}");
        }

        void LateUpdate()
        {
            if (!running) return;
            Sync();
            try
            {
                if (Pause.IsPaused) { Pause.BlockPauseUnpause = false; Pause.ForceUnpauseGame(); Log("game was paused - unpaused"); }
                Pause.BlockPauseUnpause = true;   // the game unblocks 2 s after a load (UnblockPausingAfterABit); keep it held
            }
            catch (Exception) { }
        }

        struct Sample { public float t, lum; }
        readonly List<Sample> samples = new List<Sample>();

        float ReadLum()
        {
            var prev = RenderTexture.active;
            try
            {
                RenderTexture.active = rt;
                readback.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0, false);
            }
            finally { RenderTexture.active = prev; }
            var px = readback.GetPixels32();
            double s = 0;
            foreach (var p in px) s += 0.2126 * p.r + 0.7152 * p.g + 0.0722 * p.b;
            return (float)(s / (px.Length * 255.0));
        }

        void SavePng(string tag)
        {
            try
            {
                readback.Apply(false);
                var path = Path.Combine(outDir, $"porttest_fade_{tag}.png");
                File.WriteAllBytes(path, readback.EncodeToPNG());
                Log($"image {tag} -> {path}");
            }
            catch (Exception ex) { Log($"png {tag} failed: {ex.Message}"); }
        }

        // samples every frame (end of frame, after the mirror rendered) for `seconds` or until `until` is true
        IEnumerator Collect(float seconds, Func<bool> until = null, Action<Sample> each = null)
        {
            float end = Time.realtimeSinceStartup + seconds;
            while (Time.realtimeSinceStartup < end && (until == null || !until()))
            {
                yield return new WaitForEndOfFrame();
                var s = new Sample { t = Time.realtimeSinceStartup, lum = ReadLum() };
                samples.Add(s);
                each?.Invoke(s);
            }
        }

        string Curve(float t0, float from, float to)
        {
            var sb = new StringBuilder();
            foreach (var s in samples)
            {
                float t = s.t - t0;
                if (t < from || t > to) continue;
                sb.Append($"{t:0.000}:{s.lum:0.000} ");
            }
            return sb.ToString();
        }

        IEnumerable<Sample> Between(float a, float b) => samples.Where(s => s.t >= a && s.t <= b);

        // ---------------------------------------------------------------- the run

        float activatedAt = -1f;
        bool pauseBefore;

        IEnumerator Start()
        {
            SceneManager.activeSceneChanged += (a, b) => { if (activatedAt < 0f) activatedAt = Time.realtimeSinceStartup; };
            float w0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null || Static(typeof(FLSceneManager), "_loadingScene") != null || FLSceneManager._loadingScreen != null)
            {
                if (Time.realtimeSinceStartup - w0 > 300f) { Log("no content scene with a player after 300 s - giving up"); yield break; }
                yield return null;
            }
            yield return new WaitForSecondsRealtime(3f);

            pauseBefore = Pause.BlockPauseUnpause;
            running = true;
            BuildMirror();
            try { ConfigChecks(); } catch (Exception ex) { Log("config checks failed: " + ex); }

            // ---- A: the fade alone
            samples.Clear();
            yield return Collect(0.3f);
            float baseA = samples.Count > 0 ? samples.Average(s => s.lum) : 0f;
            SavePng("A_baseline");
            Log($"A baseline luminance {baseA:0.000} ({samples.Count} frames)");
            float t0 = Time.realtimeSinceStartup;
            ViewFade.FadeToColor(new Color(0f, 0f, 0f), 0.25f);
            bool savedMid = false, savedBlack = false;
            yield return Collect(0.75f, null, s =>
            {
                float t = s.t - t0;
                if (!savedMid && t > 0.1f && t < 0.2f) { savedMid = true; SavePng("A_mid"); }
                if (!savedBlack && t > 0.5f) { savedBlack = true; SavePng("A_black"); }
            });
            float t1 = Time.realtimeSinceStartup;
            ViewFade.FadeToColor(default, 0.25f);
            yield return Collect(0.75f);
            Log($"A curve (s:lum) {Curve(t0, -0.05f, 1.6f)}");
            if (baseA < MinBaseline) Inconclusive("A (fade alone)", $"baseline {baseA:0.000} below {MinBaseline} - look at something lit");
            else
            {
                FadeOut("A1 FadeToColor(black, 0.25): black 0.15-0.40 s after, through in-between frames", t0, baseA);
                var hold = Between(t0 + 0.40f, t1).ToList();
                float holdMax = hold.Count > 0 ? hold.Max(s => s.lum) : 1f;
                Check("A2 stays black until the fade back", hold.Count > 0 && holdMax < blackThreshold, $"{hold.Count} frames, max luminance {holdMax:0.000}");
                var back = Between(t1, t1 + 0.5f).Where(s => s.lum >= 0.8f * baseA).Select(s => s.t - t1).DefaultIfEmpty(-1f).First();
                float endLum = Between(t1 + 0.5f, t1 + 1f).Select(s => s.lum).DefaultIfEmpty(0f).Average();
                Check("A3 FadeToColor(clear, 0.25): back to >= 80 % of the baseline within 0.5 s", back >= 0f, $"after {back:0.000} s, luminance then {endLum:0.000} (baseline {baseA:0.000})");
            }
            yield return new WaitForSecondsRealtime(1f);

            // ---- B: a real scene transition
            SceneDef target = null;
            var targetRef = Arg("-porttest-fade-scene");
            if (!string.IsNullOrEmpty(targetRef)) { if (!ExternalReference<SceneDef>.Create(targetRef).TryGetAsset(out target)) target = null; }
            else target = Static(typeof(FLSceneManager), "_currentScene") as SceneDef;
            if (target == null) { Log("B: no scene to go to (" + (targetRef ?? "current scene") + ")"); Finish(); yield break; }

            samples.Clear();
            yield return Collect(0.3f);
            float baseB = samples.Count > 0 ? samples.Average(s => s.lum) : 0f;
            SavePng("B_baseline");
            activatedAt = -1f;
            t0 = Time.realtimeSinceStartup;
            Log($"B transition to {target.name} at t={t0:0.000}, baseline luminance {baseB:0.000}");
            _ = FLSceneManager.SceneTransitionAsync(target, keepPlayerState: false, keepPlayerHealth: false);
            bool savedB = false, savedLoad = false, savedBack = false;
            yield return Collect(120f, () => activatedAt >= 0f && Time.realtimeSinceStartup > activatedAt + 3f, s =>
            {
                float t = s.t - t0;
                if (!savedB && t > 0.1f && t < 0.2f) { savedB = true; SavePng("B_mid"); }
                if (!savedLoad && t > 0.5f && activatedAt < 0f) { savedLoad = true; SavePng("B_loading"); }
                if (!savedBack && activatedAt >= 0f && s.t > activatedAt + 2.5f) { savedBack = true; SavePng("B_back"); }
            });
            if (activatedAt < 0f) { Check("B scene activated", false, "no activeSceneChanged within 120 s"); Finish(); yield break; }
            Log($"B scene activated {activatedAt - t0:0.000} s after the start");
            Log($"B curve until 1 s (s:lum) {Curve(t0, -0.05f, 1f)}");
            Log($"B curve around activation (s after activation:lum) {Curve(activatedAt, -0.3f, 2.5f)}");
            if (baseB < MinBaseline) Inconclusive("B1 fade-out", $"baseline {baseB:0.000} below {MinBaseline}");
            else FadeOut("B1 transition: black 0.15-0.40 s after the start, through in-between frames", t0, baseB);
            float firstBlack = samples.Where(s => s.t >= t0 && s.lum < blackThreshold).Select(s => s.t).DefaultIfEmpty(-1f).First();
            if (firstBlack > 0f)
            {
                var held = Between(firstBlack, activatedAt + 0.5f).ToList();
                var bright = held.Where(s => s.lum >= blackThreshold).ToList();
                Check("B2 black from then until 0.5 s after the new scene is activated", bright.Count == 0,
                    $"{held.Count} frames over {activatedAt + 0.5f - firstBlack:0.00} s, max luminance {(held.Count > 0 ? held.Max(s => s.lum) : 0f):0.000}" +
                    (bright.Count > 0 ? $", first bright at {bright[0].t - activatedAt:0.000} s after activation" : ""));
            }
            else Check("B2 black during the load", false, "the picture never went black");
            float back2 = samples.Where(s => s.t > activatedAt + 0.05f && s.lum >= blackThreshold).Select(s => s.t - activatedAt).DefaultIfEmpty(-1f).First();
            float lastLum = samples.Skip(System.Math.Max(0, samples.Count - 10)).Select(s => s.lum).DefaultIfEmpty(0f).Average();
            Check("B3 picture comes back 0.5-1.5 s after activation and is visible at the end",
                back2 >= 0.5f && back2 <= 1.5f && lastLum >= MinBaseline,
                $"first non-black {back2:0.000} s after activation, last frames luminance {lastLum:0.000} (before the transition {baseB:0.000})");
            Finish();
        }

        void FadeOut(string what, float t0, float baseLum)
        {
            var after = samples.Where(s => s.t >= t0).ToList();
            int iBlack = after.FindIndex(s => s.lum < blackThreshold);
            float blackAfter = iBlack >= 0 ? after[iBlack].t - t0 : -1f;
            bool between = iBlack > 0 && after.Take(iBlack).Any(s => s.lum > 0.1f * baseLum && s.lum < 0.9f * baseLum);
            Check(what, blackAfter >= 0.15f && blackAfter <= 0.40f && between,
                iBlack < 0 ? $"never below {blackThreshold} (min {(after.Count > 0 ? after.Min(s => s.lum) : 0f):0.000}, baseline {baseLum:0.000})"
                           : $"black {blackAfter:0.000} s after, in-between frame before it {between}, baseline {baseLum:0.000}");
        }

        void ConfigChecks()
        {
            var vf = Singleton<ViewFade>.I;
            var h = HeadCamera(mirror);
            var hd = h != null ? h.GetComponent<UniversalAdditionalCameraData>() : null;
            if (vf == null) { Check("K1 a ViewFade exists", false); return; }
            var vol = typeof(ViewFade).GetField("effectVolume", Any)?.GetValue(vf) as UnityEngine.Rendering.Volume;
            Log($"ViewFade '{vf.name}' in scene '{vf.gameObject.scene.name}', volume {(vol != null ? vol.name : "null")}");
            if (vol == null) { Check("K1 ViewFade has its volume", false); return; }
            int layer = vol.gameObject.layer;
            int mask = hd != null ? hd.volumeLayerMask.value : 0;
            Check("K1 ViewFade volume visible to the headset camera", hd != null && (mask & (1 << layer)) != 0 && vol.isActiveAndEnabled,
                $"volume layer {layer} ({LayerMask.LayerToName(layer)}), camera '{(h != null ? h.name : "none")}' volume mask 0x{mask:X}, volume enabled {vol.isActiveAndEnabled}");

            var prof = vol.sharedProfile;
            var overridden = new List<string>();
            int components = prof != null ? prof.components.Count : 0;
            if (prof != null)
                foreach (var c in prof.components)
                    for (var t = c.GetType(); t != null && t != typeof(VolumeComponent); t = t.BaseType)
                        foreach (var f in t.GetFields(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.DeclaredOnly))
                            if (typeof(VolumeParameter).IsAssignableFrom(f.FieldType) && f.GetValue(c) is VolumeParameter p && p.overrideState)
                                overridden.Add(c.GetType().Name + "." + f.Name);
            bool shipped = layer == ShippedLayer && vol.isGlobal && Mathf.Approximately(vol.priority, ShippedPriority) && Mathf.Approximately(vol.weight, 1f)
                           && components == 1 && prof.components[0] is ColorAdjustments && overridden.Count == 1 && overridden[0] == "ColorAdjustments.colorFade";
            Check("K2 ViewFade volume as shipped (layer 30, global, priority 100, weight 1, only ColorAdjustments.colorFade overridden)", shipped,
                $"layer {layer}, global {vol.isGlobal}, priority {vol.priority}, weight {vol.weight}, components {components}, overridden [{string.Join(", ", overridden)}]");
            Check("K3 headset camera post-processing on", hd != null && hd.renderPostProcessing,
                hd == null ? "no URP camera data" : $"camera '{h.name}' renderPostProcessing {hd.renderPostProcessing}");
        }

        void Finish()
        {
            running = false;
            try { Pause.BlockPauseUnpause = pauseBefore; } catch (Exception) { }
            if (mirror != null) { mirror.targetTexture = null; Destroy(mirror.gameObject); }
            if (rt != null) { rt.Release(); Destroy(rt); }
            if (readback != null) Destroy(readback);
            Log($"{passed} passed, {failed} failed");
        }
    }
}
