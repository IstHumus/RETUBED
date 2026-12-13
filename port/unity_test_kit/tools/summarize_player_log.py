"""Summarize a test-player log: exceptions grouped by type + message + first game frame, ranked; crash point.

usage: python summarize_player_log.py <player_*.log> [...]   (writes <log>.summary.txt next to each log)

Exceptions from the recovered code's unrecovered parts read `NotSupportedException: <what>` (the __Rewind
placeholder text); the frame shown is the first one outside __Rewind/Unity internals - the method to repair.
"""
import re, sys, collections

SKIP = ('__Rewind.', 'UnityEngine.', 'Unity.Entities.World', 'Unity.Debug', 'System.', '(wrapper')

for path in sys.argv[1:]:
    t = open(path, encoding='utf-8', errors='replace').read().split('\n')
    # Play (Debug) starts the player with -timestamps: "2026-12-13T15:15:00.123Z|0x1f44|<line>"; the line is read as usual
    t = [re.sub(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z\|0x[0-9a-fA-F]+\|', '', l) for l in t]
    c = collections.Counter(); first = {}
    for i, l in enumerate(t):
        m = re.match(r'^([\w.]*Exception): (.*)', l)
        if not m: continue
        fr = ''; top = ''
        for k in range(i + 1, min(i + 15, len(t))):
            if re.match(r'^[\w.]*Exception: ', t[k]) or t[k].startswith('Rethrow as '): break   # the next trace is not this one's
            mm = re.match(r'\s+at (.+?) (?:\(|\[)', t[k])
            if mm and not top: top = mm.group(1)
            if mm and not mm.group(1).startswith(SKIP):
                fr = mm.group(1); break
        if not fr and top: fr = '(engine) ' + top   # no game frame: name the engine frame that threw
        key = (m.group(1), m.group(2)[:90], fr[:140])
        c[key] += 1; first.setdefault(key, i + 1)
    out = [f'{path}', f'exceptions: {sum(c.values())} ({len(c)} distinct)']
    crash = next((i for i, l in enumerate(t) if 'Crash!!!' in l), None)
    if crash is not None:
        out.append(f'CRASH at line {crash + 1}; top frames:')
        st = next((i for i in range(crash, len(t)) if 'OUTPUTTING STACK TRACE' in t[i]), crash)
        frames = [l for l in t[st + 1:st + 80] if l.startswith('0x') and 'function-name not available' not in l]
        out += ['  ' + l[:220] for l in frames[:12]]
    else:
        out.append('no crash')
    out.append('')
    out.append(' count  first-line  exception | message | first game frame')
    for key, n in sorted(c.items(), key=lambda kv: (-kv[1], first[kv[0]])):
        e, msg, fr = key
        out.append(f'{n:6}  {first[key]:10}  {e} | {msg} | {fr}')
    s = '\n'.join(out) + '\n'
    open(path + '.summary.txt', 'w', encoding='utf-8').write(s)
    print('\n'.join(out[:40]))
    print('...' if len(out) > 40 else '', f'-> {path}.summary.txt')
