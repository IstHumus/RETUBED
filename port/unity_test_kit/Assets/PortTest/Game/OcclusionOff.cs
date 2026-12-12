using System;
using System.Reflection;
using Footlong.PROcclusion;
using UnityEngine;

namespace PortTest
{
    // -porttest-no-occlusion: switch the game's portal occlusion off (PROcclusionCamera disabled, every PROccludable's
    // renderers restored), checked once a second so objects spawned later are shown too. A diagnostic and a stopgap
    // while PROcclusionWorld.Cull is not recovered (it throws every frame, so nothing it hides is ever shown again).
    public sealed class OcclusionOff : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-no-occlusion") < 0) return;
            var go = new GameObject("PortTest.OcclusionOff");
            DontDestroyOnLoad(go);
            go.AddComponent<OcclusionOff>();
        }

        static readonly MethodInfo Restore = typeof(PROccludable).GetMethod("RestoreRendererStates", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
        float next;
        int reported;

        void LateUpdate()
        {
            if (Time.unscaledTime < next) return;
            next = Time.unscaledTime + 1f;
            int cams = 0, occl = 0;
            foreach (var c in FindObjectsByType<PROcclusionCamera>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                if (c.enabled) { c.enabled = false; cams++; }
            foreach (var o in FindObjectsByType<PROccludable>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
            {
                try { Restore?.Invoke(o, null); occl++; } catch { }
            }
            if (reported < 5 && (cams > 0 || occl > 0))
            {
                reported++;
                Debug.Log($"[PortTest] occlusion off: {cams} occlusion camera(s) disabled, {occl} occludable(s) restored");
            }
        }
    }
}
