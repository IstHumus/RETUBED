"""Global (see port/REPAIRS.md #007):

(a) LOST `this` RECEIVER — silent wrong code, not counted as a gap by Rewind.
    Rewind writes `((T)null).Member(...)` when it lost track of the receiver (kept by the native code in a callee-saved
    register): "an instance method called on an object the code did not keep". Where it type-checks this compiles and
    throws NullReferenceException at run time. 340 sites / 72 files at the time of writing.
    Same for `__Rewind.Reference<T>(flag ? 1 : 0).Member` (x0 held a bool result, then `this` again; ~49 sites) —
    an explicit gap rather than a silent one; unresolved sites of this form are left as they are.
    Rewritten to `this.Member(...)` ONLY when all hold:
      * T is the enclosing class or one of its (transitive) bases,
      * the enclosing method is an instance method (not static),
      * the same method also uses Member unqualified or via `this.` (evidence the receiver in this method is `this`).
    All other sites are listed (port/patches/007_unresolved.txt) for review by hand.
(b) CS0051: Roslyn emits local functions / lambdas as `internal` methods (`CG_Outer_g__Inner_N_M`) whose parameters
    can be private nested display classes — legal IL, illegal C#. Made `private` (only reachable from their own type).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end, report_path

NUL = re.compile(r'(?:\(\((?P<T>[\w.]+(?:<[^()]*?>)?)\)null\)|__Rewind\.Reference<(?P<T2>[\w.]+(?:<[^()]*?>)?)>\((?:\w+ \? 1 : 0|(?:\((?:uint|int|long|ulong|nint)\))?\w+)\))\.(?P<m>\w+)')
CLS = re.compile(r'\b(?:class|struct)\s+(\w+)(?:<[^>\n]*>)?\s*(?::\s*([^{\n]+))?')
SIG = re.compile(r'^(?P<ind>\t+)(?:\[[^\n]*\]\s*)*(?P<mods>(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|extern|async|new|readonly)\s+)+)[\w<>\[\],.? ]+?\s+\w+\s*(?:<[^>\n]*>)?\s*\([^\n]*\)\s*(?:where [^\n]*)?\n(?P=ind)\{', re.M)
LOCALFN = re.compile(r'^(\t+)internal (static )?(?=[^\n]*\bCG_\w+_g__\w+\()', re.M)

files = glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True)
bases = {}
for f in files:
    for m in CLS.finditer(open(f, encoding='utf-8').read()):
        bases.setdefault(m.group(1), set()).update(x.strip().split('<')[0].split('.')[-1] for x in (m.group(2) or '').split(',') if x.strip())

def ancestors(c):
    seen, todo = set(), [c]
    while todo:
        for b in bases.get(todo.pop(), ()):
            if b not in seen: seen.add(b); todo.append(b)
    return seen

fixed = 0; unresolved = []; inferred = []; access = 0
for f in files:
    s = open(f, encoding='utf-8').read(); orig = s
    s, n = LOCALFN.subn(lambda m: f'{m.group(1)}private {m.group(2) or ""}', s); access += n
    if 'null).' in s or '__Rewind.Reference<' in s:
        # method spans in this file
        spans = []
        for sm in SIG.finditer(s):
            try: spans.append((sm.start(), _block_end(s, sm.end() - 1), 'static' in sm['mods'].split()))
            except ValueError: pass
        # class spans: the enclosing class is the innermost class whose braces contain the site (the last class
        # declared before the site may be a nested class that has already closed)
        cspans = []
        for c in CLS.finditer(s):
            try: cspans.append((c.start(), _block_end(s, s.index('{', c.end())), c))
            except ValueError: pass
        edits = []
        for m in NUL.finditer(s):
            rel = os.path.relpath(f, SRC); line = s.count('\n', 0, m.start()) + 1
            mT = m['T'] or m['T2']
            meth =[sp for sp in spans if sp[0] <= m.start() < sp[1]]
            encl = [c for a_, z_, c in cspans if a_ <= m.start() < z_]
            cname = encl[-1].group(1) if encl else None
            T = mT.split('<')[0].split('.')[-1]
            why = None
            recv = 'this'
            if not meth: why = 'no enclosing method found'
            elif meth[-1][2]: why = 'static method'
            elif cname and (T == cname or T in ancestors(cname)):
                a, z, _ = meth[-1]
                body = s[a:z]
                evidence = re.search(r'(?<![\w.)\]])' + re.escape(m['m']) + r'\s*[(<]|\bthis\.' + re.escape(m['m']) + r'\b', body)
                if not evidence:
                    # sole candidate: nothing in the method (signature included) or the class's fields can hold
                    # another T, so the only T the native code can have had in hand is `this`
                    ca, cz, _ = [sp for sp in cspans if sp[2] is encl[-1]][0]
                    cls_fields = re.search(r'^\t+(?:\[[^\]\n]*\]\s*)*(?:(?:public|private|protected|internal|static|readonly|new)\s+)+'
                                           + re.escape(T) + r'(?:<[^>\n]*>)?(?:\[\])?\s+\w+\s*[;=]', s[ca:cz], re.M)
                    rest = NUL.sub('', body)
                    rest = re.sub(r'//[^\n]*|"(?:[^"\\\n]|\\.)*"', '', rest)    # mentions in strings/comments do not count
                    if re.search(r'\b' + re.escape(T) + r'\b', rest) or cls_fields:
                        why = f'no unqualified use of {m["m"]} in the method'
                    else:
                        inferred.append(f'{rel}:{line}  {m.group(0)} -> this.{m["m"]} (sole candidate)')
            elif cname and cname.startswith('CG_'):
                # compiler state machine / display class: the outer object lives in CG__4__this
                decl = encl[-1]
                cls_end = [sp for sp in cspans if sp[2] is decl][0][1]
                fm = re.search(r'public ([\w.]+(?:<[^>\n]*>)?) CG__4__this;', s[decl.end():cls_end])
                ftype = fm.group(1).split('<')[0].split('.')[-1] if fm else None
                a, z, _ = meth[-1]
                body = s[a:z]
                if not ftype: why = f'{T}: {cname} has no CG__4__this'
                elif ftype != T and T not in ancestors(ftype): why = f'{T} is not CG__4__this type {ftype} or a base'
                elif re.search(r'\bCG__4__this\.' + re.escape(m['m']) + r'\b', body): recv = 'CG__4__this'
                else:
                    # inference: CG__4__this is the only T-typed slot in the class and the method declares no T local
                    other_fields = [g.group(1) for g in re.finditer(r'(?:public|private|internal) ([\w.]+)(?:<[^>\n]*>)? (\w+);', s[decl.end():cls_end])
                                    if g.group(2) != 'CG__4__this' and (g.group(1).split('.')[-1] == T or T in ancestors(g.group(1).split('.')[-1]))]
                    t_locals = re.search(r'(?<![\w.])' + re.escape(mT) + r'\s+\w+\s*[=;]', body)
                    if other_fields or t_locals: why = f'ambiguous receiver for {m["m"]} (other {T} slots/locals)'
                    else: recv = 'CG__4__this'; inferred.append(f'{rel}:{line}  {m.group(0)} -> CG__4__this.{m["m"]}')
            else: why = f'{T} is not {cname} or a base'
            if why: unresolved.append(f'{rel}:{line}  {m.group(0)}  -- {why}')
            else: edits.append((m.start(), m.end(), f'{recv}.{m["m"]}'))
        for a, z, t in sorted(edits, reverse=True): s = s[:a] + t + s[z:]
        fixed += len(edits)
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
out = report_path('007_unresolved.txt')
open(out, 'w', encoding='utf-8').write('\n'.join(unresolved) + '\n')
open(report_path('007_inferred.txt'), 'w', encoding='utf-8').write('\n'.join(inferred) + '\n')
print(f'007: lost-this rewritten {fixed} (of which inferred: {len(inferred)} -> 007_inferred.txt), left for review {len(unresolved)} (-> {os.path.basename(out)}); local-function methods made private {access}')
