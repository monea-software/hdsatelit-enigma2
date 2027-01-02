# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSagetiButoane.py (TST2312A): the arrows reach the coloured buttons at the bottom of the screen, on any screen, plugins included.
# The remotes of the Android boxes and the gamepads have no coloured keys; without GREEN not even the first start assistant can be finished.
#
# - DOWN on the last row of a list goes to the coloured buttons that have a text; LEFT/RIGHT go from one to the other, OK sends the
#   coloured key to the screen (held too: the long press), UP goes back to the last row, one more DOWN goes on as it did before (to
#   the first row, in a circular list), any other key (EXIT, MENU, digits) leaves the buttons and does what it always does.
# - Without a list (texts, questions, the assistant): the DOWN that moves nothing any more goes to the buttons. Whether it moved
#   something is seen by comparing the screen before and after the key (stareEcran), so it also holds for the screens of the plugins.
#   A screen that goes round its own rows (no list of enigma2) gets to the buttons when DOWN brings it back to a place already seen.
# - Held DOWN stops at the last row; only a new press goes to the buttons.
# - The chosen button is drawn by a window of its own over the button (its text, font and place, on a full background in its colour):
#   the elements of the screen are not touched, so nothing has to be put back.
# - Screens where DOWN does something else: ECRANE_FARA, or a screen with hdsJosOcupat() returning True. The long press of the
#   "mouse" key (Components/HdsMouseTelecomanda.py) goes to the buttons from there too.
#
# One binding without context, made in mytest.py before the first screen (porneste), after the web browser, the help and the voice
# search (they take the keys while they are on the screen) and before the key maps of the screens. The setting:
# config.usage.hds_sageti_butoane (Settings, Menus and startup), on by default.
#
# The module imports nothing from enigma2 when loaded: the logic is tested on the PC with fake screens (teste/test_tst2312a_sageti.py).
import weakref

try:
	_
except NameError:
	def _(text):
		return text

from Components import HdsMouseEcran as M

PRIORITATE = -0x7FFFFFFC
APASARE, ELIBERARE, REPETARE, LUNGA, SEMN = 0, 1, 2, 3, 4
KEY_ENTER = 28
CULORI = (M.KEY_RED, M.KEY_GREEN, M.KEY_YELLOW, M.KEY_BLUE)
RAMAN = (M.KEY_MUTE, M.KEY_VOLUMEDOWN, M.KEY_VOLUMEUP)
VERIFICA_MS = 250
ZPOZITIE = 95      # under the mouse arrow (HdsMouseUsb.ZPOZITIE), over the screens
LATIME_MINIMA, INALTIME_MINIMA = 40, 16      # themes keep 1x1 labels only so that the name exists
# background and text of the chosen button
FUNDAL = {M.KEY_RED: 0x00C62828, M.KEY_GREEN: 0x001E7B34, M.KEY_YELLOW: 0x00F2C230, M.KEY_BLUE: 0x001D5FD1}
TEXT = {M.KEY_RED: 0x00FFFFFF, M.KEY_GREEN: 0x00FFFFFF, M.KEY_YELLOW: 0x00101010, M.KEY_BLUE: 0x00FFFFFF}
CHENAR = 0x00FFFFFF
# DOWN has another use here (the picture is behind, a time grid, a keyboard, moving something over the picture, a player)
ECRANE_FARA = frozenset(("InfoBar", "MoviePlayer", "SecondInfoBar", "ChannelSelection", "ChannelSelectionRadio", "HdsGhidGrafic",
	"GraphMultiEPG", "VirtualKeyBoard", "NumericalTextInputHelpDialog", "HdsTastaturaNumere", "Standby", "ScreenSaver", "HdsScreensaver",
	"PictureInPicture", "HdsMozaic", "SubservicesQuickzap", "HdsTeletext", "PiPSetup", "HdsCeasPozitie", "OSDCalibration", "HdsCalibrare"))
# The players of the plugins are not made from MoviePlayer, but from the pieces of the info bar: there DOWN changes the channel. A screen with a
# list over the same pieces (MediaPlayer) is a list.
PIESE_REDARE = ("InfoBarBase", "InfoBarSeek", "InfoBarPVRState")


def jurnal(text):
	print("[HdsSagetiButoane] %s" % text)


def pornit():
	try:
		from Components.config import config
		return bool(config.usage.hds_sageti_butoane.value)
	except Exception:
		return True


# the remotes known to have no coloured keys; for the others the keys the remote says it can send
FARA_CULORI = ("hk1box", "hk1rboxr1")
_faraCulori = []


