# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAfisajPersonaj.py: "Character" module of the front display (Components/HdsAfisaj.py): two eyes and a mouth drawn
# from the segments of the 4 digits, which blink, look around, smile, look surprised. An expression appears at
# an event (startup, standby, new channel, signal lost, error, recording, volume, night) and, besides them, at random,
# with the chosen rhythm.
#
# Drawings: the driver lights up only the 53 shapes from HdsAfisajLitere.OCTET_PENTRU_FORMA (not freely chosen segments),
# so each frame is made only of those masks. Eyes stay on positions 1 and 2; looking sideways moves them to 0-1 or
# 2-3; the mouth uses the bottom segments (smile takes eyes and mouth on the same two positions, laugh takes all
# four). Each frame lasts at least CADRU_MINIM_MS, so during an animation the display receives at most 4 writes
# per second, and nothing extra between expressions.
#
# Character (scheduling, without enigma2): the display engine asks it at each step what expression starts now (step())
# and when to wake it up again (when()); the expression runs in the engine as a short message, so after it, the display returns
# to what it was showing by itself. A short message has priority: the event expression waits for the message to finish (at
# most ASTEAPTA_S), and the random one does not start over a message. Night (display hours) with "sleep" chosen: no
# expression, except "Yawn" at the beginning of the night.
#
# All module texts are here (settings, expression names, screen and web page notes): the screen
# (Screens/HdsAfisaj.py) and the /afisaj page (HdsWebControl/afisaj_web.py) take them
# from here. The file imports nothing from enigma2 on load: PC tests use it directly.

import random

try:
	from Components import HdsAfisajLitere as L
	from Components import HdsAfisajDate as D
except ImportError:     # PC tests load modules independently
	import HdsAfisajLitere as L
	import HdsAfisajDate as D


def N_(text):
	"""Marker for xgettext (--keyword=N_): the text is translated on display."""
	return text


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


CADRU_MINIM_MS = 250         # at most 4 writes per second during an animation
CADRU_MINIM_S = CADRU_MINIM_MS / 1000.0
ASTEAPTA_S = 20.0            # event expression waits this long after a short message, then gives up
PAUZA_MINIMA_S = 2.0         # between the end of an expression and the next random one
VOLUM_LINISTE_S = 0.8        # volume: expression comes after this much silence since the last change
TOLERANTA_S = 0.005

# settings (config.hds_afisaj.personaj*)
CHEI = ("personaj", "personaj_ritm", "personaj_noaptea")
PORNIT = ("oprit", "pornit")
PORNIT_IMPLICIT = "oprit"
RITMURI = ("30", "60", "300", "900", "0")     # at most this many seconds between two expressions; 0 = only at events
RITM_IMPLICIT = "60"
NOAPTEA = ("doarme", "treaz")
NOAPTEA_IMPLICIT = "doarme"

# ---------------------------------------------------------------- drawings

_m = L.masca
GOL = L.GOL
OCHI = _m("abfg")            # open eye: top square
OCHI_MARE = _m("abcdef")     # big eye (surprised): entire outline
INCHIS = _m("g")             # closed eye: middle line
SOMN = _m("d")               # sleepy eye: bottom line
JOS = _m("cdeg")             # looking down: bottom square
VESEL = _m("ceg")            # happy eye: "n" arc
LITERA_Z = _m("abdeg")       # "z" for sleep
ZAMBET_ST = _m("abdefg")     # left eye with left corner and half mouth
ZAMBET_DR = _m("abcdfg")     # right eye with half mouth and right corner
GURA_ST = _m("adef")         # big mouth: left edge
GURA_DINTI = _m("adg")       # big mouth: lips and teeth
GURA_DR = _m("abcd")         # big mouth: right edge
ROTIRE = (_m("a"), _m("b"), _m("g"), _m("f"))  # a segment rotating in the top square (dizziness)

F_DESCHISI = (GOL, OCHI, OCHI, GOL)
F_INCHISI = (GOL, INCHIS, INCHIS, GOL)
F_MARI = (GOL, OCHI_MARE, OCHI_MARE, GOL)
F_JOS = (GOL, JOS, JOS, GOL)
F_VESELI = (GOL, VESEL, VESEL, GOL)
F_STANGA = (OCHI, OCHI, GOL, GOL)
F_DREAPTA = (GOL, GOL, OCHI, OCHI)
F_CU_OCHIUL = (GOL, INCHIS, OCHI, GOL)
F_ZAMBET = (GOL, ZAMBET_ST, ZAMBET_DR, GOL)
F_RAS = (GURA_ST, GURA_DINTI, GURA_DINTI, GURA_DR)
F_CASCAT = (GOL, GURA_ST, GURA_DR, GOL)
F_TRIST = (VESEL, INCHIS, INCHIS, VESEL)
F_SOMN = (GOL, SOMN, SOMN, GOL)
F_SOMN_Z = (GOL, SOMN, SOMN, LITERA_Z)


