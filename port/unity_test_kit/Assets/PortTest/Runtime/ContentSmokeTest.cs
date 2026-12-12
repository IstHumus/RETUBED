using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // Tier-1 smoke test (no recovered game code needed): load PC-patched Quest bundles straight out of the test
    // container, exactly like Footlong.Content.ContentLoadManager does (AssetBundle.LoadFromFile(path, 0, offset)),
    // open one scene and report what works. See port/unity_test_kit/README.md.
    //
    // Command line (all optional):
    //   -porttest-content <dir>     folder with footlong.base.hdog + porttest_index.json (default: <exe dir>/PortTestContent,
    //                               env PORTTEST_CONTENT)
    //   -porttest-scene <bundle>    scene bundle to open (default: first in the index)
    //   -porttest-auto <seconds>    wait, write report + screenshots, quit (default: interactive, F12 = report)
    public class ContentSmokeTest : MonoBehaviour
    {
        class Report
        {
            public StringBuilder sb = new StringBuilder();
            public void Line(string s) { sb.AppendLine(s); Debug.Log("[PortTest] " + s); }
        }

        readonly List<string> errors = new List<string>();
        readonly List<string> warnings = new List<string>();
        int errorCount, warningCount, exceptionCount;
        string contentDir, sceneBundle, reportDir;
        float autoSeconds = -1f;
        PortTestIndex index;
        readonly Report report = new Report();

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        void Awake()
        {
            DontDestroyOnLoad(gameObject);
            Application.logMessageReceived += OnLog;
            contentDir = Arg("-porttest-content") ?? Environment.GetEnvironmentVariable("PORTTEST_CONTENT")
                         ?? Path.Combine(Path.GetDirectoryName(Application.dataPath), "PortTestContent");
            sceneBundle = Arg("-porttest-scene");
            var auto = Arg("-porttest-auto");
            if (auto != null) float.TryParse(auto, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out autoSeconds);
        }

        static float EyeHeight()
        {
            var h = Arg("-porttest-eye");
            return h != null && float.TryParse(h, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : 1.6f;
        }

        static string PathOf(Transform t)
        {
            var p = t.name;
            for (var x = t.parent; x != null; x = x.parent) p = x.name + "/" + p;
            return p;
        }

        void OnDestroy() { Application.logMessageReceived -= OnLog; }

        void OnLog(string msg, string stack, LogType type)
        {
            if (msg.StartsWith("[PortTest]")) return;
            if (type == LogType.Exception) { exceptionCount++; if (errors.Count < 200) errors.Add("EXC " + msg); }
            else if (type == LogType.Error || type == LogType.Assert) { errorCount++; if (errors.Count < 200) errors.Add("ERR " + msg); }
            else if (type == LogType.Warning) { warningCount++; if (warnings.Count < 100) warnings.Add(msg); }
        }

        IEnumerator Start()
        {
            var r = report;
            r.Line($"Unity {Application.unityVersion}, platform {Application.platform}, graphics {SystemInfo.graphicsDeviceType} " +
                   $"({SystemInfo.graphicsDeviceName}, {SystemInfo.graphicsDeviceVersion}), pipeline {(GraphicsSettings.currentRenderPipeline != null ? GraphicsSettings.currentRenderPipeline.name : "built-in")}");
            r.Line($"content dir: {contentDir}");
            reportDir = Directory.Exists(contentDir) ? contentDir : Application.persistentDataPath;
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-boot") >= 0) { yield return BootMode(); yield break; }
            var indexPath = Path.Combine(contentDir, "porttest_index.json");
            if (!File.Exists(indexPath)) { r.Line("FATAL: no porttest_index.json - run tools/build_test_content.py --out <dir>"); yield break; }
            index = JsonUtility.FromJson<PortTestIndex>(File.ReadAllText(indexPath, Encoding.UTF8));
            var container = Path.Combine(contentDir, index.container);
            var scene = sceneBundle != null ? index.scenes.FirstOrDefault(s => s.bundle == sceneBundle) : index.scenes[0];
            if (scene == null) { r.Line("FATAL: scene bundle not in index: " + sceneBundle); yield break; }
            reportDir = Directory.Exists(contentDir) ? contentDir : Application.persistentDataPath;

            // 1) bundles: primary first, then dependencies, then the scene bundle
            var order = new List<string> { index.primary };
            order.AddRange(scene.dependencies.Where(d => d != index.primary));
            order.Add(scene.bundle);
            int ok = 0, failed = 0;
            AssetBundle sceneAb = null;
            float t0 = Time.realtimeSinceStartup;
            foreach (var name in order)
            {
                var e = index.Find(name);
                if (e == null) { r.Line("missing from container: " + name); failed++; continue; }
                var req = AssetBundle.LoadFromFileAsync(container, 0u, (ulong)e.offset);
                yield return req;
                if (req.assetBundle == null) { failed++; r.Line("LOAD FAILED: " + name); }
                else { ok++; if (name == scene.bundle) sceneAb = req.assetBundle; }
            }
            r.Line($"bundles loaded {ok}/{order.Count} ({failed} failed) in {Time.realtimeSinceStartup - t0:F1}s");
            if (sceneAb == null) { r.Line("FATAL: scene bundle did not load"); yield return Finish(); yield break; }

            // 2) scene
            var paths = sceneAb.GetAllScenePaths();
            r.Line($"scene bundle {scene.bundle}: {paths.Length} scene(s): {string.Join(", ", paths)}");
            t0 = Time.realtimeSinceStartup;
            var op = SceneManager.LoadSceneAsync(paths[0], new LoadSceneParameters(LoadSceneMode.Single));
            if (op == null) { r.Line("FATAL: LoadSceneAsync returned null"); yield return Finish(); yield break; }
            yield return op;
            r.Line($"scene loaded in {Time.realtimeSinceStartup - t0:F1}s");
            for (int i = 0; i < 30; i++) yield return null;   // let Awake/Start/first frames run

            // 3) free camera (the VR rig's scripts are not part of this test)
            var camGo = new GameObject("PortTest FlyCamera");
            DontDestroyOnLoad(camGo);
            var cam = camGo.AddComponent<Camera>();
            cam.depth = 100; cam.nearClipPlane = 0.02f; cam.farClipPlane = 2000f;
            var start = Camera.allCameras.FirstOrDefault(c => c != cam);
            if (start != null)
            {
                // an untracked XR head sits at the rig origin = floor height; lift it to standing eye height
                var lift = start.transform.localPosition.y < 0.1f ? EyeHeight() : 0f;
                camGo.transform.SetPositionAndRotation(start.transform.position + Vector3.up * lift, start.transform.rotation);
                r.Line($"camera start: {start.name} (+{lift:F2} m)");
            }
            else camGo.transform.position = new Vector3(0, 1.7f, 0);
            camGo.AddComponent<FlyCamera>();

            Diagnose();
            if (autoSeconds >= 0)
            {
                yield return new WaitForSecondsRealtime(autoSeconds);
                // a failure in the screenshot/report step must never leave an unattended player running
                StartCoroutine(QuitAfter(120f));
                yield return Screenshots(cam);
                yield return Finish();
                // other tests in the same player (FMOD) finish their own report first
                while (Busy > 0) yield return null;
                Application.Quit();
            }
        }

        /// <summary>Other auto tests running in this player (e.g. the FMOD bank test) count themselves in here; the
        /// auto mode quits only when it is back to 0 (the 120 s watchdog still applies).</summary>
        public static int Busy;

        IEnumerator QuitAfter(float seconds)
        {
            yield return new WaitForSecondsRealtime(seconds);
            Debug.LogError("[PortTest] watchdog: quitting");
            Application.Quit(3);
        }

        void Update()
        {
            if (Input.GetKeyDown(KeyCode.F12)) StartCoroutine(ReportNow());
        }

        IEnumerator ReportNow()
        {
            Diagnose();
            var cam = GameObject.Find("PortTest FlyCamera")?.GetComponent<Camera>();
            if (cam != null) yield return Screenshots(cam);
            yield return Finish();
        }

        void Diagnose()
        {
            var r = report;
            // shaders actually used by renderers in the scene
            var shaders = new Dictionary<string, (bool supported, int renderers, int passes)>();
            int renderers = 0, noMaterial = 0;
            var badDetail = new List<string>();
            foreach (var rend in FindObjectsByType<Renderer>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                renderers++;
                foreach (var m in rend.sharedMaterials)
                {
                    if (m == null || m.shader == null)
                    {
                        noMaterial++;
                        if (badDetail.Count < 40) badDetail.Add($"null material on {rend.GetType().Name} {PathOf(rend.transform)}");
                        continue;
                    }
                    if ((!m.shader.isSupported || m.shader.name == "Hidden/InternalErrorShader") && badDetail.Count < 40)
                        badDetail.Add($"{m.shader.name}: material '{m.name}' on {rend.GetType().Name} {PathOf(rend.transform)}");
                    var s = m.shader; var key = s.name;
                    shaders.TryGetValue(key, out var v);
                    shaders[key] = (s.isSupported && key != "Hidden/InternalErrorShader", v.renderers + 1, s.passCount);
                }
            }
            r.Line($"renderers {renderers}, null materials/shaders {noMaterial}, distinct shaders {shaders.Count}, " +
                   $"UNSUPPORTED {shaders.Count(x => !x.Value.supported)}");
            foreach (var kv in shaders.OrderBy(k => k.Value.supported).ThenByDescending(k => k.Value.renderers))
                r.Line($"  shader {(kv.Value.supported ? "ok " : "BAD")} {kv.Key}  (renderers {kv.Value.renderers}, passes {kv.Value.passes})");

            foreach (var d in badDetail) r.Line("    " + d);

            // scripts: bound components by assembly, and missing-script slots
            int missing = 0; var byAsm = new Dictionary<string, int>(); var missingOn = new List<string>();
            foreach (var t in FindObjectsByType<Transform>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                foreach (var c in t.GetComponents<Component>())
                {
                    if (c == null) { missing++; if (missingOn.Count < 20) missingOn.Add(t.name); continue; }
                    if (c is MonoBehaviour)
                    {
                        var asm = c.GetType().Assembly.GetName().Name;
                        byAsm.TryGetValue(asm, out var n); byAsm[asm] = n + 1;
                    }
                }
            }
            r.Line($"MonoBehaviours bound: {byAsm.Values.Sum()}, missing-script slots: {missing}" +
                   (missingOn.Count > 0 ? " (e.g. on " + string.Join(", ", missingOn.Distinct().Take(10)) + ")" : ""));
            foreach (var kv in byAsm.OrderByDescending(k => k.Value)) r.Line($"  bound {kv.Value,6}  {kv.Key}");
            r.Line($"lightmaps {LightmapSettings.lightmaps.Length}, skybox {(RenderSettings.skybox != null ? RenderSettings.skybox.shader.name : "none")}");
            r.Line($"log so far: errors {errorCount}, exceptions {exceptionCount}, warnings {warningCount}");
        }

        IEnumerator Screenshots(Camera cam)
        {
            var dir = Path.Combine(reportDir, "porttest_shots");
            Directory.CreateDirectory(dir);
            var basePos = cam.transform.position; var baseRot = cam.transform.rotation;
            var rt = new RenderTexture(1920, 1080, 24, RenderTextureFormat.ARGB32);
            var tex = new Texture2D(1920, 1080, TextureFormat.RGB24, false);
            for (int i = 0; i < 4; i++)
            {
                cam.transform.rotation = baseRot * Quaternion.Euler(0, 90 * i, 0);
                yield return new WaitForEndOfFrame();
                var prev = cam.targetTexture; cam.targetTexture = rt; cam.Render(); cam.targetTexture = prev;
                var prevActive = RenderTexture.active; RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, 1920, 1080), 0, 0); tex.Apply();
                RenderTexture.active = prevActive;
                var file = Path.Combine(dir, $"{SafeName()}_{SystemInfo.graphicsDeviceType}_{DateTime.Now:HHmmss}_{i}.png");
                try { File.WriteAllBytes(file, tex.EncodeToPNG()); }
                catch (IOException e) { report.Line($"screenshot {i} not written ({e.Message})"); }
                // error-shader magenta (255,0,255); isSupported alone misses shaders that have no program for this API
                var px = tex.GetPixels32(); int magenta = 0, clear = 0; var cc = (Color32)cam.backgroundColor;
                foreach (var c in px)
                {
                    if (c.r > 240 && c.g < 16 && c.b > 240) magenta++;
                    else if (Mathf.Abs(c.r - cc.r) < 3 && Mathf.Abs(c.g - cc.g) < 3 && Mathf.Abs(c.b - cc.b) < 3) clear++;
                }
                report.Line($"screenshot {file}  magenta {100f * magenta / px.Length:F1}%  clear-color {100f * clear / px.Length:F1}%");
            }
            cam.transform.SetPositionAndRotation(basePos, baseRot);
            // Not destroyed in the frame it was rendered into: on Vulkan with split graphics jobs the render thread still
            // holds versioned references to the texture, and freeing it at once corrupted the native heap 1-2 frames
            // later (crash in GfxVersionManager::GarbageCollect, 3 of 4 IndoorRange runs; RESULTS.md "T3 run 2").
            for (int f = 0; f < 5; f++) yield return null;
            rt.Release(); Destroy(rt); Destroy(tex);
        }

        // -porttest-boot: the game boots itself (PortTest.Game GameBoot); this only watches, reports and screenshots
        IEnumerator BootMode()
        {
            var r = report;
            var bootScene = SceneManager.GetActiveScene().name;
            r.Line("boot mode: waiting for the game to load its first scene (from " + bootScene + ")");
            float t0 = Time.realtimeSinceStartup, limit = 180f;
            while (SceneManager.GetActiveScene().name == bootScene && Time.realtimeSinceStartup - t0 < limit) yield return null;
            var active = SceneManager.GetActiveScene();
            if (active.name == bootScene) r.Line($"boot: NO scene loaded within {limit:F0} s");
            else r.Line($"boot: scene '{active.name}' active after {Time.realtimeSinceStartup - t0:F1} s");
            sceneBundle = "boot_" + active.name;
            for (int i = 0; i < 60; i++) yield return null;
            var cam = Camera.main != null ? Camera.main : Camera.allCameras.FirstOrDefault();
            r.Line("camera: " + (cam != null ? PathOf(cam.transform) + " at " + cam.transform.position : "none"));
            Diagnose();
            if (autoSeconds < 0) yield break;
            yield return new WaitForSecondsRealtime(autoSeconds);
            StartCoroutine(QuitAfter(120f));
            cam = Camera.main != null ? Camera.main : Camera.allCameras.FirstOrDefault();
            if (cam != null)
            {
                r.Line("camera at screenshot: " + PathOf(cam.transform) + " at " + cam.transform.position);
                yield return Screenshots(cam);
            }
            yield return Finish();
            while (Busy > 0) yield return null;
            Application.Quit();
        }

        string SafeName() => (sceneBundle ?? index?.scenes[0].bundle ?? "scene").Replace('/', '_');

        IEnumerator Finish()
        {
            var r = report;
            r.Line($"FINAL log counts: errors {errorCount}, exceptions {exceptionCount}, warnings {warningCount}");
            foreach (var g in errors.GroupBy(e => e.Split('\n')[0]).Take(60)) r.sb.AppendLine($"  {g.Count(),3}x {g.Key}");
            foreach (var g in warnings.GroupBy(w => w.Split('\n')[0]).Take(30)) r.sb.AppendLine($"  {g.Count(),3}x WRN {g.Key}");
            var path = Path.Combine(reportDir ?? Application.persistentDataPath,
                                    $"porttest_report_{SafeName()}_{SystemInfo.graphicsDeviceType}_{DateTime.Now:yyyyMMdd_HHmmss}.txt");
            File.WriteAllText(path, r.sb.ToString());
            Debug.Log("[PortTest] report written: " + path);
            yield break;
        }
    }
}
