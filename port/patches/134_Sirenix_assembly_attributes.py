"""Sirenix: the assemblies' own assembly-level attributes (see port/REPAIRS.md #134). RUNTIME. After 133.

Rewind's source has no `[assembly: ...]` attributes, and for Odin they are behavior: FormatterLocator builds its
formatter table by scanning loaded assemblies for RegisterFormatter / RegisterFormatterLocator, and
DictionaryKeyUtility for RegisterDictionaryKeyPathProvider. Without them every type falls back to the reflection
formatter (an array, a dictionary, a Vector3 ... would be written / read member by member, not in Odin's format).
The table (134_sirenix_assembly_attributes.<build>.cs.txt) is generated from the game build's metadata by
_analysis/tools/cecil/AsmAttrsCs.dll (compiler-made attributes left out), one section per assembly; this patch writes
each section as <asm>/Properties/AssemblyAttributes.cs.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import write, build_table_path, path, SRC

if not os.path.isdir(os.path.join(SRC, 'Sirenix.Serialization')):
    print('134: no Sirenix in the tree'); sys.exit(0)

text = open(build_table_path('134_sirenix_assembly_attributes', 'cs.txt'), encoding='utf-8').read()
sections = {}
cur = None
for line in text.split('\n'):
    if line.startswith('//== '):
        cur = line[5:].strip(); sections[cur] = []; continue
    if cur and line.strip(): sections[cur].append(line)
n = 0
for asm, lines in sections.items():
    if not os.path.isdir(os.path.join(SRC, asm)): raise SystemExit(f'134: {asm} not in the tree')
    os.makedirs(path(os.path.join(asm, 'Properties')), exist_ok=True)
    write(os.path.join(asm, 'Properties', 'AssemblyAttributes.cs'),
          '// GENERATED (port/REPAIRS.md #134) from the game build\'s assembly metadata.\n' + '\n'.join(lines) + '\n')
    n += sum(1 for l in lines if l.startswith('[assembly:'))
print(f'134: {n} assembly attributes in {len(sections)} Sirenix assemblies')