class Expresie(object):
	"""An expression: id, name, when it appears, frames (each WIDTH masks), their durations in ms, and the frame
	that shows it best in a small drawing (`fata`)."""
	__slots__ = ("id", "nume", "cand", "cadre", "durate", "fata")

	def __init__(self, id_, nume, cand, pasi, fata=0):
		self.id = id_
		self.nume = nume
		self.cand = cand
		self.cadre = [list(c) for c, _ms in pasi]
		self.durate = [int(ms) for _c, ms in pasi]
		self.fata = fata

	def durata(self):
		"""Expression seconds, from the first frame until the display returns."""
		return sum(self.durate) / 1000.0


def _rotire(ori, ms):
	pasi = []
	for _i in range(ori):
		for s in ROTIRE:
			pasi.append(((GOL, s, s, GOL), ms))
	return pasi


EXPRESII = [
	Expresie("clipit", N_("Clipește"), N_("La întâmplare"), [
		(F_DESCHISI, 800), (F_INCHISI, 250), (F_DESCHISI, 1000), (F_INCHISI, 250), (F_DESCHISI, 500)]),
	Expresie("priveste", N_("Se uită în jur"), N_("La întâmplare"), [
		(F_DESCHISI, 600), (F_STANGA, 800), (F_DESCHISI, 350), (F_DREAPTA, 800), (F_DESCHISI, 500), (F_INCHISI, 250),
		(F_DESCHISI, 500)], fata=1),
	Expresie("zambeste", N_("Zâmbește"), N_("La întâmplare și după o înregistrare reușită"), [
		(F_DESCHISI, 500), (F_ZAMBET, 1800), (F_VESELI, 700)], fata=1),
	Expresie("rade", N_("Râde"), N_("La întâmplare"), [
		(F_VESELI, 500), (F_RAS, 350), (F_ZAMBET, 350), (F_RAS, 350), (F_ZAMBET, 350), (F_RAS, 350), (F_VESELI, 600)],
		fata=1),
	Expresie("se_mira", N_("Se miră"), N_("La schimbarea canalului"), [
		(F_DESCHISI, 300), (F_MARI, 1400), (F_INCHISI, 250), (F_MARI, 500), (F_DESCHISI, 500)], fata=1),
	Expresie("face_cu_ochiul", N_("Face cu ochiul"), N_("Când pornește o înregistrare"), [
		(F_DESCHISI, 500), (F_CU_OCHIUL, 500), (F_DESCHISI, 400), (F_ZAMBET, 900)], fata=1),
	Expresie("cauta_semnalul", N_("Caută semnalul"), N_("Când se pierde semnalul"), [
		(F_STANGA, 400), (F_DREAPTA, 400), (F_STANGA, 400), (F_DREAPTA, 400), (F_JOS, 900), (F_TRIST, 900),
		(F_JOS, 500)], fata=5),
	Expresie("ameteste", N_("Amețește"), N_("La o eroare sau la o înregistrare eșuată"),
		_rotire(2, 350) + [(F_JOS, 600), (F_TRIST, 900), (F_JOS, 400)], fata=9),
	# the frames here are the example (eyes go from low to high volume); at the event, expresieVolum() is performed
	Expresie("urmareste_volumul", N_("Urmărește volumul"), N_("La schimbarea volumului"), [
		((JOS, JOS, GOL, GOL), 600), (F_STANGA, 500), (F_DESCHISI, 500), (F_DREAPTA, 500),
		((GOL, GOL, OCHI_MARE, OCHI_MARE), 900), (F_DESCHISI, 600)], fata=3),
	Expresie("inchide_ochii", N_("Închide ochii"), N_("Când oprești sunetul"), [
		(F_DESCHISI, 300), (F_INCHISI, 1600), (F_DESCHISI, 400)], fata=1),
	Expresie("se_trezeste", N_("Se trezește"), N_("La pornire, la ieșirea din așteptare, dimineața"), [
		(F_SOMN, 600), (F_INCHISI, 400), (F_DESCHISI, 300), (F_INCHISI, 250), (F_DESCHISI, 500), (F_STANGA, 500),
		(F_DREAPTA, 500), (F_DESCHISI, 400), (F_VESELI, 600)], fata=8),
	Expresie("adoarme", N_("Adoarme"), N_("La intrarea în așteptare"), [
		(F_DESCHISI, 500), (F_INCHISI, 400), (F_DESCHISI, 300), (F_INCHISI, 600), (F_SOMN, 800), (F_SOMN_Z, 900)],
		fata=5),
	Expresie("casca", N_("Cască"), N_("Când începe noaptea"), [
		(F_DESCHISI, 400), (F_INCHISI, 300), (F_CASCAT, 1300), (F_INCHISI, 400), (F_SOMN, 700), (F_SOMN_Z, 800)],
		fata=2),
	Expresie("doarme", N_("Doarme"), N_("La întâmplare, în așteptare"), [
		(F_SOMN, 1000), (F_SOMN_Z, 900), (F_SOMN, 700), (F_SOMN_Z, 900)], fata=1),
]

