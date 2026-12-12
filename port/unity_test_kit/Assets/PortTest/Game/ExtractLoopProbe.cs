using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.PCG;
using Footlong.Serialization;
using Footlong.VendOS.RecyclR;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using Debug = UnityEngine.Debug;
using Math = System.Math;
using VOS = Footlong.VendOS.VendOS;

namespace PortTest
{
    // -porttest-extractloop (desktop, no headset; with -porttest-facility): the Facility economy loop end to end, driven
    // through the game's own code, each stage checked against values read from the Quest build's rules (wp-extract
    // NOTES.md, the method VAs below) and the content's own data (unit items, item vendable values, capacity chart).
    //
    // NO SAVE IS WRITTEN: from the first frame the probe marks every SaveDataScope (profiles + global) disposed
    // (SaveDataScope.Save returns at once when _disposed), re-checked every frame, and never re-enables it: quit the
    // player after the probe. Economy totals it changed are put back in memory at the end. The game pauses (timeScale 0)
    // when its window loses focus; that is blocked for the run (Pause.BlockPauseUnpause) unless
    // -porttest-extractloop-allowpause. -porttest-extractloop-nohub stops before the level end.
    //
    // The withdraw screen is v200596's (one button per resource, an amount slider at 200 / 500 / 1000 / all, Extract
    // Everything; the pooper spawns 1000 / 500 / 200 unit items): the addresses of its rules below are v200596's.
    //  C  Collect + convert. One meat cube is withdrawn (meat button, slider at 200: one 200 unit item) and recycled in
    //     the same Facility Vendo
    //     (RecyclR: the cube is put in the recycle chute; if the chute sensor does not list it within 5 s the probe hands
    //     RecyclR.UpdateItems the same list the sensor would). Oracle (UpdateItems 0x4F35F78 / DoRecycle 0x4F370DC /
    //     VendOS.AddCurrency 0x4F23930): credit = (int)(e * value) per resource, e = 1 when the item's ItemVendableDef
    //     IgnoresRecyclerEfficiency else the efficiency upgrade's value at its flag level; clamped to the run caps
    //     (5000 each); Money never added outside the Hub. The cube is destroyed.
    //  W  Withdraw all with 1400 Meat: slider at "all" (position 3), the meat button pressed with a pointer click
    //     (Button.OnPointerClick: ignored when not interactable, the guard a VR click goes through), then 5 more clicks
    //     (meat button and Extract Everything) while the pooper works. Oracle: PoopMeat (0x4F42824) asks for all the
    //     Meat; plan = BuildMinimalModulePlan(1400) (0x4E11D38: 1000 + 200 + 200, see Plan), each cube subtracts its unit
    //     value (DoPoopModule 0x4E12350); the three resource buttons gray on every frame while IsPooping, Extract
    //     Everything follows the amounts (any > 199) whatever the pooper does (Update 0x4F42644); the extra clicks start
    //     nothing: the meat button is gray, and PoopResources (0x4E13904) returns while IsPooping or a poop task runs
    //     (Meat = 1400 - sum(plan), cubes = the plan's units). The click's own cost and the worst frame while pooping are
    //     timed (bounds 50 ms / 250 ms).
    //  T  Table full. Extract Everything with 5000 of each (5 x 1000 per resource): when a cube does not fit its unit
    //     value is refunded and OnCannotPoop shows "could not export everything" (DoPoopModule 0x4E12350, DoPooping).
    //     Oracle: per resource, before - after = the sum of the unit values of the cubes that appeared. Clearing: the
    //     cubes are removed, the shelf retracts (the pooper marks its grid for reset), and a 200 withdraw (meat button,
    //     slider at 200) succeeds again with the text hidden (DoPoop hides it).
    //  X  Extraction tube (PneumaticStation nearest the Vendo). The container is summoned and opens; its grids must be
    //     the capacity chart's entry for the Extract Capacity flag (clamped to the chart) or the station's default
    //     (CreateContainer 0x509E964). Cubes are stored with PneumaticContainer.AddItem(storable, expand false) until one
    //     is refused: count = the cubes that fit the grid sizes (either orientation); the refused cube stays out. The
    //     lever is pulled (LeaveLeverPulled): when the container has left, Facility.ExtractLoot (v200596 0x507EC4C) has
    //     added one extracted state per stored entry; every item found under the entries (ScanItemsRecursive: each
    //     SerializableObjectRoot once, bag grids and pockets included) with an ItemVendableDef adds 1 to lootCount and its
    //     Meat + Mustard + Metal to lootValue (RegisterExtractedItem; summed since v200596, v200584 assigned one value):
    //     entries <= lootCount added <= cubes stored, lootValue added = lootCount added * the cube's TotalMaterials.
    //  L  Level end (Facility.PlayerEnteredGrinderToHub, the grinder's own call). Run resources set to 300 Meat before.
    //     Oracle: the scoreboard dumps the run's extracted loot into the inventory when the mode keeps it (FacilityScoreboard
    //     0x5084018 -> InventoryManager.WorkOnDumpQueue 0x4CDD708): cube items in the inventory += the cube states
    //     extracted; then ButtonContinue -> Hub.
    //  H  Hub. The Hub Vendo's run currency reads empty (VendOS.ValidateState 0x4F2173C: new scene / level). A cube is
    //     recycled in the Hub Vendo's RecyclR: the economy totals (EconomyManager, via VendOS.GetCurrency in Hub mode)
    //     rise by the credit (clamped to EconomyManager.GetCurrencyCaps), "[Economy] Added currencies (...)" prints the new
    //     totals (AddCurrency 0x4CF987C) and the economy save component is marked dirty (SetDirtyAndSave; the write
    //     itself is blocked by the probe).
    // Logs "[PortTest] extractloop: PASS|FAIL|INFO <check> | <detail>" and "[PortTest] extractloop: N passed, M failed".
    public sealed class ExtractLoopProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        const float PressBoundMs = 50f, FrameBoundMs = 250f;

