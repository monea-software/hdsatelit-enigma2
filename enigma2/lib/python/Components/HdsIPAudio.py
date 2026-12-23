# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Install the author's unmodified IPAudioPro package on demand for TV and web.

The package is never redistributed. User playlist imports are separate from
installation and leave plugin code and the native example untouched.
"""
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
COMPONENTE_OBLIGATORII = ('plugin.py', 'IPAudioProBase.so', 'eIPaudioPro.so', '_eIPaudioPro.so')
CONFIGURATIE = 'etc/enigma2/IPAudioPro.json'


def _(text):
    return getattr(builtins, '_', lambda t: t)(text)

PACHET = 'enigma2-plugin-extensions-ipaudiopro'
DEPENDINTE = 'enigma2-plugin-extensions-ipaudio-dependinte'
SURSA = 'IPAudioPro (autor)'
REV = '19fa20f7efb2df7a8b44b9cc4d74b4742d072ff4'
VERSIUNE = '2.5'
BAZA = 'https://raw.githubusercontent.com/zKhadiri/IPAudioPro-Releases-/' + REV
# Official py3.14 / FFmpeg9 packages, verified on 05.12.2026 (2.5; on 02.12 the author rebuilt the repository and 2.0 no longer
# exists, its address returned 404). 2.5 requires eNavigation::instance from enigma2 (lib/nav/core.h). Not republished in the feed.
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


_PROC = "/proc"


def _pcmPlus():
    """Only trust playback devices owned by the standalone engine."""
    from glob import iglob
    for path in iglob(os.path.join(_PROC, "asound/card[0-9]*/pcm*p/sub*/status")):
        try:
            with open(path, encoding="ascii") as status:
                fields = dict(line.replace(":", " ").split() for line in status
                              if line.startswith(("state:", "owner_pid", "hw_ptr")))
            pid = int(fields["owner_pid"])
            exe = os.readlink(os.path.join(_PROC, str(pid), "exe"))
            if os.path.basename(exe) == "ipa_core":
                return (pid, path), fields["state"], int(fields["hw_ptr"])
        except (OSError, KeyError, ValueError):
            continue


class _PornirePlus:
    """Check PCM progress while the player screen reports startup success."""

    def __init__(self, label):
        from enigma import eTimer
        self.label = label
        self.timer = eTimer()
        self.writing = False
        self.station = None
        self.pointer = None

    def show(self):
        if self.check in self.timer.callback:
            return
        self.timer.callback.append(self.check)
        self.label.onChanged.append(self.changed)
        self.changed()

    def hide(self):
        if self.check not in self.timer.callback:
            return
        self.timer.stop()
        self.timer.callback.remove(self.check)
        if self.changed in self.label.onChanged:
            self.label.onChanged.remove(self.changed)
        if self.station is not None:
            self.display(self.original)
        self.station = None

    def display(self, text):
        if self.label.getText() != text:
            self.writing = True
            try:
                self.label.setText(text)
            finally:
                self.writing = False

    def changed(self):
        if self.writing:
            return
        self.original = self.label.getText()
        if isinstance(self.original, str) and self.original.startswith("Playing "):
            self.check()
        else:
            self.timer.stop()
            self.station = None

    def check(self):
        from time import monotonic
        self.timer.stop()
        now = monotonic()
        # Buffer percentages and bitrate updates must not reset the deadline.
        station = self.original.partition(" | ")[0]
        if station != self.station:
            self.station = station
            self.start = now
            self.owner = None
            self.confirmed = False
        pcm = _pcmPlus()
        if pcm is None:
            if self.owner is None:
                # The engine may open ALSA just after the first status update.
                # Leave other players alone when ownership cannot be established.
                if now - self.start < 2:
                    self.timer.start(500, True)
                return
        else:
            owner, state, pointer = pcm
            if self.owner != owner or (self.confirmed and state != "RUNNING"):
                self.owner = owner
                self.start = now
                self.confirmed = False
            elif state == "RUNNING" and (self.confirmed or pointer != self.pointer):
                self.confirmed = True
                self.display(self.original)
                return
            self.pointer = pointer
        if now - self.start < 10:
            self.display(_("Se așteaptă sunetul…"))
            self.timer.start(500, True)
        else:
            self.display(_("Sunetul nu a pornit. Încearcă altă sursă."))
            # A reconnect can close the device before opening a new one.
            self.timer.start(2000, True)


def urmarestePornireaPlus(screen):
    label = screen.get("status_text")
    if isinstance(getattr(label, "onChanged", None), list) and hasattr(label, "getText") and hasattr(label, "setText"):
        monitor = _PornirePlus(label)
        screen.onShow.append(monitor.show)
        screen.onHide.append(monitor.hide)
        screen.onClose.append(monitor.hide)


def oferta(arh):
    folder, sha, marime = PACHETE[arh]
    nume = '%s_%s_%s_py3.14_ff9.0.ipk' % (PACHET, VERSIUNE, arh)
    return {'arhitectura': arh, 'sha256': sha, 'marime': marime,
            'url': BAZA + '/v' + VERSIUNE + '/python3.14/' + folder + '/' + nume}


def _lipsescFisiere(p, radacina):
    # A stale opkg inventory can outlive the entire plugin directory.
    if p.stare_instalare != 'installed' or p.destinatie:
        return False
    dosar = os.path.join(radacina, DIRECTOR_PLUGIN)
    if not os.path.isdir(dosar):
        return True
    # Only the pinned version has a known set of mandatory files.
    return p.versiune_instalata == VERSIUNE and any(
        not os.path.isfile(os.path.join(dosar, n)) for n in COMPONENTE_OBLIGATORII)


def completeazaCatalog(catalog, fabrica, radacina='/', versiune=None):
    """Local catalog, no network requests; same entry on receiver and /extensions."""
    if tuple((versiune or sys.version_info)[:2]) != (3, 14):
        return
    if not os.path.exists(os.path.join(radacina, 'usr/lib/libavcodec.so.63')):
        return
    arh = [a for a in catalog.configurare.arhitecturi if a in PACHETE]
    if not arh:
        return
    arh = max(arh, key=lambda a: catalog.configurare.arhitecturi[a])
    p = catalog._toate.get(PACHET)
    if p is not None and _lipsescFisiere(p, radacina):
        # Keep the local record, without inheriting an unrelated feed's ABI or filename.
        vechi, p = p, fabrica(PACHET)
        p.versiune_instalata, p.dosar_plugin = vechi.versiune_instalata, vechi.dosar_plugin
        p.stare_instalare = 'missing-files'
    elif p is not None and (p.instalat or p.disponibil):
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
    """Run on worker. TLS, revision and SHA fixed; no execution of installer.sh."""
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
    """IPK manifest fixed, no execution or import of author's libraries."""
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
    for nume in COMPONENTE_OBLIGATORII:
        if DIRECTOR_PLUGIN + '/' + nume not in fisiere:
            raise ValueError(_('Pachetului IPAudioPro îi lipsesc componente obligatorii.'))
    return fisiere


