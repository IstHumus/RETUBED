using System;
using System.Collections;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.Platforms;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace PortTest
{
    // -porttest-recomp-showcase (instead of the -porttest-recomp checks; desktop, no headset): presentable 3840 x 2160
    // PNGs of the FINAL spectator output (the lens mesh included: exactly what the window shows) into the
    // -porttest-content folder as porttest_showcase_<n>_<name>.png. Runs in the Hub: from any other scene it goes there
    // first (-porttest-showcase-here keeps the current scene; in the indoor range the desktop rig stands outside the level):
    // run_boot.py --scene-ref extref://footlong.base/SceneDef_Hub --extra "-porttest-recomp-showcase".
    // Set-up: the desktop rig (head at standing height), the head turned to the deepest horizontal view, a G17 grabbed by
    // the right hand (as HitchProbe: controller onto the grip, grip pressed) and posed through the controller; Spectator
    // Camera on, Eye Right, FOV 90, Smoothness 0, Lens Barrel 40, Screen Effects on, no damage; maximum quality while it
    // runs: LOD Distance 8x, 8x MSAA, Anisotropic Forced On, full texture mips (the build's 0), the lens source at the full
    // barrel magnification (2x the capture: the magnified center is not upsampled; mipmapped for the compressed edges),
    // resolved MSAA, PNG, exact readback. Settles 3 s after set-up and 1.5 s after each pose (time running), then holds
    // time still for the focus rack and the capture. The user's settings file is untouched (own file, reloaded after).
    // Shots: 1 Barrel, DoF Off, gun low at the edge; 2 same, DoF On (far focus); 3 aiming down the sights, DoF On;
    // 4 gun side-on 0.35 m at the center, DoF On, after the rack; 5 same, DoF Off; 6 = 2 with Rectilinear;
    // 7 Barrel + DoF + Bloom + Chromatic Aberration + Film Grain (gun low).
    [DefaultExecutionOrder(32004)]
    public sealed class RecompShowcase : MonoBehaviour
    {
        public const int Width = 3840, Height = 2160;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-recomp-showcase") < 0) return;
            var go = new GameObject("PortTest.RecompShowcase");
            DontDestroyOnLoad(go);
            var c = go.AddComponent<RecompShowcase>();
            int i = Array.IndexOf(args, "-porttest-content");
            c.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
            RecompRuntime.BlockWindow("RecompShowcase running");
        }

        string outDir;
        bool running, freeze;
        float timeScaleBefore = 1f;

        static void Log(string s) => Debug.Log("[PortTest] showcase: " + s);

        void Freeze(bool on)
        {
            if (on && !freeze) timeScaleBefore = Time.timeScale > 0f ? Time.timeScale : 1f;
            freeze = on;
            Time.timeScale = on ? 0f : timeScaleBefore;
        }

        void LateUpdate()
        {
            if (!running) return;
            if (freeze && Time.timeScale != 0f) Time.timeScale = 0f;
            try
            {
                if (Pause.IsPaused) { Pause.BlockPauseUnpause = false; Pause.ForceUnpauseGame(); }
                Pause.BlockPauseUnpause = true;
            }
            catch (Exception) { }
        }

        static IEnumerator Wait(float seconds)
        {
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < seconds) yield return null;
        }

        static ItemDef FindItem(string exact, string partial)
        {
            ItemDef p = null;
            foreach (var d in ContentLoadManager.GetAssetsOfType<ItemDef>())
            {
                if (d == null) continue;
                if (string.Equals(d.name, exact, StringComparison.OrdinalIgnoreCase)) return d;
                if (p == null && partial != null && d.name.IndexOf(partial, StringComparison.OrdinalIgnoreCase) >= 0) p = d;
            }
            return p;
        }

        InteractionHand hand;
        Transform ctrl, ctrlParent, muzzle;
        Footlong.Input input;
        GameObject gunGo;
        FirearmBase gun;
        Pose restPose;

        IEnumerator Start()
        {
            float w0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null || FLSceneManager.IsLoadingNewScene || FLSceneManager._loadingScreen != null || SceneSettings.Current == null)
            {
                if (Time.realtimeSinceStartup - w0 > 400f) { Log("no content scene - giving up"); yield break; }
                yield return null;
            }
            yield return Wait(5f);
            running = true;
            // the Hub (unless -porttest-showcase-here)
            string sceneName = SceneSettings.Current.SceneDef != null ? SceneSettings.Current.SceneDef.name : "";
            if (sceneName.IndexOf("Hub", StringComparison.OrdinalIgnoreCase) < 0 && Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-showcase-here") < 0)
            {
                if (ExternalReference<SceneDef>.Create("extref://footlong.base/SceneDef_Hub").TryGetAsset(out var hub) && hub != null)
                {
                    Log($"in '{sceneName}': going to the Hub");
                    _ = FLSceneManager.SceneTransitionAsync(hub, keepPlayerState: false, keepPlayerHealth: false);
                    yield return Wait(1f);
                    float t1 = Time.realtimeSinceStartup;
                    while ((FLSceneManager.IsLoadingNewScene || FLSceneManager._loadingScreen != null || Singleton<Player>.I == null) && Time.realtimeSinceStartup - t1 < 300f) yield return null;
                    yield return Wait(5f);
                }
                else Log($"in '{sceneName}': the Hub's SceneDef was not found - staying");
            }
            string userFile = RecompSettings.FilePath;
            try
            {
                RecompSettings.FilePathOverride = Path.Combine(outDir, "porttest_showcase_settings.json");
                if (File.Exists(RecompSettings.FilePathOverride)) File.Delete(RecompSettings.FilePathOverride);
            }
            catch (Exception) { }
            IEnumerator body = Body();
            while (true)
            {
                object cur;
                try
                {
                    if (!body.MoveNext()) break;
                    cur = body.Current;
                }
                catch (Exception ex) { Log("FAILED: " + ex); break; }
                yield return cur;
            }
            // clean up
            if (freeze) Freeze(false);
            if (input != null) { input.rightGrip_raw = 0f; input.rightTrigger_raw = 0f; }
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = restPose;
            if (gunGo != null) Destroy(gunGo);
            RecompSpectatorLens.SupersampleOverride = 0f;
            RecompRuntime.CancelPendingSave();
            RecompSettings.FilePathOverride = null;
            RecompSettings.ReplaceCurrent(RecompSettings.Load(RecompSettings.FilePath, out _));
            running = false;
            Log($"done; user's settings ({userFile}) current again");
        }

        IEnumerator Body()
        {
            var player = Singleton<Player>.I;
            if (UnityEngine.XR.XRSettings.isDeviceActive) { Log("a headset is active: the showcase is desktop-only"); yield break; }
            DesktopRig.Apply(player);
            restPose = DesktopRig.HandPoses[Footlong.Input.XRHand.Right];
            yield return Wait(1f);
            var headCam = player.Head != null ? player.Head.GetComponent<Camera>() : Camera.main;
            var head = headCam.transform;

            // the deepest horizontal view (16 directions, 5 deg down)
            Vector3 bestDir = Vector3.forward;
            float bestScore = -1f;
            for (int i = 0; i < 16; i++)
            {
                var dir = Quaternion.Euler(5f, i * 22.5f, 0f) * Vector3.forward;
                float d = Physics.Raycast(head.position, dir, out var hit, 60f, ~0, QueryTriggerInteraction.Ignore) ? hit.distance : 60f;
                float score = Mathf.Min(d, 30f);
                if (score > bestScore) { bestScore = score; bestDir = dir; }
            }
            var flat = Vector3.ProjectOnPlane(bestDir, Vector3.up).normalized;
            var parentRot = head.parent != null ? head.parent.rotation : Quaternion.identity;
            head.localRotation = Quaternion.Inverse(parentRot) * Quaternion.LookRotation(Quaternion.AngleAxis(4f, Vector3.Cross(Vector3.up, flat)) * flat);
            Log($"view: {flat} (free distance {bestScore:0.0} m)");

            // maximum quality, spectator set-up
            var s = new RecompSettings
            {
                spectator = true, eye = (int)RecompSettings.Eye.Right, fov = 90f, smoothness = 0f,
                lens = (int)RecompSettings.Lens.Barrel, barrelStrength = 40f, screenEffects = true,
                lodBiasScale = 8f, msaa = 8, anisotropic = 1,
            };
            RecompSettings.ReplaceCurrent(s);
            RecompSpectatorLens.SupersampleOverride = 2f;
            yield return Wait(3f);
            var spec = RecompSpectatorCamera.Instance;
            var lens = spec != null ? spec.GetComponent<RecompSpectatorLens>() : null;
            var fx = spec != null ? spec.GetComponent<RecompSpectatorFx>() : null;
            if (spec == null || lens == null || fx == null) { Log("no spectator camera"); yield break; }
            Log($"quality: {RecompGraphics.Read()}; texture mip limit {QualitySettings.globalTextureMipmapLimit}");

            // a G17 in the right hand
            yield return GrabG17(head);
            if (gun == null || !hand.IsHoldingSomething) { Log("no gun in the hand - shots without it"); }
            yield return Wait(1f);

            var target = new RenderTexture(Width, Height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB)
            { name = "PortTest showcase capture", antiAliasing = RecompProbe.PipelineMsaa() };
            target.Create();
            var cam = spec.Camera.transform;
            try
            {
                // 1, 2: gun low at the edge, Barrel, DoF off / on
                Set(st => { st.lens = 1; st.depthOfField = false; });
                yield return PoseLow(head);
                yield return Shot(1, "barrel_dof_off_gun_low", lens, fx, target, settle: 0.5f);
                Set(st => st.depthOfField = true);
                yield return Shot(2, "barrel_dof_far_gun_low", lens, fx, target, settle: 1.0f);

                // 3: aiming down the sights
                yield return PoseAim(cam);
                yield return Shot(3, "barrel_dof_aiming", lens, fx, target, settle: 1.0f);

                // 4, 5: side-on at the center (inspecting), DoF on (after the rack) / off
                yield return PoseSideOn(cam);
                yield return Shot(4, "barrel_dof_inspect_near", lens, fx, target, settle: 1.2f, second: () => Set(st => st.depthOfField = false),
                    secondIndex: 5, secondName: "barrel_dof_off_inspect");
                Set(st => st.depthOfField = true);

                // 6: = 2 with Rectilinear
                yield return PoseLow(head);
                Set(st => st.lens = 0);
                yield return Shot(6, "rectilinear_dof_far_gun_low", lens, fx, target, settle: 1.0f);

                // 7: everything on
                Set(st => { st.lens = 1; st.depthOfField = true; st.bloom = true; st.chromaticAberration = true; st.filmGrain = true; });
                yield return Shot(7, "barrel_dof_bloom_ca_grain_gun_low", lens, fx, target, settle: 1.0f);
            }
            finally
            {
                lens.CaptureTarget = null;
                target.Release();
                Destroy(target);
            }
        }

        static void Set(Action<RecompSettings> change)
        {
            change(RecompSettings.Current);
            RecompSettings.NotifyChanged(saveNow: false);
        }

        // time runs while the gun reaches its pose (physics), then held still for the focus rack and the capture; with
        // `second`, a second capture of the same still moment after that change
        IEnumerator Shot(int n, string name, RecompSpectatorLens lens, RecompSpectatorFx fx, RenderTexture target, float settle,
            Action second = null, int secondIndex = 0, string secondName = null)
        {
            lens.CaptureTarget = target;
            yield return Wait(1.5f);
            Freeze(true);
            yield return Wait(settle);
            yield return Capture(n, name, fx, target);
            if (second != null)
            {
                second();
                yield return Wait(0.6f);
                yield return Capture(secondIndex, secondName, fx, target);
            }
            Freeze(false);
            lens.CaptureTarget = null;
            yield return null;
        }

        IEnumerator Capture(int n, string name, RecompSpectatorFx fx, RenderTexture target)
        {
            for (int i = 0; i < 4; i++) yield return null;
            yield return new WaitForEndOfFrame();
            RenderTexture src = target, tmp = null;
            if (target.antiAliasing > 1)
            {
                tmp = RenderTexture.GetTemporary(target.width, target.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                Graphics.Blit(target, tmp);
                src = tmp;
            }
            var prev = RenderTexture.active;
            var tex = new Texture2D(src.width, src.height, TextureFormat.RGB24, false);
            try
            {
                RenderTexture.active = src;
                tex.ReadPixels(new Rect(0, 0, src.width, src.height), 0, 0, false);
                tex.Apply(false);
                string path = Path.Combine(outDir, $"porttest_showcase_{n}_{name}.png");
                File.WriteAllBytes(path, tex.EncodeToPNG());
                var st = RecompSettings.Current;
                float u05 = fx.CocAt(0.5f, out float ap), uBg = fx.CocAt(50f, out _);
                float px = RecompSpectatorFx.KernelPixels(target.height);
                Log($"{path}: lens {(st.lens == 1 ? "Barrel" : "Rectilinear")}, DoF {st.depthOfField} (focus {fx.FocusDistance:0.00} m, f/{ap:0.#}, aiming {fx.Aiming} {fx.AimAngle:0.0} deg / eye {fx.AimLineDistance * 100f:0.0} cm off the bore, " +
                    $"center {fx.CenterDistance:0.00} m on '{fx.CenterHitName}', raw {fx.RawCenterDistance:0.00} m), CoC radius at 0.5 m {Mathf.Abs(u05) * px:0.0} px, background {Mathf.Abs(uBg) * px:0.0} px; " +
                    $"bloom {st.bloom}, ca {st.chromaticAberration}, grain {st.filmGrain}; source x{RecompSpectatorLens.Instance?.Supersample:0.00} MSAA {RecompSpectatorLens.Instance?.SourceMsaa}");
            }
            catch (Exception ex) { Log($"capture {n} failed: {ex.Message}"); }
            finally
            {
                RenderTexture.active = prev;
                Destroy(tex);
                if (tmp != null) RenderTexture.ReleaseTemporary(tmp);
            }
            if (name.Contains("aiming"))
            {
                bool ok = fx.Aiming && !fx.NearFocus && fx.FocusDistance > 5f;
                Log($"{(ok ? "PASS" : "FAIL")} aiming shot keeps far focus | aiming {fx.Aiming}, focus {fx.FocusDistance:0.00} m, center '{fx.CenterHitName}' {fx.CenterDistance:0.00} m");
            }
        }

        // ---------------------------------------------------------------- the gun (as HitchProbe)

        IEnumerator GrabG17(Transform head)
        {
            var gunDef = FindItem("G17Gen3", "G17");
            hand = FindObjectsByType<InteractionHand>(FindObjectsInactive.Include, FindObjectsSortMode.None).FirstOrDefault(h => h.xrHand == Footlong.Input.XRHand.Right);
            var driver = FindFirstObjectByType<HandTrackingDriver>();
            ctrl = driver == null ? null : (Transform)typeof(HandTrackingDriver).GetField("rightController", BindingFlags.NonPublic | BindingFlags.Instance)?.GetValue(driver);
            input = Singleton<Footlong.Input>.I;
            if (gunDef == null || hand == null || ctrl == null || input == null) { Log($"cannot grab: gun {gunDef != null}, hand {hand != null}, controller {ctrl != null}, input {input != null}"); yield break; }
            if (PCVRPlatform.ControllerPoseOverride == null)
                PCVRPlatform.ControllerPoseOverride = h => DesktopRig.HandPoses.TryGetValue(h, out var pp) ? pp : (Pose?)null;
            ctrlParent = ctrl.parent;
            var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
            var pos = head.position + fwd * 0.45f + Vector3.down * 0.35f;
            gunGo = Items.SpawnItem(gunDef, pos, Quaternion.LookRotation(fwd));
            gun = gunGo != null ? gunGo.GetComponentInChildren<FirearmBase>() : null;
            if (gun == null) { Log("no firearm spawned"); yield break; }
            var kin = gunGo.GetComponentsInChildren<Rigidbody>(true).ToDictionary(rb => rb, rb => rb.isKinematic);
            foreach (var rb in kin.Keys) rb.isKinematic = true;
            var interactable = gunGo.GetComponentInChildren<Interactable>();
            Transform grip = interactable != null && interactable.GrabPoints != null && interactable.GrabPoints.Count > 0 ? interactable.GrabPoints[0].transform : gunGo.transform;
            for (int i = 0; i < 135; i++)
            {
                if (i == 90) input.rightGrip_raw = 1f;
                if (hand.IsHoldingSomething && i > 90) break;
                var t = grip.position - (hand.transform.position - ctrl.position);
                SetController(t, grip.rotation);
                yield return null;
            }
            foreach (var kv in kin) if (kv.Key != null) kv.Key.isKinematic = kv.Value;
            try { var b = gun.GetBarrels(); if (b != null && b.Length > 0) muzzle = b[0].MuzzleTransform; } catch (Exception) { }
            if (muzzle == null) muzzle = gun.transform;
            Log($"G17 held {hand.IsHoldingSomething}");
        }

        void SetController(Vector3 worldPos, Quaternion worldRot)
        {
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                ctrlParent != null ? ctrlParent.InverseTransformPoint(worldPos) : worldPos,
                ctrlParent != null ? Quaternion.Inverse(ctrlParent.rotation) * worldRot : worldRot);
        }

        // move the controller until the muzzle reaches the wanted pose (half the error per frame: the gun follows through
        // its joint a frame later)
        IEnumerator PoseMuzzle(Func<(Vector3 pos, Quaternion rot)> want, int frames = 90)
        {
            if (muzzle == null || ctrl == null) yield break;
            for (int i = 0; i < frames; i++)
            {
                var (p, r) = want();
                var relRot = Quaternion.Inverse(ctrl.rotation) * muzzle.rotation;
                var relPos = Quaternion.Inverse(ctrl.rotation) * (muzzle.position - ctrl.position);
                var wantRot = r * Quaternion.Inverse(relRot);
                var wantPos = p - wantRot * relPos;
                SetController(Vector3.Lerp(ctrl.position, wantPos, 0.5f), Quaternion.Slerp(ctrl.rotation, wantRot, 0.5f));
                yield return null;
            }
        }

        IEnumerator PoseLow(Transform head) => PoseMuzzle(() =>
        {
            var fwd = head.forward;
            return (head.position + fwd * 0.55f + head.right * 0.20f - head.up * 0.25f,
                Quaternion.LookRotation(Quaternion.AngleAxis(-6f, head.up) * fwd, head.up));
        });

        IEnumerator PoseAim(Transform cam) => PoseMuzzle(() => (cam.position + cam.forward * 0.55f - cam.up * 0.035f, Quaternion.LookRotation(cam.forward, cam.up)));

        IEnumerator PoseSideOn(Transform cam) => PoseMuzzle(() => (cam.position + cam.forward * 0.35f + cam.right * 0.09f, Quaternion.LookRotation(cam.right, cam.up)));
    }
}
