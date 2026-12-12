using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using UnityEngine;
using UnityEngine.Rendering;

namespace PortTest
{
    // The Quest player's built-in LoadingScene (APK data.unity3d level0) on PC, from the files that
    // _analysis/work/bootflow/tools/build_loadingscene_bundle.py writes next to the content (-footlong-content):
    //   builtin_loadingscene_assets.unity3d  level0's assets (VoxelEnv material + shader graph, plane meshes, logo sprites)
    //   builtin_loadingscene.unity3d         level0's script-free roots as prefabs: "voxelEnvGrid Startup", "Loading Screen"
    //   builtin_loadingscene.json            level0's MonoBehaviours with their decoded serialized fields, Camera, RenderSettings
    // GameBoot builds CoreSystems as before; this instantiates the two roots (inactive), adds level0's components in their
    // original order with their serialized values (set before the first Awake, as deserialization does), applies the
    // values level0 has for the components GameBoot builds (CoreWhitelist), the Head camera and the RenderSettings.
    // Nothing is invented here: a value the JSON does not carry is left as built (logged as "left").
    public sealed class QuestLoadingScene
    {
        [Serializable] public class Doc { public int version; public string source, assetsBundle, sceneBundle; public Prefab[] prefabs; public Comp[] components; public Cam camera; public Render renderSettings; }
        [Serializable] public class Prefab { public string name, key; }
        [Serializable] public class Comp { public string path, type; public bool enabled; public int order; public Field[] fields; public string[] skipped; }
        [Serializable] public class Field { public string name, kind, value, refKind, path, type, key, note; public float[] values; public Ref[] refs; }
        [Serializable] public class Ref { public string kind, refKind, path, type, key, note; }
        [Serializable] public class Cam { public string path; public int clearFlags; public float[] backgroundColor; public float nearClip, farClip, fieldOfView, depth; public int cullingMask; public bool hdr, msaa, allowDynamicResolution, occlusionCulling; public int targetEye; public float stereoSeparation, stereoConvergence; }
        [Serializable] public class Render { public bool fog; public float[] fogColor; public int fogMode; public float fogDensity, linearFogStart, linearFogEnd; public int ambientMode; public float ambientIntensity; public float[] ambientSkyColor, ambientEquatorColor, ambientGroundColor, subtractiveShadowColor; public int defaultReflectionMode, defaultReflectionResolution, reflectionBounces; public float reflectionIntensity, haloStrength, flareStrength, flareFadeSpeed; public float[] ambientProbe; }

        public const string JsonFile = "builtin_loadingscene.json";

        // level0 components on objects GameBoot builds itself whose shipped values are applied here. ViewFade and its
        // Volume are wp-fade's (GameBoot sets them from _analysis/work/fade/level0_fade.py) and are left alone.
        static readonly HashSet<string> CoreWhitelist = new HashSet<string>
        {
            "Unity.XR.CoreUtils.XROrigin", "UnityEngine.Rendering.Universal.UniversalAdditionalCameraData",
            "UnityEngine.SpatialTracking.TrackedPoseDriver", "FMODUnity.StudioListener", "Footlong.Platform",
            "Footlong.FLSceneManager", "Footlong.ChallengesHelper",
        };

        const BindingFlags Inst = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly;

        public Doc doc;
        AssetBundle assets, scene;
        readonly Dictionary<string, GameObject> roots = new Dictionary<string, GameObject>();
        int set, left;

        /// <summary>The roots in level0's order; "Loading Screen" carries StartupLoadingScreen.</summary>
        public readonly List<GameObject> Roots = new List<GameObject>();

        static void Log(string s) => Debug.Log("[PortTest] boot: " + s);

