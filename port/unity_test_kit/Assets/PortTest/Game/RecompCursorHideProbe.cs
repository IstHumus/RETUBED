using System;
using System.Collections;
using UnityEngine;

namespace PortTest
{
    // -porttest-cursorhide (desktop): RecompCursorHide with a made-up mouse, on the real window's pointer state.
    //   switch          -pcvr-cursor-hide off turns it off; anything else leaves it on
    //   still           a mouse that does not move: shown for the first second, hidden once the idle time is over
    //   stays hidden    hidden while the mouse stays still, also when something else shows the pointer
    //   movement        one pixel of movement shows it in the same frame; it hides again after the idle time
    //   button          a button press with no movement shows it; it stays shown while the button is held
    //   no reading      a frame where Windows gives no position changes nothing
    //   paused          the idle time runs on real time: a paused game hides it too
    //   switched off    with the feature off, the pointer stays shown
    // Logs "[PortTest] cursorhide: <check>: PASS|FAIL ..." and "[PortTest] cursorhide: N passed, M failed".
    public sealed class RecompCursorHideProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-cursorhide") < 0) return;
            var go = new GameObject("PortTest.RecompCursorHideProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompCursorHideProbe>();
        }

        int passed, failed;
        int x = 400, y = 300;
        bool button, valid = true;

        RecompCursorHide.MouseSample Sample() => new RecompCursorHide.MouseSample { Valid = valid, X = x, Y = y, Button = button };

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] cursorhide: {name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Frames(int n)
        {
            for (int i = 0; i < n; i++) yield return null;
        }

        static IEnumerator Seconds(float s)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < s) yield return null;
        }

        static string State() => $"hidden {RecompCursorHide.Hidden}, pointer visible {Cursor.visible}, hides {RecompCursorHide.Hides}, shows {RecompCursorHide.Shows}";

        IEnumerator Start()
        {
            yield return Seconds(3f);   // the Hub settles

            Check("switch: off turns it off, anything else leaves it on",
                !RecompCursorHide.ParseSwitch(new[] { "game.exe", "-pcvr-cursor-hide", "off" }) && !RecompCursorHide.ParseSwitch(new[] { "-PCVR-Cursor-Hide", "OFF" })
                && RecompCursorHide.ParseSwitch(new[] { "game.exe" }) && RecompCursorHide.ParseSwitch(new[] { "-pcvr-cursor-hide", "on" })
                && RecompCursorHide.ParseSwitch(new[] { "-pcvr-cursor-hide" }) && RecompCursorHide.ParseSwitch(null),
                $"this run: enabled {RecompCursorHide.Enabled}");

            float idle = RecompCursorHide.IdleSeconds;
            RecompCursorHide.TestSource = Sample;
            RecompCursorHide.SetEnabledForTest(true);
            yield return Frames(2);

            // a mouse that does not move
            yield return Seconds(idle * 0.5f);
            bool shownEarly = !RecompCursorHide.Hidden && Cursor.visible;
            string early = State();
            yield return Seconds(idle * 0.5f + 0.4f);
            Check("still: shown for the first half of the idle time, hidden once it is over",
                shownEarly && RecompCursorHide.Hidden && !Cursor.visible, $"at {idle * 0.5f:0.0} s: {early}; at {idle + 0.4f:0.0} s: {State()}");

            // stays hidden, also when something else shows the pointer
            int hides0 = RecompCursorHide.Hides;
            Cursor.visible = true;
            yield return Frames(3);
            bool hiddenAgain = !Cursor.visible;
            yield return Seconds(1f);
            Check("stays hidden: while the mouse is still, also after something else showed the pointer",
                hiddenAgain && RecompCursorHide.Hidden && !Cursor.visible && RecompCursorHide.Hides == hides0, State());

            // one pixel of movement
            int shows0 = RecompCursorHide.Shows;
            x += 1;
            yield return Frames(2);
            bool shownOnMove = !RecompCursorHide.Hidden && Cursor.visible && RecompCursorHide.Shows == shows0 + 1;
            string moved = State();
            yield return Seconds(idle + 0.4f);
            Check("movement: one pixel shows it at once; it hides again after the idle time",
                shownOnMove && RecompCursorHide.Hidden && !Cursor.visible, $"after the move: {moved}; {idle + 0.4f:0.0} s later: {State()}");

            // a button with no movement; held past the idle time
            button = true;
            yield return Frames(2);
            bool shownOnButton = !RecompCursorHide.Hidden && Cursor.visible;
            yield return Seconds(idle + 0.4f);
            bool shownWhileHeld = !RecompCursorHide.Hidden && Cursor.visible;
            button = false;
            yield return Seconds(idle + 0.4f);
            Check("button: a press shows it, it stays shown while held, and hides after the release",
                shownOnButton && shownWhileHeld && RecompCursorHide.Hidden && !Cursor.visible,
                $"on the press {shownOnButton}, held for {idle + 0.4f:0.0} s {shownWhileHeld}; after the release: {State()}");

            // frames with no reading, and a different position when the readings come back
            int shows1 = RecompCursorHide.Shows;
            valid = false; x += 50;
            yield return Frames(10);
            bool unchanged = RecompCursorHide.Hidden && !Cursor.visible && RecompCursorHide.Shows == shows1;
            valid = true;
            yield return Frames(2);
            Check("no reading: nothing changes without a position; the movement counts once the readings are back",
                unchanged && !RecompCursorHide.Hidden && Cursor.visible, $"without readings hidden {unchanged}; with them: {State()}");

            // a paused game
            float scale = Time.timeScale;
            Time.timeScale = 0f;
            yield return Seconds(idle + 0.4f);
            bool hiddenPaused = RecompCursorHide.Hidden && !Cursor.visible;
            Time.timeScale = scale;
            Check("paused: the idle time runs on real time", hiddenPaused, $"time scale 0 for {idle + 0.4f:0.0} s: {State()}");

            // switched off
            RecompCursorHide.SetEnabledForTest(false);
            bool shownAtOnce = !RecompCursorHide.Hidden && Cursor.visible;
            yield return Seconds(idle + 0.4f);
            Check("switched off: the pointer comes back and stays shown",
                shownAtOnce && !RecompCursorHide.Hidden && Cursor.visible, $"enabled {RecompCursorHide.Enabled}; {State()}");

            RecompCursorHide.TestSource = null;
            RecompCursorHide.SetEnabledForTest(RecompCursorHide.ParseSwitch(Environment.GetCommandLineArgs()));
            Debug.Log($"[PortTest] cursorhide: {passed} passed, {failed} failed");
        }
    }
}
