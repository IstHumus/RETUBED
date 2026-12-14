using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Platforms;
using UnityEngine;

namespace PortTest
{
    // -porttest-scopezoom [item,item,...] (desktop): the zoom of every variable scope, turned by a hand as a player
    // does (port/REPAIRS.md #563: the zoom ring of the VRZ scopes did not turn on PC). Without a headset, in the Hub.
    // Every ItemDef whose name has "Scope" in it (or the listed ones) is spawned with Items.SpawnItemAsync at the left
    // hand; the ones with a zoom mechanism are tested, the others are listed as fixed:
    //   ScopeMagnificationWheel (the zoom ring: Scope_VRZ_1_6x24mm, Scope_VRZ_6_36x56mm)
    //     the left hand holds the scope (ForceGrab of its main grab point, grip held); the right controller is put on
    //     the ring's grab point and grips (the game's own hover and grab; ForceGrab of that grab point only if the hand
    //     took something else, logged); then the right controller is turned rigidly about the ring's axis through the
    //     ring's center, 1 degree a frame, as a wrist turns a ring. Checked: the zoom starts at the curve's low end; the
    //     ring follows the hand (40 degrees of turn move it); it reaches the high end (posNrm 1, the ring turned by its
    //     full rotation, Scope.Magnification = the curve's end, e.g. 6x / 36x); 4 degrees back leave it there (the
    //     game's 5 degree deadzone, as on Quest); halfway back the zoom is the curve's value there; it returns to the
    //     low end (posNrm 0, the ring at its start, the curve's start, e.g. 1x / 6x).
    //   ScopeRotatingPrismLever (the throw lever: Scope_GhostDR_1_4x)
    //     the same hands; the right controller turns about the lever's axis by its throw: the setting changes while
    //     held, stays after the hand lets go (the lever snaps to the nearest setting), and the throw back restores it.
    // Logs "[PortTest] scopezoom: <check>: PASS|FAIL ...", "[PortTest] scopezoom: SUMMARY <item>: ..." per scope, and
    // "[PortTest] scopezoom: N passed, M failed".
    public sealed class ScopeZoomProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-scopezoom") < 0) return;
            var go = new GameObject("PortTest.ScopeZoomProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<ScopeZoomProbe>();
        }

        const BindingFlags F = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        int passed, failed;

        static void Log(string s) => Debug.Log("[PortTest] scopezoom: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length && !a[i + 1].StartsWith("-") ? a[i + 1] : null;
        }

