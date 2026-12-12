"""FootlongAI hand repairs (see port/REPAIRS.md #031).

* CortexQuery<...>.Job.Execute / ProcessInst and CortexQuery.Run - the AI perception query engine. Fully-shared
  generic code (fields reached through "GetInstanceFieldDataPointer(&this, +offset)", interface calls through
  "RuntimeConstrainedCall"). Job's field offsets follow its declaration order (Manager 0, Results +32, EntityFilter
  +64, ObsFilter +96, ResultFilter +128, Finisher +160, Database +192, ElapsedTime +224, Sensor +256), which ties
  every surviving load/call to a field; the interfaces are IQueryFilter<T>.Include(manager, source, sensor, subj)
  and IFinishResults.Finish(manager, results). Rebuilt statement for statement from the recovered control flow.
* MarkEventsDead: the SystemAPI.Query<EnabledRefRW<AIEntity>, AIEvent> loop setting AIEntity disabled (Rewind reused
  the type-handle local as scratch for the EnabledRefRW copy); IFE.Resolve copies the EnabledMask.
* AIGizmos.DrawSensorGizmos: inlined `new ReadOnlySpan<Vector3>(_lines, 0, _lineCount)` (span internals).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = 'REPAIRED (port/REPAIRS.md #031)'
D = 'FootlongAI/Footlong/AI/'
done = 0

def edit(rel, fn):
    global done
    s = read(D + rel)
    if _resolve(s, TAG) in s: return
    t = fn(s)
    assert t != s and _resolve(t, TAG) in t, rel
    write(D + rel, t); done += 1

def cortex(s):
    s = replace_method(s, r'public unsafe void Execute\(\)', f'''			// {TAG}: fully-shared generic body rebuilt (see the patch docstring)
			public void Execute()
			{{
				Entity source = Manager.HasComponent<Parent>(Sensor) ? Manager.GetComponentData<Parent>(Sensor).Value : Sensor;
				foreach (KVPair<Entity, UnsafeList<Observation>> item in Database)
				{{
					ProcessInst(item.Key, item.Value, source);
				}}
				Finisher.Finish(Manager, Results);
			}}''')
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:160:1:3:96:be7cbb66d31eb3b3:be7cbb66d31eb3b3d100d41d:0343e9c325a7517b024ec972'))), '''			[MethodImpl((MethodImplOptions)256)]
			private void ProcessInst(Entity ent, UnsafeList<Observation> observations, Entity source)
			{
				if (!Manager.Exists(ent) || (!Manager.IsComponentEnabled<AIEntity>(ent) && !Manager.HasComponent<AIEvent>(ent)))
				{
					return;
				}
				if (!EntityFilter.Include(Manager, source, Sensor, ent))
				{
					return;
				}
				int start = Results.TotalEvents;
				foreach (Observation evt in observations)
				{
					if (!(ElapsedTime < evt.Time) && ObsFilter.Include(Manager, source, Sensor, evt))
					{
						Results.Add(evt);
					}
				}
				int count = Results.TotalEvents - start;
				if (count != 0)
				{
					ObsResults obsResults = Results.ObsResFrom(new Inds(start, count));
					if (ResultFilter.Include(Manager, source, Sensor, obsResults))
					{
						Results.CommitResult(start, count);
					}
					else
					{
						Results.ResetLen(start);
					}
				}
			}''')  # anchor: 1 line(s) of CortexQuery_4.cs, receiver.ProcessInst
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:320:1:2:32:4be2ab16484a8e31:4be2ab16484a8e31e24b83dd:a34a53f134ff9c2486ab2734'))), '''		public QueryResults Run()
		{
			World world = AISystem.Instance.World;
			JobInst.Results = new QueryResults(world.UpdateAllocator.ToAllocator);
			Job job = JobInst;
			job.Run();
			return job.Results;
		}''')  # anchor: 1 line(s) of CortexQuery_4.cs, receiver.Run
    return s
edit('CortexQuery_4.cs', cortex)

def mark(s):
    old_res = re.search(r'\t+ulong\* ptr = enabledMask\.EnableBit\.m_Ptr;\n\t+int\* ptrChunkDisabledCount = enabledMask\.m_PtrChunkDisabledCount;\n', s)
    assert old_res, 'Resolve anchor'
    s = s[:old_res.start()] + s[old_res.end():]
    s = s.replace(_resolve(s, _anchor('A1:73:1:5:125:530c3e6a8a3481c9:530c3e6a8a3481c9f6d85d03:a645a76cda865488ec2ae36a')),  # anchor: 1 line(s) of MarkEventsDead.cs, TypeHandle.Resolve
                  f'result.item1_EnabledMask = enabledMask; // {TAG}')
    a = s.index(_resolve(s, _anchor('A1:217:3:0:107:5ce034a1b8d0305e:badaeff8925870f1563dd5ca:badaeff8925870f1563dd5ca')))  # anchor: 3 line(s) of MarkEventsDead.cs, receiver.OnUpdate
    b = s.index('\t\t\t}\n\t\t}\n', a)
    s = s[:a] + '''			while (enumerator2.MoveNext())
			{
				// REPAIRED (port/REPAIRS.md #031): the type-handle local was reused as scratch for this copy
				(EnabledRefRW<AIEntity>, AIEvent) current = enumerator2.Current;
				EnabledRefRW<AIEntity> enabledRefRW = current.Item1;
				enabledRefRW.ValueRW = false;
''' + s[b:]
    return s
edit('MarkEventsDead.cs', mark)

def gizmos(s):
    a = s.index(_resolve(s, _anchor('A1:42:2:0:59:9d7bde1c7bceccdf:769cf690f764296c33b0766e:769cf690f764296c33b0766e')))  # anchor: 2 line(s) of AIGizmos.cs, AIGizmos.DrawSensorGizmos
    b = s.index(_resolve(s, _anchor('A1:66:1:0:31:4ac50dcd067d740b:4ac50dcd067d740b3b67180f:4ac50dcd067d740b3b67180f')), a)  # anchor: 1 line(s) of AIGizmos.cs, AIGizmos.DrawSensorGizmos
    return s[:a] + f'\t\t\tpoints = new ReadOnlySpan<Vector3>(_lines, 0, _lineCount); // {TAG}: inlined span constructor\n' + s[b:]
edit('AIGizmos.cs', gizmos)
print(f'031: {done} files')
