using System;
using System.Reflection;
using System.Runtime.InteropServices;
using Unity.Collections;
using UnityEngine;

namespace PortTest
{
    // -porttest-comparers: the game's hit comparer agrees with itself in this player (port/REPAIRS.md #561).
    //
    // Footlong.Ballistics.RaycastHitComparer orders a projectile's hits of one step by their distance from the
    // projectile; ResolveHitsJob sorts with it whenever a step has two or more hits. Before #561 the comparer compared
    // a stored float with an unstored one: on the PC player's Mono a hit compared with itself was "not equal" in about
    // one case of five, and Unity.Collections' check of the comparer (on in this player) then threw
    // "Comparison function is incorrect" out of the job for every such step.
    //   reflexive       Compare(a, a) == 0 for 20,000 random hits and reference points
    //   antisymmetric   Compare(a, b) and Compare(b, a) have opposite signs for 20,000 random pairs
    //   sort            Unity.Collections' NativeSortExtension.Sort(T*, int, comparer), the overload the job calls, on
    //                   2,000 arrays of 2 to 8 random hits: no exception, and the result is nearest first
    // The reflexive check is the one that shows the defect (4362 of 20000 with the unrepaired comparer, 2026-12-12).
    // The sort check passes either way when called from here (through reflection the comparer's arguments are
    // rounded on the way in); it is kept as a check of the ordering.
    // No scene is needed: it runs once at start-up. Logs "[PortTest] comparers: PASS|FAIL <check> | <detail>" and
    // "[PortTest] comparers: N passed, M failed".
    public static class ComparerProbe
    {
        const int Cases = 20000, Arrays = 2000;

        static void Log(string s) => Debug.Log("[PortTest] comparers: " + s);

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Run()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-comparers") < 0) return;
            int passed = 0, failed = 0;
            void Check(string what, bool ok, string detail)
            {
                if (ok) passed++; else failed++;
                Log((ok ? "PASS " : "FAIL ") + what + " | " + detail);
            }
            try
            {
                var type = Type.GetType("Footlong.Ballistics.RaycastHitComparer, Footlong.Ballistics", true);
                var compare = type.GetMethod("Compare", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                var reference = type.GetField("Reference", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                var rnd = new System.Random(561);
                Vector3 Point() => new Vector3((float)(rnd.NextDouble() * 400 - 200), (float)(rnd.NextDouble() * 40 - 5), (float)(rnd.NextDouble() * 400 - 200));
                object Comparer(Vector3 from)
                {
                    object c = Activator.CreateInstance(type);
                    reference.SetValue(c, Convert(from, reference.FieldType));
                    return c;
                }

                int bad = 0; string first = null;
                for (int i = 0; i < Cases; i++)
                {
                    var from = Point();
                    var hit = new RaycastHit { point = Point() };
                    int r = (int)compare.Invoke(Comparer(from), new object[] { hit, hit });
                    if (r != 0) { bad++; if (first == null) first = $"from {from:F4} hit {hit.point:F4} -> {r}"; }
                }
                Check("reflexive", bad == 0, bad == 0 ? $"{Cases} hits equal to themselves" : $"{bad} of {Cases} not equal to themselves; first: {first}");

                bad = 0; first = null;
                for (int i = 0; i < Cases; i++)
                {
                    var c = Comparer(Point());
                    var a = new RaycastHit { point = Point() };
                    var b = new RaycastHit { point = Point() };
                    int ab = Math.Sign((int)compare.Invoke(c, new object[] { a, b })), ba = Math.Sign((int)compare.Invoke(c, new object[] { b, a }));
                    if (ab != -ba) { bad++; if (first == null) first = $"{a.point:F4} / {b.point:F4}: {ab} and {ba}"; }
                }
                Check("antisymmetric", bad == 0, bad == 0 ? $"{Cases} pairs" : $"{bad} of {Cases} pairs; first: {first}");

                // the sort the job calls: NativeSortExtension.Sort<T, U>(T* array, int length, U comp), the overload that
                // checks the comparer first. The hits are laid out in unmanaged memory and the address is handed over as
                // an IntPtr (reflection takes one for a pointer parameter), so this assembly needs no unsafe code.
                MethodInfo sort = null;
                foreach (var m in typeof(NativeSortExtension).GetMethods(BindingFlags.Public | BindingFlags.Static))
                {
                    if (m.Name != "Sort" || !m.IsGenericMethodDefinition || m.GetGenericArguments().Length != 2) continue;
                    var ps = m.GetParameters();
                    if (ps.Length == 3 && ps[0].ParameterType.IsPointer && ps[1].ParameterType == typeof(int)) { sort = m; break; }
                }
                if (sort == null) Check("sort", false, "NativeSortExtension.Sort(T*, int, U) not found");
                else
                {
                    sort = sort.MakeGenericMethod(typeof(RaycastHit), type);
                    int size = Marshal.SizeOf(typeof(RaycastHit));
                    int threw = 0, unsorted = 0; first = null;
                    for (int i = 0; i < Arrays; i++)
                    {
                        var from = Point();
                        int n = 2 + rnd.Next(7);
                        IntPtr buffer = Marshal.AllocHGlobal(size * n);
                        try
                        {
                            for (int k = 0; k < n; k++)   // close together, as in one step
                                Marshal.StructureToPtr(new RaycastHit { point = from + (Point() - from) * 0.02f }, IntPtr.Add(buffer, k * size), false);
                            try { sort.Invoke(null, new object[] { buffer, n, Comparer(from) }); }
                            catch (TargetInvocationException e)
                            {
                                threw++;
                                if (first == null) first = (e.InnerException ?? e).GetType().Name + ": " + (e.InnerException ?? e).Message;
                                continue;
                            }
                            // nearest first; distances that are equal as floats may come in either order
                            float near = -1f;
                            for (int k = 0; k < n; k++)
                            {
                                var hit = (RaycastHit)Marshal.PtrToStructure(IntPtr.Add(buffer, k * size), typeof(RaycastHit));
                                float d = (hit.point - from).sqrMagnitude;
                                if (d < near * (1f - 1e-5f)) { unsorted++; break; }
                                near = d;
                            }
                        }
                        finally { Marshal.FreeHGlobal(buffer); }
                    }
                    Check("sort", threw == 0 && unsorted == 0, threw == 0 && unsorted == 0 ? $"{Arrays} arrays sorted nearest first, no exception"
                        : $"{threw} of {Arrays} threw, {unsorted} not in order; first: {first}");
                }
            }
            catch (Exception e)
            {
                failed++;
                Log("FAIL probe | " + e.GetType().Name + ": " + e.Message);
            }
            Log($"{passed} passed, {failed} failed");
        }

        // Vector3 -> the comparer's own vector type (Unity.Mathematics.float3; the kit has no reference to that assembly)
        static object Convert(Vector3 v, Type to)
        {
            if (to == typeof(Vector3)) return v;
            return Activator.CreateInstance(to, v.x, v.y, v.z);
        }
    }
}
