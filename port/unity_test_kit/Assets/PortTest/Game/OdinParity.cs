using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using Sirenix.OdinInspector;
using Sirenix.Serialization;
using UnityEngine;

namespace PortTest
{
    // -porttest-odin: behavior checks of the Odin Serializer recovered from the game (port/REPAIRS.md #132-#139).
    //  1. Round trips (binary and JSON) of every kind of value the serializer has a formatter or serializer for:
    //     primitives (edge values), strings (8- and 16-bit packed), enums, nullables, arrays (primitive, reference,
    //     multi-dimensional), generic collections, dictionaries (incl. Unity struct keys), Unity structs, Type,
    //     DateTime / TimeSpan, object graphs with shared references and cycles, polymorphic members, Unity object
    //     references (external by index).
    //  2. The game's own Odin data: every loaded WorkOrderMatrix (Hub content). Its Matrix must be deserialized, every
    //     cell must be one of the asset's referenced Unity objects, and re-serializing it with the recovered writer
    //     must reproduce the asset's serialized bytes exactly (Odin's binary writer is deterministic: the bytes the
    //     game's editor wrote are the oracle for reader and writer together).
    // Logs "[PortTest] Odin parity: N passed, M failed" and "[PortTest] Odin WorkOrderMatrix: ..." lines.
    public sealed class OdinParity : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Install()
        {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-porttest-odin") < 0) return;
            var go = new GameObject("PortTest.OdinParity");
            DontDestroyOnLoad(go);
            go.AddComponent<OdinParity>();
        }

        int passed, failed;
        readonly StringBuilder failures = new StringBuilder();

        void Check(string what, bool ok, string detail = "")
        {
            if (ok) { passed++; return; }
            failed++;
            failures.AppendLine($"  FAIL {what} {detail}");
        }

        void Start()
        {
            var tests = new (string, Action)[]
            {
                ("primitives", Primitives), ("strings", Strings), ("enums + nullables", EnumsNullables),
                ("arrays", Arrays), ("collections", Collections), ("dictionaries", Dictionaries),
                ("unity structs", UnityStructs), ("misc .NET types", MiscTypes), ("object graphs", Graphs),
                ("polymorphism", Polymorphism), ("unity object references", UnityRefs), ("json", Json),
            };
            foreach (var (name, run) in tests)
            {
                int f0 = failed;
                try { run(); }
                catch (Exception e) { Check(name, false, "threw " + e.GetType().Name + ": " + e.Message + "\n" + e.StackTrace); }
                Debug.Log($"[PortTest] Odin parity: {name}: " + (failed == f0 ? "ok" : $"{failed - f0} failure(s)"));
            }
            Debug.Log($"[PortTest] Odin parity: {passed} passed, {failed} failed" + (failed > 0 ? "\n" + failures : ""));
            StartCoroutine(WorkOrderMatrices());
        }

        // ---- round trip helpers ----
        T RoundTrip<T>(T value, DataFormat format = DataFormat.Binary)
        {
            byte[] bytes = SerializationUtility.SerializeValue(value, format);
            return SerializationUtility.DeserializeValue<T>(bytes, format);
        }

        void Same<T>(string what, T value, DataFormat format = DataFormat.Binary)
        {
            T back = RoundTrip(value, format);
            Check(what + $" ({format})", EqualityComparer<T>.Default.Equals(value, back), $"wrote {Show(value)} read {Show(back)}");
        }

        static string Show(object o)
        {
            if (o == null) return "null";
            if (o is float f) return f.ToString("R") + (BitConverter.DoubleToInt64Bits(f) < 0 ? " (neg)" : "");
            if (o is double d) return d.ToString("R") + (BitConverter.DoubleToInt64Bits(d) < 0 ? " (neg)" : "");
            if (o is System.Collections.IEnumerable e && !(o is string)) return "[" + string.Join(",", e.Cast<object>().Select(Show)) + "]";
            return o.ToString();
        }

        void SeqSame<T>(string what, IEnumerable<T> a, IEnumerable<T> b)
        {
            Check(what, a == null ? b == null : (b != null && a.SequenceEqual(b)), $"wrote {Show(a)} read {Show(b)}");
        }

