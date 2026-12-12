using System;
using System.Collections;
using System.Globalization;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // Drives the game's own input without a headset, to check locomotion end to end (input mapping -> LocomotionController
    // -> RaycastCharacterController). With no XR devices Input.Update never overwrites its *_raw controller fields, so
    // values set here go through the game's MapInput like a real stick would.
    //   -porttest-walk <seconds>   after the level loads: log the player, push the left stick forward for <seconds>,
    //                              release, snap-turn right once, log the movement
    public sealed class PlayerAutopilot : MonoBehaviour
    {
        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var s = Arg("-porttest-walk");
            if (s == null || !float.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out var secs)) return;
            var go = new GameObject("PortTest.PlayerAutopilot");
            DontDestroyOnLoad(go);
            go.AddComponent<PlayerAutopilot>().walkSeconds = secs;
        }

        float walkSeconds;

        static string V(Vector3 v) => $"({v.x:F2}, {v.y:F2}, {v.z:F2})";

        // the character controller's state, read by name (fields/properties of the recovered classes)
        static string State(RaycastCharacterController cc, Transform body)
        {
            string F(object o, string n)
            {
                if (o == null) return "-";
                const System.Reflection.BindingFlags B = System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance;
                for (var t = o.GetType(); t != null; t = t.BaseType)
                {
                    var f = t.GetField(n, B); if (f != null) return Fmt(f.GetValue(o));
                    var p = t.GetProperty(n, B); if (p != null) { try { return Fmt(p.GetValue(o)); } catch (Exception e) { return "!" + e.GetType().Name; } }
                }
                return "?";
            }
            string Fmt(object v) => v is Vector3 x ? V(x) : v is float f ? f.ToString("F2") : v?.ToString() ?? "null";
            var motor = cc == null ? null : cc.GetComponent<KinematicCharacterController.KinematicCharacterMotor>();
            // the main grounding ray as RaycastCharacterController.RaycastGrounding casts it: from the capsule's bottom
            // hemisphere center straight down, CollidableLayers, triggers ignored - what does it hit?
            string ray = "-";
            if (motor != null && motor.Capsule != null)
            {
                var cap = motor.Capsule;
                float h = Mathf.Max(cap.height, cap.radius * 2f), off = h * 0.5f - cap.radius;
                var start = cc.transform.TransformPoint(cap.center - Vector3.up * off);
                var hits = Physics.RaycastAll(start, -cc.transform.up, (cap.center.y - off) + 0.5f, motor.CollidableLayers, QueryTriggerInteraction.Ignore);
                System.Array.Sort(hits, (a, b) => a.distance.CompareTo(b.distance));
                ray = hits.Length == 0 ? "no hit" : string.Join(" | ", System.Linq.Enumerable.Take(System.Linq.Enumerable.Select(hits, x =>
                    $"{x.collider.name}[{LayerMask.LayerToName(x.collider.gameObject.layer)}{(x.collider.transform.IsChildOf(cc.transform.root) ? ",PLAYER" : "")}{(x.rigidbody != null ? ",rb" : "")}] d{x.distance:F2}"), 3));
                ray = $"capsule c{V(cap.center)} r{cap.radius:F2} h{cap.height:F2}; ray from {V(start)}: {ray}";
            }
            return $"groundH {F(cc, "raysGroundHeight")} mainRay {F(cc, "mainRayGrounded")} leaning {F(cc, "leaning")} [{ray}] " +
                   $"pos {V(body.position)} vel {F(motor, "BaseVelocity")} raysGrounded {F(cc, "raysGrounded")} jumping {F(cc, "IsJumping")} " +
                   $"climbing {F(cc, "isClimbing")} noGravity {F(cc, "DisableGravity")} noGrounding {F(cc, "DisableGrounding")} " +
                   $"stable {(motor != null ? motor.GroundingStatus.IsStableOnGround.ToString() : "-")} foundGround {(motor != null ? motor.GroundingStatus.FoundAnyGround.ToString() : "-")} head {F(cc, "LocalHeadPos")}";
        }

        IEnumerator Start()
        {
            // wait for the level's player (the boot scene has none)
            Player player = null;
            float t0 = Time.realtimeSinceStartup;
            while ((player = FindFirstObjectByType<Player>()) == null || Singleton<Footlong.Input>.I == null)
            {
                if (Time.realtimeSinceStartup - t0 > 240f) { Debug.Log("[PortTest] walk: no Player/Input within 240 s"); yield break; }
                yield return null;
            }
            DesktopRig.Apply(player);
            for (int i = 0; i < 120; i++) yield return null;   // settle (fade-in, freeze after the transition)
            var input = Singleton<Footlong.Input>.I;
            var cc = FindFirstObjectByType<RaycastCharacterController>();
            var loco = FindFirstObjectByType<LocomotionController>();
            Transform body = cc != null ? cc.transform : player.transform;
            Debug.Log($"[PortTest] walk: player '{player.name}', controller {(cc != null ? cc.name : "none")}, locomotion {(loco != null ? loco.name : "none")}, start {V(body.position)}, rot {body.eulerAngles.y:F0}");
            // idle first: does the player drift on its own?
            for (float ti = 0f; ti < 2f; ti += Time.deltaTime)
            {
                if (Mathf.Repeat(ti, 0.5f) < Time.deltaTime) Debug.Log("[PortTest] walk: idle " + State(cc, body));
                yield return null;
            }
            var start = body.position;
            float yaw0 = body.eulerAngles.y;
            float t = 0f;
            while (t < walkSeconds)
            {
                input.leftStick_raw = new Vector2(0f, 1f);
                t += Time.deltaTime;
                if (Mathf.Repeat(t, 0.5f) < Time.deltaTime) Debug.Log($"[PortTest] walk: t={t:F1}s stick {input.leftStick} " + State(cc, body));
                yield return null;
            }
            input.leftStick_raw = Vector2.zero;
            for (int i = 0; i < 10; i++) yield return null;
            var moved = body.position - start;
            Debug.Log($"[PortTest] walk: after {walkSeconds:F1}s stick-forward moved {V(moved)} ({new Vector2(moved.x, moved.z).magnitude:F2} m horizontal)");
            // one snap turn (right stick right, then center)
            input.rightStick_raw = new Vector2(1f, 0f);
            for (int i = 0; i < 5; i++) yield return null;
            input.rightStick_raw = Vector2.zero;
            for (int i = 0; i < 10; i++) yield return null;
            Debug.Log($"[PortTest] walk: snap turn yaw {yaw0:F0} -> {body.eulerAngles.y:F0}");
        }
    }
}
