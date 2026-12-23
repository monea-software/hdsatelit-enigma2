# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMouseEcran.py: mouse on the receiver screen. Where the click landed in the screen opened on the TV and what is done
# there. Used by the web interface (Plugins/Extensions/HdsWebControl/mouse_web.py, POST /api/mouse: click from the
# "Receiver screen" box of the panel, from the capture, from the live image, and from the full screen). Written based on
# the PC emulator mouse (lib/gdi/sdl.cpp and its emulator plugin), with the same gestures:
# - left click on a list row: first click moves selection to row under mouse; click on already chosen row or double click
#   = OK (channel list, EPG, movies ...). In menus (ECRANE_MENIU and those made from them, plus lists with "menu" in name)
#   first click chooses and opens, like on PC. In settings (ECRANE_SETARI: Setup, ConfigListScreen and those made from
#   them, plus ConfigList lists) still two steps, like in lists: a wrong click does not change a setting. Below last row: nothing;
# - click on a button with a known name (key_red ... key_blue, key_menu, key_info, key_help, key_text, key_epg, key_ok,
#   key_exit, same with button_/btn_ in front or red/green/... in the name): its key. Buttons take precedence over lists;
# - click or drag on a list scrollbar (the strip on the right, as wide as eListbox makes it: width/16, between 18 and
#   22 pixels, plus the 5-pixel space before it): selection jumps to the same place in the list (top = first row,
#   bottom = last). The bar exists only when the list has more rows than fit;
# - wheel: on a list under mouse, selection goes up or down one row; a large rotation (PAS_PAGINA steps at once or
#   more) = a page. Without list under mouse, UP/DOWN keys (at most TASTE_ROTITA at once);
# - right click = EXIT, wheel click (middle) = MENU key, same in emulator (sdl.cpp) and web page
#   (on phone: swipe right and phone Back key = right click, long press = wheel click). Why EXIT
#   on right: Back is used much more often than MENU, so it stays on
#   the most accessible button.
# - mouse as remote control (0.7.7, settings from Colored buttons and shortcuts and /shortcuts,
#   PROFIL_SETARI from Components/HdsTasteRapide.py, read at every gesture): wheel while watching TV or a
#   movie (bar, no list under mouse) = volume (hds_mouse_rotita; "usual" = UP/DOWN arrows, as before);
#   wheel click (hds_mouse_mijloc, factory MENU) and side buttons of mice with 5 buttons (lateral_spate
#   gestures, factory Back = EXIT, and lateral_fata, factory Mute) = MENU, Mute, Back or nothing;
# - keyboard from the web page, where there is no remote control key: "page" (Page Up/Down)
#   = one page in the main screen list (the largest visible list), and without a list (when watching) channel +/-;
#   "end" (Home/End) = first or last row of the main list (without list: nothing); "text" =
#   characters typed on the keyboard (letters, numbers, space; "\b" = Backspace). When a text field or search is open on
#   the TV, i.e., the receiver keyboard is in ASCII mode (eRCInput kmAscii, set by screens with text: channel search,
#   settings search, channel list, InputBox, on-screen keyboard, ConfigText fields), the characters enter as if from a
#   USB keyboard: through the "gotAsciiCode" action of the screen (the same function that eActionMap calls for KEY_ASCII),
#   and Backspace deletes (KEY_BACKSPACE where the screen has "deleteBackward", otherwise the 8 character, which
#   searches delete as a letter, like on the emulator keyboard). Otherwise, the characters are remote control keys: digits, M =
#   MENU, I = INFO, E = EPG, T = TELETEXT, space = PAUSE, Backspace = EXIT; other letters, nothing. Why this way: the
#   character code (getPrevAsciiCode) is set only by C++, from the keyboard event; it cannot be set from Python, so
#   for the duration of the call, the getPrevAsciiCode function from the screen module (and from Components.config, for
#   ConfigText) returns our character, then it is put back.
#
# Coordinates are enigma2 screen pixels (getDesktop(0).size(), 1920x1080 with skin HDSatelit), the same as widget positions
# (getAbsolutePosition). The web interface sends percentages and transforms them here (dinProcente).
#
# THREAD: everything runs on the main thread enigma2 (HTTP request comes from the reactor which is the enigma2 loop itself; a USB mouse
# connected to the receiver would also come through there, with the same MouseEcran class). Keys run through the received
# function (press(code)); without it, through eRCMapper, like the remote control. The module imports nothing from enigma2 on load,
# so it is tested on PC with fake screens and widgets (any object with the same methods).
import time
from contextlib import contextmanager

_gesturi_active = 0


def gestMouseActiv():
	return _gesturi_active > 0


@contextmanager
def dinMouse():
	"""Keeps gesture origin even for compatible keys sent by mouse."""
	global _gesturi_active
	_gesturi_active += 1
	try:
		yield
	finally:
		_gesturi_active -= 1

KEY_OK, KEY_EXIT, KEY_MENU, KEY_INFO, KEY_HELP, KEY_TEXT, KEY_EPG = 352, 174, 139, 358, 138, 388, 365
KEY_RED, KEY_GREEN, KEY_YELLOW, KEY_BLUE = 398, 399, 400, 401
KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT = 103, 108, 105, 106
KEY_FAVORITES = 364
KEY_CHANNELUP, KEY_CHANNELDOWN = 402, 403
KEY_BACKSPACE, KEY_PAUSE = 14, 119
KEY_MUTE, KEY_VOLUMEDOWN, KEY_VOLUMEUP = 113, 114, 115
# Keyboard characters when no text field is on the TV: remote control keys (digits KEY_1..KEY_0 = 2..11)
TASTE_SEMNE = dict([(str(c), c + 1) for c in range(1, 10)] + [("0", 11), ("m", KEY_MENU), ("i", KEY_INFO),
	("e", KEY_EPG), ("t", KEY_TEXT), (" ", KEY_PAUSE), ("\b", KEY_EXIT)])
