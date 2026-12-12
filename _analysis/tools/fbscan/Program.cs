using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Text;

// fbscan <rsp> <project dir> : float BIT PATTERNS used as NUMBERS in recovered code (port/REPAIRS.md #069 v200584).
// Rewind moves floats between registers as `(byte)BitConverter.SingleToInt32Bits(x) | ...` (an int with the float's
// bits, meant to be read back with Int32BitsToSingle). Where such an int is converted implicitly to float/double
// (numerically: 1.0f -> 1065353216f), the value is garbage - HandTrackingDriver's right hand flew off. Reports every
// implicit int/uint/long -> float/double conversion whose source expression contains SingleToInt32Bits, or is a local
// that is ever assigned something containing SingleToInt32Bits. Uses the compile gate's response file (sources,
// references, defines) for a full semantic model.
class P
{
    static int Main(string[] a)
    {
        string rsp = a[0], proj = a[1];
        var sources = new List<string>(); var refs = new List<string>(); var defines = new List<string>();
        foreach (var raw in File.ReadAllLines(rsp))
        {
            var l = raw.Trim(); if (l.Length == 0) continue;
            string Unq(string s) => s.Trim().Trim('"');
            if (l.StartsWith("-r:") || l.StartsWith("/r:") || l.StartsWith("-reference:")) refs.Add(Unq(l.Substring(l.IndexOf(':') + 1)));
            else if (l.StartsWith("-define:") || l.StartsWith("/define:")) defines.AddRange(Unq(l.Substring(l.IndexOf(':') + 1)).Split(';', ','));
            else if (!l.StartsWith("-") && !l.StartsWith("/") && Unq(l).EndsWith(".cs")) sources.Add(Unq(l));
        }
        var opts = new CSharpParseOptions(LanguageVersion.CSharp9, preprocessorSymbols: defines.Where(d => d.Length > 0));
        var trees = sources.Select(s => CSharpSyntaxTree.ParseText(File.ReadAllText(s), opts, s)).ToList();
        var metas = refs.Select(r => Path.IsPathRooted(r) ? r : Path.Combine(proj, r)).Where(File.Exists)
                        .Select(r => (MetadataReference)MetadataReference.CreateFromFile(r)).ToList();
        var comp = CSharpCompilation.Create("scan", trees, metas, new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, allowUnsafe: true));
        int hits = 0;
        bool fix = a.Length > 2 && a[2] == "--fix";
        foreach (var tree in trees)
        {
            var model = comp.GetSemanticModel(tree);
            var root = tree.GetRoot();
            // locals ever assigned a float bit pattern
            var tainted = new HashSet<ISymbol>(SymbolEqualityComparer.Default);
            foreach (var v in root.DescendantNodes().OfType<VariableDeclaratorSyntax>())
                if (v.Initializer != null && v.Initializer.Value.ToString().Contains("SingleToInt32Bits"))
                {
                    var s = model.GetDeclaredSymbol(v); if (s is ILocalSymbol ls && IsInt(ls.Type)) tainted.Add(s);
                }
            foreach (var asg in root.DescendantNodes().OfType<AssignmentExpressionSyntax>())
                if (asg.Right.ToString().Contains("SingleToInt32Bits"))
                {
                    var s = model.GetSymbolInfo(asg.Left).Symbol; if (s is ILocalSymbol ls && IsInt(ls.Type)) tainted.Add(s);
                }
            var changes = new List<(TextSpan span, string text)>();
            foreach (var e in root.DescendantNodes().OfType<ExpressionSyntax>())
            {
                if (e is ParenthesizedExpressionSyntax) continue;
                var ti = model.GetTypeInfo(e);
                if (ti.Type == null || ti.ConvertedType == null || !IsInt(ti.Type) || !IsFloat(ti.ConvertedType)) continue;
                var conv = model.GetConversion(e);
                if (!conv.IsImplicit || !conv.IsNumeric) continue;
                bool bits = e.ToString().Contains("SingleToInt32Bits") && !e.ToString().TrimStart('(').StartsWith("BitConverter.Int32BitsToSingle");
                if (!bits)
                {
                    foreach (var id in e.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>())
                        if (model.GetSymbolInfo(id).Symbol is ISymbol s && tainted.Contains(s)) { bits = true; break; }
                }
                if (!bits) continue;
                var pos = e.GetLocation().GetLineSpan();
                Console.WriteLine($"{Path.GetFileName(tree.FilePath)}:{pos.StartLinePosition.Line + 1}  {ti.Type}->{ti.ConvertedType}  {Short(e.ToString())}");
                hits++;
                bool wide = ti.Type.SpecialType is SpecialType.System_Int64 or SpecialType.System_UInt64;
                string inner = wide ? "(int)(" + e.ToString() + ")" : (ti.Type.SpecialType == SpecialType.System_UInt32 ? "(int)(" + e.ToString() + ")" : e.ToString());
                changes.Add((e.Span, "System.BitConverter.Int32BitsToSingle(" + inner + ") /* REPAIRED (port/REPAIRS.md #069, v200584): float bits used as a number (fbscan) */"));
            }
            if (fix && changes.Count > 0)
            {
                // outermost spans only, applied back to front
                var keep = changes.Where(c => !changes.Any(o => o.span != c.span && o.span.Contains(c.span))).OrderByDescending(c => c.span.Start).ToList();
                var text = tree.GetText();
                var sb = new System.Text.StringBuilder(text.ToString());
                foreach (var c in keep) { sb.Remove(c.span.Start, c.span.Length); sb.Insert(c.span.Start, c.text); }
                var enc = new System.Text.UTF8Encoding(false);
                File.WriteAllText(tree.FilePath, sb.ToString(), enc);
                Console.WriteLine($"  fixed {keep.Count} in {Path.GetFileName(tree.FilePath)}");
            }
        }
        Console.WriteLine($"{hits} float-bit patterns used as numbers ({trees.Count} files)");
        return 0;
    }

    static bool IsInt(ITypeSymbol t) => t.SpecialType is SpecialType.System_Int32 or SpecialType.System_UInt32 or SpecialType.System_Int64 or SpecialType.System_UInt64;
    static bool IsFloat(ITypeSymbol t) => t.SpecialType is SpecialType.System_Single or SpecialType.System_Double;
    static string Short(string s) { s = s.Replace("\n", " ").Replace("\r", ""); return s.Length > 140 ? s.Substring(0, 140) + "..." : s; }
}
