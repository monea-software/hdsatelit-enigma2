#!/usr/bin/python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Runs ON THE RECEIVER: puts the corrected files of a small correction over the ones of the image (PUB2112A, 24.12.2026; format 2, 25.12.2026).

Why not the image package again: it has 39 MB for every model, and on the receivers with little memory opkg was stopped by the kernel in the
middle of exactly that package. This one brings only the changed files, the same for all the models.

A file is replaced only when it is one of those the correction was made for ("vechi" in the table: every state read from the images we gave):
  - with its source next to it (most models): the .py is a known one, and both .py and .pyc are put;
  - on the models with little internal memory the .py is a shell of 365 bytes and the program is in the .pyc alone: the header of the .pyc has
    the fingerprint of the source it was made from (UNCHECKED_HASH); only the .pyc is put, the shell is never touched;
  - any other file (a script, a page): by its sum;
  - a file that the correction brings for the first time may be missing; one that it takes away ("nou" is null) is deleted.
All the files or none: they call each other. A file changed by the user, another version of the image or a receiver with its own variant: nothing
is touched and the log says which file. A power cut in the middle: the next start goes on, the files already put are known too; the files of the
correction themselves are compared with their sums first, all of them.

The files of the correction stay on the receiver, compressed, for as long as its interface (the package enigma2-hdsatelit) is one of those the correction
was made for: whoever installs that package again (an update cut in the middle, the repair of the image, an automatic update) brings the old files back.

  hds-corectura.py             at the installation
  hds-corectura.py --pornire   before a start of the interface, called by hds-corectura.sh only when enigma2-hdsatelit was installed again since the last time.
                               An interface newer than the correction: nothing is touched, the correction and its hook go away
  hds-corectura.py --devreme   at the start of the receiver, before an update cut in the middle is finished: puts, never takes away
