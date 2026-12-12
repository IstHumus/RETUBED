using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using System.Text;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace PortTest
{
    // -porttest-gap-continue: a DIAGNOSTIC mode, not how the game should run. Normally an unrecovered site
    // (__Rewind.Opaque / Effect / Reference) throws, which ends the method and hides every gap after it. With this flag
    // each recovered assembly's __Rewind.Handler is set, so the site is recorded and execution continues with a default
    // value. One session then shows every gap the session reaches, which orders the remaining recovery work by what a
    // player hits. Behavior after the first gap in a method is not the game's (defaults flow on), so use the run only
    // for the list:
    //   "[PortTest] gap: <assembly> | <method> | <what>"            at the first hit of each site
    //   "[PortTest] gap coverage: N sites, M hits ..."              every 30 s
    //   "[PortTest] gap coverage final" + one line per site with its hit count, at quit
    public static class GapCoverage
    {
        sealed class Site { public string Asm, Method, What; public long Hits; }

        sealed class TextCount { public int Count; public Site Last; }

        static readonly Dictionary<string, Site> Sites = new Dictionary<string, Site>();
        static readonly Dictionary<string, TextCount> ByText = new Dictionary<string, TextCount>();
        static readonly object Lock = new object();
        static long hits;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-gap-continue") < 0) return;
            int n = 0;
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies()) n += Hook(asm) ? 1 : 0;
            AppDomain.CurrentDomain.AssemblyLoad += (s, e) => Hook(e.LoadedAssembly);
            Application.quitting += Final;
            Debug.Log($"[PortTest] gap coverage: DIAGNOSTIC continue mode, handler installed in {n} assemblies");
            var go = new GameObject("PortTest.GapCoverage");
            UnityEngine.Object.DontDestroyOnLoad(go);
            go.AddComponent<Ticker>();
        }

        static bool Hook(Assembly asm)
        {
            try
            {
                var t = asm.GetType("__Rewind", false);
                var f = t?.GetField("Handler", BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Public);
                if (f == null) return false;
                string name = asm.GetName().Name;
                f.SetValue(null, (Action<string>)(what => Hit(name, what)));
                return true;
            }
            catch { return false; }
        }

        static void Hit(string asm, string what)
        {
            Site site; bool first = false;
            lock (Lock)
            {
                hits++;
                // a site is its text plus its caller (the same placeholder text appears in several methods). Walking the
                // stack on every hit would stall a gap that fires thousands of times a frame, so after 64 hits of one
                // text the hit is attributed to that text's most recent caller without a stack walk.
                string textKey = asm + "|" + what;
                if (ByText.TryGetValue(textKey, out var t) && t.Count >= 64)
                {
                    t.Last.Hits++;
                    return;
                }
                string method = Caller();
                string key = asm + "|" + method + "|" + what;
                if (!Sites.TryGetValue(key, out site))
                {
                    site = new Site { Asm = asm, Method = method, What = what };
                    Sites[key] = site; first = true;
                }
                site.Hits++;
                if (t == null) ByText[textKey] = t = new TextCount();
                t.Count++; t.Last = site;
            }
            if (first) Debug.Log($"[PortTest] gap: {site.Asm} | {site.Method} | {Short(site.What)}");
        }

        static string Caller()
        {
            // frames: Caller, Hit, the lambda, __Rewind.Fail, __Rewind.Opaque/Effect/Reference, then the game method
            var st = new StackTrace(false);
            for (int i = 0; i < st.FrameCount; i++)
            {
                var m = st.GetFrame(i).GetMethod();
                var dt = m?.DeclaringType;
                if (dt == null) continue;
                string tn = dt.FullName ?? dt.Name;
                if (tn == "__Rewind" || tn.StartsWith("__Rewind") || tn.StartsWith("PortTest.GapCoverage")) continue;
                return tn + "::" + m.Name;
            }
            return "?";
        }

        static string Short(string s) => s.Length <= 160 ? s : s.Substring(0, 160) + "...";

        static void Final()
        {
            var sb = new StringBuilder();
            List<Site> all;
            lock (Lock) all = Sites.Values.OrderByDescending(x => x.Hits).ToList();
            sb.AppendLine($"[PortTest] gap coverage final: {all.Count} sites, {hits} hits");
            foreach (var s in all) sb.AppendLine($"  {s.Hits,8}  {s.Asm} | {s.Method} | {Short(s.What)}");
            Debug.Log(sb.ToString());
        }

        sealed class Ticker : MonoBehaviour
        {
            float next = 30f;
            void Update()
            {
                if (Time.realtimeSinceStartup < next) return;
                next = Time.realtimeSinceStartup + 30f;
                int n; long h;
                lock (Lock) { n = Sites.Count; h = hits; }
                Debug.Log($"[PortTest] gap coverage: {n} sites, {h} hits so far");
            }
            void OnApplicationQuit() { }
        }
    }
}
