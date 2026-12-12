// AsmAttrsCs <dll> : the assembly's custom attributes as C# source ([assembly: ...] lines), compiler-made ones left out
using System; using System.Linq; using System.Text; using Mono.Cecil;
static class M
{
    static readonly string[] Skip = { "CompilationRelaxationsAttribute", "RuntimeCompatibilityAttribute", "DebuggableAttribute",
                                      "ExtensionAttribute", "TargetFrameworkAttribute" };
    static string TypeName(TypeReference t)
    {
        if (t.IsNested) return TypeName(t.DeclaringType) + "." + Simple(t);
        return "global::" + (string.IsNullOrEmpty(t.Namespace) ? "" : t.Namespace + ".") + Simple(t);
    }
    static string Simple(TypeReference t)
    {
        var n = t.Name; int i = n.IndexOf('`');
        if (i < 0) return n;
        int k = int.Parse(n.Substring(i + 1));
        return n.Substring(0, i) + "<" + new string(',', k - 1) + ">";
    }
    static string Lit(string s)
    {
        var sb = new StringBuilder("\"");
        foreach (var c in s)
        {
            if (c == '"' || c == '\\') sb.Append('\\').Append(c);
            else if (c < 32 || c > 126) sb.AppendFormat("\\u{0:X4}", (int)c);
            else sb.Append(c);
        }
        return sb.Append('"').ToString();
    }
    static string Val(CustomAttributeArgument a)
    {
        var v = a.Value;
        if (v == null) return "null";
        if (v is TypeReference tr) return "typeof(" + TypeName(tr) + ")";
        if (v is string s) return Lit(s);
        if (v is bool b) return b ? "true" : "false";
        if (v is CustomAttributeArgument inner) return Val(inner);
        if (v is CustomAttributeArgument[] arr) return "new " + TypeName(((ArrayType)a.Type).ElementType) + "[] { " + string.Join(", ", arr.Select(Val)) + " }";
        var td = a.Type.Resolve();
        if (td != null && td.IsEnum) return "(" + TypeName(a.Type) + ")" + Convert.ToInt64(v);
        if (v is float f) return f.ToString("R", System.Globalization.CultureInfo.InvariantCulture) + "f";
        if (v is double d) return d.ToString("R", System.Globalization.CultureInfo.InvariantCulture) + "d";
        return Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture);
    }
    static void Main(string[] a)
    {
        var asm = AssemblyDefinition.ReadAssembly(a[0]);
        Console.WriteLine("// Assembly-level attributes of " + asm.Name.FullName + ", read from the game build's metadata.");
        Console.WriteLine("[assembly: global::System.Reflection.AssemblyVersion(\"" + asm.Name.Version + "\")]");
        foreach (var ca in asm.CustomAttributes)
        {
            if (Skip.Contains(ca.AttributeType.Name)) continue;
            var args = ca.ConstructorArguments.Select(Val).Concat(ca.Properties.Select(p => p.Name + " = " + Val(p.Argument)))
                                                          .Concat(ca.Fields.Select(p => p.Name + " = " + Val(p.Argument)));
            Console.WriteLine("[assembly: " + TypeName(ca.AttributeType) + "(" + string.Join(", ", args) + ")]");
        }
    }
}
