"""The Quest player's built-in LoadingScene (APK data.unity3d level0) for the PC player, as two AssetBundles and a
JSON file next to the content (the -footlong-content folder):

  builtin_loadingscene_assets.unity3d  from sharedassets0.assets: what level0 uses - the VoxelEnv material and its
                                       shader graph (Shader Graphs/GradientUIMesh), the 27 plane meshes, the five logo
                                       sprites and their textures
  builtin_loadingscene.unity3d         from level0: its two script-free roots as prefabs - "voxelEnvGrid Startup"
                                       (SortingGroup + 27 MeshFilter / MeshRenderer planes) and "Loading Screen"
                                       (GameObjects, RectTransforms, Canvas, CanvasRenderers); every MonoBehaviour slot
                                       is removed from the GameObjects (their scripts live in globalgamemanagers.assets
                                       and the player's files have no type trees for them)
  builtin_loadingscene.json            what the kit needs to finish the scene exactly as level0 has it: every
                                       MonoBehaviour of level0 with its decoded serialized fields (type trees borrowed
                                       from the same scripts in the shipped StartScreen content scene - same build, same
                                       layouts; the read is checked byte for byte), StartupLoadingScreen decoded by hand
                                       (float, PPtr<Transform>, PPtr<GameObject>[]), the Camera and RenderSettings
  builtin_loadingscene_reference.json  everything decoded, for reference (ViewFade volume and profile included)

The kit (PortTest.Game GameBoot / QuestLoadingScene) loads the bundles, instantiates the prefabs, adds the game's
components with these values and lets the game's own StartupLoadingScreen run the boot.

How (same method as port/unity_test_kit/tools/build_resources_bundle.py, which the PC player already loads):
objects keep their bytes; their types get the type trees of the same classes from the shipped content bundles (the
same Quest build wrote both); references into the Quest player's own files go to a missing file (null); streamed data
moves into the bundle's .resS; pc_transcode.patch_bundle converts ASTC textures and retargets to StandaloneWindows64.

  python build_loadingscene_bundle.py --out port/unity_test_kit_out_full [--apk v200584/com.rustltd.h3vr2.apk]
"""
import os, sys, io, copy, json, zipfile, argparse, struct
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
KIT_TOOLS = os.path.join(ROOT, 'port', 'unity_test_kit', 'tools')
sys.path.insert(0, KIT_TOOLS)
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'asset_spike'))
sys.path.insert(0, os.path.join(ROOT, 'port'))
import UnityPy
from build_resources_bundle import template_assetbundle, content_types


def pptrs(x, out):
    """every PPtr in a read type tree. Unlike build_resources_bundle.pptrs this also walks tuples: UnityPy returns
    map entries (Material m_TexEnvs, ...) as (key, value) tuples, so that version never sees a material's textures."""
    if isinstance(x, dict):
        if set(x.keys()) == {'m_FileID', 'm_PathID'}:
            if x['m_PathID']: out.append((x['m_FileID'], x['m_PathID']))
            return
        for v in x.values(): pptrs(v, out)
    elif isinstance(x, (list, tuple)):
        for v in x: pptrs(v, out)
from pc_transcode import patch_bundle
from hdog import manifest, catalog, read_bundle
import gamever
UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'

ASSETS_CAB = 'CAB-porttest-loadingscene-assets'
SCENE_CAB = 'CAB-porttest-loadingscene'
ASSETS_BUNDLE = 'builtin_loadingscene_assets'
SCENE_BUNDLE = 'builtin_loadingscene'
MISSING = 'archive:/CAB-porttest-missing/CAB-porttest-missing'
ROOTS = ['voxelEnvGrid Startup', 'Loading Screen']
NATIVE_KEEP = {'GameObject', 'Transform', 'RectTransform', 'MeshFilter', 'MeshRenderer', 'SortingGroup', 'Canvas',
               'CanvasRenderer'}
ASSET_TYPES = {'Material', 'Texture2D', 'Mesh', 'Shader', 'Sprite'}
SKIP_FIELDS = {'m_GameObject', 'm_Enabled', 'm_Script', 'm_Name', 'm_EditorHideFlags', 'm_EditorClassIdentifier'}


def load_player(apk):
    z = zipfile.ZipFile(apk)
    env = UnityPy.load(io.BytesIO(z.read('assets/bin/Data/data.unity3d')))
    bundle = list(env.files.values())[0]
    return env, bundle


