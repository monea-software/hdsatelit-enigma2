# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Speech to text on the receiver itself (PRP2112A, Eduard 21.12 13:29).

One endless recognition (no windows): the sound goes through one ffmpeg into the separate program hds-vorbire (sherpa-onnx,
its own licence), which keeps the model of one language in memory and answers each half second with the words heard so far
and their times. On HiSilicon Hi3798MV200 (ZGEMMA H8.2H SE, Bloomberg live, 21.12) two threads work 0.67 of real time, the
whole receiver at 53%, and a sentence is known 2.0 s (median) after its last word, against 6-15 s with the services on the
internet. The program is a package of the feed; the model of each language comes to the stick or disk (HdsVorbireModele)."""
import json
import os
import platform
import shutil
import struct
import subprocess
import threading
import time
from collections import deque

PROGRAM = "/usr/bin/hds-vorbire"
PACHET = "hds-vorbire"
# languages with a model that writes under ~15% wrong words on television news (measured 21.12 against Gemini). Spanish,
# Italian, Dutch and Turkish (6-14%) have models twice as large, ~1.4 times the work: they come here once measured on a receiver
LIMBI = ("en", "de", "fr")
BUCATA_S = 0.5			# the sound goes to the program in pieces of this length
FIRE = 2			# three threads were slower on four Cortex-A53 cores
PORNIRE_S = 90.0		# loading a model from a slow stick
RAMAS_MAX_S = 14.0		# so much sound waiting (a live stream brings 10 s at once): it is dropped
RAMAS_ORI = 3			# so many times in RAMAS_FEREASTRA_S: this receiver is too busy, the internet listens
RAMAS_FEREASTRA_S = 300.0
PAUZA_S = 1800.0		# then the receiver is tried again
PROBA_S = 4.0			# sound of the speed test, once for each model
PROBA_LENT = 0.85		# work for a second of sound above this: this receiver does not keep pace
CALE_PROBA = "/etc/enigma2/hdsatelit/vorbire-locala.json"
MEMORIE_MINIMA_KB = 700000	# of the receiver
MEMORIE_LIBERA_KB = 260000	# before the model is loaded (it takes ~140 MB)
TACERE_S = 5.0			# without words this long the main loop is told that the sound still comes
FORMATE = {"adts": "aac", "loas": "loas", "ac3": "ac3", "eac3": "eac3", "mp2": "mp3", "mp3": "mp3", "dts": "dts"}

_stare = {"motiv": "", "limba": "", "lucru": None, "model": ""}
_potrivit = []
_probe = [None]
_cerut = [-1e9]			# when the package of the program was asked for
_pauze = {}			# language -> until when the internet listens instead
_proces = [None]
_zavor = threading.Lock()
_dosare = {}			# language -> (when looked for, folder)
DOSAR_S = 5.0


def _jurnal(text):
	print("[HdsVorbireLocala] %s" % text)


def stare():
	return dict(_stare)


def mesaj():
	from Components.HdsVorbire import _t
	return {"lent": _t("Recunoașterea pe receptor este prea lentă aici. Folosesc serviciul de pe internet."),
		"limba": _t("Pentru limba acestui canal ascultă serviciul de pe internet."),
		"lipsa": _t("Se instalează recunoașterea pe receptor. Până atunci folosesc internetul."),
		"model": _modele().mesaj(_stare["model"]),
		"pregateste": _t("Se pregătește recunoașterea pe receptor. Până atunci folosesc internetul."),
		"resurse": _t("Nu este suficientă memorie liberă pentru recunoașterea pe receptor. Folosesc internetul."),
		"procesor": _t("Procesorul acestui receptor nu poate recunoaște vorbirea singur. Ascultă serviciul de pe internet."),
		"eroare": _t("Recunoașterea pe receptor nu a răspuns. Folosesc serviciul de pe internet.")}.get(_stare["motiv"], "")


# ---------------------------------------------------------------- can this receiver, does it have the model
def potrivire(cpuinfo="/proc/cpuinfo", meminfo="/proc/meminfo", masina=None):
	""""" when the program can run here: 64-bit or ARM with NEON, two cores at least, enough memory. Whether it keeps pace is
	measured once for each model (_probaViteza)."""
	if _potrivit and masina is None:
		return _potrivit[0]
	m = (masina or platform.machine()).lower()
	rez = ""
	if not m.startswith(("arm", "aarch64", "x86", "amd64")):
		rez = "procesor"
	else:
		try:
			with open(cpuinfo) as f:
				c = f.read().lower()
			if m.startswith("arm") and "neon" not in c or sum(1 for r in c.splitlines() if r.startswith("processor")) < 2:
				rez = "procesor"
			with open(meminfo) as f:
				if not rez and next(int(r.split()[1]) for r in f if r.startswith("MemTotal:")) < MEMORIE_MINIMA_KB:
					rez = "procesor"
		except (OSError, StopIteration, ValueError, IndexError):
			pass
	if masina is None:
		_potrivit[:] = [rez]
	return rez


def _modele():
	from Components import HdsVorbireModele
	return HdsVorbireModele


def dosar(limba):
	"""the folder of this language's model, "" when it is not here; looked for once in a few seconds"""
	acum = time.monotonic()
	d = _dosare.get(limba)
	if d is None or acum - d[0] > DOSAR_S:
		if d and d[1] and os.path.isfile(os.path.join(d[1], "tokens.txt")):
			d = (acum, d[1])		# still there: the disks are not looked through again
		else:
			d = (acum, _modele().dosar(limba))
		_dosare[limba] = d
	return d[1]


