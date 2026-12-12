"""wp-perf: outside-the-process sampler for a perf session (started by play.py --perf next to the game).

    python perf_sampler.py --out <session folder> [--pid <game pid>] [--stop-file <file>] [--seconds N] [--no-adb]

Read-only: changes no setting, installs nothing (Python standard library, ctypes, and what Windows already has:
typeperf, powercfg, pnputil, nvidia-smi if present, the adb already running from C:/adb if any). Writes into --out:
  sampler.jsonl         one line per second ("kind":"s"): system CPU per logical core and total, top 5 processes by CPU
                        (% of one core), the VR processes always (Virtual Desktop Streamer / Service, Meta Link / OVR,
                        SteamVR, adb, the game), memory / commit (GetPerformanceInfo), typeperf counters (page faults,
                        disk queue, effective CPU clock % "Processor Performance", context switches, processor queue),
                        per-adapter network rates (GetIfTable2, every adapter incl. a USB / RNDIS / NCM one that appears
                        when the headset is tethered), GPU (nvidia-smi: utilization, ENCODER / decoder, VRAM, temperature,
                        clocks, power, pstate, clock-event reasons, PCIe link) and per-process GPU use (nvidia-smi pmon:
                        sm / enc / dec per pid: the Streamer's encoder share)
                        every 10 s ("kind":"conn"): the VR processes' TCP connections and UDP sockets, addresses
                        classified (loopback / private LAN / link-local / USB-tether subnet / public - public addresses are
                        not written), which tells Wi-Fi from USB (adb forward = loopback, tether = its own adapter)
                        every 10 s ("kind":"adb", only when an adb server from C:/adb/adb.exe is ALREADY running - never
                        starts one, so a Streamer-owned adb is never disturbed; --no-adb turns it off): headset thermal
                        status / temperatures and battery lines (dumpsys thermalservice / battery; read-only)
  sampler_static.json   start facts: active OpenXR runtime (registry HKLM/HKCU Khronos\\OpenXR\\1\\ActiveRuntime and
                        XR_RUNTIME_JSON) and its JSON name, power plan, GPU / driver, Windows version, logical CPUs,
                        Meta USB devices present (pnputil, VID 2833), adb forwards (if the guard allows), clocks
  sampler_end.json      the same facts at the end, plus the Virtual Desktop OpenXR log lines written during the session
                        (C:/ProgramData/Virtual Desktop/OpenXR.log; user-profile paths replaced; nothing else is copied)
Timestamps: "t" = QueryPerformanceCounter seconds (the same clock as the game's Stopwatch / qpc_s), "utc" = ms.
"""
import argparse, ctypes, ctypes.wintypes as W, datetime, json, os, platform, re, subprocess, sys, threading, time

ADB = os.environ.get('PORTTEST_ADB', r'C:\adb\adb.exe')   # only used when a server from this very binary already runs
WATCH = re.compile(r'virtualdesktop|virtual desktop|ovrserver|ovrservicelauncher|oculus|ovrredir|metaquest|vrserver|vrcompositor|vrmonitor|vrdashboard|^adb\.exe$|porttest', re.I)
CREATE_NO_WINDOW = 0x08000000

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
ntdll = ctypes.WinDLL('ntdll')
psapi = ctypes.WinDLL('psapi')
iphlp = ctypes.WinDLL('iphlpapi')

# ------------------------------------------------------------------------------------------------ clocks
_freq = W.LARGE_INTEGER()
k32.QueryPerformanceFrequency(ctypes.byref(_freq))


def qpc_s():
    c = W.LARGE_INTEGER()
    k32.QueryPerformanceCounter(ctypes.byref(c))
    return c.value / _freq.value


def utc_ms():
    return int(time.time() * 1000)


# ------------------------------------------------------------------------------------------------ CPU per core
class SPPI(ctypes.Structure):   # SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION
    _fields_ = [('Idle', ctypes.c_int64), ('Kernel', ctypes.c_int64), ('User', ctypes.c_int64),
                ('Dpc', ctypes.c_int64), ('Interrupt', ctypes.c_int64), ('InterruptCount', ctypes.c_uint32)]


