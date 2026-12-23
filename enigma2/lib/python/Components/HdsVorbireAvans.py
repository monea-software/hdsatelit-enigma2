# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""AVA2112A: the subtitles from speech of a film, written down before they are heard (Eduard 21.12.2026: "as well synchronised, as cheap
as possible, also the one from speech, for Emby, for YouTube, and others").

A film without any subtitle has its sound read at the source (HdsSunetAvans), some two minutes ahead of the picture, in windows of up to a
minute cut where nobody speaks. One request writes down each window as lines with their times; Gemini translates them in the same answer, for
the other services the translation chain does it, a whole window at once. The lines are kept with their places in the film
(HdsRepliciAvans), so they are shown, and read by the dubbing voice made ahead (HdsVoceAvans), exactly at their moment; a jump, a
pause or a second watching ask for nothing again. About 60 requests for an hour of speech, instead of the 650 of the live way.

Live channels and streams keep the live way (HdsVorbireTV with HdsFraze); so does a film whose sound cannot be read ahead."""
import base64
import json
import threading
import time

from Components import HdsVorbire as V

AVANS_S = 150.0			# written down this far ahead of the picture
PRIMA = (7.0, 15.0)		# seconds (at least, at most) of the first window after the start or a jump: the text is needed now
A_DOUA = (16.0, 30.0)
FEREASTRA = (36.0, 58.0)
FARA_TIMPI = (5.0, 10.0)	# for a service that gives no times: short pieces, each cut in a silence
PE_RECEPTOR = (8.0, 20.0)	# for the recognition on the receiver, which needs about two thirds of the time of the sound
LOCAL_DUPA_S = 15.0		# all of them refuse for longer than this: the receiver listens by itself, when it can
COTA_S = 600.0			# the internet is tried again this long after its services said "quota"
APROAPE_S = 6.0
ABANDON_S = 90.0		# nobody asked about the film for this long: the work ends, what is known stays on the disk
PAUZE_S = (4.0, 10.0, 25.0, 60.0)
CONTEXT = 3
MAX_TOKENS = 8192
VORBA_MIN_S = 0.5		# a window with less speech than this is not sent at all


def _jurnal(text):
	print("[HdsVorbireAvans] %s" % text)


class Linii(str):
	"""the text of a window, with its lines [(start, end, original, translation)]"""
	linii = ()
	cu_timpi = True


class Oprire(object):
	"""what the shared recogniser asks its caller: has this request become useless?"""

	def __init__(self, functie):
		self.is_set = functie


class Motor(V.Motor):
	"""the recognition chain of the user (keys, quotas, reserves, waits), with requests for a whole minute of a film"""
	termen_gemini, termen_flash, termen_altul = 45.0, 60.0, 45.0
	durata = 60.0
	titlu = ""
	context = ()			# the last lines before the window: [(original, translation)]
	urgent = False			# the picture is already there: any service that can answer now

	def __init__(self, cfg):
		V.Motor.__init__(self, dict(cfg, propozitii=False, unde="internet"), conversie=lambda date, fel, stop: V.converteste(date, fel, stop, max_s=70.0))

	def secunde(self, date, fel):
		return self.durata

	def liberPeste(self):
		"""seconds until one of the services may be asked again; 0: one is free now"""
		acum = self.ceas()
		return max(0.0, min([self.blocat.get(c["serviciu"], 0) - acum for c in self.cfg["recunoastere"] if c.get("cheie")] or [0.0]))

	def _libere(self, acum):
		"""the first service of the user keeps the work while there is time: its few seconds between two requests are waited for, not
		filled with the next one, which may cost him"""
		lant, asteapta = V.Motor._libere(self, acum)
		if self.urgent or len(lant) < 2:
			return lant, asteapta
		ordine = [c["serviciu"] for c in self.cfg["recunoastere"]]
		lant = sorted(lant, key=lambda c: ordine.index(c["serviciu"]))
		s = lant[0]["serviciu"]
		return lant, max(0.0, max(self.ritm_cereri.get(s, 0), self.ritm.get(s, 0)) - acum)

	def _cerere(self, cfg, date, fel, stop):
		if cfg["serviciu"] != "gemini":
			return V.Motor._cerere(self, cfg, date, fel, stop)
		T = self.T
		tinta = T.NUME_ENGLEZ.get(self.cfg["tinta"], self.cfg["tinta"])
		cerinta = ("This is a piece of %d seconds from a film or a programme%s. Write its subtitles. Each line is one whole sentence or, when the "
			"sentence is long, one natural part of it (at most 84 letters); two speakers never share a line. For each line give s = the second "
			"(one decimal, counted from the start of the piece) when its first word begins to be spoken, e = the second when its last word ends, "
			"o = the words exactly as spoken, in their own language, t = their translation into %s, natural, as in a good film subtitle, short "
			"enough to be said aloud between s and e. Leave out music, songs without words and noises, and never write what you cannot hear. "
			"When nobody speaks: an empty list. language = the ISO 639-1 code of the spoken language. When it is already %s, t is the same as o." % (
			round(self.durata), " called \"%s\"" % self.titlu.replace('"', "'")[:80] if self.titlu else "", tinta, tinta))
		if self.context:
			cerinta += " Said just before the piece (only to understand it and to keep the names and the tone, do not repeat it): " + " / ".join(
				"%s = %s" % (o, t) if t and t != o else o for o, t in self.context)
		sir = {"type": "STRING"}
		corp = {"contents": [{"parts": [{"text": cerinta}, {"inlineData": {"mimeType": "audio/aac", "data": base64.b64encode(date).decode("ascii")}}]}],
			"generationConfig": {"temperature": 0, "maxOutputTokens": MAX_TOKENS, "responseMimeType": "application/json", "responseSchema": {
			"type": "OBJECT", "properties": {"language": sir, "lines": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
			"s": {"type": "NUMBER"}, "e": {"type": "NUMBER"}, "o": sir, "t": sir}, "required": ["s", "e", "o", "t"]}}}, "required": ["language", "lines"]}}}
		model = cfg.get("model") or T.MODEL_GEMINI_IMPLICIT
		gandire = V.gandireGemini(model)
		if gandire:
			corp["generationConfig"]["thinkingConfig"] = gandire
		return T.GEMINI_ADRESA % model, {"x-goog-api-key": cfg["cheie"], "Content-Type": "application/json"}, json.dumps(corp).encode("utf-8")

	def _interpreteaza(self, serv, j):
		if serv == "gemini":
			j = V.jsonRaspuns(V.textGemini(j))
			if not isinstance(j, dict) or not isinstance(j.get("lines"), list):
				raise ValueError("raspuns: fara replici")
			linii = [(x.get("s"), x.get("e"), x.get("o") or "", x.get("t") or "") for x in j["lines"] if isinstance(x, dict)]
			limba = V.limbaRecunoscuta(str(j.get("language") or ""))
			cu_timpi = True
		else:
			from Components.HdsRepliciAvans import dinCuvinte
			if not isinstance(j, dict) or not isinstance(j.get("text"), str):
				raise ValueError("raspuns: text lipsa")
			limba = V.limbaRecunoscuta(str(j.get("language") or ""))
			cuvinte = [(str(c.get("word") or c.get("text") or "").strip(), c.get("start"), c.get("end")) for c in j.get("words") or [] if isinstance(c, dict)]
			cuvinte = [c for c in cuvinte if c[0] and isinstance(c[1], (int, float)) and isinstance(c[2], (int, float))]
			cu_timpi = bool(cuvinte)
			if cuvinte:
				if serv == "groq":
					cuvinte = cuPunctuatie(cuvinte, j["text"])
				linii = [(a, b, t, "") for a, b, t in dinCuvinte(cuvinte)]
			else:
				linii = [(0.0, self.durata, j["text"].strip(), "")] if j["text"].strip() else []
		rez = Linii(" ".join(x[2] for x in linii).strip())
		rez.linii, rez.cu_timpi = linii, cu_timpi
		return rez, limba


def cuPunctuatie(cuvinte, text):
	"""Whisper gives the words bare and the text with its punctuation: the signs go back on the words, in order"""
	bucati, i, rez = text.split(), 0, []
	gol = lambda t: "".join(c for c in t.casefold() if c.isalnum())
	for c, a, b in cuvinte:
		k = next((k for k in range(i, min(i + 4, len(bucati))) if gol(bucati[k]) == gol(c)), None)
		if k is not None:
			c, i = bucati[k], k + 1
		rez.append((c, a, b))
	return rez


def dinSemne(q):
	"""one answer of hds-vorbire: pieces of words with their times -> [(word, start, end)]"""
	semne, timpi, start = q.get("tokens") or [], q.get("timestamps") or [], q.get("start_time") or 0.0
	rez = []
	for s, t in zip(semne, timpi):
		curat = s.replace("\u2581", " ")
		if not rez or curat.startswith(" "):
			if curat.strip():
				rez.append([curat.strip(), start + t, start + t + 0.2])
		else:
			rez[-1][0] += curat
			rez[-1][2] = start + t + 0.2
	for a, b in zip(rez, rez[1:]):
		a[2] = min(max(a[2], a[1] + 0.1), b[1])
	return [tuple(x) for x in rez]


def audePeReceptor(proces, pcm, oprit):
	"""a window of a film (16 kHz, mono) through the recognition kept in memory on the receiver (HdsVorbireLocala.Proces) -> its
	words with their times, or None when it was stopped"""
	from Components.HdsVorbireLocala import BUCATA_S
	proces.reset()
	pas = int(BUCATA_S * 32000)
	pcm = pcm + bytes(32000 + (-len(pcm)) % pas)		# a second of silence at the end lets the last words out
	cuvinte, ultima = [], None
	for i in range(0, len(pcm) // pas * pas, pas):
		if oprit():
			return None
		r = proces.cere(pcm[i:i + pas])
		ultima = r.get("result") or {}
		if r.get("end"):
			cuvinte += dinSemne(ultima)
			ultima = None
	return cuvinte + dinSemne(ultima or {})


class Film(object):
	"""the lines of one film, made on a thread, ahead of its place"""

	def __init__(self, sursa, cfg, titlu="", sunet=None, motor=None, deschide=None, ceas=time.monotonic):
		self.sursa, self.cfg, self.titlu, self.ceas = sursa, cfg, titlu, ceas
		self.cheie = "%s|%s" % (sursa.cheie, cfg["tinta"])
		self.depozit = None
		self.pozitie, self.la = 0.0, ceas()
		self.oprit = False
		self.permis = True		# False: the sound is read, but nothing is asked yet (the subtitles of the film are still looked for)
		self.motiv = ""			# why no text comes now: "", "cota", "model", "serviciu", "sunet"
		self.sfarsit = None		# where the film ends, once its sound was read to the end
		self.sunet = None
		self.limba = ""
		self.primul = None		# seconds from the start (or a jump) to the first new lines
		self.cerute_de = ceas()
		self.fara_timpi = False
		self.local = None		# the recognition on the receiver, ready for the language of the film
		self.cota_pana = 0.0		# the services on the internet are out of quota until then
		self._sunetNou = sunet
		self._motorNou = motor
		self._deschide = deschide
		self.trezeste = threading.Event()
		self.rand = 0			# number of the thread that works; an older one ends after the answer it waits for
		self.asteapta = 0.0		# a request is on its way since then
		self.fir = None

	def porneste(self):
		self.rand += 1
		self.asteapta = 0.0
		self.fir = threading.Thread(target=self._lucru, args=(self.rand,), name="HdsVorbireAvans", daemon=True)
		self.fir.start()

	def opreste(self):
		self.oprit = True
		self.trezeste.set()

	def vreaLocal(self):
		"""main loop: the receiver itself has to listen (the user wants it, or the internet has no quota left)"""
		return self.cfg.get("unde") == "receptor" or self.ceas() < self.cota_pana

	def lipsa(self):
		"""why the text of the picture is missing now; "" while there is a reserve (a limit per minute is not worth a message then)"""
		d = self.depozit
		if self.motiv and d is not None and d.acoperit(max(0.0, self.pozitie)) - self.pozitie > 3.0:
			return ""
		return self.motiv

	def pregatesteLocal(self, limba):
		"""main loop: the recognition on the receiver, when its model is there and this receiver can run it; it starts by itself"""
		from Components import HdsVorbireLocala as L
		self.local = L._proces[0] if limba and L.gata(limba) else None
		if self.local is not None and not self.limba:
			self.limba = limba

	def laLocul(self, poz):
		"""main loop: the film is here now"""
		if abs(poz - self.pozitie) > 4.0:
			self.cerute_de, self.primul = self.ceas(), None
			self.trezeste.set()
			if self.asteapta and self.ceas() - self.asteapta > 0.5 and self.depozit is not None and self.depozit.acoperit(max(0.0, poz)) - poz < 3.0:
				# the answer for the old place may take ten seconds more: the new place does not wait for it
				self.pozitie, self.la = poz, self.ceas()
				self.porneste()
				return
		self.pozitie, self.la = poz, self.ceas()

	# ------------------------------------------------------------------ thread
	def _lucru(self, rand=0):
		try:
			if self._deschide is None:
				from Components.HdsRepliciAvans import deschide
				self._deschide = deschide
			if self.depozit is None:
				self.depozit = self._deschide(self.cheie)
			if self.depozit.replici and rand <= 1:
				_jurnal("%d lines of this film were kept from before" % len(self.depozit.replici))
			motor = (self._motorNou or Motor)(self.cfg)
			motor.titlu = self.titlu
			esecuri = 0
			while not self.oprit and rand == self.rand and self.ceas() - self.la < ABANDON_S:
				ce = self._pas(motor)
				if rand != self.rand:
					break
				if ce == "gata":
					esecuri = 0
					self.depozit.salveaza()
				elif ce == "esec":
					esecuri += 1
					self._stai(self._pauza(motor, esecuri))
				elif ce == "sunet":
					break
				elif ce == "alta":
					continue
				else:
					self._stai(1.0)
		except Exception as e:
			import traceback
			u = traceback.extract_tb(e.__traceback__)[-1]
			_jurnal("%s: %s at %s:%d" % (type(e).__name__, str(e)[:120], u[0].rsplit("/", 1)[-1], u[1]))
			self.motiv = self.motiv or "serviciu"
		finally:
			if rand == self.rand:			# else another thread took over, with the reader of the sound
				if self.sunet is not None:
					self.sunet.inchide()
					self.sunet = None
				if self.depozit is not None:
					self.depozit.salveaza()
				self.oprit = True

	def _pauza(self, motor, esecuri):
		"""seconds until the next request after a failure: exactly until the first service is free again, when they said how long"""
		liber = motor.liberPeste() if hasattr(motor, "liberPeste") else 0.0
		if liber <= 0.5:
			return PAUZE_S[min(esecuri, len(PAUZE_S)) - 1]
		if liber > LOCAL_DUPA_S:
			self.cota_pana = max(self.cota_pana, self.ceas() + min(COTA_S, liber))		# meanwhile the receiver itself, where it can
		return min(liber + 0.2, PAUZE_S[-1])

	def _stai(self, s):
		self.trezeste.wait(s)
		self.trezeste.clear()

	def _inutil(self, a, b):
		"""the film went somewhere else: this window is not needed now"""
		return self.oprit or self.ceas() - self.la > ABANDON_S or not (a - AVANS_S - 30.0 < self.pozitie < b + 2.0)

	def _pas(self, motor):
		from Components import HdsRepliciAvans as R
		d, poz = self.depozit, self.pozitie
		a = d.acoperit(max(0.0, poz - 0.5))
		if self.sfarsit is not None and a >= self.sfarsit - 0.5 or a - poz > AVANS_S:
			return ""
		avans = a - poz
		minim, maxim = PRIMA if avans < APROAPE_S else A_DOUA if avans < 25.0 else FEREASTRA
		local = self.local if self.vreaLocal() else None
		if local is not None:
			minim, maxim = PE_RECEPTOR
		elif self.fara_timpi:
			minim, maxim = FARA_TIMPI
		urm = d.urmatorul(a)
		if urm is not None and urm - a < maxim + 4.0:
			minim = maxim = max(0.6, urm - a)
		if self.sunet is None or self.sunet.oprit or a < self.sunet.inceput() - 0.1 or a > self.sunet.pana() + 20.0 or (self.sunet.gata and a > self.sunet.pana()):
			if self.sunet is not None:
				self.sunet.inchide()
				self.sunet = None
			if self._sunetNou is None:
				from Components.HdsSunetAvans import Sunet
				self._sunetNou = Sunet
			try:
				self.sunet = self._sunetNou(self.sursa, a)
			except Exception as e:
				_jurnal("the source at second %d: %s" % (a, type(e).__name__))
				return "alta" if self._alta() else "esec"
		s = self.sunet
		s.arunca(a)
		f = s.fereastra(a, minim, maxim, lambda: self._inutil(a, a + maxim))
		if f is None:
			if self._inutil(a, a + maxim):
				return ""
			if s.gata and not s.eroare and s.pana() > 5.0:
				self.sfarsit = a		# the sound ends here
				return ""
			mort = not s.prima and not s.cadre
			if mort and self._alta():
				s.inchide()
				self.sunet = None
				return "alta"
			_jurnal("no sound from the source at second %d: %s" % (a, s.eroare or "nothing came"))
			s.inchide()
			self.sunet = None
			if mort and not d.replici:
				self.motiv = "sunet"
				from Components.HdsSunetAvans import necitibila
				necitibila(self.sursa.cheie)
				return "sunet"
			return "esec"
		b, date, linistit, capat = f
		if capat:
			self.sfarsit = b
		durata = b - a
		porniri = s.porniriVorbire(a, b)
		if self._tacere(s, a, b) > durata - VORBA_MIN_S:
			d.adauga(a, b, [])
			return "gata"
		motor.durata, motor.urgent = durata, a - self.pozitie < 3.0
		# an answer usually takes 2-6 s; one that hangs must not hold up a text that is needed now
		motor.termen_gemini = motor.termen_altul = 14.0 if motor.urgent else 45.0
		motor.context = self._context(a)
		t = self.ceas()
		self._asteaptaPermisul(a, b)
		if self._inutil(a, b):
			return ""
		self.asteapta = t = self.ceas()
		if local is not None:
			text, limba, serv = self._peReceptor(local, date, lambda: self._inutil(a, b))
		else:
			text, limba, serv = motor.recunoaste(date, "adts", Oprire(lambda: self._inutil(a, b)))
		self.asteapta = 0.0
		if not text and serv in ("cota", "model", "serviciu", "oprit", ""):
			if serv != "oprit":
				self.motiv = serv or "serviciu"
			if serv == "cota":
				self.cota_pana = self.ceas() + COTA_S
			return "esec"
		self.motiv = ""
		d.cereri += 1
		d.sunet_s += durata
		linii = list(getattr(text, "linii", ()))
		if text and not getattr(text, "cu_timpi", True):
			if durata > FARA_TIMPI[1] + 1.0:
				self.fara_timpi = True		# this service does not say when: short pieces from now on
				return "gata"
			linii = [(x, y, z, "") for x, y, z in R.imparteText(str(text), 0.1, max(0.5, durata - 0.2))]
		asezate = R.aseaza(linii, durata, porniri)
		if asezate is None:
			_jurnal("the times of %s make no sense for %d s; shared by length" % (serv, durata))
			asezate = [[x, y, z, ""] for x, y, z in R.imparteText(" ".join(l[2] for l in linii), 0.1, durata - 0.2)]
		if not linistit and len(asezate) > 1 and asezate[-1][1] > durata - 0.8 and asezate[-1][0] > durata * 0.5:
			# cut in the middle of a sentence: it is written down whole with the next window
			ultima = asezate.pop()
			b = a + ultima[0] - 0.12
		self.limba = limba or self.limba
		aceeasi = bool(limba and limba == self.cfg["tinta"])
		if not aceeasi:
			self._traduce([x for x in asezate if not x[3]], limba)
		d.adauga(a, b, [[a + s_, a + e_, o, o if aceeasi else t_, 0 if aceeasi else 1] for s_, e_, o, t_ in asezate])
		if self.primul is None and asezate:
			self.primul = self.ceas() - self.cerute_de
			_jurnal("the first lines came %.1f s after they were needed" % self.primul)
		_jurnal("%s: %d lines from second %d to %d in %.1f s, %.0f s ahead, language %s" % (serv, len(asezate), a, b, self.ceas() - t, a - self.pozitie, limba or "?"))
		return "gata"

	def _asteaptaPermisul(self, a, b):
		"""a film may still turn out to have a subtitle: until then no service is asked"""
		while not self.permis and not self._inutil(a, b):
			self.trezeste.wait(0.25)
			self.trezeste.clear()

	def _peReceptor(self, local, date, oprit):
		from Components.HdsRepliciAvans import dinCuvinte
		try:
			wav = V.converteste(date, "adts", Oprire(oprit), max_s=70.0)
			cuvinte = audePeReceptor(local, wav[44:], oprit)
		except Exception as e:
			_jurnal("on the receiver: %s: %s" % (type(e).__name__, str(e)[:100]))
			self.local = None
			return "", "", "serviciu"
		if cuvinte is None:
			return "", "", "oprit"
		rez = Linii(" ".join(c[0] for c in cuvinte))
		rez.linii = [(a, b, t, "") for a, b, t in dinCuvinte(cuvinte)]
		return rez, self.limba, "receptor"

	def _alta(self):
		"""another way to the same sound, when the source has one"""
		try:
			return bool(self.sursa.alta is not None and self.sursa.alta())
		except Exception as e:
			_jurnal("the other way to the sound: %s" % type(e).__name__)
			return False

	@staticmethod
	def _tacere(s, a, b):
		with s.cond:
			return sum(max(0.0, min(b, b if y is None else y) - max(a, x)) for x, y in s.linisti if x < b and (y is None or y > a))

	def _context(self, a):
		with self.depozit.lacat:
			return [(r[2], r[3]) for r in self.depozit.replici if a - 30.0 < r[0] < a][-CONTEXT:]

	def _traduce(self, linii, limba):
		"""the lines a service did not translate itself, the whole window at once"""
		if not linii:
			return
		from Components.HdsTraducereAvans import Serviciu
		if getattr(self, "_serviciu", None) is None or self._serviciu.sursa != limba:
			self._serviciu = Serviciu(self.cfg["traducere"], limba, self.cfg["tinta"])
		rez = self._serviciu.cere([x[2] for x in linii], [o for o, _t in self._context(1e9)], "live", 20.0)
		if rez is None and len(linii) > 6:
			m = len(linii) // 2
			for parte in (linii[:m], linii[m:]):
				r = self._serviciu.cere([x[2] for x in parte], [], "live", 20.0)
				for x, t in zip(parte, r or ()):
					x[3] = t
		else:
			for x, t in zip(linii, rez or ()):
				x[3] = t


# ---------------------------------------------------------------------- on the screen (main loop)

_filme = {}		# key -> Film still working (one at a time, but a stopped one may be taken up again)


def filmul(sursa, cfg, titlu=""):
	cheie = "%s|%s" % (sursa.cheie, cfg["tinta"])
	f = _filme.get(cheie)
	if f is not None and not f.oprit and f.cfg.get("recunoastere") == cfg.get("recunoastere"):
		return f
	for x in list(_filme.values()):
		x.opreste()
	_filme.clear()
	f = _filme[cheie] = Film(sursa, cfg, titlu)
	f.porneste()
	return f


class Afisare(object):
	"""the lines of a Film on the screen of a player and in the dubbing voice, by the place of the picture"""

	def __init__(self, owner, film, timer=None):
		self.owner, self.film = owner, film
		self.widget = None
		self.index = None
		self.stare = None		# the text on the screen, for the web page
		self.voce = None
		self.versiune_voce = None
		self.vocea_la = 0.0
		self.pauza = False
		self.abateri = []		# how late each line was drawn
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
			timer.callback.append(self.pasSigur)
		self.timer = timer
		self.timer.start(50, True)

	def pozitie(self):
		"""the place of the picture in the film, in seconds"""
		from Components import HdsTimpFilm
		try:
			eroare, p = self.owner.session.nav.getCurrentService().seek().getPlayPosition()
		except Exception:
			return None
		return None if eroare or not isinstance(p, int) or p < 0 else HdsTimpFilm.pozitie(p) / 90000.0

	def pasSigur(self):
		ms = 200
		try:
			ms = self.pas()
		except Exception as e:
			import traceback
			u = traceback.extract_tb(e.__traceback__)[-1]
			_jurnal("screen: %s: %s at %s:%d" % (type(e).__name__, str(e)[:120], u[0].rsplit("/", 1)[-1], u[1]))
		if self.timer is not None:
			self.timer.start(ms, True)

	def pas(self):
		poz = self.pozitie()
		if poz is None:
			return 200
		self.film.laLocul(poz)
		d = self.film.depozit
		if d is None:
			return 100
		i = d.laPozitia(poz + 0.03)
		if i >= 0 and (poz >= d.sfarsitAfisare(i) or not (d.replici[i][3] or d.replici[i][2])):
			i = -1
		cheia = None if i < 0 else (d.replici[i][0], d.replici[i][3])
		if cheia != self.index:
			self.index = cheia
			self._scrie(None if i < 0 else d.replici[i], poz)
		urm = 0.1
		self._vocile(d)
		if self.voce is not None:
			urm = min(urm, self.voce.pas(poz, not self.pauza))
		k = d.laPozitia(poz + 0.03) + 1
		if k < len(d.starturi):
			urm = min(urm, max(0.01, d.starturi[k] - poz - 0.02))
		return max(10, int(urm * 1000))

	def _scrie(self, r, poz):
		from Components import HdsFraze as F, HdsFilmAvans
		D = HdsFilmAvans.dublajul()
		if r is None:
			self.stare = None
			if self.widget is not None:
				self.widget.hide()
			return
		self.stare = r[3] or " ".join((V._traducere().textNetradus() + " " + r[2]).split())
		self.abateri.append(round(poz - r[0], 2))
		del self.abateri[:-60]
		if D is not None and D.ascuns():
			if self.widget is not None:
				self.widget.hide()
			return
		F.arata(self, self.owner, "\n".join(doua(self.stare)))

	def _vocile(self, d):
		acum = time.monotonic()
		if acum < self.vocea_la:
			return
		self.vocea_la = acum + 1.0
		from Components import HdsFilmAvans
		D = HdsFilmAvans.dublajul()
		if D is not None:
			from Components.HdsStandbyTv import tvStins
			if tvStins():
				D = None
		if D is None or self.versiune_voce != D._versiune:
			if self.voce is not None:
				self.voce.opreste()
				self.voce = None
			self.versiune_voce = None
		if D is not None and self.voce is None:
			from Components.HdsVoceAvans import Voce
			self.versiune_voce = D._versiune
			self.voce = Voce(d, D.valoriVoce(True), D.redaGata, lambda: D.opreste("film"), D.ocupat, HdsFilmAvans.latenta,
				scurteaza=HdsFilmAvans.scurtator(self.film.cfg["traducere"], self.film.cfg["tinta"]))

	def opreste(self):
		if self.timer is not None:
			self.timer.stop()
			self.timer = None
		if self.voce is not None:
			self.voce.opreste()
			self.voce = None
			from Components import HdsFilmAvans
			D = HdsFilmAvans.dublajul()
			if D is not None:
				D.opreste("film")
		self.stare = self.index = None
		if self.widget is not None:
			self.widget.hide()
			self.widget = None


def doua(text, maxim=44):
	"""a long line on two rows, as evenly as it goes"""
	if len(text) <= maxim:
		return [text]
	locuri = [i for i, c in enumerate(text) if c == " "]
	if not locuri:
		return [text]
	i = min(locuri, key=lambda i: abs(i - len(text) / 2.0) - (6 if text[i - 1] in ",;:.?!" else 0))
	return [text[:i], text[i + 1:]]
