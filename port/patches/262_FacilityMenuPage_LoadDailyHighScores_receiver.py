"""FacilityMenuPage.SetModeToDaily: the LoadDailyHighScores(0) call's lost receiver. Recovered code, no PORT change.
Not RUNTIME in the shipped game: FacilityMenuPage (an older Hub menu with a local, weekday-based daily mode from
FacilityDailySeeds) is referenced by no shipped asset (_analysis/asset_spike/all_monoscripts.json lists the 831
MonoScripts the assets use; FacilityMenuPage, FacilityDailyRunMenu and MPOCLeaderboard are not among them). Fixed
because it is a placeholder on the daily-run code and the fix is exact.

SetModeToDaily (0x4FF7E08): after _date.text = now.ToString("MM/dd/yyyy") (0x4FF7FBC..0x4FF7FD8) it calls the
LoadDailyHighScores kick-off (bl 0x4FF81E0) with whatever x0 holds; the kick-off never reads x0 (0x4FF81E0..0x4FF8268:
Awaitable builder Create, state -1, Start, Task - the state machine has no `this` field) and its MoveNext
(0x4FF8928) is `state = -2; builder.SetResult()`. Rewind wrote the receiver as `__Rewind.Opaque<FacilityMenuPage>
("__undefined()")`, which throws; the C# call is `LoadDailyHighScores(0)` on `this`.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #262)'
P = 'Footlong/Footlong/HubMenu/FacilityMenuPage.cs'
if not os.path.exists(path(P)):
    print('262: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print('262: already applied'); sys.exit(0)
old = _anchor('A1:210:1:0:78:385462704efd48c3:385462704efd48c3879822ad:385462704efd48c3879822ad')  # anchor: 1 line(s) of FacilityMenuPage.cs, CG_LoadDailyHighScores_d__44.SetModeToDaily
new = f'''				LoadDailyHighScores(0); {TAG}: the kick-off (0x4FF81E0) ignores its receiver; `this`'''
if s.count(_resolve(s, old)) != 1:
    raise SystemExit(f'262: LoadDailyHighScores call x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), new)
write(P, s)
print('262: FacilityMenuPage.SetModeToDaily - LoadDailyHighScores(0) on this')