def core_times(n):
    buf = (SPPI * n)()
    ret = ctypes.c_ulong()
    st = ntdll.NtQuerySystemInformation(8, ctypes.byref(buf), ctypes.sizeof(buf), ctypes.byref(ret))
    if st != 0:
        return None
    return [(b.Idle, b.Kernel + b.User) for b in buf]   # kernel time includes idle


# ------------------------------------------------------------------------------------------------ processes
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class FILETIME(ctypes.Structure):
    _fields_ = [('lo', W.DWORD), ('hi', W.DWORD)]


def _ft(f):
    return (f.hi << 32) | f.lo


def list_pids():
    n = 4096
    while True:
        arr = (W.DWORD * n)()
        got = W.DWORD()
        if not psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr), ctypes.byref(got)):
            return []
        cnt = got.value // 4
        if cnt < n:
            return list(arr[:cnt])
        n *= 2


class Procs:
    def __init__(self):
        self.prev = {}     # pid -> (create, cpu100ns)
        self.names = {}    # (pid, create) -> name
        self.paths = {}

    def sample(self):
        out = {}
        for pid in list_pids():
            if pid == 0:
                continue
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h:
                continue
            try:
                c, e, kt, ut = FILETIME(), FILETIME(), FILETIME(), FILETIME()
                if not k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(kt), ctypes.byref(ut)):
                    continue
                create = _ft(c)
                key = (pid, create)
                if key not in self.names:
                    buf = ctypes.create_unicode_buffer(1024)
                    size = W.DWORD(1024)
                    path = buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ''
                    self.names[key] = os.path.basename(path) or f'pid{pid}'
                    self.paths[key] = path
                out[pid] = (create, _ft(kt) + _ft(ut))
            finally:
                k32.CloseHandle(h)
        return out

    def rates(self, now, dt_s):
        """[(name, pid, pct of one core)] for every process seen in both samples."""
        res = []
        for pid, (create, cpu) in now.items():
            p = self.prev.get(pid)
            if p and p[0] == create and dt_s > 0:
                res.append((self.names.get((pid, create), '?'), pid, (cpu - p[1]) / 1e7 / dt_s * 100.0))
        self.prev = now
        return res

    def path_of(self, pid):
        for (p, c), path in self.paths.items():
            if p == pid:
                return path
        return ''


# ------------------------------------------------------------------------------------------------ memory
class PERFINFO(ctypes.Structure):
    _fields_ = [('cb', W.DWORD), ('CommitTotal', ctypes.c_size_t), ('CommitLimit', ctypes.c_size_t), ('CommitPeak', ctypes.c_size_t),
                ('PhysicalTotal', ctypes.c_size_t), ('PhysicalAvailable', ctypes.c_size_t), ('SystemCache', ctypes.c_size_t),
                ('KernelTotal', ctypes.c_size_t), ('KernelPaged', ctypes.c_size_t), ('KernelNonpaged', ctypes.c_size_t),
                ('PageSize', ctypes.c_size_t), ('HandleCount', W.DWORD), ('ProcessCount', W.DWORD), ('ThreadCount', W.DWORD)]


def memory():
    p = PERFINFO()
    p.cb = ctypes.sizeof(p)
    if not psapi.GetPerformanceInfo(ctypes.byref(p), p.cb):
        return {}
    pg = p.PageSize / 1048576.0
    return {'commit_mb': round(p.CommitTotal * pg), 'commit_limit_mb': round(p.CommitLimit * pg),
            'avail_mb': round(p.PhysicalAvailable * pg), 'cache_mb': round(p.SystemCache * pg),
            'threads': p.ThreadCount, 'handles': p.HandleCount, 'processes': p.ProcessCount}


# ------------------------------------------------------------------------------------------------ network adapters
class GUID(ctypes.Structure):
    _fields_ = [('d1', ctypes.c_uint32), ('d2', ctypes.c_uint16), ('d3', ctypes.c_uint16), ('d4', ctypes.c_ubyte * 8)]


