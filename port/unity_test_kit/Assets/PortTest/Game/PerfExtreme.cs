using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using Footlong;
using Unity.Entities;
using Unity.Profiling;
using Unity.Profiling.LowLevel.Unsafe;
using UnityEngine;
using UnityEngine.LowLevel;
using UnityEngine.SceneManagement;
using UnityEngine.XR;
using Debug = UnityEngine.Debug;
using Math = System.Math;

namespace PortTest
{
    // wp-perf: "extreme performance logging" for a real headset session (play.py --perf). Opt-in with
    // -porttest-perf-extreme; without the switch Install() returns at once (no object, no hook, no recorder, no thread).
    // Nothing is drawn: it only writes files into the session folder (-porttest-perf-dir <dir>, default
    // <content>/perf_sessions/<time>) and a few "[PortTest] perf:" lines into the player log.
    //
    // Tier 1 (every frame, the whole session) - frames.bin, a block file (format below):
    //   * a timestamp before EVERY PlayerLoop subsystem (as ChallengeProbe's LoopTimer, without per-frame allocation):
    //     each frame's main-thread wall time charged to the subsystem that was running (works in release players too);
    //     the frame boundary is the first stamp; the last phase's "(after)" slot is time outside the player loop.
    //   * a fixed set of ProfilerRecorders (FixedMarkers: present waits, XR, physics, scripts, rendering, shader / PSO
    //     creation, loading, GC, animation, particles, UI, audio, job waits, ECS groups, file IO, render / memory
    //     counters). Each is read once per frame and, when non-zero, cleared (Reset + Start: Reset alone stops it), so
    //     a value is counted once (at most one frame late).
    //     Markers that do not exist in this player are logged ("absent") and stay NaN; they are retried on rescans.
    //   * FrameTimingManager (CPU main / render thread, present wait, GPU; delayed by a few frames, so written as their
    //     own FTM blocks with their own start timestamp and joined by the report), XRDisplaySubsystem stats
    //     (dropped / presents / refresh / app + compositor GPU / motion-to-photon, whichever the runtime fills), GC
    //     collections, Mono heap, bytes allocated, log lines, scene / transition / pause / focus state, PSO trace
    //     totals (development players), FMOD stall counters and CPU (every 30 frames), entity count (every 30 frames).
    //   * development players: every Entities system ("<World> <System>" markers, ENABLE_PROFILER only) and the
    //     script / loading / physics markers that appear while playing ("<Class>.Update() [Invoke]", URP passes, ...):
    //     the top 5 of each per frame in the row, all of them in the slow-frame records.
    // Tier 1 slow frames (slow.jsonl): a frame over 1.5x the display's frame budget (-porttest-perf-slow-ms overrides)
    //   gets a record with every system / marker value over 0.01 ms, for the 2 frames before and 5 after as well
    //   (ring buffer), plus context: scene, transition, pause, player head position, what each hand holds, entity count,
    //   log lines of the window. events.jsonl: scene loads / unloads, transitions, focus / pause, low memory, XR device
    //   connect / disconnect, recenter, refresh-rate change, display start / stop, XR session-state log lines, shader
    //   compile log lines, warm-up / gc-window state, profiler segment rotation, and one "sec" line per second.
    // Tier 2 (-porttest-perf-raw, development players only): Unity's own profiler stream in rolling segments
    //   (raw/seg_NNNN.raw, -porttest-perf-raw-seconds, default 15 = under the editor's 2000-frame history at 120 Hz).
    //   A segment is kept only when it (or the first 3 s of the next one) holds a slow frame; the rest are deleted by
    //   the writer thread, so a 60 min session stays bounded (-porttest-perf-raw-cap-mb, default 10240: past it the
    //   kept segment with the mildest worst frame goes first; -porttest-perf-raw-keepall keeps everything). Each
    //   profiler frame carries our frame index as frame metadata (PerfRawExport maps them). raw_index.jsonl lists them.
    // Options: -porttest-perf-markers fixed (no per-system / dynamic markers), -porttest-perf-notrace (no PSO trace),
    //   -porttest-perf-noshaderlog (no "Compiled shader" log lines), -porttest-perf-content-trace (the game's own
    //   [Content] load log lines; more log volume).
    // Cost: per frame ~0.1-0.3 ms main thread for tier 1 with the fixed set, +0.2-1 ms in a development player with the
    //   per-system / dynamic recorders attached (every marker with a recorder costs a little each time it fires), one
    //   background writer thread (~100-300 KB/s to disk). The column self_ms is our own main-thread time per frame.
    //   Allocation: none per frame in steady state; marker rescans (scene load, +2/10/30 s, then every 60 s), the
    //   per-second line and slow-frame records allocate a little (the writer thread formats the records).
    //
    // frames.bin: "PTPERF01" then blocks [u8 type][i32 little-endian payload length][payload]:
    //   1 SCHEMA  UTF-8 JSON {"schema":id,"columns":[...],"units":[...]}; later ROW blocks use the latest schema
    //   2 ROW     3 x f64 (frame = our frame counter, qpc_s = Stopwatch seconds at the frame's start, utc_ms) + n x f32
    //   3 NAMES   UTF-8 JSON {"kind":"ecs"|"dyn","first":id,"names":[...]} (ids of the ecsK_id / dynK_id columns)
    //   4 FTM     f64 x 11: start_s, first_submit_s, present_called_s, frame_complete_s, cpu_frame_ms, cpu_main_ms,
    //             cpu_main_present_wait_ms, cpu_render_ms, gpu_ms, sync_interval, our frame counter at capture
    //   5 META    UTF-8 JSON (session facts written once)
    // The report tool (port/unity_test_kit/tools/perf_report.py) reads all of it.
    [DefaultExecutionOrder(-32500)]
    public sealed class PerfExtreme : MonoBehaviour
    {
        public const string Switch = "-porttest-perf-extreme";
        public static bool On { get; private set; }

