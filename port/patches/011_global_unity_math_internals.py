"""Global: fold inlined UnityEngine math internals back to the public API (see port/REPAIRS.md #011).

Unity 6000.3 public Quaternion methods are thin forwards to private `Internal_*` natives (rewind dump):
    Slerp(a,b,t)=Internal_Slerp(in a,in b,t)  (clamp is native: Internal_SlerpUnclamped is a separate native)
    Lerp, SlerpUnclamped, Inverse, FromToRotation, LookRotation: same 1:1 forward
    AngleAxis(angle, axis) = Internal_AngleAxis(angle, in axis)   (degrees; no conversion at any call site)
    Euler(v) = Internal_FromEulerRad(v * Deg2Rad)   -> when every component shows `(float)Math.PI / 180f * x`
                                                       it is folded to Quaternion.Euler(x, y, z) (exact);
                                                       otherwise PortCompat.QuaternionFromEulerRad(v)
    Internal_ToAxisAngleRad(in q, out axis, out rad)  -> PortCompat.QuaternionToAxisAngleRad(q, out axis, out rad)
Vector2/3 private static fields behind the public properties: `Vector3.upVector` -> `Vector3.up` (not for `ref` uses).
`in ILSpyHelper_AsRefReadOnly(E)` / `in E` argument wrappers are unwrapped.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

COMPAT = '''using UnityEngine;

namespace Footlong.PortCompat
{
	// Added by the port (port/REPAIRS.md #011): stand-ins for private UnityEngine natives that IL2CPP inlined into
	// game code and that have no exact public equivalent. Not part of the original game.
	internal static class PortCompat
	{
		public static Quaternion QuaternionFromEulerRad(Vector3 euler)
		{
			return Quaternion.Euler(euler * Mathf.Rad2Deg);
		}

		public static void QuaternionToAxisAngleRad(Quaternion q, out Vector3 axis, out float angleRad)
		{
			q.ToAngleAxis(out float angleDeg, out axis);
			angleRad = angleDeg * Mathf.Deg2Rad;
		}
	}
}
'''

def split_args(s, i):
    """s[i] == '(' -> (list of arg strings, index after matching ')')."""
    depth, args, cur, j = 0, [], '', i
    while j < len(s):
        c = s[j]
        if c in '([{<' and not (c == '<' and not re.match(r'[\w.]', s[j-1:j])):
            depth += 1
            if depth == 1 and c == '(':
                j += 1; continue
        elif c in ')]}' or (c == '>' and depth > 1 and cur and re.search(r'[\w.]<[^<>]*$', cur)):
            depth -= 1
            if depth == 0: args.append(cur.strip()); return args, j + 1
        elif c == ',' and depth == 1:
            args.append(cur.strip()); cur = ''; j += 1; continue
        elif c == '"':
            k = j + 1
            while s[k] != '"': k += 2 if s[k] == '\\' else 1
            cur += s[j:k+1]; j = k + 1; continue
        cur += c; j += 1
    raise ValueError('unbalanced')

def unwrap(a):
    a = a.strip()
    if a.startswith('in '): a = a[3:].strip()
    m = re.fullmatch(r'ILSpyHelper_AsRefReadOnly\((.*)\)', a, re.S)
    return m.group(1).strip() if m else a

DIRECT = {'Internal_Slerp': 'Slerp', 'Internal_SlerpUnclamped': 'SlerpUnclamped', 'Internal_Lerp': 'Lerp',
          'Internal_Inverse': 'Inverse', 'Internal_FromToRotation': 'FromToRotation', 'Internal_LookRotation': 'LookRotation',
          'Internal_AngleAxis': 'AngleAxis'}
K = re.compile(r'^\(?\(float\)System\.Math\.PI / 180f\)? \* (.+)$|^(.+) \* \(\(float\)System\.Math\.PI / 180f\)$', re.S)
VEC = re.compile(r'(?<!ref )\b(Vector[23])\.(zero|one|up|down|left|right|forward|back|positiveInfinity|negativeInfinity)Vector\b(?!\s*\.\s*\w+\s*=[^=])')

counts = dict(direct=0, euler_exact=0, euler_compat=0, axisangle=0, vector=0, left=0)
need_compat = False
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    s, n = VEC.subn(lambda m: f'{m.group(1)}.{m.group(2)}', s); counts['vector'] += n
    pos = 0
    while True:
        m = re.compile(r'\bQuaternion\.(Internal_\w+)\(').search(s, pos)
        if not m: break
        name = m.group(1)
        try: args, end = split_args(s, m.end() - 1)
        except Exception: pos = m.end(); continue
        rep = None
        if name in DIRECT:
            rep = f'Quaternion.{DIRECT[name]}(' + ', '.join(unwrap(a) for a in args) + ')'; counts['direct'] += 1
        elif name == 'Internal_FromEulerRad' and len(args) == 1:
            v = unwrap(args[0])
            vm = re.fullmatch(r'new Vector3\((.*)\)', v, re.S)
            comps = None
            if vm:
                comps, _ = split_args('(' + vm.group(1) + ')', 0)
                degs = []
                for c in comps:
                    km = K.match(c.strip())
                    if km: degs.append((km.group(1) or km.group(2)).strip())
                    elif c.strip() in ('0f', '0'): degs.append('0f')
                    elif re.fullmatch(r'\(float\)System\.Math\.PI', c.strip()): degs.append('180f')
                    else: degs = None; break
                if degs and len(degs) == 2: degs.append('0f')
                if degs and len(degs) == 3:
                    rep = f'Quaternion.Euler({", ".join(degs)})'; counts['euler_exact'] += 1
            if rep is None:
                rep = f'Footlong.PortCompat.PortCompat.QuaternionFromEulerRad({v})'; counts['euler_compat'] += 1; need_compat = True
        elif name == 'Internal_ToAxisAngleRad' and len(args) == 3:
            rep = f'Footlong.PortCompat.PortCompat.QuaternionToAxisAngleRad({unwrap(args[0])}, {args[1]}, {args[2]})'
            counts['axisangle'] += 1; need_compat = True
        if rep is None:
            counts['left'] += 1; pos = m.end(); continue
        s = s[:m.start()] + rep + s[end:]
        pos = m.start() + len(rep)
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
if need_compat:
    p = os.path.join(SRC, 'Footlong', 'PortCompat', 'PortCompat.cs')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8', newline='').write(COMPAT)
print('011:', counts)
