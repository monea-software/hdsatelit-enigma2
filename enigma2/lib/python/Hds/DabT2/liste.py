# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Frequency lists for HdsDab ('dab' type) and HdsT2mi ('t2' type). Made by hdsatelit.com.

Sources, in order of priority (first wins on same key): manual
    /etc/enigma2/<plugin>/manual.json written by user, scanned
    /etc/enigma2/<plugin>/scanate.json written after detector, downloaded
    /etc/enigma2/<plugin>/frecvente.json updated from stb.hdsatelit.com, embedded
    <plugin>/date/frecvente.json came with the package. Along with
the list, servicii.json is downloaded (stations learned on the test receiver, on feeds), written to
/etc/enigma2/<plugin>/servicii-stb.json: buchete.py uses it only for feeds that the receiver catches and only
where the receiver hasn't learned the stations itself.

Addresses: https://stb.hdsatelit.com/receiver/{dab,t2mi}/ (URL_IMPLICIT); if stb does not provide a good list, the old
address on www.hdsatelit.com (URL_REZERVA), which also points to stb. Daily download (Daily) works only with the
setting "Get DAB+ and DVB-T2 lists from stb.hdsatelit.com every day" turned on (config.plugins.hdscomun.liste_zilnic,
off by default); the "Update list" button downloads anytime, manually.
All have the same format (version, updated, transponders[feeds]).

Key of a feed: position + frequency (2 MHz tolerance) + pol + is_id + pid + ip + port (dab edi) or plp (t2).
is_id enters the key: on 5.0W the same 12564 V carries two different multistream streams.

The download (download) is blocking and must be called from a separate thread or from the engine process, never from
the main thread enigma2. Do not throw exceptions: return (ok, message).

Download verification:
  - HTTPS with verified certificate (default ssl context), 10s timeout, at most 1 MB, valid JSON,
    known format version, each transponder and feed verified; bad entries are skipped, file without
    any good feed is rejected; atomic write (temporary file + fsync + os.replace).
  - sha256 sum published alongside (<url>.sha256, 64 hex characters). 'Mandatory' mode (default: stb always publishes
    the sum): without it the list is not received; 'daca_exista': if the .sha256 file exists it must match; 'no'. Why only
    sha256:
    catches files that are truncated, corrupted in transit, or an old buffer memory that provides a new list with an
    old sum (or vice versa). Does NOT protect against someone controlling the server, because they would change both files.
    A real signature (Ed25519) requires a foreign library on the receiver, and an HMAC with a key in the plugin
    protects nothing (the key is public in the package). Verified HTTPS covers the path; sha256 covers integrity.
