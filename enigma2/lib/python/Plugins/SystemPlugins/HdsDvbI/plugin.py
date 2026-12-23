# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsDvbI — DVB-I support integrated into the HDSatelit image.

DVB-I (ETSI TS 103 669): linear TV channels delivered via internet (HLS/DASH/TS).
Written from scratch.

DVB-I: country lists chosen from DVB-I registries (Components/HdsDvbIRegistru, HdsDvbISetari), a single
TV bouquet "Internet channels (DVB-I)" in the region's LCN order (Components/HdsDvbILegare), in the factory list;
if removed by the user from the channel list it does not return automatically (CALE_SCOASA flag, Components/HdsDvbISetari),
until the "Show list in channel list" row is set back (DVB-I screen,
web page); addresses with encoded ':' (%3a) and reloaded bouquets (reloadBouquets); status for channel list,
bar, internet switch and web (Components/HdsDvbIDate); channels tested in-house (Components/HdsDvbIIncercare)
at 6 hours, on demand and after VPN change; at session start, internet switch (Components/HdsDvbIRezerva).

EPG2 (0.7.7, 058499 support, 16.11 02:45 coordinator decision, 2 variant): only channels that can work enter the bouquet. Addresses
that are not channels (Vimeo clips with duration and DASH-IF test images, HdsDvbIIncercare.felScos) do not enter at all and are
not attempted; channels that failed the in-house test (disabled for country, dead addresses, no response) remain hidden until
the next successful attempt: they remain in DVB-I status (web list shows them, the attempt retries them at every reload,
INCERCARE_ASCUNSE_S), and the bouquet is rewritten without downloading when something changes. Everything on the background
thread, with a timeout per channel (TERMEN_CANAL_S) and one for the whole test (TERMEN_INCERCARI_S); in the log a single row
per bouquet, with how many were removed and how many were hidden, and why.

DVI2 (0.8.0, Eduard 26.11.2026 17:32-17:34): lists from all countries also come with test lists
(Components/HdsDvbISetari); channels disabled for the country are no longer hidden (they can be started with VPN), but have a label with
their list's country ("country" in the list and channel in DVB-I status) when it differs from the chosen country. Test lists do not trigger
automatic satellite -> internet switch.

Integrare:
  - Autostart at boot Enigma2 (PluginDescriptor.WHERE_AUTOSTART)
  - Does NOT appear in Plugin Browser (no WHERE_PLUGINMENU)
  - Menu: HDSatelit → Sources → DVB-I
  - Config: /etc/enigma2/hdsdvbi.conf
  - Bouquet generat: /etc/enigma2/userbouquet.hdsdvbi.tv
                     /etc/enigma2/userbouquet.hdsdvbi.radio
