"""Audio.ReloadBanks: the bank language local (see port/REPAIRS.md #020).

Receivers were restored by #007 (sole-candidate rule). What is left: Rewind kept the `GetBankLanguage()` call but wrote
its result as the constant `FmodBankLanguage.English` (the native code had it constant-propagated: GetBankLanguage reads
the "audioLanguage" setting and returns English in the shipped build). Restored to the source form -
`var lang = GetBankLanguage();` used for the log line, the comparison and both loads - which behaves identically today
and keeps working if GetBankLanguage ever returns another language.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

F = 'Footlong/Audio.cs'
s = read(F)
if 'REPAIRED (port/REPAIRS.md #020)' in s:
    print('020: already applied'); sys.exit()
a = s.index(_resolve(s, _anchor('A1:273:1:0:26:00236d18df15fdb9:00236d18df15fdb92c560ec9:00236d18df15fdb92c560ec9')))  # anchor: 1 line(s) of Audio.cs, OcclusionCurves.ReloadBanks
z = s.index('\n\t}\n', a) + 4
m = s[a:z]
old_head = _anchor('A1:275:5:0:242:b25935de4b3d14ab:6ac705eddf95bff556e4a300:5395fc8df35dcf727a1a045c')  # anchor: 5 line(s) of Audio.cs, OcclusionCurves.ReloadBanks
new_head = '''		// REPAIRED (port/REPAIRS.md #020): language result restored; receivers restored by #007.
		LoadedBankData value = null;
		FmodBankLanguage fmodBankLanguage = GetBankLanguage();
'''
assert m.count(_resolve(m, old_head)) == 1, '020: head anchor'
m = m.replace(_resolve(m, old_head), new_head)
assert m.count('FmodBankLanguage.English') == 3, '020: expected 3 constant uses'
m = m.replace('FmodBankLanguage.English', 'fmodBankLanguage')
assert m.count(_resolve(m, _anchor('A1:296:1:6:32:f17f2563e34ee153:f17f2563e34ee15368a7b00d:cdc6c69ed8a75c731dfca662'))) == 1 and m.count('this.LoadBankInternal(current, fmodBankLanguage)') == 2, '020: receivers (#007) missing'  # anchor: 1 line(s) of Audio.cs, OcclusionCurves.ReloadBanks
write(F, s[:a] + m + s[z:])
print('020: applied')
