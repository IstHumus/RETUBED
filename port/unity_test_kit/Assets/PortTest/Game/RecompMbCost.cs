using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-recomp-mbcost (with -porttest-facility, desktop): the cost of the spectator's Motion Blur modes in a
    // Facility level. Once the level is running (player, no transition, +10 s), the spectator camera is turned on and
    // renders at 1920 x 1080 (into a texture of that size: the window may be smaller) with the pipeline's MSAA, Lens
    // Rectilinear, FOV 90; then each of Off / Camera / Camera + Objects / Off again is held for 20 s (2 s warm-up first)
    // and the log gets, per mode: frames, frame time avg and 95th percentile (unscaled frame times, as HitchSampler),
    // renderers in the object pass per frame (avg / max) and the deltas against the first Off. Sosigs move on their own;
    // the probe does not fire. The user's settings file is untouched.
    // Logs "[PortTest] mbcost: <mode>: ..." and "[PortTest] mbcost: done".
    public sealed class RecompMbCost : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-recomp-mbcost") < 0) return;
            var go = new GameObject("PortTest.RecompMbCost");
            DontDestroyOnLoad(go);
            var c = go.AddComponent<RecompMbCost>();
            int i = Array.IndexOf(args, "-porttest-content");
            c.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
            RecompRuntime.BlockWindow("RecompMbCost running");
        }

        string outDir;
        bool running;

        static void Log(string s) => Debug.Log("[PortTest] mbcost: " + s);

        void LateUpdate()
        {
            if (!running) return;
            try
            {
                if (Pause.IsPaused) { Pause.BlockPauseUnpause = false; Pause.ForceUnpauseGame(); }
                Pause.BlockPauseUnpause = true;
            }
            catch (Exception) { }
        }

        static IEnumerator Wait(float seconds)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < seconds) yield return null;
        }

        IEnumerator Start()
        {
            float w0 = Time.realtimeSinceStartup;
            while (Singleton<Facility>.I == null || Singleton<Player>.I == null || FLSceneManager.IsLoadingNewScene || FLSceneManager._loadingScreen != null)
            {
                if (Time.realtimeSinceStartup - w0 > 900f) { Log("no Facility level after 900 s - giving up (run with -porttest-facility)"); yield break; }
                yield return null;
            }
            yield return Wait(10f);
            running = true;
            RecompSettings.FilePathOverride = Path.Combine(outDir, "porttest_mbcost_settings.json");
            RecompSettings.ReplaceCurrent(new RecompSettings { spectator = true, fov = 90f, lens = 0 });
            yield return Wait(2f);
            var spec = RecompSpectatorCamera.Instance;
            var lens = spec != null ? spec.GetComponent<RecompSpectatorLens>() : null;
            if (lens == null) { Log("no spectator camera"); yield break; }
            var target = new RenderTexture(1920, 1080, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "PortTest mbcost target", antiAliasing = RecompProbe.PipelineMsaa() };
            target.Create();
            lens.CaptureTarget = target;
            int[] modes = { 0, 1, 2, 0 };
            float baseAvg = 0f, baseP95 = 0f;
            for (int m = 0; m < modes.Length; m++)
            {
                RecompSettings.Current.motionBlurMode = modes[m];
                RecompSettings.NotifyChanged(saveNow: false);
                yield return Wait(2f);
                var ms = new List<float>();
                var drawn = new List<int>();
                float t0 = Time.realtimeSinceStartup;
                while (Time.realtimeSinceStartup - t0 < 20f)
                {
                    yield return null;
                    ms.Add(Time.unscaledDeltaTime * 1000f);
                    drawn.Add(RecompSpectatorFx.ObjectPassRenderers);
                }
                ms.Sort();
                float avg = 0f; foreach (var x in ms) avg += x; avg /= Mathf.Max(1, ms.Count);
                float p95 = ms.Count > 0 ? ms[Mathf.Clamp((int)(ms.Count * 0.95f), 0, ms.Count - 1)] : 0f;
                float dAvg = 0f; int dMax = 0; foreach (var d in drawn) { dAvg += d; dMax = Mathf.Max(dMax, d); } dAvg /= Mathf.Max(1, drawn.Count);
                if (m == 0) { baseAvg = avg; baseP95 = p95; }
                string name = ((RecompSettings.MotionBlurMode)modes[m]).ToString() + (m == 3 ? " (again)" : "");
                Log($"{name}: {ms.Count} frames, frame avg {avg:0.00} ms, p95 {p95:0.00} ms, object pass renderers avg {dAvg:0.0} max {dMax}; vs Off: avg {avg - baseAvg:+0.00;-0.00} ms, p95 {p95 - baseP95:+0.00;-0.00} ms");
            }
            lens.CaptureTarget = null;
            target.Release();
            Destroy(target);
            RecompRuntime.CancelPendingSave();
            RecompSettings.FilePathOverride = null;
            RecompSettings.ReplaceCurrent(RecompSettings.Load(RecompSettings.FilePath, out _));
            running = false;
            Log("done");
        }
    }
}
