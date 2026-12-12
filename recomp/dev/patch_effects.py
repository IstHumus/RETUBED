"""Compare what each patch did on two builds (or two runs): the first thing to read when moving to a new game build.

    python patch_effects.py <effects.json of the build that works> <effects.json of the new build> [--all]

Each file is written by `convert.py ... --patch-effects` to <work>/patch/effects.json: per patch, the files it changed
(with the change in line count), added and removed, its exit code and its last lines of output.

Most patches do not fail when their target is gone: 153 of them leave with exit 0 when the file they repair is not in
the tree, and the global ones just report a count of zero. This report is how such a patch is found. In order:

  FAILED        exit code not 0 (an anchored text or a method was not found: the loud case)
  DID NOTHING   changed files before, none now
  SKIPPED       printed that it skipped or that its target is not in the tree
  FEWER FILES   touched files before that it did not touch now (each is named)
  COUNTS        the numbers it printed differ (e.g. "326 constraints" before, "291" now)
  LINES         same files, different change in line count
  new / gone    a patch that is in one record only

With --all, patches that did the same on both are listed too. Exit 1 when anything is FAILED, DID NOTHING or SKIPPED.
"""
import argparse
import json
import re
import sys

SKIP_WORDS = re.compile(r'not in this tree|SKIPPED|skipped|anchor .* no \d+-line block|already applied', re.I)


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def touched(p):
    return set(p['changed']) | set(p['added']) | set(p['removed'])


def numbers(said):
    return [re.findall(r'\d+', ln) for ln in said]


def compare(old, new):
    """[(rank, label, patch name, [detail lines])]"""
    res = []
    a, b = old['patches'], new['patches']
    for name in sorted(set(a) | set(b)):
        if name not in b:
            res.append((6, 'gone', name, [])); continue
        if name not in a:
            res.append((6, 'new', name, [f'touched {len(touched(b[name]))} files'])); continue
        p, q = a[name], b[name]
        tp, tq = touched(p), touched(q)
        tail = [f'    said: {ln}' for ln in q['said'][-3:]]
        if q['rc'] != 0:
            res.append((0, 'FAILED', name, [f'exit {q["rc"]} (before: {p["rc"]})'] + tail)); continue
        if tp and not tq:
            res.append((1, 'DID NOTHING', name, [f'touched {len(tp)} files before'] + tail)); continue
        skip = [ln for ln in q['said'] if SKIP_WORDS.search(ln)]
        if skip and not any(SKIP_WORDS.search(ln) for ln in p['said']):
            res.append((2, 'SKIPPED', name, [f'    said: {ln}' for ln in skip[-3:]])); continue
        if tp - tq:
            lost = sorted(tp - tq)
            res.append((3, 'FEWER FILES', name, [f'{len(lost)} of {len(tp)} files not touched now'] +
                        [f'    {r}' for r in lost[:12]] + (['    ...'] if len(lost) > 12 else []))); continue
        if numbers(p['said']) != numbers(q['said']):
            res.append((4, 'COUNTS', name, [f'    before: {ln}' for ln in p['said'][-2:]] +
                        [f'    now:    {ln}' for ln in q['said'][-2:]])); continue
        diff = sorted(r for r in tp & tq if p['changed'].get(r) != q['changed'].get(r))
        if diff or tq - tp:
            res.append((5, 'LINES', name, [f'{len(diff)} files changed by a different number of lines, '
                                           f'{len(tq - tp)} more files touched'] + [f'    {r}' for r in diff[:8]])); continue
        res.append((9, 'same', name, []))
    return sorted(res, key=lambda r: (r[0], r[2]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('old')
    ap.add_argument('new')
    ap.add_argument('--all', action='store_true')
    a = ap.parse_args()
    old, new = load(a.old), load(a.new)
    print(f'{old.get("build")}: {len(old["patches"])} patches over {old.get("files")} files   ->   '
          f'{new.get("build")}: {len(new["patches"])} patches over {new.get("files")} files')
    res = compare(old, new)
    counts = {}
    for rank, label, name, detail in res:
        counts[label] = counts.get(label, 0) + 1
        if label == 'same' and not a.all:
            continue
        print(f'{label:12s} {name}' + (f'  {detail[0]}' if detail and not detail[0].startswith('    ') else ''))
        for ln in detail:
            if ln.startswith('    '):
                print(ln)
    print(', '.join(f'{n} {label}' for label, n in counts.items()))
    sys.exit(1 if any(r[0] <= 2 for r in res) else 0)


if __name__ == '__main__':
    main()
