using System;
using System.Collections;
using System.IO;
using System.Threading;
using UnityEngine;

namespace PortTest
{
    // -porttest-xrlost (desktop): RecompXrLossGuard with a made-up clock, a made-up stopped main thread (Tick records
    // nothing while TestFreezeProgress is on), and the exit replaced by a recorder. The plug-in's line is logged for real
    // (Debug.Log("Shutting down OpenXR.")), so the guard's own log handler sees it as in play.
    //   no signal       a stopped main thread alone does nothing (no thread, no exit): a plain stall is the debug log's
    //   no session      the line in a session with no XR display running arms nothing (desktop, a retried start)
    //   moving on       armed, the main thread reaches the second frame after the line: disarmed, never an exit
    //   quit            armed, then the game quits (Application.quitting): disarmed, never an exit
    //   short stop      a stop shorter than StopSeconds does nothing; the main thread moving again disarms it
    //   exit            a stop of StopSeconds: one exit with ExitCode, the reason line, the marker file with the last XR
    //                   error from the engine log; exactly once, also when the stop goes on
    //   debug: waits    debug mode with the launcher's record: no exit until its stall snapshot section appears
    //   debug: cap      no snapshot ever comes: the exit at DebugWaitCapSeconds
    //   debug: no record   no launcher record (system file missing): no wait, the exit at StopSeconds
    //   XR error line   the engine log's last "[XR] ... [Error ] ...XR_ERROR_..." line is the one reported
    // Logs "[PortTest] xrlost: <check>: PASS|FAIL ..." and "[PortTest] xrlost: N passed, M failed".
    public sealed class RecompXrLossGuardProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-xrlost") < 0) return;
            var go = new GameObject("PortTest.RecompXrLossGuardProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompXrLossGuardProbe>();
        }

        int passed, failed;
        static long nowBits;
        int exitCalls, lastCode;
        string dir;

