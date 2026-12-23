# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFilmRedare.py: why a movie cannot be played from a file and what the user is told.
#
# servicemp3 (lib/service/servicemp3.cpp) puts the reason in sUser+15, as text "type|cause|video|detail":
#   type missing a track has no element to lead it to the board (the rest of the movie works) component
#            the pipeline stopped because an element is missing (e.g., MPEG-PS demuxer) video/audio the receiver
#            decoder does not receive the format (error from dvbvideosink/dvbaudiosink) negotiation the
#            decoded image or sound has no path to the board (Theora, decoded in raw frames) format the file
#            cannot be unpacked; file: cannot be read (for a stream: the network) start the movie
#            did not start and did not move in 30 s; nothing: no track to play pipeline playbin
#            missing; error: any other GStreamer error decoder the HiSilicon
#            receiver no longer has decoder memory for files (platform daemon mapping failed at boot): the pipeline
#                        is not created, otherwise the first write of sinks in video0 or audio0 would stop the kernel
#                        (lib/dvb/hdspazavideo.h); it only passes at receiver reboot. It is not a defect to tell
#                        the user (no internal defect on TV): the receiver rebuilds its memory by itself,
#                        with standby reboot guards, and the movie starts after reboot
#                        (Components/HdsMemorieDriver.py, refacereFilm); on screen only TXT_PORNESTE, and when a guard
#                        stops the reboot, only TXT_NU_ACUM
#   heads GStreamer type without path (video/x-av1, audio/x-wma, video/mpeg...), can be empty
#   video 1 = image works, 0 = no, ? = not known yet
#   detail GStreamer message, in English (for log and technical row) Events:
# evUser+10 / +11 sound / image refused by sinks, evUser+12 a missing element, evUser+16 any other reason
# (GStreamer text never reaches the screen, only the technical row). Here:
# format name in plain language (a type without a known name is "an unknown format", GStreamer type remains
# only in the technical row), verdict (movie stops or works without sound) and texts. Used by the player
# (Screens/InfoBarGenerics.py, InfoBarFilmRefuz), web page (HdsWebControl/filme_web.py) and PC tests.
# The file imports nothing from enigma2 at load.

import re

# eServiceFactoryMP3::id: movies and music from files, internet streams
TIP_FILM = 4097
MAX_NUME = 20		# format name in the TV message
FLUXURI = ("http://", "https://", "udp://", "rtp://", "rtsp://", "rtspt://", "mms://")
# address schemes: servicemp3 puts them in "headers" when the GStreamer network source is missing (e.g., souphttpsrc without
# libsoup on Vu+ Solo SE 0.7.4, support 743444): it is not the image format that is missing, but a network component
SCHEME = ("http", "https", "rtmp", "rtmps", "rtmpt", "rtsp", "rtspt", "mms", "mmsh", "udp", "rtp", "srt", "ftp", "hls")


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _tFilm(text):
	return _t(text)


def _tCanal(text):
	"""As _t, with the phrase about the channel instead of the one about the movie (PENTRU_CANAL), where it exists."""
	return _t(PENTRU_CANAL.get(text, text))


