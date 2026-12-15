using System;
using System.Reflection;
using Footlong;
using Footlong.Platforms;
using Footlong.PortCompat;
using UnityEngine;

namespace PortTest
{
    // Finger tracking: each finger of the free hand curls by its own value on controllers that sense the fingers
    // (Valve Index). No menu entry: it works by itself when such a controller is held.
    //
    // The hand itself is the game's: PCVRPlatform blends the open hand towards the game's ClosedHand pose, as the Quest
    // build does with three values (thumb touch, trigger, grip). This class supplies five values instead
    // (PCVRPlatform.FingerCurlSource, port/patches/555): the hand joints of XR_EXT_hand_tracking, read by the base
    // player's PortTest.OpenXR.PortHandTracking, turned into one bend per finger.
    //
    // Bend of a finger = the sum of the angles between its consecutive bones (the same number whatever space or axes
    // the joints come in). The thumb closes sideways across the palm more than it bends, so its measure is the distance
    // from its tip to the base of the little finger, in hand lengths (wrist to the middle finger's knuckle). The game's
    // own two poses are measured the same way, and a tracked value is placed between them: the open pose -> 0,
    // ClosedHand -> 1. So the glove's finger is bent about as far as the
    // real one, and it can never leave the range of the game's two poses.
    //
    // Modes (recomp_settings.json "fingerTracking", not on a settings page): 0 off (the Quest hand), 1 automatic = every
    // hand the runtime gives joints for (default since 0.2.2, user 2026-12-11: Valve Index, Steam Frame - which SteamVR
    // presents as a Touch controller, so no controller name could single it out - and whatever senses fingers next;
    // for a controller without finger sensors SteamVR estimates the joints from the same trigger, grip and thumb
    // touches the Quest hand is made of), 2 only hands holding an Index controller (the rule before 0.2.2).
    // Held items are not affected (their hand is the item's own grab pose, as on Quest).
    // PlayStation VR2 Sense controllers (RecompSenseThumb): their hands go through this source in every mode, the thumb
    // resting on a face button as on Quest, never on the stick (with joints: the other four fingers from them, the
    // thumb still the face-button rule).
    //   -porttest-fingers-log   once a second: the tracked bends and the resulting values of both hands (for tuning
    //                           with a real controller)
    public static class RecompFingers
    {
        public static readonly string[] Labels = { "off", "automatic", "Index controllers only" };

        public const int Joints = 26;

        // the chain of each finger as joint indices (HandPose.BoneIndices = the OpenXR joint order); the thumb's is
        // not used (see Bends)
        static readonly int[][] Chains =
        {
            new[] { 2, 3, 4, 5 },
            new[] { 6, 7, 8, 9, 10 },
            new[] { 11, 12, 13, 14, 15 },
            new[] { 16, 17, 18, 19, 20 },
            new[] { 21, 22, 23, 24, 25 },
        };

        // the measures of the game's open and ClosedHand poses per finger (thumb: hand lengths, others: degrees);
        // measured from the poses at first use (these numbers are only what is used when PCVRPlatform's pose cannot
        // be read)
        static readonly float[] openBend = { 1.1f, 28f, 64f, 85f, 96f };
        static readonly float[] closedBend = { 0.6f, 269f, 269f, 276f, 275f };
        static bool calibrated;

        /// <summary>Test seam: joint positions instead of the runtime's (left?, 78 floats) -> has them.</summary>
        public static Func<bool, float[], bool> TestJoints;

        static Func<bool, float[], bool> runtimeJoints;
        static bool lookedUp;
        static int mode;
        static readonly float[] joints = new float[Joints * 3];
        static readonly float[] bends = new float[5];
        static readonly bool[] active = new bool[2];
        static readonly float[][] lastBends = { new float[5], new float[5] };
        static readonly float[][] lastCurls = { new float[5], new float[5] };
        static bool logValues;
        static float nextLog;

        public static int Mode => mode;

        /// <summary>Whether each hand's fingers came from tracking the last time the game asked (left, right).</summary>
        public static bool Active(bool left) => active[left ? 0 : 1];

        public static string OpenBends => string.Join(", ", Array.ConvertAll(openBend, v => v.ToString(v < 10f ? "F2" : "F0")));

        public static string ClosedBends => string.Join(", ", Array.ConvertAll(closedBend, v => v.ToString(v < 10f ? "F2" : "F0")));

