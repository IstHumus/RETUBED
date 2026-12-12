"""Minimal reader for Unity's UnityFS bundles and serialized files (Python standard library only).

Enough to walk the objects of the APK's assets/bin/Data/data.unity3d (an IL2CPP build without type trees) and read
an object's raw bytes: LZ4 / LZMA block decompression, the bundle's directory, and the serialized-file object table
(format versions 17-22). Used by derive.py; reads, never writes.
"""
import lzma
import struct


def lz4_block(src, size):
    """Decompress one raw LZ4 block to exactly `size` bytes."""
    dst = bytearray()
    i, n = 0, len(src)
    while i < n:
        token = src[i]; i += 1
        lit = token >> 4
        if lit == 15:
            while True:
                b = src[i]; i += 1; lit += b
                if b != 255:
                    break
        dst += src[i:i + lit]; i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8); i += 2
        ml = token & 15
        if ml == 15:
            while True:
                b = src[i]; i += 1; ml += b
                if b != 255:
                    break
        ml += 4
        start = len(dst) - off
        if off >= ml:
            dst += dst[start:start + ml]
        else:
            pat = dst[start:]
            dst += (pat * (ml // off + 1))[:ml]
    if len(dst) != size:
        raise ValueError(f'lz4: {len(dst)} bytes, expected {size}')
    return bytes(dst)


def decompress(data, kind, size):
    if kind == 0:
        return data
    if kind in (2, 3):
        return lz4_block(data, size)
    if kind == 1:
        props = data[0]
        lc, rem = props % 9, props // 9
        lp, pb = rem % 5, rem // 5
        dict_size = struct.unpack_from('<I', data, 1)[0]
        d = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'dict_size': dict_size,
                                                             'lc': lc, 'lp': lp, 'pb': pb}])
        return d.decompress(data[5:], size)
    raise ValueError(f'compression {kind}')


def _cstr(b, p):
    e = b.index(b'\0', p)
    return b[p:e].decode('utf-8'), e + 1


def read_bundle(data):
    """{node path: bytes} of a UnityFS bundle, in directory order."""
    if not data.startswith(b'UnityFS\0'):
        raise ValueError('not a UnityFS bundle')
    p = 8
    version = struct.unpack_from('>I', data, p)[0]; p += 4
    _, p = _cstr(data, p)
    _, p = _cstr(data, p)
    _size, csize, usize, flags = struct.unpack_from('>qIII', data, p); p += 20
    if version >= 7:
        p = (p + 15) & ~15
    if flags & 0x80:
        info = data[len(data) - csize:]
    else:
        info = data[p:p + csize]; p += csize
    info = decompress(info, flags & 0x3F, usize)
    q = 16
    nblocks = struct.unpack_from('>i', info, q)[0]; q += 4
    blocks = []
    for _ in range(nblocks):
        u, c, f = struct.unpack_from('>IIH', info, q); q += 10
        blocks.append((u, c, f))
    nnodes = struct.unpack_from('>i', info, q)[0]; q += 4
    nodes = []
    for _ in range(nnodes):
        off, size, f = struct.unpack_from('>qqI', info, q); q += 20
        path, q = _cstr(info, q)
        nodes.append((path, off, size))
    if flags & 0x200:
        p = (p + 15) & ~15
    stream = bytearray()
    for u, c, f in blocks:
        stream += decompress(data[p:p + c], f & 0x3F, u); p += c
    return {path: bytes(stream[off:off + size]) for path, off, size in nodes}


class SerializedFile:
    def __init__(self, name, data):
        self.name, self.data = name, data
        msize, fsize, version, doff = struct.unpack_from('>IIII', data, 0)
        p = 16
        if version < 17:
            raise ValueError(f'serialized file version {version} not supported')
        big = data[p]; p += 4
        if version >= 22:
            msize, fsize, doff = struct.unpack_from('>Iqq', data, p); p += 28
        self.version, self.data_offset = version, doff
        e = '>' if big else '<'

        def rd(f):
            nonlocal p
            v = struct.unpack_from(e + f, data, p); p += struct.calcsize(e + f); return v[0]
        self.unity_version, p = _cstr(data, p)
        rd('i')  # target platform
        tree = data[p]; p += 1
        if tree:
            raise ValueError('type trees present: not needed by this reader')
        self.class_ids = []
        for _ in range(rd('i')):
            cid = rd('i'); p += 1  # stripped flag
            rd('h')  # script type index
            if cid == 114:
                p += 16
            p += 16
            self.class_ids.append(cid)
        self.objects = []
        for _ in range(rd('i')):
            p = (p + 3) & ~3
            pid = rd('q')
            start = rd('q') if version >= 22 else rd('I')
            size = rd('I')
            tidx = rd('i')
            self.objects.append((pid, self.class_ids[tidx], doff + start, size))
        for _ in range(rd('i')):
            rd('i'); p = (p + 3) & ~3; rd('q')
        self.externals = []
        for _ in range(rd('i')):
            _, p = _cstr(data, p)
            p += 16; rd('i')
            path, p = _cstr(data, p)
            self.externals.append(path)
        self.by_id = {pid: (cid, off, size) for pid, cid, off, size in self.objects}
        self.endian = e

    def raw(self, pid):
        cid, off, size = self.by_id[pid]
        return self.data[off:off + size]