        // ---- tests ----
        void Primitives()
        {
            foreach (var v in new[] { 0, 1, -1, 127, 128, -129, 32767, 32768, int.MaxValue, int.MinValue }) Same("int " + v, v);
            foreach (var v in new[] { 0L, 255L, 65536L, long.MaxValue, long.MinValue, -1L, 4294967296L }) Same("long " + v, v);
            foreach (var v in new[] { 0UL, ulong.MaxValue, 9223372036854775808UL }) Same("ulong " + v, v);
            foreach (var v in new uint[] { 0, uint.MaxValue }) Same("uint " + v, v);
            foreach (var v in new short[] { short.MinValue, short.MaxValue }) Same("short " + v, v);
            foreach (var v in new ushort[] { 0, ushort.MaxValue }) Same("ushort " + v, v);
            foreach (var v in new byte[] { 0, 255 }) Same("byte " + v, v);
            foreach (var v in new sbyte[] { -128, 127 }) Same("sbyte " + v, v);
            foreach (var v in new[] { 0f, 1.5f, -2.25f, float.MaxValue, float.Epsilon, float.NegativeInfinity })
                Same("float " + v.ToString("R"), v);
            float nf = RoundTrip(float.NaN); Check("float NaN", float.IsNaN(nf));
            foreach (var v in new[] { 0d, Math.PI, -1e300, double.Epsilon, double.PositiveInfinity }) Same("double " + v.ToString("R"), v);
            foreach (var v in new[] { 0m, 1.5m, -79228162514264337593543950335m, 0.0000000000000000000000000001m, 123456.789m })
                Same("decimal " + v, v);
            Same("char a", 'a'); Same("char unicode", '€'); Same("bool true", true); Same("bool false", false);
            Same("guid", new Guid("6f9619ff-8b86-d011-b42d-00cf4fc964ff"));
        }

        void Strings()
        {
            Same("string ascii", "Hello, Odin");
            Same("string empty", "");
            Same<string>("string null", null);
            Same("string unicode", "æøå 中文 € \U0001F600");
            Same("string long", new string('x', 70000));
            Same("string latin1 (8-bit packed)", "café naïve");
        }

        public enum TestEnum : long { A = 0, B = 7, C = long.MinValue }
        [Flags] public enum TestFlags : byte { None = 0, X = 1, Y = 4, Z = 128 }

        void EnumsNullables()
        {
            Same("enum long", TestEnum.B); Same("enum long min", TestEnum.C); Same("flags", TestFlags.X | TestFlags.Z);
            Same<int?>("nullable int", 42); Same<int?>("nullable int null", null);
            Same<Vector3?>("nullable vector3", new Vector3(1, 2, 3));
        }

        void Arrays()
        {
            var ints = new[] { 1, -2, 3, int.MaxValue };
            SeqSame("int[]", ints, RoundTrip(ints));
            var bytes = Enumerable.Range(0, 300).Select(i => (byte)i).ToArray();
            SeqSame("byte[]", bytes, RoundTrip(bytes));
            var doubles = new[] { 1.5, -0.25, double.MaxValue };
            SeqSame("double[]", doubles, RoundTrip(doubles));
            var strs = new[] { "a", null, "ccc" };
            SeqSame("string[]", strs, RoundTrip(strs));
            var guids = new[] { Guid.NewGuid(), Guid.Empty };
            SeqSame("Guid[]", guids, RoundTrip(guids));
            var m = new int[3, 4];
            for (int i = 0; i < 3; i++) for (int j = 0; j < 4; j++) m[i, j] = i * 10 + j;
            var mb = RoundTrip(m);
            Check("int[,] ranks", mb != null && mb.GetLength(0) == 3 && mb.GetLength(1) == 4);
            Check("int[,] values", mb != null && m.Cast<int>().SequenceEqual(mb.Cast<int>()));
            var m3 = new string[2, 2, 2]; m3[1, 0, 1] = "x"; m3[0, 1, 0] = "y";
            var m3b = RoundTrip(m3);
            Check("string[,,]", m3b != null && m3b[1, 0, 1] == "x" && m3b[0, 1, 0] == "y" && m3b[0, 0, 0] == null);
            var jag = new int[][] { new[] { 1 }, null, new[] { 2, 3 } };
            var jagb = RoundTrip(jag);
            Check("int[][]", jagb != null && jagb.Length == 3 && jagb[1] == null && jagb[2].SequenceEqual(new[] { 2, 3 }));
        }