TEXT_MAXIM = 64         # How many characters a request
# receives from screen buttons, by name: key_red, button_red, btn_red, red, red_pix ...; key_menu, key_info ...
CULORI = {"red": KEY_RED, "green": KEY_GREEN, "yellow": KEY_YELLOW, "blue": KEY_BLUE}
ALTE = {"menu": KEY_MENU, "info": KEY_INFO, "help": KEY_HELP, "text": KEY_TEXT, "epg": KEY_EPG,
	"ok": KEY_OK, "exit": KEY_EXIT, "cancel": KEY_EXIT}
# Menus: first click on a row selects and opens (and screens made from them: searched throughout the class hierarchy)
ECRANE_MENIU = ("Menu", "ChoiceBox", "MessageBox", "FixedMenu", "ChannelContextMenu", "MovieContextMenu",
	"HdsMeniuEcranPornire", "HelpMenu")
# Settings: two steps, like in lists (click = select, click on selected row = OK); they take precedence over menus and
# the "menu" list name. This includes ConfigList lists (Components/ConfigList.py) from any screen.
ECRANE_SETARI = ("ConfigListScreen", "Setup")
ECRANE_FILECOMMANDER = ("FileCommanderScreen", "FileCommanderScreenFileSelect")   # HdsMouseFileCommander
LISTE_SETARI = ("ConfigList",)
DUBLU_CLIC_S = 1.0     # The second click of a double-click, arriving on another screen within that time, does not press anything
PAS_PAGINA = 3         # wheel: this many steps at once (one large rotation) = one page
PASI_MAXIM = 12        # How many steps are received at once (the rest are discarded: a fast wheel does not send dozens of keys)
TASTE_ROTITA = 3       # Without a list under the mouse: at most this many UP/DOWN keys per request
LATIME_BARA = (18, 22)  # eListbox scrollbar width (elistbox.cpp, updateScrollBar): width/16 within these limits
SPATIU_BARA = 5         # Space between rows and the bar (same place in elistbox.cpp)
GESTURI = ("clic", "dublu", "drag", "dragend", "rotita", "dreapta", "mijloc", "pagina", "capat", "text", "lateral_spate",
	"lateral_fata", "miscare")
# Mouse as remote control: setting for each button (Components/HdsTasteRapide.PROFIL_SETARI) and its factory default, and the key for each
# choice (nothing = None)
SETARI_MOUSE = {"hds_mouse_rotita": "volum", "hds_mouse_mijloc": "meniu", "hds_mouse_spate": "inapoi", "hds_mouse_fata": "mut"}
TASTE_MOUSE = {"meniu": KEY_MENU, "mut": KEY_MUTE, "inapoi": KEY_EXIT, "nimic": None}
BUTOANE_MOUSE = {"mijloc": "hds_mouse_mijloc", "lateral_spate": "hds_mouse_spate", "lateral_fata": "hds_mouse_fata"}
# Screens "while watching": wheel without a list under the mouse changes volume (hds_mouse_rotita)
ECRANE_PRIVIT = ("InfoBar", "MoviePlayer")
# MOU1512A: Romanian names of buttons in our themes and screens (buton_rosu, hds_tasta_verde, tastaGalbena, tastaVerdeText,
# tasta_iesire, tOk, hdsFavTasta): after prefix (lowercase letters, no signs), with 'text' suffix removed
ROMANESTI = {"rosu": KEY_RED, "rosie": KEY_RED, "verde": KEY_GREEN, "galben": KEY_YELLOW, "galbena": KEY_YELLOW,
	"albastru": KEY_BLUE, "albastra": KEY_BLUE, "ok": KEY_OK, "iesire": KEY_EXIT, "inapoi": KEY_EXIT, "meniu": KEY_MENU}
PREFIXE_ROMANESTI = ("hdstasta", "tasta", "buton", "btn")
NUME_EXACTE = {"tok": KEY_OK, "hdsfavtasta": KEY_FAVORITES}
# a short name without prefix ('text', 'info', 'ok', 'menu' ...) is a button only on a small widget: the large text of
# a message or help page (Label 'text', 'info') no longer sends KEY_TEXT / KEY_INFO on click
INALTIME_NUME_SCURT = 64
# MOU1512A, mouse settings (ConfigList): click on chosen row changes value (without OK, which on some screens
# saves: NimSetup, AdapterSetup, ScanSetup); on value of a choice with more than two values = list of all
# values (MENU, ConfigListScreen.keyMenu); wheel on value of row chosen with click = neighboring value
FRACTIE_VALOARE = 0.5   # value is on right of row: from half of list onward it's 'on value'


def jurnal(text):
	print("[HdsMouseEcran] %s" % text)


