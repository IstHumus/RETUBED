using System;
using System.Threading;
using UnityEngine;

namespace PortTest
{
    // -porttest-watchdog [seconds]: if the main thread stops completing frames for that long (default 8 s), abort it
    // once (Mono's Thread.Abort): the ThreadAbortException is logged with the managed stack of the loop it was stuck
    // in - recovered code with a mis-decompiled loop condition hangs the player without any other trace. Test use only.
    public sealed class HangWatchdog : MonoBehaviour
    {
        static int frames;
        static Thread main;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(args, "-porttest-watchdog");
            if (i < 0) return;
            float limit = 8f;
            if (i + 1 < args.Length) float.TryParse(args[i + 1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out limit);
            if (limit <= 0f) limit = 8f;
            main = Thread.CurrentThread;
            var go = new GameObject("PortTest.HangWatchdog");
            DontDestroyOnLoad(go);
            go.AddComponent<HangWatchdog>();
            var t = new Thread(() => Watch(limit)) { IsBackground = true, Name = "PortTest.HangWatchdog" };
            t.Start();
            Debug.Log($"[PortTest] watchdog: aborting the main thread once if a frame takes over {limit:F0} s");
        }

        void Update() { Interlocked.Increment(ref frames); }

        static void Watch(float limit)
        {
            int last = -1; var since = DateTime.UtcNow; bool fired = false;
            while (true)
            {
                Thread.Sleep(250);
                int f = Volatile.Read(ref frames);
                if (f != last) { last = f; since = DateTime.UtcNow; continue; }
                if (fired || f == 0 || (DateTime.UtcNow - since).TotalSeconds < limit) continue;
                fired = true;
                Console.WriteLine($"[PortTest] watchdog: main thread stuck in frame {f} for {limit:F0} s - aborting it to get its stack");
                try { main.Abort(); } catch (Exception e) { Console.WriteLine("[PortTest] watchdog: abort failed: " + e); }
            }
        }
    }
}
