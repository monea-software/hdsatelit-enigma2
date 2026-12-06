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

BUCATA_S = 6.4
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
PAS_SERVICIU = {"groq": 3.05, "gemini": 4.1}
SERVICII = ("groq", "gemini")
_lucratori = weakref.WeakSet()
_modele_oprite = {}	# serviciu -> model turned off in the user's account (Groq 403 model_permission_blocked_org)
_epoca_modele = [0]	# +1 when the settings or keys change: the receiver tells about a model again
_fara_gandire = set()	# Gemini models that refused thinkingConfig (HTTP 400): sent without it from then on
_alegere_nativa = False
_cheie_asteptata = 0	# monotonic time until which a key check started from the web page may still save a key


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def confidentialitate():
	return _t("Subtitrarea postului are prioritate și se traduce în limba ta. Dacă rămâne fără text, trece singur la vorbire și revine când reapare subtitrarea. Sunetul canalului pleacă direct la serviciul ales, cu cheia ta. Nu trece prin serverele HD Satelit și nu se păstrează pe receptor. Serviciul îl prelucrează după regulile contului tău.")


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
	return dict((x, bool(d.get(x))) for x in SERVICII)


def initConfig():
	from Components.config import config, ConfigSubsection, ConfigOnOff, ConfigSelection
	if not hasattr(config, "hds_vorbire"):
		config.hds_vorbire = ConfigSubsection()
		s = config.hds_vorbire
		s.pornit = ConfigOnOff(default=False)
		s.serviciu = ConfigSelection(default="groq", choices=[("gemini", "Gemini"), ("groq", "Groq")])
		s.limba = ConfigSelection(default="meniu", choices=[("meniu", _t("Limba meniului"))] +
			[(c, _t(n)) for c, n in _traducere().LIMBI_TINTA])
	return config.hds_vorbire


def _traducere():
	from Components import HdsTraducereSubtitrari
	return HdsTraducereSubtitrari