class IFROW2(ctypes.Structure):   # MIB_IF_ROW2 (1352 bytes on x64; checked at start)
    _fields_ = [('Luid', ctypes.c_uint64), ('Index', ctypes.c_uint32), ('Guid', GUID),
                ('Alias', ctypes.c_wchar * 257), ('Description', ctypes.c_wchar * 257),
                ('PhysLen', ctypes.c_uint32), ('Phys', ctypes.c_ubyte * 32), ('PermPhys', ctypes.c_ubyte * 32),
                ('Mtu', ctypes.c_uint32), ('Type', ctypes.c_uint32), ('TunnelType', ctypes.c_uint32), ('MediaType', ctypes.c_uint32),
                ('PhysicalMediumType', ctypes.c_uint32), ('AccessType', ctypes.c_uint32), ('DirectionType', ctypes.c_uint32),
                ('Flags', ctypes.c_ubyte), ('OperStatus', ctypes.c_uint32), ('AdminStatus', ctypes.c_uint32), ('MediaConnectState', ctypes.c_uint32),
                ('NetworkGuid', GUID), ('ConnectionType', ctypes.c_uint32), ('TxSpeed', ctypes.c_uint64), ('RxSpeed', ctypes.c_uint64),
                ('InOctets', ctypes.c_uint64), ('InUcastPkts', ctypes.c_uint64), ('InNUcastPkts', ctypes.c_uint64), ('InDiscards', ctypes.c_uint64),
                ('InErrors', ctypes.c_uint64), ('InUnknownProtos', ctypes.c_uint64), ('InUcastOctets', ctypes.c_uint64), ('InMulticastOctets', ctypes.c_uint64),
                ('InBroadcastOctets', ctypes.c_uint64), ('OutOctets', ctypes.c_uint64), ('OutUcastPkts', ctypes.c_uint64), ('OutNUcastPkts', ctypes.c_uint64),
                ('OutDiscards', ctypes.c_uint64), ('OutErrors', ctypes.c_uint64), ('OutUcastOctets', ctypes.c_uint64), ('OutMulticastOctets', ctypes.c_uint64),
                ('OutBroadcastOctets', ctypes.c_uint64), ('OutQLen', ctypes.c_uint64)]


PHYS = {0: 'unspecified', 1: 'wlan', 9: 'wifi', 10: 'bluetooth', 14: 'ethernet', 17: 'wwan', 19: 'loopback?'}
IFTYPE = {6: 'ethernet', 71: 'wifi', 24: 'loopback', 53: 'virtual', 131: 'tunnel', 243: 'wwan'}


def adapters():
    """{alias: (in_octets, out_octets, description, kind, rx_speed)} for real (non-filter) adapters that are up."""
    if ctypes.sizeof(IFROW2) != 1352:
        return {}
    p = ctypes.c_void_p()
    if iphlp.GetIfTable2(ctypes.byref(p)) != 0:
        return {}
    try:
        n = ctypes.c_uint32.from_address(p.value).value
        rows = (IFROW2 * n).from_address(p.value + 8)
        out = {}
        for r in rows:
            if r.Flags & 0x2 or r.OperStatus != 1 or r.Type == 24:   # filter interfaces, down, loopback
                continue
            d = r.Description
            kind = IFTYPE.get(r.Type, str(r.Type))
            if re.search(r'rndis|ncm|usb|android|quest|oculus|meta', d, re.I):
                kind += '/usb?'
            out[r.Alias] = (r.InOctets, r.OutOctets, d, kind, r.RxSpeed)
        return out
    finally:
        iphlp.FreeMibTable(p)


# ------------------------------------------------------------------------------------------------ TCP / UDP owners
def _ipv4(dw):
    return '.'.join(str((dw >> (8 * i)) & 0xFF) for i in range(4))


def classify_ip(ip):
    a = [int(x) for x in ip.split('.')]
    if a[0] == 127: return 'loopback'
    if a[0] == 0: return 'any'
    if a[0] == 169 and a[1] == 254: return 'link-local'
    if a[0] == 192 and a[1] == 168 and a[2] in (42, 43, 44, 49): return 'usb-tether?'   # Android USB tethering subnets
    if a[0] == 10 or (a[0] == 172 and 16 <= a[1] <= 31) or (a[0] == 192 and a[1] == 168): return 'lan'
    if a[0] == 100 and 64 <= a[1] <= 127: return 'cgnat/vpn'
    return 'public'


def safe_ip(ip):
    return ip if classify_ip(ip) != 'public' else 'public'


