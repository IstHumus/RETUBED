"""Global (see port/REPAIRS.md #042): `finally` blocks rendered as `catch` landing pads.

IL2CPP lowers `try { ... } finally { e.Dispose(); }` (a foreach over a struct enumerator) to a landing pad that both
the exception path and the normal path enter; Rewind renders it as

    while (true)
    {
        try
        {
            if (E.MoveNext())
            {
                BODY
                continue;
            }
        }
        catch (Exception ex)
        {
            DISPOSE;
            if (ex == null) { goto L; }
            ex2 = ex;
            break;
        }
        DISPOSE;
        goto L;
        L:
        REST
    }
    ... throw ex2;

C# accepts it, but Burst refuses any `catch` (BC1006), and it is not the original meaning (a `finally` also runs on
`return`/`goto` out of the body). Rewritten, in place, to

    while (true)
    {
        try { while (E.MoveNext()) { BODY } } finally { DISPOSE; }
        REST
    }

REST always leaves the loop (otherwise the original would spin forever on an exhausted enumerator), so the outer
`while (true)` and the trailing `throw ex2;` stay and become unreachable after the last pad of a method is rewritten.
Sites with a `break;` at the level of BODY (it would now target the inner loop) are left for hand repair.
A second shape (`catch (Exception ex) { DISPOSE; if (ex == null) { break; } throw; }`, the loop increment outside the
try) is rewritten when the try is the whole loop body: the pad then is a `finally` around the loop.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end, report_path

CATCH = re.compile(r'catch \(Exception (\w+)\)\s*\{')
LOOP_HDR = re.compile(r'(?:while|for|foreach|switch)\s*\(.*\)\s*$|do\s*$', re.S)
stats = dict(rewritten=0, dropped=0, burst=0, manual=0)
manual = []


def norm(t):
    return re.sub(r'\s+', ' ', t).strip()


def find_try(s, close_end):
    """The `try {` whose block ends at close_end (index just past its '}')."""
    pos = close_end
    while True:
        i = s.rfind('try', 0, pos)
        if i < 0: return None
        pos = i
        m = re.compile(r'try\s*\{').match(s, i)
        if not m or (i > 0 and (s[i - 1].isalnum() or s[i - 1] == '_')): continue
        try:
            if _block_end(s, m.end() - 1) == close_end: return i, m.end() - 1
        except ValueError:
            pass


def body_level_break(body):
    """True if `body` has a `break;` that would target the loop around it (not a nested loop/switch)."""
    stack, i, n = [], 0, len(body)
    while i < n:
        c = body[i]
        if c == '"':
            j = i + 1
            while j < n and body[j] != '"': j += 2 if body[j] == '\\' else 1
            i = j + 1; continue
        if c == '{':
            prev = body[:i].rstrip()
            ls = max(prev.rfind('\n'), prev.rfind(';'), prev.rfind('}'), prev.rfind('{')) + 1
            stack.append(bool(LOOP_HDR.match(prev[ls:].strip())))
        elif c == '}':
            if stack: stack.pop()
        elif body.startswith('break;', i) and (i == 0 or not (body[i - 1].isalnum() or body[i - 1] == '_')):
            if not any(stack): return True
        i += 1
    return False


def rewrite_a(s, cm, f):
    x = cm.group(1)
    c_open = cm.end() - 1; c_end = _block_end(s, c_open)
    cb = norm(s[c_open + 1:c_end - 1])
    pm = re.fullmatch(r'(?P<d>[^;{}]*Dispose\(\);) if \(' + x + r' == null\) \{ (?P<n>goto \w+;|break;|return;) \} (?:(?P<v>\w+) = ' + x + r'; (?:break;|goto \w+;)|throw;)', cb)
    if not pm: return None
    d, n = pm['d'], pm['n']
    lab = n[5:-1] if n.startswith('goto ') else None
    # the try block just before the catch
    j = cm.start()
    k = len(s[:j].rstrip())
    if s[k - 1] != '}': return None
    t = find_try(s, k)
    if not t: return None
    t_start, t_open = t
    inner = s[t_open + 1:k - 1]
    im = re.match(r'\s*if \((?P<cond>[^\n]*MoveNext\(\))\)\s*\{', inner)
    if not im: return None
    if_open = t_open + 1 + im.end() - 1
    if_end = _block_end(s, if_open)
    if s[if_end:k - 1].strip(): return None                  # something else in the try
    body = s[if_open + 1:if_end - 1]
    bm = re.search(r'\n([ \t]*)continue;\s*$', body)
    if not bm: return None
    body = body[:bm.start()]
    if body_level_break(body): return 'break'
    # the try must open a `while (true)` block
    before = s[:t_start].rstrip()
    if not re.search(r'while \(true\)\s*\{$', before): return None
    # after the catch: DISPOSE; [goto L; L:]
    after = s[c_end:]
    am = re.match(r'\s*' + re.escape(d) + r'[ \t]*\n', after)
    if not am: return None
    tail_start = c_end + am.end()
    # the normal path after the pad must leave the same way as the pad's `ex == null` branch
    if not re.match(r'[ \t]*' + re.escape(n), s[tail_start:]): return None
    gm = lab and re.match(r'[ \t]*goto ' + lab + r';\s*\n[ \t]*' + lab + r':[ \t]*\n', s[tail_start:])
    ind = s[s.rfind('\n', 0, t_start) + 1:t_start]
    # re-indent BODY one level shallower is not needed: it moves from try>if to try>while (same depth)
    new = (f'try\n{ind}{{\n{ind}\twhile ({im["cond"]})\n{ind}\t{{{body}\n{ind}\t}}\n{ind}}}\n'
           f'{ind}finally\n{ind}{{\n{ind}\t{d}\n{ind}}}\n')
    rest = s[tail_start:]
    if gm:
        rest_after = rest[gm.end():]
        # keep the label only if something else jumps to it
        others = len(re.findall(r'\bgoto ' + lab + r';', s[:t_start] + rest_after))
        rest = (f'{ind}{lab}:\n' if others else '') + rest_after
    return s[:t_start] + new + rest


NOOP = re.compile(r'(?:global::)?(?:[\w.]+\.)?(?:NativeArray<.*>(?:\.ReadOnly)?|NativeSlice<.*>|List<.*>|HashSet<.*>|Queue<.*>|Stack<.*>|'
                  r'Dictionary<.*>(?:\.KeyCollection|\.ValueCollection)?)\.Enumerator')


def drop_noop(s, cm):
    """Pad around an enumerator whose Dispose() is empty: C# only enters a catch on an exception, and then the pad
    is `nothing; rethrow` -> drop the catch and keep the try body as a plain block (exact)."""
    x = cm.group(1)
    c_open = cm.end() - 1; c_end = _block_end(s, c_open)
    cb = norm(s[c_open + 1:c_end - 1])
    pm = re.fullmatch(r'(?P<d>[^;{}]*Dispose\(\);) if \(' + x + r' == null\) \{ [^{}]* \} (?:throw;|\w+ = ' + x + r'; (?:break;|goto \w+;))', cb)
    if not pm: return None
    d = pm['d']
    tm = re.fullmatch(r'\(\((?P<t>.+)\*\)\(&(?P<v>\w+)\)\)->Dispose\(\);', d)
    if tm: typ = tm['t']
    else:
        vm = re.fullmatch(r'(\w+)\.Dispose\(\);', d)
        if not vm: return None
        decls = list(re.finditer(r'([\w.:<>\[\], ]+?)[ \t]+' + vm.group(1) + r'\b[ \t]*(?:=|;)', s[:cm.start()]))
        decls = [m for m in decls if not re.match(r'\s*(?:return|else|case)\b', m.group(1))]
        if not decls: return None
        typ = decls[-1].group(1).strip().split('\n')[-1].strip()
    if not NOOP.fullmatch(typ): return None
    k = len(s[:cm.start()].rstrip())
    t = find_try(s, k)
    if not t: return None
    t_start, t_open = t
    # `try {..}` -> `{..}`; the catch (and the whitespace before it) goes
    return s[:t_start] + s[t_open:k] + s[c_end:]


TYPE_DECL = re.compile(r'(?m)^(?P<ind>\t*)(?:(?:public|private|internal|protected|static|unsafe|readonly|partial|sealed|abstract)\s+)*(?:struct|class)\s+\w+[^\n{;]*\n(?P=ind)\{')


def in_burst_type(s, pos):
    """The innermost struct/class around pos carries [BurstCompile] (ISystem / job structs)."""
    best = None
    for m in TYPE_DECL.finditer(s, 0, pos):
        try: end = _block_end(s, m.end() - 1)
        except ValueError: continue
        if m.start() < pos < end: best = m
    if not best: return False
    head = s[max(0, best.start() - 400):best.start()]
    return bool(re.search(r'\[BurstCompile[^\]]*\]\s*$', head))


def drop_burst_store(s, cm):
    """Burst-compiled code (no exception handling at all: an exception there is fatal): a pad that only stores the
    exception and leaves (`catch (Exception ex) { ex2 = ex; break; }`, the `using`/profiler-scope shape) -> no catch."""
    x = cm.group(1)
    c_open = cm.end() - 1; c_end = _block_end(s, c_open)
    cb = norm(s[c_open + 1:c_end - 1])
    if not re.fullmatch(r'\w+ = ' + x + r'; (?:break;|goto \w+;)', cb): return None
    if not in_burst_type(s, cm.start()): return None
    k = len(s[:cm.start()].rstrip())
    t = find_try(s, k)
    if not t: return None
    t_start, t_open = t
    return s[:t_start] + s[t_open:k] + s[c_end:]


for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'catch (Exception' not in s: continue
    orig = s; pos = 0
    while True:
        cm = CATCH.search(s, pos)
        if not cm: break
        r = rewrite_a(s, cm, f)
        if isinstance(r, str) and r != 'break':
            s = r; stats['rewritten'] += 1; pos = cm.start(); continue
        r2 = drop_noop(s, cm)
        if r2:
            s = r2; stats['dropped'] += 1; pos = max(0, cm.start() - 20); continue
        r3 = drop_burst_store(s, cm)
        if r3:
            s = r3; stats['burst'] += 1; pos = max(0, cm.start() - 20); continue
        if re.search(r'Dispose\(\);', s[cm.end():cm.end() + 200]):
            stats['manual'] += 1
            manual.append(f'{os.path.relpath(f, SRC)}:{s.count(chr(10), 0, cm.start()) + 1}' + (' (body-level break)' if r == 'break' else ''))
        pos = cm.end()
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
open(report_path('042_manual.txt'), 'w').write('\n'.join(manual) + '\n')
print('042:', stats)
