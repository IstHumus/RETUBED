"""Developer tool: derive recomp/assemblies.json (how each recovered assembly is compiled) from the response files a Unity
player build wrote (Library/Bee/artifacts/<hash>P.dag/<Assembly>.rsp). Run once per Unity / package change; the
converter itself never needs Unity.

usage: python recomp/dev/derive_assemblies.py <Bee player dag folder> [--out recomp/assemblies.json]

Only names are kept: defines, compiler options, the simple names of referenced assemblies, and which source-generator
group each assembly used. No paths (the converter resolves names against the player's Managed folder and its own output).
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# compile order: recovered third-party first (the studio's code references them), then the studio's assemblies
ORDER = ['I2.Runtime', 'DOTween', 'DOTween.Modules', 'Sirenix.OdinInspector.Attributes', 'Sirenix.Utilities',
         'Sirenix.Serialization.Config', 'Sirenix.Serialization', 'TechniePhysicsCreator', 'Oculus.Haptics',
         'LoopScrollRect.Runtime', 'BrewedInk.MarkdownSupport.Markdig', 'BrewedInk.MarkdownSupport.Highlight',
         'BrewedInk.MarkdownSupport', 'atmoky.truespatialfmod.runtime',
         'Footlong.Content.System', 'Footlong.Save', 'Footlong.Damage', 'FootlongAI', 'Footlong.Ballistics',
         'Footlong.Content.Definitions', 'Footlong', 'Footlong.Platforms.Meta', 'Assembly-CSharp',
         'PortTest.Game']
# assemblies whose source is not the recovered tree: folder in the project (as Unity has it) <- folder in this repo
OUTSIDE = {'PortTest.Game': ('Assets/PortTest/Game', 'port/unity_test_kit/Assets/PortTest/Game')}
# references a player does not contain and the recovered code does not use (test framework)
DROP = {'nunit.framework'}


def generator_group(path):
    p = path.replace('\\', '/')
    if '/Tools/BuildPipeline/Unity.SourceGenerators/' in p:
        return 'unity'
    if '/com.unity.entities/Unity.Entities/SourceGenerators/' in p:
        return 'entities'
    raise SystemExit(f'unknown analyzer {path}')


def parse(rsp):
    refs, defines, options, gens = [], [], [], []
    with open(rsp, encoding='utf-8') as f:
        text = f.read()
    for line in text.split('\n'):
        line = line.strip()
        if not line or line.startswith('"'):
            continue   # sources
        if line.startswith('-define:'):
            defines.append(line[8:]); continue
        m = re.match(r'-r:"?(.+?)"?$', line)
        if m:
            n = os.path.basename(m.group(1))
            n = n[:-4] if n.lower().endswith('.dll') else n
            n = n[:-4] if n.endswith('.ref') else n
            if n not in DROP and n not in refs:
                refs.append(n)
            continue
        m = re.match(r'-analyzer:"?(.+?)"?$', line)
        if m:
            g = generator_group(m.group(1))
            if g not in gens: gens.append(g)
            continue
        if line.startswith(('-out:', '-refout:', '/additionalfile:', '-target:')):
            continue
        options.append(line)
    return refs, defines, options, gens


def main():
    a = sys.argv[1:]
    dag = a[0]
    out = a[a.index('--out') + 1] if '--out' in a else os.path.join(HERE, '..', 'assemblies.json')
    common_defines = common_options = None
    asms = []
    for name in ORDER:
        refs, defines, options, gens = parse(os.path.join(dag, name + '.rsp'))
        if common_defines is None:
            common_defines, common_options = defines, options
        entry = {'name': name, 'generators': gens, 'references': refs}
        if name in OUTSIDE:
            entry['dir'], entry['repo_dir'] = OUTSIDE[name]
        extra_d = [d for d in defines if d not in common_defines]
        less_d = [d for d in common_defines if d not in defines]
        extra_o = [o for o in options if o not in common_options]
        less_o = [o for o in common_options if o not in options]
        if extra_d: entry['defines_add'] = extra_d
        if less_d: entry['defines_remove'] = less_d
        if extra_o: entry['options_add'] = extra_o
        if less_o: entry['options_remove'] = less_o
        asms.append(entry)
    doc = {
        'about': 'How the converter compiles each recovered assembly (derived from a Unity 6000.3.3f1 Windows Mono player '
                 'build by recomp/dev/derive_assemblies.py). references: simple assembly names, resolved first against '
                 'the assemblies this run compiled, then against the player Managed folder. generators: "unity" = '
                 'Unity.SourceGenerators (MonoScript table), "entities" = com.unity.entities source generators.',
        'unity': '6000.3.3f1',
        'defines': common_defines,
        'options': common_options,
        'assemblies': asms,
    }
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f, indent=1)
        f.write('\n')
    print(f'{len(asms)} assemblies -> {os.path.normpath(out)}')


if __name__ == '__main__':
    main()
