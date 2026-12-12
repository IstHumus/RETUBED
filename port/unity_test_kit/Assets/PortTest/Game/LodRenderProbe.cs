using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Footlong;
using Footlong.Content;
using Footlong.PCG;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Math = System.Math;

namespace PortTest
{
    // wp-barrel (REPAIRS #480): props whose metal goes black with distance (user: the destructible explosive barrel and the
    // wall-mounted explosive; "silver part black until you get close", smooth, not a LOD pop).
    // Cause: pc_transcode regenerated every LDR texture's mip chain with PIL in premultiplied alpha, so texels with alpha 0
    // lost their RGB from mip 1 on. The Footlong ORMT maps keep a tint mask in alpha (0 on bare metal): occlusion,
    // roughness and metal became 0 in the lower mips -> black metal once the GPU samples them (trilinear: smooth with
    // distance). Fixed in the content transcoder (each Quest mip transcoded, kit tools/pc_transcode.py).
    //
    // -porttest-lodrender: once the main camera has run -porttest-lodrender-delay s (default 12; in a Facility level: after
    //   the level is generated and the player exists), for each target:
    //   * targets: the destructible props (ItemDefs whose name contains Dstr_: FuelCellA/B, FireExaggerator(_WallMounted),
    //     Squarrel, ...; spawned with Items.SpawnItem; scene SimpleDestructible instances if no ItemDef matches), metal
    //     barrels (MetalBarrel_*: Metal_TrimsheetMaster_Painted_*), and up to -porttest-lodrender-scene N (default 4) scene
    //     renderers whose material has an *_ORMT _PbrMap (room trimsheets, nanite growth). Each is rebuilt as a plain mesh
    //     copy (same meshes, materials, probe usage; LOD 0 only; no scripts or colliders) on an otherwise empty layer, at P =
    //     1.2 m ahead of the head, 0.3 m down, so the room's lights and reflection probes apply;
    //   * at each distance of -porttest-lodrender-distances (default 0.5,1,2,4,8,16 m) along a fixed view direction (25 deg
    //     down, from the player's side), the probe's own camera (960x540, FOV 30, no post, no MSAA, culling = that layer)
    //     renders it three times: normal on black, normal on magenta (mask = pixels equal in both), and with mipMapBias -16
    //     on every texture of its materials (= mip 0 at any distance; mip 0 is exact on PC with either transcoder);
    //   * per distance: mask pixel count, mean luminance normal / mip0, "silver" (desaturated: S < 0.2, L > 0.08 in the
    //     mip0 render) mean normal / mip0, dark fraction (mask pixels with mip0 L > 0.15 and normal L < 0.25 x mip0 L).
    //   Oracle: the mip-0 render of the same frame, pose and lighting; the mip chain may only average it, so ratios stay
    //   ~1. FAIL if at any distance (mask >= 50 px) mean ratio < 0.8, silver ratio < 0.7 (>= 30 silver px), or dark fraction
    //   > 0.04 (mask >= 200 px). If the bias has no effect (normal == mip0 everywhere far away), the control is
    //   unavailable and the rule is the near/far one: silver(normal, d) < 0.5 x silver(normal, nearest) -> FAIL
    //   (fog is logged: it can darken with distance too).
    //   Each target's textures are logged with mip counts (a short chain, e.g. 10 of 12 levels, is the pre-#480 container).
    // Images (in the -porttest-content folder): porttest_lodrender_<target>.png (row 1 normal, row 2 mip 0, columns =
    //   distances, crops around the object), porttest_lodrender_<first target>_near.png / _far.png (full frames).
    // Log lines: "[PortTest] lodrender: ..."; summary "[PortTest] lodrender: RESULT <pass>/<total> PASS ..." - always printed
    //   (round 19); a target never in the picture (mask < 50 px at every distance) is a SKIP, not values.
    [DefaultExecutionOrder(32002)]
    public sealed class LodRenderProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-lodrender") < 0) return;
            var go = new GameObject("PortTest.LodRenderProbe");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<LodRenderProbe>();
            p.delay = Num(args, "-porttest-lodrender-delay", 12f);
            p.sceneCount = (int)Num(args, "-porttest-lodrender-scene", 4f);
            int di = Array.IndexOf(args, "-porttest-lodrender-distances");
            if (di >= 0 && di + 1 < args.Length)
            {
                var ds = new List<float>();
                foreach (var s in args[di + 1].Split(','))
                    if (float.TryParse(s, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var v) && v > 0) ds.Add(v);
                if (ds.Count > 0) p.distances = ds.ToArray();
            }
            int i = Array.IndexOf(args, "-porttest-content");
            p.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
        }

        static float Num(string[] a, string k, float dflt)
        {
            int i = Array.IndexOf(a, k);
            return i >= 0 && i + 1 < a.Length && float.TryParse(a[i + 1], System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : dflt;
        }

        static void Log(string s) => Debug.Log("[PortTest] lodrender: " + s);
        static string V(Vector3 v) => v.ToString("F2");
        static string F(float f) => f.ToString("F3", System.Globalization.CultureInfo.InvariantCulture);

        float delay, mainSeen = -1f, ready = -1f;
        int sceneCount;
        float[] distances = { 0.5f, 1f, 2f, 4f, 8f, 16f };
        string outDir;
        bool started;
        const int W = 960, H = 540, Cell = 128;

        void Update()
        {
            if (started) return;
            var cam = Camera.main;
            if (cam == null) return;
            if (mainSeen < 0) mainSeen = Time.unscaledTime;
            if (Time.unscaledTime - mainSeen < delay) return;
            GridLevelGenerator gen = null;
            try { gen = FindFirstObjectByType<GridLevelGenerator>(); } catch (Exception) { }
            if (gen != null)
            {
                bool playing = false;
                try { playing = gen.DoneGenerating && Singleton<Player>.I != null; } catch (Exception) { }
                if (!playing) { ready = -1f; return; }
                if (ready < 0) ready = Time.unscaledTime;
                if (Time.unscaledTime - ready < delay) return;
            }
            started = true;
            StartCoroutine(Guarded(Run(cam)));
        }

        // PORT (wp-recomp round 19): the RESULT line is always printed - an exception in the run (a level change destroying
        // what it uses) ends it with what was measured so far; Capture itself does not throw
        int pass, total, skipped;
        readonly List<string> failed = new List<string>(), skippedNames = new List<string>();
        bool resultPrinted;

        IEnumerator Guarded(IEnumerator inner)
        {
            while (true)
            {
                object cur;
                try
                {
                    if (!inner.MoveNext()) break;
                    cur = inner.Current;
                }
                catch (Exception ex) { Log("run ended by an exception: " + ex); break; }
                yield return cur;
            }
            PrintResult();
            ReleasePause();
        }

        void PrintResult()
        {
            if (resultPrinted) return;
            resultPrinted = true;
            Log($"RESULT {pass}/{total} PASS" + (failed.Count > 0 ? "; FAIL: " + string.Join(" | ", failed) : "") +
                (skipped > 0 ? $"; {skipped} SKIP (not in the picture / gone): " + string.Join(" | ", skippedNames) : ""));
        }

        void OnDestroy() { if (started) PrintResult(); }

        // ---------------------------------------------------------------- pause

        bool pauseHeld, pauseBefore;
        void HoldPause()
        {
            try
            {
                pauseBefore = Pause.BlockPauseUnpause;
                if (Pause.IsPaused) Pause.ForceUnpauseGame();
                Pause.BlockPauseUnpause = true; pauseHeld = true;
            }
            catch (Exception ex) { Log("could not hold the pause: " + ex.Message); }
        }
        void ReleasePause() { if (pauseHeld) { try { Pause.BlockPauseUnpause = pauseBefore; } catch (Exception) { } pauseHeld = false; } }

        // ---------------------------------------------------------------- targets

        sealed class Target { public string name; public List<Renderer> sources = new List<Renderer>(); public Transform srcRoot; public GameObject spawned; }

        static readonly string[] ItemPatterns = { "Dstr_FuelCellA", "Dstr_FuelCellB", "Dstr_FireExaggerator_WallMounted", "Dstr_FireExaggerator",
                                                   "Dstr_Squarrel", "Dstr_SquillinderA", "MetalBarrel_1_Orange", "MetalBarrel_1_White" };

        // spawned items are parked (kinematic, colliders off) at `park`, below the floor; only their renderers are used
        List<Target> FindTargets(Vector3 park)
        {
            var list = new List<Target>();
            List<ItemDef> defs;
            try { defs = ContentLoadManager.GetAssetsOfType<ItemDef>().Where(d => d != null).ToList(); }
            catch (Exception ex) { Log("ItemDef list failed: " + ex.Message); defs = new List<ItemDef>(); }
            var interesting = defs.Where(d => d.name.IndexOf("Dstr", StringComparison.OrdinalIgnoreCase) >= 0 ||
                                              d.name.IndexOf("Barrel_", StringComparison.OrdinalIgnoreCase) >= 0).Select(d => d.name).ToList();
            Log($"{defs.Count} ItemDefs; Dstr / *Barrel_*: [{string.Join(", ", interesting)}]");
            var used = new HashSet<ItemDef>();
            foreach (var pat in ItemPatterns)
            {
                // exact suffix match first (FireExaggerator must not take FireExaggerator_WallMounted's def)
                var def = defs.FirstOrDefault(d => !used.Contains(d) && d.name.EndsWith(pat, StringComparison.OrdinalIgnoreCase))
                          ?? defs.FirstOrDefault(d => !used.Contains(d) && d.name.IndexOf(pat, StringComparison.OrdinalIgnoreCase) >= 0);
                if (def == null) { Log($"no ItemDef matching {pat}"); continue; }
                used.Add(def);
                try
                {
                    var go = Items.SpawnItem(def, park, Quaternion.identity);
                    foreach (var rb in go.GetComponentsInChildren<Rigidbody>()) { rb.isKinematic = true; rb.useGravity = false; }
                    foreach (var c in go.GetComponentsInChildren<Collider>()) c.enabled = false;
                    var t = new Target { name = def.name, srcRoot = go.transform, spawned = go };
                    t.sources.AddRange(Lod0Renderers(go));
                    list.Add(t);
                }
                catch (Exception ex) { Log($"{def.name}: spawn failed: {ex}"); }
            }
            if (!list.Any(t => t.name.IndexOf("Dstr", StringComparison.OrdinalIgnoreCase) >= 0))
            {
                // no Dstr ItemDef: the level's own instances
                foreach (var sd in FindObjectsByType<SimpleDestructible>(FindObjectsSortMode.None).GroupBy(s => s.name).Select(g => g.First()).Take(4))
                {
                    var t = new Target { name = "scene " + sd.name, srcRoot = sd.transform };
                    t.sources.AddRange(Lod0Renderers(sd.gameObject));
                    list.Add(t);
                }
            }
            // scene sample: renderers with an *_ORMT _PbrMap, one per material, small enough to frame
            var seen = new HashSet<Material>(list.SelectMany(t => t.sources).SelectMany(r => r.sharedMaterials).Where(m => m != null));
            int n = 0;
            foreach (var r in FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None))
            {
                if (n >= sceneCount) break;
                if (!r.enabled || !r.gameObject.activeInHierarchy || r.isPartOfStaticBatch || r.bounds.size.magnitude > 3f) continue;
                var mf = r.GetComponent<MeshFilter>();
                if (mf == null || mf.sharedMesh == null) continue;
                var m = r.sharedMaterials.FirstOrDefault(x => x != null && !seen.Contains(x) && x.HasProperty("_PbrMap") && x.GetTexture("_PbrMap") is Texture tx && tx.name.EndsWith("_ORMT"));
                if (m == null) continue;
                seen.Add(m);
                var t = new Target { name = $"scene {r.name} ({m.name})", srcRoot = r.transform };
                t.sources.Add(r);
                list.Add(t); n++;
            }
            return list;
        }

        static IEnumerable<Renderer> Lod0Renderers(GameObject root)
        {
            var skip = new HashSet<Renderer>();
            foreach (var lg in root.GetComponentsInChildren<LODGroup>(true))
            {
                var lods = lg.GetLODs();
                for (int k = 1; k < lods.Length; k++) foreach (var r in lods[k].renderers) if (r != null) skip.Add(r);
            }
            return root.GetComponentsInChildren<MeshRenderer>(false).Where(r => r.enabled && !skip.Contains(r) && r.GetComponent<MeshFilter>()?.sharedMesh != null);
        }

        // plain mesh copy at P (bounds center), rotated by `rot` relative to the source root
        static GameObject Rebuild(Target t, Vector3 P, Quaternion rot, int layer)
        {
            var root = new GameObject("PortTest lodrender " + t.name);
            var inv = Quaternion.Inverse(t.srcRoot.rotation);
            foreach (var r in t.sources)
            {
                if (r == null) continue;
                var go = new GameObject(r.name) { layer = layer };
                go.transform.SetParent(root.transform, false);
                go.transform.localPosition = rot * (inv * (r.transform.position - t.srcRoot.position));
                go.transform.localRotation = rot * inv * r.transform.rotation;
                go.transform.localScale = r.transform.lossyScale;
                go.AddComponent<MeshFilter>().sharedMesh = r.GetComponent<MeshFilter>().sharedMesh;
                var mr = go.AddComponent<MeshRenderer>();
                mr.sharedMaterials = r.sharedMaterials;
                mr.lightProbeUsage = r.lightProbeUsage; mr.reflectionProbeUsage = r.reflectionProbeUsage;
                mr.shadowCastingMode = ShadowCastingMode.Off; mr.renderingLayerMask = r.renderingLayerMask;
            }
            var rs = root.GetComponentsInChildren<Renderer>();
            if (rs.Length > 0)
            {
                var b = rs[0].bounds; foreach (var x in rs) b.Encapsulate(x.bounds);
                root.transform.position += P - b.center;
            }
            else root.transform.position = P;
            return root;
        }

        // ---------------------------------------------------------------- run

        IEnumerator Run(Camera mainCam)
        {
            HoldPause();
            Log($"scene {UnityEngine.SceneManagement.SceneManager.GetActiveScene().name}; QualitySettings lodBias {QualitySettings.lodBias} aniso {QualitySettings.anisotropicFiltering} " +
                $"mipLimit {QualitySettings.globalTextureMipmapLimit}; fog {RenderSettings.fog} {RenderSettings.fogMode} {RenderSettings.fogColor} density {RenderSettings.fogDensity} " +
                $"start/end {RenderSettings.fogStartDistance}/{RenderSettings.fogEndDistance}; distances [{string.Join(", ", distances.Select(F))}]");
            var fwd = Vector3.ProjectOnPlane(mainCam.transform.forward, Vector3.up);
            if (fwd.sqrMagnitude < 1e-4f) fwd = Vector3.forward;
            fwd.Normalize();
            var P = mainCam.transform.position + fwd * 1.2f + Vector3.down * 0.3f;
            List<Target> targets = null;
            try { targets = FindTargets(P + Vector3.down * 5f); } catch (Exception ex) { Log("target search failed: " + ex); }
            yield return null;   // spawned items run their Awake/Start once
            int layer = FreeLayer();
            // view from the player's side, 25 deg down, 30 deg to the right of the player's forward
            var look = Quaternion.LookRotation(Quaternion.AngleAxis(30f, Vector3.up) * fwd, Vector3.up) * Quaternion.Euler(25f, 0f, 0f);
            Log($"P {V(P)}, view {V(look * Vector3.forward)}, isolation layer {layer}, {targets?.Count ?? 0} target(s)");

            bool first = true;
            foreach (var t in targets ?? new List<Target>())
            {
                bool ok = true, skip = false; string why = "";
                GameObject copy = null;
                var biased = new List<(Texture tex, float bias)>();
                try
                {
                    LogTarget(t);
                    copy = Rebuild(t, P, Quaternion.Euler(0f, 30f, 0f), layer);
                    foreach (var m in copy.GetComponentsInChildren<Renderer>().SelectMany(r => r.sharedMaterials).Where(m => m != null).Distinct())
                        foreach (var id in m.GetTexturePropertyNameIDs())
                        {
                            var tex = m.GetTexture(id);
                            if (tex != null && !biased.Any(b => b.tex == tex)) biased.Add((tex, tex.mipMapBias));
                        }
                }
                catch (Exception ex) { Log($"{t.name}: set-up failed: {ex}"); ok = false; why = "set-up"; }
                if (copy != null)
                {
                    var results = new List<Row>();
                    var cells = new List<(Color32[] n, Color32[] f, RectInt crop)>();
                    foreach (var d in distances)
                    {
                        var row = new Row { d = d };
                        Color32[] nb = null, nm = null, fb = null;
                        foreach (var b in biased) b.tex.mipMapBias = b.bias;
                        yield return Capture(P, look, d, mainCam, layer, Color.black, px => nb = px);
                        yield return Capture(P, look, d, mainCam, layer, Color.magenta, px => nm = px);
                        foreach (var b in biased) b.tex.mipMapBias = -16f;
                        yield return Capture(P, look, d, mainCam, layer, Color.black, px => fb = px);
                        foreach (var b in biased) b.tex.mipMapBias = b.bias;
                        if (nb == null || nm == null || fb == null) { Log($"{t.name} d {F(d)}: capture failed"); continue; }
                        if (copy == null) { Log($"{t.name} d {F(d)}: the copy is gone (level change?)"); break; }
                        Measure(nb, nm, fb, row, out var crop);
                        results.Add(row);
                        cells.Add((nb, fb, crop));
                        if (row.mask < 50) { Log($"{t.name} d {F(d)} m: not in the picture (mask {row.mask} px) - SKIP"); continue; }
                        Log($"{t.name} d {F(d)} m: mask {row.mask} px, mean L normal {F(row.lN)} mip0 {F(row.lF)} (ratio {F(Ratio(row.lN, row.lF))}), " +
                            $"silver {row.silver} px normal {F(row.sN)} mip0 {F(row.sF)} (ratio {F(Ratio(row.sN, row.sF))}), dark fraction {F(row.dark)}, identical {row.identical}");
                        if (first && (d == distances.First() || d == distances.Last()))
                            SavePng(nb, W, H, $"porttest_lodrender_{Safe(t.name)}_{(d == distances.First() ? "near" : "far")}.png");
                    }
                    first = false;
                    // verdict
                    bool control = results.Any(r => r.mask >= 50 && !r.identical);
                    var near = results.FirstOrDefault(r => r.silver >= 30);
                    foreach (var r in results)
                    {
                        if (r.mask < 50) continue;
                        if (control)
                        {
                            if (Ratio(r.lN, r.lF) < 0.8f) { ok = false; why += $" d{F(r.d)}: mean {F(Ratio(r.lN, r.lF))} of mip0;"; }
                            if (r.silver >= 30 && Ratio(r.sN, r.sF) < 0.7f) { ok = false; why += $" d{F(r.d)}: silver {F(Ratio(r.sN, r.sF))} of mip0;"; }
                            if (r.mask >= 200 && r.dark > 0.04f) { ok = false; why += $" d{F(r.d)}: {r.dark:P0} of pixels >4x darker than mip0;"; }
                        }
                        else if (near != null && r.silver >= 30 && r.sN < 0.5f * near.sN)
                        { ok = false; why += $" d{F(r.d)}: silver {F(Ratio(r.sN, near.sN))} of its value at {F(near.d)} m (no mip-0 control);"; }
                    }
                    if (!results.Any(r => r.mask >= 50)) skip = true;
                    Log($"{t.name}: luminance vs distance (normal/mip0): " + string.Join("  ", results.Where(r => r.mask >= 50).Select(r => $"{F(r.d)}m {F(r.sN)}/{F(r.sF)}")) +
                        (control ? "" : "  [mipMapBias had no effect: near/far rule]"));
                    SaveSheet(t.name, cells);
                    foreach (var b in biased) if (b.tex != null) b.tex.mipMapBias = b.bias;
                    if (copy != null) Destroy(copy);
                }
                if (t.spawned != null) Destroy(t.spawned);
                if (skip && ok) { skipped++; skippedNames.Add(t.name); Log($"{t.name}: SKIP (never in the picture: no values)"); continue; }
                total++;
                if (ok) pass++; else failed.Add(t.name + ":" + why);
                Log($"{t.name}: {(ok ? "PASS" : "FAIL" + why)}");
            }
            PrintResult();
            ReleasePause();
        }

        static float Ratio(float a, float b) => b > 1e-4f ? a / b : 1f;
        static string Safe(string s) => new string(s.Select(c => char.IsLetterOrDigit(c) || c == '_' ? c : '_').ToArray());

        static int FreeLayer()
        {
            var used = new bool[32];
            foreach (var go in FindObjectsByType<Transform>(FindObjectsSortMode.None)) used[go.gameObject.layer] = true;
            for (int l = 31; l >= 8; l--) if (!used[l] && string.IsNullOrEmpty(LayerMask.LayerToName(l))) return l;
            for (int l = 31; l >= 8; l--) if (!used[l]) return l;
            return 31;
        }

        void LogTarget(Target t)
        {
            foreach (var r in t.sources)
            {
                var mf = r.GetComponent<MeshFilter>();
                var mesh = mf != null ? mf.sharedMesh : null;
                string streams = mesh == null ? "-" : string.Join(",", mesh.GetVertexAttributes().Select(a => a.attribute.ToString()));
                Log($"{t.name}: renderer {r.name} mesh {(mesh != null ? mesh.name : "-")} [{streams}] reflUsage {r.reflectionProbeUsage} lightProbes {r.lightProbeUsage} lightmap {r.lightmapIndex}");
                foreach (var m in r.sharedMaterials.Where(x => x != null))
                {
                    var texs = new List<string>();
                    foreach (var id in m.GetTexturePropertyNameIDs())
                    {
                        var tex = m.GetTexture(id) as Texture2D;
                        if (tex == null) continue;
                        int full = 1 + (int)Math.Floor(Math.Log(Math.Max(tex.width, tex.height), 2));
                        texs.Add($"{tex.name} {tex.format} {tex.width}x{tex.height} mips {tex.mipmapCount}/{full}{(tex.mipmapCount > 1 && tex.mipmapCount < full ? " SHORT (pre-#480 container)" : "")}");
                    }
                    Log($"{t.name}:   material {m.name} / {(m.shader != null ? m.shader.name : "-")} keywords [{string.Join(" ", m.shaderKeywords)}] textures: {string.Join("; ", texs)}");
                }
            }
        }

        // ---------------------------------------------------------------- capture / measure

        IEnumerator Capture(Vector3 P, Quaternion look, float distance, Camera mainCam, int layer, Color clear, Action<Color32[]> done)
        {
            var rt = new RenderTexture(W, H, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "PortTest lodrender" };
            rt.Create();
            bool hdr = mainCam != null && mainCam.allowHDR;
            // round 19: the camera survives scene loads (DontDestroyOnLoad) and is made again if it is gone anyway (recomp
            // regression: a Facility level change destroyed it mid-capture -> NullReferenceException at set_targetTexture)
            Camera cam = null;
            Camera Make()
            {
                var camGo = new GameObject("PortTest lodrender camera");
                DontDestroyOnLoad(camGo);
                var c = camGo.AddComponent<Camera>();
                c.stereoTargetEye = StereoTargetEyeMask.None;
                c.targetTexture = rt;
                c.fieldOfView = 30f;
                c.nearClipPlane = 0.02f; c.farClipPlane = 100f;
                c.allowHDR = hdr; c.allowMSAA = false;
                c.clearFlags = CameraClearFlags.SolidColor; c.backgroundColor = clear;
                c.cullingMask = 1 << layer;
                camGo.transform.SetPositionAndRotation(P - (look * Vector3.forward) * distance, look);
                var acd = camGo.AddComponent<UniversalAdditionalCameraData>();
                acd.renderPostProcessing = false;
                acd.antialiasing = AntialiasingMode.None;
                return c;
            }
            bool got = false;
            for (int attempt = 0; attempt < 2 && !got; attempt++)
            {
                try { cam = Make(); } catch (Exception ex) { Log("capture camera failed: " + ex.Message); break; }
                for (int f = 0; f < 3; f++) yield return null;
                yield return new WaitForEndOfFrame();
                if (cam == null) { Log("capture camera was destroyed during the capture - made again"); continue; }
                var shot = new Texture2D(W, H, TextureFormat.RGBA32, false);
                var prev = RenderTexture.active;
                try
                {
                    RenderTexture.active = rt;
                    shot.ReadPixels(new Rect(0, 0, W, H), 0, 0);
                    shot.Apply();
                    done(shot.GetPixels32());
                    got = true;
                }
                catch (Exception ex) { Log("readback failed: " + ex.Message); }
                finally { RenderTexture.active = prev; }
                Destroy(shot);
            }
            if (cam != null) { cam.targetTexture = null; Destroy(cam.gameObject); }
            if (rt != null) { rt.Release(); Destroy(rt); }
        }

        sealed class Row { public float d, lN, lF, sN, sF, dark; public int mask, silver; public bool identical = true; }

        static float L(Color32 c) => (0.2126f * c.r + 0.7152f * c.g + 0.0722f * c.b) / 255f;

        static void Measure(Color32[] nb, Color32[] nm, Color32[] fb, Row row, out RectInt crop)
        {
            double sN = 0, sF = 0, svN = 0, svF = 0; int mask = 0, silver = 0, dark = 0;
            int x0 = W, y0 = H, x1 = -1, y1 = -1;
            for (int i = 0; i < nb.Length; i++)
            {
                var a = nb[i]; var b = nm[i];
                if (Math.Abs(a.r - b.r) > 2 || Math.Abs(a.g - b.g) > 2 || Math.Abs(a.b - b.b) > 2) continue;   // background
                mask++;
                int x = i % W, y = i / W;
                if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
                var f = fb[i];
                if (f.r != a.r || f.g != a.g || f.b != a.b) row.identical = false;
                float ln = L(a), lf = L(f);
                sN += ln; sF += lf;
                if (lf > 0.15f && ln < 0.25f * lf) dark++;
                // desaturated in the mip-0 render: the metal ("silver")
                float mx = Math.Max(f.r, Math.Max(f.g, f.b)) / 255f, mn = Math.Min(f.r, Math.Min(f.g, f.b)) / 255f;
                if (lf > 0.08f && mx > 0 && (mx - mn) / mx < 0.2f) { silver++; svN += ln; svF += lf; }
            }
            row.mask = mask; row.silver = silver;
            row.lN = mask > 0 ? (float)(sN / mask) : 0; row.lF = mask > 0 ? (float)(sF / mask) : 0;
            row.sN = silver > 0 ? (float)(svN / silver) : 0; row.sF = silver > 0 ? (float)(svF / silver) : 0;
            row.dark = mask > 0 ? dark / (float)mask : 0;
            if (x1 < 0) crop = new RectInt(W / 2 - 8, H / 2 - 8, 16, 16);
            else
            {
                int s = Math.Max(16, Math.Max(x1 - x0, y1 - y0) + 8);
                crop = new RectInt((x0 + x1) / 2 - s / 2, (y0 + y1) / 2 - s / 2, s, s);
            }
        }

        void SaveSheet(string name, List<(Color32[] n, Color32[] f, RectInt crop)> cells)
        {
            if (cells.Count == 0) return;
            int sw = Cell * cells.Count, sh = Cell * 2;
            var px = new Color32[sw * sh];
            for (int c = 0; c < cells.Count; c++)
                for (int rowi = 0; rowi < 2; rowi++)
                {
                    var src = rowi == 0 ? cells[c].n : cells[c].f; var cr = cells[c].crop;
                    for (int y = 0; y < Cell; y++)
                        for (int x = 0; x < Cell; x++)
                        {
                            int sx = cr.x + x * cr.width / Cell, sy = cr.y + y * cr.height / Cell;
                            var col = sx >= 0 && sx < W && sy >= 0 && sy < H ? src[sy * W + sx] : new Color32(40, 40, 40, 255);
                            col.a = 255;
                            // image rows bottom-up: row 0 (normal) on top
                            px[(y + (1 - rowi) * Cell) * sw + c * Cell + x] = col;
                        }
                }
            SavePng(px, sw, sh, $"porttest_lodrender_{Safe(name)}.png");
        }

        void SavePng(Color32[] px, int w, int h, string file)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false);
            try
            {
                var copy = (Color32[])px.Clone();
                for (int i = 0; i < copy.Length; i++) copy[i].a = 255;
                tex.SetPixels32(copy); tex.Apply();
                var path = System.IO.Path.Combine(outDir, file);
                File.WriteAllBytes(path, tex.EncodeToPNG());
                Log("image -> " + path);
            }
            catch (Exception ex) { Log("png failed: " + ex.Message); }
            finally { Destroy(tex); }
        }
    }
}
