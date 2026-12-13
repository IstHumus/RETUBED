// The Saves page of RETUBED.exe's window (Retubed.cs shows it in place of its other pages). It shows the three save
// slots of this PC and of the connected Quest as cards, laid out as the game's own slot screen lays them out (two
// rows of tall rounded cards, the slot's numbers at the top and "Slot N" at the bottom), in the window's plain gray.
//   drag a save onto a slot of the other device   it is copied there (what it replaces is backed up first)
//   drag a save onto a slot of the same device    the two change places (onto an empty slot: the save moves)
//   or click a save, then a slot of the other device: the same copy
// Every change is asked about first, in a panel over the cards; replacing a NEWER save is a separate, plainer question.
//
// It changes nothing itself. recomp/headset.py does, exactly as from its menu and command line:
//   saves-json                                   what is on both sides (read only)
//   import-saves / export-saves --from-slot A --to-slot B --yes [--replace-newer] [--vault | --no-vault] --no-global
//   swap-saves --side pc|headset --a A --b B --yes
//   import-venture --from-slot A --to-slot B --yes [--replace-newer] [--vault | --no-vault]
//                                                "From Venture" (top right) changes the lower row from the Quest's
//                                                slots to the slots the Venture emulator on this PC has of the game
//                                                ("VENTURE", with its game build); the button then reads "From Quest"
//                                                and changes it back. Venture's saves are only read: they are copied
//                                                to this PC as from the Quest, one slot at a time, asked about first
//   import-saves --restore --yes / export-saves --restore --yes        the two undo buttons
// so the backups, the checks and the refusals (game running, newer save) are the tool's own.
// Everything it draws is drawn here: no picture, font or text file of the game is used or shipped.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal sealed class Slot
{
    public int Number;
    public bool Empty = true;
    public string Saved = "";
    public long SavedTime;
    public bool HasStats;
    public int Xp, Level, Certifications, WorkOrders;
    public string Playtime = "";
    public bool RunInProgress;
}

internal sealed class Side
{
    public bool Ready;              // the slots could be read
    public string Problem = "";     // why not
    public string Info = "";
    public bool GameRunning;
    public int VaultFiles;
    public Slot[] Slots = { new Slot { Number = 1 }, new Slot { Number = 2 }, new Slot { Number = 3 } };
}

internal sealed class Btn
{
    public RectangleF R;
    public string Text;
    public Action Act;
    public bool Enabled = true, Primary, Danger, On;
}

internal sealed class SavesView : Control
{
    public const float W = 860, H = 770;
    const float CardW = 200, CardH = 250, Gap = 26, RowX = (W - 3 * CardW - 2 * Gap) / 2, RowW = 3 * CardW + 2 * Gap;
    const float PcY = 100, HsY = 420;
    const int PC = 0, HS = 1;

    static readonly Color Bg = Color.FromArgb(43, 43, 43), CardFill = Color.FromArgb(54, 54, 54), Raised = Color.FromArgb(62, 62, 62);
    static readonly Color Line = Color.FromArgb(98, 98, 98), LineOver = Color.FromArgb(160, 160, 160), Bright = Color.FromArgb(236, 236, 236);
    static readonly Color Ink = Color.FromArgb(236, 236, 236), Dim = Color.FromArgb(150, 150, 150), Faint = Color.FromArgb(105, 105, 105);
    static readonly Color Amber = Color.FromArgb(240, 180, 70), Red = Color.FromArgb(235, 100, 100);
    const string Family = "Segoe UI";

    readonly string python, script, dest, adb;
    readonly Side[] sides = { new Side(), new Side() };       // this PC, and the lower row: the Quest or Venture
    readonly Side questSide, ventureSide = new Side();
    bool ventureMode;
    bool backupPc, backupHs, vault, busy, loaded, venture;
    string ventureSlots = "", ventureLooked = "";
    string busyText = "Looking for your saves and your headset...";
    int selSide = -1, selSlot = -1;
    int pressSide = -1, pressSlot = -1;     // the card the mouse button went down on
    PointF pressAt, mouse = new PointF(-1, -1);
    bool dragging;
    readonly List<Btn> buttons = new List<Btn>();
    // the panel over the cards (a question, a warning, a result)
    string overTitle;
    string[] overLines;
    bool overWarn;
    readonly List<Btn> overButtons = new List<Btn>();

    public float Zoom = 1f;         // window pixels per unit of this layout
    public Action Back;             // the Back button
    public Action Changed;          // something was read, asked or done (tests look and go on)
    public Action MidDrag;          // tests: a picture while a card is being dragged
    public bool Failed;             // the last thing asked of the tool did not happen

    public SavesView(string python, string script, string dest, string adb)
    {
        this.python = python; this.script = script; this.dest = dest; this.adb = adb;
        questSide = sides[HS];
        BackColor = Bg;
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
    }

