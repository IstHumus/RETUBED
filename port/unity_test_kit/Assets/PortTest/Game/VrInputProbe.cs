using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using System.Text.RegularExpressions;
using Footlong;
using UnityEngine;
using UnityEngine.XR;
using Debug = UnityEngine.Debug;

namespace PortTest
{
    // -porttest-vrinput: controller pose and haptics on PC against the Quest build (work package vrinput, patches 350-352).
    //
    // 1. Pose, every 5 s per tracked hand. The pose the game gets (Platform.Current.GetControllerTracking) must be the
    //    OpenXR grip pose composed with OVRPlugin's constant (libOVRPlugin.so 83.0.0, built at 0x2840BC, applied by
    //    0x288D50): what MetaPlatform gets from OVRInput on Quest. ORACLE: the constant is rebuilt here from the raw
    //    IEEE bits found in the binary (0xBF000000, 0x3F5DB3D7, 0xBCA0E632, 0xBD3C5653, OpenXR axes) and converted to
    //    Unity axes here, independently of PCVRPlatform's own literals and multiplication order.
    //      "[PortTest] vrinput: pose Left PASS: game pose = grip x OVR offset (0.000 mm, 0.000 deg); aim is at
    //       (0.00, 0.00, 5.50) cm, 0.00 deg in the game pose's frame; mode ovr"
    //    The aim offset is information: #074 used the aim pose; under Virtual Desktop it is 5.5 cm forward of the OVR
    //    pose (port/unity_test_kit_out_v200584/boot_vr5.log). Under Link it may differ; the PASS line does not.
    //    With -pcvr-controller-pose aim|grip|grip45 the check reports FAIL by design (A/B runs).
    //
    // 2. Haptics. Hooks: Footlong Haptic.PortTrace (#192, + #351's "impulse sent" result) and Oculus.Haptics
    //    Haptics.PortTrace (#352: every callback-backend pulse on the runtime's thread, every impulse posted to the main
    //    thread with SendHapticImpulse's bool), and the native runtime's own log (Haptics.PortEnableNativeLog, #352).
    //    Callbacks are grouped per controller into bursts (a gap > 0.1 s ends one) and matched to the clip request that
    //    preceded them. ORACLE (haptics_sdk.dll 83, Windows; independent of the C# under test): the simple driver
    //    steps every 20 ms (driver update duration 0x1312D00 ns at 0x36DB8) and hands the callback 1.5 x the step
    //    (0x37951..0x37A5B), so every callback duration is 0.030 s and a clip gives one callback per 20 ms of its length
    //    (last amplitude breakpoint of the clip JSON shipped in the content, table below; count -1..+3 accepted).
    //      "[PortTest] vrinput: haptic burst Right 'wpn_Foley_Grab' PASS: 18 callbacks over 0.34 s (clip 0.340 s),
    //       duration 0.0300..0.0300, amplitude max 0.62 (envelope 0.79), impulses sent 18/18, latency 6.0 ms"
    //      "[PortTest] vrinput: direct impulse sent True amplitude 0.1 duration 0 hand Left"   (#351, every one)
    //    A 5 s summary: callbacks per controller value (Left / Right / Both - Meta's Windows PlayCallback drops Both),
    //    impulses sent / refused, native log lines by level (first 40 printed).
    //    To exercise every clip: add -porttest-haptics -porttest-haptics-play (HapticsProbe plays them 1.5 s apart).
    public sealed class VrInputProbe : MonoBehaviour
    {
        static bool Has(string a) => Array.IndexOf(Environment.GetCommandLineArgs(), a) >= 0;

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            for (int i = 0; i < a.Length - 1; i++) if (a[i] == name) return a[i + 1];
            return null;
        }

