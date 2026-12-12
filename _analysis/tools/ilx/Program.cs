using System;
using System.Linq;
using ICSharpCode.Decompiler;
using ICSharpCode.Decompiler.CSharp;
using ICSharpCode.Decompiler.TypeSystem;
using ICSharpCode.Decompiler.Metadata;

// usage: ilx <assembly.dll> <refdir> <full type name (nested: A+B)>...
// decompiles the given types without local-function / async / iterator transforms (members stay where they are)
class P
{
    static void Main(string[] a)
    {
        var settings = new DecompilerSettings(LanguageVersion.CSharp9_0)
        {
            LocalFunctions = false,
            AsyncAwait = false,
            YieldReturn = false,
            AnonymousMethods = false,
            AnonymousTypes = false,
            ThrowOnAssemblyResolveErrors = false,
        };
        var file = new PEFile(a[0]);
        var resolver = new UniversalAssemblyResolver(a[0], false, file.DetectTargetFrameworkId());
        resolver.AddSearchDirectory(a[1]);
        var dec = new CSharpDecompiler(file, resolver, settings);
        foreach (var name in a.Skip(2))
        {
            var t = dec.TypeSystem.MainModule.TypeDefinitions.FirstOrDefault(x => x.ReflectionName == name);
            if (t == null) { Console.WriteLine("// NOT FOUND: " + name); continue; }
            Console.WriteLine("// ===== " + name);
            Console.WriteLine(dec.DecompileTypeAsString(t.FullTypeName));
        }
    }
}