        void Collections()
        {
            var list = new List<string> { "a", "b", null };
            SeqSame("List<string>", list, RoundTrip(list));
            var hs = new HashSet<int> { 5, 1, 9 };
            var hsb = RoundTrip(hs); Check("HashSet<int>", hsb != null && hsb.SetEquals(hs));
            var q = new Queue<int>(new[] { 1, 2, 3 }); SeqSame("Queue<int>", q, RoundTrip(q));
            var st = new Stack<int>(new[] { 1, 2, 3 }); SeqSame("Stack<int>", st, RoundTrip(st));
            var ll = new LinkedList<int>(new[] { 4, 5 }); SeqSame("LinkedList<int>", ll, RoundTrip(ll));
            var kv = new KeyValuePair<string, int>("k", 3); Same("KeyValuePair", kv);
            var al = new System.Collections.ArrayList { 1, "two", 3.0 };
            var alb = RoundTrip(al);
            Check("ArrayList", alb != null && alb.Count == 3 && (int)alb[0] == 1 && (string)alb[1] == "two" && (double)alb[2] == 3.0);
        }

        void Dictionaries()
        {
            var d = new Dictionary<string, int> { { "one", 1 }, { "two", 2 } };
            var db = RoundTrip(d);
            Check("Dictionary<string,int>", db != null && db.Count == 2 && db["one"] == 1 && db["two"] == 2);
            var d2 = new Dictionary<int, List<string>> { { 1, new List<string> { "x" } }, { -5, null } };
            var d2b = RoundTrip(d2);
            Check("Dictionary<int,List<string>>", d2b != null && d2b[1][0] == "x" && d2b.ContainsKey(-5) && d2b[-5] == null);
            var d3 = new Dictionary<Vector3, string> { { new Vector3(1.5f, -2, 3), "p" } };
            var d3b = RoundTrip(d3);
            Check("Dictionary<Vector3,string>", d3b != null && d3b.Count == 1 && d3b[new Vector3(1.5f, -2, 3)] == "p");
            var d4 = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase) { { "Key", 1 } };
            var d4b = RoundTrip(d4);
            Check("Dictionary comparer kept", d4b != null && d4b.ContainsKey("KEY"));
            var sd = new SortedDictionary<int, string> { { 2, "b" }, { 1, "a" } };
            var sdb = RoundTrip(sd);
            Check("SortedDictionary", sdb != null && sdb.Keys.SequenceEqual(new[] { 1, 2 }) && sdb[2] == "b");
        }

        void UnityStructs()
        {
            Same("Vector2", new Vector2(1, -2)); Same("Vector3", new Vector3(1, 2, 3)); Same("Vector4", new Vector4(1, 2, 3, 4));
            Same("Vector2Int", new Vector2Int(3, -4)); Same("Vector3Int", new Vector3Int(1, 2, 3));
            Same("Quaternion", new Quaternion(0.1f, 0.2f, 0.3f, 0.9f)); Same("Color", new Color(0.1f, 0.2f, 0.3f, 0.4f));
            Same("Color32", new Color32(1, 2, 3, 4)); Same("Rect", new Rect(1, 2, 3, 4));
            Same("Bounds", new Bounds(new Vector3(1, 2, 3), new Vector3(4, 5, 6))); Same("LayerMask", (LayerMask)0x55);
            var curve = new AnimationCurve(new Keyframe(0, 0, 1, 2), new Keyframe(1, 5, -1, 0)) { preWrapMode = WrapMode.PingPong };
            var cb = RoundTrip(curve);
            Check("AnimationCurve", cb != null && cb.keys.Length == 2 && cb.keys[1].value == 5 && cb.keys[0].outTangent == 2 && cb.preWrapMode == WrapMode.PingPong);
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.red, 0), new GradientColorKey(Color.blue, 1) }, new[] { new GradientAlphaKey(1, 0), new GradientAlphaKey(0.5f, 1) });
            var gb = RoundTrip(g);
            Check("Gradient", gb != null && gb.colorKeys.Length == 2 && gb.colorKeys[1].color == Color.blue && gb.alphaKeys[1].alpha == 0.5f);
        }

        void MiscTypes()
        {
            Same("Type", typeof(Dictionary<string, List<int>>));
            Same("DateTime", new DateTime(2026, 12, 7, 13, 45, 30, DateTimeKind.Utc));
            Same("TimeSpan", TimeSpan.FromMilliseconds(123456789));
            Same("DateTimeOffset", new DateTimeOffset(2026, 1, 2, 3, 4, 5, TimeSpan.FromHours(2)));
            Same("Version", new Version(1, 2, 3, 4));
        }

        public class Node { public string Name; public Node Next; public List<Node> Children = new List<Node>(); public int[] Data; }
        public struct Pair { public int A; public string B; public Node Ref; }

        void Graphs()
        {
            var a = new Node { Name = "a", Data = new[] { 1, 2 } };
            var b = new Node { Name = "b", Next = a };
            a.Next = b;                       // cycle
            a.Children.Add(b); a.Children.Add(b);   // shared reference
            var ab = RoundTrip(a);
            Check("graph values", ab != null && ab.Name == "a" && ab.Next.Name == "b" && ab.Data.SequenceEqual(new[] { 1, 2 }));
            Check("graph cycle", ab != null && ReferenceEquals(ab.Next.Next, ab));
            Check("graph shared refs", ab != null && ReferenceEquals(ab.Children[0], ab.Children[1]) && ReferenceEquals(ab.Children[0], ab.Next));
            var p = new Pair { A = 5, B = "s", Ref = b };
            var pb = RoundTrip(p);
            Check("struct with ref", pb.A == 5 && pb.B == "s" && pb.Ref != null && pb.Ref.Name == "b" && pb.Ref.Next.Next == pb.Ref);
        }

        public class Base { public int X; }
        public class Derived : Base { public string Y; }
        public class Holder { public object Anything; public Base Poly; public Base[] Many; }

        void Polymorphism()
        {
            var h = new Holder { Anything = 3.5f, Poly = new Derived { X = 1, Y = "d" }, Many = new Base[] { new Base { X = 2 }, new Derived { X = 3, Y = "e" } } };
            var hb = RoundTrip(h);
            Check("boxed primitive in object", hb != null && hb.Anything is float f && f == 3.5f);
            Check("derived in base field", hb != null && hb.Poly is Derived d && d.X == 1 && d.Y == "d");
            Check("polymorphic array", hb != null && hb.Many.Length == 2 && hb.Many[0].GetType() == typeof(Base) && hb.Many[1] is Derived d2 && d2.Y == "e");
        }

        public class WithUnityRefs { public ScriptableObject One; public ScriptableObject[,] Grid; }

        void UnityRefs()
        {
            var so1 = ScriptableObject.CreateInstance<ScriptableObject>(); so1.name = "so1";
            var so2 = ScriptableObject.CreateInstance<ScriptableObject>(); so2.name = "so2";
            var w = new WithUnityRefs { One = so1, Grid = new ScriptableObject[2, 3] };
            w.Grid[0, 1] = so2; w.Grid[1, 2] = so1;
            byte[] bytes = SerializationUtility.SerializeValue(w, DataFormat.Binary, out List<UnityEngine.Object> refs);
            Check("external refs collected", refs != null && refs.Count == 2 && refs.Contains(so1) && refs.Contains(so2), Show(refs));
            var wb = SerializationUtility.DeserializeValue<WithUnityRefs>(bytes, DataFormat.Binary, refs);
            Check("external refs resolved", wb != null && wb.One == so1 && wb.Grid[0, 1] == so2 && wb.Grid[1, 2] == so1 && wb.Grid[0, 0] == null);
            Destroy(so1); Destroy(so2);
        }

        public class JsonPrims { public int I; public string S; public double D; public decimal M; public Guid G; public float F; public long L; }

        void Json()
        {
            // primitives inside an object: a primitive at the JSON root reads back as default in Odin itself (the same
            // in the open-source reference ba19025 - _analysis/tools/odin_diff), so the root-primitive case is no oracle
            var p = new JsonPrims { I = 12345, S = "q\"uote \\ æ", D = Math.E, M = 1.0000001m, G = new Guid("6f9619ff-8b86-d011-b42d-00cf4fc964ff"), F = -0.5f, L = long.MinValue };
            var pb = RoundTrip(p, DataFormat.JSON);
            Check("json primitives in an object", pb != null && pb.I == p.I && pb.S == p.S && pb.D == p.D && pb.M == p.M && pb.G == p.G && pb.F == p.F && pb.L == p.L,
                  pb == null ? "null" : $"{pb.I} {pb.S} {pb.D:R} {pb.M} {pb.G} {pb.F} {pb.L}");
            Same("json vector3", new Vector3(1.25f, -3, 0.1f), DataFormat.JSON);
            var d = new Dictionary<string, List<int>> { { "a", new List<int> { 1, 2 } } };
            var db = RoundTrip(d, DataFormat.JSON);
            Check("json dictionary", db != null && db["a"].SequenceEqual(new[] { 1, 2 }));
            var a = new Node { Name = "a" }; a.Next = a;
            var ab = RoundTrip(a, DataFormat.JSON);
            Check("json cycle", ab != null && ReferenceEquals(ab.Next, ab));
            byte[] json = SerializationUtility.SerializeValue(new Vector2(1, 2), DataFormat.JSON);
            string text = Encoding.UTF8.GetString(json);
            // Odin's Vector2 formatter writes its two floats unnamed, after the type entry
            Check("json text", text.Contains("\"$type\": \"0|UnityEngine.Vector2, UnityEngine.CoreModule\"") && text.Contains("1,") && text.Contains("2"), text);
        }

        // ---- the game's own Odin data ----
        System.Collections.IEnumerator WorkOrderMatrices()
        {
            var dataField = typeof(SerializedScriptableObject).GetField("serializationData", BindingFlags.Instance | BindingFlags.NonPublic);
            float until = Time.realtimeSinceStartup + 240f;
            Footlong.WorkOrderMatrix[] found = null;
            while (Time.realtimeSinceStartup < until)
            {
                found = Resources.FindObjectsOfTypeAll<Footlong.WorkOrderMatrix>();
                if (found.Length > 0) break;
                yield return new WaitForSecondsRealtime(2f);
            }
            if (found == null || found.Length == 0)
            {
                Debug.Log("[PortTest] Odin WorkOrderMatrix: none loaded (run in the Hub content)");
                yield break;
            }
            int ok = 0, bad = 0;
            foreach (var wom in found)
            {
                var data = (SerializationData)dataField.GetValue(wom);
                var m = wom.Matrix;
                int cells = m == null ? 0 : m.Length, filled = 0, foreign = 0;
                var refs = data.ReferencedUnityObjects ?? new List<UnityEngine.Object>();
                if (m != null)
                    foreach (var c in m)
                    {
                        if (c == null) continue;
                        filled++;
                        if (!refs.Contains(c)) foreign++;
                    }
                string dims = m == null ? "null" : $"{m.GetLength(0)}x{m.GetLength(1)}";
                Debug.Log($"[PortTest] Odin WorkOrderMatrix '{wom.name}': format {data.SerializedFormat}, {data.SerializedBytes?.Length ?? 0} bytes, " +
                          $"{refs.Count} referenced objects, {data.SerializationNodes?.Count ?? 0} nodes; Matrix {dims}, {filled}/{cells} cells set, " +
                          $"{foreign} not from the asset's references; Rows {wom.Rows} Columns {wom.Columns}; headers [{string.Join("|", wom.ColumnHeaders ?? new string[0])}]");
                if (m != null && filled > 0)
                {
                    var sample = new List<string>();
                    for (int r = 0; r < m.GetLength(0) && sample.Count < 6; r++)
                        for (int c = 0; c < m.GetLength(1) && sample.Count < 6; c++)
                            if (m[r, c] != null) sample.Add($"[{r},{c}]={m[r, c].name}");
                    Debug.Log("[PortTest] Odin WorkOrderMatrix sample: " + string.Join(" ", sample));
                }
                // re-serialize with the recovered writer: must reproduce the asset's bytes and reference list exactly
                bool same = false; string why = "";
                if (data.SerializedBytes != null && data.SerializedBytes.Length > 0)
                {
                    byte[] bytes = null; List<UnityEngine.Object> outRefs = null;
                    try
                    {
                        UnitySerializationUtility.SerializeUnityObject(wom, ref bytes, ref outRefs, data.SerializedFormat, false, null);
                        same = bytes != null && bytes.SequenceEqual(data.SerializedBytes) && outRefs != null && outRefs.SequenceEqual(refs);
                        if (!same)
                        {
                            int first = -1;
                            if (bytes != null) for (int i = 0; i < Math.Min(bytes.Length, data.SerializedBytes.Length); i++) if (bytes[i] != data.SerializedBytes[i]) { first = i; break; }
                            why = $"rewrote {bytes?.Length ?? 0} bytes (asset {data.SerializedBytes.Length}), first difference at {first}, refs {outRefs?.Count ?? 0} vs {refs.Count}";
                        }
                    }
                    catch (Exception e) { why = "threw " + e.GetType().Name + ": " + e.Message; }
                }
                else why = "no binary data (format " + data.SerializedFormat + ")";
                Debug.Log($"[PortTest] Odin WorkOrderMatrix '{wom.name}': re-serialized bytes " + (same ? "IDENTICAL to the asset" : "DIFFER: " + why));
                bool good = m != null && filled > 0 && foreign == 0 && same;
                if (good) ok++; else bad++;
            }
            Debug.Log($"[PortTest] Odin WorkOrderMatrix: {ok} ok, {bad} bad");
        }
    }
}
