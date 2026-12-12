using System.Collections.Generic;
using Footlong;
using Footlong.Platforms;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // Without a headset the player's head and both controllers sit at the play-space origin - the player's feet - which
    // is nothing like play (the body's own colliders end up under its feet). For the autopilot tests: head at standing
    // height, controllers at waist height in front, all in play-space coordinates; a hand pose can be overridden
    // (GunAutopilot moves the right hand). No effect when an XR device is active.
    public sealed class DesktopRig : MonoBehaviour
    {
        public static readonly Dictionary<Footlong.Input.XRHand, Pose> HandPoses = new Dictionary<Footlong.Input.XRHand, Pose>
        {
            { Footlong.Input.XRHand.Left, new Pose(new Vector3(-0.22f, 1.0f, 0.3f), Quaternion.identity) },
            { Footlong.Input.XRHand.Right, new Pose(new Vector3(0.22f, 1.0f, 0.3f), Quaternion.identity) },
        };
        public const float HeadHeight = 1.65f;
        Transform head;

        public static bool Apply(Player player)
        {
            if (XRSettings.isDeviceActive) return false;
            // -porttest-hand-z <meters>: controllers' forward offset (default 0.3; negative = behind the body)
            var args = System.Environment.GetCommandLineArgs();
            int ai = System.Array.IndexOf(args, "-porttest-hand-z");
            if (ai >= 0 && ai + 1 < args.Length && float.TryParse(args[ai + 1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var hz))
            {
                HandPoses[Footlong.Input.XRHand.Left] = new Pose(new Vector3(-0.22f, 1.0f, hz), Quaternion.identity);
                HandPoses[Footlong.Input.XRHand.Right] = new Pose(new Vector3(0.22f, 1.0f, hz), Quaternion.identity);
            }
            var cam = player.GetComponentInChildren<Camera>();
            if (cam == null && Camera.main != null) cam = Camera.main;
            var go = new GameObject("PortTest.DesktopRig");
            var rig = go.AddComponent<DesktopRig>();
            rig.head = cam != null ? cam.transform : null;
            if (rig.head != null)
                foreach (var b in rig.head.GetComponents<Behaviour>())
                    if (b.GetType().Name == "TrackedPoseDriver") b.enabled = false;   // legacy or Input System driver
            PCVRPlatform.ControllerPoseOverride = h => HandPoses.TryGetValue(h, out var p) ? p : (Pose?)null;
            // XRI's XRInputModalityManager shows the controller objects (and with them the interaction hands) only
            // while controllers are tracked: show them and keep it from hiding them again
            foreach (var mb in FindObjectsByType<MonoBehaviour>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                if (mb.GetType().Name != "XRInputModalityManager") continue;
                foreach (var n in new[] { "leftController", "rightController" })
                {
                    var g = mb.GetType().GetProperty(n)?.GetValue(mb) as GameObject;
                    if (g != null) { g.SetActive(true); Debug.Log($"[PortTest] desktop rig: {n} '{g.name}' shown (parent '{(g.transform.parent != null ? g.transform.parent.name : "-")}')"); }
                }
                mb.enabled = false;
            }
            Debug.Log("[PortTest] desktop rig: head " + (rig.head != null ? rig.head.name : "none") + " at " + HeadHeight + " m, controllers at waist height");
            return true;
        }

        void LateUpdate()
        {
            if (head != null) head.localPosition = new Vector3(0f, HeadHeight, 0f);
        }
    }
}
