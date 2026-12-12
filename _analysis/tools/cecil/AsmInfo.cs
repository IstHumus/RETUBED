using System; using System.Linq; using Mono.Cecil;
static class M { static void Main(string[] a) { foreach (var p in a) { var asm = AssemblyDefinition.ReadAssembly(p);
  Console.WriteLine(asm.Name.FullName); foreach (var ca in asm.CustomAttributes) Console.WriteLine("   [" + ca.AttributeType.Name + "(" + string.Join(", ", ca.ConstructorArguments.Select(x => x.Value)) + ")]"); } } }
