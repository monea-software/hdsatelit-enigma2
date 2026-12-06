# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFilmRedare.py: de ce nu se poate reda un film din fisier si ce i se spune omului.
#
# servicemp3 (lib/service/servicemp3.cpp) pune motivul in sUser+15, ca text „fel|capuri|video|detaliu”:
#   fel      lipsa       o pista nu are niciun element care sa o duca spre placa (restul filmului merge)
#            componenta  pipeline-ul s-a oprit pentru ca lipseste un element (de exemplu demultiplexorul MPEG-PS)
#            video/sunet decodorul receptorului nu primeste formatul (eroare de la dvbvideosink/dvbaudiosink)
#            negociere   imaginea sau sunetul decodat nu are drum spre placa (Theora, decodata in cadre brute)
#            format      fisierul nu se poate desface; fisier: nu se poate citi (la un flux: reteaua)
#            pornire     filmul nu a pornit si nu s-a miscat in 30 s; nimic: nicio pista de redat
#            pipeline    playbin lipseste; eroare: orice alta eroare GStreamer
#            decodor     receptorul HiSilicon nu mai are memoria decodorului pentru fisiere (maparea demonului platformei
#                        a esuat la pornire): pipeline-ul nu se face, altfel prima scriere a sinkurilor in video0 sau audio0
#                        ar opri nucleul (lib/dvb/hdspazavideo.h); trece numai la repornirea receptorului. Nu e un
#                        defect de spus omului (niciun defect intern pe televizor): receptorul isi reface singur
#                        memoria, cu pazele repornirii in standby, si filmul porneste dupa repornire
#                        (Components/HdsMemorieDriver.py, refacereFilm); pe ecran numai TXT_PORNESTE, iar cand o paza
#                        opreste repornirea, numai TXT_NU_ACUM
#   capuri   tipul GStreamer fara drum (video/x-av1, audio/x-wma, video/mpeg...), poate fi gol
#   video    1 = imaginea merge, 0 = nu, ? = nu se stie inca
#   detaliu  mesajul GStreamer, englezeste (pentru jurnal si pentru randul tehnic)
# Evenimentele: evUser+10 / +11 sunetul / imaginea refuzate de sinkuri, evUser+12 un element lipsa, evUser+16 orice
# alt motiv (textul GStreamer nu ajunge niciodata pe ecran, numai in randul tehnic).
# Aici: numele formatului pe intelesul oricui (un tip fara nume cunoscut e „un format necunoscut”, tipul GStreamer
# ramane numai in randul tehnic), verdictul (filmul se opreste sau merge fara sunet) si textele. Le folosesc playerul
# (Screens/InfoBarGenerics.py, InfoBarFilmRefuz), pagina web (HdsWebControl/filme_web.py) si probele de pe PC.
# Fisierul nu importa nimic din enigma2 la incarcare.

import re

# eServiceFactoryMP3::id: filmele si muzica din fisiere, fluxurile de pe internet
TIP_FILM = 4097
MAX_NUME = 20		# numele unui format in mesajul de pe televizor
FLUXURI = ("http://", "https://", "udp://", "rtp://", "rtsp://", "rtspt://", "mms://")
# schemele de adresa: servicemp3 le pune in „capuri” cand lipseste sursa de retea a GStreamer (de exemplu souphttpsrc
# fara libsoup pe Vu+ Solo SE 0.7.4, asistenta 743444): nu formatul imaginii lipseste, ci o componenta de retea
SCHEME = ("http", "https", "rtmp", "rtmps", "rtmpt", "rtsp", "rtspt", "mms", "mmsh", "udp", "rtp", "srt", "ftp", "hls")


