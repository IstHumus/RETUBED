"""The game's built-in Resources (Resources.Load) as a Windows AssetBundle: <content dir>/builtin_resources.unity3d.

The Quest player keeps them in data.unity3d/resources.assets (indexed by globalgamemanagers' ResourceManager), which
a PC player built from our project does not have: Resources.Load returned null for the level generator's compute
shaders (GridLightmap: Lightmap2D, HallMaskSDF, LightmapSampleCompute; LightProbeCompute), HallMask, ProcGenBlack,
SpecSphere, billboardQuad. The game code loads them through PortResources.Load (REPAIRS #101), which falls back to
this bundle.

TMP font assets that the game names in <font="..."> rich-text tags are MonoBehaviours and stay out; their source Font
(a native object: the font file) is added as "porttmp/<resource name>" (TMP_TAG_FONTS), from which PortTmpFonts
(port/REPAIRS.md #393) builds the dynamic font asset at run time.

How: resources.assets (no type trees, same Unity version, so the player reads it as is) becomes the bundle's
serialized file "CAB-porttest-builtin-resources", keeping only the objects reachable from the resources taken:
every resource whose closure stays inside resources.assets and holds no script (MonoBehaviour / MonoScript: their
scripts live in the Quest player's globalgamemanagers.assets) and no AudioClip (resources.resource). An
AssetBundle object (type and field layout copied from a content bundle) indexes them under their Resources names.
References into the Quest player's own files (sharedassets0.assets, globalgamemanagers.assets) point to a missing
file, so they load as null instead of as unrelated objects of the PC player. Streamed texture data moves into the
bundle's .resS; then pc_transcode.patch_bundle (ASTC -> BC7 / RGBAHalf, platform -> StandaloneWindows64).

  python build_resources_bundle.py --out port/unity_test_kit_out_full [--apk v200584/com.rustltd.h3vr2.apk]
"""
import os, sys, io, copy, json, zipfile, argparse, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', '_analysis', 'asset_spike'))
import UnityPy
from UnityPy.files.SerializedFile import SerializedFile
from hdog import HDOG, manifest
from pc_transcode import patch_bundle
UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
sys.path.insert(0, os.path.join(HERE, '..', '..'))
import gamever

CAB = 'CAB-porttest-builtin-resources'
MISSING = 'archive:/CAB-porttest-missing/CAB-porttest-missing'
SKIP_TYPES = {'MonoBehaviour', 'MonoScript', 'AudioClip', 'VideoClip'}
# TMP font assets reached by <font="..."> tags (VendOS / Hub UI texts, ComingSoonPanel, FacilityCampaignScreen,
# LevelDropDownItem: "VendOS/FontAwesome/FA6SDF"), as Resources names
TMP_TAG_FONTS = ['fonts & materials/vendos/fontawesome/fa6sdf']


def pptrs(x, out):
    if isinstance(x, dict):
        if set(x.keys()) == {'m_FileID', 'm_PathID'}:
            if x['m_PathID']: out.append((x['m_FileID'], x['m_PathID']))
            return
        for v in x.values(): pptrs(v, out)
    elif isinstance(x, list):
        for v in x: pptrs(v, out)


def template_assetbundle():
    """an AssetBundle object of a shipped content bundle: its type (with type tree) and field values"""
    for e in manifest(HDOG):
        if e['fourcc'] not in ('UABP', 'UABR'): continue
        with open(HDOG, 'rb') as f:
            f.seek(e['off']); data = f.read(e['size'])
        env = UnityPy.load(io.BytesIO(data))
        for sf in env.assets:
            for o in sf.objects.values():
                if o.type.name == 'AssetBundle':
                    return o, o.read_typetree()
    sys.exit('no AssetBundle object found in the content container')


