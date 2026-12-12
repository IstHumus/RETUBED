using System;
using System.Collections.Generic;
using System.Text;
using DG.Tweening;
using DG.Tweening.Core;
using DG.Tweening.Plugins;
using DG.Tweening.Plugins.Options;
using UnityEngine;

namespace PortTest
{
    // -porttest-dotween: behavior checks of the DOTween recovered from the game (port/REPAIRS.md #121-#126).
    // Every tween runs with UpdateType.Manual and is stepped with exact DOTween.ManualUpdate calls, so values are
    // deterministic. Expected values come from independent oracles: Penner's easing equations, linear interpolation,
    // DOTween's documented loop / From / relative / speed-based semantics, Unity's own Quaternion.Euler / Slerp.
    // Logs one line per failed check and a summary: "[PortTest] DOTween parity: N passed, M failed".
    public sealed class DOTweenParity : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-dotween") < 0) return;
            var go = new GameObject("PortTest.DOTweenParity");
            DontDestroyOnLoad(go);
            go.AddComponent<DOTweenParity>();
        }

        int passed, failed;
        readonly StringBuilder failures = new StringBuilder();

        void Start()
        {
            DOTween.Init(false, true, LogBehaviour.ErrorsOnly);
            // the game may have initialized DOTween with its own settings: the checks assume DOTween's defaults
            DOTween.useSafeMode = true;
            DOTween.defaultAutoKill = true;
            DOTween.defaultAutoPlay = AutoPlay.All;
            DOTween.defaultLoopType = LoopType.Restart;
            DOTween.defaultEaseType = Ease.OutQuad;
            DOTween.timeScale = 1f;
            // all checks run inside this one Start(), so between KillAll calls only the checks' own tweens exist
            // (game tweens are killed too: run -porttest-dotween on its own)
            var tests = new (string, Action)[]
            {
                ("ease curves", Eases), ("float linear + delay", FloatLinear), ("loops restart / yoyo / incremental", Loops),
                ("from / relative", FromRelative), ("speed based", SpeedBased), ("change values", ChangeValues),
                ("sequence", Sequences), ("filtered operations", FilteredOps), ("vector axis + snapping", VectorAxisSnap),
                ("quaternion rotate", Rotations), ("color / string", ColorString), ("punch / shake", PunchShake),
                ("paths + waypoints", Paths), ("look at", LookAts), ("blendables", Blendables), ("circle from", CircleFrom),
                ("safe mode", SafeMode),
            };
            foreach (var (name, run) in tests)
            {
                int f0 = failed;
                try { run(); }
                catch (Exception e) { Fail(name, "threw " + e.GetType().Name + ": " + e.Message + "\n" + e.StackTrace); }
                DOTween.KillAll();
                Debug.Log($"[PortTest] DOTween parity: {name}: " + (failed == f0 ? "ok" : $"{failed - f0} failure(s)"));
            }
            Debug.Log($"[PortTest] DOTween parity: {passed} passed, {failed} failed" + (failed > 0 ? "\n" + failures : ""));
        }

        // ---------------------------------------------------------------------------------------------------------
        void Pass() { passed++; }
        void Fail(string what, string msg) { failed++; failures.AppendLine($"  FAIL {what}: {msg}"); Debug.LogWarning($"[PortTest] DOTween parity FAIL {what}: {msg}"); }
        void Near(string what, float got, float want, float tol = 1e-4f)
        {
            if (Math.Abs(got - want) <= tol * Math.Max(1f, Math.Abs(want))) Pass(); else Fail(what, $"got {got:R}, want {want:R}");
        }
        void Near(string what, Vector3 got, Vector3 want, float tol = 1e-4f)
        {
            if ((got - want).magnitude <= tol * Math.Max(1f, want.magnitude)) Pass(); else Fail(what, $"got {got.ToString("F6")}, want {want.ToString("F6")}");
        }
        void Near(string what, Quaternion got, Quaternion want, float deg = 0.01f)
        {
            float a = Quaternion.Angle(got, want);
            if (a <= deg) Pass(); else Fail(what, $"{a:F4} degrees off (got {got.eulerAngles.ToString("F3")}, want {want.eulerAngles.ToString("F3")})");
        }
        void Equal<T>(string what, T got, T want)
        {
            if (EqualityComparer<T>.Default.Equals(got, want)) Pass(); else Fail(what, $"got {got}, want {want}");
        }
        static void Step(float dt) { DOTween.ManualUpdate(dt, dt); }
        static Transform NewT(string n, Vector3 pos) { var t = new GameObject("PortTest.DOTween." + n).transform; t.position = pos; return t; }

        // ---------------------------------------------------------------------------------------------------------
        // Penner's equations (time t, duration d, overshoot s, amplitude a, period p), as DOTween documents them
        static float Penner(Ease e, float t, float d, float s, float p)
        {
            const float PI = Mathf.PI, H = Mathf.PI * 0.5f;
            float x;
            switch (e)
            {
                case Ease.Linear: return t / d;
                case Ease.InSine: return -(float)Math.Cos(t / d * H) + 1;
                case Ease.OutSine: return (float)Math.Sin(t / d * H);
                case Ease.InOutSine: return -0.5f * ((float)Math.Cos(PI * t / d) - 1);
                case Ease.InQuad: x = t / d; return x * x;
                case Ease.OutQuad: x = t / d; return -x * (x - 2);
                case Ease.InOutQuad: x = t / (d * 0.5f); if (x < 1) return 0.5f * x * x; x -= 1; return -0.5f * (x * (x - 2) - 1);
                case Ease.InCubic: x = t / d; return x * x * x;
                case Ease.OutCubic: x = t / d - 1; return x * x * x + 1;
                case Ease.InOutCubic: x = t / (d * 0.5f); if (x < 1) return 0.5f * x * x * x; x -= 2; return 0.5f * (x * x * x + 2);
                case Ease.InQuart: x = t / d; return x * x * x * x;
                case Ease.OutQuart: x = t / d - 1; return -(x * x * x * x - 1);
                case Ease.InOutQuart: x = t / (d * 0.5f); if (x < 1) return 0.5f * x * x * x * x; x -= 2; return -0.5f * (x * x * x * x - 2);
                case Ease.InQuint: x = t / d; return x * x * x * x * x;
                case Ease.OutQuint: x = t / d - 1; return x * x * x * x * x + 1;
                case Ease.InOutQuint: x = t / (d * 0.5f); if (x < 1) return 0.5f * x * x * x * x * x; x -= 2; return 0.5f * (x * x * x * x * x + 2);
                case Ease.InExpo: return t == 0 ? 0 : (float)Math.Pow(2, 10 * (t / d - 1));
                case Ease.OutExpo: return t == d ? 1 : -(float)Math.Pow(2, -10 * t / d) + 1;
                case Ease.InOutExpo:
                    if (t == 0) return 0; if (t == d) return 1;
                    x = t / (d * 0.5f); if (x < 1) return 0.5f * (float)Math.Pow(2, 10 * (x - 1));
                    return 0.5f * (-(float)Math.Pow(2, -10 * (x - 1)) + 2);
                case Ease.InCirc: x = t / d; return -((float)Math.Sqrt(1 - x * x) - 1);
                case Ease.OutCirc: x = t / d - 1; return (float)Math.Sqrt(1 - x * x);
                case Ease.InOutCirc: x = t / (d * 0.5f); if (x < 1) return -0.5f * ((float)Math.Sqrt(1 - x * x) - 1); x -= 2; return 0.5f * ((float)Math.Sqrt(1 - x * x) + 1);
                case Ease.InBack: x = t / d; return x * x * ((s + 1) * x - s);
                case Ease.OutBack: x = t / d - 1; return x * x * ((s + 1) * x + s) + 1;
                case Ease.InOutBack: { float s2 = s * 1.525f; x = t / (d * 0.5f); if (x < 1) return 0.5f * (x * x * ((s2 + 1) * x - s2)); x -= 2; return 0.5f * (x * x * ((s2 + 1) * x + s2) + 2); }
                case Ease.InElastic:
                {
                    if (t == 0) return 0; x = t / d; if (x == 1) return 1;
                    float per = p == 0 ? d * 0.3f : p, amp = s, s0;
                    if (amp < 1) { amp = 1; s0 = per / 4; } else s0 = per / (2 * PI) * (float)Math.Asin(1 / amp);
                    x -= 1; return -(amp * (float)Math.Pow(2, 10 * x) * (float)Math.Sin((x * d - s0) * (2 * PI) / per));
                }
                case Ease.OutElastic:
                {
                    if (t == 0) return 0; x = t / d; if (x == 1) return 1;
                    float per = p == 0 ? d * 0.3f : p, amp = s, s0;
                    if (amp < 1) { amp = 1; s0 = per / 4; } else s0 = per / (2 * PI) * (float)Math.Asin(1 / amp);
                    return amp * (float)Math.Pow(2, -10 * x) * (float)Math.Sin((x * d - s0) * (2 * PI) / per) + 1;
                }
                case Ease.InOutElastic:
                {
                    if (t == 0) return 0; x = t / (d * 0.5f); if (x == 2) return 1;
                    float per = p == 0 ? d * (0.3f * 1.5f) : p, amp = s, s0;
                    if (amp < 1) { amp = 1; s0 = per / 4; } else s0 = per / (2 * PI) * (float)Math.Asin(1 / amp);
                    x -= 1;
                    if (x < 0) return -0.5f * (amp * (float)Math.Pow(2, 10 * x) * (float)Math.Sin((x * d - s0) * (2 * PI) / per));
                    return amp * (float)Math.Pow(2, -10 * x) * (float)Math.Sin((x * d - s0) * (2 * PI) / per) * 0.5f + 1;
                }
                case Ease.OutBounce: return BounceOut(t, d);
                case Ease.InBounce: return 1 - BounceOut(d - t, d);
                case Ease.InOutBounce: return t < d * 0.5f ? (1 - BounceOut(d - t * 2, d)) * 0.5f : BounceOut(t * 2 - d, d) * 0.5f + 0.5f;
            }
            return float.NaN;
        }
        static float BounceOut(float t, float d)
        {
            float x = t / d;
            if (x < 1 / 2.75f) return 7.5625f * x * x;
            if (x < 2 / 2.75f) { x -= 1.5f / 2.75f; return 7.5625f * x * x + 0.75f; }
            if (x < 2.5f / 2.75f) { x -= 2.25f / 2.75f; return 7.5625f * x * x + 0.9375f; }
            x -= 2.625f / 2.75f; return 7.5625f * x * x + 0.984375f;
        }

        void Eases()
        {
            var eases = new[] { Ease.Linear, Ease.InSine, Ease.OutSine, Ease.InOutSine, Ease.InQuad, Ease.OutQuad, Ease.InOutQuad,
                Ease.InCubic, Ease.OutCubic, Ease.InOutCubic, Ease.InQuart, Ease.OutQuart, Ease.InOutQuart, Ease.InQuint, Ease.OutQuint,
                Ease.InOutQuint, Ease.InExpo, Ease.OutExpo, Ease.InOutExpo, Ease.InCirc, Ease.OutCirc, Ease.InOutCirc, Ease.InBack,
                Ease.OutBack, Ease.InOutBack, Ease.InBounce, Ease.OutBounce, Ease.InOutBounce, Ease.InElastic, Ease.OutElastic, Ease.InOutElastic };
            foreach (var e in eases)
            {
                float v = 0;
                DOTween.To(() => v, x => v = x, 100f, 2f).SetEase(e, 1.70158f, 0f).SetUpdate(UpdateType.Manual);
                float t = 0;
                foreach (float dt in new[] { 0.3f, 0.4f, 0.5f, 0.45f })
                {
                    Step(dt); t += dt;
                    Near($"{e} at {t:F2}", v, 100f * Penner(e, t, 2f, 1.70158f, 0f), 2e-4f);
                }
                Step(1f);
                Near($"{e} end", v, 100f, 1e-5f);
            }
        }

        void FloatLinear()
        {
            float v = 3f; int started = 0, updated = 0, completed = 0;
            var tw = DOTween.To(() => v, x => v = x, 13f, 1f).SetEase(Ease.Linear).SetDelay(0.5f).SetUpdate(UpdateType.Manual)
                .OnStart(() => started++).OnUpdate(() => updated++).OnComplete(() => completed++);
            Step(0.25f); Near("in delay", v, 3f); Equal("not started in delay", started, 0);
            Step(0.5f); Near("0.25 after delay", v, 5.5f); Equal("started once", started, 1);
            Step(0.5f); Near("0.75 after delay", v, 10.5f);
            Step(0.5f); Near("end", v, 13f); Equal("completed once", completed, 1);
            Equal("killed after complete (autoKill)", tw.IsActive(), false);
            Equal("updates", updated, 3);
        }

        void Loops()
        {
            float v = 0; int steps = 0, completes = 0;
            DOTween.To(() => v, x => v = x, 10f, 1f).SetEase(Ease.Linear).SetLoops(3, LoopType.Restart).SetUpdate(UpdateType.Manual)
                .OnStepComplete(() => steps++).OnComplete(() => completes++);
            Step(1.25f); Near("restart 1.25", v, 2.5f); Equal("restart step 1", steps, 1);
            Step(1.0f); Near("restart 2.25", v, 2.5f); Equal("restart step 2", steps, 2);
            Step(1.0f); Near("restart end", v, 10f); Equal("restart steps", steps, 3); Equal("restart complete", completes, 1);

            float y = 0;
            DOTween.To(() => y, x => y = x, 10f, 1f).SetEase(Ease.Linear).SetLoops(2, LoopType.Yoyo).SetUpdate(UpdateType.Manual);
            Step(1.25f); Near("yoyo 1.25", y, 7.5f);
            Step(0.75f); Near("yoyo end", y, 0f);

            float z = 0;
            DOTween.To(() => z, x => z = x, 10f, 1f).SetEase(Ease.Linear).SetLoops(3, LoopType.Incremental).SetUpdate(UpdateType.Manual);
            Step(1.5f); Near("incremental 1.5", z, 15f);
            Step(1.5f); Near("incremental end", z, 30f);

            float w = 0; int stepsInf = 0;
            var inf = DOTween.To(() => w, x => w = x, 1f, 0.5f).SetEase(Ease.Linear).SetLoops(-1).SetUpdate(UpdateType.Manual).OnStepComplete(() => stepsInf++);
            Step(2.6f); Near("infinite 2.6", w, 0.2f, 1e-3f); Equal("infinite steps", stepsInf, 5);
            inf.Kill();
        }

        void FromRelative()
        {
            float v = 2f;
            DOTween.To(() => v, x => v = x, 10f, 1f).SetEase(Ease.Linear).From().SetUpdate(UpdateType.Manual);
            Step(0f); Near("from start", v, 10f);
            Step(0.25f); Near("from 0.25", v, 8f);
            Step(0.75f); Near("from end", v, 2f);

            float r = 5f;
            DOTween.To(() => r, x => r = x, 10f, 1f).SetEase(Ease.Linear).SetRelative().SetUpdate(UpdateType.Manual);
            Step(0.5f); Near("relative 0.5", r, 10f);
            Step(0.5f); Near("relative end", r, 15f);

            var t = NewT("from", new Vector3(1, 2, 3));
            t.DOMove(new Vector3(5, 2, 3), 1f).SetEase(Ease.Linear).From(new Vector3(-3, 2, 3)).SetUpdate(UpdateType.Manual);
            Near("from value set immediately", t.position, new Vector3(-3, 2, 3));
            Step(0.5f); Near("from value 0.5", t.position, new Vector3(1, 2, 3));
            Destroy(t.gameObject);
        }

        void SpeedBased()
        {
            float v = 0;
            var tw = DOTween.To(() => v, x => v = x, 10f, 5f).SetSpeedBased().SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(1f); Near("speed based 1s", v, 5f);
            Near("speed based duration", tw.Duration(), 2f);
            Step(1f); Near("speed based end", v, 10f);
            var t = NewT("speed", Vector3.zero);
            var tv = t.DOMove(new Vector3(3, 4, 0), 2f).SetSpeedBased().SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(1f); Near("vector speed based duration", tv.Duration(), 2.5f);
            Near("vector speed based 1s", t.position, new Vector3(1.2f, 1.6f, 0));
            Destroy(t.gameObject);
        }

        void ChangeValues()
        {
            float v = 0;
            var tw = DOTween.To(() => v, x => v = x, 10f, 2f).SetEase(Ease.Linear).SetAutoKill(false).SetUpdate(UpdateType.Manual);
            Step(1f); Near("before change", v, 5f);
            tw.ChangeEndValue(20f, true);   // snap start to current value, restart
            Near("after change end (restarted)", v, 5f);
            Step(1f); Near("change end 1s", v, 12.5f);
            tw.ChangeValues(0f, 1f, 1f);
            Step(0.5f); Near("change values 0.5", v, 0.5f);
            tw.ChangeStartValue(-1f);
            Step(0.5f); Near("change start 0.5", v, 0f);
            tw.Kill();
        }

        void Sequences()
        {
            float a = 0, b = 0, c = 0; int cb = 0, done = 0;
            var s = DOTween.Sequence().SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            s.Append(DOTween.To(() => a, x => a = x, 1f, 1f).SetEase(Ease.Linear));
            s.Append(DOTween.To(() => b, x => b = x, 1f, 1f).SetEase(Ease.Linear));
            s.Insert(0f, DOTween.To(() => c, x => c = x, 1f, 2f).SetEase(Ease.Linear));
            s.AppendCallback(() => cb++);
            s.AppendInterval(0.5f);
            s.OnComplete(() => done++);
            Near("seq duration", s.Duration(), 2.5f);
            Step(1.5f); Near("seq a", a, 1f); Near("seq b", b, 0.5f); Near("seq c", c, 0.75f); Equal("seq callback not yet", cb, 0);
            Step(0.75f); Equal("seq callback once", cb, 1); Equal("seq not complete", done, 0);
            Step(0.5f); Equal("seq complete", done, 1);

            float d = 0;
            var y = DOTween.Sequence().SetEase(Ease.Linear).SetUpdate(UpdateType.Manual).SetLoops(2, LoopType.Yoyo);
            y.Append(DOTween.To(() => d, x => d = x, 4f, 1f).SetEase(Ease.Linear)).Join(DOTween.To(() => a, x => a = x, 0f, 1f).SetEase(Ease.Linear));
            Step(1.5f); Near("seq yoyo 1.5", d, 2f); Near("seq join", a, 0.5f);
            Step(0.5f); Near("seq yoyo end", d, 0f);

            float e = 0;
            var pre = DOTween.Sequence().SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            pre.Append(DOTween.To(() => e, x => e = x, 1f, 1f).SetEase(Ease.Linear)).PrependInterval(1f);
            Step(1.5f); Near("seq prepend interval", e, 0.5f);
        }

        void FilteredOps()
        {
            float v1 = 0, v2 = 0, v3 = 0, v4 = 0;
            var target = new object();
            DOTween.To(() => v1, x => v1 = x, 1f, 1f).SetId("str").SetUpdate(UpdateType.Manual);
            DOTween.To(() => v2, x => v2 = x, 1f, 1f).SetId(7).SetUpdate(UpdateType.Manual);
            DOTween.To(() => v3, x => v3 = x, 1f, 1f).SetTarget(target).SetUpdate(UpdateType.Manual);
            int completed4 = 0;
            DOTween.To(() => v4, x => v4 = x, 1f, 1f).SetId("other").SetUpdate(UpdateType.Manual).OnComplete(() => completed4++);
            Step(0.25f);
            Equal("IsTweening str", DOTween.IsTweening("str"), true);
            Equal("TweensById int", DOTween.TweensById(7)?.Count ?? 0, 1);
            Equal("Pause by target", DOTween.Pause(target), 1);
            Equal("Pause again (already paused)", DOTween.Pause(target), 0);
            Equal("TotalPlayingTweens", DOTween.TotalPlayingTweens(), 3);
            Step(0.25f); Near("paused target held (OutQuad at 0.25)", v3, 0.4375f, 1e-3f);
            Equal("Play by target", DOTween.Play(target), 1);
            Equal("Complete with callbacks", DOTween.Complete("other", true), 1);
            Equal("OnComplete via Complete", completed4, 1); Near("completed value", v4, 1f);
            Equal("Kill string id", DOTween.Kill("str"), 1);
            Equal("Kill int id", DOTween.Kill(7), 1);
            Equal("IsTweening killed", DOTween.IsTweening("str"), false);
            float k1 = 0, k2 = 0;
            DOTween.To(() => k1, x => k1 = x, 1f, 1f).SetId("keep").SetUpdate(UpdateType.Manual);
            DOTween.To(() => k2, x => k2 = x, 1f, 1f).SetId("drop").SetUpdate(UpdateType.Manual);
            Equal("KillAll except", DOTween.KillAll(false, "keep"), 2);   // target tween + "drop"
            Equal("kept", DOTween.IsTweening("keep"), true);
            Equal("Kill target+id", DOTween.Kill(target, "nope"), 0);
        }

        void VectorAxisSnap()
        {
            var t = NewT("axis", new Vector3(1, 2, 3));
            t.DOMove(new Vector3(11, 22, 33), 1f).SetOptions(AxisConstraint.X).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f); Near("axis x only", t.position, new Vector3(6, 2, 3));
            DOTween.Kill(t);
            t.position = Vector3.zero;
            t.DOMove(new Vector3(10, 10, 10), 1f, true).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.25f); Near("snapping rounds half to even", t.position, new Vector3(2, 2, 2));   // 2.5 -> 2 (banker's)
            Step(0.1f); Near("snapping 0.35", t.position, new Vector3(4, 4, 4));                    // 3.5 -> 4
            Destroy(t.gameObject);
        }

        void Rotations()
        {
            var t = NewT("rot", Vector3.zero); t.rotation = Quaternion.identity;
            t.DORotate(new Vector3(0, 90, 0), 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f); Near("rotate fast half", t.rotation, Quaternion.Euler(0, 45, 0));
            Step(0.5f); Near("rotate fast end", t.rotation, Quaternion.Euler(0, 90, 0));
            t.rotation = Quaternion.identity;
            t.DORotate(new Vector3(0, 450, 0), 1f, RotateMode.FastBeyond360).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f); Near("rotate beyond360 half", t.rotation, Quaternion.Euler(0, 225, 0));
            Step(0.5f);
            t.rotation = Quaternion.Euler(0, 90, 0);
            t.DORotate(new Vector3(90, 0, 0), 1f, RotateMode.WorldAxisAdd).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(1f); Near("world axis add", t.rotation, Quaternion.Euler(90, 0, 0) * Quaternion.Euler(0, 90, 0));
            t.rotation = Quaternion.Euler(0, 90, 0);
            t.DORotate(new Vector3(90, 0, 0), 1f, RotateMode.LocalAxisAdd).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(1f); Near("local axis add", t.rotation, Quaternion.Euler(0, 90, 0) * Quaternion.Euler(90, 0, 0));
            t.rotation = Quaternion.identity;
            t.DORotateQuaternion(Quaternion.Euler(0, 0, 120), 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f); Near("rotate quaternion slerp", t.rotation, Quaternion.Slerp(Quaternion.identity, Quaternion.Euler(0, 0, 120), 0.5f));
            Destroy(t.gameObject);
        }

        void ColorString()
        {
            Color col = new Color(0, 0, 0, 1);
            DOTween.To(() => col, x => col = x, new Color(1, 0.5f, 0.25f, 0), 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f);
            Near("color r", col.r, 0.5f); Near("color g", col.g, 0.25f); Near("color b", col.b, 0.125f); Near("color a", col.a, 0.5f);
            string s = "";
            DOTween.To(() => s, x => s = x, "Hello World", 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f); Equal("string half (5.5 -> 6, banker's)", s, "Hello ");
            Step(0.5f); Equal("string end", s, "Hello World");
            string r = "abcdef";
            DOTween.To(() => r, x => r = x, "XY", 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f); Equal("string replace longer start", r, "Xbcd");   // 1 char of XY + 3 of abcdef from index 1
        }

        void PunchShake()
        {
            var t = NewT("punch", new Vector3(1, 1, 1));
            t.DOPunchPosition(new Vector3(0, 2, 0), 1f).SetUpdate(UpdateType.Manual);
            Step(0.1f);
            if (t.position.y > 1.01f) Pass(); else Fail("punch moves", t.position.ToString("F4"));
            Step(1f); Near("punch returns", t.position, new Vector3(1, 1, 1));

            var p1 = ShakeRun(1234); var p2 = ShakeRun(1234);
            bool same = p1.Count == p2.Count;
            for (int i = 0; same && i < p1.Count; i++) same = p1[i] == p2[i];
            if (same) Pass(); else Fail("shake deterministic under Random.InitState", "two runs differ");
            float maxDist = 0; foreach (var p in p1) maxDist = Math.Max(maxDist, (p - new Vector3(5, 5, 5)).magnitude);
            if (maxDist > 0.05f && maxDist <= 1.0001f) Pass(); else Fail("shake bounded by strength", maxDist.ToString("F5"));
            Near("shake returns", p1[p1.Count - 1], new Vector3(5, 5, 5));

            t.rotation = Quaternion.Euler(10, 20, 30);
            t.DOShakeRotation(1f, 30f).SetUpdate(UpdateType.Manual);
            Step(0.37f);
            if (Quaternion.Angle(t.rotation, Quaternion.Euler(10, 20, 30)) > 0.01f) Pass(); else Fail("shake rotation moves", "");
            Step(1f); Near("shake rotation returns", t.rotation, Quaternion.Euler(10, 20, 30), 0.05f);
            Destroy(t.gameObject);
        }

        List<Vector3> ShakeRun(int seed)
        {
            var t = NewT("shake", new Vector3(5, 5, 5));
            UnityEngine.Random.InitState(seed);
            t.DOShakePosition(1f, 1f, 10, 90f, false, true).SetUpdate(UpdateType.Manual);
            var res = new List<Vector3>();
            for (int i = 0; i < 25; i++) { Step(0.05f); res.Add(t.position); }
            Step(1f); res.Add(t.position);
            Destroy(t.gameObject);
            return res;
        }

        void Paths()
        {
            var t = NewT("path", Vector3.zero);
            var wpHits = new List<int>();
            t.DOPath(new[] { new Vector3(10, 0, 0), new Vector3(10, 10, 0) }, 2f, PathType.Linear).SetEase(Ease.Linear)
                .SetUpdate(UpdateType.Manual).OnWaypointChange(i => wpHits.Add(i));
            Step(1f); Near("linear path half (constant speed)", t.position, new Vector3(10, 0, 0), 1e-3f);
            Step(0.5f); Near("linear path 0.75", t.position, new Vector3(10, 5, 0), 1e-3f);
            Step(0.5f); Near("linear path end", t.position, new Vector3(10, 10, 0));
            Equal("waypoint callbacks", string.Join(",", wpHits), "0,1,2");

            t.position = Vector3.zero;
            t.DOPath(new[] { new Vector3(5, 5, 0), new Vector3(10, 0, 0) }, 1f, PathType.CatmullRom).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(1f); Near("catmull-rom end", t.position, new Vector3(10, 0, 0));

            t.position = Vector3.zero;
            t.DOPath(new[] { new Vector3(0, 0, 10) }, 1f, PathType.Linear).SetLookAt(0.01f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f); Near("path orient to path", t.rotation, Quaternion.LookRotation(Vector3.forward), 0.5f);
            Destroy(t.gameObject);
        }

        void LookAts()
        {
            var t = NewT("look", Vector3.zero); t.rotation = Quaternion.identity;
            t.DOLookAt(new Vector3(10, 0, 0), 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(1f); Near("look at", t.rotation, Quaternion.LookRotation(Vector3.right));
            t.rotation = Quaternion.identity;
            t.DOLookAt(new Vector3(0, 0, 10), 1f, AxisConstraint.None, new Vector3(1, 0, 0)).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(1f); Near("look at with up", t.rotation, Quaternion.LookRotation(Vector3.forward, Vector3.right));
            Destroy(t.gameObject);
        }

        void Blendables()
        {
            var t = NewT("blend", Vector3.zero); t.rotation = Quaternion.identity;
            t.DOBlendableMoveBy(new Vector3(1, 0, 0), 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            t.DOBlendableMoveBy(new Vector3(0, 2, 0), 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(0.5f); Near("blend move half", t.position, new Vector3(0.5f, 1, 0));
            Step(0.5f); Near("blend move end", t.position, new Vector3(1, 2, 0));
            t.rotation = Quaternion.Euler(0, 30, 0);
            t.DOBlendableRotateBy(new Vector3(0, 60, 0), 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            Step(1f); Near("blend rotate by", t.rotation, Quaternion.Euler(0, 90, 0));
            t.DOBlendablePunchRotation(new Vector3(0, 0, 40), 1f).SetUpdate(UpdateType.Manual);
            Step(0.1f);
            if (Quaternion.Angle(t.rotation, Quaternion.Euler(0, 90, 0)) > 0.1f) Pass(); else Fail("blend punch rotation moves", "");
            Step(1f); Near("blend punch rotation returns", t.rotation, Quaternion.Euler(0, 90, 0), 0.05f);
            Destroy(t.gameObject);
        }

        void CircleFrom()
        {
            Vector2 v = new Vector2(1, 0);
            var tw = DOTween.To(CirclePlugin.Get(), () => v, x => v = x, new Vector2(90, 0), 1f).SetEase(Ease.Linear).SetUpdate(UpdateType.Manual);
            tw.From();   // SetFrom before the plugin options are initialized (was a NullReferenceException)
            Step(1f);
            if (!float.IsNaN(v.x)) Pass(); else Fail("circle from", "NaN");
        }

        void SafeMode()
        {
            var t = NewT("safe", Vector3.zero);
            var tw = t.DOMove(Vector3.one, 1f).SetUpdate(UpdateType.Manual);
            Step(0.25f);
            DestroyImmediate(t.gameObject);
            Step(0.25f);   // getter / setter on a destroyed target: safe mode captures it and kills the tween
            Equal("safe mode killed tween", tw.IsActive(), false);
        }
    }
}
