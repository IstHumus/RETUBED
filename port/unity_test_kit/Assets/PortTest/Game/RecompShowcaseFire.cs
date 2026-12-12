using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Footlong;
using Footlong.Content;
using Footlong.Platforms;
using UnityEngine;

namespace PortTest
{
    // -porttest-recomp-showcase-fire (desktop; run with --scene-ref extref://footlong.base/Scene/Sandbox_IndoorRange):
    // a G17 fired aimed down the sights at a range target, frames with the ejected casing in mid-air, 3840 x 2160, final
    // spectator output (lens mesh included), into the -porttest-content folder:
    //   porttest_showcase_fire_fx_<shot>_<a|b>.png     Barrel 40, FOV 90, DoF, Motion Blur Camera + Objects, Bloom,
    //                                                  Chromatic Aberration, Film Grain, camera shake, Screen Effects on
    //   porttest_showcase_fire_plain_<shot>_<a|b>.png  same scene, pose, lens framing and moment, ALL spectator
    //                                                  post-processing and shake Off (Screen Effects as above)
    // Position: a range PaperTarget; the player is put on the floor 5-11 m in front of it (stand probe at target height,
    // floor raycast down, a ceiling above, clear line of sight) with the game's Player.Teleport, the head turned onto the
    // target; the view is checked (head 1.5-1.8 m above the floor, pitch within 10 deg, target within 5 deg of the center
    // at 5-15 m, ceiling) and nothing is captured (FAIL) otherwise. The player's own renderers other than the right hand
    // and the gun are hidden from the pictures. The gun: spawned, magazine loaded and inserted, chambers
    // loaded (as HitchProbe), grabbed by the right hand through the desktop rig's controller and posed so the bore is on
    // the view axis 3 cm under the eye with the muzzle 0.44 m ahead (rear sight ~0.27 m from the eye). Firing: the game's
    // trigger path (Input.rightTrigger_raw). Time runs normally (motion vectors need real consecutive frames); the
    // spectator renders into the 4K capture texture for the whole burst, and a frame is read back at the end of the frame
    // it was rendered in when the casing (a renderer that appeared after the shot within 0.5 m of the gun) is (a) 10-17
    // cm or (b) 17-30 cm from where it was first seen and inside the view; the same buckets in both bursts make the pairs
    // alike. Logged per frame: casing viewport position, speed (m/s, px/frame), slide offset from rest, muzzle flash
    // (an active light / playing particle system within 0.25 m of the muzzle), focus, aiming.
    // Quality: LOD 8x, 4x MSAA (8x made 4K frames too slow to catch the casing), Anisotropic Forced, lens source 1.5x.
    public sealed class RecompShowcaseFire : MonoBehaviour
    {
        public const int Width = 3840, Height = 2160;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-recomp-showcase-fire") < 0) return;
            var go = new GameObject("PortTest.RecompShowcaseFire");
            DontDestroyOnLoad(go);
            var c = go.AddComponent<RecompShowcaseFire>();
            int i = Array.IndexOf(args, "-porttest-content");
            c.outDir = i >= 0 && i + 1 < args.Length ? args[i + 1] : RecompPaths.PersistentDataPath;
            RecompRuntime.BlockWindow("RecompShowcaseFire running");
        }

        string outDir;
        bool running;

        static void Log(string s) => Debug.Log("[PortTest] showcase-fire: " + s);

        void LateUpdate()
        {
            if (!running) return;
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
        Transform ctrl, ctrlParent, muzzle, slide;
        Vector3 slideRest;
        Footlong.Input input;
        GameObject gunGo, magGo;
        FirearmBase gun;
        Pose restPose;
        Transform head;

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
            RecompSettings.FilePathOverride = Path.Combine(outDir, "porttest_showcase_fire_settings.json");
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
            if (input != null) { input.rightGrip_raw = 0f; input.rightTrigger_raw = 0f; }
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = restPose;
            if (gunGo != null) Destroy(gunGo);
            if (magGo != null) Destroy(magGo);
            var lens = RecompSpectatorLens.Instance;
            if (lens != null) lens.CaptureTarget = null;
            RecompSpectatorLens.SupersampleOverride = 0f;
            RecompRuntime.CancelPendingSave();
            RecompSettings.FilePathOverride = null;
            RecompSettings.ReplaceCurrent(RecompSettings.Load(RecompSettings.FilePath, out _));
            running = false;
            Log("done");
        }

