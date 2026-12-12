using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using Footlong;
using Footlong.Challenge.ChallengeSelection;
using Footlong.Content;
using Footlong.Platforms;
using UnityEngine;
using UnityEngine.LowLevel;
using UnityEngine.SceneManagement;
using UnityEngine.XR;
using Debug = UnityEngine.Debug;

namespace PortTest
{
    // wp-challenge: the stutter bursts of boot_play_1208_155831.log (IPSC challenge, t=1123-1128: a 38-108 ms main-thread
    // frame every 4-5 frames for 5 s, rt/gpu ~1 ms, no GC / loading / log lines) and boot_play_1208_113633.log (the same
    // signature in the PAUSE MENU, t=104-109, time frozen). A release player has no profiler markers, so this file adds
    // an attribution that works there: LoopTimer puts a timestamp before every PlayerLoop subsystem (TimeUpdate.
    // WaitForLastPresentationAndUpdateTime, EarlyUpdate.XRUpdate, FixedUpdate.PhysicsFixedUpdate, Update.
    // ScriptRunBehaviourUpdate, the game's UpdateManager, PreLateUpdate.ScriptRunBehaviourLateUpdate, PostLateUpdate.*
    // ...) and charges each frame's main-thread time to the subsystem that was running. A hitch then says WHERE the
    // time went: a present / XR wait (runtime side), physics, MonoBehaviour Update / LateUpdate / coroutines (game or kit
    // script), the game's UpdateManager, rendering submission. Each hitch line also carries the XR display counters
    // (dropped frames, presents, app / compositor GPU ms), the haptic pulses of the frame (Oculus.Haptics callback
    // backend: native-thread callbacks and main-thread SendHapticImpulse, REPAIRS #191/#352 trace hooks) and FMOD's CPU
    // usage. In a DEVELOPMENT player HitchSampler's own top-marker list is appended as well (names the script).
    //
    // Two modes (either flag; both may be given):
    //  -porttest-loopwatch   passive, any session (headset: play.py --record --extra "-porttest-loopwatch"): every frame
    //                        over -porttest-hitch-ms (default 20) logs "[PortTest] loopwatch: HITCH ..."; every burst
    //                        (>= 5 hitches, gaps <= 8 frames) logs "[PortTest] loopwatch: BURST ..." with the
    //                        subsystems that held the burst's time, and "[PortTest] loopwatch: SECOND ..." every 10 s.
    //  -porttest-challenge   desktop autopilot (no headset; the desktop rig drives head and hands):
    //     load   -porttest-challenge-scene <extref> (default extref://footlong.base/Scene/ChallengesRangeLarge) unless
    //            the boot scene is already a challenges range; -porttest-challenge-both visits
    //            extref://footlong.base/SceneDef_ChallengesRange first (idle phase only), as the user's session did.
    //     idle   20 s standing.
    //     setup  the challenge (-porttest-challenge-id, default IPSCAdvance; -porttest-challenge-mode, default 1 = "give
    //            kit[0]" as in the log) is chosen and started the way the selection panel does it:
    //            ChallengeSelectionPanel.UpdateChallenge(def, mode) (kit preview fill: the "storing ..." lines), then
    //            ChallengeSelectionPanel.StartChallenge() -> Challenge_Manager.StartChallenge(def, mode) -> SetupChallenge
    //            + teleport; without a panel, Challenge_Manager.StartChallenge(def, mode) directly. 8 s.
    //     start  the hand panel's OnSuccessfulHold event (what holding the panel with both hands fires); if the challenge
    //            is not running 1 s later, PracticalShootingChallenge.StartChallenge(). A G17 is spawned, loaded and
    //            taken in the right hand (as HitchProbe / RecompShowcaseFire).
    //     run    -porttest-challenge-seconds (default 180) of firing: head and muzzle turned onto the challenge's targets
    //            (ComplexTarget / PopTarget / BreakableProp, nearest first, 2 shots each), one shot every ~0.45 s,
    //            magazine and chamber refilled every 8 shots.
    //     hold   30 s holding the gun, not firing (does a burst need shots?).
    //     end    PracticalShootingChallenge.EndChallenge() (score evaluation and completion, as the game's end trigger),
    //            15 s.
    //   Per phase: "[PortTest] challenge: SUMMARY <phase> | ..." (HitchSampler tally, bursts, loop-subsystem time in
    //   hitch frames and per frame), the challenge's own shot count (PracticalShootingChallenge.shotsFired), and
    //   "[PortTest] challenge: VERDICT burst reproduced | not reproduced". Oracle for "reproduced": the user's signature
    //   measured from the frame clock (independent of the game code): >= 10 hitches of >= 35 ms in one burst whose
    //   frame gaps are 2-8 and cause "other". The pause on focus loss is blocked while the autopilot runs.
    [DefaultExecutionOrder(-30990)]
    public sealed class ChallengeProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        static readonly string[] LargeRefs = { "extref://footlong.base/Scene/ChallengesRangeLarge", "extref://footlong.base/SceneDef_ChallengesRangeLarge" };
        static readonly string[] SmallRefs = { "extref://footlong.base/SceneDef_ChallengesRange", "extref://footlong.base/Scene/ChallengesRange" };

