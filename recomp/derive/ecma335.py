"""Minimal ECMA-335 metadata reader (Python standard library only): enough to list an assembly's own custom
attributes with their arguments, as Mono.Cecil's AssemblyDefinition.CustomAttributes gives them.

Used by derive.py to regenerate the assembly-attribute tables (#134, #184) from the DLLs the converter's recover stage
gets from the player's APK (Rewind rebuilds every assembly from libil2cpp.so + global-metadata.dat).
"""
import hashlib
import struct

# ECMA-335 II.22: column kinds per table. 'u1','u2','u4' fixed; 's' #Strings, 'g' #GUID, 'b' #Blob;
# ('t', n) simple index into table n; ('c', name) coded index.
SCHEMA = {
    0x00: ['u2', 's', 'g', 'g', 'g'],
    0x01: [('c', 'ResolutionScope'), 's', 's'],
    0x02: ['u4', 's', 's', ('c', 'TypeDefOrRef'), ('t', 0x04), ('t', 0x06)],
    0x03: [('t', 0x04)],
    0x04: ['u2', 's', 'b'],
    0x05: [('t', 0x06)],
    0x06: ['u4', 'u2', 'u2', 's', 'b', ('t', 0x08)],
    0x07: [('t', 0x08)],
    0x08: ['u2', 'u2', 's'],
    0x09: [('t', 0x02), ('c', 'TypeDefOrRef')],
    0x0A: [('c', 'MemberRefParent'), 's', 'b'],
    0x0B: ['u2', ('c', 'HasConstant'), 'b'],
    0x0C: [('c', 'HasCustomAttribute'), ('c', 'CustomAttributeType'), 'b'],
    0x0D: [('c', 'HasFieldMarshal'), 'b'],
    0x0E: ['u2', ('c', 'HasDeclSecurity'), 'b'],
    0x0F: ['u2', 'u4', ('t', 0x02)],
    0x10: ['u4', ('t', 0x04)],
    0x11: ['b'],
    0x12: [('t', 0x02), ('t', 0x14)],
    0x13: [('t', 0x14)],
    0x14: ['u2', 's', ('c', 'TypeDefOrRef')],
    0x15: [('t', 0x02), ('t', 0x17)],
    0x16: [('t', 0x17)],
    0x17: ['u2', 's', 'b'],
    0x18: ['u2', ('t', 0x06), ('c', 'HasSemantics')],
    0x19: [('t', 0x02), ('c', 'MethodDefOrRef'), ('c', 'MethodDefOrRef')],
    0x1A: ['s'],
    0x1B: ['b'],
    0x1C: ['u2', ('c', 'MemberForwarded'), 's', ('t', 0x1A)],
    0x1D: ['u4', ('t', 0x04)],
    0x1E: ['u4', 'u4'],
    0x1F: ['u4'],
    0x20: ['u4', 'u2', 'u2', 'u2', 'u2', 'u4', 'b', 's', 's'],
    0x21: ['u4'],
    0x22: ['u4', 'u4', 'u4'],
    0x23: ['u2', 'u2', 'u2', 'u2', 'u4', 'b', 's', 's', 'b'],
    0x24: ['u4', ('t', 0x23)],
    0x25: ['u4', 'u4', 'u4', ('t', 0x23)],
    0x26: ['u4', 's', 'b'],
    0x27: ['u4', 'u4', 's', 's', ('c', 'Implementation')],
    0x28: ['u4', 'u4', 's', ('c', 'Implementation')],
    0x29: [('t', 0x02), ('t', 0x02)],
    0x2A: ['u2', 'u2', ('c', 'TypeOrMethodDef'), 's'],
    0x2B: [('c', 'MethodDefOrRef'), 'b'],
    0x2C: [('t', 0x2A), ('c', 'TypeDefOrRef')],
}
CODED = {
    'TypeDefOrRef': (2, [0x02, 0x01, 0x1B]),
    'HasConstant': (2, [0x04, 0x08, 0x17]),
    'HasCustomAttribute': (5, [0x06, 0x04, 0x01, 0x02, 0x08, 0x09, 0x0A, 0x00, 0x0E, 0x17, 0x14, 0x11, 0x1A, 0x1B,
                               0x20, 0x23, 0x26, 0x27, 0x28, 0x2A, 0x2C, 0x2B]),
    'HasFieldMarshal': (1, [0x04, 0x08]),
    'HasDeclSecurity': (2, [0x02, 0x06, 0x20]),
    'MemberRefParent': (3, [0x02, 0x01, 0x1A, 0x06, 0x1B]),
    'HasSemantics': (1, [0x14, 0x17]),
    'MethodDefOrRef': (1, [0x06, 0x0A]),
    'MemberForwarded': (1, [0x04, 0x06]),
    'Implementation': (2, [0x26, 0x23, 0x27]),
    'CustomAttributeType': (3, [None, None, 0x06, 0x0A, None]),
    'ResolutionScope': (2, [0x00, 0x1A, 0x23, 0x01]),
    'TypeOrMethodDef': (1, [0x02, 0x06]),
}


