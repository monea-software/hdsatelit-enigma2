# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Retire idle workers from the existing background memory check."""
import threading
import time
from functools import lru_cache


def total_kb(path="/proc/meminfo"):
    """The RAM Linux really has: without what the video driver took of the memory reserved for it (CMA). On zgemmah7, zgemmah17combo and ax51
    the Broadcom driver holds 632 of the 1003 MB, so they are receivers of 371 MB (AST2512A, 12 reports, 25.12.2026)."""
    d = {}
    try:
        with open(path) as f:
            for line in f:
                if line.startswith(("MemTotal:", "CmaTotal:", "CmaFree:")):
                    key, value = line.split()[:2]
                    d[key] = int(value)
    except (OSError, ValueError, IndexError):
        pass
    total = d.get("MemTotal:", 0)
    held = d.get("CmaTotal:", 0) - d.get("CmaFree:", 0) if "CmaFree:" in d else 0
    return total - held if 0 < held < total else total


def sub512(path="/proc/meminfo"):
    return 0 < total_kb(path) < 512 * 1024


def foarte_mic(path="/proc/meminfo"):
    """128 MB (DM500HD): the whole channel list of a dish motor (~13,000 services) no longer fits next to the interface."""
    return 0 < total_kb(path) < 160 * 1024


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