        static string[] Args => Environment.GetCommandLineArgs();
        static bool Has(string a) => Array.IndexOf(Args, a) >= 0;
        static string Arg(string name) { var a = Args; int i = Array.IndexOf(a, name); return i >= 0 && i + 1 < a.Length ? a[i + 1] : null; }
        static float ArgF(string name, float dflt) =>
            float.TryParse(Arg(name), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : dflt;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            bool drive = Has("-porttest-challenge"), watch = Has("-porttest-loopwatch");
            if (!drive && !watch) return;
            var go = new GameObject("PortTest.ChallengeProbe");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<ChallengeProbe>();
            p.drive = drive;
            p.prefix = drive ? "[PortTest] challenge: " : "[PortTest] loopwatch: ";
        }

        bool drive;
        string prefix;
        void Log(string s) => Debug.Log(prefix + s);

        HitchSampler sampler;
        LoopTimer timer;
        string phase = "boot";
        bool driving;

        // ---------------------------------------------------------------- per-frame context (XR, haptics, FMOD)

        static int hapticCallbacks, hapticImpulses, footlongHaptics;
        XRDisplaySubsystem display;
        int lastDropped = -1, lastPresents = -1;

        void HookHaptics()
        {
            try
            {
                var prev = Footlong.Haptic.PortTrace;
                Footlong.Haptic.PortTrace = s => { Interlocked.Increment(ref footlongHaptics); prev?.Invoke(s); };
            }
            catch (Exception e) { Log("Footlong.Haptic trace not hooked: " + e.GetType().Name); }
            try
            {
                var t = Type.GetType("Oculus.Haptics.Haptics, Oculus.Haptics");
                var f = t?.GetField("PortTrace", Any);
                if (f == null) { Log("Oculus.Haptics.Haptics.PortTrace not found: haptic pulses not counted"); return; }
                var prev = f.GetValue(null) as Action<string>;
                Action<string> hook = s =>
                {
                    if (s != null && s.StartsWith("callback")) Interlocked.Increment(ref hapticCallbacks);
                    else if (s != null && s.StartsWith("impulse")) Interlocked.Increment(ref hapticImpulses);
                    prev?.Invoke(s);
                };
                f.SetValue(null, hook);
            }
            catch (Exception e) { Log("Oculus.Haptics trace not hooked: " + e.GetType().Name); }
        }

        string XrText()
        {
            try
            {
                if (display == null || !display.running)
                {
                    var l = new List<XRDisplaySubsystem>();
                    SubsystemManager.GetSubsystems(l);
                    display = l.FirstOrDefault(d => d.running);
                    lastDropped = lastPresents = -1;
                }
                if (display == null) return "xr: no display";
                var sb = new StringBuilder("xr:");
                if (display.TryGetDroppedFrameCount(out int dropped)) { sb.Append($" dropped {(lastDropped >= 0 ? (dropped - lastDropped).ToString("+0;-0;0") : "?")}"); lastDropped = dropped; }
                if (display.TryGetFramePresentCount(out int presents)) { sb.Append($" presents {(lastPresents >= 0 ? (presents - lastPresents).ToString("+0;-0;0") : "?")}"); lastPresents = presents; }
                if (display.TryGetAppGPUTimeLastFrame(out float app)) sb.Append($" appGPU {app * 1000f:0.0}");
                if (display.TryGetCompositorGPUTimeLastFrame(out float comp)) sb.Append($" compositorGPU {comp * 1000f:0.0}");
                if (display.TryGetMotionToPhoton(out float m2p)) sb.Append($" m2p {m2p * 1000f:0.0}");
                return sb.ToString();
            }
            catch (Exception e) { return "xr: " + e.GetType().Name; }
        }

        // the XR counters are cumulative: read every frame so a hitch line shows that frame's change
        void PollXr() => lastXr = XrText();
        string lastXr = "xr: ?";

        static string FmodText()
        {
            try
            {
                var r = FMODUnity.RuntimeManager.StudioSystem.getCPUUsage(out FMOD.Studio.CPU_USAGE studio, out FMOD.CPU_USAGE core);
                if (r != FMOD.RESULT.OK) return "fmod: " + r;
                return $"fmod: dsp {core.dsp:0.0}%, stream {core.stream:0.0}%, update {core.update:0.0}%, studio {Fields(studio)}";
            }
            catch (Exception e) { return "fmod: " + e.GetType().Name; }
        }

        static string Fields(object o) => string.Join(" ", o.GetType().GetFields(BindingFlags.Public | BindingFlags.Instance).Select(f => $"{f.Name} {f.GetValue(o)}"));

