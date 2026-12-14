using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace PortTest
{
    // PORT (wp-recomp) - NOT recovered code: ends the game, with the reason on record, when the VR session is lost and
    // Unity's OpenXR shutdown never comes back (a PC-only matter: the headset build has no OpenXR runtime to lose).
    //
    // WHAT IT IS FOR (a player's report, 2026-12-12 to 12-14): a VR runtime ends the session (Virtual Desktop's own
    // runtime: "xrEndFrame: XR_ERROR_RUNTIME_FAILURE", "Unrecoverable runtime error"); the OpenXR plug-in's
    // OpenXRRestarter coroutine logs "Shutting down OpenXR.", yields one frame, then calls DeinitializeLoader ->
    // XRDisplaySubsystem.Stop -> GfxDevice FinishRendering, and the render thread waits in vkQueueWaitIdle for a GPU
    // queue that never empties (the stall minidump of 2026-12-14). The window then stays frozen until the player kills
    // it. This class turns that into an exit after StopSeconds, with one line in the engine log and the debug log, and a
    // marker file the launcher reads (rl_play.py: "The VR session was lost: ...").
    //
    // THE SIGNAL: the plug-in's own Debug.Log("Shutting down OpenXR.") (OpenXRRestarter.RestartCoroutine, package
    //   com.unity.xr.openxr 1.16.1), seen through Application.logMessageReceivedThreaded. It is the only managed sign
    //   that comes before the hang: the "[XR] ... [Error ]" lines are written by the native plug-in straight to the
    //   engine log and never reach managed log handlers (the 2026-12-14 debug log has "Shutting down OpenXR." but none
    //   of them); OpenXRRuntime.wantsToQuit / wantsToRestart are asked only after DeinitializeLoader has returned;
    //   the loader's state is internal and no event announces it. The coroutine logs that line for every shutdown it
    //   runs (a lost session, a runtime asking for a restart or an exit, a failed start retried periodically), so the
    //   line alone only ARMS the guard, and only when:
    //     - an XR display is running at that moment (a desktop run with the runtime hidden never arms it: its failed
    //       start is retried through the same coroutine, with no display running), and
    //     - the game is not quitting (Application.quitting: a normal quit is never touched).
    // DISARMED as soon as the main thread reaches the second frame after the line: the coroutine calls
    //   DeinitializeLoader in the frame right after it (signal frame + 1), so a frame + 2 means the shutdown returned
    //   (a restart that recovers, a quit that goes on, the game going on without VR). Also disarmed by a quit.
    // FIRES when, armed, the main thread has made no progress for StopSeconds (progress = RecompRuntime's Update, every
    //   frame, recorded only while armed). In debug mode (Play (Debug)) it first waits for the launcher's stall
    //   snapshot (rl_debug.py writes debug_<stamp>_stallN.dmp about 5 s into a stall, then a "--- stall snapshot N"
    //   section into debug_<stamp>_system.txt: that section appearing is the sign the dump is complete), at most until
    //   DebugWaitCapSeconds; it does not wait when there is no such file (a debug log without the launcher's record) or
    //   when the launcher has already taken its last snapshot (STALL_DUMPS_MOST).
    // THE EXIT: on the guard's own thread (the main thread is the one that hangs): the debug log line (written and
    //   flushed to Windows at once), the marker <engine log>.vrlost.txt, the engine log line (Debug.LogError), a short
    //   pause for the log writer, then TerminateProcess(GetCurrentProcess(), ExitCode). Not Environment.Exit or
    //   Application.Quit: both run managed and engine shutdown that waits for the main thread or the render thread,
    //   which are the stuck ones. A backstop thread terminates the process the same way if any of the steps before it
    //   blocks. Nothing is cleaned up: no OnApplicationQuit / Application.quitting, no settings save, no FMOD or OpenXR
    //   teardown, no DLL detach. That is what a kill from the Task Manager does too. The game's saves are written on the
    //   main thread only (SaveManager.LateUpdate, OnApplicationFocus, OnApplicationQuit; SaveDataScope.Save writes
    //   synchronously), and the main thread is stopped inside the OpenXR shutdown, so no save can be half-written and
    //   nothing is lost that a kill would not lose.
    // COST when nothing happens: one length comparison per Unity log message, one field read per frame; no thread.
    //
    // RecompRuntime calls Boot once and Tick every frame. The probe (RecompXrLossGuardProbe, -porttest-xrlost) drives
    // it through the Test* hooks below.
    public static class RecompXrLossGuard
    {
        public const string ShutdownMessage = "Shutting down OpenXR.";
        public const int ExitCode = 22610;                   // 0x5852 ("XR"); rl_play.py EXIT_VR_LOST
        public const double StopSeconds = 8.0;               // the main thread stopped this long after the signal
        public const double DebugWaitCapSeconds = 20.0;      // debug mode: the longest wait for the stall snapshot
        public const string MarkerSuffix = ".vrlost.txt";    // beside the engine log; rl_play.py VR_LOST_SUFFIX
        const string SnapshotHeader = "--- stall snapshot ";  // rl_debug.py Session.snapshot
        const int DumpsMost = 4;                              // rl_debug.py STALL_DUMPS_MOST
        const int PollMs = 250;
        const int BackstopMs = 5000;
        const int LogSettleMs = 300;

        // ---- test hooks (the probe only; all null / false in play)
        internal static Func<double> TestClock;              // seconds; instead of the Stopwatch
        internal static volatile bool TestFreezeProgress;    // Tick records nothing: a stopped main thread
        internal static Action<int> TestExit;                // instead of TerminateProcess (and no backstop thread)
        internal static string TestMarkerPath;               // instead of <engine log>.vrlost.txt
        internal static string TestEngineLogPath;            // where the last XR error line is looked for
        internal static bool TestAssumeXr;                   // count an XR display as running at the signal
        internal static string TestDebugSystemFile;          // debug mode with this launcher record

        // ---- what happened (read by the probe and the debug log)
        public static int Arms { get; private set; }
        public static int Disarms { get; private set; }
        public static int Exits { get; private set; }
        public static bool Armed => armed != 0;
        public static bool WaitingForSnapshot { get; private set; }
        public static string LastReason { get; private set; }
        public static string LastMarker { get; private set; }
        public static string LastDisarm { get; private set; }

        static readonly object gate = new object();
        static int mainThreadId = -1;
        static string enginePath;
        static volatile int armed;
        static volatile bool quitRequested;
        static int fired;
        static bool watcherRunning;
        static volatile bool pendingNote;
        // the arming (under gate)
        static int signalFrame;
        static double signalAt;
        static DateTime signalWall;
        static string runtimeName = "?", loaderState = "?";
        static string debugSystem;
        static int snapshotBase;
        // the main thread's last progress while armed (Tick)
        static volatile int lastFrame;
        static long lastProgressBits;

        // ============================================================================================ start
        public static void Boot()
        {
            if (mainThreadId >= 0) return;
            mainThreadId = Thread.CurrentThread.ManagedThreadId;
            try { enginePath = Application.consoleLogPath; } catch (Exception) { enginePath = null; }
            Application.logMessageReceivedThreaded += OnLog;
            Application.quitting += OnQuitting;
        }

        static double Clock()
        {
            var t = TestClock;
            return t != null ? t() : Stopwatch.GetTimestamp() / (double)Stopwatch.Frequency;
        }

        static double LastProgress => BitConverter.Int64BitsToDouble(Interlocked.Read(ref lastProgressBits));

        // ============================================================================================ main thread
        public static void Tick()
        {
            if (armed == 0) return;
            if (pendingNote)
            {
                pendingNote = false;
                Debug.Log($"[Recomp] vr guard: OpenXR is shutting down without a quit (frame {signalFrame}, OpenXR state {loaderState}, runtime {runtimeName}); " +
                          $"if the main thread stops for {StopSeconds:0} s now, the game ends with exit code {ExitCode}");
            }
            if (TestFreezeProgress) return;
            lastFrame = Time.frameCount;
            Interlocked.Exchange(ref lastProgressBits, BitConverter.DoubleToInt64Bits(Clock()));
        }

        static void OnQuitting()
        {
            quitRequested = true;
        }

        static void OnLog(string condition, string stackTrace, LogType type)
        {
            if (type != LogType.Log || condition == null || condition.Length != ShutdownMessage.Length) return;
            if (!string.Equals(condition, ShutdownMessage, StringComparison.Ordinal)) return;
            try { Signal(); } catch (Exception) { }
        }

        // the plug-in's line, on the main thread (a coroutine): arm if a session was running and nobody asked to quit
        static void Signal()
        {
            if (quitRequested || Volatile.Read(ref fired) != 0) return;
            if (Thread.CurrentThread.ManagedThreadId != mainThreadId) return;     // never seen; Unity calls below need it
            bool xr = TestAssumeXr || RecompRuntime.ActiveDisplay() != null;
            if (!xr) return;                                                     // no session (desktop, a retried start)
            lock (gate)
            {
                signalFrame = Time.frameCount;
                signalAt = Clock();
                signalWall = DateTime.Now;
                runtimeName = RuntimeName();
                loaderState = LoaderState();
                lastFrame = signalFrame;
                Interlocked.Exchange(ref lastProgressBits, BitConverter.DoubleToInt64Bits(signalAt));
                debugSystem = DebugSystemFile();
                snapshotBase = debugSystem != null ? CountSnapshots(debugSystem) : 0;
                if (snapshotBase >= DumpsMost) debugSystem = null;               // the launcher takes no more
                WaitingForSnapshot = false;
                armed = 1;
                Arms++;
                pendingNote = true;
                if (!watcherRunning)
                {
                    watcherRunning = true;
                    new Thread(Watch) { IsBackground = true, Name = "RETUBED VR-loss guard" }.Start();
                }
            }
            if (RecompDebugLog.Active)
                RecompDebugLog.Event($"vr guard armed: OpenXR shutting down without a quit (OpenXR state {loaderState}, runtime {runtimeName}); " +
                                     $"waiting for frame {signalFrame + 2}, else the game ends after {StopSeconds:0} s of no progress" +
                                     (debugSystem != null ? $" and the launcher's stall snapshot (at most {DebugWaitCapSeconds:0} s)" : ""));
        }

        // ============================================================================================ the guard's thread
        enum Decision { Wait, Stop, Fire }

        static void Watch()
        {
            while (true)
            {
                Thread.Sleep(PollMs);
                Decision d;
                try { d = Evaluate(Clock()); }
                catch (Exception) { d = Decision.Wait; }
                if (d == Decision.Wait) continue;
                if (d == Decision.Fire)
                {
                    try { Fire(); }
                    catch (Exception) { Terminate(); }   // the decision stands even if the record fails
                }
                lock (gate)
                {
                    if (armed != 0 && d != Decision.Fire) continue;   // armed again meanwhile: keep watching
                    watcherRunning = false;
                    return;
                }
            }
        }

        static Decision Evaluate(double now)
        {
            string disarm = null;
            Decision result;
            lock (gate)
            {
                if (armed == 0) return Decision.Stop;
                if (Volatile.Read(ref fired) != 0) return Decision.Stop;
                int frame = lastFrame;
                double stopped = now - LastProgress;
                if (quitRequested) disarm = "the game is quitting";
                else if (frame >= signalFrame + 2) disarm = $"the OpenXR shutdown came back: the main thread reached frame {frame}";
                if (disarm != null)
                {
                    armed = 0;
                    Disarms++;
                    LastDisarm = disarm;
                    WaitingForSnapshot = false;
                    result = Decision.Stop;
                }
                else if (stopped < StopSeconds) result = Decision.Wait;
                else if (debugSystem != null && stopped < DebugWaitCapSeconds && CountSnapshots(debugSystem) <= snapshotBase)
                {
                    WaitingForSnapshot = true;
                    result = Decision.Wait;
                }
                else result = Decision.Fire;
            }
            if (disarm != null && RecompDebugLog.Active) RecompDebugLog.Event("vr guard disarmed: " + disarm);
            return result;
        }

        static void Fire()
        {
            if (Interlocked.CompareExchange(ref fired, 1, 0) != 0) return;
            var exit = TestExit;
            if (exit == null) new Thread(Backstop) { IsBackground = true, Name = "RETUBED VR-loss backstop" }.Start();
            double stopped;
            int frame;
            string state, runtime, snapshot;
            lock (gate)
            {
                stopped = Clock() - LastProgress;
                frame = lastFrame;
                state = loaderState;
                runtime = runtimeName;
                snapshot = debugSystem == null ? null
                    : CountSnapshots(debugSystem) > snapshotBase ? "after the launcher's stall snapshot" : $"without the launcher's stall snapshot (none after {DebugWaitCapSeconds:0} s)";
                WaitingForSnapshot = false;
            }
            string error = Safe(() => LastXrError(TestEngineLogPath ?? enginePath));
            bool lost = error != null || (state != null && state.IndexOf("Loss", StringComparison.Ordinal) >= 0);
            DateTime since = DateTime.Now - TimeSpan.FromSeconds(Math.Max(0, stopped));
            string line = "[Recomp] VR session lost: OpenXR shut down without a quit" +
                          (error != null ? $" after the VR runtime reported an error ({error})" : "") +
                          $" (OpenXR state {state}, runtime {runtime}), and the main thread has not moved for {stopped.ToString("0.0", CultureInfo.InvariantCulture)} s " +
                          $"(since {since.ToString("HH:mm:ss.fff", CultureInfo.InvariantCulture)}, frame {frame}){(snapshot != null ? ", " + snapshot : "")}; " +
                          $"the game ends now (exit code {ExitCode})" + (exit != null ? " [test: nothing ends]" : "");
            LastReason = line;
            // 1. the debug log: written and handed to Windows at once (Line flushes); survives TerminateProcess
            if (RecompDebugLog.Active) Safe(() => { RecompDebugLog.Line("VRLOST", line); return null; });
            // 2. the marker the launcher reads
            var m = new StringBuilder();
            m.Append("RETUBED: the VR session was lost and the game ended itself\n");
            m.Append("kind: ").Append(lost ? "error" : "ended").Append('\n');
            m.Append("time: ").Append(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture)).Append('\n');
            m.Append("openxr_shutdown_seen: ").Append(signalWall.ToString("yyyy-MM-dd HH:mm:ss.fff", CultureInfo.InvariantCulture))
             .Append(" (frame ").Append(signalFrame.ToString(CultureInfo.InvariantCulture)).Append(")\n");
            m.Append("main_thread_stopped_seconds: ").Append(stopped.ToString("0.0", CultureInfo.InvariantCulture)).Append('\n');
            m.Append("openxr_state: ").Append(state).Append('\n');
            m.Append("runtime: ").Append(runtime).Append('\n');
            m.Append("last_xr_error: ").Append(error ?? "").Append('\n');
            if (snapshot != null) m.Append("debug_snapshot: ").Append(snapshot).Append('\n');
            m.Append("exit_code: ").Append(ExitCode.ToString(CultureInfo.InvariantCulture)).Append('\n');
            m.Append("line: ").Append(line).Append('\n');
            LastMarker = m.ToString();
            string marker = TestMarkerPath ?? (!string.IsNullOrEmpty(enginePath) ? enginePath + MarkerSuffix : null);
            if (marker != null) Safe(() => { File.WriteAllText(marker, LastMarker, new UTF8Encoding(false)); return null; });
            // 3. the engine log (the riskiest step: the backstop covers it)
            Safe(() => { Debug.LogError(line); return null; });
            Exits++;
            if (exit != null)
            {
                exit(ExitCode);
                return;
            }
            Thread.Sleep(LogSettleMs);
            Terminate();
        }

        static void Backstop()
        {
            Thread.Sleep(BackstopMs);
            Terminate();
        }

        static void Terminate()
        {
            if (TestExit != null) return;    // never in a test
            try { TerminateProcess(GetCurrentProcess(), (uint)ExitCode); }
            catch (Exception) { }
        }

        [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
        [DllImport("kernel32.dll")] static extern bool TerminateProcess(IntPtr process, uint exitCode);

        // ============================================================================================ helpers
        static string Safe(Func<string> f)
        {
            try { return f(); } catch (Exception) { return null; }
        }

        static string RuntimeName()
        {
            try
            {
                var t = Type.GetType("UnityEngine.XR.OpenXR.OpenXRRuntime, Unity.XR.OpenXR");
                if (t == null) return "(no OpenXR plug-in)";
                string P(string n) { try { return t.GetProperty(n, BindingFlags.Public | BindingFlags.Static)?.GetValue(null)?.ToString() ?? ""; } catch (Exception) { return "?"; } }
                return $"'{P("name")}' {P("version")}";
            }
            catch (Exception) { return "?"; }
        }

        // the native event the loader saw last (OpenXRLoaderBase.currentOpenXRState): what made the plug-in shut down
        static string LoaderState()
        {
            try
            {
                var t = Type.GetType("UnityEngine.XR.OpenXR.OpenXRLoaderBase, Unity.XR.OpenXR");
                var loader = t?.GetProperty("Instance", BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Static)?.GetValue(null);
                var f = t?.GetField("currentOpenXRState", BindingFlags.NonPublic | BindingFlags.Instance);
                return loader != null && f != null ? f.GetValue(loader)?.ToString() ?? "?" : "?";
            }
            catch (Exception) { return "?"; }
        }

        // debug mode: the launcher's record of this session (rl_debug.py paths: debug_<stamp>.log -> debug_<stamp>_system.txt),
        // or null when there is none to wait for
        static string DebugSystemFile()
        {
            string path = TestDebugSystemFile;
            if (path == null)
            {
                if (!RecompDebugLog.Active || string.IsNullOrEmpty(RecompDebugLog.FilePath)) return null;
                string log = RecompDebugLog.FilePath;
                path = Path.Combine(Path.GetDirectoryName(log) ?? "", Path.GetFileNameWithoutExtension(log) + "_system.txt");
            }
            return File.Exists(path) ? path : null;
        }

        internal static int CountSnapshots(string path)
        {
            try
            {
                string text;
                using (var s = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                using (var r = new StreamReader(s)) text = r.ReadToEnd();
                int n = 0;
                for (int i = text.IndexOf(SnapshotHeader, StringComparison.Ordinal); i >= 0; i = text.IndexOf(SnapshotHeader, i + 1, StringComparison.Ordinal)) n++;
                return n;
            }
            catch (Exception) { return 0; }
        }

        // the last "[XR] ... [Error  ] <call>: XR_ERROR_..." line of the engine log (its last MiB), as "<call>: XR_ERROR_...";
        // else the last "[XR] ... [Error  ]" line; null when there is none. The native plug-in writes these to the engine
        // log only, so the file is read.
        internal static string LastXrError(string path)
        {
            if (string.IsNullOrEmpty(path) || !File.Exists(path)) return null;
            string text;
            using (var s = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            {
                long start = Math.Max(0, s.Length - (1 << 20));
                s.Seek(start, SeekOrigin.Begin);
                using (var r = new StreamReader(s, Encoding.UTF8)) text = r.ReadToEnd();
            }
            return LastXrErrorIn(text);
        }

        internal static string LastXrErrorIn(string text)
        {
            if (string.IsNullOrEmpty(text)) return null;
            string any = null;
            var lines = text.Split('\n');
            for (int i = lines.Length - 1; i >= 0; i--)
            {
                string l = lines[i];
                int xr = l.IndexOf("[XR]", StringComparison.Ordinal);
                if (xr < 0) continue;
                int err = l.IndexOf("[Error", xr, StringComparison.Ordinal);
                if (err < 0) continue;
                int close = l.IndexOf(']', err);
                if (close < 0) continue;
                string msg = l.Substring(close + 1).Trim();
                if (msg.Length == 0) continue;
                if (msg.Length > 200) msg = msg.Substring(0, 200);
                if (msg.IndexOf("XR_ERROR_", StringComparison.Ordinal) >= 0) return msg;
                if (any == null) any = msg;
            }
            return any;
        }

        // ============================================================================================ the probe
        // back to a clean state between checks (hooks stay as the probe set them)
        internal static void TestReset()
        {
            lock (gate)
            {
                armed = 0;
                quitRequested = false;
                Interlocked.Exchange(ref fired, 0);
                pendingNote = false;
                WaitingForSnapshot = false;
                LastReason = LastMarker = LastDisarm = null;
            }
        }

        // what Application.quitting does
        internal static void TestQuit() => OnQuitting();
    }
}