# ---------- type trees of the scripts, from the shipped StartScreen scene (it has every level0 script but one) ----------
def content_script_trees():
    m = {b['name']: b for b in manifest() if b['fourcc'] in ('UABR', 'UABP')}
    cat, _ = catalog()
    name = 'footlong.base_StartScreen'
    env = UnityPy.load(io.BytesIO(read_bundle(m[name]['off'], m[name]['size'])))
    for dn in ['footlong.base'] + cat['BundleDependencyMap'].get(name, []):
        if dn in m: env.load_file(io.BytesIO(read_bundle(m[dn]['off'], m[dn]['size'])), name=dn)
    trees, seen = {}, set()
    for f in list(env.files.values()):
        sfs = [v for v in (f.files.values() if hasattr(f, 'files') else [f]) if hasattr(v, 'objects')]
        for sf in sfs:
            for o in sf.objects.values():
                if o.type.name != 'MonoBehaviour' or o.serialized_type is None or o.serialized_type.node is None: continue
                key = (sf.name, o.type_id)
                if key in seen: continue
                seen.add(key)
                try:
                    s = o.read(check_read=False).m_Script.read()
                except Exception:
                    seen.discard(key); continue      # an object of this type whose script does not resolve: try the next
                cls = f'{s.m_Namespace}.{s.m_ClassName}'.lstrip('.')
                trees.setdefault(cls, o.serialized_type.node)
    return trees


def script_of(files, sf, reader):
    """(assembly, 'Namespace.Class') of a MonoBehaviour in a player file (no type tree): PPtr<MonoScript> at +16"""
    raw = reader.get_raw_data()
    fid, = struct.unpack_from('<i', raw, 16); pid, = struct.unpack_from('<q', raw, 20)
    target = sf if fid == 0 else files.get(os.path.basename(sf.externals[fid - 1].path))
    s = target.objects[pid].read()
    return s.m_AssemblyName.replace('.dll', ''), f'{s.m_Namespace}.{s.m_ClassName}'.lstrip('.')