        // ---------------------------------------------------------------- hitch bookkeeping

        sealed class Hitch { public int frame; public float t, ms; public string cause; public double[] loop; }

        sealed class PhaseStats
        {
            public string name; public float start, seconds; public int frames;
            public HitchSampler.Tally tally = new HitchSampler.Tally();
            public double[] loopAll, loopHitch;
            public readonly List<Hitch> hitches = new List<Hitch>();
            public int shotsBy, shotsCounted = -1, haptics, hapticImp, hapticCb;
        }

        readonly List<PhaseStats> phases = new List<PhaseStats>();
        PhaseStats cur;
        // passive mode: the open burst
        readonly List<Hitch> openBurst = new List<Hitch>();
        float nextSecond;
        double[] secondLoop; int secondFrames;

        void BeginPhase(string name)
        {
            if (cur != null) cur.seconds = Time.realtimeSinceStartup - cur.start;
            phase = name;
            cur = new PhaseStats { name = name, start = Time.realtimeSinceStartup };
            phases.Add(cur);
            Log($"PHASE {name} | t={Time.realtimeSinceStartup:0.00}s, scene '{SceneManager.GetActiveScene().name}'");
        }

        void Awake()
        {
            sampler = new HitchSampler(prefix, contentTrace: false);
            timer = new LoopTimer();
            Log("loop timer: " + timer.Install());
            HookHaptics();
            BeginPhase(drive ? "boot" : "session");
            nextSecond = Time.realtimeSinceStartup + 10f;
        }

        void FixedUpdate() { if (sampler != null) sampler.FixedSteps++; }

        // -porttest-slowframe <ms>: every 20 s one frame is made slow on purpose (Thread.Sleep in Update), logged as
        // "SLOWFRAME"; tests whether a single slow frame seeds a burst (the PerfMonitor feedback hypothesis): a burst
        // that follows within 1 s of a SLOWFRAME line would support it, none kills it.
        float slowEvery = 20f, nextSlow = 30f;
        void MaybeSlowFrame()
        {
            float ms = ArgF("-porttest-slowframe", 0f);
            if (ms <= 0f || Time.realtimeSinceStartup < nextSlow) return;
            nextSlow = Time.realtimeSinceStartup + slowEvery;
            Log($"SLOWFRAME {ms:0} ms at t={Time.realtimeSinceStartup:0.00}s frame {Time.frameCount}");
            Thread.Sleep((int)ms);
        }

        void Update()
        {
            if (sampler == null) return;
            MaybeSlowFrame();
            PollXr();
            if (!timer.StillInstalled) Log("loop timer: the player loop was replaced - reinstalled: " + timer.Install());
            if (!sampler.Sample(out var f)) return;
            double[] loop = timer.LastFrame;   // the frame f describes (the loop that ended when this frame began)
            Add(ref cur.loopAll, loop);
            cur.frames++;
            cur.tally.Add(f);
            Add(ref secondLoop, loop); secondFrames++;
            int cb = Interlocked.Exchange(ref hapticCallbacks, 0), imp = Interlocked.Exchange(ref hapticImpulses, 0), fh = Interlocked.Exchange(ref footlongHaptics, 0);
            cur.hapticCb += cb; cur.hapticImp += imp; cur.haptics += fh;
            if (f.ms > HitchSampler.ThresholdMs)
            {
                var h = new Hitch { frame = f.index, t = f.t, ms = f.ms, cause = f.cause, loop = (double[])loop.Clone() };
                cur.hitches.Add(h);
                Add(ref cur.loopHitch, loop);
                Log($"HITCH {phase} | t={f.t:0.00}s frame {f.index} {f.ms:0.0} ms cause {f.cause} ({f.why}) | main {Ms(f.mainMs)} rt {Ms(f.renderMs)} gpu {Ms(f.gpuMs)} fixed {f.fixedSteps} logs {f.logs}" +
                    $" | loop {timer.Top(loop, 6, 0.5)} (loop total {loop.Sum():0.0}) | {lastXr} | haptics: game {fh}, native callbacks {cb}, impulses {imp} | {FmodText()}" +
                    (f.gameLogs.Length > 0 ? " | game logs: " + f.gameLogs : "") + (Debug.isDebugBuild ? MarkerText(f) : ""));
                Burst(h);
            }
            else if (openBurst.Count > 0 && f.index - openBurst[openBurst.Count - 1].frame > 8) CloseBurst();
            if (!drive && Time.realtimeSinceStartup >= nextSecond)
            {
                nextSecond = Time.realtimeSinceStartup + 10f;
                Log($"SECOND (10 s) {secondFrames} frames, loop mean per frame: {timer.Top(Scale(secondLoop, 1.0 / System.Math.Max(1, secondFrames)), 6, 0.2)}");
                secondLoop = null; secondFrames = 0;
            }
        }

