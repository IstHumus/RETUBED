"""Run a child process and measure it: wall time, peak memory (Windows: peak private bytes and peak working set),
with a watchdog that kills the child when the machine's free physical memory drops below a floor.

Standard library only (ctypes on Windows; on other systems only the wall time is measured).
"""
import ctypes
import os
import subprocess
import sys
import threading
import time

_WIN = sys.platform == 'win32'

if _WIN:
    from ctypes import wintypes

    class _PMC(ctypes.Structure):   # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                    ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                    ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                    ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t),
                    ('PrivateUsage', ctypes.c_size_t)]

    class _MEMSTAT(ctypes.Structure):   # MEMORYSTATUSEX
        _fields_ = [('dwLength', wintypes.DWORD), ('dwMemoryLoad', wintypes.DWORD),
                    ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                    ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                    ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                    ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]

    _psapi = ctypes.WinDLL('psapi')
    _k32 = ctypes.WinDLL('kernel32')
    _psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
    _k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MEMSTAT)]


def mem_counters(handle):
    """(peak private bytes, peak working set) of a process handle, or (0, 0)."""
    if not _WIN:
        return 0, 0
    c = _PMC(); c.cb = ctypes.sizeof(_PMC)
    if not _psapi.GetProcessMemoryInfo(wintypes.HANDLE(int(handle)), ctypes.byref(c), c.cb):
        return 0, 0
    return c.PeakPagefileUsage, c.PeakWorkingSetSize


def machine_memory():
    """(total physical bytes, available physical bytes), or (0, 0) where unknown."""
    if not _WIN:
        try:
            pages, avail, size = os.sysconf('SC_PHYS_PAGES'), os.sysconf('SC_AVPHYS_PAGES'), os.sysconf('SC_PAGE_SIZE')
            return pages * size, avail * size
        except (ValueError, OSError, AttributeError):
            return 0, 0
    m = _MEMSTAT(); m.dwLength = ctypes.sizeof(_MEMSTAT)
    _k32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullTotalPhys, m.ullAvailPhys


def run(cmd, cwd=None, log=None, env=None, min_free_gb=1.5, poll=0.25, started=None, background=False):
    """Run cmd; return dict(rc, wall_s, peak_private, peak_ws, killed, min_free). stdout+stderr go to the log file.
    started: called with the Popen object once the child runs (for a caller that may have to stop it).
    background: run the child (and what it starts) below normal priority, so it gives way to other work."""
    out = open(log, 'w', encoding='utf-8', errors='replace') if log else subprocess.DEVNULL
    t0 = time.time()
    flags = getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) if background else 0
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT, creationflags=flags)
    res = {'peak_private': 0, 'peak_ws': 0, 'killed': False, 'min_free': None}
    if started:
        started(p)
    handle = getattr(p, '_handle', None)

    def sample():
        if handle is not None:
            pp, pw = mem_counters(handle)
            res['peak_private'] = max(res['peak_private'], pp)
            res['peak_ws'] = max(res['peak_ws'], pw)

    while p.poll() is None:
        sample()
        _, free = machine_memory()
        if free:
            res['min_free'] = free if res['min_free'] is None else min(res['min_free'], free)
            if free < min_free_gb * 2**30:
                # the child and everything it started: the content conversion's workers hold the memory, not it
                res['killed'] = True
                kill_tree(p)
                break
        time.sleep(poll)
    p.wait()
    sample()   # the peak counters of an exited process are still readable while we hold its handle
    res['rc'] = p.returncode
    res['wall_s'] = round(time.time() - t0, 2)
    if log:
        out.close()
    return res


def gb(n):
    return round(n / 2**30, 2)


def kill_tree(p):
    """End a child and everything it started."""
    if p is None or p.poll() is not None:
        return
    if _WIN:
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)
    else:
        p.kill()
    try:
        p.wait(timeout=30)
    except subprocess.TimeoutExpired:
        p.kill()
