"""Developer tool: compare two source trees byte for byte.

usage: python recomp/dev/tree_compare.py <treeA> <treeB> [--max N]
Prints the counts, then files only in A, only in B, and files that differ (with the first differing line).
Exit code 0 when the trees are identical.
"""
import os
import sys


def files(root):
    res = {}
    for dp, dns, fns in os.walk(root):
        for fn in fns:
            p = os.path.join(dp, fn)
            res[os.path.relpath(p, root).replace(os.sep, '/')] = p
    return res


def first_diff(a, b):
    la = open(a, 'rb').read().split(b'\n')
    lb = open(b, 'rb').read().split(b'\n')
    for i, (x, y) in enumerate(zip(la, lb)):
        if x != y:
            return f'line {i + 1}: A {x[:120]!r} | B {y[:120]!r}'
    return f'length: A {len(la)} lines, B {len(lb)} lines'


def main():
    a, b = sys.argv[1], sys.argv[2]
    mx = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 50
    fa, fb = files(a), files(b)
    only_a = sorted(set(fa) - set(fb))
    only_b = sorted(set(fb) - set(fa))
    diff = [k for k in sorted(set(fa) & set(fb)) if open(fa[k], 'rb').read() != open(fb[k], 'rb').read()]
    print(f'A {len(fa)} files, B {len(fb)} files; only in A {len(only_a)}, only in B {len(only_b)}, differ {len(diff)}')
    for k in only_a[:mx]: print('  only A:', k)
    for k in only_b[:mx]: print('  only B:', k)
    for k in diff[:mx]: print('  differ:', k, '-', first_diff(fa[k], fb[k]))
    sys.exit(0 if not (only_a or only_b or diff) else 1)


if __name__ == '__main__':
    main()
