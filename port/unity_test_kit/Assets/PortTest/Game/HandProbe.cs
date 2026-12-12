using System;
using System.Reflection;
using Footlong;
using UnityEngine;
using UnityEngine.XR;

namespace PortTest
{
    // -porttest-hands: catches the hands "freezing or drifting away" (vr4) in the act. Each frame, per hand: the raw
    // OpenXR device pose (InputDevices), the controller transform HandTrackingDriver drives, and the InteractionHand.
    // Logged (rate-limited): FREEZE - the raw pose moved > 1 cm but the controller transform did not move for 10+
    // frames; DRIFT - the hand is > 10 cm from its controller; RAW - the device reports no position / not tracked.
    // A 5 s summary line per hand gives the largest values seen.
    public sealed class HandProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-hands") < 0) return;
            var go = new GameObject("PortTest.HandProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<HandProbe>();
        }

        sealed class State
        {
            public Vector3 lastRaw, lastCtrl; public int stuckFrames; public float maxHandGap, maxStuck, maxColliderLag; public int freezes, drifts, rawLost;
            public float nextColLog;
            public float nextLog;
        }

        readonly State[] st = { new State(), new State() };
        HandTrackingDriver driver;
        float nextSummary;

        void LateUpdate()
        {
            if (driver == null) { driver = FindFirstObjectByType<HandTrackingDriver>(); if (driver == null) return; }
            for (int h = 0; h < 2; h++)
            {
                var xrHand = h == 0 ? Footlong.Input.XRHand.Left : Footlong.Input.XRHand.Right;
                var s = st[h];
                var ctrl = typeof(HandTrackingDriver).GetField(h == 0 ? "leftController" : "rightController", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public)?.GetValue(driver) as Transform;
                var dev = InputDevices.GetDeviceAtXRNode(h == 0 ? XRNode.LeftHand : XRNode.RightHand);
                bool hasPos = dev.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 raw);
                dev.TryGetFeatureValue(CommonUsages.isTracked, out bool tracked);
                InteractionHand ih = null;
                try { ih = Singleton<Player>.I != null ? Singleton<Player>.I.GetInteractionHand(xrHand) : null; } catch { }
                if (!hasPos || !tracked)
                {
                    s.rawLost++;
                    if (Time.unscaledTime > s.nextLog) { s.nextLog = Time.unscaledTime + 1f; Debug.Log($"[PortTest] hands: RAW {xrHand} device valid {dev.isValid} position {hasPos} tracked {tracked}"); }
                    continue;
                }
                if (ctrl == null) continue;
                var c = ctrl.localPosition;
                bool rawMoved = (raw - s.lastRaw).sqrMagnitude > 1e-4f;
                bool ctrlMoved = (c - s.lastCtrl).sqrMagnitude > 1e-8f;
                if (!ctrlMoved) s.stuckFrames++; else s.stuckFrames = 0;
                if (s.stuckFrames >= 10 && rawMoved)
                {
                    s.freezes++;
                    if (Time.unscaledTime > s.nextLog) { s.nextLog = Time.unscaledTime + 1f; Debug.Log($"[PortTest] hands: FREEZE {xrHand}: controller transform unchanged {s.stuckFrames} frames at {c}, raw device {raw}"); }
                }
                s.maxStuck = Mathf.Max(s.maxStuck, s.stuckFrames);
                // the physical hand (HandCollider): the visible free hand is posed to it while colliders are near
                // (HandAnimator.UpdateHand -> MakePoseMatchTransform); when it lags its target, say what is around it
                var hc = ih != null ? ih.GetComponentInChildren<HandCollider>(true) : null;
                if (hc == null && ih != null) hc = Array.Find(FindObjectsByType<HandCollider>(FindObjectsSortMode.None), x => x.hand == xrHand);
                if (hc != null)
                {
                    var tgt = (Vector3)(typeof(HandCollider).GetField("globalTargetPosition", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public)?.GetValue(hc) ?? hc.transform.position);
                    float lag = (hc.transform.position - tgt).magnitude;
                    s.maxColliderLag = Mathf.Max(s.maxColliderLag, lag);
                    if (lag > 0.05f && Time.unscaledTime > s.nextColLog)
                    {
                        s.nextColLog = Time.unscaledTime + 1f;
                        var maskObj = typeof(HandCollider).GetField("collisionMask", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public)?.GetValue(hc);
                        int mask = maskObj is LayerMask lm ? lm.value : -1;
                        var near = Physics.OverlapSphere(hc.transform.position, 0.2f, mask, QueryTriggerInteraction.Ignore);
                        string list = string.Join(", ", Array.ConvertAll(near.Length > 8 ? near[..8] : near, c => $"{c.name}[{LayerMask.LayerToName(c.gameObject.layer)}]{(c.attachedRigidbody != null ? " rb " + c.attachedRigidbody.name : "")}"));
                        var rb = hc.GetComponent<Rigidbody>();
                        Debug.Log($"[PortTest] hands: STUCK {xrHand}: physical hand {lag:F2} m from its target (holding {(ih.HoldingInteractable != null ? ih.HoldingInteractable.name : "nothing")}, collidersInRadius {hc.collidersInRadius}, rb vel {(rb != null ? rb.linearVelocity.magnitude : -1f):F2} m/s, detect {(rb != null && rb.detectCollisions)}, layer {LayerMask.LayerToName(hc.gameObject.layer)}); mask {mask:X}; near: {list}");
                    }
                }
                if (ih != null)
                {
                    float gap = (ih.transform.position - ctrl.position).magnitude;
                    s.maxHandGap = Mathf.Max(s.maxHandGap, gap);
                    if (gap > 0.1f)
                    {
                        s.drifts++;
                        if (Time.unscaledTime > s.nextLog) { s.nextLog = Time.unscaledTime + 1f; Debug.Log($"[PortTest] hands: DRIFT {xrHand}: hand {gap:F2} m from its controller (holding {(ih.HoldingInteractable != null ? ih.HoldingInteractable.name : "nothing")}); controller local {c} raw {raw}"); }
                    }
                }
                s.lastRaw = raw; s.lastCtrl = c;
            }
            if (Time.unscaledTime > nextSummary)
            {
                nextSummary = Time.unscaledTime + 5f;
                for (int h = 0; h < 2; h++)
                {
                    // OpenXR grip vs aim (pointer) pose of this controller, in the grip's frame: the Quest build's
                    // MetaPlatform uses the OVR controller pose; PCVRPlatform needs the matching transform
                    var d = InputDevices.GetDeviceAtXRNode(h == 0 ? XRNode.LeftHand : XRNode.RightHand);
                    if (d.TryGetFeatureValue(CommonUsages.deviceRotation, out Quaternion gr) && d.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 gp)
                        && d.TryGetFeatureValue(new InputFeatureUsage<Quaternion>("PointerRotation"), out Quaternion ar) && d.TryGetFeatureValue(new InputFeatureUsage<Vector3>("PointerPosition"), out Vector3 ap))
                    {
                        var rel = Quaternion.Inverse(gr) * ar; var off = Quaternion.Inverse(gr) * (ap - gp);
                        Debug.Log($"[PortTest] hands: {(h == 0 ? "Left" : "Right")} aim vs grip: rotation euler {rel.eulerAngles} ({rel.x:F4}, {rel.y:F4}, {rel.z:F4}, {rel.w:F4}), offset {off.x:F4}, {off.y:F4}, {off.z:F4} m; device '{d.name}'");
                    }
                    var s = st[h];
                    Debug.Log($"[PortTest] hands: {(h == 0 ? "Left" : "Right")} summary: freezes {s.freezes}, drifts {s.drifts}, raw lost {s.rawLost} frames, longest unchanged {s.maxStuck} frames, max hand-controller gap {s.maxHandGap:F2} m, max physical-hand lag {s.maxColliderLag:F2} m");
                    s.maxHandGap = 0f; s.maxStuck = 0; s.maxColliderLag = 0f;
                }
            }
        }
    }
}
