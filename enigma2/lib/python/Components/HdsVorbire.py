# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Passive audio copies, bounded queues, recognition and the shared translation engine.
import base64
import json
import queue
import re
import shutil
import subprocess
import struct
import threading
import time
import weakref
import array
import math
import os
from collections import deque

BUCATA_S = 3.2
# The first request needs speech context, but no gap from a previous request.
PRIMA_AUDIO_S = 2.0
SUPRAPUNERE_S = 0.4
MAX_FEREASTRA_S = 6.4
MAX_AUDIO = 2 * 1024 * 1024
MAX_VARSTA = 9.0
TERMEN = 3.0
# PRP2112A (Eduard 21.12 10:15): with whole sentences on screen the sound goes in longer windows, cut at the quietest
# point of their last FRAZE_CAUTA_S (no overlap between them, nothing recognised twice), written down in the spoken
# language with the end of the previous window as context; the sentences are made by HdsPropozitii and translated whole.
FRAZE_PAS_S = 5.5
FRAZE_CAUTA_S = 2.5
FRAZE_MAX_VARSTA = 21.0
FRAZE_TERMEN = 6.0
FRAZE_LINISTE_S = 1.2	# a silence this long at the cut: what was said is complete
FRAZE_CONTEXT = 160	# letters of the previous window sent as context
FRAZE_FARA_CADRE_S = 16.0	# no new window for this long: the sound is not readable (usual windows: FARA_CADRE_S)
FARA_CADRE_S = 10.0
COPIE_LIPSA_FRAZE_S = 20	# a live stream gives its sound in bursts, one segment of 5-10 s at a time (YouTube live, 21.12)
GOL_MAX_S = 3.0		# a longer hole in the copy of a film is a jump
MAX_COPIE = 512 * 1024	# one burst of the player's copy
PRAG_LINISTE = 45		# mean level (of 32768) under which a whole window has no speech
# Flash can take 12.4 s. Only a fresh chunk sent to this model gets
# extra time, counted once from capture even if the request is retried.
TERMEN_GEMINI_FLASH = 15.0
# AS461 (SF8008, 05.12): Gemini (gemini-3.5-flash-lite) answered a 6.4 s chunk correctly in 4.4-4.8 s, 2.7-3.3 s with
# thinkingLevel minimal, so the 3 s limit cut every request ("did not answer in time"). Only Gemini waits longer, never
# past the age of the chunk (Anulare.ramas); Groq keeps TERMEN.
TERMEN_GEMINI = 8.0
# Allow the measured 4.8 s response before reserving time for another service.
# The transport still caps every attempt at the remaining audio lifetime.
MIN_TERMEN_GEMINI = 5.0
# Smallest gap between two request STARTS to one service after a success: the free tiers allow about 20 (Groq) and
# 15 (Gemini) requests a minute. Counted from the start, one chunk every BUCATA_S keeps up whatever the latency up to
# BUCATA_S; counted from the end (until 05.12) 3-5 s + 4.1 s was more than a chunk and the next chunk was thrown away.
PAS_SERVICIU = {"groq": 3.05, "gemini": 4.1, "grok": 3.05, "nvidia": 2.1}
_ritm_cereri = {}
_ritm_zavor = threading.Lock()
SERVICII = ("groq", "gemini", "nvidia", "grok")
_lucratori = weakref.WeakSet()
_modele_oprite = {}	# serviciu -> model turned off in the user's account (Groq 403 model_permission_blocked_org)
_epoca_modele = [0]	# +1 when the settings or keys change: the receiver tells about a model again
_fara_gandire = set()	# Gemini models that refused thinkingConfig (HTTP 400): sent without it from then on
_alegere_nativa = False
_cheie_asteptata = 0	# monotonic time until which a key check started from the web page may still save a key
# VRB0712A: a service that answers "quota" (HTTP 429, or its own quota error) PRAG_COTA times in a row, with no
# recognition between, pauses speech by itself: the reader closes its demux filter and nothing is sent until the pause
# ends. Each pause in a row is longer (PAUZE_COTA_S); a daily limit pauses until it resets. Kept here, not in the worker:
# a worker lives only as long as one channel, so every zap asked again (ZGEMMA H8.2H Plus .132, 07.12: 429 every
# 30-40 s on each channel). A settings or key change ends the pause (setariSchimbate).
PRAG_COTA = 3
PAUZE_COTA_S = (600.0, 1800.0, 3600.0)
# Every recognition service with a key held by a quota answer longer than COTA_LUNGA_S (a daily limit: Gemini until
# midnight Pacific time; the per-minute waits are at most MAX_ASTEPTARE_SCURTA_S = 120 s) pauses speech at once, until the
# first one is free again: one quota answer is enough there (.132, 07.12: one 429, then the reader kept its filter open
# for hours without sending anything).
COTA_LUNGA_S = 150.0
_cota = {"la_rand": 0, "pauze": 0, "pana": 0.0, "serviciu": ""}


# VOR1112C: Gemini models tried for speech, in order (the quota is counted per model); the configured one goes first.
MODELE_GEMINI_VOCE = ("gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-flash-latest", "gemini-3.5-flash")
_cota_model = {}	# temporary holds, by model for availability or (key fingerprint, model) for quota
_cota_zi = {}		# (key fingerprint, model) -> monotonic deadline, shared across channels
# DUB1912A (19.12): a Gemini model that answers 503 (overloaded) is skipped this long for speech; it was 120 s, and with
# all four models overloaded once, speech heard nothing for two minutes.
PAUZA_MODEL_503_S = 20.0
# DUB1912A (19.12, Viper canary 0.8.1, "recognition failed: services [], None" after a success): three transient or bad
# answers in a row (503, timeout, network, text in the source language, no candidate) made the shared translator hold
# the only keyed service PAUZA_S = 300 s, and every chunk was thrown away meanwhile. For speech such a failure holds the
# service at most this long (two chunks); quota, key, address and a model turned off in the account keep their waits.
PAUZA_RECUNOASTERE_S = 6.0


def modelGeminiLiber(model, acum, numai_liber=False):
	"""The first Gemini speech model not held by a model-wide answer, the configured one first; with numai_liber None
	when all the others are held, else the configured model. Kept for the voice commands (HdsMicrofonMotor, MIC1612A),
	which hold a model by its name in _cota_model; the subtitle chain uses _cuModeleGemini (FAE1612I)."""
	ordine = [model] + [m for m in MODELE_GEMINI_VOCE if m != model]
	for m in ordine:
		if m != model or not numai_liber:
			if _cota_model.get(m, 0) <= acum:
				return m
	return None if numai_liber else model


def cotaZilnica(acum=None):
	"""End of the first active daily speech quota, even if a backup is working."""
	if not _cota_zi:
		return 0
	acum = time.monotonic() if acum is None else acum
	return min((t for t in _cota_zi.copy().values() if t > acum), default=0)


def cotaGemini(amprente, acum=None):
	"""PRP2112A: end of the daily limit of Gemini for speech, only when every model of every key is held by it (a model that
	still works: 0, nothing to tell)"""
	acum = time.monotonic() if acum is None else acum
	pana = []
	for a in amprente:
		t = [_cota_zi.get((a, m), 0) for m in MODELE_GEMINI_VOCE]
		if min(t) <= acum:
			return 0
		pana.append(min(t))
	return min(pana) if pana else 0


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def confidentialitate():
	return _t("Subtitrarea postului are prioritate. Local, sunetul rămâne pe receptor sau în rețeaua ta. Dacă recunoașterea locală nu e gata sau e prea lentă, folosesc internetul. Online, trimit sunetul direct serviciului, cu cheia ta. Dacă ai ales același serviciu pentru ascultare și traducerea subtitrărilor și ai cheie Groq, încerc întâi Groq pentru ascultare. Sunetul nu se păstrează și nu trece prin serverele HD Satelit.")


def drumMeniu():
	"""Where the speech subtitle screen (with the QR code) is on the receiver, in the menu language."""
	return " > ".join(_t(p) for p in ("Menu", "Settings", "Audio & Sound Tracks", "Subtitrări din vorbire"))


def textOprireCanal():
	return _t("Pentru oprire pe acest canal, alege Fără subtitrări din lista de subtitrări.")


def textLipsaCheie():
	text = _t("Subtitrări din vorbire: lipsește cheia. Scanează codul din %s și lipește cheia.") % drumMeniu()
	if not initConfig().pornit.value:
		return text + "\n" + textOprireCanal()
	return text + "\n" + _t("Sau alege Subtitrări din vorbire = %s și salvează.") % _t("off")


def cheiPuse():
	"""{serviciu: True/False} from the key store (never the key); {} when it cannot be read."""
	try:
		d = _traducere().chei().stare()
	except Exception:
		return {}
	return dict((x, bool(d.get("openai")) and _traducere().numeServiciu("openai") == "Grok (xAI)"
		if x == "grok" else bool(d.get(x))) for x in SERVICII)


def initConfig():
	from Components.config import config, ConfigSubsection, ConfigOnOff, ConfigSelection, ConfigYesNo
	if not hasattr(config, "hds_vorbire"):
		config.hds_vorbire = ConfigSubsection()
	s = config.hds_vorbire
	if not hasattr(s, "pornit"):
		s.pornit = ConfigOnOff(default=False)
	if not hasattr(s, "numai_alese"):
		s.numai_alese = ConfigYesNo(default=False)
	if not hasattr(s, "intai_postul"):
		s.intai_postul = ConfigYesNo(default=True)
	if not hasattr(s, "serviciu"):
		from Components.HdsLimbiTraducere import LIMBI_TINTA
		s.serviciu = ConfigSelection(default="groq", choices=[("gemini", "Gemini"), ("groq", "Groq"), ("nvidia", "NVIDIA"), ("grok", "Grok (xAI)")])
		s.limba = ConfigSelection(default="meniu", choices=[("meniu", _t("Limba meniului"))] +
			[(c, _t(n)) for c, n in LIMBI_TINTA])
	try:
		s.recunoastere
	except (AttributeError, KeyError):
		from Components import HdsVorbireLocala as L
		# PRP2112A: automatic = the receiver itself for the languages it knows (~2 s after each sentence), the internet for
		# the others and while the model is not ready; where the processor cannot, only the internet and the home computer
		local = [] if L.potrivire() else [("automat", _t("Automat, după limba canalului")), ("receptor", _t("Pe receptor"))]
		s.recunoastere = ConfigSelection(default="automat" if local else "internet", choices=local + [
			("internet", _t("Pe internet")), ("casa", _t("Pe calculatorul din casă"))])
		from Components.HdsLimbiTraducere import LIMBI_TINTA
		nume = dict(LIMBI_TINTA)
		s.limba_vorbirii = ConfigSelection(default="pista", choices=[("pista", _t("Limba pistei audio"))] + [
			(c, _t(nume[c])) for c in ("ro", "en", "de") + tuple(sorted(x for x in L.LIMBI if x not in ("en", "de"))) if c in nume])
	return s


def _traducere():
	from Components import HdsTraducereSubtitrari
	return HdsTraducereSubtitrari


def configuratieGrok(T):
	c = dict(T.configuratia(serviciu="openai", cheile={}, legaturi={}))
	# Reuse only the key bound to xAI, never a key for another compatible server.
	c.update(serviciu="grok", adresa="https://api.x.ai/v1", model="grok-voice-transcribe-2.0")
	return c


def _configuratie(T, s):
	# TRS1912A: the translation chain also lists every other service that only needs its key (filled by Date from the
	# key store); those still without a key are skipped by Motor._lant and laPagina.
	ordine = [s.serviciu.value] + [x for x in SERVICII if x != s.serviciu.value]
	def lant():
		# evaluated last, in the same order as before (tinta first)
		try:
			return T.lantul(cheile={}, legaturi={}, candidati=True)
		except TypeError:
			# a translation module without the TRS1912A chain (an older one, or a stand-in)
			return T.lantul(cheile={}, legaturi={})
	return {"tinta": T.limbaMeniului() if s.limba.value == "meniu" else s.limba.value,
		"traducere_pornita": getattr(getattr(T.initConfig(), "pornit", None), "value", False),
		"unde": getattr(getattr(s, "recunoastere", None), "value", "internet"),
		"limba_audio": getattr(getattr(s, "limba_vorbirii", None), "value", "pista"),
		"recunoastere": [configuratieGrok(T) if x == "grok" else T.configuratia(serviciu=x, cheile={}, legaturi={}) for x in ordine],
		"traducere": lant()}


class _ConfiguratieMemorata:
	def __init__(self):
		self.radacini = None
		self.elemente = []
		self.cfg = None
		self.versiune = 0
		self.texte = []
		self.valori_texte = None

	def invalideaza(self, *args):
		self.versiune += 1
		self.cfg = None

	def _dezleaga(self):
		for element in self.elemente:
			element.removeNotifier(self.invalideaza)
		self.elemente = []
		self.texte = []
		self.valori_texte = None
		self.radacini = None
		self.invalideaza()

	def citeste(self, T, s, radacini):
		if self.radacini != radacini:
			from Components.config import ConfigText
			self._dezleaga()
			elemente = list(s.dict().values()) + list(radacini[1].dict().values()) + [radacini[2]]
			# A caller without ConfigElement keeps the direct path.
			if any(not callable(getattr(e, "addNotifier", None)) or
					not callable(getattr(e, "removeNotifier", None)) for e in elemente):
				return _configuratie(T, s)
			for element in elemente:
				element.addNotifier(self.invalideaza, initial_call=False)
				self.elemente.append(element)
			self.texte = [e for e in elemente if isinstance(e, ConfigText)]
			self.radacini = radacini
		# ConfigText.setValue does not call changed(); including assignment from
		# web or load/cancel must be observed at the next step.
		valori_texte = tuple(e.value for e in self.texte)
		if valori_texte != self.valori_texte:
			self.invalideaza()
			self.valori_texte = valori_texte
		cfg = self.cfg
		if cfg is None:
			versiune = self.versiune
			cfg = _configuratie(T, s)
			if versiune == self.versiune and valori_texte == tuple(e.value for e in self.texte):
				self.cfg = cfg
		# The caller can add the movie or change the received copy.
		return {"tinta": cfg["tinta"], "unde": cfg["unde"], "limba_audio": cfg["limba_audio"],
			"traducere_pornita": cfg["traducere_pornita"],
			"recunoastere": [dict(c) for c in cfg["recunoastere"]],
			"traducere": [dict(c) for c in cfg["traducere"]]}


_configMemorata = _ConfiguratieMemorata()


def configuratie():
	# Main loop: only ConfigElements, never the key store or channel files.
	T = _traducere()
	s = initConfig()
	try:
		from Components.config import config
		radacini = (s, T.initConfig(), config.osd.language)
		if not callable(getattr(s, "dict", None)) or not callable(getattr(radacini[1], "dict", None)):
			raise AttributeError("Configuratie fara sectiuni")
	except (AttributeError, KeyError):
		_configMemorata._dezleaga()
		return _configuratie(T, s)
	return _configMemorata.citeste(T, s, radacini)


