# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsBaraMouse.py (MOU1512A, Eduard 15.12.2026 19:09-19:15: „daca cineva nu are telecomanda si nici nu vrea sa lucreze
# remote, un mouse in receptor sa fie tot ce are nevoie”): bara mica de butoane de pe imaginea TV, pentru mouse.
#
# Cand te uiti la televizor (InfoBar) sau la un film (MoviePlayer) si misti mouse-ul, sus pe mijloc apare o bara compacta:
# - la TV: Meniu, Canale, Ghid, Info, Audio, Subtitrari, Teletext, Vol -, Vol +, Inapoi (canalul de dinainte);
# - la film: Pauza, «, », Audio, Subtitrari, Vol -, Vol +, Opreste.
# Butonul de sub cursor e marcat cu fundal plin. Clicul pe un buton face ce face tasta lui de pe telecomanda (Canale
# deschide lista de canale, ca SUS/JOS); bara dispare singura la ASCUNDE_S fara miscare, la clicul pe un buton (in afara
# de volum) si cand pe ecran nu mai e televizorul sau filmul (s-a deschis un meniu). Cu telecomanda nu se schimba nimic:
# bara apare numai la miscarea mouse-ului.
#
# Legatura: Components/HdsMouseEcran.MouseEcran trimite aici gestul "miscare" (laMiscare) si, inaintea oricarui alt lucru,
# clicul (laClic); mouse-ul USB (Components/HdsMouseUsb.py) da miscarea la fiecare golire a cozii. Pe PC (HD Satelit OS,
# Windows, Linux) la fel, cand fereastra trimite miscarea simpla (vezi nota MOU1512A din STADIU-PCP1312A).
#
# Partea fara enigma2 (BaraLogica: alegerea butoanelor, lovirea, ascunderea) se probeaza pe PC cu o fabrica de ecrane
# falsa; ecranul adevarat (EcranBara) se face numai pe receptor.
import time

ASCUNDE_S = 4.0          # bara dispare dupa atatea secunde fara miscare
VERIFICA_MS = 500        # cat de des se uita ceasul barei daca trebuie ascunsa
ZPOZITIE = 90            # sub cursor (HdsMouseUsb.ZPOZITIE = 100), peste toate ecranele
SUS = 24                 # pixeli de la marginea de sus
INALTIME = 64
INALTIME_BUTON = 48
SPATIU = 8
FONT = 26

KEY_MENU, KEY_EPG, KEY_INFO, KEY_AUDIO, KEY_SUBTITLE, KEY_TEXT = 139, 365, 358, 392, 370, 388
KEY_VOLUMEDOWN, KEY_VOLUMEUP, KEY_BACK, KEY_EXIT = 114, 115, 158, 174
KEY_PLAYPAUSE, KEY_REWIND, KEY_FASTFORWARD, KEY_STOP = 164, 168, 208, 128

# (id, eticheta, actiune): actiunea e o tasta (numar) sau numele unei metode a ecranului (cu tasta de rezerva)
BUTOANE_TV = (
	("meniu", "Meniu", KEY_MENU),
	("canale", "Canale", "openServiceList"),
	("ghid", "Ghid", KEY_EPG),
	("info", "Info", KEY_INFO),
	("audio", "Audio", KEY_AUDIO),
	("subtitrari", "Subtitrări", KEY_SUBTITLE),
	("teletext", "Teletext", KEY_TEXT),
	("vol_minus", "Vol -", KEY_VOLUMEDOWN),
	("vol_plus", "Vol +", KEY_VOLUMEUP),
	("inapoi", "Înapoi", KEY_BACK),
)
BUTOANE_FILM = (
	("pauza", "Pauză", KEY_PLAYPAUSE),
	("inapoi_film", "«", KEY_REWIND),
	("inainte_film", "»", KEY_FASTFORWARD),
	("audio", "Audio", KEY_AUDIO),
	("subtitrari", "Subtitrări", KEY_SUBTITLE),
	("vol_minus", "Vol -", KEY_VOLUMEDOWN),
	("vol_plus", "Vol +", KEY_VOLUMEUP),
	("oprire", "Oprește", KEY_STOP),
)
BUTOANE = {"tv": BUTOANE_TV, "film": BUTOANE_FILM}
RAMAN_DESCHISE = ("vol_minus", "vol_plus", "inapoi_film", "inainte_film")   # dupa clic bara ramane (se apasa des)
# rezerva cand ecranul n-are metoda: tasta care face acelasi lucru
REZERVA = {"openServiceList": 108}   # KEY_DOWN: lista de canale (switchChannelDown)


