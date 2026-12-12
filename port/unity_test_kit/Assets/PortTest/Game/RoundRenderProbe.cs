using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.PCG;
using Footlong.PROcclusion;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace PortTest
{
    // Why the .357 rounds rendered black (render package). Brass rounds are fully metallic and smooth (ORM blue = metal ~1,
    // green = roughness ~0.3): all of their color is environment reflection, and the scene default reflection is a black
    // cube, so a round goes black wherever no active reflection probe covers it (shown by this probe's first runs:
    // w3f, probes on = brass, probes off = black, for prefab and RoundDisplay renderers alike).
    //
    // -porttest-render-rounds (Hub): once the main camera has run -porttest-render-delay s (default 12), a row at
    //   P = (40.1, 2.6, -40.2), inside the starter room's baked probe, for Round_357Magnum_JSP_158gr and Round_45ACP_FMJ_M1911:
    //   A the round prefab (Items.SpawnItem), B the same with reflectionProbeUsage Off, C a RoundDisplay (run-time renderers:
    //   chambers, magazines, speedloaders), D that RoundDisplay with probes Off. Image: porttest_render_rounds_hub.png.
    // -porttest-render-rounds-facility (Facility): once the level plays (Facility.Run, GridLevelGenerator.DoneGenerating,
    //   Player) + delay s:
    //   1. every reflection probe of the level ("probe ..." lines): owner (room, else the parent: hall chunks), GameObject active, enabled,
    //      mode, texture, box, importance, blend distance, its PROccludableReflectionProbe rooms with their index and
    //      PROcclusion visible state, and whether its box contains the camera / the supply pod; the camera's PROcclusion room;
    //   2. the supply pod (FacilitySpawnRoom.pneumaticStation): if no container is present, the game's own delivery with
    //      the user's starting equipment: PneumaticStation.AddLoot([COP357Derringer, Round_357Magnum_JSP_158gr x2]) then
    //      ContainerArrive() (what FacilitySpawnRoom does); if one is present, PneumaticContainer.AddItem(.357 round). Then
    //      every renderer of the container (its stored items' proxy renderers): position, active, probe usage, blended probes,
    //      boxes containing it; the probe list again; a row A..D 0.35 m above the pod and one at the pod's center (inside the
    //      capsule), imaged from 1.0 m on the player's side: porttest_render_rounds_pod.png, with the proxies sampled too;
    //   3. a row 0.45 m in front of / 0.25 m below the player's head: porttest_render_rounds_facility.png.
    // Readback: the probe's own offscreen camera (960x540, vertical FOV 30, post-processing on, the player camera's volume
    // and culling masks, no XR), ReadPixels at end of frame; a color is the 5x5 mean at an object's projected bounds center.
    // The game's pause on focus loss is blocked during the tests (Pause.BlockPauseUnpause) and restored after.
    // -porttest-render-rounds-every N: every N s, every active renderer named "round display" / "proxy Renderer" or whose
    //   material starts with Casing_ / Bullet_: position, probe usage, blended probes, active probes whose box contains it.
    // Log lines: "[PortTest] render-rounds: ...".
    [DefaultExecutionOrder(32001)]
    public sealed class RoundRenderProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            bool hub = Array.IndexOf(args, "-porttest-render-rounds") >= 0;
            bool facility = Array.IndexOf(args, "-porttest-render-rounds-facility") >= 0;
            float every = Num(args, "-porttest-render-rounds-every", 0f);
            if (!hub && !facility && every <= 0f) return;
            var go = new GameObject("PortTest.RoundRenderProbe");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<RoundRenderProbe>();
            p.hub = hub; p.facility = facility; p.every = every;
            p.delay = Num(args, "-porttest-render-delay", 12f);
            int i = Array.IndexOf(args, "-porttest-content");
            p.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
        }

        static float Num(string[] a, string k, float dflt)
        {
            int i = Array.IndexOf(a, k);
            return i >= 0 && i + 1 < a.Length && float.TryParse(a[i + 1], System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : dflt;
        }

        static void Log(string s) => Debug.Log("[PortTest] render-rounds: " + s);
        static string V(Vector3 v) => v.ToString("F2");

        bool hub, facility, hubDone, facilityDone, running;
        float every, delay, mainSeen = -1f, facilityReady = -1f, nextScan;
        string outDir;
        static readonly Vector3 HubP = new Vector3(40.1f, 2.6f, -40.2f);
        static readonly string[] Kinds = { "A prefab", "B prefab probesOff", "C RoundDisplay", "D RoundDisplay probesOff" };

        void Update()
        {
            var cam = Camera.main;
            if (cam == null) return;
            if (mainSeen < 0) mainSeen = Time.unscaledTime;
            if (every > 0f && Time.unscaledTime >= nextScan && Time.unscaledTime - mainSeen > delay)
            {
                nextScan = Time.unscaledTime + every;
                try { Scan(); } catch (Exception ex) { Log("scan failed: " + ex); }
            }
            if (running) return;
            if (hub && !hubDone && Time.unscaledTime - mainSeen > delay && FindFirstObjectByType<GridLevelGenerator>() == null)
            {
                hubDone = true;
                StartCoroutine(HubTest(cam));
            }
            if (facility && !facilityDone)
            {
                bool playing = false;
                try
                {
                    var gen = FindFirstObjectByType<GridLevelGenerator>();
                    playing = Facility.Run != null && gen != null && gen.DoneGenerating && Singleton<Player>.I != null;
                }
                catch (Exception) { }
                if (!playing) { facilityReady = -1f; return; }
                if (facilityReady < 0) facilityReady = Time.unscaledTime;
                if (Time.unscaledTime - facilityReady > delay)
                {
                    facilityDone = true;
                    StartCoroutine(FacilityTest(cam));
                }
            }
        }

        static ItemDef FindItem(string name)
        {
            foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
                if (d != null && d.name == name) return d;
            return null;
        }

        // ---------------------------------------------------------------- tests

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

        IEnumerator HubTest(Camera mainCam)
        {
            running = true; HoldPause();
            var look = Quaternion.Euler(0f, 180f, 0f);
            var row = SpawnRow(HubP, look);
            yield return Capture("hub", HubP, look, 0.45f, mainCam, row, null);
            ReleasePause(); running = false;
        }

        IEnumerator FacilityTest(Camera mainCam)
        {
            running = true; HoldPause();
            var station = FindStation();
            Vector3? podPos = station != null ? station.transform.position : (Vector3?)null;
            LogLevelProbes("level start", mainCam, podPos);

            if (station == null) Log("pod: no PneumaticStation found");
            else
            {
                Log($"pod: station {station.name} at {V(station.transform.position)}, container present {station.ContainerPresent}");
                var round = FindItem("Round_357Magnum_JSP_158gr");
                if (!station.ContainerPresent)
                {
                    var loot = new List<ItemDef> { FindItem("COP357Derringer"), round, round }.Where(d => d != null).ToList();
                    Log($"pod: delivering {string.Join(", ", loot.Select(d => d.name))} the game's way (PneumaticStation.AddLoot, ContainerArrive)");
                    Awaitable add = null;
                    try { add = station.AddLoot(loot); } catch (Exception ex) { Log("pod: AddLoot threw " + ex); }
                    for (float t = Time.realtimeSinceStartup + 30f; add != null && !add.IsCompleted && Time.realtimeSinceStartup < t;) yield return null;
                    Awaitable arrive = null;
                    try { arrive = station.ContainerArrive(); } catch (Exception ex) { Log("pod: ContainerArrive threw " + ex); }
                    for (float t = Time.realtimeSinceStartup + 30f; arrive != null && !arrive.IsCompleted && Time.realtimeSinceStartup < t;) yield return null;
                    Log($"pod: AddLoot completed {add?.IsCompleted}, ContainerArrive completed {arrive?.IsCompleted}, container present {station.ContainerPresent}");
                }
                else if (round != null)
                {
                    try { station.Container.AddItem(round, true); Log("pod: PneumaticContainer.AddItem(" + round.name + ")"); }
                    catch (Exception ex) { Log("pod: AddItem threw " + ex); }
                }
                for (float t = Time.realtimeSinceStartup + 2f; Time.realtimeSinceStartup < t;) yield return null;

                var container = station.Container;
                if (container == null) Log("pod: no container after delivery");
                else
                {
                    var cpos = container.transform.position;
                    Log($"pod: container {container.name} at {V(cpos)}, active {container.gameObject.activeInHierarchy}");
                    LogLevelProbes("pod arrived", mainCam, cpos);
                    var podRenderers = container.GetComponentsInChildren<Renderer>(true);
                    foreach (var r in podRenderers.Take(40))
                        Log($"pod renderer {Path(r.transform, container.transform)} active {r.gameObject.activeInHierarchy} enabled {r.enabled}: {Describe(new[] { r })}");
                    // view from the player's side, horizontally
                    var dir = Vector3.ProjectOnPlane(cpos - mainCam.transform.position, Vector3.up);
                    if (dir.sqrMagnitude < 1e-4f) dir = Vector3.forward;
                    var look = Quaternion.LookRotation(dir.normalized, Vector3.up);
                    var above = cpos + Vector3.up * 0.35f;
                    var rowAbove = SpawnRow(above, look);
                    var rowInside = SpawnRow(cpos, look, " [inside pod]");
                    var all = rowAbove.Concat(rowInside).ToList();
                    var sampled = podRenderers.Where(r => r != null && r.enabled && r.gameObject.activeInHierarchy && r.name == "proxy Renderer").Take(24).ToArray();
                    // both rows and the pod in frame: center between the rows, 1.0 m back (half-height 0.27 m, half-width 0.48 m)
                    yield return Capture("pod", cpos + Vector3.up * 0.175f, look, 1.0f, mainCam, all, sampled);
                }
            }

            var fwd = Vector3.ProjectOnPlane(mainCam.transform.forward, Vector3.up);
            if (fwd.sqrMagnitude < 1e-4f) fwd = Vector3.forward;
            fwd.Normalize();
            var p = mainCam.transform.position + fwd * 0.45f + Vector3.down * 0.25f;
            var lookP = Quaternion.LookRotation(fwd, Vector3.up);
            var rowP = SpawnRow(p, lookP);
            yield return Capture("facility", p, lookP, 0.45f, mainCam, rowP, null);
            LogLevelProbes("end", mainCam, station != null && station.Container != null ? station.Container.transform.position : (Vector3?)null);
            ReleasePause(); running = false;
        }

        static PneumaticStation FindStation()
        {
            try
            {
                var room = FindFirstObjectByType<FacilitySpawnRoom>();
                var f = typeof(FacilitySpawnRoom).GetField("pneumaticStation", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
                if (room != null && f != null && f.GetValue(room) is PneumaticStation s && s != null) return s;
            }
            catch (Exception) { }
            return FindFirstObjectByType<PneumaticStation>();
        }

        // the row: per round, A prefab / B prefab probes off / C RoundDisplay / D RoundDisplay probes off, 4 cm apart along
        // the view's right vector, lying across the view
        static List<(string tag, GameObject root)> SpawnRow(Vector3 P, Quaternion look, string suffix = "")
        {
            var right = look * Vector3.right;
            var objects = new List<(string, GameObject)>();
            float x = -0.17f;
            foreach (var n in new[] { "Round_357Magnum_JSP_158gr", "Round_45ACP_FMJ_M1911" })
            {
                var def = FindItem(n);
                if (def == null) { Log("no ItemDef " + n); x += 0.18f; continue; }
                foreach (var kind in Kinds)
                {
                    try
                    {
                        var pos = P + right * x;
                        var rot = Quaternion.LookRotation(right, Vector3.up);
                        GameObject root;
                        if (kind.Contains("prefab"))
                        {
                            root = Items.SpawnItem(def, pos, rot);
                            foreach (var rb in root.GetComponentsInChildren<Rigidbody>()) { rb.isKinematic = true; rb.useGravity = false; }
                            foreach (var c in root.GetComponentsInChildren<Collider>()) c.enabled = false;
                        }
                        else
                        {
                            var rd = new RoundDisplay(new RoundData(def));
                            root = rd.gameObject;
                            root.transform.SetPositionAndRotation(pos, rot);
                        }
                        if (kind.Contains("probesOff"))
                            foreach (var r in root.GetComponentsInChildren<Renderer>()) r.reflectionProbeUsage = ReflectionProbeUsage.Off;
                        root.name += " [render-rounds " + kind + suffix + "]";
                        objects.Add(($"{n} {kind}{suffix}", root));
                    }
                    catch (Exception ex) { Log($"{n} {kind}: spawn failed: {ex}"); }
                    x += 0.04f;
                }
                x += 0.02f;
            }
            return objects;
        }

        // renders P from `distance` along -look.forward with the probe's own camera, saves a PNG, logs colors
        IEnumerator Capture(string tag, Vector3 P, Quaternion look, float distance, Camera mainCam,
                            List<(string tag, GameObject root)> objects, Renderer[] extra)
        {
            var rt = new RenderTexture(960, 540, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "PortTest render-rounds" };
            rt.Create();
            var camGo = new GameObject("PortTest render-rounds camera");
            var cam = camGo.AddComponent<Camera>();
            cam.stereoTargetEye = StereoTargetEyeMask.None;
            cam.targetTexture = rt;
            cam.fieldOfView = 30f;
            cam.nearClipPlane = 0.05f; cam.farClipPlane = 200f;
            cam.allowHDR = mainCam.allowHDR; cam.allowMSAA = mainCam.allowMSAA;
            cam.clearFlags = mainCam.clearFlags; cam.backgroundColor = mainCam.backgroundColor;
            cam.cullingMask = mainCam.cullingMask;
            camGo.transform.SetPositionAndRotation(P - (look * Vector3.forward) * distance, look);
            var acd = camGo.AddComponent<UniversalAdditionalCameraData>();
            var macd = mainCam.GetComponent<UniversalAdditionalCameraData>();
            acd.renderPostProcessing = macd == null || macd.renderPostProcessing;
            if (macd != null) acd.volumeLayerMask = macd.volumeLayerMask;
            acd.antialiasing = AntialiasingMode.None;

            for (int f = 0; f < 3; f++) yield return null;
            yield return new WaitForEndOfFrame();
            var shot = new Texture2D(rt.width, rt.height, TextureFormat.RGBA32, false);
            var prev = RenderTexture.active;
            try
            {
                RenderTexture.active = rt;
                shot.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0);
                shot.Apply();
            }
            finally { RenderTexture.active = prev; }
            string png = System.IO.Path.Combine(outDir, $"porttest_render_rounds_{tag}.png");
            try { File.WriteAllBytes(png, shot.EncodeToPNG()); Log($"{tag}: image -> {png} (camera {V(camGo.transform.position)} looking {V(look * Vector3.forward)})"); }
            catch (Exception ex) { Log("png failed: " + ex.Message); }

            Log($"{tag}: background above the first row {Sample(shot, cam, P + Vector3.up * 0.04f)}");
            foreach (var (otag, root) in objects)
            {
                if (root == null) { Log(otag + ": destroyed"); continue; }
                var rends = root.GetComponentsInChildren<Renderer>().Where(r => r.enabled && r.gameObject.activeInHierarchy).ToArray();
                if (rends.Length == 0) { Log(otag + ": no active renderer"); continue; }
                var parts = string.Join(" ", rends.Select(r => r.name + " " + Sample(shot, cam, r.bounds.center)));
                Log($"{tag}: {otag}: screen {parts}; {Describe(rends)}");
            }
            if (extra != null)
                foreach (var r in extra)
                    if (r != null) Log($"{tag}: proxy {Path(r.transform, null)}: screen {Sample(shot, cam, r.bounds.center)} (may be behind the capsule shell); {Describe(new[] { r })}");
            Destroy(shot);
            cam.targetTexture = null;
            Destroy(camGo);
            rt.Release(); Destroy(rt);
            Log(tag + ": done");
        }

        // ---------------------------------------------------------------- logging

        static string Path(Transform t, Transform stopAt)
        {
            var names = new List<string>();
            for (var x = t; x != null && x != stopAt && names.Count < 6; x = x.parent) names.Add(x.name);
            names.Reverse();
            return string.Join("/", names);
        }

        static string Sample(Texture2D shot, Camera cam, Vector3 world)
        {
            var sp = cam.WorldToScreenPoint(world);
            if (sp.z <= 0) return "(behind camera)";
            int cx = Mathf.RoundToInt(sp.x), cy = Mathf.RoundToInt(sp.y);
            Color sum = Color.clear; int k = 0;
            for (int dy = -2; dy <= 2; dy++)
                for (int dx = -2; dx <= 2; dx++)
                    if (cx + dx >= 0 && cx + dx < shot.width && cy + dy >= 0 && cy + dy < shot.height) { sum += shot.GetPixel(cx + dx, cy + dy); k++; }
            if (k == 0) return $"(off screen at px {cx},{cy})";
            var m = sum / k;
            return $"rgb({m.r * 255:F0},{m.g * 255:F0},{m.b * 255:F0}) px({cx},{cy})";
        }

        static string Describe(IEnumerable<Renderer> rends)
        {
            var probes = new List<ReflectionProbeBlendInfo>();
            var parts = new List<string>();
            foreach (var r in rends)
            {
                r.GetClosestReflectionProbes(probes);
                var m = r.sharedMaterial;
                var mf = r.GetComponent<MeshFilter>();
                parts.Add($"[{r.name} at {V(r.bounds.center)} size {V(r.bounds.size)} layer {r.gameObject.layer} reflUsage {r.reflectionProbeUsage} anchor {(r.probeAnchor != null ? r.probeAnchor.name : "-")} lightProbes {r.lightProbeUsage} " +
                          $"probes {{{string.Join(", ", probes.Select(p => p.probe.name + " " + p.weight.ToString("F2")))}}} inBox {{{string.Join(", ", ProbesContaining(r.bounds.center))}}} " +
                          $"material {(m != null ? m.name + "/" + (m.shader != null ? m.shader.name : "no shader") : "none")} " +
                          $"mesh {(mf != null && mf.sharedMesh != null ? mf.sharedMesh.name : "none")} scale {r.transform.lossyScale.ToString("F3")}]");
            }
            return string.Join(" ", parts);
        }

        static IEnumerable<string> ProbesContaining(Vector3 p) =>
            FindObjectsByType<ReflectionProbe>(FindObjectsSortMode.None)
                .Where(rp => rp.isActiveAndEnabled && rp.bounds.Contains(p)).Select(rp => rp.name + (rp.texture != null ? "" : "(no texture)"));

        static void LogLevelProbes(string when, Camera mainCam, Vector3? podPos)
        {
            PROcclusionRoom camRoom = null;
            try { foreach (var c in FindObjectsByType<PROcclusionCamera>(FindObjectsSortMode.None)) camRoom = c.currentRoom; } catch (Exception) { }
            var probes = FindObjectsByType<ReflectionProbe>(FindObjectsInactive.Include, FindObjectsSortMode.None);
            var campos = mainCam.transform.position;
            Log($"probes ({when}): {probes.Length} in the scene, {probes.Count(p => p.isActiveAndEnabled)} active; camera {V(campos)} in PROcclusion room " +
                $"{(camRoom != null ? camRoom.name + " #" + camRoom.index : "none")}; pod {(podPos.HasValue ? V(podPos.Value) : "-")}; rooms {PROcclusionRoom.rooms?.Count ?? 0}, visible {PROcclusionRoom.rooms?.Count(r => r != null && r.visible) ?? 0}");
            foreach (var rp in probes)
            {
                string owner = "-";
                try
                {
                    var ri = rp.GetComponentInParent<RoomInstance>(true);
                    owner = ri != null ? "room " + ri.name : "parent " + (rp.transform.parent != null ? rp.transform.parent.name : "-");
                }
                catch (Exception) { }
                string occ = "not occludable";
                var o = rp.GetComponent<PROccludableReflectionProbe>();
                if (o != null)
                    occ = "occludable in [" + string.Join(", ", (o.inRooms ?? new List<PROcclusionRoom>()).Select(r => r == null ? "null" : $"{r.name} #{r.index} visible {r.visible}")) + "]";
                var t = rp.texture;
                var b = rp.bounds;
                Log($"  probe {rp.name} ({owner}): GO active {rp.gameObject.activeInHierarchy} enabled {rp.enabled} mode {rp.mode} " +
                    $"texture {(t != null ? t.name + " " + t.width : "none")} box {V(b.center)}/{V(b.size)} importance {rp.importance} blend {rp.blendDistance:F2}; {occ}; " +
                    $"contains camera {b.Contains(campos)}{(podPos.HasValue ? ", contains pod " + b.Contains(podPos.Value) : "")}");
            }
        }

        void Scan()
        {
            var rends = FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None)
                .Where(r => r.name == "round display" || r.name == "proxy Renderer" || (r.sharedMaterial != null && (r.sharedMaterial.name.StartsWith("Casing_") || r.sharedMaterial.name.StartsWith("Bullet_"))))
                .Where(r => r.enabled && r.gameObject.activeInHierarchy)
                .Where(r => r.name != "proxy Renderer" || (r.sharedMaterial != null && (r.sharedMaterial.name.StartsWith("Casing_") || r.sharedMaterial.name.StartsWith("Bullet_"))))
                .Take(24).ToList();
            var cam = Camera.main;
            PROcclusionRoom camRoom = null;
            try { foreach (var c in FindObjectsByType<PROcclusionCamera>(FindObjectsSortMode.None)) camRoom = c.currentRoom; } catch (Exception) { }
            Log($"scan: scene {UnityEngine.SceneManagement.SceneManager.GetActiveScene().name}, camera {(cam != null ? V(cam.transform.position) : "-")} room {(camRoom != null ? camRoom.name : "none")}, " +
                $"{rends.Count} round renderer(s), active reflection probes {FindObjectsByType<ReflectionProbe>(FindObjectsSortMode.None).Count(rp => rp.isActiveAndEnabled)}, " +
                $"default reflection {RenderSettings.defaultReflectionMode} {(RenderSettings.customReflectionTexture != null ? RenderSettings.customReflectionTexture.name : "none")}");
            foreach (var r in rends) Log("  " + Describe(new[] { (Renderer)r }) + $" path {Path(r.transform, null)}");
        }
    }
}
