"""RETUBED: put the game's world textures in the mipmap limit group the Texture Quality setting moves.

    python mipgroups.py <content dir> [--jobs N] [--check] [--bundles NAME,NAME]   (--bundles: developers only)

The Recomp Graphics row "Texture Quality" (port/unity_test_kit/Assets/PortTest/Game/RecompGraphics.cs) changes the
offset of one texture mipmap limit group, GROUP, and never the global limit. Only textures whose serialized
m_MipmapLimitGroupName names that group get smaller, so everything else keeps its full size by construction: the UI,
sprites and atlases, item icons, the in-game screens, scope reticles, data textures, anything not known here, and every
texture a plugin makes or loads. The group itself is in the player's QualitySettings (RenderParity creates it, offset 0).

WHAT IT DOES (tag): a texture goes in the group when it is a world texture by the content's own references (RULE):
  * a Texture2D with more than one mip level, that does not already ignore the limit or name a group,
  * that some Material uses (any texture slot), in any bundle of the module set (references cross bundles: by CAB),
  * that no Sprite or SpriteAtlas uses (the UI, icons, the in-game screens),
  * whose largest side is over SMALL px (small textures are mostly data, icons, gradients; they free little),
  * whose name does not say reticle, noise, or lut (scope reticles, data).
Textures only scripts reference (item icons: ItemDef.Icon is a Texture2D) or set at run time stay out: they stay sharp.
Only the group name changes; every other byte of every object stays as converted (checked in the tests). The bundles
are re-packed (LZ4, as the converter writes them) and the container files rewritten one at a time (<file>.part, then
replaced): the free space needed at most is the largest file. The converter's record (recomp_content.json) gets the new
sizes and hashes of the files it lists, so its stages stay up to date; porttest_index.json gets the new offsets.

WHEN it runs: never by itself. The player presses "Build texture quality options" in the RETUBED window's Options
(gui.py textures -> build_for_install). From then on every build of that install keeps them built (rl_build.py
keep_textures: an update, a new conversion, the pre-order DLC), and Quest mods' new world textures join the group when
the game's content is built for it (h3mod.py texture_options_built). A player who never pressed the button never pays.
tag() stamps its work in recomp_mipgroups.json (STAMP): up_to_date() says whether the files are still the ones it
tagged, with this tool; the game checks the stamp's file sizes (RecompGraphics.ReadBuilt, game_built here) and greys the
row out otherwise, so the row is never live over untagged content. --bundles tags only those bundles and stamps the
work as partial (never up to date): for proving the mechanism on a few bundles of a converted game.
"""
import os, re, sys, io, json, time, struct, hashlib, argparse, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hdog

GROUP = 'RecompWorld'
SMALL = 256
DATA_NAME = re.compile(r'reticle|noise|lut', re.I)
STAMP = 'recomp_mipgroups.json'
RECORD = 'recomp_content.json'
INDEX = 'porttest_index.json'
VERSION = 1
BUNDLE_KINDS = ('UABR', 'UABP')


