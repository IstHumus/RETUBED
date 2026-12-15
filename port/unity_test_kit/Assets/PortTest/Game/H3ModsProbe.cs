using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Footlong;
using Footlong.Content;
using UnityEngine;

namespace PortTest
{
    // -porttest-h3mods [-porttest-h3mods-file <h3mods.json>] (desktop, in the Hub): Quest mods compiled by
    // recomp/h3mod.py and placed in the game's content folder (footlong.aaa_mods.hdog, footlong.zzz_mods.hdog) load
    // through the game's own content system. The expectations come from the h3mods.json that the compile step writes
    // beside the modules (default: the content folder's, -footlong-content). For every compiled mod:
    //   bundles   each of its item bundles is registered (the catalog of footlong.zzz_mods.hdog and the entries of
    //             footlong.aaa_mods.hdog were read) and each asset GUID it added resolves to a bundle
    //   items     each new definition exists under its content ID (extref://...) with the class the recipe made
    //   refs      each of its references into the mod's bundles (prefab, icon, spawner sprite) loads (GetHandle)
    //   spawn     each spawnable item is spawned with Items.SpawnItem: it has renderers, every mesh has vertices,
    //             every material has a supported shader that is not the error shader, every texture is in a format the
    //             PC supports
    //   textures  each texture the mod made or re-encoded is loaded somewhere with the expected format and size
    //   fields    each field the recipe set (on the new definitions, their sub-definitions, edited base definitions
    //             such as every room's repopulate setting, and the components of the item prefabs such as a
    //             magazine's capacity) holds the compiled value; lists the recipe changed have the compiled length
    // Logs "[PortTest] h3mods: <check>: PASS|FAIL (...)" and "[PortTest] h3mods: N passed, M failed".
    public sealed class H3ModsProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-h3mods") < 0) return;
            var go = new GameObject("PortTest.H3ModsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<H3ModsProbe>();
        }

        // ---------------------------------------------------------------------------- h3mods.json (JsonUtility)
        [Serializable] class Record { public string game_build; public string[] modules; public Expect expect; public ConflictE[] conflicts; }
        [Serializable] class ConflictE { public string kind; public string first; public string second; public string winner; public string field; public int count; public string text; }
        [Serializable] class Expect { public ModE[] mods; }
        [Serializable] class ModE { public string id; public string name; public string file; public string module; public ItemE[] items; public CheckE[] checks; public TexE[] textures; public string[] bundles; public string[] warnings; }
        [Serializable] class ItemE { public string key; public string @ref; public string script; public bool spawn; public RefE[] refs; }
        [Serializable] class RefE { public string prop; public string field; public string guid; public string sub; public string type; public bool missing; }
        [Serializable] class CheckE { public string @ref; public string prop; public string component; public string kind; public string text; public double num; public bool flag; public string[] path; public string[] items; public string overridden_by; }
        [Serializable] class TexE { public string name; public int width; public int height; public int format; public int mips; }

        const BindingFlags F = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        const BindingFlags S = BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
        int passed, failed;
        readonly List<GameObject> spawned = new List<GameObject>();
        readonly Dictionary<string, GameObject> spawnedByRef = new Dictionary<string, GameObject>();
        readonly List<object> handles = new List<object>();

        static void Log(string s) => Debug.Log("[PortTest] h3mods: " + s);

        void Check(string name, bool ok, string detail)
        {
            if (ok) passed++; else failed++;
            Log($"{name}: {(ok ? "PASS" : "FAIL")} ({detail})");
        }

        static string Arg(string name)
        {
            var a = Environment.GetCommandLineArgs();
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length ? a[i + 1] : null;
        }

        static IDictionary Dict(string field) => typeof(ContentLoadManager).GetField(field, S)?.GetValue(null) as IDictionary;

