using System;
using System.Collections;
using Footlong;
using Footlong.Platforms;
using UnityEngine;

namespace PortTest
{
    // -porttest-fingercurl (desktop, no headset): RecompFingers with made-up hand joints.
    //   maths    a flat finger bent by the same angle at each joint measures three times that angle (independent of
    //            the game's poses); the game's open pose measures less than its ClosedHand pose on every finger
    //   scale    joints built from the game's own poses give 0 (open), 1 (ClosedHand) and something in between
    //   hand     in the running game: with only the right index curled, the hand pose the game is given has its index
    //            bones at ClosedHand and its middle finger at the open pose; then the reverse; the left hand (no joints) is untouched;
    //            with the setting Off the right hand is the Quest hand again
    // Logs "[PortTest] fingercurl: <check>: PASS|FAIL|GAP ..." and "[PortTest] fingercurl: N passed, M failed".
    public sealed class RecompFingersProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-fingercurl") < 0) return;
            var go = new GameObject("PortTest.RecompFingersProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompFingersProbe>();
        }

        int passed, failed;
        readonly float[] target = new float[5];   // the curl the made-up right hand shows, per finger
        HandPose open, fist;
        readonly HandPose mixed = new HandPose(Footlong.Input.XRHand.Right);

        static void Log(string s) => Debug.Log("[PortTest] fingercurl: " + s);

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

        // the right hand's joints: the game's poses blended per finger by `target`, as PCVRPlatform blends them
        void Mixed(float[] positions)
        {
            for (int i = 0; i < 26; i++)
            {
                int f = HandPose.GetFingerFromBone(i);
                float t = f < 0 ? 0f : target[f];
                mixed.bonePositions[i] = Vector3.Lerp(open.bonePositions[i], fist.bonePositions[i], t);
                mixed.boneRotations[i] = Quaternion.Slerp(open.boneRotations[i], fist.boneRotations[i], t);
            }
            RecompFingers.PosePositions(mixed, positions);
        }

        bool Joints(bool left, float[] positions)
        {
            if (left) return false;
            Mixed(positions);
            return true;
        }

        void Set(float thumb, float index, float middle, float ring, float little)
        {
            target[0] = thumb; target[1] = index; target[2] = middle; target[3] = ring; target[4] = little;
        }

        static string F(float[] v) => $"{v[0]:F2} {v[1]:F2} {v[2]:F2} {v[3]:F2} {v[4]:F2}";

