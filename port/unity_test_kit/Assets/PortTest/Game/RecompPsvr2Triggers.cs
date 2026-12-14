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
    //
    // Which firearm a hand holds (second report from real hardware, RETUBED 0.2.10; see FirearmInHand): the hand holds
    // an Interactable, the firearm's own only while nothing is affixed to it. A magazine locked in its well, the barrel
    // of a closed break action or derringer, or an attachment makes the game join the parts into one body (a
    // CompoundRigidbody, the "Affixment Root", with an Interactable of its own), and the hand then holds that. Reading
    // only the held Interactable found no firearm in those cases, so no effect was sent at all for a pistol with its
    // magazine in or a closed breech loader (psvr2_log.txt: "no firearm (by its main grip)" while the same firearm
    // fired, its shots counted as "another held firearm"). The firearm is found through the hand's grab point and the
    // compound's parts now.
    //
    // Keeping the effect on the controller (first report, RETUBED 0.2.9, read then as the hardware dropping an unchanged
    // effect; the second report showed those effects had never been sent, see above): an effect is sent once, when it
    // changes, and the toolkit's driver also passes on only commands that differ from its last one. As a safety net
    // the effect is still sent again (RecompPsvr2.SendAgain), with the trigger at rest only:
    //   - 0.15 s after the firearm in the hand changes state (picked up, magazine in or out, a round chambered or
    //     fired, the action opened or closed, cocked, the safety) or after a shot of it, unless it was sent after that
    //   - every 2 s while it is held (a safety net)
    // "At rest" is before the wall of a "weapon" effect (re-applying it inside the wall would reset its break), and
    // not deep into a pull for the effects that push back the same at every position.
    //
    // Shots: the game's event tracker (EventTracker "Shoot" from FirearmBase.Fire), counted for the hand whose main
    // grip holds that firearm; it fires in every game mode (the play-stats shot counter read before does not count in
    // the sandbox, where the automatic-fire buzz and the headset pulse per shot never came).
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
            // the firearm's loading (written to psvr2_log.txt; a change sends the effect again)
            public int magazine;       // 0 no magazine well, 1 none in it, 2 a magazine in
            public bool loaded;        // a round in a chamber (any barrel, any chamber of a cylinder)
            public bool actionOpen;    // slide / bolt back, breech or cylinder open
        }

        public struct Latch
        {
            public bool broke;          // pulled past the break, not yet back past the reset
            public float tickUntil;     // the reset tick is playing until this time
            public float lastShot;      // time of the last shot counted while this hand's trigger was past the break
            public float shotInterval;  // seconds between its last two shots (0 = not known)
        }

        public const float TickSeconds = 0.045f;

        /// <summary>Seconds after a change of the firearm or a shot before its effect is sent again.</summary>
        public const float AgainAfter = 0.15f;

        /// <summary>Seconds between sends of an unchanged effect while a firearm is held.</summary>
        public const float AgainEvery = 2f;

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

        /// <summary>The physical trigger position up to which an effect may be sent again (-1: never): before the
        /// wall of a "weapon" effect, which breaks once per pull; not deep into a pull for the others.</summary>
        public static float AtRest(RecompPsvr2.Effect e)
        {
            switch (e.mode)
            {
                case 2: return e.a / 10f - 0.05f;
                case 1:
                case 5: return e.a / 10f + 0.05f;
                default: return -1f;   // off; the vibrations are short and change by themselves
            }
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
            public bool hasWell;             // takes a detachable magazine
            public bool noActionState;       // IsActionOpen threw for this firearm: not asked again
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
                    info.doubleAction = fcg.IsDoubleAction;   // the game's own answer: only a hammer-sear-disconnector group is double action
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
                if (info.kind != 0)
                {
                    var wells = f.GetMagazineWells();
                    info.hasWell = wells != null && wells.Length > 0;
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
            // the loading: only reported (and a change sends the effect again); what the trigger does is unchanged
            try { g.loaded = f.IsLoaded(); } catch (Exception) { }
            if (!info.noActionState)
            {
                try { g.actionOpen = f.IsActionOpen(); }
                catch (Exception) { info.noActionState = true; }
            }
            if (info.hasWell)
            {
                try { g.magazine = f.HasMagazineLocked() ? 2 : 1; } catch (Exception) { }
            }
            return true;
        }

        // ------------------------------------------------------------------ per frame

        static Latch latchLeft, latchRight;
        static float rumbleUntil;
        static int rumbleHz;
        static Player healthOf;
        static float healthSeen;
        static bool idle = true;
        static float pendingDamage;

        public static Gun LastLeft, LastRight;

        // for psvr2_log.txt: what is held and what its trigger does, written when it changes
        static readonly string[] heldName = new string[2];
        static readonly string[] holdsText = new string[2];   // the line when the hand holds something else (null: nothing)
        static readonly FirearmBase[] namedFirearm = new FirearmBase[2];
        static readonly string[] namedRoute = new string[2];
        const string NoFirearm = "no firearm (by its main grip)";
        static readonly string[] loggedGun = new string[2];
        static readonly bool[] loggedBroke = new bool[2];

        static string Loading(in Gun g) =>
            $"{(g.magazine == 2 ? "magazine in, " : g.magazine == 1 ? "no magazine, " : "")}{(g.loaded ? "loaded" : "empty")}, action {(g.actionOpen ? "open" : "closed")}";

        static void LogHand(int h, in Gun g, in Latch latch, float raw)
        {
            if (!RecompPsvr2Log.Open) return;
            string hand = h == 0 ? "left" : "right";
            string text = !g.held ? holdsText[h] ?? NoFirearm
                : $"{heldName[h]}: break at {g.breakRaw:F2} of the trigger (position {BreakZone(g.breakRaw)}), reset at {g.resetRaw:F2}; {(g.blocked ? "BLOCKED (safety / cannot pull)" : "free")}, {(g.live ? "live" : "nothing to release")}{(g.doubleAction ? ", double-action pull" : "")}{(g.automatic ? ", automatic" : "")}; {Loading(g)}";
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

        // ---- sending an unchanged effect again (see the top): per hand
        static readonly RecompPsvr2.Effect[] wanted = new RecompPsvr2.Effect[2];
        static readonly float[] sentAt = new float[2];       // when the effect wanted now was sent (changed, or sent again)
        static readonly float[] againAt = new float[2];      // it is to be sent again at or after this time (0: no)
        static readonly string[] againWhy = new string[2];
        static readonly bool[] againPeriodic = new bool[2];
        static readonly bool[] periodicLogged = new bool[2];
        static readonly int[] heldState = new int[2];        // the firearm's state last frame (0: no firearm)

        static int State(in Gun g) => 1 | (g.magazine << 1) | (g.loaded ? 8 : 0) | (g.actionOpen ? 16 : 0) | (g.live ? 32 : 0) | (g.blocked ? 64 : 0) | (g.doubleAction ? 128 : 0);

        static string Changes(int was, int now)
        {
            var parts = new List<string>(3);
            int wasMag = (was >> 1) & 3, nowMag = (now >> 1) & 3;
            if (wasMag != nowMag && nowMag != 0) parts.Add(nowMag == 2 ? "magazine in" : "magazine out");
            if (((was ^ now) & 8) != 0) parts.Add((now & 8) != 0 ? "loaded" : "emptied");
            if (((was ^ now) & 16) != 0) parts.Add((now & 16) != 0 ? "action opened" : "action closed");
            if (((was ^ now) & 32) != 0) parts.Add((now & 32) != 0 ? "cocked" : "released");
            if (((was ^ now) & 64) != 0) parts.Add((now & 64) != 0 ? "blocked" : "unblocked");
            if (((was ^ now) & 128) != 0) parts.Add((now & 128) != 0 ? "double action" : "single action");
            return "after: " + string.Join(", ", parts);
        }

        static void Again(int h, float at, string why)
        {
            if (at <= againAt[h]) return;
            againAt[h] = at;
            againWhy[h] = why;
            againPeriodic[h] = false;
        }

        static void Upkeep(int h, in Gun g, RecompPsvr2.Effect e, float raw, bool shot, float now)
        {
            if (!e.Equals(wanted[h]))
            {
                wanted[h] = e;
                sentAt[h] = now;
            }
            if (!g.held)
            {
                heldState[h] = 0;
                againAt[h] = 0f;
                periodicLogged[h] = false;
                return;
            }
            int st = State(g);
            if (st != heldState[h])
            {
                Again(h, now + AgainAfter, heldState[h] == 0 ? "picked up" : Changes(heldState[h], st));
                heldState[h] = st;
            }
            if (shot) Again(h, now + AgainAfter, "after a shot");
            float rest = AtRest(e);
            if (rest < 0f) return;
            if (againAt[h] > 0f && sentAt[h] >= againAt[h]) againAt[h] = 0f;   // it changed after that anyway
            if (againAt[h] <= 0f && now - sentAt[h] >= AgainEvery)
            {
                againAt[h] = now;
                againWhy[h] = $"held unchanged for {AgainEvery:F0} s";
                againPeriodic[h] = true;
            }
            if (againAt[h] <= 0f || now < againAt[h] || raw > rest) return;
            string why = againWhy[h];
            bool quiet = againPeriodic[h] && periodicLogged[h];
            if (againPeriodic[h] && !periodicLogged[h])
            {
                periodicLogged[h] = true;
                why += "; the next ones while this firearm is held are not logged";
            }
            RecompPsvr2.SendAgain(h, why, quiet);
            sentAt[h] = now;
            againAt[h] = 0f;
        }

        static void ForgetUpkeep()
        {
            for (int h = 0; h < 2; h++)
            {
                wanted[h] = default;
                sentAt[h] = againAt[h] = 0f;
                heldState[h] = 0;
                periodicLogged[h] = false;
            }
        }

        // ---- shots of the player: the game's event tracker
        static EventTracker shotSource;
        static readonly UnityEngine.Events.UnityAction<EventTracker.EventType, object, object[]> onTracked = OnTracked;
        static readonly FirearmBase[] heldFirearm = new FirearmBase[2];
        static readonly int[] pendingShots = new int[3];     // left hand, right hand, another held firearm
        static int testShotsSeen;

        static void OnTracked(EventTracker.EventType type, object source, object[] data)
        {
            if (type != EventTracker.EventType.Shoot) return;
            var f = source as FirearmBase;
            if (ReferenceEquals(f, null)) return;
            if (ReferenceEquals(f, heldFirearm[0])) pendingShots[0]++;
            else if (ReferenceEquals(f, heldFirearm[1])) pendingShots[1]++;
            else
            {
                try
                {
                    if (f != null && f.IsHeld())
                    {
                        pendingShots[2]++;
                        // which firearm, and which hand holds its main grip (a hand here means it was not found in that hand)
                        var by = f.mainGrip != null ? f.mainGrip.MainHoldingHand : null;
                        otherShot = $"'{f.name}', main grip held by {(by != null ? by.xrHand.ToString().ToLowerInvariant() + " hand" : "no hand")}";
                    }
                }
                catch (Exception) { }
            }
        }

        static string otherShot;

        static void BindShots()
        {
            EventTracker t;
            try { t = Singleton<EventTracker>.I; } catch (Exception) { t = null; }
            if (t == null) t = null;   // a destroyed one counts as none
            if (ReferenceEquals(t, shotSource)) return;
            if (!ReferenceEquals(shotSource, null))
            {
                try { shotSource.OnEventTracked?.RemoveListener(onTracked); } catch (Exception) { }
            }
            shotSource = t;
            if (t == null) return;
            try
            {
                if (t.OnEventTracked == null) t.OnEventTracked = new EventTracker.ParameterEvent();
                t.OnEventTracked.AddListener(onTracked);
            }
            catch (Exception ex)
            {
                RecompPsvr2Log.Line("the game's shot events could not be followed: " + ex.Message + " (no per-shot effects)");
            }
        }

        /// <summary>Test seam: the firearm state of a hand instead of the game's (null = the game's).</summary>
        public static Func<Footlong.Input.XRHand, Gun?> TestGun;

        /// <summary>Test seam: the physical trigger of a hand instead of the controller's.</summary>
        public static Func<Footlong.Input.XRHand, float> TestRaw;

        /// <summary>Test seam: count a shot of the player (one for each hand's trigger) / an amount of damage taken.</summary>
        public static int TestShots;

        public static void TestDamage(float amount) => pendingDamage += amount;

        /// <summary>The driver is not connected: forget everything.</summary>
        public static void Idle()
        {
            if (idle) return;
            idle = true;
            latchLeft = latchRight = default;
            rumbleUntil = 0f;
            healthOf = null;
            pendingShots[0] = pendingShots[1] = pendingShots[2] = 0;
            heldFirearm[0] = heldFirearm[1] = null;
            testShotsSeen = TestShots;
            ForgetUpkeep();
            ForgetLookUps();
        }

        static void ForgetLookUps()
        {
            Array.Clear(lookKey, 0, lookKey.Length);
            for (int h = 0; h < 2; h++) { lookFound[h] = null; lookRoute[h] = null; holdsText[h] = null; namedFirearm[h] = null; namedRoute[h] = null; }
        }

        // ---- which firearm a hand holds by its main grip (see the top: the held Interactable can be a compound's)
        static readonly List<FirearmBase> partFirearms = new List<FirearmBase>();
        static readonly int[] lookKey = new int[2 * 3];             // per hand: held Interactable, grab point, compound parts
        static readonly FirearmBase[] lookFound = new FirearmBase[2];
        static readonly string[] lookRoute = new string[2];

        static bool MainGripIn(FirearmBase f, InteractionHand ih) => f != null && f.mainGrip != null && f.mainGrip.MainHoldingHand == ih;

        static CompoundRigidbody CompoundOf(Interactable held)
        {
            if (held.compound != null) return held.compound;
            var root = held.Root;
            return root != null ? root.compound : null;
        }

        /// <summary>The firearm whose main grip this hand holds, also when the hand holds the compound of a firearm and
        /// what is affixed to it; route says how it was found (null: it is the held Interactable itself).</summary>
        public static FirearmBase FirearmInHand(InteractionHand ih, out string route)
        {
            route = null;
            var held = ih != null ? ih.HoldingInteractable : null;
            if (held == null) return null;
            // the firearm's own Interactable (nothing affixed)
            if (held.TryGetComponent(out FirearmBase f) && MainGripIn(f, ih)) return f;
            // the grab point the hand holds belongs to the firearm (the compound carries its parts' grab points)
            var gp = ih.grabInfo.grabPoint;
            if (gp != null)
            {
                f = gp.GetComponentInParent<FirearmBase>(true);
                if (MainGripIn(f, ih))
                {
                    var c0 = CompoundOf(held);
                    route = c0 != null ? $"through the compound '{c0.name}' of {c0.ChildCount()} parts" : $"through the grab point '{gp.name}'";
                    return f;
                }
            }
            // a part of the compound the hand holds
            var c = CompoundOf(held);
            if (c != null)
            {
                for (int i = 0; i < c.childBodies.Count; i++)
                {
                    var part = c.childBodies[i];
                    if (part == null) continue;
                    part.GetComponentsInChildren(true, partFirearms);
                    foreach (var x in partFirearms)
                    {
                        if (!MainGripIn(x, ih)) continue;
                        partFirearms.Clear();
                        route = $"through the compound '{c.name}' of {c.ChildCount()} parts";
                        return x;
                    }
                }
                partFirearms.Clear();
            }
            return null;
        }

        // what a hand holds that is not a firearm by its main grip, for psvr2_log.txt
        static string Holds(InteractionHand ih)
        {
            var held = ih.HoldingInteractable;
            var sb = new System.Text.StringBuilder(NoFirearm);
            sb.Append($"; holds '{held.name}'");
            var gp = ih.grabInfo.grabPoint;
            if (gp != null)
            {
                var owner = gp.GetComponentInParent<FirearmBase>(true);
                sb.Append($" by the grab point '{gp.name}'");
                if (owner != null) sb.Append($" of the firearm '{owner.name}' (its main grip is held by {(owner.mainGrip != null && owner.mainGrip.MainHoldingHand != null ? owner.mainGrip.MainHoldingHand.xrHand + " hand" : "no hand")})");
            }
            var c = CompoundOf(held);
            if (c != null)
            {
                sb.Append($", a compound of {c.ChildCount()} parts:");
                for (int i = 0; i < c.childBodies.Count && i < 6; i++)
                    if (c.childBodies[i] != null) sb.Append($" '{c.childBodies[i].name}'");
            }
            return sb.ToString();
        }

        static FirearmBase LookUp(int hi, InteractionHand ih, out string route)
        {
            // looked up again only when what the hand holds changes (the held Interactable, its grab point, the parts)
            var held = ih.HoldingInteractable;
            var gp = held != null ? ih.grabInfo.grabPoint : null;
            var c = held != null ? CompoundOf(held) : null;
            int k0 = held != null ? held.GetInstanceID() : 0, k1 = gp != null ? gp.GetInstanceID() : 0, k2 = c != null ? c.ChildCount() + 1 : 0;
            int b = hi * 3;
            var known = lookFound[hi];
            if (lookKey[b] == k0 && lookKey[b + 1] == k1 && lookKey[b + 2] == k2 && (known == null || MainGripIn(known, ih)))
            {
                route = lookRoute[hi];
                return known;
            }
            lookKey[b] = k0; lookKey[b + 1] = k1; lookKey[b + 2] = k2;
            var f = FirearmInHand(ih, out route);
            lookFound[hi] = f;
            lookRoute[hi] = route;
            holdsText[hi] = f == null && held != null ? Holds(ih) : null;
            return f;
        }

        static Gun HandGun(Player player, Footlong.Input.XRHand hand)
        {
            int hi = hand == Footlong.Input.XRHand.Left ? 0 : 1;
            heldFirearm[hi] = null;
            var test = TestGun?.Invoke(hand);
            if (test.HasValue) return test.Value;
            if (player == null) return default;
            var ih = player.GetInteractionHand(hand);
            if (ih == null) return default;
            var f = LookUp(hi, ih, out string route);
            if (f == null) return default;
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
            heldFirearm[hi] = f;
            if (!ReferenceEquals(namedFirearm[hi], f) || !ReferenceEquals(namedRoute[hi], route))
            {
                namedFirearm[hi] = f;
                namedRoute[hi] = route;
                heldName[hi] = f.GetType().Name + " '" + f.name + "'" + (route != null ? " (held " + route + ")" : "");
            }
            return g;
        }

        public static void Tick(bool triggers, float triggerStrength, bool rumble, float rumbleStrength)
        {
            if (idle) testShotsSeen = TestShots;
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

            // shots of the player since the last frame, per hand (the firearms seen in the hands last frame)
            BindShots();
            int test = Mathf.Max(0, TestShots - testShotsSeen);
            testShotsSeen = TestShots;
            int shotsL = pendingShots[0] + test, shotsR = pendingShots[1] + test;
            int newShots = pendingShots[0] + pendingShots[1] + pendingShots[2] + test;
            string shotText = newShots > 0 ? $"shot counted (left hand {pendingShots[0]}, right hand {pendingShots[1]}, another held firearm {pendingShots[2]}{(pendingShots[2] > 0 && otherShot != null ? ": " + otherShot : "")}{(test > 0 ? ", test " + test : "")})" : null;
            pendingShots[0] = pendingShots[1] = pendingShots[2] = 0;
            otherShot = null;

            var input = Singleton<Footlong.Input>.I;
            RecompPsvr2.Effect left = RecompPsvr2.Effect.Off, right = RecompPsvr2.Effect.Off;
            if (triggers && input != null && !Pause.IsPaused)
            {
                int strength = Strength(triggerStrength);
                LastLeft = HandGun(player, Footlong.Input.XRHand.Left);
                LastRight = HandGun(player, Footlong.Input.XRHand.Right);
                float rawL = TestRaw != null ? TestRaw(Footlong.Input.XRHand.Left) : input.GetAxis1D(Footlong.Input.XRKeyCode.Trigger, Footlong.Input.XRHand.Left);
                float rawR = TestRaw != null ? TestRaw(Footlong.Input.XRHand.Right) : input.GetAxis1D(Footlong.Input.XRKeyCode.Trigger, Footlong.Input.XRHand.Right);
                if (shotsL > 0) Shot(ref latchLeft, now);
                if (shotsR > 0) Shot(ref latchRight, now);
                left = Choose(LastLeft, rawL, ref latchLeft, strength, now);
                right = Choose(LastRight, rawR, ref latchRight, strength, now);
                LogHand(0, LastLeft, latchLeft, rawL);
                LogHand(1, LastRight, latchRight, rawR);
                Upkeep(0, LastLeft, left, rawL, shotsL > 0, now);
                Upkeep(1, LastRight, right, rawR, shotsR > 0, now);
            }
            else
            {
                latchLeft = latchRight = default;
                LastLeft = LastRight = default;
                heldFirearm[0] = heldFirearm[1] = null;
                ForgetUpkeep();
            }

            if (rumble)
            {
                float k = Mathf.Clamp01(rumbleStrength);
                if (newShots > 0)
                {
                    Pulse(20, Mathf.Lerp(0.03f, 0.12f, k), now);
                    RecompPsvr2Log.Line($"{shotText}: headset pulse 20 Hz for {Mathf.Lerp(0.03f, 0.12f, k) * 1000f:F0} ms");
                }
                if (pendingDamage > 0f)
                {
                    Pulse(12, Mathf.Lerp(0.12f, 0.45f, k), now);
                    RecompPsvr2Log.Line($"hurt ({pendingDamage:F1} health): headset pulse 12 Hz for {Mathf.Lerp(0.12f, 0.45f, k) * 1000f:F0} ms");
                }
            }
            else if (shotText != null && triggers) RecompPsvr2Log.Line(shotText);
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
