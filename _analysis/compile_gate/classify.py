import re, sys, collections, os
root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
pat = re.compile(r'^(.+?\.cs)\((\d+),(\d+)\): error (CS\d+): (.*)$')
first = {}; per_file = collections.Counter()
for log in sorted(f for f in os.listdir('.') if f.endswith('.log')):
    for line in open(log, encoding='utf-8', errors='replace'):
        m = pat.match(line.strip())
        if not m: continue
        f, l, c, code, msg = m.groups(); per_file[f] += 1
        if f not in first: first[f] = (int(l), int(c), code, msg)
cache = {}
def src(f, l):
    if f not in cache: cache[f] = open(os.path.join(root, f), encoding='utf-8', errors='replace').read().split('\n')
    return cache[f][l-1]
buckets = collections.Counter(); ex = {}
for f, (l, c, code, msg) in first.items():
    s = src(f, l); tok = s[max(0,c-1):c+40]
    if re.search(r'<[A-Za-z_]*>[a-z]__|<>c|<PrivateImplementationDetails>|<[A-Za-z_]+>k__BackingField|\w<\w+>\w|<>', s): k = 'compiler-generated name (<...>)'
    elif re.search(r'__StaticArrayInitTypeSize=', s): k = 'StaticArrayInitTypeSize=N'
    elif '__Rewind' in s: k = '__Rewind marker'
    elif re.search(r'\$', s): k = '$ in identifier'
    elif re.search(r'[^\x00-\x7f]', s): k = 'non-ASCII'
    else: k = f'{code}: {msg[:50]}'
    buckets[k] += 1; ex.setdefault(k, []).append(f'{f}:{l}  {s.strip()[:140]}')
print(f'files with errors: {len(first)}  total errors: {sum(per_file.values())}')
for k, n in buckets.most_common(25):
    print(f'{n:5d}  {k}')
    for e in ex[k][:2]: print('         ', e)
