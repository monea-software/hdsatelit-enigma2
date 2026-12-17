# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Retire idle workers from the existing background memory check."""
import threading
import time
from functools import lru_cache


def sub512(path="/proc/meminfo"):
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return 0 < int(line.split()[1]) < 512 * 1024
    except (OSError, ValueError, IndexError):
        pass
    return False


@lru_cache(maxsize=1)
def mic():
    return sub512()


_lock = threading.Lock()
_idle = {}


def repaus(close, lock):
    """Called under the worker's I/O lock after a complete transaction."""
    if mic():
        with _lock:
            _idle[close] = (time.monotonic() + 60, lock)


def trim():
    # Release unused libc heap pages without evicting live data or file caches.
    try:
        import ctypes
        ctypes.CDLL(None).malloc_trim(0)
    except (ImportError, OSError, AttributeError):
        pass


def retrage(now):
    with _lock:
        pending = list(_idle.items())
    for close, entry in pending:
        deadline, lock = entry
        if deadline > now or not lock.acquire(False):
            continue
        try:
            with _lock:
                if _idle.get(close) is not entry:
                    continue
                del _idle[close]
            close()
        except Exception as e:
            print("[HdsRam] idle worker: %s" % type(e).__name__)
        finally:
            lock.release()
