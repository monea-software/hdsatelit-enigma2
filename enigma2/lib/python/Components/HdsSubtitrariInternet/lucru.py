# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# lucru.py: search and download, the same for the TV screen and for the web page.
#
# Only one task at a time (search or download), on a thread: the network does not touch the enigma2 thread. Status (phase,
# message, results, saved file) is read with stare() from any thread. Putting the downloaded subtitle in the movie list
# and starting it (Components/HdsSubtitrariFilm.py, HdsPisteLimbi) is done by aplica(), called on the enigma2
# thread (by the TV screen or the web page, which read the status): only once per file.
#
# Results: of all configured sources, in order: matched by movie fingerprint (OpenSubtitles), language in order of preference,
# automatically translated and those for the deaf at the end, most downloaded first; each with the copy's fps, when the
# source provides it. On a TV channel or a .ts recording (tv.py), the search receives the movie identified from EPG
# (IMDb ID), and aplica() puts the subtitle in the DVB service (tv.incarca), not in the movie list. Without
# any configured source: a message saying what must be written in settings.

import os
import threading
import time

from . import film as F
from . import limbi as LB
from . import retea
from . import salvare
from .conturi import Conturi
from .surse import EroareSursa, module

MAX_REZULTATE = 80


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


class Lucrare(object):
	def __init__(self, conturi=None, surse=None):
		self.conturi = conturi or Conturi()
		self._surse = surse
		self._lacat = threading.Lock()
		self._stare = {"faza": "gata", "mesaj": "", "eroare": False, "rezultate": [], "film": None, "limbi": [],
			"salvat": None, "aplicat": False, "text": "", "pornit": 0, "verificare": None, "verificare_in_curs": False,
			"fps_salvat": None}
		self._interne = []    # results with source data (their IDs), in the same order

	def surse(self):
		if self._surse is None:
			self._surse = module()
		return self._surse

	def stare(self):
		with self._lacat:
			s = dict(self._stare)
			s["rezultate"] = [dict(r) for r in self._stare["rezultate"]]
		s["in_curs"] = s["faza"] in ("cauta", "descarca")
		return s

	def _pune(self, **campuri):
		with self._lacat:
			self._stare.update(campuri)

	def surseConfigurate(self, date=None):
		date = self.conturi.citeste() if date is None else date
		return [s for s in self.surse() if s.configurat(date)]

	def cauta(self, cale_film, text=None, limbi=None, film=None, serie=None):
		"""Starts the search (on a thread). -> False if a task is already running. `film`: movie from a TV channel or
		recording (tv.py): {"title", "year", "imdb", "tmdb"}; then `cale_film` is the location where the subtitle is saved
		(next to the recording, or in the channel subtitles folder), without fingerprint and without the filename."""
		with self._lacat:
			if self._stare["faza"] in ("cauta", "descarca"):
				return False
			info = F.informatii(cale_film)
			if film is not None:
				info.update({"release": u"", "titlu": (film.get("titlu") or u"")[:120], "an": u"%s" % (film.get("an") or u""),
					"sezon": film.get("sezon"), "episod": film.get("episod"), "serial": bool(film.get("serial")), "imdb": film.get("imdb") or u"", "tmdb": film.get("tmdb") or u"",
					"tv": True})
			if serie:
				# episode from a file: the identified series (its ID) with the season and episode from the filename
				info.update({"imdb": serie.get("imdb") or u"", "tmdb": serie.get("tmdb") or u"", "serial": True,
					"titlu": (serie.get("titlu") or info["titlu"])[:120]})
			if text:
				info["titlu"] = text.strip()[:120]
			self._stare.update({"faza": "cauta", "mesaj": _t("Se caută subtitrări..."), "eroare": False, "rezultate": [],
				"film": info, "limbi": list(limbi or LB.implicite()), "salvat": None, "aplicat": False,
				"text": info["titlu"], "pornit": time.time()})
			self._interne = []
		fir = threading.Thread(target=self._cauta, args=(cale_film,), name="HdsSubtitrariInternet")
		fir.daemon = True
		fir.start()
		return True

	def _cauta(self, cale_film):
		try:
			with self._lacat:
				info = dict(self._stare["film"])
				limbi = list(self._stare["limbi"])
			date = self.conturi.citeste()
			surse = self.surseConfigurate(date)
			if not surse:
				# since 0.3.2 download is in the image (no longer a plugin): settings are under Download subtitles, in the
				# menu and web interface (/download-subtitles)
				self._pune(faza="gata", eroare=True, mesaj=_t("Nicio sursă nu e pregătită. Scrie cheia sau contul unei "
					"surse (OpenSubtitles, subs.ro, SubDL) la Descărcare subtitrări, în meniu sau în interfața web."))
				return
			amprenta = None
			if any(s.ID == "opensubtitles" for s in surse) and not info.get("tv"):
				amprenta, marime = F.amprenta(cale_film)
			toate = []
			probleme = []
			ceas_spus = False
			for s in surse:
				try:
					toate.extend(s.cauta(info, limbi, date, amprenta))
				except (EroareSursa, retea.EroareRetea) as e:
					if getattr(e, "ceas", False):
						# receiver clock behind: same text for all sources, said only once
						if not ceas_spus:
							probleme.append("%s" % e)
						ceas_spus = True
					else:
						probleme.append("%s: %s" % (s.NUME, e))
				except Exception as e:     # a broken source does not stop the others
					probleme.append("%s: %s" % (s.NUME, e.__class__.__name__))
			ordine = dict((c, i) for i, c in enumerate(limbi))
			# auto-translated ones (OpenSubtitles calls them so) at the end of their language queue
			toate.sort(key=lambda r: (0 if r.get("potrivire") else 1, ordine.get(r.get("limba"), 99), 1 if r.get("automata") else 0,
				1 if r.get("surzi") else 0, -(r.get("descarcari") or 0)))
			toate = toate[:MAX_REZULTATE]
			publice = []
			for i, r in enumerate(toate):
				surs = [s for s in surse if s.ID == r["sursa"]]
				publice.append({"index": i, "sursa": surs[0].NUME if surs else r["sursa"], "limba": r.get("limba") or "und",
					"limba_text": LB.nume(r.get("limba")), "nume": r.get("nume") or "", "descarcari": r.get("descarcari"),
					"potrivire": bool(r.get("potrivire")), "surzi": bool(r.get("surzi")), "detalii": r.get("detalii") or "",
					"fps": r.get("fps"), "automata": bool(r.get("automata")), "serie_imdb": r.get("serie_imdb") or "",
					"sezon": r.get("sezon"), "episod": r.get("episod")})
			if publice:
				mesaj = _t("%d subtitrări găsite.") % len(publice)
			else:
				mesaj = _t("Nu s-a găsit nicio subtitrare pentru „%s” în limbile alese.") % info.get("titlu")
			if probleme:
				mesaj += " " + " ".join(probleme)
			with self._lacat:
				self._interne = toate
				self._stare.update({"faza": "gata", "rezultate": publice, "mesaj": mesaj, "eroare": not publice})
		except Exception as e:
			self._pune(faza="gata", eroare=True, mesaj=_t("Căutarea nu a mers: %s") % e.__class__.__name__)

	def descarca(self, index):
		"""Starts the download of the `index` result (on a thread). -> False if not possible now."""
		with self._lacat:
			if self._stare["faza"] in ("cauta", "descarca") or not (0 <= index < len(self._interne)):
				return False
			rezultat = dict(self._interne[index])
			info = dict(self._stare["film"] or {})
			self._stare.update({"faza": "descarca", "mesaj": _t("Se descarcă subtitrarea..."), "eroare": False,
				"salvat": None, "aplicat": False, "fps_salvat": rezultat.get("fps")})
		fir = threading.Thread(target=self._descarca, args=(rezultat, info), name="HdsSubtitrariInternet")
		fir.daemon = True
		fir.start()
		return True

	def _descarca(self, rezultat, info):
		try:
			date = self.conturi.citeste()
			surse = [s for s in self.surse() if s.ID == rezultat["sursa"]]
			if not surse:
				raise EroareSursa(_t("Sursa aceasta nu mai există."))
			octeti, nume, mesaj_sursa = surse[0].descarca(rezultat, date)
			sub, nume_sub = salvare.dinArhiva(octeti, nume, info)
			if info.get("tv"):
				# on a channel: the subtitles folder (tv.dosarCanal: disk only if mounted) is created at the first download
				try:
					os.makedirs(os.path.dirname(info["cale"]), exist_ok=True)
				except OSError:
					pass
			cale, mesaj = salvare.salveaza(sub, nume_sub, info["cale"], rezultat.get("limba"))
			print("[HdsSubtitrariInternet] subtitrare salvata: %s" % os.path.basename(cale))
			self._pune(faza="gata", eroare=False, salvat=cale, mesaj=(mesaj + (" " + mesaj_sursa if mesaj_sursa else "")))
		except (EroareSursa, retea.EroareRetea, salvare.EroareSalvare) as e:
			self._pune(faza="gata", eroare=True, mesaj=str(e))
		except Exception as e:
			self._pune(faza="gata", eroare=True, mesaj=_t("Descărcarea nu a mers: %s") % e.__class__.__name__)

	def verifica(self):
		"""Starts "Check sources" on a thread (same as on TV); the result comes in stare()["verificare"]. ->
		False if a check is already running."""
		with self._lacat:
			if self._stare["verificare_in_curs"]:
				return False
			self._stare.update({"verificare_in_curs": True, "verificare": None})

		def lucreaza():
			try:
				text = u"\n".join(verificaSurse(self.conturi.citeste(), self.surse()))
			except Exception as e:
				text = _t("Verificarea nu a mers: %s") % e.__class__.__name__
			self._pune(verificare=text, verificare_in_curs=False)
		fir = threading.Thread(target=lucreaza, name="HdsSubtitrariInternet")
		fir.daemon = True
		fir.start()
		return True

	def aplica(self, session=None):
		"""On the enigma2 thread: the saved subtitle enters the movie list and starts (remembered on the movie). Once
		per file. -> True if it started now."""
		with self._lacat:
			cale = self._stare["salvat"]
			if not cale or self._stare["aplicat"]:
				return False
			self._stare["aplicat"] = True
			tv_film = bool((self._stare["film"] or {}).get("tv"))
			fps = self._stare.get("fps_salvat")
		if tv_film:
			# TV channel or .ts recording: the subtitle enters the DVB service (tv.py), on its clock
			from . import tv
			reusit, mesaj = tv.incarca(session, cale, fps)
			with self._lacat:
				self._stare["mesaj"] = (self._stare["mesaj"] + " " + mesaj).strip()
				if not reusit:
					self._stare["eroare"] = True
			return reusit
		try:
			from Components import HdsSubtitrariFilm as SF
			from Components import HdsPisteLimbi as PL
		except ImportError:
			return False
		reusit, mesaj, numar = SF.adaugaFisier(cale)
		if not reusit:
			self._pune(mesaj=mesaj, eroare=True)
			return False
		tuplu = SF.tupluPentru(numar)
		if tuplu:
			PL.alegeSubtitrareDeMana(session, tuplu)
			with self._lacat:
				self._stare["mesaj"] = self._stare["mesaj"] + " " + _t("A pornit.")
			return True
		return False


