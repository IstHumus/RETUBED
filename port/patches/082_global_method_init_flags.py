"""IL2CPP method-initialization flags (see REPAIRS.md #082).

IL2CPP guards a method's first-call metadata initialization with a one-byte static (`s_Il2CppMethodInitialized`, in
libil2cpp's .bss): `if (!flag) { il2cpp_codegen_initialize_runtime_metadata(...); flag = true; }`. Rewind kept it as
`if (__Rewind.Opaque<byte>("__load1(<absolute address>L)") == 0) { __Rewind.Effect("__store1(<address>L, 1)"); }`,
which throws on the load: GlovesFloppyFingers.Awake (the gloves' finger physics never set up), AIManager,
BackgroundFader, PhysicsUtility, LevelLayoutCreatorLoop. Managed code needs no such initialization: the guard is
removed, and any remaining read of such a flag is `1` (initialized).
RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

GUARD = re.compile(r'^(?P<ind>\t+)if \(__Rewind\.Opaque<byte>\("__load1\((?P<a>\d+)L\)"\) == 0\)\n(?P=ind)\{\n'
                   r'(?P=ind)\t__Rewind\.Effect\("__store1\((?P=a)L, 1\)"\);\n(?P=ind)\}\n', re.M)
LOAD = re.compile(r'__Rewind\.Opaque<byte>\("__load1\(\d{9,}L\)"\)')
STORE = re.compile(r'^\t+__Rewind\.Effect\("__store1\(\d{9,}L, 1\)"\);\n', re.M)

n = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__load1(' not in s and '__store1(' not in s:
        continue
    t, k1 = GUARD.subn('', s)
    t, k2 = STORE.subn('', t)
    t, k3 = LOAD.subn('(byte)1 /* REPAIRED (port/REPAIRS.md #082): an IL2CPP method-initialized flag */', t)
    if k1 + k2 + k3:
        open(f, 'w', encoding='utf-8', newline='').write(t)
        n += k1 + k2 + k3; files += 1
print(f'082: IL2CPP method-initialization flags removed {n} in {files} files')
