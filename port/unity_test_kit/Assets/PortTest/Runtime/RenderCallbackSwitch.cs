using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
using UnityEngine.Rendering;

namespace PortTest
{
    // T3 bisection aid: -porttest-list-render-callbacks logs every RenderPipelineManager subscriber
    // (begin/endCameraRendering, begin/endContextRendering) as "Type.Method"; -porttest-drop-render-callbacks A,B,...
    // removes the subscribers whose "Type.Method" contains one of the strings. Checked every frame (subscribers that
    // register late are caught too). Reflection on the events' backing fields (Mono player).
    public sealed class RenderCallbackSwitch : MonoBehaviour
    {
        static readonly string[] Events = { "beginContextRendering", "endContextRendering", "beginCameraRendering", "endCameraRendering" };

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        string[] patterns;
        bool list;
        readonly HashSet<string> reported = new HashSet<string>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var arg = Arg("-porttest-drop-render-callbacks");
            bool list = Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-list-render-callbacks") >= 0;
            if (arg == null && !list) return;
            var go = new GameObject("PortTest.RenderCallbackSwitch");
            DontDestroyOnLoad(go);
            var s = go.AddComponent<RenderCallbackSwitch>();
            s.patterns = arg == null ? Array.Empty<string>() : arg.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
            s.list = list;
            Debug.Log("[PortTest] render callback switch: dropping " + string.Join(", ", s.patterns));
        }

        void LateUpdate()
        {
            foreach (var ev in Events)
            {
                var field = typeof(RenderPipelineManager).GetField(ev, BindingFlags.NonPublic | BindingFlags.Static);
                if (field == null) { if (reported.Add("?" + ev)) Debug.Log("[PortTest] render callback switch: no field " + ev); continue; }
                var d = field.GetValue(null) as Delegate;
                if (d == null) continue;
                Delegate kept = d;
                foreach (var h in d.GetInvocationList())
                {
                    string name = (h.Method.DeclaringType?.FullName ?? "?") + "." + h.Method.Name;
                    bool match = false;
                    foreach (var p in patterns) if (name.Contains(p)) { match = true; break; }
                    if (match) kept = Delegate.Remove(kept, h);
                    if ((match || list) && reported.Add(ev + "/" + name))
                        Debug.Log($"[PortTest] render callback {(match ? "DROPPED " : "")}{ev}: {name}");
                }
                if (!ReferenceEquals(kept, d)) field.SetValue(null, kept);
            }
        }
    }
}