def faraCulori():
	"""True when the remote of the receiver has no coloured keys (then the texts about GREEN also say how to get there with DOWN)."""
	if not _faraCulori:
		rez = False
		try:
			from boxbranding import getMachineBuild
			rez = getMachineBuild() in FARA_CULORI
			if not rez:
				from Components.HdsTasteRapide import _capabilitati_taste
				from Components.InputDevice import iInputDevices
				telecomenzi = [d for d, info in iInputDevices.Devices.items() if info.get("type") == "remote" and d.startswith("event")]
				rez = _capabilitati_taste(telecomenzi, {"verde": {M.KEY_GREEN}}) == set()
		except Exception as e:
			jurnal("tastele telecomenzii: %r" % (e,))
		_faraCulori.append(rez)
	return _faraCulori[0]


def indiciu():
	"""The line added to the texts that ask for a coloured key, or ""."""
	return _("Fără taste colorate: JOS până la butoanele de jos, apoi OK.") if pornit() and faraCulori() else ""


def textul(comp):
	"""The text shown by an element (Label, Button, the renderer of a source)."""
	for nume in ("text", "message"):
		try:
			v = getattr(comp, nume, None)
		except Exception:
			v = None
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		if isinstance(v, str) and v.strip():
			return v
	return ""


class Buton(object):
	def __init__(self, cod, comp, inst, dreptunghi):
		self.cod, self.comp, self.inst, self.dreptunghi, self.text = cod, comp, inst, dreptunghi, textul(comp)

	def semn(self):
		return (self.cod, id(self.inst), self.dreptunghi, self.text)


_coduri = {}


def _tastaElementului(ecran, nume):
	"""HdsMouseEcran.tastaButon, remembered: a DOWN asks for all the names of the screen."""
	cheie = (type(ecran), nume)
	if cheie not in _coduri:
		if len(_coduri) > 4000:
			_coduri.clear()
		_coduri[cheie] = M.tastaButon(nume, ecran)
	return _coduri[cheie]


def _colorate(ecran):
	"""(key, component, instance) of the elements named after a coloured key: the components and the renderers of their sources."""
	nume = {}
	for n, c in list(dict.items(ecran) if isinstance(ecran, dict) else ecran.items()):
		cod = _tastaElementului(ecran, n)
		if cod in CULORI:
			nume[id(c)] = cod
			if getattr(c, "instance", None) is not None:
				yield cod, c, c.instance
	if nume:
		for r in getattr(ecran, "renderer", None) or ():
			sursa = getattr(r, "source", None)
			for _i in range(4):
				if sursa is None or id(sursa) in nume:
					break
				sursa = getattr(sursa, "source", None)
			if sursa is not None and id(sursa) in nume and getattr(r, "instance", None) is not None:
				yield nume[id(sursa)], r, r.instance


