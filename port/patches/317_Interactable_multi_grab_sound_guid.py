"""Interactable.Grabbed / Dropped: the multi-grab grip sounds get their whole event GUID. RUNTIME.

A multi-grab Throwable (e.g. a handful of cartridges) plays its AudioProfileGrip's GrabDouble / GrabMultiple on grab and
ReleaseDouble / ReleaseMultiple on release (more than 2 grabbed -> Multiple). The machine code passes the selected
EventReference to Audio.PlaySound by value in two 64-bit registers:
  Grabbed 0x4C83A10..0x4C83B20: cmp w23,#2; b.ls -> Double (grip+0x48 / +0x50) else Multiple (+0x58 / +0x60);
    ldr x20,[x9] (high half: Guid.Data3 | Data4 << 32), ldr x21,[x8] (low half: Data1 | Data2 << 32);
    PlaySound(audio, x21, x20, params).
  Dropped 0x4C841BC..0x4C842B0: the same with ReleaseDouble (+0x78 / +0x80) and ReleaseMultiple (+0x88 / +0x90);
    ldr x21,[x9] (high), ldr x23,[x8] (low); PlaySound(audio, x23, x21, params).
Rewind kept only Data3 of the high half in an int and widened it to the 64-bit local the four GUID words are split
from, so Data4 became the sign of Data3 (0 or -1). Seen in boot_play_1207_170307.log x6: "[Audio] Could not play
sound, event was not found. GUID={2a605718-e3b6-412b-8afa-59eaffffffff}" = Audio_Grip_CartridgePistolMagnum
._releaseDouble/_releaseMultiple, whose serialized GUID is {2a605718-e3b6-412b-8afa-59ead7456019} (footlong.base,
the AudioProfileGrip asset; Data4 0x196045D7). The single-grab paths (Grab, Release) already copied all four words.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 317
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Interactable.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)

EDITS = [
    # Grabbed, multi-grab: the high half of the selected EventReference
    (_anchor('A1:1051:3:0:84:3716268acb1e07df:1feb1fe974d00a73c1eae8b9:06219be7cf9e9add2e637807'),  # anchor: 3 line(s) of Interactable.cs, Interactable.Grabbed
     f'''							num7 = (long)((uint)data2 | ((ulong)(uint)data3 << 32));
							num8 = (long)((uint)data | ((ulong)(uint)eventReference.Guid.Data4 << 32)); {TAG}: was Data3 alone, sign-extended (Data4 lost)
'''),
    # Dropped, multi-grab
    (_anchor('A1:1182:3:0:105:8a5288cc9d2305c0:5a4128bd82a5f2080063ab99:a4686822db11da63dbb6afa4'),  # anchor: 3 line(s) of Interactable.cs, Interactable.Dropped
     f'''								eventReference = gripAudio.ReleaseMultiple;
								num7 = (long)((uint)gripAudio.ReleaseMultiple.Guid.Data3 | ((ulong)(uint)gripAudio.ReleaseMultiple.Guid.Data4 << 32)); {TAG}: was Data3 alone, sign-extended (Data4 lost)
'''),
    (_anchor('A1:1187:3:0:101:dcce35fee78b93a1:26629715c308eb97e2ea1755:8e02cdaf0fe5c4ff038bc0a3'),  # anchor: 3 line(s) of Interactable.cs, Interactable.Dropped
     f'''								eventReference = gripAudio.ReleaseDouble;
								num7 = (long)((uint)gripAudio.ReleaseDouble.Guid.Data3 | ((ulong)(uint)gripAudio.ReleaseDouble.Guid.Data4 << 32)); {TAG}: was Data3 alone, sign-extended (Data4 lost)
'''),
]
for old, new in EDITS:
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'{N}: anchor x{s.count(_resolve(s, old))}: {old.strip()[:80]}')
    s = s.replace(_resolve(s, old), new)
write(P, s)
print(f'{N}: Interactable multi-grab grab/release sounds - whole GUID')
