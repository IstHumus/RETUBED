// The Mods page of RETUBED.exe's window (Retubed.cs shows it in place of its other pages, at the window's own size).
// One list of every mod, BepInEx plugins and Quest mods, as recomp/release/gui.py `mods list` gives it ("items"):
//   a row      [x] Name  v1.2.3                     short state      [BepInEx]
//              the box turns the mod on or off; the state says what stands in its way ("made for another game
//              version", "missing dependency X", ...), in amber when it is a problem
//   below      the selected mod: what it is, who made it, its size and install date, its problems or description
//   buttons    Install... (several files at once), Uninstall (the selected mod, asked first), Open the mods folder, Back
//   at the top the master switch, "Mods on": off starts the game without any mod and keeps them all installed
// It changes nothing itself: it says what was asked (the Action fields) and Retubed.cs runs gui.py, then calls Fill
// with the result. While a command runs, Busy(true) greys it out; anything long happens on the window's progress page.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

// Every text of the mod manager that the window itself shows: the Mods page (ModsView.cs) and the mod pages and messages
// of Retubed.cs. One place, so it can be reworded without touching the code. {0}, {1}: filled in where it is shown (the
// comment says with what). The sentences gui.py sends (the result lines, the row states, the refusals) are in
// recomp/release/modman.py, TEXT.
internal static class ModsText
{
    // ---- the main page and Options
    public const string MainLink = "Mods";                                   // main page, bottom row, between Options and Details
    public const string ReadyModsOn = "Mods are on.";                        // "Ready to play" page, after its text, while mods are on
    public const string OptionsLink = "Mods...";                             // Options, right column: opens the Mods page

    // ---- the Mods page
    public const string Title = "Mods";                                      // the page's title, top left
    public const string Switch = "Mods on";                                  // the master switch, top right
    public const string Empty = "No mods installed. Press Install... or drop BepInEx plugins and Quest mods here.\n\nMods are unsupported. Turn mods off and check again before you report a problem.";  // the empty list
    public const string TagBepInEx = "BepInEx";                              // the small label at the right of a BepInEx row
    public const string TagQuest = "Quest";                                  // the small label at the right of a Quest row
    public const string Version = "v{0}";                                    // a row's version; {0}: the version
    public const string NoVersion = "-";                                     // a row's version when the mod has none
    public const string By = "by {0}";                                       // below the list, the selected mod's author; {0}: the author
    public const string KindPatcher = "BepInEx patcher";                     // below the list, first line, for a patcher
    public const string KindLibrary = "Library for other plugins";           // the same, for a DLL without a plugin
    public const string KindModule = "Prebuilt Quest module";                // the same, for a .hdog
    public const string NoDescription = "No description.";                   // below the list, when there is nothing else to say
    public const string SharesFile = "Shares a file with {0}. They are turned on, off, and uninstalled together.";  // below the list; {0}: the other plugins
    public const string And = " and ";                                       // between names, here and in UninstallShares*
    public const string AndMore = " and {0} more";                           // after those names when there are more than are listed; {0}: how many
    public const string OrderRule = "When two Quest mods change the same thing, the lower one in the list wins. When both add something new with the same name, the upper one keeps it.";  // under the list, a Quest mod selected (two or more Quest mods); two lines fit
    public const string MoveUp = "Up";                                       // small button beside the selected Quest mod
    public const string MoveDown = "Down";                                   // small button beside it
    public const string MoveTip = "Change the load order. Ctrl+Up and Ctrl+Down work too.";  // their tooltip
    public const string Install = "Install...";                              // button
    public const string Uninstall = "Uninstall";                             // button
    public const string OpenFolder = "Open mods folder";                     // button
    public const string Back = "Back";                                       // button
    public const string Loading = "Loading...";                              // the line under the buttons while the list is read
    public const string Failed = "Something went wrong. Details has more.";  // the same, when a command failed without saying why
    public const string StatusMore = "{0} Point here for {1} more.";         // the same, a result of several lines; {0}: the first, {1}: how many more
    public const string SummaryNames = "Installed {0}.";                     // the same, after an install of several files; {0}: up to three names
    public const string SummaryCount = "Installed {0} mods.";                // the same, more than three; {0}: how many
    public const string SummaryNone = "Nothing was installed.";              // the same, none installed
    public const string SummaryRefusedOne = " 1 file was not installed. Point here for why.";      // added to the three above
    public const string SummaryRefused = " {0} files were not installed. Point here for why.";     // the same; {0}: how many
    public const string NoSuchMod = "No mod with the ID {0}.";               // scripted tests only; {0}: the ID

