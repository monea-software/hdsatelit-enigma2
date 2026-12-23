# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# automat.py: Automatically puts the subtitle when a movie starts (Yes/No option, default No: old behavior remains).
#
# When the option is on and a movie starts from a file or an IPTV movie (http stream with movie sign, tv.semnFilmIptv; not a live channel,
# not a recording), after ~10 s of playback, if the movie does not already have a subtitle in the chosen language (from next to the file or from
# the movie), it searches in the background with the same task as the SUB key (task.task) and automatically loads the FIRST result with
# a sure match in the preferred language (the first in default.languages):
#   - file movie: match by fingerprint (OpenSubtitles) = result with "match";
#   - IPTV movie: sure IMDb ID from Wikidata (identification "sure" with ID), search works by ID. Automatically
# translated subtitles and those for the deaf are not put automatically. Without a sure match, nothing is put and the user
# is not disturbed; only one attempt per movie; without any key written, nothing is done. A short message announces what was put.
#
# The core (Attempt) does not request enigma and is tested on the PC; the link with enigma2 (10 s clock, popup) is at the end.

import json
import os
import time

CALE = "/etc/enigma2/hdsatelit/subtitrari-automat.json"
INTARZIERE_S = 10          # how long to let movie start before search.
TIMP_MAX_S = 120           # after this much an unfinished attempt is abandoned.
MAX_VAZUTE = 50


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect."""
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


TEXT_OPTIUNE = N_("Pune singur subtitrarea când pornește un film")
DESCRIERE = N_("Da: când pornește un film din fișier sau din lista IPTV, fără subtitrare în limba ta, receptorul o caută pe "
	"internet și o pune singur, dar numai dacă potrivirea e sigură. Nu: subtitrarea se caută numai la tasta SUB.")
MESAJ_PUS = N_("Am pus subtitrarea în %s de la %s.")


def pornit(cale=CALE):
	"""True if option is on (default No: missing file, corrupt or without key)."""
	try:
		with open(cale, "r", encoding="utf-8") as f:
			return json.loads(f.read(4096)).get("automat") is True
	except (OSError, IOError, ValueError, AttributeError):
		return False


def seteaza(valoare, cale=CALE):
	"""Writes the option (atomic). -> True/False."""
	nou = cale + ".nou"
	try:
		d = os.path.dirname(cale)
		if d and not os.path.isdir(d):
			os.makedirs(d)
		with open(nou, "w", encoding="utf-8") as f:
			f.write(json.dumps({"automat": bool(valoare)}))
		os.replace(nou, cale)
		return True
	except (OSError, IOError) as e:
		print("[HdsSubtitrariAutomat] setarea nu s-a scris: %s" % (e.strerror or e.__class__.__name__))
		return False


def limbaAleasa(limbi=None):
	"""Preferred language (first from languages.defaults) as canonical code; None if cannot be found."""
	if limbi is None:
		from . import limbi as LB
		limbi = LB.implicite()
	return limbi[0] if limbi else None


def areSubtitrare(lista, limba):
	"""True if service subtitle list (HdsPisteLimbi.subtitles: each with "languages") has one in the chosen language."""
	for s in lista or []:
		if limba in (s.get("limbi") or []):
			return True
	return False


def alegeRezultat(rezultate, limba, id_sigur, serial=None):
	"""Index of the first good result or None. Chosen language, neither automatically translated, nor for deaf; on a
	movie from file only with fingerprint match, on an IPTV movie (id_sigur) those searched by secure ID. For a
	series episode (series = (series ID, season, episode)): only the result that has, from source fields, the same
	series ID, same season and same episode (subtitle filename does not matter)."""
	for r in rezultate or []:
		if r.get("limba") != limba or r.get("automata") or r.get("surzi"):
			continue
		if serial is not None:
			if r.get("serie_imdb") == serial[0] and r.get("sezon") == serial[1] and r.get("episod") == serial[2]:
				return r["index"]
			continue
		if id_sigur or r.get("potrivire"):
			return r["index"]
	return None


class Incercare(object):
	"""An attempt on a movie; step() is called at ~1s until it returns True (finished). Nothing throws further.

	sit: {"type": "file" | "iptv", "path": movie path (file) or save location (iptv), "movie": FilmTv (iptv)}.
	dep: work (work.Work), tv (tv module, iptv), apply(work) -> True when subtitle started,
	announce(text), clock() -> seconds."""

	def __init__(self, sit, limba, lucrare, tv=None, aplica=None, anunta=None, ceas=time.time):
		self.sit, self.limba, self.lucrare, self.tv = sit, limba, lucrare, tv
		self._aplica, self._anunta, self.ceas = aplica, anunta, ceas
		self.faza = "start"
		self.pornit = None
		self.rezultat = None
		self.serial = None            # (series ID, season, episode) for an episode.
		self.serie = None             # file: series identified after fingerprint did not give match.
		self.inceput = ceas()

	def _gata(self, motiv):
		self.faza = "gata"
		self.motiv = motiv
		return True

	def pas(self):
		try:
			if self.faza == "gata":
				return True
			if self.ceas() - self.inceput > TIMP_MAX_S:
				return self._gata("timp")
			return getattr(self, "_" + self.faza)()
		except Exception as e:       # nothing escapes automatic attempt.
			print("[HdsSubtitrariAutomat] %s" % e.__class__.__name__)
			return self._gata("eroare")

	def _start(self):
		if not self.lucrare.surseConfigurate():
			return self._gata("fara chei")
		if self.sit["fel"] == "iptv":
			if not self.tv.identificaPeFir(self.sit["film"]):
				return self._gata("identificare ocupata")
			self.faza = "identifica"
			return False
		return self._cauta_acum(None)

	def _identifica(self):
		film = self.sit["film"]
		st = film.stareIdentificare()
		if st.get("lucreaza") or st["stare"] in ("nepornita", "cauta"):
			return False
		a = st.get("ales")
		if st["stare"] != "sigur" or not a or not a.get("imdb"):
			return self._gata("potrivire nesigura")
		cautare = film.pentruCautare()
		if cautare.get("sezon") is not None:
			self.serial = (a["imdb"], cautare["sezon"], cautare.get("episod"))
		if self.sit["fel"] == "fisier":      # episode from a file: after series identification.
			self.serie = {"imdb": a["imdb"], "tmdb": a.get("tmdb") or u"", "titlu": a.get("original") or a.get("titlu")}
			return self._cauta_acum(None, serie=self.serie)
		return self._cauta_acum(cautare)

	def _cauta_acum(self, film, serie=None):
		if not self.lucrare.cauta(self.sit["cale"], None, [self.limba], film=film, serie=serie):
			return self._gata("lucrare ocupata")
		self.pornit = self.lucrare.stare().get("pornit")
		self.faza = "cauta"
		return False

	def _ale_noastre(self, st):
		return st.get("pornit") == self.pornit

	def _cauta(self):
		st = self.lucrare.stare()
		if not self._ale_noastre(st):
			return self._gata("lucrare luata de om")
		if st["faza"] != "gata":
			return False
		i = alegeRezultat(st["rezultate"], self.limba, self.sit["fel"] == "iptv", self.serial)
		if i is None and self.sit["fel"] == "fisier" and self.serie is None and self.sit.get("episod") is not None:
			# episode from a file without fingerprint match: series is identified and searched with its ID.
			if self.tv is not None and self.sit.get("film") is not None and self.tv.identificaPeFir(self.sit["film"]):
				self.faza = "identifica"
				return False
		if st["eroare"] or i is None:
			return self._gata("nicio potrivire sigura")
		self.rezultat = dict(st["rezultate"][i])
		if not self.lucrare.descarca(i):
			return self._gata("lucrare ocupata")
		self.faza = "descarca"
		return False

	def _descarca(self):
		st = self.lucrare.stare()
		if not self._ale_noastre(st):
			return self._gata("lucrare luata de om")
		if st["faza"] != "gata":
			return False
		if st["eroare"] or not st["salvat"]:
			return self._gata("descarcare esuata")
		if not self._aplica(self.lucrare):
			return self._gata("nu a pornit")
		if self._anunta is not None:
			self._anunta(_t(MESAJ_PUS) % (self.rezultat.get("limba_text") or self.limba, self.rezultat.get("sursa") or u""))
		return self._gata("pus")


# ------------------------------------------------------------------ connection with enigma2 (not tested on PC)

_CEAS_START = [None]
_CEAS_PAS = [None]
_VAZUTE = []            # movies already attempted (one attempt per movie).
_IN_CURS = [None]
_ASTEAPTA = {}


def _anunta(text):
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=8, id="HdsSubtitrareAutomata")
	except Exception as e:
		print("[HdsSubtitrariAutomat] mesajul: %s" % e.__class__.__name__)


def _serviciu():
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		return nav.getCurrentService(), nav.getCurrentlyPlayingServiceReference()
	except Exception:
		return None, None


def situatie(session):
	"""Current movie as sit (see Attempt), or None: not a movie, is live channel, is recording."""
	from . import film as FILM
	from . import lucru as LU
	from . import tv as TV
	service, ref = _serviciu()
	if service is None or ref is None:
		return None
	cale = LU.filmulDeAcum()
	if cale:
		sit = {"fel": "fisier", "cale": cale, "film": None, "episod": None}
		i = FILM.informatii(cale)
		if i.get("sezon") is not None:
			# episode from a file: series title for identification, if the fingerprint does not match
			titlu = u"%s (%s)" % (i["titlu"], i["an"]) if i.get("an") else i["titlu"]
			sit["episod"] = i["episod"]
			sit["film"] = TV.FilmTv(u"", u"", "canal", cale, {"titlu": titlu, "sezon": i["sezon"], "episod": i["episod"]})
		return sit
	f = TV.filmulDeAcum(session, creeaza=True)
	if f is None or f.fel != "canal" or not f.eveniment.get("iptv") or f.subtitrare is not None:
		return None
	return {"fel": "iptv", "cale": f.caleSalvare(), "film": f}


def noteaza(session, ref_text):
	"""Called on every subtitle list change (HdsPisteLimbi.aplicaSubtitrare): if the option is enabled and the movie has not
	been tried before, it starts a 10s timer. Cheap when the option is disabled (a small file)."""
	if not ref_text or ref_text in _VAZUTE or not pornit():
		return False
	_ASTEAPTA["ref"] = ref_text
	_ASTEAPTA["session"] = session
	from enigma import eTimer
	if _CEAS_START[0] is None:
		_CEAS_START[0] = eTimer()
		_CEAS_START[0].callback.append(_dupaTimp)
	_CEAS_START[0].start(INTARZIERE_S * 1000, True)
	return True


def _dupaTimp():
	session, ref_text = _ASTEAPTA.get("session"), _ASTEAPTA.get("ref")
	try:
		service, ref = _serviciu()
		if ref is None or ref.toString() != ref_text or not pornit() or ref_text in _VAZUTE or _IN_CURS[0] is not None:
			return
		sit = situatie(session)
		if sit is None:
			return
		from Components import HdsPisteLimbi as PL
		from . import limbi as LB, lucru as LU, tv as TV
		limba = limbaAleasa()
		if not limba or areSubtitrare(PL.subtitrari(service), limba):
			_VAZUTE.append(ref_text)
			return
		_VAZUTE.append(ref_text)
		del _VAZUTE[:-MAX_VAZUTE]
		_IN_CURS[0] = Incercare(sit, limba, LU.lucrare(), tv=TV, aplica=lambda l: l.aplica(session), anunta=_anunta)
		from enigma import eTimer
		if _CEAS_PAS[0] is None:
			_CEAS_PAS[0] = eTimer()
			_CEAS_PAS[0].callback.append(_pas)
		_CEAS_PAS[0].start(1000, False)
	except Exception as e:
		print("[HdsSubtitrariAutomat] %s" % e.__class__.__name__)


def _pas():
	i = _IN_CURS[0]
	if i is None or i.pas():
		_IN_CURS[0] = None
		_CEAS_PAS[0].stop()