class Unsupported(Exception):
    pass


class Blob:
    def __init__(self, data):
        self.d, self.p = data, 0

    def u1(self):
        v = self.d[self.p]; self.p += 1; return v

    def fmt(self, f):
        v = struct.unpack_from('<' + f, self.d, self.p); self.p += struct.calcsize('<' + f); return v[0]

    def compressed(self):
        b = self.d[self.p]
        if b & 0x80 == 0:
            self.p += 1; return b
        if b & 0xC0 == 0x80:
            v = ((b & 0x3F) << 8) | self.d[self.p + 1]; self.p += 2; return v
        v = ((b & 0x1F) << 24) | (self.d[self.p + 1] << 16) | (self.d[self.p + 2] << 8) | self.d[self.p + 3]
        self.p += 4; return v

    def ser_string(self):
        if self.d[self.p] == 0xFF:
            self.p += 1; return None
        n = self.compressed()
        s = self.d[self.p:self.p + n].decode('utf-8'); self.p += n; return s


class Assembly:
    def __init__(self, data):
        self.data = data
        pe = struct.unpack_from('<I', data, 0x3C)[0]
        if data[pe:pe + 4] != b'PE\0\0':
            raise ValueError('not a PE file')
        nsec = struct.unpack_from('<H', data, pe + 6)[0]
        opt_size = struct.unpack_from('<H', data, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from('<H', data, opt)[0]
        dd = opt + (96 if magic == 0x10B else 112)
        cli_rva = struct.unpack_from('<I', data, dd + 14 * 8)[0]
        self.secs = []
        s0 = opt + opt_size
        for i in range(nsec):
            vsize, va, rsize, rptr = struct.unpack_from('<IIII', data, s0 + 40 * i + 8)
            self.secs.append((va, max(vsize, rsize), rptr))
        cli = self.off(cli_rva)
        md_rva = struct.unpack_from('<I', data, cli + 8)[0]
        md = self.off(md_rva)
        vlen = struct.unpack_from('<I', data, md + 12)[0]
        p = md + 16 + vlen + 2
        nstreams = struct.unpack_from('<H', data, p)[0]; p += 2
        self.streams = {}
        for _ in range(nstreams):
            o, size = struct.unpack_from('<II', data, p); p += 8
            e = data.index(b'\0', p)
            name = data[p:e].decode('ascii')
            p = (e + 4) & ~3
            self.streams[name] = (md + o, size)
        self._tables()

    def off(self, rva):
        for va, size, raw in self.secs:
            if va <= rva < va + size:
                return raw + rva - va
        raise ValueError(f'rva {rva:#x} outside sections')

    def _tables(self):
        base, _ = self.streams.get('#~') or self.streams['#-']
        d = self.data
        heap = d[base + 6]
        valid = struct.unpack_from('<Q', d, base + 8)[0]
        p = base + 24
        self.rows = {}
        for t in range(64):
            if valid >> t & 1:
                self.rows[t] = struct.unpack_from('<I', d, p)[0]; p += 4
        if heap & 0x40:
            p += 4
        sizes = {'s': 4 if heap & 1 else 2, 'g': 4 if heap & 2 else 2, 'b': 4 if heap & 4 else 2,
                 'u1': 1, 'u2': 2, 'u4': 4}

        def colsize(c):
            if isinstance(c, str):
                return sizes[c]
            if c[0] == 't':
                return 2 if self.rows.get(c[1], 0) < 0x10000 else 4
            bits, tabs = CODED[c[1]]
            m = max(self.rows.get(t, 0) for t in tabs if t is not None)
            return 2 if m < (1 << (16 - bits)) else 4
        self.layout = {}
        for t in sorted(self.rows):
            if t not in SCHEMA:
                raise Unsupported(f'metadata table {t:#x}')
            cols = [colsize(c) for c in SCHEMA[t]]
            self.layout[t] = (p, cols, sum(cols))
            p += sum(cols) * self.rows[t]

    def row(self, t, i):
        """Row i (1-based) of table t as a list of ints."""
        start, cols, rs = self.layout[t]
        p = start + rs * (i - 1)
        out = []
        for c in cols:
            out.append(int.from_bytes(self.data[p:p + c], 'little')); p += c
        return out

    def string(self, i):
        base, _ = self.streams['#Strings']
        e = self.data.index(b'\0', base + i)
        return self.data[base + i:e].decode('utf-8')

    def blob(self, i):
        base, _ = self.streams['#Blob']
        b = Blob(self.data[base + i:base + i + 5])
        n = b.compressed()
        return self.data[base + i + b.p:base + i + b.p + n]

    @staticmethod
    def decode(coded_name, v):
        bits, tabs = CODED[coded_name]
        return tabs[v & ((1 << bits) - 1)], v >> bits

    # --- names ---------------------------------------------------------------------------------------------------
    def type_name(self, table, idx):
        """(namespace, name, declaring (ns, name) or None) of a TypeDef / TypeRef."""
        r = self.row(table, idx)
        if table == 0x01:
            scope_t, scope_i = self.decode('ResolutionScope', r[0])
            outer = self.type_name(0x01, scope_i) if scope_t == 0x01 and scope_i else None
            return self.string(r[2]), self.string(r[1]), outer
        if table == 0x02:
            outer = None
            if 0x29 in self.rows:
                for k in range(1, self.rows[0x29] + 1):
                    nested, enclosing = self.row(0x29, k)
                    if nested == idx:
                        outer = self.type_name(0x02, enclosing)
            return self.string(r[2]), self.string(r[1]), outer
        raise Unsupported(f'type in table {table:#x}')

    def assembly_full_name(self):
        r = self.row(0x20, 1)
        name, culture = self.string(r[7]), self.string(r[8]) or 'neutral'
        key = self.blob(r[6])
        token = 'null' if not key else hashlib.sha1(key).digest()[-8:][::-1].hex()
        return name, f'{r[1]}.{r[2]}.{r[3]}.{r[4]}', f'{name}, Version={r[1]}.{r[2]}.{r[3]}.{r[4]}, Culture={culture}, PublicKeyToken={token}'

    def assembly_attributes(self, skip=()):
        """[(attribute type (ns, name, outer), [fixed args], [(kind, name, arg)])] in table order, like Cecil.
        Attributes whose type name is in `skip` are left out before their arguments are decoded."""
        out = []
        parent = (1 << 5) | CODED['HasCustomAttribute'][1].index(0x20)
        for k in range(1, self.rows.get(0x0C, 0) + 1):
            p, ctor, val = self.row(0x0C, k)
            if p != parent:
                continue
            t, i = self.decode('CustomAttributeType', ctor)
            if t == 0x0A:
                cls, _, sig = self.row(0x0A, i)
                ct, ci = self.decode('MemberRefParent', cls)
                if ct not in (0x01, 0x02):
                    raise Unsupported('attribute constructor on a non-type parent')
                atype = self.type_name(ct, ci)
            else:
                sig = self.row(0x06, i)[4]
                owner = max(k2 for k2 in range(1, self.rows[0x02] + 1) if self.row(0x02, k2)[5] <= i)
                atype = self.type_name(0x02, owner)
            if atype[1] in skip:
                continue
            params =self._ctor_params(Blob(self.blob(sig)))
            out.append((atype,) + self._values(Blob(self.blob(val)), params))
        return out

    def _sig_type(self, b):
        e = b.u1()
        if e in range(0x02, 0x0F) or e == 0x1C:
            return ('prim', e)
        if e in (0x12, 0x11):
            t, i = self.decode('TypeDefOrRef', b.compressed())
            ns, name, _ = self.type_name(t, i)
            if e == 0x12 and (ns, name) == ('System', 'Type'):
                return ('type',)
            raise Unsupported(f'attribute parameter of type {ns}.{name}')
        if e == 0x1D:
            return ('array', self._sig_type(b))
        raise Unsupported(f'signature element {e:#x}')

    def _ctor_params(self, b):
        b.u1()  # calling convention
        n = b.compressed()
        if b.u1() != 0x01:
            raise Unsupported('constructor with a return type')
        return [self._sig_type(b) for _ in range(n)]

    def _value(self, b, t):
        if t[0] == 'type':
            return ('type', b.ser_string())
        if t[0] == 'array':
            n = b.fmt('I')
            if n == 0xFFFFFFFF:
                return ('null',)
            return ('array', t[1], [self._value(b, t[1]) for _ in range(n)])
        e = t[1]
        if e == 0x1C:  # boxed: a FieldOrPropType tag first
            return self._value(b, self._tag(b))
        if e == 0x0E:
            s = b.ser_string()
            return ('null',) if s is None else ('str', s)
        f = {0x02: '?', 0x03: 'H', 0x04: 'b', 0x05: 'B', 0x06: 'h', 0x07: 'H', 0x08: 'i', 0x09: 'I', 0x0A: 'q',
             0x0B: 'Q', 0x0C: 'f', 0x0D: 'd'}[e]
        if f in 'fd':
            raise Unsupported('floating-point attribute argument')
        return ('bool', b.fmt(f)) if f == '?' else ('int', b.fmt(f))

    def _tag(self, b):
        e = b.u1()
        if e == 0x50:
            return ('type',)
        if e == 0x51:
            return ('prim', 0x1C)
        if e == 0x1D:
            return ('array', self._tag(b))
        if e == 0x55:
            raise Unsupported('enum attribute argument')
        return ('prim', e)

    def _values(self, b, params):
        if b.fmt('H') != 1:
            raise ValueError('custom attribute prolog')
        fixed = [self._value(b, t) for t in params]
        named = []
        for _ in range(b.fmt('H')):
            kind = 'field' if b.u1() == 0x53 else 'property'
            t = self._tag(b)
            name = b.ser_string()
            named.append((kind, name, self._value(b, t)))
        return fixed, named
