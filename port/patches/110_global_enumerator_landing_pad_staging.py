"""A List enumerator's landing-pad staging -> dropped (see port/REPAIRS.md #110). RUNTIME. Runs after 099.

Before a try region IL2CPP parks values in a List<T>.Enumerator's slots, which Rewind printed as writes into the
enumerator (through #070's raw view):
    PortRaw_X.Of(ref e)._list = null;
    PortRaw_X.Of(ref e)._index = (int)__Rewind.Opaque<long>("__frame()");
    PortRaw_X.Of(ref e)._version = (int)((ulong)__Rewind.Opaque<long>("__frame()") >> 32);
and in the handler the caught exception travels through the same slot:
    ex = (Exception)(object)(PortRaw_X.Of(ref e)._list = (List<T>)(object)caught);
The `__frame()` reads throw, and where the enumerator is copied afterwards the copy has no list
(ItemFilterDef.DoFilter: every Facility loot / vendor roll, so level generation's post pass failed and the player
was never placed; LootPoint's layout). The staging is dropped and the handler keeps its exception directly.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

RAW = r'global::Footlong\.PortCompat\.PortRaw_\w+\.Of\(ref (\w+)\)'
STAGE = re.compile(r'(?m)^[ \t]*' + RAW + r'\._list = null;\n'
                   r'[ \t]*global::Footlong\.PortCompat\.PortRaw_\w+\.Of\(ref \1\)\._index = \(int\)__Rewind\.Opaque<long>\("__frame\(\)"\);\n'
                   r'[ \t]*global::Footlong\.PortCompat\.PortRaw_\w+\.Of\(ref \1\)\._version = \(int\)\(\(ulong\)__Rewind\.Opaque<long>\("__frame\(\)"\) >> 32\);\n')
CATCH = re.compile(r'(\w+) = \(Exception\)\(object\)\(' + RAW + r'\._list = \(List<[\w.<>]+>\)\(object\)(\w+)\);')
n1 = n2 = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__Rewind.Opaque<long>("__frame()")' not in s and '(Exception)(object)(global::' not in s: continue
    t, a = STAGE.subn('', s)
    t, b = CATCH.subn(r'\1 = \3; // REPAIRED (port/REPAIRS.md #110)', t)
    if a or b:
        open(f, 'w', encoding='utf-8', newline='').write(t); n1 += a; n2 += b; files += 1
print(f'110: enumerator landing-pad staging dropped {n1}, handlers {n2} in {files} files')
