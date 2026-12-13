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
import math
from collections import deque

BUCATA_S = 3.2
SUPRAPUNERE_S = 0.4
MAX_FEREASTRA_S = 6.4
MAX_AUDIO = 2 * 1024 * 1024
MAX_VARSTA = 9.0
TERMEN = 3.0
# AS461 (SF8008, 05.12): Gemini (gemini-3.5-flash-lite) answered a 6.4 s chunk correctly in 4.4-4.8 s, 2.7-3.3 s with
# thinkingLevel minimal, so the 3 s limit cut every request ("did not answer in time"). Only Gemini waits longer, never
# past the age of the chunk (Anulare.ramas); Groq keeps TERMEN.
TERMEN_GEMINI = 8.0
# Smallest gap between two request STARTS to one service after a success: the free tiers allow about 20 (Groq) and
# 15 (Gemini) requests a minute. Counted from the start, one chunk every BUCATA_S keeps up whatever the latency up to
# BUCATA_S; counted from the end (until 05.12) 3-5 s + 4.1 s was more than a chunk and the next chunk was thrown away.
PAS_SERVICIU = {"groq": 3.05, "gemini": 4.1, "grok": 3.05}
_ritm_cereri = {}
_ritm_zavor = threading.Lock()
SERVICII = ("groq", "gemini", "grok")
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
_cota_model = {}	# model -> monotonic time until which it is held by a quota answer


def modelGeminiLiber(model, acum, numai_liber=False):
	"""the first Gemini speech model not held by a quota answer, the configured one first; with numai_liber None when
	all the others are held, else the configured model (the quota answer then holds the whole service)"""
	ordine = [model] + [m for m in MODELE_GEMINI_VOCE if m != model]
	for m in ordine:
		if m != model or not numai_liber:
			if _cota_model.get(m, 0) <= acum:
				return m
	return None if numai_liber else model


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def confidentialitate():
	return _t("Subtitrarea postului are prioritate. Pe receptor, sunetul se recunoaște fără internet. Pe calculatorul din casă, sunetul rămâne în rețeaua ta. Pe internet, sunetul pleacă direct la serviciul ales, cu cheia ta. Dacă recunoașterea locală nu este pregătită sau este prea lentă, folosesc serviciul de pe internet. Textul recunoscut trece prin aceeași traducere ca subtitrările. Sunetul nu se păstrează și nu trece prin serverele HD Satelit.")


def drumMeniu():
	"""Where the speech subtitle screen (with the QR code) is on the receiver, in the menu language."""
	return " > ".join(_t(p) for p in ("Menu", "Settings", "Audio & Sound Tracks", "Subtitrări din vorbire"))


def textLipsaCheie():
	return _t("Subtitrări din vorbire: lipsește cheia. Scanează codul din %s și lipește cheia.") % drumMeniu()


def cheiPuse():
	"""{serviciu: True/False} from the key store (never the key); {} when it cannot be read."""
	try:
		d = _traducere().chei().stare()
	except Exception:
		return {}
	return dict((x, bool(d.get("openai")) and _traducere().numeServiciu("openai") == "Grok (xAI)"
		if x == "grok" else bool(d.get(x))) for x in SERVICII)