    // ---- turning mods on (the progress page, and its message when it did not work)
    public const string OnTitle = "Turning mods on";                         // progress page headline
    public const string OnText = "BepInEx is downloaded once. It is under 1 MB.";  // its text
    public const string OnFailedTitle = "Mods were not turned on";           // message headline (its text: modman.py, bepinex_*)
    public const string Ok = "OK";                                           // the message's button

    // ---- installing (the file window, the progress page, the message when some files were refused)
    public const string DialogTitle = "Install mods";                        // the file window's title
    public const string DialogFilter = "Mods (*.dll, *.zip, *.h3mod, *.hdog)|*.dll;*.zip;*.h3mod;*.hdog|All files (*.*)|*.*"; // its file types: "label|patterns|label|patterns"
    public const string InstallingOne = "Installing a mod";                  // progress page headline, one file
    public const string InstallingMany = "Installing {0} mods";              // the same, several; {0}: how many
    public const string NotEverything = "Not everything was installed";      // message headline when some files were refused (its text: their lines)
    public const string NothingInstalled = "Nothing was installed";          // the same, when none was installed

    // ---- uninstalling (asked first)
    public const string UninstallTitle = "Uninstall {0}?";                   // the question's headline; {0}: the mod
    public const string UninstallSharesOne = "{0} shares its file and is uninstalled too.";        // its text; {0}: the other plugin
    public const string UninstallSharesMany = "{0} share its file and are uninstalled too.";       // the same; {0}: "A and B"
    public const string UninstallConfig = "Its settings are kept.";          // its text for a BepInEx mod
    public const string UninstallYes = "Uninstall";                          // button
    public const string Cancel = "Cancel";                                   // button
    public const string Uninstalling = "Uninstalling {0}";                   // the page while it is removed; {0}: the mod

    // ---- before Play: the Quest mods are set up
    public const string PrepareTitle = "Setting up Quest mods";              // progress page headline
    public const string PrepareText = "This takes a few seconds.";           // its text
    public const string PrepareFailedTitle = "Some Quest mods will not load";  // message headline (its text: modman.py, prepare_*)
    public const string PlayAnyway = "Play anyway";                          // its buttons
    public const string ModsButton = "Mods";
    public const string BackButton = "Back";

    // ---- files dropped on the main page (or on RETUBED.exe)
    public const string LookingFiles = "Looking at the files";               // the page while they are looked at
    public const string IsModTitle = "This is a mod, not a RETUBED update";  // message headline, one mod file (its text: modman.py, what_*)
    public const string AreModsTitle = "These are mods";                     // the same, several
    public const string InstallOnPage = "Install on the Mods page";          // its buttons
    public const string NotUpdateTitle = "That is not a RETUBED update";     // message headline, other files
    public const string NotUpdateText = "Drop a RETUBED release zip here to update. Mods go on the Mods page.";  // after the lines that say what each file is
}

internal sealed class ModItem
{
    public string Id = "", Kind = "", Type = "", Name = "", Version = "", Author = "", Description = "", State = "", Note = "", Installed = "";
    public bool Enabled, Problem;
    public long Size;
    public List<string> Problems = new List<string>(), Needs = new List<string>(), Shares = new List<string>();
    public List<string> Warnings = new List<string>(), Conflicts = new List<string>();
    public List<ModOption> Options = new List<ModOption>();
    public bool CanUp, CanDown;
    public int ShareCount;                                    // all the others in its file (Shares lists the first few)

