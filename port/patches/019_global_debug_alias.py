"""Global (see port/REPAIRS.md #019): `Debug` is ambiguous between UnityEngine.Debug and System.Diagnostics.Debug.

Found by the first real Unity compile (2026-12-05): 387 CS0104. Rewind writes `using System.Diagnostics;` (for
[DebuggerHidden], Stopwatch, ...) next to `using UnityEngine;`. The shipped IL2CPP corlib had System.Diagnostics.Debug
stripped (nothing used it), so every bare `Debug.` in the game is UnityEngine.Debug; the proxy gate could not see the
clash. Adds `using Debug = UnityEngine.Debug;` after the file's top-level usings where both namespaces are imported and
a bare `Debug.` is used.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

ALIAS = 'using Debug = UnityEngine.Debug;'
USE = re.compile(r'(?<![\w.])Debug\s*\.')
TOP_USING = re.compile(r'^using [\w.]+;\n', re.M)

n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if ALIAS in s or 'using System.Diagnostics;\n' not in s or 'using UnityEngine;\n' not in s or not USE.search(s):
        continue
    last = None
    for m in TOP_USING.finditer(s):
        if s[:m.start()].strip() and not s[:m.start()].rstrip().endswith(';'):
            break                      # stop at the first non-using line (namespace / type)
        last = m
    assert last, f
    s = s[:last.end()] + ALIAS + '\n' + s[last.end():]
    open(f, 'w', encoding='utf-8', newline='').write(s)
    n += 1
print(f'019: Debug alias added to {n} files')
