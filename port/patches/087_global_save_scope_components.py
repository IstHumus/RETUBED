"""ISaveDataScope.GetOrCreateComponent<T>(namespace, name) calls (see REPAIRS.md #087).

IL2CPP calls a generic virtual method on an interface in two steps: an interface-dispatch search over the object's
interface-offset table (`if (__Rewind.Opaque<long>("__undefined()") == 0L) goto X; ... loop ...; X: num = __Rewind.
Opaque<long>("__InterfaceInvokeDataSlow(...)")`), then `__GetGenericVirtualMethod(..., &ISaveDataScope.
GetOrCreateComponent)` + `__call_indirect(fn, scope, ns, name, rgctx)`. All of it threw: every component fetched from
the save profile this way (VendOS, hub player state, facility run history, challenges, work orders, lessons, loose-
item auto-store) failed - nothing of it was saved or loaded. Rewrite, per site:
  * the search takes its fallback branch and its slow-path load is 0 (it only located the interface slot);
  * the GetGenericVirtualMethod / slot loads are dropped;
  * the call becomes `<scope>.GetOrCreateComponent<T>(ns, name)`: scope = the ISaveDataScope local / parameter in the
    method, ns / name = the string literals or the `.Namespace` / `.Name` locals read above, T = the type the result is
    used as (`__Rewind.Reference<T>(r)` / `return __Rewind.Opaque<T>(...)`); where it is only used as the base
    VersionedJsonSaveComponent, T comes from another site of the same file with the same namespace/name expressions.
Unresolved sites are reported (TryGetComponent sites - out parameter through the frame - are hand repairs).
RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

GGVM = re.compile(r'^(?P<ind>\t+)long \w+ = __Rewind\.Opaque<long>\("__GetGenericVirtualMethod\(__load8\(\(m\d+ \+ 8L\)\), &ISaveDataScope\.GetOrCreateComponent\)"\);\n'
                  r'(?P=ind)long \w+ = __Rewind\.Opaque<long>\("__load8\(\(t\d+ \+ 8L\)\)"\);\n'
                  r'(?P=ind)(?P<lhs>long (?P<res>\w+) = __Rewind\.Opaque<long>|return __Rewind\.Opaque<(?P<rett>[\w.<>]+)>)\("__call_indirect\(t\d+, t\d+, (?P<a1>"(?:\\"|[^"])*?"|\\"[^"\\]*\\"|t\d+), (?P<a2>\\"[^"\\]*\\"|t\d+), t\d+\)"\);\n', re.M)
SEARCH_IF = re.compile(r'if \(__Rewind\.Opaque<long>\("__undefined\(\)"\) == 0L\)')
SLOW = re.compile(r'(?m)^(?P<ind>\t+)long (?P<v>\w+) = __Rewind\.Opaque<long>\("__InterfaceInvokeDataSlow\([^"]*\)"\);$')
BASE = 'VersionedJsonSaveComponent'
HDR = re.compile(r'(?m)^(?P<ind>\t+)(?:(?:public|private|protected|internal|static|override|virtual|async|unsafe|new|sealed)\s+)+[\w<>\[\], .?]+\s+\w+(?:<[^>()]*>)?\([^)]*\)\s*$')
SUBCLASS = re.compile(r'class (\w+) : VersionedJsonSaveComponent')
ALL_TYPES = {}
for _f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    _s = open(_f, encoding='utf-8').read()
    for _m in SUBCLASS.finditer(_s):
        ALL_TYPES.setdefault(_m.group(1), _f)


def words(x):
    # lower-case words, singular (Challenges ~ Challenge), without the generic ones
    return set(w.lower().rstrip('s') for w in re.findall(r'[A-Z]?[a-z]+|[A-Z]+(?![a-z])', x or '')
               if w.lower() not in ('save', 'location', 'data', 'saved', 'the', 'get', 'set', 'manager', 'component', 'name'))


n = 0
report = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '&ISaveDataScope.GetOrCreateComponent' not in s:
        continue
    rel = os.path.relpath(f, SRC)
    sites = []
    for m in GGVM.finditer(s):
        # the method: back to its header line, forward to the brace closing it at the header's indentation
        hdrs = list(HDR.finditer(s, 0, m.start()))
        if not hdrs:
            report.append(f'{rel}: no method header'); continue
        h = hdrs[-1]
        hdr_start = h.start(); mstart = h.end()
        mend = s.find('\n' + h['ind'] + '}\n', m.end())
        before = s[hdr_start:m.start()]
        after = s[m.end():mend]
        def arg(a, prop):
            if a.startswith('\\"'):
                return a.replace('\\"', '"')
            locs = re.findall(r'string (\w+) = ([\w.]+)\.' + prop + ';', before)
            return locs[-1][0] if locs else None
        ns, name = arg(m['a1'], 'Namespace'), arg(m['a2'], 'Name')
        scope = re.findall(r'ISaveDataScope (\w+) = ', before) or re.findall(r'ISaveDataScope (\w+)[,)]', s[hdr_start:mstart + 2])
        locexpr = re.findall(r'string \w+ = ([\w.]+)\.Namespace;', before)
        T = m['rett']
        if T is None:
            u = re.search(r'__Rewind\.Reference<(?P<t>[\w.<>]+)>\(' + m['res'] + r'\)', after)
            T = u['t'] if u else None
        sites.append(dict(m=m, ns=ns, name=name, scope=scope[-1] if scope else None, loc=locexpr[-1] if locexpr else None, T=T,
                          before=(hdr_start, m.start()), after=(m.end(), mend)))
    # base-typed sites: borrow T from a site with the same location expression
    for st in sites:
        if st['T'] in (None, BASE):
            other = [o['T'] for o in sites if o is not st and o['loc'] == st['loc'] and o['T'] not in (None, BASE)]
            if other: st['T'] = other[0]
    # still base-typed: the file's only save-component class, else the class whose name shares most words with the
    # location expression (e.g. InProgressRunSaveLocation -> InProgressRunSaveData)
    file_types = SUBCLASS.findall(s)
    for st in sites:
        if st['T'] in (None, BASE):
            if len(file_types) == 1:
                st['T'] = file_types[0]
            else:
                cands = file_types or list(ALL_TYPES)
                key = words(st['loc']) | words(os.path.splitext(os.path.basename(f))[0])
                scored = sorted(((len(key & words(t)), t) for t in cands), reverse=True)
                if scored and scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
                    st['T'] = scored[0][1]
    out = s
    for st in sorted(sites, key=lambda x: -x['m'].start()):
        m = st['m']
        if None in (st['ns'], st['name'], st['scope'], st['T']) or st['T'] == BASE:
            report.append(f"{rel}:{s.count(chr(10), 0, m.start()) + 1} ns {st['ns']} name {st['name']} scope {st['scope']} T {st['T']}")
            continue
        if not m['rett'] and re.search(r'(?<![\w.<(])' + m['res'] + r'(?![\w)])', re.sub(r'__Rewind\.Reference<[\w.<>]+>\(' + m['res'] + r'\)', '', s[m.end():st['after'][1]])):
            report.append(f"{rel}:{s.count(chr(10), 0, m.start()) + 1} result {m['res']} used as a number (hand repair)")
            continue
        tname = st['T']
        tfile = ALL_TYPES.get(tname)
        if tfile and os.path.normcase(tfile) != os.path.normcase(f):
            nsm = re.search(r'(?m)^namespace ([\w.]+)', open(tfile, encoding='utf-8').read())
            if nsm: tname = nsm.group(1) + '.' + tname
        st['T'] = tname
        call = f"{st['scope']}.GetOrCreateComponent<{st['T']}>({st['ns']}, {st['name']})"
        ind = m['ind']
        if m['rett']:
            new = f"{ind}return {call}; // REPAIRED (port/REPAIRS.md #087)\n"
            tail_fix = lambda t: t
        else:
            res = m['res']
            new = f"{ind}{st['T']} {res}_obj = {call}; // REPAIRED (port/REPAIRS.md #087)\n"
            tail_fix = lambda t, res=res: re.sub(r'__Rewind\.Reference<([\w.<>]+)>\(' + res + r'\)', lambda k: f'(({k.group(1)}){res}_obj)', t)
        a0, a1 = st['after']
        b0, b1 = st['before']
        before_txt = out[b0:b1]
        # the dispatch search: take its fallback branch, with the slow-path load 0
        idx = [mm for mm in SEARCH_IF.finditer(before_txt)]
        if idx:
            last = idx[-1]
            before_txt = before_txt[:last.start()] + 'if (true) /* REPAIRED (port/REPAIRS.md #087): interface-dispatch search */' + before_txt[last.end():]
        out = out[:b0] + before_txt + new + tail_fix(out[m.end():a1]) + out[a1:]
        n += 1
    # slow-path loads left anywhere in the file's repaired methods -> 0
    out = SLOW.sub(lambda k: f"{k['ind']}long {k['v']} = 0L; // REPAIRED (port/REPAIRS.md #087): interface-dispatch slow path", out)
    if out != s:
        open(f, 'w', encoding='utf-8', newline='').write(out)
print(f'087: ISaveDataScope.GetOrCreateComponent calls restored {n}' + (f'; not resolved ({len(report)}): ' + '; '.join(report) if report else ''))
