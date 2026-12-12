using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text;
using Footlong;
using Footlong.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-save: the Hub's save and restore, end to end (port/REPAIRS.md #160-#163). Run it in the Hub.
    //  1. Setup: a known item (a pistol magazine) is spawned and stored in a free inherent pocket of the player, and the
    //     player's health is set to half.
    //  2. Truth A: the player's state read straight from the scene (Unity components, not the save code): health, each
    //     occupied non-cosmetic wearable slot -> the ItemDef of its stored object, each occupied inherent pocket ->
    //     the ItemDef of its stored object, the held items.
    //  3. Save: the game's HubPlayerStateSaver.SaveHubPlayerState, then the profile is written now (SaveDataScope.Save
    //     (immediate: true), what SaveManager.LateUpdate does one frame later). The file
    //     <persistentDataPath>/SaveData/Profile<n>/footlong.base/PlayerHubState.json.gz is decompressed and parsed with
    //     the probe's own JSON reader (not Newtonsoft, not the game's loader) and compared with truth A: every wearable,
    //     pocket and held item must be in the file with the same ItemDef; CurrentHealth = the live health;
    //     HealthSaved = false (SaveHubPlayerState passes false, 0x4C63220).
    //  4. Load: a fresh SaveDataScope over the same profile folder loads the file with the game's loader; its
    //     PlayerState is compared field by field (reflection, [JsonIgnore] fields skipped) with the in-memory one that
    //     was written.
    //  5. Restore: the test item is taken out of the pocket and destroyed, health is set to a quarter, then the game's
    //     RestoreHubPlayerState runs. Truth B (same scene reader) must equal truth A item for item, the wearables must
    //     be new instances (RestoreWearables re-creates them), the test item must be back in its pocket, and health must
    //     be MaxHealth (HealthSaved false -> SetHealth(_maxHealth), 0x4D11B18).
    //  6. Clear: ClearHubPlayerState -> the file's PlayerState is null and RestoreHubPlayerState reports false.
    //  6b. Facility (#164): IsRunInProgress must agree with FacilityRunInProgress.json.gz (probe reader); SaveRunHistory
    //     appends a probe run that must be the file's last entry, field by field; the probe run is removed again.
    //  6c. Challenges (#165): IsChallengeComplete over probe keys put into ChallengesSaveData.Scores in memory (the id's
    //     last '/' segment, then + "1"; score 0 is not complete - the lookup order of 0x4C19680); keys removed again.
    //  7. Loose items: a second test item is dropped loose in the Hub; AutoStoreLooseItems.Autosave writes
    //     HubItemsAutosave.json.gz (parsed with the probe's reader: the test item must be in objectStates); the loose
    //     item is destroyed and RestoreAutosave must queue every saved state into the inventory's DumpQueue and clear the
    //     autosave (file objectStates null). The queued entries are removed again in the same frame (the scene's other
    //     loose items still exist, so a real dump would duplicate them).
    //  8. Cleanup: the test item leaves the pocket, health goes back to max, and the Hub state is saved again.
    // Oracle: steps 3 and 7 compare the scene with the bytes on disk through a reader that shares no code with the game's
    // serializer; step 5 compares the scene after restore with the scene before save (truth A), not with anything the
    // restore code computed; steps 3 and 5's health values come from the machine code (the constant false passed to
    // SaveState, the _maxHealth select in RestoreState). Step 4 is the only self-consistency check (game loader vs game
    // writer, compared field by field).
    // Logs "[PortTest] save: PASS|FAIL <check> | <detail>" per check and "[PortTest] save: N passed, M failed".
    public sealed class SaveRoundTripProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;
        const string Ns = "footlong.base";

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-save") < 0) return;
            var go = new GameObject("PortTest.SaveRoundTripProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<SaveRoundTripProbe>();
        }

        int passed, failed;

        void Check(string what, bool ok, string detail = "")
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] save: {(ok ? "PASS" : "FAIL")} {what}" + (detail.Length > 0 ? " | " + detail : ""));
        }

        static void Log(string s) => Debug.Log("[PortTest] save: " + s);

        bool Step(string name, Action run)
        {
            try { run(); return true; }
            catch (Exception e)
            {
                Check(name, false, "threw " + (e is TargetInvocationException t && t.InnerException != null ? t.InnerException : e));
                return false;
            }
        }

        Player player;
        object profile;
        Pocket testPocket;
        Storable testStored;
        string testRef;
        Snap truthA;
        readonly List<int> wearIdsA = new List<int>();
        string hubFile, autosaveFile;

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while ((player = Singleton<Player>.I) == null || Singleton<HubPlayerStateSaver>.I == null || FindFirstObjectByType<AutoStoreLooseItems>() == null)
            {
                if (Time.realtimeSinceStartup - t0 > 300f) { Log("no Hub (Player + HubPlayerStateSaver + AutoStoreLooseItems) within 300 s"); yield break; }
                yield return null;
            }
            for (int i = 0; i < 300; i++) yield return null;   // settle: Player.Start's restore, the inventory dump queue
            profile = typeof(SaveManager).GetProperty("CurrentProfile", Any).GetValue(null);
            hubFile = FilePath("PlayerHubState");
            autosaveFile = FilePath("HubItemsAutosave");
            Log($"profile {SaveManager.CurrentProfileIndex}; hub state file {hubFile}; loose-item autosave file {autosaveFile}");

            if (!Step("setup", Setup)) { Summary(); yield break; }
            for (int i = 0; i < 10; i++) yield return null;
            if (!Step("truth A", () => { truthA = Read(player); Log("truth A (scene before save): " + truthA); WearIds(wearIdsA); })) { Summary(); yield break; }
            Step("save", SaveAndCheckFile);
            Step("load (fresh scope, field by field)", LoadAndCompare);
            Step("mutate", Mutate);
            for (int i = 0; i < 5; i++) yield return null;
            Step("restore", () =>
            {
                Singleton<HubPlayerStateSaver>.I.RestoreHubPlayerState(out bool restored);
                Check("RestoreHubPlayerState reports restored", restored);
            });
            for (int i = 0; i < 10; i++) yield return null;
            Step("truth B", CompareAfterRestore);
            Step("clear", ClearAndCheck);
            Step("facility run data", FacilityRunData);
            Step("challenge save data", ChallengeSaveData);
            for (int i = 0; i < 5; i++) yield return null;
            GameObject loose = null;
            Step("autosave", () => loose = AutosaveAndCheck());
            for (int i = 0; i < 5; i++) yield return null;
            Step("restore autosave", () => RestoreAutosaveAndCheck(loose));
            Step("cleanup", Cleanup);
            Summary();
        }

        void Summary() => Log($"{passed} passed, {failed} failed");

        // ---------- the profile, through reflection (the kit does not reference Footlong.Save) ----------
        string FilePath(string name) =>
            (string)profile.GetType().GetMethod("GetFilePath", new[] { typeof(string), typeof(string) }).Invoke(profile, new object[] { Ns, name }) + ".json.gz";

        void WriteNow() => profile.GetType().GetMethod("Save", Any).Invoke(profile, new object[] { true });

        static object GetOrCreate(object scope, Type component, string name)
        {
            var m = scope.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance).First(x => x.Name == "GetOrCreateComponent"
                && x.GetParameters().Length == 2 && x.GetParameters()[0].ParameterType == typeof(string));
            return m.MakeGenericMethod(component).Invoke(scope, new object[] { Ns, name });
        }

        static Type HubStateType => typeof(HubPlayerStateSaver).GetNestedType("SavedPlayerHubState", Any);

        static string ReadGz(string path)
        {
            using (var fs = File.OpenRead(path))
            using (var gz = new GZipStream(fs, CompressionMode.Decompress))
            using (var r = new StreamReader(gz))
                return r.ReadToEnd();
        }

        // ---------- the scene's truth ----------
        sealed class Snap
        {
            public float health;
            public readonly SortedDictionary<string, string> wear = new SortedDictionary<string, string>();
            public readonly SortedDictionary<string, string> pockets = new SortedDictionary<string, string>();
            public string left, right;

            public override string ToString() =>
                $"health {health:F1}; wearables [{string.Join(", ", wear.Select(kv => kv.Key + "=" + kv.Value))}]; " +
                $"pockets [{string.Join(", ", pockets.Select(kv => kv.Key + "=" + kv.Value))}]; held L={left ?? "-"} R={right ?? "-"}";
        }

        static string ItemRef(GameObject go)
        {
            if (go == null) return null;
            var root = go.GetComponent<SerializableObjectRoot>() ?? go.GetComponentInParent<SerializableObjectRoot>();
            return root != null ? root.ItemDef.ToString() : "(no SerializableObjectRoot: " + go.name + ")";
        }

        static string PocketKey(Pocket p, Dictionary<string, int> seen)
        {
            string k = string.IsNullOrEmpty(p.tag) ? "(untagged)" : p.tag;
            seen.TryGetValue(k, out int n); seen[k] = n + 1;
            return n == 0 ? k : k + "#" + n;
        }

        static Snap Read(Player p)
        {
            var s = new Snap { health = p.CurrentHealth };
            foreach (var slot in p.wearableSlots.NonCosmeticSlots())
                if (slot.Occupied) s.wear[slot.slot + "/" + slot.gloveHand] = ItemRef(slot.Storage.GetObjectToSerialize());
            var seen = new Dictionary<string, int>();
            foreach (var pocket in p.pockets.AllPockets())
            {
                string key = PocketKey(pocket, seen);
                if (pocket.Occupied) s.pockets[key] = ItemRef(pocket.GetMainStored()?.gameObject);
            }
            if (p.LeftInteractionHand != null && p.LeftInteractionHand.IsHoldingSomething) s.left = ItemRef(p.LeftInteractionHand.HoldingInteractable?.gameObject);
            if (p.RightInteractionHand != null && p.RightInteractionHand.IsHoldingSomething) s.right = ItemRef(p.RightInteractionHand.HoldingInteractable?.gameObject);
            return s;
        }

        void WearIds(List<int> ids)
        {
            ids.Clear();
            foreach (var slot in player.wearableSlots.NonCosmeticSlots())
                if (slot.Occupied) { var go = slot.Storage.GetObjectToSerialize(); ids.Add(go != null ? go.GetInstanceID() : 0); }
        }

        // ---------- steps ----------
        static readonly string[] Candidates = { "M1911A1_7rd_Magazine", "M1911A1", "Round_45ACP_FMJ_M1911" };

        static Footlong.Content.ItemDef FindItem(string name)
        {
            foreach (var d in Footlong.Content.ContentLoadManager.GetAssetsOfType<Footlong.Content.ItemDef>())
                if (d != null && d.name == name) return d;
            return null;
        }

        Storable Spawn(Footlong.Content.ItemDef def, Vector3 pos)
        {
            var go = Items.SpawnItem(def, pos, Quaternion.identity);
            if (go == null) return null;
            return go.GetComponent<Storable>() ?? go.GetComponentInChildren<Storable>();
        }

        void Setup()
        {
            var head = player.transform;
            foreach (var name in Candidates)
            {
                var def = FindItem(name);
                if (def == null) continue;
                var st = Spawn(def, head.position + head.forward * 0.5f + Vector3.up * 1.2f);
                if (st == null) continue;
                foreach (var pocket in player.pockets.AllPockets())
                {
                    if (pocket.Occupied || pocket.virtualPocket || !pocket.CanStore(st)) continue;
                    pocket.Store(st, easeIn: false);
                    if (pocket.Occupied && pocket.GetMainStored() == st)
                    {
                        testPocket = pocket; testStored = st; testRef = ItemRef(st.gameObject);
                        break;
                    }
                }
                if (testPocket != null) break;
                Destroy(st.gameObject);
            }
            Check("setup: test item stored in a free inherent pocket", testPocket != null,
                testPocket != null ? $"{testRef} in pocket '{testPocket.tag}'" : "no candidate item fits a free pocket");
            player.SetHealth(player.MaxHealth * 0.5f);
            Check("setup: health set to half", Mathf.Abs(player.CurrentHealth - player.MaxHealth * 0.5f) < 0.01f, $"{player.CurrentHealth:F1} of {player.MaxHealth:F1}");
        }

        void SaveAndCheckFile()
        {
            float liveHealth = player.CurrentHealth;
            typeof(HubPlayerStateSaver).GetMethod("SaveHubPlayerState", Any).Invoke(null, null);
            WriteNow();
            Check("save: file exists", File.Exists(hubFile), hubFile);
            string json = ReadGz(hubFile);
            Log("saved file (" + json.Length + " chars): " + (json.Length > 1500 ? json.Substring(0, 1500) + "..." : json));
            var root = MiniJson.Parse(json);
            var ps = MiniJson.At(root, "Data", "PlayerState") as Dictionary<string, object>;
            Check("save: PlayerState written", ps != null);
            if (ps == null) return;
            Check("save: HealthSaved = false (SaveState(false))", Equals(ps.Get("HealthSaved"), false), $"{ps.Get("HealthSaved")}");
            Check("save: CurrentHealth = live health", ps.Get("CurrentHealth") is double h && System.Math.Abs(h - liveHealth) < 1e-3, $"file {ps.Get("CurrentHealth")} live {liveHealth}");
            // wearables: slot/hand -> item refs in the file
            var fileWear = new Dictionary<string, List<string>>();
            foreach (var w in MiniJson.List(ps.Get("Wearables")))
            {
                var d = (Dictionary<string, object>)w;
                fileWear[d.Get("Slot") + "/" + d.Get("GloveHand")] = ObjectRefs(d.Get("State"));
            }
            foreach (var kv in truthA.wear)
                Check($"save: wearable {kv.Key} in file", fileWear.TryGetValue(kv.Key, out var refs) && refs.Contains(kv.Value), $"scene {kv.Value}, file {(refs != null ? string.Join("+", refs) : "missing")}");
            Check("save: wearable count", fileWear.Count == truthA.wear.Count, $"scene {truthA.wear.Count}, file {fileWear.Count}");
            // pockets: tag -> item refs
            var filePockets = new Dictionary<string, List<string>>();
            var seen = new Dictionary<string, int>();
            foreach (var pk in MiniJson.List(ps.Get("Pockets")))
            {
                var d = (Dictionary<string, object>)pk;
                string tag = d.Get("tag") as string;
                string k = string.IsNullOrEmpty(tag) ? "(untagged)" : tag;
                seen.TryGetValue(k, out int n); seen[k] = n + 1;
                filePockets[n == 0 ? k : k + "#" + n] = ObjectRefs(MiniJson.At(d, "state", "contents"));
            }
            foreach (var kv in truthA.pockets)
                Check($"save: pocket {kv.Key} in file", filePockets.TryGetValue(kv.Key, out var refs) && refs.Contains(kv.Value), $"scene {kv.Value}, file {(refs != null ? string.Join("+", refs) : "missing")}");
            Check("save: pocket count", filePockets.Count == truthA.pockets.Count, $"scene {truthA.pockets.Count}, file {filePockets.Count}");
            Check("save: test item in the file", testRef != null && filePockets.Values.Any(r => r.Contains(testRef)), testRef ?? "-");
            // held items
            Check("save: left hand", SameHeld(truthA.left, ps.Get("HoldingInHandLeft")), $"scene {truthA.left ?? "-"}");
            Check("save: right hand", SameHeld(truthA.right, ps.Get("HoldingInHandRight")), $"scene {truthA.right ?? "-"}");
        }

        static bool SameHeld(string scene, object file)
        {
            if (scene == null) return file == null;
            return file is Dictionary<string, object> d && ObjectRefs(d.Get("State")).Contains(scene);
        }

        // the ItemDef refs of a serialized CompoundObjectState {"Objects":[{"ItemDef":"extref://..."}, ...]}
        static List<string> ObjectRefs(object compound)
        {
            var r = new List<string>();
            foreach (var o in MiniJson.List(MiniJson.At(compound, "Objects")))
                if (o is Dictionary<string, object> d && d.Get("ItemDef") is string s) r.Add(s);
            return r;
        }

        void LoadAndCompare()
        {
            var mem = HubStateType.GetProperty("PlayerState").GetValue(GetOrCreate(profile, HubStateType, "PlayerHubState"));
            string root = (string)profile.GetType().GetField("_rootFolder", Any).GetValue(profile);
            var settings = typeof(SaveManager).GetMethod("GetJsonSettings", Any).Invoke(null, null);
            var fresh = Activator.CreateInstance(profile.GetType(), root, settings);
            var loaded = HubStateType.GetProperty("PlayerState").GetValue(GetOrCreate(fresh, HubStateType, "PlayerHubState"));
            var diffs = new List<string>();
            Diff("PlayerState", mem, loaded, diffs, 0);
            Check("load: the file loads back into an equal SavedPlayerState (field by field)", mem != null && diffs.Count == 0,
                mem == null ? "in-memory PlayerState is null" : diffs.Count == 0 ? "no differences" : string.Join("; ", diffs.Take(20)));
        }

        void Mutate()
        {
            if (testPocket != null && testStored != null)
            {
                testPocket.Remove(testStored);
                Destroy(testStored.gameObject);
                testStored = null;
            }
            player.SetHealth(player.MaxHealth * 0.25f);
            Log($"mutated: test item removed from its pocket and destroyed, health {player.CurrentHealth:F1}");
        }

        void CompareAfterRestore()
        {
            var b = Read(player);
            Log("truth B (scene after restore): " + b);
            Check("restore: health = MaxHealth (HealthSaved false)", Mathf.Abs(b.health - player.MaxHealth) < 0.01f, $"{b.health:F1} of {player.MaxHealth:F1}");
            Check("restore: wearables equal truth A", b.wear.SequenceEqual(truthA.wear), $"A [{string.Join(", ", truthA.wear)}] B [{string.Join(", ", b.wear)}]");
            Check("restore: pockets equal truth A", b.pockets.SequenceEqual(truthA.pockets), $"A [{string.Join(", ", truthA.pockets)}] B [{string.Join(", ", b.pockets)}]");
            Check("restore: held items equal truth A", b.left == truthA.left && b.right == truthA.right, $"A L={truthA.left ?? "-"} R={truthA.right ?? "-"}; B L={b.left ?? "-"} R={b.right ?? "-"}");
            var idsB = new List<int>(); WearIds(idsB);
            Check("restore: wearables are re-created instances", truthA.wear.Count == 0 || !idsB.Intersect(wearIdsA).Any(), $"A ids [{string.Join(",", wearIdsA)}] B ids [{string.Join(",", idsB)}]");
            if (testPocket != null)
            {
                var back = testPocket.Occupied ? testPocket.GetMainStored() : null;
                Check("restore: test item back in its pocket", back != null && ItemRef(back.gameObject) == testRef, back != null ? ItemRef(back.gameObject) : "pocket empty");
                testStored = back;
            }
        }

        void ClearAndCheck()
        {
            HubPlayerStateSaver.ClearHubPlayerState();
            WriteNow();
            var root = MiniJson.Parse(ReadGz(hubFile));
            var data = MiniJson.At(root, "Data") as Dictionary<string, object>;
            Check("clear: file PlayerState is null", data != null && data.ContainsKey("PlayerState") && data["PlayerState"] == null, data != null ? "keys " + string.Join(",", data.Keys) : "no Data");
            Singleton<HubPlayerStateSaver>.I.RestoreHubPlayerState(out bool restored);
            Check("clear: RestoreHubPlayerState reports nothing restored", !restored);
        }

        // Facility (#164): IsRunInProgress against the file; SaveRunHistory appends a probe entry that must reach the file,
        // then the entry is removed again (the history is left as it was). SaveInProgressRun / ClearInProgressRun /
        // ClearRunHistory are not called: in the Hub they would overwrite or wipe the player's real data.
        void FacilityRunData()
        {
            string inProgressFile = FilePath("FacilityRunInProgress");
            bool inProgress = Facility.IsRunInProgress(out FacilityRun run);
            bool fileHasRun = File.Exists(inProgressFile) && MiniJson.At(MiniJson.Parse(ReadGz(inProgressFile)), "Data", "run") != null;
            Check("facility: IsRunInProgress agrees with FacilityRunInProgress.json.gz", inProgress == fileHasRun && inProgress == (run != null),
                $"returned {inProgress}, run {(run != null ? "set" : "null")}, file {(File.Exists(inProgressFile) ? (fileHasRun ? "has a run" : "run null") : "absent")}");

            string historyFile = FilePath("FacilityRunHistory");
            var history = typeof(Facility).GetMethod("LoadRunHistory", Any).Invoke(null, null);
            var runs = (IList)history.GetType().GetProperty("Runs").GetValue(history);
            int before = runs.Count;
            var probeRun = new Facility.HistoricRun(new DateTime(2001, 2, 3, 4, 5, 6, DateTimeKind.Utc), 7, 8, true, 424242);
            Facility.SaveRunHistory(probeRun);
            WriteNow();
            var fileRuns = MiniJson.List(MiniJson.At(MiniJson.Parse(ReadGz(historyFile)), "Data", "Runs"));
            var last = fileRuns.Count > 0 ? fileRuns[fileRuns.Count - 1] as Dictionary<string, object> : null;
            Check("facility: SaveRunHistory appended the run to FacilityRunHistory.json.gz",
                runs.Count == before + 1 && fileRuns.Count == before + 1 && last != null && Equals(last.Get("score"), 424242.0)
                && Equals(last.Get("depthBiome"), 7.0) && Equals(last.Get("depthLevel"), 8.0) && Equals(last.Get("died"), true),
                $"list {before} -> {runs.Count}, file {fileRuns.Count}, last {(last != null ? string.Join(",", last.Select(kv => kv.Key + "=" + kv.Value)) : "-")}");
            runs.RemoveAt(runs.Count - 1);
            history.GetType().GetMethod("SetDirtyAndSave", Any).Invoke(history, null);
            WriteNow();
            int after = MiniJson.List(MiniJson.At(MiniJson.Parse(ReadGz(historyFile)), "Data", "Runs")).Count;
            Check("facility: probe run removed again", after == before, $"file {after}, was {before}");
        }

        // Challenges (#165): IsChallengeComplete looks the id's last '/' segment up in ChallengesSaveData.Scores, then the
        // segment + "0" and + "1" (0x4C19680). Probe keys are put into the in-memory Scores and removed again; the
        // component is never marked dirty, so nothing reaches the file.
        void ChallengeSaveData()
        {
            var cm = typeof(Player).Assembly.GetType("Challenge_Manager");
            var loc = cm.GetField("SaveComponentName", Any).GetValue(null);
            string ns = (string)loc.GetType().GetProperty("Namespace").GetValue(loc), name = (string)loc.GetType().GetProperty("Name").GetValue(loc);
            var dataType = typeof(Player).Assembly.GetType("Footlong.Challenge.ChallengesSaveData");
            var m = profile.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance).First(x => x.Name == "GetOrCreateComponent"
                && x.GetParameters().Length == 2 && x.GetParameters()[0].ParameterType == typeof(string));
            var data = m.MakeGenericMethod(dataType).Invoke(profile, new object[] { ns, name });
            var scores = (IDictionary<string, int>)dataType.GetProperty("Scores").GetValue(data);
            var locType = cm.GetMethod("IsChallengeComplete", Any).GetParameters()[0].ParameterType;
            bool Complete(string term)
            {
                object id = Activator.CreateInstance(locType);
                locType.GetField("mTerm").SetValue(id, term);
                return (bool)cm.GetMethod("IsChallengeComplete", Any).Invoke(null, new[] { id });
            }
            const string k = "PortTestProbeChallenge";
            try
            {
                Check("challenges: unknown id is not complete", !Complete("Challenges/" + k));
                scores[k] = 5;
                Check("challenges: last '/' segment is the key", Complete("Challenges/Group/" + k));
                scores.Remove(k);
                scores[k + "1"] = 3;
                Check("challenges: falls back to key + \"1\"", Complete("Challenges/" + k));
                scores[k + "1"] = 0;
                Check("challenges: score 0 is not complete", !Complete("Challenges/" + k));
            }
            finally
            {
                scores.Remove(k); scores.Remove(k + "1");
            }
            Log($"challenges: {ns}/{name} holds {scores.Count} score(s); probe keys removed");
        }

        GameObject AutosaveAndCheck()
        {
            var auto = FindFirstObjectByType<AutoStoreLooseItems>();
            if ((bool)typeof(AutoStoreLooseItems).GetField("hasStored", Any).GetValue(auto))
            {
                Check("autosave: AutoStoreLooseItems has not stored yet", false, "hasStored is already true (scene exit started?) - Autosave is a no-op");
                return null;
            }
            Storable loose = null;
            foreach (var name in Candidates)
            {
                var def = FindItem(name);
                if (def == null) continue;
                var head = player.transform;
                loose = Spawn(def, head.position + head.forward * 1.0f + Vector3.up * 0.3f);
                if (loose != null) break;
            }
            Check("autosave: loose test item spawned", loose != null);
            if (loose == null) return null;
            string looseRef = ItemRef(loose.gameObject);
            typeof(AutoStoreLooseItems).GetMethod("Autosave", Any).Invoke(auto, null);
            WriteNow();
            string json = ReadGz(autosaveFile);
            Log("autosave file (" + json.Length + " chars): " + (json.Length > 1000 ? json.Substring(0, 1000) + "..." : json));
            var states = MiniJson.At(MiniJson.Parse(json), "Data", "objectStates");
            var list = MiniJson.List(states);
            Check("autosave: objectStates written", states != null, $"{list.Count} loose item state(s)");
            Check("autosave: the loose test item is in objectStates", list.Any(s => ObjectRefs(s).Contains(looseRef)), looseRef);
            int live = FindObjectsByType<Storable>(FindObjectsInactive.Exclude, FindObjectsSortMode.None).Count(s =>
                s.gameObject.activeInHierarchy && !s.GetComponent<DoNotAutoStore>() && (s.interactable == null || !s.interactable.Root.IsBeingHeld));
            Log($"autosave: {list.Count} state(s) in the file; {live} loose storable(s) in the scene (a compound counts once in the file)");
            autosaveStates = list.Count;
            autosaveRef = looseRef;
            return loose.gameObject;
        }

        int autosaveStates;
        string autosaveRef;

        void RestoreAutosaveAndCheck(GameObject loose)
        {
            if (loose == null) return;
            Destroy(loose);
            var auto = FindFirstObjectByType<AutoStoreLooseItems>();
            var invType = typeof(Player).Assembly.GetType("Footlong.InventoryManager");
            var inv = FindFirstObjectByType(invType);
            var saveData = FindProperty(invType, "SaveData").GetValue(inv);
            var queue = (IList)saveData.GetType().GetProperty("DumpQueue").GetValue(saveData);
            int before = queue.Count;
            typeof(AutoStoreLooseItems).GetMethod("RestoreAutosave", Any).Invoke(auto, null);
            int added = queue.Count - before;
            var addedItems = new List<object>();
            for (int i = before; i < queue.Count; i++) addedItems.Add(queue[i]);
            // undo now, in this frame: InventoryManager.Update has not seen them, and the scene's loose items still exist
            for (int i = queue.Count - 1; i >= before; i--) queue.RemoveAt(i);
            Check("restore autosave: every saved state queued into the inventory", added == autosaveStates, $"queued {added}, file had {autosaveStates}");
            Check("restore autosave: the test item queued", addedItems.OfType<CompoundObjectState>().Any(c => c.Objects.Any(o => o.ItemDef.ToString() == autosaveRef)), autosaveRef);
            WriteNow();
            var states = MiniJson.At(MiniJson.Parse(ReadGz(autosaveFile)), "Data");
            Check("restore autosave: autosave cleared (objectStates null)", states is Dictionary<string, object> d && d.ContainsKey("objectStates") && d["objectStates"] == null);
            Log($"restore autosave: removed the {added} queued entr(y/ies) again (the probe leaves the inventory as it was)");
        }

        static PropertyInfo FindProperty(Type t, string name)
        {
            for (; t != null; t = t.BaseType)
            {
                var p = t.GetProperty(name, Any | BindingFlags.DeclaredOnly);
                if (p != null) return p;
            }
            throw new MissingMemberException(name);
        }

        void Cleanup()
        {
            if (testPocket != null && testPocket.Occupied)
            {
                var st = testPocket.GetMainStored();
                if (st != null && ItemRef(st.gameObject) == testRef) { testPocket.Remove(st); Destroy(st.gameObject); }
            }
            player.SetHealth(player.MaxHealth);
            typeof(HubPlayerStateSaver).GetMethod("SaveHubPlayerState", Any).Invoke(null, null);
            WriteNow();
            Log("cleanup: test item removed, health max, Hub state saved again");
        }

        // ---------- field-by-field comparison (no serializer involved) ----------
        static void Diff(string path, object a, object b, List<string> diffs, int depth)
        {
            if (diffs.Count >= 40 || depth > 20) return;
            if (a == null || b == null)
            {
                if (!(a == null && b == null)) diffs.Add($"{path}: {Show(a)} vs {Show(b)}");
                return;
            }
            var t = a.GetType();
            if (t != b.GetType()) { diffs.Add($"{path}: type {t.Name} vs {b.GetType().Name}"); return; }
            if (a is float fa)
            {
                float fb = (float)b;
                if (!(fa == fb || System.Math.Abs(fa - fb) <= 1e-6f * System.Math.Max(1f, System.Math.Abs(fa)))) diffs.Add($"{path}: {fa:R} vs {fb:R}");
                return;
            }
            if (a is double da)
            {
                double db = (double)b;
                if (!(da == db || System.Math.Abs(da - db) <= 1e-12 * System.Math.Max(1.0, System.Math.Abs(da)))) diffs.Add($"{path}: {da:R} vs {db:R}");
                return;
            }
            if (t.IsPrimitive || t.IsEnum || a is string || a is decimal)
            {
                if (!a.Equals(b)) diffs.Add($"{path}: {Show(a)} vs {Show(b)}");
                return;
            }
            // ExternalReference / ExternalReference<T>: the reference string; Newtonsoft JTokens: their JSON text
            if (t.Name.StartsWith("ExternalReference", StringComparison.Ordinal) || (t.Namespace ?? "").StartsWith("Newtonsoft.Json", StringComparison.Ordinal))
            {
                if (a.ToString() != b.ToString()) diffs.Add($"{path}: {a} vs {b}");
                return;
            }
            if (a is UnityEngine.Object ua)
            {
                if (ua != (UnityEngine.Object)b) diffs.Add($"{path}: {ua} vs {b}");
                return;
            }
            if (a is IList la)
            {
                var lb = (IList)b;
                if (la.Count != lb.Count) { diffs.Add($"{path}: count {la.Count} vs {lb.Count}"); return; }
                for (int i = 0; i < la.Count; i++) Diff($"{path}[{i}]", la[i], lb[i], diffs, depth + 1);
                return;
            }
            if (a is IDictionary ma)
            {
                var mb = (IDictionary)b;
                if (ma.Count != mb.Count) { diffs.Add($"{path}: count {ma.Count} vs {mb.Count}"); return; }
                foreach (DictionaryEntry e in ma)
                {
                    if (!mb.Contains(e.Key)) { diffs.Add($"{path}: key {e.Key} missing"); continue; }
                    Diff($"{path}[{e.Key}]", e.Value, mb[e.Key], diffs, depth + 1);
                }
                return;
            }
            for (var tt = t; tt != null && tt != typeof(object) && tt != typeof(ValueType); tt = tt.BaseType)
                foreach (var f in tt.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly))
                {
                    if (f.GetCustomAttributes(false).Any(x => x.GetType().Name == "JsonIgnoreAttribute")) continue;
                    Diff(path + "." + f.Name, f.GetValue(a), f.GetValue(b), diffs, depth + 1);
                }
        }

        static string Show(object o) => o == null ? "null" : o is string s ? "\"" + s + "\"" : o.ToString();

        // ---------- a small JSON reader, independent of Newtonsoft and of the game's loader ----------
        static class MiniJson
        {
            public static object Parse(string s)
            {
                int i = 0;
                var v = Value(s, ref i);
                Ws(s, ref i);
                if (i != s.Length) throw new FormatException($"JSON: trailing text at {i}");
                return v;
            }

            public static object At(object o, params string[] path)
            {
                foreach (var k in path)
                {
                    if (!(o is Dictionary<string, object> d) || !d.TryGetValue(k, out o)) return null;
                }
                return o;
            }

            public static List<object> List(object o) => o as List<object> ?? new List<object>();

            static void Ws(string s, ref int i) { while (i < s.Length && char.IsWhiteSpace(s[i])) i++; }

            static void Expect(string s, ref int i, char c)
            {
                Ws(s, ref i);
                if (i >= s.Length || s[i] != c) throw new FormatException($"JSON: '{c}' expected at {i}");
                i++;
            }

            static bool Word(string s, ref int i, string w)
            {
                if (string.CompareOrdinal(s, i, w, 0, w.Length) != 0) return false;
                i += w.Length;
                return true;
            }

            static object Value(string s, ref int i)
            {
                Ws(s, ref i);
                if (i >= s.Length) throw new FormatException("JSON: unexpected end");
                char c = s[i];
                if (c == '{')
                {
                    i++;
                    var d = new Dictionary<string, object>();
                    Ws(s, ref i);
                    if (s[i] == '}') { i++; return d; }
                    while (true)
                    {
                        Ws(s, ref i);
                        string k = Str(s, ref i);
                        Expect(s, ref i, ':');
                        d[k] = Value(s, ref i);
                        Ws(s, ref i);
                        if (s[i] == ',') { i++; continue; }
                        Expect(s, ref i, '}');
                        return d;
                    }
                }
                if (c == '[')
                {
                    i++;
                    var l = new List<object>();
                    Ws(s, ref i);
                    if (s[i] == ']') { i++; return l; }
                    while (true)
                    {
                        l.Add(Value(s, ref i));
                        Ws(s, ref i);
                        if (s[i] == ',') { i++; continue; }
                        Expect(s, ref i, ']');
                        return l;
                    }
                }
                if (c == '"') return Str(s, ref i);
                if (Word(s, ref i, "true")) return true;
                if (Word(s, ref i, "false")) return false;
                if (Word(s, ref i, "null")) return null;
                int j = i;
                while (i < s.Length && "+-0123456789.eE".IndexOf(s[i]) >= 0) i++;
                if (j == i) throw new FormatException($"JSON: value expected at {i}");
                return double.Parse(s.Substring(j, i - j), NumberStyles.Float, CultureInfo.InvariantCulture);
            }

            static string Str(string s, ref int i)
            {
                Expect(s, ref i, '"');
                var sb = new StringBuilder();
                while (true)
                {
                    char c = s[i++];
                    if (c == '"') return sb.ToString();
                    if (c != '\\') { sb.Append(c); continue; }
                    char e = s[i++];
                    switch (e)
                    {
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'u': sb.Append((char)int.Parse(s.Substring(i, 4), NumberStyles.HexNumber, CultureInfo.InvariantCulture)); i += 4; break;
                        default: sb.Append(e); break;
                    }
                }
            }
        }
    }

    static class SaveProbeDictExt
    {
        public static object Get(this Dictionary<string, object> d, string k) => d != null && d.TryGetValue(k, out var v) ? v : null;
    }
}