        // the largest angle (degrees) between a finger's bones in the hand pose the game is given (Input.GetHandTracking:
        // what HandAnimator copies to the glove every frame) and a pose's. The glove itself is not compared: without a
        // headset the game keeps the HandAnimators disabled, so the gloves do not move at all.
        static float Off(Gloves unused, Footlong.Input.XRHand hand, HandPose pose, int finger)
        {
            var given = Singleton<Footlong.Input>.I.GetHandTracking(hand);
            float worst = 0f;
            for (int i = 2; i < 26; i++)
            {
                if (HandPose.GetFingerFromBone(i) != finger) continue;
                worst = Mathf.Max(worst, Quaternion.Angle(given.boneRotations[i], pose.boneRotations[i]));
            }
            return worst;
        }

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Camera.main == null && Time.realtimeSinceStartup - t0 < 60f) yield return null;
            yield return Wait(8f);
            var pos = new float[78];
            var bends = new float[5];
            var curl = new float[5];

            // ---- maths: every finger a flat chain bent by 20 degrees at each joint
            for (int f = 0; f < 5; f++)
            {
                int first = f == 0 ? 2 : 6 + 5 * (f - 1), n = f == 0 ? 4 : 5;
                var p = new Vector3(0.02f * f, 0f, 0f);
                float angle = 0f;
                for (int k = 0; k < n; k++)
                {
                    pos[(first + k) * 3] = p.x; pos[(first + k) * 3 + 1] = p.y; pos[(first + k) * 3 + 2] = p.z;
                    if (k > 0) angle += 20f;
                    p += Quaternion.Euler(angle, 0f, 0f) * Vector3.forward * 0.03f;
                }
            }
            bool ok = RecompFingers.Bends(pos, bends);
            // thumb: tip (joint 5) to the little finger's base (21), over wrist (1) to the middle knuckle (12)
            Vector3 tip = new Vector3(pos[15], pos[16], pos[17]), little = new Vector3(pos[63], pos[64], pos[65]), knuckle = new Vector3(pos[36], pos[37], pos[38]);
            float thumbExpected = (tip - little).magnitude / knuckle.magnitude;
            Check("maths: a chain bent 20 degrees per joint", ok && Mathf.Abs(bends[0] - thumbExpected) < 0.001f && Mathf.Abs(bends[1] - 60f) < 0.1f && Mathf.Abs(bends[2] - 60f) < 0.1f && Mathf.Abs(bends[3] - 60f) < 0.1f && Mathf.Abs(bends[4] - 60f) < 0.1f,
                $"measures {bends[0]:F3} {bends[1]:F1} {bends[2]:F1} {bends[3]:F1} {bends[4]:F1} (expected {thumbExpected:F3} for the thumb's distance, 60 for the others)");
            Array.Clear(pos, 0, pos.Length);
            Check("maths: collapsed joints are refused", !RecompFingers.Bends(pos, bends), "all joints at one point");

            open = HandPose.Default(Footlong.Input.XRHand.Right);
            fist = RecompFingers.FistPose(false);
            Check("the game's ClosedHand pose is readable", fist != null, fist != null ? "PCVRPlatform.FistRight" : "not found");
            if (fist == null) { Log($"{passed} passed, {failed} failed"); yield break; }

            // ---- scale: the game's own poses through the same measurement
            var s = RecompSettings.Current;
            int before = s.fingerTracking;
            s.fingerTracking = 2;
            RecompSettings.NotifyChanged(saveNow: false);
            Log($"bend of the open pose {RecompFingers.OpenBends}; of ClosedHand {RecompFingers.ClosedBends}");
            Set(0, 0, 0, 0, 0); Mixed(pos); RecompFingers.Curls(pos, curl);
            Check("scale: the open pose is 0", Mathf.Max(curl) < 0.01f, F(curl));
            Set(1, 1, 1, 1, 1); Mixed(pos); RecompFingers.Curls(pos, curl);
            Check("scale: ClosedHand is 1", Mathf.Min(curl) > 0.99f, F(curl));
            Set(0.5f, 0.5f, 0.5f, 0.5f, 0.5f); Mixed(pos); RecompFingers.Curls(pos, curl);
            // (the thumb's measure is a distance: it rises all the way, checked below, but not evenly)
            Check("scale: half way is near a half", curl[0] > 0.1f && curl[0] < 0.9f && Mathf.Min(curl[1], curl[2], curl[3], curl[4]) > 0.3f && Mathf.Max(curl[1], curl[2], curl[3], curl[4]) < 0.7f, F(curl));
            float last = -1f;
            bool rising = true;
            string steps = "";
            for (int k = 0; k <= 10; k++)
            {
                Set(k / 10f, 0, 0, 0, 0); Mixed(pos); RecompFingers.Curls(pos, curl);
                if (curl[0] < last - 0.001f) rising = false;
                last = curl[0];
                steps += curl[0].ToString("F2") + " ";
            }
            Check("scale: the thumb's value rises all the way", rising, steps.Trim());
            Set(0, 1, 0, 0.5f, 0); Mixed(pos); RecompFingers.Curls(pos, curl);
            Check("scale: fingers are independent", curl[0] < 0.01f && curl[1] > 0.99f && curl[2] < 0.01f && curl[3] > 0.3f && curl[3] < 0.7f && curl[4] < 0.01f, F(curl));

            // ---- hand: in the running game
            t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 60f)
            {
                var pl = Singleton<Player>.I;
                var rh = pl != null ? pl.GetInteractionHand(Footlong.Input.XRHand.Right) : null;
                if (rh != null && rh.animator != null && rh.animator.WearingGloves != null) break;
                yield return null;
            }
            yield return Wait(2f);
            var player = Singleton<Player>.I;
            var right = player != null ? player.GetInteractionHand(Footlong.Input.XRHand.Right) : null;
            var left = player != null ? player.GetInteractionHand(Footlong.Input.XRHand.Left) : null;
            var gloves = right != null && right.animator != null ? right.animator.WearingGloves : null;
            var glovesLeft = left != null && left.animator != null ? left.animator.WearingGloves : null;
            if (gloves == null || glovesLeft == null)
            {
                Log($"hand: GAP (no player hands with gloves in this scene: player {(player != null)}, right gloves {(gloves != null)}, left gloves {(glovesLeft != null)})");
            }
            else
            {
                const float tol = 6f;
                var R = Footlong.Input.XRHand.Right;
                var L = Footlong.Input.XRHand.Left;
                var openLeft = HandPose.Default(L);
                Log($"hand: HandAnimator enabled {right.animator.isActiveAndEnabled} (off without a headset: the glove is then not driven, the pose given to it is what is checked)");
                RecompFingers.TestJoints = Joints;
                Set(0, 1, 0, 0, 0);
                yield return Wait(1.5f);
                float i1 = Off(gloves, R, fist, 1), m1 = Off(gloves, R, open, 2), l1 = Off(gloves, R, open, 4);
                Check("hand: index curled alone", RecompFingers.Active(false) && i1 < tol && m1 < tol && l1 < tol,
                    $"tracked {RecompFingers.Active(false)}; index {i1:F1} deg from ClosedHand, middle {m1:F1} and little {l1:F1} deg from open");
                Set(0, 0, 1, 1, 0);
                yield return Wait(1.5f);
                float i2 = Off(gloves, R, open, 1), m2 = Off(gloves, R, fist, 2), r2 = Off(gloves, R, fist, 3), l2 = Off(gloves, R, open, 4);
                Check("hand: middle and ring curled, index and little open", i2 < tol && m2 < tol && r2 < tol && l2 < tol,
                    $"index {i2:F1} from open, middle {m2:F1} and ring {r2:F1} from ClosedHand, little {l2:F1} from open");
                Set(1, 0, 0, 0, 1);
                yield return Wait(1.5f);
                float th = Off(gloves, R, fist, 0), l3 = Off(gloves, R, fist, 4), m3 = Off(gloves, R, open, 2);
                Check("hand: thumb and little curled", th < tol && l3 < tol && m3 < tol, $"thumb {th:F1} and little {l3:F1} from ClosedHand, middle {m3:F1} from open");
                float worstLeft = 0f;
                for (int f = 0; f < 5; f++) worstLeft = Mathf.Max(worstLeft, Off(glovesLeft, L, openLeft, f));
                Check("hand: the left hand (no joints) is the Quest hand", !RecompFingers.Active(true) && worstLeft < tol, $"tracked {RecompFingers.Active(true)}; {worstLeft:F1} deg from open");

                Set(1, 1, 1, 1, 1);
                s.fingerTracking = 2;   // Index controllers only - but test joints stand in for any controller: still tracked
                RecompSettings.NotifyChanged(saveNow: false);
                yield return Wait(1f);
                RecompFingers.TestJoints = null;   // now the real rule: no Index controller on the desktop
                yield return Wait(1.5f);
                float worst = 0f;
                for (int f = 0; f < 5; f++) worst = Mathf.Max(worst, Off(gloves, R, open, f));
                Check("hand: no Index controller, Index-only mode: the Quest hand", !RecompFingers.Active(false) && worst < tol, $"tracked {RecompFingers.Active(false)}; {worst:F1} deg from open; {RecompFingers.Describe()}");

                RecompFingers.TestJoints = Joints;
                s.fingerTracking = 0;
                RecompSettings.NotifyChanged(saveNow: false);
                yield return Wait(1.5f);
                worst = 0f;
                for (int f = 0; f < 5; f++) worst = Mathf.Max(worst, Off(gloves, R, open, f));
                Check("hand: Off is the Quest hand", PCVRPlatform.FingerCurlSource == null && worst < tol, $"source {(PCVRPlatform.FingerCurlSource == null ? "none" : "set")}; {worst:F1} deg from open");
                RecompFingers.TestJoints = null;
            }
            s.fingerTracking = before;
            RecompSettings.NotifyChanged(saveNow: false);
            Log($"{passed} passed, {failed} failed");
        }
    }
}
