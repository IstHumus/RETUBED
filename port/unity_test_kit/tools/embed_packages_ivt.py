"""Embed com.unity.entities + com.unity.collections in a project and let the recovered assemblies see their internals.

python embed_packages_ivt.py --project <UnityProject>

Why: IL2CPP inlined Entities/Collections code (ComponentLookup indexers, ArchetypeChunk accessors, chunk iteration,
UnsafeHashMap enumerators, ...) into the game's methods, so the recovered C# reads their `internal` members directly
(~900 CS0122 in the real compile). Those members are what the shipped game executed; the exact, cheap fix is
[InternalsVisibleTo] for the studio assemblies - the same mechanism these packages already use for Unity's own
assemblies. Re-sugaring the inlined code to the public API is optional later clean-up.

What it does: copies each package from Library/PackageCache into Packages/<name> (an embedded package overrides the
registry version; same version and content, plus one file) and adds Port.InternalsVisibleTo.cs next to the runtime
asmdef. Re-run after deleting Packages/<name> or changing the Unity version. Open the project afterwards (batch mode
is fine) so Unity recompiles the packages.
"""
import os, sys, glob, shutil, argparse, json

STUDIO = ['Footlong', 'FootlongAI', 'Footlong.Ballistics', 'Footlong.Content.Definitions', 'Footlong.Content.System',
          'Footlong.Damage', 'Footlong.Save', 'Footlong.Platforms.Meta', 'Assembly-CSharp']
# package -> runtime assemblies (asmdef names) to open up
TARGETS = {'com.unity.entities': ['Unity.Entities', 'Unity.Transforms', 'Unity.Scenes', 'Unity.Entities.Hybrid'],
           'com.unity.collections': ['Unity.Collections']}
FILE = 'Port.InternalsVisibleTo.cs'
STRIP_READONLY = {'ComponentLookup.cs', 'BufferLookup.cs', 'InternalCompilerInterface.cs'}
# private fields the inlined code reads (InternalsVisibleTo does not reach private members): declared `internal` in the
# embedded copy. file name -> field names. Only the access modifier changes.
WIDEN = {
    ('com.unity.entities', 'ComponentLookup.cs'): ['m_Access', 'm_Cache', 'm_TypeIndex', 'm_GlobalSystemVersion', 'm_IsZeroSized'],
    ('com.unity.entities', 'BufferLookup.cs'): ['m_Access', 'm_Cache', 'm_TypeIndex', 'm_GlobalSystemVersion', 'm_IsReadOnly', 'm_InternalCapacity'],
    ('com.unity.entities', 'InternalCompilerInterface.cs'): ['_ptr'],
    ('com.unity.entities', 'ArchetypeChunkArray.cs'): ['m_IndexArray', 'm_ManagedComponentStore', 'm_EntityComponentStore',
                                                    'm_BasePointer', 'm_Stride', 'm_InternalCapacity', 'm_Length'],
    ('com.unity.entities', 'EntityManager.cs'): ['m_EntityDataAccess'],
    ('com.unity.entities', 'DynamicBuffer.cs'): ['m_Buffer', 'm_InternalCapacity'],
    ('com.unity.entities', 'EnabledRefRW.cs'): ['m_Ptr'],
    ('com.unity.entities', 'EnabledRefRO.cs'): ['m_Ptr'],
    ('com.unity.entities', 'EntityQueryBuilder.cs'): ['_allocator'],
    ('com.unity.entities', 'EnabledMask.cs'): ['m_Ptr', 'm_OffsetInBits', 'm_PtrChunkDisabledCount'],
    ('com.unity.collections', 'UnsafeList.cs'): ['padding'],
}


def widen(project):
    import re
    for (pkg, fname), names in WIDEN.items():
        files = glob.glob(os.path.join(project, 'Packages', pkg, '**', fname), recursive=True)
        for f in files:
            s = open(f, encoding='utf-8-sig').read(); n = 0
            # undo the first version of this tool, which put `internal` in front of a same-line attribute
            s = re.sub(r'(?m)^([ \t]*)internal (\[[^\]\n]*\])\s+(?:(?:private|internal)\s+)?', r'\1\2 internal ', s)
            # undo an earlier version that took statements ('return m_X;') for declarations
            s = re.sub(r'(?m)^([ \t]*)internal (return|throw|yield|await|else|goto|case|new) ', r'\1\2 ', s)
            for name in names:
                # [attributes] [private|internal] [readonly] [unsafe] Type NAME;   (idempotent; Type is never a keyword)
                s, k = re.subn(r'(?m)^([ \t]*(?:\[[^\]\n]*\]\s*)*)(?:(?:private|internal)\s+)?'
                               r'((?:readonly\s+)?(?:unsafe\s+)?(?!(?:return|throw|yield|await|else|goto|case|new)\b)[\w.]+(?:<[^;\n=]*?>)?\**\s+' + re.escape(name) + r'\s*;)',
                               r'\1internal \2', s)
                n += k
            # the inlined constructors (GetComponentLookup, UncheckedRefRO(ptr), ...) assign these: not readonly either
            # (only where the inlined code writes them; EnabledRefRO/RW are readonly structs and stay as they are)
            s = re.sub(r'(?m)^([ \t]*internal )(SafeBitRef m_Ptr;)', r'\1readonly \2', s) if fname.startswith('EnabledRef') else s
            for name in (names if fname in STRIP_READONLY else []):
                s, k = re.subn(r'(?m)^([ \t]*(?:\[[^\]\n]*\]\s*)*internal\s+)readonly\s+((?:unsafe\s+)?[\w.]+(?:<[^;\n=]*?>)?\**\s+'
                               + re.escape(name) + r'\s*;)', r'\1\2', s)
                n += k
            s, k = re.subn(r'public readonly unsafe struct (UncheckedRefR[OW]<T>)', r'public unsafe struct \1', s); n += k
            if n:
                open(f, 'w', encoding='utf-8').write(s)
                print(f'  widened {n} field declaration(s) in {os.path.relpath(f, project)}')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--project', required=True); a = ap.parse_args()
    cache = os.path.join(a.project, 'Library', 'PackageCache')
    for pkg, asms in TARGETS.items():
        dst = os.path.join(a.project, 'Packages', pkg)
        if not os.path.isdir(dst):
            src = glob.glob(os.path.join(cache, pkg + '@*'))
            if len(src) != 1: sys.exit(f'{pkg}: expected one cached copy in {cache}, found {src} (open the project once first)')
            shutil.copytree(src[0], dst)
            print(f'{pkg}: embedded from {os.path.basename(src[0])}')
        for asm in asms:
            asmdefs = [f for f in glob.glob(os.path.join(dst, '**', asm + '.asmdef'), recursive=True)
                       if json.load(open(f, encoding='utf-8-sig')).get('name') == asm]
            if not asmdefs: print(f'  {asm}: no asmdef, skipped'); continue
            d = os.path.dirname(asmdefs[0])
            src = '// Added by port/unity_test_kit/tools/embed_packages_ivt.py: the recovered game code (IL2CPP inlined this\n' \
                  '// package\'s internals into it) may use internal members, exactly as the shipped build did.\n' \
                  'using System.Runtime.CompilerServices;\n\n' + ''.join(f'[assembly: InternalsVisibleTo("{s}")]\n' for s in STUDIO)
            open(os.path.join(d, FILE), 'w', encoding='utf-8').write(src)
            print(f'  {asm}: {os.path.relpath(os.path.join(d, FILE), a.project)}')
    widen(a.project)


if __name__ == '__main__':
    main()
