# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTraducereTexte - translation of texts from teletext and HbbTV pages, via the subtitle translation
# service (Components/HdsTraducereSubtitrari.py: same service chain, same keys, same translation language,
# menu language by default), with the guide translation engine (Components/HdsTraducereEpg.TraducatorEpg: memory
# in RAM and on external media, single request thread, fallback to reserves, counter, thread wake-up enigma2).
#
# TWO INSTANCES, each with its own gate, memory, file, and counter:
#   "teletext" setting "Translate teletext" (config.hds_traducere.teletext): pages shown by Screens/HdsTeletext.py, via
#               Components/HdsTraducereTeletext.py; memory <media>/hdsatelit/traducere-teletext.json "hbbtv"
#   setting "Translate HbbTV" (config.hds_traducere.hbbtv): visible texts of HbbTV pages, sent by the script in
#               the page (Plugins/Extensions/HdsNavigator/hds-hbbtv.js) to
#               HdsWebControl/traducere_hbbtv_web.py; memory <media>/hdsatelit/traducere-hbbtv.json
# Both disabled by default: each request consumes the service quota. Like "Translate EPG", it works even when subtitle
# translation is disabled; without a service with complete fields (key), nothing starts and the text remains original.
#
# REQUESTS: translations(texts) requests all missing texts at once (a teletext page, a batch of HbbTV nodes), in a single
# queue: with who given (teletext screen), what the same who requested before and hasn't left yet (previous page, browsed
# quickly) is not requested again. Text already in the target language (after all group texts, limbaProbabila), without
# letters, or returned unchanged by the service is not requested again. Without network or on error: service waits, switches
# to reserve, text remains original; nothing on screen, error in counter.
#
# API: instance(type), active(type), poartaDeschisa(type), translations(type, texts, who=None, request=True) -> (list, state),
#   state(type), setariSchimbate(element=None), ascultaSchimbarile(function)

from __future__ import absolute_import

import weakref

from Components import HdsTraducereSubtitrari as T
from Components import HdsTraducereEpg as E

FELURI = ("teletext", "hbbtv")
SETARE = {"teletext": "teletext", "hbbtv": "hbbtv"}
FISIER = {"teletext": "traducere-teletext.json", "hbbtv": "traducere-hbbtv.json"}
ETICHETA = {"teletext": "teletextului", "hbbtv": "HbbTV"}
MAX_TEXTE = 400               # texts of a call (a teletext page has at most a few dozen)
COADA = {"teletext": 120, "hbbtv": 400}     # texts that can wait for a thread (HbbTV pages have many)

STARE_TRADUS, STARE_LUCRU, STARE_OPRIT, STARE_DEJA = E.STARE_TRADUS, E.STARE_LUCRU, E.STARE_OPRIT, E.STARE_DEJA


def _jurnal(text):
	print("[HdsTraducereTexte] %s" % text)


def _element(s, fel):
	try:
		return getattr(s, SETARE[fel])
	except (KeyError, AttributeError):
		return None


def poartaDeschisa(fel, s=None):
	"""type setting ("teletext" or "hbbtv") is enabled"""
	try:
		e = _element(s or T.initConfig(), fel)
		return bool(e is not None and e.value)
	except Exception:
		return False


