// ApiDiff <a.dll> <b.dll> [namespace-prefix] : types / fields / methods present in one and not the other (by signature)
// Compiler-generated nested types (<...>) are compared by count only.
using System;
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;

static class M
{
    static string Sig(MethodDefinition m) =>
        (m.IsStatic ? "static " : "") + m.ReturnType.FullName + " " + m.Name +
        (m.HasGenericParameters ? "<" + m.GenericParameters.Count + ">" : "") +
        "(" + string.Join(", ", m.Parameters.Select(p => p.ParameterType.FullName)) + ")";

    static HashSet<string> Surface(string path, string ns, out Dictionary<string, int> cg)
    {
        var m = ModuleDefinition.ReadModule(path);
        var s = new HashSet<string>();
        cg = new Dictionary<string, int>();
        foreach (var t in m.GetTypes())
        {
            if (ns != null && !t.FullName.StartsWith(ns)) continue;
            if (t.FullName.Contains("<"))
            {
                var outer = t.FullName.Substring(0, t.FullName.IndexOf('<'));
                cg[outer] = cg.TryGetValue(outer, out var c) ? c + 1 : 1;
                continue;
            }
            var tk = (t.IsInterface ? "interface " : t.IsValueType ? "struct " : "class ") + t.FullName +
                     (t.BaseType != null ? " : " + t.BaseType.FullName : "");
            s.Add(tk);
            foreach (var f in t.Fields.Where(f => !f.Name.Contains("<")))
                s.Add(t.FullName + " field " + (f.IsStatic ? "static " : "") + f.FieldType.FullName + " " + f.Name);
            foreach (var md in t.Methods.Where(x => !x.Name.Contains("<")))
                s.Add(t.FullName + " method " + Sig(md));
        }
        return s;
    }

    static void Main(string[] a)
    {
        string ns = a.Length > 2 ? a[2] : null;
        var A = Surface(a[0], ns, out var cgA);
        var B = Surface(a[1], ns, out var cgB);
        var onlyA = A.Except(B).OrderBy(x => x).ToList();
        var onlyB = B.Except(A).OrderBy(x => x).ToList();
        Console.WriteLine($"A {A.Count} entries, B {B.Count}, common {A.Intersect(B).Count()}");
        Console.WriteLine($"--- only in A ({onlyA.Count})"); foreach (var x in onlyA) Console.WriteLine("  " + x);
        Console.WriteLine($"--- only in B ({onlyB.Count})"); foreach (var x in onlyB) Console.WriteLine("  " + x);
        Console.WriteLine("--- compiler-generated nested type counts that differ");
        foreach (var k in cgA.Keys.Union(cgB.Keys).OrderBy(x => x))
        {
            cgA.TryGetValue(k, out var ca); cgB.TryGetValue(k, out var cb);
            if (ca != cb) Console.WriteLine($"  {k}: A {ca}, B {cb}");
        }
    }
}
