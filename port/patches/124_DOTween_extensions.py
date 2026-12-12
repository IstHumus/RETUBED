"""DOTween (recovered from the game): ShortcutExtensions / TweenSettingsExtensions (see port/REPAIRS.md #124). RUNTIME.

* The rotation shortcuts' setters (DOShakeRotation x4, DOPunchRotation) are `x => ...localRotation =
  Quaternion.Euler(x)`: Rewind printed the inlined Internal_FromEulerRad(x * Deg2Rad) with an 8-byte Vector3 (z lost).
* DOBlendablePunchRotation's setter: qto = Euler(to), qnew = Euler(v), diff = qnew * Inverse(qto), to = v,
  rotation = rot * Inverse(rot) * diff * rot (the inlined products, same order).
* From<T>(isRelative) = t.From(true, isRelative) (#024 left a call on `object`); From<T1, T2, TPlugOptions>(fromValue)
  = t.isFrom = true; t.SetFrom(fromValue, setImmediately, isRelative) (shared generic).
* SetPathForwardDirection: Vector3 == / != (sqrMagnitude < 1e-10) inlined over the Nullable<Vector3> parameters.
* Pointer / box reinterpretations that compile but read the wrong memory (no Rewind note on any of them):
  LookAt read a Vector3? through the 8-byte long holding HasValue + up.x (y / z from whatever follows on the stack):
  up ?? Vector3.up; DOPath / DOLocalPath unboxed that long as a Color? (InvalidCastException on every call): the
  gizmoColor parameter; DOBlendableRotateBy / DOBlendableLocalRotateBy read a Quaternion through two adjacent longs
  (the JIT does not keep locals adjacent): diff = x * Inverse(to), to = x, rot * Inverse(rot) * diff * rot with the
  rotation read once.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

TAG = '// REPAIRED (port/REPAIRS.md #124)'
if not os.path.isdir(os.path.join(SRC, 'DOTween')):
    print('124: no DOTween in the tree'); sys.exit(0)

P = os.path.join('DOTween', 'DG', 'Tweening', 'ShortcutExtensions.cs')
s = read(P)
EULER = re.compile(r'Footlong\.PortCompat\.PortCompat\.QuaternionFromEulerRad\(System\.Runtime\.CompilerServices\.Unsafe\.As<long, Vector3>\(ref \(long\)\(\(uint\)BitConverter\.SingleToInt32Bits\((\w+)\.x \* \(\(float\)Math\.PI / 180f\)\) \| \(\(ulong\)\(uint\)BitConverter\.SingleToInt32Bits\(\1\.y \* \(\(float\)Math\.PI / 180f\)\) << 32\)\)\)\)')
s, n = EULER.subn(r'Quaternion.Euler(\1) ' + TAG.replace('//', '/*') + ' */', s)
if n != 5: raise SystemExit(f'124: rotation setters x{n}, expected 5')
# the ILSpy helpers those setters carried are now unused local functions
s = re.sub(r'\n\t+static ref readonly T ILSpyHelper_AsRefReadOnly<T>\(in T temp\)\n\t+\{\n\t+//ILSpy[^\n]*\n\t+return ref temp;\n\t+\}', '', s)
s = replace_method(s, r'public unsafe static Tweener DOBlendablePunchRotation\(this Transform target, Vector3 punch, float duration, int vibrato = 10, float elasticity = 1f\)', f'''		public static Tweener DOBlendablePunchRotation(this Transform target, Vector3 punch, float duration, int vibrato = 10, float elasticity = 1f)
		{{
			{TAG}
			if (!(duration <= 0f))
			{{
				Vector3 to = Vector3.zero;
				DOGetter<Vector3> getter = () => to;
				DOSetter<Vector3> setter = (Vector3 v) =>
				{{
					Quaternion qto = Quaternion.Euler(to.x, to.y, to.z);
					Quaternion qnew = Quaternion.Euler(v.x, v.y, v.z);
					Quaternion diff = qnew * Quaternion.Inverse(qto);
					to = v;
					Quaternion currRot = target.rotation;
					target.rotation = currRot * Quaternion.Inverse(currRot) * diff * currRot;
				}};
				return DOTween.Punch(getter, setter, punch, duration, vibrato, elasticity).Blendable().SetTarget(target);
			}}
			if (Debugger.logPriority >= 1)
			{{
				Debug.LogWarning("DOBlendablePunchRotation: duration can't be 0, returning NULL without creating a tween");
			}}
			return null;
		}}
''')
old = """			if ((((up.HasValue ? 1uL : 0uL) | ((ulong)(uint)BitConverter.SingleToInt32Bits(up.GetValueOrDefault().x) << 32)) & 0xFFL) != 0L)
			{
				Vector3 value = ((Vector3?*)(&num))->Value;
				x = value.x;
				y = value.y;
				z = value.z;
			}"""
if s.count(old) != 1: raise SystemExit('124: LookAt up read not found')
s = s.replace(old, f"""			if (up.HasValue) {TAG}: up.Value (was read through an 8-byte long)
			{{
				Vector3 value = up.Value;
				x = value.x;
				y = value.y;
				z = value.z;
			}}""")
old = "			long num = (up.HasValue ? 1L : 0L) | (long)((ulong)(uint)BitConverter.SingleToInt32Bits(up.GetValueOrDefault().x) << 32);\n"
if s.count(old) != 1: raise SystemExit('124: LookAt packed up not found')
s = s.replace(old, '')
s = s.replace(_resolve(s, _anchor('A1:800:1:2:59:39b0530f3d669203:39b0530f3d669203c47c35fa:afd044db5e36fa346cd715e0')), 'private static Tweener LookAt(this Transform target,', 1)  # anchor: 1 line(s) of ShortcutExtensions.cs, ShortcutExtensions.LookAt
old = "			long num = (gizmoColor.HasValue ? 1L : 0L) | (long)((ulong)(uint)BitConverter.SingleToInt32Bits(gizmoColor.GetValueOrDefault().r) << 32);\n"
n = s.count(old)
if n != 2: raise SystemExit(f'124: DOPath packed gizmoColor x{n}')
s = s.replace(old, '')
s = s.replace(_resolve(s, _anchor('A1:1220:1:44:57:2ccab09a035ac448:2ccab09a035ac44828260529:fd63c4b5bc261b70efd0d0fc')), f'(1 >= resolution) ? 1 : resolution, gizmoColor); {TAG}: the parameter (was a long unboxed as Color?)')  # anchor: 1 line(s) of ShortcutExtensions.cs, ShortcutExtensions.DOPath
s = re.sub(r'\n\t+//IL_0067: Expected VT, but got I8', '', s)
for name, prop in (('DOBlendableRotateBy', 'rotation'), ('DOBlendableLocalRotateBy', 'localRotation')):
    s = replace_method(s, r'public unsafe static Tweener ' + name + r'\(this Transform target, Vector3 byValue, float duration, RotateMode mode = RotateMode\.Fast\)', f"""		public static Tweener {name}(this Transform target, Vector3 byValue, float duration, RotateMode mode = RotateMode.Fast)
		{{{{
			{{TAG}}
			Quaternion to = Quaternion.identity;
			DOGetter<Quaternion> getter = () => to;
			DOSetter<Quaternion> setter = (Quaternion x) =>
			{{{{
				Quaternion diff = x * Quaternion.Inverse(to);
				to = x;
				Quaternion currRot = target.{prop};
				target.{prop} = currRot * Quaternion.Inverse(currRot) * diff * currRot;
			}}}};
			TweenerCore<Quaternion, Vector3, QuaternionOptions> tweenerCore = DOTween.To(getter, setter, byValue, duration).Blendable().SetTarget(target);
			tweenerCore.plugOptions.rotateMode = mode;
			return tweenerCore;
		}}}}
