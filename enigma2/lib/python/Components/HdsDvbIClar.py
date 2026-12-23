# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbIClar: channels from DVB-I lists that come protected (DRM), but which the station itself provides in the clear on its live
# page. The clear address of the station replaces the protected one, so that the same row in the list can start.
#
# Why (DRM0612A, support 579229, SF8008 from Morocco): ANT1 HD from the Greek list AnixeTV
# (spark3.smart-tv-data.com) is encrypted DASH (cenc), with license only PlayReady (DRM2, 26.11.2026: paid license, given
# only to manufacturers; Eduard: we don't pay it), so the image shows it as "Protected channel (DRM)" (DRM1, DRL0412A).
# The same station broadcasts CLEAR (HLS without keys) on its live page: https://www.antenna.gr/Live requests
# https://www.antenna.gr/templates/data/live, which responds with the address in TABLE. Same for Alpha, Skai and Star, each
# on its own page. Verified on 06.12.2026, from Romania: HLS lists without EXT-X-KEY, segments without encv/tenc/pssh, and
# started via enigma2 on SF8008 0.8.0 (ANT1 1,4 s, Alpha 1,2 s, Skai 1,1 s, Star 1,4 s, without stops).
#
# A row from TABLE: (protected address from list, host and path, without scheme, without ?... and without
#                     #...; clear address of the station; station page that provides it, for later checks; date).
#   - Clear address may have headers for the player at the end (#Name=value&..., lib/service/hdshttp.h: I pass them
#     to HLS variants and segments too). The ANT1 CDN responds 403 to any foreign Referer, and hlsdemux in GStreamer sets
#     the main list address as Referer for variants and segments by itself; "#Referer=" sends it EMPTY, which the CDN
#     receives (as a request without Referer). We do not send the station page as Referer.
#   - Addresses with tokens or signatures in the path (they expire) are not entered, nor are addresses taken from IPTV lists without the station page.
#   - Some shows don't have internet rights: then the station itself shows a waiting screen on the clear
#     stream (Star: "Live Streaming starts at the next show..."), just like on its site.
#   - When the clear address no longer works (404, or 403/451 from the user's country), the local attempt (HdsDvbIIncercare) sees
#     it like any channel: "address does not exist" or "stopped for country", with message towards VPN. Then the row here changes
#     (station page says new address) or is removed; the protected address is no longer attempted, it would still give DRM.
#   - Country: streams are those of Greek stations; they work from Romania (06.12.2026), from other countries they may be stopped by
# the station. Without enigma2: PC tests load it directly.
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

# Test channels whose manifest offers every track at once; the player downloads all of them. FAX1612K (AS1051, SF8008 0.8.0,
# 13.12.2026): "BBC Test" (avc-full.mpd, 22 track sets) grew enigma2 by ~2 MB/s until the receiver froze and restarted.
# The same publisher offers the same picture with one stereo sound and one subtitle (3 sets, checked on 22.12.2026).
# (heavy manifest, host and path; the light one; date)
USOARE = (
	("rdmedia.bbc.co.uk/testcard/vod/manifests/avc-full.mpd",
		"https://rdmedia.bbc.co.uk/testcard/vod/manifests/avc-ctv-stereo-en.mpd", "2026-12-22"),
)


def _cheie(url):
	"""'https://Host/path?x=1#y' -> 'host/path' (lowercase); '' when it's not an http(s) address."""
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
_CLARE.update((_cheie("https://" + grea), usoara) for grea, usoara, _data in USOARE)


def clar(url):
	"""Clear (TABEL) or light (USOARE) address of the station for a known one from DVB-I lists; otherwise unchanged."""
	return _CLARE.get(_cheie(url), url)
