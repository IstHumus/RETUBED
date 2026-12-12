using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using Footlong;
using Footlong.Platforms;
using Unity.Profiling;
using Unity.Profiling.LowLevel.Unsafe;
using UnityEngine;

namespace PortTest
{
    // -porttest-heldperf [item,item,...]: what holding an item costs per frame (the COP .357 derringer made the game
    // "very laggy" when held; no exception, no gap). Default items: COP357Derringer, then G17Gen3 as the control.
    // Run in the range: -porttest-scene-ref extref://footlong.base/SceneDef_Sandbox_IndoorRange -porttest-heldperf
    // For each item, after the level loads (no headset: with one, it only spawns the first item):
    //   1. spawn it with the game's Items.SpawnItem in front of the player, held still (kinematic) until grabbed;
    //   2. put the right controller on its first grab point and squeeze grip, as GunAutopilot does; restore every
    //      rigidbody's own isKinematic once the hand holds it;
    //   3. 10 s held, then 3 s after dropping it: one line per second with
    //      frame ms (avg / max), FixedUpdate steps per frame (avg / max), ProfilerRecorder values per frame (main
    //      thread, physics markers, GC allocated; the ones the player provides are listed first), and per second the
    //      VirtualRigidbody events of the item (local rigidbody created / destroyed, added to / removed from / changed
    //      compound: VirtualJoint rebuilds its joint on these) plus VirtualJoint.Joint instance changes (rebuilds);
    //      jumps of the item's main body > 0.5 m in one physics step (Throwable's far-from-hand snap, which also
    //      teleports jointed bodies); the item's rigidbody / joint / collider counts, each VirtualJoint's massScale / connectedMassScale with
    //      which side is held, the hinge angle and angular velocity, and the hand-side joints connected to the item.
    //   4. a summary line per item; compare the derringer's with the G17's.
    // -porttest-heldperf-seconds <n>: held time (default 10).
    // -porttest-heldperf-watch: passive logging for real sessions (see Watch below); no spawning or input. With it,
    //      every frame over -porttest-hitch-ms (default 20) logs "watch: HITCH <frame detail>" with that frame's
    //      cause (shader / gc / loading / other, from HitchSampler's release-player proxies), and each per-second line
    //      ends with "; hitches/s ..." (wp-hitch). -porttest-hitch-notrace: no PSO trace; -porttest-hitch-content-trace:
    //      the game's own [Content] load logging, counted per frame.
    // -porttest-heldperf-mode <pod-start,pod,direct>: all three by default (storage-distance = pod). pod-start (with
    //      -porttest-facility): the player is teleported 2 m from the starting supply pod (the PneumaticContainer)
    //      and distance-grabs what it holds (the item whose name contains the item name, else the first) from its
    //      grid slot or pocket. For the user's level: -porttest-facility -porttest-facility-mode free
    //      -porttest-level-void FLevel_Bunker1_UpperReach 1963772889. pod (with
    //      -porttest-facility): the item is stored with the game's Store into the starting supply pod (the GridStorage
    //      nearest the player, preferring names with "pod" / "supply") and taken through the game's remote-grab
    //      entry (GridStorage.TryDistantGrab, then InteractionHand.DistanceGrab with Grip), as on a grip press
    //      while hovering the pod. Every mode also counts store / removed-from-storage events of the item's
    //      Storables and grab / release (and parent grab / release) of its Interactables per second.
    //      storage-distance stores the item in the nearest non-player storage that accepts it (in a Facility level: the starting supply pod; boot with
    //      -porttest-facility) and pulls it with InteractionHand.DistanceGrab, as the user did. Each per-second line
    //      also has the item's storage / harness state (a re-store loop shows as "in storage" flipping) and the
    //      Unity log lines per second with the three most frequent (e.g. "Setting linear velocity of a kinematic
    //      body", which Throwable's far-from-hand snap writes for a jointed kinematic body).
    public sealed class HeldItemPerfProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-heldperf") < 0 && Array.IndexOf(args, "-porttest-heldperf-watch") < 0) return;
            var go = new GameObject("PortTest.HeldItemPerfProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<HeldItemPerfProbe>();
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length && !a[i + 1].StartsWith("-") ? a[i + 1] : null;
        }

        static void Log(string s) => Debug.Log("[PortTest] heldperf: " + s);

        // per-frame / per-second accumulators
        int fixedThisFrame;
        readonly List<float> frameMs = new List<float>();
        readonly List<int> fixedPerFrame = new List<int>();
        readonly Dictionary<string, List<double>> rec = new Dictionary<string, List<double>>();
        readonly Dictionary<string, int> events = new Dictionary<string, int>();
        readonly List<(string name, ProfilerRecorder r, bool isTime)> recorders = new List<(string, ProfilerRecorder, bool)>();
        readonly HashSet<VirtualRigidbody> hooked = new HashSet<VirtualRigidbody>();
        readonly HashSet<Storable> hookedStorables = new HashSet<Storable>();
        readonly HashSet<Interactable> hookedInteractables = new HashSet<Interactable>();
        readonly Dictionary<VirtualJoint, Joint> lastJoint = new Dictionary<VirtualJoint, Joint>();
        bool measuring;

        Rigidbody tracked; Vector3 trackedLast; bool trackedHas;

        // wp-hitch: per-frame hitch attribution in watch mode (HitchSampler); null outside watch mode
        HitchSampler hitch;
        readonly HitchSampler.Tally secTally = new HitchSampler.Tally();

