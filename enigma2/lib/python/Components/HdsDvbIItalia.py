# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Lista Internet italiana inclusa in imagine, separata de testul national DVB-I."""
import xml.etree.ElementTree as ET
import glob
import hashlib
import json
import os
import re
from urllib.parse import unquote, urlsplit


def N_(text):
    return text


ADRESA = "hds:italia-internet"
VECHIE = "https://kinedev.it/dvbi/icsr/sl/VPoC2_SL.xml"
NUME = "Italia Internet"
MESAJ = N_("Lista națională DVB-I italiană configurată nu este disponibilă. Italia Internet este o listă alternativă din surse oficiale; canalele locale se completează din Legal Online TV Channels, dacă este instalat.")
CANALE = (
    ('RTL 102.5 Radiovisione', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S97044836/tbbP8T1ZRPBL/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/1/radiovisione/-1/1/'),
    ('RTL 102.5 Bro&Sis', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S75007890/MUGHuxc9dQ3b/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/16/bro-and-sis-tv/-1/1/'),
    ('Radiofreccia', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S3160845/0tuSetc8UFkF/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/17/radiofreccia-radiovisione/-1/1/'),
    ('Radio Zeta', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S9346184/XEx1LqlYbNic/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/18/radio-zeta-radiovisione/-1/1/'),
    ('RTL 102.5 Best', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S76960628/OEPHRUIctA0M/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/2/rtl-1025-best-tv/-1/1/'),
    ('RTL 102.5 Napulè', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S27134503/0f9AhuwKlhnZ/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/20/rtl-1025-napule-tv/-1/1/'),
    ('RTL 102.5 Disco', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S51100361/0Fb4R3k82b5Z/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/21/rtl-1025-doc-tv/-1/1/'),
    ('RTL 102.5 Traffic', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S38122967/2lyQRIAAGgRR/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/35/rtl-1025-news-tv/-1/1/'),
    ('RTL 102.5 Caliente', 'https://dd782ed59e2a4e86aabf6fc508674b59.msvdn.net/live/S8448465/zTYa1Z5Op9ue/playlist_video.m3u8', 'https://cloud.rtl.it/api-play.rtl.it/media/1.0/live/44/rtl-1025-caliente-tv/-1/1/'),
    ('Welcome in', 'http://fms.premio.link/welcomein/index.mpd', 'http://hbbtv.premio.link/v2/data/settings.json?release=2.3.0.3474'),
    ('NoKepTV', 'http://streamer2.premio.link/nokep_hd/index.mpd', 'http://hbbtv.premio.link/v2/data/settings.json?release=2.3.0.3474'),
    ('PREMIO CLUB | FISHING TV', 'http://streamer2.premio.link/fishingtv/index.mpd', 'http://hbbtv.premio.link/v2/data/settings.json?release=2.3.0.3474'),
    ('MALPENSA TV', 'http://streamer3.premio.link/malpensa-tv/index.mpd', 'http://hbbtv.premio.link/v2/data/settings.json?release=2.3.0.3474'),
    ('CRIME TIME | DR PALMAS TV', 'https://streamer2.premio.link/dr_palmastv/index.mpd', 'http://hbbtv.premio.link/v2/data/settings.json?release=2.3.0.3474'),
)


# Siglele publicate de API-urile RTL din CANALE, verificate la 01.12.2026.
SIGLE = {'RTL 102.5 Radiovisione': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/1.png', 'RTL 102.5 Bro&Sis': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/16.png', 'Radiofreccia': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/17.png', 'Radio Zeta': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/18.png', 'RTL 102.5 Best': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/2.png', 'RTL 102.5 Napulè': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/20.png', 'RTL 102.5 Disco': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/21.png', 'RTL 102.5 Traffic': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/35.png', 'RTL 102.5 Caliente': 'https://cloud.rtl.it/assets/play.rtl.it/2.1.7/img/broadcaster/TV/300/44.png'}


def adresaActuala(adresa):
    return ADRESA if adresa == VECHIE else adresa


def intrare():
    return dict(adresa=ADRESA, lista=NUME, furnizor="HD Satelit", tari=["ITA"], proba=False, registru="imagine", mesaj=MESAJ)


RTL_ADRESA = "hds:rtl-italia"
MEDIASET_ADRESA = "hds:mediaset-locale"
CATALOG_LOCAL = '/usr/share/enigma2/legal-online-tv/italia-locali.json'


def locale():
    """Catalogul static verificat al extensiei; lipsa sau stricarea lui pastreaza baza."""
    try:
        with open(CATALOG_LOCAL, encoding='utf-8') as f:
            text = f.read(2 * 1024 * 1024 + 1)
        if len(text) > 2 * 1024 * 1024:
            return []
        date = json.loads(text)
        if not isinstance(date, dict) or not isinstance(date.get('canale'), list):
            return []
    except (OSError, ValueError):
        return []
    rez, vazute = [], {u for _n, u, _p in CANALE}
    for c in date['canale'][:1000]:
        if not isinstance(c, dict):
            continue
        nume, flux = c.get('nume'), c.get('flux')
        if not isinstance(nume, str) or not nume or len(nume) > 200 or not isinstance(flux, str):
            continue
        try:
            p = urlsplit(flux)
            if (p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password
                    or (not c.get('direct') and not p.path.lower().endswith(('.m3u8', '.mpd'))) or len(flux) > 2048
                    or any(ord(x) < 33 for x in flux) or flux in vazute):
                continue
        except ValueError:
            continue
        vazute.add(flux)
        rez.append(c)
    return rez


def mediasetLocale(radacina='/etc/enigma2'):
    """Cele patru servicii publice deja prezente local; nu cere si nu exporta conturi IPTV."""
    canale = {'canale5': 'Canale 5', 'canale5hd': 'Canale 5', 'rete4': 'Rete 4', 'rete4hd': 'Rete 4',
              'italia1': 'Italia 1', 'italia1hd': 'Italia 1', '20mediaset': '20 Mediaset', '20mediasethd': '20 Mediaset'}
    gasite = {}
    for cale in sorted(glob.glob(os.path.join(radacina, 'userbouquet.*.tv')))[:200]:
        try:
            if os.path.islink(cale) or os.path.getsize(cale) > 2 * 1024 * 1024:
                continue
            with open(cale, encoding='utf-8', errors='replace') as f:
                candidat = None
                for linie in f:
                    if linie.startswith('#SERVICE '):
                        candidat = None
                        parti = linie[9:].strip().split(':', 10)
                        if len(parti) != 11 or parti[0] not in ('4097', '5001', '5002'):
                            continue
                        url_si_nume = parti[10].split(':', 1)
                        url = unquote(url_si_nume[0])
                        u = urlsplit(url)
                        if u.scheme not in ('http', 'https') or u.username or u.password or u.query or u.fragment or u.port:
                            continue
                        if not re.fullmatch(r'live[0-9]*-mediaset-it\.akamaized\.net', u.hostname or ''):
                            continue
                        if not re.fullmatch(r'/Content/[a-zA-Z0-9_/-]+/channel\([a-zA-Z0-9]+\)/index\.m3u8', u.path):
                            continue
                        candidat = url
                        if len(url_si_nume) > 1:
                            cheie = re.sub('[^a-z0-9]', '', url_si_nume[1].lower())
                            if cheie in canale:
                                gasite.setdefault(canale[cheie], (canale[cheie], candidat, 'lista locala'))
                    elif candidat and linie.startswith('#DESCRIPTION '):
                        cheie = re.sub('[^a-z0-9]', '', linie[13:].strip().lower())
                        if cheie in canale:
                            gasite.setdefault(canale[cheie], (canale[cheie], candidat, 'lista locala'))
        except (OSError, ValueError):
            continue
    return [gasite[n] for n in ('Rete 4', 'Canale 5', 'Italia 1', '20 Mediaset') if n in gasite]


def mediasetXml(radacina='/etc/enigma2'):
    return listaXml(canali=mediasetLocale(radacina), nome='Mediaset (surse locale)', id_prefix='mediaset-locale')


def listaXml(numai_rtl=False, canali=None, nome=None, id_prefix='italia-internet'):
    root = ET.Element('ServiceList', xmlns='urn:dvb:metadata:servicediscovery:2024', version='1')
    ET.SubElement(root, 'Name').text = nome or ('RTL Italia (surse oficiale)' if numai_rtl else NUME)
    ET.SubElement(root, 'ProviderName').text = 'HD Satelit'
    for n, (nume, url, _sursa) in enumerate(canali if canali is not None else (CANALE[:9] if numai_rtl else CANALE), 1):
        service = ET.SubElement(root, 'Service', version='1')
        ET.SubElement(service, 'UniqueIdentifier').text = 'tag:hdsatelit.com,2026:%s-%d' % (id_prefix, n)
        ET.SubElement(service, 'ServiceName').text = nume
        if SIGLE.get(nume):
            material = ET.SubElement(service, 'RelatedMaterial')
            ET.SubElement(material, 'HowRelated', href='urn:dvb:metadata:cs:HowRelatedCS:2021:1001.2')
            locator = ET.SubElement(material, 'MediaLocator')
            ET.SubElement(locator, 'MediaUri', contentType='image/png').text = SIGLE[nume]
        instance = ET.SubElement(service, 'ServiceInstance', priority='1')
        ET.SubElement(instance, 'Locator', href=url)
    if not numai_rtl and canali is None:
        # Catalogul local al extensiei completeaza numai lista Italia Internet, nu si Mediaset din sursele locale.
        supliment = locale()
        identificatori = []
        for n, c in enumerate(supliment, 1):
            uid = 'tag:hdsatelit.com,2026:legal-online-tv-' + str(c.get('id', n))
            service = ET.SubElement(root, 'Service', version='1')
            ET.SubElement(service, 'UniqueIdentifier').text = uid
            ET.SubElement(service, 'ServiceName').text = c['nume']
            sigla = c.get('sigla', '')
            if isinstance(sigla, str) and sigla.startswith(('https://', 'http://')):
                material = ET.SubElement(service, 'RelatedMaterial')
                ET.SubElement(material, 'HowRelated', href='urn:dvb:metadata:cs:HowRelatedCS:2021:1001.2')
                locator = ET.SubElement(material, 'MediaLocator')
                fel = 'image/svg+xml' if urlsplit(sigla).path.endswith('.svg') else 'image/png'
                ET.SubElement(locator, 'MediaUri', contentType=fel).text = sigla
            instance = ET.SubElement(service, 'ServiceInstance', priority='1')
            ET.SubElement(instance, 'Locator', href=c['flux'])
            regiuni = c.get('regiuni', [])
            identificatori.append((uid, [r for r in regiuni if isinstance(r, str)] if isinstance(regiuni, list) else []))
        toate = sorted({r for _u, rr in identificatori for r in rr})
        if toate:
            regionlist = ET.SubElement(root, 'RegionList')
            default = ET.SubElement(root, 'LCNTable')
            for n in range(1, len(CANALE) + 1):
                ET.SubElement(default, 'LCN', serviceRef='tag:hdsatelit.com,2026:italia-internet-%d' % n, channelNumber=str(n))
            for n, (uid, _rr) in enumerate(identificatori, 100):
                ET.SubElement(default, 'LCN', serviceRef=uid, channelNumber=str(n))
            for regiune in toate:
                rid = 'it-local-' + hashlib.sha1(regiune.encode('utf-8')).hexdigest()[:12]
                region = ET.SubElement(regionlist, 'Region', regionID=rid)
                ET.SubElement(region, 'RegionName').text = regiune
                table = ET.SubElement(root, 'LCNTable')
                ET.SubElement(table, 'TargetRegion').text = rid
                for n in range(1, len(CANALE) + 1):
                    ET.SubElement(table, 'LCN', serviceRef='tag:hdsatelit.com,2026:italia-internet-%d' % n, channelNumber=str(n))
                ordine = sorted(identificatori, key=lambda x: regiune not in x[1])
                for lcn, (uid, _rr) in enumerate(ordine, 100):
                    ET.SubElement(table, 'LCN', serviceRef=uid, channelNumber=str(lcn))
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
