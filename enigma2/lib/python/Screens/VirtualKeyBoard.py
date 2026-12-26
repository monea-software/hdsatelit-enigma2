# -*- coding: UTF-8 -*-
# Modified by moneasoftware.com and hdsatelit.com, 2026
from enigma import eListboxPythonMultiContent, gFont, RT_HALIGN_CENTER, RT_VALIGN_CENTER, getPrevAsciiCode
from .Screen import Screen
from Components.Language import language
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.Label import Label
from Components.HdsTextUnicode import stergeUltimaLitera
try:
	# HDSatelit: text field on one row (when it no longer fits, the tail is seen); without module, usual label
	from Components.HdsCampText import CampText
except ImportError:
	CampText = Label
from Components.Pixmap import Pixmap
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText, MultiContentEntryRectangle
from Components.SkinIcon import culoare, codBun, fontPictograme

# HDSatelit: keyboard Enter key in other images; their plugins give them as style=. Here only the name,
# to load; our keyboard shows Enter the same for all.
VKB_DONE_ICON = 0
VKB_ENTER_ICON = 1
VKB_OK_ICON = 2
VKB_SAVE_ICON = 3
VKB_SEARCH_ICON = 4
VKB_DONE_TEXT = 5
VKB_ENTER_TEXT = 6
VKB_OK_TEXT = 7
VKB_SAVE_TEXT = 8
VKB_SEARCH_TEXT = 9


def antetPesteCamp(antet, camp):
	"""True if the keyboard label (its instance from the skin) overlaps the text field: the rectangles touch. Without one
	of them (skin does not have them), False."""
	if antet is None or camp is None:
		return False
	a, b = antet.position(), camp.position()
	la, lb = antet.size(), camp.size()
	if la.width() <= 0 or la.height() <= 0 or lb.width() <= 0 or lb.height() <= 0:
		return False
	return a.x() < b.x() + lb.width() and b.x() < a.x() + la.width() and \
		a.y() < b.y() + lb.height() and b.y() < a.y() + la.height()


def _dinTastatura():
	"""Reads the native state already loaded, without disk import when drawing the keyboard."""
	try:
		from enigma import eRCMapper
		mapper = eRCMapper.getInstance()
		return bool(mapper is not None and hasattr(mapper, "lastKeyFromKeyboard") and mapper.lastKeyFromKeyboard())
	except Exception:
		return False


def _hdsProTastatura():
	try:
		from Components.config import config
		from Components.HdsSkinuri import esteImaginii
		# THM0112A: Simplu theme has the same drawn keys (rounded cards, selected key filled) as the Pro theme
		return config.skin.tema_tv.value in ("pro", "simplu") and esteImaginii(config.skin.primary_skin.value)
	except (AttributeError, ImportError, KeyError):
		return False


def _aspectNou():
	try:
		from Components.config import config
		return bool(config.usage.hds_tastatura_aspect_nou.value)
	except (ImportError, AttributeError):
		return False


def _inaltimeTaste():
	return 68 if _aspectNou() else 45


def _tasteSimplu():
	"""THM0212A: Simplu theme keys (Stitch 10-keyboard-pin layout): large key-cards in theme colors. The new keyboard
	look has its own keys and remains; Clasic, Pro and foreign skins: False, as before."""
	if _aspectNou():
		return False
	try:
		from Components.HdsTemaTv import esteSimplu
		return esteSimplu()
	except Exception:
		return False


