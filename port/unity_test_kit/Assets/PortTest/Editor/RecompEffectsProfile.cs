using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace PortTest.Editor
{
    // PORT (wp-recomp) - build-side half of the spectator camera's post-processing (PortTest.RecompSpectatorFx).
    // URP strips the post-processing shader variants no VolumeProfile asset under Assets/ uses ("Strip Unused Post
    // Processing Variants" is on in Assets/Settings/UniversalRenderPipelineGlobalSettings.asset; URP
    // ShaderBuildPreprocessor.GetSupportedFeaturesFromVolumes scans every VolumeProfile under Assets). The game's
    // profiles use none of Bloom / Chromatic Aberration / Film Grain / Motion Blur / Depth of Field, so without this asset
    // the player would lack _BLOOM_LQ, _CHROMATIC_ABERRATION, _FILM_GRAIN (UberPost) and the motion blur / depth of field
    // passes, and the spectator effects would silently do nothing. This makes
    // Assets/PortTest/Game/Resources/RecompSpectatorEffects.asset with those overrides (Bloom with low-quality filtering
    // and no dirt = the _BLOOM_LQ variant the runtime uses; Bokeh depth of field); the runtime loads it from Resources and
    // sets the values (RecompSpectatorFx.Configure). It adds variants to the build only; no runtime setting changes.
    // Call Ensure() from PortTestSetup.Configure before building; it also runs once after each editor load.
    public static class RecompEffectsProfile
    {
        public const string AssetPath = "Assets/PortTest/Game/Resources/RecompSpectatorEffects.asset";

        [InitializeOnLoadMethod]
        static void AfterLoad()
        {
            EditorApplication.delayCall += () => Ensure();
        }

        public static void Ensure()
        {
            EnsureObjectMotionMaterial();
            var p = AssetDatabase.LoadAssetAtPath<VolumeProfile>(AssetPath);
            bool created = false;
            if (p == null)
            {
                Directory.CreateDirectory(Path.GetDirectoryName(AssetPath));
                p = ScriptableObject.CreateInstance<VolumeProfile>();
                AssetDatabase.CreateAsset(p, AssetPath);
                created = true;
            }
            bool changed = created;
            changed |= Add<Bloom>(p, b => { b.highQualityFiltering.Override(false); b.dirtIntensity.Override(0f); b.intensity.Override(0.35f); b.threshold.Override(1f); b.scatter.Override(0.6f); });
            changed |= Add<ChromaticAberration>(p, c => c.intensity.Override(0.075f));
            changed |= Add<FilmGrain>(p, g => { g.type.Override(FilmGrainLookup.Thin1); g.intensity.Override(0.2f); g.response.Override(0.8f); });
            changed |= Add<MotionBlur>(p, m => { m.mode.Override(MotionBlurMode.CameraOnly); m.quality.Override(MotionBlurQuality.Low); m.intensity.Override(0.3f); m.clamp.Override(0.05f); });
            changed |= Add<DepthOfField>(p, d => { d.mode.Override(DepthOfFieldMode.Bokeh); d.focusDistance.Override(10f); d.focalLength.Override(28f); d.aperture.Override(8f); });
            if (changed)
            {
                EditorUtility.SetDirty(p);
                AssetDatabase.SaveAssets();
                Debug.Log("[PortTest] recomp: spectator effects profile " + (created ? "created" : "updated") + " at " + AssetPath + " (keeps the post-processing variants in the build)");
            }
        }

        // Motion Blur "Camera + Objects" (PortTest.RecompObjectMotionPass): its override material, so URP's
        // ObjectMotionVectorFallback shader (a hidden package shader nothing else in the build references) is in the
        // player; loaded from Resources at run time. The CameraMotionBlur object passes need no keyword: the MotionBlur
        // override in the profile above keeps that shader.
        public const string MaterialPath = "Assets/PortTest/Game/Resources/RecompObjectMotionVectors.mat";

        static void EnsureObjectMotionMaterial()
        {
            if (AssetDatabase.LoadAssetAtPath<Material>(MaterialPath) != null) return;
            var sh = Shader.Find("Hidden/Universal Render Pipeline/ObjectMotionVectorFallback");
            if (sh == null) { Debug.LogError("[PortTest] recomp: ObjectMotionVectorFallback shader not found - Camera + Objects will act as Camera"); return; }
            Directory.CreateDirectory(Path.GetDirectoryName(MaterialPath));
            AssetDatabase.CreateAsset(new Material(sh) { name = "RecompObjectMotionVectors" }, MaterialPath);
            AssetDatabase.SaveAssets();
            Debug.Log("[PortTest] recomp: object motion vector material created at " + MaterialPath);
        }

        static bool Add<T>(VolumeProfile p, System.Action<T> set) where T : VolumeComponent
        {
            if (p.Has<T>()) return false;
            var c = p.Add<T>(false);
            set(c);
            c.name = typeof(T).Name;
            AssetDatabase.AddObjectToAsset(c, p);
            return true;
        }
    }
}