""".format(TAG=TAG))
write(P, s)

P = os.path.join('DOTween', 'DG', 'Tweening', 'TweenSettingsExtensions.cs')
s = read(P)
s = replace_method(s, r'public static T From<T>\(this T t, bool isRelative\) where T : Tweener', f'''		public static T From<T>(this T t, bool isRelative) where T : Tweener
		{{
			{TAG}
			return t.From(setImmediately: true, isRelative);
		}}
''')
s = replace_method(s, r'public static TweenerCore<T1, T2, TPlugOptions> From<T1, T2, TPlugOptions>\(this TweenerCore<T1, T2, TPlugOptions> t, T2 fromValue,', f'''		public static TweenerCore<T1, T2, TPlugOptions> From<T1, T2, TPlugOptions>(this TweenerCore<T1, T2, TPlugOptions> t, T2 fromValue, bool setImmediately = true, bool isRelative = false) where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			if (t != null && t.active && !t.creationLocked && t.isFromAllowed)
			{{
				t.isFrom = true;
				t.SetFrom(fromValue, setImmediately, isRelative);
			}}
			return t;
		}}
''')
s = replace_method(s, r'private unsafe static void SetPathForwardDirection\(this TweenerCore<Vector3, Path, PathOptions> t, Vector3\? forwardDirection = null, Vector3\? up = null\)', f'''		private static void SetPathForwardDirection(this TweenerCore<Vector3, Path, PathOptions> t, Vector3? forwardDirection = null, Vector3? up = null)
		{{
			{TAG}
			if (t == null || !t.active)
			{{
				return;
			}}
			t.plugOptions.hasCustomForwardDirection = (forwardDirection.HasValue && forwardDirection != Vector3.zero) || (up.HasValue && up != Vector3.zero);
			if (t.plugOptions.hasCustomForwardDirection)
			{{
				if (forwardDirection == Vector3.zero)
				{{
					forwardDirection = Vector3.forward;
				}}
				t.plugOptions.forward = Quaternion.LookRotation((!forwardDirection.HasValue) ? Vector3.forward : forwardDirection.Value, (!up.HasValue) ? Vector3.up : up.Value);
			}}
		}}
''')
write(P, s)
print('124: DOTween extensions: 5 rotation setters, DOBlendablePunchRotation, LookAt up, DOPath / DOLocalPath gizmoColor, DOBlendable(Local)RotateBy, From x2, SetPathForwardDirection')