def initConfig():
	from Components.config import config, ConfigSubsection, ConfigOnOff, ConfigSelection
	if not hasattr(config, "hds_vorbire"):
		from Components.HdsLimbiTraducere import LIMBI_TINTA
		config.hds_vorbire = ConfigSubsection()
		s = config.hds_vorbire
		s.pornit = ConfigOnOff(default=False)
		s.serviciu = ConfigSelection(default="groq", choices=[("gemini", "Gemini"), ("groq", "Groq"), ("grok", "Grok (xAI)")])
		s.limba = ConfigSelection(default="meniu", choices=[("meniu", _t("Limba meniului"))] +
			[(c, _t(n)) for c, n in LIMBI_TINTA])
	s = config.hds_vorbire
	try:
		s.recunoastere
	except (AttributeError, KeyError):
		s.recunoastere = ConfigSelection(default="internet", choices=[("internet", _t("Pe internet")),
			("receptor", _t("Pe receptor")), ("casa", _t("Pe calculatorul din casă"))])
		s.limba_vorbirii = ConfigSelection(default="pista", choices=[("pista", _t("Limba pistei audio")),
			("ro", _t("Romanian")), ("en", _t("English")), ("de", _t("German"))])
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
	ordine = [s.serviciu.value] + [x for x in SERVICII if x != s.serviciu.value]
	return {"tinta": T.limbaMeniului() if s.limba.value == "meniu" else s.limba.value,
		"unde": getattr(getattr(s, "recunoastere", None), "value", "internet"),
		"limba_audio": getattr(getattr(s, "limba_vorbirii", None), "value", "pista"),
		"recunoastere": [configuratieGrok(T) if x == "grok" else T.configuratia(serviciu=x, cheile={}, legaturi={}) for x in ordine],
		"traducere": T.lantul(cheile={}, legaturi={})}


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
			# Un apelant fara ConfigElement pastreaza calea directa.
			if any(not callable(getattr(e, "addNotifier", None)) or
					not callable(getattr(e, "removeNotifier", None)) for e in elemente):
				return _configuratie(T, s)
			for element in elemente:
				element.addNotifier(self.invalideaza, initial_call=False)
				self.elemente.append(element)
			self.texte = [e for e in elemente if isinstance(e, ConfigText)]
			self.radacini = radacini
		# ConfigText.setValue nu cheama changed(); inclusiv atribuirea din web
		# sau load/cancel trebuie observata la urmatorul pas.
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
		# Apelantul poate adauga filmul sau poate schimba copia primita.
		return {"tinta": cfg["tinta"], "unde": cfg["unde"], "limba_audio": cfg["limba_audio"],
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


def notaCota(serviciu, eroare, acum=None, pe_zi=None, eliberare=None):
	"""One chain answered "quota" by every service (on the worker thread). True when it starts a pause (PRAG_COTA in a
	row). pe_zi: every service of the chain answered with its daily limit (only then the pause lasts until a reset);
	None = as the error says. eliberare: seconds until the first of those services is free again (the worker knows it;
	without it, the reset of `serviciu`)."""
	acum = time.monotonic() if acum is None else acum
	pe_zi = getattr(eroare, "pe_zi", False) if pe_zi is None else pe_zi
	_cota["la_rand"] += 1
	if _cota["la_rand"] < PRAG_COTA:
		return False
	durata = PAUZE_COTA_S[min(_cota["pauze"], len(PAUZE_COTA_S) - 1)]
	if pe_zi:
		try:
			durata = max(durata, float(eliberare if eliberare is not None else
				(_traducere().durataBlocarii(eroare, serviciu) or 0)))
		except Exception:
			pass
	# (the wait said by the last service is not used: with another service in the chain that one may be free sooner,
	# and a per-minute wait is never longer than the shortest pause)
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


def notaReusita():
	"""A recognition went through (also the test from the web page, which runs during a pause): no pause, no count."""
	_cota.update(la_rand=0, pauze=0, pana=0.0)


def setariSchimbate():
	_modele_oprite.clear()
	_epoca_modele[0] += 1
	_date.invalideaza()
	# Safe from either thread: these are Python events and queues, not service objects. The workers stop first, so one
	# finishing its chain cannot put back the quota pause just cleared (they check their stop before noting it).
	for lucrator in list(_lucratori):
		lucrator.opreste()
	_cota.update(la_rand=0, pauze=0, pana=0.0, serviciu="")


def ciorna():
	from Components.config import ConfigOnOff, ConfigSelection
	from types import SimpleNamespace
	s = initConfig()
	return SimpleNamespace(pornit=ConfigOnOff(default=s.pornit.value),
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


def salveaza(valori, canal=None):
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
				mem_ok = P.MemorieAlegeri().noteazaSubtitrare(canal, P.VORBIRE)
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


def converteste(date, fel, stop, executabil=None):
	# Only the short private copy is decoded, with one CPU thread. No temporary files.
	exe = executabil or shutil.which("ffmpeg")
	if not exe:
		raise ValueError("conversie")
	format_ = {"adts": "aac", "loas": "loas", "ac3": "ac3", "eac3": "eac3", "mp2": "mp3", "mp3": "mp3"}.get(fel)
	if not format_ or len(date) > MAX_AUDIO or stop.is_set():
		raise ValueError("format")
	p = subprocess.Popen([exe, "-nostdin", "-v", "error", "-threads", "1", "-f", format_, "-i", "pipe:0",
		"-t", str(MAX_FEREASTRA_S + 0.8), "-ac", "1", "-ar", "16000", "-threads", "1", "-f", "s16le", "pipe:1"],
		stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
	try:
		try:
			raw = p.communicate(date, timeout=1.5)[0]
		except subprocess.TimeoutExpired:
			p.kill()
			p.communicate()
			raise ValueError("conversie")
		if p.returncode or stop.is_set() or not raw or len(raw) > int((MAX_FEREASTRA_S + 0.8) * 32000):
			raise ValueError("conversie")
		return wavPcm(raw, 16000, 1)
	finally:
		if p.poll() is None:
			p.kill()
			p.wait()


class Cadre(object):
	# The existing radio header readers give frame boundaries without decoding audio.
	def __init__(self, pas=BUCATA_S):
		from Components import HdsRadioAnaliza as A
		self.A = A
		self.pas = min(MAX_FEREASTRA_S - SUPRAPUNERE_S, max(BUCATA_S, pas))
		self.tampon = bytearray()
		self.date = bytearray()
		self.durata = 0.0
		self.fel = None
		self.loas = None
		self.loas_cadru = b""
		self.numar = 0		# audio frames taken so far (the sound guard: the stream is there between two chunks)
		self.total = 0.0
		self.suprapunere = deque()
		self.prima = True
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
			for fel, antet in (("mp2", A.antet_mp2), ("adts", A.antet_adts), ("ac3", A.antet_ac3), ("eac3", A.antet_eac3), ("loas", A.antet_loas), ("mp3", antetMp3)):
				a = antet(b, i)
				if a:
					break
			if not a:
				i += 1
				continue
			lungime = a[0]
			if i + lungime > len(b):
				break
			marcaj = None
			while self.marcaje and self.marcaje[0][0] <= self.pozitie + i:
				marcaj = self.marcaje.popleft()[1]
			if marcaj is not None:
				nou = marcaj - int(self.total * 90000)
				if self.pts_origine is not None and abs(distantaPts(nou, self.pts_origine)) > 2:
					self.date.clear()
					self.durata = 0.0
					self.suprapunere.clear()
					self.prima = True
					self.salt = True
					rez.clear()
				self.pts_origine = nou
			if self.fel != fel:
				self.date.clear()
				self.durata = 0.0
				self.suprapunere.clear()
				self.prima = True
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
				n = a[3] if fel == "mp3" else 1024 * (1 + (b[i + 6] & 3)) if fel == "adts" else (256 * a[7] if fel == "eac3" else (1152 if fel == "mp2" else 1536))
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
			elif self.durata >= (BUCATA_S if self.prima else self.pas + SUPRAPUNERE_S):
				rez.append(CadruAudio(bytes(self.date), fel, self.total - self.durata, self.total,
					None if self.pts_origine is None else self.pts_origine + int((self.total - self.durata) * 90000)))
				self.prima = False
				while self.suprapunere and self.durata - self.suprapunere[0][1] >= SUPRAPUNERE_S:
					self.durata -= self.suprapunere.popleft()[1]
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
	if re.fullmatch(r'[a-z]{2,3}(?:[-_][a-z]{2,4})?', value):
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


class Motor(object):
	def __init__(self, cfg, trimite=None, ceas=time.monotonic, conversie=converteste, dormi=time.sleep):
		self.cfg, self.ceas = cfg, ceas
		self.T = _traducere()
		self.trimite = trimite or self.T.trimite
		self.conversie = conversie
		self.dormi = dormi
		self.blocat = {}
		self.ritm = {}		# serviciu -> end of the pace after its last success (PAS_SERVICIU, from the request start)
		self.ritm_cereri = _ritm_cereri if ceas is time.monotonic else {}
		self.masurari = []
		self.rec = self.T.Traducator(acum=ceas, cu_trezire=False)
		self.tr = self.T.Traducator(acum=ceas, cu_trezire=False)
		self.local = None

	def opreste(self):
		if self.local is not None:
			self.local.opreste()

	def inchide(self):
		if self.local is not None:
			self.local.inchide()

	def _cerere(self, cfg, date, fel, stop):
		serv = cfg["serviciu"]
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
		body = {"contents": [{"parts": [{"text": ("Translate the spoken words directly into the target language specified below. Silence or music: empty text. Return one JSON object with text (translated words only) and language (the target ISO 639-1 code). Target language: %s" % self.cfg["tinta"])},
			{"inlineData": {"mimeType": mime, "data": base64.b64encode(date).decode("ascii")}}]}],
			"generationConfig": {"temperature": 0, "maxOutputTokens": 512, "responseMimeType": "application/json",
			"responseSchema": {"type": "OBJECT", "properties": {"text": {"type": "STRING"},
				"language": {"type": "STRING"}}, "required": ["text", "language"]}}}
		model = cfg.get("model") or self.T.MODEL_GEMINI_IMPLICIT
		gandire = gandireGemini(model)
		if gandire:
			body["generationConfig"]["thinkingConfig"] = gandire
		return self.T.GEMINI_ADRESA % model, {"x-goog-api-key": cfg["cheie"], "Content-Type": "application/json"}, json.dumps(body).encode("utf-8")

	def _asteaptaRitmul(self, durata, stop):
		"""Wait on the worker thread for the pace of a service (at most `durata`, counted in sleeps, not on the clock,
		so a stopped clock cannot hold it); False when the chunk was cancelled meanwhile (zap, age, stop)."""
		dormit = 0.0
		while dormit < durata:
			if stop.is_set():
				return False
			pas = min(0.05, durata - dormit)
			self.dormi(pas)
			dormit += pas
		return not stop.is_set()

	def _trimiteRecunoastere(self, serv, url, headers, body, termen, stop):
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
			return self.trimite(url, headers, body, termen)
		finally:
			self.masurari.append((serv, inceput, self.ceas()))
			del self.masurari[:-16]

	def _lant(self, lant, stop, executa=None, text="", limba=""):
		T = self.T
		self.eroare = None
		lant = [dict(c, tinta=self.cfg["tinta"], integral=True) for c in lant if not T.ceLipseste(c)] if executa is None else [dict(c, tinta=self.cfg["tinta"]) for c in lant if c.get("cheie")]
		if not lant or stop.is_set():
			return None, None
		m = self.rec if executa else self.tr
		lot = T.Lot([T.Lucrare(lant[0], limba or "auto", [text], [], self.ceas(), lant=lant)])
		toate = {c["serviciu"]: list(c.get("chei") or ([c["cheie"]] if c.get("cheie") else [])) for c in lant}
		_, rez, err, ms, info = m._trimiteLot(lot, toate_cheile=toate, executa=executa, stop=stop, termen_s=TERMEN)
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
		# Ready services first, preserving configured preference within each group.
		# Paced alternatives remain in the chain if the first attempt fails.
		lant.sort(key=lambda c: pas(c) > acum)
		return lant, max(0.0, min(pas(c) for c in lant) - acum)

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
		if not date or len(date) > MAX_AUDIO or stop.is_set():
			return "", "", "oprit"
		if self.cfg.get("unde") == "receptor":
			from Components import HdsVorbireLocala as L
			if self.local is None:
				self.local = L.Client()
			try:
				wav = date if fel == "wav" else self.conversie(date, fel, stop)
				return self.local.recunoaste(wav, self.cfg.get("limba_audio", ""), stop)
			except (ValueError, OSError):
				if stop.is_set():
					return "", "", "oprit"
		elif self.cfg.get("unde") == "casa":
			from Components import HdsVorbireCasa as C
			try:
				wav = date if fel == "wav" else self.conversie(date, fel, stop)
				return C.recunoaste(wav, self.cfg.get("limba_audio", ""), stop)
			except (ValueError, OSError):
				if stop.is_set():
					return "", "", "oprit"
		inceput = {}
		rezerva = set()		# services followed in this chain by another service with a key
		cota_de_la = []		# (serviciu, daily limit) for each "quota" answer in this chain, in order
		def executa(cfg, termen):
			serv = cfg["serviciu"]
			if serv == "gemini":
				# up to TERMEN_GEMINI, never past the age of the chunk, and leaving TERMEN to the next service
				ramas = getattr(stop, "ramas", None)
				if callable(ramas):
					termen = max(termen, min(TERMEN_GEMINI, ramas() - (TERMEN if serv in rezerva else 0)))
				else:
					termen = max(termen, TERMEN_GEMINI)
			try:
				url, headers, body = self._cerere(cfg, date, fel, stop)
			except ValueError:
				raise self.T.EroareTraducere(self.T.E_LIMBA, "format")
			if stop.is_set():
				raise self.T.EroareTraducere(self.T.E_TERMEN, "oprit")
			if serv == "gemini":
				# VOR1112C: Gemini counts the quota PER MODEL (.132, 11.12: the default lite model answered 429 while
				# gemini-3.5-flash answered 200 with the same key). A model held by a quota answer is skipped and the
				# next one asked at once; only when all are held does the service count as held.
				cfg = dict(cfg, model=modelGeminiLiber(cfg.get("model") or self.T.MODEL_GEMINI_IMPLICIT, self.ceas()))
				url, headers, body = self._cerere(cfg, date, fel, stop)
			inceput[serv] = self.ceas()
			r = self._trimiteRecunoastere(serv, url, headers, body, termen, stop)
			cod, raw = r
			model = cfg.get("model") or self.T.MODEL_GEMINI_IMPLICIT
			while serv == "gemini" and cod in (429, 503) and not stop.is_set():
				wait, zilnic = self.T.asteptareDinRaspuns(cod, getattr(r, "antete", {}), raw) if cod == 429 else (None, False)
				if zilnic:
					wait = max(wait or 0, self.T.panaLaMiezulNoptiiPacific())
				_cota_model[model] = self.ceas() + max(wait or 0, 600.0 if cod == 429 else 120.0)
				urmator = modelGeminiLiber(model, self.ceas(), numai_liber=True)
				if not urmator:
					break
				_jurnal("gemini %s answered HTTP %s; trying %s" % (model, cod, urmator))
				cfg = dict(cfg, model=urmator)
				model = urmator
				url, headers, body = self._cerere(cfg, date, fel, stop)
				r = self._trimiteRecunoastere(serv, url, headers, body, termen, stop)
				cod, raw = r
			if serv == "gemini" and gandireRefuzata(cod, raw) and gandireGemini(model) is not None:
				# the thinking level is not known to this model: once more without it, and so from now on
				_fara_gandire.add(model)
				_jurnal("gemini %s refused the thinking setting; sent without it from now on" % model)
				url, headers, body = self._cerere(cfg, date, fel, stop)
				if stop.is_set():
					raise self.T.EroareTraducere(self.T.E_TERMEN, "oprit")
				r = self._trimiteRecunoastere(serv, url, headers, body, termen, stop)
				cod, raw = r
			if cod != 200:
				wait, zilnic = self.T.asteptareDinRaspuns(cod, getattr(r, "antete", {}), raw) if cod == 429 else (None, False)
				if zilnic:
					wait = max(wait or 0, self.T.panaLaMiezulNoptiiPacific() if serv == "gemini" else self.T.panaLaMiezulNoptiiUtc())
				fel_e = self.T.felEroareHttp(serv, cod, raw)
				oprit = self.T.modelOpritInCont(raw) if fel_e == self.T.E_LIPSA else None
				if oprit is not None:
					# AS461: Groq 403 model_permission_blocked_org = Whisper turned off in the user's Groq account
					oprit = oprit or ("whisper-large-v3-turbo" if serv == "groq" else model)
					_modele_oprite[serv] = oprit
					cauza, pas = self.T.textModelOprit(serv, oprit), self.T.textPasModel(serv, oprit)
					raise self.T.EroareTraducere(fel_e, cauza + " " + pas, cod, cauza=cauza, ce_faci=pas)
				if fel_e == self.T.E_COTA:
					cota_de_la.append((serv, bool(zilnic)))
				raise self.T.EroareTraducere(fel_e, "serviciu", cod, wait, zilnic)
			j = jsonRaspuns(raw)
			if serv == "gemini":
				j = jsonRaspuns(textGemini(j))
			text, lang = raspunsRecunoastere(j)
			if serv == "gemini" and text and lang != self.cfg["tinta"]:
				raise ValueError("raspuns: limba tinta incorecta")
			_modele_oprite.pop(serv, None)
			return marcajeRecunoastere(j, text.strip()[:1200]), self.T.cod2(lang), serv
		lant, asteapta = self._libere(self.ceas())
		if not lant and not stop.is_set():
			tinut = self._tinutDeCota(self.ceas())
			if tinut:
				notaCotaLunga(tinut[0], tinut[1])
				return "", "", "cota"
		if asteapta > 0 and not self._asteaptaRitmul(asteapta, stop):
			return "", "", "oprit"
		self._ritm_asteptat = {c["serviciu"]: self.ritm_cereri.get(c["serviciu"], 0) for c in lant} if asteapta else {}
		cu_cheie = [c["serviciu"] for c in lant if c.get("cheie")]
		rezerva.update(cu_cheie[:-1])
		rez, c = self._lant(lant, stop, executa)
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
			cu_cota = set(x[0] for x in cota_de_la)
			if lant and cu_cota and getattr(e, "fel", None) == self.T.E_COTA and \
					cu_cota >= set(x["serviciu"] for x in lant if x.get("cheie")):
				# with every service at its daily limit, the pause lasts until the FIRST of them is free again
				eliberare = min(self.blocat.get(s, 0) for s in cu_cota) - self.ceas()
				if notaCota(cota_de_la[-1][0], e, pe_zi=all(x[1] for x in cota_de_la), eliberare=max(0.0, eliberare)):
					return "", "", "cota"
		return rez or ("", "", "serviciu")

	def traduce(self, text, limba, stop):
		self.etapa_esec = ""
		if not text or stop.is_set():
			return ""
		if limba == self.cfg["tinta"]:
			return text
		rez, c = self._lant(self.cfg["traducere"], stop, text=text, limba=limba)
		if not rez or not rez[0].strip():
			self.etapa_esec = "traducere"
			e = getattr(self, "eroare", None)
			semn = (getattr(e, "fel", "lipsa"), getattr(e, "cod", None))
			if semn != getattr(self, "traducere_spusa", None):
				self.traducere_spusa = semn
				_jurnal("translation unavailable: %s HTTP %s; retry with provider backoff" % semn)
			return ""
		if limba != self.cfg["tinta"] and re.search(r"[^\W\d_]", text, re.UNICODE) and self.T.normalizeaza(rez[0]).casefold() == self.T.normalizeaza(text).casefold():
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
	def __new__(cls, la, date, fel, versiune, durata, pts=None, domeniu="pes"):
		c = tuple.__new__(cls, (la, date, fel, versiune))
		c.interval = {"inceput": la - durata, "sfarsit": la,
			"pts_inceput": pts, "pts_sfarsit": None if pts is None else pts + int(durata * 90000), "pts_domeniu": domeniu}
		return c


class TextAudio(str):
	def __new__(cls, text, inceput=None, sfarsit=None, final=True, cuvinte=()):
		t = str.__new__(cls, text)
		t.inceput, t.sfarsit, t.final = inceput, sfarsit, final
		t.cuvinte = cuvinte
		return t


def marcajeRecunoastere(j, text):
	# Optional verbose ASR timestamps enrich the already validated VRL text.
	# A provider without timestamps remains a whole-window hypothesis.
	if not isinstance(j, dict):
		return TextAudio(text)
	segmente = j.get("segments")
	inceput = sfarsit = None
	if isinstance(segmente, list) and 0 < len(segmente) <= 64:
		limite = [(s.get("start"), s.get("end")) for s in segmente if isinstance(s, dict)]
		if (len(limite) == len(segmente) and all(isinstance(s.get("text"), str) for s in segmente) and
			re.findall(r"\w+", " ".join(s["text"] for s in segmente).casefold()) == re.findall(r"\w+", text.casefold()) and
			all(type(a) in (int, float) and type(b) in (int, float) and
			math.isfinite(a) and math.isfinite(b) and 0 <= a <= b <= 60 for a, b in limite)):
			inceput, sfarsit = min(a for a, b in limite), max(b for a, b in limite)
	cuvinte = j.get("words", [])
	if (not isinstance(cuvinte, list) or len(cuvinte) > 256 or any(not isinstance(c, dict) or
		not isinstance(c.get("word"), str) or type(c.get("start")) not in (int, float) or
		type(c.get("end")) not in (int, float) or not math.isfinite(c["start"]) or not math.isfinite(c["end"]) or
		not 0 <= c["start"] <= c["end"] <= 60 for c in cuvinte)):
		cuvinte = []
	return TextAudio(text, inceput, sfarsit, j.get("is_final") is not False,
		tuple((c["word"], c["start"], c["end"]) for c in cuvinte))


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


def faraSuprapunere(vechi, text, interval):
	"""Deduplicate only adjacent overlapping audio, never repeated nonoverlapping words.

	An update of the same interval replaces a partial hypothesis, including its
	corrections. Text edits are not appended to an already translated sentence.
	"""
	if (not vechi or any(vechi[0].get(k) != interval.get(k) for k in ("epoca", "versiune")) or
		interval["inceput"] >= vechi[0]["sfarsit"] - 0.01):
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
			cadru.sfarsit - cadru.inceput, pts, domeniu)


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

	def is_set(self):
		w = self.lucrator
		return w.stop.is_set() or w.versiune != self.versiune or w.ceas() - self.la > MAX_VARSTA

	def ramas(self):
		"""seconds until the chunk is too old to be shown (a longer request would be thrown away)"""
		return MAX_VARSTA - (self.lucrator.ceas() - self.la)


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
		pasi = [PAS_SERVICIU.get(c["serviciu"], BUCATA_S) for c in cfg.get("recunoastere", ()) if c.get("cheie")]
		self.pas_audio = max(BUCATA_S, min(pasi)) if pasi and cfg.get("unde", "internet") == "internet" else BUCATA_S
		self.ultima_ipoteza = None
		self.ordine = 0
		_lucratori.add(self)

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
			if self.stop.is_set() or self.ceas() - interval["inceput"] > MAX_VARSTA or versiune != self.versiune:
				continue
			anulare = Anulare(self, versiune, interval["inceput"])
			try:
				interval["cerere_inceput"] = self.ceas()
				text, limba, serv = self.motor.recunoaste(date, fel, anulare)
				interval["cerere_sfarsit"] = self.ceas()
				interval["incercari"] = tuple(m for m in getattr(self.motor, "masurari", ()) if m[1] >= interval["cerere_inceput"])
				if anulare.is_set():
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
				if (self.ultima_ipoteza and self.ultima_ipoteza[0].get("versiune") == versiune and
					abs(self.ultima_ipoteza[0]["inceput"] - interval["inceput"]) < 0.05 and
					self.ultima_ipoteza[2] and not getattr(text, "final", True)):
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
				interval["traducere_inceput"] = self.ceas()
				tradus = self.motor.traduce(curat, limba, anulare) if curat else ""
				interval["traducere_sfarsit"] = self.ceas()
				if not anulare.is_set():
					if text and (tradus or not curat):
						self.ultima_ipoteza = (ipoteza, str(text), getattr(text, "final", True))
					if text and not curat:
						continue
					self.ordine += 1
					interval.update(ordine=self.ordine, final=getattr(text, "final", True), gata=self.ceas())
					if curat and not tradus:
						serv = "traducere"
					puneUltima(self.iesire, RezultatAudio(tradus, self.ceas() - interval["inceput"], serv, versiune, interval))
			except Exception as e:
				if getattr(self, "spus", None) != e.__class__.__name__:
					self.spus = e.__class__.__name__
					_jurnal("speech step failed: %s: %s" % (e.__class__.__name__, str(e)[:160]))
				if not self.stop.is_set() and versiune == self.versiune:
					puneUltima(self.iesire, ("", 0, getattr(self.motor, "etapa_esec", "") or "serviciu", versiune))
		self.goleste()
		if hasattr(self.motor, "inchide"):
			self.motor.inchide()

	def goleste(self):
		self.versiune += 1
		self.ultima_ipoteza = None
		for q in (self.intrare, self.iesire):
			while True:
				try:
					q.get_nowait()
				except queue.Empty:
					break

	def opreste(self):
		self.stop.set()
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
		pes, cadre, reper, pachete = Pes(), Cadre(getattr(self.lucrator, "pas_audio", BUCATA_S)), RepereAudio(), PacheteAudio()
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
				if versiune != self.lucrator.versiune:
					versiune = self.lucrator.versiune
					pes, cadre, reper, pachete = Pes(), Cadre(getattr(self.lucrator, "pas_audio", BUCATA_S)), RepereAudio(), PacheteAudio()
					ts = A.FiltruTs(self.sursa.pid) if ts is not None else None
					self.sursa.inchide()
					self.filtru = ""
					eroare = self.sursa.deschide(self.sursa.cai[0])
					if eroare:
						self.detaliu = eroare
						self.motiv = "sunet"
						return
					self.filtru = "TS" if ts is not None else "PES"
				date = self.sursa.citeste(100)
				if versiune != self.lucrator.versiune:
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
					if ts is not None:
						date = ts.adauga(date)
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
					pes, cadre, reper, pachete = Pes(), Cadre(getattr(self.lucrator, "pas_audio", BUCATA_S)), RepereAudio(), PacheteAudio()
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
					pes, cadre, reper, pachete = Pes(), Cadre(getattr(self.lucrator, "pas_audio", BUCATA_S)), RepereAudio(), PacheteAudio()
					ultim = ultim_audio = time.monotonic()
					_jurnal("PES filter silent for %.0f s on %s, TS filter on PID %d" % (TACERE_PES_S, self.sursa.cai[0],
						self.sursa.pid))
				elif time.monotonic() - ultim > 4:
					self.detaliu = "%s: no %s data for 4 s (%d bytes before)" % (self.sursa.cai[0],
						"TS" if ts is not None else "PES", octeti)
					self.motiv = "sunet"
					break
				if time.monotonic() - ultim_audio > 10:
					self.detaliu = "%s: %d bytes, no audio frames for 10 s (%s)" % (self.sursa.cai[0], octeti,
						cadre.fel or "unknown")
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
		self.fir = threading.Thread(target=self._lucru, name="HdsVorbirePlayer", daemon=True)

	def _lucru(self):
		cadre, pcm, semn = Cadre(getattr(self.lucrator, "pas_audio", BUCATA_S)), bytearray(), None
		reper, pcm_pts, prima = RepereAudio(), None, True
		ultima = time.monotonic()
		ultim_audio = ultima
		try:
			while not self.lucrator.stop.is_set():
				try:
					d = self.intrare.get(timeout=0.1)
				except queue.Empty:
					if time.monotonic() - ultima > 5:
						self.detaliu = "player: no audio copy for 5 s (%d received)" % self.primite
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
				if nou != semn or d.get("salt"):
					cadre, pcm, semn = Cadre(getattr(self.lucrator, "pas_audio", BUCATA_S)), bytearray(), nou
					reper, pcm_pts, prima = RepereAudio(), None, True
					if "versiune" not in d or d.get("salt_coada"):
						self.lucrator.goleste()
						versiune = self.lucrator.versiune
				date = d.get("date", b"")[:65536]
				pts = d.get("pts90k")
				pts = pts if type(pts) is int and pts >= 0 else None
				if fel == "pcm":
					if not (8000 <= rate <= 96000 and 1 <= ch <= 8):
						continue
					octeti_s = rate * ch * 2
					marime = int(rate * (BUCATA_S if prima else getattr(self.lucrator, "pas_audio", BUCATA_S) + SUPRAPUNERE_S)) * ch * 2
					if marime + 44 > MAX_AUDIO:
						self.detaliu = "player: PCM %d Hz x %d too large" % (rate, ch)
						self.motiv = "format"
						return
					if pts is not None:
						asteptat = None if pcm_pts is None else pcm_pts + int(len(pcm) * 90000 / octeti_s)
						if asteptat is not None and abs(distantaPts(pts, asteptat)) > 2:
							self.lucrator.goleste()
							versiune = self.lucrator.versiune
							pcm.clear()
							prima = True
						pcm_pts = pts - int(len(pcm) * 90000 / octeti_s)
					pcm.extend(date)
					while len(pcm) >= marime:
						la = time.monotonic() - (len(pcm) - marime) / float(octeti_s)
						puneUltima(self.lucrator.intrare, BucataAudio(la, wavPcm(bytes(pcm[:marime]), rate, ch),
							"wav", versiune, marime / float(octeti_s), pcm_pts, "player"))
						ultim_audio = time.monotonic()
						pas = marime - int(rate * SUPRAPUNERE_S) * ch * 2
						del pcm[:pas]
						if pcm_pts is not None:
							pcm_pts += int(pas * 90000 / octeti_s)
						prima = False
						marime = int(rate * (getattr(self.lucrator, "pas_audio", BUCATA_S) + SUPRAPUNERE_S)) * ch * 2
				else:
					bucati = cadre.adauga(date, pts)
					if cadre.salt:
						self.lucrator.goleste()
						versiune = self.lucrator.versiune
						cadre.salt = False
					for bucata in bucati:
						puneUltima(self.lucrator.intrare, reper.bucata(bucata, cadre.total, time.monotonic(), versiune, "player"))
						ultim_audio = time.monotonic()
				if time.monotonic() - ultim_audio > 10:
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
