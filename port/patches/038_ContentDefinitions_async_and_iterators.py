"""Content.Definitions async methods + global iterator plumbing (see port/REPAIRS.md #038).

* ProjectileImpactEffectDef.WaitForAllPrefabsAsync: async state machine (awaits through a shared-generic
  ContentLoadRequestAwaiter<object>) -> `async Awaitable` awaiting the twelve load requests in order.
* ShaderPrewarmDef.WaitForWarmupAsync: polls the static `_warmup` JobHandle (absolute static address 0xA593340+184 =
  this class's statics) and awaits an Awaitable from a native call with no arguments but a default cancellation token
  between polls - the shape of Awaitable.NextFrameAsync() (inferred) - then Complete().
* Iterators (global): `IEnumerable.GetEnumerator()` written as a static call `IEnumerable<T>.GetEnumerator()` ->
  `((IEnumerable<T>)this).GetEnumerator()` (CS0120); the iterator clone `new <d__N>()` -> `new <d__N>(0)` (the
  compiler's constructor takes the initial state).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, relift

TAG = 'REPAIRED (port/REPAIRS.md #038)'
relift('Footlong.Content.Definitions/Footlong/Content/ProjectileImpactEffectDef.cs',
       'private struct CG_WaitForAllPrefabsAsync_d__53 : IAsyncStateMachine',
       r'public Awaitable WaitForAllPrefabsAsync\(\)',
       f'''		// {TAG}: async state machine re-sugared
		public async Awaitable WaitForAllPrefabsAsync()
		{{
			IContentLoadRequest<GameObject>[] requests = new IContentLoadRequest<GameObject>[12]
			{{
				_loadRequestDirectTiny, _loadRequestDirectSmall, _loadRequestDirectMedium, _loadRequestDirectLarge, _loadRequestDirectHuge, _loadRequestDirectMassive,
				_loadRequestGrazingTiny, _loadRequestGrazingSmall, _loadRequestGrazingMedium, _loadRequestGrazingLarge, _loadRequestGrazingHuge, _loadRequestGrazingMassive
			}};
			for (int i = 0; i < requests.Length; i++)
			{{
				await requests[i];
			}}
		}}''', '038a')
relift('Footlong.Content.Definitions/Footlong/Content/ShaderPrewarmDef.cs',
       'private struct CG_WaitForWarmupAsync_d__4 : IAsyncStateMachine',
       r'public static Awaitable WaitForWarmupAsync\(\)',
       f'''		// {TAG}: async state machine re-sugared; the awaited native call is Awaitable.NextFrameAsync() (inferred)
		public static async Awaitable WaitForWarmupAsync()
		{{
			while (!_warmup.IsCompleted)
			{{
				await Awaitable.NextFrameAsync();
			}}
			_warmup.Complete();
		}}''', '038b')

n1 = n2 = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    s, k = re.subn(r'return (System\.Collections\.Generic\.IEnumerable<[^\n;]+?>)\.GetEnumerator\(\);', r'return ((\1)this).GetEnumerator();', s); n1 += k
    s, k = re.subn(r'= new (CG_\w+_d__\d+(?:<[^>\n]*>)?)\(\);(\n[ \t]*\w+\.CG__1__state = 0;)', r'= new \1(0);\2', s); n2 += k
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print(f'038: non-generic GetEnumerator {n1}, iterator clones {n2}')
