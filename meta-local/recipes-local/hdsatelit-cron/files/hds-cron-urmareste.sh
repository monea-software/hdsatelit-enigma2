#!/bin/sh
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Observa continutul, nu executa si nu rescrie tabelul. Protocol BusyBox: cron.update.
exec python3 - "$0" "$@" <<'PY'
import fcntl
import ctypes
import hashlib
import os
import signal
import select
import sys
import time

script, actiune, dosar, stare, *rest = sys.argv[1:]
os.makedirs(stare, mode=0o700, exist_ok=True)
pidfile = os.path.join(stare, 'pid')

# Acelasi ciclu de viata pentru daemon si urmaritor, inclusiv apeluri concurente
# de la pluginuri. Init-ul reintrat pastreaza logica A7 si nu mai ia acest lacat.
if actiune == 'init':
    import subprocess
    with open(os.path.join(stare, 'init'), 'a') as lacat:
        fcntl.flock(lacat, fcntl.LOCK_EX)
        mediu = dict(os.environ, HDS_CROND_SUB_ZAVOR=stare)
        sys.exit(subprocess.call(['/bin/sh'] + rest, env=mediu))


def proprietar():
    try:
        with open(pidfile) as f:
            pid = int(f.read())
        with open('/proc/%d/cmdline' % pid, 'rb') as f:
            args = f.read().split(b'\0')
        return pid if os.fsencode(script) in args and os.fsencode(stare) in args else None
    except (OSError, ValueError):
        return None


def semnatura():
    try:
        with open(os.path.join(dosar, 'root'), 'rb') as f:
            return hashlib.sha256(f.read()).digest()
    except FileNotFoundError:
        return b'lipseste'


def urmareste():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
    vechi = None
    # inotify exista din Linux 2.6.13. Daca lipseste, ramane verificarea la 1 s.
    libc = ctypes.CDLL(None, use_errno=True)
    evenimente = -1
    urmarit = None
    watch = -1
    try:
        evenimente = libc.inotify_init()
        if evenimente >= 0:
            os.set_blocking(evenimente, False)
            os.set_inheritable(evenimente, False)
    except AttributeError:
        pass
    while True:
        try:
            if evenimente >= 0:
                s = os.stat(dosar)
                identitate = (s.st_dev, s.st_ino)
                if identitate != urmarit:
                    # CLOSE_WRITE, MOVED_TO, CREATE, DELETE, ATTRIB, DELETE_SELF,
                    # MOVE_SELF. Observam dosarul pentru inlocuirea atomica a root.
                    if watch >= 0:
                        libc.inotify_rm_watch(evenimente, watch)
                    watch = libc.inotify_add_watch(evenimente, os.fsencode(dosar), 0xFCC)
                    if watch >= 0:
                        urmarit = identitate
            nou = semnatura()
            if nou != vechi:
                # O_APPEND pastreaza notificarile altor utilizatori. Nu folosim rename:
                # crond deschide si sterge acest fisier la fiecare trezire.
                fd = os.open(os.path.join(dosar, 'cron.update'),
                             os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
                try:
                    os.write(fd, b'root\n')
                    # Daca crond l-a sters intre open si write, notificarea poate
                    # ajunge intr-un inode abandonat. Reincearca la urmatoarea secunda.
                    if os.fstat(fd).st_nlink:
                        vechi = nou
                finally:
                    os.close(fd)
        except OSError:
            # Dosarul poate fi recreat; reincearca fara sa memoreze o notificare esuata.
            pass
        if evenimente >= 0:
            if select.select([evenimente], [], [], 1)[0]:
                os.read(evenimente, 65536)
        else:
            time.sleep(1)


# Lacat persistent, niciodata sters: flock serializeaza inclusiv porniri concurente.
with open(os.path.join(stare, 'control'), 'a') as control:
    fcntl.flock(control, fcntl.LOCK_EX)
    pid = proprietar()
    if actiune == 'stop':
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            for _ in range(40):
                if proprietar() != pid:
                    break
                time.sleep(0.1)
            if proprietar() == pid:
                sys.exit(1)
        try:
            os.unlink(pidfile)
        except FileNotFoundError:
            pass
    elif actiune == 'start':
        if not pid:
            copil = os.fork()
            if copil:
                with open(pidfile, 'w') as f:
                    f.write(str(copil))
            else:
                # Inchide copia lacatului fara LOCK_UN (descriere comuna dupa fork).
                control.close()
                os.setsid()
                with open(os.devnull, 'r+b', buffering=0) as gol:
                    for fd in (0, 1, 2):
                        os.dup2(gol.fileno(), fd)
                urmareste()
                os._exit(0)
    else:
        sys.exit(2)
PY
