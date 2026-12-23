# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Common helpers that work the same on Python 3 and Python 2.7 (old images). Made by hdsatelit.com.

Standard library only, no other plugin imports, so the module can be loaded by standalone
scripts (watchdog, relays).
"""
import os
import time


def inlocuieste(sursa, tinta):
    """Atomically move `sursa` over `tinta` (os.replace on Python 3; on Python 2.7 os.rename, atomic on Linux)."""
    f = getattr(os, 'replace', None)
    if f is not None:
        f(sursa, tinta)
    elif os.name == 'nt' and os.path.exists(tinta):
        # only PC tests with Python 2.7: on Windows os.rename does not overwrite an existing file
        os.remove(tinta)
        os.rename(sursa, tinta)
    else:
        os.rename(sursa, tinta)


def monoton():
    """Seconds from a clock that does not jump with system time (time.monotonic on Python 3)."""
    f = getattr(time, 'monotonic', None)
    if f is not None:
        return f()
    try:
        with open('/proc/uptime') as u:
            return float(u.read().split()[0])
    except (IOError, OSError, ValueError, IndexError):
        return time.time()


# ---------------------------------------------------------------- enigma2 signals (lists or objects) On
# most images the signals (eTimer.callback, eConsoleAppContainer.appClosed / dataAvail / stderrAvail / stdoutAvail)
# are Python lists: append / remove. On images with signal-objects they have .connect(fn), which returns a
# connection object; the connection lives ONLY as long as that object lives (if not kept, the callback never comes
# again, without any error). There eTimer has no .callback, only .timeout. So: any
# connection returns a "handle", and the owner (the object holding the timer or container) keeps it as long as it wants
# to receive calls and gives it to disconnect() when it no longer wants to.

def conecteaza(semnal, fn):
    """Connect fn to an enigma2 signal. -> handler, to be kept by owner.
    Python list (most images): append, handler is (list, fn). Object
    with connect (signal-objects): handler is the link object returned by connect."""
    if hasattr(semnal, 'append'):
        semnal.append(fn)
        return (semnal, fn)
    return semnal.connect(fn)


def conecteaza_timer(timer, fn):
    """Connect fn to an eTimer. Where .callback list exists, it is used; otherwise .timeout.connect
    (signal-objects). -> handler, to be kept by owner."""
    lista = getattr(timer, 'callback', None)
    if lista is not None and hasattr(lista, 'append'):
        lista.append(fn)
        return (lista, fn)
    return timer.timeout.connect(fn)


def deconecteaza(manier):
    """Undo a connection made with connect / conecteaza_timer. Does not throw. -> None (to be put in place of the handle).
    (list, fn): remove fn from the list, if it is still there. Connection object (signal-objects): the connection dies when the
    last reference disappears; the owner puts None in its place (the returned value)."""
    if isinstance(manier, tuple) and len(manier) == 2:
        lista, fn = manier
        try:
            lista.remove(fn)
        except Exception:
            pass
    return None


def deconecteaza_toate(maniere):
    """Release all links from a list of handlers and clear the list. Do not throw."""
    try:
        while maniere:
            deconecteaza(maniere.pop())
    except Exception:
        pass


# ---------------------------------------------------------------- boot system and interpreter
def systemd():
    """True if receiver boots with systemd (images that use it)."""
    return os.path.isdir('/run/systemd/system')


def comanda_repornire_interfata():
    """Command (argv list, no shell) that restarts only the enigma2 interface, or None.
    systemd: ['systemctl', 'restart', 'enigma2'] (enigma2.service unit; there enigma2 is no longer raised by
    a script that restarts it in a loop, so signals alone would leave it stopped).
    Without systemd: None = what is used now, i.e., watchdog sends SIGTERM/SIGKILL on enigma2 pid, and the
    image startup script raises it itself."""
    if systemd():
        return ['systemctl', 'restart', 'enigma2']
    return None


_INTERPRETOR = [None]


def _executabil(cale):
    return os.path.isfile(cale) and os.access(cale, os.X_OK)


def interpretor_python():
    """'python3' if it exists on the receiver, otherwise 'python' (images with Python 2.7 only), for
    eConsoleAppContainer commands. Found once per process, with a few os.access on /usr/bin and directories in
    PATH (nothing blocking: no subprocess, no `which`). If neither is found, it remains 'python3'."""
    if _INTERPRETOR[0] is None:
        directoare = ['/usr/bin', '/bin', '/usr/local/bin'] + [d for d in os.environ.get('PATH', '').split(os.pathsep)
                                                            if d]
        ales = 'python3'
        if not any(_executabil(os.path.join(d, 'python3')) for d in directoare):
            if any(_executabil(os.path.join(d, 'python')) for d in directoare):
                ales = 'python'
        _INTERPRETOR[0] = ales
    return _INTERPRETOR[0]


# ---------------------------------------------------------------- texts in enigma2 on Python 2.7
_UNICODE = type(u'')


def text_nativ(x):
    """Text in the form used by enigma2 on each Python: on 2.7 UTF-8 bytes (that's what gettext and widgets give),
    on 3 str. JSON gives unicode on 2.7; mixed with a translated text with diacritics it would give
    UnicodeDecodeError. Any other type (numbers, None) passes unchanged."""
    if _UNICODE is str:
        return x.decode('utf-8', 'replace') if isinstance(x, bytes) else x
    return x.encode('utf-8') if isinstance(x, _UNICODE) else x


def e_text(x):
    """isinstance(x, str) which also receives unicode on 2.7 (values from JSON)."""
    return isinstance(x, (str, _UNICODE))


# ---------------------------------------------------------------- relays and detector on Python 2.7 (LOT-015-PY27) On
# Python 3 the names below are the actual standard functions and exceptions (no extra layer in the data path). On Python
# 2.7 file and network errors come as IOError/OSError/socket.error with errno: here they are translated into the same
# classes as on Python 3, so that an `except BlockingIOError` written once works on both.
import errno as _errno
import sys as _sys

PY2 = _sys.version_info[0] < 3

if PY2:
    import binascii as _binascii
    import subprocess as _subprocess

    class BlockingIOError(EnvironmentError):          # noqa: A001
        pass

    class InterruptedError(EnvironmentError):         # noqa: A001
        pass

    class BrokenPipeError(EnvironmentError):          # noqa: A001
        pass

    class TimeoutExpired(Exception):
        pass

    _BLOCAT = frozenset((_errno.EAGAIN, getattr(_errno, 'EWOULDBLOCK', _errno.EAGAIN), getattr(_errno, 'WSAEWOULDBLOCK', 10035)))
    _TEAVA = frozenset((_errno.EPIPE, getattr(_errno, 'ESHUTDOWN', 108)))

    def _tradus(e):
        n = getattr(e, 'errno', None)
        clasa = (BlockingIOError if n in _BLOCAT else InterruptedError if n == _errno.EINTR else
                 BrokenPipeError if n in _TEAVA else None)
        return None if clasa is None else clasa(n, getattr(e, 'strerror', None) or str(e))

    def citeste_fd(fd, marime):
        """os.read; on 2.7 EAGAIN becomes BlockingIOError, EINTR InterruptedError."""
        try:
            return os.read(fd, marime)
        except EnvironmentError as e:
            t = _tradus(e)
            if t is None:
                raise
            raise t

    def scrie_fd(fd, date):
        try:
            return os.write(fd, date)
        except EnvironmentError as e:
            t = _tradus(e)
            if t is None:
                raise
            raise t

    def primeste(sock, marime):
        try:
            return sock.recv(marime)
        except EnvironmentError as e:
            t = _tradus(e)
            if t is None:
                raise
            raise t

    def trimite(sock, date):
        try:
            return sock.send(date)
        except EnvironmentError as e:
            t = _tradus(e)
            if t is None:
                raise
            raise t

    def accepta(sock):
        try:
            return sock.accept()
        except EnvironmentError as e:
            t = _tradus(e)
            if t is None:
                raise
            raise t

    def din_octeti(b):
        """int.from_bytes(b, 'big')."""
        return int(_binascii.hexlify(b) or b'0', 16)

    def in_octeti(v, n):
        """v.to_bytes(n, 'big')."""
        return _binascii.unhexlify('%0*x' % (2 * n, v)) if n else b''

    def ceas_procesor():
        """time.process_time: processor seconds of the process (user + system)."""
        t = os.times()
        return t[0] + t[1]

    ceas_precis = time.clock if _sys.platform == 'win32' else time.time

    def asteapta_proces(p, secunde):
        """Popen.wait(timeout): TimeoutExpired if the process did not exit in `secunde`."""
        capat = monoton() + secunde
        while p.poll() is None:
            if monoton() >= capat:
                raise TimeoutExpired('procesul %s nu a iesit in %s s' % (p.pid, secunde))
            time.sleep(0.02)
        return p.returncode

    def fisier_nul():
        """For stdin/stdout/stderr of a child process: on 2.7 there is no subprocess.DEVNULL (it closes after Popen)."""
        return open(os.devnull, 'r+b')

    INCHIDE_FD = _sys.platform != 'win32'             # on Windows 2.7 close_fds does not work together with redirects
else:
    import builtins as _builtins
    import socket as _socket
    import subprocess as _subprocess
    BlockingIOError = _builtins.BlockingIOError       # noqa: A001
    InterruptedError = _builtins.InterruptedError     # noqa: A001
    BrokenPipeError = _builtins.BrokenPipeError       # noqa: A001
    TimeoutExpired = _subprocess.TimeoutExpired
    citeste_fd = os.read
    scrie_fd = os.write
    primeste = _socket.socket.recv
    trimite = _socket.socket.send
    accepta = _socket.socket.accept
    ceas_procesor = time.process_time
    ceas_precis = time.perf_counter

    def din_octeti(b):
        return int.from_bytes(b, 'big')

    def in_octeti(v, n):
        return v.to_bytes(n, 'big')

    def asteapta_proces(p, secunde):
        return p.wait(secunde)

    def fisier_nul():
        return _subprocess.DEVNULL

    INCHIDE_FD = True


def pereche_socluri():
    """socket.socketpair(); on Windows with Python 2.7 (without socketpair) two sockets linked via 127.0.0.1."""
    import socket
    f = getattr(socket, 'socketpair', None)
    if f is not None:
        return f()
    asc = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        asc.bind(('127.0.0.1', 0))
        asc.listen(1)
        a = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            a.connect(asc.getsockname())
            b, _ = asc.accept()
        except Exception:
            a.close()
            raise
    finally:
        asc.close()
    return b, a
