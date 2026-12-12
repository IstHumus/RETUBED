// RETUBED.exe: the one program of the release, and the only file a person needs to double-click. Built by
// recomp/release/build_release.py for .NET Framework 4 (part of Windows 10 and 11).
//
// The release folder: RETUBED.exe and README.txt at the top, everything else in app\ (python, converter, tools, ...).
// <app> below is that app folder (a release folder of the earlier layout, with everything at the top, still works:
// then <app> is this program's own folder). <data> is RECOMPLAUNCHER_DATA when RecompLauncher starts it, else the
// recompdata folder next to this program.
//
// Started by a person without options it opens one small window: set the game up, play, update.
//   not built yet     where the game comes from: "From my Quest", "From Venture" (the Quest emulator on this PC) or
//                     "From this PC..." (the two files), then the build with a progress bar
//   built             "Play"; and "Update to X" when an earlier look at the release page found a newer RETUBED
//   after an update   the game is built again (at once when the person has just said yes to the update)
//   Saves             the save slots of this PC and of the Quest: copy one across, swap two (SavesView.cs)
//   Options           the update setting, look for an update now, set up again
// The window shows and asks; the work is recomp/release/gui.py, run hidden with the release's own Python, one command
// per run, whose JSON lines it reads (see there). A command that is running is ended, with everything it started,
// when Stop is pressed or the window is closed (a Windows job object); a build continues the next time.
// The game is started as before (rl_play.py through pythonw.exe); the window steps aside and comes back when the
// game is closed.
//
//   RETUBED.exe                 the window
//   RETUBED.exe --setup         the window, on its set-up page (copy the game files again)
//   RETUBED.exe --update [zip]  the window, updating: from the release page, or from the given zip (a RETUBED zip
//                               dragged onto this program or into the window is the same). gui.py leaves the new
//                               release in <data>\update\staged; this program moves it into place (the app folder
//                               it replaces is set aside as app.old and this program itself renamed aside, which
//                               Windows allows while it runs; the new RETUBED.exe removes both) and starts the new
//                               RETUBED.exe.
//   RETUBED.exe --play [flags]  start the game at once, no window (a shortcut, or from inside the headset); so does
//                               any other option: [--desktop] [--hub | --range] [--no-sound] [--check] [-- <player flags>]
//   RETUBED.exe --headset [..]  the headset tool (recomp/headset.py) in a console window
//   RETUBED.exe --console       the set-up as questions in a console window (first_run.py), as in earlier releases
//   tests: --data DIR (another data folder), --auto "a;b;..." (press these by itself: quest, pick=PATH, build,
//          continue, update, play-as-is, nosaves, noupdates, options, check, back, ok, exit; saves, and on that
//          page SavesView's own: drag=pc,1,hs,3 ...), --shots DIR (a PNG of every page), --saves-dest DIR and
//          --saves-adb EXE (the Saves page works on that saves folder / with that adb)
//
// For RecompLauncher (RECOMPLAUNCHER=1, or --prepare) there is no window at all:
//   RETUBED.exe --prepare --apk=<apk> --data=<footlong.base.hdog> [--datadir <data>] [more rl_build.py options]
//       the setup step: runs <app>\python\python.exe -E -s <app>\converter\recomp\release\rl_build.py --install <app>
//       ... and passes its lines (progress / wrong-input / messages, UTF-8) through to this program's own output
//   RETUBED.exe [flags]
//       play: runs <app>\python\pythonw.exe -E -s <app>\converter\recomp\release\rl_play.py --game <data>\game ...
// The exit code is the step's or the game's. This program itself never uses the network: looking for a newer release
// and downloading it is update.py's work, through gui.py.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal sealed class Act
{
    public string Key, Text;
    public Action Do;
    public bool Primary;
    public Act(string key, string text, Action act, bool primary = false) { Key = key; Text = text; Do = act; Primary = primary; }
}

// a thin progress line: a value from 0 to 1, or (below 0) a block that moves while something of unknown length runs
internal sealed class Bar : Control
{
    public float Value = -1;
    public int Phase;
    public Color Track, Fill;

    public Bar() { SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true); }

    protected override void OnPaint(PaintEventArgs e)
    {
        using (var b = new SolidBrush(Track)) e.Graphics.FillRectangle(b, ClientRectangle);
        using (var b = new SolidBrush(Fill))
        {
            if (Value >= 0) e.Graphics.FillRectangle(b, 0, 0, (int)(Width * Math.Min(1f, Value)), Height);
            else
            {
                int w = Width / 5, x = Phase % (Width + w) - w;
                e.Graphics.FillRectangle(b, x, 0, w, Height);
            }
        }
    }
}

