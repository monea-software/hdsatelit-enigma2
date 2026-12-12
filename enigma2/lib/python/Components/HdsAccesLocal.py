# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Potrivirea contului local, inclusiv inainte de Enigma2. Numai biblioteca standard.

Nu publica nume de conturi, cititoare, adrese sau continutul fisierelor. Schimba
numai legatura locala DVB API, grupurile ei si asteptarea cititoarelor absente.
"""
import contextlib
import hashlib
import json
import os
import re
import stat
import tempfile
import threading

SETARE = 'config.misc.hds_acces_local_automat'
LIMITA = 1024 * 1024
STARE = '.hds-acces-local.json'
_ZAVOR = threading.RLock()
_LOCALE = frozenset(('internal', 'mouse', 'serial', 'smartreader', 'smargo',
    'pcsc', 'sc8in1', 'db2com', 'mp35', 'scam', 'stapi', 'stapi5'))
_RETEA = frozenset(('cccam', 'newcamd', 'camd35', 'cs357x', 'cs378x',
    'radegast', 'gbox', 'constcw', 'emu', 'biss', 'drecas', 'pandora'))


def activata(radacina='', setare=SETARE):
    try:
        with open(radacina + '/etc/enigma2/settings', 'rb') as f:
            continut = f.read(LIMITA + 1)
            if len(continut) > LIMITA:
                return False
            valori = [r.strip().split(b'=', 1)[1].strip().lower()
                for r in continut.splitlines()
                if r.strip().startswith((setare + '=').encode('ascii'))]
        return not valori or valori[-1] != b'false'
    except FileNotFoundError:
        return True
    except OSError:
        return False


def _citeste(cale, lipsa=False):
    try:
        with open(cale, 'rb') as f:
            s = os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or os.path.islink(cale) or s.st_size > LIMITA:
                raise ValueError('fisier nesigur')
            continut = f.read(LIMITA + 1)
        if len(continut) > LIMITA:
            raise ValueError('fisier prea mare')
        return continut
    except FileNotFoundError:
        if lipsa and not os.path.lexists(cale):
            return b''
        raise


def _sectiuni(continut):
    """Pozitii si ultimele valori, fara rescrierea randurilor neatinse."""
    randuri = continut.splitlines(keepends=True)
    sectiuni, curenta = [], None
    for i, rand in enumerate(randuri):
        r = rand.split(b'#', 1)[0].split(b';', 1)[0].strip()
        if r.startswith(b'[') and r.endswith(b']'):
            if curenta is not None:
                curenta['sfarsit'] = i
            curenta = {'nume': r[1:-1].strip().lower(), 'inceput': i,
                'sfarsit': len(randuri), 'valori': {}}
            sectiuni.append(curenta)
        elif curenta is not None and b'=' in r:
            k, v = r.split(b'=', 1)
            curenta['valori'][k.strip().lower()] = v.strip()
    return randuri, sectiuni


def _grupuri(valoare):
    return set(int(x.strip()) for x in valoare.split(b',')
        if x.strip().isdigit() and 1 <= int(x.strip()) <= 64)


def _pune(continut, sectiune, cheie, valoare):
    randuri, _ = _sectiuni(continut)
    nl = b'\r\n' if b'\r\n' in continut else b'\n'
    gasit = False
    for i in range(sectiune['inceput'] + 1, sectiune['sfarsit']):
        m = re.match(rb'([ \t]*' + cheie + rb'[ \t]*=[ \t]*)([^#;\r\n]*)(.*)',
            randuri[i], re.I | re.S)
        if m:
            vechi = m.group(2)
            spatiu = vechi[len(vechi.rstrip(b' \t')):]
            randuri[i] = m.group(1) + valoare + spatiu + m.group(3)
            gasit = True
    if not gasit:
        i = sectiune['sfarsit']
        if i and not randuri[i - 1].endswith((b'\n', b'\r')):
            randuri[i - 1] += nl
        randuri.insert(i, cheie + b' = ' + valoare + nl)
    return b''.join(randuri)


def _scrie(cale, vechi, nou):
    if vechi == nou:
        return False
    exista = os.path.lexists(cale)
    if _citeste(cale, lipsa=True) != vechi:
        raise ValueError('fisier schimbat intre timp')
    s = os.stat(cale, follow_symlinks=False) if exista else None
    mod = stat.S_IMODE(s.st_mode) if s else 0o600
    if exista:
        copie = cale + '.hds-acces-local-' + hashlib.sha256(vechi).hexdigest()[:16]
        fd, temporar_copie = tempfile.mkstemp(prefix='.hds-acces-copie-', dir=os.path.dirname(cale))
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(vechi)
                f.flush()
                os.fsync(f.fileno())
                os.chmod(temporar_copie, mod)
            # Numele copiei devine vizibil numai dupa scrierea ei completa.
            if os.path.lexists(copie):
                if _citeste(copie) != vechi:
                    raise ValueError('copia nu corespunde')
            else:
                os.replace(temporar_copie, copie)
        finally:
            if os.path.exists(temporar_copie):
                os.unlink(temporar_copie)
    fd, temporar = tempfile.mkstemp(prefix='.hds-acces-local-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(nou)
            f.flush()
            os.fsync(f.fileno())
            os.chmod(temporar, mod)
            if s and hasattr(os, 'fchown'):
                os.fchown(f.fileno(), s.st_uid, s.st_gid)
        if _citeste(cale, lipsa=True) != vechi:
            raise ValueError('fisier schimbat intre timp')
        os.replace(temporar, cale)
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)
    return True


@contextlib.contextmanager
def _lacat(dosar):
    with _ZAVOR:
        cale = os.path.join(dosar, '.hds-acces-local.lock')
        fd = os.open(cale, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        try:
            try:
                import fcntl
            except ImportError:  # probele Windows
                pass
            else:
                fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)


def potriveste(dosar, nume, radacina='', nativ=True):
    """OSCam/NCam; apelat numai la pornire, sub lacat, fara date private in rezultat."""
    if nume not in ('oscam', 'ncam') or not os.path.isabs(dosar):
        return {}
    if not activata(radacina):
        return {'oprit': True}
    try:
        with _lacat(dosar):
            rezultat = _potriveste(dosar, nume, radacina, nativ)
            cale = os.path.join(dosar, STARE)
            _scrie_stare(cale, rezultat)
            return rezultat
    except (OSError, ValueError):
        # Nici exceptia nu se afiseaza: poate contine un rand al configurarii.
        try:
            _scrie_stare(os.path.join(dosar, STARE), {'eroare': True})
        except (OSError, ValueError):
            pass
        return {'eroare': True}


def _potriveste(dosar, nume, radacina, nativ=True):
    conf = os.path.join(dosar, nume + '.conf')
    user = os.path.join(dosar, nume + '.user')
    server = os.path.join(dosar, nume + '.server')
    c = original_conf = _citeste(conf)
    user_exista = os.path.lexists(user)
    u = original_user = _citeste(user, lipsa=True)
    r = _citeste(server, lipsa=True)
    _, sectiuni = _sectiuni(c)
    dvb = [s for s in sectiuni if s['nume'] == b'dvbapi']
    # O configurare fara DVB API este tratata de ecranul dedicat activarii lui.
    if not dvb or dvb[-1]['valori'].get(b'enabled', b'0') != b'1':
        return {'fara_local': True}
    softcsa = nativ and os.path.isfile(radacina + '/usr/share/hdsatelit/softcsa') and \
        activata(radacina, 'config.misc.hds_acces_softcsa_om')
    # Un port de ascultare este o legatura externa ceruta explicit. Nu il taiem.
    port = dvb[-1]['valori'].get(b'listen_port', b'0')
    softcsa = softcsa and port in (b'', b'0')
    chei = []
    if softcsa:
        for k, v in ((b'pmt_mode', b'6'), (b'extended_cw_api', b'1'),
                     (b'boxtype', b'dreambox')):
            for s in reversed([s for s in _sectiuni(c)[1] if s['nume'] == b'dvbapi']):
                if s['valori'].get(k) != v:
                    c = _pune(c, s, k, v)
                    chei.append(k.decode('ascii'))
        dvb = [s for s in _sectiuni(c)[1] if s['nume'] == b'dvbapi']
    local = dvb[-1]['valori'].get(b'user', b'dvbapi') or b'dvbapi'
    grupuri, absente, locale, necunoscute = set(), 0, 0, 0
    for s in _sectiuni(r)[1]:
        v = s['valori']
        if s['nume'] != b'reader':
            continue
        grupuri.update(_grupuri(v.get(b'group', b'')))
        if v.get(b'enable', b'1') == b'0':
            continue
        protocol = v.get(b'protocol', b'').decode('ascii', 'ignore').lower()
        if protocol in _LOCALE:
            locale += 1
            device = v.get(b'device', b'').split(b',', 1)[0].strip()
            if device.startswith(b'/dev/') and not os.path.exists(radacina + os.fsdecode(device)):
                absente += 1
        elif protocol not in _RETEA:
            necunoscute += 1
    if softcsa and not grupuri:
        # Un cont local este necesar si cand accesurile vor fi importate mai tarziu.
        grupuri = {1}
    adaugate, schimbat, cont_creat = set(), False, False
    if grupuri:
        conturi = [s for s in _sectiuni(u)[1]
            if s['nume'] == b'account' and s['valori'].get(b'user') == local]
        if conturi:
            for s in reversed(conturi):
                vechi = s['valori'].get(b'group', b'')
                lipsa = grupuri - _grupuri(vechi)
                if lipsa:
                    valoare = (vechi + b',' if vechi else b'') + b','.join(str(g).encode('ascii') for g in sorted(lipsa))
                    u = _pune(u, s, b'group', valoare)
                    adaugate.update(lipsa)
        else:
            cont_creat = True
            nl = b'\r\n' if b'\r\n' in u or b'\r\n' in c else b'\n'
            u += (nl if u and not u.endswith(b'\n') else b'') + nl.join((b'', b'[account]',
                b'user = ' + local, b'group = ' + b','.join(str(g).encode('ascii') for g in sorted(grupuri)), b''))
            adaugate.update(grupuri)
        if not dvb[-1]['valori'].get(b'user'):
            c = _pune(c, dvb[-1], b'user', local)
    asteptare = absente > 0 or (locale == 0 and necunoscute == 0)
    wait_schimbat = False
    if asteptare:
        globale = [s for s in _sectiuni(c)[1] if s['nume'] == b'global']
        nou = c
        if globale:
            for s in reversed(globale):
                if s['valori'].get(b'waitforcards', b'1') != b'0':
                    nou = _pune(nou, s, b'waitforcards', b'0')
        else:
            nl = b'\r\n' if b'\r\n' in c else b'\n'
            nou += (nl if c and not c.endswith(b'\n') else b'') + nl.join((b'', b'[global]', b'waitforcards = 0', b''))
        wait_schimbat = c != nou
        c = nou
    # Contul este pregatit inaintea legaturii. La eroare revenim numai peste
    # octetii scrisi de noi, niciodata peste un import facut intre timp.
    schimbat = _scrie(user, original_user, u)
    try:
        _scrie(conf, original_conf, c)
    except (OSError, ValueError):
        if schimbat and _citeste(user) == u:
            if user_exista:
                _scrie(user, u, original_user)
            else:
                os.unlink(user)
        raise
    return {'grupuri': sorted(grupuri), 'adaugate': sorted(adaugate),
        'cont_schimbat': schimbat, 'fara_asteptare': asteptare,
        'asteptare_schimbata': wait_schimbat, 'cititoare_absente': absente,
        'softcsa': softcsa, 'legatura_potrivita': sorted(set(chei)),
        'cont_creat': cont_creat, 'port_pastrat': bool(port not in (b'', b'0'))}


def revino(cale, copie):
    """Revenire explicita dintr-o copie alaturata, verificata, cu salvarea starii de acum."""
    prefix = cale + '.hds-acces-local-'
    if not copie.startswith(prefix) or not re.fullmatch(r'[0-9a-f]{16}', copie[len(prefix):]):
        return False
    try:
        with _lacat(os.path.dirname(cale)):
            original = _citeste(copie)
            if hashlib.sha256(original).hexdigest()[:16] != copie[len(prefix):]:
                return False
            _scrie(cale, _citeste(cale), original)
        return True
    except (OSError, ValueError):
        return False


def _scrie_stare(cale, rezultat):
    # Raportul contine numai numere si stari. Nu se fac copii ale raportului.
    try:
        if json.loads(_citeste(cale)) == rezultat:
            return
    except (OSError, ValueError):
        pass
    fd, temporar = tempfile.mkstemp(prefix='.hds-acces-stare-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as f:
            json.dump(rezultat, f)
        os.replace(temporar, cale)
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)


def citeste_stare(dosar, radacina=''):
    if not activata(radacina):
        return {'oprit': True}
    try:
        rezultat = json.loads(_citeste(os.path.join(dosar, STARE)))
        if not isinstance(rezultat, dict):
            return {}
        grupuri = rezultat.get('grupuri', [])
        if not isinstance(grupuri, list) or len(grupuri) > 64 or \
                any(type(g) is not int or not 1 <= g <= 64 for g in grupuri):
            return {}
        return rezultat
    except (OSError, ValueError):
        return {}


def text(stare, traduce=lambda x: x):
    if not stare:
        return ''
    if stare.get('oprit'):
        return traduce('Potrivirea automată a accesului local este oprită.')
    if stare.get('eroare'):
        return traduce('Potrivirea accesului local nu s-a salvat. Verifică spațiul liber și drepturile fișierelor, apoi repornește modulul.')
    if stare.get('fara_local'):
        return ''
    parti = []
    if stare.get('softcsa'):
        parti.append(traduce('Legătura locală potrivită pentru SoftCSA: PMT 6, cuvinte extinse 1, protocol receptor.'))
    if stare.get('cont_creat'):
        parti.append(traduce('Contul local lipsă a fost creat.'))
    if stare.get('port_pastrat'):
        parti.append(traduce('Portul DVB API configurat a fost păstrat.'))
    grupuri = stare.get('grupuri', [])
    if grupuri:
        parti.append(traduce('Acces local potrivit cu grupurile: %s.') % ', '.join(str(g) for g in grupuri))
    if stare.get('fara_asteptare'):
        parti.append(traduce('Pornire fără așteptarea cititoarelor locale absente.'))
    return ' '.join(parti)


if __name__ == '__main__':
    import sys
    if len(sys.argv) in (3, 4):
        rezultat = potriveste(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else '')
        if rezultat:
            print('[HdsAccesLocal] ' + text(rezultat))
