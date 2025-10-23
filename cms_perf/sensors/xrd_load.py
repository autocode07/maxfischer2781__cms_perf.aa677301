"""
Sensors for resources used by XRootD processes
"""
from typing import List
import time

import psutil

from ..setup.cli_parser import cli_call


def rescan(interval):
    return min(interval * 10, 3600)


@cli_call(name="xrd.piowait")
def xrd_piowait(interval: float) -> float:
    """Percentage of time waiting for IO by all XRootD processes"""
    tracker = cached_tracker(interval)
    return 100.0 * tracker.io_wait()


@cli_call(name="xrd.nfds")
def xrd_numfds(interval: float) -> float:
    """Number of file descriptors by all XRootD processes"""
    tracker = cached_tracker(interval)
    return tracker.num_fds()


@cli_call(name="xrd.nthreads")
def xrd_threads(interval: float) -> float:
    """Number of threads by all XRootD processes"""
    tracker = cached_tracker(interval)
    return tracker.num_threads()


def cached_tracker(interval: float):
    try:
        return TRACKER_CACHE[interval]
    except KeyError:
        tracker = XrootdTracker(rescan_interval=rescan(interval))
        TRACKER_CACHE[interval] = tracker
        return tracker


TRACKER_CACHE = {}


def is_alive(proc: psutil.Process) -> bool:
    """Test that `proc` is running but not a zombie"""
    return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE


class XrootdTracker:
    def __init__(self, rescan_interval: float):
        self.rescan_interval = rescan_interval
        self._next_scan = 0.0
        self._xrootd_procs: List[psutil.Process] = []

    @property
    def xrootds(self) -> List[psutil.Process]:
        if self._refresh_xrootds():
            self._xrootd_procs = [
                proc
                for proc in psutil.process_iter()
                if proc.name() == "xrootd" and is_alive(proc)
            ]
            self._next_scan = time.time() + self.rescan_interval
        return self._xrootd_procs

    def _refresh_xrootds(self):
        """Refresh the list of XRootD processes"""
        self._xrootd_procs = []
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if proc.info['name'] and 'xrootd' in proc.info['name'].lower():
                    self._xrootd_procs.append(proc)
                elif proc.info['cmdline']:
                    cmdline_str = ' '.join(proc.info['cmdline']).lower()
                    if 'xrootd' in cmdline_str:
                        self._xrootd_procs.append(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
    
        self._next_scan = time.time() + self.rescan_interval

    def io_wait(self) -> float:
        return max((xrd.cpu_times().iowait for xrd in self.xrootds), default=0)

    def num_fds(self) -> int:
        return sum(xrd.num_fds() for xrd in self.xrootds)

    def num_threads(self) -> int:
        return sum(xrd.num_threads() for xrd in self.xrootds)