def tcp_udp(pids):
    """Connections of the given pids (IPv4): [{'pid','proto','local','remote','state','class'}]."""
    res = []
    try:
        size = W.DWORD(0)
        iphlp.GetExtendedTcpTable(None, ctypes.byref(size), False, 2, 5, 0)
        buf = ctypes.create_string_buffer(size.value + 4096)
        size = W.DWORD(len(buf))
        if iphlp.GetExtendedTcpTable(buf, ctypes.byref(size), False, 2, 5, 0) == 0:
            n = ctypes.c_uint32.from_buffer(buf).value
            rowsz = 24
            for i in range(n):
                off = 4 + i * rowsz
                st, la, lp, ra, rp, pid = (ctypes.c_uint32.from_buffer(buf, off + 4 * k).value for k in range(6))
                if pid in pids:
                    rip = _ipv4(ra)
                    res.append({'pid': pid, 'proto': 'tcp', 'local': f'{safe_ip(_ipv4(la))}:{((lp & 0xFF) << 8) | ((lp >> 8) & 0xFF)}',
                                'remote': f'{safe_ip(rip)}:{((rp & 0xFF) << 8) | ((rp >> 8) & 0xFF)}', 'state': st, 'class': classify_ip(rip)})
        size = W.DWORD(0)
        iphlp.GetExtendedUdpTable(None, ctypes.byref(size), False, 2, 1, 0)
        buf = ctypes.create_string_buffer(size.value + 4096)
        size = W.DWORD(len(buf))
        if iphlp.GetExtendedUdpTable(buf, ctypes.byref(size), False, 2, 1, 0) == 0:
            n = ctypes.c_uint32.from_buffer(buf).value
            for i in range(n):
                off = 4 + i * 12
                la, lp, pid = (ctypes.c_uint32.from_buffer(buf, off + 4 * k).value for k in range(3))
                if pid in pids:
                    lip = _ipv4(la)
                    res.append({'pid': pid, 'proto': 'udp', 'local': f'{safe_ip(lip)}:{((lp & 0xFF) << 8) | ((lp >> 8) & 0xFF)}', 'class': classify_ip(lip)})
    except Exception as e:
        res.append({'error': type(e).__name__})
    return res


# ------------------------------------------------------------------------------------------------ streaming tools
class Streamer(threading.Thread):
    """Runs a command that prints one record per interval; keeps the latest parsed record."""
    def __init__(self, cmd, parse):
        super().__init__(daemon=True)
        self.cmd, self.parse, self.latest, self.proc, self.error = cmd, parse, None, None, None
        self.lock = threading.Lock()

    def run(self):
        try:
            self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                         encoding='utf-8', errors='replace', creationflags=CREATE_NO_WINDOW)
            state = {}
            for line in self.proc.stdout:
                r = self.parse(line, state)
                if r is not None:
                    with self.lock:
                        self.latest = r
        except Exception as e:
            self.error = type(e).__name__ + ': ' + str(e)

    def take(self):
        with self.lock:
            r, self.latest = self.latest, None
            return r

    def stop(self):
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
        except Exception:
            pass


TYPEPERF = [r'\Memory\Page Faults/sec', r'\Memory\Pages/sec', r'\PhysicalDisk(_Total)\Current Disk Queue Length',
            r'\PhysicalDisk(_Total)\% Disk Time', r'\Processor Information(_Total)\% Processor Performance',
            r'\Processor Information(_Total)\% Processor Utility', r'\Processor Information(_Total)\Processor Frequency',
            r'\System\Context Switches/sec', r'\System\Processor Queue Length']


def parse_typeperf(line, state):
    line = line.strip()
    if not line.startswith('"'):
        return None
    cells = [c.strip('"') for c in line.split('","')]
    if 'cols' not in state:
        state['cols'] = [c.split('\\')[-1] for c in cells[1:]]
        return None
    out = {}
    for name, v in zip(state['cols'], cells[1:]):
        try:
            out[name] = round(float(v), 2)
        except ValueError:
            pass
    return out


SMI_FIELDS = ['utilization.gpu', 'utilization.memory', 'utilization.encoder', 'utilization.decoder', 'encoder.stats.sessionCount',
              'encoder.stats.averageFps', 'encoder.stats.averageLatency', 'memory.used', 'memory.total', 'temperature.gpu',
              'clocks.gr', 'clocks.mem', 'power.draw', 'pstate', 'clocks_event_reasons.active', 'pcie.link.gen.gpucurrent',
              'pcie.link.width.current']


