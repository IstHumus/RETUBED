"""Global + Content.Definitions (see port/REPAIRS.md #037): generic-context leftovers, cached lambdas, ItemFilter.

* typeof(T): `handle.value = (nint)__Rewind.Opaque<long>("__load8(m0)"); ... Type.GetTypeFromHandle(handle)` reads T's
  type handle from the runtime generic context -> `typeof(T)` (method with exactly one type parameter).
* Cached lambda delegates: `__Rewind.Reference<D>(b)..ctor((object)o, (IntPtr)(nint)__ldftn(C.M)); X = __Rewind.Reference<D>(b);`
  is `new D(o.M)` (the C# compiler's `<>c.<>9__N` lambda cache) -> a local `D __dN = new D(o.M);` used in its place.
* `ExternalReference<object>` in a method that otherwise uses exactly one ExternalReference<X>: shared generic code
  standing for that X (same rule as #024) -> ExternalReference<X>.
* ItemFilter: ContainsAny/ContainsAll with a getter and ContainsAnyFlag/ContainsAllFlags were fully-shared generic
  code Rewind could not follow; rebuilt with the semantics of their surviving sibling overloads (ContainsAny: some
  element of one list is in the other; ContainsAll: every haystack element is in the needles) and Enum.HasFlag (the
  one constrained call that survived takes `haystack`). Inferred - review against gameplay (loot / item filters).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end, read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = 'REPAIRED (port/REPAIRS.md #037)'
SIG = re.compile(r'^(?P<ind>\t+)(?:\[[^\n]*\]\s*)*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|extern|async|new)\s+)+'
                 r'[\w<>\[\],.? ]+?\s+\w+\s*(?:<(?P<tps>[^<>\n]+)>)?\s*\([^\n]*\)\s*(?:where [^\n]*)?\n(?P=ind)\{', re.M)
stats = dict(typeof=0, lambdas=0, extref=0, itemfilter=0)

for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    if 'GetTypeFromHandle(' in s or 'ExternalReference<object>' in s or '__ldftn' in s:
        for m in reversed(list(SIG.finditer(s))):
            o = m.end() - 1
            try: z = _block_end(s, o)
            except ValueError: continue
            body = s[o:z]; b0 = body
            tps = [t.strip() for t in (m['tps'] or '').split(',') if t.strip()]
            # typeof(T)
            if len(tps) == 1 and 'GetTypeFromHandle(' in body:
                for hm in re.finditer(r'[ \t]*(\w+)\.value = \(nint\)__Rewind\.Opaque<long>\("__load8\(m0\)"\);\n', body):
                    h = hm.group(1)
                    body = body.replace(hm.group(0), '', 1)
                    body, n = re.subn(r'Type\.GetTypeFromHandle\(' + re.escape(h) + r'\)', f'typeof({tps[0]})', body); stats['typeof'] += n
            # cached lambdas
            for lm in list(re.finditer(r'__Rewind\.Reference<(?P<D>[^\n]+?)>\((?P<b>\w+)\)\.\.ctor\(\(object\)(?P<o>[\w.@]+), \(IntPtr\)\(nint\)__ldftn\((?P<C>[\w.<>]+)\.(?P<M>\w+)\)\);', body)):
                D, b = lm['D'], lm['b']
                body = body.replace(lm.group(0), f'{D} __d_{b} = new {D}({lm["o"]}.{lm["M"]}); // {TAG}: cached lambda', 1)
                body = body.replace(f'__Rewind.Reference<{D}>({b})', f'__d_{b}'); stats['lambdas'] += 1
            # ExternalReference<object> standing for the method's one ExternalReference<X>
            if 'ExternalReference<object>' in body:
                xs = {x for x in re.findall(r'ExternalReference<(\w+)>', body) if x != 'object'}
                if len(xs) == 1:
                    x = xs.pop(); n = body.count('ExternalReference<object>')
                    body = body.replace('ExternalReference<object>', f'ExternalReference<{x}>'); stats['extref'] += n
            if body != b0: s = s[:o] + body + s[z:]
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)

F = 'Footlong.Content.Definitions/Footlong/Content/ItemFilter.cs'
s = read(F)
if _resolve(s, TAG) not in s:
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:61:1:2:137:57a0cc38406a2580:57a0cc38406a2580ebf6c1f8:7f78628162328bcf1792af9a'))), f'''		// {TAG}: fully-shared generic body rebuilt from the sibling overloads' semantics (inferred)
		protected bool ContainsAny<TItem, TCompare>(IReadOnlyList<TItem> haystack, IReadOnlyList<TCompare> needles, Func<TItem, TCompare> getter)
		{{
			if (haystack == null)
			{{
				return false;
			}}
			foreach (TItem item in haystack)
			{{
				TCompare value = getter(item);
				foreach (TCompare needle in needles)
				{{
					if (EqualityComparer<TCompare>.Default.Equals(value, needle))
					{{
						return true;
					}}
				}}
			}}
			return false;
		}}''')  # anchor: 1 line(s) of ItemFilter.cs, ItemFilter.ContainsAny
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:294:1:2:137:2f0b9a10b5a5b376:2f0b9a10b5a5b37612b1a588:39154153d66c684be75c0553'))), f'''		// {TAG}: fully-shared generic body rebuilt from the sibling overloads' semantics (inferred)
		protected bool ContainsAll<TItem, TCompare>(IReadOnlyList<TItem> haystack, IReadOnlyList<TCompare> needles, Func<TItem, TCompare> getter)
		{{
			if (haystack == null)
			{{
				return false;
			}}
			foreach (TItem item in haystack)
			{{
				if (!needles.Contains(getter(item)))
				{{
					return false;
				}}
			}}
			return true;
		}}''')  # anchor: 1 line(s) of ItemFilter.cs, ItemFilter.ContainsAll
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:567:1:2:71:28f80b46b40f12c9:28f80b46b40f12c9ea5c75e8:16029a030483b874c75bcd5f'))), f'''		// {TAG}: fully-shared generic body rebuilt (Enum.HasFlag on haystack; inferred)
		protected bool ContainsAnyFlag<T>(T haystack, IReadOnlyList<T> needles) where T : Enum
		{{
			if (needles == null)
			{{
				return false;
			}}
			foreach (T needle in needles)
			{{
				if (haystack.HasFlag(needle))
				{{
					return true;
				}}
			}}
			return false;
		}}''')  # anchor: 1 line(s) of ItemFilter.cs, ItemFilter.ContainsAnyFlag
    s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:680:1:2:72:15acebd80f8df10c:15acebd80f8df10c3d283a19:d90fc7f342554dba3f873690'))), f'''		// {TAG}: fully-shared generic body rebuilt (Enum.HasFlag on haystack; inferred)
		protected bool ContainsAllFlags<T>(T haystack, IReadOnlyList<T> needles) where T : Enum
		{{
			if (needles == null)
			{{
				return false;
			}}
			foreach (T needle in needles)
			{{
				if (!haystack.HasFlag(needle))
				{{
					return false;
				}}
			}}
			return true;
		}}''')  # anchor: 1 line(s) of ItemFilter.cs, ItemFilter.ContainsAllFlags
    if _resolve(s, _anchor('A1:3:1:0:18:9cff1c8a89cc1778:9cff1c8a89cc1778354a4f57:9cff1c8a89cc1778354a4f57')) not in s: s = 'using System.Linq;\n' + s  # anchor: 1 line(s) of AtmokyOcclusionProbeGroup.cs, ?
    write(F, s); stats['itemfilter'] = 4
print('037:', stats)