DUPA_ID = dict((e.id, e) for e in EXPRESII)

# random expressions and how often each comes out (weight)
LA_INTAMPLARE = (("clipit", 5), ("priveste", 3), ("zambeste", 2), ("rade", 1))
IN_ASTEPTARE = (("doarme", 1),)

# event -> its expression; volume is made from value (expresieVolum)
EVENIMENTE = {
	"pornire": "se_trezeste",
	"iesire_asteptare": "se_trezeste",
	"dimineata": "se_trezeste",
	"asteptare": "adoarme",
	"noapte": "casca",
	"canal": "se_mira",
	"semnal": "cauta_semnalul",
	"eroare": "ameteste",
	"rec": "face_cu_ochiul",
	"rec_gata": "zambeste",
	"rec_esuat": "ameteste",
	"volum": "urmareste_volumul",
	"mut": "inchide_ochii",
}
# how long an event waits before expression (volume: until button press stops)
AMANARE = {"volum": VOLUM_LINISTE_S}


def expresie(id_):
	return DUPA_ID.get(id_)


def ochiVolum(volum):
	"""Eyes (WIDTH masks) positioned by volume: low on the left for low volume, big on the right for high volume."""
	try:
		v = int(volum)
	except (TypeError, ValueError):
		v = 50
	if v < 20:
		return [JOS, JOS, GOL, GOL]
	if v < 40:
		return list(F_STANGA)
	if v < 60:
		return list(F_DESCHISI)
	if v < 80:
		return list(F_DREAPTA)
	return [GOL, GOL, OCHI_MARE, OCHI_MARE]


def expresieVolum(volum):
	""""Follow volume" for a value: eyes at volume position, a blink there, then a little more."""
	ochi = ochiVolum(volum)
	inchisi = [INCHIS if m != GOL else GOL for m in ochi]
	baza = DUPA_ID["urmareste_volumul"]
	return Expresie(baza.id, baza.nume, baza.cand, [(ochi, 1500), (inchisi, 250), (ochi, 500)])


def expresieLaEveniment(nume, valoare=None):
	"""Event expression (Expression) or None."""
	id_ = EVENIMENTE.get(nume)
	if id_ is None:
		return None
	if id_ == "urmareste_volumul":
		return expresieVolum(valoare)
	return DUPA_ID.get(id_)


def desen(e):
	"""Drawing (HdsAfisajDate.Desen) of an expression: frames one after another, only once."""
	return D.Desen(e.cadre, e.durate)


def ritmSecunde(ritm):
	try:
		return max(0, int(ritm))
	except (TypeError, ValueError):
		return int(RITM_IMPLICIT)


# ---------------------------------------------------------------- scheduling

class Stare(object):
	"""What the display engine knows at a step, for Character: a short message is on the display (busy), an expression is on
	the display, standby (and whether the display is off during it), night, a previewed list, and since when it can be written
	to again (last write + CADRU_MINIM_S)."""
	__slots__ = ("ocupat", "inExpresie", "inAsteptare", "stins", "noapte", "previzualizare", "scrieDe")

	def __init__(self, ocupat=False, inExpresie=False, inAsteptare=False, stins=False, noapte=False,
			previzualizare=False, scrieDe=0.0):
		self.ocupat = ocupat
		self.inExpresie = inExpresie
		self.inAsteptare = inAsteptare
		self.stins = stins
		self.noapte = noapte
		self.previzualizare = previzualizare
		self.scrieDe = scrieDe


