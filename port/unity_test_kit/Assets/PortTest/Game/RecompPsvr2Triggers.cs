using System;
using System.Collections.Generic;
using System.Reflection;
using Footlong;
using Footlong.FirearmModules;
using UnityEngine;

namespace PortTest
{
    // What the PSVR2 adaptive triggers and the headset motor do (RecompPsvr2 sends it), from the game's own state.
    //
    // Every firearm carries its own trigger numbers as game data; they are read from the firearm a hand holds by its
    // main grip, and turned into positions of the physical trigger (the game maps the controller's 0..1 through the
    // firearm's "input remap" first):
    //   self-loading firearms    FireControlGroup: trigger engage position (the break), the reset position of its
    //                            kind (simple / disconnector), double action, the selector (safe, semi, burst, auto)
    //   bolt and breech loaders  their Trigger module: break and reset (asked through its own public questions)
    //   revolvers                single action: the break set when the hammer is cocked; double action: a full pull
    // The trigger then is, per hand:
    //   safety on / trigger blocked    rigid from the start of the pull
    //   nothing to release (uncocked single action)   slack
    //   ready                          a wall that gives way at the firearm's break position ("weapon" effect)
    //   double action                  resistance growing along the whole pull to the break
    //   after the break                slack until the trigger is back past the firearm's reset position, where it
    //                                  ticks once and the wall returns; while an automatic fires: a buzz at its rate
    // The trigger has ten positions and the wall may only give way at positions 3..8, so a firearm that fires at the
    // very end of the pull gives way slightly before its shot. Where the firearm fires is not changed.
    // Headset motor (frequency only, no strength): a short pulse per shot of the player, a longer one when hurt; the
    // strength setting lengthens the pulses.
    public static class RecompPsvr2Triggers
    {
        public struct Gun
        {
            public bool held;          // a firearm is held by its main grip in this hand
            public bool blocked;       // safety on, or the firearm refuses the trigger
            public bool live;          // a pull releases something (cocked, or double action)
            public bool doubleAction;  // this pull is a long double-action pull
            public bool automatic;     // burst or full auto selected
            public float breakRaw;     // physical trigger position of the break, 0..1
            public float resetRaw;     // physical trigger position of the reset
        }

        public struct Latch
        {
            public bool broke;          // pulled past the break, not yet back past the reset
            public float tickUntil;     // the reset tick is playing until this time
            public float lastShot;      // time of the last shot counted while this hand's trigger was past the break
            public float shotInterval;  // seconds between its last two shots (0 = not known)
        }

        public const float TickSeconds = 0.045f;

        /// <summary>Strength setting (0..1) -> the motor's 1..8.</summary>
        public static int Strength(float setting) => Mathf.Clamp(Mathf.RoundToInt(Mathf.Clamp01(setting) * 8f), 1, 8);

        /// <summary>The position (3..8) at which the wall gives way for a break at this physical trigger position.</summary>
        public static int BreakZone(float breakRaw) => Mathf.Clamp(Mathf.RoundToInt(Mathf.Clamp01(breakRaw) * 9f), 3, 8);

        /// <summary>The effect for one hand. raw: the physical trigger now. Changes the latch.</summary>
        public static RecompPsvr2.Effect Choose(in Gun g, float raw, ref Latch latch, int strength, float now)
        {
            if (!g.held)
            {
                latch = default;
                return RecompPsvr2.Effect.Off;
            }
            int end = BreakZone(g.breakRaw);
            if (g.blocked)
            {
                latch.broke = false;
                return RecompPsvr2.Effect.Feedback(1, strength);
            }
            if (latch.broke)
            {
                if (raw <= g.resetRaw)
                {
                    latch.broke = false;
                    latch.tickUntil = now + TickSeconds;
                }
                else if (g.automatic && latch.lastShot > 0f && now - latch.lastShot < 0.3f)
                {
                    int hz = latch.shotInterval > 0.01f ? Mathf.Clamp(Mathf.RoundToInt(1f / latch.shotInterval), 5, 40) : 12;
                    return RecompPsvr2.Effect.Vibration(Mathf.Max(0, end - 3), strength, hz);
                }
                else return RecompPsvr2.Effect.Off;
            }
            else if (g.live && raw >= g.breakRaw)
            {
                latch.broke = true;
                return RecompPsvr2.Effect.Off;
            }
            if (now < latch.tickUntil) return RecompPsvr2.Effect.Vibration(0, strength, 80);
            if (!g.live) return RecompPsvr2.Effect.Off;
            if (g.doubleAction) return RecompPsvr2.Effect.Slope(1, end, Mathf.Max(1, strength / 3), strength);
            return RecompPsvr2.Effect.Weapon(Mathf.Clamp(end - 2, 2, 7), end, strength);
        }

