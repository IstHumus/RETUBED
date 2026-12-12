// Odin differential harness: the same serializer calls against the recovered Sirenix.Serialization and against the
// open-source reference build (rev ba19025), on .NET outside Unity (only paths that do not call into the engine).
// Prints, per case, the serialized bytes (hex for binary, text for JSON) and the value read back.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Sirenix.Serialization;

public static class Harness
{
    public class Node { public string Name; public Node Next; public int[] Data; }

    static string Hex(byte[] b) => b == null ? "null" : BitConverter.ToString(b).Replace("-", "");

    static void Case<T>(string name, T value, Func<T, string> show)
    {
        foreach (var fmt in new[] { DataFormat.Binary, DataFormat.JSON })
        {
            string line;
            try
            {
                byte[] bytes = SerializationUtility.SerializeValue(value, fmt);
                T back = SerializationUtility.DeserializeValue<T>(bytes, fmt);
                string enc = fmt == DataFormat.JSON ? Encoding.UTF8.GetString(bytes).Replace("\r", "").Replace("\n", " ") : Hex(bytes);
                line = $"{enc}  ->  {show(back)}";
            }
            catch (Exception e) { line = "THREW " + e.GetType().Name + ": " + e.Message; }
            Console.WriteLine($"{name} [{fmt}]: {line}");
        }
    }

    public static void Main()
    {
        Case("int", 12345, v => v.ToString());
        Case("string", "q\"uote \\ x", v => v ?? "null");
        Case("double", Math.E, v => v.ToString("R"));
        Case("decimal", 1.0000001m, v => v.ToString());
        Case("guid", new Guid("6f9619ff-8b86-d011-b42d-00cf4fc964ff"), v => v.ToString());
        Case("int[]", new[] { 1, -2, 3 }, v => v == null ? "null" : string.Join(",", v));
        Case("int[,]", new int[2, 2] { { 1, 2 }, { 3, 4 } }, v => v == null ? "null" : string.Join(",", v.Cast<int>()));
        Case("List<string>", new List<string> { "a", null, "c" }, v => v == null ? "null" : string.Join(",", v.Select(x => x ?? "~")));
        Case("Dictionary<string,int>", new Dictionary<string, int> { { "one", 1 }, { "two", 2 } }, v => v == null ? "null" : string.Join(",", v.Select(kv => kv.Key + "=" + kv.Value)));
        var a = new Node { Name = "a", Data = new[] { 7 } }; a.Next = new Node { Name = "b", Next = a };
        Case("graph", a, v => v == null ? "null" : $"{v.Name}->{v.Next?.Name}->{(ReferenceEquals(v.Next?.Next, v) ? "cycle" : "nocycle")} data {string.Join(",", v.Data ?? new int[0])}");
        Case("object(boxed float)", (object)3.5f, v => v == null ? "null" : v.GetType().Name + ":" + v);
        Case("Type", typeof(Dictionary<string, List<int>>), v => v == null ? "null" : v.FullName);
        Case("DateTime", new DateTime(2026, 12, 7, 13, 45, 30, DateTimeKind.Utc), v => v.ToString("o"));
    }
}
