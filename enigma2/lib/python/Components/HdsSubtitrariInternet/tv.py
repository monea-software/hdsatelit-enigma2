# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# tv.py: subtitles from the internet on a live TV channel and on a .ts recording (DVB service,
# lib/service/servicedvb.cpp), for movies shown without subtitles.
#
# THE PATH (SUB key > "Search for subtitles on the internet", or web page /download-subtitles):
# 1. current movie from EIT (channel: current program; recording: program from .eit), identified in Wikidata without
#    a key (identificare.py): IMDb ID, original title, year; user chooses when unsure or enters the title;
# 2. search image sources by ID (lucru.py, surse/*), plus files already on the receiver (downloaded previously for the
#    same movie, or next to the recording): a movie replay no longer triggers a download;
# 3. saving: next to the recording; on channel in FOLDERS (disk, otherwise /tmp), with IMDb ID in the name;
# 4. loading into service (incarca): subtitles read with Components/HdsSubtitrariFilm.py (formats, encoding), passed
#    to the service as file 100 (setExternalSubtitles / Cues) and started; automatic speed from subtitle fps (from
#    source, otherwise 23.976) and channel fps (25 or 50: x 23.976 / 25); start position: on channel start time from
#    EPG, on recording program start relative to recording start;
# 5. adjustment ("Subtitle matching" bar in ecrane.py and web page): next / previous line (chosen line starts now), +/- 0,5
#    s, "Commercial" (subtitle clock stays as long as the break lasts and runs from the same place), "Movie starts now",
#    speed. The clock
# is the service's (decoder PTS on channel, position on recording), so timeshift and recording playback work automatically.
# A channel change loses the subtitle from the service (the new service does not have it); it is remembered on the channel
# (memory below, only in RAM) and, upon returning to the same channel in the same broadcast (or on the same recording),
# it returns automatically, with the previous speed and matching (resumes, called by
# Components/HdsPisteLimbi.aplicaSubtitrare to the new service). The file remains on the receiver and appears first at the next
# search for that same movie.
#
# THREADS: identification, searching, listing folders and reading files run on threads; the service is only accessed on the
# enigma2 thread (eTimer). The upper part (up to "link with enigma2") does not require enigma: it is tested on PC.

import os
import re
import threading
import time
import unicodedata

from . import film as FILM
from . import identificare as ID


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


def _t(text):
	if not text:
		return text or u""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


INDEX = 100                 # subtitle number in the service list (only one per service)
PAS_MS = 500                # "+/- 0,5 s"
FPS_IMPLICIT = 23.976       # fps of a subtitle without source fps (WEB and Blu-ray copies)
# (folder, mount point that must exist or None), as salvare.DOSARE_REZERVA
DOSARE = (("/media/hdd/subtitrari", "/media/hdd"), ("/tmp/hds-subtitrari", None))
MAX_LOCALE = 20
# speeds: fps of the copy the subtitle was made for; "auto" = from source, otherwise 23.976
VITEZE = ("auto", "23.976", "24", "1")
EXTENSII_SUB = (".srt", ".sub", ".ass", ".ssa", ".vtt", ".smi", ".sami", ".txt", ".mpl")


def familieCanal(fps_canal):
	"""Frames per second for a movie on channel: 25 (25 and 50 channels), 23.976 on 29.97 / 59.94 channels (there
	the movie stays at its speed, via 3:2), otherwise channel fps; no fps (-1, radio, emulator): 25."""
	try:
		f = float(fps_canal)
	except (TypeError, ValueError):
		return 25.0
	if f > 1000:
		f /= 1000.0
	if f <= 0:
		return 25.0
	for baza, rezultat, toleranta in ((24.0, 24.0, 0.01), (23.976, 23.976, 0.05), (25.0, 25.0, 0.3), (50.0, 25.0, 0.3),
			(29.97, 23.976, 0.3), (59.94, 23.976, 0.3), (30.0, 23.976, 0.3), (60.0, 23.976, 0.3)):
		if abs(f - baza) < toleranta:
			return rezultat
	return 25.0


def fpsSubtitrare(cod, fps_sursa):
	"""fps of the subtitle copy after user choice (SPEEDS) and what the source provided; None for "1" (no change)."""
	if cod == "1":
		return None
	if cod in ("23.976", "24"):
		return float(cod)
	try:
		f = float(fps_sursa)
		if 10.0 <= f <= 120.0:
			return f
	except (TypeError, ValueError):
		pass
	return FPS_IMPLICIT


def factorViteza(cod, fps_sursa, fps_canal):
	"""Speed factor for service (setSubtitleSpeed): file times x factor. 23.976 on a 25 channel ->
	0.95904; same speed -> 1; a 29.97 / 30 subtitle (US series) remains at 1."""
	s = fpsSubtitrare(cod, fps_sursa)
	if s is None or not (23.0 <= s <= 25.5):
		return 1.0
	f = s / familieCanal(fps_canal)
	return f if 0.5 <= f <= 2.0 else 1.0


def textViteza(cod, fps_sursa, fps_canal):
	"""from 23.976 to 25 fps / No change (for screens and web; arrows are not in the skin font)."""
	s = fpsSubtitrare(cod, fps_sursa)
	c = familieCanal(fps_canal)
	f = factorViteza(cod, fps_sursa, fps_canal)
	if s is None or abs(f - 1.0) < 0.0005:
		return _t("Fără schimbare")
	return _t("de la %s la %s cadre/s") % (_numar(s), _numar(c))


