"""PC VR platform and the game's boot sequence (see port/REPAIRS.md #074). A PORT change plus two re-lifts.

The game boots in its built-in LoadingScene: Platform (Managers/Platform) picks an IPlatform by the OpenXR extensions
the runtime offers (Meta, AndroidXR, "Deckard"), falling back to a desktop stub; StartupLoadingScreen then initializes
the content system from IPlatform.ContentLoadPath with the owned modules and loads SceneDef_StartScreen.
* PCVRPlatform (port-added, Footlong/Footlong/Platforms/PCVRPlatform.cs): every non-mobile run uses it. Controller
  poses from Unity XR input (OpenXR grip) turned 45 degrees about X, exactly as the game's own DeckardPlatform does
  for a standard OpenXR runtime (MetaPlatform reads OVR's legacy controller pose); no hand tracking; content from
  `-footlong-content <dir>` or <game dir>/Content; offline online services owning footlong.base (+ any other module
  named in `-footlong-modules a,b`), as MetaPlatform always adds footlong.base to the purchases.
* Platform.InitializePlatformAsync re-lifted (its first await, WaitForSecondsAsync(0.25), was a native placeholder in
  v200551; #073 restores it in the state machine too) with the PC branch first; the mobile logic is unchanged.
* StartupLoadingScreen.LoadingSequence re-lifted: the state machine read Platform.IsInitialized / Platform.Current
  through raw static-field loads (`__load8(Platform statics + 184)`): wait 2 s, wait for the platform, wait 2 s,
  content, wait 2 s, initial scene (SceneDef_StartScreen or BuildDebugOverrides.InitialSceneRef), wait 1 s,
  FLSceneManager.SceneTransitionAsync.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, relift, path

PCVR = r'''// Port-added (port/REPAIRS.md #074) - NOT recovered code: the PC VR platform.
using System;
using System.IO;
using System.Linq;
using BrainCloud;
using UnityEngine;
using UnityEngine.XR;

namespace Footlong.Platforms
{
	public class PCVRPlatform : PlatformBase
	{
		private readonly HandPose leftHandPose = new HandPose(Input.XRHand.Left);

		private readonly HandPose rightHandPose = new HandPose(Input.XRHand.Right);

		private static string Arg(string name)
		{
			string[] args = Environment.GetCommandLineArgs();
			for (int i = 0; i < args.Length - 1; i++)
			{
				if (args[i] == name)
				{
					return args[i + 1];
				}
			}
			return null;
		}

		public override string AudioOutputDeviceId => "";

		public override string ContentLoadPath
		{
			get
			{
				string dir = Arg("-footlong-content");
				if (string.IsNullOrEmpty(dir))
				{
					dir = Path.Combine(Path.GetDirectoryName(Application.dataPath), "Content");
				}
				return dir;
			}
		}

		public override bool IsDevice => XRSettings.isDeviceActive;

		public override IPlatformOnlineServicesProvider OnlineServicesProvider { get; } = new PCOfflineServicesProvider();

		public override Awaitable InitializeAsync()
		{
			Debug.Log("[PCVRPlatform] XR device: " + (XRSettings.isDeviceActive ? XRSettings.loadedDeviceName : "none (desktop)") + "; content: " + ContentLoadPath);
			return Awaitable.NextFrameAsync();
		}

		public override HandPose GetHandTracking(Input.XRHand hand)
		{
			return (hand != Input.XRHand.Left) ? rightHandPose : leftHandPose;
		}

		// As MetaPlatform's fallback hand animation (controllers without hand tracking): every frame the free hand's
		// pose is the default open hand with the thumb (touching a face button / stick / thumbrest), index (trigger)
		// and the other three fingers (grip) curled toward the game's "ClosedHand" HandPoseAsset. Without it the pose
		// was all zero quaternions: the gloves' finger physics (GlovesFloppyFingers) chased a degenerate target.
		private struct FallbackHandState
		{
			public float thumbTouchSmooth;

			public float indexTouchSmooth;

			public float indexCurlSmooth;

			public float gripTouchSmooth;

			public float gripCurlSmooth;
		}

		private FallbackHandState fallbackHandStateLeft;

		private FallbackHandState fallbackHandStateRight;

		private void Update()
		{
			DoFallbackHandAnim(Input.XRHand.Left, ref fallbackHandStateLeft, leftHandPose);
			DoFallbackHandAnim(Input.XRHand.Right, ref fallbackHandStateRight, rightHandPose);
		}

		private static float Smooth(float current, float target, float rate)
		{
			return current + (target - current) * Mathf.Clamp01(HandAnimator.HandDeltaTime * rate);
		}

		private static void DoFallbackHandAnim(Input.XRHand hand, ref FallbackHandState state, HandPose pose)
		{
			pose.ResetToDefault();
			Input input = Singleton<Input>.I;
			if (!(bool)input)
			{
				return;
			}
			bool thumb = input.GetTouch(Input.XRKeyCode.Primary, hand) || input.GetTouch(Input.XRKeyCode.Secondary, hand) || input.GetTouch(Input.XRKeyCode.Stick, hand) || input.GetTouch(Input.XRKeyCode.Thumbrest, hand);
			state.thumbTouchSmooth = Smooth(state.thumbTouchSmooth, thumb ? 1f : 0f, 30f);
			float trigger = input.GetAxis1D(Input.XRKeyCode.Trigger, hand);
			bool triggerTouched = input.GetTouch(Input.XRKeyCode.Trigger, hand) || 0.01f < trigger;
			float triggerRest = triggerTouched ? 0.3f : 0f;
			state.indexTouchSmooth = Smooth(state.indexTouchSmooth, triggerTouched ? 1f : 0f, 30f);
			state.indexCurlSmooth = Smooth(state.indexCurlSmooth, triggerRest + Mathf.Clamp01(trigger) * (1f - triggerRest), 50f);
			float grip = input.GetAxis1D(Input.XRKeyCode.Grip, hand);
			bool gripTouched = input.GetTouch(Input.XRKeyCode.Grip, hand) || 0.01f < grip;
			float gripRest = gripTouched ? 0.3f : 0f;
			state.gripTouchSmooth = Smooth(state.gripTouchSmooth, gripTouched ? 1f : 0f, 30f);
			state.gripCurlSmooth = Smooth(state.gripCurlSmooth, gripRest + Mathf.Clamp01(grip) * (1f - gripRest), 50f);
			HandPose fist = (hand != Input.XRHand.Left) ? FistRight : FistLeft;
			for (int i = 0; i < 26; i++)
			{
				float curl;
				switch (HandPose.GetFingerFromBone(i))
				{
				case -1:
					continue;
				case 0:
					curl = state.thumbTouchSmooth;
					break;
				case 1:
					curl = state.indexCurlSmooth;
					break;
				case 2:
				case 3:
				case 4:
					curl = state.gripCurlSmooth;
					break;
				default:
					curl = 0f;
					break;
				}
				pose.bonePositions[i] = Vector3.Lerp(pose.bonePositions[i], fist.bonePositions[i], Mathf.Clamp01(curl));
				pose.boneRotations[i] = Quaternion.Slerp(pose.boneRotations[i], fist.boneRotations[i], curl);
			}
		}

		private static HandPose MakePose(Input.XRHand hand, float[] p, float[] r)
		{
			HandPose pose = new HandPose(hand);
			for (int i = 0; i < 26; i++)
			{
				pose.bonePositions[i] = new Vector3(p[3 * i], p[3 * i + 1], p[3 * i + 2]);
				pose.boneRotations[i] = new Quaternion(r[4 * i], r[4 * i + 1], r[4 * i + 2], r[4 * i + 3]);
			}
			return pose;
		}

		// the game's "ClosedHand" HandPoseAsset (MetaPlatform.handPoseFist), from the APK (_analysis/asset_spike/handposes.py)
		private static readonly HandPose FistLeft = MakePose(Input.XRHand.Left, new float[] { @FIST_LEFT_POS@ }, new float[] { @FIST_LEFT_ROT@ });

		private static readonly HandPose FistRight = MakePose(Input.XRHand.Right, new float[] { @FIST_RIGHT_POS@ }, new float[] { @FIST_RIGHT_ROT@ });

		/// <summary>Test hook (port/unity_test_kit, PortTest.Game): when set and returning a pose, that pose (in the
		/// controllers' parent space, like a tracked pose) is used for the hand instead of the XR device.</summary>
		public static Func<Input.XRHand, Pose?> ControllerPoseOverride;

		private static readonly InputFeatureUsage<Vector3> PointerPosition = new InputFeatureUsage<Vector3>("PointerPosition");

		private static readonly InputFeatureUsage<Quaternion> PointerRotation = new InputFeatureUsage<Quaternion>("PointerRotation");

		// -pcvr-controller-pose grip45: DeckardPlatform's mapping (the OpenXR grip pose pitched 45 degrees) instead
		private static readonly bool UseGrip45 = Arg("-pcvr-controller-pose") == "grip45";

		// The Quest build (MetaPlatform) uses the OVR controller pose (OVRInput.GetLocalController*), which on Meta's
		// OpenXR runtime is the controller's aim pose - the hand and grab-point offsets in the content are authored
		// against it. With the grip pose pitched 45 degrees (DeckardPlatform's mapping, for the Steam Frame's
		// controllers) a held gun sat pitched up against the Quest version. The aim pose when the runtime reports one
		// (OpenXR interaction profiles do), else DeckardPlatform's mapping.
		public override Pose GetControllerTracking(Input.XRHand hand)
		{
			Pose? overridden = ControllerPoseOverride?.Invoke(hand);
			if (overridden.HasValue)
			{
				return overridden.Value;
			}
			InputDevice device = InputDevices.GetDeviceAtXRNode((hand != Input.XRHand.Left) ? XRNode.RightHand : XRNode.LeftHand);
			if (!UseGrip45 && device.TryGetFeatureValue(PointerPosition, out Vector3 aimPosition) && device.TryGetFeatureValue(PointerRotation, out Quaternion aimRotation))
			{
				return new Pose(aimPosition, aimRotation);
			}
			device.TryGetFeatureValue(CommonUsages.devicePosition, out Vector3 position);
			if (!device.TryGetFeatureValue(CommonUsages.deviceRotation, out Quaternion rotation))
			{
				rotation = Quaternion.identity;
			}
			return new Pose(position, rotation * Quaternion.Euler(45f, 0f, 0f));
		}

		public override void ShowOverlay(OverlayRenderer overlay)
		{
		}

		public override void HideOverlay(OverlayRenderer overlay)
		{
		}

		private sealed class PCOfflineServicesProvider : IPlatformOnlineServicesProvider
		{
			public bool TryBeginAuthenticate(BrainCloudWrapper wrapper, SuccessCallback successCallback, FailureCallback failureCallback)
			{
				return false;   // offline: no account backend on PC (yet)
			}

			public string GetDisplayName()
			{
				return Environment.UserName;
			}

			public OnlinePlatform GetPlatform()
			{
				return OnlinePlatform.Editor;
			}

			public string GetAvatarUrl()
			{
				return "";
			}

			public string[] GetOwnedDlc()
			{
				string extra = Arg("-footlong-modules");
				string[] more = string.IsNullOrEmpty(extra) ? Array.Empty<string>() : extra.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
				return new[] { "footlong.base" }.Concat(more).Distinct().ToArray();
			}

			public Awaitable<bool> PromptPurchaseDlc(string sku)
			{
				AwaitableCompletionSource<bool> source = new AwaitableCompletionSource<bool>();
				source.SetResult(false);
				return source.Awaitable;
			}

			public Awaitable BeginInstallDlc(string sku, Action<float> progressCallback, Action completeCallback)
			{
				completeCallback?.Invoke();
				return Awaitable.NextFrameAsync();
			}
		}
	}
}
'''

import json
from _lib import build_table_path
_poses = json.load(open(build_table_path('074_hand_poses', 'json'), encoding='utf-8'))['poses']['ClosedHand']
def _floats(rows):
    return ', '.join(repr(float(v)) + 'f' for row in rows for v in row)
PCVR = (PCVR.replace('@FIST_LEFT_POS@', _floats(_poses['left']['pos'])).replace('@FIST_LEFT_ROT@', _floats(_poses['left']['rot']))
            .replace('@FIST_RIGHT_POS@', _floats(_poses['right']['pos'])).replace('@FIST_RIGHT_ROT@', _floats(_poses['right']['rot'])))

p = path('Footlong/Footlong/Platforms/PCVRPlatform.cs')
if not os.path.exists(p) or os.environ.get('PORT_REWRITE_PCVR') == '1':
    open(p, 'w', encoding='utf-8', newline='\n').write(PCVR)
    print('074: PCVRPlatform.cs written')

relift('Footlong/Footlong/Platform.cs', 'private struct CG_InitializePlatformAsync_d__14 : IAsyncStateMachine',
       r'private Awaitable InitializePlatformAsync\(\)', '''		// REPAIRED (port/REPAIRS.md #074): re-lifted from CG_InitializePlatformAsync_d__14; PORT: PCVRPlatform on PC
		private async Awaitable InitializePlatformAsync()
		{
			await Awaitable.WaitForSecondsAsync(0.25f);
			XRLoader activeLoader = (XRGeneralSettings.Instance != null && XRGeneralSettings.Instance.Manager != null) ? XRGeneralSettings.Instance.Manager.activeLoader : null;
			if (!Application.isMobilePlatform)
			{
				Debug.Log("[Platform] PC build, XR loader: " + ((activeLoader != null) ? activeLoader.name : "none") + " -> PCVRPlatform");
				Current = new GameObject("PCVRPlatform", typeof(PCVRPlatform)).GetComponent<PCVRPlatform>();
			}
			else if (activeLoader != null)
			{
				Debug.Log("activeLoader: " + activeLoader.name);
				string[] availableExtensions = OpenXRRuntime.GetAvailableExtensions();
				Debug.Log("Loaded OpenXR Extensions: " + string.Join(", ", availableExtensions));
				foreach (PlatformData platformData in _platforms)
				{
					foreach (string extension in availableExtensions)
					{
						if (platformData.Name == extension)
						{
							Debug.Log("Found extension '" + platformData.Name + "' for platform '" + platformData.Prefab.name + "'");
							Current = UnityEngine.Object.Instantiate(platformData.Prefab);
							break;
						}
					}
				}
				if (Current == null)
				{
					Debug.LogError("No platform found that contains extension '" + activeLoader.name + "'!");
					Current = UnityEngine.Object.Instantiate(_defaultPlatformPrefab);
				}
			}
			else
			{
				Debug.LogWarning("No active XR Loader found, falling back to default platform.");
				Current = UnityEngine.Object.Instantiate(_defaultPlatformPrefab);
			}
			UnityEngine.Object.DontDestroyOnLoad(((PlatformBase)Current).gameObject);
			Debug.Log($"Initializing with platform {Current}");
			await Current.InitializeAsync();
			IsInitialized = true;
		}
''', '074 Platform.InitializePlatformAsync')

relift('Footlong/Footlong/StartupLoadingScreen.cs', 'private struct CG_LoadingSequence_d__8 : IAsyncStateMachine',
       r'private void LoadingSequence\(\)', '''		// REPAIRED (port/REPAIRS.md #074): re-lifted from CG_LoadingSequence_d__8 (Platform's statics were raw loads)
		private async void LoadingSequence()
		{
			await Awaitable.WaitForSecondsAsync(2f);
			Debug.Log("[Loading] Waiting for Platform");
			while (!Platform.IsInitialized)
			{
				await Awaitable.NextFrameAsync();
			}
			await Awaitable.WaitForSecondsAsync(2f);
			screens[0].SetActive(value: false);
			screens[1].SetActive(value: true);
			Debug.Log("[Loading] Loading content");
			await ContentLoadManager.Initialize(Platform.Current.ContentLoadPath, Platform.Current.OnlineServicesProvider.GetOwnedDlc());
			await Awaitable.WaitForSecondsAsync(2f);
			screens[1].SetActive(value: false);
			screens[2].SetActive(value: true);
			string initialSceneRefStr = "extref://footlong.base/SceneDef_StartScreen";
			if (BuildDebugOverrides.Instance != null && !string.IsNullOrEmpty(BuildDebugOverrides.Instance.InitialSceneRef))
			{
				initialSceneRefStr = BuildDebugOverrides.Instance.InitialSceneRef;
			}
			await Awaitable.WaitForSecondsAsync(1f);
			if (ExternalReference<SceneDef>.Create(initialSceneRefStr).TryGetAsset(out SceneDef asset))
			{
				await FLSceneManager.SceneTransitionAsync(asset, keepPlayerState: false, keepPlayerHealth: false);
			}
			else
			{
				Debug.LogError("[Loading] Initial scene to load is '" + initialSceneRefStr + "' but that scene does not exist in the build?");
			}
		}
''', '074 StartupLoadingScreen.LoadingSequence')
