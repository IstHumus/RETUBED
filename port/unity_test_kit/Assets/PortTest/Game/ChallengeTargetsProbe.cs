using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-challengetargets (desktop, in extref://footlong.base/SceneDef_ChallengesRange): the targets a challenge
    // spawns carry their definition's settings (port/REPAIRS.md #564: Challenge.StartGroup did not copy scoreType /
    // hitType / multiHitType / scoreTarget, so rollingblockaccuracy's no-shoot targets were ordinary targets on PC).
    // For every challenge of the scene's Challenge_Manager whose bay is in the scene (not IPSC), and every target group:
    // the scene's challenge runner (Challenge) spawns the group with its own StartGroup, as a running challenge does;
    // each spawned ConfigurableRespawningBullseye is compared with its definition (the group's Bullseyes, then each
    // set's BullseyeDefinitions, in order): the four settings, and the no-shoot material exactly on no-shoot targets.
    // The targets, prefabs, and items of the group are removed again before the next one (not with Challenge.Reset,
    // which also rebuilds the manager's current challenge). The content has no target sets, so a made-up challenge with
    // one set of two targets (no-shoot / score target 3 / all hits; scored / endless / strongest) checks that path.
    // Nothing is fired and no challenge is started (IsRunning stays false).
    // Logs "[PortTest] challengetargets: <check>: PASS|FAIL ..." and "[PortTest] challengetargets: N passed, M failed".
    public sealed class ChallengeTargetsProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-challengetargets") < 0) return;
            var go = new GameObject("PortTest.ChallengeTargetsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<ChallengeTargetsProbe>();
        }

        const BindingFlags F = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        static readonly MethodInfo StartGroup = typeof(Challenge).GetMethod("StartGroup", F);
        static readonly FieldInfo TargetsField = typeof(Challenge).GetField("BullseyeGroups", F);
        static readonly FieldInfo PrefabsField = typeof(Challenge).GetField("GameObjectGroups", F);

        int passed, failed;

        static void Log(string s) => Debug.Log("[PortTest] challengetargets: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static string Text(ChallengeSO.BullseyeDefinition d) => $"{d.scoreType}/{d.hitType}/{d.multiHitType}/{d.scoreTarget}";
        static string Text(ConfigurableRespawningBullseye b) => $"{b.scoreType}/{b.hitType}/{b.multiHitType}/{b.scoreTarget}";

        IEnumerator Start()
        {
            Challenge_Manager manager = null;
            Challenge runner = null;
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 180f)
            {
                manager = FindFirstObjectByType<Challenge_Manager>(FindObjectsInactive.Include);
                runner = manager != null && manager.challengeRunner != null ? manager.challengeRunner : FindFirstObjectByType<Challenge>(FindObjectsInactive.Include);
                if (manager != null && runner != null && manager.Challenges != null && manager.bays != null) break;
                yield return null;
            }
            if (manager == null || runner == null || StartGroup == null || TargetsField == null)
            {
                Check("setup: the challenges range", false, $"Challenge_Manager {manager != null}, Challenge {runner != null}, StartGroup {StartGroup != null}, BullseyeGroups {TargetsField != null} within 180 s (boot with -porttest-scene-ref extref://footlong.base/SceneDef_ChallengesRange)");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            for (float w = Time.realtimeSinceStartup; Time.realtimeSinceStartup - w < 3f;) yield return null;
            if (runner.ChallengeManager == null) runner.ChallengeManager = manager;
            var keepDef = runner.challengeDefinition;
            var keepCurrent = manager.CurrentChallengeDefinition;
            var bayTypes = new HashSet<ChallengeSO.Bays>(manager.bays.Where(b => b != null).Select(b => b.bayType));
            Log($"{manager.Challenges.Length} challenge(s), bays in the scene: {string.Join(", ", bayTypes)}; runner '{runner.name}' running {runner.IsRunning}");

            int defs = 0, targets = 0, noShoot = 0;
            ChallengeSO.Bays? anyBay = null;
            foreach (var def in manager.Challenges)
            {
                if (def == null || def.isIpsec || def.targetGroups == null || def.targetGroups.Count == 0) continue;
                if (!bayTypes.Contains(def.bay)) { Log($"{def.name}: bay {def.bay} not in this scene - skipped"); continue; }
                anyBay = def.bay;
                defs++;
                int bad = 0, n = 0;
                string firstBad = null;
                for (int g = 0; g < def.targetGroups.Count; g++)
                {
                    var spawned = Spawn(runner, manager, def, g, out string error);
                    var want = Expected(def.targetGroups[g]);
                    if (error != null || spawned.Count != want.Count)
                    {
                        bad++;
                        firstBad = firstBad ?? $"group {g}: {spawned.Count} target(s) spawned for {want.Count} definition(s){(error != null ? "; StartGroup threw " + error : "")}";
                    }
                    for (int k = 0; k < System.Math.Min(spawned.Count, want.Count); k++)
                    {
                        n++;
                        var b = spawned[k]; var d = want[k];
                        bool same = b.scoreType == d.scoreType && b.hitType == d.hitType && b.multiHitType == d.multiHitType && b.scoreTarget == d.scoreTarget;
                        bool matOk = MaterialMatches(b);
                        if (d.scoreType == ConfigurableRespawningBullseye.ScoreType.NoShoot && same && matOk) noShoot++;
                        if (!same || !matOk)
                        {
                            bad++;
                            firstBad = firstBad ?? $"group {g} target {k}: spawned {Text(b)}, defined {Text(d)}, no-shoot material {(b.GetComponent<Renderer>() != null && b.GetComponent<Renderer>().sharedMaterial == b.noShootMat)}";
                        }
                    }
                    yield return Clear(runner);
                }
                targets += n;
                Check($"{def.name}: the targets carry their definitions' settings", bad == 0,
                    $"{n} target(s) in {def.targetGroups.Count} group(s){(firstBad != null ? "; first difference: " + firstBad : "")}");
            }
            Check("content: no-shoot targets spawned as no-shoot", noShoot > 0, $"{noShoot} no-shoot target(s) with the no-shoot material, {targets} target(s) in {defs} challenge(s)");

            // the sets' path (the content has no sets): a made-up challenge in one of the scene's bays
            if (anyBay.HasValue)
            {
                var made = ScriptableObject.CreateInstance<ChallengeDefinition>();
                made.name = "PortTest.ChallengeTargets";
                made.bay = anyBay.Value;
                made.isIpsec = false;
                var a = Def(ConfigurableRespawningBullseye.ScoreType.NoShoot, ConfigurableRespawningBullseye.HitType.ScoreTaret, ConfigurableRespawningBullseye.MultiHitType.All, 3, new Vector3(-0.5f, 1.2f, 4f));
                var b = Def(ConfigurableRespawningBullseye.ScoreType.Scored, ConfigurableRespawningBullseye.HitType.Endless, ConfigurableRespawningBullseye.MultiHitType.Strongest, 0, new Vector3(0.5f, 1.2f, 4f));
                var settings = Def(ConfigurableRespawningBullseye.ScoreType.Shoot, ConfigurableRespawningBullseye.HitType.Single, ConfigurableRespawningBullseye.MultiHitType.Centroid, 0, Vector3.zero);
                var group = new ChallengeSO.TargetGroup
                {
                    Bullseyes = new ChallengeSO.BullseyeDefinition[0],
                    BullseyeSets = new[] { new ChallengeSO.BullseyeSets { amount = 2, BullseyeSettingsForSet = settings, BullseyeDefinitions = new List<ChallengeSO.BullseyeDefinition> { a, b } } },
                    Sosigs = new List<ChallengeSO.SosigDefinition>(),
                    Prefabs = new List<ChallengeSO.PrefabDefinition>(),
                    ItemSpawns = new List<ChallengeSO.ChallengeItemSpawnDefinition>(),
                };
                made.targetGroups = new List<ChallengeSO.TargetGroup> { group };
                var spawned = Spawn(runner, manager, made, 0, out string error);
                bool ok = error == null && spawned.Count == 2
                          && spawned[0].scoreType == a.scoreType && spawned[0].hitType == a.hitType && spawned[0].multiHitType == a.multiHitType && spawned[0].scoreTarget == a.scoreTarget
                          && spawned[1].scoreType == b.scoreType && spawned[1].hitType == b.hitType && spawned[1].multiHitType == b.multiHitType && spawned[1].scoreTarget == b.scoreTarget
                          && MaterialMatches(spawned[0]) && MaterialMatches(spawned[1]);
                Check("a target set: its targets carry their definitions' settings", ok,
                    $"{spawned.Count} spawned{(error != null ? ", StartGroup threw " + error : "")}: {string.Join("; ", spawned.Select(x => Text(x)))} (defined {Text(a)}; {Text(b)})");
                yield return Clear(runner);
                Destroy(made);
            }
            else Check("a target set: a bay to spawn in", false, "no challenge with a bay in this scene");

            runner.challengeDefinition = keepDef;
            manager.CurrentChallengeDefinition = keepCurrent;
            Log($"{passed} passed, {failed} failed");
        }

        static ChallengeSO.BullseyeDefinition Def(ConfigurableRespawningBullseye.ScoreType s, ConfigurableRespawningBullseye.HitType h,
                                                  ConfigurableRespawningBullseye.MultiHitType m, int target, Vector3 pos)
        {
            var d = new ChallengeSO.BullseyeDefinition();
            d.scoreType = s; d.hitType = h; d.multiHitType = m; d.scoreTarget = target;
            d.position = pos; d.rotation = Quaternion.identity; d.scale = Vector3.one;
            if (d.MoveBehaviors == null) d.MoveBehaviors = new List<TargetMovement.MoveBehavior>();
            if (d.PlacementBehaviors == null) d.PlacementBehaviors = new List<TargetMovement.PlacementBehavior>();
            return d;
        }

        // the definitions in the order StartGroup spawns them: the group's own, then each set's
        static List<ChallengeSO.BullseyeDefinition> Expected(ChallengeSO.TargetGroup g)
        {
            var l = new List<ChallengeSO.BullseyeDefinition>();
            if (g.Bullseyes != null) l.AddRange(g.Bullseyes);
            if (g.BullseyeSets != null)
                foreach (var s in g.BullseyeSets)
                    if (s?.BullseyeDefinitions != null) l.AddRange(s.BullseyeDefinitions);
            return l;
        }

        static bool MaterialMatches(ConfigurableRespawningBullseye b)
        {
            var r = b.GetComponent<Renderer>();
            if (r == null) return true;
            bool noShootMat = r.sharedMaterial == b.noShootMat && b.noShootMat != b.normalMat;
            return (b.scoreType == ConfigurableRespawningBullseye.ScoreType.NoShoot) == noShootMat || b.noShootMat == b.normalMat;
        }

        // the runner's own StartGroup with the manager's current challenge set (the group's item spawns go to its bay)
        static List<ConfigurableRespawningBullseye> Spawn(Challenge runner, Challenge_Manager manager, ChallengeDefinition def, int group, out string error)
        {
            error = null;
            runner.challengeDefinition = def;
            manager.CurrentChallengeDefinition = def;
            try { StartGroup.Invoke(runner, new object[] { group }); }
            catch (TargetInvocationException e) { error = (e.InnerException ?? e).GetType().Name + ": " + (e.InnerException ?? e).Message; }
            catch (Exception e) { error = e.GetType().Name + ": " + e.Message; }
            var list = TargetsField.GetValue(runner) as List<ConfigurableRespawningBullseye>;
            return list != null ? list.ToList() : new List<ConfigurableRespawningBullseye>();
        }

        // what Challenge.Reset removes, without its rebuild of the manager's current challenge
        static IEnumerator Clear(Challenge runner)
        {
            if (TargetsField.GetValue(runner) is List<ConfigurableRespawningBullseye> targets)
            {
                foreach (var t in targets) if (t != null) DestroyImmediate(t.gameObject);
                targets.Clear();
            }
            if (PrefabsField?.GetValue(runner) is List<GameObject> prefabs)
            {
                foreach (var p in prefabs) if (p != null) DestroyImmediate(p);
                prefabs.Clear();
            }
            try { runner.ClearSpawnedItems(alwaysDelete: true); } catch (Exception e) { Log("ClearSpawnedItems threw " + e.GetType().Name + ": " + e.Message); }
            for (int i = 0; i < 5; i++) yield return null;
        }
    }
}