def butoane(ecran):
	"""The coloured buttons with a text seen on the screen, in reading order: rows from top to bottom, each from left to right."""
	gasite = {}
	latime, inaltime = M.marimeEcran()
	for cod, comp, inst in _colorate(ecran):
		if M._esteLista(inst):
			continue
		try:
			if not inst.isVisible():
				continue
			r = M._dreptunghi(inst)
		except Exception:
			continue
		if r[2] < LATIME_MINIMA or r[3] < INALTIME_MINIMA or not textul(comp):
			continue
		if not (0 <= r[0] + r[2] // 2 < latime and 0 <= r[1] + r[3] // 2 < inaltime):
			continue                 # a theme that hides a button outside the screen
		# one colour, several elements (the strip next to the text, two layouts of a theme): the widest one
		if cod not in gasite or r[2] > gasite[cod].dreptunghi[2]:
			gasite[cod] = Buton(cod, comp, inst, r)
	alese = sorted(gasite.values(), key=lambda b: b.dreptunghi[1])
	randuri = []
	for b in alese:
		if randuri and abs(b.dreptunghi[1] - randuri[-1][0].dreptunghi[1]) < max(b.dreptunghi[3], randuri[-1][0].dreptunghi[3]):
			randuri[-1].append(b)
		else:
			randuri.append([b])
	return [b for rand in randuri for b in sorted(rand, key=lambda b: b.dreptunghi[0])]


def _componente(ecran):
	return list(dict.values(ecran) if isinstance(ecran, dict) else ecran.values()) + list(getattr(ecran, "renderer", None) or [])


def listele(ecran):
	"""The lists seen on the screen: [(component, eListbox)]."""
	gasite = []
	for comp in _componente(ecran):
		inst = getattr(comp, "instance", None)
		if inst is None or not M._esteLista(inst) or any(inst is g[1] for g in gasite):
			continue
		try:
			if inst.isVisible() and inst.size().width() > 0 and inst.size().height() > 0:
				gasite.append((comp, inst))
		except Exception:
			pass
	return gasite


def _randurile(comp):
	for obj in (comp, getattr(comp, "source", None)):
		v = getattr(obj, "list", None) if obj is not None else None
		if isinstance(v, (list, tuple)):
			return v
	return None


def _selectabil(comp, rand):
	"""False for the rows the cursor skips (titles, separators), as in elistboxcontent.cpp."""
	if "MultiContent" in type(getattr(comp, "l", None)).__name__:
		return not (isinstance(rand, (list, tuple)) and len(rand) > 0 and rand[0] is None)
	return not isinstance(rand, tuple) or len(rand) >= 2


def laCapat(comp, inst):
	"""True on the last row, in a list with at least two: DOWN would go to the first one or do nothing."""
	i = inst.getCurrentIndex()
	if i <= 0:
		return False
	if hasattr(inst, "atEnd") and inst.atEnd():
		return True
	randuri = _randurile(comp)
	if not randuri or i >= len(randuri):
		return False
	if i == len(randuri) - 1:
		return True
	if getattr(inst, "getOrientation", lambda: 1)() == 3:
		# a grid: on its last row of tiles
		peEcran, pasRand = inst.getItemsPerPage(), inst.getItemHeight()
		coloane = max(1, peEcran // max(1, inst.size().height() // max(1, pasRand)))
		return i // coloane == (len(randuri) - 1) // coloane
	rest = randuri[i + 1:]
	return len(rest) <= 6 and not any(_selectabil(comp, r) for r in rest)


SIMPLE = (int, str, bool)      # not float: those are times


def stareEcran(ecran):
	"""What DOWN can move on a screen: the rows of the lists, the scrolled texts, the texts and places of the elements and the plain
	attributes (the index kept by a screen that draws its own grid)."""
	stare = [tuple((k, v) for k, v in vars(ecran).items() if type(v) in SIMPLE)]
	for comp in _componente(ecran):
		inst = getattr(comp, "instance", None)
		if inst is None:
			continue
		try:
			if M._esteLista(inst):
				stare.append((id(comp), inst.getCurrentIndex(), inst.getTopIndex()))
				continue
			lung = getattr(comp, "long_text", None)
			p = (lung or inst).position()
			stare.append((id(comp), p.x(), p.y(), bool(inst.isVisible()), textul(comp),
				tuple((k, v) for k, v in vars(comp).items() if type(v) is int)))
		except Exception:
			continue
	return stare


def faraJos(ecran):
	clase = M._clase(ecran)
	if any(c in ECRANE_FARA or c.endswith("InfoBarShowHide") for c in clase):
		return True
	if any(c in PIESE_REDARE for c in clase) and not listele(ecran):
		return True
	# a keyboard on the screen: DOWN goes from key to key, and the search screens have their own way to the buttons
	if any(type(c).__name__ == "VirtualKeyBoardList" for c in _componente(ecran)):
		return True
	ocupat = getattr(ecran, "hdsJosOcupat", None)
	return bool(ocupat()) if callable(ocupat) else False


class Sageti(object):
	"""The state and the keys. ecran_curent() gives the top screen (None when it does not run); arata(buton) draws the chosen button and
	ascunde() removes it; trimite(cod, fel) sends a key after the current one is finished; amana(f) calls f after the current key."""

	def __init__(self, ecran_curent, arata, ascunde, trimite, amana, pornit=pornit, spune=None):
		self._curent, self._arata, self._ascunde = ecran_curent, arata, ascunde
		self._trimite, self._amana, self._pornit, self._spune = trimite, amana, pornit, spune
		self._ecran = lambda: None
		self.cod = None             # the colour of the chosen button; None = the keys belong to the screen
		self.inghitita = None       # the key taken at its press: its repeats and its release do not reach the screen
		self.culoare = None         # the coloured key waiting for the end of OK (its release or its long press)
		self.trimit = False         # our own coloured key passes through here too
		self._semn = None
		self._memorie = (lambda: None, {})
		self._inainte = None
		self._josTinut = False
		self._drum = []             # the states seen since the first of a row of DOWN presses

	# ---------------------------------------------------------------- the state
	def activ(self):
		return self.cod is not None

	def _tine_minte(self, ecran):
		"""What was learnt about the screen on top: "lista" = the list DOWN moves, "altceva" = DOWN moves no list."""
		if self._memorie[0]() is not ecran:
			self._memorie = (weakref.ref(ecran), {})
		return self._memorie[1]

	def iesi(self):
		self.culoare = None
		if self.cod is not None:
			self.cod = None
			self._semn = None
			self._ascunde()

	def intra(self, ecran, gasite=None):
		"""To the buttons: GREEN first (it saves or goes on), otherwise the first one."""
		gasite = gasite or butoane(ecran)
		if not gasite:
			return False
		self._ecran = weakref.ref(ecran)
		coduri = [b.cod for b in gasite]
		self._alege(gasite[coduri.index(M.KEY_GREEN) if M.KEY_GREEN in coduri else 0])
		return True

	def _alege(self, buton):
		self.cod = buton.cod
		self._semn = buton.semn()
		self._arata(buton)
		if self._spune is not None:
			self._spune(buton.text)

	def verifica(self):
		"""Called from time to time while a button is chosen: another screen on top, or another text or place of the button."""
		if self.cod is None:
			return False
		ecran = self._curent()
		if ecran is None or ecran is not self._ecran():
			self.iesi()
			return False
		ales = next((b for b in butoane(ecran) if b.cod == self.cod), None)
		if ales is None:
			self.iesi()              # the screen went to another page, without this button
			return False
		if ales.semn() != self._semn:
			self._semn = ales.semn()
			self._arata(ales)
		return True

	def ecranIesit(self, ecran):
		"""The screen no longer runs (another one opened over it, or it closed)."""
		if self.cod is not None and self._ecran() is ecran:
			self.iesi()

	# ---------------------------------------------------------------- the keys
	def tasta(self, cod, steag):
		"""1 = the key stops here, 0 = it goes on to the screen."""
		if steag == SEMN or self.trimit:
			return 0
		try:
			if steag != APASARE:
				return self._dupaApasare(cod, steag)
			self.inghitita = None
			rez = self._apasare(cod)
		except Exception as e:
			jurnal("tasta %s: %r" % (cod, e))
			self.iesi()
			return 0
		if rez:
			self.inghitita = cod
		return rez

	def _dupaApasare(self, cod, steag):
		if cod == self.inghitita:
			# The colour is sent whole, at the release or at the long press of OK: eActionMap gives the release of a key only to those who
			# saw its press last, so after a coloured press sent in the middle, the release of OK would no longer come here.
			if self.culoare is not None and steag in (ELIBERARE, LUNGA):
				for fel in ((APASARE, ELIBERARE) if steag == ELIBERARE else (APASARE, LUNGA, ELIBERARE)):
					self._trimite(self.culoare, fel)
				self.culoare = None
			if steag == ELIBERARE:
				self.inghitita = None
			return 1
		if cod == M.KEY_DOWN and steag == ELIBERARE:
			self._josTinut = False
		if cod == M.KEY_DOWN and steag == REPETARE and self.cod is None and self._pornit():
			ecran = self._curent()
			if ecran is not None and not faraJos(ecran):
				lista = self._lista(ecran, self._tine_minte(ecran))
				if lista is not None and laCapat(*lista) and butoane(ecran):
					return 1          # held: it stops on the last row
		return 0

	def _apasare(self, cod):
		if cod != M.KEY_DOWN or self.cod is not None:
			self._drum = []
		if self.cod is None and cod != M.KEY_DOWN:
			if self._memorie[1].get("multe"):
				self._memorie[1].pop("lista", None)      # LEFT, RIGHT, OK... may have moved the focus to another list
			return 0
		# the long press of the "mouse" key comes to the buttons with the option off too: there the keys are theirs until the end
		if M.gestMouseActiv() or (self.cod is None and not self._pornit()):
			return 0
		ecran = self._curent()
		if ecran is None:
			self.iesi()
			return 0
		if self.cod is not None:
			if ecran is self._ecran():
				return self._peButoane(ecran, cod)
			self.iesi()
			if cod != M.KEY_DOWN:
				return 0
		if faraJos(ecran):
			return 0
		self._josTinut = True
		return self._jos(ecran)

	def _peButoane(self, ecran, cod):
		if cod in RAMAN:
			return 0
		if cod in (M.KEY_LEFT, M.KEY_RIGHT):
			gasite = butoane(ecran)
			coduri = [b.cod for b in gasite]
			if not gasite:
				self.iesi()
			else:
				i = coduri.index(self.cod) if self.cod in coduri else 0
				self._alege(gasite[(i + (1 if cod == M.KEY_RIGHT else -1)) % len(gasite)])
			return 1
		if cod in (M.KEY_OK, KEY_ENTER):
			self.culoare = self.cod
			return 1
		self.iesi()
		if cod == M.KEY_UP:
			return 1
		if cod == M.KEY_DOWN:
			self._priveste(ecran, intra=False)
		return 0

	# ---------------------------------------------------------------- DOWN
	def _lista(self, ecran, stiut):
		"""The list moved by DOWN: the only one, or the one seen moving; None = not known."""
		if stiut.get("altceva"):
			return None
		liste = listele(ecran)
		stiut["multe"] = len(liste) > 1
		if len(liste) == 1:
			return liste[0]
		return next((l for l in liste if id(l[1]) == stiut.get("lista")), None)

	def _jos(self, ecran):
		stiut = self._tine_minte(ecran)
		lista = self._lista(ecran, stiut)
		if lista is not None:
			if laCapat(*lista):
				return 1 if self.intra(ecran) else 0
			if stiut.get("lista") == id(lista[1]):
				self._priveste(ecran, usor=True)      # an ordinary step in a list DOWN is known to move
				return 0
		if butoane(ecran):
			self._priveste(ecran)
		return 0

	def _priveste(self, ecran, intra=True, usor=False):
		"""Lets the key go on and looks, after it, at what it moved. usor: only at the rows of the lists."""
		self._inainte = (weakref.ref(ecran), None if usor else stareEcran(ecran),
			dict((id(i), i.getCurrentIndex()) for _c, i in listele(ecran)), intra)
		self._amana(self._dupaJos)

	def _dupaJos(self):
		inainte, self._inainte = self._inainte, None
		if inainte is None or self.cod is not None:
			return
		ecran = self._curent()
		if ecran is None or inainte[0]() is not ecran:
			return
		stiut = self._tine_minte(ecran)
		mutate = [id(i) for _c, i in listele(ecran) if inainte[2].get(id(i), -1) != i.getCurrentIndex()]
		if mutate:
			stiut["lista"] = mutate[0]
			stiut.pop("altceva", None)
		elif inainte[1] is None:
			stiut.pop("lista", None)         # the same screen on another page, where DOWN scrolls a text (the assistant)
		else:
			stare = stareEcran(ecran)
			if stare != inainte[1]:
				stiut["altceva"] = True
				if not self._drum:
					self._drum.append(hash(tuple(inainte[1])))
				stare = hash(tuple(stare))
				if inainte[3] and stare in self._drum:
					self._intraDupaJos(ecran)
				self._drum.append(stare)
			elif inainte[3]:
				self._intraDupaJos(ecran)

	def _intraDupaJos(self, ecran):
		if self.intra(ecran) and self._josTinut:
			self.inghitita = M.KEY_DOWN      # its release too: otherwise the "unused key" notice of the info bar


# -------------------------------------------------------------------- the receiver
def _halign(comp):
	from enigma import eLabel
	for k, v in getattr(comp, "skinAttributes", None) or ():
		if k == "halign":
			return {"center": eLabel.alignCenter, "right": eLabel.alignRight}.get(v, eLabel.alignLeft)
	return eLabel.alignLeft


def _clasaEcran():
	from Screens.Screen import Screen
	from Components.Label import Label

	class EcranButonAles(Screen):
		skin = """<screen name="EcranButonAles" position="0,0" size="200,40" flags="wfNoBorder" backgroundColor="#00ffffff" zPosition="%d">
			<widget name="fond" position="3,3" size="194,34" font="Regular;24" zPosition="1" />
			<widget name="text" position="3,3" size="194,34" font="Regular;24" valign="center" noWrap="1" zPosition="2" />
		</screen>""" % ZPOZITIE

		def __init__(self, session):
			Screen.__init__(self, session)
			self["fond"] = Label("")
			self["text"] = Label("")

		def pune(self, buton):
			from enigma import ePoint, eSize, gRGB
			x, y, w, h = buton.dreptunghi
			latime, inaltime = M.marimeEcran()
			gros = max(2, inaltime // 360)              # the white border
			loc = gros + max(4, inaltime // 180)        # around the text of the button
			x0, y0 = max(0, x - loc), max(0, y - gros)
			x1, y1 = min(latime, x + w + gros), min(inaltime, y + h + gros)
			fundal, culoare = gRGB(FUNDAL[buton.cod]), gRGB(TEXT[buton.cod])
			self.instance.resize(eSize(x1 - x0, y1 - y0))
			self.instance.move(ePoint(x0, y0))
			fond, text = self["fond"].instance, self["text"].instance
			fond.resize(eSize(x1 - x0 - 2 * gros, y1 - y0 - 2 * gros))
			fond.move(ePoint(gros, gros))
			fond.setBackgroundColor(fundal)
			font = buton.inst.getFont() if hasattr(buton.inst, "getFont") else None
			if font is not None:
				text.setFont(font)
			text.setHAlign(_halign(buton.comp))
			text.resize(eSize(min(w, x1 - x - gros), min(h, y1 - y0 - 2 * gros)))
			text.move(ePoint(x - x0, max(gros, y - y0)))
			text.setBackgroundColor(fundal)
			text.setForegroundColor(culoare)
			self["text"].setText(buton.text)

	return EcranButonAles


class _Receptor(object):
	def __init__(self, session):
		from enigma import eTimer
		self.session = session
		self.fereastra = None
		self.coada = []
		self.amanate = []
		self.tCoada = eTimer()
		self.tCoada.callback.append(self._goleste)
		self.tVerifica = eTimer()
		self.tVerifica.callback.append(self._verifica)
		self.sageti = Sageti(self.curent, self.arata, self.ascunde, self.trimite, self.amana, spune=self.spune)

	def curent(self):
		s = self.session
		d = getattr(s, "current_dialog", None)
		if d is None or not getattr(s, "in_exec", False) or getattr(d, "instance", None) is None:
			return None
		return d

	def arata(self, buton):
		if self.fereastra is None:
			self.fereastra = self.session.instantiateDialog(_clasaEcran())
		self.fereastra.pune(buton)
		self.fereastra.show()
		if not self.tVerifica.isActive():
			self.tVerifica.start(VERIFICA_MS, False)

	def ascunde(self):
		self.tVerifica.stop()
		if self.fereastra is not None:
			self.fereastra.hide()

	def _verifica(self):
		try:
			self.sageti.verifica()
		except Exception as e:
			jurnal("verificarea: %r" % (e,))
			self.sageti.iesi()

	def spune(self, text):
		cititor = getattr(self.session, "hdsCititor", None)
		if cititor is not None and cititor.activ.value:
			cititor._spune(text)

	def trimite(self, cod, fel):
		self.coada.append((cod, fel))
		self.tCoada.start(0, True)

	def amana(self, functie):
		self.amanate.append(functie)
		self.tCoada.start(0, True)

	def _goleste(self):
		amanate, self.amanate = self.amanate, []
		for f in amanate:
			try:
				f()
			except Exception as e:
				jurnal("dupa tasta: %r" % (e,))
		coada, self.coada = self.coada, []
		for cod, fel in coada:
			self.sageti.trimit = True
			try:
				injecteaza(cod, fel)
			except Exception as e:
				jurnal("culoarea %d: %r" % (cod, e))
			finally:
				self.sageti.trimit = False
		if coada:
			self._verifica()


def injecteaza(cod, fel):
	"""A key as from the remote of the receiver (press 0, release 1, long 3: counted before inject, in keyEvent, so given straight to the maps)."""
	from enigma import eRCMapper, eActionMap
	m = eRCMapper.getInstance()
	if m is not None and fel != LUNGA:
		m.inject(cod, fel)
	else:
		eActionMap.getInstance().keyPressed("dreambox advanced remote control (native)", cod, fel)


_STARE = {}


def porneste(session):
	"""Once, from mytest.py, before the first screen."""
	if "r" in _STARE:
		return _STARE["r"]
	from enigma import eActionMap
	r = _Receptor(session)
	_STARE["r"] = r
	eActionMap.getInstance().bindAction("", PRIORITATE, r.sageti.tasta)
	return r


def ecranIesit(ecran):
	"""From Screen.execEnd: the chosen button does not stay drawn over the next screen."""
	r = _STARE.get("r")
	if r is not None:
		r.sageti.ecranIesit(ecran)


def laButoane():
	"""The long way, from any screen (the "mouse" key held): the buttons of the top screen. True when it has some."""
	r = _STARE.get("r")
	ecran = r.curent() if r is not None else None
	if ecran is None:
		return False
	if r.sageti.activ():
		r.sageti.iesi()
		return True
	return r.sageti.intra(ecran)