        // ------------------------------------------------------------------ reading a firearm

        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;

        sealed class Info
        {
            public int kind;                 // 1 self-loading, 2 trigger module, 3 revolver, 0 unknown
            public float breakRaw = 0.9f, resetRaw = 0.2f;
            public Vector2 remap = new Vector2(0f, 1f);
            public bool doubleAction, hammerKind;
            public FireControlGroup fcg;
            public float resetNrm;
        }

        static readonly Dictionary<int, Info> infos = new Dictionary<int, Info>();
        static readonly Dictionary<string, FieldInfo> fields = new Dictionary<string, FieldInfo>();

        static FieldInfo Field(Type t, string name)
        {
            string key = t.FullName + "." + name;
            if (!fields.TryGetValue(key, out var f))
            {
                for (var x = t; x != null && f == null; x = x.BaseType) f = x.GetField(name, Any | BindingFlags.DeclaredOnly);
                fields[key] = f;
            }
            return f;
        }

        static T Get<T>(object o, string name, T fallback)
        {
            if (o == null) return fallback;
            var f = Field(o.GetType(), name);
            if (f == null) return fallback;
            object v = f.GetValue(o);
            return v is T t ? t : fallback;
        }

        static float Raw(Vector2 remap, float nrm) => Mathf.Clamp01(remap.x + Mathf.Clamp01(nrm) * (remap.y - remap.x));

        // the smallest input for which the question turns true (the questions are monotonic in the input)
        static float Threshold(Func<float, bool> past)
        {
            if (!past(1f)) return 1f;
            float lo = 0f, hi = 1f;
            for (int i = 0; i < 12; i++)
            {
                float mid = (lo + hi) * 0.5f;
                if (past(mid)) hi = mid; else lo = mid;
            }
            return hi;
        }

        static Info Describe(FirearmBase f)
        {
            var info = new Info();
            try
            {
                if (f is SelfLoadingFirearm sl && sl.FireControlGroup != null)
                {
                    var fcg = sl.FireControlGroup;
                    info.kind = 1;
                    info.fcg = fcg;
                    info.remap = Get(fcg.Trigger, "triggerInputRemap", new Vector2(0.1f, 1f));
                    float engage = Get(fcg, "triggerEngagePosNrm", 1f);
                    if (engage <= 0f) engage = 1f;
                    bool simple = fcg.type == FireControlGroup.FCGType.Simplified;
                    info.hammerKind = fcg.type == FireControlGroup.FCGType.HammerDisconnector || fcg.type == FireControlGroup.FCGType.HammerSearDisconnector;
                    float reset = simple ? Get(fcg, "simpleTriggerResetPosNrm", 0.4f) : Get(fcg, "disconnectorHammerEngagePosNrm", 0.1f);
                    info.doubleAction = Get(fcg, "isDoubleAction", false);
                    info.breakRaw = Raw(info.remap, engage);
                    info.resetRaw = Raw(info.remap, Mathf.Clamp(reset, 0.02f, Mathf.Max(0.02f, engage - 0.1f)));
                }
                else if (f is BoltActionFirearm || f is BreachLoadingFirearm)
                {
                    var t = f is BoltActionFirearm ba ? ba.trigger : ((BreachLoadingFirearm)f).trigger;
                    if (t != null)
                    {
                        info.kind = 2;
                        info.breakRaw = Threshold(t.IsAnalogInputPastBreak);
                        info.resetRaw = Mathf.Min(Threshold(t.IsAnalogInputPastReset), Mathf.Max(0.02f, info.breakRaw - 0.1f));
                        info.doubleAction = Get(f, "doubleActionTrigger", false);
                    }
                }
                else if (f is Revolver)
                {
                    info.kind = 3;
                    info.remap = Get(f, "triggerInputRemap", new Vector2(0f, 1f));
                    if (Mathf.Approximately(info.remap.x, info.remap.y)) info.remap = new Vector2(0f, 1f);
                    info.doubleAction = Get(f, "hasDoubleAction", false);
                    info.resetNrm = Get(f, "triggerResetPosition", 0.1f);
                    info.breakRaw = Raw(info.remap, 1f);
                    info.resetRaw = Raw(info.remap, Mathf.Clamp(info.resetNrm, 0.02f, 0.9f));
                }
            }
            catch (Exception ex)
            {
                info.kind = 0;
                Debug.Log($"[Recomp] psvr2: {f.GetType().Name} '{f.name}' could not be read: {ex.Message}");
            }
            return info;
        }

