"""InfoTrailRenderSystem.OnBeginCameraRendering: drop the misread rethrow tail (see port/REPAIRS.md #072). A RUNTIME fix.

The callback draws the active bullet trails: `foreach ((renderer, segmentCount) in _activeTrails) renderer.Draw(...)`.
IL2CPP's try/finally around the List enumerator came out as a swallowing `catch (Exception) {}` landing pad followed
by `__Rewind.Effect("__native_0x40ECC64(__frame(), ...)")` - the finally's "rethrow if entered by an exception" helper
(a C++ runtime function, used nowhere else; the sibling VfxTrailRenderSystem callback recovered as a plain foreach),
read as an unconditional call. It threw NotSupportedException on every camera render, which aborted the remaining
RenderPipelineManager.beginCameraRendering subscribers (MuzzleFlash, Scope, PROcclusion, Fog never ran) and - when the
camera was rendered manually (Camera.Render into a RenderTexture) on Vulkan with split graphics jobs - left the
render pipeline mid-frame and corrupted the native heap (crash in GfxVersionManager::GarbageCollect; T3 run 2).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

p = os.path.join(SRC, 'Footlong.Ballistics', 'Footlong', 'Ballistics', 'InfoTrailRenderSystem.cs')
s = open(p, encoding='utf-8').read()
m = re.search(r'(?m)^(\t\t)private void OnBeginCameraRendering\(ScriptableRenderContext ctx, Camera camera\)\n\t\t\{\n.*?\n\t\t\}\n(?=\n\t\t\[Preserve\])', s, re.S)
if 'REPAIRS.md #072' in s:
    print('072: already applied')
elif not m or '__native_0x40ECC64' not in m.group(0):
    raise SystemExit('072: InfoTrailRenderSystem.OnBeginCameraRendering not found in the expected shape')
else:
    body = '''\t\tprivate void OnBeginCameraRendering(ScriptableRenderContext ctx, Camera camera)
\t\t{
\t\t\t// REBUILT (port/REPAIRS.md #072): the enumerator's finally was a swallowing catch plus an unconditional call to
\t\t\t// IL2CPP's rethrow helper (__native_0x40ECC64), which threw on every camera render
\t\t\tBulletTrailSettings instance = BulletTrailSettings.Instance;
\t\t\tif (instance == null || !instance.EnableTrails || instance.TrailMaterialFront == null || instance.TrailMaterialBack == null || instance.EventMaterial == null)
\t\t\t{
\t\t\t\treturn;
\t\t\t}
\t\t\tforeach (var (renderer, segmentCount) in _activeTrails)
\t\t\t{
\t\t\t\trenderer.Draw(camera, instance, segmentCount);
\t\t\t}
\t\t}
'''
    s = s[:m.start()] + body + s[m.end():]
    open(p, 'w', encoding='utf-8', newline='').write(s)
    print('072: InfoTrailRenderSystem.OnBeginCameraRendering rebuilt')
