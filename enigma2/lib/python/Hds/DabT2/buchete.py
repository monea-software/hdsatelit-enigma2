# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
""""DAB+ from satellite" (radio) and "DVB-T2 from satellite" (TV) bouquets. Made by hdsatelit.com.

Lines:
  DAB+ image: #SERVICE 1:0:2:SID:0:0:0:0:0:0:http%3a//127.0.0.1%3a8898/dab/<feed>/<decimal SID>.ts:<name>
         other images: #SERVICE 4097:0:2:SID:0:0:0:0:0:0:http%3a//127.0.0.1%3a8898/dab/<feed>/<decimal SID>:<name>
         (8888 up to 0.1.8; 4097 also in image up to 0.2.0)
  DVB-T2 #SERVICE 1:0:<stype>:SID:TSID:ONID:NS:0:0:0:http%3a//127.0.0.1%3a8889/t2/<feed>/<plp>:<name>

DAB sound format (profil.sunet_ts, set by imagine.py): in the image the relay gives "<SID>.ts", a TS with a single program
(PAT/PMT, AAC-LATM with stream_type 0x11 or MP2 with 0x03), played by type 1 via eHdsFluxHttp and the board decoder.
4097 (servicemp3) cannot sound in the image: gstreamer lacks tsdemux and AAC decoder there, and dvbaudiosink refuses
LOAS/LATM. The plugin for other images stays on 4097 with LOAS. ref_curenta brings any channel reference to the current
format (port; in the image also type 4097 -> 1 with ".ts"). Nothing is rewritten backwards: type 1 with ".ts" plays
in the image regardless of the chosen format, so reverting the format leaves no useless references.

Why these types (read in enigma2 sources):
  - type 1 with http:// path -> eDVBServicePlay with m_is_stream. In the image createTsSource gives eHdsFluxHttp
    (lib/service/hdsfluxhttp.cpp: 127.0.0.1 only, connection made by the reading thread, the one pushing to dvr); on
    other images, their base http source. The service does not request its own tuner (the tuner is held by the
    relay's 8001 session). Demuxing and decoding are hardware-based, like a satellite channel: teletext, subtitles, audio
    tracks, EPG from the stream. The program is chosen by the SID in the reference, so the SID must be the one from
    the output stream's PAT (never 0: _servicii_curate skips it).
  - 4097 = servicemp3 (gstreamer, souphttpsrc with 60s timeout), only in the plugin for other images: receives
    audio without TS (LOAS for DAB+, MP2 for DAB). Field 10 (0) = no buffer.
  - 5001/5002 (gstplayer / exteplayer3) come from the ServiceApp plugin, which is not in base enigma2; we do not rely
    on it.

References are stable: same feed + SID give exactly the same line, so user preferences linked to
the reference (audio track, favorites, order) remain upon rebuild. Existing bouquet order is kept;
new entries are placed after the last entry of the same feed; user-added lines remain untouched; a
user-changed name (#DESCRIPTION different from ours) remains.

Writing is atomic (temporary file in the same directory, fsync, os.replace). If nothing changed, nothing is
written and nothing is reloaded. lamedb is not touched: services with URL do not need it, so eDVBDB.reloadBouquets()
is enough, without reloadServicelist.

Distribution streams from 30W (abertis type, a terrestrial multiplex carried in a PID) stay in their own bouquet, "Abertis
30°W" (BUCHET_ABERTIS), made and kept up to date the same way; "DVB-T2 from satellite" remains for the others. Programs
written in the list (feed's `programe` key) enter the bouquet only when the receiver catches the transponder, like channels
published on stb.

Duplicates: same multiplex from two positions (same name and same services) enters only once (the one from a caught transponder,
otherwise the first in the list), and in a DVB-T2 multiplex, services with the same name and type (MX-7: 12 SIDs "DSNS
Informed") enter only once, with the first SID. What comes out this way disappears from the bouquet upon rebuild.
"""
import json
import os
import threading
import time

from . import compat, jurnal
from . import nume as _nume
from . import profil as _profil
from .limba import _ as _tr     # `_` is used here also as a variable name (compune)

GAZDA = '127.0.0.1'
DIRECTOR_ENIGMA2 = '/etc/enigma2'
TIP_MARCAJ = 0x48440000       # "HD" in hex: our markers have the third field 4844xxxx
BUCHET_ABERTIS = 'userbouquet.hds_abertis.tv'
NUME_BUCHET_ABERTIS = u'Abertis 30\u00b0W'


def e_abertis(feed):
    """The feed is a distribution stream from 30W (abertis type): stays in the BUCHET_ABERTIS bouquet."""
    return (feed or {}).get('tip') == 't2' and str((feed or {}).get('fel') or '') == 'abertis'
NS_T2 = 0xEEEE0000            # terrestrial namespace, with the low bytes from the feed


def _crc16(text):
    c = 0xFFFF
    for b in bytearray(text.encode('utf-8')):       # bytearray: integers also on Python 2.7 (str bytes give characters)
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def _text(v):
    """Name for bouquet as unicode text also on 2.7 (the bouquet is read as unicode and written UTF-8 at the end;
    UTF-8 bytes mixed with unicode give UnicodeDecodeError). No str(u'...'), which fails on non-ASCII letters."""
    if isinstance(v, bytes):
        return v.decode('utf-8', 'replace')
    if compat.e_text(v):
        return v
    return '%s' % (v if v is not None else '')


def _sir_ref(ref):
    """Reference (string or eServiceReference) as native string; on 2.7 a unicode with non-ASCII name becomes UTF-8 bytes."""
    return compat.text_nativ(ref) if compat.e_text(ref) else str(ref)


def _curata_nume(nume):
    nume = ' '.join(_text(nume or '').replace(':', ' ').split())
    return nume[:80] or 'fara nume'


def _curata_id(feed_id):
    return ''.join(ch for ch in str(feed_id) if ch.isalnum() or ch in '_-.')[:64]


def _int(v, implicit=0):
    try:
        if compat.e_text(v) and v.lower().startswith('0x'):     # and unicode from JSON on 2.7
            return int(v, 16)
        return int(v)
    except (TypeError, ValueError):
        return implicit


def url_codat(profil, cale):
    return ('http://%s:%d%s' % (GAZDA, profil.port, cale)).replace(':', '%3a')


FORMA_TS = 'ts'          # TS with one program, type 1 (image)
FORMA_LOAS = 'loas'      # LOAS / raw MP2, type 4097 (plugin for other images)
TIP_FORMA = {FORMA_TS: '1', FORMA_LOAS: '4097'}
SUFIX_TS = '.ts'


def forma_dab(profil):
    """Format in which a DAB channel's sound is requested: FORMA_TS in the image (profil.sunet_ts), otherwise FORMA_LOAS."""
    return FORMA_TS if getattr(profil, 'sunet_ts', False) else FORMA_LOAS


def ref_dab(profil, feed_id, sid):
    sid = _int(sid)
    cale = '%s%s/%d' % (profil.prefix_url, _curata_id(feed_id), sid)
    forma = forma_dab(profil)
    if forma == FORMA_TS:
        cale += SUFIX_TS
    return '%s:0:2:%X:0:0:0:0:0:0:%s' % (TIP_FORMA[forma], sid, url_codat(profil, cale))


