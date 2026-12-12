"""VAs of methods by name (from the dump.cs index dtdis.py builds). usage: python _analysis/tools/dtfind.py <regex on 'Class::Method'>"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dtdis
rx = re.compile(sys.argv[1])
for va, name in sorted(dtdis.va_index().items()):
    if rx.search(name): print(f'{va:#x}  {name}')