        /// <summary>null (and a log line) when the content folder has no builtin_loadingscene files.</summary>
        public static QuestLoadingScene TryLoad(string contentDir)
        {
            if (string.IsNullOrEmpty(contentDir)) return null;
            var jpath = Path.Combine(contentDir, JsonFile);
            if (!File.Exists(jpath)) { Log("no " + JsonFile + " in the content folder: placeholder loading screens (run build_loadingscene_bundle.py)"); return null; }
            var q = new QuestLoadingScene { doc = JsonUtility.FromJson<Doc>(File.ReadAllText(jpath)) };
            q.assets = AssetBundle.LoadFromFile(Path.Combine(contentDir, q.doc.assetsBundle));
            q.scene = q.assets != null ? AssetBundle.LoadFromFile(Path.Combine(contentDir, q.doc.sceneBundle)) : null;
            if (q.assets == null || q.scene == null)
            {
                Debug.LogError("[PortTest] boot: the LoadingScene bundles did not load (" + q.doc.assetsBundle + ", " + q.doc.sceneBundle + ")");
                if (q.assets != null) q.assets.Unload(true);
                return null;
            }
            return q;
        }

        /// <summary>Instantiates level0's roots (inactive), adds and fills every level0 component; call before core is
        /// activated. Returns false when something essential is missing (the caller falls back to the placeholder).</summary>
        public bool Build(GameObject core)
        {
            roots["CoreSystems"] = core;
            foreach (var p in doc.prefabs)
            {
                var prefab = scene.LoadAsset<GameObject>(p.key);
                if (prefab == null) { Debug.LogError("[PortTest] boot: LoadingScene prefab missing: " + p.key); return false; }
                prefab.SetActive(false);                 // the copy starts inactive: components are added before any Awake
                var go = UnityEngine.Object.Instantiate(prefab);
                go.name = p.name;
                roots[p.name] = go;
                Roots.Add(go);
            }
            var added = new List<(Comp c, Component comp)>();
            foreach (var c in doc.components)
            {
                var go = Find(c.path);
                if (go == null && c.path.StartsWith("CoreSystems/"))
                {
                    // a CoreSystems object GameBoot does not build (a newer game build added one): say so loudly, but keep
                    // the rest of the loading scene - falling back to the placeholder would lose the splash as well
                    Debug.LogError("[PortTest] boot: LoadingScene has " + c.path + " (" + c.type + "), which GameBoot does not build: left out");
                    continue;
                }
                if (go == null) { Debug.LogError("[PortTest] boot: LoadingScene object missing: " + c.path); return false; }
                var t = FindType(c.type);
                if (t == null) { Debug.LogError("[PortTest] boot: LoadingScene type not found: " + c.type); return false; }
                Component comp;
                if (c.path == "CoreSystems" || c.path.StartsWith("CoreSystems/"))
                {
                    if (!CoreWhitelist.Contains(t.FullName)) continue;
                    comp = go.GetComponent(t);
                    if (comp == null) { Log($"left {c.path} {t.Name}: GameBoot did not build it"); continue; }
                }
                else comp = go.AddComponent(t);
                if (comp == null) { Debug.LogError("[PortTest] boot: could not add " + c.type + " to " + c.path); return false; }
                added.Add((c, comp));
            }
            // fields after every component exists (references between them)
            foreach (var (c, comp) in added)
            {
                if (comp is Behaviour b) b.enabled = c.enabled;
                foreach (var f in c.fields) Apply(comp, c, f);
                if (c.skipped != null && c.skipped.Length > 0) left += c.skipped.Length;
            }
            Log($"Quest LoadingScene from {doc.source}: {Roots.Count} roots, {added.Count} components, {set} fields set, {left} left as built");
            return true;
        }

        public void ApplyCamera(Camera cam)
        {
            var c = doc.camera;
            if (c == null || cam == null) return;
            cam.clearFlags = (CameraClearFlags)c.clearFlags;
            cam.backgroundColor = Col(c.backgroundColor);
            cam.nearClipPlane = c.nearClip; cam.farClipPlane = c.farClip; cam.fieldOfView = c.fieldOfView;
            cam.depth = c.depth; cam.cullingMask = c.cullingMask;
            cam.allowHDR = c.hdr; cam.allowMSAA = c.msaa; cam.allowDynamicResolution = c.allowDynamicResolution;
            cam.useOcclusionCulling = c.occlusionCulling; cam.stereoTargetEye = (StereoTargetEyeMask)c.targetEye;
            cam.stereoSeparation = c.stereoSeparation; cam.stereoConvergence = c.stereoConvergence;
        }

