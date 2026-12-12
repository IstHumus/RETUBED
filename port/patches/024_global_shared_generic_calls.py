"""Global (see port/REPAIRS.md #024): calls into shared generic code came back as `<object>` instantiations.

IL2CPP compiles one body for every reference-type instantiation of a generic method ("shared by every instantiation
over classes") and passes the real type in a hidden runtime-generic-context argument. Rewind cannot tell which
instantiation the caller meant, notes it, and writes the call over `object`:
    return (T)this.GetComponent<object>(ns, name);
    return this.TryGetComponent<object>(ns, name, out System.Runtime.CompilerServices.Unsafe.As<T, object>(ref component));
When the *calling* method is itself generic in a single type parameter T, the hidden context it forwards is its own
T (that is the only type it has), so the call is `Name<T>(...)`. Rewritten only in methods carrying the Rewind note
and with exactly one type parameter; the cast to T, the Unsafe.As out-argument and the empty `__rgctx()` probe go.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end, report_path

NOTE = re.compile(r'[ \t]*__Rewind\.Note\("(?P<txt>[^"\n]*which instantiation of (?P<callee>[\w.]+) is called was not recovered \(its code is shared by every instantiation over classes\)[^"\n]*)"\);\n')
SIG = re.compile(r'^(?P<ind>\t+)(?:\[[^\n]*\]\s*)*(?:(?:public|private|protected|internal|static|override|virtual|abstract|sealed|unsafe|extern|async|new)\s+)+'
                 r'[\w<>\[\],.? ]+?\s+(?P<name>\w+)\s*<(?P<tps>[^<>\n]+)>\s*\([^\n]*\)\s*(?:where [^\n]*)?\n(?P=ind)\{', re.M)
PROBE = re.compile(r'[ \t]*if \(__Rewind\.Opaque<long>\("__rgctx\(\)"\) == 0L\)\n[ \t]*\{\n[ \t]*\}\n')

stats = dict(methods=0, calls=0, skipped=0)
skipped = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'shared by every instantiation over classes' not in s: continue
    orig = s
    for sm in reversed(list(SIG.finditer(s))):
        a, z = sm.end() - 1, _block_end(s, sm.end() - 1)
        body = s[a:z]
        nm = NOTE.search(body)
        if not nm: continue
        tps = [t.strip() for t in sm['tps'].split(',')]
        callee = nm['callee'].split('.')[-1]
        call = re.compile(r'(?P<cast>\(' + (re.escape(tps[0]) if len(tps) == 1 else 'X') + r'\))?(?P<recv>(?:[\w.]+\.)?)' + re.escape(callee) + r'<object>\(')
        if len(tps) != 1 or not call.search(body):
            stats['skipped'] += 1; skipped.append(f'{os.path.relpath(f, SRC)}: {sm["name"]}<{sm["tps"]}> -> {callee}'); continue
        T = tps[0]
        body, n = call.subn(lambda m: f"{m['recv']}{callee}<{T}>(", body)
        body = re.sub(r'out System\.Runtime\.CompilerServices\.Unsafe\.As<' + re.escape(T) + r', object>\(ref (\w+)\)', r'out \1', body)
        rest = nm['txt'].replace(f'which instantiation of {nm["callee"]} is called was not recovered (its code is shared by every instantiation over classes)', '')
        rest = re.sub(r'(?:;\s*){2,}', '; ', rest).strip('; ')
        others = [p for p in rest.split('; ') if p and not p.startswith('Rgctx value used as data') and not re.match(r'\d+ part\(s\) of this method', p)]
        ind = nm.group(0)[:len(nm.group(0)) - len(nm.group(0).lstrip())]
        repl = f'{ind}// REPAIRED (port/REPAIRS.md #024): shared-generic call restored to {callee}<{T}>.\n'
        if others: repl += f'{ind}__Rewind.Note("{"; ".join(others)}");\n'
        body = body.replace(nm.group(0), repl, 1)
        body = PROBE.sub('', body, count=1)
        s = s[:a] + body + s[z:]
        stats['methods'] += 1; stats['calls'] += n
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
open(report_path('024_skipped.txt'), 'w', encoding='utf-8').write('\n'.join(skipped) + '\n')
print('024:', stats, '(skipped -> 024_skipped.txt)')