# GStreamer type -> shown name (longest prefix first); format names are not translated
FORMATE_VIDEO = (
	("video/x-av1", "AV1"),
	("video/x-theora", "Theora"),
	("video/x-h266", "H.266 (VVC)"),
	("video/x-gst-fourcc-avs3", "AVS3"),
	("video/x-avs3", "AVS3"),
	("video/x-avs2", "AVS2"),
	("video/x-cavs", "AVS"),
	("video/x-pn-realvideo", "RealVideo"),
	("video/x-wmv", "WMV"),
	("video/x-vp6-flash", "VP6"),
	("video/x-vp6-alpha", "VP6"),
	("video/x-vp6", "VP6"),
	("video/x-vp8", "VP8"),
	("video/x-vp9", "VP9"),
	("video/x-dirac", "Dirac"),
	("video/x-prores", "ProRes"),
	("video/x-ffv", "FFV1"),
	("video/x-h264", "H.264"),
	("video/x-h265", "H.265 (HEVC)"),
	("video/x-divx", "DivX"),
	("video/x-xvid", "Xvid"),
	("video/x-3ivx", "3ivx"),
	("video/x-msmpeg", "MS-MPEG4"),
	("video/x-h263", "H.263"),
	("video/x-flash-video", "Flash (Sorenson)"),
	("video/x-svq", "Sorenson"),
	("video/x-cinepak", "Cinepak"),
	("video/x-indeo", "Indeo"),
	("video/x-huffyuv", "HuffYUV"),
	("video/x-dnxhd", "DNxHD"),
	("video/x-jpeg", "MJPEG"),
	("image/jpeg", "MJPEG"),
	("image/png", "PNG"),
	("video/mpeg", "MPEG"),
)
FORMATE_SUNET = (
	("audio/x-wma", "WMA"),
	("audio/x-true-hd", "Dolby TrueHD"),
	("audio/x-truehd", "Dolby TrueHD"),
	("audio/AMR-WB", "AMR-WB"),
	("audio/AMR", "AMR"),
	("audio/x-ape", "APE"),
	("audio/x-wavpack", "WavPack"),
	("audio/x-alac", "ALAC"),
	("audio/x-pn-realaudio", "RealAudio"),
	("audio/x-eac3", "E-AC-3"),
	("audio/x-ac4", "AC-4"),
	("audio/x-mpeg-h", "MPEG-H"),
	("audio/x-ac3", "AC-3"),
	("audio/x-dts", "DTS"),
	("audio/x-opus", "Opus"),
	("audio/x-vorbis", "Vorbis"),
	("audio/x-flac", "FLAC"),
	("audio/x-speex", "Speex"),
	("audio/x-nellymoser", "Nellymoser"),
	("audio/x-adpcm", "ADPCM"),
	("audio/x-lpcm", "LPCM"),
	("audio/x-private1-lpcm", "LPCM"),
	("audio/x-raw", "PCM"),
	("audio/mpeg", "MPEG"),
)
# containers without demuxer in the image: what files they are
CONTAINERE = (
	("video/mpeg,systemstream=(boolean)true", N_("MPG și VOB")),
	("video/mpeg,systemstream=true", N_("MPG și VOB")),
	("video/x-ms-asf", N_("WMV și ASF")),
	("application/vnd.rn-realmedia", N_("RM și RMVB")),
)
# names from file tags (GST_TAG_VIDEO_CODEC, lowercase), for "negotiation", when the type without path is unknown:
# the image of these formats has no path to the board decoder (decoded in raw frames, which no one takes)...
IMAGINE_FARA_DRUM = ("theora", "av1", "vvc", "h.266", "h266", "avs3", "avs2", "prores", "dirac", "ffv", "realvideo", "jpeg", "png",
	"cinepak", "indeo", "huffyuv", "dnxhd", "snow", "avs")
# ...and these have one (dvbvideosink): when the image is one of them, the sound is the one without a path
IMAGINE_CU_DRUM = ("h.264", "h264", "avc", "h.265", "h265", "hevc", "mpeg", "divx", "xvid", "3ivx", "vc-1", "vc1",
	"wmv", "vp8", "vp9", "h.263", "h263", "sorenson", "flash")