def ref_t2(profil, feed, serviciu):
    sid = _int(serviciu.get('sid'))
    tsid = _int(serviciu.get('tsid'))
    onid = _int(serviciu.get('onid'))
    stype = _int(serviciu.get('tip'), 1) or 1
    fid = _curata_id(feed.get('id'))
    ns = NS_T2 | _crc16(fid)
    cale = '%s%s/%d' % (profil.prefix_url, fid, _int(feed.get('plp'), 0))
    return '1:0:%X:%X:%X:%X:%X:0:0:0:%s' % (stype, sid, tsid, onid, ns, url_codat(profil, cale))


def ref_marcaj(feed_id):
    return '1:64:%X:0:0:0:0:0:0:0::' % (TIP_MARCAJ | _crc16(_curata_id(feed_id)))


# marker name for each assembly (multiplex) in the bouquet: "MUX DAB+: DR Deutschland", "MUX DVB-T2: Zeonbud mux 1". The prefix
# is not translated ("MUX", "DAB+", and "DVB-T2" are technical names, identical in any language, and Components/HdsIndexCanale.py searches
# for it); the name after it is in the receiver's language (nume.nume_feed: country and name with Romanian words), written in
# the bouquet upon rebuild, and upon language change the bouquet is rebuilt (imagine.py, SEMN_LIMBA)
PREFIX_MARCAJ = {'dab': u'MUX DAB+: ', 't2': u'MUX DVB-T2: '}


def nume_marcaj(profil, nume_feed):
    """Assembly marker name: type prefix and its name (no double prefix: a name that already has it, read from a
    bouquet, remains the same; _curata_nume removes ":" from the name, so the prefix is placed after)."""
    prefix = PREFIX_MARCAJ[profil.tip]
    text = _text(nume_feed or '').strip()
    if text.startswith(prefix):
        text = text[len(prefix):]
    return prefix + _curata_nume(text)


def nume_ansamblu(text_marcaj):
    """Assembly name from one of our markers (without "MUX DAB+: " / "MUX DVB-T2: "); otherwise the full text."""
    text = _text(text_marcaj or '').strip()
    for prefix in PREFIX_MARCAJ.values():
        if text.startswith(prefix):
            return text[len(prefix):].strip()
    return text


def _porturi(profil):
    """Current profile port and old ports (references written by older versions in the bouquet)."""
    f = getattr(profil, 'porturi_ref', None)
    return f() if f else (profil.port,)


def _port_in(s, porturi, prefix):
    """First port from `porturi` where the string contains 127.0.0.1:<port><prefix> (encoded %3a or not), otherwise None."""
    for port in porturi:
        if ('%s%%3a%d%s' % (GAZDA, port, prefix)) in s or ('%s:%d%s' % (GAZDA, port, prefix)) in s:
            return port
    return None


def al_nostru(profil, ref):
    """True if the reference (string or eServiceReference.toString()) is a service of this plugin."""
    if not ref:
        return False
    return _port_in(_sir_ref(ref), _porturi(profil), profil.prefix_url) is not None


def al_hds(ref):
    """True if the reference belongs to any hdsatelit plugin (DAB or T2, with ports from profil.py), not just one."""
    s = _sir_ref(ref or '').replace('%3A', '%3a')
    return any(_port_in(s, _porturi(p), p.prefix_url) is not None for p in (_profil.DAB, _profil.T2))


def cheie_ref(ref):
    """Reference without name (first 11 fields), to compare two references of the same service."""
    return ':'.join(_sir_ref(ref or '').replace('%3A', '%3a').split(':')[:11])


# stream address schemes that can end up decoded in a reference's path field
SCHEME_FLUX = ('http', 'https', 'rtsp', 'rtmp', 'rtp', 'udp')


def repara_cale_decodata(ref):
    """An extra decoded address reference, e.g., a sRef with "%3a" placed in a web address without writing "%253a" (the web server
    receives it with ":"): "...:0:0:0:http://127.0.0.1:8889/t2/f/0:Name". Read this way, enigma2 takes the "http" path and the
    name "//127.0.0.1:8889/t2/f/0:Name", and toString() returns it as "...:http://127.0.0.1%3a8889/t2/f/ 0%3aNume"; playback
    fails because the source is "http". -> reference with the path encoded as in toString() (every ":" in the address written
    as "%3a") and the name after it, or None if the reference does not have this form. The address ends at the first ":"
    after the host and port (a name given by enigma2 does not have a ":" in it, and our paths do not)."""
    parti = _sir_ref(ref or '').split(':')
    if len(parti) < 12 or parti[10].lower() not in SCHEME_FLUX:
        return None
    rest = ':'.join(parti[11:]).replace('%3A', '%3a').replace('%3a', ':')
    if not rest.startswith('//'):
        return None
    gazda_sfarsit = len(rest)
    for ch in '/:':
        i = rest.find(ch, 2)
        if i >= 0:
            gazda_sfarsit = min(gazda_sfarsit, i)
    j = gazda_sfarsit
    if rest[j:j + 1] == ':':
        k = j + 1
        while k < len(rest) and rest[k].isdigit():
            k += 1
        if k > j + 1:
            j = k                               # the port is part of the address
    sfarsit = rest.find(':', j)
    adresa = rest if sfarsit < 0 else rest[:sfarsit]
    nume = '' if sfarsit < 0 else rest[sfarsit + 1:]
    cale = (parti[10] + ':' + adresa).replace(':', '%3a')
    return ':'.join(parti[:10]) + ':' + cale + (':' + nume if nume else '')


def desparte_ref(profil, ref):
    """-> (feed_id, al_doilea) from URL: the second is the SID (dab) or PLP (t2). None if it is not ours."""
    if not al_nostru(profil, ref):
        return None
    s = _sir_ref(ref).replace('%3a', ':').replace('%3A', ':')
    port = _port_in(s, _porturi(profil), profil.prefix_url)
    if port is None:
        return None
    marker = '%s:%d%s' % (GAZDA, port, profil.prefix_url)
    rest = s.split(marker, 1)[1]
    bucati = rest.split(':', 1)[0].split('/')
    if len(bucati) < 2:
        return None
    # "<SID>.ts" (DAB sound in TS, played via board) is the same channel as "<SID>"
    return bucati[0], _int(bucati[1].split('.', 1)[0], -1)


def _url_cu_portul_curent(profil, url):
    """URL field of a reference (http%3a//127.0.0.1%3a<port><prefix>..., with %3a or %3A) written with an old profile
    port -> same URL with the current port; the rest (path, what follows it) remains. Otherwise None. Only
    the form written by the plugin (127.0.0.1, url_codat): localhost or receiver address on the same port are not
    counted as ours (they could be a foreign service, e.g., an access module on 8888), so they are not rewritten."""
    mic = url.replace('%3A', '%3a')
    for port in _porturi(profil)[1:]:
        vechi = 'http%%3a//%s%%3a%d%s' % (GAZDA, port, profil.prefix_url)
        if mic.startswith(vechi):
            return 'http%%3a//%s%%3a%d%s' % (GAZDA, profil.port, profil.prefix_url) + url[len(vechi):]
    return None