class Personaj(object):
	"""Which expression starts and when: an event's expression (only one waiting, the latest one) and the next random
	one. Writes nothing: the display engine shows the expression returned by step()."""

	def __init__(self, aleator=None):
		self.rnd = aleator or random.Random()
		self.pornit = False
		self.ritm = ritmSecunde(RITM_IMPLICIT)
		self.doarmeNoaptea = True
		self.urmatoarea = None      # when the random expression arrives
		self.asteapta = None        # (Expression, not before, until, the event)
		self.noaptea = None         # at night at the previous step ("night" and "morning" events)
		self.ultima = None          # id of the last started expression

	def seteaza(self, pornit, ritm, noaptea, acum):
		"""Settings (from config, at boot and after each save). A changed rhythm or a mode turned on
		now restarts the count."""
		ritm = ritmSecunde(ritm)
		schimbat = (bool(pornit), ritm) != (self.pornit, self.ritm)
		self.pornit = bool(pornit)
		self.ritm = ritm
		self.doarmeNoaptea = noaptea != "treaz"
		if not self.pornit:
			self.urmatoarea = None
			self.asteapta = None
			self.noaptea = None
		elif schimbat or self.urmatoarea is None:
			self._programeaza(acum)

	def _programeaza(self, acum, dupa=None):
		"""Next random expression: between half the rhythm and the current rhythm (and at least PAUZA_MINIMA_S after `dupa`,
		the end of the expression that is just starting)."""
		if not self.pornit or self.ritm <= 0:
			self.urmatoarea = None
			return
		t = acum + self.rnd.uniform(self.ritm * 0.5, float(self.ritm))
		if dupa is not None:
			t = max(t, dupa + PAUZA_MINIMA_S)
		self.urmatoarea = t

	def eveniment(self, nume, acum, valoare=None):
		"""An event with an expression: it waits to be shown (instead of the one that was waiting). True if it was set."""
		if not self.pornit:
			return False
		e = expresieLaEveniment(nume, valoare)
		if e is None:
			return False
		de_la = acum + AMANARE.get(nume, 0.0)
		self.asteapta = (e, de_la, de_la + ASTEAPTA_S, nume)
		return True

	def _doarme(self, noapte):
		return noapte and self.doarmeNoaptea

	def _alege(self, ponderi):
		total = sum(p for _i, p in ponderi)
		x = self.rnd.uniform(0, total)
		for id_, p in ponderi:
			x -= p
			if x <= 0:
				return DUPA_ID[id_]
		return DUPA_ID[ponderi[-1][0]]

	def _porneste(self, e, acum):
		self.ultima = e.id
		self._programeaza(acum, acum + e.durata())
		return e

	def pas(self, acum, s):
		"""The expression to start now (Expression) or None. `s` is State."""
		if not self.pornit:
			return None
		if self.noaptea is None:
			self.noaptea = s.noapte
		elif s.noapte != self.noaptea:
			self.noaptea = s.noapte
			self.eveniment("noapte" if s.noapte else "dimineata", acum)
		if self.asteapta is not None:
			e, de_la, pana, nume = self.asteapta
			if acum > pana + TOLERANTA_S or s.stins or (self._doarme(s.noapte) and nume != "noapte"):
				self.asteapta = None
			elif acum + TOLERANTA_S >= de_la and not s.ocupat and acum + TOLERANTA_S >= s.scrieDe:
				self.asteapta = None
				return self._porneste(e, acum)
			else:
				return None         # event expression takes precedence over the random one
		if self.urmatoarea is None:
			self._programeaza(acum)
			return None
		if acum + TOLERANTA_S < self.urmatoarea or s.ocupat or s.inExpresie or acum + TOLERANTA_S < s.scrieDe:
			return None
		if self._doarme(s.noapte) or s.previzualizare or s.stins:
			self._programeaza(acum)
			return None
		return self._porneste(self._alege(IN_ASTEPTARE if s.inAsteptare else LA_INTAMPLARE), acum)

	def cand(self, acum, s):
		"""When the engine must be woken up for the next expression, or None (nothing to wait for; while a short message
		is on the display, the engine wakes up at its end anyway). Never a past moment while the display is busy."""
		if not self.pornit or s.ocupat:
			return None
		if self.asteapta is not None:
			return max(self.asteapta[1], s.scrieDe, acum)
		if self.urmatoarea is not None and not s.inExpresie:
			return max(self.urmatoarea, s.scrieDe, acum)
		return None


# ---------------------------------------------------------------- texts (screen and web page)

