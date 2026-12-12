"""AutoStoreLooseItems: the Hub's loose-item autosave, its restore and its clear, re-lifted (see port/REPAIRS.md #161).
RUNTIME. After 087.

The three methods fetch the profile's AutosaveData with the generic virtual interface call
ISaveDataScope.GetOrCreateComponent<T>(AutosaveDataLocation.Namespace, .Name) ("footlong.base" / "HubItemsAutosave").
#087 typed that call, but Rewind had already lowered the access to the result's only own field, AutosaveData.objectStates
(+0x28; rewind_dump/dump.cs, TypeDefIndex 618), to raw loads and stores, which threw:
* Autosave (0x4C62440): `if (hasStored) return;` (+0x20), the component, `str x1, [x0, #0x28]!` of
  SerializeLooseItems() (0x4C62574 / 0x4C62584), then the tail call VersionedJsonSaveComponent::SetDirtyAndSave
  (0x4C625A0). SerializeLooseItems ignores its receiver and the compiler left the component in x0 for it (Rewind
  wrote `t13.SerializeLooseItems()`); the C# call is this.SerializeLooseItems().
* ClearAutosave (0x4C62954): the component, `str xzr, [x0, #0x28]!` (0x4C62A74), SetDirtyAndSave (0x4C62A90).
* RestoreAutosave (0x4C622C0): `ldr x8, [x0, #0x28]; cbz x8` (0x4C623E4 / 0x4C623EC); when set,
  Singleton<InventoryManager>.I.DumpInInventory(objectStates) (field re-read at 0x4C62404, the IEnumerable overload
  0x4CDCB44 at 0x4C6240C), then the tail call ClearAutosave (0x4C6241C).
The dead interface-dispatch scaffolding #087 left goes with the old bodies. Start, OnApplicationPause, OnDestroy,
SerializeLooseItems, StoreLooseItems and AppFocusChanged were checked against 0x4C621BC / 0x4C62434 / 0x4C625A8 /
0x4C626A4 / 0x4C628E0 / 0x4C62A98 and are unchanged.
Effect: Start threw in RestoreAutosave (loose Hub items saved by a focus loss / pause were never put back into the
inventory), StoreLooseItems threw in ClearAutosave before it dumped the loose items into the inventory on scene exit, and
the autosave on focus loss / pause threw before writing.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

P = 'Footlong/Footlong/AutoStoreLooseItems.cs'
if not os.path.exists(path(P)):
    print('161: Footlong not in tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #161)'
if _resolve(s, TAG) in s:
    print('161: already applied'); sys.exit(0)

for marker in (_anchor('A1:133:1:20:48:9869b36af7335cd7:9869b36af7335cd73d8a01e6:3687d733416d5cb468b1d81d'), _anchor('A1:171:1:20:25:527440ea33b9d473:527440ea33b9d47313b4e5b1:3e8fea02e9de6ce9dc529010'), '__load8((t13 + 40L))'):  # anchor: 1 line(s) of AutoStoreLooseItems.cs, AutosaveData.Autosave; 1 line(s) of AutoStoreLooseItems.cs, AutosaveData.ClearAutosave
    if _resolve(s, marker) not in s: raise SystemExit(f'161: placeholder {marker!r} not found')

s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:91:1:2:23:e237a5c6c0ab884e:e237a5c6c0ab884eaf73f0f3:a8c1b9575852c48d6d23c201'))), f'''		private void Autosave()
		{{
			{TAG}: re-lifted from the machine code (0x4C62440)
			if (hasStored)
			{{
				return;
			}}
			AutosaveData autosaveData = SaveManager.CurrentProfile.GetOrCreateComponent<AutosaveData>(AutosaveDataLocation.Namespace, AutosaveDataLocation.Name);
			autosaveData.objectStates = SerializeLooseItems(); {TAG}: str x1, [x0, #0x28]
			autosaveData.SetDirtyAndSave();
		}}
''')  # anchor: 1 line(s) of AutoStoreLooseItems.cs, AutosaveData.Autosave
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:137:1:2:28:0a521e8df8675175:0a521e8df86751752d026bc2:004c407ce6f5d2fa9b62366c'))), f'''		private void ClearAutosave()
		{{
			{TAG}: re-lifted from the machine code (0x4C62954)
			AutosaveData autosaveData = SaveManager.CurrentProfile.GetOrCreateComponent<AutosaveData>(AutosaveDataLocation.Namespace, AutosaveDataLocation.Name);
			autosaveData.objectStates = null; {TAG}: str xzr, [x0, #0x28]
			autosaveData.SetDirtyAndSave();
		}}
''')  # anchor: 1 line(s) of AutoStoreLooseItems.cs, AutosaveData.ClearAutosave
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:180:1:2:30:06028b7577d69b79:06028b7577d69b795329f142:f974dbff4d416ab6e765a56c'))), f'''		private void RestoreAutosave()
		{{
			{TAG}: re-lifted from the machine code (0x4C622C0)
			AutosaveData autosaveData = SaveManager.CurrentProfile.GetOrCreateComponent<AutosaveData>(AutosaveDataLocation.Namespace, AutosaveDataLocation.Name);
			if (autosaveData.objectStates != null) {TAG}: ldr x8, [x0, #0x28]
			{{
				Singleton<InventoryManager>.I.DumpInInventory((IEnumerable<CompoundObjectState>)autosaveData.objectStates);
				ClearAutosave();
			}}
		}}
''')  # anchor: 1 line(s) of AutoStoreLooseItems.cs, AutosaveData.RestoreAutosave
write(P, s)
left = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', s))
print(f'161: AutoStoreLooseItems Autosave / ClearAutosave / RestoreAutosave re-lifted (objectStates +0x28); placeholders left: {left}')
