# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Accept generic Linux DVB ioctl numbers in Python programs on MIPS."""

import os
import sys


def _install():
    import fcntl

    original = fcntl.ioctl
    if getattr(original, "_hds_dvb_mips", False) is True:
        return

    # Match the entire UAPI request, including size. MIPS swaps the generic
    # read/write bits and uses bit 29 for _IO. _IOWR needs no conversion.
    requests = {
        0x6F29: 0x20006F29,          # DMX_START
        0x6F2A: 0x20006F2A,          # DMX_STOP
        0x403C6F2B: 0x803C6F2B,      # DMX_SET_FILTER
        0x40146F2C: 0x80146F2C,      # DMX_SET_PES_FILTER
        0x6F2D: 0x20006F2D,          # DMX_SET_BUFFER_SIZE
        0x800A6F2F: 0x400A6F2F,      # DMX_GET_PES_PIDS
        0x40046F31: 0x80046F31,      # DMX_SET_SOURCE
        0x40026F33: 0x80026F33,      # DMX_ADD_PID
        0x40026F34: 0x80026F34,      # DMX_REMOVE_PID
        0x80A86F3D: 0x40A86F3D,      # FE_GET_INFO
        0x80046F45: 0x40046F45,      # FE_READ_STATUS
        0x80046F46: 0x40046F46,      # FE_READ_BER
        0x80026F47: 0x40026F47,      # FE_READ_SIGNAL_STRENGTH
        0x80026F48: 0x40026F48,      # FE_READ_SNR
        0x80046F49: 0x40046F49,      # FE_READ_UNCORRECTED_BLOCKS
    }
    # dtv_properties contains a pointer aligned for the calling process.
    size = (8 if sys.maxsize <= 0x7FFFFFFF else 16) << 16
    requests[0x40006F52 | size] = 0x80006F52 | size  # FE_SET_PROPERTY
    requests[0x80006F53 | size] = 0x40006F53 | size  # FE_GET_PROPERTY

    def ioctl(fd, request, /, *args):
        native = requests.get(request) if isinstance(request, int) else None
        if native is not None:
            length = (request >> 16) & 0x1FFF
            # Do not activate a transfer into or from an undersized buffer.
            if length and args and not isinstance(args[0], int):
                try:
                    with memoryview(args[0]) as view:
                        if view.nbytes < length:
                            native = None
                except (TypeError, ValueError):
                    native = None
        return original(fd, request if native is None else native, *args)

    ioctl.__doc__ = original.__doc__
    ioctl._hds_dvb_mips = True
    fcntl.ioctl = ioctl


def _model():
    try:
        with open("/proc/stb/info/vumodel") as f:
            return f.read(32).strip().lower()
    except (OSError, ValueError):
        return ""


def _pcr():
    """PID of the clock of the running channel; -1 when it is not known"""
    try:
        import NavigationInstance
        from enigma import iServiceInformation
        service = NavigationInstance.instance.getCurrentService()
        return service.info().getInfo(iServiceInformation.sPCRPID)
    except Exception:
        return -1


def _keep_clock_filter():
    """AS1223, AS1392 (Vu+ Duo2, 17.12 and 21.12.2026): the receiver stood still 1-3 s after a zap with a subtitle
    translator from outside the image running, until the watchdog restarted it hard. The last call of its capture thread
    ("_in_run") was DMX_STOP, which never came back from the driver. Next to its subtitle filter that thread first tries
    the clock of the channel (there the PID of the picture, which the decoder already plays), gets nothing for 1.2 s,
    stops that filter and takes the clock from the sound. Here only this one filter does not reach the driver: the thread
    sees that nothing comes, as it always did, and goes on with the sound. Every other filter, thread and program is left
    alone. The driver itself is not repaired by this."""
    import errno
    import fcntl

    ioctl_before, read_before = fcntl.ioctl, os.read
    if getattr(ioctl_before, "_hds_clock", False) is True:
        return

    def capture():
        threading = sys.modules.get("threading")
        thread = threading.current_thread() if threading else None
        return thread if thread is not None and "_in_run" in thread.name else None

    def ioctl(fd, request, /, *args):
        code = request & 0xFFFF if isinstance(request, int) else 0
        thread = capture() if code in (0x6F2A, 0x6F2C) and isinstance(fd, int) else None
        if thread is None:
            return ioctl_before(fd, request, *args)
        # Both live as long as the thread: the filters it runs, and the one that the driver was not told about.
        state = thread.__dict__.setdefault("_hds_filters", {"on": set(), "kept": None, "done": False})
        if code == 0x6F2A:
            state["on"].discard(fd)
            if state["kept"] == fd:
                state["kept"] = None
                return 0
            return ioctl_before(fd, request, *args)
        if not state["done"] and state["on"] - {fd} and args and isinstance(args[0], (bytes, bytearray)) \
                and len(args[0]) >= 2 and int.from_bytes(args[0][:2], sys.byteorder) == _pcr():
            state["done"] = True  # once: on a radio channel the sound may have the same PID
            state["kept"] = fd
            return bytes(args[0]) if isinstance(args[0], bytes) else 0
        result = ioctl_before(fd, request, *args)
        state["on"].add(fd)
        if state["kept"] == fd:
            state["kept"] = None
        return result

    def read(fd, length, /):
        thread = capture()
        if thread is not None and (thread.__dict__.get("_hds_filters") or {}).get("kept") == fd:
            raise BlockingIOError(errno.EAGAIN, os.strerror(errno.EAGAIN))
        return read_before(fd, length)

    ioctl.__doc__, read.__doc__ = ioctl_before.__doc__, read_before.__doc__
    ioctl._hds_dvb_mips = ioctl._hds_clock = True
    fcntl.ioctl, os.read = ioctl, read


if hasattr(os, "uname") and os.uname().machine.lower().startswith("mips"):
    _install()
    if _model() == "duo2":
        _keep_clock_filter()
