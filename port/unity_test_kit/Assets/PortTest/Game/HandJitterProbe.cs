using System;
using System.Reflection;
using Footlong;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // -porttest-hand-jitter: measures what makes hands look "shaky" / "sticky", per hand, every rendered frame:
    //  * the physical hand (HandCollider, a rigidbody stepped in FixedUpdate) against its target (the hand anchor the
    //    tracked controller drives): lag, and its frame-to-frame jitter (second difference of the offset), split by
    //    whether the hand is near colliders (collidersInRadius: velocity-driven and the visible hand follows it) or not
    //  * the visible-hand anchor against the controller (HandTrackingDriver's filtered pose): jitter of that offset
    //  * physics steps per rendered frame, deltaTime, fixedDeltaTime, TimeManager.FixedUnscaledDeltaTime, the XR
    //    display refresh rate (the game derives its fixed step from it), and the share of near-collider frames in
    //    which the physical hand's velocity did not change at all ("frozen velocity": REPAIRS #127)
    // Every 5 s one summary line per hand: "[PortTest] hand jitter <hand>: ...".
    public sealed class HandJitterProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-hand-jitter") < 0) return;
            var go = new GameObject("PortTest.HandJitterProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<HandJitterProbe>();
        }

        const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
        static readonly FieldInfo RbField = typeof(HandCollider).GetField("rigidbody", F);
        static readonly PropertyInfo TargetProp = typeof(HandCollider).GetProperty("globalTargetPosition", F);

        sealed class Acc
        {
            public int frames, near, nearFrozenVel, nearVelFrames;
            public double nearLagSum, farLagSum, nearJit2, farJit2, animJit2;
            public float nearLagMax, farLagMax, nearJitMax, animJitMax;
            public Vector3 prevOff, prevOff2, prevAnimOff, prevAnimOff2, prevVel;
            public bool havePrev, havePrev2, haveAnimPrev, haveAnimPrev2, havePrevVel;
            public void Reset()
            {
                frames = near = nearFrozenVel = nearVelFrames = 0;
                nearLagSum = farLagSum = nearJit2 = farJit2 = animJit2 = 0;
                nearLagMax = farLagMax = nearJitMax = animJitMax = 0;
            }
        }

        // HandSweepAutopilot names its phases: a change closes the current window (summary now) and the first 0.5 s
        // of the new phase (the target jumping to the new place) is not counted
        public static string Phase = "";
        string phase = "";
        float settleUntil;

        readonly Acc[] acc = { new Acc(), new Acc() };
        int fixedSteps, frames;
        readonly int[] stepHist = new int[5];
        float nextSummary;
        HandTrackingDriver driver;

        void FixedUpdate() { fixedSteps++; }

        void LateUpdate()
        {
            if (Phase != phase)
            {
                Summary();
                phase = Phase;
                settleUntil = Time.unscaledTime + 0.5f;
                foreach (var x in acc) { x.Reset(); x.havePrev = x.havePrev2 = x.haveAnimPrev = x.haveAnimPrev2 = x.havePrevVel = false; }
            }
            if (Time.unscaledTime < settleUntil) { fixedSteps = 0; return; }
            frames++;
            stepHist[System.Math.Min(fixedSteps, 4)]++;
            fixedSteps = 0;
            if (driver == null) driver = FindFirstObjectByType<HandTrackingDriver>();
            foreach (var hc in FindObjectsByType<HandCollider>(FindObjectsSortMode.None))
            {
                int h = hc.hand == Footlong.Input.XRHand.Left ? 0 : 1;
                var a = acc[h];
                a.frames++;
                Vector3 target;
                try { target = (Vector3)TargetProp.GetValue(hc); } catch { continue; }
                Vector3 off = hc.transform.position - target;
                float lag = off.magnitude;
                bool near = hc.collidersInRadius;
                if (a.havePrev && a.havePrev2)
                {
                    float jit = (off - 2 * a.prevOff + a.prevOff2).magnitude;   // second difference: high-frequency motion
                    if (near) { a.nearJit2 += jit * jit; a.nearJitMax = Mathf.Max(a.nearJitMax, jit); }
                    else a.farJit2 += jit * jit;
                }
                a.prevOff2 = a.prevOff; a.havePrev2 = a.havePrev; a.prevOff = off; a.havePrev = true;
                if (near) { a.near++; a.nearLagSum += lag; a.nearLagMax = Mathf.Max(a.nearLagMax, lag); }
                else { a.farLagSum += lag; a.farLagMax = Mathf.Max(a.farLagMax, lag); }
                var rb = RbField?.GetValue(hc) as Rigidbody;
                if (rb != null)
                {
                    Vector3 v = rb.linearVelocity;
                    if (near && a.havePrevVel && lag > 0.002f)
                    {
                        a.nearVelFrames++;
                        if ((v - a.prevVel).sqrMagnitude < 1e-12f) a.nearFrozenVel++;
                    }
                    a.prevVel = v; a.havePrevVel = true;
                }
            }
            // the visible-hand anchor against the controller (both driven per rendered frame)
            if (driver != null)
                for (int h = 0; h < 2; h++)
                {
                    var ctrl = typeof(HandTrackingDriver).GetField(h == 0 ? "leftController" : "rightController", F)?.GetValue(driver) as Transform;
                    var anchor = typeof(HandTrackingDriver).GetField(h == 0 ? "leftHandOnController" : "rightHandOnController", F)?.GetValue(driver) as Transform;
                    if (ctrl == null || anchor == null) continue;
                    var a = acc[h];
                    Vector3 off = ctrl.InverseTransformPoint(anchor.position);
                    if (a.haveAnimPrev && a.haveAnimPrev2)
                    {
                        float jit = (off - 2 * a.prevAnimOff + a.prevAnimOff2).magnitude;
                        a.animJit2 += jit * jit; a.animJitMax = Mathf.Max(a.animJitMax, jit);
                    }
                    a.prevAnimOff2 = a.prevAnimOff; a.haveAnimPrev2 = a.haveAnimPrev; a.prevAnimOff = off; a.haveAnimPrev = true;
                }
            if (Time.unscaledTime < nextSummary) return;
            Summary();
        }

        void Summary()
        {
            nextSummary = Time.unscaledTime + 5f;
            if (frames == 0) return;
            float refresh = 0;
            var displays = new System.Collections.Generic.List<XRDisplaySubsystem>();
            SubsystemManager.GetSubsystems(displays);
            bool refreshOk = displays.Count > 0 && displays[0].running && displays[0].TryGetDisplayRefreshRate(out refresh);
            Debug.Log($"[PortTest] hand jitter timing{(phase.Length > 0 ? " [" + phase + "]" : "")}: {frames} frames, physics steps per frame 0:{stepHist[0]} 1:{stepHist[1]} 2:{stepHist[2]} 3:{stepHist[3]} 4+:{stepHist[4]}, " +
                      $"deltaTime {Time.deltaTime * 1000f:F2} ms, fixedDeltaTime {Time.fixedDeltaTime * 1000f:F2} ms, TimeManager.FixedUnscaledDeltaTime {TimeManager.FixedUnscaledDeltaTime * 1000f:F2} ms, " +
                      $"XR refresh {(refreshOk ? refresh.ToString("F1") + " Hz" : "unavailable")}");
            Array.Clear(stepHist, 0, stepHist.Length); frames = 0;
            for (int h = 0; h < 2; h++)
            {
                var a = acc[h];
                if (a.frames == 0) continue;
                int far = a.frames - a.near;
                Debug.Log($"[PortTest] hand jitter {(h == 0 ? "Left" : "Right")}{(phase.Length > 0 ? " [" + phase + "]" : "")}: near colliders {a.near}/{a.frames} frames; physical hand lag near avg {(a.near > 0 ? a.nearLagSum / a.near * 1000 : 0):F1} mm max {a.nearLagMax * 1000:F1} mm, " +
                          $"far avg {(far > 0 ? a.farLagSum / far * 1000 : 0):F1} mm max {a.farLagMax * 1000:F1} mm; jitter rms near {(a.near > 2 ? System.Math.Sqrt(a.nearJit2 / a.near) * 1000 : 0):F2} mm (max {a.nearJitMax * 1000:F1}) far {(far > 2 ? System.Math.Sqrt(a.farJit2 / far) * 1000 : 0):F2} mm; " +
                          $"near frames with an unchanged velocity while lagging {a.nearFrozenVel}/{a.nearVelFrames}; hand anchor vs controller jitter rms {(a.frames > 2 ? System.Math.Sqrt(a.animJit2 / a.frames) * 1000 : 0):F3} mm (max {a.animJitMax * 1000:F2})");
                a.Reset();
            }
        }
    }
}
