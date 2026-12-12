using System;
using System.Collections;
using System.Globalization;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Platforms;
using UnityEngine;

namespace PortTest
{
    // Picks up and fires a gun with the game's own interaction code, without a headset:
    //   -porttest-gun    after the level loads: list the firearms, put the right controller (PCVRPlatform's test hook,
    //                    REPAIRS #074) on the nearest gun's grab point, squeeze grip, check the hand holds it, pull the
    //                    trigger 3 times, count EventTracker Shoot events; every tracked game event is logged.
    public sealed class GunAutopilot : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-gun") < 0) return;
            var go = new GameObject("PortTest.GunAutopilot");
            DontDestroyOnLoad(go);
            go.AddComponent<GunAutopilot>();
        }

        static string V(Vector3 v) => $"({v.x:F2}, {v.y:F2}, {v.z:F2})";
        int shots, events;
        bool following;

        IEnumerator Start()
        {
            Player player = null;
            float t0 = Time.realtimeSinceStartup;
            while ((player = FindFirstObjectByType<Player>()) == null || Singleton<Footlong.Input>.I == null || Singleton<EventTracker>.I == null)
            {
                if (Time.realtimeSinceStartup - t0 > 240f) { Debug.Log("[PortTest] gun: no Player/Input/EventTracker within 240 s"); yield break; }
                yield return null;
            }
            DesktopRig.Apply(player);
            for (int i = 0; i < 150; i++) yield return null;
            var input = Singleton<Footlong.Input>.I;
            Singleton<EventTracker>.I.OnEventTracked.AddListener((type, src, data) =>
            {
                events++;
                if (type == EventTracker.EventType.Shoot) shots++;
                if (events <= 60) Debug.Log($"[PortTest] gun: event {type} from {(src as UnityEngine.Object != null ? ((UnityEngine.Object)src).name : src?.GetType().Name)}");
            });

            var guns = FindObjectsByType<FirearmBase>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            Debug.Log($"[PortTest] gun: {guns.Length} firearm(s) in the scene");
            foreach (var g in guns.Take(20))
                Debug.Log($"[PortTest] gun:   {g.name} ({g.GetType().Name}) at {V(g.transform.position)}, loaded {SafeLoaded(g)}");
            var head = Camera.main != null ? Camera.main.transform : player.transform;
            var gun = guns.OrderBy(g => (g.transform.position - head.position).sqrMagnitude).FirstOrDefault();
            if (gun == null)
            {
                // spawn a loaded M1911A1 in front of the player, as the game's ItemConfigSpawner does
                gun = SpawnLoaded(head);
                for (int i = 0; i < 30; i++) yield return null;
            }
            if (gun == null) { Debug.Log("[PortTest] gun: nothing to pick up"); yield break; }
            if (UnityEngine.XR.XRSettings.isDeviceActive)
            {
                // in the headset: the gun is spawned for the player; no scripted hands or input
                Debug.Log("[PortTest] gun: headset active - spawned only, the player takes it from here");
                yield break;
            }

            var interactable = gun.GetComponentInParent<Interactable>();
            Transform grip = null;
            if (interactable != null && interactable.GrabPoints != null && interactable.GrabPoints.Count > 0) grip = interactable.GrabPoints[0].transform;
            if (grip == null) grip = gun.transform;
            var hands = FindObjectsByType<InteractionHand>(FindObjectsSortMode.None);
            var allHands = FindObjectsByType<InteractionHand>(FindObjectsInactive.Include, FindObjectsSortMode.None);
            Debug.Log("[PortTest] gun: interaction hands: " + string.Join(", ", allHands.Select(h => $"{h.name} xrHand={h.xrHand} active={h.isActiveAndEnabled}")));
            var hand = hands.FirstOrDefault(h => h.xrHand == Footlong.Input.XRHand.Right)
                       ?? allHands.FirstOrDefault(h => h.xrHand == Footlong.Input.XRHand.Right)
                       ?? allHands.FirstOrDefault(h => h.name.IndexOf("Right", StringComparison.OrdinalIgnoreCase) >= 0);
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            var rightController = driver == null ? null : (Transform)typeof(HandTrackingDriver).GetField("rightController", BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(driver);
            Debug.Log($"[PortTest] gun: target {gun.name}, interactable {(interactable != null ? interactable.name : "none")}, grab point {grip.name} at {V(grip.position)}; right hand {(hand != null ? hand.name : "none")}, controller {(rightController != null ? rightController.name : "none")}");
            if (hand == null || rightController == null) yield break;

            // keep the right controller on the grab point every frame (pose in the controller's parent space; the
            // gun may still be settling), correcting for the hand's offset from the controller
            if (PCVRPlatform.ControllerPoseOverride == null)
                PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var p) ? p : (Pose?)null;
            var parent = rightController.parent;
            Vector3 handOffset = Vector3.zero;
            following = true;
            IEnumerator Follow(int frames)
            {
                for (int i = 0; i < frames; i++)
                {
                    if (hand.IsHoldingSomething) break;
                    handOffset = hand.transform.position - rightController.position;
                    var target = grip.position - handOffset;
                    DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                        parent != null ? parent.InverseTransformPoint(target) : target,
                        parent != null ? Quaternion.Inverse(parent.rotation) * grip.rotation : grip.rotation);
                    yield return null;
                }
            }
            yield return Follow(90);
            Debug.Log($"[PortTest] gun: controller at {V(rightController.position)}, hand at {V(hand.transform.position)}, grab point {V(grip.position)} (distance {(hand.transform.position - grip.position).magnitude:F2} m); hovering {(hand.HoveringInteractable != null ? hand.HoveringInteractable.name : "nothing")}, grab point {(hand.HoveringGrabPoint != null ? hand.HoveringGrabPoint.name : "none")}, hover radius {hand.HoverRadius:F2}, mask {hand.HoverMask.value:X}");

            input.rightGrip_raw = 1f;
            yield return Follow(45);
            Debug.Log($"[PortTest] gun: grip held -> holding {hand.IsHoldingSomething}, {(hand.HoldingInteractable != null ? hand.HoldingInteractable.name : "nothing")}; loaded {SafeLoaded(gun)}");

            LogHandPose(hand);
            var fcg = FindFcg(gun);
            Debug.Log($"[PortTest] gun: fire control {(fcg != null ? fcg.GetType().Name : "none")}, main grip held by {(gun.mainGrip != null && gun.mainGrip.MainHoldingHand != null ? gun.mainGrip.MainHoldingHand.name : "nobody")}, can pull trigger {gun.CanPullTrigger()}, axis {input.GetAxis1D(Footlong.Input.XRKeyCode.Trigger, Footlong.Input.XRHand.Right):F2}");
            for (int k = 0; k < 3; k++)
            {
                input.rightTrigger_raw = 1f;
                float maxBolt = 0f;
                var bolt0 = Get(gun, "bolts")?.GetType().GetProperty("Item")?.GetValue(Get(gun, "bolts"), new object[] { 0 });
                for (int i = 0; i < 24; i++)
                {
                    if (bolt0 != null) maxBolt = Mathf.Max(maxBolt, Convert.ToSingle(Get(bolt0, "posNrm")));
                    if (i == 23) Debug.Log($"[PortTest] gun:   pull {k + 1}: slide traveled up to {maxBolt:F2} (1 = fully back)");
                    if (i >= 12) { yield return null; continue; }
                    if (k == 0 && (i == 1 || i == 6 || i == 11))
                        Debug.Log($"[PortTest] gun:   pull frame {i}: axis {input.GetAxis1D(Footlong.Input.XRKeyCode.Trigger, Footlong.Input.XRHand.Right):F2} {Dump(fcg)}");
                    if (k == 0 && i == 11 && fcg != null)
                    {
                        Debug.Log($"[PortTest] gun:   firearm {gun.GetType().Name} enabled {gun.enabled} active {gun.isActiveAndEnabled}, frame {Time.frameCount}, timescale field {Get(gun, "timescale")}, bolts {Get(gun, "bolts")}, fcg same as firearm's {ReferenceEquals(Get(gun, "fireControlGroup"), fcg)}");
                        try
                        {
                            fcg.GetType().GetMethod("UpdateInput").Invoke(fcg, new object[] { 0.014f });
                            Debug.Log($"[PortTest] gun:   UpdateInput called directly -> targetTriggerPos {Get(fcg, "targetTriggerPos")}");
                        }
                        catch (Exception e) { Debug.Log("[PortTest] gun:   UpdateInput threw " + (e.InnerException ?? e)); }
                    }
                    yield return null;
                }
                input.rightTrigger_raw = 0f;
                for (int i = 0; i < 12; i++) yield return null;
                Debug.Log($"[PortTest] gun:   after pull {k + 1}: shots {shots}, loaded {SafeLoaded(gun)}, bolt posNrm {Get(Get(gun, "bolts")?.GetType().GetProperty("Item")?.GetValue(Get(gun, "bolts"), new object[] { 0 }), "posNrm")} {Dump(fcg)}");
                if (k == 0 && shots == 0 && fcg != null)
                {
                    // the thumb safety may be on: move selector 0 to its other end (a player flips the lever)
                    var sels = fcg.GetType().GetField("selectors", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.GetValue(fcg);
                    var sel0 = (sels?.GetType().GetProperty("Selectors")?.GetValue(sels) as Array)?.GetValue(0);
                    if (sel0 != null)
                    {
                        float cur = Convert.ToSingle(Get(sel0, "posNrm"));
                        float to = cur >= 0.5f ? 0f : 1f;
                        try { sel0.GetType().GetMethod("SetPositionDirect")?.Invoke(sel0, new object[] { to }); } catch (Exception e) { Debug.Log("[PortTest] gun:   selector move threw " + (e.InnerException ?? e)); }
                        Debug.Log($"[PortTest] gun:   no shot - selector 0 moved {cur} -> {to} (now {Get(sel0, "posNrm")})");
                    }
                }
                if (k == 0)
                {
                    var bolts = Get(gun, "bolts");
                    var bolt = bolts?.GetType().GetProperty("Item")?.GetValue(bolts, new object[] { 0 });
                    Debug.Log($"[PortTest] gun:   bolt {bolt?.GetType().Name}: {DumpPlain(bolt)}");
                    foreach (var n in new[] { "searDisconnector", "sear", "trigger", "hammer", "disconnector" })
                        Debug.Log($"[PortTest] gun:   {n}: {DumpPlain(Get(fcg, n))}");
                }
            }
            Debug.Log($"[PortTest] gun: after 3 trigger pulls: {shots} Shoot event(s), {events} tracked events; still holding {hand.IsHoldingSomething}");
            input.rightGrip_raw = 0f;
        }

        static Footlong.Content.ItemDef FindItem(string name)
        {
            foreach (var d in Footlong.Content.ContentLoadManager.GetAssetsOfType<Footlong.Content.ItemDef>())
                if (d != null && d.name == name) return d;
            return null;
        }

        static FirearmBase SpawnLoaded(Transform head)
        {
            try
            {
                var gunDef = FindItem("M1911A1"); var magDef = FindItem("M1911A1_7rd_Magazine"); var roundDef = FindItem("Round_45ACP_FMJ_M1911");
                Debug.Log($"[PortTest] gun: item defs gun {(gunDef != null)}, magazine {(magDef != null)}, round {(roundDef != null)}");
                if (gunDef == null) return null;
                var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
                if (fwd.sqrMagnitude < 0.01f) fwd = Vector3.forward;
                var pos = head.position + fwd * 0.45f + Vector3.down * 0.35f;
                var go = Items.SpawnItem(gunDef, pos, Quaternion.LookRotation(fwd));
                var gun = go != null ? go.GetComponentInChildren<FirearmBase>() : null;
                Debug.Log($"[PortTest] gun: spawned {(go != null ? go.name : "null")} at {V(pos)}, firearm {(gun != null ? gun.GetType().Name : "none")}");
                if (gun == null) return null;
                // hold it in place until grabbed (it would fall to the floor)
                foreach (var rb in go.GetComponentsInChildren<Rigidbody>()) rb.isKinematic = true;
                if (magDef != null && roundDef != null)
                {
                    var mag = Items.SpawnItem(magDef, pos, Quaternion.identity).GetComponent<Magazine>();
                    mag.LoadWithRound(roundDef);
                    var well = gun.GetMagazineWell(0);
                    bool inserted = well != null && well.TryInsertMagazine(mag, 1f, skipAudio: true);
                    Debug.Log($"[PortTest] gun: magazine loaded, inserted {inserted}");
                }
                if (roundDef != null) gun.LoadAllChambers(new RoundData(roundDef));
                Debug.Log($"[PortTest] gun: chambered, loaded {SafeLoaded(gun)}");
                return gun;
            }
            catch (Exception e)
            {
                Debug.Log("[PortTest] gun: spawn failed: " + e);
                return null;
            }
        }

        // the right hand's posing: bound glove, grab point, and how far the grab pose / the glove's bones are from the
        // open (default) pose - 0 deg everywhere = the fingers never move
        static void LogHandPose(InteractionHand hand)
        {
            try
            {
                var anim = hand.animator;
                var gloves = anim != null ? anim.WearingGloves : null;
                var grabPose = Get(anim, "grabPose") as HandPose;
                var free = HandPose.Default(hand.xrHand);
                float poseDiff = 0f, boneDiff = 0f; int bones = 0;
                if (grabPose != null && grabPose.boneRotations != null)
                    for (int i = 0; i < grabPose.boneRotations.Length && i < free.boneRotations.Length; i++)
                        poseDiff += Quaternion.Angle(grabPose.boneRotations[i], free.boneRotations[i]);
                if (gloves != null)
                    for (int i = 2; i < 26; i++)
                    {
                        var m = gloves.GetType().GetMethod("GetBone");
                        var t = m?.Invoke(gloves, new object[] { hand.xrHand, i }) as Transform;
                        if (t == null) continue;
                        boneDiff += Quaternion.Angle(t.localRotation, free.boneRotations[i]); bones++;
                    }
                Debug.Log($"[PortTest] gun: hand pose: gloves {(gloves != null ? gloves.name : "NONE")}, grab point {(anim != null && anim.GrabbingPoint != null ? anim.GrabbingPoint.name : "none")}, grab pose differs from open hand by {poseDiff:F0} deg (sum over bones), glove bones by {boneDiff:F0} deg over {bones} bones");
            }
            catch (Exception e) { Debug.Log("[PortTest] gun: hand pose check threw " + e); }
        }

        static object Get(object o, string name)
        {
            for (var t = o?.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly);
                if (f != null) return f.GetValue(o);
            }
            return "?";
        }

        // float / bool / enum / Vector2 fields of an object (one level)
        static string DumpPlain(object o)
        {
            if (o == null || o is string) return "null";
            var sb = new System.Text.StringBuilder();
            for (var t = o.GetType(); t != null && t != typeof(object); t = t.BaseType)
                foreach (var f in t.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly))
                {
                    object v; try { v = f.GetValue(o); } catch { continue; }
                    if (v is float fl) sb.Append($" {f.Name}={fl:F3}");
                    else if (v is bool b) sb.Append($" {f.Name}={(b ? 1 : 0)}");
                    else if (v is Enum || v is int) sb.Append($" {f.Name}={v}");
                    else if (v is Vector2 v2) sb.Append($" {f.Name}=({v2.x:F2},{v2.y:F2})");
                }
            return sb.ToString();
        }

        static object FindFcg(FirearmBase gun)
        {
            foreach (var c in gun.GetComponentsInChildren<Component>(true))
            {
                if (c == null) continue;
                for (var t = c.GetType(); t != null && t != typeof(MonoBehaviour); t = t.BaseType)
                    foreach (var f in t.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly))
                        if (f.FieldType.Name == "FireControlGroup") { var v = f.GetValue(c); if (v != null) return v; }
            }
            return null;
        }

        // float / bool / enum fields of the fire control group, and PosNrm of its component members
        static string Dump(object o)
        {
            if (o == null) return "";
            var sb = new System.Text.StringBuilder();
            foreach (var f in o.GetType().GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic))
            {
                object v; try { v = f.GetValue(o); } catch { continue; }
                if (v is float fl) sb.Append($" {f.Name}={fl:F2}");
                else if (v is bool b) sb.Append($" {f.Name}={(b ? 1 : 0)}");
                else if (v is Enum) sb.Append($" {f.Name}={v}");
                else if (v != null && !(v is UnityEngine.Object))
                {
                    var p = v.GetType().GetProperty("PosNrm");
                    if (p != null) { try { sb.Append($" {f.Name}.PosNrm={(float)p.GetValue(v):F2}"); } catch { } }
                    if (v.GetType().GetProperty("Selectors")?.GetValue(v) is Array sel)
                        for (int k = 0; k < sel.Length; k++)
                        {
                            var e = sel.GetValue(k);
                            sb.Append($" selector[{k}].posNrm={Get(e, "posNrm")}");
                        }
                }
            }
            return sb.ToString();
        }

        static string SafeLoaded(FirearmBase g)
        {
            try { return g.IsLoaded().ToString(); } catch (Exception e) { return "? (" + e.GetType().Name + ")"; }
        }
    }
}
