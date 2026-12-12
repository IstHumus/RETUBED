"""DOTween (recovered from the game): tween plugins and Tween.Reset (see port/REPAIRS.md #123). RUNTIME. After 099.

IL2CPP inlined Unity's Vector / Quaternion / Mathf members into DOTween's plugins; Rewind printed the inlined bodies
(Quaternion.Internal_ToEulerRad + Internal_MakePositive = .eulerAngles, Internal_FromEulerRad(v * Deg2Rad) =
Quaternion.Euler(v), the four-line quaternion products = operator *, Math.Round's truncate / +-0.5 / even dance =
Math.Round) and lost the vector parts it could not type (an 8-byte Vector3, the snapping bool inside VectorOptions).
Each method is re-lifted as the calls the inlined code implements, in the same operand order, so the arithmetic is the
same; read off the decompiled control flow and the machine code (_analysis/tools/dtdis.py):
* Vector2/3/4Plugin.EvaluateAndApply: incremental loops (own, then the parent Sequence's), ease, then the
  axis-constrained component(s) from a getter() read or all components, Math.Round each when options.snapping.
* QuaternionPlugin: SetFrom / SetFrom(fromValue) / ConvertToStartValue / EvaluateAndApply (rotate modes Fast,
  FastBeyond360, WorldAxisAdd = rot * Inverse(rot) * Euler(v) * rot, LocalAxisAdd = rot * Euler(v)).
* SpecialPluginsUtils.SetLookAt (0x4B55B78): target as Transform (null / other -> NullReferenceException), towards =
  endValue - position with the constrained axis zeroed, LookRotation(towards, up).eulerAngles.
* PureQuaternionPlugin.GetSpeedBasedDuration: changeValue.eulerAngles.magnitude / unitsXSecond.
* PureQuaternionPlugin.EvaluateAndApply: Slerp(startValue, changeValue, ease) (read through two adjacent longs).
* Tween.Reset: the 4-byte store at +0xFF merges creationLocked / startupDone / playedOnce = false (0x100..0x102).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #123)'
if not os.path.isdir(os.path.join(SRC, 'DOTween')):
    print('123: no DOTween in the tree'); sys.exit(0)
PL = os.path.join('DOTween', 'DG', 'Tweening', 'Plugins')
done = []

INCR = '''			if (t.loopType == LoopType.Incremental)
			{{
				startValue += changeValue * (float)(t.isComplete ? (t.completedLoops - 1) : t.completedLoops);
			}}
			if (t.isSequenced && t.sequenceParent.loopType == LoopType.Incremental)
			{{
				startValue += changeValue * (float)((t.loopType == LoopType.Incremental) ? t.loops : 1) * (float)(t.sequenceParent.isComplete ? (t.sequenceParent.completedLoops - 1) : t.sequenceParent.completedLoops);
			}}
			float easeVal = EaseManager.Evaluate(t.easeType, t.customEase, elapsed, duration, t.easeOvershootOrAmplitude, t.easePeriod);
'''


def vector_plugin(cls, vt, comps):
    axis_cases = ''
    for c in comps:
        axis_cases += f'''			case AxisConstraint.{c.upper()}:
			{{
				{vt} res = getter();
				res.{c} = startValue.{c} + changeValue.{c} * easeVal;
				if (options.snapping)
				{{
					res.{c} = (float)Math.Round(res.{c});
				}}
				setter(res);
				break;
			}}
'''
    adds = ''.join(f'				startValue.{c} += changeValue.{c} * easeVal;\n' for c in comps)
    rounds = ''.join(f'					startValue.{c} = (float)Math.Round(startValue.{c});\n' for c in comps)
    sig = f'public override void EvaluateAndApply(VectorOptions options, Tween t, bool isRelative, DOGetter<{vt}> getter, DOSetter<{vt}> setter, float elapsed, {vt} startValue, {vt} changeValue, float duration, bool usingInversePosition, int newCompletedSteps, UpdateNotice updateNotice)'
    body = f'''		{sig}
		{{
			{TAG}
{INCR.format()}			switch (options.axisConstraint)
			{{
{axis_cases}			default:
{adds}				if (options.snapping)
				{{
{rounds}				}}
				setter(startValue);
				break;
			}}
		}}
'''
    P = os.path.join(PL, cls + '.cs')
    s = read(P)
    s = replace_method(s, re.escape(sig), body)
    if _resolve(s, _anchor('A1:1:1:0:13:f622329f717c750f:f622329f717c750ffc8fe0c4:f622329f717c750ffc8fe0c4')) not in s: s = 'using System;\n' + s  # anchor: 1 line(s) of GraphicsSetter.cs, ?
    write(P, s)
    done.append(cls + '.EvaluateAndApply')


vector_plugin('Vector2Plugin', 'Vector2', ['x', 'y'])
vector_plugin('Vector3Plugin', 'Vector3', ['x', 'y', 'z'])
vector_plugin('Vector4Plugin', 'Vector4', ['x', 'y', 'z', 'w'])

# ------------------------------------------------------------------------------------------------------------------
P = os.path.join(PL, 'QuaternionPlugin.cs')
s = read(P)
TC = 'TweenerCore<Quaternion, Vector3, QuaternionOptions>'
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:18:1:2:100:b6d990746e5cdc55:b6d990746e5cdc558c65f1cc:da081b1b46baff90a4989d63'))), f'''		public override void SetFrom({TC} t, bool isRelative)
		{{
			{TAG}
			Vector3 prevEndVal = t.endValue;
			t.endValue = t.getter().eulerAngles;
			if (t.plugOptions.rotateMode == RotateMode.FastBeyond360)
			{{
				t.startValue = GetEulerValForCalculations(t, prevEndVal + t.endValue, t.endValue);
			}}
			else if (t.plugOptions.rotateMode == RotateMode.Fast && !t.isRelative)
			{{
				t.startValue = GetEulerValForCalculations(t, prevEndVal, t.endValue);
			}}
			else
			{{
				Quaternion rot = t.getter();
				if (t.plugOptions.rotateMode == RotateMode.WorldAxisAdd)
				{{
					t.startValue = (rot * Quaternion.Inverse(rot) * Quaternion.Euler(prevEndVal) * rot).eulerAngles;
				}}
				else
				{{
					t.startValue = (rot * Quaternion.Euler(prevEndVal)).eulerAngles;
				}}
				t.endValue = -prevEndVal;
			}}
			t.setter(Quaternion.Euler(t.startValue));
		}}
''')  # anchor: 1 line(s) of QuaternionPlugin.cs, QuaternionPlugin.SetFrom
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:123:1:2:147:41d688e6149d0a35:41d688e6149d0a353077c4c0:6afe4da77760b2ad3b5cabc9'))), f'''		public override void SetFrom({TC} t, Vector3 fromValue, bool setImmediately, bool isRelative)
		{{
			{TAG}
			if (isRelative)
			{{
				Vector3 currVal = t.getter().eulerAngles;
				fromValue += currVal;
				t.endValue = currVal + t.endValue;
			}}
			t.startValue = GetEulerValForCalculations(t, fromValue, t.endValue);
			if (setImmediately)
			{{
				t.setter(Quaternion.Euler(fromValue));
			}}
		}}
''')  # anchor: 1 line(s) of QuaternionPlugin.cs, QuaternionPlugin.SetFrom
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:181:1:2:116:0a2b9c5ac372bfeb:0a2b9c5ac372bfeb5a1cdd87:3ac60cb38505225553365bd2'))), f'''		public override Vector3 ConvertToStartValue({TC} t, Quaternion value)
		{{
			{TAG}
			return value.eulerAngles;
		}}
''')  # anchor: 1 line(s) of QuaternionPlugin.cs, QuaternionPlugin.ConvertToStartValue
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:298:1:2:80:d8a0f2cb78de7a33:d8a0f2cb78de7a33873d324b:14a8eb471964c6ca1d14ae75'))), f'''		public override void EvaluateAndApply(QuaternionOptions options, Tween t, bool isRelative, DOGetter<Quaternion> getter, DOSetter<Quaternion> setter, float elapsed, Vector3 startValue, Vector3 changeValue, float duration, bool usingInversePosition, int newCompletedSteps, UpdateNotice updateNotice)
		{{
			{TAG}
			if (options.dynamicLookAt)
			{{
				{TC} lookAt = ({TC})t;
				lookAt.endValue = options.dynamicLookAtWorldPosition;
				SpecialPluginsUtils.SetLookAt(lookAt);
				SetChangeValue(lookAt);
				changeValue = lookAt.changeValue;
			}}
			Vector3 endValue = startValue;
			if (t.loopType == LoopType.Incremental)
			{{
				endValue += changeValue * (float)(t.isComplete ? (t.completedLoops - 1) : t.completedLoops);
			}}
			if (t.isSequenced && t.sequenceParent.loopType == LoopType.Incremental)
			{{
				endValue += changeValue * (float)((t.loopType == LoopType.Incremental) ? t.loops : 1) * (float)(t.sequenceParent.isComplete ? (t.sequenceParent.completedLoops - 1) : t.sequenceParent.completedLoops);
			}}
			float easeVal = EaseManager.Evaluate(t.easeType, t.customEase, elapsed, duration, t.easeOvershootOrAmplitude, t.easePeriod);
			switch (options.rotateMode)
			{{
			case RotateMode.WorldAxisAdd:
			case RotateMode.LocalAxisAdd:
			{{
				Quaternion startRot = Quaternion.Euler(startValue);
				Vector3 addVal = changeValue * easeVal;
				if (options.rotateMode == RotateMode.WorldAxisAdd)
				{{
					setter(startRot * Quaternion.Inverse(startRot) * Quaternion.Euler(addVal) * startRot);
				}}
				else
				{{
					setter(startRot * Quaternion.Euler(addVal));
				}}
				break;
			}}
			default:
				setter(Quaternion.Euler(endValue.x + changeValue.x * easeVal, endValue.y + changeValue.y * easeVal, endValue.z + changeValue.z * easeVal));
				break;
			}}
		}}
''')  # anchor: 1 line(s) of QuaternionPlugin.cs, QuaternionPlugin.EvaluateAndApply
write(P, s)
done += ['QuaternionPlugin.SetFrom x2', 'QuaternionPlugin.ConvertToStartValue', 'QuaternionPlugin.EvaluateAndApply']

P = os.path.join('DOTween', 'DG', 'Tweening', 'CustomPlugins', 'PureQuaternionPlugin.cs')
s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:146:1:2:106:2a835b88efe71a51:2a835b88efe71a51fa44de33:22c91f7a3a2b6114beb962da'))), f'''		public override float GetSpeedBasedDuration(NoOptions options, float unitsXSecond, Quaternion changeValue)
		{{
			{TAG}
			return changeValue.eulerAngles.magnitude / unitsXSecond;
		}}
''')  # anchor: 1 line(s) of PureQuaternionPlugin.cs, PureQuaternionPlugin.GetSpeedBasedDuration
write(P, s)
done.append('PureQuaternionPlugin.GetSpeedBasedDuration')
P = os.path.join('DOTween', 'DG', 'Tweening', 'CustomPlugins', 'PureQuaternionPlugin.cs')
s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:159:1:2:118:c514be8e8ecbfae6:c514be8e8ecbfae6b180e1bc:bbafca8b203939767c4096e6'))), f"""		public override void EvaluateAndApply(NoOptions options, Tween t, bool isRelative, DOGetter<Quaternion> getter, DOSetter<Quaternion> setter, float elapsed, Quaternion startValue, Quaternion changeValue, float duration, bool usingInversePosition, int newCompletedSteps, UpdateNotice updateNotice)
		{{
			{TAG}: Slerp(startValue, changeValue) (was read through pairs of longs the JIT need not keep adjacent)
			float easeVal = EaseManager.Evaluate(t.easeType, t.customEase, elapsed, duration, t.easeOvershootOrAmplitude, t.easePeriod);
			setter(Quaternion.Slerp(startValue, changeValue, easeVal));
		}}