        static readonly Type HapticsType = Type.GetType("Oculus.Haptics.Haptics, Oculus.Haptics");
        static readonly ConcurrentQueue<(long ticks, string src, string line)> Queue = new ConcurrentQueue<(long, string, string)>();
        static readonly Stopwatch Clock = Stopwatch.StartNew();
        static int nativeLines, nativePrinted;
        static readonly Dictionary<string, int> NativeByLevel = new Dictionary<string, int>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void EarlyNativeLog()
        {
            if (!Has("-porttest-vrinput")) return;
            // before the game's Haptic touches Haptics.Instance (its OnAwake), so the runtime's start-up lines are caught
            try
            {
                var m = HapticsType?.GetMethod("PortEnableNativeLog", BindingFlags.Public | BindingFlags.Static);
                if (m == null) { Debug.Log("[PortTest] vrinput: no Haptics.PortEnableNativeLog (#352 not applied)"); return; }
                Action<string> sink = line => Queue.Enqueue((Clock.ElapsedTicks, "native", line));
                bool ok = (bool)m.Invoke(null, new object[] { sink });
                Debug.Log("[PortTest] vrinput: native haptics log " + (ok ? "routed" : "NOT routed (initialize_logging failed)"));
            }
            catch (Exception e)
            {
                e = (e as TargetInvocationException)?.InnerException ?? e;
                Debug.Log("[PortTest] vrinput: native haptics log unavailable: " + e.GetType().Name + ": " + e.Message);
            }
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (!Has("-porttest-vrinput")) return;
            var go = new GameObject("PortTest.VrInputProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<VrInputProbe>();
        }

        // ---- pose oracle: OVRPlugin's constant from its raw bits (OpenXR axes: x right, y up, -z forward) ----
        static float Bits(uint u) => BitConverter.ToSingle(BitConverter.GetBytes(u), 0);
        // orientation (x, y, z, w) = (-0.5, -0, -0, 0.8660254): rodata 0x12F900 = 000000bf 00000080 00000080 d7b35d3f
        static readonly float Qx = Bits(0xBF000000u), Qy = Bits(0x80000000u), Qz = Bits(0x80000000u), Qw = Bits(0x3F5DB3D7u);
        // position (0, -0.019641016, -0.045980763): rodata 0x12E3E0 = 00000000 32e6a0bc, z = movk 0xBD3C5653
        static readonly float Px = 0f, Py = Bits(0xBCA0E632u), Pz = Bits(0xBD3C5653u);
        // OpenXR -> Unity (what ToOVRPose and the Unity OpenXR plugin both do): position z negated, rotation x, y negated
        static readonly Quaternion OffsetRot = new Quaternion(-Qx, -Qy, Qz, Qw);
        static readonly Vector3 OffsetPos = new Vector3(Px, Py, -Pz);

        static readonly InputFeatureUsage<Vector3> PointerPosition = new InputFeatureUsage<Vector3>("PointerPosition");
        static readonly InputFeatureUsage<Quaternion> PointerRotation = new InputFeatureUsage<Quaternion>("PointerRotation");

        float nextPose, nextSummary;
        bool announced;

        void Start()
        {
            // wrap whatever Haptic.PortTrace already holds (HapticsProbe sets its own in OnEnable)
            var prev = Haptic.PortTrace;
            Haptic.PortTrace = line => { prev?.Invoke(line); Queue.Enqueue((Clock.ElapsedTicks, "request", line)); };
            var f = HapticsType?.GetField("PortTrace", BindingFlags.Public | BindingFlags.Static);
            if (f == null) Debug.Log("[PortTest] vrinput: no Oculus.Haptics.Haptics.PortTrace (#352 not applied) - callback bursts not traced");
            else f.SetValue(null, (Action<string>)(line => Queue.Enqueue((Clock.ElapsedTicks, "runtime", line))));
        }

        void OnDestroy()
        {
            HapticsType?.GetField("PortTrace", BindingFlags.Public | BindingFlags.Static)?.SetValue(null, null);
        }

        void Update()
        {
            if (!announced)
            {
                announced = true;
                var rtName = Type.GetType("UnityEngine.XR.OpenXR.OpenXRRuntime, Unity.XR.OpenXR")?.GetProperty("name", BindingFlags.Public | BindingFlags.Static)?.GetValue(null);
                Debug.Log($"[PortTest] vrinput: runtime '{rtName}', XR device '{XRSettings.loadedDeviceName}', pose mode {Arg("-pcvr-controller-pose") ?? "ovr"}; OVR offset (Unity axes) rotation ({OffsetRot.x:F7}, {OffsetRot.y:F7}, {OffsetRot.z:F7}, {OffsetRot.w:F7}) = euler {OffsetRot.eulerAngles}, position ({OffsetPos.x:F9}, {OffsetPos.y:F9}, {OffsetPos.z:F9})");
            }
            Drain();
            FlushBursts(false);
            if (Time.unscaledTime >= nextPose) { nextPose = Time.unscaledTime + 5f; CheckPoses(); }
            if (Time.unscaledTime >= nextSummary) { nextSummary = Time.unscaledTime + 5f; Summary(); }
        }

        // ---------------- pose ----------------
        static void CheckPoses()
        {
            var platform = Footlong.Platform.Current;
            if (platform == null) return;
            for (int h = 0; h < 2; h++)
            {
                var hand = h == 0 ? Footlong.Input.XRHand.Left : Footlong.Input.XRHand.Right;
                var dev = InputDevices.GetDeviceAtXRNode(h == 0 ? XRNode.LeftHand : XRNode.RightHand);
                if (!dev.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 gp) || !dev.TryGetFeatureValue(CommonUsages.deviceRotation, out Quaternion gr)
                    || !dev.TryGetFeatureValue(CommonUsages.isTracked, out bool tracked) || !tracked)
                {
                    Debug.Log($"[PortTest] vrinput: pose {hand}: not tracked (device valid {dev.isValid})");
                    continue;
                }
                Pose game;
                try { game = platform.GetControllerTracking(hand); }
                catch (Exception e) { Debug.Log($"[PortTest] vrinput: pose {hand}: GetControllerTracking threw {e.GetType().Name}: {e.Message}"); continue; }
                // expected = grip * offset, composed here: p = gp + gr (x) OffsetPos, q = gr (x) OffsetRot
                Vector3 expP = gp + Rotate(gr, OffsetPos);
                Quaternion expQ = Mul(gr, OffsetRot);
                float errMm = (game.position - expP).magnitude * 1000f;
                float errDeg = Quaternion.Angle(game.rotation, expQ);
                bool pass = errMm < 0.1f && errDeg < 0.01f;
                string aim = "no aim pose";
                if (dev.TryGetFeatureValue(PointerPosition, out Vector3 ap) && dev.TryGetFeatureValue(PointerRotation, out Quaternion ar))
                {
                    Vector3 d = Quaternion.Inverse(game.rotation) * (ap - game.position) * 100f;
                    aim = $"aim is at ({d.x:F2}, {d.y:F2}, {d.z:F2}) cm, {Quaternion.Angle(ar, game.rotation):F2} deg in the game pose's frame";
                }
                Debug.Log($"[PortTest] vrinput: pose {hand} {(pass ? "PASS" : "FAIL")}: game pose = grip x OVR offset ({errMm:F3} mm, {errDeg:F3} deg); {aim}; mode {Arg("-pcvr-controller-pose") ?? "ovr"}");
            }
        }

