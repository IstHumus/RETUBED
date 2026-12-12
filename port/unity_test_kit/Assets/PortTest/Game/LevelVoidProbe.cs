using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.PCG;
using UnityEngine;

namespace PortTest
{
    // -porttest-level-void <level> <seed>  with  -porttest-facility -porttest-facility-mode free
    //   Generates exactly that level with exactly that seed in a real Facility run, then reports what was built.
    //   <level>: an FLevel_* asset name (FLevel_Bunker1_UpperReach ...) or an extref; <seed>: the level-generation seed the
    //   game logs ("[Facility] Beginning level generation of <level> and seed <seed>").
    //   -porttest-level-void-weather keep   keep the free-play screen's weather (default: none, as in the user's run)
    //   -porttest-level-void-radius N        cells around the start room listed in detail (default 12)
    //
    // How the seed is forced: for a single-level (free-play) run the level seed IS FacilityRun.seed (FacilityRun ctor:
    // singleLevel.seed = seed; GetCurrentLevelSeed() returns seed), and Facility.Start copies it to the generator
    // (levelGen.seed = Run.GetCurrentLevelSeed()) just before Generate. The game's own way to choose it is the free-play
    // seed field (config.seed = text.DeterministicHash()), which would need a text hashing to the wanted value; instead
    // the probe sets Run.seed / Run.singleLevel.seed (and, for a campaign run, the current level's seed) on the frame the
    // run object appears, before the Facility scene's Start. The layout depends only on the level asset and that seed.
    //
    // Report, after the generator says Done (lines "[PortTest] level-void: ..."):
    //   room  <i> <profile> grid (x,y) v<vertical> instance yes/NO active yes/no renderers r/e colliders c world (x,y,z) dist d
    //   chunk <layer>/<i> <tileset> bounds .. mesh <vertices|NONE> tiles t colliders c
    //   corrupt <layer> (x,y): GridValue <v> with connection bits <edges>  - a cell that carries hall connections (only
    //          WriteHallway sets 0xF0) but is not a Hallway cell: the #226 defect (FixHallTransitions wrote a neighbor's
    //          GridValue into it), so PopulateHallTiles built nothing there
    //   nofloor <layer> (x,y) <GridValue> dist d - a Hallway cell (or a cell with hall connections) with no collider within
    //          4 m below its center + 2 m (Physics.Raycast, triggers ignored)
    //   door <room> entrance <i> open yes/no cell (x,y) floor yes/NO
    //   SUMMARY rooms R (no instance a, inactive b), hall chunks H (no mesh m), hall cells C (no floor f), corrupt k,
    //          doors D (no floor g)
    // Oracle: the floor checks are physics queries on the built scene (independent of the generator's own bookkeeping);
    // "corrupt" uses the grid invariant that connection bits only exist on hall cells. With #226 applied "corrupt" and
    // "Creating hall chunk with no mesh data!" should both be 0.
    public sealed class LevelVoidProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        static readonly Dictionary<string, string> Levels = new Dictionary<string, string>
        {
            { "FLevel_Bunker1_UpperReach", "extref://footlong.base/FLevel_Bunker1_UpperReach" },
            { "FLevel_Bunker1_InfectedReach", "extref://footlong.base/FacilityLevel/FLevel_Bunker1_InfectedReach" },
            { "FLevel_Bunker2_Offices", "extref://footlong.base/FLevel_Bunker2_Offices" },
            { "FLevel_Bunker3_Warehouses", "extref://footlong.base/FLevel_Bunker3_Warehouses" },
            { "FLevel_Bunker4_Habs", "extref://footlong.base/FacilityLevel/FLevel_Bunker4_Habs" },
            { "FLevel_Bunker5_Stilts", "extref://footlong.base/FacilityLevel/FLevel_Bunker5_Stilts" },
            { "FLevel_Bunker6_Bridge", "extref://footlong.base/FacilityLevel/FLevel_Bunker6_Bridge" },
        };

        static string[] Args => Environment.GetCommandLineArgs();

