# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HDMI log and limited recovery after connection. Only reads run in the background.

Enigma2 clock takes complete batches, without waiting. A blocked batch produces no other
threads. Settings and navigation are touched only on the Enigma2 thread.

PASSING THROUGH FULL HD (1180 error, Viper 4K V20 with LG TV, 05.11.2026): after turning on the TV, the text was blurry at
4K, although the values exposed by the driver seemed good, and it became clear only after Full HD and back 4K from the menu.
Writing the same mode changes nothing in the driver (measured on 23.09.2026: SetformatInTime unchanged at the same
format). That is why, at an HDMI connection with the chosen mode 4K, the guard does once what the human did: writes the Full
HD mode of the same frequency (VideoOutput.hdmiCycleMode), waits until disp1 shows it (at least CICLU_MIN_S, for the channel started
by the write to provide the image, STB9; at most CICLU_MAX_S) and returns
to the chosen mode, without saving anything. The same limits (live channel, no recording, standby, scan; at most three per
hour, at 60 s). The return happens anyway (even if standby or a recording came in the meantime), only the setting must be
the same; a shutdown of enigma2 in the middle leaves nothing: at startup, the saved mode is applied.
"""
import re
import time

from Components import HdsJurnal, HdsStareOsd

try:
	_
except NameError:
	from gettext import gettext as _

PAUZA_S = 5
STABILIZARE_S = 2.0
PROBA_MAX_S = 2.0
LIMITA_ORA = 3
DISTANTA_S = 60.0
CICLU_MAX_S = 8.0
# STB9 (0.8.0, Octagon SF8008): the return to the chosen mode comes at the earliest at CICLU_MIN_S after writing Full
# HD. Each write starts the channel again; if the second one comes before the first one provides an image (in the field at
# 0,9 s, the first image on SF8008 comes at 1,5-2,7 s), the decoder remains with the video PTS stuck: black screen with
# sound until reboot (hds-zap.log "no image ... video PTS stuck", after waking from standby, when the TV turns on).
CICLU_MIN_S = 4.0

_ultimMod = [None]
_paza = [None]
_control = [None]
_sesiune = [None]


def textMod(valori, ok, atins):
	parti = []
	for k in sorted(valori):
		v = valori[k]
		if v in (None, ""):
			continue
		parti.append("%s=%s" % (k, _("da") if v is True else (_("nu") if v is False else v)))
	rez = _("primit") if ok else (_("modul refuzat de driver") if atins is False else _("o setare refuzată de driver"))
	return _("aplicat %s | %s") % (" ".join(parti) if parti else "-", rez)


def textModJurnal(valori, ok, atins):
	"""Diagnostic from raw values, independent of interface language."""
	parti = []
	for k in sorted(valori):
		v = valori[k]
		if v in (None, ""):
			continue
		parti.append("%s=%s" % (k, "da" if v is True else ("nu" if v is False else v)))
	rez = "primit" if ok else ("modul refuzat de driver" if atins is False else "o setare refuzată de driver")
	return "aplicat %s | %s" % (" ".join(parti) if parti else "-", rez)


def _motivContext(context, implicit):
	# Old context does not expose the raw cause. We do not reconstruct the cause from translation.
	return context.get("motiv_jurnal") or implicit


def modAplicat(valori, ok, atins):
	try:
		text = textModJurnal(valori or {}, ok, atins)
		if text != _ultimMod[0]:
			_ultimMod[0] = text
			(HdsJurnal.info if ok else HdsJurnal.avert)("hdmi", "mod", text)
		pornestePaza()
	except Exception:
		pass


def leagaSesiune(sesiune):
	_sesiune[0] = sesiune


def _context():
	from Components import VideoOutput as V
	return V.hdmiRecoveryContext(getattr(_sesiune[0], "nav", None), sesiune=_sesiune[0])


def _reaplica(context, mod=None, inapoi=False):
	from Components import VideoOutput as V
	return V.reapplyHdmi(getattr(_sesiune[0], "nav", None), asteptat=context, sesiune=_sesiune[0], mod=mod, inapoi=inapoi)


def _jurnal(nivel, modul, text):
	(HdsJurnal.info if nivel == "info" else HdsJurnal.avert)("hdmi", modul, text)


def _format(text):
	"""Effective format from disp1 or an Enigma2 name, without confusing 50 with 60 Hz."""
	from Components.HdsHdmiDate import mod_tv
	t = (text or "").split("/", 1)[0].strip()
	m = re.fullmatch(r"(\d+)\s*[*xX]\s*(\d+)_([0-9]+)", t)
	if m:
		return int(m[1]), int(m[2]), "p", int(m[3])
	return mod_tv(t)


def N_(text):
	"""Catalog marker; diagnostic keeps the source message."""
	return text


def _compara(proba, context):
	"""Coherence of exposed fields; does not constitute a measurement of TV clarity."""
	if proba.get("backend") == "amhdmitx":
		# This backend measures the effective mode, not proc rates or GP0 geometry.
		if not proba.get("proaspat") or not proba.get("complet") or proba.get("tranzitie"):
			return None, N_("stare incompletă sau deconectată")
		mod = _format(proba.get("disp"))
		asteptate = {_format(m) for m in context.get("moduri_asteptate", (context.get("mod"),))}
		if mod is None or None in asteptate or not asteptate:
			return None, N_("formatul nu se poate compara")
		if mod not in asteptate:
			return False, N_("formatul efectiv diferă de cel ales")
		return True, N_("starea expusă este coerentă")
	for nod, ales in context.get("rate_asteptate", {}).items():
		valoare = (proba.get("moduri") or {}).get(nod)
		if not valoare:
			return None, N_("fișierele de rată nu se pot verifica")
		if valoare != ales:
			return False, N_("fișierele de rată diferă de setarea aleasă")
	mod = _format(proba.get("disp"))
	asteptate = {_format(m) for m in context.get("moduri_asteptate", (context.get("mod"),))}
	if mod is None or None in asteptate or not asteptate:
		return None, N_("formatul nu se poate compara")
	if mod not in asteptate:
		return False, N_("formatul efectiv diferă de cel ales")
	gp0 = proba.get("gp0")
	if gp0 is None:
		return None, N_("geometria GP0 lipsește")
	if tuple(gp0) != (0, 0, mod[0], mod[1]):
		return False, N_("geometria GP0 diferă de ieșirea aleasă")
	# 4:2:2 exists in clear capture. 4:2:0 is not alone proof of defect.
	culoare = (proba.get("out_color") or "").upper().replace(" ", "")
	if culoare not in ("RGB", "RGB444", "YCBCR444", "YCBCR422"):
		return None, N_("claritatea nu se poate deduce din culoarea raportată")
	tmds = (proba.get("tmds") or "").upper().replace(" ", "")
	if not tmds.startswith("HDMI"):
		return None, N_("starea TMDS nu se poate compara")
	if mod[1] >= 2160 and mod[3] >= 50 and not tmds.startswith("HDMI2"):
		return None, N_("legătura 4K este încă neconfirmată")
	return True, N_("starea expusă este coerentă")


def compara(proba, context):
	"""Result for display keeps the translation."""
	bun, motiv = _compara(proba, context)
	return bun, _(motiv)


def _stareAmhdmi(proba):
	"""Compare reported values, ignoring raw driver formatting and timestamps."""
	audio = proba.get("sunet") or {}
	return (proba.get("backend"), proba.get("conectat"), proba.get("disp"),
		proba.get("cheie_conectare"), proba.get("complet"), proba.get("tranzitie"),
		proba.get("vic"), proba.get("out_color"), proba.get("adancime"),
		audio.get("format"), audio.get("canale"), audio.get("frecventa"), audio.get("activ"))


class Paza:
	def __init__(self, cititor=None, context=None, reaplica=None, jurnal=None, ceas=None):
		self.cititor = cititor if cititor is not None else HdsStareOsd.Cititor()
		self.context = context or _context
		self.reaplica = reaplica or _reaplica
		self.jurnal = jurnal or _jurnal
		self.ceas = ceas or time.monotonic
		self.anterioara = None
		self.asteptare = None
		self.dupa = None
		self.incercari = []
		self.ecouPana = 0.0
		self.identificator = 0
		self.lentSpus = False
		self.necunoscutSpus = False
		self.ciclu = None  # (start, identifier, context, Full HD mode) while the pass-through waits for the driver
		self.ultimaProaspata = None  # (time, sample) last fresh sample, for pass-through

	def _contextSigur(self):
		try:
			return self.context()
		except Exception:
			return {"permis": False, "motiv_jurnal": "starea receptorului nu se poate verifica"}

	def _stare(self, proba, faza, identificator=None):
		context = self._contextSigur()
		self.jurnal("info", "stare-osd", "id=%s faza=%s ales=%s după_canal=%s %s" % (
			self.identificator if identificator is None else identificator, faza, context.get("mod") or "-",
			"da" if context.get("rate_by_channel") else "nu", HdsStareOsd.textJurnal(proba)))

	def _decizie(self, text):
		self.jurnal("info", "reaplicare", "id=%d %s" % (self.identificator, text))

	def _proaspata(self, proba, acum):
		inceput, sfarsit = proba.get("inceput"), proba.get("sfarsit")
		return bool(proba.get("proaspat") and inceput is not None and sfarsit is not None
			and 0 <= sfarsit - inceput <= PROBA_MAX_S and 0 <= acum - inceput <= PROBA_MAX_S)

	def primeste(self, proba):
		acum = self.ceas()
		if not isinstance(proba, dict):
			self.asteptare = None
			self.anterioara = None
			return
		proaspata = self._proaspata(proba, acum)
		proba = dict(proba, proaspat=proaspata)
		if proba.get("backend") == "amhdmitx":
			self.ciclu = None  # no cycle left from another source is executed on this backend
		HdsStareOsd.actualizeaza(proba)
		if not proaspata:
			if not self.lentSpus:
				self._stare(proba, "citire-veche")
			self.lentSpus = True
			self.asteptare = None
			self.anterioara = None
			if self.dupa is not None:
				self._stare(proba, "după-reaplicare-citire-veche", self.dupa[1])
				self.dupa = None
			return
		self.lentSpus = False
		self.ultimaProaspata = (acum, proba)
		conectat = proba.get("conectat")
		if conectat is None:
			self.asteptare = None
			self.anterioara = None
			if not self.necunoscutSpus:
				self._stare(proba, "conectare-necunoscută")
			self.necunoscutSpus = True
			if self.dupa is not None:
				self._stare(proba, "după-reaplicare-stare-necunoscută", self.dupa[1])
				self.dupa = None
			return
		self.necunoscutSpus = False
		veche = self.anterioara
		self.anterioara = proba
		if proba.get("backend") == "amhdmitx":
			# Output configuration can change without a hotplug. Never reapply on this backend.
			self.asteptare = None
			self.dupa = None
			if veche is None or _stareAmhdmi(veche) != _stareAmhdmi(proba):
				self._stare(proba, "referință" if veche is None else "schimbare")
			return
		if veche is None:
			self._stare(proba, "referință")
			return
		evenimente = proba.get("evenimente", {})
		anterioare = veche.get("evenimente", {})
		reset = any(k in anterioare and v < anterioare[k] for k, v in evenimente.items())
		contor = not reset and any(k in anterioare and evenimente.get(k, 0) > anterioare[k]
			for k in ("HPD", "RsenCon"))
		front = conectat and (veche.get("conectat") is False or
			(veche.get("rsen") is False and proba.get("rsen") is True) or contor)
		if not conectat:
			if veche.get("conectat"):
				self._stare(proba, "deconectare")
			self.asteptare = None
		if front:
			self.identificator += 1
			self._stare(proba, "conectare")
			self.asteptare = None
			if acum < self.ecouPana:
				self._decizie("fereastră de protecție după reaplicare; numai diagnostic")
			else:
				context = self._contextSigur()
				if context.get("permis"):
					self.asteptare = (acum, context.get("identitate"))
				else:
					self._decizie(_motivContext(context, "recuperare oprită pentru protejarea redării; cauza brută indisponibilă"))
		# After re-application we read a new batch; its edges do not rearm recovery.
		if self.dupa is not None and proba["inceput"] >= self.dupa[0] + STABILIZARE_S:
			inceputDupa, identificator, tinta = self.dupa
			self._stare(proba, "după-reaplicare", identificator)
			bun, motiv = _compara(proba, tinta)
			self.jurnal("info", "reaplicare", "id=%d verificare=%s; claritatea necesită probă vizuală" % (
				identificator, motiv if conectat and proba.get("complet") else "stare incompletă sau deconectată"))
			self.dupa = None
		if self.asteptare is None or proba["inceput"] - self.asteptare[0] < STABILIZARE_S:
			return
		inceputAsteptare, identitate = self.asteptare
		self.asteptare = None  # consumed before any write, including refusal or exception
		self._stare(proba, "înainte-reaplicare")
		context = self._contextSigur()
		if context.get("identitate") != identitate:
			self._decizie("setarea video s-a schimbat; încercare anulată")
			return
		if not proba.get("msp") or not proba.get("complet") or proba.get("rsen") is False:
			self._decizie("probă incompletă; fără reaplicare")
			return
		if any(not (proba.get("moduri") or {}).get(nod) for nod in context.get("rate_asteptate", {})):
			self._decizie("fișierele de rată nu se pot verifica; fără reaplicare")
			return
		mod = _format(context.get("mod"))
		if mod is None or mod[1] != 2160:
			self._decizie("modul ales nu este 4K; fără reaplicare")
			return
		if not context.get("permis"):
			self._decizie(_motivContext(context, "recuperare amânată pentru protejarea redării; cauza brută indisponibilă"))
			return
		bun, motiv = _compara(proba, context)
		intermediar = context.get("intermediar")
		# 1180: exposed state may seem coherent even with blurry text, so at 4K we pass through Full HD anyway
		if bun is True and not intermediar:
			self._decizie("%s; fără reaplicare" % motiv)
			return
		self.incercari = [t for t in self.incercari if 0 <= acum - t < 3600]
		if len(self.incercari) >= LIMITA_ORA or (self.incercari and acum - self.incercari[-1] < DISTANTA_S):
			self._decizie("limită de protecție: cel mult trei încercări pe oră, la minimum 60 s")
			return
		self.incercari.append(acum)
		self.ecouPana = acum + DISTANTA_S
		if intermediar:
			try:
				rezultat = self.reaplica(context, intermediar) or {}
			except Exception:
				rezultat = {}
			if rezultat.get("scris"):
				self.ciclu = (acum, self.identificator, context, intermediar)
				self._decizie("motiv=%s; trec prin %s și înapoi, ca din meniu (restart_cerut=%s)" % (
					motiv, intermediar, "da" if rezultat.get("restart_cerut") else "nu"))
				return
			# Full HD not done (perhaps half-written): selected mode is written again, as a return
			self._decizie("trecerea prin %s nu s-a scris; scriu din nou modul ales" % intermediar)
		self.dupa = (acum, self.identificator, context)
		try:
			rezultat = self.reaplica(context, None, bool(intermediar)) or {}
		except Exception:
			rezultat = {}
		self._decizie("motiv=%s scris=%s restart_cerut=%s; aștept proba efectivă" % (
			motiv, "da" if rezultat.get("scris") else "nu",
			"da" if rezultat.get("restart_cerut") else "nu"))

	def urmeazaCiclu(self, fortat=False):
		"""Return to the chosen mode: when disp1 shows the Full HD mode (the driver applied it), after CICLU_MAX_S or
		`fortat` (an error in the guard); except for `fortat`, at the earliest at CICLU_MIN_S (STB9). Nothing remains on
		Full HD."""
		if self.ciclu is None:
			return
		inceput, identificator, tinta, intermediar = self.ciclu
		acum = self.ceas()
		ajuns = False
		ultima = self.ultimaProaspata
		if ultima is not None and ultima[0] > inceput:
			mod, dorit = _format(ultima[1].get("disp")), _format(intermediar)
			ajuns = mod is not None and dorit is not None and mod[1] == dorit[1]
		if not fortat and acum - inceput < CICLU_MIN_S:
			return
		if not (ajuns or fortat or acum - inceput >= CICLU_MAX_S):
			return
		self.ciclu = None
		self.dupa = (acum, identificator, tinta)
		try:
			rezultat = self.reaplica(tinta, None, True) or {}
		except Exception:
			rezultat = {}
		self.jurnal("info", "reaplicare", "id=%d înapoi pe %s după %.1f s (%s %s) scris=%s restart_cerut=%s; aștept proba efectivă" % (
			identificator, tinta.get("mod") or "-", max(0.0, acum - inceput), intermediar,
			"arătat de driver" if ajuns else "neconfirmat", "da" if rezultat.get("scris") else "nu",
			"da" if rezultat.get("restart_cerut") else "nu"))

	def pas(self):
		proba = self.cititor.preia()
		if proba is not None:
			self.primeste(proba)
		self.urmeazaCiclu()
		if proba is not None and not self.asteptare and not self.dupa and not self.ciclu:
			return PAUZA_S * 1000
		expirat = self.cititor.expirat(self.ceas())
		if expirat:
			self.asteptare = None
			self.anterioara = None
			if not self.lentSpus:
				self.jurnal("avert", "stare-osd", "citire HDMI întârziată; fără reaplicare și fără alt fir de citire")
				diagnostic = getattr(self.cititor, 'diagnostic', None)
				if diagnostic is not None:
					self.jurnal("info", "stare-osd", "citire întârziată: %s" % diagnostic(self.ceas()))
				self.lentSpus = True
			if self.dupa is not None:
				veche = HdsStareOsd.ultima() or {}
				veche["proaspat"] = False
				self._stare(veche, "după-reaplicare-citire-indisponibilă", self.dupa[1])
				self.dupa = None
		self.cititor.porneste()
		return PAUZA_S * 1000 if expirat else 200


def _verifica():
	control = _control[0]
	if control is None:
		return
	interval = PAUZA_S * 1000
	try:
		interval = control.pas()
	except Exception:
		control.asteptare = None
		control.dupa = None
		control.anterioara = None
		try:
			control.urmeazaCiclu(fortat=True)
			control.dupa = None
		except Exception:
			control.ciclu = None
		try:
			_jurnal("avert", "stare-osd", "paza HDMI nu a putut prelua proba; următoarea verificare rămâne programată")
		except Exception:
			pass
	finally:
		_paza[0].start(interval, True)


def pornestePaza():
	if _paza[0] is not None:
		return
	try:
		from enigma import eTimer
	except ImportError:
		_paza[0] = False
		return
	_control[0] = Paza()
	t = eTimer()
	t.callback.append(_verifica)
	_paza[0] = t
	_verifica()
