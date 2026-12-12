using System;
using System.Collections;
using System.Reflection;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-fingers: every 2 s, for each hand of the worn GlovesFloppyFingers - the gloves' finger physics
    // (REPAIRS #082 let it run): NaN bones, the largest / mean angle between each finger bone and the pose the hand
    // animator asked for, the spring states and wiggle blend. Fingers "extremely broken" in the headset (vr4) while
    // grab poses (blend 0) were right.
    public sealed class FloppyFingersProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-fingers") < 0) return;
            var go = new GameObject("PortTest.FloppyFingersProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<FloppyFingersProbe>();
        }

        const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;

        IEnumerator Start()
        {
            for (int n = 0; n < 200; n++)
            {
                yield return new WaitForSecondsRealtime(2f);
                foreach (var g in FindObjectsByType<GlovesFloppyFingers>(FindObjectsSortMode.None))
                    foreach (var hand in new[] { Footlong.Input.XRHand.Left, Footlong.Input.XRHand.Right })
                        Debug.Log("[PortTest] fingers: " + Describe(g, hand));
            }
        }

        static string Describe(GlovesFloppyFingers g, Footlong.Input.XRHand hand)
        {
            bool left = hand == Footlong.Input.XRHand.Left;
            var targets = g.GetType().GetField(left ? "targetRotationsL" : "targetRotationsR", F)?.GetValue(g) as Quaternion[];
            var sims = g.GetType().GetField(left ? "flopSimsL" : "flopSimsR", F)?.GetValue(g) as SpringDamp3[];
            var lengths = g.GetType().GetField("boneLengths", F)?.GetValue(g) as float[];
            float blend = (float)(g.GetType().GetField(left ? "wiggleBlendL" : "wiggleBlendR", F)?.GetValue(g) ?? -1f);
            int nan = 0, simCount = 0; float maxAng = 0f, sumAng = 0f; int maxBone = -1, cnt = 0;
            string simInfo = "";
            for (int i = 2; i < 26; i++)
            {
                var b = g.GetBone(hand, i);
                if (b == null) continue;
                var q = b.localRotation;
                if (float.IsNaN(q.x) || float.IsNaN(q.w) || float.IsNaN(b.localPosition.x)) { nan++; continue; }
                if (targets != null)
                {
                    float a = Quaternion.Angle(q, targets[i]);
                    sumAng += a; cnt++;
                    if (a > maxAng) { maxAng = a; maxBone = i; }
                }
                if (sims != null && sims[i] != null)
                {
                    simCount++;
                    if (i == 8 || i == 9)
                        simInfo += $" sim[{i}] pos {sims[i].Position.magnitude:F3} m vel {sims[i].Velocity.magnitude:F2} m/s len {(lengths != null ? lengths[i] : -1f):F3}";
                }
            }
            return $"{hand} blend {blend:F2}, {simCount} sims, NaN bones {nan}, bone vs target: max {maxAng:F0} deg (bone {maxBone}), mean {(cnt > 0 ? sumAng / cnt : 0f):F0} deg;{simInfo}";
        }
    }
}