        static string Arg(string name, int k = 1)
        {
            var a = Args;
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + k < a.Length ? a[i + k] : null;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Args, "-porttest-level-void") < 0) return;
            var go = new GameObject("PortTest.LevelVoidProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<LevelVoidProbe>();
        }

        static void Log(string s) => Debug.Log("[PortTest] level-void: " + s);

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

        IEnumerator Start()
        {
            string levelArg = Arg("-porttest-level-void"), seedArg = Arg("-porttest-level-void", 2);
            if (levelArg == null || seedArg == null || !int.TryParse(seedArg, out int seed)) { Log("usage: -porttest-level-void <level> <seed>"); yield break; }
            string refId = levelArg.StartsWith("extref://") ? levelArg : (Levels.TryGetValue(levelArg, out var r) ? r : null);
            if (refId == null) { Log("unknown level " + levelArg); yield break; }
            bool keepWeather = Arg("-porttest-level-void-weather") == "keep";
            int radius = int.TryParse(Arg("-porttest-level-void-radius"), out int rr) ? rr : 12;

            // 1. the free-play screen's level, until the run exists; then the seed (and weather) on the run object
            FacilityLevel level = null;
            float t0 = Time.realtimeSinceStartup;
            bool forcedLevel = false;
            while (Facility.Run == null)
            {
                if (Time.realtimeSinceStartup - t0 > 400f) { Log("no run within 400 s"); yield break; }
                if (level == null) { try { ExternalReference<FacilityLevel>.Create(refId).TryGetAsset(out level); } catch (Exception) { level = null; } }
                var screen = FindFirstObjectByType<FacilityFreePlayScreen>();
                if (level != null && screen != null && screen.isActiveAndEnabled && !ReferenceEquals(Get(screen, "_level"), level))
                {
                    SetField(screen, "_level", level);
                    if (!forcedLevel) Log($"forced free-play level {level.name} ({refId})");
                    forcedLevel = true;
                }
                yield return null;
            }
            var run = Facility.Run;
            try
            {
                if (run.config.isMultiLevelRun)
                {
                    var cur = run.GetCurrentLevel();
                    cur.seed = seed;
                    if (!keepWeather) cur.weather = ExternalReference.Empty;
                    Log($"campaign run: current level {cur.level} seed forced to {seed}");
                }
                else
                {
                    run.seed = seed;
                    if (run.singleLevel != null)
                    {
                        run.singleLevel.seed = seed;
                        if (!keepWeather) run.singleLevel.weather = ExternalReference.Empty;
                    }
                    Log($"single-level run: level {run.singleLevel?.level} seed forced to {seed}, weather {(keepWeather ? "kept" : "none")}");
                }
            }
            catch (Exception e) { Log("forcing the seed threw " + e); yield break; }

            // 2. the generator
            t0 = Time.realtimeSinceStartup;
            GridLevelGenerator gen = null;
            while (Time.realtimeSinceStartup - t0 < 240f)
            {
                gen = FindFirstObjectByType<GridLevelGenerator>();
                if (gen != null && gen.DoneGenerating) break;
                yield return null;
            }
            if (gen == null || !gen.DoneGenerating) { Log($"generation not done after 240 s (status {(gen != null ? gen.status + " '" + gen.statusText + "'" : "no generator")})"); yield break; }
            Log($"generation done, generator seed {gen.seed}");
            // let the player spawn and physics settle (colliders of instantiated rooms register on the next physics step)
            for (int i = 0; i < 120; i++) yield return null;
            yield return new WaitForFixedUpdate();
            try { Report(gen, radius); }
            catch (Exception e) { Log("report threw " + e); }
        }

        static bool Floor(Vector3 top, out RaycastHit hit) =>
            Physics.Raycast(top, Vector3.down, out hit, 4f, ~0, QueryTriggerInteraction.Ignore);

        void Report(GridLevelGenerator gen, int radius)
        {
            GeneratedLevel level = gen.level;
            LevelLayout layout = level.layout;
            float cell = level.profile.cellSize;

            // start: the first room of the layout (every creator adds its start room first)
            RoomPlan start = layout.rooms.Count > 0 ? layout.rooms[0] : null;
            Vector2 startCenter = Vector2.zero;
            if (start != null) { var b = start.Bounds2D; startCenter = new Vector2((b.Min.x + b.Max.x) * 0.5f, (b.Min.y + b.Max.y) * 0.5f); }
            float Dist(int x, int y) => Vector2.Distance(new Vector2(x, y), startCenter);

            // rooms
            int noInstance = 0, inactive = 0, doors = 0, doorsNoFloor = 0;
            for (int i = 0; i < layout.rooms.Count; i++)
            {
                var room = layout.rooms[i];
                string name = room.profile != null ? room.profile.name : "(no profile)";
                var inst = room.instance;
                if (inst == null) noInstance++;
                else if (!inst.gameObject.activeInHierarchy) inactive++;
                int rends = 0, enabled = 0, cols = 0;
                if (inst != null)
                {
                    foreach (var rd in inst.GetComponentsInChildren<Renderer>(true)) { rends++; if (rd.enabled && rd.gameObject.activeInHierarchy) enabled++; }
                    cols = inst.GetComponentsInChildren<Collider>(true).Count(c => !c.isTrigger);
                }
                var b = room.Bounds2D;
                Log($"room {i} {name} grid ({room.position.x},{room.position.y}) v{room.verticalPosition} instance {(inst != null ? "yes" : "NO")} active {(inst != null && inst.gameObject.activeInHierarchy ? "yes" : "no")} renderers {rends}/{enabled} colliders {cols} world {(inst != null ? inst.transform.position.ToString("F1") : "-")} bounds ({b.Min.x},{b.Min.y})-({b.Max.x},{b.Max.y}) dist {Dist((b.Min.x + b.Max.x) / 2, (b.Min.y + b.Max.y) / 2):F0}");
                if (room.profile != null && room.profile.entrances != null)
                {
                    for (int e = 0; e < room.profile.entrances.Length; e++)
                    {
                        bool open = room.entrancesOpen != null && e < room.entrancesOpen.Length && room.entrancesOpen[e];
                        if (!open) continue;
                        Vector2Int c = room.GetEntranceCoord(room.profile.entrances[e]);
                        int vp = room.verticalPosition + room.profile.entrances[e].verticalPosition;
                        bool floor = Floor(new Vector3(c.x * cell, vp * cell + 2f, c.y * cell), out _);
                        doors++; if (!floor) doorsNoFloor++;
                        if (!floor || Dist(c.x, c.y) <= radius) Log($"door {name} entrance {e} open yes cell ({c.x},{c.y}) v{vp} floor {(floor ? "yes" : "NO")}");
                    }
                }
            }

            // hall chunks and cells, per layer
            int chunks = 0, noMesh = 0, hallCells = 0, noFloor = 0, corrupt = 0;
            for (int li = 0; li < level.layers.Length; li++)
            {
                var layer = level.layers[li];
                var grid = layer.grid;
                var hallChunks = Get(layer, "hallChunks") as List<HallChunk>;
                if (hallChunks != null)
                {
                    for (int ci = 0; ci < hallChunks.Count; ci++)
                    {
                        var ch = hallChunks[ci];
                        chunks++;
                        Mesh m = ch.meshFilter != null ? ch.meshFilter.sharedMesh : null;
                        int tiles = ch.gameObject != null ? ch.gameObject.transform.childCount : 0;
                        int cols = ch.gameObject != null ? ch.gameObject.GetComponentsInChildren<Collider>(true).Count(c => !c.isTrigger) : 0;
                        if (m == null) noMesh++;
                        float d = Dist((ch.bounds.Min.x + ch.bounds.Max.x) / 2, (ch.bounds.Min.y + ch.bounds.Max.y) / 2);
                        if (m == null || d <= radius)
                            Log($"chunk {li}/{ci} {(ch.hallTileset != null ? ch.hallTileset.name : "-")} bounds ({ch.bounds.Min.x},{ch.bounds.Min.y})-({ch.bounds.Max.x},{ch.bounds.Max.y}) mesh {(m != null ? m.vertexCount.ToString() : "NONE")} tiles {tiles} colliders {cols} dist {d:F0}");
                    }
                }
                for (int x = grid.min.x; x <= grid.max.x; x++)
                {
                    for (int y = grid.min.y; y <= grid.max.y; y++)
                    {
                        Cell c = grid.ReadCell(x, y);
                        bool hall = c.value == GridValue.Hallway;
                        bool conn = (c.edges & 0xF0) != 0;
                        if (conn && !hall)
                        {
                            corrupt++;
                            Log($"corrupt {li} ({x},{y}): GridValue {c.value} with connection bits 0x{c.edges:X2} dist {Dist(x, y):F0}");
                        }
                        if (!hall && !conn) continue;
                        hallCells++;
                        bool floor = Floor(new Vector3(x * cell, layer.verticalPosition * cell + 2f, y * cell), out _);
                        if (!floor)
                        {
                            noFloor++;
                            Log($"nofloor {li} ({x},{y}) {c.value} edges 0x{c.edges:X2} dist {Dist(x, y):F0}");
                        }
                    }
                }
            }
            Log($"SUMMARY rooms {layout.rooms.Count} (no instance {noInstance}, inactive {inactive}), hall chunks {chunks} (no mesh {noMesh}), hall cells {hallCells} (no floor {noFloor}), corrupt {corrupt}, doors {doors} (no floor {doorsNoFloor})");
        }
    }
}