        /// <summary>The trigger of a firearm now (held is left false: the caller knows which hand holds it).</summary>
        public static bool Read(FirearmBase f, out Gun g)
        {
            g = default;
            if (f == null) return false;
            int id = f.GetInstanceID();
            if (!infos.TryGetValue(id, out var info))
            {
                if (infos.Count > 256) infos.Clear();
                infos[id] = info = Describe(f);
            }
            if (info.kind == 0) return false;
            g.breakRaw = info.breakRaw;
            g.resetRaw = info.resetRaw;
            bool cocked = f.IsCocked();
            switch (info.kind)
            {
                case 1:
                    g.blocked = f.IsSafetyEngaged() || !f.CanPullTrigger();
                    cocked = !info.hammerKind || info.fcg.Cocked;
                    var mode = f.GetFiringMode();
                    g.automatic = mode == FireControlGroup.SelectorPositionType.FullAuto || mode == FireControlGroup.SelectorPositionType.Burst;   // v200596: the firing mode is the fire control group's selector position type
                    break;
                case 2:
                    g.blocked = f.IsSafetyEngaged();
                    break;
                case 3:
                    if (cocked)
                    {
                        // single action: the break was set when the hammer came back
                        float sa = Get(f, "singleActionBreakThreshold", 1f);
                        g.breakRaw = Raw(info.remap, sa > 0.05f && sa <= 1f ? sa : 1f);
                        g.resetRaw = Mathf.Min(g.resetRaw, Mathf.Max(0.02f, g.breakRaw - 0.1f));
                    }
                    break;
            }
            g.live = cocked || info.doubleAction;
            g.doubleAction = info.doubleAction && !cocked;
            return true;
        }

        // ------------------------------------------------------------------ per frame

        static Latch latchLeft, latchRight;
        static int shotsSeen = -1;
        static float rumbleUntil;
        static int rumbleHz;
        static Player healthOf;
        static float healthSeen;
        static bool idle = true;
        static float pendingDamage;

        public static Gun LastLeft, LastRight;

        // for psvr2_log.txt: what is held and what its trigger does, written when it changes
        static readonly string[] heldName = new string[2];
        static readonly string[] loggedGun = new string[2];
        static readonly bool[] loggedBroke = new bool[2];

        static void LogHand(int h, in Gun g, in Latch latch, float raw)
        {
            if (!RecompPsvr2Log.Open) return;
            string hand = h == 0 ? "left" : "right";
            string text = !g.held ? "no firearm (by its main grip)"
                : $"{heldName[h]}: break at {g.breakRaw:F2} of the trigger (position {BreakZone(g.breakRaw)}), reset at {g.resetRaw:F2}; {(g.blocked ? "BLOCKED (safety / cannot pull)" : "free")}, {(g.live ? "live" : "nothing to release")}{(g.doubleAction ? ", double-action pull" : "")}{(g.automatic ? ", automatic" : "")}";
            if (text != loggedGun[h])
            {
                loggedGun[h] = text;
                RecompPsvr2Log.Line($"{hand} hand: {text}");
            }
            if (latch.broke != loggedBroke[h])
            {
                loggedBroke[h] = latch.broke;
                RecompPsvr2Log.Line($"{hand} hand: trigger {(latch.broke ? "passed the BREAK" : "back past the RESET")} at {raw:F2}");
            }
        }

