#!/usr/bin/python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Serialize complete init transitions without changing module configuration."""
import fcntl
import os
import signal
import subprocess
import sys
import time


def run(pidfile, script, action):
    fd = os.open(pidfile + ".hds-transition", os.O_CREAT | os.O_RDWR, 0o600)
    inherited = 9
    duplicated = False
    try:
        until = time.monotonic() + 25
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= until:
                    return 1
                time.sleep(0.05)
        os.dup2(fd, inherited, inheritable=True)
        duplicated = True
        env = dict(os.environ, HDS_CAM_TRANSITION=pidfile)
        child = None
        pending = []

        def forward(signum, frame):
            if child is None:
                pending.append(signum)
                return
            try:
                child.send_signal(signum)
            except ProcessLookupError:
                pass

        signal.signal(signal.SIGTERM, forward)
        signal.signal(signal.SIGINT, forward)
        child = subprocess.Popen(["/bin/sh", script, action], env=env, pass_fds=(inherited,))
        for signum in pending:
            forward(signum, None)
        code = child.wait()
        return code if code >= 0 else 128 - code
    finally:
        if duplicated and fd != inherited:
            os.close(inherited)
        os.close(fd)


if __name__ == "__main__":
    try:
        sys.exit(run(*sys.argv[1:]))
    except (OSError, ValueError, TypeError):
        sys.exit(1)