def _forma_dupa_cale(profil, parti):
    """In TS form (image): fields of a profile DAB channel written for 4097 (port already the current one) switch to
    type 1 with "<SID>.ts". Only the URL http%3a//127.0.0.1%3a<port>/dab/<feed>/<SID>, with nothing after SID. Nothing
    is rewritten backwards: type 1 with ".ts" plays wherever a TS source exists via http (image, other images),
    so in LOAS form a TS reference remains as is. -> True if something changed."""
    if profil.tip != 'dab' or forma_dab(profil) != FORMA_TS or parti[0] not in ('1', '4097'):
        return False
    url = parti[10]
    inceput = 'http%%3a//%s%%3a%d%s' % (GAZDA, profil.port, profil.prefix_url)
    if not url.replace('%3A', '%3a').startswith(inceput):
        return False
    bucati = url[len(inceput):].split('/')
    if len(bucati) != 2 or not bucati[0]:
        return False
    sid = bucati[1][:-len(SUFIX_TS)] if bucati[1].endswith(SUFIX_TS) else bucati[1]
    if not sid.isdigit():
        return False
    tip = TIP_FORMA[FORMA_TS]
    capat = sid + SUFIX_TS
    if parti[0] == tip and bucati[1] == capat:
        return False
    parti[0] = tip
    parti[10] = '%s%s/%s' % (inceput, bucati[0], capat)
    return True


def _parti_curente(profil, parti):
    """Fields (list of at least 11 strings) of a profile channel brought to the current form: current port instead of an
    old port and, for DAB, the type and URL end according to the sound format. -> True if something changed. Looks only
    at the first field and the URL field (11th), so a foreign address, different port, or different path are not
    touched."""
    schimbat = False
    nou = _url_cu_portul_curent(profil, parti[10])
    if nou is not None:
        parti[10] = nou
        schimbat = True
    if _forma_dupa_cale(profil, parti):
        schimbat = True
    return schimbat


def ref_curenta(profil, ref):
    """Reference of a profile channel written with an old port (profil.porturi_vechi) or, in the image, a DAB channel
    written for 4097 -> same channel in the current form; middle fields, SID, feed, and name remain. None if it is
    not the profile's or is already in the current form."""
    parti = _sir_ref(ref or '').split(':')
    if len(parti) < 11:
        return None
    if not _parti_curente(profil, parti):
        return None
    return ':'.join(parti)


# name before the sound format (0.1.10 - 0.2.0): port only
ref_cu_portul_curent = ref_curenta


def are_referinte_de_rescris(profil):
    """The profile may have references in bouquets in a different form than the current one: old ports, or DAB channels written
    for 4097 when the current form is TS (image)."""
    return bool(tuple(getattr(profil, 'porturi_vechi', ()))) or (profil.tip == 'dab' and forma_dab(profil) == FORMA_TS)


def rescrie_referinte_vechi(profil, director=None):
    """In user bouquets (userbouquet.*.tv / .radio in directory), profile channel references written with an old port
    receive the current port, and for DAB, the URL type and suffix are updated to the current sound format
    (ref_curenta). Only the first field and the URL field of those #SERVICE lines are changed; the rest of
    the file (#DESCRIPTION, order, foreign lines, other http addresses, line endings, names in any encoding) remains
    byte-for-byte. Atomic write, only for changed files. Blocking: from thread, under write lock. A directory
    that cannot be listed, or a bouquet that cannot be read or written, throws an error (IOError / OSError)
    after the other bouquets have been processed; the caller then does not set the completion flag, so rewriting resumes
    at the next boot. -> names of rewritten files."""
    if not are_referinte_de_rescris(profil):
        return []
    director = director or DIRECTOR_ENIGMA2
    cauta = profil.prefix_url.encode('ascii')
    nume = sorted(os.listdir(director))
    rescrise = []
    cazute = []
    for n in nume:
        if not n.startswith('userbouquet.') or not n.endswith(('.tv', '.radio')):
            continue
        cale = os.path.join(director, n)
        try:
            with open(cale, 'rb') as f:
                date = f.read()
        except (IOError, OSError) as e:
            cazute.append((n, e))
            continue
        if cauta not in date:
            continue
        linii = date.split(b'\n')
        schimbat = False
        for i, linie in enumerate(linii):
            # “#SERVICE: ” (old editors) is read by enigma2 as “#SERVICE ” (lib/dvb/db.cpp); the prefix remains.
            prefix = b'#SERVICE: ' if linie.startswith(b'#SERVICE: ') else b'#SERVICE '
            if not linie.startswith(prefix) or cauta not in linie:
                continue
            parti = linie[len(prefix):].split(b':')
            if len(parti) < 11:
                continue
            text = [p.decode('latin-1') for p in parti[:11]]
            if not _parti_curente(profil, text):
                continue
            parti[:11] = [p.encode('latin-1') for p in text]
            linii[i] = prefix + b':'.join(parti)
            schimbat = True
        if schimbat:
            try:
                # A bouquet that is a symbolic link (to a disk) remains a link: its target is written.
                scrie_atomic(os.path.realpath(cale), b'\n'.join(linii))
            except (IOError, OSError) as e:
                cazute.append((n, e))
                continue
            rescrise.append(n)
    if rescrise:
        jurnal.noteaza(profil.eticheta, 'referinte vechi rescrise pe %d%s: %s'
                       % (profil.port, ' (%s)' % forma_dab(profil) if profil.tip == 'dab' else '', ', '.join(rescrise)))
    if cazute:
        jurnal.noteaza(profil.eticheta, 'buchete cu referinte vechi necitite sau nescrise: %s' % ', '.join(
            '%s (%s)' % (x, getattr(e, 'strerror', None) or e) for x, e in cazute))
        raise cazute[0][1]
    return rescrise


# name before the sound format (0.1.10 - 0.2.0): port only
rescrie_porturi_vechi = rescrie_referinte_vechi


def redenumeste_marcajele(profil, director=None):
    """Group markers in the profile bouquet written by old versions with an empty group name (“DR Deutschland”)
    receive the current name (“MUX DAB+: DR Deutschland”, nume_marcaj), in place: same reference, so no duplicates.
    #DESCRIPTION equal to the old name is also changed; one changed by the user remains. Only our markers
    (1:64:4844xxxx) from our bouquet; the rest of the file remains byte-for-byte. A marker that already has the
    prefix is not touched, so an extra pass changes nothing. Atomic write. Blocking: from thread, under write
    lock. A bouquet that exists but cannot be read or written throws an error (IOError / OSError). -> True
    if something was written."""
    cale = os.path.join(director or DIRECTOR_ENIGMA2, profil.buchet)
    if not os.path.exists(cale):
        return False
    with open(cale, 'rb') as f:
        date = f.read()
    linii = date.split(b'\n')
    schimbate = 0
    for i, linie in enumerate(linii):
        if not linie.startswith(b'#SERVICE 1:64:'):
            continue
        cr = b'\r' if linie.endswith(b'\r') else b''
        parti = linie[len(b'#SERVICE '):len(linie) - len(cr)].split(b':')
        if len(parti) < 11 or not _e_marcaj_nostru(b':'.join(parti[:11]).decode('latin-1')):
            continue
        vechi = b':'.join(parti[11:]).decode('utf-8', 'replace').strip()
        nou = nume_marcaj(profil, vechi)
        if nou == vechi:
            continue
        nou_b = nou.encode('utf-8')
        linii[i] = b'#SERVICE ' + b':'.join(parti[:11]) + b':' + nou_b + cr
        if i + 1 < len(linii) and linii[i + 1].startswith(b'#DESCRIPTION '):
            urm = linii[i + 1]
            cr2 = b'\r' if urm.endswith(b'\r') else b''
            desc = urm[len(b'#DESCRIPTION '):len(urm) - len(cr2)].decode('utf-8', 'replace').strip()
            if desc == vechi:
                linii[i + 1] = b'#DESCRIPTION ' + nou_b + cr2
        schimbate += 1
    if not schimbate:
        return False
    scrie_atomic(cale, b'\n'.join(linii))
    jurnal.noteaza(profil.eticheta, 'marcaje redenumite in %s: %d' % (profil.buchet, schimbate))
    return True


