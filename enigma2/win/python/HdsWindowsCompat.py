# HD Satelit Windows: functii POSIX care lipsesc din Python pe Windows (scris de noi)
import os, sys, types, shutil, collections
if sys.platform == "win32" and os.environ.get("HDS_STIVA"):
    # WIN1112H: diagnostic: la fiecare N secunde (HDS_STIVA=N) stiva TUTUROR firelor Python in radacina\home\root\logs\stiva.log (faulthandler merge dintr-un fir C, deci si cand firul principal tine GIL-ul sau asteapta)
    try:
        import faulthandler
        _f = open(os.path.join(os.environ.get("HDS_RADACINA", "."), "home", "root", "logs", "stiva.log"), "a")
        faulthandler.dump_traceback_later(int(os.environ["HDS_STIVA"]) or 15, repeat=True, file=_f)
    except Exception:
        pass
if sys.platform == "win32":
    _SV = collections.namedtuple("statvfs_result", "f_bsize f_frsize f_blocks f_bfree f_bavail f_files f_ffree f_favail f_flag f_namemax")
    def _statvfs(p):
        u = shutil.disk_usage(p)
        b = 4096
        return _SV(b, b, u.total // b, u.free // b, u.free // b, 0, 0, 0, 0, 255)
    os.statvfs = getattr(os, "statvfs", _statvfs)
    os.major = getattr(os, "major", lambda d: (d >> 8) & 0xfff)
    os.minor = getattr(os, "minor", lambda d: (d & 0xff) | ((d >> 12) & 0xfff00))
    os.makedev = getattr(os, "makedev", lambda a, b: (a << 8) | b)
    os.getuid = getattr(os, "getuid", lambda: 0)
    os.geteuid = getattr(os, "geteuid", lambda: 0)
    os.getgid = getattr(os, "getgid", lambda: 0)
    os.getppid = getattr(os, "getppid", lambda: 0)
    os.sync = getattr(os, "sync", lambda: None)
    os.fsync = os.fsync
    os.getpgid = getattr(os, "getpgid", lambda p: 0)
    os.setsid = getattr(os, "setsid", lambda: 0)
    os.killpg = getattr(os, "killpg", lambda p, s: None)
    os.mkfifo = getattr(os, "mkfifo", lambda *a, **k: (_ for _ in ()).throw(OSError("mkfifo")))
    os.chown = getattr(os, "chown", lambda *a, **k: None)
    os.lchown = getattr(os, "lchown", lambda *a, **k: None)
    for _n in ("WNOHANG", "O_NONBLOCK", "O_SYNC", "O_DIRECTORY", "O_NOFOLLOW", "O_CLOEXEC", "O_NOCTTY"):
        if not hasattr(os, _n): setattr(os, _n, 0)
    if not hasattr(os, "uname"):
        _U = collections.namedtuple("uname_result", "sysname nodename release version machine")
        os.uname = lambda: _U("Windows", os.environ.get("COMPUTERNAME", "pc"), "10", "0", "x86_64")
    def _modul(nume, **atribute):
        if nume in sys.modules: return
        m = types.ModuleType(nume); m.__dict__.update(atribute); sys.modules[nume] = m
    def _ioctl(*a, **k):
        import errno
        raise OSError(errno.ENOTSUP, "ioctl")
    _modul("fcntl", fcntl=lambda *a, **k: 0, ioctl=_ioctl, flock=lambda *a, **k: 0, lockf=lambda *a, **k: 0,
           LOCK_EX=2, LOCK_SH=1, LOCK_UN=8, LOCK_NB=4, F_GETFL=3, F_SETFL=4, F_GETFD=1, F_SETFD=2, FD_CLOEXEC=1)
    _modul("pwd", getpwnam=lambda n: (_ for _ in ()).throw(KeyError(n)), getpwuid=lambda u: types.SimpleNamespace(pw_name="root", pw_dir="/home/root", pw_uid=0, pw_gid=0, pw_shell=""))
    _modul("grp", getgrnam=lambda n: (_ for _ in ()).throw(KeyError(n)), getgrgid=lambda g: types.SimpleNamespace(gr_name="root", gr_gid=0, gr_mem=[]))
    _modul("termios", tcgetattr=lambda *a: [], tcsetattr=lambda *a: None, TCSANOW=0, TCSADRAIN=1, TCSAFLUSH=2)
    _modul("syslog", syslog=lambda *a: None, openlog=lambda *a, **k: None, closelog=lambda: None, LOG_INFO=6, LOG_ERR=3, LOG_WARNING=4, LOG_DEBUG=7, LOG_USER=8, LOG_DAEMON=24, LOG_PID=1)
    _modul("resource", getrlimit=lambda r: (-1, -1), setrlimit=lambda *a: None, RLIMIT_NOFILE=7, RLIMIT_CORE=4, RLIMIT_AS=9, RLIM_INFINITY=-1)
    import signal as _s
    for _n, _v in (("SIGUSR1", 10), ("SIGUSR2", 12), ("SIGHUP", 1), ("SIGKILL", 9), ("SIGALRM", 14), ("SIGQUIT", 3), ("SIGPIPE", 13), ("SIGCHLD", 17)):
        if not hasattr(_s, _n): setattr(_s, _n, _v)
    if not hasattr(_s, "alarm"): _s.alarm = lambda s: 0
    # os.fork and os.register_at_fork stay missing (WIN3012A): stand-ins made the standard library believe that this system can fork, so concurrent.futures.thread fell at import
    # (a lock of Windows has no _at_fork_reinit) and everything with a ThreadPoolExecutor was dead: the search of receivers in the network, FootOnSat, the search in the settings
    # of the plugins, IPTV, dubbing
    # DLL-urile bibliotecilor (expat, ffi, ssl...) stau langa program; Python nu cauta in PATH
    if os.environ.get("HDS_DLL_DIR"):
        # GStreamer HTTPS uses GIO's TLS backend, independently of Python's SSL module.
        os.environ.setdefault("GIO_EXTRA_MODULES", os.path.abspath(os.path.join(
            os.environ["HDS_DLL_DIR"], "..", "lib", "gio", "modules")))
    for _d in (os.environ.get("HDS_DLL_DIR"), os.path.dirname(sys.executable)):
        if _d and os.path.isdir(_d):
            try: os.add_dll_directory(_d)
            except Exception: pass
    import faulthandler as _fh
    if not hasattr(_fh, "register"): _fh.register = lambda *a, **k: None
    if not hasattr(_fh, "unregister"): _fh.unregister = lambda *a, **k: None
    import ctypes as _ct
    _CDLL = _ct.CDLL
    class _CDLLCompat(_CDLL):
        # CDLL(None) = „simbolurile procesului”: pe Windows ucrtbase (libc) sau kernel32
        def __init__(self, name=None, *a, **k):
            if name is None: name = "ucrtbase.dll"
            super().__init__(name, *a, **k)
    _ct.CDLL = _CDLLCompat
    import builtins as _b
    _open = _b.open
    _CPU = "processor\t: 0\nmodel name\t: %s\n" % os.environ.get("PROCESSOR_IDENTIFIER", "x86_64")
    import io as _io
    _MAC = []
    def _mac_windows():
        if not _MAC:
            import subprocess, re
            m = ""
            try:
                o = subprocess.run(["getmac", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=20, creationflags=0x08000000).stdout
                for l in o.splitlines():
                    g = re.match(r'^"([0-9A-Fa-f]{2}(?:-[0-9A-Fa-f]{2}){5})","\\Device\\Tcpip', l)
                    if g:
                        m = g.group(1).replace("-", ":").lower()
                        break
            except Exception:
                pass
            _MAC.append(m)
        return _MAC[0]
    def _open_proc(f, *a, **k):
        if isinstance(f, (str, os.PathLike)) and os.fspath(f).replace("\\", "/") == "/proc/meminfo":
            # Citire noua la fiecare cerere; un fisier de proba din radacina nu inlocuieste RAM-ul PC-ului.
            from Components.HdsResursePC import memorieKb
            t = "".join("%s: %d kB\n" % (n, v) for n, v in memorieKb().items())
            return _io.BytesIO(t.encode()) if "b" in (a[0] if a else k.get("mode", "")) else _io.StringIO(t)
        if isinstance(f, str) and f.replace("\\", "/") == "/proc/cpuinfo" and not os.path.exists(f):
            return _io.BytesIO(_CPU.encode()) if "b" in (a[0] if a else k.get("mode", "")) else _io.StringIO(_CPU)  # WIN1112E: si in mod binar (HdsBetaTester citea /proc/cpuinfo cu "rb")
        if isinstance(f, str) and f.replace("\\", "/") == "/sys/class/net/eth0/address" and not os.path.exists(f):
            # WIN1112D: adresa MAC a primei placi de retea reale (getmac): identitatea programului in asistenta si la beta testeri
            t = _mac_windows() + "\n"
            return _io.BytesIO(t.encode()) if "b" in (a[0] if a else k.get("mode", "")) else _io.StringIO(t)
        return _open(f, *a, **k)
    _b.open = _open_proc
    import select as _sel
    for _n, _v in (("POLLIN", 0x300), ("POLLPRI", 0x400), ("POLLOUT", 0x10), ("POLLERR", 1), ("POLLHUP", 2), ("POLLNVAL", 4)):  # WIN1112D: valorile din winsock2.h, ca in C++ (hds_poll)
        if not hasattr(_sel, _n): setattr(_sel, _n, _v)
    import signal as _sg
    import threading as _th
    _signal0 = _sg.signal
    _usr_gestionari = {}
    _usr_pornit = []
    def _usr_nume(nr, pid=None):
        return "Local\\HDSatelit-USR%d-%d" % (1 if nr == 10 else 2, os.getpid() if pid is None else pid)
    def _usr_bucla():
        # SIGUSR1/SIGUSR2 nu exista pe Windows: cine vrea sa le trimita (kill() din C++, os.kill din Python) seteaza un eveniment cu nume;
        # aici un fir le asteapta si cheama gestionarul pe firul principal (reactorul twisted), ca pe Linux
        import ctypes
        k = ctypes.windll.kernel32
        k.CreateEventW.restype = ctypes.c_void_p
        k.WaitForMultipleObjects.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), ctypes.c_int, ctypes.c_uint]
        ev = [k.CreateEventW(None, 0, 0, _usr_nume(10)), k.CreateEventW(None, 0, 0, _usr_nume(12))]
        arr = (ctypes.c_void_p * 2)(*ev)
        while True:
            r = k.WaitForMultipleObjects(2, arr, 0, 0xFFFFFFFF)
            if r not in (0, 1):
                break
            nr = 10 if r == 0 else 12
            g = _usr_gestionari.get(nr)
            if callable(g):
                try:
                    from twisted.internet import reactor
                    reactor.callFromThread(g, nr, None)
                except Exception:
                    try: g(nr, None)
                    except Exception: pass
    def _signal(num, handler):
        if num in (10, 12):
            _usr_gestionari[num] = handler
            if not _usr_pornit:
                _usr_pornit.append(1)
                _th.Thread(target=_usr_bucla, name="hds-usr", daemon=True).start()
            return None
        try:
            return _signal0(num, handler)
        except (ValueError, OSError):
            return None
    _sg.signal = _signal
    _kill0 = os.kill
    def _kill(pid, sig):
        if sig in (10, 12):
            import ctypes
            k = ctypes.windll.kernel32
            k.OpenEventW.restype = ctypes.c_void_p
            h = k.OpenEventW(0x0002, 0, _usr_nume(sig, pid))
            if not h:
                raise ProcessLookupError(pid)
            k.SetEvent(ctypes.c_void_p(h)); k.CloseHandle(ctypes.c_void_p(h))
            return
        return _kill0(pid, sig)
    os.kill = _kill
    # WIN1112G: fara cererea Windows Firewall la prima pornire: orice socket care ar asculta pe toate adaptoarele (adresa goala, 0.0.0.0, ::) cu port hotarat
    # asculta numai pe bucla locala, cat timp accesul din retea nu e pornit din Setari (lansatorul pune HDS_ACCES_RETEA=1 atunci). Cele cu portul 0 (clienti) raman neschimbate.
    if os.environ.get("HDS_ACCES_RETEA") == "0":
        import socket as _sk
        _bind0 = _sk.socket.bind
        def _bind(self, address, *a):
            try:
                if isinstance(address, tuple) and len(address) >= 2 and address[0] in ("", "0.0.0.0", "::") and address[1]:
                    gazda = "::1" if (self.family == _sk.AF_INET6) else "127.0.0.1"
                    address = (gazda,) + tuple(address[1:])
            except Exception:
                pass
            return _bind0(self, address, *a)
        _sk.socket.bind = _bind
