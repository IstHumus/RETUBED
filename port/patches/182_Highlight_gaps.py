"""BrewedInk.MarkdownSupport.Highlight: the gapped and non-compiling methods, read from the machine code
(see port/REPAIRS.md #182). RUNTIME (but no code or content of the game reaches the assembly: see #183).

BrewedInk's fork of the `highlight` library (its metadata: "a fork of krdmllr/highlight ... removes System.Drawing
and the rendering engines", 9.0.1+86cadf40); no source of the fork is used, every body below is the machine code's.
* Engine.ElementMatchHandler (0x4A8D01C): ArgumentNullException("definition") / ("match"); the pattern is
  Patterns.First(x => match.Groups[x.Key].Success).Value (closure <>c__DisplayClass6_0, b__0 at 0x4A8D268); a
  non-null pattern whose class is exactly BlockPattern / MarkupPattern / WordPattern (all three sealed: klass
  compares, in that order) goes to the virtual ProcessBlockPatternMatch / ProcessMarkupPatternMatch /
  ProcessWordPatternMatch (ldvirtftn slots 7, 8, 9); otherwise match.Value. Rewind left the klass loads and the
  indirect call opaque (and `__ldvirtftn` did not compile).
* Definition.GetRegexPattern (0x4A8BE44): four StringBuilders; foreach over Patterns (field 0x28) .Values, skipping
  null; per sealed class a "|" when the builder's Length >= 2 (cmp w0, #2 / b.lt), then
  AppendFormat("(?'{0}'{1})", pattern.Name, pattern.GetRegexPattern()) (Name at 0x10 read before the virtual call);
  then "(?'blocks'{0})+?", "|(?'markup'{0})+?", "|(?'words'{0})+?" for each non-empty builder (Length >= 1).
  Rewind's form carried the enumerator's finally as a state variable and a __Rewind.Reference.
* WordPattern.GetNonWords (0x4A8C77C): string.Join("", Words.ToArray()); foreach Match of
  Regex.Matches(input, "\\W").Cast<Match>().Where(x => !nonWords.Contains(x.Value)) add its Value (closure
  <>c__DisplayClass6_0 holds the list, b__0 at 0x4A8CCC0); string.Join("", nonWords.ToArray()). Same finally
  artifact as above.
* XmlConfiguration.GetPatternFont (0x4A8E380): if the element's "name" attribute is set, IsBold = style.Contains("bold"),
  IsItalic = style.Contains("italic") || style.Contains("oblique") (style = the "style" attribute; null throws, as
  the machine code's NullReferenceException path); else the Nullable<Font> argument's value bytes (bit 0 = HasValue,
  byte 1 = IsBold, byte 2 = IsItalic) when it has one, else (false, false); returned packed as byte 0 = IsBold,
  byte 1 = IsItalic. Rewind read the Nullable's bytes through PortBits.Of<Font?>, which does not compile.
* XmlConfiguration.GetMarkupPatternColors (0x4A8E4E0) - a silent defect (no marker), found by running the
  assembly: the font element's `descendantName` descendant (SingleOrDefault) is null -> null, else a tail call
  to GetPatternColors(element) (b 0x4A8E1C4 with x1 = the element; x0, `this`, still holds the element because
  GetPatternColors never reads `this`). Rewind wrote `((XmlConfiguration)(object)xElement)?.GetPatternColors(...)`,
  which throws InvalidCastException for every markup pattern (HTML, XML, ASPX definitions).
Not repaired: Enum<T>.Parse x2 (generic, never called - Enum<T> is internal and no method of the assembly uses it;
its rgctx-indirect callees were not identified).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #182)'
ASM = 'BrewedInk.MarkdownSupport.Highlight'
if not os.path.isdir(os.path.join(SRC, ASM)):
    print('182: no BrewedInk.MarkdownSupport.Highlight in the tree'); sys.exit(0)
D = ASM + '/Highlight/'

EDITS = [
    (D + 'Engines/Engine.cs', r'private unsafe string ElementMatchHandler\(Definition definition, Match match\)', f'''		private string ElementMatchHandler(Definition definition, Match match) {TAG}: the machine code at 0x4A8D01C
		{{
			if (definition == null)
			{{
				throw new ArgumentNullException("definition");
			}}
			if (match == null)
			{{
				throw new ArgumentNullException("match");
			}}
			Pattern pattern = definition.Patterns.First((KeyValuePair<string, Pattern> x) => match.Groups[x.Key].Success).Value;
			if (pattern != null)
			{{
				if (pattern is BlockPattern)
				{{
					return ProcessBlockPatternMatch(definition, (BlockPattern)pattern, match);
				}}
				if (pattern is MarkupPattern)
				{{
					return ProcessMarkupPatternMatch(definition, (MarkupPattern)pattern, match);
				}}
				if (pattern is WordPattern)
				{{
					return ProcessWordPatternMatch(definition, (WordPattern)pattern, match);
				}}
			}}
			return match.Value;
		}}'''),
    (D + 'Patterns/Definition.cs', r'public string GetRegexPattern\(\)', f'''		public string GetRegexPattern() {TAG}: the machine code at 0x4A8BE44
		{{
			StringBuilder allExpressions = new StringBuilder();
			StringBuilder blockExpressions = new StringBuilder();
			StringBuilder markupExpressions = new StringBuilder();
			StringBuilder wordExpressions = new StringBuilder();
			foreach (Pattern pattern in Patterns.Values)
			{{
				if (pattern == null)
				{{
					continue;
				}}
				if (pattern is BlockPattern)
				{{
					if (blockExpressions.Length >= 2)
					{{
						blockExpressions.Append("|");
					}}
					blockExpressions.AppendFormat("(?'{{0}}'{{1}})", pattern.Name, pattern.GetRegexPattern());
				}}
				else if (pattern is MarkupPattern)
				{{
					if (markupExpressions.Length >= 2)
					{{
						markupExpressions.Append("|");
					}}
					markupExpressions.AppendFormat("(?'{{0}}'{{1}})", pattern.Name, pattern.GetRegexPattern());
				}}
				else if (pattern is WordPattern)
				{{
					if (wordExpressions.Length >= 2)
					{{
						wordExpressions.Append("|");
					}}
					wordExpressions.AppendFormat("(?'{{0}}'{{1}})", pattern.Name, pattern.GetRegexPattern());
				}}
			}}
			if (blockExpressions.Length >= 1)
			{{
				allExpressions.AppendFormat("(?'blocks'{{0}})+?", blockExpressions);
			}}
			if (markupExpressions.Length >= 1)
			{{
				allExpressions.AppendFormat("|(?'markup'{{0}})+?", markupExpressions);
			}}
			if (wordExpressions.Length >= 1)
			{{
				allExpressions.AppendFormat("|(?'words'{{0}})+?", wordExpressions);
			}}
			return allExpressions.ToString();
		}}'''),
    (D + 'Patterns/WordPattern.cs', r'private string GetNonWords\(\)', f'''		private string GetNonWords() {TAG}: the machine code at 0x4A8C77C
		{{
			string input = string.Join("", Words.ToArray());
			List<string> nonWords = new List<string>();
			foreach (Match match in Regex.Matches(input, "\\\\W").Cast<Match>().Where((Match x) => !nonWords.Contains(x.Value)))
			{{
				nonWords.Add(match.Value);
			}}
			return string.Join("", nonWords.ToArray());
		}}'''),
    (D + 'Configuration/XmlConfiguration.cs', r'private Font GetPatternFont\(XElement fontElement, Font\? defaultFont = null\)', f'''		private Font GetPatternFont(XElement fontElement, Font? defaultFont = null) {TAG}: the machine code at 0x4A8E380
		{{
			bool isBold;
			bool isItalic;
			if (fontElement.GetAttributeValue("name") != null)
			{{
				string style = fontElement.GetAttributeValue("style");
				isBold = style.Contains("bold");
				isItalic = style.Contains("italic") || style.Contains("oblique");
			}}
			else if (defaultFont.HasValue)
			{{
				isBold = defaultFont.Value.IsBold;
				isItalic = defaultFont.Value.IsItalic;
			}}
			else
			{{
				isBold = false;
				isItalic = false;
			}}
			return new Font(isBold, isItalic);
		}}'''),
]

LINES = [
    (D + 'Configuration/XmlConfiguration.cs',
     _anchor('A1:201:2:0:76:44c97b400d4b2f1e:075461a59d99b400d780e81a:4f8d19099fa6f1cf6ce23d2f'),  # anchor: 2 line(s) of XmlConfiguration.cs, XmlConfiguration.GetMarkupPatternColors
     f'			return (xElement != null) ? GetPatternColors(xElement) : null; {TAG}: 0x4A8E4E0 (`this` stays this)\n'),
]

n = 0
for rel, old, new in LINES:
    s = read(rel)
    if _resolve(s, new) in s:
        continue
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'182: {rel}: expected text x{s.count(_resolve(s, old))}: {old.strip()[:70]!r}')
    write(rel, s.replace(_resolve(s, old), new))
    n += 1
for rel, rx, new in EDITS:
    s = read(rel)
    if _resolve(s, TAG) in s and _resolve(s, new.split('\n')[0]) in s:
        continue
    try:
        s = replace_method(s, rx, new)
    except KeyError as e:
        raise SystemExit(f'182: {rel}: {e}')
    write(rel, s)
    n += 1
if n == 0:
    print('182: already applied'); sys.exit(0)
print(f"182: Highlight: {n} edits from the machine code")
