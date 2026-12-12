"""Global (see port/REPAIRS.md #051): calls through `((T*)(&v))->M()` / `ref *(T*)(&v)` on managed structs (CS0208).

Under full generic sharing IL2CPP compiles List<SL_LessonButton>.Enumerator.MoveNext as the shared
List<object>.Enumerator code, so Rewind declares the local with the shared type (`List<object>.Enumerator v`) and
reinterprets it at each call: `((List<SL_LessonButton>.Enumerator*)(&v))->MoveNext()`. A pointer to a struct holding
references is illegal in C# (CS0208). The local's real type is T: re-declare it as T and call it directly
(`v.MoveNext()`, `ref v`). #039 did this inside the awaiter files only; this is every method.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

SIG = re.compile(r'^(?P<ind>\t+)(?:\[[^\n]*\]\s*)*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|extern|async|new|readonly)\s+)*'
                 r'(?!(?:while|if|for|foreach|switch|using|lock|catch|fixed|return|else|do|try|unsafe|new)\b)[\w<>\[\],.? ]+?\s+\w+\s*(?:<[^<>\n]+>)?\s*\([^\n]*\)\s*(?:where [^\n]*)?\n(?P=ind)\{', re.M)
CALL = re.compile(r'\(\((?P<T>[\w.<>, ]+)\*\)\(&(?P<v>[\w@]+)\)\)->')
REF = re.compile(r'ref \*\((?P<T>[\w.<>, ]+)\*\)\(&(?P<v>[\w@]+)\)')
stats = dict(calls=0, refs=0, redeclared=0)


def shared_of(T):
    """List<X>.Enumerator -> List<object>.Enumerator (first generic argument list only, any arity)."""
    m = re.search(r'<([^<>]+)>', T)
    if not m: return None
    args = ', '.join('object' for _ in m.group(1).split(','))
    return T[:m.start()] + '<' + args + '>' + T[m.end():]


for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '*)(&' not in s: continue
    orig = s
    for m in reversed(list(SIG.finditer(s))):
        o = m.end() - 1
        try: z = _block_end(s, o)
        except ValueError: continue
        body = s[o:z]; b0 = body
        for rx, key in ((CALL, 'calls'), (REF, 'refs')):
            for pm in list(rx.finditer(body)):
                T, v = pm['T'], pm['v']
                decl = re.search(r'(?<![\w.<])(?P<D>[\w.<>, ]+?)\s+' + re.escape(v) + r'\b\s*(?:=|;)', body)
                D = decl['D'].strip() if decl else None
                if D == T:
                    pass
                elif D is not None and shared_of(T) == D:
                    body = body[:decl.start('D')] + T + body[decl.end('D'):]; stats['redeclared'] += 1
                else:
                    continue   # declared elsewhere (field / parameter) or a genuinely different type: leave it
                body = body.replace(pm.group(0), (v + '.') if key == 'calls' else ('ref ' + v)); stats[key] += 1
        if body != b0: s = s[:o] + body + s[z:]
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print('051:', stats)
