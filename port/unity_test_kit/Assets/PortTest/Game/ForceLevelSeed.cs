// PORT (test kit): replay a level layout in a hand-played run.
//   -porttest-force-level <extref or FLevel_* name> <seed>
// Each time a new Facility run object appears (campaign or free play), the level it is about to generate is set to
// that level asset with that level-generation seed (the one the game logs: "[Facility] Beginning level generation of
// <level> and seed <seed>"). Same mechanism as LevelVoidProbe: the run object is changed on the frame it appears,
// before the Facility scene's Start copies the seed to the generator. Only the first level of each run is touched.
// The layout depends only on the level asset and this seed; loot rolled from other random sources may differ.
using System;
using System.Collections;
using UnityEngine;
using Footlong;
using Footlong.Content;

namespace PortTest
{
    public class ForceLevelSeed : MonoBehaviour
    {
        const string Flag = "-porttest-force-level";

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), Flag) < 0) return;
            var go = new GameObject("PortTest.ForceLevelSeed");
            DontDestroyOnLoad(go);
            go.AddComponent<ForceLevelSeed>();
        }

        static void Log(string s) => Debug.Log("[PortTest] force-level: " + s);

        IEnumerator Start()
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, Flag);
            if (i + 2 >= a.Length || !int.TryParse(a[i + 2], out int seed)) { Log("usage: " + Flag + " <level> <seed>"); yield break; }
            string refId = a[i + 1].StartsWith("extref://") ? a[i + 1] : "extref://footlong.base/" + a[i + 1];
            Log($"armed: {refId} seed {seed}");
            FacilityRun last = null;
            while (true)
            {
                var run = Facility.Run;
                if (run != null && !ReferenceEquals(run, last))
                {
                    last = run;
                    try
                    {
                        ExternalReference level = ExternalReference<FacilityLevel>.Create(refId);
                        var cur = run.GetCurrentLevel();
                        if (cur == null) Log("new run has no current level; nothing forced");
                        else
                        {
                            string was = $"{cur.level} seed {cur.seed}";
                            cur.level = level;
                            cur.seed = seed;
                            if (!run.config.isMultiLevelRun) run.seed = seed;
                            Log($"new run ({(run.config.isMultiLevelRun ? "campaign" : "single level")}): {was} -> {refId} seed {seed}");
                        }
                    }
                    catch (Exception e) { Log("forcing threw " + e); }
                }
                yield return null;
            }
        }
    }
}