        static Quaternion Mul(Quaternion a, Quaternion b) => new Quaternion(
            a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
            a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
            a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
            a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z);

        static Vector3 Rotate(Quaternion q, Vector3 v)
        {
            // v' = v + 2w (u x v) + 2 u x (u x v)
            var u = new Vector3(q.x, q.y, q.z);
            var c = Vector3.Cross(u, v);
            return v + 2f * q.w * c + 2f * Vector3.Cross(u, c);
        }

        // ---------------- haptics ----------------
        // clip length (s) and envelope maximum, from the clip JSON in the content (_analysis/work/haptics/data/clips)
        static readonly Dictionary<string, (float len, float max)> Clips = new Dictionary<string, (float, float)>
        {
            { "G2Temp_BreachClose", (0.3030f, 0.54f) }, { "G2Temp_BreachOpen", (0.5110f, 0.60f) }, { "G2Temp_ChamberRound", (0.3560f, 0.21f) },
            { "G2Temp_CockHammer", (0.4040f, 0.34f) }, { "G2Temp_ExtractRound", (0.1950f, 0.25f) }, { "G2Temp_HammerHit", (0.1600f, 0.66f) },
            { "G2Temp_Switch", (0.2290f, 0.74f) }, { "G2Temp_TriggerReset", (0.0720f, 0.17f) }, { "ui_Back", (0.5701f, 0.27f) },
            { "ui_Fail", (0.6911f, 0.36f) }, { "ui_Panel_Close", (0.3334f, 0.09f) }, { "ui_Panel_Open", (0.1506f, 0.52f) },
            { "ui_Select", (0.5900f, 0.34f) }, { "ui_Spawn", (0.9481f, 0.21f) }, { "ui_ValueChange", (0.0260f, 0.57f) },
            { "wpn_Foley_Grab", (0.3400f, 0.79f) }, { "wpn_Foley_HandReposition_01", (0.2100f, 0.26f) }, { "wpn_Foley_Release", (0.1720f, 0.09f) },
            { "wpn_Foley_Scoop", (0.3490f, 0.80f) }, { "wpn_Pistol_ContenderG2_BounceClose", (1.2980f, 0.15f) },
            { "wpn_Pistol_ContenderG2_BounceOpen", (1.0840f, 0.19f) }, { "wpn_Pistol_ContenderG2_LatchClose", (0.6990f, 0.72f) },
            { "wpn_Pistol_ContenderG2_LatchOpen", (0.6360f, 0.21f) }, { "wpn_Shot_Rifle308_N_1", (0.5620f, 1.00f) },
        };

