# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Proces persistent pentru fotografii primitive ale setarilor, fara obiecte GUI."""
import atexit
import hashlib
import hmac
import marshal
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time

_MAX_CADRU = 32 * 1024 * 1024
_CHEI = ('config.tv.lastservice', 'config.tv.lastroot',
         'config.radio.lastservice', 'config.radio.lastroot')


def _exact(sock, n, deadline=None):
    chunks = []
    while n:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Settings process deadline')
            sock.settimeout(remaining)
        part = sock.recv(min(n, 65536))
        if not part:
            raise EOFError('Settings process closed')
        chunks.append(part)
        n -= len(part)
    return b''.join(chunks)


def _trimite(sock, value):
    data = marshal.dumps(value, 4)
    if len(data) > _MAX_CADRU:
        raise ValueError('Settings frame too large')
    sock.sendall(struct.pack('!I', len(data)) + data)


def _primeste(sock, deadline=None):
    n = struct.unpack('!I', _exact(sock, 4, deadline))[0]
    if n > _MAX_CADRU:
        raise ValueError('Settings frame too large')
    return marshal.loads(_exact(sock, n, deadline))


def _octeti(text):
    try:
        return text.encode('utf-8', 'surrogateescape')
    except UnicodeEncodeError:
        return text.encode('utf-8', 'replace')


def _canal(text, baza):
    def randuri(t):
        parts = t.split('\n')
        if parts and not parts[-1]:
            parts.pop()
        return [p + '\n' for p in parts]
    saved = {}
    for line in randuri(baza):
        key = line.split('=', 1)[0]
        if key in _CHEI:
            saved.setdefault(key, line)
    result, used = [], set()
    for line in randuri(text):
        key = line.split('=', 1)[0]
        if key in _CHEI:
            if key in saved and key not in used:
                result.append(saved[key]); used.add(key)
        else:
            result.append(line)
    result.extend(saved[k] for k in _CHEI if k in saved and k not in used)
    return ''.join(result)


