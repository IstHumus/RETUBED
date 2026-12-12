"""SL_Manager.UpdateUI: the "First lesson with subcategory" log line converts the lesson id (see port/REPAIRS.md #376).
RUNTIME (the Hub's lesson board).

Roslyn lowers `"..." + selectedSubCategoryID + ": " + lessonDefinition?.id` to: copy the LocalizedString? out, and if it
has a value convert the copy (implicit LocalizedString -> string) else null. Rewind kept every field of the copy
(mRTL_IgnoreArabicFix +0x8, mRTL_MaxLineLength +0xC, mRTL_ConvertNumbers +0x10, m_DontLocalizeParameters +0x11) except
the first, the term string (+0x0), which it left as `__Rewind.Reference<string>(bits)` after two frame placeholders
(`__load8(__frame())`, `__chunk()`); all three throw. The copy is the nullable's value, so the struct is assigned whole.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 376
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/SL_Manager.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
I = '\t' * 8
OLD = (f'{I}__Rewind.Effect("__load8(__frame())");\n'
       f'{I}bool hasValue = localizedString2.HasValue;\n'
       f'{I}long num = (localizedString2.GetValueOrDefault().mRTL_IgnoreArabicFix ? 1L : 0L) | (long)((ulong)(uint)localizedString2.GetValueOrDefault().mRTL_MaxLineLength << 32);\n'
       f'{I}__Rewind.Effect("__chunk()");\n'
       f'{I}string text7;\n'
       f'{I}if (hasValue)\n'
       f'{I}{{\n'
       f'{I}\tlocalizedString.mTerm = __Rewind.Reference<string>(bits);\n'
       f'{I}\tlocalizedString.mRTL_IgnoreArabicFix = (byte)num != 0;\n'
       f'{I}\tlocalizedString.mRTL_MaxLineLength = (int)((ulong)num >> 32);\n'
       f'{I}\tlocalizedString.mRTL_ConvertNumbers = localizedString2.GetValueOrDefault().mRTL_ConvertNumbers;\n'
       f'{I}\tlocalizedString.m_DontLocalizeParameters = localizedString2.GetValueOrDefault().m_DontLocalizeParameters;\n')
NEW = (f'{I}bool hasValue = localizedString2.HasValue;\n'
       f'{I}string text7;\n'
       f'{I}if (hasValue)\n'
       f'{I}{{\n'
       f'{I}\tlocalizedString = localizedString2.GetValueOrDefault(); {TAG}: the whole 0x18-byte copy, term included\n')
if s.count(OLD) != 1: raise SystemExit(f'{N}: the lesson-id block is not there exactly once')
s = s.replace(OLD, NEW)
write(P, s)
print(f'{N}: SL_Manager.UpdateUI converts the lesson id')
