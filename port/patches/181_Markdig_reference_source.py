"""BrewedInk.MarkdownSupport.Markdig: the whole assembly from Markdig's own source at the commit the game ships,
rewritten to C# 9 (see port/REPAIRS.md #181). RUNTIME (but no code or content of the game reaches it: see #183).

Which source: the assembly is Markdig (BSD-2-Clause, github.com/xoofx/markdig) built by BrewedInk under its own name;
its metadata keeps Markdig's AssemblyInformationalVersion "0.36.3-alpha.0.6+8e22754db405ccd1ac6b01eca33c8931c56cf6c1"
(MinVer: commit 8e22754db405, 2024-03-29, "Merge pull request #785"), TargetFramework .NETStandard 2.1,
AssemblyConfiguration Release. Checks of that commit against the game build:
  * compiled as netstandard2.1 Release (C# 12, Roslyn 5.12), its types / fields / methods equal the game's metadata
    entry for entry (cecil ApiDiff: 0 differences besides Rewind's __Rewind), and so do declaration order,
    modifiers, constants (ValueStringBuilder.StackallocThreshold = 64, the non-DEBUG / non-NET5 value), parameter
    defaults, attributes and the compiler-generated nested types of all 385 Markdig types;
  * per method (2031): calls / own-field accesses / string literals / float and int constants of the compiled source
    against Rewind's recovery from the machine code differ only by IL2CPP inlining (StringSlice / TextRendererBase
    helpers, CharHelper, ValueStringBuilder, List / Span accessors) and Rewind's placeholders.
Unity compiles C# 9, the source is C# 12, so it is rewritten mechanically (_analysis/work/ui-libs/notes/
downlevel_markdig.py): every #if decided for netstandard2.1 Release; `#undef DEBUG` and `#nullable enable` on top
of each file (Debug.Assert stays out, as in the Release build, whatever Unity defines); global usings -> usings;
file-scoped namespaces -> blocks; 12 primary constructors -> explicit constructors (they only fed initialisers);
56 collection expressions -> the creation C# 12 emits for their target (new T[] {...}, Array.Empty<T>(),
new List<T>() + Add, Enumerable.ToArray for a spread); 2 span `switch`es on constant strings -> ordinal
SequenceEqual tests in arm order; one `scoped` span local -> a conditional stackalloc. The rewrite, compiled with
Unity's Roslyn 4.3.1, has the same calls / fields / literals / constants per method as the C# 12 build; what differs
is compiler-version detail only: method-group delegates are not cached in `<>O` (C# 11), string `switch` hashes
(ComputeStringHash) instead of testing lengths, iterator Dispose leaves the state as is, no RefSafetyRulesAttribute.
The patch deletes Rewind's recovery of the assembly (321 files) after checking that every type it declares is
declared by the source (compiler-generated and embedded-attribute types aside), and writes the 304 source files
from 181_markdig_source.<build>.cs.txt. Markdig's licence: 181_markdig_LICENSE.txt.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC
import gamever

TAG = '// REPAIRED (port/REPAIRS.md #181): Markdig source at 8e22754db405 (BSD-2-Clause), rewritten to C# 9'
ASM = 'BrewedInk.MarkdownSupport.Markdig'
root = os.path.join(SRC, ASM)
if not os.path.isdir(root):
    print('181: no BrewedInk.MarkdownSupport.Markdig in the tree'); sys.exit(0)
table = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'181_markdig_source.{gamever.VERSION}.cs.txt')
if not os.path.exists(table):
    raise SystemExit(f'181: no table for game build {gamever.VERSION} ({table})')
entries = re.findall(r'(?ms)^//== FILE (?P<f>[^\n]+)\n(?P<body>.*?)(?=^//== FILE |\Z)', open(table, encoding='utf-8').read())
if len(entries) != 304: raise SystemExit(f'181: table has {len(entries)} files, expected 304')
marker = os.path.join(SRC, *entries[0][0].split('/'))
if os.path.exists(marker) and open(marker, encoding='utf-8').read().startswith(TAG):
    print('181: already applied'); sys.exit(0)

DECL = re.compile(r'(?m)^\s*(?:\[[^\]\n]*\]\s*)*(?:(?:public|private|internal|protected|static|sealed|abstract|readonly|ref|'
                  r'unsafe|partial|new)\s+)*(?:class|struct|interface|enum|record)\s+(\w+)')
DELEG = re.compile(r'(?m)^\s*(?:(?:public|private|internal|protected|unsafe|new)\s+)*delegate\s+[\w<>\[\],.? ]+?\s(\w+)\s*[<(]')
EMBEDDED = {'EmbeddedAttribute', 'NullableAttribute', 'NullableContextAttribute', 'RefSafetyRulesAttribute', 'Unset'}


def names(text):
    return set(DECL.findall(text)) | set(DELEG.findall(text))


old_files = glob.glob(os.path.join(root, '**', '*.cs'), recursive=True)
old = set()
for f in old_files:
    old |= names(open(f, encoding='utf-8').read())
new = set()
for _, body in entries:
    new |= names(body)
lost = sorted(n for n in old - new if not (n.startswith(('CG_', '__')) or n in EMBEDDED))
if lost: raise SystemExit(f'181: types of the recovered assembly the source lacks: {lost}')
if len(old_files) != 321: raise SystemExit(f'181: the recovered assembly has {len(old_files)} files, expected 321')
for f in old_files:
    os.remove(f)
for dp, dns, fns in sorted(os.walk(root), reverse=True):
    if dp != root and not os.listdir(dp): os.rmdir(dp)
for rel, body in entries:
    p = os.path.join(SRC, *rel.split('/'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8', newline='').write(TAG + '\n' + body)
print(f'181: BrewedInk.MarkdownSupport.Markdig: {len(old_files)} recovered files replaced by {len(entries)} Markdig source files')