        IEnumerator Start()
        {
            string file = Arg("-porttest-h3mods-file") ?? Path.Combine(Arg("-footlong-content") ?? ".", "h3mods.json");
            Record rec = null;
            try { rec = JsonUtility.FromJson<Record>(File.ReadAllText(file, Encoding.UTF8)); }
            catch (Exception e) { Check("setup: h3mods.json", false, $"{file}: {e.GetType().Name}: {e.Message}"); }
            if (rec == null || rec.expect == null || rec.expect.mods == null || rec.expect.mods.Length == 0)
            {
                if (rec != null) Check("setup: h3mods.json", false, $"{file} names no compiled mod");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }

            Player player = null;
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 180f)
            {
                player = Singleton<Player>.I;
                if (player != null && ContentLoadManager.IsInitialized) break;
                yield return null;
            }
            if (player == null || !ContentLoadManager.IsInitialized)
            {
                Check("setup: content and player", false, $"content initialized {ContentLoadManager.IsInitialized}, player {player != null} within 180 s");
                Log($"{passed} passed, {failed} failed");
                yield break;
            }
            for (float w = Time.realtimeSinceStartup; Time.realtimeSinceStartup - w < 3f;) yield return null;

            var refs = Dict("ReferencableAssetsByExtRef");
            var bundles = Dict("BundlesByName");
            var guids = Dict("AssetsByGuid");
            Check("setup: the content system's tables", refs != null && bundles != null && guids != null,
                $"assets by content ID {refs?.Count}, bundles {bundles?.Count}, assets by GUID {guids?.Count}");
            if (refs == null || bundles == null || guids == null) { Log($"{passed} passed, {failed} failed"); yield break; }
            Log($"{rec.expect.mods.Length} mod(s) in {file} (game build {rec.game_build}); modules {string.Join(", ", rec.modules ?? new string[0])}; loaded modules {string.Join(", ", ContentLoadManager.GetLoadedModules())}");

            // where two mods meet (the compile step's order decides; the fields below hold the winner's values)
            foreach (var c in rec.conflicts ?? new ConflictE[0]) Log($"conflict ({c.kind}): {c.text}");

