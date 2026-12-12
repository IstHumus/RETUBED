"""Hashes and the per-stage manifest (work/manifest.json) that makes the converter resumable and auditable."""
import hashlib
import json
import os
import time


def file_sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest().upper()


def tree_digest(root, suffixes=None):
    """(digest, file count, bytes) of a folder: SHA-256 over 'relative/path<TAB>sha256' lines in sorted order."""
    lines, n, size = [], 0, 0
    for dp, dns, fns in os.walk(root):
        dns.sort()
        for fn in sorted(fns):
            if suffixes and not fn.endswith(suffixes):
                continue
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root).replace(os.sep, '/')
            lines.append(f'{rel}\t{file_sha256(p)}')
            n += 1; size += os.path.getsize(p)
    lines.sort()
    return hashlib.sha256('\n'.join(lines).encode('utf-8')).hexdigest().upper(), n, size


def text_digest(*parts):
    return hashlib.sha256('\x00'.join(str(p) for p in parts).encode('utf-8')).hexdigest().upper()


class Manifest:
    def __init__(self, work):
        self.path = os.path.join(work, 'manifest.json')
        self.data = {'stages': {}}
        if os.path.exists(self.path):
            with open(self.path, encoding='utf-8') as f:
                self.data = json.load(f)

    def stage(self, name):
        return self.data['stages'].get(name)

    def set_stage(self, name, record):
        record['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S')
        self.data['stages'][name] = record
        self.save()

    def drop_from(self, names):
        for n in names:
            self.data['stages'].pop(n, None)
        self.save()

    def save(self):
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(self.data, f, indent=1)
        os.replace(tmp, self.path)