class Pregatire:
    """Cel mult o fotografie si un temporar, publicat numai dupa autorizare."""
    def __init__(self):
        self.nou = None
        self.parts = []
        self.prefix = ['config']
        self.confirmat = None

    def anuleaza(self):
        if self.nou is not None:
            try:
                os.unlink(self.nou)
            except FileNotFoundError:
                pass
        self.nou = None
        self.parts = []
        self.prefix = ['config']

    def incepe(self, filename, canal):
        self.anuleaza()
        self.tinta = os.path.realpath(filename)
        self.canal = canal
        self.timpi = {}
        self.nou = os.path.join(os.path.dirname(self.tinta) or '.', '.hds-config-' + os.urandom(16).hex())
        return self.nou

    def lot(self, records):
        if type(records) is bytes:
            records = marshal.loads(records)
        if type(records) is not tuple or len(records) > 128:
            raise ValueError('Invalid settings batch')
        for record in records:
            op = record[0]
            if op == 'sus':
                self.prefix.pop()
            elif op == 'jos':
                self.prefix.append(record[1])
            elif op == 'v':
                self.parts.extend(('.'.join(self.prefix), '.', record[1], '=', record[2], '\n'))
            else:
                raise ValueError('Invalid settings record')

    def pregateste(self):
        if self.prefix != ['config']:
            raise ValueError('Incomplete settings snapshot')
        stamp = (time.perf_counter(), time.process_time())
        text = ''.join(self.parts)
        self.parts = []
        self.timpi['format_join'] = (time.perf_counter()-stamp[0], time.process_time()-stamp[1])
        stamp = (time.perf_counter(), time.process_time())
        try:
            with open(self.tinta, 'rb') as f:
                old = f.read()
        except FileNotFoundError:
            old = b''
        self.timpi['citire'] = (time.perf_counter()-stamp[0], time.process_time()-stamp[1])
        stamp = (time.perf_counter(), time.process_time())
        if self.canal:
            text = _canal(text, old.decode('utf-8', 'surrogateescape'))
        data = _octeti(text)
        self.data = data
        self.timpi['format_canal_encode'] = (time.perf_counter()-stamp[0], time.process_time()-stamp[1])
        stamp = (time.perf_counter(), time.process_time())
        # Comparatia foloseste discul curent, inclusiv restaurari externe.
        if os.path.exists(self.tinta) and old == data:
            self.nou = None
            self.timpi['scriere_fsync'] = (0., 0.)
            return
        try:
            st = os.stat(self.tinta)
        except FileNotFoundError:
            st = None
        fd = os.open(self.nou, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            if st is not None:
                os.chmod(self.nou, st.st_mode & 0o7777)
                if hasattr(os, 'chown'):
                    try:
                        os.chown(self.nou, st.st_uid, st.st_gid)
                    except OSError:
                        pass
            f.flush()
            os.fsync(f.fileno())
        self.timpi['scriere_fsync'] = (time.perf_counter()-stamp[0], time.process_time()-stamp[1])

    def publica(self):
        stamp = (time.perf_counter(), time.process_time())
        schimbat = self.nou is not None
        if schimbat:
            os.replace(self.nou, self.tinta)
            self.nou = None
        st = os.stat(self.tinta)
        semn = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
        digest = hashlib.sha256(self.data).digest()
        if os.name == 'posix' and (schimbat or self.confirmat != (semn, digest)):
            fd = os.open(os.path.dirname(self.tinta) or '.', os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        with open(self.tinta, 'rb') as f:
            if f.read() != self.data:
                raise OSError('Settings verification failed')
        self.confirmat = (semn, digest)
        self.timpi['publicare_verificare'] = (time.perf_counter()-stamp[0], time.process_time()-stamp[1])
        return {'semn': semn, 'sha256': digest, 'timpi': self.timpi, 'pid': os.getpid(),
                'nice': os.getpriority(os.PRIO_PROCESS, 0) if hasattr(os, 'getpriority') else None}


def _copil(port, token):
    if hasattr(os, 'nice'):
        os.nice(19)
    sock = socket.create_connection(('127.0.0.1', port), 5)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.settimeout(None)
    state = Pregatire()
    try:
        _trimite(sock, token)
        while True:
            cmd = _primeste(sock)
            try:
                op = cmd[0]
                stamp = (time.perf_counter(), time.process_time())
                if op == 'incepe':
                    result = state.incepe(*cmd[1:])
                elif op == 'lot':
                    state.lot(cmd[1]); result = None
                    wall, cpu = state.timpi.get('loturi_format', (0., 0.))
                    state.timpi['loturi_format'] = (wall+time.perf_counter()-stamp[0], cpu+time.process_time()-stamp[1])
                elif op == 'pregateste':
                    state.pregateste(); result = None
                elif op == 'publica':
                    result = state.publica()
                elif op == 'anuleaza':
                    state.anuleaza(); result = None
                else:
                    raise ValueError('Invalid settings command')
                _trimite(sock, (True, result))
            except Exception as e:
                state.anuleaza()
                _trimite(sock, (False, type(e).__name__))
    except (OSError, EOFError):
        pass
    finally:
        state.anuleaza()
        sock.close()


class ProcesConfig:
    """RPC numai de pe scriitor. Nicio asteptare IPC pe interfata."""
    def __init__(self, timeout=30):
        self.timeout = timeout
        self.proc = self.sock = None
        self.temporar = None
        self.deadline = None
        self.lock = threading.Lock()
        atexit.register(self.inchide)

    def inchide(self):
        if self.sock is not None:
            self.sock.close(); self.sock = None
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill(); self.proc.wait(timeout=2)
            self.proc = None
        if self.temporar is not None:
            try:
                os.unlink(self.temporar)
            except FileNotFoundError:
                pass
            self.temporar = None

    def _porneste(self):
        self.inchide()
        token = os.urandom(32)
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0)); listener.listen(1)
            listener.settimeout(self.timeout)
            python = sys.executable if 'python' in os.path.basename(sys.executable).lower() else shutil.which('python3')
            if not python:
                raise OSError('Python interpreter missing')
            flags = getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            self.proc = subprocess.Popen([python, '-u', os.path.abspath(__file__), '--copil',
                str(listener.getsockname()[1]), token.hex()], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags)
            remaining = self.deadline - time.monotonic() if self.deadline is not None else self.timeout
            if remaining <= 0:
                raise TimeoutError('Settings process startup deadline')
            listener.settimeout(remaining)
            self.sock, _ = listener.accept()
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.sock.settimeout(self.timeout)
            if not hmac.compare_digest(_primeste(self.sock, self.deadline), token):
                raise OSError('Settings process authentication failed')

    def _rpc(self, *cmd):
        remaining = self.deadline - time.monotonic() if self.deadline is not None else self.timeout
        if remaining <= 0:
            raise TimeoutError('Settings process deadline')
        self.sock.settimeout(remaining)
        _trimite(self.sock, cmd)
        ok, result = _primeste(self.sock, self.deadline)
        if not ok:
            raise OSError('Settings process: ' + result)
        return result

    def scrie(self, filename, batches, canal, valida):
        with self.lock:
            try:
                self.deadline = time.monotonic() + self.timeout
                if self.proc is None or self.proc.poll() is not None:
                    self._porneste()
                self.temporar = self._rpc('incepe', filename, canal)
                for batch in batches:
                    if not valida():
                        self._rpc('anuleaza'); return None
                    self._rpc('lot', batch)
                self._rpc('pregateste')
                if not valida():
                    self._rpc('anuleaza'); return None
                result = self._rpc('publica')
                self.temporar = None
                return result
            except Exception:
                self.inchide()
                raise
            finally:
                if self.proc is not None:
                    try:
                        from Tools.HdsRam import repaus
                    except ImportError:
                        # Standalone settings writers have no GUI monitor.
                        pass
                    else:
                        repaus(self.inchide, self.lock)


_proces = None
_procesLock = threading.Lock()

def proces():
    global _proces
    with _procesLock:
        if _proces is None:
            _proces = ProcesConfig()
        return _proces


if __name__ == '__main__':
    _copil(int(sys.argv[2]), bytes.fromhex(sys.argv[3]))
