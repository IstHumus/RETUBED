"""The content reader opens the content files for reading, shared. RUNTIME (tests; no change for a player).

The content system reads each content file's table of entries through a file stream that it opens with the open mode
alone. On .NET that asks for read and write access and lets others only read, so the open fails with "Sharing
violation" whenever another process has the file open, and the content system then starts with no content at all
("System failed to initialize", the first scene "does not exist in the build"). The game itself reads the entries
later through streams opened for reading and shared, so two players on one content folder collide: one that starts
while the other is loading a bundle, or two that start in the same moment. Seen 2026-12-13 with the self-tests run
side by side: 4 of 13 probes, then 2 of 13 with the starts spaced out, found no scene.

On Quest one process ever has the files open, so the difference never shows. Nothing is written through these
streams (they are read and closed), so read access is all they need.

Fix: both opens ask for read access and allow other readers, as the entry streams of the same class family already
do. Found by shape: a FileStream constructed from one name and FileMode.Open only. The file must have exactly two.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 562
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong.Content.System/Footlong/Content/PackedFile.cs'
# `new FileStream(<name>, FileMode.Open)` with nothing after the mode
OPEN = re.compile(r'new FileStream\((?P<name>[A-Za-z_]\w*), FileMode\.Open\)')

if not os.path.exists(path(REL)):
    print(f'{N}: {REL} not in this tree - skipped')
else:
    s = read(REL)
    if TAG in s:
        print(f'{N}: {REL} already repaired')
    else:
        found = OPEN.findall(s)
        if len(found) != 2:
            raise SystemExit(f'{N}: {REL}: expected two opens by mode alone, found {len(found)}')
        lines = s.split('\n')
        for i, ln in enumerate(lines):
            if OPEN.search(ln):
                lines[i] = OPEN.sub(lambda m: f'new FileStream({m.group("name")}, FileMode.Open, FileAccess.Read, FileShare.Read)', ln) \
                    + f' {TAG}: read access, other readers allowed'
        write(REL, '\n'.join(lines))
        print(f'{N}: content files are opened for reading, shared: PackedFile.cs (2 opens)')
