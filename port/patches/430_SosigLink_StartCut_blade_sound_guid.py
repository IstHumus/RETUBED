"""SosigLink.StartCut: the blade's stab / slash sound gets its whole event GUID. RUNTIME.

When a melee blade starts a cut on a sosig link, StartCut plays the blade's AudioProfileMeleeBlade sound: _stab for a
stab cut, _slash otherwise (MeleeBlade.Cut.Type: Stab = 0, Slash = 1). The machine code passes the EventReference to
Audio.PlaySound in two 64-bit registers, each loaded whole:
  0x5054B14  ldr w9,[x19,#0x10]   (cut.type)
  0x5054B1C  cbz w9 -> 0x5054BE4: x9 = blade.AudioProfile ([x8,#0x70]); x8 = x9+0x38, x9 = x9+0x40   (_stab, 0x38)
             else:               x8 = x9+0x48, x9 = x9+0x50                                         (_slash, 0x48)
  0x5054BFC  ldr x1,[x8]   (low half:  Data1 | Data2 << 32)
  0x5054C00  ldr x2,[x9]   (high half: Data3 | Data4 << 32)
  0x5054C0C  bl Audio::PlaySound
(field offsets from dump.cs: AudioProfileMeleeBlade._stab 0x38, _slash 0x48; EventReference = FMOD.GUID, 16 bytes.)
Rewind kept only Data3 of the high half (`num2 = data;`, data an int ref to Guid.Data3) and widened it, so Data4
became the sign of Data3. Seen in boot_play_1208_112551.log x9 while cutting sosigs with the Cleaver:
"[Audio] Could not play sound, event was not found. GUID={93bc7acc-8157-464b-ae6e-7d81ffffffff}" (Data3 0x817D6EAE is
negative, so Data4 became 0xFFFFFFFF). Same defect class as #317; the sosig cut-start sound in the same method and
the EndCut / BluntHit sounds already copy all four words (#083). _analysis/work/logfix/tools/guid_high_half_scan.py
finds no other site in port/src.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 430
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/AI/SosigLink.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)

OLD = _anchor('A1:1404:4:0:93:412b9e53c2b972d8:0878b3904f3cf2ee699d2392:a66e53581c8d4081954fe29e')  # anchor: 4 line(s) of SosigLink.cs, CutState.StartCut
NEW = f'''				int data6 = reference.Guid.Data1;
				int data7 = reference.Guid.Data2;
				num2 = (long)((uint)data | ((ulong)(uint)reference.Guid.Data4 << 32)); {TAG}: was Data3 alone, sign-extended (Data4 lost)
'''
if s.count(_resolve(s, OLD)) != 1:
    raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, OLD))} (SosigLink.StartCut blade sound)')
# the anchor must be inside StartCut
a = s.find(_resolve(s, _anchor('A1:1190:1:2:40:f759136679b6769a:f759136679b6769ae493773a:c15a97ebdbc170bc9664386c')))  # anchor: 1 line(s) of SosigLink.cs, CutState.StartCut
b = s.find(_resolve(s, _anchor('A1:1440:1:2:38:5f74b76a1c8fd6a6:5f74b76a1c8fd6a6200a8b3d:b0c8016864db7ff050579f3e')))  # anchor: 1 line(s) of SosigLink.cs, CutState.EndCut
if not (0 <= a < s.find(_resolve(s, OLD)) < b):
    raise SystemExit(f'{N}: anchor is not inside SosigLink.StartCut')
s = s.replace(_resolve(s, OLD), NEW)
write(P, s)
print(f'{N}: SosigLink.StartCut blade stab/slash sound - whole GUID')
