"""Settings.ResetSettings (see port/REPAIRS.md #017). Boot/settings-menu path.

Two nested `foreach` loops whose List<T>.Enumerator structs IL2CPP copied field by field through the shared
List<object>.Enumerator (Note: "a Enumerator stored where a Enumerator is"; CS0030/CS0122 on _list/_index/_version/
_current). Re-lifted as plain foreach; the field-by-field deep copy of each Setting/SettingsCategory is taken verbatim
from the recovered body (all 31 Setting fields, 5 category fields). The odd `catch` that stored the exception into
the enumerator's `_list` is the same merged-local artifact; foreach's try/finally Dispose is the real shape.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, _block_end
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

F = 'Footlong/Footlong/Settings.cs'
s = read(F)
if 'REPAIRED (port/REPAIRS.md #017)' in s:
    print('017: already applied'); sys.exit()
m = re.search(r'public void ResetSettings\(\)\s*\{', s)
body = s[m.end() - 1:_block_end(s, m.end() - 1)]
# lift the verbatim copy statements out of the recovered body
setting_copies = re.findall(r'^\s*(setting\.\w+ = current3\.\w+;)$', body, re.M)
st = re.search(r'SettingsSO\.Setting\.SettingType settingType = current3\.settingType;\s*setting\.settingType = settingType;', body)
cat_copies = re.findall(r'^\s*(settingsCategory\.(?:name|description|isDeveloperOnly|key) = current\.\w+;)$', body, re.M)
assert st and len(setting_copies) == 30 and len(cat_copies) == 4, ('017: anchors', len(setting_copies), len(cat_copies))
T = '\t'
setting_block = '\n'.join(f'{T*5}{x.replace("current3.", "sourceSetting.")}' for x in ['setting.settingType = current3.settingType;'] + setting_copies)
cat_block = '\n'.join(f'{T*4}{x.replace("current.", "sourceCategory.")}' for x in cat_copies)
new = f'''{T*2}// REPAIRED (port/REPAIRS.md #017): enumerator struct copies through List<object>.Enumerator re-lifted to foreach.
{T*2}public void ResetSettings()
{T*2}{{
{T*3}settingsCatogories = new List<SettingsSO.SettingsCategory>();
{T*3}foreach (SettingsSO.SettingsCategory sourceCategory in settingsSO.settingsCategories)
{T*3}{{
{T*4}SettingsSO.SettingsCategory settingsCategory = new SettingsSO.SettingsCategory();
{cat_block.split(chr(10))[0]}
{chr(10).join(cat_block.split(chr(10))[1:3])}
{T*4}settingsCategory.settings = new List<SettingsSO.Setting>();
{cat_block.split(chr(10))[3]}
{T*4}foreach (SettingsSO.Setting sourceSetting in sourceCategory.settings)
{T*4}{{
{T*5}SettingsSO.Setting setting = new SettingsSO.Setting();
{setting_block}
{T*5}settingsCategory.settings.Add(setting);
{T*4}}}
{T*4}settingsCatogories.Add(settingsCategory);
{T*3}}}
{T*3}OnSettingsChanged?.Invoke();
{T*2}}}'''
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:538:1:2:27:564f474843c07df8:564f474843c07df855e7ab1c:c128ab7709ba556be619d837'))), new)  # anchor: 1 line(s) of Settings.cs, SettingsSaveData.ResetSettings
write(F, s)
print('017: applied')