TXT_REFUZ = N_("Filmul nu se poate reda pe acest receptor.")
TXT_FARA_IMAGINE = N_("Filmul nu se poate afișa pe acest receptor.")
TXT_FARA_SUNET = N_("Filmul merge fără sunet.")
TXT_INCA_NU = N_("Filmul nu se poate reda încă.")
TXT_FORMAT_IMAGINE = N_("Imaginea este în formatul %s, pe care receptorul nu îl cunoaște.")
TXT_FORMAT_SUNET = N_("Sunetul este în formatul %s, pe care receptorul nu îl cunoaște.")
TXT_IMAGINE_NECUNOSCUTA = N_("Imaginea este într-un format pe care receptorul nu îl cunoaște.")
TXT_SUNET_NECUNOSCUT = N_("Sunetul este într-un format pe care receptorul nu îl cunoaște.")
TXT_FORMATE_NECUNOSCUTE = N_("Imaginea sau sunetul este într-un format pe care receptorul nu îl cunoaște.")
TXT_UNUL = N_("Receptorul nu cunoaște unul dintre aceste formate.")
TXT_CONTAINER = N_("Fișierele %s au nevoie de o componentă care nu este încă în programul receptorului.")
TXT_NEDESCHIS = N_("Fișierul nu se poate deschide: poate fi deteriorat sau într-un format necunoscut.")
TXT_STRICAT = N_("Fișierul este deteriorat și redarea a fost oprită.")
TXT_NECITIT = N_("Fișierul nu se poate citi. Verifică dacă stick-ul sau discul este încă legat la receptor.")
TXT_RETEA = N_("Legătura cu serverul filmului s-a întrerupt. Verifică rețeaua și încearcă încă o dată.")
TXT_NEPORNIT = N_("Filmul nu a pornit în 30 de secunde, așa că a fost oprit. Încearcă încă o dată.")
TXT_NIMIC = N_("Fișierul nu are imagine sau sunet pe care receptorul să le poată reda.")
TXT_FARA_REDARE = N_("Redarea filmelor nu este pregătită: lipsește o componentă din programul receptorului.")
TXT_FARA_RETEA = N_("Filmele de pe internet au nevoie de o componentă de rețea care lipsește din programul receptorului.")
TXT_FORMATE = N_("Imagine: %s. Sunet: %s.")
TXT_NU_ACUM = N_("Filmul nu poate porni acum.")
# decoder memory lack ("decoder" type): the receiver recovers it by itself, so only the short text on screen, no defect
TXT_PORNESTE = N_("Filmul pornește imediat.")
# an internet channel from the channel list (type 4097 in the main bar): same verdicts, said about the channel
TXT_CANAL_REFUZ = N_("Canalul nu se poate reda pe acest receptor.")
TXT_CANAL_FARA_SUNET = N_("Canalul merge fără sunet.")
TXT_CANAL_RETEA = N_("Legătura cu serverul canalului s-a întrerupt. Verifică rețeaua și încearcă încă o dată.")
TXT_CANAL_NEPORNIT = N_("Canalul nu a pornit în 30 de secunde, așa că a fost oprit. Încearcă încă o dată.")
TXT_CANAL_NEDESCHIS = N_("Fluxul canalului nu se poate desface: poate fi într-un format necunoscut.")
TXT_CANAL_NIMIC = N_("Canalul nu trimite imagine sau sunet pe care receptorul să le poată reda.")
TXT_CANAL_NU_ACUM = N_("Canalul nu poate porni acum.")
TXT_CANAL_PORNESTE = N_("Canalul pornește imediat.")
TXT_CANAL_FARA_RETEA = N_("Canalele de pe internet au nevoie de o componentă de rețea care lipsește din programul receptorului.")
# 0.8.0 FX3: the server of a stream answered with an HTTP error, or its name was not found
# (lib/service/servicemp3.cpp hdsDetaliuFlux: "stream-error http-407", "stream-error dns"); the person thought the
# receiver was at fault
TXT_HTTP_REFUZ = N_("Serverul a refuzat legătura (HTTP %d). Verifică la furnizor dacă linia ta este activă.")
TXT_HTTP_LIPSA = N_("Serverul nu mai are acest flux (HTTP %d). Lista poate fi veche: ia-o din nou de la furnizor.")
TXT_HTTP_SERVER = N_("Serverul are o problemă (HTTP %d). Internetul tău merge; încearcă mai târziu.")
TXT_HTTP_ALTA = N_("Serverul a răspuns cu eroarea HTTP %d. Încearcă mai târziu sau întreabă furnizorul.")
TXT_DNS = N_("Numele serverului nu se găsește. Verifică adresa din listă și internetul receptorului.")
# 0.8.0 DRM1: a DVB-I stream found encrypted with DRM (Widevine/PlayReady in the manifest) by the home check
# (Components/HdsDvbIIncercare.DRM, stored in HdsDvbIDate); GStreamer has no decryptor, the person saw "another error"
TXT_DRM_TITLU = N_("Canal protejat (DRM)")
TXT_DRM = N_("Televiziunea trimite acest canal criptat (DRM), iar receptorul nu îl poate decripta.")
TXT_DRM_FILM_TITLU = N_("Film protejat (DRM)")
TXT_DRM_FILM = N_("Filmul vine criptat (DRM), iar receptorul nu îl poate decripta.")
# DRL0412A (request: "write ... that the license is paid and can only be obtained by the receiver
# manufacturer" and "write this in the message on the receiver too"): why, only for a channel, appended after TXT_DRM
# (separate text, so TXT_DRM translations remain valid). Verified on Microsoft PlayReady pages (licensing): the client is provided
# only under the Final Product License contract, with fees, to firms, with the Microsoft certificate of each product;
# protected DVB-I channels from registries (AnixeTV, Action 24, RTL) are only PlayReady. Not all DRM is PlayReady: "usually".
# Same text in the Watch web page (HdsWebControl/internet_web.py).
TXT_DRM_LICENTA = N_("De obicei, protecția este PlayReady, de la Microsoft. Licența lui este contra cost și se dă numai producătorilor de receptoare, așa că o imagine gratuită ca a noastră nu o poate include.")
_HTTP = re.compile(r"\bhttp-(\d{3})\b")
PENTRU_CANAL = {
	TXT_REFUZ: TXT_CANAL_REFUZ,
	TXT_FARA_IMAGINE: TXT_CANAL_REFUZ,
	TXT_INCA_NU: TXT_CANAL_REFUZ,
	TXT_FARA_SUNET: TXT_CANAL_FARA_SUNET,
	TXT_RETEA: TXT_CANAL_RETEA,
	TXT_NEPORNIT: TXT_CANAL_NEPORNIT,
	TXT_NEDESCHIS: TXT_CANAL_NEDESCHIS,
	TXT_NIMIC: TXT_CANAL_NIMIC,
	TXT_NU_ACUM: TXT_CANAL_NU_ACUM,
	TXT_PORNESTE: TXT_CANAL_PORNESTE,
	TXT_FARA_RETEA: TXT_CANAL_FARA_RETEA,
}