    // the others in its file, as a phrase: "A and B", "A, B and 12 more"
    public string SharesText()
    {
        string s = string.Join(ModsText.And, Shares.ToArray());
        return ShareCount > Shares.Count ? s + string.Format(ModsText.AndMore, ShareCount - Shares.Count) : s;
    }
}

// one option of a Quest mod (on/off), as gui.py lists it
internal sealed class ModOption
{
    public string Id = "", Name = "", Description = "", Why = "";
    public bool On, Available;
}

internal sealed class ModsView : Panel
{
    static readonly Color Bg = Color.FromArgb(43, 43, 43), Panel_ = Color.FromArgb(60, 60, 60), Edge = Color.FromArgb(98, 98, 98);
    static readonly Color Ink = Color.FromArgb(236, 236, 236), Soft = Color.FromArgb(206, 206, 206), Dim = Color.FromArgb(150, 150, 150);
    static readonly Color ListBg = Color.FromArgb(34, 34, 34), RowOn = Color.FromArgb(62, 62, 62), Amber = Color.FromArgb(240, 180, 70);
    static readonly Color Accent = Color.FromArgb(228, 228, 228), AccentOver = Color.White, OnAccent = Color.FromArgb(30, 30, 30);
    const int Left_ = 32, Wide = 560 - 2 * Left_, RowH = 26;
    public const int H = 428;                   // the page's height (the window grows to it, as for the Saves page)

    readonly float scale;
    readonly Label title, empty, detailHead, status;
    readonly RichTextBox details;               // below the list: every line about the selected mod, scrolling when long
    readonly CheckBox master;
    readonly Panel frame;
    readonly ListBox list;
    readonly Button install, uninstall, open, back, up, down;
    readonly Label orderLine;
    readonly FlowLayoutPanel optionsPanel;
    readonly Font nameFont, smallFont, tagFont;
    readonly List<ModItem> items = new List<ModItem>();
    readonly ToolTip tip = new ToolTip { InitialDelay = 300, AutoPopDelay = 30000 };
    bool settling, busy, on, questAvailable = true;

    public Action<string, bool> Toggle;          // a row's box: the mod's id, on or off
    public Action<bool> Switch;                  // the master switch
    public Action InstallFiles, OpenFolder, Back;
    public Action<string> Uninstall;             // the selected mod's id (Retubed.cs asks first)
    public Action Selected;                      // tests: a picture of what selecting shows
    public Action<string, string> MoveMod;          // a Quest mod's id, "up" or "down"
    public Action<string, string, bool> Option;  // a Quest mod's id, an option's id, on or off