def jurnal(text):
	print("[HdsBaraMouse] %s" % text)


def felEcran(ecran):
	"""'tv' (InfoBar), 'film' (MoviePlayer) sau None (orice alt ecran: meniu, lista, setari)."""
	if ecran is None:
		return None
	clase = [c.__name__ for c in type(ecran).__mro__]
	if "MoviePlayer" in clase:
		return "film"
	if "InfoBar" in clase:
		return "tv"
	return None


def latimeButon(text):
	"""Latimea unui buton dupa text (fontul FONT): destul pentru text si o margine, cel putin 72 de pixeli."""
	return max(72, int(len(text) * FONT * 0.56) + 36)


def asezare(butoane, latimeEcran=1920):
	"""-> (x0, latime, [(x, latime) pentru fiecare buton]): bara pe mijloc, butoanele unul langa altul."""
	pozitii = []
	x = SPATIU
	for _id, text, _act in butoane:
		l = latimeButon(text)
		pozitii.append((x, l))
		x += l + SPATIU
	latime = x
	return max(0, (latimeEcran - latime) // 2), latime, pozitii


class BaraLogica(object):
	"""Starea barei fara enigma2. fabrica(sesiune, fel) -> ecranul barei: un obiect cu show(), hide(), marcheaza(k),
	butonSub(x, y) (-> indicele butonului, -1 = pe bara intre butoane, None = in afara barei)."""

	def __init__(self, fabrica, ceas=time.monotonic):
		self.fabrica = fabrica
		self.ceas = ceas
		self.ecrane = {}         # fel -> ecranul barei
		self.fel = None          # felul barei aratate, sau None
		self.ecran = None        # ecranul (InfoBar / MoviePlayer) peste care e aratata
		self.ultima = 0.0
		self.marcat = None

	def vizibila(self):
		return self.fel is not None

	def _bara(self, sesiune, fel):
		bara = self.ecrane.get(fel)
		if bara is None:
			bara = self.fabrica(sesiune, fel)
			self.ecrane[fel] = bara
		return bara

	def ascunde(self):
		if self.fel is not None:
			bara = self.ecrane.get(self.fel)
			if bara is not None:
				try:
					bara.marcheaza(None)
					bara.hide()
				except Exception as e:
					jurnal("ascunderea: %r" % (e,))
		self.fel = None
		self.ecran = None
		self.marcat = None

	def laMiscare(self, ecran, x, y):
		"""Mouse-ul s-a miscat la (x, y) cu `ecran` deasupra. -> True daca bara se vede."""
		fel = felEcran(ecran)
		if fel is None:
			self.ascunde()
			return False
		if self.fel is not None and self.fel != fel:
			self.ascunde()
		try:
			bara = self._bara(getattr(ecran, "session", None), fel)
		except Exception as e:
			jurnal("bara nu se poate face: %r" % (e,))
			return False
		if self.fel is None:
			bara.show()
		self.fel = fel
		self.ecran = ecran
		self.ultima = self.ceas()
		k = bara.butonSub(x, y)
		k = k if k is not None and k >= 0 else None
		if k != self.marcat:
			bara.marcheaza(k)
			self.marcat = k
		return True

	def verifica(self, ecranCurent):
		"""Din ceasul barei: o ascunde dupa ASCUNDE_S fara miscare sau cand deasupra e alt ecran. -> True daca se vede."""
		if self.fel is None:
			return False
		if ecranCurent is not self.ecran or felEcran(ecranCurent) != self.fel or self.ceas() - self.ultima >= ASCUNDE_S:
			self.ascunde()
			return False
		return True

	def laClic(self, ecran, x, y, apasa):
		"""Clicul stang la (x, y). -> dictionarul raspunsului daca a fost pe bara, altfel None (clicul merge mai departe)."""
		if self.fel is None:
			return None
		if felEcran(ecran) != self.fel or ecran is not self.ecran:
			self.ascunde()
			return None
		bara = self.ecrane.get(self.fel)
		k = bara.butonSub(x, y) if bara is not None else None
		if k is None:
			return None
		rez = {"facut": "nimic", "ecran": type(ecran).__name__, "bara": self.fel}
		butoane = BUTOANE[self.fel]
		if k < 0 or k >= len(butoane):
			return rez
		ident, _text, actiune = butoane[k]
		self.ultima = self.ceas()
		if ident not in RAMAN_DESCHISE:
			self.ascunde()
		if isinstance(actiune, int):
			apasa(actiune)
			rez.update(facut="buton", nume="bara_" + ident, tasta=actiune)
			return rez
		metoda = getattr(ecran, actiune, None)
		if callable(metoda):
			try:
				metoda()
				rez.update(facut="buton", nume="bara_" + ident)
				return rez
			except Exception as e:
				jurnal("%s a cazut: %r" % (actiune, e))
		cod = REZERVA.get(actiune)
		if cod:
			apasa(cod)
			rez.update(facut="buton", nume="bara_" + ident, tasta=cod)
		return rez


def _clasaEcran():
	from Screens.Screen import Screen
	from Components.Label import Label

	class EcranBaraMouse(Screen):
		def __init__(self, session, fel):
			self.fel = fel
			self.butoane = BUTOANE[fel]
			try:
				from enigma import getDesktop
				latimeEcran = getDesktop(0).size().width() or 1920
			except Exception:
				latimeEcran = 1920
			x0, latime, pozitii = asezare(self.butoane, latimeEcran)
			randuri = []
			for k, (x, l) in enumerate(pozitii):
				randuri.append('<widget name="b%d" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" '
					'valign="center" foregroundColor="#00ffffff" backgroundColor="#30303846" noWrap="1" />'
					% (k, x, (INALTIME - INALTIME_BUTON) // 2, l, INALTIME_BUTON, FONT))
			self.skin = ('<screen name="HdsBaraMouse_%s" position="%d,%d" size="%d,%d" flags="wfNoBorder" '
				'backgroundColor="#40101418" zPosition="%d">%s</screen>' % (fel, x0, SUS, latime, INALTIME, ZPOZITIE,
				"".join(randuri)))
			Screen.__init__(self, session)
			self.skinName = "HdsBaraMouse_%s" % fel
			for k, (_id, text, _act) in enumerate(self.butoane):
				self["b%d" % k] = Label(_(text) if text[:1].isalpha() else text)
			self._marcat = None

		def _instanta(self, k):
			w = self.get("b%d" % k)
			return getattr(w, "instance", None) if w is not None else None

		def marcheaza(self, k):
			"""Butonul k cu fundal plin (marcat), ceilalti cu fundalul barei."""
			from enigma import gRGB
			for i in (self._marcat, k):
				if i is None:
					continue
				inst = self._instanta(i)
				if inst is not None:
					inst.setBackgroundColor(gRGB(0x001f6feb if i == k else 0x30303846))
					inst.invalidate()
			self._marcat = k

		def butonSub(self, x, y):
			if x is None or y is None or self.instance is None or not self.instance.isVisible():
				return None
			p, s = self.instance.position(), self.instance.size()
			if not (p.x() <= x < p.x() + s.width() and p.y() <= y < p.y() + s.height()):
				return None
			for k in range(len(self.butoane)):
				inst = self._instanta(k)
				if inst is None:
					continue
				q, t = inst.getAbsolutePosition(), inst.size()
				if q.x() <= x < q.x() + t.width() and q.y() <= y < q.y() + t.height():
					return k
			return -1

	return EcranBaraMouse


class _Bara(object):
	"""Bara adevarata, una pentru tot receptorul (mouse-ul USB, panoul web si fereastra de PC o folosesc pe aceeasi)."""

	def __init__(self):
		self.logica = BaraLogica(self._fa)
		self.ceas = None
		self.sesiune = None

	def _fa(self, sesiune, fel):
		if sesiune is None:
			raise ValueError("fara sesiune")
		self.sesiune = sesiune
		return sesiune.instantiateDialog(_clasaEcran(), fel)

	def _porneste(self):
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self._verifica)
		if not self.ceas.isActive():
			self.ceas.start(VERIFICA_MS, False)

	def _verifica(self):
		curent = getattr(self.sesiune, "current_dialog", None) if self.sesiune is not None else None
		if not self.logica.verifica(curent) and self.ceas is not None:
			self.ceas.stop()

	def laMiscare(self, ecran, x, y):
		if self.logica.laMiscare(ecran, x, y):
			self._porneste()
			return True
		return False

	def laClic(self, ecran, x, y, apasa):
		return self.logica.laClic(ecran, x, y, apasa)

	def ascunde(self):
		self.logica.ascunde()


_BARA = []


def bara():
	"""Bara receptorului (facuta la prima nevoie)."""
	if not _BARA:
		_BARA.append(_Bara())
	return _BARA[0]