_ADRESA = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'<>]+")


class Verdict(object):
	"""What is said: title (a phrase), detail (second phrase), technical row (in English, may be missing) and whether
	the movie stops (refuse) or continues."""
	__slots__ = ("fel", "refuza", "titlu", "detaliu", "tehnic")

	def __init__(self, fel, refuza, titlu, detaliu, tehnic=""):
		self.fel = fel
		self.refuza = refuza
		self.titlu = titlu
		self.detaliu = detaliu
		# after a redirect (IPTV channels, Components/HdsIptvAdrese.py) the GStreamer message may contain the address with the password in it
		self.tehnic = _ADRESA.sub("<adresa>", tehnic or "")

	def text(self):
		"""TV window text: simple phrase on the first line, explanation below it. The HDSatelit skin message box has
		room for three lines (1036x148, HdsRegular;34), all used by title and explanation, so the technical row does
		not enter here: it remains in the log and on the web page."""
		if self.detaliu:
			return self.titlu + "\n" + self.detaliu
		return self.titlu

	def dict(self):
		return {"fel": self.fel, "refuza": self.refuza, "titlu": self.titlu, "detaliu": self.detaliu,
			"tehnic": self.tehnic}


def desparte(motiv):
	""""type|heads|video|detail" -> tuple of the four (empty strings where missing)."""
	parti = (motiv or "").split("|", 3)
	while len(parti) < 4:
		parti.append("")
	return tuple(p.strip() for p in parti)


def _fara_spatii(text):
	return "".join((text or "").split())


def _cauta(tabel, capuri):
	c = _fara_spatii(capuri)
	for prefix, nume in tabel:
		if c == prefix or c.startswith(prefix + ","):
			return nume
	return ""


def numeContainer(capuri):
	"""Files without demuxer in the image ("MPG and VOB"), translated, or ""."""
	c = _fara_spatii(capuri)
	for prefix, nume in CONTAINERE:
		if c == prefix or c.startswith(prefix + ","):
			return _t(nume)
	return ""


def _fourcc(capuri):
	"""Four-letter code of an unknown track (fourcc=(string)XQZW or fourcc=(int)N, with letters in file
	order), or ""."""
	c = _fara_spatii(capuri)
	i = c.find("fourcc=")
	if i < 0:
		return ""
	valoare = c[i + 7:].split(",", 1)[0]
	tip = ""
	if valoare.startswith("("):
		tip, _sep, valoare = valoare[1:].partition(")")
	if tip in ("int", "uint", "guint") or valoare.isdigit():
		try:
			n = int(valoare)
		except ValueError:
			return ""
		valoare = "".join(chr((n >> (8 * k)) & 0xFF) for k in range(4))
	if len(valoare) == 4 and all(32 < ord(x) < 127 for x in valoare):
		return valoare
	return ""


def _camp(c, cheie):
	"""Value of a field from headers without spaces ("mpegversion=(int)4" -> "4", without type and quotes, lowercase), or ""."""
	m = re.search(r"(?:^|,)" + re.escape(cheie) + r"=(?:\([^)]*\))?([^,;]*)", c)
	return m.group(1).strip('"').lower() if m else ""