    public ModsView(float scale)
    {
        this.scale = scale;
        BackColor = Bg;
        ForeColor = Ink;
        nameFont = new Font("Segoe UI", 9.5f);
        smallFont = new Font("Segoe UI", 8.5f);
        tagFont = new Font("Segoe UI", 7.5f);

        title = Text_(ModsText.Title, new Font("Segoe UI Semibold", 20f), Ink, Left_, 14, 200, 42);
        master = new CheckBox
        {
            Text = ModsText.Switch, Font = new Font("Segoe UI", 10f), ForeColor = Soft, BackColor = Bg, AutoSize = true,
            Cursor = Cursors.Hand, FlatStyle = FlatStyle.Flat, Top = S(26),
        };
        master.FlatAppearance.BorderColor = Edge;
        master.FlatAppearance.CheckedBackColor = Panel_;
        master.FlatAppearance.MouseOverBackColor = Panel_;
        master.CheckedChanged += (s, e) => { if (!settling && Switch != null) Switch(master.Checked); };
        Controls.Add(master);

        // the list: a thin frame around an owner-drawn list box (rows with a box, the name, version, state and kind)
        frame = new Panel { BackColor = Edge, Bounds = new Rectangle(S(Left_), S(62), S(Wide), S(RowH * 6 + 2)), Padding = new Padding(1) };
        list = new ListBox
        {
            Font = nameFont, DrawMode = DrawMode.OwnerDrawFixed, BorderStyle = BorderStyle.None, BackColor = ListBg,
            ForeColor = Ink, Dock = DockStyle.Fill, IntegralHeight = false,
        };
        list.ItemHeight = S(RowH);                       // after the font, which would set it again
        list.DrawItem += DrawRow;
        list.MouseDown += (s, e) =>
        {
            int i = list.IndexFromPoint(e.Location);
            if (i >= 0 && i < items.Count && e.Button == MouseButtons.Left && e.X < S(30)) Flip(items[i]);
        };
        list.SelectedIndexChanged += (s, e) => { ShowDetails(); if (Selected != null && !settling) Selected(); };
        list.KeyDown += (s, e) =>
        {
            ModItem it = Current;
            if (it == null || busy) return;
            if (e.KeyCode == Keys.Space) { e.SuppressKeyPress = true; Flip(it); }
            else if ((e.Control || e.Alt) && (e.KeyCode == Keys.Up || e.KeyCode == Keys.Down))
            {
                e.SuppressKeyPress = e.Handled = true;              // the selection stays where it is
                bool upward = e.KeyCode == Keys.Up;
                if (MoveMod != null && (upward ? it.CanUp : it.CanDown)) MoveMod(it.Id, upward ? "up" : "down");
            }
            else if (e.KeyCode == Keys.Delete && Uninstall != null) { e.SuppressKeyPress = true; Uninstall(it.Id); }
        };
        frame.Controls.Add(list);
        Controls.Add(frame);
        empty = new Label
        {
            Text = ModsText.Empty,
            Font = new Font("Segoe UI", 9.5f), ForeColor = Dim, BackColor = ListBg, TextAlign = ContentAlignment.MiddleCenter,
            Dock = DockStyle.Fill, UseMnemonic = false, Visible = false, Padding = new Padding(S(24), 0, S(24), 0),
        };
        frame.Controls.Add(empty);
        empty.BringToFront();

        // below the list: what the selected mod is (with Up and Down at the right for a Quest mod), the order rule (two
        // lines), everything said about it (problems, who wins, warnings, its description: a line each, scrolling), its
        // options, then the buttons
        detailHead = Text_("", smallFont, Dim, Left_ + 1, 226, Wide, 18);
        detailHead.AutoEllipsis = true;
        up = SmallButton(ModsText.MoveUp, Left_ + Wide - 114, () => { ModItem it = Current; if (it != null && MoveMod != null) MoveMod(it.Id, "up"); });
        down = SmallButton(ModsText.MoveDown, Left_ + Wide - 56, () => { ModItem it = Current; if (it != null && MoveMod != null) MoveMod(it.Id, "down"); });
        orderLine = Text_(ModsText.OrderRule, smallFont, Dim, Left_ + 1, 248, Wide, 32);
        details = new RichTextBox
        {
            ReadOnly = true, BorderStyle = BorderStyle.None, BackColor = Bg, ForeColor = Soft, Font = new Font("Segoe UI", 9f),
            ScrollBars = RichTextBoxScrollBars.Vertical, DetectUrls = false, TabStop = false, WordWrap = true,
            Bounds = new Rectangle(S(Left_ + 1), S(248), S(Wide - 1), S(102)), Cursor = Cursors.Default,
        };
        Controls.Add(details);
        // a Quest mod's options: a box each, under its text (it scrolls when there are more than fit)
        optionsPanel = new FlowLayoutPanel
        {
            BackColor = Bg, AutoScroll = true, WrapContents = true, FlowDirection = FlowDirection.LeftToRight, Visible = false,
            Bounds = new Rectangle(S(Left_), S(324), S(Wide), S(26)), Margin = new Padding(0), Padding = new Padding(0),
        };
        Controls.Add(optionsPanel);

        int x = S(Left_);
        install = MakeButton(ModsText.Install, true, ref x, () => { if (InstallFiles != null) InstallFiles(); });
        uninstall = MakeButton(ModsText.Uninstall, false, ref x, () => { ModItem it = Current; if (it != null && Uninstall != null) Uninstall(it.Id); });
        open = MakeButton(ModsText.OpenFolder, false, ref x, () => { if (OpenFolder != null) OpenFolder(); });
        back = MakeButton(ModsText.Back, false, ref x, () => { if (Back != null) Back(); });
        status = Text_("", new Font("Segoe UI", 9f), Dim, Left_ + 1, 402, Wide, 20);
        status.AutoEllipsis = true;
        Show_();
    }

