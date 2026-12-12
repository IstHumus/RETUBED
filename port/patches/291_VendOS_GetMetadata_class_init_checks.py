"""VendOS Extensions.GetMetadata: four class-initialization checks left as placeholders (see port/REPAIRS.md #291).
RUNTIME.

GetMetadata (0x4F1D558) builds the property list shown for an item in the VendOS item spawner / vendor pages. In its
explosive fuse-type, explosive function, melee damage-type and melee weapon-type loops it reads a static array
(AllExplosiveFuseTypes / AllExplosiveFunctions / AllMeleeDamageTypes / AllMeleeWeaponTypes) through IL2CPP's
class-init test: `ldr w9, [klass, #0xE4]; cbnz w9, skip; bl 0x48A12AC (run cctor)` and then reads the static again
(e.g. 0x4F1E440). Rewind turned the test into `if (__Rewind.Opaque<int>("__undefined()") == 0) array = <static> else
array = <the earlier read>` - both arms give the same array (the class is initialized either way) and the else arm
only copies dead stack locals; the placeholder threw whenever an explosive or melee weapon's metadata was shown.
Repaired: the reload arm (`if (true)`), as the brief's rule for klass+0xE4 checks.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

P = 'Footlong/Footlong/VendOS/Extensions.cs'
if not os.path.exists(path(P)):
    print('291: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #291)'
if TAG in s:
    print('291: already applied'); sys.exit(0)
old = 'if (__Rewind.Opaque<int>("__undefined()") == 0)'
n = s.count(old)
if n != 4: raise SystemExit(f'291: class-init tests x{n}')
s = s.replace(old, f'if (true) {TAG}: klass+0xE4 class-init test (both arms read the same static array)')
old = '''			__Rewind.Note("1 part(s) of this method were not recovered: native operation left in the code (undefined)");
			int num = 0;
'''
if s.count(old) != 1: raise SystemExit(f'291: note x{s.count(old)}')
s = s.replace(old, '''			int num = 0;
''')
write(P, s)
print('291: Extensions.GetMetadata class-init tests')