# audio/mpeg with mpegversion 2 or 4: profile from headers (aacparse, qtdemux, tsdemux) -> shown name
PROFILE_AAC = {
	"lc": "AAC",
	"main": "AAC Main",
	"he-aac": "HE-AAC",
	"he-aac-v1": "HE-AAC",
	"he-aac-v2": "HE-AAC v2",
	"ssr": "AAC SSR",
	"ltp": "AAC LTP",
}
STRATURI_MPEG = {"1": "MP1", "2": "MP2", "3": "MP3"}
VERSIUNI_VIDEO_MPEG = {"1": "MPEG-1", "2": "MPEG-2", "4": "MPEG-4"}


def _numeMpeg(c):
	"""audio/mpeg and video/mpeg tell more formats: name after mpegversion, layer and profile (MP3, MP2, AAC, AAC Main,
	HE-AAC; MPEG-1, MPEG-2, MPEG-4), or "" when fields are missing (general name from table remains)."""
	if c == "audio/mpeg" or c.startswith("audio/mpeg,"):
		versiune = _camp(c, "mpegversion")
		if versiune == "1":
			return STRATURI_MPEG.get(_camp(c, "layer"), "")
		if versiune in ("2", "4"):
			return PROFILE_AAC.get(_camp(c, "profile") or _camp(c, "base-profile"), "AAC")
		return ""
	if (c == "video/mpeg" or c.startswith("video/mpeg,")) and _camp(c, "systemstream") not in ("true", "1"):
		return VERSIUNI_VIDEO_MPEG.get(_camp(c, "mpegversion"), "")
	return ""


def numeFormat(capuri):
	"""Format name from a GStreamer type; an unknown AVI track by its four-letter code; "" for a type without a
	known name (audio/x-unknown, a new type): on screen it becomes "an unknown format"."""
	c = _fara_spatii(capuri)
	if not c:
		return ""
	nume = _numeMpeg(c) or _cauta(FORMATE_VIDEO, c) or _cauta(FORMATE_SUNET, c)
	if nume:
		return nume
	return _fourcc(c)


def _scurt(nume):
	# names from file tags can be long ("MPEG-4 AAC audio, High Efficiency"): truncated, so the message fits
	return (nume or "").strip()[:MAX_NUME]


def _formateCunoscute(codec_video, codec_sunet):
	v = _scurt(codec_video)
	s = _scurt(codec_sunet)
	if not v and not s:
		return ""
	return _t(TXT_FORMATE) % (v or "-", s or "-")


def ajutorFormate(video=None, sunet=None):
	"""Extensions recognized by the list, without promising decoding of any track in the container."""
	if video is None or sunet is None:
		try:
			from Components.FileList import MOVIE_EXTENSIONS, AUDIO_EXTENSIONS
			video, sunet = MOVIE_EXTENSIONS, AUDIO_EXTENSIONS
		except ImportError:
			return _t("MP4 și MKV sunt containere. Redarea depinde de pistele din fișier și de decodoarele receptorului. Formatul pistelor apare la informațiile filmului.")
	def lista(valori):
		return ", ".join(sorted(v.lstrip(".").upper() for v in valori))
	return _t("Fișiere video recunoscute în listă: %s.\nFișiere audio: %s.\n\nMP4 și MKV sunt containere. Redarea imaginii și a sunetului depinde de pistele din fișier și de decodoarele receptorului. Formatul pistelor și motivul unui refuz apar la informațiile filmului și în pagina web Filme.") % (lista(video), lista(sunet))


def esteSchema(capuri):
	""""headers" is an address scheme (http, https, rtmp...), not a GStreamer type (those have "/")."""
	return _fara_spatii(capuri).lower() in SCHEME


def _are(nume, lista):
	n = (nume or "").lower()
	return bool(n) and any(x in n for x in lista)


def _imagine(nume):
	"""Explanation for image without path: with format name, or "an unknown format"."""
	return _t(TXT_FORMAT_IMAGINE) % nume if nume else _t(TXT_IMAGINE_NECUNOSCUTA)


def _sunet(nume):
	return _t(TXT_FORMAT_SUNET) % nume if nume else _t(TXT_SUNET_NECUNOSCUT)


