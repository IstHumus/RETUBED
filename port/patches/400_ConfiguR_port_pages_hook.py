"""ConfiguR: a hook for port-added Configure pages (the PC "Recomp" page). RUNTIME, PORT - not recovered code; the
Quest build has no such hook and no such page.

What the game does (recovered source, port/src/Footlong/Footlong/VendOS/ConfiguR/ConfiguR.cs, v200584):
* Opened() instantiates one `_tabButton` per Settings.I.settingsCatogories entry into `_buttonContainer` (a
  VerticalLayoutGroup in a ScrollRect: Hub Scene/VendoMK1/VendOS/Apps/ConfiguR/Buttons/Viewport/Content), sets its
  TMP label to the category name and wires onClick to VendOS.NavigateAppState(this, new SettingsAppState(key)).
* DoInitialize instantiates one row per setting from the `_vendOSToggle` / `_freeVendOSSlider` /
  `_fixedVendOSSlider` / `_settingButton` prefabs into `_inputContainer` (a GridLayoutGroup in a ScrollRect) and
  records it in `_tabInputs[categoryKey]`; its callback then runs LoadTab(_homeCat), which shows the rows of one key.
* ApplyState(SettingsAppState) -> LoadTab(key) once initialized.

The hook (this patch): ConfiguR raises `PortPagesRequested(this)` in the DoInitialize callback, after every game tab
and row exists and before LoadTab(_homeCat), so a port page's tab button is appended after the game's last category
(last in the list) and its rows after the game's rows. PortAddPage / PortAddRow do for a port page exactly what
Opened / DoInitialize do for a category (same prefabs, same containers, same _tabs / _tabInputs bookkeeping, same
navigation), so the page looks and behaves like the game's own. The accessors expose the row prefabs and state to
the kit (PortTest.Game has no TextMeshPro reference; the tab label is set here). A failing subscriber is logged and
does not stop the game's page set-up.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 400
TAG = f'// PORT (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/VendOS/ConfiguR/ConfiguR.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

OLD_CB = '\t\t\t\t\t\t\tLoadTab(_homeCat);\n'
NEW_CB = f'\t\t\t\t\t\t\tPortRaisePagesRequested(); {TAG}: port-added pages (Recomp), after the game\'s tabs and rows\n' + OLD_CB
OLD_M = '\t\tprivate void CommitChange(string id)\n'
NEW_M = f'''		{TAG}: port-added Configure pages (the PC "Recomp" page, kit RecompPage). Not in the Quest build.
		public static event Action<ConfiguR> PortPagesRequested; {TAG}

		public FreeVendOSSlider PortFreeSliderPrefab => _freeVendOSSlider; {TAG}

		public FixedVendOSSlider PortFixedSliderPrefab => _fixedVendOSSlider; {TAG}

		public VendOSToggle PortTogglePrefab => _vendOSToggle; {TAG}

		public Button PortSettingButtonPrefab => _settingButton; {TAG}

		public Transform PortInputContainer => _inputContainer; {TAG}

		public Transform PortButtonContainer => _buttonContainer; {TAG}

		public string PortCurrentTab => _currentTab; {TAG}

		public string PortHomeTab => _homeCat; {TAG}

		public bool PortInitialized => _initializationState == InitializationState.Initialized; {TAG}

		public IReadOnlyDictionary<string, Button> PortTabs => _tabs; {TAG}

		public IReadOnlyCollection<GameObject> PortTabRows(string key) {TAG}
		{{
			return _tabInputs.TryGetValue(key, out HashSet<GameObject> rows) ? rows : null;
		}}

		{TAG}: a tab like Opened() makes for a settings category, appended after the existing ones
		public Button PortAddPage(string key, string displayName)
		{{
			if (_tabs.TryGetValue(key, out Button existing))
			{{
				return existing;
			}}
			Button button = UnityEngine.Object.Instantiate(_tabButton, _buttonContainer);
			button.transform.SetAsLastSibling();
			TMP_Text label = button.transform.GetComponentInChildren<TMP_Text>();
			if (label != null)
			{{
				label.text = displayName;
			}}
			button.onClick.AddListener(() =>
			{{
				this.VendOS.NavigateAppState(this, new SettingsAppState(key));
			}});
			_tabs.Add(key, button);
			if (!_tabInputs.ContainsKey(key))
			{{
				_tabInputs.Add(key, new HashSet<GameObject>());
			}}
			return button;
		}}

		{TAG}: a row like DoInitialize makes (same prefab, same container, shown with its tab)
		public T PortAddRow<T>(string key, T prefab) where T : Component
		{{
			T row = UnityEngine.Object.Instantiate(prefab, _inputContainer);
			if (!_tabInputs.TryGetValue(key, out HashSet<GameObject> rows))
			{{
				rows = new HashSet<GameObject>();
				_tabInputs.Add(key, rows);
			}}
			rows.Add(row.gameObject);
			row.gameObject.SetActive(key == _currentTab);
			return row;
		}}

		private void PortRaisePagesRequested() {TAG}
		{{
			Action<ConfiguR> hook = PortPagesRequested;
			if (hook == null)
			{{
				return;
			}}
			foreach (Delegate d in hook.GetInvocationList())
			{{
				try
				{{
					((Action<ConfiguR>)d)(this);
				}}
				catch (Exception ex)
				{{
					UnityEngine.Debug.LogException(ex, this);
				}}
			}}
		}}

''' + OLD_M

for old, what in ((OLD_CB, 'init callback LoadTab(_homeCat)'), (OLD_M, 'CommitChange')):
    if s.count(old) != 1:
        raise SystemExit(f'{N}: {what} anchor found {s.count(old)} times (expected 1)')
s = s.replace(OLD_CB, NEW_CB).replace(OLD_M, NEW_M)
write(P, s)
print(f'{N}: ConfiguR raises PortPagesRequested after its own tabs and rows (+ PortAddPage / PortAddRow)')
