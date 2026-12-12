"""I2 Localization (I2.Runtime) from recovered source (see port/REPAIRS.md #102). COMPILE + RUNTIME. Runs after 099.

I2.Runtime was a Rewind stub DLL (signatures, placeholder bodies): LocalizationManager's static constructor threw, so
every LocalizedString, Localize component and the Hub's Facility panel failed (TypeInitializationException). Rewind
recovers it almost completely (`--assembly I2.Runtime`: 87 types, 23 methods with gaps), merged into the Rewind output
like Assembly-CSharp; the global patches run over it; this patch repairs what is left, in I2.Runtime only:
* `(System.OrdinalCaseSensitiveComparer)StringComparer.Ordinal` (a runtime-internal type) -> `StringComparer.Ordinal`
* inlined List<T>.Clear (`int v = L._version; L._size = 0; L._version = v + 1; ... Array.Clear(L._items, 0, n)`) -> `L.Clear()`
* Localize.Translate: TermPrefix / TermSuffix (`RTL ? text + prefix : prefix + text`, as the branch on num2 = RTL shows);
  GetMainTargetsText returns the primary term or mTerm
* LocalizeTarget_UnityUI_Text: the lost receiver of InitAlignment (`((LocalizeTarget_UnityUI_Text)alignment)`) -> this
* re-lifted where an indirect call was not recovered: GoogleTranslation.Translate(text, from, to, callback),
  LocalizationParamsManager.SetParameterValue, SimpleJSON JSONData.Serialize (control flow as recovered, the lost
  BinaryWriter.Write / callback calls restored)
* SimpleJSON iterators: `new CG_..._d__N()` -> `(0)`; IEnumerable.GetEnumerator through `this`; JSONArray.ToString's
  landing-pad slot (enumerator._list used as the exception) dropped; JSONClass's enumerator copy -> the enumerator
* LanguageSourceData.Import_Google: the version argument (`ForceUpdate ? "0" : Google_LastUpdatedVersion`)
* HindiFixer: a ref local initialized with a value -> a local it can refer to
* RTLFixerTool.FixLine (Arabic / Persian / Urdu letter shaping: 16 unrecovered parts in goto-tangled inlined List.Add
  code) returns the line unchanged: right-to-left languages show unshaped letters until it is rebuilt by hand.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

ROOT = os.path.join(SRC, 'I2.Runtime')
LOC = os.path.join(ROOT, 'I2', 'Loc')
if not os.path.isdir(ROOT):
    print('102: no I2.Runtime in the tree'); sys.exit(0)
stats = {}
def bump(k, n=1): stats[k] = stats.get(k, 0) + n


def edit(rel, fn):
    p = os.path.join(LOC, rel)
    s = open(p, encoding='utf-8').read()
    t = fn(s)
    if t != s: open(p, 'w', encoding='utf-8', newline='').write(t)


def sub1(s, old, new, tag):
    if old not in s: raise SystemExit(f'102: {tag}: text not found')
    bump(tag); return s.replace(old, new, 1)


# --- tree-wide (I2.Runtime only) ---------------------------------------------------------------------------------
CMP = re.compile(r'System\.OrdinalCaseSensitiveComparer (\w+) = \(System\.OrdinalCaseSensitiveComparer\)StringComparer\.Ordinal;')
# a list's field, directly (L._f) or through the raw view the global patches give (PortRaw_<asm>.Of(L)._f)
RAW = r'(?:global::Footlong\.PortCompat\.PortRaw_\w+\.Of\((\w+)\)|(\w+))'
CLEAR = re.compile(r'int (\w+) = ' + RAW + r'\._version;\n([ \t]*)' + RAW + r'\._size = 0;\n[ \t]*' + RAW + r'\._version = \1 \+ 1;\n')
ACLEAR = re.compile(r'[ \t]*Array\.Clear\(' + RAW + r'\._items, 0, \w+\);\n')
CGNEW = re.compile(r'new (CG_\w+_d__\d+)\(\);')
IENUM = re.compile(r'return (System\.Collections\.Generic\.IEnumerable<[\w.]+>)\.GetEnumerator\(\);')
for f in glob.glob(os.path.join(ROOT, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); o = s
    s, n = CMP.subn(r'StringComparer \1 = StringComparer.Ordinal;', s); bump('comparer', n)
    cleared = set()
    def _clear(m):
        lst = m.group(2) or m.group(3)   # groups: 1 version local, 2/3 the list (raw view / direct), 4 indent
        cleared.add(lst); return f'{m.group(4)}{lst}.Clear();\n'
    s, n = CLEAR.subn(lambda m: _clear(m), s); bump('list_clear', n)
    s = ACLEAR.sub(lambda m: '' if (m.group(1) or m.group(2)) in cleared else m.group(0), s)
    s, n = CGNEW.subn(r'new \1(0);', s); bump('iterator_ctor', n)
    s, n = IENUM.subn(r'return ((\1)this).GetEnumerator();', s); bump('ienumerable_this', n)
    if s != o: open(f, 'w', encoding='utf-8', newline='').write(s)

# --- Localize -----------------------------------------------------------------------------------------------------
def localize(s):
    s = re.sub(r'MainTranslation = \(num2 == 0 \? ref TermPrefix : ref \*\(string\*\)__Rewind\.Opaque<long>\("__statics\(\)"\)\) \+ __Rewind\.Opaque<string>\("[^"]*TermPrefix\)\)"\);',
               'MainTranslation = (num2 == 0) ? (TermPrefix + MainTranslation) : (MainTranslation + TermPrefix);', s)
    s = re.sub(r'MainTranslation = __Rewind\.Opaque<string>\("[^"]*TermSuffix\)\)"\) \+ \(num2 == 0 \? ref TermSuffix : ref \*\(string\*\)__Rewind\.Opaque<long>\("__statics\(\)"\)\);',
               'MainTranslation = (num2 == 0) ? (MainTranslation + TermSuffix) : (TermSuffix + MainTranslation);', s)
    s = sub1(s, 'return string.IsNullOrEmpty(value) ? ref mTerm : ref *(string*)__Rewind.Opaque<long>("__frame()");',
             'return string.IsNullOrEmpty(value) ? mTerm : value;', 'localize_main_targets')
    return s
edit('Localize.cs', localize)

edit('LocalizeTarget_UnityUI_Text.cs', lambda s: (bump('uitext_this', s.count('((LocalizeTarget_UnityUI_Text)alignment')),
     re.sub(r'\(\(LocalizeTarget_UnityUI_Text\)alignment2?\)\.InitAlignment', 'InitAlignment', s))[1])

# --- LanguageSourceData.Import_Google -----------------------------------------------------------------------------
edit('LanguageSourceData.cs', lambda s: sub1(s,
     '{(!ForceUpdate ? ref System.Runtime.CompilerServices.Unsafe.As<string, object>(ref Google_LastUpdatedVersion) : ref *(object*)174258616L)}',
     '{(!ForceUpdate ? Google_LastUpdatedVersion : "0")}', 'google_version'))

# --- HindiFixer -----------------------------------------------------------------------------------------------------
edit('HindiFixer.cs', lambda s: sub1(s, "ref char reference3 = '\\0';",
     "char reference3Init = '\\0';\n\t\t\t\t\tref char reference3 = ref reference3Init;", 'hindi_ref'))

# --- SimpleJSON -----------------------------------------------------------------------------------------------------
def jsonarray(s):
    # the enumerator's _list, directly or through the raw view the global patches give (PortRaw_I2_Runtime.Of(ref e))
    LIST = r'(?:enumerator|global::Footlong\.PortCompat\.PortRaw_\w+\.Of\(ref enumerator\))\._list'
    s, n = re.subn(r'\t\t\t' + LIST + r' = null;\n', '', s, count=1); bump('json_landing_pad', n)
    s, k = re.subn(r'List<JSONNode> list2 = ' + LIST + ';', 'List<JSONNode> list2 = null;', s, count=1); bump('json_landing_pad', k)
    if not (n and k): raise SystemExit('102: json_landing_pad: text not found')
    s = sub1(s, '\t\t\tthrow list2;', '\t\t\tthrow new InvalidOperationException();', 'json_landing_pad')
    return s
edit(os.path.join('SimpleJSON', 'JSONArray.cs'), jsonarray)

def jsonclass(s):
    i = s.index(_resolve(s, _anchor('A1:99:1:6:86:271893eba440f82a:271893eba440f82a49905c77:84abc4e8b7f7416d570e170d')))  # anchor: 1 line(s) of JSONClass.cs, CG_GetEnumerator_d__15.MoveNext
    j = s.index('_getEnumeratorRetType;', i)   # the last field copy, directly or through the raw view
    j = s.index('\n', j) + 1
    bump('json_dict_enumerator')
    return s[:i] + 'CG__7__wrap1 = jSONClass.m_Dict.GetEnumerator();\n' + s[j:]
edit(os.path.join('SimpleJSON', 'JSONClass.cs'), jsonclass)

JSONDATA_SERIALIZE = '''		public override void Serialize(BinaryWriter aWriter)
		{
			// REPAIRED (port/REPAIRS.md #102): the BinaryWriter.Write calls Rewind left as an indirect call
			JSONData jSONData = new JSONData("");
			jSONData.AsInt = AsInt;
			if (jSONData.m_Data == m_Data)
			{
				aWriter.Write((byte)4);
				aWriter.Write(AsInt);
				return;
			}
			jSONData.AsFloat = AsFloat;
			if (jSONData.m_Data == m_Data)
			{
				aWriter.Write((byte)7);
				aWriter.Write(AsFloat);
				return;
			}
			jSONData.AsDouble = AsDouble;
			if (jSONData.m_Data == m_Data)
			{
				aWriter.Write((byte)5);
				aWriter.Write(AsDouble);
				return;
			}
			jSONData.AsBool = AsBool;
			if (!(jSONData.m_Data == m_Data))
			{
				aWriter.Write((byte)3);
				aWriter.Write(m_Data);
				return;
			}
			aWriter.Write((byte)6);
			aWriter.Write(AsBool);
		}
'''
edit(os.path.join('SimpleJSON', 'JSONData.cs'), lambda s: (bump('json_serialize'),
     replace_method(s, r'public unsafe override void Serialize\(BinaryWriter aWriter\)', JSONDATA_SERIALIZE))[1])

# --- re-lifts -------------------------------------------------------------------------------------------------------
TRANSLATE = '''		public static void Translate(string text, string LanguageCodeFrom, string LanguageCodeTo, fnOnTranslated OnTranslationReady)
		{
			// REPAIRED (port/REPAIRS.md #102): the callback invocations Rewind left as indirect calls
			LocalizationManager.InitializeIfNeeded();
			if (!CanTranslate())
			{
				OnTranslationReady(null, "WebService is not set correctly or needs to be reinstalled");
				return;
			}
			if (LanguageCodeTo == LanguageCodeFrom)
			{
				OnTranslationReady(text, null);
				return;
			}
			Dictionary<string, TranslationQuery> queries = new Dictionary<string, TranslationQuery>(StringComparer.Ordinal);
			if (string.IsNullOrEmpty(LanguageCodeTo))
			{
				OnTranslationReady(string.Empty, null);
				return;
			}
			CreateQueries(text, LanguageCodeFrom, LanguageCodeTo, queries);
			Translate(queries, (Dictionary<string, TranslationQuery> results, string error) =>
			{
				if (string.IsNullOrEmpty(error) && results.Count != 0)
				{
					OnTranslationReady(RebuildTranslation(text, queries, LanguageCodeTo), null);
				}
				else
				{
					OnTranslationReady(null, error);
				}
			}, usePOST: false);
		}
'''
edit('GoogleTranslation.cs', lambda s: (bump('google_translate'),
     replace_method(s, r'public static void Translate\(string text, string LanguageCodeFrom, string LanguageCodeTo, fnOnTranslated OnTranslationReady\)', TRANSLATE))[1])

SET_PARAM = '''		public void SetParameterValue(string ParamName, string ParamValue, bool localize = true)
		{
			// REPAIRED (port/REPAIRS.md #102): the inlined List<ParamValue>.Add
			List<ParamValue> list = _Params;
			int count = list.Count;
			bool found = false;
			for (int num = 0; num < count; num++)
			{
				if (_Params[num].Name == ParamName)
				{
					ParamValue value = default;
					value.Name = _Params[num].Name;
					value.Value = ParamValue;
					_Params[num] = value;
					found = true;
					break;
				}
			}
			if (!found)
			{
				ParamValue item = default;
				item.Name = ParamName;
				item.Value = ParamValue;
				_Params.Add(item);
			}
			if (localize)
			{
				OnLocalize();
			}
		}
'''
edit('LocalizationParamsManager.cs', lambda s: (bump('set_parameter'),
     replace_method(s, r'public void SetParameterValue\(string ParamName, string ParamValue, bool localize = true\)', SET_PARAM))[1])

FIXLINE = '''		internal static string FixLine(string str)
		{
			// PORT (port/REPAIRS.md #102): Arabic letter shaping not recovered (16 gaps) - the line is returned unshaped
			return str;
		}
'''
edit('RTLFixerTool.cs', lambda s: (bump('rtl_fixline_passthrough'),
     replace_method(s, r'internal static string FixLine\(string str\)', FIXLINE))[1])

FALLBACK = '''		public virtual string GetFallbackSpecialization(string specialization)
		{
			// REPAIRED (port/REPAIRS.md #102): TryGetValue's out value / the "Any" literal Rewind left as a frame load
			if (mSpecializationsFallbacks == null)
			{
				InitializeSpecializations();
			}
			string value;
			return mSpecializationsFallbacks.TryGetValue(specialization, out value) ? value : "Any";
		}
'''
edit('BaseSpecializationManager.cs', lambda s: (bump('fallback_specialization'),
     replace_method(s, r'public virtual string GetFallbackSpecialization\(string specialization\)', FALLBACK))[1])

# UnloadLanguage: the unidentified native after the term loop is the enumerator's Dispose (its finally)
edit('LanguageSourceData.cs', lambda s: (bump('unload_dispose'),
     re.sub(r'(\n[ \t]*)__Rewind\.Effect\("__native_0x43C4968\([^\n]*\n', r'\1enumerator.Dispose();\n', s, count=1))[1])

print(f'102: I2.Runtime repairs {stats}')