def verdict(motiv, codec_video="", codec_sunet="", flux=False, canal=False, server=True):
	"""Verdict for the reason from sUser+15 (None when there is nothing to say). codec_video and codec_sunet are the labels
	from the file (sTagVideoCodec, sTagAudioCodec), used when the type without path is unknown; stream: the movie comes
	from the internet (a read error is then the network, not the stick); channel: a channel from the channel list (main bar),
	so the phrases say 'channel', not 'movie' (PENTRU_CANAL); server: the stream comes straight from its server (not
	through a relay on the receiver, whose own HTTP answer is not the server's)."""
	_t = _tCanal if canal else _tFilm
	fel, capuri, video, detaliu = desparte(motiv)
	if not fel:
		return None
	if fel == "decodor":
		# the file is not to blame: decoder memory is missing until receiver reboot. No internal defect on screen:
		# player requests recovery (HdsMemorieDriver.refacereFilm) and shows verdictRefacere() then; when a guard stops it,
		# only the short phrase remains. Technical reason remains in the technical row and log.
		return Verdict(fel, True, _t(TXT_NU_ACUM), "", detaliu)
	formate = _formateCunoscute(codec_video, codec_sunet)
	container = numeContainer(capuri)
	nume = numeFormat(capuri)
	e_sunet = capuri.startswith("audio/")
	if fel in ("lipsa", "componenta") and esteSchema(capuri):
		# network source missing (GStreamer element for address scheme): stream does not start at all, regardless
		# of image format; "unknown format" is not said
		return Verdict(fel, True, _t(TXT_INCA_NU), _t(TXT_FARA_RETEA), capuri or detaliu)
	if container and fel in ("lipsa", "componenta", "video", "sunet"):
		# it is not that the receiver cannot: a component is missing from its software
		return Verdict(fel, True, _t(TXT_INCA_NU), _t(TXT_CONTAINER) % container, capuri or detaliu)
	if fel == "lipsa":
		if e_sunet and video == "1":
			return Verdict(fel, False, _t(TXT_FARA_SUNET), _sunet(nume), capuri)
		if e_sunet:
			return Verdict(fel, True, _t(TXT_REFUZ), _sunet(nume), capuri)
		return Verdict(fel, True, _t(TXT_FARA_IMAGINE), _imagine(nume or _scurt(codec_video)), capuri)
	if fel in ("componenta", "video", "sunet"):
		if fel == "sunet" or e_sunet:
			return Verdict(fel, True, _t(TXT_REFUZ), _sunet(nume or _scurt(codec_sunet)), capuri or detaliu)
		return Verdict(fel, True, _t(TXT_FARA_IMAGINE), _imagine(nume or _scurt(codec_video)), capuri or detaliu)
	if fel == "negociere":
		# which track has no path, by file name: an image without a decoder on the board (Theora, AV1), otherwise sound
		# next to an image that has a path; when unknown, both names
		if _are(codec_video, IMAGINE_FARA_DRUM):
			return Verdict(fel, True, _t(TXT_FARA_IMAGINE), _imagine(_scurt(codec_video)), detaliu)
		if codec_sunet and _are(codec_video, IMAGINE_CU_DRUM):
			return Verdict(fel, True, _t(TXT_REFUZ), _sunet(_scurt(codec_sunet)), detaliu)
		if formate:
			return Verdict(fel, True, _t(TXT_REFUZ), formate + " " + _t(TXT_UNUL), detaliu)
		return Verdict(fel, True, _t(TXT_REFUZ), _t(TXT_FORMATE_NECUNOSCUTE), detaliu)
	if fel == "stricat":
		return Verdict(fel, True, _t(TXT_REFUZ), _t(TXT_STRICAT), detaliu)
	if fel == "format":
		return Verdict(fel, True, _t(TXT_REFUZ), _t(TXT_NEDESCHIS), detaliu)
	if flux and server and fel in ("fisier", "eroare"):
		server = textServerFlux(detaliu)
		if server:
			return Verdict(fel, True, _t(TXT_REFUZ), server, detaliu)
	if fel == "fisier":
		return Verdict(fel, True, _t(TXT_REFUZ), _t(TXT_RETEA) if flux else _t(TXT_NECITIT), detaliu)
	if fel == "pornire":
		return Verdict(fel, True, _t(TXT_REFUZ), _t(TXT_NEPORNIT), formate)
	if fel == "nimic":
		return Verdict(fel, True, _t(TXT_REFUZ), _t(TXT_NIMIC), formate)
	if fel == "pipeline":
		return Verdict(fel, True, _t(TXT_REFUZ), _t(TXT_FARA_REDARE), "")
	return Verdict(fel, True, _t(TXT_REFUZ), formate, detaliu)