        static readonly Regex ClipReq = new Regex(@"^clip (?:name )?(\S+) (?:controller|hand)");
        static readonly Regex CallbackRx = new Regex(@"^callback (\w+) duration ([0-9.]+) amplitude ([0-9.]+) context (\w+)");
        static readonly Regex ImpulseRx = new Regex(@"^impulse (\w+) duration ([0-9.]+) amplitude ([0-9.]+) sent (\w+)");

        sealed class Burst
        {
            public string controller, clip;
            public long first, last;
            public int callbacks, noContext, impulses, sent;
            public float dMin = float.MaxValue, dMax, aMax, aSum;
            public readonly Queue<long> pending = new Queue<long>();
            public double latencySum; public int latencyN;
        }

        readonly Dictionary<string, Burst> open = new Dictionary<string, Burst>();
        string lastClip; long lastClipTicks;
        readonly Dictionary<string, int> callbacksBy = new Dictionary<string, int>();
        int impulsesSent, impulsesRefused, directSent, directRefused;

        static double Ms(long ticks) => ticks * 1000.0 / Stopwatch.Frequency;

        void Drain()
        {
            while (Queue.TryDequeue(out var e))
            {
                switch (e.src)
                {
                case "native":
                    nativeLines++;
                    int sp = e.line.IndexOf(' ');
                    string lvl = sp > 0 ? e.line.Substring(0, sp) : "?";
                    NativeByLevel[lvl] = NativeByLevel.TryGetValue(lvl, out int n) ? n + 1 : 1;
                    if (nativePrinted < 40) { nativePrinted++; Debug.Log("[PortTest] vrinput: native " + e.line); }
                    break;
                case "request":
                    var m = ClipReq.Match(e.line);
                    if (m.Success) { lastClip = m.Groups[1].Value; lastClipTicks = e.ticks; }
                    if (e.line.StartsWith("impulse sent "))
                    {
                        Debug.Log("[PortTest] vrinput: direct " + e.line);
                        if (e.line.StartsWith("impulse sent True")) directSent++; else directRefused++;
                    }
                    break;
                case "runtime":
                    var c = CallbackRx.Match(e.line);
                    if (c.Success)
                    {
                        string ctl = c.Groups[1].Value;
                        callbacksBy[ctl] = callbacksBy.TryGetValue(ctl, out int k) ? k + 1 : 1;
                        if (!open.TryGetValue(ctl, out var b))
                        {
                            b = new Burst { controller = ctl, first = e.ticks };
                            b.clip = (lastClip != null && Ms(e.ticks - lastClipTicks) < 250.0) ? lastClip : null;
                            open[ctl] = b;
                        }
                        float d = float.Parse(c.Groups[2].Value, System.Globalization.CultureInfo.InvariantCulture);
                        float a = float.Parse(c.Groups[3].Value, System.Globalization.CultureInfo.InvariantCulture);
                        b.last = e.ticks; b.callbacks++;
                        b.dMin = Mathf.Min(b.dMin, d); b.dMax = Mathf.Max(b.dMax, d); b.aMax = Mathf.Max(b.aMax, a); b.aSum += a;
                        if (c.Groups[4].Value != "True") b.noContext++;
                        else b.pending.Enqueue(e.ticks);
                        break;
                    }
                    var im = ImpulseRx.Match(e.line);
                    if (im.Success)
                    {
                        string ctl = im.Groups[1].Value;
                        bool ok = im.Groups[4].Value == "True";
                        if (ok) impulsesSent++; else impulsesRefused++;
                        if (open.TryGetValue(ctl, out var b))
                        {
                            b.impulses++; if (ok) b.sent++;
                            if (b.pending.Count > 0) { b.latencySum += Ms(e.ticks - b.pending.Dequeue()); b.latencyN++; }
                        }
                    }
                    break;
                }
            }
        }