    int S(float v) { return (int)Math.Round(v * scale); }

    Label Text_(string text, Font font, Color color, int x, int y, int w, int h)
    {
        var l = new Label
        {
            Text = text, Font = font, ForeColor = color, BackColor = Bg, AutoSize = false, UseMnemonic = false,
            Bounds = new Rectangle(S(x), S(y), S(w), S(h)),
        };
        Controls.Add(l);
        return l;
    }

    Button SmallButton(string text, int x, Action act)
    {
        var b = new Button
        {
            Text = text, FlatStyle = FlatStyle.Flat, Font = smallFont, Bounds = new Rectangle(S(x), S(223), S(54), S(22)),
            Cursor = Cursors.Hand, UseVisualStyleBackColor = false, BackColor = Panel_, ForeColor = Ink, Visible = false,
        };
        b.FlatAppearance.BorderColor = Edge;
        b.FlatAppearance.MouseOverBackColor = Color.FromArgb(76, 76, 76);
        b.FlatAppearance.MouseDownBackColor = Color.FromArgb(50, 50, 50);
        b.Click += (s, e) => { if (!busy) act(); };
        tip.SetToolTip(b, ModsText.MoveTip);
        Controls.Add(b);
        return b;
    }

    Button MakeButton(string text, bool primary, ref int x, Action act)
    {
        var b = new Button
        {
            Text = text, FlatStyle = FlatStyle.Flat, Font = new Font("Segoe UI Semibold", 10f), Height = S(38), Top = S(356),
            Cursor = Cursors.Hand, UseVisualStyleBackColor = false, BackColor = primary ? Accent : Panel_, ForeColor = primary ? OnAccent : Ink,
        };
        b.Width = Math.Max(S(84), TextRenderer.MeasureText(text, b.Font).Width + S(22));
        b.Left = x;
        x += b.Width + S(8);
        b.FlatAppearance.BorderSize = primary ? 0 : 1;
        b.FlatAppearance.BorderColor = Edge;
        b.FlatAppearance.MouseOverBackColor = primary ? AccentOver : Color.FromArgb(76, 76, 76);
        b.FlatAppearance.MouseDownBackColor = primary ? Accent : Color.FromArgb(50, 50, 50);
        b.Click += (s, e) => { if (!busy) act(); };
        Controls.Add(b);
        return b;
    }

    // ------------------------------------------------------------------------------------------------ what it shows
    static T Get<T>(IDictionary d, string key, T fallback)
    {
        if (d == null || !d.Contains(key) || d[key] == null) return fallback;
        try { return (T)Convert.ChangeType(d[key], typeof(T)); } catch (Exception) { return fallback; }
    }

    static List<string> Strings(IDictionary d, string key)
    {
        var list = new List<string>();
        var e = d != null && d.Contains(key) ? d[key] as IEnumerable : null;
        if (e != null && !(d[key] is string)) foreach (object o in e) if (o != null) list.Add(o.ToString());
        return list;
    }

    public ModItem Current { get { int i = list.SelectedIndex; return i >= 0 && i < items.Count ? items[i] : null; } }
    public bool IsBusy { get { return busy; } }
    public int Count { get { return items.Count; } }