""")  # anchor: 1 line(s) of PureQuaternionPlugin.cs, PureQuaternionPlugin.EvaluateAndApply
write(P, s)
done.append('PureQuaternionPlugin.EvaluateAndApply')

P = os.path.join(PL, 'Core', 'SpecialPluginsUtils.cs')
s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:11:1:2:92:46b1d2ac0c1e606e:46b1d2ac0c1e606eab90fc33:5847444921cb6cec3a753655'))), f'''		internal static bool SetLookAt({TC} t)
		{{
			{TAG}: re-lifted from the machine code (0x4B55B78)
			Transform trans = t.target as Transform;
			Vector3 towards = t.endValue;
			towards -= trans.position;
			switch (t.plugOptions.axisConstraint)
			{{
			case AxisConstraint.X:
				towards.x = 0f;
				break;
			case AxisConstraint.Y:
				towards.y = 0f;
				break;
			case AxisConstraint.Z:
				towards.z = 0f;
				break;
			}}
			t.endValue = Quaternion.LookRotation(towards, t.plugOptions.up).eulerAngles;
			return true;
		}}
''')  # anchor: 1 line(s) of SpecialPluginsUtils.cs, SpecialPluginsUtils.SetLookAt
write(P, s)
done.append('SpecialPluginsUtils.SetLookAt')

# ------------------------------------------------------------------------------------------------------------------
P = os.path.join('DOTween', 'DG', 'Tweening', 'Tween.cs')
s = read(P)
old = _anchor('A1:165:2:0:85:b43fc2ffb6de1226:386993ae0e025c85830528c1:db06b7e2f66a93cbe591e2ff')  # anchor: 2 line(s) of Tween.cs, Tween.Reset
if s.count(_resolve(s, old)) != 1: raise SystemExit('123: Tween.Reset merged store not found')
s = s.replace(_resolve(s, old), '\t\t\tcreationLocked = false;\n\t\t\tstartupDone = false;\n\t\t\tplayedOnce = false;\n')
s = re.sub(r'\n\t+__Rewind\.Note\("3 part\(s\) of this method were not recovered: store: offset 0xFF is inside field specialStartupMode[^\n]*', '', s)
write(P, s)
done.append('Tween.Reset')
# ------------------------------------------------------------------------------------------------------------------
P = os.path.join(PL, 'Color2Plugin.cs')
s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:198:1:2:110:48481280f66193b4:48481280f66193b43da68338:3967f0d860fa20e6d85a5e84'))), f"""		public override void EvaluateAndApply(ColorOptions options, Tween t, bool isRelative, DOGetter<Color2> getter, DOSetter<Color2> setter, float elapsed, Color2 startValue, Color2 changeValue, float duration, bool usingInversePosition, int newCompletedSteps, UpdateNotice updateNotice)
		{{
			{TAG}: re-lifted from the machine code (0x4B50F60)
{INCR.format()}			if (!options.alphaOnly)
			{{
				startValue.ca.r += changeValue.ca.r * easeVal;
				startValue.ca.g += changeValue.ca.g * easeVal;
				startValue.ca.b += changeValue.ca.b * easeVal;
				startValue.ca.a += changeValue.ca.a * easeVal;
				startValue.cb.r += changeValue.cb.r * easeVal;
				startValue.cb.g += changeValue.cb.g * easeVal;
				startValue.cb.b += changeValue.cb.b * easeVal;
				startValue.cb.a += changeValue.cb.a * easeVal;
				setter(startValue);
			}}
			else
			{{
				Color2 res = getter();
				res.ca.a = startValue.ca.a + changeValue.ca.a * easeVal;
				res.cb.a = startValue.cb.a + changeValue.cb.a * easeVal;
				setter(res);
			}}
		}}