TITLU = N_("Personaj")
SETARI = (
	("personaj", N_("Personajul pe afișaj")),
	("personaj_ritm", N_("Expresii la întâmplare")),
	("personaj_noaptea", N_("Noaptea")),
)
NOTA_GRUPA = N_("Doi ochi și o gură din segmentele afișajului: clipesc, se uită în jur, zâmbesc. Apar la "
	"evenimente și, pe lângă ele, la întâmplare.")
DETALIU_PORNIT = N_("Pornit: %s")
DETALIU_OPRIT = N_("Oprit. Îl pornești din primul rând.")
NOTA_SETARE = N_("OK alege valoarea. Se aplică după salvare.")
NOTA_RITM = N_("Pe lângă expresiile de la evenimente. OK alege valoarea; se aplică după salvare.")
NOTA_NOAPTEA = N_("Noaptea e cea din Setări: „Noaptea începe” și „Noaptea se termină”. Se aplică după salvare.")
APARE = N_("Apare: %s")
NOTA_EXPRESIE = N_("OK o arată acum pe afișaj, o dată.")
TEXT_ACUM = N_("Personajul (%s)")
ARATA = N_("Afișajul arată acum: %s.")

# web page labels: __P_<KEY>__ in the page
ETICHETE_WEB = {
	"TITLU": TITLU,
	"PORNIT": SETARI[0][1],
	"RITM": SETARI[1][1],
	"NOAPTEA": SETARI[2][1],
	"NOTA": NOTA_GRUPA,
	"EXPRESII": N_("Expresiile: alegi una și o vezi aici și pe afișaj"),
	"NOTA_NOAPTEA": NOTA_NOAPTEA,
}


def alegeriPornit():
	return [("oprit", _("Oprit")), ("pornit", _("Pornit"))]


def alegeriRitm():
	return [("30", _("Des, de două ori pe minut")), ("60", _("O dată pe minut")), ("300", _("La câteva minute")),
		("900", _("Rar, cam la un sfert de oră")), ("0", _("Numai la evenimente"))]


def alegeriNoaptea():
	return [("doarme", _("Doarme, fără expresii")), ("treaz", _("Rămâne treaz"))]


ALEGERI = {"personaj": alegeriPornit, "personaj_ritm": alegeriRitm, "personaj_noaptea": alegeriNoaptea}
VALORI = {"personaj": PORNIT, "personaj_ritm": RITMURI, "personaj_noaptea": NOAPTEA}
IMPLICIT = {"personaj": PORNIT_IMPLICIT, "personaj_ritm": RITM_IMPLICIT, "personaj_noaptea": NOAPTEA_IMPLICIT}


def titlu():
	return _(TITLU)


def etichetaSetare(cheie):
	return _(dict(SETARI).get(cheie, cheie))


def textSetare(cheie, valoare):
	"""The value of a setting, as translated text ("" if no value)."""
	if valoare is None:
		return u""
	fn = ALEGERI.get(cheie)
	return dict(fn()).get(valoare, valoare) if fn is not None else valoare


def notaSetare(cheie):
	if cheie == "personaj_ritm":
		return _(NOTA_RITM)
	if cheie == "personaj_noaptea":
		return _(NOTA_NOAPTEA)
	return _(NOTA_SETARE)


def notaGrupa():
	return _(NOTA_GRUPA)


def detaliuGrupa(setari):
	"""Mode status in a row: "On: Once a minute" or "Off..."."""
	if (setari or {}).get("personaj") != "pornit":
		return _(DETALIU_OPRIT)
	return _(DETALIU_PORNIT) % textSetare("personaj_ritm", setari.get("personaj_ritm"))


def nume(e):
	return _(e.nume)


def cand(e):
	"""When the expression appears (its row on the screen and web page)."""
	return _(e.cand)


def textCand(e):
	"""When the expression appears, with "Appears:" before it (top detail of the screen)."""
	return _(APARE) % _(e.cand)


def notaExpresie():
	return _(NOTA_EXPRESIE)


def textAcum(id_):
	"""What the display shows when an expression is on it (screen and web page)."""
	e = DUPA_ID.get(id_)
	return _(TEXT_ACUM) % (_(e.nume) if e is not None else id_)


def textArata(e):
	return _(ARATA) % _(e.nume)


def pentruWeb():
	"""Expressions for the web page: id, name, when it appears, the drawing (frames and durations), and the small drawing frame."""
	return [{"id": e.id, "nume": _(e.nume), "cand": cand(e), "fata": e.fata,
		"desen": {"cadre": [list(c) for c in e.cadre], "durate": list(e.durate), "bucla": False}} for e in EXPRESII]
