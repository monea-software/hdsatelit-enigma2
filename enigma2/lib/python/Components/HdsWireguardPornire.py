# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Deschiderea WireGuard 16.3 cand suportul si dependintele exista deja.

Adaptorul imaginii AS966 pastreaza fisierele pluginului originale. Prezenta
suportului nu confirma incarcarea unui modul disponibil sau conectarea VPN.
"""
import gzip
import importlib.util
import os
import shutil


def _suportNucleu():
    if os.path.isdir("/sys/module/wireguard"):
        return True
    dosar = "/lib/modules/%s" % os.uname().release
    try:
        with open(dosar + "/modules.builtin") as f:
            if any(os.path.basename(line.strip()) == "wireguard.ko" for line in f):
                return True
    except (OSError, UnicodeError):
        pass
    try:
        with gzip.open("/proc/config.gz", "rt") as f:
            if any(line.strip() == "CONFIG_WIREGUARD=y" for line in f):
                return True
    except (OSError, EOFError, UnicodeError):
        pass
    # Indexul nucleului curent evita cautarea recursiva si procesele pe firul UI.
    try:
        with open(dosar + "/modules.dep") as f:
            for line in f:
                cale = line.partition(":")[0].strip()
                if os.path.basename(cale) in ("wireguard.ko", "wireguard.ko.gz",
                        "wireguard.ko.xz", "wireguard.ko.zst") and os.path.isfile(os.path.join(dosar, cale)):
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
