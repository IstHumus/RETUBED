"""Settings.LoadSettings + Settings.GetIntValue (see port/REPAIRS.md #015). Boot path.

LoadSettings gaps were all IL2CPP plumbing:
  * interface-dispatch slot search + __InterfaceInvokeDataSlow + __GetGenericVirtualMethod(&ISaveDataScope.GetOrCreateComponent)
    + __call_indirect(t53, profile, Namespace, Name, method)  ==  profile.GetOrCreateComponent<SettingsSaveData>(…).
    The NamespacedName overload and the (string, string) overload pass the same two registers on ARM64; SaveDataScope's
    NamespacedName overload just forwards to the string one, so both are behaviorally identical. The (ns, name) form is used.
  * `__Rewind.Reference<Settings>(flag ? 1 : 0).GetIntValue(v)` is `this.GetIntValue(v)` (x0 reused);
    `__struct_bits(tN) & 0xFF` is Nullable<T>.HasValue.
The switch (one arm per SettingType, each writing its typed field) is otherwise recovered verbatim.
GetIntValue: the int and long unbox paths were merged ("unboxed value of unknown type"); the float/double paths carry
IL2CPP's ARM64 conversion fix-up (+inf -> int.MinValue), which is just the C# `(int)` cast.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

F = 'Footlong/Footlong/Settings.cs'
s = read(F)
if 'REPAIRED (port/REPAIRS.md #015)' in s:
    print('015: already applied'); sys.exit()

INT_CASES = [  # (SettingType, field, cast)
    ('Language', 'language', 'SettingsSO.Setting.Language'),
    ('NPCDamage', 'npcDamageValue', 'DifficultyManager.Damage'),
    ('UnitSystem', 'unitSystemValue', 'UnitConversion.UnitSystem'),
    ('GoreMode', 'goreModeValue', 'GoreManager.GoreMode'),
    ('SmoothMoveMode', 'smoothMoveValue', 'LocomotionController.SmoothMoveMode'),
    ('Int', 'intValue', None),
    ('PowerUpDuration', 'powerUpDurationValue', 'DifficultyManager.PowerupDuration'),
    ('TurnMode', 'turnValue', 'LocomotionController.TurnMode'),
    ('ResolutionMode', 'resolutionValue', 'SettingsSO.Setting.ResolutionMode'),
    ('Gravity', 'gravityValue', 'Gravity.GravityMode'),
    ('PlayerDamage', 'playerDamageValue', 'DifficultyManager.Damage'),
    ('Enum', 'enumIndex', None),
    ('ArmswingerBaseSpeed', 'armswingerBaseSpeedValue', 'LocomotionController.ArmswingerBaseSpeed'),
    ('StickOrientation', 'stickOrientationValue', 'LocomotionController.StickOrientation'),
    ('TeleportMode', 'teleportValue', 'RaycastCharacterController.TeleportMode'),
    ('Hand', 'handValue', 'Input.XRHand'),
]
# every field/cast pair must already be in the recovered method (guards against typos)
for _, fld, cast in INT_CASES:
    probe = f'current.{fld} = ' + (f'({cast})' if cast else '')
    assert _resolve(s, probe) in s, f'015: anchor {probe}'

T = '\t'
arms = []
arms.append(f'''{T*5}case SettingsSO.Setting.SettingType.Bool:
{T*6}if (value is bool b)
{T*6}{{
{T*7}setting.boolValue = b;
{T*6}}}
{T*6}break;''')
for st, fld, cast in INT_CASES:
    rhs = f'({cast})i.Value' if cast else 'i.Value'
    arms.append(f'''{T*5}case SettingsSO.Setting.SettingType.{st}:
{T*5}{{
{T*6}int? i = GetIntValue(value);
{T*6}if (i.HasValue)
{T*6}{{
{T*7}setting.{fld} = {rhs};
{T*6}}}
{T*6}break;
{T*5}}}''')
arms.append(f'''{T*5}case SettingsSO.Setting.SettingType.Float:
{T*5}{{
{T*6}float? f = GetFloatValue(value);
{T*6}if (f.HasValue)
{T*6}{{
{T*7}setting.floatValue = f.Value;
{T*6}}}
{T*6}break;
{T*5}}}''')
for st, ty, fld in (('String', 'string', 'stringValue'), ('Vector2', 'Vector2', 'vector2Value'), ('Vector3', 'Vector3', 'vector3Value')):
    arms.append(f'''{T*5}case SettingsSO.Setting.SettingType.{st}:
{T*6}if (value is {ty} v{st})
{T*6}{{
{T*7}setting.{fld} = v{st};
{T*6}}}
{T*6}break;''')
arms.append(f'''{T*5}default:
{T*6}throw new ArgumentOutOfRangeException();''')

load = f'''{T*2}// REPAIRED (port/REPAIRS.md #015): interface/generic-virtual dispatch plumbing and Nullable.HasValue bits restored.
{T*2}public void LoadSettings()
{T*2}{{
{T*3}ISaveDataScope currentProfile = SaveManager.CurrentProfile;
{T*3}_saveData = currentProfile.GetOrCreateComponent<SettingsSaveData>(_saveDataLocation.Namespace, _saveDataLocation.Name);
{T*3}foreach (SettingsSO.Setting setting in settings.Values)
{T*3}{{
{T*4}if (!_saveData.Settings.TryGetValue(setting.key, out object value))
{T*4}{{
{T*5}continue;
{T*4}}}
{T*4}switch (setting.settingType)
{T*4}{{
''' + '\n'.join(arms) + f'''
{T*4}}}
{T*3}}}
{T*3}OnSettingsChanged?.Invoke();
{T*2}}}'''

s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:269:1:2:26:10bd42d0553a9244:10bd42d0553a9244e30e3c78:c8a463c91089d2e871192236'))), load)  # anchor: 1 line(s) of Settings.cs, SettingsSaveData.LoadSettings
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:642:1:2:43:e255ef02616bf592:e255ef02616bf592f6190bac:1bebd8a095899f761d1d2135'))), f'''{T*2}// REPAIRED (port/REPAIRS.md #015): int/long unbox paths were merged by the recovery.
{T*2}private int? GetIntValue(object savedValue)
{T*2}{{
{T*3}if (savedValue is int i)
{T*3}{{
{T*4}return i;
{T*3}}}
{T*3}if (savedValue is float f)
{T*3}{{
{T*4}return (int)f;
{T*3}}}
{T*3}if (savedValue is double d)
{T*3}{{
{T*4}return (int)d;
{T*3}}}
{T*3}if (savedValue is long l)
{T*3}{{
{T*4}return (int)l;
{T*3}}}
{T*3}if (savedValue is IConvertible)
{T*3}{{
{T*4}return Convert.ToInt32(savedValue);
{T*3}}}
{T*3}return null;
{T*2}}}''')  # anchor: 1 line(s) of Settings.cs, SettingsSaveData.GetIntValue
write(F, s)
print('015: applied')
