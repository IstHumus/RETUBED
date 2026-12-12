// CallClosure <out.tsv> <dll>... -- root ... : methods reachable (IL call graph) from roots, inside the given assemblies.
// A root is Type::Method (all overloads) or "type:Type" (all its methods) or "attr:RuntimeInitializeOnLoadMethod".
// Edges: call / callvirt / newobj / ldftn / ldvirtftn targets (generic instances -> their definitions), the static
// constructor of every type a reached method touches, and for a virtual/interface target every override /
// implementation in the given assemblies (over-approximation). Output: one line per reached method: asm, type, method,
// token, IL size, a depth (BFS distance from a root).
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class M
{
    static string Key(MethodDefinition m) => m.DeclaringType.FullName + "::" + m.Name + "(" + string.Join(",", m.Parameters.Select(p => p.ParameterType.FullName)) + ")";

    static void Main(string[] a)
    {
        int sep = Array.IndexOf(a, "--");
        var dlls = a.Skip(1).Take(sep - 1).ToList();
        var roots = a.Skip(sep + 1).ToList();
        var res = new DefaultAssemblyResolver();
        foreach (var d in dlls) res.AddSearchDirectory(Path.GetDirectoryName(Path.GetFullPath(d)));
        var mods = dlls.Select(d => ModuleDefinition.ReadModule(d, new ReaderParameters { AssemblyResolver = res })).ToList();
        var names = new HashSet<string>(mods.Select(m => m.Assembly.Name.Name));
        var all = mods.SelectMany(m => m.GetTypes()).SelectMany(t => t.Methods).ToList();
        // overrides: base method key -> implementing methods
        var impls = new Dictionary<string, List<MethodDefinition>>();
        Action<MethodDefinition, MethodDefinition> addImpl = (b, i) => { var k = Key(b); if (!impls.TryGetValue(k, out var l)) impls[k] = l = new List<MethodDefinition>(); l.Add(i); };
        foreach (var md in all)
        {
            if (!md.IsVirtual) continue;
            foreach (var o in md.Overrides) { var r = Safe(() => o.Resolve()); if (r != null) addImpl(r, md); }
            // implicit overrides / interface implementations: walk base types and interfaces by name + signature
            for (var t = Safe(() => md.DeclaringType.BaseType?.Resolve()); t != null; t = Safe(() => t.BaseType?.Resolve()))
                foreach (var bm in t.Methods.Where(x => x.IsVirtual && x.Name == md.Name && x.Parameters.Count == md.Parameters.Count)) addImpl(bm, md);
            foreach (var it in AllInterfaces(md.DeclaringType))
                foreach (var im in it.Methods.Where(x => (x.Name == md.Name || md.Name.EndsWith("." + x.Name)) && x.Parameters.Count == md.Parameters.Count)) addImpl(im, md);
        }
        var depth = new Dictionary<MethodDefinition, int>();
        var q = new Queue<MethodDefinition>();
        Action<MethodDefinition, int> reach = (m, d) => { if (m == null || depth.ContainsKey(m)) return; if (!names.Contains(m.Module.Assembly.Name.Name)) return; depth[m] = d; q.Enqueue(m); };
        var touchedTypes = new HashSet<TypeDefinition>();
        foreach (var r in roots)
        {
            if (r.StartsWith("attr:"))
            { foreach (var md in all.Where(x => x.CustomAttributes.Any(c => c.AttributeType.Name.StartsWith(r.Substring(5))))) reach(md, 0); continue; }
            if (r.StartsWith("type:"))
            { foreach (var md in all.Where(x => x.DeclaringType.FullName == r.Substring(5))) reach(md, 0); continue; }
            var parts = r.Split(new[] { "::" }, StringSplitOptions.None);
            foreach (var md in all.Where(x => x.DeclaringType.FullName == parts[0] && (x.Name == parts[1] || x.Name.EndsWith("." + parts[1])))) reach(md, 0);
        }
        while (q.Count > 0)
        {
            var m = q.Dequeue(); int d = depth[m];
            Touch(m.DeclaringType, touchedTypes, reach, d);
            if (!m.HasBody) continue;
            foreach (var ins in m.Body.Instructions)
            {
                if (ins.Operand is MethodReference mr)
                {
                    var t = Safe(() => mr.Resolve());
                    if (t == null) continue;
                    reach(t, d + 1);
                    Touch(t.DeclaringType, touchedTypes, reach, d + 1);
                    if ((ins.OpCode.Code == Code.Callvirt || ins.OpCode.Code == Code.Ldvirtftn || t.IsAbstract || t.IsVirtual) && impls.TryGetValue(Key(t), out var l))
                        foreach (var i in l) reach(i, d + 1);
                }
                else if (ins.Operand is FieldReference fr) { var ft = Safe(() => fr.DeclaringType.Resolve()); if (ft != null) Touch(ft, touchedTypes, reach, d + 1); }
                else if (ins.Operand is TypeReference tr) { var tt = Safe(() => tr.Resolve()); if (tt != null) Touch(tt, touchedTypes, reach, d + 1); }
            }
        }
        using (var w = new StreamWriter(a[0]))
            foreach (var kv in depth.OrderBy(x => x.Value).ThenBy(x => x.Key.DeclaringType.FullName))
                w.WriteLine($"{kv.Key.Module.Assembly.Name.Name}\t{kv.Key.DeclaringType.FullName}\t{kv.Key.Name}\t0x{kv.Key.MetadataToken.ToUInt32():X8}\t{(kv.Key.HasBody ? kv.Key.Body.CodeSize : 0)}\t{kv.Value}");
        Console.WriteLine($"{depth.Count} methods reached from {roots.Count} roots");
    }

    static void Touch(TypeDefinition t, HashSet<TypeDefinition> seen, Action<MethodDefinition, int> reach, int d)
    {
        for (; t != null; t = Safe(() => t.BaseType?.Resolve()))
        {
            if (!seen.Add(t)) return;
            foreach (var c in t.Methods.Where(x => x.IsConstructor && x.IsStatic)) reach(c, d);
            if (t.IsNested) Touch(t.DeclaringType, seen, reach, d);
        }
    }

    static IEnumerable<TypeDefinition> AllInterfaces(TypeDefinition t)
    {
        for (; t != null; t = Safe(() => t.BaseType?.Resolve()))
            foreach (var i in t.Interfaces) { var r = Safe(() => i.InterfaceType.Resolve()); if (r != null) yield return r; }
    }

    static T Safe<T>(Func<T> f) where T : class { try { return f(); } catch { return null; } }
}