# ---------------------------------------------------------------- learned services
def cale_servicii(profil, director=None):
    return os.path.join(director or profil.director, 'servicii.json')


def citeste_servicii(profil, director=None):
    try:
        with open(cale_servicii(profil, director), 'rb') as f:
            date = json.loads(f.read(2 * 1024 * 1024).decode('utf-8'))
        return date if isinstance(date, dict) else {}
    except Exception:
        return {}


def _servicii_curate(profil, lista):
    rez = []
    vazute = set()
    for s in lista or []:
        if not isinstance(s, dict):
            continue
        sid = _int(s.get('sid'), -1)
        if sid <= 0 or sid > 0xFFFF or sid in vazute:
            continue
        vazute.add(sid)
        x = {'sid': sid, 'nume': _curata_nume(s.get('nume'))}
        if profil.tip == 't2':
            x['tsid'] = _int(s.get('tsid'))
            x['onid'] = _int(s.get('onid'))
            x['tip'] = _int(s.get('tip'), 1) or 1
        else:
            for k in ('fel', 'kbit'):
                if s.get(k) is not None:
                    x[k] = s.get(k)
        rez.append(x)
    return rez


def salveaza_servicii(profil, feed_id, lista, director=None):
    """Remember the stations/services of a feed. -> True if something changed."""
    toate = citeste_servicii(profil, director)
    noi = _servicii_curate(profil, lista)
    if not noi:
        return False
    vechi = (toate.get(feed_id) or {}).get('servicii')
    if vechi == noi:
        return False
    toate[feed_id] = {'actualizat': time.strftime('%Y-%m-%d %H:%M'), 'servicii': noi}
    scrie_atomic(cale_servicii(profil, director),
                 (json.dumps(toate, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    return True


SUFIX_BISS = ' (BISS)'


def copie_din_lista(feed, servicii):
    """Are the remembered services of a feed a copy of the programs written in the list, or stations read from the stream?
    Scanning puts the list programs into servicii.json (scanare.stiute), with the name from the list, which for BISS streams
    ends in SUFIX_BISS; learning from the stream (pornire._memoreaza_servicii) writes the name from the SDT, without the
    suffix. An old copy lags behind the image list (new programs of a stream, a moved channel), so the current list wins."""
    if not feed.get('programe') or not servicii:
        return False
    if feed.get('fel') == 'abertis' and feed.get('stare_verificare') == 'criptat':
        from .liste import copie_fta_abertis
        if copie_fta_abertis(feed, servicii):
            return True
    nume = [s.get('nume') for s in servicii if isinstance(s, dict)]
    return bool(nume) and all(_text(n or '').endswith(SUFIX_BISS) for n in nume)


def servicii_feed(profil, feed, memorate, stb=None, tp=None, prinse=None):
    """Services of a feed: those learned by the receiver (servicii.json), otherwise those published on stb.hdsatelit.com
    (servicii-stb.json), otherwise the programs written in the list (`programe`), these two only when the receiver locks
    the feed transponder (`prinse`), otherwise those from the list (stations / services). A copy of the list programs
    remembered from a scan or published on stb (copie_din_lista) gives way to the programs from the current list."""
    din_cache = (memorate.get(_curata_id(feed.get('id'))) or {}).get('servicii')
    if din_cache:
        return _servicii_curate(profil, feed.get('programe') if copie_din_lista(feed, din_cache) else din_cache)
    are_prins = tp is not None and prins(tp, prinse)
    if stb and are_prins:
        publicate = servicii_stb_pentru(profil, feed, tp, stb)
        if publicate and not copie_din_lista(feed, publicate):
            return publicate
    if feed.get('programe') and are_prins:
        return _servicii_curate(profil, feed.get('programe'))
    return _servicii_curate(profil, feed.get('posturi') or feed.get('servicii'))


# ---------------------------------------------------------------- channels published on stb.hdsatelit.com
# servicii.json next to frecvente.json on the stb (liste.descarca_servicii) are kept separate from the receiver's
# servicii.json: that is what the receiver itself learned and it always wins
FISIER_SERVICII_STB = 'servicii-stb.json'


def cale_servicii_stb(profil, director=None):
    return os.path.join(director or profil.director, FISIER_SERVICII_STB)


def citeste_servicii_stb(profil, director=None):
    """{feed id: {'servicii': [...], 'cheie': {...}}} from servicii-stb.json; {} if missing or corrupted."""
    try:
        with open(cale_servicii_stb(profil, director), 'rb') as f:
            date = json.loads(f.read(2 * 1024 * 1024).decode('utf-8'))
        feeduri = date.get('feeduri') if isinstance(date, dict) else None
        return feeduri if isinstance(feeduri, dict) else {}
    except Exception:
        return {}


def _cheie_potrivita(profil, cheie, feed, tp):
    """Is the published key of a feed (position, frequency, pol, is_id, pid, type, ip/port for EDI, plp for T2) that of
    the feed in the list, on its transponder (frequency tolerance as in list merging)?"""
    if not isinstance(cheie, dict):
        return False
    from . import liste
    try:
        tp_c = {'pozitie': cheie.get('pozitie'), 'pol': cheie.get('pol'), 'is_id': cheie.get('is_id'),
                'frecventa': int(cheie.get('frecventa'))}
        f_c = {'tip': profil.tip, 'pid': cheie.get('pid'), 'fel': cheie.get('fel'), 'ip': cheie.get('ip'),
               'port': cheie.get('port'), 'plp': cheie.get('plp')}
        return liste._acelasi_transponder(tp_c, tp) and liste._cheie_feed(f_c) == liste._cheie_feed(feed)
    except (TypeError, ValueError, KeyError):
        return False


def servicii_stb_pentru(profil, feed, tp, stb):
    """Stations published for a feed: first by id (published id = the one in the embedded list), then by key (on a
    receiver that has scanned, the local id of the same feed is different, e.g., det_edi_...)."""
    d = stb.get(_curata_id(feed.get('id')))
    if not (isinstance(d, dict) and d.get('servicii')):
        d = None
        for x in stb.values():
            if isinstance(x, dict) and x.get('servicii') and _cheie_potrivita(profil, x.get('cheie'), feed, tp):
                d = x
                break
    return _servicii_curate(profil, d.get('servicii')) if d else []


def prins(tp, prinse):
    """Is the feed's transponder caught by this receiver? `prinse`: keys in transpondere_prinse (None =
    unknown, so no)."""
    if not prinse:
        return False
    from . import tuner
    p = tuner.parametri(tp)
    for poz, khz, pol, is_id in prinse:
        if poz == p['orbital_position'] and pol == p['polarisation'] and abs(khz - p['frequency']) <= 2000                 and (is_id < 0 or p['is_id'] < 0 or is_id == p['is_id']):
            return True
    return False


def transpondere_prinse(profil, director_date=None, cale_lamedb=None):
    """Satellite transponders that this receiver has locked itself: those in its channel list (lamedb, without our carriers)
    and those of the feeds found by its scan (scanate.json). -> set of (position, kHz, pol, is_id). A feed from another
    transponder (different beam, different satellite) does not receive published stations in the bouquet."""
    from . import lamedb, liste, tuner
    rez = set(lamedb.transpondere_receptor(cale_lamedb))
    scanate = liste.citeste_json(os.path.join(director_date or profil.director, liste.FISIER['scanat']), profil.tip)
    for t in (scanate or {}).get('transpondere') or []:
        p = tuner.parametri(t)
        rez.add((p['orbital_position'], p['frequency'], p['polarisation'], p['is_id']))
    return rez


# ---------------------------------------------------------------- write
def scrie_atomic(cale, octeti):
    director = os.path.dirname(cale) or '.'
    if not os.path.isdir(director):
        os.makedirs(director)
    # pid + thread: writes from background threads do not overwrite their temporary file.
    tmp = '%s.tmp%d_%d' % (cale, os.getpid(), threading.current_thread().ident or 0)
    try:
        with open(tmp, 'wb') as f:
            f.write(octeti)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        compat.inlocuieste(tmp, cale)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _citeste_text(cale):
    try:
        with open(cale, 'rb') as f:
            date = f.read()
            return date if compat.PY2 else date.decode('utf-8', 'surrogateescape')
    except (IOError, OSError):
        return None


def _octeti_text(text):
    """Old bouquets remain byte-for-byte when adding a line."""
    return compat.text_nativ(text) if compat.PY2 else text.encode('utf-8', 'surrogateescape')


def _ref_din_linie(linie):
    """Reference from a “#SERVICE <ref>” or “#SERVICE: <ref>” line (old format of some PC editors, read by enigma2
    the same way: lib/dvb/db.cpp)."""
    if linie.startswith('#SERVICE: '):
        return linie[len('#SERVICE: '):].strip()
    if linie.startswith('#SERVICE '):
        return linie[len('#SERVICE '):].strip()
    return linie.strip()


def _cheie(linie_service):
    """Key of an entry: reference without name. For URLs, up to the end of the URL."""
    ref = _ref_din_linie(linie_service)
    parti = ref.split(':')
    if len(parti) > 11:
        return ':'.join(parti[:11])
    return ref


def _nume_din(linie_service):
    """Name written in the SERVICE line (after the 11th field); for an address decoded once more by an editor, the name
    after the address (repara_cale_decodata), not the address part."""
    ref = _ref_din_linie(linie_service)
    ref = repara_cale_decodata(ref) or ref
    parti = ref.split(':')
    return ':'.join(parti[11:]) if len(parti) > 11 else ''


def _text_descriere(descriere):
    """Text of a “#DESCRIPTION <text>” line (or “#DESCRIPTION: <text>”); None if no line."""
    if descriere is None:
        return None
    if descriere.startswith('#DESCRIPTION: '):
        return descriere[len('#DESCRIPTION: '):]
    return descriere[len('#DESCRIPTION '):]


def _decodeaza_nume(text):
    """Name from the SERVICE line as shown by enigma2: written by it (eServiceReference::encode, “:” as %3a, “%” as
    %25) or in plain text by a PC editor."""
    return _text(text or '').replace('%3A', ':').replace('%3a', ':').replace('%25', '%')


def _cheie_normala(profil, linie):
    """BEP0612A (07.12.2026): key of a bouquet line in the format written by the image, regardless of how it was written by a PC
    editor or enigma2: “#SERVICE: ”, lowercase hex or with leading zeros, %3A, address decoded once more
    (repara_cale_decodata), old port or other DAB sound format (_cheie_curenta). Otherwise, a line of ours rewritten by an editor would
    no longer match: it would exit the bouquet and re-enter at the end of the feed, without the order and names given by the user."""
    ref = _ref_din_linie(linie)
    ref = repara_cale_decodata(ref) or ref
    parti = ref.split(':')
    if len(parti) < 11:
        return ref
    for i in range(10):
        try:
            parti[i] = '%d' % int(parti[i], 10) if i < 2 else '%X' % int(parti[i], 16)
        except ValueError:
            pass
    parti[10] = parti[10].replace('%3A', '%3a')
    return _cheie_curenta(profil, ':'.join(parti[:11]))


def _intrari(text):
    """Text of a userbouquet -> (name, [[linie_service, linie_description_sau_None], ...]). And the
    "#SERVICE: " / "#DESCRIPTION: " lines of old editors, which enigma2 reads the same way."""
    nume, intrari = None, []
    for linie in (text or '').splitlines():
        linie = linie.rstrip('\r')
        if linie.startswith('#NAME ') and nume is None:
            nume = linie[6:]
        elif linie.startswith(('#SERVICE ', '#SERVICE: ')):
            intrari.append([linie, None])
        elif linie.startswith(('#DESCRIPTION ', '#DESCRIPTION: ')) and intrari and intrari[-1][1] is None:
            intrari[-1][1] = linie
    return nume, intrari


def _cheie_curenta(profil, cheie):
    """Key of an entry written with an old port or, for DAB, in another sound format -> key of the same station in the
    current format (ref_curenta); otherwise unchanged."""
    nou = ref_curenta(profil, cheie.replace('%3A', '%3a'))
    return nou if nou is not None else cheie


def _e_marcaj_nostru(cheie):
    parti = cheie.split(':')
    return len(parti) > 2 and parti[0] == '1' and parti[1] == '64' and parti[2].upper().startswith('4844') \
        and len(parti[2]) == 8


def nume_afisate(servicii):
    """Display names of a feed's services, in the same order. A name carried by multiple services of the same
    feed (a multiplex may provide the same name for all programs in the SDT) receives the SID after it, so that
    entries can be distinguished in the channel list."""
    numar = {}
    for s in servicii:
        numar[s['nume']] = numar.get(s['nume'], 0) + 1
    return ['%s (%d)' % (s['nume'], s['sid']) if numar[s['nume']] > 1 else s['nume'] for s in servicii]


def _fara_dubluri_in_feed(servicii):
    """Services of a DVB-T2 multiplex excluding those with the same name and type as a previous one (MX-7 gives 12 “DSNS
    Informed” SIDs, same program): the first one remains. The same name on different types remains (nume_afisate)."""
    rez, vazute = [], set()
    for s in servicii:
        k = (s['nume'], s.get('tip'))
        if k in vazute:
            continue
        vazute.add(k)
        rez.append(s)
    return rez


def _feeduri_de_pus(profil, lista, memorate, stb, prinse, abertis):
    """[(tp, feed, services)] of the bouquet, in list order, without duplicates between positions: the same multiplex
    name with the same services on another transponder enters only once (the one on a locked transponder, otherwise
    the first). abertis: True = only abertis type (their bouquet), False = without it, None = all."""
    rez = []
    for tp in lista.get('transpondere', []):
        for feed in tp.get('feeduri', []):
            if feed.get('tip') != profil.tip:
                continue
            if abertis is not None and e_abertis(feed) != abertis:
                continue
            servicii = servicii_feed(profil, feed, memorate, stb, tp, prinse)
            if not servicii:
                continue
            if profil.tip == 't2':
                servicii = _fara_dubluri_in_feed(servicii)
            rez.append((tp, feed, servicii))
    semne = {}
    for i, (_tp, feed, servicii) in enumerate(rez):
        semn = (_curata_nume(feed.get('nume') or ''), tuple((s['sid'], s['nume']) for s in servicii))
        semne.setdefault(semn, []).append(i)
    pastrate = set()
    for idx in semne.values():
        prinsi = [i for i in idx if prinse and prins(rez[i][0], prinse)]
        pastrate.add((prinsi or idx)[0])
    return [x for i, x in enumerate(rez) if i in pastrate]


def intrari_noi(profil, lista, memorate, stb=None, prinse=None, abertis=None):
    """Unified feed list -> [(feed_id, key, linie_service, name)] in list order. abertis: True = only
    streams on 30W (their bouquet); None = at DVB-T2 all others, at DAB all."""
    if abertis is None and profil.tip == 't2':
        abertis = False
    rez = []
    for _tp, feed, servicii in _feeduri_de_pus(profil, lista, memorate, stb, prinse, abertis):
        fid = _curata_id(feed.get('id'))
        nume_feed = nume_marcaj(profil, _nume.nume_feed(feed) or fid)
        ref = ref_marcaj(fid)
        rez.append((fid, _cheie('#SERVICE ' + ref), '#SERVICE %s%s' % (ref, nume_feed), nume_feed))
        for s, nume in zip(servicii, nume_afisate(servicii)):
            if profil.tip == 'dab':
                ref = ref_dab(profil, fid, s['sid'])
            else:
                ref = ref_t2(profil, feed, s)
            linie = '#SERVICE %s:%s' % (ref, nume)
            rez.append((fid, _cheie(linie), linie, nume))
    return rez


def _e_marcaj(cheie):
    """Any marker (isMarker flag in the second field), ours or set by a human or an editor."""
    parti = cheie.split(':')
    try:
        return len(parti) > 2 and int(parti[1]) & 64 == 64
    except ValueError:
        return False


def _nume_omului(linie, descriere, nume, scris, revendicat=False):
    """BEP0612A: name given by a human (from menu or PC editor) to an entry of ours, or None when the image name remains.
    enigma2 shows #DESCRIPTION if it exists, otherwise the name from the SERVICE line; an editor can write the new name
    in both. written = name set by the image last time (buchete-scrise.json): a name different from both it and the current
    one is the user's; this is how language changes pass through (the old image name is replaced). Without state (first
    rebuild after update), the previous rule remains: #DESCRIPTION different from the name in the SERVICE line and the image
    name. A recovered marker (renumbered by editor) with a name other than the image's is renamed by the user."""
    din_rand = _decodeaza_nume(_nume_din(linie)).strip()
    din_desc = _text_descriere(descriere)
    din_desc = None if din_desc is None else _text(din_desc)
    ales = din_desc.strip() if din_desc is not None and din_desc.strip() else din_rand
    if not ales or ales == nume:
        return None
    if scris is not None:
        return None if ales == scris else ales
    if revendicat:
        return ales
    if din_desc is not None and din_desc not in (_text(_nume_din(linie)), nume):
        return din_desc
    return None


def _revendica_marcaje(profil, vechi, chei_vechi, noi, dupa_cheie, scrise):
    """BEP0612A: our markers renumbered by a PC editor (1:64:1, 1:64:2, ... with plain name, like in the willi21
    bouquet) -> {old line index: our marker key}. A foreign marker is ours when the feed marker is missing
    from the bouquet and (a) has its name (the current one or the one written last time) or (b) sits right before
    a service of the feed. Otherwise, the rebuild leaves it as a user line and would add our marker again, after
    the feed services (duplicate)."""
    lipsa = {}           # key of our marker missing from the bouquet -> feed
    dupa_nume = {}
    for fid, cheie, _linie, nume in noi:
        if _e_marcaj_nostru(cheie) and cheie not in chei_vechi:
            lipsa[cheie] = fid
            dupa_nume.setdefault(nume, cheie)
            if scrise and scrise.get(cheie):
                dupa_nume.setdefault(scrise[cheie], cheie)
    if not lipsa:
        return {}
    marcaj_feed = dict((fid, cheie) for cheie, fid in lipsa.items())
    rez, luate = {}, set()
    for i, (linie, descriere) in enumerate(vechi):
        cheie = _cheie_normala(profil, linie)
        if not _e_marcaj(cheie) or _e_marcaj_nostru(cheie):
            continue
        din_desc = _text_descriere(descriere)
        nume = _text(din_desc).strip() if din_desc is not None and din_desc.strip() else \
            _decodeaza_nume(_nume_din(linie)).strip()
        al = dupa_nume.get(nume)
        if al is None and i + 1 < len(vechi):
            urm = dupa_cheie.get(_cheie_normala(profil, vechi[i + 1][0]))
            if urm is not None:
                al = marcaj_feed.get(urm[0])
        if al is not None and al not in luate:
            rez[i] = al
            luate.add(al)
    return rez


def compune(profil, text_vechi, noi, nume_buchet=None, scrise=None, stare=None):
    """New text of the bouquet. Preserves user order and entries.

    BEP0612A (07.12.2026, AS568, willi21): written = {key: image name} with entries written by previous rebuilds
    (citeste_scrise), or None (no state: everything missing is added, as before). An entry of ours written once and now missing
    from the bouquet was removed by the user (from menu, image editor, DreamboxEdit, or E-Channelizer): it is no
    longer added; new feed entries are added as before. state (dict) receives what must be remembered after rebuild:
    entries from the bouquet and those removed by the user, with the image name; an entry no longer in the feed also exits
    the state (if it returns to the feed, it is added again). Lines rewritten by an editor are recognized by the normalized
    key (_cheie_normala), markers renumbered by name or location (_revendica_marcaje), and the name given by the user
    (written by editor in SERVICE line and/or #DESCRIPTION) remains in #DESCRIPTION (_nume_omului)."""
    _, vechi = _intrari(text_vechi)
    dupa_cheie = dict((cheie, (fid, linie, nume)) for fid, cheie, linie, nume in noi)
    if scrise is not None:
        scrise = dict((_cheie_curenta(profil, k.replace('%3A', '%3a')), v) for k, v in scrise.items())
    if stare is None:
        stare = {}
    chei_vechi = [_cheie_normala(profil, linie) for linie, _d in vechi]
    revendicate = _revendica_marcaje(profil, vechi, set(chei_vechi), noi, dupa_cheie, scrise)
    folosite = set()
    rez = []          # [(feed_id or None, line, description)]
    for i, (linie, descriere) in enumerate(vechi):
        cheie = revendicate.get(i, chei_vechi[i])  # old port, other DAB format, editor format: location and name remain
        nostru = i in revendicate or al_nostru(profil, cheie) or _e_marcaj_nostru(cheie)
        if not nostru:
            rez.append((None, linie, descriere))
            continue
        if cheie not in dupa_cheie or cheie in folosite:
            continue   # feed or station no longer exists
        fid, linie_noua, nume = dupa_cheie[cheie]
        folosite.add(cheie)
        stare[cheie] = nume
        al_omului = _nume_omului(linie, descriere, nume, scrise.get(cheie) if scrise else None, i in revendicate)
        if al_omului:
            # renamed by user: remains in #DESCRIPTION (enigma2 shows it); SERVICE line remains in image format
            desc = '#DESCRIPTION %s' % al_omului
        else:
            desc = '#DESCRIPTION %s' % nume
        rez.append((fid, linie_noua, desc))
    for fid, cheie, linie, nume in noi:
        if cheie in folosite:
            continue
        if scrise is not None and cheie in scrise:
            stare[cheie] = scrise[cheie]          # removed by user: does not return, but is remembered
            continue
        folosite.add(cheie)
        stare[cheie] = nume
        loc = len(rez)
        for i in range(len(rez) - 1, -1, -1):
            if rez[i][0] == fid:
                loc = i + 1
                break
        rez.insert(loc, (fid, linie, '#DESCRIPTION %s' % nume))
    if scrise:
        # removed by user and missing for a while from the feed (transponder not locked at a scan, list without published stations): remain
        # remembered, otherwise they would return at the next rebuild with the full feed. What was in the bouquet and exited the feed
        # (removed by image, not user) is forgotten, so it returns when it reappears.
        in_buchet = set(chei_vechi) | set(revendicate.values())
        for cheie, nume_scris in scrise.items():
            if cheie not in stare and cheie not in in_buchet:
                stare[cheie] = nume_scris
    # bouquet name in the receiver's language (on language change the bouquet is rebuilt: imagine.py, SEMN_LIMBA)
    linii = ['#NAME %s' % (nume_buchet or _tr(profil.nume_buchet))]
    for _, linie, desc in rez:
        linii.append(linie)
        if desc:
            linii.append(desc)
    return '\n'.join(linii) + '\n'


def linie_index(profil, fisier=None):
    return '#SERVICE 1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (profil.tip_index,
                                                                                fisier or profil.buchet)


def asigura_index(profil, director, fisier=None):
    """Add bouquet to bouquets.radio / bouquets.tv only if missing. -> True if written."""
    cale = os.path.join(director, profil.index_buchete)
    text = _citeste_text(cale)
    if text is not None and ('"%s"' % (fisier or profil.buchet)) in text:
        return False
    if text is None:
        text = '#NAME %s\n' % ('Bouquets (Radio)' if profil.tip_index == 2 else 'Bouquets (TV)')
    if not text.endswith('\n'):
        text += '\n'
    text += linie_index(profil, fisier) + '\n'
    scrie_atomic(cale, _octeti_text(text))
    return True


def scoate_din_index(profil, director, fisier):
    """Remove from the profile index (bouquets.radio / bouquets.tv) the lines that point to `fisier`; the rest remains
    byte by byte. -> True if written."""
    cale = os.path.join(director, profil.index_buchete)
    text = _citeste_text(cale)
    semn = 'FROM BOUQUET "%s"' % fisier
    if not text or semn not in text:
        return False
    randuri = text.splitlines(True)
    ramase = [r for r in randuri if not (r.lstrip().upper().startswith('#SERVICE ') and semn in r)]
    if len(ramase) == len(randuri):
        return False
    scrie_atomic(cale, _octeti_text(''.join(ramase)))
    return True


# RPA0612A (AS568, willi21, DM920, 06.12.2026): sign (in profile data folder) that the bouquet has been added
# to the channel list once; same name as image.SEMN_BUCHET for main bouquet, “buchet-pus.<file>" for
# others (Abertis)
SEMN_PUS = 'buchet-pus'


def _semn_pus(profil, fisier, director_date=None):
    return os.path.join(director_date or profil.director,
                        SEMN_PUS if fisier == profil.buchet else SEMN_PUS + '.' + fisier)


def scos_de_om(profil, director, fisier, director_date=None):
    """True when the bouquet has been added to the channel list once (the sign) and is now missing from bouquets.tv /
    bouquets.radio: the user removed it (from menu, image channel editor, or DreamboxEdit / E-Channelizer). Then
    neither the scan (nor the all-satellite scan), nor the daily list download, nor boot will write it or put it back;
    only the user brings it back, with BLUE “Rebuild bouquets” from the DAB+ / DVB-T2 satellite screen."""
    if not os.path.exists(_semn_pus(profil, fisier, director_date)):
        return False
    text = _citeste_text(os.path.join(director, profil.index_buchete))
    if isinstance(text, bytes):
        text = text.decode('utf-8', 'replace')
    return not (text and ('"%s"' % fisier) in text)


def marcheaza_inainte_de_stergere(director, fisier):
    """Imported and older lists can contain a bouquet without its first-scan marker.

    Record that it existed before unlinking it. The index still decides whether
    it was removed, so a failed edit or a restore keeps the bouquet active.
    """
    if fisier == _profil.DAB.buchet:
        profil = _profil.DAB
    elif fisier in (_profil.T2.buchet, BUCHET_ABERTIS):
        profil = _profil.T2
    else:
        return
    _pune_semn(profil, fisier, os.path.join(director, os.path.basename(profil.director)))


def _pune_semn(profil, fisier, director_date=None):
    cale = _semn_pus(profil, fisier, director_date)
    if os.path.exists(cale):
        return
    try:
        if not os.path.isdir(os.path.dirname(cale)):
            os.makedirs(os.path.dirname(cale))
        scrie_atomic(cale, b'')
    except OSError:
        jurnal.eroare(profil.eticheta, 'semnul buchetului %s' % fisier)


# BEP0612A (07.12.2026): entries (channels and markers) written by the image in each profile bouquet, with the name set
# by the image: {file: {key: name}}, in the profile data folder. An entry written once and removed by the user does
# not return on rebuild (compune); BLUE “Rebuild bouquets” (readuce=True) starts over.
FISIER_SCRISE = 'buchete-scrise.json'


def cale_scrise(profil, director_date=None):
    return os.path.join(director_date or profil.director, FISIER_SCRISE)


def _citeste_toate_scrise(profil, director_date=None):
    try:
        with open(cale_scrise(profil, director_date), 'rb') as f:
            date = json.loads(f.read(4 * 1024 * 1024).decode('utf-8'))
        return date if isinstance(date, dict) else {}
    except Exception:
        return {}


def citeste_scrise(profil, fisier, director_date=None):
    """{key: name} written by the image in `fisier` during previous rebuilds, or None if unknown (missing or
    corrupted state file, bouquet never written with this version)."""
    d = _citeste_toate_scrise(profil, director_date).get(fisier)
    return d if isinstance(d, dict) else None


def salveaza_scrise(profil, fisier, stare, director_date=None):
    """Remember what was written in `fisier` (state from compose). -> True if the state file changed."""
    toate = _citeste_toate_scrise(profil, director_date)
    if toate.get(fisier) == stare:
        return False
    toate[fisier] = stare
    scrie_atomic(cale_scrise(profil, director_date),
                 (json.dumps(toate, ensure_ascii=False, indent=0, sort_keys=True) + '\n').encode('utf-8'))
    return True


def reface(profil, lista, director=None, director_date=None, reincarca=True, index=True, readuce=False):
    """Write bouquet and index. -> {'schimbat': bool, 'intrari': n, 'feeduri': n}. Do not throw. index=False: only bouquets,
    no new lines in bouquets.tv / bouquets.radio. A bouquet removed by the user from the list (scos_de_om) is no longer written and
    does not return to the index (RPA0612A); readuce=True (BLUE “Rebuild bouquets”, requested by user) puts it back.
    BEP0612A: a channel or marker removed by the user from a bouquet remaining in the list is no longer added (buchete-scrise.json);
    readuce=True puts them all back."""
    rez = {'schimbat': False, 'intrari': 0, 'feeduri': 0}
    director = director or DIRECTOR_ENIGMA2
    try:
        memorate = citeste_servicii(profil, director_date)
        stb = citeste_servicii_stb(profil, director_date)
        cu_programe = any(f.get('programe') for t in lista.get('transpondere', []) for f in t.get('feeduri', []))
        prinse = transpondere_prinse(profil, director_date) if (stb or cu_programe) else None
        noi = intrari_noi(profil, lista, memorate, stb, prinse)
        noi_ab = intrari_noi(profil, lista, memorate, stb, prinse, abertis=True) if profil.tip == 't2' else []
        rez['feeduri'] = len(set(fid for fid, _, _, _ in noi + noi_ab))
        rez['intrari'] = len([1 for _, c, _, _ in noi + noi_ab if not _e_marcaj_nostru(c)])
        schimbat = False
        de_scris = [(profil.buchet, None, noi)]
        # bouquet of 30W streams: made at their first program, rebuilt as long as it exists (an emptied one remains empty); it
        # is a TV bouquet, so only for the T2 profile. The DAB profile does not touch it: otherwise it would remove its group
        # markers (not its own) and link it in bouquets.radio; it removes the line left there since then.
        if profil.tip == 't2':
            if noi_ab or os.path.exists(os.path.join(director, BUCHET_ABERTIS)):
                de_scris.append((BUCHET_ABERTIS, NUME_BUCHET_ABERTIS, noi_ab))
        elif scoate_din_index(profil, director, BUCHET_ABERTIS):
            schimbat = True
        for fisier, nume_b, intrari in de_scris:
            if not readuce and scos_de_om(profil, director, fisier, director_date):
                # removed by user: file is no longer written (otherwise it would remain outside, with new entries) and does not return.
                rez.setdefault('scoase', []).append(fisier)
                continue
            cale = os.path.join(director, fisier)
            vechi = _citeste_text(cale)
            # without file (or requested by user) the bouquet is made in full, as before.
            scrise = None if (readuce or vechi is None) else citeste_scrise(profil, fisier, director_date)
            stare = {}
            nou = compune(profil, vechi or '', intrari, nume_b, scrise=scrise, stare=stare)
            if nou != vechi:
                scrie_atomic(cale, _octeti_text(nou))
                schimbat = True
            try:
                salveaza_scrise(profil, fisier, stare, director_date)
            except (IOError, OSError):
                jurnal.eroare(profil.eticheta, 'starea buchetului %s' % fisier)
            if (index or readuce) and asigura_index(profil, director, fisier):
                schimbat = True
            if index or readuce:
                _pune_semn(profil, fisier, director_date)
        rez['schimbat'] = schimbat
        if schimbat:
            jurnal.noteaza(profil.eticheta, 'buchet refacut: %d intrari din %d feed-uri'
                           % (rez['intrari'], rez['feeduri']))
            if reincarca:
                reincarca_buchete()
    except Exception:
        jurnal.eroare(profil.eticheta, 'refacerea buchetelor')
        rez['eroare'] = True
    return rez


def reincarca_buchete():
    try:
        from enigma import eDVBDB
        eDVBDB.getInstance().reloadBouquets()
    except Exception:
        jurnal.eroare('buchete', 'reloadBouquets')


# ---------------------------------------------------------------- FAL1612K: the satellite twin of a terrestrial channel
#
# A list for a terrestrial-tuner receiver (native DVB-T refs, namespace 0xEEEE0000, no stream path)
# fails on a satellite-only receiver. The same programme often arrives via satellite through our T2
# relay: the "DVB-T2 from satellite" bouquet (and Abertis 30W) carries it with SID/TSID/ONID from
# PAT/SDT of decapsulated T2 mux (t2/motor/releu_t2.py, PSI.servicii), so terrestrial and our references
# share the triple. ONID is 0 if relay saved list before SDT arrival. Black-screen message
# (Components/HdsEcranNegru.py, verdict fara_tuner_tip) offers that twin. Read only on verdict fire; parsed
# bouquets stored per file (path+mtime+size), so 2 watcher does stat, not read.

BUCHETE_PERECHE = ('userbouquet.hds_t2.tv', BUCHET_ABERTIS)
_PERECHI = {}       # path -> ((mtime, size), [(sid, tsid, onid, ref, name, file), ...])


def _servicii_flux(cale):
    """[(sid, tsid, onid, ref, name)] for the stream services (type 1, non-empty path) of a bouquet file."""
    try:
        st = os.stat(cale)
    except OSError:
        _PERECHI.pop(cale, None)
        return []
    semn = (st.st_mtime, st.st_size)
    memorat = _PERECHI.get(cale)
    if memorat is not None and memorat[0] == semn:
        return memorat[1]
    text = _citeste_text(cale) or ''
    rez = []
    linii = text.splitlines()
    for i, linie in enumerate(linii):
        if not (linie.startswith('#SERVICE ') or linie.startswith('#SERVICE: ')):
            continue
        ref = _ref_din_linie(linie)
        parti = ref.split(':')
        if len(parti) < 11 or parti[0] != '1' or not parti[10].strip():
            continue
        try:
            sid, tsid, onid = int(parti[3], 16), int(parti[4], 16), int(parti[5], 16)
        except ValueError:
            continue
        if not sid:
            continue
        nume = None
        if i + 1 < len(linii) and linii[i + 1].startswith('#DESCRIPTION'):
            nume = _text_descriere(linii[i + 1])
        if not nume:
            nume = _decodeaza_nume(_nume_din(linie))
        rez.append((sid, tsid, onid, ref, _text(nume or '').strip(), os.path.basename(cale)))
    _PERECHI[cale] = (semn, rez)
    return rez


def pereche_satelit(sid, tsid, onid, director=None):
    """(ref, name, bouquet file) of the stream service in our satellite bouquets (BUCHETE_PERECHE) carrying the same
    programme as a terrestrial reference, or None. In order, each tier only when exactly one service matches:
    same SID/TSID/ONID; same SID/ONID (the TSID of a regional mux can differ from the one carried on satellite); same
    SID and TSID on a service saved without ONID (0, list saved before the SDT). Ambiguous matches give None: offering
    the wrong channel is worse than offering none."""
    sid, tsid, onid = _int(sid), _int(tsid), _int(onid)
    if not sid:
        return None
    director = director or DIRECTOR_ENIGMA2
    toate = []
    for fisier in BUCHETE_PERECHE:
        toate.extend(_servicii_flux(os.path.join(director, fisier)))
    cu_sid = [x for x in toate if x[0] == sid]
    trepte = (
        lambda t, o: t == tsid and o == onid,
        lambda t, o: bool(onid) and o == onid,
        lambda t, o: not o and bool(tsid) and t == tsid,
    )
    for potrivit in trepte:
        gasite = dict(((x[3], (x[3], x[4], x[5])) for x in cu_sid if potrivit(x[1], x[2])))
        if len(gasite) == 1:
            return list(gasite.values())[0]
        if gasite:
            return None
    return None
