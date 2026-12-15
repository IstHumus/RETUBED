"""Test DLLs for test_modman.py, made here byte by byte: small .NET assemblies (ECMA-335 partition II, sections 22 and
24) with the metadata the mod manager reads, as the C# compiler writes it for the C# in SOURCES:
[BepInPlugin], [BepInDependency], [BepInProcess], [BepInIncompatibility] on classes (attributes of an assembly
reference named BepInEx), [AssemblyCompany] / [AssemblyDescription] on the assembly, a type reference into the first
game's FistVR namespace, and a preloader patcher's TargetDLLs property and Patch method. They have no code (nothing
in them could run); they only need to read as the compiler's output reads. test_modman.py's cross-check compiles
SOURCES with Roslyn, when the developer tools are there, and compares what the reader sees in both.
"""
import struct

# what the C# compiler is given for the same assemblies (the cross-check compiles these)
SOURCES = {
    'Alpha': '''
using System.Reflection;
using BepInEx;
[assembly: AssemblyCompany("Alpha Author")]
[assembly: AssemblyDescription("Two plugins in one file.")]
[assembly: AssemblyVersion("1.2.3.0")]
[BepInPlugin("test.alpha", "Alpha", "1.2.3")]
[BepInDependency("test.lib")]
[BepInDependency("test.soft", BepInDependency.DependencyFlags.SoftDependency)]
public class AlphaPlugin { }
[BepInPlugin("test.beta", "Beta", "0.9.0")]
[BepInDependency("test.lib", "2.0")]
[BepInIncompatibility("test.gamma")]
public class BetaPlugin { }
''',
    'Gamma': '''
using BepInEx;
[BepInPlugin("test.gamma", "Gamma", "2.0.0")]
[BepInProcess("h3vr.exe")]
public class GammaPlugin { public System.Type T = typeof(FistVR.FVRPhysicalObject); }
''',
    'Patcher': '''
using System.Collections.Generic;
public static class Patcher
{
    public static IEnumerable<string> TargetDLLs { get { yield break; } }
    public static void Patch(object assembly) { }
}
''',
    'Helper': '''
[assembly: System.Reflection.AssemblyVersion("3.4.0.0")]
public class Helper { }
''',
}
FISTVR_SOURCE = 'namespace FistVR { public class FVRPhysicalObject { } }'

SOFT, HARD = 2, 1


def alpha():
    return assembly('Alpha', (1, 2, 3, 0), company='Alpha Author', description='Two plugins in one file.', plugins=[
        dict(cls='AlphaPlugin', guid='test.alpha', name='Alpha', version='1.2.3', deps=['test.lib', ('test.soft', SOFT)]),
        dict(cls='BetaPlugin', guid='test.beta', name='Beta', version='0.9.0', deps=[('test.lib', '2.0')],
             incompatible=['test.gamma'])])


def gamma(version='2.0.0', first_game=True):
    return assembly('Gamma', plugins=[dict(cls='GammaPlugin', guid='test.gamma', name='Gamma', version=version,
                                           processes=['h3vr.exe'] if first_game else [])], fistvr=first_game)


def lib(version='1.0.0'):
    return assembly('Lib', plugins=[dict(cls='LibPlugin', guid='test.lib', name='Lib', version=version)])


def plugin(name, guid, version='1.0.0', **kw):
    return assembly(name, plugins=[dict(cls=name + 'Plugin', guid=guid, name=name, version=version, **kw)])


def patcher():
    return assembly('Patcher', patcher=True)


def helper():
    return assembly('Helper', (3, 4, 0, 0))


