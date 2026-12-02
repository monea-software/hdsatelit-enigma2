#!/usr/bin/python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Ora din internet inainte de interfata; fara asteptare pe calea pornirii."""
import atexit
import fcntl
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/usr/lib/enigma2/python")
from Components import HdsCeas as C


def setari(cale="/etc/enigma2/settings"):
    valori = {}
    try:
        with open(cale) as f:
            for rand in f:
                k, sep, v = rand.strip().partition("=")
                if sep and k in ("config.hds_time.sync_mode", "config.hds_time.ntp_server"):
                    valori[k] = v
    except OSError:
        pass
    mod = valori.get("config.hds_time.sync_mode", "auto")
    server = valori.get("config.hds_time.ntp_server", C.SERVER_IMPLICIT)
    return mod, server if C.serverValid(server) else C.SERVER_IMPLICIT


def incearca(server, ruleaza=subprocess.run, citeste=C.citesteDataHttps, mono=time.monotonic, pune=C.puneCeas):
    argv = C.comandaNtp(server)
    if argv:
        try:
            # execute() din GUI cere argv0 separat; subprocess are argv0 deja.
            r = ruleaza([argv[0]] + list(argv[2:]), timeout=4, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode == 0:
                return "ntp"
        except (OSError, subprocess.TimeoutExpired):
            pass
    r = citeste(timp=4)
    if r.get("ok"):
        pune(r["ora_server"] + max(0, mono() - r["mono"]))
        return "https"
    return None


def stergePid():
    try:
        with open("/run/hds-ceas-pornire.pid") as f:
            if f.read().strip() != str(os.getpid()):
                return
        os.unlink("/run/hds-ceas-pornire.pid")
    except OSError:
        pass


def main():
    # Un singur proces chiar daca init este chemat din nou.
    with open("/run/hds-ceas-pornire.lock", "w") as zavor:
        try:
            fcntl.flock(zavor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        with open("/run/hds-ceas-pornire.pid", "w") as f:
            f.write(str(os.getpid()) + "\n")
        atexit.register(stergePid)
        mod, server = setari()
        if mod not in ("auto", "ntp", "manual"):
            return 0
        limita = time.monotonic() + 60
        servers = tuple(dict.fromkeys((server,) + C.SERVERE_REZERVA))
        n = 0
        while time.monotonic() < limita:
            try:
                sursa = incearca(servers[n % len(servers)])
                if sursa:
                    C.salveazaOraSigura()
                    with open("/proc/sys/kernel/random/boot_id") as f:
                        boot = f.read().strip()
                    rezultat = dict(boot=boot, mono=time.monotonic(), ora=time.time(), sursa=sursa)
                    with open("/run/hds-ceas-pornire.json.nou", "w") as f:
                        json.dump(rezultat, f)
                    os.replace("/run/hds-ceas-pornire.json.nou", "/run/hds-ceas-pornire.json")
                    print("[HdsCeasPornire] ora sincronizata prin %s, uptime %.2f s" % (sursa, C.citesteUptime()), flush=True)
                    return 0
            except (OSError, ValueError) as e:
                print("[HdsCeasPornire] %s" % e, flush=True)
            n += 1
            time.sleep(2)
        print("[HdsCeasPornire] internet indisponibil; ora salvata si sincronizarea din transponder raman active", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
