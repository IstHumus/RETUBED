// GATE-ONLY: add the corlib types Roslyn probes for (stripped out of Rewind's rebuilt mscorlib) to a COPY of it.
// usage: dotnet PatchCorlib.dll <in mscorlib.dll> <out mscorlib.dll>
using System;
using System.Linq;
using Mono.Cecil;

static class P
{
    static void Main(string[] a)
    {
        var m = ModuleDefinition.ReadModule(a[0], new ReaderParameters { ReadingMode = ReadingMode.Immediate });
        var obj = m.TypeSystem.Object; var str = m.TypeSystem.String;
        var t = m.GetType("System.Runtime.CompilerServices.RuntimeFeature");
        if (t == null)
        {
            t = new TypeDefinition("System.Runtime.CompilerServices", "RuntimeFeature",
                TypeAttributes.Public | TypeAttributes.Abstract | TypeAttributes.Sealed | TypeAttributes.Class, obj);
            m.Types.Add(t);
            Console.WriteLine("added type RuntimeFeature");
        }
        Console.WriteLine("existing fields: " + string.Join(",", t.Fields.Select(f => f.Name)));
        t.IsPublic = true;
        foreach (var name in new[] { "PortablePdb", "DefaultImplementationsOfInterfaces" }) // Unity 6 Mono: no covariant returns, no static virtuals
        {
            if (t.Fields.Any(f => f.Name == name)) continue;
            var f = new FieldDefinition(name, FieldAttributes.Public | FieldAttributes.Static | FieldAttributes.Literal | FieldAttributes.HasDefault, str);
            f.Constant = name; t.Fields.Add(f);
            Console.WriteLine("added field " + name);
        }
        // Members IL2CPP turned into C intrinsics / inlined constants, so the stripped corlib lost their declarations.
        var math = m.GetType("System.Math");
        var dbl = m.TypeSystem.Double;
        foreach (var (name, val) in new[] { ("PI", Math.PI), ("E", Math.E) })
            if (!math.Fields.Any(f => f.Name == name))
            {
                var f = new FieldDefinition(name, FieldAttributes.Public | FieldAttributes.Static | FieldAttributes.Literal | FieldAttributes.HasDefault, dbl);
                f.Constant = val; math.Fields.Add(f); Console.WriteLine("added const Math." + name);
            }
        foreach (var name in new[] { "Floor", "Ceiling", "Truncate", "Round", "Sqrt", "Abs", "Sin", "Cos", "Tan", "Atan", "Asin", "Acos", "Exp", "Log", "Log10" })
            if (!math.Methods.Any(x => x.Name == name && x.Parameters.Count == 1 && x.Parameters[0].ParameterType.FullName == "System.Double"))
            {
                var md = new MethodDefinition(name, MethodAttributes.Public | MethodAttributes.Static | MethodAttributes.HideBySig, dbl);
                md.Parameters.Add(new ParameterDefinition("d", ParameterAttributes.None, dbl));
                var il = md.Body.GetILProcessor(); il.Emit(Mono.Cecil.Cil.OpCodes.Ldarg_0); il.Emit(Mono.Cecil.Cil.OpCodes.Ret);
                math.Methods.Add(md); Console.WriteLine("added stub Math." + name + "(double)");
            }
        m.Write(a[1]);
    }
}
