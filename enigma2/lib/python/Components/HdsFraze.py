# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""PRP2112A: whole translated sentences on the screen and in the dubbing voice.

The live station subtitle (HdsTraducereSubtitrari.pentruNucleu) and the speech recognition (HdsVorbireTV) give their
pieces to one HdsPropozitii.Adunator; each sentence is translated once, with the two before it as context, on a worker
thread; then it is shown whole, for its reading time, together with its voice. The delay after the speech is kept under
about 15 s: when it grows, the reading time gets shorter, the voice a little faster, and a whole sentence is left out
only at the very end. Everything but the translation runs on the main loop; the timer runs only while there is work."""
import re
import sys
import threading
import time
from collections import deque

from Components import HdsPropozitii as P

PAS_MS = 100
CITIRE_MIN_S = 2.5		# a sentence stays at least this long
CITIRE_MIN_GRABIT_S = 1.6	# and when the speech is far ahead
CITIRE = ((3.0, 15.0), (6.0, 18.0), (1e9, 21.0))	# (waited its turn up to, letters a second)
RAMANE_S = 2.5			# without a next sentence the text stays this much longer
VOCE_S = 3.5			# the text waits this long at most for its voice, from its translation
LITERE_LOC = 16.0	# letters a second the voice says at that speed: a longer text has no room in the time of its sentence
LUNGIRE = 1.15		# a Romanian translation against the English or German before it
LITERE_CUVANT = 6.2
VOCE_URMA_MAX_S = 4.0	# a voice later than this leaves a sentence out (its text was on the screen in time)
FACTOR_FILM = 1.25	# a film or a late picture: the most the voice hurries to end with its sentence
FACTOR_URMA = 1.32	# and when it is behind already
URMA_S = 1.5
FILM_MAX_S = 10.0	# a sentence longer than this is cut at a comma: its beginning is still ahead of the picture
# (waited its turn up to, speed of the voice), then (seconds of voice left up to, speed of the voice)
FACTORI = (((3.0, 1.0), (6.0, 1.12), (1e9, 1.25)), ((9.0, 1.0), (12.0, 1.12), (1e9, 1.25)))
# "No delay" chosen by the person: Romanian takes a third longer to say than the English or German before it (.102, 21.12:
# 10.6 s of voice for 7.6 s of speech), and at 1.25 the voice stayed 13 s behind the sentences for good
FACTORI_REPEDE = (((2.0, 1.0), (4.0, 1.15), (7.0, 1.3), (1e9, 1.45)), ((7.0, 1.0), (10.0, 1.15), (13.0, 1.3), (1e9, 1.45)))
TAIE_S = 14.0			# speech recognised in long windows
TAIE_FLUX_S = 8.0		# speech recognised on the receiver, known ~2 s after each word: a long sentence does not wait for its end
INTARZIERE_MAX_S = 20.0		# a sentence older than this is left out whole when another one waits after it
RESTANTA_UNIRE_S = 4.0		# after waiting this long two short sentences are shown together
RANDURI = 2.7			# a screen holds about 3 rows (the words do not fill them)
LITERE_RAND = 72		# of about 72 letters at size 100%
TERMEN_TRADUCERE_S = 3.5	# one sentence takes about 1 s; a slow service passes it on to the next one (p90 was 3-7 s on .102)
TRADUCERE_MAX_S = 9.0		# no answer from any service: the original, with its mark
FIR_LIBER_S = 45.0
CONTEXT = 2
LUNGIME_MAX = 1.8		# a translation longer than this next to its original holds something else too
REPETATE_MIN = 3		# so many words in a row, the same as in the translation before it, may be the context given again
DUBLU_S = 25.0			# SPS2112A: the station's subtitle comes 3-5 s after the speech: what the speech has already said is
DUBLU_PARTE = 0.6		# not said again for this long after the change; this part of its words are the same
RAMAS_SCURT_S = 7.0		# with this much text still to be read, the next sentences are translated shorter
LITERE_VOCE = 13.0		# letters a second, the Romanian voice of Google at 100%


def _jurnal(text):
	print("[HdsFraze] %s" % text)


def _T():
	from Components import HdsTraducereSubtitrari
	return HdsTraducereSubtitrari


def pornite():
	"""the setting: whole sentences (default) or at once, piece by piece, as before"""
	try:
		return _T().initConfig().ritm.value == "propozitii"
	except (AttributeError, KeyError):
		return True
	except ImportError:
		return False		# no interface (PC tests)


def faraIntarziere():
	"""the person chose "No delay" for live channels (HdsImagineIntarziata): then the voice hurries and long speech is translated
	shorter; otherwise the picture waits and the voice keeps its pace"""
	try:
		return getattr(_T().initConfig(), "sincron").value == "nu"
	except Exception:
		return False


def textCerut():
	"""the dubbing or the subtitles from speech are on: any subtitle a player has is wanted, before its sound"""
	try:
		from Components import HdsDublaj
		if HdsDublaj.activ():
			return True
		from Components import HdsVorbire
		s = HdsVorbire.initConfig()
		return bool(s.pornit.value and not s.numai_alese.value)
	except (AttributeError, KeyError, ImportError):
		return False


class Replica(object):
	__slots__ = ("nr", "original", "text", "inceput", "sfarsit", "gata", "netradus", "ceruta", "voce_ceruta", "motiv", "rostit")

	def __init__(self, nr, p, acum):
		self.nr, self.original, self.inceput, self.sfarsit, self.motiv = nr, p.text, p.inceput, p.sfarsit, p.motiv
		self.text = None
		self.ceruta = acum
		self.gata = 0.0
		self.netradus = self.voce_ceruta = False
		self.rostit = ""		# what the voice says: the text, or its shorter wording when the time is short


class Tradus(str):
	"""a translation with the shorter wording for the voice that came with it"""
	scurt = ""


def _cuvinte(text):
	return re.findall(r"\w+", text.casefold())


def sirComun(a, b):
	"""the longest run of words found in both lists -> its length"""
	cel_mai = 0
	rand = [0] * (len(b) + 1)
	for x in a:
		nou = [0] * (len(b) + 1)
		for j, y in enumerate(b):
			if x == y:
				nou[j + 1] = rand[j] + 1
				cel_mai = max(cel_mai, nou[j + 1])
		rand = nou
	return cel_mai


def repeta(original, tradus, inainte):
	"""True when the translation says again what a sentence before it said, though the originals do not: the model
	translated the context too, next to the new sentence or instead of it (.129, 21.12, Eduard 17:39: the voice said the same
	sentence two or three times; 21 of 325 sentences). inainte: (original, translation) of the sentences before"""
	o, t = _cuvinte(original), _cuvinte(tradus)
	for vechi_o, vechi_t in inainte:
		comune = sirComun(t, _cuvinte(vechi_t))
		if comune >= REPETATE_MIN and 2 * sirComun(o, _cuvinte(vechi_o)) < comune:
			return True
	return False


def faraRepetate(original, tradus, inainte):
	"""the translation without its sentences already said before; "" when nothing new is left"""
	bucati = re.findall(r"[^.!?…]+[.!?…]*\s*", tradus)
	return "".join(x for x in bucati if not repeta(original, x, inainte)).strip()


class FirTraducere(object):
	"""one worker thread for the sentences; sentences that wait together leave in one request"""

	def __init__(self):
		self.cond = threading.Condition()
		self.cereri = deque()
		self.raspunsuri = deque()
		self.fir = None
		self.tr = None
		self.cereri_trimise = 0
		self.inainte = deque(maxlen=CONTEXT + 1)	# (original, translation) of the last sentences
		self.repetate = 0

	def cere(self, epoca, nr, text, lant, sursa, tinta, context, scurt=False, cuvinte=0):
		"""cuvinte: the words the voice has time for, when the translation will not fit (0: it fits)"""
		with self.cond:
			self.cereri.append((epoca, nr, text, lant, sursa, tinta, context, scurt, cuvinte))
			if self.fir is None or not self.fir.is_alive():
				self.fir = threading.Thread(target=self._lucru, name="HdsFraze", daemon=True)
				self.fir.start()
			self.cond.notify()

	def goleste(self):
		with self.cond:
			self.cereri.clear()
			self.raspunsuri.clear()
			self.inainte.clear()

	def _lucru(self):
		while True:
			with self.cond:
				if not self.cereri:
					self.cond.wait(FIR_LIBER_S)
					if not self.cereri:
						self.fir = None
						return
				prima = self.cereri.popleft()
				lot = [prima]
				while self.cereri and len(lot) < 6 and self.cereri[0][0] == prima[0] and self.cereri[0][5] == prima[5]:
					lot.append(self.cereri.popleft())
			try:
				texte, eroare = self._traduce([x[2] for x in lot], prima[3], prima[4], prima[5], prima[6], prima[7],
					dict((x[2], x[8]) for x in lot if x[8]))
			except Exception as e:
				texte, eroare = None, "%s: %s" % (e.__class__.__name__, str(e)[:120])
			for i, x in enumerate(lot):
				self.raspunsuri.append((x[0], x[1], texte[i] if texte else None, eroare))

	def _traduce(self, texte, lant, sursa, tinta, context, scurt=False, cuvinte=None):
		"""several sentences in one request; when the model does not give one line for each (.107, 21.12: "Hbo." next to two
		long ones), each by itself"""
		rez, eroare = self._cere(texte, lant, sursa, tinta, context, scurt, *(cuvinte,) if cuvinte else ())
		if rez is not None and context:
			for i, t in enumerate(texte):
				if rez[i] and len(rez[i]) > LUNGIME_MAX * len(t) + 25:
					# a model finished the piece with the words of the context, already translated (.102, 21.12)
					una, _e = self._cere([t], lant, sursa, tinta, (), scurt, *(cuvinte,) if cuvinte else ())
					rez[i] = una[0] if una and una[0] else rez[i]
		if rez is None and len(texte) > 1:
			rez = []
			for i, t in enumerate(texte):
				una, eroare = self._cere([t], lant, sursa, tinta, tuple(context) + tuple(texte[:i]), scurt, *(cuvinte,) if cuvinte else ())
				rez.append(una[0] if una else None)
		if rez is not None:
			for i, t in enumerate(texte):
				if rez[i]:
					rez[i] = self._scurtaCurata(t, self._oSingura(t, rez[i], lant, sursa, tinta, scurt, cuvinte))
					if rez[i]:
						self.inainte.append((t, rez[i]))
		return rez, eroare

	def _scurtaCurata(self, text, tradus):
		"""IAT2112A: the shorter wording is the one that is heard: it does not say the sentence before it either"""
		scurta = getattr(tradus, "scurt", "")
		if scurta and repeta(text, scurta, list(self.inainte)):
			curat = faraRepetate(text, scurta, list(self.inainte))
			from Components.HdsVoceAvans import pastreaza
			tradus.scurt = curat if curat and pastreaza(tradus, curat) else ""
		return tradus

	def _oSingura(self, text, tradus, lant, sursa, tinta, scurt, cuvinte=None):
		"""the sentence is said once: a translation holding the sentence before it again is asked for without context"""
		inainte = list(self.inainte)
		if not repeta(text, tradus, inainte):
			return tradus
		self.repetate += 1
		una, _e = self._cere([text], lant, sursa, tinta, (), scurt, *(cuvinte,) if cuvinte else ())
		nou = una[0] if una else None
		if nou:
			# asked for without the context, it cannot hold it: the same words are really said again ("the Christmas market in
			# Dortmund" in two sentences one after another, WELT, .102, 21.12 15:28)
			return nou
		curat = faraRepetate(text, tradus, inainte)
		_jurnal("the sentence before was given again, taken out: %s" % tradus[:60])
		return curat or None

	def _cere(self, texte, lant, sursa, tinta, context, scurt, cuvinte=None):
		T = _T()
		if self.tr is None:
			self.tr = T.Traducator(cu_trezire=False)
		tr = self.tr
		lant = [dict(c, tinta=tinta, integral=True) for c in lant if not T.ceLipseste(c)]
		if not lant:
			return None, "no translation service"
		lot = T.Lot([T.Lucrare(lant[0], sursa or "", list(texte), list(context), time.monotonic(), lant=lant)])
		toate = {c["serviciu"]: list(c.get("chei") or ([c["cheie"]] if c.get("cheie") else [])) for c in lant}

		def executa(cfg, termen):
			# only the language models take instructions; the other services go the usual way of the subtitles
			model = cfg["serviciu"] in T.MODELE_DE_LIMBAJ
			fel = ("live_voce" if cuvinte else "live_scurt" if scurt else "live") if model else "subtitrari"
			trimise = ["[%d] %s" % (cuvinte[t], t) if t in cuvinte else t for t in lot.texte] if model and cuvinte else list(lot.texte)
			# one long sentence written on two lines by a model is still its translation
			rez = T.traduceAcum(dict(cfg, integral=not model, fraze=model), trimise, lot.sursa, cfg["tinta"], lot.context, termen, tr._trimite, fel=fel)
			if cuvinte:
				rez = [despartit(t) for t in rez]
			T.verificaIntegral(cfg, lot.texte, rez, lot.sursa)
			return rez
		self.cereri_trimise += 1
		_lot, rez, eroare, _ms, info = tr._trimiteLot(lot, toate_cheile=toate, executa=executa, termen_s=TERMEN_TRADUCERE_S)
		for cfg, e in info.get("erori", ()):
			_jurnal("translation %s: %s HTTP %s %s" % (cfg.get("serviciu"), getattr(e, "fel", "?"), getattr(e, "cod", None),
				str(getattr(e, "text", ""))[:80]))
		if rez is None:
			return None, getattr(eroare, "fel", None) or "every service rests after errors"
		pereche = dict(zip(lot.texte, rez))
		return [pereche.get(t) for t in texte], None


def despartit(text):
	"""the answer "whole || shorter" -> the whole text, with .scurt when it keeps every name and number"""
	if not isinstance(text, str):
		return text
	intreg, _semn, scurt = text.partition("||")
	t = Tradus(re.sub(r"^\s*\[\d+\]\s*", "", intreg).strip())
	scurt = re.sub(r"^\s*\[\d+\]\s*", "", scurt.split("||")[0]).strip()
	if scurt and len(scurt) < len(t):
		from Components.HdsVoceAvans import pastreaza
		t.scurt = scurt if pastreaza(t, scurt) else ""
	return t


_FIR = [None]


def firul():
	if _FIR[0] is None:
		_FIR[0] = FirTraducere()
	return _FIR[0]


class Fraze(object):
	"""the sentences of one screen (InfoBar or a player)"""

	def __init__(self, owner, timer=None, ceas=time.monotonic, fir=None):
		self.owner, self.ceas = owner, ceas
		self.ceas_baza = ceas
		self.fir = fir or firul()
		self.widget = None
		self.epoca = 0
		self.nr = 0
		self.masurari = deque(maxlen=60)	# (delay start -> screen, letters, voice wait) of the last sentences
		self.contor = {"propozitii": 0, "aratate": 0, "sarite": 0, "netraduse": 0, "voci_sarite": 0}
		self.spuse = deque(maxlen=6)	# (when, canal, words) of the last sentences recognised from speech
		self.voci = deque(maxlen=60)	# how late each voice started, against its place in the picture
		self.stare = None		# last text on screen, for the web page
		self._zero()
		if timer is None:
			from enigma import eTimer
			timer = eTimer()
			timer.callback.append(self.pasSigur)
		self.timer = timer
		self.merge = False

	def _zero(self):
		self.adunator = P.Adunator()
		self.vii = P.PaginiVii()
		self.ceas = self.ceas_baza
		self.film = False		# the times are places in the film, whose sound comes before it is heard
		self.din_fata = None		# IAT2112A: the clock of the live end, when the station pages are read there
		self.coada = deque()
		self.de_citit = deque()		# IAT2112A: shown sentences of a film or a late picture whose voice has not started
		self.parti = deque()		# (when, text): the next parts of the sentence on screen
		self.context = deque(maxlen=CONTEXT)
		self.dupa_parte = False		# the piece before was only a part of its sentence
		self.pe_ecran = None
		self.pana = self.pleaca = 0.0
		self.sursa_fel = None		# "post" (station subtitle) or "vorbire"
		self.canal = None
		self.setari = (None, None, None)

	def goleste(self, motiv=""):
		"""another channel, a jump, stop: nothing of the old text comes any more"""
		if self.coada or self.pe_ecran or self.adunator.cuvinte:
			_jurnal("cleared (%s): %d sentences waiting" % (motiv or "stop", len(self.coada)))
		self.epoca += 1
		self.fir.goleste()		# what is on its way for the old channel is neither shown nor read (epoca)
		if self.pe_ecran is not None:
			dub = self._dublaj()
			if dub is not None:
				dub.opreste("film")
		self.ascunde()
		self._zero()
		self._opreste()

	def laEveniment(self, ev):
		if felEveniment(ev) and self.canal is not None:
			self.goleste("channel changed")

	def _porneste(self):
		if not self.merge:
			self.merge = True
			self.timer.start(PAS_MS, False)

	def _opreste(self):
		if self.merge:
			self.merge = False
			self.timer.stop()

	# ------------------------------------------------------------------ in
	def paginaPostului(self, texte, canal, lant, sursa, tinta, film=None, din_fata=None):
		"""a page of the station subtitle -> True: it is live, its sentences come from here (the page itself is not shown);
		film, din_fata (IAT2112A): the clock of the late picture and that of the live end, where this page was read"""
		if self.canal != canal or self.sursa_fel == "vorbire" or (self.din_fata is None) != (din_fata is None):
			viu = _VII.get(canal, False)
			self.goleste("channel")
			self.canal, self.sursa_fel = canal, "post"
			self.vii.viu = viu
			if din_fata is not None:
				self.film, self.ceas, self.din_fata = True, film, din_fata
		text = " ".join(" ".join(t.split()) for t in texte if t and t.strip())
		if not self.vii.viu and self.dejaSpus(text, canal):
			return True
		acum = (self.din_fata or self.ceas)()
		era = self.vii.viu
		viu = self.vii.pagina(text)
		if viu != era:
			_VII[canal] = viu
			_jurnal("the subtitle of %s is %s" % (canal, "live: whole sentences" if viu else "prepared: page by page"))
			if not viu:
				self.adunator.goleste()
		if not viu:
			# the pages seen while it is not known yet are kept, so that nothing is lost when it proves live
			self.adunator.stare(text, acum)
			if self.vii.intregi > 1:
				self.adunator.goleste()
				self.adunator.stare(text, acum)
			return False
		self.setari = (lant, sursa, tinta)
		self.adunator.stare(text, acum)
		self._porneste()
		return True

	def sunet(self, text, inceput, sfarsit, limba, lant, tinta, canal, sigur=True, pauza=False, film=None, taie_la=TAIE_S):
		"""the text of one sound window, in the spoken language; film: the clock of a film (its place in seconds), when the
		times are places in it: each sentence is shown when the picture gets there; taie_la: a sentence still going on after so
		many seconds is given in parts, cut at a comma"""
		if self.canal != canal or self.sursa_fel != "vorbire" or self.film != (film is not None):
			self.goleste("channel")
			self.canal, self.sursa_fel = canal, "vorbire"
			self.adunator = P.Adunator(pauza=1e9, max_secunde=taie_la if film is None else min(taie_la, FILM_MAX_S))
			if film is not None:
				self.film, self.ceas = True, film
		if text and self.setari[0] is not None and limba and self.setari[1] not in ("", limba):
			self._propozitii(self.adunator.scoate(self.ceas(), True))		# another language starts another sentence
		self.setari = (lant, limba or self.setari[1] or "", tinta)
		self.adunator.max_secunde = taie_la
		self.adunator.adauga(text, inceput, sfarsit, sigur)
		if pauza or not text:
			self.adunator.pauzaAcum()
		self._porneste()

	# ------------------------------------------------------------------ step
	def pasSigur(self):
		try:
			self.pas()
		except Exception as e:
			import traceback
			f = traceback.extract_tb(e.__traceback__)[-1]
			_jurnal("step: %s: %s at %s:%d" % (e.__class__.__name__, str(e)[:120], f[0].rsplit("/", 1)[-1], f[1]))
			self.goleste("error")

	def pas(self):
		acum = self.ceas()
		if not self._canalulMeu():
			self.goleste("channel")
			return
		self._propozitii(self.adunator.scoate(self.din_fata() if self.din_fata else acum, self.sursa_fel == "vorbire" and
			bool(self.adunator.cuvinte) and acum - self.adunator.schimbat > 14.0))
		while self.fir.raspunsuri:
			epoca, nr, text, eroare = self.fir.raspunsuri.popleft()
			if epoca == self.epoca:
				self._tradus(nr, text, eroare, acum)
		for r in self.coada:
			if r.text is None and acum - r.ceruta > TRADUCERE_MAX_S:
				self._tradus(r.nr, None, "no answer in %d s" % TRADUCERE_MAX_S, acum)
		self._afisare(acum)
		if not self.coada and not self.de_citit and self.pe_ecran is None and not self.adunator.cuvinte and self.adunator.scurta is None:
			self._opreste()

	def _canalulMeu(self):
		try:
			ref = self.owner.session.nav.getCurrentlyPlayingServiceReference()
		except AttributeError:
			return True
		if ref is None or ref.toString() != self.canal:
			return False
		return self.sursa_fel != "post" or bool(getattr(self.owner, "subtitles_enabled", True))

	def dejaSpus(self, text, canal):
		"""the speech has just said this sentence; the station writes it a few seconds later (the source has changed between them)"""
		cuvinte = _cuvinte(text)
		if len(cuvinte) < 3:
			return False
		acum = self.ceas_baza()
		spuse = [cuv for cand, c, cuv in self.spuse if c == canal and acum - cand < DUBLU_S]
		# one page of the station may hold the end of a sentence and the beginning of the next one
		if not any(sum(1 for c in cuvinte if c in unul | altul) >= DUBLU_PARTE * len(cuvinte)
				for unul, altul in zip(spuse, spuse[1:] + [frozenset()])):
			return False
		_jurnal("said already from the speech, not again from the station's subtitle: %s" % text[:60])
		return True

	def _propozitii(self, propozitii):
		acum = self.ceas()
		for p in propozitii:
			if self.sursa_fel == "post" and self.dejaSpus(p.text, self.canal):
				continue
			self.nr += 1
			self.contor["propozitii"] += 1
			r = Replica(self.nr, p, acum)
			self.coada.append(r)
			lant, sursa, tinta = self.setari
			ramas = max(0.0, self.pana - acum) + sum(len(x.text or x.original) for x in self.coada if x is not r) / LITERE_VOCE
			if sursa and sursa == tinta:
				self._tradus(r.nr, p.text, None, acum)
			else:
				# a part of a sentence is translated alone: next to the part before it, models give both again
				parte = p.motiv in ("vechi", "lung")
				self.fir.cere(self.epoca, r.nr, p.text, lant or (), sursa, tinta, () if parte or self.dupa_parte else tuple(self.context),
					ramas > RAMAS_SCURT_S and faraIntarziere(), **self._cuvinteLoc(p))
				self.dupa_parte = parte
			self.context.append(p.text)

	def _cuvinteLoc(self, p):
		"""IAT2112A: the words the voice can say while this sentence is spoken, asked for when its translation will be longer"""
		loc = max(1.0, p.sfarsit - p.inceput)
		if not self.film or self._dublaj() is None or len(p.text) * LUNGIRE <= loc * LITERE_LOC:
			return {}
		return {"cuvinte": max(2, int(loc * LITERE_LOC / LITERE_CUVANT))}

	def _tradus(self, nr, text, eroare, acum):
		for r in self.coada:
			if r.nr == nr and r.text is None:
				r.gata = acum
				if text and text.strip():
					r.text = " ".join(text.split())
					scurt = getattr(text, "scurt", "")
					r.rostit = scurt if scurt and len(r.text) > (r.sfarsit - r.inceput) * LITERE_LOC else r.text
				else:
					self.contor["netraduse"] += 1
					r.netradus = True
					r.text = " ".join((_T().textNetradus() + " " + r.original).split())
					_jurnal("sentence not translated (%s)" % eroare)
				return

	def _dublaj(self):
		dub = sys.modules.get("Components.HdsDublaj")
		try:
			return dub if dub is not None and dub.activ() else None
		except Exception:
			return None

	def _afisare(self, acum):
		dub = self._dublaj()
		if dub is not None:
			dub.din_timp = self.film
			# the voices of the next sentences are made as soon as they are translated
			for i, r in enumerate(self.coada):
				if i > (3 if self.film else 2) or r.text is None:
					break
				if not r.voce_ceruta:
					r.voce_ceruta = True
					if not r.netradus:
						peste = max(self.pana, r.inceput - 0.2 if self.film else 0.0) - acum
						dub.pregateste(r.rostit or r.text, max(0.0, peste) + sum(len(x.text or "") for x in list(self.coada)[:i]) / 15.0)
		if self.film:
			# the text comes with its picture whatever the voice still reads; the voices follow one after another
			if dub is not None:
				self._citeste(acum, dub)
			while self.coada and self.coada[0].text is not None and acum >= self.coada[0].inceput - 0.2:
				r = self.coada.popleft()
				if dub is not None and not r.netradus:
					self.de_citit.append(r)
				self._arata(r, acum, dub, None)
		elif self.coada and self.coada[0].text is not None and acum >= self.pana and not (dub is not None and dub.ocupat()):
			r = self.coada[0]
			intarziere = acum - r.inceput
			if intarziere > INTARZIERE_MAX_S and len(self.coada) > 1 and self.coada[1].text is not None:
				self.coada.popleft()
				self.contor["sarite"] += 1
				_jurnal("sentence left out, %.1f s after the speech: %s" % (intarziere, r.text[:60]))
				return
			restanta = max(0.0, acum - r.gata)
			if restanta > RESTANTA_UNIRE_S and len(self.coada) > 1 and self.coada[1].text is not None and \
					not r.netradus and not self.coada[1].netradus and len(r.text) + len(self.coada[1].text) < peEcran():
				u = self.coada[1]
				del self.coada[1]
				r.text, r.original, r.sfarsit = r.text + " " + u.text, r.original + " " + u.original, u.sfarsit
				if dub is not None:
					r.gata = acum - restanta
					dub.pregateste(r.text)
			voce = dub.vocea(r.text, max(r.gata, self.pana)) if dub is not None and not r.netradus else 0.0
			if voce is None and acum - max(r.gata, self.pana) < VOCE_S:
				return
			self.coada.popleft()
			self._arata(r, acum, dub, voce)
			return
		if self.parti and acum >= self.parti[0][0]:
			self._scrie(self.parti.popleft()[1], dub)
		if self.pe_ecran is not None and acum >= self.pleaca and not (dub is not None and dub.ocupat()):
			self.ascunde()

	def _citeste(self, acum, dub):
		"""the voice of the next sentence already on the screen, when the one before it has ended"""
		while self.de_citit and not dub.ocupat():
			r = self.de_citit[0]
			urma = acum - r.inceput
			if urma > VOCE_URMA_MAX_S:
				self.de_citit.popleft()
				self.contor["voci_sarite"] += 1
				_jurnal("voice left out, %.1f s behind the picture: %s" % (urma, r.text[:60]))
				continue
			voce = dub.vocea(r.rostit, max(r.gata, r.inceput))
			if voce is None and urma < VOCE_URMA_MAX_S - 1.0:
				return		# being made
			self.de_citit.popleft()
			urmatoarea = next((x.inceput for x in list(self.de_citit) + list(self.coada)), r.sfarsit + 0.1)
			factor = 1.0 if not voce else max(1.0, min(FACTOR_URMA if urma > URMA_S else FACTOR_FILM, voce / max(1.0, urmatoarea - acum)))
			dub.propozitie(r.rostit, factor)
			self.voci.append(round(urma, 1))
			_jurnal("voice %.1f s behind the picture, %s x%.2f%s" % (urma, "%.1f s" % voce if voce else "not ready", factor,
				", shorter: %s" % r.rostit if r.rostit != r.text else ""))
			return

	def _arata(self, r, acum, dub, voce):
		intarziere = acum - r.inceput
		restanta = max(0.0, acum - (max(r.gata, r.inceput) if self.film else r.gata))
		litere = next(v for lim, v in CITIRE if restanta <= lim)
		durata = max(CITIRE_MIN_S if restanta <= CITIRE[0][0] else CITIRE_MIN_GRABIT_S, len(r.text) / litere)
		# what is left to read after this one started: a long sentence, or several waiting, are read a little faster at once
		ramas = (len(r.text) + sum(len(x.text or x.original) for x in self.coada)) / LITERE_VOCE
		dupa_rand, dupa_ramas = FACTORI_REPEDE if faraIntarziere() else FACTORI
		factor = max(next(v for lim, v in dupa_rand if restanta <= lim), next(v for lim, v in dupa_ramas if ramas <= lim))
		if self.film:
			# IAT2112A: the sentences are known ahead: this one ends when the next one is spoken in the picture
			loc = max(1.0, (self.coada[0].inceput if self.coada else r.sfarsit + 0.1) - acum)
			durata = min(durata, max(CITIRE_MIN_GRABIT_S, loc))
		elif dub is not None and not r.netradus:
			dub.propozitie(r.text, factor)
			if voce:
				durata = max(durata, voce / factor)
		self.pe_ecran = r
		self.pana = acum + durata
		self.pleaca = self.pana + RAMANE_S
		self.contor["aratate"] += 1
		self.masurari.append((round(intarziere, 1), len(r.text), None if voce is None else round(voce, 1)))
		self.stare = r.text
		if self.sursa_fel == "vorbire":
			self.spuse.append((self.ceas_baza(), self.canal, frozenset(_cuvinte(r.original) + _cuvinte(r.text))))
		# a sentence longer than the screen (big letters) is shown in two or three parts, in step with its voice
		bucati = imparte(r.text, peEcran())
		self.parti.clear()
		la = acum
		for i, b in enumerate(bucati[:-1]):
			la += durata * len(b) / len(r.text)
			self.parti.append((la, bucati[i + 1]))
		self._scrie(bucati[0], dub)
		_jurnal("%.1f s after the speech (%.1f s long, whole %.1f s after its end, translated in %.1f), %.1f s on screen, voice %s x%.2f, "
			"%d waiting: %s < %s" % (intarziere, r.sfarsit - r.inceput, r.ceruta - r.sfarsit, r.gata - r.ceruta, durata,
			"none" if not voce else "%.1f s" % voce, factor, len(self.coada), r.text, r.original[:70]))

	def _scrie(self, text, dub):
		if dub is not None and dub.ascuns():
			if self.widget is not None:
				self.widget.hide()
		else:
			arata(self, self.owner, text)

	def ascunde(self):
		self.pe_ecran = None
		self.parti.clear()
		self.pana = self.pleaca = 0.0
		self.stare = None
		if self.widget is not None:
			self.widget.hide()


def peEcran():
	"""letters that fit on about three rows with the size chosen for the subtitles"""
	try:
		from Components.HdsSubtitrariAspect import stare
		marime = int(stare()["marime"])
	except Exception:
		marime = 100
	return max(60, int(RANDURI * LITERE_RAND * 100 / max(50, marime)))


def imparte(text, maxim):
	"""the text in as few parts of at most `maxim` letters as it takes, cut near equal lengths, after a comma or sentence
	end when there is one near"""
	n = -(-len(text) // maxim)
	parti = []
	while n > 1:
		tinta = len(text) // n
		locuri = [i for i, c in enumerate(text) if c == " " and i <= maxim and i > tinta // 2]
		if not locuri:
			break
		i = min(locuri, key=lambda i: abs(i - tinta) - (maxim // 5 if text[i - 1] in ",;:.?!\u2026" else 0))
		parti.append(text[:i])
		text = text[i + 1:]
		n -= 1
	return parti + [text]


def legaCanalul(la_eveniment, la_standby=None):
	"""the events of the main service (not of the small picture) and the way into standby; True when they were linked"""
	legat = False
	try:
		import NavigationInstance
		NavigationInstance.instance.event.append(la_eveniment)
		legat = True
	except Exception as e:
		_jurnal("service events: %s" % e.__class__.__name__)
	if la_standby is not None:
		try:
			from Components.config import config
			config.misc.standbyCounter.addNotifier(la_standby, initial_call=False)
		except Exception as e:
			_jurnal("standby: %s" % e.__class__.__name__)
	return legat


def dezleagaCanalul(la_eveniment):
	try:
		import NavigationInstance
		NavigationInstance.instance.event.remove(la_eveniment)
	except Exception:
		pass


def felEveniment(ev):
	""""inceput" / "sfarsit" of the main service, "" for any other event"""
	from enigma import iPlayableService as E
	return "inceput" if ev == E.evStart else "sfarsit" if ev in (E.evEnd, getattr(E, "evStopped", E.evEnd)) else ""


_VII = {}		# channel -> its subtitle was live in this session: whole sentences from the first page


def arata(cui, owner, text):
	"""text on the widget of `cui`, above the subtitle widget of the service"""
	from enigma import eSubtitleWidget, ePoint, eSize
	window = owner.subtitle_window
	if cui.widget is None:
		cui.widget = eSubtitleWidget(window.instance)
		cui.widget.move(ePoint(0, 0))
		cui.widget.resize(eSize(window.instance.size().width(), window.instance.size().height()))
		cui.widget.setZPosition(1)
	window.show()
	# measured on ZGEMMA H8.2H Plus: the window may say shown while its instance is hidden (isVisible 0)
	if not window.instance.isVisible():
		window.instance.show()
	cui.widget.show()
	getattr(cui.widget, "showSpoken", cui.widget.showSample)(text)


def pentru(owner, face=True):
	"""the sentences of this screen (made at the first use)"""
	f = getattr(owner, "hdsFraze", None)
	if f is None and face and owner is not None and getattr(owner, "subtitle_window", None) is not None:
		f = owner.hdsFraze = Fraze(owner)
		legaCanalul(f.laEveniment)
		close = getattr(owner, "onClose", None)
		if close is not None:
			close.append(lambda: inchide(owner))
	return f


def inchide(owner):
	f = getattr(owner, "hdsFraze", None)
	if f is not None:
		f.goleste("closed")
		dezleagaCanalul(f.laEveniment)
		f.widget = None
		owner.hdsFraze = None


def _refAcum(owner):
	ref = owner.session.nav.getCurrentlyPlayingServiceReference()
	return ref.toString() if ref else None


def pagina(widget, generatie, texte, lant, sursa, tinta):
	"""from the translation hook: True when the page is a state of a live subtitle (its text comes whole from here and the
	page is not drawn), False when it goes its usual way"""
	if not pornite() or not generatie:
		return False
	from Components import HdsPisteLimbi
	owner = HdsPisteLimbi.infobarActiv()
	f = pentru(owner)
	if f is None:
		return False
	canal = _refAcum(owner)
	tarziu = dinFata(owner)
	if tarziu is not None:
		# IAT2112A: its text was taken when it came in at the live end (paginaDinFata)
		if f.canal != canal or f.din_fata is None or not f.vii.viu:
			return False
	elif canal is None or not f.paginaPostului(texte, canal, lant, sursa, tinta):
		return False
	# an answered page without text: the display queue of the kernel goes on and draws nothing
	widget.requireTranslation(generatie)
	widget.setTranslation(generatie, [])
	return True


def dinFata(owner):
	"""IAT2112A: the delay of this screen when the kernel reads the station subtitle at the live end, else None"""
	i = getattr(owner, "hdsIntarziere", None)
	return i if i is not None and i.dinFata() else None


def paginaDinFata(texte, lant, sursa, tinta):
	"""a page announced at the live end of a late picture (HdsTraducereSubtitrari.pentruNucleu, before its time): True when it is
	a state of a live subtitle, whose whole sentences come from here"""
	if not pornite():
		return False
	from Components import HdsPisteLimbi
	owner = HdsPisteLimbi.infobarActiv()
	i, f, canal = dinFata(owner), pentru(owner), _refAcum(owner)
	if i is None or f is None or canal is None:
		return False
	return f.paginaPostului(texte, canal, lant, sursa, tinta, i.ceasul, i.capat)


def eViu():
	"""the subtitle of the current channel is live and goes through here"""
	if not pornite():
		return False
	from Components import HdsPisteLimbi
	owner = HdsPisteLimbi.infobarActiv()
	f = getattr(owner, "hdsFraze", None)
	return bool(f is not None and f.sursa_fel == "post" and f.vii.viu and f.canal == _refAcum(owner))