def verificaSurse(date, surse):
	"""On a thread: each source tried with the written data. -> rows for the user ("subs.ro: working, ...")."""
	randuri = []
	for s in surse:
		if not s.configurat(date):
			randuri.append("%s: %s" % (s.NUME, _t("nescrisă")))
			continue
		try:
			randuri.append(s.verifica(date))
		except (EroareSursa, retea.EroareRetea) as e:
			text = str(e)
			randuri.append(text if text.lower().startswith(s.NUME.lower()) else "%s: %s" % (s.NUME, text))
		except Exception as e:
			randuri.append("%s: %s" % (s.NUME, e.__class__.__name__))
	return randuri


_LUCRARE = [None]


def lucrare():
	if _LUCRARE[0] is None:
		_LUCRARE[0] = Lucrare()
	return _LUCRARE[0]


def filmulDeAcum():
	"""The path of the movie played from a file, or None."""
	try:
		import NavigationInstance
		ref = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
		cale = ref.getPath() if ref is not None else ""
	except Exception:
		return None
	try:
		from Components import HdsSubtitrariFilm as SF
		# a movie from a network location played via address: its virtual path (downloaded subtitles stay next to it)
		return SF.caleLocala(cale) if SF.esteFilm(cale) else None
	except ImportError:
		return cale if cale.startswith("/") else None
