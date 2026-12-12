using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.FirearmModules;
using Footlong.Platforms;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace PortTest
{
    // -porttest-hitch (wp-hitch): where do the hitches after a scene load come from - first-use shader / pipeline
    // creation, GC, or asset loading? Desktop run, no headset (run_boot.py's default), started in the Hub:
    //   python _analysis/work/hitch/tools/run_hitch.py cold|warm   (or run_boot.py --scene-ref extref://footlong.base/SceneDef_Hub
    //   --seconds 900 --extra "-porttest-hitch")
    // A fixed tour, run twice in ONE process; each pass visits
    //   hub (load, look, gun) -> range = SceneDef_Sandbox_IndoorRange (load, look, gun) -> hub-again (load, look, gun)
    //   load  pass 1: the boot's own load into the Hub (from the first frame: content init + logo screens are in it);
    //         otherwise FLSceneManager.SceneTransitionAsync(scene, false, false) (pass 2 starts with Hub -> Hub);
    //         the phase ends 3 s after the new scene is activated and the loading screen is gone.
    //   look  the head camera turns through 360 degrees level, then 360 degrees looking 30 degrees down (12 s), 1 s hold.
    //   gun   a G17 (G17Gen3, magazine GPistol_9mm_17rd_Magazine, Round_9x19mm_FMJ_115gr; nearest name match otherwise)
    //         is spawned, loaded and chambered (as GunAutopilot), taken with the right hand (as HeldItemPerfProbe's
    //         direct mode), aimed at the nearest wall 3-25 m away and fired 6 times (muzzle flash, impact decal,
    //         casing, sound), 3 s to settle, dropped and destroyed.
    // The second pass is the control: first-use shader / pipeline hitches should not come back there; GC and loading
    // hitches do. Every frame is sampled with HitchSampler (release-player proxies: GraphicsStateCollection trace,
    // GC counts, scene activation / transition, the game's content-trace load logs, texture / buffer uploads); a frame
    // over -porttest-hitch-ms (default 20) logs "[PortTest] hitch: HITCH <phase> | <detail>".
    // Frames attributed to "loading" because a scene is being activated or a transition is in progress are the
    // loading screen's; the verdict looks at the other hitches ("in-play"). Final lines:
    //   [PortTest] hitch: SUMMARY phase | pass | frames>20ms | worst ms | attributed: shader X ms, gc Y ms, loading Z ms, other W ms | ...
    //   [PortTest] hitch: TOTAL pass N ...  and  [PortTest] hitch: VERDICT ...
    // Verdict rule (in-play hitches only; S/G/L = shader / gc / loading ms, H = all in-play hitch ms, n = counts):
    //   a cause counts if it is >= 25 % of H1 and: shader nS2 <= 25 % of nS1 (first use: gone on the second pass);
    //   gc / loading G2 (L2) >= 50 % of G1 (L1) (recurs). DOMINANT = the largest that counts, ALSO = the others;
    //   NONE if H1 < 100 ms; MIXED if none counts. In a release player (no PSO trace) S = pass-1 "other" hitches
    //   that vanish in pass 2 ("SHADER-SUSPECTED"; FIRST-USE line); tools/compare_hitch.py separates pipeline
    //   compilation (depends on the disk caches: cold >> warm) from other first-use costs (same cold and warm).
    // Cold vs warm on-disk caches is a property of the run, not of the pass: the probe logs whether Unity's
    // vulkan_pso_cache.bin existed at start and which driver cache folder is in use (run_hitch.py makes both cold).
    // The game's pause on focus loss is blocked while the probe runs (Pause.BlockPauseUnpause). With -porttest-auto the
    // player quits 3 s after the verdict.
    [DefaultExecutionOrder(-31000)]
    public sealed class HitchProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        static readonly string[] HubRefs = { "extref://footlong.base/SceneDef_Hub" };
        static readonly string[] RangeRefs = { "extref://footlong.base/SceneDef_Sandbox_IndoorRange", "extref://footlong.base/Scene/Sandbox_IndoorRange" };

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-hitch") < 0) return;
            var go = new GameObject("PortTest.HitchProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<HitchProbe>();
        }

        static void Log(string s) => Debug.Log("[PortTest] hitch: " + s);
        static bool Has(string a) => Array.IndexOf(Environment.GetCommandLineArgs(), a) >= 0;

        HitchSampler sampler;
        string phase = "boot";
        int pass = 1;
        readonly List<(string phase, int pass)> order = new List<(string, int)>();
        readonly Dictionary<(string, int), HitchSampler.Tally> tallies = new Dictionary<(string, int), HitchSampler.Tally>();
        readonly Dictionary<(string, int), (double ms, int n)> loadScreen = new Dictionary<(string, int), (double, int)>();
        readonly Dictionary<(string, int), float> phaseStart = new Dictionary<(string, int), float>(), phaseSeconds = new Dictionary<(string, int), float>();
        bool running = true;
        int sceneLoads;

        void Awake()
        {
            // from the first frame: pass 1's Hub load is the boot's own load
            sampler = new HitchSampler("[PortTest] hitch: ", contentTrace: true);
            // the boot (logo screens, content init, the first load) is loading-screen time until the first content
            // scene is activated, as a transition's is
            sampler.ExternalTransition = true;
            BeginPhase("hub load", 1);
            SceneManager.sceneLoaded += (s, m) => { sceneLoads++; if (sampler != null) sampler.ExternalTransition = false; };
        }

        void BeginPhase(string name, int p)
        {
            if (order.Count > 0) { var last = order[order.Count - 1]; phaseSeconds[last] = Time.realtimeSinceStartup - phaseStart[last]; }
            phase = name; pass = p;
            var key = (name, p);
            if (!tallies.ContainsKey(key)) { tallies[key] = new HitchSampler.Tally(); loadScreen[key] = (0, 0); order.Add(key); }
            phaseStart[key] = Time.realtimeSinceStartup;
            Log($"PHASE {name} | pass {p} | t={Time.realtimeSinceStartup:0.00}s, traced PSOs {HitchSampler.TracedStates}, variants {HitchSampler.TracedVariants}, GC collections {TotalGc()}");
        }

        static int TotalGc() { int n = 0; for (int g = 0; g <= GC.MaxGeneration; g++) n += GC.CollectionCount(g); return n; }

        void FixedUpdate() { if (sampler != null) sampler.FixedSteps++; }

        void Update()
        {
            if (sampler == null || !running) return;
            bool warming = ShaderWarmup.Active || PostLoadHold.Holding;   // behind black: loading-screen frames
            if (warming) sampler.ExternalTransition = true;          // the warm-up screen is a loading screen
            else if (wasWarming) sampler.ExternalTransition = false;
            wasWarming = warming;
            if (!sampler.Sample(out var f)) return;
            var key = (phase, pass);
            tallies[key].Add(f);
            if (f.ms > HitchSampler.ThresholdMs)
            {
                if (f.cause == "loading" && (f.activation || f.transition)) { var ls = loadScreen[key]; loadScreen[key] = (ls.ms + f.ms, ls.n + 1); }
                Log($"HITCH {phase} | pass {pass} | {sampler.Describe(f)}");
            }
        }

        void LateUpdate()
        {
            if (!running) return;
            try
            {
                if (Pause.IsPaused) { Pause.BlockPauseUnpause = false; Pause.ForceUnpauseGame(); Log("game was paused - unpaused"); }
                Pause.BlockPauseUnpause = true;   // the game unblocks 2 s after a load (UnblockPausingAfterABit); keep it held
            }
            catch (Exception) { }
        }

        // ---------------------------------------------------------------- the tour

        IEnumerator Start()
        {
            LogCaches();
            if (UnityEngine.XR.XRSettings.isDeviceActive) Log("headset active: the head and hands are driven by it - run without a headset (run_boot.py default)");
            // pass 1, hub load = the boot (initial scene from -porttest-scene-ref; the Hub expected)
            yield return WaitForScene(600f);
            if (!running) yield break;
            // -porttest-shader-warmup force (efficacy runs): ShaderWarmup runs at this first scene activation; the tour
            // starts after it (its frames are loading-screen frames: black view + panel)
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-shader-warmup") >= 0)
            {
                float w0 = Time.realtimeSinceStartup;
                while (!ShaderWarmup.Finished && Time.realtimeSinceStartup - w0 < 900f) yield return null;
                Log($"shader warm-up finished {Time.realtimeSinceStartup - w0:0.0} s after the first scene was ready ({(ShaderWarmup.Finished ? "done" : "TIMEOUT")})");
            }
            if (!IsHub())
            {
                Log($"the first scene is '{SceneManager.GetActiveScene().name}', not the Hub: loading the Hub as pass 1's hub load");
                yield return Transition(HubRefs, "hub load", 1);
            }
            else yield return Settle();
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-hitch-wo") >= 0)
            {
                BeginPhase("workorder measurement", 1);
                yield return MeasureWorkOrders();
                BeginPhase("hub load", 1);   // back to the tour's phase (the measurement's frames stay in their own row)
            }
            for (int p = 1; p <= 2 && running; p++)
            {
                if (p == 2) yield return Transition(HubRefs, "hub load", 2);
                yield return Visit("hub", p);
                yield return Transition(RangeRefs, "range load", p);
                yield return Visit("range", p);
                yield return Transition(HubRefs, "hub-again load", p);
                yield return Visit("hub-again", p);
            }
            Finish();
        }

        static bool IsHub() => SceneManager.GetActiveScene().name.IndexOf("Hub", StringComparison.OrdinalIgnoreCase) >= 0;

        static bool InTransition()
        {
            try
            {
                if (FLSceneManager._loadingScreen != null) return true;
                var f = typeof(FLSceneManager).GetProperty("_loadingScene", Any);
                object v = f != null ? f.GetValue(null) : typeof(FLSceneManager).GetField("_loadingScene", Any)?.GetValue(null);
                return v != null;
            }
            catch (Exception) { return false; }
        }

        IEnumerator WaitForScene(float timeout)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null || InTransition() || Singleton<Footlong.Input>.I == null)
            {
                if (Time.realtimeSinceStartup - t0 > timeout) { Log($"FAIL no content scene with a player within {timeout:0} s - stopping"); Finish(); yield break; }
                yield return null;
            }
        }

        // 3 s after the scene is in (the "first seconds after a load" the user saw), with the desktop rig applied
        IEnumerator Settle()
        {
            DesktopRig.Apply(Singleton<Player>.I);
            float end = Time.realtimeSinceStartup + 3f;
            while (Time.realtimeSinceStartup < end) yield return null;
        }

        IEnumerator Transition(string[] refs, string phaseName, int p)
        {
            SceneDef target = null; string used = null;
            foreach (var r in refs)
            {
                try { if (ExternalReference<SceneDef>.Create(r).TryGetAsset(out target) && target != null) { used = r; break; } }
                catch (Exception e) { Log($"{r}: {e.GetType().Name} {e.Message}"); }
            }
            if (target == null) { Log($"FAIL no SceneDef for {string.Join(" / ", refs)} - stopping"); Finish(); yield break; }
            BeginPhase(phaseName, p);
            int loads0 = sceneLoads;
            float t0 = Time.realtimeSinceStartup;
            sampler.ExternalTransition = true;
            _ = FLSceneManager.SceneTransitionAsync(target, keepPlayerState: false, keepPlayerHealth: false);
            while (sceneLoads == loads0)
            {
                if (Time.realtimeSinceStartup - t0 > 240f) { sampler.ExternalTransition = false; Log($"FAIL {used}: no scene activated within 240 s - stopping"); Finish(); yield break; }
                yield return null;
            }
            sampler.ExternalTransition = false;
            float activated = Time.realtimeSinceStartup - t0;
            yield return WaitForScene(120f);
            if (!running) yield break;
            Log($"{phaseName} pass {p}: {used} activated after {activated:0.00} s, scene '{SceneManager.GetActiveScene().name}' ready after {Time.realtimeSinceStartup - t0:0.00} s");
            yield return Settle();
        }

        IEnumerator Visit(string scene, int p)
        {
            if (!running) yield break;
            BeginPhase(scene + " look", p);
            yield return Look();
            if (!running) yield break;
            BeginPhase(scene + " gun", p);
            yield return Gun();
        }

        // ---------------------------------------------------------------- look around

        IEnumerator Look()
        {
            var player = Singleton<Player>.I;
            var head = player != null ? player.Head : null;
            if (head == null) { Log("look: no Player.Head"); yield break; }
            var start = head.localRotation;
            float yaw0 = start.eulerAngles.y;
            foreach (float pitch in new[] { 0f, 30f })
            {
                float t0 = Time.realtimeSinceStartup;
                while (true)
                {
                    float k = (Time.realtimeSinceStartup - t0) / 6f;
                    if (k > 1f) k = 1f;
                    head.localRotation = Quaternion.Euler(pitch, yaw0 + 360f * k, 0f);
                    if (k >= 1f) break;
                    yield return null;
                }
            }
            head.localRotation = Quaternion.Euler(0f, yaw0, 0f);
            float end = Time.realtimeSinceStartup + 1f;
            while (Time.realtimeSinceStartup < end) yield return null;
        }

        // ---------------------------------------------------------------- G17 at a wall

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

        int shots;
        string cacheLabel = "unknown";
        bool wasWarming;

        // ---------------------------------------------------------------- -porttest-hitch-wo
        // WorkOrderManager.delayedLoad (every scene, WaitForSeconds(1) after the manager starts / the scene loads) ->
        // ReloadWorkorders: for each WorkOrderDefinition, Load() -> Save() -> SaveData.SaveImmediate() (IsDirty = true;
        // scope.Save(immediate: true): JObject.FromObject + JsonConvert.SerializeObject + gzip + file write of the whole
        // WorkOrderSaveData) and UpdateWorkorderUIImmediate() (OnWorkOrdersChanged). Machine code: Load 0x4EC962C calls
        // Save 0x4ECB6EC unconditionally; Save calls SaveImmediate 0x4C2AEE4, which passes immediate = 1 (mov w1, #1).
        // Measured here in isolation: 5 calls with Log / Warning stack traces ScriptOnly, 5 with None; then 20 x
        // SaveImmediate alone and 20 x UpdateWorkorderUIImmediate alone. Same effect on the save as 10 scene loads.
        IEnumerator MeasureWorkOrders()
        {
            var wom = Singleton<WorkOrderManager>.I;
            if (wom == null) { Log("wo: no WorkOrderManager"); yield break; }
            while (GcSmoothing.Busy) yield return null;   // no manual-GC window during the measurement
            int defs = ContentLoadManager.GetAssetsOfType<WorkOrderDefinition>().Count();
            int logs = 0;
            Application.LogCallback count = (m, s, t) => { if (m == null || !m.StartsWith("[PortTest]")) logs++; };
            Application.logMessageReceived += count;
            var prevLog = Application.GetStackTraceLogType(LogType.Log); var prevWarn = Application.GetStackTraceLogType(LogType.Warning);
            long Heap() { try { return UnityEngine.Profiling.Profiler.GetMonoUsedSizeLong(); } catch (Exception) { return GC.GetTotalMemory(false); } }
            string Run(Action a, int n)
            {
                var ms = new List<double>(); var mb = new List<double>(); var gcs = new List<int>(); var lines = new List<int>();
                for (int i = 0; i < n; i++)
                {
                    logs = 0; long h0 = Heap(); int g0 = TotalGc();
                    var sw = System.Diagnostics.Stopwatch.StartNew();
                    try { a(); } catch (Exception e) { return "threw " + e.GetType().Name + " " + e.Message; }
                    sw.Stop();
                    ms.Add(sw.Elapsed.TotalMilliseconds); mb.Add((Heap() - h0) / 1048576.0); gcs.Add(TotalGc() - g0); lines.Add(logs);
                }
                return $"ms {string.Join(" ", ms.Select(x => x.ToString("0.0")))} (median {ms.OrderBy(x => x).ElementAt(ms.Count / 2):0.0}); heap delta MB {string.Join(" ", mb.Select(x => x.ToString("0.0")))}; " +
                       $"collections {string.Join(" ", gcs)}; log lines {string.Join(" ", lines)}";
            }
            try
            {
                Application.SetStackTraceLogType(LogType.Log, StackTraceLogType.ScriptOnly); Application.SetStackTraceLogType(LogType.Warning, StackTraceLogType.ScriptOnly);
                Log($"wo: {defs} WorkOrderDefinitions; ReloadWorkorders x5, stack traces ScriptOnly: {Run(wom.ReloadWorkorders, 5)}");
            }
            finally { Application.SetStackTraceLogType(LogType.Log, prevLog); Application.SetStackTraceLogType(LogType.Warning, prevWarn); }
            yield return null;
            try
            {
                Application.SetStackTraceLogType(LogType.Log, StackTraceLogType.None); Application.SetStackTraceLogType(LogType.Warning, StackTraceLogType.None);
                Log($"wo: ReloadWorkorders x5, stack traces None (Quest's Log / Warning setting): {Run(wom.ReloadWorkorders, 5)}");
                Log($"wo: SaveData.SaveImmediate x20 (one per definition in ReloadWorkorders): {Run(() => { object sd = wom.SaveData; sd.GetType().GetMethod("SaveImmediate").Invoke(sd, null); }, 20)}");
                Log($"wo: UpdateWorkorderUIImmediate x20 (OnWorkOrdersChanged, one per definition): {Run(wom.UpdateWorkorderUIImmediate, 20)}");
            }
            finally { Application.SetStackTraceLogType(LogType.Log, prevLog); Application.SetStackTraceLogType(LogType.Warning, prevWarn); Application.logMessageReceived -= count; }
            Log($"wo: model: ReloadWorkorders ~= {defs} x (SaveImmediate + UpdateWorkorderUIImmediate) + the definition loop; stack trace setting now Log {prevLog}, Warning {prevWarn}");
            for (int i = 0; i < 30; i++) yield return null;
        }

        IEnumerator Gun()
        {
            var player = Singleton<Player>.I;
            var head = player != null ? player.Head : (Camera.main != null ? Camera.main.transform : null);
            if (player == null || head == null) { Log("gun: no player / head"); yield break; }
            var tracker = Singleton<EventTracker>.I;   // per scene: hooked for this visit only
            UnityEngine.Events.UnityAction<EventTracker.EventType, object, object[]> onEvent = (type, src, data) => { if (type == EventTracker.EventType.Shoot) shots++; };
            try { tracker?.OnEventTracked.AddListener(onEvent); } catch (Exception e) { Log("gun: EventTracker hook failed " + e.GetType().Name); tracker = null; }

            // the wall: nearest static hit 3-25 m away, level from the head, over 24 directions
            Vector3 aimPoint = head.position + Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized * 10f; bool wall = false; float best = float.MaxValue;
            for (int i = 0; i < 24; i++)
            {
                var dir = Quaternion.Euler(0f, i * 15f, 0f) * Vector3.forward;
                foreach (var hit in Physics.RaycastAll(head.position, dir, 25f, ~0, QueryTriggerInteraction.Ignore))
                {
                    if (hit.distance < 3f || hit.distance >= best || hit.rigidbody != null || hit.collider.GetComponentInParent<Player>() != null) continue;
                    best = hit.distance; aimPoint = hit.point; wall = true;
                }
            }
            var flat = Vector3.ProjectOnPlane(aimPoint - head.position, Vector3.up);
            if (flat.sqrMagnitude < 0.01f) flat = Vector3.forward;
            // face it (the impact must be on screen)
            var parentRot = head.parent != null ? head.parent.rotation : Quaternion.identity;
            head.localRotation = Quaternion.Inverse(parentRot) * Quaternion.LookRotation(flat.normalized);
            yield return null;

            var gunDef = FindItem("G17Gen3", "G17");
            var magDef = FindItem("GPistol_9mm_17rd_Magazine", "9mm_17rd");
            var roundDef = FindItem("Round_9x19mm_FMJ_115gr", "9x19mm_FMJ");
            Log($"gun: wall {(wall ? $"{best:0.0} m away at {aimPoint}" : "none found within 25 m (firing 10 m ahead)")}; defs gun {gunDef?.name ?? "MISSING"}, magazine {magDef?.name ?? "MISSING"}, round {roundDef?.name ?? "MISSING"}");
            if (gunDef == null) { tracker?.OnEventTracked.RemoveListener(onEvent); yield break; }
            var fwd = flat.normalized;
            var pos = head.position + fwd * 0.45f + Vector3.down * 0.35f;
            GameObject go = null; FirearmBase gun = null;
            try
            {
                go = Items.SpawnItem(gunDef, pos, Quaternion.LookRotation(fwd));
                gun = go != null ? go.GetComponentInChildren<FirearmBase>() : null;
            }
            catch (Exception e) { Log("gun: spawn threw " + e); }
            if (gun == null) { Log("gun: FAIL no firearm spawned"); if (go != null) Destroy(go); tracker?.OnEventTracked.RemoveListener(onEvent); yield break; }
            var kin = go.GetComponentsInChildren<Rigidbody>(true).ToDictionary(rb => rb, rb => rb.isKinematic);
            foreach (var rb in kin.Keys) rb.isKinematic = true;
            GameObject magGo = null;
            try
            {
                if (magDef != null && roundDef != null)
                {
                    magGo = Items.SpawnItem(magDef, pos, Quaternion.identity);
                    var mag = magGo != null ? magGo.GetComponentInChildren<Magazine>() : null;
                    if (mag != null)
                    {
                        mag.LoadWithRound(roundDef);
                        var well = gun.GetMagazineWell(0);
                        bool inserted = well != null && well.TryInsertMagazine(mag, 1f, skipAudio: true);
                        if (!inserted) Log("gun: magazine not inserted");
                    }
                }
                if (roundDef != null) gun.LoadAllChambers(new RoundData(roundDef));
            }
            catch (Exception e) { Log("gun: loading threw " + e.GetType().Name + " " + e.Message); }

            var hand = FindObjectsByType<InteractionHand>(FindObjectsInactive.Include, FindObjectsSortMode.None).FirstOrDefault(h => h.xrHand == Footlong.Input.XRHand.Right);
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            var ctrl = driver == null ? null : (Transform)typeof(HandTrackingDriver).GetField("rightController", BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(driver);
            var input = Singleton<Footlong.Input>.I;
            if (hand == null || ctrl == null || input == null || UnityEngine.XR.XRSettings.isDeviceActive)
            {
                Log($"gun: FAIL cannot drive the right hand (hand {hand != null}, controller {ctrl != null}, input {input != null}, headset {UnityEngine.XR.XRSettings.isDeviceActive})");
                Destroy(go); tracker?.OnEventTracked.RemoveListener(onEvent); yield break;
            }
            if (PCVRPlatform.ControllerPoseOverride == null)
                PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var pp) ? pp : (Pose?)null;
            var restPose = DesktopRig.HandPoses[Footlong.Input.XRHand.Right];

            // grab (HeldItemPerfProbe.Grab): controller on the first grab point, grip after 90 frames
            var interactable = go.GetComponentInChildren<Interactable>();
            Transform grip = interactable != null && interactable.GrabPoints != null && interactable.GrabPoints.Count > 0 ? interactable.GrabPoints[0].transform : go.transform;
            var parent = ctrl.parent;
            for (int i = 0; i < 135; i++)
            {
                if (i == 90) input.rightGrip_raw = 1f;
                if (hand.IsHoldingSomething && i > 90) break;
                var target = grip.position - (hand.transform.position - ctrl.position);
                DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                    parent != null ? parent.InverseTransformPoint(target) : target,
                    parent != null ? Quaternion.Inverse(parent.rotation) * grip.rotation : grip.rotation);
                yield return null;
            }
            foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
            bool held = hand.IsHoldingSomething;
            Log($"gun: {go.name} held {held} ({hand.HoldingInteractable?.name})");

            // aim: turn the controller until the muzzle points at the wall, the hand 0.45 m ahead of the head
            Transform muzzle = null;
            try { var b = gun.GetBarrels(); if (b != null && b.Length > 0) muzzle = b[0].MuzzleTransform; } catch (Exception) { }
            if (muzzle == null) muzzle = gun.transform;
            for (int i = 0; i < 60 && held; i++)
            {
                var want = (aimPoint - muzzle.position).normalized;
                // half the error per frame: the pose reaches the controller a frame later and the gun follows the hand
                // through its joint, so a full correction would overshoot
                var corr = Quaternion.Slerp(Quaternion.identity, Quaternion.FromToRotation(muzzle.forward, want), 0.5f);
                var handAt = head.position + fwd * 0.45f + Vector3.down * 0.2f + Vector3.Cross(Vector3.up, fwd) * 0.15f;
                var rot = corr * ctrl.rotation;
                DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                    parent != null ? parent.InverseTransformPoint(handAt) : handAt,
                    parent != null ? Quaternion.Inverse(parent.rotation) * rot : rot);
                yield return null;
            }
            float aimErr = Vector3.Angle(muzzle.forward, aimPoint - muzzle.position);
            int shots0 = shots;
            for (int k = 0; k < 6 && held; k++)
            {
                input.rightTrigger_raw = 1f;
                for (int i = 0; i < 12; i++) yield return null;
                input.rightTrigger_raw = 0f;
                for (int i = 0; i < 12; i++) yield return null;
            }
            Log($"gun: aim error {aimErr:0.0} deg, {shots - shots0} Shoot event(s) from 6 trigger pulls");
            float end = Time.realtimeSinceStartup + 3f;
            while (Time.realtimeSinceStartup < end) yield return null;
            input.rightGrip_raw = 0f; input.rightTrigger_raw = 0f;
            for (int i = 0; i < 10; i++) yield return null;
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = restPose;
            if (go != null) Destroy(go);
            yield return null;
            if (magGo != null) Destroy(magGo);   // still there when it was not inside the gun
            try { tracker?.OnEventTracked.RemoveListener(onEvent); } catch (Exception) { }
            end = Time.realtimeSinceStartup + 1f;
            while (Time.realtimeSinceStartup < end) yield return null;
        }

        // ---------------------------------------------------------------- caches and the summary

        void LogCaches()
        {
            try
            {
                string pso = Path.Combine(Application.temporaryCachePath, "vulkan_pso_cache.bin");
                string unity = File.Exists(pso) ? $"present, {new FileInfo(pso).Length} bytes (WARM)" : "absent (COLD)";
                string drvPath = Environment.GetEnvironmentVariable("__GL_SHADER_DISK_CACHE_PATH");
                string drv = string.IsNullOrEmpty(drvPath) ? "default location (%LOCALAPPDATA%/NVIDIA/GLCache; not inspected)"
                    : Directory.Exists(drvPath) ? $"{drvPath}: {Directory.GetFiles(drvPath, "*", SearchOption.AllDirectories).Length} file(s) ({(Directory.GetFiles(drvPath, "*", SearchOption.AllDirectories).Length == 0 ? "COLD" : "WARM")})"
                    : $"{drvPath}: does not exist yet (COLD)";
                cacheLabel = $"Unity PSO cache {(File.Exists(pso) ? "WARM" : "COLD")}, driver cache {(drv.Contains("COLD") ? "COLD" : drv.Contains("WARM") ? "WARM" : "default")}";
                Log($"caches at start: Unity Vulkan PSO cache {pso}: {unity}; NVIDIA driver cache {drv}; graphics {SystemInfo.graphicsDeviceType} '{SystemInfo.graphicsDeviceName}' driver '{SystemInfo.graphicsDeviceVersion}'");
            }
            catch (Exception e) { Log("caches: " + e.GetType().Name + " " + e.Message); }
        }

        void Finish()
        {
            if (!running) return;
            if (order.Count > 0) { var last = order[order.Count - 1]; phaseSeconds[last] = Time.realtimeSinceStartup - phaseStart[last]; }
            running = false;
            try { Pause.BlockPauseUnpause = false; } catch (Exception) { }
            float th = HitchSampler.ThresholdMs;
            Log($"SUMMARY phase | pass | frames>{th:0.#}ms | worst ms | attributed: shader X ms, gc Y ms, loading Z ms, other W ms | in-play loading ms (loading minus loading-screen frames) | frames, seconds, new PSOs, new variants, GC collections");
            foreach (var key in order)
            {
                var t = tallies[key]; var ls = loadScreen[key];
                Log($"SUMMARY {key.Item1} | {key.Item2} | {t.hitches} | {t.worst:0.0} | attributed: shader {t.shaderMs:0.0} ms, gc {t.gcMs:0.0} ms, loading {t.loadingMs:0.0} ms, other {t.otherMs:0.0} ms" +
                    $" | in-play loading {t.loadingMs - ls.ms:0.0} ms | {t.frames} frames, {(phaseSeconds.TryGetValue(key, out var s) ? s : 0f):0.0} s, PSOs +{t.pso}, variants +{t.variants}, GC +{t.gc}");
            }
            var p1 = Totals(1); var p2 = Totals(2);
            foreach (var (p, x) in new[] { (1, p1), (2, p2) })
                Log($"TOTAL pass {p} | in-play hitches {x.n} = {x.h:0.0} ms: shader {x.nS} = {x.s:0.0} ms, gc {x.nG} = {x.g:0.0} ms, loading {x.nL} = {x.l:0.0} ms, other {x.nO} = {x.o:0.0} ms | loading-screen hitches {x.nLs} = {x.ls:0.0} ms | new PSOs {x.pso}, new variants {x.variants}, GC collections {x.gc}");
            // shader: measured (development player with a working trace) or, in a release player, the first-use rule:
            // "other" hitches of pass 1 that do not come back in pass 2 (<= 25 % of pass 1's count) are shader-suspected
            // (pipeline / variant first use; Mono JIT first use would also vanish, but it does not depend on the disk
            // caches: compare a cold and a warm run with tools/compare_hitch.py)
            bool traced = HitchSampler.TraceWorks;
            double s1 = p1.s, s2 = p2.s, o1 = p1.o; int nS1 = p1.nS, nS2 = p2.nS;
            if (!traced && p1.nO > 0 && p2.nO <= 0.25 * p1.nO) { s1 += p1.o; nS1 += p1.nO; s2 += p2.o; nS2 += p2.nO; o1 = 0; }
            if (!traced)
                Log($"FIRST-USE pass 1 'other' {p1.nO} hitches = {p1.o:0.0} ms, pass 2 {p2.nO} = {p2.o:0.0} ms -> {(o1 == 0 && p1.nO > 0 ? "shader-suspected (vanish on pass 2)" : "not first-use")}; " +
                    $"caches at start: {cacheLabel}; pso trace {HitchSampler.TraceState}");
            string kind = traced ? "SHADER" : "SHADER-SUSPECTED";
            var found = new List<(string what, double ms)>();
            if (p1.h >= 100)
            {
                if (s1 >= 0.25 * p1.h && nS2 <= 0.25 * nS1) found.Add(($"{kind} (first use: pass 1 {s1:0.0} ms in {nS1}, pass 2 {nS2} hitches)", s1));
                if (p1.g >= 0.25 * p1.h && p2.g >= 0.5 * p1.g) found.Add(($"GC (recurs: pass 1 {p1.g:0.0} ms in {p1.nG}, pass 2 {p2.g:0.0} ms in {p2.nG})", p1.g));
                if (p1.l >= 0.25 * p1.h && p2.l >= 0.5 * p1.l) found.Add(($"LOADING (recurs: pass 1 {p1.l:0.0} ms in {p1.nL}, pass 2 {p2.l:0.0} ms in {p2.nL})", p1.l));
            }
            string verdict = p1.h < 100 ? $"NONE: pass 1 has only {p1.h:0.0} ms of in-play hitches (< 100 ms)"
                : found.Count == 0 ? "MIXED"
                : "DOMINANT " + found.OrderByDescending(x => x.ms).First().what + (found.Count > 1 ? "; ALSO " + string.Join("; ", found.OrderByDescending(x => x.ms).Skip(1).Select(x => x.what)) : "");
            verdict += $" | pass 1 in-play {p1.h:0.0} ms = {(traced ? "shader" : "shader-suspected")} {Pct(s1, p1.h)}, gc {Pct(p1.g, p1.h)}, loading {Pct(p1.l, p1.h)}, other {Pct(o1, p1.h)}; pass 2 {p2.h:0.0} ms";
            Log("VERDICT " + verdict + $" | rule: a cause counts if it is >= 25% of pass-1 in-play hitch ms (H1 >= 100 ms) and shader: pass-2 count <= 25% of pass 1, gc/loading: pass-2 ms >= 50% of pass 1; dominant = the largest; " +
                $"release player: shader = measured 0 + pass-1 'other' that vanishes in pass 2; in-play = without loading-screen frames; caches {cacheLabel}");
            Log("done");
            sampler?.Dispose(); sampler = null;
            if (Has("-porttest-auto")) StartCoroutine(QuitSoon());
        }

        static string Pct(double a, double b) => b > 0 ? $"{100 * a / b:0}%" : "-";

        (int n, double h, int nS, double s, int nG, double g, int nL, double l, int nO, double o, int nLs, double ls, int pso, int variants, int gc) Totals(int p)
        {
            int n = 0, nS = 0, nG = 0, nL = 0, nO = 0, nLs = 0, pso = 0, variants = 0, gc = 0;
            double h = 0, s = 0, g = 0, l = 0, o = 0, lsMs = 0;
            foreach (var key in order.Where(k => k.Item2 == p))
            {
                var t = tallies[key]; var ls = loadScreen[key];
                nS += t.shaderN; s += t.shaderMs; nG += t.gcN; g += t.gcMs; nO += t.otherN; o += t.otherMs;
                nL += t.loadingN - ls.n; l += t.loadingMs - ls.ms; nLs += ls.n; lsMs += ls.ms;
                pso += t.pso; variants += t.variants; gc += t.gc;
            }
            n = nS + nG + nL + nO; h = s + g + l + o;
            return (n, h, nS, s, nG, g, nL, l, nO, o, nLs, lsMs, pso, variants, gc);
        }

        IEnumerator QuitSoon()
        {
            yield return new WaitForSecondsRealtime(3f);
            Application.Quit(0);
        }

        void OnDestroy() { sampler?.Dispose(); }
    }
}