    public bool Busy { get { return busy; } }

    public void Open()
    {
        overTitle = null;
        dragging = false;
        pressSide = -1;
        Refresh_();
    }

    // Escape: let go of a dragged card, close a question; F5: read again
    public void Key(Keys k)
    {
        if (busy) return;
        if (k == Keys.Escape)
        {
            if (dragging || pressSide >= 0) { dragging = false; pressSide = -1; Capture = false; Invalidate(); }
            else if (overTitle != null) CloseOver();
            else if (selSide >= 0) { selSide = selSlot = -1; Invalidate(); }
        }
        else if (k == Keys.F5 && overTitle == null) Refresh_();
    }

    void Tell()
    {
        if (Changed == null) return;
        try { BeginInvoke(Changed); } catch (InvalidOperationException) { }
    }

    // ------------------------------------------------------------------------------------------------ the tool
    static string Quote(string a)
    {
        if (a.Length > 0 && a.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return a;
        var sb = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in a)
        {
            if (c == '\\') { slashes++; continue; }
            if (c == '"') sb.Append('\\', slashes * 2 + 1);
            else sb.Append('\\', slashes);
            slashes = 0;
            sb.Append(c);
        }
        sb.Append('\\', slashes * 2).Append('"');
        return sb.ToString();
    }

