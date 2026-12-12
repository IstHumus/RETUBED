using System;
using System.Collections;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-focuspause (desktop): RecompFocusPause with a made-up OpenXR session state.
    //   starting   a session that has only been VISIBLE so far (start-up) does not pause
    //   menu       FOCUSED -> VISIBLE (a headset menu takes the input): the game is paused, once
    //   back       -> FOCUSED: the game runs again
    //   twice      a second menu visit pauses and resumes again; other states (stopping) do not pause
    // Logs "[PortTest] focuspause: <check>: PASS|FAIL ..." and "[PortTest] focuspause: N passed, M failed".
    public sealed class RecompFocusPauseProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-focuspause") < 0) return;
            var go = new GameObject("PortTest.RecompFocusPauseProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompFocusPauseProbe>();
        }

        int passed, failed;

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] focuspause: {name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Frames(int n)
        {
            for (int i = 0; i < n; i++) yield return null;
        }

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null && Time.realtimeSinceStartup - t0 < 90f) yield return null;
            t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 5f) yield return null;
            int state = 4;
            bool before = Pause.IsPaused;
            int pauses0 = RecompFocusPause.Pauses;
            RecompFocusPause.TestState = () => state;
            yield return Frames(5);
            Check("starting: visible before ever focused does not pause", Pause.IsPaused == before && !RecompFocusPause.Holding, $"paused {Pause.IsPaused} (before {before})");
            state = 5;
            yield return Frames(5);
            Check("focused: running", Pause.IsPaused == before && !RecompFocusPause.Holding, $"paused {Pause.IsPaused}");
            state = 4;
            yield return Frames(5);
            Check("menu: the game is paused, once", Pause.IsPaused && RecompFocusPause.Holding && RecompFocusPause.Pauses == pauses0 + 1, $"paused {Pause.IsPaused}, holding {RecompFocusPause.Holding}, pauses {RecompFocusPause.Pauses - pauses0}");
            state = 5;
            yield return Frames(5);
            Check("back: the game runs again", Pause.IsPaused == before && !RecompFocusPause.Holding, $"paused {Pause.IsPaused}");
            state = 4;
            yield return Frames(3);
            bool second = Pause.IsPaused;
            state = 5;
            yield return Frames(3);
            state = 6;
            yield return Frames(3);
            Check("twice: a second visit pauses and resumes; stopping does not pause", second && Pause.IsPaused == before && RecompFocusPause.Pauses == pauses0 + 2, $"second paused {second}, now {Pause.IsPaused}, pauses {RecompFocusPause.Pauses - pauses0}");
            RecompFocusPause.TestState = null;
            Debug.Log($"[PortTest] focuspause: {passed} passed, {failed} failed");
        }
    }
}
