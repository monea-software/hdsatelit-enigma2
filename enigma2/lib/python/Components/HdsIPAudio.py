# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Instalarea la cerere a pachetului oficial IPAudioPro, direct de la autor, TV si web.

Pachetul se instaleaza NESCHIMBAT: imaginea nu atinge plugin.py si nici alt fisier al lui (/etc/enigma2/IPAudioPro.json),
nu il pune in imagine si nici in feedul nostru (licenta autorului din 02.12.2026 nu da voie la modificari sau la
redistribuire; regula lui Eduard: pluginurile altora nu le modificam). Daca pluginul nemodificat nu merge, se repara
imaginea (de pilda eNavigation::instance in enigma2, setQpipMode pe serviciu, libswresample incarcata inainte in
Components/HdsAdaptariPluginuri._pregatesteIPaudio), nu pluginul."""
import builtins
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
from urllib.request import urlopen

DIRECTOR_PLUGIN = 'usr/lib/enigma2/python/Plugins/Extensions/IPaudioPro'
CONFIGURATIE = 'etc/enigma2/IPAudioPro.json'


def _(text):
    return getattr(builtins, '_', lambda t: t)(text)

PACHET = 'enigma2-plugin-extensions-ipaudiopro'
DEPENDINTE = 'enigma2-plugin-extensions-ipaudio-dependinte'
SURSA = 'IPAudioPro (autor)'
REV = '19fa20f7efb2df7a8b44b9cc4d74b4742d072ff4'
VERSIUNE = '2.5'
BAZA = 'https://raw.githubusercontent.com/zKhadiri/IPAudioPro-Releases-/' + REV
# Pachete oficiale py3.14 / FFmpeg9, verificate la 05.12.2026 (2.5; pe 02.12 autorul a refacut depozitul si 2.0 nu mai
# exista, adresa ei dadea 404). 2.5 cere eNavigation::instance din enigma2 (lib/nav/core.h). Nu sunt republicate in feed.
PACHETE = {
    'aarch64': ('aarch64', '102e799713eb3d5a9fb50f8f87f2f42f48b313ce14c0ec31ab2597fca0ab15f0', 1162766),
    'armv7ahf-neon': ('arm', '43ec7fc9022a7bcd9851166fb56732644b27a3e3b6ef4e0a313cf7f6e53b34fc', 1174834),
    'cortexa15hf-neon-vfpv4': ('arm', '8a0ffed35969ff67380e08b49d2a3305243928c9421d34c7bdc5fc62ed8f738e', 1174414),
    'cortexa7hf-vfp': ('arm', '395788801cbe1ad39a92b8a0703abbabd7b46279ccffeb84395b45bb90003709', 1171776),
    'cortexa9hf-neon': ('arm', '7acd816e7687c8b3bfa4a94208f97700f8a39f206be210b4c7ed53f43353812b', 1174898),
    'mips32el': ('mipsel', '644eb9637b403a89d5281d0c30d3147ab02a5eeb692ff985b73cc38f7e7a308e', 1210042),
}


def N_(text):
    return text


TEXT_PLUGIN = N_('Instalează pluginul oficial al autorului pentru sunet Internet peste canalul TV. Necesită o repornire a interfeței.')
TEXT_COMPONENTE = N_('Componentele audio IPAudioPro')
TEXT_NOTA = N_('Pachet proprietar, descărcat direct de la autor.')


def oferta(arh):
    folder, sha, marime = PACHETE[arh]
    nume = '%s_%s_%s_py3.14_ff9.0.ipk' % (PACHET, VERSIUNE, arh)
    return {'arhitectura': arh, 'sha256': sha, 'marime': marime,
            'url': BAZA + '/v' + VERSIUNE + '/python3.14/' + folder + '/' + nume}


def completeazaCatalog(catalog, fabrica, radacina='/', versiune=None):
    """Catalog local, fara cereri de retea; aceeasi intrare pe receptor si /extensions."""
    if tuple((versiune or sys.version_info)[:2]) != (3, 14):
        return
    if not os.path.exists(os.path.join(radacina, 'usr/lib/libavcodec.so.63')):
        return
    arh = [a for a in catalog.configurare.arhitecturi if a in PACHETE]
    if not arh:
        return
    arh = max(arh, key=lambda a: catalog.configurare.arhitecturi[a])
    p = catalog._toate.get(PACHET)
    if p is not None and (p.instalat or p.disponibil):
        return
    p = p or fabrica(PACHET)
    p.versiune, p.arhitectura = VERSIUNE, arh
    p.marime = PACHETE[arh][2]
    p.marime_instalat = 6 * 1024 * 1024
    p.sursa, p.depinde = SURSA, [DEPENDINTE]
    p.texte('IPAudioPro', getattr(builtins, '_', lambda text: text)(TEXT_PLUGIN))
    catalog._toate[PACHET] = p
    catalog.pachete[PACHET] = p


def plan(pachet, traducere=lambda t: t):
    t = traducere
    return {'fel': 'instaleaza', 'titlu': t('Instalezi %s?') % 'IPAudioPro',
            'nume': 'IPAudioPro', 'subtitlu': '', 'icoana': 'extensii', 'buton': 'Instalează',
            'randuri': [(t('Versiune'), VERSIUNE), (t('Feed'), 'GitHub / zKhadiri'),
                        (t('Se mai instalează'), t(TEXT_COMPONENTE))],
            'nota': t(TEXT_NOTA),
            'notaCuloare': 'chihlimbar', 'externe': [(SURSA, BAZA)],
            'argumente': [], 'ipaudio': oferta(pachet.arhitectura), 'repornire': True,
            'pachete': [PACHET], 'tinte': [{'nume': PACHET, 'titlu': 'IPAudioPro', 'la': VERSIUNE,
                                          'de': pachet.versiune_instalata, 'acces': False}]}


def descarca(date, deschide=None, director=None, oprit=lambda: False):
    """Rulat pe lucrator. TLS, revizie si SHA fixate; nicio executie a installer.sh."""
    local = oferta(date['arhitectura'])
    if date != local:
        raise ValueError('IPAudioPro: oferta nu mai corespunde catalogului')
    fd, cale = tempfile.mkstemp(prefix='hds-ipaudio-', suffix='.ipk', dir=director or '/tmp')
    try:
        sha, total = hashlib.sha256(), 0
        with os.fdopen(fd, 'wb') as f, (deschide or urlopen)(local['url'], timeout=20) as r:
            while True:
                if oprit():
                    raise ValueError('IPAudioPro: descarcare anulata')
                bucata = r.read(65536)
                if not bucata:
                    break
                total += len(bucata)
                if total > local['marime']:
                    raise ValueError('IPAudioPro: marime diferita')
                sha.update(bucata)
                f.write(bucata)
        if total != local['marime'] or sha.hexdigest() != local['sha256']:
            raise ValueError('IPAudioPro: suma de verificare diferita')
        return cale
    except Exception:
        try:
            os.unlink(cale)
        except OSError:
            pass
        raise


def componente(cale, date, versiune=None):
    """Manifest din IPK fixat, fara executare sau import al bibliotecilor autorului."""
    if tuple((versiune or sys.version_info)[:2]) != (3, 14):
        raise ValueError(_('IPAudioPro necesită Python 3.14.'))
    if date != oferta(date['arhitectura']):
        raise ValueError(_('Oferta IPAudioPro nu mai corespunde catalogului.'))
    with open(cale, 'rb') as f:
        arhiva = f.read(date['marime'] + 1)
    if len(arhiva) != date['marime'] or hashlib.sha256(arhiva).hexdigest() != date['sha256']:
        raise ValueError(_('Arhiva IPAudioPro nu corespunde originalului verificat.'))
    if not arhiva.startswith(b'!<arch>\n'):
        raise ValueError(_('Arhiva IPAudioPro nu este un pachet IPK valid.'))
    parti, poz = {}, 8
    while poz < len(arhiva):
        antet = arhiva[poz:poz + 60]
        if len(antet) != 60 or antet[58:] != b'`\n':
            raise ValueError(_('Arhiva IPAudioPro este incompletă.'))
        n = int(antet[48:58])
        nume = antet[:16].decode('ascii').strip().rstrip('/')
        poz += 60
        if n < 0 or poz + n > len(arhiva) or nume in parti:
            raise ValueError(_('Arhiva IPAudioPro este incompletă.'))
        parti[nume] = arhiva[poz:poz + n]
        poz += n + n % 2
    control, fisiere = {}, {}
    for tip in ('control', 'data'):
        nume = [n for n in parti if n.startswith(tip + '.tar.')]
        if len(nume) != 1:
            raise ValueError(_('Arhiva IPAudioPro este incompletă.'))
        with tarfile.open(fileobj=io.BytesIO(parti[nume[0]])) as tf:
            for membru in tf:
                nume = membru.name.removeprefix('./')
                if membru.isdir():
                    continue
                if not membru.isfile() or nume.startswith('/') or '..' in nume.split('/'):
                    raise ValueError(_('Arhiva IPAudioPro conține o cale nepermisă.'))
                continut = tf.extractfile(membru).read()
                if tip == 'control':
                    if nume != 'control':
                        raise ValueError(_('Pachetul IPAudioPro conține scripturi neașteptate.'))
                    control = dict(linie.split(': ', 1) for linie in continut.decode('utf-8').splitlines()
                                   if ': ' in linie and not linie.startswith(' '))
                else:
                    if nume != CONFIGURATIE and not nume.startswith(DIRECTOR_PLUGIN + '/'):
                        raise ValueError(_('Arhiva IPAudioPro conține o cale nepermisă.'))
                    if nume in fisiere:
                        raise ValueError(_('Arhiva IPAudioPro conține o cale repetată.'))
                    fisiere[nume] = hashlib.sha256(continut).hexdigest()
                    if nume.endswith('.so'):
                        arh = date['arhitectura']
                        clasa, masina = (2, 183) if arh == 'aarch64' else (1, 8 if arh == 'mips32el' else 40)
                        if (continut[:4] != b'\x7fELF' or len(continut) < 20 or
                                continut[4:6] != bytes((clasa, 1)) or
                                int.from_bytes(continut[18:20], 'little') != masina):
                            raise ValueError(_('Bibliotecile IPAudioPro au altă arhitectură.'))
    if (control.get('Package'), control.get('Version'), control.get('Architecture')) != (
            PACHET, VERSIUNE, date['arhitectura']) or 'libpython3.14-1.0' not in control.get('Depends', ''):
        raise ValueError(_('Pachetul IPAudioPro are altă versiune, arhitectură sau ABI Python.'))
    for nume in ('plugin.py', 'IPAudioProBase.so', 'eIPaudioPro.so', '_eIPaudioPro.so'):
        if DIRECTOR_PLUGIN + '/' + nume not in fisiere:
            raise ValueError(_('Pachetului IPAudioPro îi lipsesc componente obligatorii.'))
    return fisiere


def verificaComponente(manifest, radacina='/'):
    """Compara tot pluginul cu acelasi original; configuratia personala nu se citeste."""
    probleme = []
    for nume, sha in manifest.items():
        if nume == CONFIGURATIE:
            continue
        cale = os.path.join(radacina, nume)
        if os.path.islink(cale) or not os.path.isfile(cale):
            probleme.append(_('Componentă IPAudioPro lipsă: %s') % nume)
        else:
            with open(cale, 'rb') as f:
                if hashlib.file_digest(f, 'sha256').hexdigest() != sha:
                    probleme.append(_('Componentă IPAudioPro din altă versiune sau ABI: %s') % nume)
    baza = os.path.join(radacina, DIRECTOR_PLUGIN)
    for dosar, directoare, nume_fisiere in os.walk(baza, followlinks=False):
        for nume in directoare + nume_fisiere:
            cale = os.path.join(dosar, nume)
            relativ = os.path.relpath(cale, radacina).replace(os.sep, '/')
            # Bytecode-ul generat din sursele originale nu este o componenta oficiala diferita.
            cache = (nume.endswith('.pyc') and '__pycache__' in cale.split(os.sep) and
                     os.path.join(os.path.dirname(dosar), nume.split('.')[0] + '.py') in
                     [os.path.join(radacina, n) for n in manifest])
            if os.path.islink(cale) or (relativ not in manifest and not cache and
                                      nume.endswith(('.py', '.pyc', '.pyo', '.so'))):
                probleme.append(_('Fișier IPAudioPro rezidual dintr-o instalare veche: %s') % relativ)
    return probleme


def _scrieDurabil(cale, date):
    os.makedirs(os.path.dirname(cale), exist_ok=True)
    fd, temporar = tempfile.mkstemp(prefix='.hds-ipaudio-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'wb') as f:
            if os.path.isfile(cale):
                os.chmod(temporar, os.stat(cale).st_mode & 0o777)
            f.write(date)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporar, cale)
        _sincronizeaza(os.path.dirname(cale))
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)


def _sincronizeaza(dosar):
    if os.name != 'nt':
        fd = os.open(dosar, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _sincronizeazaArbore(dosar, prefix=None):
    for baza, directoare, fisiere in os.walk(dosar, topdown=False, followlinks=False):
        for nume in fisiere:
            cale = os.path.join(baza, nume)
            if not os.path.islink(cale) and (prefix is None or nume.startswith(prefix)):
                with open(cale, 'r+b' if os.name == 'nt' else 'rb') as f:
                    os.fsync(f.fileno())
        _sincronizeaza(baza)


def _strofe(date):
    return [s for s in re.split(b'\n[ \t]*\n', date) if s.strip()]


def _proprie(strofa):
    return b'Package: ' + PACHET.encode() in strofa.splitlines()


class Tranzactie:
    """Opkg ramane proprietarul instalarii; copia veche rezista inclusiv opririi procesului.

    Apelantul tine obiectul de la pregateste pana la incheie si nu reincarca pluginuri intre ele.
    La o intrerupere, urmatoarea pregatire recupereaza copia, inaintea unei noi scrieri opkg.
    """
    def __init__(self, radacina='/', status='var/lib/opkg/status', info='var/lib/opkg/info'):
        self.radacina = os.path.abspath(radacina)
        self.plugin = os.path.join(self.radacina, DIRECTOR_PLUGIN)
        self.dosar = os.path.join(os.path.dirname(self.plugin), '.hds-ipaudio-tranzactie')
        self.status = os.path.abspath(os.path.join(self.radacina, status.lstrip('/')))
        self.info = os.path.abspath(os.path.join(self.radacina, info.lstrip('/')))
        self.zavor = None

    def _caleSigura(self, cale):
        if os.path.commonpath((self.radacina, cale)) != self.radacina:
            raise ValueError(_('Calea instalării IPAudioPro nu este validă.'))
        while cale != self.radacina:
            if os.path.islink(cale):
                raise ValueError(_('Instalarea IPAudioPro conține o legătură simbolică neașteptată.'))
            parinte = os.path.dirname(cale)
            if parinte == cale:
                raise ValueError(_('Calea instalării IPAudioPro nu este validă.'))
            cale = parinte

    def _ia(self):
        if self.zavor is not None:
            raise ValueError(_('Tranzacția IPAudioPro este deja pregătită.'))
        for cale in (self.plugin, self.dosar, self.status, self.info,
                     os.path.join(self.radacina, CONFIGURATIE)):
            self._caleSigura(cale)
        os.makedirs(os.path.dirname(self.plugin), exist_ok=True)
        self.zavor = open(self.dosar + '.lock', 'a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.zavor.seek(0)
                self.zavor.write(b'0')
                self.zavor.flush()
                self.zavor.seek(0)
                msvcrt.locking(self.zavor.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.zavor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.inchide()
            raise ValueError(_('O altă instalare IPAudioPro este în curs.'))

    def inchide(self):
        if self.zavor is not None:
            self.zavor.close()
            self.zavor = None

    def _salveaza(self, nume, date):
        _scrieDurabil(os.path.join(self.dosar, nume), date)

    def _configuratia(self):
        copie = os.path.join(self.dosar, 'configuratie')
        if os.path.isfile(copie):
            destinatie = os.path.join(self.radacina, CONFIGURATIE)
            # Copie opaca, fara JSON, jurnalizare sau interpretarea datelor personale.
            with open(copie, 'rb') as f:
                _scrieDurabil(destinatie, f.read())
            shutil.copystat(copie, destinatie)

    def _revino(self):
        jurnal = os.path.join(self.dosar, 'stare.json')
        if not os.path.exists(jurnal):
            return False
        with open(jurnal, encoding='utf-8') as f:
            stare = json.load(f)
        if stare['faza'] == 'gata':
            shutil.rmtree(self.dosar)
            return False
        copie = os.path.join(self.dosar, 'plugin')
        # Jurnalul se scrie INAINTE de mutare; daca mutarea nu s-a facut, originalul este inca la loc.
        if os.path.isdir(copie) or not stare['avea_plugin']:
            if os.path.exists(self.plugin):
                shutil.rmtree(self.plugin)
            if os.path.isdir(copie):
                # Copia ramane pana la terminarea tuturor restaurarilor, deci revenirea se poate relua.
                shutil.copytree(copie, self.plugin, symlinks=True)
        self._configuratia()
        if not stare['avea_config']:
            cale = os.path.join(self.radacina, CONFIGURATIE)
            if os.path.exists(cale):
                os.unlink(cale)
        with open(os.path.join(self.dosar, 'status'), 'rb') as f:
            veche = f.read()
        actual = b''
        if os.path.isfile(self.status):
            with open(self.status, 'rb') as f:
                actual = f.read()
        strofe = [s for s in _strofe(actual) if not _proprie(s)] + _strofe(veche)
        _scrieDurabil(self.status, b'\n\n'.join(strofe) + (b'\n\n' if strofe else b''))
        os.makedirs(self.info, exist_ok=True)
        for nume in os.listdir(self.info):
            if nume.startswith(PACHET + '.'):
                os.unlink(os.path.join(self.info, nume))
        for nume in os.listdir(os.path.join(self.dosar, 'info')):
            shutil.copy2(os.path.join(self.dosar, 'info', nume), self.info)
        if os.path.isdir(self.plugin):
            _sincronizeazaArbore(self.plugin)
        _sincronizeazaArbore(self.info, PACHET + '.')
        _sincronizeaza(os.path.dirname(self.status))
        # Revenirea este deja durabila. O intrerupere a curateniei nu trebuie sa reaplice o copie pe jumatate stearsa.
        self._salveaza('stare.json', b'{"faza": "gata"}')
        shutil.rmtree(self.dosar)
        _sincronizeaza(os.path.dirname(self.plugin))
        return True

    def recupereaza(self):
        self._ia()
        try:
            return self._revino()
        finally:
            self.inchide()

    def pregateste(self, cale, date, arhitecturi, versiune=None):
        if date['arhitectura'] not in arhitecturi:
            raise ValueError(_('Pachetul IPAudioPro nu corespunde arhitecturii receptorului.'))
        self.manifest = componente(cale, date, versiune)
        self.arhitectura = date['arhitectura']
        self._ia()
        try:
            self._revino()
            # Un dosar fara jurnal a fost intrerupt in pregatire, inainte de prima mutare.
            if os.path.isdir(self.dosar):
                shutil.rmtree(self.dosar)
            os.makedirs(os.path.join(self.dosar, 'info'))
            config = os.path.join(self.radacina, CONFIGURATIE)
            if os.path.isfile(config):
                shutil.copy2(config, os.path.join(self.dosar, 'configuratie'))
            actual = b''
            if os.path.isfile(self.status):
                with open(self.status, 'rb') as f:
                    actual = f.read()
            self._salveaza('status', b'\n\n'.join(s for s in _strofe(actual) if _proprie(s)))
            if os.path.isdir(self.info):
                for nume in os.listdir(self.info):
                    if nume.startswith(PACHET + '.'):
                        self._caleSigura(os.path.join(self.info, nume))
                        shutil.copy2(os.path.join(self.info, nume), os.path.join(self.dosar, 'info', nume))
            stare = {'faza': 'instalare', 'avea_plugin': os.path.isdir(self.plugin),
                     'avea_config': os.path.isfile(config)}
            _sincronizeazaArbore(self.dosar)
            self._salveaza('stare.json', json.dumps(stare).encode())
            if stare['avea_plugin']:
                os.rename(self.plugin, os.path.join(self.dosar, 'plugin'))
                _sincronizeaza(self.dosar)
                _sincronizeaza(os.path.dirname(self.plugin))
            return self
        except BaseException:
            self.inchide()
            raise

    def incheie(self, cod):
        if self.zavor is None:
            raise ValueError(_('Tranzacția IPAudioPro nu este pregătită.'))
        try:
            probleme = verificaComponente(self.manifest, self.radacina) if cod == 0 else []
            if cod == 0:
                with open(self.status, 'rb') as f:
                    stari = [s for s in _strofe(f.read()) if _proprie(s)]
                if len(stari) != 1 or b'Status: install ok installed' not in stari[0].splitlines() or \
                        b'Version: ' + VERSIUNE.encode() not in stari[0].splitlines() or \
                        b'Architecture: ' + self.arhitectura.encode() not in stari[0].splitlines():
                    probleme.append(_('Opkg nu confirmă instalarea completă a IPAudioPro.'))
            if cod != 0 or probleme:
                self._revino()
                raise ValueError('\n'.join(probleme) or _('Instalarea IPAudioPro a eșuat. Copia anterioară a fost restaurată.'))
            self._configuratia()
            _sincronizeazaArbore(self.plugin)
            _sincronizeazaArbore(self.info, PACHET + '.')
            with open(self.status, 'r+b' if os.name == 'nt' else 'rb') as f:
                os.fsync(f.fileno())
            _sincronizeaza(os.path.dirname(self.status))
            self._salveaza('stare.json', b'{"faza": "gata"}')
            shutil.rmtree(self.dosar)
            return True
        except BaseException:
            # Inclusiv o eroare I/O la verificare/configuratie revine la copia anterioara.
            # Daca restaurarea esueaza, jurnalul si copia raman pentru recupereaza().
            if os.path.isfile(os.path.join(self.dosar, 'stare.json')):
                self._revino()
            raise
        finally:
            self.inchide()