        static double Now => BitConverter.Int64BitsToDouble(Interlocked.Read(ref nowBits));
        static void SetNow(double v) => Interlocked.Exchange(ref nowBits, BitConverter.DoubleToInt64Bits(v));
        static void Advance(double s) => SetNow(Now + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] xrlost: {name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Seconds(float s)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < s) yield return null;
        }

        static IEnumerator Frames(int n)
        {
            for (int i = 0; i < n; i++) yield return null;
        }

        string State() => $"armed {RecompXrLossGuard.Armed}, arms {RecompXrLossGuard.Arms}, disarms {RecompXrLossGuard.Disarms}, exits {exitCalls} (code {lastCode}), " +
                          $"waiting for the snapshot {RecompXrLossGuard.WaitingForSnapshot}, last disarm '{RecompXrLossGuard.LastDisarm}'";

        void Fresh(bool xr, string debugSystem = null)
        {
            RecompXrLossGuard.TestReset();
            RecompXrLossGuard.TestFreezeProgress = false;
            RecompXrLossGuard.TestAssumeXr = xr;
            RecompXrLossGuard.TestDebugSystemFile = debugSystem;
            exitCalls = 0;
            lastCode = 0;
            try { File.Delete(Path.Combine(dir, "marker.txt")); } catch (Exception) { }
        }

        // the plug-in's line, then (as a hung DeinitializeLoader) no progress from the next frame on
        static void ShutdownAndStop()
        {
            Debug.Log(RecompXrLossGuard.ShutdownMessage);
            RecompXrLossGuard.TestFreezeProgress = true;
        }

        IEnumerator Start()
        {
            yield return Seconds(3f);   // the Hub settles

            dir = Path.Combine(Application.temporaryCachePath, "xrlost_probe");
            Directory.CreateDirectory(dir);
            string engine = Path.Combine(dir, "player_test.log");
            File.WriteAllText(engine,
                "2026-12-14T06:58:41.254Z|0x47b8|Setting linear velocity of a kinematic body is not supported.\n" +
                "2026-12-14T06:58:41.995Z|0x4930|[XR] [18736] [01:58:41.995][Error  ] xrEndFrame: XR_ERROR_RUNTIME_FAILURE\n" +
                "[XR] [18736] [01:58:41.995][Error  ] Unrecoverable runtime error has occurred, shutting down XR experience\n" +
                "[XR] [18736] [01:58:41.996][Info   ] [FAILURE] xrEndFrame: XR_ERROR_RUNTIME_FAILURE (1x)\n" +
                "Shutting down OpenXR.\n");
            SetNow(1000.0);
            RecompXrLossGuard.TestClock = () => Now;
            RecompXrLossGuard.TestExit = code => { exitCalls++; lastCode = code; };
            RecompXrLossGuard.TestMarkerPath = Path.Combine(dir, "marker.txt");
            RecompXrLossGuard.TestEngineLogPath = engine;
            double stopS = RecompXrLossGuard.StopSeconds, capS = RecompXrLossGuard.DebugWaitCapSeconds;

            // XR error line
            string e1 = RecompXrLossGuard.LastXrError(engine);
            string e2 = RecompXrLossGuard.LastXrErrorIn("[XR] [1] [00:00:01.000][Error  ] xrGetSystem: XR_ERROR_FORM_FACTOR_UNAVAILABLE\n" +
                                                        "[XR] [1] [00:00:02.000][Error  ] something without a code\nplain line\n");
            string e3 = RecompXrLossGuard.LastXrErrorIn("no XR lines at all\n[XR] [1] [00:00:01.000][Info   ] fine\n");
            Check("XR error line: the last one with an XR_ERROR code, its call and code only",
                e1 == "xrEndFrame: XR_ERROR_RUNTIME_FAILURE" && e2 == "xrGetSystem: XR_ERROR_FORM_FACTOR_UNAVAILABLE" && e3 == null,
                $"engine log: '{e1}'; two errors: '{e2}'; none: '{e3 ?? "null"}'");

            // no signal: a stopped main thread alone
            Fresh(true);
            int arms0 = RecompXrLossGuard.Arms;
            RecompXrLossGuard.TestFreezeProgress = true;
            Advance(stopS * 4);
            yield return Seconds(1f);
            Check("no signal: a stopped main thread alone does nothing", exitCalls == 0 && RecompXrLossGuard.Arms == arms0 && !RecompXrLossGuard.Armed, State());

            // no session: the line with no XR display running
            Fresh(false);
            ShutdownAndStop();
            Advance(stopS * 4);
            yield return Seconds(1f);
            Check("no session: the line with no XR display running arms nothing", exitCalls == 0 && RecompXrLossGuard.Arms == arms0 && !RecompXrLossGuard.Armed, State());

            // moving on: a shutdown that comes back
            Fresh(true);
            int disarms0 = RecompXrLossGuard.Disarms;
            Debug.Log(RecompXrLossGuard.ShutdownMessage);
            bool armedAtOnce = RecompXrLossGuard.Armed && RecompXrLossGuard.Arms == arms0 + 1;
            yield return Frames(4);
            yield return Seconds(0.6f);
            Advance(stopS * 4);
            yield return Seconds(1f);
            Check("moving on: armed by the line, disarmed when the main thread reaches the second frame after it; no exit",
                armedAtOnce && !RecompXrLossGuard.Armed && RecompXrLossGuard.Disarms == disarms0 + 1 && exitCalls == 0, $"armed at once {armedAtOnce}; {State()}");

            // quit: armed, then the game quits
            Fresh(true);
            ShutdownAndStop();
            Advance(1);
            yield return Seconds(0.6f);
            bool armedBeforeQuit = RecompXrLossGuard.Armed;
            RecompXrLossGuard.TestQuit();
            Advance(stopS * 4);
            yield return Seconds(1f);
            bool quitOk = armedBeforeQuit && !RecompXrLossGuard.Armed && exitCalls == 0;
            string quitState = State();
            int armsQuit = RecompXrLossGuard.Arms;
            ShutdownAndStop();                      // a line while the game quits arms nothing
            Advance(stopS * 4);
            yield return Seconds(1f);
            bool quitLine = RecompXrLossGuard.Arms == armsQuit && !RecompXrLossGuard.Armed && exitCalls == 0;
            Check("quit: a quit disarms the guard, a line during a quit arms nothing, never an exit", quitOk && quitLine,
                  $"armed before the quit {armedBeforeQuit}; after the quit: {quitState}; after a line during the quit: {State()}");

            // short stop
            Fresh(true);
            disarms0 = RecompXrLossGuard.Disarms;
            ShutdownAndStop();
            Advance(stopS - 1.0);
            yield return Seconds(1f);
            bool waited = RecompXrLossGuard.Armed && exitCalls == 0;
            string shortState = State();
            RecompXrLossGuard.TestFreezeProgress = false;
            yield return Frames(4);
            yield return Seconds(0.6f);
            Check($"short stop: {stopS - 1.0:0} s does nothing; the main thread moving again disarms it",
                waited && !RecompXrLossGuard.Armed && RecompXrLossGuard.Disarms == disarms0 + 1 && exitCalls == 0, $"after the stop: {shortState}; after moving: {State()}");

            // exit
            Fresh(true);
            ShutdownAndStop();
            Advance(stopS - 0.5);
            yield return Seconds(1f);
            bool notYet = exitCalls == 0;
            Advance(1.0);
            yield return Seconds(1f);
            string reason = RecompXrLossGuard.LastReason ?? "";
            string marker = File.Exists(RecompXrLossGuard.TestMarkerPath) ? File.ReadAllText(RecompXrLossGuard.TestMarkerPath) : "";
            bool once = exitCalls == 1 && lastCode == RecompXrLossGuard.ExitCode;
            bool reasonOk = reason.StartsWith("[Recomp] VR session lost: OpenXR shut down without a quit", StringComparison.Ordinal)
                            && reason.Contains("(xrEndFrame: XR_ERROR_RUNTIME_FAILURE)") && reason.Contains("has not moved for " + (stopS + 0.5).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture) + " s")
                            && reason.Contains($"exit code {RecompXrLossGuard.ExitCode}");
            bool markerOk = marker.Contains("kind: error\n") && marker.Contains("last_xr_error: xrEndFrame: XR_ERROR_RUNTIME_FAILURE\n")
                            && marker.Contains($"exit_code: {RecompXrLossGuard.ExitCode}\n") && marker.Contains("main_thread_stopped_seconds: ")
                            && marker.Contains("\nline: [Recomp] VR session lost") && !marker.Contains("debug_snapshot:");
            Advance(stopS * 4);
            yield return Seconds(1f);
            Check($"exit: not at {stopS - 0.5:0.0} s; at {stopS + 0.5:0.0} s one exit with code {RecompXrLossGuard.ExitCode}, the reason line, and the marker; exactly once",
                notYet && once && exitCalls == 1 && reasonOk && markerOk,
                $"before {notYet}; {State()}; reason ok {reasonOk}: {reason}; marker ok {markerOk}: {marker.Replace("\n", " | ")}");

            // debug: waits for the launcher's stall snapshot
            string system = Path.Combine(dir, "debug_test_system.txt");
            File.WriteAllText(system, "=== RETUBED debug session test ===\n--- before the start ---\n");
            Fresh(true, system);
            ShutdownAndStop();
            Advance(stopS + 2);
            yield return Seconds(1f);
            bool held = exitCalls == 0 && RecompXrLossGuard.WaitingForSnapshot;
            string heldState = State();
            File.AppendAllText(system, "\n--- stall snapshot 1 (2026-12-14 01:58:47 local time): the game had stood still for 5 s ---\n");
            yield return Seconds(1f);
            string dReason = RecompXrLossGuard.LastReason ?? "";
            Check("debug: no exit before the launcher's snapshot section, the exit once it is there",
                held && exitCalls == 1 && dReason.Contains("after the launcher's stall snapshot"), $"before the section: {heldState}; after: {State()}; {dReason}");

            // debug: the cap
            Fresh(true, system);         // the file now holds one snapshot: the next one is what is waited for
            ShutdownAndStop();
            Advance(capS - 1);
            yield return Seconds(1f);
            bool capHeld = exitCalls == 0;
            Advance(1.5);
            yield return Seconds(1f);
            string cReason = RecompXrLossGuard.LastReason ?? "";
            Check($"debug: no snapshot ever comes: the exit at {capS:0} s", capHeld && exitCalls == 1 && cReason.Contains("without the launcher's stall snapshot"),
                $"held at {capS - 1:0} s {capHeld}; {State()}; {cReason}");

            // debug: no launcher record
            Fresh(true, Path.Combine(dir, "no_such_system.txt"));
            ShutdownAndStop();
            Advance(stopS + 0.5);
            yield return Seconds(1f);
            Check($"debug: no launcher record, no wait: the exit at {stopS:0} s", exitCalls == 1 && !(RecompXrLossGuard.LastReason ?? "").Contains("snapshot"), State());

            // back to play
            RecompXrLossGuard.TestReset();
            RecompXrLossGuard.TestFreezeProgress = false;
            RecompXrLossGuard.TestAssumeXr = false;
            RecompXrLossGuard.TestDebugSystemFile = null;
            RecompXrLossGuard.TestMarkerPath = null;
            RecompXrLossGuard.TestEngineLogPath = null;
            RecompXrLossGuard.TestClock = null;
            yield return Seconds(0.6f);
            RecompXrLossGuard.TestExit = null;
            Debug.Log($"[PortTest] xrlost: {passed} passed, {failed} failed");
        }
    }
}