        /// <summary>Test seam: the firearm state of a hand instead of the game's (null = the game's).</summary>
        public static Func<Footlong.Input.XRHand, Gun?> TestGun;

        /// <summary>Test seam: the physical trigger of a hand instead of the controller's.</summary>
        public static Func<Footlong.Input.XRHand, float> TestRaw;

        /// <summary>Test seam: count a shot of the player / an amount of damage taken.</summary>
        public static int TestShots;

        public static void TestDamage(float amount) => pendingDamage += amount;

        /// <summary>The driver is not connected: forget everything.</summary>
        public static void Idle()
        {
            if (idle) return;
            idle = true;
            latchLeft = latchRight = default;
            shotsSeen = -1;
            rumbleUntil = 0f;
            healthOf = null;
        }

        static Gun HandGun(Player player, Footlong.Input.XRHand hand)
        {
            var test = TestGun?.Invoke(hand);
            if (test.HasValue) return test.Value;
            if (player == null) return default;
            var ih = player.GetInteractionHand(hand);
            var held = ih != null ? ih.HoldingInteractable : null;
            if (held == null || !held.TryGetComponent(out FirearmBase f)) return default;
            if (f.mainGrip == null || f.mainGrip.MainHoldingHand != ih) return default;
            int hi = hand == Footlong.Input.XRHand.Left ? 0 : 1;
            if (!Read(f, out var g))
            {
                if (RecompPsvr2Log.Open && loggedGun[hi] != "unreadable:" + f.name)
                {
                    loggedGun[hi] = "unreadable:" + f.name;
                    RecompPsvr2Log.Line($"{(hi == 0 ? "left" : "right")} hand: {f.GetType().Name} '{f.name}' is not a kind of firearm the trigger code knows: no effect");
                }
                return default;
            }
            g.held = true;
            heldName[hi] = f.GetType().Name + " '" + f.name + "'";
            return g;
        }

        // The player's shot counter: PlayStatsManager.Stats.ShotsFired. Its types hang on the game's save assembly, which
        // the kit does not reference, so it is reached by name; the two getters are bound once per object (no garbage
        // per frame).
        static bool statsLooked;
        static PropertyInfo statsInstance, statsData, statsShots;
        static UnityEngine.Object statsManager;
        static Func<object> getData;
        static object boundData;
        static Func<int> getShots;
        static float statsNextLook;

        static int ShotsFired(float now)
        {
            try
            {
                if (!statsLooked)
                {
                    statsLooked = true;
                    var t = Type.GetType("Footlong.PlayStatsManager, Footlong");
                    for (var x = t; x != null && statsInstance == null; x = x.BaseType) statsInstance = x.GetProperty("I", BindingFlags.Public | BindingFlags.Static | BindingFlags.DeclaredOnly);
                    statsData = t?.GetProperty("Stats", BindingFlags.Public | BindingFlags.Instance);
                    statsShots = statsData?.PropertyType.GetProperty("ShotsFired", BindingFlags.Public | BindingFlags.Instance);
                    if (statsInstance == null || statsShots == null)
                    {
                        Debug.Log("[Recomp] psvr2: the game's shot counter was not found: no per-shot effects");
                        RecompPsvr2Log.Line("the game's shot counter was not found: no per-shot effects (automatic-fire buzz, headset pulse per shot)");
                    }
                }
                if (statsInstance == null || statsShots == null) return 0;
                if (statsManager == null && now >= statsNextLook)
                {
                    statsNextLook = now + 1f;
                    getData = null;
                    getShots = null;
                    boundData = null;
                    statsManager = statsInstance.GetValue(null) as UnityEngine.Object;
                    if (statsManager != null) getData = (Func<object>)Delegate.CreateDelegate(typeof(Func<object>), statsManager, statsData.GetGetMethod());
                }
                if (statsManager == null || getData == null) return 0;
                object data = getData();
                if (data == null) return 0;
                if (!ReferenceEquals(data, boundData))
                {
                    boundData = data;
                    getShots = (Func<int>)Delegate.CreateDelegate(typeof(Func<int>), data, statsShots.GetGetMethod());
                }
                return getShots();
            }
            catch (Exception ex)
            {
                statsInstance = null;
                Debug.Log("[Recomp] psvr2: the game's shot counter cannot be read: " + ex.Message);
                return 0;
            }
        }

