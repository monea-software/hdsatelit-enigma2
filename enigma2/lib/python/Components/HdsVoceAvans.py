# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""AVA2112A: the voice of a film made before it is needed (Eduard 21.12.2026 13:04, Gladiator II: the man's voice of Microsoft takes
1-5 s, so it was heard 4-5 s after its line).

The lines of the film are known with their times (Components/HdsRepliciAvans.Depozit). The voices of the next PREGATITE of them are
asked for, decoded and trimmed on worker threads, and each one starts at the moment of its line. A voice that has still not come
shortly before its turn is asked from the next service too, and the first that comes is heard. When a voice is longer than the
room until the next line it is made a little faster, at most FACTOR_MAX; what still does not fit moves the next one a little
later: nothing is skipped and nothing overlaps. A jump throws away what waited.

HdsDublaj keeps the sound device, the volume of the film and the settings; here only the timing. Nothing imports enigma2 on load."""
import array
import bisect
import re
import threading
import time
from collections import OrderedDict

PREGATITE = 24			# voices asked for ahead (kept as they came, about 6 KB a second)
ADUNA_S = 60.0			# further than this the lines are gathered until there are GRUP of them for one request
ORIZONT_S = 130.0		# but not further than this
DECODARE_AVANS_S = 30.0		# decoded (96 KB a second) only when this near, or nearer to six times what a decoding takes here
FACTOR_MAX = 1.25
REZERVA_LOT_S = 14.0		# with it, in the same go, the lines of the next seconds that have no voice either (after the start or a jump)
REZERVA_S = 1.0			# a voice not here this long before its turn, plus the time the reserve takes here, is asked from another service
INCERCARI = 3			# the chosen service is asked again after a failure while there is time (DIN_NOU_S before the line)
DIN_NOU_S = 9.0
RABDARE_S = 25.0		# how long the chosen service is waited for when there is time
TARZIU_S = 2.5			# a voice that comes later than this after its line is not started any more
RAMAS_MAX_S = 4.0		# ready voices held back by those before them (a dense dialogue) are said faster (GRABA_S), and still read until
				# this late; then one is left out and counted, or a receiver that was busy for a moment would speak seconds
				# behind the picture for minutes
GRABA_S = 0.35			# ready voices that would start this late are made faster, up to FACTOR_MAX, while those before them are heard
GRABA_CATE = 5
PRIVESTE = 4			# the speed looks at this many lines together, so a dense dialogue is a little faster from its start
SALT_S = 1.2			# the clock of the film moved this much more or less than the time that passed: a jump
MAX_PCM = 5 * 1024 * 1024
# A line that cannot be said in its time even a little faster is said in fewer words (a language model of the translation shortens it,
# only for the voice, the screen keeps it whole): a voice that falls behind the picture is no dubbing.
SCURT_ORIZONT_S = 170.0		# looked for this far ahead
SCURT_LOT = 16
SCURT_ASTEAPTA_S = 14.0		# nearer than this to its line it is read as it is
SCURT_DECALAJ_S = 0.35		# a line that would start this late because of those before it: they are said in fewer words
SCURT_MINIM = 0.55		# never less than this part of a line
PACE = 12.5			# letters a second of an ordinary voice; a slower one (Google) may be quickened more
FIRE = 4			# requests at the same time (they mostly wait)
GRUP = 5			# lines in one request to Microsoft, when there is time
GRUP_LITERE = 480
GRUP_AVANS_S = 9.0		# what a request takes besides the length of its voice: the group must still come in time
# measured on 21.12.2026 with the man's Romanian voice of Microsoft: about 5 s until the first sound whatever is asked (15 s at
# times), then a little faster than it is spoken. Line by line, one after another, it does not keep up with a film; several
# lines in one request, cut by the times of the words that come with the sound, and a few requests at once, do.
UNIRE_S = 0.35			# a sentence that goes on in the next line is read in one breath when the pause is at most this
UNIRE_LITERE = 170
OCTETI_S = 96000.0		# 48 kHz, mono, 16 bits
LITERE_S = 13.0			# letters a second, for the first guess of a length
_CAPAT = re.compile(r"[.?!\u2026:][\"'\u201d\u2019\u00bb)\]]*\s*$")


def _jurnal(text):
	print("[HdsVoceAvans] %s" % text)


class Unitate(object):
	"""one line, or a sentence written on two or three lines, read in one breath"""
	__slots__ = ("s", "e", "loc", "text", "stare", "pcm", "durata", "factor", "ceruta", "rezerva", "motor", "ramase", "spusa", "ghicita", "cu", "incercari", "rostit", "litere", "loc_litere", "gata_la", "grabita")

	def __init__(self, s, e, text):
		self.s, self.e, self.text = s, e, text
		self.loc = 0.0			# seconds until the next one
		self.stare = "noua"		# noua, ceruta, sunet (came, not decoded yet), gata, esec
		self.litere = 0
		self.loc_litere = 0		# letters it may have, when it has to be shorter
		self.gata_la = 0.0		# where the film was when the voice was ready
		self.grabita = False	# asked to be made faster
		self.pcm = b""
		self.durata = 0.0
		self.factor = 1.0
		self.ceruta = 0.0
		self.rezerva = False
		self.motor = ""
		self.ramase = 0			# requests still under way
		self.spusa = False
		self.ghicita = 0.0
		self.cu = 1
		self.incercari = 0		# failures of the chosen service
		self.rostit = None		# what the voice says, when it is shorter than the line; False: looked at, stays as it is


# "BOY: Hurry up!", "NARRATOR: ..." (written for those who do not hear who speaks), "(LAUGHS)": on the screen, not in the voice
_VORBITOR = re.compile(r"(?:^|(?<=[\s]))[-\u2013\u2014]?\s*(?:[^\W\d_a-z][^\W_a-z]*[ .'\u2019&#/-]{0,2}){1,4}\d{0,2}\s?:(?=\s|$)", re.UNICODE)
_DESCRIERE = re.compile(r"\(([^()]{1,70})\)")


def rostire(text):
	"""what is said of a line: without the name of who speaks and without the sounds described in brackets"""
	def vorbitor(m):
		x = m.group(0).strip(" -\u2013\u2014:")
		return " " if len(x) > 1 and x == x.upper() and sum(c.isalpha() for c in x) > 1 else m.group(0)
	def descriere(m):
		x = m.group(1)
		return " " if x == x.upper() or m.group(0).strip() == text.strip(" -\u2013") else m.group(0)
	return " ".join(_DESCRIERE.sub(descriere, _VORBITOR.sub(vorbitor, text)).split())


def uneste(replici):
	"""the lines of a store -> [Unitate]: those with a text for the voice; a sentence that goes on is kept whole"""
	rez = []
	for r in replici:
		text = rostire(" ".join(r[3].split())) if r[4] else ""
		if not text:
			continue
		u = rez[-1] if rez else None
		if u is not None and u.cu < 3 and r[0] - u.e <= UNIRE_S and not _CAPAT.search(u.text) and not text.lstrip().startswith(("-", "\u2013")) and \
				len(u.text) + len(text) < UNIRE_LITERE:
			u.text += " " + text
			u.e = max(u.e, r[1])
			u.cu += 1
			continue
		if u is not None and abs(r[0] - u.s) < 0.05:
			u.text += " " + text		# two people at once: one after the other
			u.e = max(u.e, r[1])
			continue
		rez.append(Unitate(r[0], r[1], text))
	for a, b in zip(rez, rez[1:]):
		a.loc = b.s - a.s
	if rez:
		rez[-1].loc = max(rez[-1].e - rez[-1].s, 0.0) + 10.0
	return rez


def scurteaza(pcm, prag=260):
	"""the silence before and after a voice taken off (Microsoft leaves almost a second at the end)"""
	b = array.array("h")
	b.frombytes(pcm[:len(pcm) // 2 * 2])
	pas = 480
	n = len(b) // pas
	i = 0
	while i < n and max(map(abs, b[i * pas:(i + 1) * pas:8]), default=0) < prag:
		i += 1
	j = n
	while j > i and max(map(abs, b[(j - 1) * pas:j * pas:8]), default=0) < prag:
		j -= 1
	if i >= j:
		return b""
	return b[max(0, i * pas - 480):min(len(b), j * pas + 1920)].tobytes()		# 10 ms before, 40 ms after


def cuvintele(text, litere):
	"""how many words of this text go in so many letters"""
	n = len(text.split())
	return max(3, int(n * min(1.0, litere / float(max(1, len(text)))) + 0.5))


def pastreaza(text, scurt):
	"""a shorter wording is used only when every number and every name of the line is still in it"""
	def cifre(t):
		return sorted(re.findall(r"\d+", t))
	if not scurt or cifre(text) != cifre(scurt) or len(scurt) < 0.35 * len(text):
		return False
	mic = scurt.casefold()
	inainte = ""
	for c in text.split():
		curat = c.strip("\"'\u201e\u201c\u201d\u00ab\u00bb()[],.;:?!-\u2026")
		if curat[:1].isupper() and inainte and inainte[-1] not in ".?!:\"\u201e\u201c\u2026-\u2013" and len(curat) > 1:
			# a name may change its ending
			if curat.casefold()[:max(3, len(curat) - 3)] not in mic:
				return False
		inainte = c
	return True


def durataMp3(date):
	"""seconds of an mp3, from its frame headers (0.0 when it is something else)"""
	from Components.HdsVorbire import antetMp3
	i, total = 0, 0.0
	while i + 4 <= len(date):
		a = antetMp3(date, i)
		if not a:
			i += 1
			if i > 4096 and not total:
				return 0.0
			continue
		total += a[3] / float(a[2])
		i += a[0]
	return total


def locuri(texte, cuvinte):
	"""where each text is in a sound, by the times of its words [(word, start, end)]: letters are counted, because a service
	joins and splits words its own way ("40 de grade" is one)"""
	def litere(t):
		return sum(1 for c in t if c.isalnum())
	total = sum(litere(t) for t in texte)
	are = sum(litere(c[0]) for c in cuvinte)
	if not cuvinte or not total or abs(are - total) > 0.04 * total + 2:
		return None
	rez, k, n = [], 0, 0
	tinta = 0
	for i, t in enumerate(texte):
		tinta += litere(t)
		prim = k
		while k < len(cuvinte) and (n + litere(cuvinte[k][0]) / 2.0 <= tinta * are / float(total) or k == prim):
			n += litere(cuvinte[k][0])
			k += 1
		if i == len(texte) - 1:
			k = len(cuvinte)
		if prim >= len(cuvinte):
			return None
		rez.append((cuvinte[prim][1], cuvinte[k - 1][2]))
	return rez


class Servicii(object):
	"""the network and the decoder, on the worker threads (the tests put their own here)"""
	TACERE = {"edge": 0.85, "azure": 0.85}		# silence at the end of the answers

	def __init__(self):
		from Components import HdsDublaj as D, HdsDublajAudio as A
		self.D, self.A = D, A

	def lant(self, motor):
		"""the chosen service, then the others the user can use: the one that answers at once (0.3 s) first, this is for a voice
		that is needed now"""
		lant = self.D.lantVoce(motor, din_timp=True)
		return lant[:1] + sorted(lant[1:], key=lambda m: m != "google_gratuit" and (m != "paul" or lant[1] != "paul"))

	def audio(self, motor, voce, text, regiune, rabdare):
		D, A = self.D, self.A
		if motor == "edge":
			# asked by itself, with patience: the short waits and the helpers of edgeAudio are for a voice needed at once
			return self.grup(motor, voce, [text], rabdare)[0]
		date = A.audio(motor, voce, text, "" if motor in D.FARA_CHEIE else D.cheieRezerva(motor), regiune)
		if D.valori()["motor"] not in ("paul", "piper"):
			D.notaPaul(motor == "paul")		# told once when it reads instead of the internet
		return date

	GRUPEAZA = ("edge",)

	def grup(self, motor, voce, texte, rabdare):
		"""several lines in one request -> (sound, [(start, end) of each line in it])"""
		import asyncio
		import edge_tts
		self.A._limbaInSsml()
		date, cuvinte = bytearray(), []

		async def cere():
			async for p in edge_tts.Communicate("\n".join(texte), voce, boundary="WordBoundary", connect_timeout=6, receive_timeout=20).stream():
				if p["type"] == "audio":
					date.extend(p["data"])
				elif p["type"] == "WordBoundary":
					cuvinte.append((p["text"], p["offset"] / 1e7, (p["offset"] + p["duration"]) / 1e7))

		async def cuRabdare():
			await asyncio.wait_for(cere(), rabdare)
		asyncio.run(cuRabdare())
		self.D.notaPaul(False)
		return bytes(date), locuri(texte, cuvinte)

	def voce(self, motor, d, voce):
		"""(voice, tone) of `motor` for the chosen voice: a man's stays a man's"""
		D = self.D
		ton = d.get("ton", "normal")
		if motor == d["motor"]:
			return voce, ton
		barbat = D.eBarbat(d["motor"], voce, ton)
		alta = D.voceRezerva(motor, voce, barbat=barbat)
		return alta, ("mult" if barbat else D.tonImplicit(motor, alta)) if motor == "google_gratuit" else "normal"

	def pcm(self, motor, date, viteza, volum, ton="normal"):
		"""-> 48 kHz mono PCM at the given speed (1.0 = as it came), louder or softer, in the tone the user chose"""
		return self.A.decodeaza(date, motor, viteza * 100.0, ton, volum, 30, 60, -5)

	def repede(self, pcm, factor):
		"""a voice already decoded, said faster"""
		return self.A.decodeaza(pcm, "pcm", factor * 100.0, "normal", 100, 30, 60, -5)


# The first voices of a film whose page is open (HdsFilmAvans.dePePagina): (engine, voice, words) -> (sound, seconds)
_incalzite = OrderedDict()
INCALZITE_MAX = 24


def incalzeste(replici, de_la, setari, servicii=None, cate=8, fire=4):
	"""on a thread: the voices of the first lines from second `de_la` on, asked for while the page of the film is still on the screen"""
	servicii = servicii or Servicii()
	d, D = setari, getattr(servicii, "D", None)
	cozi = []
	for u in uneste(replici):
		if u.s < de_la - 1.0:
			continue
		voce, text = D.replica(u.text, d) if D is not None else (d["voce"], u.text)
		text = " ".join(text.split())
		if text and (D is None or D.deCitit([text])) and (d["motor"], voce, text) not in _incalzite:
			cozi.append((d["motor"], voce, text))
		if len(cozi) >= cate:
			break
	gasite = []

	def cere():
		while cozi:
			try:
				k = cozi.pop(0)
			except IndexError:
				return
			try:
				date = servicii.audio(k[0], k[1], k[2], d["regiune"], RABDARE_S)
				if date:
					_incalzite[k] = (date, durataMp3(date))
					gasite.append(k)
					while len(_incalzite) > INCALZITE_MAX:
						_incalzite.popitem(last=False)
			except Exception as e:
				_jurnal("ahead of the film, %s: %s" % (k[0], type(e).__name__))
	lucratori = [threading.Thread(target=cere, name="HdsVoceIncalzire", daemon=True) for _i in range(fire)]
	for f in lucratori:
		f.start()
	for f in lucratori:
		f.join()
	return len(gasite)


class Voce(object):
	"""the voices of one film. pas() on the main loop, everything slow on the threads."""

	def __init__(self, depozit, setari, porneste, tacere, ocupat, latenta=None, servicii=None, ceas=time.monotonic, fire=FIRE, scurteaza=None):
		self.depozit = depozit
		self.setari = setari		# HdsDublaj.valori()
		self.porneste = porneste	# (pcm, text) -> True when the voice started now
		self.tacere = tacere		# stop what is heard
		self.ocupat = ocupat		# a voice is heard or waits
		self.latenta = latenta or (lambda: 0.12)	# from the order to the sound
		self.servicii = servicii or Servicii()
		self.ceas = ceas
		self.scurteaza = scurteaza	# (["[letters] text"], context) -> shorter texts or None; None: no language model
		self.litere_s = LITERE_S	# letters a second of the chosen voice, measured
		self.scurtari = 0
		self.cond = threading.Condition()
		self.unitati = []
		self.starturi = []
		self.revizie = None
		self.coada = []			# (urgent, start, unit, engine)
		self.de_grabit = []		# ready voices that have to be faster
		self.de_la = None		# where the film was at the start or after the last jump
		self.sunete = []		# answers that wait to be decoded: (units, engine, sound, [(start, end) of each], seconds)
		self.oprit = False
		self.ultima = None		# (time, place) of the last step
		self.decodare_s = 0.6		# how long a decoding takes here, measured
		self.rezerva_s = 2.0		# and a voice from the reserve, from the order until it is ready
		self.liber_la = 0.0		# place in the film where the voice that is heard ends
		self.masurari = []		# (late by, factor, engine) of the voices started
		self.contor = {"cerute": 0, "rezerva": 0, "spuse": 0, "tarzii": 0, "esec": 0, "grabite": 0, "sarite": 0, "lipsa": 0}
		self.semn = None
		self.decodor = threading.Lock()		# one decoding at a time: a small receiver also plays the film
		for i in range(fire):
			threading.Thread(target=self._fir, args=(False,), name="HdsVoceAvans%d" % i, daemon=True).start()
		threading.Thread(target=self._fir, args=(True,), name="HdsVoceRezerva", daemon=True).start()
		threading.Thread(target=self._firDecodor, name="HdsVoceDecodor", daemon=True).start()
		if scurteaza is not None:
			threading.Thread(target=self._firScurt, name="HdsVoceScurt", daemon=True).start()

	# ------------------------------------------------------------------ main loop
	def opreste(self):
		with self.cond:
			self.oprit = True
			self.coada = []
			self.sunete = []
			self.de_grabit = []
			self.unitati = []
			self.cond.notify_all()
		if self.contor["spuse"]:
			_jurnal("%(spuse)d voices said, %(tarzii)d of them over 0.5 s late, %(grabite)d made faster on the way; left out: %(sarite)d too far behind, %(lipsa)d not ready in time" % self.contor)

	def _reface(self):
		"""the units again after the lines changed; what is already made is kept"""
		if self.revizie == self.depozit.revizie:
			return
		self.revizie = self.depozit.revizie
		vechi = {(round(u.s, 1), u.text): u for u in self.unitati}
		with self.depozit.lacat:
			noi = uneste(self.depozit.replici)
		for i, u in enumerate(noi):
			v = vechi.get((round(u.s, 1), u.text))
			if v is not None:
				v.loc, v.e = u.loc, u.e
				noi[i] = v
		self.starturi = [u.s for u in noi]
		self.unitati = noi

	def salt(self, poz):
		"""the film jumped: nothing of the old place is heard, what is made for the new place is used"""
		self.liber_la = 0.0
		self.de_la = poz
		self.tacere()
		with self.cond:
			for x in self.coada:
				for u in x[3] if isinstance(x[3], list) else [x[3]]:
					u.ramase -= 1
			self.coada = []
			pastrate = [x for x in self.sunete if any(poz - 1.0 <= u.s <= poz + ORIZONT_S for u in x[0])]
			for x in self.sunete:
				if x not in pastrate:
					for u in x[0]:
						u.stare = "noua"
			self.sunete = pastrate
			for u in self.unitati:
				if u.stare in ("ceruta", "esec") and not u.ramase:
					u.stare, u.incercari, u.rezerva = "noua", 0, False
				u.spusa = u.s < poz - 1.0
				if not poz - 1.0 <= u.s <= poz + ORIZONT_S:
					self._uita(u)

	@staticmethod
	def _uita(u):
		u.pcm = b""
		if u.stare == "gata":
			u.stare = "noua"

	def pas(self, poz, merge=True):
		"""the film is at `poz` now -> seconds until the next thing to do (never over 0.1 while it plays)"""
		acum = self.ceas()
		if self.ultima is not None:
			trecut, mers = acum - self.ultima[0], poz - self.ultima[1]
			if mers < -0.4 or mers > trecut + SALT_S:
				self.salt(poz)
		self.ultima = (acum, poz)
		if self.de_la is None:
			self.de_la = poz
		self._reface()
		if not self.unitati:
			return 0.1
		prag = REZERVA_S + min(8.0, self.rezerva_s)
		cerute, octeti, urmatoarea, noi = 0, 0, None, []
		for i in range(bisect.bisect_left(self.starturi, poz - RAMAS_MAX_S - 2.0), len(self.unitati)):
			u = self.unitati[i]
			if u.s < poz - (RAMAS_MAX_S if u.stare == "gata" and u.gata_la <= u.s + TARZIU_S else TARZIU_S) or u.spusa:
				if not u.spusa and merge:
					u.spusa = True
					if u.s >= self.de_la:
						fel = "sarite" if u.stare == "gata" else "lipsa"
						self.contor[fel] += 1
						_jurnal("left out, %.1f s after its line (%s; so far %d and %d, of %d said): %s" % (poz - u.s, "too far behind" if fel == "sarite"
							else "not ready", self.contor["sarite"], self.contor["lipsa"], self.contor["spuse"], u.text[:50]))
				if u.pcm:
					self._uita(u)
				continue
			if u.s > poz + ORIZONT_S or cerute >= PREGATITE or octeti > MAX_PCM:
				break
			cerute += 1
			octeti += len(u.pcm)
			if urmatoarea is None:
				urmatoarea = u
			if u.stare == "noua":
				if self.scurteaza is not None and u.rostit is None and u.s - poz > SCURT_ASTEAPTA_S:
					continue		# not looked at yet, or its shorter words are on their way
				noi.append(u)
			if u.stare == "esec" and u.incercari < INCERCARI and u.s - poz > DIN_NOU_S and not u.rezerva:
				u.stare = "noua"
				noi.append(u)
			elif u.stare in ("ceruta", "esec") and not u.rezerva and (u.stare == "esec" or u.s - poz < prag and acum - u.ceruta > 0.4):
				# one decoding for all those that need it: on a small receiver starting the decoder is what takes long
				self._cereRezerva([u] + [x for x in self.unitati[i + 1:i + 6] if x.s < poz + prag + REZERVA_LOT_S and
					x.stare in ("noua", "ceruta", "esec") and not x.rezerva and not x.spusa])
		if noi and (len(noi) >= GRUP or noi[0].s - poz < ADUNA_S or self.setari["motor"] not in getattr(self.servicii, "GRUPEAZA", ())):
			for u in noi:
				self._cere(u)
		if urmatoarea is None or not merge:
			return 0.1
		u = urmatoarea
		ramas = u.s - self.latenta() - poz
		if ramas > 0.1:
			return 0.1
		if ramas > 0.012:
			return ramas
		if self.ocupat():
			return 0.03
		if u.stare != "gata":
			if u.stare == "esec" and u.rezerva and not u.ramase:
				u.spusa = True			# no service could read it
				self.contor["esec"] += 1
			return 0.05
		u.spusa = True
		if self.porneste(u.pcm, u.text):
			intarziere = poz + self.latenta() - u.s
			self.contor["spuse"] += 1
			if intarziere > 0.5:
				self.contor["tarzii"] += 1
			self.masurari.append((round(intarziere, 2), round(u.factor, 2), u.motor))
			del self.masurari[:-60]
			self.liber_la = poz + self.latenta() + u.durata
			self._grabeste(u)
			_jurnal("%+.2f s from its line, %.1f s x%.2f with %s, %.1f s of room: %s" % (intarziere, u.durata, u.factor, u.motor, u.loc, u.text[:60]))
		u.pcm = b""
		return 0.05

	def _grabeste(self, u):
		"""the voices after this one, already made, that would start late: made faster while it is heard"""
		try:
			i = self.unitati.index(u) + 1
		except ValueError:
			return
		liber, alese = self.liber_la, []
		for v in self.unitati[i:i + GRABA_CATE]:
			if v.stare != "gata" or v.spusa or not v.pcm:
				break
			start = max(v.s, liber)
			durata = v.durata
			if start - v.s > GRABA_S and not v.grabita and v.factor < FACTOR_MAX - 0.03 and start - self.ultima[1] > 0.8 * self.decodare_s:
				v.grabita = True
				alese.append(v)
				durata *= v.factor / FACTOR_MAX
			liber = start + durata
		if alese:
			with self.cond:
				self.de_grabit += alese
				self.cond.notify_all()

	def _maiRepede(self, unitati):
		"""decoder thread: several ready voices in one run, cut again after it"""
		tacere = bytes(int(0.12 * 48000) * 2)
		for factor in sorted(set(round(FACTOR_MAX / u.factor, 2) for u in unitati)):
			ale = [u for u in unitati if round(FACTOR_MAX / u.factor, 2) == factor and u.stare == "gata" and not u.spusa and u.pcm]
			if not ale:
				continue
			pcm = [u.pcm for u in ale]
			nou = self.servicii.repede(tacere.join(pcm), factor)
			a = 0
			for u, vechi in zip(ale, pcm):
				b = a + len(vechi)
				bucata = nou[int(a / factor) // 2 * 2:int(b / factor + len(tacere) / 2.0 / factor) // 2 * 2]
				a = b + len(tacere)
				with self.cond:
					if bucata and u.stare == "gata" and not u.spusa and u.pcm is vechi:
						u.pcm, u.durata, u.factor = bucata, len(bucata) / OCTETI_S, u.factor * factor
						self.contor["grabite"] += 1

	# ------------------------------------------------------------------ fewer words
	def _planScurt(self, unitati):
		"""goes through the lines as they will be heard, one after another at a slightly quicker pace: where the voice would fall behind
		the picture, the lines that are to blame get the number of letters that brings it back"""
		pas = self.litere_s * self.setari["viteza"] / 100.0 * 1.15
		liber, grup = 0.0, []
		for k, u in enumerate(unitati):
			if u.s >= liber - 0.05:
				grup = []			# the voice is on time again: what was before is no longer to blame
			start = max(u.s, liber)
			grup.append(u)
			litere = len(u.rostit or u.text)
			liber = start + 0.15 + litere / pas
			urm = u.s + u.loc
			if liber - urm > SCURT_DECALAJ_S:
				lungi = [x for x in grup if x.rostit is None and x.stare == "noua" and len(x.text) > 18]
				if lungi:
					# the room of the whole group, shared by length
					loc = max(1.0, (urm - grup[0].s) * pas - 2.0 * len(grup)) - sum(len(x.rostit or x.text) for x in grup if x not in lungi)
					parte = max(SCURT_MINIM, min(1.0, loc / float(sum(len(x.text) for x in lungi))))
					if parte < 0.93:
						for x in lungi:
							x.loc_litere = int(parte * len(x.text))
						liber = max(grup[0].s, urm)
						grup = []

	def _firScurt(self):
		esecuri = 0
		while not self.oprit:
			poz = self.ultima[1] if self.ultima else None
			lot = []
			if poz is not None:
				unitati = self.unitati
				de_la = bisect.bisect_left(self.starturi, poz + 4.0)
				self._planScurt(unitati[max(0, de_la - 3):bisect.bisect_left(self.starturi, poz + SCURT_ORIZONT_S + 15.0)])
				for i in range(de_la, len(unitati)):
					u = unitati[i]
					if u.s > poz + SCURT_ORIZONT_S or len(lot) >= SCURT_LOT:
						break
					if u.rostit is None and u.stare == "noua":
						if u.loc_litere:
							lot.append(u)
						elif u.s < poz + SCURT_ORIZONT_S - 15.0:		# the lines after it are known too
							u.rostit = False
			if not lot or (len(lot) < SCURT_LOT // 2 and lot[0].s - poz > 60.0):
				time.sleep(0.5)
				continue
			try:
				i = self.unitati.index(lot[0])
				context = [x.text for x in self.unitati[max(0, i - 2):i]]
			except ValueError:
				context = []
			rez = self.scurteaza(["[%d] %s" % (cuvintele(u.text, u.loc_litere), u.text) for u in lot], context)
			self.scurtari += 1
			for k, u in enumerate(lot):
				t = " ".join(re.sub(r"^\s*\[\d+\]\s*", "", (rez[k] or "")).split()) if rez else ""
				u.rostit = t if len(t) < len(u.text) and pastreaza(u.text, t) else False
				u.loc_litere = 0
			_jurnal("%d of %d lines in fewer words for the voice" % (sum(1 for u in lot if u.rostit), len(lot)))
			esecuri = 0 if rez else esecuri + 1
			if esecuri:
				time.sleep(min(60.0, 5.0 * esecuri))

	# ------------------------------------------------------------------ asking
	def _pune(self, u, motor, urgent):
		u.ramase += 1
		with self.cond:
			self.coada.append((not urgent, u.s, id(u), u, motor))
			self.coada.sort(key=lambda x: x[:3])
			self.cond.notify_all()

	def _cere(self, u):
		u.stare, u.ceruta = "ceruta", self.ceas()
		self.contor["cerute"] += 1
		self._pune(u, self.setari["motor"], False)

	def _cereRezerva(self, unitati):
		for u in unitati:
			u.rezerva = True
			if u.stare == "noua":
				u.stare = "ceruta"
		try:
			alte = [m for m in self.servicii.lant(self.setari["motor"]) if m != self.setari["motor"]]
		except Exception:
			alte = []
		if not alte:
			return
		self.contor["rezerva"] += len(unitati)
		with self.cond:
			for u in unitati:
				u.ramase += 1
			self.coada.append((False, unitati[0].s, id(unitati[0]), unitati, alte))
			self.coada.sort(key=lambda x: x[:3])
			self.cond.notify_all()

	# ------------------------------------------------------------------ worker threads: the network
	def _fir(self, numai_rezerva):
		while True:
			with self.cond:
				k = None
				while not self.oprit and k is None:
					k = next((i for i, x in enumerate(self.coada) if (not x[0]) == numai_rezerva), None)
					if k is None:
						self.cond.wait(30)
				if self.oprit:
					return
				unitati, motor = self._iaGrup(k)
			try:
				de_facut = [u for u in unitati if u.stare not in ("sunet", "gata") and not u.spusa]
				if numai_rezerva:
					self._cereRezervele(de_facut, motor)
					continue
				de_facut = [u for u in de_facut if not self._dinIncalzite(u, motor)]
				if de_facut and not (len(de_facut) > 1 and self._cereGrup(de_facut, motor)):
					for u in de_facut:
						if u.stare not in ("sunet", "gata") and not u.spusa and not self.oprit:
							self._cereUna(u, motor)
			except Exception as e:
				_jurnal("%s: %s" % (type(e).__name__, str(e)[:120]))
			finally:
				for u in unitati:
					u.ramase -= 1
					if u.stare == "ceruta" and not u.ramase:
						u.stare = "esec"

	def _dinIncalzite(self, u, motor):
		"""the voice of this line was already asked for, from the page of the film"""
		if not _incalzite:
			return False
		voce, text = self._text(u)
		x = _incalzite.pop((motor, voce, text), None)
		if x is None:
			return False
		date, total = x
		u.ghicita = max(0.3, total - self.servicii.TACERE.get(motor, 0.1) if total else len(text) / LITERE_S) / (self.setari["viteza"] / 100.0)
		u.litere = len(text)
		self._deDecodat([u], motor, date, [(0.0, total or 60.0)], total)
		return True

	def _iaGrup(self, k):
		"""with the lock held: the request at place k and, when there is time, the ones for the next lines with it"""
		_urg, s, _id, u, motor = self.coada.pop(k)
		if isinstance(u, list):
			return u, motor
		rez = [u]
		poz = self.ultima[1] if self.ultima else s
		if not isinstance(motor, str) or motor not in getattr(self.servicii, "GRUPEAZA", ()):
			return rez, motor
		litere = len(u.text)
		maxim = min(GRUP_LITERE, (s - poz - GRUP_AVANS_S) * LITERE_S)
		while k < len(self.coada) and len(rez) < GRUP:
			x = self.coada[k]
			if x[4] != motor or isinstance(x[3], list) or litere + len(x[3].text) > maxim:
				break
			litere += len(x[3].text)
			rez.append(self.coada.pop(k)[3])
		return rez, motor

	def _text(self, u):
		"""(voice, words) for one line; no words: nothing in it can be said"""
		D, d = getattr(self.servicii, "D", None), self.setari
		text = u.rostit or u.text
		if D is None:
			return d["voce"], text
		voce, text = D.replica(text, d)
		return voce, " ".join(text.split()) if text and D.deCitit([text]) else ""

	def _cereGrup(self, unitati, motor):
		"""several lines from one answer -> False when they have to be asked for one by one"""
		perechi = [self._text(u) for u in unitati]
		if len(set(v for v, _t in perechi)) > 1 or not all(x for _v, x in perechi):
			return False
		texte = [x for _v, x in perechi]
		t = self.ceas()
		try:
			date, loc = self.servicii.grup(motor, perechi[0][0], texte, RABDARE_S + sum(map(len, texte)) / LITERE_S)
		except Exception as e:
			_jurnal("%s, %d lines at once: %s" % (motor, len(texte), type(e).__name__))
			poz = self.ultima[1] if self.ultima else 0.0
			if unitati[0].s - poz > DIN_NOU_S:
				for u in unitati:
					u.incercari += 1
				return True		# asked again together, by the next step
			return False
		if not date or not loc or self.oprit:
			return False
		baza = self.setari["viteza"] / 100.0
		for u, x, (a, b) in zip(unitati, texte, loc):
			u.ghicita = max(0.3, b - a) / baza
			u.litere = len(x)
		self._pasulVocii(sum(map(len, texte)), sum(u.ghicita for u in unitati))
		_jurnal("%d lines with %s in %.1f s, %.0f s ahead" % (len(unitati), motor, self.ceas() - t, unitati[0].s - (self.ultima[1] if self.ultima else 0)))
		self._deDecodat(unitati, motor, date, loc, loc[-1][1] + 1.2)
		return True

	def _cereRezervele(self, unitati, motoare):
		"""the lines that cannot wait for the chosen voice, from the first other service that answers, decoded together"""
		d, t = self.setari, self.ceas()
		for motor in motoare:
			sunete = []
			for u in unitati:
				voce, text = self._text(u)
				if u.stare in ("sunet", "gata") or u.spusa or self.oprit:
					continue
				if not text:
					u.motor, u.stare, u.spusa = "-", "gata", True
					continue
				try:
					date = self.servicii.audio(motor, self.servicii.voce(motor, d, voce)[0], text, d["regiune"], 6.0)
					total = durataMp3(date)
					u.ghicita = max(0.3, total - self.servicii.TACERE.get(motor, 0.1) if total else len(text) / LITERE_S) / (d["viteza"] / 100.0)
					u.litere = len(text)
					sunete.append(([u], motor, date, [(0.0, total or 60.0)], total))
				except Exception as e:
					_jurnal("reserve %s: %s %s" % (motor, type(e).__name__, str(e)[:60]))
					break
				if not total or self.ceas() - t > 4.0:
					break		# the first ones are waited for; the rest in another go
			if sunete and not sunete[0][4]:
				sunete = sunete[:1]		# not an mp3: each by itself
			if sunete:
				self._decodeaza(sunete)
				self.rezerva_s = 0.5 * self.rezerva_s + 0.5 * (self.ceas() - t)
				for x in unitati:
					if x.stare not in ("sunet", "gata"):
						x.rezerva = False		# asked again when its turn comes, if the chosen voice is still not here
				return

	def _cereUna(self, u, motor):
		d = self.setari
		voce, text = self._text(u)
		if not text:
			u.motor, u.stare, u.spusa = "-", "gata", True		# only signs, nothing to say
			return
		t = self.ceas()
		try:
			date = self.servicii.audio(motor, voce, text, d["regiune"], RABDARE_S)
			if not date:
				raise ValueError("audio")
		except Exception as e:
			u.incercari += 1
			semn = (motor, type(e).__name__, str(e)[:60])
			if semn != self.semn:
				self.semn = semn
				_jurnal("%s did not answer: %s %s" % semn)
			return
		if self.oprit or u.stare in ("sunet", "gata") or u.spusa:
			return
		total = durataMp3(date)
		lung = max(0.3, total - self.servicii.TACERE.get(motor, 0.1) if total else len(text) / LITERE_S) / (d["viteza"] / 100.0)
		u.ghicita, u.litere = lung, len(text)
		self._pasulVocii(len(text), lung)
		if self.ceas() - t > 12.0:
			_jurnal("%s answered in %.1f s, %.1f s ahead of its line" % (motor, self.ceas() - t, u.s - (self.ultima[1] if self.ultima else u.s)))
		self._deDecodat([u], motor, date, [(0.0, total or 60.0)], total)

	# ------------------------------------------------------------------ worker thread: the decoding
	def _deDecodat(self, unitati, motor, date, loc, total):
		"""the answer of a service, kept as it came (small) until its lines are near"""
		with self.cond:
			for u in unitati:
				if u.stare not in ("sunet", "gata"):
					u.stare = "sunet"
			self.sunete.append((unitati, motor, date, loc, total))
			self.sunete.sort(key=lambda x: x[0][0].s)
			self.cond.notify_all()

	def _firDecodor(self):
		while True:
			with self.cond:
				luate, grabite = [], []
				while not self.oprit and not luate and not grabite:
					if self.de_grabit:
						grabite, self.de_grabit = self.de_grabit, []
						break
					poz = self.ultima[1] if self.ultima else 0.0
					if self.sunete and self.sunete[0][0][0].s - poz < max(DECODARE_AVANS_S, 6.0 * self.decodare_s):
						luate.append(self.sunete.pop(0))
						# the next ones of the same service go through the same decoding: starting the decoder is what costs
						while self.sunete and luate[0][4] and self.sunete[0][4] and self.sunete[0][1] == luate[0][1] and \
								sum(len(x[0]) for x in luate) + len(self.sunete[0][0]) <= GRUP and self.sunete[0][0][0].s - poz < 2.0 * DECODARE_AVANS_S:
							luate.append(self.sunete.pop(0))
					else:
						self.cond.wait(0.5 if self.sunete else 30)
				if self.oprit:
					return
			try:
				if grabite:
					with self.decodor:
						self._maiRepede(grabite)
					continue
				self._decodeaza(luate)
			except Exception as e:
				_jurnal("decoding: %s: %s" % (type(e).__name__, str(e)[:120]))
			finally:
				for x in luate:
					for u in x[0]:
						if u.stare == "sunet":
							u.stare = "esec"

	def _decodeaza(self, sunete):
		"""answers of one service in one decoding (a second one only for the lines that must be said faster), cut into lines"""
		d = self.setari
		motor = sunete[0][1]
		unitati, loc, date, de_la = [], [], b"", 0.0
		for us, _m, x, l, total in sunete:
			unitati += us
			loc += [(de_la + a, de_la + b) for a, b in l]
			if len(sunete) > 1:
				total = durataMp3(x) or total
			de_la += total
			date += x
		poz = self.ultima[1] if self.ultima else 0.0
		utile = [i for i, u in enumerate(unitati) if u.stare != "gata" and not u.spusa and u.s > poz - TARZIU_S]
		if not utile:
			return
		_voce, ton = self.servicii.voce(motor, d, d["voce"])
		baza = d["viteza"] / 100.0
		factori = [self._factor(u, u.ghicita, u.litere) if i in utile else 1.0 for i, u in enumerate(unitati)]
		repede = max(factori)
		if repede < 1.02 or min(factori[i] for i in utile) >= 1.02:
			de_facut = [repede if repede >= 1.02 else 1.0]
		else:
			de_facut = [1.0, repede]
		with self.decodor:
			t = self.ceas()
			gata = []
			for f in de_facut:
				pcm = self.servicii.pcm(motor, date, baza * f, d.get("volum_voce", 100), ton)
				for i in utile:
					u = unitati[i]
					if (repede if factori[i] >= 1.02 and repede >= 1.02 else 1.0) != f:
						continue
					v = baza * f
					a = 0.0 if not i else (loc[i - 1][1] + loc[i][0]) / 2.0
					b = (loc[i][1] + loc[i + 1][0]) / 2.0 if i + 1 < len(loc) else 1e4
					bucata = scurteaza(pcm[int(a / v * 48000) * 2:int(b / v * 48000) * 2])
					with self.cond:
						if bucata and u.stare != "gata" and not u.spusa and not self.oprit:
							u.pcm, u.durata, u.factor, u.motor, u.stare = bucata, len(bucata) / OCTETI_S, f, motor, "gata"
							u.gata_la = self.ultima[1] if self.ultima else 0.0
							gata.append(u)
			self.decodare_s = 0.6 * self.decodare_s + 0.4 * (self.ceas() - t)
		if self.ceas() - t > 3.0:
			_jurnal("%d lines decoded in %.1f s, %.0f s ahead" % (len(gata), self.ceas() - t, unitati[utile[0]].s - (self.ultima[1] if self.ultima else 0)))

	def _pasulVocii(self, litere, secunde):
		if litere > 25 and secunde > 1.0:
			self.litere_s = 0.8 * self.litere_s + 0.2 * min(20.0, max(9.0, litere / secunde / (self.setari["viteza"] / 100.0)))

	def _factor(self, u, lung, litere=0):
		"""how much faster, so that it ends before the next line; what the lines before it still have to say counts too"""
		maxim = FACTOR_MAX * min(1.2, max(1.0, PACE * lung / litere)) if litere > 30 else FACTOR_MAX
		start = self.liber_la if self.liber_la - u.s < 20 else 0.0
		unitati = self.unitati
		try:
			i = unitati.index(u)
		except ValueError:
			return min(maxim, max(1.0, lung / max(0.4, u.loc)))
		for v in unitati[max(0, i - 6):i]:
			if not v.spusa:
				start = max(start, v.s) + (v.durata if v.stare == "gata" else (v.ghicita or len(v.text) / LITERE_S) / FACTOR_MAX)
		if lung <= u.s + u.loc - max(start, u.s) - 0.05:
			return 1.0		# it ends before the next one: said faster, it would help nobody
		factor, nevoie = 1.0, 0.0
		for v in unitati[i:i + PRIVESTE]:
			nevoie += lung if v is u else v.durata if v.stare == "gata" else v.ghicita or len(v.text) / LITERE_S / (self.setari["viteza"] / 100.0)
			factor = max(factor, nevoie / max(0.4, v.s + v.loc - max(start, u.s) - 0.05))
			if v.loc > 2 * nevoie:
				break		# a pause long enough to catch up
		return min(maxim, factor)

	def stare(self):
		m = sorted(abs(x[0]) for x in self.masurari)
		return dict(self.contor, gata=sum(1 for u in self.unitati if u.stare == "gata" and not u.spusa and u.pcm),
			mediana=m[len(m) // 2] if m else None, maxim=m[-1] if m else None)
