using System;
using System.Collections;
using System.Collections.Generic;
using Footlong;
using UnityEngine;
using ConfiguRApp = Footlong.VendOS.ConfiguR.ConfiguR;
using VendOSApp = Footlong.VendOS.VendOS;

namespace PortTest
{
    // -porttest-psvr2 (desktop, no headset, no PSVR2): RecompPsvr2 against a recording stand-in for the toolkit's library.
    //   absent    without a headset nothing is looked for and the settings tab does not exist
    //   command   the 56-byte trigger command of each effect
    //   model     the effect chosen through a pull of a semi-automatic, a blocked trigger, an uncocked one, a double
    //             action pull and automatic fire (RecompPsvr2Triggers.Choose)
    //   firearms  every firearm in the scene: its break and reset read from the game's data
    //   driver    with the stand-in connected: the tab appears; a made-up firearm in the right hand sends the right
    //             controller's commands as its trigger moves; strength follows the setting; a shot and a hit pulse the
    //             headset motor; the toggles switch each off
    //   loading   the first PSVR2 report (0.2.9): the effect of a pistol whose magazine goes in and chambers a round,
    //             and of a derringer whose breech closes on its cartridges, did not reach the trigger; the same command
    //             worked where it was sent anew between pulls. The stand-in passes a command on only when it differs
    //             from its last one (as the toolkit's driver does) and can lose the controller's effect the way the
    //             hardware did; the effect has to be back on the controller after the loading, after a while held
    //             unchanged, and not be sent again while the trigger is inside a wall
    // Logs "[PortTest] psvr2: <check>: PASS|FAIL ..." and "[PortTest] psvr2: N passed, M failed".
    public sealed class RecompPsvr2Probe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-psvr2") < 0) return;
            var go = new GameObject("PortTest.RecompPsvr2Probe");
            DontDestroyOnLoad(go);
            go.AddComponent<RecompPsvr2Probe>();
        }

        // The toolkit's library and driver, and the controller: "last" is the last command sent; "passed" the last one
        // the driver passed on (it ignores a command equal to it); "applied" what the controller's trigger does.
        sealed class Recorder : RecompPsvr2.IBackend
        {
            public readonly object gate = new object();
            public readonly List<string> log = new List<string>();
            public readonly byte[][] last = { new byte[RecompPsvr2.CommandBytes], new byte[RecompPsvr2.CommandBytes] };
            readonly byte[][] passed = { new byte[RecompPsvr2.CommandBytes], new byte[RecompPsvr2.CommandBytes] };
            readonly byte[][] applied = { new byte[RecompPsvr2.CommandBytes], new byte[RecompPsvr2.CommandBytes] };
            readonly byte[] off = new byte[RecompPsvr2.CommandBytes];
            public readonly int[] triggerCalls = new int[2];
            public readonly int[] againCalls = new int[2];
            public int rumble = -1, rumbleOn, closed;

            public bool Connect(out string note) { note = "stand-in"; return true; }

            void Pass(int controller, byte[] command)
            {
                bool same = true;
                for (int i = 0; i < RecompPsvr2.CommandBytes; i++) if (command[i] != passed[controller][i]) same = false;
                if (same) return;   // the driver passes on changes only
                Array.Copy(command, passed[controller], RecompPsvr2.CommandBytes);
                Array.Copy(command, applied[controller], RecompPsvr2.CommandBytes);
            }

            public int SetTrigger(int controller, byte[] command)
            {
                lock (gate)
                {
                    Array.Copy(command, last[controller], RecompPsvr2.CommandBytes);
                    triggerCalls[controller]++;
                    Pass(controller, command);
                    log.Add($"{(controller == 0 ? "L" : "R")}:{command[0]}/{command[8]}/{command[9]}/{command[10]}/{command[11]}");
                }
                return 0;
            }

            public int SetTriggerAgain(int controller, byte[] command)
            {
                lock (gate)
                {
                    Array.Copy(command, last[controller], RecompPsvr2.CommandBytes);
                    againCalls[controller]++;
                    Pass(controller, off);
                    Pass(controller, command);
                    log.Add($"{(controller == 0 ? "L" : "R")} again:{command[0]}/{command[8]}/{command[9]}/{command[10]}/{command[11]}");
                }
                return 0;
            }

            /// <summary>The controller's effect is replaced by something else (the driver still counts it as passed).</summary>
            public void Drop(int controller) { lock (gate) Array.Clear(applied[controller], 0, RecompPsvr2.CommandBytes); }

            public string Applied(int controller) { lock (gate) return $"{applied[controller][0]}/{applied[controller][8]}/{applied[controller][9]}/{applied[controller][10]}/{applied[controller][11]}"; }

            public int SetRumble(byte hz)
            {
                lock (gate)
                {
                    if (hz != 0 && rumble <= 0) rumbleOn++;
                    rumble = hz;
                    log.Add("H:" + hz);
                }
                return 0;
            }

            public void Close() { lock (gate) closed++; }

            public string Last(int controller) { lock (gate) return $"{last[controller][0]}/{last[controller][8]}/{last[controller][9]}/{last[controller][10]}/{last[controller][11]}"; }
        }

        int passed, failed;

        static void Log(string s) => Debug.Log("[PortTest] psvr2: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static IEnumerator Wait(float seconds)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < seconds) yield return null;
        }

        VendOSApp vendOS;
        ConfiguRApp conf;

        // the settings menu, brought up the way RecompProbe does (the Vendo's VendOS, its Configure app, the Recomp tab)
        IEnumerator BringUpMenu()
        {
            float t0 = Time.realtimeSinceStartup;
            while (vendOS == null && Time.realtimeSinceStartup - t0 < 20f)
            {
                foreach (var v in FindObjectsByType<VendOSApp>(FindObjectsInactive.Include, FindObjectsSortMode.None))
                    if (v != null && v.gameObject.scene.IsValid() && (vendOS == null || (v.gameObject.activeInHierarchy && !vendOS.gameObject.activeInHierarchy))) vendOS = v;
                if (vendOS == null) yield return null;
            }
            if (vendOS == null) yield break;
            for (var t = vendOS.transform; t != null; t = t.parent) if (!t.gameObject.activeSelf) t.gameObject.SetActive(true);
            if (!vendOS.enabled) vendOS.enabled = true;
            t0 = Time.realtimeSinceStartup;
            while ((vendOS.AllApps.Count == 0 || vendOS.CurrentApp == null) && Time.realtimeSinceStartup - t0 < 10f) yield return null;
            if (vendOS.AllApps.Count == 0)
            {
                try { typeof(VendOSApp).GetMethod("Start", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)?.Invoke(vendOS, null); }
                catch (Exception ex) { Log("VendOS.Start threw: " + (ex.InnerException ?? ex).Message); }
                yield return null;
                yield return null;
            }
            if (vendOS.CurrentApp == null && vendOS.AllApps.Count > 0)
            {
                try { vendOS.NavigateHome(); } catch (Exception ex) { Log("NavigateHome threw: " + ex.Message); }
                yield return null;
                yield return null;
            }
            foreach (var a in vendOS.AllApps) if (a is ConfiguRApp c) conf = c;
            if (conf == null) yield break;
            try { vendOS.NavigateAppState(conf, null); }
            catch (Exception ex) { Log("opening Configure threw: " + ex.Message); }
            t0 = Time.realtimeSinceStartup;
            while (!conf.PortInitialized && Time.realtimeSinceStartup - t0 < 30f) yield return null;
            yield return null;
            yield return null;
            yield return null;
        }

        IEnumerator Start()
        {
            float t0 = Time.realtimeSinceStartup;
            while (Camera.main == null && Time.realtimeSinceStartup - t0 < 60f) yield return null;
            // the level itself (the first scene with a camera is the loading scene): the player with gloves on
            t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 60f)
            {
                var pl = Singleton<Player>.I;
                var rh = pl != null ? pl.GetInteractionHand(Footlong.Input.XRHand.Right) : null;
                if (rh != null && rh.animator != null && rh.animator.WearingGloves != null) break;
                yield return null;
            }
            yield return Wait(4f);
            yield return BringUpMenu();
            Log($"menu: VendOS {(vendOS != null)}, Configure app {(conf != null)}, Recomp pages {RecompPage.Pages.Count}");

            // ---- absent
            Check("absent: nothing connected without a headset", !RecompPsvr2.Available, RecompPsvr2.Status);
            bool anyTab = false;
            foreach (var p in RecompPage.Pages) if (p.Key == RecompPage.Psvr2Key) anyTab = true;
            Check("absent: no PSVR2 tab", !anyTab, $"{RecompPage.Pages.Count} Recomp pages");

            // ---- command
            var cmd = new byte[RecompPsvr2.CommandBytes];
            for (int i = 0; i < cmd.Length; i++) cmd[i] = 0xEE;
            RecompPsvr2.Effect.Weapon(5, 7, 6).Encode(cmd);
            bool rest = true;
            for (int i = 0; i < cmd.Length; i++) if (i != 0 && i != 8 && i != 9 && i != 10 && cmd[i] != 0) rest = false;
            Check("command: weapon 5-7 strength 6", cmd[0] == 2 && cmd[8] == 5 && cmd[9] == 7 && cmd[10] == 6 && rest, $"mode {cmd[0]}, parameters {cmd[8]} {cmd[9]} {cmd[10]} {cmd[11]}, other bytes zero {rest}, {cmd.Length} bytes");
            var w = RecompPsvr2.Effect.Weapon(0, 9, 20);
            Check("command: weapon stays inside the motor's limits", w.a == 2 && w.b == 8 && w.c == 8, w.ToString());
            Check("command: strength 0 is off", RecompPsvr2.Effect.Weapon(3, 6, 0).mode == 0 && RecompPsvr2.Effect.Feedback(1, 0).mode == 0, "weapon and feedback");
            Check("command: break positions", RecompPsvr2Triggers.BreakZone(1f) == 8 && RecompPsvr2Triggers.BreakZone(0.9f) == 8 && RecompPsvr2Triggers.BreakZone(0.6f) == 5 && RecompPsvr2Triggers.BreakZone(0.1f) == 3,
                $"1.0 -> {RecompPsvr2Triggers.BreakZone(1f)}, 0.9 -> {RecompPsvr2Triggers.BreakZone(0.9f)}, 0.6 -> {RecompPsvr2Triggers.BreakZone(0.6f)}, 0.1 -> {RecompPsvr2Triggers.BreakZone(0.1f)}");

            // ---- model
            var semi = new RecompPsvr2Triggers.Gun { held = true, live = true, breakRaw = 0.7f, resetRaw = 0.3f };
            var latch = default(RecompPsvr2Triggers.Latch);
            var e1 = RecompPsvr2Triggers.Choose(semi, 0.2f, ref latch, 6, 0f);
            var e2 = RecompPsvr2Triggers.Choose(semi, 0.75f, ref latch, 6, 0.1f);
            var e3 = RecompPsvr2Triggers.Choose(semi, 0.5f, ref latch, 6, 0.2f);
            var e4 = RecompPsvr2Triggers.Choose(semi, 0.25f, ref latch, 6, 0.3f);
            var e5 = RecompPsvr2Triggers.Choose(semi, 0.1f, ref latch, 6, 0.3f + RecompPsvr2Triggers.TickSeconds + 0.01f);
            Check("model: semi-automatic pull", e1.mode == 2 && e1.b == 6 && e1.a == 4 && e1.c == 6 && e2.mode == 0 && e3.mode == 0 && e4.mode == 3 && e5.Equals(e1),
                $"ready [{e1}]; past the break [{e2}]; easing off, above the reset [{e3}]; at the reset [{e4}]; after it [{e5}]");
            latch = default;
            var blocked = semi; blocked.blocked = true;
            var dead = semi; dead.live = false;
            var da = semi; da.doubleAction = true;
            var eb = RecompPsvr2Triggers.Choose(blocked, 0.1f, ref latch, 8, 0f);
            var ed = RecompPsvr2Triggers.Choose(dead, 0.9f, ref latch, 8, 0f);
            bool deadLatched = latch.broke;
            var eda = RecompPsvr2Triggers.Choose(da, 0.1f, ref latch, 8, 0f);
            var none = RecompPsvr2Triggers.Choose(default, 0.9f, ref latch, 8, 0f);
            Check("model: blocked, uncocked, double action, no firearm", eb.mode == 1 && eb.b == 8 && ed.mode == 0 && !deadLatched && eda.mode == 5 && eda.b == 6 && eda.d == 8 && none.mode == 0,
                $"blocked [{eb}]; uncocked [{ed}]; double action [{eda}]; empty hand [{none}]");
            latch = default;
            var auto = semi; auto.automatic = true;
            RecompPsvr2Triggers.Choose(auto, 0.8f, ref latch, 5, 1f);
            latch.lastShot = 1.0f; latch.shotInterval = 0.1f;   // 600 rounds a minute
            var ea = RecompPsvr2Triggers.Choose(auto, 0.8f, ref latch, 5, 1.05f);
            var eaLater = RecompPsvr2Triggers.Choose(auto, 0.8f, ref latch, 5, 1.6f);
            Check("model: automatic fire buzzes at the rate of fire, and stops with it", ea.mode == 3 && ea.c == 10 && ea.b == 5 && eaLater.mode == 0, $"firing [{ea}]; held after the last shot [{eaLater}]");

            // ---- firearms in the scene
            var guns = FindObjectsByType<FirearmBase>(FindObjectsInactive.Include, FindObjectsSortMode.None);
            int read = 0, odd = 0;
            string sample = "";
            foreach (var f in guns)
            {
                if (!RecompPsvr2Triggers.Read(f, out var g)) continue;
                read++;
                if (!(g.breakRaw > g.resetRaw) || g.breakRaw <= 0f || g.breakRaw > 1f) odd++;
                if (read <= 14) sample += $"{f.GetType().Name} '{f.name}' break {g.breakRaw:F2} (position {RecompPsvr2Triggers.BreakZone(g.breakRaw)}) reset {g.resetRaw:F2}{(g.doubleAction ? " DA" : "")}{(g.blocked ? " blocked" : "")}{(g.live ? "" : " uncocked")}; ";
            }
            if (guns.Length == 0) Log("firearms: GAP (no firearm in this scene)");
            else Check("firearms: break and reset read from the game's data", read > 0 && odd == 0, $"{read} of {guns.Length} read, {odd} with a reset at or past the break: {sample}");

            // ---- driver (stand-in)
            var s = RecompSettings.Current;
            bool t0On = s.psvr2Triggers, r0On = s.psvr2Rumble;
            float t0Strength = s.psvr2TriggerStrength, r0Strength = s.psvr2RumbleStrength;
            s.psvr2Triggers = true; s.psvr2Rumble = true; s.psvr2TriggerStrength = 100f; s.psvr2RumbleStrength = 100f;
            var rec = new Recorder();
            RecompPsvr2.TestBackend = rec;
            float raw = 0f;
            RecompPsvr2Triggers.Gun? rightGun = semi;
            RecompPsvr2Triggers.TestGun = h => h == Footlong.Input.XRHand.Right ? rightGun : new RecompPsvr2Triggers.Gun?(default(RecompPsvr2Triggers.Gun));
            RecompPsvr2Triggers.TestRaw = h => h == Footlong.Input.XRHand.Right ? raw : 0f;
            RecompPsvr2.Restart();
            yield return Wait(1.5f);
            Check("driver: connected", RecompPsvr2.Available, RecompPsvr2.Status);
            bool anyMenu = false, tab = false;
            foreach (var p in RecompPage.Pages) { if (p.Key == RecompPage.Key) anyMenu = true; if (p.Key == RecompPage.Psvr2Key) tab = true; }
            if (!anyMenu) Log("driver: tab: GAP (no settings menu in this scene)");
            else
            {
                RecompPage.Page page = null;
                foreach (var p in RecompPage.Pages) if (p.Key == RecompPage.Psvr2Key) page = p;
                string rows = "";
                if (page != null) foreach (var kv in page.Rows) rows += kv.Key + "; ";
                bool order = page != null && page.Rows.Count == RecompPage.Psvr2RowOrder.Length;
                if (order) for (int i = 0; i < page.Rows.Count; i++) if (page.Rows[i].Key != RecompPage.Psvr2RowOrder[i] || page.Rows[i].Value == null) order = false;
                Check("driver: the experimental tab appears in the open menu with its four rows", tab && order, $"'{RecompPage.Psvr2Title}': {rows}");
                string opened = "not tried";
                if (page != null && vendOS != null && conf != null)
                {
                    try { vendOS.NavigateAppState(conf, new ConfiguRApp.SettingsAppState(RecompPage.Psvr2Key)); opened = "opened"; }
                    catch (Exception ex) { opened = "threw " + ex.Message; }
                }
                yield return null;
                yield return null;
                int shown = 0;
                if (page != null) foreach (var kv in page.Rows) if (kv.Value != null && kv.Value.gameObject.activeInHierarchy) shown++;
                Check("driver: the tab opens and shows its rows", opened == "opened" && page != null && shown == page.Rows.Count, $"{opened}; {shown} rows visible");
            }
            yield return Wait(0.6f);
            string ready = rec.Last(1), leftReady = rec.Last(0);
            Check("driver: ready firearm in the right hand", ready == "2/4/6/8/0" && leftReady == "0/0/0/0/0", $"right {ready} (weapon 4-6 strength 8), left {leftReady}");
            s.psvr2TriggerStrength = 50f;
            RecompSettings.NotifyChanged(saveNow: false);
            yield return Wait(0.6f);
            Check("driver: strength follows the setting", rec.Last(1) == "2/4/6/4/0", $"at 50%: {rec.Last(1)}");
            raw = 0.9f;
            yield return Wait(0.6f);
            string broke = rec.Last(1);
            raw = 0f;
            yield return Wait(0.6f);
            string again = rec.Last(1);
            bool ticked;
            lock (rec.gate) ticked = rec.log.Contains("R:3/0/4/80/0");
            Check("driver: break, reset tick, ready again", broke == "0/0/0/0/0" && ticked && again == "2/4/6/4/0", $"past the break {broke}; tick sent {ticked}; released {again}");

            // ---- loading (strength 50%: 4). The pistol as psvr2_log.txt showed the G17: break 0.91 (position 8), reset 0.19
            var pistol = new RecompPsvr2Triggers.Gun { held = true, live = true, breakRaw = 0.91f, resetRaw = 0.19f, magazine = 1 };
            rightGun = pistol;
            yield return Wait(0.6f);
            string pistolEmpty = rec.Applied(1);
            rec.Drop(1);
            var pistolLoaded = pistol; pistolLoaded.magazine = 2; pistolLoaded.loaded = true;   // magazine in, a round chambered
            rightGun = pistolLoaded;
            yield return Wait(0.6f);
            Check("loading: pistol, magazine in and a round chambered: the wall is back on the trigger", pistolEmpty == "2/6/8/4/0" && rec.Applied(1) == "2/6/8/4/0",
                $"without a magazine {pistolEmpty}; lost on the controller while loading, then {rec.Applied(1)} (weapon 6-8 strength 4 wanted); sent again {rec.againCalls[1]} time(s)");

            // the derringer as the log showed it: double action, break 0.90, reset 0.10; the breech closed on its cartridges
            var derringer = new RecompPsvr2Triggers.Gun { held = true, live = true, doubleAction = true, breakRaw = 0.9f, resetRaw = 0.1f, actionOpen = true };
            rightGun = derringer;
            yield return Wait(0.6f);
            string derringerOpen = rec.Applied(1);
            rec.Drop(1);
            var derringerClosed = derringer; derringerClosed.actionOpen = false; derringerClosed.loaded = true;
            rightGun = derringerClosed;
            yield return Wait(0.6f);
            Check("loading: derringer, breech closed and loaded: the double-action pull is back on the trigger", derringerOpen == "5/1/8/1/4" && rec.Applied(1) == "5/1/8/1/4",
                $"breech open {derringerOpen}; lost on the controller while closing it, then {rec.Applied(1)} (slope 1-8 strength 1-4 wanted)");

            // not sent again while the finger is in the wall (sending it again there would reset the wall's break)
            rightGun = pistolLoaded;
            raw = 0.65f;
            yield return Wait(0.6f);
            int againBefore = rec.againCalls[1];
            rec.Drop(1);
            var pistolFired = pistolLoaded; pistolFired.loaded = false;
            rightGun = pistolFired;
            yield return Wait(0.6f);
            string inWall = rec.Applied(1);
            int againInWall = rec.againCalls[1] - againBefore;
            raw = 0f;
            yield return Wait(0.5f);
            Check("loading: not sent again inside the wall, sent once the trigger is back", inWall == "0/0/0/0/0" && againInWall == 0 && rec.Applied(1) == "2/6/8/4/0",
                $"trigger at 0.65 (wall 0.6-0.8): {inWall}, sent again {againInWall} time(s); released: {rec.Applied(1)}");

            // held unchanged: sent again every few seconds
            rightGun = pistolLoaded;
            yield return Wait(0.6f);
            rec.Drop(1);
            yield return Wait(RecompPsvr2Triggers.AgainEvery + 0.7f);
            Check("loading: an unchanged firearm in the hand gets its effect again within a few seconds", rec.Applied(1) == "2/6/8/4/0",
                $"lost on the controller with nothing changing in the game, then {rec.Applied(1)} after {RecompPsvr2Triggers.AgainEvery + 0.7f:F1} s");
            rightGun = semi;
            yield return Wait(0.3f);

            int on0 = rec.rumbleOn;
            RecompPsvr2Triggers.TestShots++;
            yield return Wait(0.05f);
            int during = RecompPsvr2.WantedRumbleHz;
            yield return Wait(0.8f);
            Check("driver: a shot pulses the headset motor", during == 20 && rec.rumbleOn == on0 + 1 && rec.rumble == 0, $"wanted {during} Hz during the pulse; motor switched on {rec.rumbleOn - on0} time(s); now {rec.rumble}");
            on0 = rec.rumbleOn;
            RecompPsvr2Triggers.TestDamage(10f);
            yield return Wait(0.05f);
            during = RecompPsvr2.WantedRumbleHz;
            yield return Wait(1f);
            Check("driver: a hit pulses the headset motor", during == 12 && rec.rumbleOn == on0 + 1 && rec.rumble == 0, $"wanted {during} Hz; switched on {rec.rumbleOn - on0} time(s); now {rec.rumble}");

            s.psvr2Rumble = false;
            RecompSettings.NotifyChanged(saveNow: false);
            on0 = rec.rumbleOn;
            RecompPsvr2Triggers.TestShots++;
            yield return Wait(0.6f);
            Check("driver: Headset Vibration off", rec.rumbleOn == on0, $"switched on {rec.rumbleOn - on0} time(s)");
            s.psvr2Triggers = false;
            RecompSettings.NotifyChanged(saveNow: false);
            yield return Wait(0.6f);
            Check("driver: Adaptive Triggers off", rec.Last(1) == "0/0/0/0/0" && rec.Last(0) == "0/0/0/0/0", $"right {rec.Last(1)}, left {rec.Last(0)}");

            // back as found
            RecompPsvr2Triggers.TestGun = null;
            RecompPsvr2Triggers.TestRaw = null;
            RecompPsvr2.TestBackend = null;
            RecompPsvr2.Restart();
            yield return Wait(0.5f);
            Check("driver: released on closing", rec.closed >= 1, $"closed {rec.closed} time(s)");
            s.psvr2Triggers = t0On; s.psvr2Rumble = r0On; s.psvr2TriggerStrength = t0Strength; s.psvr2RumbleStrength = r0Strength;
            RecompSettings.NotifyChanged(saveNow: false);
            Log($"{passed} passed, {failed} failed");
        }
    }
}