            foreach (var m in rec.expect.mods)
            {
                string who = $"{m.name} ({m.id})";
                if (!string.IsNullOrEmpty(m.module))
                {
                    Check($"{who}: module", ContentLoadManager.GetLoadedModules().Contains(m.module), $"module {m.module} loaded");
                    continue;
                }
                // bundles and their assets
                var missingBundles = (m.bundles ?? new string[0]).Where(b => !bundles.Contains(b)).ToList();
                var refGuids = (m.items ?? new ItemE[0]).SelectMany(i => i.refs ?? new RefE[0]).Select(r => r.guid).Distinct().ToList();
                var missingGuids = refGuids.Where(g => !guids.Contains(g)).ToList();
                if ((m.bundles ?? new string[0]).Length > 0 || refGuids.Count > 0)
                    Check($"{who}: bundles registered", missingBundles.Count == 0 && missingGuids.Count == 0,
                        $"{(m.bundles ?? new string[0]).Length} bundle(s), {refGuids.Count} asset GUID(s)" +
                        (missingBundles.Count > 0 ? "; missing bundles: " + string.Join(", ", missingBundles) : "") +
                        (missingGuids.Count > 0 ? "; missing GUIDs: " + string.Join(", ", missingGuids) : ""));

                // new definitions by content ID
                int found = 0; string firstMissing = null;
                foreach (var it in m.items ?? new ItemE[0])
                {
                    var a = refs.Contains(it.@ref) ? refs[it.@ref] as ReferencableAsset : null;
                    bool ok = a != null && (string.IsNullOrEmpty(it.script) || a.GetType().FullName == it.script);
                    if (ok) found++;
                    else firstMissing = firstMissing ?? $"{it.@ref} ({(a == null ? "not found" : "class " + a.GetType().FullName + ", expected " + it.script)})";
                }
                if ((m.items ?? new ItemE[0]).Length > 0)
                    Check($"{who}: new definitions", firstMissing == null, $"{found} of {m.items.Length} found by content ID{(firstMissing != null ? "; first missing: " + firstMissing : "")}");

                // references into the mod's bundles load
                // (a reference the compile step found the recipe naming wrongly, "missing", fails on the Quest as well:
                // it must not load here either, so the mod behaves as it does there)
                foreach (var w in m.warnings ?? new string[0]) Log($"{who}: compile warning: {w}");
                int loaded = 0, refsTotal = 0, asOnQuest = 0; string firstRefFail = null;
                foreach (var it in m.items ?? new ItemE[0])
                {
                    var a = refs.Contains(it.@ref) ? refs[it.@ref] as ReferencableAsset : null;
                    if (a == null) continue;
                    foreach (var r in it.refs ?? new RefE[0])
                    {
                        if (r.field == "_prefab") continue;          // the prefab is checked by spawning it
                        refsTotal++;
                        string why = LoadRef(a, r, out UnityEngine.Object obj);
                        if (r.missing)
                        {
                            if (obj == null) asOnQuest++;
                            else firstRefFail = firstRefFail ?? $"{it.key}.{r.field}: '{r.sub}' loaded, but the compile step expected it not to (as on the Quest)";
                            continue;
                        }
                        if (why == null && obj is Sprite sp) why = sp.texture != null ? TextureProblem(sp.texture) : "the sprite has no texture";
                        if (why == null && obj is Texture2D tx) why = TextureProblem(tx);
                        if (why == null) loaded++;
                        else firstRefFail = firstRefFail ?? $"{it.key}.{(string.IsNullOrEmpty(r.prop) ? "" : r.prop + ".")}{r.field}: {why}";
                    }
                }
                if (refsTotal > 0)
                    Check($"{who}: icons and sprites load", firstRefFail == null, $"{loaded} of {refsTotal} loaded" +
                        (asOnQuest > 0 ? $", {asOnQuest} blank as on the Quest (the recipe names a picture its bundle does not have)" : "") +
                        (firstRefFail != null ? "; first problem: " + firstRefFail : ""));

                // spawn
                foreach (var it in (m.items ?? new ItemE[0]).Where(i => i.spawn))
                {
                    var def = refs.Contains(it.@ref) ? refs[it.@ref] as ItemDef : null;
                    if (def == null) { Check($"{who}: spawn {it.key}", false, "no ItemDef under " + it.@ref); continue; }
                    GameObject go = null; string error = null;
                    var head = player.Head != null ? player.Head : player.transform;
                    var fwd = Vector3.ProjectOnPlane(head.forward, Vector3.up).normalized;
                    if (fwd.sqrMagnitude < 0.5f) fwd = Vector3.forward;
                    var pos = head.position + fwd * 1.5f + Vector3.up * (0.3f * (spawned.Count % 4)) + Vector3.Cross(Vector3.up, fwd) * (0.4f * (spawned.Count % 5 - 2));
                    try { go = Items.SpawnItem(def, pos, Quaternion.LookRotation(fwd)); }
                    catch (Exception e) { error = e.GetType().Name + ": " + e.Message; }
                    if (go != null)
                    {
                        spawned.Add(go); spawnedByRef[it.@ref] = go;
                        foreach (var rb in go.GetComponentsInChildren<Rigidbody>(true)) rb.isKinematic = true;
                    }
                    yield return null; yield return null;
                    string rproblem = null, rdetail = null;
                    if (go != null) rproblem = RenderProblem(go, out rdetail);
                    Check($"{who}: spawn {it.key}", go != null && error == null && rproblem == null,
                        go == null ? $"SpawnItem gave nothing{(error != null ? "; threw " + error : "")}" : (rproblem ?? rdetail) + (error != null ? "; threw " + error : ""));
                }

                // textures the mod made or re-encoded
                if ((m.textures ?? new TexE[0]).Length > 0)
                {
                    var all = Resources.FindObjectsOfTypeAll<Texture2D>();
                    int ok = 0; string first = null;
                    foreach (var t in m.textures)
                    {
                        var hits = all.Where(x => x != null && x.name == t.name).ToList();
                        var hit = hits.FirstOrDefault(x => (int)x.format == t.format && x.width == t.width && x.height == t.height && (t.mips <= 0 || x.mipmapCount == t.mips));
                        if (hit != null && TextureProblem(hit) == null) ok++;
                        else first = first ?? (hits.Count == 0 ? $"{t.name}: not loaded" : $"{t.name}: {string.Join("; ", hits.Select(x => $"{x.format} {x.width}x{x.height} {x.mipmapCount} mip(s)"))}, expected {(TextureFormat)t.format} {t.width}x{t.height} {t.mips} mip(s)");
                    }
                    Check($"{who}: textures", first == null, $"{ok} of {m.textures.Length} loaded as compiled{(first != null ? "; first problem: " + first : "")}");
                }

                // fields (a field a later mod set again holds that mod's value: h3mods.json says so, "overridden_by")
                var checks = m.checks ?? new CheckE[0];
                if (checks.Length > 0)
                {
                    int ok = 0, overridden = 0; string first = null; int shown = 0;
                    var by = new SortedSet<string>();
                    foreach (var c in checks)
                    {
                        string why = FieldProblem(refs, c);
                        if (why == null)
                        {
                            ok++;
                            if (!string.IsNullOrEmpty(c.overridden_by)) { overridden++; by.Add(c.overridden_by); }
                        }
                        else
                        {
                            if (first == null) first = why;
                            if (shown++ < 5) Log($"{who}: field difference: {why}");
                        }
                    }
                    Check($"{who}: fields as compiled", first == null, $"{ok} of {checks.Length} hold the compiled value" +
                        (overridden > 0 ? $", {overridden} overridden by {string.Join(", ", by)} as compiled" : "") +
                        (first != null ? "; first difference: " + first : ""));
                }
                yield return null;
            }

