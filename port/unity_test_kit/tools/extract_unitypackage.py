"""Unpack a .unitypackage into a project (batch-mode AssetDatabase.ImportPackage is deferred and lost on -quit).

python extract_unitypackage.py <package.unitypackage> <project dir>
A .unitypackage is a tar.gz of <guid>/{pathname, asset, asset.meta}; existing files are left alone.
"""
import os, sys, tarfile

def extract(pkg, project):
    entries = {}
    with tarfile.open(pkg, 'r:gz') as t:
        for m in t.getmembers():
            if not m.isfile(): continue
            guid, _, part = m.name.lstrip('./').partition('/')
            entries.setdefault(guid, {})[part] = t.extractfile(m).read()
    n = 0
    for guid, e in entries.items():
        if 'pathname' not in e: continue
        rel = e['pathname'].decode('utf-8').splitlines()[0].strip()
        if not rel.startswith('Assets/') or '..' in rel.split('/'): raise ValueError('unsafe path ' + rel)
        dst = os.path.join(project, *rel.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if 'asset' in e and not os.path.exists(dst): open(dst, 'wb').write(e['asset']); n += 1
        elif 'asset' not in e: os.makedirs(dst, exist_ok=True)
        if 'asset.meta' in e and not os.path.exists(dst + '.meta'): open(dst + '.meta', 'wb').write(e['asset.meta'])
    print(f'{os.path.basename(pkg)}: {n} files written into {project}')

if __name__ == '__main__':
    extract(sys.argv[1], sys.argv[2])
