using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using Footlong;
using Footlong.Ballistics;
using Footlong.Content;
using UnityEngine;

namespace PortTest
{
    // -porttest-lostassign: the lost-assignment repairs #300-#302, checked without a scene (runs right after boot).
    //  1. McDrag (#300): for a boat-tailed spitzer shape, EvaluateDragCoefficient at Mach 0.8, 1.2, 2, 3:
    //     every component finite and >= 0, the total > 0, and the total equal to the sum of its five components
    //     (Nose + SkinFriction + BoatTail + BluntBase + RotatingBand, the method's own default case). Before #300 the
    //     BluntBase component and the total were +inf above Mach 1 (a .NET harness on the gate builds: after #300 the
    //     total is 0.432 at Mach 1.2, 0.305 at Mach 2, 0.226 at Mach 3 for this shape).
    //  2. TeleportArc.Subdivide (#301) on a fresh component (inactive GameObject, so no Awake/Start): a 4-point line
    //     returns 2*4-1 = 7 points without an exception, first and last points unchanged, odd points the edge
    //     midpoints. Before #301 the first call allocated Vector3[0] and threw IndexOutOfRangeException.
    //  3. ScannableSetDef.GetScannables (#302): scannables = [A, unresolvable (null ref id), B] yields exactly A, B and
    //     ends. Before #302 the iterator threw InvalidCastException on the first element (and never advanced).
    //  4. SerializableTypeUtility.ReadFromString (#313): WriteToString -> ReadFromString returns the same Type
    //     (string, List<int>, StatusEffectCollection); "" and malformed base64 give null. Before #313 it always threw
    //     NotSupportedException (a .NET harness on the gate builds shows the same before/after).
    // Oracle: physical / geometric facts and the methods' documented contracts (finite non-negative drag that sums to
    // its components; 2n-1 subdivision with fixed end points and edge midpoints; a filtered, terminating sequence), not
    // values computed by the code under test.
    // Logs "[PortTest] lostassign: PASS|FAIL <check> | <detail>" and "[PortTest] lostassign: N passed, M failed".
    public sealed class LostAssignProbe : MonoBehaviour
    {
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-lostassign") < 0) return;
            var go = new GameObject("PortTest.LostAssignProbe");
            DontDestroyOnLoad(go);
            go.AddComponent<LostAssignProbe>();
        }

        int passed, failed;

        void Check(string what, bool ok, object detail = null)
        {
            if (ok) passed++; else failed++;
            Debug.Log($"[PortTest] lostassign: {(ok ? "PASS" : "FAIL")} {what}" + (detail != null ? " | " + detail : ""));
        }

        static bool Finite(float f) => !float.IsNaN(f) && !float.IsInfinity(f);

        IEnumerator Start()
        {
            yield return null;
            try { Drag(); } catch (Exception e) { Check("McDrag", false, e.GetType().Name + ": " + e.Message); }
            try { Arc(); } catch (Exception e) { Check("TeleportArc.Subdivide", false, (e.InnerException ?? e).GetType().Name); }
            try { Scannables(); } catch (Exception e) { Check("ScannableSetDef.GetScannables", false, (e.InnerException ?? e).GetType().Name + ": " + (e.InnerException ?? e).Message); }
            // 4. SerializableTypeUtility.ReadFromString (#313): a Type written by WriteToString reads back as the same Type
            //    (PowerupCapsule's status-effect type goes through it); empty and malformed input give null.
            try
            {
                foreach (Type t in new[] { typeof(string), typeof(List<int>), typeof(StatusEffectCollection) })
                {
                    Type back = SerializableTypeUtility.ReadFromString(SerializableTypeUtility.WriteToString(t));
                    Check("SerializableTypeUtility round trip " + t.Name, back == t, back?.FullName ?? "null");
                }
                Check("SerializableTypeUtility empty -> null", SerializableTypeUtility.ReadFromString("") == null);
                Check("SerializableTypeUtility malformed -> null", SerializableTypeUtility.ReadFromString("@@@") == null);
            }
            catch (Exception e) { Check("SerializableTypeUtility", false, e.GetType().Name + ": " + e.Message); }
            Debug.Log($"[PortTest] lostassign: {passed} passed, {failed} failed");
        }

