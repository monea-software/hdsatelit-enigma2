# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Startup settings and last choice, without importing optional engines.

Construction and all calls to services/widgets remain on the Enigma2 loop.
Byte preparation can be done by Tools.HdsImportPregatit; no Python modules
or SWIG code are executed here on a background worker.
"""
_partiale = []
_legaturi = []
_preferinte = []
_gata_traducere = False
_curenta = None


def sectiune(nume):
	from Components.config import config, ConfigSubsection, ConfigYesNo, ConfigOnOff
	s = getattr(config, nume, None)
	if s is None:
		s = ConfigSubsection()
		setattr(config, nume, s)
	if not hasattr(s, "pornit"):
		s.pornit = (ConfigOnOff if nume == "hds_vorbire" else ConfigYesNo)(default=False)
		_partiale.append(s)
	if nume == "hds_vorbire" and not hasattr(s, "intai_postul"):
		s.intai_postul = ConfigYesNo(default=True)
	if nume == "hds_traducere":
		for camp, implicit in (("epg", False), ("epg_lista", False), ("bara", True), ("teletext", False),
				("hbbtv", False), ("dvb", True)):
			if not hasattr(s, camp):
				setattr(s, camp, ConfigYesNo(default=implicit))
	return s


class _TraducereLaCerere(object):
	def __getattr__(self, nume):
		from Components import HdsTraducereSubtitrari
		return getattr(HdsTraducereSubtitrari, nume)


traducereLaCerere = _TraducereLaCerere()


def incompleta(s):
	return any(x is s for x in _partiale)


def completata(s):
	_partiale[:] = [x for x in _partiale if x is not s]
	for leg in tuple(_legaturi):
		leg.urmareste(s)


def urmarestePreferinte(callback):
	if callback not in _preferinte:
		_preferinte.append(callback)


def _anuntaPreferinte():
	for callback in tuple(_preferinte):
		try:
			callback()
		except Exception as e:
			print("[HdsPistePornire] preferinte: %s" % type(e).__name__)


def traducerePregatita():
	import sys
	t = sys.modules.get("Components.HdsTraducereSubtitrari")
	return _gata_traducere or bool(t is not None and getattr(t, "_URMARIT", [False])[0])


def leagaAfisaj():
	# SubtitleDisplay can exist before the bar or in multiple players.
	sectiune("hds_traducere")
	sectiune("hds_vorbire")


def cereVorbire(owner):
	leg = getattr(owner, "hdsPistePornire", None)
	if leg is not None:
		return leg.vorbireAcum()
	return getattr(owner, "hdsVorbire", None)


class Legatura(object):
	"""A single pending request, replaced by the most recent state."""
	PAUZE = (500, 2000, 8000)

	def __init__(self, owner):
		global _curenta
		from enigma import eTimer
		from Components.config import config
		self.owner = owner
		self.inchisa = self.suspendata = False
		self.generatie = 0
		self.cerere = None
		self.pista = None
		self.canal = self._canal()
		self.incercari = 0
		self.aplicata = None
		self.ultima_pista = None
		self.notificari = []
		self.ocr = self.traducere = None
		self.timer = eTimer()
		self.timer.callback.append(self._pasSigur)
		self.urmareste(sectiune("hds_traducere"))
		self.urmareste(sectiune("hds_vorbire"))
		self.urmareste(getattr(config, "subtitles", None))
		config.misc.standbyCounter.addNotifier(self._standby, initial_call=False)
		owner.onClose.append(self.inchide)
		_legaturi.append(self)
		_curenta = self
		self.cere()

	def _canal(self):
		ref = self.owner.session.nav.getCurrentlyPlayingServiceReference()
		return ref.toString() if ref is not None else None

	def urmareste(self, s):
		if s is None or self.inchisa:
			return
		for element in s.dict().values():
			if any(x is element for x in self.notificari):
				continue
			if callable(getattr(element, "addNotifier", None)):
				element.addNotifier(self._setari, initial_call=False)
				self.notificari.append(element)

	def _dorite(self):
		from Components.config import config
		trad = sectiune("hds_traducere")
		t = any(getattr(trad, c).value for c in ("pornit", "epg", "teletext", "hbbtv"))
		v = bool(sectiune("hds_vorbire").pornit.value)
		s = getattr(config, "subtitles", None)
		e = getattr(s, "hds_marire_dvb", None)
		o = getattr(e, "value", None) == "ocr" or v or (trad.pornit.value and trad.dvb.value)
		return t, v, o

	def _anuleaza(self):
		self.generatie += 1
		self.timer.stop()
		self.cerere = None
		self.incercari = 0
		self.aplicata = None
		self.ultima_pista = None

	def _setari(self, element=None):
		if self.inchisa:
			return
		self._anuleaza()
		if _curenta is self and not self._dorite()[1]:
			v = getattr(self.owner, "hdsVorbire", None)
			if v is not None:
				v.restauraNativa()
				v.suspenda()
		self.cere()
		t = sectiune("hds_traducere")
		if (element is t.pornit or element is getattr(t, "limba", None)) and (
				not self._dorite()[0] or traducerePregatita()):
			_anuntaPreferinte()

	def cere(self, intarziere=1):
		if self.inchisa or self.suspendata or _curenta is not self:
			return
		if any(self._dorite()):
			if self.aplicata == (self.generatie, self.canal, self._dorite()):
				return
			self.cerere = (self.generatie, self.canal)
			self.timer.start(intarziere, True)
		else:
			# No imports and no periodic clock when options are off.
			self._opresteMotoare()

	def serviciuActualizat(self):
		global _curenta
		if self.inchisa:
			return
		import sys
		p = sys.modules.get("Components.HdsPisteLimbi")
		activ = p.infobarActiv(self.owner.session) if p is not None else None
		if activ is not None and activ is not self.owner:
			return
		standby = sys.modules.get("Screens.Standby")
		if standby is not None and getattr(standby, "inStandby", False):
			return
		_curenta = self
		canal = self._canal()
		if canal != self.canal or self.suspendata:
			self._anuleaza()
			self.pista = None
			self.canal = canal
			self.suspendata = False
		self.cere()

	def pistaAleasa(self, pista):
		# A delayed page cannot resume standby or take over another player.
		# Only the active service event lifts the suspension.
		if self.inchisa or self.suspendata or _curenta is not self or self._canal() != self.canal:
			return
		self.pista = tuple(pista) if pista else None
		self._publicaPista()
		self.cere()

	def pistaOprita(self):
		self.pista = None
		self._publicaPista()

	def _publicaPista(self):
		try:
			self._trimitePista()
		except Exception as e:
			print("[HdsPistePornire] pista: %s" % type(e).__name__)

	def _trimitePista(self):
		# Stopping a track does not import anything. The OCR module transmits to the translation as well.
		if _curenta is not self or self.ultima_pista == (self.generatie, self.canal, self.pista):
			return
		if self.ocr is not None:
			if self.pista is None:
				self.ocr.pistaOprita()
			else:
				self.ocr.pistaAleasa(self.pista)
		elif self.traducere is not None:
			if self.pista is None:
				self.traducere.pistaOprita()
			else:
				self.traducere.pistaAleasa(self.pista)
		else:
			return
		self.ultima_pista = (self.generatie, self.canal, self.pista)

	def _pasSigur(self):
		try:
			self._pas()
		except Exception as e:
			print("[HdsPistePornire] pregatire: %s" % type(e).__name__)
			if self.incercari < len(self.PAUZE):
				pauza = self.PAUZE[self.incercari]
				self.incercari += 1
				self.cere(pauza)

	def _valida(self, cerere):
		return (not self.inchisa and not self.suspendata and _curenta is self and cerere is not None and
			cerere == (self.generatie, self._canal()))

	def _pas(self):
		global _gata_traducere
		cerere = self.cerere
		self.cerere = None
		if not self._valida(cerere):
			return
		t, v, o = self._dorite()
		if not (t or v or o):
			return
		if t or v:
			from Components import HdsTraducereSubtitrari as T
			T.initConfig()
			if not self._valida(cerere):
				return
			self.traducere = T
			T.legaNucleul()
			_gata_traducere = True
		if o:
			from Components import HdsOcrSubtitrari as O
			if not self._valida(cerere):
				return
			self.ocr = O
			O.urmaresteOprirea()
			O.legaNucleul()
		if v and self._valida(cerere):
			self.vorbireAcum()
		if not self._valida(cerere):
			return
		self.urmareste(sectiune("hds_traducere"))
		self.urmareste(sectiune("hds_vorbire"))
		self._publicaPista()
		self.aplicata = (self.generatie, self.canal, self._dorite())
		self.incercari = 0
		_anuntaPreferinte()

	def vorbireAcum(self):
		if self.inchisa or self.suspendata or _curenta is not self:
			return None
		v = getattr(self.owner, "hdsVorbire", None)
		if v is None:
			from Components.HdsVorbireTV import Legatura as Vorbire
			v = Vorbire(self.owner)
			self.owner.hdsVorbire = v
		return v

	def _opresteMotoare(self):
		if _curenta is not self:
			return
		for motor, metode in ((self.ocr, ("pistaOprita", "opreste")),
				(self.traducere, ("pistaOprita", "puneLegatura"))):
			if motor is not None:
				for nume in metode:
					try:
						getattr(motor, nume)()
					except Exception as e:
						print("[HdsPistePornire] oprire: %s" % type(e).__name__)

	def suspenda(self):
		self._anuleaza()
		self.suspendata = True
		self.pista = None
		v = getattr(self.owner, "hdsVorbire", None)
		if v is not None:
			v.suspenda()
		self._opresteMotoare()

	def _standby(self, element=None):
		self.suspenda()

	def inchide(self):
		global _curenta
		if self.inchisa:
			return
		self.suspenda()
		self.inchisa = True
		from Components.config import config
		config.misc.standbyCounter.removeNotifier(self._standby)
		for element in self.notificari:
			element.removeNotifier(self._setari)
		self.notificari = []
		if self in _legaturi:
			_legaturi.remove(self)
		if _curenta is self:
			_curenta = _legaturi[-1] if _legaturi else None
		self.timer.callback.remove(self._pasSigur)