def _numar(f):
	t = (u"%.3f" % f).rstrip(u"0").rstrip(u".")
	return t.replace(u".", u",")


def textPozitie(ms):
	"""Position in movie: 1:23:45 / 12:05 / -0:30 (before start)."""
	try:
		ms = int(ms)
	except (TypeError, ValueError):
		return u""
	semn = u"-" if ms < 0 else u""
	s = abs(ms) // 1000
	if s >= 3600:
		return u"%s%d:%02d:%02d" % (semn, s // 3600, s // 60 % 60, s % 60)
	return u"%s%d:%02d" % (semn, s // 60, s % 60)


def intarziereInitiala(fel, ceas_ms, acum_s, inceput_s, durata_s, creata_s=0):
	"""Start delay (service clock at movie start). channel:
	movie started at EPG time, so current clock minus time elapsed since then (outside program: starts
	now); recording: program start relative to recording start (clock = position in file)."""
	if fel == "inregistrare":
		if inceput_s and creata_s and abs(inceput_s - creata_s) <= 3 * 3600:
			return int(max(0, inceput_s - creata_s) * 1000)
		return 0
	if inceput_s and acum_s >= inceput_s - 600 and (not durata_s or acum_s <= inceput_s + durata_s + 1800):
		return int(ceas_ms - (acum_s - inceput_s) * 1000)
	return int(ceas_ms)


def slug(text):
	"""A filename from title: letters without diacritics, digits, and hyphens."""
	t = unicodedata.normalize("NFKD", u"%s" % (text or u""))
	t = u"".join(c for c in t if not unicodedata.combining(c))
	t = re.sub(r"[^A-Za-z0-9]+", u"-", t).strip(u"-")
	return t[:60] or u"film"


def bazaNume(film):
	"""Name (without extension) of the subtitle saved for a movie on channel: tt0133093-The-Matrix-1999."""
	parti = []
	if film.get("imdb"):
		parti.append(film["imdb"])
	parti.append(slug(film.get("titlu") or u""))
	if film.get("an"):
		parti.append(u"%s" % film["an"])
	return u"-".join(parti)


def dosarCanal(este_montat=None):
	"""Subtitle folder on channels: /media/hdd/subtitrari if disk is mounted, otherwise /tmp/hds-subtitrari."""
	if este_montat is None:
		from .salvare import montat as este_montat
	for dosar, montare in DOSARE:
		if montare and not este_montat(montare):
			continue
		return dosar
	return DOSARE[-1][0]


def fisiereLocale(film, dosare=None, listeaza=os.listdir):
	"""Subtitles already on receiver for the movie on channel: in FOLDERS, those starting with IMDb ID (or name
	made from title, without ID). -> [{"path", "name"}], newest first (by name)."""
	rez = []
	cheie = film.get("imdb") or u""
	baza = bazaNume(dict(film, imdb=u"")) if not cheie else u""
	for dosar in (dosare or [d for d, m in DOSARE]):
		try:
			nume = listeaza(dosar)
		except (OSError, IOError):
			continue
		for n in sorted(nume, reverse=True):
			if os.path.splitext(n)[1].lower() not in EXTENSII_SUB:
				continue
			if (cheie and n.startswith(cheie + u"-")) or (baza and n.startswith(baza)):
				rez.append({"cale": os.path.join(dosar, n), "nume": n})
				if len(rez) >= MAX_LOCALE:
					return rez
	return rez


class FilmTv(object):
	"""Movie from current DVB service: program from EIT, identification, subtitle applied, chosen speed."""

	def __init__(self, ref, ptr, fel, cale, eveniment):
		self.ref = ref
		self.ptr = ptr
		self.fel = fel                # "channel" or "recording"
		self.cale = cale              # recording path ("" on channel)
		self.eveniment = eveniment    # {"titlu", "scurt", "extins", "inceput", "durata", "creata", "canal"}
		self.info = ID.dinEveniment(eveniment.get("titlu"), eveniment.get("scurt"), eveniment.get("extins"),
			eveniment.get("inceput"), eveniment.get("durata"))
		self.info["sezon"] = eveniment.get("sezon")     # only for IPTV movies (S01E02 from service name)
		self.info["episod"] = eveniment.get("episod")
		self.lacat = threading.Lock()
		self.identificare = {"stare": "nepornita", "candidati": [], "mesaj": u""}
		self.ales = None              # chosen candidate (dict from identification) or None
		self.text_om = None           # title entered by user
		self.locale = []              # files already on receiver
		self.subtitrare = None        # {"path", "name", "fps", "language", "subtitles"} applied to service
		self.viteza = "auto"
		self.mesaj = u""
		self.lucreaza = False

	def pentruCautare(self):
		rez = self._pentruCautare()
		if self.info.get("sezon") is not None:        # only for series episodes (IPTV movies)
			rez.update({"sezon": self.info.get("sezon"), "episod": self.info.get("episod"), "serial": True})
		return rez

	def _pentruCautare(self):
		"""Movie for lucru.cauta: {"title", "year", "imdb", "tmdb"}."""
		with self.lacat:
			a = self.ales
			text = self.text_om
		if a is not None:
			return {"titlu": a.get("original") or a.get("titlu") or self.info.get("titlu"), "an": a.get("an") or self.info.get("an"),
				"imdb": a.get("imdb") or u"", "tmdb": a.get("tmdb") or u""}
		return {"titlu": text or self.info.get("original") or self.info.get("titlu"), "an": self.info.get("an"),
			"imdb": u"", "tmdb": u""}

	def caleSalvare(self, este_montat=None):
		"""Where to save: next to recording (its path), on channel a name in the subtitle folder."""
		if self.fel == "inregistrare" and self.cale:
			return self.cale
		# receiver paths (Linux), and in PC tests
		return dosarCanal(este_montat).rstrip(u"/") + u"/" + bazaNume(self.pentruCautare()) + u".ts"

	def stareIdentificare(self):
		with self.lacat:
			d = dict(self.identificare)
			d["candidati"] = [dict(c) for c in self.identificare.get("candidati") or []]
			d["ales"] = dict(self.ales) if self.ales else None
			d["text_om"] = self.text_om
			d["lucreaza"] = self.lucreaza
		return d


def identificaPeFir(f, limbi=None, wd=None, gata=None):
	"""Starts movie identification f on a thread; at the end, sure = chosen automatically. Local files are also searched here."""
	with f.lacat:
		if f.lucreaza:
			return False
		f.lucreaza = True
		f.identificare = {"stare": "cauta", "candidati": [], "mesaj": _t("Se caută filmul în Wikidata...")}
		info = dict(f.info)
		if f.text_om:
			info.update({"titlu": f.text_om, "original": u""})

	def lucru():
		try:
			if info.get("sezon") is not None and info.get("titlu"):
				# series episode (S01E02 from name): search for series in Wikidata (series ID), not a movie
				rez = ID.identificaSerial(info, limbi, wd)
			elif not info.get("titlu") and not info.get("original"):
				rez = {"stare": "niciunul", "candidati": [], "mesaj": _t("Emisiunea de acum nu are titlu în ghid. Scrie titlul.")}
			else:
				rez = ID.identifica(info, limbi, wd)
		except Exception as e:      # nothing escapes a thread
			rez = {"stare": "eroare", "candidati": [], "mesaj": _t("Identificarea nu a mers: %s") % e.__class__.__name__}
		with f.lacat:
			f.identificare = rez
			f.ales = rez["candidati"][0] if rez["stare"] == "sigur" else None
			f.lucreaza = False
		listeazaLocale(f)
		if gata is not None:
			gata(f)
	fir = threading.Thread(target=lucru, name="HdsSubtitrariTv")
	fir.daemon = True
	fir.start()
	return True


def listeazaLocale(f):
	"""On thread: files on receiver for the chosen movie (next to recording, or in FOLDERS by ID / title)."""
	try:
		if f.fel == "inregistrare" and f.cale:
			from Components import HdsSubtitrariFilm as SF
			gasite = [{"cale": g["cale"], "nume": g["nume"]} for g in SF.gasesteFisiere(f.cale)
				if g.get("ext") in EXTENSII_SUB][:MAX_LOCALE]
		else:
			gasite = fisiereLocale(f.pentruCautare())
	except Exception as e:
		print("[HdsSubtitrariTv] fisierele de pe receptor: %s" % e.__class__.__name__)
		gasite = []
	with f.lacat:
		f.locale = gasite


def alegeCandidat(f, i):
	with f.lacat:
		c = f.identificare.get("candidati") or []
		if not (0 <= i < len(c)):
			return False
		f.ales = dict(c[i])
	listeazaLocale(f)
	return True


def scrieTitlu(f, text, limbi=None, wd=None, gata=None):
	"""Title entered by user: identification again with it (year from EIT remains)."""
	text = (text or u"").strip()[:120]
	if not text:
		return False
	with f.lacat:
		f.text_om = text
		f.ales = None
	return identificaPeFir(f, limbi, wd, gata)


# ------------------------------------------------------------------ Channel memory (returning to channel)
# What is needed for the subtitle to return to a new service (whose clock starts from 0) is kept in the service
# reference, in RAM only: file, source fps, chosen speed, show, movie length by lines and match. Match is noted
# at start and after every adjustment (Navigation announces nothing before stopping the service): on channel,
# real time elapsed from movie (clock minus delay) at a clock time; upon return, the movie has progressed by
# the elapsed time, except for 'Commercial' pause (then subtitle clock stops and returns paused). On a
# recording, the clock is the file position, so the noted delay remains valid.

MAX_MEMORIE = 8             # how many services are remembered; the oldest noted one is removed
_MEMORIE = {}


def lungimeReplici(replici):
	"""End of last subtitle (ms, in file time): movie duration after subtitle; 0 if no subtitles."""
	try:
		return max(int(r[1]) for r in replici) if replici else 0
	except (TypeError, ValueError, IndexError):
		return 0


def noteaza(memorie, cheie, date, ceas_ms, intarziere_ms, factor, pauza, acum):
	"""Remember the subtitle of service `cheie` (reference as text). data: {"type", "path", "fps", "speed", "start",
	"duration", "lungime_ms", "chosen", "text_om"}; a show unknown now (guide not yet read after return) does not
	delete the one noted before. -> entry, or None without clock."""
	if not cheie or ceas_ms is None or int(ceas_ms) < 0:
		return None
	intrare = dict(date)
	vechi = memorie.get(cheie)
	if vechi is not None and not intrare.get("inceput") and vechi.get("cale") == intrare.get("cale"):
		intrare["inceput"], intrare["durata"] = vechi.get("inceput") or 0, vechi.get("durata") or 0
	intrare.update({"pozitie_ms": int(ceas_ms) - int(intarziere_ms), "intarziere_ms": int(intarziere_ms),
		"factor": float(factor or 1.0), "pauza": bool(pauza), "timp": float(acum)})
	memorie[cheie] = intrare
	while len(memorie) > MAX_MEMORIE:
		del memorie[min(memorie, key=lambda k: memorie[k]["timp"])]
	return intrare


def trecutMs(intrare, acum):
	"""Real time elapsed in movie now (ms, on service clock), after noted sync."""
	trecut = int(intrare["pozitie_ms"])
	if not intrare.get("pauza"):
		trecut += int((acum - intrare["timp"]) * 1000)
	return trecut


def deRefacut(memorie, cheie, inceput_acum, acum):
	"""Entry to restore on service `cheie`, or None (and the entry looks when it no longer depends on what is
	running). On a recording: always. On a channel: same show by guide (its start, when both know it); without guide
	on one side, as long as the movie has not ended by subtitle (end of last line, at chosen speed)."""
	intrare = memorie.get(cheie)
	if intrare is None:
		return None
	if intrare.get("fel") == "inregistrare":
		return intrare
	inceput = intrare.get("inceput") or 0
	if inceput and inceput_acum:
		bun = int(inceput_acum) == int(inceput)
	else:
		lungime = intrare.get("lungime_ms") or 0
		bun = bool(lungime) and trecutMs(intrare, acum) <= lungime * (intrare.get("factor") or 1.0)
	if not bun:
		memorie.pop(cheie, None)
		return None
	return intrare


def intarziereRefacuta(intrare, ceas_ms, acum):
	"""Delay on new service: on channel current clock minus real time elapsed in movie; on recording the noted
	one (clock is position in file)."""
	if intrare.get("fel") == "inregistrare":
		return int(intrare["intarziere_ms"])
	return int(ceas_ms) - trecutMs(intrare, acum)


def uita(cheie=None, memorie=None):
	"""Forget the remembered subtitle of service `cheie` (of all, with None key)."""
	memorie = _MEMORIE if memorie is None else memorie
	if cheie is None:
		memorie.clear()
	else:
		memorie.pop(cheie, None)


# ================================================================== connection with enigma2 (late imports)

_FILM = [None]
_CEAS = [None]
_COADA = []
_REIA = [None]              # service (getPtrString) for which restoration has already been decided
MESAJ_REVENIRE_S = 5
TXT_REVENITA = N_("Subtitrarea de pe internet a revenit, potrivită ca înainte.")
TXT_REVENITA_OPRITA = N_("Subtitrarea de pe internet a revenit, cu ceasul oprit (Reclamă). Pornește-l când reîncepe filmul.")


def _nav():
	try:
		import NavigationInstance
		return NavigationInstance.instance
	except Exception:
		return None


def _ptr(service):
	try:
		return service.getPtrString()
	except Exception:
		return u"%s" % id(service)


def _serviciu():
	nav = _nav()
	if nav is None:
		return None, None
	try:
		return nav.getCurrentService(), nav.getCurrentlyPlayingServiceReference()
	except Exception:
		return None, None


def felServiciu(service, ref):
	"""("channel" | "recording", recording path) for a DVB service with image, otherwise (None, "")."""
	if service is None or ref is None:
		return None, u""
	try:
		cale = ref.getPath() or u""
	except Exception:
		cale = u""
	try:
		from Components import HdsSubtitrariFilm as SF
		if SF.esteFilm(cale):
			return None, u""
	except ImportError:
		pass
	try:
		from enigma import iServiceInformation
		info = service.info()
		if info is not None and info.getInfo(iServiceInformation.sVideoPID) == -1:
			return None, u""       # radio: no movie
	except Exception:
		pass
	if not cale or cale.startswith("http"):
		return "canal", u""
	if cale.startswith("/") and cale.lower().endswith(".ts"):
		return "inregistrare", cale
	return None, u""


def peServiciuDvb():
	"""A TV channel with image or a .ts recording is currently running (SUB key then shows internet search)."""
	service, ref = _serviciu()
	return felServiciu(service, ref)[0] is not None


# ------------------------------------------------------------------ IPTV movies (http stream without
# guide) A movie from the IPTV list (Stalker, Xtream) is an http stream: the service counts it as a "channel", but it has no guide,
# so the title was missing and the user was asked every time. The service name (movie name from IPTV list) becomes the title,
# cleaned like a filename (movie.info: title, year, S01E02), but only when the stream looks like a VOD movie and not a live
# channel. Movie signs (at least one; "/live/" in path excludes it): path has /movie/, /movies/, /series/ or /vod/ (Xtream),
# name has year in parentheses or S01E02 / 1x02, or service reports duration (>= 5 minutes: a VOD has length, a live channel
# usually does not). Without a sign, the request "write title" remains.

DURATA_MIN_VOD_S = 300
_CALE_VOD = ("/movie/", "/movies/", "/series/", "/vod/")
_PREFIX_NUME = re.compile(r"(?i)^\s*(?:\|[A-Za-z0-9+]{1,6}\|\s*|\[[^\]]{1,10}\]\s*|\([^)]{1,6}\)\s*|"
	r"(?:RO|EN|US|UK|DE|FR|IT|ES|HU|PL|TR|NL|PT|RU|GR|BG|AR|SE|NO|DK|FI|CZ|SK|RS|HR|AL|IN|MULTI|4K|UHD|FHD|HD|SD|VOD|"
	r"MOVIE|MOVIES|FILM|FILME|SERIES|SERIAL|SERIALE|NETFLIX|HBO|AMAZON|DISNEY\+?)\s*[:|\-\u2013]+\s+|"
	r"(?:RO|EN|US|UK|DE|FR|IT|ES|HU|PL|TR|NL|PT|RU|GR|BG|AR|MULTI|4K|UHD|FHD|VOD)\s*[:|]\s*)")
_AN_SAU_EPISOD = re.compile(r"\((19[2-9]\d|20[0-4]\d)\)|(?i:\bS\d{1,2}[ ._-]?E\d{1,3}\b)|\b\d{1,2}x\d{2,3}\b")


def curataNumeIptv(nume):
	"""Name from IPTV list without country and quality prefixes ("RO: ", "|RO| ", "[4K] ", "VOD - ")."""
	t = u"%s" % (nume or u"")
	for _ in range(6):
		nou = _PREFIX_NUME.sub(u"", t, count=1)
		if nou == t:
			break
		t = nou
	return t.strip()


def semnFilmIptv(nume, cale, lungime_s=0):
	"""Sign indicating http stream is a VOD movie, not a live channel: "path", "name", "duration" or None."""
	c = (cale or u"").lower()
	if "/live/" in c:
		return None
	if any(s in c for s in _CALE_VOD):
		return "cale"
	if _AN_SAU_EPISOD.search(u"%s" % (nume or u"")):
		return "nume"
	try:
		if lungime_s and float(lungime_s) >= DURATA_MIN_VOD_S:
			return "durata"
	except (TypeError, ValueError):
		pass
	return None


def titluIptv(nume, cale, lungime_s=0):
	"""For an http stream without guide: {"title", "year", "season", "episode", "sign"} from service name, or None when stream
	does not look like a movie or no title remains after cleaning."""
	if not (cale or u"").lower().startswith("http"):
		return None
	semn = semnFilmIptv(nume, cale, lungime_s)
	if semn is None:
		return None
	curat = curataNumeIptv(nume).replace(u"/", u" ")
	if not curat:
		return None
	i = FILM.informatii(curat + u".iptv")        # ".iptv": name does not lose a part after a dot in the title
	titlu = (i.get("titlu") or u"").strip()
	if not titlu or not re.search(r"\w", titlu):
		return None
	return {"titlu": titlu, "an": i.get("an") or u"", "sezon": i.get("sezon"), "episod": i.get("episod"), "semn": semn}


def _lungimeS(service):
	try:
		r = service.seek().getLength()
		if r and r[0] == 0 and r[1] > 0:
			return int(r[1] // 90000)
	except Exception:
		pass
	return 0

def _eveniment(service, ref, fel, cale):
	ev = None
	creata = 0
	canal = u""
	try:
		if fel == "inregistrare":
			from enigma import eServiceCenter, iServiceInformation
			info = eServiceCenter.getInstance().info(ref)
			ev = info and info.getEvent(ref)
			creata = info.getInfo(ref, iServiceInformation.sTimeCreate) if info else 0
			canal = (info.getName(ref) if info else u"") or u""
		else:
			info = service.info()
			ev = info and info.getEvent(0)
			canal = (info.getName() if info else u"") or u""
	except Exception as e:
		print("[HdsSubtitrariTv] emisiunea: %s" % e.__class__.__name__)
	d = {"titlu": u"", "scurt": u"", "extins": u"", "inceput": 0, "durata": 0, "creata": creata or 0, "canal": canal}
	if ev is not None:
		try:
			d.update({"titlu": ev.getEventName() or u"", "scurt": ev.getShortDescription() or u"",
				"extins": ev.getExtendedDescription() or u"", "inceput": ev.getBeginTime() or 0, "durata": ev.getDuration() or 0})
		except Exception:
			pass
	if not d["titlu"] and fel == "inregistrare":
		d["titlu"] = d["canal"] or os.path.splitext(os.path.basename(cale))[0]
	elif not d["titlu"] and fel == "canal":
		# IPTV movie (http stream without guide): title comes from service name; guide has priority, and a live channel without
		# movie sign remains without title (user enters it)
		try:
			cale_http = ref.getPath() or u""
		except Exception:
			cale_http = u""
		t = titluIptv(d["canal"], cale_http, _lungimeS(service))
		if t:
			d.update({"titlu": u"%s (%s)" % (t["titlu"], t["an"]) if t["an"] else t["titlu"], "sezon": t["sezon"],
				"episod": t["episod"], "iptv": t["semn"]})
	return d


def filmulDeAcum(session=None, creeaza=True):
	"""FilmTv for current DVB service (channel with image or .ts recording), or None. Same object while same
	service and same program run (on channel, a new program = different movie)."""
	service, ref = _serviciu()
	fel, cale = felServiciu(service, ref)
	if fel is None:
		return None
	try:
		text_ref = ref.toString()
	except Exception:
		text_ref = u""
	ptr = _ptr(service)
	f = _FILM[0]
	if f is not None and f.ref == text_ref and f.ptr == ptr:
		if fel == "canal" and f.subtitrare is None and not f.lucreaza:
			ev = _eveniment(service, ref, fel, cale)
			if ev.get("inceput") and ev.get("inceput") != f.eveniment.get("inceput"):
				f = None
		if f is not None:
			return f
	if not creeaza:
		return None
	f = FilmTv(text_ref, ptr, fel, cale, _eveniment(service, ref, fel, cale))
	_FILM[0] = f
	return f


def _sub(f=None):
	"""iSubtitleOutput of current service, only if it is the service of movie f."""
	service, ref = _serviciu()
	if service is None or (f is not None and _ptr(service) != f.ptr):
		return None
	try:
		return service.subtitle()
	except Exception:
		return None


def _fpsCanal():
	service, ref = _serviciu()
	try:
		from enigma import iServiceInformation
		info = service and service.info()
		return info.getInfo(iServiceInformation.sFrameRate) if info else -1
	except Exception:
		return -1


def _infobar(session=None):
	try:
		from Components import HdsPisteLimbi as L
		return L, L.infobarActiv(session)
	except Exception:
		return None, None


def tuplu(sub):
	"""Tuple of our subtitle from service list, or None."""
	try:
		for t in sub.getSubtitleList() or []:
			if len(t) > 1 and int(t[0]) == 2 and int(t[1]) == INDEX:
				return tuple(t)
	except Exception:
		pass
	return None


def activ(session=None, f=None):
	"""Internet subtitle is currently running on DVB service (started in subtitle window)."""
	f = f or filmulDeAcum(session, creeaza=False)
	if f is None or f.subtitrare is None:
		return False
	sub = _sub(f)
	if sub is None:
		return False
	L, ib = _infobar(session)
	if L is None:
		return False
	pornita = L.subtitrare_pornita(ib)
	return bool(pornita) and len(pornita) > 1 and int(pornita[0]) == 2 and int(pornita[1]) == INDEX


def _porneste(functie, ms=50):
	from enigma import eTimer
	if _CEAS[0] is None:
		_CEAS[0] = eTimer()
		_CEAS[0].callback.append(_bate)
	_COADA.append(functie)
	_CEAS[0].start(ms, True)


def _bate():
	while _COADA:
		functie = _COADA.pop(0)
		try:
			functie()
		except Exception as e:
			print("[HdsSubtitrariTv] %s" % e)


def citesteFisier(cale):
	"""On thread: subtitle file -> (searched entry, subtitles for service) or (None, message)."""
	from Components import HdsSubtitrariFilm as SF
	date = SF.citesteOcteti(cale)
	if not date:
		return None, _t("Fișierul de subtitrare nu se poate citi.")
	n = os.path.basename(cale)
	intrare = {"cale": cale, "nume": n, "ext": os.path.splitext(n)[1].lower(), "rest": os.path.splitext(n)[0],
		"marime": len(date)}
	intrari = SF.cercetaFisier(intrare, date[:SF.OCTETI_PROBA], SF.CODARE_AUTO, SF._setari()[0])
	intrari = [e for e in intrari if e.get("tip") in SF.TIPURI_TEXT]
	if not intrari:
		return None, _t("Fișierul acesta nu este o subtitrare text.")
	e = intrari[0]
	implicita, virgula = SF._setari()[0], SF._setari()[1]
	fps = SF.fpsAles(None, e.get("fps_fisier"), 25.0) if e.get("tip") == SF.TIP_MICRODVD else None
	replici, folosita, rea = SF.citesteIntreg(e, date, SF.CODARE_AUTO, implicita, virgula, fps)
	if not replici:
		return None, _t("Fișierul nu are nicio replică.")
	e["replici"] = len(replici)
	return e, replici


def incarca(session, cale, fps=None, gata=None, refacere=None):
	"""On wire enigma2: subtitle `cale` enters the current DVB service (read on a wire, put on wire enigma2) and starts,
	with automatic speed and start position. -> (True, message) when reading started, (False, message) otherwise.
	`ready(success, message)` on wire enigma2, after placement. `refacere`: entry from memory (resume), with speed, match
	and pause from before instead of start ones."""
	f = filmulDeAcum(session)
	if f is None:
		return False, _t("Acum nu merge un canal TV sau o înregistrare.")
	# until application there is no "applied" subtitle (search screen waits for new one, not old one)
	f.subtitrare = None
	f.mesaj = _t("Se încarcă subtitrarea...")

	def lucru():
		try:
			e, replici = citesteFisier(cale)
		except Exception as ex:
			e, replici = None, _t("Fișierul nu s-a putut citi: %s") % ex.__class__.__name__
		_porneste(lambda: _pune(session, f, cale, fps, e, replici, gata, refacere))
	fir = threading.Thread(target=lucru, name="HdsSubtitrariTv")
	fir.daemon = True
	fir.start()
	return True, _t("Se încarcă subtitrarea...")


def _pune(session, f, cale, fps, e, replici, gata=None, refacere=None):
	"""On wire enigma2: the read file enters the service and starts (with `refacere`: as before channel
	change)."""
	def gata_(reusit, mesaj):
		f.mesaj = mesaj
		print("[HdsSubtitrariTv] %s" % mesaj)
		if gata is not None:
			gata(reusit, mesaj)
	if e is None:
		return gata_(False, replici)
	sub = _sub(f)
	if sub is None:
		return gata_(False, _t("Canalul s-a schimbat; subtitrarea nu s-a pus."))
	from Components import HdsSubtitrariFilm as SF
	flags = (SF.FLAG_FORCED if e.get("forced") else 0) | (SF.FLAG_SURZI if e.get("surzi") else 0)
	if sub.setExternalSubtitles([(e["nume"], e.get("limba") or u"und", e["tip"], flags)]) < 0 or \
			sub.setExternalSubtitleCues(0, replici) < 0:
		return gata_(False, _t("Serviciul nu primește subtitrarea."))
	fps_canal = _fpsCanal()
	if refacere is not None and refacere.get("viteza") in VITEZE:
		f.viteza = refacere["viteza"]
	sub.setSubtitleSpeed(factorViteza(f.viteza, fps, fps_canal))
	ceas = sub.getSubtitleClock()
	ev = f.eveniment
	if refacere is not None:
		sub.setSubtitleDelay(intarziereRefacuta(refacere, ceas, time.time()))
	else:
		sub.setSubtitleDelay(intarziereInitiala(f.fel, ceas, time.time(), ev.get("inceput"), ev.get("durata"), ev.get("creata")))
	t = tuplu(sub)
	L, ib = _infobar(session)
	if L is not None and ib is not None:
		pornita = L.subtitrare_pornita(ib)
		if pornita and len(pornita) > 1 and int(pornita[0]) == 2 and int(pornita[1]) == INDEX:
			# second subtitle on same channel: has same tuple (2, 100, ...), so without stopping the choice would not start
			# it again, and service left the old one (different name) and shows nothing
			L.alege_subtitrare(ib, None, manual=False)
	if t is None or L is None or ib is None or not L.alege_subtitrare(ib, t, manual=False):
		return gata_(False, _t("Subtitrarea nu s-a putut porni."))
	f.subtitrare = {"cale": cale, "nume": e["nume"], "fps": fps, "limba": e.get("limba") or u"und",
		"replici": e.get("replici") or len(replici), "lungime_ms": lungimeReplici(replici)}
	if refacere is not None:
		oprita = bool(refacere.get("pauza")) and sub.setSubtitleClockPaused(1) == 0
		_noteazaAcum(f, sub)
		return gata_(True, _t(TXT_REVENITA_OPRITA) if oprita else _t(TXT_REVENITA))
	_noteazaAcum(f, sub)
	return gata_(True, _t("Subtitrarea a pornit (%d replici). Potrivește-o cu replica următoare sau dinainte.") %
		f.subtitrare["replici"])


def _noteazaAcum(f, sub):
	"""Current sync of movie f subtitle, remembered on service (for returning to it)."""
	if f is None or sub is None or f.subtitrare is None:
		return None
	try:
		ceas = sub.getSubtitleClock()
		intarziere = sub.getSubtitleDelay()
		factor = sub.getSubtitleSpeed() or 1.0
		pauza = sub.getSubtitleClockPaused()
	except Exception as ex:
		print("[HdsSubtitrariTv] potrivirea nu se poate nota: %s" % ex.__class__.__name__)
		return None
	with f.lacat:
		ales = dict(f.ales) if f.ales else None
		text_om = f.text_om
	date = {"fel": f.fel, "cale": f.subtitrare["cale"], "fps": f.subtitrare.get("fps"), "viteza": f.viteza,
		"inceput": f.eveniment.get("inceput") or 0, "durata": f.eveniment.get("durata") or 0,
		"lungime_ms": f.subtitrare.get("lungime_ms") or 0, "ales": ales, "text_om": text_om}
	return noteaza(_MEMORIE, f.ref, date, ceas, intarziere, factor, pauza, time.time())


def _anunta(text):
	"""A short message on TV, which disappears automatically."""
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=MESAJ_REVENIRE_S, id="HdsSubtitrareRevenita")
	except Exception as ex:
		print("[HdsSubtitrariTv] mesajul: %s" % ex.__class__.__name__)


def reia(session=None):
	"""On enigma2 thread, on a new service (Components/HdsPisteLimbi.aplicaSubtitrare): internet subtitle
	remembered for this channel (same program) or for this recording returns automatically, with previous
	speed and sync. Only once per service. -> True if application started."""
	if not _MEMORIE:
		return False
	service, ref = _serviciu()
	fel, cale = felServiciu(service, ref)
	if fel is None:
		return False
	ptr = _ptr(service)
	if _REIA[0] == ptr:
		return False
	_REIA[0] = ptr
	try:
		cheie = ref.toString()
	except Exception:
		return False
	if cheie not in _MEMORIE:
		return False
	ev = _eveniment(service, ref, fel, cale)
	intrare = deRefacut(_MEMORIE, cheie, ev.get("inceput") if fel == "canal" else 0, time.time())
	if intrare is None:
		print("[HdsSubtitrariTv] subtitrarea tinuta minte nu mai tine de emisiunea de acum")
		return False
	f = filmulDeAcum(session)
	if f is None or f.subtitrare is not None:
		return False
	with f.lacat:
		f.ales = dict(intrare["ales"]) if intrare.get("ales") else None
		f.text_om = intrare.get("text_om")
	if fel != "canal":
		dupa = "inregistrare"
	elif ev.get("inceput") and intrare.get("inceput"):
		dupa = "ghid"
	else:
		dupa = "replici"
	print("[HdsSubtitrariTv] subtitrarea de dinainte revine (%s): %s" % (dupa, os.path.basename(intrare["cale"])))

	def gata(reusit, mesaj):
		if reusit:
			_anunta(mesaj)
		else:
			uita(cheie)
	reusit, mesaj = incarca(session, intrare["cale"], intrare.get("fps"), gata, refacere=intrare)
	return reusit


def uitaRef(ref):
	"""User chose another subtitle (or none) on service `ref`: the internet one no longer returns upon return."""
	try:
		uita(ref.toString())
	except Exception:
		pass


# ------------------------------------------------------------------ adjustment (match bar and web)

def _subActiv(session=None):
	f = filmulDeAcum(session, creeaza=False)
	if f is None or f.subtitrare is None:
		return None, None
	return f, _sub(f)


def salt(session, directie):
	"""Next (1) or previous (-1) subtitle starts now. -> True/False"""
	f, sub = _subActiv(session)
	if not sub or sub.jumpSubtitle(1 if directie > 0 else -1) != 0:
		return False
	_noteazaAcum(f, sub)
	return True


def muta(session, ms):
	"""+ms: subtitle later; -ms: earlier."""
	f, sub = _subActiv(session)
	if sub is None or sub.setSubtitleDelay(int(sub.getSubtitleDelay()) + int(ms)) != 0:
		return False
	_noteazaAcum(f, sub)
	return True


def reclama(session, pornita=None):
	""""Ad" key: subtitle clock pauses (and nothing on screen) or resumes from same place. -> new state or None."""
	f, sub = _subActiv(session)
	if sub is None:
		return None
	nou = (not sub.getSubtitleClockPaused()) if pornita is None else bool(pornita)
	if sub.setSubtitleClockPaused(1 if nou else 0) < 0:
		return None
	_noteazaAcum(f, sub)
	return nou


def acumIncepe(session):
	"""Movie starts now (file start = now)."""
	f, sub = _subActiv(session)
	if sub is None:
		return False
	ceas = sub.getSubtitleClock()
	if ceas < 0 or sub.setSubtitleDelay(ceas) != 0:
		return False
	_noteazaAcum(f, sub)
	return True


def alegeViteza(session, cod):
	if cod not in VITEZE:
		return False
	f, sub = _subActiv(session)
	if f is None or sub is None:
		return False
	f.viteza = cod
	if sub.setSubtitleSpeed(factorViteza(cod, f.subtitrare.get("fps"), _fpsCanal())) != 0:
		return False
	_noteazaAcum(f, sub)
	return True


def opreste(session):
	"""Internet subtitle stops (file remains in service: can be started again via SUB key) and does not
	return upon channel return."""
	f = filmulDeAcum(session, creeaza=False)
	if f is not None:
		uita(f.ref)
	L, ib = _infobar(session)
	return bool(L is not None and ib is not None and L.alege_subtitrare(ib, None, manual=False))


def stare(session=None):
	"""For screens and web: movie, identification, local files, applied subtitle and sync."""
	f = filmulDeAcum(session)
	if f is None:
		return {"tv": False}
	idf = f.stareIdentificare()
	with f.lacat:
		locale = [dict(x) for x in f.locale]
	rez = {"tv": True, "fel": f.fel, "canal": f.eveniment.get("canal") or u"", "emisiune": f.eveniment.get("titlu") or u"",
		"info": dict(f.info), "identificare": idf, "film": f.pentruCautare(), "locale": locale,
		"subtitrare": dict(f.subtitrare) if f.subtitrare else None, "activ": False, "mesaj": f.mesaj}
	sub = _sub(f) if f.subtitrare else None
	if sub is not None and f.subtitrare:
		ceas = sub.getSubtitleClock()
		intarziere = sub.getSubtitleDelay()
		viteza = sub.getSubtitleSpeed() or 1.0
		pozitie = int(round((ceas - intarziere) / viteza)) if ceas >= 0 else 0
		fps_canal = _fpsCanal()
		rez.update({"activ": activ(session, f), "pozitie_ms": pozitie, "pozitie_text": textPozitie(pozitie),
			"intarziere_ms": intarziere, "viteza": round(viteza, 5), "viteza_cod": f.viteza,
			"viteza_text": textViteza(f.viteza, f.subtitrare.get("fps"), fps_canal),
			"vitezele": [[c, textVitezaCod(c, f.subtitrare.get("fps"), fps_canal)] for c in VITEZE],
			"reclama": bool(sub.getSubtitleClockPaused()), "replica": sub.getSubtitleCueText(0) or u"",
			"urmatoarea": sub.getSubtitleCueText(1) or u""})
	return rez


def textVitezaCod(cod, fps_sursa, fps_canal):
	"""Text of a speed choice: "Automatic (from 23.976 to 25 fps)", "from 24 to 25 fps", "No change"."""
	if cod == "auto":
		return _t("Automat (%s)") % textViteza(cod, fps_sursa, fps_canal)
	return textViteza(cod, fps_sursa, fps_canal)
