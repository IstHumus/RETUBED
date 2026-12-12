"""Compare two built game folders (or two converter work folders) file by file.

    python compare_builds.py <folder A> <folder B> [--skip NAME ...]

Every file must be in both and have the same bytes, with one allowance: a managed DLL may differ in its build identity
- the PE time stamp, the module version id (the #GUID heap) and the debug directory's data (PDB id and checksum). The
compiler derives those from a hash that takes in the PDB, and the PDBs of the assemblies with source generators are not
the same from one run to the next (seen between two builds with the same converter, 2026-12-09: 72 bytes in 7 DLLs).
Everything else in such a DLL - metadata, IL, resources - is compared byte for byte.

Prints what differs and exits 1 when anything does beyond that allowance.
"""
import argparse
import hashlib
import os
import struct
import sys


def sha(path, buf=8 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(buf)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def files(root, skip):
    res = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in skip]
        for fn in fns:
            if fn in skip:
                continue
            p = os.path.join(dp, fn)
            res[os.path.relpath(p, root).replace(os.sep, '/')] = p
    return res


def identity_ranges(b):
    """[(start, end)] of the build-identity bytes of a managed PE file, or None when it is not one."""
    try:
        if b[:2] != b'MZ':
            return None
        pe = struct.unpack_from('<I', b, 0x3C)[0]
        if b[pe:pe + 4] != b'PE\0\0':
            return None
        nsec, = struct.unpack_from('<H', b, pe + 6)
        optsize, = struct.unpack_from('<H', b, pe + 20)
        opt = pe + 24
        magic, = struct.unpack_from('<H', b, opt)
        dd = opt + (96 if magic == 0x10B else 112)
        secs = []
        for i in range(nsec):
            o = opt + optsize + 40 * i
            vsize, va, rsize, rptr = struct.unpack_from('<IIII', b, o + 8)
            secs.append((va, max(vsize, rsize), rptr))

        def off(rva):
            for va, size, ptr in secs:
                if va <= rva < va + size:
                    return rva - va + ptr
            raise ValueError('rva')

        ranges = [(pe + 8, pe + 12), (opt + 64, opt + 68)]   # the time stamp; the checksum field
        dbg_rva, dbg_size = struct.unpack_from('<II', b, dd + 8 * 6)
        if dbg_rva:
            o = off(dbg_rva)
            for i in range(dbg_size // 28):
                e = o + 28 * i
                size, _, ptr = struct.unpack_from('<III', b, e + 16)
                ranges.append((e + 4, e + 8))
                ranges.append((ptr, ptr + size))
        cli_rva, _ = struct.unpack_from('<II', b, dd + 8 * 14)
        if not cli_rva:
            return None
        md_rva, _ = struct.unpack_from('<II', b, off(cli_rva) + 8)
        md = off(md_rva)
        vlen, = struct.unpack_from('<I', b, md + 12)
        p = md + 16 + vlen + 2
        n, = struct.unpack_from('<H', b, p)
        p += 2
        for _ in range(n):
            so, ss = struct.unpack_from('<II', b, p)
            e = b.index(b'\0', p + 8)
            name = b[p + 8:e].decode('ascii')
            p = p + 8 + ((e - (p + 8)) // 4 + 1) * 4
            if name == '#GUID':
                ranges.append((md + so, md + so + ss))
        return ranges
    except (struct.error, ValueError, IndexError):
        return None


def same_but_identity(pa, pb):
    a, b = open(pa, 'rb').read(), open(pb, 'rb').read()
    if len(a) != len(b):
        return False, 0
    ra, rb = identity_ranges(a), identity_ranges(b)
    if ra is None or ra != rb:
        return False, 0
    a, b = bytearray(a), bytearray(b)
    n = sum(1 for i in range(len(a)) if a[i] != b[i])
    for s, e in ra:
        a[s:e] = bytes(e - s)
        b[s:e] = bytes(e - s)
    return a == b, n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('a')
    ap.add_argument('b')
    ap.add_argument('--skip', action='append', default=[], help='file or folder name to leave out (repeatable)')
    a = ap.parse_args()
    fa, fb = files(a.a, set(a.skip)), files(a.b, set(a.skip))
    only_a, only_b = sorted(set(fa) - set(fb)), sorted(set(fb) - set(fa))
    same = ident = 0
    differ = []
    for rel in sorted(set(fa) & set(fb)):
        if os.path.getsize(fa[rel]) == os.path.getsize(fb[rel]) and sha(fa[rel]) == sha(fb[rel]):
            same += 1
            continue
        if rel.lower().endswith('.dll'):
            ok, n = same_but_identity(fa[rel], fb[rel])
            if ok:
                ident += 1
                print(f'identity only ({n} bytes): {rel}')
                continue
        differ.append(rel)
    for rel in only_a:
        print(f'only in A: {rel}')
    for rel in only_b:
        print(f'only in B: {rel}')
    for rel in differ:
        print(f'DIFFERENT: {rel}  ({os.path.getsize(fa[rel])} / {os.path.getsize(fb[rel])} bytes)')
    print(f'{same} files identical, {ident} DLLs identical but for their build identity, {len(differ)} different, '
          f'{len(only_a)} only in A, {len(only_b)} only in B')
    sys.exit(1 if differ or only_a or only_b else 0)


if __name__ == '__main__':
    main()
