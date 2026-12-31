# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Copia initiala a configuratiei native. Nu afiseaza continut sau date de acces."""
from gettext import gettext as _
import hashlib
import os
from pathlib import Path
import shutil
import stat
import sys

LOCURI = ('/etc/tuxbox/config', '/var/tuxbox/config', '/usr/local/etc', '/usr/keys')
SUFIXE = ('conf', 'server', 'user', 'dvbapi', 'services', 'srvid', 'srvid2', 'provid',
    'tiers', 'whitelist', 'ratelimit', 'guess')


def _sincronizeaza(dosar):
    fd = os.open(dosar, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _amprenta(cale):
    st = cale.stat()
    if not stat.S_ISREG(st.st_mode):
        raise ValueError('fisier')
    with cale.open('rb') as f:
        suma = hashlib.file_digest(f, 'sha256').digest()
    return (st.st_mode, st.st_uid, st.st_gid, st.st_size, st.st_mtime_ns, suma)


def _fisiere(dosar, nume):
    nume_fisiere = [nume + '.' + s for s in SUFIXE] + ['SoftCam.Key', 'CCcam.cfg']
    return [dosar / n for n in nume_fisiere if os.path.lexists(dosar / n)]


def _are_configuratie(dosar, nume):
    if not dosar.exists():
        return False
    return any(p.name.startswith(nume + '.') or p.name in ('SoftCam.Key', 'CCcam.cfg')
        for p in dosar.iterdir())


def migreaza(destinatie, nume='oscam', radacina=''):
    """Set nativ intreg, numai daca destinatia nu are niciun fisier de configurare.

    Sursa si copia anterioara raman pe loc. O intrerupere intre redenumiri este
    recuperata la urmatoarea instalare, inainte de verificarea configuratiei.
    """
    import fcntl
    if nume not in ('oscam', 'ncam'):
        raise ValueError('modul')
    dest = Path(destinatie)
    dest.parent.mkdir(parents=True, exist_ok=True)
    prefix = '.hds-migrare-' + dest.name
    copie = dest.parent / (prefix + '-inainte')
    nou = dest.parent / (prefix + '-nou')
    with (dest.parent / (prefix + '.lock')).open('a') as lacat:
        fcntl.flock(lacat, fcntl.LOCK_EX)
        # The upgrade restore can recreate an empty directory before postinst resumes.
        if copie.exists() and dest.is_dir() and not dest.is_symlink() and not any(dest.iterdir()):
            dest.rmdir()
        if copie.exists() and not os.path.lexists(dest):
            os.replace(copie, dest)
            _sincronizeaza(dest.parent)
        if os.path.lexists(copie) or dest.is_symlink() or _are_configuratie(dest, nume):
            return False
        sursa = None
        fisiere = []
        for loc in LOCURI:
            candidat = Path(radacina + loc)
            if candidat.resolve() == dest.resolve():
                continue
            gasite = _fisiere(candidat, nume)
            if any(p.name in (nume + '.server', nume + '.conf') and p.is_file()
                    and p.stat().st_size for p in gasite):
                sursa, fisiere = candidat, gasite
                break
        if sursa is None:
            return False
        inainte = {p.name: _amprenta(p) for p in fisiere}
        if nou.exists():
            shutil.rmtree(nou)
        exista = dest.exists()
        if exista:
            shutil.copytree(dest, nou, symlinks=True)
        else:
            nou.mkdir(mode=0o755)
        try:
            for p in fisiere:
                if not stat.S_ISREG(p.stat().st_mode):
                    raise ValueError('fisier')
                tinta = nou / p.name
                shutil.copy2(p, tinta)
                if (tinta.stat().st_uid, tinta.stat().st_gid) != (p.stat().st_uid, p.stat().st_gid):
                    os.chown(tinta, p.stat().st_uid, p.stat().st_gid)
                if _amprenta(tinta) != inainte[p.name]:
                    raise OSError('copie incompleta')
                with tinta.open('rb') as f:
                    os.fsync(f.fileno())
            # Nu publica o copie amestecata sau peste o configuratie nou aparuta.
            if ({p.name: _amprenta(p) for p in _fisiere(sursa, nume)} != inainte
                    or _are_configuratie(dest, nume)):
                raise OSError('configuratie schimbata')
            _sincronizeaza(nou)
            if exista:
                os.replace(dest, copie)
                _sincronizeaza(dest.parent)
            os.replace(nou, dest)
            _sincronizeaza(dest.parent)
            return True
        except BaseException:
            if copie.exists() and not os.path.lexists(dest):
                os.replace(copie, dest)
                _sincronizeaza(dest.parent)
            raise
        finally:
            if nou.exists():
                shutil.rmtree(nou)


def main(argv):
    try:
        migreaza(argv[1], argv[2], argv[3] if len(argv) > 3 else '')
        return 0
    except (OSError, ValueError, IndexError):
        # Exceptiile de sistem pot contine date din configurare.
        print(_('Configurarea veche nu a putut fi preluată. Reia instalarea modulului.'), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
