"""Methods with compile errors from a gap_inventory.py listing.

usage: python _analysis/tools/inv_errors.py <inventory.txt> [--all]   (--all: also methods with placeholders only)
"""
import re, sys, os
cur = None; rows = []
for l in open(sys.argv[1], encoding='utf-8'):
    if not l.startswith('    ') and not l.startswith('TOTAL'):
        cur = re.split(r'[\\/]', l.strip())[-1]; continue
    m = re.match(r'\s+(\d+) ph\s+(\d+) err\s+(.*)', l)
    if m and (int(m.group(2)) or '--all' in sys.argv):
        rows.append((cur, int(m.group(2)), int(m.group(1)), m.group(3)[:120]))
print(len(rows), 'methods')
for r in rows:
    print(f'{r[1]:3d} err {r[2]:4d} ph  {r[0]:36s} {r[3]}')
