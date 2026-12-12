"""`__Rewind.Opaque<string>("__load8(174289968L)")` -> the string literal itself (see port/REPAIRS.md #064; as #050).

A string literal loaded from its IL2CPP literal slot where Rewind did not resolve the slot: a placeholder that throws
NotSupportedException at runtime (e.g. TimeStormWeather's slowdown id "timestorm"). The slots were decoded from the
shipped libil2cpp.so + global-metadata.dat with _analysis/tools/literals/make_tables.py (lit.py) into 064_string_literal_loads.<game build>.tsv
(address -> JSON-quoted text); each load becomes the C# literal.
"""
import os, re, sys, glob, json
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, build_table

HERE = os.path.dirname(os.path.abspath(__file__))
table = {}
for line in open(build_table('064_string_literal_loads'), encoding='utf-8').read().split('\n'):
    if line.strip():
        a, _, t = line.partition('\t'); table[a] = json.loads(t)


def cs(t):
    return '"' + t.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t') + '"'


n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__Rewind.Opaque<' not in s: continue
    def rep(m):
        global n
        if m.group(2) not in table: return m.group(0)
        n += 1
        return cs(table[m.group(2)]) if m.group(1) == 'string' else '(object)' + cs(table[m.group(2)])
    t = re.sub(r'__Rewind\.Opaque<(string|object)>\("__load8\((\d+)L\)"\)', rep, s)
    if t != s: open(f, 'w', encoding='utf-8', newline='').write(t)
print(f'064: string literal loads resolved {n}')
