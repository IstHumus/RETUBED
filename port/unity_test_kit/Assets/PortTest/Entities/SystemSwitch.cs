using System;
using System.Collections.Generic;
using Unity.Collections;
using Unity.Entities;
using UnityEngine;

namespace PortTest
{
    // T3 bisection aid: -porttest-disable-systems Name1,Name2,... turns off ECS systems (managed or unmanaged) in every
    // world whose debug name contains one of the given strings (case-sensitive substring, e.g. "ProjectilePhysicsMove"
    // or "Footlong.AI."). -porttest-list-systems logs every system's name. Applied after the scene loads and again for
    // the next few frames (systems created late are caught too). Compiled only where com.unity.entities is installed.
    public sealed class SystemSwitch : MonoBehaviour
    {
        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        static bool HasFlag(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        string[] patterns;
        bool list;
        int framesLeft = 10;
        readonly HashSet<string> reported = new HashSet<string>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var arg = Arg("-porttest-disable-systems");
            bool list = HasFlag("-porttest-list-systems");
            if (arg == null && !list) return;
            var go = new GameObject("PortTest.SystemSwitch");
            DontDestroyOnLoad(go);
            var s = go.AddComponent<SystemSwitch>();
            s.patterns = arg == null ? Array.Empty<string>() : arg.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
            s.list = list;
            Debug.Log("[PortTest] system switch: disabling systems matching " + string.Join(", ", s.patterns));
        }

        void Update()
        {
            if (framesLeft-- <= 0) { enabled = false; return; }
            foreach (var world in World.All)
            {
                if (!world.IsCreated) continue;
                using NativeArray<SystemHandle> handles = world.Unmanaged.GetAllSystems(Allocator.Temp);
                foreach (var h in handles)
                {
                    ref SystemState state = ref world.Unmanaged.ResolveSystemStateRef(h);
                    string name = state.DebugName.ToString();
                    bool match = false;
                    foreach (var p in patterns) if (name.Contains(p)) { match = true; break; }
                    if (match && state.Enabled) state.Enabled = false;
                    if ((match || list) && reported.Add(world.Name + "/" + name))
                        Debug.Log("[PortTest] system " + (match ? "DISABLED " : "") + world.Name + " / " + name);
                }
            }
        }
    }
}
