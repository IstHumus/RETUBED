"""A record of what every patch did to the tree it repairs (standard library only)."""
import hashlib
import json
import os


class PatchEffects:
    """What each patch did to the tree (convert.py --patch-effects, apply_all.py --effects): the files it changed,
    added and removed with their line counts, and what it printed. recomp/dev/patch_effects.py compares two records.
    For a new game build this is the list to read first: a patch that changed 40 files on the last build and none on
    this one did not fail - most patches leave quietly when their target is gone - but it did not do its work."""

    def __init__(self, tree):
        self.tree = tree
        self.state = self.scan({})
        self.patches = {}

    def scan(self, before):
        """{relative path: (size, mtime_ns, lines)}; the lines are counted again only for a file that changed"""
        now = {}
        for dp, _, fns in os.walk(self.tree):
            for fn in fns:
                p = os.path.join(dp, fn)
                st = os.stat(p)
                rel = os.path.relpath(p, self.tree).replace(os.sep, '/')
                old = before.get(rel)
                if old and old[0] == st.st_size and old[1] == st.st_mtime_ns:
                    now[rel] = old
                else:
                    with open(p, 'rb') as f:
                        data = f.read()
                    now[rel] = (st.st_size, st.st_mtime_ns, data.count(b'\n'), hashlib.sha256(data).hexdigest()[:16])
        return now

    def after(self, name, rc, said=()):
        """record what the patch that just ran did; said: the lines it printed"""
        now = self.scan(self.state)
        changed = {r: now[r][2] - self.state[r][2] for r in now if r in self.state and now[r][3] != self.state[r][3]}
        added = sorted(r for r in now if r not in self.state)
        removed = sorted(r for r in self.state if r not in now)
        said = [ln for ln in said if ln.strip() and not ln.startswith('== ')]
        self.patches[name] = {'rc': rc, 'changed': dict(sorted(changed.items())), 'added': added, 'removed': removed,
                              'said': said[-12:]}
        self.state = now

    def save(self, path, build):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'build': build, 'files': len(self.state), 'patches': self.patches}, f, indent=1)
