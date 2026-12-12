"""Small lifts in reachable UI / mode code: security room unlock, settings text input, lesson category panel,
WienRpedia state (see port/REPAIRS.md #299). RUNTIME.

1. SecurityRoom.Unlock (0x4C618E8): unlocked = true; if (TakeAndHoldLevel.I) TakeAndHoldLevel.I.SecurityRoomUnlocked().
   The call is `b 0x4C61E58` after a null check of the re-read static I (0x4C61968..0x4C61974); x0 still holds
   op_Implicit's bool, a dead argument: SecurityRoomUnlocked (0x4C61E58) only invokes the static
   OnSecurityProgressUpdated ([klass+0xB8]+8) and never reads x0. Rewind wrote `Reference<TakeAndHoldLevel>(flag)`.
2. MenuTextInput.OnValueChanged (0x4C58F80): after inputText (static) = keyboard text, `ldr x8, [inputText]; cbz ->
   NRE; ldr w8, [x8, #0x10]; cbz w8, skip` (0x4C59038..0x4C59048): `if (inputText.Length != 0)`. Rewind wrote
   `!Reference<string>(inputText.Length).Equals(null)`.
3. SL_Category.SetupLessonButtons (0x4D30F04):
   - 0x4D31428..0x4D31444: `categoryID.mTerm.Length != 0 || lessonIDs.Length != 0` (mTerm at this+0x28, Length +0x10;
     lessonIDs at this+0x70, max_length +0x18). Rewind wrote `!Reference<string>(categoryID.mTerm.Length).Equals(null)`.
   - 0x4D31680..0x4D316BC: in the subcategory-button loop, `enumerator.Current.lessonID` (SL_LessonButton+0x28) ==
     (string)subCategoryID (LocalizedString.op_Implicit, String.op_Equality). Rewind left the field load as an opaque.
4. WienRpedia.ApplyState (0x4F27F1C): `x8 = &literal "home"; if (state is WikiAppState) x8 = state + 0x10
   (<Page>k__BackingField); x21 = [x8]` (0x4F27F8C..0x4F27FE0), then _currentPage = x21. Rewind left the address
   select and the load as opaques: opening the WienRpedia app threw.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

TAG = '// REPAIRED (port/REPAIRS.md #299)'


def patch(P, subs, note_prefixes, what):
    if not os.path.exists(path(P)):
        print(f'299: {P} not in this tree'); return
    s = read(P)
    if TAG in s:
        print(f'299: {P} already applied'); return
    for old, new in subs:
        if s.count(old) != 1: raise SystemExit(f'299: {P} x{s.count(old)}: {old.strip()[:70]}')
        s = s.replace(old, new)
    lines = s.split('\n')
    for pre in note_prefixes:
        k = [n for n, l in enumerate(lines) if l.lstrip('\t').startswith(pre)]
        if len(k) != 1: raise SystemExit(f'299: {P} note x{len(k)}: {pre[:60]}')
        del lines[k[0]]
    write(P, '\n'.join(lines))
    print(f'299: {what}')


patch('Footlong/Footlong/SecurityRoom.cs', [(
    '''				__Rewind.Reference<TakeAndHoldLevel>(flag ? 1 : 0).SecurityRoomUnlocked();
''', f'''				TakeAndHoldLevel.I.SecurityRoomUnlocked(); {TAG}: x0 (op_Implicit's bool) is never read by SecurityRoomUnlocked
''')], [], 'SecurityRoom.Unlock')

patch('Footlong/MenuTextInput.cs', [(
    '''		if (!__Rewind.Reference<string>(inputText.Length).Equals((object)null))
''', f'''		if (inputText.Length != 0) {TAG}: ldr w8, [inputText, #0x10]; cbz w8
''')], [], 'MenuTextInput.OnValueChanged')

patch('Footlong/SL_Category.cs', [(
    '''		if (!__Rewind.Reference<string>(categoryID.mTerm.Length).Equals((object)null) || lessonIDs.Length != 0)
''', f'''		if (categoryID.mTerm.Length != 0 || lessonIDs.Length != 0) {TAG}: 0x4D31428..0x4D31444
'''), (
    '''										long bits = __Rewind.Opaque<long>("__load8(__address(__reference_arithmetic((local46.get_Current() + 40L))))");
										LocalizedString subCategoryID2 = lessonDefinition4.subCategoryID;
										if (!(__Rewind.Reference<string>(bits) == subCategoryID2))
''', f'''										string bits = enumerator.Current.lessonID; {TAG}: SL_LessonButton + 0x28 (0x4D31698)
										LocalizedString subCategoryID2 = lessonDefinition4.subCategoryID;
										if (!(bits == subCategoryID2))
''')], [], 'SL_Category.SetupLessonButtons')

patch('Footlong/Footlong/VendOS/WienRpedia/WienRpedia.cs', [(
    '''			if (state != null)
			{
				if (state is WikiAppState)
				{
					long num = ((!(state is WikiAppState)) ? 174260928L : __Rewind.Opaque<long>("__address(__reference_arithmetic((state + 16L)))"));
				}
				else
				{
					long num = 174260928L;
				}
			}
			else
			{
				long num = 174260928L;
			}
			long bits = __Rewind.Opaque<long>("__load8(m0)");
''', f'''			string bits = ((state is WikiAppState wikiAppState) ? wikiAppState.Page : "home"); {TAG}: &state.Page (+0x10) or &literal "home" (0x4F27F8C..0x4F27FE0)
'''), (
    '''			_currentPage = __Rewind.Reference<string>(bits);
''', f'''			_currentPage = bits; {TAG}
''')], ['__Rewind.Note("3 part(s) of this method were not recovered: load: address without a typed base; address computation: no field at offset 0x10 of Footlong.VendOS.App.IAppState;'],
    'WienRpedia.ApplyState')