        public static string Describe()
        {
            string src = TestJoints != null ? "test joints" : runtimeJoints != null ? "runtime joints" : "no joint source in this player";
            return $"mode {Labels[Mathf.Clamp(mode, 0, Labels.Length - 1)]}; {src}; left {(active[0] ? "tracked" : "not tracked")}, right {(active[1] ? "tracked" : "not tracked")}";
        }

        public static void Apply(int newMode)
        {
            newMode = Mathf.Clamp(newMode, 0, Labels.Length - 1);
            if (!lookedUp)
            {
                lookedUp = true;
                logValues = Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-fingers-log") >= 0;
                // the base player's feature, when this player has it (an older base player has not: the setting then does nothing)
                try
                {
                    var t = Type.GetType("PortTest.OpenXR.PortHandTracking, PortTest.OpenXR");
                    var m = t?.GetMethod("TryGetJoints", BindingFlags.Public | BindingFlags.Static, null, new[] { typeof(bool), typeof(float[]) }, null);
                    if (m != null) runtimeJoints = (Func<bool, float[], bool>)Delegate.CreateDelegate(typeof(Func<bool, float[], bool>), m);
                }
                catch (Exception ex)
                {
                    Debug.Log("[Recomp] fingers: no joint source: " + ex.Message);
                }
            }
            // PlayStation VR2 Sense controllers (RecompSenseThumb) take the thumb through this source in every mode
            bool sense = RecompSenseThumb.Active;
            bool want = newMode != 0 || sense;
            bool changed = newMode != mode || (PCVRPlatform.FingerCurlSource != null) != want;
            mode = newMode;
            if (mode == 0) active[0] = active[1] = false;
            if (!want)
            {
                PCVRPlatform.FingerCurlSource = null;
            }
            else
            {
                if (mode != 0) Calibrate();
                PCVRPlatform.FingerCurlSource = Source;
            }
            if (changed) Debug.Log("[Recomp] fingers: " + Describe() + (mode != 0 ? $"; open bends {OpenBends}, closed {ClosedBends}" : "") + (sense ? "; PlayStation VR2 Sense controllers: the thumb follows their face buttons" : ""));
        }

        /// <summary>Applies the current mode again (RecompSenseThumb, when it decides the controllers are Sense controllers).</summary>
        public static void Refresh() => Apply(mode);

        static bool Source(Footlong.Input.XRHand hand, float[] curl)
        {
            bool left = hand == Footlong.Input.XRHand.Left;
            int h = left ? 0 : 1;
            active[h] = false;
            bool tracked = mode != 0 && Tracked(hand, left, h, curl);
            return RecompSenseThumb.Applies(hand) ? RecompSenseThumb.Fill(hand, curl, tracked) : tracked;
        }

        // the runtime's finger joints for this hand -> curl (the rule of the mode)
        static bool Tracked(Footlong.Input.XRHand hand, bool left, int h, float[] curl)
        {
            var test = TestJoints;
            if (test == null)
            {
                if (runtimeJoints == null) return false;
                if (mode == 2 && (left ? ControllerProfiles.LeftProfile : ControllerProfiles.RightProfile) != ControllerProfiles.Profile.Index) return false;
            }
            bool ok;
            try
            {
                ok = (test ?? runtimeJoints)(left, joints);
            }
            catch (Exception ex)
            {
                Debug.Log("[Recomp] fingers: joint source failed, switched off: " + ex.Message);
                runtimeJoints = null;
                return false;
            }
            if (!ok || !Curls(joints, curl, bends)) return false;
            active[h] = true;
            Array.Copy(bends, lastBends[h], 5);
            Array.Copy(curl, lastCurls[h], 5);
            if (logValues && h == 1 && Time.realtimeSinceStartup >= nextLog)
            {
                nextLog = Time.realtimeSinceStartup + 1f;
                Debug.Log($"[Recomp] fingers: left {(active[0] ? Row(0) : "-")}; right {Row(1)}");
            }
            return true;
        }

        static string Row(int h)
        {
            var b = lastBends[h];
            var c = lastCurls[h];
            return $"bend {b[0]:F2} {b[1]:F0} {b[2]:F0} {b[3]:F0} {b[4]:F0} -> {c[0]:F2} {c[1]:F2} {c[2]:F2} {c[3]:F2} {c[4]:F2}";
        }

        static Vector3 Joint(float[] p, int j) => new Vector3(p[j * 3], p[j * 3 + 1], p[j * 3 + 2]);

