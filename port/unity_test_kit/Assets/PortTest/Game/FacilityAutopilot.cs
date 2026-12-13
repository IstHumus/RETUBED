using System;
using System.Collections;
using System.IO;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.PCG;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // Starts a Facility run the way a player does, without a headset:
    //   -porttest-facility   in the Hub: page the Hub menu (HubMenuController.NextCard) until the Facility menu is
    //                        live (FacilityMenuNew.ReadyToLoadFacility), grind the player in that menu's grinder
    //                        (SosigGrinder.GrindPlayer -> onFinishGrindingPlayer -> EnteredGrinder -> Facility.StartRun
    //                        -> scene transition); then report the run, the level generator and the player, and take
    //                        4 screenshots (porttest_shots next to the log) after the level settles.
    //   -porttest-facility-tab N   0 campaign (default), 1 arcade, 2 daily.
    public sealed class FacilityAutopilot : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-facility") < 0) return;
            var go = new GameObject("PortTest.FacilityAutopilot");
            DontDestroyOnLoad(go);
            go.AddComponent<FacilityAutopilot>();
        }

        const BindingFlags F = BindingFlags.Instance | BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
        static void Log(string s) => Debug.Log("[PortTest] facility: " + s);

        // Hub mode of the vending machines (VendOS.InHubMode, set in VendOS.Start from the scene's game mode): the item
        // spawner shows the items a player has uploaded from chips only in Hub mode, so it must be on in the Hub and off
        // in a Facility run, as on Quest. Machines that have not started yet (inactive) are left out.
        static int hubPassed, hubFailed;
        static void HubMode(string where, bool want)
        {
            string mode = "none";
            GameModeDef gm = null;
            try { gm = SceneSettings.Current != null ? SceneSettings.Current.GameModeDef : null; if (gm != null) mode = gm.name; } catch (Exception) { mode = "?"; }
            // the machines that have started (their Start set InHubMode) ...
            var running = FindObjectsByType<Footlong.VendOS.VendOS>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            int right = running.Count(v => v.InHubMode == want);
            // ... and what any machine of this scene would decide when it starts: its own list of Hub game modes
            // against the scene's game mode, as VendOS.Start does (machines far from the player have not started)
            var any = FindObjectsByType<Footlong.VendOS.VendOS>(FindObjectsInactive.Include, FindObjectsSortMode.None);
            int asked = 0, would = 0;
            var field = typeof(Footlong.VendOS.VendOS).GetField("_hubModeDefs", BindingFlags.NonPublic | BindingFlags.Instance);
            foreach (var v in any)
            {
                var defs = field != null ? field.GetValue(v) as System.Collections.Generic.List<GameModeDef> : null;
                if (defs == null) continue;
                asked++;
                if (defs.Contains(gm) == want) would++;
            }
            if (running.Length == 0 && asked == 0) { Log($"hubmode: {where}: no vending machine in the scene to look at (game mode {mode})"); return; }
            bool ok = right == running.Length && would == asked;
            if (ok) hubPassed++; else hubFailed++;
            Debug.Log($"[PortTest] hubmode: {where}: game mode {mode}; Hub mode {(want ? "on" : "off")} on {right} of {running.Length} running vending machines, and by their own lists on {would} of {asked} in the scene: {(ok ? "PASS" : "FAIL")}");
        }
        static object Get(object o, string name)
        {
            var t = o.GetType();
            var f = t.GetField(name, F); if (f != null) return f.GetValue(o);
            var p = t.GetProperty(name, F); return p?.GetValue(o);
        }
        static int Arg(string name, int def)
        {
            var a = Environment.GetCommandLineArgs(); int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length && int.TryParse(a[i + 1], out int v) ? v : def;
        }
        static string V(Vector3 v) => $"({v.x:F1}, {v.y:F1}, {v.z:F1})";

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup, nextReport = t0 + 15f;
            FacilityPanel panel = null;
            while ((panel = FindFirstObjectByType<FacilityPanel>(FindObjectsInactive.Include)) == null || (Singleton<Player>.I == null && FindFirstObjectByType<Player>() == null))
            {
                if (Time.realtimeSinceStartup > nextReport)
                {
                    nextReport += 15f;
                    Log($"waiting: Facility panel {(panel != null)}, Player {(Singleton<Player>.I != null)}, grinders {FindObjectsByType<SosigGrinder>(FindObjectsInactive.Include, FindObjectsSortMode.None).Length}, scene {SceneManager.GetActiveScene().name}");
                }
                if (Time.realtimeSinceStartup - t0 > 240f) { Log("no Facility panel / Player within 240 s"); yield break; }
                yield return null;
            }
            for (int i = 0; i < 180; i++) yield return null;
            string mode = Environment.GetCommandLineArgs().SkipWhile(a => a != "-porttest-facility-mode").Skip(1).FirstOrDefault() ?? "campaign";
            Log($"Facility panel '{panel.name}' (active {panel.isActiveAndEnabled}); mode {mode}");
            if (!panel.gameObject.activeInHierarchy)
            {
                // the Hub shows the panel when the player walks up to it: activate it (and its parents) so the screens
                // run Start (FacilityCampaignScreen picks its default campaign and loadout there)
                var inactive = new System.Collections.Generic.List<string>();
                for (var t = panel.transform; t != null; t = t.parent)
                    if (!t.gameObject.activeSelf) { inactive.Add(t.name); t.gameObject.SetActive(true); }
                Log("activated: " + string.Join(" <- ", inactive));
                for (int i = 0; i < 30; i++) yield return null;
            }
            try
            {
                if (mode == "free") panel.GoToFreePlayScreen();
                else if (mode == "daily") panel.GoToDailyRunScreen();
                else panel.GoToCampaignScreen();
            }
            catch (Exception e) { Log("opening the screen threw " + e); yield break; }
            for (int i = 0; i < 60; i++) yield return null;
            var screen = Get(panel, "_currentScreen");
            object cfg = null;
            try { cfg = screen?.GetType().GetMethod("GetConfig")?.Invoke(screen, null); } catch (Exception e) { Log("GetConfig threw " + (e.InnerException ?? e)); }
            Log($"screen {(screen != null ? screen.GetType().Name : "none")}, config {(cfg != null ? $"mode {Get(cfg, "mode")}, campaign {Get(cfg, "campaign")}, loadout {Get(cfg, "loadout")}, level {Get(cfg, "singleLevel")}" : "NULL")}, destination {(Get(panel, "_destination") as UnityEngine.Object)?.name}");
            HubMode("Hub", true);
            string before = SceneManager.GetActiveScene().name;
            try { panel.GoToFacility(); } catch (Exception e) { Log("GoToFacility threw " + e); yield break; }
            Log($"grinding: {(bool)(Get(panel, "Grinding") ?? false)}");

            t0 = Time.realtimeSinceStartup;
            while (Facility.Run == null || SceneManager.GetActiveScene().name == before)
            {
                if (Time.realtimeSinceStartup - t0 > 60f) { Log($"no run / scene change within 60 s (run {(Facility.Run != null)}, scene {SceneManager.GetActiveScene().name})"); yield break; }
                yield return null;
            }
            Log($"run started (mode {Get(Facility.Run.config, "mode")}, seed {Get(Facility.Run, "seed")}); scene '{SceneManager.GetActiveScene().name}' after {Time.realtimeSinceStartup - t0:F1} s");

            // the level: generator state every 5 s for 60 s
            for (int k = 0; k < 12; k++)
            {
                for (float w = Time.realtimeSinceStartup + 5f; Time.realtimeSinceStartup < w;) yield return null;
                var gen = FindFirstObjectByType<GridLevelGenerator>();
                if (k == 5)
                {
                    // 30 s into the run: the level and its machines are there
                    HubMode("Facility run", false);
                    Debug.Log($"[PortTest] hubmode: {hubPassed} passed, {hubFailed} failed");
                }
                var p = Singleton<Player>.I;
                int rends = FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None).Length;
                int sosigs = FindObjectsByType<Footlong.Sosig>(FindObjectsSortMode.None).Length;
                Log($"t+{5 * (k + 1)} s: generator {(gen != null ? "present" : "none")}{(gen != null ? ", " + Describe(gen) : "")}; renderers {rends}, sosigs {sosigs}; player at {(p != null ? V(p.transform.position) : "-")}");
            }
            var cam = Camera.main;
            if (cam != null) yield return Shots(cam);
        }

        static string Describe(GridLevelGenerator gen)
        {
            var parts = new System.Collections.Generic.List<string>();
            parts.Add($"status={gen.status} text='{Get(gen, "statusText")}' done={gen.DoneGenerating}");
            var fac = FindFirstObjectByType<Facility>();
            if (fac != null) parts.Add($"facility state={Get(fac, "State")} spawned={Get(fac, "doneSpawningPlayer")} loadingRig={(Get(fac, "loadingRig") as GameObject)?.activeSelf}");
            foreach (var f in typeof(GridLevelGenerator).GetFields(F))
            {
                if (f.IsStatic) continue;
                var t = f.FieldType;
                if (t == typeof(bool) || t == typeof(int) || t.IsEnum)
                {
                    try { parts.Add($"{f.Name}={f.GetValue(gen)}"); } catch { }
                }
                else if (t == typeof(GridLightmap)) parts.Add($"{f.Name}={(f.GetValue(gen) != null ? "ok" : "NULL")}");
                if (parts.Count > 14) break;
            }
            return string.Join(" ", parts);
        }

        static IEnumerator Shots(Camera cam)
        {
            var dir = Path.Combine(Path.GetDirectoryName(Application.consoleLogPath) ?? ".", "porttest_shots");
            Directory.CreateDirectory(dir);
            var rt = new RenderTexture(1920, 1080, 24, RenderTextureFormat.ARGB32);
            var tex = new Texture2D(1920, 1080, TextureFormat.RGB24, false);
            var baseRot = cam.transform.rotation;
            string stamp = DateTime.Now.ToString("HHmmss");
            for (int i = 0; i < 4; i++)
            {
                cam.transform.rotation = baseRot * Quaternion.Euler(0, 90 * i, 0);
                yield return new WaitForEndOfFrame();
                var prev = cam.targetTexture; cam.targetTexture = rt; cam.Render(); cam.targetTexture = prev;
                var act = RenderTexture.active; RenderTexture.active = rt;
                tex.ReadPixels(new Rect(0, 0, 1920, 1080), 0, 0); tex.Apply();
                RenderTexture.active = act;
                File.WriteAllBytes(Path.Combine(dir, $"facility_{stamp}_{i}.png"), tex.EncodeToPNG());
            }
            cam.transform.rotation = baseRot;
            Log("screenshots: " + dir);
        }
    }
}
