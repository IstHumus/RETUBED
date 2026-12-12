// MemberRefs <target-assembly-prefix> <dll>... : every member/type of the target assemblies the given assemblies use
// (from method bodies, field/param/base types and custom attributes), with the using assembly
using System;
using System.Collections.Generic;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;

static class M
{
    static void Main(string[] a)
    {
        string prefix = a[0];
        var seen = new SortedDictionary<string, SortedSet<string>>();
        Action<string, string> add = (k, user) => { if (!seen.TryGetValue(k, out var s)) seen[k] = s = new SortedSet<string>(); s.Add(user); };
        Func<IMetadataScope, bool> isTarget = s => s != null && s.Name.StartsWith(prefix);
        foreach (var p in a.Skip(1))
        {
            ModuleDefinition m;
            try { m = ModuleDefinition.ReadModule(p); } catch { continue; }
            string user = m.Assembly.Name.Name;
            foreach (var mr in m.GetMemberReferences())
                if (isTarget(mr.DeclaringType.Scope)) add("member " + mr.DeclaringType.FullName + "::" + mr.Name, user);
            foreach (var tr in m.GetTypeReferences())
                if (isTarget(tr.Scope)) add("type   " + tr.FullName, user);
            foreach (var t in m.GetTypes())
            {
                foreach (var ca in t.CustomAttributes.Concat(t.Fields.SelectMany(f => f.CustomAttributes))
                                                     .Concat(t.Methods.SelectMany(x => x.CustomAttributes))
                                                     .Concat(t.Properties.SelectMany(x => x.CustomAttributes)))
                    if (isTarget(ca.AttributeType.Scope)) add("attr   " + ca.AttributeType.FullName, user);
            }
        }
        foreach (var kv in seen) Console.WriteLine(kv.Key + "    <- " + string.Join(",", kv.Value));
    }
}
