import struct, sys
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'port')); import gamever  # game build (port/gamever.py)
d = open(gamever.METADATA, 'rb').read()
lit_off, lit_size, lit_count, dat_off, dat_size, dat_count = struct.unpack_from('<6I', d, 8)
idx = struct.unpack_from(f'<{lit_count}I', d, lit_off)
def lit(i):
    a = idx[i]; b = idx[i + 1] if i + 1 < lit_count else dat_size
    return d[dat_off + a:dat_off + b].decode('utf-8', 'replace')
for raw in sys.argv[1:]:
    v = int(raw, 16)
    typ = v >> 29; i = (v & 0x1FFFFFFF) >> 1
    print(raw, 'type', typ, 'index', i, repr(lit(i)))