# ------------------------------------------------------------------------------------------------- the writer
def cuint(n):
    if n < 0x80:
        return bytes([n])
    if n < 0x4000:
        return bytes([0x80 | (n >> 8), n & 0xFF])
    return bytes([0xC0 | (n >> 24), (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])


def ser_string(s):
    if s is None:
        return b'\xff'
    b = s.encode('utf-8')
    return cuint(len(b)) + b


class Heap:
    def __init__(self, first):
        self.data = bytearray(first)
        self.seen = {}

    def add(self, b):
        if b in self.seen:
            return self.seen[b]
        i = len(self.data)
        self.data += b
        self.seen[b] = i
        return i


# coded indexes: tag bits and the tag of each table (ECMA-335 II.24.2.6)
RES_SCOPE = (2, {0x00: 0, 0x1A: 1, 0x23: 2, 0x01: 3})
TYPEDEF_OR_REF = (2, {0x02: 0, 0x01: 1, 0x1B: 2})
MEMBERREF_PARENT = (3, {0x02: 0, 0x01: 1, 0x1A: 2, 0x06: 3, 0x1B: 4})
HAS_CA = (5, {0x06: 0, 0x04: 1, 0x01: 2, 0x02: 3, 0x08: 4, 0x09: 5, 0x0A: 6, 0x00: 7, 0x0E: 8, 0x17: 9, 0x14: 10,
              0x11: 11, 0x1A: 12, 0x1B: 13, 0x20: 14})
CA_TYPE = (3, {0x06: 2, 0x0A: 3})


def coded(kind, table, row):
    bits, tags = kind
    return (row << bits) | tags[table]


def assembly(name, version=(0, 0, 0, 0), plugins=(), company=None, description=None, fistvr=False, patcher=False):
    """a DLL's bytes. plugins: [{'cls', 'guid', 'name', 'version', 'deps': [guid | (guid, flags) | (guid, 'min')],
    'processes': [...], 'incompatible': [...]}]"""
    strings, blobs, us = Heap(b'\0'), Heap(b'\0'), b'\0\0\0\0'
    s = lambda t: strings.add(t.encode('utf-8') + b'\0')
    blob = lambda b: blobs.add(cuint(len(b)) + b)
    guid = bytes(range(16))
    asmrefs = [('mscorlib', (4, 0, 0, 0))]
    if plugins:
        asmrefs.append(('BepInEx', (5, 4, 23, 6)))
    if fistvr:
        asmrefs.append(('Assembly-CSharp', (0, 0, 0, 0)))
    ref_row = {n: i + 1 for i, (n, _) in enumerate(asmrefs)}
    typerefs = []                                         # (scope table, scope row, name, namespace)

    def typeref(scope, ns, nm):
        key = (scope, ns, nm)
        for i, t in enumerate(typerefs):
            if t[:3] == key:
                return i + 1
        typerefs.append(key)
        return len(typerefs)

    obj = typeref((0x23, ref_row['mscorlib']), 'System', 'Object')
    memberrefs, attrs = [], []                            # memberrefs: (class typeref row, sig); attrs: (parent coded, ctor row, value)

    def ctor(tref, params):
        sig = bytes([0x20, len(params), 0x01]) + b''.join(params)
        for i, (t, g) in enumerate(memberrefs):
            if (t, g) == (tref, sig):
                return i + 1
        memberrefs.append((tref, sig))
        return len(memberrefs)
    STR = b'\x0e'

    def value(*args):
        out = b'\x01\x00'
        for a in args:
            out += ser_string(a) if isinstance(a, str) or a is None else struct.pack('<i', a)
        return out + b'\x00\x00'
    for attr, text in (('AssemblyCompanyAttribute', company), ('AssemblyDescriptionAttribute', description)):
        if text is not None:
            t = typeref((0x23, ref_row['mscorlib']), 'System.Reflection', attr)
            attrs.append((coded(HAS_CA, 0x20, 1), ctor(t, [STR]), value(text)))
    typedefs = [('<Module>', '', 0)]
    for p in plugins:
        typedefs.append((p['cls'], '', coded(TYPEDEF_OR_REF, 0x01, obj)))
        me = coded(HAS_CA, 0x02, len(typedefs))
        bep = (0x23, ref_row['BepInEx'])
        attrs.append((me, ctor(typeref(bep, 'BepInEx', 'BepInPlugin'), [STR, STR, STR]),
                      value(p['guid'], p['name'], p['version'])))
        dep = typeref(bep, 'BepInEx', 'BepInDependency')
        for d in p.get('deps') or []:
            if isinstance(d, str):
                attrs.append((me, ctor(dep, [STR]), value(d)))
            elif isinstance(d[1], str):
                attrs.append((me, ctor(dep, [STR, STR]), value(d[0], d[1])))
            else:
                flags = typeref((0x01, dep), '', 'DependencyFlags')
                enum = b'\x11' + cuint(coded(TYPEDEF_OR_REF, 0x01, flags))
                attrs.append((me, ctor(dep, [STR, enum]), value(d[0], d[1])))
        for proc in p.get('processes') or []:
            attrs.append((me, ctor(typeref(bep, 'BepInEx', 'BepInProcess'), [STR]), value(proc)))
        for other in p.get('incompatible') or []:
            attrs.append((me, ctor(typeref(bep, 'BepInEx', 'BepInIncompatibility'), [STR]), value(other)))
    if fistvr:
        typeref((0x23, ref_row['Assembly-CSharp']), 'FistVR', 'FVRPhysicalObject')
    methods, props = [], []
    if patcher:
        typedefs.append(('Patcher', '', coded(TYPEDEF_OR_REF, 0x01, obj)))
        methods = [('Patch', bytes([0x00, 1, 0x01, 0x1C])), ('get_TargetDLLs', bytes([0x00, 0, 0x0E]))]
        props = [('TargetDLLs', bytes([0x08, 0, 0x0E]))]

    tables = {}
    u16, u32 = (lambda v: struct.pack('<H', v)), (lambda v: struct.pack('<I', v))
    tables[0x00] = [u16(0) + u16(s(name + '.dll')) + u16(1) + u16(0) + u16(0)]
    tables[0x01] = [u16(coded(RES_SCOPE, sc[0], sc[1])) + u16(s(nm)) + u16(s(ns)) for sc, ns, nm in typerefs]
    tables[0x02] = [u32(0x100001 if i else 0) + u16(s(nm)) + u16(s(ns)) + u16(ext) + u16(1) +
                    u16(1) for i, (nm, ns, ext) in enumerate(typedefs)]
    if methods:
        tables[0x06] = [u32(0) + u16(0) + u16(0x96) + u16(s(nm)) + u16(blob(sig)) + u16(1) for nm, sig in methods]
    if memberrefs:
        tables[0x0A] = [u16(coded(MEMBERREF_PARENT, 0x01, t)) + u16(s('.ctor')) + u16(blob(sig)) for t, sig in memberrefs]
    if attrs:
        tables[0x0C] = [u16(p) + u16(coded(CA_TYPE, 0x0A, c)) + u16(blob(v)) for p, c, v in sorted(attrs, key=lambda a: a[0])]
    if props:
        tables[0x15] = [u16(len(typedefs)) + u16(1)]
        tables[0x17] = [u16(0) + u16(s(nm)) + u16(blob(sig)) for nm, sig in props]
    tables[0x20] = [u32(0x8004) + b''.join(u16(v) for v in version) + u32(0) + u16(0) + u16(s(name)) + u16(0)]
    tables[0x23] = [b''.join(u16(v) for v in ver) + u32(0) + u16(0) + u16(s(nm)) + u16(0) + u16(0) for nm, ver in asmrefs]

    valid = sum(1 << t for t in tables)
    tilde = u32(0) + bytes([2, 0, 0, 1]) + struct.pack('<QQ', valid, 0)
    tilde += b''.join(u32(len(tables[t])) for t in sorted(tables))
    tilde += b''.join(b''.join(tables[t]) for t in sorted(tables))
    pad = lambda b: bytes(b) + b'\0' * (-len(b) % 4)
    streams = [('#~', pad(tilde)), ('#Strings', pad(strings.data)), ('#US', us), ('#GUID', guid), ('#Blob', pad(blobs.data))]
    ver = pad(b'v4.0.30319\0')
    head_len = 16 + len(ver) + 4 + sum(8 + len(pad(n.encode() + b'\0')) for n, _ in streams)
    root = b'BSJB' + u16(1) + u16(1) + u32(0) + u32(len(ver)) + ver + u16(0) + u16(len(streams))
    off, body = head_len, b''
    for n, d in streams:
        root += u32(off) + u32(len(d)) + pad(n.encode() + b'\0')
        off += len(d)
        body += d
    meta = root + body

    rva = 0x2000
    cli = u32(72) + u16(2) + u16(5) + u32(rva + 72) + u32(len(meta)) + u32(1) + b'\0' * 52
    text = cli + meta
    raw = len(text) + (-len(text) % 0x200)
    dos = b'MZ' + b'\0' * 0x3A + u32(0x80)
    dos += b'\0' * (0x80 - len(dos))
    coff = struct.pack('<HHIIIHH', 0x14C, 1, 0, 0, 0, 0xE0, 0x2102)
    opt = bytearray(0xE0)
    struct.pack_into('<H', opt, 0, 0x10B)
    struct.pack_into('<I', opt, 92, 16)                       # NumberOfRvaAndSizes
    struct.pack_into('<II', opt, 96 + 14 * 8, rva, 72)        # the CLI header
    section = b'.text\0\0\0' + struct.pack('<IIIIIIHHI', len(text), rva, raw, 0x200, 0, 0, 0, 0, 0x60000020)
    head = dos + b'PE\0\0' + coff + bytes(opt) + section
    head += b'\0' * (0x200 - len(head))
    return head + text + b'\0' * (raw - len(text))