def parse_smi(line, state):
    cells = [c.strip() for c in line.strip().split(',')]
    if len(cells) != len(SMI_FIELDS):
        return None
    out = {}
    for k, v in zip(SMI_FIELDS, cells):
        try:
            out[k] = float(v)
        except ValueError:
            out[k] = v
    return out


def parse_pmon(line, state, now=None):
    """nvidia-smi pmon prints one block of lines per interval (one per GPU process); a block is complete when the
    next line arrives more than 0.4 s later. Returns the previous block {pid: {sm, mem, enc, dec, command}} then."""
    s = line.strip()
    if s.startswith('# gpu'):
        state['cols'] = s[1:].split()
        return None
    if not s or s.startswith('#'):
        return None
    now = time.monotonic() if now is None else now
    done = None
    if state.get('cur') and now - state.get('last', now) > 0.4:
        done, state['cur'] = state['cur'], {}
    state['last'] = now
    cols = state.get('cols') or ['gpu', 'pid', 'type', 'sm', 'mem', 'enc', 'dec', 'command']
    rec = dict(zip(cols, s.split()))
    try:
        pid = int(rec.get('pid', '-1'))
    except ValueError:
        return done
    if pid < 0:
        return done
    vals = {}
    for k in ('sm', 'mem', 'enc', 'dec'):
        try:
            vals[k] = float(rec.get(k, '-'))
        except ValueError:
            vals[k] = 0.0
    state.setdefault('cur', {})[str(pid)] = dict(vals, command=rec.get('command', '?'))
    return done


# ------------------------------------------------------------------------------------------------ one-off facts
def run(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace',
                           creationflags=CREATE_NO_WINDOW)
        return r.stdout
    except Exception as e:
        return f'<{type(e).__name__}>'


def openxr_runtime():
    import winreg
    out = {}
    for hive, hn in ((winreg.HKEY_LOCAL_MACHINE, 'HKLM'), (winreg.HKEY_CURRENT_USER, 'HKCU')):
        try:
            with winreg.OpenKey(hive, r'SOFTWARE\Khronos\OpenXR\1') as k:
                out[hn] = winreg.QueryValueEx(k, 'ActiveRuntime')[0]
        except OSError:
            pass
    if os.environ.get('XR_RUNTIME_JSON'):
        out['XR_RUNTIME_JSON'] = os.environ['XR_RUNTIME_JSON']
    path = out.get('XR_RUNTIME_JSON') or out.get('HKCU') or out.get('HKLM')
    try:
        with open(path, encoding='utf-8') as f:
            j = json.load(f)
        out['name'] = (j.get('runtime') or {}).get('name') or os.path.basename(path)
    except Exception:
        out['name'] = os.path.basename(path or '') or None
    out['active'] = path
    return out


def redact(s):
    s = re.sub(r'(?i)[a-z]:\\users\\[^\\/:*?"<>|\r\n]+', r'%USERPROFILE%', s)
    s = re.sub(r'(?i)/users/[^/\r\n]+', '/%USERPROFILE%', s)
    return s


def meta_usb():
    out = run(['pnputil', '/enum-devices', '/connected'], timeout=20)
    devs, cur = [], {}
    for line in out.splitlines():
        if ':' not in line:
            if cur:
                devs.append(cur); cur = {}
            continue
        k, v = line.split(':', 1)
        cur[k.strip()] = v.strip()
    if cur:
        devs.append(cur)
    hits = []
    for d in devs:
        iid = next((v for k, v in d.items() if 'Instance ID' in k), '')
        if 'VID_2833' in iid.upper():
            hits.append({'description': next((v for k, v in d.items() if 'Description' in k), ''),
                         'class': next((v for k, v in d.items() if k.startswith('Class Name')), ''),
                         'usb_id': re.sub(r'\\[^\\]+$', r'\\<serial>', iid)})   # no serial number
    return hits


def adb_guard(procs):
    """True when an adb server from C:/adb/adb.exe is already running (the same binary we would call)."""
    if not os.path.exists(ADB):
        return False
    for (pid, c), path in list(procs.paths.items()):
        if os.path.basename(path).lower() == 'adb.exe' and os.path.normcase(path) == os.path.normcase(ADB):
            return True
    return False


