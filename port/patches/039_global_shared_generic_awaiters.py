"""Global (see port/REPAIRS.md #039): awaiters in async state machines copied through shared-generic code.

The compiler-generated async state machines await Awaitable<T> / ContentLoadRequestAwaiter<T> / AsyncInstantiateOperation<T>.
IL2CPP shares the awaiter code over reference types, so Rewind wrote the copies through `<object>` instantiations and
field by field:
    awaiter3._coroutine = (Awaitable<object>)(object)awaiter11._coroutine;     (Awaitable<T>.Awaiter: one field)
    CG__t__builder.AwaitUnsafeOnCompleted(ref *(Awaitable<GameObject>.Awaiter*)(&awaiter), ref this);
* in a method whose only concrete instantiation of the wrapper is X, `Wrapper<object>` -> `Wrapper<X>`
  (Awaitable, ContentLoadRequestAwaiter, IContentLoadRequest, AsyncInstantiateOperation)
* whole-awaiter copies done field by field -> `a = b;` (_coroutine | _loadRequest | _awaitable+_op)
* `ref *(T*)(&v)` -> `ref v` (a reinterpretation that is the identity once the types agree)
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

WRAPPERS = ['Awaitable', 'ContentLoadRequestAwaiter', 'IContentLoadRequest', 'AsyncInstantiateOperation']
SIG = re.compile(r'^(?P<ind>\t+)(?:\[[^\n]*\]\s*)*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|extern|async|new)\s+)+'
                 r'[\w<>\[\],.? ]+?\s+\w+\s*(?:<[^<>\n]+>)?\s*\([^\n]*\)\s*(?:where [^\n]*)?\n(?P=ind)\{', re.M)
stats = dict(unified=0, copies=0, refcasts=0)

for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    if not any(w + '<object>' in s for w in WRAPPERS) and '._coroutine' not in s and '._awaitable' not in s and '._loadRequest' not in s:
        continue
    for m in reversed(list(SIG.finditer(s))):
        o = m.end() - 1
        try: z = _block_end(s, o)
        except ValueError: continue
        body = s[o:z]; b0 = body
        for w in WRAPPERS:
            if w + '<object>' not in body: continue
            xs = {x for x in re.findall(r'\b' + w + r'<([\w.]+)>', body) if x != 'object'}
            if len(xs) == 1:
                x = xs.pop(); stats['unified'] += body.count(w + '<object>')
                body = re.sub(r'\b' + w + r'<object>', f'{w}<{x}>', body)
        # identity casts left behind by the unification
        body = re.sub(r'\((Awaitable<[\w.]+>|IContentLoadRequest<[\w.]+>)\)\(object\)', '', body)
        body, n = re.subn(r'(?m)^(?P<i>[ \t]*)(?P<a>[\w@]+)\.(?:_coroutine|_loadRequest) = (?:\([^()\n]+\))?(?P<b>[\w@]+)\.(?:_coroutine|_loadRequest);', r'\g<i>\g<a> = \g<b>;', body)
        stats['copies'] += n
        body, n = re.subn(r'(?m)^(?P<i>[ \t]*)(?P<a>[\w@]+)\._awaitable = (?P<b>[\w@]+)\._awaitable;\n[ \t]*(?P=a)\._op = (?P=b)\._op;', r'\g<i>\g<a> = \g<b>;', body)
        stats['copies'] += n
        body, n = re.subn(r'ref \*\([\w.<>, ]+\*\)\(&([\w@]+)\)', r'ref \1', body)
        stats['refcasts'] += n
        # awaiter moved out of the state machine field through two temporaries, the field cleared in between
        body, n = re.subn(r'(?m)^(?P<i>[ \t]*)[\w.<>]+ (?P<t1>\w+) = (?P<A>[\w@]+)\._awaitable;\n[ \t]*[\w.<>]+ (?P<t2>\w+) = (?P=A)\._op;\n'
                          r'(?P<mid>(?:[ \t]*[^\n]*\n){0,3}?)[ \t]*(?P<B>[\w@]+)\._awaitable = (?P=t1);\n[ \t]*(?P=B)\._op = (?P=t2);\n',
                          lambda mm: f"{mm['i']}{mm['B']} = {mm['A']};\n{mm['mid']}", body)
        stats['copies'] += n
        # ((T*)(&v))->M(  : v was declared with the shared `<object>` instantiation of T -> declare it as T, call directly
        for pm in list(re.finditer(r'\(\((?P<T>[\w.<>, ]+)\*\)\(&(?P<v>[\w@]+)\)\)->', body)):
            T, v = pm['T'], pm['v']
            shared = re.sub(r'<[\w.]+>', '<object>', T, count=1)
            body = re.sub(r'\b' + re.escape(shared) + r'(\s+' + re.escape(v) + r'\b)', T + r'\1', body)
            body = body.replace(pm.group(0), v + '.'); stats['refcasts'] += 1
        if body != b0: s = s[:o] + body + s[z:]
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print('039:', stats)
