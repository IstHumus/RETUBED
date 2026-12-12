"""Sirenix.Utilities: more Odin Inspector-only helpers (see port/REPAIRS.md #142). After 141. Not on the game's runtime
path; re-lifted from the recovered skeletons:
* ImmutableHashSet<T>: Contains = the wrapped HashSet<T>.Contains; GetEnumerator x2 = the HashSet's own enumerator
  (boxed, as the machine code does).
* StringExtensions.CalculateLevenshteinDistance: GenArrayNew int[len1 + 1, len2 + 1]; returns len2 when source1 is
  empty and len1 when source2 is; fills the borders (matrix[i, 0] = i, matrix[0, j] = j); cell = min(min(up + 1,
  left + 1), diagonal + (source2[j - 1] == source1[i - 1] ? 0 : 1)); the result is matrix[len1, len2].
* DelegateExtensions.Memoize x2: the closures (display classes 0_0 / 1_0: hasValue / value / getValue, dic / func)
  re-written as the lambdas they compile from - the first marks hasValue before calling getValue (the store precedes
  the call in the machine code), the second looks the argument up (TryGetValue) and computes + adds on a miss.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC

TAG = '// REPAIRED (port/REPAIRS.md #142)'
U = os.path.join('Sirenix.Utilities', 'Sirenix', 'Utilities')
if not os.path.isdir(os.path.join(SRC, U)):
    print('142: no Sirenix in the tree'); sys.exit(0)

P = os.path.join(U, 'ImmutableHashSet_1.cs'); s = read(P)
if TAG not in s:
    s = replace_method(s, r'public bool Contains\(T item\)', f'''		public bool Contains(T item) {TAG}
		{{
			return hashSet.Contains(item);
		}}''')
    s = replace_method(s, r'public IEnumerator<T> GetEnumerator\(\)', f'''		public IEnumerator<T> GetEnumerator() {TAG}
		{{
			return hashSet.GetEnumerator();
		}}''')
    s = replace_method(s, r'IEnumerator IEnumerable\.GetEnumerator\(\)', f'''		IEnumerator IEnumerable.GetEnumerator() {TAG}
		{{
			return hashSet.GetEnumerator();
		}}''')
    write(P, s)

P = os.path.join(U, 'StringExtensions.cs'); s = read(P)
if TAG not in s:
    s = replace_method(s, r'public static int CalculateLevenshteinDistance\(string source1, string source2\)', f'''		public static int CalculateLevenshteinDistance(string source1, string source2) {TAG}
		{{
			int length1 = source1.Length;
			int length2 = source2.Length;
			int[,] matrix = new int[length1 + 1, length2 + 1];
			if (length1 == 0)
			{{
				return length2;
			}}
			if (length2 == 0)
			{{
				return length1;
			}}
			for (int i = 0; i <= length1; i++)
			{{
				matrix[i, 0] = i;
			}}
			for (int j = 0; j <= length2; j++)
			{{
				matrix[0, j] = j;
			}}
			for (int i = 1; i <= length1; i++)
			{{
				for (int j = 1; j <= length2; j++)
				{{
					int cost = (source2[j - 1] == source1[i - 1]) ? 0 : 1;
					matrix[i, j] = Math.Min(Math.Min(matrix[i - 1, j] + 1, matrix[i, j - 1] + 1), matrix[i - 1, j - 1] + cost);
				}}
			}}
			return matrix[length1, length2];
		}}''')
    write(P, s)
P = os.path.join(U, 'DelegateExtensions.cs'); s = read(P)
if TAG not in s:
    s = replace_method(s, r'public static Func<TResult> Memoize<TResult>\(this Func<TResult> getValue\)', f'''		public static Func<TResult> Memoize<TResult>(this Func<TResult> getValue) {TAG}
		{{
			bool hasValue = false;
			TResult value = default(TResult);
			return () =>
			{{
				if (!hasValue)
				{{
					hasValue = true;
					value = getValue();
				}}
				return value;
			}};
		}}''')
    s = replace_method(s, r'public static Func<T, TResult> Memoize<T, TResult>\(this Func<T, TResult> func\)', f'''		public static Func<T, TResult> Memoize<T, TResult>(this Func<T, TResult> func) {TAG}
		{{
			Dictionary<T, TResult> dic = new Dictionary<T, TResult>();
			return (T n) =>
			{{
				TResult result;
				if (!dic.TryGetValue(n, out result))
				{{
					result = func(n);
					dic.Add(n, result);
				}}
				return result;
			}};
		}}''')
    from _lib import remove_type
    for cg in ('private sealed class CG__c__DisplayClass0_0<TResult>', 'private sealed class CG__c__DisplayClass1_0<T, TResult>'):
        s = remove_type(s, cg)
    write(P, s)
print('142: ImmutableHashSet<T> x3, StringExtensions.CalculateLevenshteinDistance, DelegateExtensions.Memoize x2')