        /// <summary>level0's RenderSettings onto the active scene (the kit's boot scene, active until StartScreen).</summary>
        public void ApplyRenderSettings()
        {
            var r = doc.renderSettings;
            if (r == null) return;
            RenderSettings.skybox = null;
            RenderSettings.customReflectionTexture = null;
            RenderSettings.fog = r.fog; RenderSettings.fogColor = Col(r.fogColor); RenderSettings.fogMode = (FogMode)r.fogMode;
            RenderSettings.fogDensity = r.fogDensity; RenderSettings.fogStartDistance = r.linearFogStart; RenderSettings.fogEndDistance = r.linearFogEnd;
            RenderSettings.ambientMode = (AmbientMode)r.ambientMode;
            RenderSettings.ambientSkyColor = Col(r.ambientSkyColor); RenderSettings.ambientEquatorColor = Col(r.ambientEquatorColor);
            RenderSettings.ambientGroundColor = Col(r.ambientGroundColor); RenderSettings.ambientIntensity = r.ambientIntensity;
            RenderSettings.subtractiveShadowColor = Col(r.subtractiveShadowColor);
            RenderSettings.defaultReflectionMode = (DefaultReflectionMode)r.defaultReflectionMode;
            RenderSettings.defaultReflectionResolution = r.defaultReflectionResolution;
            RenderSettings.reflectionBounces = r.reflectionBounces; RenderSettings.reflectionIntensity = r.reflectionIntensity;
            RenderSettings.haloStrength = r.haloStrength; RenderSettings.flareStrength = r.flareStrength; RenderSettings.flareFadeSpeed = r.flareFadeSpeed;
            if (r.ambientProbe != null && r.ambientProbe.Length == 27)
            {
                // serialized as sh[0..26] = the struct's shr0..8, shg0..8, shb0..8
                var sh = new SphericalHarmonicsL2();
                for (int ch = 0; ch < 3; ch++) for (int i = 0; i < 9; i++) sh[ch, i] = r.ambientProbe[ch * 9 + i];
                RenderSettings.ambientProbe = sh;
            }
        }

        // ---------- helpers ----------
        GameObject Find(string path)
        {
            int slash = path.IndexOf('/');
            var rootName = slash < 0 ? path : path.Substring(0, slash);
            if (!roots.TryGetValue(rootName, out var root)) return null;
            if (slash < 0) return root;
            var t = root.transform.Find(path.Substring(slash + 1));     // finds inactive children too
            return t != null ? t.gameObject : null;
        }

        static readonly Dictionary<string, Type> typeCache = new Dictionary<string, Type>();
        static Type FindType(string aqn)
        {
            if (typeCache.TryGetValue(aqn, out var t)) return t;
            t = Type.GetType(aqn, false);
            if (t == null)
            {
                var full = aqn.Split(',')[0].Trim();
                foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
                {
                    try { t = asm.GetType(full, false); } catch (Exception) { t = null; }
                    if (t != null) break;
                }
            }
            typeCache[aqn] = t;
            return t;
        }

        static FieldInfo FindField(Type t, string name)
        {
            for (var x = t; x != null && x != typeof(MonoBehaviour); x = x.BaseType)
            {
                var f = x.GetField(name, Inst);
                if (f != null) return f;
            }
            return null;
        }

        static Color Col(float[] v) => v != null && v.Length >= 4 ? new Color(v[0], v[1], v[2], v[3]) : Color.black;
        static double D(string s) => double.Parse(s, NumberStyles.Float, CultureInfo.InvariantCulture);

        void Apply(Component comp, Comp c, Field f)
        {
            var fi = FindField(comp.GetType(), f.name);
            if (fi == null) { left++; Log($"left {c.path} {comp.GetType().Name}.{f.name}: no such field on PC"); return; }
            object v; bool ok;
            try { ok = Convert(f, fi.FieldType, out v); }
            catch (Exception e) { ok = false; v = null; Log($"left {c.path} {comp.GetType().Name}.{f.name}: {e.GetType().Name} {e.Message}"); }
            if (!ok) { left++; return; }
            fi.SetValue(comp, v);
            set++;
        }