    // the result of any gui.py mods command: "mods" (the switch, ...) and "items" (the list). The selection stays on
    // the same mod; select: another mod's id to select instead
    public void Fill(IDictionary res, string select = null)
    {
        if (res == null) return;
        IDictionary m = res.Contains("mods") ? res["mods"] as IDictionary : null;
        if (m != null) { on = Get(m, "on", false); questAvailable = Get(m, "quest_available", true); }
        var list_ = res.Contains("items") ? res["items"] as IEnumerable : null;
        if (list_ == null) { Show_(); return; }
        string keep = select ?? (Current != null ? Current.Id : null);
        items.Clear();
        foreach (object o in list_)
        {
            var d = o as IDictionary;
            if (d == null) continue;
            var it = new ModItem
            {
                Id = Get(d, "id", ""), Kind = Get(d, "kind", ""), Type = Get(d, "type", ""), Name = Get(d, "name", ""),
                Version = Get(d, "version", ""), Author = Get(d, "author", ""), Description = Get(d, "description", ""),
                State = Get(d, "state", ""), Note = Get(d, "note", ""), Installed = Get(d, "installed", ""), Enabled = Get(d, "enabled", false),
                Size = Get(d, "size", 0L), Problems = Strings(d, "problems"), Needs = Strings(d, "needs"), Shares = Strings(d, "shares"),
            };
            it.Problem = it.Problems.Count > 0;
            it.Warnings = Strings(d, "warnings");
            it.Conflicts = Strings(d, "conflicts");
            it.CanUp = Get(d, "can_up", false);
            it.CanDown = Get(d, "can_down", false);
            it.ShareCount = Get(d, "share_count", it.Shares.Count);
            var opts = d.Contains("options") ? d["options"] as IEnumerable : null;
            if (opts != null)
                foreach (object x in opts)
                {
                    var od = x as IDictionary;
                    if (od == null) continue;
                    it.Options.Add(new ModOption
                    {
                        Id = Get(od, "id", ""), Name = Get(od, "name", ""), Description = Get(od, "description", ""),
                        Why = Get(od, "why", ""), On = Get(od, "on", false), Available = Get(od, "available", true),
                    });
                }
            items.Add(it);
        }
        Show_(keep);
    }

    void Show_(string keep = null)
    {
        settling = true;
        master.Checked = on;
        master.Left = S(Left_ + Wide) - master.PreferredSize.Width;
        list.BeginUpdate();
        list.Items.Clear();
        foreach (ModItem it in items) list.Items.Add(it.Name);
        list.EndUpdate();
        int at = keep == null ? -1 : items.FindIndex(i => i.Id == keep);
        list.SelectedIndex = at;
        empty.Visible = items.Count == 0;
        settling = false;
        ShowDetails();
        Enable();
    }

    public bool Select(string id)
    {
        int at = items.FindIndex(i => i.Id == id);
        if (at < 0) at = items.FindIndex(i => i.Id.EndsWith(":" + id, StringComparison.OrdinalIgnoreCase));
        if (at < 0) return false;
        list.SelectedIndex = at;
        return true;
    }

    public ModItem Find(string id)
    {
        ModItem it = items.Find(i => i.Id == id);
        return it ?? items.Find(i => i.Id.EndsWith(":" + id, StringComparison.OrdinalIgnoreCase));
    }

    public void Busy(bool now, string text = null)
    {
        busy = now;
        if (text != null) Say(text);
        Enable();
        list.Invalidate();
    }

    // the line under the buttons: always one line. Several lines (an install of many files) are said in short, unless
    // summary is given; every line is in the tooltip (and in Details, where the window logs what gui.py said)
    public void Say(string text, string summary = null)
    {
        var lines = new List<string>();
        foreach (string l in (text ?? "").Split('\n')) if (l.Trim().Length > 0) lines.Add(l.Trim());
        status.Text = summary ?? (lines.Count == 0 ? "" : lines.Count == 1 ? lines[0] : string.Format(ModsText.StatusMore, lines[0], lines.Count - 1));
        tip.SetToolTip(status, lines.Count > 1 || summary != null ? string.Join("\n", lines.ToArray()) : "");
    }

