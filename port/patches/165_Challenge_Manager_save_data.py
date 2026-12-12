"""Challenge_Manager: the challenge scores / medals save data, re-lifted (see port/REPAIRS.md #165). RUNTIME. After 087.

Same cause as #160 / #161: ISaveDataScope.GetOrCreateComponent<ChallengesSaveData>(SaveComponentName.Namespace, .Name)
was typed by #087, but the component's fields were left as raw loads: ChallengesSaveData.<Scores>k__BackingField +0x28
and <Medals>k__BackingField +0x30 (Dictionary<string, int>; rewind_dump/dump.cs, TypeDefIndex 2683). Checked per site:
* LoadDefinitions (0x4C13C18): per button, `ldr x23, [x21, #0x28]` (0x4C13F70, the component null-checked each time)
  -> Scores.TryGetValue((string)challengeDefinition.id, out value) - the key is LocalizedString::op_Implicit
  (0x4C13F84), as the tree already has it.
* LoadChallenge(ChallengeDefinition) (0x4C14678): `ldr x0, [x0, #0x28]` (0x4C14994) -> Scores.TryGetValue(
  challenge.id.mTerm (the struct's first field, [challenge+0x18]), out value).
* GetChallengeScore (0x4C18D40): Scores (`ldr x0, [x0, #0x28]`, 0x4C18EF4) .GetValueOrDefault(key, 0) (0x5DCC63C).
  The key's placeholder is fixed with it: `def.id.ToString().Split('/')`'s last element - `((len << 32) - (1 << 32))
  asr 29` + 0x20 is the element address of [len - 1], an empty array throws IndexOutOfRange (`cbz x8` -> 0x48A13E0)
  (0x4C18DC8-0x4C18DE8); `+ ipsecMode` when def.isIpsec (+0x3C) and ipsecMode != -1.
* ClearProgress (0x4C18F1C): Scores.Clear() and Medals.Clear() (+0x28 / +0x30, Dictionary.Clear 0x83147E8), then
  SetDirtyAndSave and LoadDefinitions.
* IsChallengeComplete (0x4C19680): the same last-element key (0x4C197EC-0x4C19810), then Scores (+0x28, re-read before
  each lookup) .TryGetValue(key), key + "0", key + "1" while the value is 0; returns value > 0.
#087's dead interface-dispatch scaffolding in these methods (never executed: `if (true) goto`) is left as it is.
Effect: the challenge list, the challenge panel, the score lookups and the completion checks threw (no challenge
scores or medals shown, CompletedAllChallenges threw), and clearing progress threw before saving.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Challenge_Manager.cs'
if not os.path.exists(path(P)):
    print('165: Footlong not in tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #165)'
if _resolve(s, TAG) in s:
    print('165: already applied'); sys.exit(0)


def sub(pattern, repl, what, count=1):
    global s
    s2, n = re.subn(pattern, repl, s)
    if n != count: raise SystemExit(f'165: {what}: {n} matches, expected {count}')
    s = s2


LAST = r'__Rewind\.Opaque<long>\("__load8\(__address\(\(__address\(__reference_arithmetic\(\(t(\d+) \+ \(\(\(conv\.u8\(t\1\.Length\) << 32\) \+ -4294967296L\) >> 29\)\)\)\) \+ 32L\)\)\)"\)'

# LoadDefinitions
sub(r'(\t+)long bits = __Rewind\.Opaque<long>\("__load8\(\(t21 \+ 40L\)\)"\);\n(\t+)LocalizedString id = challengeDefinition\.id;\n\t+__Rewind\.Reference<Dictionary<string, int>>\(bits\)\.TryGetValue\(id, out value\);',
    lambda m: f'{m.group(1)}Dictionary<string, int> scores = num10_obj.Scores; {TAG}: ldr x23, [x21, #0x28]\n'
              f'{m.group(2)}LocalizedString id = challengeDefinition.id;\n'
              f'{m.group(2)}scores.TryGetValue(id, out value);', 'LoadDefinitions Scores')
# LoadChallenge(ChallengeDefinition)
sub(r'__Rewind\.Opaque<Dictionary<string, int>>\("__load8\(\(t27 \+ 40L\)\)"\)\.TryGetValue\(challenge\.id\.mTerm, out value\);',
    f'num10_obj.Scores.TryGetValue(challenge.id.mTerm, out value); {TAG}: ldr x0, [x0, #0x28]', 'LoadChallenge Scores')
# GetChallengeScore: the key (last element of the split id) and the lookup
sub(r'long bits = ' + LAST + r';\n(\t+)string key;',
    lambda m: f'string last = array[array.Length - 1]; {TAG}: the split id\'s last element\n{m.group(2)}string key;', 'GetChallengeScore key')
sub(r'string text = __Rewind\.Reference<string>\(bits\) \+ num3;', 'string text = last + num3;', 'GetChallengeScore ipsec key')
sub(r'key = __Rewind\.Reference<string>\(bits\);', 'key = last;', 'GetChallengeScore key uses', count=2)
sub(r'return \(\(IReadOnlyDictionary<string, int>\)__Rewind\.Opaque<object>\("__load8\(\(t18 \+ 40L\)\)"\)\)\.GetValueOrDefault\(key, 0\);',
    f'return ((IReadOnlyDictionary<string, int>)num12_obj.Scores).GetValueOrDefault(key, 0); {TAG}: ldr x0, [x0, #0x28]', 'GetChallengeScore lookup')
# ClearProgress
sub(r'__Rewind\.Opaque<Dictionary<string, int>>\("__load8\(\(t13 \+ 40L\)\)"\)\.Clear\(\);\n(\t+)__Rewind\.Opaque<Dictionary<string, int>>\("__load8\(\(t13 \+ 48L\)\)"\)\.Clear\(\);',
    lambda m: f'bits_obj.Scores.Clear(); {TAG}: +0x28\n{m.group(1)}bits_obj.Medals.Clear(); {TAG}: +0x30', _anchor('A1:2327:1:13:13:fc17389101c11209:fc17389101c1120986f71a2a:6c646b66a1cb1d3bc38125c0'))  # anchor: 1 line(s) of Challenge_Manager.cs, of.ClearProgress
# IsChallengeComplete
sub(r'long bits = ' + LAST + r';\n(\t+)LocalizedString localizedString = challengeDefinitionID;',
    lambda m: f'string last = array[array.Length - 1]; {TAG}: the split id\'s last element\n{m.group(2)}LocalizedString localizedString = challengeDefinitionID;', 'IsChallengeComplete key')
sub(r'__Rewind\.Opaque<Dictionary<string, int>>\("__load8\(\(t16 \+ 40L\)\)"\)\.TryGetValue\(__Rewind\.Reference<string>\(bits\), out value\);',
    f'num11_obj.Scores.TryGetValue(last, out value); {TAG}: ldr x0, [x20, #0x28]', 'IsChallengeComplete lookup 1')
sub(r'long bits2 = __Rewind\.Opaque<long>\("__load8\(\(t16 \+ 40L\)\)"\);\n(\t+)__Rewind\.Reference<Dictionary<string, int>>\(bits2\)\.TryGetValue\(__Rewind\.Reference<string>\(bits\) \+ "0", out value\);',
    lambda m: f'num11_obj.Scores.TryGetValue(last + "0", out value); {TAG}: Scores re-read', 'IsChallengeComplete lookup 0')
sub(r'long bits3 = __Rewind\.Opaque<long>\("__load8\(\(t16 \+ 40L\)\)"\);\n(\t+)__Rewind\.Reference<Dictionary<string, int>>\(bits3\)\.TryGetValue\(__Rewind\.Reference<string>\(bits\) \+ "1", out value\);',
    lambda m: f'num11_obj.Scores.TryGetValue(last + "1", out value); {TAG}: Scores re-read', 'IsChallengeComplete lookup 1b')
write(P, s)
print('165: Challenge_Manager LoadDefinitions / LoadChallenge / GetChallengeScore / ClearProgress / IsChallengeComplete (Scores +0x28, Medals +0x30, split key)')
