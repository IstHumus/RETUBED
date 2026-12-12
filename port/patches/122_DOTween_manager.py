"""DOTween (recovered from the game): TweenManager and the DOTween entry points (see port/REPAIRS.md #122). RUNTIME.

* `__undefined()` around TweenManager's static accesses is IL2CPP's inline class-init check (klass->cctor_finished at
  +0xE4, then il2cpp_runtime_class_init; DespawnAll 0x4B63424): no C# meaning. The empty ifs go; a value chosen by it
  (Despawn's pool array, ReorganizeActiveTweens' two equivalent orders) is the static re-read.
* FilteredOperation (0x4B6526C) re-lifted from the machine code: the id kind is resolved once for TargetOrId /
  TargetAndId; AllExceptTargetsOrIds sets useStringId / useIntId as it meets string / int entries and they stay set for
  the following tweens (the shared locals); the operation switch is the 13-entry byte jump table at 0x1A1134C:
  Complete and Goto ForceInit a tween whose startup is not done, Complete counts only auto-killed tweens when
  optionalBool, Goto and Restart count every tween, the others count a true result; DOGetter (4) matches nothing.
* DOTween.To(plugin, ...) tail-calls ApplyTo(getter, setter, endValue, duration, plugin) (To<Color2..> 0x5E04788);
  ApplyTo = InitCheck, TweenManager.GetTweener, Tweener.Setup, Despawn + null when Setup fails (0x5E0318C ...).
* CompleteAll / Complete: optionalFloat is withCallbacks ? 1 : 0 (the bool -> float conversion).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC

TAG = '// REPAIRED (port/REPAIRS.md #122)'
if not os.path.isdir(os.path.join(SRC, 'DOTween')):
    print('122: no DOTween in the tree'); sys.exit(0)

UNDEF = '__Rewind.Opaque<int>("__undefined()")'
NOTE_UNDEF = '__Rewind.Note("1 part(s) of this method were not recovered: native operation left in the code (undefined)");'

# ------------------------------------------------------------------------------------------------------------------
P = os.path.join('DOTween', 'DG', 'Tweening', 'Core', 'TweenManager.cs')
s = read(P)
s, n_empty = re.subn(r'\n\t+if \(' + re.escape(UNDEF) + r' == 0\)\n\t+\{\n\t+\}', '', s)
old = f'Tween[] array = (({UNDEF} != 0) ? pooledTweeners : _pooledTweeners);'
if s.count(old) != 1: raise SystemExit('122: Despawn pool-array choice not found')
s = s.replace(old, 'Tween[] array = _pooledTweeners;')
m = re.search(r'\n(\t+)if \(' + re.escape(UNDEF) + r' != 0\)\n\t+\{\n(?:.*\n)*?\1\}\n\1else\n\1\{\n((?:.*\n)*?)\1\}\n', s)
if not m or 'tween.activeId = ' not in m.group(0): raise SystemExit('122: ReorganizeActiveTweens choice not found')
body = re.sub(r'(?m)^\t', '', m.group(2))   # the else branch, one level out
s = s[:m.start()] + '\n' + body + s[m.end():]
n_notes = s.count(NOTE_UNDEF)
s = re.sub(r'\n\t+' + re.escape(NOTE_UNDEF), '', s)

s = replace_method(s, r'internal static int FilteredOperation\(OperationType operationType, FilterType filterType, object id, bool optionalBool, float optionalFloat, object optionalObj = null, object\[\] optionalArray = null\)', f'''		internal static int FilteredOperation(OperationType operationType, FilterType filterType, object id, bool optionalBool, float optionalFloat, object optionalObj = null, object[] optionalArray = null)
		{{
			{TAG}: re-lifted from the machine code (0x4B6526C)
			int totInvolved = 0;
			bool hasDespawned = false;
			int optionalArrayLen = ((optionalArray != null) ? optionalArray.Length : 0);
			bool useStringId = false;
			string stringId = null;
			bool useIntId = false;
			int intId = 0;
			switch (filterType)
			{{
			case FilterType.TargetOrId:
			case FilterType.TargetAndId:
				if (id is string)
				{{
					useStringId = true;
					stringId = (string)id;
				}}
				else if (id is int)
				{{
					useIntId = true;
					intId = (int)id;
				}}
				break;
			}}
			for (int i = _maxActiveLookupId; i > -1; i--)
			{{
				Tween t = _activeTweens[i];
				if (t == null || !t.active)
				{{
					continue;
				}}
				bool isFilterCompliant = false;
				switch (filterType)
				{{
				case FilterType.All:
					isFilterCompliant = true;
					break;
				case FilterType.TargetOrId:
					if (useStringId)
					{{
						isFilterCompliant = t.stringId != null && t.stringId == stringId;
					}}
					else if (useIntId)
					{{
						isFilterCompliant = t.intId == intId;
					}}
					else
					{{
						isFilterCompliant = (t.id != null && id.Equals(t.id)) || (t.target != null && id.Equals(t.target));
					}}
					break;
				case FilterType.TargetAndId:
					if (useStringId)
					{{
						isFilterCompliant = t.target != null && t.stringId == stringId && optionalObj != null && optionalObj.Equals(t.target);
					}}
					else if (useIntId)
					{{
						isFilterCompliant = t.target != null && optionalObj != null && t.intId == intId && optionalObj.Equals(t.target);
					}}
					else
					{{
						isFilterCompliant = t.id != null && optionalObj != null && t.target != null && id.Equals(t.id) && optionalObj.Equals(t.target);
					}}
					break;
				case FilterType.AllExceptTargetsOrIds:
					isFilterCompliant = true;
					for (int c = 0; c < optionalArrayLen; c++)
					{{
						object objId = optionalArray[c];
						if (objId is string)
						{{
							useStringId = true;
							stringId = (string)objId;
						}}
						else if (objId is int)
						{{
							useIntId = true;
							intId = (int)objId;
						}}
						if ((useStringId && t.stringId == stringId) || (useIntId && t.intId == intId) || (t.id != null && objId.Equals(t.id)) || (t.target != null && objId.Equals(t.target)))
						{{
							isFilterCompliant = false;
							break;
						}}
					}}
					break;
				}}
				if (!isFilterCompliant)
				{{
					continue;
				}}
				switch (operationType)
				{{
				case OperationType.Despawn:
					totInvolved++;
					t.active = false;
					if (!isUpdateLoop)
					{{
						Despawn(t, modifyActiveLists: false);
						hasDespawned = true;
						_KillList.Add(t);
					}}
					break;
				case OperationType.Complete:
				{{
					bool hasAutoKill = t.autoKill;
					if (!t.startupDone)
					{{
						ForceInit(t);
					}}
					if (!Complete(t, modifyActiveLists: false, (optionalFloat > 0f) ? UpdateMode.Update : UpdateMode.Goto))
					{{
						break;
					}}
					totInvolved += ((!optionalBool) ? 1 : (hasAutoKill ? 1 : 0));
					if (hasAutoKill)
					{{
						if (isUpdateLoop)
						{{
							t.active = false;
						}}
						else
						{{
							hasDespawned = true;
							_KillList.Add(t);
						}}
					}}
					break;
				}}
				case OperationType.Flip:
					if (Flip(t))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.Goto:
					if (!t.startupDone)
					{{
						ForceInit(t);
					}}
					Goto(t, optionalFloat, optionalBool);
					totInvolved++;
					break;
				case OperationType.Pause:
					if (Pause(t))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.Play:
					if (Play(t))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.PlayBackwards:
					if (PlayBackwards(t))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.PlayForward:
					if (PlayForward(t))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.Restart:
					if (Restart(t, optionalBool, optionalFloat))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.Rewind:
					if (Rewind(t, optionalBool))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.SmoothRewind:
					if (SmoothRewind(t))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.TogglePause:
					if (TogglePause(t))
					{{
						totInvolved++;
					}}
					break;
				case OperationType.IsTweening:
					if ((!t.isComplete || !t.autoKill) && (!optionalBool || t.isPlaying))
					{{
						totInvolved++;
					}}
					break;
				}}
			}}
			if (hasDespawned)
			{{
				for (int j = _KillList.Count - 1; j > -1; j--)
				{{
					Tween tween = _KillList[j];
					if (tween.activeId != -1)
					{{
						RemoveActiveTween(tween);
					}}
				}}
				_KillList.Clear();
			}}
			return totInvolved;
		}}
''')
write(P, s)
print(f'122: TweenManager: {n_empty} class-init checks dropped, {n_notes} notes, FilteredOperation re-lifted')

# ------------------------------------------------------------------------------------------------------------------
P = os.path.join('DOTween', 'DG', 'Tweening', 'DOTween.cs')
s = read(P)
n = s.count('(float)withCallbacks')
if n != 2: raise SystemExit(f'122: (float)withCallbacks x{n}')
s = s.replace('(float)withCallbacks', '(withCallbacks ? 1f : 0f)')
s = replace_method(s, r'public static TweenerCore<T1, T2, TPlugOptions> To<T1, T2, TPlugOptions>\(ABSTweenPlugin<T1, T2, TPlugOptions> plugin,', f'''		public static TweenerCore<T1, T2, TPlugOptions> To<T1, T2, TPlugOptions>(ABSTweenPlugin<T1, T2, TPlugOptions> plugin, DOGetter<T1> getter, DOSetter<T1> setter, T2 endValue, float duration) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			return ApplyTo(getter, setter, endValue, duration, plugin);
		}}
''')
s = replace_method(s, r'private static TweenerCore<T1, T2, TPlugOptions> ApplyTo<T1, T2, TPlugOptions>\(', f'''		private static TweenerCore<T1, T2, TPlugOptions> ApplyTo<T1, T2, TPlugOptions>(DOGetter<T1> getter, DOSetter<T1> setter, T2 endValue, float duration, ABSTweenPlugin<T1, T2, TPlugOptions> plugin = null) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			InitCheck();
			TweenerCore<T1, T2, TPlugOptions> tweener = TweenManager.GetTweener<T1, T2, TPlugOptions>();
			if (!Tweener.Setup(tweener, getter, setter, endValue, duration, plugin))
			{{
				TweenManager.Despawn(tweener);
				return null;
			}}
			return tweener;
		}}
''')
s = replace_method(s, r'private static TweenerCore<Vector3, Vector3\[\], Vector3ArrayOptions> Shake\(DOGetter<Vector3> getter, DOSetter<Vector3> setter, float duration, Vector3 strength,', f"""		private static TweenerCore<Vector3, Vector3[], Vector3ArrayOptions> Shake(DOGetter<Vector3> getter, DOSetter<Vector3> setter, float duration, Vector3 strength, int vibrato, float randomness, bool ignoreZAxis, bool vectorBased, bool fadeOut, ShakeRandomnessMode randomnessMode)
		{{
			{TAG}: re-lifted from the machine code (0x4B2DFB4); Unity's Vector3 / Quaternion members were inlined there
			float shakeMagnitude = (vectorBased ? strength.magnitude : strength.x);
			float iterations = (float)vibrato * duration;
			// IL2CPP's float -> int on ARM64: fcvtzs saturates (NaN -> 0), and +infinity is mapped to the minimum
			int totIterations = ((iterations == float.PositiveInfinity) ? 2 : Math.Max(2, (iterations >= 2.1474836E+09f) ? int.MaxValue : (float.IsNaN(iterations) ? 0 : (int)iterations)));
			float decayXTween = shakeMagnitude / (float)totIterations;
			float[] tDurations = new float[totIterations];
			float sum = 0f;
			for (int i = 0; i < totIterations; i++)
			{{
				float iterationPerc = (float)(i + 1) / (float)totIterations;
				float tDuration = (fadeOut ? (duration * iterationPerc) : (duration / (float)totIterations));
				sum += tDuration;
				tDurations[i] = tDuration;
			}}
			float tDurationMultiplier = duration / sum;
			for (int j = 0; j < totIterations; j++)
			{{
				tDurations[j] = tDurations[j] * tDurationMultiplier;
			}}
			float ang = UnityEngine.Random.Range(0f, 360f);
			Vector3[] tos = new Vector3[totIterations];
			for (int k = 0; k < totIterations; k++)
			{{
				if (k < totIterations - 1)
				{{
					Quaternion rndQuaternion = Quaternion.identity;
					if (randomnessMode == ShakeRandomnessMode.Harmonic)
					{{
						if (k > 0)
						{{
							ang = ang - 180f + UnityEngine.Random.Range(0f, randomness);
						}}
						if (vectorBased || !ignoreZAxis)
						{{
							rndQuaternion = Quaternion.AngleAxis(UnityEngine.Random.Range(0f, randomness), Vector3.up);
						}}
					}}
					else
					{{
						if (k > 0)
						{{
							ang = ang - 180f + UnityEngine.Random.Range(0f - randomness, randomness);
						}}
						if (vectorBased || !ignoreZAxis)
						{{
							rndQuaternion = Quaternion.AngleAxis(UnityEngine.Random.Range(0f - randomness, randomness), Vector3.up);
						}}
					}}
					if (vectorBased)
					{{
						Vector3 to = rndQuaternion * DOTweenUtils.Vector3FromAngle(ang, shakeMagnitude);
						to.x = Vector3.ClampMagnitude(to, strength.x).x;
						to.y = Vector3.ClampMagnitude(to, strength.y).y;
						to.z = Vector3.ClampMagnitude(to, strength.z).z;
						to = to.normalized * shakeMagnitude;
						tos[k] = to;
						if (fadeOut)
						{{
							shakeMagnitude -= decayXTween;
						}}
						strength = Vector3.ClampMagnitude(strength, shakeMagnitude);
					}}
					else
					{{
						if (ignoreZAxis)
						{{
							tos[k] = DOTweenUtils.Vector3FromAngle(ang, shakeMagnitude);
						}}
						else
						{{
							tos[k] = rndQuaternion * DOTweenUtils.Vector3FromAngle(ang, shakeMagnitude);
						}}
						if (fadeOut)
						{{
							shakeMagnitude -= decayXTween;
						}}
					}}
				}}
				else
				{{
					tos[k] = Vector3.zero;
				}}
			}}
			return ToArray(getter, setter, tos, tDurations).NoFrom().SetSpecialStartupMode(SpecialStartupMode.SetShake);
		}}
""")
write(P, s)
print('122: DOTween: To / ApplyTo / Shake re-lifted, Complete(All) withCallbacks')