        static string[] Args => Environment.GetCommandLineArgs();
        static bool Has(string a) => Array.IndexOf(Args, a) >= 0;
        static string Arg(string name) { var a = Args; int i = Array.IndexOf(a, name); return i >= 0 && i + 1 < a.Length && !a[i + 1].StartsWith("-") ? a[i + 1] : null; }
        static float ArgF(string name, float dflt) =>
            float.TryParse(Arg(name), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : dflt;
        static void Log(string s) => Debug.Log("[PortTest] perf: " + s);

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), Switch) < 0) return;   // off: nothing else runs
            if (inst != null) return;
            On = true;
            var go = new GameObject("PortTest.PerfExtreme");
            DontDestroyOnLoad(go);
            inst = go.AddComponent<PerfExtreme>();
        }
        static PerfExtreme inst;

        // ------------------------------------------------------------------------------------------ constants
        const int RowCap = 2048;          // frames buffered for the writer (~20 s at 90 Hz)
        const int MaxCols = 1024;
        const int DynCap = 1200, EcsCap = 600;
        const int ExtRing = 8;            // frames of per-system values kept for the "2 before" part of a record
        const int TopN = 5;
        const int LogRingCap = 256;
        const int PoolCap = 96;
        static readonly double TickToMs = 1000.0 / Stopwatch.Frequency;
        static readonly double TickToS = 1.0 / Stopwatch.Frequency;

        // ------------------------------------------------------------------------------------------ fixed markers
        // name -> as in ProfilerRecorderHandle descriptions of Unity 6000.3.3f1 development players (checked against the
        // 3704-handle list a development PortTest printed on 2026-12-08). "main:" = main thread only
        // (ProfilerRecorderOptions.CollectOnlyOnCurrentThread): waits that also happen on worker threads.
        static readonly string[] FixedMarkers =
        {
            // frame / present / XR waits
            "Main Thread", "PlayerLoop", "CPU Main Thread Frame Time", "CPU Render Thread Frame Time", "CPU Total Frame Time", "GPU Frame Time",
            "XR.WaitForGPU", "TimeUpdate.WaitForLastPresentationAndUpdateTime", "WaitForTargetFPS",
            "Gfx.WaitForPresentOnGfxThread", "Gfx.PresentFrame", "GfxDeviceVK.Present", "Gfx.WaitForRenderThread",
            "Gfx.WaitForGfxCommandsFromMainThread", "Graphics.PresentAndSync", "GfxDeviceUGK.WaitForLastPresent", "Gfx.FinishRendering",
            "XR.Display.SubmitCurrentFrame", "XR.Display.PopulateNextFrameDesc", "XR.DeviceSDK", "XR.Blit", "XR.MirrorToGameView", "XR.UpdateInput",
            // scripts
            "BehaviourUpdate", "LateBehaviourUpdate", "FixedBehaviourUpdate", "UpdateManager.Update", "UpdateManager.FixedUpdate", "CoroutinesDelayedCalls",
            // physics
            "Physics.Simulate", "Physics.FetchResults", "Physics.SyncTransforms", "Physics.Interpolation", "Physics.Processing",
            // rendering (main + render thread)
            "Camera.Render", "Culling", "SceneCulling", "UniversalRenderTotal", "RenderCameraStack", "RecordRenderGraph", "CompileRenderGraph",
            "ExecuteRenderGraph", "DrawOpaqueObjects", "DrawTransparentObjects", "MainLightShadow", "AdditionalLightsShadow",
            "RenderLoop.DrawSRPBatcher", "Shadows.DrawSRPBatcher", "ScriptableRenderContext.Submit", "WaitForRenderJobs",
            "MeshSkinning.WaitForSkinThreads", "Gfx.UploadTexture", "Gfx.CreateTexture", "Mesh.UploadMeshData",
            // shader / pipeline creation
            "Shader.CreateGPUProgram", "CreateGpuProgram", "CreateGraphicsPipelineImpl", "CreateGraphicsPipelineAsync", "CreatePSO.Job",
            "Shader.CompileGPUProgram", "Shader.ParseThreaded", "Shader.ParseMainThread",
            // loading / instantiation
            "Loading.ReadObject", "Loading.AwakeFromLoad", "Loading.LoadFileHeaders",
            "Loading.LoadFromActivationQueue stalled [wait for loading operation to finish]", "Application.WaitForAsyncOperationToComplete",
            "AssetBundle.LoadAsset", "AssetBundle.LoadAssetBundle", "AssetBundles.LoadFromFile", "AssetBundle.Unload", "Instantiate",
            "Instantiate.Awake", "GarbageCollectAssetsProfile", "Texture.WaitForAsyncUpload", "ContentLoadManager.LoadBundle",
            "ContentLoadManager.LoadInternalAsset", "ContentLoadManager.WaitForCompletionSynchronously", "Items.SpawnItem",
            "GameObject.Activate", "GameObject.Deactivate",
            // GC
            "GC.Collect", "GarbageCollector.CollectIncremental", "GC.Finalizer", "GC.Alloc",
            // animation / particles / UI / audio
            "Animators.Update", "Director.ProcessFrame", "ParticleSystem.Update", "ParticleSystem.WaitForPreMapping", "Canvas.BuildBatch", "Layout",
            "Audio.FMODSystemUpdate", "AudioManager.Update",
            // jobs (main-thread waits) and worker idle
            "main:WaitForJobGroupID", "main:JobHandle.Complete", "main:CompleteAllJobs", "main:Semaphore.WaitForSignal", "Idle",
            // Entities groups
            "InitializationSystemGroup", "SimulationSystemGroup", "PresentationSystemGroup", "EntityCommandBuffer.Playback",
            // file IO, profiler stream cost
            "File.Read", "File.Write", "File.Open", "Profiler.WriteBuffer",
            // counters
            "GC Allocated In Frame", "GC Allocation In Frame Count", "GC Used Memory", "GC Reserved Memory", "Total Used Memory",
            "Gfx Used Memory", "System Used Memory", "App Committed Memory", "Texture Memory", "Texture Count", "Mesh Count",
            "Object Count", "Game Object Count", "Batches Count", "Draw Calls Count", "SetPass Calls Count", "Triangles Count",
            "Vertices Count", "Shadow Casters Count", "Visible Skinned Meshes Count", "Vertex Buffer Upload In Frame Bytes",
            "Index Buffer Upload In Frame Bytes", "File Bytes Read", "File Bytes Written", "Files Opened", "Reads in Flight",
        };

        // dynamic (development players): time markers in these categories, minus the noisy families below
        static readonly HashSet<string> DynCategories = new HashSet<string> { "Scripts", "Other", "Loading", "Physics", "Animation", "GC", "Audio", "Gui", "Particles", "Director", "Ai" };
        static readonly string[] DynSkipPrefixes = { "Inl_", "TMP", "XRI.", "Inpust", "Input", "Baking.", "NRPRGComp_", "RG_", "Dependencies.", "VectorAPI_", "SpriteShape", "Webcam", "WebCamTexture", "Terrain.", "Texture2D", "Texture3D", "Tilemap", "Test" };

        // ------------------------------------------------------------------------------------------ state
        string dir;
        bool dev, dynOn, rawOn;
        float slowMsArg, slowMs = 1000f / 60f * 1.5f, budgetMs = 1000f / 60f;

        // loop stamps
        readonly List<string> loopNames = new List<string>();
        long[] loopAcc = new long[0];
        int loopCur = -1; long loopLast; long frameStartTick; int loopNonStampCount;
        int loopOutsideIdx = -1;
        public struct Stamp { }

        // recorders
        struct Rec { public string name; public ProfilerRecorder r; public double scale; public bool valid; }
        Rec[] fixedRecs;
        readonly List<string> absentFixed = new List<string>();
        Rec[] ecsRecs = new Rec[EcsCap]; int ecsN;
        Rec[] dynRecs = new Rec[DynCap]; int dynN;
        readonly HashSet<string> knownDyn = new HashSet<string>();
        readonly List<string> ecsNames = new List<string>(), dynNames = new List<string>();   // writer reads under lock(namesLock)
        readonly object namesLock = new object();
        bool[] ecsUmbrella = new bool[EcsCap];
        readonly List<ProfilerRecorderHandle> handles = new List<ProfilerRecorderHandle>();
        int handlesSeen;
        readonly Dictionary<string, ProfilerRecorderDescription> fixedPending = new Dictionary<string, ProfilerRecorderDescription>();
        float[] curEcs = new float[EcsCap], curDyn = new float[DynCap];
        readonly int[] topIdx = new int[TopN]; readonly float[] topVal = new float[TopN];

        // ring of per-system values for the pre-frames of a slow record
        readonly float[][] extEcs = new float[ExtRing][], extDyn = new float[ExtRing][];
        readonly int[] extFrame = new int[ExtRing]; readonly float[] extDt = new float[ExtRing];
        readonly double[] extQpc = new double[ExtRing], extUtc = new double[ExtRing];

        // schema / rows (main thread writes, writer thread reads)
        string[] columns = new string[0]; string[] units = new string[0];
        int schemaId;
        readonly List<string> schemaJson = new List<string>();   // index = schema id
        readonly float[] rowVals = new float[RowCap * MaxCols];
        readonly double[] rowHead = new double[RowCap * 3];
        readonly int[] rowN = new int[RowCap], rowSchema = new int[RowCap];
        long rowWrite, rowRead;   // sequence numbers
        int rowsDropped;
        // FTM
        readonly FrameTiming[] ftmBuf = new FrameTiming[8];
        readonly double[] ftmRing = new double[512 * 11];
        long ftmWrite, ftmRead; ulong ftmLastStart; double ftmTickToS; bool ftmOn;

        // per-frame inputs
        int frameIdx;                 // our counter (rows)
        static volatile int logFrame;
        int unityFrame = -1; float unscaledDt = float.NaN, timeScale = float.NaN; int fixedSteps;
        long selfTicks;
        int gcLast; long allocLast = -1; Func<bool, long> totalAlloc;
        static int logLines, logBytes, logErrors;
        int logLinesLast, logBytesLast, logErrorsLast;
        int sceneEvents;
        XRDisplaySubsystem display; float lastRefresh = -1f; bool lastDisplayRunning;
        UnityEngine.Experimental.Rendering.GraphicsStateCollection trace;
        bool lastTransition, lastPaused, lastFocused = true, lastWarmup, lastGcWindow;
        float fmodStallCount = float.NaN, fmodStallMs = float.NaN, fmodUpd = float.NaN, fmodDsp = float.NaN, fmodStream = float.NaN;
        bool fmodOk = true;
        float entities = float.NaN; bool entitiesOk = true;
        bool loopReinstalled;
        float nextRescan, nextSecond, nextLoopCheck, nextHands;
        int rescanStep;
        InteractionHand[] hands = new InteractionHand[0];
        int postLeft;                 // frames still to capture after a slow frame
        int slowThisSecond, slowSkipped, slowTotal, capturedTotal;

        // slow-frame records
        sealed class SlowRec
        {
            public int frame, unityFrame; public double qpc, utc; public float dt; public string reason, ctx;
            public readonly float[] ecs = new float[EcsCap]; public int ecsN;
            public readonly float[] dyn = new float[DynCap]; public int dynN;
            public float[] loop = new float[0]; public int loopN; public int schema;
        }
        readonly Stack<SlowRec> pool = new Stack<SlowRec>();
        readonly Queue<SlowRec> pending = new Queue<SlowRec>();
        readonly object slowLock = new object();

        // logs ring (threaded log callback; references only)
        struct LogEnt { public int frame; public string msg; public LogType type; }
        static readonly LogEnt[] logRing = new LogEnt[LogRingCap];
        static int logRingPos;

        // events
        static readonly ConcurrentQueue<string> events = new ConcurrentQueue<string>();
        static PerfExtreme self;

        // writer
        Thread writer; volatile bool stopWriter;
        readonly ConcurrentQueue<string> deletes = new ConcurrentQueue<string>();

        // ------------------------------------------------------------------------------------------ setup
        void Awake()
        {
            self = this;
            try { Setup(); }
            catch (Exception e) { Log("setup FAILED, perf logging off: " + e); enabled = false; }
        }

        void Setup()
        {
            dev = Debug.isDebugBuild;
            string content = Arg("-footlong-content") ?? Arg("-porttest-content") ?? RecompPaths.PersistentDataPath;
            dir = Arg("-porttest-perf-dir") ?? Path.Combine(content, "perf_sessions", DateTime.Now.ToString("yyyyMMdd_HHmmss"));
            Directory.CreateDirectory(dir);
            slowMsArg = ArgF("-porttest-perf-slow-ms", 0f);
            dynOn = dev && Arg("-porttest-perf-markers") != "fixed";
            for (int i = 0; i < ExtRing; i++) { extEcs[i] = new float[EcsCap]; extDyn[i] = new float[DynCap]; extFrame[i] = -1; }
            for (int i = 0; i < PoolCap; i++) pool.Push(new SlowRec());

            // GC.GetTotalAllocatedBytes is not in the compile profile; the Mono runtime may have it (a delegate: no boxing per call)
            try
            {
                var m = typeof(GC).GetMethod("GetTotalAllocatedBytes", new[] { typeof(bool) });
                if (m != null) totalAlloc = (Func<bool, long>)Delegate.CreateDelegate(typeof(Func<bool, long>), m);
                if (totalAlloc != null && totalAlloc(false) <= 0) totalAlloc = null;
            }
            catch (Exception) { totalAlloc = null; }

            StartFixedRecorders();
            InstallLoop();
            BuildSchema();

            ftmOn = FrameTimingManager.IsFeatureEnabled();
            ulong f = FrameTimingManager.GetCpuTimerFrequency();
            ftmTickToS = f > 0 ? 1.0 / f : 0;

            if (dev && !Has("-porttest-perf-notrace")) { try { trace = HitchSampler.SharedTrace(null); } catch (Exception) { trace = null; } }
            if (dev && !Has("-porttest-perf-noshaderlog"))
            {
                // development players log "Compiled shader: <name>, pass, stage, keywords" for every program created at
                // run time (names for the shader cause); log only, nothing visible
                try { UnityEngine.Rendering.GraphicsSettings.logWhenShaderIsCompiled = true; } catch (Exception) { }
            }
            if (Has("-porttest-perf-content-trace")) { try { Footlong.Content.ContentLoadManager.ContentTracing = true; } catch (Exception) { } }

            Application.logMessageReceivedThreaded += OnLog;
            Application.focusChanged += OnFocus;
            Application.wantsToQuit += OnWantsToQuit;
            Application.lowMemory += OnLowMemory;
            SceneManager.sceneLoaded += OnSceneLoaded;
            SceneManager.sceneUnloaded += OnSceneUnloaded;
            SceneManager.activeSceneChanged += OnActiveScene;
            InputDevices.deviceConnected += OnDeviceConnected;
            InputDevices.deviceDisconnected += OnDeviceDisconnected;

            rawOn = Has("-porttest-perf-raw");
            if (rawOn && !dev) { Log("-porttest-perf-raw ignored: the profiler stream needs a development player"); rawOn = false; }

            WriteMeta("start");
            writer = new Thread(WriterLoop) { IsBackground = true, Name = "PortTest.PerfWriter" };
            writer.Start();
            if (rawOn) RawStart();
            Log($"on: session folder {dir}; development player {dev}; {fixedRecs.Count(r => r.valid)} of {FixedMarkers.Length} fixed recorders " +
                $"(absent: {(absentFixed.Count == 0 ? "none" : string.Join(", ", absentFixed))}); loop stamps {loopNames.Count}; " +
                $"per-system/dynamic markers {(dynOn ? "on" : "off")}; frame timing stats {ftmOn}; raw profiler stream {rawOn}");
            nextRescan = 0f; nextSecond = 1f;
        }

        void StartFixedRecorders()
        {
            var byName = new Dictionary<string, ProfilerRecorderDescription>();
            ProfilerRecorderHandle.GetAvailable(handles);
            foreach (var h in handles)
            {
                var d = ProfilerRecorderHandle.GetDescription(h);
                if (!byName.ContainsKey(d.Name)) byName[d.Name] = d;
            }
            fixedRecs = new Rec[FixedMarkers.Length];
            for (int i = 0; i < FixedMarkers.Length; i++)
            {
                fixedRecs[i].name = FixedMarkers[i];
                string n = Bare(FixedMarkers[i]);
                if (byName.TryGetValue(n, out var d)) StartFixed(i, d);
                else absentFixed.Add(FixedMarkers[i]);
            }
        }

        static string Bare(string n) => n.StartsWith("main:") ? n.Substring(5) : n;

        void StartFixed(int i, ProfilerRecorderDescription d)
        {
            try
            {
                var opt = ProfilerRecorderOptions.Default;
                if (FixedMarkers[i].StartsWith("main:")) opt |= ProfilerRecorderOptions.CollectOnlyOnCurrentThread;
                fixedRecs[i].r = ProfilerRecorder.StartNew(d.Category, d.Name, 1, opt);
                fixedRecs[i].scale = d.UnitType == ProfilerMarkerDataUnit.TimeNanoseconds ? 1e-6 : 1.0;
                fixedRecs[i].valid = fixedRecs[i].r.Valid;
            }
            catch (Exception) { fixedRecs[i].valid = false; }
        }

        // ------------------------------------------------------------------------------------------ player loop stamps
        void InstallLoop()
        {
            var loop = PlayerLoop.GetCurrentPlayerLoop();
            if (loop.subSystemList == null) { Log("no player loop to stamp"); return; }
            var names = new List<string>();
            var top = loop.subSystemList;
            int nonStamp = 0;
            for (int p = 0; p < top.Length; p++)
            {
                var ph = top[p];
                string pn = ph.type != null ? ph.type.Name : "phase" + p;
                var subs = ph.subSystemList ?? new PlayerLoopSystem[0];
                var list = new List<PlayerLoopSystem>(subs.Length * 2 + 1);
                foreach (var s in subs)
                {
                    if (s.type == typeof(Stamp)) continue;
                    nonStamp++;
                    if (s.type == typeof(LoopTimer.Stamp)) { list.Add(s); continue; }   // ChallengeProbe's timer, if also on
                    list.Add(MakeStamp(names.Count)); names.Add(pn + "." + (s.type != null ? s.type.Name : "?"));
                    list.Add(s);
                }
                list.Add(MakeStamp(names.Count)); names.Add(pn + " (after)");
                ph.subSystemList = list.ToArray();
                top[p] = ph;
            }
            loop.subSystemList = top;
            loopNames.Clear(); loopNames.AddRange(names);
            loopAcc = new long[names.Count];
            loopOutsideIdx = names.Count - 1;
            loopCur = -1;
            loopNonStampCount = nonStamp;
            PlayerLoop.SetPlayerLoop(loop);
        }

        PlayerLoopSystem MakeStamp(int idx) => new PlayerLoopSystem { type = typeof(Stamp), updateDelegate = () => Hit(idx) };

        // true when someone inserted / removed subsystems since our install (Entities adds its groups at boot)
        bool LoopChanged()
        {
            var loop = PlayerLoop.GetCurrentPlayerLoop();
            if (loop.subSystemList == null) return false;
            int n = 0; bool ours = false;
            foreach (var ph in loop.subSystemList)
                if (ph.subSystemList != null)
                    foreach (var s in ph.subSystemList)
                    {
                        if (s.type == typeof(Stamp)) { ours = true; continue; }
                        n++;
                    }
            return !ours || n != loopNonStampCount;
        }

        void Hit(int idx)
        {
            long now = Stopwatch.GetTimestamp();
            if (loopCur >= 0 && loopCur < loopAcc.Length) loopAcc[loopCur] += now - loopLast;
            if (idx == 0)
            {
                if (frameStartTick != 0)
                {
                    try { CloseFrame(now); }
                    catch (Exception e) { if (closeErrors++ < 5) Log("frame close failed: " + e); }
                }
                frameStartTick = now;
                long after = Stopwatch.GetTimestamp();
                selfTicks = after - now;   // charged to the frame that starts here (self_ms column)
                now = after;
            }
            loopCur = idx; loopLast = now;
        }
        int closeErrors;

        // ------------------------------------------------------------------------------------------ schema
        static readonly string[] CoreCols =
        {
            "unity_frame", "dt_ms", "unscaled_dt_ms", "time_scale", "fixed_steps", "self_ms", "slow_ms",
            "gc_count", "gc_delta", "heap_used_mb", "heap_size_mb", "alloc_kb",
            "log_lines", "log_kb", "log_errors", "scene_events", "transition", "paused", "focused", "warmup", "gc_window",
            "xr_running", "xr_refresh_hz", "xr_dropped", "xr_presents", "xr_app_gpu_ms", "xr_comp_gpu_ms", "xr_m2p_ms",
            "pso_total", "variants_total", "fmod_stall_count", "fmod_stall_ms", "fmod_cpu_update", "fmod_cpu_dsp", "fmod_cpu_stream",
            "entities", "raw_seg", "loop_reinstalled", "rows_dropped",
        };
        int topBase;

        void BuildSchema()
        {
            var cols = new List<string>(CoreCols);
            var un = new List<string>(CoreCols.Select(c => c.EndsWith("_ms") ? "ms" : ""));
            topBase = cols.Count;
            for (int k = 0; k < TopN; k++) { cols.Add($"ecs{k}_id"); un.Add("id"); cols.Add($"ecs{k}_ms"); un.Add("ms"); }
            for (int k = 0; k < TopN; k++) { cols.Add($"dyn{k}_id"); un.Add("id"); cols.Add($"dyn{k}_ms"); un.Add("ms"); }
            foreach (var n in loopNames) { cols.Add("loop:" + n); un.Add("ms"); }
            for (int i = 0; i < fixedRecs.Length; i++)
            {
                cols.Add("m:" + fixedRecs[i].name);
                un.Add(fixedRecs[i].valid ? (fixedRecs[i].scale < 1 ? "ms" : "raw") : "absent");
            }
            if (cols.Count > MaxCols) { cols.RemoveRange(MaxCols, cols.Count - MaxCols); un.RemoveRange(MaxCols, un.Count - MaxCols); }
            columns = cols.ToArray(); units = un.ToArray();
            var sb = new StringBuilder();
            sb.Append("{\"schema\":").Append(schemaJson.Count).Append(",\"columns\":[");
            for (int i = 0; i < columns.Length; i++) { if (i > 0) sb.Append(','); Json(sb, columns[i]); }
            sb.Append("],\"units\":[");
            for (int i = 0; i < units.Length; i++) { if (i > 0) sb.Append(','); Json(sb, units[i]); }
            sb.Append("]}");
            lock (namesLock) { schemaJson.Add(sb.ToString()); schemaId = schemaJson.Count - 1; }
        }

        // ------------------------------------------------------------------------------------------ per frame
        void FixedUpdate() { fixedSteps++; }

        void Update()
        {
            long t0 = Stopwatch.GetTimestamp();
            unityFrame = Time.frameCount; unscaledDt = Time.unscaledDeltaTime * 1000f; timeScale = Time.timeScale;
            float now = Time.realtimeSinceStartup;
            try
            {
                if (now >= nextLoopCheck) { nextLoopCheck = now + 5f; if (LoopChanged()) { InstallLoop(); BuildSchema(); loopReinstalled = true; Ev("loop_reinstalled", loopNames.Count + " stamps"); } }
                if (now >= nextRescan) Rescan(now);
                if (now >= nextHands) { nextHands = now + 10f; hands = FindObjectsByType<InteractionHand>(FindObjectsSortMode.None); }
                PollStates();
                if (now >= nextSecond) { nextSecond = now + 1f; Second(); }
                if (rawOn) RawUpdate(now);
            }
            catch (Exception e) { if (updateErrors++ < 5) Log("update failed: " + e); }
            selfTicks += Stopwatch.GetTimestamp() - t0;
        }
        int updateErrors;

        void CloseFrame(long now)
        {
            int f = frameIdx++;
            logFrame = frameIdx;
            double dtMs = (now - frameStartTick) * TickToMs;
            double qpcS = frameStartTick * TickToS;
            double utc = (DateTime.UtcNow - Epoch).TotalMilliseconds - dtMs;
            UpdateBudget();

            long seq = rowWrite;
            bool full = seq - Volatile.Read(ref rowRead) >= RowCap;
            int slot = (int)(seq % RowCap);
            int b = slot * MaxCols;
            var v = rowVals;
            // a full ring still runs the reads (Reset keeps every recorder one frame per read); the row is dropped
            float[] tmp = full ? scratch : v;
            int o = full ? 0 : b;

            // core
            int gc = 0; for (int g = 0; g <= GC.MaxGeneration; g++) gc += GC.CollectionCount(g);
            long alloc = totalAlloc != null ? totalAlloc(false) : -1;
            int ll = Volatile.Read(ref logLines), lb = Volatile.Read(ref logBytes), le = Volatile.Read(ref logErrors);
            int c = 0;
            tmp[o + c++] = unityFrame;
            tmp[o + c++] = (float)dtMs;
            tmp[o + c++] = unscaledDt;
            tmp[o + c++] = timeScale;
            tmp[o + c++] = fixedSteps;
            tmp[o + c++] = (float)(selfTicks * TickToMs);
            tmp[o + c++] = slowMs;
            tmp[o + c++] = gc;
            tmp[o + c++] = gc - gcLast;
            tmp[o + c++] = Mb(UnityEngine.Profiling.Profiler.GetMonoUsedSizeLong());
            tmp[o + c++] = Mb(UnityEngine.Profiling.Profiler.GetMonoHeapSizeLong());
            tmp[o + c++] = alloc >= 0 && allocLast >= 0 ? (alloc - allocLast) / 1024f : float.NaN;
            tmp[o + c++] = ll - logLinesLast;
            tmp[o + c++] = (lb - logBytesLast) / 1024f;
            tmp[o + c++] = le - logErrorsLast;
            tmp[o + c++] = sceneEvents;
            tmp[o + c++] = lastTransition ? 1 : 0;
            tmp[o + c++] = lastPaused ? 1 : 0;
            tmp[o + c++] = lastFocused ? 1 : 0;
            tmp[o + c++] = lastWarmup ? 1 : 0;
            tmp[o + c++] = lastGcWindow ? 1 : 0;
            ReadXr(tmp, o + c); c += 7;
            tmp[o + c++] = trace != null ? trace.totalGraphicsStateCount : float.NaN;
            tmp[o + c++] = trace != null ? trace.variantCount : float.NaN;
            tmp[o + c++] = fmodStallCount; tmp[o + c++] = fmodStallMs; tmp[o + c++] = fmodUpd; tmp[o + c++] = fmodDsp; tmp[o + c++] = fmodStream;
            tmp[o + c++] = entities;
            tmp[o + c++] = rawOn ? rawSeg : float.NaN;
            tmp[o + c++] = loopReinstalled ? 1 : 0;
            tmp[o + c++] = rowsDropped;
            fmodStallCount = fmodStallMs = fmodUpd = fmodDsp = fmodStream = entities = float.NaN;
            gcLast = gc; allocLast = alloc; logLinesLast = ll; logBytesLast = lb; logErrorsLast = le;
            sceneEvents = 0; fixedSteps = 0; loopReinstalled = false;

            // per-system / dynamic
            for (int i = 0; i < ecsN; i++) curEcs[i] = ReadRec(ref ecsRecs[i]);
            for (int i = 0; i < dynN; i++) curDyn[i] = ReadRec(ref dynRecs[i]);
            Top(curEcs, ecsN, ecsUmbrella, tmp, o + topBase);
            Top(curDyn, dynN, null, tmp, o + topBase + 2 * TopN);
            c = topBase + 4 * TopN;
            // loop
            for (int i = 0; i < loopAcc.Length && c < MaxCols; i++) { tmp[o + c++] = (float)(loopAcc[i] * TickToMs); loopAcc[i] = 0; }
            // fixed markers
            for (int i = 0; i < fixedRecs.Length && c < MaxCols; i++) tmp[o + c++] = fixedRecs[i].valid ? ReadRec(ref fixedRecs[i]) : float.NaN;

            if (!full)
            {
                rowHead[slot * 3] = f; rowHead[slot * 3 + 1] = qpcS; rowHead[slot * 3 + 2] = utc;
                rowN[slot] = c; rowSchema[slot] = schemaId;
                Volatile.Write(ref rowWrite, seq + 1);
            }
            else rowsDropped++;

            // ext ring + slow capture
            int e = f % ExtRing;
            Array.Copy(curEcs, extEcs[e], ecsN); Array.Copy(curDyn, extDyn[e], dynN);
            extFrame[e] = f; extDt[e] = (float)dtMs; extQpc[e] = qpcS; extUtc[e] = utc;
            bool slow = dtMs > slowMs;
            if (slow) slowTotal++;
            if (raw != null) RawFrame(f, (float)dtMs, slow);
            if (slow)
            {
                slowThisSecond++;
                bool throttled = slowThisSecond > 30 && (slowThisSecond % 10) != 0;   // a long 10 fps state: every 10th
                if (throttled) slowSkipped++;
                else
                {
                    if (postLeft == 0)
                        for (int back = 2; back >= 1; back--)
                        {
                            int pe = (f - back) % ExtRing;
                            if (f - back >= 0 && extFrame[pe] == f - back) Capture(pe, "pre", null);
                        }
                    Capture(e, "slow", Context());
                }
                postLeft = 5;
            }
            else if (postLeft > 0) { postLeft--; Capture(e, "post", null); }

            // FTM (a few frames late; written as their own blocks)
            if (ftmOn) ReadFtm(f);
        }
        readonly float[] scratch = new float[MaxCols];
        static readonly DateTime Epoch = new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc);
        static float Mb(long b) => b / 1048576f;

        // The recorder is never Reset(): Reset() stops it (2026-12-09 first smoke test: all 0 after frame one), and
        // Reset() + Start() loses the next frame (uncapped smoke test the same day: every recorder had a value in every
        // SECOND frame only). A running recorder of capacity 1 takes one sample per frame, 0 for a frame in which the
        // marker did not fire, so LastValue is the previous frame's value and never a stale one.
        static float ReadRec(ref Rec r)
        {
            if (!r.valid) return float.NaN;
            var rr = r.r;
            if (rr.Count <= 0) return 0f;
            return (float)(rr.LastValue * r.scale);
        }

        void Top(float[] vals, int n, bool[] skip, float[] dst, int at)
        {
            for (int k = 0; k < TopN; k++) { topIdx[k] = -1; topVal[k] = 0f; }
            for (int i = 0; i < n; i++)
            {
                float x = vals[i];
                if (!(x > topVal[TopN - 1]) || (skip != null && skip[i])) continue;
                int k = TopN - 1;
                while (k > 0 && x > topVal[k - 1]) { topVal[k] = topVal[k - 1]; topIdx[k] = topIdx[k - 1]; k--; }
                topVal[k] = x; topIdx[k] = i;
            }
            for (int k = 0; k < TopN; k++) { dst[at + 2 * k] = topIdx[k]; dst[at + 2 * k + 1] = topIdx[k] >= 0 ? topVal[k] : 0f; }
        }

        void ReadXr(float[] v, int at)
        {
            for (int i = 0; i < 7; i++) v[at + i] = float.NaN;
            var d = display;
            if (d == null) return;
            bool running = d.running;
            v[at] = running ? 1 : 0;
            if (!running) return;
            if (d.TryGetDisplayRefreshRate(out float hz)) v[at + 1] = hz;
            if (d.TryGetDroppedFrameCount(out int dropped)) v[at + 2] = dropped;
            if (d.TryGetFramePresentCount(out int presents)) v[at + 3] = presents;
            if (d.TryGetAppGPUTimeLastFrame(out float app)) v[at + 4] = app * 1000f;
            if (d.TryGetCompositorGPUTimeLastFrame(out float comp)) v[at + 5] = comp * 1000f;
            if (d.TryGetMotionToPhoton(out float m2p)) v[at + 6] = m2p * 1000f;
        }

        void UpdateBudget()
        {
            float hz = 0f;
            var d = display;
            if (d != null && d.running && d.TryGetDisplayRefreshRate(out float r) && r > 1f) hz = r;
            if (hz <= 0f) { try { hz = (float)Screen.currentResolution.refreshRateRatio.value; } catch (Exception) { } }
            if (hz <= 1f) hz = 60f;
            budgetMs = 1000f / hz;
            slowMs = slowMsArg > 0f ? slowMsArg : budgetMs * 1.5f;
        }

        void ReadFtm(int f)
        {
            FrameTimingManager.CaptureFrameTimings();
            uint n = FrameTimingManager.GetLatestTimings((uint)ftmBuf.Length, ftmBuf);
            // newest first: walk back to front so blocks go out oldest first
            for (int i = (int)n - 1; i >= 0; i--)
            {
                var t = ftmBuf[i];
                if (t.frameStartTimestamp <= ftmLastStart) continue;
                ftmLastStart = t.frameStartTimestamp;
                long seq = ftmWrite;
                if (seq - Volatile.Read(ref ftmRead) >= ftmRing.Length / 11) continue;
                int b = (int)(seq % (ftmRing.Length / 11)) * 11;
                ftmRing[b] = t.frameStartTimestamp * ftmTickToS;
                ftmRing[b + 1] = t.firstSubmitTimestamp * ftmTickToS;
                ftmRing[b + 2] = t.cpuTimePresentCalled * ftmTickToS;
                ftmRing[b + 3] = t.cpuTimeFrameComplete * ftmTickToS;
                ftmRing[b + 4] = t.cpuFrameTime;
                ftmRing[b + 5] = t.cpuMainThreadFrameTime;
                ftmRing[b + 6] = t.cpuMainThreadPresentWaitTime;
                ftmRing[b + 7] = t.cpuRenderThreadFrameTime;
                ftmRing[b + 8] = t.gpuFrameTime;
                ftmRing[b + 9] = t.syncInterval;
                ftmRing[b + 10] = f;
                Volatile.Write(ref ftmWrite, seq + 1);
            }
        }

        // ------------------------------------------------------------------------------------------ slow records
        void Capture(int ext, string reason, string ctx)
        {
            SlowRec r;
            lock (slowLock) { if (pool.Count == 0) { slowSkipped++; return; } r = pool.Pop(); }
            r.frame = extFrame[ext]; r.dt = extDt[ext]; r.qpc = extQpc[ext]; r.utc = extUtc[ext];
            r.unityFrame = reason == "slow" ? unityFrame : -1;
            r.reason = reason; r.ctx = ctx;
            r.ecsN = ecsN; Array.Copy(extEcs[ext], r.ecs, ecsN);
            r.dynN = dynN; Array.Copy(extDyn[ext], r.dyn, dynN);
            r.schema = schemaId;
            capturedTotal++;
            lock (slowLock) pending.Enqueue(r);
        }

        // main thread, slow frames only (allocates: names, strings)
        string Context()
        {
            var sb = new StringBuilder(256);
            try
            {
                var s = SceneManager.GetActiveScene();
                sb.Append("\"scene\":"); Json(sb, s.IsValid() ? s.name : "?");
                sb.Append(",\"transition\":").Append(lastTransition ? "true" : "false");
                sb.Append(",\"paused\":").Append(lastPaused ? "true" : "false");
                sb.Append(",\"budget_ms\":").Append(F(budgetMs));
                var p = Singleton<Player>.I;
                if (p != null && p.Head != null) { var hp = p.Head.position; sb.Append(",\"head\":[").Append(F(hp.x)).Append(',').Append(F(hp.y)).Append(',').Append(F(hp.z)).Append(']'); }
                sb.Append(",\"held\":{");
                bool first = true;
                foreach (var h in hands)
                {
                    if (h == null) continue;
                    var it = h.HoldingInteractable;
                    if (!first) sb.Append(','); first = false;
                    Json(sb, h.xrHand.ToString()); sb.Append(':');
                    if (it == null) sb.Append("null");
                    else { var root = it.Root != null ? it.Root : it; Json(sb, root.name); }
                }
                sb.Append('}');
                try
                {
                    var w = World.DefaultGameObjectInjectionWorld;
                    if (w != null && w.IsCreated) sb.Append(",\"entities\":").Append(w.EntityManager.UniversalQuery.CalculateEntityCountWithoutFiltering());
                }
                catch (Exception) { }
                sb.Append(",\"gc_mode\":"); Json(sb, UnityEngine.Scripting.GarbageCollector.GCMode.ToString());
            }
            catch (Exception e) { sb.Append(",\"ctx_error\":"); Json(sb, e.GetType().Name); }
            return sb.ToString();
        }

        // ------------------------------------------------------------------------------------------ periodic work
        void Rescan(float now)
        {
            // scene load / boot: +0, 2, 10, 30 s, then every 60 s (markers appear when code first runs)
            float[] steps = { 2f, 8f, 20f };
            nextRescan = now + (rescanStep < steps.Length ? steps[rescanStep] : 60f);
            rescanStep++;
            handles.Clear();
            ProfilerRecorderHandle.GetAvailable(handles);
            // incremental by index (new markers are appended to the list); a full pass only on the first scan after a
            // scene load (under the loading screen): a full pass describes ~3700 handles, a few ms
            bool full = rescanStep == 1;
            int from = full ? 0 : Math.Min(handlesSeen, handles.Count);
            var worlds = new List<string>();
            if (dynOn) foreach (var w in World.All) if (w != null && w.IsCreated) worlds.Add(w.Name + " ");
            int addedEcs = 0, addedDyn = 0, fixedNew = 0;
            Dictionary<string, int> absentIdx = null;
            if (absentFixed.Count > 0)
            {
                absentIdx = new Dictionary<string, int>();
                for (int k = 0; k < fixedRecs.Length; k++) if (!fixedRecs[k].valid) absentIdx[Bare(fixedRecs[k].name)] = k;
            }
            for (int i = from; i < handles.Count; i++)
            {
                var d = ProfilerRecorderHandle.GetDescription(handles[i]);
                string n = d.Name;
                if (n == null) continue;
                if (absentIdx != null && absentIdx.TryGetValue(n, out int k))
                {
                    StartFixed(k, d);
                    if (fixedRecs[k].valid) { absentFixed.Remove(fixedRecs[k].name); absentIdx.Remove(n); fixedNew++; }
                }
                if (!dynOn || d.UnitType != ProfilerMarkerDataUnit.TimeNanoseconds || knownDyn.Contains(n)) continue;
                bool isEcs = false;
                foreach (var wp in worlds) if (n.StartsWith(wp, StringComparison.Ordinal)) { isEcs = true; break; }
                if (isEcs)
                {
                    knownDyn.Add(n);
                    if (ecsN >= EcsCap) continue;
                    if (!TryStart(ref ecsRecs[ecsN], d)) continue;
                    ecsUmbrella[ecsN] = n.EndsWith("Group", StringComparison.Ordinal);
                    lock (namesLock) ecsNames.Add(n);
                    ecsN++; addedEcs++;
                    continue;
                }
                if (!DynCategories.Contains(d.Category.Name) || IsFixed(n) || SkipDyn(n)) { knownDyn.Add(n); continue; }
                knownDyn.Add(n);
                if (dynN >= DynCap) continue;
                if (!TryStart(ref dynRecs[dynN], d)) continue;
                lock (namesLock) dynNames.Add("[" + d.Category.Name + "] " + n);
                dynN++; addedDyn++;
            }
            handlesSeen = handles.Count;
            if (fixedNew > 0) { Ev("fixed_markers_appeared", fixedNew.ToString()); BuildSchema(); }
            if (addedEcs + addedDyn > 0 || fixedNew > 0)
                Log($"recorders: +{addedEcs} systems (total {ecsN}), +{addedDyn} dynamic (total {dynN}), +{fixedNew} fixed; {handles.Count} handles");
        }

        static bool TryStart(ref Rec r, ProfilerRecorderDescription d)
        {
            try
            {
                r.r = ProfilerRecorder.StartNew(d.Category, d.Name, 1);
                r.name = d.Name; r.scale = 1e-6; r.valid = r.r.Valid;
                return r.valid;
            }
            catch (Exception) { return false; }
        }

        static HashSet<string> fixedSet;
        static bool IsFixed(string n)
        {
            if (fixedSet == null) fixedSet = new HashSet<string>(FixedMarkers.Select(Bare));
            return fixedSet.Contains(n);
        }

        static bool SkipDyn(string n)
        {
            foreach (var p in DynSkipPrefixes) if (n.StartsWith(p, StringComparison.Ordinal)) return true;
            return false;
        }

        void PollStates()
        {
            // XR display (found once running; looked for again every 30 frames while there is none)
            if ((display == null || !display.running) && frameIdx % 30 == 0)
            {
                SubsystemManager.GetSubsystems(displays);
                XRDisplaySubsystem d = null;
                foreach (var x in displays) if (x != null && x.running) { d = x; break; }
                if (d != display) { display = d; HookXrInput(); }
            }
            bool run = display != null && display.running;
            if (run != lastDisplayRunning) { lastDisplayRunning = run; Ev("xr_display", run ? "running" : "stopped"); if (run) WriteMeta("xr"); }
            if (run && display.TryGetDisplayRefreshRate(out float hz) && Math.Abs(hz - lastRefresh) > 0.5f)
            {
                Ev("refresh_rate", F(lastRefresh) + " -> " + F(hz));
                lastRefresh = hz;
            }
            bool tr = false;
            try { tr = FLSceneManager._loadingScreen != null || FLSceneManager.IsLoadingNewScene; } catch (Exception) { }
            if (tr != lastTransition) { lastTransition = tr; Ev("transition", tr ? "start" : "end"); }
            bool pa = false;
            try { pa = Pause.IsPaused; } catch (Exception) { }
            if (pa != lastPaused) { lastPaused = pa; Ev("pause", pa ? "paused" : "unpaused"); }
            bool wu = ShaderWarmup.Active;
            if (wu != lastWarmup) { lastWarmup = wu; Ev("shader_warmup", wu ? "start" : "end"); }
            bool gw = GcSmoothing.Busy;
            if (gw != lastGcWindow) { lastGcWindow = gw; Ev("gc_window", gw ? "start" : "end"); }
            if (fmodOk && frameIdx % 30 == 0) PollFmod();
            if (entitiesOk && frameIdx % 30 == 15)
            {
                try
                {
                    var w = World.DefaultGameObjectInjectionWorld;
                    if (w != null && w.IsCreated) entities = w.EntityManager.UniversalQuery.CalculateEntityCountWithoutFiltering();
                }
                catch (Exception e) { entitiesOk = false; Log("entity count off: " + e.GetType().Name); }
            }
        }

        readonly List<XRDisplaySubsystem> displays = new List<XRDisplaySubsystem>();
        readonly List<XRInputSubsystem> inputSubs = new List<XRInputSubsystem>();
        readonly HashSet<XRInputSubsystem> hookedInput = new HashSet<XRInputSubsystem>();
        void HookXrInput()
        {
            try
            {
                SubsystemManager.GetSubsystems(inputSubs);
                foreach (var s in inputSubs)
                    if (s != null && hookedInput.Add(s)) s.trackingOriginUpdated += x => Ev("tracking_origin_updated", "recenter / origin change");
            }
            catch (Exception) { }
        }

        void PollFmod()
        {
            try
            {
                var sys = FMODUnity.RuntimeManager.StudioSystem;
                if (!sys.isValid()) return;
                if (sys.getBufferUsage(out FMOD.Studio.BUFFER_USAGE u) == FMOD.RESULT.OK)
                {
                    fmodStallCount = u.studiocommandqueue.stallcount;
                    fmodStallMs = (float)(u.studiocommandqueue.stalltime * 1000.0);
                }
                if (sys.getCPUUsage(out FMOD.Studio.CPU_USAGE st, out FMOD.CPU_USAGE core) == FMOD.RESULT.OK)
                {
                    fmodUpd = core.update; fmodDsp = core.dsp; fmodStream = core.stream;
                }
            }
            catch (Exception e) { fmodOk = false; Log("FMOD polling off: " + e.GetType().Name + " " + e.Message); }
        }

        System.Diagnostics.Process proc;
        TimeSpan lastCpu; long lastCpuTick;
        void Second()
        {
            var sb = new StringBuilder(256);
            sb.Append("\"slow\":").Append(slowThisSecond).Append(",\"slow_total\":").Append(slowTotal).Append(",\"captured\":").Append(capturedTotal)
              .Append(",\"skipped\":").Append(slowSkipped).Append(",\"rows_dropped\":").Append(rowsDropped)
              .Append(",\"ecs\":").Append(ecsN).Append(",\"dyn\":").Append(dynN).Append(",\"budget_ms\":").Append(F(budgetMs));
            slowThisSecond = 0;
            try
            {
                if (proc == null) proc = System.Diagnostics.Process.GetCurrentProcess();
                proc.Refresh();
                var cpu = proc.TotalProcessorTime; long now = Stopwatch.GetTimestamp();
                if (lastCpuTick != 0) sb.Append(",\"proc_cpu_pct\":").Append(F((float)((cpu - lastCpu).TotalMilliseconds / ((now - lastCpuTick) * TickToMs) * 100.0)));
                lastCpu = cpu; lastCpuTick = now;
                sb.Append(",\"proc_ws_mb\":").Append(F(proc.WorkingSet64 / 1048576f));
            }
            catch (Exception) { }
            try { ThreadPool.GetAvailableThreads(out int w, out int io); sb.Append(",\"threadpool_free\":").Append(w).Append(",\"threadpool_io_free\":").Append(io); } catch (Exception) { }
            try
            {
                var w = World.DefaultGameObjectInjectionWorld;
                if (w != null && w.IsCreated)
                {
                    sb.Append(",\"entities\":").Append(w.EntityManager.UniversalQuery.CalculateEntityCountWithoutFiltering());
                    var archetypes = new Unity.Collections.NativeList<EntityArchetype>(Unity.Collections.Allocator.Temp);
                    w.EntityManager.GetAllArchetypes(archetypes);
                    int chunks = 0; foreach (var a in archetypes) chunks += a.ChunkCount;
                    sb.Append(",\"archetypes\":").Append(archetypes.Length).Append(",\"chunks\":").Append(chunks);
                    archetypes.Dispose();
                }
            }
            catch (Exception) { }
            Ev("sec", null, sb.ToString());
        }

        // ------------------------------------------------------------------------------------------ events
        static void Ev(string kind, string detail, string extraJson = null)
        {
            var me = self;
            var sb = new StringBuilder(128);
            sb.Append("{\"f\":").Append(me != null ? me.frameIdx : -1)
              .Append(",\"t\":").Append((Stopwatch.GetTimestamp() * TickToS).ToString("0.000000", System.Globalization.CultureInfo.InvariantCulture))
              .Append(",\"utc\":").Append(((long)(DateTime.UtcNow - Epoch).TotalMilliseconds).ToString(System.Globalization.CultureInfo.InvariantCulture))
              .Append(",\"k\":"); Json(sb, kind);
            if (detail != null) { sb.Append(",\"d\":"); Json(sb, detail); }
            if (!string.IsNullOrEmpty(extraJson)) sb.Append(',').Append(extraJson);
            sb.Append('}');
            events.Enqueue(sb.ToString());
        }

        static void OnLog(string msg, string stack, LogType type)
        {
            if (msg == null) return;
            Interlocked.Increment(ref logLines);
            Interlocked.Add(ref logBytes, msg.Length + (stack != null ? stack.Length : 0));
            if (type == LogType.Error || type == LogType.Exception || type == LogType.Assert) Interlocked.Increment(ref logErrors);
            if (msg.StartsWith("[PortTest] perf:", StringComparison.Ordinal)) return;
            // the kit's automated runs take screenshots (~100 ms frames) before quitting: not gameplay
            if (msg.StartsWith("[PortTest] screenshot", StringComparison.Ordinal)) Ev("kit_screenshot", null);
            int p = Interlocked.Increment(ref logRingPos) - 1;
            logRing[p & (LogRingCap - 1)] = new LogEnt { frame = logFrame, msg = msg, type = type };
            // rare, high-value lines go to the journal too
            if (msg.StartsWith("[XR]", StringComparison.Ordinal))
            {
                if (msg.Contains("SessionState") || msg.Contains("RefreshRate") || msg.Contains("Error") || msg.Contains("Runtime Name"))
                    Ev("xr_log", Clip(msg, 300));
            }
            else if (msg.StartsWith("Compiled shader", StringComparison.Ordinal) || msg.StartsWith("Uploaded shader", StringComparison.Ordinal)) Ev("shader_compiled", Clip(msg, 300));
            else if (msg.StartsWith("Unloading ", StringComparison.Ordinal) && msg.Contains("unused Asset")) Ev("unload_unused_assets", Clip(msg, 200));
            else if (msg.StartsWith("InitializeOrResetSwapChain", StringComparison.Ordinal)) Ev("swapchain", Clip(msg, 200));
            else if (type == LogType.Exception) Ev("exception", Clip(msg, 300));
        }

        static string Clip(string s, int n) { int nl = s.IndexOf('\n'); if (nl >= 0 && nl < n) n = nl; return s.Length > n ? s.Substring(0, n) : s; }

        void OnFocus(bool f) { lastFocused = f; Ev("focus", f ? "focused" : "lost"); }
        void OnApplicationPause(bool p) => Ev("application_pause", p ? "paused" : "resumed");
        void OnLowMemory() => Ev("low_memory", "Application.lowMemory");
        void OnSceneLoaded(Scene s, LoadSceneMode m) { sceneEvents++; Ev("scene_loaded", s.name + " (" + m + ")"); rescanStep = 0; nextRescan = 0f; nextHands = 0f; }
        void OnSceneUnloaded(Scene s) { sceneEvents++; Ev("scene_unloaded", s.name); }
        void OnActiveScene(Scene a, Scene b) => Ev("active_scene", b.name);
        void OnDeviceConnected(InputDevice d) { Ev("xr_device_connected", d.name + " (" + d.characteristics + ")"); HookXrInput(); }
        void OnDeviceDisconnected(InputDevice d) => Ev("xr_device_disconnected", d.name + " (" + d.characteristics + ")");

        // ------------------------------------------------------------------------------------------ meta
        void WriteMeta(string when)
        {
            var sb = new StringBuilder(2048);
            sb.Append("{\"when\":"); Json(sb, when);
            sb.Append(",\"utc_ms\":").Append(((long)(DateTime.UtcNow - Epoch).TotalMilliseconds).ToString(System.Globalization.CultureInfo.InvariantCulture));
            sb.Append(",\"qpc_s\":").Append((Stopwatch.GetTimestamp() * TickToS).ToString("0.000000", System.Globalization.CultureInfo.InvariantCulture));
            // Mono's Stopwatch is process-relative; FrameTimingManager and the outside sampler use the absolute
            // QueryPerformanceCounter. Both read back to back here give the offset (perf_report joins FTM / sampler with it).
            double qa = QpcAbs();
            sb.Append(",\"qpc_abs_s\":").Append(double.IsNaN(qa) ? "null" : qa.ToString("0.000000", System.Globalization.CultureInfo.InvariantCulture));
            sb.Append(",\"qpc_s_at_abs\":").Append((Stopwatch.GetTimestamp() * TickToS).ToString("0.000000", System.Globalization.CultureInfo.InvariantCulture));
            sb.Append(",\"stopwatch_hz\":").Append(Stopwatch.Frequency);
            sb.Append(",\"ftm_hz\":").Append(FrameTimingManager.GetCpuTimerFrequency());
            sb.Append(",\"ftm_enabled\":").Append(FrameTimingManager.IsFeatureEnabled() ? "true" : "false");
            sb.Append(",\"development\":").Append(dev ? "true" : "false");
            sb.Append(",\"unity\":"); Json(sb, Application.unityVersion);
            sb.Append(",\"graphics\":"); Json(sb, SystemInfo.graphicsDeviceType + " | " + SystemInfo.graphicsDeviceName + " | " + SystemInfo.graphicsDeviceVersion);
            sb.Append(",\"render_threading\":"); Json(sb, SystemInfo.renderingThreadingMode.ToString());
            sb.Append(",\"cpu\":"); Json(sb, SystemInfo.processorType + " x" + SystemInfo.processorCount);
            sb.Append(",\"job_workers\":").Append(Unity.Jobs.LowLevel.Unsafe.JobsUtility.JobWorkerCount);
            sb.Append(",\"gc_incremental\":").Append(UnityEngine.Scripting.GarbageCollector.isIncremental ? "true" : "false");
            sb.Append(",\"xr_active\":").Append(XRSettings.isDeviceActive ? "true" : "false");
            sb.Append(",\"xr_device\":"); Json(sb, XRSettings.loadedDeviceName ?? "");
            sb.Append(",\"xr_eye_texture\":"); Json(sb, XRSettings.eyeTextureWidth + "x" + XRSettings.eyeTextureHeight + " scale " + XRSettings.eyeTextureResolutionScale);
            if (display != null && display.TryGetDisplayRefreshRate(out float hz)) sb.Append(",\"xr_refresh_hz\":").Append(F(hz));
            sb.Append(",\"openxr_runtime\":"); Json(sb, OpenXrRuntime());
            sb.Append(",\"slow_ms\":").Append(F(slowMs)).Append(",\"slow_ms_arg\":").Append(F(slowMsArg));
            sb.Append(",\"dynamic_markers\":").Append(dynOn ? "true" : "false").Append(",\"raw\":").Append(rawOn ? "true" : "false");
            sb.Append(",\"pso_trace\":").Append(trace != null ? "true" : "false");
            sb.Append(",\"total_alloc_api\":").Append(totalAlloc != null ? "true" : "false");
            sb.Append(",\"fixed_absent\":[");
            for (int i = 0; i < absentFixed.Count; i++) { if (i > 0) sb.Append(','); Json(sb, absentFixed[i]); }
            sb.Append("],\"args\":[");
            var a = Args;
            for (int i = 1; i < a.Length; i++) { if (i > 1) sb.Append(','); Json(sb, a[i].Contains("\\") || a[i].Contains("/") ? "<path>" : a[i]); }
            sb.Append("]}");
            metaQueue.Enqueue(sb.ToString());
        }
        readonly ConcurrentQueue<string> metaQueue = new ConcurrentQueue<string>();

        [System.Runtime.InteropServices.DllImport("kernel32.dll")] static extern bool QueryPerformanceCounter(out long count);
        [System.Runtime.InteropServices.DllImport("kernel32.dll")] static extern bool QueryPerformanceFrequency(out long freq);
        static double QpcAbs()
        {
            try { return QueryPerformanceCounter(out long c) && QueryPerformanceFrequency(out long f) && f > 0 ? (double)c / f : double.NaN; }
            catch (Exception) { return double.NaN; }
        }

        static bool OnWantsToQuit() { Ev("quit_requested", "Application.wantsToQuit"); return true; }   // true = no say in quitting

        static string OpenXrRuntime()
        {
            try
            {
                var t = Type.GetType("UnityEngine.XR.OpenXR.OpenXRRuntime, Unity.XR.OpenXR");
                if (t == null) return "OpenXR package not loaded";
                string P(string n) => t.GetProperty(n, BindingFlags.Public | BindingFlags.Static)?.GetValue(null)?.ToString() ?? "?";
                return $"{P("name")} {P("version")} (api {P("apiVersion")}, plugin {P("pluginVersion")})";
            }
            catch (Exception e) { return "? " + e.GetType().Name; }
        }

        // ------------------------------------------------------------------------------------------ writer thread
        void WriterLoop()
        {
            FileStream fs = null; BinaryWriter bw = null; StreamWriter slowW = null, evW = null;
            try
            {
                var utf8 = new UTF8Encoding(false);
                fs = new FileStream(Path.Combine(dir, "frames.bin"), FileMode.Create, FileAccess.Write, FileShare.Read, 1 << 20);
                bw = new BinaryWriter(fs, utf8);
                bw.Write(Encoding.ASCII.GetBytes("PTPERF01"));
                slowW = new StreamWriter(new FileStream(Path.Combine(dir, "slow.jsonl"), FileMode.Create, FileAccess.Write, FileShare.Read), utf8);
                evW = new StreamWriter(new FileStream(Path.Combine(dir, "events.jsonl"), FileMode.Create, FileAccess.Write, FileShare.Read), utf8);
                int schemaWritten = -1, ecsWritten = 0, dynWritten = 0;
                var sb = new StringBuilder(8192);
                bool last = false;
                while (true)
                {
                    bool stopping = stopWriter;
                    while (metaQueue.TryDequeue(out var m)) Block(bw, 5, utf8.GetBytes(m));
                    // names
                    string ecsJ = null, dynJ = null;
                    lock (namesLock)
                    {
                        if (ecsNames.Count > ecsWritten) { ecsJ = NamesJson("ecs", ecsWritten, ecsNames); ecsWritten = ecsNames.Count; }
                        if (dynNames.Count > dynWritten) { dynJ = NamesJson("dyn", dynWritten, dynNames); dynWritten = dynNames.Count; }
                    }
                    if (ecsJ != null) Block(bw, 3, utf8.GetBytes(ecsJ));
                    if (dynJ != null) Block(bw, 3, utf8.GetBytes(dynJ));
                    // rows
                    long w = Volatile.Read(ref rowWrite);
                    for (long s = rowRead; s < w; s++)
                    {
                        int slot = (int)(s % RowCap);
                        int sid = rowSchema[slot];
                        if (sid != schemaWritten)
                        {
                            string sj; lock (namesLock) sj = schemaJson[sid];
                            Block(bw, 1, utf8.GetBytes(sj)); schemaWritten = sid;
                        }
                        int n = rowN[slot];
                        bw.Write((byte)2); bw.Write(24 + 4 * n);
                        bw.Write(rowHead[slot * 3]); bw.Write(rowHead[slot * 3 + 1]); bw.Write(rowHead[slot * 3 + 2]);
                        int b = slot * MaxCols;
                        for (int i = 0; i < n; i++) bw.Write(rowVals[b + i]);
                        Volatile.Write(ref rowRead, s + 1);
                    }
                    // FTM
                    long fw = Volatile.Read(ref ftmWrite);
                    int fcap = ftmRing.Length / 11;
                    for (long s = ftmRead; s < fw; s++)
                    {
                        int b = (int)(s % fcap) * 11;
                        bw.Write((byte)4); bw.Write(88);
                        for (int i = 0; i < 11; i++) bw.Write(ftmRing[b + i]);
                        Volatile.Write(ref ftmRead, s + 1);
                    }
                    bw.Flush();
                    // slow records
                    while (true)
                    {
                        SlowRec r;
                        lock (slowLock) { if (pending.Count == 0) break; r = pending.Dequeue(); }
                        sb.Clear();
                        FormatSlow(sb, r);
                        slowW.WriteLine(sb.ToString());
                        lock (slowLock) { r.ctx = null; pool.Push(r); }
                    }
                    slowW.Flush();
                    while (events.TryDequeue(out var ev)) evW.WriteLine(ev);
                    evW.Flush();
                    while (deletes.TryDequeue(out var path)) { try { if (File.Exists(path)) File.Delete(path); } catch (Exception) { } }
                    if (last) break;
                    if (stopping) { last = true; continue; }   // one more pass after the stop request
                    Thread.Sleep(100);
                }
            }
            catch (Exception e) { Debug.LogWarning("[PortTest] perf: writer thread failed: " + e); }
            finally
            {
                try { bw?.Flush(); fs?.Dispose(); } catch (Exception) { }
                try { slowW?.Dispose(); } catch (Exception) { }
                try { evW?.Dispose(); } catch (Exception) { }
            }
        }

        static void Block(BinaryWriter bw, byte type, byte[] payload) { bw.Write(type); bw.Write(payload.Length); bw.Write(payload); }

        static string NamesJson(string kind, int first, List<string> names)
        {
            var sb = new StringBuilder();
            sb.Append("{\"kind\":"); Json(sb, kind); sb.Append(",\"first\":").Append(first).Append(",\"names\":[");
            for (int i = first; i < names.Count; i++) { if (i > first) sb.Append(','); Json(sb, names[i]); }
            sb.Append("]}");
            return sb.ToString();
        }

        void FormatSlow(StringBuilder sb, SlowRec r)
        {
            sb.Append("{\"frame\":").Append(r.frame).Append(",\"reason\":"); Json(sb, r.reason);
            sb.Append(",\"dt_ms\":").Append(F(r.dt)).Append(",\"qpc_s\":").Append(r.qpc.ToString("0.000000", System.Globalization.CultureInfo.InvariantCulture))
              .Append(",\"utc_ms\":").Append(((long)r.utc).ToString(System.Globalization.CultureInfo.InvariantCulture));
            if (r.unityFrame >= 0) sb.Append(",\"unity_frame\":").Append(r.unityFrame);
            if (r.ctx != null) sb.Append(',').Append(r.ctx);
            sb.Append(",\"ecs\":{");
            bool first = true;
            lock (namesLock)
            {
                for (int i = 0; i < r.ecsN && i < ecsNames.Count; i++)
                {
                    if (!(r.ecs[i] >= 0.01f)) continue;
                    if (!first) sb.Append(','); first = false;
                    Json(sb, ecsNames[i]); sb.Append(':').Append(F(r.ecs[i]));
                }
                sb.Append("},\"dyn\":{");
                first = true;
                for (int i = 0; i < r.dynN && i < dynNames.Count; i++)
                {
                    if (!(r.dyn[i] >= 0.01f)) continue;
                    if (!first) sb.Append(','); first = false;
                    Json(sb, dynNames[i]); sb.Append(':').Append(F(r.dyn[i]));
                }
            }
            sb.Append('}');
            if (r.reason == "slow")
            {
                // log lines of the window (references kept by the threaded log callback)
                sb.Append(",\"logs\":[");
                first = true;
                int end = Volatile.Read(ref logRingPos);
                for (int k = Math.Max(0, end - LogRingCap); k < end; k++)
                {
                    var le = logRing[k & (LogRingCap - 1)];
                    if (le.msg == null || le.frame < r.frame - 2 || le.frame > r.frame + 1) continue;
                    if (!first) sb.Append(','); first = false;
                    sb.Append("{\"f\":").Append(le.frame).Append(",\"type\":"); Json(sb, le.type.ToString()); sb.Append(",\"msg\":"); Json(sb, Clip(le.msg, 160)); sb.Append('}');
                }
                sb.Append(']');
            }
            sb.Append('}');
        }

        // ------------------------------------------------------------------------------------------ tier 2: profiler stream
        sealed class RawSeg { public int index; public string path; public int startFrame, endFrame = -1; public double startQpc; public float worst; public int slow; public float firstSlowAfterS = -1f; public bool kept; }
        RawSeg raw; RawSeg prevSeg; int rawSeg = -1;
        float rawSeconds, rawCapMb; bool rawKeepAll; double rawStartQpc;
        readonly List<RawSeg> keptSegs = new List<RawSeg>();
        static readonly Guid FrameGuid = new Guid("7d4ea6f3-0c5b-4b55-9c4f-5e2b8a3f1d01");
        readonly long[] metaBuf = new long[3];
        string rawDir;

        void RawStart()
        {
            rawSeconds = Math.Max(3f, ArgF("-porttest-perf-raw-seconds", 15f));
            rawCapMb = ArgF("-porttest-perf-raw-cap-mb", 10240f);
            rawKeepAll = Has("-porttest-perf-raw-keepall");
            rawDir = Path.Combine(dir, "raw");
            Directory.CreateDirectory(rawDir);
            try
            {
                UnityEngine.Profiling.Profiler.maxUsedMemory = 256 << 20;
                UnityEngine.Profiling.Profiler.enableAllocationCallstacks = false;
            }
            catch (Exception) { }
            RawOpen();
            Log($"raw profiler stream on: {rawSeconds:0} s segments in {rawDir}, cap {rawCapMb:0} MB, keep all {rawKeepAll}");
        }

        void RawOpen()
        {
            rawSeg++;
            var s = new RawSeg { index = rawSeg, path = Path.Combine(rawDir, $"seg_{rawSeg:0000}"), startFrame = frameIdx, startQpc = Stopwatch.GetTimestamp() * TickToS };
            try
            {
                UnityEngine.Profiling.Profiler.enabled = false;
                UnityEngine.Profiling.Profiler.logFile = s.path;
                UnityEngine.Profiling.Profiler.enableBinaryLog = true;
                UnityEngine.Profiling.Profiler.enabled = true;
            }
            catch (Exception e) { Log("raw: profiler start failed: " + e.Message); rawOn = false; return; }
            raw = s; rawStartQpc = s.startQpc;
            Ev("raw_segment", Path.GetFileName(s.path) + ".raw", "\"seg\":" + s.index + ",\"profiler_ts\":" + ProfilerUnsafeUtility.Timestamp +
               ",\"profiler_ts_num\":" + ProfilerUnsafeUtility.TimestampToNanosecondsConversionRatio.Numerator +
               ",\"profiler_ts_den\":" + ProfilerUnsafeUtility.TimestampToNanosecondsConversionRatio.Denominator);
        }

        void RawFrame(int f, float dt, bool slow)
        {
            if (raw == null) return;
            // our frame index in the profiler frame (PerfRawExport reads it back)
            metaBuf[0] = f; metaBuf[1] = Stopwatch.GetTimestamp(); metaBuf[2] = (long)(dt * 1000f);
            try { UnityEngine.Profiling.Profiler.EmitFrameMetaData(FrameGuid, 0, metaBuf); } catch (Exception) { }
            if (dt > raw.worst) raw.worst = dt;
            if (slow)
            {
                raw.slow++;
                if (raw.firstSlowAfterS < 0f) raw.firstSlowAfterS = (float)(Stopwatch.GetTimestamp() * TickToS - raw.startQpc);
            }
        }

        void RawUpdate(float now)
        {
            if (raw == null) return;
            if (Stopwatch.GetTimestamp() * TickToS - raw.startQpc < rawSeconds) return;
            RawRotate(final: false);
        }

        void RawRotate(bool final)
        {
            var closed = raw;
            closed.endFrame = frameIdx;
            try { UnityEngine.Profiling.Profiler.enabled = false; UnityEngine.Profiling.Profiler.enableBinaryLog = false; } catch (Exception) { }
            raw = null;
            // decide about the segment before the one just closed: keep it when it, or the start of its successor, saw a slow frame
            if (prevSeg != null) Decide(prevSeg, closed.firstSlowAfterS >= 0f && closed.firstSlowAfterS < 3f);
            if (final) Decide(closed, false);
            prevSeg = final ? null : closed;
            if (!final) RawOpen();
        }

        void Decide(RawSeg s, bool nextStartsSlow)
        {
            string file = s.path + ".raw";
            long size = 0; try { size = File.Exists(file) ? new FileInfo(file).Length : 0; } catch (Exception) { }
            s.kept = rawKeepAll || s.slow > 0 || nextStartsSlow;
            if (s.kept)
            {
                keptSegs.Add(s);
                if (!rawKeepAll)
                {
                    long total = 0;
                    foreach (var k in keptSegs) { try { total += new FileInfo(k.path + ".raw").Length; } catch (Exception) { } }
                    while (total > (long)(rawCapMb * 1048576f) && keptSegs.Count > 1)
                    {
                        var mild = keptSegs.OrderBy(k => k.worst).First();
                        long sz = 0; try { sz = new FileInfo(mild.path + ".raw").Length; } catch (Exception) { }
                        keptSegs.Remove(mild); total -= sz;
                        deletes.Enqueue(mild.path + ".raw");
                        Ev("raw_segment_dropped", Path.GetFileName(mild.path) + ".raw","\"seg\":" + mild.index + ",\"reason\":\"cap\"");
                    }
                }
            }
            else deletes.Enqueue(file);
            var sb = new StringBuilder();
            sb.Append("\"seg\":").Append(s.index).Append(",\"file\":"); Json(sb, Path.GetFileName(file));
            sb.Append(",\"frames\":[").Append(s.startFrame).Append(',').Append(s.endFrame).Append("],\"worst_ms\":").Append(F(s.worst))
              .Append(",\"slow\":").Append(s.slow).Append(",\"bytes\":").Append(size).Append(",\"kept\":").Append(s.kept ? "true" : "false");
            Ev("raw_segment_closed", null, sb.ToString());
        }

        // ------------------------------------------------------------------------------------------ shutdown
        void OnApplicationQuit() => Shutdown();
        void OnDestroy() => Shutdown();
        bool shut;
        void Shutdown()
        {
            if (shut || writer == null) return;
            shut = true;
            try
            {
                if (rawOn && raw != null) RawRotate(final: true);
                if (prevSeg != null) { Decide(prevSeg, false); prevSeg = null; }
                Ev("quit", $"frames {frameIdx}, slow {slowTotal}, captured {capturedTotal}, skipped {slowSkipped}, rows dropped {rowsDropped}");
                WriteMeta("end");
                Application.logMessageReceivedThreaded -= OnLog;
                Application.wantsToQuit -= OnWantsToQuit;
                stopWriter = true;
                writer.Join(5000);
                Log($"session written: {dir} ({frameIdx} frames, {slowTotal} slow, {capturedTotal} frame records, {rowsDropped} rows dropped)");
            }
            catch (Exception e) { Log("shutdown: " + e.Message); }
            // release every recorder before the engine tears the profiler down (development players with the per-system
            // and per-script recorders left alive ended with exit code 0xC0000005 after the session was written)
            DisposeRecs(fixedRecs, fixedRecs != null ? fixedRecs.Length : 0);
            DisposeRecs(ecsRecs, ecsN);
            DisposeRecs(dynRecs, dynN);
        }

        static void DisposeRecs(Rec[] recs, int n)
        {
            if (recs == null) return;
            for (int i = 0; i < n && i < recs.Length; i++)
            {
                if (!recs[i].valid) continue;
                recs[i].valid = false;
                try { recs[i].r.Dispose(); } catch (Exception) { }
            }
        }

        // ------------------------------------------------------------------------------------------ helpers
        static string F(float v) => float.IsNaN(v) || float.IsInfinity(v) ? "null" : v.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture);

        static void Json(StringBuilder sb, string s)
        {
            sb.Append('"');
            if (s != null)
                foreach (char ch in s)
                {
                    switch (ch)
                    {
                        case '"': sb.Append("\\\""); break;
                        case '\\': sb.Append("\\\\"); break;
                        case '\n': sb.Append("\\n"); break;
                        case '\r': sb.Append("\\r"); break;
                        case '\t': sb.Append("\\t"); break;
                        default:
                            if (ch < 0x20) sb.Append("\\u").Append(((int)ch).ToString("x4"));
                            else sb.Append(ch);
                            break;
                    }
                }
            sb.Append('"');
        }
    }
}