class TraducatorTexte(E.TraducatorEpg):
	"""TraducatorEpg with gate, memory file, and text type of teletext or HbbTV"""

	def __init__(self, fel, **kw):
		if fel not in FELURI:
			raise ValueError(fel)
		self.FEL = fel
		self.NUME_FISIER = FISIER[fel]
		self.ETICHETA = ETICHETA[fel]
		self.MAX_COADA = COADA[fel]
		E.TraducatorEpg.__init__(self, **kw)

	def _poartaDeschisa(self, bara=False):
		return poartaDeschisa(self.FEL)

	def _esteComutator(self, element):
		if element is None:
			return False
		try:
			return element is _element(T.initConfig(), self.FEL)
		except Exception:
			return False

	def traduceri(self, texte, cine=None, cere=True):
		"""texts (a page, a batch of nodes) -> (list, status). list[i]: translation of text i from memory, the text itself
		when it has nothing to translate (no letters, already in target language, returned unchanged), None when not
		yet. status: STARE_TRADUS (all ready, at least one changed), STARE_LUCRU (some missing: they left for translation,
		if requested), STARE_DEJA (nothing to change), STARE_OPRIT (setting off or no complete service: list = texts)."""
		texte = list(texte)[:MAX_TEXTE]
		if not texte:
			return [], STARE_DEJA
		lant = self._lantAcum()
		if not lant:
			return list(texte), STARE_OPRIT
		self._incarcaDisc()
		tinta = lant[0]["tinta"]
		norm = [E.normalizeaza(t).replace(u"\n", u" ") for t in texte]
		tot = u" ".join(n for n in norm if n)
		if not E.areLitere(tot):
			return list(texte), STARE_DEJA
		if E.limbaProbabila(tot) == tinta:
			if tot not in self._deja and len(self._deja) < 5000:
				self._deja.add(tot)
				self.contor["deja_in_limba"] += 1
			return list(texte), STARE_DEJA
		rez = []
		lipsa = []
		schimbat = False
		for t, n in zip(texte, norm):
			if not n or not E.areLitere(n):
				rez.append(t)
				continue
			traduse = []
			lipseste = False
			for b, dupa in E.bucati(n):
				v = self._dinMemorie(lant, tinta, E.amprenta(b))
				if v is None:
					lipseste = True
					if b not in lipsa:
						lipsa.append(b)
				else:
					traduse.append((v or b) + dupa)
			if lipseste:
				rez.append(None)
				continue
			r = u"".join(traduse).strip()
			if r != n:
				schimbat = True
				rez.append(r)
			else:
				rez.append(t)
		if cine is not None:
			self._afisori[id(cine)] = cine
		if lipsa:
			if cere and not self._asteaptaDiscul():		# while reading the file, texts may be there
				self._lant_fir = lant
				self._cere(lipsa, tinta, cine, inlocuieste=cine is not None)
			return rez, STARE_LUCRU
		return rez, (STARE_TRADUS if schimbat else STARE_DEJA)

	def stare(self):
		"""like the guide, with enabled = setting of this type"""
		st = E.TraducatorEpg.stare(self)
		for k in ("bara", "bara_activ", "traducere_pornita"):
			st.pop(k, None)
		st["fel"] = self.FEL
		st["pornit"] = poartaDeschisa(self.FEL)
		return st


_INSTANTE = {}
_ASCULTATORI = []


def instanta(fel):
	t = _INSTANTE.get(fel)
	if t is None:
		t = _INSTANTE[fel] = TraducatorTexte(fel)
	return t


def activ(fel):
	"""setting enabled and a service with complete fields"""
	try:
		return instanta(fel).activ()
	except Exception:
		return False


def traduceri(fel, texte, cine=None, cere=True):
	"""like TraducatorTexte.translations; do not discard (on an error: texts, STARE_OPRIT)"""
	try:
		return instanta(fel).traduceri(texte, cine, cere)
	except Exception as e:
		_jurnal("traduceri %s: %s" % (fel, e.__class__.__name__))
		return list(texte), STARE_OPRIT


def stare(fel):
	return instanta(fel).stare()


def ascultaSchimbarile(functie):
	"""function(element) called on any translation setting changed (laid-out teletext pages are cleared, HbbTV application
	receives new setting); a method is weakly referenced (its object can be garbage collected)"""
	try:
		ref = weakref.WeakMethod(functie)
	except TypeError:
		ref = (lambda f: (lambda: f))(functie)
	for r in _ASCULTATORI:
		if r() == functie:
			return
	_ASCULTATORI.append(ref)


def setariSchimbate(element=None):
	"""from HdsTraducereSubtitrari._onChanged: chain is recalculated; a switch redraws what was translated"""
	for t in list(_INSTANTE.values()):
		try:
			t.setariSchimbate(element)
		except Exception as e:
			_jurnal("setarile %s: %s" % (t.FEL, e.__class__.__name__))
	for r in list(_ASCULTATORI):
		f = r()
		if f is None:
			_ASCULTATORI.remove(r)
			continue
		try:
			f(element)
		except Exception as e:
			_jurnal("schimbarea setarilor: %s" % e.__class__.__name__)
