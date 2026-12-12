"""SosigBody.DespawnCoroutine re-lifted (see port/REPAIRS.md #250). RUNTIME.

Rewind rebuilt the iterator as a `yield` method whose body still switches on the state machine's own state, held in a
local (`int num2 = default; ... int num = num2; if (num != 2) { if (num != 1) { if (num != 0) yield break; ...`) that
nothing ever assigns. So after the first `yield return new WaitForSeconds(15..25)` the loop came back to state 0,
found `despawning` already set and stopped: a dead sosig was never exploded and never destroyed, so it stayed in the
level for good and (when its profile has AIEntity) in AIManager.sosigs.

<DespawnCoroutine>d__191.MoveNext (0x504AC68), fields <>1__state +0x10, <>2__current +0x18, <>4__this +0x20,
<randomLinks>5__2 +0x28, <l>5__3 +0x30:
  state 0 (0x504AD1C): state = -1; if (this.despawning (+0x484)) return false; despawning = true;
      current = new WaitForSeconds(Random.Range(15f, 25f)) (fmov 15 / fmov 25, 0x504AD44, 0x504AD68); state = 1.
  state 1 (0x504AD84): state = -1; randomLinks = new List<int>(), Add(0) Add(1) Add(2) Add(3) (the inlined Add
      writes 0..3, 0x504ADF0..0x504AF28); randomLinks.Shuffle() (0x6168334, seed argument x1 = 0 = null);
      l = 0 (0x504AF78).
  loop (0x504AFE0): while (l < 4): link = links (+0xD0) [randomLinks[l]]; if (link.IsExploded (+0x54)) { l++;
      continue; } ExplodeLink(link, default) (0x504B07C, a zeroed 0x140-byte DamageSummary);
      current = new WaitForSeconds(Random.Range(0.01f (0x19AE618), 0.03f (0x19AE800))); state = 2.
  state 2 (0x504AE04): state = -1; l++ (0x504AFD4) and back to the loop.
  after the loop (0x504AFEC): Object.Destroy(this.gameObject); return false.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = 'Footlong/Footlong/AI/SosigBody.cs'
if not os.path.exists(path(P)):
    print('250: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #250)'
if TAG in s:
    print('250: already applied'); sys.exit(0)
if s.count(_resolve(s, _anchor('A1:3267:1:2:38:94615db8195c049e:94615db8195c049e22ae66ae:7deebb9aa92b7d72f782ee6f'))) != 1: raise SystemExit('250: DespawnCoroutine not found exactly once')  # anchor: 1 line(s) of HealthPickup.cs, HealthPickup.DespawnCoroutine
i = s.index(_resolve(s, _anchor('A1:3267:1:2:38:94615db8195c049e:94615db8195c049e22ae66ae:7deebb9aa92b7d72f782ee6f')))  # anchor: 1 line(s) of HealthPickup.cs, HealthPickup.DespawnCoroutine
if 'int num = num2;' not in s[i:i + 1500] or 'sosigBody.despawning = true;' not in s[i:i + 1500]:
    raise SystemExit('250: DespawnCoroutine is not the shape this patch expects')
s = replace_method(s, r'private IEnumerator DespawnCoroutine\(\)', f'''		private IEnumerator DespawnCoroutine() {TAG}: re-lifted from <DespawnCoroutine>d__191.MoveNext (0x504AC68)
		{{
			if (despawning)
			{{
				yield break;
			}}
			despawning = true;
			yield return new WaitForSeconds(UnityEngine.Random.Range(15f, 25f));
			List<int> randomLinks = new List<int>();
			randomLinks.Add(0);
			randomLinks.Add(1);
			randomLinks.Add(2);
			randomLinks.Add(3);
			randomLinks.Shuffle();
			for (int l = 0; l < 4; l++)
			{{
				SosigLink link = links[randomLinks[l]];
				if (link.IsExploded)
				{{
					continue;
				}}
				ExplodeLink(link, default);
				yield return new WaitForSeconds(UnityEngine.Random.Range(0.01f, 0.03f));
			}}
			UnityEngine.Object.Destroy(gameObject);
		}}''')
write(P, s)
print('250: SosigBody.DespawnCoroutine re-lifted (explode the links, destroy the body)')