        void FixedUpdate()
        {
            fixedThisFrame++;
            if (hitch != null) hitch.FixedSteps++;
            // Throwable.OnFixedUpdate snaps a held item (and teleports its jointed bodies) when it is > 2 m from its
            // target (0x4C93CAC): count jumps of the item's main body between physics steps
            if (measuring && tracked != null)
            {
                var p = tracked.position;
                if (trackedHas && (p - trackedLast).sqrMagnitude > 0.25f) Count("main body jumped > 0.5 m in one step");
                trackedLast = p; trackedHas = true;
            }
        }

        void Update()
        {
            // every frame, measuring or not (the frame between two watch seconds counts too): one HITCH line per frame
            // over the threshold (-porttest-hitch-ms, default 20) with the per-cause numbers of that frame
            if (hitch != null && hitch.Sample(out var hf))
            {
                secTally.Add(hf);
                if (hf.ms > HitchSampler.ThresholdMs) Log("watch: HITCH " + hitch.Describe(hf));
            }
            if (measuring)
            {
                frameMs.Add(Time.unscaledDeltaTime * 1000f);
                fixedPerFrame.Add(fixedThisFrame);
                foreach (var (name, r, isTime) in recorders)
                {
                    if (!r.Valid) continue;
                    if (!rec.TryGetValue(name, out var l)) rec[name] = l = new List<double>();
                    l.Add(isTime ? r.LastValue / 1e6 : r.LastValue);
                }
                foreach (var vj in lastJoint.Keys.ToList())
                {
                    if (vj == null) continue;
                    var j = vj.Joint;
                    if (!ReferenceEquals(j, lastJoint[vj])) { Count("joint rebuilt"); lastJoint[vj] = j; }
                }
            }
            fixedThisFrame = 0;
        }

        void Count(string what) { events.TryGetValue(what, out int n); events[what] = n + 1; }

        readonly Dictionary<string, int> logs = new Dictionary<string, int>();
        void OnEnable() => Application.logMessageReceived += OnLog;
        void OnLog(string msg, string stack, LogType type)
        {
            if (!measuring || msg == null || msg.StartsWith("[PortTest]")) return;
            string key = msg.Length > 90 ? msg.Substring(0, 90) : msg;
            logs.TryGetValue(key, out int n); logs[key] = n + 1;
        }

        void StartRecorders()
        {
            var want = new[] { "Main Thread", "PlayerLoop", "FixedUpdate.PhysicsFixedUpdate", "Physics.Processing", "Physics.Simulate",
                "Physics.FetchResults", "Physics.UpdateBodies", "Physics.ProcessReports", "FixedBehaviourUpdate", "Update.ScriptRunBehaviourUpdate",
                "GC Allocated In Frame", "GC.Alloc", "Physics.Contacts", "Physics.ActiveDynamicBodies", "Physics.ActiveKinematicBodies" };
            var handles = new List<ProfilerRecorderHandle>();
            ProfilerRecorderHandle.GetAvailable(handles);
            var byName = new Dictionary<string, ProfilerRecorderDescription>();
            foreach (var h in handles)
            {
                var d = ProfilerRecorderHandle.GetDescription(h);
                if (!byName.ContainsKey(d.Name)) byName[d.Name] = d;
            }
            var sb = new StringBuilder();
            foreach (var n in want)
            {
                if (!byName.TryGetValue(n, out var d)) { sb.Append($" {n}=absent"); continue; }
                var r = ProfilerRecorder.StartNew(d.Category, d.Name, 1);
                bool isTime = d.UnitType == ProfilerMarkerDataUnit.TimeNanoseconds;
                recorders.Add((n, r, isTime));
                sb.Append($" {n}={(r.Valid ? (isTime ? "ms" : d.UnitType.ToString()) : "invalid")}");
            }
            Log($"profiler recorders ({handles.Count} available, development build {Debug.isDebugBuild}):{sb}");
        }

        IEnumerator Start()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-heldperf-watch") >= 0) { yield return Watch(); yield break; }
            Player player = null;
            float t0 = Time.realtimeSinceStartup;
            while ((player = FindFirstObjectByType<Player>()) == null || Singleton<Footlong.Input>.I == null)
            {
                if (Time.realtimeSinceStartup - t0 > 240f) { Log("no Player / Input within 240 s"); yield break; }
                yield return null;
            }
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-facility") >= 0)
            {
                // with -porttest-facility: wait for the Facility level (the Hub has a Player too)
                t0 = Time.realtimeSinceStartup;
                while (Singleton<Facility>.I == null || (player = FindFirstObjectByType<Player>()) == null)
                {
                    if (Time.realtimeSinceStartup - t0 > 900f) { Log("no Facility level within 900 s"); yield break; }
                    yield return null;
                }
                for (int i = 0; i < 300; i++) yield return null;
                Log("Facility level active");
            }
            DesktopRig.Apply(player);
            for (int i = 0; i < 150; i++) yield return null;
            StartRecorders();
            Log($"physics: fixedDeltaTime {Time.fixedDeltaTime * 1000f:F2} ms, maximumDeltaTime {Time.maximumDeltaTime * 1000f:F0} ms, " +
                $"default solver iterations {Physics.defaultSolverIterations} / velocity {Physics.defaultSolverVelocityIterations}, " +
                $"simulation mode {Physics.simulationMode}, vSync {QualitySettings.vSyncCount}, target fps {Application.targetFrameRate}");

            string list = Arg("-porttest-heldperf") ?? "COP357Derringer,G17Gen3";
            float seconds = float.TryParse(Arg("-porttest-heldperf-seconds"), out var s) ? s : 10f;
            var summaries = new List<string>();

