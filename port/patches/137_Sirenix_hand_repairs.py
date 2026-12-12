"""Sirenix.Serialization: by-hand repairs where the game's version of Odin Serializer differs from the open-source
reference, or where a whole nested type is easier to restore than its members (see port/REPAIRS.md #137).
RUNTIME. After 136.

* volatile: IL2CPP metadata keeps no `volatile` (none anywhere in the build's dump), the source has it on
  Cache.THREAD_LOCK_TOKEN (its spin lock), Buffer.isFree, SerializationConfig.debugContext / serializationPolicy and
  SerializationPolicies' three lazily created policies (double-checked locking).
* JsonDataReader / SerializationNodeDataReader constructors: the decimal entry of the primitive-array readers is
  `decimal v; ReadDecimal(out v); return v;` (a 16-byte copy Rewind printed field by field).
* Table 137_sirenix_hand_bodies.<build>.cs.txt (same format as #135, applied by the same code): whole methods / nested
  types written from the reference after a line-by-line comparison with the recovered skeleton.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, build_table_path, SRC
from _sirenix_tables import apply_table

TAG = '// REPAIRED (port/REPAIRS.md #137)'
if not os.path.isdir(os.path.join(SRC, 'Sirenix.Serialization')):
    print('137: no Sirenix in the tree'); sys.exit(0)
D = os.path.join('Sirenix.Serialization', 'Sirenix', 'Serialization')


def sub(s, old, new, what, count=1):
    if s.count(old) != count: raise SystemExit(f'137: {what} x{s.count(old)}')
    return s.replace(old, new)


# volatile
for rel, decls in [
    (os.path.join(D, 'Utilities', 'Cache_1.cs'), ['private static int THREAD_LOCK_TOKEN;']),
    (os.path.join(D, 'Buffer_1.cs'), ['private bool isFree;']),
    (os.path.join(D, 'SerializationConfig.cs'), ['private DebugContext debugContext;', 'private ISerializationPolicy serializationPolicy;']),
    (os.path.join(D, 'SerializationPolicies.cs'), ['private static ISerializationPolicy everythingPolicy;',
                                                  'private static ISerializationPolicy unityPolicy;',
                                                  'private static ISerializationPolicy strictPolicy;']),
]:
    s = read(rel)
    for dcl in decls:
        new = re.sub(r'^(private (?:static )?)', r'\1volatile ', dcl)
        s = sub(s, '\t\t' + dcl + '\n', '\t\t' + new + ' ' + TAG + ': volatile (not kept by IL2CPP metadata)\n', f'{rel}: {dcl}')
    write(rel, s)

# primitive-array readers: the decimal entry
for rel in (os.path.join(D, 'JsonDataReader.cs'), os.path.join(D, 'SerializationNodeDataReader.cs')):
    s = read(rel)
    s = sub(s, '''				decimal result = 0m;
				decimal value15 = 0m;
				ReadDecimal(out value15);
				result.flags = value15.flags;
				result.hi = value15.hi;
				result.lo = (int)value15.Low64;
				result.mid = (int)(value15.Low64 >> 32);
				result.ulomidLE = value15.Low64;
				return result;''', f'''				decimal value15 = 0m; {TAG}: the 16-byte copy
				ReadDecimal(out value15);
				return value15;''', f'{rel}: decimal reader')
    write(rel, s)

n, nf, removed = apply_table(open(build_table_path('137_sirenix_hand_bodies', 'cs.txt'), encoding='utf-8').read(), TAG, '137')
print(f'137: volatile x7, decimal readers x2; '
      f'{n} table bodies in {nf} files ({removed} orphaned compiler-generated types dropped)')
