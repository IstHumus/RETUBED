using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.AI;
using Footlong.Ballistics;
using Footlong.Ballistics.Content;
using Footlong.Content;
using Footlong.PCG;
using Unity.Collections;
using Unity.Entities;
using UnityEngine;
using UnityEngine.AI;
using Math = System.Math;

namespace PortTest
{
    // -porttest-combat (with -porttest-facility, or -porttest-combat-anyscene in a scene that has a Player and an
    // AIManager): once a Facility level is playing, a fight driven through the game's own entry points.
    //   spawn      AIManager.SpawnSosigAsync(profile of a sosig in the level, 3 m in front of the player, Friendly unless
    //              -porttest-combat-hostile); the Awaitable is polled and GetResult() called, so a throw inside the
    //              async method is reported instead of vanishing.
    //   calculator DamageCalculator.CalculateBallisticSosigDamage / CalculateShockwaveSosigDamage on a HitSummary built
    //              from a real ProjectileEvent (entity with DamageSettings in the Ballistics world, RaycastHit from the
    //              link's collider): every field of the result against the oracle below.
    //   bullets    ProjectileCbHitSend.Distribute(eventStream) - the call FootlongBallisticsManager.HandleFrame makes for
    //              projectile events - with one Enter event on the head and the torso link (one stopped, one through):
    //              SosigLink.OnHit -> TakeHitDamage -> CalculateBallisticSosigDamage -> DamageIntegrity / DepleteMustard /
    //              AddBleeding / TookDamage. Checked: link Integrity, body mustard, bleedRate, the SosigDamage handed to
    //              SosigBody.onTakeDamage.
    //   shockwave  SosigLink.ShockwaveHit(DamageSummary) above and below the damage threshold.
    //   explosion  a ForceExplosion (overpressure on, force 0, line of sight off, player damage scale 0) next to the
    //              sosig: per-link Integrity and the mustard.
    //   blade      SosigLink.StartCut / EndCut with a MeleeBlade.Cut on a MeleeBlade found in the scene (INFO when the
    //              scene has none).
    //   player     ProjectileCbHitSend.Distribute on the player's head hitbox: health, Player.OnTakeDamage; health is
    //              restored afterwards.
    //   kill       heavy shots until SosigBody.Dead: OnDie, EventTracker Kill, hands dropped, fallOffOnDeath wearables
    //              removed, AIManager.sosigs, DespawnCoroutine started; then the despawn (15-25 s of game time,
    //              SosigBody.DespawnCoroutine): links exploded, GameObject destroyed, and removed from AIManager.sosigs when
    //              profile.AIEntity (Sosig.OnDestroy). The game pauses (timeScale 0) when its window loses focus; for this
    //              wait the probe blocks that (Pause.BlockPauseUnpause, as the game does during scene loads) unless
    //              -porttest-combat-allowpause.
    // The probe's projectile is an entity in the Ballistics world with what a fired projectile carries and the hit
    // receivers read: DamageSettings (HitSummary), Velocity (InitialVelocity = the shot's velocity) and ProjectileShape
    // (ReferenceDiameter 9) - SurfaceMaterial.OnHit reads the last two for its impact sound.
    // Every step runs in try/catch and every exception Unity logs while the probe runs (async continuations,
    // coroutines) is reported under the step that was running: FAIL when its stack is in combat code, INFO otherwise.
    //
    // Oracle: not the recovered C#. The expected values are computed here from the constants and formulas read from
    // the Quest build's machine code (libil2cpp.so v200584; see port/REPAIRS.md #212-#217 and #250):
    //   ProjectileEvent (0x4BA8F40, 0x4BA8FE0, 0x4BA9088, 0x4BA9130/91C0/9250): KE = m * 0.5 * |v|^2, p = m * |v|;
    //     KineticEnergyImparted = KE(Mass, Velocity) - KE(MassAfter, VelocityAfter);
    //     MomentumImparted = p(MassAfterShell, VelocityAfterShell) - p(MassAfter, VelocityAfter) (0x4BA92E0).
    //   HitSummary ctor (0x4FFE620): AveragePoint / AverageVelocity = means of Hit.point / Velocity, TotalMass = sum.
    //   SosigLink.TakeHitDamage (0x5052180): damageScale = (smoothstep(n) * 0.99 + 0.01) * (4 if the source is the
    //     player with QuadDamage), n = min(dot^2, 1), dot = normalize(-localDir.xz) . normalize(localPoint.xz) in
    //     link.collider.transform; shell fields +0x68/+0x6C/+0x70; LinkStats(linkIndex) 0->_link0, 1->_link1,
    //     3->_link3, else _link2 (0x4F694A0); order DamageIntegrity(integrity) -> DepleteMustard(mustardLoss) ->
    //     AddBleeding(bleed) -> VFX -> TookDamage; ignored -> nothing.
    //   CalculateBallisticSosigDamage (0x5064D1C) and CalculateShockwaveSosigDamage (0x5065968): Ballistic() / Shock().
    //   SosigLink.DamageIntegrity (0x5053024): Integrity -= amount; <= 0 -> ExplodeLink.
    //   SosigBody.DepleteMustard (0x500CEDC): if hasMustard && mustard > 0: mustard -= amount (<= 0 -> Die).
    //   SosigBody.AddBleeding (0x500F9E0): if hasMustard && mustard > 0: bleedRate = max(bleedRate, 0) + amount.
    //   SosigBody.TookDamage (0x500E9A0): integrityDamage *= 0.35 (enemyDamageReceived Reduced) / 1.5 (Full), then
    //     onTakeDamage(damage) - the only field changed.
    //   SosigLink.ShockwaveHit (0x50530BC): DamageIntegrity(damage.amount) - the summary's amount, not the computed
    //     integrity - then TookDamage.
    //   ForceExplosion.Explode (0x4E4A800..): per rigidbody in OverlapSphere(r.y, forceLayerMask) with a SosigLink:
    //     amount = (dmg.x + f * (dmg.y - dmg.x)) * 0.1, f = min((1 - clamp01((d - r.x) / (r.y - r.x)))^2, 1),
    //     d = |rb.worldCenterOfMass - position|; DepleteMustard(amount) then DamageIntegrity(amount).
    //   SosigLink.StartCut (0x505465C): RecordBladeDamage(0.1, 0.1) -> TookDamage(mustardLossInstant 0.1,
    //     mustardBleed 0.1, penetratedShell); EndCut (0x50553B0): RecordBladeDamage(0, internalDamage*300*bleedMult).
    //   CalculateBallisticPlayerDamage (0x5064A80), one hit, no armor: (sqrt(p)*7.5 + e*sqrt(e)*3) * DamageMultiplier,
    //     e = sqrt(KE * 0.02), p = MomentumImparted. Player.ProjectileHit: * hitbox DamageMultiplier (torso factor not
    //     used: the head is hit). Player.Damage (0x4D0E9C4): * PlayerDamageScale (Reduced 0.1, Normal 0.35, Full 1;
    //     0x4D09800), * 3 when !Platform.IsDevice, * (1 - DamageResistance magnitude); health = max(health - amount, 0).
    // Inputs read from the game objects (asset data, not code): stats _damageResistance / _damageThreshold /
    // _hasMustard / _mustardVolume, the link-stat structs, the link shell fields, the difficulty, IsDevice.
    // Logs "[PortTest] combat: PASS|FAIL|INFO <check> | <detail>" and "[PortTest] combat: N passed, M failed".
    public sealed class CombatProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        static bool Has(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (!Has("-porttest-combat")) return;
            var go = new GameObject("PortTest.CombatProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<CombatProbe>();
        }

        // ---- reporting ------------------------------------------------------------------------------------------
        int passed, failed;
        string step = "wait";
        readonly List<string> loggedExceptions = new List<string>();
        static readonly string[] CombatCode = { "Sosig", "AIManager", "DamageCalculator", "Projectile", "HitSummary", "Player",
            "ForceExplosion", "MeleeBlade", "MeleeWeapon", "Items.", "EventTracker", "SurfaceMaterial", "VfxManager", "Damage",
            "Ballistic", "PortTest.CombatProbe" };

        static void Log(string s) => Debug.Log("[PortTest] combat: " + s);
        void Info(string what, string detail = "") => Log("INFO " + what + (detail.Length > 0 ? " | " + detail : ""));

        void Check(string what, bool ok, string detail = "")
        {
            if (ok) passed++; else failed++;
            Log((ok ? "PASS " : "FAIL ") + what + (detail.Length > 0 ? " | " + detail : ""));
        }

        static bool Near(float actual, float expected, float rel = 2e-3f, float abs = 2e-3f)
            => (float.IsNaN(actual) && float.IsNaN(expected)) || Math.Abs(actual - expected) <= abs + rel * Math.Max(Math.Abs(actual), Math.Abs(expected));

        void CheckNear(string what, float actual, float expected, float rel = 2e-3f, float abs = 2e-3f)
            => Check(what, Near(actual, expected, rel, abs), $"game {actual:G6}, oracle {expected:G6}");

        static string Where(Exception e)
        {
            foreach (var line in (e.StackTrace ?? "").Split('\n'))
                if (line.Contains("Footlong")) return " at " + line.Trim();
            return "";
        }

        static string Describe(Exception e)
        {
            while (e is TargetInvocationException && e.InnerException != null) e = e.InnerException;
            return e.GetType().Name + ": " + e.Message + Where(e);
        }

        void OnEnable() { Application.logMessageReceived += OnLog; }
        void OnDisable() { Application.logMessageReceived -= OnLog; }

        void OnLog(string message, string stack, LogType type)
        {
            if (type != LogType.Exception || message.StartsWith("[PortTest]")) return;
            string first = "";
            foreach (var line in (stack ?? "").Split('\n'))
                if (line.Contains("Footlong") || line.Contains("PortTest")) { first = line.Trim(); break; }
            // classified by the innermost game frame: a per-frame exception elsewhere (an Update that throws every frame)
            // is reported once per step as INFO, not as a combat failure
            bool combat = CombatCode.Any(k => first.Contains(k));
            string key = (combat ? "C|" : "O|") + message + (first.Length > 0 ? " at " + first : "");
            if (loggedCounts.TryGetValue(key, out int n)) loggedCounts[key] = n + 1;
            else if (loggedCounts.Count < 200) { loggedCounts[key] = 1; loggedExceptions.Add(key); }
        }

        readonly Dictionary<string, int> loggedCounts = new Dictionary<string, int>();

        // exceptions Unity logged since the last flush (thrown in coroutines, async continuations, Update)
        void Flush(string phase)
        {
            int combat = 0;
            foreach (var e in loggedExceptions)
            {
                string text = e.Substring(2) + (loggedCounts[e] > 1 ? $" (x{loggedCounts[e]})" : "");
                if (e.StartsWith("C|")) { combat++; Check($"{phase}: exception logged during the step", false, text); }
                else Info($"{phase}: exception logged during the step (not in combat code)", text);
            }
            if (combat == 0) Check($"{phase}: no exception logged in combat code", true);
            loggedExceptions.Clear();
            loggedCounts.Clear();
        }

        void Phase(string name, Action body)
        {
            step = name;
            try { body(); }
            catch (Exception e) { Check($"{name}: ran without throwing", false, Describe(e)); }
            Flush(name);
        }

        // ---- reflection -----------------------------------------------------------------------------------------
        static FieldInfo FindField(Type t, params string[] names)
        {
            for (; t != null; t = t.BaseType)
                foreach (var n in names)
                {
                    var f = t.GetField(n, Any | BindingFlags.DeclaredOnly);
                    if (f != null) return f;
                }
            return null;
        }

        static object Get(object o, params string[] names)
        {
            var f = FindField(o.GetType(), names);
            if (f != null) return f.GetValue(o);
            foreach (var n in names)
            {
                var p = o.GetType().GetProperty(n, Any);
                if (p != null) return p.GetValue(o);
            }
            throw new MissingMemberException(o.GetType().Name, string.Join("/", names));
        }

        static float F(object o, string name) => Convert.ToSingle(Get(o, name));
        static bool B(object o, string name) => Convert.ToBoolean(Get(o, name));

        static void Set(object o, string name, object v)
        {
            var f = FindField(o.GetType(), name) ?? throw new MissingFieldException(o.GetType().Name, name);
            f.SetValue(o, v);
        }

        // ---- captures -------------------------------------------------------------------------------------------
        readonly List<object> sosigDamages = new List<object>();
        readonly List<object> playerDamages = new List<object>();
        public void CaptureSosigDamage<T>(T d) { sosigDamages.Add(d); }
        public void CapturePlayerDamage<T>(T d) { playerDamages.Add(d); }

        // a delegate of the field's Action<T> type that boxes its argument into a list (T is in Footlong.Damage,
        // which PortTest.Game does not reference)
        Delegate Hook(object owner, FieldInfo field, string method)
        {
            var arg = field.FieldType.GetGenericArguments()[0];
            var d = Delegate.CreateDelegate(field.FieldType, this, GetType().GetMethod(method).MakeGenericMethod(arg));
            field.SetValue(owner, Delegate.Combine((Delegate)field.GetValue(owner), d));
            return d;
        }

        static void Unhook(object owner, FieldInfo field, Delegate d)
        {
            if (owner != null && field != null && d != null) field.SetValue(owner, Delegate.Remove((Delegate)field.GetValue(owner), d));
        }

        // ---- oracle ---------------------------------------------------------------------------------------------
        struct Shot
        {
            public Vector3 v, vas, va;
            public float m, mas, ma;
        }

        static float KE(float m, Vector3 v) => m * 0.5f * v.sqrMagnitude;
        static float Mom(float m, Vector3 v) => m * v.magnitude;
        static float Finite(float x) => float.IsNaN(x) || float.IsInfinity(x) ? 0f : x;
        static float Clamp01(float x) => x < 0f ? 0f : (x > 1f ? 1f : x);

        sealed class Expect
        {
            public bool ignored, exitWound, penetratedShell, hasVisualDamage;
            public float amount, integrity, stagger, mustardLoss, bleed, headTrauma, impact, radius, strength, radiusExit, strengthExit;
        }

        sealed class LinkStats { public float integ, stagger, head, mustardLoss, bleed; }

        // CalculateBallisticSosigDamage, one ProjectileEvent, isPassthrough false, passthroughScale 1 (0x5064D1C);
        // damageMultiplier = DamageSettings.DamageMultiplier (1 here) times the calculator's own x4 QuadDamage factor
        static Expect Ballistic(Shot s, float damageMultiplier, float damageScale, float resist, float threshold, LinkStats ls,
                                float shellPass, float shellPassOnPen, float shellStagger)
        {
            var r = new Expect();
            float scale = damageMultiplier * damageScale;
            if (scale <= 0f) { r.ignored = true; return r; }
            float kc = KE(s.mas, s.vas) - KE(s.ma, s.va), ks = KE(s.m, s.v) - KE(s.mas, s.vas);
            float mc = Mom(s.mas, s.vas) - Mom(s.ma, s.va), ms = Mom(s.m, s.v) - Mom(s.mas, s.vas);
            bool allPassed = !(s.va.sqrMagnitude < 0.01f) && s.ma != 0f;
            float coreE = kc * 0.02f, shellE = ks * 0.02f;
            bool penetrated = 0.01f <= coreE;
            float num25 = penetrated ? shellPassOnPen : shellPass;
            float energy = shellE * num25 + coreE;
            if (energy < threshold) { r.ignored = true; return r; }
            float frac = (energy - threshold) / energy;
            float num32 = energy * frac;
            float num34 = Math.Max(num32 - 5f, 0f);
            float num35 = scale * (1f - resist);
            r.integrity = 0f < num34 ? num35 * (num34 * (float)Math.Sqrt(num34) * 0.05f * ls.integ) : 0f;
            if (0f < num32)
            {
                float num37 = (float)Math.Sqrt(num32 / 0.02f * 0.02f);
                float num38 = Finite((float)Math.Sqrt(mc + num25 * ms) * 7.5f + num37 * (float)Math.Sqrt(num37) * 3f);
                float num40 = num35 * num38;
                r.mustardLoss = num40 * ls.mustardLoss;
                r.bleed = penetrated ? num40 * 0.1f * ls.bleed : 0f;
            }
            float num43 = coreE * frac;
            float e44 = (float)Math.Sqrt((kc + ks * shellStagger) * 0.02f);
            float impulse = Finite((float)Math.Sqrt(mc + ms * shellStagger) * 7.5f + e44 * (float)Math.Sqrt(e44) * 3f);
            r.stagger = num35 * (impulse * ls.stagger);
            r.headTrauma = num35 * (impulse * ls.head);
            r.impact = (float)Math.Sqrt(Clamp01(num32 / 115f));
            float num47 = Clamp01((float)Math.Sqrt(num35) * (mc * 0.02f));
            float num48 = num35 * num43 * 0.004f / num47;
            float num50 = num48 < 0f ? 0f : (4f < num48 ? 4f : num48);
            float num49 = Math.Max(num47, 0f) * 0.47f + 0.03f;
            r.amount = r.integrity + r.mustardLoss;
            r.exitWound = allPassed;
            if (allPassed)
            {
                float num51 = num47 * 1.2f;
                r.radius = num49 * 0.7f; r.strength = num50 * 0.7f;
                r.radiusExit = num51 < 0f ? 0.04f : Math.Min(num51, 1f) * 0.56f + 0.04f;
                r.strengthExit = num50;
            }
            else { r.radius = num49; r.strength = num50; }
            r.penetratedShell = penetrated;
            r.hasVisualDamage = true;
            return r;
        }

        // CalculateShockwaveSosigDamage (0x5065968)
        static Expect Shock(float amount, float threshold, LinkStats ls)
        {
            var r = new Expect();
            if (amount < threshold) { r.ignored = true; return r; }
            float f = (amount - threshold) / amount;
            r.amount = amount;
            r.integrity = amount * f;
            r.stagger = amount * (f * ls.stagger);
            r.headTrauma = amount * (f * ls.head);
            r.impact = (float)Math.Sqrt(Clamp01(r.integrity / 115f));
            return r;
        }

        // CalculateBallisticPlayerDamage, one hit, no armor (0x5064A80)
        static float PlayerBallistic(Shot s, float damageMultiplier)
        {
            float ke = KE(s.m, s.v) - KE(s.ma, s.va);
            float p = Mom(s.mas, s.vas) - Mom(s.ma, s.va);
            float e = (float)Math.Sqrt(ke * 0.02f);
            return Finite((float)Math.Sqrt(p) * 7.5f + e * (float)Math.Sqrt(e) * 3f) * damageMultiplier;
        }

        // the damageScale TakeHitDamage passes (0x50523D8..0x50526D4)
        static float AngleFactor(Transform t, Vector3 averageVelocity, Vector3 averagePoint)
        {
            float mag = averageVelocity.magnitude;
            Vector3 dir = mag > 1e-5f ? averageVelocity / mag : Vector3.zero;
            Vector3 ld = t.InverseTransformDirection(dir);
            Vector3 lp = t.InverseTransformPoint(averagePoint);
            Vector2 a = new Vector2(-ld.x, -ld.z).normalized, b = new Vector2(lp.x, lp.z).normalized;
            float dot = a.x * b.x + a.y * b.y;
            float n = Math.Min(dot * dot, 1f);
            float smooth = n * (3f * n) - n * (n + n) * n;
            return smooth * 0.99f + 0.01f;
        }

        // ---- game state -----------------------------------------------------------------------------------------
        Player player;
        AIManager ai;
        SosigProfile profile;
        Sosig sosig;
        SosigBody body;
        Entity projectile;
        bool haveProjectile;
        float enemyFactor = 1f, playerScale = 0.35f;
        bool isDevice;
        Type tSosigDamage;
        MethodInfo miBallistic, miShock, miShockwaveHit;
        FieldInfo fiTakeDamage;
        Delegate takeDamageHook;
        object savedResist, savedResistGlobal;
        FieldInfo fiResist, fiResistGlobal;

        IEnumerator Start()
        {
            bool anyScene = Has("-porttest-combat-anyscene");
            Log("installed; waiting for " + (anyScene ? "a Player and an AIManager" : "a Facility level (Facility.Run, GridLevelGenerator.DoneGenerating, Player, AIManager)"));
            float t0 = Time.realtimeSinceStartup;
            while (true)
            {
                bool ok = Singleton<Player>.I != null && Singleton<AIManager>.I != null;
                if (ok && !anyScene)
                {
                    var gen = FindFirstObjectByType<GridLevelGenerator>();
                    var fac = FindFirstObjectByType<Facility>();
                    var spawnedField = FindField(typeof(Facility), "doneSpawningPlayer");
                    ok = Facility.Run != null && gen != null && gen.DoneGenerating && fac != null
                         && (spawnedField == null || Convert.ToBoolean(spawnedField.GetValue(fac)));
                }
                if (ok) break;
                if (Time.realtimeSinceStartup - t0 > 480f)
                {
                    Check("level playing within 480 s", false, $"Player {Singleton<Player>.I != null}, AIManager {Singleton<AIManager>.I != null}, run {Facility.Run != null}");
                    Log($"{passed} passed, {failed} failed");
                    yield break;
                }
                yield return null;
            }
            for (float w = Time.realtimeSinceStartup + 8f; Time.realtimeSinceStartup < w;) yield return null;
            foreach (var e in loggedExceptions) Info("baseline: exception logged while the level settled (not counted)", e.Substring(2) + $" (x{loggedCounts[e]})");
            loggedExceptions.Clear();
            loggedCounts.Clear();

            Phase("setup", Setup);
            if (profile != null) yield return Spawn();
            if (body != null)
            {
                Phase("calculator", Calculator);
                Phase("bullets", Bullets);
                Phase("shockwave", Shockwave);
                Phase("explosion", Explosion);
                Phase("blade", Blade);
            }
            else Check("sosig steps (calculator, bullets, shockwave, explosion, blade, kill)", false, "skipped: no sosig");
            Phase("player hit", PlayerHit);
            if (body != null) yield return Kill();
            Phase("cleanup", Cleanup);
            Log($"{passed} passed, {failed} failed");
        }

        // ---- setup ----------------------------------------------------------------------------------------------
        void Setup()
        {
            player = Singleton<Player>.I;
            ai = Singleton<AIManager>.I;
            var diff = Singleton<DifficultyManager>.I.GetCurrentDifficulty();
            enemyFactor = diff.enemyDamageReceived == DifficultyManager.Damage.Reduced ? 0.35f : diff.enemyDamageReceived == DifficultyManager.Damage.Full ? 1.5f : 1f;
            playerScale = diff.playerDamageReceived == DifficultyManager.Damage.Reduced ? 0.1f : diff.playerDamageReceived == DifficultyManager.Damage.Full ? 1f : 0.35f;
            isDevice = Singleton<Platform>.I != null && Singleton<Platform>.I.IsDevice;
            Info("difficulty", $"enemyDamageReceived {diff.enemyDamageReceived} (x{enemyFactor} on TookDamage integrity), playerDamageReceived {diff.playerDamageReceived} (x{playerScale}), IsDevice {isDevice}");

            tSosigDamage = typeof(DamageCalculator).GetNestedType("SosigDamage", Any);
            miBallistic = typeof(DamageCalculator).GetMethod("CalculateBallisticSosigDamage", Any);
            miShock = typeof(DamageCalculator).GetMethod("CalculateShockwaveSosigDamage", Any);
            miShockwaveHit = typeof(SosigLink).GetMethod("ShockwaveHit", Any);
            Check("setup: DamageCalculator / SosigLink members found", tSosigDamage != null && miBallistic != null && miShock != null && miShockwaveHit != null);

            var level = FindObjectsByType<Sosig>(FindObjectsSortMode.None);
            var withProfile = level.Where(s => s != null && s.profile != null).ToArray();
            profile = withProfile.FirstOrDefault()?.profile;
            string from = profile != null ? $"from sosig '{withProfile[0].name}' in the level ({level.Length} sosigs)" : "";
            if (profile == null)
            {
                profile = Resources.FindObjectsOfTypeAll<SosigProfile>().FirstOrDefault(p => p != null && p.SosigBody.TryGetAsset(out ItemDef _));
                from = "from the loaded SosigProfile assets";
            }
            Check("setup: a SosigProfile to spawn", profile != null, profile != null ? $"'{profile.name}' {from}" : $"{level.Length} sosigs in the level, none with a profile; no SosigProfile loaded");

            var em = global::Footlong.Ballistics.Ballistics.Instance.EntityManager;
            projectile = em.CreateEntity(typeof(DamageSettings));
            em.SetComponentData(projectile, new DamageSettings { DamageMultiplier = 1f, IgnitionChance = 0f, PlayerArmorPenetrationDamage = 0f });
            haveProjectile = true;
            // what a fired projectile also carries and the hit receivers read: Velocity (set by Ballistics when it spawns
            // the projectile; SurfaceMaterial.OnHit 0x4CD7AE8 reads InitialVelocity at +0) and ProjectileShape (baked on the
            // projectile prefab; SurfaceMaterial.OnHit 0x4CD7B9C reads ReferenceDiameter at +4). Set by reflection: their
            // float3 fields are in Unity.Mathematics, which PortTest.Game does not reference.
            object shape = Activator.CreateInstance(typeof(ProjectileShape));
            Set(shape, "ReferenceDiameter", 9f);
            Set(shape, "MassKg", 0.008f);
            EntityData(typeof(ProjectileShape), shape, add: true);
            EntityData(typeof(Velocity), BoxedVelocity(Vector3.forward), add: true);
            Check("setup: projectile entity with DamageSettings, Velocity and ProjectileShape in the Ballistics world",
                  em.HasComponent<DamageSettings>(projectile) && em.HasComponent(projectile, typeof(Velocity)) && em.HasComponent(projectile, typeof(ProjectileShape)));
        }

        // ---- spawn ----------------------------------------------------------------------------------------------
        Sosig fromCallback;
        readonly List<Sosig> fromEvent = new List<Sosig>();
        void OnSpawned(Sosig s) { fromCallback = s; }
        void OnSosigSpawned(Sosig s) { fromEvent.Add(s); }

        IEnumerator Spawn()
        {
            step = "spawn";
            Awaitable<Sosig> run = null;
            var team = Has("-porttest-combat-hostile") ? AIManager.Team.Hostile : AIManager.Team.Friendly;
            Vector3 pos = default;
            try
            {
                Vector3 fwd = player.transform.forward; fwd.y = 0f;
                if (fwd.sqrMagnitude < 1e-4f) fwd = Vector3.forward;
                pos = player.transform.position + fwd.normalized * 3f;
                if (NavMesh.SamplePosition(pos, out NavMeshHit nh, 4f, NavMesh.AllAreas)) pos = nh.position;
                else Info("spawn: no NavMesh within 4 m of the spawn point; spawning there anyway");
                ai.onSosigSpawned += OnSosigSpawned;
                run = ai.SpawnSosigAsync(profile, pos, Quaternion.LookRotation(-fwd), team, false, 1234, OnSpawned);
            }
            catch (Exception e) { Check("spawn: SpawnSosigAsync started", false, Describe(e)); }
            if (run != null)
            {
                float t0 = Time.realtimeSinceStartup;
                while (!run.GetAwaiter().IsCompleted && Time.realtimeSinceStartup - t0 < 60f) yield return null;
                try
                {
                    if (!run.GetAwaiter().IsCompleted) Check("spawn: SpawnSosigAsync completed within 60 s", false);
                    else
                    {
                        sosig = run.GetAwaiter().GetResult();
                        Check("spawn: SpawnSosigAsync completed and returned a sosig", sosig != null, $"after {Time.realtimeSinceStartup - t0:F1} s at {pos}");
                    }
                }
                catch (Exception e) { Check("spawn: SpawnSosigAsync completed without throwing", false, Describe(e)); }
            }
            try { ai.onSosigSpawned -= OnSosigSpawned; } catch (Exception) { }
            for (int i = 0; i < 3; i++) yield return null;   // Sosig.Start adds it to AIManager.sosigs
            try
            {
                if (sosig != null)
                {
                    body = sosig.body;
                    Check("spawn: onSpawned callback got the sosig", ReferenceEquals(fromCallback, sosig));
                    Check("spawn: AIManager.onSosigSpawned got the sosig", fromEvent.Any(s => ReferenceEquals(s, sosig)), $"{fromEvent.Count} spawn events");
                    Check("spawn: AIManager.sosigs contains it", ai.sosigs.Any(s => ReferenceEquals(s, sosig)), $"{ai.sosigs.Count} sosigs");
                    Check("spawn: profile and team set", sosig.profile == profile && sosig.team == team, $"team {sosig.team}");
                    // SpawnSosigAsync (0x4CF6164, #175): SetMustard(HasMustard ? MustardVolume : 100) when profile.Stats resolves
                    if (profile.Stats.TryGetAsset(out SosigStatsProfile st) && st != null)
                    {
                        bool hm = B(st, "_hasMustard"); float vol = F(st, "_mustardVolume");
                        Check("spawn: hasMustard and mustard from the stats asset", body.hasMustard == hm && Near(body.Mustard, hm ? vol : 100f),
                              $"hasMustard {body.hasMustard} (asset {hm}), mustard {body.Mustard} (asset {(hm ? vol : 100f)})");
                    }
                    if (profile.Behaviors != null)
                    {
                        var types = profile.Behaviors.Select(b => b.GetAsset()).Where(b => b != null).Select(b => b.GetType()).Distinct().ToList();
                        var missing = types.Where(t => !sosig.brain.HasBehavior(t)).Select(t => t.Name).ToList();
                        Check("spawn: brain has every behavior of the profile", missing.Count == 0, $"{types.Count} types" + (missing.Count > 0 ? ", missing " + string.Join(", ", missing) : ""));
                    }
                    Check("spawn: four links, all intact", body.links != null && body.links.Length == 4 && body.links.All(l => l != null && !l.IsExploded && l.Integrity > 0f),
                          body.links == null ? "no links" : string.Join(", ", body.links.Select(l => l == null ? "null" : $"{l.name}#{l.linkIndex} {l.Integrity:F0}")));
                    var held = new[] { sosig.hands.GetHand(SosigHands.Side.Left).Holding, sosig.hands.GetHand(SosigHands.Side.Right).Holding };
                    Info("spawn: equipment", $"wearing {body.wearing.Count}: {string.Join(", ", body.wearing.Select(w => w != null ? w.name : "null"))}; holding {string.Join(", ", held.Select(h => h != null ? h.name : "-"))}; hasMustard {body.hasMustard} mustard {body.Mustard:F1}; AIEntity profile {profile.AIEntity}");
                    fiTakeDamage = FindField(typeof(SosigBody), "onTakeDamage");
                    takeDamageHook = Hook(body, fiTakeDamage, nameof(CaptureSosigDamage));
                }
            }
            catch (Exception e) { Check("spawn: checks ran without throwing", false, Describe(e)); }
            Flush("spawn");
        }

        // ---- helpers for hits -----------------------------------------------------------------------------------
        LinkStats StatsFor(SosigLink link)
        {
            object prof = sosig.linkStats;   // Sosig +0x80, what SosigLink.get_LinkStats returns (0x5051C60)
            int i = link.linkIndex;
            object s = Get(prof, i == 0 ? "_link0" : i == 1 ? "_link1" : i == 3 ? "_link3" : "_link2");
            return new LinkStats { integ = F(s, "integrityDamageMultiplier"), stagger = F(s, "staggerDamageMultiplier"), head = F(s, "headTraumaDamageMultiplier"),
                                   mustardLoss = F(s, "mustardLossMultiplier"), bleed = F(s, "mustardBleedMultiplier") };
        }

        object BoxedLinkStats(SosigLink link)
        {
            int i = link.linkIndex;
            return Get(sosig.linkStats, i == 0 ? "_link0" : i == 1 ? "_link1" : i == 3 ? "_link3" : "_link2");
        }

        float Resist => F(sosig.stats, "_damageResistance");
        float Threshold => F(sosig.stats, "_damageThreshold");

        // a ray from outside the collider towards its center, offset sideways so the angle factor is not 1
        static bool Aim(Collider c, Vector3 from, float side, out RaycastHit hit, out Vector3 dir)
        {
            Vector3 center = c.bounds.center;
            Vector3 d = center - from; d.y = 0f;
            if (d.sqrMagnitude < 1e-4f) d = Vector3.forward;
            d.Normalize();
            Vector3 right = Vector3.Cross(Vector3.up, d);
            Vector3 target = center + right * (side * c.bounds.extents.x);
            Vector3 origin = target - d * 1.5f;
            dir = d;
            return c.Raycast(new Ray(origin, d), out hit, 3f);
        }

        // EntityManager.AddComponentData<T> / SetComponentData<T>(Entity, T) by reflection (T has float3 fields)
        void EntityData(Type t, object boxed, bool add)
        {
            string name = add ? "AddComponentData" : "SetComponentData";
            var mi = typeof(EntityManager).GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .First(m => m.Name == name && m.IsGenericMethodDefinition && m.GetParameters().Length == 2 && m.GetParameters()[0].ParameterType == typeof(Entity))
                .MakeGenericMethod(t);
            object em = global::Footlong.Ballistics.Ballistics.Instance.EntityManager;
            mi.Invoke(em, new object[] { projectile, boxed });
        }

        static object BoxedVelocity(Vector3 v)
        {
            object vel = Activator.CreateInstance(typeof(Velocity));
            var f = typeof(Velocity).GetField("InitialVelocity");
            object f3 = Activator.CreateInstance(f.FieldType);
            f.FieldType.GetField("x").SetValue(f3, v.x);
            f.FieldType.GetField("y").SetValue(f3, v.y);
            f.FieldType.GetField("z").SetValue(f3, v.z);
            f.SetValue(vel, f3);
            typeof(Velocity).GetField("CurrentVelocity").SetValue(vel, f3);
            return vel;
        }

        // the event, with the projectile entity's Velocity set to the shot's (Ballistics: new Velocity(initialVelocity))
        ProjectileEvent Event(Shot s, RaycastHit hit)
            => SetVelocity(s.v) ? new ProjectileEvent(projectile, s.v, s.vas, s.va, s.m, s.mas, s.ma, hit, ProjectileEventType.Enter, Time.timeAsDouble, default, 0) : default;

        bool SetVelocity(Vector3 v)
        {
            if (haveProjectile) EntityData(typeof(Velocity), BoxedVelocity(v), add: false);
            return true;
        }

        static Shot Stopped(Vector3 dir, float speed, float mass) => new Shot { v = dir * speed, vas = dir * speed, va = Vector3.zero, m = mass, mas = mass, ma = mass };
        static Shot Through(Vector3 dir, float speed, float mass) => new Shot { v = dir * speed, vas = dir * speed, va = dir * (speed * 0.5f), m = mass, mas = mass, ma = mass };

        // the projectile path: FootlongBallisticsManager.HandleFrame -> ProjectileCbHitSend.Distribute -> IGetHit.OnHit
        // Deliver, reporting a throw instead of abandoning the step: Distribute calls every IGetHit on the collider in
        // turn, so the damage checks still mean something when a later receiver throws
        void TryDeliver(string what, ProjectileEvent ev)
        {
            try { Deliver(ev); }
            catch (Exception e) { Check($"{what}: ProjectileCbHitSend.Distribute ran without throwing", false, Describe(e)); }
        }

        static void Deliver(ProjectileEvent ev)
        {
            var inner = new NativeArray<ProjectileEvent>(1, Allocator.Temp);
            var outer = new NativeArray<NativeArray<ProjectileEvent>>(1, Allocator.Temp);
            try
            {
                inner[0] = ev;
                outer[0] = inner;
                ProjectileCbHitSend.Distribute(outer);
            }
            finally { outer.Dispose(); inner.Dispose(); }
        }

        HitSummary Summary(ProjectileEvent ev)
        {
            var arr = new NativeArray<ProjectileEvent>(1, Allocator.Temp);
            arr[0] = ev;
            return new HitSummary(arr);   // Allocator.Temp: released at the end of the frame
        }

        float QuadFactor()
        {
            // TakeHitDamage / CalculateBallisticSosigDamage: x4 when HitSummary.Source is the player's entity and the player
            // has QuadDamage; the probe's projectile entity has no ProjectileSource, so its source entity is Entity.Null
            try { return Entity.Null == player.AIEntity && player.StatusEffects.HasEffect(CommonStatusEffects.QuadDamage) ? 4f : 1f; }
            catch (Exception) { return 1f; }
        }

        void ClearResistModifiers()
        {
            fiResist = FindField(typeof(Sosig), "m_ModifyDamageResist", "ModifyDamageResist");
            fiResistGlobal = FindField(typeof(Sosig), "m_ModifyDamageResistGlobal", "ModifyDamageResistGlobal");
            savedResist = fiResist?.GetValue(sosig);
            savedResistGlobal = fiResistGlobal?.GetValue(null);
            if (savedResist != null || savedResistGlobal != null)
                Info("damage-resist modifiers present; cleared during the hits", $"instance {savedResist != null}, global {savedResistGlobal != null}");
            fiResist?.SetValue(sosig, null);
            fiResistGlobal?.SetValue(null, null);
        }

        void RestoreResistModifiers()
        {
            if (fiResist != null && sosig != null) fiResist.SetValue(sosig, savedResist);
            fiResistGlobal?.SetValue(null, savedResistGlobal);
        }

        void CompareDamage(string what, object game, Expect e, bool checkVisual)
        {
            Check($"{what}: ignored", B(game, "ignored") == e.ignored, $"game {B(game, "ignored")}, oracle {e.ignored}");
            if (e.ignored) return;
            CheckNear($"{what}: integrityDamage", F(game, "integrityDamage"), e.integrity);
            CheckNear($"{what}: staggerDamage", F(game, "staggerDamage"), e.stagger);
            CheckNear($"{what}: headTrauma", F(game, "headTrauma"), e.headTrauma);
            CheckNear($"{what}: mustardLossInstant", F(game, "mustardLossInstant"), e.mustardLoss);
            CheckNear($"{what}: mustardBleed", F(game, "mustardBleed"), e.bleed);
            CheckNear($"{what}: impactStrengthNormalized", F(game, "impactStrengthNormalized"), e.impact);
            CheckNear($"{what}: summary.amount", F(Get(game, "summary"), "amount"), e.amount);
            if (!checkVisual) return;
            Check($"{what}: exitWound / penetratedShell / hasVisualDamage",
                  B(game, "exitWound") == e.exitWound && B(game, "penetratedShell") == e.penetratedShell && B(game, "hasVisualDamage") == e.hasVisualDamage,
                  $"game {B(game, "exitWound")}/{B(game, "penetratedShell")}/{B(game, "hasVisualDamage")}, oracle {e.exitWound}/{e.penetratedShell}/{e.hasVisualDamage}");
            CheckNear($"{what}: visualDamageRadius", F(game, "visualDamageRadius"), e.radius);
            CheckNear($"{what}: visualDamageStrength", F(game, "visualDamageStrength"), e.strength);
            CheckNear($"{what}: visualDamageRadiusExit", F(game, "visualDamageRadiusExit"), e.radiusExit);
            CheckNear($"{what}: visualDamageStrengthExit", F(game, "visualDamageStrengthExit"), e.strengthExit);
        }

        SosigLink Link(int index) => body.links.FirstOrDefault(l => l != null && l.linkIndex == index) ?? body.links[Math.Min(index, body.links.Length - 1)];
        Vector3 Shooter => player.transform.position + Vector3.up * 1.4f;

        // ---- calculator ---------------------------------------------------------------------------------------------
        void Calculator()
        {
            var link = Link(1);
            if (!Aim(link.collider, Shooter, 0.4f, out RaycastHit hit, out Vector3 dir)) { Check("calculator: ray hits the torso collider", false); return; }
            foreach (var shot in new[] { ("stopped", Stopped(dir, 300f, 0.008f)), ("through", Through(dir, 300f, 0.008f)) })
            {
                var ev = Event(shot.Item2, hit);
                Check($"calculator {shot.Item1}: ProjectileEvent holds its inputs", ev.Velocity == shot.Item2.v && ev.VelocityAfter == shot.Item2.va && ev.Mass == shot.Item2.m && ev.MassAfter == shot.Item2.ma && ev.Hit.collider == link.collider);
                var hs = Summary(ev);
                Check($"calculator {shot.Item1}: HitSummary averages and DamageSettings (one hit)",
                      (hs.AveragePoint - hit.point).sqrMagnitude < 1e-8f && (hs.AverageVelocity - shot.Item2.v).sqrMagnitude < 1e-6f && Near(hs.TotalMass, shot.Item2.m) && hs.DamageSettings.DamageMultiplier == 1f,
                      $"point {hs.AveragePoint} vs {hit.point}, velocity {hs.AverageVelocity} vs {shot.Item2.v}, mass {hs.TotalMass}, multiplier {hs.DamageSettings.DamageMultiplier}");
                foreach (float scale in new[] { 1f, 0.37f })
                {
                    var game = miBallistic.Invoke(null, new object[] { hs, sosig.stats, BoxedLinkStats(link), F(link, "shellDamagePassthrough"),
                        F(link, "shellDamagePassthroughOnPenetration"), F(link, "shellStaggerStrength"), scale, false, 1f });
                    var e = Ballistic(shot.Item2, QuadFactor(), scale, Resist, Threshold, StatsFor(link), F(link, "shellDamagePassthrough"),
                        F(link, "shellDamagePassthroughOnPenetration"), F(link, "shellStaggerStrength"));
                    CompareDamage($"calculator {shot.Item1} x{scale}", game, e, true);
                }
            }
            var dsType = miShockwaveHit.GetParameters()[0].ParameterType;
            foreach (float amount in new[] { Threshold + 12f, Threshold * 0.5f })
            {
                if (amount <= 0f) continue;
                object ds = Activator.CreateInstance(dsType);
                Set(ds, "amount", amount);
                var game = miShock.Invoke(null, new object[] { ds, sosig.stats, BoxedLinkStats(link) });
                CompareDamage($"calculator shockwave {amount:F1} (threshold {Threshold:F1})", game, Shock(amount, Threshold, StatsFor(link)), false);
            }
        }

        // ---- bullets ------------------------------------------------------------------------------------------------
        void Bullets()
        {
            ClearResistModifiers();
            try
            {
                foreach (var (index, through) in new[] { (0, false), (1, true) })
                    Bullet(index, through);
                if (Threshold > 0.2f) Bullet(1, false, ignoredShot: true);
                else Info("bullets: damage threshold is 0, the ignored-hit path cannot be reached");
            }
            finally { RestoreResistModifiers(); }
        }

        void Bullet(int index, bool through, bool ignoredShot = false)
        {
            var link = Link(index);
            string what = $"bullet {(ignoredShot ? "below threshold" : through ? "through" : "stopped")} on {link.name}#{link.linkIndex}";
            if (!Aim(link.collider, Shooter, 0.35f, out RaycastHit hit, out Vector3 dir)) { Check($"{what}: ray hits the collider", false); return; }
            var ls = StatsFor(link);
            float sp = F(link, "shellDamagePassthrough"), spo = F(link, "shellDamagePassthroughOnPenetration"), sss = F(link, "shellStaggerStrength");
            float quad = QuadFactor();
            Shot shot = default; Expect e = null; float angle = 0f;
            // the strongest of these that keeps the link and the sosig alive (integrity < 40 %, mustard < 25 %)
            float[] speeds = ignoredShot ? new[] { 0.5f } : new[] { 420f, 300f, 220f, 160f, 110f, 75f, 50f };
            foreach (float v in speeds)
            {
                shot = through ? Through(dir, v, 0.008f) : Stopped(dir, v, 0.008f);
                var hs0 = Summary(Event(shot, hit));
                angle = AngleFactor(link.collider.transform, hs0.AverageVelocity, hs0.AveragePoint);
                e = Ballistic(shot, quad, angle * quad, Resist, Threshold, ls, sp, spo, sss);
                if (ignoredShot || (e.integrity < 0.4f * link.Integrity && e.mustardLoss < 0.25f * Math.Max(body.Mustard, 1f))) break;
            }
            float integ0 = link.Integrity, mustard0 = body.Mustard, bleed0 = body.bleedRate;
            bool alive0 = body.hasMustard && mustard0 > 0f;
            sosigDamages.Clear();
            var receivers = hit.collider.GetComponents<IGetHit>().Select(r => r.GetType().Name).ToList();
            TryDeliver(what, Event(shot, hit));
            Info($"{what}", $"speed {shot.v.magnitude:F0} m/s, angle factor {angle:F4}, quad x{quad}, IGetHit on the collider: {string.Join(", ", receivers)}; oracle integrity {e.integrity:G5} mustard {e.mustardLoss:G5} bleed {e.bleed:G5} stagger {e.stagger:G5}");
            if (e.ignored)
            {
                Check($"{what}: nothing applied (ignored)", Near(link.Integrity, integ0) && Near(body.Mustard, mustard0) && sosigDamages.Count == 0,
                      $"integrity {integ0} -> {link.Integrity}, mustard {mustard0} -> {body.Mustard}, onTakeDamage calls {sosigDamages.Count}");
                return;
            }
            CheckNear($"{what}: link Integrity drop (DamageIntegrity)", integ0 - link.Integrity, e.integrity);
            CheckNear($"{what}: mustard drop (DepleteMustard)", mustard0 - body.Mustard, alive0 ? e.mustardLoss : 0f);
            bool bleeds = body.hasMustard && body.Mustard > 0f;
            CheckNear($"{what}: bleedRate (AddBleeding)", body.bleedRate, bleeds ? Math.Max(bleed0, 0f) + e.bleed : bleed0);
            Check($"{what}: onTakeDamage called once", sosigDamages.Count == 1, $"{sosigDamages.Count} calls");
            if (sosigDamages.Count >= 1)
            {
                var d = sosigDamages[0];
                CheckNear($"{what}: TookDamage integrity (x{enemyFactor} difficulty)", F(d, "integrityDamage"), e.integrity * enemyFactor);
                CheckNear($"{what}: TookDamage staggerDamage", F(d, "staggerDamage"), e.stagger);
                CheckNear($"{what}: TookDamage headTrauma", F(d, "headTrauma"), e.headTrauma);
                CheckNear($"{what}: TookDamage mustardLossInstant", F(d, "mustardLossInstant"), e.mustardLoss);
                CheckNear($"{what}: TookDamage mustardBleed", F(d, "mustardBleed"), e.bleed);
                Check($"{what}: TookDamage exitWound", B(d, "exitWound") == e.exitWound, $"game {B(d, "exitWound")}, oracle {e.exitWound}");
            }
            Check($"{what}: sosig alive", !body.Dead && !link.IsExploded);
        }

        // ---- shockwave ----------------------------------------------------------------------------------------------
        void Shockwave()
        {
            ClearResistModifiers();
            try
            {
                var link = Link(1);
                var dsType = miShockwaveHit.GetParameters()[0].ParameterType;
                float th = Threshold;
                foreach (float amount in new[] { th + Math.Max(1f, Math.Min(15f, 0.2f * link.Integrity)), th * 0.5f })
                {
                    if (amount <= 0f) { Info("shockwave: threshold 0, no below-threshold case"); continue; }
                    if (amount >= th && amount >= 0.7f * link.Integrity) { Info("shockwave: above-threshold case skipped - it would explode the link", $"amount {amount:F1}, Integrity {link.Integrity:F1}"); continue; }
                    object ds = Activator.CreateInstance(dsType);
                    Set(ds, "amount", amount);
                    Set(ds, "position", link.collider.bounds.center);
                    Set(ds, "direction", Vector3.forward);
                    Set(ds, "collider", (Collider)link.collider);
                    var e = Shock(amount, th, StatsFor(link));
                    float integ0 = link.Integrity, mustard0 = body.Mustard;
                    sosigDamages.Clear();
                    miShockwaveHit.Invoke(link, new[] { ds });
                    string what = $"shockwave {amount:F1} on {link.name} (threshold {th:F1})";
                    // ShockwaveHit applies the summary's amount (0x50531C4: ldr s8, [x20]), not the computed integrity
                    CheckNear($"{what}: link Integrity drop", integ0 - link.Integrity, e.ignored ? 0f : amount);
                    CheckNear($"{what}: mustard unchanged", body.Mustard, mustard0);
                    Check($"{what}: onTakeDamage calls", sosigDamages.Count == (e.ignored ? 0 : 1), $"{sosigDamages.Count}");
                    if (!e.ignored && sosigDamages.Count == 1)
                    {
                        var d = sosigDamages[0];
                        CheckNear($"{what}: TookDamage integrity (x{enemyFactor})", F(d, "integrityDamage"), e.integrity * enemyFactor);
                        CheckNear($"{what}: TookDamage staggerDamage", F(d, "staggerDamage"), e.stagger);
                        CheckNear($"{what}: TookDamage headTrauma", F(d, "headTrauma"), e.headTrauma);
                    }
                }
            }
            finally { RestoreResistModifiers(); }
        }

        // ---- explosion ----------------------------------------------------------------------------------------------
        void Explosion()
        {
            var torso = Link(1);
            Vector3 away = torso.transform.position - player.transform.position; away.y = 0f;
            if (away.sqrMagnitude < 1e-4f) away = Vector3.forward;
            Vector3 pos = torso.collider.bounds.center + away.normalized * 0.6f + Vector3.up * 0.2f;
            Vector2 radius = new Vector2(0.3f, 2.5f), damage = new Vector2(20f, 60f);
            int mask = 0;
            foreach (var l in body.links) mask |= 1 << l.collider.gameObject.layer;
            float playerDist = Vector3.Distance(player.transform.position, pos);
            if (playerDist < radius.y + 0.5f) Info("explosion: the player is inside the radius", $"{playerDist:F2} m (player damage scale is 0)");

            // oracle: which rigidbodies the explosion reaches, and the amount each gets
            var expected = new Dictionary<SosigLink, float>();
            var rbs = new HashSet<Rigidbody>();
            foreach (var c in Physics.OverlapSphere(pos, radius.y, mask)) if (c.attachedRigidbody != null) rbs.Add(c.attachedRigidbody);
            float total = 0f;
            foreach (var rb in rbs)
            {
                if (rb.GetComponent<IgnoreExplosionForce>() != null || !rb.TryGetComponent(out SosigLink l) || l.body != body) continue;
                float d = (rb.worldCenterOfMass - pos).magnitude;
                float t = radius.x != radius.y ? Clamp01((d - radius.x) / (radius.y - radius.x)) : 0f;
                float f = Math.Min((1f - t) * (1f - t), 1f);
                float amount = (damage.x + f * (damage.y - damage.x)) * 0.1f;
                expected[l] = (expected.TryGetValue(l, out float a) ? a : 0f) + amount;
                total += amount;
            }
            var integ0 = body.links.ToDictionary(l => l, l => l.Integrity);
            float mustard0 = body.Mustard, health0 = player.CurrentHealth;

            var go = new GameObject("PortTest.CombatProbe.Explosion");
            go.transform.position = pos;
            var fx = go.AddComponent<ForceExplosion>();
            try
            {
                Set(fx, "explodeOnStart", false);
                Set(fx, "forceLayerMask", (LayerMask)mask);
                Set(fx, "forceRadiusMinMax", radius);
                Set(fx, "forceAmountMinMax", Vector2.zero);
                Set(fx, "DoesOverpressureDamage", true);
                Set(fx, "damageMinMax", damage);
                Set(fx, "playerDamageScale", 0f);
                Set(fx, "raycastLineOfSight", false);
                fx.Explode();
            }
            finally { Destroy(go); }
            Check("explosion: reaches at least one link of the sosig", expected.Count > 0, $"{expected.Count} links, {rbs.Count} rigidbodies in range");
            foreach (var l in body.links)
                CheckNear($"explosion: {l.name}#{l.linkIndex} Integrity drop", integ0[l] - l.Integrity, expected.TryGetValue(l, out float a) ? a : 0f);
            CheckNear("explosion: mustard drop (sum of the link amounts)", mustard0 - body.Mustard, body.hasMustard && mustard0 > 0f ? total : 0f);
            CheckNear("explosion: player health unchanged (scale 0)", player.CurrentHealth, health0);
        }

        // ---- blade --------------------------------------------------------------------------------------------------
        void Blade()
        {
            var blade = FindObjectsByType<MeleeBlade>(FindObjectsSortMode.None).FirstOrDefault(b => b != null && b.weapon != null && b.weapon.Rigidbody != null);
            if (blade == null) { Info("blade: not driven - no MeleeBlade with a weapon in the scene"); return; }
            var link = Link(1);
            var cut = new MeleeBlade.Cut
            {
                type = MeleeBlade.Cut.Type.Stab, blade = blade, cuttingBody = link.virtualRigidbody,
                cuttingColliders = new Collider[] { link.collider }, cuttables = new ICuttable[0],
                enterDepth = blade.length * 0.5f, exitDepth = blade.length * 0.5f, exits = false,
            };
            var states = (IDictionary)Get(link, "cutStates");
            float integ0 = link.Integrity, mustard0 = body.Mustard;
            sosigDamages.Clear();
            link.StartCut(cut);
            Check($"blade: StartCut with '{blade.name}' registers the cut", states.Contains(cut));
            Check("blade: StartCut -> TookDamage once", sosigDamages.Count == 1, $"{sosigDamages.Count}");
            if (sosigDamages.Count == 1)
            {
                var d = sosigDamages[0];   // RecordBladeDamage(0.1, 0.1) (0x505489C: 0.1 at 0x19AE78C in s0 and s1)
                Check("blade: StartCut damage (mustardLoss 0.1, bleed 0.1, penetratedShell, no integrity)",
                      Near(F(d, "mustardLossInstant"), 0.1f) && Near(F(d, "mustardBleed"), 0.1f) && B(d, "penetratedShell") && Near(F(d, "integrityDamage"), 0f),
                      $"{F(d, "mustardLossInstant")}, {F(d, "mustardBleed")}, {B(d, "penetratedShell")}, {F(d, "integrityDamage")}");
            }
            sosigDamages.Clear();
            link.EndCut(cut);
            Check("blade: EndCut removes the cut", !states.Contains(cut));
            Check("blade: EndCut -> TookDamage once with no mustard loss (no UpdateCut: internalDamage 0)",
                  sosigDamages.Count == 1 && Near(F(sosigDamages[0], "mustardLossInstant"), 0f) && Near(F(sosigDamages[0], "mustardBleed"), 0f), $"{sosigDamages.Count} calls");
            Check("blade: Integrity and mustard unchanged by a cut without movement", Near(link.Integrity, integ0) && Near(body.Mustard, mustard0),
                  $"integrity {integ0} -> {link.Integrity}, mustard {mustard0} -> {body.Mustard}");
        }

        // ---- player -------------------------------------------------------------------------------------------------
        void PlayerHit()
        {
            var hb = (PlayerHitbox)Get(player, "_hitboxHead");
            if (hb == null || hb.Collider == null) { Check("player: head hitbox", false); return; }
            if (player.invincible || (bool)player.invincibleTimer || player.IsDead) { Info("player: not hit - invincible or dead", $"invincible {player.invincible}, timer {(bool)player.invincibleTimer}, dead {player.IsDead}"); return; }
            Vector3 head = hb.Collider.bounds.center;
            Vector3 fwd = player.transform.forward; fwd.y = 0f; if (fwd.sqrMagnitude < 1e-4f) fwd = Vector3.forward;
            Vector3 origin = head + fwd.normalized * 1.5f;
            if (!hb.Collider.Raycast(new Ray(origin, (head - origin).normalized), out RaycastHit hit, 3f)) { Check("player: ray hits the head hitbox", false); return; }
            var armor = (IDictionary)Get(player, "_subhitboxArmor");
            bool resist = false;
            try { resist = player.StatusEffects.HasEffect(CommonStatusEffects.DamageResistance); } catch (Exception) { }
            float health0 = player.CurrentHealth;
            Vector3 dir = (head - origin).normalized;
            Shot shot = default; float expected = 0f;
            foreach (float v in new[] { 80f, 50f, 30f, 18f, 10f })
            {
                shot = Stopped(dir, v, 0.004f);
                expected = PlayerBallistic(shot, 1f) * hb.DamageMultiplier * playerScale * (isDevice ? 1f : 3f);
                if (expected < 0.25f * health0) break;
            }
            var fi = FindField(typeof(Player), "m_OnTakeDamage", "OnTakeDamage");
            playerDamages.Clear();
            var hook = Hook(player, fi, nameof(CapturePlayerDamage));
            try { TryDeliver("player", Event(shot, hit)); }
            finally { Unhook(player, fi, hook); }
            float lost = health0 - player.CurrentHealth;
            if (armor.Count > 0 || resist)
            {
                Info("player: armor or DamageResistance present, numeric check skipped", $"armor slots {armor.Count}, resistance {resist}");
                Check("player: health dropped", lost > 0f, $"{health0} -> {player.CurrentHealth}");
            }
            else
            {
                Info("player: head hit", $"speed {shot.v.magnitude:F0} m/s, hitbox multiplier {hb.DamageMultiplier}, difficulty x{playerScale}, IsDevice {isDevice} (x{(isDevice ? 1 : 3)})");
                CheckNear("player: health drop (CalculateBallisticPlayerDamage -> ProjectileHit -> Damage)", lost, Math.Min(expected, health0));
            }
            Check("player: OnTakeDamage called once", playerDamages.Count == 1, $"{playerDamages.Count}");
            if (playerDamages.Count == 1) CheckNear("player: OnTakeDamage amount = health drop", F(playerDamages[0], "amount"), lost);
            Set(player, "_currentHealth", health0);
            Info("player: health restored", $"{player.CurrentHealth}");
        }

        // ---- kill ---------------------------------------------------------------------------------------------------
        int onDie;
        bool despawnAfterDeath = true;
        object[] killArgs;
        void OnDie() { onDie++; }
        void OnTracked(EventTracker.EventType type, object source, object[] args)
        {
            if (type == EventTracker.EventType.Kill && ReferenceEquals(source, body)) killArgs = args;
        }

        IEnumerator Kill()
        {
            step = "kill";
            List<SosigWearable> falloff = null;
            SosigHoldable[] held = null;
            var tracker = Singleton<EventTracker>.I;
            bool hooked = false;
            try
            {
                falloff = body.wearing.Where(w => w != null && w.Def != null && w.Def.fallOffOnDeath).ToList();
                held = new[] { sosig.hands.GetHand(SosigHands.Side.Left).Holding, sosig.hands.GetHand(SosigHands.Side.Right).Holding };
                body.OnDie += OnDie;
                tracker?.OnEventTracked.AddListener(OnTracked);
                hooked = true;
                int shots = 0;
                foreach (int index in new[] { 0, 1, 2, 3, 1, 0 })
                {
                    if (body.Dead) break;
                    var link = Link(index);
                    if (link.IsExploded) continue;
                    if (!Aim(link.collider, Shooter, 0f, out RaycastHit hit, out Vector3 dir)) continue;
                    TryDeliver($"kill shot on {link.name}", Event(Stopped(dir, 900f, 0.05f), hit));
                    shots++;
                }
                Check("kill: the sosig is dead (SosigBody.Dead)", body.Dead, $"{shots} heavy shots, links {string.Join(", ", body.links.Select(l => $"{l.name} {(l.IsExploded ? "exploded" : l.Integrity.ToString("F0"))}"))}, mustard {body.Mustard:F1}");
                Check("kill: OnDie invoked once", onDie == 1, $"{onDie}");
                Check("kill: EventTracker Kill with [profile, source]", killArgs != null && killArgs.Length == 2 && ReferenceEquals(killArgs[0], profile),
                      killArgs == null ? (tracker == null ? "no EventTracker" : "no Kill event for this body") : $"{killArgs.Length} args, [0] {killArgs[0]}");
                Check("kill: still in AIManager.sosigs until it despawns", ai.sosigs.Any(s => ReferenceEquals(s, sosig)));
                despawnAfterDeath = B(body, "despawnAfterDeath");
                // Die: if (despawnAfterDeath) StartCoroutine(DespawnCoroutine()); its first step sets despawning (0x504AD40)
                if (despawnAfterDeath) Check("kill: DespawnCoroutine started (SosigBody.despawning set)", B(body, "despawning"));
                else Info("kill: despawnAfterDeath is off on this body - no despawn expected");
            }
            catch (Exception e) { Check("kill: ran without throwing", false, Describe(e)); }
            Flush("kill");
            for (int i = 0; i < (falloff?.Count ?? 0) + 10; i++) yield return null;
            try
            {
                if (held != null && held.Any(h => h != null))
                    Check("kill: hands dropped what they held (SosigHands.DropAll on OnDie)", sosig.hands.GetHand(SosigHands.Side.Left).Holding == null && sosig.hands.GetHand(SosigHands.Side.Right).Holding == null);
                else Info("kill: the sosig held nothing");
                if (falloff != null && falloff.Count > 0)
                    Check("kill: fallOffOnDeath wearables removed (DropWearablesOnDeathCoroutine)", falloff.All(w => w == null || !body.wearing.Contains(w)),
                          $"{falloff.Count(w => w != null && body.wearing.Contains(w))} of {falloff.Count} still worn");
                else Info("kill: no fallOffOnDeath wearables");
            }
            catch (Exception e) { Check("kill: drop checks ran without throwing", false, Describe(e)); }
            Flush("kill (drops)");

            // SosigBody.DespawnCoroutine (0x504AC68, #250): WaitForSeconds(15..25), explode the links, Destroy(gameObject)
            step = "despawn";
            float t0 = Time.realtimeSinceStartup;
            // DespawnCoroutine waits WaitForSeconds(15..25) - game time: Pause (window focus lost) sets Time.timeScale 0
            // An automated run loses window focus whenever the user works elsewhere, and Pause.OnApplicationFocus(false) pauses
            // the game (TimeManager.Update: timeScale 0), so WaitForSeconds never ends. Unless -porttest-combat-allowpause, the
            // probe keeps the game running for this wait the way the game does during scene loads (Pause.BlockPauseUnpause)
            // and puts the flag back afterwards.
            bool holdPause = !Has("-porttest-combat-allowpause");
            bool blockBefore = Pause.BlockPauseUnpause;
            if (holdPause)
            {
                try
                {
                    if (Pause.IsPaused) Pause.ForceUnpauseGame();
                    Pause.BlockPauseUnpause = true;
                    Info("despawn: pausing on focus loss blocked for this wait (Pause.BlockPauseUnpause; -porttest-combat-allowpause to leave it)");
                }
                catch (Exception e) { Info("despawn: could not hold the pause", Describe(e)); }
            }
            float s0 = Time.time, pausedReal = 0f;
            while (despawnAfterDeath && sosig != null && Time.time - s0 < 30f && Time.realtimeSinceStartup - t0 < 300f)
            {
                if (Time.timeScale == 0f) pausedReal += Time.unscaledDeltaTime;
                yield return null;
            }
            if (holdPause) { try { Pause.BlockPauseUnpause = blockBefore; } catch (Exception) { } }
            try
            {
                string when = $"{Time.time - s0:F1} s game time, {Time.realtimeSinceStartup - t0:F1} s real, {pausedReal:F1} s of it paused";
                if (!despawnAfterDeath) Info("despawn: not expected (despawnAfterDeath off)");
                else if (sosig != null && Time.time - s0 < 30f) Info("despawn: not judged - fewer than 30 s of game time passed within 300 s (the game was paused)", when);
                else Check("despawn: the dead sosig is destroyed within 30 s of game time (15-25 s + 4 x 0.01-0.03 s)", sosig == null, sosig == null ? when : "still there after " + when);
                if (sosig == null)
                {
                    bool removed = !ai.sosigs.Any(s => ReferenceEquals(s, sosig));
                    // Sosig.OnDestroy (0x4DC2E50) removes it only when profile.AIEntity (+0x189)
                    Check("despawn: AIManager.sosigs bookkeeping (removed iff profile.AIEntity)", removed == profile.AIEntity, $"removed {removed}, AIEntity {profile.AIEntity}");
                }
            }
            catch (Exception e) { Check("despawn: checks ran without throwing", false, Describe(e)); }
            if (hooked)
            {
                try { tracker?.OnEventTracked.RemoveListener(OnTracked); if (body != null) body.OnDie -= OnDie; } catch (Exception) { }
            }
            Flush("despawn");
        }

        void Cleanup()
        {
            if (body != null && fiTakeDamage != null) Unhook(body, fiTakeDamage, takeDamageHook);
            if (haveProjectile && global::Footlong.Ballistics.Ballistics.Instance != null)
                global::Footlong.Ballistics.Ballistics.Instance.EntityManager.DestroyEntity(projectile);
            haveProjectile = false;
        }
    }
}