def _separaCota(rec, principal):
	"""Prefer Groq only in the keyed speech snapshot, leaving the saved choices intact."""
	if not rec or not rec[0]["cheie"] or rec[0]["serviciu"] == "groq":
		return
	# Grok shares the OpenAI-compatible slot only for a key bound to xAI.
	serv = rec[0]["serviciu"]
	if principal["serviciu"] != ("openai" if serv == "grok" else serv) or principal["cheie"] != rec[0]["cheie"]:
		return
	for i, c in enumerate(rec):
		if c["serviciu"] == "groq" and c["cheie"]:
			c["separa_cota"] = True
			rec.insert(0, rec.pop(i))
			break


class Date(object):
	# One disk reader; only immutable plain copies cross the thread boundary.
	def __init__(self):
		self._copie = None
		self.cerere = None
		self.versiune = 0
		self.fir = None
		self.la = 0
		self.citita = -1
		self.depozit = self.memorie = None
		self._trezeste = threading.Event()
		self._ocupat = False

	@property
	def copie(self):
		c = self._copie
		return c[1] if c is not None and c[0] == self.versiune else None

	def invalideaza(self):
		self.versiune += 1
		self._copie = None

	def cere(self, cfg):
		if cfg != self.cerere:
			self.cerere = cfg
			self.invalideaza()
		if not self._ocupat and (self.citita != self.versiune or time.monotonic() - self.la >= 1):
			if self.fir is None or not self.fir.is_alive():
				from Tools.HdsFirFundal import FirFundal
				self.fir = FirFundal(target=self._buclaDate, name="HdsVorbireDisc")
				try:
					self.fir.start()
				except Exception:
					self.fir = None
					return self.copie
			self._ocupat = True
			self._trezeste.set()
		return self.copie

	def _buclaDate(self):
		while True:
			self._trezeste.wait()
			self._trezeste.clear()
			try:
				self._lucru()
			finally:
				self._ocupat = False

	def _lucru(self):
		from Components import HdsPisteLimbi as P
		T = _traducere()
		v, cfg = self.versiune, self.cerere
		try:
			if self.depozit is None:
				self.depozit = T.Chei()
			if self.memorie is None:
				self.memorie = P.MemorieAlegeri()
			toate, legaturi = self.depozit._citesteTot()
			rez = dict(cfg)
			for grupa in ("recunoastere", "traducere"):
				rez[grupa] = []
				for c in cfg[grupa]:
					c = dict(c)
					serv = c["serviciu"]
					chei = []
					depozit_serv = "openai" if serv == "grok" else serv
					for k in toate.get(depozit_serv, []):
						cheie, oprita = T.cheiePentru(depozit_serv, c.get("adresa", ""), {depozit_serv: k}, legaturi)
						if cheie:
							chei.append(cheie)
					c.update(cheie=chei[0] if chei else "", chei=chei)
					rez[grupa].append(c)
			lant = [dict(c, tinta=rez["tinta"]) for c in rez["traducere"]]
			rez["servicii_pregatite"] = frozenset(c["serviciu"] for c in lant if not T.ceLipseste(c))
			if cfg.get("traducere_pornita") and cfg["unde"] in ("internet", "automat") and lant and lant[0]["serviciu"] in rez["servicii_pregatite"]:
				_separaCota(rez["recunoastere"], lant[0])
			rez["mesaj_traducere"] = T.mesajConfigurareLipsa(lant[0], T.textCeMaiPoate(lant=lant)) \
				if lant and not rez["servicii_pregatite"] else ""
			rez["alegeri"] = self.memorie.toate()
			rez["canale_oprite"] = frozenset(T._citesteCanaleOprite())
			if cfg.get("film"):
				rez["cheie_film"] = None
				try:
					with open(cfg["film"] + ".meta", "rb") as f:
						rez["cheie_film"] = P.cheieDinReferinta(f.readline(4096).decode("utf-8", "replace").strip())
				except OSError:
					pass
			if v == self.versiune:
				self._copie = (v, rez)
		except Exception:
			if v == self.versiune:
				self._copie = None
		finally:
			self.la = time.monotonic()
			self.citita = v


_date = Date()


def modeleOprite():
	"""{serviciu: model} turned off in the user's account, as the worker saw it last (a copy)"""
	return dict(_modele_oprite)


def modelOpritAcum():
	"""(serviciu, model, alt) for the first service whose model is turned off in the account; alt = another
	recognition service with a key that listens meanwhile, or None. None when no model is off."""
	oprite = modeleOprite()
	if not oprite:
		return None
	serv = sorted(oprite)[0]
	cfg = _date.copie or {}
	alt = next((c["serviciu"] for c in cfg.get("recunoastere", []) if c.get("cheie") and c["serviciu"] not in oprite), None)
	return serv, oprite[serv], alt


def textAscultaAlt(alt):
	return _t("Până atunci ascult cu %s.") % _traducere().numeServiciu(alt) if alt else ""


def textModelOprit(serviciu, model, alt=None):
	"""what happened, the exact step and, when another service with a key still listens, who listens meanwhile"""
	T = _traducere()
	return " ".join(x for x in (T.textModelOprit(serviciu, model), T.textPasModel(serviciu, model), textAscultaAlt(alt)) if x)


def gandireGemini(model):
	"""thinkingConfig for a Gemini recognition request, or None. AS461 (05.12): gemini-3.5-flash-lite refuses
	thinkingBudget 0 (HTTP 400) and answers in 2.7-3.3 s with thinkingLevel minimal instead of 4.4-4.8 s. Models 3 and
	newer: minimal on flash, low on the others (minimal is a flash level); 2.5-flash: thinkingBudget 0, as the subtitle
	translator. A model that refused it once (gandireRefuzata) goes without."""
	m = str(model or "")
	if m in _fara_gandire:
		return None
	v = re.search(r"gemini-(\d+)", m)
	if v and int(v.group(1)) >= 3:
		return {"thinkingLevel": "minimal" if "flash" in m else "low"}
	if "2.5-flash" in m:
		return {"thinkingBudget": 0}
	return None


def gandireRefuzata(cod, raw):
	"""HTTP 400 about the thinking settings (the model does not know that level or budget)"""
	try:
		return cod == 400 and b"thinking" in bytes(raw[:4096]).lower()
	except (TypeError, ValueError):
		return False


def pauzaCota(acum=None):
	"""(seconds left, serviciu) while speech pauses by itself after repeated quota answers, else None"""
	acum = time.monotonic() if acum is None else acum
	if _cota["pana"] > acum:
		return _cota["pana"] - acum, _cota["serviciu"]
	return None


def notaCota(serviciu, eroare, acum=None, pe_zi=None, eliberare=None, termen_groq=False):
	"""One chain answered "quota" by every service (on the worker thread). True when it starts a pause (PRAG_COTA in a
	row). pe_zi: every service of the chain answered with its daily limit;
	None = as the error says. eliberare: seconds until the first of those services is free again (the worker knows it;
	without it, the reset of the provider). termen_groq: use that deadline even for a shorter rolling quota."""
	acum = time.monotonic() if acum is None else acum
	pe_zi = getattr(eroare, "pe_zi", False) if pe_zi is None else pe_zi
	_cota["la_rand"] += 1
	if _cota["la_rand"] < PRAG_COTA:
		return False
	durata = PAUZE_COTA_S[min(_cota["pauze"], len(PAUZE_COTA_S) - 1)]
	if termen_groq and eliberare is not None:
		# A rolling audio quota can refill before the generic repeated-error pause.
		durata = max(1.0, eliberare)
	elif pe_zi:
		try:
			durata = max(durata, float(eliberare if eliberare is not None else
				(_traducere().durataBlocarii(eroare, serviciu) or 0)))
		except Exception:
			pass
	_cota.update(la_rand=0, pauze=_cota["pauze"] + 1, pana=acum + durata, serviciu=serviciu)
	_jurnal("%s answered quota %d times in a row: speech paused for %.0f min (daily limit %s)" % (serviciu, PRAG_COTA,
		durata / 60.0, "yes" if pe_zi else "no"))
	return True


def notaCotaLunga(serviciu, secunde, acum=None):
	"""Every service with a key held by quota for `secunde` more (on the worker thread): speech pauses until then."""
	acum = time.monotonic() if acum is None else acum
	if _cota["pana"] < acum + secunde - 1:
		_cota.update(la_rand=0, pauze=_cota["pauze"] + 1, pana=acum + secunde, serviciu=serviciu)
		_jurnal("%s is held by its quota for %.0f min more: speech paused until then" % (serviciu, secunde / 60.0))


# AVA2112A (21.12: twenty minutes of paid sound went by in an afternoon while the free service was at its limit): a paid service
# that is only a reserve listens at most this long in a day; the count stays on the disk. The service chosen first has no such limit.
PLATITE = ("grok",)
REZERVA_ZI_S = 1200.0
REZERVA_SCRIE_S = 30.0		# written again after this much more sound, not at every request
CALE_REZERVA = "/etc/enigma2/hdsatelit/vorbire-rezerva.json"
_rezerva_azi = {"zi": "", "scris": 0.0, "secunde": {}}
_rezerva_lacat = threading.Lock()


def _ziuaDeAzi():
	return time.strftime("%Y-%m-%d")


def rezervaAzi(serv):
	"""seconds of sound sent today to a paid service"""
	with _rezerva_lacat:
		zi, r = _ziuaDeAzi(), _rezerva_azi
		if r["zi"] != zi:
			secunde = {}
			try:
				with open(CALE_REZERVA, encoding="utf-8") as f:
					d = json.load(f)
				if d.get("zi") == zi:
					secunde = {k: float(v) for k, v in d["secunde"].items()}
			except (OSError, ValueError, TypeError, KeyError, AttributeError):
				pass
			r.update(zi=zi, secunde=secunde, scris=sum(secunde.values()))
		return r["secunde"].get(serv, 0.0)


def noteazaRezerva(serv, secunde):
	total = rezervaAzi(serv) + secunde
	with _rezerva_lacat:
		r = _rezerva_azi
		r["secunde"][serv] = round(total, 1)
		if sum(r["secunde"].values()) - r["scris"] < REZERVA_SCRIE_S and total < REZERVA_ZI_S:
			return
		r["scris"] = sum(r["secunde"].values())
		try:
			os.makedirs(os.path.dirname(CALE_REZERVA), exist_ok=True)
			with open(CALE_REZERVA + ".nou", "w", encoding="utf-8") as f:
				json.dump({"zi": r["zi"], "secunde": r["secunde"]}, f)
			os.replace(CALE_REZERVA + ".nou", CALE_REZERVA)
		except OSError as e:
			_jurnal("the count of the paid reserve: %s" % e.__class__.__name__)


def rezervaTerminata(recunoastere):
	"""the paid reserve of this chain that listened as long as it may today, or \"\""""
	servicii = [c["serviciu"] for c in recunoastere if c.get("cheie")]
	return next((s for s in servicii[1:] if s in PLATITE and rezervaAzi(s) >= REZERVA_ZI_S), "")


def secundeSunet(date, fel):
	"""about how long this piece of sound is"""
	if fel == "wav" and len(date) > 44:
		return (len(date) - 44) / float(max(1, struct.unpack_from("<I", date, 28)[0]))
	if fel == "adts":
		i, n, rata = 0, 0, 48000
		while i + 7 <= len(date) and date[i] == 0xFF and date[i + 1] & 0xF0 == 0xF0:
			rata = (96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350)[min(12, date[i + 2] >> 2 & 15)]
			i += max(7, (date[i + 3] & 3) << 11 | date[i + 4] << 3 | date[i + 5] >> 5)
			n += 1
		if n:
			return n * 1024.0 / rata
	return len(date) / 16000.0		# 128 kb/s


def notaReusita():
	"""A recognition went through (also the test from the web page, which runs during a pause): no pause, no count."""
	_cota.update(la_rand=0, pauze=0, pana=0.0)


def setariSchimbate():
	_modele_oprite.clear()
	_cota_model.clear()
	_cota_zi.clear()
	_epoca_modele[0] += 1
	_date.invalideaza()
	# Safe from either thread: these are Python events and queues, not service objects. The workers stop first, so one
	# finishing its chain cannot put back the quota pause just cleared (they check their stop before noting it).
	for lucrator in list(_lucratori):
		lucrator.opreste()
	_cota.update(la_rand=0, pauze=0, pana=0.0, serviciu="")


def puneRitm(valoare):
	"""PRP2112A: whole sentences or at once (config.hds_traducere.ritm, the same row as in the translation settings)"""
	ritm = _traducere().initConfig().ritm
	if valoare not in [v for v, _nume in ritm.choices.choices]:
		return False
	if ritm.value != valoare:
		ritm.value = valoare
		ritm.save()
		from Components.config import configfile
		getattr(configfile, "saveInBackground", configfile.save)()
	return True


def ciorna():
	from Components.config import ConfigOnOff, ConfigSelection, ConfigYesNo
	from types import SimpleNamespace
	s = initConfig()
	ritm, sincron = _traducere().initConfig().ritm, _traducere().initConfig().sincron
	return SimpleNamespace(sincron=ConfigSelection(default=sincron.value, choices=list(sincron.choices.choices)), ritm=ConfigSelection(default=ritm.value, choices=list(ritm.choices.choices)), pornit=ConfigOnOff(default=s.pornit.value),
		numai_alese=ConfigYesNo(default=s.numai_alese.value),
		intai_postul=ConfigYesNo(default=s.intai_postul.value),
		serviciu=ConfigSelection(default=s.serviciu.value, choices=list(s.serviciu.choices.choices)),
		limba=ConfigSelection(default=s.limba.value, choices=list(s.limba.choices.choices)),
		recunoastere=ConfigSelection(default=s.recunoastere.value, choices=list(s.recunoastere.choices.choices)),
		limba_vorbirii=ConfigSelection(default=s.limba_vorbirii.value, choices=list(s.limba_vorbirii.choices.choices)))


_salvare = None


def scrieSetari(cale, valori, tranzactie=None):
	from Components.config import TranzactieSetari
	proprie = tranzactie is None
	try:
		t = tranzactie or TranzactieSetari()
	except RuntimeError:
		return False
	try:
		return t.ruleaza(_scrieSetari, cale, valori)
	finally:
		if proprie:
			t.inchide()


def _scrieSetari(cale, valori):
	# Worker only. Merge just our fields, preserve every unrelated byte, verify disk.
	from Components.config import _scrieSigur
	import os
	import tempfile
	temporar = None
	try:
		cale = os.path.realpath(cale)
		try:
			with open(cale, "rb") as f:
				vechi = f.read(8 * 1024 * 1024 + 1)
			st = os.stat(cale)
		except FileNotFoundError:
			vechi = b""
			st = None
		if len(vechi) > 8 * 1024 * 1024:
			return False
		prefix = b"config.hds_vorbire."
		randuri = [r for r in vechi.splitlines(keepends=True) if not any(r.startswith(prefix + k.encode("ascii") + b"=") for k in valori)]
		text = b"".join(randuri)
		if text and not text.endswith(b"\n"):
			text += b"\n"
		for k, v in valori.items():
			text += prefix + k.encode("ascii") + b"=" + (str(v) if isinstance(v, bool) else v).encode("utf-8") + b"\n"
		fd, temporar = tempfile.mkstemp(prefix=".hds-vorbire-", dir=os.path.dirname(cale))
		os.close(fd)
		if not _scrieSigur(temporar, text):
			return False
		with open(temporar, "rb") as f:
			if f.read(len(text) + 1) != text:
				return False
		if st is not None:
			os.chmod(temporar, st.st_mode & 0o7777)
			if hasattr(os, "chown"):
				os.chown(temporar, st.st_uid, st.st_gid)
		try:
			with open(cale, "rb") as f:
				acum = f.read(len(vechi) + 1)
		except FileNotFoundError:
			acum = b""
		if acum != vechi:
			return False
		os.replace(temporar, cale)
		if os.name == "posix":
			try:
				fd = os.open(os.path.dirname(cale), os.O_RDONLY)
				try:
					os.fsync(fd)
				finally:
					os.close(fd)
			except OSError:
				pass
		with open(cale, "rb") as f:
			return f.read(len(text) + 1) == text
	except (OSError, ValueError, UnicodeError):
		return False
	finally:
		if temporar:
			try:
				os.unlink(temporar)
			except OSError:
				pass