internal sealed class Launcher : Form
{
    // plain dark gray; the one button that matters on a page is light
    static readonly Color Bg = Color.FromArgb(43, 43, 43), Panel_ = Color.FromArgb(60, 60, 60), Edge = Color.FromArgb(98, 98, 98);
    static readonly Color Ink = Color.FromArgb(236, 236, 236), Soft = Color.FromArgb(206, 206, 206), Dim = Color.FromArgb(150, 150, 150);
    static readonly Color Accent = Color.FromArgb(228, 228, 228), AccentOver = Color.White, OnAccent = Color.FromArgb(30, 30, 30);
    const int W = 560, H = 392, LogH = 190, Left_ = 32, Wide = W - 2 * Left_;

    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
    [DllImport("user32.dll")] static extern bool FlashWindow(IntPtr hwnd, bool invert);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int cmd);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr attributes, string name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job, int infoClass, IntPtr info, uint length);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll")] static extern bool TerminateJobObject(IntPtr job, uint exitCode);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);

    [StructLayout(LayoutKind.Sequential)]
    struct BasicLimits
    {
        public long PerProcessUserTimeLimit, PerJobUserTimeLimit;
        public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize, MaximumWorkingSetSize;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass, SchedulingClass;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct ExtendedLimits
    {
        public BasicLimits Basic;
        public ulong Io1, Io2, Io3, Io4, Io5, Io6;
        public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed;
    }

    readonly string here, app, data, python, script, shots;
    readonly Queue<string> auto = new Queue<string>();
    string mode, zip;                 // what the command line asked for: "", "setup", "update"
    IDictionary st;                   // gui.py status
    readonly float scale;
    readonly Label title, sub, head, body, stat;
    readonly Bar bar;
    readonly CheckBox chkSaves, chkAsk, chkOpt;
    readonly Button[] buttons = new Button[4];
    readonly LinkLabel lnkSaves, lnkOptions, lnkDetails;
    readonly LinkLabel[] optLinks = new LinkLabel[3];
    readonly TextBox log;
    readonly Panel main;              // every page but Saves
    readonly SavesView saves;
    readonly System.Windows.Forms.Timer tick = new System.Windows.Forms.Timer { Interval = 100 };
    readonly List<Act> acts = new List<Act>();
    readonly List<string> notes = new List<string>();
    string page = "", statText = "", askArg = "";
    Process task;
    IntPtr job = IntPtr.Zero;
    bool stopping, playing, details, settingOpt, wantSaves, progressShot, canOptions;
    readonly bool automated;      // a test presses the buttons: never wait for a person
    DateTime started;
    int shotCount;
    public int ExitCode;
    public bool Restart;              // an update was put in place: the new RETUBED.exe is to be started
    public string StepsLeft { get { return string.Join(";", auto.ToArray()); } }       // tests: for the new RETUBED.exe

    public Launcher(string here, string app, string data, string mode, string zip, string autoSteps, string shots,
                    string savesDest, string savesAdb)
    {
        this.here = here; this.app = app; this.data = data; this.mode = mode; this.zip = zip; this.shots = shots;
        python = Path.Combine(app, "python", "python.exe");
        script = Path.Combine(app, "converter", "recomp", "release", "gui.py");
        if (!string.IsNullOrEmpty(autoSteps))
            foreach (string s in autoSteps.Split(';')) if (s.Trim().Length > 0) auto.Enqueue(s.Trim());
        automated = auto.Count > 0;

        Text = "RETUBED";
        BackColor = Bg;
        ForeColor = Ink;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { ShowIcon = false; }   // the exe's own icon
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.None;
        using (Graphics g = CreateGraphics()) scale = g.DpiX / 96f;
        ClientSize = new Size(S(W), S(H));
        main = new Panel { BackColor = Bg, Bounds = new Rectangle(0, 0, S(W), S(H + LogH)) };
        Controls.Add(main);
        saves = new SavesView(python, Path.Combine(app, "converter", "recomp", "headset.py"), savesDest, savesAdb) { Visible = false };
        saves.Back = LeaveSaves;
        saves.Changed = () => { if (page == "saves") { Shot("saves"); if (auto.Count > 0) AutoStep(); } };
        saves.MidDrag = () => Shot("saves_drag");
        Controls.Add(saves);
        KeyPreview = true;
        KeyDown += (s, e) => { if (page == "saves") saves.Key(e.KeyCode); };

        title = Text_("RETUBED", "Segoe UI Semibold", 20f, Ink, Left_, 20, Wide, 42);
        sub = Text_("", "Segoe UI", 9f, Dim, Left_ + 2, 62, Wide, 20);
        head = Text_("", "Segoe UI Semibold", 15f, Ink, Left_, 104, Wide, 34);
        body = Text_("", "Segoe UI", 10f, Soft, Left_ + 1, 142, Wide, 88);
        bar = new Bar { Track = Panel_, Fill = Color.FromArgb(214, 214, 214), Bounds = new Rectangle(S(Left_), S(238), S(Wide), S(6)), Visible = false };
        main.Controls.Add(bar);
        stat = Text_("", "Segoe UI", 9f, Dim, Left_ + 1, 250, Wide, 20);
        stat.AutoEllipsis = true;
        chkSaves = Check("Bring my saves over from the Quest", 212);
        chkAsk = Check("Check for updates automatically", 238);
        chkOpt = Check("Check for updates automatically", 150);
        chkOpt.CheckedChanged += (s, e) => { if (!settingOpt) SetUpdates(chkOpt.Checked); };
        for (int i = 0; i < buttons.Length; i++)
        {
            var b = new Button
            {
                FlatStyle = FlatStyle.Flat, Font = new Font("Segoe UI Semibold", 10f), Height = S(38), Top = S(290),
                Cursor = Cursors.Hand, UseVisualStyleBackColor = false, Visible = false, TabIndex = i,
            };
            int n = i;
            b.Click += (s, e) => { if (n < acts.Count && acts[n].Do != null) acts[n].Do(); };
            buttons[i] = b;
            main.Controls.Add(b);
        }
        string[] optText = { "Check for updates now", "Set up the game again", "Open the log folder" };
        Action[] optDo = { CheckNow, () => Welcome(true), OpenLogs };
        for (int i = 0; i < optLinks.Length; i++)
        {
            optLinks[i] = Link(optText[i], Left_ + 1, 186 + 26 * i, optDo[i]);
            optLinks[i].LinkColor = Soft;
        }
        lnkSaves = Link("Saves", Left_ + 1, 352, () => { if (canOptions) Saves(); });
        lnkOptions = Link("Options", Left_ + 62, 352, () => { if (canOptions && task == null && !playing) Options(); });
        lnkDetails = Link("Details", Left_ + 135, 352, ToggleDetails);
        log = new TextBox
        {
            Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, BorderStyle = BorderStyle.FixedSingle,
            BackColor = Color.FromArgb(34, 34, 34), ForeColor = Dim, Font = new Font("Consolas", 8.5f), WordWrap = false,
            Bounds = new Rectangle(S(Left_), S(H - 4), S(Wide), S(LogH - 16)), Visible = false, TabStop = false,
        };
        main.Controls.Add(log);

        tick.Tick += (s, e) => Tick();
        // files dropped anywhere on a page: every control of it takes them
        var drops = new List<Control> { this, main };
        foreach (Control c in main.Controls) drops.Add(c);
        foreach (Control c in drops)
        {
            c.AllowDrop = true;
            c.DragEnter += (s, e) => { if (e.Data.GetDataPresent(DataFormats.FileDrop) && CanDrop()) e.Effect = DragDropEffects.Copy; };
            c.DragDrop += (s, e) => Dropped(e.Data.GetData(DataFormats.FileDrop) as string[]);
        }
        FormClosing += Closing_;
        Shown += (s, e) => Start();
    }

    protected override bool ShowWithoutActivation { get { return automated; } }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        int on = 1;         // a dark title bar where Windows has one (10 from 2004, 11); elsewhere this does nothing
        try { if (DwmSetWindowAttribute(Handle, 20, ref on, 4) != 0) DwmSetWindowAttribute(Handle, 19, ref on, 4); }
        catch (Exception) { }
    }

    // ------------------------------------------------------------------------------------------------ small things
    int S(float v) { return (int)Math.Round(v * scale); }

    Label Text_(string text, string font, float size, Color color, int x, int y, int w, int h)
    {
        var l = new Label
        {
            Text = text, Font = new Font(font, size), ForeColor = color, BackColor = Bg, AutoSize = false,
            Bounds = new Rectangle(S(x), S(y), S(w), S(h)), UseMnemonic = false,
        };
        main.Controls.Add(l);
        return l;
    }

    CheckBox Check(string text, int y)
    {
        var c = new CheckBox
        {
            Text = text, Font = new Font("Segoe UI", 10f), ForeColor = Soft, BackColor = Bg, AutoSize = true,
            Location = new Point(S(Left_ + 2), S(y)), Visible = false, Cursor = Cursors.Hand, FlatStyle = FlatStyle.Flat,
        };
        c.FlatAppearance.BorderColor = Edge;
        c.FlatAppearance.CheckedBackColor = Panel_;
        c.FlatAppearance.MouseOverBackColor = Panel_;
        main.Controls.Add(c);
        return c;
    }

    LinkLabel Link(string text, int x, int y, Action act)
    {
        var l = new LinkLabel
        {
            Text = text, Font = new Font("Segoe UI", 9.5f), LinkColor = Dim, ActiveLinkColor = Ink, VisitedLinkColor = Dim,
            DisabledLinkColor = Color.FromArgb(95, 95, 95), LinkBehavior = LinkBehavior.HoverUnderline, BackColor = Bg,
            AutoSize = true, Location = new Point(S(x), S(y)), Visible = false, UseMnemonic = false,
        };
        l.LinkClicked += (s, e) => act();
        main.Controls.Add(l);
        return l;
    }

    static T Get<T>(IDictionary d, string key, T fallback)
    {
        if (d == null || !d.Contains(key) || d[key] == null) return fallback;
        try { return (T)Convert.ChangeType(d[key], typeof(T)); } catch (Exception) { return fallback; }
    }

    static IDictionary Sub(IDictionary d, string key)
    {
        return d != null && d.Contains(key) ? d[key] as IDictionary : null;
    }

    static List<string> Lines(IDictionary d, string key = "lines")
    {
        var list = new List<string>();
        var e = d != null && d.Contains(key) ? d[key] as IEnumerable : null;
        if (e != null && !(d[key] is string)) foreach (object o in e) if (o != null) list.Add(o.ToString());
        return list;
    }

    void Log(string line)
    {
        if (line == null) return;
        if (log.TextLength > 200000) log.Text = log.Text.Substring(100000);
        log.AppendText(line + "\r\n");
    }

    void Post(Action a)
    {
        try { BeginInvoke(a); } catch (InvalidOperationException) { }   // the window was closed meanwhile
    }

    // ------------------------------------------------------------------------------------------------ pages
    // one page: a headline, a few lines, up to three buttons. Everything else is hidden until a page shows it.
    void Page(string name, string headline, string text, params Act[] actions)
    {
        head.Text = headline;
        body.Text = text;
        body.Height = S(138);
        bar.Visible = stat.Visible = chkSaves.Visible = chkAsk.Visible = chkOpt.Visible = false;
        foreach (LinkLabel l in optLinks) l.Visible = false;
        tick.Stop();
        acts.Clear();
        acts.AddRange(actions);
        int x = S(Left_);
        for (int i = 0; i < buttons.Length; i++)
        {
            Button b = buttons[i];
            b.Visible = i < acts.Count;
            if (!b.Visible) continue;
            Act a = acts[i];
            b.Text = a.Text;
            int pad = acts.Count > 3 ? 20 : 34;          // four buttons: closer together, so they fit
            b.Width = Math.Max(S(acts.Count > 3 ? 84 : 112), TextRenderer.MeasureText(a.Text, b.Font).Width + S(pad));
            b.Left = x;
            x += b.Width + S(acts.Count > 3 ? 8 : 10);
            b.BackColor = a.Primary ? Accent : Panel_;
            b.ForeColor = a.Primary ? OnAccent : Ink;
            b.FlatAppearance.BorderSize = a.Primary ? 0 : 1;
            b.FlatAppearance.BorderColor = Edge;
            b.FlatAppearance.MouseOverBackColor = a.Primary ? AccentOver : Color.FromArgb(76, 76, 76);
            b.FlatAppearance.MouseDownBackColor = a.Primary ? Accent : Color.FromArgb(50, 50, 50);
        }
        lnkSaves.Visible = lnkOptions.Visible = lnkDetails.Visible = true;
        canOptions = name == "welcome" || name == "ready" || name == "stale";
        lnkOptions.LinkColor = lnkSaves.LinkColor = canOptions ? Dim : Color.FromArgb(92, 92, 92);
        if (acts.Count > 0) { AcceptButton = buttons[0]; if (!automated) buttons[0].Focus(); }
        page = name;
    }

    // after a page has set its extras: pictures for the tests, and the test's next step
    void Entered()
    {
        Shot(page);
        if (auto.Count > 0) Post(AutoStep);
    }

    void Shot(string name)
    {
        if (shots == null) return;
        try
        {
            Directory.CreateDirectory(shots);
            Update();
            using (var bmp = new Bitmap(Width, Height))
            {
                DrawToBitmap(bmp, new Rectangle(0, 0, Width, Height));
                bmp.Save(Path.Combine(shots, (++shotCount).ToString("00") + "_" + name + ".png"), ImageFormat.Png);
            }
        }
        catch (Exception) { }
    }

    void AutoStep()
    {
        while (auto.Count > 0)
        {
            string t = auto.Peek();
            if (page == "saves")
            {
                // one step at a time: the page says (Changed) when it has settled
                if (t == "exit") { if (saves.Busy) return; auto.Dequeue(); ExitCode = saves.Failed ? 1 : 0; Close(); return; }
                if (saves.Auto(t)) auto.Dequeue();
                return;
            }
            if (t == "saves" && canOptions) { auto.Dequeue(); Saves(); return; }
            if (t == "nosaves" || t == "noupdates")
            {
                if (page != "welcome" && page != "stale") return;
                auto.Dequeue();
                if (t == "nosaves") chkSaves.Checked = false; else chkAsk.Checked = false;
                continue;
            }
            if (t == "exit")
            {
                if (task != null || playing) return;             // when what is running has come to an end
                auto.Dequeue();
                ExitCode = page == "ready" ? 0 : page == "message" ? 1 : 2;
                Close();
                return;
            }
            if (t == "options" && page == "ready") { auto.Dequeue(); Options(); return; }
            if (t == "check" && page == "options") { auto.Dequeue(); CheckNow(); return; }
            if (t.StartsWith("pick=") && (page == "welcome" || page == "stale")) { auto.Dequeue(); Remember(); PickPaths(new[] { t.Substring(5) }); return; }
            Act a = acts.Find(x => x.Key == t);
            if (a != null) { auto.Dequeue(); a.Do(); return; }
            if (page == "message") { ExitCode = 1; auto.Clear(); Close(); }       // not where the test meant to be
            return;                                                                // a later page has it
        }
    }

    void Start()
    {
        sub.Text = "";
        Reload();
    }

    // look again at what is here, then show the page that fits (no buttons of the page before in the meantime)
    void Reload()
    {
        Page("loading", "", st == null ? "Looking at what is here..." : "");
        Run("status" + (st == null ? " --start" : ""), false, null, (code, res) =>
        {
            if (res == null || !Get(res, "ok", false))
            {
                Message("Something went wrong", Join(Lines(res), "RETUBED could not look at its own folder."), new Act("retry", "Try again", Reload, true));
                return;
            }
            st = res;
            IDictionary rel = Sub(st, "release");
            sub.Text = "Version " + Get(rel, "version", "?") + "   ·   for game build " + Get(rel, "game_build", "?");
            Route();
        });
    }

    void Route()
    {
        string m = mode;
        mode = "";
        if (m == "update") { StartUpdate(zip); return; }
        bool built = Get(st, "built", false), stale = Get(st, "stale", false);
        if (!built) { Welcome(false); return; }
        if (stale)
        {
            if (Get(st, "accepted", false) && Sub(st, "files") != null) StartBuild();
            else Stale();
            return;
        }
        if (m == "setup") { Welcome(true); return; }
        Ready();
    }

    void ShowChecks(bool saves)
    {
        string had = Get(st, "saves", "");
        bool venture = Get(st, "venture", false);
        chkSaves.Visible = saves && (had != "imported" || venture);
        chkSaves.Text = "Bring my saves over too (from the Quest, and from Venture if it has any)";
        chkSaves.Checked = chkSaves.Visible;
        chkAsk.Visible = !Get(Sub(st, "updates"), "asked", false);
        chkAsk.Checked = chkAsk.Visible;
        chkAsk.Top = S(chkSaves.Visible ? 238 : 212);
        body.Height = S(60);
    }

    // what the two boxes say, kept for the commands that follow (the boxes go away with the page)
    void Remember()
    {
        if (page != "welcome" && page != "stale") return;
        wantSaves = chkSaves.Visible && chkSaves.Checked;
        askArg = chkAsk.Visible ? " --updates " + (chkAsk.Checked ? "on" : "off") : "";
    }

    void Welcome(bool again)
    {
        IDictionary files = Sub(st, "files"), space = Sub(st, "space");
        string minutes = Get(st, "build_minutes", "10 to 30");
        string low = Get(space, "low", false)
            ? " Only " + Get(space, "free_gb", 0.0).ToString("0.#") + " GB are free on this drive; about " + Get(space, "need_gb", 13) + " GB are needed."
            : "";
        var copy = new Act("quest", "From my Quest", () => { Remember(); Quest(); }, true);
        var vent = new Act("venture", "From Venture", () => { Remember(); Venture(); });
        var pick = new Act("pick", "From this PC...", () => { Remember(); Pick(); });
        string where = "Your Quest (connect it by USB and switch it on), the Venture emulator on this PC, or the two game files in a folder on this PC.";
        if (again)
            Page("welcome", "Set up again", "Get the game again, from: " + where + " It is then built again.",
                 copy, vent, pick, new Act("back", "Back", Ready));
        else if (files != null)
        {
            copy.Primary = false;
            Page("welcome", "Continue the setup", "Your game files are on this PC. The build continues where it stopped." + low,
                 new Act("continue", "Continue", () => { Remember(); StartBuild(); }, true), copy, vent, pick);
        }
        else
            Page("welcome", "Where is your copy of the game?",
                 where + " RETUBED builds the PC VR version from it, in about " + minutes + " minutes." + low, copy, vent, pick);
        ShowChecks(true);
        Entered();
    }

    void Stale()
    {
        IDictionary rel = Sub(st, "release");
        string v = Get(rel, "version", "?");
        var asIs = new Act("play-as-is", "Play as it is", Play);
        if (Sub(st, "files") != null)
            Page("stale", "RETUBED was updated",
                 "This is version " + v + ". The game is built again with it, from the game files already on this PC: no headset is needed, "
                 + "and it is usually much quicker than the first time. Your saves and settings are kept.",
                 new Act("build", "Build now", () => { Remember(); StartBuild(); }, true), asIs);
        else
            Page("stale", "RETUBED was updated",
                 "Version " + v + " is for another version of the game (build " + Get(rel, "game_build", "?") + "). Update the game on your Quest, "
                 + "connect it by USB, and copy the new game files. Until then you can play the game as it is.",
                 new Act("quest", "From my Quest", () => { Remember(); Quest(); }, true),
                 new Act("venture", "From Venture", () => { Remember(); Venture(); }),
                 new Act("pick", "From this PC...", () => { Remember(); Pick(); }), asIs);
        ShowChecks(false);
        Entered();
    }

    void Ready()
    {
        IDictionary offer = Sub(Sub(st, "updates"), "offer");
        var play = new Act("play", "Play", Play, true);
        string text = Get(st, "runtime", false)
            ? "Start Quest Link, Air Link, Virtual Desktop, or SteamVR, put on your headset, and press Play."
            : "No VR software is set up on this PC yet. Install and start Quest Link, Virtual Desktop, or SteamVR, then press Play.";
        if (notes.Count > 0) text = string.Join(" ", notes.ToArray()) + "\n" + text;
        notes.Clear();
        if (offer != null)
        {
            string v = Get(offer, "version", "?");
            var sb = new StringBuilder("RETUBED " + v + " is available.");
            List<string> what = Lines(offer, "notes");
            for (int i = 0; i < what.Count && i < 3; i++) sb.Append("\n  •  ").Append(what[i].Length > 78 ? what[i].Substring(0, 75) + "..." : what[i]);
            if (Get(offer, "needs_quest", false))
                sb.Append("\nIt is for a newer version of the game: you will need your Quest, with the game updated on it.");
            Page("ready", "Ready to play", sb.ToString(), play, new Act("update", "Update to " + v, () => StartUpdate(null)));
        }
        else Page("ready", "Ready to play", text, play);
        Entered();
    }

    void Message(string headline, string text, params Act[] actions)
    {
        Page("message", headline, text, actions);
        Entered();
    }

    static string Join(List<string> lines, string fallback)
    {
        var keep = new List<string>();
        foreach (string l in lines) if (l.Trim().Length > 0) keep.Add(l.Trim());
        return keep.Count > 0 ? string.Join("\n", keep.ToArray()) : fallback;
    }

    void Work(string name, string headline, string text)
    {
        Page(name, headline, text, new Act("stop", "Stop", StopTask));
        body.Height = S(88);
        bar.Value = -1;
        bar.Visible = stat.Visible = true;
        statText = "";
        started = DateTime.UtcNow;
        Tick();
        tick.Start();
        Entered();
    }

    void Tick()
    {
        bar.Phase += S(9);
        if (bar.Value < 0) bar.Invalidate();
        var t = DateTime.UtcNow - started;
        string el = (int)t.TotalMinutes + ":" + t.Seconds.ToString("00");
        string pct = bar.Value >= 0 && statText.IndexOf('%') < 0 ? (int)(bar.Value * 100) + "%      " : "";
        stat.Text = pct + el + (statText.Length > 0 ? "      " + statText : "");
    }

    void OnEvent(IDictionary d)
    {
        string e = Get(d, "e", "");
        if (e == "progress")
        {
            bar.Value = d.Contains("pct") && d["pct"] != null ? Get(d, "pct", 0) / 100f : -1f;
            statText = Get(d, "text", "");
            bar.Invalidate();
            Tick();
            if (shots != null && !progressShot && bar.Value > 0.3f) { progressShot = true; Shot("progress"); }
        }
        else if (e == "note") notes.Add(Get(d, "text", ""));
    }

    // ------------------------------------------------------------------------------------------------ the game files
    void Quest()
    {
        Work("copy", "Copying the game from your Quest", "Keep the Quest connected and awake. About 3 GB are copied: a minute or two with a USB 3 cable, longer with USB 2.");
        Run("quest" + (wantSaves ? " --saves" : "") + askArg, true, OnEvent, (code, res) =>
        {
            if (stopping) { Reload(); return; }
            if (Get(res, "ok", false)) { StartBuild(); return; }
            List<string> lines = Lines(res);
            string why = Get(res, "why", ""), first = lines.Count > 0 ? lines[0] : "";
            string headline = "The game files were not copied", text = Join(lines, "Something went wrong. Details has more.");
            if (why == "headset" && first == "No headset found.")
            {
                headline = "No headset found";
                text = "Connect your Quest to this PC with a USB cable, switch it on, and put it on. When it asks \"Allow USB debugging?\", choose Allow.\n"
                       + "Developer mode must be on: in the Meta Horizon app on your phone, Devices, your headset, Headset settings, Developer mode.";
            }
            else if (why == "headset" && lines.Count > 1) { headline = first.TrimEnd('.'); text = Join(lines.GetRange(1, lines.Count - 1), ""); }
            else if (why == "game") headline = "The game on your Quest is another version";
            Message(headline, text, new Act("quest", "Try again", Quest, true), new Act("pick", "From this PC...", Pick), new Act("back", "Back", Reload));
        });
    }

    void Venture()
    {
        Page("looking", "Looking for the game in Venture", "");
        Run("venture" + (wantSaves ? " --saves" : "") + askArg, false, OnEvent, (code, res) =>
        {
            if (Get(res, "ok", false)) { StartBuild(); return; }
            Message("The game was not found in Venture", Join(Lines(res), "Something went wrong. Details has more."),
                    new Act("pick", "From this PC...", Pick, true), new Act("quest", "From my Quest", Quest), new Act("back", "Back", Reload));
        });
    }

    void Pick()
    {
        using (var d = new FolderBrowserDialog
        {
            Description = "Choose the folder that holds the two game files (com.rustltd.h3vr2.apk and footlong.base.hdog).",
            ShowNewFolderButton = false,
        })
        {
            if (d.ShowDialog(this) != DialogResult.OK) return;
            PickPaths(new[] { d.SelectedPath });
        }
    }

    void PickPaths(string[] paths)
    {
        var args = new StringBuilder("pick");
        foreach (string p in paths) args.Append(" --path ").Append(Retubed.Quote(p));
        Page("looking", "Looking at the files", "");
        Run(args + (wantSaves ? " --saves" : "") + askArg, false, OnEvent, (code, res) =>
        {
            if (Get(res, "ok", false)) { StartBuild(); return; }
            Message("The game files were not found", Join(Lines(res), "Something went wrong. Details has more."),
                    new Act("pick", "Choose another folder...", Pick, true), new Act("quest", "From my Quest", Quest), new Act("back", "Back", Reload));
        });
    }

    bool CanDrop()
    {
        return task == null && !playing && (page == "welcome" || page == "stale" || page == "ready" || page == "message");
    }

    void Dropped(string[] files)
    {
        if (files == null || files.Length == 0 || !CanDrop()) return;
        if (files.Length == 1 && files[0].EndsWith(".zip", StringComparison.OrdinalIgnoreCase)) { StartUpdate(files[0]); return; }
        if (page == "ready") return;            // game files dropped on a game that is ready: "Set up again" is the way
        Remember();
        PickPaths(files);
    }

    // ------------------------------------------------------------------------------------------------ the build
    void StartBuild()
    {
        bool again = Get(st, "built", false);
        Work("build", "Building the game",
             again ? "Parts that did not change are not built again, so this is usually much quicker than the first time. Your saves and settings are kept."
                   : "This takes about " + Get(st, "build_minutes", "10 to 30") + " minutes. You can use your PC in the meantime. Keep this window open: "
                     + "closing it stops the build, and it continues the next time.");
        Run("build" + askArg, true, OnEvent, (code, res) =>
        {
            if (stopping) { Reload(); return; }
            if (Get(res, "ok", false))
            {
                if (!ContainsFocus) FlashWindow(Handle, true);
                Reload();
                return;
            }
            if (Get(res, "need_files", false))
            {
                Message("There is a problem with your game files", Join(Lines(res), ""),
                        new Act("quest", "From my Quest", Quest, true), new Act("pick", "From this PC...", Pick), new Act("back", "Back", Reload));
                return;
            }
            string logFile = Get(res, "log", "");
            Message("The build stopped", Join(Lines(res), "Details has more.") + "\nTrying again continues where it stopped. If it stops at the same place, report it on the project page with the log.",
                    new Act("build", "Try again", StartBuild, true), new Act("log", "Open the log", () => Open(logFile)), new Act("back", "Back", Reload));
        });
    }

    // ------------------------------------------------------------------------------------------------ a newer RETUBED
    void StartUpdate(string fromZip)
    {
        Work("update", "Updating RETUBED", "Only the files that changed are fetched. The game is then built again with the new version. Your saves and settings are kept.");
        Run("update" + (fromZip != null ? " --zip " + Retubed.Quote(fromZip) : ""), true, OnEvent, (code, res) =>
        {
            if (stopping) { Reload(); return; }
            if (Get(res, "ok", false) && Get(res, "staged", false))
            {
                string why = Retubed.ApplyUpdate(here, app, data);
                if (why != null) { Message("The update could not be put in place", why, new Act("ok", "OK", Reload, true)); return; }
                Restart = true;
                Close();
                return;
            }
            if (Get(res, "ok", false)) { Message("Nothing to update", Join(Lines(res), "This is the newest version."), new Act("ok", "OK", Reload, true)); return; }
            Message("The update did not work", Join(Lines(res), "Details has more."),
                    new Act("update", "Try again", () => StartUpdate(fromZip), true), new Act("back", "Back", Reload));
        });
    }

    void Options()
    {
        Page("options", "Options", "", new Act("back", "Back", Route, true));
        body.Height = 0;                 // nothing to read here: the box and the three lines below take its place
        settingOpt = true;
        chkOpt.Checked = Get(Sub(st, "updates"), "on", false);
        settingOpt = false;
        chkOpt.Visible = true;
        foreach (LinkLabel l in optLinks) l.Visible = true;
        optLinks[1].Visible = Get(st, "built", false);       // "Set up the game again": only once it is set up
        optLinks[2].Top = S(optLinks[1].Visible ? 238 : 212);
        Entered();
    }

    void SetUpdates(bool on)
    {
        if (task != null) return;
        Run("set --updates " + (on ? "on" : "off"), false, null, (code, res) =>
        {
            IDictionary u = Sub(st, "updates");
            if (u != null) { u["on"] = Get(res, "on", on); u["asked"] = true; if (!on) u["offer"] = null; }
        });
    }

    void CheckNow()
    {
        if (task != null) return;
        Page("looking", "Looking for a newer version", "");
        Run("check", false, null, (code, res) =>
        {
            if (!Get(res, "ok", false)) { Message("The release page could not be read", Join(Lines(res), ""), new Act("ok", "OK", Route, true)); return; }
            IDictionary offer = Sub(res, "offer"), u = Sub(st, "updates");
            if (u != null) u["offer"] = offer;
            if (offer == null) Message("No newer version", Join(Lines(res), "This is the newest version."), new Act("ok", "OK", Route, true));
            else Route();
        });
    }

    void OpenLogs()
    {
        string dir = Get(st, "logs", Path.Combine(data, "logs"));
        try { Directory.CreateDirectory(dir); } catch (Exception) { }
        Open(dir);
    }

    void Open(string path)
    {
        if (string.IsNullOrEmpty(path)) return;
        try { Process.Start(new ProcessStartInfo(path) { UseShellExecute = true }); }
        catch (Exception e) { MessageBox.Show(this, "Could not open " + path + ": " + e.Message, "RETUBED"); }
    }

    // the Saves page takes the whole window, which grows to hold its two rows of cards (smaller on a small screen)
    void Saves()
    {
        if (task != null || playing || st == null) return;
        Rectangle area = Screen.FromControl(this).WorkingArea;
        int frameW = Width - ClientSize.Width, frameH = Height - ClientSize.Height;
        float zoom = Math.Min(scale, Math.Min((area.Width - frameW - 8) / SavesView.W, (area.Height - frameH - 8) / SavesView.H));
        saves.Zoom = zoom;
        main.Visible = false;
        ClientSize = new Size((int)(SavesView.W * zoom), (int)(SavesView.H * zoom));
        saves.Bounds = new Rectangle(0, 0, ClientSize.Width, ClientSize.Height);
        if (!automated) Location = new Point(Math.Max(area.Left, Math.Min(Left, area.Right - Width)), Math.Max(area.Top, Math.Min(Top, area.Bottom - Height)));
        acts.Clear();
        AcceptButton = null;
        page = "saves";
        saves.Visible = true;
        saves.Open();
        Shot(page);
    }

    void LeaveSaves()
    {
        saves.Visible = false;
        ClientSize = new Size(S(W), S(details ? H + LogH : H));
        main.Visible = true;
        Route();
    }

    void ToggleDetails()
    {
        details = !details;
        log.Visible = details;
        ClientSize = new Size(S(W), S(details ? H + LogH : H));
        if (details) { log.SelectionStart = log.TextLength; log.ScrollToCaret(); }
    }

    // ------------------------------------------------------------------------------------------------ running things
    // one gui.py command. tree: it starts other programs (the build, adb), which end with it when it is stopped
    void Run(string args, bool tree, Action<IDictionary> onEvent, Action<int, IDictionary> done)
    {
        if (!File.Exists(python) || !File.Exists(script))
        {
            Message("This RETUBED folder is incomplete", (File.Exists(python) ? script : python) + " is missing. Unpack the RETUBED zip again.");
            return;
        }
        var psi = new ProcessStartInfo(python, "-E -s " + Retubed.Quote(script) + " " + args + " --data " + Retubed.Quote(data))
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = here,
            RedirectStandardOutput = true, RedirectStandardError = true, RedirectStandardInput = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        psi.EnvironmentVariables.Remove("RECOMPLAUNCHER");
        psi.EnvironmentVariables.Remove("RECOMPLAUNCHER_DATA");
        Process p;
        try { p = Process.Start(psi); }
        catch (Exception e) { Message("Something went wrong", "RETUBED's own Python could not be started: " + e.Message); return; }
        try { p.StandardInput.Close(); } catch (Exception) { }      // it can never wait for an answer from here
        if (tree) Hold(p);
        task = p;
        stopping = false;
        Log("> " + args);
        new Thread(() =>
        {
            IDictionary res = null;
            var err = new StringBuilder();
            var json = new JavaScriptSerializer();
            int code = 13;
            try
            {
                p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (err) err.AppendLine(e.Data); };
                p.BeginErrorReadLine();
                string ln;
                while ((ln = p.StandardOutput.ReadLine()) != null)
                {
                    IDictionary d = null;
                    try { d = json.DeserializeObject(ln) as IDictionary; } catch (Exception) { }
                    if (d == null) { string raw = ln; Post(() => Log(raw)); continue; }
                    string kind = Get(d, "e", "");
                    if (kind == "result") { res = d; continue; }
                    Post(() =>
                    {
                        if (kind == "line" || kind == "note") Log(Get(d, "text", ""));
                        if (onEvent != null) onEvent(d);
                    });
                }
                p.WaitForExit();
                code = p.ExitCode;
            }
            catch (Exception) { }
            Post(() =>
            {
                string e = err.ToString().Trim();
                if (e.Length > 0) Log(e);
                if (res == null && e.Length > 0 && !stopping)
                {
                    string[] parts = e.Split('\n');
                    res = new Dictionary<string, object> { { "ok", false }, { "lines", new object[] { parts[parts.Length - 1].Trim() } } };
                }
                task = null;
                Release(false);
                try { p.Dispose(); } catch (Exception) { }
                done(code, res);
            });
        }) { IsBackground = true }.Start();
    }

    void Hold(Process p)
    {
        try
        {
            job = CreateJobObject(IntPtr.Zero, null);
            if (job == IntPtr.Zero) return;
            var info = new ExtendedLimits();
            info.Basic.LimitFlags = 0x2000;                 // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            int size = Marshal.SizeOf(typeof(ExtendedLimits));
            IntPtr mem = Marshal.AllocHGlobal(size);
            try
            {
                Marshal.StructureToPtr(info, mem, false);
                SetInformationJobObject(job, 9, mem, (uint)size);       // JobObjectExtendedLimitInformation
            }
            finally { Marshal.FreeHGlobal(mem); }
            AssignProcessToJobObject(job, p.Handle);
        }
        catch (Exception) { }
    }

    void Release(bool kill)
    {
        if (job == IntPtr.Zero) return;
        if (kill) TerminateJobObject(job, 15);
        CloseHandle(job);
        job = IntPtr.Zero;
    }

    void StopTask()
    {
        if (task == null) return;
        stopping = true;
        Log("Stopped.");
        if (job != IntPtr.Zero) Release(true);
        else try { task.Kill(); } catch (Exception) { }
    }

    // ------------------------------------------------------------------------------------------------ the game
    void Play()
    {
        string exe = Path.Combine(app, "python", "pythonw.exe");
        string play = Path.Combine(app, "converter", "recomp", "release", "rl_play.py");
        if (!File.Exists(exe) || !File.Exists(play))
        {
            Message("This RETUBED folder is incomplete", (File.Exists(exe) ? play : exe) + " is missing. Unpack the RETUBED zip again.");
            return;
        }
        var psi = new ProcessStartInfo(exe, "-E -s " + Retubed.Quote(play) + " --game " + Retubed.Quote(Path.Combine(data, "game")))
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = here,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        psi.EnvironmentVariables.Remove("RECOMPLAUNCHER");
        psi.EnvironmentVariables.Remove("RECOMPLAUNCHER_DATA");
        Process p;
        try { p = Process.Start(psi); }
        catch (Exception e) { Message("The game could not be started", e.Message, new Act("ok", "OK", Route, true)); return; }
        playing = true;
        Page("playing", "The game is running", "Put on your headset. This window comes back when you leave the game.");
        Entered();
        var began = DateTime.UtcNow;
        var err = new StringBuilder();
        new Thread(() =>
        {
            int code = 1;
            try
            {
                p.OutputDataReceived += (s, e) => { };
                p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (err) { if (err.Length < 4000) err.AppendLine(e.Data); } };
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                p.WaitForExit();
                code = p.ExitCode;
            }
            catch (Exception) { }
            Post(() =>
            {
                playing = false;
                ExitCode = code;
                if (!Visible) { Close(); return; }             // the window was closed while the game ran
                if (WindowState == FormWindowState.Minimized) ShowWindow(Handle, 4);      // back, without taking the keyboard
                string e = err.ToString().Trim();
                if (code != 0 && e.Length > 0)
                    Message((DateTime.UtcNow - began).TotalSeconds < 60 ? "The game did not start" : "The game stopped", e, new Act("ok", "OK", Reload, true));
                else Reload();
            });
        }) { IsBackground = true }.Start();
        if (!automated) WindowState = FormWindowState.Minimized;
    }

    void Closing_(object sender, FormClosingEventArgs e)
    {
        if (playing && e.CloseReason == CloseReason.UserClosing)
        {
            e.Cancel = true;            // the game goes on; this program ends with it
            Hide();
            return;
        }
        if (task != null && job != IntPtr.Zero && !automated && !Restart && e.CloseReason == CloseReason.UserClosing)
        {
            string what = page == "build" ? "Stop the build? It continues where it stopped the next time."
                        : page == "copy" ? "Stop copying? It starts again the next time." : "Stop the update?";
            if (MessageBox.Show(this, what, "RETUBED", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) { e.Cancel = true; return; }
        }
        if (task != null) { stopping = true; if (job != IntPtr.Zero) Release(true); else try { task.Kill(); } catch (Exception) { } }
    }
}