# ---------- level0 decoding ----------
class Level0:
    def __init__(self, bundle, script_trees, native_types):
        self.files = {os.path.basename(k): v for k, v in bundle.files.items()}
        self.sf = self.files['level0']
        self.sa = self.files['sharedassets0.assets']
        self.ext = [None] + [os.path.basename(e.path) for e in self.sf.externals]
        self.trees = script_trees
        self.native = native_types
        self.paths = {}          # GameObject path id -> path
        self.go_of = {}          # component path id -> GameObject path id
        self.comps = {}          # GameObject path id -> [component path ids]
        for o in self.sf.objects.values():
            if o.type.name == 'GameObject':
                d = self.read_native(o)
                self.comps[o.path_id] = [c['component']['m_PathID'] for c in d['m_Component']]
                for c in self.comps[o.path_id]: self.go_of[c] = o.path_id
        parent, name = {}, {}
        for o in self.sf.objects.values():
            if o.type.name in ('Transform', 'RectTransform'):
                d = self.read_native(o)
                go = d['m_GameObject']['m_PathID']
                f = d['m_Father']['m_PathID']
                parent[go] = self.go_of.get(f) if f else None
        for o in self.sf.objects.values():
            if o.type.name == 'GameObject': name[o.path_id] = self.read_native(o)['m_Name']
        for go in name:
            p, x = [], go
            while x is not None: p.append(name[x]); x = parent.get(x)
            self.paths[go] = '/'.join(reversed(p))
        self.by_path = {v: k for k, v in self.paths.items()}
        if len(self.by_path) != len(self.paths): sys.exit('level0 GameObject paths are not unique')

    def read_native(self, o):
        t = self.native.get(o.class_id)
        return o.read_typetree(nodes=t.node) if t is not None else o.read_typetree(check_read=False)

    def root_of(self, go):
        return self.paths[go].split('/')[0]

    def describe_ref(self, ptr, want_assets):
        fid, pid = ptr['m_FileID'], ptr['m_PathID']
        if pid == 0: return {'kind': 'ref', 'refKind': 'none'}
        if fid == 0:
            o = self.sf.objects.get(pid)
            if o is None: return {'kind': 'ref', 'refKind': 'unsupported', 'note': f'missing local {pid}'}
            t = o.type.name
            if t == 'GameObject': return {'kind': 'ref', 'refKind': 'gameobject', 'path': self.paths[pid]}
            go = self.go_of.get(pid)
            if t in ('Transform', 'RectTransform'): return {'kind': 'ref', 'refKind': 'transform', 'path': self.paths[go]}
            if t == 'MonoBehaviour':
                asm, cls = script_of(self.files, self.sf, o)
                return {'kind': 'ref', 'refKind': 'component', 'path': self.paths[go], 'type': f'{cls}, {asm}'}
            return {'kind': 'ref', 'refKind': 'component', 'path': self.paths[go], 'type': f'UnityEngine.{t}, UnityEngine'}
        if self.ext[fid] == 'sharedassets0.assets':
            o = self.sa.objects.get(pid)
            if o is not None and o.type.name in ASSET_TYPES:
                want_assets.add(pid)
                return {'kind': 'ref', 'refKind': 'asset', 'key': asset_key(o), 'note': o.type.name}
            return {'kind': 'ref', 'refKind': 'unsupported',
                    'note': f'sharedassets0 {o.type.name if o else "?"} {o.peek_name() if o else pid}'}
        return {'kind': 'ref', 'refKind': 'unsupported', 'note': f'{self.ext[fid]} {pid}'}

    def encode(self, name, v, want_assets):
        """one serialized field -> {name, kind, value|values|...} or None (not representable; the kit leaves it)"""
        if isinstance(v, bool): return {'name': name, 'kind': 'value', 'value': '1' if v else '0'}
        if isinstance(v, (int, float)): return {'name': name, 'kind': 'value', 'value': repr(v)}
        if isinstance(v, str): return {'name': name, 'kind': 'string', 'value': v}
        if isinstance(v, dict):
            k = set(v)
            if k == {'m_FileID', 'm_PathID'}: return dict(name=name, **self.describe_ref(v, want_assets))
            if k in ({'x', 'y'}, {'x', 'y', 'z'}, {'x', 'y', 'z', 'w'}):
                return {'name': name, 'kind': 'vector', 'values': [float(v[c]) for c in 'xyzw' if c in v]}
            if k == {'r', 'g', 'b', 'a'}: return {'name': name, 'kind': 'color', 'values': [float(v[c]) for c in 'rgba']}
            if k == {'m_Bits'}: return {'name': name, 'kind': 'layermask', 'value': str(v['m_Bits'])}
            if k == {'m_Left', 'm_Right', 'm_Top', 'm_Bottom'}:
                return {'name': name, 'kind': 'rectoffset', 'values': [float(v[c]) for c in ('m_Left', 'm_Right', 'm_Top', 'm_Bottom')]}
            return None
        if isinstance(v, list):
            if all(isinstance(x, dict) and set(x) == {'m_FileID', 'm_PathID'} for x in v):
                return {'name': name, 'kind': 'reflist', 'refs': [self.describe_ref(x, want_assets) for x in v]}
            return None
        return None

    def monobehaviours(self, want_assets):
        out, reference = [], []
        for go, comps in sorted(self.comps.items(), key=lambda kv: self.paths[kv[0]]):
            for order, c in enumerate(comps):
                o = self.sf.objects[c]
                if o.type.name != 'MonoBehaviour': continue
                asm, cls = script_of(self.files, self.sf, o)
                raw = o.get_raw_data()
                enabled = raw[12] != 0
                rec = {'path': self.paths[go], 'type': f'{cls}, {asm}', 'enabled': enabled, 'order': order, 'fields': []}
                if cls == 'Footlong.StartupLoadingScreen':
                    tree = decode_startup_loading_screen(raw)
                elif cls in self.trees:
                    tree = o.read_typetree(nodes=self.trees[cls])       # checked: must consume every byte
                else:
                    sys.exit(f'no type tree for {cls} on {self.paths[go]}')
                skipped = []
                for k, v in tree.items():
                    if k in SKIP_FIELDS: continue
                    e = self.encode(k, v, want_assets)
                    if e is None: skipped.append(k)
                    else: rec['fields'].append(e)
                rec['skipped'] = skipped
                out.append(rec)
                reference.append({'path': self.paths[go], 'type': cls, 'enabled': enabled, 'fields': tree})
        return out, reference