        static bool Has(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (!Has("-porttest-extractloop")) return;
            int n = DisableSaving();
            var go = new GameObject("PortTest.ExtractLoopProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<ExtractLoopProbe>();
            Log($"INFO saving disabled for this session ({n} save scope(s) marked disposed; re-checked every frame)");
        }

        int passed, failed;
        static void Log(string s) => Debug.Log("[PortTest] extractloop: " + s);
        static void Info(string what, string detail = "") => Log("INFO " + what + (detail.Length > 0 ? " | " + detail : ""));
        void Check(string what, bool ok, string detail = "")
        {
            if (ok) passed++; else failed++;
            Log((ok ? "PASS " : "FAIL ") + what + (detail.Length > 0 ? " | " + detail : ""));
        }

        // ---- reflection helpers (walk the base types: private members of a base class are not on the derived type) --
        static FieldInfo FindF(Type t, string f) { for (; t != null; t = t.BaseType) { var x = t.GetField(f, Any | BindingFlags.DeclaredOnly); if (x != null) return x; } return null; }
        static PropertyInfo FindP(Type t, string p) { for (; t != null; t = t.BaseType) { var x = t.GetProperty(p, Any | BindingFlags.DeclaredOnly); if (x != null) return x; } return null; }
        static MethodInfo FindM(Type t, string m, int args) { for (; t != null; t = t.BaseType) { var x = t.GetMethods(Any | BindingFlags.DeclaredOnly).FirstOrDefault(i => i.Name == m && i.GetParameters().Length == args); if (x != null) return x; } return null; }
        static object GetF(object o, string f) { var x = FindF(o.GetType(), f); if (x == null) throw new MissingFieldException(o.GetType().Name, f); return x.GetValue(o); }
        static void SetF(object o, string f, object v) { var x = FindF(o.GetType(), f); if (x == null) throw new MissingFieldException(o.GetType().Name, f); x.SetValue(o, v); }
        static object GetP(object o, string p) { var x = FindP(o.GetType(), p); if (x == null) throw new MissingMemberException(o.GetType().Name, p); return x.GetValue(o); }
        static object Call(object o, string m, params object[] a) { var x = FindM(o.GetType(), m, a.Length); if (x == null) throw new MissingMethodException(o.GetType().Name, m); return x.Invoke(o, a); }
        static Type GameType(string name) => typeof(Player).Assembly.GetType(name);
        static string Full(Exception e)
        {
            while (e is TargetInvocationException && e.InnerException != null) e = e.InnerException;
            var frames = (e.StackTrace ?? "").Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).Take(4);
            return e.GetType().Name + ": " + e.Message + " @ " + string.Join(" <- ", frames);
        }

        // ---- the write guard ------------------------------------------------------------------------------------------
        static int DisableSaving()
        {
            int n = 0;
            try
            {
                var list = typeof(SaveManager).GetField("_profileScopes", Any)?.GetValue(null) as IList;
                if (list != null) foreach (var s in list) if (s != null) { if (!(bool)GetF(s, "_disposed")) SetF(s, "_disposed", true); n++; }
                var g = typeof(SaveManager).GetField("_globalScope", Any)?.GetValue(null);
                if (g != null) { if (!(bool)GetF(g, "_disposed")) SetF(g, "_disposed", true); n++; }
            }
            catch (Exception e) { Log("INFO save guard: " + Full(e)); }
            return n;
        }
        void Update() { DisableSaving(); }

        // ---- log capture ------------------------------------------------------------------------------------------------
        readonly List<string> exceptions = new List<string>();
        readonly List<string> economyLines = new List<string>();
        readonly List<string> containerLines = new List<string>();
        void OnEnable() { Application.logMessageReceived += OnLog; }
        void OnDisable() { Application.logMessageReceived -= OnLog; }
        void OnLog(string message, string stack, LogType type)
        {
            if (message.StartsWith("[PortTest]")) return;
            if (type == LogType.Exception && exceptions.Count < 200)
            {
                string frame = (stack ?? "").Split('\n').FirstOrDefault(l => l.Contains("Footlong.")) ?? "";
                exceptions.Add(message + (frame.Length > 0 ? " at " + frame.Trim() : ""));
            }
            if (message.StartsWith("[Economy]") && economyLines.Count < 50) economyLines.Add(message);
            if ((message.StartsWith("Failed to fit storable") || message.Contains("pneumatic container")) && containerLines.Count < 50) containerLines.Add(message);
        }
        string TakeExceptions() { var s = exceptions.Count == 0 ? "" : string.Join(" || ", exceptions.Take(4)); exceptions.Clear(); return s; }

        // ---- the Facility Vendo (as WithdrawProbe) ----------------------------------------------------------------------
        VOS vendOS;
        RecyclR recyclr;
        ResourceExtractionSection section;
        ResourcePooper pooper;
        Button meatBtn, mustardBtn, metalBtn, everything;
        Slider slider;
        Component couldNot;
        ResourceTypeConfig meatCfg, metalCfg, mustardCfg;

        static string PathOf(Transform t)
        {
            var parts = new List<string>();
            for (; t != null; t = t.parent) parts.Insert(0, t.name);
            return string.Join("/", parts);
        }

        static bool LevelReady()
        {
            if (Facility.Run == null || Singleton<Facility>.I == null) return false;
            var gen = FindFirstObjectByType<GridLevelGenerator>();
            return gen != null && gen.DoneGenerating;
        }

        IEnumerator BringUp(VOS v)
        {
            for (Transform t = v.transform; t != null; t = t.parent)
                if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
            if (!v.enabled) v.enabled = true;
            for (int i = 0; i < 10 && v.AllApps.Count == 0; i++) yield return null;
            if (v.AllApps.Count == 0)
            {
                try { typeof(VOS).GetMethod("Start", Any)?.Invoke(v, null); } catch (Exception e) { Info("VendOS.Start threw", Full(e)); }
                yield return null;
            }
            var app = v.AllApps.FirstOrDefault(a => a is RecyclR);
            if (app == null) { Info("no RecyclR app in " + PathOf(v.transform), string.Join(", ", v.AllApps.Select(a => a.GetType().Name))); yield break; }
            try { v.NavigateAppState(app, null); } catch (Exception e) { Info("NavigateAppState(RecyclR) threw", Full(e)); }
            for (int i = 0; i < 5; i++) yield return null;
        }