def tool_hash():
    with open(os.path.abspath(__file__), 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


# ------------------------------------------------------------------------------------------------------------ rule
def is_world(tex, used_by_material, used_by_sprite):
    """RULE for one texture: tex = dict(name, width, height, mips, ignore, group)"""
    if (tex.get('mips') or 1) <= 1 or tex.get('ignore') or tex.get('group'):
        return False
    if not used_by_material or used_by_sprite:
        return False
    if max(tex.get('width') or 0, tex.get('height') or 0) <= SMALL:
        return False
    return not DATA_NAME.search(tex.get('name') or '')


def world_set(scans):
    """the keys (CAB, path id) of the world textures, from scan_bundle results of every bundle of the module set"""
    mat, spr, tex = set(), set(), {}
    for s in scans:
        tex.update({tuple(k): v for k, v in s['tex']})
        mat.update(tuple(k) for k in s['mat'])
        spr.update(tuple(k) for k in s['spr'])
    return {k for k, t in tex.items() if is_world(t, k in mat, k in spr)}


# ------------------------------------------------------------------------------------------------------------ scan
def _unitypy():
    import UnityPy
    UnityPy.config.FALLBACK_UNITY_VERSION = '6000.3.3f1'
    return UnityPy


def _ref(obj, pptr):
    """a PPtr as (CAB name, path id), or None"""
    if not isinstance(pptr, dict):
        return None
    fid, pid = pptr.get('m_FileID', 0), pptr.get('m_PathID', 0)
    if not pid:
        return None
    if fid == 0:
        return (obj.assets_file.name, pid)
    try:
        return (os.path.basename(obj.assets_file.externals[fid - 1].path), pid)
    except (IndexError, AttributeError):
        return None


def _pairs(v):
    """a serialized map as (key, value) pairs (UnityPy gives lists of pairs or of {first, second})"""
    for kv in v or []:
        if isinstance(kv, (list, tuple)) and len(kv) == 2:
            yield kv[0], kv[1]
        elif isinstance(kv, dict):
            yield kv.get('first'), kv.get('second', {})


def scan_bundle(data):
    """textures [(key, info)], material texture refs [key], sprite texture refs [key] of one bundle (bytes)"""
    env = _unitypy().load(data)
    tex, mat, spr = [], [], []
    for o in env.objects:
        tn = o.type.name
        if tn == 'Texture2D':
            d = o.read_typetree()
            tex.append([[o.assets_file.name, o.path_id],
                        dict(name=d.get('m_Name'), width=d.get('m_Width'), height=d.get('m_Height'), mips=d.get('m_MipCount'),
                             ignore=bool(d.get('m_IgnoreMipmapLimit')), group=d.get('m_MipmapLimitGroupName') or '')])
        elif tn == 'Material':
            d = o.read_typetree()
            for _, v in _pairs(d.get('m_SavedProperties', {}).get('m_TexEnvs')):
                r = _ref(o, (v or {}).get('m_Texture'))
                if r: mat.append(list(r))
        elif tn == 'Sprite':
            d = o.read_typetree()
            for k in ('texture', 'alphaTexture'):
                r = _ref(o, d.get('m_RD', {}).get(k))
                if r: spr.append(list(r))
        elif tn == 'SpriteAtlas':
            d = o.read_typetree()
            for _, v in _pairs(d.get('m_RenderDataMap')):
                for k in ('texture', 'alphaTexture'):
                    r = _ref(o, (v or {}).get(k))
                    if r: spr.append(list(r))
    return dict(tex=tex, mat=mat, spr=spr)


def tag_bundle(data, keys, group=GROUP):
    """the bundle (bytes) with every texture of keys in the group; (bytes, count). Unchanged bytes when none is in it."""
    env = _unitypy().load(data)
    n = 0
    for o in env.objects:
        if o.type.name != 'Texture2D' or (o.assets_file.name, o.path_id) not in keys:
            continue
        d = o.read_typetree()
        if d.get('m_MipmapLimitGroupName') == group:
            continue
        d['m_MipmapLimitGroupName'] = group
        o.save_typetree(d)
        n += 1
    return (env.file.save(packer='lz4'), n) if n else (data, 0)


def _scan_job(job):
    path, name, off, size = job
    with open(path, 'rb') as f:
        f.seek(off)
        data = f.read(size)
    r = scan_bundle(data)
    r['bundle'] = name
    return r


def _tag_job(job):
    path, name, off, size, keys = job
    with open(path, 'rb') as f:
        f.seek(off)
        data = f.read(size)
    out, n = tag_bundle(data, {tuple(k) for k in keys})
    return name, out, n


# ------------------------------------------------------------------------------------------------------------ files
def _str7(s):
    b = s.encode('utf-8'); n = len(b); out = bytearray()
    while True:
        x = n & 0x7F; n >>= 7
        out.append(x | (0x80 if n else 0))
        if not n:
            return bytes(out) + b


def module_files(content):
    """the converted module files (the converter's record: bundles and addons outputs; else footlong.base*.hdog)"""
    files = []
    try:
        with open(os.path.join(content, RECORD), encoding='utf-8') as f:
            st = json.load(f).get('stages', {})
        for s in ('bundles', 'addons'):
            files += [n for n in st.get(s, {}).get('outputs', {}) if n.endswith('.hdog')]
    except (OSError, ValueError):
        pass
    if not files:
        files = sorted(n for n in os.listdir(content) if n.startswith('footlong.base') and n.endswith('.hdog'))
    return [n for n in files if os.path.isfile(os.path.join(content, n))]


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(8 << 20)
            if not b:
                return h.hexdigest()
            h.update(b)


def rewrite_container(path, replace, results, step=None):
    """<path> with the bundle entries named in replace swapped for what results yields ((name, bytes) in the file's
    entry order; bytes None: kept as it was), everything else copied as it was, entry order kept. Written to
    <path>.part, then put in place; only one replacement is held in memory at a time. step(bytes done): progress.
    Returns (manifest, size, sha256) of the new file."""
    old = hdog.manifest(path)
    tmp = path + '.part'
    h = hashlib.sha256()
    new = []
    done = 0
    results = iter(results)
    with open(path, 'rb') as src, open(tmp, 'wb') as out:
        def w(b):
            out.write(b); h.update(b)
        w(b'HDOG\0')
        for e in old:
            off = out.tell()
            data = None
            if e['name'] in replace and e['fourcc'] in BUNDLE_KINDS:
                name, data = next(results)
                if name != e['name']:
                    raise OSError(f'{os.path.basename(path)}: {name} came where {e["name"]} was expected')
            if data is not None:
                if off + len(data) >= 1 << 32:
                    raise OSError(f'{os.path.basename(path)}: past 4 GiB with {e["name"]}')
                w(data)
                size = len(data)
            else:
                src.seek(e['off'])
                left = e['size']
                while left:
                    b = src.read(min(left, 8 << 20))
                    if not b:
                        raise OSError(f'{os.path.basename(path)}: {e["name"]} is cut short')
                    w(b); left -= len(b)
                size = e['size']
            new.append(dict(name=e['name'], off=off, size=size, fourcc=e['fourcc']))
            done += e['size']
            if step:
                step(done)
        moff = out.tell()
        for e in new:
            w(struct.pack('<II', e['off'], e['size']) + _str7(e['name']) + e['fourcc'].encode('latin1'))
        w(struct.pack('<II', len(new), moff))
        size = out.tell()
    back = hdog.manifest(tmp)
    if [(x['name'], x['off'], x['size']) for x in back] != [(x['name'], x['off'], x['size']) for x in new]:
        os.remove(tmp)
        raise OSError(f'{os.path.basename(path)}: the new manifest does not read back')
    os.replace(tmp, path)
    return new, size, h.hexdigest()


def clean_parts(content):
    """what a stopped run leaves: <file>.part beside the module files (the files themselves are whole)"""
    for n in os.listdir(content):
        if n.endswith(('.hdog.part', '.link')):
            try:
                os.remove(os.path.join(content, n))
            except OSError:
                pass


def _write_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def _update_index(content, first_manifest):
    """porttest_index.json: the bundle offsets of footlong.base.hdog. Returns its new (size, sha256), or None."""
    p = os.path.join(content, INDEX)
    try:
        with open(p, encoding='utf-8') as f:
            idx = json.load(f)
    except (OSError, ValueError):
        return None
    by = {e['name']: e for e in first_manifest}
    for b in idx.get('bundles', []):
        e = by.get(b.get('name'))
        if e:
            b['offset'], b['size'] = e['off'], e['size']
    _write_json(p, idx)
    return os.path.getsize(p), _sha256(p)


def _recorded_sha(content, name):
    """the converter's hash of an output it recorded, when the file still has the recorded size"""
    try:
        with open(os.path.join(content, RECORD), encoding='utf-8') as f:
            man = json.load(f)
    except (OSError, ValueError):
        return None
    size = os.path.getsize(os.path.join(content, name))
    for st in man.get('stages', {}).values():
        meta = (st.get('outputs') or {}).get(name) if isinstance(st, dict) else None
        if isinstance(meta, dict) and meta.get('size') == size:
            return meta.get('sha256')
    return None


def _update_record(content, name, size, sha):
    """the converter's record of one output file, so its stage stays up to date"""
    p = os.path.join(content, RECORD)
    try:
        with open(p, encoding='utf-8') as f:
            man = json.load(f)
    except (OSError, ValueError):
        return
    for st in man.get('stages', {}).values():
        outs = st.get('outputs') if isinstance(st, dict) else None
        if isinstance(outs, dict) and name in outs:
            outs[name] = {'size': size, 'sha256': sha}
    _write_json(p, man)


# ------------------------------------------------------------------------------------------------------------ stamp
def read_stamp(content):
    try:
        with open(os.path.join(content, STAMP), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def up_to_date(content, verify=False):
    """the module files are the ones this tool tagged (sizes; with verify, hashes too), with this tool, completely"""
    st = read_stamp(content)
    if not st or st.get('version') != VERSION or st.get('tool') != tool_hash() or st.get('partial'):
        return False
    files = module_files(content)
    if not files or sorted(files) != sorted(st.get('files', {})):
        return False
    for n in files:
        p = os.path.join(content, n)
        meta = st['files'][n]
        if os.path.getsize(p) != meta.get('size'):
            return False
        if verify and _sha256(p) != meta.get('sha256'):
            return False
    return True


# ------------------------------------------------------------------------------------------------------------ tag
def _say(text, frac=None):
    print(text, flush=True)


def tag(content, jobs=0, bundles=None, progress=_say, after_file=None):
    """Puts the world textures of the converted content in GROUP and stamps the work. bundles: only those (a set of
    bundle names; the stamp then says partial). progress(text, fraction 0..1 or None). after_file(name): called when a
    module file was rewritten (the install links it into the game folder). Returns the stamp. Raises OSError when a
    file cannot be written (each file is replaced whole or not at all). Run again after a stop: it goes on, as every
    texture already in the group is left as it is."""
    from multiprocessing import Pool
    t0 = time.time()
    content = os.path.abspath(content)
    clean_parts(content)
    files = module_files(content)
    if not files:
        raise OSError(f'{content}: no converted module files')
    entries = []
    for n in files:
        p = os.path.join(content, n)
        entries += [(p, e['name'], e['off'], e['size']) for e in hdog.manifest(p) if e['fourcc'] in BUNDLE_KINDS]
    jobs = jobs or max(1, min(os.cpu_count() or 1, 8))
    progress(f'[mipgroups] reading {len(entries)} bundles in {len(files)} files', 0.0)
    if jobs == 1:                         # one at a time, in this process (the tests replace the bundle functions)
        from multiprocessing.dummy import Pool as Pool1
        pool_cm = Pool1(1)
    else:
        pool_cm = Pool(jobs, maxtasksperchild=64)
    with pool_cm as pool:
        scans = []
        for i, r in enumerate(pool.imap_unordered(_scan_job, entries, chunksize=2)):
            scans.append(r)
            if i % 100 == 0:
                progress(f'[mipgroups] read {i} of {len(entries)} bundles', 0.15 * i / max(1, len(entries)))
        world = world_set(scans)
        already = sum(1 for s in scans for _, t in s['tex'] if t.get('group') == GROUP)
        where = {}
        for s in scans:
            for k, _ in s['tex']:
                if tuple(k) in world:
                    where.setdefault(s['bundle'], []).append(k)
        if bundles is not None:
            where = {b: v for b, v in where.items() if b in bundles}
        progress(f'[mipgroups] {len(world)} world textures; {len(where)} bundles to tag ({time.time() - t0:.0f} s)', 0.15)
        tagged, written = 0, {}
        total = sum(os.path.getsize(os.path.join(content, n)) for n in files) or 1
        base = 0
        for n in files:
            p = os.path.join(content, n)
            fsize = os.path.getsize(p)
            todo = [(p, e['name'], e['off'], e['size'], where[e['name']]) for e in hdog.manifest(p)
                    if e['fourcc'] in BUNDLE_KINDS and e['name'] in where]
            if todo:
                need = fsize + (64 << 20)
                free = shutil.disk_usage(content).free
                if free < need:
                    raise OSError(f'{n}: {need >> 20} MB of free space needed to rewrite it, {free >> 20} MB free')
                counted = [0]

                def results():
                    # a few bundles ahead of the writer at most (the largest are tens of MB)
                    for i in range(0, len(todo), 2 * jobs):
                        for name, data, k in pool.imap(_tag_job, todo[i:i + 2 * jobs], chunksize=1):
                            counted[0] += k
                            yield name, (data if k else None)

                def step(done, base=base, n=n):
                    progress(f'[mipgroups] {n}', 0.15 + 0.85 * (base + done) / total)
                man, size, sha = rewrite_container(p, {t[1] for t in todo}, results(), step)
                tagged += counted[0]
                _update_record(content, n, size, sha)
                if n == 'footlong.base.hdog':
                    r = _update_index(content, man)
                    if r:
                        _update_record(content, INDEX, *r)
                progress(f'[mipgroups] {n}: {len(todo)} bundles rewritten ({time.time() - t0:.0f} s)', None)
                written[n] = {'size': size, 'sha256': sha}
                if after_file:
                    after_file(n)
            else:
                written[n] = {'size': fsize, 'sha256': _recorded_sha(content, n) or _sha256(p)}
            base += fsize
    # entries: the same files as a list (the game reads the stamp with Unity's JsonUtility, which has no maps)
    stamp = dict(version=VERSION, tool=tool_hash(), group=GROUP, partial=bundles is not None, world=len(world),
                 tagged=tagged + already, files=written, entries=[dict(name=n, **m) for n, m in sorted(written.items())],
                 seconds=round(time.time() - t0, 1))
    if bundles is not None:
        stamp['bundles'] = sorted(bundles)
    _write_json(os.path.join(content, STAMP), stamp)
    progress(f'[mipgroups] done in {time.time() - t0:.0f} s: {tagged} textures tagged now, {tagged + already} in the group', 1.0)
    return stamp


# ------------------------------------------------------------------------------------------------------------ install
# An installed RETUBED: the conversion's folder (<data>\cache\work\content, with the converter's record) is the one
# tagged; the game folder's Content (<data>\game\Content, what the game reads: recomp_player.json "content") holds hard
# links to its files, made by assemble.py, which links every file of the conversion's folder, the stamp included. So a
# later re-assembly agrees by itself. The tagging replaces files, which ends their links: each rewritten file is linked
# into the game folder at once (the old copy's space comes back then), and the stamp, the record, and the index last.
LINKED = (STAMP, RECORD, INDEX)


def place(src, dst):
    """dst as a hard link to src (a copy where the volume refuses links), replacing what was there"""
    tmp = dst + '.link'
    if os.path.exists(tmp):
        os.remove(tmp)
    try:
        os.link(src, tmp)
    except OSError:
        shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def game_built(game_content):
    """what the game itself checks (RecompGraphics.ReadBuilt): the stamp in the game's content folder names GROUP, and
    every file it lists has its recorded size"""
    st = read_stamp(game_content)
    if not st or st.get('version') != VERSION or st.get('group') != GROUP or not st.get('entries'):
        return False
    for e in st['entries']:
        p = os.path.join(game_content, e.get('name') or '')
        if not os.path.isfile(p) or os.path.getsize(p) != e.get('size'):
            return False
    return True


def install_state(work_content, game_content):
    """{'built': the game sees the content built for Texture Quality, and the conversion's folder is up to date;
    'wanted': the player built it here once (a stamp exists in the conversion's folder, current or not); 'need_bytes':
    the free space a run needs at most (the largest module file and a margin)}"""
    files = module_files(work_content) if os.path.isdir(work_content) else []
    sizes = [os.path.getsize(os.path.join(work_content, n)) for n in files]
    return {'built': bool(files) and up_to_date(work_content) and game_built(game_content),
            'wanted': read_stamp(work_content) is not None,
            'need_bytes': (max(sizes) if sizes else 0) + (256 << 20)}


def build_for_install(work_content, game_content, jobs=0, progress=_say):
    """the texture quality options for an installed game: tag the conversion's folder (only what is not tagged yet),
    then link what changed into the game folder. The game folder's stamp is taken away first, so the game never sees
    the option while files are being replaced. Returns the stamp."""
    gs = os.path.join(game_content, STAMP)
    if os.path.exists(gs):
        os.remove(gs)
    clean_parts(game_content)

    def link(n):
        place(os.path.join(work_content, n), os.path.join(game_content, n))
    if up_to_date(work_content):
        stamp = read_stamp(work_content)
        for n in module_files(work_content):
            link(n)
        progress('[mipgroups] already up to date', 1.0)
    else:
        stamp = tag(work_content, jobs, progress=progress, after_file=link)
    for n in LINKED:
        if n != STAMP and os.path.isfile(os.path.join(work_content, n)):
            link(n)
    link(STAMP)
    return stamp


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('content', help='the converted content folder (footlong.base.hdog and its record)')
    ap.add_argument('--jobs', type=int, default=0)
    ap.add_argument('--check', action='store_true', help='only say whether the content is tagged with this tool')
    ap.add_argument('--bundles', help='developers: tag only these bundles (comma-separated names); stamped as partial')
    a = ap.parse_args()
    if a.check:
        ok = up_to_date(a.content)
        print('tagged' if ok else 'not tagged')
        sys.exit(0 if ok else 1)
    bundles = {b.strip() for b in a.bundles.split(',') if b.strip()} if a.bundles else None
    tag(a.content, a.jobs, bundles)


if __name__ == '__main__':
    main()
