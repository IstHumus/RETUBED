using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Challenge.ChallengeSelection;
using Footlong.Content;
using Footlong.PCG;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // Work package async-gaps (port/REPAIRS.md #200-#206, #220-#225). Three independent switches:
    //
    //   -porttest-layouts [seed]        in the Hub (after boot): every Facility level's layout creator runs
    //                                   CreateLevelLayout(profile, seed, debugStep false) directly, the way
    //                                   GridLevelGenerator.GenerateAsync calls it, and is awaited (polled) for 600 frames.
    //                                   Default seeds 1, 2, 3 (or the one given). Levels: Bunker1..6, InfectedReach,
    //                                   Warehouses, Wishlist, BigRandom - controls (SimpleBranch, Linear2Layer, BigRandom)
    //                                   next to the repaired creators (Loop, Stilts, BunkerFinale, Bitmap, Habs #220).
    //                                   Wishlist and BigRandom are dev levels whose shipped content is incomplete: INFO only.
    //   -porttest-facility-level <name> with -porttest-facility -porttest-facility-mode free: the free-play screen's level
    //                                   is forced (its private _level, what GetConfig reads) until the run starts, so
    //                                   FacilityAutopilot runs a full generation of that level. <name> is an FLevel_* asset
    //                                   name (table below) or an extref.
    //   -porttest-challenge-cards       in a scene with the challenge carousel (-porttest-scene-ref
    //                                   extref://footlong.base/SceneDef_ChallengesRange): every ChallengeSelectionButton's
    //                                   Refresh() is awaited again and its badges are read.
    //
    // Oracle. Layouts: (1) the Awaitable completes and GetResult does not throw - before #200-#203 each repaired creator
    // threw Rewind's placeholder exception (NotSupportedException) on every seed; (2) invariants taken from the level
    // asset's own serialized parameters, not from the code under test: Stilts - rooms >= stiltRoomCount + 3 (start, end,
    // vendo, one per stilt) and layers == stiltRoomCount + 1; Loop - rooms >= loopRoomCount + 2 + (loopRoomCount - 2)
    // (ring, start, end, one end room per side path); BunkerFinale - exactly the three rooms start / lounge / end, all
    // distinct; Habs - 3 layers and rooms >= 8 + startBranchCount + endRoomCount; Bitmap - at least one Hallway cell, and every Hallway cell is a pixel of the level's bitmap whose red
    // channel is > 10, read here from the texture with GetPixels32 (the walk can only move onto such cells).
    // Facility level: the game's own "[Facility] Beginning level generation of <level>" line plus FacilityAutopilot's
    // "status=Done ... state=Playing" lines; this probe adds the creator type and, for the Wishlist level, HallLight.All
    // (PreBakeHallLighting's lights, #203). Challenge cards: Refresh completes without throwing (before #204 it threw at
    // its first step), and afterwards _locked.activeSelf == IsLocked (Refresh's own first visible effect).
    // Logs "[PortTest] async-gaps: PASS|FAIL <check> | <detail>" and "[PortTest] async-gaps: N passed, M failed".
    public sealed class AsyncGapsProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        static readonly string[,] Levels =
        {
            { "FLevel_Bunker1_UpperReach", "extref://footlong.base/FLevel_Bunker1_UpperReach" },
            { "FLevel_Bunker1_InfectedReach", "extref://footlong.base/FacilityLevel/FLevel_Bunker1_InfectedReach" },
            { "FLevel_Bunker2_Offices", "extref://footlong.base/FLevel_Bunker2_Offices" },
            { "FLevel_Bunker3_Warehouses", "extref://footlong.base/FLevel_Bunker3_Warehouses" },
            { "FLevel_Bunker4_Habs", "extref://footlong.base/FacilityLevel/FLevel_Bunker4_Habs" },
            { "FLevel_Bunker5_Stilts", "extref://footlong.base/FacilityLevel/FLevel_Bunker5_Stilts" },
            { "FLevel_Bunker6_Bridge", "extref://footlong.base/FacilityLevel/FLevel_Bunker6_Bridge" },
            { "FLevel_Wishlist", "extref://footlong.base/FLevel_Wishlist" },
            { "FLevel_Bunker_BigRandom", "extref://footlong.base/FLevel_Bunker_BigRandom" },
        };

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        static bool Has(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (!Has("-porttest-layouts") && !Has("-porttest-facility-level") && !Has("-porttest-challenge-cards")) return;
            var go = new GameObject("PortTest.AsyncGapsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<AsyncGapsProbe>();
        }

        int passed, failed;

        // Levels in no FacilityBiome (not reachable in the shipped game) whose content is incomplete in the shipped
        // container itself: Wishlist's bitmap texture (an internal asset of the container) is in no bundle
        // and not in the catalog's AssetToBundleMap; Wishlist and BigRandom name their hall tilesets by stale RefIds
        // (extref://footlong.base/HallT_Service, HallT_Transit; the assets are .../HallwayTileset/HallT_*). They fail
        // the same way on Quest, so they are reported as INFO and not counted.
        static readonly HashSet<string> DevLevels = new HashSet<string> { "FLevel_Wishlist", "FLevel_Bunker_BigRandom" };
        bool infoOnly;

        void Check(string what, bool ok, string detail = "")
        {
            string verdict;
            if (infoOnly) verdict = ok ? "INFO ok" : "INFO failed (dev level, broken in the shipped content too)";
            else { if (ok) passed++; else failed++; verdict = ok ? "PASS" : "FAIL"; }
            Debug.Log($"[PortTest] async-gaps: {verdict} {what}" + (detail.Length > 0 ? " | " + detail : ""));
        }

        // the innermost game frame of an exception, so a failure line says where it threw
        static string Where(Exception e)
        {
            var st = e.StackTrace ?? "";
            foreach (var line in st.Split('\n'))
                if (line.Contains("Footlong")) return " at " + line.Trim();
            return "";
        }

        static void Log(string s) => Debug.Log("[PortTest] async-gaps: " + s);

        static object Get(object o, string name)
        {
            for (var t = o.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, Any); if (f != null) return f.GetValue(o);
                var p = t.GetProperty(name, Any); if (p != null) return p.GetValue(o);
            }
            return null;
        }

        static void SetField(object o, string name, object value)
        {
            for (var t = o.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, Any);
                if (f != null) { f.SetValue(o, value); return; }
            }
            throw new MissingFieldException(o.GetType().Name, name);
        }

        static string RefFor(string nameOrRef)
        {
            if (nameOrRef.StartsWith("extref://")) return nameOrRef;
            for (int i = 0; i < Levels.GetLength(0); i++) if (Levels[i, 0] == nameOrRef) return Levels[i, 1];
            return null;
        }

        sealed class NoProgress : IProgress<float> { public void Report(float value) { } }

        IEnumerator Start()
        {
            if (Has("-porttest-facility-level")) StartCoroutine(ForceLevel());
            if (Has("-porttest-layouts")) yield return Layouts();
            if (Has("-porttest-challenge-cards")) yield return ChallengeCards();
            if (Has("-porttest-layouts") || Has("-porttest-challenge-cards")) Log($"{passed} passed, {failed} failed");
        }

        // ---- layouts --------------------------------------------------------------------------------------------
        IEnumerator Layouts()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null || FindFirstObjectByType<FacilityPanel>(FindObjectsInactive.Include) == null)
            {
                if (Time.realtimeSinceStartup - t0 > 300f) { Log("layouts: no Hub (Player + FacilityPanel) within 300 s"); yield break; }
                yield return null;
            }
            for (int i = 0; i < 120; i++) yield return null;
            string s = Arg("-porttest-layouts");
            int[] seeds = s != null && int.TryParse(s, out int one) ? new[] { one } : new[] { 1, 2, 3 };
            for (int i = 0; i < Levels.GetLength(0); i++)
                foreach (int seed in seeds)
                    yield return Layout(Levels[i, 0], Levels[i, 1], seed);
        }

        IEnumerator Layout(string name, string refId, int seed)
        {
            FacilityLevel level = null;
            LevelLayoutCreator creator = null;
            LevelProfile profile = null;
            Awaitable<LevelLayout> run = null;
            string what = $"layout {name} seed {seed}";
            infoOnly = DevLevels.Contains(name);
            try
            {
                if (!ExternalReference<FacilityLevel>.Create(refId).TryGetAsset(out level) || level == null) { Check(what, false, "level asset not found: " + refId); yield break; }
                creator = level.layout;
                if (creator == null) { Check(what, false, "no layout creator"); yield break; }
                profile = creator.profile.GetAsset();
                run = creator.CreateLevelLayout(profile, seed, false, new NoProgress());
            }
            catch (Exception e) { Check(what, false, $"{creator?.GetType().Name}: CreateLevelLayout threw synchronously: {e.GetType().Name}: {e.Message}{Where(e)}"); yield break; }
            what += $" ({creator.GetType().Name})";
            var awaiter = run.GetAwaiter();
            for (int f = 0; f < 600 && !awaiter.IsCompleted; f++) yield return null;
            if (!awaiter.IsCompleted) { Check(what, false, "not completed after 600 frames"); TryCleanup(creator); yield break; }
            LevelLayout layout;
            try { layout = awaiter.GetResult(); }
            catch (Exception e) { Check(what, false, $"threw {e.GetType().Name}: {e.Message}{Where(e)}"); TryCleanup(creator); yield break; }
            try { Verify(what, creator, layout); }
            catch (Exception e) { Check(what + " invariants", false, $"probe threw {e.GetType().Name}: {e.Message}"); }
            TryCleanup(creator);
        }

        static void TryCleanup(LevelLayoutCreator c) { try { c.Cleanup(); } catch (Exception e) { Log("Cleanup threw " + e.GetType().Name + ": " + e.Message); } }

        void Verify(string what, LevelLayoutCreator creator, LevelLayout layout)
        {
            if (layout == null) { Check(what, false, "result null"); return; }
            int rooms = layout.rooms?.Count ?? -1, layers = layout.layers?.Length ?? -1;
            string stats = $"{rooms} rooms, {layers} layers";
            switch (creator)
            {
                case LevelLayoutCreatorStilts _:
                {
                    int n = (int)Get(creator, "stiltRoomCount");
                    bool ok = rooms >= n + 3 && layers == n + 1 && Get(creator, "startRoom") != null && Get(creator, "endRoom") != null && Get(creator, "vendoRoom") != null;
                    Check(what, ok, $"{stats}; stiltRoomCount {n}: expect rooms >= {n + 3}, layers {n + 1}, start/end/vendo set");
                    break;
                }
                case LevelLayoutCreatorLoop _:
                {
                    int n = (int)Get(creator, "loopRoomCount");
                    int min = n + 2 + System.Math.Max(0, n - 2);
                    bool ok = rooms >= min && layers == 1 && Get(creator, "startRoom") != null && Get(creator, "endRoom") != null;
                    Check(what, ok, $"{stats}; loopRoomCount {n}: expect rooms >= {min}, 1 layer, start/end set");
                    break;
                }
                case LevelLayoutCreatorBunkerFinale _:
                {
                    object a = Get(creator, "startRoom"), b = Get(creator, "loungeRoom"), c = Get(creator, "endRoom");
                    bool ok = rooms == 3 && layers == 1 && a != null && b != null && c != null && a != b && b != c && a != c;
                    Check(what, ok, $"{stats}; expect 3 distinct rooms (start, lounge, end), 1 layer");
                    break;
                }
                case LevelLayoutCreatorHabs _:
                {
                    // start, vertical connector 0, hub, two side habs, two vertical connectors, end room = 8, plus the
                    // start branches and end habs (#220)
                    int sb = (int)Get(creator, "startBranchCount"), eh = (int)Get(creator, "endRoomCount");
                    int min = 8 + sb + eh;
                    bool ok = rooms >= min && layers == 3 && Get(creator, "startRoom") != null && Get(creator, "endRoom") != null;
                    Check(what, ok, $"{stats}; startBranchCount {sb}, endRoomCount {eh}: expect rooms >= {min}, 3 layers, start/end set");
                    break;
                }
                case LevelLayoutCreatorBitmap _:
                    VerifyBitmap(what, creator, layout, stats);
                    break;
                default:
                    Check(what, rooms > 0 && layers > 0, stats + " (control)");
                    break;
            }
        }

        void VerifyBitmap(string what, LevelLayoutCreator creator, LevelLayout layout, string stats)
        {
            var bitmapRef = (InternalReference<Texture2D>)Get(creator, "bitmapRef");
            var handle = bitmapRef.GetHandle();
            var tex = handle.Object;
            Color32[] px = tex.GetPixels32();
            int w = tex.width, h = tex.height;
            handle.Release();
            var grid = layout.layers[0].grid;
            int halls = 0, bad = 0;
            string firstBad = null;
            foreach (var c in grid.AllCoords())
            {
                if (grid.ReadCell(c).value != GridValue.Hallway) continue;
                halls++;
                bool fill = c.x >= 0 && c.y >= 0 && c.x < w && c.y < h && px[c.x + w * c.y].r > 10;
                if (!fill) { bad++; if (firstBad == null) firstBad = c.ToString(); }
            }
            Check(what, halls > 0 && bad == 0, $"{stats}; {halls} hallway cells, {bad} outside the bitmap's red > 10 pixels{(firstBad != null ? " (first " + firstBad + ")" : "")}; bitmap {w}x{h}");
        }

        // ---- forced free-play level -----------------------------------------------------------------------------
        IEnumerator ForceLevel()
        {
            string want = Arg("-porttest-facility-level");
            string refId = want != null ? RefFor(want) : null;
            if (refId == null) { Log("facility-level: unknown level " + want); yield break; }
            FacilityLevel level = null;
            float t0 = Time.realtimeSinceStartup;
            bool forced = false;
            while (Facility.Run == null)
            {
                if (Time.realtimeSinceStartup - t0 > 400f) { Log("facility-level: no run within 400 s"); yield break; }
                if (level == null)
                {
                    try { ExternalReference<FacilityLevel>.Create(refId).TryGetAsset(out level); } catch (Exception) { level = null; }
                }
                var screen = FindFirstObjectByType<FacilityFreePlayScreen>();
                if (level != null && screen != null && screen.isActiveAndEnabled && !ReferenceEquals(Get(screen, "_level"), level))
                {
                    SetField(screen, "_level", level);
                    if (!forced) Log($"facility-level: forced {level.name} ({refId}), layout creator {level.layout?.GetType().Name}");
                    forced = true;
                }
                yield return null;
            }
            Log($"facility-level: run started, single level {Get(Facility.Run.config, "singleLevel")}");
            t0 = Time.realtimeSinceStartup;
            GridLevelGenerator gen = null;
            while (Time.realtimeSinceStartup - t0 < 180f)
            {
                gen = FindFirstObjectByType<GridLevelGenerator>();
                if (gen != null && gen.DoneGenerating) break;
                yield return null;
            }
            if (gen == null || !gen.DoneGenerating) { Log($"facility-level: generation not done after 180 s (status {(gen != null ? gen.status.ToString() + " '" + gen.statusText + "'" : "no generator")})"); yield break; }
            var creator = level?.layout;
            Log($"facility-level: generation done after {Time.realtimeSinceStartup - t0:F1} s; creator {creator?.GetType().Name}; HallLight.All {HallLight.All?.Count ?? -1}");
        }

        // ---- challenge cards ------------------------------------------------------------------------------------
        IEnumerator ChallengeCards()
        {
            float t0 = Time.realtimeSinceStartup;
            ChallengeSelectionButton[] cards = null;
            while (true)
            {
                cards = FindObjectsByType<ChallengeSelectionButton>(FindObjectsInactive.Include, FindObjectsSortMode.None)
                    .Where(b => b.Challenge != null).ToArray();
                if (cards.Length > 0) break;
                if (Time.realtimeSinceStartup - t0 > 300f) { Log($"challenge-cards: no ChallengeSelectionButton with a challenge within 300 s (scene {SceneManager.GetActiveScene().name})"); yield break; }
                yield return null;
            }
            for (int i = 0; i < 120; i++) yield return null;
            Log($"challenge-cards: {cards.Length} cards in scene {SceneManager.GetActiveScene().name}");
            foreach (var card in cards)
            {
                string what = $"challenge card '{card.Challenge.title}'";
                Awaitable run;
                try { run = card.Refresh(); }
                catch (Exception e) { Check(what, false, $"Refresh threw synchronously {e.GetType().Name}: {e.Message}"); continue; }
                var awaiter = run.GetAwaiter();
                for (int f = 0; f < 120 && !awaiter.IsCompleted; f++) yield return null;
                if (!awaiter.IsCompleted) { Check(what, false, "Refresh not completed after 120 frames"); continue; }
                try { awaiter.GetResult(); }
                catch (Exception e) { Check(what, false, $"Refresh threw {e.GetType().Name}: {e.Message}"); continue; }
                bool locked = (bool)Get(card, "IsLocked");
                var lockedGo = Get(card, "_locked") as GameObject;
                string badges = string.Join(" ", new[] { "_unlocked", "_completed", "_bronze", "_silver", "_gold" }
                    .Select(n => (Get(card, n) as GameObject) is GameObject g && g.activeSelf ? n.TrimStart('_') : null).Where(n => n != null));
                Check(what, lockedGo != null && lockedGo.activeSelf == locked, $"locked {locked}; shown: {(badges.Length > 0 ? badges : "-")}");
            }
        }
    }
}