def tastaButon(nume, ecran=None, inaltime=None):
	"""Key code of a button by its name from screen, or None. height: of widget (a short name without prefix, like
	'text', is button only on a small widget, INALTIME_NUME_SCURT)."""
	n = (nume or "").lower()
	# Label and sign together form the button in the message window.
	mesaj = {"tastaok": KEY_OK, "indiciu": KEY_OK, "okbutton": KEY_OK, "oktext": KEY_OK,
		"tastagalbena": KEY_YELLOW, "indiciugalben": KEY_YELLOW}
	if n in mesaj and (n in ("okbutton", "oktext") or "MessageBox" in _clase(ecran)):
		return mesaj[n]
	for prefix in ("dala_t_", "dala_", "tasta_"):
		if n.startswith(prefix):
			baza = n[len(prefix):]
			cod = {"rosu": KEY_RED, "verde": KEY_GREEN, "galben": KEY_YELLOW,
				"albastru": KEY_BLUE}.get(baza) or CULORI.get(baza) or ALTE.get(baza)
			if cod:
				return cod
			break
	if n.startswith("button") and n[6:] in CULORI:
		return CULORI[n[6:]]
	for prefix in ("key_", "button_", "btn_"):
		if n.startswith(prefix):
			baza = n[len(prefix):].split("_")[0]
			return CULORI.get(baza) or ALTE.get(baza)
	cod = CULORI.get(n.split("_")[0])
	if cod:
		return cod
	if n in ALTE:
		return ALTE[n] if inaltime is None or inaltime <= INALTIME_NUME_SCURT else None
	return tastaRomaneasca(n)


def tastaRomaneasca(nume):
	"""Key of a button with Romanian name (buton_rosu, hds_tasta_verde, tastaGalbena, tastaVerdeText, tasta_iesire, tOk,
	hdsFavTasta), or None."""
	m = "".join(ch for ch in (nume or "").lower() if "a" <= ch <= "z")
	if m in NUME_EXACTE:
		return NUME_EXACTE[m]
	for prefix in PREFIXE_ROMANESTI:
		if m.startswith(prefix):
			baza = m[len(prefix):]
			if baza.endswith("text"):
				baza = baza[:-4]
			return ROMANESTI.get(baza)
	return None


def _bara():
	"""Bar on TV image (Components/HdsBaraMouse.py), or None (on PC without enigma, during tests)."""
	try:
		from Components import HdsBaraMouse
		return HdsBaraMouse.bara()
	except Exception:
		return None


def elementSetare(lista):
	"""Configuration element of chosen row from a ConfigList (config.ConfigElement), or None."""
	try:
		rand = lista.comp.getCurrent()
	except Exception:
		return None
	if not rand or len(rand) < 2:
		return None
	return rand[1]


def felSetare(el):
	"""How a settings row changes with mouse: 'button' (rows that open something: ConfigNothing, hdsDeschide,
	hdsMotor, hdsLoc; stay on OK), 'da_nu', 'choice', 'slider' (ConfigSlider, ConfigDateTime: left/right),
	'number' (IP, clock, PIN, ConfigInteger, ConfigNumber: on-screen keyboard), 'text' (stay on OK: keyboard) or None."""
	if el is None:
		return None
	clase = [c.__name__ for c in type(el).__mro__]
	if "ConfigNothing" in clase or any(getattr(el, a, None) for a in ("hdsDeschide", "hdsMotor", "hdsLoc")):
		return "buton"
	if getattr(el, "enabled", True) is False:
		return None
	if "ConfigBoolean" in clase:
		return "da_nu"
	if "ConfigSelection" in clase:
		return "alegere"
	if "ConfigSlider" in clase or "ConfigDateTime" in clase:
		return "glisor"
	if "ConfigNumber" in clase or ("ConfigSequence" in clase and "ConfigMAC" not in clase):
		return "numar"
	if "ConfigText" in clase:
		return "text"
	return None


def apasaTasta(cod):
	"""Key as from the remote control (eRCMapper.inject, with the native device name); without eRCMapper, via action map.
	The web interface provides its function instead (plugin.py, _trimiteTasta), which does the same thing."""
	try:
		from enigma import eRCMapper
		m = eRCMapper.getInstance()
	except Exception:
		m = None
	if m is not None:
		m.inject(cod, 0)
		m.inject(cod, 1)
		return
	from enigma import eActionMap
	harta = eActionMap.getInstance()
	harta.keyPressed("SDL", cod, 0)
	harta.keyPressed("SDL", cod, 1)


def modAscii():
	"""True when the receiver keyboard is in ASCII mode (a text field or search on screen), as for a USB keyboard;
	False otherwise or without enigma (on PC)."""
	try:
		from enigma import eRCInput
		rc = eRCInput.getInstance()
		return rc is not None and rc.getKeyboardMode() != rc.kmNone
	except Exception:
		return False


def actiuneAscii(ecran, nume="gotAsciiCode"):
	"""Function of action `nume` ("gotAsciiCode", "deleteBackward") from an action map started by the screen
	(ActionMap, NumberActionMap ...), or None. The one with best priority (smallest number), as in eActionMap."""
	gasite = []
	for comp in list(dict.values(ecran) if isinstance(ecran, dict) else ecran.values()):
		actiuni = getattr(comp, "actions", None)
		if not isinstance(actiuni, dict) or nume not in actiuni:
			continue
		if not getattr(comp, "enabled", True):
			continue
		gasite.append((getattr(comp, "prio", 0) or 0, actiuni[nume]))
	if not gasite:
		return None
	gasite.sort(key=lambda g: g[0])
	return gasite[0][1]


def scrieAscii(functie, cod, module=()):
	"""Calls the "gotAsciiCode" action function with the `code` character: for the duration of the call, getPrevAsciiCode from its module and
	from `module` (Components.config) returns `code`."""
	f = getattr(functie, "__func__", functie)
	locuri = [getattr(f, "__globals__", None)] + [getattr(m, "__dict__", None) for m in module]
	vechi = []
	for g in locuri:
		if g is not None and "getPrevAsciiCode" in g and not any(g is v[0] for v in vechi):
			vechi.append((g, g["getPrevAsciiCode"]))
			g["getPrevAsciiCode"] = lambda: cod
	try:
		functie()
	finally:
		for g, v in vechi:
			g["getPrevAsciiCode"] = v