            foreach (var go in spawned) if (go != null) Destroy(go);
            foreach (var h in handles) { try { h.GetType().GetMethod("Release", F)?.Invoke(h, null); } catch (Exception) { } }
            Log($"{passed} passed, {failed} failed");
        }

        // ------------------------------------------------------------------------------------------- helpers
        static object FieldOf(object o, string name)
        {
            for (var t = o?.GetType(); t != null; t = t.BaseType)
            {
                var f = t.GetField(name, F | BindingFlags.DeclaredOnly);
                if (f != null) return f.GetValue(o);
            }
            throw new MissingFieldException(o?.GetType().Name, name);
        }

        static object Prop(ReferencableAsset a, string prop)
        {
            if (string.IsNullOrEmpty(prop)) return a;
            if (FieldOf(a, "_propertiesList") is IEnumerable list)
                foreach (var p in list)
                    if (p != null && p.GetType().FullName == prop) return p;
            return null;
        }

        string LoadRef(ReferencableAsset a, RefE r, out UnityEngine.Object obj)
        {
            obj = null;
            try
            {
                var owner = Prop(a, r.prop);
                if (owner == null) return "no " + r.prop;
                var reference = FieldOf(owner, r.field);
                if (reference == null) return "the reference is empty";
                var get = reference.GetType().GetMethods(F).FirstOrDefault(x => x.Name == "GetHandle" && x.GetParameters().Length == 3);
                if (get == null) return "no GetHandle on " + reference.GetType().Name;
                var handle = get.Invoke(reference, new object[] { "", "", 0 });
                if (handle == null) return "no handle";
                handles.Add(handle);
                obj = handle.GetType().GetProperty("Object", F)?.GetValue(handle) as UnityEngine.Object;
                return obj == null ? "the asset did not load" : null;
            }
            catch (Exception e) { var x = e is TargetInvocationException t && t.InnerException != null ? t.InnerException : e; return x.GetType().Name + ": " + x.Message; }
        }

        static readonly HashSet<TextureFormat> MobileOnly = new HashSet<TextureFormat>(Enum.GetValues(typeof(TextureFormat)).Cast<TextureFormat>()
            .Where(f => f.ToString().StartsWith("ASTC", StringComparison.Ordinal) || f.ToString().StartsWith("ETC", StringComparison.Ordinal) || f.ToString().StartsWith("EAC", StringComparison.Ordinal) || f.ToString().StartsWith("PVRTC", StringComparison.Ordinal)));

        static string TextureProblem(Texture2D t)
        {
            if (t == null) return "a missing texture";
            if (t.width <= 0 || t.height <= 0) return $"{t.name}: no size";
            if (MobileOnly.Contains(t.format) || !SystemInfo.SupportsTextureFormat(t.format)) return $"{t.name}: {t.format}, a format this PC cannot sample";
            return null;
        }

        static string RenderProblem(GameObject go, out string detail)
        {
            var renderers = go.GetComponentsInChildren<Renderer>(true).Where(r => r is MeshRenderer || r is SkinnedMeshRenderer).ToList();
            int meshes = 0, mats = 0, texs = 0;
            string problem = null;
            if (renderers.Count == 0) problem = "no mesh renderer";
            foreach (var r in renderers)
            {
                Mesh mesh = r is SkinnedMeshRenderer s ? s.sharedMesh : r.GetComponent<MeshFilter>()?.sharedMesh;
                if (mesh == null || mesh.vertexCount == 0) problem = problem ?? $"{r.name}: {(mesh == null ? "no mesh" : "an empty mesh")}";
                else meshes++;
                foreach (var mat in r.sharedMaterials)
                {
                    if (mat == null) { problem = problem ?? $"{r.name}: a missing material"; continue; }
                    mats++;
                    if (mat.shader == null || mat.shader.name == "Hidden/InternalErrorShader" || !mat.shader.isSupported)
                        problem = problem ?? $"{r.name}: material {mat.name} draws with {(mat.shader == null ? "no shader" : mat.shader.name + (mat.shader.isSupported ? "" : " (not supported)"))}";
                    foreach (int id in mat.GetTexturePropertyNameIDs())
                    {
                        if (!(mat.GetTexture(id) is Texture2D t)) continue;
                        texs++;
                        problem = problem ?? TextureProblem(t);
                    }
                }
            }
            detail = $"{renderers.Count} renderer(s), {meshes} mesh(es), {mats} material(s), {texs} texture(s)";
            return problem == null ? null : problem + "; " + detail;
        }

        string FieldProblem(IDictionary refs, CheckE c)
        {
            string where = $"{c.@ref}{(string.IsNullOrEmpty(c.prop) ? "" : " " + c.prop)}{(string.IsNullOrEmpty(c.component) ? "" : " component " + c.component)} {string.Join(".", c.path ?? new string[0])}";
            try
            {
                var targets = new List<object>();
                if (!string.IsNullOrEmpty(c.component))
                {
                    foreach (var r in c.items ?? new[] { c.@ref })
                        if (spawnedByRef.TryGetValue(r, out var go) && go != null)
                            targets.AddRange(go.GetComponentsInChildren<MonoBehaviour>(true).Where(x => x != null && x.GetType().FullName == c.component));
                    if (targets.Count == 0) return where + ": no spawned " + c.component;
                }
                else
                {
                    var a = refs.Contains(c.@ref) ? refs[c.@ref] as ReferencableAsset : null;
                    if (a == null) return where + ": no asset under that content ID";
                    var o = Prop(a, c.prop);
                    if (o == null) return where + ": no " + c.prop;
                    targets.Add(o);
                }
                string last = null;
                foreach (var t in targets)
                {
                    object v = t;
                    foreach (var step in c.path ?? new string[0])
                    {
                        if (step.StartsWith("[", StringComparison.Ordinal) && step.EndsWith("]", StringComparison.Ordinal))
                        {
                            int i = int.Parse(step.Substring(1, step.Length - 2));
                            v = v is IList l ? (i < l.Count ? l[i] : throw new IndexOutOfRangeException($"{i} of {l.Count}")) : throw new InvalidCastException("not a list: " + v?.GetType().Name);
                        }
                        else v = FieldOf(v, step);
                    }
                    string why = Compare(v, c);
                    if (why == null) return null;
                    last = why;
                }
                return where + ": " + last;
            }
            catch (Exception e) { var x = e is TargetInvocationException t && t.InnerException != null ? t.InnerException : e; return where + ": " + x.GetType().Name + ": " + x.Message; }
        }

        static string Compare(object v, CheckE c)
        {
            switch (c.kind)
            {
                case "num":
                    {
                        double d = Convert.ToDouble(v);
                        return System.Math.Abs(d - c.num) <= 1e-4 * System.Math.Max(1.0, System.Math.Abs(c.num)) ? null : $"{d} (compiled {c.num})";
                    }
                case "bool":
                    return Convert.ToBoolean(v) == c.flag ? null : $"{v} (compiled {c.flag})";
                case "str":
                    {
                        string s = v as string ?? v?.ToString() ?? "";
                        return s == (c.text ?? "") ? null : $"'{s}' (compiled '{c.text}')";
                    }
                case "count":
                    {
                        int n = v is ICollection col ? col.Count : v is IEnumerable e ? e.Cast<object>().Count() : -1;
                        return n == (int)c.num ? null : $"{n} entries (compiled {c.num})";
                    }
            }
            return "unknown check kind " + c.kind;
        }
    }
}