def decode_startup_loading_screen(raw):
    """StartupLoadingScreen (not in any content bundle): header (m_GameObject 12, m_Enabled 4, m_Script 12, m_Name),
    then float _distFromPlayer, PPtr<Transform> _playerHead, PPtr<GameObject>[] screens (StartupLoadingScreen.cs)"""
    off = 28
    n, = struct.unpack_from('<i', raw, off); off += 4 + n; off = (off + 3) & ~3
    dist, = struct.unpack_from('<f', raw, off); off += 4
    hf, hp = struct.unpack_from('<iq', raw, off); off += 12
    cnt, = struct.unpack_from('<i', raw, off); off += 4
    screens = []
    for _ in range(cnt):
        f, p = struct.unpack_from('<iq', raw, off); off += 12
        screens.append({'m_FileID': f, 'm_PathID': p})
    if off != len(raw): sys.exit(f'StartupLoadingScreen: decoded {off} of {len(raw)} bytes')
    return {'_distFromPlayer': dist, '_playerHead': {'m_FileID': hf, 'm_PathID': hp}, 'screens': screens}


def asset_key(o):
    return f'loadingscene/{o.type.name.lower()}/{(o.peek_name() or str(o.path_id)).lower()}'


# ---------- bundle writing ----------
def finish_bundle(bundle, sf, cab, ress_name, keep, container, deps, native_types, out_path, tobj, ttree):
    """sf keeps only `keep`; gets an AssetBundle object at id 1 indexing `container` [(name, pid, preload pptrs)];
    types from the content bundles; streamed data into <cab>.resS; then pc_transcode. Returns the bundle bytes."""
    for pid in list(sf.objects):
        if pid not in keep: del sf.objects[pid]
    st = copy.copy(tobj.serialized_type)
    sf.types.append(st)
    type_id = len(sf.types) - 1
    preload, cont = [], []
    for name, pid, objs in container:
        idx = len(preload)
        preload += objs
        cont.append((name, {'preloadIndex': idx, 'preloadSize': len(objs), 'asset': {'m_FileID': 0, 'm_PathID': pid}}))
    cont.sort(key=lambda kv: kv[0])
    t = dict(ttree)
    t.update(m_Name=os.path.splitext(os.path.basename(out_path))[0], m_AssetBundleName=os.path.splitext(os.path.basename(out_path))[0],
             m_PreloadTable=preload, m_Container=cont, m_Dependencies=deps, m_IsStreamedSceneAssetBundle=False,
             m_MainAsset={'preloadIndex': 0, 'preloadSize': 0, 'asset': {'m_FileID': 0, 'm_PathID': 0}})
    if 'm_SceneHashes' in t: t['m_SceneHashes'] = []
    ab = copy.copy(tobj)
    ab.save_typetree(t)
    raw = ab.data
    if 1 in sf.objects: sys.exit(f'{cab}: object 1 still taken')
    ab.assets_file = sf; ab.path_id = 1; ab.type_id = type_id; ab.serialized_type = st; ab.data = raw
    sf.objects[1] = ab

    used = sorted({o.type_id for o in sf.objects.values()})
    remap = {old: new for new, old in enumerate(used)}
    sf.types = [sf.types[i] for i in used]
    for o in sf.objects.values(): o.type_id = remap[o.type_id]
    new_types = []
    for ty in sf.types:
        if ty.class_id == 142: new_types.append(ty); continue
        if ty.class_id not in native_types: sys.exit(f'{cab}: no content type tree for class {ty.class_id}')
        new_types.append(copy.copy(native_types[ty.class_id]))
    sf.types = new_types
    for ty in sf.types:
        ty.script_type_index = -1
        if getattr(ty, 'type_dependencies', None) is None: ty.type_dependencies = []
    for o in sf.objects.values(): o.serialized_type = sf.types[o.type_id]
    sf.script_types = []
    if getattr(sf, 'ref_types', None) is not None: sf.ref_types = []
    if any(ty.class_id == 114 for ty in sf.types): sys.exit(f'{cab}: a MonoBehaviour type is still in use')
    sf._enable_type_tree = True

    for o in sf.objects.values():
        if o.type.name in ('Texture2D', 'Mesh'):
            d = o.read_typetree()
            sd = d.get('m_StreamData')
            if sd and sd.get('path'):
                sd['path'] = f'archive:/{cab}/{cab}.resS'
                o.save_typetree(d)
    sf.mark_changed()
    ress = bundle.files.get(ress_name) if ress_name else None
    bundle.files.clear()
    bundle.files[cab] = sf; sf.name = cab
    if ress is not None: bundle.files[cab + '.resS'] = ress
    data = bundle.save()
    stats = {}
    data = patch_bundle(data, stats)
    open(out_path, 'wb').write(data)
    return data, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='content folder (the -footlong-content folder)')
    ap.add_argument('--apk', default=gamever.APK)
    a = ap.parse_args()

    print('type trees of the scripts (StartScreen content scene) ...')
    script_trees = content_script_trees()
    print(f'  {len(script_trees)} script classes')
    # GameObject, Transform, RectTransform, MeshFilter, MeshRenderer, SortingGroup, Canvas, CanvasRenderer, Material,
    # Texture2D, Mesh, Shader, Sprite (every one is in the shipped content; a class missing there would scan it all)
    native_types = content_types({1, 4, 224, 33, 23, 210, 223, 222, 21, 28, 43, 48, 213})
    tobj, ttree = template_assetbundle()

    # ---- decode level0 (first player copy) ----
    env1, b1 = load_player(a.apk)
    l0 = Level0(b1, script_trees, native_types)
    want_assets = set()
    mbs, reference = l0.monobehaviours(want_assets)

    # level0's native objects of the two roots
    keep_scene, roots = set(), {}
    for go, path in l0.paths.items():
        if path.split('/')[0] not in ROOTS: continue
        if '/' not in path: roots[path] = go
        keep_scene.add(go)
        for c in l0.comps[go]:
            o = l0.sf.objects[c]
            if o.type.name in NATIVE_KEEP: keep_scene.add(c)
            elif o.type.name != 'MonoBehaviour': sys.exit(f'level0: unexpected component {o.type.name} on {path}')
    if set(roots) != set(ROOTS): sys.exit(f'level0 roots found: {sorted(roots)}')
    # assets those natives use
    sa_ext = [i + 1 for i, e in enumerate(l0.sf.externals) if os.path.basename(e.path) == 'sharedassets0.assets']
    for pid in keep_scene:
        refs = []
        pptrs(l0.read_native(l0.sf.objects[pid]), refs)
        for fid, q in refs:
            if fid in sa_ext: want_assets.add(q)
            elif fid == 0 and q not in keep_scene and l0.sf.objects[q].type.name != 'MonoBehaviour':
                sys.exit(f'level0 object {pid} refers to local {q} ({l0.sf.objects[q].type.name}) outside the kept set')
            elif fid != 0 and fid not in sa_ext and os.path.basename(l0.sf.externals[fid - 1].path) != 'unity default resources':
                print(f'  note: level0 object {pid} refers to {l0.sf.externals[fid - 1].path} {q} (left as is)')

    # ---- assets bundle (second player copy, sharedassets0) ----
    env2, b2 = load_player(a.apk)
    sa = {os.path.basename(k): v for k, v in b2.files.items()}['sharedassets0.assets']
    sa_ext_names = [None] + [os.path.basename(e.path) for e in sa.externals]
    keep_assets, stack = set(), list(want_assets)
    while stack:
        p = stack.pop()
        if p in keep_assets: continue
        o = sa.objects[p]
        if o.type.name not in ASSET_TYPES: sys.exit(f'sharedassets0 {p} is a {o.type.name}: not an asset type this bundle takes')
        keep_assets.add(p)
        refs = []
        pptrs(o.read_typetree(nodes=native_types[o.class_id].node, check_read=False), refs)
        for fid, q in refs:
            if fid == 0: stack.append(q)
            elif sa_ext_names[fid] == 'globalgamemanagers.assets': print(f'  note: {o.peek_name()} refers to globalgamemanagers.assets {q} (null on PC)')
    if 1 in keep_assets: sys.exit('sharedassets0 object 1 is needed: renumbering not implemented for the assets file')
    for e in sa.externals:
        if os.path.basename(e.path) in ('globalgamemanagers.assets',):
            e.path = MISSING
            if hasattr(e, 'guid'): e.guid = b'\0' * 16
            if hasattr(e, 'type'): e.type = 0
    cont_assets = []
    for p in sorted(keep_assets):
        o = sa.objects[p]
        refs = []
        pptrs(o.read_typetree(nodes=native_types[o.class_id].node, check_read=False), refs)
        closure = {p} | {q for fid, q in refs if fid == 0}
        cont_assets.append((asset_key(o), p, [{'m_FileID': 0, 'm_PathID': q} for q in sorted(closure)]))
    assets_out = os.path.join(a.out, ASSETS_BUNDLE + '.unity3d')
    data_a, stats_a = finish_bundle(b2, sa, ASSETS_CAB, 'sharedassets0.assets.resS', keep_assets, cont_assets, [],
                                    native_types, assets_out, tobj, ttree)
    print(f'assets bundle: {assets_out} {len(data_a) / 1e6:.1f} MB, {len(keep_assets)} objects; {stats_a}')

    # ---- scene-objects bundle (level0 of the first copy) ----
    sf = l0.sf
    # GameObjects lose their MonoBehaviour slots; object 1 moves (the AssetBundle object must be 1)
    new1 = max(sf.objects) + 1 if 1 in keep_scene else None
    def fix_refs(x):
        if isinstance(x, dict):
            if set(x) == {'m_FileID', 'm_PathID'}:
                if new1 and x['m_FileID'] == 0 and x['m_PathID'] == 1: x['m_PathID'] = new1
                return
            for v in x.values(): fix_refs(v)
        elif isinstance(x, list):
            for v in x: fix_refs(v)
    for pid in keep_scene:
        o = sf.objects[pid]
        node = native_types[o.class_id].node
        d = o.read_typetree(nodes=node)
        if o.type.name == 'GameObject':
            d['m_Component'] = [c for c in d['m_Component'] if sf.objects[c['component']['m_PathID']].type.name != 'MonoBehaviour']
        fix_refs(d)
        o.save_typetree(d, nodes=node)
    if new1:
        o1 = sf.objects.pop(1); o1.path_id = new1; sf.objects[new1] = o1
        keep_scene = {new1 if q == 1 else q for q in keep_scene}
        roots = {k: (new1 if v == 1 else v) for k, v in roots.items()}
    for e in sf.externals:
        base = os.path.basename(e.path)
        if base == 'sharedassets0.assets':
            e.path = f'archive:/{ASSETS_CAB}/{ASSETS_CAB}'
        elif base == 'globalgamemanagers.assets':
            e.path = MISSING
        else:
            continue
        if hasattr(e, 'guid'): e.guid = b'\0' * 16
        if hasattr(e, 'type'): e.type = 0
    cont_scene = []
    for rname, gpid in roots.items():
        members = []
        for q in sorted(keep_scene):
            orig = 1 if (new1 and q == new1) else q
            go = orig if sf.objects[q].type.name == 'GameObject' else l0.go_of.get(orig)
            if go is not None and l0.root_of(go) == rname: members.append(q)
        pre = [{'m_FileID': 0, 'm_PathID': q} for q in members]
        ext_refs = set()
        for q in members:
            refs = []
            pptrs(sf.objects[q].read_typetree(nodes=native_types[sf.objects[q].class_id].node), refs)
            ext_refs |= {(fid, p) for fid, p in refs if fid in sa_ext}
        pre += [{'m_FileID': fid, 'm_PathID': p} for fid, p in sorted(ext_refs)]
        cont_scene.append((f'loadingscene/prefab/{rname.lower()}', gpid, pre))
    scene_out = os.path.join(a.out, SCENE_BUNDLE + '.unity3d')
    data_s, stats_s = finish_bundle(b1, sf, SCENE_CAB, None, keep_scene, cont_scene, [ASSETS_BUNDLE],
                                    native_types, scene_out, tobj, ttree)
    print(f'scene bundle: {scene_out} {len(data_s) / 1e6:.2f} MB, {len(keep_scene)} objects; {stats_s}')

    # ---- the JSON for the kit ----
    env3, b3 = load_player(a.apk)
    files3 = {os.path.basename(k): v for k, v in b3.files.items()}
    l0b = files3['level0']
    cam = next(o for o in l0b.objects.values() if o.type.name == 'Camera')
    camd = cam.read_typetree(nodes=native_types[20].node) if 20 in native_types else cam.read_typetree(check_read=False)
    rs = next(o for o in l0b.objects.values() if o.type.name == 'RenderSettings').read_typetree(check_read=False)
    camera = {
        'path': l0.paths[camd['m_GameObject']['m_PathID']],
        'clearFlags': camd['m_ClearFlags'], 'backgroundColor': [camd['m_BackGroundColor'][c] for c in 'rgba'],
        'nearClip': camd['near clip plane'], 'farClip': camd['far clip plane'], 'fieldOfView': camd['field of view'],
        'depth': camd['m_Depth'], 'cullingMask': camd['m_CullingMask']['m_Bits'], 'hdr': bool(camd['m_HDR']),
        'msaa': bool(camd['m_AllowMSAA']), 'allowDynamicResolution': bool(camd['m_AllowDynamicResolution']),
        'occlusionCulling': bool(camd['m_OcclusionCulling']), 'targetEye': camd['m_TargetEye'],
        'stereoSeparation': camd['m_StereoSeparation'], 'stereoConvergence': camd['m_StereoConvergence'],
    }
    probe = rs['m_AmbientProbe']
    render = {
        'fog': bool(rs['m_Fog']), 'fogColor': [rs['m_FogColor'][c] for c in 'rgba'], 'fogMode': rs['m_FogMode'],
        'fogDensity': rs['m_FogDensity'], 'linearFogStart': rs['m_LinearFogStart'], 'linearFogEnd': rs['m_LinearFogEnd'],
        'ambientMode': rs['m_AmbientMode'], 'ambientIntensity': rs['m_AmbientIntensity'],
        'ambientSkyColor': [rs['m_AmbientSkyColor'][c] for c in 'rgba'],
        'ambientEquatorColor': [rs['m_AmbientEquatorColor'][c] for c in 'rgba'],
        'ambientGroundColor': [rs['m_AmbientGroundColor'][c] for c in 'rgba'],
        'subtractiveShadowColor': [rs['m_SubtractiveShadowColor'][c] for c in 'rgba'],
        'skybox': rs['m_SkyboxMaterial']['m_PathID'] != 0, 'customReflection': rs['m_CustomReflection']['m_PathID'] != 0,
        'defaultReflectionMode': rs['m_DefaultReflectionMode'], 'defaultReflectionResolution': rs['m_DefaultReflectionResolution'],
        'reflectionBounces': rs['m_ReflectionBounces'], 'reflectionIntensity': rs['m_ReflectionIntensity'],
        'haloStrength': rs['m_HaloStrength'], 'flareStrength': rs['m_FlareStrength'], 'flareFadeSpeed': rs['m_FlareFadeSpeed'],
        'ambientProbe': [probe[f'sh[{i:2d}]'] for i in range(27)],
    }
    if render['skybox'] or render['customReflection']: sys.exit('level0 RenderSettings now has a skybox / custom reflection: extend the tool')
    doc = {'version': 1, 'source': os.path.basename(a.apk) + ' data.unity3d level0',
           'assetsBundle': ASSETS_BUNDLE + '.unity3d', 'sceneBundle': SCENE_BUNDLE + '.unity3d',
           'prefabs': [{'name': n, 'key': f'loadingscene/prefab/{n.lower()}'} for n in ROOTS],
           'components': mbs, 'camera': camera, 'renderSettings': render}
    jpath = os.path.join(a.out, SCENE_BUNDLE + '.json')
    json.dump(doc, open(jpath, 'w', encoding='utf-8'), indent=1)
    json.dump(reference, open(os.path.join(a.out, SCENE_BUNDLE + '_reference.json'), 'w', encoding='utf-8'), indent=1, default=str)

    # ---- read back ----
    for path in (assets_out, scene_out):
        e = UnityPy.load(open(path, 'rb').read())
        abo = next(o for f in e.assets for o in f.objects.values() if o.type.name == 'AssetBundle').read_typetree()
        n = 0
        for f in e.assets:
            for o in f.objects.values():
                o.read_typetree(); n += 1
        print(f'read back {os.path.basename(path)}: {n} objects, container {[k for k, _ in abo["m_Container"]]}')
    unsupported = [(c['path'], c['type'], f['name'], f.get('note')) for c in mbs for f in c['fields']
                   if f.get('refKind') == 'unsupported']
    print(f'json: {jpath}: {len(mbs)} components; references the kit cannot resolve (left as built): {unsupported}')
    print('fields not representable (left as built):', {c['path'] + ' ' + c['type'].split(',')[0]: c['skipped'] for c in mbs if c['skipped']})


if __name__ == '__main__':
    main()
