using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Collections.Immutable;

// usage: fields <dll> <TypeName[/Nested]>...   lists instance fields in metadata order with their signature types
class P
{
    static void Main(string[] a)
    {
        using var fs = File.OpenRead(a[0]);
        using var pe = new PEReader(fs);
        var md = pe.GetMetadataReader();
        var prov = new Prov(md);
        foreach (var want in a.Skip(1))
        {
            bool found = false;
            foreach (var h in md.TypeDefinitions)
            {
                var t = md.GetTypeDefinition(h);
                string name = Full(md, t);
                if (name != want) continue;
                found = true;
                var lay = t.GetLayout();
                Console.WriteLine($"== {name}  ({(t.Attributes & TypeAttributes.LayoutMask)}, pack {lay.PackingSize}, size {lay.Size})");
                foreach (var fh in t.GetFields())
                {
                    var f = md.GetFieldDefinition(fh);
                    if ((f.Attributes & FieldAttributes.Static) != 0) continue;
                    string ty = f.DecodeSignature(prov, null);
                    int off = f.GetOffset();
                    Console.WriteLine($"   {(off >= 0 ? "@" + off : "")} {ty} {md.GetString(f.Name)}  [{f.Attributes & FieldAttributes.FieldAccessMask}]");
                }
            }
            if (!found) Console.WriteLine($"== {want}: not found");
        }
    }
    static string Full(MetadataReader md, TypeDefinition t)
    {
        string n = md.GetString(t.Name);
        if (t.IsNested) return Full(md, md.GetTypeDefinition(t.GetDeclaringType())) + "/" + n;
        string ns = md.GetString(t.Namespace);
        return ns.Length > 0 ? ns + "." + n : n;
    }
    class Prov : ISignatureTypeProvider<string, object>
    {
        MetadataReader md; public Prov(MetadataReader m) { md = m; }
        public string GetArrayType(string e, ArrayShape s) => e + "[,]";
        public string GetByReferenceType(string e) => "ref " + e;
        public string GetFunctionPointerType(MethodSignature<string> s) => "fnptr";
        public string GetGenericInstantiation(string g, ImmutableArray<string> a) => g + "<" + string.Join(",", a) + ">";
        public string GetGenericMethodParameter(object c, int i) => "!!" + i;
        public string GetGenericTypeParameter(object c, int i) => "!" + i;
        public string GetModifiedType(string m, string u, bool r) => u;
        public string GetPinnedType(string e) => e;
        public string GetPointerType(string e) => e + "*";
        public string GetPrimitiveType(PrimitiveTypeCode c) => c.ToString();
        public string GetSZArrayType(string e) => e + "[]";
        public string GetTypeFromDefinition(MetadataReader r, TypeDefinitionHandle h, byte k) => Full(r, r.GetTypeDefinition(h));
        public string GetTypeFromReference(MetadataReader r, TypeReferenceHandle h, byte k) { var t = r.GetTypeReference(h); var ns = r.GetString(t.Namespace); return (ns.Length > 0 ? ns + "." : "") + r.GetString(t.Name); }
        public string GetTypeFromSpecification(MetadataReader r, object c, TypeSpecificationHandle h, byte k) => "spec";
    }
}
