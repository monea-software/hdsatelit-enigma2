# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# automat.py: Pune singur subtitrarea când pornește un film (optiune Da/Nu, implicit Nu: purtarea veche ramane).
#
# Cand optiunea e pornita si incepe un film din fisier sau un film IPTV (flux http cu semn de film, tv.semnFilmIptv; nu un
# canal live, nu o inregistrare), dupa ~10 s de redare, daca filmul nu are deja o subtitrare in limba aleasa (de langa fisier
# sau din film), cauta in fundal cu aceeasi lucrare ca tasta SUB (lucru.lucrare) si incarca singura PRIMUL rezultat cu
# potrivire sigura in limba preferata (prima din limbi.implicite):
#   - film din fisier: potrivirea dupa amprenta (OpenSubtitles) = rezultatul cu "potrivire";
#   - film IPTV: ID-ul IMDb sigur din Wikidata (identificarea „sigur” cu ID), cautarea merge dupa ID.
# Subtitrarile traduse automat si cele pentru surzi nu se pun singure. Fara potrivire sigura nu se pune nimic si nu se
# deranjeaza omul; o singura incercare pe film; fara nicio cheie scrisa nu se face nimic. Un mesaj scurt anunta ce s-a pus.
#
# Nucleul (Incercare) nu cere enigma si se probeaza pe PC; legatura cu enigma2 (ceasul de 10 s, popup) e la coada.

import json
import os
import time

CALE = "/etc/enigma2/hdsatelit/subtitrari-automat.json"
INTARZIERE_S = 10          # cat se lasa filmul sa porneasca inainte de cautare
TIMP_MAX_S = 120           # dupa atat se renunta la o incercare neterminata
MAX_VAZUTE = 50


def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect."""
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
	"""True daca optiunea e pornita (implicit Nu: fisier lipsit, strica sau fara cheia)."""
	try:
		with open(cale, "r", encoding="utf-8") as f:
			return json.loads(f.read(4096)).get("automat") is True
	except (OSError, IOError, ValueError, AttributeError):
		return False


def seteaza(valoare, cale=CALE):
	"""Scrie optiunea (atomic). -> True/False."""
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
	"""Limba preferata (prima din limbi.implicite) ca cod canonic; None daca nu se poate afla."""
	if limbi is None:
		from . import limbi as LB
		limbi = LB.implicite()
	return limbi[0] if limbi else None


def areSubtitrare(lista, limba):
	"""True daca lista subtitrarilor serviciului (HdsPisteLimbi.subtitrari: fiecare cu "limbi") are una in limba aleasa."""
	for s in lista or []:
		if limba in (s.get("limbi") or []):
			return True
	return False


def alegeRezultat(rezultate, limba, id_sigur, serial=None):
	"""Indexul primului rezultat bun sau None. Limba aleasa, nici tradusa automat, nici pentru surzi; pe un film din fisier
	numai cu potrivire dupa amprenta, pe un film IPTV (id_sigur) cele cautate dupa ID-ul sigur. La un episod de serial
	(serial = (ID-ul serialului, sezon, episod)): numai rezultatul care are, din campurile sursei, acelasi ID de serial,
	acelasi sezon si acelasi episod (numele fisierului de subtitrare nu conteaza)."""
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
	"""O incercare pe un film; pas() se cheama la ~1 s pana intoarce True (terminat). Nimic nu arunca mai departe.

	sit: {"fel": "fisier" | "iptv", "cale": calea filmului (fisier) sau locul de salvare (iptv), "film": FilmTv (iptv)}.
	dep: lucrare (lucru.Lucrare), tv (modulul tv, iptv), aplica(lucrare) -> True cand subtitrarea a pornit,
	anunta(text), ceas() -> secunde."""

	def __init__(self, sit, limba, lucrare, tv=None, aplica=None, anunta=None, ceas=time.time):
		self.sit, self.limba, self.lucrare, self.tv = sit, limba, lucrare, tv
		self._aplica, self._anunta, self.ceas = aplica, anunta, ceas
		self.faza = "start"
		self.pornit = None
		self.rezultat = None
		self.serial = None            # (ID-ul serialului, sezon, episod) la un episod
		self.serie = None             # fisier: serialul identificat dupa ce amprenta nu a dat potrivire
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
		except Exception as e:       # nimic nu scapa din incercarea automata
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
		if self.sit["fel"] == "fisier":      # episod dintr-un fisier: dupa identificarea serialului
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
			# episod dintr-un fisier fara potrivire dupa amprenta: se identifica serialul si se cauta cu ID-ul lui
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


# ------------------------------------------------------------------ legatura cu enigma2 (nu se probeaza pe PC)

_CEAS_START = [None]
_CEAS_PAS = [None]
_VAZUTE = []            # filmele deja incercate (o singura incercare pe film)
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
	"""Filmul de acum ca sit (vezi Incercare), sau None: nu e film, e canal live, e inregistrare."""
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
			# episod dintr-un fisier: titlul serialului pentru identificare, daca amprenta nu da potrivire
			titlu = u"%s (%s)" % (i["titlu"], i["an"]) if i.get("an") else i["titlu"]
			sit["episod"] = i["episod"]
			sit["film"] = TV.FilmTv(u"", u"", "canal", cale, {"titlu": titlu, "sezon": i["sezon"], "episod": i["episod"]})
		return sit
	f = TV.filmulDeAcum(session, creeaza=True)
	if f is None or f.fel != "canal" or not f.eveniment.get("iptv") or f.subtitrare is not None:
		return None
	return {"fel": "iptv", "cale": f.caleSalvare(), "film": f}


def noteaza(session, ref_text):
	"""Chemat la fiecare schimbare a listei de subtitrari (HdsPisteLimbi.aplicaSubtitrare): daca optiunea e pornita si filmul
	nu a mai fost incercat, porneste ceasul de 10 s. Ieftin cand optiunea e oprita (un fisier mic)."""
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
