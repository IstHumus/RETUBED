"""FootlongAI CortexQuery: fully-shared generic bodies rebuilt (see port/REPAIRS.md #057; continues #026).

The AI's perception query language (filters combined with And/Or/Not, results sorted by a component or a map) is
generic over struct filters, so IL2CPP compiled one fully-shared body per method that calls the type arguments'
methods through the runtime generic context; Rewind recovered only the frame arithmetic (`__klass()`,
`__RuntimeConstrainedCall`, ...). Each body is one line of obvious intent, rebuilt from the type's shape and the
calls that survive:
  QueryAnd.Include  = a && b         QueryOr.Include = a || b          QueryNot.Include = !q
  MapCompareAscend  = map(x) vs map(y) (default(TMap).Value, as the recovered Memset+constrained calls show)
  MapCompareDescend = map(y) vs map(x)                                   (inferred: the descending twin)
  ComponentSortAsc  = T(x.Entity) vs T(y.Entity), Desc reversed           (inferred from the constraint T : IComparable<T>)
  SortedWith.Finish = results.Sort(Comparer); SortedMap.Finish = Sort(MapCompareAscend/Descend by _order)
  SensorCortex.Query overloads fill the missing filters with default(AnyObservation/AnyResult/Unsorted), exactly as
  the recovered no-argument Query() does.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, replace_method

D = os.path.join(SRC, 'FootlongAI')
MARK = 'REBUILT (port/REPAIRS.md #057)'


def find(name):
    for f in glob.glob(os.path.join(D, '**', name), recursive=True):
        return f
    raise SystemExit('057: missing ' + name)


def rebuild(fname, sig_regex, body):
    f = find(fname)
    s = open(f, encoding='utf-8').read()
    if MARK in s: return 0
    s = replace_method(s, sig_regex, body)
    open(f, 'w', encoding='utf-8', newline='').write(s)
    return 1


INC = 'public bool Include(EntityManager manager, Entity source, Entity sensor, TS subject)'
n = 0
n += rebuild('QueryAnd_3.cs', r'public bool Include\(EntityManager manager', f'''		[MethodImpl((MethodImplOptions)256)]
		{INC}
		{{
			// {MARK}
			return _a.Include(manager, source, sensor, subject) && _b.Include(manager, source, sensor, subject);
		}}''')
n += rebuild('QueryOr_3.cs', r'public bool Include\(EntityManager manager', f'''		[MethodImpl((MethodImplOptions)256)]
		{INC}
		{{
			// {MARK}
			return _a.Include(manager, source, sensor, subject) || _b.Include(manager, source, sensor, subject);
		}}''')
n += rebuild('QueryNot_2.cs', r'public bool Include\(EntityManager manager', f'''		[MethodImpl((MethodImplOptions)256)]
		{INC}
		{{
			// {MARK}
			return !_query.Include(manager, source, sensor, subject);
		}}''')
for fname, a, b in (('MapCompareAscend_1.cs', 'x', 'y'), ('MapCompareDescend_1.cs', 'y', 'x')):
    n += rebuild(fname, r'public int Compare\(ObsResults x, ObsResults y\)', f'''		public int Compare(ObsResults x, ObsResults y)
		{{
			// {MARK}
			TMap map = default;
			float a = map.Value(Manager, {a});
			float b = map.Value(Manager, {b});
			return a.CompareTo(b);
		}}''')
for fname, a, b in (('ComponentSortAsc_1.cs', 'x', 'y'), ('ComponentSortDesc_1.cs', 'y', 'x')):
    n += rebuild(fname, r'public int Compare\(ObsResults x, ObsResults y\)', f'''		public int Compare(ObsResults x, ObsResults y)
		{{
			// {MARK}
			T a = Manager.GetComponentData<T>({a}.Entity);
			T b = Manager.GetComponentData<T>({b}.Entity);
			return a.CompareTo(b);
		}}''')
for fname in ('ComponentSortAsc_1.cs', 'ComponentSortDesc_1.cs'):
    f = find(fname); s = open(f, encoding='utf-8').read()
    t = s.replace('where T : struct, IComparable<T>, IComponentData', 'where T : unmanaged, IComparable<T>, IComponentData')
    if t != s: open(f, 'w', encoding='utf-8', newline='').write(t)   # GetComponentData<T> needs unmanaged (as #022)
n += rebuild('SortedWith_1.cs', r'public void Finish\(EntityManager manager, QueryResults results\)', f'''		public void Finish(EntityManager manager, QueryResults results)
		{{
			// {MARK}
			results.Sort(Comparer);
		}}''')
n += rebuild('SortedMap_1.cs', r'public void Finish\(EntityManager manager, QueryResults results\)', f'''		[MethodImpl((MethodImplOptions)256)]
		public void Finish(EntityManager manager, QueryResults results)
		{{
			// {MARK}
			if (_order != SortOrder.Ascending)
			{{
				results.Sort(new MapCompareDescend<TSortMap>(manager));
			}}
			else
			{{
				results.Sort(new MapCompareAscend<TSortMap>(manager));
			}}
		}}''')
f = find('SensorCortex.cs')
s = open(f, encoding='utf-8').read()
if MARK not in s:
    OV = [
        (r'public CortexQuery<TEntity, AnyObservation, AnyResult, Unsorted> Query<TEntity>\(TEntity entityFilter\)',
         'public CortexQuery<TEntity, AnyObservation, AnyResult, Unsorted> Query<TEntity>(TEntity entityFilter) where TEntity : IQueryFilter<Entity>',
         'Query<TEntity, AnyObservation, AnyResult, Unsorted>(entityFilter, default, default, default)'),
        (r'public CortexQuery<TEntity, TObs, AnyResult, Unsorted> Query<TEntity, TObs>\(TEntity entityFilter, TObs obsFilter\)',
         'public CortexQuery<TEntity, TObs, AnyResult, Unsorted> Query<TEntity, TObs>(TEntity entityFilter, TObs obsFilter) where TEntity : IQueryFilter<Entity> where TObs : IQueryFilter<Observation>',
         'Query<TEntity, TObs, AnyResult, Unsorted>(entityFilter, obsFilter, default, default)'),
        (r'public CortexQuery<TEntity, TObs, TResult, Unsorted> Query<TEntity, TObs, TResult>\(TEntity entityFilter, TObs obsFilter, TResult resultFilter\)',
         'public CortexQuery<TEntity, TObs, TResult, Unsorted> Query<TEntity, TObs, TResult>(TEntity entityFilter, TObs obsFilter, TResult resultFilter) where TEntity : IQueryFilter<Entity> where TObs : IQueryFilter<Observation> where TResult : IQueryFilter<ObsResults>',
         'Query<TEntity, TObs, TResult, Unsorted>(entityFilter, obsFilter, resultFilter, default)'),
    ]
    for rx, sig, call in OV:
        s = replace_method(s, rx, f'''		public {sig[len('public '):]}
		{{
			// {MARK}: the missing filters are the defaults, as in Query()
			return {call};
		}}''')
        n += 1
    open(f, 'w', encoding='utf-8', newline='').write(s)
print(f'057: CortexQuery bodies rebuilt {n}')
