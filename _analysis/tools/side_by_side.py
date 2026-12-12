"""Gapped methods of a recovered file next to the same-named methods of the reference source.

usage: python _analysis/tools/side_by_side.py <recovered .cs> <reference .cs> [--all] [--only NAME[,NAME]] > out.txt
  A method is 'gapped' when its body has __Rewind placeholders / notes (or --all). Methods are matched by name and
  parameter count; every reference overload of the name is printed when the count is ambiguous.
"""
import re, sys
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__file__), '..', '..', 'port', 'patches'))
from _lib import _block_end

SIG = re.compile(r'(?m)^[ \t]*(?:\[[^\]\n]*\][ \t]*\n[ \t]*)*(?:(?:public|private|internal|protected|static|override|virtual|abstract|sealed|unsafe|new|extern|readonly)\s+)+[^\n;=(]*?(?P<name>[\w.]+|this\[[^\]]*\])(?:<[^>\n]*>)?\((?P<params>[^)\n]*)\)[^\n;]*\n?[ \t]*(?:where[^\n{]*\n?[ \t]*)?\{')


# properties / indexers with accessor blocks: name 'P:Name' (indexers 'P:this'), count -1 (indexers: parameter count)
PROP = re.compile(r'(?m)^[ \t]*(?:\[[^\]\n]*\][ \t]*\n[ \t]*)*(?:(?:public|private|internal|protected|static|override|virtual|abstract|sealed|unsafe|new|extern|readonly)\s+)*'
                  r'(?!return\b|new\b|else\b|throw\b)[\w.<>\[\], ?*]+?\s+(?P<name>[\w.]+?|(?:[\w.]+\.)?this\[(?P<ip>[^\]]*)\])[ \t]*\n[ \t]*\{[ \t]*\n[ \t]*(?:\[[^\]\n]*\][ \t]*\n?[ \t]*)*(?:get|set)\b')


# explicit interface implementations have no access modifier: `void IFormatter.Serialize(object value, ...)`
SIG_EXPL = re.compile(r'(?m)^[ \t]*(?:\[[^\]\n]*\][ \t]*\n[ \t]*)*(?:unsafe\s+)?(?!return\b|new\b|else\b|throw\b|await\b)[\w.<>\[\], ?*]+?\s+(?P<name>[A-Z]\w*(?:<[^>\n()]*>)?\.[\w.]+)(?:<[^>\n]*>)?\((?P<params>[^)\n]*)\)[^\n;=]*\n?[ \t]*(?:where[^\n{]*\n?[ \t]*)?\{')


def methods(text, props=True):
    out = []
    seen = set()
    for rx in (SIG, SIG_EXPL):
      for m in rx.finditer(text):
        if m.start() in seen: continue
        seen.add(m.start())
        try:
            end = _block_end(text, m.end() - 1)
        except Exception:
            continue
        params = m.group('params').strip()
        n = 0 if not params else params.count(',') + 1 - len(re.findall(r'<[^<>]*,[^<>]*>', params))
        if rx is SIG_EXPL:
            # explicit implementation: keep the interface (without generic arguments) so it differs from a same-named method
            parts = re.sub(r'<[^<>]*>', '', m.group('name')).split('.')
            name = '.'.join(parts[-2:])
        else:
            name = m.group('name').split('.')[-1]
        out.append((name, n, text[m.start():end]))
    if props:
        for m in PROP.finditer(text):
            brace = text.index('{', m.end('name'))
            try:
                end = _block_end(text, brace)
            except Exception:
                continue
            nm = m.group('name')
            if '[' in nm:
                ip = m.group('ip').strip()
                out.append(('P:this', 0 if not ip else ip.count(',') + 1, text[m.start():end]))
            else:
                out.append(('P:' + nm.split('.')[-1], -1, text[m.start():end]))
    return out


def main():
    a = sys.argv[1:]
    rec = open(a[0], encoding='utf-8').read()
    ref = open(a[1], encoding='utf-8-sig').read()
    only = set(a[a.index('--only') + 1].split(',')) if '--only' in a else None
    refm = methods(ref)
    for name, n, body in methods(rec):
        if only and name not in only: continue
        if not only and '--all' not in a and '__Rewind' not in body: continue
        print('=' * 100)
        print('// RECOVERED')
        print(body)
        cands = [b for (rn, rc, b) in refm if rn == name and rc == n] or [b for (rn, rc, b) in refm if rn == name]
        print('// REFERENCE' + ('' if cands else ' (none)'))
        for b in cands: print(b)


if __name__ == '__main__':
    main()
