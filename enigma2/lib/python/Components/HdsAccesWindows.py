# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Native Windows modules use the same selector and TV/web operation.

The choice is an atomic file, without privileges for symbolic
links. Own processes are recognized by the executable and Windows
creation time. User lines or keys are not read to discover processes.
"""
import contextlib
import ctypes
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

try:
    _
except NameError:
    def _(text):
        return text

MODULE = ('oscam', 'oscam-emu', 'oscam-retuned', 'oscam-smod', 'ncam')
FISIER_ALEGERE = '/etc/init.d/.hds-windows-alegere.json'
DOSAR_STARE = '/run/hds-acces-windows'
_SUPERVISORI = {}

# FWL1312A (13.12.2026): Windows intreaba „Permiti accesul?” cand un program ASCULTA pe o placa de retea. Emulatoarele
# construite pentru Windows (unelte/win/acces_windows_compat.h) leaga orice ascultare „pe toate adresele” de 127.0.0.1
# cat timp „Acces din retea la program” (Setari > Retea, config.usage.hds_acces_retea_pc) e Nu; cu Da, lansatorul da
# HDS_ACCES_RETEA=1, mostenit de supraveghetor si de emulator, iar reguli-firewall.cmd pune si regulile emulatoarelor.
# Configurarile omului nu se rescriu.


def pregateste_configurarea(root, name):
    """Dosarul configurarii si fisierele de pornire, numai cand lipsesc (conturile existente raman neatinse)."""
    root = Path(root)
    confname = 'oscam' if name == 'oscam-retuned' else name
    directory = root / 'etc/tuxbox/config' / confname
    directory.mkdir(parents=True, exist_ok=True)
    prefix = 'ncam' if name == 'ncam' else 'oscam'
    # Starter files are created only when absent. Existing accounts stay intact.
    defaults = {
        prefix + '.conf': '[global]\nlogfile = stdout\n\n[dvbapi]\nenabled = 1\nboxtype = pc-nodmx\npmt_mode = 6\nextended_cw_api = 1\nuser = hds-local\n\n[webif]\nhttpport = 8888\nhttpallowed = 127.0.0.1,192.168.0.0-192.168.255.255,10.0.0.0-10.255.255.255,172.16.0.0-172.31.255.255\n',
        prefix + '.user': '[account]\nuser = hds-local\ngroup = 1\nau = 1\n',
        prefix + '.server': '# Adaugă cititorul tău din interfața modulului.\n',
        prefix + '.dvbapi': '# Prioritățile tale pentru acces.\n',
    }
    for filename, text in defaults.items():
        try:
            with (directory / filename).open('x', encoding='utf-8') as stream:
                stream.write(text)
        except FileExistsError:
            pass
    return directory


def _python():
    # In embedded Enigma2, sys.executable is enigma2.exe. Launching it as a
    # script interpreter would recursively start another complete interface.
    if Path(sys.executable).name.lower() in ('python.exe', 'pythonw.exe'):
        return sys.executable
    for variable in ('HDS_DLL_DIR', 'PYTHONHOME'):
        directory = os.environ.get(variable)
        if directory and (Path(directory) / 'python.exe').is_file():
            return str(Path(directory) / 'python.exe')
    raise FileNotFoundError('python.exe')


def _atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.hds-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _kernel():
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.argtypes = (W.DWORD, W.BOOL, W.DWORD)
    k.OpenProcess.restype = W.HANDLE
    k.CloseHandle.argtypes = (W.HANDLE,)
    k.QueryFullProcessImageNameW.argtypes = (W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD))
    k.GetProcessTimes.argtypes = (W.HANDLE,) + (ctypes.POINTER(W.FILETIME),) * 4
    k.WaitForSingleObject.argtypes = (W.HANDLE, W.DWORD)
    k.TerminateProcess.argtypes = (W.HANDLE, W.UINT)
    return k


def _identity(k, handle):
    text, size = ctypes.create_unicode_buffer(32768), W.DWORD(32768)
    if not k.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size)):
        return None
    times = [W.FILETIME() for _ in range(4)]
    if not k.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
        return None
    return {'exe': os.path.normcase(os.path.realpath(text.value)),
            'creat': (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime}


def identitate(pid):
    k = _kernel()
    handle = k.OpenProcess(0x1000 | 0x100000, False, int(pid))
    if not handle:
        return None
    try:
        return _identity(k, handle) if k.WaitForSingleObject(handle, 0) == 258 else None
    finally:
        k.CloseHandle(handle)


def _record(root, name):
    return Path(root) / DOSAR_STARE.lstrip('/') / (name + '.json')


def _unlink(path):
    for attempt in range(50):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            if attempt == 49:
                raise
            time.sleep(0.02)


def active(root):
    result = {}
    for name in MODULE:
        record = _read(_record(root, name))
        pid = record.get('pid')
        if isinstance(pid, int) and identitate(pid) == record.get('identitate'):
            result[pid] = name
    return result


@contextlib.contextmanager
def _mutex(root):
    k = _kernel()
    k.CreateMutexW.argtypes = (ctypes.c_void_p, W.BOOL, W.LPCWSTR)
    k.CreateMutexW.restype = W.HANDLE
    k.ReleaseMutex.argtypes = (W.HANDLE,)
    key = hashlib.sha256(os.path.normcase(os.path.realpath(root)).encode()).hexdigest()
    handle = k.CreateMutexW(None, False, 'Local\\HdsAcces-' + key)
    if not handle:
        raise OSError(ctypes.get_last_error(), 'CreateMutexW')
    acquired = False
    try:
        acquired = k.WaitForSingleObject(handle, 30000) in (0, 0x80)
        if not acquired:
            raise TimeoutError(_('Modulul de acces este ocupat.'))
        yield
    finally:
        if acquired:
            k.ReleaseMutex(handle)
        k.CloseHandle(handle)


def opreste(root, name):
    record = _read(_record(root, name))
    pid = record.get('pid')
    if not isinstance(pid, int):
        return
    k = _kernel()
    handle = k.OpenProcess(0x1000 | 0x100000 | 1, False, pid)
    if handle:
        try:
            # Compare and signal using the same handle, even if a PID is reused.
            if _identity(k, handle) == record.get('identitate'):
                if not k.TerminateProcess(handle, 0):
                    raise OSError(ctypes.get_last_error(), 'TerminateProcess')
                if k.WaitForSingleObject(handle, 5000) == 258:
                    raise TimeoutError(_('Modulul de acces nu s-a oprit.'))
        finally:
            k.CloseHandle(handle)
    # Wait until the job owner has closed the child's log handles as well.
    supervisor = record.get('supervisor')
    if isinstance(supervisor, int):
        owner = k.OpenProcess(0x100000, False, supervisor)
        if owner:
            try:
                k.WaitForSingleObject(owner, 5000)
            finally:
                k.CloseHandle(owner)
    _unlink(_record(root, name))
    process = _SUPERVISORI.pop((str(Path(root).resolve()), name), None)
    if process is not None:
        process.wait(timeout=5)


def _job_limits():
    class Basic(ctypes.Structure):
        _fields_ = [('process_time', ctypes.c_int64), ('job_time', ctypes.c_int64),
            ('flags', W.DWORD), ('min_working_set', ctypes.c_size_t),
            ('max_working_set', ctypes.c_size_t), ('active_processes', W.DWORD),
            ('affinity', ctypes.c_size_t), ('priority', W.DWORD), ('scheduling', W.DWORD)]
    class IO(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in ('read_ops', 'write_ops',
            'other_ops', 'read_bytes', 'write_bytes', 'other_bytes')]
    class Limits(ctypes.Structure):
        _fields_ = [('basic', Basic), ('io', IO), ('process_memory', ctypes.c_size_t),
            ('job_memory', ctypes.c_size_t), ('peak_process', ctypes.c_size_t),
            ('peak_job', ctypes.c_size_t)]
    return Limits


def _flags_supervisor():
    # Only the CAM starter job opts into breakaway. Other console jobs retain
    # their existing cleanup contract. The daemon gets its own child job below.
    k = _kernel()
    k.QueryInformationJobObject.argtypes = (W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.c_void_p)
    limits = _job_limits()()
    allowed = k.QueryInformationJobObject(None, 9, ctypes.byref(limits), ctypes.sizeof(limits), None)
    return subprocess.CREATE_NO_WINDOW | (subprocess.CREATE_BREAKAWAY_FROM_JOB
        if allowed and limits.basic.flags & 0x800 else 0)


def _job():
    """The supervisor enters the job first; children inherit the atomic limit at creation."""
    k = _kernel()
    k.CreateJobObjectW.argtypes = (ctypes.c_void_p, W.LPCWSTR)
    k.CreateJobObjectW.restype = W.HANDLE
    k.SetInformationJobObject.argtypes = (W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD)
    k.AssignProcessToJobObject.argtypes = (W.HANDLE, W.HANDLE)
    k.GetCurrentProcess.restype = W.HANDLE
    handle = k.CreateJobObjectW(None, None)
    limits = _job_limits()()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not handle:
        raise OSError(ctypes.get_last_error(), 'CreateJobObjectW')
    if not k.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)) or \
            not k.AssignProcessToJobObject(handle, k.GetCurrentProcess()):
        error = ctypes.get_last_error()
        k.CloseHandle(handle)
        raise OSError(error, 'AssignProcessToJobObject')
    return handle


def supravegheaza(root, name):
    """A Windows job stops the child also at SIGKILL/supervisor termination."""
    root = Path(root)
    job = _job()
    process = None
    try:
        binary = root / 'usr/bin/hds-cam' / name / (name + '.exe')
        confname = 'oscam' if name == 'oscam-retuned' else name
        directory = root / 'etc/tuxbox/config' / confname
        environment = dict(os.environ)
        environment['PATH'] = os.pathsep.join((str(binary.parent),
            str(root / 'usr/bin/hds-cam/runtime'), environment.get('PATH', '')))
        logdir = root / 'var/log/hds-acces'
        logdir.mkdir(parents=True, exist_ok=True)
        with (logdir / (name + '.log')).open('ab') as log:
            process = subprocess.Popen([str(binary), '-c', directory.as_posix()],
                cwd=str(root), env=environment, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW)
        time.sleep(0.25)
        identity = identitate(process.pid)
        if not identity:
            raise RuntimeError(_('Modulul de acces s-a oprit la pornire.'))
        _atomic(_record(root, name), {'pid': process.pid, 'identitate': identity,
                                    'supervisor': os.getpid()})
        return process.wait()
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
        # A stale record is harmless: active() verifies the process identity.
        # Only the serialized stop/start caller replaces or removes it.
        _kernel().CloseHandle(job)


def executa(root, name, action):
    if name not in MODULE or action not in ('start', 'stop', 'restart'):
        raise ValueError(_('Modul sau acțiune necunoscută.'))
    root = Path(root).resolve()
    binary = root / 'usr/bin/hds-cam' / name / (name + '.exe')
    if action != 'stop' and not binary.is_file():
        raise FileNotFoundError(str(binary))
    with _mutex(root):
        if action in ('stop', 'restart'):
            opreste(root, name)
        if action == 'stop':
            return 0
        if name in active(root).values():
            return 0
        for other in MODULE:
            if other != name:
                opreste(root, other)
        pregateste_configurarea(root, name)
        supervisor = subprocess.Popen([_python(), str(Path(__file__).resolve()),
            '--supervise', str(root), name], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=_flags_supervisor())
        _SUPERVISORI[(str(root), name)] = supervisor
        for _ in range(100):
            record = _read(_record(root, name))
            if record.get('supervisor') == supervisor.pid and record.get('pid') in active(root):
                return 0
            if supervisor.poll() is not None:
                break
            time.sleep(0.1)
        if supervisor.poll() is None:
            supervisor.terminate()
            supervisor.wait(timeout=5)
        _SUPERVISORI.pop((str(root), name), None)
        raise RuntimeError(_('Modulul de acces s-a oprit la pornire.'))


class SistemWindows:
    """Mixin for SistemAcces; same reads consumed by the existing selector."""
    def acces_nativ(self):
        return Path(self.cale('/usr/share/hdsatelit/acces-windows')).is_file()

    def legatura(self, path):
        if not self.acces_nativ():
            return super().legatura(path)
        if path == '/etc/init.d/softcam':
            name = _read(self.cale(FISIER_ALEGERE)).get('softcam', 'softcam.None')
            if name in ['softcam.' + n for n in MODULE] + ['softcam.None']:
                return name
        match = re.fullmatch(r'/proc/(\d+)/exe', path)
        if match:
            name = active(self.cale('/')).get(int(match[1]))
            if name:
                return '/usr/bin/hds-cam/%s/%s.exe' % (name, name)
            raise FileNotFoundError(path)
        return super().legatura(path)

    def listeaza(self, path):
        if self.acces_nativ() and path == '/proc':
            return [str(pid) for pid in active(self.cale('/'))]
        return super().listeaza(path)

    def citeste(self, path, *args):
        match = re.fullmatch(r'/proc/(\d+)/(comm|stat|cmdline)', path) if self.acces_nativ() else None
        if match:
            name = active(self.cale('/')).get(int(match[1]))
            if name:
                if match[2] == 'comm':
                    return name
                if match[2] == 'stat':
                    return '%s (%s) S 0' % (match[1], name)
                confname = 'oscam' if name == 'oscam-retuned' else name
                return '/usr/bin/hds-cam/%s/%s.exe\0-c\0/etc/tuxbox/config/%s\0' % (name, name, confname)
            raise FileNotFoundError(path)
        return super().citeste(path, *args)

    def e_legatura(self, path):
        return (self.acces_nativ() and path == '/etc/init.d/softcam') or super().e_legatura(path)

    def _pune_legatura(self, path, target):
        if self.acces_nativ() and path == '/etc/init.d/softcam':
            if target not in ['softcam.' + n for n in MODULE] + ['softcam.None']:
                raise ValueError(target)
            _atomic(self.cale(FISIER_ALEGERE), {'softcam': target})
            return
        return super()._pune_legatura(path, target)


def argv(sistem, sufix, action):
    python = _python()
    if sufix == 'None':
        return (python, python, '-c', 'raise SystemExit(0)')
    if sufix not in MODULE:
        return None
    return (python, python, str(Path(__file__).resolve()),
            sistem.cale('/'), sufix, action)


if __name__ == '__main__':
    try:
        if len(sys.argv) == 4 and sys.argv[1] == '--supervise' and sys.argv[3] in MODULE:
            raise SystemExit(supravegheaza(sys.argv[2], sys.argv[3]))
        raise SystemExit(executa(*sys.argv[1:]))
    except Exception as error:
        # No module output or configuration content is returned to the UI.
        print(type(error).__name__ + ': ' + str(error))
        raise SystemExit(1)