def areProgramul():
	return os.access(PROGRAM, os.X_OK)


def are(limba):
	"""the program and the model of this language are here"""
	return areProgramul() and bool(dosar(limba))


def limbi():
	"""the languages this receiver can listen to by itself, now or after their model comes"""
	return () if potrivire() else tuple(l for l in LIMBI if (dosar(l) or _modele().ADRESA) and not _prea_lent(l))


def textLimbi():
	"""for the settings, on TV and web: where each language is recognised"""
	from Components.HdsVorbire import _t
	from Components.HdsTraducereSubtitrari import numeLimba
	aici = limbi()
	if not aici:
		return _t("Vorbirea este recunoscută pe internet, în orice limbă.")
	return _t("Pe receptor, la circa 2 secunde după fiecare propoziție: %s. Celelalte limbi: pe internet.") % ", ".join(
		"%s%s" % (numeLimba(l), "" if are(l) else " (%s)" % _t("se instalează la prima folosire")) for l in aici) + (
		"" if any(are(l) for l in aici) or _modele().discuri() else " " + _modele().mesaj("stick"))


def _citesteProbe():
	if _probe[0] is None:
		try:
			with open(CALE_PROBA, encoding="utf-8") as f:
				_probe[0] = json.load(f)
			if not isinstance(_probe[0], dict):
				_probe[0] = {}
		except (OSError, ValueError):
			_probe[0] = {}
	return _probe[0]


def _semn(limba):
	"""the model and the program that were measured"""
	semn = []
	for c in (PROGRAM, os.path.join(dosar(limba) or "/nu", "tokens.txt")):
		try:
			st = os.stat(c)
			semn.append("%d.%d" % (st.st_size, int(st.st_mtime)))
		except OSError:
			semn.append("-")
	return "/".join(semn)


def _prea_lent(limba):
	r = _citesteProbe().get(limba)
	return bool(r and len(r) == 2 and r[1] > PROBA_LENT and r[0] == _semn(limba))


def _tineProba(limba, lucru):
	p = dict(_citesteProbe())
	p[limba] = [_semn(limba), round(lucru, 2)]
	_probe[0] = p
	try:
		os.makedirs(os.path.dirname(CALE_PROBA), exist_ok=True)
		with open(CALE_PROBA + ".nou", "w", encoding="utf-8") as f:
			json.dump(p, f)
		os.replace(CALE_PROBA + ".nou", CALE_PROBA)
	except OSError:
		pass


def _memorieLibera(meminfo="/proc/meminfo"):
	try:
		with open(meminfo) as f:
			return next(int(r.split()[1]) for r in f if r.startswith("MemAvailable:"))
	except (OSError, StopIteration, ValueError, IndexError):
		return 1 << 30