def setareMouse(nume):
	"""User choice for a mouse button (config.usage.<name>, HdsTasteRapide.optiune), or factory default."""
	try:
		from Components.HdsTasteRapide import optiune
		v = optiune(nume)
	except Exception:
		v = None
	return v if v is not None else SETARI_MOUSE[nume]


def marimeEcran():
	"""(width, height) of the enigma2 screen in pixels; (1920, 1080) when it cannot be determined (on PC)."""
	try:
		from enigma import getDesktop
		s = getDesktop(0).size()
		if s.width() > 0 and s.height() > 0:
			return s.width(), s.height()
	except Exception:
		pass
	return 1920, 1080


def dinProcente(xp, yp, marime=None):
	"""Screen percentages (0-100, with decimals) -> enigma2 screen pixels."""
	w, h = marime or marimeEcran()
	x = int(round(min(max(float(xp), 0.0), 100.0) * w / 100.0))
	y = int(round(min(max(float(yp), 0.0), 100.0) * h / 100.0))
	return min(x, w - 1), min(y, h - 1)


def _dreptunghi(inst):
	p = inst.getAbsolutePosition()
	s = inst.size()
	return p.x(), p.y(), s.width(), s.height()


def punctInWidget(comp, x, y):
	"""Local coordinates and size of visible widget, or None outside it."""
	inst = getattr(comp, "instance", None)
	if inst is None or x is None or y is None or not inst.isVisible():
		return None
	wx, wy, w, h = _dreptunghi(inst)
	if wx <= x < wx + w and wy <= y < wy + h:
		return x - wx, y - wy, w, h
	return None


def _numeSursa(ecran, sursa):
	"""A renderer (Label, Pixmap, Listbox) shows a source (StaticText, Boolean, List); its name in the screen."""
	for _i in range(4):
		if sursa is None:
			return ""
		for nume, comp in dict.items(ecran) if isinstance(ecran, dict) else ecran.items():
			if comp is sursa:
				return nume
		sursa = getattr(sursa, "source", None)
	return ""


def _widgeturi(ecran):
	"""(name, component, instance) for each screen widget: components with names and source renderers."""
	for nume, comp in list(dict.items(ecran) if isinstance(ecran, dict) else ecran.items()):
		inst = getattr(comp, "instance", None)
		if inst is not None:
			yield nume, comp, inst
	for r in getattr(ecran, "renderer", None) or []:
		inst = getattr(r, "instance", None)
		if inst is not None:
			yield _numeSursa(ecran, getattr(r, "source", None)), r, inst


def _esteLista(inst):
	return hasattr(inst, "moveSelectionTo") and hasattr(inst, "getItemHeight") and hasattr(inst, "getTopIndex")


def _clase(ecran):
	return [c.__name__ for c in type(ecran).__mro__]


def _numeEcran(ecran):
	return ecran.__class__.__name__ if ecran is not None else ""