def _configuratie(T, s):
	ordine = [s.serviciu.value] + [x for x in SERVICII if x != s.serviciu.value]
	return {"tinta": T.limbaMeniului() if s.limba.value == "meniu" else s.limba.value,
		"recunoastere": [T.configuratia(serviciu=x, cheile={}, legaturi={}) for x in ordine],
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
		return {"tinta": cfg["tinta"],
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
					for k in toate.get(serv, []):
						cheie, oprita = T.cheiePentru(serv, c.get("adresa", ""), {serv: k}, legaturi)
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


def setariSchimbate():
	_modele_oprite.clear()
	_epoca_modele[0] += 1
	_date.invalideaza()
	# Safe from either thread: these are Python events and queues, not service objects.
	for lucrator in list(_lucratori):
		lucrator.opreste()


def ciorna():
	from Components.config import ConfigOnOff, ConfigSelection
	from types import SimpleNamespace
	s = initConfig()
	return SimpleNamespace(pornit=ConfigOnOff(default=s.pornit.value),
		serviciu=ConfigSelection(default=s.serviciu.value, choices=list(s.serviciu.choices.choices)),
		limba=ConfigSelection(default=s.limba.value, choices=list(s.limba.choices.choices)))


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
			element = dict(element, salt=True)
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
	format_ = {"adts": "aac", "loas": "loas", "ac3": "ac3", "eac3": "eac3"}.get(fel)
	if not format_ or len(date) > MAX_AUDIO or stop.is_set():
		raise ValueError("format")
	p = subprocess.Popen([exe, "-nostdin", "-v", "error", "-threads", "1", "-f", format_, "-i", "pipe:0",
		"-t", str(BUCATA_S + 0.8), "-ac", "1", "-ar", "16000", "-threads", "1", "-f", "s16le", "pipe:1"],
		stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
	try:
		try:
			raw = p.communicate(date, timeout=1.5)[0]
		except subprocess.TimeoutExpired:
			p.kill()
			p.communicate()
			raise ValueError("conversie")
		if p.returncode or stop.is_set() or not raw or len(raw) > int((BUCATA_S + 0.8) * 32000):
			raise ValueError("conversie")
		return wavPcm(raw, 16000, 1)
	finally:
		if p.poll() is None:
			p.kill()
			p.wait()


class Cadre(object):
	# The existing radio header readers give frame boundaries without decoding audio.
	def __init__(self):
		from Components import HdsRadioAnaliza as A
		self.A = A
		self.tampon = bytearray()
		self.date = bytearray()
		self.durata = 0.0
		self.fel = None
		self.loas = None
		self.loas_cadru = b""


	def adauga(self, date):
		A = self.A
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
			if self.fel != fel:
				self.date.clear()
				self.durata = 0.0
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
			self.date.extend(b[i:i + lungime])
			self.durata += n / float(freq)
			i += lungime
			if len(self.date) > MAX_AUDIO:
				self.date.clear()
				self.durata = 0.0
			elif self.durata >= BUCATA_S:
				rez.append((bytes(self.date), fel))
				self.date.clear()
				self.durata = 0.0
		del b[:i]
		if len(b) > 65536:
			b.clear()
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
		return " ".join(text for text, limba in rez if text)[:1200], next(iter(limbi), "")
	if not isinstance(j, dict):
		raise ValueError("raspuns: obiect asteptat")
	if "text" not in j or "language" not in j:
		raise ValueError("raspuns: text sau limba lipsa")
	text, lang = j["text"], j["language"]
	if not isinstance(text, str) or not isinstance(lang, str):
		raise ValueError("raspuns: text sau limba invalida")
	return text.strip()[:1200], limbaRecunoscuta(lang)


def textGemini(j):
	"""the JSON text of the first Gemini generateContent candidate; any other shape is a bad response (ValueError)"""
	if not isinstance(j, dict):
		raise ValueError("raspuns: obiect Gemini asteptat")
	candidati = j.get("candidates")
	if not isinstance(candidati, list) or not candidati or not isinstance(candidati[0], dict):
		raise ValueError("raspuns: fara candidat")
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
		self.rec = self.T.Traducator(acum=ceas, cu_trezire=False)
		self.tr = self.T.Traducator(acum=ceas, cu_trezire=False)

	def _cerere(self, cfg, date, fel, stop):
		serv = cfg["serviciu"]
		if fel not in ("mp2", "mp3", "wav") and not (fel == "adts" and serv == "gemini"):
			try:
				from Components.HdsVorbireAudio import impacheteaza
				date, fel = impacheteaza(date, fel), "m4a"
			except ValueError:
				date, fel = self.conversie(date, fel, stop), "wav"
		mime = {"mp2": "audio/mpeg", "mp3": "audio/mpeg", "adts": "audio/aac", "wav": "audio/wav", "m4a": "audio/m4a"}[fel]
		if serv == "groq":
			bord = "hds-audio-" + base64.b16encode(__import__("os").urandom(16)).decode("ascii")
			ext = "mpeg" if fel == "mp2" else ("mp3" if fel == "mp3" else ("m4a" if fel == "m4a" else "wav"))
			body = ("--%s\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nwhisper-large-v3-turbo\r\n"
				"--%s\r\nContent-Disposition: form-data; name=\"response_format\"\r\n\r\nverbose_json\r\n"
				"--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.%s\"\r\nContent-Type: %s\r\n\r\n" %
				(bord, bord, bord, ext, mime)).encode("ascii") + date + ("\r\n--%s--\r\n" % bord).encode("ascii")
			return "https://api.groq.com/openai/v1/audio/transcriptions", {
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

	def _lant(self, lant, stop, executa=None, text="", limba=""):
		T = self.T
		self.eroare = None
		lant = [dict(c, tinta=self.cfg["tinta"]) for c in lant if not T.ceLipseste(c)] if executa is None else [dict(c, tinta=self.cfg["tinta"]) for c in lant if c.get("cheie")]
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
		lant = [c for c in rec if self.blocat.get(c["serviciu"], 0) <= acum]
		if lant:
			return lant, 0.0
		pas = dict((c["serviciu"], self.ritm[c["serviciu"]]) for c in rec if c["serviciu"] in self.ritm and
			acum < self.ritm[c["serviciu"]] and self.blocat.get(c["serviciu"], 0) <= self.ritm[c["serviciu"]])
		if not pas:
			return [], 0.0
		pana = min(pas.values())
		return [c for c in rec if pas.get(c["serviciu"], pana + 1) <= pana], pana - acum

	def recunoaste(self, date, fel, stop):
		if not date or len(date) > MAX_AUDIO or stop.is_set():
			return "", "", "oprit"
		inceput = {}
		rezerva = set()		# services followed in this chain by another service with a key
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
			inceput[serv] = self.ceas()
			r = self.trimite(url, headers, body, termen)
			cod, raw = r
			model = cfg.get("model") or self.T.MODEL_GEMINI_IMPLICIT
			if serv == "gemini" and gandireRefuzata(cod, raw) and gandireGemini(model) is not None:
				# the thinking level is not known to this model: once more without it, and so from now on
				_fara_gandire.add(model)
				_jurnal("gemini %s refused the thinking setting; sent without it from now on" % model)
				url, headers, body = self._cerere(cfg, date, fel, stop)
				if stop.is_set():
					raise self.T.EroareTraducere(self.T.E_TERMEN, "oprit")
				r = self.trimite(url, headers, body, termen)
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
				raise self.T.EroareTraducere(fel_e, "serviciu", cod, wait, zilnic)
			j = jsonRaspuns(raw)
			if serv == "gemini":
				j = jsonRaspuns(textGemini(j))
			text, lang = raspunsRecunoastere(j)
			if serv == "gemini" and text and lang != self.cfg["tinta"]:
				raise ValueError("raspuns: limba tinta incorecta")
			_modele_oprite.pop(serv, None)
			return text.strip()[:1200], self.T.cod2(lang), serv
		lant, asteapta = self._libere(self.ceas())
		if asteapta > 0 and not self._asteaptaRitmul(asteapta, stop):
			return "", "", "oprit"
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
			self.ritm[s] = inceput.get(s, self.ceas()) + PAS_SERVICIU.get(s, 0)
			self.blocat[s] = self.ritm[s]
		elif not stop.is_set():
			e = getattr(self, "eroare", None)
			semn = ([x["serviciu"] for x in lant], getattr(e, "fel", None), getattr(e, "cod", None),
				str(getattr(e, "text", e) or "")[:160])
			if semn != getattr(self, "spus", None):
				self.spus = semn
				_jurnal("recognition failed: services %s, %s HTTP %s %s" % semn)
			if any(x["serviciu"] in _modele_oprite for x in self.cfg["recunoastere"]):
				return "", "", "model"
		return rez or ("", "", "serviciu")

	def traduce(self, text, limba, stop):
		if not text or stop.is_set():
			return ""
		if limba == self.cfg["tinta"]:
			return text
		rez, c = self._lant(self.cfg["traducere"], stop, text=text, limba=limba)
		if rez and not getattr(self, "_traducere_jurnal_pusa", False):
			self._traducere_jurnal_pusa = True
			_jurnal("speech translated: %s -> %s chars %d" % (limba, self.cfg["tinta"], len(rez[0])))
		return rez[0] if rez else ""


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
		_lucratori.add(self)

	def _lucru(self):
		while not self.stop.is_set():
			versiune = self.versiune
			try:
				bucata = self.intrare.get(timeout=0.1)
				la, date, fel = bucata[:3]
				if len(bucata) == 4 and bucata[3] != versiune:
					continue
			except queue.Empty:
				continue
			if self.stop.is_set() or self.ceas() - la > MAX_VARSTA or versiune != self.versiune:
				continue
			anulare = Anulare(self, versiune, la)
			try:
				text, limba, serv = self.motor.recunoaste(date, fel, anulare)
				if self.stop.is_set() or self.ceas() - la > MAX_VARSTA or versiune != self.versiune:
					continue
				tradus = self.motor.traduce(text, limba, anulare)
				if not self.stop.is_set() and self.ceas() - la <= MAX_VARSTA and versiune == self.versiune:
					puneUltima(self.iesire, (tradus, self.ceas() - la + BUCATA_S, serv, versiune))
			except Exception as e:
				if getattr(self, "spus", None) != e.__class__.__name__:
					self.spus = e.__class__.__name__
					_jurnal("speech step failed: %s: %s" % (e.__class__.__name__, str(e)[:160]))
				if not self.stop.is_set() and versiune == self.versiune:
					puneUltima(self.iesire, ("", 0, "serviciu", versiune))
		self.goleste()

	def goleste(self):
		self.versiune += 1
		for q in (self.intrare, self.iesire):
			while True:
				try:
					q.get_nowait()
				except queue.Empty:
					break

	def opreste(self):
		self.stop.set()
		self.goleste()


def _jurnal(text):
	print("[HdsVorbire] %s" % text)


TACERE_PES_S = 2.0	# a PES filter silent this long (from the start or after a few bytes) is replaced by a TS filter
# PRF0112B: on ZGEMMA H8.2H Plus the TS tap of one audio PID woke the reader ~85 times a second with 1-2 packets, and
# each wake ran the whole Python chain (FiltruTs, Pes, Cadre): the HdsVorbireAudio thread took 14-20% of a core. After a
# short read the reader now waits ADUNARE_S so the driver gathers more packets (the 64 KB demux buffer holds ~2 s of
# one audio PID). Chunks for recognition are BUCATA_S long, so the extra wait does not change what is sent or when.
ADUNARE_S = 0.08
CITIRE_SCURTA = 8192


class Cititor(object):
	# PES filter first (as the radio bars). Some drivers give a second PES filter on the audio PID nothing for ~20 s
	# after a zap (measured on ZGEMMA H8.2H Plus) while a TS filter on the same PID gets the packets at once: then the
	# packets are unwrapped with FiltruTs into the same PES bytes.
	def __init__(self, sursa, lucrator):
		self.sursa, self.lucrator = sursa, lucrator
		self.fir = threading.Thread(target=self._lucru, name="HdsVorbireAudio", daemon=True)
		self.motiv = ""
		self.detaliu = ""	# technical reason for the log, never shown as is

	def _lucru(self):
		from Components import HdsRadioAnaliza as A
		Pes = A.Pes
		pes, cadre = Pes(), Cadre()
		ts = None
		ultim = time.monotonic()
		ultim_audio = ultim
		versiune = self.lucrator.versiune
		try:
			if self.lucrator.stop.is_set():
				return
			eroare = self.sursa.deschide(self.sursa.cai[0])
			if eroare:
				self.detaliu = eroare
				self.motiv = "sunet"
				return
			octeti = 0
			while not self.lucrator.stop.is_set():
				if versiune != self.lucrator.versiune:
					versiune = self.lucrator.versiune
					pes, cadre = Pes(), Cadre()
					ts = A.FiltruTs(self.sursa.pid) if ts is not None else None
					self.sursa.inchide()
					eroare = self.sursa.deschide(self.sursa.cai[0])
					if eroare:
						self.detaliu = eroare
						self.motiv = "sunet"
						return
				date = self.sursa.citeste(100)
				if versiune != self.lucrator.versiune:
					continue
				if date:
					octeti += len(date)
					ultim = time.monotonic()
					if ts is not None:
						date = ts.adauga(date)
					for audio, fel in cadre.adauga(pes.adauga(date)):
						ultim_audio = time.monotonic()
						puneUltima(self.lucrator.intrare, (time.monotonic(), audio, fel, versiune))
					if len(date) < CITIRE_SCURTA:
						self.lucrator.stop.wait(ADUNARE_S)
				elif (ts is None and hasattr(self.sursa, "iesire") and
						time.monotonic() - ultim > TACERE_PES_S):
					self.sursa.inchide()
					self.sursa.iesire = A.DMX_OUT_TSDEMUX_TAP
					eroare = self.sursa.deschide(self.sursa.cai[0])
					if eroare:
						self.detaliu = "TS filter: " + eroare
						self.motiv = "sunet"
						return
					ts = A.FiltruTs(self.sursa.pid)
					pes, cadre = Pes(), Cadre()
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
		cadre, pcm, semn = Cadre(), bytearray(), None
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
					cadre, pcm, semn = Cadre(), bytearray(), nou
					if "versiune" not in d:
						self.lucrator.goleste()
						versiune = self.lucrator.versiune
				date = d.get("date", b"")[:65536]
				if fel == "pcm":
					if not (8000 <= rate <= 96000 and 1 <= ch <= 8):
						continue
					marime = int(rate * BUCATA_S) * ch * 2
					if marime + 44 > MAX_AUDIO:
						self.detaliu = "player: PCM %d Hz x %d too large" % (rate, ch)
						self.motiv = "format"
						return
					pcm.extend(date)
					if len(pcm) >= marime:
						puneUltima(self.lucrator.intrare, (time.monotonic(), wavPcm(bytes(pcm[:marime]), rate, ch), "wav", versiune))
						ultim_audio = time.monotonic()
						del pcm[:marime]
				else:
					for audio, tip in cadre.adauga(date):
						puneUltima(self.lucrator.intrare, (time.monotonic(), audio, tip, versiune))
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
