"""FacilityDailyRunMenu.LoadDay and Store.RestockInventory: the async methods' catch blocks (see port/REPAIRS.md #205).
RUNTIME.

Both state machines kept Roslyn's outer catch, but its `builder.SetException(e)` stayed an unidentified native call
(`__Rewind.Effect("__native_0x4BDFA50(&this.<>t__builder, 0d, eN, ...)")`), which throws: #004 resolves that call
globally but skips a catch that has no variable, and these two had none. Machine code:
* <LoadDay>d__26.MoveNext (0x4C728F4): the landing pad (-> 0x4C73220) takes System.Exception, sets state -2, clears
  <infoWait>5__2 / <resultsWait>5__3 (`stp xzr, xzr, [x19, #0x28]`) and calls the non-generic AwaitableAsyncMethodBuilder's
  SetException (bl 0x4BEFAE0 at 0x4C73288, x1 = the exception) - the same function as LoadDay's SetResult neighbor
  0x4BEFBB0 is to #004's 0x4BDFB20.
* <RestockInventory>d__18.MoveNext (0x4DE3414): the landing pad sets state -2, clears <inventoryRandom>5__2 (+0x30),
  <itemPool>5__3 (+0x38), <shelves>5__4 (+0x40) and calls SetException (bl 0x4BEFAE0 at 0x4DE3F6C).
With the Effect, an exception anywhere in the method turned into Rewind's NotSupportedException thrown out of MoveNext
instead of completing the Awaitable, and the real exception was lost. Seen in the player: every Hub boot in
port/unity_test_kit_out_full/boot_fac1..19.log (2026-12-06) logs `NotSupportedException: __native_0x4BDFA50(...)` at
Store.RestockInventory from Store.Start's RestockStoreAsync - some earlier exception in the restock, hidden by the
Effect; the later runs (boot_fac_sir, boot_gapcov_fac, boot_rg_*) no longer reach this catch. With the repair the
real exception completes the Awaitable as in the shipped game (RestockStoreAsync rethrows it into Store.Start's
coroutine, where Unity logs it).
Reach: Store is the Hub merchants' component (StoreHub_1..4, Store_Starter; StoreHub_4_FestiveMeat has no unlock flag,
restockWhen AfterCompletingFacilityLevel, so it restocks on a Hub boot without saved stock). FacilityDailyRunMenu has
no MonoScript in footlong.base (934 scripts checked, v200584): no scene or prefab uses it - the Hub's daily-run screen
is FacilityDailyRunScreen - so LoadDay is unreachable in the shipped game; repaired for completeness.
The success paths of both were checked against the machine code and match the source as lifted (LoadDay: the clamp to
day <= 0, the two local-stub awaits (GetDailyRunInfo / GetDailyRunResults: valid, seeded by today's date, 0.5 s),
the per-frame poll, the UI; RestockInventory: loot pattern / loot group (with probability), OneOfEach or the queue
loop until the count or 8 consecutive failed placements, the shelf shuffle and SaveCurrentStock).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #205)'
SITES = [
    (os.path.join('Footlong', 'Footlong', 'FacilityDailyRunMenu.cs'), _anchor('A1:426:8:0:232:b3f6493034957756:d677a44faff45facbf82a67a:d677a44faff45facbf82a67a'), f'''				catch (Exception CG_ex)
				{{
					CG__1__state = -2;
					CG_infoWait_5__2 = default;
					CG_resultsWait_5__3 = default;
					CG__t__builder.SetException(CG_ex); {TAG}: 0x4BEFAE0 (Rewind __native_0x4BDFA50)
					return;
				}}'''),  # anchor: 8 line(s) of FacilityDailyRunMenu.cs, CG_LoadDay_d__26.MoveNext
    (os.path.join('Footlong', 'Footlong', 'Store.cs'), _anchor('A1:355:9:0:259:b3f6493034957756:e4f5baa45fda25c8c7209581:e4f5baa45fda25c8c7209581'), f'''				catch (Exception CG_ex)
				{{
					CG__1__state = -2;
					CG_inventoryRandom_5__2 = null;
					CG_itemPool_5__3 = null;
					CG_shelves_5__4 = null;
					CG__t__builder.SetException(CG_ex); {TAG}: 0x4BEFAE0 (Rewind __native_0x4BDFA50)
					return;
				}}'''),  # anchor: 9 line(s) of Store.cs, CG_RestockInventory_d__18.MoveNext
]
done = 0
for rel, old, new in SITES:
    if not os.path.exists(path(rel.replace(_resolve(rel, os.sep), '/'))):
        print(f'205: {rel} not in the tree'); continue
    s = read(rel)
    if _resolve(s, TAG) in s:
        continue
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'205: {rel}: catch {s.count(_resolve(s, old))} matches')
    write(rel, s.replace(_resolve(s, old), new))
    done += 1
print(f'205: async catch SetException ({done} sites)' if done else '205: already applied')
