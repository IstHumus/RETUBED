"""wp-perf: report for a perf session folder (play.py --perf writes it).

    python port/unity_test_kit/tools/perf_report.py <session folder> [--json <file>] [--csv] [--episodes N]

Reads frames.bin (per-frame rows, FrameTimingManager blocks, names, meta), slow.jsonl, events.jsonl, sampler.jsonl /
sampler_static.json / sampler_end.json (the outside sampler), player.log (OpenXR session-state lines) and, when present,
raw_export/slow_frames.jsonl (PerfRawExport). Prints, and writes to <session>/report.txt and report.json:
  * the session: build, runtime, refresh / budget, frames, slow frames, data quality (absent markers, dropped rows)
  * every drop episode (slow frames closer than 0.5 s): start, length, frames, worst frame, the dominant cause with
    the numbers, the second / third causes, the top systems / scripts, events in it, and what the outside sampler saw
  * periodicity (episode intervals and the autocorrelation of slow frames per second)
  * the causes ranked by slow frames and by lost time, and a plain-language summary
--csv also writes frames.csv (every row, every column). The classifier is classify_frame(); see its comment.
"""
import array, bisect, json, math, os, re, struct, sys, statistics
from collections import Counter, defaultdict

MAGIC = b'PTPERF01'
FTM_FIELDS = ['start_s', 'first_submit_s', 'present_called_s', 'frame_complete_s', 'cpu_frame_ms', 'cpu_main_ms',
              'cpu_main_present_wait_ms', 'cpu_render_ms', 'gpu_ms', 'sync_interval', 'frame']

CAUSE_TEXT = {
    'xr_runtime': 'XR runtime / compositor / streamer held the frame (main thread waiting in the XR frame calls, app CPU and GPU within budget): outside the game',
    'gpu': 'GPU-bound rendering (the app\'s GPU frame time over budget)',
    'render_thread': 'render thread over budget (command submission, PSO creation on the render thread, present)',
    'gc': 'garbage collection',
    'shader': 'shader / pipeline (PSO) compilation',
    'loading': 'asset / scene / bundle loading or instantiation',
    'physics': 'physics',
    'scripts': 'game scripts (MonoBehaviour Update / LateUpdate / FixedUpdate / coroutines)',
    'ecs': 'Entities (ECS) systems',
    'audio': 'audio (FMOD / Unity audio)',
    'animation': 'animation / particles / director',
    'render_submit': 'render submission on the main thread (culling, URP record, renderer / skinned mesh / canvas updates)',
    'jobs': 'main thread waiting for jobs (job-system starvation)',
    'logging': 'logging / file IO',
    'input': 'input',
    'outside_loop': 'outside the player loop (the process was not running its frame: OS scheduling, another process, driver)',
    'perf_self': 'the perf logger itself',
    'other': 'other engine work in the player loop',
    'unattributed': 'no single cause (time spread over many systems: CPU contention or clock drop?)',
}

# ------------------------------------------------------------------------------------------------ loop categories
LOOP_RULES = [
    ('xr_runtime', re.compile(r'\.XR|WaitForLastPresentation|PresentBeforeUpdate|PresentAfterDraw|WaitForTargetFPS')),
    ('ecs', re.compile(r'SystemGroup$')),
    ('physics', re.compile(r'Physics|Cloth')),
    ('scripts', re.compile(r'ScriptRun|TriggerEndOfFrameCallbacks|ExecuteMainThreadJobs|DispatchEventQueueEvents')),
    ('loading', re.compile(r'UpdatePreloading|AsyncInstantiate|StreamingManager|ContentLoading|AsyncUploadTimeSliced|UnityWebRequest')),
    ('audio', re.compile(r'Audio')),
    ('animation', re.compile(r'Director|Animation|Animator|Constraint|ParticleSystem|VFX')),
    ('input', re.compile(r'Input|SendMouseEvents|IMGUI|CheckTexField')),
    ('render_submit', re.compile(r'FinishFrameRendering|UpdateAllRenderers|UpdateAllSkinnedMeshes|Canvas|RectTransform|CustomRenderTextures|'
                                 r'EndGraphicsJobs|RenderAs2D|SortingGroups|VideoTextures|ClearImmediateRenderers|RendererNotifyInvisible|'
                                 r'UpdateCameraMotionVectors|BatchModeUpdate|ShaderHandleErrors|EnlightenRuntimeUpdate|UpdateResolution')),
]
MARKER_FAMILIES = {
    'gc': ['GC.Collect', 'GarbageCollector.CollectIncremental', 'GC.Finalizer'],
    'shader': ['Shader.CreateGPUProgram', 'CreateGpuProgram', 'CreateGraphicsPipelineImpl', 'Shader.CompileGPUProgram', 'Shader.ParseMainThread'],
    'loading': ['Loading.AwakeFromLoad', 'Loading.LoadFromActivationQueue stalled [wait for loading operation to finish]',
                'Application.WaitForAsyncOperationToComplete', 'AssetBundle.LoadAsset', 'AssetBundle.LoadAssetBundle', 'AssetBundles.LoadFromFile',
                'AssetBundle.Unload', 'Instantiate', 'GarbageCollectAssetsProfile', 'Texture.WaitForAsyncUpload', 'ContentLoadManager.LoadBundle',
                'ContentLoadManager.LoadInternalAsset', 'ContentLoadManager.WaitForCompletionSynchronously', 'Items.SpawnItem'],
    'jobs': ['main:WaitForJobGroupID', 'main:JobHandle.Complete', 'main:CompleteAllJobs', 'main:Semaphore.WaitForSignal'],
    'logging': ['File.Read', 'File.Write', 'File.Open'],
    'audio': ['Audio.FMODSystemUpdate', 'AudioManager.Update'],
    # the main thread waiting for the render thread (its present / XR end-frame): inside FinishFrameRendering
    'gfx_wait': ['Gfx.WaitForPresentOnGfxThread', 'Gfx.WaitForRenderThread'],
}


def loop_category(name, is_last):
    if is_last:
        return 'outside_loop'
    for cat, rx in LOOP_RULES:
        if rx.search(name):
            return cat
    return 'other'


