# -*- coding: UTF-8 -*-
# Modificat de moneasoftware.com si hdsatelit.com, 2026
from enigma import eListboxPythonMultiContent, gFont, RT_HALIGN_CENTER, RT_VALIGN_CENTER, getPrevAsciiCode
from .Screen import Screen
from Components.Language import language
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.Label import Label
from Components.HdsTextUnicode import stergeUltimaLitera
try:
	# HDSatelit: campul de text pe un rand (cand nu mai incape, se vede coada); fara modul, eticheta obisnuita
	from Components.HdsCampText import CampText
except ImportError:
	CampText = Label
from Components.Pixmap import Pixmap
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmapAlphaTest, MultiContentEntryRectangle
from Components.SkinIcon import nativ, culoare, codBun, fontPictograme
from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
from Tools.LoadPixmap import LoadPixmap

# HDSatelit: tasta Enter a tastaturii in alte imagini; pluginurile lor le dau ca style=. Aici numai numele, ca sa se
# incarce; tastatura noastra arata Enter la fel pentru toate.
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
	"""True daca eticheta tastaturii (instanta ei din skin) se suprapune peste campul de text: dreptunghiurile se ating.
	Fara una din ele (skinul nu le are), False."""
	if antet is None or camp is None:
		return False
	a, b = antet.position(), camp.position()
	la, lb = antet.size(), camp.size()
	if la.width() <= 0 or la.height() <= 0 or lb.width() <= 0 or lb.height() <= 0:
		return False
	return a.x() < b.x() + lb.width() and b.x() < a.x() + la.width() and \
		a.y() < b.y() + lb.height() and b.y() < a.y() + la.height()


def _dinTastatura():
	"""Citeste starea nativa deja incarcata, fara import de pe disc la desenarea tastaturii."""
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
		# THM0112A: tema Simplu are aceleasi taste desenate (carduri rotunjite, tasta aleasa plina) ca tema Pro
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
	"""THM0212A: tastele temei Simplu (macheta Stitch 10-tastatura-pin): taste-card mari in culorile temei. Aspectul nou al
	tastaturii are tastele lui si ramane; Clasic, Pro si skinurile straine: False, ca pana acum."""
	if _aspectNou():
		return False
	try:
		from Components.HdsTemaTv import esteSimplu
		return esteSimplu()
	except Exception:
		return False


