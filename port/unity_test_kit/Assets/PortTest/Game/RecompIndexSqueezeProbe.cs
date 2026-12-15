using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.PortCompat;
using UnityEngine;

namespace PortTest
{
    // -porttest-indexsqueeze [ItemDef name] (desktop, Hub): RecompIndexSqueeze with simulated controllers.
    // Each case spawns a powerup (the first ItemDef with an ItemPowerupDef by name, or the one named) at a hand, gives
    // that hand a made-up controller through ControllerProfiles.TestSource (the seam Footlong.Input reads, as in
    // ControllerProfilesProbe: the usages the Unity OpenXR plugin gives the profile), grabs it (ForceGrab, grip held),
    // and steps the controller's values a frame at a time (the component's clock fixed at 1/60 s a frame):
    //   index hard squeeze      relaxed hold, a short hard spike (no pop), then force 0.95 held: pops (by this component)
    //   index left hand         the same in the left hand
    //   index hard grab         grabbed with force 1 and kept there: held first, then pops after the hold time
    //   index light squeeze     capacitive hold only, then force 0.6 for 1 s: no pop
    //   index original          trigger and face button 1 with the hold (grip value near 1): the game's own pop
    //   touch original          grip, trigger, and face button 1: the game's own pop
    //   touch hard grip         grip 1 (and a force usage at 1, as if a runtime passed one) for 1 s: no pop
    //   sense hard grip         the same under a PS VR2 system name (SteamVR shows the Sense as Touch): no pop
    //   switch off              Enabled false: the Index hard squeeze does not pop
    //   switch parse            -pcvr-index-squeeze off / on / 0.9 / out of range
    // Logs "[PortTest] indexsqueeze: <check>: PASS|FAIL (...)" and "[PortTest] indexsqueeze: N passed, M failed".
    public sealed class RecompIndexSqueezeProbe : MonoBehaviour
    {
        const string Flag = "-porttest-indexsqueeze";
        const BindingFlags F = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        const float Dt = 1f / 60f;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), Flag) < 0) return;
            var go = new GameObject("PortTest.RecompIndexSqueezeProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompIndexSqueezeProbe>();
        }

        int passed, failed;

        static void Log(string s) => Debug.Log("[PortTest] indexsqueeze: " + s);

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

        static IEnumerator Frames(int n) { for (int i = 0; i < n; i++) yield return null; }

        void Update()
        {
            try { Pause.BlockPauseUnpause = true; } catch (Exception) { }   // a desktop window without focus must not pause the game
        }

        // ------------------------------------------------------------------ made-up controllers
        static readonly string[] IndexBools = { "MenuButton", "MenuTouch", "PrimaryButton", "PrimaryTouch", "SecondaryButton", "SecondaryTouch", "GripButton", "TriggerButton", "TriggerTouch", "Primary2DAxisClick", "Primary2DAxisTouch", "Secondary2DAxisTouch" };
        static readonly string[] IndexFloats = { "Grip", "GripForce", "Trigger", "Secondary2DAxisForce" };
        static readonly string[] IndexVectors = { "Primary2DAxis", "Secondary2DAxis" };
        static readonly string[] TouchBools = { "GripButton", "MenuButton", "PrimaryButton", "PrimaryTouch", "SecondaryButton", "SecondaryTouch", "TriggerButton", "TriggerTouch", "Primary2DAxisClick", "Primary2DAxisTouch", "ThumbrestTouch" };
        static readonly string[] TouchFloats = { "Grip", "Trigger" };
        static readonly string[] TouchVectors = { "Primary2DAxis" };

        static ControllerProfiles.FakeSource Fake(bool index)
        {
            var f = index ? new ControllerProfiles.FakeSource { name = "Index Controller OpenXR", manufacturer = "Valve" }
                          : new ControllerProfiles.FakeSource { name = "Oculus Touch Controller OpenXR", manufacturer = "Oculus" };
            foreach (var u in index ? IndexBools : TouchBools) f.bools[u] = false;
            foreach (var u in index ? IndexFloats : TouchFloats) f.floats[u] = 0f;
            foreach (var u in index ? IndexVectors : TouchVectors) f.vectors[u] = Vector2.zero;
            return f;
        }

        ControllerProfiles.FakeSource leftFake, rightFake;
        InteractionHand leftHand, rightHand;
        ItemDef powerupDef;
        static FieldInfo capsuleInteractable;

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            Player player = null;
            while (Time.realtimeSinceStartup - t0 < 120f)
            {
                player = Singleton<Player>.I;
                rightHand = player != null ? player.GetInteractionHand(Footlong.Input.XRHand.Right) : null;
                leftHand = player != null ? player.GetInteractionHand(Footlong.Input.XRHand.Left) : null;
                if (rightHand != null && leftHand != null && Singleton<Footlong.Input>.I != null && rightHand.animator != null && rightHand.animator.WearingGloves != null) break;
                yield return null;
            }
            ParseChecks();
            if (player == null || rightHand == null || leftHand == null)
            {
                Check("setup: player and hands", false, $"player {player != null}, right {rightHand != null}, left {leftHand != null} within 120 s");
                Done();
                yield break;
            }
            if (UnityEngine.XR.XRSettings.isDeviceActive)
            {
                Check("setup: no headset", false, "an XR device is active: this probe drives the controllers itself");
                Done();
                yield break;
            }
            DesktopRig.Apply(player);
            yield return Frames(120);

            capsuleInteractable = typeof(PowerupCapsule).GetField("interactable", F);
            string wanted = Arg(Flag);
            var defs = new List<ItemDef>();
            foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
            {
                if (d == null || !d.TryGetProperty<ItemPowerupDef>(out _)) continue;
                if (wanted != null && !string.Equals(d.name, wanted, StringComparison.OrdinalIgnoreCase)) continue;
                if (!defs.Contains(d)) defs.Add(d);
            }
            defs.Sort((a, b) => string.CompareOrdinal(a.name, b.name));
            powerupDef = defs.Count > 0 ? defs[0] : null;
            Check("setup: a powerup to spawn", powerupDef != null && capsuleInteractable != null,
                  $"{defs.Count} powerup item(s){(powerupDef != null ? ", using " + powerupDef.name : "")}, PowerupCapsule.interactable {(capsuleInteractable != null ? "found" : "missing")}");
            if (powerupDef == null || capsuleInteractable == null) { Done(); yield break; }

            int pops0;
            bool enabled0 = RecompIndexSqueeze.Enabled;
            RecompIndexSqueeze.Enabled = true;
            RecompIndexSqueeze.TestDeltaTime = () => Dt;
            leftFake = Fake(false);
            rightFake = Fake(false);
            ControllerProfiles.ResetState();
            ControllerProfiles.TestSource = h => h == Footlong.Input.XRHand.Left ? leftFake : rightFake;
            try
            {
                // index hard squeeze: relaxed hold, a 0.08 s spike, then held
                Footlong.Input.XRHand R = Footlong.Input.XRHand.Right, L = Footlong.Input.XRHand.Left;
                foreach (var hand in new[] { R, L })
                {
                    string label = hand == R ? "index hard squeeze" : "index left hand";
                    var c = new Case();
                    yield return Grab(c, hand, true, 0.3f);
                    if (!c.held) { Check(label, false, c.why); yield return Drop(c); continue; }
                    pops0 = RecompIndexSqueeze.Pops;
                    var f = FakeOf(hand);
                    f.floats["GripForce"] = 0.1f;
                    yield return Frames(30);
                    f.floats["GripForce"] = 0.95f;
                    yield return Frames(5);
                    f.floats["GripForce"] = 0.1f;
                    yield return Frames(5);
                    bool spikeKept = c.capsule != null;
                    f.floats["GripForce"] = 0.95f;
                    int frames = 0;
                    while (c.capsule != null && frames < 30) { frames++; yield return null; }
                    Check(label, spikeKept && c.capsule == null && RecompIndexSqueeze.Pops == pops0 + 1 && frames >= 9 && frames <= 12,
                          $"a 0.08 s spike kept it {spikeKept}; held at 0.95 it popped after {frames} frame(s) (want 9 to 12 at 60 per second), pops by the component {RecompIndexSqueeze.Pops - pops0}");
                    yield return Drop(c);
                }

                // index hard grab: grabbed at force 1 and kept there: held first, then popped after the hold time
                // (Grab takes 3 frames after the grab; the pop comes about 10 frames after the grab)
                {
                    var c = new Case();
                    pops0 = RecompIndexSqueeze.Pops;
                    yield return Grab(c, R, true, 1f);
                    if (!c.held) Check("index hard grab", false, c.why);
                    else
                    {
                        int frames = 0;
                        while (c.capsule != null && frames < 30) { frames++; yield return null; }
                        Check("index hard grab", c.capsule == null && RecompIndexSqueeze.Pops == pops0 + 1 && frames >= 5 && frames <= 12,
                              $"held 3 frames after the grab, then popped {frames} frame(s) later (want 5 to 12 at 60 per second), pops by the component {RecompIndexSqueeze.Pops - pops0}");
                    }
                    yield return Drop(c);
                }

                // index light squeeze: capacitive hold only, then force 0.6
                {
                    var c = new Case();
                    yield return Grab(c, R, true, 0.3f);
                    if (!c.held) Check("index light squeeze", false, c.why);
                    else
                    {
                        pops0 = RecompIndexSqueeze.Pops;
                        rightFake.floats["GripForce"] = 0f;
                        yield return Frames(60);
                        bool afterHold = c.capsule != null && rightHand.HoldingInteractable != null;
                        rightFake.floats["GripForce"] = 0.6f;
                        yield return Frames(60);
                        Check("index light squeeze", afterHold && c.capsule != null && RecompIndexSqueeze.Pops == pops0,
                              $"held 1 s on the capacitive grip alone (force 0): still held {afterHold}; force 0.6 for 1 s: still there {c.capsule != null}");
                    }
                    yield return Drop(c);
                }

                // the original condition on Index and on Touch
                foreach (bool index in new[] { true, false })
                {
                    string label = index ? "index original" : "touch original";
                    var c = new Case();
                    yield return Grab(c, R, index, 0.3f);
                    if (!c.held) { Check(label, false, c.why); yield return Drop(c); continue; }
                    pops0 = RecompIndexSqueeze.Pops;
                    if (index) rightFake.floats["GripForce"] = 0.1f;
                    yield return Frames(30);
                    rightFake.floats["Trigger"] = 1f;
                    rightFake.bools["TriggerButton"] = true;
                    rightFake.bools["TriggerTouch"] = true;
                    rightFake.bools["PrimaryTouch"] = true;
                    rightFake.bools["PrimaryButton"] = true;
                    yield return Frames(10);
                    Check(label, c.capsule == null && RecompIndexSqueeze.Pops == pops0,
                          $"{(index ? "hold (grip value 1, force 0.1)" : "grip 1")}, trigger 1, face button 1: popped {c.capsule == null}, by the game's own condition {RecompIndexSqueeze.Pops == pops0}");
                    yield return Drop(c);
                }

                // a hard grip on Touch, and on a PS VR2 Sense seen as Touch, does nothing extra
                foreach (bool sense in new[] { false, true })
                {
                    string label = sense ? "sense hard grip" : "touch hard grip";
                    if (sense) RecompSenseThumb.SetTestSystem("SteamVR/OpenXR : playstation_vr2");
                    var c = new Case();
                    yield return Grab(c, R, false, 0f);
                    if (!c.held) Check(label, false, c.why);
                    else
                    {
                        pops0 = RecompIndexSqueeze.Pops;
                        rightFake.floats["GripForce"] = 0f;   // as if the runtime passed a force usage too
                        yield return Frames(30);
                        rightFake.floats["GripForce"] = 1f;
                        yield return Frames(60);
                        Check(label, c.capsule != null && RecompIndexSqueeze.Pops == pops0,
                              $"profile {ControllerProfiles.Key(ControllerProfiles.RightProfile)}, grip 1 and force 1 for 1 s: still there {c.capsule != null}");
                    }
                    yield return Drop(c);
                    if (sense) RecompSenseThumb.SetTestSystem(null);
                }

                // the switch off
                {
                    var c = new Case();
                    yield return Grab(c, R, true, 0.3f);
                    if (!c.held) Check("switch off", false, c.why);
                    else
                    {
                        pops0 = RecompIndexSqueeze.Pops;
                        RecompIndexSqueeze.Enabled = false;
                        rightFake.floats["GripForce"] = 0.1f;
                        yield return Frames(30);
                        rightFake.floats["GripForce"] = 1f;
                        yield return Frames(30);
                        Check("switch off", c.capsule != null && RecompIndexSqueeze.Pops == pops0, $"relaxed, then force 1 for 0.5 s: still there {c.capsule != null}");
                        RecompIndexSqueeze.Enabled = true;
                    }
                    yield return Drop(c);
                }
            }
            finally
            {
                ControllerProfiles.TestSource = null;
                ControllerProfiles.ResetState();
                RecompIndexSqueeze.TestDeltaTime = null;
                RecompIndexSqueeze.Enabled = enabled0;
                try { RecompSenseThumb.SetTestSystem(null); } catch (Exception) { }
            }
            Done();
        }

        void Done() => Log($"{passed} passed, {failed} failed");

        void ParseChecks()
        {
            bool off = RecompIndexSqueeze.ParseSwitch(new[] { "x", "-pcvr-index-squeeze", "off" }, out float f1);
            bool on = RecompIndexSqueeze.ParseSwitch(new[] { "-pcvr-index-squeeze", "on" }, out float f2);
            bool num = RecompIndexSqueeze.ParseSwitch(new[] { "-pcvr-index-squeeze", "0.9" }, out float f3);
            bool low = RecompIndexSqueeze.ParseSwitch(new[] { "-pcvr-index-squeeze", "0.2" }, out float f4);
            bool none = RecompIndexSqueeze.ParseSwitch(new string[0], out float f5);
            Check("switch parse", !off && on && Mathf.Approximately(f2, 0.8f) && num && Mathf.Approximately(f3, 0.9f) && low && Mathf.Approximately(f4, 0.8f) && none && Mathf.Approximately(f5, 0.8f),
                  $"off {off}, on {on} {f2:F2}, 0.9 {num} {f3:F2}, 0.2 {low} {f4:F2} (kept), none {none} {f5:F2}");
        }

        // ------------------------------------------------------------------ the powerup in a hand
        sealed class Case
        {
            public GameObject go;
            public PowerupCapsule capsule;
            public InteractionHand hand;
            public bool held;
            public string why = "";
        }

        ControllerProfiles.FakeSource FakeOf(Footlong.Input.XRHand h) => h == Footlong.Input.XRHand.Left ? leftFake : rightFake;

        // the hand's controller made Index or Touch, at rest; the powerup spawned at the hand; the grip closed (Index:
        // capacitive value 1 and the grab force given) and the powerup force-grabbed
        IEnumerator Grab(Case c, Footlong.Input.XRHand h, bool index, float grabForce)
        {
            if (h == Footlong.Input.XRHand.Left) leftFake = Fake(index); else rightFake = Fake(index);
            var f = FakeOf(h);
            c.hand = h == Footlong.Input.XRHand.Left ? leftHand : rightHand;
            yield return Frames(10);
            var run = Items.SpawnItemAsync(powerupDef, c.hand.transform.position, c.hand.transform.rotation);
            float t0 = Time.realtimeSinceStartup;
            while (!run.GetAwaiter().IsCompleted && Time.realtimeSinceStartup - t0 < 60f) yield return null;
            if (!run.GetAwaiter().IsCompleted) { c.why = "SpawnItemAsync not done within 60 s"; yield break; }
            try { c.go = run.GetAwaiter().GetResult(); }
            catch (Exception e) { c.why = $"SpawnItemAsync threw {e.GetType().Name}: {e.Message}"; yield break; }
            if (c.go == null) { c.why = "SpawnItemAsync returned null"; yield break; }
            c.capsule = c.go.GetComponentInChildren<PowerupCapsule>(true);
            var owner = c.capsule != null ? capsuleInteractable.GetValue(c.capsule) as Interactable : null;
            if (owner == null) { c.why = $"{powerupDef.name}: no PowerupCapsule with an Interactable"; yield break; }
            f.floats["Grip"] = 1f;
            if (index) f.floats["GripForce"] = grabForce;
            var gp = owner.GrabPoints != null && owner.GrabPoints.Count > 0 ? owner.GrabPoints[0] : null;
            try { c.hand.ForceGrab(owner, gp, InteractionHand.GrabInput.Grip); }
            catch (Exception e) { c.why = $"ForceGrab threw {e.GetType().Name}: {e.Message}"; yield break; }
            yield return Frames(3);
            c.held = owner.MainHoldingHand == c.hand && c.capsule != null;
            if (!c.held) c.why = $"not held after ForceGrab (main holding hand {(owner.MainHoldingHand != null ? owner.MainHoldingHand.name : "none")})";
        }

        IEnumerator Drop(Case c)
        {
            foreach (var f in new[] { leftFake, rightFake })
            {
                foreach (var k in new List<string>(f.bools.Keys)) f.bools[k] = false;
                foreach (var k in new List<string>(f.floats.Keys)) f.floats[k] = 0f;
            }
            yield return Frames(5);
            if (c.hand != null && c.hand.IsHoldingSomething) { try { c.hand.ForceDrop(); } catch (Exception) { } }
            yield return Frames(3);
            if (c.go != null) Destroy(c.go);
            yield return Frames(10);
        }
    }
}
