using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace PortTest
{
    // -porttest-render: render state against the Quest player's (render package). Once the first scene with a main camera
    // has run for -porttest-render-delay seconds (default 12): logs the active pipeline asset, renderer and features, URP
    // graphics settings, the main camera's volume stack (tonemapping, color adjustments, bloom, vignette), the enabled
    // global shader keywords, RenderSettings, lightmaps, reflection probes, and for up to 12 dynamic Footlong Standard
    // renderers (hands, gloves, guns, rounds first; up to 16) material keywords, texture formats / sRGB / mips and the reflection probes
    // Unity blends for them. Then CHECK lines: each Quest value, decoded from the APK (globalgamemanagers.assets, see
    // _analysis/work/render/dump_quest_urp.py), against the live one: "[PortTest] render: CHECK <what> PASS|FAIL".
    // Screenshots (desktop runs): <content dir>/porttest_render_A.png as built; with -porttest-render-ab also _B.png with
    // the pipeline asset's own volume profile cleared at run time (as on Quest, whose asset profile is empty).
    // -porttest-render-pose x,y,z,yaw,pitch: holds the main camera at that pose for the screenshots (same pose for a Quest
    // capture later). Log lines: "[PortTest] render: ...".
    [DefaultExecutionOrder(32000)]
    public sealed class RenderProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            var args = Environment.GetCommandLineArgs();
            if (Array.IndexOf(args, "-porttest-render") < 0) return;
            var go = new GameObject("PortTest.RenderProbe");
            DontDestroyOnLoad(go);
            var p = go.AddComponent<RenderProbe>();
            p.delay = float.TryParse(Arg(args, "-porttest-render-delay"), System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out var d) ? d : 12f;
            var pose = Arg(args, "-porttest-render-pose");
            if (pose != null)
            {
                var f = pose.Split(',').Select(x => float.Parse(x, System.Globalization.CultureInfo.InvariantCulture)).ToArray();
                p.posePos = new Vector3(f[0], f[1], f[2]); p.poseRot = Quaternion.Euler(f[4], f[3], 0f); p.hasPose = true;
            }
            p.ab = Array.IndexOf(args, "-porttest-render-ab") >= 0;
            var dir = Arg(args, "-porttest-content");
            p.outDir = !string.IsNullOrEmpty(dir) ? dir : RecompPaths.PersistentDataPath;
        }

        static string Arg(string[] a, string k) { int i = Array.IndexOf(a, k); return i >= 0 && i + 1 < a.Length ? a[i + 1] : null; }
        static void Log(string s) => Debug.Log("[PortTest] render: " + s);

        float delay, start = -1f;
        bool hasPose, ab, done;
        Vector3 posePos; Quaternion poseRot;
        string outDir;
        int stage;
        float stageAt;
        VolumeProfile savedQualityProfile;

        void LateUpdate()
        {
            var cam = Camera.main;
            if (cam == null) return;
            if (hasPose) cam.transform.SetPositionAndRotation(posePos, poseRot);
            if (start < 0) { start = Time.unscaledTime; return; }
            if (done || Time.unscaledTime - start < delay) return;
            if (stage == 0)
            {
                try { Report(cam); } catch (Exception e) { Log("report failed: " + e); }
                Shot("A");
                stage = 1; stageAt = Time.unscaledTime;
                if (!ab) done = true;
            }
            else if (stage == 1 && Time.unscaledTime - stageAt > 1f)
            {
                // B: the asset's own volume profile cleared (the Quest's asset profile has no components)
                savedQualityProfile = VolumeManager.instance.qualityDefaultProfile;
                VolumeManager.instance.SetQualityDefaultProfile(null);
                Log("A/B: quality default profile " + (savedQualityProfile != null ? savedQualityProfile.name : "none") + " -> none");
                stage = 2; stageAt = Time.unscaledTime;
            }
            else if (stage == 2 && Time.unscaledTime - stageAt > 1f)
            {
                LogStack(cam, "B");
                Shot("B");
                stage = 3; stageAt = Time.unscaledTime;
            }
            else if (stage == 3 && Time.unscaledTime - stageAt > 1f)
            {
                VolumeManager.instance.SetQualityDefaultProfile(savedQualityProfile);
                done = true;
            }
        }

        void Shot(string tag)
        {
            if (Application.isBatchMode) return;
            var path = Path.Combine(outDir, $"porttest_render_{tag}.png");
            ScreenCapture.CaptureScreenshot(path);
            var cam = Camera.main;
            Log($"screenshot {tag} -> {path} (camera {cam.transform.position.ToString("F3")} euler {cam.transform.eulerAngles.ToString("F1")})");
        }

        // ---- reflection helpers (the PC project's URP may or may not carry the game's additions)
        static object Field(object o, string name)
        {
            for (var t = o?.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (f != null) return f.GetValue(o);
            }
            return null;
        }
        static object ParamValue(object param) => param?.GetType().GetProperty("value")?.GetValue(param);
        static string P(VolumeComponent c, string name)
        {
            var p = Field(c, name) as VolumeParameter;
            if (p == null) return name + "=(absent)";
            return $"{name}={ParamValue(p)}{(p.overrideState ? "" : "(no ovr)")}";
        }

        static readonly string[] KeywordsOfInterest =
        {
            "_CLUSTER_LIGHT_LOOP", "_FORWARD_PLUS", "_REFLECTION_PROBE_BLENDING", "_REFLECTION_PROBE_BOX_PROJECTION",
            "_REFLECTION_PROBE_ATLAS", "REFLECTION_PROBE_ROTATION", "LIGHTMAP_BICUBIC_SAMPLING", "_MAIN_LIGHT_SHADOWS",
            "_MAIN_LIGHT_SHADOWS_CASCADE", "_ADDITIONAL_LIGHTS", "_ADDITIONAL_LIGHT_SHADOWS", "_SHADOWS_SOFT", "_LIGHT_LAYERS",
            "_LIGHT_COOKIES", "_SCREEN_SPACE_OCCLUSION", "_DBUFFER_MRT1", "_DBUFFER_MRT2", "_DBUFFER_MRT3", "LIGHTMAP_SHADOW_MIXING",
            "SHADOWS_SHADOWMASK", "EVALUATE_SH_MIXED", "EVALUATE_SH_VERTEX", "PROBE_VOLUMES_L1", "PROBE_VOLUMES_L2",
            "_WRITE_RENDERING_LAYERS", "FOG_LINEAR", "FOG_EXP", "FOG_EXP2", "STEREO_MULTIVIEW_ON", "STEREO_INSTANCING_ON", "NO_REFLECTION",
        };

        void Report(Camera cam)
        {
            var asset = GraphicsSettings.currentRenderPipeline as UniversalRenderPipelineAsset;
            Log($"scene {UnityEngine.SceneManagement.SceneManager.GetActiveScene().name}, graphics {SystemInfo.graphicsDeviceType}, " +
                $"color space {QualitySettings.activeColorSpace}, quality level {QualitySettings.names[QualitySettings.GetQualityLevel()]}");
            if (asset == null) { Log("no URP asset active"); return; }
            Log($"pipeline asset {asset.name}: hdr {asset.supportsHDR}, msaa {asset.msaaSampleCount}, renderScale {asset.renderScale}, " +
                $"depthTex {asset.supportsCameraDepthTexture}, opaqueTex {asset.supportsCameraOpaqueTexture}, mainLightShadows {asset.supportsMainLightShadows}, " +
                $"addLightShadows {asset.supportsAdditionalLightShadows}, softShadows {asset.supportsSoftShadows}, probeBlending {asset.reflectionProbeBlending}, " +
                $"boxProjection {asset.reflectionProbeBoxProjection}, probeAtlas {asset.reflectionProbeAtlas}, lightLayers {Field(asset, "m_SupportsLightLayers")}, " +
                $"cookies {Field(asset, "m_SupportsLightCookies")}, shEval {Field(asset, "m_ShEvalMode")}, lodCrossFade {Field(asset, "m_EnableLODCrossFade")}, " +
                $"gradingMode {asset.colorGradingMode}, lut {asset.colorGradingLutSize}, assetVolumeProfile {(asset.volumeProfile != null ? asset.volumeProfile.name + " [" + string.Join(",", asset.volumeProfile.components.Select(c => c.GetType().Name)) + "]" : "none")}");
            foreach (var rd in asset.rendererDataList.ToArray())
            {
                if (rd == null) continue;
                Log($"renderer {rd.name} ({rd.GetType().Name}): mode {Field(rd, "m_RenderingMode")}, postProcessData {(Field(rd, "postProcessData") as UnityEngine.Object)?.name ?? "none"}, " +
                    $"nativeRenderPass {Field(rd, "m_UseNativeRenderPass")}, features [{string.Join(", ", rd.rendererFeatures.Where(f => f != null).Select(f => f.GetType().Name + (f.isActive ? "" : "(off)")))}]");
            }
            GraphicsSettings.TryGetRenderPipelineSettings<URPReflectionProbeSettings>(out var rps);
            GraphicsSettings.TryGetRenderPipelineSettings<LightmapSamplingSettings>(out var lms);
            Log($"graphics settings: reflectionProbeRotation {(rps != null ? rps.UseReflectionProbeRotation.ToString() : "missing")}, " +
                $"bicubicLightmaps {(lms != null ? lms.useBicubicLightmapSampling.ToString() : "missing")}, globalDefaultProfile {VolumeManager.instance.globalDefaultProfile?.name}, " +
                $"qualityDefaultProfile {VolumeManager.instance.qualityDefaultProfile?.name}");

            var acd = cam.GetComponent<UniversalAdditionalCameraData>();
            Log($"camera {cam.name}: allowHDR {cam.allowHDR}, allowMSAA {cam.allowMSAA}, postProcessing {acd?.renderPostProcessing}, aa {acd?.antialiasing}, " +
                $"volumeMask {acd?.volumeLayerMask.value}, stereo {cam.stereoEnabled}, targetTexture {cam.targetTexture?.name ?? "-"}");
            LogStack(cam, "A");

            var kw = Shader.enabledGlobalKeywords.Select(k => k.name).ToHashSet();
            Log("global keywords on: " + string.Join(" ", KeywordsOfInterest.Where(kw.Contains)) + " | off: " + string.Join(" ", KeywordsOfInterest.Where(k => !kw.Contains(k))));

            var amb = RenderSettings.ambientProbe;
            Log($"RenderSettings: ambient {RenderSettings.ambientMode} sky {RenderSettings.ambientSkyColor} intensity {RenderSettings.ambientIntensity} probe.L0 ({amb[0, 0]:F3},{amb[1, 0]:F3},{amb[2, 0]:F3}), " +
                $"reflection {RenderSettings.defaultReflectionMode} custom {(RenderSettings.customReflectionTexture != null ? RenderSettings.customReflectionTexture.name : "none")} intensity {RenderSettings.reflectionIntensity} bounces {RenderSettings.reflectionBounces}, " +
                $"fog {RenderSettings.fog} {RenderSettings.fogMode} density {RenderSettings.fogDensity} color {RenderSettings.fogColor}, skybox {(RenderSettings.skybox != null ? RenderSettings.skybox.shader.name : "none")}, " +
                $"defaultReflection {(ReflectionProbe.defaultTexture != null ? ReflectionProbe.defaultTexture.name + " " + ReflectionProbe.defaultTexture.graphicsFormat : "none")} hdr {ReflectionProbe.defaultTextureHDRDecodeValues}");
            var lmaps = LightmapSettings.lightmaps;
            Log($"lightmaps {lmaps.Length} mode {LightmapSettings.lightmapsMode}, lightProbes {(LightmapSettings.lightProbes != null ? LightmapSettings.lightProbes.count : 0)}: " +
                string.Join("; ", lmaps.Take(6).Select(l => l.lightmapColor == null ? "null" : $"{l.lightmapColor.name} {l.lightmapColor.graphicsFormat} {l.lightmapColor.width} mips {l.lightmapColor.mipmapCount} sRGB {l.lightmapColor.isDataSRGB}")));
            foreach (var rp in FindObjectsByType<ReflectionProbe>(FindObjectsSortMode.None).Take(16))
            {
                var t = rp.texture;
                Log($"reflection probe {rp.name}: {rp.mode} enabled {rp.isActiveAndEnabled} importance {rp.importance} blend {rp.blendDistance} box {rp.boxProjection} bounds {rp.bounds.center.ToString("F1")}/{rp.bounds.size.ToString("F1")} " +
                    $"texture {(t != null ? t.name + " " + t.graphicsFormat + " " + t.width + " mips " + t.mipmapCount : "none")} hdr {rp.textureHDRDecodeValues} intensity {rp.intensity}");
            }

            // dynamic Footlong Standard renderers: hands, gloves, guns first
            var all = FindObjectsByType<Renderer>(FindObjectsSortMode.None)
                .Where(r => r.enabled && r.gameObject.activeInHierarchy && r.lightmapIndex < 0)
                .Where(r => r.sharedMaterials.Any(m => m != null && m.shader != null && m.shader.name.Contains("Footlong Standard")))
                .OrderByDescending(r => System.Text.RegularExpressions.Regex.IsMatch(r.name + " " + string.Join(" ", r.sharedMaterials.Where(m => m).Select(m => m.name)), "(?i)hand|glove|gun|pistol|rifle|revolver|shotgun|derringer|casing|bullet|round"))
                .Take(16).ToList();
            var probes = new List<ReflectionProbeBlendInfo>();
            foreach (var r in all)
            {
                r.GetClosestReflectionProbes(probes);
                var m = r.sharedMaterials.First(x => x != null && x.shader != null && x.shader.name.Contains("Footlong Standard"));
                var sb = new StringBuilder();
                sb.Append($"renderer {r.name} ({r.GetType().Name}) material {m.name}: keywords [{string.Join(" ", m.enabledKeywords.Select(k => k.name))}], ");
                sb.Append($"probeUsage {r.reflectionProbeUsage} anchor {(r.probeAnchor != null ? r.probeAnchor.name : "-")} lightProbes {r.lightProbeUsage}, probes [{string.Join(", ", probes.Select(p => p.probe.name + " " + p.weight.ToString("F2")))}]; ");
                foreach (var tex in new[] { "_BaseMap", "_BumpMap", "_PbrMap" })
                {
                    if (!m.HasTexture(tex)) continue;
                    var t = m.GetTexture(tex);
                    sb.Append(t == null ? $"{tex} none; " : $"{tex} {t.name} {t.graphicsFormat} {t.width} mips {t.mipmapCount} sRGB {t.isDataSRGB} aniso {t.anisoLevel}; ");
                }
                foreach (var f in new[] { "_Smoothness", "_Metallic", "_OcclusionStrength", "_BumpScale", "_EnvironmentReflections", "_SpecularHighlights" })
                    if (m.HasFloat(f)) sb.Append($"{f} {m.GetFloat(f):F2} ");
                foreach (var c in new[] { "_OccRoughMetal", "_BaseColor" })
                    if (m.HasColor(c)) sb.Append($"{c} {m.GetColor(c)} ");
                Log(sb.ToString());
            }

            Checks(asset, kw);
        }

        void LogStack(Camera cam, string tag)
        {
            var acd = cam.GetComponent<UniversalAdditionalCameraData>();
            var stack = acd != null && acd.volumeStack != null ? acd.volumeStack : VolumeManager.instance.stack;
            var tm = stack.GetComponent<Tonemapping>();
            var ca = stack.GetComponent<ColorAdjustments>();
            var bl = stack.GetComponent<Bloom>();
            var vg = stack.GetComponent<Vignette>();
            Log($"[{tag}] volume stack: Tonemapping {P(tm, "mode")} {P(tm, "gtContrast")} {P(tm, "gtLinearStart")} {P(tm, "gtLinearLength")} {P(tm, "gtBlackTightness")} {P(tm, "gtBlackLevel")} | " +
                $"ColorAdjustments {P(ca, "postExposure")} {P(ca, "contrast")} {P(ca, "colorFilter")} {P(ca, "colorFade")} {P(ca, "saturation")} | " +
                $"Bloom {P(bl, "intensity")} {P(bl, "threshold")} | Vignette {P(vg, "intensity")}");
        }

        // The Quest player's values (APK, decoded by _analysis/work/render/dump_quest_urp.py; independent of the PC project's
        // configuration code): Mobile_RPAsset, Mobile_Renderer, URP global settings, DefaultVolumeProfile Tonemapping.
        void Checks(UniversalRenderPipelineAsset asset, HashSet<string> kw)
        {
            int pass = 0, fail = 0;
            void C(string what, object expected, object actual)
            {
                bool ok = Equals(expected?.ToString(), actual?.ToString());
                if (ok) pass++; else fail++;
                Log($"CHECK {what}: expected {expected}, got {actual} {(ok ? "PASS" : "FAIL")}");
            }
            var cam = Camera.main;
            var acd = cam.GetComponent<UniversalAdditionalCameraData>();
            var stack = acd != null && acd.volumeStack != null ? acd.volumeStack : VolumeManager.instance.stack;
            var tm = stack.GetComponent<Tonemapping>();
            C("tonemapping mode (3 = GT)", 3, Convert.ToInt32(tm.mode.value));
            C("GT contrast", "1", ParamValue(Field(tm, "gtContrast")));
            C("GT linear start", "0.22", ParamValue(Field(tm, "gtLinearStart")));
            C("GT linear length", "0.4", ParamValue(Field(tm, "gtLinearLength")));
            C("GT black tightness", "1.33", ParamValue(Field(tm, "gtBlackTightness")));
            C("GT black level", "0", ParamValue(Field(tm, "gtBlackLevel")));
            C("ColorAdjustments.colorFade exists", true, Field(stack.GetComponent<ColorAdjustments>(), "colorFade") != null);
            C("asset volume profile components", 0, asset.volumeProfile != null ? asset.volumeProfile.components.Count : 0);
            C("bloom intensity", "0", ParamValue(Field(stack.GetComponent<Bloom>(), "intensity")));
            C("vignette intensity", "0", ParamValue(Field(stack.GetComponent<Vignette>(), "intensity")));
            C("msaa", 2, asset.msaaSampleCount);
            C("hdr", true, asset.supportsHDR);
            C("reflection probe blending", true, asset.reflectionProbeBlending);
            C("reflection probe box projection", true, asset.reflectionProbeBoxProjection);
            C("reflection probe atlas", false, asset.reflectionProbeAtlas);
            C("main light shadows", false, asset.supportsMainLightShadows);
            C("additional light shadows", false, asset.supportsAdditionalLightShadows);
            C("light layers", "False", Field(asset, "m_SupportsLightLayers"));
            C("light cookies", "False", Field(asset, "m_SupportsLightCookies"));
            C("SH eval mode (3 = per pixel)", "PerPixel", Field(asset, "m_ShEvalMode"));
            C("rendering mode", "ForwardPlus", Field(asset.rendererDataList[0], "m_RenderingMode"));
            C("active renderer features other than post", 0, asset.rendererDataList[0].rendererFeatures.Count(f => f != null && f.isActive && f.GetType().Name != "OnTilePostProcessFeature"));
            GraphicsSettings.TryGetRenderPipelineSettings<URPReflectionProbeSettings>(out var rps);
            GraphicsSettings.TryGetRenderPipelineSettings<LightmapSamplingSettings>(out var lms);
            C("reflection probe rotation", true, rps?.UseReflectionProbeRotation);
            C("bicubic lightmap sampling", true, lms?.useBicubicLightmapSampling);
            // every shipped Footlong Standard forward variant has these on / none has these
            foreach (var k in new[] { "_CLUSTER_LIGHT_LOOP", "_REFLECTION_PROBE_BLENDING", "_REFLECTION_PROBE_BOX_PROJECTION", "REFLECTION_PROBE_ROTATION", "LIGHTMAP_BICUBIC_SAMPLING" })
                C("global keyword " + k, true, kw.Contains(k));
            foreach (var k in new[] { "_REFLECTION_PROBE_ATLAS", "_MAIN_LIGHT_SHADOWS", "_ADDITIONAL_LIGHT_SHADOWS", "_SHADOWS_SOFT", "_LIGHT_LAYERS", "_LIGHT_COOKIES", "_SCREEN_SPACE_OCCLUSION", "EVALUATE_SH_MIXED", "EVALUATE_SH_VERTEX" })
                C("global keyword " + k, false, kw.Contains(k));
            Log($"checks: {pass} pass, {fail} fail");
        }
    }
}
