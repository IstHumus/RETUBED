"""String literals of one method, recovered vs reference, in order of appearance (to see version differences).

usage: python _analysis/tools/sbs_strings.py <recovered .cs> <reference .cs> <Name>[/paramcount]
"""
import re, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from side_by_side import methods
from make_bodies import preprocess, RENAME, rename

STR = re.compile(r'"((?:[^"\\]|\\.)*)"')


def strs(body):
    b = re.sub(r'__Rewind\.\w+(?:<[^>]*>)?\("(?:[^"\\]|\\.)*"\)', '', body)
    b = re.sub(r"'(?:[^'\\]|\\.)'", "''", b)
    b = re.sub(r'//[^\n]*', '', b)
    return STR.findall(b)


rec = open(sys.argv[1], encoding='utf-8').read()
ref = preprocess(open(sys.argv[2], encoding='utf-8-sig').read())
ref = rename(ref)
want = sys.argv[3]
name, _, cnt = want.partition('/')
for label, text in (('RECOVERED', rec), ('REFERENCE', ref)):
    for n, c, b in methods(text):
        if n == name and (not cnt or c == int(cnt)):
            print(f'--- {label} {n}/{c}')
            for s in strs(b): print('   ' + s[:150])
