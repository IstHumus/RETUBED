"""SosigLink.UpdateCut: one slice position for the whole update (see port/REPAIRS.md #372). RUNTIME.

UpdateCut (0x5055988 .. 0x50561BC) calls MeleeBlade.Cut.GetSlicePos once (0x5055A98) and keeps the result at sp+0x80;
every later use reloads it: the left-edge bound after the second CuttingPartiallySever (0x5055BB4: ldr q0,[sp,#0x80];
maxSliceLeft = it) and the cut-audio test on both paths into it (0x5055F90 after DepleteMustard, 0x5055FA4 when the
update does no damage: ldr q1,[sp,#0x80]; fabd against lastSliceAudioPos at 0x5055FC0), which also becomes the new
lastSliceAudioPos. Rewind called the getter again in two places and, for the audio test, kept the value only on the
damage path: when an update did no damage the slice position was 0, so the cut sound fired whenever
|lastSliceAudioPos| > 0.05 and lastSliceAudioPos was reset to 0.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 372
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/AI/SosigLink.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
i = s.find(_resolve(s, _anchor('A1:1622:1:2:41:9973bb14de45d41d:9973bb14de45d41dd3a8f2d0:794d250c0a3aa0805506de11')))  # anchor: 1 line(s) of SosigLink.cs, CutState.UpdateCut
end = s.find(_resolve(s, _anchor('A1:2006:2:0:34:e3b0c44298fc1c14:08160309952411d3dbec9699:7403c052174d02f513922899')), i)  # anchor: 2 line(s) of SosigLink.cs, CutState.UpdateCut
if i < 0 or end < 0: raise SystemExit(f'{N}: UpdateCut not found')
body = s[i:end]
EDITS = [
    ('float getSlicePos = cut.GetSlicePos;\n', f'float getSlicePos = cut.GetSlicePos;\n\t\t\t\t\t\t\tnum = getSlicePos; {TAG}: the one call (0x5055A98), kept at sp+0x80\n'),
    (_anchor('A1:1738:1:11:32:81a0f88b3b325566:81a0f88b3b325566bf264f79:904e4ee3ab2c990427d54bb1'), f'maxSliceLeft2 = getSlicePos; {TAG}: reloaded from sp+0x80 (0x5055BB4)'),  # anchor: 1 line(s) of SosigLink.cs, CutState.UpdateCut
    (_anchor('A1:1875:2:10:23:05fb6947afa81849:e4285af990d2d06d426098ec:45e3d76434a4838415d91161'), f'{TAG}: (the slice position is already in num)\n'),  # anchor: 2 line(s) of SosigLink.cs, CutState.UpdateCut
]
for old, new in EDITS:
    if body.count(_resolve(body, old)) != 1: raise SystemExit(f'{N}: expected once in UpdateCut: {old.strip()}')
    body = body.replace(_resolve(body, old), new)
s = s[:i] + body + s[end:]
write(P, s)
print(f'{N}: SosigLink.UpdateCut uses its one slice position')