    void Run(string what, string args, Action<int, string> done)
    {
        if (!File.Exists(python) || !File.Exists(script))
        {
            done(13, "This RETUBED folder is incomplete (" + (File.Exists(python) ? script : python) + " is missing). "
                     + "Unpack the RETUBED zip again.");
            return;
        }
        busy = true;
        busyText = what;
        Invalidate();
        var cmd = new StringBuilder("-E -s ").Append(Quote(script)).Append(' ').Append(args);
        if (dest != null) cmd.Append(" --dest ").Append(Quote(dest));
        if (adb != null) cmd.Append(" --adb ").Append(Quote(adb));
        var psi = new ProcessStartInfo(python, cmd.ToString())
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true,
            RedirectStandardInput = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
            WorkingDirectory = AppDomain.CurrentDomain.BaseDirectory,
        };
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        new Thread(() =>
        {
            int code;
            string text;
            try
            {
                using (var p = Process.Start(psi))
                {
                    p.StandardInput.Close();   // it can never wait for an answer from here
                    var err = new StringBuilder();
                    p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (err) err.AppendLine(e.Data); };
                    p.BeginErrorReadLine();
                    text = p.StandardOutput.ReadToEnd();
                    p.WaitForExit();
                    code = p.ExitCode;
                    if (code != 0 && text.Trim().Length == 0) text = err.ToString();
                }
            }
            catch (Exception e)
            {
                code = 13;
                text = "The save tool could not be started: " + e.Message;
            }
            try { BeginInvoke((Action)(() => { busy = false; done(code, text); Invalidate(); Tell(); })); }
            catch (InvalidOperationException) { }   // the window was closed meanwhile
        }) { IsBackground = true }.Start();
    }

    static T Get<T>(IDictionary d, string key, T fallback)
    {
        if (d == null || !d.Contains(key) || d[key] == null) return fallback;
        try { return (T)Convert.ChangeType(d[key], typeof(T)); } catch (Exception) { return fallback; }
    }

    static void ReadSlots(Side side, IDictionary d)
    {
        var list = d != null && d.Contains("slots") ? d["slots"] as IEnumerable : null;
        side.Slots = new[] { new Slot { Number = 1 }, new Slot { Number = 2 }, new Slot { Number = 3 } };
        if (list == null) return;
        foreach (object o in list)
        {
            var s = o as IDictionary;
            int n = Get(s, "slot", 0);
            if (n < 1 || n > 3) continue;
            Slot slot = side.Slots[n - 1];
            slot.Empty = Get(s, "empty", true);
            slot.Saved = Get(s, "saved", "");
            slot.SavedTime = Get(s, "saved_time", 0L);
            var st = s.Contains("stats") ? s["stats"] as IDictionary : null;
            slot.HasStats = st != null;
            slot.Xp = Get(st, "xp", 0);
            slot.Level = Get(st, "level", 1);
            slot.Certifications = Get(st, "certifications", 0);
            slot.WorkOrders = Get(st, "work_orders", 0);
            slot.Playtime = Get(st, "playtime", "");
            slot.RunInProgress = Get(st, "run_in_progress", false);
        }
        side.VaultFiles = Get(d, "vault_files", 0);
    }

    void Refresh_()
    {
        selSide = selSlot = -1;
        Run(loaded ? "Reading the slots again..." : "Looking for your saves and your headset...", "saves-json", (code, text) =>
        {
            loaded = true;
            IDictionary doc = null;
            try { doc = new JavaScriptSerializer().DeserializeObject(text.Trim()) as IDictionary; } catch (Exception) { }
            if (code != 0 || doc == null)
            {
                sides[PC].Ready = questSide.Ready = ventureSide.Ready = false;
                sides[PC].Problem = questSide.Problem = ventureSide.Problem = "The slots could not be read.";
                Failed = true;
                Over("Something went wrong", Tail(text, 8), true, new Btn { Text = "Close", Act = CloseOver, Primary = true });
                return;
            }
            var pc = doc["pc"] as IDictionary;
            sides[PC].Ready = true;
            sides[PC].Info = Shorten(Get(pc, "dest", ""), 62);
            sides[PC].GameRunning = pc != null && pc.Contains("game_running") && pc["game_running"] != null;
            ReadSlots(sides[PC], pc);
            var hs = doc["headset"] as IDictionary;
            questSide.Ready = Get(hs, "connected", false) && Get(hs, "installed", false);
            questSide.GameRunning = Get(hs, "game_running", false);
            if (!Get(hs, "connected", false))
            {
                questSide.Problem = Get(hs, "message", "No headset found.");
                questSide.Info = "not connected";
                ReadSlots(questSide, null);
            }
            else if (!Get(hs, "installed", false))
            {
                questSide.Problem = "The game is not installed on this headset.";
                questSide.Info = Get(hs, "model", "headset");
                ReadSlots(questSide, null);
            }
            else
            {
                questSide.Info = Get(hs, "model", "headset") + ", game build " + Get(hs, "build", "?")
                                 + (Get(hs, "supported", false) ? "" : " (not the build RETUBED supports)");
                ReadSlots(questSide, hs);
            }
            var b = doc.Contains("backups") ? doc["backups"] as IDictionary : null;
            backupPc = Get(b, "pc", false);
            backupHs = Get(b, "headset", false);
            var v = doc.Contains("venture") ? doc["venture"] as IDictionary : null;
            venture = Get(v, "found", false);
            var looked = new List<string>();
            var vl = v != null && v.Contains("looked") ? v["looked"] as IEnumerable : null;
            if (vl != null) foreach (object o in vl) looked.Add(o.ToString());
            ventureLooked = looked.Count > 0 ? looked[0] : "";
            var names = new List<string>();
            var vs = v != null && v.Contains("slots") ? v["slots"] as IEnumerable : null;
            if (vs != null) foreach (object o in vs) names.Add("slot " + o);
            ventureSlots = string.Join(", ", names.ToArray());
            ventureSide.Ready = venture;
            ventureSide.Problem = "Venture has no saves of the game.";
            string vb = Get(v, "build", "");
            ventureSide.Info = "the emulator on this PC" + (vb.Length > 0 ? ", game build " + vb : "");
            var cards = new Hashtable();
            if (v != null && v.Contains("cards")) cards["slots"] = v["cards"];
            ReadSlots(ventureSide, cards);
            if (!venture) ventureMode = false;
            sides[HS] = ventureMode ? ventureSide : questSide;
        });
    }

    static string[] Tail(string text, int n)
    {
        var lines = new List<string>();
        foreach (string ln in (text ?? "").Replace("\r", "").Split('\n')) if (ln.Trim().Length > 0) lines.Add(ln.Trim());
        if (lines.Count > n) lines.RemoveRange(0, lines.Count - n);
        return lines.ToArray();
    }

    static string Shorten(string s, int n)
    {
        return s.Length <= n ? s : s.Substring(0, 12) + "..." + s.Substring(s.Length - (n - 15));
    }

    // ------------------------------------------------------------------------------------------------ what is asked
    string SideName(int side) { return side == PC ? "this PC" : ventureMode ? "Venture" : "the headset"; }

    void Over(string title, string[] lines, bool warn, params Btn[] bs)
    {
        overTitle = title; overLines = lines; overWarn = warn;
        overButtons.Clear();
        overButtons.AddRange(bs);
        Invalidate();
        Tell();
    }

    void CloseOver() { overTitle = null; Invalidate(); Tell(); }

    void Done(string[] lines)
    {
        Failed = false;
        Over("Done", lines, false, new Btn { Text = "OK", Act = () => { overTitle = null; Refresh_(); }, Primary = true });
    }

    void NotDone(string title, string text)
    {
        Failed = true;
        Over(title, Tail(text, 6), true, new Btn { Text = "OK", Act = () => { overTitle = null; Refresh_(); }, Primary = true });
    }

    // a save onto a slot of the other device: copy
    void Ask(int fromSide, int fromSlot, int toSide, int toSlot)
    {
        Slot from = sides[fromSide].Slots[fromSlot], to = sides[toSide].Slots[toSlot];
        bool newer = !to.Empty && to.SavedTime > from.SavedTime + 2;
        string what = "Slot " + from.Number + " on " + SideName(fromSide) + "   >   Slot " + to.Number + " on " + SideName(toSide);
        Action go = () => Copy(fromSide, from.Number, toSide, to.Number, newer);
        if (newer)
            Over("The save you would replace is NEWER", new[]
            {
                what, "",
                "On " + SideName(toSide) + " now:  saved " + to.Saved,
                "The one you are copying:  saved " + from.Saved, "",
                "Going ahead replaces the newer progress with the older one.",
                "(The newer one is kept in a backup on this PC first.)",
            }, true,
            new Btn { Text = "Keep the newer save", Act = CloseOver, Primary = true },
            new Btn { Text = "Replace it with the older one", Act = go, Danger = true });
        else
            Over(to.Empty ? "Copy this save?" : "Overwrite this save?", new[]
            {
                what, "",
                "Saved " + from.Saved,
                to.Empty ? "That slot is empty now." : "It replaces the save from " + to.Saved + ", which is backed up first.",
                vault ? "The Vault (saved items, loadouts, and scenes) is copied too." : "",
            }, false,
            new Btn { Text = to.Empty ? "Copy" : "Overwrite", Act = go, Primary = true }, new Btn { Text = "Cancel", Act = CloseOver });
    }

    void Copy(int fromSide, int from, int toSide, int to, bool replaceNewer)
    {
        overTitle = null;
        string args = (ventureMode ? "import-venture" : toSide == PC ? "import-saves" : "export-saves") + " --from-slot " + from + " --to-slot " + to
                      + " --yes " + (ventureMode ? "" : "--no-global ") + (vault ? "--vault" : "--no-vault") + (replaceNewer ? " --replace-newer" : "");
        Run("Copying slot " + from + " to " + SideName(toSide) + "...", args, (code, text) =>
        {
            if (code == 0)
                Done(new[]
                {
                    "Slot " + from + " from " + SideName(fromSide) + " is now in slot " + to + " on " + SideName(toSide) + ".",
                    "What was there before is kept in a backup on this PC.",
                    toSide == HS ? "Put the headset on, start the game, and choose Slot " + to + "."
                                 : "Start the game and choose Slot " + to + ".",
                });
            else if (code == 10 && text.Contains("NEWER") && !replaceNewer)
            {
                // the tool found something newer that the cards do not show (Vault items of the same name)
                var lines = new List<string>();
                foreach (string ln in Tail(text, 40)) if (ln.Contains("NEWER") || ln.StartsWith("on ") || ln.StartsWith("from ") || ln.StartsWith("Going")) lines.Add(ln);
                Over("Something you would replace is NEWER", lines.ToArray(), true,
                     new Btn { Text = "Keep the newer", Act = () => { overTitle = null; Refresh_(); }, Primary = true },
                     new Btn { Text = "Replace with the older", Act = () => Copy(fromSide, from, toSide, to, true), Danger = true });
            }
            else NotDone("Nothing was copied", text);
        });
    }

    // a save onto another slot of the same device: the two change places
    void AskSwap(int side, int a, int b)
    {
        Slot from = sides[side].Slots[a], to = sides[side].Slots[b];
        Action go = () => Swap(side, from.Number, to.Number, to.Empty);
        if (to.Empty)
            Over("Move this save?", new[]
            {
                "Slot " + from.Number + "   >   Slot " + to.Number + "   on " + SideName(side), "",
                "Saved " + from.Saved,
                "Slot " + to.Number + " is empty: the save moves there, and slot " + from.Number + " becomes empty.",
            }, false,
            new Btn { Text = "Move", Act = go, Primary = true }, new Btn { Text = "Cancel", Act = CloseOver });
        else
            Over("Swap these two saves?", new[]
            {
                "Slot " + from.Number + "   <>   Slot " + to.Number + "   on " + SideName(side), "",
                "Slot " + from.Number + ":  saved " + from.Saved,
                "Slot " + to.Number + ":  saved " + to.Saved,
                "They change places. Nothing is overwritten, and both are backed up first.",
            }, false,
            new Btn { Text = "Swap", Act = go, Primary = true }, new Btn { Text = "Cancel", Act = CloseOver });
    }

    void Swap(int side, int a, int b, bool move)
    {
        overTitle = null;
        Run((move ? "Moving slot " + a + " to slot " + b : "Swapping slot " + a + " and slot " + b) + " on " + SideName(side) + "...",
            "swap-saves --side " + (side == PC ? "pc" : "headset") + " --a " + a + " --b " + b + " --yes", (code, text) =>
        {
            if (code == 0)
                Done(new[]
                {
                    move ? "The save from slot " + a + " is now in slot " + b + " on " + SideName(side) + "."
                         : "Slot " + a + " and slot " + b + " on " + SideName(side) + " have changed places.",
                    "How they were before is kept in a backup on this PC.",
                });
            else NotDone("Nothing was changed", text);
        });
    }

    // "From Venture" / "From Quest": which device the lower row shows
    void ToggleVenture()
    {
        if (!ventureMode && !venture)
        {
            Over("No Venture saves found", new[]
            {
                "Venture is the Quest emulator for PC. If you play the game in it on this PC, its saves can be brought over here.",
                "",
                "RETUBED looked in " + ventureLooked + " and found no saves of the game.",
                "Play the game in Venture once, then press Refresh.",
            }, false, new Btn { Text = "OK", Act = CloseOver, Primary = true });
            return;
        }
        ventureMode = !ventureMode;
        sides[HS] = ventureMode ? ventureSide : questSide;
        selSide = selSlot = -1;
        Invalidate();
        Tell();
    }

    void Undo(int side)
    {
        string where = SideName(side);
        Over("Put back the saves from before?", new[]
        {
            "This puts back on " + where + " what the last change there replaced or moved.",
            "What is there now is kept in a backup first.",
        }, false,
        new Btn { Text = "Put back", Primary = true, Act = () =>
        {
            overTitle = null;
            Run("Putting the saves back on " + where + "...", (side == PC ? "import-saves" : "export-saves") + " --restore --yes", (code, text) =>
            {
                if (code == 0) Done(Tail(text, 2)); else NotDone("Nothing was changed", text);
            });
        } },
        new Btn { Text = "Cancel", Act = CloseOver });
    }

    // ------------------------------------------------------------------------------------------------ the mouse
    RectangleF Card(int side, int i) { return new RectangleF(RowX + i * (CardW + Gap), side == PC ? PcY : HsY, CardW, CardH); }

    bool CardAt(PointF p, out int side, out int slot)
    {
        for (side = 0; side < 2; side++)
            for (slot = 0; slot < 3; slot++)
                if (Card(side, slot).Contains(p)) return true;
        side = slot = -1;
        return false;
    }

    // a card can be picked up, or clicked to select it: its side is read and it holds a save
    bool Holds(int side, int slot) { return side >= 0 && sides[side].Ready && !sides[side].Slots[slot].Empty; }

    PointF Logical(MouseEventArgs e) { return new PointF(e.X / Zoom, e.Y / Zoom); }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        base.OnMouseDown(e);
        if (e.Button == MouseButtons.Left) Down(Logical(e));
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        Move_(Logical(e));
    }

    protected override void OnMouseUp(MouseEventArgs e)
    {
        base.OnMouseUp(e);
        if (e.Button == MouseButtons.Left) Up(Logical(e));
    }

    protected override void OnMouseLeave(EventArgs e)
    {
        base.OnMouseLeave(e);
        if (!dragging) { mouse = new PointF(-1, -1); Invalidate(); }
    }

    void Down(PointF p)
    {
        mouse = p;
        pressSide = pressSlot = -1;
        dragging = false;
        if (busy || overTitle != null) return;
        int side, slot;
        if (CardAt(p, out side, out slot) && Holds(side, slot)) { pressSide = side; pressSlot = slot; pressAt = p; }
    }

    void Move_(PointF p)
    {
        mouse = p;
        if (pressSide >= 0 && !dragging && (Math.Abs(p.X - pressAt.X) > 6 || Math.Abs(p.Y - pressAt.Y) > 6))
        {
            dragging = true;
            selSide = selSlot = -1;
        }
        Invalidate();
    }

    void Up(PointF p)
    {
        mouse = p;
        if (dragging)
        {
            int fromSide = pressSide, fromSlot = pressSlot, side, slot;
            dragging = false;
            pressSide = pressSlot = -1;
            if (CardAt(p, out side, out slot) && sides[side].Ready && !(side == fromSide && slot == fromSlot) && !busy
                && !(ventureMode && side == HS))
            {
                if (side == fromSide) AskSwap(side, fromSlot, slot);
                else Ask(fromSide, fromSlot, side, slot);
            }
            Invalidate();
            return;
        }
        pressSide = pressSlot = -1;
        Click_(p);
    }

    bool CanTarget(int side) { return selSide >= 0 && side != selSide && sides[side].Ready && !(ventureMode && side == HS); }

    void Click_(PointF p)
    {
        if (busy) return;
        if (overTitle != null)
        {
            foreach (Btn b in overButtons) if (b.R.Contains(p)) { b.Act(); return; }
            return;
        }
        foreach (Btn b in buttons) if (b.Enabled && b.R.Contains(p)) { b.Act(); Invalidate(); return; }
        int side, i;
        if (CardAt(p, out side, out i) && sides[side].Ready)
        {
            if (CanTarget(side)) { Ask(selSide, selSlot, side, i); return; }
            if (side == selSide && i == selSlot) { selSide = selSlot = -1; }
            else if (!sides[side].Slots[i].Empty) { selSide = side; selSlot = i; }
            Invalidate();
            return;
        }
        selSide = selSlot = -1;
        Invalidate();
    }

    // tests: what a person would do with the mouse or a key, done by itself. False: not now (busy, or nothing to press).
    //   drag=pc,1,hs,3   click=pc,2   ok (the panel's first button)   cancel (its last)   undo=pc|hs   vault   refresh   back
    public bool Auto(string t)
    {
        if (busy || !loaded) return false;
        if (t == "ok" || t == "cancel")
        {
            if (overTitle == null || overButtons.Count == 0) return false;
            overButtons[t == "ok" ? 0 : overButtons.Count - 1].Act();
            Invalidate();
            return true;
        }
        if (overTitle != null) return false;
        if (t == "back") { if (Back != null) Back(); return true; }
        if (t == "refresh") { Refresh_(); return true; }
        if (t == "vault") { vault = !vault; Invalidate(); Tell(); return true; }
        if (t == "venture") { ToggleVenture(); return true; }
        if (t == "undo=pc" || t == "undo=hs") { Undo(t == "undo=pc" ? PC : HS); return true; }
        string[] w = t.Substring(t.IndexOf('=') + 1).Split(',');
        if (t.StartsWith("click=") && w.Length == 2)
        {
            PointF c = Middle(Card(w[0] == "pc" ? PC : HS, int.Parse(w[1]) - 1));
            Down(c);
            Up(c);
            Tell();
            return true;
        }
        if (t.StartsWith("drag=") && w.Length == 4)
        {
            PointF a = Middle(Card(w[0] == "pc" ? PC : HS, int.Parse(w[1]) - 1)), b = Middle(Card(w[2] == "pc" ? PC : HS, int.Parse(w[3]) - 1));
            Down(a);
            Move_(new PointF(a.X + 12, a.Y + 12));
            Move_(new PointF(b.X + 20, b.Y - 30));
            if (MidDrag != null) MidDrag();
            Up(new PointF(b.X + 20, b.Y - 30));
            if (overTitle == null) Tell();       // nothing came of it: go on all the same
            return true;
        }
        return false;
    }

    static PointF Middle(RectangleF r) { return new PointF(r.X + r.Width / 2, r.Y + r.Height / 2); }

    // ------------------------------------------------------------------------------------------------ drawing
    static GraphicsPath Round(RectangleF r, float rad)
    {
        var p = new GraphicsPath();
        float d = rad * 2;
        p.AddArc(r.X, r.Y, d, d, 180, 90);
        p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
        p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        p.CloseFigure();
        return p;
    }

    static void Text_(Graphics g, string s, float size, FontStyle style, Color c, RectangleF r, StringAlignment h = StringAlignment.Center,
                      StringAlignment v = StringAlignment.Center)
    {
        using (var f = new Font(Family, size, style, GraphicsUnit.Pixel))
        using (var b = new SolidBrush(c))
        using (var sf = new StringFormat { Alignment = h, LineAlignment = v, Trimming = StringTrimming.EllipsisCharacter })
            g.DrawString(s, f, b, r, sf);
    }

    // what letting go of the dragged card here would do, or null
    string DropWord(int side, int i)
    {
        if (!dragging || !sides[side].Ready || (side == pressSide && i == pressSlot)) return null;
        bool empty = sides[side].Slots[i].Empty;
        if (side == pressSide) return empty ? "move here" : "swap";
        return empty ? "copy here" : "overwrite";
    }

    void DrawCard(Graphics g, int side, int i)
    {
        RectangleF r = Card(side, i);
        Slot s = sides[side].Slots[i];
        bool ready = sides[side].Ready, over = r.Contains(mouse) && overTitle == null && !busy && ready;
        bool selected = side == selSide && i == selSlot, target = CanTarget(side);
        bool lifted = dragging && side == pressSide && i == pressSlot;
        string drop = over ? DropWord(side, i) : null;
        Color edge = !ready ? Color.FromArgb(70, 70, 70) : drop != null || selected ? Bright
                   : over && (target || !s.Empty) && !dragging ? LineOver : Line;
        float width = drop != null ? 3f : selected ? 2.6f : 1.6f;
        using (GraphicsPath path = Round(r, 22))
        {
            using (var fill = new SolidBrush(!ready ? Color.FromArgb(47, 47, 47) : drop != null ? Raised : CardFill)) g.FillPath(fill, path);
            using (var pen = new Pen(edge, width)) g.DrawPath(pen, path);
        }
        Color ink = !ready ? Faint : lifted ? Faint : Ink;
        var top = new RectangleF(r.X + 10, r.Y + 34, r.Width - 20, 110);
        if (!ready) Text_(g, "-", 15, FontStyle.Bold, ink, top);
        else if (s.Empty) Text_(g, "New game", 13, FontStyle.Bold, Dim, new RectangleF(r.X, r.Y + 74, r.Width, 24));
        else
        {
            string stats = s.HasStats
                ? "XP: " + s.Xp.ToString("N0") + "\nLevel: " + s.Level + "\nCertifications: " + s.Certifications
                  + "\nWork Orders: " + s.WorkOrders + "\nPlaytime: " + s.Playtime
                : "New game";
            Text_(g, stats, 13, FontStyle.Bold, ink, top);
            if (s.RunInProgress) Text_(g, "Facility Run in Progress", 11.5f, FontStyle.Bold, ink, new RectangleF(r.X, r.Y + 146, r.Width, 18));
            Text_(g, "saved " + s.Saved, 11, FontStyle.Regular, lifted ? Faint : Dim, new RectangleF(r.X, r.Y + 166, r.Width, 18));
        }
        if (drop != null) Text_(g, drop, 12, FontStyle.Bold, Bright, new RectangleF(r.X, r.Y + 12, r.Width, 18));
        else if (target && ready && over) Text_(g, s.Empty ? "copy here" : "overwrite", 12, FontStyle.Bold, Bright, new RectangleF(r.X, r.Y + 12, r.Width, 18));
        Text_(g, "Slot " + (i + 1), 27, FontStyle.Bold, ink, new RectangleF(r.X, r.Bottom - 62, r.Width, 40));
    }

    void DrawButton(Graphics g, Btn b)
    {
        bool over = b.Enabled && b.R.Contains(mouse) && !busy && !dragging;
        Color fill = b.Primary ? (over ? Color.White : Color.FromArgb(228, 228, 228)) : over ? Color.FromArgb(76, 76, 76) : Raised;
        Color edge = !b.Enabled ? Color.FromArgb(72, 72, 72) : b.Danger ? Red : b.On ? Bright : b.Primary ? fill : Line;
        Color ink = !b.Enabled ? Faint : b.Primary ? Color.FromArgb(30, 30, 30) : b.Danger ? Red : Ink;
        using (GraphicsPath path = Round(b.R, 6))
        {
            using (var brush = new SolidBrush(b.Enabled ? fill : Color.FromArgb(50, 50, 50))) g.FillPath(brush, path);
            using (var pen = new Pen(edge, 1.4f)) g.DrawPath(pen, path);
        }
        Text_(g, b.Text, 13, FontStyle.Bold, ink, b.R);
    }

    void RowTitle(Graphics g, int side, float y, string title)
    {
        Text_(g, title, 17, FontStyle.Bold, Ink, new RectangleF(RowX, y, 300, 24), StringAlignment.Near);
        Text_(g, sides[side].Info, 11.5f, FontStyle.Regular, Dim, new RectangleF(RowX + 200, y + 3, RowW - 200, 20), StringAlignment.Far);
    }

    void Draw(Graphics g)
    {
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        g.ScaleTransform(Zoom, Zoom);
        g.Clear(Bg);
        Text_(g, "Saves", 26, FontStyle.Bold, Ink, new RectangleF(RowX - 2, 16, 300, 36), StringAlignment.Near);
        RowTitle(g, PC, PcY - 32, "THIS PC");
        RowTitle(g, HS, HsY - 32, ventureMode ? "VENTURE" : "QUEST");
        for (int side = 0; side < 2; side++) for (int i = 0; i < 3; i++) DrawCard(g, side, i);

        // between the rows: what to do next, or what stands in the way
        string hint, warn = null;
        if (!loaded) hint = "";
        else if (ventureMode && dragging) hint = pressSide == HS ? "Let go over a slot of this PC: the save is copied there." : "Let go over another slot of this PC: the two change places. Venture's own saves are not changed.";
        else if (ventureMode && selSide == PC) hint = "Venture's own saves are not changed: saves are copied from Venture to this PC only.";
        else if (ventureMode && selSide < 0) hint = "Drag a Venture save onto a slot of this PC to copy it there. Venture's own saves are not changed.";
        else if (dragging) hint = "Let go over a slot. On the other device the save is copied there; on the same device the two change places.";
        else if (selSide < 0) hint = "Drag a save onto a slot: on the other device to copy it there, on the same device to swap the two.";
        else hint = "Slot " + (selSlot + 1) + " on " + SideName(selSide) + " is selected: click a slot on " + SideName(1 - selSide) + " to copy it there.";
        if (loaded && !ventureMode && !sides[HS].Ready) warn = sides[HS].Problem + "  Connect the Quest with its USB cable, allow USB debugging in the headset, then Refresh.";
        else if (sides[PC].GameRunning) warn = "The game is running on this PC. Quit it before changing saves.";
        else if (sides[HS].GameRunning) warn = "The game is open on the headset. Quit it there before changing its saves.";
        var mid = new RectangleF(RowX - 80, PcY + CardH + 4, RowW + 160, HsY - 32 - (PcY + CardH + 4));
        if (warn != null && !dragging) Text_(g, warn, 12.5f, FontStyle.Bold, Amber, mid);
        else Text_(g, hint, 12.5f, FontStyle.Regular, Dim, mid);

        buttons.Clear();
        float by = HsY + CardH + 26;
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 96, 18, 96, 34), Text = "Back", Act = () => { if (Back != null) Back(); } });
        buttons.Add(new Btn { R = new RectangleF(RowX, by, 104, 34), Text = "Refresh", Act = Refresh_ });
        buttons.Add(new Btn { R = new RectangleF(RowX + 114, by, 156, 34), Text = vault ? "Vault: included" : "Vault: not copied", On = vault, Act = () => vault = !vault });
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 96 - 10 - 132, 18, 132, 34), Text = ventureMode ? "From Quest" : "From Venture", On = ventureMode, Act = ToggleVenture });
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 366, by, 166, 34), Text = "Undo last on PC", Enabled = backupPc, Act = () => Undo(PC) });
        buttons.Add(new Btn { R = new RectangleF(RowX + RowW - 190, by, 190, 34), Text = "Undo last on Quest", Enabled = backupHs && questSide.Ready && !ventureMode, Act = () => Undo(HS) });
        foreach (Btn b in buttons) DrawButton(g, b);
        Text_(g, "Whatever is replaced or moved is backed up on this PC first.", 11, FontStyle.Regular, Dim, new RectangleF(0, by + 42, W, 18));

        if (dragging && pressSide >= 0)
        {
            // the card in hand: a small tag at the pointer
            var r = new RectangleF(mouse.X - 64, mouse.Y - 26, 128, 52);
            using (GraphicsPath path = Round(r, 10))
            {
                using (var fill = new SolidBrush(Color.FromArgb(235, 72, 72, 72))) g.FillPath(fill, path);
                using (var pen = new Pen(Bright, 1.6f)) g.DrawPath(pen, path);
            }
            Text_(g, "Slot " + (pressSlot + 1), 17, FontStyle.Bold, Ink, new RectangleF(r.X, r.Y + 4, r.Width, 24));
            Text_(g, pressSide == PC ? "this PC" : ventureMode ? "Venture" : "Quest", 11, FontStyle.Regular, Dim, new RectangleF(r.X, r.Y + 28, r.Width, 16));
        }

        if (busy || overTitle != null)
            using (var veil = new SolidBrush(Color.FromArgb(busy ? 140 : 170, 30, 30, 30))) g.FillRectangle(veil, 0, 0, W, H);
        if (busy)
        {
            var r = new RectangleF(W / 2 - 230, H / 2 - 40, 460, 80);
            using (GraphicsPath path = Round(r, 10))
            {
                using (var fill = new SolidBrush(CardFill)) g.FillPath(fill, path);
                using (var pen = new Pen(Line, 1.6f)) g.DrawPath(pen, path);
            }
            Text_(g, busyText, 15, FontStyle.Bold, Ink, r);
        }
        else if (overTitle != null)
        {
            // the lines as one block that wraps: the tool's own messages can be long
            float w = 600, h;
            string body = string.Join("\n", overLines);
            using (var f = new Font(Family, 13, FontStyle.Regular, GraphicsUnit.Pixel))
                h = g.MeasureString(body, f, (int)(w - 48)).Height + 12;
            var r = new RectangleF(W / 2 - w / 2, H / 2 - (h + 140) / 2, w, h + 140);
            using (GraphicsPath path = Round(r, 12))
            {
                using (var fill = new SolidBrush(CardFill)) g.FillPath(fill, path);
                using (var pen = new Pen(overWarn ? Amber : LineOver, overWarn ? 2.2f : 1.6f)) g.DrawPath(pen, path);
            }
            Text_(g, overTitle, 21, FontStyle.Bold, overWarn ? Amber : Ink, new RectangleF(r.X + 16, r.Y + 20, r.Width - 32, 32));
            using (var f = new Font(Family, 13, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var b = new SolidBrush(Color.FromArgb(215, 215, 215)))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Near })
                g.DrawString(body, f, b, new RectangleF(r.X + 24, r.Y + 66, r.Width - 48, h), sf);
            float total = -14, bx;
            foreach (Btn b in overButtons) total += Math.Max(110, b.Text.Length * 8.2f + 40) + 14;
            bx = W / 2 - total / 2;
            foreach (Btn b in overButtons)
            {
                float wide = Math.Max(110, b.Text.Length * 8.2f + 40);
                b.R = new RectangleF(bx, r.Bottom - 56, wide, 36);
                bx += wide + 14;
                DrawButton(g, b);
            }
        }
    }

    protected override void OnPaint(PaintEventArgs e) { Draw(e.Graphics); }
}