        public static void Tick(bool triggers, float triggerStrength, bool rumble, float rumbleStrength)
        {
            idle = false;
            float now = Time.unscaledTime;
            var player = Singleton<Player>.I;
            // hurt: the player's health went down (a reset or a heal goes up)
            if (player != healthOf)
            {
                healthOf = player;
                healthSeen = player != null ? player.CurrentHealth : 0f;
            }
            else if (player != null)
            {
                float health = player.CurrentHealth;
                if (health < healthSeen - 0.01f) pendingDamage += healthSeen - health;
                healthSeen = health;
            }

            // shots of the player (the game's own counter)
            int shots = TestShots + ShotsFired(now);
            int newShots = shotsSeen < 0 ? 0 : Mathf.Max(0, shots - shotsSeen);
            shotsSeen = shots;

            var input = Singleton<Footlong.Input>.I;
            RecompPsvr2.Effect left = RecompPsvr2.Effect.Off, right = RecompPsvr2.Effect.Off;
            if (triggers && input != null && !Pause.IsPaused)
            {
                int strength = Strength(triggerStrength);
                LastLeft = HandGun(player, Footlong.Input.XRHand.Left);
                LastRight = HandGun(player, Footlong.Input.XRHand.Right);
                float rawL = TestRaw != null ? TestRaw(Footlong.Input.XRHand.Left) : input.GetAxis1D(Footlong.Input.XRKeyCode.Trigger, Footlong.Input.XRHand.Left);
                float rawR = TestRaw != null ? TestRaw(Footlong.Input.XRHand.Right) : input.GetAxis1D(Footlong.Input.XRKeyCode.Trigger, Footlong.Input.XRHand.Right);
                if (newShots > 0)
                {
                    Shot(ref latchLeft, now);
                    Shot(ref latchRight, now);
                }
                left = Choose(LastLeft, rawL, ref latchLeft, strength, now);
                right = Choose(LastRight, rawR, ref latchRight, strength, now);
                LogHand(0, LastLeft, latchLeft, rawL);
                LogHand(1, LastRight, latchRight, rawR);
            }
            else
            {
                latchLeft = latchRight = default;
                LastLeft = LastRight = default;
            }

            if (rumble)
            {
                float k = Mathf.Clamp01(rumbleStrength);
                if (newShots > 0)
                {
                    Pulse(20, Mathf.Lerp(0.03f, 0.12f, k), now);
                    RecompPsvr2Log.Line($"shot counted ({newShots}): headset pulse 20 Hz for {Mathf.Lerp(0.03f, 0.12f, k) * 1000f:F0} ms");
                }
                if (pendingDamage > 0f)
                {
                    Pulse(12, Mathf.Lerp(0.12f, 0.45f, k), now);
                    RecompPsvr2Log.Line($"hurt ({pendingDamage:F1} health): headset pulse 12 Hz for {Mathf.Lerp(0.12f, 0.45f, k) * 1000f:F0} ms");
                }
            }
            pendingDamage = 0f;
            RecompPsvr2.Want(left, right, rumble && now < rumbleUntil ? rumbleHz : 0);
        }

        static void Shot(ref Latch latch, float now)
        {
            if (!latch.broke) return;
            latch.shotInterval = latch.lastShot > 0f && now - latch.lastShot < 0.5f ? now - latch.lastShot : 0f;
            latch.lastShot = now;
        }

        static void Pulse(int hz, float seconds, float now)
        {
            if (now + seconds > rumbleUntil)
            {
                rumbleUntil = now + seconds;
                rumbleHz = hz;
            }
        }
    }
}