def adb_sample():
    rec = {}
    dev = run([ADB, 'devices'], 8)
    rec['devices'] = len([l for l in dev.splitlines()[1:] if l.strip().endswith('device')])
    if not rec['devices']:
        return rec
    th = run([ADB, 'shell', 'dumpsys', 'thermalservice'], 8)
    m = re.search(r'Current thermal status:\s*(\d+)', th)
    rec['thermal_status'] = int(m.group(1)) if m else None
    temps = {}
    sect = th.split('Current temperatures from HAL:')[-1] if 'Current temperatures from HAL:' in th else ''
    for t in re.finditer(r'Temperature\{mValue=([\d.\-]+), mType=(\-?\d+), mName=([^,]+), mStatus=(\d+)', sect):
        temps[t.group(3)] = [float(t.group(1)), int(t.group(4))]
    rec['temps'] = temps
    bat = run([ADB, 'shell', 'dumpsys', 'battery'], 8)
    for key in ('level', 'temperature', 'USB powered', 'AC powered', 'status'):
        m = re.search(r'^\s*' + re.escape(key) + r':\s*(\S+)', bat, re.M)
        if m:
            rec['battery_' + key.replace(' ', '_').lower()] = m.group(1)
    return rec


def static_facts(procs, allow_adb):
    f = {'utc': utc_ms(), 't': qpc_s(), 'qpc_hz': _freq.value, 'windows': platform.platform(), 'logical_cpus': os.cpu_count(),
         'openxr': openxr_runtime(), 'power_plan': run(['powercfg', '/getactivescheme']).strip()}
    gpu = run(['nvidia-smi', '--query-gpu=name,driver_version,pcie.link.gen.max,pcie.link.width.max,power.limit,clocks.max.gr',
               '--format=csv,noheader'])
    f['gpu'] = gpu.strip() if gpu and not gpu.startswith('<') else None
    f['meta_usb_devices'] = meta_usb()
    f['adb_guard'] = allow_adb
    if allow_adb:
        f['adb_forward'] = [redact(l) for l in run([ADB, 'forward', '--list'], 8).splitlines() if l.strip()]
        f['adb_reverse_note'] = 'adb reverse --list needs a device; see adb samples'
    f['vr_processes'] = sorted({n for (p, c), n in procs.names.items() if WATCH.search(n)})
    return f