        /// <summary>The measure of each finger. Index to little: the bend in degrees, the sum of the angles between
        /// consecutive bones of its chain. Thumb: the distance from its tip to the base of the little finger, in hand
        /// lengths. False when a bone has no length (joints missing or collapsed).</summary>
        public static bool Bends(float[] positions, float[] outBends)
        {
            float handLength = (Joint(positions, 12) - Joint(positions, 1)).magnitude;
            if (!(handLength > 1e-4f) || float.IsNaN(handLength) || float.IsInfinity(handLength)) return false;
            float thumb = (Joint(positions, 5) - Joint(positions, 21)).magnitude / handLength;
            if (float.IsNaN(thumb) || float.IsInfinity(thumb)) return false;
            outBends[0] = thumb;
            for (int f = 1; f < 5; f++)
            {
                var c = Chains[f];
                float sum = 0f;
                Vector3 prev = default;
                for (int k = 0; k + 1 < c.Length; k++)
                {
                    int a = c[k] * 3, b = c[k + 1] * 3;
                    var bone = new Vector3(positions[b] - positions[a], positions[b + 1] - positions[a + 1], positions[b + 2] - positions[a + 2]);
                    float len = bone.magnitude;
                    if (!(len > 1e-5f) || float.IsNaN(len) || float.IsInfinity(len)) return false;
                    bone /= len;
                    if (k > 0) sum += Mathf.Acos(Mathf.Clamp(Vector3.Dot(prev, bone), -1f, 1f)) * Mathf.Rad2Deg;
                    prev = bone;
                }
                outBends[f] = sum;
            }
            return true;
        }

        /// <summary>Joint positions -> the five curl values (0 = the game's open pose, 1 = its ClosedHand pose).</summary>
        public static bool Curls(float[] positions, float[] curl, float[] scratchBends = null)
        {
            var b = scratchBends ?? new float[5];
            if (!Bends(positions, b)) return false;
            Calibrate();
            for (int f = 0; f < 5; f++)
            {
                float range = closedBend[f] - openBend[f];   // negative for the thumb (a distance that shrinks)
                curl[f] = Mathf.Abs(range) < 1e-4f ? 0f : Mathf.Clamp01((b[f] - openBend[f]) / range);
            }
            return true;
        }

        /// <summary>The joint positions of a game hand pose in the wrist's space (the pose stores each bone relative to its parent).</summary>
        public static void PosePositions(HandPose pose, float[] positions)
        {
            var wp = new Vector3[Joints];
            var wr = new Quaternion[Joints];
            wp[1] = Vector3.zero;
            wr[1] = Quaternion.identity;
            for (int n = 0; n < Joints; n++)
            {
                int i = n == 0 ? 0 : n;            // 0 (palm) hangs on 1 (wrist), every other parent has a lower index
                if (i == 1) continue;
                int p = HandPose.BoneParentIndices.GetParentIndex(i);
                if (p < 0) p = 1;
                wp[i] = wp[p] + wr[p] * pose.bonePositions[i];
                wr[i] = wr[p] * pose.boneRotations[i];
            }
            for (int i = 0; i < Joints; i++)
            {
                positions[i * 3] = wp[i].x;
                positions[i * 3 + 1] = wp[i].y;
                positions[i * 3 + 2] = wp[i].z;
            }
        }

        /// <summary>The game's ClosedHand pose as PCVRPlatform carries it (null if it cannot be read).</summary>
        public static HandPose FistPose(bool left)
        {
            try
            {
                return typeof(PCVRPlatform).GetField(left ? "FistLeft" : "FistRight", BindingFlags.NonPublic | BindingFlags.Static)?.GetValue(null) as HandPose;
            }
            catch (Exception)
            {
                return null;
            }
        }

        static void Calibrate()
        {
            if (calibrated) return;
            calibrated = true;
            try
            {
                var fist = FistPose(false);
                if (fist == null) { Debug.Log("[Recomp] fingers: ClosedHand pose not readable, built-in bend ranges used"); return; }
                var pos = new float[Joints * 3];
                var open = new float[5];
                var closed = new float[5];
                PosePositions(HandPose.Default(Footlong.Input.XRHand.Right), pos);
                if (!Bends(pos, open)) return;
                PosePositions(fist, pos);
                if (!Bends(pos, closed)) return;
                if (open[0] - closed[0] < 0.1f) return;       // not two different poses: keep the built-in numbers
                for (int f = 1; f < 5; f++)
                {
                    if (closed[f] - open[f] < 10f) return;
                }
                Array.Copy(open, openBend, 5);
                Array.Copy(closed, closedBend, 5);
            }
            catch (Exception ex)
            {
                Debug.Log("[Recomp] fingers: bend ranges: " + ex.Message);
            }
        }
    }
}
