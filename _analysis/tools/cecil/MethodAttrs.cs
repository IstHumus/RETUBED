// MethodAttrs <dll> <type-substring> : print each method of matching types with its custom attributes (and their args)
using System;
using System.Linq;
using Mono.Cecil;
static class M
{
    static void Main(string[] a)
    {
        var m = ModuleDefinition.ReadModule(a[0]);
        foreach (var t in m.GetTypes().Where(t => t.FullName.Contains(a[1])))
            foreach (var md in t.Methods.Take(6))
            {
                Console.WriteLine(t.FullName + "::" + md.Name);
                foreach (var ca in md.CustomAttributes)
                    Console.WriteLine("   [" + ca.AttributeType.Name + "(" + string.Join(", ", ca.ConstructorArguments.Select(x => x.Value)) + ") " + string.Join(", ", ca.Properties.Select(p => p.Name + "=" + p.Argument.Value)) + ")]");
            }
    }
}
