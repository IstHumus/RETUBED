using System;
using System.Reflection;
using Footlong;
using UnityEngine;
using UnityEngine.Scripting;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // wp-hitch (A): the GC bursts after a scene load. HitchProbe (2026-12-08, cold and warm, both passes): 0.6-1.5 s
    // after every scene activation one frame of 150-320 ms with 5-9 GC collections in it (GC max generation 0 =
    // Boehm, incremental, gc-max-time-slice=3 as in the Quest boot.config); the GC.Collect marker itself is only
    // 12-13 ms of such a frame, the rest is the allocation-driven marking Boehm does inline when allocations outrun
    // the 3 ms incremental slices (the Hub's burst frame is the one that logs the work-order / conversation set-up:
    // "GetStoryWorkOrders ...", SosigNPCConversationRuntime). No explicit GC.Collect or UnloadUnusedAssets runs there
    // (the only ones in the recovered code: GridLevelGenerator (Facility) and I2 ResourceManager); the scene load's own
    // "Unloading N unused Assets" is in the activation frame, under the loading screen. The Quest build has the same
    // GC set-up and runs the same code, so the burst is the game's; the port only changes WHEN the GC work is done:
    //   from each Single scene activation, automatic collection is off (GarbageCollector.GCMode = Manual) for
    //   -porttest-gc-window seconds (default 0 = OFF since round 4; 3 was used for the tests) or until the Mono heap grew by -porttest-gc-window-cap-mb
    //   (default 1024); then the garbage is collected in GarbageCollector.CollectIncremental slices of 2 ms per frame
    //   (Manual mode allows them) and automatic collection is turned back on.
    // Nothing the game does changes (same code, same fade timing); the heap is temporarily larger.
    // -porttest-gc-hold-fade (optional, changes the Quest timing): also keep the view black (FLSceneManager.CancelFadeIn,
    //   the game's own call, as SosigExtruder does) until the window and the slices are done, then fade in over 0.5 s
    //   (the game's FadeInAfterDelay duration). Not in the Facility (it fades itself after level generation) and not
    //   while ShaderWarmup holds the view.
    // Logs "[PortTest] gc-window: ..." per scene: window length, heap before / after, collections in the window
    // (explicit ones still run), slices and their time.
    [DefaultExecutionOrder(-32000)]
    public sealed class GcSmoothing : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance;
        static float window, capMb;
        static bool holdFade;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            window = ArgF("-porttest-gc-window", 0f);   // round 4: OFF by default (opt-in -porttest-gc-window 3): the 2026-12-08 runs showed it only relabeled the work-order frame
            capMb = ArgF("-porttest-gc-window-cap-mb", 1024f);
            holdFade = Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-gc-hold-fade") >= 0;
            if (window <= 0f) return;   // off unless -porttest-gc-window <s>
            if (!GarbageCollector.isIncremental) { Debug.Log("[PortTest] gc-window: off (incremental GC is not enabled in this player)"); return; }
            var go = new GameObject("PortTest.GcSmoothing");
            DontDestroyOnLoad(go);
            go.AddComponent<GcSmoothing>();
            Debug.Log($"[PortTest] gc-window: on: {window:0.#} s of manual GC after each scene activation (cap +{capMb:0} MB), then 2 ms incremental slices; hold fade {holdFade}");
        }

        static float ArgF(string name, float dflt)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length && float.TryParse(a[i + 1], System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : dflt;
        }

        enum State { Idle, Window, Slicing }
        State state;
        float t0; long heap0; int gc0, slices; double sliceMs; string sceneName;
        GarbageCollector.Mode before = GarbageCollector.Mode.Enabled;
        bool holding;

        public static bool Busy { get; private set; }

        void OnEnable() => SceneManager.sceneLoaded += OnSceneLoaded;
        void OnDisable() => SceneManager.sceneLoaded -= OnSceneLoaded;

        static long Heap() { try { return UnityEngine.Profiling.Profiler.GetMonoUsedSizeLong(); } catch (Exception) { return GC.GetTotalMemory(false); } }
        static int Collections() { int n = 0; for (int g = 0; g <= GC.MaxGeneration; g++) n += GC.CollectionCount(g); return n; }

        void OnSceneLoaded(Scene s, LoadSceneMode mode)
        {
            if (mode != LoadSceneMode.Single) return;
            if (state == State.Idle) before = GarbageCollector.GCMode;
            if (before == GarbageCollector.Mode.Disabled) return;   // someone else owns the GC: leave it
            GarbageCollector.GCMode = GarbageCollector.Mode.Manual;
            state = State.Window; Busy = true;
            t0 = Time.realtimeSinceStartup; heap0 = Heap(); gc0 = Collections(); slices = 0; sliceMs = 0; sceneName = s.name;
            holding = holdFade && Singleton<Facility>.I == null && !ShaderWarmup.Active;
        }

        void Update()
        {
            if (state == State.Idle) return;
            if (state == State.Window)
            {
                float dt = Time.realtimeSinceStartup - t0;
                long grown = Heap() - heap0;
                if (dt >= window || grown > (long)(capMb * 1048576f))
                {
                    Debug.Log($"[PortTest] gc-window: scene '{sceneName}': automatic GC off for {dt:0.00} s{(dt < window ? " (heap cap reached)" : "")}, heap {heap0 / 1048576.0:0} -> {Heap() / 1048576.0:0} MB, " +
                              $"{Collections() - gc0} collection(s) in the window (explicit only); now collecting in 2 ms slices");
                    state = State.Slicing;
                }
                return;
            }
            // Slicing (Manual mode still on: no automatic collection competes with the slices)
            var sw = System.Diagnostics.Stopwatch.StartNew();
            bool more = GarbageCollector.CollectIncremental(2000000UL);
            sliceMs += sw.Elapsed.TotalMilliseconds; slices++;
            if (!more || slices >= 600) Finish(more);
        }

        void LateUpdate()
        {
            if (!holding || state == State.Idle) return;
            if (ShaderWarmup.Active || Singleton<Facility>.I != null) { holding = false; return; }
            try { FLSceneManager.CancelFadeIn(); ViewFade.FadeToColor(new Color(0f, 0f, 0f), 0f); } catch (Exception) { }
        }

        void Finish(bool more)
        {
            GarbageCollector.GCMode = before;   // Enabled normally (taken when the first window of a burst began)
            Debug.Log($"[PortTest] gc-window: scene '{sceneName}': {slices} slice(s), {sliceMs:0.0} ms in total{(more ? " (stopped at 600, rest left to the normal incremental GC)" : "")}, heap now {Heap() / 1048576.0:0} MB, " +
                      $"{Collections() - gc0} collection(s) since activation, {Time.realtimeSinceStartup - t0:0.00} s after activation; GC mode {GarbageCollector.GCMode}");
            state = State.Idle; Busy = false;
            if (holding)
            {
                holding = false;
                try { ViewFade.FadeToColor(default, 0.5f); } catch (Exception) { }
                Debug.Log("[PortTest] gc-window: view faded in (hold-fade)");
            }
        }

        void OnApplicationQuit()
        {
            if (state != State.Idle) GarbageCollector.GCMode = GarbageCollector.Mode.Enabled;
        }
    }
}
