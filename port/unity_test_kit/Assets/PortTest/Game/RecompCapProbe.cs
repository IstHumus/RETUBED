using System;
using System.Collections;
using System.IO;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-speccap (desktop): the spectator Frame Cap and the VSync toggle (Recomp settings). With a Player in the
    // scene (+5 s) it turns the spectator camera on (in memory; the user's settings file is untouched), allows the
    // frame limits in this automated run (RecompRuntime.TestFrameLimits) and measures each case for 4 s: frames, spectator
    // renders, whether the camera is limited and routed through the lens texture, the engine's vSyncCount.
    // Logs "[PortTest] speccap: <check>: PASS|FAIL ..." and "[PortTest] speccap: N passed, M failed".
    public sealed class RecompCapProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-speccap") < 0) return;
            var go = new GameObject("PortTest.RecompCapProbe");
            DontDestroyOnLoad(go);
            var c = go.AddComponent<RecompCapProbe>();
            int i = Array.IndexOf(args, "-porttest-content");
            c.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
            RecompRuntime.BlockWindow("RecompCapProbe running");
        }

        string outDir;
        int passed, failed;

        static void Log(string s) => Debug.Log("[PortTest] speccap: " + s);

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

        struct Sample { public float fps, renders; public bool limited, routed, direct, lensCamera; public int vsync; }
        Sample last;

        IEnumerator Measure(int cap, bool vsync)
        {
            var s = RecompSettings.Current;
            s.spectatorFrameCap = cap;
            s.vsync = vsync;
            RecompSettings.NotifyChanged(saveNow: false);
            yield return Wait(1.5f);
            var spec = RecompSpectatorCamera.Instance;
            var lens = spec != null ? spec.GetComponent<RecompSpectatorLens>() : null;
            if (spec == null || lens == null) { last = default; yield break; }
            int f0 = Time.frameCount, r0 = spec.RenderedFrames;
            double t0 = Time.realtimeSinceStartupAsDouble;
            yield return Wait(4f);
            double dt = Time.realtimeSinceStartupAsDouble - t0;
            last = new Sample
            {
                fps = (float)((Time.frameCount - f0) / dt), renders = (float)((spec.RenderedFrames - r0) / dt), limited = spec.Limited,
                routed = lens.Routed, direct = spec.Camera.targetTexture == null, lensCamera = lens.DisplayCamera != null && lens.DisplayCamera.enabled,
                vsync = QualitySettings.vSyncCount,
            };
        }

        string Show(Sample m) => $"frames {m.fps:0.0}/s, spectator renders {m.renders:0.0}/s, limited {m.limited}, routed {m.routed}, straight to window {m.direct}, vSyncCount {m.vsync}";

        IEnumerator Start()
        {
            float w0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null || FLSceneManager.IsLoadingNewScene || FLSceneManager._loadingScreen != null)
            {
                if (Time.realtimeSinceStartup - w0 > 300f) { Log("no Player after 300 s - giving up"); yield break; }
                yield return null;
            }
            yield return Wait(5f);

            var d = new RecompSettings();
            Check("defaults", d.spectatorFrameCap == 120 && d.vsync, $"frame cap {d.spectatorFrameCap}, vsync {d.vsync}");
            var bad = new RecompSettings { spectatorFrameCap = 77 };
            bad.Sanitize();
            Check("an unknown cap falls back to 120", bad.spectatorFrameCap == 120, $"77 -> {bad.spectatorFrameCap}");
            Check("automated run: limits not applied before the probe allows them", !RecompRuntime.FrameLimitsApplied && RecompRuntime.SpectatorCap(d) == 0f && QualitySettings.vSyncCount == 0,
                $"applied {RecompRuntime.FrameLimitsApplied}, cap {RecompRuntime.SpectatorCap(d)}, vSyncCount {QualitySettings.vSyncCount}");
            int baseVSync = QualitySettings.vSyncCount;

            string file = Path.Combine(outDir, "porttest_speccap_settings.json");
            RecompSettings.FilePathOverride = file;
            RecompRuntime.TestFrameLimits = true;
            RecompSettings.ReplaceCurrent(new RecompSettings { spectator = true, spectatorFrameCap = 0, vsync = false });
            yield return Wait(2f);
            if (RecompSpectatorCamera.Instance == null || !RecompSpectatorCamera.Instance.Active) { Log("no active spectator camera"); failed++; }
            else
            {
                double monitor = RecompRuntime.MonitorHz;
                Log($"monitor {monitor:0.##} Hz, XR display {(RecompRuntime.ActiveDisplay() != null)}");

                yield return Measure(0, false);
                Check("Unlimited, VSync off: every frame, straight to the window", !last.limited && !last.routed && last.direct && Mathf.Abs(last.renders - last.fps) <= 0.02f * last.fps + 1f && last.vsync == 0, Show(last));
                float freeFps = last.fps;

                foreach (int cap in new[] { 30, 60, 120 })
                {
                    yield return Measure(cap, false);
                    bool expectLimit = freeFps > cap + 1f;
                    Check($"cap {cap}, VSync off", !expectLimit ? !last.limited || last.renders <= cap + 1f
                        : last.limited && last.routed && !last.direct && last.lensCamera && last.renders <= cap * 1.01f + 0.5f && last.renders >= cap * 0.93f && last.fps > cap, Show(last));
                }

                yield return Measure(0, true);
                bool synced = monitor > 0 && Mathf.Abs(last.fps - (float)monitor) <= 0.06f * (float)monitor;
                Check("Unlimited, VSync on (no headset): window synchronized to the monitor, every frame rendered",
                    last.vsync == 1 && synced && !last.limited && last.direct && Mathf.Abs(last.renders - last.fps) <= 0.02f * last.fps + 1f, Show(last) + $", monitor {monitor:0.##} Hz");

                yield return Measure(120, true);
                if (monitor > 121)
                    Check("cap 120, VSync on, faster monitor: limited to 120", last.vsync == 1 && last.limited && last.routed && last.renders <= 121.7f && last.renders >= 105f, Show(last));
                else
                    Check("cap 120, VSync on, monitor at or under 120 Hz: not limited", last.vsync == 1 && !last.limited && last.direct, Show(last));

                RecompSettings.Current.spectatorFrameCap = 60;
                RecompSettings.Current.vsync = false;
                bool saved = RecompSettings.Current.Save(file);
                var back = RecompSettings.Load(file, out bool fromFile);
                Check("saved and read back", saved && fromFile && back.spectatorFrameCap == 60 && !back.vsync, $"saved {saved}, cap {back.spectatorFrameCap}, vsync {back.vsync}");

                yield return Measure(0, false);
                Check("back to Unlimited, VSync off: straight to the window again", !last.limited && !last.routed && last.direct && last.vsync == baseVSync && Mathf.Abs(last.renders - last.fps) <= 0.02f * last.fps + 1f, Show(last));
            }

            RecompRuntime.CancelPendingSave();
            RecompRuntime.TestFrameLimits = false;
            RecompSettings.FilePathOverride = null;
            RecompSettings.ReplaceCurrent(RecompSettings.Load(RecompSettings.FilePath, out _));
            try { if (File.Exists(file)) File.Delete(file); } catch (Exception) { }
            Log($"{passed} passed, {failed} failed");
        }
    }
}
