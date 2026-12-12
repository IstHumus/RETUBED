"""FootlongAI SensorCortex.UpdateDatabase rebuilt by hand (see port/REPAIRS.md #048).

The AI's perception memory: append this frame's observations per entity, forget observations older than
MaxMemoryTime (dropping entities with nothing left), and when more than MaxObjects entities are remembered, forget the
ones whose newest observation is oldest. The recovered method lost 13 parts (the Observation copies are untranslated
Memcpy's, the hash-map enumerator's MoveNextSearch reads stack slots), and Burst refused its exception pad and
`finally` blocks (BC1006/BC1036, real Unity compile). Rebuilt from the recovered control flow and constants:
  * an observation is stored only when Occlusion > 0 (`!(occlusion <= 0f)`), whole (Entity + the 68 bytes from
    ObservedPart on + Occlusion + Falloff = all 88 bytes);
  * expiry scans each list from the newest entry back and removes everything up to and including the first entry
    with `MaxMemoryTime <= curTime - Time`;
  * the overflow pass keeps the `count - MaxObjects` entities with the oldest newest-observation in a small sorted
    array (insertion sort, the same compares) and forgets them.
The enumerators' Dispose() are empty (UnsafeHashMap / NativeList), so the loops are written without try/finally.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

REL = 'FootlongAI/Footlong/AI/SensorCortex.cs'
MARK = 'REBUILT BY HAND (port/REPAIRS.md #048)'
NEW = r'''		internal void UpdateDatabase(NativeArray<Observation> sensorObs, double curTime)
		{
			// REBUILT BY HAND (port/REPAIRS.md #048)
			for (int i = 0; i < sensorObs.Length; i++)
			{
				Observation obs = sensorObs[i];
				if (!(obs.Occlusion <= 0f))
				{
					if (!_database.TryGetValue(obs.Entity, out UnsafeList<Observation> list))
					{
						list = new UnsafeList<Observation>(16, Allocator.Persistent);
					}
					list.Add(in obs);
					_database[obs.Entity] = list;
				}
			}
			NativeList<Entity> forgotten = new NativeList<Entity>(4, Allocator.Temp);
			UnsafeHashMap<Entity, UnsafeList<Observation>>.Enumerator entries = _database.GetEnumerator();
			while (entries.MoveNext())
			{
				KVPair<Entity, UnsafeList<Observation>> entry = entries.Current;
				UnsafeList<Observation> list = entry.Value;
				for (int i = list.Length - 1; i >= 0; i--)
				{
					if ((double)MaxMemoryTime <= curTime - list[i].Time)
					{
						list.RemoveRange(0, i + 1);
						break;
					}
				}
				if (list.Length != 0)
				{
					_database[entry.Key] = list;
				}
				else
				{
					list.Dispose();
					forgotten.Add(entry.Key);
				}
			}
			for (int i = 0; i < forgotten.Length; i++)
			{
				_database.Remove(forgotten[i]);
			}
			forgotten.Dispose();
			int count = _database.Count;
			int maxObjects = MaxObjects;
			int excess = count - maxObjects;
			if (count <= maxObjects)
			{
				return;
			}
			NativeArray<(Entity, double)> oldest = new NativeArray<(Entity, double)>(excess, Allocator.Temp);
			int filled = 0;
			entries = _database.GetEnumerator();
			while (entries.MoveNext())
			{
				KVPair<Entity, UnsafeList<Observation>> entry = entries.Current;
				UnsafeList<Observation> list = entry.Value;
				double time = list[list.Length - 1].Time;
				int slot;
				if (filled >= excess)
				{
					if (!(time < oldest[excess - 1].Item2))
					{
						continue;
					}
					slot = excess - 1;
				}
				else
				{
					slot = filled;
				}
				while (slot >= 1 && time < oldest[slot - 1].Item2)
				{
					oldest[slot] = oldest[slot - 1];
					slot--;
				}
				oldest[slot] = (entry.Key, time);
				filled++;
			}
			for (int i = 0; i < excess; i++)
			{
				Entity key = oldest[i].Item1;
				if (_database.TryGetValue(key, out UnsafeList<Observation> list))
				{
					list.Dispose();
				}
				_database.Remove(key);
			}
			oldest.Dispose();
		}'''

s = read(REL)
if _resolve(s, MARK) in s:
    print('048: already applied')
else:
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:66:1:2:87:dc30a30ea5437b1d:dc30a30ea5437b1de68de15b:d61c315c350f50f29b9295ab'))), NEW)  # anchor: 1 line(s) of SensorCortex.cs, SensorCortex.UpdateDatabase
    write(REL, s)
    print('048: SensorCortex.UpdateDatabase rebuilt')