class Lista(object):
	"""A list (eListbox) found under the mouse: its rectangle and row/bar calculations."""

	def __init__(self, nume, comp, inst, dreptunghi):
		self.nume, self.comp, self.inst = nume or "", comp, inst
		self.x, self.y, self.l, self.h = dreptunghi
		self._total = None

	def inaltimeRand(self):
		ih = 0
		try:
			ih = int(self.inst.getItemHeight())
		except Exception:
			pass
		return ih if ih > 0 else 48

	def randuriPePagina(self):
		try:
			n = int(self.inst.getItemsPerPage())
			if n > 0:
				return n
		except Exception:
			pass
		return max(1, self.h // self.inaltimeRand())

	def randSub(self, y, x=None):
		"""Index of the row under y (can be beyond the last row)."""
		if x is not None and hasattr(self.inst, "getIndexAt"):
			return self.inst.getIndexAt(int(x - self.x), int(y - self.y))
		return self.inst.getTopIndex() + max(0, y - self.y) // self.inaltimeRand()

	def total(self):
		"""How many rows the list has. Lists made in Python report their length (list, source.list, source.count());
		for C++ ones (channel list), the selection goes to the end and is brought back in the same loop step, so
		nothing is seen on screen (list pages remain the same: eListbox aligns them to page multiples)."""
		if self._total is not None:
			return self._total
		for obj in (self.comp, getattr(self.comp, "source", None)):
			if obj is None:
				continue
			val = getattr(obj, "list", None)
			if isinstance(val, (list, tuple)):
				self._total = len(val)
				return self._total
			numara = getattr(obj, "count", None)
			if callable(numara):
				try:
					self._total = int(numara())
					return self._total
				except Exception:
					pass
		inst = self.inst
		inainte = inst.getCurrentIndex()
		inst.moveSelection(getattr(inst, "moveEnd", 3))
		self._total = inst.getCurrentIndex() + 1
		if inst.getCurrentIndex() != inainte:
			inst.moveSelectionTo(inainte)
		return self._total

	def latimeBara(self):
		return min(max(self.l // 16, LATIME_BARA[0]), LATIME_BARA[1])

	def peBara(self, x):
		"""x falls on the scrollbar (the strip on the right) and the list actually has a bar (more rows than fit)."""
		if x is None or x < self.x + self.l - self.latimeBara() - SPATIU_BARA:
			return False
		return self.total() > self.randuriPePagina()

	def randDinBara(self, y):
		"""Row in the list at position y on the bar: top is first, bottom is last, proportional between them."""
		total = self.total()
		if total <= 0:
			return 0
		parte = min(max(float(y - self.y) / max(self.h, 1), 0.0), 1.0)
		return min(int(parte * total), total - 1)


class MouseEcran(object):
	"""Mouse gestures on the TV's top screen. `ecran_curent()` gives the screen (session.current_dialog), `apasa(cod)`
	sends a key. Remembers only what is needed: last click (for double-click) and dragging on the bar."""

	def __init__(self, ecran_curent, apasa=None, ceas=time.monotonic, mod_ascii=None, module_ascii=None, setare=None, un_clic=False):
		self._ecran_curent = ecran_curent
		self._apasa = apasa or apasaTasta
		self._setare = setare or setareMouse
		self._ceas = ceas
		self._modAscii = mod_ascii or modAscii
		self._moduleAscii = module_ascii
		self._ultim = (-1000.0, None)
		self._tras = None
		self._fc = None   # File Commander adapter (HdsMouseFileCommander), made at first need
		self._un_clic = un_clic
		self._setareActiva = None   # (list id, row): settings row chosen by click, whose value the wheel changes

	# ---------------------------------------------------------------- common entry
	def gest(self, fel, x=None, y=None, clicuri=1, pasi=0, x0=None, y0=None, nou=False, text="", mod=None):
		with dinMouse():
			return self._gest(fel, x, y, clicuri, pasi, x0, y0, nou, text, mod)

	def _gest(self, fel, x=None, y=None, clicuri=1, pasi=0, x0=None, y0=None, nou=False, text="", mod=None):
		"""A gesture; returns a dictionary with what was done: {"facut": "selectie" | "ok" | "buton" | "bara" | "derulare" |
		"tasta" | "nimic", "ecran": screen class name, plus "lista", "rand", "tasta", "nume" as appropriate}. new:
		first movement of a drag (forgets an old drag left without dragend, e.g., a tab closed during it). mod: keys held
		during the gesture in the web page ("ctrl" / "shift" set), None = unknown (USB mouse: screen reads them itself from
		the keyboard connected to the receiver). A screen with
		the hdsGestMouse method (channel editor: click also changes column, Ctrl / Shift + click, dragging on rows) receives
		the gesture first; if it returns a dictionary, that is the response, and None = the gesture proceeds as below. File
		Commander plugin screens do not have the method: the adapter in HdsMouseFileCommander takes its place (click in the
		other panel makes it active, dragging between panels copies, with Shift moves)."""
		if fel == "miscare":
			return self.miscare(x, y)
		if fel in ("clic", "dublu"):
			rez = self._clicBara(x, y)
			if rez is not None:
				return rez
		if fel in BUTOANE_MOUSE and self._setare(BUTOANE_MOUSE[fel]) == "inapoi":
			# A button set to Back does what right-click does, and on screens with hdsGestMouse (in navigator and
			# applications: previous page, not closing)
			fel = "dreapta"
		ecran = self._ecran()
		propriu = getattr(ecran, "hdsGestMouse", None) if ecran is not None else None
		if propriu is None and ecran is not None:
			propriu = self._adaptor(ecran)
		if propriu is not None:
			if fel in ("clic", "dublu"):
				# Like in click(): the second click of a double-click, arriving on the screen opened by the first (Applications
				# grid opened from menu, install window opened from a card), does not press anything there
				acum = self._ceas()
				ultim_timp, ultim_ecran = self._ultim
				self._ultim = (acum, id(ecran))
				if (fel == "dublu" or clicuri >= 2) and ultim_ecran != id(ecran) and acum - ultim_timp < DUBLU_CLIC_S:
					return {"facut": "nimic", "ecran": _numeEcran(ecran), "motiv": "ecran_nou"}
			try:
				extra = {"mod": frozenset(mod)} if mod is not None else {}
				rez = propriu(fel, x=x, y=y, clicuri=clicuri, pasi=pasi, x0=x0, y0=y0, nou=nou, text=text, **extra)
			except Exception as e:
				jurnal("gestul ecranului %s a cazut: %r" % (_numeEcran(ecran), e))
				rez = None
			if rez is not None:
				return rez
		if fel == "clic":
			return self.clic(x, y, clicuri)
		if fel == "dublu":
			return self.clic(x, y, 2)
		if fel == "drag":
			if nou:
				self._tras = None
			return self.tras(x, y, x if x0 is None else x0, y if y0 is None else y0)
		if fel == "dragend":
			return self.trasGata(x, y)
		if fel == "rotita":
			return self.rotita(x, y, pasi)
		if fel == "dreapta":
			return self._tasta(KEY_EXIT)
		if fel in BUTOANE_MOUSE:
			cod = TASTE_MOUSE.get(self._setare(BUTOANE_MOUSE[fel]), KEY_MENU if fel == "mijloc" else None)
			if cod is None:
				return {"facut": "nimic", "ecran": _numeEcran(self._ecran())}
			return self._tasta(cod)
		if fel == "pagina":
			return self.pagina(pasi)
		if fel == "capat":
			return self.capat(pasi)
		if fel == "text":
			return self.text(text)
		raise ValueError("gest necunoscut: %r" % (fel,))

	def _adaptor(self, ecran):
		if type(ecran).__name__ not in ECRANE_FILECOMMANDER or self._fc is False:
			return None
		try:
			if self._fc is None:
				from Components.HdsMouseFileCommander import AdaptorFileCommander
				self._fc = AdaptorFileCommander()
			return self._fc.pentru(ecran)
		except Exception as e:
			jurnal("adaptorul File Commander: %r" % (e,))
			self._fc = False
			return None

	def _ecran(self):
		ecran = self._ecran_curent()
		if ecran is None or getattr(ecran, "instance", None) is None:
			return None
		return ecran

	def _tasta(self, cod, ecran=None, nume=""):
		if ecran is None:
			ecran = self._ecran()
		self._apasa(cod)
		rez = {"facut": "tasta", "tasta": cod, "ecran": _numeEcran(ecran)}
		if nume:
			rez["facut"], rez["nume"] = "buton", nume
		return rez

	def _sub(self, ecran, x, y):
		"""Visible widgets under (x, y): [(name, component, instance, rectangle)]."""
		gasite = []
		if x is None or y is None:
			return gasite
		for nume, comp, inst in _widgeturi(ecran):
			try:
				if not inst.isVisible():
					continue
				wx, wy, ww, wh = _dreptunghi(inst)
			except Exception:
				continue
			if ww > 0 and wh > 0 and wx <= x < wx + ww and wy <= y < wy + wh:
				gasite.append((nume or "", comp, inst, (wx, wy, ww, wh)))
		return gasite

	def _lista(self, gasite):
		"""The smallest list among the found widgets (a small list over a large one wins), or None."""
		liste = [g for g in gasite if _esteLista(g[2])]
		if not liste:
			return None
		liste.sort(key=lambda g: g[3][2] * g[3][3])
		return Lista(*liste[0])

	# ---------------------------------------------------------------- left click
	def clic(self, x, y, clicuri=1):
		ecran = self._ecran()
		if ecran is None:
			return {"facut": "nimic", "ecran": ""}
		acum = self._ceas()
		ultim_timp, ultim_ecran = self._ultim
		self._ultim = (acum, id(ecran))
		if clicuri >= 2 and ultim_ecran != id(ecran) and acum - ultim_timp < DUBLU_CLIC_S:
			# The first click of a double-click has already opened another screen; the second does not press anything there
			return {"facut": "nimic", "ecran": _numeEcran(ecran), "motiv": "ecran_nou"}
		gasite = self._sub(ecran, x, y)
		# 1. Buttons with known names
		for nume, comp, inst, _r in gasite:
			if _esteLista(inst):
				continue
			cod = tastaButon(nume, ecran, _r[3])
			if cod:
				return self._tasta(cod, ecran, nume)
		# 2. List under the mouse: scrollbar or a row
		lista = self._lista(gasite)
		if lista is None:
			if any(c in ECRANE_PRIVIT for c in _clase(ecran)):
				# MOU1512A: click on TV or movie image = OK (info bar or list, depending on OK setting), like on
				# remote control; before only on PC (un_clic)
				return self._tasta(KEY_OK, ecran)
			return {"facut": "nimic", "ecran": _numeEcran(ecran)}
		if lista.peBara(x):
			return self._muta(ecran, lista, lista.randDinBara(y), "bara")
		return self._clicRand(ecran, lista, y, clicuri, x)

	def _unClic(self, ecran, lista):
		"""A click selects and opens only in menus; in settings and other lists, two steps."""
		if self._un_clic:
			return True
		clase = _clase(ecran)
		if any(c in ECRANE_SETARI for c in clase) or any(c in LISTE_SETARI for c in _clase(lista.comp)):
			return False
		return "menu" in lista.nume.lower() or any(c in ECRANE_MENIU for c in clase)

	def _clicRand(self, ecran, lista, y, clicuri, x=None):
		inst = lista.inst
		index = lista.randSub(y, x)
		inainte = inst.getCurrentIndex()
		rez = {"ecran": _numeEcran(ecran), "lista": lista.nume, "rand": index}
		if index < 0 or index >= lista.total():
			rez["facut"] = "nimic"
			rez["motiv"] = "sub_ultimul_rand"
			return rez
		setare = self._eSetare(lista)
		self._setareActiva = (id(inst), index) if setare else None
		# on PC (un_clic, HD Satelit OS/Windows/Linux window) first click on a settings row also changes its value, like a
		# checkbox on computer; on receiver two steps
		if setare and (index == inainte or clicuri >= 2 or self._un_clic):
			if index != inainte:
				inst.moveSelectionTo(index)
			schimbat = self._clicSetare(ecran, lista, x)
			if schimbat is not None:
				rez.update(schimbat)
				return rez
		if index == inainte or clicuri >= 2 or self._unClic(ecran, lista):
			if index != inainte:
				inst.moveSelectionTo(index)
			self._apasa(KEY_OK)
			rez["facut"] = "ok"
			return rez
		inst.moveSelectionTo(index)
		rez["facut"] = "selectie"
		rez["rand"] = inst.getCurrentIndex()
		return rez

	# ---------------------------------------------------------------- settings (MOU1512A)
	@staticmethod
	def _eSetare(lista):
		return any(c in LISTE_SETARI for c in _clase(lista.comp))

	@staticmethod
	def _peValoare(lista, x):
		"""x falls in value part of row (right; ConfigList draws value right-aligned)."""
		return x is not None and x >= lista.x + int(lista.l * FRACTIE_VALOARE)

	@staticmethod
	def _areMeniuSetari(ecran, lista):
		"""Screen has settings map (ConfigListScreen: config_actions with 'menu' = keyMenu, list of all values)
		active, for the very list clicked."""
		try:
			harta = ecran.get("config_actions")
			if harta is None or not getattr(harta, "enabled", True):
				return False
			actiuni = getattr(harta, "actions", None)
			return isinstance(actiuni, dict) and "menu" in actiuni and ecran.get("config") is lista.comp
		except Exception:
			return False

	def _clicSetare(self, ecran, lista, x):
		"""Click on chosen row of a settings list: changes value without OK. -> dictionary to add to
		response, or None (row stays on OK: button rows, texts, rows without value)."""
		el = elementSetare(lista)
		fel = felSetare(el)
		if fel == "da_nu":
			self._apasa(KEY_RIGHT)
			return {"facut": "valoare"}
		if fel == "alegere":
			try:
				multe = len(el.choices) > 2
			except Exception:
				multe = False
			if multe and self._peValoare(lista, x) and self._areMeniuSetari(ecran, lista):
				self._apasa(KEY_MENU)
				return {"facut": "alegeri"}
			self._apasa(KEY_RIGHT)
			return {"facut": "valoare"}
		if fel == "glisor":
			if not self._peValoare(lista, x):
				return None
			inceput = lista.x + int(lista.l * FRACTIE_VALOARE)
			self._apasa(KEY_LEFT if x < (inceput + lista.x + lista.l) // 2 else KEY_RIGHT)
			return {"facut": "valoare"}
		if fel == "numar":
			return self._tastaturaNumere(ecran, lista, el)
		return None

	def _tastaturaNumere(self, ecran, lista, el):
		sesiune = getattr(ecran, "session", None)
		if sesiune is None:
			return None
		try:
			from Components.HdsTastaturaNumere import deschideTastaturaNumere
		except Exception as e:
			jurnal("tastatura pentru numere lipseste: %r" % (e,))
			return None
		try:
			titlu = lista.comp.getCurrent()[0]
		except Exception:
			titlu = ""

		def gata(pus):
			if not pus:
				return
			try:
				lista.comp.invalidateCurrent()
			except Exception:
				pass
			# screen learns that row changed, like on left/right (ConfigListScreen.__changed)
			schimbat = getattr(ecran, "_ConfigListScreen__changed", None)
			if callable(schimbat):
				try:
					schimbat()
				except Exception as e:
					jurnal("anuntul schimbarii: %r" % (e,))
		deschideTastaturaNumere(sesiune, el, titlu, gata)
		return {"facut": "tastatura"}

	def _rotitaSetare(self, lista, x, y, pasi):
		"""Wheel on value of settings row chosen precisely by click (not brought under mouse by scrolling): neighboring
		value, with left/right. -> response, or None (wheel scrolls list)."""
		inst = lista.inst
		try:
			ales = inst.getCurrentIndex()
		except Exception:
			return None
		if self._setareActiva != (id(inst), ales) or not self._peValoare(lista, x) or lista.randSub(y, x) != ales:
			return None
		el = elementSetare(lista)
		fel = felSetare(el)
		if fel not in ("da_nu", "alegere", "glisor"):
			return None
		clase = _clase(el)
		inainte = pasi > 0
		if "ConfigSlider" in clase:
			inainte = pasi < 0    # slider: wheel up = more
		cod = KEY_RIGHT if inainte else KEY_LEFT
		for _i in range(min(abs(pasi), TASTE_ROTITA)):
			self._apasa(cod)
		return {"facut": "valoare", "ecran": _numeEcran(self._ecran()), "lista": lista.nume, "rand": ales, "tasta": cod}

	# ---------------------------------------------------------------- bar on TV image (MOU1512A)
	def miscare(self, x, y):
		"""Mouse moved (USB mouse, PC window): on TV or movie image appears small button bar
		(Components/HdsBaraMouse.py), which disappears on its own; on other screens bar hides."""
		ecran = self._ecran()
		bara = _bara()
		if bara is None:
			return {"facut": "nimic", "ecran": _numeEcran(ecran)}
		try:
			vazuta = bara.laMiscare(ecran, x, y) if ecran is not None else (bara.ascunde() and False)
		except Exception as e:
			jurnal("bara: %r" % (e,))
			vazuta = False
		return {"facut": "bara" if vazuta else "nimic", "ecran": _numeEcran(ecran)}

	def _clicBara(self, x, y):
		bara = _bara()
		if bara is None:
			return None
		ecran = self._ecran()
		try:
			return bara.laClic(ecran, x, y, self._apasa)
		except Exception as e:
			jurnal("clicul pe bara: %r" % (e,))
			return None

	def _muta(self, ecran, lista, index, fel):
		if lista.inst.getCurrentIndex() != index:
			lista.inst.moveSelectionTo(index)
		return {"facut": fel, "ecran": _numeEcran(ecran), "lista": lista.nume, "rand": lista.inst.getCurrentIndex(),
			"total": lista.total()}

	# ---------------------------------------------------------------- dragging on the scroll bar
	def tras(self, x, y, x0, y0):
		"""Mouse held down and moved. At the first movement, it is determined from the press location (x0, y0) if the drag
		started on a list bar; if not, the drag does nothing until release (trasGata)."""
		ecran = self._ecran()
		if ecran is None:
			self._tras = None
			return {"facut": "nimic", "ecran": "", "tras": False}
		if self._tras is None or self._tras[0] != id(ecran):
			lista = self._lista(self._sub(ecran, x0, y0))
			self._tras = (id(ecran), lista if lista is not None and lista.peBara(x0) else None)
		lista = self._tras[1]
		if lista is None:
			return {"facut": "nimic", "ecran": _numeEcran(ecran), "tras": False}
		rez = self._muta(ecran, lista, lista.randDinBara(y), "bara")
		rez["tras"] = True
		return rez

	def trasGata(self, x=None, y=None):
		tras, self._tras = self._tras, None
		ecran = self._ecran()
		if tras is None or tras[1] is None or ecran is None or tras[0] != id(ecran) or y is None:
			return {"facut": "nimic", "ecran": _numeEcran(ecran)}
		return self._muta(ecran, tras[1], tras[1].randDinBara(y), "bara")

	# ---------------------------------------------------------------- rotita
	def rotita(self, x, y, pasi):
		"""steps > 0 = down (wheel pulled towards you, finger slid up), steps < 0 = up."""
		pasi = max(-PASI_MAXIM, min(PASI_MAXIM, int(pasi or 0)))
		ecran = self._ecran()
		if not pasi or ecran is None:
			return {"facut": "nimic", "ecran": _numeEcran(ecran)}
		lista = self._lista(self._sub(ecran, x, y))
		if lista is not None and self._eSetare(lista):
			rez = self._rotitaSetare(lista, x, y, pasi)
			if rez is not None:
				return rez
		if lista is not None:
			inst = lista.inst
			orientare = getattr(inst, "getOrientation", lambda: 1)()
			if orientare in (2, 3):
				# Every wheel notch advances one item in visual reading order, across grid rows.
				total = lista.total()
				if total:
					index = max(0, min(inst.getCurrentIndex() + pasi, total - 1))
					inst.moveSelectionTo(index)
				return {"facut": "derulare", "ecran": _numeEcran(ecran), "lista": lista.nume,
					"rand": inst.getCurrentIndex(), "pagina": False}
			if abs(pasi) >= PAS_PAGINA:
				inst.moveSelection(getattr(inst, "pageDown" if pasi > 0 else "pageUp", 5 if pasi > 0 else 4))
			else:
				for _i in range(abs(pasi)):
					inst.moveSelection(getattr(inst, "moveDown" if pasi > 0 else "moveUp", 1 if pasi > 0 else 0))
			return {"facut": "derulare", "ecran": _numeEcran(ecran), "lista": lista.nume, "rand": inst.getCurrentIndex(),
				"pagina": abs(pasi) >= PAS_PAGINA}
		cod = KEY_DOWN if pasi > 0 else KEY_UP
		if any(c in ECRANE_PRIVIT for c in _clase(ecran)) and self._setare("hds_mouse_rotita") == "volum":
			# while watching: wheel towards screen (steps < 0) = louder, towards you = quieter
			cod = KEY_VOLUMEDOWN if pasi > 0 else KEY_VOLUMEUP
		for _i in range(min(abs(pasi), TASTE_ROTITA)):
			self._apasa(cod)
		return {"facut": "tasta", "tasta": cod, "ecran": _numeEcran(ecran)}

	# ---------------------------------------------------------------- keyboard: page and ends
	def _listaPrincipala(self, ecran):
		"""The largest visible list of the screen (channel list, menu, settings), or None."""
		liste = []
		for nume, comp, inst in _widgeturi(ecran):
			try:
				if not _esteLista(inst) or not inst.isVisible():
					continue
				r = _dreptunghi(inst)
			except Exception:
				continue
			if r[2] > 0 and r[3] > 0:
				liste.append((nume or "", comp, inst, r))
		if not liste:
			return None
		liste.sort(key=lambda g: -g[3][2] * g[3][3])
		return Lista(*liste[0])

	def pagina(self, pasi):
		"""Page Up/Down: steps > 0 = one page down (or channel -), steps < 0 = one page up (or channel +)."""
		ecran = self._ecran()
		if not pasi or ecran is None:
			return {"facut": "nimic", "ecran": _numeEcran(ecran)}
		lista = self._listaPrincipala(ecran)
		if lista is None:
			return self._tasta(KEY_CHANNELDOWN if pasi > 0 else KEY_CHANNELUP, ecran)
		inst = lista.inst
		inst.moveSelection(getattr(inst, "pageDown" if pasi > 0 else "pageUp", 5 if pasi > 0 else 4))
		return {"facut": "derulare", "ecran": _numeEcran(ecran), "lista": lista.nume, "rand": inst.getCurrentIndex(),
			"pagina": True}

	def capat(self, pasi):
		"""Home (steps < 0) = first row, End (steps > 0) = last row of the main list; without a list, nothing."""
		ecran = self._ecran()
		lista = self._listaPrincipala(ecran) if ecran is not None and pasi else None
		if lista is None:
			return {"facut": "nimic", "ecran": _numeEcran(ecran)}
		inst = lista.inst
		inst.moveSelection(getattr(inst, "moveEnd" if pasi > 0 else "moveTop", 3 if pasi > 0 else 2))
		return {"facut": "derulare", "ecran": _numeEcran(ecran), "lista": lista.nume, "rand": inst.getCurrentIndex()}

	# ---------------------------------------------------------------- keyboard: written signs
	def text(self, text):
		"""Typed characters on the page keyboard: in the text field open on the TV (ASCII mode), otherwise remote
		control keys (TASTE_SEMNE). Returns "facut": "text" (with "semne" = how many entered) or "tasta" or "nimic"."""
		ecran = self._ecran()
		text = (text or "")[:TEXT_MAXIM]
		if ecran is None or not text:
			return {"facut": "nimic", "ecran": _numeEcran(ecran)}
		functie = actiuneAscii(ecran) if self._modAscii() else None
		if functie is not None:
			module = self._moduleAscii
			if module is None:
				try:
					from Components import config as C
					module = (C,)
				except Exception:
					module = ()
			# Backspace: where the screen has "deleteBackward" (KeyboardInputActions: settings, InputBox), KEY_BACKSPACE
			# key; otherwise character 8, like the emulator keyboard (searches delete it as a letter)
			sterge = actiuneAscii(ecran, "deleteBackward") is not None
			semne = 0
			for ch in text:
				if ch == "\b":
					if sterge:
						self._apasa(KEY_BACKSPACE)
					else:
						scrieAscii(functie, 8, module)
				elif ord(ch) >= 0x20:
					scrieAscii(functie, ord(ch), module)
				else:
					continue
				semne += 1
			return {"facut": "text", "ecran": _numeEcran(ecran), "semne": semne}
		ultima = None
		for ch in text.lower():
			cod = TASTE_SEMNE.get(ch)
			if cod:
				self._apasa(cod)
				ultima = cod
		if ultima is None:
			return {"facut": "nimic", "ecran": _numeEcran(ecran)}
		return {"facut": "tasta", "tasta": ultima, "ecran": _numeEcran(ecran)}
