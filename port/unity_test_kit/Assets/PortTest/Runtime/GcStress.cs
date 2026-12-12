using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.LowLevel;

namespace PortTest
{
    // Memory-corruption hunting (T3): with -porttest-gcstress the player forces a full, blocking garbage collection at
    // the start of every player-loop phase (Initialization, EarlyUpdate, FixedUpdate, PreUpdate, Update,
    // PreLateUpdate, PostLateUpdate) and logs "[PortTest] gc <frame> <phase>" before each one. A corrupted managed heap
    // then crashes in the collection right after the phase that corrupted it: the last "[PortTest] gc" line in the
    // player log names the phase (and frame), and the log lines just before it show what ran there.
    // -porttest-gcstress-sub additionally collects before every sub-system of every phase.
    public static class GcStress
    {
        static bool HasFlag(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterAssembliesLoaded)]
        static void Install()
        {
            if (!HasFlag("-porttest-gcstress")) return;
            bool sub = HasFlag("-porttest-gcstress-sub");
            var root = PlayerLoop.GetCurrentPlayerLoop();
            var phases = new List<PlayerLoopSystem>(root.subSystemList);
            for (int i = 0; i < phases.Count; i++)
            {
                var phase = phases[i];
                string phaseName = phase.type != null ? phase.type.Name : "phase" + i;
                var list = new List<PlayerLoopSystem>();
                list.Add(Collector(phaseName));
                if (phase.subSystemList != null)
                {
                    foreach (var s in phase.subSystemList)
                    {
                        if (sub)
                            list.Add(Collector(phaseName + "." + (s.type != null ? s.type.Name : "?")));
                        list.Add(s);
                    }
                }
                phase.subSystemList = list.ToArray();
                phases[i] = phase;
            }
            root.subSystemList = phases.ToArray();
            PlayerLoop.SetPlayerLoop(root);
            Debug.Log("[PortTest] gc stress installed" + (sub ? " (per sub-system)" : ""));
        }

        sealed class Marker { }

        static PlayerLoopSystem Collector(string where)
        {
            return new PlayerLoopSystem
            {
                type = typeof(Marker),
                updateDelegate = () =>
                {
                    Debug.Log("[PortTest] gc " + Time.frameCount + " " + where);
                    GC.Collect();
                    GC.WaitForPendingFinalizers();
                }
            };
        }
    }
}