def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textele se traduc la folosire."""
	return text


def _t(text):
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi pe PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _tFilm(text):
	return _t(text)


def _tCanal(text):
	"""Ca _t, cu fraza despre canal in locul celei despre film (PENTRU_CANAL), unde exista."""
	return _t(PENTRU_CANAL.get(text, text))


# tipul GStreamer -> numele aratat (prefixul cel mai lung intai); numele formatelor nu se traduc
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
# containerele fara demultiplexor in imagine: ce fisiere sunt
CONTAINERE = (
	("video/mpeg,systemstream=(boolean)true", N_("MPG și VOB")),
	("video/mpeg,systemstream=true", N_("MPG și VOB")),
	("video/x-ms-asf", N_("WMV și ASF")),
	("application/vnd.rn-realmedia", N_("RM și RMVB")),
)
# numele din etichetele fisierului (GST_TAG_VIDEO_CODEC, litere mici), pentru „negociere”, cand tipul fara drum nu se
# stie: imaginea acestor formate nu are drum spre decodorul placii (decodata in cadre brute, pe care nu le ia nimeni)...
IMAGINE_FARA_DRUM = ("theora", "av1", "vvc", "h.266", "h266", "avs3", "avs2", "prores", "dirac", "ffv", "realvideo", "jpeg", "png",
	"cinepak", "indeo", "huffyuv", "dnxhd", "snow", "avs")
# ...iar a acestora are (dvbvideosink): cand imaginea e una dintre ele, sunetul e cel fara drum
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
# lipsa memoriei decodorului (felul "decodor"): receptorul o reface singur, deci pe ecran numai textul scurt, fara defect
TXT_PORNESTE = N_("Filmul pornește imediat.")
# un canal de pe internet din lista de canale (tipul 4097 in bara principala): aceleasi verdicte, spuse despre canal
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
# DRL0412A (cererea: "sa scrie ... ca licenta e contra cost si se poate obtine doar de producatorul
# receptorului" si "sa scrie asta si in mesajul de pe receptor"): de ce, numai la un canal, lipit dupa TXT_DRM (text
# separat, ca traducerile lui TXT_DRM sa ramana bune). Verificat pe paginile Microsoft PlayReady (licensing): clientul se da
# numai sub contractul Final Product License, cu taxe, firmelor, cu certificatul Microsoft al fiecarui produs; canalele
# DVB-I protejate din registre (AnixeTV, Action 24, RTL) sunt numai PlayReady. Nu orice DRM e PlayReady: "de obicei".
# Acelasi text in pagina web Priveste (HdsWebControl/internet_web.py).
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
	"""Ce se spune: titlul (o fraza), detaliul (fraza a doua), randul tehnic (englezeste, poate lipsi) si daca filmul se
	opreste (refuza) sau merge mai departe."""
	__slots__ = ("fel", "refuza", "titlu", "detaliu", "tehnic")

	def __init__(self, fel, refuza, titlu, detaliu, tehnic=""):
		self.fel = fel
		self.refuza = refuza
		self.titlu = titlu
		self.detaliu = detaliu
		# dupa o redirectionare (canalele IPTV, Components/HdsIptvAdrese.py) mesajul GStreamer poate cuprinde adresa cu parola in ea
		self.tehnic = _ADRESA.sub("<adresa>", tehnic or "")

	def text(self):
		"""Textul ferestrei de pe televizor: fraza simpla pe primul rand, explicatia sub ea. Caseta de mesaj a skinului
		HDSatelit are loc de trei randuri (1036x148, HdsRegular;34), toate folosite de titlu si explicatie, deci randul
		tehnic nu intra aici: el ramane in jurnal si pe pagina web."""
		if self.detaliu:
			return self.titlu + "\n" + self.detaliu
		return self.titlu

	def dict(self):
		return {"fel": self.fel, "refuza": self.refuza, "titlu": self.titlu, "detaliu": self.detaliu,
			"tehnic": self.tehnic}


def desparte(motiv):
	"""„fel|capuri|video|detaliu” -> tuplul celor patru (siruri goale unde lipsesc)."""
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
	"""Fisierele fara demultiplexor in imagine („MPG și VOB”), tradus, sau „”."""
	c = _fara_spatii(capuri)
	for prefix, nume in CONTAINERE:
		if c == prefix or c.startswith(prefix + ","):
			return _t(nume)
	return ""


def _fourcc(capuri):
	"""Codul de patru litere al unei piste necunoscute (fourcc=(string)XQZW sau fourcc=(int)N, cu literele in ordinea
	din fisier), sau „”."""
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
	"""Valoarea unui camp din capurile fara spatii („mpegversion=(int)4” -> „4”, fara tip si ghilimele, litere mici), sau „”."""
	m = re.search(r"(?:^|,)" + re.escape(cheie) + r"=(?:\([^)]*\))?([^,;]*)", c)
	return m.group(1).strip('"').lower() if m else ""


# audio/mpeg cu mpegversion 2 sau 4: profilul din capuri (aacparse, qtdemux, tsdemux) -> numele aratat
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
	"""audio/mpeg si video/mpeg spun mai multe formate: numele dupa mpegversion, layer si profil (MP3, MP2, AAC, AAC Main,
	HE-AAC; MPEG-1, MPEG-2, MPEG-4), sau „” cand campurile lipsesc (ramane numele general din tabel)."""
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
	"""Numele formatului dintr-un tip GStreamer; o pista AVI necunoscuta dupa codul ei de patru litere; „” pentru un tip
	fara nume cunoscut (audio/x-unknown, un tip nou): pe ecran el devine „un format necunoscut”."""
	c = _fara_spatii(capuri)
	if not c:
		return ""
	nume = _numeMpeg(c) or _cauta(FORMATE_VIDEO, c) or _cauta(FORMATE_SUNET, c)
	if nume:
		return nume
	return _fourcc(c)


def _scurt(nume):
	# numele din etichetele fisierului pot fi lungi („MPEG-4 AAC audio, High Efficiency”): taiate, ca mesajul sa incapa
	return (nume or "").strip()[:MAX_NUME]


def _formateCunoscute(codec_video, codec_sunet):
	v = _scurt(codec_video)
	s = _scurt(codec_sunet)
	if not v and not s:
		return ""
	return _t(TXT_FORMATE) % (v or "-", s or "-")


def ajutorFormate(video=None, sunet=None):
	"""Extensiile recunoscute de lista, fara a promite decodarea oricarei piste din container."""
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
	"""„capuri” e schema unei adrese (http, https, rtmp...), nu un tip GStreamer (acelea au „/”)."""
	return _fara_spatii(capuri).lower() in SCHEME


def _are(nume, lista):
	n = (nume or "").lower()
	return bool(n) and any(x in n for x in lista)


def _imagine(nume):
	"""Explicatia pentru imaginea fara drum: cu numele formatului, sau „un format necunoscut”."""
	return _t(TXT_FORMAT_IMAGINE) % nume if nume else _t(TXT_IMAGINE_NECUNOSCUTA)


def _sunet(nume):
	return _t(TXT_FORMAT_SUNET) % nume if nume else _t(TXT_SUNET_NECUNOSCUT)


def verdict(motiv, codec_video="", codec_sunet="", flux=False, canal=False, server=True):
	"""Verdictul pentru motivul din sUser+15 (None cand nu e nimic de spus). codec_video si codec_sunet sunt etichetele
	din fisier (sTagVideoCodec, sTagAudioCodec), folosite cand tipul fara drum nu se stie; flux: filmul vine de pe
	internet (o eroare de citire e atunci reteaua, nu stick-ul); canal: un canal din lista de canale (bara principala),
	deci frazele spun 'canalul', nu 'filmul' (PENTRU_CANAL); server: the stream comes straight from its server (not
	through a relay on the receiver, whose own HTTP answer is not the server's)."""
	_t = _tCanal if canal else _tFilm
	fel, capuri, video, detaliu = desparte(motiv)
	if not fel:
		return None
	if fel == "decodor":
		# nu fisierul e de vina: memoria decodorului lipseste pana la repornirea receptorului. Niciun defect intern pe
		# ecran: playerul cere refacerea (HdsMemorieDriver.refacereFilm) si arata atunci verdictRefacere(); cand o paza o
		# opreste, ramane numai fraza scurta. Motivul tehnic ramane in randul tehnic si in jurnal.
		return Verdict(fel, True, _t(TXT_NU_ACUM), "", detaliu)
	formate = _formateCunoscute(codec_video, codec_sunet)
	container = numeContainer(capuri)
	nume = numeFormat(capuri)
	e_sunet = capuri.startswith("audio/")
	if fel in ("lipsa", "componenta") and esteSchema(capuri):
		# sursa de retea lipseste (elementul GStreamer pentru schema adresei): fluxul nu porneste deloc, oricare ar fi
		# formatul imaginii; nu se spune „format necunoscut”
		return Verdict(fel, True, _t(TXT_INCA_NU), _t(TXT_FARA_RETEA), capuri or detaliu)
	if container and fel in ("lipsa", "componenta", "video", "sunet"):
		# nu receptorul nu poate: lipseste o componenta din programul lui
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
		# care pista nu are drum, dupa numele din fisier: o imagine fara decodor pe placa (Theora, AV1), altfel sunetul
		# langa o imagine care are drum; cand nu se stie, amandoua numele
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
	"""Ce se spune cand receptorul isi reface memoria decodorului ca sa porneasca filmul (sau canalul): o fraza scurta,
	fara defect; filmul nu se opreste de mana (refuza False), receptorul se reporneste si il porneste apoi."""
	_t = _tCanal if canal else _tFilm
	return Verdict("decodor", False, _t(TXT_PORNESTE), "", tehnic)


def esteDecodor(verdict_):
	"""Verdictul spune ca lipseste memoria decodorului (felul "decodor")."""
	return verdict_ is not None and getattr(verdict_, "fel", "") == "decodor"


def verdictDinInfo(info, cale="", canal=False):
	"""Verdictul filmului care merge (info = iServiceInformation, cale = calea sau adresa filmului), sau None. canal:
	un canal din lista de canale (bara principala), cu frazele despre canal."""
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


# DRM1 (TODO 26.11 DRM1, TDN0212G 02.12.2026): un flux DASH sau HLS dintr-o lista .m3u sau dintr-un plugin (nu DVB-I) n-are
# incercarea din casa, deci unul criptat cu DRM ramanea „redarea n-a pornit” si se relua la nesfarsit. La primul refuz al unui
# asemenea flux, manifestul se citeste o data, pe un fir (ecranul nu asteapta), cu aceeasi incercare ca la DVB-I
# (HdsDvbIIncercare.incearca); numai un DRM gasit se noteaza (HdsDvbIDate.noteazaIncercari), iar verdictul urmator (reluarea)
# spune „Canal protejat (DRM)” si HdsIptvReconectare nu mai reia (HdsDvbIDate.protejatDrm gaseste adresa si cu antetele
# listei dupa # sau |). O adresa se citeste o data pe pornire; numai cand reteaua n-a raspuns deloc se poate citi din nou.
_DRM_CERUTE = set()
MOTIVE_RETEA = ("timeout", "dns", "tls", "network")


def _manifestFlux(cale):
	"""adresa unui manifest DASH (.mpd) sau HLS (.m3u8), fara antetele puse dupa # sau |; altfel None"""
	c = (cale or "").split("#", 1)[0].split("|", 1)[0].strip()
	if not c.lower().startswith(("http://", "https://")):
		return None
	return c if c.split("?", 1)[0].lower().endswith((".mpd", ".m3u8")) else None


def _probaDrm(url):
	"""pe firul probei: manifestul citit o data; se scrie numai rezultatul DRM (restul nu atinge incercarile DVB-I)"""
	try:
		from Components import HdsDvbIIncercare as I
		from Components import HdsDvbIDate as D
		stare, cod, diagnostic = I.incearcaDetaliat(url)
		if stare == I.NU_RASPUNDE and diagnostic.get("motiv") in MOTIVE_RETEA:
			# fara retea (nu un manifest stricat): adresa se poate citi din nou la refuzul urmator
			_DRM_CERUTE.discard(url)
		if stare == I.DRM:
			D.noteazaIncercari({url: (stare, cod)})
			print("[HdsFilmRedare] DRM: manifestul fluxului cere DRM (HTTP %d); verdictul urmator il spune" % cod)
		return stare
	except Exception as e:
		_DRM_CERUTE.discard(url)
		print("[HdsFilmRedare] proba DRM: %s" % type(e).__name__)
		return None


def _cereProbaDrm(url):
	"""porneste proba DRM pe un fir, o singura data pentru o adresa; True cand a pornit-o"""
	if url in _DRM_CERUTE:
		return False
	_DRM_CERUTE.add(url)
	try:
		import threading
		fir = threading.Thread(target=_probaDrm, args=(url,), name="HdsFilmRedareDrm")
		fir.daemon = True
		fir.start()
		return True
	except Exception as e:
		_DRM_CERUTE.discard(url)
		print("[HdsFilmRedare] proba DRM nepornita: %s" % type(e).__name__)
		return False


def verdictDrm(tehnic="", canal=True):
	"""DRM1: the stream is encrypted with DRM (found by the home check, or by the manifest check of HdsFilmRedare for
	DASH/HLS from other lists): "Canal protejat (DRM)" instead of the generic refusal, "Film protejat (DRM)" for a film
	(canal=False, TDN0212G); felul "drm" is not transient, so Components/HdsIptvReconectare does not retry."""
	if not canal:
		return Verdict("drm", True, _t(TXT_DRM_FILM_TITLU), _t(TXT_DRM_FILM), tehnic)
	# DRL0412A: la canal si de ce (licenta PlayReady); fereastra de mesaj creste pana la 9 randuri, apoi trece pe pagini
	return Verdict("drm", True, _t(TXT_DRM_TITLU), _t(TXT_DRM) + " " + _t(TXT_DRM_LICENTA), tehnic)


def _protejatDrm(cale):
	try:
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
	"""Calea releului pentru filmele serverelor media de acasa; nu un fisier de pe disc (/media/hdd/...)."""
	cale = cale or ""
	return cale.startswith("http://127.0.0.1") and "/media/" in cale


def verdictServer(v, cale):
	"""Un film de pe Emby/Jellyfin (releul, http://127.0.0.1:<port>/media/<sursa>/<cheie>) care nu merge pe placa, cand serverul
	n-a avut voie sa-l transforme pentru utilizator (ErrorCode NotAllowed): fereastra spune ce bifa se pune pe server, in locul
	refuzului obisnuit (EMT, TODO 15.11 07:06). Altfel verdictul ramane. Pe televizor (InfoBarFilmRefuz) si in pagina web
	(filme_web) prin acelasi verdictDinInfo."""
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
	"""Un serviciu redat de servicemp3 (fisier sau flux)."""
	try:
		return ref is not None and ref.type == TIP_FILM
	except Exception:
		return False


def esteFlux(cale):
	return (cale or "").lower().startswith(FLUXURI)


def textTimp(pts, lungime=None):
	"""Pozitia sau lungimea (pts, 90 kHz) ca „1:02:03” sau „2:03”; cu lungimea filmului de peste o ora, si pozitiile
	mici cu ore („0:41:01” langa „1:05:00”), ca pe televizor; „-” pentru o valoare necunoscuta."""
	if pts is None or pts < 0:
		return "-"
	s = int(pts // 90000)
	if s >= 3600 or (lungime is not None and lungime >= 3600 * 90000):
		return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)
	return "%d:%02d" % (s // 60, s % 60)