        IEnumerator FindFacilityVendo()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 480f && !LevelReady()) yield return new WaitForSecondsRealtime(1f);
            if (!LevelReady()) { Check("Facility level generated within 480 s", false, $"run {Facility.Run != null}, Facility {Singleton<Facility>.I != null}"); yield break; }
            Info("level generated", $"Facility scene '{Singleton<Facility>.I.gameObject.scene.name}', mode keepExtractedLoot {SafeMode(m => m.keepExtractedLoot)}");
            List<VOS> cands = new List<VOS>();
            for (float w = Time.realtimeSinceStartup + 60f; Time.realtimeSinceStartup < w && cands.Count == 0;)
            {
                cands = FindObjectsByType<VOS>(FindObjectsInactive.Include, FindObjectsSortMode.None)
                    .Where(v => v != null && v.gameObject.scene.IsValid() && v.GetComponentsInChildren<ResourceExtractionSection>(true).Any())
                    .OrderByDescending(v => v.gameObject.scene == Singleton<Facility>.I.gameObject.scene).ToList();
                if (cands.Count == 0) yield return new WaitForSecondsRealtime(1f);
            }
            foreach (var v in cands)
            {
                yield return BringUp(v);
                if (v == null) continue;
                ResourcePooper p = null;
                try { p = v.Vendo != null ? v.Vendo.Pooper : null; } catch (Exception) { }
                if (v.InHubMode || p == null) continue;
                vendOS = v; pooper = p; section = v.GetComponentsInChildren<ResourceExtractionSection>(true).First();
                recyclr = v.AllApps.OfType<RecyclR>().FirstOrDefault();
                yield break;
            }
        }

        static string SafeMode(Func<FacilityGameMode, bool> f)
        {
            try { return f(Facility.Run.config.GetMode()).ToString(); } catch (Exception) { return "?"; }
        }

        string Setup()
        {
            try
            {
                if (GetF(section, "_vendOS") == null) section.Initialize(vendOS);
                // private serialized fields (ResourceExtractionSection.cs:15-30, ResourcePooper.cs:1271-1277): by name
                Button B(string f) => (Button)GetF(section, f);
                meatBtn = B("_meatButton"); mustardBtn = B("_mustardButton"); metalBtn = B("_metalButton");
                everything = B("_extractEverythingButton");
                slider = (Slider)GetF(section, "_amountSlider");
                couldNot = (Component)GetF(section, "_couldNotExportEverythingText");
                if (new[] { meatBtn, mustardBtn, metalBtn, everything }.Any(b => b == null)) return "a withdraw button is null";
                if (slider == null) return "the amount slider is null";
                // ResourceTypeConfig is a struct now: a copy, its unit defs resolved by ResourcePooper.Start (InitializeConfig)
                meatCfg = (ResourceTypeConfig)GetF(pooper, "_meatConfig");
                metalCfg = (ResourceTypeConfig)GetF(pooper, "_metalConfig");
                mustardCfg = (ResourceTypeConfig)GetF(pooper, "_mustardConfig");
                string M(ResourceTypeConfig c) => string.Join(", ", UnitsOf(c).Select(e => $"{e.Key}:{(e.Value != null ? e.Value.name : "null")}"));
                Info("Facility Vendo", $"'{PathOf(vendOS.transform)}', UseResources {vendOS.UseResources}, RecyclR {(recyclr != null)}, resources {Str(vendOS.GetCurrency())}, caps {Str(vendOS.GetCurrencyCaps())}, time per poop {GetF(pooper, "_timePerPoop")} s");
                Info("units", $"meat [{M(meatCfg)}], metal [{M(metalCfg)}], mustard [{M(mustardCfg)}]; slider min {slider.minValue}, max {slider.maxValue}, value {slider.value}, extraction amount {GetF(section, "_currentExtractionValue")}");
                if (UnitsOf(meatCfg).Any(e => e.Value == null)) return "meat unit defs not resolved (pooper Start not run?)";
                return null;
            }
            catch (Exception e) { return Full(e); }
        }

        static string Str(Currencies c) => $"Meat {c.Meat}, Metal {c.Metal}, Mustard {c.Mustard}, Money {c.Money}";
        void SetCur(int meat, int metal, int mustard) => vendOS.InternalCurrency = new Currencies { Meat = meat, Metal = metal, Mustard = mustard, Money = 0 };
        void RunSectionUpdate() => typeof(ResourceExtractionSection).GetMethod("Update", Any).Invoke(section, null);
        IEnumerator WaitIdle(float seconds)
        {
            for (float w = Time.realtimeSinceStartup + seconds; pooper != null && pooper.IsPooping && Time.realtimeSinceStartup < w;) yield return null;
        }
        Button[] ResourceButtons => new[] { meatBtn, mustardBtn, metalBtn };

        // the amount slider: UpdateExtractionAmount (0x4F425DC) maps position 0 / 1 / 2 / 3 to 200 / 500 / 1000 / 200 (its
        // table at 0x1A0F4E0); at 3 ("all") PoopMeat / PoopMustard / PoopMetal ask for the whole amount instead
        const int All = 3;
        void SetSlider(int pos) { slider.value = pos; }   // Slider.value -> Set(value, sendCallback: true) -> onValueChanged

        // a pointer click as the UI delivers it: Button.OnPointerClick -> Press() only if IsActive() && IsInteractable()
        static bool Click(Button b)
        {
            if (!b.isActiveAndEnabled) { b.onClick.Invoke(); return false; }
            ExecuteEvents.Execute(b.gameObject, new PointerEventData(EventSystem.current), ExecuteEvents.pointerClickHandler);
            return true;
        }

        // ---- items --------------------------------------------------------------------------------------------------------
        static ItemDef DefOf(GameObject go)
        {
            var root = go != null ? go.GetComponentInParent<SerializableObjectRoot>() : null;
            if (root == null) return null;
            return root.ItemDef.TryGetAsset(out ItemDef d) ? d : null;
        }
        static HashSet<int> RootIds() => new HashSet<int>(FindObjectsByType<SerializableObjectRoot>(FindObjectsSortMode.None).Select(r => r.gameObject.GetInstanceID()));
        List<GameObject> NewCubes(HashSet<int> before)
        {
            var defs = new HashSet<ItemDef>(UnitsOf(meatCfg).Concat(UnitsOf(metalCfg)).Concat(UnitsOf(mustardCfg)).Select(e => e.Value).Where(d => d != null));
            return FindObjectsByType<SerializableObjectRoot>(FindObjectsSortMode.None)
                .Where(r => r != null && !before.Contains(r.gameObject.GetInstanceID()) && defs.Contains(DefOf(r.gameObject)))
                .Select(r => r.gameObject).ToList();
        }
        // a resource's unit items, largest first: ResourceTypeConfig.ThousandUnitResolvedDef / FiveHundredUnitResolvedDef
        // / TwoHundredUnitResolvedDef (public fields; ResourcePooper.PoopResourceType spawns these for 1000 / 500 / 200)
        static KeyValuePair<int, ItemDef>[] UnitsOf(ResourceTypeConfig c) => new[]
        {
            new KeyValuePair<int, ItemDef>(1000, c.ThousandUnitResolvedDef),
            new KeyValuePair<int, ItemDef>(500, c.FiveHundredUnitResolvedDef),
            new KeyValuePair<int, ItemDef>(200, c.TwoHundredUnitResolvedDef),
        };
        // unit value (what one cube costs: DoPoopModule subtracts createModuleCost(1000 / 500 / 200)) and which resource
        Currencies ModuleCost(ItemDef d)
        {
            if (d == null) return default;
            foreach (var e in UnitsOf(meatCfg)) if (e.Value == d) return new Currencies { Meat = e.Key };
            foreach (var e in UnitsOf(metalCfg)) if (e.Value == d) return new Currencies { Metal = e.Key };
            foreach (var e in UnitsOf(mustardCfg)) if (e.Value == d) return new Currencies { Mustard = e.Key };
            return default;
        }
        // ResourcePooper.BuildMinimalModulePlan (0x4E11D38, ResourcePooper.cs:1618), the units of one withdrawal, largest
        // first as PoopResourceType (0x4E1340C) spawns them (1000s, then the 500, then the 200s): nothing below 200; else
        // q = amount / 200, r = amount % 200; one 500 when amount >= 400 and r >= 100 (it stands for two 200s and the 100);
        // the other q (- 2) 200-steps are (q / 5) x 1000 + (q % 5) x 200. The rest (< 200, or 100..199 below 400) stays.
        static List<int> Plan(int amount)
        {
            var plan = new List<int>();
            if (amount <= 199) return plan;
            int q = amount / 200, r = amount - q * 200;
            bool five = amount > 399 && r > 99;
            int k = five ? q - 2 : q;
            for (int i = 0; i < k / 5; i++) plan.Add(1000);
            if (five) plan.Add(500);
            for (int i = 0; i < k % 5; i++) plan.Add(200);
            return plan;
        }

        // RecyclR credit for one item, from the item's own ItemVendableDef and the efficiency upgrade, clamped to the caps
        Currencies ExpectedCredit(VOS v, RecyclR app, ItemDef def, out string why)
        {
            why = "";
            if (def == null || !def.TryGetProperty<ItemVendableDef>(out ItemVendableDef vend)) { why = "no ItemVendableDef"; return default; }
            float e = 1f;
            if (!vend.IgnoresRecyclerEfficiency)
            {
                var r = (ExternalReference<BaseUpgradeDef>)GetF(app, "_recyclerEfficiencyUpgrade");
                var up = r.GetAsset();
                int level = (int)GameType("Footlong.FlagManager").GetMethod("GetFlagValue", Any, null, new[] { typeof(FacilityFlagDef) }, null).Invoke(null, new object[] { up.Flag });
                e = up.GetValue(level);
            }
            if (vend.UseRandomMultiplier) why += "item uses a random multiplier (not predicted); ";
            var t = new Currencies { Meat = (int)(e * vend.Meat), Metal = (int)(e * vend.Metal), Mustard = (int)(e * vend.Mustard) };
            var caps = v.GetCurrencyCaps(); var cur = v.GetCurrency();
            int Clamp(int add, int cap, int now) => add - Math.Max(0, add - cap + now);
            why += $"item Meat {vend.Meat} / Metal {vend.Metal} / Mustard {vend.Mustard}, ignores efficiency {vend.IgnoresRecyclerEfficiency}, efficiency {e}, caps {Str(caps)}, now {Str(cur)}";
            return new Currencies { Meat = Clamp(t.Meat, caps.Meat, cur.Meat), Metal = Clamp(t.Metal, caps.Metal, cur.Metal), Mustard = Clamp(t.Mustard, caps.Mustard, cur.Mustard) };
        }

        // recycle one item in a Vendo's RecyclR: through the chute sensor if it lists the item within 5 s, else the same
        // list handed to UpdateItems (the sensor's SensedObjectsChanged target); then DoRecycle in the same frame
        IEnumerator Recycle(VOS v, RecyclR app, GameObject item, Action<string> done)
        {
            var vrb = item.GetComponentInChildren<VirtualRigidbody>() ?? item.GetComponentInParent<VirtualRigidbody>();
            if (vrb == null) { done("the item has no VirtualRigidbody"); yield break; }
            var sensor = v.Vendo.RecycleChuteSensor;
            var bodies = (List<VirtualRigidbody>)GetF(app, "_bodiesToDestroy");
            string path = "chute sensor";
            if (sensor != null)
            {
                foreach (var rb in item.GetComponentsInChildren<Rigidbody>()) { rb.linearVelocity = Vector3.zero; }
                item.transform.position = sensor.transform.position;
                for (float w = Time.realtimeSinceStartup + 5f; Time.realtimeSinceStartup < w && !bodies.Contains(vrb);)
                {
                    yield return null;
                    if (item != null) item.transform.position = sensor.transform.position;
                }
            }
            if (!bodies.Contains(vrb))
            {
                path = "RecyclR.UpdateItems (the sensor did not list it)";
                Call(app, "UpdateItems", new List<VirtualRigidbody[]> { new[] { vrb } });
            }
            var total = (Currencies)GetF(app, "_total");
            int count = bodies.Count;
            app.DoRecycle();
            done($"path {path}; RecyclR._total {Str(total)}; bodies {count}");
        }

        // ---- the run ------------------------------------------------------------------------------------------------------
        IEnumerator Start()
        {
            bool holdPause = !Has("-porttest-extractloop-allowpause");
            if (holdPause) { Pause.BlockPauseUnpause = true; Info("pausing on focus loss blocked for the run (Pause.BlockPauseUnpause)"); }
            object econData = null; Currencies econBefore = default; bool econSnap = false;

            yield return FindFacilityVendo();
            if (section == null) Check("a Facility (non-Hub) Vendo with a pooper, a ResourceExtractionSection and RecyclR", false, "run with -porttest-facility");
            else
            {
                for (float w = Time.realtimeSinceStartup + 3f; Time.realtimeSinceStartup < w;) yield return null;
                string err = Setup();
                if (err != null) Check("setup", false, err);
                else
                {
                    yield return StepC();
                    yield return ClearTable("after C");
                    yield return StepW();
                    yield return StepT();
                    yield return StepX();
                    if (!Has("-porttest-extractloop-nohub"))
                    {
                        try { econData = EconomySaveData(); econBefore = EconomyTotals(); econSnap = econData != null; Info("economy before the Hub part", Str(econBefore)); }
                        catch (Exception e) { Info("economy snapshot", Full(e)); }
                        yield return StepLH();
                    }
                }
            }

            if (econSnap)
            {
                try { foreach (var f in new[] { "Money", "Meat", "Metal", "Mustard" }) econData.GetType().GetProperty(f).SetValue(econData, f == "Money" ? econBefore.Money : f == "Meat" ? econBefore.Meat : f == "Metal" ? econBefore.Metal : econBefore.Mustard); Info("economy totals put back in memory", Str(EconomyTotals())); }
                catch (Exception e) { Info("economy restore", Full(e)); }
            }
            Info("saving stays disabled for the rest of this session; quit the player");
            Log($"{passed} passed, {failed} failed");
        }

        // ---- C ------------------------------------------------------------------------------------------------------------
        IEnumerator StepC()
        {
            const string tag = "C (collect + convert)";
            yield return WaitIdle(20f);
            var before = RootIds();
            TakeExceptions();
            SetCur(200, 0, 0);
            SetSlider(0);
            RunSectionUpdate();
            Click(meatBtn);
            yield return null;
            yield return WaitIdle(20f);
            yield return new WaitForSecondsRealtime(0.5f);
            var cubes = NewCubes(before);
            var plan200 = Plan(200);
            Check(tag + ": a 200 meat withdraw (meat button, slider at 200) spawns the plan's cube(s) and takes their value (BuildMinimalModulePlan 0x4E11D38)", cubes.Count == plan200.Count && vendOS.GetCurrency().Meat == 200 - plan200.Sum(),
                  $"cubes {cubes.Count} ({string.Join(", ", cubes.Select(c => DefOf(c)?.name))}), Meat now {vendOS.GetCurrency().Meat}; plan [{string.Join(", ", plan200)}]");
            if (cubes.Count == 0 || recyclr == null) { Info(tag + ": recycle not driven", $"cube {cubes.Count}, RecyclR {(recyclr != null)}"); yield break; }
            var cube = cubes[0];
            var def = DefOf(cube);
            SetCur(1000, 0, 0);
            var start = vendOS.GetCurrency();
            Currencies want = default; string why = "";
            try { want = ExpectedCredit(vendOS, recyclr, def, out why); } catch (Exception e) { why = Full(e); }
            if (!vendOS.UseResources) { want = default; why += "; UseResources false: DoRecycle adds nothing"; }
            string how = null;
            yield return Recycle(vendOS, recyclr, cube, s => how = s);
            yield return null;
            var end = vendOS.GetCurrency();
            var got = new Currencies { Meat = end.Meat - start.Meat, Metal = end.Metal - start.Metal, Mustard = end.Mustard - start.Mustard, Money = end.Money - start.Money };
            Check(tag + ": recycling the cube in the Facility Vendo credits the item's vendable values (RecyclR 0x4F35F78, AddCurrency 0x4F23930)",
                  got.Meat == want.Meat && got.Metal == want.Metal && got.Mustard == want.Mustard && got.Money == 0,
                  $"want {Str(want)}; got {Str(got)}; {why}; {how}");
            Check(tag + ": the recycled cube is destroyed", cube == null, cube != null ? "still there" : "");
            string ex = TakeExceptions();
            Check(tag + ": no exception", ex.Length == 0, ex);
        }

        IEnumerator ClearTable(string when)
        {
            // remove every cube near the pooper, then wait for the shelf to retract (ResourcePooper.Update sets
            // _gridNeedsReset while the shelf is in) so the next withdraw starts on an empty grid
            foreach (var r in FindObjectsByType<SerializableObjectRoot>(FindObjectsSortMode.None))
            {
                var d = DefOf(r.gameObject);
                if (d != null && ModuleCost(d).Meat + ModuleCost(d).Metal + ModuleCost(d).Mustard > 0 && Vector3.Distance(r.transform.position, pooper.transform.position) < 4f)
                    Destroy(r.gameObject);
            }
            yield return null;
            bool reset = false;
            for (float w = Time.realtimeSinceStartup + 20f; Time.realtimeSinceStartup < w && !(reset = (bool)GetF(pooper, "_gridNeedsReset"));) yield return null;
            Info("table cleared " + when, $"grid marked for reset {reset}, shelf extended {vendOS.Vendo.SpawnShelfExtended}");
        }

        // ---- W ------------------------------------------------------------------------------------------------------------
        IEnumerator StepW()
        {
            const string tag = "W (withdraw all, 1400 Meat)";
            yield return WaitIdle(20f);
            var before = RootIds();
            bool cannot = false; Action onCannot = () => cannot = true;
            pooper.OnCannotPoop = (Action)Delegate.Combine(pooper.OnCannotPoop, onCannot);
            TakeExceptions();
            SetCur(1400, 0, 0);
            SetSlider(All);
            RunSectionUpdate();
            var plan = Plan(1400);
            Check(tag + ": the meat button is enabled with 1400 at 'all'", meatBtn.interactable, $"slider value {slider.value}, extraction amount {GetF(section, "_currentExtractionValue")}");
            var sw = Stopwatch.StartNew();
            bool viaUi = Click(meatBtn);
            sw.Stop();
            float pressMs = (float)sw.Elapsed.TotalMilliseconds;
            int frames = 0, grayFrames = 0, spam = 0; float worst = 0f;
            string notGray = "";
            float t0 = Time.realtimeSinceStartup;
            yield return null;
            while (pooper.IsPooping && Time.realtimeSinceStartup - t0 < 60f)
            {
                frames++;
                worst = Math.Max(worst, Time.unscaledDeltaTime * 1000f);
                RunSectionUpdate();
                var on = ResourceButtons.Where(b => b.interactable).Select(b => b.name).ToList();
                var cur = vendOS.GetCurrency();
                bool everythingOk = everything.interactable == (cur.Meat > 199 || cur.Metal > 199 || cur.Mustard > 199);
                if (on.Count == 0 && everythingOk) grayFrames++;
                else if (notGray.Length == 0) notGray = string.Join(", ", on) + (everythingOk ? "" : $"; Extract Everything {everything.interactable} with {Str(cur)}");
                // pointer clicks only (Click falls back to onClick.Invoke when the button is not in an active hierarchy,
                // which would bypass the guard under test). Extract Everything stays clickable while Meat > 199: its
                // click reaches PoopResources, which must start nothing while the pooper works
                if (viaUi && spam < 5 && frames % 3 == 1 && meatBtn.isActiveAndEnabled && everything.isActiveAndEnabled) { Click(meatBtn); Click(everything); spam++; }
                yield return null;
            }
            float busy = Time.realtimeSinceStartup - t0;
            yield return new WaitForSecondsRealtime(0.5f);
            pooper.OnCannotPoop = (Action)Delegate.Remove(pooper.OnCannotPoop, onCannot);
            var cubes = NewCubes(before);
            int left = vendOS.GetCurrency().Meat;
            Info(tag + ": timing", $"press {pressMs:F1} ms ({(viaUi ? "pointer click" : "onClick.Invoke: the button was not active in the hierarchy")}), busy {busy:F2} s over {frames} frames, worst frame {worst:F1} ms, {spam} x2 extra pointer clicks while busy, plan [{string.Join(", ", plan)}]");
            var units = cubes.Select(c => ModuleCost(DefOf(c)).Meat).OrderByDescending(v => v).ToList();
            if (!cannot)
            {
                Check(tag + ": the plan is withdrawn once: Meat = 1400 - sum(plan), one cube per plan unit (BuildMinimalModulePlan 0x4E11D38: 1000 + 200 + 200)",
                      left == 1400 - plan.Sum() && units.SequenceEqual(plan), $"Meat {left} (want {1400 - plan.Sum()}), cubes [{string.Join(", ", units)}] (want [{string.Join(", ", plan)}])");
            }
            else
            {
                int took = 1400 - left, spawnedValue = units.Sum();
                Check(tag + ": table filled before the plan ended: the subtracted Meat equals the cubes that appeared (refund, DoPoopModule 0x4E12350)", took == spawnedValue, $"took {took}, cubes {cubes.Count} worth {spawnedValue}");
            }
            Check(tag + ": the three resource buttons gray on every frame while the pooper works, Extract Everything = any amount > 199 (Update 0x4F42644)", frames > 0 && grayFrames == frames, $"{grayFrames}/{frames} frames as expected{(notGray.Length > 0 ? "; first other: " + notGray : "")}");
            Check(tag + ": the press itself is cheap", pressMs < PressBoundMs, $"{pressMs:F1} ms (bound {PressBoundMs} ms)");
            Check(tag + ": no frame over the bound while pooping", worst < FrameBoundMs, $"worst {worst:F1} ms (bound {FrameBoundMs} ms)");
            string ex = TakeExceptions();
            Check(tag + ": no exception", ex.Length == 0, ex);
        }

        // ---- T ------------------------------------------------------------------------------------------------------------
        IEnumerator StepT()
        {
            const string tag = "T (table full)";
            yield return WaitIdle(20f);
            var before = RootIds();
            bool cannot = false; Action onCannot = () => cannot = true;
            pooper.OnCannotPoop = (Action)Delegate.Combine(pooper.OnCannotPoop, onCannot);
            TakeExceptions();
            SetCur(5000, 5000, 5000);
            var start = vendOS.GetCurrency();
            RunSectionUpdate();
            for (int press = 0; press < 4 && !cannot; press++)
            {
                RunSectionUpdate();
                Click(everything);
                yield return null;
                yield return WaitIdle(120f);
                yield return new WaitForSecondsRealtime(0.3f);
            }
            pooper.OnCannotPoop = (Action)Delegate.Remove(pooper.OnCannotPoop, onCannot);
            var end = vendOS.GetCurrency();
            var cubes = NewCubes(before);
            var sum = new Currencies();
            foreach (var c in cubes) { var m = ModuleCost(DefOf(c)); sum.Meat += m.Meat; sum.Metal += m.Metal; sum.Mustard += m.Mustard; }
            bool textShown = couldNot != null && couldNot.gameObject.activeSelf;
            Check(tag + ": the table fills: OnCannotPoop and 'could not export everything' shown", cannot && textShown, $"OnCannotPoop {cannot}, text shown {textShown}, cubes {cubes.Count}");
            Check(tag + ": what left the Vendo equals the cubes on the table (the failed module refunded)",
                  start.Meat - end.Meat == sum.Meat && start.Metal - end.Metal == sum.Metal && start.Mustard - end.Mustard == sum.Mustard,
                  $"taken Meat {start.Meat - end.Meat} / Metal {start.Metal - end.Metal} / Mustard {start.Mustard - end.Mustard}; cubes worth {Str(sum)}");
            yield return ClearTable("after T");
            before = RootIds();
            cannot = false;
            pooper.OnCannotPoop = (Action)Delegate.Combine(pooper.OnCannotPoop, onCannot);
            SetCur(200, 0, 0);
            SetSlider(0);
            RunSectionUpdate();
            Click(meatBtn);
            yield return null;
            yield return WaitIdle(20f);
            yield return new WaitForSecondsRealtime(0.5f);
            pooper.OnCannotPoop = (Action)Delegate.Remove(pooper.OnCannotPoop, onCannot);
            cubes = NewCubes(before);
            textShown = couldNot != null && couldNot.gameObject.activeSelf;
            var plan200 = Plan(200);
            Check(tag + ": after clearing, a 200 withdraw (meat button, slider at 200) fits again and the text is hidden", cubes.Count == plan200.Count && !cannot && !textShown && vendOS.GetCurrency().Meat == 200 - plan200.Sum(),
                  $"cubes {cubes.Count}, OnCannotPoop {cannot}, text shown {textShown}, Meat {vendOS.GetCurrency().Meat}");
            string ex = TakeExceptions();
            Check(tag + ": no exception", ex.Length == 0, ex);
        }

        // ---- X ------------------------------------------------------------------------------------------------------------
        static object GetFP(object o, string name)
        {
            var f = FindF(o.GetType(), name); if (f != null) return f.GetValue(o);
            var p = FindP(o.GetType(), name); if (p != null) return p.GetValue(o);
            throw new MissingMemberException(o.GetType().Name, name);
        }
        // items inside a container's grids: each stored entry (GridStorage.allStored) is one item or a multi-grab stack
        static int CubesIn(PneumaticContainer c, out int entries)
        {
            entries = 0; int n = 0;
            foreach (object g in (IList)GetF(c, "grids"))
                foreach (object gs in (IList)GetF(g, "allStored"))
                {
                    entries++;
                    var st = GetFP(gs, "storage");
                    bool multi = (bool)GetFP(st, "isMultiGrab");
                    var mg = GetFP(st, "multiGrab");
                    n += multi && mg != null ? ((ICollection)GetFP(mg, "children")).Count : 1;
                }
            return n;
        }

        int extractedCubeStates;
        ItemDef tubeCubeDef;
        IEnumerator StepX()
        {
            const string tag = "X (extraction tube)";
            yield return ClearTable("before X");
            var stations = FindObjectsByType<PneumaticStation>(FindObjectsSortMode.None).Where(s => s != null && s.gameObject.scene.IsValid())
                .OrderByDescending(s => (bool)GetF(s, "canExtractLoot")).ThenBy(s => Vector3.Distance(s.transform.position, vendOS.transform.position)).ToList();
            Info(tag + ": stations", string.Join("; ", stations.Select(s => $"{PathOf(s.transform)} at {Vector3.Distance(s.transform.position, vendOS.transform.position):F1} m, container {s.ContainerPresent}, canExtractLoot {GetF(s, "canExtractLoot")}")));
            var st = stations.FirstOrDefault();
            if (st == null) { Check(tag + ": a PneumaticStation in the Facility level", false, ""); yield break; }
            TakeExceptions(); containerLines.Clear();
            if (!st.ContainerPresent) { try { st.SummonContainer(); } catch (Exception e) { Check(tag + ": SummonContainer", false, Full(e)); yield break; } }
            for (float w = Time.realtimeSinceStartup + 30f; Time.realtimeSinceStartup < w && !(st.ContainerPresent && st.Container.IsOpen && !st.Container.IsAnimating);) yield return null;
            var cont = st.Container;
            Check(tag + ": the container arrives and opens (ContainerArrive -> CreateContainer -> Update opens it)", cont != null && cont.IsOpen,
                  $"present {st.ContainerPresent}, open {(cont != null && cont.IsOpen)}; {string.Join(" || ", containerLines)}");
            if (cont == null) yield break;

            // capacity oracle: the chart entry of the Extract Capacity flag (clamped) or the station's default sizes
            Vector2Int[] want = null; string src = "";
            try
            {
                if ((bool)GetF(st, "useExtractCapacityChart"))
                {
                    var flagRef = (ExternalReference<FacilityFlagDef>)GetF(st, "extractCapacityFlag");
                    var chart = (ExtractCapacityChart)GetF(st, "extractCapacityChart");
                    var flag = flagRef.GetAsset();
                    int v = (int)GameType("Footlong.FlagManager").GetMethod("GetFlagValue", Any, null, new[] { typeof(FacilityFlagDef) }, null).Invoke(null, new object[] { flag });
                    int i = Math.Max(0, Math.Min(v, chart.Levels.Length - 1));
                    want = chart.Levels[i].Grids; src = $"chart '{chart.name}' level {i} (flag '{flag.name}' = {v}, {chart.Levels.Length} levels)";
                }
                else { want = (Vector2Int[])GetF(st, "defaultContainerGridSizes"); src = "station default sizes"; }
            }
            catch (Exception e) { src = Full(e); }
            var grids = ((IList)GetF(cont, "grids")).Cast<GridStorage>().ToList();
            string have = string.Join(", ", grids.Select(g => g.GridSize.ToString()));
            Check(tag + ": the container's grids are the Extract Capacity entry (CreateContainer 0x509EC88..0x509ECDC)",
                  want != null && cont.storageMode == PneumaticContainer.StorageMode.Grid && want.Select(x => x.ToString()).SequenceEqual(grids.Select(g => g.GridSize.ToString())),
                  $"want [{(want != null ? string.Join(", ", want.Select(x => x.ToString())) : "?")}] from {src}; have [{have}], mode {cont.storageMode}");

            // fill: cubes of the smallest meat module, one at a time (AddItem(storable, expand false): each grid's
            // DumpStore, the container's own API), until one is refused. Counted from the grids' stored entries (a
            // stackable item may stack into an entry: GridStorage.AddToStack)
            tubeCubeDef = meatCfg.TwoHundredUnitResolvedDef;   // the smallest meat unit (200)
            int inside = 0, entries = 0; bool refused = false; Vector2Int cell = Vector2Int.zero; GameObject extra = null; int stackMax = 1;
            for (int k = 0; k < 200 && !refused; k++)
            {
                GameObject go = null;
                try { go = Items.SpawnItem(tubeCubeDef, st.transform.position + Vector3.up * 1.5f + Vector3.right * 0.3f * (k % 5), Quaternion.identity); }
                catch (Exception e) { Check(tag + ": spawn a cube", false, Full(e)); break; }
                yield return null;
                var s = go.GetComponentInChildren<Storable>();
                if (s == null) { Check(tag + ": the cube is storable", false, go.name); Destroy(go); break; }
                if (k == 0)
                {
                    cell = s.GetGridSize();
                    var th = go.GetComponentInChildren<Throwable>();
                    if (th != null && th.multiGrabProfile != null) stackMax = System.Math.Max(1, th.multiGrabProfile.maxItemCount);
                }
                int before = CubesIn(cont, out _);
                try { cont.AddItem(s, false); } catch (Exception e) { Check(tag + ": AddItem", false, Full(e)); break; }
                yield return null;
                inside = CubesIn(cont, out entries);
                if (inside == before) { refused = true; extra = go; }
            }
            int Fit(Vector2Int g, Vector2Int c) => c.x < 1 || c.y < 1 ? 0 : (g.x / c.x) * (g.y / c.y);
            int capA = want?.Sum(g => Fit(g, cell)) ?? -1, capB = want?.Sum(g => Math.Max(Fit(g, cell), Fit(g, new Vector2Int(cell.y, cell.x)))) ?? -1;
            var ok = new[] { capA, capB, capA * stackMax, capB * stackMax };
            Check(tag + ": the container takes as many cubes as its grids hold, then refuses one (AddItem 0x509B920: 'Failed to fit storable')",
                  refused && ok.Contains(inside) && containerLines.Any(l => l.StartsWith("Failed to fit storable")),
                  $"inside {inside} in {entries} entries, refused {refused}, cube cell {cell}, stack max {stackMax}, capacity {capA} (rotated {capB}; x{stackMax} if stacked); {string.Join(" || ", containerLines.Take(2))}");
            if (extra != null)
            {
                var es = extra.GetComponentInChildren<Storable>();
                Check(tag + ": the refused cube stays out of the container", es != null && !es.IsInStorage, "");
                Destroy(extra);
            }

            // send
            var fac = Singleton<Facility>.I;
            var loot = (IList)GetF(fac, "extractedLoot");
            var score = ((FacilityScoreTracker)GetF(fac, "scoreTracker")).Score;
            int loot0 = loot.Count, count0 = score.lootCount, value0 = score.lootValue;
            int n = cont.GetStored().Count;
            // TotalMaterials = Mustard + Meat + Metal (ItemVendableDef), what RegisterExtractedItem adds per item
            int per = tubeCubeDef.TryGetProperty<ItemVendableDef>(out ItemVendableDef vend) ? vend.TotalMaterials : 0;
            // the scan ExtractLoot makes (ScanItemsRecursive: GetComponentsInChildren<SerializableObjectRoot>() of each
            // entry, each root once; a cube holds no bag grid or pocket), taken before the lever, for the detail line
            int scanned = 0;
            try
            {
                var seen = new HashSet<SerializableObjectRoot>();
                foreach (var s in cont.GetStored())
                    foreach (var r in s.gameObject.GetComponentsInChildren<SerializableObjectRoot>())
                    {
                        var d = DefOf(r.gameObject);
                        if (seen.Add(r) && d != null && d.TryGetProperty<ItemVendableDef>(out ItemVendableDef _)) scanned++;
                    }
            }
            catch (Exception e) { Info(tag + ": the scan before the lever", Full(e)); }
            st.LeaveLeverPulled();
            for (float w = Time.realtimeSinceStartup + 40f; Time.realtimeSinceStartup < w && st.Container != null;) yield return null;
            Check(tag + ": the lever sends the container (closes, leaves, Facility.ExtractLoot, destroyed)", st.Container == null, $"container {(st.Container != null ? "still there" : "gone")}");
            extractedCubeStates = n;
            // ExtractLoot (v200596 0x507EC4C): one state per stored entry (GetStored); then every SerializableObjectRoot
            // found under the entries, once each, with an ItemVendableDef: lootCount += 1, lootValue += its Meat + Mustard +
            // Metal (RegisterExtractedItem, summed). One entry is one cube or a stack of them, so entries <= lootCount added
            // <= cubes stored, and every counted item is a cube: lootValue added = lootCount added * TotalMaterials
            int dStates = loot.Count - loot0, dCount = score.lootCount - count0, dValue = score.lootValue - value0;
            Check(tag + ": ExtractLoot records one state per stored entry; lootCount += the items found under them; lootValue += their Meat + Mustard + Metal (0x507EC4C)",
                  dStates == n && dCount >= n && dCount <= inside && dValue == dCount * per,
                  $"states +{dStates}, lootCount +{dCount}, lootValue +{dValue} (want {n}, {n}..{inside} (the scan before the lever: {scanned}), lootCount added x {per}; {inside} cubes in {n} entries; cube TotalMaterials {per})");
            string ex = TakeExceptions();
            Check(tag + ": no exception", ex.Length == 0, ex);
        }

        // ---- L + H --------------------------------------------------------------------------------------------------------
        static object InventorySaveData()
        {
            var t = GameType("Footlong.InventoryManager");
            var inst = typeof(Singleton<>).MakeGenericType(t).GetProperty("I", Any).GetValue(null);
            return inst == null ? null : FindP(t, "SaveData").GetValue(inst);
        }
        static object EconomySaveData()
        {
            var t = GameType("Footlong.EconomyManager");
            var inst = typeof(Singleton<>).MakeGenericType(t).GetProperty("I", Any).GetValue(null);
            return inst == null ? null : FindP(t, "SaveData").GetValue(inst);
        }
        static Currencies EconomyTotals() => (Currencies)GameType("Footlong.EconomyManager").GetMethod("GetCurrencies", Any).Invoke(null, null);
        static bool IsDef(ExternalReference r, ItemDef d) => r.TryGetAsset<ItemDef>(out ItemDef x) && x == d;
        static int CountInInventory(object inv, ItemDef d, out int queued)
        {
            queued = 0; int n = 0;
            foreach (var page in (IList)GetP(inv, "InventoryPages"))
                foreach (var item in (IList)GetF(page, "items"))
                {
                    var st = (Footlong.Serialization.CompoundObjectState)GetF(item, "contents");
                    if (st != null && st.Objects.Any(o => IsDef(o.ItemDef, d))) n++;
                }
            foreach (Footlong.Serialization.CompoundObjectState st in (IList)GetP(inv, "DumpQueue"))
                if (st != null && st.Objects.Any(o => IsDef(o.ItemDef, d))) queued++;
            return n;
        }

        IEnumerator StepLH()
        {
            const string tagL = "L (level end)", tagH = "H (Hub)";
            if (tubeCubeDef == null) tubeCubeDef = meatCfg.TwoHundredUnitResolvedDef;
            var cubeDef = tubeCubeDef;
            var fac = Singleton<Facility>.I;
            bool keep = false;
            try { keep = Facility.Run.config.GetMode().keepExtractedLoot; } catch (Exception) { }
            int statesOfCube = ((IList)GetF(fac, "extractedLoot")).Cast<Footlong.Serialization.CompoundObjectState>().Count(s => s != null && s.Objects.Any(o => IsDef(o.ItemDef, cubeDef)));
            object inv = InventorySaveData();
            int inv0 = inv != null ? CountInInventory(inv, cubeDef, out int q0) : -1;
            SetCur(300, 0, 0);
            Info(tagL, $"mode keepExtractedLoot {keep}; extracted states of '{cubeDef.name}' this level {statesOfCube}; in inventory before {inv0}; run resources {Str(vendOS.GetCurrency())}");
            TakeExceptions();
            try { fac.PlayerEnteredGrinderToHub(); }
            catch (Exception e) { Check(tagL + ": Facility.PlayerEnteredGrinderToHub", false, Full(e)); yield break; }
            FacilityScoreboard board = null;
            for (float w = Time.realtimeSinceStartup + 180f; Time.realtimeSinceStartup < w && (board = FindFirstObjectByType<FacilityScoreboard>()) == null;) yield return new WaitForSecondsRealtime(0.5f);
            Check(tagL + ": the scoreboard scene loads", board != null, "");
            if (board == null) yield break;
            for (float w = Time.realtimeSinceStartup + 30f; Time.realtimeSinceStartup < w;)
            {
                inv = InventorySaveData();
                if (inv != null && ((IList)GetP(inv, "DumpQueue")).Count == 0) break;
                yield return null;
            }
            yield return new WaitForSecondsRealtime(1f);
            int inv1 = inv != null ? CountInInventory(inv, cubeDef, out int q1) : -1;
            Check(tagL + ": the extracted cubes arrive in the inventory when the mode keeps extracted loot (FacilityScoreboard 0x5084018, WorkOnDumpQueue 0x4CDD708)",
                  inv1 - inv0 == (keep ? statesOfCube : 0), $"'{cubeDef.name}' in inventory {inv0} -> {inv1} (want +{(keep ? statesOfCube : 0)})");
            string ex = TakeExceptions();
            Check(tagL + ": no exception", ex.Length == 0, ex);

            try { board.ButtonContinue(); } catch (Exception e) { Check(tagL + ": FacilityScoreboard.ButtonContinue", false, Full(e)); yield break; }
            // the Hub: the Facility and the scoreboard gone, then a VendOS (inactive ones too: brought up the game's way)
            // with a RecyclR that comes up in Hub mode
            VOS hub = null;
            var tried = new HashSet<int>();
            for (float w = Time.realtimeSinceStartup + 240f; Time.realtimeSinceStartup < w && hub == null;)
            {
                yield return new WaitForSecondsRealtime(1f);
                if (Singleton<Facility>.I != null || FindFirstObjectByType<FacilityScoreboard>() != null) continue;
                var cands = FindObjectsByType<VOS>(FindObjectsInactive.Include, FindObjectsSortMode.None)
                    .Where(v => v != null && v.gameObject.scene.IsValid() && v.GetComponentsInChildren<RecyclR>(true).Any() && !tried.Contains(v.GetInstanceID())).ToList();
                foreach (var v in cands)
                {
                    tried.Add(v.GetInstanceID());
                    if (!v.InHubMode) yield return BringUp(v);
                    if (v != null && v.InHubMode) { hub = v; break; }
                }
            }
            Check(tagH + ": the Hub loads with its Vendo (VendOS in Hub mode with RecyclR)", hub != null, "");
            if (hub == null) yield break;
            yield return new WaitForSecondsRealtime(2f);
            Currencies run = default; string runErr = "";
            try { run = hub.InternalCurrency; } catch (Exception e) { runErr = Full(e); }
            Check(tagH + ": the run's Vendo resources are gone after the level change (VendOS.ValidateState 0x4F2173C)", runErr.Length == 0 && run.Meat == 0 && run.Metal == 0 && run.Mustard == 0, $"{Str(run)} {runErr}");

            yield return BringUp(hub);
            var app = hub.AllApps.OfType<RecyclR>().FirstOrDefault();
            if (app == null) { Check(tagH + ": Hub RecyclR", false, ""); yield break; }
            object econ = EconomySaveData();
            try { FindP(econ.GetType(), "IsDirty").SetValue(econ, false); } catch (Exception) { }
            GameObject cube = null;
            try { cube = Items.SpawnItem(cubeDef, hub.transform.position + Vector3.up * 2f, Quaternion.identity); } catch (Exception e) { Check(tagH + ": spawn a cube", false, Full(e)); yield break; }
            yield return null;
            var start = hub.GetCurrency();
            Currencies want = default; string why = "";
            try { want = ExpectedCredit(hub, app, cubeDef, out why); } catch (Exception e) { why = Full(e); }
            economyLines.Clear(); TakeExceptions();
            string how = null;
            yield return Recycle(hub, app, cube, s => how = s);
            yield return null;
            var end = hub.GetCurrency();
            var totals = EconomyTotals();
            Check(tagH + ": recycling in the Hub Vendo raises the economy totals by the credit (RecyclR -> EconomyManager.AddCurrency 0x4CF987C)",
                  end.Meat - start.Meat == want.Meat && end.Metal - start.Metal == want.Metal && end.Mustard - start.Mustard == want.Mustard && end.Money == start.Money
                  && totals.Meat == end.Meat && totals.Metal == end.Metal && totals.Mustard == end.Mustard,
                  $"{Str(start)} -> {Str(end)} (want +{Str(want)}); {why}; {how}");
            string line = economyLines.LastOrDefault() ?? "";
            Check(tagH + ": '[Economy] Added currencies' prints the new totals", line.Contains($"Meat={end.Meat}") && line.Contains($"Metal={end.Metal}") && line.Contains($"Mustard={end.Mustard}") && line.Contains($"Money={end.Money}"), line);
            bool dirty = false;
            try { dirty = (bool)FindP(econ.GetType(), "IsDirty").GetValue(econ); } catch (Exception) { }
            Check(tagH + ": the economy save is requested (SetDirtyAndSave marks it dirty; the write is blocked by the probe)", dirty, $"IsDirty {dirty}");
            ex = TakeExceptions();
            Check(tagH + ": no exception", ex.Length == 0, ex);
        }
    }
}
