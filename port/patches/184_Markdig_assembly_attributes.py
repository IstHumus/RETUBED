"""BrewedInk.MarkdownSupport.Markdig: the assembly's own assembly-level attributes (see port/REPAIRS.md #184).
RUNTIME (Markdown.Version). After 181.

Markdig reads one of them: Markdown.Version = typeof(Markdown).Assembly.GetCustomAttribute<AssemblyFileVersionAttribute>()
?.Version ?? "Unknown" - "0.36.3.0" in the game, "Unknown" without the attribute. The table
(184_markdig_assembly_attributes.<build>.cs.txt) is generated from the game build's metadata by
_analysis/tools/cecil/AsmAttrsCs.dll (compiler-made attributes left out) and written as
BrewedInk.MarkdownSupport.Markdig/Properties/AssemblyAttributes.cs. The other three assemblies of this package carry
nothing but AssemblyVersion("0.0.0.0") (LoopScrollRect.Runtime, BrewedInk.MarkdownSupport) or descriptive strings no
code reads (BrewedInk.MarkdownSupport.Highlight), so they get none.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, SRC, build_table_path

ASM = 'BrewedInk.MarkdownSupport.Markdig'
if not os.path.isdir(os.path.join(SRC, ASM)):
    print('184: no BrewedInk.MarkdownSupport.Markdig in the tree'); sys.exit(0)
table = build_table_path('184_markdig_assembly_attributes', 'cs.txt')   # derived from the player's APK (recomp/derive)
lines = open(table, encoding='utf-8').read().split('\n')
if lines[0].strip() != '//== ' + ASM: raise SystemExit('184: table is not for ' + ASM)
body = [l for l in lines[1:] if l.strip()]
if not any('AssemblyFileVersionAttribute("0.36.3.0")' in l for l in body):
    raise SystemExit('184: table lacks AssemblyFileVersion 0.36.3.0')
rel = ASM + '/Properties/AssemblyAttributes.cs'
text = '// GENERATED (port/REPAIRS.md #184) from the game build\'s assembly metadata.\n' + '\n'.join(body) + '\n'
if os.path.exists(path(rel)) and read(rel) == text:
    print('184: already applied'); sys.exit(0)
os.makedirs(os.path.dirname(path(rel)), exist_ok=True)
write(rel, text)
print(f'184: {sum(1 for l in body if l.startswith("[assembly:"))} assembly attributes for {ASM}')