        IEnumerator Body()
        {
            var player = Singleton<Player>.I;
            if (UnityEngine.XR.XRSettings.isDeviceActive) { Log("a headset is active: desktop only"); yield break; }
            DesktopRig.Apply(player);
            restPose = DesktopRig.HandPoses[Footlong.Input.XRHand.Right];
            yield return Wait(1f);
            var headCam = player.Head != null ? player.Head.GetComponent<Camera>() : Camera.main;
            head = headCam.transform;

            // a shooter's position at the firing line of a range target, on the floor, inside the room, facing it
            var targets = FindObjectsByType<PaperTarget>(FindObjectsInactive.Exclude, FindObjectsSortMode.None);
            Vector3 aimPoint = Vector3.zero;
            bool placed = false;
            foreach (var tgt in targets)
            {
                var rs = tgt.GetComponentsInChildren<Renderer>();
                var b = rs.Length > 0 ? rs[0].bounds : new Bounds(tgt.transform.position, Vector3.one * 0.3f);
                foreach (var r in rs) b.Encapsulate(r.bounds);
                var tp = b.center;
                foreach (float dist in new[] { 7f, 6f, 9f, 5f, 11f })
                {
                    foreach (var side in new[] { tgt.transform.forward, -tgt.transform.forward, tgt.transform.right, -tgt.transform.right, tgt.transform.up, -tgt.transform.up })
                    {
                        var flat = Vector3.ProjectOnPlane(side, Vector3.up);
                        if (flat.sqrMagnitude < 0.25f) continue;
                        flat.Normalize();
                        // stand at target height, look for the floor below (not from above: a raycast from over the room
                        // lands on its roof)
                        var probe = tp + flat * dist;
                        if (Physics.CheckSphere(probe, 0.2f, ~0, QueryTriggerInteraction.Ignore)) continue;
                        if (!Physics.Raycast(probe, Vector3.down, out var floor, 3f, ~0, QueryTriggerInteraction.Ignore)) continue;
                        var eye = floor.point + Vector3.up * DesktopRig.HeadHeight;
                        if (!Physics.Raycast(eye, Vector3.up, 8f, ~0, QueryTriggerInteraction.Ignore)) continue;   // a ceiling: inside the room
                        if (Physics.Linecast(eye, tp, out var block, ~0, QueryTriggerInteraction.Ignore) && Vector3.Distance(block.point, tp) > 0.6f && !block.transform.IsChildOf(tgt.transform.root)) continue;
                        var fwd = Vector3.ProjectOnPlane(tp - floor.point, Vector3.up).normalized;
                        player.Teleport(floor.point, fwd);
                        aimPoint = tp;
                        placed = true;
                        Log($"target '{tgt.name}' at {tp}; player teleported to {floor.point} ({dist} m, side {flat}), facing it");
                        break;
                    }
                    if (placed) break;
                }
                if (placed) break;
            }
            if (!placed) { Log($"FAIL no firing position found ({targets.Length} PaperTarget(s)) - no capture"); yield break; }
            yield return Wait(1.5f);
            var parentRot = head.parent != null ? head.parent.rotation : Quaternion.identity;
            head.localRotation = Quaternion.Inverse(parentRot) * Quaternion.LookRotation(aimPoint - head.position);
            yield return Wait(0.5f);
            // the shooter's view must be sane before anything is captured
            float headAbove = Physics.Raycast(head.position, Vector3.down, out var under, 4f, ~0, QueryTriggerInteraction.Ignore) ? under.distance : -1f;
            float pitch = Vector3.Angle(Vector3.ProjectOnPlane(head.forward, Vector3.up), head.forward) * Mathf.Sign(-head.forward.y);
            float off = Vector3.Angle(head.forward, aimPoint - head.position);
            float tdist = Vector3.Distance(head.position, aimPoint);
            bool ceiling = Physics.Raycast(head.position, Vector3.up, 8f, ~0, QueryTriggerInteraction.Ignore);
            bool sane = headAbove >= 1.5f && headAbove <= 1.8f && Mathf.Abs(pitch) <= 10f && off <= 5f && tdist >= 5f && tdist <= 15f && ceiling;
            Log($"{(sane ? "PASS" : "FAIL")} shooter's view | head {headAbove:0.00} m above the floor, pitch {pitch:0.0} deg, target {off:0.0} deg off center at {tdist:0.0} m, ceiling {ceiling}");
            if (!sane) yield break;

            var fxSettings = new RecompSettings
            {
                spectator = true, eye = (int)RecompSettings.Eye.Right, fov = 90f, smoothness = 0f,
                lens = (int)RecompSettings.Lens.Barrel, barrelStrength = 40f, screenEffects = true,
                depthOfField = true, motionBlurMode = (int)RecompSettings.MotionBlurMode.CameraAndObjects, bloom = true,
                chromaticAberration = true, filmGrain = true, cameraShake = true,
                lodBiasScale = 8f, msaa = 4, anisotropic = 1,
            };
            RecompSettings.ReplaceCurrent(fxSettings);
            RecompSpectatorLens.SupersampleOverride = 1.5f;
            yield return Wait(3f);
            var spec = RecompSpectatorCamera.Instance;
            var lens = spec != null ? spec.GetComponent<RecompSpectatorLens>() : null;
            var fx = spec != null ? spec.GetComponent<RecompSpectatorFx>() : null;
            if (spec == null || lens == null || fx == null) { Log("no spectator camera"); yield break; }

            yield return GrabLoadedG17();
            if (gun == null || !hand.IsHoldingSomething) { Log("no gun in the hand - stopping"); yield break; }
            var cam = spec.Camera.transform;
            yield return PoseAim(cam, aimPoint);

            var target = new RenderTexture(Width, Height, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { name = "PortTest showcase-fire capture", antiAliasing = RecompProbe.PipelineMsaa() };
            target.Create();
            try
            {
                lens.CaptureTarget = target;
                yield return Wait(1.5f);
                Log($"ready: aiming {fx.Aiming} ({fx.AimAngle:0.0} deg, eye {fx.AimLineDistance * 100f:0.0} cm off the bore), focus {fx.FocusDistance:0.00} m on '{fx.CenterHitName}'");
                HideBody(true);
                Log($"aiming check: aiming {fx.Aiming}, focus {fx.FocusDistance:0.00} m on '{fx.CenterHitName}' -> {(fx.Aiming && fx.FocusDistance > 5f ? "PASS" : "FAIL")}");
                yield return Burst("fx", 6, spec, fx, target, cam, aimPoint);

                var plain = fxSettings.Clone();
                plain.depthOfField = false; plain.motionBlurMode = 0; plain.bloom = false; plain.chromaticAberration = false; plain.filmGrain = false; plain.cameraShake = false;
                RecompSettings.ReplaceCurrent(plain);
                yield return Wait(1.5f);
                yield return Burst("plain", 6, spec, fx, target, cam, aimPoint);
            }
            finally
            {
                HideBody(false);
                lens.CaptureTarget = null;
                target.Release();
                Destroy(target);
            }
        }

        // odd shots capture bucket a (10-17 cm from where the casing appeared), even shots bucket b (17-30 cm): one
        // read-back per shot, so no picture follows the read-back stall of another; the casing must have been seen for
        // 2 frames (its first frame has no previous matrix: no motion vector)
        IEnumerator Burst(string tag, int shots, RecompSpectatorCamera spec, RecompSpectatorFx fx, RenderTexture target, Transform cam, Vector3 aimPoint)
        {
            for (int k = 1; k <= shots; k++)
            {
                yield return PoseAim(cam, aimPoint, 30);
                yield return Wait(0.3f);
                bool wantA = k % 2 == 1;
                var before = new HashSet<int>(FindObjectsByType<Renderer>(FindObjectsInactive.Exclude, FindObjectsSortMode.None).Select(r => r.GetInstanceID()));
                Vector3 gunPos = muzzle.position;
                input.rightTrigger_raw = 1f;
                Renderer casing = null;
                Rigidbody casingBody = null;
                Vector3 firstSeen = Vector3.zero, lastPos = Vector3.zero, lastVp = Vector3.zero;
                float lastT = 0f;
                int seenFrames = 0;
                bool got = false;
                for (int f = 0; f < 60 && !got; f++)
                {
                    if (f == 4) input.rightTrigger_raw = 0f;
                    yield return new WaitForEndOfFrame();
                    float now = Time.realtimeSinceStartup;
                    if (casing == null)
                    {
                        foreach (var r in FindObjectsByType<Renderer>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
                        {
                            if (before.Contains(r.GetInstanceID()) || r.transform.IsChildOf(gunGo.transform)) continue;
                            if (r is ParticleSystemRenderer || r is TrailRenderer || r is LineRenderer) continue;
                            if (Vector3.Distance(r.bounds.center, gunPos) > 0.5f) continue;
                            casing = r;
                            casingBody = r.GetComponentInParent<Rigidbody>();
                            firstSeen = lastPos = r.bounds.center;
                            lastVp = spec.Camera.WorldToViewportPoint(lastPos);
                            lastT = now;
                            break;
                        }
                        continue;
                    }
                    seenFrames++;
                    var pos = casing.bounds.center;
                    var vp = spec.Camera.WorldToViewportPoint(pos);
                    float dist = Vector3.Distance(pos, firstSeen);
                    float speed = casingBody != null ? casingBody.linearVelocity.magnitude : Vector3.Distance(pos, lastPos) / Mathf.Max(1e-4f, now - lastT);
                    float pxPerFrame = new Vector2((vp.x - lastVp.x) * Width, (vp.y - lastVp.y) * Height).magnitude;
                    lastPos = pos; lastVp = vp; lastT = now;
                    bool inView = vp.z > 0f && vp.x > 0.06f && vp.x < 0.94f && vp.y > 0.06f && vp.y < 0.94f;
                    bool inBucket = wantA ? dist >= 0.10f && dist < 0.17f : dist >= 0.17f && dist < 0.30f;
                    if (!inView || !inBucket || seenFrames < 2) continue;
                    got = true;
                    var tex = Read(target);
                    string path = Path.Combine(outDir, $"porttest_showcase_fire_{tag}_{k}_{(wantA ? "a" : "b")}.png");
                    try { File.WriteAllBytes(path, tex.EncodeToPNG()); } catch (Exception ex) { Log($"write failed: {ex.Message}"); }
                    Destroy(tex);
                    Log($"{path}: casing '{casing.name}' at viewport ({vp.x:0.000}, {vp.y:0.000}), {dist * 100f:0.0} cm from where it appeared ({seenFrames} frames), {speed:0.0} m/s, {pxPerFrame:0} px/frame; " +
                        $"slide {SlideOffset() * 1000f:0.0} mm back, muzzle flash {MuzzleFlash()}; focus {fx.FocusDistance:0.00} m, aiming {fx.Aiming} ({fx.AimAngle:0.0} deg, eye {fx.AimLineDistance * 100f:0.0} cm), " +
                        $"object pass renderers {RecompSpectatorFx.ObjectPassRenderers}, motion blur {(RecompSettings.MotionBlurMode)RecompSettings.Current.motionBlurMode}");
                }
                input.rightTrigger_raw = 0f;
                if (casing == null) Log($"{tag} shot {k}: no casing seen");
                else if (!got) Log($"{tag} shot {k}: the casing never reached bucket {(wantA ? "a" : "b")} inside the view");
                yield return Wait(0.8f);
            }
        }

        // the player's own renderers other than the right hand and the gun (left hand, body items) are hidden from the
        // pictures (forceRenderingOff; restored at the end)
        readonly List<Renderer> hidden = new List<Renderer>();

        void HideBody(bool on)
        {
            if (!on) { foreach (var r in hidden) if (r != null) r.forceRenderingOff = false; hidden.Clear(); return; }
            var p = Singleton<Player>.I;
            if (p == null) return;
            foreach (var r in p.GetComponentsInChildren<Renderer>())
            {
                if (r.transform.IsChildOf(gunGo.transform)) continue;
                if (p.RightHand != null && r.transform.IsChildOf(p.RightHand)) continue;
                if (p.RightInteractionHand != null && r.transform.IsChildOf(p.RightInteractionHand.transform)) continue;
                if (r.forceRenderingOff) continue;
                r.forceRenderingOff = true;
                hidden.Add(r);
            }
            Log($"hid {hidden.Count} of the player's own renderers (left hand, body items)");
        }

        static Texture2D Read(RenderTexture rt)
        {
            RenderTexture src = rt, tmp = null;
            if (rt.antiAliasing > 1)
            {
                tmp = RenderTexture.GetTemporary(rt.width, rt.height, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB);
                Graphics.Blit(rt, tmp);
                src = tmp;
            }
            var prev = RenderTexture.active;
            var tex = new Texture2D(src.width, src.height, TextureFormat.RGB24, false);
            RenderTexture.active = src;
            tex.ReadPixels(new Rect(0, 0, src.width, src.height), 0, 0, false);
            tex.Apply(false);
            RenderTexture.active = prev;
            if (tmp != null) RenderTexture.ReleaseTemporary(tmp);
            return tex;
        }

        float SlideOffset() => slide != null ? Vector3.Distance(slide.localPosition, slideRest) : -1f;

        bool MuzzleFlash()
        {
            if (muzzle == null) return false;
            foreach (var l in FindObjectsByType<Light>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
                if (l.enabled && Vector3.Distance(l.transform.position, muzzle.position) < 0.25f) return true;
            foreach (var p in FindObjectsByType<ParticleSystem>(FindObjectsInactive.Exclude, FindObjectsSortMode.None))
                if (p.isPlaying && p.particleCount > 0 && Vector3.Distance(p.transform.position, muzzle.position) < 0.25f) return true;
            return false;
        }

        string SafeLoaded()
        {
            try { return gun.GetBarrels()?.FirstOrDefault()?.chamber?.ToString() ?? "?"; } catch (Exception) { return "?"; }
        }

        // ---------------------------------------------------------------- the gun (as HitchProbe / RecompShowcase)

        IEnumerator GrabLoadedG17()
        {
            var gunDef = FindItem("G17Gen3", "G17");
            var magDef = FindItem("GPistol_9mm_17rd_Magazine", "9mm_17rd");
            var roundDef = FindItem("Round_9x19mm_FMJ_115gr", "9x19mm_FMJ");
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
            try
            {
                if (magDef != null && roundDef != null)
                {
                    magGo = Items.SpawnItem(magDef, pos, Quaternion.identity);
                    var mag = magGo != null ? magGo.GetComponentInChildren<Magazine>() : null;
                    if (mag != null)
                    {
                        mag.LoadWithRound(roundDef);
                        var well = gun.GetMagazineWell(0);
                        if (well == null || !well.TryInsertMagazine(mag, 1f, skipAudio: true)) Log("magazine not inserted");
                        else magGo = null;
                    }
                }
                if (roundDef != null) gun.LoadAllChambers(new RoundData(roundDef));
            }
            catch (Exception e) { Log("loading threw " + e.GetType().Name + " " + e.Message); }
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
            slide = gunGo.GetComponentsInChildren<Transform>(true).FirstOrDefault(t => t.name.IndexOf("slide", StringComparison.OrdinalIgnoreCase) >= 0);
            if (slide != null) slideRest = slide.localPosition;
            Log($"G17 held {hand.IsHoldingSomething}, slide transform {(slide != null ? slide.name : "none")}");
        }

        void SetController(Vector3 worldPos, Quaternion worldRot)
        {
            DesktopRig.HandPoses[Footlong.Input.XRHand.Right] = new Pose(
                ctrlParent != null ? ctrlParent.InverseTransformPoint(worldPos) : worldPos,
                ctrlParent != null ? Quaternion.Inverse(ctrlParent.rotation) * worldRot : worldRot);
        }

        IEnumerator PoseMuzzle(Func<(Vector3 pos, Quaternion rot)> want, int frames)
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

        // the bore on the view axis 3 cm under the eye, muzzle 0.44 m ahead (rear sight ~0.27 m from the eye), at the target
        IEnumerator PoseAim(Transform cam, Vector3 aimPoint, int frames = 90) => PoseMuzzle(() =>
        {
            var dir = (aimPoint - cam.position).normalized;
            return (cam.position + dir * 0.44f - cam.up * 0.03f, Quaternion.LookRotation(dir, cam.up));
        }, frames);
    }
}
