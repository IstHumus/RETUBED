"""DOTween: EaseManager.Evaluate's InOutCubic first half (see port/REPAIRS.md #129). RUNTIME.

The ease switch is jump-threaded: InOutCubic's first half (t / (d / 2) < 1) sets the factor 0.5 and jumps to the block
it shares with InOutQuint, `num * (num * factor)` times `num`, which reads the half-time from `num`. InOutQuint
assigns `num` before jumping; Rewind kept that assignment in InOutQuint's case only, so InOutCubic multiplied the
declaration's 0f and every InOutCubic tween stayed at its start value for its whole first half. Found by
`-porttest-dotween` (kit DOTweenParity, against Penner's equation); the other 36 cases were traced through the
shared blocks and are right. ToEaseFunction's InOutCubic delegate (its own method) computes the same
num * (num * (num * 0.5f)).
Same defect in Path.RefreshNonLinearDrawWps (editor gizmos only): the array length wps * 10 + 1 was assigned only when
an old array existed, so the first call allocated Vector3[0] and wrote past it.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

P = os.path.join('DOTween', 'DG', 'Tweening', 'Core', 'Easing', 'EaseManager.cs')
if not os.path.exists(os.path.join(SRC, P)):
    print('129: no DOTween in the tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #129)'
if TAG in s:
    print('129: already applied'); sys.exit(0)
old = '''				float num64 = time / (duration * 0.5f);
				if (!(num64 < 1f))
				{
					float num65 = num64 + -2f;
					num13 = num65 * num65;
					num12 = num65;
					goto IL_07d6;
				}
				num57 = 0.5f;
				goto IL_0523;'''
if s.count(old) != 1: raise SystemExit(f'129: InOutCubic case x{s.count(old)}')
s = s.replace(old, old.replace(_resolve(old, _anchor('A1:760:2:0:18:ac97b2e379079410:a2b551d005c18560611beeb4:df504c010f0d8a5124b9c9ac')), f'				num = num64; {TAG}: the half-time the shared block reads (was 0f)\n				num57 = 0.5f;\n'))  # anchor: 2 line(s) of EaseManager.cs, CG__c.Evaluate
write(P, s)

P2 = os.path.join('DOTween', 'DG', 'Tweening', 'Plugins', 'Core', 'PathCore', 'Path.cs')
s = read(P2)
old = '''			int num3 = num2 + (num2 << 2) << 1;
			if (array != null)
			{
				num = num3 | 1;'''
if s.count(old) != 1: raise SystemExit('129: RefreshNonLinearDrawWps length not found')
s = s.replace(old, '''			int num3 = num2 + (num2 << 2) << 1;
			num = num3 | 1; ''' + TAG + ''': the length on every path (was 0 for the first array)
			if (array != null)
			{''')
write(P2, s)
print('129: EaseManager.Evaluate InOutCubic first half reads its half-time; RefreshNonLinearDrawWps array length')