        // the sampler's own Describe() carries the development player's top markers at its end
        string MarkerText(in HitchSampler.Frame f)
        {
            string d = sampler.Describe(f);
            int i = d.IndexOf(" | top markers:", StringComparison.Ordinal);
            return i >= 0 ? d.Substring(i) : "";
        }

        void Burst(Hitch h)
        {
            if (openBurst.Count > 0 && h.frame - openBurst[openBurst.Count - 1].frame > 8) CloseBurst();
            openBurst.Add(h);
        }

        void CloseBurst()
        {
            if (openBurst.Count >= 5) Log("BURST " + DescribeBurst(openBurst));
            openBurst.Clear();
        }

        string DescribeBurst(List<Hitch> b)
        {
            double[] sum = null;
            foreach (var h in b) Add(ref sum, h.loop);
            var gaps = b.Zip(b.Skip(1), (x, y) => y.frame - x.frame).ToList();
            int other = b.Count(h => h.cause == "other");
            return $"t={b[0].t:0.00}..{b[b.Count - 1].t:0.00}s frames {b[0].frame}..{b[b.Count - 1].frame}: {b.Count} hitches ({other} other), " +
                   $"ms min {b.Min(h => h.ms):0} mean {b.Average(h => h.ms):0} max {b.Max(h => h.ms):0}, frame gaps {(gaps.Count > 0 ? $"{gaps.Min()}-{gaps.Max()} (mean {gaps.Average():0.0})" : "-")}" +
                   $" | loop time in the burst's hitch frames, mean per hitch: {timer.Top(Scale(sum, 1.0 / b.Count), 6, 0.5)}";
        }

        static bool IsUserSignature(List<Hitch> b)
        {
            if (b.Count < 10) return false;
            var big = b.Where(h => h.ms >= 35f && h.cause == "other").ToList();
            if (big.Count < 10) return false;
            var gaps = big.Zip(big.Skip(1), (x, y) => y.frame - x.frame).ToList();
            return gaps.Count(g => g >= 2 && g <= 8) >= gaps.Count * 0.8;
        }

        static List<List<Hitch>> Bursts(List<Hitch> hs)
        {
            var res = new List<List<Hitch>>();
            foreach (var h in hs)
            {
                if (res.Count == 0 || h.frame - res[res.Count - 1].Last().frame > 8) res.Add(new List<Hitch>());
                res[res.Count - 1].Add(h);
            }
            return res.Where(b => b.Count >= 5).ToList();
        }

        static void Add(ref double[] acc, double[] v)
        {
            if (v == null || v.Length == 0) return;
            if (acc == null || acc.Length != v.Length) acc = new double[v.Length];
            for (int i = 0; i < v.Length; i++) acc[i] += v[i];
        }

        static double[] Scale(double[] v, double k) => v == null ? new double[0] : v.Select(x => x * k).ToArray();
        static string Ms(double v) => double.IsNaN(v) ? "n/a" : v.ToString("0.0");

        void LateUpdate()
        {
            if (!driving) return;
            try
            {
                if (Pause.IsPaused) { Pause.BlockPauseUnpause = false; Pause.ForceUnpauseGame(); Log("game was paused - unpaused"); }
                Pause.BlockPauseUnpause = true;   // the game unblocks 2 s after a load; keep it held
            }
            catch (Exception) { }
        }

        void OnApplicationQuit()
        {
            CloseBurst();
            if (!drive) Summaries(final: true);
        }

        // ---------------------------------------------------------------- summaries

        void Summaries(bool final)
        {
            if (cur != null) cur.seconds = Time.realtimeSinceStartup - cur.start;
            bool reproduced = false;
            foreach (var p in phases)
            {
                var bursts = Bursts(p.hitches);
                bool sig = bursts.Any(IsUserSignature);
                reproduced |= sig;
                Log($"SUMMARY {p.name} | {p.seconds:0} s, {p.frames} frames | {p.tally.Short()} | bursts {bursts.Count}{(sig ? " (USER SIGNATURE)" : "")}" +
                    $" | shots fired by the probe {p.shotsBy}{(p.shotsCounted >= 0 ? $", counted by the challenge {p.shotsCounted}" : "")}" +
                    $" | haptics: game calls {p.haptics}, native callbacks {p.hapticCb}, impulses {p.hapticImp}" +
                    $" | loop ms in hitch frames (sum): {timer.Top(p.loopHitch, 8, 1.0)} | loop ms per frame (mean): {timer.Top(Scale(p.loopAll, 1.0 / System.Math.Max(1, p.frames)), 8, 0.2)}");
                foreach (var b in bursts) Log($"  burst in {p.name}: {DescribeBurst(b)}{(IsUserSignature(b) ? " USER SIGNATURE" : "")}");
            }
            if (drive || final)
                Log($"VERDICT burst {(reproduced ? "reproduced" : "not reproduced")} (signature: >= 10 'other' hitches of >= 35 ms, frame gaps 2-8, in one burst)");
        }