        void FlushBursts(bool all)
        {
            List<string> done = null;
            long now = Clock.ElapsedTicks;
            foreach (var kv in open)
            {
                // ended: no callback for 0.1 s and every posted impulse back (or 0.5 s more)
                double idle = Ms(now - kv.Value.last);
                if (all || (idle > 100.0 && (kv.Value.pending.Count == 0 || idle > 500.0))) (done ??= new List<string>()).Add(kv.Key);
            }
            if (done == null) return;
            foreach (var key in done)
            {
                var b = open[key];
                open.Remove(key);
                double span = Ms(b.last - b.first) / 1000.0 + 0.020;   // n callbacks cover n steps of 20 ms
                bool durOk = b.dMin >= 0.0295f && b.dMax <= 0.0305f;
                bool sentOk = b.noContext == 0 && b.impulses == b.callbacks && b.sent == b.callbacks;
                string clipInfo = "no clip request just before";
                bool lenOk = true;
                if (b.clip != null && Clips.TryGetValue(b.clip, out var cl))
                {
                    // one callback per 20 ms step while the clip plays (count, not arrival times: the engine thread's pacing is not part of the oracle)
                    float expected = cl.len / 0.020f;
                    lenOk = b.callbacks >= expected - 1f && b.callbacks <= expected + 3f;
                    clipInfo = $"clip {cl.len:F3} s = {expected:F1} steps, envelope max {cl.max:F2}";
                }
                else if (b.clip != null) clipInfo = "clip not in the table";
                bool pass = durOk && sentOk && lenOk;
                Debug.Log($"[PortTest] vrinput: haptic burst {b.controller} '{b.clip ?? "?"}' {(pass ? "PASS" : "FAIL")}: {b.callbacks} callbacks over {span:F2} s ({clipInfo}), duration {b.dMin:F4}..{b.dMax:F4}, amplitude max {b.aMax:F2} mean {(b.callbacks > 0 ? b.aSum / b.callbacks : 0f):F2}, impulses sent {b.sent}/{b.callbacks}{(b.noContext > 0 ? $", {b.noContext} DROPPED (no SynchronizationContext)" : "")}, callback->impulse latency {(b.latencyN > 0 ? b.latencySum / b.latencyN : -1):F1} ms");
            }
        }

        void Summary()
        {
            var parts = new List<string>();
            foreach (var kv in callbacksBy) parts.Add(kv.Key + " " + kv.Value);
            var lv = new List<string>();
            foreach (var kv in NativeByLevel) lv.Add(kv.Key + " " + kv.Value);
            Debug.Log($"[PortTest] vrinput: haptics summary: callbacks by controller [{string.Join(", ", parts)}], clip impulses sent {impulsesSent} refused {impulsesRefused}, direct impulses sent {directSent} refused {directRefused}, native log lines {nativeLines} [{string.Join(", ", lv)}]");
        }

        void OnApplicationQuit()
        {
            Drain();
            FlushBursts(true);
            Summary();
        }
    }
}
