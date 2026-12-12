"""HubPlayerStateSaver: save, clear and restore of the Hub player state, re-lifted (see port/REPAIRS.md #160). RUNTIME.
After 087.

The three methods fetch the profile's SavedPlayerHubState with the generic virtual interface call
ISaveDataScope.GetOrCreateComponent<T>(PlayerStateSaveLocation.Namespace, .Name) ("footlong.base" / "PlayerHubState").
#087 typed that call, but Rewind had already lowered the access to the result's only own field,
SavedPlayerHubState.<PlayerState>k__BackingField (+0x28; rewind_dump/dump.cs, TypeDefIndex 623; the auto-property's
get / set are inlined), to raw loads and stores, which threw:
* SaveHubPlayerState (0x4C6308C): `if (Singleton<Player>.I == null) return;` (Object::op_Equality, 0x4C63124), the
  component, `str x1, [x0, #0x28]!` of Player::SaveState(false) (0x4C63228 / 0x4C63238), then the tail call
  VersionedJsonSaveComponent::SetDirtyAndSave (0x4C63254).
* ClearHubPlayerState (0x4C63360): the component, `str xzr, [x0, #0x28]!` (0x4C63480), SetDirtyAndSave (0x4C6349C).
* RestoreHubPlayerState (0x4C634A4): `ldr x8, [x0, #0x28]; cbz x8` (0x4C635CC / 0x4C635D4); when set,
  Singleton<Player>.I.RestoreState(component.PlayerState) (field re-read at 0x4C635EC, Player::RestoreState at
  0x4C635F4) and restoredHubPlayerState = true; otherwise false (`strb w8, [x19]` with w8 = the null field).
The dead interface-dispatch scaffolding #087 left (`if (true) goto ...` over an `__undefined()` search) goes with the
old bodies. Start / OnDestroy / OnApplicationFocus / OnApplicationPause / BeforeSceneExit were checked against
0x4C62F20 / 0x4C62FA0 / 0x4C63020 / 0x4C6325C / 0x4C632C8 and are unchanged.
Effect: the Hub player's wearables, pockets, held items, status effects and health came back on PC never - Player.Start
threw in RestoreHubPlayerState, and leaving the Hub (or losing focus) threw before anything was written.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

P = 'Footlong/Footlong/HubPlayerStateSaver.cs'
if not os.path.exists(path(P)):
    print('160: Footlong not in tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #160)'
if _resolve(s, TAG) in s:
    print('160: already applied'); sys.exit(0)

for sig, marker in ((r'private static void SaveHubPlayerState\(\)', _anchor('A1:105:1:42:43:bed69caccbb0bf21:bed69caccbb0bf21787305fd:758a3ee4c80a775d0b86b8ac')),  # anchor: 1 line(s) of HubPlayerStateSaver.cs, SavedPlayerHubState.SaveHubPlayerState
                    (r'public static void ClearHubPlayerState\(\)', _anchor('A1:143:1:20:25:527440ea33b9d473:527440ea33b9d47313b4e5b1:3e8fea02e9de6ce9dc529010')),  # anchor: 1 line(s) of AutoStoreLooseItems.cs, AutosaveData.ClearAutosave
                    (r'public void RestoreHubPlayerState\(out bool restoredHubPlayerState\)', '__load8((t14 + 40L))')):
    if s.count(_resolve(s, marker)) < 1: raise SystemExit(f'160: {sig}: placeholder {marker!r} not found')

s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:63:1:2:40:cd581a818e50c159:cd581a818e50c1591a364efe:c7cf295208d2d174f12b24e7'))), f'''		private static void SaveHubPlayerState()
		{{
			{TAG}: re-lifted from the machine code (0x4C6308C)
			if (Singleton<Player>.I == null)
			{{
				return;
			}}
			SavedPlayerHubState savedPlayerHubState = SaveManager.CurrentProfile.GetOrCreateComponent<SavedPlayerHubState>(PlayerStateSaveLocation.Namespace, PlayerStateSaveLocation.Name);
			savedPlayerHubState.PlayerState = Singleton<Player>.I.SaveState(false); {TAG}: str x1, [x0, #0x28]
			savedPlayerHubState.SetDirtyAndSave();
		}}
''')  # anchor: 1 line(s) of HubPlayerStateSaver.cs, SavedPlayerHubState.SaveHubPlayerState
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:109:1:2:40:48ba53271f7a56b1:48ba53271f7a56b14be507af:61e1d4612b0a432fcd7c823d'))), f'''		public static void ClearHubPlayerState()
		{{
			{TAG}: re-lifted from the machine code (0x4C63360)
			SavedPlayerHubState savedPlayerHubState = SaveManager.CurrentProfile.GetOrCreateComponent<SavedPlayerHubState>(PlayerStateSaveLocation.Namespace, PlayerStateSaveLocation.Name);
			savedPlayerHubState.PlayerState = null; {TAG}: str xzr, [x0, #0x28]
			savedPlayerHubState.SetDirtyAndSave();
		}}
''')  # anchor: 1 line(s) of HubPlayerStateSaver.cs, SavedPlayerHubState.ClearHubPlayerState
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:152:1:2:66:7fe05db2793605fe:7fe05db2793605fee20bf2f0:349de667be007f2322221ed9'))), f'''		public void RestoreHubPlayerState(out bool restoredHubPlayerState)
		{{
			{TAG}: re-lifted from the machine code (0x4C634A4)
			SavedPlayerHubState savedPlayerHubState = SaveManager.CurrentProfile.GetOrCreateComponent<SavedPlayerHubState>(PlayerStateSaveLocation.Namespace, PlayerStateSaveLocation.Name);
			if (savedPlayerHubState.PlayerState != null) {TAG}: ldr x8, [x0, #0x28]
			{{
				Singleton<Player>.I.RestoreState(savedPlayerHubState.PlayerState);
				restoredHubPlayerState = true;
			}}
			else
			{{
				restoredHubPlayerState = false;
			}}
		}}
''')  # anchor: 1 line(s) of HubPlayerStateSaver.cs, SavedPlayerHubState.RestoreHubPlayerState
write(P, s)
left = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', s))
print(f'160: HubPlayerStateSaver Save / Clear / RestoreHubPlayerState re-lifted (PlayerState +0x28); placeholders left: {left}')