def vd_openxr_log(since_utc_ms):
    p = r'C:\ProgramData\Virtual Desktop\OpenXR.log'
    out = []
    try:
        with open(p, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                m = re.match(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) ([+-]\d{4})', line)
                if not m:
                    continue
                try:
                    t = datetime.datetime.strptime(m.group(1) + ' ' + m.group(2), '%Y-%m-%d %H:%M:%S %z').timestamp() * 1000
                except ValueError:
                    continue
                if t >= since_utc_ms - 60000:
                    out.append(redact(line.rstrip()))
    except OSError as e:
        out.append(f'<{type(e).__name__}>')
    return out[-2000:]


# ------------------------------------------------------------------------------------------------ main loop
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--pid', type=int, default=0)
    ap.add_argument('--stop-file', default='')
    ap.add_argument('--seconds', type=float, default=0)
    ap.add_argument('--no-adb', action='store_true')
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    t_start_utc = utc_ms()
    procs = Procs()
    first = procs.sample()
    procs.prev = first
    allow_adb = not a.no_adb and adb_guard(procs)
    with open(os.path.join(a.out, 'sampler_static.json'), 'w', encoding='utf-8') as f:
        json.dump(static_facts(procs, allow_adb), f, indent=1)

    ncpu = os.cpu_count() or 1
    tp = Streamer(['typeperf'] + TYPEPERF + ['-si', '1'], parse_typeperf); tp.start()
    has_smi = bool(run(['nvidia-smi', '-L'], 8).strip().startswith('GPU'))
    smi = pmon = None
    if has_smi:
        smi = Streamer(['nvidia-smi', '--query-gpu=' + ','.join(SMI_FIELDS), '--format=csv,noheader,nounits', '-lms', '1000'], parse_smi); smi.start()
        pmon = Streamer(['nvidia-smi', 'pmon', '-d', '1', '-s', 'u'], parse_pmon); pmon.start()

    adb_state = {'latest': None, 'busy': False}

    def adb_job():
        try:
            adb_state['latest'] = adb_sample()
        except Exception as e:
            adb_state['latest'] = {'error': type(e).__name__}
        adb_state['busy'] = False

    out = open(os.path.join(a.out, 'sampler.jsonl'), 'w', encoding='utf-8')
    prev_cores = core_times(ncpu)
    prev_net = adapters()
    prev_t = qpc_s()
    n = 0
    try:
        while True:
            time.sleep(max(0.0, 1.0 - (qpc_s() - prev_t)))
            t = qpc_s(); dt = t - prev_t; prev_t = t
            rec = {'kind': 's', 't': round(t, 6), 'utc': utc_ms(), 'dt': round(dt, 3)}
            cores = core_times(ncpu)
            if cores and prev_cores:
                per = []
                for (i0, k0), (i1, k1) in zip(prev_cores, cores):
                    tot = k1 - k0
                    per.append(round(100.0 * (1 - (i1 - i0) / tot), 1) if tot > 0 else 0.0)
                rec['cpu_cores'] = per
                rec['cpu_total'] = round(sum(per) / len(per), 1)
                rec['cpu_max_core'] = max(per)
            prev_cores = cores
            now = procs.sample()
            rates = procs.rates(now, dt)
            rates.sort(key=lambda x: -x[2])
            rec['top'] = [[nm, pid, round(p, 1)] for nm, pid, p in rates[:5]]
            rec['watch'] = {f'{nm}#{pid}': round(p, 1) for nm, pid, p in rates if WATCH.search(nm) or pid == a.pid}
            rec['mem'] = memory()
            net = adapters()
            rates_net = {}
            for alias, (i1, o1, desc, kind, spd) in net.items():
                p0 = prev_net.get(alias)
                if p0 and dt > 0:
                    rx = (i1 - p0[0]) * 8 / dt / 1e6
                    tx = (o1 - p0[1]) * 8 / dt / 1e6
                    if rx > 0.05 or tx > 0.05:
                        rates_net[alias] = {'rx_mbps': round(rx, 2), 'tx_mbps': round(tx, 2), 'kind': kind}
                elif not p0:
                    rec.setdefault('net_new_adapters', []).append({'alias': alias, 'description': desc, 'kind': kind, 'link_mbps': spd // 1000000})
            for alias in prev_net:
                if alias not in net:
                    rec.setdefault('net_gone_adapters', []).append(alias)
            prev_net = net
            rec['net'] = rates_net
            c = tp.take()
            if c: rec['counters'] = c
            if smi:
                g = smi.take()
                if g: rec['gpu'] = g
                pm = pmon.take()
                if pm:   # processes using the GPU this second, and the watched ones even when idle
                    rec['gpu_proc'] = {pid: v for pid, v in pm.items()
                                       if v.get('sm', 0) + v.get('enc', 0) + v.get('dec', 0) + v.get('mem', 0) > 0 or WATCH.search(v.get('command', ''))}
            if n % 10 == 0:
                pids = {pid for nm, pid, p in rates if WATCH.search(nm)}
                if pids:
                    out.write(json.dumps({'kind': 'conn', 't': round(t, 6), 'utc': utc_ms(),
                                          'procs': {str(pid): procs.names.get((pid, now[pid][0]), '?') for pid in pids if pid in now},
                                          'sockets': tcp_udp(pids)}) + '\n')
                if allow_adb and not adb_state['busy']:
                    if adb_state['latest'] is not None:
                        out.write(json.dumps({'kind': 'adb', 't': round(t, 6), 'utc': utc_ms(), **adb_state['latest']}) + '\n')
                        adb_state['latest'] = None
                    adb_state['busy'] = True
                    threading.Thread(target=adb_job, daemon=True).start()
            out.write(json.dumps(rec) + '\n')
            out.flush()
            n += 1
            if a.seconds and n >= a.seconds:
                break
            if a.stop_file and os.path.exists(a.stop_file):
                break
            if a.pid and a.pid not in now:
                break
    except KeyboardInterrupt:
        pass
    finally:
        out.close()
        tp.stop()
        if smi: smi.stop(); pmon.stop()
        end = static_facts(procs, allow_adb)
        end['vd_openxr_log'] = vd_openxr_log(t_start_utc)
        end['samples'] = n
        with open(os.path.join(a.out, 'sampler_end.json'), 'w', encoding='utf-8') as f:
            json.dump(end, f, indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