    void Enable()
    {
        list.Enabled = master.Enabled = install.Enabled = open.Enabled = back.Enabled = !busy;
        uninstall.Enabled = !busy && Current != null;
        ModItem it = Current;
        up.Enabled = !busy && it != null && it.CanUp;
        down.Enabled = !busy && it != null && it.CanDown;
        optionsPanel.Enabled = !busy;
    }

    static string KindText(ModItem it)
    {
        // only what the row's small label does not say already
        if (it.Kind == "quest") return it.Type == "hdog" ? ModsText.KindModule : "";
        return it.Type == "patcher" ? ModsText.KindPatcher : it.Type == "library" ? ModsText.KindLibrary : "";
    }

    void ShowDetails()
    {
        ModItem it = Current;
        bool quest = it != null && it.Kind == "quest" && items.FindAll(i => i.Kind == "quest").Count > 1;
        bool opts = it != null && it.Options.Count > 0;
        orderLine.Visible = up.Visible = down.Visible = quest;
        detailHead.Width = S(quest ? Wide - 124 : Wide);
        int top = quest ? 282 : 248, bottom = opts ? 320 : 350;
        details.Bounds = new Rectangle(S(Left_ + 1), S(top), S(Wide - 1), S(bottom - top));
        optionsPanel.Visible = opts;
        FillOptions(it);
        Enable();
        details.Clear();
        if (it == null)
        {
            detailHead.Text = "";
            return;
        }
        detailHead.Text = it.Author.Length > 0 ? string.Format(ModsText.By, it.Author) : "";
        if (KindText(it).Length > 0) Write(KindText(it), Dim);
        // a line each: its problems (amber), what the list's short state stands for, who wins where it meets another mod,
        // the compile's warnings, then what it is; nothing is cut off (the box scrolls)
        foreach (string p in it.Problems) Write(p, Amber);
        if (it.Note.Length > 0) Write(it.Note, Ink);
        foreach (string c in it.Conflicts) Write(c, Ink);
        foreach (string w in it.Warnings) Write(w, Ink);
        if (it.Description.Length > 0) Write(it.Description, Soft);
        else if (details.TextLength == 0) Write(ModsText.NoDescription, Dim);
        if (it.Shares.Count > 0) Write(string.Format(ModsText.SharesFile, it.SharesText()).Trim(), Soft);
        details.SelectionStart = 0;
        details.ScrollToCaret();
    }

    // one line of the box below the list, in its color
    void Write(string text, Color color)
    {
        if (details.TextLength > 0) details.AppendText("\n");
        details.SelectionStart = details.TextLength;
        details.SelectionLength = 0;
        details.SelectionColor = color;
        details.AppendText(text);
        details.SelectionColor = details.ForeColor;
    }

    // the selected Quest mod's options as boxes: the mod's own names; its descriptions, and why one cannot be used or does
    // not fit this game build, in their tooltips (one that does not fit is amber)
    string optionsOf;
    void FillOptions(ModItem it)
    {
        string key = it == null ? "" : it.Id + "|" + string.Join(",", it.Options.ConvertAll(o => o.Id + (o.On ? "1" : "0") + o.Why).ToArray());
        if (key == optionsOf) return;
        optionsOf = key;
        optionsPanel.SuspendLayout();
        foreach (Control c in optionsPanel.Controls) c.Dispose();
        optionsPanel.Controls.Clear();
        if (it != null)
            foreach (ModOption o in it.Options)
            {
                var box = new CheckBox
                {
                    Text = o.Name, Checked = o.On, Enabled = o.Available, AutoSize = true, Font = new Font("Segoe UI", 9f),
                    ForeColor = o.Why.Length > 0 ? Amber : Soft, BackColor = Bg, FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand,
                    Margin = new Padding(0, 0, S(14), 0), UseMnemonic = false,
                };
                box.FlatAppearance.BorderColor = Edge;
                box.FlatAppearance.CheckedBackColor = Panel_;
                box.FlatAppearance.MouseOverBackColor = Panel_;
                string tipText = (o.Description + (o.Why.Length > 0 ? (o.Description.Length > 0 ? " " : "") + o.Why : "")).Trim();
                tip.SetToolTip(box, tipText);
                string id = it.Id, opt = o.Id;
                box.CheckedChanged += (s, e) => { if (!busy && Option != null) Option(id, opt, ((CheckBox)s).Checked); };
                optionsPanel.Controls.Add(box);
            }
        optionsPanel.ResumeLayout();
    }