"""
import errno
import hashlib
import json
import os
import sys
import tempfile

try:
    from . import compat                 # from the common package (enigma2)
except (ImportError, ValueError):
    import compat                        # run as a standalone module (detector, probes)



def _(text):
    """Translation of messages upon use; PC tools keep the source."""
    try:
        from builtins import _ as translate
    except ImportError:
        return text
    return translate(text)

TIPURI = ('dab', 't2')
FORMAT_MAX = 1
MARIME_MAX = 1024 * 1024
TIMP_DESCARCARE = 10.0
TOLERANTA_KHZ = 2000

URL_IMPLICIT = {'dab': 'https://stb.hdsatelit.com/receptor/dab/frecvente.json',
                't2': 'https://stb.hdsatelit.com/receptor/t2mi/frecvente.json'}
# address from up to 0.2.1; the site redirects it to stb (301), so it remains good if stb cannot be reached directly.
URL_REZERVA = {'dab': 'https://www.hdsatelit.com/receptor/dab/frecvente.json',
               't2': 'https://www.hdsatelit.com/receptor/t2mi/frecvente.json'}
MARIME_SERVICII_MAX = 2 * 1024 * 1024
FISIER_SERVICII_STB = 'servicii-stb.json'          # same name as buchete.FISIER_SERVICII_STB
DIR_IMPLICIT = {'dab': '/etc/enigma2/hdsdab', 't2': '/etc/enigma2/hdst2mi'}
# t2: t2mi (DVB-T2 via T2-MI) and abertis (an entire terrestrial TS in the payload of a private PID, without T2-MI:
# Spanish distribution streams on 30W; unpacked by t2mi_decap -A).
FEL = {'dab': ('edi', 'ts2na', 'ts2na12', 'tsniv2ni'), 't2': ('t2mi', 'abertis')}
PRIORITATE = ('manual', 'scanat', 'descarcat', 'incorporat')
FISIER = {'manual': 'manual.json', 'scanat': 'scanate.json', 'descarcat': 'frecvente.json'}
POLARIZARI = ('H', 'V', 'L', 'R')


def _jurnal(msg):
    try:
        with open('/tmp/hdsdabt2.log', 'a') as f:
            f.write('liste: %s\n' % msg)
    except Exception:
        pass


def _int(v, mn, mx):
    return isinstance(v, int) and not isinstance(v, bool) and mn <= v <= mx


def _nativ(x):
    """JSON brought to the native text of each Python (on 2.7 json gives unicode; enigma2 and gettext use UTF-8 bytes, and
    the mix gives UnicodeDecodeError). On Python 3 it changes nothing."""
    if isinstance(x, dict):
        return dict((_nativ(k), _nativ(v)) for k, v in x.items())
    if isinstance(x, list):
        return [_nativ(v) for v in x]
    return compat.text_nativ(x)


def _ip_ok(ip):
    if not compat.e_text(ip) or len(ip) > 45:
        return False
    p = ip.split('.')
    if len(p) == 4:
        return all(x.isdigit() and len(x) <= 3 and int(x) <= 255 for x in p)
    return ':' in ip and all(c in '0123456789abcdefABCDEF:' for c in ip)


def _text(v, n=120):
    return compat.e_text(v) and len(v) <= n


# ---------------------------------------------------------------- verification
def verifica_feed(f, tip=None):
    if not isinstance(f, dict):
        return None
    t = f.get('tip')
    if t not in TIPURI or (tip and t != tip):
        return None
    if f.get('fel') not in FEL[t] or not _int(f.get('pid'), 0, 8191):
        return None
    if not _text(f.get('id'), 80) or not f['id'] or not _text(f.get('nume', ''), 120):
        return None
    if f['fel'] == 'edi' and not (_ip_ok(f.get('ip')) and _int(f.get('port'), 1, 65535)):
        return None
    if t == 't2' and f.get('plp') is not None and not _int(f.get('plp'), 0, 255):
        return None
    return f


def verifica_transponder(t, tip=None):
    """-> cleaned transponder (only good feeds of the requested type) or None."""
    if not isinstance(t, dict):
        return None
    if not (_int(t.get('pozitie'), 0, 3599) and _int(t.get('frecventa'), 2000000, 40000000)
            and t.get('pol') in POLARIZARI and _int(t.get('sr'), 100000, 100000000)):
        return None
    if t.get('is_id') is not None and not _int(t.get('is_id'), 0, 255):
        return None
    if t.get('pls_cod') is not None and not _int(t.get('pls_cod'), 0, 262143):
        return None
    if t.get('pls_mod') not in (None, 'root', 'gold', 'combo'):
        return None
    if t.get('sistem', 'DVB-S') not in ('DVB-S', 'DVB-S2', 'DVB-S2X'):
        return None
    feeduri = t.get('feeduri')
    if not isinstance(feeduri, list):
        return None
    bune = [f for f in feeduri if verifica_feed(f, tip)]
    if not bune:
        return None
    c = dict(t)
    c['feeduri'] = bune
    return c


def verifica_lista(date, tip=None):
    """-> (cleaned list or None, message)."""
    if not isinstance(date, dict):
        return None, _('nu e obiect JSON')
    v = date.get('versiune')
    if not _int(v, 1, 1000000):
        return None, _('lipseste versiunea')
    if v > FORMAT_MAX:
        return None, _('format %d necunoscut (stiu pana la %d)') % (v, FORMAT_MAX)
    tp = date.get('transpondere')
    if not isinstance(tp, list):
        return None, _('lipsesc transponderele')
    bune = [x for x in (verifica_transponder(t, tip) for t in tp) if x]
    n_total = sum(len(t.get('feeduri') or []) for t in tp if isinstance(t, dict) and isinstance(t.get('feeduri'), list))
    n_bune = sum(len(t['feeduri']) for t in bune)
    act = date.get('actualizat') if _text(date.get('actualizat'), 32) else ''
    return ({'versiune': v, 'actualizat': act, 'transpondere': bune},
            _('%d feed-uri bune din %d') % (n_bune, n_total))


# ---------------------------------------------------------------- files
def citeste_json(cale, tip=None):
    """Reads and verifies a local list; missing or corrupted file -> None (written to log)."""
    try:
        if os.path.getsize(cale) > MARIME_MAX:
            _jurnal('%s prea mare' % cale)
            return None
        with open(cale, 'rb') as f:
            date = _nativ(json.loads(f.read().decode('utf-8')))
    except (IOError, OSError) as e:           # FileNotFoundError does not exist on Python 2.7
        if getattr(e, 'errno', None) != errno.ENOENT:
            _jurnal('%s stricat: %s' % (cale, e))
        return None
    except (ValueError, UnicodeDecodeError) as e:
        _jurnal('%s stricat: %s' % (cale, e))
        return None
    lista, msg = verifica_lista(date, tip)
    if lista is None:
        _jurnal('%s respins: %s' % (cale, msg))
    return lista


def scrie_atomic(cale, octeti):
    d = os.path.dirname(cale) or '.'
    if not os.path.isdir(d):                  # exist_ok does not exist on Python 2.7
        try:
            os.makedirs(d)
        except OSError:
            if not os.path.isdir(d):
                raise
    fd, tmp = tempfile.mkstemp(prefix='.tmp_', dir=d)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(octeti)
            f.flush()
            os.fsync(f.fileno())
        compat.inlocuieste(tmp, cale)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def salveaza_lista(cale, lista):
    if sys.version_info[0] < 3:
        # on 2.7 texts are UTF-8 bytes: ASCII output (with \u) avoids byte/unicode mixing; JSON is the same.
        text = json.dumps(lista, ensure_ascii=True, indent=1) + '\n'
        scrie_atomic(cale, text if isinstance(text, bytes) else text.encode('utf-8'))
    else:
        scrie_atomic(cale, (json.dumps(lista, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))


def cale_incorporata(tip):
    """List came with the code. As a plugin on other images: Extensions/<plugin>/date/frecvente.json (common module stays
    in Plugins/SystemPlugins/HdsComun, so at ../../Extensions/<plugin>/date). In HDSatelit image: next to the module, in
    <type>/date (Hds/DabT2/dab/date, Hds/DabT2/t2/date). It searches next to the module and one level higher (old
    layout, common copied into plugin or engine/), then in the sources on PC."""
    aici = os.path.dirname(os.path.abspath(__file__))
    nume = {'dab': 'HdsDab', 't2': 'HdsT2mi'}[tip]
    for c in (os.path.join(aici, '..', '..', 'Extensions', nume, 'date', 'frecvente.json'),
              os.path.join(aici, tip, 'date', 'frecvente.json'),
              os.path.join(aici, 'date', 'frecvente.json'), os.path.join(aici, '..', 'date', 'frecvente.json')):
        if os.path.isfile(c):
            return os.path.normpath(c)
    return os.path.normpath(os.path.join(aici, '..', 'plugin', nume, 'date', 'frecvente.json'))


# ---------------------------------------------------------------- 0.2.5
# download: text of the last download failed due to the receiver clock (Components/HdsCeasHttps.py), for the
# message on the TV and web (screens.text_actualizare_esuata); it clears at every update()
_ULTIMA_EROARE_CEAS = [None]


def _mesaj_ceas(e):
    """Common text "clock is behind" when certificate fails due to clock, otherwise None. Outside the image (plugin
    on another image, detector) the module is missing: None, the usual message."""
    try:
        from Components import HdsCeasHttps
    except ImportError:
        return None
    try:
        text = HdsCeasHttps.mesaj(e)
    except Exception:
        return None
    if text and _ULTIMA_EROARE_CEAS[0] is None:
        _ULTIMA_EROARE_CEAS[0] = text        # first from update (with "Time is synchronizing now...", when applicable)
    return text


def ultima_eroare_ceas():
    """Text "clock is behind" of the last update, or None."""
    return _ULTIMA_EROARE_CEAS[0]


def _citeste_url(url, timp, limita):
    try:
        from urllib.request import Request, urlopen
    except ImportError:               # Python 2.7
        from urllib2 import Request, urlopen
    cerere = Request(url, headers={'User-Agent': 'hdsatelit-receptor/1', 'Accept-Encoding': 'identity'})
    r = urlopen(cerere, timeout=timp)
    try:                              # on Python 2.7 response is not a context manager: it is closed explicitly.
        antete = getattr(r, 'headers', None) or r.info()
        lung = antete.get('Content-Length')
        if lung and lung.isdigit() and int(lung) > limita:
            raise ValueError('prea mare (%s octeti)' % lung)
        date = r.read(limita + 1)
    finally:
        r.close()
    if len(date) > limita:
        raise ValueError('prea mare (peste %d octeti)' % limita)
    if lung and lung.isdigit() and int(lung) != len(date):
        raise ValueError('taiat pe drum (%d din %s octeti)' % (len(date), lung))
    return date


def _cu_suma(url, timp, limita, sha256, citeste_url):
    """Body from url, verified with <url>.sha256 after sha256 module. -> (body, None) or (None, message)."""
    try:
        corp = citeste_url(url, timp, limita)
    except Exception as e:
        ceas = _mesaj_ceas(e)
        if ceas:
            return None, ceas
        return None, _('descarcare esuata: %s') % (e.__class__.__name__ if not str(e) else e)
    if sha256 != 'nu':
        try:
            suma = citeste_url(url + '.sha256', timp, 512)
            suma = suma.decode('ascii', 'replace').strip().split()[0].lower() if suma.strip() else ''
        except Exception:
            suma = None
        if suma is None:
            if sha256 == 'obligatoriu':
                return None, _('lipseste suma sha256')
        elif len(suma) != 64 or any(c not in '0123456789abcdef' for c in suma):
            return None, _('suma sha256 publicata nu e valida')
        elif hashlib.sha256(corp).hexdigest() != suma:
            return None, _('suma sha256 nu se potriveste')
    return corp, None


def descarca(tip, url=None, director=None, timp=TIMP_DESCARCARE, sha256='obligatoriu', citeste_url=None):
    """Downloads the list and writes it atomically to <directory>/frecvente.json. -> (ok, message). Blocking: separate
    thread. Without url: first stb.hdsatelit.com, then old address from www (if stb doesn't give a good list)."""
    if tip not in TIPURI:
        return False, _('tip necunoscut')
    if url is None:
        ok, mesaj = descarca(tip, URL_IMPLICIT[tip], director, timp, sha256, citeste_url)
        if ok:
            return ok, mesaj
        ok2, mesaj2 = descarca(tip, URL_REZERVA[tip], director, timp, sha256, citeste_url)
        return (ok2, mesaj2) if ok2 else (False, mesaj)
    director = director or DIR_IMPLICIT[tip]
    citeste_url = citeste_url or _citeste_url
    corp, eroare = _cu_suma(url, timp, MARIME_MAX, sha256, citeste_url)
    if corp is None:
        return False, eroare
    try:
        date = _nativ(json.loads(corp.decode('utf-8')))
    except (ValueError, UnicodeDecodeError):
        return False, _('JSON stricat')
    lista, msg = verifica_lista(date, tip)
    if lista is None:
        return False, _('lista respinsa: %s') % msg
    if not lista['transpondere']:
        return False, _('lista fara niciun feed bun (%s)') % msg
    try:
        salveaza_lista(os.path.join(director, FISIER['descarcat']), lista)
    except (IOError, OSError) as e:
        return False, _('scriere esuata: %s') % e
    return True, _('lista din %s: %s') % (lista['actualizat'] or '?', msg)


def url_servicii(url_frecvente):
    """servicii.json stays next to frecvente.json, in the same folder on the server."""
    return url_frecvente.rsplit('/', 1)[0] + '/servicii.json'


def verifica_servicii(date, tip):
    """servicii.json published -> (cleaned feed dictionary or None, message). Format: {version 1, type,
    updated, feeds: {id: {updated, services: [...], key: {...}}}}; feeds without services are skipped."""
    if not isinstance(date, dict) or not _int(date.get('versiune'), 1, FORMAT_MAX):
        return None, _('format necunoscut')
    if date.get('tip') != tip:
        return None, _('alt tip (%s)') % date.get('tip')
    feeduri = date.get('feeduri')
    if not isinstance(feeduri, dict):
        return None, _('lipsesc feed-urile')
    bune = {}
    for fid, d in feeduri.items():
        if not (_text(fid, 80) and fid and isinstance(d, dict) and isinstance(d.get('servicii'), list)
                and d['servicii'] and isinstance(d.get('cheie', {}), dict)):
            continue
        servicii = [s for s in d['servicii'] if isinstance(s, dict) and _int(s.get('sid'), 1, 0xFFFF)
                    and _text(s.get('nume', ''), 120)][:500]
        if servicii:
            bune[fid] = {'actualizat': d.get('actualizat') if _text(d.get('actualizat'), 32) else '',
                         'servicii': servicii, 'cheie': d.get('cheie') or {}}
    return bune, _('%d feed-uri cu posturi din %d') % (len(bune), len(feeduri))


def descarca_servicii(tip, url_frecvente=None, director=None, timp=TIMP_DESCARCARE, sha256='obligatoriu',
                      citeste_url=None):
    """servicii.json next to the list (published stations), written atomically to <directory>/servicii-stb.json. ->
    (ok, message). Blocking: separate thread. Without url: stb, then old address."""
    if tip not in TIPURI:
        return False, _('tip necunoscut')
    if url_frecvente is None:
        ok, mesaj = descarca_servicii(tip, URL_IMPLICIT[tip], director, timp, sha256, citeste_url)
        if ok:
            return ok, mesaj
        ok2, mesaj2 = descarca_servicii(tip, URL_REZERVA[tip], director, timp, sha256, citeste_url)
        return (ok2, mesaj2) if ok2 else (False, mesaj)
    director = director or DIR_IMPLICIT[tip]
    corp, eroare = _cu_suma(url_servicii(url_frecvente), timp, MARIME_SERVICII_MAX, sha256,
                            citeste_url or _citeste_url)
    if corp is None:
        return False, _('posturile: %s') % eroare
    try:
        date = _nativ(json.loads(corp.decode('utf-8')))
    except (ValueError, UnicodeDecodeError):
        return False, _('posturile: JSON stricat')
    feeduri, msg = verifica_servicii(date, tip)
    if feeduri is None:
        return False, _('posturile respinse: %s') % msg
    act = date.get('actualizat') if _text(date.get('actualizat'), 32) else ''
    try:
        salveaza_lista(os.path.join(director, FISIER_SERVICII_STB),
                       {'versiune': 1, 'tip': tip, 'actualizat': act, 'feeduri': feeduri})
    except (IOError, OSError) as e:
        return False, _('posturile: scriere esuata: %s') % e
    return True, _('posturile: %s') % msg


def actualizeaza(tip, director=None, citeste_url=None):
    """List and published stations, with mandatory sha256. -> (ok, message); ok = list arrived (stations may be missing, the
    message says so). Blocking: separate thread."""
    _ULTIMA_EROARE_CEAS[0] = None
    ok, mesaj = descarca(tip, None, director, citeste_url=citeste_url)
    if not ok:
        return False, mesaj
    ok_s, mesaj_s = descarca_servicii(tip, None, director, citeste_url=citeste_url)
    return True, '%s; %s' % (mesaj, mesaj_s if ok_s else _('posturile nu au venit (%s)') % mesaj_s)


# ---------------------------------------------------------------- daily download
STARE_ZILNIC = '/etc/enigma2/hdsdab/liste-zilnic.json'
PRIMA_VERIFICARE_S = 300        # after boot, first look at the clock (receiver boot has enough to do)
PAS_ZILNIC_S = 1800
INTERVAL_ZILNIC_S = 24 * 3600
REINCERCARE_ZILNIC_S = 3 * 3600  # after a failed download (no network, stb off)


def zilnic_activ():
    """Setting "Get DAB+ and DVB-T2 lists from stb.hdsatelit.com every day" (off by default)."""
    try:
        from . import captura
        return bool(captura.configureaza().liste_zilnic.value)
    except Exception:
        return False


def citeste_stare_zilnic(cale=None):
    """{'at': seconds, 'ok': bool, 'message': text} of the last daily download, or {}."""
    try:
        with open(cale or STARE_ZILNIC, 'rb') as f:
            d = json.loads(f.read(8192).decode('utf-8'))
        return d if isinstance(d, dict) and isinstance(d.get('la'), (int, float)) else {}
    except Exception:
        return {}


def e_timpul(stare, acum):
    """Is the daily download to be done now? Never done; 24 hours after a good one; 3 hours after a failed one; or
    the clock jumped back compared to the last download (wrong time from before NTP)."""
    la = stare.get('la') if stare else None
    if not isinstance(la, (int, float)):
        return True
    if acum < la:
        return True
    return acum - la >= (INTERVAL_ZILNIC_S if stare.get('ok') else REINCERCARE_ZILNIC_S)


def descarca_toate(directoare=None, citeste_url=None, cale_stare=None):
    """In thread: lists and stations for DAB+ and DVB-T2, then written state. -> {type: (ok, message)}."""
    import time
    rez = {}
    for tip in TIPURI:
        try:
            rez[tip] = actualizeaza(tip, (directoare or {}).get(tip), citeste_url=citeste_url)
        except Exception as e:
            rez[tip] = (False, '%s: %s' % (e.__class__.__name__, e))
        _jurnal('zilnic %s: %s' % (tip, rez[tip][1]))
    ok = all(r[0] for r in rez.values())
    try:
        text = json.dumps({'la': int(time.time()), 'ok': ok, 'mesaj': '; '.join(
            '%s: %s' % (x, rez[x][1]) for x in TIPURI)[:900]}, ensure_ascii=True) + '\n'
        scrie_atomic(cale_stare or STARE_ZILNIC, text if isinstance(text, bytes) else text.encode('ascii'))
    except (IOError, OSError, ValueError):
        pass
    return rez


class Zilnic(object):
    """Daily download, once per process (daily()). A eTimer in the main thread checks from PAS_ZILNIC_S in PAS_ZILNIC_S
    if the setting is on and if it is time (e_timpul); the download runs in a thread (background), and the new
    lists reach the controllers (list re-read, bouquet rebuilt in the background) in the main thread."""

    def __init__(self):
        self._timer = None
        self._legatura = None
        self._fundal = None
        self.descarcari = 0

    def porneste(self, prima_s=PRIMA_VERIFICARE_S):
        if self._timer is not None:
            return
        try:
            from enigma import eTimer
            self._timer = eTimer()
            self._legatura = compat.conecteaza_timer(self._timer, self._pas)
            self._timer.start(int(prima_s * 1000), True)
        except Exception:
            self._timer = None
            _jurnal('zilnic: timerul nu a pornit')

    def opreste(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass
        if self._fundal is not None:
            self._fundal.opreste()

    def _pas(self):
        try:
            self._timer.start(PAS_ZILNIC_S * 1000, True)
            if not zilnic_activ():
                return
            if self._fundal is None:
                from . import fundal
                self._fundal = fundal.Fundal('liste-zilnic')
            if self._fundal.in_curs():
                return
            import time
            if not e_timpul(citeste_stare_zilnic(), time.time()):
                return
            self.descarcari += 1
            self._fundal.lanseaza(descarca_toate, self._gata)
        except Exception:
            _jurnal('zilnic: pasul a cazut')

    def _gata(self, ok, rez):
        if not ok or not isinstance(rez, dict):
            _jurnal('zilnic: %s' % rez)
            return
        try:
            from . import intrare
            for c in list(intrare._controlori.values()):
                r = rez.get(c.profil.tip)
                if r and r[0]:
                    c.reface_in_fundal()
        except Exception:
            _jurnal('zilnic: refacerea buchetelor')


_zilnic = []


def zilnic():
    """Process daily download (same for DAB+ and DVB-T2)."""
    if not _zilnic:
        _zilnic.append(Zilnic())
    return _zilnic[0]


# ---------------------------------------------------------------- unire
def _cheie_feed(f):
    if f['tip'] == 't2':
        return (f['tip'], f['pid'], f.get('plp'))
    if f['fel'] == 'edi':
        return (f['tip'], f['pid'], f['ip'], f['port'])
    return (f['tip'], f['pid'], f['fel'])


def _acelasi_transponder(a, b):
    return (a['pozitie'] == b['pozitie'] and a['pol'] == b['pol'] and a.get('is_id') == b.get('is_id')
            and abs(a['frecventa'] - b['frecventa']) <= TOLERANTA_KHZ)


def _completeaza_purtator(tinta, sursa, actualizeaza=False):
    # Rescans refresh learned identity; lower priority lists only fill missing fields.
    if (any(f.get('fel') != 't2mi' for f in (tinta, sursa)) or sursa.get('acces') != 'BISS'
            or (not actualizeaza and tinta.get('acces') != 'BISS')):
        return
    if actualizeaza:
        tinta['acces'] = 'BISS'
    nou = sursa.get('purtator')
    if not isinstance(nou, dict):
        return
    nou = {k: nou[k] for k in ('sid', 'tsid', 'onid')
           if _int(nou.get(k), 1 if k == 'sid' else 0, 65535)}
    if not nou:
        return
    vechi = tinta.get('purtator')
    vechi = dict(vechi) if isinstance(vechi, dict) else {}
    if any(k in vechi and k in nou and vechi[k] != nou[k] for k in ('sid', 'tsid', 'onid')):
        if not actualizeaza:
            return
        vechi = {}
    if actualizeaza:
        vechi.update(nou)
    else:
        for k, v in nou.items():
            vechi.setdefault(k, v)
    tinta['purtator'] = vechi


def copie_fta_abertis(catalog, servicii):
    """Same services as in the catalog, in the same order, just without BISS marking."""
    programe = catalog.get('programe')
    if (catalog.get('fel') != 'abertis' or catalog.get('acces') != 'BISS'
            or not isinstance(programe, list) or not isinstance(servicii, list)
            or not servicii or len(programe) != len(servicii)):
        return False
    for p, s in zip(programe, servicii):
        if not isinstance(p, dict) or not isinstance(s, dict) or not _text(s.get('nume')):
            return False
        # In servicii.json, TSID and ONID fields absent from the list are set to zero.
        vechi = dict(s, nume=s['nume'] + ' (BISS)')
        for camp in ('tsid', 'onid'):
            if camp not in p and vechi.get(camp) == 0:
                del vechi[camp]
        if vechi != p:
            return False
    return True


def _actualizeaza_acces_abertis(tp, scanat, tp_catalog, catalog):
    """A copy from scanate.json may retain FTA access after stream encryption. We
    retain the identifier, learned carrier, and programs read from the stream."""
    if (scanat.get('sursa') != 'scanat' or scanat.get('fel') != 'abertis'
            or scanat.get('acces') not in (None, 'FTA')
            or catalog.get('fel') != 'abertis' or catalog.get('acces') != 'BISS'
            or catalog.get('stare_verificare') != 'criptat'
            or str(catalog.get('verificat_pe_receptor') or '') <= str(scanat.get('verificat_pe_receptor') or '')):
        return
    for k in ('acces', 'stare_verificare', 'verificat_pe_receptor', 'confirmat'):
        if k in catalog:
            scanat[k] = catalog[k]
    if 'antena_verificare' in catalog:
        scanat['antena_verificare'] = catalog['antena_verificare']
    else:
        scanat.pop('antena_verificare', None)
    if tp.get('sursa') == 'scanat' and tp_catalog.get('acces') == 'BISS':
        tp['acces'] = 'BISS'
    if scanat['id'] == catalog['id']:
        if catalog.get('nume') and catalog['nume'].replace(', BISS)', ')') == scanat.get('nume'):
            scanat['nume'] = catalog['nume']
        if copie_fta_abertis(catalog, scanat.get('programe')):
            scanat['programe'] = [dict(p) for p in catalog['programe']]


def uneste(liste):
    """lists: [(source, list)] in order of priority. -> merged list, each feed with 'source' field."""
    rez = []
    ids = set()
    for sursa, lista in liste:
        if not lista:
            continue
        for t in lista['transpondere']:
            tinta = next((x for x in rez if _acelasi_transponder(x, t)), None)
            if tinta is None:
                tinta = {k: v for k, v in t.items() if k != 'feeduri'}
                tinta['sursa'] = sursa
                tinta['feeduri'] = []
                rez.append(tinta)
            else:
                # Fields missing from the better source (e.g., beam, only written in the package list) are taken from
                # the next source; existing data remains unchanged.
                for k, v in t.items():
                    if k != 'feeduri' and k not in tinta:
                        tinta[k] = v
            chei = {_cheie_feed(f): f for f in reversed(tinta['feeduri'])}
            for f in t['feeduri']:
                k = _cheie_feed(f)
                if k in chei:
                    g = chei[k]
                    _completeaza_purtator(g, f)
                    if sursa in ('descarcat', 'incorporat'):
                        _actualizeaza_acces_abertis(tinta, g, t, f)
                    # An older downloaded list can lack the program catalogue.
                    # Fill missing metadata only; an explicit local list wins,
                    # including an empty one chosen by the user.
                    if 'programe' not in g and isinstance(f.get('programe'), list):
                        g['programe'] = [dict(s) for s in f['programe'] if isinstance(s, dict)]
                        if 'programe_invatate' in f:
                            g['programe_invatate'] = f['programe_invatate']
                    continue
                g = dict(f)
                chei[k] = g
                g['sursa'] = sursa
                baza, n = g['id'], 2
                while g['id'] in ids:
                    g['id'] = '%s_%d' % (baza, n)
                    n += 1
                ids.add(g['id'])
                tinta['feeduri'].append(g)
    return rez


def incarca(tip, director=None, incorporat=None):
    """Merged list for a plugin. Do not raise exceptions for missing or corrupted files."""
    if tip not in TIPURI:
        raise ValueError('tip trebuie sa fie dab sau t2')
    director = director or DIR_IMPLICIT[tip]
    inc = citeste_json(incorporat or cale_incorporata(tip), tip)
    desc = citeste_json(os.path.join(director, FISIER['descarcat']), tip)
    if desc and inc and desc.get('actualizat', '') < inc.get('actualizat', ''):
        _jurnal('lista descarcata (%s) mai veche decat cea din pachet (%s), nu se foloseste'
                % (desc.get('actualizat'), inc.get('actualizat')))
        desc = None
    surse = [('manual', citeste_json(os.path.join(director, FISIER['manual']), tip)),
             ('scanat', citeste_json(os.path.join(director, FISIER['scanat']), tip)),
             ('descarcat', desc), ('incorporat', inc)]
    return {'versiune': 1, 'tip': tip, 'transpondere': fara_abertis_vechi(uneste(surse)),
            'surse': {s: bool(l) for s, l in surse}}


def fara_abertis_vechi(transpondere):
    """A stream from 30W (Abertis type) that a list has with a PLP (the package, either downloaded or a new scan), and a copy
    scanned or downloaded before without PLP (8008 on 12583 V: from 0.7.7 PLP 0 and t2mi_pid 4096, T2-MI in T2-MI; old copies without them),
    remains only with the PLP entry: the old copy would enter the bouquet next to it, with the same PID, and would play without
    the T2-MI layer. Manually added entries remain. Modifies the received list and returns it."""
    for t in transpondere:
        cu_plp = set(f.get('pid') for f in t.get('feeduri', [])
                     if f.get('fel') == 'abertis' and f.get('plp') is not None)
        if cu_plp:
            t['feeduri'] = [f for f in t['feeduri'] if not (
                f.get('fel') == 'abertis' and f.get('pid') in cu_plp and f.get('plp') is None
                and f.get('sursa') in ('scanat', 'descarcat'))]
    return transpondere


STARE_NEDECODABIL = 'nu_se_decodeaza'


def fara_nedecodabile(lista):
    """List without feeds verified as "nu_se_decodeaza" (hidden by default in the plugin; the setting shows them).
    Transponders left without feeds also exit. Do not change the received list."""
    if not isinstance(lista, dict):
        return lista
    rez = dict((k, v) for k, v in lista.items() if k != 'transpondere')
    tp = []
    for t in lista.get('transpondere') or []:
        feeduri = [f for f in t.get('feeduri') or [] if f.get('stare_verificare') != STARE_NEDECODABIL]
        if feeduri:
            c = dict(t)
            c['feeduri'] = feeduri
            tp.append(c)
    rez['transpondere'] = tp
    return rez


def adauga_scanat(tip, transponder, feeduri, director=None):
    """Adds feeds confirmed by the detector to scanate.json (merge, no duplicates). -> number added."""
    director = director or DIR_IMPLICIT[tip]
    cale = os.path.join(director, FISIER['scanat'])
    vechi = citeste_json(cale, tip) or {'versiune': 1, 'actualizat': '', 'transpondere': []}
    t = dict(transponder)
    t['feeduri'] = [{k: v for k, v in f.items() if k not in ('confirmat', 'motiv', 'program', 'cunoscut', 'sursa')}
                    for f in feeduri if f.get('confirmat', True)]
    nou, _ = verifica_lista({'versiune': 1, 'transpondere': [t]}, tip)
    if not nou or not nou['transpondere']:
        return 0
    inainte = sum(len(x['feeduri']) for x in vechi['transpondere'])
    unit = uneste([('scanat', vechi), ('scanat', nou)])
    gasite = {_cheie_feed(f): f for f in reversed(nou['transpondere'][0]['feeduri'])}
    for x in unit:
        if _acelasi_transponder(x, t):
            for f in x['feeduri']:
                gasit = gasite.get(_cheie_feed(f))
                if gasit is not None:
                    _completeaza_purtator(f, gasit, actualizeaza=True)
    for x in unit:
        x.pop('sursa', None)
        for f in x['feeduri']:
            f.pop('sursa', None)
    import time
    salveaza_lista(cale, {'versiune': 1, 'actualizat': time.strftime('%Y-%m-%d'), 'transpondere': unit})
    return sum(len(x['feeduri']) for x in unit) - inainte


def scoate_scanat(tip, feed_id, director=None):
    """Removes the feed with the given ID from scanate.json (a candidate placed there before learning, which yielded nothing);
    transponders left without feeds are also removed. Writes nothing if the feed is not there. -> True if written."""
    director = director or DIR_IMPLICIT[tip]
    cale = os.path.join(director, FISIER['scanat'])
    vechi = citeste_json(cale, tip)
    if not vechi:
        return False
    tp, scos = [], False
    for t in vechi['transpondere']:
        feeduri = [f for f in t['feeduri'] if f.get('id') != feed_id]
        scos = scos or len(feeduri) != len(t['feeduri'])
        if feeduri:
            c = dict(t)
            c['feeduri'] = feeduri
            tp.append(c)
    if not scos:
        return False
    salveaza_lista(cale, {'versiune': 1, 'actualizat': vechi.get('actualizat') or '', 'transpondere': tp})
    return True
