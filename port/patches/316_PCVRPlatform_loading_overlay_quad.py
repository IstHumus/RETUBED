"""PCVRPlatform.ShowOverlay / HideOverlay: the scene-transition loading overlay on PC. RUNTIME, PORT. After 074, 350.

What the Quest build shows (all read from the game, v200584):
* FLSceneManager.SceneTransitionAsync instantiates `loadingScreenPrefab` (every content scene's own SceneManager has
  it: footlong.base_dedup_180e6334, GameObject "loading screen" #1559997871050679056; the LoadingScene's has none) and
  calls `LoadingScreen.overlay.Show()` 0.3 s after the fade to black starts; FinishLoadingScreen destroys it 0.5 s after
  the new scene is activated, or, in the Facility, once level generation is done (with the progress bar shown).
  Destroy -> OverlayRenderer.OnDestroy -> Hide() -> Platform.HideOverlay.
* OverlayRenderer (prefab values: resolution 256x256, position InFrontOfCamera, size 0.5, distance 2) renders its
  Canvas (layer 31 "VROverlay": icon with an Animator, "Retubing..." text, progress bar) with its own orthographic
  camera (size 0.5, clear black alpha 1, mask 1<<31, no post-processing) into a 256x256 LDR RenderTexture, places its
  GameObject 2 m ahead of the head along the horizontal forward, facing that way, at head height, scale 0.5, and
  keeps it there relative to the Playspace (or to Facility.loadingRig while the Player is inactive) every LateUpdate.
* MetaPlatform.ShowOverlay adds an OVROverlay: Quad, textures = { RenderTexture }, useAutomaticFiltering; defaults
  currentOverlayType = Overlay, noDepthBufferTesting = true. OVROverlay.TrySubmitLayer sets isDynamic when the app
  texture is a RenderTexture (the copy is made every frame), ComputePoseAndScale submits the GameObject's world pose
  (world-locked: it is not under the camera) and lossyScale (0.5 m x 0.5 m), overlay = (type == Overlay): the quad is
  composited over the eye buffer, so the ViewFade fade to black does not darken it.
  (MetaPlatform.HideOverlay destroys GetComponent<OVROverlay>(), which is the prefab's own texture-less OVROverlay, not
  the one ShowOverlay added; Hide only runs from OnDestroy, so the layer goes with the GameObject either way.)

PC (no Meta dependency): Footlong.PortCompat.PCOverlayQuad (port-added file) puts a 1x1 quad child on that GameObject
(same pose and size), textured with the same RenderTexture through the built-in UI material, on a layer the overlay's
own camera does not render, and draws it with a URP Overlay camera (no post-processing, depth cleared) stacked on every
enabled camera that renders to the headset; its pose is copied from the base camera at beginCameraRendering. The
stacked camera draws after the base camera's post-processing (where the game's fade is applied), on top of everything,
like the compositor layer. Shown and hidden at the same calls (ShowOverlay adds it, HideOverlay removes it).
Not identical: the compositor keeps a layer steady and sharp while the app hitches (scene activation); a quad in the
eye buffer is only reprojected by the PC runtime. Matching that needs a real OpenXR quad layer (com.unity.xr.compositionlayers,
bundled with the editor, plus the OpenXR plugin's Composition Layers feature).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #316)'
P = 'Footlong/Footlong/Platforms/PCVRPlatform.cs'
NEW = 'Footlong/Footlong/PortCompat/PCOverlayQuad.cs'
if not os.path.exists(path(P)):
    print('316: no PCVRPlatform in the tree - nothing to do'); sys.exit(0)

SHIM = '''// Port-added (port/REPAIRS.md #316) - NOT recovered code: the PC stand-in for the Quest compositor quad layer of the
// loading overlay (see port/patches/316_PCVRPlatform_loading_overlay_quad.py for what the Quest build does).
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace Footlong.PortCompat
{
	// MetaPlatform.ShowOverlay adds an OVROverlay to the OverlayRenderer's GameObject: a Quad layer of type Overlay (over
	// the eye buffer, no depth test), textured with OverlayRenderer.RenderTexture (copied every frame), at the
	// GameObject's world pose, lossyScale meters; HideOverlay removes it. Here: a 1x1 quad child of that GameObject (same
	// pose and size), drawn by a URP Overlay camera stacked on the cameras that render to the headset, after their
	// post-processing (ViewFade's fade), on top of everything.
	[DisallowMultipleComponent]
	public sealed class PCOverlayQuad : MonoBehaviour
	{
		private static Mesh quadMesh;

		private OverlayRenderer overlay;

		private GameObject quad;

		private Material material;

		private Camera overlayCamera;

		private readonly List<Camera> stackedOn = new List<Camera>();

		private Camera[] cameras = new Camera[8];

		private int frames;

		public static void Show(OverlayRenderer overlay)
		{
			if (overlay != null && overlay.GetComponent<PCOverlayQuad>() == null)
			{
				overlay.gameObject.AddComponent<PCOverlayQuad>();
			}
		}

		public static void Hide(OverlayRenderer overlay)
		{
			PCOverlayQuad q = overlay != null ? overlay.GetComponent<PCOverlayQuad>() : null;
			if (q != null)
			{
				q.enabled = false;
				Object.Destroy(q);
			}
		}

		private void OnEnable()
		{
			Build();
		}

		private void Build()
		{
			if (quad != null)
			{
				return;
			}
			overlay = GetComponent<OverlayRenderer>();
			Texture texture = overlay != null ? overlay.RenderTexture : null;
			if (texture == null)
			{
				return;
			}
			int layer = PickLayer(overlay.camera != null ? overlay.camera.cullingMask : 0);
			if (quadMesh == null)
			{
				quadMesh = BuildMesh();
			}
			quad = new GameObject("PC overlay quad (port)");
			quad.layer = layer;
			quad.transform.SetParent(transform, false);
			quad.AddComponent<MeshFilter>().sharedMesh = quadMesh;
			MeshRenderer renderer = quad.AddComponent<MeshRenderer>();
			material = new Material(Canvas.GetDefaultCanvasMaterial());
			material.name = "PC overlay quad (port)";
			material.mainTexture = texture;
			material.SetVector("_TextureSampleAdd", Vector4.zero);
			renderer.sharedMaterial = material;
			renderer.shadowCastingMode = ShadowCastingMode.Off;
			renderer.receiveShadows = false;
			renderer.lightProbeUsage = LightProbeUsage.Off;
			renderer.reflectionProbeUsage = ReflectionProbeUsage.Off;
			renderer.motionVectorGenerationMode = MotionVectorGenerationMode.ForceNoMotion;
			renderer.allowOcclusionWhenDynamic = false;
			GameObject cameraObject = new GameObject("PC overlay camera (port)");
			Object.DontDestroyOnLoad(cameraObject);
			overlayCamera = cameraObject.AddComponent<Camera>();
			overlayCamera.cullingMask = 1 << layer;
			overlayCamera.clearFlags = CameraClearFlags.Depth;
			overlayCamera.useOcclusionCulling = false;
			overlayCamera.stereoTargetEye = StereoTargetEyeMask.Both;
			UniversalAdditionalCameraData data = overlayCamera.GetUniversalAdditionalCameraData();
			data.renderType = CameraRenderType.Overlay;
			data.renderPostProcessing = false;
			data.renderShadows = false;
			data.antialiasing = AntialiasingMode.None;
			data.requiresDepthTexture = false;
			data.requiresColorTexture = false;
			RenderPipelineManager.beginCameraRendering += OnBeginCameraRendering;
			frames = 0;
			Vector3 scale = transform.lossyScale;
			Debug.Log($"[PortOverlay] shown: quad {scale.x:0.00} x {scale.y:0.00} m at {transform.position}, texture {texture.width}x{texture.height}, layer {layer}");
			StackOnHeadsetCameras();
		}

		private void LateUpdate()
		{
			if (quad == null)
			{
				Build();
				if (quad == null)
				{
					return;
				}
			}
			if (overlay != null && overlay.RenderTexture != null && material.mainTexture != overlay.RenderTexture)
			{
				material.mainTexture = overlay.RenderTexture;
			}
			frames++;
			StackOnHeadsetCameras();
		}

		// every enabled base camera that renders to the headset (not into a texture); the compositor layer is seen
		// through whichever of them is drawing, so the quad is stacked on each
		private void StackOnHeadsetCameras()
		{
			for (int i = stackedOn.Count - 1; i >= 0; i--)
			{
				if (stackedOn[i] == null)
				{
					stackedOn.RemoveAt(i);
				}
			}
			int count = Camera.allCamerasCount;
			if (cameras.Length < count)
			{
				cameras = new Camera[count * 2];
			}
			count = Camera.GetAllCameras(cameras);
			for (int j = 0; j < count; j++)
			{
				Camera camera = cameras[j];
				cameras[j] = null;
				if (camera == null || camera == overlayCamera || camera.targetTexture != null || camera.stereoTargetEye == StereoTargetEyeMask.None || stackedOn.Contains(camera))
				{
					continue;
				}
				if (!camera.TryGetComponent(out UniversalAdditionalCameraData data) || data.renderType != CameraRenderType.Base || !data.allowXRRendering)
				{
					continue;
				}
				ScriptableRenderer renderer = data.scriptableRenderer;
				if (renderer == null || !renderer.SupportsCameraStackingType(CameraRenderType.Base))
				{
					continue;
				}
				List<Camera> stack = data.cameraStack;
				if (stack == null)
				{
					continue;
				}
				if (!stack.Contains(overlayCamera))
				{
					stack.Add(overlayCamera);
				}
				stackedOn.Add(camera);
				Debug.Log($"[PortOverlay] drawn over camera '{camera.name}' (scene '{camera.gameObject.scene.name}') after {frames} frame(s)");
			}
		}

		// the overlay camera renders with the base camera's views: same pose (the XR views are built from the camera)
		private void OnBeginCameraRendering(ScriptableRenderContext context, Camera camera)
		{
			if (overlayCamera == null || camera == overlayCamera || !stackedOn.Contains(camera))
			{
				return;
			}
			Transform t = camera.transform;
			overlayCamera.transform.SetPositionAndRotation(t.position, t.rotation);
			overlayCamera.nearClipPlane = camera.nearClipPlane;
			overlayCamera.farClipPlane = camera.farClipPlane;
			overlayCamera.fieldOfView = camera.fieldOfView;
		}

		private void OnDisable()
		{
			RenderPipelineManager.beginCameraRendering -= OnBeginCameraRendering;
			foreach (Camera camera in stackedOn)
			{
				if (camera != null && camera.TryGetComponent(out UniversalAdditionalCameraData data) && data.renderType == CameraRenderType.Base)
				{
					data.cameraStack?.Remove(overlayCamera);
				}
			}
			stackedOn.Clear();
			if (overlayCamera != null)
			{
				Object.Destroy(overlayCamera.gameObject);
			}
			if (quad != null)
			{
				Object.Destroy(quad);
				Debug.Log($"[PortOverlay] hidden after {frames} frame(s)");
			}
			if (material != null)
			{
				Object.Destroy(material);
			}
			overlayCamera = null;
			quad = null;
			material = null;
		}

		// a layer the overlay's own camera does not render (no feedback into its texture), preferably one the game leaves
		// unnamed (20-29 in v200584)
		private static int PickLayer(int overlayCameraMask)
		{
			for (int layer = 29; layer >= 20; layer--)
			{
				if ((overlayCameraMask & (1 << layer)) == 0 && string.IsNullOrEmpty(LayerMask.LayerToName(layer)))
				{
					return layer;
				}
			}
			for (int layer = 29; layer >= 0; layer--)
			{
				if ((overlayCameraMask & (1 << layer)) == 0)
				{
					return layer;
				}
			}
			return 29;
		}

		// 1 x 1 in the XY plane, facing -Z (towards the head: OverlayRenderer looks along +Z), texture upright, not mirrored
		private static Mesh BuildMesh()
		{
			Mesh mesh = new Mesh();
			mesh.name = "PC overlay quad (port)";
			mesh.hideFlags = HideFlags.DontUnloadUnusedAsset;
			mesh.vertices = new Vector3[4]
			{
				new Vector3(-0.5f, -0.5f, 0f),
				new Vector3(0.5f, -0.5f, 0f),
				new Vector3(-0.5f, 0.5f, 0f),
				new Vector3(0.5f, 0.5f, 0f)
			};
			mesh.uv = new Vector2[4]
			{
				new Vector2(0f, 0f),
				new Vector2(1f, 0f),
				new Vector2(0f, 1f),
				new Vector2(1f, 1f)
			};
			Color32 white = new Color32(byte.MaxValue, byte.MaxValue, byte.MaxValue, byte.MaxValue);
			mesh.colors32 = new Color32[4] { white, white, white, white };
			mesh.triangles = new int[6] { 0, 2, 1, 2, 3, 1 };
			mesh.RecalculateBounds();
			return mesh;
		}
	}
}
'''

old_show = _anchor('A1:192:7:0:136:87c694097ccfa494:e3919ebc340576349d989a38:e3919ebc340576349d989a38')  # anchor: 7 line(s) of PCVRPlatform.cs, FallbackHandState.ShowOverlay
new_show = f'''		public override void ShowOverlay(OverlayRenderer overlay)
		{{
			Footlong.PortCompat.PCOverlayQuad.Show(overlay); {TAG}: PORT - Meta's OVROverlay quad layer, as a stacked camera quad
		}}

		public override void HideOverlay(OverlayRenderer overlay)
		{{
			Footlong.PortCompat.PCOverlayQuad.Hide(overlay); {TAG}: PORT
		}}'''

s = read(P)
if _resolve(s, TAG) not in s:
    if s.count(_resolve(s, old_show)) != 1:
        raise SystemExit(f'316: PCVRPlatform overlay anchor x{s.count(_resolve(s, old_show))}')
    s = s.replace(_resolve(s, old_show), new_show)
    write(P, s)
    print('316: PCVRPlatform.ShowOverlay / HideOverlay -> PCOverlayQuad')
else:
    print('316: PCVRPlatform already applied')
os.makedirs(os.path.dirname(path(NEW)), exist_ok=True)
cur = open(path(NEW), encoding='utf-8').read() if os.path.exists(path(NEW)) else None
if cur != SHIM:
    with open(path(NEW), 'w', encoding='utf-8', newline='\n') as f:
        f.write(SHIM)
    print('316: wrote', NEW)
else:
    print('316: PCOverlayQuad.cs already current')