def content_types(class_ids):
    """class id -> SerializedType (with its type tree) from the shipped content bundles, for engine classes"""
    found = {}
    for e in manifest(HDOG):
        if e['fourcc'] not in ('UABP', 'UABR'): continue
        with open(HDOG, 'rb') as f:
            f.seek(e['off']); data = f.read(e['size'])
        env = UnityPy.load(io.BytesIO(data))
        for sf in env.assets:
            for t in sf.types:
                if t.class_id in class_ids and t.class_id not in found and t.class_id != 114 and t.node is not None:
                    found[t.class_id] = t
        if set(class_ids) <= set(found): break
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='content folder (next to the .hdog files)')
    ap.add_argument('--apk', default=gamever.APK)
    a = ap.parse_args()

    z = zipfile.ZipFile(a.apk)
    env = UnityPy.load(io.BytesIO(z.read('assets/bin/Data/data.unity3d')))
    bundle = list(env.files.values())[0]
    sf: SerializedFile = bundle.files['resources.assets']
    gg = bundle.files['globalgamemanagers']
    gext = [None] + [e.path for e in gg.externals]
    ext = [None] + [e.path for e in sf.externals]
    rm = next(o for o in gg.objects.values() if o.type.name == 'ResourceManager').read_typetree()

    trees, closure_of = {}, {}
    def tree(pid):
        if pid not in trees:
            refs = []
            try: pptrs(sf.objects[pid].read_typetree(), refs)
            except Exception as e: refs = None
            trees[pid] = refs
        return trees[pid]

    def closure(pid):
        """(set of local path ids, ok)"""
        seen, stack, ok = set(), [pid], True
        while stack:
            p = stack.pop()
            if p in seen: continue
            if p not in sf.objects: ok = False; continue
            seen.add(p)
            o = sf.objects[p]
            if o.type.name in SKIP_TYPES: ok = False
            refs = tree(p)
            if refs is None: ok = False; continue
            for fid, q in refs:
                if fid == 0: stack.append(q)
                elif ext[fid] == 'globalgamemanagers.assets': ok = False
        return seen, ok

    taken, keep, skipped = [], set(), []
    for name, p in rm['m_Container']:
        if gext[p['m_FileID']] != 'resources.assets': continue
        pid = p['m_PathID']
        objs, ok = closure(pid)
        if not ok: skipped.append(name); continue
        taken.append((name, pid, sorted(objs)))
        keep |= objs
    # the source Font of each TMP_TAG_FONTS font asset (its m_SourceFontFile: the first PPtr to a Font in the first
    # 0x400 bytes of the MonoBehaviour, which has no type tree here), without its legacy material / texture
    for name, p in rm['m_Container']:
        if name not in TMP_TAG_FONTS or gext[p['m_FileID']] != 'resources.assets': continue
        if sf.objects[p['m_PathID']].type.name != 'MonoBehaviour': continue   # the entry's material / atlas
        raw = sf.objects[p['m_PathID']].get_raw_data()
        src = None
        for off in range(0, min(len(raw), 0x400) - 11, 4):
            fid, q = struct.unpack_from('<iq', raw, off)
            if fid == 0 and q in sf.objects and sf.objects[q].type.name == 'Font':
                src = q; break
        if src is None:
            print(f'  {name}: no source Font found'); continue
        fo = sf.objects[src]; d = fo.read_typetree()
        d['m_DefaultMaterial'] = {'m_FileID': 0, 'm_PathID': 0}
        d['m_Texture'] = {'m_FileID': 0, 'm_PathID': 0}
        if 'm_FallbackFonts' in d: d['m_FallbackFonts'] = []
        fo.save_typetree(d)
        trees[src] = []
        taken.append(('porttmp/' + name, src, [src]))
        keep.add(src)
        print(f'  porttmp/{name}: Font {d.get("m_Name")} (path id {src}, {len(d.get("m_FontData") or [])} bytes of font data)')
    for pid in list(sf.objects):
        if pid not in keep: del sf.objects[pid]

    # Unity reads a bundle's AssetBundle object at local id 1: move a kept object that has it (only if nothing kept
    # refers to it, which renumbering would break; the index below is built with the new id)
    if 1 in sf.objects:
        refs1 = [p for p in keep if any(fid == 0 and q == 1 for fid, q in (tree(p) or []))]
        if refs1: sys.exit(f'object 1 is referenced by {refs1}: renumbering not supported')
        new_id = max(sf.objects) + 1
        o1 = sf.objects.pop(1); o1.path_id = new_id; sf.objects[new_id] = o1
        taken = [(n, new_id if p == 1 else p, sorted(new_id if q == 1 else q for q in objs)) for n, p, objs in taken]
        keep = {new_id if q == 1 else q for q in keep}

    # references into the Quest player's own files -> a file that does not exist (null)
    for i, e in enumerate(sf.externals):
        if e.path in ('sharedassets0.assets', 'globalgamemanagers.assets'):
            e.path = MISSING
            if hasattr(e, 'guid'): e.guid = b'\0' * 16
            if hasattr(e, 'type'): e.type = 0

    # the AssetBundle index
    tobj, ttree = template_assetbundle()
    st = copy.copy(tobj.serialized_type)
    sf.types.append(st)
    type_id = len(sf.types) - 1
    preload, container = [], []
    for name, pid, objs in taken:
        idx = len(preload)
        preload += [{'m_FileID': 0, 'm_PathID': q} for q in objs]
        container.append((name, {'preloadIndex': idx, 'preloadSize': len(objs), 'asset': {'m_FileID': 0, 'm_PathID': pid}}))
    container.sort(key=lambda kv: kv[0])
    t = dict(ttree)
    t.update(m_Name='builtin_resources', m_AssetBundleName='builtin_resources', m_PreloadTable=preload,
             m_Container=container, m_Dependencies=[], m_IsStreamedSceneAssetBundle=False,
             m_MainAsset={'preloadIndex': 0, 'preloadSize': 0, 'asset': {'m_FileID': 0, 'm_PathID': 0}})
    if 'm_SceneHashes' in t: t['m_SceneHashes'] = []
    ab = copy.copy(tobj)
    ab.save_typetree(t)               # serialized with the template's type tree
    raw = ab.data
    ab_id = 1
    assert ab_id not in sf.objects
    ab.assets_file = sf; ab.path_id = ab_id; ab.type_id = type_id; ab.serialized_type = st; ab.data = raw
    sf.objects[ab_id] = ab

    # only the types the kept objects use, and no script references: Unity refuses a bundle whose type table lists
    # MonoBehaviour types / scripts it cannot match ("references scripts that are not compatible")
    used = sorted({o.type_id for o in sf.objects.values()})
    remap = {old: new for new, old in enumerate(used)}
    sf.types = [sf.types[i] for i in used]
    for o in sf.objects.values():
        o.type_id = remap[o.type_id]
    for t in sf.types:
        t.script_type_index = -1
    sf.script_types = []
    if getattr(sf, 'ref_types', None) is not None: sf.ref_types = []
    assert not any(t.class_id == 114 for t in sf.types), 'a MonoBehaviour type is still in use'

    # with type trees: a bundle without them must match the running player's type hashes exactly ("not compatible with
    # this newer version of the Unity runtime"); with them the player converts. The trees come from the shipped
    # content bundles - the same Quest build wrote both, so they describe these objects' layout exactly.
    need = {t.class_id for t in sf.types}
    have = content_types(need)
    from UnityPy.helpers.Tpk import get_typetree_node
    new_types = []
    for t in sf.types:
        if t.class_id in have:
            new_types.append(copy.copy(have[t.class_id]))
        else:
            # not in any content bundle (ComputeShader): UnityPy's type tree for this Unity version, which is
            # also what read these objects above
            nt = copy.copy(t); nt.node = get_typetree_node(t.class_id, sf.version)
            for n in nt.node.traverse():     # fields the generated tree leaves unset, as Unity writes them
                if n.m_TypeFlags is None: n.m_TypeFlags = 1 if n.m_Type == 'Array' else 0
                if n.m_RefTypeHash is None: n.m_RefTypeHash = 0
                if n.m_VariableCount is None: n.m_VariableCount = 0
            print(f'  class {t.class_id} ({nt.node.m_Type}): type tree from UnityPy {sf.unity_version}')
            new_types.append(nt)
    sf.types = new_types
    for t in sf.types:
        t.script_type_index = -1
        if getattr(t, 'type_dependencies', None) is None: t.type_dependencies = []
    sf._enable_type_tree = True

    # streamed data -> the bundle's .resS
    for o in sf.objects.values():
        if o.type.name in ('Texture2D', 'Cubemap', 'Texture2DArray', 'Texture3D', 'Mesh'):
            d = o.read_typetree()
            sd = d.get('m_StreamData')
            if sd and sd.get('path'):
                sd['path'] = f'archive:/{CAB}/{CAB}.resS'
                o.save_typetree(d)
    sf.mark_changed()

    # the container: only our two files
    ress = bundle.files['resources.assets.resS']
    for k in list(bundle.files):
        if k not in ('resources.assets', 'resources.assets.resS'): del bundle.files[k]
    bundle.files.clear()
    bundle.files[CAB] = sf; sf.name = CAB
    bundle.files[CAB + '.resS'] = ress
    data = bundle.save()

    stats = {}
    data = patch_bundle(data, stats)
    dst = os.path.join(a.out, 'builtin_resources.unity3d')
    open(dst, 'wb').write(data)

    # read back
    env2 = UnityPy.load(io.BytesIO(data))
    abo = next(o for f in env2.assets for o in f.objects.values() if o.type.name == 'AssetBundle').read_typetree()
    names = sorted({n for n, _ in abo['m_Container']})
    print(f'done: {dst} {len(data)/1e6:.1f} MB; {len(names)} resources ({len(taken)} entries, {len(keep)} objects), '
          f'{len(skipped)} skipped (scripts/audio/outside refs); {stats}')
    json.dump({'resources': names, 'skipped': sorted(set(skipped))},
              open(os.path.join(a.out, 'builtin_resources.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
