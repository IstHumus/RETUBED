"""BrewedInk.MarkdownSupport.Highlight: the embedded resource DefaultConfiguration reads (see port/REPAIRS.md #185).
RUNTIME (but no code or content of the game reaches the assembly: see #183). PORT-ADDED code. After 182.

DefaultConfiguration() (0x4A8B0A8) parses Assembly.GetExecutingAssembly()
.GetManifestResourceStream("Highlight.Resources.DefaultDefinitions.xml") - the language definitions every
highlighted code block uses (BrewedInk.MarkdownSupport's HighlightUtil builds a DefaultConfiguration in its static
constructor). An assembly Unity compiles from source has no embedded resources, so the stream would be null and the
constructor would throw. The game ships the resource: IL2CPP wrote it to the APK as
assets/bin/Data/Managed/Resources/BrewedInk.MarkdownSupport.Highlight.dll-resources.dat (one resource, 205962
bytes, sha256 fe6f405e...cb396; table 185_highlight_resources.<build>.txt, base64, extracted by
_analysis/work/ui-libs/notes/make_highlight_resource_table.py). This patch adds
PortCompat/PortResources_BrewedInk_MarkdownSupport_Highlight.cs (the bytes, NOT recovered code) and lets
DefaultConfiguration fall back to it when the manifest has no such resource; the bytes then go through the same
StreamReader / XDocument.Parse as in the game.
"""
import os, re, sys, base64, hashlib
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, SRC, build_table_path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = '// REPAIRED (port/REPAIRS.md #185)'
ASM = 'BrewedInk.MarkdownSupport.Highlight'
if not os.path.isdir(os.path.join(SRC, ASM)):
    print('185: no BrewedInk.MarkdownSupport.Highlight in the tree'); sys.exit(0)
table = build_table_path('185_highlight_resources', 'txt')   # derived from the player's APK (recomp/derive)
res = []
for m in re.finditer(r'(?ms)^//== RESOURCE (\S+) (\d+) ([0-9a-f]{64})\n(.*?)(?=^//== |\Z)', open(table, encoding='ascii').read()):
    lines = [l for l in m.group(4).split('\n') if l]
    data = base64.b64decode(''.join(lines))
    if len(data) != int(m.group(2)) or hashlib.sha256(data).hexdigest() != m.group(3):
        raise SystemExit(f'185: resource {m.group(1)}: size / hash mismatch')
    res.append((m.group(1), lines))
if [r[0] for r in res] != ['Highlight.Resources.DefaultDefinitions.xml']: raise SystemExit(f'185: resources {[r[0] for r in res]}')

CONF = ASM + '/Highlight/Configuration/DefaultConfiguration.cs'
OLD = _anchor('A1:12:2:0:126:887c03740f247c57:aa2eaa52e2d9c365899ddb98:b1e751c3c405687f4b3459bc')  # anchor: 2 line(s) of DefaultConfiguration.cs, DefaultConfiguration
NEW = ('			Stream manifestResourceStream = executingAssembly.GetManifestResourceStream("Highlight.Resources.DefaultDefinitions.xml")'
       ' ?? global::Footlong.PortCompat.PortResources_BrewedInk_MarkdownSupport_Highlight.Open("Highlight.Resources.DefaultDefinitions.xml");'
       f' {TAG}: the game\'s embedded resource, from the APK\n')
s = read(CONF)
if NEW in s:
    print('185: already applied'); sys.exit(0)
if s.count(_resolve(s, OLD)) != 1: raise SystemExit(f'185: DefaultConfiguration resource load x{s.count(_resolve(s, OLD))}')
write(CONF, s.replace(_resolve(s, OLD), NEW))

out = ['// Port-added (port/REPAIRS.md #185) - NOT recovered code: the managed resources the game build kept for this',
       '// assembly (APK assets/bin/Data/Managed/Resources/BrewedInk.MarkdownSupport.Highlight.dll-resources.dat), which an',
       '// assembly compiled from source cannot embed.',
       'using System;', 'using System.IO;', '', 'namespace Footlong.PortCompat', '{',
       '\tinternal static class PortResources_BrewedInk_MarkdownSupport_Highlight', '\t{']
for i, (name, lines) in enumerate(res):
    out.append(f'\t\tprivate static readonly string[] Resource{i} = new string[]')
    out.append('\t\t{')
    out += [f'\t\t\t"{l}",' for l in lines]
    out.append('\t\t};')
    out.append('')
out.append('\t\tpublic static Stream Open(string name)')
out.append('\t\t{')
for i, (name, _) in enumerate(res):
    out.append(f'\t\t\tif (name == "{name}")')
    out.append('\t\t\t{')
    out.append(f'\t\t\t\treturn new MemoryStream(Convert.FromBase64String(string.Concat(Resource{i})), false);')
    out.append('\t\t\t}')
out += ['\t\t\treturn null;', '\t\t}', '\t}', '}', '']
rel = ASM + '/PortCompat/PortResources_BrewedInk_MarkdownSupport_Highlight.cs'
os.makedirs(os.path.dirname(path(rel)), exist_ok=True)
write(rel, '\n'.join(out))
print(f'185: Highlight: DefaultDefinitions.xml ({sum(len(l) for l in res[0][1]) * 3 // 4} bytes) as a port-added resource')
