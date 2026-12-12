"""Developer tool: a unified diff that keeps the files' own line endings (the repo stores CRLF files as they are, with
no conversion, so `git apply` needs the CR bytes in the diff).

usage: python recomp/dev/make_diff.py <repo-relative path> <modified copy> [<path> <copy> ...] > change.diff
Apply with:  git apply change.diff   (from the repo root)
"""
import difflib
import sys


def main():
    a = sys.argv[1:]
    out = sys.stdout.buffer
    for rel, mod in zip(a[0::2], a[1::2]):
        old = open(rel, 'rb').read().decode('utf-8').splitlines(keepends=True)
        new = open(mod, 'rb').read().decode('utf-8').splitlines(keepends=True)
        out.write(f'diff --git a/{rel} b/{rel}\n'.encode())
        for line in difflib.unified_diff(old, new, f'a/{rel}', f'b/{rel}', n=3):
            if not line.endswith('\n'):
                line += '\n\\ No newline at end of file\n'
            out.write(line.encode('utf-8'))


if __name__ == '__main__':
    main()
