"""Compile the open-source Odin Serializer reference (read-only, _analysis/reference/odin-serializer) as the game's AOT
configuration would have it (no CAN_EMIT, no UNITY_EDITOR), with the Unity references of the compile gate, and with the
OdinSerializer namespace renamed to Sirenix.Serialization in a scratch copy, so its API can be diffed against the game's.

usage: python _analysis/tools/build_oss_odin.py   -> _analysis/v200584/scratch_sirenix/oss/OdinSerializer.dll (+ .log)
"""
import os, re, sys, glob, shutil, subprocess
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
REF = os.path.join(ROOT, '_analysis', 'reference', 'odin-serializer', 'OdinSerializer')
OUT = os.path.join(ROOT, '_analysis', 'v200584', 'scratch_sirenix', 'oss')
if '--ref' in sys.argv: REF = os.path.abspath(sys.argv[sys.argv.index('--ref') + 1])
if '--out' in sys.argv: OUT = os.path.abspath(sys.argv[sys.argv.index('--out') + 1])
RSP_IN = os.path.join(ROOT, '_analysis', 'compile_gate', 'sir', 'Sirenix.Serialization.Config.rsp')
sys.path.insert(0, os.path.join(ROOT, 'port')); import localpaths  # machine-specific folders (local_paths.env)
CSC = os.path.join(localpaths.get('UNITY_EDITOR_DATA'), 'DotNetSdkRoslyn', 'csc.dll')

if os.path.isdir(OUT): shutil.rmtree(OUT)
src = os.path.join(OUT, 'src')
files = []
for f in glob.glob(os.path.join(REF, '**', '*.cs'), recursive=True):
    t = open(f, encoding='utf-8-sig').read()
    t = re.sub(r'\bOdinSerializer\b', 'Sirenix.Serialization', t)
    q = os.path.join(src, os.path.relpath(f, REF))
    os.makedirs(os.path.dirname(q), exist_ok=True)
    open(q, 'w', encoding='utf-8').write(t)
    files.append(q)
# older revisions call .NET Framework-only emit overloads (AppDomain.DefineDynamicAssembly ...) outside #if CAN_EMIT;
# an extension shim lets them compile for the API comparison (the game's build has no FormatterEmitter anyway)
shim = os.path.join(src, '__OldEmitShim.cs')
open(shim, 'w', encoding='utf-8').write('''namespace System { internal static class __OldEmitShim {
    public static System.Reflection.Emit.AssemblyBuilder DefineDynamicAssembly(this AppDomain d, System.Reflection.AssemblyName n, System.Reflection.Emit.AssemblyBuilderAccess a) { return null; }
    public static System.Reflection.Emit.AssemblyBuilder DefineDynamicAssembly(this AppDomain d, System.Reflection.AssemblyName n, System.Reflection.Emit.AssemblyBuilderAccess a, string dir) { return null; }
    public static System.Reflection.Emit.ModuleBuilder DefineDynamicModule(this System.Reflection.Emit.AssemblyBuilder b, string n, bool x) { return null; }
    public static System.Reflection.Emit.ModuleBuilder DefineDynamicModule(this System.Reflection.Emit.AssemblyBuilder b, string n, string f) { return null; }
} }''')
files.append(shim)
lines = []
for l in open(RSP_IN, encoding='utf-8-sig').read().split('\n'):
    l = l.strip()
    if not l or l.endswith('.cs') or l.endswith('.cs"'): continue
    if l.startswith('-out:'): continue
    if l.startswith('-define:') and ('UNITY_EDITOR' in l or 'CAN_EMIT' in l or 'NET_STANDARD' in l): continue   # the game's Sirenix DLLs target .NET Framework 4.7.1
    if l.startswith('-r:') and 'Sirenix' in l: continue
    lines.append(l)
lines.append('-out:"' + os.path.join(OUT, 'OdinSerializer.dll') + '"')
lines.append('-nowarn:CS0618,CS0649,CS0169,CS0414,CS0162,CS0168,CS0219')
lines += ['"' + f + '"' for f in files]
rsp = os.path.join(OUT, 'oss.rsp')
open(rsp, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
r = subprocess.run(['dotnet', CSC, '@' + rsp], capture_output=True, text=True, cwd=os.path.join(ROOT, 'unity', 'PortT3'))
open(os.path.join(OUT, 'build.log'), 'w', encoding='utf-8').write(r.stdout + r.stderr)
errs = [l for l in r.stdout.split('\n') if ': error ' in l]
print(f'{len(files)} files, exit {r.returncode}, {len(errs)} errors')
for l in errs[:15]: print('  ' + l[-220:])
