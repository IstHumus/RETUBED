"""DOTween (recovered from the game, 1.2.79x): the generic tween core (see port/REPAIRS.md #121). RUNTIME. After 099.

TweenerCore<T1, T2, TPlugOptions> and Tweener's static generics are compiled by IL2CPP as FULLY SHARED generic code:
one machine-code body serves every value-type instantiation, so each field access, struct copy and virtual call goes
through runtime type information, which Rewind left as placeholders (__GetInstanceFieldDataPointer, __Memcpy,
__WriteInstanceFieldData, __call_indirect). Every method is re-lifted here as the typed generic C# its shared body
implements, read off the decompiled control flow with:
* field operands: `fields + 32 * i` is field i of TweenerCore in declaration order, the const counting (it is a
  literal field in metadata): 0 startValue, 1 endValue, 2 changeValue, 3 plugOptions, 4 getter, 5 setter,
  6 tweenPlugin, 7 _TxtCantChangeSequencedValues, 8 _colorType, 9 _color32Type
* plugin calls: method-table entry (offset - 312) / 16 of ABSTweenPlugin (dump.cs slots): 376 Reset, 392 SetFrom,
  408 SetFrom(fromValue..), 424 ConvertToStartValue, 440 SetRelativeEndValue, 456 SetChangeValue,
  472 GetSpeedBasedDuration, 488 EvaluateAndApply (+8 = the MethodInfo of a generic virtual call)
* the exception handlers Rewind did not reconstruct, read from the machine code (_analysis/tools/dtdis.py):
  DoStartup 0x52ED194: log "Tween startup failed ..." if Debugger.ShouldLogSafeModeCapturedError(),
  safeModeReport.Add(StartupFailure), return false; DoChangeEndValue 0x52E6EBC: log "Target or field is
  missing/null ...", TweenManager.Despawn(t), safeModeReport.Add(TargetOrFieldMissing), return null;
  TweenerCore.ApplyTween 0x7B5A218: the same log, Add(TargetOrFieldMissing), return true; TweenerCore.Validate:
  return false. ApplyTween's update position (lost vector code): isInverted ^ useInversePosition ? duration -
  position : position (fields 0x2D / 0xA0 / 0x104).
* Color32 -> Color conversions (NEON code in the machine code) are Unity's implicit operator.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = '// REPAIRED (port/REPAIRS.md #121)'
if not os.path.isdir(os.path.join(SRC, 'DOTween')):
    print('121: no DOTween in the tree'); sys.exit(0)
done = []


def relift(s, sig, body, tag):
    done.append(tag)
    return replace_method(s, sig, body)


# ------------------------------------------------------------------------------------------------------------------
P = os.path.join('DOTween', 'DG', 'Tweening', 'Core', 'TweenerCore_3.cs')
s = read(P)
s = s.replace(_resolve(s, _anchor('A1:26:1:0:26:9ea6bf8e7267440c:9ea6bf8e7267440ca660afcb:9ea6bf8e7267440ca660afcb')), '\t\tprivate Type _colorType = typeof(Color);', 1)  # anchor: 1 line(s) of TweenerCore_3.cs, TweenerCore
s = s.replace(_resolve(s, _anchor('A1:28:1:0:28:53d44fd6da3a3909:53d44fd6da3a3909d734be63:53d44fd6da3a3909d734be63')), '\t\tprivate Type _color32Type = typeof(Color32);', 1)  # anchor: 1 line(s) of TweenerCore_3.cs, TweenerCore
if _resolve(s, _anchor('A1:6:1:0:18:7d92dad20ad9de56:7d92dad20ad9de5603ac0f39:7d92dad20ad9de5603ac0f39')) not in s: s = s.replace('using System;\n', 'using System;\nusing UnityEngine;\n', 1)  # anchor: 1 line(s) of camjank.cs, ?
s = relift(s, r'internal TweenerCore\(\)', f'''		internal TweenerCore()
		{{
			{TAG}: _colorType / _color32Type are the field initializers
			typeofT1 = typeof(T1);
			typeofT2 = typeof(T2);
			typeofTPlugOptions = typeof(TPlugOptions);
			tweenType = TweenType.Tweener;
			Reset();
		}}
''', 'ctor')


def change_object(name, valname, call, extra_args):
    return f'''		public override Tweener {name}(object {valname}, float newDuration = -1f{', bool snapStartValue = false' if 'snap' in extra_args else ''})
		{{
			{TAG}
			if (isSequenced)
			{{
				Debugger.LogError("You cannot change the values of a tween contained inside a Sequence", this);
				return this;
			}}
			Type type = {valname}.GetType();
			bool isColor32ToColor;
			if (!ValidateChangeValueType(type, out isColor32ToColor))
			{{
				Debugger.LogError("{name}: incorrect {valname} type (is " + type + ", should be " + typeofT2 + ")", this);
				return this;
			}}
			if (isColor32ToColor)
			{{
				return Tweener.{call}(this, (T2)(object)(Color)(Color32){valname}, newDuration{extra_args});
			}}
			return Tweener.{call}(this, (T2){valname}, newDuration{extra_args});
		}}
'''


s = relift(s, r'public override Tweener ChangeStartValue\(object newStartValue, float newDuration = -1f\)',
           change_object('ChangeStartValue', 'newStartValue', 'DoChangeStartValue', ''), 'ChangeStartValue(object)')
s = relift(s, r'public override Tweener ChangeEndValue\(object newEndValue, float newDuration = -1f, bool snapStartValue = false\)',
           change_object('ChangeEndValue', 'newEndValue', 'DoChangeEndValue', ', snapStartValue'), 'ChangeEndValue(object)')
s = relift(s, r'public override Tweener ChangeValues\(object newStartValue, object newEndValue, float newDuration = -1f\)', f'''		public override Tweener ChangeValues(object newStartValue, object newEndValue, float newDuration = -1f)
		{{
			{TAG}
			if (isSequenced)
			{{
				Debugger.LogError("You cannot change the values of a tween contained inside a Sequence", this);
				return this;
			}}
			Type type = newStartValue.GetType();
			Type type2 = newEndValue.GetType();
			bool isColor32ToColor;
			if (!ValidateChangeValueType(type, out isColor32ToColor))
			{{
				Debugger.LogError("ChangeValues: incorrect value type (is " + type + ", should be " + typeofT2 + ")", this);
				return this;
			}}
			if (!ValidateChangeValueType(type2, out isColor32ToColor))
			{{
				Debugger.LogError("ChangeValues: incorrect value type (is " + type2 + ", should be " + typeofT2 + ")", this);
				return this;
			}}
			if (isColor32ToColor)
			{{
				return Tweener.DoChangeValues(this, (T2)(object)(Color)(Color32)newStartValue, (T2)(object)(Color)(Color32)newEndValue, newDuration);
			}}
			return Tweener.DoChangeValues(this, (T2)newStartValue, (T2)newEndValue, newDuration);
		}}
''', 'ChangeValues(object)')

SEQ = '''			if (isSequenced)
			{
				Debugger.LogError("You cannot change the values of a tween contained inside a Sequence", this);
				return this;
			}
'''
s = relift(s, r'public TweenerCore<T1, T2, TPlugOptions> ChangeStartValue\(T2 newStartValue, float newDuration = -1f\)', f'''		public TweenerCore<T1, T2, TPlugOptions> ChangeStartValue(T2 newStartValue, float newDuration = -1f)
		{{
			{TAG}
{SEQ}			return Tweener.DoChangeStartValue(this, newStartValue, newDuration);
		}}
''', 'ChangeStartValue(T2)')
s = relift(s, r'public TweenerCore<T1, T2, TPlugOptions> ChangeEndValue\(T2 newEndValue, bool snapStartValue\)', f'''		public TweenerCore<T1, T2, TPlugOptions> ChangeEndValue(T2 newEndValue, bool snapStartValue)
		{{
			{TAG}
			return ChangeEndValue(newEndValue, -1f, snapStartValue);
		}}
''', 'ChangeEndValue(T2, bool)')
s = relift(s, r'public TweenerCore<T1, T2, TPlugOptions> ChangeEndValue\(T2 newEndValue, float newDuration = -1f, bool snapStartValue = false\)', f'''		public TweenerCore<T1, T2, TPlugOptions> ChangeEndValue(T2 newEndValue, float newDuration = -1f, bool snapStartValue = false)
		{{
			{TAG}
{SEQ}			return Tweener.DoChangeEndValue(this, newEndValue, newDuration, snapStartValue);
		}}
''', 'ChangeEndValue(T2)')
s = relift(s, r'public TweenerCore<T1, T2, TPlugOptions> ChangeValues\(T2 newStartValue, T2 newEndValue, float newDuration = -1f\)', f'''		public TweenerCore<T1, T2, TPlugOptions> ChangeValues(T2 newStartValue, T2 newEndValue, float newDuration = -1f)
		{{
			{TAG}
{SEQ}			return Tweener.DoChangeValues(this, newStartValue, newEndValue, newDuration);
		}}
''', 'ChangeValues(T2)')
s = relift(s, r'internal override Tweener SetFrom\(bool relative\)', f'''		internal override Tweener SetFrom(bool relative)
		{{
			{TAG}
			tweenPlugin.SetFrom(this, relative);
			hasManuallySetStartValue = true;
			return this;
		}}
''', 'SetFrom(bool)')
s = relift(s, r'internal Tweener SetFrom\(T2 fromValue, bool setImmediately, bool relative\)', f'''		internal Tweener SetFrom(T2 fromValue, bool setImmediately, bool relative)
		{{
			{TAG}
			tweenPlugin.SetFrom(this, fromValue, setImmediately, relative);
			hasManuallySetStartValue = true;
			return this;
		}}
''', 'SetFrom(T2)')
s = relift(s, r'internal sealed override void Reset\(\)', f'''		internal sealed override void Reset()
		{{
			{TAG}
			base.Reset();
			if (tweenPlugin != null)
			{{
				tweenPlugin.Reset(this);
			}}
			plugOptions.Reset();
			getter = null;
			setter = null;
			hasManuallySetStartValue = false;
			isFromAllowed = true;
		}}
''', 'Reset')
s = relift(s, r'internal override bool Validate\(\)', f'''		internal override bool Validate()
		{{
			{TAG}
			try
			{{
				getter();
			}}
			catch (Exception)
			{{
				return false;
			}}
			return true;
		}}
''', 'Validate')
s = relift(s, r'private bool ValidateChangeValueType\(Type newType, out bool isColor32ToColor\)', f'''		private bool ValidateChangeValueType(Type newType, out bool isColor32ToColor)
		{{
			{TAG}
			if (newType == typeofT2)
			{{
				isColor32ToColor = false;
				return true;
			}}
			if (typeofT2 == _colorType && newType == _color32Type)
			{{
				isColor32ToColor = true;
				return true;
			}}
			isColor32ToColor = false;
			return false;
		}}
''', 'ValidateChangeValueType')
s = relift(s, r'internal override bool ApplyTween\(float prevPosition, int prevCompletedLoops, int newCompletedSteps, bool useInversePosition, UpdateMode updateMode, UpdateNotice updateNotice\)', f'''		internal override bool ApplyTween(float prevPosition, int prevCompletedLoops, int newCompletedSteps, bool useInversePosition, UpdateMode updateMode, UpdateNotice updateNotice)
		{{
			{TAG}
			if (isInverted)
			{{
				useInversePosition = !useInversePosition;
			}}
			float elapsed = (useInversePosition ? (duration - position) : position);
			if (DOTween.useSafeMode)
			{{
				try
				{{
					tweenPlugin.EvaluateAndApply(plugOptions, this, isRelative, getter, setter, elapsed, startValue, changeValue, duration, useInversePosition, newCompletedSteps, updateNotice);
				}}
				catch (Exception ex)
				{{
					if (Debugger.ShouldLogSafeModeCapturedError())
					{{
						Debugger.LogSafeModeCapturedError(string.Format("Target or field is missing/null ({{0}}) \\u25ba {{1}}\\n\\n{{2}}\\n\\n", ex.TargetSite, ex.Message, ex.StackTrace), this);
					}}
					DOTween.safeModeReport.Add(SafeModeReport.SafeModeReportType.TargetOrFieldMissing);
					return true;
				}}
			}}
			else
			{{
				tweenPlugin.EvaluateAndApply(plugOptions, this, isRelative, getter, setter, elapsed, startValue, changeValue, duration, useInversePosition, newCompletedSteps, updateNotice);
			}}
			return false;
		}}
''', 'ApplyTween')
write(P, s)

# ------------------------------------------------------------------------------------------------------------------
P = os.path.join('DOTween', 'DG', 'Tweening', 'Tweener.cs')
s = read(P)
old = _anchor('A1:22:2:0:36:d5cfa0d30d7f0dd3:bc1d31fab3d131e39f0be448:0bfe71c90a3cc82d009633b4')  # anchor: 2 line(s) of Tweener.cs, Tweener
if s.count(_resolve(s, old)) != 1: raise SystemExit('121: Tweener ctor artifact not found')
s = s.replace(_resolve(s, old), '')
done.append('Tweener ctor')
s = relift(s, r'internal static bool Setup<T1, T2, TPlugOptions>\(', f'''		internal static bool Setup<T1, T2, TPlugOptions>(TweenerCore<T1, T2, TPlugOptions> t, DOGetter<T1> getter, DOSetter<T1> setter, T2 endValue, float duration, ABSTweenPlugin<T1, T2, TPlugOptions> plugin = null) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			if (plugin != null)
			{{
				t.tweenPlugin = plugin;
			}}
			else
			{{
				if (t.tweenPlugin == null)
				{{
					t.tweenPlugin = PluginsManager.GetDefaultPlugin<T1, T2, TPlugOptions>();
				}}
				if (t.tweenPlugin == null)
				{{
					Debugger.LogError("No suitable plugin found for this type");
					return false;
				}}
			}}
			t.getter = getter;
			t.setter = setter;
			t.endValue = endValue;
			t.duration = duration;
			t.autoKill = DOTween.defaultAutoKill;
			t.isRecyclable = DOTween.defaultRecyclable;
			t.easeType = DOTween.defaultEaseType;
			t.easeOvershootOrAmplitude = DOTween.defaultEaseOvershootOrAmplitude;
			t.easePeriod = DOTween.defaultEasePeriod;
			t.loopType = DOTween.defaultLoopType;
			t.isPlaying = DOTween.defaultAutoPlay == AutoPlay.All || DOTween.defaultAutoPlay == AutoPlay.AutoPlayTweeners;
			return true;
		}}
''', 'Setup')
s = relift(s, r'internal static bool DoStartup<T1, T2, TPlugOptions>\(', f'''		internal static bool DoStartup<T1, T2, TPlugOptions>(TweenerCore<T1, T2, TPlugOptions> t) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			t.startupDone = true;
			if (t.specialStartupMode != SpecialStartupMode.None && !DOStartupSpecials(t))
			{{
				return false;
			}}
			if (!t.hasManuallySetStartValue)
			{{
				if (DOTween.useSafeMode)
				{{
					try
					{{
						if (t.isFrom)
						{{
							t.SetFrom(t.isRelative && !t.isBlendable);
							t.isRelative = false;
						}}
						else
						{{
							t.startValue = t.tweenPlugin.ConvertToStartValue(t, t.getter());
						}}
					}}
					catch (Exception ex)
					{{
						if (Debugger.ShouldLogSafeModeCapturedError())
						{{
							Debugger.LogSafeModeCapturedError(string.Format("Tween startup failed (NULL target/property - {{0}}): the tween will now be killed \\u25ba {{1}}", ex.TargetSite, ex.Message), t);
						}}
						DOTween.safeModeReport.Add(SafeModeReport.SafeModeReportType.StartupFailure);
						return false;
					}}
				}}
				else if (t.isFrom)
				{{
					t.SetFrom(t.isRelative && !t.isBlendable);
					t.isRelative = false;
				}}
				else
				{{
					t.startValue = t.tweenPlugin.ConvertToStartValue(t, t.getter());
				}}
			}}
			if (t.isRelative)
			{{
				t.tweenPlugin.SetRelativeEndValue(t);
			}}
			t.tweenPlugin.SetChangeValue(t);
			DOStartupDurationBased(t);
			if (t.duration <= 0f)
			{{
				t.easeType = Ease.INTERNAL_Zero;
			}}
			return true;
		}}
''', 'DoStartup')
s = relift(s, r'internal static TweenerCore<T1, T2, TPlugOptions> DoChangeStartValue<T1, T2, TPlugOptions>\(', f'''		internal static TweenerCore<T1, T2, TPlugOptions> DoChangeStartValue<T1, T2, TPlugOptions>(TweenerCore<T1, T2, TPlugOptions> t, T2 newStartValue, float newDuration) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			t.hasManuallySetStartValue = true;
			t.startValue = newStartValue;
			if (t.startupDone)
			{{
				if (t.specialStartupMode != SpecialStartupMode.None && !DOStartupSpecials(t))
				{{
					return null;
				}}
				t.tweenPlugin.SetChangeValue(t);
			}}
			if (newDuration > 0f)
			{{
				t.duration = newDuration;
				if (t.startupDone)
				{{
					DOStartupDurationBased(t);
				}}
			}}
			Tween.DoGoto(t, 0f, 0, UpdateMode.IgnoreOnUpdate);
			return t;
		}}
''', 'DoChangeStartValue')
s = relift(s, r'internal static TweenerCore<T1, T2, TPlugOptions> DoChangeEndValue<T1, T2, TPlugOptions>\(', f'''		internal static TweenerCore<T1, T2, TPlugOptions> DoChangeEndValue<T1, T2, TPlugOptions>(TweenerCore<T1, T2, TPlugOptions> t, T2 newEndValue, float newDuration, bool snapStartValue) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			t.endValue = newEndValue;
			t.isRelative = false;
			if (t.startupDone)
			{{
				if (t.specialStartupMode != SpecialStartupMode.None && !DOStartupSpecials(t))
				{{
					return null;
				}}
				if (snapStartValue)
				{{
					if (DOTween.useSafeMode)
					{{
						try
						{{
							t.startValue = t.tweenPlugin.ConvertToStartValue(t, t.getter());
						}}
						catch (Exception ex)
						{{
							if (Debugger.ShouldLogSafeModeCapturedError())
							{{
								Debugger.LogSafeModeCapturedError(string.Format("Target or field is missing/null ({{0}}) \\u25ba {{1}}\\n\\n{{2}}\\n\\n", ex.TargetSite, ex.Message, ex.StackTrace), t);
							}}
							TweenManager.Despawn(t);
							DOTween.safeModeReport.Add(SafeModeReport.SafeModeReportType.TargetOrFieldMissing);
							return null;
						}}
					}}
					else
					{{
						t.startValue = t.tweenPlugin.ConvertToStartValue(t, t.getter());
					}}
				}}
				t.tweenPlugin.SetChangeValue(t);
			}}
			if (newDuration > 0f)
			{{
				t.duration = newDuration;
				if (t.startupDone)
				{{
					DOStartupDurationBased(t);
				}}
			}}
			Tween.DoGoto(t, 0f, 0, UpdateMode.IgnoreOnUpdate);
			return t;
		}}
''', 'DoChangeEndValue')
s = relift(s, r'internal static TweenerCore<T1, T2, TPlugOptions> DoChangeValues<T1, T2, TPlugOptions>\(', f'''		internal static TweenerCore<T1, T2, TPlugOptions> DoChangeValues<T1, T2, TPlugOptions>(TweenerCore<T1, T2, TPlugOptions> t, T2 newStartValue, T2 newEndValue, float newDuration) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			t.isFrom = false;
			t.hasManuallySetStartValue = true;
			t.isRelative = false;
			t.startValue = newStartValue;
			t.endValue = newEndValue;
			if (t.startupDone)
			{{
				if (t.specialStartupMode != SpecialStartupMode.None && !DOStartupSpecials(t))
				{{
					return null;
				}}
				t.tweenPlugin.SetChangeValue(t);
			}}
			if (newDuration > 0f)
			{{
				t.duration = newDuration;
				if (t.startupDone)
				{{
					DOStartupDurationBased(t);
				}}
			}}
			Tween.DoGoto(t, 0f, 0, UpdateMode.IgnoreOnUpdate);
			return t;
		}}
''', 'DoChangeValues')
s = relift(s, r'private static void DOStartupDurationBased<T1, T2, TPlugOptions>\(', f'''		private static void DOStartupDurationBased<T1, T2, TPlugOptions>(TweenerCore<T1, T2, TPlugOptions> t) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			if (t.isSpeedBased)
			{{
				t.duration = t.tweenPlugin.GetSpeedBasedDuration(t.plugOptions, t.duration, t.changeValue);
			}}
			t.fullDuration = ((t.loops < 0) ? float.PositiveInfinity : (t.duration * (float)t.loops));
		}}
''', 'DOStartupDurationBased')
write(P, s)

left = 0
for rel in (os.path.join('DOTween', 'DG', 'Tweening', 'Core', 'TweenerCore_3.cs'), os.path.join('DOTween', 'DG', 'Tweening', 'Tweener.cs')):
    left += len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference)', read(rel)))
print(f'121: DOTween generic core: {len(done)} methods re-lifted; placeholders left in TweenerCore / Tweener: {left}')