def salveaza(valori, canal=None, numai=False):
	"""numai: the speech alone on this channel (it was chosen over a station subtitle that has text)"""
	global _salvare
	if _salvare is not None:
		return False
	from Components.config import configfile, TranzactieSetari
	from enigma import eTimer
	try:
		tranzactie = TranzactieSetari()
	except RuntimeError:
		return False
	configfile._scris = None
	cale = configfile.CONFIG_FILE
	q = queue.Queue(1)
	valori = dict(valori)
	op = {"gata": False, "ok": False, "valori": valori, "canal": canal}
	_salvare = op
	def lucru():
		try:
			ok = scrieSetari(cale, valori, tranzactie)
			mem_ok = True
			if ok and canal:
				from Components import HdsPisteLimbi as P
				mem_ok = P.MemorieAlegeri().noteazaSubtitrare(canal, P.VORBIRE_NUMAI if numai else P.VORBIRE)
			q.put((ok, mem_ok))
		except Exception:
			q.put((False, False))
	fase = [False, True, True]
	def restul(cereri):
		try:
			tranzactie.termina(cereri)
			q.put((True, True))
		except Exception:
			q.put((False, True))
	def gata():
		global _salvare
		try:
			ok, mem_ok = q.get_nowait()
		except queue.Empty:
			return
		if fase[0]:
			fase[1] = fase[1] and ok
			ok, mem_ok = fase[1:]
		else:
			fase[:] = [True, ok, mem_ok]
		if ok and not op.get("aplicat"):
			op["aplicat"] = True
			s = initConfig()
			for k, v in valori.items():
				e = getattr(s, k)
				e.value = v
				e.save()
			setariSchimbate()
			if canal and mem_ok:
				from Components import HdsPisteLimbi as P
				v = getattr(P.infobarActiv(), "hdsVorbire", None)
				if v:
					v.anulat = None
			_traducere().puneLegatura()
		# Ordinary saves queued during the reservation use a fresh main-loop snapshot.
		cereri = tranzactie.preia()
		if cereri:
			try:
				threading.Thread(target=restul, args=(cereri,), name="HdsVorbireSalvare", daemon=True).start()
				return
			except Exception:
				# The values remain in config; report failure and allow a later save to retry.
				fase[1] = ok = False
		if not tranzactie.inchide():
			return
		configfile._scris = None
		timer.stop()
		op.update(gata=True, ok=ok and mem_ok)
		_salvare = None
		_ultimaSalvare.update(gata=True, ok=ok and mem_ok, mem_esec=ok and not mem_ok)
		timer.callback.remove(gata)
	try:
		timer = eTimer()
		timer.callback.append(gata)
		op["timer"] = timer
		timer.start(100)
		threading.Thread(target=lucru, name="HdsVorbireSalvare", daemon=True).start()
	except Exception:
		if "timer" in op:
			timer.stop()
		tranzactie.inchide(fortat=True)
		_salvare = None
		_ultimaSalvare.update(gata=True, ok=False, mem_esec=False)
		return False
	return op


_ultimaSalvare = {"gata": True, "ok": True}


def stareSalvare():
	return {"salveaza": _salvare is not None, "salvat": _ultimaSalvare["ok"],
		"mesaj_salvare": _t("Se salvează setările.") if _salvare is not None else (
			"" if _ultimaSalvare["ok"] else (_t("Setarea s-a salvat, dar alegerea canalului nu s-a putut păstra.")
				if _ultimaSalvare.get("mem_esec") else _t("Setările nu s-au putut salva. Încearcă din nou.")))}


def puneUltima(coada, element):
	try:
		coada.put_nowait(element)
	except queue.Full:
		if isinstance(element, dict):
			element = dict(element, salt=True, salt_coada=True)
		try:
			coada.get_nowait()
		except queue.Empty:
			pass
		try:
			coada.put_nowait(element)
		except queue.Full:
			pass


def wavPcm(date, rata, canale):
	if not (8000 <= rata <= 96000 and 1 <= canale <= 8) or len(date) + 44 > MAX_AUDIO or len(date) % (canale * 2):
		raise ValueError("pcm")
	return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(date), b"WAVE", b"fmt ", 16,
		1, canale, rata, rata * canale * 2, canale * 2, 16, b"data", len(date)) + date


