"""Find Rewind's "lost assignment" pattern: a local declared at the top of a method with a default (0f, 0, null...)
that the decompiled control flow assigns on some paths only, in a method with goto labels. IL2CPP computed the value
on every path (often into a register before a branch) and Rewind kept the assignment on one of them, so the other
paths read the default: HandCollider.ExecuteFixedUpdate's velocity limit (REPAIRS #127), PathPlugin.SetOrientation's
2D position x (#123). Candidates only: loop-carried variables and closures also match; review each.

usage: python _analysis/tools/lostassign.py <file or dir>... [--all]   (default: methods with goto labels only)
"""
import os, re, sys, glob

SIG = re.compile(r'^\t+(?:\[[^\]]*\]\s*)*(?:(?:public|private|internal|protected|static|override|virtual|abstract|sealed|unsafe|async|extern|new|readonly)\s+)+[^\n;=]*\([^;]*$')
INIT = re.compile(r'^\t\t\t(float|int|long|ulong|uint|double|byte|bool|short|Vector2|Vector3|Quaternion|object|string|[A-Z]\w*) (\w+) = (0f|0L|0uL|0u|0|0\.0|false|null|default(?:\(\w+\))?);\s*$')


def scan(path, all_methods):
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    out = []
    i = 0
    while i < len(lines):
        if SIG.match(lines[i]) and i + 1 < len(lines) and lines[i + 1].strip() == '{':
            ind = re.match(r'^(\t*)', lines[i]).group(1)
            j = i + 2
            while j < len(lines) and lines[j] != ind + '}': j += 1
            body = lines[i + 2:j]
            has_goto = any(re.match(r'^\t+IL_[0-9a-f]+:', l) for l in body)
            if has_goto or all_methods:
                for k, l in enumerate(body[:60]):
                    m = INIT.match(l)
                    if not m: continue
                    v = m.group(2)
                    rx_assign = re.compile(r'(?<![\w.])' + v + r'\s*=[^=]')
                    rx_use = re.compile(r'(?<![\w.])' + v + r'\b')
                    assigns = [n for n, x in enumerate(body) if n != k and rx_assign.search(x)]
                    reads = [n for n, x in enumerate(body) if n != k and rx_use.search(x) and not re.search(r'(?<![\w.])' + v + r'\s*=[^=]', x)]
                    # an out-argument assigns too
                    outs = [n for n, x in enumerate(body) if re.search(r'\bout ' + v + r'\b', x)]
                    if assigns and reads and not outs:
                        first_read = min(reads)
                        out.append((i + 1, lines[i].strip()[:90], v, [i + 3 + a for a in assigns][:5], [i + 3 + r for r in reads][:5]))
            i = j
        i += 1
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    files = []
    for a in args:
        files += glob.glob(os.path.join(a, '**', '*.cs'), recursive=True) if os.path.isdir(a) else [a]
    for f in sorted(files):
        for ln, sig, v, assigns, reads in scan(f, '--all' in sys.argv):
            print(f'{f}:{ln} {sig} | {v} assigned@{assigns} read@{reads}')


if __name__ == '__main__':
    main()