        bool Convert(Field f, Type ft, out object v)
        {
            v = null;
            switch (f.kind)
            {
                case "value":
                    if (ft == typeof(bool)) { v = f.value != "0" && !f.value.Equals("false", StringComparison.OrdinalIgnoreCase); return true; }
                    if (ft.IsEnum) { v = Enum.ToObject(ft, (long)D(f.value)); return true; }
                    if (ft.IsPrimitive) { v = System.Convert.ChangeType(D(f.value), ft, CultureInfo.InvariantCulture); return true; }
                    return false;
                case "string":
                    if (ft != typeof(string)) return false;
                    v = f.value; return true;
                case "color":
                    if (ft != typeof(Color)) return false;
                    v = Col(f.values); return true;
                case "vector":
                    var a = f.values;
                    if (ft == typeof(Vector2) && a.Length == 2) { v = new Vector2(a[0], a[1]); return true; }
                    if (ft == typeof(Vector3) && a.Length == 3) { v = new Vector3(a[0], a[1], a[2]); return true; }
                    if (ft == typeof(Vector4) && a.Length == 4) { v = new Vector4(a[0], a[1], a[2], a[3]); return true; }
                    if (ft == typeof(Quaternion) && a.Length == 4) { v = new Quaternion(a[0], a[1], a[2], a[3]); return true; }
                    return false;
                case "layermask":
                    if (ft == typeof(LayerMask)) { LayerMask m = (int)D(f.value); v = m; return true; }
                    if (ft == typeof(int)) { v = (int)D(f.value); return true; }
                    return false;
                case "rectoffset":
                    if (ft != typeof(RectOffset)) return false;
                    v = new RectOffset((int)f.values[0], (int)f.values[1], (int)f.values[2], (int)f.values[3]); return true;
                case "ref":
                    return Resolve(new Ref { refKind = f.refKind, path = f.path, type = f.type, key = f.key }, ft, out v);
                case "reflist":
                    Type et = ft.IsArray ? ft.GetElementType()
                        : ft.IsGenericType && ft.GetGenericTypeDefinition() == typeof(List<>) ? ft.GetGenericArguments()[0] : null;
                    if (et == null) return false;
                    var items = new List<object>();
                    foreach (var r in f.refs ?? new Ref[0])
                    {
                        if (!Resolve(r, et, out var o)) return false;
                        items.Add(o);
                    }
                    if (ft.IsArray)
                    {
                        var arr = Array.CreateInstance(et, items.Count);
                        for (int i = 0; i < items.Count; i++) arr.SetValue(items[i], i);
                        v = arr;
                    }
                    else
                    {
                        var list = (IList)Activator.CreateInstance(ft);
                        foreach (var o in items) list.Add(o);
                        v = list;
                    }
                    return true;
            }
            return false;
        }

        bool Resolve(Ref r, Type want, out object v)
        {
            v = null;
            UnityEngine.Object o = null;
            switch (r.refKind)
            {
                case "none":
                    return !want.IsValueType;
                case "gameobject": { var g = Find(r.path); if (g == null) return false; o = g; break; }
                case "transform": { var g = Find(r.path); if (g == null) return false; o = g.transform; break; }
                case "component":
                {
                    var g = Find(r.path); var t = FindType(r.type);
                    if (g == null || t == null) return false;
                    o = g.GetComponent(t);
                    if (o == null) return false;
                    break;
                }
                case "asset":
                    o = assets.LoadAsset(r.key, typeof(UnityEngine.Object).IsAssignableFrom(want) ? want : typeof(UnityEngine.Object));
                    if (o == null) { Debug.LogError("[PortTest] boot: LoadingScene asset missing: " + r.key); return false; }
                    break;
                default:
                    return false;   // "unsupported": a Quest-only object (platform prefabs, the volume profile)
            }
            if (want.IsInstanceOfType(o)) { v = o; return true; }
            if (want == typeof(GameObject) && o is Component oc) { v = oc.gameObject; return true; }
            if (typeof(Component).IsAssignableFrom(want))
            {
                var g = o is GameObject og ? og : (o as Component)?.gameObject;
                var cc = g != null ? g.GetComponent(want) : null;
                if (cc != null) { v = cc; return true; }
            }
            return false;
        }
    }
}