def converteste(date, fel, stop, executabil=None, max_s=MAX_FEREASTRA_S + 0.8):
	# Only the short private copy is decoded, with one CPU thread. No temporary files.
	exe = executabil or shutil.which("ffmpeg")
	if not exe:
		raise ValueError("conversie")
	format_ = {"adts": "aac", "loas": "loas", "ac3": "ac3", "eac3": "eac3", "mp2": "mp3", "mp3": "mp3", "wav": "wav", "dts": "dts"}.get(fel)
	if not format_ or len(date) > MAX_AUDIO or stop.is_set():
		raise ValueError("format")
	p = subprocess.Popen([exe, "-nostdin", "-v", "error", "-threads", "1", "-f", format_, "-i", "pipe:0",
		"-t", str(max_s), "-ac", "1", "-ar", "16000", "-threads", "1", "-f", "s16le", "pipe:1"],
		stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
	try:
		try:
			# 8 s of Dolby 5.1 took more than 1.5 s on a busy Viper (PRP2112A, .129 21.12 09:18:56Z)
			raw = p.communicate(date, timeout=1.5 if max_s <= MAX_FEREASTRA_S + 0.8 else 6.0)[0]
		except subprocess.TimeoutExpired:
			p.kill()
			p.communicate()
			raise ValueError("conversie")
		if stop.is_set():
			raise ValueError("oprit")		# a jump or a zap meanwhile, not a sound that cannot be read
		if p.returncode or not raw or len(raw) > int(max_s * 32000):
			raise ValueError("conversie (%s, %d bytes: code %s, %d bytes out)" % (fel, len(date), p.returncode, len(raw)))
		return wavPcm(raw, 16000, 1)
	finally:
		if p.poll() is None:
			p.kill()
			p.wait()


class Cadre(object):
	# The existing radio header readers give frame boundaries without decoding audio.
	def __init__(self, pas=BUCATA_S, suprapunere=SUPRAPUNERE_S, prima=BUCATA_S):
		from Components import HdsRadioAnaliza as A
		self.A = A
		self.suprapunere_s = suprapunere
		self.fraze = suprapunere > SUPRAPUNERE_S		# long windows (FRAZE_PAS_S), the same length from the first one
		self.flux = suprapunere == 0		# short pieces one after another, for the endless recognition on the receiver
		self.prag_initial = pas + suprapunere if self.fraze or self.flux else prima
		self.pas = pas if self.fraze or self.flux else min(MAX_FEREASTRA_S - SUPRAPUNERE_S, max(prima, pas))
		self.tampon = bytearray()
		self.date = bytearray()
		self.durata = 0.0
		self.fel = None
		self.loas = None
		self.loas_cadru = b""
		self.numar = 0		# audio frames taken so far (the sound guard: the stream is there between two chunks)
		self.total = 0.0
		self.suprapunere = deque()
		self.prag = self.prag_initial
		self.pozitie = 0
		self.primiti = 0
		self.marcaje = deque(maxlen=64)
		self.pts_origine = None
		self.salt = False


	def adauga(self, date, pts=None):
		A = self.A
		if pts is not None:
			self.marcaje.append((self.primiti, pts))
		self.primiti += len(date[:65536])
		self.tampon.extend(date[:65536])
		b = self.tampon
		i = 0
		rez = []
		while i + 12 <= len(b):
			a = None
			for fel, antet in (("mp2", A.antet_mp2), ("adts", A.antet_adts), ("ac3", A.antet_ac3), ("eac3", A.antet_eac3), ("loas", A.antet_loas), ("mp3", antetMp3), ("dts", antetDts)):
				a = antet(b, i)
				if a:
					break
			if not a:
				i += 1
				continue
			lungime = a[0]
			if i + lungime > len(b):
				break
			if fel == "loas" and a[1] and not a[1][1]:
				# A zero sample rate can be a false sync inside MPEG audio.
				# Search byte by byte before trusting the length, codec or PTS.
				self.loas = None
				self.loas_cadru = b""
				i += 1
				continue
			marcaj = None
			while self.marcaje and self.marcaje[0][0] <= self.pozitie + i:
				marcaj = self.marcaje.popleft()[1]
			if marcaj is not None:
				nou = marcaj - int(self.total * 90000)
				if self.pts_origine is not None and abs(distantaPts(nou, self.pts_origine)) > 2:
					self.date.clear()
					self.durata = 0.0
					self.suprapunere.clear()
					self.prag = self.prag_initial
					self.salt = True
					rez.clear()
				self.pts_origine = nou
			if not freq_buna(fel, a):
				i += lungime		# the DTS-HD extension after its core: not needed, skipped whole
				continue
			if self.fel != fel:
				self.date.clear()
				self.durata = 0.0
				self.suprapunere.clear()
				self.prag = self.prag_initial
				self.fel = fel
			if fel == "loas":
				if a[1]:
					self.loas = a[1]
					self.loas_cadru = bytes(b[i:i + lungime])
					if a[1][0] in (5, 29):
						try:
							from Components.HdsVorbireAudio import latm
							rate = latm(self.loas_cadru)[2]
							self.loas = (a[1][0], rate, a[1][2])
						except ValueError:
							self.loas = None
				if not self.loas:
					i += lungime
					continue
				freq, n = self.loas[1], 1024
				if not self.date and not a[1]:
					self.date.extend(self.loas_cadru)
			else:
				freq = a[1] if fel == "adts" else a[2]
				n = a[3] if fel in ("mp3", "dts") else 1024 * (1 + (b[i + 6] & 3)) if fel == "adts" else (256 * a[7] if fel == "eac3" else (1152 if fel == "mp2" else 1536))
			cadru = bytes(b[i:i + lungime])
			self.date.extend(cadru)
			self.suprapunere.append((cadru, n / float(freq)))
			self.numar += 1
			self.durata += n / float(freq)
			self.total += n / float(freq)
			i += lungime
			if len(self.date) > MAX_AUDIO:
				self.date.clear()
				self.durata = 0.0
				self.suprapunere.clear()
				self.prag = self.prag_initial
			elif self.durata + 1e-9 >= self.prag:
				rez.append(CadruAudio(bytes(self.date), fel, self.total - self.durata, self.total,
					None if self.pts_origine is None else self.pts_origine + int((self.total - self.durata) * 90000)))
				if self.flux:
					self.suprapunere.clear()
					self.durata = 0.0
				while self.suprapunere and self.durata - self.suprapunere[0][1] >= self.suprapunere_s:
					self.durata -= self.suprapunere.popleft()[1]
				# The retained whole frames can exceed the requested overlap. Count
				# only new audio towards the service interval to avoid queue drift.
				self.prag = self.durata + self.pas
				self.date = bytearray(b"".join(c[0] for c in self.suprapunere))
				if fel == "loas" and self.date and not A.antet_loas(self.date, 0)[1]:
					self.date[:0] = self.loas_cadru
		del b[:i]
		self.pozitie += i
		if len(b) > 65536:
			self.pozitie += len(b)
			b.clear()
			self.marcaje.clear()
			self.pts_origine = None
		return rez


def faraCadre(lucrator):
	return FRAZE_FARA_CADRE_S if getattr(lucrator, "fraze", False) else FARA_CADRE_S


_DTS_RATE = (0, 8000, 16000, 32000, 0, 0, 11025, 22050, 44100, 0, 0, 12000, 24000, 48000, 96000, 192000)


def antetDts(b, i):
	"""PRP2112A: (length, None, rate, samples) of a DTS core frame at i (films), or of a DTS-HD extension (rate 0)"""
	if b[i] == 0x7F and b[i + 1] == 0xFE and b[i + 2] == 0x80 and b[i + 3] == 0x01:
		lungime = ((b[i + 5] & 3) << 12 | b[i + 6] << 4 | b[i + 7] >> 4) + 1
		mostre = (((b[i + 4] & 1) << 6 | b[i + 5] >> 2) + 1) * 32
		rata = _DTS_RATE[(b[i + 8] >> 2) & 15]
		return (lungime, None, rata, mostre) if rata and lungime >= 96 and mostre >= 192 else None
	if b[i] == 0x64 and b[i + 1] == 0x58 and b[i + 2] == 0x20 and b[i + 3] == 0x25:
		v = int.from_bytes(b[i + 5:i + 10], "big")
		lungime = ((v >> 5) & 0xFFFFF if v >> 37 & 1 else (v >> 13) & 0xFFFF) + 1
		return (lungime, None, 0, 0) if lungime >= 12 else None
	return None


def freq_buna(fel, a):
	return fel != "dts" or bool(a[2])


def cadreNoi(lucrator):
	"""the frame collector for this worker: usual windows, or the long ones of the whole sentences"""
	return Cadre(getattr(lucrator, "pas_audio", BUCATA_S), getattr(lucrator, "suprapunere_audio", SUPRAPUNERE_S),
		getattr(lucrator, "prima_audio", BUCATA_S))


def antetMp3(b, i):
	if i + 4 > len(b) or b[i] != 255 or b[i + 1] & 0xe0 != 0xe0:
		return None
	v, layer = (b[i + 1] >> 3) & 3, (b[i + 1] >> 1) & 3
	idx, fi = b[i + 2] >> 4, (b[i + 2] >> 2) & 3
	if v == 1 or layer != 1 or idx in (0, 15) or fi == 3:
		return None
	bitrates = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320) if v == 3 else (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
	rate = (44100, 48000, 32000)[fi] >> (0 if v == 3 else (1 if v == 2 else 2))
	return ((144000 if v == 3 else 72000) * bitrates[idx] // rate + ((b[i + 2] >> 1) & 1), bitrates[idx], rate, 1152 if v == 3 else 576)


def limbaRecunoscuta(value):
	from Components import HdsTraducereSubtitrari as T
	value = value.strip().casefold()
	# Accept script and region together (bg-Cyrl-BG), including numeric regions (es-419).
	if re.fullmatch(r'[a-z]{2,3}(?:[-_][a-z]{4})?(?:[-_](?:[a-z]{2,3}|[0-9]{3}))?', value):
		return T.cod2(value)
	names = {name.casefold(): code for code, name in T.LIMBI_TINTA}
	names.update({'slovak': 'sk', 'farsi': 'fa', 'mandarin': 'zh'})
	return names.get(value, '')


def raspunsRecunoastere(j):
	# Accepted forms: one object with both text and language (Groq verbose_json, the Gemini schema), or an array of
	# such segments; an empty array is silence. Anything else (null, a missing field, an element that is not an
	# object, nested arrays) is a bad response: ValueError, a service error for _trimiteLot, never text (VRL0312A).
	if isinstance(j, list):
		if not j:
			return "", ""
		if len(j) > 64:
			raise ValueError("raspuns: prea multe segmente")
		if not all(isinstance(x, dict) for x in j):
			raise ValueError("raspuns: segment care nu e obiect")
		rez = [raspunsRecunoastere(x) for x in j]
		limbi = {limba for text, limba in rez if text and limba}
		if len(limbi) > 1:
			raise ValueError("raspuns: limbi diferite")
		text = " ".join(text for text, limba in rez if text)
		if len(text) > 1200:
			raise ValueError("raspuns: text prea lung")
		return text, next(iter(limbi), "")
	if not isinstance(j, dict):
		raise ValueError("raspuns: obiect asteptat")
	if "text" not in j or "language" not in j:
		raise ValueError("raspuns: text sau limba lipsa")
	text, lang = j["text"], j["language"]
	if not isinstance(text, str) or not isinstance(lang, str):
		raise ValueError("raspuns: text sau limba invalida")
	if len(text.strip()) > 1200:
		raise ValueError("raspuns: text prea lung")
	return text.strip(), limbaRecunoscuta(lang)


def textGemini(j):
	"""the JSON text of the first Gemini generateContent candidate; any other shape is a bad response (ValueError)"""
	if not isinstance(j, dict):
		raise ValueError("raspuns: obiect Gemini asteptat")
	candidati = j.get("candidates")
	if not isinstance(candidati, list) or not candidati or not isinstance(candidati[0], dict):
		raise ValueError("raspuns: fara candidat")
	if candidati[0].get("finishReason") not in (None, "STOP"):
		raise ValueError("raspuns: recunoastere incompleta")
	continut = candidati[0].get("content")
	parti = continut.get("parts") if isinstance(continut, dict) else None
	if not isinstance(parti, list) or not parti or not all(isinstance(p, dict) for p in parti):
		raise ValueError("raspuns: candidat fara parti")
	texte = [p.get("text", "") for p in parti if p.get("thought") is not True]
	if not all(isinstance(t, str) for t in texte):
		raise ValueError("raspuns: parte cu text invalid")
	return "".join(texte)


def jsonRaspuns(raw):
	try:
		return json.loads(raw)
	except (ValueError, TypeError):
		raise ValueError("raspuns: JSON stricat")


def _cotaGroq(raw, wait, daily):
	"""Use the provider's retry time first, then estimate one request from its audio or request budget."""
	try:
		data = json.loads(raw)
		error = data.get("error", data)
		message = str(error.get("message", "") if isinstance(error, dict) else error)
	except (ValueError, TypeError, AttributeError):
		message = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
	message = message[:4096]
	daily = daily or bool(re.search(r"\b(?:asp?d|rpd)\b", message, re.I))
	hourly = bool(re.search(r"\b(?:asp?h|rph|hourly|per[ _-]?hour)\b", message, re.I))
	window = 86400 if daily else 3600 if hourly else 0
	if wait is None and window:
		values = {k.lower(): float(v) for k, v in re.findall(
			r"\b(limit|used|requested)\s+(\d{1,9}(?:\.\d+)?)\b", message, re.I)}
		limit = values.get("limit", 0)
		requests = re.search(r"\b(?:requests|rp[dh])\b", message, re.I)
		cost = values.get("requested", 1 if requests else 0)
		missing = values.get("used", limit) + cost - limit
		if 0 < cost <= limit and missing > 0:
			wait = min(window, window * missing / limit)
		elif hourly and not daily:
			wait = window
	return wait, daily, "day" if daily else "hour" if hourly else "minute or unknown"


class Motor(object):
	def __init__(self, cfg, trimite=None, ceas=time.monotonic, conversie=converteste, dormi=time.sleep):
		# Use the same target for the request, response check and translation shortcut.
		self.cfg = dict(cfg, tinta=limbaRecunoscuta(cfg.get("tinta") or ""))
		self.ceas = ceas
		self.T = _traducere()
		self.trimite = trimite or self.T.trimite
		self.conversie = conversie
		self.dormi = dormi
		self.blocat = {}
		self.ritm = {}		# serviciu -> end of the pace after its last success (PAS_SERVICIU, from the request start)
		self.ritm_cereri = _ritm_cereri if ceas is time.monotonic else {}
		self.masurari = []
		self.ritm_s = 0.0
		self.rec = self.T.Traducator(acum=ceas, cu_trezire=False)
		self.tr = self.T.Traducator(acum=ceas, cu_trezire=False)

	# AVA2112A: how long an answer is waited for; the recogniser of whole films (HdsVorbireAvans) sends a minute of sound and has time
	termen_gemini, termen_flash, termen_altul = TERMEN_GEMINI, TERMEN_GEMINI_FLASH, None

	def _interpreteaza(self, serv, j):
		"""the JSON of a recognition service -> (text with its times, language); ValueError: a bad answer"""
		if serv == "gemini":
			j = jsonRaspuns(textGemini(j))
		text, lang = raspunsRecunoastere(j)
		if serv == "gemini" and text and not lang:
			raise ValueError("raspuns: limba tinta incorecta")
		# DUB1912A: Gemini sometimes returns the words in the spoken language instead of the target; that is
		# still a good transcript: it goes on with its language and the translation chain (traduce) translates it.
		return marcajeRecunoastere(j, text.strip()[:1200]), lang

	def _cerere(self, cfg, date, fel, stop):
		serv = cfg["serviciu"]
		if serv == "nvidia":
			# NVIDIA Riva takes 16 kHz mono PCM; the call is made by Components.HdsNvidia, not by an HTTP request
			if fel != "wav":
				date = self.conversie(date, fel, stop)
			return "nvidia:recunoastere", {"cheie": cfg["cheie"]}, date
		if serv == "grok" and fel == "mp2":
			# xAI documents WAV/MP3/AAC, not raw MPEG Layer II.
			date, fel = self.conversie(date, fel, stop), "wav"
		if fel not in ("mp2", "mp3", "wav") and not (fel == "adts" and serv == "gemini"):
			try:
				from Components.HdsVorbireAudio import impacheteaza
				date, fel = impacheteaza(date, fel), "m4a"
			except ValueError:
				date, fel = self.conversie(date, fel, stop), "wav"
		mime = {"mp2": "audio/mpeg", "mp3": "audio/mpeg", "adts": "audio/aac", "wav": "audio/wav", "m4a": "audio/m4a"}[fel]
		if serv in ("groq", "grok"):
			bord = "hds-audio-" + base64.b16encode(__import__("os").urandom(16)).decode("ascii")
			ext = "mpeg" if fel == "mp2" else ("mp3" if fel == "mp3" else ("m4a" if fel == "m4a" else "wav"))
			model = "grok-voice-transcribe-2.0" if serv == "grok" else "whisper-large-v3-turbo"
			form = "--%s\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n%s\r\n" % (bord, model)
			if serv == "groq":
				form += "--%s\r\nContent-Disposition: form-data; name=\"response_format\"\r\n\r\nverbose_json\r\n" % bord
				for granularitate in ("word", "segment"):
					form += "--%s\r\nContent-Disposition: form-data; name=\"timestamp_granularities[]\"\r\n\r\n%s\r\n" % (bord, granularitate)
			form += "--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.%s\"\r\nContent-Type: %s\r\n\r\n" % (bord, ext, mime)
			body = form.encode("ascii") + date + ("\r\n--%s--\r\n" % bord).encode("ascii")
			return ("https://api.x.ai/v1/stt" if serv == "grok" else "https://api.groq.com/openai/v1/audio/transcriptions"), {
				"Authorization": "Bearer " + cfg["cheie"], "User-Agent": "HDSatelit-receptor", "Content-Type": "multipart/form-data; boundary=" + bord}, body
		cerinta = self._cerintaFraze() if self.cfg.get("propozitii") else ("Translate the spoken words directly into the target language specified below. Silence or music: empty text. Return one JSON object with text (translated words only) and language (the target ISO 639-1 code). Target language: %s" % self.cfg["tinta"])
		body = {"contents": [{"parts": [{"text": cerinta},
			{"inlineData": {"mimeType": mime, "data": base64.b64encode(date).decode("ascii")}}]}],
			"generationConfig": {"temperature": 0, "maxOutputTokens": 512, "responseMimeType": "application/json",
			"responseSchema": {"type": "OBJECT", "properties": {"text": {"type": "STRING"},
				"language": {"type": "STRING"}}, "required": ["text", "language"]}}}
		model = cfg.get("model") or self.T.MODEL_GEMINI_IMPLICIT
		gandire = gandireGemini(model)
		if gandire:
			body["generationConfig"]["thinkingConfig"] = gandire
		return self.T.GEMINI_ADRESA % model, {"x-goog-api-key": cfg["cheie"], "Content-Type": "application/json"}, json.dumps(body).encode("utf-8")

	def _cerintaFraze(self):
		"""PRP2112A: the words as spoken, so that a sentence cut between two windows is translated whole afterwards"""
		cerinta = ("Write down exactly the words spoken in this audio, in the language in which they are spoken, without "
			"translating, with the usual punctuation and capital letters. The clip is cut out of a longer programme and may "
			"start or end in the middle of a sentence: then do not complete it and put no full stop at the end. Leave out "
			"music and noises; when nobody speaks: empty text. Return one JSON object with text (the spoken words only) and "
			"language (the ISO 639-1 code of the spoken language).")
		inainte = getattr(self, "context_vorbire", "")
		if inainte:
			cerinta += " Said just before the clip (only to understand it, do not repeat it): \"%s\"" % inainte
		return cerinta

	def _asteaptaRitmul(self, durata, stop):
		"""Wait on the worker thread for the pace of a service (at most `durata`, counted in sleeps, not on the clock,
		so a stopped clock cannot hold it); False when the chunk was cancelled meanwhile (zap, age, stop)."""
		dormit = 0.0
		start = self.ceas()
		while dormit < durata:
			if stop.is_set():
				break
			pas = min(0.05, durata - dormit)
			self.dormi(pas)
			dormit += pas
		self.ritm_s += self.ceas() - start
		return not stop.is_set()

	def _trimiteRecunoastere(self, cfg, url, headers, body, termen, stop):
		serv = cfg["serviciu"]
		# Use the model selected after quota rotation, including same-chunk retries.
		flash = serv == "gemini" and cfg.get("model") == "gemini-3.5-flash"
		if flash:
			termen = self.termen_flash
		if isinstance(stop, Anulare):
			stop.modelFlash(flash)
		# Every actual attempt counts, including key rotation and Gemini's retry.
		# Error backoff belongs to Traducator and is never shortened here.
		credit = getattr(self, "_ritm_asteptat", {}).pop(serv, 0)
		while True:
			if stop.is_set():
				raise self.T.EroareTraducere(self.T.E_TERMEN, "oprit")
			with _ritm_zavor:
				acum = self.ceas()
				# Injected clocks may stand still; counted sleeps still terminate.
				masurat = max(acum, credit) if self.ceas is not time.monotonic else acum
				asteapta = max(0.0, self.ritm_cereri.get(serv, 0) - masurat)
				if not asteapta:
					inceput = acum
					self.ritm_cereri[serv] = masurat + PAS_SERVICIU.get(serv, 3.05)
					break
			if not self._asteaptaRitmul(asteapta, stop):
				raise self.T.EroareTraducere(self.T.E_TERMEN, "oprit")
			credit = masurat + asteapta
		self.ritm[serv] = self.ritm_cereri[serv]
		ramas = getattr(stop, "ramas", None)
		if callable(ramas):
			termen = min(termen, max(0.01, ramas()))
		try:
			if serv == "nvidia":
				return self._nvidia(headers["cheie"], body, termen)
			return self.trimite(url, headers, body, termen)
		finally:
			self.masurari.append((serv, inceput, self.ceas()))
			del self.masurari[:-16]

	def _cuModeleGemini(self, cfg, incearca, stop):
		"""One bounded pass over the configured model and speech backups for this key."""
		T = self.T
		cheie = T._amprenta(cfg.get("cheie") or "")
		ales = cfg.get("model") or T.MODEL_GEMINI_IMPLICIT
		modele = [ales] + [m for m in MODELE_GEMINI_VOCE if m != ales]
		termene = []
		for model in modele:
			if stop.is_set():
				raise T.EroareTraducere(T.E_TERMEN, "oprit")
			semn = (cheie, model)
			zi = _cota_zi.get(semn, 0)
			pana = max(zi, _cota_model.get(semn, 0), _cota_model.get(model, 0))
			if pana <= self.ceas():
				cfg["model"] = model		# working copy for this key, never the saved preference
				try:
					return incearca()
				except T.EroareTraducere as e:
					if stop.is_set():
						raise T.EroareTraducere(T.E_TERMEN, "oprit")
					if e.cod == 429:
						if e.pe_zi:
							zi = pana = self.ceas() + max(e.asteptare_s or 0, T.panaLaMiezulNoptiiPacific())
							_cota_zi[semn] = pana
						else:
							pana = self.ceas() + T.durataBlocarii(e, "gemini")
							_cota_model[semn] = pana
					elif e.cod == 503 or (e.cod == 404 and model != ales):
						pana = self.ceas() + (PAUZA_MODEL_503_S if e.cod == 503 else 3600)
						_cota_model[model] = pana
					else:
						raise
			termene.append((pana, zi == pana, _cota_model.get(model) == pana))
		# Do not replay a held model after a zap. Only the earliest recovery
		# is relevant to the key and service level waits in the translator.
		pana = min(t[0] for t in termene)
		if all(t[2] for t in termene):
			raise T.EroareTraducere(T.E_RASPUNS, "serviciu", 503)
		asteptare = max(1.0, pana - self.ceas())
		eroare = T.EroareTraducere(T.E_COTA, "serviciu", 429, asteptare, all(t[1] for t in termene))
		eroare.asteptare_modele = asteptare
		raise eroare

	def _nvidia(self, cheie, wav, termen):
		"""(code, JSON bytes) as an HTTP service answers; transport faults become the same errors as trimite()"""
		from Components import HdsNvidia
		T = self.T
		limba = self.cfg.get("limba_audio") or "pista"
		try:
			return HdsNvidia.recunoaste(cheie, wav[44:] if wav[:4] == b"RIFF" else wav, limba, termen)
		except TimeoutError:
			raise T.EroareTraducere(T.E_TERMEN, "NVIDIA")
		except (OSError, ValueError):
			raise T.EroareTraducere(T.E_RETEA, "NVIDIA")

	def _lant(self, lant, stop, executa=None, text="", limba=""):
		T = self.T
		self.eroare = None
		lant = [dict(c, tinta=self.cfg["tinta"], integral=True) for c in lant if not T.ceLipseste(c)] if executa is None else [dict(c, tinta=self.cfg["tinta"]) for c in lant if c.get("cheie")]
		if not lant or stop.is_set():
			return None, None
		m = self.rec if executa else self.tr
		randuri = [t for t, _ in getattr(text, "replici", ())] or [text]
		lot = T.Lot([T.Lucrare(lant[0], limba or "auto", randuri, [], self.ceas(), lant=lant)])
		toate = {c["serviciu"]: list(c.get("chei") or ([c["cheie"]] if c.get("cheie") else [])) for c in lant}
		def cerere(cfg, termen):
			def incearca():
				if executa:
					return executa(cfg, termen)
				return m._traduceLot(lot, cfg, termen)
			return self._cuModeleGemini(cfg, incearca, stop) if cfg["serviciu"] == "gemini" else incearca()

		_, rez, err, ms, info = m._trimiteLot(lot, toate_cheile=toate, executa=cerere, stop=stop,
			termen_s=self.termen_altul or (FRAZE_TERMEN if self.cfg.get("propozitii") else TERMEN))
		if executa:
			# Only exhausted keys count, never intermediate model attempts.
			self.cota_de_la = [(c["serviciu"], e.pe_zi, e.asteptare_s) for c, e in info["erori"] if e.fel == T.E_COTA]
		self.eroare = err
		return rez, lot.cfg

	def _libere(self, acum):
		"""the recognition services not held now: a chunk that finds them all held only by the pace after a
		success waits for the first one (AS461, 05.12: it was thrown away, "recognition failed: services []", and short
		phrases were missing); held by an error (quota, key, model, network) they are skipped, as before. Only services
		with a key count: the configuration always lists both, and a keyless one that is never held would hide the
		pace of the other (with only a Gemini key the chunk was still thrown away)."""
		rec = [c for c in self.cfg["recunoastere"] if c.get("cheie")]
		pas = lambda c: max(self.ritm_cereri.get(c["serviciu"], 0), self.ritm.get(c["serviciu"], 0))
		lant = [c for c in rec if self.blocat.get(c["serviciu"], 0) <= max(acum, pas(c))]
		if not lant:
			return [], 0.0
		# A pacing gap alone must not send audio back to the subtitle account.
		# Real failures still allow the remaining providers in the same request.
		if lant[0].get("separa_cota"):
			return lant, max(0.0, pas(lant[0]) - acum)
		# Ready services first, preserving configured preference within each group.
		# Paced alternatives remain in the chain if the first attempt fails.
		lant.sort(key=lambda c: pas(c) > acum)
		return lant, max(0.0, min(pas(c) for c in lant) - acum)

	def _scurteazaPauzele(self):
		"""DUB1912A: after a chain, when no keyed recognition service is free, one held by a transient or bad answer
		(network, timeout, 5xx, unexpected content) waits at most PAUZA_RECUNOASTERE_S; the shared translator would hold
		it up to PAUZA_S (300 s) after CADERI_MAXIME failures, and speech heard nothing meanwhile. Quota, key, address and
		a model turned off keep the wait the service asked for; with another free keyed service nothing changes."""
		T = self.T
		lungi = (T.E_COTA, T.E_CHEIE, T.E_ADRESA, T.E_LIPSA)
		cu_cheie = [c["serviciu"] for c in self.cfg["recunoastere"] if c.get("cheie")]
		with self.rec.lacat:
			acum = self.rec._acum()
			# while another keyed service is free it listens, and the failed one keeps its usual (longer) wait
			if any(self.rec._liber(s, acum) for s in cu_cheie):
				return
			for serv, b in list(self.rec.blocat.items()):
				if b[1] not in lungi and b[0] is not None and b[0] - acum > PAUZA_RECUNOASTERE_S:
					self.rec.blocat[serv] = (acum + PAUZA_RECUNOASTERE_S,) + tuple(b[1:])

	def secunde(self, date, fel):
		return secundeSunet(date, fel)

	def _tineRezerva(self):
		"""a paid reserve that listened enough today is held until midnight, like a service at its own daily limit"""
		s = rezervaTerminata(self.cfg["recunoastere"])
		if s and (self.rec.blocat.get(s) or (0, ""))[1] != self.T.E_COTA:
			from Components.HdsCoteSpuse import panaLaMiezulNoptii
			pana = panaLaMiezulNoptii() + 5
			self.rec.blocat[s] = (self.rec._acum() + pana, self.T.E_COTA, True)
			self.blocat[s] = self.ceas() + pana
			_jurnal("%s listened %.0f min today as a reserve, the most it may; held until midnight" % (s, rezervaAzi(s) / 60.0))

	def _tinutDeCota(self, acum):
		"""(serviciu, seconds) when every recognition service with a key is held by a quota answer for more than
		COTA_LUNGA_S: the one free first and how long until then; else None"""
		pana = []
		for c in self.cfg["recunoastere"]:
			if not c.get("cheie"):
				continue
			s = c["serviciu"]
			b = self.rec.blocat.get(s)
			t = self.blocat.get(s, 0)
			if not b or b[1] != self.T.E_COTA or t - acum < COTA_LUNGA_S:
				return None
			pana.append((t, s))
		if not pana:
			return None
		t, s = min(pana)
		return s, t - acum

	def recunoaste(self, date, fel, stop):
		self.masurari.clear()
		self.ritm_s = 0.0
		self.eroare = None
		if not date or len(date) > MAX_AUDIO or stop.is_set():
			return "", "", "oprit"
		if self.cfg.get("unde") == "casa":
			from Components import HdsVorbireCasa as C
			try:
				wav = date if fel == "wav" else self.conversie(date, fel, stop)
				return C.recunoaste(wav, self.cfg.get("limba_audio", ""), stop)
			except (ValueError, OSError):
				if stop.is_set():
					return "", "", "oprit"
		self._tineRezerva()
		rezerva = set()		# services followed in this chain by another service with a key
		# (provider, daily limit, retry interval) for each quota answer, filled by _lant from the chain errors
		self.cota_de_la = []
		def executa(cfg, termen):
			serv = cfg["serviciu"]
			if serv == "gemini":
				# Capture already used 3.2-3.6 s of the 9 s window with a backup.
				# Reserving a full 3 s unconditionally would cut Gemini back to 3 s.
				ramas = getattr(stop, "ramas", None)
				termen = self.termen_gemini
				if serv in rezerva and callable(ramas):
					termen = min(termen, max(MIN_TERMEN_GEMINI, ramas() - TERMEN))
				# Pick the available model before packing or converting the audio.
				cfg = dict(cfg, model=modelGeminiLiber(cfg.get("model") or self.T.MODEL_GEMINI_IMPLICIT, self.ceas()))
			try:
				url, headers, body = self._cerere(cfg, date, fel, stop)
			except ValueError:
				raise self.T.EroareTraducere(self.T.E_LIMBA, "format")
			if stop.is_set():
				raise self.T.EroareTraducere(self.T.E_TERMEN, "oprit")
			# The Gemini model is already chosen by _cuModeleGemini (FAE1612I); the request gets the Flash time (FAS1612E).
			r = self._trimiteRecunoastere(cfg, url, headers, body, termen, stop)
			cod, raw = r
			model = cfg.get("model") or self.T.MODEL_GEMINI_IMPLICIT
			if serv == "gemini" and gandireRefuzata(cod, raw) and gandireGemini(model) is not None:
				# the thinking level is not known to this model: once more without it, and so from now on
				_fara_gandire.add(model)
				_jurnal("gemini %s refused the thinking setting; sent without it from now on" % model)
				url, headers, body = self._cerere(cfg, date, fel, stop)
				if stop.is_set():
					raise self.T.EroareTraducere(self.T.E_TERMEN, "oprit")
				r = self._trimiteRecunoastere(cfg, url, headers, body, termen, stop)
				cod, raw = r
			if cod != 200:
				wait, zilnic = self.T.asteptareDinRaspuns(cod, getattr(r, "antete", {}), raw) if cod == 429 else (None, False)
				if serv == "groq" and cod == 429:
					wait, zilnic, perioada = _cotaGroq(raw, wait, zilnic)
				elif zilnic and serv != "gemini":
					# Gemini daily limits are held per key and model by _cuModeleGemini.
					wait = max(wait or 0, self.T.panaLaMiezulNoptiiUtc())
				fel_e = self.T.felEroareHttp(serv, cod, raw)
				oprit = self.T.modelOpritInCont(raw) if fel_e == self.T.E_LIPSA else None
				if oprit is not None:
					# AS461: Groq 403 model_permission_blocked_org = Whisper turned off in the user's Groq account
					oprit = oprit or ("whisper-large-v3-turbo" if serv == "groq" else model)
					_modele_oprite[serv] = oprit
					cauza, pas = self.T.textModelOprit(serv, oprit), self.T.textPasModel(serv, oprit)
					raise self.T.EroareTraducere(fel_e, cauza + " " + pas, cod, cauza=cauza, ce_faci=pas)
				eroare = self.T.EroareTraducere(fel_e, "serviciu", cod, wait, zilnic)
				if serv == "groq" and cod == 429:
					_jurnal("groq HTTP 429: %s quota, retry in %.2f s" % (perioada, self.T.durataBlocarii(eroare, serv)))
				raise eroare
			if serv in PLATITE:
				noteazaRezerva(serv, self.secunde(date, fel))
			text, lang = self._interpreteaza(serv, jsonRaspuns(raw))
			_modele_oprite.pop(serv, None)
			return text, lang, serv
		lant, asteapta = self._libere(self.ceas())
		if not lant and not stop.is_set():
			tinut = self._tinutDeCota(self.ceas())
			if tinut:
				notaCotaLunga(tinut[0], tinut[1])
				return "", "", "cota"
			# say why nothing was sent (was "recognition failed: services [], None")
			acum = self.ceas()
			tinute = sorted((c["serviciu"], max(0, int(self.blocat.get(c["serviciu"], 0) - acum)),
				(self.rec.blocat.get(c["serviciu"]) or (None, None))[1]) for c in self.cfg["recunoastere"] if c.get("cheie"))
			semn = ("tinut", tinute and tinute[0][2], len(tinute))
			if semn != getattr(self, "spus", None):
				self.spus = semn
				_jurnal("recognition waiting: %s" % (", ".join("%s held %d s (%s)" % x for x in tinute) or "no service with a key"))
			if any(x["serviciu"] in _modele_oprite for x in self.cfg["recunoastere"]):
				return "", "", "model"
			return "", "", "serviciu"
		if asteapta > 0 and not self._asteaptaRitmul(asteapta, stop):
			return "", "", "oprit"
		self._ritm_asteptat = {c["serviciu"]: self.ritm_cereri.get(c["serviciu"], 0) for c in lant} if asteapta else {}
		cu_cheie = [c["serviciu"] for c in lant if c.get("cheie")]
		rezerva.update(cu_cheie[:-1])
		rez, c = self._lant(lant, stop, executa)
		self._scurteazaPauzele()
		for serv, b in self.rec.blocat.items():
			self.blocat[serv] = b[0] or self.ceas() + 3600
		if rez is not None:
			if rez[0] and self.ceas() >= getattr(self, "_rezultat_jurnal_la", 0):
				self._rezultat_jurnal_la = self.ceas() + 60
				_jurnal("recognition result: %s language %s chars %d" % (c["serviciu"], rez[1], len(rez[0])))
			s = c["serviciu"]
			self.blocat[s] = self.ritm.get(s, self.ceas())
			notaReusita()
		elif not stop.is_set():
			e = getattr(self, "eroare", None)
			semn = ([x["serviciu"] for x in lant], getattr(e, "fel", None), getattr(e, "cod", None),
				str(getattr(e, "text", e) or "")[:160])
			if semn != getattr(self, "spus", None):
				self.spus = semn
				_jurnal("recognition failed: services %s, %s HTTP %s %s" % semn)
			if any(x["serviciu"] in _modele_oprite for x in self.cfg["recunoastere"]):
				return "", "", "model"
			# only a chain whose every service answered "quota" counts (a chain held entirely by the waits after
			# earlier quota answers sends nothing and does not count)
			cota_de_la = self.cota_de_la
			cu_cota = set(x[0] for x in cota_de_la)
			if lant and cu_cota and getattr(e, "fel", None) == self.T.E_COTA and \
					cu_cota >= set(x["serviciu"] for x in lant if x.get("cheie")):
				# A provider skipped before this chain may recover before Groq.
				termen_groq = any(s == "groq" and t is not None for s, _, t in cota_de_la)
				servicii = (c["serviciu"] for c in self.cfg["recunoastere"] if c.get("cheie"))
				primul = min(servicii if termen_groq else cu_cota, key=lambda s: self.blocat.get(s, 0))
				eliberare = max(0.0, self.blocat.get(primul, 0) - self.ceas())
				if notaCota(primul if termen_groq else cota_de_la[-1][0], e, pe_zi=all(x[1] for x in cota_de_la),
						eliberare=eliberare, termen_groq=termen_groq):
					return "", "", "cota"
		return rez or ("", "", "serviciu")

	def traduce(self, text, limba, stop):
		self.etapa_esec = ""
		if not text or stop.is_set():
			return ""
		if limba == self.cfg["tinta"]:
			return text
		# Custom endpoints send one request per line, even as a fallback.
		if getattr(text, "replici", ()) and any(c.get("serviciu") == "propriu" for c in self.cfg["traducere"]):
			text = str(text)
		rez, c = self._lant(self.cfg["traducere"], stop, text=text, limba=limba)
		if not rez or not rez[0].strip():
			self.etapa_esec = "traducere"
			e = getattr(self, "eroare", None)
			semn = (getattr(e, "fel", "lipsa"), getattr(e, "cod", None))
			if semn != getattr(self, "traducere_spusa", None):
				self.traducere_spusa = semn
				_jurnal("translation unavailable: %s HTTP %s; retry with provider backoff" % semn)
			return ""
		if getattr(text, "replici", ()):
			# Lot sends each distinct line once. Restore repetitions at their own timestamps.
			linii = dict.fromkeys(t for t, _ in text.replici)
			if len(linii) != len(rez) or not all(t.strip() for t in rez):
				self.etapa_esec = "traducere"
				return ""
			traduse = dict(zip(linii, rez))
			replici = tuple((traduse[t], start) for t, start in text.replici)
			rez = [TextAudio(" ".join(t for t, _ in replici), replici=replici)]
		if limba != self.cfg["tinta"] and self.T.netradusa(text, rez[0]):
			self.etapa_esec = "traducere"
			raise self.T.EroareTraducere(self.T.E_RASPUNS, _t("Serviciul a întors textul netradus. Reîncerc automat."))
		if rez and not getattr(self, "_traducere_jurnal_pusa", False):
			self._traducere_jurnal_pusa = True
			_jurnal("speech translated: %s -> %s chars %d" % (limba, self.cfg["tinta"], len(rez[0])))
		return rez[0] if rez else ""


class DateAudio(bytes):
	def __new__(cls, date, durata):
		d = bytes.__new__(cls, date)
		d.durata = durata
		return d


class CadruAudio(tuple):
	def __new__(cls, date, fel, inceput, sfarsit, pts=None):
		c = tuple.__new__(cls, (DateAudio(date, sfarsit - inceput), fel))
		c.inceput, c.sfarsit = inceput, sfarsit
		c.pts = pts
		return c


class BucataAudio(tuple):
	"""The first four fields remain compatible with passive capture readers."""
	def __new__(cls, la, date, fel, versiune, durata, pts=None, domeniu="pes", pozitie=None):
		c = tuple.__new__(cls, (la, date, fel, versiune))
		c.pozitie = pozitie		# start in seconds of the stream read (the cuts of the long windows)
		c.interval = {"inceput": la - durata, "sfarsit": la,
			"pts_inceput": pts, "pts_sfarsit": None if pts is None else pts + int(durata * 90000), "pts_domeniu": domeniu}
		return c


class TextAudio(str):
	def __new__(cls, text, inceput=None, sfarsit=None, final=True, cuvinte=(), replici=()):
		t = str.__new__(cls, text)
		t.inceput, t.sfarsit, t.final = inceput, sfarsit, final
		t.cuvinte = cuvinte
		t.replici = replici
		return t


def marcajeRecunoastere(j, text):
	# Optional verbose ASR timestamps enrich the already validated VRL text.
	# A provider without timestamps remains a whole-window hypothesis.
	if not isinstance(j, dict):
		return TextAudio(text)
	segmente = j.get("segments")
	inceput = sfarsit = None
	replici = ()
	if isinstance(segmente, list) and 0 < len(segmente) <= 64:
		limite = [(s.get("start"), s.get("end")) for s in segmente if isinstance(s, dict)]
		if (len(limite) == len(segmente) and all(isinstance(s.get("text"), str) for s in segmente) and
			re.findall(r"\w+", " ".join(s["text"] for s in segmente).casefold()) == re.findall(r"\w+", text.casefold()) and
			all(type(a) in (int, float) and type(b) in (int, float) and
			math.isfinite(a) and math.isfinite(b) and 0 <= a <= b <= 60 for a, b in limite)):
			inceput, sfarsit = min(a for a, b in limite), max(b for a, b in limite)
			if (1 < len(segmente) <= 6 and all(a < b for a, b in limite) and
				all(x[1] <= y[0] for x, y in zip(limite, limite[1:]))):
				replici = tuple((s["text"].strip(), s["start"] - inceput) for s in segmente)
	cuvinte = j.get("words", [])
	if (not isinstance(cuvinte, list) or len(cuvinte) > 256 or any(not isinstance(c, dict) or
		not isinstance(c.get("word"), str) or type(c.get("start")) not in (int, float) or
		type(c.get("end")) not in (int, float) or not math.isfinite(c["start"]) or not math.isfinite(c["end"]) or
		not 0 <= c["start"] <= c["end"] <= 60 for c in cuvinte)):
		cuvinte = []
	return TextAudio(text, inceput, sfarsit, j.get("is_final") is not False,
		tuple((c["word"], c["start"], c["end"]) for c in cuvinte), replici)


def taieLaLiniste(pcm, de_la, pas):
	"""16 kHz mono s16le -> (the part from second de_la to the cut, de_la, cut, mean level, silence around the cut in s).
	The cut: the quietest 200 ms after second `pas` (the end when the window is shorter)."""
	esantioane = array.array("h")
	esantioane.frombytes(pcm[:len(pcm) // 2 * 2])
	n, bloc = len(esantioane), 800		# blocks of 50 ms, one sample of four measured
	nivele = []
	for i in range(0, n - bloc + 1, bloc):
		b = esantioane[i:i + bloc:4]
		nivele.append(sum(map(abs, b)) / float(len(b)))
	durata = n / 16000.0
	de_la = min(max(0.0, de_la), durata)
	primul = int(de_la * 20)
	if pas is None or durata < pas + 0.4 or len(nivele) < 8:
		taietura = durata
	else:
		start = max(primul + 4, int(pas * 20))
		optiuni = [(sum(nivele[i:i + 4]), -i) for i in range(start, len(nivele) - 3)]
		taietura = (-min(optiuni)[1] + 2) / 20.0 if optiuni else durata
	bune = nivele[primul:max(primul + 1, int(taietura * 20))]
	nivel = sum(bune) / float(len(bune)) if bune else 0.0
	# how long it is quiet around the cut
	prag = max(PRAG_LINISTE, 0.12 * nivel)
	k = min(len(nivele) - 1, int(taietura * 20))
	liniste = 0
	i = k
	while i >= primul and i >= 0 and nivele[i] < prag:
		liniste += 1
		i -= 1
	i = k + 1
	while i < len(nivele) and nivele[i] < prag:
		liniste += 1
		i += 1
	return (esantioane[int(de_la * 16000):int(taietura * 16000)].tobytes(), de_la, taietura, nivel, liniste / 20.0)


class RezultatAudio(tuple):
	def __new__(cls, text, delay, serv, versiune, interval):
		r = tuple.__new__(cls, (text, delay, serv, versiune))
		r.interval = interval
		return r


def durataWav(date):
	if len(date) >= 44 and date[:4] == b"RIFF" and date[8:12] == b"WAVE" and date[36:40] == b"data":
		rata_octeti = struct.unpack_from("<I", date, 28)[0]
		if rata_octeti:
			return min(60.0, (len(date) - 44) / float(rata_octeti))
	return BUCATA_S


def cuvinteValidate(text, interval):
	timpi = interval.get("cuvinte", ())
	tokeni = re.findall(r"\w+", str(text).casefold())
	return bool(timpi) and len(timpi) == len(tokeni) and all(
		re.findall(r"\w+", word.casefold()) == [token] and
		interval["inceput"] - 0.1 <= a < b <= interval["sfarsit"] + 0.1
		for (word, a, b), token in zip(timpi, tokeni)) and all(
		a[1] <= b[1] and a[2] <= b[2] for a, b in zip(timpi, timpi[1:]))


def repliciAudio(text, curat, interval, taiate):
	"""Keep exact source lines and relative offsets for one translation batch."""
	if not curat or interval.get("pts_inceput") is None:
		return curat
	replici = ()
	if cuvinteValidate(curat, interval):
		# A single ASR segment can contain two speakers separated by a pause.
		timpi = interval["cuvinte"]
		indici = [i for i in range(1, len(timpi)) if timpi[i][1] - timpi[i-1][2] >= 0.45]
		if 0 < len(indici) <= 5:
			tokeni = list(re.finditer(r"\w+", curat))
			if len(tokeni) != len(timpi):
				return curat
			inceputuri = [(0, 0)] + [(tokeni[i].start(), timpi[i][1] - interval["inceput"]) for i in indici]
			replici = tuple((curat[a:b].strip(), t) for (a, t), (b, _) in
				zip(inceputuri, inceputuri[1:] + [(len(curat), 0)]))
	if not replici and not taiate and getattr(text, "replici", ()):
		de = interval["inceput"] - interval["captura_inceput"]
		if abs(de - text.inceput) < 0.001 and text.sfarsit <= interval["captura_sfarsit"] - interval["captura_inceput"] + 0.001:
			replici = text.replici
	if (not replici or any(not t or "\n" in t or "\r" in t for t, _ in replici) or
		replici[-1][1] >= interval["sfarsit"] - interval["inceput"] or
		" ".join(t for t, _ in replici) != curat or
		any(b[1] - a[1] < 0.8 for a, b in zip(replici, replici[1:]))):
		return curat
	return TextAudio(curat, replici=replici)


def ipotezaLaCeas(vechi, interval):
	# Read timestamps jitter with demux batching. Map the previous words to the
	# current capture clock using the two audio PTS, never a decoder's low bits.
	if not vechi or any(vechi[0].get(k) != interval.get(k) for k in ("epoca", "versiune", "pts_domeniu")):
		return None
	precedent, anterior, final = vechi
	if precedent.get("pts_inceput") is None or interval.get("pts_inceput") is None:
		return vechi
	delta = distantaPts(precedent["pts_inceput"], interval["pts_inceput"])
	decalaj = interval["inceput"] + delta - precedent["inceput"]
	return (dict(precedent, inceput=precedent["inceput"] + decalaj, sfarsit=precedent["sfarsit"] + decalaj,
		cuvinte=tuple((c, a + decalaj, b + decalaj) for c, a, b in precedent.get("cuvinte", ()))), anterior, final)


def faraSuprapunere(vechi, text, interval):
	"""Deduplicate only adjacent overlapping audio, never repeated nonoverlapping words.

	An update of the same interval replaces a partial hypothesis, including its
	corrections. Text edits are not appended to an already translated sentence.
	"""
	vechi = ipotezaLaCeas(vechi, interval)
	if not vechi or interval["inceput"] >= vechi[0]["sfarsit"] - 0.01:
		return str(text)
	precedent, anterior, final = vechi
	if abs(interval["inceput"] - precedent["inceput"]) < 0.05:
		if final and not getattr(text, "final", True):
			return ""
		return "" if str(text) == anterior and final == getattr(text, "final", True) else str(text)
	vechi_cuv = re.findall(r"\w+", anterior.casefold())
	noi = list(re.finditer(r"\w+", str(text)))
	cuv = [m.group().casefold() for m in noi]
	vechi_timpi, timpi = precedent.get("cuvinte", ()), interval.get("cuvinte", ())
	# Without word time evidence, preserve words. A lexical coincidence in an
	# overlap can be a real repeated utterance, not recognition of old audio.
	if not cuvinteValidate(anterior, precedent) or not cuvinteValidate(text, interval):
		return str(text)
	for n in range(min(len(vechi_cuv), len(cuv), 80), 0, -1):
		if (vechi_cuv[-n:] == cuv[:n] and all(abs(a[1] - b[1]) <= 0.12 and
			abs(a[2] - b[2]) <= 0.12 and min(a[2], b[2]) - max(a[1], b[1]) > 0 and
			min(a[2], b[2]) - max(a[1], b[1]) >= 0.5 * min(a[2] - a[1], b[2] - b[1])
			for a, b in zip(vechi_timpi[-n:], timpi[:n]))):
			interval["taiate"] = n
			return str(text)[noi[n].start():] if n < len(noi) else ""
	return str(text)


def distantaPts(a, b, modulo=1 << 33):
	return ((a - b + modulo // 2) % modulo - modulo // 2) / 90000.0


def ptsAudio(date):
	# Full 33-bit PTS with marker/header checks. The old low-31-bit sound
	# guard remains separate: its clock must never be treated as monotonic time.
	i = 0
	while True:
		i = date.find(b"\x00\x00\x01", i)
		if i < 0 or i + 14 > len(date):
			return None
		sid = date[i + 3]
		p = date[i + 9:i + 14]
		if ((0xc0 <= sid <= 0xdf or sid == 0xbd) and date[i + 6] & 0xc0 == 0x80 and
			date[i + 7] & 0x80 and date[i + 8] >= 5 and p[0] >> 4 in (2, 3) and
			p[0] & p[2] & p[4] & 1):
			return ((p[0] >> 1 & 7) << 30) | (p[1] << 22) | ((p[2] >> 1) << 15) | (p[3] << 7) | (p[4] >> 1)
		i += 4


class RepereAudio:
	def __init__(self):
		self.origine = None
		self.antet = b""

	def citeste(self, date, offset):
		date = self.antet + date
		pts = ptsAudio(date)
		self.antet = date[-13:]
		if pts is None:
			return False
		nou = pts - int(offset * 90000)
		salt = self.origine is not None and abs(distantaPts(nou, self.origine)) > 2.0
		self.origine = nou
		return salt

	def bucata(self, cadru, total, la, versiune, domeniu="pes"):
		audio, fel = cadru
		pts = cadru.pts
		return BucataAudio(la - max(0, total - cadru.sfarsit), audio, fel, versiune,
			cadru.sfarsit - cadru.inceput, pts, domeniu, cadru.inceput)


class PacheteAudio:
	"""Bounded PES packet boundaries; payload decoding stays with the radio parser."""
	def __init__(self):
		self.tampon = bytearray()

	def adauga(self, date):
		self.tampon.extend(date[:65536])
		b = self.tampon
		rez = []
		while len(b) >= 6:
			i = b.find(b"\x00\x00\x01")
			if i < 0:
				del b[:-2]
				break
			if i:
				del b[:i]
			if len(b) < 6:
				break
			lungime = 6 + int.from_bytes(b[4:6], "big")
			if lungime == 6:
				# Audio PES normally carries a length. Never let a malformed
				# zero-length packet hold an unbounded elementary stream.
				del b[:6]
				continue
			if len(b) < lungime:
				break
			rez.append(bytes(b[:lungime]))
			del b[:lungime]
		if len(b) > 65541:
			b.clear()
		return rez


class Anulare(object):
	# Per chunk: seek and age also cancel fallbacks between network calls.
	def __init__(self, lucrator, versiune, la):
		self.lucrator, self.versiune, self.la = lucrator, versiune, la
		self.varsta = getattr(lucrator, "max_varsta", MAX_VARSTA)
		self.max_varsta = self.varsta

	def modelFlash(self, flash):
		if self.is_set():
			return
		self.max_varsta = self.varsta + TERMEN_GEMINI_FLASH if flash else self.varsta
		self.lucrator.flash_pana = self.la + self.max_varsta if flash else 0

	def is_set(self):
		w = self.lucrator
		return w.stop.is_set() or w.versiune != self.versiune or self.ramas() < 0

	def ramas(self):
		"""seconds until the chunk is too old to be shown (a longer request would be thrown away)"""
		return self.max_varsta - (self.lucrator.ceas() - self.la)


def faraEcou(text, inainte):
	"""PRP2112A (.107, 21.12: the same sentence twice, one window apart): a model given the end of the window before as
	context may write it again when it hears little; what only repeats it (4 words or more) is taken away"""
	if not text or not inainte:
		return text
	vechi, noi = re.findall(r"\w+", inainte.casefold()), list(re.finditer(r"\w+", text))
	cuv = [m.group().casefold() for m in noi]
	if len(cuv) >= 4 and any(vechi[i:i + len(cuv)] == cuv for i in range(len(vechi) - len(cuv) + 1)):
		return ""
	for n in range(min(len(vechi), len(cuv) - 1), 3, -1):
		if vechi[-n:] == cuv[:n]:
			return text[noi[n].start():]
	return text


class Lucrator(object):
	# Exactly one recognition worker. Old channel jobs must exit before a new one starts.
	def __init__(self, cfg, motor=None, ceas=time.monotonic):
		self.stop = threading.Event()
		self.intrare = queue.Queue(2)
		self.iesire = queue.Queue(2)
		self.ceas = ceas
		self.motor = motor or Motor(cfg, ceas=ceas)
		self.versiune = 0
		self.fir = threading.Thread(target=self._lucru, name="HdsVorbire", daemon=True)
		self.epoca_audio = id(self)
		self.flash_pana = 0
		pasi = [PAS_SERVICIU.get(c["serviciu"], BUCATA_S) for c in cfg.get("recunoastere", ()) if c.get("cheie")]
		self.prima_audio = PRIMA_AUDIO_S
		self.pas_audio = BUCATA_S
		if pasi and cfg.get("unde", "internet") == "internet":
			# Keep a small margin for batched reads on fast services. The shared
			# service clock still enforces the request interval across zaps.
			pas = min(pasi)
			self.pas_audio = min(BUCATA_S, pas + 0.05) if pas < BUCATA_S else pas
		self.fraze = bool(cfg.get("propozitii"))
		self.max_varsta = MAX_VARSTA
		self.suprapunere_audio = SUPRAPUNERE_S
		if self.fraze:
			self.pas_audio, self.suprapunere_audio, self.max_varsta = FRAZE_PAS_S, FRAZE_CAUTA_S, FRAZE_MAX_VARSTA
		self.flux = None
		if self.fraze and cfg.get("unde") == "receptor":
			from Components import HdsVorbireLocala as L
			self.flux = L.Flux(cfg.get("limba_audio", ""), self._dinFlux, ceas)
			self.pas_audio, self.suprapunere_audio = L.BUCATA_S, 0.0
			self.intrare, self.iesire = queue.Queue(40), queue.Queue(40)
		self.taiat_la = None	# (stream second of the last cut, audio epoch): the next window starts there
		self.ultima_ipoteza = None
		self.ordine = 0
		self.diagnostic = (0, {})
		self._jurnal_dupa = {}
		_lucratori.add(self)

	def _masoara(self, interval, motiv, eroare=None):
		"""Publish one completed window, including drops that never reach the display queue."""
		versiune = interval["versiune"]
		if self.stop.is_set() or versiune != self.versiune:
			return
		acum = self.ceas()
		start = interval["captura_inceput"]
		sfarsit = interval["captura_sfarsit"]
		cerere = interval.get("cerere_inceput", acum)
		traducere = interval.get("traducere_inceput", acum)
		def ms(s):
			return max(0, round(s * 1000))
		# Network and pacing are parts of recognition, not additional delays.
		incercari = interval.get("incercari", ())
		d = dict(motiv=motiv, captura_ms=ms(sfarsit - start), coada_ms=ms(cerere - sfarsit),
			recunoastere_ms=ms(interval.get("cerere_sfarsit", acum) - cerere),
			ritm_ms=ms(getattr(self.motor, "ritm_s", 0)) if "cerere_inceput" in interval else 0,
			retea_ms=ms(sum(b - a for _, a, b in incercari)), cereri=len(incercari),
			traducere_ms=ms(interval.get("traducere_sfarsit", acum) - traducere), total_ms=ms(acum - start))
		if incercari:
			d["serviciu"] = incercari[-1][0]
		if motiv in ("recunoastere", "traducere", "model", "cota"):
			if eroare is None:
				eroare = getattr(self.motor, "eroare", None)
			cod = getattr(eroare, "cod", None)
			if type(cod) is int:
				d["http"] = cod
			fel = getattr(eroare, "fel", None)
			feluri = getattr(getattr(self.motor, "T", None), "FELURI_EROARE", ())
			if fel in feluri:
				d["fel"] = fel
			lant = getattr(self.motor, "tr" if motiv == "traducere" else "rec", None)
			pauze = [(t, cauza) for t, cauza, _ in getattr(lant, "blocat", {}).values() if t and t > acum]
			if pauze and eroare is None and motiv in ("recunoastere", "traducere"):
				pana, cauza = min(pauze)
				d.update(motiv="pauza_" + motiv, pauza_ms=ms(pana - acum))
				if cauza in feluri:
					d["fel"] = cauza
		self.diagnostic = (versiune, d)
		if acum >= self._jurnal_dupa.get(d["motiv"], 0):
			self._jurnal_dupa[d["motiv"]] = acum + 60
			_jurnal("speech timing: %s" % d)

	def _lucru(self):
		while not self.stop.is_set():
			try:
				bucata = self.intrare.get(timeout=0.1)
				versiune = self.versiune
				la, date, fel = bucata[:3]
				if len(bucata) == 4 and bucata[3] != versiune:
					continue
			except queue.Empty:
				continue
			interval = dict(getattr(bucata, "interval", {
				"inceput": la - (durataWav(date) if fel == "wav" else getattr(date, "durata", BUCATA_S)), "sfarsit": la,
				"pts_inceput": None, "pts_sfarsit": None}))
			interval.update(epoca=self.epoca_audio, versiune=versiune)
			interval.update(captura_inceput=interval["inceput"], captura_sfarsit=interval["sfarsit"])
			if self.stop.is_set() or versiune != self.versiune:
				continue
			if self.flux is not None:
				try:
					if not self.flux.adauga(date, fel, interval, interval["sfarsit"] - interval["inceput"], self.intrare.qsize() * self.pas_audio):
						while not self.intrare.empty():
							self.intrare.get_nowait()
				except Exception as e:
					if getattr(self, "spus", None) != e.__class__.__name__:
						self.spus = e.__class__.__name__
						_jurnal("speech on the receiver: %s: %s" % (e.__class__.__name__, str(e)[:160]))
				continue
			anulare = Anulare(self, versiune, interval["inceput"])
			if anulare.is_set():
				self._masoara(interval, "expirat_coada")
				continue
			if self.fraze:
				try:
					self._fraza(bucata, interval, anulare)
				except Exception as e:
					if anulare.is_set():
						continue		# the film jumped or the channel changed while this window was being read
					if getattr(self, "spus", None) != e.__class__.__name__:
						self.spus = e.__class__.__name__
						_jurnal("speech window failed: %s: %s" % (e.__class__.__name__, str(e)[:160]))
					if not self.stop.is_set() and versiune == self.versiune:
						puneUltima(self.iesire, ("", 0, getattr(self.motor, "etapa_esec", "") or "serviciu", versiune))
				continue
			etapa = "recunoastere"
			try:
				interval["cerere_inceput"] = self.ceas()
				text, limba, serv = self.motor.recunoaste(date, fel, anulare)
				interval["cerere_sfarsit"] = self.ceas()
				if text and anulare.max_varsta > MAX_VARSTA:
					interval["max_varsta"] = anulare.max_varsta
				interval["incercari"] = tuple(m for m in getattr(self.motor, "masurari", ()) if m[1] >= interval["cerere_inceput"])
				if anulare.is_set():
					self._masoara(interval, "expirat_recunoastere")
					continue
				# Verbose segment offsets are relative to the submitted audio window.
				interval["cuvinte"] = tuple((c, interval["inceput"] + a, interval["inceput"] + b)
					for c, a, b in getattr(text, "cuvinte", ()) if b <= interval["sfarsit"] - interval["inceput"] + 0.1)
				de, pana = getattr(text, "inceput", None), getattr(text, "sfarsit", None)
				durata = interval["sfarsit"] - interval["inceput"]
				if de is not None and pana is not None and 0 <= de <= pana <= durata + 0.1:
					interval["inceput"] += de
					interval["sfarsit"] = interval["inceput"] + pana - de
					if interval["pts_inceput"] is not None:
						interval["pts_inceput"] += int(de * 90000)
						interval["pts_sfarsit"] = interval["pts_inceput"] + int((pana - de) * 90000)
				ipoteza = dict(interval)
				curat = faraSuprapunere(self.ultima_ipoteza, text, interval)
				if not curat and text and not getattr(text, "final", True):
					continue
				taiate = interval.pop("taiate", 0)
				if curat and cuvinteValidate(text, ipoteza):
					timpi = interval["cuvinte"][taiate:]
					decalaj = max(0, timpi[0][1] - interval["inceput"])
					interval["inceput"] += decalaj
					interval["sfarsit"] = min(interval["sfarsit"], timpi[-1][2])
					interval["cuvinte"] = timpi
					if interval["pts_inceput"] is not None:
						interval["pts_inceput"] += int(decalaj * 90000)
						interval["pts_sfarsit"] = interval["pts_inceput"] + int((interval["sfarsit"] - interval["inceput"]) * 90000)
				if curat:
					etapa = "traducere"
				interval["traducere_inceput"] = self.ceas()
				tradus = self.motor.traduce(repliciAudio(text, curat, interval, taiate), limba, anulare) if curat else ""
				interval["traducere_sfarsit"] = self.ceas()
				if anulare.is_set():
					self._masoara(interval, "expirat_" + etapa)
				else:
					if text and (tradus or not curat):
						self.ultima_ipoteza = (ipoteza, str(text), getattr(text, "final", True))
					if text and not curat:
						self._masoara(interval, "suprapunere")
						continue
					if curat:
						motiv = "text" if tradus else "traducere"
					elif serv in ("model", "cota", "oprit"):
						motiv = serv
					else:
						motiv = "recunoastere" if serv == "serviciu" else "tacere"
					self._masoara(interval, motiv)
					self.ordine += 1
					interval.update(ordine=self.ordine, final=getattr(text, "final", True), gata=self.ceas())
					if curat and not tradus:
						# TRS1912A: every translation service failed: the recognised text goes on screen in its own
						# language (marked by serv "traducere"), never hidden
						serv = "traducere"
						tradus = str(curat)
					puneUltima(self.iesire, RezultatAudio(tradus, self.ceas() - interval["inceput"], serv, versiune, interval))
			except Exception as e:
				if getattr(self, "spus", None) != e.__class__.__name__:
					self.spus = e.__class__.__name__
					_jurnal("speech step failed: %s %s" % (etapa, e.__class__.__name__))
				if anulare.is_set():
					self._masoara(interval, "expirat_" + etapa)
				else:
					self._masoara(interval, etapa, e)
					puneUltima(self.iesire, ("", 0, "traducere" if etapa == "traducere" else "serviciu", versiune))
		self.goleste()
		if hasattr(self.motor, "inchide"):
			self.motor.inchide()

	def _dinFlux(self, text, interval, pauza):
		"""PRP2112A: words recognised on the receiver; thread of HdsVorbireLocala.Flux"""
		if self.stop.is_set() or interval.get("versiune") != self.versiune:
			return
		self.ordine += 1
		interval.update(brut=True, flux=True, pauza=pauza, sigur=True, ordine=self.ordine, final=True, gata=self.ceas(), max_varsta=self.max_varsta,
			limba=self.flux.limba)
		puneUltima(self.iesire, RezultatAudio(text, self.ceas() - interval["inceput"], "receptor" if text else "liniste",
			interval["versiune"], interval))

	def _fraza(self, bucata, interval, anulare):
		"""PRP2112A: one long window: decoded, cut at its quietest point, written down; the text goes out as spoken
		(interval["brut"]), the sentences and the translation are made on the main loop side (HdsFraze)"""
		la, date, fel = bucata[:3]
		wav = (self.motor.conversie if hasattr(self.motor, "conversie") else converteste)(date, fel, anulare,
			max_s=FRAZE_PAS_S + FRAZE_CAUTA_S + 1.0)
		pozitie = getattr(bucata, "pozitie", None)
		de_la = 0.0
		if pozitie is not None and self.taiat_la is not None and 0 <= self.taiat_la - pozitie <= FRAZE_CAUTA_S + 0.6:
			de_la = self.taiat_la - pozitie
		pcm, de_la, pana, nivel, liniste = taieLaLiniste(wav[44:], de_la, FRAZE_PAS_S if self.suprapunere_audio else None)
		self.taiat_la = None if pozitie is None else pozitie + pana
		interval["sfarsit"] = min(interval["sfarsit"], interval["inceput"] + pana)
		interval["inceput"] += de_la
		if interval["pts_inceput"] is not None:
			interval["pts_inceput"] += int(de_la * 90000)
			interval["pts_sfarsit"] = interval["pts_inceput"] + int((pana - de_la) * 90000)
		interval.update(brut=True, pauza=liniste >= FRAZE_LINISTE_S, sigur=liniste >= 0.3, nivel=int(nivel))
		text, limba, serv = "", "", "liniste"
		if nivel >= PRAG_LINISTE and len(pcm) > 16000:
			interval["cerere_inceput"] = self.ceas()
			text, limba, serv = self.motor.recunoaste(wavPcm(pcm, 16000, 1), "wav", anulare)
			interval["cerere_sfarsit"] = self.ceas()
			interval["incercari"] = tuple(m for m in getattr(self.motor, "masurari", ()) if m[1] >= interval["cerere_inceput"])
			if anulare.max_varsta > self.max_varsta:
				interval["max_varsta"] = anulare.max_varsta
		if anulare.is_set():
			return
		interval.setdefault("max_varsta", self.max_varsta)
		text = faraEcou(str(text), getattr(self.motor, "context_vorbire", ""))
		if text:
			self.motor.context_vorbire = text[-FRAZE_CONTEXT:].replace('"', "'")
		self.ordine += 1
		interval.update(ordine=self.ordine, final=True, gata=self.ceas(), limba=limba)
		if self.ordine <= 3 or not self.ordine % 20:
			_jurnal("window %d: %.1f s of sound (level %d, %.2f s quiet at the cut), %s %.1f s, %s, %d letters, out %.1f s after "
				"its start" % (self.ordine, pana - de_la, nivel, liniste, serv, interval.get("cerere_sfarsit", 0) -
				interval.get("cerere_inceput", 0), limba or "-", len(text), self.ceas() - interval["inceput"]))
		puneUltima(self.iesire, RezultatAudio(text, self.ceas() - interval["inceput"], serv, interval["versiune"], interval))

	def goleste(self):
		self.versiune += 1
		self.flash_pana = 0
		self.ultima_ipoteza = None
		self.taiat_la = None
		for q in (self.intrare, self.iesire):
			while True:
				try:
					q.get_nowait()
				except queue.Empty:
					break

	def opreste(self):
		self.stop.set()
		if self.flux is not None:
			self.flux.opreste()
		if hasattr(self.motor, "opreste"):
			self.motor.opreste()
		self.goleste()


def _jurnal(text):
	print("[HdsVorbire] %s" % text)


TACERE_PES_S = 2.0	# a PES filter silent this long (from the start or after a few bytes): a TS filter, or on HiSilicon closed and opened again later
# PRF0112B: on ZGEMMA H8.2H Plus the TS tap of one audio PID woke the reader ~85 times a second with 1-2 packets, and
# each wake ran the whole Python chain (FiltruTs, Pes, Cadre): the HdsVorbireAudio thread took 14-20% of a core. After a
# short read the reader now waits ADUNARE_S so the driver gathers more packets (the 64 KB demux buffer holds ~2 s of
# one audio PID). Chunks for recognition are BUCATA_S long, so the extra wait does not change what is sent or when.
ADUNARE_S = 0.08
CITIRE_SCURTA = 8192
# VRB0712A (07.12.2026, ZGEMMA H8.2H Plus .132, measured with the audio clock of the decoder, getInfo(sUser + 41), read
# every 0.5 s): a PES filter on the audio PID of the decoder's own demux takes the sound once it gets data: the audio
# clock stopped at the first read and stayed stopped after the filter was closed, until the next zap. For the first 20 s
# after a zap such a filter gets nothing (enigma2's radiotext reader, lib/dvb/radiotext.cpp, holds the PID; one opened
# then and kept open stays silent), so the old reader took the sound when it started after that window: on a retry after
# a failure, or when speech was turned on during a programme. A TS filter (DMX_OUT_TSDEMUX_TAP) on that demux did not
# stop the clock (3 probes, in and after the window), but on HiSilicon it is a record channel of the driver
# (lib/dvb/hdspazademux.h; the kernel never opens one for the bitrate either, eDVBBitrateCounter::tsTapAllowed), and on
# the H8 it ended in "no audio frames for 10 s" with the bytes coming, then a retry with the PES filter. Another demux of
# the same tuner has a PID table of its own: a PES filter on demux1 got the audio PID at once, 3 s after a zap, and the
# clock of the decoder ran on (60 s, through the radiotext window and after). So on HiSilicon speech reads the audio PID
# with a PES filter on a demux other than the decoder's (HdsVorbireTV.demuxCitire), checks by the PES clock that it is
# the same stream, closes the filter when it is silent and opens it again after REDESCHIDERE_PES_S, and gives up after
# TACERE_MAX_PES_S (the TV loop tries again later, as before). It never falls back on the decoder's demux: where the other
# demux does not get the transponder (measured on .132 for one transponder of 19.2E), speech hears nothing, the sound of
# the channel stays.
REDESCHIDERE_PES_S = 6.0
TACERE_MAX_PES_S = 90.0
SEMNE_HISILICON = ("/proc/hisi", "/proc/msp", "/usr/bin/hihalt", "/usr/lib/hisilicon")
_placa = {}


def placaHisilicon():
	"""Own cached detection from the board's SDK and device paths, without a distribution-specific capability key."""
	if "hisi" not in _placa:
		import os
		_placa["hisi"] = any(os.path.exists(c) for c in SEMNE_HISILICON)
	return _placa["hisi"]


def ptsDinPes(date):
	"""The PTS (its low 31 bits, 90 kHz, as getInfo(sUser + 41)) of the last audio PES header with a PTS in `date`, or
	None. For the check that the demux read carries the stream the decoder plays."""
	i = len(date) - 14
	while i >= 0:
		i = date.rfind(b"\x00\x00\x01", 0, i + 3)
		if i < 0:
			return None
		sid = date[i + 3]
		if (0xC0 <= sid <= 0xDF or sid == 0xBD) and date[i + 6] & 0xC0 == 0x80 and date[i + 7] & 0x80:
			p = date[i + 9:i + 14]
			return ((((p[0] >> 1) & 7) << 30) | (p[1] << 22) | ((p[2] >> 1) << 15) | (p[3] << 7) | (p[4] >> 1)) & 0x7fffffff
		i -= 1
	return None


class Cititor(object):
	# PES filter first (as the radio bars). On the decoder's demux a PES filter on the audio PID gets nothing for the first
	# 20 s after a zap (the radiotext reader holds it). Where a TS filter is used (not HiSilicon) the reader then takes
	# the TS packets of the PID and unwraps them with FiltruTs into the same PES bytes; on HiSilicon
	# (another demux, see above) it closes the PES filter and opens it again later (see REDESCHIDERE_PES_S).
	def __init__(self, sursa, lucrator, ts_permis=None, numai_ts=False):
		self.sursa, self.lucrator = sursa, lucrator
		self.ts_permis = (not placaHisilicon()) if ts_permis is None else bool(ts_permis)
		self.fir = threading.Thread(target=self._lucru, name="HdsVorbireAudio", daemon=True)
		self.motiv = ""
		self.detaliu = ""	# technical reason for the log, never shown as is
		self.filtru = ""	# "PES" or "TS" while a demux filter is open, "" between (read by the main loop)
		self.ultim_octet = 0.0	# monotonic time of the last bytes read (the sound guard of HdsVorbireTV)
		self.octeti = 0
		self.alt = False	# the filter is on a demux other than the decoder's (set by HdsVorbireTV)
		self.ultim_cadru = 0.0	# monotonic time of the last read with audio frames in it (the sound guard: the stream is there)
		self.numai_ts = bool(numai_ts)	# start on the TS filter (the PES filter took the sound earlier, not HiSilicon)
		self.pts_pes = None	# the PES clock of the stream read, at most once a second, and when (monotonic)
		self.pts_pes_la = 0.0

	def _lucru(self):
		from Components import HdsRadioAnaliza as A
		Pes = A.Pes
		pes, cadre, reper, pachete = Pes(), cadreNoi(self.lucrator), RepereAudio(), PacheteAudio()
		ts = None
		ultim = time.monotonic()
		ultim_audio = ultim
		tacere_de = None	# HiSilicon: since when the PES filter gives nothing (across reopenings)
		redeschideri = 0
		versiune = self.lucrator.versiune
		try:
			if self.lucrator.stop.is_set():
				return
			if self.numai_ts and self.ts_permis and hasattr(self.sursa, "iesire"):
				self.sursa.iesire = A.DMX_OUT_TSDEMUX_TAP
				ts = A.FiltruTs(self.sursa.pid)
			eroare = self.sursa.deschide(self.sursa.cai[0])
			if eroare:
				self.detaliu = eroare
				self.motiv = "sunet"
				return
			self.filtru = "TS" if ts is not None else "PES"
			octeti = 0
			while not self.lucrator.stop.is_set() and not self.motiv:
				# A service change needs a new filter. A break inside the same
				# TS needs only a fresh audio window, keeping the next PES.
				redeschide = versiune != self.lucrator.versiune
				salt = False
				if not redeschide:
					date = self.sursa.citeste(100)
					filtru = ts if ts is not None else getattr(self.sursa, "filtru", None)
					if ts is not None:
						date = ts.adauga(date, continuitate=True)
					if versiune != self.lucrator.versiune:
						continue
					salt = getattr(filtru, "salt", False)
					if salt:
						self.lucrator.goleste()
				if redeschide or salt:
					self.pts_pes, self.pts_pes_la = None, 0.0
					versiune = self.lucrator.versiune
					pes, cadre, reper, pachete = Pes(), cadreNoi(self.lucrator), RepereAudio(), PacheteAudio()
				if redeschide:
					ts = A.FiltruTs(self.sursa.pid) if ts is not None else None
					self.sursa.inchide()
					self.filtru = ""
					eroare = self.sursa.deschide(self.sursa.cai[0])
					if eroare:
						self.detaliu = eroare
						self.motiv = "sunet"
						return
					self.filtru = "TS" if ts is not None else "PES"
					continue
				if date:
					octeti += len(date)
					self.octeti = octeti
					ultim = self.ultim_octet = time.monotonic()
					if ts is None and ultim - self.pts_pes_la >= 1.0:
						pts = ptsDinPes(date)
						if pts is not None:
							self.pts_pes, self.pts_pes_la = pts, ultim
					if tacere_de is not None:
						_jurnal("PES data on %s after %.0f s without data and %d reopenings" % (self.sursa.cai[0],
							ultim - tacere_de, redeschideri))
						tacere_de = None
					numar = cadre.numar
					for pachet in pachete.adauga(date):
						bucati = cadre.adauga(pes.adauga(pachet), ptsAudio(pachet))
						if cadre.salt:
							self.lucrator.goleste()
							versiune = self.lucrator.versiune
							cadre.salt = False
						for bucata in bucati:
							ultim_audio = time.monotonic()
							puneUltima(self.lucrator.intrare, reper.bucata(bucata, cadre.total, ultim_audio, versiune))
					if cadre.numar != numar:
						self.ultim_cadru = time.monotonic()
					if len(date) < CITIRE_SCURTA:
						self.lucrator.stop.wait(ADUNARE_S)
				elif not self.ts_permis and ts is None and time.monotonic() - ultim > TACERE_PES_S:
					self.sursa.inchide()
					self.filtru = ""
					if tacere_de is None:
						tacere_de = ultim
					if time.monotonic() - tacere_de > TACERE_MAX_PES_S:
						# the same text every time (one log line per channel and reason, HdsVorbireTV.jurnalSunet)
						self.detaliu = "%s: no PES data for %.0f s (the demux does not get this transponder, or the PID " \
							"is silent)" % (self.sursa.cai[0], TACERE_MAX_PES_S)
						self.motiv = "sunet"
						break
					if not redeschideri:
						_jurnal("PES filter silent for %.0f s on %s, PID %d: closed and opened again every %.0f s "
							"(HiSilicon: never the decoder's demux, never a TS filter)" % (TACERE_PES_S,
							self.sursa.cai[0], self.sursa.pid, REDESCHIDERE_PES_S))
					if self.lucrator.stop.wait(REDESCHIDERE_PES_S):
						break
					redeschideri += 1
					eroare = self.sursa.deschide(self.sursa.cai[0])
					if eroare:
						self.detaliu = eroare
						self.motiv = "sunet"
						return
					self.filtru = "PES"
					pes, cadre, reper, pachete = Pes(), cadreNoi(self.lucrator), RepereAudio(), PacheteAudio()
					ultim = ultim_audio = time.monotonic()
				elif (self.ts_permis and ts is None and hasattr(self.sursa, "iesire") and
						time.monotonic() - ultim > TACERE_PES_S):
					self.sursa.inchide()
					self.filtru = ""
					self.sursa.iesire = A.DMX_OUT_TSDEMUX_TAP
					eroare = self.sursa.deschide(self.sursa.cai[0])
					if eroare:
						self.detaliu = "TS filter: " + eroare
						self.motiv = "sunet"
						return
					self.filtru = "TS"
					ts = A.FiltruTs(self.sursa.pid)
					pes, cadre, reper, pachete = Pes(), cadreNoi(self.lucrator), RepereAudio(), PacheteAudio()
					ultim = ultim_audio = time.monotonic()
					_jurnal("PES filter silent for %.0f s on %s, TS filter on PID %d" % (TACERE_PES_S, self.sursa.cai[0],
						self.sursa.pid))
				elif time.monotonic() - ultim > 4:
					self.detaliu = "%s: no %s data for 4 s (%d bytes before)" % (self.sursa.cai[0],
						"TS" if ts is not None else "PES", octeti)
					self.motiv = "sunet"
					break
				if time.monotonic() - ultim_audio > faraCadre(self.lucrator):
					self.detaliu = "%s: %d bytes, no audio frames for %d s (%s)" % (self.sursa.cai[0], octeti,
						faraCadre(self.lucrator), cadre.fel or "unknown")
					self.motiv = "format"
					break
		except Exception as e:
			self.detaliu = "reader: %s" % e.__class__.__name__
			self.motiv = "sunet"
		finally:
			self.filtru = ""
			self.sursa.inchide()


class CititorPlayer(object):
	# The main loop posts only private byte copies; framing and WAV work stay here.
	def __init__(self, lucrator):
		self.lucrator = lucrator
		self.intrare = queue.Queue(2)
		self.motiv = ""
		self.detaliu = ""
		self.primite = 0	# player copies received, for the log
		self.ferestre = 0	# windows given to the recogniser
		self.pauza = False	# the film is paused: no sound is not a fault
		self.fir = threading.Thread(target=self._lucru, name="HdsVorbirePlayer", daemon=True)

	def _lucru(self):
		cadre, pcm, semn = cadreNoi(self.lucrator), bytearray(), None
		fraze = getattr(self.lucrator, "fraze", False)
		reper, pcm_pts, prima = RepereAudio(), None, True
		pozitie = 0.0
		ultima = time.monotonic()
		ultim_audio = ultima
		try:
			while not self.lucrator.stop.is_set():
				try:
					d = self.intrare.get(timeout=0.1)
				except queue.Empty:
					if self.pauza:
						ultima = ultim_audio = time.monotonic()
					if time.monotonic() - ultima > (COPIE_LIPSA_FRAZE_S if fraze else 5):
						self.detaliu = "player: no audio copy for %d s (%d received)" % (COPIE_LIPSA_FRAZE_S if fraze else 5, self.primite)
						self.motiv = "sunet"
						return
					continue
				ultima = time.monotonic()
				self.primite += 1
				versiune = d.get("versiune", self.lucrator.versiune)
				if versiune != self.lucrator.versiune:
					continue
				fel, rate, ch = d.get("fel"), d.get("rata", 0), d.get("canale", 0)
				nou = (fel, rate, ch)
				# PRP2112A (.107, 21.12, a film with decoded sound: 18 s of it in 22 s and no window): on a busy receiver the
				# copy has small holes; with long windows they are filled (below, Cadre), not a new start each time
				if nou != semn or (d.get("salt") and not fraze):
					cadre, pcm, semn = cadreNoi(self.lucrator), bytearray(), nou
					reper, pcm_pts, prima, pozitie = RepereAudio(), None, True, 0.0
					# PRP2112A: a hole in a live stream (a segment that came in one burst) loses a piece of sound, not the
					# windows already on their way; a real jump comes with another epoch (HdsVorbireTV.actualizeazaSalt)
					if ("versiune" not in d or d.get("salt_coada")) and not fraze:
						self.lucrator.goleste()
						versiune = self.lucrator.versiune
				date = d.get("date", b"")[:MAX_COPIE]
				pts = d.get("pts90k")
				pts = pts if type(pts) is int and pts >= 0 else None
				if fel == "pcm":
					if not (8000 <= rate <= 96000 and 1 <= ch <= 8):
						continue
					octeti_s = rate * ch * 2
					if pts is not None:
						asteptat = None if pcm_pts is None else pcm_pts + int(len(pcm) * 90000 / octeti_s)
						gol = 0.0 if asteptat is None else distantaPts(pts, asteptat)
						if fraze and abs(gol) <= GOL_MAX_S:
							if gol > 0.02:
								pcm.extend(bytes(int(gol * rate) * ch * 2))		# the hole, as silence: the times stay right
						elif fraze:
							pcm.clear()
							prima = True
							pozitie = 0.0
						elif asteptat is not None and abs(gol) > 2:
							self.lucrator.goleste()
							versiune = self.lucrator.versiune
							pcm.clear()
							prima = True
							pozitie = 0.0
						pcm_pts = pts - int(len(pcm) * 90000 / octeti_s)
					pcm.extend(date)
					while True:
						durata = cadre.prag_initial if prima else cadre.pas + cadre.suprapunere_s
						marime = int(rate * durata) * ch * 2
						if marime + 44 > MAX_AUDIO:
							self.detaliu = "player: PCM %d Hz x %d too large" % (rate, ch)
							self.motiv = "format"
							return
						if len(pcm) < marime:
							break
						la = time.monotonic() - (len(pcm) - marime) / float(octeti_s)
						puneUltima(self.lucrator.intrare, BucataAudio(la, wavPcm(bytes(pcm[:marime]), rate, ch),
							"wav", versiune, marime / float(octeti_s), pcm_pts, "player", pozitie))
						ultim_audio = time.monotonic()
						self.ferestre += 1
						pas = marime - int(rate * cadre.suprapunere_s) * ch * 2
						pozitie += pas / float(octeti_s)
						del pcm[:pas]
						if pcm_pts is not None:
							pcm_pts += int(pas * 90000 / octeti_s)
						prima = False
				else:
					for i in range(0, max(1, len(date)), 65536):
						bucati = cadre.adauga(date[i:i + 65536], None if i else pts)
						if cadre.salt:
							if not fraze:
								self.lucrator.goleste()
								versiune = self.lucrator.versiune
							cadre.salt = False
						for bucata in bucati:
							puneUltima(self.lucrator.intrare, reper.bucata(bucata, cadre.total, time.monotonic(), versiune, "player"))
							ultim_audio = time.monotonic()
							self.ferestre += 1
				if time.monotonic() - ultim_audio > faraCadre(self.lucrator):
					self.detaliu = "player: no audio frames for 10 s (%s %s Hz)" % (semn[0] if semn else "?",
						semn[1] if semn else "?")
					self.motiv = "format"
					return
		except Exception as e:
			self.detaliu = "player: %s" % e.__class__.__name__
			self.motiv = "sunet"
		finally:
			pcm.clear()
			while not self.intrare.empty():
				try:
					self.intrare.get_nowait()
				except queue.Empty:
					break
