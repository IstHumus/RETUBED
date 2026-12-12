"""ViewFade: fade through the game's ColorAdjustments.colorFade, not #069's colorFilter approximation. RUNTIME.
After 069. NEEDS the game's URP additions in the projects that compile Footlong (unity/PortRun for the player and
unity/PortT3 for the compile gate): run _analysis/work/render/kit/urp_port_patch.py on both first; with stock URP
`ColorAdjustments.colorFade` does not exist and Footlong does not compile.

The game ships a modified URP whose ColorAdjustments has `ColorParameter colorFade` (+0x48, dump.cs; .ctor 0x96D5BF8:
Color(0,0,0,0), hdr false, showAlpha true, showEyeDropper true). Its uber post fades the graded color towards
colorFade.rgb by colorFade.a before tonemapping (OnTileUberPost / RenderUberPost 0x96EAED0; the PC port: kit patch).
ViewFade.OnEnable (0x4D30988): effectVolume.profile.TryGet<ColorAdjustments>(out colorAdjustComp), then
colorAdjustComp(+0x30).colorFade(+0x48).value = ViewFade.currentColor (static +0x0, ldp s0..s3 [x8]; virtual
set_value via the vtable slot at +0x228). ViewFade.UpdateColor (0x4D308C0): if ((bool)colorAdjustComp) the same store.
#069 wrote colorFilter = lerp(white, rgb, a) instead: exact only for fades to black and only without tonemapping; with
the GT tonemapper and the game's colorFilter-as-tint it is neither.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'ViewFade.cs')
if not os.path.exists(os.path.join(SRC, P)):
    sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #330)'
if _resolve(s, TAG) in s:
    print('330: already applied'); sys.exit(0)

old_enable = _anchor('A1:52:5:0:413:1bc1db6c7a7db751:e9ae71bf31227484e411fd0a:2d7ae8c805e634b33a6c9251')  # anchor: 5 line(s)
new_enable = f'''		effectVolume.profile.TryGet<ColorAdjustments>(out colorAdjustComp);
		colorAdjustComp.colorFade.value = currentColor; {TAG}: the game's URP colorFade (0x4D30988)
'''
old_update = _anchor('A1:110:3:0:278:d03ff78b99c0b503:30efaf9b1c81d13efe7ca4d7:edd9bdb746e0c85ed0a8df4c')  # anchor: 3 line(s)
new_update = f'''			colorAdjustComp.colorFade.value = currentColor; {TAG}: 0x4D308C0
'''
for old, new, what in ((old_enable, new_enable, 'OnEnable'), (old_update, new_update, 'UpdateColor')):
    if s.count(_resolve(s, old)) != 1:
        raise SystemExit(f'330: ViewFade.{what}: #069 text not found exactly once')
    s = s.replace(_resolve(s, old), new)
write(P, s)
print('330: ViewFade fades through ColorAdjustments.colorFade (needs the URP patch)')
