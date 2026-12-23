# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""AVA2112A: the subtitles and the voice of a film, prepared ahead of the picture.

Every player that gives the subtitle widget a whole list of lines (HdsSubtitrariFilm for files and home servers, the YouTube
player for captions) also gives it here. While that subtitle is the one on the screen:
- its lines are translated minutes ahead, when the user has the translation on (HdsTraducereAvans);
- with the dubbing on, their voices are made ahead and start at the moment of each line (HdsVoceAvans), so any voice service, also
  a slow one, is heard in time; the pages of the widget are then not read a second time (HdsDublaj.avans).
The place in the film is counted exactly as the subtitle widget counts it (the position of the player minus the subtitle delay,
which already holds the correction of HdsTimpFilm), so the text, the voice and the picture stay together."""
import sys
import time

PAS_MS = 100
PAS_RAR_MS = 1000
INTERIOR = (1, 2, 3, 4, 7)	# kinds of text subtitles inside a film (subtype_t: text, SSA, ASS, SRT, WebVTT)
MAX_LINII = 9000		# lines kept for the lists of one film; over them only the shown one
SUNET_S = 0.06			# from the first samples given to the sound device until they are heard

_film = [None]
_esuata = [None]		# (reference, service, number) of a subtitle whose lines could not be brought
_ceas = [None]
_legat = [False]


def _jurnal(text):
	print("[HdsFilmAvans] %s" % text)


def _modul(nume):
	return sys.modules.get("Components." + nume)


def dublajul():
	D = _modul("HdsDublaj")
	try:
		return D if D is not None and D.activ() else None
	except Exception:
		return None


def latenta():
	"""seconds from the order to the sound: what starting the sound program took for the last voices, and the device"""
	D = _modul("HdsDublaj")
	m = getattr(D, "_instanta", None)
	t = sorted(x[0] for x in list(getattr(m, "masurari", ()))[-7:] if x[3] == "gata" and 0 <= x[0] < 1.5)
	return min(0.9, (t[len(t) // 2] if t else 0.1) + SUNET_S)


def scurtator(lant, limba):
	"""the function that says a line in fewer words, with the first language model of a translation chain; None when there is none"""
	T = _modul("HdsTraducereSubtitrari")
	if T is None:
		return None
	lant = [c for c in lant if c["serviciu"] in T.MODELE_DE_LIMBAJ and not T.ceLipseste(c)]
	if not lant:
		return None
	from Components.HdsTraducereAvans import Serviciu
	limba = limba or lant[0]["tinta"]
	serviciu = Serviciu(lant, limba, limba)
	return lambda texte, context: serviciu.cere(texte, context, "voce", 20.0)


class Film(object):
	def __init__(self, owner, ref, ptr):
		self.owner, self.ref, self.ptr = owner, ref, ptr
		self.liste = {}			# number of the subtitle -> (language, lines, automatic captions)
		self.index = None		# the one on the screen
		self.depozit = self.voce = self.traducere = None
		self.versiune_voce = None
		self.semn_traducere = False		# not decided yet
		self.randurile = {}
		self.citire_scurta = False
		self.poz = None
		self.interior = None		# reader of the lines of a subtitle inside the film (HdsSunetAvans.Text)
		self.interior_luate = 0
		self.hotarat_la = 0.0		# the settings are looked at once a second, not at every step

	# ------------------------------------------------------------------ the subtitle on the screen
	def indexPornit(self):
		o = self.owner
		s = getattr(o, "selected_subtitle", None)
		try:
			if s and getattr(o, "subtitles_enabled", True) and int(s[0]) == 2:
				if int(s[1]) >= 100:
					return int(s[1]) - 100
				if int(s[1]) < 50 and int(s[2]) in INTERIOR:
					return ("interior", int(s[1]), str(s[4]) if len(s) > 4 else "")
		except (TypeError, ValueError, IndexError):
			pass
		return None

	def schimba(self, index):
		self.opresteLucrul()
		self.index = index
		self.depozit = None
		self.randurile = {}
		if isinstance(index, tuple):
			self._interiorNou(index)
			return
		if index is None or index not in self.liste:
			return
		from Components.HdsRepliciAvans import Depozit
		from Components.HdsTraducereAvans import randuri
		limba, lista, automate = self.liste[index]
		d = Depozit("")
		replici = []
		for x in lista:
			rs = randuri(x[2])
			if rs:
				s = x[0] / 1000.0
				self.randurile[round(s, 2)] = rs
				replici.append([s, x[1] / 1000.0, " ".join(rs), "", 1])
		if not replici:
			return
		d.replici = replici
		d.starturi = [r[0] for r in replici]
		d.revizie = 1
		self.depozit = d
		_jurnal("subtitle %d (%s): %d lines known ahead" % (index, limba or "?", len(replici)))

	def _interiorNou(self, index, de_la=None):
		"""the lines of a subtitle inside the film are not given by the player before their time: they are read from the file"""
		from Components import HdsSunetAvans as S
		if self.interior is not None:
			self.interior.inchide()
			self.interior = None
		sursa = S.sursaFilm(self.ref.split(":", 10)[10].rsplit(":", 1)[0] if self.ref.count(":") >= 10 else "")
		if sursa is None:
			return
		self.interior = S.Text(sursa, index[1], max(0.0, (self.poz or 0.0) - 8.0) if de_la is None else de_la)
		self.interior_luate = 0
		if self.depozit is None:
			from Components.HdsRepliciAvans import Depozit
			self.liste[index] = (index[2], (), False)
			self.depozit = Depozit("")
			_jurnal("subtitle %d inside the film (%s): read ahead of the picture" % (index[1], index[2] or "?"))

	def _dinInterior(self, poz):
		"""the lines read since the last time; after a jump over what is known, reading starts again there"""
		t, d = self.interior, self.depozit
		t.pozitie = poz
		noi = t.linii[self.interior_luate:]
		if noi:
			from Components.HdsTraducereAvans import randuri
			self.interior_luate += len(noi)
			stiute = set(round(r[0], 2) for r in d.replici)
			replici = []
			for a, b, text in noi:
				rs = randuri(text)
				if rs and round(a, 2) not in stiute:
					self.randurile[round(a, 2)] = rs
					o = " ".join(rs)
					replici.append([a, b, o, "" if self.semn_traducere else o, 1])
			with d.lacat:
				d.replici = sorted(d.replici + replici, key=lambda r: r[0])
				d.starturi = [r[0] for r in d.replici]
				d.revizie += 1
		inainte = t.pana if not t.gata else 1e9
		if poz < t.de_la - 2.0 or (poz > inainte + 30.0 and poz - inainte > 2.0 * (time.monotonic() - self.interior_la)):
			self.interior_la = time.monotonic()
			self._interiorNou(self.index, max(0.0, poz - 5.0))

	def opresteLucrul(self):
		if self.interior is not None:
			self.interior.inchide()
			self.interior = None
		if self.voce is not None:
			self.voce.opreste()
			self.voce = None
		self.versiune_voce = None
		if self.traducere is not None:
			self.traducere.opreste()
			self.traducere = None
		self.semn_traducere = False		# not decided yet
		self._citire(False)

	def _citire(self, scurta):
		"""translated ahead: a page stays as long as its line, the next one is never held back by the reading time"""
		if scurta == self.citire_scurta:
			return
		self.citire_scurta = scurta
		try:
			from enigma import eSubtitleWidget
			from Components import HdsTraducereSubtitrari as T
			eSubtitleWidget.setReadingTime(*((0, 0, 400, 400) if scurta else T.timpCitire()))
		except Exception as e:
			_jurnal("reading time: %s" % type(e).__name__)

	# ------------------------------------------------------------------ translation
	def _cumSeTraduce(self):
		"""(chain, spoken language, target) when the translation of this subtitle is wanted and can be done, else None"""
		T = _modul("HdsTraducereSubtitrari")
		if T is None:
			return None
		TV = _modul("HdsVorbireTV")
		v = TV.nativa() if TV is not None else None
		if v is not None:
			lant, tinta = v.cfg_nativa["traducere"], v.cfg_nativa["tinta"]
		else:
			s = T.initConfig()
			if not s.pornit.value:
				return None
			lant = T.lantul()
			tinta = lant[0]["tinta"]
		t = T.instanta()
		if t.motivFaraTraducere(tinta):
			return None
		lant = [c for c in lant if not T.ceLipseste(c)]
		return (lant, t.sursa, tinta) if lant else None

	def traduce(self):
		cum = self._cumSeTraduce()
		semn = (cum[1], cum[2], tuple(c["serviciu"] for c in cum[0])) if cum else None
		if semn == self.semn_traducere:
			return
		if self.traducere is not None:
			self.traducere.opreste()
			self.traducere = None
		self.semn_traducere = semn
		d = self.depozit
		with d.lacat:
			for r in d.replici:
				# without a translation the voice reads the line as it is
				r[3] = "" if cum else r[2]
			d.revizie += 1
		self._citire(bool(cum))
		if not cum:
			return
		from Components import HdsTraducereAvans as TA, HdsTraducereSubtitrari as T
		lant, sursa, tinta = cum
		t = T.instanta()
		t.avans = {"tinta": tinta, "pagini": {}, "randuri": {}}
		pagini = t.avans

		def gata(noi):
			# on the worker thread: plain dictionary writes
			for rs, traduse in noi.items():
				pagini["pagini"][rs] = traduse
				if len(rs) > 1:
					# a subtitle inside the film comes to the widget as one text with its rows in it
					pagini["pagini"][(" ".join(rs),)] = ["\n".join(x for x in traduse if x)]
				for a, b in zip(rs, traduse):
					if b:
						pagini["randuri"][a] = b
		automate = self.liste[self.index][2]
		limba, lista = self.liste[self.index][:2]
		cale = self._cheia(lista, tinta) if lista else "%s|%s|%s" % (self.ref, self.index, tinta)
		self.traducere = TA.Traducere(d, self.randurile, TA.Serviciu(lant, sursa, tinta).cere, gata, fel="live" if automate else "film")
		self.traducere.pozitie = self.poz or 0.0
		pregatit = self.traducere.depozit_pregatit

		def dinPastrate():
			self._citestePastrate(d, cale)
			pregatit()
		self.traducere.depozit_pregatit = dinPastrate
		self.traducere.porneste()

	@staticmethod
	def _cheia(lista, tinta):
		"""the same subtitle again, whatever the film is called: the text of its first lines, their number and the target"""
		import hashlib
		h = hashlib.sha1()
		for x in lista[:200]:
			h.update(("%d %s\n" % (x[0], x[2])).encode("utf-8", "replace"))
		return "sub|%s|%d|%s" % (h.hexdigest()[:24], len(lista), tinta)

	@staticmethod
	def _citestePastrate(d, cheie):
		"""on the worker thread: the translations of another watching, from the disk"""
		from Components import HdsRepliciAvans as R
		vechi = R.deschide(cheie)
		d.cheie, d.cale = vechi.cheie, vechi.cale
		stiute = {(round(r[0], 2), r[2]): r[3] for r in vechi.replici if r[3]}
		if not stiute:
			return
		with d.lacat:
			for r in d.replici:
				t = stiute.get((round(r[0], 2), r[2]))
				if t:
					r[3] = t
			d.revizie += 1
		_jurnal("%d lines were already translated" % len(stiute))

	# ------------------------------------------------------------------ voice
	def vocile(self, D):
		if D is None:
			if self.voce is not None:
				self.voce.opreste()
				self.voce = None
			self.versiune_voce = None
			return
		if self.voce is not None and self.versiune_voce == D._versiune:
			return
		if self.voce is not None:
			self.voce.opreste()
		from Components.HdsVoceAvans import Voce
		D.avans[0] = activ
		self.versiune_voce = D._versiune
		self.voce = Voce(self.depozit, D.valoriVoce(True), D.redaGata, lambda: D.opreste("film"), D.ocupat, latenta, scurteaza=self._scurteaza())

	def _scurteaza(self):
		"""a language model of the translation, when the user has one: the lines too long for their time are said in fewer words"""
		T = _modul("HdsTraducereSubtitrari")
		if T is None:
			return None
		return scurtator(T.lantul(), self.semn_traducere[1] if self.semn_traducere else self._limba())

	def _limba(self):
		try:
			from Components import HdsTraducereSubtitrari as T
			return T.cod2(self.liste[self.index][0])
		except Exception:
			return ""

	# ------------------------------------------------------------------ step
	def pozitie(self, service):
		"""seconds, as the subtitle widget counts them; None when the player does not say"""
		try:
			eroare, p = service.seek().getPlayPosition()
			if eroare or not isinstance(p, int) or p < 0:
				return None
			return p / 90000.0 - (service.subtitle().getSubtitleDelay() / 1000.0)
		except Exception:
			return None

	def pas(self, service):
		"""-> milliseconds until the next step"""
		index = self.indexPornit()
		if index != self.index or (self.depozit is None and index in self.liste and not isinstance(index, tuple)):
			if isinstance(index, tuple):
				self.poz = self.pozitie(service)
				self.interior_la = time.monotonic()
			self.schimba(index)
		if self.depozit is None:
			return PAS_RAR_MS
		acum = time.monotonic()
		if self.semn_traducere is False or acum - self.hotarat_la >= 1.0:
			self.hotarat_la = acum
			self.traduce()
			self.vocile(dublajul())
		if self.voce is None and self.traducere is None:
			return PAS_RAR_MS
		poz = self.pozitie(service)
		if poz is None:
			return PAS_MS
		if self.interior is not None:
			self._dinInterior(poz)
		if self.traducere is not None:
			if self.poz is not None and abs(poz - self.poz) > 5.0:
				self.traducere.salt()
			self.traducere.pozitie = poz
		self.poz = poz
		if self.voce is None:
			return PAS_RAR_MS
		stare = getattr(self.owner, "seekstate", None)
		merge = not (isinstance(stare, tuple) and stare[:3] != (0, 0, 0)) and not getattr(self.owner, "pe_pauza", False)
		if merge:
			from Components.HdsStandbyTv import tvStins
			merge = not tvStins()
		return max(10, int(self.voce.pas(poz, merge) * 1000))


# ---------------------------------------------------------------------- what the players call

def _nav():
	import NavigationInstance
	return NavigationInstance.instance


def _acum():
	nav = _nav()
	service, ref = nav.getCurrentService(), nav.getCurrentlyPlayingServiceReference()
	return service, (ref.toString() if ref is not None else ""), (service.getPtrString() if service is not None else "")


def replici(index, lista, limba, automate=False):
	"""the subtitle number `index` of the film that plays got its lines: [(start ms, end ms, text, top)]. On the main loop."""
	try:
		service, ref, ptr = _acum()
		if service is None or not lista:
			return
		from Components import HdsPisteLimbi as P
		owner = P.infobarActiv()
		if owner is None:
			return
		f = _film[0]
		if f is None or f.ref != ref or f.ptr != ptr:
			inchide()
			f = _film[0] = Film(owner, ref, ptr)
			_leaga()
		if index != f.indexPornit() and sum(len(x[1]) for x in f.liste.values()) + len(lista) > MAX_LINII:
			return		# read again when it is chosen (lipseste)
		f.liste[index] = (limba, lista, automate)
		if f.index == index:
			f.index = None		# the same subtitle with other lines (another encoding, another speed)
		_porneste(50)
	except Exception as e:
		_jurnal("lines: %s: %s" % (type(e).__name__, e))


def faraReplici(index):
	"""the player could not get the lines of this subtitle (it will try again): the speech does not wait for it"""
	try:
		_service, ref, ptr = _acum()
		_esuata[0] = (ref, ptr, index)
	except Exception as e:
		_jurnal("no lines: %s" % type(e).__name__)


def esuata(pista):
	"""the subtitle on the screen is one without lines"""
	if _esuata[0] is None or cunoscute():
		return False
	try:
		return bool(pista) and int(pista[0]) == 2 and _esuata[0] == tuple(_acum()[1:]) + (int(pista[1]) - 100,)
	except (TypeError, ValueError, IndexError):
		return False


def interior():
	"""the film that plays now may have a subtitle inside it whose lines are read ahead: called when the subtitle or the settings change"""
	try:
		service, ref, ptr = _acum()
		if service is None or not ref.startswith("4097:") or dublajul() is None and not _traducerePornita():
			return
		f = _film[0]
		if f is None or f.ref != ref or f.ptr != ptr:
			from Components import HdsPisteLimbi as P
			owner = P.infobarActiv()
			if owner is None:
				return
			nou = Film(owner, ref, ptr)
			if not isinstance(nou.indexPornit(), tuple):
				return
			inchide()
			_film[0] = nou
			_leaga()
		_porneste(50)
	except Exception as e:
		_jurnal("inner subtitle: %s: %s" % (type(e).__name__, e))


def _traducerePornita():
	T = _modul("HdsTraducereSubtitrari")
	return bool(T is not None and T.initConfig().pornit.value)


def lipseste(index):
	"""True when the subtitle on the screen is one whose lines were not kept: the player gives them once more"""
	f = _film[0]
	return f is not None and f.indexPornit() == index and index not in f.liste


def activ():
	"""the voice of what plays now comes from here"""
	f = _film[0]
	return bool(f is not None and f.voce is not None and f.depozit is not None)


def cunoscute():
	"""the subtitle on the screen has all its lines known ahead: nothing has to be recognised from the sound"""
	f = _film[0]
	return bool(f is not None and f.depozit is not None and f.index is not None and f.index == f.indexPornit())


def dePePagina(src, cheie, secunde=0):
	"""the page of a film from a home server is open: its subtitle is brought now and, with the dubbing on, the voices of its first
	lines (from where it goes on) are asked for, so that they are there when Play is pressed. Only with the voices that cost
	nothing: many pages are only looked at."""
	D = dublajul()
	if D is None or not cheie or not hasattr(src, "_aduceSubtitrari") or D.valori()["motor"] not in D.FARA_CHEIE:
		return
	d = D.valoriVoce(True)

	def lucru():
		try:
			from Components import HdsSubtitrariFilm as S, HdsVoceAvans as V
			from Components.HdsTraducereAvans import randuri
			from Components import HdsTraducereSubtitrari as T
			p = src._aduceSubtitrari(cheie)
			if not p["gata"].wait(20) or not p["nume"]:
				return
			tinta = T.limbaTinta()
			for cale in p["nume"]:
				# the marks in the name of the file say its language (HdsVodServere._subtitrari)
				if T.cod2(next((x for x in cale.rsplit("/", 1)[-1].split(".")[::-1] if 2 <= len(x) <= 3 and x.isalpha() and x != "srt"), "")) == tinta:
					break
			else:
				return
			lista = S.pentruNucleu(S.citesteSrt(S.decodeaza(S.citesteOcteti(cale) or b"")[0]))
			rs = [[a / 1000.0, b / 1000.0, "", " ".join(randuri(t)), 1] for a, b, t, _sus in lista]
			n = V.incalzeste(rs, float(secunde or 0), d)
			_jurnal("page of the film: %d lines, the first %d voices from second %d are ready" % (len(rs), n, secunde or 0))
		except Exception as e:
			_jurnal("page of the film: %s: %s" % (type(e).__name__, str(e)[:100]))
	import threading
	threading.Thread(target=lucru, name="HdsVocePagina", daemon=True).start()


def tine(pista, tinta):
	"""the subtitle on the screen stays (HdsVorbireTV looks for another one on a silent channel): all its lines are known, or it is one
	of a film, in the language of the user. A film may have a quiet minute at its start (Eduard, "Pisica", 21.12 14:26: the
	Romanian subtitle was changed for the English one after 10 s without a line)."""
	if cunoscute():
		return True
	try:
		if not pista or int(pista[0]) != 2:
			return False
		from Components import HdsPisteLimbi as P, HdsTraducereSubtitrari as T
		limba = P.limbaCanonica(pista[4]) if len(pista) > 4 else ""
		return bool(limba and T.cod2(limba) == T.cod2(tinta))
	except (TypeError, ValueError, IndexError):
		return False


FISIER_IMAGINI = (5, 6)		# subtitle files made of pictures (subtype_t: DVD, Blu-ray)


def text(pista):
	"""a subtitle of a film whose lines are text"""
	try:
		return int(pista[0]) == 2 and (int(pista[2]) not in FISIER_IMAGINI if int(pista[1]) >= 100 else int(pista[2]) in INTERIOR)
	except (TypeError, ValueError, IndexError):
		return False


def ordinea(piste, tinta, sunet=""):
	"""the subtitles of a film, in the order in which they are worth showing to who reads `tinta`: those in his language, then the texts
	(they can be translated and read ahead), the one in the language of the film (`sunet`) and the English one first, then the
	pictures"""
	from Components import HdsPisteLimbi as P, HdsTraducereSubtitrari as T
	sunet = T.cod2(P.limbaCanonica(sunet) or "") if sunet else ""

	def rang(t):
		try:
			limba = P.limbaCanonica(t[4]) if len(t) > 4 else ""
			limba = T.cod2(limba) if limba else ""
			return (0 if limba and limba == T.cod2(tinta) else 1, 0 if text(t) else 1, 0 if limba and limba == sunet else 1 if limba == "en" else 2)
		except (TypeError, ValueError, IndexError):
			return (2, 0, 0)
	return sorted(piste, key=rang)


def inchide():
	f = _film[0]
	_film[0] = None
	if _ceas[0] is not None:
		_ceas[0].stop()
	if f is not None:
		f.opresteLucrul()
		if f.voce is not None or f.depozit is not None:
			_jurnal("film closed")
		T = _modul("HdsTraducereSubtitrari")
		if T is not None and T._INSTANTA[0] is not None:
			T._INSTANTA[0].avans = None


def _porneste(ms):
	if _ceas[0] is None:
		from enigma import eTimer
		_ceas[0] = eTimer()
		_ceas[0].callback.append(_bate)
	_ceas[0].start(ms, True)


def _leaga():
	if not _legat[0]:
		from Components.HdsFraze import legaCanalul
		_legat[0] = legaCanalul(_laEveniment)


def _laEveniment(ev):
	from Components.HdsFraze import felEveniment
	if felEveniment(ev) and _film[0] is not None:
		inchide()


def _bate():
	f = _film[0]
	if f is None:
		return
	ms = PAS_RAR_MS
	try:
		service, ref, ptr = _acum()
		if service is None or ref != f.ref or ptr != f.ptr:
			inchide()
			return
		ms = f.pas(service)
	except Exception as e:
		import traceback
		u = traceback.extract_tb(e.__traceback__)[-1]
		_jurnal("step: %s: %s at %s:%d" % (type(e).__name__, str(e)[:120], u[0].rsplit("/", 1)[-1], u[1]))
	_porneste(ms)


def stare():
	"""for the web page and for the measurements"""
	f = _film[0]
	if f is None or f.depozit is None:
		return None
	return {"linii": len(f.depozit.replici), "traduse": sum(1 for r in f.depozit.replici if r[3]) if f.traducere is not None else None,
		"cereri": f.traducere.cereri if f.traducere is not None else 0, "voce": f.voce.stare() if f.voce is not None else None,
		"pozitie": f.poz, "latenta": round(latenta(), 2), "acum": time.time()}
