# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Skip the Wireguard 16.3 dependency window when support is present.

The adapter leaves plugin files intact and does not test VPN connectivity.
"""
import gzip
import importlib.util
import os
import shutil
from os import fsdecode


def _suportNucleu():
    if os.path.isdir("/sys/module/wireguard"):
        return True
    dosar = "/lib/modules/%s" % os.uname().release
    # Match ASCII markers without decoding unrelated vendor paths or comments.
    try:
        with open(dosar + "/modules.builtin", "rb") as f:
            if any(os.path.basename(line.strip()) == b"wireguard.ko" for line in f):
                return True
    except OSError:
        pass
    try:
        with gzip.open("/proc/config.gz", "rb") as f:
            if any(line.strip() == b"CONFIG_WIREGUARD=y" for line in f):
                return True
    except (OSError, EOFError):
        pass
    # Decode only matching paths, using the running system's filesystem encoding.
    try:
        with open(dosar + "/modules.dep", "rb") as f:
            for line in f:
                cale = line.partition(b":")[0].strip()
                if os.path.basename(cale) in (b"wireguard.ko", b"wireguard.ko.gz",
                        b"wireguard.ko.xz", b"wireguard.ko.zst") and os.path.isfile(os.path.join(dosar, fsdecode(cale))):
                    return True
    except (OSError, UnicodeError):
        pass
    return False


def pregatit():
    for program in ("wg", "wg-quick", "ip", "bash", "resolvconf", "aplay"):
        if shutil.which(program) is None:
            return False
    for modul in ("requests", "PIL"):
        if importlib.util.find_spec(modul) is None:
            return False
    return _suportNucleu()


def adapteaza(modul):
    if str(getattr(modul, "Version", "")) != "16.3":
        return False
    clasa = getattr(modul, "WireguardScreen", None)
    original = getattr(clasa, "check_dependencie", None)
    if not callable(original) or getattr(original, "hdsAS966", False):
        return False

    def verifica(self, *args, **kwargs):
        try:
            gata = pregatit()
        except Exception as exc:
            print("[HdsWireguardPornire] verificare:", type(exc).__name__)
            gata = False
        if gata:
            print("[HdsWireguardPornire] dependinte prezente; deschidere fara consola")
            return None
        return original(self, *args, **kwargs)

    verifica.hdsAS966 = True
    verifica.hdsOriginal = original
    clasa.check_dependencie = verifica
    print("[HdsWireguardPornire] adaptare 16.3 activa")
    return True