internal static class Retubed
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);
    [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] private static extern bool ShowWindow(IntPtr hwnd, int cmd);
    [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr hwnd);

    private static readonly object Gate = new object();
    private static StreamWriter output;

    internal static string Quote(string a)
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

    private static void Write(string line)
    {
        if (line == null) return;
        lock (Gate)
        {
            try { output.WriteLine(line); output.Flush(); } catch (IOException) { } catch (ObjectDisposedException) { }
        }
    }

    // the same test as rl_play.py's (its exit code 20): the build's stamp and the player's settings are there
    private static bool Built(string data)
    {
        string game = Path.Combine(data, "game");
        return File.Exists(Path.Combine(game, "rl_build_stamp.json")) && File.Exists(Path.Combine(game, "recomp_player.json"));
    }

    private static void TryDelete(string path)
    {
        try
        {
            if (Directory.Exists(path)) Directory.Delete(path, true);
            else if (File.Exists(path)) File.Delete(path);
        }
        catch (Exception) { }
    }

    // gui.py (update.py) left a whole new release in <data>\update\staged (ready.json says so): put it in place.
    // Returns null when done, else why not (nothing is left half-moved: the app folder is put back).
    internal static string ApplyUpdate(string here, string app, string data)
    {
        string up = Path.Combine(data, "update"), staged = Path.Combine(up, "staged"), ready = Path.Combine(up, "ready.json");
        string newApp = Path.Combine(staged, "app"), oldApp = app + ".old";
        if (app == here) return "This RETUBED folder has the earlier layout (no app folder). Unpack the new zip into a new folder instead.";
        if (!File.Exists(Path.Combine(newApp, "release.json")) || !File.Exists(Path.Combine(staged, "RETUBED.exe")))
            return "The unpacked update is incomplete. Start the update again.";
        string self = Process.GetCurrentProcess().MainModule.FileName;
        try
        {
            TryDelete(oldApp);
            if (Directory.Exists(oldApp)) return "The folder " + oldApp + " is in use and could not be removed. Close other RETUBED windows and try again.";
            Directory.Move(app, oldApp);
            try { Directory.Move(newApp, app); }
            catch (Exception) { Directory.Move(oldApp, app); throw; }
            foreach (string src in Directory.GetFiles(staged))
            {
                string dst = Path.Combine(here, Path.GetFileName(src));
                if (string.Equals(Path.GetFullPath(dst), Path.GetFullPath(self), StringComparison.OrdinalIgnoreCase))
                {
                    TryDelete(self + ".old");
                    File.Move(self, self + ".old");          // a running program can be renamed, not overwritten
                }
                else if (File.Exists(dst)) File.Delete(dst);
                File.Move(src, dst);
            }
            TryDelete(ready);
            TryDelete(staged);
            return null;
        }
        catch (Exception e)
        {
            return "The update could not be put in place: " + e.Message + " Close other RETUBED windows (the save manager too) and start RETUBED.exe again.";
        }
    }

    private static int Relaunch(string here, string options)
    {
        try { Process.Start(new ProcessStartInfo(Path.Combine(here, "RETUBED.exe"), options) { UseShellExecute = true, WorkingDirectory = here }); }
        catch (Exception e) { MessageBoxW(IntPtr.Zero, "RETUBED was updated. Start RETUBED.exe again (" + e.Message + ").", "RETUBED", 0x40); }
        return 0;
    }

    // the headset tool, or the set-up as questions: the release's console Python in a console window of its own (this
    // program has none), so the person can read and answer; waits for the window to close.
    private static int ConsoleWindow(string app, string here, string data, string[] args, string mode)
    {
        string exe = Path.Combine(app, "python", "python.exe");
        string script = Path.Combine(app, "converter", "recomp", "release", "first_run.py");
        if (!File.Exists(exe) || !File.Exists(script))
        {
            MessageBoxW(IntPtr.Zero, "This RETUBED folder is incomplete (" + (File.Exists(exe) ? script : exe) + " is missing). Unpack the RETUBED zip again.", "RETUBED", 0x10);
            return 13;
        }
        var cmd = new StringBuilder("-E -s ").Append(Quote(script)).Append(" --data ").Append(Quote(data));
        if (mode == "headset")
        {
            cmd.Append(" --headset");
            for (int i = 1; i < args.Length; i++) cmd.Append(' ').Append(Quote(args[i]));
        }
        else if (mode == "again") cmd.Append(" --again");
        // UseShellExecute: a console program started by a program without a console gets a new console window
        var psi = new ProcessStartInfo(exe, cmd.ToString()) { UseShellExecute = true, WorkingDirectory = here };
        try
        {
            using (var p = Process.Start(psi))
            {
                p.WaitForExit();
                return p.ExitCode;
            }
        }
        catch (Exception e)
        {
            MessageBoxW(IntPtr.Zero, "Could not open the window: " + e.Message, "RETUBED", 0x10);
            return 13;
        }
    }

    // the setup step for RecompLauncher (its lines passed through), or the game without a window of this program
    private static int Pass(string app, string here, string data, string[] args, bool prepare, bool showErrors)
    {
        try { output = new StreamWriter(System.Console.OpenStandardOutput(), new UTF8Encoding(false)); }
        catch (Exception) { output = StreamWriter.Null; }
        var cmd = new StringBuilder();
        string exe;
        if (prepare)
        {
            exe = Path.Combine(app, "python", "python.exe");
            cmd.Append("-E -s ").Append(Quote(Path.Combine(app, "converter", "recomp", "release", "rl_build.py")));
            cmd.Append(" --install ").Append(Quote(app));
            bool hasData = false;
            for (int i = 1; i < args.Length; i++) if (args[i] == "--datadir" || args[i].StartsWith("--datadir=")) hasData = true;
            if (!hasData) cmd.Append(" --datadir ").Append(Quote(data));
            for (int i = 1; i < args.Length; i++) cmd.Append(' ').Append(Quote(args[i]));
        }
        else
        {
            exe = Path.Combine(app, "python", "pythonw.exe");
            cmd.Append("-E -s ").Append(Quote(Path.Combine(app, "converter", "recomp", "release", "rl_play.py")));
            cmd.Append(" --game ").Append(Quote(Path.Combine(data, "game")));
            foreach (string a in args) cmd.Append(' ').Append(Quote(a));
        }
        if (!File.Exists(exe))
        {
            string msg = "This RETUBED folder is incomplete (" + exe + " is missing). Install it again.";
            Write(msg);
            if (showErrors) MessageBoxW(IntPtr.Zero, msg, "RETUBED", 0x10);
            return 13;
        }
        var psi = new ProcessStartInfo(exe, cmd.ToString())
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = here,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        var errors = new StringBuilder();
        using (var p = new Process { StartInfo = psi })
        {
            p.OutputDataReceived += (s, e) => Write(e.Data);
            p.ErrorDataReceived += (s, e) =>
            {
                if (e.Data == null) return;
                Write(e.Data);
                lock (Gate) { if (errors.Length < 4000) errors.AppendLine(e.Data); }
            };
            p.Start();
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            p.WaitForExit();
            int code = p.ExitCode;
            if (showErrors && code != 0 && errors.Length > 0) MessageBoxW(IntPtr.Zero, errors.ToString().Trim(), "RETUBED", 0x30);
            return code;
        }
    }

    // --name VALUE out of the options (tests)
    private static string Take(List<string> args, string name)
    {
        int i = args.IndexOf(name);
        if (i < 0 || i + 1 >= args.Count) return null;
        string v = args[i + 1];
        args.RemoveRange(i, 2);
        return v;
    }

    [STAThread]
    private static int Main(string[] argv)
    {
        string here = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
        string app = Path.Combine(here, "app");
        if (!Directory.Exists(app)) app = here;      // the earlier layout: everything next to this program
        string data = Environment.GetEnvironmentVariable("RECOMPLAUNCHER_DATA");
        if (string.IsNullOrEmpty(data)) data = Path.Combine(here, "recompdata");
        bool prepare = argv.Length > 0 && argv[0] == "--prepare";
        if (prepare || Environment.GetEnvironmentVariable("RECOMPLAUNCHER") == "1") return Pass(app, here, data, argv, prepare, false);

        // started by a person
        var list = new List<string>(argv);
        string autoSteps = Take(list, "--auto"), shots = Take(list, "--shots"), other = Take(list, "--data");
        string savesDest = Take(list, "--saves-dest"), savesAdb = Take(list, "--saves-adb");
        if (other != null) data = Path.GetFullPath(other);
        string[] args = list.ToArray();
        string keep = (other != null ? "--data " + Quote(data) + " " : "") + (shots != null ? "--shots " + Quote(shots) + " " : "");
        string passOn = keep + (autoSteps != null ? "--auto " + Quote(autoSteps) : "");

        TryDelete(Path.Combine(here, "RETUBED.exe.old"));        // the program an update replaced
        TryDelete(Path.Combine(here, "RETUBED Saves.exe"));      // earlier releases: the save manager is a page of the window now
        if (File.Exists(Path.Combine(data, "update", "ready.json")))
        {
            // an update that was fetched but not put in place (the window was closed just then)
            string why = ApplyUpdate(here, app, data);
            if (why != null) { MessageBoxW(IntPtr.Zero, why, "RETUBED", 0x30); return 13; }
            return Relaunch(here, passOn);
        }
        TryDelete(app + ".old");
        if (args.Length > 0 && args[0] == "--headset") return ConsoleWindow(app, here, data, args, "headset");
        if (args.Length > 0 && args[0] == "--console") return ConsoleWindow(app, here, data, args, Built(data) ? "again" : "setup");

        string mode = "", zip = null;
        if (args.Length > 0 && args[0] == "--setup") mode = "setup";
        else if (args.Length > 0 && args[0] == "--update") { mode = "update"; zip = args.Length > 1 ? args[1] : null; }
        else if (args.Length == 1 && args[0].EndsWith(".zip", StringComparison.OrdinalIgnoreCase) && File.Exists(args[0])) { mode = "update"; zip = args[0]; }
        else if (args.Length > 0)
        {
            // options for the game: start it at once
            args = Array.FindAll(args, a => a != "--play" && a != "--play-anyway");
            if (!Built(data))
            {
                MessageBoxW(IntPtr.Zero, "The game is not set up yet. Start RETUBED.exe without options first.", "RETUBED", 0x40);
                return 20;
            }
            return Pass(app, here, data, args, false, true);
        }

        bool created;
        using (var one = new Mutex(true, "Local\\RETUBED-window-" + data.ToLowerInvariant().GetHashCode().ToString("x"), out created))
        {
            if (!created)
            {
                // the window that is open already: bring it forward
                IntPtr w = IntPtr.Zero;
                try
                {
                    using (Process me = Process.GetCurrentProcess())
                        foreach (Process p in Process.GetProcessesByName(me.ProcessName))
                            if (p.Id != me.Id && p.MainWindowHandle != IntPtr.Zero) w = p.MainWindowHandle;
                }
                catch (Exception) { }
                if (w != IntPtr.Zero) { if (IsIconic(w)) ShowWindow(w, 9); SetForegroundWindow(w); }
                else MessageBoxW(IntPtr.Zero, "RETUBED is already open.", "RETUBED", 0x40);
                return 0;
            }
            try { SetProcessDPIAware(); } catch (Exception) { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Launcher f;
            using (f = new Launcher(here, app, data, mode, zip, autoSteps, shots, savesDest, savesAdb)) Application.Run(f);
            one.ReleaseMutex();
            return f.Restart ? Relaunch(here, keep + (f.StepsLeft.Length > 0 ? "--auto " + Quote(f.StepsLeft) : "")) : f.ExitCode;
        }
    }
}
