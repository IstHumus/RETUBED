"""Shared by the Sirenix body-table patches (#135, #137): apply a table of whole-method replacements.

Table format (one entry per method):
    //== FILE <tree-relative path>
    //== METHOD <regex matching the recovered signature line (unique in the file)>
    <method text>
Lines '//== USING <namespace>' after a FILE line add a using directive to that file if missing.
"""
import os, re
from _lib import read, write, replace_method, remove_type, _block_end


SSU = 'Sirenix.Serialization.Utilities.'
SHARED_TYPES = ('ReferenceEqualityComparer', 'WeakValueSetter', 'WeakValueGetter', 'ValueSetter', 'ValueGetter',
                'FastTypeComparer', 'Cache', 'ICache', 'ImmutableList')
SHARED_EXT = {'GetNiceFullName': 'TypeExtensions', 'GetNiceName': 'TypeExtensions', 'IsCastableTo': 'TypeExtensions',
              'GetCastMethodDelegate': 'TypeExtensions', 'InheritsFrom': 'TypeExtensions',
              'ImplementsOpenGenericInterface': 'TypeExtensions', 'ImplementsOpenGenericClass': 'TypeExtensions',
              'GetArgumentsOfInheritedOpenGenericInterface': 'TypeExtensions', 'IsDefined': 'MemberInfoExtensions',
              'GetAttribute': 'MemberInfoExtensions', 'SafeIsUnityNull': 'UnityExtensions'}


def disambiguate(body):
    for t in SHARED_TYPES:
        body = re.sub(r'(?<![\w.])' + t + r'\b(?=\s*[<\s(.;,)\[])', SSU + t, body)
    for ext, cls in SHARED_EXT.items():
        body = re.sub(r'((?:\w+\.)*\w+(?:\(\))?)\.' + ext + r'\(\)', lambda m: f'{SSU}{cls}.{ext}({m.group(1)})', body)
    return body


def apply_table(text, tag, label):
    entries = re.findall(r'(?ms)^//== FILE (?P<f>[^\n]+)\n(?P<rest>.*?)(?=^//== FILE |\Z)', text)
    files = {}
    for f, rest in entries:
        usings = re.findall(r'(?m)^//== USING ([^\n]+)\n', rest)
        rest = re.sub(r'(?m)^//== USING [^\n]+\n', '', rest)
        m = re.match(r'(?s)//== (?P<kind>METHOD|TYPE) (?P<rx>[^\n]+)\n(?P<body>.*)$', rest)
        if not m:
            files.setdefault(f, {'items': [], 'usings': []})['usings'] += usings; continue
        d = files.setdefault(f, {'items': [], 'usings': []})
        d['items'].append((m.group('kind'), m.group('rx'), m.group('body'))); d['usings'] += usings
    n = removed = 0
    for f, d in files.items():
        s = read(f)
        for u in d['usings']:
            if f'using {u};' not in s:
                s = re.sub(r'(?m)^(using [^\n]+;\n)(?!using )', r'\1' + f'using {u};\n', s, count=1)
        both = 'using Sirenix.Serialization.Utilities;' in s and 'using Sirenix.Utilities;' in s
        for kind, rx, body in d['items']:
            if kind == 'TYPE':
                # a whole (nested) type: its declaration line (with attribute lines above it) through its closing brace
                ms = list(re.finditer(rx, s))
                if len(ms) != 1: raise SystemExit(f'{label}: {f}: type {rx!r}: {len(ms)} matches')
                st = s.rfind('\n', 0, ms[0].start()) + 1
                while True:
                    pe = st - 1; ps = s.rfind('\n', 0, pe) + 1
                    if s[ps:pe].strip().startswith('['): st = ps
                    else: break
                end = _block_end(s, s.index('{', ms[0].end()))
                if both: body = disambiguate(body)
                first_line_tagged = re.sub(r'^([^\n]*)', lambda mm: mm.group(1) + ' ' + tag, body.rstrip('\n'), count=1)
                s = s[:st] + first_line_tagged + s[end:]
                n += 1
                continue
            if both:
                # the file also imports Sirenix.Utilities (the game's serializer uses its GlobalConfig / UnityExtensions):
                # names both namespaces define are bound, as in the game's IL, to the serializer's own copies
                body = disambiguate(body)
            lines = body.rstrip('\n').split('\n')
            # the reference marks whole classes `unsafe`; the recovered files mark methods
            needs_unsafe = bool(re.search(r'\bfixed\s*\(|\w\*[\s)]|\*\(\(?\w+\*|&\w+\b[^&]', '\n'.join(lines[1:]))) and \
                not re.search(r'\byield\b', body)
            for i, l in enumerate(lines):
                if l.strip() and not l.strip().startswith('['):
                    if needs_unsafe and not re.search(r'\bunsafe\b', l):
                        l = re.sub(r'^(\s*(?:(?:public|private|internal|protected|static|override|virtual|sealed|new|abstract|extern)\s+)*)',
                                   r'\1unsafe ', l, count=1)
                    lines[i] = l + ' ' + tag; break
            try:
                s = replace_method(s, rx, '\n'.join(lines))
            except KeyError as e:
                raise SystemExit(f'{label}: {f}: {e}')
            n += 1
        # the recovered closure / iterator classes of replaced methods are now unreferenced: drop them
        while True:
            dropped = False
            for m in re.finditer(r'(?m)^[ \t]*(?:(?:private|internal|public|sealed|static)\s+)*(?:class|struct)\s+(CG_\w+)', s):
                cg = m.group(1)
                without = remove_type(s, m.group(0).strip())
                if not re.search(r'\b' + re.escape(cg) + r'\b', without):    # no use outside the type itself
                    s = without
                    dropped = True; removed += 1
                    break
            if not dropped: break
        write(f, s)
    return n, len(files), removed
