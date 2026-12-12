using System;
using System.Collections;
using System.IO;
using UnityEngine;

namespace PortTest
{
    // -porttest-foveation (desktop, no headset): RecompFoveation on the window's own camera. 8 s after the scene is up:
    //   off      baseline: nothing attached, screenshot foveation_off.png, GPU frame time
    //   center   High with the coarse region made harsh (4x4 everywhere outside the full-rate ring) and a made-up
    //            gaze straight ahead: the scene passes get the rate image every frame, most tiles are coarse;
    //            screenshot foveation_center.png
    //   upleft   the made-up gaze 20 degrees left and 12 up: the full-rate tiles move; screenshot foveation_upleft.png
    //   fixed    no gaze: the fixed rings, wider than the tracked ones
    //   off      again: nothing attached any more
    // -porttest-foveation-scale N: URP render scale for the run (the settings are in memory only), to load the GPU.
    // Logs "[PortTest] foveation: <check>: PASS|FAIL ..." and "[PortTest] foveation: N passed, M failed".
    public sealed class RecompFoveationProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-foveation") < 0) return;
            var go = new GameObject("PortTest.RecompFoveationProbe");
            DontDestroyOnLoad(go);
            var c = go.AddComponent<RecompFoveationProbe>();
            int i = Array.IndexOf(args, "-porttest-content");
            c.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
            i = Array.IndexOf(args, "-porttest-foveation-scale");
            if (i >= 0 && i + 1 < args.Length) float.TryParse(args[i + 1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out c.scale);
            RecompRuntime.BlockWindow("RecompFoveationProbe running");
        }

        string outDir;
        float scale;
        int passed, failed;
        readonly FrameTiming[] timings = new FrameTiming[1];

        static void Log(string s) => Debug.Log("[PortTest] foveation: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Wait(float seconds)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < seconds) yield return null;
        }

        struct Sample { public int applied; public double gpuMs, cpuMs; public int frames; }
        Sample last;

        // 3 s of frames: how many had the rates attached, the mean GPU and CPU frame time
        IEnumerator Measure()
        {
            yield return Wait(1f);
            int a0 = RecompFoveation.FramesApplied, f0 = Time.frameCount, n = 0;
            double gpu = 0, cpu = 0;
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 3f)
            {
                FrameTimingManager.CaptureFrameTimings();
                if (FrameTimingManager.GetLatestTimings(1, timings) > 0 && timings[0].gpuFrameTime > 0) { gpu += timings[0].gpuFrameTime; cpu += timings[0].cpuFrameTime; n++; }
                yield return null;
            }
            last = new Sample { applied = RecompFoveation.FramesApplied - a0, frames = Time.frameCount - f0, gpuMs = n > 0 ? gpu / n : -1, cpuMs = n > 0 ? cpu / n : -1 };
        }

        IEnumerator Shot(string name)
        {
            yield return new WaitForEndOfFrame();
            ScreenCapture.CaptureScreenshot(Path.Combine(outDir, name));
            yield return Wait(0.5f);
        }

        static Vector3 Dir(float yawDeg, float pitchDeg) => Quaternion.Euler(-pitchDeg, yawDeg, 0f) * Vector3.forward;

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Camera.main == null && Time.realtimeSinceStartup - t0 < 60f) yield return null;
            yield return Wait(8f);
            var s = RecompSettings.Current;
            if (scale > 0f) { s.renderScale = scale; RecompSettings.NotifyChanged(saveNow: false); yield return Wait(1f); }
            RecompFoveation.DebugLogPasses = true;
            Log($"camera '{(Camera.main != null ? Camera.main.name : "none")}', window {Screen.width}x{Screen.height}, render scale setting {s.renderScale}");

            yield return Measure();
            var off = last;
            Check("off: nothing attached", off.applied == 0, $"{off.applied} of {off.frames} frames; GPU {off.gpuMs:F2} ms, CPU {off.cpuMs:F2} ms");
            yield return Shot("foveation_off.png");

            s.foveation = 3;
            RecompFoveation.DebugHarsh = true;
            RecompFoveation.DebugGazeHeadLocal = Vector3.forward;
            RecompSettings.NotifyChanged(saveNow: false);
            yield return Measure();
            var center = last;
            Check("supported", RecompFoveation.Supported, RecompFoveation.SupportNote);
            if (!RecompFoveation.Supported)
            {
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            Check("center: rates attached every frame", center.applied >= center.frames - 3 && center.frames > 10, $"{center.applied} of {center.frames} frames, passes: {RecompFoveation.LastPatchedNames}");
            Check("center: follows the made-up gaze", RecompFoveation.GazeTracked, RecompFoveation.Describe());
            string hCenter = RecompFoveation.Histogram(0);
            Check("center: no error", RecompFoveation.LastError == null, RecompFoveation.LastError ?? "none");
            Log($"center: {hCenter}; GPU {center.gpuMs:F2} ms (off {off.gpuMs:F2}), CPU {center.cpuMs:F2} ms (off {off.cpuMs:F2})");
            yield return Shot("foveation_center.png");

            RecompFoveation.DebugGazeHeadLocal = Dir(-20f, 12f);
            yield return Measure();
            string hSide = RecompFoveation.Histogram(0);
            Check("upleft: the image was rebuilt", hSide != hCenter, $"{hSide} (center: {hCenter})");
            yield return Shot("foveation_upleft.png");

            RecompFoveation.DebugGazeHeadLocal = null;
            RecompFoveation.DebugHarsh = false;
            yield return Measure();
            Check("fixed: without gaze", !RecompFoveation.GazeTracked && last.applied > 10, $"{RecompFoveation.Describe()}; {RecompFoveation.Histogram(0)}; GPU {last.gpuMs:F2} ms");
            yield return Shot("foveation_fixed.png");

            s.foveation = 0;
            RecompSettings.NotifyChanged(saveNow: false);
            yield return Measure();
            Check("off again: nothing attached", last.applied == 0, $"{last.applied} of {last.frames} frames; GPU {last.gpuMs:F2} ms");
            Check("no error in the whole run", RecompFoveation.LastError == null, RecompFoveation.LastError ?? "none");
            Log($"{passed} passed, {failed} failed");
        }
    }
}