    void Flip(ModItem it)
    {
        if (busy || Toggle == null) return;
        Toggle(it.Id, !it.Enabled);
    }

    // ------------------------------------------------------------------------------------------------ one row
    void DrawRow(object sender, DrawItemEventArgs e)
    {
        if (e.Index < 0 || e.Index >= items.Count) return;
        ModItem it = items[e.Index];
        Graphics g = e.Graphics;
        Rectangle r = e.Bounds;
        bool sel = (e.State & DrawItemState.Selected) != 0;
        using (var b = new SolidBrush(sel ? RowOn : ListBg)) g.FillRectangle(b, r);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        // the box
        int box = S(14), bx = r.X + S(9), by = r.Y + (r.Height - box) / 2;
        var br = new Rectangle(bx, by, box, box);
        using (var b = new SolidBrush(it.Enabled ? Panel_ : ListBg)) g.FillRectangle(b, br);
        using (var p = new Pen(it.Enabled ? Soft : Edge, 1f)) g.DrawRectangle(p, br);
        if (it.Enabled)
            using (var p = new Pen(Ink, Math.Max(1.6f, scale * 1.8f)))
                g.DrawLines(p, new[] { new PointF(bx + box * 0.22f, by + box * 0.52f), new PointF(bx + box * 0.42f, by + box * 0.74f), new PointF(bx + box * 0.80f, by + box * 0.28f) });
        g.SmoothingMode = SmoothingMode.None;
        var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis;
        // the kind, a small label at the right
        string kind = it.Kind == "quest" ? ModsText.TagQuest : ModsText.TagBepInEx;
        Size ks = TextRenderer.MeasureText(kind, tagFont);
        var tag = new Rectangle(r.Right - S(8) - ks.Width - S(6), r.Y + (r.Height - S(16)) / 2, ks.Width + S(6), S(16));
        using (var p = new Pen(Edge, 1f)) g.DrawRectangle(p, tag);
        TextRenderer.DrawText(g, kind, tagFont, tag, Dim, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine);
        // the state, before it
        int stateRight = tag.Left - S(10), stateW = 0;
        if (it.State.Length > 0)
        {
            stateW = Math.Min(S(190), TextRenderer.MeasureText(it.State, smallFont).Width + S(2));
            TextRenderer.DrawText(g, it.State, smallFont, new Rectangle(stateRight - stateW, r.Y, stateW, r.Height),
                                  it.Problem ? Amber : Dim, flags | TextFormatFlags.Right);
        }
        // the name and its version
        int x = r.X + S(32), right = stateRight - stateW - S(10);
        string ver = it.Version.Length > 0 ? string.Format(ModsText.Version, it.Version) : ModsText.NoVersion;
        int vw = TextRenderer.MeasureText(ver, smallFont).Width;
        int nw = Math.Min(TextRenderer.MeasureText(it.Name, nameFont).Width, Math.Max(S(40), right - x - vw - S(6)));
        TextRenderer.DrawText(g, it.Name, nameFont, new Rectangle(x, r.Y, nw, r.Height), it.Enabled ? Ink : Dim, flags);
        TextRenderer.DrawText(g, ver, smallFont, new Rectangle(x + nw + S(4), r.Y, Math.Max(0, right - x - nw - S(4)), r.Height), Dim, flags);
    }
}
