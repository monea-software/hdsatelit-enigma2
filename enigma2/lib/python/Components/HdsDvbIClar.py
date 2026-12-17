# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbIClar: canalele din listele DVB-I care vin protejate (DRM), dar pe care postul insusi le da si clare, pe pagina
# lui de direct. Adresa clara a postului ia locul celei protejate, ca acelasi rand din lista sa porneasca.
#
# De ce (DRM0612A, asistenta 579229, SF8008 din Maroc): ANT1 HD din lista greceasca AnixeTV
# (spark3.smart-tv-data.com) e DASH criptat (cenc), cu licenta numai PlayReady (DRM2, 26.11.2026: licenta contra cost,
# data numai producatorilor; Eduard: nu o platim), deci imaginea il arata "Canal protejat (DRM)" (DRM1, DRL0412A).
# Acelasi post isi da emisia CLARA (HLS fara chei) pe pagina lui de direct: https://www.antenna.gr/Live cere
# https://www.antenna.gr/templates/data/live, care raspunde cu adresa din TABEL. La fel Alpha, Skai si Star, fiecare
# pe pagina lui. Verificat pe 06.12.2026, din Romania: listele HLS fara EXT-X-KEY, segmentele fara encv/tenc/pssh, si
# pornite prin enigma2 pe SF8008 0.8.0 (ANT1 1,4 s, Alpha 1,2 s, Skai 1,1 s, Star 1,4 s, fara opriri).
#
# Un rand din TABEL: (adresa protejata din lista, gazda si cale, fara schema, fara ?... si fara #...;
#                     adresa clara a postului; pagina postului care o da, pentru verificarile de mai tarziu; data).
#   - Adresa clara poate avea la coada antete pentru player (#Nume=valoare&..., lib/service/hdshttp.h: trec si la
#     variantele si segmentele HLS). CDN-ul ANT1 raspunde 403 la orice Referer strain, iar hlsdemux din GStreamer pune
#     singur ca Referer adresa listei principale la variante si segmente; "#Referer=" il trimite GOL, pe care CDN-ul il
#     primeste (ca pe o cerere fara Referer). Nu trimitem pagina postului ca Referer.
#   - Nu intra adrese cu jeton sau semnatura in cale (expira) si nici adrese luate din liste IPTV fara pagina postului.
#   - Unele emisiuni nu au drepturi pentru internet: atunci postul insusi arata pe fluxul clar un ecran de asteptare
#     (Star: "Live Streaming-ul incepe la urmatoarea emisiune ..."), la fel ca pe site-ul lui.
#   - Cand adresa clara nu mai merge (404, sau 403/451 din tara omului), incercarea din casa (HdsDvbIIncercare) o vede
#     ca pe orice canal: "adresa nu mai exista" sau "oprit pentru tara", cu mesajul spre VPN. Atunci randul de aici se
#     schimba (pagina postului spune adresa noua) sau se scoate; adresa protejata nu se mai incearca, ar da tot DRM.
#   - Tara: fluxurile sunt ale posturilor grecesti; din Romania merg (06.12.2026), din alte tari pot fi oprite de post.
# Fara enigma2: probele de pe PC il incarca direct.
from __future__ import absolute_import, unicode_literals

TABEL = (
	("spark3.smart-tv-data.com/ant1HD/ant1HD/manifest.mpd",
		"https://mcdn.antennaplus.gr/live/media0/Ant1/HLS/Ant1.m3u8#Referer=",
		"https://www.antenna.gr/templates/data/live", "2026-12-06"),
	("spark3.smart-tv-data.com/alphaHD/alphaHD/manifest.mpd",
		"https://alphatvlive2.siliconweb.com/alphatvlive/live_abr/playlist.m3u8",
		"https://www.alphatv.gr/live/", "2026-12-06"),
	("spark3.smart-tv-data.com/skaiHD/skaiHD/manifest.mpd",
		"https://skai-live.siliconweb.com/media/cambria4/index.m3u8",
		"https://www.skai.gr/tv/live", "2026-12-06"),
	("spark3.smart-tv-data.com/starHD/starHD/manifest.mpd",
		"https://livestar.siliconweb.com/media/star4/star4.m3u8",
		"https://www.star.gr/tv/live-stream/", "2026-12-06"),
)


def _cheie(url):
	"""'https://Gazda/cale?x=1#y' -> 'gazda/cale' (litere mici); '' cand nu e o adresa http(s)."""
	u = (url or "").strip()
	jos = u.lower()
	if jos.startswith("https://"):
		u = u[8:]
	elif jos.startswith("http://"):
		u = u[7:]
	else:
		return ""
	for semn in ("#", "?"):
		u = u.split(semn, 1)[0]
	return u.lower()


_CLARE = dict((_cheie("https://" + protejata), clara) for protejata, clara, _pagina, _data in TABEL)


def clar(url):
	"""Adresa clara a postului pentru o adresa protejata cunoscuta din listele DVB-I; altfel adresa neschimbata."""
	return _CLARE.get(_cheie(url), url)