def _bazaSimplu():
	"""THM0212A: key size in percent. Simplu theme has keys 1,5 times the size of those drawn in Pro, at screen scale (the skin
	comes already rewritten at its resolution, so at 720p the keys remain as in Pro on 1080p, in a list as long as them);
	otherwise 100, as before."""
	if not _tasteSimplu():
		return 100
	try:
		from enigma import getDesktop
		inaltime = getDesktop(0).size().height()
	except Exception:
		return 100
	return max(60, 150 * inaltime // 1080) if inaltime > 0 else 100


class VirtualKeyBoardList(MenuList):
	def __init__(self, list, enableWrapAround=False, baza=100):
		# base: key size in percent (_bazaSimplu; 100 = as before)
		MenuList.__init__(self, list, enableWrapAround, eListboxPythonMultiContent)
		self.l.setFont(0, gFont("Regular", (32 if _aspectNou() else 28) * baza // 100))
		self.l.setFont(3, gFont("Regular", 14 * baza // 100))
		self.l.setFont(4, gFont("Regular", 12 * baza // 100))
		self.l.setItemHeight(_inaltimeTaste() * baza // 100)
		self.l.setFont(1, gFont("Regular", (24 if _aspectNou() else 15) * baza // 100))
		spatiu = _parametruTastatura("VirtualKeyboardNativeGeometry", (4, 6, 2))[0]
		self.l.setFont(2, fontPictograme("VirtualKeyboardIcons", 28 * baza // 100, max(12, 45 - 2 * int(spatiu)) * baza // 100))
		for index in (5, 6):
			self.l.setFont(index, gFont("Regular", 16 * baza // 100))

# OE-Alliance: VirtualKeyboardNative=1 in theme draws keys as rectangles in theme colors
# (VirtualKeyboardNativeColors: background, selected background, border, text, red, green, yellow, blue; VirtualKeyboardNativeGeometry:
# space, radius, border) with glyphs from VirtualKeyboardNativeIcons (13 codes, in the order below), font <alias
# name="VirtualKeyboardIcons"/>. The widths and order of the keys remain those of our keyboard.
_NUME_GLIFE = ("BACKSPACEICON", "DELETEICON", "ENTERICON", "EXITICON", "FIRSTICON", "LASTICON", "LEFTICON", "LOCALEICON",
	"RIGHTICON", "SHIFTICON", "SPACEICON", "TABICON", "CLEARICON")
_TASTA_GLIFA = {"EXIT": "EXITICON", "BACKSPACE": "BACKSPACEICON", "CLEAR": "CLEARICON", "SHIFT": "SHIFTICON",
	"SPACE": "SPACEICON", "OK": "ENTERICON"}


def _parametruTastatura(nume, implicit):
	try:
		from skin import parameters
		valoare = parameters.get(nume)
	except ImportError:
		valoare = None
	if isinstance(valoare, (tuple, list)) and len(valoare) >= len(implicit):
		return tuple(valoare[:len(implicit)])
	return implicit


class _RandTaste(list):
	def __init__(self, keys):
		list.__init__(self, [keys])
		self.hdsTaste = []


def _tasteNative(keys, selectedKey, shiftMode, latimi, marime=100, start=0):
	# VIT2112A: the look and the theme are asked once for a row, not five times for each key (search in the menu draws ~55 keys at
	# every opening)
	aspectNou = _aspectNou()
	tasteSimplu = _tasteSimplu()
	culori = _parametruTastatura("VirtualKeyboardNativeColors", (0x00273349, 0x002C61BA, 0x00ffffff, 0x00ffffff, 0x00cc4444, 0x0044cc66, 0x00ddcc44, 0x004488cc))
	if aspectNou:
		culori = (0x00272d38, 0x00515e72, 0x00c5cfdf, 0x00ffffff, 0x00ed5555, 0x0055d477, 0x00ebd65a, 0x006aafff)
	elif tasteSimplu:
		# Simplu theme: keys in the colors of the theme cards (and of the chosen palette), selected key filled in accent, as in the layout
		culori = list(culori)
		try:
			from skin import colors
			for i, nume in ((0, "hdsCell"), (1, "hdsBrand"), (2, "hdsBrandLight"), (3, "hdsText")):
				if nume in colors:
					culori[i] = colors[nume].argb()
		except (ImportError, AttributeError):
			pass
	fond, ales, chenar, text, rosu, verde, galben, albastru = [culoare(c) for c in culori]
	geometrie = _parametruTastatura("VirtualKeyboardNativeGeometry", (4, 6, 2))
	try:
		spatiu, raza, grosime = [max(0, int(v)) for v in geometrie]
	except (TypeError, ValueError):
		spatiu, raza, grosime = 4, 6, 2
	if tasteSimplu:
		# Simplu theme: space between keys and corners grow with the key, as in the layout (separated key-cards)
		spatiu, raza = spatiu * marime // 100, raza * marime // 100
	try:
		from skin import parameters
		coduri = parameters.get("VirtualKeyboardNativeIcons", ())
	except ImportError:
		coduri = ()
	if not isinstance(coduri, (tuple, list)):
		coduri = (coduri,)
	glife = dict((n, c) for n, c in zip(_NUME_GLIFE, coduri) if codBun(c))
	glife.setdefault("CLEARICON", glife.get("DELETEICON"))
	if aspectNou:
		glife = {}
		numeAspectNou = {"EXIT":"Exit", "OK":"Enter", "SHIFT":"Shift", "CAPS":"Caps", "TAB":"Tab", "BACKSPACE":"Bksp", "CLEAR":"Clear", "SPACE":"Space", "HOME":"Home", "LEFT":"Left", "RIGHT":"Right", "END":"End", "LANG":"Lang"}
	sublinieri = {"EXIT": rosu, "OK": verde, "SHIFT": albastru if shiftMode else galben}
	inaltime = (68 if aspectNou else 45) * marime // 100
	numite = marime != 100 or aspectNou or _hdsProTastatura()
	h = max(1, inaltime - spatiu * 2)
	linie = max(1, grosime)
	res = _RandTaste(keys)
	x = start
	for count, key in enumerate(keys):
		latime = latimi(key)
		res.hdsTaste.append((x, latime))
		activ = selectedKey == count
		w = latime - spatiu * 2
		if w < 1:
			w = 1
		fondTasta = ales if activ or (key == "SHIFT" and shiftMode) else fond
		action = key in ("OK", "BACKSPACE")
		if action:
			fondTasta = (0x14884F if activ else 0x09683C) if key == "OK" else (0xBB3E46 if activ else 0x91323D)
			chenar = 0xFFFFFF
		res.append(MultiContentEntryRectangle(pos=(x + spatiu, spatiu), size=(w, h), backgroundColor=fondTasta,
			backgroundColorSelected=fondTasta, borderWidth=grosime if activ else (1 if aspectNou else 0), borderColor=chenar, borderColorSelected=chenar, cornerRadius=raza))
		if not action and key in sublinieri and sublinieri[key] is not None:
			res.append(MultiContentEntryRectangle(pos=(x + spatiu + raza, inaltime - spatiu - grosime * 2), size=(max(1, w - raza * 2), linie),
				backgroundColor=sublinieri[key], backgroundColorSelected=sublinieri[key]))
		cod = glife.get(_TASTA_GLIFA[key]) if key != "SPACE" and key in _TASTA_GLIFA else None
		if cod:
			eticheta, font = chr(cod), 2
		else:
			eticheta = "\u25cc" + key if len(key) == 1 and "\u064b" <= key <= "\u0652" else key
			if numite and key in _TASTA_GLIFA:
				# only the name of this key is translated (before, all six at every key)
				eticheta = _("Ieșire") if key == "EXIT" else _("Șterge") if key == "BACKSPACE" else _("Gol") if key == "CLEAR" else \
					_("Shift") if key == "SHIFT" else _("Spațiu") if key == "SPACE" else _("OK")
			font = 0 if len(eticheta) <= 2 else 1
			if aspectNou and key in ("EXIT", "BACKSPACE", "CLEAR"):
				font = 3
		if aspectNou:
			eticheta = numeAspectNou.get(key, key)
			if key == "OK":
				font = 1
		if action:
			eticheta, font = (_("Confirmă"), 5) if key == "OK" else (_("Șterge"), 6)
			text = 0xFFFFFF
		elif key == "SPACE":
			eticheta = _("Spațiu")
			if latime < 100:
				font = 4
		elif key in ("SYMBOLS", "LETTERS"):
			eticheta = _("Simboluri") if key == "SYMBOLS" else _("Litere")
			font = 3 if aspectNou else 4
		# text on the whole key (as in the usual keyboard), rectangle with the surrounding space
		res.append(MultiContentEntryText(pos=(x, 0), size=(latime, inaltime), font=font, text=eticheta,
			flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, color=text, color_sel=text))
		x += latime
	return res

def VirtualKeyBoardEntryComponent(keys, selectedKey, shiftMode=False, marime=100, unit=None):
	"""Use the same grid for rendering and pointer input, including short locale rows."""
	if unit is None:
		unit = (70 if _aspectNou() else 45) * marime // 100
	columns = 15 if _aspectNou() else 14
	wider = {"BACKSPACE": 2, "OK": 2}
	free = columns - sum(wider.get(k, 1) for k in keys)
	if "SPACE" in keys:
		wider["SPACE"] = 1 + free
		free = 0
	elif free and keys[0] in ("EXIT", "CAPS"):
		wider[keys[0]] = 1 + free
		free = 0
	start = free * unit
	if keys[-1] not in ("BACKSPACE", "OK"):
		start //= 2
	return _tasteNative(keys, selectedKey, shiftMode, lambda k: unit * wider.get(k, 1), marime, start)


class VirtualKeyBoard(Screen):
	hdsTastaturaEditabila = True

	def __init__(self, session, title="", text="", *extra, **optiuni):
		# HDSatelit: other images' plugins also give maxSize, visible_width, type, currPos, allMarked, style, windowTitle; here it changes nothing
		# (keyboard is the same), but they no longer stop the opening. windowTitle, when it comes, is the window title.
		Screen.__init__(self, session)
		if self.hdsNoua():
			self.skinName = ["HdsVirtualKeyBoardNou", "VirtualKeyBoard"]
		from Components.HdsAsistentaControl import campSecret
		self.hdsCampSecret = bool(optiuni.get("hdsSecret") or campSecret(eticheta=title))
		titlu = optiuni.get("windowTitle")
		self._titluFereastra = titlu
		if titlu:
			# a method, not lambda: GUISkin.createGUIScreen calls only the methods, the rest runs as code from the skin (exec), so
			# lambda gave "exec() arg 1 must be a string" in the log and the title was not set (0.7.8, RSP)
			self.onLayoutFinish.append(self._puneTitlulCerut)
		self.keys_list = []
		self.shiftkeys_list = []
		self.lang = language.getLanguage()
		self.nextLang = None
		self.shiftMode = False
		self.text = text
		self.selectedKey = 0
		# HDSatelit: with a real keyboard the on-screen keys are not shown (Components/HdsTastaturaUsb.py): the text
		# field remains, Enter = done, Esc = cancel, Backspace = delete; an arrow from the remote control brings them back
		self.modTastatura = False
		# window location and size from the skin (position to give to move, size without frame), remembered at the first shrink
		self.locSkin = None
		self.marimeText = 100
		self._editText = None
		self._geometrieMarime = None
		
		self["country"] = StaticText("")
		self["key_green"] = StaticText(_("Confirmă"))
		self["key_red"] = StaticText(_("Șterge"))
		self["key_blue"] = StaticText("")
		self["key_yellow"] = StaticText("")
		self["language"] = Label("")
		self["locale"] = Label("")
		self["header"] = Label(title)
		self["prompt"] = Label(title)
		# HDSatelit: field on one row; when the text no longer fits, its tail is seen, what you write now
		# (Components/HdsCampText.py)
		self["text"] = CampText(self.text)
		# THM0212A: key size (Simplu theme: large keys; otherwise 100, as before)
		self._hdsBaza = self.hdsBazaTaste()
		self["list"] = VirtualKeyBoardList([], baza=self._hdsBaza) if self._hdsBaza != 100 else VirtualKeyBoardList([])
		self._hdsNumeTemeStraine(title)

		self["actions"] = ActionMap(["OkCancelActions", "WizardActions", "ColorActions", "KeyboardInputActions", "InputBoxActions", "InputAsciiActions", "MenuActions"],
			{
				"gotAsciiCode": self.keyGotAscii,
				"ok": self.okClicked,
				"cancel": self.exit,
				"left": self.left,
				"right": self.right,
				"up": self.up,
				"down": self.down,
				"red": self.hdsRosu,
				"green": self.ok,
				"yellow": self.hdsGalben,
				"blue": self.hdsMajuscule,
				"menu": self.meniuText,
				"home": lambda: self.comandaText("inceput"),
				"end": lambda: self.comandaText("sfarsit"),
				"deleteBackward": self.backClicked,
				"back": self.exit				
			}, -2)
		self.setLang()
		self.onExecBegin.append(self.setKeyboardModeAscii)
		self.onLayoutFinish.append(self.buildVirtualKeyBoard)
		self.onLayoutFinish.append(self._antetPesteCamp)
		self.onLayoutFinish.append(self._laDeschidere)
		getattr(self, "onClose", []).append(self._inchideEditare)
		self._titluCerut = bool(titlu)
		self.hdsLegendaNoua()

	@staticmethod
	def hdsBazaTaste():
		"""Key size in percent (_bazaSimplu: Simplu theme with large keys); any missing or error: 100, as before."""
		try:
			return _bazaSimplu()
		except Exception:
			return 100

	def hdsNoua(self):
		try:
			from Components.config import config
			return bool(config.usage.hds_tastatura_aspect_nou.value)
		except (ImportError, AttributeError):
			return False

	def hdsLegendaNoua(self):
		if self.hdsNoua():
			self["key_red"].setText(_("Ieșire"))
			self["key_green"].setText(_("Confirmă"))
			self["key_yellow"].setText(_("Shift"))
			self["key_blue"].setText(_("Majuscule"))
			self["locale"].setText(_("Locale: ") + self.lang.replace("en_EN", "en_US"))

	def hdsRosu(self):
		return self.exit() if self.hdsNoua() else self.backClicked()

	def hdsGalben(self):
		if not self.hdsNoua():
			return self.switchLang()
		self.shiftMode = not self.shiftMode
		self._hdsShiftOdata = self.shiftMode
		self.buildVirtualKeyBoard()

	def hdsMajuscule(self):
		if self.hdsNoua():
			self.shiftMode = not self.shiftMode
			self._hdsShiftOdata = False
			self.buildVirtualKeyBoard()

	def optiuniText(self):
		return [(_("Simboluri / litere"), "simboluri"), (_("Limba tastaturii"), "limba"), (_("Început de rând"), "inceput"), (_("Sfârșit de rând"), "sfarsit"),
			(_("Cuvânt înapoi"), "cuvant-inapoi"), (_("Cuvânt înainte"), "cuvant-inainte"),
			(_("Mărime tastatură: 100% (din fabrică)"), "marime-100"),
			(_("Mărime tastatură: 125%"), "marime-125"), (_("Mărime tastatură: 150%"), "marime-150")]

	def meniuText(self):
		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self._alesText, ChoiceBox, title=_("Tastatură: editare și mărime"), list=self.optiuniText())

	def _alesText(self, alegere):
		if alegere:
			if alegere[1] == "limba":
				self.switchLang()
			elif alegere[1] == "simboluri":
				self.hdsSimboluri()
			else:
				self.comandaText(alegere[1])

	def hdsSimboluri(self):
		self._hdsSimboluri = not getattr(self, "_hdsSimboluri", False)
		if self._hdsSimboluri:
			self._hdsSelectieLitere = self.selectedKey
		else:
			self.selectedKey = getattr(self, "_hdsSelectieLitere", self.selectedKey)
		self.buildVirtualKeyBoard()

	def hdsRanduri(self):
		if getattr(self, "_hdsSimboluri", False):
			return [
				["EXIT", "!", '"', "№", "#", "$", "%", "&", "(", ")", "*", "BACKSPACE"],
				["@", "/", "\\", ":", ";", "?", "+", "-", "=", "_", "~", "^"],
				["[", "]", "{", "}", "<", ">", "|", "`", "€", "£", "¥", "§"],
				["°", "©", "®", "…", "×", "÷", "0", "1", "2", "3", "4", "CLEAR"],
				["SHIFT", "SPACE", ".", ",", "'", "LETTERS", "OK"]]
		return self.shiftkeys_list if self.shiftMode else self.keys_list

	def _campEditare(self):
		from Components.Input import Input
		text = self["text"].getText()
		camp = getattr(self, "_editText", None)
		if camp is None:
			camp = Input(text=text)
			camp.hdsSecret = bool(getattr(self, "hdsCampSecret", False))
			camp.hdsSession = getattr(self, "session", None)
			self._editText = camp
			camp.currPos = len(text)
			camp.allmarked = False
		elif camp.getText() != text:
			camp.setText(text)
			camp.currPos = len(text)
			camp.allmarked = False
		return camp

	def comandaText(self, comanda):
		if comanda == "simboluri":
			self.hdsSimboluri()
		elif comanda in ("marime-100", "marime-125", "marime-150"):
			self.alegeMarime(int(comanda.split("-")[1]))
		elif comanda in ("inceput", "sfarsit", "cuvant-inapoi", "cuvant-inainte", "caracter-inapoi", "caracter-inainte"):
			self._campEditare().deplaseazaText(comanda)
			self._arataEditare()

	def scrieText(self, text):
		if self._secretOprit():
			return
		if getattr(self, "_editText", None) is None:
			self.text = self["text"].getText() + text
			self["text"].setText(self.text)
		else:
			self._campEditare().insereazaText(text)
			self._arataEditare()

	def _arataEditare(self):
		camp = self._editText
		self.text = camp.getText()
		self["text"].setText(self.text)
		inst = getattr(self["text"], "instance", None)
		if inst is None:
			return
		# A display-only caret avoids confusing logical offsets with bidi glyph indices.
		granite = camp.graniteText(self.text)
		poz = max(p for p in granite if p <= camp.currPos)
		idx = granite.index(poz)
		a, b = max(0, idx - 12), min(len(granite) - 1, idx + 12)
		while True:
			vizibil = (("…" if a else "") + self.text[granite[a]:poz] + "\u2066|\u2069" +
				self.text[poz:granite[b]] + ("…" if b < len(granite) - 1 else ""))
			inst.setText(("\u200f" if getattr(self["text"], "rtl", False) else "") + vizibil)
			if inst.calculateSize().width() <= inst.size().width() or a == b:
				break
			if idx - a >= b - idx and a < idx:
				a += 1
			elif b > idx:
				b -= 1
			else:
				break

	def _inchideEditare(self):
		if self._editText is not None:
			self._editText.nextKey()
			self._editText = None

	def alegeMarime(self, marime):
		"""Per-dialog size choice, bounded by the desktop, no configuration IO."""
		from enigma import ePoint, eSize, getDesktop
		inst = getattr(self, "instance", None)
		if inst is None or marime not in (100, 125, 150):
			return
		if self._geometrieMarime is None:
			if self.locSkin is None:
				self._potrivesteFereastra()
			poz, mar = self.locSkin
			elemente = []
			for w in list(self.values()) + list(getattr(self, "additionalWidgets", [])) + list(getattr(self, "renderer", [])):
				e = getattr(w, "instance", None)
				if e is not None and hasattr(e, "move") and hasattr(e, "resize"):
					f = e.getFont() if hasattr(e, "getFont") else None
					font = (f.family, f.pointSize) if f is not None else None
					elemente.append((e, e.position(), e.size(), font))
			self._geometrieMarime = (poz, mar, elemente)
		poz, mar, elemente = self._geometrieMarime
		desktop = getDesktop(0).size()
		factor = max(100, min(marime, desktop.width() * 100 // mar.width(),
			max(1, desktop.height() - 60) * 100 // mar.height()))
		self.marimeText = marime
		self._factorMarime = factor
		for e, p, s, font in elemente:
			e.move(ePoint(p.x() * factor // 100, p.y() * factor // 100))
			e.resize(eSize(s.width() * factor // 100, s.height() * factor // 100))
			if font is not None:
				e.setFont(gFont(font[0], font[1] * factor // 100))
		latime, inaltime = mar.width() * factor // 100, mar.height() * factor // 100
		self.locSkin = (ePoint(max(0, poz.x() - (latime - mar.width()) // 2),
			max(0, poz.y() - (inaltime - mar.height()) // 2)), eSize(latime, inaltime))
		if factor == 100:
			self.locSkin = (poz, mar)
		# keys: chosen size over theme size (_hdsBaza; 100 = as before)
		taste = factor * getattr(self, "_hdsBaza", 100) // 100
		self["list"].l.setItemHeight(_inaltimeTaste() * taste // 100)
		self["list"].l.setFont(0, gFont("Regular", (32 if self.hdsNoua() else 28) * taste // 100))
		self["list"].l.setFont(3, gFont("Regular", 14 * taste // 100))
		self["list"].l.setFont(4, gFont("Regular", 12 * taste // 100))
		self["list"].l.setFont(1, gFont("Regular", (24 if self.hdsNoua() else 28 * 5 // 9) * taste // 100))
		spatiu = _parametruTastatura("VirtualKeyboardNativeGeometry", (4, 6, 2))[0]
		self["list"].l.setFont(2, fontPictograme("VirtualKeyboardIcons", 28 * taste // 100, max(12, 45 - 2 * int(spatiu)) * taste // 100))
		self._potrivesteFereastra()
		self.buildVirtualKeyBoard()
		if self._editText is not None:
			self._arataEditare()

	def _puneTitlulCerut(self):
		"""Window title given at opening (windowTitle: other images' plugins, team question in support)."""
		self.setTitle(self._titluFereastra)

	def _antetPesteCamp(self):
		"""0.7.4 (768 forum, JAKITAKI, an outside theme): some themes put the label ("header") right over the text field, as
		a prompt, and the written text overlapped it. When the two rectangles touch, the label hides and becomes the window
		title (if whoever opened the keyboard did not give another title). In our theme they do not touch: nothing."""
		try:
			if not antetPesteCamp(getattr(self["header"], "instance", None), getattr(self["text"], "instance", None)):
				return
			eticheta = self["header"].getText()
			self["header"].hide()
			if eticheta and not self._titluCerut:
				self.setTitle(eticheta)
		except Exception as e:
			print("[VirtualKeyBoard] eticheta peste camp: %r" % (e,))

	def _laDeschidere(self):
		if _dinTastatura():
			self.punModTastatura(True)
			return
		# Use the existing per-dialog size controls for compact built-in keyboards.
		if getattr(self, "instance", None) is None:
			return
		from Components.config import config
		from Components.HdsSkinuri import esteImaginii
		from enigma import getDesktop
		if esteImaginii(config.skin.primary_skin.value) and self.instance.csize().width() < getDesktop(0).size().width() // 2:
			self.alegeMarime(150)

	def punModTastatura(self, da):
		self.modTastatura = da
		if da:
			self["list"].hide()
		else:
			self["list"].show()
		self._potrivesteFereastra()

	def _josCamp(self):
		"""Bottom margin of the text field in the window (with the background and its line from the skin, i.e., elements
		eLabel/ePixmap that stay on the same rows as it) plus a margin equal to the one on the left of the field; None without
		field."""
		text = getattr(self["text"], "instance", None)
		if text is None:
			return None
		sus = text.position().y()
		jos = sus + text.size().height()
		stanga = text.position().x()
		elemente = [getattr(w, "instance", None) for w in getattr(self, "additionalWidgets", [])]
		elemente = [e for e in elemente if e is not None]
		for _ in range(2):      # a line glued under the field background is visible only after the background has grown the bottom
			for e in elemente:
				y = e.position().y()
				h = e.size().height()
				if y < jos and y + h > sus:
					jos = max(jos, y + h)
					stanga = min(stanga, e.position().x())
		return jos + max(stanga, 0)

	def _potrivesteFereastra(self):
		"""Without on-screen keys, the window shrinks below the field: keys and the rows below them remain outside, so no empty
		space is left below the field, regardless of the skin (size comes from the field's position in the skin). The
		window remains centered. With the back keys (a remote control arrow), it regains its position and size from the skin."""
		inst = getattr(self, "instance", None)
		if inst is None:
			return
		try:
			from enigma import eSize, ePoint
		except ImportError:
			return
		if self.locSkin is None:
			# move() adds the displacement of the window frame (title), and position() sets it accordingly: the position to give to move()
			# for the location in the skin is found by moving the window to its place and seeing where it lands.
			p = inst.position()
			inst.move(p)
			q = inst.position()
			self.locSkin = (ePoint(2 * p.x() - q.x(), 2 * p.y() - q.y()), inst.csize())
		poz, marime = self.locSkin
		h = marime.height()
		if self.modTastatura:
			jos = self._josCamp()
			if jos is not None:
				h = min(h, jos)
		inst.resize(eSize(marime.width(), h))
		inst.move(ePoint(poz.x(), poz.y() + (marime.height() - h) // 2))

	def _sageata(self):
		"""In keyboard mode: True = arrow moves nothing (nothing to move from the keyboard: the field has no cursor); from
		the remote control, the on-screen keys are shown again."""
		if not self.modTastatura:
			return False
		if not _dinTastatura():
			self.punModTastatura(False)
		return True
	
	def _hdsNumeTemeStraine(self, title):
		"""Themes written for other images (OE-Alliance) place mode, locale (Label), and key_red, key_blue (StaticText) on
		the keyboard and prompt. Without them, the theme's keyboard was rejected ("component 'prompt' not found") and our keyboard
		was visible under the user's theme. Only under a foreign theme (HdsNumeStandard), with our data: prompt = title,
		locale = keyboard language, key_red = what red does here (deletes the last letter); mode and key_blue are empty
		(we have no override, blue does nothing)."""
		try:
			from Components.HdsNumeStandard import adauga
			adauga(self, "prompt", lambda: Label(title))
			adauga(self, "mode", lambda: Label(""))
			adauga(self, "locale", lambda: Label(""))
			adauga(self, "key_red", lambda: StaticText(_("Delete")))
			adauga(self, "key_blue", lambda: StaticText(""))
		except Exception as e:
			print("[VirtualKeyBoard] numele temelor straine: %r" % (e,))

	def _hdsLocale(self):
		if "locale" in self:
			self["locale"].setText(self.lang or "")

	def switchLang(self):
		self.lang = self.nextLang
		self.setLang()
		self.buildVirtualKeyBoard(self.selectedKey)
		if self._editText is not None:
			self._arataEditare()

	def setLang(self):
		self._hdsSimboluri = False
		# Short codes and hyphenated ones use the same layout as the full language.
		cod = (self.lang or "en_EN").replace('-', '_').split('_', 1)[0].lower()
		self.lang = {"pl": "pl_PL", "ar": "ar_AE", "de": "de_DE", "es": "es_ES", "fi": "fi_FI", "sv": "sv_SE",
			"sk": "sk_SK", "cs": "cs_CZ", "uk": "uk_UA", "ru": "ru_RU", "ro": "ro_RO", "fr": "fr_FR"}.get(cod, "en_EN")
		if self.lang.replace('-', '_').split('_', 1)[0].lower() == 'ar':
			self.lang = 'ar_AE'
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["ض", "ص", "ث", "ق", "ف", "غ", "ع", "ه", "خ", "ح", "ج", "د"],
				["ش", "س", "ي", "ب", "ل", "ا", "ت", "ن", "م", "ك", "ط", "ذ"],
				["ئ", "ء", "ؤ", "ر", "ى", "ة", "و", "ز", "ظ", "،", ".", "CLEAR"],
				["SHIFT", "SPACE", "؟", "؛", "@", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "#", "$", "%", "&", "'", "(", ")", "=", "BACKSPACE"],
				["َ", "ً", "ُ", "ٌ", "ِ", "ٍ", "ْ", "ّ", "أ", "إ", "آ", "ٱ"],
				["ـ", "،", "؛", "؟", ":", "/", "\\", "-", "_", "+", "[", "]"],
				["<", ">", "{", "}", "|", "~", "`", "^", "*", ",", ".", "CLEAR"],
				["SHIFT", "SPACE", "@", "€", "؟", "OK"]]
			self.nextLang = 'en_EN'
		elif self.lang == 'de_DE':
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "ü", "+"],
				["a", "s", "d", "f", "g", "h", "j", "k", "l", "ö", "ä", "#"],
				["<", "y", "x", "c", "v", "b", "n", "m", ",", ".", "-", "CLEAR"],
				["SHIFT", "SPACE", "@", "ß", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "§", "$", "%", "&", "/", "(", ")", "=", "BACKSPACE"],
				["Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "Ü", "*"],
				["A", "S", "D", "F", "G", "H", "J", "K", "L", "Ö", "Ä", "'"],
				[">", "Y", "X", "C", "V", "B", "N", "M", ";", ":", "_", "CLEAR"],
				["SHIFT", "SPACE", "?", "\\", "OK"]]
			self.nextLang = 'fr_FR'
		elif self.lang == 'fr_FR':
			# HDSatelit (AS114, 22.11.2026): French keyboard (AZERTY, with accented e/a/u, c with cedilla, and vowels with
			# circumflex); without it, the French menu started the keyboard in English. Still rows of at most 12 keys.
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["a", "z", "e", "r", "t", "y", "u", "i", "o", "p", "é", "è"],
				["q", "s", "d", "f", "g", "h", "j", "k", "l", "m", "à", "ç"],
				["w", "x", "c", "v", "b", "n", ",", ".", "'", "-", "ù", "CLEAR"],
				["SHIFT", "SPACE", "@", "ê", "â", "ô", "î", "û", "/", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "#", "$", "%", "&", "*", "(", ")", "=", "BACKSPACE"],
				["A", "Z", "E", "R", "T", "Y", "U", "I", "O", "P", "É", "È"],
				["Q", "S", "D", "F", "G", "H", "J", "K", "L", "M", "À", "Ç"],
				["W", "X", "C", "V", "B", "N", ";", ":", "?", "_", "Ù", "CLEAR"],
				["SHIFT", "SPACE", "€", "Ê", "Â", "Ô", "Î", "Û", "+", "OK"]]
			self.nextLang = 'es_ES'
		elif self.lang == 'es_ES':
			#still missing keys (u"ùÙ")
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "ú", "+"],
				["a", "s", "d", "f", "g", "h", "j", "k", "l", "ó", "á", "#"],
				["<", "y", "x", "c", "v", "b", "n", "m", ",", ".", "-", "CLEAR"],
				["SHIFT", "SPACE", "@", "Ł", "ŕ", "é", "č", "í", "ě", "ń", "ň", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "§", "$", "%", "&", "/", "(", ")", "=", "BACKSPACE"],
				["Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "Ú", "*"],
				["A", "S", "D", "F", "G", "H", "J", "K", "L", "Ó", "Á", "'"],
				[">", "Y", "X", "C", "V", "B", "N", "M", ";", ":", "_", "CLEAR"],
				["SHIFT", "SPACE", "?", "\\", "Ŕ", "É", "Č", "Í", "Ě", "Ń", "Ň", "OK"]]
			self.nextLang = 'fi_FI'
		elif self.lang == 'fi_FI':
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "é", "+"],
				["a", "s", "d", "f", "g", "h", "j", "k", "l", "ö", "ä", "#"],
				["<", "y", "x", "c", "v", "b", "n", "m", ",", ".", "-", "CLEAR"],
				["SHIFT", "SPACE", "@", "ß", "ĺ", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "§", "$", "%", "&", "/", "(", ")", "=", "BACKSPACE"],
				["Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "É", "*"],
				["A", "S", "D", "F", "G", "H", "J", "K", "L", "Ö", "Ä", "'"],
				[">", "Y", "X", "C", "V", "B", "N", "M", ";", ":", "_", "CLEAR"],
				["SHIFT", "SPACE", "?", "\\", "Ĺ", "OK"]]
			self.nextLang = 'sv_SE'
		elif self.lang == 'sv_SE':
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "é", "+"],
				["a", "s", "d", "f", "g", "h", "j", "k", "l", "ö", "ä", "#"],
				["<", "y", "x", "c", "v", "b", "n", "m", ",", ".", "-", "CLEAR"],
				["SHIFT", "SPACE", "@", "ß", "ĺ", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "§", "$", "%", "&", "/", "(", ")", "=", "BACKSPACE"],
				["Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "É", "*"],
				["A", "S", "D", "F", "G", "H", "J", "K", "L", "Ö", "Ä", "'"],
				[">", "Y", "X", "C", "V", "B", "N", "M", ";", ":", "_", "CLEAR"],
				["SHIFT", "SPACE", "?", "\\", "Ĺ", "OK"]]
			self.nextLang = 'sk_SK'
		elif self.lang =='sk_SK':
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "ú", "+"],
				["a", "s", "d", "f", "g", "h", "j", "k", "l", "ľ", "@", "#"],
				["<", "y", "x", "c", "v", "b", "n", "m", ",", ".", "-", "CLEAR"],
				["SHIFT", "SPACE", "š", "č", "ž", "ý", "á", "í", "é", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "§", "$", "%", "&", "/", "(", ")", "=", "BACKSPACE"],
				["Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "ť", "*"],
				["A", "S", "D", "F", "G", "H", "J", "K", "L", "ň", "ď", "'"],
				["Á", "É", "Ď", "Í", "Ý", "Ó", "Ú", "Ž", "Š", "Č", "Ť", "Ň"],
				[">", "Y", "X", "C", "V", "B", "N", "M", ";", ":", "_", "CLEAR"],
				["SHIFT", "SPACE", "?", "\\", "ä", "ö", "ü", "ô", "ŕ", "ĺ", "OK"]]
			self.nextLang = 'cs_CZ'
		elif self.lang == 'cs_CZ':
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "ú", "+"],
				["a", "s", "d", "f", "g", "h", "j", "k", "l", "ů", "@", "#"],
				["<", "y", "x", "c", "v", "b", "n", "m", ",", ".", "-", "CLEAR"],
				["SHIFT", "SPACE", "ě", "š", "č", "ř", "ž", "ý", "á", "í", "é", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "§", "$", "%", "&", "/", "(", ")", "=", "BACKSPACE"],
				["Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "ť", "*"],
				["A", "S", "D", "F", "G", "H", "J", "K", "L", "ň", "ď", "'"],
				[">", "Y", "X", "C", "V", "B", "N", "M", ";", ":", "_", "CLEAR"],
				["SHIFT", "SPACE", "?", "\\", "Č", "Ř", "Š", "Ž", "Ú", "Á", "É", "OK"]]
			self.nextLang = 'uk_UA'
		elif self.lang.replace('-', '_').split('_', 1)[0].lower() == 'uk':
			# HDSatelit (a tester's request, 30.10.2026): Ukrainian keyboard, the standard layout for Ukrainian keyboards (ЙЦУКЕН),
			# with ґ, є, і, ї and the apostrophe; still 5 rows of 12 keys, like the rest.
			self.lang = 'uk_UA'
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["й", "ц", "у", "к", "е", "н", "г", "ш", "щ", "з", "х", "ї"],
				["ф", "і", "в", "а", "п", "р", "о", "л", "д", "ж", "є", "ґ"],
				["я", "ч", "с", "м", "и", "т", "ь", "б", "ю", "'", ".", "CLEAR"],
				["SHIFT", "SPACE", ",", "-", "@", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "№", ";", "%", ":", "?", "*", "(", ")", "BACKSPACE"],
				["Й", "Ц", "У", "К", "Е", "Н", "Г", "Ш", "Щ", "З", "Х", "Ї"],
				["Ф", "І", "В", "А", "П", "Р", "О", "Л", "Д", "Ж", "Є", "Ґ"],
				["Я", "Ч", "С", "М", "И", "Т", "Ь", "Б", "Ю", "'", ",", "CLEAR"],
				["SHIFT", "SPACE", "_", "/", "+", "OK"]]
			self.nextLang = 'ru_RU'
		elif self.lang.replace('-', '_').split('_', 1)[0].lower() == 'ru':
			# HDSatelit: Russian keyboard (ЙЦУКЕН), with ъ, э and ё; still 5 rows of 12 keys.
			self.lang = 'ru_RU'
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["й", "ц", "у", "к", "е", "н", "г", "ш", "щ", "з", "х", "ъ"],
				["ф", "ы", "в", "а", "п", "р", "о", "л", "д", "ж", "э", "ё"],
				["я", "ч", "с", "м", "и", "т", "ь", "б", "ю", ".", ",", "CLEAR"],
				["SHIFT", "SPACE", "-", "@", "_", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "№", ";", "%", ":", "?", "*", "(", ")", "BACKSPACE"],
				["Й", "Ц", "У", "К", "Е", "Н", "Г", "Ш", "Щ", "З", "Х", "Ъ"],
				["Ф", "Ы", "В", "А", "П", "Р", "О", "Л", "Д", "Ж", "Э", "Ё"],
				["Я", "Ч", "С", "М", "И", "Т", "Ь", "Б", "Ю", "/", "+", "CLEAR"],
				["SHIFT", "SPACE", "'", "=", "\\", "OK"]]
			self.nextLang = 'pl_PL'
		elif self.lang == 'pl_PL':
			# AS284: QWERTY z polskimi literami, male i wielkie.
			self.keys_list = [
				['EXIT', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', 'BACKSPACE'],
				['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p', '\u0105', '\u0107'],
				['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', '\u0119', '\u0142', '\u0144'],
				['z', 'x', 'c', 'v', 'b', 'n', 'm', '\xf3', '\u015b', '\u017a', '\u017c', 'CLEAR'],
				['SHIFT', 'SPACE', '@', '.', '-', '_', '/', ':', ',', 'OK'],
			]
			self.shiftkeys_list = [
				['EXIT', '!', '"', '#', '$', '%', '&', '*', '(', ')', '=', 'BACKSPACE'],
				['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P', '\u0104', '\u0106'],
				['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', '\u0118', '\u0141', '\u0143'],
				['Z', 'X', 'C', 'V', 'B', 'N', 'M', '\xd3', '\u015a', '\u0179', '\u017b', 'CLEAR'],
				['SHIFT', 'SPACE', '?', '+', '[', ']', '{', '}', '\\', 'OK'],
			]
			self.nextLang = 'ro_RO'
		elif self.lang == 'ro_RO':
			# HDSatelit: Romanian keyboard (QWERTY, with a, i, a with circumflex, s and t with comma below), still 5 rows of 12
			# keys, like the rest (the skin only has room for that much).
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "\u0103", "\u00ee"],
				["a", "s", "d", "f", "g", "h", "j", "k", "l", "\u0219", "\u021b", "\u00e2"],
				["-", "z", "x", "c", "v", "b", "n", "m", ",", ".", "@", "CLEAR"],
				["SHIFT", "SPACE", "_", "/", ":", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "#", "$", "%", "&", "'", "(", ")", "=", "BACKSPACE"],
				["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "\u0102", "\u00ce"],
				["A", "S", "D", "F", "G", "H", "J", "K", "L", "\u0218", "\u021a", "\u00c2"],
				["+", "Z", "X", "C", "V", "B", "N", "M", ";", "?", "*", "CLEAR"],
				["SHIFT", "SPACE", "<", ">", "\\", "OK"]]
			self.nextLang = 'ar_AE'
		else:
			self.keys_list = [
				["EXIT", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BACKSPACE"],
				["q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "+", "@"],
				["a", "s", "d", "f", "g", "h", "j", "k", "l", "#", "\\"],
				["<", "y", "x", "c", "v", "b", "n", "m", ",", ".", "-", "CLEAR"],
				["SHIFT", "SPACE", "OK"]]
			self.shiftkeys_list = [
				["EXIT", "!", '"', "§", "$", "%", "&", "/", "(", ")", "=", "BACKSPACE"],
				["Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "*"],
				["A", "S", "D", "F", "G", "H", "J", "K", "L", "'", "?"],
				[">", "Y", "X", "C", "V", "B", "N", "M", ";", ":", "_", "CLEAR"],
				["SHIFT", "SPACE", "OK"]]
			self.lang = 'en_EN'
			self.nextLang = 'de_DE'		
		if self.hdsNoua() and self.lang == 'uk_UA':
			for rows in (self.keys_list, self.shiftkeys_list):
				rows[-1].insert(-1, "SYMBOLS")
		if self.hdsNoua() and self.lang == 'en_EN':
			self.keys_list = [
				['`','1','2','3','4','5','6','7','8','9','0','-','=','BACKSPACE'],
				['TAB','q','w','e','r','t','y','u','i','o','p','[',']','\\'],
				['CAPS','a','s','d','f','g','h','j','k','l',';',"'",'OK'],
				['SHIFT','z','x','c','v','b','n','m',',','.','/','SHIFT'],
				['HOME','LEFT','RIGHT','END','SPACE','EXIT','LANG','CLEAR','BACKSPACE']]
			self.shiftkeys_list = [
				['~','!','@','#','$','%','^','&','*','(',')','_','+','BACKSPACE'],
				['TAB','Q','W','E','R','T','Y','U','I','O','P','{','}','|'],
				['CAPS','A','S','D','F','G','H','J','K','L',':','"','OK'],
				['SHIFT','Z','X','C','V','B','N','M','<','>','?','SHIFT'],
				['HOME','LEFT','RIGHT','END','SPACE','EXIT','LANG','CLEAR','BACKSPACE']]
		if "country" not in self:
			return  # Embedded layouts have no dialog labels.
		self["country"].setText(self.lang)
		nume = {"en_EN": _("English"), "de_DE": _("German"), "es_ES": _("Spanish"), "fi_FI": _("Finnish"),
			"sv_SE": _("Swedish"), "sk_SK": _("Slovakian"), "cs_CZ": _("Czech"), "uk_UA": _("Ukrainian"),
			"ru_RU": _("Russian"), "ro_RO": _("Romanian"), "ar_AE": _("Arabic"), "fr_FR": _("French"), "pl_PL": "Polski"}[self.lang]
		self["language"].setText(nume)
		self["locale"].setText(nume)
		self["key_yellow"].setText(nume)
		self._hdsLocale()
		self.hdsLegendaNoua()
		if hasattr(self["text"], "setRtl"):
			self["text"].setRtl(self.lang == 'ar_AE')
		self.max_key=(len(self.keys_list)-1)*self.hdsColoane()+len(self.keys_list[-1])-1

	def _grid(self, factor):
		"""Fit both axes after skin scaling, including the smaller 720p dialogs."""
		inst = getattr(self["list"], "instance", None)
		if inst is None or not hasattr(self["list"].l, "setFont"):
			return factor, None
		from enigma import eLabel, eSize
		size = inst.size()
		new = self.hdsNoua()
		columns, height = (15, 68) if new else (14, 45)
		if size.width() < columns or size.height() < 5:
			return factor, None
		factor = min(factor, (size.height() // 5 * 100 + 99) // height)
		unit = size.width() // columns
		signature = (factor, unit, new)
		if signature != getattr(self, "_gridSize", None):
			self._gridSize = signature
			content = self["list"].l
			h = height * factor // 100
			content.setItemHeight(h)
			for index, points in ((0, 32 if new else 28), (1, 21 if new else 15), (3, 14), (4, 12)):
				content.setFont(index, gFont("Regular", min(unit, max(9, points * factor // 100))))
			for index, label in ((5, _("Confirmă")), (6, _("Șterge"))):
				points = min(h // 2, unit // 2)
				width = eLabel.calculateTextSize(gFont("Regular", points), label, eSize(32767, h), True).width()
				space = max(1, 2 * unit - 14)
				if width > space:
					points = max(9, points * space // width)
				content.setFont(index, gFont("Regular", points))
		return factor, unit

	def buildVirtualKeyBoard(self, selectedKey=None):
		list = []
		# chosen size (alegeMarime) over the theme's key size (Simple theme: large keys).
		factor = getattr(self, "_factorMarime", 100) * getattr(self, "_hdsBaza", 100) // 100
		factor, unit = self._grid(factor)
		# YTN2 (0.8.0): one row of keys costs ~25 ms on ZGEMMA H8.2H (9 image searches in the theme), and each
		# arrow rebuilt all 5 rows and redrew the entire list: 330-810 ms per key. The created rows are kept while
		# the keyboard is open (key: keys, chosen key, Shift, size), and below that, only the changed rows are
		# redrawn.
		randuri = self.__dict__.setdefault("_hdsRanduri", {})
		def intrare(keys, selected, shift=False):
			cheie = (tuple(keys), selected, shift, factor, unit)
			r = randuri.get(cheie)
			if r is None:
				if unit is not None:
					r = VirtualKeyBoardEntryComponent(keys, selected, shift, factor, unit)
				elif factor == 100:
					r = VirtualKeyBoardEntryComponent(keys, selected, shift)
				else:
					r = VirtualKeyBoardEntryComponent(keys, selected, shift, marime=factor)
				randuri[cheie] = r
			return r
		if selectedKey is None:
			selectedKey = self.selectedKey
		self.k_list = self.hdsRanduri()
		# A new language may have fewer keys per row. The drawn selection and the one used for OK remain identical.
		rand, coloana = divmod(max(0, selectedKey), self.hdsColoane())
		rand = min(rand, len(self.k_list) - 1)
		self.selectedKey = rand * self.hdsColoane() + min(coloana, len(self.k_list[rand]) - 1)
		selectedKey = self.selectedKey if getattr(self, "focusTaste", True) else -1
		self.max_key = (len(self.k_list) - 1) * self.hdsColoane() + len(self.k_list[-1]) - 1
		
		for keys in self.k_list:
			list.append(intrare(keys, selectedKey if 0 <= selectedKey < self.hdsColoane() else -1, self.shiftMode))
			selectedKey -= self.hdsColoane()

		# in place only when the keys, Shift and the size are the ones of the last build (only the chosen key moved);
		# another language, Shift or size goes through setList as before
		semn = (tuple(tuple(k) for k in self.k_list), self.shiftMode, factor, unit)
		vechi = getattr(self["list"], "list", None)
		acelasi = getattr(self, "_hdsSemn", None) == semn
		self._hdsSemn = semn
		if acelasi and isinstance(vechi, type(list)) and len(vechi) == len(list) and vechi:
			for i, rand in enumerate(list):
				if vechi[i] is not rand:
					vechi[i] = rand
					self["list"].l.invalidateEntry(i)
		else:
			self["list"].setList(list)
	
	def hdsGestMouse(self, fel, x=None, y=None, **optiuni):
		"""USB and the web panel use the actual rectangles of the drawn keys."""
		if fel not in ("clic", "dublu") or self.modTastatura:
			return None
		inst = getattr(self["list"], "instance", None)
		if inst is None or x is None or y is None:
			return None
		try:
			p, size = inst.getAbsolutePosition(), inst.size()
			px, py = float(x) - p.x(), float(y) - p.y()
			if not (0 <= px < size.width() and 0 <= py < size.height()):
				return None
			h = self["list"].l.getItemSize().height()
			if h <= 0:
				return {"facut": "nimic"}
			row = int(py // h)
			rows = self["list"].list
			if row < len(rows):
				for col, (left, width) in enumerate(getattr(rows[row], "hdsTaste", ())):
					if left <= px < left + width:
						self.selectedKey = row * self.hdsColoane() + col
						self.focusTaste = True
						self.showActiveKey()
						self.okClicked()
						return {"facut": "tasta"}
		except (AttributeError, IndexError, TypeError, ValueError):
			pass
		return {"facut": "nimic"}

	def backSelected(self):
		return self.backClicked()

	def processSelect(self):
		return self.okClicked()

	def backClicked(self):
		if getattr(self, "_editText", None) is not None:
			self._campEditare().stergeInainteCursor()
			self._arataEditare()
			return
		self.text = stergeUltimaLitera(self["text"].getText())
		self["text"].setText(self.text)
			
	def okClicked(self):
		if self.modTastatura:
			return self.ok()
		list = self.hdsRanduri()
		
		selectedKey = self.selectedKey

		text = None

		for x in list:
			if selectedKey < self.hdsColoane():
				if selectedKey < len(x):
					text = x[selectedKey]
				break
			else:
				selectedKey -= self.hdsColoane()

		if text is None:
			return
		if text in ("SYMBOLS", "LETTERS"):
			return self.hdsSimboluri()
		if text not in ("EXIT", "BACKSPACE", "CLEAR", "SHIFT", "OK") and self._secretOprit():
			return

		if self.hdsNoua() and text == "SHIFT":
			return self.hdsGalben()
		if self.hdsNoua() and text in ("HOME","LEFT","RIGHT","END","LANG","TAB","CAPS"):
			if text == "LANG": return self.switchLang()
			if text == "CAPS": return self.hdsMajuscule()
			if text == "TAB": return self.scrieText("\t")
			return self.comandaText({"HOME":"inceput","LEFT":"caracter-inapoi","RIGHT":"caracter-inainte","END":"sfarsit"}[text])
		if text == "EXIT":
			return self.exit()
		
		elif text == "BACKSPACE":
			self.backClicked()
		
		elif text == "CLEAR":
			self.clearText()

		elif text == "SHIFT":
			if self.shiftMode:
				self.shiftMode = False
			else:
				self.shiftMode = True
			
			self.buildVirtualKeyBoard(self.selectedKey)
		
		elif text == "SPACE":
			self.scrieText(" ")

		elif text == "OK":
			return self.ok()
		
		else:
			self.scrieText(text)
		if text not in ("SHIFT", "EXIT", "OK", "BACKSPACE", "CLEAR") and getattr(self, "_hdsShiftOdata", False):
			self._hdsShiftOdata = False
			self.shiftMode = False
			self.buildVirtualKeyBoard()

	def clearText(self):
		self.text = ""
		self["text"].setText(self.text)
		if self._editText is not None:
			self._campEditare()
			self._arataEditare()

	def ok(self):
		self.close(self["text"].getText())

	def exit(self):
		self.close(None)

	def left(self):
		if self.hdsNoua() and not (self.modTastatura and _dinTastatura()):
			if self._sageata(): return
			return self.hdsMuta(-1,0)
		if self.modTastatura and _dinTastatura() and getattr(self, "_editText", None) is not None:
			return self.comandaText("caracter-inapoi")
		if self._sageata():
			return
		self._hdsColoana = None
		self.selectedKey -= 1
		
		if self.selectedKey == -1:
			self.selectedKey = 11
		elif self.selectedKey == 11:
			self.selectedKey = 23
		elif self.selectedKey == 23:
			self.selectedKey = 35
		elif self.selectedKey == 35:
			self.selectedKey = 47
		elif self.selectedKey == 47:
			self.selectedKey = self.max_key
		
		self.showActiveKey()

	def right(self):
		if self.hdsNoua() and not (self.modTastatura and _dinTastatura()):
			if self._sageata(): return
			return self.hdsMuta(1,0)
		if self.modTastatura and _dinTastatura() and getattr(self, "_editText", None) is not None:
			return self.comandaText("caracter-inainte")
		if self._sageata():
			return
		self._hdsColoana = None
		self.selectedKey += 1
		
		if self.selectedKey == 12:
			self.selectedKey = 0
		elif self.selectedKey == 24:
			self.selectedKey = 12
		elif self.selectedKey == 36:
			self.selectedKey = 24
		elif self.selectedKey == 48:
			self.selectedKey = 36
		elif self.selectedKey > self.max_key:
			self.selectedKey = 48
		
		self.showActiveKey()

	def up(self):
		if not self._sageata():
			self.hdsMuta(0, -1)

	def down(self):
		if not self._sageata():
			self.hdsMuta(0, 1)

	def hdsColoane(self):
		return max(len(row) for row in self.keys_list) if self.hdsNoua() else 12

	def hdsMuta(self, dx, dy):
		rows = self.hdsRanduri()
		stride = self.hdsColoane()
		r, c = divmod(self.selectedKey, stride)
		r = min(r, len(rows)-1)
		if dy:
			c, mijloc = self._hdsTastaVecina(r, min(c, len(rows[r])-1), (r+dy) % len(rows), rows)
			r = (r+dy) % len(rows)
			self._hdsColoana = (r*stride+c, mijloc)
		else:
			c = (c+dx) % len(rows[r])
			self._hdsColoana = None
		self.selectedKey = r*stride+c
		self.showActiveKey()

	def _hdsTastaVecina(self, r, c, tinta, rows):
		"""TEL2312A (Eduard 23.12.2026 20:37: from "n" DOWN went to the digits): the key of the row `tinta` that is under or over the key c of
		the row r on the screen, by the drawn rectangles, not by its number in the row (the last row has only a few keys, some of them wide).
		-> (its number, the column where UP / DOWN started): from the space UP goes back to the letter DOWN came from."""
		randuri = getattr(self["list"], "list", None) or ()
		locuri = [getattr(randuri[i], "hdsTaste", ()) if i < len(randuri) else () for i in (r, tinta)]
		if c >= len(locuri[0]) or len(locuri[1]) != len(rows[tinta]):
			return min(c, len(rows[tinta])-1), None       # nothing drawn yet
		stanga, latime = locuri[0][c]
		tinut = getattr(self, "_hdsColoana", None)
		mijloc = tinut[1] if tinut and tinut[0] == self.selectedKey and tinut[1] is not None else stanga + latime / 2.0
		return min(range(len(locuri[1])), key=lambda k: (max(locuri[1][k][0] - mijloc, mijloc - locuri[1][k][0] - locuri[1][k][1], 0),
			abs(locuri[1][k][0] + locuri[1][k][1] / 2.0 - mijloc))), mijloc

	def showActiveKey(self):
		self.buildVirtualKeyBoard(self.selectedKey)

	def inShiftKeyList(self,key):
		for KeyList in self.shiftkeys_list:
			for char in KeyList:
				if char == key:
					return True
		return False

	def keyGotAscii(self):
		# characters come only from a real keyboard (console): on-screen keys are hidden and any character
		# is typed, not just those on the on-screen keys.
		char = chr(getPrevAsciiCode())
		if char >= " " and self._secretOprit():
			return
		if not self.modTastatura:
			self.punModTastatura(True)
		if char >= " ":
			self.scrieText(char)

	def _secretOprit(self):
		from Components.HdsAsistentaControl import cereOprirePentruSecret
		return self.hdsCampSecret and cereOprirePentruSecret(self.session)


# OE-Alliance name of the screen (theme OverlayHD imports it; batch TOT, 12.11.2026).
VirtualKeyboard = VirtualKeyBoard
