"""Iterator fault handlers in five UI / rendering coroutines (see port/REPAIRS.md #252). RUNTIME (error path only).

The same defect as #251: Roslyn's iterator fault handler `catch { this.System.IDisposable.Dispose(); throw; }` was
outlined by IL2CPP into a lambda Rewind did not identify, and left as `__Rewind.Effect("__native_0x41....")` before
the `throw;`. Each lambda is the class's own Dispose (state test, then <>m__Finally1); the recovered
`IDisposable.Dispose()` of each class has the same test:

  CertificationCategoryPanelCategory <HideChildren>d__22   MoveNext 0x4F65CE0 -> 0x410F510 -> bl 0x410F810:
      state 1 / -3 -> <>m__Finally1 0x4F65F50; Dispose 0x4F65CC4.
  TweenRunner <TweenRoutine>d__1                          MoveNext 0x4F534A4 -> 0x410F074 -> bl 0x410F374:
      (uint)(state + 3) <= 5 && (1 << (state + 3)) & 0x31 -> <>m__Finally1 0x4F53678; Dispose 0x4F53478 (same code).
  VaultListItemSpawnerPage <BuildList>d__26               MoveNext 0x4F4CD28 -> 0x410EEC8 -> bl 0x410F334:
      state 2 / -3 -> <>m__Finally1 0x4F4D27C; Dispose 0x4F4CD0C.
  VaultLoadoutSavePanel <ScanLoadout>d__8                 MoveNext 0x4F4E060 -> 0x410EEF8 -> bl 0x410F354:
      state 2 / -3 -> <>m__Finally1 0x4F4E804; Dispose 0x4F4E044.
  ReflectorProbe <RefreshFace>d__50                       MoveNext 0x4FDA190 -> 0x41112D0 -> bl 0x411187C:
      state 1 / -3 -> <>m__Finally1 0x4FDA434; Dispose 0x4FDA174.
  ReflectorProbe <RefreshOvertime>d__51                   MoveNext 0x4FDA544 -> 0x41112F4 -> bl 0x411189C:
      state 1 / -3 -> <>m__Finally1 0x4FDAAF4; Dispose 0x4FDA528.
Separate from #251 so it can be dropped if another package re-lifts these UI methods.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 252
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
SITES = [
    ('Footlong/Footlong/StructuredLearning/CategoryPanel/CertificationCategoryPanelCategory.cs', 'CG_HideChildren_d__22', '0x41005B0', 'lambda 0x410F810 = Dispose'),
    ('Footlong/Footlong/VendOS/Easing/TweenRunner.cs', 'CG_TweenRoutine_d__1', '0x410014C', 'lambda 0x410F374 = Dispose'),
    ('Footlong/Footlong/VendOS/ItemSpawner/VaultListItemSpawnerPage.cs', 'CG_BuildList_d__26', '0x410010C', 'lambda 0x410F334 = Dispose'),
    ('Footlong/Footlong/VendOS/ItemSpawner/VaultLoadoutSavePanel.cs', 'CG_ScanLoadout_d__8', '0x410012C', 'lambda 0x410F354 = Dispose'),
    ('Footlong/Reflector/ReflectorProbe.cs', 'CG_RefreshFace_d__50', '0x4103348', 'lambda 0x411187C = Dispose'),
    ('Footlong/Reflector/ReflectorProbe.cs', 'CG_RefreshOvertime_d__51', '0x4103368', 'lambda 0x411189C = Dispose'),
]

if not os.path.exists(path(SITES[0][0])):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
done = 0
for rel, cls, native, why in SITES:
    s = read(rel)
    d = s.find(f'private sealed class {cls} ')
    if d < 0: raise SystemExit(f'{N}: {cls} not found in {rel}')
    end = _block_end(s, s.index('{', d))
    body = s[d:end]
    if TAG in body: continue
    effect = f'__Rewind.Effect("__native_{native}(__frame(), 0d, 0L, 0d, 0L, 0d, 0L, 0d)");'
    if body.count(effect) != 1: raise SystemExit(f'{N}: {cls}: the fault placeholder is not there exactly once')
    if 'void IDisposable.Dispose()' not in body: raise SystemExit(f'{N}: {cls}: no IDisposable.Dispose()')
    body = body.replace(effect, f'((System.IDisposable)this).Dispose(); {TAG}: fault handler ({why})')
    s = s[:d] + body + s[end:]
    write(rel, s)
    done += 1
print(f'{N}: iterator fault handlers (UI / Reflector coroutines): {done} applied')
