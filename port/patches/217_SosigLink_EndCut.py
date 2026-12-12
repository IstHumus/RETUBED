"""SosigLink.EndCut: the cut-start sound's fade-out parameter and the cut sound's parameter array (see
port/REPAIRS.md #217). RUNTIME.

0x50553B0, the end of a blade cut on a sosig link:
- if sosig.soundState.playingCutStartSound (+0x98) is Playing (interface helper 0x40EAF10, IPlayingSound slot 0 =
  get_State, == 1): 0x50557E4..0x5055800 calls helper 0x4112F3C with w0 = 5, x1 = IPlayingSound, x2 = the sound,
  x3 = the literal "Stop_Allow_Fadeout", s0 = 1.0 - IPlayingSound slot 5 is SetParameterByName(string, float) (dump);
- `new (string, float)[2]`, then 0x4112F18 (bounds check, 16-byte store at data + i*16, write barrier) with i = 0 and
  the tuple ("OutIn", 0f) (0x5055890), and with i = 1 and ("Intensity", GetCutStrength(cut)) (0x50558C4): element
  stores. The array goes to soundParams.ExtraParameters (+0x40).
Rewind printed the helper calls as `__native_0x4103D5C` / `__native_0x4103D38` (mid-function addresses), so every cut
that ended on a sosig threw before its sound played.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/AI/SosigLink.cs'
if not os.path.exists(path(P)):
    print('217: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #217)'
if _resolve(s, TAG) in s:
    print('217: already applied'); sys.exit(0)


def sub_line(prefix, new, what):
    global s
    i = s.find(_resolve(s, prefix))
    if i < 0 or s.count(_resolve(s, prefix)) != 1: raise SystemExit(f'217: {what} x{s.count(_resolve(s, prefix))}')
    ls = s.rfind('\n', 0, i) + 1
    le = s.index('\n', i)
    ind = s[ls:i]
    s = s[:ls] + ind + new + s[le:]


sub_line(_anchor('A1:1544:1:23:40:190e09c373cee18c:190e09c373cee18c6478593f:a4eb90377283c40a97f94d68'), f'playingCutStartSound.SetParameterByName("Stop_Allow_Fadeout", 1f); {TAG}: IPlayingSound slot 5 via 0x4112F3C', 'fade-out')  # anchor: 1 line(s) of SosigLink.cs, CutState.EndCut
sub_line(_anchor('A1:1555:1:24:67:394495d3c1990018:394495d3c199001842aa3b5b:405cf47059dc74919d5bc997'), f'array[0] = tuple; {TAG}: element store 0x4112F18, i = 0', 'array[0]')  # anchor: 1 line(s) of SosigLink.cs, CutState.EndCut
sub_line(_anchor('A1:1558:1:24:49:250070b31e617002:250070b31e6170028c96a9d5:d6dd1216d879a6114c30b83f'), f'array[1] = tuple2; {TAG}: element store 0x4112F18, i = 1', 'array[1]')  # anchor: 1 line(s) of SosigLink.cs, CutState.EndCut
write(P, s)
print('217: SosigLink.EndCut sound parameters')
