# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Random identifier for quota, without account, serial, or IPTV list data."""
import os
import re
import secrets
import stat
import threading

CALE='/etc/enigma2/hdsatelit/traducere-aparat'
ADRESA='https://stb.hdsatelit.com/api/traducere-subtitrari/translate'
_lock=threading.Lock()

def configuratie(tinta):
    return dict(serviciu='hds',cheie='',cheie_oprita='',adresa=ADRESA,model='',regiune='',tinta=tinta)

def identificator(cale=CALE):
    with _lock:
        return _identificator(cale)

def _identificator(cale):
    try:
        fd=os.open(cale,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0))
        with os.fdopen(fd,encoding='ascii') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise ValueError('identificator-traducere')
            value=f.read(65).strip()
        if re.fullmatch(r'[0-9a-f]{32}',value): return value
    except (OSError,UnicodeError): pass
    value=secrets.token_hex(16)
    os.makedirs(os.path.dirname(cale),mode=0o700,exist_ok=True)
    try:
        fd=os.open(cale,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        # An existing corrupted file is not changed by a network request.
        raise ValueError('identificator-traducere')
    with os.fdopen(fd,'w',encoding='ascii') as f:
        f.write(value+'\n');f.flush();os.fsync(f.fileno())
    return value


# Last client observation, RAM only. Does not activate the service or reserves.
_stare_lock = threading.Lock()
_stare = {"stare": "necunoscut", "cod": None, "fel": None}


def observa(cod=None, fel=None):
    with _stare_lock:
        _stare.update(stare="disponibil" if cod == 200 and not fel else "indisponibil", cod=cod, fel=fel)


def stare(rezerva_oprita=False):
    """Report a disabled legacy reserve without recording a synthetic HTTP response."""
    with _stare_lock:
        rezultat = dict(_stare)
    if rezerva_oprita and rezultat["stare"] == "necunoscut":
        rezultat["stare"] = "indisponibil"
    return rezultat