def textServerFlux(detaliu):
	"""The sentence for a stream whose server answered with an HTTP error or whose name was not found (the detail of
	sUser+15 from servicemp3: "stream-error http-NNN" / "stream-error dns"), or "" when the detail says neither."""
	d = detaliu or ""
	m = _HTTP.search(d)
	if m:
		cod = int(m.group(1))
		if cod in (401, 402, 403, 407, 451):
			return _t(TXT_HTTP_REFUZ) % cod
		if cod in (404, 410):
			return _t(TXT_HTTP_LIPSA) % cod
		if 500 <= cod <= 599:
			return _t(TXT_HTTP_SERVER) % cod
		if 300 <= cod <= 499:
			return _t(TXT_HTTP_ALTA) % cod
		return ""
	if re.search(r"\bstream-error dns\b", d):
		return _t(TXT_DNS)
	return ""


def verdictRefacere(tehnic="", canal=False):
	"""What is said when the receiver recovers its decoder memory to start the movie (or channel): a short phrase,
	no defect; movie does not stop manually (refuse False), receiver reboots and starts it afterwards."""
	_t = _tCanal if canal else _tFilm
	return Verdict("decodor", False, _t(TXT_PORNESTE), "", tehnic)


def esteDecodor(verdict_):
	"""The verdict states that decoder memory is missing (type "decoder")."""
	return verdict_ is not None and getattr(verdict_, "fel", "") == "decodor"


def verdictDinInfo(info, cale="", canal=False):
	"""Verdict of the movie that plays (info = iServiceInformation, path = movie path or address), or None. channel: a
	channel from the channel list (main bar), with phrases about the channel."""
	if info is None:
		return None
	try:
		from enigma import iServiceInformation
		motiv = info.getInfoString(iServiceInformation.sUser + 15)
		video = info.getInfoString(iServiceInformation.sTagVideoCodec)
		sunet = info.getInfoString(iServiceInformation.sTagAudioCodec)
	except Exception as e:
		print("[HdsFilmRedare] motivul nu se poate citi: %s" % e)
		return None
	v = verdict(motiv, video, sunet, esteFlux(cale) or canal, canal, not _adresaLocala(cale))
	if v is not None and v.refuza and v.fel not in ("decodor", "pipeline") and _releuServer(cale):
		v = verdictServer(v, cale)
	if v is not None and v.refuza and v.fel not in ("decodor", "pipeline") and esteFlux(cale):
		url = _manifestFlux(cale)
		if _protejatDrm(cale):
			v = verdictDrm(v.tehnic, canal)
		elif url is not None and not _adresaLocala(cale):
			_cereProbaDrm(url)
	return v


# DRM1 (TODO 26.11 DRM1, TDN0212G 02.12.2026): a DASH or HLS stream from an .m3u list or a plugin (not DVB-I) does not have the
# in-house attempt, so one encrypted with DRM remained "playback did not start" and retried endlessly. At the first refusal of such
# a stream, the manifest is read once, on a thread (screen does not wait), with the same attempt as for DVB-I
# (HdsDvbIIncercare.incearca); only a found DRM is noted (HdsDvbIDate.noteazaIncercari), and the next verdict (retry) says "Protected
# channel (DRM)" and HdsIptvReconectare no longer retries (HdsDvbIDate.protejatDrm finds the address even with list headers
# after # or |). An address is read once on startup; only when the network did not respond at all can it be read again.
_DRM_CERUTE = {}  # URL -> None while running, then the manifest result
MOTIVE_RETEA = ("timeout", "dns", "tls", "network")


def _manifestFlux(cale):
	"""address of a DASH (.mpd) or HLS (.m3u8) manifest, without headers put after # or |; otherwise None"""
	c = (cale or "").split("#", 1)[0].split("|", 1)[0].strip()
	if not c.lower().startswith(("http://", "https://")):
		return None
	return c if c.split("?", 1)[0].lower().endswith((".mpd", ".m3u8")) else None


def _probaDrm(url):
	"""on the probe thread: manifest read once; only DRM result is written (rest does not touch DVB-I attempts)"""
	try:
		from Components import HdsDvbIIncercare as I
		from Components import HdsDvbIDate as D
		stare, cod, diagnostic = I.incearcaDetaliat(url, verifica_init=False)
		if stare == I.NU_RASPUNDE and diagnostic.get("motiv") in MOTIVE_RETEA:
			# no network (not a broken manifest): address can be read again at the next refusal
			_DRM_CERUTE.pop(url, None)
		else:
			_DRM_CERUTE[url] = stare
		if stare == I.DRM:
			D.noteazaIncercari({url: (stare, cod)})
			print("[HdsFilmRedare] DRM: manifestul fluxului cere DRM (HTTP %d); verdictul urmator il spune" % cod)
		return stare
	except Exception as e:
		_DRM_CERUTE.pop(url, None)
		print("[HdsFilmRedare] proba DRM: %s" % type(e).__name__)
		return None


