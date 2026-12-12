"""BrewedInk.MarkdownSupport: its 5 gapped methods, read from the machine code (see port/REPAIRS.md #183).
RUNTIME in principle - but nothing in the game reaches this assembly, so it changes nothing a player can see:
no method of any game assembly calls into BrewedInk.* (cecil MemberRefs over every Rewind assembly; no direct bl/b
into its code from outside it in libil2cpp.so), no MonoBehaviour / ScriptableObject in the content uses one of its
scripts (its MonoScripts exist only in globalgamemanagers.assets' script list; footlong.base.hdog,
footlong.preorder_meta.hdog and the APK's data.unity3d hold no MarkdownAsset / UMarkdownConfig / UMarkdownRichTextStyles
object), and the content has no UI Toolkit at all (no UIDocument / PanelSettings / VisualTreeAsset / StyleSheet), which
is the only place a MarkdownVisualElement could be shown. Its source is BrewedInk's commercial "Markdown Support"
(Assets/Markdown/Runtime/..., from the MonoScript table); no source is used.
* MarkdownVisualElement.QAttribute<T> and QueryBuilderExtensions.HasAttribute<T> (shared generic bodies): the
  closures' captured values were stores Rewind left as `__store8(closure + 16 / + 24, ...)`; +16 / +24 are the
  display classes' first / second fields (value; attributeName, attributePredicate - both reference-typed, in
  declaration order).
* UMarkdownConverter.TryConvertBlock (0x4A88128): the ThematicBreakBlock arm calls Convert(UMarkdownContext,
  ThematicBreakBlock) (bl 0x4A89758 at 0x4A88504) with whatever was in x0 / x1 (the class pointer of its class-init
  check); that Convert reads neither argument (0x4A89758: new VisualElement, AddToClassList("thematic-line")), so the
  call is written with the method's own arguments.
* UMarkdownConverter.GetInlineText (0x4A8A444): the ContainerInline arm (and a LinkInline when insertLink is null)
  continues with the field at 0x48 of the inline = ContainerInline.FirstChild (dump: <FirstChild>k__BackingField
  // 0x48).
* UMarkdownTextureLoaders.DefaultLoader (0x4A87EFC): LoadFromEditorAssets always throws (NotImplementedException);
  the `__unreachable()` Rewind put after the call is dropped.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, SRC

TAG = '// REPAIRED (port/REPAIRS.md #183)'
ASM = 'BrewedInk.MarkdownSupport'
if not os.path.isdir(os.path.join(SRC, ASM)):
    print('183: no BrewedInk.MarkdownSupport in the tree'); sys.exit(0)
D = ASM + '/BrewedInk/MarkdownSupport/'

EDITS = [
    (D + 'MarkdownVisualElement.cs',
     '''			__Rewind.Note("8 part(s) of this method were not recovered: Rgctx value used as data (%42 Load); Rgctx value used as data (%331 Load); Rgctx value used as data (%472 Load); load: address without a typed base");
			long bits = 1L; // REPAIRED (port/REPAIRS.md #052): object handle
			CG__c__DisplayClass1_0<T> bits__obj = new CG__c__DisplayClass1_0<T>();
			__Rewind.Effect("__store8((t3 + 16L), value)");
''',
     f'''			CG__c__DisplayClass1_0<T> bits__obj = new CG__c__DisplayClass1_0<T>();
			bits__obj.value = value; {TAG}: the closure's store (+16 = its field `value`)
'''),
    (D + 'QueryBuilderExtensions.cs',
     '''			__Rewind.Note("7 part(s) of this method were not recovered: Rgctx value used as data (%42 Load); Rgctx value used as data (%192 Load); load: address without a typed base; runtime helper ObjectNew not translated");
			long bits = 1L; // REPAIRED (port/REPAIRS.md #052): object handle
			CG__c__DisplayClass0_0<T> bits__obj = new CG__c__DisplayClass0_0<T>();
			__Rewind.Effect("__store8((t2 + 16L), attributeName)");
			__Rewind.Effect("__store8((t2 + 24L), attributePredicate)");
''',
     f'''			CG__c__DisplayClass0_0<T> bits__obj = new CG__c__DisplayClass0_0<T>();
			bits__obj.attributeName = attributeName; {TAG}: the closure's stores (+16, +24 = its two fields)
			bits__obj.attributePredicate = attributePredicate; {TAG}
'''),
    (D + 'UMarkdownConverter.cs',
     '''			__Rewind.Note("1 part(s) of this method were not recovered: Klass value used as data (%6575 SlotValue)");
''', ''),
    (D + 'UMarkdownConverter.cs',
     '''VisualElement visualElement5 = Convert(__Rewind.Opaque<UMarkdownContext>("__klass()"), (ThematicBreakBlock)null);''',
     f'''VisualElement visualElement5 = Convert(context, (ThematicBreakBlock)block); {TAG}: the callee (0x4A89758) reads neither argument'''),
    (D + 'UMarkdownConverter.cs',
     '''			__Rewind.Note("3 part(s) of this method were not recovered: load: no field at offset 0x48 of Markdig.Syntax.Inlines.Inline; address computation: no field at offset 0x48 of Markdig.Syntax.Inlines.Inline; a reference used as a number");
''', ''),
    (D + 'UMarkdownConverter.cs',
     '''inline2 = __Rewind.Opaque<Inline>("__load8(__address(__reference_arithmetic((m0 + 72L))))");''',
     f'''inline2 = ((ContainerInline)inline2).FirstChild; {TAG}: field 0x48 = ContainerInline.FirstChild'''),
    (D + 'UMarkdownTextureLoaders.cs',
     '''			LoadFromEditorAssets(ctx, linkUri, applier);
			__Rewind.Effect("__unreachable()");
''',
     f'''			LoadFromEditorAssets(ctx, linkUri, applier); {TAG}: it always throws; Rewind's __unreachable() after it dropped
'''),
]

files = {}
for rel, old, new in EDITS:
    files.setdefault(rel, []).append((old, new))
if TAG in read(D + 'UMarkdownTextureLoaders.cs'):
    print('183: already applied'); sys.exit(0)
for rel, edits in files.items():
    s = read(rel)
    for old, new in edits:
        if s.count(old) != 1: raise SystemExit(f'183: {rel}: expected text x{s.count(old)}: {old[:70]!r}')
        s = s.replace(old, new)
    write(rel, s)
print(f'183: BrewedInk.MarkdownSupport: {len(EDITS)} edits in {len(files)} files')
