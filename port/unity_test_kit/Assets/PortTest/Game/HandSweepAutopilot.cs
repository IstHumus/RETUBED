using System;
using System.Collections;
using System.Reflection;
using Footlong;
using Footlong.Platforms;
using UnityEngine;

namespace PortTest
{
    // -porttest-hand-sweep (no headset; pair with -porttest-hand-jitter): drives both controllers through
    // PCVRPlatform's test hook in smooth circles (12 cm radius, 0.5 Hz) - 15 s just above the surface in front of the
    // player (a table, else the floor: the physical hands are within 0.2 m of colliders, velocity-driven, and the
    // visible hands follow them) and then 10 s in open air - so HandJitterProbe can measure the hands with a known,
    // smooth input. Phase changes are logged: "[PortTest] hand sweep: ...".
    public sealed class HandSweepAutopilot : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-hand-sweep") < 0) return;
            var go = new GameObject("PortTest.HandSweepAutopilot");
            DontDestroyOnLoad(go);
            go.AddComponent<HandSweepAutopilot>();
        }

        IEnumerator Start()
        {
            Player player = null;
            float t0 = Time.realtimeSinceStartup;
            while ((player = FindFirstObjectByType<Player>()) == null || Singleton<Footlong.Input>.I == null || FindFirstObjectByType<HandTrackingDriver>() == null)
            {
                if (Time.realtimeSinceStartup - t0 > 240f) { Debug.Log("[PortTest] hand sweep: no Player / HandTrackingDriver within 240 s"); yield break; }
                yield return null;
            }
            if (UnityEngine.XR.XRSettings.isDeviceActive) { Debug.Log("[PortTest] hand sweep: headset active - not driving the hands"); yield break; }
            DesktopRig.Apply(player);
            for (int i = 0; i < 150; i++) yield return null;
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
            var left = typeof(HandTrackingDriver).GetField("leftController", F)?.GetValue(driver) as Transform;
            var right = typeof(HandTrackingDriver).GetField("rightController", F)?.GetValue(driver) as Transform;
            if (left == null || right == null) { Debug.Log("[PortTest] hand sweep: controllers not found"); yield break; }
            if (PCVRPlatform.ControllerPoseOverride == null)
                PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var p) ? p : (Pose?)null;

            var head = Camera.main != null ? Camera.main.transform : player.transform;
            Vector3 fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
            if (fwd.sqrMagnitude < 0.5f) fwd = Vector3.forward;
            int mask = ~0;
            var hc = FindFirstObjectByType<HandCollider>();
            if (hc != null) mask = hc.collisionMask;
            Vector3 probe = head.position + fwd * 0.55f;
            Vector3 surface = Physics.Raycast(probe, Vector3.down, out var hit, 3f, mask, QueryTriggerInteraction.Ignore) ? hit.point : probe + Vector3.down * 1.5f;
            Debug.Log($"[PortTest] hand sweep: surface {(hit.collider != null ? hit.collider.name : "none")} at {surface.ToString("F2")}, head {head.position.ToString("F2")}");

            // 15 cm up: within HandCollider's 0.2 m collider check (velocity-driven) without touching - pure tracking;
            // 6 cm up: the palm rests on the surface (contact limits the hand's acceleration, by design)
            yield return Sweep(left, right, surface + Vector3.up * 0.15f, fwd, 12f, "hover 15 cm");
            yield return Sweep(left, right, surface + Vector3.up * 0.06f, fwd, 12f, "touching 6 cm");
            yield return Sweep(left, right, head.position + fwd * 0.45f + Vector3.down * 0.25f, fwd, 8f, "open air");
            HandJitterProbe.Phase = "done";
            if (Physics.CheckSphere(head.position + fwd * 0.45f + Vector3.down * 0.25f, 0.25f, mask, QueryTriggerInteraction.Ignore))
                Debug.Log("[PortTest] hand sweep: note - the open-air sweep is within 0.25 m of a collider");
            Debug.Log("[PortTest] hand sweep: done");
        }

        static IEnumerator Sweep(Transform left, Transform right, Vector3 center, Vector3 fwd, float seconds, string phase)
        {
            Debug.Log($"[PortTest] hand sweep: {phase}, center {center.ToString("F2")}, {seconds:F0} s");
            HandJitterProbe.Phase = phase;
            Vector3 side = Vector3.Cross(Vector3.up, fwd).normalized;
            Quaternion rot = Quaternion.LookRotation(fwd, Vector3.up);
            float start = Time.time;
            while (Time.time - start < seconds)
            {
                float t = Time.time - start;
                float a = t * Mathf.PI;   // 0.5 Hz
                Vector3 circle = (side * Mathf.Cos(a) + fwd * Mathf.Sin(a)) * 0.12f;
                Set(Footlong.Input.XRHand.Left, left, center - side * 0.2f + circle, rot);
                Set(Footlong.Input.XRHand.Right, right, center + side * 0.2f - circle, rot);
                yield return null;
            }
        }

        static void Set(Footlong.Input.XRHand h, Transform ctrl, Vector3 world, Quaternion worldRot)
        {
            var parent = ctrl.parent;
            DesktopRig.HandPoses[h] = new Pose(parent != null ? parent.InverseTransformPoint(world) : world,
                                               parent != null ? Quaternion.Inverse(parent.rotation) * worldRot : worldRot);
        }
    }
}