def _bazaSimplu():
	"""THM0212A: marimea tastelor in procente. Tema Simplu are taste de 1,5 ori cat cele desenate la Pro, la scara ecranului
	(skinul vine deja rescris la rezolutia lui, deci la 720p tastele raman cat la Pro pe 1080p, intr-o lista cat a lor);
	altfel 100, ca pana acum."""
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
		# baza: marimea tastelor in procente (_bazaSimplu; 100 = ca pana acum)
		MenuList.__init__(self, list, enableWrapAround, eListboxPythonMultiContent)
		self.l.setFont(0, gFont("Regular", (32 if _aspectNou() else 28) * baza // 100))
		self.l.setFont(3, gFont("Regular", 14 * baza // 100))
		self.l.setFont(4, gFont("Regular", 12 * baza // 100))
		self.l.setItemHeight(_inaltimeTaste() * baza // 100)
		if nativ("VirtualKeyboardNative") or _aspectNou() or _hdsProTastatura():
			# OE-Alliance: tastele desenate de tema (_tasteNative): textul mic al tastelor fara glifa si glifele
			self.l.setFont(1, gFont("Regular", (24 if _aspectNou() else 28 * 5 // 9) * baza // 100))
			# glifele incap in tasta: cel mult inaltimea ei fara spatiul din jur (VirtualKeyboardNativeGeometry)
			spatiu = _parametruTastatura("VirtualKeyboardNativeGeometry", (4, 6, 2))[0]
			self.l.setFont(2, fontPictograme("VirtualKeyboardIcons", 28 * baza // 100, max(12, 45 - 2 * int(spatiu)) * baza // 100))

# OE-Alliance: VirtualKeyboardNative=1 in tema deseneaza tastele ca dreptunghiuri in culorile temei
# (VirtualKeyboardNativeColors: fond, fond ales, chenar, text, rosu, verde, galben, albastru; VirtualKeyboardNativeGeometry:
# spatiu, raza, chenar) cu glifele din VirtualKeyboardNativeIcons (13 coduri, in ordinea de mai jos), fontul
# <alias name="VirtualKeyboardIcons"/>. Latimile si ordinea tastelor raman ale tastaturii noastre.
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


def _tasteNative(keys, selectedKey, shiftMode, latimi, marime=100):
	culori = _parametruTastatura("VirtualKeyboardNativeColors", (0x00202020, 0x00404040, 0x00ffffff, 0x00ffffff, 0x00cc4444, 0x0044cc66, 0x00ddcc44, 0x004488cc))
	if _aspectNou():
		culori = (0x00272d38, 0x00515e72, 0x00c5cfdf, 0x00ffffff, 0x00ed5555, 0x0055d477, 0x00ebd65a, 0x006aafff)
	elif _tasteSimplu():
		# tema Simplu: tastele in culorile cardurilor temei (si ale paletei alese), tasta aleasa plina in accent, ca in macheta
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
	if _tasteSimplu():
		# tema Simplu: spatiul dintre taste si colturile cresc cu tasta, ca in macheta (taste-card despartite)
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
	if _aspectNou():
		glife = {}
	sublinieri = {"EXIT": rosu, "OK": verde, "SHIFT": albastru if shiftMode else galben}
	inaltime = _inaltimeTaste() * marime // 100
	res = _RandTaste(keys)
	x = max(0, (630 * marime // 100 - sum(latimi(k) for k in keys)) // 2) if _hdsProTastatura() and not _aspectNou() else 0
	for count, key in enumerate(keys):
		latime = latimi(key)
		res.hdsTaste.append((x, latime))
		activ = selectedKey == count
		w, h = max(1, latime - spatiu * 2), max(1, inaltime - spatiu * 2)
		fondTasta = ales if activ or (key == "SHIFT" and shiftMode) else fond
		res.append(MultiContentEntryRectangle(pos=(x + spatiu, spatiu), size=(w, h), backgroundColor=fondTasta,
			backgroundColorSelected=fondTasta, borderWidth=grosime if activ else (1 if _aspectNou() else 0), borderColor=chenar, borderColorSelected=chenar, cornerRadius=raza))
		if key in sublinieri and sublinieri[key] is not None:
			res.append(MultiContentEntryRectangle(pos=(x + spatiu + raza, inaltime - spatiu - grosime * 2), size=(max(1, w - raza * 2), max(1, grosime)),
				backgroundColor=sublinieri[key], backgroundColorSelected=sublinieri[key]))
		cod = glife.get(_TASTA_GLIFA.get(key, "")) if key != "SPACE" else None
		if cod:
			eticheta, font = chr(cod), 2
		else:
			eticheta = "\u25cc" + key if len(key) == 1 and "\u064b" <= key <= "\u0652" else key
			if marime != 100 or _aspectNou() or _hdsProTastatura():
				eticheta = {"EXIT": _("Ieșire"), "BACKSPACE": _("Șterge"), "CLEAR": _("Gol"),
					"SHIFT": _("Shift"), "SPACE": _("Spațiu"), "OK": _("OK")}.get(key, eticheta)
			font = 0 if len(eticheta) <= 2 else 1
			if _aspectNou() and key in ("EXIT", "BACKSPACE", "CLEAR"):
				font = 3
		if _aspectNou():
			eticheta = {"EXIT":"Exit", "OK":"Enter", "SHIFT":"Shift", "CAPS":"Caps", "TAB":"Tab", "BACKSPACE":"Bksp", "CLEAR":"Clear", "SPACE":"Space", "HOME":"Home", "LEFT":"Left", "RIGHT":"Right", "END":"End", "LANG":"Lang"}.get(key, key)
			if key == "OK":
				font = 1
		if key == "SPACE":
			eticheta = _("Spațiu")
			if latime < 100:
				font = 4
		elif key in ("SYMBOLS", "LETTERS"):
			eticheta = _("Simboluri") if key == "SYMBOLS" else _("Litere")
			font = 3 if _aspectNou() else 4
		# textul pe toata tasta (ca in tastatura obisnuita), dreptunghiul cu spatiul din jur
		res.append(MultiContentEntryText(pos=(x, 0), size=(latime, inaltime), font=font, text=eticheta,
			flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, color=text, color_sel=text))
		x += latime
	return res

def VirtualKeyBoardEntryComponent(keys, selectedKey,shiftMode=False, marime=100):
	if _aspectNou():
		def latimeNoua(key):
			units = 1
			if len(keys) == 13 and key == "OK": units = 2
			elif len(keys) == 12 and key == "SHIFT": units = 2
			elif len(keys) == 9 and key == "SPACE": units = 6
			elif key == "SPACE": units = max(1, 14 - (len(keys)-1))
			return 70 * units * marime // 100
		return _tasteNative(keys, selectedKey, shiftMode, latimeNoua, marime)

	key_backspace = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_backspace.png"))
	key_bg = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_bg.png"))
	key_clr = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_clr.png"))
	key_esc = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_esc.png"))
	key_ok = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_ok.png"))
	key_sel = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_sel.png"))
	key_shift = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_shift.png"))
	key_shift_sel = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_shift_sel.png"))
	key_space = LoadPixmap(cached=True, path=resolveFilename(SCOPE_CURRENT_SKIN, "skin_default/vkey_space.png"))
	if marime != 100 or nativ("VirtualKeyboardNative") or _hdsProTastatura():
		poze = {"EXIT": key_esc, "BACKSPACE": key_backspace, "CLEAR": key_clr, "SHIFT": key_shift, "SPACE": key_space, "OK": key_ok}
		def latimi(key):
			if key == "SPACE" and _hdsProTastatura():
				return 450 * marime // 100
			poza = poze.get(key, key_bg)
			return (poza.size().width() if poza is not None else 45) * marime // 100
		return _tasteNative(keys, selectedKey, shiftMode, latimi, marime)
	res = _RandTaste(keys)
	
	x = 0
	count = 0
	if shiftMode:
		shiftkey_png = key_shift_sel
	else:
		shiftkey_png = key_shift
	for key in keys:
		width = None
		if key == "EXIT":
			width = key_esc.size().width()
			res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(width, 45), png=key_esc))
		elif key == "BACKSPACE":
			width = key_backspace.size().width()
			res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(width, 45), png=key_backspace))
		elif key == "CLEAR":
			width = key_clr.size().width()
			res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(width, 45), png=key_clr))
		elif key == "SHIFT":
			width = shiftkey_png.size().width()
			res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(width, 45), png=shiftkey_png))
		elif key == "SPACE":
			width = key_space.size().width()
			res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(width, 45), png=key_space))
			res.append(MultiContentEntryText(pos=(x, 0), size=(width, 45), font=4 if width < 100 else 0, text=_("Spațiu"),
				flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER))
		elif key == "OK":
			width = key_ok.size().width()
			res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(width, 45), png=key_ok))
		#elif key == "<-":
		#	res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(45, 45), png=key_left))
		#elif key == "->":
		#	res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(45, 45), png=key_right))
		
		else:
			width = key_bg.size().width()
			keyText = "\u25cc" + key if len(key) == 1 and "\u064b" <= key <= "\u0652" else key
			res.extend((
				MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(width, 45), png=key_bg),
				MultiContentEntryText(pos=(x, 0), size=(width, 45), font=4 if key == "LETTERS" else 0,
					text=_("Litere") if key == "LETTERS" else keyText, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER)
			))
		
		res.hdsTaste.append((x, width or 45))
		if selectedKey == count:
			width = key_sel.size().width()
			res.append(MultiContentEntryPixmapAlphaTest(pos=(x, 0), size=(width, 45), png=key_sel))

		if width is not None:
			x += width
		else:
			x += 45
		count += 1
	
	return res


class VirtualKeyBoard(Screen):
	hdsTastaturaEditabila = True

	def __init__(self, session, title="", text="", *extra, **optiuni):
		# HDSatelit: pluginurile altor imagini dau si maxSize, visible_width, type, currPos, allMarked, style, windowTitle; aici nu schimba
		# nimic (tastatura e aceeasi), dar nu mai opresc deschiderea. windowTitle, cand vine, e titlul ferestrei.
		Screen.__init__(self, session)
		if self.hdsNoua():
			self.skinName = ["HdsVirtualKeyBoardNou", "VirtualKeyBoard"]
		from Components.HdsAsistentaControl import campSecret
		self.hdsCampSecret = bool(optiuni.get("hdsSecret") or campSecret(eticheta=title))
		titlu = optiuni.get("windowTitle")
		self._titluFereastra = titlu
		if titlu:
			# o metoda, nu lambda: GUISkin.createGUIScreen cheama numai metodele, restul il ruleaza ca cod din skin (exec), deci
			# lambda dadea "exec() arg 1 must be a string" in jurnal si titlul nu se punea (0.7.8, RSP)
			self.onLayoutFinish.append(self._puneTitlulCerut)
		self.keys_list = []
		self.shiftkeys_list = []
		self.lang = language.getLanguage()
		self.nextLang = None
		self.shiftMode = False
		self.text = text
		self.selectedKey = 0
		# HDSatelit: cu o tastatura adevarata tastele de pe ecran nu se arata (Components/HdsTastaturaUsb.py): ramane
		# campul de text, Enter = gata, Esc = renunta, Backspace = sterge; o sageata de pe telecomanda le aduce inapoi
		self.modTastatura = False
		# locul si marimea ferestrei din skin (pozitia de dat lui move, marimea fara rama), tinute minte la prima strangere
		self.locSkin = None
		self.marimeText = 100
		self._editText = None
		self._geometrieMarime = None
		
		self["country"] = StaticText("")
		self["key_green"] = StaticText(_("Confirm"))
		self["key_red"] = StaticText(_("Șterge"))
		self["key_blue"] = StaticText("")
		self["key_yellow"] = StaticText("")
		self["language"] = Label("")
		self["locale"] = Label("")
		self["header"] = Label(title)
		self["prompt"] = Label(title)
		# HDSatelit: campul pe un rand; cand textul nu mai incape, se vede coada lui, ce scrii acum
		# (Components/HdsCampText.py)
		self["text"] = CampText(self.text)
		# THM0212A: marimea tastelor (tema Simplu: taste mari; altfel 100, ca pana acum)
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
		"""Marimea tastelor in procente (_bazaSimplu: tema Simplu cu taste mari); orice lipsa sau eroare: 100, ca pana acum."""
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
		# tastele: marimea aleasa peste marimea temei (_hdsBaza; 100 = ca pana acum)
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
		"""Titlul ferestrei dat la deschidere (windowTitle: pluginurile altor imagini, intrebarea echipei in asistenta)."""
		self.setTitle(self._titluFereastra)

	def _antetPesteCamp(self):
		"""0.7.4 (forumul 768, JAKITAKI, o tema din afara): unele teme pun eticheta („header”) chiar peste campul de text,
		ca indemn, iar textul scris se suprapunea peste ea. Cand cele doua dreptunghiuri se ating, eticheta se ascunde si
		devine titlul ferestrei (daca cine a deschis tastatura n-a dat alt titlu). In tema noastra nu se ating: nimic."""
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

	def punModTastatura(self, da):
		self.modTastatura = da
		if da:
			self["list"].hide()
		else:
			self["list"].show()
		self._potrivesteFereastra()

	def _josCamp(self):
		"""Marginea de jos a campului de text in fereastra (cu fundalul si linia lui din skin, adica elementele
		eLabel/ePixmap care stau pe aceleasi randuri cu el) plus o margine egala cu cea din stanga campului; None fara
		camp."""
		text = getattr(self["text"], "instance", None)
		if text is None:
			return None
		sus = text.position().y()
		jos = sus + text.size().height()
		stanga = text.position().x()
		elemente = [getattr(w, "instance", None) for w in getattr(self, "additionalWidgets", [])]
		elemente = [e for e in elemente if e is not None]
		for _ in range(2):      # o linie lipita sub fundalul campului se vede abia dupa ce fundalul a crescut josul
			for e in elemente:
				y = e.position().y()
				h = e.size().height()
				if y < jos and y + h > sus:
					jos = max(jos, y + h)
					stanga = min(stanga, e.position().x())
		return jos + max(stanga, 0)

	def _potrivesteFereastra(self):
		"""Fara tastele de pe ecran fereastra se strange pana sub camp: tastele si randurile de sub ele raman in afara
		ei, deci sub camp nu mai ramane loc gol, pe orice skin (marimea vine din locul campului in skin). Fereastra
		ramane pe acelasi mijloc. Cu tastele inapoi (o sageata de pe telecomanda) ia din nou locul si marimea din skin."""
		inst = getattr(self, "instance", None)
		if inst is None:
			return
		try:
			from enigma import eSize, ePoint
		except ImportError:
			return
		if self.locSkin is None:
			# move() adauga deplasarea ramei ferestrei (titlul), iar position() o da cu ea: pozitia de dat lui move()
			# pentru locul din skin se afla mutand fereastra pe locul ei si vazand unde ajunge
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
		"""In modul tastatura: True = sageata nu misca nimic (de la tastatura nu are ce misca: campul nu are cursor);
		de la telecomanda tastele de pe ecran se arata din nou."""
		if not self.modTastatura:
			return False
		if not _dinTastatura():
			self.punModTastatura(False)
		return True
	
	def _hdsNumeTemeStraine(self, title):
		"""Temele scrise pentru celelalte imagini (OE-Alliance) asaza pe tastatura si prompt, mode, locale (Label) si
		key_red, key_blue (StaticText). Fara ele tastatura temei era refuzata („component 'prompt' not found”) si sub tema
		omului se vedea tastatura noastra. Numai sub o tema straina (HdsNumeStandard), cu datele noastre: prompt = titlul,
		locale = limba tastaturii, key_red = ce face rosu aici (sterge ultima litera); mode si key_blue goale (nu avem
		suprascriere, albastrul nu face nimic)."""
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
		# Codurile scurte si cele cu cratima folosesc aceeasi asezare ca limba completa.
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
			# HDSatelit (AS114, 22.11.2026): tastatura franceza (AZERTY, cu e/a/u cu accent, c cu sedila si vocalele cu
			# circumflex); fara ea meniul in franceza pornea tastatura in engleza. Tot randuri de cel mult 12 taste.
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
			# HDSatelit (cererea unui tester, 30.10.2026): tastatura ucraineana, asezarea obisnuita a tastaturilor ucrainene
			# (ЙЦУКЕН), cu ґ, є, і, ї si apostroful; tot 5 randuri de 12 taste, ca restul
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
			# HDSatelit: tastatura ruseasca (ЙЦУКЕН), cu ъ, э si ё; tot 5 randuri de 12 taste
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
			# HDSatelit: tastatura romaneasca (QWERTY, cu a, i, a cu caciula, s si t cu virgula dedesubt), tot 5 randuri de
			# 12 taste, ca restul (skinul are loc numai pentru atat)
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

	def buildVirtualKeyBoard(self, selectedKey=None):
		list = []
		# marimea aleasa (alegeMarime) peste marimea tastelor temei (tema Simplu: taste mari)
		factor = getattr(self, "_factorMarime", 100) * getattr(self, "_hdsBaza", 100) // 100
		# YTN2 (0.8.0): un rand de taste costa ~25 ms pe ZGEMMA H8.2H (9 cautari de poze in tema), iar fiecare sageata
		# refacea toate cele 5 randuri si redesena toata lista: 330-810 ms pe tasta. Randurile facute se tin pentru cat
		# e deschisa tastatura (cheie: tastele, tasta aleasa, Shift, marimea), iar mai jos se redeseneaza numai randurile
		# schimbate
		randuri = self.__dict__.setdefault("_hdsRanduri", {})
		def intrare(keys, selected, shift=False):
			cheie = (tuple(keys), selected, shift, factor)
			r = randuri.get(cheie)
			if r is None:
				if factor == 100:
					r = VirtualKeyBoardEntryComponent(keys, selected, shift)
				else:
					r = VirtualKeyBoardEntryComponent(keys, selected, shift, marime=factor)
				randuri[cheie] = r
			return r
		if selectedKey is None:
			selectedKey = self.selectedKey
		self.k_list = self.hdsRanduri()
		# Limba noua poate avea mai putine taste pe rand. Selectia desenata si cea folosita la OK raman identice.
		rand, coloana = divmod(max(0, selectedKey), self.hdsColoane())
		rand = min(rand, len(self.k_list) - 1)
		self.selectedKey = rand * self.hdsColoane() + min(coloana, len(self.k_list[rand]) - 1)
		selectedKey = self.selectedKey
		self.max_key = (len(self.k_list) - 1) * self.hdsColoane() + len(self.k_list[-1]) - 1
		
		for keys in self.k_list:
			list.append(intrare(keys, selectedKey if 0 <= selectedKey < self.hdsColoane() else -1, self.shiftMode))
			selectedKey -= self.hdsColoane()

		# in place only when the keys, Shift and the size are the ones of the last build (only the chosen key moved);
		# another language, Shift or size goes through setList as before
		semn = (tuple(tuple(k) for k in self.k_list), self.shiftMode, factor)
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
		"""USB si panoul web folosesc chiar dreptunghiurile tastelor desenate."""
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
			self.close(None)
		
		elif text == "BACKSPACE":
			self.backClicked()
		
		elif text == "CLEAR":
			self.text = ""
			self["text"].setText(self.text)
			if self._editText is not None:
				self._campEditare()
				self._arataEditare()
		
		elif text == "SHIFT":
			if self.shiftMode:
				self.shiftMode = False
			else:
				self.shiftMode = True
			
			self.buildVirtualKeyBoard(self.selectedKey)
		
		elif text == "SPACE":
			if self._editText is None:
				self.text += " "
				self["text"].setText(self.text)
			else:
				self.scrieText(" ")
		
		elif text == "OK":
			self.close(self["text"].getText())
		
		else:
			self.scrieText(text)
		if text not in ("SHIFT", "EXIT", "OK", "BACKSPACE", "CLEAR") and getattr(self, "_hdsShiftOdata", False):
			self._hdsShiftOdata = False
			self.shiftMode = False
			self.buildVirtualKeyBoard()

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
		if self.hdsNoua() and not (self.modTastatura and _dinTastatura()):
			if self._sageata(): return
			return self.hdsMuta(0,-1)
		if self._sageata():
			return
		self.selectedKey -= 12
		
		if (self.selectedKey < 0) and (self.selectedKey > (self.max_key-60)):
			self.selectedKey += 48
		elif self.selectedKey < 0:
			self.selectedKey += 60	
		
		self.showActiveKey()

	def down(self):
		if self.hdsNoua() and not (self.modTastatura and _dinTastatura()):
			if self._sageata(): return
			return self.hdsMuta(0,1)
		if self._sageata():
			return
		self.selectedKey += 12
		
		if (self.selectedKey > self.max_key) and (self.selectedKey > 59):
			self.selectedKey -= 60
		elif self.selectedKey > self.max_key:
			self.selectedKey -= 48
		
		self.showActiveKey()

	def hdsColoane(self):
		return max(len(row) for row in self.keys_list) if self.hdsNoua() else 12

	def hdsMuta(self, dx, dy):
		rows = self.hdsRanduri()
		stride = self.hdsColoane()
		r, c = divmod(self.selectedKey, stride)
		r = min(r, len(rows)-1)
		if dy:
			r = (r+dy) % len(rows); c = min(c,len(rows[r])-1)
		else:
			c = (c+dx) % len(rows[r])
		self.selectedKey = r*stride+c
		self.showActiveKey()

	def showActiveKey(self):
		self.buildVirtualKeyBoard(self.selectedKey)

	def inShiftKeyList(self,key):
		for KeyList in self.shiftkeys_list:
			for char in KeyList:
				if char == key:
					return True
		return False

	def keyGotAscii(self):
		# caracterele vin numai de la o tastatura adevarata (consola): tastele de pe ecran se ascund si se scrie orice
		# caracter, nu numai cele care sunt pe tastele de pe ecran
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


# numele OE-Alliance al ecranului (tema OverlayHD il importa; lotul TOT, 12.11.2026)
VirtualKeyboard = VirtualKeyBoard