"""
import hashlib
import json
import os
import re
import shutil
import sys
import time
import zlib

DOSAR = '/usr/share/hdsatelit/corectura'
JURNAL = '/home/root/logs/hds-actualizari.log'
INVELIS = b'varianta pentru memoria interna'
PORNIRI = 5
INFO = '/var/lib/opkg/info/enigma2-hdsatelit'
# run by every enigma2.sh, the old ones too, at each start of the interface, after the update cut in the middle and before enigma2
CARLIG = '/usr/bin/enigma2_pre_start.sh'
RAND = '[ ! -x /usr/libexec/hds-corectura.sh ] || /usr/libexec/hds-corectura.sh        # hds-corectura (HD Satelit)\n'
AL_NOSTRU = '#!/bin/sh\n# HD Satelit: runs before every start of the interface\n'


def jurnal(text):
    text = 'corectura: ' + text
    print(text)
    try:
        with open(JURNAL, 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), text))
    except OSError:
        pass


def citeste(cale):
    try:
        with open(cale, 'rb') as f:
            return f.read()
    except OSError:
        return b''


def din_pachet(cale):
    """the bytes of one file of the correction: each is compressed alone (.z), so the correction waits for the next start in 4 MB, not in 15"""
    try:
        return zlib.decompress(citeste(cale + '.z'))
    except zlib.error:
        return b''


def stari(x):
    """the states a file may be replaced from: format 1 had only one"""
    v = x.get('vechi') or []
    return v if isinstance(v, list) else [v]


def alege(cale, x):
    """the row itself, or its variant for this receiver: a script that the build changes on one model has a corrected form of its own ("variante")"""
    suma = hashlib.sha256(citeste(cale)).hexdigest()
    for v in x.get('variante') or []:
        if suma in [v['nou']['suma']] + [s['suma'] for s in v['vechi']]:
            return dict(x, **v)
    return x


def felul(cale, x):
    """('surse', 'compilat' or 'simplu', 'vechi' or 'nou'), or the reason why the file is not the one of the correction"""
    exista = os.path.lexists(cale)
    nou = x.get('nou')
    if not exista:
        if nou is None:
            return 'simplu', 'nou'
        return ('surse' if 'pyc' in nou else 'simplu', 'vechi') if x.get('lipsa') else (None, 'lipseste')
    if os.path.islink(cale):
        return None, 'e o legatura'
    b = citeste(cale)
    suma = hashlib.sha256(b).hexdigest()
    if not cale.endswith('.py') or nou is not None and 'pyc' not in nou:
        if nou is not None and suma == nou['suma']:
            return 'simplu', 'nou'
        return ('simplu', 'vechi') if suma in [s['suma'] for s in stari(x)] else (None, 'schimbat sau din alta versiune')
    pyc = citeste(cale + 'c')[:16]
    amprenta = pyc[8:16].hex() if len(pyc) == 16 and pyc[4:8] == b'\x01\0\0\0' else ''
    if INVELIS in b[:200]:
        if nou is not None and amprenta == nou['amprenta']:
            return 'compilat', 'nou'
        return ('compilat', 'vechi') if amprenta in [s['amprenta'] for s in stari(x)] else (None, 'alt program compilat')
    if nou is not None and suma == nou['py']:
        # a new source with the old compiled file next to it: Python would go on with the old one
        return 'surse', 'nou' if amprenta == nou['amprenta'] else 'vechi'
    return ('surse', 'vechi') if suma in [s['py'] for s in stari(x)] else (None, 'schimbat sau din alta versiune')


def scrie(continut, tinta, mod):
    mod = os.stat(tinta).st_mode & 0o7777 if os.path.exists(tinta) else mod
    os.makedirs(os.path.dirname(tinta), exist_ok=True)
    with open(tinta + '.hds-cor', 'wb') as b:
        b.write(continut)
        b.flush()
        os.fsync(b.fileno())
    os.chmod(tinta + '.hds-cor', mod)


def aplica(radacina='/', dosar=DOSAR):
    """True when everything is in place now, None when a file is not one the correction knows, False when it could not be put"""
    d = os.path.join(radacina, dosar.lstrip('/'))
    with open(os.path.join(d, 'tabel.json'), encoding='utf-8') as f:
        tabel = json.load(f)
    refuz = os.path.join(d, 'refuzata')
    de_pus, de_sters, dosare = [], [], set()
    for x in tabel['fisiere']:
        cale = os.path.join(radacina, x['cale'])
        x = alege(cale, x)
        nou = x.get('nou')
        fel, stare = felul(cale, x)
        if fel is None and cale.endswith('.py') and nou and 'pyc' in nou and os.path.isfile(cale) and not os.path.islink(cale):
            # A support edit may have preserved the original source alongside it.
            # Only a known original authorizes the normal verified replacement.
            backup = cale + '.hds-vechi'
            if os.path.isfile(backup) and not os.path.islink(backup):
                original = citeste(backup)
                if original and hashlib.sha256(original).hexdigest() in [s.get('py') for s in stari(x)]:
                    fel, stare = 'surse', 'vechi'
        if fel is None:
            # The update screen reads this marker on the next search.
            reason = (os.path.basename(cale) + '\n').encode('utf-8')
            if citeste(refuz) != reason:
                try:
                    scrie(reason, refuz, 0o644)
                    os.replace(refuz + '.hds-cor', refuz)
                except OSError:
                    pass
            jurnal('%s: nimic schimbat, /%s e %s' % (tabel['nume'], x['cale'], stare))
            return None
        if stare == 'nou':
            continue
        dosare.add(os.path.dirname(cale))
        if nou is None:
            de_sters += [t for t in (cale, cale + 'c') if os.path.lexists(t)]
            continue
        for ce, coada in (('pyc', 'c'), ('py', '')) if 'pyc' in nou else (('suma', ''),):
            # the files of the correction are looked at too, all before the first write: opkg does not send at once to the flash what it unpacks, and a
            # power cut then leaves empty files next to a whole table (CAN2212A, 24.12.2026: 327 empty files on a receiver after one cut)
            sursa = os.path.join(d, x.get('sursa', x['cale']) + coada)
            continut = din_pachet(sursa)
            if hashlib.sha256(continut).hexdigest() != nou[ce]:
                jurnal('%s: nimic schimbat, fisierul %s%s din pachet nu e intreg (%d octeti)' % (tabel['nume'], x['cale'], coada, len(continut)))
                return False
            if ce != 'py' or fel == 'surse':
                de_pus.append((sursa, cale + coada, nou.get('mod', 0o644)))
    scrise = []
    try:
        for sursa, tinta, mod in de_pus:
            scrise.append(tinta + '.hds-cor')
            scrie(din_pachet(sursa), tinta, mod)
    except OSError as e:
        for t in scrise:
            if os.path.exists(t):
                os.unlink(t)
        jurnal('%s: nimic schimbat, fisierele nu s-au putut scrie (%s)' % (tabel['nume'], e.strerror or e))
        return False
    # a running script (enigma2.sh) goes on with its old file: the new one takes only its name
    for _s, tinta, _m in de_pus:
        os.replace(tinta + '.hds-cor', tinta)
    for t in de_sters:
        os.unlink(t)
    for x in dosare:
        try:
            fd = os.open(x, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            pass
    try:
        os.unlink(refuz)
    except OSError:
        pass
    jurnal('%s: %s' % (tabel['nume'], 'pusa, %d fisiere' % (len(de_pus) + len(de_sters)) if de_pus or de_sters else 'era deja pusa'))
    return True


def semnul(radacina='/'):
    """which installation of enigma2-hdsatelit this is: the same text as `stat -c '%i %s %Y'` on its two files in hds-corectura.sh"""
    r = []
    for coada in ('.control', '.list'):
        try:
            s = os.stat(os.path.join(radacina, INFO.lstrip('/')) + coada)
        except OSError:
            continue
        r.append('%d %d %d' % (s.st_ino, s.st_size, int(s.st_mtime)))
    return '\n'.join(r)


def interfata(radacina='/'):
    m = re.search(rb'(?m)^Version: (\S+)', citeste(os.path.join(radacina, INFO.lstrip('/')) + '.control'))
    return m.group(1).decode('utf-8', 'replace') if m else ''


def ce_e(versiune, tabel):
    """'veche': one of those the correction was made for; 'noua': the correction has nothing to do any more; 'alta': the same version from another branch (a
    TV box); 'dinainte': an older version, the new interface is still to come; '' unknown"""
    m = re.match(r'(?:\d+:)?(\d+)\.(\d+)\.(\d+)', versiune)
    if not m:
        return ''
    v, b = tuple(int(x) for x in m.groups()), tuple(int(x) for x in tabel['baza'].split('.'))
    if v != b:
        return 'noua' if v > b else 'dinainte'
    c = re.search(r'\+git\d+\+([0-9a-f]{7,40})', versiune)
    if not c:
        return 'alta'
    if tabel['imagine'].startswith(c.group(1)):
        return 'noua'
    return 'veche' if any(x.startswith(c.group(1)) for x in [tabel['imagine_veche']] + tabel.get('imagini_vechi', [])) else 'alta'


def carlig(radacina='/', pune=True):
    """The row in enigma2_pre_start.sh. The file of somebody else gets one row, after its first one, and keeps the rest; taken out in the same way"""
    p = os.path.join(radacina, CARLIG.lstrip('/'))
    if not os.path.lexists(p):
        if pune:
            scrie((AL_NOSTRU + RAND).encode(), p, 0o755)
            os.replace(p + '.hds-cor', p)
        return
    b = citeste(p).decode('utf-8', 'surrogateescape')
    randuri = b.splitlines(True)
    if os.path.islink(p) or not randuri or not re.match(r'#!\s*/(usr/)?bin/(env )?(ba|da|a)?sh\b', randuri[0]):
        if pune:
            jurnal('enigma2_pre_start.sh nu e un script de shell: verificarea ramane numai la pornirea receptorului')
        return
    nou = [x for x in randuri if x.rstrip('\r\n') != RAND.rstrip('\n')]
    if pune:
        if len(nou) != len(randuri):
            return
        nou.insert(1, RAND)
    if ''.join(nou) == AL_NOSTRU:
        os.unlink(p)
    elif nou != randuri:
        scrie(''.join(nou).encode('utf-8', 'surrogateescape'), p, 0o755)
        os.replace(p + '.hds-cor', p)


def tine_minte(radacina, text):
    try:
        with open(os.path.join(radacina, DOSAR.lstrip('/'), 'pusa'), 'w', encoding='ascii') as f:
            f.write(text + '\n')
    except OSError:
        pass


def main(argv, radacina='/'):
    d = os.path.join(radacina, DOSAR.lstrip('/'))
    if not os.path.exists(os.path.join(d, 'tabel.json')):
        return 0
    try:
        with open(os.path.join(d, 'tabel.json'), encoding='utf-8') as f:
            tabel = json.load(f)
        versiune, semn = interfata(radacina), semnul(radacina)
        fel = ce_e(versiune, tabel)
        carlig(radacina)
        if fel in ('noua', 'alta') and '--pornire' in argv:
            jurnal('%s: interfata %s nu e a ei; se retrage' % (tabel['nume'], versiune))
            carlig(radacina, False)
            shutil.rmtree(d, ignore_errors=True)
            return 0
        if fel in ('noua', 'alta', 'dinainte'):
            if fel == 'dinainte':
                tine_minte(radacina, semn)
            return 0
        rez = aplica(radacina)
    except Exception as e:        # a correction never stops an update or a start
        jurnal('nimic schimbat (%s: %s)' % (type(e).__name__, e))
        semn, rez = '', False
    # put: not asked again until enigma2-hdsatelit is installed again. Anything else (a file that is somebody else's, no room, files cut by a power cut) is tried at the
    # next starts too, PORNIRI times: a file changed only for the time of an update (the bridge of H8.2H Plus, .132, 25.12.2026) must not leave the receiver without repairs
    if rez:
        tine_minte(radacina, semn)
    elif '--pornire' in argv:
        numar = os.path.join(d, 'porniri')
        n = int(citeste(numar).strip() or b'0') + 1
        try:
            with open(numar, 'w', encoding='ascii') as f:
                f.write('0' if n >= PORNIRI else str(n))
        except OSError:
            n = PORNIRI
        if n >= PORNIRI:
            tine_minte(radacina, semn)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
