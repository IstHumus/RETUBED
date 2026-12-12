"""DOTween (recovered from the game): plugin lookup, paths, small members (see port/REPAIRS.md #125). RUNTIME.

* PluginsManager.GetDefaultPlugin: the runtime type handle read from the method's generic context is typeof(T1);
  GetCustomPlugin: _customPlugins keyed by typeof(TPlugin), new TPlugin() (Activator.CreateInstance<T> + box) on a
  miss, `as ABSTweenPlugin<T1, T2, TPlugOptions>`.
* PathPlugin.SetChangeValue: `_decoder.minInputWaypoints` is the inlined Path.minInputWaypoints property.
* CatmullRomDecoder.SetWaypointsLengths: the partial path's first control point is controlPoints[0].a for the first
  segment, else wps[i - 2] (an element address Rewind printed as wps[i - 5].y); lengths are Vector3.Distance sums.
* EaseCurve.Evaluate: _animCurve.Evaluate(time / duration * last keyframe's time) (Keyframe read as a long).
* SafeModeReport.Add: the switch picks the counter to increment (Rewind kept a byte ref to it).
* ControlPoint.ToString: "[" + a + " | " + b + "]" (Vector3.ToString() = ToString(null, null), inlined).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, replace_method, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
import re as _re

TAG = '// REPAIRED (port/REPAIRS.md #125)'
if not os.path.isdir(os.path.join(SRC, 'DOTween')):
    print('125: no DOTween in the tree'); sys.exit(0)
TW = os.path.join('DOTween', 'DG', 'Tweening')

P = os.path.join(TW, 'Plugins', 'Core', 'PluginsManager.cs')
s = read(P)
old = _anchor('A1:51:4:0:195:9945498c1ffea097:7a73c526665f56104c5ea989:7a73c526665f56104c5ea989')  # anchor: 4 line(s) of PluginsManager.cs, PluginsManager.GetDefaultPlugin
if s.count(_resolve(s, old)) != 1: raise SystemExit('125: GetDefaultPlugin handle not found')
s = s.replace(_resolve(s, old), f'''			{TAG}: the generic context's first type is T1
			Type typeFromHandle = typeof(T1);
			Type typeFromHandle2 = typeof(T2);''')
s = re.sub(r'\n\t+//IL_0070: Expected I, but got I8\n\t+__Rewind\.Note\("6 part\(s\)[^\n]*', '', s)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:269:1:2:99:98ef4b0b9832c2b1:98ef4b0b9832c2b14a1ab2d3:6be7f63fe35f6e5a35facab8'))), f'''		public static ABSTweenPlugin<T1, T2, TPlugOptions> GetCustomPlugin<TPlugin, T1, T2, TPlugOptions>() where TPlugin : ITweenPlugin, new() where TPlugOptions : struct, IPlugOptions
		{{
			{TAG}
			Type typeFromHandle = typeof(TPlugin);
			ITweenPlugin value;
			if (_customPlugins == null)
			{{
				_customPlugins = new Dictionary<Type, ITweenPlugin>(20);
			}}
			else if (_customPlugins.TryGetValue(typeFromHandle, out value))
			{{
				goto IL_found;
			}}
			value = new TPlugin();
			_customPlugins.Add(typeFromHandle, value);
			IL_found:
			if (value == null || !(value is ABSTweenPlugin<T1, T2, TPlugOptions>))
			{{
				return null;
			}}
			return value as ABSTweenPlugin<T1, T2, TPlugOptions>;
		}}
''')  # anchor: 1 line(s) of PluginsManager.cs, PluginsManager.GetCustomPlugin
write(P, s)

P = os.path.join(TW, 'Plugins', 'PathPlugin.cs')
s = read(P)
old = _anchor('A1:104:3:0:121:536349088eb2481b:cd16d2cd3a9477ada4745e78:cd16d2cd3a9477ada4745e78')  # anchor: 3 line(s) of PathPlugin.cs, PathPlugin.SetChangeValue
if s.count(_resolve(s, old)) != 1: raise SystemExit('125: PathPlugin decoder read not found')
s = s.replace(_resolve(s, old), f'''				num = endValue2.wps.Length;
				if (num > endValue2.minInputWaypoints) {TAG}: Path.minInputWaypoints, inlined''')
write(P, s)

P = os.path.join(TW, 'Plugins', 'Core', 'PathCore', 'CatmullRomDecoder.cs')
s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:186:1:2:66:71a4cd0f62b3b396:71a4cd0f62b3b396c8c8b5bc:631dc1a62cf93a92ca6158a9'))), f'''		internal void SetWaypointsLengths(Path p, int subdivisions)
		{{
			{TAG}
			int count = p.wps.Length;
			float[] wpLengths = new float[count];
			wpLengths[0] = 0f;
			for (int i = 1; i < count; i++)
			{{
				_PartialControlPs[0].a = ((i == 1) ? p.controlPoints[0].a : p.wps[i - 2]);
				_PartialWps[0] = p.wps[i - 1];
				_PartialWps[1] = p.wps[i];
				_PartialControlPs[1].a = ((i == count - 1) ? p.controlPoints[1].a : p.wps[i + 1]);
				float partialLen = 0f;
				float incr = 1f / (float)subdivisions;
				Vector3 prevP = GetPoint(0f, _PartialWps, p, _PartialControlPs);
				for (int c = 1; c < subdivisions + 1; c++)
				{{
					float perc = incr * (float)c;
					Vector3 currP = GetPoint(perc, _PartialWps, p, _PartialControlPs);
					partialLen += Vector3.Distance(currP, prevP);
					prevP = currP;
				}}
				wpLengths[i] = partialLen;
			}}
			p.wpLengths = wpLengths;
		}}
''')  # anchor: 1 line(s) of CatmullRomDecoder.cs, CatmullRomDecoder.SetWaypointsLengths
write(P, s)

P = os.path.join(TW, 'Core', 'Easing', 'EaseCurve.cs')
s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:14:1:2:99:1c3eccdfa18ee287:1c3eccdfa18ee2874c343a05:43e32ae983e89a25099c3892'))), f'''		public float Evaluate(float time, float duration, float unusedOvershoot, float unusedPeriod)
		{{
			{TAG}
			float time2 = _animCurve[_animCurve.length - 1].time;
			return _animCurve.Evaluate(time / duration * time2);
		}}
''')  # anchor: 1 line(s) of EaseCurve.cs, EaseCurve.Evaluate
write(P, s)

P = os.path.join(TW, 'Core', 'SafeModeReport.cs')
s = read(P)
s = replace_method(s, _re.escape(_resolve(s, _anchor('A1:23:1:2:40:f4244bfbe7306fd4:f4244bfbe7306fd43b1f638f:b6a0a73f0075ee98ea2fdc96'))), f'''		public void Add(SafeModeReportType type)
		{{
			{TAG}
			switch (type)
			{{
			case SafeModeReportType.TargetOrFieldMissing:
				totMissingTargetOrFieldErrors++;
				break;
			case SafeModeReportType.Callback:
				totCallbackErrors++;
				break;
			case SafeModeReportType.StartupFailure:
				totStartupErrors++;
				break;
			default:
				totUnsetErrors++;
				break;
			}}
		}}
''')  # anchor: 1 line(s) of SafeModeReport.cs, SafeModeReport.Add
write(P, s)

P = os.path.join(TW, 'Plugins', 'Core', 'PathCore', 'ControlPoint.cs')
s = read(P)
s = replace_method(s, r'public override string ToString\(\)', f'''		public override string ToString()
		{{
			{TAG}
			return "[" + a.ToString() + " | " + b.ToString() + "]";
		}}
''')
write(P, s)
print('125: DOTween: GetDefaultPlugin / GetCustomPlugin, PathPlugin.SetChangeValue, SetWaypointsLengths, EaseCurve.Evaluate, SafeModeReport.Add, ControlPoint.ToString')
