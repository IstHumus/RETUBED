"""FootlongAI CortexQuery: fully-shared generic code rebuilt (see port/REPAIRS.md #026).

IL2CPP compiled these generic methods once with "full generic sharing" (every struct instantiation runs the same code
and gets sizes/offsets from the runtime generic context). Rewind could not follow that and wrote
`Unity.IL2CPP.Metadata.__Il2CppFullySharedGeneric*Type` placeholders (no such namespace outside the IL2CPP runtime:
CS0234 in real Unity) plus dozens of opaque frame/klass operations. The methods are small and their effect is fully
determined by what they write, so they are rebuilt from the signatures + the stores the native code made:
  * And/Or/Not filter combinators (Entity / Observation / ObsResults): `new QueryAnd<TA, TB, TS>(a, b)` etc.
  * QueryResults.Sort<TComp>: sort the index list with QueryResultSorter<TComp>(comparer, this)
    (native: NativeSortExtension.Sort over _indices); QueryResultSorter ctor stores both, Compare compares the two
    ObsResults the indices denote.
  * CortexQuery.Job ctor: stores the four filters, the database, AISystem.EM, the elapsed time, empty Results, sensor.
  * SensorCortex.Query<TEntity,TObs,TResult,TFinish>: JobInst = new Job(filters, _database.AsReadOnly(), world time, Sensor).
  * QueryResults.Length / TotalEvents / indexer / ObsResFrom: list lengths and a slice of _obs (runtime gaps).
Not rebuilt here: CortexQuery.Job.Execute and CortexQuery.Run (the query algorithm itself, 31 + 18 gaps; they still
throw at run time - see 026 notes in REPAIRS.md).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = 'REPAIRED (port/REPAIRS.md #026)'
D = 'FootlongAI/Footlong/AI/'
done = 0

def edit(rel, fn):
    global done
    s = read(D + rel)
    if _resolve(s, TAG) in s: return
    t = fn(s)
    t = t.replace('using Unity.IL2CPP.Metadata;\n', '')
    assert t != s and _resolve(t, TAG) in t and 'Il2CppFullyShared' not in t, rel
    write(D + rel, t); done += 1

def combinators(TS):
    def fn(s):
        s = replace_method(s, r'public unsafe static QueryAnd<TA, TB, ' + TS + r'> And<TA, TB>', f'''		// {TAG}: fully-shared generic body rebuilt
		[MethodImpl((MethodImplOptions)256)]
		public static QueryAnd<TA, TB, {TS}> And<TA, TB>(this TA a, in TB b) where TA : struct, IQueryFilter<{TS}> where TB : struct, IQueryFilter<{TS}>
		{{
			return new QueryAnd<TA, TB, {TS}>(in a, in b);
		}}''')
        s = replace_method(s, r'public unsafe static QueryOr<TA, TB, ' + TS + r'> Or<TA, TB>', f'''		[MethodImpl((MethodImplOptions)256)]
		public static QueryOr<TA, TB, {TS}> Or<TA, TB>(this TA a, in TB b) where TA : struct, IQueryFilter<{TS}> where TB : struct, IQueryFilter<{TS}>
		{{
			return new QueryOr<TA, TB, {TS}>(in a, in b);
		}}''')
        s = replace_method(s, r'public unsafe static QueryNot<TA, ' + TS + r'> Not<TA>', f'''		[MethodImpl((MethodImplOptions)256)]
		public static QueryNot<TA, {TS}> Not<TA>(this TA a) where TA : struct, IQueryFilter<{TS}>
		{{
			return new QueryNot<TA, {TS}>(a);
		}}''')
        return s
    return fn

edit('CortexQuery/EntityFilterOperationExtensions.cs', combinators('Entity'))
edit('CortexQuery/ObservationFilterOperationExtensions.cs', combinators('Observation'))
edit('CortexQuery/ResultFilterOperationExtensions.cs', combinators('ObsResults'))

def queryresults(s):
    s = re.sub(r'(\t\tpublic int Length\n\t\t\{\n\t\t\tget\n\t\t\t\{\n)[^}]*?(\t\t\t\})',
               lambda m: m.group(1) + f'\t\t\t\treturn _indices.Length; // {TAG}\n' + m.group(2), s, count=1, flags=re.S)
    s = re.sub(r'(\t\tpublic int TotalEvents\n\t\t\{\n\t\t\tget\n\t\t\t\{\n)[^}]*?(\t\t\t\})',
               lambda m: m.group(1) + '\t\t\t\treturn _obs.Length;\n' + m.group(2), s, count=1, flags=re.S)
    s = re.sub(r'(\t\tpublic ObsResults this\[int index\]\n\t\t\{\n\t\t\tget\n\t\t\t\{\n)[^}]*?(\t\t\t\})',
               lambda m: m.group(1) + '\t\t\t\treturn ObsResFrom(_indices[index]);\n' + m.group(2), s, count=1, flags=re.S)
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:119:1:2:41:c928ca76efc82eb5:c928ca76efc82eb5b5efb563:20988096d5b4b0d84eb191a1'))), '''		internal ObsResults ObsResFrom(Inds inds)
		{
			return new ObsResults(new NativeSlice<Observation>(_obs.AsArray(), inds.Start, inds.Count));
		}''')  # anchor: 1 line(s) of QueryResults.cs, QueryResults.ObsResFrom
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:59:1:2:46:0582e1a47db9fc50:0582e1a47db9fc50de21af59:b71091a66cd9af114c179657'))), '''		public void Sort<TComp>(TComp comparer) where TComp : IComparer<ObsResults>, new()
		{
			_indices.Sort(new QueryResultSorter<TComp>(comparer, this));
		}''')  # anchor: 1 line(s) of QueryResults.cs, QueryResults.Sort
    return s
edit('QueryResults.cs', queryresults)

def sorter(s):
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:12:1:2:61:8c065063dfdf64fd:8c065063dfdf64fd81928fba:bfd3c10313f6419a1f164d31'))), f'''		// {TAG}: fully-shared generic bodies rebuilt
		public QueryResultSorter(TComp comparer, QueryResults result)
		{{
			_comparer = comparer;
			_res = result;
		}}''')  # anchor: 1 line(s) of QueryResultSorter_1.cs, QueryResultSorter
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:31:1:2:34:18f92f61bc1b932d:18f92f61bc1b932d2d2fdb86:6bce5e404e4eba108e9002c8'))), '''		public int Compare(Inds x, Inds y)
		{
			return _comparer.Compare(_res.ObsResFrom(x), _res.ObsResFrom(y));
		}''')  # anchor: 1 line(s) of QueryResultSorter_1.cs, QueryResultSorter.Compare
    return s
edit('QueryResultSorter_1.cs', sorter)

edit('CortexQuery_4.cs', lambda s: replace_method(s, _re.escape(_resolve(s, _anchor('A1:42:1:3:104:acf87ef155d321c9:acf87ef155d321c995e81d26:7e7f17b553cf06cef918c901'))), f'''			// {TAG}: fully-shared generic constructor rebuilt from its stores
			public Job(in TEntity entityFilter, in TObs obsFilter, in TQuery resultFilter, in TFinish finish, UnsafeHashMap<Entity, UnsafeList<Observation>>.ReadOnly database, double elapsedTime, Entity sensor)
			{{
				EntityFilter = entityFilter;
				ObsFilter = obsFilter;
				ResultFilter = resultFilter;
				Finisher = finish;
				Database = database;
				Manager = AISystem.EM;
				ElapsedTime = elapsedTime;
				Results = default;
				Sensor = sensor;
			}}'''))  # anchor: 1 line(s) of CortexQuery_4.cs, Job.Job

edit('SensorCortex.cs', lambda s: replace_method(s, _re.escape(_resolve(s, _anchor('A1:360:1:2:98:3c6f1c545475c6f9:3c6f1c545475c6f9e5ea3849:42453bdc2d2c1967283d70b1'))), f'''		// {TAG}: fully-shared generic body rebuilt (the native code throws NullReferenceException when there is no
		// AISystem / World, as this does)
		public CortexQuery<TEntity, TObs, TResult, TFinish> Query<TEntity, TObs, TResult, TFinish>(TEntity entityFilter, TObs obsFilter, TResult resultFilter, TFinish finisher) where TEntity : IQueryFilter<Entity> where TObs : IQueryFilter<Observation> where TResult : IQueryFilter<ObsResults> where TFinish : IFinishResults
		{{
			CortexQuery<TEntity, TObs, TResult, TFinish> result = default;
			UnsafeHashMap<Entity, UnsafeList<Observation>>.ReadOnly database = _database.AsReadOnly();
			double elapsedTime = AISystem.Instance.World.Time.ElapsedTime;
			result.JobInst = new CortexQuery<TEntity, TObs, TResult, TFinish>.Job(in entityFilter, in obsFilter, in resultFilter, in finisher, database, elapsedTime, Sensor);
			return result;
		}}'''))  # anchor: 1 line(s) of SensorCortex.cs, SensorCortex.Query
print(f'026: {done} files')
