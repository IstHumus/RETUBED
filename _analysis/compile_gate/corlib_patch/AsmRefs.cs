// AsmRefs <dll>... : print "<assembly>\t<ref1>,<ref2>,..." (assembly references) for each DLL. Port tooling.
using System;
using System.Linq;
using Mono.Cecil;
static class R
{
    static void Main(string[] a)
    {
        foreach (var p in a)
        {
            var m = ModuleDefinition.ReadModule(p);
            Console.WriteLine(m.Assembly.Name.Name + "\t" + string.Join(",", m.AssemblyReferences.Select(r => r.Name).OrderBy(x => x)));
        }
    }
}