"""
from __future__ import absolute_import, unicode_literals
import os
import copy
import tempfile
import threading
import time
import xml.etree.ElementTree as ET

try:
    from urllib.request import Request, urlopen
    from urllib.error import URLError, HTTPError
except ImportError:
    from urllib2 import Request, urlopen, URLError, HTTPError

from Plugins.Plugin import PluginDescriptor

# ---------------------------------------------------------------- constants
VERSIUNE             = '0.1.0'
CALE_CONFIG          = '/etc/enigma2/hdsdvbi.conf'
CALE_BOUQUET_TV      = '/etc/enigma2/userbouquet.hdsdvbi.tv'
CALE_BOUQUET_RADIO   = '/etc/enigma2/userbouquet.hdsdvbi.radio'
CALE_BOUQUETS_TV     = '/etc/enigma2/bouquets.tv'
CALE_BOUQUETS_RADIO  = '/etc/enigma2/bouquets.radio'
CALE_SCOASA          = '/etc/enigma2/hdsdvbi.scoasa'   # lists removed by the user from the channel list (tv, radio)
USER_AGENT           = 'HDSatelit/%s DVB-I/1.0 (hdsatelit.com)' % VERSIUNE
TIMP_FETCH           = 15.0
MAX_LISTA            = 4 * 1024 * 1024
INTERVAL_REFRESH_SEC = 3600   # 1 time
# PRF0212A (02.12.2026, ZGEMMA H8.2H Plus .129): the first reload after boot waited only 10 s, so its thread took 23-50
# % of the CPU (and Python lock) just as the interface was building its screens (30-90 s from its start); the web API
# came at 83-90 s. Now: at least PRIMA_MIN_S, then until sessionstart says the interface is ready (_INTERFACE_READY:
# channel bar done, a channel started or standby, main loop at LA_RAND time or row), but no more than PRIMA_MAX_S
# (receiver without channels, interface that doesn't reach the bar). The DVB-I list and channels remain as they were
# until then, like between two reloads.
PRIMA_MIN_S = 10
PRIMA_MAX_S = 300
PAS_ASTEPTARE_S = 2
_INTERFATA_GATA = [False]

# Namespace-uri DVB-I (ETSI TS 103 669)
_NS = [
    'urn:dvb:metadata:serviceDiscovery:2023',
    'urn:dvb:metadata:serviceDiscovery:2021',
    'urn:dvb:metadata:serviceDiscovery:2019',
]

# Predefined DVB-I lists (optionally activated from config).
# HDSatelit: those 14 old URLs here did NOT resolve DNS at all (verified with
# nslookup and socket.gethostbyname on all 14 -- they seemed guessed after a plausible pattern
# "dvb-i.<domain>/service-list", not actually researched). Replaced with 7 REAL addresses,
# verified one by one (HTTP 200, valid DVB-I XML content, downloaded and inspected) from the
# official DVB-I registry (https://competition-csr.dvb-i.tv/api/query, endpoint recommended by
# DVB itself for development/testing). A registry changes over time -- if any no longer responds
# to a subsequent check, the current list is requested again from the above endpoint, not guessing
# new addresses by pattern.
LISTE_PREDEFINITE = [
    ('babeleye',     'https://aws.onscreenpublisher.co.uk/dvb-i/api/serviceList/dvbUICompetition', 'DVB-I Competition (OnScreen Publishing)', 'INT'),
    ('ccma',         'https://dvbi-statics.3cat.cat/servicelist/pilot_dvbi_3cat.xml?version=1.0',  '3Cat / CCMA Catalonia',                    'ES'),
    ('sofia',        'https://apps-demo.dtv.fi/dvbi/public/Finnish-DVB-T-Demo/c9ffaaf1069677fc07a5ec61c2f8b6da/tagsofiadigitalcom2024finlanddttv.xml', 'Sofia Digital DVB-T Demo', 'FI'),
    ('freeview_nz',  'https://slr.switch.tv/static/servicelists/dvbi_service_list_uat.xml',        'Freeview New Zealand (UAT)',               'NZ'),
    ('saorview',     'https://dvbipoc.private.saorview.ie/dvb-i/api/serviceList/saorview',          'Saorview Irlanda',                         'IE'),
    ('getmeradio_uk','https://dvbi01-uk.getmeradio.com/unitedkingdom.xml',                          'Get Me Radio - Marea Britanie',            'GB'),
    ('getmeradio_us','https://dvbi01-uk.getmeradio.com/unitedstatesofamerica.xml',                  'Get Me Radio - SUA',                       'US'),
]


# ---------------------------------------------------------------- fetch + parse DVB-I
# 0.2.5: the text "clock is behind" (Components/HdsCeasHttps.py) when a list failed to reload due to the receiver's
# clock; reincarca_acum gives it to the screen instead of "finished successfully". It clears at every reload.
_ULTIMA_EROARE_CEAS = [None]
# 0.2.8: True when at the last reload NO configured list could be downloaded. Then bouquets are
# not rewritten (previously they became empty and the good previous DVB-I channels were lost until the next successful
# reload), the channel list is not reloaded, and reincarca_acum tells the screen T_NICIO_LISTA instead of "finished
# successfully". A downloaded list, even without any channel, is written as before (it is its response).
_TOATE_AU_CAZUT = [False]
# 0.6.2: True when at the last reload there was no list to download (no country, no checked lists, no own addresses).
# The reload "succeeds" without doing anything; Components/HdsDvbISetari.reload reads it after, so the DVB-I
# Reload Now screen and web page no longer say "finished successfully".
_FARA_LISTE = [False]
# DVJ (15.11.2026): error text of the last failed download (_fetch no longer writes to log: lists that don't respond
# are noted by Components/HdsDvbISurse, one row at the first failure and at most one per day, with increasing pause)
_ULTIMA_EROARE_FETCH = [None]
_ULTIMO_COD_FETCH = [None]


def N_(text):
    """Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: text is translated upon use."""
    return text


T_NICIO_LISTA = N_("Nicio listă DVB-I nu s-a putut descărca. Canalele DVB-I de dinainte rămân.")


def _t(text):
    try:
        return _(text)
    except NameError:
        return text


def _mesaj_ceas(eroare):
    try:
        from Components import HdsCeasHttps
        return HdsCeasHttps.mesaj(eroare)
    except Exception:
        return None


def _fetch(url):
    """Download the DVB-I list URL. -> bytes or None on error (its text in _LAST_FETCH_ERROR)."""
    _ULTIMA_EROARE_FETCH[0] = None
    _ULTIMO_COD_FETCH[0] = None
    from Components import HdsDvbIItalia as Italia
    if url == Italia.MEDIASET_ADRESA:
        return Italia.mediasetXml()
    if url == Italia.RTL_ADRESA:
        return Italia.listaXml(numai_rtl=True)
    if url in (Italia.ADRESA, Italia.VECHIE):
        return Italia.listaXml()
    try:
        req = Request(url, headers={
            'User-Agent': USER_AGENT,
            'Accept': 'application/xml, text/xml, */*',
        })
        r = urlopen(req, timeout=TIMP_FETCH)
        try:
            date = r.read(MAX_LISTA + 1)
        finally:
            r.close()
        if len(date) > MAX_LISTA:
            _ULTIMA_EROARE_FETCH[0] = 'lista prea mare'
            return None
        return date
    except (HTTPError, URLError, Exception) as e:
        if isinstance(e, HTTPError):
            _ULTIMO_COD_FETCH[0] = e.code
            e.close()
        _ULTIMA_EROARE_FETCH[0] = str(e) or e.__class__.__name__
        ceas = _mesaj_ceas(e)
        if ceas:
            _ULTIMA_EROARE_CEAS[0] = ceas
        return None


def _text_element(el):
    return (el.text or '').strip()


def _itereaza(el, tag_local):
    """Iterate all descendants with the given local tag (regardless of namespace)."""
    for copil in el.iter():
        tl = copil.tag.split('}')[-1] if '}' in copil.tag else copil.tag
        if tl == tag_local:
            yield copil


def _url_din_service_instance(el_inst):
    """Search for stream URL in a <ServiceInstance>, after real forms found
    by inspecting 6 real DVB-I lists, in production, downloaded from the official
    DVB-I registry (not assumed, not guessed by name): schema 2019-2023 (older, used by
    initial code) uses <Locator href="..."/>; current schema 2024-2025 uses other forms:
      - <DASHDeliveryParameters><UriBasedLocation><...:URI>url</...:URI></UriBasedLocation></DASHDeliveryParameters>
      - <OtherDeliveryParameters extensionName="vnd.apple.mpegurl">
            <hls:UriBasedLocation><...:URI>url</...:URI></hls:UriBasedLocation>
        </OtherDeliveryParameters>   (fluxuri HLS/m3u8)
      - <IdentifierBasedDeliveryParameters contentType="audio/mpeg">url</IdentifierBasedDeliveryParameters> (direct
        text, often used for radio)
    <DVBTDeliveryParameters> (classic DVB-T triplet, not URL) is intentionally ignored -- it is not IP delivery."""
    # 1. old schema: Locator with href/src/uri or text
    for el_loc in _itereaza(el_inst, 'Locator'):
        for attr in ('href', 'src', 'uri'):
            v = el_loc.get(attr, '').strip()
            if v.startswith(('http://', 'https://')):
                return v
        if _text_element(el_loc).startswith(('http://', 'https://')):
            return _text_element(el_loc)

    # 2. current schema: DASH/HLS ("Other") -- both have a <...:UriBasedLocation> with
    #    a <...:URI> child containing the URL text, regardless of namespace prefix
    for el_uri_loc in _itereaza(el_inst, 'UriBasedLocation'):
        for el_uri in _itereaza(el_uri_loc, 'URI'):
            v = _text_element(el_uri)
            if v.startswith(('http://', 'https://')):
                return v

    # 3. current schema, simple radio: IdentifierBasedDeliveryParameters with URL as direct text
    for el_id in _itereaza(el_inst, 'IdentifierBasedDeliveryParameters'):
        v = _text_element(el_id)
        if v.startswith(('http://', 'https://')):
            return v

    # 4. generic fallback for future schema variants: any known element with URL attribute
    for tag in ('ContentLocator', 'Availability', 'StreamSource'):
        for el_alt in _itereaza(el_inst, tag):
            for attr in ('href', 'src', 'uri'):
                v = el_alt.get(attr, '').strip()
                if v.startswith(('http://', 'https://')):
                    return v
    return ''


def _id_stabil_serviciu(nume, url_flux):
    """Stable ID (16 bits) derived from URL, NOT a sequential counter that resets at every
    refresh -- previously, two parser runs could give the same service at different indexes if
    the XML order changed in the meantime (services added/removed at source), which broke the
    channel reference saved by enigma2 (last seen channel, timers). Now the same URL always gives
    the same id, regardless of its position in the document or subsequent refreshes."""
    import binascii
    date = (url_flux or nume).encode('utf-8', 'replace')
    return (binascii.crc32(date) & 0xFFFF) or 1  # never 0 (reserved/empty in enigma2 references)


def _areDoctypeSuspect(xml_bytes):
    """HDSatelit: xml.etree.
    ElementTree.fromstring() (stdlib) is NOT implicitly protected against XML entity bombs
    ("billion laughs", officially documented by Python) -- a few KB DOCTYPE can define
    entities that expand to GB on parsing, far above the MAX_LISTA limit (which limits only
    DOWNLOAD, not expansion on PARSING; a receiver with ~244 MB measured memory could
    lock/crash enigma2). Requires compromising one of the configured servers (fetch is over
    HTTPS everywhere, TLS blocks a simple man-in-the-middle) -- but at least one is explicitly
    a test/demo endpoint, more plausible to be compromised than a production
    one. Real DVB-I schemas (ETSI TS 103 669) never use DOCTYPE/ENTITY -- rejecting them loses
    nothing legitimate. Verification on RAW BYTES, before any parsing/decoding -- not on
    internal attributes of the expat module (there is no stable, documented way to inject a
    custom expat parser into ET.XMLParser starting with Python 3.8, and the internal attribute
    used by `defusedxml` for this proved to differ between Python versions on direct check
    -- hence the choice NOT to add `defusedxml` as a new dependency, but to reject early,
    portably, any document that might contain an entity definition)."""
    prefix = (xml_bytes or b'')[:8192].lower()
    return b'<!doctype' in prefix or b'<!entity' in prefix


def _parseaza_servicii(xml_bytes, url_baza='', aplicatii=None, sigle=None, fluxuri_5002=None):
    """Parse DVB-I XML -> list of (id_stabil, name, url_flux, type) where type: 'tv'/'radio'."""
    servicii = []
    if _areDoctypeSuspect(xml_bytes):
        print('[HdsDvbI] XML respins: contine DOCTYPE/ENTITY (posibila bomba de entitati)')
        return servicii
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        print('[HdsDvbI] XML invalid: %s' % e)
        return servicii

    # Gaseste namespace-ul
    ns = ''
    for n in _NS:
        if root.tag == ('{%s}ServiceList' % n) or root.tag.endswith('}ServiceList'):
            ns = n
            break

    id_folosite = set()
    for el_svc in _itereaza(root, 'Service'):
        # Name
        nume = ''
        for el_dn in _itereaza(el_svc, 'DisplayName'):
            if _text_element(el_dn):
                nume = _text_element(el_dn)
                break
        if not nume:
            for el_n in _itereaza(el_svc, 'Name'):
                if _text_element(el_n):
                    nume = _text_element(el_n)
                    break
        if not nume:
            for el_n in _itereaza(el_svc, 'ServiceName'):  # name used by current schema (2024-2025)
                if _text_element(el_n):
                    nume = _text_element(el_n)
                    break
        if not nume:
            continue

        # Service type
        tip = 'tv'
        for el_tip in _itereaza(el_svc, 'ServiceType'):
            t = (el_tip.get('href', '') or _text_element(el_tip)).lower()
            if 'radio' in t or 'audio' in t:
                tip = 'radio'
                break

        # Stream URL: HDSatelit -- previously it searched once throughout the Service and
        # stopped at the first Locator found anywhere in the subtree (not necessarily the best one);
        # now it traverses each <ServiceInstance> in DVB-I priority order ("priority" attribute, smaller
        # number = preferred; those without attribute go last) and takes the first one that actually
        # produces a valid stream URL -- if the first source (e.g. main CDN) has no usable URL, it moves
        # to the next instead of giving up on the whole service.
        instante = list(_itereaza(el_svc, 'ServiceInstance'))
        instante.sort(key=lambda el: int(el.get('priority') or 999999))
        url_flux = ''
        for el_inst in instante:
            url_flux = _url_din_service_instance(el_inst)
            if url_flux:
                break

        if not url_flux:
            continue  # e.g. only DVBTDeliveryParameters (classic triplet, not IP delivery) -- normal, skip
        # DRM0612A: protected channels (DRM) that the station also provides in clear, on its page (ANT1, Alpha, Skai, Star from
        # the Greek list): the clear address of the station enters instead of the protected one, so the row starts
        try:
            from Components.HdsDvbIClar import clar as _clar
            url_flux = _clar(url_flux)
        except ImportError:
            pass

        id_serviciu = _id_stabil_serviciu(nume, url_flux)
        # Keep the original service ID but index all metadata by the URL actually played.
        if tip == 'tv' and fluxuri_5002:
            url_flux = fluxuri_5002.get(url_flux, url_flux)
        while id_serviciu in id_folosite:  # rare collision of CRC32 on 16 bits -- we keep uniqueness
            id_serviciu = (id_serviciu + 1) & 0xFFFF or 1
        id_folosite.add(id_serviciu)

        servicii.append((id_serviciu, nume, url_flux, tip))
        if sigle is not None:
            from Components.HdsDvbISigle import din_element as sigla_din_element
            sigla = sigla_din_element(el_svc, el_inst, url_baza)
            if sigla:
                sigle.setdefault(url_flux, sigla)
        if aplicatii is not None:
            try:
                from Components.HdsDvbIHbbtv import din_element
                linked = din_element(el_svc, el_inst, url_baza)
                if linked:
                    aplicatii.setdefault(url_flux, linked)
            except ImportError:
                pass

    return servicii


def _url_codificat(url):
    """Encode URL for enigma2 reference: '%', space and ':'. Reference is split by ':' (lib/service/service.cpp),
    so without '%3a' the address "https://..." became the path "https" and the channel did not start."""
    return url.replace('%', '%25').replace(' ', '%20').replace(':', '%3a')


# bouquet #SERVICE row is read in char line[256] (lib/dvb/db.cpp, loadBouquet): a longer row gets corrupted
LUNGIME_RAND_MAX = 255


def _linie_sigura(text):
    """HDSatelit: a <DisplayName>/stream URL
    from an external DVB-I XML can contain, legitimately from an XML point of view, any character
    inside an element's text -- including \\r/\\n. `_text_element()` (above) only does `.strip()`,
    which cleans STRICTLY the ends, not newlines in the middle; `_url_codificat()` does not
    touch \\r/\\n at all. Without this cleaning, `_genereaza_bouquet()` wrote `nume`/`url_flux`
    UNCHANGED directly into the bouquet file lines -- a malicious or compromised DVB-I
    source (one of the 7 predefined endpoints, or a user's own URL) could inject its own,
    ARBITRARY #SERVICE/#DESCRIPTION lines into the user's bouquet (fake channels/spoofing),
    undetectable by the deduplication above (which works on structured tuples, not on the
    final text written to file). CONFIRMED with a direct test (XML crafted, fake #SERVICE
    line successfully injected before this fix) -- not just assumed. Does not change the
    meaning of legitimate text (without CR/LF, a normal name/URL remains identical)."""
    return (text or '').replace('\r', ' ').replace('\n', ' ').strip()


def ref_serviciu(idx, url_flux, tip='tv', externe=()):
    """Use one service reference for the bouquet, channel state and satellite fallback."""
    player = 5002 if tip == 'tv' and url_flux in externe else 4097
    return '%d:0:%d:%X:0:0:0:0:0:0:%s' % (player, 2 if tip == 'radio' else 1, idx + 1,
                                         _url_codificat(_linie_sigura(url_flux)))


# how many rows were left out at the last bouquet write, being too long for the kernel (LUNGIME_RAND_MAX)
_SARITE_LUNGI = [0]


def _genereaza_bouquet(servicii_tv, servicii_radio, nume_tv='DVB-I TV', lungime_max=LUNGIME_RAND_MAX, externe=()):
    """Generate bouquet file content for enigma2. #SERVICE rows longer than LUNGIME_RAND_MAX do not enter
    (it would break kernel reading); how many remained out is in _SKIPPED_LONG."""
    _SARITE_LUNGI[0] = 0

    def linii(nume_buchet, servicii, tip):
        rez = ['#NAME %s' % _linie_sigura(nume_buchet)]
        for idx, nume, url_flux, _tip in servicii:
            if _tip == 'marcaj':
                # TODO 1883: country group marker (lists from all countries), with country name
                rez.append('#SERVICE 1:64:%d:0:0:0:0:0:0:0::%s' % (idx, _linie_sigura(nume)))
                rez.append('#DESCRIPTION %s' % _linie_sigura(nume))
                continue
            rand = '#SERVICE %s' % ref_serviciu(idx, url_flux, tip, externe)
            if len(rand.encode('utf-8')) > lungime_max:
                _SARITE_LUNGI[0] += 1
                continue
            rez.append(rand)
            rez.append('#DESCRIPTION %s' % _linie_sigura(nume))
        return '\n'.join(rez) + '\n'

    return linii(nume_tv, servicii_tv, 'tv'), linii('DVB-I Radio', servicii_radio, 'radio')


def _repara_tipul_radio(continut, fisier):
    """In bouquets.radio the `fisier` bouquet row written with TV type (#SERVICE 1:7:1:...) switches to radio
    type (#SERVICE 1:7:2:...). Other rows and line endings remain untouched."""
    gresit, bun = '#SERVICE 1:7:1:', '#SERVICE 1:7:2:'
    cauta = 'FROM BOUQUET "%s"' % fisier
    randuri = continut.splitlines(True)
    for i, rand in enumerate(randuri):
        if rand.startswith(gresit) and cauta in rand:
            randuri[i] = bun + rand[len(gresit):]
    return ''.join(randuri)


def _scrieDacaDiferit(cale, continut, valida=None):
    """Compare bytes and replace atomically only the changed file, on the worker."""
    octeti = continut.encode('utf-8', 'surrogateescape')
    mod = 0o644
    try:
        mod = os.stat(cale).st_mode & 0o777
        with open(cale, 'rb') as f:
            if f.read() == octeti:
                return False
    except FileNotFoundError:
        pass
    fd, temporar = tempfile.mkstemp(prefix='.hdsdvbi-', dir=os.path.dirname(cale))
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(octeti)
        if valida is not None and not valida():
            return False
        os.chmod(temporar, mod)
        os.replace(temporar, cale)
        return True
    finally:
        if os.path.exists(temporar):
            os.unlink(temporar)


def _adauga_in_bouquets_master(cale_master, cale_bouquet_nou, nume_bouquet, valida=None):
    """Add reference to DVB-I bouquet in bouquets.tv or bouquets.radio if it doesn't already exist. In bouquets.radio the
    reference carries the radio type (1:7:2), like the image's favorites and other radio bouquets. Until 0.7.4 it was
    written there as 1:7:1 (TV type): the wrong row already written (or brought back by a settings copy or import) is
    repaired on the spot at every call; after writing comes reloadBouquets, so the list in memory takes it too."""
    fisier = os.path.basename(cale_bouquet_nou)
    tip = 2 if cale_master.endswith('.radio') or cale_master == CALE_BOUQUETS_RADIO else 1
    referinta = '#SERVICE 1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (tip, fisier)
    try:
        if os.path.exists(cale_master):
            # newline='': file line endings remain as they are (a repair does not rewrite the whole file)
            with open(cale_master, 'r', encoding='utf-8', errors='surrogateescape', newline='') as f:
                continut = f.read()
        else:
            continut = '#NAME Favourites\n'

        nou = continut
        if fisier not in continut:
            nou = continut.rstrip('\n') + '\n' + referinta + '\n'
        elif tip == 2:
            nou = _repara_tipul_radio(continut, fisier)
        if nou != continut:
            return _scrieDacaDiferit(cale_master, nou, valida)
        return False
    except (IOError, OSError) as e:
        print('[HdsDvbI] eroare bouquets master: %s' % e)
        raise


def _scoasa(fel):
    """DVB-I bouquet of type 'tv' / 'radio' removed by user from channel list (flag CALE_SCOASA, set by
    Components/HdsDvbISetari): no longer written or linked automatically. Read from file on every write, not from
    settings held by manager."""
    try:
        with open(CALE_SCOASA, 'r', encoding='utf-8', errors='replace') as f:
            return fel in f.read().split()
    except FileNotFoundError:
        return False


def _scoate_din_bouquets_master(cale_master, cale_bouquet, valida=None):
    """Remove DVB-I bouquet line from bouquets.tv / bouquets.radio; other lines and their endings remain.
    -> True if written."""
    cauta = 'FROM BOUQUET "%s"' % os.path.basename(cale_bouquet)
    try:
        with open(cale_master, 'r', encoding='utf-8', errors='surrogateescape', newline='') as f:
            continut = f.read()
    except FileNotFoundError:
        return False
    randuri = continut.splitlines(True)
    ramase = [r for r in randuri if not (r.startswith('#SERVICE') and cauta in r)]
    if len(ramase) == len(randuri):
        return False
    try:
        return _scrieDacaDiferit(cale_master, ''.join(ramase), valida)
    except (IOError, OSError) as e:
        print('[HdsDvbI] scoaterea din %s: %s' % (cale_master, e))
        raise


# ---------------------------------------------------------------- citire/scriere config
def _citeste_config():
    """Read /etc/enigma2/hdsdvbi.conf -> dict, with all keys (country, region, country lists removed or added,
    reserve; excluding chosen country, receiver country) via Components/HdsDvbISetari.read, same reading as screen
    and web page. Old reading below (only active, interval, predefined, url) lost the country: after a
    reboot, hourly reloading would not start ("no list configured"), and the bouquet remained the old
    one. Without settings module (PC tests), old reading."""
    S = _setari()
    if S is not None:
        try:
            return S.citeste(CALE_CONFIG)
        except Exception as e:
            print('[HdsDvbI] setarile: %s' % e)
    config = {
        'activ': 'da',
        'interval_refresh': str(INTERVAL_REFRESH_SEC),
        'url_uri': [],         # list of URLs added by user
        'predefinite': [],     # keys from LISTE_PREDEFINITE activated (e.g., 'bbc,ard')
    }
    if not os.path.exists(CALE_CONFIG):
        return config
    try:
        with open(CALE_CONFIG, 'r', encoding='utf-8', errors='replace') as f:
            for linie in f:
                linie = linie.strip()
                if not linie or linie.startswith('#'):
                    continue
                if '=' in linie:
                    cheie, val = linie.split('=', 1)
                    cheie = cheie.strip().lower()
                    val = val.strip()
                    if cheie == 'activ':
                        config['activ'] = val.lower()
                    elif cheie == 'interval_refresh':
                        config['interval_refresh'] = val
                    elif cheie == 'url':
                        if val:
                            config['url_uri'].append(val)
                    elif cheie == 'predefinite':
                        config['predefinite'] = [x.strip() for x in val.split(',') if x.strip()]
    except (IOError, OSError) as e:
        print('[HdsDvbI] eroare citire config: %s' % e)
    return config


def _scrie_config(config):
    """Write configuration to /etc/enigma2/hdsdvbi.conf."""
    linii = [
        '# Configurare HdsDvbI — HDSatelit DVB-I over Internet',
        '# activ = da / nu',
        'activ = %s' % config.get('activ', 'da'),
        '# interval_refresh = secunde intre reincarcari automate (0 = dezactivat)',
        'interval_refresh = %s' % config.get('interval_refresh', str(INTERVAL_REFRESH_SEC)),
        '# predefinite = cheile listelor predefinite separate prin virgula',
        '# Cheile disponibile: %s' % ', '.join(k for k, _, _, _ in LISTE_PREDEFINITE),
        'predefinite = %s' % ', '.join(config.get('predefinite', [])),
        '# url = URL personal DVB-I (adauga cate o linie pentru fiecare URL)',
    ]
    for url in config.get('url_uri', []):
        linii.append('url = %s' % url)
    try:
        with open(CALE_CONFIG, 'w', encoding='utf-8') as f:
            f.write('\n'.join(linii) + '\n')
    except (IOError, OSError) as e:
        print('[HdsDvbI] eroare scriere config: %s' % e)


# ---------------------------------------------------------------- manager principal
class HdsDvbIManager(object):
    """Manage DVB-I channel loading and updating."""

    def __init__(self):
        self._generatie = 0
        self._revizie = 0
        self._aplicata = 0
        self._programata = False
        self._io_activ = False
        self._pregatita = 0
        self._legare_id = 0
        self._aplicare_lacat = threading.Lock()
        self._eroare_reload = None
        self._config = _citeste_config()
        self._grupe = {}
        self._proba = set()
        self._thread = None
        self._activ  = True
        # single reload at a time (periodic thread and reload requested from screen or web)
        self._lacat = threading.Lock()
        self._vpn = None
        # registers responded with lists to the last query (_addresses): only then is "country has no lists" certain
        self._registru_raspuns = False
        # EPG2: what the last download yielded (bouquet is rewritten from it after a trial, without download) and addresses
        # hidden in the written bouquet
        self._ultim = None
        self._ascunse = None

    @property
    def _config(self):
        return self._config_curenta

    @_config.setter
    def _config(self, config):
        if config != getattr(self, '_config_curenta', None):
            self._generatie += 1
        self._config_curenta = copy.deepcopy(config)

    def _valida(self, u):
        return (self._activ and u.get('_generatie', self._generatie) == self._generatie
                and u.get('_config', self._config) == self._config)

    def _programeazaAplicarea(self):
        """Single UI application for all writes finished until the next tick."""
        if not self._activ or self._programata or self._revizie == self._aplicata:
            return
        self._programata = True

        def _reincarca_pe_firul_principal():
            from twisted.internet import reactor
            if not self._activ:
                self._programata = False
                return
            if not self._aplicare_lacat.acquire(False):
                reactor.callLater(0.05, _reincarca_pe_firul_principal)
                return
            self._programata = False
            try:
                if self._pregatita != self._generatie or self._revizie == self._aplicata:
                    return
                revizie = self._revizie
                from enigma import eDVBDB
                inceput = time.monotonic()
                eDVBDB.getInstance().reloadBouquets()
                self._aplicata = revizie
                self._eroare_reload = None
                print('[HdsDvbI] buchete aplicate: revizie=%d, reload=%d ms' %
                      (revizie, int((time.monotonic() - inceput) * 1000)))
            except Exception as e:
                # Do not consume revision: next request resumes application even with identical files.
                print('[HdsDvbI] reloadBouquets: %s' % e)
                self._eroare_reload = str(e)
                return
            finally:
                self._aplicare_lacat.release()
            _anuntaSchimbarea(lambda: self._activ)

        try:
            from twisted.internet import reactor
            reactor.callFromThread(_reincarca_pe_firul_principal)
        except Exception as e:
            self._programata = False
            self._eroare_reload = str(e)
            print('[HdsDvbI] programarea buchetelor: %s' % e)

    def _scrieFisier(self, cale, continut, valida):
        if _scrieDacaDiferit(cale, continut, valida):
            self._revizie += 1

    def _curataScoase(self, valida):
        """Deletion from native editor can also occur during a rename, without legaInLista."""
        for master, cale, fel in ((CALE_BOUQUETS_TV, CALE_BOUQUET_TV, 'tv'),
                                  (CALE_BOUQUETS_RADIO, CALE_BOUQUET_RADIO, 'radio')):
            if valida() and _scoasa(fel):
                if _scoate_din_bouquets_master(master, cale, valida):
                    self._revizie += 1
                if valida():
                    try:
                        os.unlink(cale)
                        self._revizie += 1
                    except FileNotFoundError:
                        pass

    def _legaPeLucrator(self, da, initial=False):
        """Selection immediately invalidates old batch; disk waits only for worker."""
        self._generatie += 1
        self._legare_id += 1
        cerere = self._legare_id

        def _fir():
            with self._lacat, self._aplicare_lacat:
                if not self._activ or cerere != self._legare_id:
                    return
                generatie = self._generatie
                self._io_activ = True
                try:
                    def schimbare():
                        self._revizie += 1
                    _legaInListaDirect(da, initial, schimbare,
                                      lambda: self._activ and cerere == self._legare_id)
                    self._curataScoase(lambda: self._activ and cerere == self._legare_id)
                    self._pregatita = generatie
                except Exception as e:
                    print('[HdsDvbI] legarea buchetelor: %s' % e)
                finally:
                    self._io_activ = False
                    self._programeazaAplicarea()

        threading.Thread(target=_fir, name='HdsDvbI-legare', daemon=True).start()

    @property
    def activ(self):
        return self._config.get('activ', 'da').lower() in ('da', 'yes', '1', 'true')

    def _are_liste_configurate(self):
        """Same check as start of fetch_si_actualizeaza (predefined activated + own URLs), but without downloading
        anything -- just to know if it is worth starting the periodic reload thread. HDSatelit (boot
        optimization): plugin is active by default for everyone, but the vast majority of installations
        have never touched the DVB-I screen -- without this, the thread below started anyway at every boot
        and stayed on standby indefinitely (wake at 60s) without ever having anything to do. Does not change
        anything for those who actually have a configured list. And chosen country
        means lists (its own, from registers)."""
        if self._config.get('url_uri') or self._config.get('tara'):
            return True
        predefinite_active = set(self._config.get('predefinite', []))
        return any(cheie in predefinite_active for cheie, _url, _desc, _tara in LISTE_PREDEFINITE)

    def _golesteFaraListe(self):
        """No list to download for current country (registers responded and do not have it, or no country chosen):
        DVB-I bouquets remain empty, not with another country's channels or a removed list, and status states country
        and that it has no lists (empty list text, Components/HdsIndexCanale). Without register response (no internet at
        boot) nothing is deleted: it is unknown."""
        config = getattr(self, '_config_lot', self._config)
        tara = config.get('tara', '')
        if tara and not self._registru_raspuns:
            return
        u = {'_config': config, '_generatie': self._generatie_lot}
        if not self._valida(u):
            return
        gol = '#NAME %s\n' % _linie_sigura(_numeBuchet())
        for cale, fel in ((CALE_BOUQUET_TV, 'tv'), (CALE_BOUQUET_RADIO, 'radio')):
            valida = lambda: self._valida(u) and not _scoasa(fel)
            if valida():
                self._scrieFisier(cale, gol, valida)
        if self._valida(u):
            _scrieStare([], ([], [], {}), [], in_plus={'fara_liste': True, 'tara': tara})
            if self._valida(u):
                self._pregatita = self._generatie_lot
                if self._revizie == self._aplicata:
                    _anuntaSchimbarea(lambda: self._valida(u))

    def _adrese(self):
        """addresses to download: chosen country lists (register response, queried again when old), checked
        predefined ones and own addresses (Components/HdsDvbISetari.adreseDeDescarcat)"""
        config = getattr(self, '_config_lot', self._config)
        S, R = _setari(), _registru()
        self._registru_raspuns = False
        if S is None:
            url_uri = list(config.get('url_uri', []))
            predefinite_active = set(config.get('predefinite', []))
            for cheie, url, _desc, _tara in LISTE_PREDEFINITE:
                if cheie in predefinite_active:
                    url_uri.append(url)
            return url_uri
        registru = None
        if config.get('tara') and R is not None:
            registru = R.incarca()
            lipseste_public = S.publicePornit(config) and not any(
                r.get('adresa') == 'https://competition-csr.dvb-i.tv/api/query'
                for r in registru.get('registre', []))
            if R.deIntrebat(registru) or lipseste_public:
                nou = R.intreabaToate()
                if nou.get('liste'):
                    R.salveaza(nou)
                    registru = nou
            self._registru_raspuns = bool((registru or {}).get('liste'))
        if R is not None:
            registru = R.cuListeLocale(registru)
        # DVI2: register test lists (do not provide internet pass-through)
        self._proba = set(l.get('adresa') for l in (registru or {}).get('liste', []) if l.get('proba'))
        # TODO 1883: country of each address, for group markers in bouquet ({} with toate_tarile off)
        try:
            self._grupe = S.grupeAdrese(config, registru) if hasattr(S, 'grupeAdrese') else {}
        except Exception as e:
            print('[HdsDvbI] grupele pe tari: %s' % e)
            self._grupe = {}
        return S.adreseDeDescarcat(config, registru, plugin=_eu())

    def fetch_si_actualizeaza(self, forteaza=False):
        """Download all configured DVB-I lists and update enigma2 bouquets. force (reload requested by
        user): also lists on pause because they were not responding (Components/HdsDvbISurse)."""
        with self._lacat, self._aplicare_lacat:
            if not self._activ:
                return
            self._io_activ = True
            self._config_lot = copy.deepcopy(self._config)
            self._generatie_lot = self._generatie
            try:
                self._fetch_si_actualizeaza(forteaza)
            finally:
                self._io_activ = False
                del self._config_lot
                self._programeazaAplicarea()

    def _fetch_si_actualizeaza(self, forteaza=False):
        config = self._config_lot
        self._reincearca_peste = None
        _ULTIMA_EROARE_CEAS[0] = None
        _TOATE_AU_CAZUT[0] = False
        _FARA_LISTE[0] = False

        self._grupe = {}
        url_uri = self._adrese()
        if not url_uri:
            print('[HdsDvbI] nicio lista configurata')
            _FARA_LISTE[0] = True
            # EPG2: a trial after this no longer rewrites the previous list bouquet
            self._ultim = None
            self._golesteFaraListe()
            return

        # HDSatelit: a single TV bouquet for all lists, each list in order of its numbers (LCN
        # table of chosen region), then lists one after another. ID comes from stream address (stable between
        # reloads and between lists); same address from two lists enters only once.
        L = _legare()
        regiune = config.get('regiune', '')
        tara_aleasa = (config.get('tara') or '').upper()
        tv_all, radio_all = [], []
        aplicatii = {}
        sigle = {}
        fluxuri_5002 = _setari().fluxuriTv5002()
        urluri_puse = {}
        id_folosite = set()
        # EPG2: test clips and images (not channels), counted once per address
        I = _incercare()
        felScos = getattr(I, 'felScos', None) if I is not None else None
        scoase, scoase_url = {}, set()
        liste_info, legaturi_brute = [], []
        descarcate = 0
        # DVJ: a list that was not responding stays in increasing pause (no longer waiting 15 s at every boot)
        SU = _surse()
        sarite = SU.deIncercat(url_uri, forteaza)[1] if SU is not None else {}
        rezultate = []

        for index_lista, url in enumerate(url_uri):
            # DVI2: list country when it is different from chosen country ("works only in <country>" label for stopped channels)
            grupa = (self._grupe.get(url) or '').upper()
            info = {'adresa': url, 'nume': '', 'ok': False, 'tv': 0, 'radio': 0, 'regiuni': [],
                    'tara': grupa if grupa and grupa != tara_aleasa else ''}
            liste_info.append(info)
            if url in sarite:
                info['pauza_pana'] = int(sarite[url])
                info['eroare'] = SU.eroare(url)
                continue
            _ULTIMO_COD_FETCH[0] = None
            date = _fetch(url)
            if _ULTIMO_COD_FETCH[0] is not None:
                info['cod'] = _ULTIMO_COD_FETCH[0]
            rezultate.append((url, bool(date), _ULTIMA_EROARE_FETCH[0]))
            if not date:
                info['eroare'] = _ULTIMA_EROARE_FETCH[0] or ''
                if SU is None:
                    print('[HdsDvbI] eroare fetch %s: %s' % (url, info['eroare']))
                continue
            descarcate += 1
            info['ok'] = True
            info['nume'] = _numeLista(date)
            servicii = _parseaza_servicii(date, url, aplicatii, sigle, fluxuri_5002)
            lcn = {}
            if L is not None:
                try:
                    lcn = L.numerotare(date, regiune)
                    info['regiuni'] = L.regiuni(date)
                    # TODO 1883: automatic satellite -> internet switch (HdsDvbIRezerva) takes links only from chosen
                    # country lists (and those without group: predefined, manually added), as before; other countries'
                    # lists provide channels in bouquet, but a foreign stream blocked by country would give black
                    # screen on
                    # signal loss DVI2: not even register test lists (a test stream does not replace the satellite channel)
                    if self._grupe.get(url, tara_aleasa) == tara_aleasa and url not in getattr(self, '_proba', ()):
                        legaturi_brute += [(index_lista, l) for l in L.legaturi(date) if l.get('url')]
                except Exception as e:
                    print('[HdsDvbI] numerotarea si legarea %s: %s' % (url, e))
            ordine = sorted(range(len(servicii)), key=lambda i: (lcn.get(servicii[i][1]) is None,
                lcn.get(servicii[i][1]) or 0, i))
            for i in ordine:
                id_stabil, nume, url_flux, tip = servicii[i]
                if url_flux in urluri_puse:
                    continue
                fel = felScos(url_flux) if felScos is not None else ''
                if fel:
                    if url_flux not in scoase_url:
                        scoase_url.add(url_flux)
                        scoase[fel] = scoase.get(fel, 0) + 1
                        info['scoase'] = info.get('scoase', 0) + 1
                    continue
                id_serviciu = id_stabil
                while id_serviciu in id_folosite:  # rare collision of CRC32 on 16 bits -- we keep uniqueness
                    id_serviciu = (id_serviciu + 1) & 0xFFFF or 1
                id_folosite.add(id_serviciu)
                intrare = (id_serviciu, nume, url_flux, tip)
                urluri_puse[url_flux] = (index_lista, intrare, lcn.get(nume))
                if tip == 'radio':
                    radio_all.append(intrare)
                    info['radio'] += 1
                else:
                    tv_all.append(intrare)
                    info['tv'] += 1

        if SU is not None:
            try:
                self._reincearca_peste = SU.noteaza(rezultate)
            except Exception as e:
                print('[HdsDvbI] sursele: %s' % e)

        if not descarcate and not rezultate:
            # all lists are on pause (not responding): nothing to download now, bouquets remain as they were
            return

        if not self._valida({'_config': config, '_generatie': self._generatie_lot}):
            return

        if not descarcate:
            # no internet, server down, clock behind: previous bouquets remain as they were (not written,
            # without channel list reload); log line is written by HdsDvbISurse (once, not at every attempt)
            _TOATE_AU_CAZUT[0] = True
            if SU is None:
                print('[HdsDvbI] nicio lista nu s-a putut descarca (%d configurate); buchetele raman neschimbate'
                      % len(url_uri))
            _scrieStare(liste_info, None, None, pastreaza_canalele=True)
            return

        self._ultim = {'tv': tv_all, 'radio': radio_all, 'urluri_puse': urluri_puse, 'url_uri': url_uri,
                       'liste_info': liste_info, 'legaturi': legaturi_brute, 'grupe': dict(self._grupe),
                       'scoase': scoase, 'hbbtv': aplicatii, 'sigle': sigle,
                       'externe': frozenset(fluxuri_5002.values()),
                       '_config': config, '_generatie': self._generatie_lot}
        self._scrieBuchetele(self._ultim)

    def _scrieBuchetele(self, u, numai_buchetele=False):
        """Write DVB-I bouquets from what a download yielded (u = self._last), without hidden channels (EPG2: did
        not pass in-house trial), then status (with all channels, including hidden ones, so the trial can resume
        them) and log line; channel list reload runs on main thread. numai_buchetele: rewrite after a trial (lamedb
        did not change, reloadBouquets is enough). -> False if files could not be written."""
        if not self._valida(u):
            return False
        ascunse = _ascunse(u['tv'] + u['radio'])
        # channel count of each list (screen and web: "channels: N") excluding hidden ones
        for info in u['liste_info']:
            info['ascunse'] = 0
        for url in ascunse:
            index_lista = u['urluri_puse'].get(url, (None,))[0]
            if index_lista is not None and index_lista < len(u['liste_info']):
                u['liste_info'][index_lista]['ascunse'] += 1
        tv_all = [x for x in u['tv'] if x[2] not in ascunse]
        radio_all = [x for x in u['radio'] if x[2] not in ascunse]
        urluri_puse, url_uri, grupe = u['urluri_puse'], u['url_uri'], u['grupe']
        externe = u.get('externe', ())
        bouquet_tv, bouquet_radio = _genereaza_bouquet(_cuMarcaje(tv_all, urluri_puse, url_uri, grupe),
            _cuMarcaje(radio_all, urluri_puse, url_uri, grupe), _numeBuchet(),
            externe=externe,
            lungime_max=4096 if _setari().publicePornit(u.get('_config', self._config)) else LUNGIME_RAND_MAX)

        # Write bouquet files and link them in bouquets.tv / bouquets.radio; the one removed by user from channel list
        # is no longer written or linked (_removed)
        for cale, continut, master, nume, fel in (
                (CALE_BOUQUET_TV, bouquet_tv, CALE_BOUQUETS_TV, 'DVB-I TV', 'tv'),
                (CALE_BOUQUET_RADIO, bouquet_radio, CALE_BOUQUETS_RADIO, 'DVB-I Radio', 'radio')):
            valida = lambda: self._valida(u) and not _scoasa(fel)
            if not valida():
                continue
            self._scrieFisier(cale, continut, valida)
            if valida() and _adauga_in_bouquets_master(master, cale, nume, valida):
                self._revizie += 1

        if not self._valida(u):
            return False
        self._curataScoase(lambda: self._valida(u))
        _scrieStare(u['liste_info'], (u['tv'], u['radio'], urluri_puse), u['legaturi'], ascunse=ascunse,
            externe=externe,
            in_plus={'scoase': dict(u.get('scoase') or {}), 'hbbtv': dict(u.get('hbbtv') or {}),
                     'sigle': dict(u.get('sigle') or {})})
        self._ascunse = set(ascunse)
        print(_textBuchet(len(tv_all), len(radio_all), u.get('scoase') or {}, ascunse))

        if not self._valida(u):
            return False
        self._pregatita = u.get('_generatie', self._generatie)
        self._programeazaAplicarea()
        if self._revizie == self._aplicata:
            _anuntaSchimbarea(lambda: self._valida(u))
        return True

    def _dupaIncercare(self):
        """EPG2: after an in-house trial, bouquet is rewritten (without download) only if hidden channels
        changed: one failed or a hidden one works again."""
        u = self._ultim
        if u is None:
            return
        if set(_ascunse(u['tv'] + u['radio'])) == (self._ascunse or set()):
            return
        with self._lacat, self._aplicare_lacat:
            if self._ultim is u and self._valida(u):
                self._io_activ = True
                try:
                    self._scrieBuchetele(u, numai_buchetele=True)
                finally:
                    self._io_activ = False
                    self._programeazaAplicarea()

    def incearca_canalele(self, forteaza=False, numai=None):
        """Try channel streams in-house (Components/HdsDvbIIncercare): only those not tried or tried
        more than INCERCARE_S ago, or all with force; 'only' = states to be tried again (e.g. oprit_tara
        after VPN start). On the caller's thread (always a background thread); one at a time. EPG2:
        hidden ones (did not pass trial) resume after INCERCARE_ASCUNSE_S; each channel has TERMEN_CANAL_S, whole
        trial TERMEN_INCERCARI_S (remaining ones are taken at next); at the end, bouquet is rewritten if hidden
        status changed."""
        I, D = _incercare(), _date()
        if I is None or D is None:
            return
        if not _INCERCARE['lacat'].acquire(False):
            return
        try:
            acum = time.time()
            de_incercat = []
            ascunsa = getattr(I, 'ascunsa', lambda st: False)
            # DRM1: a "works" noted by an image that does not look in manifest for DRM is resumed now, not in 6 hours
            veche = getattr(D, 'incercareVeche', lambda url: False)
            for pozitie, c in enumerate(D.canale(), 1):
                st, _cod, ora = D.stareUrl(c.get('url', ''))
                if numai is not None:
                    if st in numai:
                        de_incercat.append((pozitie, c))
                elif forteaza or not st or acum - ora > (INCERCARE_ASCUNSE_S if ascunsa(st) else INCERCARE_S) \
                        or acum < ora or (st == 'merge' and veche(c.get('url', ''))):
                    de_incercat.append((pozitie, c))
            _INCERCARE.update(in_curs=True, facute=0, total=len(de_incercat), ora=acum)
            rezultate = {}
            # EPG2: "not responding" (code 0) says something about the channel only if network was working: until first HTTP
            # response (any, including 403 or 404) nothing is written, and a trial without any response (network down, router rebooted,
            # VPN just stopped) leaves states as they were, so it does not empty the bouquet
            raspuns_http = False
            for pozitie, c in de_incercat:
                if not self._activ:
                    break
                if time.time() - acum > TERMEN_INCERCARI_S:
                    print('[HdsDvbI] incercarea canalelor: termenul de %d s s-a terminat dupa %d din %d; restul la '
                          'urmatoarea' % (TERMEN_INCERCARI_S, _INCERCARE['facute'], len(de_incercat)))
                    break
                detaliat = getattr(I, 'incearcaDetaliat', None)
                if callable(detaliat):
                    st, cod, diagnostic = detaliat(c['url'], termen=TERMEN_CANAL_S)
                    rezultate[c['url']] = (st, cod)
                    print(I.textDiagnostic(pozitie, st, cod, diagnostic))
                else:
                    rezultate[c['url']] = I.incearca(c['url'], termen=TERMEN_CANAL_S)
                raspuns_http = raspuns_http or bool(rezultate[c['url']][1])
                _INCERCARE['facute'] += 1
                if len(rezultate) >= 10 and raspuns_http:
                    D.noteazaIncercari(rezultate)
                    rezultate = {}
            if rezultate and raspuns_http:
                D.noteazaIncercari(rezultate)
            elif rezultate:
                print('[HdsDvbI] incercarea canalelor: niciuna din cele %d adrese n-a raspuns (reteaua?); starile raman '
                      'cum erau' % len(rezultate))
        except Exception as e:
            print('[HdsDvbI] incercarea canalelor: %s' % e)
        finally:
            _INCERCARE.update(in_curs=False)
            _INCERCARE['lacat'].release()
        try:
            self._dupaIncercare()
        except Exception as e:
            print('[HdsDvbI] buchetul dupa incercare: %s' % e)
        _anuntaSchimbarea()

    def _pazaVpn(self):
        """Receiver VPN just started (or stopped): channels stopped for country are tried again"""
        try:
            from Components import HdsVpn
            s = HdsVpn.stare()
            semn = (s.get('legatura') == 'conectat', (s.get('ip') or {}).get('tara') if isinstance(s.get('ip'), dict) else None)
        except Exception:
            return
        vechi, self._vpn = self._vpn, semn
        if vechi is not None and vechi != semn:
            print('[HdsDvbI] VPN-ul s-a schimbat (%s -> %s): canalele oprite pentru tara se incearca din nou' % (vechi, semn))
            self.incearca_canalele(numai=('oprit_tara', 'nu_raspunde') if semn[0] else ('merge',))

    def porneste_refresh_periodic(self):
        """Start a daemon thread that refreshes lists at the configured interval."""
        try:
            interval = int(self._config.get('interval_refresh', INTERVAL_REFRESH_SEC))
        except (ValueError, TypeError):
            interval = INTERVAL_REFRESH_SEC

        if interval <= 0:
            return

        # HDSatelit (boot optimization, see _has_configured_lists): without any activated list,
        # the thread never has anything to reload -- we don't start it at all (thread + wake at 60s, for
        # the entire duration of operation, for nothing). If thread is already started (call below can
        # repeat, e.g. from a future session that activates something), we don't start a second one.
        if self._thread is not None and self._thread.is_alive():
            return
        if not self._are_liste_configurate():
            print('[HdsDvbI] nicio lista configurata -- firul de reincarcare periodica nu porneste (pornește dupa alegerea unei tari sau a unei liste)')
            return

        def _bucla():
            # First load after interface is ready (PRF0212A, see PRIMA_MIN_S), not after 10 s
            asteptat = 0
            time.sleep(PRIMA_MIN_S)
            asteptat += PRIMA_MIN_S
            while self._activ and not _INTERFATA_GATA[0] and asteptat < PRIMA_MAX_S:
                time.sleep(PAS_ASTEPTARE_S)
                asteptat += PAS_ASTEPTARE_S
            urmatoarea = 0
            while self._activ:
                if time.time() >= urmatoarea:
                    try:
                        self.fetch_si_actualizeaza()
                        self.incearca_canalele()
                    except Exception as e:
                        print('[HdsDvbI] reincarcarea periodica: %s' % e)
                        self._reincearca_peste = 60
                    # DVJ: when no list responded (internet not yet ready at boot), again soon (60 s,
                    # 2, 5, 10 min: HdsDvbISurse.REINCERCARI_RETEA_S), not in an hour
                    peste = getattr(self, '_reincearca_peste', None)
                    urmatoarea = time.time() + (min(peste, interval) if peste else interval)
                self._pazaVpn()
                time.sleep(60)

        self._thread = threading.Thread(target=_bucla, name='HdsDvbI-refresh', daemon=True)
        try:
            self._thread.start()
        except (RuntimeError, MemoryError) as e:
            # LOT2212A: on a small receiver the start of the interface is worth more than the periodic refresh.
            self._thread = None
            print('[HdsDvbI] reincarcarea periodica nu porneste: %r' % (e,))

    def opreste(self):
        self._activ = False
        self._generatie += 1


# ---------------------------------------------------------------- DVB-I Component
# helpers load on use and may be missing (PC tests provide plugin without them): then plugin works as before
# (own and predefined addresses, without status, linking and trials).
INCERCARE_S = 6 * 3600
# EPG2: hidden channels (did not pass trial) resume at every reload (one hour), to return quickly; term of a channel
# (manifest requested, with redirects) and of the entire trial, on background thread
INCERCARE_ASCUNSE_S = 3000
TERMEN_CANAL_S = 8
TERMEN_INCERCARI_S = 300
_INCERCARE = {'in_curs': False, 'facute': 0, 'total': 0, 'ora': 0, 'lacat': threading.Lock()}
CALE_STARE = '/etc/enigma2/hdsdvbi-stare.json'


T_NUME_BUCHET = N_('Canale de pe internet (DVB-I)')


def _numeTara(cod):
    S = _setari()
    if S is not None and cod:
        try:
            return S.numeTara(cod)
        except Exception:
            pass
    return cod or _t(N_('Alte liste'))


def _cuMarcaje(servicii, urluri_puse, url_uri, grupe):
    """TODO 1883: bouquet services with a marker (country name) at the beginning of each country group, when
    services come from more than one group; otherwise list as is. Service group = its list country (groups:
    {list address: code}); lists without group (predefined, manually added addresses) go under "Other lists"."""
    if not grupe or not servicii:
        return servicii
    def grupa(intrare):
        index_lista = urluri_puse.get(intrare[2], (None,))[0]
        adresa = url_uri[index_lista] if index_lista is not None and index_lista < len(url_uri) else None
        return grupe.get(adresa, '')
    toate = [grupa(x) for x in servicii]
    if len(set(toate)) < 2:
        return servicii
    rez, ultima, n = [], None, 0
    for intrare, g in zip(servicii, toate):
        if g != ultima:
            n += 1
            rez.append((n, _numeTara(g), None, 'marcaj'))
            ultima = g
        rez.append(intrare)
    return rez


def _numeBuchet():
    return _t(T_NUME_BUCHET)


def _ascunse(servicii):
    """EPG2: {address: trial status} for channels that did not pass in-house trial (stopped for country, dead
    addresses, no response): do not enter bouquet until next successful trial. Untried ones enter. {} without
    components (PC tests without them: as before)."""
    I, D = _incercare(), _date()
    if I is None or D is None or not hasattr(I, 'ascunsa'):
        return {}
    rez = {}
    for s in servicii:
        st = D.stareUrl(s[2])[0]
        if I.ascunsa(st):
            rez[s[2]] = st
    return rez


def _textBuchet(tv, radio, scoase, ascunse):
    """Log line at every written bouquet: how many channels, how many removed addresses (clips, test images) and how many hidden
    channels until they work again, by status."""
    parti = ['[HdsDvbI] buchetul: %d TV, %d radio' % (tv, radio)]
    n = sum(scoase.values())
    if n:
        parti.append('scoase %d (clipuri %d, imagini de proba %d)' % (n, scoase.get('clip', 0), scoase.get('proba', 0)))
    if ascunse:
        st = {}
        for v in ascunse.values():
            st[v] = st.get(v, 0) + 1
        parti.append('ascunse pana merg din nou %d (oprite pentru tara %d, adrese moarte %d, fara raspuns %d)' % (
            len(ascunse), st.get('oprit_tara', 0), st.get('adresa_moarta', 0), st.get('nu_raspunde', 0)))
        if st.get('drm'):
            # DRM1: encrypted with DRM (receiver has no decryptor)
            parti.append('din ele protejate DRM %d' % st['drm'])
    return '; '.join(parti)


def _eu():
    import sys
    return sys.modules.get(__name__)


def _setari():
    try:
        from Components import HdsDvbISetari
        return HdsDvbISetari
    except Exception:
        return None


def _registru():
    try:
        from Components import HdsDvbIRegistru
        return HdsDvbIRegistru
    except Exception:
        return None


def _legare():
    try:
        from Components import HdsDvbILegare
        return HdsDvbILegare
    except Exception:
        return None


def _incercare():
    try:
        from Components import HdsDvbIIncercare
        return HdsDvbIIncercare
    except Exception:
        return None


def _date():
    try:
        from Components import HdsDvbIDate
        return HdsDvbIDate
    except Exception:
        return None


def _surse():
    """status of lists that do not respond (Components/HdsDvbISurse), or None (PC tests without it: as before)"""
    try:
        from Components import HdsDvbISurse
        return HdsDvbISurse.surse(os.path.join(os.path.dirname(CALE_STARE), 'hdsdvbi-surse.json'))
    except Exception:
        return None


def stareIncercare():
    return dict((k, v) for k, v in _INCERCARE.items() if k != 'lacat')


def _numeLista(xml_bytes):
    """<Name> from list root (name given by creator), or ''"""
    if _areDoctypeSuspect(xml_bytes):
        return ''
    try:
        rad = ET.fromstring(xml_bytes)
    except Exception:
        return ''
    for c in list(rad):
        tl = c.tag.split('}')[-1]
        if tl == 'Name' and _text_element(c):
            return _linie_sigura(_text_element(c))[:120]
    return ''


def _scrieStare(liste_info, canale, legaturi_brute, pastreaza_canalele=False, in_plus=None, ascunse=None, externe=()):
    """Status for channel list, bar, internet switch and web page (Components/HdsDvbIDate). in_plus: extra keys
    (fara_liste, country: current country has no lists; removed). hidden (EPG2): {address: status} for channels not
    in bouquet; remain in status with "hidden" and no place in bouquet ("nr" None)."""
    ascunse = ascunse or {}
    D = _date()
    if D is None:
        return
    vechi = D.stare(CALE_STARE) if pastreaza_canalele else {}
    stare = {'ora': int(time.time()), 'liste': liste_info, 'lungi': _SARITE_LUNGI[0],
             'canale': list(vechi.get('canale') or []), 'legaturi': dict(vechi.get('legaturi') or {})}
    if pastreaza_canalele and isinstance(vechi.get('scoase'), dict):
        # EPG2: when all lists fall, channels remain, so what was removed from them also remains
        stare['scoase'] = dict(vechi['scoase'])
    if pastreaza_canalele and isinstance(vechi.get('hbbtv'), dict):
        stare['hbbtv'] = dict(vechi['hbbtv'])
    if pastreaza_canalele and isinstance(vechi.get('sigle'), dict):
        stare['sigle'] = dict(vechi['sigle'])
    stare.update(in_plus or {})
    if canale is not None:
        tv_all, radio_all, urluri_puse = canale
        L = _legare()
        lista_canale = []
        nr_tv = nr_radio = 0
        id_dupa_lista_nume = {}
        for idx, nume, url_flux, tip in tv_all + radio_all:
            index_lista, _intrare, lcn = urluri_puse[url_flux]
            if url_flux in ascunse:
                nr = None
            elif tip == 'radio':
                nr_radio += 1
                nr = nr_radio
            else:
                nr_tv += 1
                nr = nr_tv
            lista_canale.append({'id': idx, 'nume': nume, 'url': url_flux, 'tip': tip, 'lcn': lcn, 'nr': nr,
                                 'lista': liste_info[index_lista]['adresa'], 'sat': '',
                                 'ref': ref_serviciu(idx, url_flux, tip, externe), 'ascuns': ascunse.get(url_flux, ''),
                                 'tara': liste_info[index_lista].get('tara', '')})
            lista_canale[-1]['logo'] = stare.get('sigle', {}).get(url_flux, '')
            id_dupa_lista_nume.setdefault((index_lista, nume), lista_canale[-1])
        dupa_url = dict((c['url'], c) for c in lista_canale)
        legaturi = {}
        for index_lista, l in legaturi_brute or []:
            c = id_dupa_lista_nume.get((index_lista, l.get('nume', ''))) or dupa_url.get(l.get('url', ''))
            if c is None or L is None:
                continue
            cheie = L.cheie(l['sid'], l['tsid'], l['onid'], L.spatiuNume(l['zecimi']))
            if cheie in legaturi:
                continue
            legaturi[cheie] = {'nume': c['nume'], 'url': c['url'], 'id': c['id'], 'ref': c['ref']}
            if not c['sat']:
                c['sat'] = cheie
        stare['canale'] = lista_canale
        stare['legaturi'] = legaturi
    # FLH2112A: 216 KB at every reading of the lists; it reaches the flash only when the channels changed
    D.scrieJson(CALE_STARE, stare, rar=True)


# who wants to know that something changed (channel list, bar): functions without arguments, called on enigma2 thread
ASCULTATORI = []


def _anuntaSchimbarea(valida=None):
    def _anunta():
        if valida is not None and not valida():
            return
        for f in list(ASCULTATORI):
            try:
                f()
            except Exception as e:
                print('[HdsDvbI] ascultator: %s' % e)
    try:
        from twisted.internet import reactor
        reactor.callFromThread(_anunta)
    except Exception:
        pass


def _asiguraBuchetul():
    """Ensure TV bouquet, without touching existing bouquets or removed lists."""
    return _legaInListaDirect(True, initial=True)


def legaInLista(da):
    """With active manager accepts linking on worker; disk result comes via UI announcement."""
    if _manager is not None:
        _manager._legaPeLucrator(da)
        return True
    schimbat = _legaInListaDirect(da)
    if schimbat:
        from twisted.internet import reactor
        def aplica():
            from enigma import eDVBDB
            eDVBDB.getInstance().reloadBouquets()
            _anuntaSchimbarea()
        reactor.callFromThread(aplica)
    return schimbat


def _legaInListaDirect(da, initial=False, schimbare=None, valida=None):
    """Reconcile files on worker; count every change, including before an error."""
    schimbat = [False]

    def noteaza(scris):
        if scris:
            schimbat[0] = True
            if schimbare is not None:
                schimbare()

    for master, cale, fel in ((CALE_BOUQUETS_TV, CALE_BOUQUET_TV, 'tv'),
                              (CALE_BOUQUETS_RADIO, CALE_BOUQUET_RADIO, 'radio')):
        if valida is not None and not valida():
            break
        if da:
            if _scoasa(fel) or (fel == 'radio' and (initial or not os.path.exists(cale))):
                continue
            if not os.path.exists(cale):
                noteaza(_scrieDacaDiferit(cale, '#NAME %s\n' % _linie_sigura(_numeBuchet()), valida))
            if valida is None or valida():
                noteaza(_adauga_in_bouquets_master(master, cale, 'DVB-I', valida))
        else:
            noteaza(_scoate_din_bouquets_master(master, cale))
            if valida is None or valida():
                try:
                    os.unlink(cale)
                    noteaza(True)
                except FileNotFoundError:
                    pass
    return schimbat[0]


def reincarca_acum(la_gata=None):
    """HDSatelit: "DVB-I Reload Now" from menu opened exactly
    the same screen as "DVB-I Setup", without any real reload action. This function starts
    the actual reload (same method used by periodic refresh), in a separate thread so as
    not to block the interface; `la_gata()` (if given) is called on main thread after
    finishing, via the same reactor.callFromThread used also by fetch_si_actualizeaza.
    After response, on same thread: in-house trial of new channels and start of periodic reload (a country chosen
    now did not wait for a reboot)."""
    if _manager is None:
        if la_gata:
            from twisted.internet import reactor
            reactor.callFromThread(la_gata, False, 'HdsDvbI nu e pornit inca (autostart nu a rulat)')
        return

    def _fir():
        eroare = None
        try:
            manager.fetch_si_actualizeaza(forteaza=True)
        except Exception as e:
            eroare = str(e)
        if eroare is None and _ULTIMA_EROARE_CEAS[0]:
            eroare = _ULTIMA_EROARE_CEAS[0]
        if eroare is None and _TOATE_AU_CAZUT[0]:
            eroare = _t(T_NICIO_LISTA)
        if la_gata:
            try:
                from twisted.internet import reactor
                def gata_ui():
                    if not manager._activ or generatie != manager._generatie:
                        la_gata(False, _t(N_("Reîncărcarea DVB-I a fost oprită sau înlocuită de o alegere nouă.")))
                    elif manager._programata or manager._io_activ:
                        reactor.callLater(0.05, gata_ui)
                    else:
                        mesaj = eroare or manager._eroare_reload
                        if mesaj is None and manager._revizie != manager._aplicata:
                            mesaj = _t(N_("Buchetele DVB-I nu au fost încă aplicate. Încearcă din nou."))
                        la_gata(mesaj is None, mesaj)
                reactor.callFromThread(gata_ui)
            except Exception:
                pass
        if eroare is None:
            try:
                manager.incearca_canalele()
                manager.porneste_refresh_periodic()
            except Exception as e:
                print('[HdsDvbI] dupa reincarcare: %s' % e)

    manager = _manager
    generatie = manager._generatie
    threading.Thread(target=_fir, name='HdsDvbI-reload-manual', daemon=True).start()


def incearca_acum(forteaza=True, numai=None):
    """In-house channel trial, on a thread (yellow key on TV, button from web). -> False if a trial is
    already in progress or plugin is not started."""
    if _manager is None or _INCERCARE['in_curs']:
        return False

    def _fir():
        _manager.incearca_canalele(forteaza=forteaza, numai=numai)

    threading.Thread(target=_fir, name='HdsDvbI-incercare', daemon=True).start()
    return True


# ---------------------------------------------------------------- global instance
_manager = None
_sesiune_date = [None]
_paznic_date = [None]


def _dupaCitireaStarii():
    """Photo is already published on main; redoes first unknown verdicts too."""
    sesiune = _sesiune_date[0]
    if sesiune is not None:
        try:
            from enigma import iPlayableService
            sesiune.screen['CurrentService'].serviceEvent(iPlayableService.evUpdatedInfo)
        except Exception as eroare:
            print('[HdsDvbI] afisajul dupa citire: %s' % eroare)
        paznic = _paznic_date[0]
        if paznic is not None:
            # Manual diagnostic memorizes reference even if photo was still missing.
            paznic.dvbi_vazut = ''
            try:
                paznic.bate()
            except Exception as eroare:
                print('[HdsDvbI] diagnosticul dupa citire: %s' % eroare)
    _anuntaSchimbarea()


def autostart(reason, **kwargs):
    """Called by enigma2 at startup (reason=0) and shutdown (reason=1)."""
    global _manager
    if reason == 0:   # boot
        D = _date()
        if D is not None:
            from twisted.internet import reactor
            D.pornesteCitirea(reactor.callFromThread, _dupaCitireaStarii)
        _manager = HdsDvbIManager()
        if _manager.activ:
            _manager._legaPeLucrator(True, initial=True)
            _manager.porneste_refresh_periodic()
    elif reason == 1:  # shutdown
        _sesiune_date[0] = None
        _paznic_date[0] = None
        D = _date()
        if D is not None:
            D.opresteCitirea()
        if _manager:
            _manager.opreste()


class _PazaInterfetei(object):
    """PRF0212A: tells reload thread when interface is ready (_INTERFACE_READY). At every PAS_ASTEPTARE_S, on enigma2
    thread: channel bar exists, a channel is started (or receiver is in standby), and clock arrived on time (under
    INTARZIERE_MAX_S from step, neither late nor in burst) LA_RAND times in a row (10 s), meaning main thread no longer
    builds screens. Then it stops. Measured on .129: without lower limit, flag came at ~53 s, immediately after ~19
    s screen block, with 11 s before web API, and with 2, and with 5 ticks (recovered ticks come in burst)."""
    INTARZIERE_MAX_S = 0.5
    LA_RAND = 5

    def __init__(self, session, ceas=None, gata=None, timer=None):
        self.session = session
        self.ceas = ceas or time.monotonic
        self.gata = gata or self._gataImplicit
        self.la_rand = 0
        self.ultima = None
        if timer is None:
            from enigma import eTimer
            timer = eTimer()
        self.timer = timer
        self.timer.callback.append(self.tic)
        self.comuna_vazuta = False

    def porneste(self):
        self.ultima = self.ceas()
        self.timer.start(int(PAS_ASTEPTARE_S * 1000), False)
        return self

    def _treciPePoartaComuna(self):
        """PRF0312A (03.12.2026): at first tick (sessionstart comes before common guard in mytest.py), if common startup
        gate (Components/HdsDateFundal.py, same rule) works, first reload enters its queue, in line with other
        postponed startups, not at the same time as them; this guard stops. Without common gate, as before."""
        self.comuna_vazuta = True
        try:
            from Components import HdsDateFundal
            if not HdsDateFundal._stare.get("pornita") or HdsDateFundal._poarta.is_set():
                return False
            self.timer.stop()
            HdsDateFundal.dupaPornire(lambda: _INTERFATA_GATA.__setitem__(0, True), "DVB-I")
            return True
        except Exception:
            return False

    def _gataImplicit(self):
        try:
            from Screens.InfoBar import InfoBar
            if InfoBar.instance is None:
                return False
        except Exception:
            return False
        try:
            from Screens import Standby
            if Standby.inStandby is not None:
                return True
        except Exception:
            pass
        try:
            return self.session.nav.getCurrentlyPlayingServiceReference() is not None
        except Exception:
            return False

    def tic(self):
        if not self.comuna_vazuta and self._treciPePoartaComuna():
            return
        acum = self.ceas()
        # on time = neither late nor too early: after a block, a periodic clock that recovers lost ticks gives them one after
        # another, at ~0 s (measured on .129: flag came immediately after ~19 s block and with 2, and with 5 ticks)
        pas = acum - self.ultima if self.ultima is not None else None
        la_timp = pas is not None and (PAS_ASTEPTARE_S - self.INTARZIERE_MAX_S <= pas <= PAS_ASTEPTARE_S +
            self.INTARZIERE_MAX_S)
        self.ultima = acum
        if _INTERFATA_GATA[0]:
            self.timer.stop()
            return
        if la_timp and self.gata():
            self.la_rand += 1
        else:
            self.la_rand = 0
        if self.la_rand >= self.LA_RAND:
            _INTERFATA_GATA[0] = True
            self.timer.stop()
            print('[HdsDvbI] interfata e gata: prima reincarcare a listelor poate porni')


_paza_interfetei = [None]


def sessionstart(reason, session=None, **kwargs):
    """At session start: automatic internet switch when satellite is not received and message for
    channels stopped by country (Components/HdsDvbIRezerva.py; its tick on enigma2 thread)."""
    if reason != 0:
        _sesiune_date[0] = None
        _paznic_date[0] = None
        return
    if session is None:
        return
    _sesiune_date[0] = session
    try:
        if _paza_interfetei[0] is None and not _INTERFATA_GATA[0]:
            _paza_interfetei[0] = _PazaInterfetei(session).porneste()
    except Exception as e:
        _INTERFATA_GATA[0] = True
        print('[HdsDvbI] paza interfetei: %s' % e)
    try:
        from Components import HdsSoftwareVideo
        HdsSoftwareVideo.watch(session)
    except Exception as error:
        print('[HdsCodecs] external player bridge: %s' % type(error).__name__)
    try:
        from Components import HdsDvbIRezerva
        _paznic_date[0] = HdsDvbIRezerva.porneste(session)
        from Components import HdsTrisRezerva
        HdsTrisRezerva.porneste(session)
    except Exception as e:
        print('[HdsDvbI] trecerea pe internet nu a pornit: %s' % e)


def Plugins(**kwargs):
    """Plugin registration: autostart and session start, does NOT appear in Plugin Browser."""
    return [
        PluginDescriptor(
            name='HdsDvbI',
            description=_('DVB-I over Internet'),
            where=PluginDescriptor.WHERE_AUTOSTART,
            fnc=autostart,
        ),
        PluginDescriptor(
            name='HdsDvbI',
            description=_('DVB-I over Internet'),
            where=PluginDescriptor.WHERE_SESSIONSTART,
            fnc=sessionstart,
        ),
    ]
