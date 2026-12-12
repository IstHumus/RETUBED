"""Per-method inventory of Rewind placeholders and compile errors in a tree.

usage: python _analysis/tools/gap_inventory.py <tree> [ugate .log]...
  prints, per file, each method with placeholders (__Rewind.Opaque / Effect / Reference / Fail) or compile errors
"""
import os, re, sys, glob, collections

SIG = re.compile(r'^\t+(?:\[[^\]]*\]\s*)*(?:(?:public|private|internal|protected|static|override|virtual|abstract|sealed|unsafe|async|extern|new|readonly)\s+)+[^\n;=]*\([^;]*$')


def main():
    root = sys.argv[1]
    errs = collections.defaultdict(list)
    for lg in sys.argv[2:]:
        for l in open(lg, encoding='utf-8', errors='replace'):
            m = re.match(r'^(.+?)\((\d+),(\d+)\): error (\w+): (.*)$', l.strip())
            if m:
                errs[os.path.normcase(os.path.abspath(m.group(1)))].append((int(m.group(2)), m.group(4)))
    out = []
    tot_ph = tot_err = 0
    for f in sorted(glob.glob(os.path.join(root, '**', '*.cs'), recursive=True)):
        if 'PortCompat' in f or f.endswith('__Rewind.cs'): continue
        lines = open(f, encoding='utf-8', errors='replace').read().split('\n')
        cur = None; stats = collections.OrderedDict()
        fe = {ln for ln, _ in errs.get(os.path.normcase(os.path.abspath(f)), [])}
        for i, l in enumerate(lines, 1):
            if SIG.match(l) and not l.strip().startswith('//'):
                cur = f'{i}: {l.strip()[:110]}'
            n = len(re.findall(r'__Rewind\.(?:Opaque|Effect|Reference|Fail)', l))
            e = 1 if i in fe else 0
            if n or e:
                st = stats.setdefault(cur, [0, 0]); st[0] += n; st[1] += e
                tot_ph += n; tot_err += e
        if stats:
            out.append(os.path.relpath(f, root))
            for k, (n, e) in stats.items():
                out.append(f'    {n:3d} ph {e:2d} err  {k}')
    print('\n'.join(out))
    print(f'TOTAL placeholders {tot_ph}, error lines {tot_err}')


if __name__ == '__main__':
    main()
