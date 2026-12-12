using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Footlong;
using Footlong.Content;
using Unity.Profiling;
using Unity.Profiling.LowLevel.Unsafe;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // Per-frame hitch attribution for a RELEASE player (wp-hitch). Shared by HeldItemPerfProbe's passive watch mode
    // and HitchProbe. A release player has no profiler markers (Shader.CreateGPUProgram, GC.Collect, Loading.*,
    // Gfx.WaitForPresent ... exist only in development players; strings checked in Unity 6000.3.3f1's
    // win64_player_nondevelopment_mono/UnityPlayer.dll), so each cause is read from a proxy that works there:
    //   shader   DEVELOPMENT players only: GraphicsStateCollection trace, per-frame increase of totalGraphicsStateCount
    //            (pipeline states first used in this process) and variantCount. Tracing does not work in a release
    //            player (Unity manual; confirmed 2026-12-08: 0 states in a whole cold run), so there shader work lands
    //            in "other" and HitchProbe applies the first-use rule (other in pass 1, gone in pass 2).
    //            -porttest-hitch-notrace turns the trace off.
    //   gc       System.GC.CollectionCount(0..MaxGeneration) increase; "GC Used Memory" (release counter) change;
    //            context: Mono heap used / size, bytes allocated in the frame (if the runtime has
    //            GC.GetTotalAllocatedBytes), UnloadUnusedAssets lines, GC mode, the frame's first game log lines;
    //            the GC.Collect marker time is a release counter too (shown in the extras).
    //   loading  scene activation (SceneManager.sceneLoaded in this frame or the one before), a scene transition in
    //            progress (FLSceneManager._loadingScreen set and the new scene not yet activated), the game's own
    //            content-trace log lines per frame (ContentLoadManager.ContentTracing: "[Content] Loading asset
    //            bundle X" = synchronous bundle load, "... asynchronously", "[Content] Loading asset X" = synchronous
    //            asset load; on with -porttest-hitch-content-trace, and always in HitchProbe), non-streaming texture
    //            count / memory increase, vertex + index buffer upload bytes (release counters).
    //   other    none of the above; the line still carries Main Thread / PlayerLoop ms (release counters), the
    //            FrameTimingManager counters when PlayerSettings.enableFrameTimingStats is on (CPU Render Thread /
    //            GPU Frame Time; render-thread work = PSO creation and present waits), fixed steps in the frame.
    // A frame's cause is the first that applies, in this order: loading (activation / transition), gc, shader,
    // loading (sync loads / uploads), other. Every flag is printed, so overlaps are visible.
    // Intervals: Sample() runs once per frame (from an Update); a frame's time is Time.unscaledDeltaTime at the next
    // Update and every delta is taken over the same Update-to-Update interval. Recorder values are LastValue = the
    // frame that just ended. With multithreaded rendering a pipeline created on the render thread may show in the
    // interval after the one that waited for it, so the shader test also looks at the previous interval.
    public sealed class HitchSampler : IDisposable
    {
        public struct Frame
        {
            public int index; public float t, ms;
            public int gc, pso, psoPrev, variants, variantsPrev, tex, fixedSteps, syncBundles, asyncBundles, syncAssets, logs;
            public long gcUsedDelta, texMemDelta, uploadBytes;
            public double mainMs, loopMs, renderMs, gpuMs;
            public bool activation, transition;
            public string scene, cause, why, extra;
            // GC context (release-readable): Mono heap used / size after the frame (Profiler.GetMonoUsedSizeLong /
            // GetMonoHeapSizeLong), bytes allocated in the frame (GC.GetTotalAllocatedBytes delta; -1 if the runtime
            // does not provide it), "Unloading N unused Assets" lines (Resources.UnloadUnusedAssets / scene unload),
            // the GC mode, and the first game log lines of the frame (what was running)
            public long heapUsed, heapSize, allocated;
            public int unloadUnused;
            public string gcMode, gameLogs;
        }

        public static float ThresholdMs => thresholdMs ?? (thresholdMs = ArgF("-porttest-hitch-ms", 20f)).Value;
        static float? thresholdMs;

        // one trace per process (both users share it)
        static GraphicsStateCollection trace;
        static bool traceTried, traceOk;
        static bool handlesDumped;
        public static string TraceState { get; private set; } = "not started";

        readonly string prefix;
        readonly List<(string name, ProfilerRecorder r, bool isTime, ProfilerMarkerDataUnit unit)> recs = new List<(string, ProfilerRecorder, bool, ProfilerMarkerDataUnit)>();
        int lastGc, lastPso, lastVariants, lastTex, lastPsoDelta, lastVariantDelta;
        long lastTexMem; double lastGcUsed = double.NaN;
        bool primed;
        int sceneLoads, activationLeft;
        bool transitionActive, activatedSinceTransition;
        string lastSceneName = "";
        static int syncBundleCount, asyncBundleCount, syncAssetCount, logCount;
        int lastSyncBundle, lastAsyncBundle, lastSyncAsset, lastLog;
        public int FixedSteps;   // the owner adds one per FixedUpdate
        public bool ExternalTransition;   // HitchProbe: set while it runs a transition itself

        static float ArgF(string name, float dflt)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length && float.TryParse(a[i + 1], System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : dflt;
        }
        static bool Has(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        public HitchSampler(string logPrefix, bool contentTrace)
        {
            prefix = logPrefix;
            StartRecorders();
            StartTrace();
            StartMarkers();
            profileSeconds = Has("-porttest-hitch-profile") ? ArgF("-porttest-hitch-profile", 3f) : 0f;
            if (profileSeconds > 0f && !Debug.isDebugBuild) { Log("-porttest-hitch-profile ignored: the profiler needs a development player"); profileSeconds = 0f; }
            SceneManager.sceneLoaded += OnSceneLoaded;
            if (logHookUsers++ == 0) Application.logMessageReceivedThreaded += OnLog;   // static counters: one hook per process
            if (contentTrace || Has("-porttest-hitch-content-trace"))
            {
                try { ContentLoadManager.ContentTracing = true; } catch (Exception e) { Log("content trace not set: " + e.GetType().Name); }
            }
            Log($"sampler on: threshold {ThresholdMs:0.#} ms, GC max generation {GC.MaxGeneration}, incremental GC {UnityEngine.Scripting.GarbageCollector.isIncremental}, " +
                $"pso trace {TraceState}, content trace {SafeContentTracing()}, graphics {SystemInfo.graphicsDeviceType} '{SystemInfo.graphicsDeviceName}' " +
                $"(vendor 0x{SystemInfo.graphicsDeviceVendorID:X}, device 0x{SystemInfo.graphicsDeviceID:X}, '{SystemInfo.graphicsDeviceVersion}'), " +
                $"multithreaded rendering {SystemInfo.renderingThreadingMode}, frame timing stats {FrameTimingManager.IsFeatureEnabled()}, " +
                $"temporaryCachePath {Application.temporaryCachePath}, development build {Debug.isDebugBuild}");
        }

        // ---------------------------------------------------------------- development players: every marker
        // A development player exposes its profiler markers to ProfilerRecorder (script callbacks such as
        // "<Class>.Update() [Invoke]" / "BehaviourUpdate", Loading.*, GC.Alloc, Instantiate ...). Every time marker
        // outside the render / lighting / video categories gets a 1-sample recorder (re-scanned on each scene load and
        // every 5 s: markers appear when code first runs); a HITCH line then lists the markers with the most time in
        // that frame. -porttest-hitch-nomarkers turns it off. Allocation per call site is not available through
        // ProfilerRecorder: -porttest-hitch-profile [seconds] writes a profiler capture with allocation call stacks for
        // the first seconds after every scene activation (<content>/hitch_profile/<n>_<scene>.raw; open it in the
        // Unity Profiler, Hierarchy sorted by GC Alloc).
        static readonly HashSet<string> SkipCategories = new HashSet<string> { "Render", "Lighting", "Video", "VirtualTexturing", "Network", "Profiler", "Vr" };
        static readonly string[] Umbrella = { "PlayerLoop", "Main Thread", "Initialization.", "EarlyUpdate.", "FixedUpdate.", "PreUpdate.", "Update.",
            "PreLateUpdate.", "PostLateUpdate.", "TimeUpdate.", "BehaviourUpdate", "LateBehaviourUpdate", "FixedBehaviourUpdate", "CPU " };
        readonly List<(string name, string cat, ProfilerRecorder r)> markers = new List<(string, string, ProfilerRecorder)>();
        readonly HashSet<string> markerNames = new HashSet<string>();
        bool markersOn; float nextMarkerScan;
        float profileSeconds, profileUntil; int profileCount;

        void StartMarkers()
        {
            if (!Debug.isDebugBuild || Has("-porttest-hitch-nomarkers")) return;
            markersOn = true;
            ScanMarkers();
            Log($"development player: {markers.Count} marker recorders (top markers per hitch)");
        }

        void ScanMarkers()
        {
            var handles = new List<ProfilerRecorderHandle>();
            ProfilerRecorderHandle.GetAvailable(handles);
            foreach (var h in handles)
            {
                if (markers.Count >= 8000) break;
                var d = ProfilerRecorderHandle.GetDescription(h);
                if (d.UnitType != ProfilerMarkerDataUnit.TimeNanoseconds || markerNames.Contains(d.Name) || SkipCategories.Contains(d.Category.Name)) continue;
                markerNames.Add(d.Name);
                try { markers.Add((d.Name, d.Category.Name, ProfilerRecorder.StartNew(d.Category, d.Name, 1))); } catch (Exception) { }
            }
        }

        string TopMarkers()
        {
            var vals = new List<(string n, string c, double ms)>();
            foreach (var (n, c, r) in markers)
                if (r.Valid && r.Count > 0 && r.LastValue > 500000) vals.Add((n, c, r.LastValue / 1e6));
            var leaf = vals.Where(v => !Umbrella.Any(u => v.n.StartsWith(u))).OrderByDescending(v => v.ms).Take(15);
            var all = vals.OrderByDescending(v => v.ms).Take(6);
            return " | top markers: " + string.Join("; ", leaf.Select(v => $"{v.n} [{v.c}] {v.ms:0.0}")) +
                   " | umbrella: " + string.Join("; ", all.Select(v => $"{v.n} {v.ms:0.0}"));
        }

        void ProfileOnLoad(Scene s)
        {
            if (profileSeconds <= 0f) return;
            try
            {
                var dir = System.IO.Path.Combine(Environment.GetCommandLineArgs().SkipWhile(a => a != "-porttest-content").Skip(1).FirstOrDefault() ?? RecompPaths.PersistentDataPath, "hitch_profile");
                System.IO.Directory.CreateDirectory(dir);
                UnityEngine.Profiling.Profiler.enabled = false;
                UnityEngine.Profiling.Profiler.logFile = System.IO.Path.Combine(dir, $"{++profileCount:00}_{s.name}");
                UnityEngine.Profiling.Profiler.enableBinaryLog = true;
                UnityEngine.Profiling.Profiler.enableAllocationCallstacks = true;
                UnityEngine.Profiling.Profiler.maxUsedMemory = 256 << 20;
                UnityEngine.Profiling.Profiler.enabled = true;
                profileUntil = Time.realtimeSinceStartup + profileSeconds;
                Log($"profiler capture with allocation call stacks: {UnityEngine.Profiling.Profiler.logFile}.raw for {profileSeconds:0.#} s");
            }
            catch (Exception e) { Log("profiler capture failed: " + e.Message); }
        }

        static string SafeContentTracing() { try { return ContentLoadManager.ContentTracing.ToString(); } catch (Exception e) { return e.GetType().Name; } }

        void Log(string s) => Debug.Log(prefix + s);

        // GraphicsStateCollection tracing "is only supported on development builds, not release builds" (Unity 6000.3
        // manual, Trace and manage PSO data collections); the 2026-12-08 release runs confirmed it (isTracing true,
        // 0 states for a whole cold run). So: traced only in a development player; in a release player the shader
        // cause is not measurable per frame and HitchProbe's verdict uses the first-use rule instead (TraceWorks false).
        static void StartTrace()
        {
            if (traceTried) return;
            traceTried = true;
            if (Has("-porttest-hitch-notrace")) { TraceState = "off (-porttest-hitch-notrace)"; return; }
            if (!Debug.isDebugBuild && trace == null) { TraceState = "unavailable (release player: GraphicsStateCollection tracing needs a development build)"; return; }
            SharedTrace(null);
        }

        /// <summary>The process's one tracing collection (development players only; null in release). appendFrom: a
        /// .graphicsstate file to load first so the trace adds to it (ShaderWarmup's recording mode); only honored by
        /// the first call.</summary>
        public static GraphicsStateCollection SharedTrace(string appendFrom)
        {
            if (trace != null) return traceOk ? trace : null;
            traceTried = true;
            if (!Debug.isDebugBuild) { TraceState = "unavailable (release player: GraphicsStateCollection tracing needs a development build)"; return null; }
            try
            {
                trace = new GraphicsStateCollection();
                if (!string.IsNullOrEmpty(appendFrom) && System.IO.File.Exists(appendFrom))
                    Debug.Log($"[PortTest] pso trace: appending to {appendFrom}: loaded {trace.LoadFromFile(appendFrom)}, {trace.variantCount} variants, {trace.totalGraphicsStateCount} states");
                bool began = trace.BeginTrace();
                traceOk = began && trace.isTracing;
                TraceState = traceOk ? "tracing" : $"BeginTrace returned {began}, isTracing {trace.isTracing}";
            }
            catch (Exception e) { traceOk = false; TraceState = "failed: " + e.GetType().Name + " " + e.Message; }
            return traceOk ? trace : null;
        }

        /// <summary>True when per-frame PSO / variant deltas are real (a development player with a working trace).</summary>
        public static bool TraceWorks => traceOk && trace != null;

        public static int TracedStates => traceOk && trace != null ? trace.totalGraphicsStateCount : -1;
        public static int TracedVariants => traceOk && trace != null ? trace.variantCount : -1;

        // release counters (see the header); anything else the player offers whose name looks related is added too
        static readonly string[] Wanted =
        {
            "Main Thread", "PlayerLoop", "CPU Main Thread Frame Time", "CPU Render Thread Frame Time", "GPU Frame Time",
            "GC Used Memory", "Vertex Buffer Upload In Frame Bytes", "Index Buffer Upload In Frame Bytes",
            "SetPass Calls Count", "Draw Calls Count", "GC Allocated In Frame", "GC Allocation In Frame Count",
        };
        static readonly Regex Related = new Regex(@"shader|pso|pipeline|variant|gpuprogram|loading\.|upload|instantiate|integrate|gc\.|garbage|awake|unloadunused", RegexOptions.IgnoreCase);

        void StartRecorders()
        {
            var handles = new List<ProfilerRecorderHandle>();
            ProfilerRecorderHandle.GetAvailable(handles);
            var byName = new Dictionary<string, ProfilerRecorderDescription>();
            foreach (var h in handles)
            {
                var d = ProfilerRecorderHandle.GetDescription(h);
                if (!byName.ContainsKey(d.Name)) byName[d.Name] = d;
            }
            if (!handlesDumped)
            {
                handlesDumped = true;
                Log($"profiler handles available ({byName.Count}): " + string.Join(", ", byName.Values.OrderBy(d => d.Category.Name).ThenBy(d => d.Name)
                    .Select(d => $"{d.Category.Name}/{d.Name}[{d.UnitType}]")));
            }
            var names = Wanted.Where(byName.ContainsKey).ToList();
            names.AddRange(byName.Keys.Where(n => !names.Contains(n) && Related.IsMatch(n)).OrderBy(n => n).Take(24));
            var sb = new StringBuilder();
            foreach (var n in names)
            {
                var d = byName[n];
                ProfilerRecorder r;
                try { r = ProfilerRecorder.StartNew(d.Category, d.Name, 1); }
                catch (Exception e) { sb.Append($" {n}=failed({e.GetType().Name})"); continue; }
                recs.Add((n, r, d.UnitType == ProfilerMarkerDataUnit.TimeNanoseconds, d.UnitType));
                sb.Append($" {n}={(r.Valid ? d.UnitType.ToString() : "invalid")}");
            }
            foreach (var n in Wanted) if (!byName.ContainsKey(n)) sb.Append($" {n}=absent");
            Log("recorders:" + sb);
        }

        void OnSceneLoaded(Scene s, LoadSceneMode m)
        {
            sceneLoads++;
            if (transitionActive) activatedSinceTransition = true;
            if (m == LoadSceneMode.Single) ProfileOnLoad(s);
        }

        static readonly object logLock = new object();
        static List<string> frameLogs = new List<string>();
        static int frameLogsTotal, unloadUnusedCount;

        static void OnLog(string msg, string stack, LogType type)
        {
            if (msg == null) return;
            if (!msg.StartsWith("[PortTest]"))
            {
                Interlocked.Increment(ref logCount);
                if (msg.StartsWith("Unloading ") && msg.Contains("unused Asset")) Interlocked.Increment(ref unloadUnusedCount);
                if (!msg.StartsWith("[Content] ") && !msg.StartsWith("[PortOverlay]"))
                    lock (logLock)
                    {
                        frameLogsTotal++;
                        if (frameLogs.Count < 3) { var line = msg.Split('\n')[0]; frameLogs.Add(line.Length > 80 ? line.Substring(0, 80) : line); }
                    }
            }
            if (!msg.StartsWith("[Content] ")) return;
            // ContentLoadManager (REPAIRS #001/#002): LoadBundle / LoadInternalAsset log before a synchronous
            // AssetBundle.LoadFromFile / LoadAssetWithSubAssets; "Preempting" = an async load finished synchronously
            if (msg.StartsWith("[Content] Loading asset bundle asynchronously ")) Interlocked.Increment(ref asyncBundleCount);
            else if (msg.StartsWith("[Content] Loading asset bundle ") || msg.StartsWith("[Content] Preempting async loading for bundle ")) Interlocked.Increment(ref syncBundleCount);
            else if (msg.StartsWith("[Content] Loading asset asynchronously ")) { }
            else if (msg.StartsWith("[Content] Loading asset ") || msg.StartsWith("[Content] Preempting asynchronous load for asset ")) Interlocked.Increment(ref syncAssetCount);
        }

        static long TexMem() { try { return (long)Texture.nonStreamingTextureMemory; } catch { return 0; } }
        static int TexCount() { try { return (int)Texture.nonStreamingTextureCount; } catch { return 0; } }

        static int allocApi;   // 0 untested, 1 works, -1 unavailable
        static System.Reflection.MethodInfo allocMethod;
        static long TotalAllocated()
        {
            if (allocApi < 0) return -1;
            try
            {
                // not in the compile profile (.NET Standard 2.1 as Unity ships it); the Mono runtime may have it
                if (allocMethod == null) allocMethod = typeof(GC).GetMethod("GetTotalAllocatedBytes", new[] { typeof(bool) });
                if (allocMethod == null) { allocApi = -1; return -1; }
                long v = (long)allocMethod.Invoke(null, new object[] { false });
                if (allocApi == 0) allocApi = v > 0 ? 1 : -1;
                return allocApi > 0 ? v : -1;
            }
            catch (Exception) { allocApi = -1; return -1; }
        }
        long lastAllocated = -1;
        int lastUnloadUnused;

        int GcCount()
        {
            int n = 0;
            for (int g = 0; g <= GC.MaxGeneration; g++) n += GC.CollectionCount(g);
            return n;
        }

        double Rec(string name)
        {
            foreach (var (n, r, isTime, _) in recs)
                if (n == name) return r.Valid && r.Count > 0 ? (isTime ? r.LastValue / 1e6 : r.LastValue) : double.NaN;
            return double.NaN;
        }

        /// <summary>Call once per frame from an Update. Returns false on the first call (baselines only).</summary>
        public bool Sample(out Frame f)
        {
            f = default;
            int gc = GcCount(), tex = TexCount();
            long texMem = TexMem();
            int pso = TracedStates, variants = TracedVariants;
            int sb = Volatile.Read(ref syncBundleCount), ab = Volatile.Read(ref asyncBundleCount), sa = Volatile.Read(ref syncAssetCount), lg = Volatile.Read(ref logCount);
            double gcUsed = Rec("GC Used Memory");

            // transition state: FLSceneManager._loadingScreen exists from the fade-out until 0.5 s after activation
            bool screen = false;
            try { screen = FLSceneManager._loadingScreen != null; } catch (Exception) { }
            bool inTransition = screen || ExternalTransition;
            if (inTransition && !transitionActive) { transitionActive = true; activatedSinceTransition = false; }
            if (!inTransition) transitionActive = false;

            if (!primed)
            {
                primed = true;
                lastGc = gc; lastTex = tex; lastTexMem = texMem; lastPso = pso; lastVariants = variants;
                lastSyncBundle = sb; lastAsyncBundle = ab; lastSyncAsset = sa; lastLog = lg; lastGcUsed = gcUsed;
                sceneLoads = 0; FixedSteps = 0;
                return false;
            }
            f.index = Time.frameCount;
            f.t = Time.realtimeSinceStartup;
            f.ms = Time.unscaledDeltaTime * 1000f;
            f.gc = gc - lastGc;
            f.tex = tex - lastTex;
            f.texMemDelta = texMem - lastTexMem;
            f.pso = pso >= 0 && lastPso >= 0 ? pso - lastPso : 0;
            f.variants = variants >= 0 && lastVariants >= 0 ? variants - lastVariants : 0;
            f.psoPrev = lastPsoDelta; f.variantsPrev = lastVariantDelta;
            f.syncBundles = sb - lastSyncBundle; f.asyncBundles = ab - lastAsyncBundle; f.syncAssets = sa - lastSyncAsset; f.logs = lg - lastLog;
            f.gcUsedDelta = double.IsNaN(gcUsed) || double.IsNaN(lastGcUsed) ? 0 : (long)(gcUsed - lastGcUsed);
            double vb = Rec("Vertex Buffer Upload In Frame Bytes"), ib = Rec("Index Buffer Upload In Frame Bytes");
            f.uploadBytes = (long)((double.IsNaN(vb) ? 0 : vb) + (double.IsNaN(ib) ? 0 : ib));
            f.mainMs = Rec("Main Thread"); f.loopMs = Rec("PlayerLoop");
            f.renderMs = Rec("CPU Render Thread Frame Time"); f.gpuMs = Rec("GPU Frame Time");
            f.fixedSteps = FixedSteps;
            if (sceneLoads > 0) activationLeft = 2;   // the frame that activated and the next (Start runs there)
            f.activation = activationLeft > 0;
            if (activationLeft > 0) activationLeft--;
            f.transition = transitionActive && !activatedSinceTransition;
            var active = SceneManager.GetActiveScene();
            f.scene = active.IsValid() ? active.name : "?";
            if (f.scene != lastSceneName) lastSceneName = f.scene;
            // GC context
            try { f.heapUsed = UnityEngine.Profiling.Profiler.GetMonoUsedSizeLong(); f.heapSize = UnityEngine.Profiling.Profiler.GetMonoHeapSizeLong(); } catch (Exception) { }
            long alloc = TotalAllocated();
            f.allocated = alloc >= 0 && lastAllocated >= 0 ? alloc - lastAllocated : -1;
            lastAllocated = alloc;
            if (f.allocated < 0) { double ga = Rec("GC Allocated In Frame"); if (!double.IsNaN(ga)) f.allocated = (long)ga; }   // development players
            if (markersOn && (sceneLoads > 0 || f.t > nextMarkerScan)) { ScanMarkers(); nextMarkerScan = f.t + 5f; }
            if (profileUntil > 0f && f.t > profileUntil)
            {
                profileUntil = 0f;
                try { UnityEngine.Profiling.Profiler.enabled = false; UnityEngine.Profiling.Profiler.enableBinaryLog = false; Log("profiler capture stopped: " + UnityEngine.Profiling.Profiler.logFile + ".raw"); } catch (Exception) { }
            }
            int uu = Volatile.Read(ref unloadUnusedCount);
            f.unloadUnused = uu - lastUnloadUnused; lastUnloadUnused = uu;
            try { f.gcMode = UnityEngine.Scripting.GarbageCollector.GCMode.ToString(); } catch (Exception) { f.gcMode = "?"; }
            lock (logLock)
            {
                f.gameLogs = frameLogsTotal == 0 ? "" : string.Join(" || ", frameLogs) + (frameLogsTotal > frameLogs.Count ? $" (+{frameLogsTotal - frameLogs.Count} more)" : "");
                frameLogs.Clear(); frameLogsTotal = 0;
            }
            Classify(ref f);

            lastGc = gc; lastTex = tex; lastTexMem = texMem; lastPso = pso; lastVariants = variants;
            lastPsoDelta = f.pso; lastVariantDelta = f.variants;
            lastSyncBundle = sb; lastAsyncBundle = ab; lastSyncAsset = sa; lastLog = lg; lastGcUsed = gcUsed;
            sceneLoads = 0; FixedSteps = 0;
            return true;
        }

        static void Classify(ref Frame f)
        {
            bool shader = f.pso > 0 || f.variants > 0 || f.psoPrev > 0 || f.variantsPrev > 0;
            bool loads = f.syncBundles > 0 || f.syncAssets > 0 || f.tex > 0 || f.uploadBytes > (1 << 20);
            var why = new List<string>();
            if (f.activation) why.Add("scene activation");
            if (f.transition) why.Add("transition in progress");
            if (f.gc > 0) why.Add($"{f.gc} GC collection(s)");
            if (shader) why.Add($"new PSOs {f.pso} (prev frame {f.psoPrev}), new variants {f.variants} (prev {f.variantsPrev})");
            if (f.syncBundles > 0) why.Add($"{f.syncBundles} sync bundle load(s)");
            if (f.syncAssets > 0) why.Add($"{f.syncAssets} sync asset load(s)");
            if (f.tex > 0) why.Add($"{f.tex} texture(s) created");
            if (f.uploadBytes > (1 << 20)) why.Add($"{f.uploadBytes / 1048576.0:0.0} MB vertex/index upload");
            if (f.fixedSteps >= 3) why.Add($"{f.fixedSteps} physics steps");
            if (f.unloadUnused > 0) why.Add("UnloadUnusedAssets");
            f.cause = f.activation || f.transition ? "loading" : f.gc > 0 ? "gc" : shader ? "shader" : loads ? "loading" : "other";
            f.why = why.Count > 0 ? string.Join(", ", why) : "nothing flagged";
        }

        static string Ms(double v) => double.IsNaN(v) ? "n/a" : v.ToString("0.0");

        /// <summary>The detail text of one frame (used by both HITCH lines).</summary>
        public string Describe(in Frame f)
        {
            var sb = new StringBuilder();
            sb.Append($"t={f.t:0.00}s frame {f.index} {f.ms:0.0} ms cause {f.cause} ({f.why}) | scene {f.scene}");
            sb.Append($" | pso +{f.pso} variants +{f.variants} (traced total {TracedStates}/{TracedVariants})");
            sb.Append($" | gc +{f.gc}, GC used {(f.gcUsedDelta / 1048576.0):+0.0;-0.0;0} MB, heap used/size {f.heapUsed / 1048576.0:0} / {f.heapSize / 1048576.0:0} MB, " +
                      $"allocated this frame {(f.allocated >= 0 ? (f.allocated / 1048576.0).ToString("0.0") + " MB" : "n/a")}{(double.IsNaN(Rec("GC Allocation In Frame Count")) ? "" : $" in {Rec("GC Allocation In Frame Count"):0} allocations")}, GC mode {f.gcMode}{(f.unloadUnused > 0 ? ", UnloadUnusedAssets ran" : "")}");
            sb.Append($" | textures +{f.tex} ({f.texMemDelta / 1048576.0:+0.0;-0.0;0} MB), vb+ib upload {f.uploadBytes / 1048576.0:0.0} MB");
            sb.Append($" | content: sync bundles {f.syncBundles}, async bundles {f.asyncBundles}, sync assets {f.syncAssets}");
            sb.Append($" | main {Ms(f.mainMs)} ms, playerloop {Ms(f.loopMs)} ms, render thread {Ms(f.renderMs)} ms, gpu {Ms(f.gpuMs)} ms");
            sb.Append($" | fixed steps {f.fixedSteps} | log lines {f.logs}{(string.IsNullOrEmpty(f.gameLogs) ? "" : ": " + f.gameLogs)}");
            foreach (var (n, r, isTime, unit) in recs)
            {
                if (Array.IndexOf(Wanted, n) >= 0 || !r.Valid || r.Count == 0 || r.LastValue == 0) continue;
                sb.Append($" | {n} {(isTime ? (r.LastValue / 1e6).ToString("0.00") + " ms" : r.LastValue.ToString())}");
            }
            if (markersOn) sb.Append(TopMarkers());
            return sb.ToString();
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed = true;
            SceneManager.sceneLoaded -= OnSceneLoaded;
            if (--logHookUsers == 0) Application.logMessageReceivedThreaded -= OnLog;
            foreach (var (_, r, _, _) in recs) r.Dispose();
            recs.Clear();
            foreach (var (_, _, r) in markers) r.Dispose();
            markers.Clear();
        }
        bool disposed;
        static int logHookUsers;

        // ------------------------------------------------------------------ per-second / per-phase tallies

        public sealed class Tally
        {
            public int frames, hitches, shaderN, gcN, loadingN, otherN, pso, variants, gc;
            public double totalMs, worst, hitchMs, shaderMs, gcMs, loadingMs, otherMs, maxRender = double.NaN;
            public void Add(in Frame f)
            {
                frames++; totalMs += f.ms; pso += f.pso; variants += f.variants; gc += f.gc;
                if (f.ms <= ThresholdMs) return;
                hitches++; hitchMs += f.ms; if (f.ms > worst) worst = f.ms;
                switch (f.cause)
                {
                    case "shader": shaderN++; shaderMs += f.ms; break;
                    case "gc": gcN++; gcMs += f.ms; break;
                    case "loading": loadingN++; loadingMs += f.ms; break;
                    default: otherN++; otherMs += f.ms; break;
                }
            }
            public void Clear()
            {
                frames = hitches = shaderN = gcN = loadingN = otherN = pso = variants = gc = 0;
                totalMs = worst = hitchMs = shaderMs = gcMs = loadingMs = otherMs = 0;
            }
            public string Short() =>
                $"hitches/s {hitches} (> {ThresholdMs:0.#} ms: shader {shaderN}, gc {gcN}, loading {loadingN}, other {otherN}; worst {worst:0.0} ms); new PSOs {pso}, new variants {variants}, GC collections {gc}";
        }
    }
}
