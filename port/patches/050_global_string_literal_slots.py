"""Global (see port/REPAIRS.md #050): string literals referenced by the address of their IL2CPP literal slot.

Where the code takes a `ref` to a string literal (`cond ? ref "Locked" : ref item.name`, the C# compiler's shape for
a conditional over two string *variables*), Rewind printed the literal's runtime slot: `ref *(string*)174160328L`.
The slot (in libil2cpp.so .data) holds IL2CPP's encoded metadata usage `(type << 29) | (index << 1) | 1`; type 5 is a
string literal and `index` its entry in global-metadata.dat (v39: section 0 = literal index table, section 1 = UTF-8
data). Decoded once from the shipped binaries into 050_string_literals.<game build>.tsv (address -> text). Each site becomes a ref
to a static copy of the literal: `ref global::Footlong.PortCompat.PortLiterals.L174160328` ("Locked").
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, build_table

HERE = os.path.dirname(os.path.abspath(__file__))
table = {}
for line in open(build_table('050_string_literals'), encoding='utf-8-sig').read().split('\n'):
    if line.strip():
        a, _, t = line.partition('\t'); table[a.strip()] = t
used = {}
n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '*(string*)' not in s: continue
    asm = os.path.relpath(f, SRC).split(os.sep)[0]
    def rep(m):
        global n
        a = m.group(1)
        if a not in table: return m.group(0)
        used.setdefault(asm, set()).add(a); n += 1
        return f'global::Footlong.PortCompat.PortLiterals.L{a}'
    t = re.sub(r'\*\(string\*\)(\d+)L', rep, s)
    if t != s: open(f, 'w', encoding='utf-8', newline='').write(t)
for asm, addrs in used.items():
    p = os.path.join(SRC, asm, 'Footlong', 'PortCompat', 'PortLiterals.cs')
    have = set(re.findall(r'public static string L(\d+)', open(p, encoding='utf-8').read())) if os.path.exists(p) else set()
    allx = sorted(have | addrs)
    body = '\n'.join(f'\t\tpublic static string L{a} = "{table[a]}";' for a in allx)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8', newline='').write(
        '// Port-added (port/REPAIRS.md #050) - NOT recovered code: string literals the recovered code takes a `ref` to,\n'
        '// decoded from their IL2CPP literal slots (address in the name).\nnamespace Footlong.PortCompat\n{\n'
        '\tinternal static class PortLiterals\n\t{\n' + body + '\n\t}\n}\n')
print(f'050: string literal slots resolved {n}')
