"""A .torrent for one release zip (BitTorrent v1, single file), with the release page's download as a web seed.

    python make_torrent.py <zip> --trackers <trackers.txt> --webseed <url of the same zip> --out <dir>

trackers.txt: one announce address per line (blank lines ignored); each becomes its own tier, in the file's order.
Writes <dir>/<zip name>.torrent and <dir>/<zip name>.magnet.txt (the magnet link) and prints the info-hash.
The same zip, trackers and web seed give the same .torrent byte for byte (no date in it).
Standard library only.
"""
import argparse
import hashlib
import os
import sys
import urllib.parse

PIECE = 256 * 1024


def bencode(x):
    if isinstance(x, int):
        return b'i%de' % x
    if isinstance(x, str):
        x = x.encode('utf-8')
    if isinstance(x, bytes):
        return b'%d:' % len(x) + x
    if isinstance(x, list):
        return b'l' + b''.join(bencode(v) for v in x) + b'e'
    if isinstance(x, dict):
        items = sorted((k.encode('utf-8') if isinstance(k, str) else k, v) for k, v in x.items())
        return b'd' + b''.join(bencode(k) + bencode(v) for k, v in items) + b'e'
    raise TypeError(type(x))


def make(zip_path, trackers, webseed=None, piece=PIECE):
    """-> (torrent bytes, info-hash hex, magnet link)"""
    pieces = []
    with open(zip_path, 'rb') as f:
        for block in iter(lambda: f.read(piece), b''):
            pieces.append(hashlib.sha1(block).digest())
    name = os.path.basename(zip_path)
    info = {'length': os.path.getsize(zip_path), 'name': name, 'piece length': piece, 'pieces': b''.join(pieces)}
    meta = {'info': info, 'created by': 'RETUBED make_torrent.py'}
    if trackers:
        meta['announce'] = trackers[0]
        meta['announce-list'] = [[t] for t in trackers]
    if webseed:
        meta['url-list'] = [webseed]
    ih = hashlib.sha1(bencode(info)).hexdigest()
    q = urllib.parse.quote
    magnet = f'magnet:?xt=urn:btih:{ih}&dn={q(name)}' + ''.join(f'&tr={q(t, safe="")}' for t in trackers)
    if webseed:
        magnet += f'&ws={q(webseed, safe="")}'
    return bencode(meta), ih, magnet


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('zip')
    ap.add_argument('--trackers', required=True)
    ap.add_argument('--webseed')
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    with open(a.trackers, encoding='utf-8') as f:
        trackers = [ln.strip() for ln in f if ln.strip()]
    data, ih, magnet = make(a.zip, trackers, a.webseed)
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, os.path.basename(a.zip))
    with open(base + '.torrent', 'wb') as f:
        f.write(data)
    with open(base + '.magnet.txt', 'w', encoding='utf-8', newline='\n') as f:
        f.write(magnet + '\n')
    print(f'{base}.torrent: {len(data)} bytes, {len(trackers)} trackers, info-hash {ih}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
