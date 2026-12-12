"""Facility: the run history and the in-progress run save data, re-lifted (see port/REPAIRS.md #164). RUNTIME. After 087.

Same cause as #160 / #161: the methods fetch their save component with the generic virtual interface call
ISaveDataScope.GetOrCreateComponent<T>(location.Namespace, .Name) (#087 typed it), but Rewind had lowered the access to
the component's only own field (+0x28, rewind_dump/dump.cs) to raw loads and stores:
RunHistorySaveData.<Runs>k__BackingField (List<HistoricRun>, TypeDefIndex 422; HistoricRun is a 24-byte struct, 421)
and InProgressRunSaveData.run (FacilityRun, 425). Location "footlong.base" / "FacilityRunHistory" and
"FacilityRunInProgress" (the static constructor).
* SaveRunHistory (0x507508C): `ldr x0, [x0, #0x28]` (0x50751BC), then List<HistoricRun>.Add inlined - _version++
  (+0x1C), the 24-byte copy of the argument (q0 = [x19], x10 = [x19+0x10]) into _items[_size++] when it fits
  (`smaddl x8, w9, #0x18` at 0x5075210), else AddWithResize (0x507524C) - then SetDirtyAndSave (0x5075258):
  `Runs.Add(run)`. Rewind rebuilt the element as `new HistoricRun(run.date, ...)` on the slow path only; the copy is the
  same bits, the argument is added as it is.
* ClearRunHistory (0x50761D4): List.Clear inlined (`stp wzr, w9, [x8, #0x18]`: _size = 0, _version + 1; HistoricRun holds
  no references, so no array clear) then SetDirtyAndSave (0x507631C).
* SaveInProgressRun (0x5076324): `run = Facility.Run` (the static auto-property's field, inlined: [klass+0xB8]+0 stored
  at +0x28, 0x5076480), then SaveImmediate (0x507649C).
* IsRunInProgress (0x50764A4): `run = component.run` (0x50765CC), returns component.run != null (re-read, `cset ne`).
* ClearInProgressRun (0x50765F4): `str xzr, [x0, #0x28]!` (0x5076714), SaveImmediate (0x5076730).
LoadRunHistory (0x50760B0) only tail-calls the fetch; its body is rewritten without #087's dead dispatch scaffolding.
Effect: every Facility run threw when it recorded its result or saved / cleared its in-progress state, the Hub's run
history panel threw on Clear, and IsRunInProgress (the continue-a-run check) threw.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

P = 'Footlong/Footlong/Facility.cs'
if not os.path.exists(path(P)):
    print('164: Footlong not in tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #164)'
if _resolve(s, TAG) in s:
    print('164: already applied'); sys.exit(0)
for marker in (_anchor('A1:1814:1:21:32:a0e4c1d2f315bd10:a0e4c1d2f315bd107612e7cb:c72c157e662530b6764ebdc8'), _anchor('A1:1863:1:20:24:7175229a4832431c:7175229a4832431ca8105e97:559f3d1150c990ea256d6e17'), _anchor('A1:1907:1:20:41:c8868103493f1f58:c8868103493f1f58ffc8e5fc:329d38d94ffa7c255c4ac307'),  # anchor: 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.SaveRunHistory; 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.ClearRunHistory; 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.SaveInProgressRun
               _anchor('A1:1950:1:3:59:915870825b479aab:915870825b479aabb1bccf0d:83a4a20b96474679f3af49bb'), _anchor('A1:1992:1:20:25:527440ea33b9d473:527440ea33b9d47313b4e5b1:3e8fea02e9de6ce9dc529010')):  # anchor: 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.IsRunInProgress; 1 line(s) of AutoStoreLooseItems.cs, AutosaveData.ClearAutosave
    if s.count(_resolve(s, marker)) != 1: raise SystemExit(f'164: placeholder {marker!r} x{s.count(_resolve(s, marker))}')

s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:1726:1:2:49:38f378dc192a3d2d:38f378dc192a3d2d57ffd727:d01dc4fb20d364143253dada'))), f'''		public static RunHistorySaveData LoadRunHistory()
		{{
			{TAG}: 0x50760B0 tail-calls the component fetch; #087's dead dispatch scaffolding dropped
			return SaveManager.CurrentProfile.GetOrCreateComponent<RunHistorySaveData>(RunHistorySaveDataLocation.Namespace, RunHistorySaveDataLocation.Name);
		}}
''')  # anchor: 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.LoadRunHistory
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:1766:1:2:50:e6afaca393c4bd82:e6afaca393c4bd8229522486:6c5276448de31a67e215b548'))), f'''		public static void SaveRunHistory(HistoricRun run)
		{{
			{TAG}: re-lifted from the machine code (0x507508C)
			RunHistorySaveData runHistorySaveData = SaveManager.CurrentProfile.GetOrCreateComponent<RunHistorySaveData>(RunHistorySaveDataLocation.Namespace, RunHistorySaveDataLocation.Name);
			runHistorySaveData.Runs.Add(run); {TAG}: ldr x0, [x0, #0x28]; List.Add inlined (24-byte copy)
			runHistorySaveData.SetDirtyAndSave();
		}}
''')  # anchor: 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.SaveRunHistory
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:1827:1:2:36:8963afef41ba7b3e:8963afef41ba7b3e75a19d9e:95096074305a7a9879741bdc'))), f'''		public static void ClearRunHistory()
		{{
			{TAG}: re-lifted from the machine code (0x50761D4)
			RunHistorySaveData runHistorySaveData = SaveManager.CurrentProfile.GetOrCreateComponent<RunHistorySaveData>(RunHistorySaveDataLocation.Namespace, RunHistorySaveDataLocation.Name);
			runHistorySaveData.Runs.Clear(); {TAG}: List.Clear inlined (_size = 0, _version + 1)
			runHistorySaveData.SetDirtyAndSave();
		}}
''')  # anchor: 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.ClearRunHistory
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:1873:1:2:38:1abd65497205346e:1abd65497205346eb90e4f3e:84bacf288b3f2042f5ca0207'))), f'''		public static void SaveInProgressRun()
		{{
			{TAG}: re-lifted from the machine code (0x5076324)
			InProgressRunSaveData inProgressRunSaveData = SaveManager.CurrentProfile.GetOrCreateComponent<InProgressRunSaveData>(InProgressRunSaveDataLocation.Namespace, InProgressRunSaveDataLocation.Name);
			inProgressRunSaveData.run = Run; {TAG}: str x1, [x0, #0x28]
			inProgressRunSaveData.SaveImmediate();
		}}
''')  # anchor: 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.SaveInProgressRun
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:1916:1:2:55:fe7b4ccff1161237:fe7b4ccff11612372f8183f8:9c8c140e6af0e35c0aa5653d'))), f'''		public static bool IsRunInProgress(out FacilityRun run)
		{{
			{TAG}: re-lifted from the machine code (0x50764A4)
			InProgressRunSaveData inProgressRunSaveData = SaveManager.CurrentProfile.GetOrCreateComponent<InProgressRunSaveData>(InProgressRunSaveDataLocation.Namespace, InProgressRunSaveDataLocation.Name);
			run = inProgressRunSaveData.run; {TAG}: ldr x1, [x0, #0x28]
			return inProgressRunSaveData.run != null;
		}}
''')  # anchor: 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.IsRunInProgress
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:1958:1:2:39:6e7c03585f6a6e49:6e7c03585f6a6e49ee9d82f9:70a734f03638548f3cd6bed3'))), f'''		public static void ClearInProgressRun()
		{{
			{TAG}: re-lifted from the machine code (0x50765F4)
			InProgressRunSaveData inProgressRunSaveData = SaveManager.CurrentProfile.GetOrCreateComponent<InProgressRunSaveData>(InProgressRunSaveDataLocation.Namespace, InProgressRunSaveDataLocation.Name);
			inProgressRunSaveData.run = null; {TAG}: str xzr, [x0, #0x28]
			inProgressRunSaveData.SaveImmediate();
		}}
''')  # anchor: 1 line(s) of Facility.cs, CG_RepopulationCoroutine_d__53.ClearInProgressRun
write(P, s)
print('164: Facility SaveRunHistory / ClearRunHistory / SaveInProgressRun / IsRunInProgress / ClearInProgressRun re-lifted (+0x28)')
