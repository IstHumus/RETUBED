using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Footlong;
using Footlong.Content;
using Footlong.PCG;
using Footlong.VendOS.UI;
using UnityEngine;
using UnityEngine.Profiling;
using UnityEngine.UI;
using ConfiguRApp = Footlong.VendOS.ConfiguR.ConfiguR;
using VendOSApp = Footlong.VendOS.VendOS;

namespace PortTest
{
    // Texture Quality (RecompGraphics, the "Recomp Graphics" row): two probes.
    //
    // -porttest-texquality (selftest "texquality", in the default set): started with -porttest-keep-recomp and a
    //   recomp_settings.json in its save folder that says Half Res (selftest writes it), in the Hub. Either way:
    //   T1  built: the saved Half Res applies at start (the group's offset +1, the global limit untouched); not built:
    //       nothing is applied and the switch reads as none
    //   T2  the row after Anisotropic Filtering: Eighth Res, Quarter Res, Half Res, Full Res left to right, at Half Res
    //       and live when built, at Full Res and greyed out when not; the settings' default is Full Res
    //   T8  the switch: -pcvr-texture-quality full / half / quarter / eighth / 0..3, anything else ignored
    //   Not built: T3 moving the bar changes nothing. Built:
    //   T3  each bar position sets the group's offset and the setting, never the global limit
    //   T4  a world texture in the group (as loaded): a 128 x 128 texel crop at full size, point-sampled through a blit,
    //       differs between Half Res and Full Res both ways (live), is the same at the start and back at Half Res; its
    //       active limit 1 / 0 / 1
    //   T5  an item icon (ItemDef.Icon), a scope reticle (an ACOG spawned below the floor), the UI atlas most sprites
    //       share, and a sprite on a Vendo's or the WienRpedia's world-space screen: the same crops identical at Half Res
    //       and Full Res, not in the group, active limit 0
    //   T7  the choice is saved (the probe's own settings file) and reads back
    //   Logs "[PortTest] texquality: PASS|FAIL ..." and "[PortTest] texquality: N passed, M failed".
    //
    // -porttest-texmem (selftest "texmem", on request; with -pcvr-texture-quality X, one start per
    //   value): the process's dedicated graphics memory (DXGI, RecompGpuMemory) in the Hub 15 s after it is up, then in
    //   the first Facility level 20 s after it is generated. Logs
    //   "[PortTest] texmem: RESULT <level> hub <MB> facility <MB> textures <MB>" and "[PortTest] texmem: 1 passed, 0 failed".
    public sealed class RecompTextureProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            bool quality = Array.IndexOf(args, "-porttest-texquality") >= 0, mem = Array.IndexOf(args, "-porttest-texmem") >= 0;
            if (!quality && !mem) return;
            var go = new GameObject("PortTest.RecompTextureProbe");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<RecompTextureProbe>();
            p.memory = mem && !quality;
            int i = Array.IndexOf(args, "-porttest-content");
            p.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
        }

        bool memory;
        string outDir;
        int passed, failed;
        string Tag => memory ? "texmem" : "texquality";

        void Log(string s) => Debug.Log($"[PortTest] {Tag}: {s}");

        void Check(string what, bool ok, object detail = null)
        {
            if (ok) passed++; else failed++;
            Log($"{(ok ? "PASS" : "FAIL")} {what}" + (detail != null ? " | " + detail : ""));
        }

        static IEnumerator Frames(int n)
        {
            for (int i = 0; i < n; i++) yield return null;
        }

        static long DedicatedMB()
        {
            try
            {
                var s = RecompGpuMemory.Read();
                return s.Valid ? (long)(s.Used >> 20) : -1;
            }
            catch (Exception) { return -1; }
        }

        static bool InHub(out string sceneName)
        {
            sceneName = null;
            try
            {
                bool settled = Singleton<Player>.I != null && !FLSceneManager.IsLoadingNewScene && FLSceneManager._loadingScreen == null && SceneSettings.Current != null;
                sceneName = settled && SceneSettings.Current.SceneDef != null ? SceneSettings.Current.SceneDef.name : null;
                return sceneName != null && sceneName.IndexOf("Hub", StringComparison.OrdinalIgnoreCase) >= 0;
            }
            catch (Exception) { return false; }
        }

        IEnumerator Start()
        {
            float w0 = Time.realtimeSinceStartup;
            string sceneName;
            while (!InHub(out sceneName))
            {
                if (Time.realtimeSinceStartup - w0 > 300f) { Log("no Hub after 300 s"); Log($"{passed} passed, {failed + 1} failed"); yield break; }
                yield return null;
            }
            Log($"in scene {sceneName} after {Time.realtimeSinceStartup - w0:0.0} s");
            IEnumerator body = memory ? Memory() : Quality();
            while (true)
            {
                object cur;
                try
                {
                    if (!body.MoveNext()) break;
                    cur = body.Current;
                }
                catch (Exception ex)
                {
                    Check("probe ran without an exception", false, ex.ToString());
                    break;
                }
                yield return cur;
            }
            if (!memory) Cleanup();
            Log($"{passed} passed, {failed} failed");
        }

        // ================================================================== texmem

        IEnumerator Memory()
        {
            int level = RecompGraphics.TextureQualityLevel(RecompSettings.Current);
            string name = RecompGraphics.TextureQualityName(level);
            yield return new WaitForSecondsRealtime(15f);
            long hub = DedicatedMB();
            long hubTex = (long)(Texture.currentTextureMemory >> 20);
            Log($"{name}: Hub dedicated {hub} MB, textures {hubTex} MB, group offset {RecompGraphics.GroupBias()}, built {RecompGraphics.TexturesBuilt}");
            // then a campaign run, started as FacilityAutopilot (-porttest-facility) does, but only now: it leaves the Hub
            // within seconds of starting
            if (FindFirstObjectByType<FacilityAutopilot>() == null)
            {
                var go = new GameObject("PortTest.FacilityAutopilot");
                DontDestroyOnLoad(go);
                go.AddComponent<FacilityAutopilot>();
            }
            float t0 = Time.realtimeSinceStartup, ready = -1f;
            while (Time.realtimeSinceStartup - t0 < 300f)
            {
                GridLevelGenerator gen = null;
                try { gen = FindFirstObjectByType<GridLevelGenerator>(); } catch (Exception) { }
                bool playing = false;
                if (gen != null) try { playing = gen.DoneGenerating && Singleton<Player>.I != null; } catch (Exception) { }
                if (!playing) ready = -1f;
                else
                {
                    if (ready < 0) ready = Time.realtimeSinceStartup;
                    if (Time.realtimeSinceStartup - ready >= 20f) break;
                }
                yield return new WaitForSecondsRealtime(0.5f);
            }
            long fac = ready >= 0 ? DedicatedMB() : -1;
            long facTex = (long)(Texture.currentTextureMemory >> 20);
            string levelName = "";
            try { levelName = SceneSettings.Current != null && SceneSettings.Current.SceneDef != null ? SceneSettings.Current.SceneDef.name : ""; } catch (Exception) { }
            Log($"{name}: Facility ({levelName}) dedicated {fac} MB, textures {facTex} MB, group offset {RecompGraphics.GroupBias()}");
            Log($"RESULT {level} {name.Replace(' ', '_')} hub {hub} facility {fac} textures {facTex}");
            Check("both readings taken (Hub and a generated Facility level)", hub > 0 && fac > 0, $"hub {hub} MB, facility {fac} MB");
        }

        // ================================================================== texquality

        string probeFile;
        readonly List<UnityEngine.Object> cleanup = new List<UnityEngine.Object>();
        readonly List<IDisposable> handles = new List<IDisposable>();

        void Cleanup()
        {
            try
            {
                foreach (var o in cleanup) if (o != null) Destroy(o);
                foreach (var h in handles) try { h.Dispose(); } catch (Exception) { }
                RecompRuntime.CancelPendingSave();
                RecompSettings.FilePathOverride = null;
                RecompSettings.ReplaceCurrent(RecompSettings.Load(RecompSettings.FilePath, out _));
                Log("the save folder's settings are current again: " + RecompSettings.Current);
            }
            catch (Exception ex) { Log("cleanup failed: " + ex.Message); }
        }

        // ---- the textures compared: one world texture in the group, and the protected kinds

        sealed class Sample
        {
            public string role;
            public Texture2D tex;
            public int x = -1, y = -1;               // the crop's corner in texels at full size, chosen once
            public readonly Dictionary<string, Color32[]> crops = new Dictionary<string, Color32[]>();
            public readonly Dictionary<string, int> active = new Dictionary<string, int>();
            public string Describe() => tex == null ? $"{role}: none found" :
                $"{role} '{tex.name}' {tex.width}x{tex.height} {tex.format} {tex.mipmapCount} mips, group '{tex.mipmapLimitGroup}'";
        }

        const int Crop = 128;

        // the texture's texels [x, x + Crop) x [y, y + Crop) at full size, one RT pixel per texel, point-sampled: at a reduced
        // level the GPU has fewer texels there and the crop shows 2x2 (4x4, ...) blocks
        static Color32[] Blit(Texture2D t, int x, int y)
        {
            var rt = RenderTexture.GetTemporary(Crop, Crop, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
            var fm = t.filterMode;
            var prev = RenderTexture.active;
            Texture2D read = null;
            try
            {
                t.filterMode = FilterMode.Point;
                var scale = new Vector2((float)Crop / t.width, (float)Crop / t.height);
                var offset = new Vector2((float)x / t.width, (float)y / t.height);
                Graphics.Blit(t, rt, scale, offset);
                RenderTexture.active = rt;
                read = new Texture2D(Crop, Crop, TextureFormat.RGBA32, false, true);
                read.ReadPixels(new Rect(0, 0, Crop, Crop), 0, 0, false);
                read.Apply(false);
                return read.GetPixels32();
            }
            finally
            {
                t.filterMode = fm;
                RenderTexture.active = prev;
                RenderTexture.ReleaseTemporary(rt);
                if (read != null) Destroy(read);
            }
        }

        static int Detail(Color32[] px)
        {
            int n = 0;
            for (int i = 0; i < px.Length; i++)
                if ((i % Crop) + 1 < Crop && !Same(px[i], px[i + 1])) n++;
            return n;
        }

        static bool Same(Color32 a, Color32 b) => a.r == b.r && a.g == b.g && a.b == b.b && a.a == b.a;

        static int Differ(Color32[] a, Color32[] b)
        {
            if (a == null || b == null || a.Length != b.Length) return -1;
            int n = 0;
            for (int i = 0; i < a.Length; i++) if (!Same(a[i], b[i])) n++;
            return n;
        }

        // the crop with the most detail of five places (center and the quarter points), read at the probe's start
        static void ChooseCrop(Sample s)
        {
            int w = s.tex.width, h = s.tex.height, best = -1;
            if (w < Crop || h < Crop) { s.x = 0; s.y = 0; return; }
            foreach (var f in new[] { new Vector2(0.5f, 0.5f), new Vector2(0.25f, 0.25f), new Vector2(0.75f, 0.25f), new Vector2(0.25f, 0.75f), new Vector2(0.75f, 0.75f) })
            {
                int x = Mathf.Clamp(Mathf.RoundToInt(f.x * w) - Crop / 2, 0, w - Crop) & ~7, y = Mathf.Clamp(Mathf.RoundToInt(f.y * h) - Crop / 2, 0, h - Crop) & ~7;
                int d = Detail(Blit(s.tex, x, y));
                if (d > best) { best = d; s.x = x; s.y = y; }
            }
        }

        void Read(List<Sample> samples, string state)
        {
            foreach (var s in samples)
            {
                if (s.tex == null) continue;
                if (s.x < 0) ChooseCrop(s);
                s.crops[state] = Blit(s.tex, s.x, s.y);
                s.active[state] = s.tex.activeMipmapLimit;
            }
        }

        static Texture2D WorldTexture()
        {
            Texture2D best = null;
            var ids = new List<int>();
            foreach (var r in FindObjectsByType<MeshRenderer>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
            {
                if (r == null || !r.enabled) continue;
                foreach (var m in r.sharedMaterials)
                {
                    if (m == null) continue;
                    ids.Clear();
                    m.GetTexturePropertyNameIDs(ids);
                    foreach (int id in ids)
                    {
                        var t = m.GetTexture(id) as Texture2D;
                        if (t == null || t.mipmapCount <= 4 || t.mipmapLimitGroup != RecompGraphics.GroupName) continue;
                        if (best == null || t.width * t.height > best.width * best.height) best = t;
                    }
                }
            }
            return best;
        }

        static string PathOf(Transform t)
        {
            var parts = new List<string>();
            for (; t != null; t = t.parent) parts.Add(t.name);
            parts.Reverse();
            return string.Join("/", parts);
        }

        // UI atlas: the texture most sprites share (with mips first); in-world screen: a sprite texture on a world-space
        // canvas of a Vendo or the WienRpedia, another texture than the atlas
        static void UiTextures(out Texture2D atlas, out Texture2D screen, out string screenWhere)
        {
            var count = new Dictionary<Texture2D, int>();
            foreach (var sp in Resources.FindObjectsOfTypeAll<Sprite>())
            {
                var t = sp != null ? sp.texture : null;
                if (t == null) continue;
                count.TryGetValue(t, out int n);
                count[t] = n + 1;
            }
            atlas = null;
            int bestN = 0;
            foreach (var kv in count)
            {
                bool better = atlas == null || (kv.Key.mipmapCount > 1 && atlas.mipmapCount <= 1) ||
                              ((kv.Key.mipmapCount > 1) == (atlas.mipmapCount > 1) && kv.Value > bestN);
                if (better) { atlas = kv.Key; bestN = kv.Value; }
            }
            screen = null; screenWhere = null;
            Texture2D any = null; string anyWhere = null;
            foreach (var im in FindObjectsByType<Image>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                var t = im != null && im.sprite != null ? im.sprite.texture : null;
                if (t == null || t == atlas) continue;
                var c = im.canvas;
                if (c == null || c.renderMode != RenderMode.WorldSpace) continue;
                string path = PathOf(im.transform);
                bool kiosk = path.IndexOf("WienR", StringComparison.OrdinalIgnoreCase) >= 0 || path.IndexOf("Vendo", StringComparison.OrdinalIgnoreCase) >= 0;
                if (kiosk && (screen == null || (t.mipmapCount > 1 && screen.mipmapCount <= 1))) { screen = t; screenWhere = path; }
                if (any == null || (t.mipmapCount > 1 && any.mipmapCount <= 1)) { any = t; anyWhere = path; }
            }
            if (screen == null) { screen = any; screenWhere = anyWhere; }
        }

        // an item icon (ItemDef.Icon is a Texture2D, loaded through the content system), a bayonet's or the first that loads
        Texture2D ItemIcon(List<ItemDef> defs)
        {
            foreach (var pass in new[] { "Bayonet", "" })
                foreach (var d in defs)
                {
                    if (d == null || (pass.Length > 0 && d.name.IndexOf(pass, StringComparison.OrdinalIgnoreCase) < 0)) continue;
                    try
                    {
                        var h = d.Icon != null ? d.Icon.GetHandle() : null;
                        if (h == null) continue;
                        handles.Add(h);
                        if (h.Object != null) return h.Object;
                    }
                    catch (Exception) { }
                }
            return null;
        }

        // a scope reticle: an ACOG spawned below the floor, the texture of its materials whose name says reticle
        Texture2D Reticle(List<ItemDef> defs)
        {
            foreach (var d in defs)
            {
                if (d == null || d.name.IndexOf("ACOG", StringComparison.OrdinalIgnoreCase) < 0) continue;
                GameObject go = null;
                try { go = Items.SpawnItem(d, new Vector3(0f, -500f, 0f), Quaternion.identity); }
                catch (Exception ex) { Log($"{d.name}: spawn failed: {ex.Message}"); continue; }
                if (go == null) continue;
                cleanup.Add(go);
                foreach (var rb in go.GetComponentsInChildren<Rigidbody>(true)) { rb.isKinematic = true; rb.useGravity = false; }
                var ids = new List<int>();
                foreach (var r in go.GetComponentsInChildren<Renderer>(true))
                    foreach (var m in r.sharedMaterials)
                    {
                        if (m == null) continue;
                        ids.Clear();
                        m.GetTexturePropertyNameIDs(ids);
                        foreach (int id in ids)
                            if (m.GetTexture(id) is Texture2D t && t.name.IndexOf("reticle", StringComparison.OrdinalIgnoreCase) >= 0) return t;
                    }
            }
            foreach (var t in Resources.FindObjectsOfTypeAll<Texture2D>())
                if (t != null && t.name.IndexOf("reticle", StringComparison.OrdinalIgnoreCase) >= 0) return t;
            return null;
        }

        static FixedVendOSSlider Row(RecompPage.Page g) => g != null ? g.TextureQuality : null;

        IEnumerator Quality()
        {
            var s = RecompSettings.Current;
            bool built = RecompGraphics.TexturesBuilt;
            int baseBias = RecompGraphics.GroupBaseBias, globalBase = RecompGraphics.Base.mipmapLimit;
            Log($"content built for Texture Quality: {built} ({RecompGraphics.BuiltReason}); group offset now {RecompGraphics.GroupBias()}, " +
                $"global limit {QualitySettings.globalTextureMipmapLimit}");

            // ---- T1 at start: the saved Half Res applies only when built; the global limit is never touched
            if (built)
                Check("T1 built: the saved Half Res applies at start (group offset +1, global limit untouched)",
                    RecompSettings.LoadedFromFile && s.textureQuality == 1 && RecompGraphics.GroupBias() == baseBias + 1 && QualitySettings.globalTextureMipmapLimit == globalBase,
                    $"from file {RecompSettings.LoadedFromFile}, textureQuality {s.textureQuality}, group offset {RecompGraphics.GroupBias()} (build's {baseBias}), global {QualitySettings.globalTextureMipmapLimit}");
            else
                Check("T1 not built: nothing is applied (group offset and global limit as built), the switch reads as none",
                    RecompGraphics.GroupBias() == baseBias && QualitySettings.globalTextureMipmapLimit == globalBase && RecompGraphics.TextureSwitchLevel < 0
                    && RecompGraphics.TextureQualityLevel(s) == 0,
                    $"saved textureQuality {s.textureQuality}, group offset {RecompGraphics.GroupBias()}, global {QualitySettings.globalTextureMipmapLimit}");

            // ---- open Configure (the main Vendo's VendOS, brought up the game's way)
            VendOSApp vendOS = null;
            float t0 = Time.realtimeSinceStartup;
            while (vendOS == null && Time.realtimeSinceStartup - t0 < 30f)
            {
                foreach (var v in FindObjectsByType<VendOSApp>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                {
                    if (v == null || !v.gameObject.scene.IsValid()) continue;
                    if (vendOS == null || RecompProbe.Better(v, vendOS)) vendOS = v;
                }
                if (vendOS == null) yield return null;
            }
            if (vendOS == null) { Check("T2 Configure found", false, "no VendOS in 30 s | " + RecompProbe.Diagnose()); yield break; }
            if (!vendOS.gameObject.activeInHierarchy)
            {
                for (var t = vendOS.transform; t != null; t = t.parent)
                    if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
                yield return Frames(3);
            }
            if (!vendOS.enabled) { vendOS.enabled = true; yield return Frames(3); }
            t0 = Time.realtimeSinceStartup;
            while ((vendOS.AllApps.Count == 0 || vendOS.CurrentApp == null) && Time.realtimeSinceStartup - t0 < 10f) yield return null;
            ConfiguRApp conf = null;
            foreach (var a in vendOS.AllApps) if (a is ConfiguRApp c) conf = c;
            if (conf == null) { Check("T2 Configure found", false, RecompProbe.Diagnose()); yield break; }
            vendOS.NavigateAppState(conf, null);
            t0 = Time.realtimeSinceStartup;
            while (!conf.PortInitialized && Time.realtimeSinceStartup - t0 < 30f) yield return null;
            yield return Frames(2);
            var g = RecompPage.GraphicsFor(conf);
            var row = Row(g);

            // ---- T2 the row: after Anisotropic Filtering, Eighth Res (left) to Full Res (right), greyed out unless built
            var labels = new List<string>();
            if (row != null) foreach (var rt in RecompProbe.OptionLabels(row)) labels.Add(RecompProbe.TextOf(rt));
            int at = g != null ? g.Rows.FindIndex(kv => kv.Key == RecompPage.RowTextureQuality) : -1;
            int aniso = g != null ? g.Rows.FindIndex(kv => kv.Key == RecompPage.RowAnisotropic) : -1;
            var slider = row != null ? row.GetComponentInChildren<Slider>(true) : null;
            int wantPos = built ? RecompGraphics.TextureSliderIndex(1) : RecompGraphics.TextureSliderIndex(0);
            bool enabled = RecompPage.RowEnabled(row);
            Check($"T2 the Texture Quality row: after Anisotropic Filtering, Eighth Res to Full Res left to right, at {(built ? "Half Res" : "Full Res")}, " +
                  $"{(built ? "live" : "greyed out")}; Full Res by default",
                row != null && at == aniso + 1 && string.Join("/", labels) == "Eighth Res/Quarter Res/Half Res/Full Res"
                && slider != null && Mathf.RoundToInt(slider.value) == wantPos && enabled == built && new RecompSettings().textureQuality == 0
                && RecompGraphics.TextureSliderIndex(0) == 3,
                $"row {(row != null)} at {at} (anisotropic {aniso}); labels {string.Join("/", labels)}; slider {(slider != null ? slider.value : float.NaN)} (want {wantPos}); enabled {enabled}");
            if (row == null || slider == null) yield break;

            // from here the probe's own settings file (the save folder's stays as selftest wrote it)
            probeFile = Path.Combine(outDir, "porttest_texquality_settings.json");
            if (File.Exists(probeFile)) File.Delete(probeFile);
            RecompRuntime.CancelPendingSave();
            RecompSettings.FilePathOverride = probeFile;

            // ---- T8 the switch (parsing; applying it is the session's start)
            int Sw(params string[] a) => RecompGraphics.ParseTextureSwitch(a);
            string S = RecompGraphics.TextureSwitch;
            bool swOk = Sw(S, "full") == 0 && Sw(S, "Half") == 1 && Sw(S, "quarter") == 2 && Sw(S, "EIGHTH") == 3 && Sw(S, "2") == 2
                        && Sw(S, "ultra") == -1 && Sw(S) == -1 && Sw("-other", "half") == -1 && Sw(null) == -1;
            Check("T8 -pcvr-texture-quality reads full, half, quarter, eighth, and 0 to 3, and ignores anything else", swOk);

            if (!built)
            {
                // a move of the bar (as a drag would) changes nothing
                slider.value = 0;
                yield return Frames(3);
                Check("T3 not built: moving the bar changes neither the setting nor the engine",
                    RecompSettings.Current.textureQuality == s.textureQuality && RecompGraphics.GroupBias() == baseBias && QualitySettings.globalTextureMipmapLimit == globalBase,
                    $"setting {RecompSettings.Current.textureQuality}, group offset {RecompGraphics.GroupBias()}, global {QualitySettings.globalTextureMipmapLimit}");
                RecompPage.RefreshAll();
                yield break;
            }

            // ---- the textures, read at the start (Half Res, as loaded)
            List<ItemDef> defs;
            try { defs = ContentLoadManager.GetAssetsOfType<ItemDef>().Where(d => d != null).ToList(); }
            catch (Exception ex) { Log("ItemDef list failed: " + ex.Message); defs = new List<ItemDef>(); }
            UiTextures(out var atlas, out var screen, out string screenWhere);
            var world = new Sample { role = "world", tex = WorldTexture() };
            var samples = new List<Sample>
            {
                world,
                new Sample { role = "item icon", tex = ItemIcon(defs) },
                new Sample { role = "scope reticle", tex = Reticle(defs) },
                new Sample { role = "UI atlas", tex = atlas },
                new Sample { role = "in-world screen", tex = screen },
            };
            yield return Frames(5);
            foreach (var x in samples) Log(x.Describe() + (x.role == "in-world screen" && screenWhere != null ? $" at {screenWhere}" : ""));
            long dStart = DedicatedMB();
            Read(samples, "start");

            // ---- T3 each bar position sets the group offset and the setting, never the global limit
            var seen = new List<string>();
            bool allSet = true;
            for (int i = 0; i < 4; i++)
            {
                slider.value = i;
                yield return Frames(3);
                int level = RecompGraphics.TextureLevelAt(i);
                int bias = RecompGraphics.GroupBias();
                bool ok = bias == baseBias + level && RecompSettings.Current.textureQuality == level && QualitySettings.globalTextureMipmapLimit == globalBase;
                allSet &= ok;
                seen.Add($"{labels[i]}: offset {bias}, setting {RecompSettings.Current.textureQuality}");
            }
            Check("T3 each bar position sets the group's offset and the setting (global limit untouched)", allSet, string.Join("; ", seen));

            // the bar is at Full Res now
            yield return new WaitForSecondsRealtime(2f);
            long dFull = DedicatedMB();
            Read(samples, "full");
            slider.value = RecompGraphics.TextureSliderIndex(1);
            yield return new WaitForSecondsRealtime(2f);
            long dHalf = DedicatedMB();
            Read(samples, "half");

            // ---- T4 the world texture: in the group as loaded, smaller at Half Res, live both ways
            if (world.tex == null) Check("T4 a world texture in the group is in view", false, "no texture with group " + RecompGraphics.GroupName + " on a renderer");
            else
            {
                int up = Differ(world.crops["start"], world.crops["full"]), down = Differ(world.crops["full"], world.crops["half"]), same = Differ(world.crops["start"], world.crops["half"]);
                Check("T4 the world texture is in the group and runs one level smaller at Half Res: Full Res and back apply at once",
                    world.tex.mipmapLimitGroup == RecompGraphics.GroupName && up > Crop * Crop / 20 && down > Crop * Crop / 20 && same == 0
                    && world.active["start"] == 1 && world.active["full"] == 0 && world.active["half"] == 1,
                    $"{world.Describe()}; crop at {world.x},{world.y}: start/Full differ in {up}, Full/Half in {down}, start/Half in {same} of {Crop * Crop} pixels; " +
                    $"detail start {Detail(world.crops["start"])}, Full {Detail(world.crops["full"])}; active limit {world.active["start"]}/{world.active["full"]}/{world.active["half"]}; " +
                    $"dedicated {dStart}/{dFull}/{dHalf} MB");
            }

            // ---- T5 the protected kinds: identical at Half Res and Full Res, and not in the group
            foreach (var x in samples)
            {
                if (x == world) continue;
                if (x.tex == null) { Check($"T5 {x.role} found", false, x.Describe()); continue; }
                int a = Differ(x.crops["start"], x.crops["full"]), b = Differ(x.crops["full"], x.crops["half"]);
                Check($"T5 {x.role} stays sharp: identical at Half Res and Full Res, not in the group",
                    a == 0 && b == 0 && x.tex.mipmapLimitGroup != RecompGraphics.GroupName && x.active["start"] == 0 && x.active["half"] == 0,
                    $"{x.Describe()}; crop at {x.x},{x.y}, detail {Detail(x.crops["full"])}: start/Full differ in {a}, Full/Half in {b} pixels; " +
                    $"active limit {x.active["start"]}/{x.active["full"]}/{x.active["half"]}");
            }

            // ---- T7 the choice is saved and reads back
            slider.value = RecompGraphics.TextureSliderIndex(2);
            yield return Frames(3);
            RecompSettings.SaveNow();
            string json = File.Exists(probeFile) ? File.ReadAllText(probeFile) : "";
            var back = RecompSettings.Load(probeFile, out bool fromFile);
            Check("T7 the choice is saved and reads back", fromFile && back.textureQuality == 2 && json.Contains("\"textureQuality\": 2"),
                $"file {probeFile}: read back {back.textureQuality}");

            slider.value = RecompGraphics.TextureSliderIndex(0);
            yield return Frames(3);
        }
    }
}
