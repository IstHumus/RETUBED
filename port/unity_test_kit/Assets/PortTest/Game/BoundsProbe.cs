using System;
using System.Collections;
using System.Collections.Generic;
using Footlong;
using UnityEngine;

namespace PortTest
{
    // -porttest-bounds (desktop): checks ColliderBoundsCache (repairs #509 / #551) against the engine. For every
    // Rigidbody in the scene whose non-trigger colliders are all active and enabled (up to 400), the cache's WorldBounds
    // (the world box around its LocalBounds) must contain the union of the engine's Collider.bounds (1 cm slack) and
    // must not be more than twice its size (+5 cm) on any axis; an object-space box turned in the world is larger than
    // the shape's world box, never smaller. Also logs how far the LocalBounds center is from the colliders' center in
    // world space (the quantity IStorage.CheckForHoveringOverStorage places its slot test box with).
    // Logs "[PortTest] bounds: N passed, M failed (...)".
    public sealed class BoundsProbe : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-bounds") < 0) return;
            var go = new GameObject("PortTest.BoundsProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<BoundsProbe>();
        }

        static void Log(string s) => Debug.Log("[PortTest] bounds: " + s);

        IEnumerator Start()
        {
            float w0 = Time.realtimeSinceStartup;
            while (Singleton<Player>.I == null || FLSceneManager.IsLoadingNewScene || FLSceneManager._loadingScreen != null)
            {
                if (Time.realtimeSinceStartup - w0 > 300f) { Log("no Player after 300 s - giving up"); yield break; }
                yield return null;
            }
            float t0 = Time.realtimeSinceStartup;
            while (Time.realtimeSinceStartup - t0 < 5f) yield return null;

            int passed = 0, failed = 0, skipped = 0;
            float worstCenter = 0f;
            var bad = new List<string>();
            var kinds = new Dictionary<string, int>();
            foreach (var rb in FindObjectsByType<Rigidbody>(FindObjectsSortMode.None))
            {
                if (passed + failed >= 400) break;
                var cols = rb.GetComponentsInChildren<Collider>(true);
                bool usable = false, clean = true;
                Bounds union = default;
                string kind = "";
                foreach (var c in cols)
                {
                    if (c.isTrigger) continue;
                    if (!c.enabled || !c.gameObject.activeInHierarchy) { clean = false; break; }
                    if (c is MeshCollider mc && mc.sharedMesh == null) { clean = false; break; }
                    if (!usable) { union = c.bounds; usable = true; } else union.Encapsulate(c.bounds);
                    string k = c.GetType().Name.Replace("Collider", "");
                    if (kind.IndexOf(k, StringComparison.Ordinal) < 0) kind += (kind.Length > 0 ? "+" : "") + k;
                }
                if (!usable || !clean || union.size.sqrMagnitude < 1e-8f) { skipped++; continue; }
                ColliderBoundsCache cache;
                try { cache = ColliderBoundsCache.GetOrAdd(rb.gameObject); cache.Rebuild(); }
                catch (Exception ex) { failed++; if (bad.Count < 12) bad.Add($"{rb.name}: {ex.GetType().Name} {ex.Message}"); continue; }
                Bounds w = cache.WorldBounds;
                Vector3 centerWorld = rb.transform.TransformPoint(cache.LocalBounds.center);
                float centerOff = (centerWorld - union.center).magnitude;
                bool contains = true, tight = true;
                for (int a = 0; a < 3; a++)
                {
                    if (w.min[a] > union.min[a] + 0.01f || w.max[a] < union.max[a] - 0.01f) contains = false;
                    if (w.size[a] > 2f * union.size[a] + 0.05f) tight = false;
                }
                // the center of the object-space box is within half the union's diagonal of the union's center
                bool centered = centerOff <= 0.5f * union.size.magnitude + 0.01f;
                kinds.TryGetValue(kind, out int n);
                kinds[kind] = n + 1;
                if (contains && tight && centered) { passed++; worstCenter = Mathf.Max(worstCenter, centerOff); }
                else
                {
                    failed++;
                    if (bad.Count < 12)
                        bad.Add($"{rb.name} [{kind}] at {rb.position:F2}: contains {contains}, tight {tight}, center off {centerOff:0.000} m; engine {union.center:F3} size {union.size:F3}; cache world {w.center:F3} size {w.size:F3}; local center {cache.LocalBounds.center:F3} extents {cache.LocalBounds.extents:F3}");
                }
            }
            foreach (var b in bad) Log("FAIL " + b);
            var ks = new List<string>();
            foreach (var kv in kinds) ks.Add($"{kv.Key} {kv.Value}");
            Log($"{passed} passed, {failed} failed ({skipped} skipped: inactive / disabled / no colliders); collider kinds: {string.Join(", ", ks)}; largest center offset among passes {worstCenter:0.000} m");
        }
    }
}
