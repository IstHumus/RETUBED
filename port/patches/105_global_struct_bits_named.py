"""`__Rewind.Opaque<long>("__struct_bits(v)")` with a named v -> its real bits (see port/REPAIRS.md #105). RUNTIME.
Runs after 099 (the hand edits quote such placeholders only at sites they rewrite), before 106.

IL2CPP keeps a small struct (a Vector2Int, a packed flags struct, ...) in one 64-bit register and does arithmetic on
the register; Rewind prints the register as `__struct_bits(v)` - a placeholder that throws at run time ("Vector2Int
used as a number") - and the arithmetic around it exactly. With the placeholder replaced by the struct's actual first
8 bytes as a long (little-endian, as on ARM64 and x64), the surrounding expression computes what the game computed:
no re-derivation, so it is safe to do mechanically. Each assembly with such sites gets a port-added helper
`Footlong.PortCompat.PortBits_<assembly>.Of(v)` (its own name: the assemblies see each other's internals).
Rewritten when v is a name, a member access (`this.min`) or a dereferenced out/ref parameter (`*depenetrate` -> the
parameter). Temporaries (`t12`), registers (`m3`) and call results stay for a hand repair: the report lists them.
Opaque<int> / <short> / <byte> take the low bytes; Opaque<float> reinterprets the low 4 bytes.
"""
import os, re, sys, glob, collections
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

SITE = re.compile(r'__Rewind\.Opaque<(long|ulong|int|uint|short|ushort|byte|sbyte|float)>\("__struct_bits\(([^"]*)\)"\)')
NAME = re.compile(r'^\*?(?:this\.)?[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*$')
TEMP = re.compile(r'(?<![\w.])(?:t|m|e|local)\d+(?![\w])')   # Rewind's temporaries, registers, undeclared stack slots

HELPER = '''// Port-added (port/REPAIRS.md #105) - NOT recovered code: a struct's bits as IL2CPP kept it in a 64-bit register.
using Unity.Collections.LowLevel.Unsafe;

namespace Footlong.PortCompat
{{
	internal static unsafe class PortBits_{tag}
	{{
		public static long Of<T>(T value) where T : struct
		{{
			long result = 0L;
			int size = UnsafeUtility.SizeOf<T>();
			UnsafeUtility.MemCpy(&result, UnsafeUtility.AddressOf(ref value), (size < 8) ? size : 8);
			return result;
		}}
	}}
}}
'''
CAST = {'long': '{0}', 'ulong': '(ulong){0}', 'int': '(int){0}', 'uint': '(uint){0}', 'short': '(short){0}',
        'ushort': '(ushort){0}', 'byte': '(byte){0}', 'sbyte': '(sbyte){0}',
        'float': 'System.BitConverter.Int32BitsToSingle((int){0})'}

stats = collections.Counter(); left = collections.Counter(); files = 0
for asm in sorted(os.listdir(SRC)):
    root = os.path.join(SRC, asm)
    if not os.path.isdir(root): continue
    tag = re.sub(r'\W', '_', asm)
    used = False
    for f in glob.glob(os.path.join(root, '**', '*.cs'), recursive=True):
        s = open(f, encoding='utf-8').read()
        if '__struct_bits(' not in s: continue
        def rep(m):
            global used
            typ, operand = m.group(1), m.group(2).strip()
            if not NAME.match(operand) or TEMP.search(operand):
                left[os.path.relpath(f, SRC)] += 1
                return m.group(0)
            used = True
            stats[typ] += 1
            return '(' + CAST[typ].format(f'global::Footlong.PortCompat.PortBits_{tag}.Of({operand.lstrip("*")})') + ')'
        t = SITE.sub(rep, s)
        if t != s:
            open(f, 'w', encoding='utf-8', newline='').write(t); files += 1
    if used:
        d = os.path.join(root, 'PortCompat'); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, f'PortBits_{tag}.cs'), 'w', encoding='utf-8', newline='').write(HELPER.format(tag=tag))
print(f'105: named __struct_bits -> PortBits.Of: {dict(stats)} in {files} files; left (temporaries/registers/calls): '
      f'{sum(left.values())} in {len(left)} files')
