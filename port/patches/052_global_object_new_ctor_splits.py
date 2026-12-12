"""Global (see port/REPAIRS.md #052): `new T(args)` split into allocation + `..ctor` call (what #005 left).

IL2CPP allocates, runs inlined field initializers, then calls the constructor:
  (a) `T v = (T)FormatterServices.GetUninitializedObject(typeof(T)); v.f = c; ...; [(Base)]v..ctor(args);`
      -> `T v = new T(args);` (the field initializers and a derived class's empty constructor are T's own).
  (b) `long V = __Rewind.Opaque<long>("__ObjectNew(...)"); __Rewind.Reference<T>(V)..ctor(args);` - the object
      lives only as a raw pointer in a `long` -> a typed local `T V__obj = new T(args);` (V keeps a non-zero handle
      value), every `__Rewind.Reference<X>(V)` in the method reads `V__obj`, and copies `A = V;` / `A = 0L;` of the
      handle are mirrored onto `A__obj` so the object follows the same data flow.
Delegate constructions (`Predicate<object>..ctor(target, fnptr)` with an unresolved method pointer) and allocations of
unknown type (`Reference<object>`) are left for hand repair.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

stats = dict(uninit=0, objnew=0, chained=0, refs=0)
UNINIT = re.compile(r'(?m)^(?P<i>[ \t]*)(?P<T>[\w.<>]+) (?P<v>\w+) = \((?P=T)\)FormatterServices\.GetUninitializedObject\(typeof\((?P=T)\)\);\n'
                    r'(?P<inits>(?:[ \t]*(?P=v)\.\w+ = [^;\n]+;\n)*)'
                    r'[ \t]*(?:\(\([\w.<>]+\)(?P=v)\)|(?P=v))\.\.ctor\((?P<args>[^;\n]*)\);\n')
OBJNEW = re.compile(r'(?m)^(?P<i>[ \t]*)(?P<decl>long )?(?P<V>\w+) = __Rewind\.Opaque<long>\("__ObjectNew\([^"\n]*\)"\);\n'
                    r'[ \t]*__Rewind\.Reference<(?P<T>[\w.<>, ]+)>\((?P=V)\)\.\.ctor\((?P<args>[^;\n]*)\);\n')
SIG = re.compile(r'^(?P<ind>\t+)(?:\[[^\n]*\]\s*)*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|extern|async|new|readonly)\s+)*'
                 r'(?!(?:while|if|for|foreach|switch|using|lock|catch|fixed|return|else|do|try|unsafe|new)\b)[\w<>\[\],.? ]+?\s+\w+\s*(?:<[^<>\n]+>)?\s*\([^\n]*\)\s*(?::\s*(?:base|this)\([^\n]*\))?\s*(?:where [^\n]*)?\n(?P=ind)\{', re.M)


def uninit(m):
    stats['uninit'] += 1
    return f"{m['i']}{m['T']} {m['v']} = new {m['T']}({m['args']}); // REPAIRED (port/REPAIRS.md #052)\n"


for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '..ctor(' not in s: continue
    orig = s
    s = UNINIT.sub(uninit, s)
    if '__ObjectNew' in s:
        for m in reversed(list(SIG.finditer(s))):
            o = m.end() - 1
            try: z = _block_end(s, o)
            except ValueError: continue
            body = s[o:z]; b0 = body
            objs = {}
            def objnew(mm):
                T = mm['T']
                if T == 'object' or T.startswith(('Predicate<', 'Action<', 'Func<')): return mm.group(0)
                objs[mm['V']] = T; stats['objnew'] += 1
                decl = f"{T} {mm['V']}__obj = " if mm['decl'] else f"{mm['V']}__obj = "
                return (f"{mm['i']}{mm['decl'] or ''}{mm['V']} = 1L; // REPAIRED (port/REPAIRS.md #052): object handle\n"
                        f"{mm['i']}{decl}new {T}({mm['args']});\n")
            body = OBJNEW.sub(objnew, body)
            if not objs: continue
            # handle copies follow the object
            changed = True
            while changed:
                changed = False
                for mm in list(re.finditer(r'(?m)^(?P<i>[ \t]*)(?P<A>\w+) = (?P<B>\w+);\n', body)):
                    A, B = mm['A'], mm['B']
                    if B in objs and A not in objs and A + '__obj' not in body:
                        objs[A] = objs[B]
                        body = body.replace(mm.group(0), mm.group(0) + f"{mm['i']}{A}__obj = {B}__obj;\n", 1)
                        stats['chained'] += 1; changed = True
                        break
            for V in objs:
                body = re.sub(r'(?m)^(?P<i>[ \t]*)' + V + r' = 0L;\n', lambda mm: mm.group(0) + f"{mm['i']}{V}__obj = null;\n", body)
                n0 = len(re.findall(r'__Rewind\.Reference<[\w.<>, ]+>\(' + V + r'\)', body))
                body = re.sub(r'__Rewind\.Reference<(?P<X>[\w.<>, ]+)>\(' + V + r'\)',
                              lambda mm: f'{V}__obj' if mm['X'] == objs[V] else f"(({mm['X']})(object){V}__obj)", body)
                stats['refs'] += n0
                # declare V__obj next to V's own declaration when it is declared without initializer (`long V;`)
                if not re.search(r'\b' + re.escape(objs[V]) + r' ' + V + r'__obj\b', body):
                    body, k = re.subn(r'(?m)^(?P<i>[ \t]*)long ' + V + r';\n', lambda mm: mm.group(0) + f"{mm['i']}{objs[V]} {V}__obj = null;\n", body, count=1)
                    if not k:   # declared with an initializer elsewhere (e.g. `long V = 0L;`)
                        body = re.sub(r'(?m)^(?P<i>[ \t]*)long ' + V + r' = [^;\n]+;\n', lambda mm: mm.group(0) + f"{mm['i']}{objs[V]} {V}__obj = null;\n", body, count=1)
            if body != b0: s = s[:o] + body + s[z:]
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print('052:', stats)
