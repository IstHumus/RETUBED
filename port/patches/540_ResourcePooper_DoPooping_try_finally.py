"""ResourcePooper.DoPooping re-lifted with its exception handling (try / catch OperationCanceledException / finally).
RUNTIME (exception paths). Recovered code, no PORT change.

The Facility Vendo's resource withdraw (RecyclR -> ResourceExtractionSection -> ResourcePooper.PoopResources) runs
DoPooping, which sets IsPooping while the cubes are spawned; ResourceExtractionSection.Update grays every withdraw
button while IsPooping is true (#490). Rewind could not rebuild the method's exception handling ("the landing pads of
one try region set up registers differently") and wrote the state machine without any try: the finally that clears
IsPooping and the catch that ends a canceled withdraw quietly were lost.

<DoPooping>d__42.MoveNext (0x4E099BC..0x4E0A46C), state machine: +0x18 this, +0x20 limitCurrencies (HasValue +0x20,
Meat +0x24, Metal +0x28, Mustard +0x2C), +0x38 cancelToken, +0x48 currentCurrencies; ResourcePooper +0x28 _vendOS,
+0x70/+0x78/+0x80 meat/metal/mustard config, +0xA0 IsPooping, +0xA8 OnCannotPoop, +0xC9 _gridNeedsReset; VendOS +0x98
Vendo; Vendo +0xE4 _spawnShelfExtended, +0xE5 _spawnShelfExtendingOrRetracting, +0x104 shouldSpawnShelfExtend.
  * before the try (LSDA: the call sites 0x4E09B54..0x4E09C2C land only in the builder's outer handler 0x4E0A3C4):
    `IsPooping = true` (0x4E09AD8); while (!(Vendo.SpawnShelfExtended && !_spawnShelfExtendingOrRetracting))
    { Vendo.shouldSpawnShelfExtend.Set(1f); await Awaitable.NextFrameAsync(); } (0x4E09AE8 / 0x4E09B34..0x4E09BF4);
    if (_gridNeedsReset) { ResetGrid(); _gridNeedsReset = false; } (0x4E09BF8); cancelToken = destroyCancellationToken
    (0x4E09C14).
  * try (call sites from GetCurrency 0x4E09CBC on land in 0x4E0A278): currentCurrencies = _vendOS.GetCurrency();
    PoopResourceType(meat config, Meat, limit?.Meat, b__42_0 (Meat = amount), token), then metal (b__42_1, Metal =
    amount) and mustard (b__42_2, Mustard = amount), each only if the previous returned true (0x4E09DE8 / 0x4E09F4C /
    0x4E0A0B0); a false -> OnCannotPoop?.Invoke() (0x4E0A0C0).
  * catch, class slot 0xA3EF0F0 = OperationCanceledException (slotxref: CancellationToken.
    ThrowOperationCanceledException, TaskExceptionHolder.SetCancellationException; also #261):
    Debug.Log("Resource pooper destroyed - canceling poop.") (0x4E0A2F4), then the normal end (state 0x22).
  * finally (0x4E0A128, also reached from the exception path 0x4E0A340): if (state < 0) IsPooping = false (0x4E0A140).
Effect in the port before this patch: any exception while withdrawing (a spawn failing, the level unloading while the
pooper waits on WaitForSecondsAsync(destroyCancellationToken)) left IsPooping true for good - every withdraw button
stayed gray until the next level - and a pooper destroyed mid-withdraw threw instead of logging the line above.

v200596 changed the logic (RecyclR amount slider update), and the re-lift follows the build's own state machine:
  * DoPooping (<DoPooping>d__42.MoveNext 0x4E12730) no longer sets IsPooping; on a fresh start it first tests
    `(bool)_vendOS && (bool)_vendOS.Vendo` (0x4E12918..0x4E12978, two op_Implicit calls) and, if either is gone, ends at
    once (0x4E13114: state -2, cancelToken = default, SetResult - before the try, so the finally does not run). The
    rest is as above: shelf loop, grid reset, token, then try { GetCurrency; meat / metal / mustard; OnCannotPoop }
    catch (the class test at 0x4E13230..0x4E13248, then Debug.Log of the same literal, 0x4E13284..0x4E13294, and the
    normal end) finally (0x4E130E4: if (state < 0) IsPooping = false, ResourcePooper +0x1F0).
  * PoopResources (<PoopResources>d__40.MoveNext 0x4E13904) now owns the busy flag: if (IsPooping || _poopTask !=
    null) end; IsPooping = true; _poopTask = DoPooping(target); then the await of _poopTask sits in a try whose finally
    (0x4E13A28..0x4E13A58: if (state < 0) { _poopTask = null; IsPooping = false; }) runs on the exception path too
    (landing pad 0x4E13B14 catches everything, runs the finally, rethrows at 0x4E13ADC to the builder's handler
    0x4E13B58 -> SetException). Rewind lost that try as well ("a protected call outside its try region"): a withdraw
    that threw left _poopTask set, and every later withdraw returned at once (PoopResources' first test). So on this
    build PoopResources is re-lifted too.
Which shape the tree has is read from the recovered state machines (does DoPooping set IsPooping itself, or test
_vendOS / Vendo first; does PoopResources test _poopTask), so the same patch writes each build's own logic.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, remove_type, replace_method, _block_end

N = 540
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/ResourcePooper.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)


def state_machine(name):
    """(declaration line text, struct body) of the one async state machine of method `name`."""
    ms = list(re.finditer(r'private struct (CG_' + name + r'_d__\d+) : IAsyncStateMachine', s))
    if len(ms) != 1: raise SystemExit(f'{N}: {name} state machine x{len(ms)}')
    a = s.index('{', ms[0].end())
    if len(re.findall(r'\[AsyncStateMachine\(typeof\(' + ms[0][1] + r'\)\)\]', s)) != 1:
        raise SystemExit(f'{N}: {name} kick-off attribute not found exactly once')
    return ms[0][0], ms[0][1], s[a:_block_end(s, a)]


DP_DECL, DP_SM, dp = state_machine('DoPooping')
sets_busy = bool(re.search(r'\b\w+\.IsPooping = true;', dp))
guard = bool(re.search(r'if \(\(bool\)\w+\._vendOS && \(bool\)\w+\._vendOS\.Vendo\)', dp))
if not re.search(r'\b\w+\.IsPooping = false;', dp): raise SystemExit(f'{N}: DoPooping: no finally clearing IsPooping')
if sets_busy and not guard:      # v200584
    HEAD = f'''			{TAG}: re-lifted from <DoPooping>d__42.MoveNext (0x4E099BC); try regions from its LSDA
			IsPooping = true;
'''
elif guard and not sets_busy:    # v200596: PoopResources sets IsPooping; DoPooping ends at once without VendOS / Vendo
    HEAD = f'''			{TAG}: re-lifted from <DoPooping>d__42.MoveNext (v200596 0x4E12730); try regions from its LSDA
			if (!_vendOS || !_vendOS.Vendo)
			{{
				return;
			}}
'''
else:
    raise SystemExit(f'{N}: DoPooping: unknown shape (sets IsPooping {sets_busy}, tests _vendOS / Vendo {guard})')

NEW = f'''		private async Awaitable DoPooping(Currencies? limitCurrencies)
		{{
{HEAD.rstrip(chr(10))}
			while (!_vendOS.Vendo.IsSpawnShelfFullyExtended)
			{{
				_vendOS.Vendo.shouldSpawnShelfExtend.Set(1f);
				await Awaitable.NextFrameAsync();
			}}
			if (_gridNeedsReset)
			{{
				ResetGrid();
				_gridNeedsReset = false;
			}}
			CancellationToken cancelToken = destroyCancellationToken;
			try
			{{
				Currencies currentCurrencies = _vendOS.GetCurrency();
				if (!await PoopResourceType(_meatConfig, currentCurrencies.Meat, limitCurrencies.HasValue ? new int?(limitCurrencies.GetValueOrDefault().Meat) : null, (int amount) => new Currencies
				{{
					Meat = amount,
					Metal = 0,
					Mustard = 0,
					Money = 0
				}}, cancelToken) || !await PoopResourceType(_metalConfig, currentCurrencies.Metal, limitCurrencies.HasValue ? new int?(limitCurrencies.GetValueOrDefault().Metal) : null, (int amount) => new Currencies
				{{
					Meat = 0,
					Metal = amount,
					Mustard = 0,
					Money = 0
				}}, cancelToken) || !await PoopResourceType(_mustardConfig, currentCurrencies.Mustard, limitCurrencies.HasValue ? new int?(limitCurrencies.GetValueOrDefault().Mustard) : null, (int amount) => new Currencies
				{{
					Meat = 0,
					Metal = 0,
					Mustard = amount,
					Money = 0
				}}, cancelToken))
				{{
					OnCannotPoop?.Invoke();
				}}
			}}
			catch (OperationCanceledException)
			{{
				UnityEngine.Debug.Log("Resource pooper destroyed - cancelling poop.");
			}}
			finally
			{{
				IsPooping = false;
			}}
		}}
'''

# PoopResources: re-lifted only where it owns the busy flag (v200596); v200584's was recovered with its try.
PR_DECL, PR_SM, pr = state_machine('PoopResources')
pr_new = bool(re.search(r'if \(\w+\.IsPooping \|\| \w+\._poopTask != null\)', pr))
if pr_new:
    if not ('exception handling not reconstructed' in pr and re.search(r'\w+\._poopTask = null;\s*\w+\.IsPooping = false;', pr)
            and re.search(r'\w+\.IsPooping = true;\s*Currencies\? \w+ = targetCurrencies;\s*\w+\._poopTask = \w+\.DoPooping\(\w+\);', pr)):
        raise SystemExit(f'{N}: PoopResources: the _poopTask / IsPooping shape is not the one this repair was derived from')
    PR_NEW = f'''		public async Awaitable PoopResources(Currencies? targetCurrencies = null)
		{{
			{TAG}: re-lifted from <PoopResources>d__40.MoveNext (v200596 0x4E13904); its finally runs on the exception path too
			if (IsPooping || _poopTask != null)
			{{
				return;
			}}
			IsPooping = true;
			_poopTask = DoPooping(targetCurrencies);
			try
			{{
				await _poopTask;
			}}
			finally
			{{
				_poopTask = null;
				IsPooping = false;
			}}
		}}
'''
elif 'exception handling not reconstructed' in pr:
    raise SystemExit(f'{N}: PoopResources lost its exception handling but has an unknown shape')

s = remove_type(s, DP_DECL)
try:
    s = replace_method(s, r'private Awaitable DoPooping\(Currencies\? limitCurrencies\)', NEW)
except KeyError as e:
    raise SystemExit(f'{N}: DoPooping kick-off: {e}')
if DP_SM in s:
    raise SystemExit(f'{N}: DoPooping state machine still referenced')
what = 'ResourcePooper.DoPooping re-lifted (finally clears IsPooping; canceled withdraw logs and ends)'
if pr_new:
    s = remove_type(s, PR_DECL)
    try:
        s = replace_method(s, r'public Awaitable PoopResources\(Currencies\? targetCurrencies = null\)', PR_NEW)
    except KeyError as e:
        raise SystemExit(f'{N}: PoopResources kick-off: {e}')
    if PR_SM in s:
        raise SystemExit(f'{N}: PoopResources state machine still referenced')
    what += '; PoopResources re-lifted (its finally clears _poopTask / IsPooping after a failed withdraw too)'
write(P, s)
print(f'{N}: {what}')