            // baseline: nothing held
            yield return Measure("baseline (nothing held)", null, 3f, null);
            summaries.Add(lastSummary);

            string modes = Arg("-porttest-heldperf-mode") ?? "pod-start,pod,direct";
            foreach (var mode in modes.Split(',').Select(x => x.Trim()).Where(x => x.Length > 0))
                foreach (var name in list.Split(',').Select(x => x.Trim()).Where(x => x.Length > 0))
                {
                    yield return RunItem(player, name, mode, seconds);
                    if (lastSummary != null) { summaries.Add(lastSummary); lastSummary = null; }
                    if (lastDropSummary != null) { summaries.Add(lastDropSummary); lastDropSummary = null; }
                }
            foreach (var l in summaries) Log("SUMMARY " + l);
            Log("done");
        }



        static readonly FieldInfo FHover = typeof(InteractionHand).GetField("distanceGrabHovering", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
        static readonly FieldInfo FLine = typeof(InteractionHand).GetField("distanceGrabLine", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
        static readonly FieldInfo FActive = typeof(InteractionHand).GetField("distanceGrabActive", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
        static readonly FieldInfo FNoGrab = typeof(InteractionHand).GetField("doNotGrab", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
        static object Hovering(InteractionHand h) { try { return FHover?.GetValue(h); } catch { return null; } }

        // mode "direct": spawned in front of the player, the right controller is put on its grab point and grips.
        // mode "pod" (alias "storage-distance"): as the user did with the Facility's starting supply pod. The item
        //   is stored with the game's Store into the nearest non-player GridStorage 1.2 - 8 m from the head
        //   (names with "pod" / "supply" first); the right controller is turned so the hand's distance-grab line
        //   points at it; once InteractionHand.Update has a hover target (distanceGrabHovering, set by its own
        //   raycast and CanDistantGrab), grip goes down (0 -> 1, a button-down) and the game itself runs
        //   TryDistantGrab -> DistanceGrab. Measuring starts only if the hand then holds the item; else FAIL.
        IEnumerator RunItem(Player player, string name, string mode, float seconds)
        {
            if (mode == "pod-start") { yield return PodStart(player, name, seconds); yield break; }
            var def = FindItem(name);
            if (def == null) { Log($"{name}: no ItemDef of that name"); yield break; }
            var head = Camera.main != null ? Camera.main.transform : player.transform;
            var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
            if (fwd.sqrMagnitude < 0.01f) fwd = Vector3.forward;
            var pos = head.position + fwd * 0.45f + Vector3.down * 0.35f;
            if (mode == "pod-start") { yield return PodStart(player, name, seconds); yield break; }
            GameObject go = null;
            try { go = Items.SpawnItem(def, pos, Quaternion.LookRotation(fwd)); }
            catch (Exception e) { Log($"{name}: spawn threw {e}"); }
            if (go == null) { Log($"{name}: spawn returned null"); yield break; }
            if (mode == "storage-distance") mode = "pod";
            string label = $"{name} [{mode}]";
            Log($"{label}: spawned {go.name}; {Describe(go)}");
            if (UnityEngine.XR.XRSettings.isDeviceActive) { Log("headset active: spawned only"); yield break; }
            var hand = FindObjectsByType<InteractionHand>(FindObjectsInactive.Include, FindObjectsSortMode.None)
                .FirstOrDefault(h => h.xrHand == Footlong.Input.XRHand.Right);
            if (hand == null) { Log("no right InteractionHand"); Destroy(go); yield break; }
            var input = Singleton<Footlong.Input>.I;
            bool held = false;
            if (mode == "pod")
            {
                var storable = go.GetComponentInChildren<Storable>();
                var kin = go.GetComponentsInChildren<Rigidbody>(true).ToDictionary(rb => rb, rb => rb.isKinematic);
                foreach (var rb in kin.Keys) rb.isKinematic = true;
                for (int i = 0; i < 5; i++) yield return null;          // let the item's Awake / Start run before it is stored
                foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
                GridStorage pod = null; float best = float.MaxValue;
                foreach (var gs in FindObjectsByType<GridStorage>(FindObjectsSortMode.None))
                {
                    if (gs == null || gs.GetComponentInParent<Player>() != null || storable == null) continue;
                    float dist = (gs.transform.position - head.position).magnitude;
                    if (dist < 1.2f || dist > 8f) continue;
                    bool can; try { can = ((IStorage)gs).CanStore(storable); } catch { can = false; }
                    if (!can) continue;
                    string n = (gs.name + " " + gs.transform.root.name).ToLowerInvariant();
                    float score = dist * (n.Contains("pod") || n.Contains("supply") ? 0.1f : 1f);
                    if (score < best) { best = score; pod = gs; }
                }
                if (pod == null) { Log($"{label}: FAIL no GridStorage 1.2 - 8 m away that accepts the item"); yield return Teardown(go); yield break; }
                try { ((IStorage)pod).Store(storable, easeIn: false); } catch (Exception e) { Log($"{label}: Store threw {e}"); }
                for (int i = 0; i < 20; i++) yield return null;
                Log($"{label}: stored in {pod.name} (root {pod.transform.root.name}) {(pod.transform.position - head.position).magnitude:F1} m from the head; {StorageState(go)}; pod holds {PodContents(pod)}");
                Vector3 target = SlotPoint(pod, storable, out string where) ;
                Log($"{label}: aiming at the item's slot ({where})");
                yield return AimAndGrab(label, hand, target, r => held = r);
                held = held && Belongs(hand.HoldingInteractable, go);
                Log($"{label}: after grip-down on the hover target: holding {hand.IsHoldingSomething} ({hand.HoldingInteractable?.name}), the test item {held}; {StorageState(go)}; pod holds {PodContents(pod)}; item {(go.transform.position - hand.transform.position).magnitude:F2} m from the hand");
                if (!held) { Log($"{label}: FAIL the distance grab did not take the test item - not measured"); input.rightGrip_raw = 0f; yield return Teardown(go); yield break; }
            }
            else
            {
                var kin = go.GetComponentsInChildren<Rigidbody>(true).ToDictionary(rb => rb, rb => rb.isKinematic);
                foreach (var rb in kin.Keys) rb.isKinematic = true;
                yield return Grab(go, hand, r => held = r);
                foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
                if (!held) { Log($"{label}: FAIL the direct grab did not take - not measured"); input.rightGrip_raw = 0f; yield return Teardown(go); yield break; }
            }
            Log($"{label}: held by the right hand ({hand.HoldingInteractable?.name}); {Describe(go)}");
            yield return Measure($"{label} held", go, seconds, hand);
            string heldSummary = lastSummary;
            input.rightGrip_raw = 0f;
            yield return Measure($"{label} dropped", go, 3f, hand);
            lastDropSummary = lastSummary;
            lastSummary = heldSummary;
            yield return Teardown(go);
        }

        // the stored item's own slot: its proxy if it has one, else the center of its cells (GridStorage.GridToWorld),
        // which is what GridStorage.TryDistantGrab's nearest-stored search measures against
        static Vector3 SlotPoint(GridStorage pod, Storable st, out string where)
        {
            where = "item transform";
            try
            {
                var f = typeof(GridStorage).GetField("allStored", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (f?.GetValue(pod) is System.Collections.IEnumerable list)
                    foreach (var gsd in list)
                    {
                        var t = gsd.GetType();
                        var stg = t.GetField("storage", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.GetValue(gsd);
                        var sb = stg?.GetType().GetField("storable", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.GetValue(stg) as Storable;
                        if (sb != st) continue;
                        if (t.GetField("proxy")?.GetValue(gsd) is GameObject proxy && proxy != null) { where = "proxy " + proxy.name; return proxy.transform.position; }
                        var min = (Vector2Int)t.GetField("min").GetValue(gsd); var max = (Vector2Int)t.GetField("max").GetValue(gsd);
                        where = $"cells {min}-{max}";
                        return pod.GridToWorld(new Vector2((min.x + max.x) * 0.5f, (min.y + max.y) * 0.5f));
                    }
            }
            catch (Exception e) { where = "item transform (slot lookup threw " + e.GetType().Name + ")"; }
            return st.transform.position;
        }

        static List<Storable> PodStorables(GridStorage pod)
        {
            var res = new List<Storable>();
            try
            {
                var f = typeof(GridStorage).GetField("allStored", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (f?.GetValue(pod) is System.Collections.IEnumerable list)
                    foreach (var gsd in list)
                    {
                        var stg = gsd.GetType().GetField("storage", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.GetValue(gsd);
                        if (stg?.GetType().GetField("storable", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.GetValue(stg) is Storable sb && sb != null) res.Add(sb);
                    }
            }
            catch { }
            return res;
        }

        // the held interactable is the item, a part of it, or a compound that contains it (a closed break action is
        // affixed into a CompoundRigidbody named "Affixment Root" by VirtualRigidbody.UpdateAffixment)
        static bool Belongs(Interactable held, GameObject item)
        {
            if (held == null || item == null) return false;
            if (held.transform.IsChildOf(item.transform) || item.transform.IsChildOf(held.transform)) return true;
            foreach (var vrb in item.GetComponentsInChildren<VirtualRigidbody>(true))
                if (vrb != null && vrb.parent != null && (vrb.parent.gameObject == held.gameObject || held.transform.IsChildOf(vrb.parent.transform))) return true;
            return false;
        }

        // point the right hand's distance-grab line at target until InteractionHand.Update has a hover target, then
        // grip down (0 -> 1) so the game's own code grabs
        IEnumerator AimAndGrab(string label, InteractionHand hand, Vector3 target, Action<bool> result)
        {
            var input = Singleton<Footlong.Input>.I;
            if (hand.IsHoldingSomething) { input.rightGrip_raw = 0f; for (int i = 0; i < 10; i++) yield return null; }
            var line = FLine?.GetValue(hand) as LineRenderer;
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            var ctrl = driver == null ? null : (Transform)typeof(HandTrackingDriver).GetField("rightController", BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(driver);
            if (line == null || ctrl == null) { Log($"{label}: FAIL no distance-grab line ({line != null}) or controller ({ctrl != null})"); result(false); yield break; }
            if (PCVRPlatform.ControllerPoseOverride == null)
                PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var pp) ? pp : (Pose?)null;
            var parent = ctrl.parent;
            Vector3 ctrlPos = ctrl.position;
            // the distance-grab line is only active while the hand is empty and Secondary (B / Y) is held
            // (InteractionHand.Update: `if (HoldingInteractable || !GetButton(Secondary, xrHand)) distanceGrabActive = false`)
            input.rightGrip_raw = 0f; input.rightTrigger_raw = 0f; input.rightSecondaryButton_raw = true;
            int hoverFrames = 0;
            for (int i = 0; i < 120 && hoverFrames < 10; i++)
            {
                var rel = Quaternion.Inverse(ctrl.rotation) * line.transform.rotation;
                var want = Quaternion.LookRotation(target - line.transform.position) * Quaternion.Inverse(rel);
                DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                    parent != null ? parent.InverseTransformPoint(ctrlPos) : ctrlPos,
                    parent != null ? Quaternion.Inverse(parent.rotation) * want : want);
                yield return null;
                hoverFrames = Hovering(hand) != null ? hoverFrames + 1 : 0;
            }
            object hov = Hovering(hand);
            Log($"{label}: aiming: angle to the target {Vector3.Angle(line.transform.forward, target - line.transform.position):F1} deg, distance {(target - line.transform.position).magnitude:F2} m, " +
                $"distanceGrabActive {FActive?.GetValue(hand)}, doNotGrab {FNoGrab?.GetValue(hand)}, hovering {(hov as UnityEngine.Object != null ? ((UnityEngine.Object)hov).name : hov?.GetType().Name ?? "nothing")}");
            if (hov == null) { input.rightSecondaryButton_raw = false; Log($"{label}: FAIL no distance-grab hover target after aiming - not measured"); result(false); yield break; }
            input.rightGrip_raw = 1f;
            for (int i = 0; i < 60 && !hand.IsHoldingSomething; i++) yield return null;
            input.rightSecondaryButton_raw = false;
            for (int i = 0; i < 10; i++) yield return null;
            result(hand.IsHoldingSomething);
        }

        // mode pod-start: the Facility's starting supply pod is the PneumaticContainer that the start room's
        // PneumaticStation spawns; the run's loadout goes in through PneumaticContainer.AddItemsAsync -> AddItemAsync
        // (Items.SpawnItemAsync at the container, default rounds into round containers) -> AddItem: Grid mode
        // GridStorage.DumpStore per grid, Pockets mode Pocket.Store(ignoreTransform). The player is teleported 2 m
        // from it facing it; the stored item whose name contains <name> (else the first) is distance-grabbed by aiming
        // at its grid slot (GridStorage.TryDistantGrab) or its pocket (Pocket.TryDistantGrab) and pressing grip.
        IEnumerator PodStart(Player player, string name, float seconds)
        {
            string label = $"{name} [pod-start]";
            var hand = FindObjectsByType<InteractionHand>(FindObjectsInactive.Include, FindObjectsSortMode.None).FirstOrDefault(h => h.xrHand == Footlong.Input.XRHand.Right);
            var containers = FindObjectsByType<PneumaticContainer>(FindObjectsSortMode.None);
            var pc = containers.OrderBy(c => (c.transform.position - player.transform.position).sqrMagnitude).FirstOrDefault();
            Log($"{label}: {containers.Length} PneumaticContainer(s); {FindObjectsByType<PneumaticStation>(FindObjectsSortMode.None).Length} PneumaticStation(s)");
            if (pc == null || hand == null) { Log($"{label}: FAIL no PneumaticContainer ({pc != null}) or no right hand ({hand != null})"); yield break; }
            const BindingFlags F = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
            var grids = (typeof(PneumaticContainer).GetField("grids", F)?.GetValue(pc) as System.Collections.IEnumerable)?.Cast<GridStorage>().Where(g => g != null).ToList() ?? new List<GridStorage>();
            var pockets = (typeof(PneumaticContainer).GetField("pockets", F)?.GetValue(pc) as Pocket[])?.Where(x => x != null).ToList() ?? new List<Pocket>();
            // stand 2 m from it, facing it
            var flat = Vector3.ProjectOnPlane(pc.transform.position - player.transform.position, Vector3.up);
            if (flat.sqrMagnitude < 0.01f) flat = Vector3.forward;
            flat.Normalize();
            var standAt = new Vector3(pc.transform.position.x, player.transform.position.y, pc.transform.position.z) - flat * 2f;
            try { player.Teleport(standAt, flat); } catch (Exception e) { Log($"{label}: Teleport threw {e.GetType().Name}: {e.Message}"); }
            for (int i = 0; i < 90; i++) yield return null;
            var head = Camera.main != null ? Camera.main.transform : player.transform;
            var entries = new List<(Storable st, Vector3 aim, string where)>();
            foreach (var g in grids)
                foreach (var st in PodStorables(g)) { var pt = SlotPoint(g, st, out string w); entries.Add((st, pt, $"grid {g.name} {w}")); }
            foreach (var pk in pockets)
            {
                Storable st = null; try { st = ((IStorage)pk).GetMainStored(); } catch { }
                if (st != null) entries.Add((st, pk.transform.position, $"pocket {pk.name}"));
            }
            Log($"{label}: container {pc.name} mode {pc.storageMode}, {grids.Count} grid(s), {pockets.Count} pocket(s), {(pc.transform.position - head.position).magnitude:F1} m from the head after the teleport; holds: " +
                (entries.Count == 0 ? "nothing" : string.Join(", ", entries.Select(e => $"{e.st.name} ({e.where}) [{Describe(e.st.gameObject)}; {StorageState(e.st.gameObject)}]"))));
            if (entries.Count == 0) { Log($"{label}: FAIL the container holds nothing - not measured"); yield break; }
            var pick = entries.FirstOrDefault(e => e.st.name.IndexOf(name, StringComparison.OrdinalIgnoreCase) >= 0);
            if (pick.st == null) pick = entries[0];
            var go = pick.st.gameObject;
            Log($"{label}: taking {pick.st.name} from {pick.where}");
            HookItem(go);
            bool held = false;
            yield return AimAndGrab(label, hand, pick.aim, r => held = r);
            held = held && Belongs(hand.HoldingInteractable, go);
            Log($"{label}: after grip-down: holding {hand.IsHoldingSomething} ({hand.HoldingInteractable?.name}), the picked item {held}; {StorageState(go)}; {Describe(go)}");
            if (!held) { Log($"{label}: FAIL the distance grab did not take the picked item - not measured"); Singleton<Footlong.Input>.I.rightGrip_raw = 0f; yield break; }
            yield return Measure($"{label} held", go, seconds, hand);
            string heldSummary = lastSummary;
            Singleton<Footlong.Input>.I.rightGrip_raw = 0f;
            yield return Measure($"{label} dropped", go, 3f, hand);
            lastDropSummary = lastSummary;
            lastSummary = heldSummary;
        }

        // take the item out of any storage before destroying it: destroying a stored (inactive) item let the storage
        // re-activate it during destruction (RoundLoadTrigger.Start then ran on a destroyed BreachLoadingFirearm)
        IEnumerator Teardown(GameObject go)
        {
            if (go == null) yield break;
            var st = go.GetComponentInChildren<Storable>(true);
            if (st != null && st.inStorage != null) { try { st.inStorage.Remove(st); } catch (Exception e) { Log("teardown: Remove threw " + e.GetType().Name); } }
            for (int i = 0; i < 5; i++) yield return null;
            if (go != null) Destroy(go);
            for (int i = 0; i < 60; i++) yield return null;
        }

        // -porttest-heldperf-watch: passive, for real sessions (no spawning, no input). Once per second: frame ms avg /
        // max, fixed steps per frame, profiler values, what each hand holds with its rigidbody / joint counts, the
        // rebuild / storage / grab events of held items, storage / harness state, VirtualJoint mass scales and hinge,
        // the top repeated Unity log lines. A SPIKE line when a second's average frame time is over 2x the session
        // median, with the held items and the last grabs (how: direct or distance; from which storage).
        readonly List<string> grabs = new List<string>();
        IEnumerator Watch()
        {
            float t0 = Time.realtimeSinceStartup;
            while (FindFirstObjectByType<Player>() == null) { if (Time.realtimeSinceStartup - t0 > 600f) yield break; yield return null; }
            StartRecorders();
            Log("watch: passive mode on");
            try { hitch = new HitchSampler("[PortTest] heldperf: watch: hitch ", false); }
            catch (Exception e) { Log("watch: hitch sampler failed: " + e); hitch = null; }
            var perSecond = new List<float>();
            var lastHeld = new Dictionary<InteractionHand, Interactable>();
            var lastHover = new Dictionary<InteractionHand, object>();
            while (true)
            {
                frameMs.Clear(); fixedPerFrame.Clear(); rec.Clear(); events.Clear(); logs.Clear();
                secTally.Clear();
                measuring = true;
                float end = Time.realtimeSinceStartup + 1f;
                InteractionHand[] hands = FindObjectsByType<InteractionHand>(FindObjectsSortMode.None);
                while (Time.realtimeSinceStartup < end)
                {
                    foreach (var h in hands)
                    {
                        if (h == null) continue;
                        var now = h.HoldingInteractable;
                        lastHeld.TryGetValue(h, out var before);
                        if (now != null && now != before)
                        {
                            lastHover.TryGetValue(h, out var hv);
                            var root = now.Root != null ? now.Root : now;
                            var st = root.GetComponentInChildren<Storable>();
                            string how = hv != null ? "distance grab from " + (hv is MonoBehaviour m ? m.GetType().Name + " " + m.name + " (root " + m.transform.root.name + ")" : hv.GetType().Name) : "direct";
                            string g = $"t={Time.realtimeSinceStartup:F0}s {h.xrHand} grabbed {root.name} ({how}); {Describe(root.gameObject)}; {StorageState(root.gameObject)}";
                            grabs.Add(g); if (grabs.Count > 8) grabs.RemoveAt(0);
                            Log("watch: GRAB " + g);
                            HookItem(root.gameObject);
                        }
                        lastHeld[h] = now;
                        lastHover[h] = Hovering(h);
                    }
                    yield return null;
                }
                measuring = false;
                if (frameMs.Count == 0) continue;
                float avg = frameMs.Average();
                perSecond.Add(avg);
                var heldText = new StringBuilder();
                foreach (var h in hands)
                {
                    if (h == null || h.HoldingInteractable == null) continue;
                    var root = h.HoldingInteractable.Root != null ? h.HoldingInteractable.Root : h.HoldingInteractable;
                    heldText.Append($" | {h.xrHand}: {root.name}: {Joints(root.gameObject, h)}; {StorageState(root.gameObject)}");
                }
                string line = $"{Stats(frameMs, fixedPerFrame, rec)}; events/s {EventText(events)}; held{(heldText.Length > 0 ? heldText.ToString() : " nothing")}; log lines/s {logs.Values.Sum()}" +
                              (logs.Count > 0 ? " top: " + string.Join(" | ", logs.OrderByDescending(kv => kv.Value).Take(3).Select(kv => $"{kv.Value}x {kv.Key}")) : "") +
                              (hitch != null ? "; " + secTally.Short() : "");   // wp-hitch: appended after the old fields
                Log("watch: " + line);
                if (perSecond.Count >= 10)
                {
                    var sorted = perSecond.OrderBy(x => x).ToList();
                    float median = sorted[sorted.Count / 2];
                    if (avg > 2f * median)
                        Log($"watch: SPIKE frame ms avg {avg:F2} vs session median {median:F2}; {line}; recent grabs: {(grabs.Count > 0 ? string.Join(" || ", grabs) : "none")}");
                }
            }
        }

        IEnumerator Grab(GameObject go, InteractionHand hand, Action<bool> result)
        {
            var interactable = go.GetComponentInChildren<Interactable>();
            Transform grip = interactable != null && interactable.GrabPoints != null && interactable.GrabPoints.Count > 0
                ? interactable.GrabPoints[0].transform : go.transform;
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            var rightController = driver == null ? null : (Transform)typeof(HandTrackingDriver).GetField("rightController", BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(driver);
            if (rightController == null) { Log("no right controller (HandTrackingDriver.rightController)"); result(false); yield break; }
            if (PCVRPlatform.ControllerPoseOverride == null)
                PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var p) ? p : (Pose?)null;
            var parent = rightController.parent;
            var input = Singleton<Footlong.Input>.I;
            for (int i = 0; i < 135; i++)
            {
                if (i == 90) input.rightGrip_raw = 1f;
                if (hand.IsHoldingSomething && i > 90) break;
                var handOffset = hand.transform.position - rightController.position;
                var target = grip.position - handOffset;
                DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                    parent != null ? parent.InverseTransformPoint(target) : target,
                    parent != null ? Quaternion.Inverse(parent.rotation) * grip.rotation : grip.rotation);
                yield return null;
            }
            result(hand.IsHoldingSomething);
        }

        string lastSummary, lastDropSummary;

        IEnumerator Measure(string label, GameObject go, float seconds, InteractionHand hand)
        {
            var allFrame = new List<float>(); var allFixed = new List<int>(); var allRec = new Dictionary<string, List<double>>();
            var allEvents = new Dictionary<string, int>();
            tracked = go != null ? go.GetComponentInChildren<Rigidbody>() : null; trackedHas = false;
            int secs = Mathf.CeilToInt(seconds);
            for (int sec = 0; sec < secs; sec++)
            {
                if (go != null) HookItem(go);
                frameMs.Clear(); fixedPerFrame.Clear(); rec.Clear(); events.Clear(); logs.Clear();
                measuring = true;
                float end = Time.realtimeSinceStartup + 1f;
                while (Time.realtimeSinceStartup < end) yield return null;
                measuring = false;
                allFrame.AddRange(frameMs); allFixed.AddRange(fixedPerFrame);
                foreach (var kv in rec) { if (!allRec.TryGetValue(kv.Key, out var l)) allRec[kv.Key] = l = new List<double>(); l.AddRange(kv.Value); }
                foreach (var kv in events) { allEvents.TryGetValue(kv.Key, out int n); allEvents[kv.Key] = n + kv.Value; }
                Log($"{label} t={sec + 1}s: {Stats(frameMs, fixedPerFrame, rec)}; events/s {EventText(events)}" +
                    (go != null ? $"; {Joints(go, hand)}; {StorageState(go)}" : "") +
                    $"; log lines/s {logs.Values.Sum()}" + (logs.Count > 0 ? " top: " + string.Join(" | ", logs.OrderByDescending(kv => kv.Value).Take(3).Select(kv => $"{kv.Value}x {kv.Key}")) : ""));
            }
            lastSummary = $"{label}: {Stats(allFrame, allFixed, allRec)}; events/s {EventText(allEvents, secs)}";
        }

        static string Stats(List<float> fms, List<int> fixedN, Dictionary<string, List<double>> r)
        {
            if (fms.Count == 0) return "no frames";
            var sb = new StringBuilder();
            sb.Append($"{fms.Count} frames, frame ms avg {fms.Average():F2} max {fms.Max():F2}, fixed steps/frame avg {fixedN.Average():F2} max {fixedN.Max()}");
            foreach (var kv in r) if (kv.Value.Count > 0) sb.Append($", {kv.Key} avg {kv.Value.Average():F3} max {kv.Value.Max():F3}");
            return sb.ToString();
        }

        static string EventText(Dictionary<string, int> e, int per = 1)
            => e.Count == 0 ? "none" : string.Join(", ", e.OrderBy(kv => kv.Key).Select(kv => $"{kv.Key} {(double)kv.Value / per:F1}"));

        // Passive (watch) mode must not subscribe to the game's events: an extra handler changes the game's delegate
        // lists (an added OnParentGrab handler made Interactable.remove_OnGrab throw in Throwable.OnDestroy in a
        // real session, 2026-12-08; wp-logfix finding A). Watch mode only reads state.
        static readonly bool Passive = Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-heldperf-watch") >= 0;

        void HookItem(GameObject go)
        {
            if (Passive)
            {
                foreach (var vj in go.GetComponentsInChildren<VirtualJoint>(true))
                    if (vj != null && !lastJoint.ContainsKey(vj)) lastJoint[vj] = vj.Joint;
                return;
            }
            foreach (var vrb in go.GetComponentsInChildren<VirtualRigidbody>(true))
            {
                if (vrb == null || !hooked.Add(vrb)) continue;
                string n = vrb.name;
                vrb.onCreateLocalRigidbody += () => Count($"{n}: local rigidbody created");
                vrb.beforeDestroyLocalRigidbody += () => Count($"{n}: local rigidbody destroyed");
                vrb.OnAddedToCompoundRigidbody += c => Count($"{n}: added to compound");
                vrb.OnRemovedCompoundRigidbody += c => Count($"{n}: removed from compound");
                vrb.OnCompoundBodyChanged += c => Count($"{n}: compound changed");
            }
            foreach (var vj in go.GetComponentsInChildren<VirtualJoint>(true))
                if (vj != null && !lastJoint.ContainsKey(vj)) lastJoint[vj] = vj.Joint;
            foreach (var st in go.GetComponentsInChildren<Storable>(true))
            {
                if (st == null || !hookedStorables.Add(st)) continue;
                string n = st.name;
                st.OnBeforeStore += s2 => Count($"{n}: store (before)");
                st.OnAfterStore += s2 => Count($"{n}: store (after)");
                st.OnRemovedFromStorage += s2 => Count($"{n}: removed from storage");
            }
            foreach (var it in go.GetComponentsInChildren<Interactable>(true))
            {
                if (it == null || !hookedInteractables.Add(it)) continue;
                string n = it.name;
                it.OnGrab += h => Count($"{n}: grab");
                it.OnDrop += h => Count($"{n}: release");
                it.OnParentGrab += h => Count($"{n}: parent grab");
                it.OnParentDrop += h => Count($"{n}: parent release");
            }
        }

        static string PodContents(GridStorage pod)
        {
            try
            {
                var f = typeof(GridStorage).GetField("allStored", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (!(f?.GetValue(pod) is System.Collections.IEnumerable list)) return "?";
                var names = new List<string>();
                foreach (var gsd in list)
                {
                    var st = gsd?.GetType().GetField("storage", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.GetValue(gsd);
                    var sb = st?.GetType().GetField("storable", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic)?.GetValue(st) as Storable;
                    names.Add(sb != null ? sb.name : "?");
                }
                return names.Count == 0 ? "nothing" : string.Join(", ", names);
            }
            catch (Exception e) { return "? (" + e.GetType().Name + ")"; }
        }

        static string StorageState(GameObject go)
        {
            var st = go.GetComponentInChildren<Storable>();
            if (st == null) return "no Storable";
            var inSt = st.inStorage as MonoBehaviour; var har = st.HarnessedTo as MonoBehaviour;
            return $"in storage {(inSt != null ? inSt.name : (st.IsInStorage ? "yes" : "no"))}, harnessed {(har != null ? har.name : (st.HarnessedTo != null ? "yes" : "no"))}";
        }

        static string Describe(GameObject go)
        {
            var rbs = go.GetComponentsInChildren<Rigidbody>(true);
            return $"rigidbodies {rbs.Length} (kinematic {rbs.Count(r => r.isKinematic)}, solver iterations {string.Join("/", rbs.Select(r => r.solverIterations + ":" + r.solverVelocityIterations))}), " +
                   $"joints {go.GetComponentsInChildren<Joint>(true).Length}, colliders {go.GetComponentsInChildren<Collider>(true).Length}, " +
                   $"VirtualRigidbody {go.GetComponentsInChildren<VirtualRigidbody>(true).Length}, VirtualJoint {go.GetComponentsInChildren<VirtualJoint>(true).Length}";
        }

        static string Joints(GameObject go, InteractionHand hand)
        {
            var sb = new StringBuilder();
            sb.Append($"rb {go.GetComponentsInChildren<Rigidbody>(true).Length} joints {go.GetComponentsInChildren<Joint>(true).Length} colliders {go.GetComponentsInChildren<Collider>(true).Length}");
            foreach (var vj in go.GetComponentsInChildren<VirtualJoint>(true))
            {
                var j = vj.Joint;
                bool selfHeld = vj.virtualRigidbody != null && vj.virtualRigidbody.interactable != null && vj.virtualRigidbody.interactable.IsBeingHeld;
                var cv = vj.connectedVirtualBody;
                bool otherHeld = cv != null && cv.interactable != null && cv.interactable.IsBeingHeld;
                sb.Append($"; VirtualJoint {vj.name}: joint {(j != null ? j.GetType().Name + "#" + j.GetInstanceID() : "none")}, self held {selfHeld}, connected held {otherHeld}");
                if (j != null)
                {
                    sb.Append($", massScale {j.massScale:F2} connectedMassScale {j.connectedMassScale:F2}, connected {(j.connectedBody != null ? j.connectedBody.name : "none")}");
                    if (j is HingeJoint h) sb.Append($", angle {h.angle:F1} deg velocity {h.velocity:F1} deg/s");
                    var rb = j.GetComponent<Rigidbody>();
                    if (rb != null) sb.Append($", body kinematic {rb.isKinematic} w {rb.angularVelocity.magnitude:F1} rad/s sleeping {rb.IsSleeping()}");
                }
            }
            // joints outside the item (the hand's) connected to one of its bodies
            var bodies = new HashSet<Rigidbody>(go.GetComponentsInChildren<Rigidbody>(true));
            foreach (var j in FindObjectsByType<Joint>(FindObjectsSortMode.None))
            {
                if (j == null || j.transform.IsChildOf(go.transform) || j.connectedBody == null || !bodies.Contains(j.connectedBody)) continue;
                var rb = j.GetComponent<Rigidbody>();
                sb.Append($"; external {j.GetType().Name} on {j.name} -> {j.connectedBody.name}, massScale {j.massScale:F2} connectedMassScale {j.connectedMassScale:F2}" +
                          (rb != null ? $", body kinematic {rb.isKinematic} iterations {rb.solverIterations}" : ""));
            }
            return sb.ToString();
        }

        static Footlong.Content.ItemDef FindItem(string name)
        {
            Footlong.Content.ItemDef partial = null;
            foreach (var d in Footlong.Content.ContentLoadManager.GetAssetsOfType<Footlong.Content.ItemDef>())
            {
                if (d == null) continue;
                if (string.Equals(d.name, name, StringComparison.OrdinalIgnoreCase)) return d;
                if (partial == null && d.name.IndexOf(name, StringComparison.OrdinalIgnoreCase) >= 0) partial = d;
            }
            return partial;
        }

        void OnDestroy()
        {
            Application.logMessageReceived -= OnLog;
            foreach (var (_, r, _) in recorders) r.Dispose();
            hitch?.Dispose();
        }
    }
}