def verificaComponente(manifest, radacina='/'):
    """Compares the entire plugin with the same original; personal configuration is not read."""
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
            # Bytecode generated from original sources is not a different official component.
            cache = (nume.endswith('.pyc') and '__pycache__' in cale.split(os.sep) and
                     os.path.join(os.path.dirname(dosar), nume.split('.')[0] + '.py') in
                     [os.path.join(radacina, n) for n in manifest])
            if os.path.islink(cale) or (relativ not in manifest and not cache and
                                      nume.endswith(('.py', '.pyc', '.pyo', '.so'))):
                probleme.append(_('Fișier IPAudioPro rezidual dintr-o instalare veche: %s') % relativ)
    return probleme


def _scrieDurabil(cale, date, original=None):
    os.makedirs(os.path.dirname(cale), exist_ok=True)
    fd, temporar = tempfile.mkstemp(prefix='.hds-ipaudio-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'wb') as f:
            if os.path.isfile(cale):
                os.chmod(temporar, os.stat(cale).st_mode & 0o777)
            f.write(date)
            f.flush()
            os.fsync(f.fileno())
        if original is not None:
            # A new upload may have arrived while we were writing the backup.
            if os.path.islink(cale) or not os.path.isfile(cale):
                raise OSError('playlist replaced')
            with open(cale, 'rb') as f:
                if f.read() != original:
                    raise OSError('playlist changed')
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


def _cheiUnice(perechi):
    date = dict(perechi)
    if len(date) != len(perechi):
        raise ValueError('duplicate playlist key')
    return date


def _listaUtilizator(original):
    """Return the native document and whether it came from a flat user list."""
    date = json.loads(original, object_pairs_hook=_cheiUnice)
    if not isinstance(date, dict) or ('Playlist' in date) == ('playlist' in date):
        raise ValueError('ambiguous playlist')
    if 'Playlist' in date:
        return date, False
    randuri = date.pop('playlist')
    if not isinstance(randuri, list) or not randuri:
        raise ValueError('empty playlist')
    for rand in randuri:
        if not isinstance(rand, dict) or not all(isinstance(rand.get(k), str) and rand[k].strip()
                                                for k in ('channel', 'url')):
            raise ValueError('incomplete playlist entry')
        for cheie in ('name', 'display_name'):
            if not isinstance(rand.get(cheie), str) or not rand[cheie].strip():
                rand[cheie] = rand['channel']
    date['Playlist'] = {'streams': randuri}
    return date, True


def importaLista():
    """Convert user uploads before the first plugin read, keeping each original once."""
    cale = os.path.join('/', CONFIGURATIE)
    if os.path.islink(cale) or not os.path.isfile(cale):
        return
    with open(cale, 'rb') as f:
        original = f.read()
    date, schimbat = _listaUtilizator(original)
    if not schimbat:
        return
    continut = (json.dumps(date, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
    copie = cale + '.' + hashlib.sha256(original).hexdigest() + '.bak'
    if not os.path.lexists(copie):
        _scrieDurabil(copie, original)
    elif os.path.islink(copie) or not os.path.isfile(copie):
        raise OSError('invalid playlist backup')
    else:
        with open(copie, 'rb') as f:
            if f.read() != original:
                raise OSError('playlist backup mismatch')
    _scrieDurabil(cale, continut, original=original)


def diagnosticLive(numar):
    """Sample one 1-based playlist entry on explicit request, outside the UI thread."""
    import subprocess
    necunoscut = {'status': 'unknown'}
    try:
        if numar < 1:
            return necunoscut
        with open(os.path.join('/', CONFIGURATIE), 'rb') as f:
            date, _ = _listaUtilizator(f.read())
        url = date['Playlist']['streams'][numar - 1]['url']
        if not isinstance(url, str) or not url.lower().startswith(('http://', 'https://')):
            return necunoscut
        # Receiver builds can omit the null muxer. Use the same discard device as the live probe.
        iesire = ['alsa', 'null'] if sys.platform.startswith('linux') else ['null', '-']
        rezultat = subprocess.run(
            ['ffmpeg', '-hide_banner', '-nostdin', '-nostats', '-v', 'info',
             '-protocol_whitelist', 'http,https,tcp,tls,crypto', '-i', url, '-t', '5',
             '-map', '0:a:0', '-vn', '-af', 'volumedetect', '-f', *iesire],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors='replace', timeout=18)
        if rezultat.returncode == 0:
            niveluri = re.findall(r'^\[Parsed_volumedetect_\d+ @ [^\]\n]+\] max_volume:\s*(-?\d+(?:\.\d+)?) dB\s*$',
                                  rezultat.stderr, re.MULTILINE)
            if niveluri:
                # The filter can restart on a format change. Check the loudest peak.
                varf = max(map(float, niveluri))
                return {'status': 'silent' if varf <= -91 else 'signal', 'max_db': varf}
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError, subprocess.SubprocessError):
        pass
    return necunoscut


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


def _dependinteInstalate(strofe):
    # Older audio metapackages did not pull in alsa-utils. Check the actual
    # installed set against the r2 recipe, even if the helper is present.
    necesare = {b'Package: ' + nume.encode() for nume in (
        DEPENDINTE, 'alsa-plugins', 'alsa-utils', 'ffmpeg', 'python3-core', 'python3-cryptography')}
    for strofa in strofe:
        nume = strofa.partition(b'\n')[0]
        if nume in necesare and b'Status: install ok installed' in strofa.splitlines():
            necesare.remove(nume)
    return not necesare


class Tranzactie:
    """Opkg remains the owner of the installation; the old copy survives even process shutdown.

    The caller holds the object from prepare to finish and does not reload plugins between
    them. On an interruption, the next prepare recovers the copy, before a new opkg write.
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
            # Opaque copy, no JSON, logging, or interpretation of personal data.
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
        # Log is written BEFORE moving; if the move was not done, the original is still in place.
        if os.path.isdir(copie) or not stare['avea_plugin']:
            if os.path.exists(self.plugin):
                shutil.rmtree(self.plugin)
            if os.path.isdir(copie):
                # The copy remains until all restorations are finished, so rollback can be resumed.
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
        # Rollback is already durable. An interruption of cleanup must not re-apply a half-deleted copy.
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
            # A folder without a log was interrupted during preparation, before the first move.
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
            strofe = _strofe(actual)
            self.dependinteInstalate = _dependinteInstalate(strofe)
            self._salveaza('status', b'\n\n'.join(s for s in strofe if _proprie(s)))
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
            # Including an I/O error during verification/configuration reverts to the previous
            # copy. If restoration fails, the log and copy remain for recover().
            if os.path.isfile(os.path.join(self.dosar, 'stare.json')):
                self._revino()
            raise
        finally:
            self.inchide()


ASCUNSE_IPAUDIOPLUS = '/etc/enigma2/ipaudioplus_ascunse.json'


def pregatesteListePlus():
    """Register the shared TV/web choice only when IPAudioPlus is imported."""
    from Components.config import ConfigYesNo, config
    from Components.SystemInfo import SystemInfo
    if hasattr(config.usage, 'hds_ipaudioplus_ascunde'):
        return
    el = config.usage.hds_ipaudioplus_ascunde = ConfigYesNo(default=False)
    SystemInfo['HdsIPAudioPlus'] = True
    # Keep the choice made with the old local helper. An explicit No takes
    # precedence on subsequent boots, even if its JSON file is still there.
    if os.path.isfile(ASCUNSE_IPAUDIOPLUS):
        el.save_forced = True
        if el.saved_value is None:
            try:
                with open(ASCUNSE_IPAUDIOPLUS, encoding='utf-8') as f:
                    names = json.load(f).get('ascunse')
                if isinstance(names, list) and any(isinstance(n, str) and n.strip() for n in names):
                    el.value = True
                    el.save()
            except (OSError, ValueError, AttributeError):
                pass
    el.addNotifier(_ListePlus(), initial_call=el.value)


class _ListePlus:
    """Filter bundled lists in memory, including entries rebuilt by the loader."""
    def __init__(self):
        self.saved = None

    def __call__(self, el):
        if bool(el.value) == (self.saved is not None):
            return
        try:
            from Plugins.Extensions.IPAudioPlus import channel_loader as loader
            if el.value:
                defaults = getattr(loader, 'DEFAULT_SERVERS', None)
                original = getattr(loader, 'load_all_servers', None)
                if not isinstance(defaults, list) or not callable(original):
                    return
                def bundled_name(server):
                    if not isinstance(server, dict) or server.get('is_paid') or server.get('is_user'):
                        return None
                    name = server.get('name')
                    return name if isinstance(name, str) and name else None

                names = {bundled_name(s) for s in defaults}
                names.discard(None)
                if not names:
                    return

                def filtered(*args, **kwargs):
                    result = original(*args, **kwargs)
                    if self.saved is not None and isinstance(result, list):
                        return [s for s in result if bundled_name(s) not in names]
                    return result

                self.saved = (defaults[:], original)
                defaults[:] = [s for s in defaults if bundled_name(s) not in names]
                self._bind(loader, original, filtered)
            else:
                defaults, original = self.saved
                self.saved = None
                loader.DEFAULT_SERVERS[:] = defaults
                self._bind(loader, loader.load_all_servers, original)
            if callable(getattr(loader, 'trigger_reload', None)):
                loader.trigger_reload()
        except Exception as exc:
            print('[HdsIPAudio] IPAudioPlus lists:', exc)

    @staticmethod
    def _bind(loader, previous, current):
        # A screen opened before the change may have imported the function by name.
        loader.load_all_servers = current
        for name, module in tuple(sys.modules.items()):
            if name.startswith('Plugins.Extensions.IPAudioPlus.') and module is not None and module is not loader:
                if vars(module).get('load_all_servers') is previous:
                    module.load_all_servers = current


if __name__ == '__main__':
    # Local support CLI: HdsIPAudio.py 6. Never emit a URL or raw player diagnostics.
    print(json.dumps(diagnosticLive(int(sys.argv[1])) if len(sys.argv) == 2 and sys.argv[1].isdecimal()
                     else {'status': 'unknown'}))