        // ---------------------------------------------------------------- the autopilot

        IEnumerator Start()
        {
            if (!drive) yield break;
            if (XRSettings.isDeviceActive) { Log("a headset is active: the autopilot is desktop only (the loop timer keeps running; use -porttest-loopwatch)"); yield break; }
            yield return WaitForScene(600f);
            driving = true;
            IEnumerator body = Body();
            while (true)
            {
                object c;
                try { if (!body.MoveNext()) break; c = body.Current; }
                catch (Exception e) { Log("FAILED: " + e); break; }
                yield return c;
            }
            try { if (input != null) { input.rightGrip_raw = 0f; input.rightTrigger_raw = 0f; } } catch (Exception) { }
            CloseBurst();
            Summaries(final: true);
            driving = false;
            try { Pause.BlockPauseUnpause = false; } catch (Exception) { }
            if (Has("-porttest-auto")) { yield return Wait(3f); Application.Quit(); }
        }

        static IEnumerator Wait(float seconds)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < seconds) yield return null;
        }

        static bool InTransition()
        {
            try { return FLSceneManager._loadingScreen != null || FLSceneManager.IsLoadingNewScene; } catch (Exception) { return false; }
        }

        IEnumerator WaitForScene(float timeout)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null || InTransition() || Singleton<Footlong.Input>.I == null || SceneSettings.Current == null)
            {
                if (Time.realtimeSinceStartup - t0 > timeout) { Log($"no content scene with a player within {timeout:0} s"); yield break; }
                yield return null;
            }
        }

        static bool InChallengeRange() => SceneManager.GetActiveScene().name.IndexOf("Challenge", StringComparison.OrdinalIgnoreCase) >= 0
                                          || FindAnyObjectByType<Challenge_Manager>() != null;

        int sceneLoads;
        void OnEnable() => SceneManager.sceneLoaded += CountLoad;
        void OnDisable() => SceneManager.sceneLoaded -= CountLoad;
        void CountLoad(Scene s, LoadSceneMode m) { sceneLoads++; if (sampler != null) sampler.ExternalTransition = false; }

        IEnumerator Transition(string[] refs, string phaseName)
        {
            SceneDef target = null; string used = null;
            foreach (var r in refs)
            {
                if (string.IsNullOrEmpty(r)) continue;
                try { if (ExternalReference<SceneDef>.Create(r).TryGetAsset(out target) && target != null) { used = r; break; } }
                catch (Exception e) { Log($"{r}: {e.GetType().Name} {e.Message}"); }
            }
            if (target == null) { Log($"FAIL no SceneDef for {string.Join(" / ", refs)}"); yield break; }
            BeginPhase(phaseName);
            int loads0 = sceneLoads; float t0 = Time.realtimeSinceStartup;
            sampler.ExternalTransition = true;
            _ = FLSceneManager.SceneTransitionAsync(target, keepPlayerState: false, keepPlayerHealth: false);
            while (sceneLoads == loads0)
            {
                if (Time.realtimeSinceStartup - t0 > 240f) { sampler.ExternalTransition = false; Log($"FAIL {used}: no scene activated within 240 s"); yield break; }
                yield return null;
            }
            sampler.ExternalTransition = false;
            yield return WaitForScene(120f);
            Log($"{used} ready after {Time.realtimeSinceStartup - t0:0.00} s: scene '{SceneManager.GetActiveScene().name}'");
            DesktopRig.Apply(Singleton<Player>.I);
            yield return Wait(3f);
        }

        IEnumerator Body()
        {
            DesktopRig.Apply(Singleton<Player>.I);
            if (Has("-porttest-challenge-both"))
            {
                yield return Transition(SmallRefs, "small range load");
                BeginPhase("small range idle");
                yield return Wait(20f);
            }
            string sceneArg = Arg("-porttest-challenge-scene");
            if (sceneArg != null || Has("-porttest-challenge-both") || !InChallengeRange())
                yield return Transition(sceneArg != null ? new[] { sceneArg } : LargeRefs, "range load");
            var manager = FindAnyObjectByType<Challenge_Manager>();
            if (manager == null) { Log($"FAIL no Challenge_Manager in scene '{SceneManager.GetActiveScene().name}'"); yield break; }

            BeginPhase("idle");
            yield return Wait(20f);

            // ---- the challenge
            string want = Arg("-porttest-challenge-id") ?? "IPSCAdvance";
            int mode = (int)ArgF("-porttest-challenge-mode", 1f);
            var defs = (manager.Challenges ?? new ChallengeDefinition[0]).Where(d => d != null).ToList();
            Log($"challenges in the manager ({defs.Count}): {string.Join(", ", defs.Select(d => d.name + (d.isIpsec ? " [ipsc]" : "")))}");
            var def = defs.FirstOrDefault(d => string.Equals(d.name, want, StringComparison.OrdinalIgnoreCase))
                      ?? defs.FirstOrDefault(d => d.name.IndexOf(want, StringComparison.OrdinalIgnoreCase) >= 0)
                      ?? defs.FirstOrDefault(d => d.isIpsec);
            if (def == null) { Log("FAIL no challenge to run"); yield break; }
            BeginPhase("setup");
            Log($"challenge {def.name} (ipsc {def.isIpsec}), mode {mode}");
            var panel = FindObjectsByType<ChallengeSelectionPanel>(FindObjectsInactive.Include, FindObjectsSortMode.None).FirstOrDefault();
            bool viaPanel = false;
            if (panel != null)
            {
                try { panel.UpdateChallenge(def, def.isIpsec ? mode : 1); viaPanel = true; }
                catch (Exception e) { Log("ChallengeSelectionPanel.UpdateChallenge threw " + e.GetType().Name + ": " + e.Message); }
                yield return Wait(2f);
                if (viaPanel)
                {
                    try { panel.StartChallenge(); Log("started through ChallengeSelectionPanel.StartChallenge()"); }
                    catch (Exception e) { viaPanel = false; Log("ChallengeSelectionPanel.StartChallenge threw " + e.GetType().Name + ": " + e.Message); }
                }
            }
            if (!viaPanel)
            {
                manager.StartChallenge(def, def.isIpsec ? mode : -1);
                Log("started through Challenge_Manager.StartChallenge(def, mode) (no usable selection panel)");
            }
            yield return Wait(8f);
            if (!InChallengeRange()) yield return WaitForScene(240f);   // a challenge in another scene loads it

            // ---- start: the hand panel's hold event
            BeginPhase("start");
            var psc = FindObjectsByType<PracticalShootingChallenge>(FindObjectsInactive.Include, FindObjectsSortMode.None).FirstOrDefault(c => c.challengeDefinition == def);
            if (psc != null)
            {
                var hp = psc.GetComponentInChildren<PracticalChallengeHandPanel>(true);
                if (hp != null && hp.OnSuccessfulHold != null) { hp.OnSuccessfulHold.Invoke(); Log("hand panel OnSuccessfulHold invoked"); }
                yield return Wait(1f);
                if (!psc.running) { psc.StartChallenge(); Log("not running after the hand panel event: PracticalShootingChallenge.StartChallenge() called"); }
                Log($"challenge running {psc.running}");
            }
            else Log("no PracticalShootingChallenge for this definition (not an IPSC course): firing at whatever targets the scene has");
            yield return GrabLoadedG17();

            // ---- run
            BeginPhase("run");
            float runFor = ArgF("-porttest-challenge-seconds", 180f), tEnd = Time.realtimeSinceStartup + runFor;
            var targets = Targets(psc);
            Log($"{targets.Count} targets");
            int ti = 0;
            while (Time.realtimeSinceStartup < tEnd)
            {
                if (gun == null || hand == null || !hand.IsHoldingSomething) { Log("the gun is no longer held - regrabbing"); yield return GrabLoadedG17(); if (gun == null) break; }
                Transform tgt = targets.Count > 0 ? targets[(ti++ / 2) % targets.Count] : null;
                Vector3 aim = tgt != null ? tgt.position + Vector3.up * 0.3f : head.position + head.forward * 10f;
                head.rotation = Quaternion.LookRotation(aim - head.position, Vector3.up);
                yield return PoseMuzzle(aim, 20);
                input.rightTrigger_raw = 1f;
                for (int k = 0; k < 4; k++) yield return null;
                input.rightTrigger_raw = 0f;
                cur.shotsBy++;
                if (cur.shotsBy % 8 == 0) Reload();
                yield return Wait(0.2f);
            }
            if (psc != null) { try { cur.shotsCounted = (int)typeof(PracticalShootingChallenge).GetField("shotsFired", Any).GetValue(psc); } catch (Exception) { } }

            // ---- hold, not firing
            BeginPhase("hold");
            yield return Wait(30f);

            // ---- end
            BeginPhase("end");
            if (psc != null) { psc.EndChallenge(); Log("PracticalShootingChallenge.EndChallenge() called"); }
            input.rightGrip_raw = 0f;
            yield return Wait(15f);
            if (gunGo != null) Destroy(gunGo);
        }

        static List<Transform> Targets(PracticalShootingChallenge psc)
        {
            IEnumerable<Component> cs;
            if (psc != null)
                cs = psc.GetComponentsInChildren<ComplexTarget>().Cast<Component>()
                    .Concat(psc.GetComponentsInChildren<PopTarget>()).Concat(psc.GetComponentsInChildren<BreakableProp>());
            else
                cs = FindObjectsByType<ComplexTarget>(FindObjectsSortMode.None).Cast<Component>().Concat(FindObjectsByType<PopTarget>(FindObjectsSortMode.None));
            var head = Singleton<Player>.I.Head;
            return cs.Where(c => c != null).Select(c => c.transform)
                     .OrderBy(t => head != null ? Vector3.Distance(t.position, head.position) : 0f).ToList();
        }

        // ---------------------------------------------------------------- the gun (as RecompShowcaseFire / HitchProbe)

        InteractionHand hand;
        Transform ctrl, ctrlParent, muzzle, head;
        Footlong.Input input;
        GameObject gunGo;
        FirearmBase gun;
        Magazine mag;
        ItemDef roundDef;

        static ItemDef FindItem(string exact, string partial)
        {
            ItemDef p = null;
            foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
            {
                if (d == null) continue;
                if (string.Equals(d.name, exact, StringComparison.OrdinalIgnoreCase)) return d;
                if (p == null && partial != null && d.name.IndexOf(partial, StringComparison.OrdinalIgnoreCase) >= 0) p = d;
            }
            return p;
        }

        void Reload()
        {
            try
            {
                if (mag != null && roundDef != null) mag.LoadWithRound(roundDef);
                if (gun != null && roundDef != null) gun.LoadAllChambers(new RoundData(roundDef));
            }
            catch (Exception e) { Log("reload threw " + e.GetType().Name + " " + e.Message); }
        }

        IEnumerator GrabLoadedG17()
        {
            var player = Singleton<Player>.I;
            var cam = player.Head != null ? player.Head.GetComponent<Camera>() : Camera.main;
            head = cam != null ? cam.transform : player.Head;
            var gunDef = FindItem("G17Gen3", "G17");
            var magDef = FindItem("GPistol_9mm_17rd_Magazine", "9mm_17rd");
            roundDef = FindItem("Round_9x19mm_FMJ_115gr", "9x19mm_FMJ");
            hand = FindObjectsByType<InteractionHand>(FindObjectsInactive.Include, FindObjectsSortMode.None).FirstOrDefault(h => h.xrHand == Footlong.Input.XRHand.Right);
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            ctrl = driver == null ? null : (Transform)typeof(HandTrackingDriver).GetField("rightController", BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(driver);
            input = Singleton<Footlong.Input>.I;
            if (gunDef == null || hand == null || ctrl == null || input == null || head == null) { Log($"cannot grab: gun {gunDef != null}, hand {hand != null}, controller {ctrl != null}, input {input != null}, head {head != null}"); gun = null; yield break; }
            if (PCVRPlatform.ControllerPoseOverride == null)
                PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var pp) ? pp : (Pose?)null;
            ctrlParent = ctrl.parent;
            if (gunGo != null) Destroy(gunGo);
            var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
            if (fwd.sqrMagnitude < 0.5f) fwd = Vector3.forward;
            var pos = head.position + fwd * 0.45f + Vector3.down * 0.35f;
            gunGo = Items.SpawnItem(gunDef, pos, Quaternion.LookRotation(fwd));
            gun = gunGo != null ? gunGo.GetComponentInChildren<FirearmBase>() : null;
            if (gun == null) { Log("no firearm spawned"); yield break; }
            var kin = gunGo.GetComponentsInChildren<Rigidbody>(true).ToDictionary(rb => rb, rb => rb.isKinematic);
            foreach (var rb in kin.Keys) rb.isKinematic = true;
            try
            {
                if (magDef != null && roundDef != null)
                {
                    var magGo = Items.SpawnItem(magDef, pos, Quaternion.identity);
                    mag = magGo != null ? magGo.GetComponentInChildren<Magazine>() : null;
                    if (mag != null)
                    {
                        mag.LoadWithRound(roundDef);
                        var well = gun.GetMagazineWell(0);
                        if (well == null || !well.TryInsertMagazine(mag, 1f, skipAudio: true)) { Log("magazine not inserted"); Destroy(magGo); mag = null; }
                    }
                }
                if (roundDef != null) gun.LoadAllChambers(new RoundData(roundDef));
            }
            catch (Exception e) { Log("loading threw " + e.GetType().Name + " " + e.Message); }
            var interactable = gunGo.GetComponentInChildren<Interactable>();
            Transform grip = interactable != null && interactable.GrabPoints != null && interactable.GrabPoints.Count > 0 ? interactable.GrabPoints[0].transform : gunGo.transform;
            input.rightGrip_raw = 0f;
            for (int i = 0; i < 135; i++)
            {
                if (i == 90) input.rightGrip_raw = 1f;
                if (hand.IsHoldingSomething && i > 90) break;
                SetController(grip.position - (hand.transform.position - ctrl.position), grip.rotation);
                yield return null;
            }
            foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
            muzzle = null;
            try { var b = gun.GetBarrels(); if (b != null && b.Length > 0) muzzle = b[0].MuzzleTransform; } catch (Exception) { }
            if (muzzle == null) muzzle = gun.transform;
            Log($"G17 held {hand.IsHoldingSomething}, magazine {(mag != null ? "in" : "none")}");
        }

        void SetController(Vector3 worldPos, Quaternion worldRot)
        {
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                ctrlParent != null ? ctrlParent.InverseTransformPoint(worldPos) : worldPos,
                ctrlParent != null ? Quaternion.Inverse(ctrlParent.rotation) * worldRot : worldRot);
        }

        // the bore toward the aim point, muzzle 0.44 m ahead of the eye and 3 cm under it (RecompShowcaseFire.PoseAim)
        IEnumerator PoseMuzzle(Vector3 aimPoint, int frames)
        {
            if (muzzle == null || ctrl == null || head == null) yield break;
            for (int i = 0; i < frames; i++)
            {
                var dir = (aimPoint - head.position).normalized;
                var p = head.position + dir * 0.44f - head.up * 0.03f;
                var r = Quaternion.LookRotation(dir, head.up);
                var relRot = Quaternion.Inverse(ctrl.rotation) * muzzle.rotation;
                var relPos = Quaternion.Inverse(ctrl.rotation) * (muzzle.position - ctrl.position);
                var wantRot = r * Quaternion.Inverse(relRot);
                var wantPos = p - wantRot * relPos;
                SetController(Vector3.Lerp(ctrl.position, wantPos, 0.5f), Quaternion.Slerp(ctrl.rotation, wantRot, 0.5f));
                yield return null;
            }
        }
    }

    // A timestamp before every subsystem of every PlayerLoop phase (and one after each phase's last): each frame's
    // main-thread time charged to the subsystem that was running, in a release player. The interval after
    // PostLateUpdate's last subsystem runs until the next frame's first stamp ("PostLateUpdate (after)": time outside
    // the player loop). Cost: two Stopwatch reads per subsystem (~150 per frame).
    public sealed class LoopTimer
    {
        public struct Stamp { }
        static readonly double TickMs = 1000.0 / Stopwatch.Frequency;
        readonly List<string> names = new List<string>();
        long[] acc = new long[0];
        double[] lastFrame = new double[0];
        int curIdx = -1; long last;
        int boundaryFrame = -1, installFrame = -1;

        public double[] LastFrame => lastFrame;
        public bool StillInstalled => installFrame < 0 || Time.frameCount - installFrame < 3 || Time.frameCount - boundaryFrame < 3;

        public string Install()
        {
            var loop = PlayerLoop.GetCurrentPlayerLoop();
            if (loop.subSystemList == null) return "no player loop";
            names.Clear();
            var top = loop.subSystemList;
            for (int p = 0; p < top.Length; p++)
            {
                var ph = top[p];
                string pn = ph.type != null ? ph.type.Name : "phase" + p;
                var subs = ph.subSystemList ?? new PlayerLoopSystem[0];
                var list = new List<PlayerLoopSystem>(subs.Length * 2 + 1);
                foreach (var s in subs)
                {
                    if (s.type == typeof(Stamp)) continue;
                    list.Add(Make(Register(pn + "." + (s.type != null ? s.type.Name : "?"))));
                    list.Add(s);
                }
                list.Add(Make(Register(pn + " (after)")));
                ph.subSystemList = list.ToArray();
                top[p] = ph;
            }
            loop.subSystemList = top;
            acc = new long[names.Count];
            lastFrame = new double[names.Count];
            curIdx = -1;
            PlayerLoop.SetPlayerLoop(loop);
            installFrame = Time.frameCount;
            return $"{names.Count} stamps in {top.Length} phases ({string.Join(", ", top.Select(t => t.type != null ? t.type.Name : "?"))})";
        }

        int Register(string n) { names.Add(n); return names.Count - 1; }

        PlayerLoopSystem Make(int idx) => new PlayerLoopSystem { type = typeof(Stamp), updateDelegate = () => Hit(idx) };

        void Hit(int idx)
        {
            long now = Stopwatch.GetTimestamp();
            if (curIdx >= 0 && curIdx < acc.Length) acc[curIdx] += now - last;
            if (idx == 0)
            {
                var f = new double[acc.Length];
                for (int i = 0; i < acc.Length; i++) { f[i] = acc[i] * TickMs; acc[i] = 0; }
                lastFrame = f;
                boundaryFrame = Time.frameCount;
            }
            curIdx = idx; last = now;
        }

        public string Top(double[] v, int n, double minMs)
        {
            if (v == null || v.Length == 0) return "-";
            var items = Enumerable.Range(0, System.Math.Min(v.Length, names.Count)).Where(i => v[i] >= minMs).OrderByDescending(i => v[i]).Take(n)
                .Select(i => $"{names[i]} {v[i]:0.0}").ToList();
            return items.Count > 0 ? string.Join(", ", items) : "-";
        }
    }
}
