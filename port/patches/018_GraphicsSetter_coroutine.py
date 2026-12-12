"""Assembly-CSharp GraphicsSetter: the iterator state machine back to a C# coroutine (see port/REPAIRS.md #018).

Rewind recovered the state machine completely (no gaps), but ILSpy could not re-sugar it ("Unable to find new state
assignment for yield return"), so the class carried CG_delayedSetting_d__7 by hand. Rewritten as `yield` code,
statement for statement:
  state 0     -> yield WaitForSeconds(0.1)
  state 1/2   -> while Camera.main == null: yield null; then apply settings, tries = 0
  state 3     -> while OVRManager.instance == null && tries < 10: tries++, log, yield WaitForSeconds(0.1)
  end         -> log "gave up" if still null
Note the shipped build applies `antiAliasing` only to QualitySettings and forces URP camera AA off + post off.
`useDynamicResolution`, `dynamicResolutionScaleMin/Max` and `targetRefreshRate` are serialized but unused in the
shipped code (kept for the scene data).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

F = 'Assembly-CSharp/GraphicsSetter.cs'
s = read(F)
if 'REPAIRED (port/REPAIRS.md #018)' in s:
    print('018: already applied'); sys.exit()

# 1) drop the hand-expanded state machine class
a = s.index(_resolve(s, _anchor('A1:13:2:0:65:9648b5e1ac794ae8:6ab53bb44c4d48fec1033eae:58eb1cac4eb8b784150fa538')))  # anchor: 2 line(s) of GraphicsSetter.cs, GraphicsSetter
z = _block_end(s, s.index('{', a))
s = s[:a] + s[z:].lstrip('\r\n')

# 2) replace the stub iterator method with the real coroutine
m = re.search(r'\t\[IteratorStateMachine\(typeof\(CG_delayedSetting_d__7\)\)\]\n\tprivate IEnumerator delayedSetting\(\)\n\t\{', s)
assert m, '018: delayedSetting anchor'
z = _block_end(s, m.end() - 1)
s = s[:m.start()] + '''\t// REPAIRED (port/REPAIRS.md #018): compiler state machine re-sugared to a coroutine.
\tprivate IEnumerator delayedSetting()
\t{
\t\tyield return new WaitForSeconds(0.1f);
\t\twhile (Camera.main == null)
\t\t{
\t\t\tyield return null;
\t\t}
\t\tXRSettings.eyeTextureResolutionScale = defaultRenderScale;
\t\t((UniversalRenderPipelineAsset)GraphicsSettings.currentRenderPipeline).renderScale = defaultRenderScale;
\t\tCamera.main.GetComponent<UniversalAdditionalCameraData>().antialiasing = AntialiasingMode.None;
\t\tCamera.main.GetComponent<UniversalAdditionalCameraData>().renderPostProcessing = false;
\t\tQualitySettings.antiAliasing = antiAliasing;
\t\tDebug.Log("[GraphicsSetter] Set Unity graphics settings");
\t\tint tries = 0;
\t\twhile (OVRManager.instance == null && tries < 10)
\t\t{
\t\t\ttries++;
\t\t\tDebug.Log("[GraphicsSetter] OVRManager not initialized yet, waiting...");
\t\t\tyield return new WaitForSeconds(0.1f);
\t\t}
\t\tif (!(OVRManager.instance != null))
\t\t{
\t\t\tDebug.Log("[GraphicsSetter] OVRManager was still null and I gave up!");
\t\t}
\t}''' + s[z:]
assert 'CG_delayedSetting_d__7' not in s
write(F, s)
print('018: applied (GraphicsSetter.delayedSetting re-sugared)')