""")  # anchor: 1 line(s) of Color2Plugin.cs, Color2Plugin.EvaluateAndApply
write(P, s)
done.append('Color2Plugin.EvaluateAndApply')

P = os.path.join(PL, 'PathPlugin.cs')
s = read(P)
old = _anchor('A1:260:1:4:104:c0587634017fbf46:c0587634017fbf4690d592e7:4ae2d10e0c10168698c8b2bb')  # anchor: 1 line(s) of PathPlugin.cs, PathPlugin.EvaluateAndApply
if s.count(_resolve(s, old)) != 1: raise SystemExit('123: PathPlugin.EvaluateAndApply SetOrientation receiver not found')
s = s.replace(_resolve(s, old), f'SetOrientation(options2, t, path2, num2, vector, updateNotice); {TAG}: on this')
s = re.sub(r'\n\t+__Rewind\.Note\("1 part\(s\) of this method were not recovered: Frame value used as data \(%1109 Proj\)"\);', '', s)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:344:1:2:131:2a00b481ed7b887d:2a00b481ed7b887da66690b5:3f561d39bea4dffb8d7dfbe1'))), f"""		public void SetOrientation(PathOptions options, Tween t, Path path, float pathPerc, Vector3 tPos, UpdateNotice updateNotice)
		{{
			{TAG}: re-lifted from the machine code (0x4B539AC)
			Transform trans = ((t.target is GameObject) ? ((GameObject)t.target).transform : ((Component)t.target).transform);
			Quaternion newRot = Quaternion.identity;
			Vector3 transPosition = trans.position;
			if (updateNotice == UpdateNotice.RewindStep)
			{{
				trans.rotation = options.startupRot;
			}}
			switch (options.orientType)
			{{
			case OrientType.LookAtPosition:
				path.lookAtPosition = options.lookAtPosition;
				newRot = Quaternion.LookRotation(options.lookAtPosition - transPosition, options.stableZRotation ? Vector3.up : trans.up);
				break;
			case OrientType.LookAtTransform:
				if (options.lookAtTransform != null)
				{{
					path.lookAtPosition = options.lookAtTransform.position;
					newRot = Quaternion.LookRotation(options.lookAtTransform.position - transPosition, options.stableZRotation ? Vector3.up : trans.up);
				}}
				break;
			case OrientType.ToPath:
			{{
				Vector3 lookAtP;
				if (path.type == PathType.Linear && options.lookAhead <= 0.0001f)
				{{
					lookAtP = tPos + path.wps[path.linearWPIndex] - path.wps[path.linearWPIndex - 1];
				}}
				else
				{{
					float lookAheadPerc = pathPerc + options.lookAhead;
					if (lookAheadPerc > 1f)
					{{
						lookAheadPerc = (options.isClosedPath ? (lookAheadPerc - 1f) : ((path.type == PathType.Linear) ? 1f : 1.00001f));
					}}
					lookAtP = path.GetPoint(lookAheadPerc);
				}}
				if (path.type == PathType.Linear)
				{{
					Vector3 lastWp = path.wps[path.wps.Length - 1];
					if (lookAtP == lastWp)
					{{
						lookAtP = ((tPos == lastWp) ? (lastWp + (lastWp - path.wps[path.wps.Length - 2])) : lastWp);
					}}
				}}
				Vector3 transUp = trans.up;
				bool hasParent = options.parent != null;
				bool useLocal = hasParent & options.useLocalPosition;
				if (useLocal)
				{{
					lookAtP = options.parent.TransformPoint(lookAtP);
				}}
				if (options.lockRotationAxis != AxisConstraint.None)
				{{
					if ((options.lockRotationAxis & AxisConstraint.X) == AxisConstraint.X)
					{{
						Vector3 v0 = trans.InverseTransformPoint(lookAtP);
						v0.y = 0f;
						lookAtP = trans.TransformPoint(v0);
						transUp = (useLocal ? options.parent.up : Vector3.up);
					}}
					if ((options.lockRotationAxis & AxisConstraint.Y) == AxisConstraint.Y)
					{{
						Vector3 v1 = trans.InverseTransformPoint(lookAtP);
						if (v1.z < 0f)
						{{
							v1.z = -v1.z;
						}}
						v1.x = 0f;
						lookAtP = trans.TransformPoint(v1);
					}}
					if ((options.lockRotationAxis & AxisConstraint.Z) == AxisConstraint.Z)
					{{
						transUp = (useLocal ? options.parent : trans).TransformDirection(Vector3.up);
						transUp.z = options.startupZRot;
					}}
				}}
				if (options.mode == PathMode.Full3D)
				{{
					Vector3 diff = lookAtP - transPosition;
					if (diff == Vector3.zero)
					{{
						diff = trans.forward;
					}}
					if (hasParent)
					{{
						diff = DivideVectorByVector(diff, options.parent.localScale);
					}}
					newRot = Quaternion.LookRotation(diff, transUp);
				}}
				else
				{{
					if (hasParent)
					{{
						lookAtP = transPosition + DivideVectorByVector(lookAtP - transPosition, options.parent.localScale);
					}}
					float rotY = 0f;
					float rotZ = DOTweenUtils.Angle2D(transPosition, lookAtP);
					if (rotZ < 0f)
					{{
						rotZ += 360f;
					}}
					if (options.mode == PathMode.Sidescroller2D)
					{{
						rotY = ((lookAtP.x < transPosition.x) ? 180f : 0f);
						if (rotZ > 90f && rotZ < 270f)
						{{
							rotZ = 180f - rotZ;
						}}
					}}
					newRot = Quaternion.Euler(0f, rotY, rotZ);
				}}
				break;
			}}
			}}
			if (options.hasCustomForwardDirection)
			{{
				newRot *= options.forward;
			}}
			DOTweenExternalCommand.Dispatch_SetOrientationOnPath(options, t, newRot, trans);
		}}
""")  # anchor: 1 line(s) of PathPlugin.cs, PathPlugin.SetOrientation
write(P, s)
done += ['PathPlugin.EvaluateAndApply (SetOrientation receiver)', 'PathPlugin.SetOrientation']

print(f'123: DOTween plugins: {len(done)} re-lifted: ' + ', '.join(done))