def _cereProbaDrm(url):
	"""starts DRM probe on a thread, once for an address; True when it started it"""
	if url in _DRM_CERUTE:
		return False
	_DRM_CERUTE[url] = None
	try:
		import threading
		fir = threading.Thread(target=_probaDrm, args=(url,), name="HdsFilmRedareDrm")
		fir.daemon = True
		fir.start()
		return True
	except Exception as e:
		_DRM_CERUTE.pop(url, None)
		print("[HdsFilmRedare] proba DRM nepornita: %s" % type(e).__name__)
		return False


def probaDrm(url, porneste=False):
	"""Share the refusal probe with a silent DASH startup. None means pending."""
	if porneste:
		_cereProbaDrm(url)
	stare = _DRM_CERUTE.get(url, "")
	return None if stare is None else stare == "drm"


def verdictDrm(tehnic="", canal=True):
	"""DRM1: the stream is encrypted with DRM (found by the home check, or by the manifest check of HdsFilmRedare for
	DASH/HLS from other lists): "Canal protejat (DRM)" instead of the generic refusal, "Film protejat (DRM)" for a film
	(canal=False, TDN0212G); felul "drm" is not transient, so Components/HdsIptvReconectare does not retry."""
	if not canal:
		return Verdict("drm", True, _t(TXT_DRM_FILM_TITLU), _t(TXT_DRM_FILM), tehnic)
	# DRL0412A: for channel and why (PlayReady license); message window grows up to 9 lines, then switches to pages
	return Verdict("drm", True, _t(TXT_DRM_TITLU), _t(TXT_DRM) + " " + _t(TXT_DRM_LICENTA), tehnic)


def _protejatDrm(cale):
	try:
		if _adresaLocala(cale) and "/tv/" in cale:
			from Components import HdsIptvAdrese as A
			flux = A.stareCale(cale)
			if flux is not None:
				return flux.get("motiv") == "drm"
		from Components import HdsDvbIDate as D
		return D.protejatDrm(cale)
	except Exception as e:
		print("[HdsFilmRedare] DRM: %s" % type(e).__name__)
		return False


def _adresaLocala(cale):
	"""The stream goes through a relay on the receiver (127.0.0.1 / localhost): the HTTP answer is the relay's."""
	c = (cale or "").replace("%3a", ":").replace("%3A", ":").lower()
	return "://127." in c or "://localhost" in c or "://[::1]" in c


def _releuServer(cale):
	"""Relay path for home media server movies; not a file on disk (/media/hdd/...)."""
	cale = cale or ""
	return cale.startswith("http://127.0.0.1") and "/media/" in cale


def verdictServer(v, cale):
	"""A movie from Emby/Jellyfin (relay, http://127.0.0.1:<port>/media/<source>/<key>) that does not work on the board, when the
	server was not allowed to transform it for the user (ErrorCode NotAllowed): window says what checkbox to set on the server, instead
	of the usual refusal (EMT, TODO 15.11 07:06). Otherwise the verdict remains. On TV (InfoBarFilmRefuz) and web page
	(filme_web) through the same verdictDinInfo."""
	try:
		from Components import HdsVodServere as S
		text = S.textRefuz(cale)
	except Exception as e:
		print("[HdsFilmRedare] refuzul serverului: %s" % type(e).__name__)
		return v
	if not text:
		return v
	titlu, detaliu, tehnic = text
	return Verdict("server", True, titlu, detaliu, "; ".join(x for x in (tehnic, v.tehnic) if x))


def esteFilm(ref):
	"""A service played by servicemp3 (file or stream)."""
	try:
		return ref is not None and ref.type == TIP_FILM
	except Exception:
		return False


def esteFlux(cale):
	return (cale or "").lower().startswith(FLUXURI)


def textTimp(pts, lungime=None):
	"""Position or length (pts, 90 kHz) as "1:02:03" or "2:03"; with movie length over an hour, and small
	positions with hours ("0:41:01" next to "1:05:00"), like on TV; "-" for an unknown value."""
	if pts is None or pts < 0:
		return "-"
	s = int(pts // 90000)
	if s >= 3600 or (lungime is not None and lungime >= 3600 * 90000):
		return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)
	return "%d:%02d" % (s // 60, s % 60)
