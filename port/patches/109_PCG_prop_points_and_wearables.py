"""Facility generation past the hallway meshes (see port/REPAIRS.md #109). RUNTIME. Runs after 099.

* GeneratedLevel.Layer.GetPropPoints: the hall chunks' prop points. The iterator's state variable never advanced (it
  re-entered the start state after every `yield`) and its component query is a shared-generic call printed as
  `(PropPoint[])...GetComponentsInChildren<object>()` - an InvalidCastException in HallwayContents.SpawnProps
  (PreBakeHallLighting). Re-lifted as the loops it is: every chunk, every PropPoint under it, `chunk` set, yielded.
* AIManager: a sosig's wearable from its prefab, `(SosigWearable)((GameObject)result2).GetComponent<object>()` -> the
  typed call (the cast names the type the shared code was instantiated over).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = '// REPAIRED (port/REPAIRS.md #109)'
done = []

P = os.path.join('Footlong', 'Footlong', 'PCG', 'GeneratedLevel.cs')
s = read(P)
s = replace_method(s, r'public IEnumerable<PropPoint> GetPropPoints\(\)(?=\n\t\t\t\{\n\t\t\t\tint num2 = default;)', f'''			public IEnumerable<PropPoint> GetPropPoints()
			{{
				{TAG}: every hall chunk's prop points, each told its chunk
				for (int c = 0; c < hallChunks.Count; c++)
				{{
					PropPoint[] pps = hallChunks[c].gameObject.GetComponentsInChildren<PropPoint>();
					for (int d = 0; d < pps.Length; d++)
					{{
						pps[d].chunk = hallChunks[c];
						yield return pps[d];
					}}
				}}
			}}
''')
write(P, s); done.append('Layer.GetPropPoints')

P = os.path.join('Footlong', 'Footlong', 'AIManager.cs')
s = read(P)
old = 'body.WearWearable((SosigWearable)((GameObject)result2).GetComponent<object>());'
if s.count(old) != 1: raise SystemExit('109: AIManager wearable call not found')
s = s.replace(old, 'body.WearWearable(((GameObject)result2).GetComponent<SosigWearable>()); ' + TAG)
write(P, s); done.append('AIManager wearable')

P = os.path.join('Footlong', 'Footlong', 'AmbientParticleManager.cs')
s = read(P)
old = 'ParticleState particleState = new ParticleState(asset);'
if s.count(old) != 1: raise SystemExit('109: AmbientParticleManager.RegisterVolume not found')
s = s.replace(old, f'''ParticleState particleState;
					try
					{{
						particleState = new ParticleState(asset);
					}}
					catch (NotSupportedException ex)
					{{
						// PORT (port/REPAIRS.md #109), TEMPORARY: ParticleState's System[,,] grid is not recovered yet (Rewind
						// translates neither the 3D array's allocation nor its indexing); without this the exception aborted
						// level generation (GridLevelGenerator sets the level's ambient particle volume last). No ambient
						// particles until it is re-lifted.
						Debug.LogWarning("[Port] ambient particles '" + asset.name + "' skipped (not recovered yet): " + ex.Message);
						return;
					}}''')
if _resolve(s, _anchor('A1:1:1:0:13:f622329f717c750f:f622329f717c750ffc8fe0c4:f622329f717c750ffc8fe0c4')) not in s:  # anchor: 1 line(s) of GraphicsSetter.cs, ?
    s = 'using System;\n' + s
write(P, s); done.append('AmbientParticleManager guard (temporary)')

print(f'109: {", ".join(done)}')