        static object Field(object o, string name)
        {
            for (var t = o.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, F);
                if (f != null) return f.GetValue(o);
            }
            throw new MissingFieldException(o.GetType().Name, name);
        }

        static IEnumerator Frames(int n) { for (int i = 0; i < n; i++) yield return null; }

        Footlong.Input input;
        InteractionHand left, right;
        Transform rightCtrl;

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            Player player = null;
            while (Time.realtimeSinceStartup - t0 < 120f)
            {
                player = Singleton<Player>.I;
                input = Singleton<Footlong.Input>.I;
                right = player != null ? player.GetInteractionHand(Footlong.Input.XRHand.Right) : null;
                left = player != null ? player.GetInteractionHand(Footlong.Input.XRHand.Left) : null;
                if (right != null && left != null && input != null && right.animator != null && right.animator.WearingGloves != null) break;
                yield return null;
            }
            if (player == null || right == null || left == null || input == null)
            {
                Check("setup: player, hands, and input", false, $"player {player != null}, right {right != null}, left {left != null}, input {input != null} within 120 s");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            if (UnityEngine.XR.XRSettings.isDeviceActive)
            {
                Check("setup: no headset", false, "an XR device is active: this probe drives the hands itself");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            DesktopRig.Apply(player);
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            rightCtrl = driver == null ? null : typeof(HandTrackingDriver).GetField("rightController", F)?.GetValue(driver) as Transform;
            if (rightCtrl == null)
            {
                Check("setup: right controller (HandTrackingDriver.rightController)", false, "not found");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            yield return Frames(120);

            string list = Arg("-porttest-scopezoom");
            var wanted = list?.Split(',').Select(x => x.Trim()).Where(x => x.Length > 0).ToList();
            var defs = new List<Footlong.Content.ItemDef>();
            foreach (var d in Footlong.Content.ContentLoadManager.GetAssetsOfType<Footlong.Content.ItemDef>())
            {
                if (d == null) continue;
                bool take = wanted != null ? wanted.Any(w => string.Equals(w, d.name, StringComparison.OrdinalIgnoreCase))
                                           : d.name.IndexOf("Scope", StringComparison.OrdinalIgnoreCase) >= 0;
                if (take && !defs.Contains(d)) defs.Add(d);
            }
            defs.Sort((a, b) => string.CompareOrdinal(a.name, b.name));
            Log($"{defs.Count} item(s) to look at: {string.Join(", ", defs.Select(d => d.name))}");

            int rings = 0, levers = 0;
            var fixedOnes = new List<string>();
            foreach (var def in defs)
            {
                GameObject go = null;
                var at = left.transform.position;
                var run = Items.SpawnItemAsync(def, at, left.transform.rotation);
                t0 = Time.realtimeSinceStartup;
                while (!run.GetAwaiter().IsCompleted && Time.realtimeSinceStartup - t0 < 60f) yield return null;
                if (!run.GetAwaiter().IsCompleted) { Check($"{def.name}: spawned", false, "SpawnItemAsync not done within 60 s"); continue; }
                try { go = run.GetAwaiter().GetResult(); }
                catch (Exception e) { Check($"{def.name}: spawned", false, $"SpawnItemAsync threw {e.GetType().Name}: {e.Message}"); continue; }
                if (go == null) { Check($"{def.name}: spawned", false, "SpawnItemAsync returned null"); continue; }
                yield return Frames(10);
                var wheels = go.GetComponentsInChildren<ScopeMagnificationWheel>(true);
                var prisms = go.GetComponentsInChildren<ScopeRotatingPrismLever>(true);
                if (wheels.Length == 0 && prisms.Length == 0)
                {
                    var sc = go.GetComponentInChildren<Scope>(true);
                    fixedOnes.Add(sc != null ? $"{def.name} ({sc.Magnification:0.##}x)" : $"{def.name} (no Scope)");
                    yield return Teardown(go);
                    continue;
                }
                foreach (var w in wheels) { rings++; yield return TestWheel(def.name, go, w); }
                foreach (var p in prisms) { levers++; yield return TestLever(def.name, go, p); }
                yield return Teardown(go);
            }
            Log($"fixed magnification: {(fixedOnes.Count > 0 ? string.Join(", ", fixedOnes) : "none")}");
            Check("content: variable scopes found", rings + levers > 0, $"{rings} zoom ring(s), {levers} throw lever(s) in {defs.Count} item(s)");
            Log($"{passed} passed, {failed} failed");
        }

        // ---- the hands

        IEnumerator HoldInLeft(GameObject go, Action<bool> result)
        {
            var main = go.GetComponentsInChildren<Interactable>(true).FirstOrDefault(i => i.throwable != null)
                       ?? go.GetComponentInChildren<Interactable>(true);
            if (main == null) { result(false); yield break; }
            var gp = main.GrabPoints != null && main.GrabPoints.Count > 0 ? main.GrabPoints[0] : null;
            input.leftGrip_raw = 1f;
            try { left.ForceGrab(main, gp, InteractionHand.GrabInput.Grip); }
            catch (Exception e) { Log($"left ForceGrab threw {e.GetType().Name}: {e.Message}"); }
            yield return Frames(30);
            result(left.HoldingInteractable == main);
        }

        void PutRightController(Vector3 worldPos, Quaternion worldRot)
        {
            var parent = rightCtrl.parent;
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                parent != null ? parent.InverseTransformPoint(worldPos) : worldPos,
                parent != null ? Quaternion.Inverse(parent.rotation) * worldRot : worldRot);
        }

        // the right hand on the grab point and grip down, as a player does; ForceGrab of that grab point only when the
        // game's own grab took something else (the scope's body is within reach too). "how" says which.
        IEnumerator GrabRight(GameObject go, GrabPoint gp, Action<string> how)
        {
            input.rightGrip_raw = 0f;
            yield return Frames(5);
            for (int i = 0; i < 90; i++)
            {
                var handOffset = right.transform.position - rightCtrl.position;
                PutRightController(gp.transform.position - handOffset, gp.transform.rotation);
                yield return null;
            }
            input.rightGrip_raw = 1f;
            for (int i = 0; i < 45 && gp.MainHoldingHand != right; i++)
            {
                var handOffset = right.transform.position - rightCtrl.position;
                if (!right.IsHoldingSomething) PutRightController(gp.transform.position - handOffset, gp.transform.rotation);
                yield return null;
            }
            if (gp.MainHoldingHand == right) { how("the hand's own grab"); yield break; }
            string took = right.HoldingInteractable != null ? right.HoldingInteractable.name : "nothing";
            var owner = go.GetComponentsInChildren<Interactable>(true).FirstOrDefault(i => i.HasGrabPoint(gp));
            if (owner == null) { how(null); yield break; }
            try { right.ForceGrab(owner, gp, InteractionHand.GrabInput.Grip); }
            catch (Exception e) { Log($"right ForceGrab threw {e.GetType().Name}: {e.Message}"); }
            yield return Frames(10);
            how(gp.MainHoldingHand == right ? $"ForceGrab (the hand's own grab took {took})" : null);
        }

        IEnumerator ReleaseRight()
        {
            input.rightGrip_raw = 0f;
            yield return Frames(10);
            if (right.IsHoldingSomething) { try { right.ForceDrop(); } catch { } yield return Frames(5); }
        }

        IEnumerator Teardown(GameObject go)
        {
            input.rightGrip_raw = 0f;
            input.leftGrip_raw = 0f;
            yield return Frames(10);
            try { if (right.IsHoldingSomething) right.ForceDrop(); } catch { }
            try { if (left.IsHoldingSomething) left.ForceDrop(); } catch { }
            yield return Frames(5);
            if (go != null) Destroy(go);
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(new Vector3(0.22f, 1.0f, 0.3f), Quaternion.identity);
            yield return Frames(30);
        }

        // turns the right controller rigidly about an axis through a pivot, both given in a frame that moves with the
        // scope (so a scope that shifts in the left hand does not change the turn); angle in degrees from the pose at
        // the grab
        sealed class Turn
        {
            public Func<Vector3> pivot;
            public Func<Quaternion> frame;
            public Vector3 axis;
            Vector3 offset0;
            Quaternion rot0;
            public float angle;

            public Turn(Func<Vector3> pivot, Func<Quaternion> frame, Vector3 axis, Transform ctrl)
            {
                this.pivot = pivot; this.frame = frame; this.axis = axis.normalized;
                var fr = Quaternion.Inverse(frame());
                offset0 = fr * (ctrl.position - pivot());
                rot0 = fr * ctrl.rotation;
            }

            public void Pose(out Vector3 pos, out Quaternion rot)
            {
                var r = Quaternion.AngleAxis(angle, axis);
                var fr = frame();
                pos = pivot() + fr * (r * offset0);
                rot = fr * (r * rot0);
            }
        }

        IEnumerator TurnTo(Turn t, float target, Func<bool> stop = null)
        {
            while (Mathf.Abs(target - t.angle) > 1e-3f)
            {
                t.angle = Mathf.MoveTowards(t.angle, target, 1f);
                t.Pose(out var p, out var r);
                PutRightController(p, r);
                yield return null;
                if (stop != null && stop()) break;
            }
            for (int i = 0; i < 3; i++)
            {
                t.Pose(out var p, out var r);
                PutRightController(p, r);
                yield return null;
            }
        }

        // ---- the zoom ring

        IEnumerator TestWheel(string name, GameObject go, ScopeMagnificationWheel wheel)
        {
            var wt = (Transform)Field(wheel, "wheelTransform");
            var axis = (Vector3)Field(wheel, "axis");
            float rotation = (float)Field(wheel, "rotation");
            var gps = (GrabPoint[])Field(wheel, "grabPoints");
            var curve = (AnimationCurve)Field(wheel, "magnificationCurve");
            var scope = (Scope)Field(wheel, "scope");
            var startRot = (Quaternion)Field(wheel, "startRot");
            Func<float> pos = () => (float)Field(wheel, "posNrm");
            Func<float> ring = () => Quaternion.Angle(startRot, wt.localRotation);
            Func<bool> ringMatches = () => Quaternion.Angle(startRot * Quaternion.Euler(axis * (pos() * rotation)), wt.localRotation) < 0.5f;
            float lo = curve.Evaluate(0f), hi = curve.Evaluate(1f);
            Func<float, float, bool> near = (a, b) => Mathf.Abs(a - b) <= 0.01f * Mathf.Max(1f, Mathf.Abs(b));
            string label = $"{name} zoom ring";
            if (wt == null || gps == null || gps.Length == 0 || gps[0] == null || scope == null || curve == null)
            {
                Check($"{label}: its parts", false, $"wheelTransform {wt != null}, grab points {gps?.Length ?? 0}, scope {scope != null}, curve {curve != null}");
                yield break;
            }
            Check($"{label}: starts at the low end", pos() == 0f && near(scope.Magnification, lo),
                $"posNrm {pos():F3}, zoom {scope.Magnification:F2}x, curve {lo:F2}x .. {hi:F2}x, ring rotation {rotation} deg about {axis}");

            bool held = false;
            yield return HoldInLeft(go, r => held = r);
            if (!held) { Check($"{label}: the left hand holds the scope", false, $"left holds {(left.HoldingInteractable != null ? left.HoldingInteractable.name : "nothing")}"); yield break; }
            string how = null;
            yield return GrabRight(go, gps[0], h => how = h);
            Check($"{label}: grabbed by the right hand", how != null, how ?? $"the right hand holds {(right.HoldingInteractable != null ? right.HoldingInteractable.name : "nothing")}");
            if (how == null) yield break;

            var frame = wt.parent != null ? wt.parent : wt;
            var turn = new Turn(() => wt.position, () => frame.rotation, axis, rightCtrl);
            // which way zooms in: posNrm starts at 0, so only that way moves it
            float dir = 1f;
            yield return TurnTo(turn, 40f);
            if (pos() < 0.05f)
            {
                yield return TurnTo(turn, 0f);
                dir = -1f;
                yield return TurnTo(turn, -40f);
            }
            float p40 = pos();
            Check($"{label}: the ring follows the hand's turn", p40 > 0.05f,
                $"after 40 deg of turn ({(dir > 0 ? "+" : "-")} about the axis): posNrm {p40:F3}, ring {ring():F1} deg, zoom {scope.Magnification:F2}x");

            yield return TurnTo(turn, dir * 360f, () => pos() >= 0.9999f);
            float aEnd = Mathf.Abs(turn.angle);
            float pEnd = pos(), mEnd = scope.Magnification, rEnd = ring();
            bool rEndOk = ringMatches();
            Check($"{label}: turns to the high end", pEnd >= 0.9999f && near(mEnd, hi) && Mathf.Abs(rEnd - Mathf.Abs(rotation)) < 1f && rEndOk,
                $"hand turned {aEnd:F0} deg: posNrm {pEnd:F3}, ring {rEnd:F1} deg (full rotation {Mathf.Abs(rotation)}), zoom {mEnd:F2}x (curve end {hi:F2}x)");

            yield return TurnTo(turn, dir * (aEnd - 4f));
            float pDz = pos();
            Check($"{label}: 4 deg back stay in the deadzone", pDz >= 0.9999f, $"posNrm {pDz:F4} after turning back 4 deg (the game's 5 deg deadzone of the ring)");

            yield return TurnTo(turn, -dir * 360f, () => pos() <= 0.5f);
            float pMid = pos(), mMid = scope.Magnification;
            Check($"{label}: halfway the zoom follows the curve", pMid > 0.3f && pMid <= 0.5f && near(mMid, curve.Evaluate(pMid)) && ringMatches(),
                $"posNrm {pMid:F3}, zoom {mMid:F2}x, curve there {curve.Evaluate(pMid):F2}x, ring {ring():F1} deg");

            yield return TurnTo(turn, -dir * 360f, () => pos() <= 0.0001f);
            float pLo = pos(), mLo = scope.Magnification, rLo = ring();
            Check($"{label}: turns back to the low end", pLo <= 0.0001f && near(mLo, lo) && rLo < 1f,
                $"hand at {turn.angle:F0} deg: posNrm {pLo:F4}, ring {rLo:F1} deg, zoom {mLo:F2}x (curve start {lo:F2}x)");
            Log($"SUMMARY {name}: zoom ring {(how.StartsWith("ForceGrab") ? "force-grabbed" : "grabbed")}, {aEnd:F0} deg of hand turn to the end, ring {rEnd:F1} deg, zoom {lo:F2}x -> {mEnd:F2}x -> {mLo:F2}x");
            yield return ReleaseRight();
        }

        // ---- the throw lever

        IEnumerator TestLever(string name, GameObject go, ScopeRotatingPrismLever lever)
        {
            var scope = (Scope)Field(lever, "scope");
            var mags = ((Array)Field(lever, "magnifications")).Cast<object>().Select(m => (float)Field(m, "magnification")).ToArray();
            var lgps = ((Array)Field(lever, "leverGrabPoints")).Cast<object>().ToArray();
            float axisRotation = (float)Field(lever, "axisRotation");
            var axisVector = (Vector3)Field(lever, "axisVector");
            var axisPoint = (LocalPoint)Field(lever, "axisPoint");
            Func<float> pos = () => (float)Field(lever, "posNrm");
            string label = $"{name} throw lever";
            if (scope == null || mags.Length < 2 || lgps.Length == 0 || axisPoint == null || !(Field(lgps[0], "grabPoint") is GrabPoint gp) || gp == null)
            {
                Check($"{label}: its parts", false, $"scope {scope != null}, settings {mags.Length}, grab points {lgps.Length}, axis point {axisPoint != null}");
                yield break;
            }
            float first = mags[0], last = mags[mags.Length - 1];
            Check($"{label}: starts at the first setting", pos() == 0f && Mathf.Approximately(scope.Magnification, first),
                $"posNrm {pos():F3}, zoom {scope.Magnification:F2}x, settings {string.Join(" / ", mags.Select(m => m + "x"))}, throw {axisRotation} deg about {axisVector}");

            bool held = false;
            yield return HoldInLeft(go, r => held = r);
            if (!held) { Check($"{label}: the left hand holds the scope", false, $"left holds {(left.HoldingInteractable != null ? left.HoldingInteractable.name : "nothing")}"); yield break; }
            string how = null;
            yield return GrabRight(go, gp, h => how = h);
            Check($"{label}: grabbed by the right hand", how != null, how ?? $"the right hand holds {(right.HoldingInteractable != null ? right.HoldingInteractable.name : "nothing")}");
            if (how == null) yield break;

            var lt = lever.transform;
            var turn = new Turn(() => axisPoint.WorldPosition(lt), () => axisPoint.WorldRotation(lt), axisVector, rightCtrl);
            float full = Mathf.Abs(axisRotation);
            float dir = 1f;
            yield return TurnTo(turn, 0.3f * full);
            if (pos() < 0.1f)
            {
                yield return TurnTo(turn, 0f);
                dir = -1f;
                yield return TurnTo(turn, -0.3f * full);
            }
            yield return TurnTo(turn, dir * full);
            float pHeld = pos(), mHeld = scope.Magnification;
            Check($"{label}: the throw changes the setting while held", pHeld >= 0.95f && Mathf.Approximately(mHeld, last),
                $"hand turned {turn.angle:F0} deg: posNrm {pHeld:F3}, zoom {mHeld:F2}x (want {last}x)");
            yield return ReleaseRight();
            yield return Frames(40);
            float pRel = pos(), mRel = scope.Magnification;
            Check($"{label}: let go, it stays at that setting", Mathf.Approximately(pRel, 1f) && Mathf.Approximately(mRel, last),
                $"posNrm {pRel:F3}, zoom {mRel:F2}x");

            how = null;
            yield return GrabRight(go, gp, h => how = h);
            if (how == null) { Check($"{label}: grabbed again", false, "no grab"); yield break; }
            turn = new Turn(() => axisPoint.WorldPosition(lt), () => axisPoint.WorldRotation(lt), axisVector, rightCtrl);
            yield return TurnTo(turn, -dir * full);
            yield return ReleaseRight();
            yield return Frames(40);
            float pBack = pos(), mBack = scope.Magnification;
            Check($"{label}: the throw back restores the first setting", Mathf.Approximately(pBack, 0f) && Mathf.Approximately(mBack, first),
                $"posNrm {pBack:F3}, zoom {mBack:F2}x (want {first}x)");
            Log($"SUMMARY {name}: throw lever, zoom {first}x -> {mHeld:F2}x (held) -> {mRel:F2}x (let go) -> {mBack:F2}x");
        }
    }
}