        void Drag()
        {
            var shape = new ProjectileShape
            {
                IsSpherical = false,
                ReferenceDiameter = 7.82f,
                TotalLength = 4.1f,
                NoseLength = 2.4f,
                MeplatDiameter = 0.1f,
                BoattailBaseDiameter = 0.78f,
                BoattailLength = 0.55f,
                RotatingBandDiameter = 1f,
                Headshape = 0.5f,
                BoundaryLayer = ProjectileShape.BoundaryLayerType.TurbulentTurbulent,
            };
            foreach (float mach in new[] { 0.8f, 1.2f, 2f, 3f })
            {
                float all = McDrag.EvaluateDragCoefficient(mach, shape);
                float nose = McDrag.EvaluateDragCoefficient(mach, shape, McDrag.DragCoefficientComponent.Nose);
                float skin = McDrag.EvaluateDragCoefficient(mach, shape, McDrag.DragCoefficientComponent.SkinFriction);
                float tail = McDrag.EvaluateDragCoefficient(mach, shape, McDrag.DragCoefficientComponent.BoatTail);
                float baseDrag = McDrag.EvaluateDragCoefficient(mach, shape, McDrag.DragCoefficientComponent.BluntBase);
                float band = McDrag.EvaluateDragCoefficient(mach, shape, McDrag.DragCoefficientComponent.RotatingBand);
                string d = $"M{mach}: all {all}, nose {nose}, skin {skin}, tail {tail}, base {baseDrag}, band {band}";
                Check($"Mach {mach}: base drag finite and >= 0", Finite(baseDrag) && baseDrag >= 0f, d);
                Check($"Mach {mach}: total drag > 0", Finite(all) && all > 0f, d);
                float sum = nose + skin + tail + baseDrag + band;
                Check($"Mach {mach}: total = sum of components", Finite(sum) && Mathf.Abs(all - sum) <= 1e-4f * Mathf.Max(1f, Mathf.Abs(sum)), d);
            }
        }

        void Arc()
        {
            var go = new GameObject("PortTest.TeleportArcProbe");
            go.SetActive(false);
            var arc = go.AddComponent<TeleportArc>();
            MethodInfo m = typeof(TeleportArc).GetMethod("Subdivide", Any);
            var line = new[] { new Vector3(0f, 0f, 0f), new Vector3(1f, 2f, 0f), new Vector3(3f, 2f, 1f), new Vector3(4f, 0f, 2f) };
            Vector3[] r = null;
            Exception ex = null;
            try { r = (Vector3[])m.Invoke(arc, new object[] { line }); }
            catch (Exception e) { ex = e.InnerException ?? e; }
            Check("TeleportArc.Subdivide: first call returns", ex == null, ex?.GetType().Name);
            if (r != null)
            {
                Check("TeleportArc.Subdivide: 2n - 1 points", r.Length == 7, r.Length);
                Check("TeleportArc.Subdivide: end points kept", r.Length == 7 && r[0] == line[0] && r[6] == line[3]);
                bool mids = r.Length == 7;
                for (int i = 0; mids && i < 3; i++) mids = (r[2 * i + 1] - (line[i] + line[i + 1]) * 0.5f).sqrMagnitude < 1e-10f;
                Check("TeleportArc.Subdivide: odd points are the edge midpoints", mids);
            }
            Destroy(go);
        }

        void Scannables()
        {
            var set = ScriptableObject.CreateInstance<ScannableSetDef>();
            var a = ScriptableObject.CreateInstance<ScannableDef>();
            var b = ScriptableObject.CreateInstance<ScannableDef>();
            ConstructorInfo ctor = typeof(ExternalReference<ScannableDef>).GetConstructor(BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public, null,
                new[] { typeof(string), typeof(string), typeof(string), typeof(ScannableDef) }, null);
            var refs = new[]
            {
                (ExternalReference<ScannableDef>)ctor.Invoke(new object[] { "porttest_a", null, null, a }),
                (ExternalReference<ScannableDef>)ctor.Invoke(new object[] { null, null, null, null }),
                (ExternalReference<ScannableDef>)ctor.Invoke(new object[] { "porttest_b", null, null, b }),
            };
            typeof(ScannableSetDef).GetField("scannables", Any).SetValue(set, refs);
            var got = new List<ScannableDef>();
            foreach (ScannableDef s in set.GetScannables())
            {
                got.Add(s);
                if (got.Count > 10) break;
            }
            Check("ScannableSetDef.GetScannables: yields A, B and ends", got.Count == 2 && got[0] == a && got[1] == b, got.Count + " items");
            Destroy(set); Destroy(a); Destroy(b);
        }
    }
}
