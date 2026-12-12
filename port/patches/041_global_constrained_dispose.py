"""Global (see port/REPAIRS.md #041): constrained interface calls rendered as boxing casts.

ILSpy writes a `constrained.` call on a struct as `((IDisposable)e/*cast due to constrained. prefix*/).Dispose()`. In C#
that boxes the struct; Burst refuses it (BC1002 "Unable to find interface method IDisposable.Dispose() from type
object", found by the first real Unity compile of FootlongAI). The IL called the struct's own Dispose -> `e.Dispose()`.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'cast due to constrained. prefix' not in s: continue
    t, k = re.subn(r'\(\((?:System\.)?IDisposable\)([\w.@]+)/\*cast due to constrained\. prefix\*/\)\.Dispose\(\)', r'\1.Dispose()', s)
    if k: open(f, 'w', encoding='utf-8', newline='').write(t); n += k
print(f'041: constrained Dispose calls un-boxed {n}')
