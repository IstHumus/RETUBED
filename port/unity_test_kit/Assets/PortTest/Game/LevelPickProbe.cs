using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Footlong;
using Footlong.Content;
using UnityEngine;

namespace PortTest
{
    // -porttest-levelpick (desktop): how the game picks the level of each campaign stage. A stage has one base level
    // (weight 1) and may have variants, each with its own weight, that join the draw once unlocked (a flag, or a play
    // count and player level). Prints every stage's levels with those numbers from the game's data, the share each
    // would get with everything unlocked, and what 4000 different seeds actually pick with this profile's unlocks.
    // Logs "[PortTest] levelpick: ...".
    public sealed class LevelPickProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-levelpick") < 0) return;
            var go = new GameObject("PortTest.LevelPickProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<LevelPickProbe>();
        }

        static void Log(string s) => Debug.Log("[PortTest] levelpick: " + s);

        static string Name(FacilityLevel l) => l != null ? l.name : "(none)";

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null && Time.realtimeSinceStartup - t0 < 90f) yield return null;
            t0 = Time.realtimeSinceStartup;
            FacilityCampaign[] campaigns = null;
            while (Time.realtimeSinceStartup - t0 < 30f)
            {
                campaigns = Resources.FindObjectsOfTypeAll<FacilityCampaign>();
                if (campaigns.Length > 0) break;
                yield return null;
            }
            if (campaigns == null || campaigns.Length == 0) { Log("GAP: no FacilityCampaign loaded in this scene"); yield break; }
            const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
            var stageType = typeof(FacilityBiome.Stage);
            FieldInfo fLevel = stageType.GetField("level", F), fHas = stageType.GetField("hasVariations", F), fVariants = stageType.GetField("levelVariants", F);
            foreach (var campaign in campaigns)
            {
                Log($"campaign '{campaign.name}': {campaign.biomes.Length} biomes");
                for (int b = 0; b < campaign.biomes.Length; b++)
                {
                    FacilityBiome biome = null;
                    try { biome = campaign.biomes[b].GetAsset(); } catch (Exception ex) { Log($"  biome {b}: not loadable: {ex.Message}"); }
                    if (biome == null) continue;
                    for (int s = 0; s < biome.stages.Length; s++)
                    {
                        var stage = biome.stages[s];
                        string line = $"  {biome.name} stage {s + 1}: ";
                        try
                        {
                            var baseLevel = ((ExternalReference<FacilityLevel>)fLevel.GetValue(stage)).GetAsset();
                            bool has = (bool)fHas.GetValue(stage);
                            var variants = fVariants.GetValue(stage) as Array;
                            line += $"base {Name(baseLevel)} (weight 1)";
                            float total = 1f;
                            var parts = new List<string>();
                            if (has && variants != null)
                            {
                                foreach (object v in variants)
                                {
                                    var vt = v.GetType();
                                    var lv = ((ExternalReference<FacilityLevel>)vt.GetField("level", F).GetValue(v)).GetAsset();
                                    float w = (float)vt.GetField("probabilityWeight", F).GetValue(v);
                                    int plays = (int)vt.GetField("minPlayCount", F).GetValue(v), lvl = (int)vt.GetField("minPlayerLevel", F).GetValue(v);
                                    var flagRef = (ExternalReference<FacilityFlagDef>)vt.GetField("altUnlockFlag", F).GetValue(v);
                                    string flag = "no flag";
                                    try { if (flagRef.TryGetAsset(out FacilityFlagDef fd) && fd != null) flag = $"flag {fd.name} = {FlagManager.GetFlagValue(fd)}"; } catch (Exception) { flag = "flag unreadable"; }
                                    total += w;
                                    parts.Add($"{Name(lv)} weight {w:0.###} (needs {plays} plays of the base and player level {lvl}, or {flag})");
                                }
                            }
                            if (parts.Count > 0) line += "; variants: " + string.Join("; ", parts) + $"; with everything unlocked the base comes up {100f / total:0.#}% of the time";
                            else line += "; no variants";
                            // what this profile's unlocks give over many seeds
                            var counts = new Dictionary<string, int>();
                            var rng = new System.Random(12345);
                            const int n = 4000;
                            for (int i = 0; i < n; i++)
                            {
                                string picked = Name(stage.GetLevel(rng.Next()));
                                counts[picked] = counts.TryGetValue(picked, out int c) ? c + 1 : 1;
                            }
                            var shares = new List<string>();
                            foreach (var kv in counts) shares.Add($"{kv.Key} {100f * kv.Value / n:0.#}%");
                            line += $" | picked over {n} seeds with this profile: " + string.Join(", ", shares);
                        }
                        catch (Exception ex)
                        {
                            line += "could not be read: " + ex.GetType().Name + ": " + ex.Message;
                        }
                        Log(line);
                    }
                }
            }
            Log("done");
        }
    }
}