# ------------------------------------------------------------------------------------------------ reading
class Frames:
    """frames.bin content. Rows are kept as offsets into the file bytes and decoded on demand (row(i))."""

    def __init__(self, path):
        self.path = path
        self.data = b''
        if os.path.exists(path):
            with open(path, 'rb') as f:
                self.data = f.read()
        self.schemas = []          # list of dicts (columns, units, index)
        self.row_off = array.array('q')
        self.row_n = array.array('i')
        self.row_schema = array.array('i')
        self.names = {'ecs': [], 'dyn': []}
        self.ftm = []              # tuples (FTM_FIELDS)
        self.meta = []
        self.truncated = False
        self._fmt = {}
        self._parse()

    def _parse(self):
        d = self.data
        if not d:
            return
        if d[:8] != MAGIC:
            raise ValueError(f'{self.path}: not a perf frames file')
        p, n = 8, len(d)
        cur_schema = -1
        while p + 5 <= n:
            t = d[p]
            (ln,) = struct.unpack_from('<i', d, p + 1)
            q = p + 5
            if ln < 0 or q + ln > n:
                self.truncated = True   # the game was killed mid-write: keep what is complete
                break
            if t == 1:
                j = json.loads(d[q:q + ln].decode('utf-8'))
                j['index'] = {c: i for i, c in enumerate(j['columns'])}
                while len(self.schemas) <= j['schema']:
                    self.schemas.append(None)
                self.schemas[j['schema']] = j
                cur_schema = j['schema']
            elif t == 2:
                self.row_off.append(q)
                self.row_n.append((ln - 24) // 4)
                self.row_schema.append(cur_schema)
            elif t == 3:
                j = json.loads(d[q:q + ln].decode('utf-8'))
                lst = self.names.setdefault(j['kind'], [])
                first = j['first']
                if len(lst) < first:
                    lst.extend([None] * (first - len(lst)))
                lst[first:first + len(j['names'])] = j['names']
            elif t == 4:
                self.ftm.append(struct.unpack_from('<11d', d, q))
            elif t == 5:
                self.meta.append(json.loads(d[q:q + ln].decode('utf-8')))
            p = q + ln

    def __len__(self):
        return len(self.row_off)

    def row(self, i):
        """(frame, qpc_s, utc_ms, values tuple, schema dict)"""
        n = self.row_n[i]
        f = self._fmt.get(n)
        if f is None:
            f = self._fmt[n] = struct.Struct('<3d%df' % n)
        v = f.unpack_from(self.data, self.row_off[i])
        return v[0], v[1], v[2], v[3:], self.schemas[self.row_schema[i]]

    def meta_value(self, key, default=None, when=None):
        for m in self.meta:
            if (when is None or m.get('when') == when) and key in m:
                return m[key]
        return default


def read_jsonl(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                pass   # a line cut by a crash
    return out


def read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


XR_STATE = re.compile(r'\[XR\] \[\d+\] \[(\d\d):(\d\d):(\d\d)\.(\d{3})\].*?(?:HandleSessionStateChangedEvent: state|XrEventDataSessionStateChanged:) (XR_SESSION_STATE_\w+)->(XR_SESSION_STATE_\w+)')


def xr_states_from_log(path, day_utc_ms):
    """OpenXR session-state changes from the player log: [(utc_ms, from, to)]. The log has local wall-clock times only;
    they are put on the day of day_utc_ms (the session start) in this machine's time zone."""
    out = []
    if not os.path.exists(path) or not day_utc_ms:
        return out
    import datetime
    start = datetime.datetime.fromtimestamp(day_utc_ms / 1000.0)
    seen = set()
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            m = XR_STATE.search(line)
            if not m:
                continue
            hh, mm, ss, ms, a, b = m.groups()
            t = start.replace(hour=int(hh), minute=int(mm), second=int(ss), microsecond=int(ms) * 1000)
            if t < start - datetime.timedelta(hours=1):
                t += datetime.timedelta(days=1)
            key = (hh, mm, ss, ms, a, b)
            if key in seen:
                continue
            seen.add(key)
            out.append((t.timestamp() * 1000.0, a.replace('XR_SESSION_STATE_', ''), b.replace('XR_SESSION_STATE_', '')))
    return out


# ------------------------------------------------------------------------------------------------ features
class Plan:
    """Column indexes of one schema, grouped for the classifier."""

    def __init__(self, s):
        idx = s['index']
        cols = s['columns']
        self.core = {c: idx.get(c, -1) for c in ('dt_ms', 'unscaled_dt_ms', 'self_ms', 'slow_ms', 'gc_delta', 'gc_count', 'alloc_kb', 'log_lines',
                                                   'log_kb', 'log_errors', 'scene_events', 'transition', 'paused', 'focused', 'warmup', 'fixed_steps',
                                                   'xr_dropped', 'xr_presents', 'xr_refresh_hz', 'xr_app_gpu_ms', 'xr_comp_gpu_ms', 'pso_total',
                                                   'variants_total', 'fmod_stall_count', 'fmod_stall_ms', 'heap_used_mb', 'raw_seg', 'unity_frame',
                                                   'loop_reinstalled', 'entities', 'time_scale')}
        loops = [(i, c[5:]) for i, c in enumerate(cols) if c.startswith('loop:')]
        self.loop_names = [n for _, n in loops]
        self.loop_idx = [i for i, _ in loops]
        self.loop_cat = defaultdict(list)
        for k, (i, n) in enumerate(loops):
            self.loop_cat[loop_category(n, k == len(loops) - 1)].append(i)
        units = s.get('units') or [''] * len(cols)
        self.marker = {c[2:]: i for i, c in enumerate(cols) if c.startswith('m:') and (i >= len(units) or units[i] != 'absent')}
        self.fam = {f: [self.marker[m] for m in ms if m in self.marker] for f, ms in MARKER_FAMILIES.items()}
        self.gpu_counter = self.marker.get('GPU Frame Time', -1)
        self.rt_counter = self.marker.get('CPU Render Thread Frame Time', -1)
        self.top = [(idx.get(f'ecs{k}_id', -1), idx.get(f'ecs{k}_ms', -1)) for k in range(5)]
        self.dtop = [(idx.get(f'dyn{k}_id', -1), idx.get(f'dyn{k}_ms', -1)) for k in range(5)]


def _v(vals, i):
    if i < 0 or i >= len(vals):
        return float('nan')
    return vals[i]


def _nz(x):
    return 0.0 if x != x else x


FEATURES = ['frame', 't', 'dt', 'slow_ms', 'self', 'xr_wait', 'outside', 'main_work', 'gpu_c', 'rt_c', 'gc_delta', 'gc_ms', 'shader_ms', 'pso',
            'loading_ms', 'jobs_ms', 'io_ms', 'log_lines', 'scene', 'transition', 'paused', 'focused', 'warmup', 'xr_dropped', 'app_gpu',
            'fmod_stall', 'raw_seg', 'utc'] + ['loop_' + c for c in ('ecs', 'physics', 'scripts', 'loading', 'audio', 'animation', 'input',
                                                                       'render_submit', 'other')]


class Session:
    def __init__(self, folder):
        self.folder = folder
        self.frames = Frames(os.path.join(folder, 'frames.bin'))
        self.slow_recs = {}
        for r in read_jsonl(os.path.join(folder, 'slow.jsonl')):
            self.slow_recs.setdefault(r.get('frame'), []).append(r)
        self.events = read_jsonl(os.path.join(folder, 'events.jsonl'))
        allsamp = read_jsonl(os.path.join(folder, 'sampler.jsonl'))
        self.samples = [s for s in allsamp if s.get('kind') == 's']
        self.conn = [s for s in allsamp if s.get('kind') == 'conn']
        self.adb = [s for s in allsamp if s.get('kind') == 'adb']
        self.sampler_static = read_json(os.path.join(folder, 'sampler_static.json'))
        self.sampler_end = read_json(os.path.join(folder, 'sampler_end.json'))
        self.session = read_json(os.path.join(folder, 'session.json'))
        self.raw_export = read_jsonl(os.path.join(folder, 'raw_export', 'slow_frames.jsonl'))
        self.plans = [Plan(s) if s else None for s in self.frames.schemas]
        self.f = {k: array.array('d') for k in FEATURES}
        self._features()
        self._dead_counters()
        start_utc = self.f['utc'][0] if len(self.f['utc']) else self.frames.meta_value('utc_ms', 0)
        log = os.path.join(folder, 'player.log')
        self.xr_states = xr_states_from_log(log, start_utc)
        self.qpc_offset, self.qpc_offset_source, self.ftm_lag = self._qpc_offset()
        self._join_ftm()
        self._masks()

    # -------------------------------------------------------------------------------------------- clocks
    def _qpc_offset(self):
        """Rows carry Mono's Stopwatch seconds, which are process-relative; FrameTimingManager and the outside sampler
        use the absolute QueryPerformanceCounter. Returns (absolute - stopwatch, source, FTM lag in frames)."""
        for m in self.frames.meta:
            a, s = m.get('qpc_abs_s'), m.get('qpc_s_at_abs')
            if isinstance(a, (int, float)) and isinstance(s, (int, float)):
                off = a - s
                return off, 'meta', self._ftm_lag(off)
        # older sessions: the FTM record captured in frame c describes frame c-k (k = a few frames): the constant
        # difference start_s - row_t(c-k) that recurs is the offset
        ts, fr = self.f['t'], self.f['frame']
        if not self.frames.ftm or not len(ts):
            return None, 'none', None
        row_of = {int(fr[i]): i for i in range(len(fr))}
        votes = Counter()
        for rec in self.frames.ftm[:3000]:
            c = int(rec[10])
            for k in range(0, 9):
                j = row_of.get(c - k)
                if j is not None:
                    votes[round((rec[0] - ts[j]) * 10000)] += 1   # 0.1 ms bins
        if not votes:
            return None, 'none', None
        bin_, n = votes.most_common(1)[0]
        if n < max(3, 0.3 * min(3000, len(self.frames.ftm))):
            return None, 'none (no consistent offset)', None
        off = bin_ / 10000.0
        return off, 'estimated from FTM', self._ftm_lag(off)

    def _ftm_lag(self, off):
        ts, fr = self.f['t'], self.f['frame']
        lags = Counter()
        for rec in self.frames.ftm[:2000]:
            k = bisect.bisect_left(ts, rec[0] - off)
            for j in (k - 1, k):
                if 0 <= j < len(ts) and abs(ts[j] - (rec[0] - off)) <= 0.0015:
                    lags[int(rec[10] - fr[j])] += 1
        return lags.most_common(1)[0][0] if lags else None

    def _dead_counters(self):
        """A recorder that read 0 in every frame gave nothing (e.g. builds before the 2026-12-09 recorder fix, or a
        counter this player does not fill): treat it as unavailable, not as 0 ms."""
        for key in ('gpu_c', 'rt_c'):
            arr = self.f[key]
            if not any(x == x and x > 0 for x in arr):
                for i in range(len(arr)):
                    arr[i] = float('nan')
        fr = self.frames
        self.marker_life = {}
        if not len(fr):
            return
        s = fr.schemas[fr.row_schema[len(fr) - 1]]
        cols, units = s['columns'], s.get('units') or []
        idx = [(j, c[2:]) for j, c in enumerate(cols) if c.startswith('m:') and (j >= len(units) or units[j] != 'absent')]
        nz = Counter()
        step = max(1, len(fr) // 20000)
        for i in range(0, len(fr), step):
            v = fr.row(i)[3]
            for j, name in idx:
                if j < len(v) and v[j] == v[j] and v[j] != 0:
                    nz[name] += 1
        self.marker_life = {name: nz[name] for _, name in idx}

    def _masks(self):
        """Per row: 1 = under a loading screen / warm-up / scene activation; 1 = the application is quitting."""
        F, n = self.f, len(self.f['dt'])
        fr = F['frame']
        load = array.array('b', [0] * n)
        quit_ = array.array('b', [0] * n)
        spans, open_ = [], None
        shots = []
        quit_from_f, quit_from_t = None, None
        for ev in self.events:
            k, f = ev.get('k'), ev.get('f', -1)
            if k in ('transition', 'shader_warmup'):
                if ev.get('d') == 'start' and open_ is None:
                    open_ = f
                elif ev.get('d') == 'end' and open_ is not None:
                    spans.append((open_, f)); open_ = None
            elif k == 'kit_screenshot':
                shots.append(f)
            elif k == 'quit_requested':
                quit_from_f = f if quit_from_f is None else min(quit_from_f, f)
            elif k == 'quit':
                t = ev.get('t')
                if isinstance(t, (int, float)):
                    quit_from_t = t - 1.5   # the last 1.5 s before OnApplicationQuit is shutdown
        if open_ is not None:
            spans.append((open_, float('inf')))
        for i in range(n):
            f = fr[i]
            if F['transition'][i] or F['warmup'][i] or F['scene'][i] or any(a <= f <= b for a, b in spans):
                load[i] = 1
            if (quit_from_f is not None and f >= quit_from_f) or (quit_from_t is not None and F['t'][i] >= quit_from_t) \
                    or any(abs(f - s) <= 2 for s in shots):
                quit_[i] = 1
        self.loadscreen, self.quitting = load, quit_

    def _features(self):
        fr, F = self.frames, self.f
        prev_drop = float('nan')
        for i in range(len(fr)):
            frame, qpc, utc, v, s = fr.row(i)
            p = self.plans[fr.row_schema[i]]
            c = p.core
            dt = _v(v, c['dt_ms'])
            F['frame'].append(frame)
            nv = len(v)
            loop = {cat: sum([v[j] for j in ids if j < nv]) for cat, ids in p.loop_cat.items()}   # loop slots are never NaN
            # development players: the part of render submission that only waited for the render thread's present is a
            # present / runtime wait (the render thread's own time is judged by rt / FrameTimingManager)
            gw = min(loop.get('render_submit', 0.0), sum(_nz(v[j]) for j in p.fam['gfx_wait'] if j < len(v)))
            loop['render_submit'] = loop.get('render_submit', 0.0) - gw
            loop['xr_runtime'] = loop.get('xr_runtime', 0.0) + gw
            xr = loop['xr_runtime']
            outside = loop.get('outside_loop', 0.0)
            F['t'].append(qpc); F['utc'].append(utc); F['dt'].append(dt)
            F['slow_ms'].append(_v(v, c['slow_ms']))
            F['self'].append(_nz(_v(v, c['self_ms'])))
            F['xr_wait'].append(xr); F['outside'].append(outside)
            F['main_work'].append(max(0.0, dt - xr - outside))
            F['gpu_c'].append(_v(v, p.gpu_counter)); F['rt_c'].append(_v(v, p.rt_counter))
            F['gc_delta'].append(_nz(_v(v, c['gc_delta'])))
            for fam, key in (('gc', 'gc_ms'), ('shader', 'shader_ms'), ('jobs', 'jobs_ms'), ('logging', 'io_ms')):
                F[key].append(sum(_nz(v[j]) for j in p.fam[fam] if j < len(v)))
            lm = [_nz(v[j]) for j in p.fam['loading'] if j < len(v)]
            F['loading_ms'].append(max(lm) if lm else 0.0)
            F['pso'].append(_v(v, c['pso_total']))
            F['log_lines'].append(_nz(_v(v, c['log_lines'])))
            F['scene'].append(_nz(_v(v, c['scene_events'])))
            F['transition'].append(_nz(_v(v, c['transition'])))
            F['paused'].append(_nz(_v(v, c['paused'])))
            F['focused'].append(_v(v, c['focused']))
            F['warmup'].append(_nz(_v(v, c['warmup'])))
            d = _v(v, c['xr_dropped'])
            F['xr_dropped'].append(d - prev_drop if d == d and prev_drop == prev_drop else float('nan'))
            if d == d:
                prev_drop = d
            F['app_gpu'].append(_v(v, c['xr_app_gpu_ms']))
            F['fmod_stall'].append(_v(v, c['fmod_stall_count']))
            F['raw_seg'].append(_v(v, c['raw_seg']))
            for cat in ('ecs', 'physics', 'scripts', 'loading', 'audio', 'animation', 'input', 'render_submit', 'other'):
                F['loop_' + cat].append(loop.get(cat, 0.0))

    def _join_ftm(self):
        """FrameTimingManager records joined to rows by frame start time (same QPC clock when the frequencies agree)."""
        self.ftm_gpu = array.array('d', [float('nan')] * len(self.frames))
        self.ftm_rt = array.array('d', [float('nan')] * len(self.frames))
        self.ftm_wait = array.array('d', [float('nan')] * len(self.frames))
        self.ftm_matched = 0
        ts = self.f['t']
        if not self.frames.ftm or not len(ts) or self.qpc_offset is None:
            return
        off = self.qpc_offset
        for rec in self.frames.ftm:
            st = rec[0] - off
            k = bisect.bisect_left(ts, st)
            best, bd = -1, 0.0015
            for j in (k - 1, k):
                if 0 <= j < len(ts) and abs(ts[j] - st) <= bd:
                    best, bd = j, abs(ts[j] - st)
            if best >= 0:
                self.ftm_gpu[best] = rec[8]; self.ftm_rt[best] = rec[7]; self.ftm_wait[best] = rec[6]
                self.ftm_matched += 1

    def gpu_source(self):
        """Which GPU / render-thread time this session has, and for how many frames."""
        n = len(self.f['dt'])
        ftm_gpu = sum(1 for x in self.ftm_gpu if x == x and x > 0)
        ftm_rt = sum(1 for x in self.ftm_rt if x == x and x > 0)
        cnt = sum(1 for x in self.f['gpu_c'] if x == x and x > 0)
        app = sum(1 for x in self.f['app_gpu'] if x == x and x > 0)
        if ftm_gpu:
            src = f'FrameTimingManager (joined to {self.ftm_matched} of {n} frames, lag {self.ftm_lag} frames, clock offset {self.qpc_offset_source})'
            gpu_frames = ftm_gpu
        elif cnt:
            src = 'the "GPU Frame Time" counter (lags a few frames: taken as the max over the next 4 frames)'
            gpu_frames = cnt
        elif app:
            src = 'the XR runtime\'s app GPU time'
            gpu_frames = app
        else:
            src, gpu_frames = 'none', 0
        return {'gpu_source': src, 'frames_with_gpu_time': gpu_frames, 'frames_with_render_thread_time': ftm_rt or sum(1 for x in self.f['rt_c'] if x == x and x > 0),
                'frames': n, 'ftm_records': len(self.frames.ftm), 'ftm_frames_gpu_zero': sum(1 for x in self.ftm_gpu if x == 0)}

    # -------------------------------------------------------------------------------------------- baselines
    def baselines(self):
        F, n = self.f, len(self.f['dt'])
        out = {}
        step = max(1, n // 20000)
        for k in ('main_work', 'xr_wait', 'outside', 'self', 'gc_ms', 'shader_ms', 'loading_ms', 'jobs_ms', 'io_ms', 'log_lines',
                  'loop_ecs', 'loop_physics', 'loop_scripts', 'loop_loading', 'loop_audio', 'loop_animation', 'loop_input',
                  'loop_render_submit', 'loop_other', 'dt'):
            # normal frames only (a slow frame's own numbers must not raise the baseline it is compared with)
            vals = [F[k][i] for i in range(0, n, step) if F[k][i] == F[k][i] and F['dt'][i] == F['dt'][i]
                    and not (F['slow_ms'][i] == F['slow_ms'][i] and F['dt'][i] > F['slow_ms'][i])]
            out[k] = statistics.median(vals) if vals else 0.0
        return out


# ------------------------------------------------------------------------------------------------ classifier
def evidence_window(arr, i, n_after):
    vals = [arr[j] for j in range(i, min(len(arr), i + n_after + 1)) if arr[j] == arr[j]]
    return max(vals) if vals else float('nan')


def classify_frame(S, i, base):
    """Which cause explains slow frame i. Returns (cause, scores dict, numbers dict).
    Each candidate gets a score in ms = how much of the frame it explains beyond a normal frame:
      gpu / render_thread   GPU (FrameTimingManager joined to this frame, else the GPU Frame Time counter of this and the
                            next 4 frames: it lags) or render-thread time minus the frame budget
      xr_runtime            time in the XR / present calls minus the wait a healthy frame has (budget - main-thread work);
                            relabeled gpu / render_thread when those are over budget too (the runtime waited on the app)
      main-thread systems   this frame's time in the category minus its session median: gc (GC markers, or the main-thread
                            excess when a collection is counted and no marker exists), shader, loading, physics, scripts,
                            ecs, audio, animation, render_submit, input, jobs (main-thread job waits), logging (file IO
                            markers, plus 0.05 ms per log line over the median)
      outside_loop          time between the end of one player loop and the next (not in any Unity subsystem) minus median
      perf_self             the logger's own time minus its median
    The highest score wins; when it explains < 25 % of the excess over budget the frame is 'unattributed'."""
    F = S.f
    dt = F['dt'][i]
    slow = F['slow_ms'][i] if F['slow_ms'][i] == F['slow_ms'][i] else dt
    budget = slow / 1.5
    excess = max(0.0, dt - budget)
    def ftm(arr, j):   # a FrameTimingManager value joined to row j (0 = not measured for that frame)
        return arr[j] if 0 <= j < len(arr) and arr[j] == arr[j] and arr[j] > 0 else float('nan')
    gpu = ftm(S.ftm_gpu, i)
    if gpu != gpu:
        gpu = ftm(S.ftm_gpu, i + 1)   # a missed join: the neighbor
    if gpu != gpu:
        gpu = evidence_window(F['gpu_c'], i, 4)
    rt = ftm(S.ftm_rt, i)
    if rt != rt:
        rt = evidence_window(F['rt_c'], i, 4)
    app_gpu = evidence_window(F['app_gpu'], i, 2)
    if gpu != gpu and app_gpu == app_gpu:
        gpu = app_gpu
    main = F['main_work'][i]
    s = {}
    s['gpu'] = _nz(gpu) - budget if gpu == gpu else 0.0
    s['render_thread'] = _nz(rt) - budget if rt == rt else 0.0
    s['xr_runtime'] = F['xr_wait'][i] - max(0.0, budget - main)
    # GC = measured GC time (GC.Collect / CollectIncremental / Finalizer markers). A collection COUNT alone is not time:
    # it is only used as an estimate when this player has no GC.Collect recorder at all
    gc_ms = F['gc_ms'][i] - base['gc_ms']
    plan = S.plans[S.frames.row_schema[i]] if len(S.frames) else None
    if plan is not None and 'GC.Collect' not in plan.marker and F['gc_delta'][i] > 0:
        gc_ms = max(gc_ms, main - base['main_work'])
    s['gc'] = gc_ms
    s['shader'] = F['shader_ms'][i] - base['shader_ms']
    s['loading'] = max(F['loading_ms'][i] - base['loading_ms'], F['loop_loading'][i] - base['loop_loading'])
    for cat in ('physics', 'scripts', 'ecs', 'audio', 'animation', 'render_submit', 'input'):
        s[cat] = F['loop_' + cat][i] - base['loop_' + cat]
    s['other'] = F['loop_other'][i] - base['loop_other']
    s['jobs'] = F['jobs_ms'][i] - base['jobs_ms']
    s['logging'] = (F['io_ms'][i] - base['io_ms']) + 0.05 * max(0.0, F['log_lines'][i] - base['log_lines'])
    s['outside_loop'] = F['outside'][i] - base['outside']
    s['perf_self'] = F['self'][i] - base['self']
    cause = max(s, key=lambda k: s[k])
    # the GC label needs GC time to be the dominant share (>= half) of the overrun; otherwise the next cause
    if cause == 'gc' and s['gc'] < 0.5 * excess:
        cause = max((k for k in s if k != 'gc'), key=lambda k: s[k])
    if cause == 'xr_runtime':
        if gpu == gpu and gpu > budget * 0.9 and s['gpu'] >= s['render_thread']:
            cause = 'gpu'
        elif rt == rt and rt > budget * 0.9:
            cause = 'render_thread'
    if s[cause] < 0.25 * excess:
        cause = 'unattributed'
    nums = {'dt': dt, 'budget': budget, 'gpu': gpu, 'rt': rt, 'xr_wait': F['xr_wait'][i], 'main_work': main, 'outside': F['outside'][i],
            'gc_collections': F['gc_delta'][i], 'log_lines': F['log_lines'][i]}
    return cause, s, nums


# ------------------------------------------------------------------------------------------------ episodes
def slow_indices(S):
    F = S.f
    out = []
    for i in range(len(F['dt'])):
        dt, sl = F['dt'][i], F['slow_ms'][i]
        if dt == dt and sl == sl and dt > sl:
            out.append(i)
    return out


def episodes(S, slow, gap_s=0.5):
    eps = []
    t = S.f['t']
    for i in slow:
        if eps and t[i] - t[eps[-1][-1]] <= gap_s:
            eps[-1].append(i)
        else:
            eps.append([i])
    return eps


def periodicity(starts, per_second, max_lag=300):
    """Episode start times (s) and the slow-frame count per second -> period estimate."""
    res = {}
    if len(starts) >= 3:
        iv = [b - a for a, b in zip(starts, starts[1:])]
        med = statistics.median(iv)
        fit = [x for x in iv if med > 0 and any(abs(x - k * med) <= max(0.03 * k * med, 0.6) for k in (1, 2, 3))]
        res['interval_median_s'] = round(med, 2)
        res['intervals_fitting'] = f'{len(fit)}/{len(iv)}'
        res['interval_min_max_s'] = [round(min(iv), 2), round(max(iv), 2)]
    x = per_second
    n = len(x)
    if n >= 20:
        m = sum(x) / n
        den = sum((a - m) ** 2 for a in x)
        best = (0.0, 0)
        if den > 0:
            for lag in range(5, min(max_lag, n // 2) + 1):
                num = sum((x[k] - m) * (x[k + lag] - m) for k in range(n - lag))
                r = num / den
                if r > best[0]:
                    best = (r, lag)
        res['autocorr_best_lag_s'] = best[1]
        res['autocorr_r'] = round(best[0], 3)
    per = res.get('interval_median_s')
    fits = res.get('intervals_fitting', '0/1').split('/')
    # periodic = the episode intervals fit one period, or (with at least 4 episodes) a clear autocorrelation peak
    res['periodic'] = bool(per and int(fits[0]) >= max(2, 0.7 * int(fits[1]))) or (len(starts) >= 4 and res.get('autocorr_r', 0) >= 0.3)
    return res


# ------------------------------------------------------------------------------------------------ outside sampler
def _median(xs):
    xs = [x for x in xs if x == x]
    return statistics.median(xs) if xs else float('nan')


class Outside:
    """sampler.jsonl on the game's clock (QPC seconds; UTC fallback)."""

    def __init__(self, S):
        self.S = S
        self.recs = S.samples
        # the sampler stamps absolute QPC; the game's rows Mono Stopwatch time: S.qpc_offset converts (exact). Without it
        # (no meta offset, no FTM), use QPC only if the raw clocks agree with UTC, else UTC (ms; fine at 1 Hz)
        self.use_qpc, off = True, S.qpc_offset or 0.0
        if S.qpc_offset is None and self.recs and len(S.f['t']):
            off_q = self.recs[0]['t'] - S.f['t'][0]
            off_u = (self.recs[0]['utc'] - S.f['utc'][0]) / 1000.0
            self.use_qpc = abs(off_q - off_u) < 2.0
        self.times = [r['t'] - off if self.use_qpc else self._utc_to_t(r['utc']) for r in self.recs]
        # per-process series (watch list always, top-5 otherwise)
        self.proc = defaultdict(lambda: [float('nan')] * len(self.recs))
        for k, r in enumerate(self.recs):
            for name, pid, pct in r.get('top', []):
                self.proc[name][k] = max(_nz(self.proc[name][k]), pct)
            for key, pct in r.get('watch', {}).items():
                name = key.split('#')[0]
                self.proc[name][k] = max(_nz(self.proc[name][k]), pct)
        self.base = {}

    def _utc_to_t(self, utc):
        S = self.S
        return S.f['t'][0] + (utc - S.f['utc'][0]) / 1000.0

    def window(self, t0, t1):
        return [k for k, t in enumerate(self.times) if t0 - 1.0 <= t <= t1 + 1.0]

    def series(self, key):
        out = []
        for r in self.recs:
            v = r
            for part in key.split('/'):
                v = v.get(part, {}) if isinstance(v, dict) else {}
            out.append(v if isinstance(v, (int, float)) else float('nan'))
        return out

    def net_total(self):
        return [sum(a.get('rx_mbps', 0) + a.get('tx_mbps', 0) for a in r.get('net', {}).values()) for r in self.recs]

    def gpu_proc_enc(self, pattern):
        rx = re.compile(pattern, re.I)
        out = []
        for r in self.recs:
            gp = r.get('gpu_proc', {})
            out.append(sum(v.get('enc', 0) for v in gp.values() if rx.search(v.get('command', ''))) if gp else float('nan'))
        return out

    def correlate(self, t0, t1, exclude):
        """What outside the game changed in [t0, t1] against the session median (excluding all episode windows)."""
        if not self.recs:
            return []
        win = self.window(t0, t1)
        if not win:
            return []
        outside = [k for k in range(len(self.recs)) if k not in exclude]
        notes = []

        def cmp(label, series, thr, unit, lower_is_bad=False, fmt='{:.0f}'):
            b = _median([series[k] for k in outside])
            vals = [series[k] for k in win if series[k] == series[k]]
            if not vals or b != b:
                return
            w = min(vals) if lower_is_bad else max(vals)
            if (b - w if lower_is_bad else w - b) >= thr:
                notes.append({'what': label, 'baseline': round(b, 2), 'in_episode': round(w, 2), 'unit': unit,
                              'text': f'{label} {fmt.format(b)} -> {fmt.format(w)}{unit}'})

        cmp('system CPU', self.series('cpu_total'), 15, '%')
        cmp('busiest core', self.series('cpu_max_core'), 30, '%')
        for name, ser in self.proc.items():
            if name.lower().startswith('porttest'):
                continue
            cmp(f'process {name} CPU', [_nz(x) for x in ser], 15, '% of a core')
        cmp('GPU utilization', self.series('gpu/utilization.gpu'), 20, '%')
        cmp('GPU encoder', self.series('gpu/utilization.encoder'), 15, '%')
        cmp('GPU encoder', self.series('gpu/utilization.encoder'), 15, '%', lower_is_bad=True)
        cmp('Streamer encoder (pmon)', self.gpu_proc_enc(r'virtualdesktop|ovr|vrcompositor'), 15, '%')
        cmp('GPU clock', self.series('gpu/clocks.gr'), 150, ' MHz', lower_is_bad=True)
        cmp('GPU temperature', self.series('gpu/temperature.gpu'), 5, ' C')
        cmp('GPU power', self.series('gpu/power.draw'), 80, ' W')
        cmp('CPU effective clock', self.series('counters/% Processor Performance'), 10, '%', lower_is_bad=True)
        cmp('page faults/s', self.series('counters/Page Faults/sec'), 20000, '')
        cmp('disk queue', self.series('counters/Current Disk Queue Length'), 2, '', fmt='{:.1f}')
        cmp('network (all adapters)', self.net_total(), 40, ' Mbps', lower_is_bad=True)
        cmp('network (all adapters)', self.net_total(), 40, ' Mbps')
        for k in win:
            r = self.recs[k]
            for alias in r.get('net_new_adapters', []) or []:
                notes.append({'what': 'adapter appeared', 'text': f"network adapter appeared: {alias.get('alias')} ({alias.get('kind')})"})
            for alias in r.get('net_gone_adapters', []) or []:
                notes.append({'what': 'adapter gone', 'text': f'network adapter went away: {alias}'})
            reasons = str(r.get('gpu', {}).get('clocks_event_reasons.active', '0'))
            try:
                rv = int(reasons, 16)
            except ValueError:
                rv = 0
            bad = [n for bit, n in ((0x4, 'power cap'), (0x8, 'HW slowdown'), (0x20, 'SW thermal'), (0x40, 'HW thermal'), (0x80, 'power brake')) if rv & bit]
            if bad:
                notes.append({'what': 'gpu clock reason', 'text': 'GPU clock limited: ' + ', '.join(bad)})
        # one note per label
        seen, out = set(), []
        for n in notes:
            if n['text'] not in seen and (n['what'] not in [o['what'] for o in out] or n['what'].startswith('adapter')):
                seen.add(n['text']); out.append(n)
        return out

    def link(self):
        """Which connection carries the stream (inferred)."""
        if not self.recs:
            return 'unknown (no sampler data)'
        tot = defaultdict(float)
        kinds = {}
        for r in self.recs:
            for alias, a in r.get('net', {}).items():
                tot[alias] += a.get('tx_mbps', 0) + a.get('rx_mbps', 0)
                kinds[alias] = a.get('kind', '?')
        classes = Counter()
        for c in self.S.conn:
            names = c.get('procs', {})
            for s in c.get('sockets', []):
                if 'virtualdesktop' in names.get(str(s.get('pid')), '').lower():
                    classes[s.get('class', '?')] += 1
        parts = []
        if tot:
            alias, mb = max(tot.items(), key=lambda kv: kv[1])
            mean = mb / max(1, len(self.recs))
            parts.append(f'busiest adapter {alias} ({kinds.get(alias)}) {mean:.0f} Mbps mean')
        if classes:
            parts.append('Virtual Desktop sockets: ' + ', '.join(f'{k} {v}' for k, v in classes.most_common()))
        usb = self.S.sampler_static.get('meta_usb_devices') or []
        parts.append(f'Meta USB devices present: {len(usb)}')
        return '; '.join(parts)


# ------------------------------------------------------------------------------------------------ report
def top_names(S, i):
    """Top systems / scripts of frame i (slow record if present, else the row's top-5 columns)."""
    recs = S.slow_recs.get(int(S.frames.row(i)[0]), [])
    out = []
    for r in recs:
        for kind in ('ecs', 'dyn'):
            for n, ms in sorted((r.get(kind) or {}).items(), key=lambda kv: -kv[1])[:4]:
                if ms >= 0.3:
                    out.append((n, ms))
    if not out:
        _, _, _, v, s = S.frames.row(i)
        p = S.plans[S.frames.row_schema[i]]
        for kind, pairs in (('ecs', p.top), ('dyn', p.dtop)):
            names = S.frames.names.get(kind, [])
            for ii, mi in pairs:
                idv, ms = _v(v, ii), _v(v, mi)
                if idv == idv and idv >= 0 and ms >= 0.3 and int(idv) < len(names):
                    out.append((names[int(idv)], ms))
    out.sort(key=lambda x: -x[1])
    return out[:5]


SHADER_M = ['Shader.CreateGPUProgram', 'CreateGpuProgram', 'CreateGraphicsPipelineImpl', 'Shader.CompileGPUProgram']
LOADING_M = ['Loading.AwakeFromLoad', 'AssetBundle.LoadAsset', 'Instantiate', 'ContentLoadManager.LoadBundle', 'AssetBundles.LoadFromFile']


def capabilities(S):
    """What this session's player could measure, from the recorders it had (release players have far fewer)."""
    fr = S.frames
    if not len(fr):
        return {}
    plan = S.plans[fr.row_schema[len(fr) - 1]]
    present = set(plan.marker)
    total = sum(1 for c in fr.schemas[fr.row_schema[len(fr) - 1]]['columns'] if c.startswith('m:'))
    life = S.marker_life
    meta_end = [m for m in fr.meta if 'fixed_absent' in m]
    absent = meta_end[-1]['fixed_absent'] if meta_end else []
    # recorders that exist but read 0 in every frame although they fire every frame = a build with the Reset() defect
    stale = any(m in present and life.get(m, 0) == 0 for m in ('Main Thread', 'PlayerLoop', 'BehaviourUpdate'))
    can = ['main-thread time per player-loop subsystem (XR / present waits, scripts, ECS groups, physics, preloading, audio, '
           'render submission, outside the loop) - every build']
    cannot = []
    if stale:
        cannot.append('ANY marker or counter: the recorders read 0 in every frame (build older than the 2026-12-09 recorder fix) - rebuild')
    def has(names): return any(m in present for m in names) and not stale
    (can if len(fr.names.get('ecs', [])) and not stale else cannot).append('each Entities system (development players only)')
    (can if len(fr.names.get('dyn', [])) and not stale else cannot).append('each MonoBehaviour class / URP pass / game marker (development players only)')
    (can if has(SHADER_M) else cannot).append('shader / PSO creation time' if has(SHADER_M) else
                                              'shader / PSO compilation as such (only as render-thread or FinishFrameRendering time)')
    (can if has(LOADING_M) else cannot).append('asset / bundle loading and instantiation time' if has(LOADING_M) else
                                               'loading time per call (only EarlyUpdate.UpdatePreloading time and scene events)')
    (can if has(['GC.Collect']) else cannot).append('GC time (GC.Collect)' if has(['GC.Collect']) else 'GC time (collection counts only)')
    (can if has(['main:WaitForJobGroupID', 'main:JobHandle.Complete']) else cannot).append('main-thread waits for jobs')
    (can if has(['File.Read', 'File.Write']) else cannot).append('file IO time' if has(['File.Read', 'File.Write']) else 'file IO time (log line counts only)')
    (can if has(['Gfx.WaitForPresentOnGfxThread']) else cannot).append('the main thread waiting for the render thread\'s present (split from render submission)')
    return {'fixed_recorders_present': f'{len(present)} of {total}', 'fixed_recorders_absent': absent,
            'fixed_recorders_never_nonzero': sorted(m for m in present if life.get(m, 0) == 0),
            'recorders_stale_build': stale, 'can_attribute': can, 'cannot_attribute': cannot}


def build(S, max_episodes=60):
    F = S.f
    n = len(F['dt'])
    rep = {'folder': S.folder, 'frames': n}
    if n == 0:
        rep['error'] = 'no frames in frames.bin'
        return rep
    t0 = F['t'][0]
    duration = F['t'][-1] - t0
    base = S.baselines()
    slow = slow_indices(S)
    meta_start = next((m for m in S.frames.meta if m.get('when') == 'start'), {})
    meta_xr = next((m for m in S.frames.meta if m.get('when') == 'xr'), {})
    refresh = meta_xr.get('xr_refresh_hz') or meta_start.get('xr_refresh_hz')
    slow_ms_med = _median([F['slow_ms'][i] for i in range(0, n, max(1, n // 2000))])
    rep['session'] = {
        'duration_s': round(duration, 1), 'development_player': meta_start.get('development'), 'unity': meta_start.get('unity'),
        'openxr_runtime_in_game': meta_xr.get('openxr_runtime') or meta_start.get('openxr_runtime'),
        'openxr_runtime_registry': (S.sampler_static.get('openxr') or {}).get('name'),
        'xr_refresh_hz': refresh, 'slow_threshold_ms': round(slow_ms_med, 2), 'budget_ms': round(slow_ms_med / 1.5, 2),
        'frame_timing_stats': meta_start.get('ftm_enabled'), 'ftm_records': len(S.frames.ftm), 'ftm_joined': S.ftm_matched,
        'qpc_offset_source': S.qpc_offset_source, **S.gpu_source(), **capabilities(S),
        'rows_truncated': S.frames.truncated,
        'per_system_names': len(S.frames.names.get('ecs', [])), 'dynamic_names': len(S.frames.names.get('dyn', [])),
        'link_inferred': Outside(S).link(), 'session_json': S.session,
        'gpu': S.sampler_static.get('gpu'), 'power_plan': S.sampler_static.get('power_plan'),
        'median_frame_ms': round(base['dt'], 2),
    }
    cls = {}
    for i in slow:
        cls[i] = classify_frame(S, i, base)

    def tally(e):
        causes, counts = defaultdict(float), Counter()
        for i in e:
            c, sc, _ = cls[i]
            counts[c] += 1
            causes[c] += max(0.0, sc.get(c, 0.0)) if c != 'unattributed' else max(0.0, F['dt'][i] - F['slow_ms'][i] / 1.5)
        return causes, counts, (max(causes, key=lambda k: causes[k]) if causes else 'unattributed')

    eps = episodes(S, slow)
    out_s = Outside(S)
    ep_windows = set()
    for e in eps:
        ep_windows.update(out_s.window(F['t'][e[0]] - 1, F['t'][e[-1]] + 1))
    ep_list = []
    for e in eps:
        a, b = e[0], e[-1]
        start, end = F['t'][a] - t0, F['t'][b] + F['dt'][b] / 1000.0 - t0
        causes, counts, dom = tally(e)
        worst = max(e, key=lambda i: F['dt'][i])
        nums = cls[worst][2]
        mean = lambda key: statistics.mean([F[key][i] for i in e])
        names = top_names(S, worst)
        fa, fb = F['frame'][a], F['frame'][b]
        evs = [ev for ev in S.events if fa - 3 <= ev.get('f', -10) <= fb + 1 and ev.get('k') not in ('sec',)]
        xr = [x for x in S.xr_states if F['utc'][a] - 3000 <= x[0] <= F['utc'][b] + 1000]
        notes = out_s.correlate(F['t'][a], F['t'][b], ep_windows)
        ep = {
            'start_s': round(start, 2), 'length_s': round(end - start, 2), 'slow_frames': len(e), 'frames_spanned': b - a + 1,
            'worst_ms': round(F['dt'][worst], 1), 'cause': dom,
            'causes': {k: {'frames': counts[k], 'ms': round(v, 1)} for k, v in sorted(causes.items(), key=lambda kv: -kv[1])},
            'numbers_mean': {'dt': round(mean('dt'), 1), 'xr_wait': round(mean('xr_wait'), 1), 'main_work': round(mean('main_work'), 1),
                             'outside_loop': round(mean('outside'), 1)},
            'worst_frame': {k: (round(v, 2) if isinstance(v, float) and v == v else None) for k, v in nums.items()},
            'top_systems': [[nm, round(ms, 2)] for nm, ms in names],
            'events': [f"{ev.get('k')}: {ev.get('d', '')}" for ev in evs][:12],
            'xr_session_states': [f'{x[1]}->{x[2]}' for x in xr],
            'paused': any(F['paused'][i] for i in e), 'transition': any(S.loadscreen[i] for i in e),
            'quitting': any(S.quitting[i] for i in e), 'unfocused': any(F['focused'][i] == 0 for i in e),
            'gc_collections': int(sum(F['gc_delta'][i] for i in e)),
            'outside': [x['text'] for x in notes],
        }
        ep_list.append(ep)
    rep['episodes'] = ep_list
    # gameplay = not under a loading screen / warm-up / scene activation, and not while quitting; its episodes are
    # grouped from gameplay frames only, so frames, lost time and episode counts of the ranking agree
    play = [i for i in slow if not S.loadscreen[i] and not S.quitting[i]]
    play_eps = episodes(S, play)
    play_dom = [tally(e)[2] for e in play_eps]
    # periodicity (gameplay)
    secs = int(duration) + 1
    per_sec = [0] * secs
    for i in play:
        per_sec[min(secs - 1, int(F['t'][i] - t0))] += 1
    starts = [F['t'][e[0]] - t0 for e in play_eps]
    rep['periodicity'] = periodicity([F['t'][e[0]] - t0 for e in play_eps if len(e) >= 5] or starts, per_sec)

    def ranking(frames_sel, ep_causes):
        by_frames = Counter(cls[i][0] for i in frames_sel)
        lost = defaultdict(float)
        for i in frames_sel:
            lost[cls[i][0]] += max(0.0, F['dt'][i] - F['slow_ms'][i] / 1.5)
        by_eps = Counter(ep_causes)
        return [{'cause': c, 'slow_frames': by_frames[c], 'lost_ms': round(lost[c], 1), 'episodes': by_eps[c], 'meaning': CAUSE_TEXT.get(c, c)}
                for c in sorted(set(by_frames) | set(by_eps), key=lambda c: (-lost[c], -by_frames[c]))]
    rep['ranking'] = ranking(play, play_dom)
    rep['ranking_all'] = ranking(slow, [e['cause'] for e in ep_list])
    rep['slow_frames_gameplay'] = len(play)
    rep['episodes_gameplay'] = len(play_eps)
    rep['excluded'] = {'loading_screen_frames': sum(1 for i in slow if S.loadscreen[i]),
                       'quitting_frames': sum(1 for i in slow if S.quitting[i] and not S.loadscreen[i])}
    outside_counts = Counter()
    for e in ep_list:
        if e['transition'] or e['quitting']:
            continue
        for t in e['outside']:
            outside_counts[re.sub(r' [\d.]+ -> [\d.]+.*$', '', t)] += 1
    rep['outside_recurring'] = outside_counts.most_common(8)
    rep['slow_frames'] = len(slow)
    rep['slow_pct'] = round(100.0 * len(slow) / n, 2)
    rep['xr_dropped_total'] = int(sum(x for x in F['xr_dropped'] if x == x and x > 0))
    if S.raw_export:
        worst = sorted(S.raw_export, key=lambda r: -(r.get('frame_ms') or 0))[:5]
        rep['raw_worst'] = [{'frame': r.get('frame'), 'ms': r.get('frame_ms'),
                             'main_top': [it[1] + f' {it[2]:.1f}' for it in (r.get('threads') or [{}])[0].get('items', [])[:8] if it[0] <= 2]}
                            for r in worst]
    rep['summary'] = summary(rep)
    return rep


def summary(rep):
    lines = []
    s = rep['session']
    n_slow, eps = rep['slow_frames'], rep['episodes']
    lines.append(f"{rep['frames']} frames over {s['duration_s']:.0f} s; frame budget {s['budget_ms']} ms (slow = over {s['slow_threshold_ms']} ms); "
                 f"{n_slow} slow frames ({rep['slow_pct']}%) in {len(eps)} episode(s).")
    lines.append(f"GPU time source: {s['gpu_source']}; {s['frames_with_gpu_time']} of {s['frames']} frames have a GPU time, "
                 f"{s['frames_with_render_thread_time']} a render-thread time.")
    if not s['frames_with_gpu_time']:
        lines.append('WITHOUT GPU TIME a GPU-bound frame cannot be told from an XR runtime wait: such frames are reported as xr_runtime.')
    lines.append(f"Recorders: {s.get('fixed_recorders_present')} fixed present. Can attribute: " + '; '.join(s.get('can_attribute', [])) + '.')
    if s.get('cannot_attribute'):
        lines.append('Cannot attribute in this session: ' + '; '.join(s['cannot_attribute']) + '.')
    if not n_slow:
        lines.append('No dropped frames were recorded.')
        return lines
    rk = rep['ranking']
    ex = rep['excluded']
    lines.append(f"{rep['slow_frames_gameplay']} slow frames in {rep['episodes_gameplay']} episode(s) were in gameplay; left out: {ex['loading_screen_frames']} "
                 f"under a loading screen / warm-up / scene activation, {ex['quitting_frames']} while quitting. The ranking is for gameplay.")
    if rk:
        top = rk[0]
        share = 100.0 * top['slow_frames'] / max(1, rep['slow_frames_gameplay'])
        lines.append(f"Main cause: {top['meaning']} - {top['slow_frames']} slow frames ({share:.0f}%), {top['lost_ms'] / 1000:.1f} s lost, {top['episodes']} episode(s).")
        for r in rk[1:3]:
            lines.append(f"Next: {r['meaning']} - {r['slow_frames']} slow frames, {r['lost_ms'] / 1000:.1f} s lost.")
    p = rep['periodicity']
    if p.get('periodic'):
        lines.append(f"The episodes repeat: median interval {p.get('interval_median_s')} s ({p.get('intervals_fitting')} intervals fit), "
                     f"autocorrelation peak at {p.get('autocorr_best_lag_s')} s (r={p.get('autocorr_r')}). A fixed schedule like this points at a timer, "
                     f"not at what the player was doing.")
    if rep['outside_recurring']:
        lines.append('Outside the game during episodes: ' + '; '.join(f'{t} ({n} episodes)' for t, n in rep['outside_recurring'][:4]) + '.')
    lines.append(f"Stream link (inferred): {s['link_inferred']}. OpenXR runtime: {s['openxr_runtime_registry'] or s['openxr_runtime_in_game']}.")
    if not s.get('frame_timing_stats'):
        lines.append('FrameTimingManager was off in this player (build without PORTTEST_FRAME_TIMING=1): GPU / render-thread times come '
                     'from the lagging counters or the XR runtime only, if at all.')
    return lines


def text(rep, max_episodes):
    out = []
    w = out.append
    w(f"perf report: {rep['folder']}")
    if rep.get('error'):
        w(rep['error']); return '\n'.join(out)
    for line in rep['summary']:
        w('  ' + line)
    w('')
    w('session: ' + json.dumps({k: v for k, v in rep['session'].items() if k != 'session_json'}, default=str))
    w('')
    w(f"episodes ({len(rep['episodes'])}; first {max_episodes} shown, worst first after that):")
    eps = rep['episodes']
    shown = eps[:max_episodes] if len(eps) <= max_episodes else sorted(eps, key=lambda e: -e['worst_ms'])[:max_episodes]
    for e in sorted(shown, key=lambda e: e['start_s']):
        causes = ', '.join(f"{k} {v['frames']}f/{v['ms']:.0f}ms" for k, v in list(e['causes'].items())[:3])
        wf = e['worst_frame']
        w(f"  t={e['start_s']:8.2f}s  {e['length_s']:5.2f}s  {e['slow_frames']:3d} slow / {e['frames_spanned']:4d} frames  worst {e['worst_ms']:6.1f} ms  "
          f"cause {e['cause']}  [{causes}]")
        w(f"      worst frame: dt {wf.get('dt')} budget {wf.get('budget')} gpu {wf.get('gpu')} rt {wf.get('rt')} xr_wait {wf.get('xr_wait')} "
          f"main {wf.get('main_work')} outside-loop {wf.get('outside')} gc {wf.get('gc_collections')} logs {wf.get('log_lines')}"
          + (" | paused" if e['paused'] else '') + (" | loading screen / warm-up (not gameplay)" if e['transition'] else '')
          + (" | quitting (not gameplay)" if e['quitting'] else '') + (" | app unfocused" if e['unfocused'] else ''))
        if e['top_systems']:
            w('      top: ' + '; '.join(f'{n} {ms:.1f}' for n, ms in e['top_systems']))
        if e['events'] or e['xr_session_states']:
            w('      events: ' + '; '.join(e['xr_session_states'] + e['events']))
        if e['outside']:
            w('      outside: ' + '; '.join(e['outside']))
    w('')
    w('periodicity: ' + json.dumps(rep['periodicity']))
    w('')
    for title, key in (('causes ranked by lost time (gameplay):', 'ranking'), ('all slow frames incl. loading screens:', 'ranking_all')):
        w(title)
        for r in rep[key]:
            w(f"  {r['cause']:14s} {r['slow_frames']:6d} slow frames  {r['lost_ms'] / 1000:7.2f} s lost  {r['episodes']:4d} episodes  - {r['meaning']}")
    if rep.get('raw_worst'):
        w('')
        w('profiler stream, worst frames (main thread, top levels):')
        for r in rep['raw_worst']:
            w(f"  frame {r['frame']} {r['ms']} ms: " + '; '.join(r['main_top']))
    return '\n'.join(out)


def write_csv(S, path):
    fr = S.frames
    with open(path, 'w', encoding='utf-8', newline='') as f:
        cur = None
        for i in range(len(fr)):
            frame, qpc, utc, v, s = fr.row(i)
            if s is not cur:
                cur = s
                f.write('frame,qpc_s,utc_ms,' + ','.join('"%s"' % c.replace('"', "'") for c in s['columns']) + '\n')
            f.write(f'{int(frame)},{qpc:.6f},{int(utc)},' + ','.join('' if x != x else f'{x:.4g}' for x in v) + '\n')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__); return 0
    folder = argv[0]
    max_eps = int(argv[argv.index('--episodes') + 1]) if '--episodes' in argv else 60
    S = Session(folder)
    rep = build(S, max_eps)
    t = text(rep, max_eps)
    print(t)
    with open(os.path.join(folder, 'report.txt'), 'w', encoding='utf-8') as f:
        f.write(t + '\n')
    jpath = argv[argv.index('--json') + 1] if '--json' in argv else os.path.join(folder, 'report.json')
    with open(jpath, 'w', encoding='utf-8') as f:
        json.dump(rep, f, indent=1, default=str)
    if '--csv' in argv:
        write_csv(S, os.path.join(folder, 'frames.csv'))
    print(f'\nwritten: {os.path.join(folder, "report.txt")}, {jpath}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
