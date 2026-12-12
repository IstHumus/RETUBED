"""DOTween / DOTween.Modules (recovered from the game): the remaining members (see port/REPAIRS.md #126). RUNTIME.

* Tween.OnTweenCallback<T> (0x52D78EC): its exception handler, read from the machine code: log string.Format("An
  error inside a tween callback was taken care of ({0}) ► {1}", TargetSite, Message) when
  Debugger.ShouldLogSafeModeCapturedError(), safeModeReport.Add(Callback), return false (a null callback throws
  inside the try, like the non-generic overload).
* Vector3ArrayPlugin: GetSpeedBasedDuration (durations[i] = changeValue[i].magnitude / durations[i], summed) and
  EvaluateAndApply (incremental offset from the last point, the segment walk over options.durations, then the
  axis-constrained / snapped components): Rewind lost the float[] element addressing.
* StringPlugin.Append: the rich-text tag pattern is the literal "<.*?(>)" (slot 0xA3DECB0).
* DOTweenComponent.OnDestroy: two class-init checks choose the static re-read of the safe-mode report counters.
* DOTween.Modules DOPath / DOLocalPath (Rigidbody2D): path3D[i] = path[i] (Vector2 -> Vector3).
* CirclePlugin.SetFrom x2: GetPositionOnCircle is called on this (Rewind kept the receiver on one path only and left
  a null local on the other: a NullReferenceException whenever plugOptions was not initialized yet).
* Notes on CirclePlugin / LinearDecoder / StringPlugin (`this.` calls the decompiler did write) are dropped.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = '// REPAIRED (port/REPAIRS.md #126)'
if not os.path.isdir(os.path.join(SRC, 'DOTween')):
    print('126: no DOTween in the tree'); sys.exit(0)
TW = os.path.join('DOTween', 'DG', 'Tweening')
NOTE_THIS = r'\n\t+__Rewind\.Note\("\d part\(s\) of this method were not recovered: an instance method called on an object the code did not keep"\);'

P = os.path.join(TW, 'Tween.cs')
s = read(P)
s = replace_method(s, r'internal static bool OnTweenCallback<T>\(TweenCallback<T> callback, Tween t, T param\)', f'''		internal static bool OnTweenCallback<T>(TweenCallback<T> callback, Tween t, T param)
		{{
			{TAG}: re-lifted from the machine code (0x52D78EC)
			if (DOTween.useSafeMode)
			{{
				try
				{{
					callback(param);
				}}
				catch (Exception ex)
				{{
					if (Debugger.ShouldLogSafeModeCapturedError())
					{{
						Debugger.LogSafeModeCapturedError(string.Format("An error inside a tween callback was taken care of ({{0}}) \\u25ba {{1}}", ex.TargetSite, ex.Message), t);
					}}
					DOTween.safeModeReport.Add(SafeModeReport.SafeModeReportType.Callback);
					return false;
				}}
			}}
			else
			{{
				callback(param);
			}}
			return true;
		}}
''')
write(P, s)

P = os.path.join(TW, 'Plugins', 'Vector3ArrayPlugin.cs')
s = read(P)
s = replace_method(s, r'public override float GetSpeedBasedDuration\(Vector3ArrayOptions options, float unitsXSecond, Vector3\[\] changeValue\)', f'''		public override float GetSpeedBasedDuration(Vector3ArrayOptions options, float unitsXSecond, Vector3[] changeValue)
		{{
			{TAG}
			float totDuration = 0f;
			int len = changeValue.Length;
			for (int i = 0; i < len; i++)
			{{
				float duration = changeValue[i].magnitude / options.durations[i];
				options.durations[i] = duration;
				totDuration += duration;
			}}
			return totDuration;
		}}
''')
axis = ''
for c in 'xyz':
    axis += f'''			case AxisConstraint.{c.upper()}:
			{{
				Vector3 res = getter();
				res.{c} = startValue[index].{c} + incrementValue.{c} + changeValue[index].{c} * easeVal;
				if (options.snapping)
				{{
					res.{c} = (float)Math.Round(res.{c});
				}}
				setter(res);
				break;
			}}
'''
s = replace_method(s, r'public override void EvaluateAndApply\(Vector3ArrayOptions options, Tween t,', f'''		public override void EvaluateAndApply(Vector3ArrayOptions options, Tween t, bool isRelative, DOGetter<Vector3> getter, DOSetter<Vector3> setter, float elapsed, Vector3[] startValue, Vector3[] changeValue, float duration, bool usingInversePosition, int newCompletedSteps, UpdateNotice updateNotice)
		{{
			{TAG}
			Vector3 incrementValue = Vector3.zero;
			if (t.loopType == LoopType.Incremental)
			{{
				int iterations = (t.isComplete ? (t.completedLoops - 1) : t.completedLoops);
				if (iterations > 0)
				{{
					int end = startValue.Length - 1;
					incrementValue = (startValue[end] + changeValue[end] - startValue[0]) * (float)iterations;
				}}
			}}
			if (t.isSequenced && t.sequenceParent.loopType == LoopType.Incremental)
			{{
				int iterations2 = ((t.loopType == LoopType.Incremental) ? t.loops : 1) * (t.sequenceParent.isComplete ? (t.sequenceParent.completedLoops - 1) : t.sequenceParent.completedLoops);
				if (iterations2 > 0)
				{{
					int end2 = startValue.Length - 1;
					incrementValue += (startValue[end2] + changeValue[end2] - startValue[0]) * (float)iterations2;
				}}
			}}
			int index = 0;
			float segmentElapsed = 0f;
			float segmentDuration = 0f;
			int len = options.durations.Length;
			float count = 0f;
			for (int i = 0; i < len; i++)
			{{
				segmentDuration = options.durations[i];
				count += segmentDuration;
				if (elapsed > count)
				{{
					segmentElapsed += segmentDuration;
					continue;
				}}
				index = i;
				segmentElapsed = elapsed - segmentElapsed;
				break;
			}}
			float easeVal = EaseManager.Evaluate(t.easeType, t.customEase, segmentElapsed, segmentDuration, t.easeOvershootOrAmplitude, t.easePeriod);
			switch (options.axisConstraint)
			{{
{axis}			default:
			{{
				Vector3 res = default(Vector3);
				res.x = startValue[index].x + incrementValue.x + changeValue[index].x * easeVal;
				res.y = startValue[index].y + incrementValue.y + changeValue[index].y * easeVal;
				res.z = startValue[index].z + incrementValue.z + changeValue[index].z * easeVal;
				if (options.snapping)
				{{
					res.x = (float)Math.Round(res.x);
					res.y = (float)Math.Round(res.y);
					res.z = (float)Math.Round(res.z);
				}}
				setter(res);
				break;
			}}
			}}
		}}
''')
if _resolve(s, _anchor('A1:1:1:0:13:f622329f717c750f:f622329f717c750ffc8fe0c4:f622329f717c750ffc8fe0c4')) not in s: s = 'using System;\n' + s  # anchor: 1 line(s) of GraphicsSetter.cs, ?
write(P, s)

P = os.path.join(TW, 'Plugins', 'StringPlugin.cs')
s = read(P)
old = '__Rewind.Opaque<string>("__load8(174275280L)")'
if s.count(old) != 1: raise SystemExit('126: StringPlugin.Append pattern load not found')
s = s.replace(old, f'"<.*?(>)" /* {TAG[3:]} */')
s = re.sub(NOTE_THIS, '', s)
s = re.sub(r'\n\t+__Rewind\.Note\("1 part\(s\) of this method were not recovered: load: absolute address 0xA633AD0"\);', '', s)
write(P, s)

P = os.path.join(TW, 'Core', 'DOTweenComponent.cs')
s = read(P)
for f in ('totCallbackErrors', 'totUnsetErrors'):
    old = f'((__Rewind.Opaque<int>("__undefined()") != 0) ? {f} : DOTween.safeModeReport.{f})'
    if s.count(old) != 1: raise SystemExit(f'126: OnDestroy {f} choice not found')
    s = s.replace(old, f'DOTween.safeModeReport.{f}')
s = re.sub(r'\n\t+__Rewind\.Note\("1 part\(s\) of this method were not recovered: native operation left in the code \(undefined\)"\);', '', s)
write(P, s)

P = os.path.join(TW, 'Plugins', 'CirclePlugin.cs')
s = read(P)
for recv in ('circlePlugin', 'circlePlugin2'):
    old = f'{recv}.GetPositionOnCircle(options, num)'
    if s.count(old) != 1: raise SystemExit(f'126: CirclePlugin {recv} receiver not found')
    s = s.replace(old, f'GetPositionOnCircle(options, num) /* {TAG[3:]}: on this */')
write(P, s)

for rel in (os.path.join(TW, 'Plugins', 'CirclePlugin.cs'), os.path.join(TW, 'Plugins', 'Core', 'PathCore', 'LinearDecoder.cs')):
    s = read(rel)
    s, n = re.subn(NOTE_THIS, '', s)
    write(rel, s)

if os.path.isdir(os.path.join(SRC, 'DOTween.Modules')):
    P = os.path.join('DOTween.Modules', 'DG', 'Tweening', 'DOTweenModulePhysics2D.cs')
    s = read(P)
    old = '''					array[num3].x = BitConverter.Int32BitsToSingle(BitConverter.SingleToInt32Bits(path.x)[num3]);
					array[num3].y = BitConverter.Int32BitsToSingle(path[num3] >> 32);
					array[num3].z = 0f;'''
    n = s.count(old)
    if n != 2: raise SystemExit(f'126: Physics2D path copies x{n}, expected 2')
    s = s.replace(old, f'					array[num3] = path[num3]; {TAG}: Vector2 -> Vector3')
    write(P, s)
print('126: DOTween: OnTweenCallback<T>, Vector3ArrayPlugin x2, StringPlugin.Append pattern, OnDestroy; Modules: Rigidbody2D DOPath / DOLocalPath')
