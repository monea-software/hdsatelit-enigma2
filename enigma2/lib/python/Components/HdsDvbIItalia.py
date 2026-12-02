# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Lista Internet italiana inclusa in imagine, separata de testul national DVB-I."""
import xml.etree.ElementTree as ET


def N_(text):
    return text


ADRESA = "hds:italia-internet"
VECHIE = "https://kinedev.it/dvbi/icsr/sl/VPoC2_SL.xml"
NUME = "Italia Internet"
MESAJ = N_("Lista națională DVB-I italiană configurată nu este disponibilă. Italia Internet conține 14 canale din surse oficiale, verificate pe receptor; este o listă alternativă.")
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


def adresaActuala(adresa):
    return ADRESA if adresa == VECHIE else adresa


def intrare():
    return dict(adresa=ADRESA, lista=NUME, furnizor="HD Satelit", tari=["ITA"], proba=False, registru="imagine", mesaj=MESAJ)


def listaXml():
    root = ET.Element('ServiceList', xmlns='urn:dvb:metadata:servicediscovery:2024', version='1')
    ET.SubElement(root, 'Name').text = NUME
    ET.SubElement(root, 'ProviderName').text = 'HD Satelit'
    for n, (nume, url, _sursa) in enumerate(CANALE, 1):
        service = ET.SubElement(root, 'Service', version='1')
        ET.SubElement(service, 'UniqueIdentifier').text = 'tag:hdsatelit.com,2026:italia-internet-%d' % n
        ET.SubElement(service, 'ServiceName').text = nume
        instance = ET.SubElement(service, 'ServiceInstance', priority='1')
        ET.SubElement(instance, 'Locator', href=url)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
