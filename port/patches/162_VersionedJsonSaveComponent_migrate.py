"""VersionedJsonSaveComponent.MigrateForward: the migration delegate call (see port/REPAIRS.md #162). RUNTIME.

0x4C2B3C0: for each Migration of Migrations (IEnumerator<Migration>.Current returns the 16-byte struct in x0 = Version,
x1 = Delegate) whose Version is above data.Version (`cmp w8, w21; b.ge` at 0x4C2B590), data.Data is set to the
delegate's result - MigrateDelegate.Invoke inlined: invoke_impl (+0x18) called with method_code (+0x40), data.Data and
method (+0x28) (0x4C2B59C-0x4C2B5B0) - or to null when the delegate is null (`cbz x1` at 0x4C2B598 skips the call and
stores x1 = 0 at 0x4C2B5B8): `data.Data = current.Delegate?.Invoke(data.Data)`; then data.Version = current.Version
(0x4C2B5C4). Rewind left the inlined invoke as a raw indirect call, which threw whenever a component loaded data older
than its Version (Facility.InProgressRunSaveData is the one component with migrations).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong.Save/Footlong/Save/VersionedJsonSaveComponent.cs'
if not os.path.exists(path(P)):
    print('162: Footlong.Save not in tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #162)'
if _resolve(s, TAG) in s:
    print('162: already applied'); sys.exit(0)
old = _anchor('A1:107:13:0:472:f54aad4cd75509f7:289f59629fed7869514e1227:125435d345767521bc3f2f00')  # anchor: 13 line(s) of VersionedJsonSaveComponent.cs, VersionedData.MigrateForward
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'162: migration call x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''						data.Data = current.Delegate?.Invoke(data.Data); {TAG}: the inlined MigrateDelegate.Invoke; null for a null delegate
''')
s = re.sub(r'\n\t+__Rewind\.Note\("7 part\(s\) of this method were not recovered: load: address without a typed base; a reference used as a number; indirect call through Val"\);', '', s)
write(P, s)
left = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', s))
print(f'162: VersionedJsonSaveComponent.MigrateForward delegate call; placeholders left: {left}')