def cereProgramul():
	"""the program from the signed feed, on the stick when the flash has no room; asked again after 10 minutes"""
	acum = time.monotonic()
	if acum - _cerut[0] < 600:
		return False
	_cerut[0] = acum
	try:
		from Components import HdsLimbaRestaurare
		return HdsLimbaRestaurare.cereTraducereLocala([PACHET])
	except Exception as e:
		_jurnal("package: %s" % e.__class__.__name__)
		return False


# ---------------------------------------------------------------- the program
class Proces(object):
	"""hds-vorbire with the model of one language; it ends by itself after two minutes without sound"""

	def __init__(self, limba):
		self.limba = limba
		self.stare = "porneste"		# "gata", "eroare", "oprit"
		self.p = None
		self.schimb = threading.Lock()
		self.lucru = None		# seconds of work for a second of sound, from the speed test
		threading.Thread(target=self._porneste, name="HdsVorbirePornire", daemon=True).start()

	def _porneste(self):
		z = time.monotonic()
		try:
			# the program lowers its own priority (nice 19) and is the first to go when memory ends
			self.p = subprocess.Popen([PROGRAM, "flux", dosar(self.limba), str(FIRE)], stdin=subprocess.PIPE,
				stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
			paza = threading.Timer(PORNIRE_S, self.opreste)
			paza.daemon = True
			paza.start()
			try:
				gata = json.loads(self.p.stdout.readline() or b"{}").get("ready") is True
			finally:
				paza.cancel()
			if not gata:
				raise ValueError("start")
			incarcat = time.monotonic() - z
			self._probaViteza()
			if self.stare == "porneste":
				self.stare = "gata"
				_stare.update(motiv="", limba=self.limba, lucru=self.lucru)
				_jurnal("%s: model loaded in %.1f s, %.2f of real time" % (self.limba, incarcat, self.lucru))
		except Exception as e:
			if self.stare != "oprit":
				_jurnal("%s: the program did not start: %s %s" % (self.limba, e.__class__.__name__, str(e)[:120]))
				self.cazut()

	def _probaViteza(self):
		r = _citesteProbe().get(self.limba)
		if r and len(r) == 2 and r[0] == _semn(self.limba):
			self.lucru = r[1]
			return
		self.cere(bytes(int(PROBA_S / 2 * 32000)))		# the first piece also warms up the memory
		z = time.monotonic()
		self.cere(bytes(int(PROBA_S * 32000)))
		self.lucru = (time.monotonic() - z) / PROBA_S
		self.reset()
		_tineProba(self.limba, self.lucru)
		if self.lucru > PROBA_LENT:
			_jurnal("%s: %.2f of real time, too slow here" % (self.limba, self.lucru))
			self.opreste()
			_stare.update(motiv="lent")

	def _schimb(self, pachet):
		with self.schimb:
			p = self.p
			if p is None or self.stare in ("oprit", "eroare"):
				raise ValueError("oprit")
			v = memoryview(pachet)
			while v:
				v = v[p.stdin.write(v):]
			rand = p.stdout.readline()
			if not rand:
				raise ValueError("the program ended")
			return json.loads(rand)

	def cere(self, pcm):
		return self._schimb(struct.pack("<I", len(pcm) // 2) + pcm)

	def reset(self):
		"""another channel, a jump: nothing of the old sound stays in the recognition"""
		self._schimb(struct.pack("<I", 0x80000000))

	def viu(self):
		if self.stare == "gata" and self.p.poll() is not None:
			self.stare = "oprit"		# two minutes without sound
			self._inchide()
		return self.stare in ("porneste", "gata")

	def cazut(self):
		self.stare = "eroare"
		_pauze[self.limba] = time.monotonic() + 120.0
		_stare.update(motiv="eroare")
		self._inchide()

	def opreste(self):
		if self.stare != "eroare":
			self.stare = "oprit"
		self._inchide()

	def _inchide(self):
		p = self.p
		if p is None:
			return
		try:
			p.kill()
		except OSError:
			pass
		threading.Thread(target=p.wait, name="HdsVorbireSfarsit", daemon=True).start()


def gata(limba):
	"""Main loop: can the receiver listen to this language now? It asks for what is missing and starts loading the model
	by itself; meanwhile the internet listens."""
	limba = (limba or "")[:2]
	acum = time.monotonic()
	motiv = potrivire()
	if not motiv and limba not in LIMBI:
		motiv = "limba"
	if not motiv and (_prea_lent(limba) or _pauze.get(limba, 0) > acum):
		motiv = _stare["motiv"] if _stare["motiv"] in ("eroare", "resurse") and not _prea_lent(limba) else "lent"
	if not motiv and not dosar(limba):
		_stare["model"] = _modele().cere(limba)		# the model first: without a disk nothing else is brought
		motiv = "model"
	if not motiv and not areProgramul():
		cereProgramul()
		motiv = "lipsa"
	if motiv:
		_stare.update(motiv=motiv)
		return False
	with _zavor:
		p = _proces[0]
		if p is not None and p.limba == limba and p.viu():
			if p.stare == "gata":
				_stare.update(motiv="")
				return True
			_stare.update(motiv="pregateste")
			return False
		if p is not None:
			p.opreste()
		if p is not None and p.limba == limba and p.stare == "eroare":
			return False
		if _memorieLibera() < MEMORIE_LIBERA_KB:
			_pauze[limba] = acum + 60.0
			_stare.update(motiv="resurse")
			return False
		_stare.update(motiv="pregateste", limba=limba)
		_proces[0] = Proces(limba)
	return False


# ---------------------------------------------------------------- the sound of one channel
class Flux(object):
	"""the sound of one channel or film, as it comes, into the program; da(text, interval, end): new whole words with their
	times (end: a silence after them)"""

	def __init__(self, limba, da, ceas=time.monotonic, proces=None, decodor=None):
		self.limba, self.da, self.ceas = limba, da, ceas
		self.proces = proces or _proces[0]
		self.decodor = decodor or self._ffmpeg
		self.zavor = threading.Lock()
		self.gen = 0
		self.fel = None
		self.dec = None
		self._zero()
		self.ramas = deque(maxlen=RAMAS_ORI)
		self.oprit = False

	def _zero(self):
		self.harta = deque(maxlen=400)	# (place in the sound, seconds, interval of that piece)
		self.pus = 0.0			# seconds of sound given
		self.auzit = 0.0		# seconds recognised
		self.date = 0			# tokens of the current segment already given
		self.ultimul = 0.0		# place of the last thing given

	@staticmethod
	def _ffmpeg(fel, rata, canale):
		exe = shutil.which("ffmpeg")
		if not exe or fel != "wav" and fel not in FORMATE:
			raise ValueError("format")
		intrare = ["-f", "s16le", "-ar", str(rata), "-ac", str(canale)] if fel == "wav" else ["-f", FORMATE[fel]]
		return subprocess.Popen([exe, "-nostdin", "-v", "error", "-threads", "1", "-fflags", "nobuffer", "-probesize", "4096",
			"-analyzeduration", "0"] + intrare + ["-i", "pipe:0", "-ac", "1", "-ar", "16000", "-threads", "1", "-f", "s16le",
			"-flush_packets", "1", "pipe:1"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)

	def adauga(self, date, fel, interval, durata, asteapta=0.0):
		"""one piece of sound, in the format of the channel; asteapta: seconds of sound that wait after it. False: too much
		waits, all of it must be left out. Worker thread."""
		rata = canale = 0
		if fel == "wav":
			canale, rata = struct.unpack_from("<HI", date, 22)
			date = date[44:]
		semn = (fel, rata, canale, interval.get("epoca"), interval.get("versiune"))
		if semn == self.fel and self.pus - self.auzit + asteapta > RAMAS_MAX_S:
			self._ramasInUrma(self.pus - self.auzit + asteapta)
			self.fel = None
			return False
		if semn != self.fel or self.dec is None:
			self._incepe(fel, rata, canale)
			self.fel = semn
		with self.zavor:
			self.harta.append((self.pus, durata, interval))
			self.pus += durata
			dec = self.dec
		try:
			v = memoryview(date)
			while v:
				v = v[dec.stdin.write(v):]
		except (OSError, ValueError):
			self.fel = None		# the decoder ended (another sound format after a cut): a new one with the next piece
		return True

	def _ramasInUrma(self, secunde):
		acum = self.ceas()
		self.ramas.append(acum)
		_jurnal("%s: %.1f s of sound waiting, it is left out" % (self.limba, secunde))
		if len(self.ramas) == RAMAS_ORI and acum - self.ramas[0] < RAMAS_FEREASTRA_S:
			_pauze[self.limba] = time.monotonic() + PAUZA_S
			_stare.update(motiv="lent")

	def _incepe(self, fel, rata, canale):
		self._opresteDecodorul()
		with self.zavor:
			self.gen += 1
			self._zero()
			gen = self.gen
			dec = self.dec = self.decodor(fel, rata, canale)
		threading.Thread(target=self._asculta, args=(gen, dec), name="HdsVorbireFlux", daemon=True).start()

	def _opresteDecodorul(self):
		dec, self.dec = self.dec, None
		if dec is None:
			return
		try:
			dec.kill()
		except OSError:
			pass
		try:
			dec.stdin.close()
		except OSError:
			pass

	def _asculta(self, gen, dec):
		marime = int(BUCATA_S * 32000)
		try:
			self.proces.reset()
			tampon = b""
			while gen == self.gen and not self.oprit:
				raw = dec.stdout.read(marime - len(tampon))
				if not raw:
					break
				tampon += raw
				if len(tampon) < marime:
					continue
				r = self.proces.cere(tampon)
				tampon = b""
				with self.zavor:
					if gen != self.gen or self.oprit:
						break
					self.auzit = r["heard"]
					iesiri = self._cuvinte(r)
				for x in iesiri:
					self.da(*x)
		except Exception as e:
			if gen == self.gen and not self.oprit:
				_jurnal("%s: %s %s" % (self.limba, e.__class__.__name__, str(e)[:120]))
				self.proces.cazut()
		finally:
			try:
				dec.stdout.close()
			except OSError:
				pass
			dec.wait()

	def _cuvinte(self, r):
		"""the whole words that came with this answer, as [(text, interval, end)]"""
		q, capat = r["result"], bool(r.get("end"))
		toks, timpi, start = q.get("tokens") or [], q.get("timestamps") or [], q.get("start_time") or 0.0
		n = min(len(toks), len(timpi))
		k = n
		if not capat and n and not toks[n - 1].strip().endswith((".", ",", "!", "?", ";", ":", "\u060c", "\u061f", "\u061b")):
			# the last word may still grow
			while k and not toks[k - 1].startswith((" ", "\u2581")):
				k -= 1
			k = max(0, k - 1)
		rez = []
		if k > self.date:
			text = "".join(toks[self.date:k]).replace("\u2581", " ").strip()
			de, pana = start + timpi[self.date], start + timpi[k - 1] + 0.12
			self.ultimul = self.auzit
			if text:
				rez.append((text, self._interval(de, pana), capat))
		elif capat or self.auzit - self.ultimul > TACERE_S:
			self.ultimul = self.auzit
			rez.append(("", self._interval(max(0.0, self.auzit - BUCATA_S), self.auzit), capat))
		self.date = 0 if capat else max(self.date, k)
		return rez

	def _loc(self, t):
		"""the piece of sound that holds the place t"""
		for x in reversed(self.harta):
			if x[0] <= t + 0.001:
				return x
		return self.harta[0]

	def _interval(self, de, pana):
		a, b = self._loc(de), self._loc(pana)
		rez = dict(a[2])
		rez["inceput"] = a[2]["inceput"] + de - a[0]
		rez["sfarsit"] = max(rez["inceput"], b[2]["inceput"] + pana - b[0])
		if a[2].get("pts_inceput") is not None and b[2].get("pts_inceput") is not None:
			rez["pts_inceput"] = a[2]["pts_inceput"] + int((de - a[0]) * 90000)
			rez["pts_sfarsit"] = b[2]["pts_inceput"] + int((pana - b[0]) * 90000)
		return rez

	def opreste(self):
		self.oprit = True
		self.gen += 1
		self._opresteDecodorul()
