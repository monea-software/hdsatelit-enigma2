# Modified by moneasoftware.com and hdsatelit.com, 2026
import importlib
import os
from .Screen import Screen
from Components.Sources.List import List
from Components.ActionMap import NumberActionMap, ActionMap
from Components.Sources.StaticText import StaticText
from Components.config import configfile
from Components.PluginComponent import plugins
from Components.config import config
from Components.SystemInfo import SystemInfo
from Components import HdsDale
from Components import HdsGrilaDerulare as GD
from Components import HdsMeniuOrdine
from Components import HdsMeniuColoane
from Components.HdsTasteRapide import sens_tasta

from Tools.Directories import resolveFilename, SCOPE_SKIN

import xml.etree.ElementTree

from Screens.Setup import Setup, getSetupTitle

try:
	from Components.HdsStareMeniu import descriereCuAnunt
except ImportError:
	def descriereCuAnunt(entryID, text):
		return text

# HDSatelit: input names via Components/HdsStareMeniu (status from state= attribute of menu.xml, whose sign is no
# longer shown); the same
#function sets the sign in the web interface. Without module, simple
# name: menu works anyway.
try:
	from Components.HdsStareMeniu import textNod as _hdsTextNod
except ImportError:
	def _hdsTextNod(nod, traducere, text=None):
		return text if text is not None else traducere(nod.get("text") or "??")
try:
	from Components.HdsStareMeniu import stare as _hdsStare, aratata as _hdsAratata
except ImportError:
	def _hdsStare(nod):
		return None

	def _hdsAratata(starea):
		return None

# HDSatelit: tile menu ("tile" layout in config.skin.layout_meniu): 3 tiles per row, with icon, name, number, and
# status label (Components/HdsDale.py: geometry, name wrapping, moving, row tuple, and its template). Each
# menu entry is a tuple with the same shape, wherever it is created (menu.xml, menuupdater, extensions):
#   (titlu_cu_semn, function, entryID, weight, titlu_simplu, status,
# glyph). List mode uses the first element, as before; tile mode uses the simple title, status (label), and
# glyph (icon= attribute from menu.xml; extensions all receive a generic icon).
HDS_COLOANE_DALE = HdsDale.COLOANE

#		<item text="TV-Mode">self.setModeTV()</item>
#		<item text="Radio-Mode">self.setModeRadio()</item>
#		<item text="File-Mode">self.setModeFile()</item>
#			<item text="Sleep Timer"></item>


# read the menu
mdom = xml.etree.ElementTree.parse(resolveFilename(SCOPE_SKIN, 'menu.xml'))


# HDSatelit: "Search in menu" is the first row on ANY menu page (main menu, Settings, any submenu), placed here in Menu.__init__
# so every new menu gets it automatically (Eduard, 13.11.2026). The row has no number: numbers count the rows
# below it, in order, in any menu: 1-9 for the first nine, 0 for the tenth, nothing after it (Components/HdsDale.py).
# 0 does not open search; in a menu with at most nine rows, 0 does nothing. Entries from menu.xml that open the same
# screen (Components/HdsCautaSetari.ID_PROPRII: the first in Settings, the one in the main menu) are skipped on
# the TV so they don't appear twice; they remain in menu.xml for the web interface and index.
ID_RAND_CAUTARE = "hds_cauta_meniu"
_ID_CAUTARE_XML = frozenset(("hds_cauta_setari", "hds_cauta_setari_principal"))


def _campCautareVizibil(config):
	# Reading the preference must not pull the index or keyboard into an ordinary menu.
	return getattr(getattr(config.usage, "hds_arata_cautare", None), "value", True)


# HDSatelit 0.7.7 (DRG, darog69, forum 789 #2379: "a short description for each menu entry, like in other images"): description
# attribute from menu.xml (a sentence, extracted for translation by po/xml2po.py), shown for the selected entry: in the list
# below entries (description source, which now exists in our skin), in tiles on the bottom row (dala_descriere, scrolls
# when it doesn't fit), in foreign skins that have the description element; on the web on the /menu page. The "Search in
# menu" row takes the description of the hds_cauta_setari entry (same screen). Until translated, a menu language other than
# Romanian does not receive the Romanian phrase (textDescriere gives "").
_DESCRIERI = {}


def descrieriMeniu(radacina=None):
	"""{entryID: description msgid} from menu.xml (a date; `radacina` for tests)."""
	if radacina is None and _DESCRIERI:
		return _DESCRIERI
	rez = {}
	for x in (radacina if radacina is not None else mdom.getroot()).iter():
		e, d = x.get("entryID"), x.get("description")
		if e and d:
			rez[e] = d
	if "restart_enigma" in rez and "restart" in rez:
		try:
			from Components.HdsPlatforma import dreamOaspete
			if dreamOaspete():
				rez["restart_enigma"] = rez["restart"]
		except ImportError:
			pass
	if "hds_cauta_setari" in rez:
		rez.setdefault(ID_RAND_CAUTARE, rez["hds_cauta_setari"])
	if radacina is None:
		_DESCRIERI.update(rez)
	return rez


def textDescriere(msgid, traducere=None, limba=None):
	"""Translated description; "" if no description or when the menu language is not Romanian and the text has no translation yet."""
	if not msgid:
		return ""
	tradus = (traducere or _)(msgid)
	if tradus and tradus != msgid:
		return tradus
	if limba is None:
		try:
			from Components.Language import language
			limba = language.getLanguage() or ""
		except Exception:
			limba = "ro"
	return msgid if str(limba).lower().startswith("ro") else ""


# menu row columns after the skin template names (Components/Converter/XmlMultiContent.py); Number and Image do not
# exist for us (glyph is our icon name, not a font character), so they remain empty.
INDEX_MENIU = {"Text": 0, "NumberText": 0}


def intrareMeniu(titlu, functie, entryID, greutate, simplu=None, stare=None, glif=None):
	"""Menu entry tuple, with the same shape for all (see above)."""
	return (titlu, functie, entryID, greutate, titlu if simplu is None else simplu, stare,
		HdsDale.glifCurat(glif) or HdsDale.GLIF_INTRARE)


def grupeazaPrincipal():
	return bool(getattr(getattr(config.usage, "hds_meniu_submeniuri", None), "value", False))


def submeniuPrincipal(nod):
	"""A single extra step toward the original action, without <id> which would require extensions."""
	import copy
	atribute = dict(nod.attrib)
	cheie = atribute.pop("submeniuPrincipal")
	atribute.pop("web", None)
	atribute.update(key=cheie, entryID=cheie, hdsSectiune=nod.get("entryID", ""))
	grup = xml.etree.ElementTree.Element("menu", atribute)
	intrare = copy.copy(nod)
	intrare.attrib = dict(nod.attrib)
	intrare.attrib.pop("submeniuPrincipal", None)
	grup.append(intrare)
	return grup


def _cuSemnAscuns(x):
	"""Entry hidden by user, shown (Show hidden or search entries): name with its sign, in list and tiles;
	function, key, and the rest remain."""
	semn = _("%s (ascunsă)")
	if semn.count("%s") != 1:
		semn = "%s (ascunsă)"
	# eighth value: entry key (HdsMeniuOrdine.cheieTuplu), taken before the name receives the sign.
	return ((semn % x[0], x[1], x[2], x[3], semn % (x[4] if len(x) > 4 else x[0])) + tuple(x[5:7]) +
		(HdsMeniuOrdine.cheieTuplu(x),))


def _glifNod(nod):
	return nod.get("pictograma")


def ecranPlugin(x):
	"""What a <plugin> opens from a foreign plugin menu (menu.xml of M3UIPTV and others made for OE-Alliance):
	system="Name" -> Plugins/SystemPlugins/Name/plugin.py, extensions="Name" -> Plugins/Extensions/Name/plugin.py;
	screen= is the screen from that file (missing: plugin name), element text is the arguments, like in <screen>. ->
	(module, screen + arguments) for runScreen, or None when it doesn't specify the plugin."""
	for atribut, dosar in (("system", "SystemPlugins"), ("extensions", "Extensions")):
		nume = (x.get(atribut) or "").strip()
		if nume:
			return ("Plugins.%s.%s.plugin" % (dosar, nume), (x.get("screen") or nume) + ", " + (x.text or ""))
	return None


def skinulAreDale():
	"""True when the skin the interface started with is HDSatelit and has the MenuDale screen; otherwise the menu remains a
	list (the menu is not allowed to look broken on any skin)."""
	try:
		import skin
		alt = getattr(skin, "altSkinActiv", None)
		if alt is not None and alt():
			return False
		return skin.lookupScreen("MenuDale", 0)[0] is not None
	except Exception:
		return False


def aspectDale():
	try:
		return config.skin.layout_meniu.value == "dale"
	except AttributeError:
		return False


def aspectColoane():
	try:
		return config.skin.layout_meniu.value == "coloane"
	except AttributeError:
		return False


def coloaneIncap():
	"""MCL1312A: do three columns fit on the current screen? Under 1280x720 (SD screens) the menu remains a list, without error."""
	try:
		from enigma import getDesktop
		s = getDesktop(0).size()
		return HdsMeniuColoane.incap(s.width(), s.height())
	except Exception:
		return True


def aspectVazut():
	"""Menu layout as seen now: tiles only when the skin has them, columns only when they fit, otherwise list."""
	if aspectDale() and skinulAreDale():
		return "dale"
	if aspectColoane() and coloaneIncap():
		return "coloane"
	return "lista"


# MCL1312A: layout names on the yellow button and in MENU (same msgids as in the "Menu layout" setting).
def _numeAspect(aspect):
	return {"lista": _("Listă"), "dale": _("Dale"), "coloane": _("Coloane")}.get(aspect, aspect)


def _pregatestePanouriMeniu(skin):
	"""Corrects the internal panel in memory, including the Pro skin from the separate package."""
	areUrmatoarea = False
	for cale, radacina in skin.dom_skins:
		if not skin.esteDinHds(cale):
			continue
		for panou in radacina.findall("screen[@name='HdsMenuBase']"):
			areTitlu = panou.find("widget[@source='meniu_semnal_titlu']") is not None
			for widget in list(panou.findall("widget")):
				if widget.get("render") != "Label":
					continue
				if widget.get("source") == "meniu_urmatoarea":
					areUrmatoarea = True
				conversii = widget.findall("convert")
				if len(conversii) != 1:
					continue
				conv = conversii[0]
				text = (conv.text or "").strip()
				if (widget.get("source") == "session.Event_Next" and
					conv.get("type") == "EventName" and text == "Name"):
					widget.set("source", "meniu_urmatoarea")
					widget.remove(conv)
					areUrmatoarea = True
				if conv.get("type") != "HdsInfo":
					continue
				if text.split(",", 1)[0] == "BoxName":
					# A full row, left-aligned, uses scrolling from eLabel.
					widget.set("noWrap", "1")
					widget.set("halign", "left")
				if not areTitlu and text.split(",", 1)[0] == "Satellite":
					# Title and satellite share the first row of the signal box.
					x, y = [int(v) for v in widget.get("position").split(",")]
					w, h = [int(v) for v in widget.get("size").split(",")]
					jumatate = w // 2
					atribute = dict(widget.attrib)
					atribute.update(source="meniu_semnal_titlu", halign="left",
						position="%d,%d" % (x, y), size="%d,%d" % (jumatate - 16, h),
						noWrap="1", foregroundColor="hdsBrandLight")
					xml.etree.ElementTree.SubElement(panou, "widget", atribute)
					widget.set("position", "%d,%d" % (x + jumatate, y))
					widget.set("size", "%d,%d" % (w - jumatate, h))
					widget.set("noWrap", "1")
					areTitlu = True
	return areUrmatoarea


def _sursaUrmatoarei(sursa):
	"""Keeps the EPG title and translation, with a message when the program is missing."""
	from Components.Converter.EventName import EventName
	from Components.Sources.Source import Source

	class Urmatoarea(EventName, Source):
		def getText(self):
			text = EventName.getText(self)
			return text if text and text.strip() else _(
				"Nu sunt informații despre emisiunea următoare.")

		def destroy(self):
			# Tile mode can close the source without having drawn the right panel.
			for sursa in getattr(self, "sources", ()):
				if self in sursa.downstream_elements:
					sursa.disconnectDownstream(self)
			Source.destroy(self)

		text = property(getText)

	urmatoarea = Urmatoarea("Name")
	urmatoarea.connect(sursa)
	return urmatoarea


class boundFunction:
	def __init__(self, fnc, *args):
		self.fnc = fnc
		self.args = args
	def __call__(self):
		self.fnc(*self.args)

class MenuUpdater:
	def __init__(self):
		self.updatedMenuItems = {}

	def addMenuItem(self, id, pos, text, module, screen, weight):
		if not self.updatedMenuAvailable(id):
			self.updatedMenuItems[id] = []
		self.updatedMenuItems[id].append([text, pos, module, screen, weight])

	def delMenuItem(self, id, pos, text, module, screen, weight):
		self.updatedMenuItems[id].remove([text, pos, module, screen, weight])

	def updatedMenuAvailable(self, id):
		return id in self.updatedMenuItems

	def getUpdatedMenu(self, id):
		return self.updatedMenuItems[id]

menuupdater = MenuUpdater()

class MenuSummary(Screen):
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="parent.title" render="Label" position="6,4" size="120,21" font="Regular;18" />
		<widget source="parent.menu" render="Label" position="6,25" size="120,21" font="Regular;16">
			<convert type="StringListSelection" />
		</widget>
		<widget source="global.CurrentTime" render="Label" position="56,46" size="82,18" font="Regular;16" >
			<convert type="ClockToText">WithSeconds</convert>
		</widget>
	</screen>"""


class MenuDaleSummary(Screen):
	"""Front display in tile mode: name of the selected tile (dala_aleasa source, changed on every move). The selected list row
	has three tiles, so StringListSelection wouldn't know which one is selected."""
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="parent.title" render="Label" position="6,4" size="120,21" font="Regular;18" />
		<widget source="parent.dala_aleasa" render="Label" position="6,25" size="120,21" font="Regular;16" />
		<widget source="global.CurrentTime" render="Label" position="56,46" size="82,18" font="Regular;16" >
			<convert type="ClockToText">WithSeconds</convert>
		</widget>
	</screen>"""


# tile images, loaded once: (path, width, height) -> pixmap or None.
_IMAGINI = {}
# measured text width: (font size, text) -> px.
_LATIMI = {}


def _dosarSkin():
	try:
		import skin
		return skin.DOSAR_HDS
	except Exception:
		return os.path.dirname(resolveFilename(SCOPE_SKIN, "HDSatelit/skin.xml"))


def _incarca(cale, latime, inaltime):
	cheie = (cale, latime, inaltime)
	if cheie in _IMAGINI:
		return _IMAGINI[cheie]
	ptr = None
	if os.path.isfile(cale):
		try:
			from enigma import getDesktop
			import skin
			ptr = skin.incarcaPixmapScalat(cale, latime, inaltime, getDesktop(0))
		except Exception as e:
			print("[Menu] imaginea %s nu s-a incarcat: %s" % (cale, e))
			ptr = None
	_IMAGINI[cheie] = ptr
	return ptr


def _culoriSkin():
	"""Skin colors (name -> 0xAARRGGBB): those from HDSatelit files (selected palette), otherwise the loaded ones."""
	rez = {}
	try:
		import skin
		for nume, v in skin.culoriHds.items():
			try:
				rez[nume] = int(v[1:], 16)
			except (TypeError, ValueError):
				pass
		if not rez:
			for nume, c in skin.colorNames.items():
				try:
					rez[nume] = int(c.argb())
				except Exception:
					pass
	except Exception as e:
		print("[Menu] culorile skinului: %s" % e)
	return rez


class _MC(object):
	"""MultiContent functions and flags, for HdsDale.template."""
	def __init__(self):
		from Components import MultiContent
		from enigma import RT_HALIGN_CENTER, RT_VALIGN_CENTER, RT_VALIGN_TOP, RT_WRAP
		self.MultiContentEntryText = MultiContent.MultiContentEntryText
		self.MultiContentEntryPixmapAlphaBlend = MultiContent.MultiContentEntryPixmapAlphaBlend
		self.MultiContentTemplateColor = MultiContent.MultiContentTemplateColor
		self.RT_HALIGN_CENTER, self.RT_VALIGN_CENTER, self.RT_VALIGN_TOP, self.RT_WRAP = (RT_HALIGN_CENTER,
			RT_VALIGN_CENTER, RT_VALIGN_TOP, RT_WRAP)


class Menu(Screen):
	_pornireInchisa = True

	ALLOW_SUSPEND = True

	def okbuttonClick(self):
		print("okbuttonClick")
		if self._modDale:
			selection = self._intrareCurenta()
		else:
			selection = self["menu"].getCurrent()
		if selection is not None:
			selection[1]()

	def _intrareCurenta(self):
		"""Currently selected entry (tuple from the flat list), in both modes."""
		if self._modDale:
			if 0 <= self._dalaAles < len(self._flatlist):
				return self._flatlist[self._dalaAles]
			return None
		return self["menu"].getCurrent()

	def execText(self, text):
		exec(text)

	def runScreen(self, arg):
		# Preparation does not execute the module: native widgets and imports remain on the UI.
		import sys
		if not arg[0] or arg[0] in sys.modules:
			return self._runScreenGata(arg)
		from Components import HdsCodPregatit
		from Components.HdsDateFundal import Citire
		if not hasattr(self, '_citireCodMeniu'):
			def citeste(nume):
				return HdsCodPregatit.pregateste(HdsCodPregatit.cereriPentru(nume), peFir=False)
			# Installs the searcher on the main thread before the worker.
			HdsCodPregatit.pregateste((), peFir=False)
			self._citireCodMeniu = Citire(citeste, self._codMeniuGata)
			self.onClose.append(self._citireCodMeniu.inchide)
		self._argCodMeniu = arg
		self._citireCodMeniu.cere(arg[0])

	def _codMeniuGata(self, date, eroare):
		if not self.execing:
			return
		self._runScreenGata(self._argCodMeniu)

	def _runScreenGata(self, arg):
		# arg[0] is the module (as string)
		# arg[1] is Screen inside this module
		#        plus possible arguments, as
		#        string (as we want to reference
		#        stuff which is just imported)
		# FIXME. somehow
		# arg[0] and arg[1] come from the image's menu.xml or from a installed plugin's menu.xml (<plugin>).
		namespace = dict(globals())
		if arg[0] != "":
			namespace.update(vars(importlib.import_module(arg[0])))
		namespace["self"] = self
		self.openDialog(*eval(arg[1], namespace))

	def nothing(self): #dummy
		pass

	def openDialog(self, *dialog):				# in every layer needed
		self.session.openWithCallback(self.menuClosed, *dialog)

	def openSetup(self, dialog):
		self.session.openWithCallback(self.menuClosed, Setup, dialog)

	def addMenu(self, destList, node):
		from Components.HdsMeniuOrdine import copieAscunsa
		if node.get("copie") and copieAscunsa(node, mdom.getroot()):
			return
		requires = node.get("requires")
		if requires:
			if requires[0] == '!':
				if SystemInfo.get(requires[1:], False):
					return
			elif not SystemInfo.get(requires, False):
				return
		MenuTitle = _hdsTextNod(node, _)
		entryID = node.get("entryID", "undefined")
		weight = node.get("weight", 50)
		# MNU1512A: submenu opens via deschideMeniu (screen built once and reused, see
		# deschideRefolosit); flushConfigOnClose is handled there, as before.
		a = boundFunction(self.deschideMeniu, node)
		#TODO add check if !empty(node.childNodes)
		destList.append(intrareMeniu(MenuTitle, a, entryID, weight, _(node.get("text") or "??"), _hdsStare(node),
			_glifNod(node)))

	def deschideMeniu(self, nod):
		"""Submenu `nod` (a <menu> entry or menu=): saves settings on close if it has flushConfigOnClose. MNU1512A:
		the already built screen is shown again (deschideRefolosit); otherwise it is built as before."""
		callback = self.menuClosedWithConfigFlush if nod.get("flushConfigOnClose") else self.menuClosed
		if deschideRefolosit(self.session, nod, callback):
			return
		self.session.openWithCallback(callback, Menu, nod)

	def hdsLaRedeschidere(self):
		"""MNU1512A: reused screen starts like a new one: cursor on the first row below "Search in menu", without
		move or sort left open (rows are rebuilt only when something has changed, see semnSubmeniu)."""
		if getattr(self, "_mutare", None) is not None:
			try:
				self._mutareIesi()
			except Exception as e:
				print("[Menu] refolosit, mutarea ramasa: %s" % e)
		# "Searching for something?" (Components/HdsCautiCeva) counts the menu entry as a new one, not as a return from a submenu.
		self._hdsCautiVazut = False
		# multiple boot: as at build, capacity is re-read (on a thread) and rows change if changed
		if getattr(self, "_pornireNoduri", None) and getattr(self, "_pornireActualizator", None) is not None:
			try:
				self._pornireInchisa = False
				self._pornireGata = False
				self._pornireActualizator(proaspat=True)
				self._pornirePregateste()
			except Exception as e:
				print("[Menu] refolosit, pornirea multipla: %s" % e)
		lista = self._flatlist
		if not lista:
			return
		i = min(self._inceputIntrari(), len(lista) - 1)
		self._alesInitial = i
		if self._modDale:
			if self._dalaGata:
				self._dalaMuta(i)
			else:
				self._dalaAles = i
		elif "menu" in self:
			self["menu"].setIndex(i)

	def close(self, *retval):
		# MNU1512A: like the prepared main menu: EXIT invalidates the reading of a screen code requested from this menu, even
		# if the object remains for another opening.
		if getattr(self, "hdsRefolosit", False) and getattr(self, "_pornireNoduri", None):
			self._pornireInchide()
		if getattr(self, "hdsRefolosit", False):
			citire = getattr(self, "_citireCodMeniu", None)
			if citire is not None:
				citire.inchide()
				if citire.inchide in self.onClose:
					self.onClose.remove(citire.inchide)
				del self._citireCodMeniu
		return Screen.close(self, *retval)

	def menuClosedWithConfigFlush(self, *res):
		getattr(configfile, "saveInBackground", configfile.save)()
		self.menuClosed(*res)

	def menuClosed(self, *res):
		if res and res[0]:
			self.close(True)

	def addItem(self, destList, node):
		from Components.HdsMeniuOrdine import copieAscunsa
		if node.get("copie") and copieAscunsa(node, mdom.getroot()):
			return
		requires = node.get("requires")
		if requires:
			if requires[0] == '!':
				if SystemInfo.get(requires[1:], False):
					return
			elif not SystemInfo.get(requires, False):
				return
		if grupeazaPrincipal() and node.get("submeniuPrincipal") and node.get("entryID") not in _ID_CAUTARE_XML:
			self.addMenu(destList, submeniuPrincipal(node))
			# The saved key for order and hiding remains that of the direct entry.
			destList[-1] += (node.get("entryID"),)
			return
		item_text = node.get("text", "")
		entryID = node.get("entryID", "undefined")
		weight = node.get("weight", 50)
		simplu = _(node.get("text") or "??")
		stare = _hdsStare(node)
		glif = _glifNod(node)
		cheie = node.get("meniu")
		if cheie:
			# HDSatelit: menu="<key>" opens the submenu with that key from menu.xml (e.g., "Scan" from Settings > Tuner & Scanning,
			# the location in the standard menu): same menu, nothing duplicated in the file.
			nod = nodMeniu(cheie)
			if nod is not None:
				destList.append(intrareMeniu(_hdsTextNod(node, _), boundFunction(self.deschideMeniu, nod), entryID, weight,
					simplu, stare, glif))
			return
		for x in node:
			if x.tag == 'screen':
				module = x.get("module")
				screen = x.get("screen")

				if screen is None:
					screen = module

				print(module, screen)
				if module:
					module = "Screens." + module
				else:
					module = ""

				# check for arguments. they will be appended to the
				# openDialog call
				args = x.text or ""
				screen += ", " + args

				destList.append(intrareMeniu(_hdsTextNod(node, _), boundFunction(self.runScreen, (module, screen)), entryID,
					weight, simplu, stare, glif))
				return
			elif x.tag == 'code':
				destList.append(intrareMeniu(_hdsTextNod(node, _), boundFunction(self.execText, x.text), entryID, weight,
					simplu, stare, glif))
				return
			elif x.tag == 'setup':
				id = x.get("id")
				if item_text == "":
					item_text = _(getSetupTitle(id))
				else:
					item_text = _(item_text)
				destList.append(intrareMeniu(_hdsTextNod(node, _, item_text), boundFunction(self.openSetup, id), entryID,
					weight, item_text, stare, glif))
				return
			elif x.tag == 'plugin':
				# HDSatelit: entries from a foreign plugin menu; without system=/extensions= it moves to the next
				# entry element (a <code> placed next to it, as the M3UIPTV patch does).
				tinta = ecranPlugin(x)
				if tinta is not None:
					destList.append(intrareMeniu(_hdsTextNod(node, _), boundFunction(self.runScreen, tinta), entryID,
						weight, simplu, stare, glif))
					return
		destList.append(intrareMeniu(item_text, self.nothing, entryID, weight, None, stare, glif))


	def __init__(self, session, parent, alegere=None):
		Screen.__init__(self, session)
		self._pornireInchisa = False
		self._pornireGata = False
		self._pornireNoduri = [x for x in parent if x.get("requires", "").lstrip("!") in
			("HdsMultiboot", "HdsKexecInstalabil")]
		if self._pornireNoduri:
			self._pornireActualizator = getattr(importlib.import_module("Components.SystemInfo"), "recitestePornireMultipla", None)
			if self._pornireActualizator is not None:
				self._pornireActualizator(proaspat=True)
				self._pornireCapacitate = tuple(SystemInfo.get(k, False) for k in ("HdsMultiboot", "HdsKexecInstalabil"))
				self.onLayoutFinish.append(self._pornirePregateste)
				self.onClose.append(self._pornireInchide)

		list = []
		self.parentNode = parent

		menuID = None
		count = 0
		for x in parent:						#walk through the actual nodelist
			if x.tag == 'item':
				item_level = int(x.get("level", 0))
				if item_level <= config.usage.setup_level.index:
					self.addItem(list, x)
					count += 1
			elif x.tag == 'menu':
				self.addMenu(list, x)
				count += 1
			elif x.tag == "id":
				menuID = x.get("val")
				count = 0

			if menuID is not None:
				# menuupdater?
				if menuupdater.updatedMenuAvailable(menuID):
					for x in menuupdater.getUpdatedMenu(menuID):
						if x[1] == count:
							# HDSatelit: the entire tuple (previously it had 3 elements, and sorting by weight would fail).
							list.append(intrareMeniu(x[0], boundFunction(self.runScreen, (x[2], x[3] + ", ")), "undefined",
								x[4], glif=HdsDale.GLIF_EXTENSIE))
							count += 1

		self._pornireRanduri = {x[2]: x for x in list if x[2] in
			{n.get("entryID", "undefined") for n in self._pornireNoduri}}
		if menuID is not None:
			# plugins
			from Components.HdsPluginuriImagine import meniuriUtilizator
			for l in meniuriUtilizator(plugins, menuID):
				# check if a plugin overrides an existing menu
				plugin_menuid = l[2]
				for x in list:
					if x[2] == plugin_menuid or HdsMeniuOrdine.cheieTuplu(x) == plugin_menuid:
						list.remove(x)
						break
				# HDSatelit: an extension receives the generic icon, even when it takes the place of one of our entries.
				list.append(intrareMeniu(l[0], boundFunction(l[1], self.session), l[2], l[3] or 50,
					glif=HdsDale.GLIF_EXTENSIE))

		# HDSatelit: tile layout only with HDSatelit skin (MenuDale screen), otherwise list.
		self._modDale = aspectDale() and skinulAreDale()
		# MCL1312A: column layout, with any skin (screen written in code), only when three columns fit on the screen.
		self._modColoane = (not self._modDale) and aspectColoane() and coloaneIncap()

		# for the skin: first try a menu_<menuID>, then Menu (in modul dale: menu_<menuID>_dale, apoi MenuDale)
		self.skinName = [ ]
		if self._modDale:
			if menuID is not None:
				self.skinName.append("menu_" + menuID + "_dale")
			self.skinName.append("MenuDale")
		if self._modColoane:
			# only column names: a skin that doesn't have MenuColoane (no current skin) takes the screen written in code
			# (self.skin, placed below), not the one-column Menu screen.
			if menuID is not None:
				self.skinName.append("menu_" + menuID + "_coloane")
			self.skinName.append("MenuColoane")
		else:
			if menuID is not None:
				self.skinName.append("menu_" + menuID)
			self.skinName.append("Menu")

		# Sort by Weight
		if not parent.get("hdsSectiune"):
			list = [x for x in list if x[2] not in _ID_CAUTARE_XML]
		list.sort(key=lambda x: int(x[3]))
		# HDSatelit: order and entries hidden by user (Components/HdsMeniuOrdine, same in web), then the search
		# row above (_listaVazuta).
		self._cheieMeniu = HdsMeniuOrdine.cheieMeniu(parent)
		self._listaToata = list
		# the entry requested at opening (search, list/tile toggle) is visible even when hidden.
		self._aratate = set([HdsMeniuOrdine.cheieIntrare(alegere)]) if alegere else set()
		list = self._listaVazuta()

		self._flatlist = list
		self.list = list
		self._dalaAles = 0
		self._dalaInceput = 0
		self._dalaGata = False
		self._dalaMut = False
		self._dalaInstanta = None
		self._alesInitial = self._indexDupaEntryID(alegere)
		if self._alesInitial is None and list:
			# cursor on the first row below search, as before: MENU, OK leads where it used to.
			self._alesInitial = min(self._inceputIntrari(), len(list) - 1)

		self._surseJos()
		self.onExecBegin.append(self._actualizeazaTasteMeniu)
		self.onExecBegin.append(self._actualizeazaCautarea)
		# A cached menu can reopen on the same row after a check or postponement.
		if self._cheieMeniu in ("mainmenu", "setup", "software_menu"):
			self.onExecBegin.append(self._puneDescrierea)
		# CAU0512A: "Searching for something?" when the user enters and exits menus without choosing anything (Components/HdsCautiCeva.py).
		self.onExecBegin.append(self._hdsCautiCevaIntrare)
		if hasattr(self, "onExecEnd"):          # `list` is a local variable here; Screen always has onExecEnd.
			self.onExecEnd.append(self._hdsCautiCevaIesire)
		self._panouMeniu()
		self.onLayoutFinish.append(self._hdsAmanaRandatorii)
		# the online radio panel in the Pro skin is not allowed to break the menu.
		try:
			from Components.HdsRadioMeniu import PanouRadioMeniu
			self._radioMeniu = PanouRadioMeniu(self)
		except Exception as e:
			print("[Menu] panoul radio: %s" % type(e).__name__)
			self._radioMeniu = None
		if self._modDale:
			if self._alesInitial is not None:
				self._dalaAles = self._alesInitial
			self._dalaSurse()
			self.onLayoutFinish.append(self._dalaPregateste)
		else:
			# column names requested by skin templates written for the OE-Alliance standard (<template> with index="Text" /
			# "NumberText"): entry title (row: intrareMeniu). With our skin it changes nothing (it has no <template>).
			self["menu"] = List(self._listaAfisata(), indexNames=INDEX_MENIU)
			if self._alesInitial is not None:
				# a method, not a lambda: GUISkin calls only methods directly (the rest goes through exec).
				self.onLayoutFinish.append(self._listaAlege)
			self.onLayoutFinish.append(self._campCautare)
			self["menu"].onSelectionChanged.append(self._puneDescrierea)
			self.onLayoutFinish.append(self._puneDescrierea)
			# Only the ends of the list; standard arrows remain for the native list.
			self["lista_circulara"] = ActionMap(["HdsMeniuCircularActions"], {
				"up": self._listaSusCircular, "down": self._listaJosCircular}, -1)
			if self._modColoane:
				self._coloanePregateste()

		actions = {
				"ok": self.okbuttonClick,
				"cancel": self.closeNonRecursive,
				"menu": self.keyOptiuni,
				"1": self.keyNumberGlobal,
				"2": self.keyNumberGlobal,
				"3": self.keyNumberGlobal,
				"4": self.keyNumberGlobal,
				"5": self.keyNumberGlobal,
				"6": self.keyNumberGlobal,
				"7": self.keyNumberGlobal,
				"8": self.keyNumberGlobal,
				"9": self.keyNumberGlobal,
				"0": self.keyNumberGlobal,
				# Optional shortcuts, disabled at installation; actions are permanently in MENU.
				"cautare": self.keyCautaSetari,
				"yellow": self.keyGalben,
			}
		contexte = ["OkCancelActions", "MenuActions", "NumberActions", "HdsCautareActions", "ColorActions"]
		self["actions"] = NumberActionMap(contexte, actions)
		if self._modDale:
			# arrows before the list (which would take them with its priority, 0): moving in the grid belongs to the menu.
			self["dala_sageti"] = ActionMap(["DirectionActions"], {
				"left": self._dalaStanga, "right": self._dalaDreapta, "up": self._dalaSus, "down": self._dalaJos,
				"leftRepeated": self._dalaStanga, "rightRepeated": self._dalaDreapta,
				"upRepeated": self._dalaSus, "downRepeated": self._dalaJos,
				# button release: nothing to do (otherwise the log writes "unknown action").
				"leftUp": self.nothing, "rightUp": self.nothing, "upUp": self.nothing, "downUp": self.nothing}, -1)
		# HDSatelit (MNA): move mode with arrows (MENU > Move "X" with arrows; OK saves, EXIT cancels). The map is disabled
		# by default and starts only for the duration of the move, when other menu maps stop; it has priority over the
		# tile map (-1, before the native list, ListboxActions with 0) and takes all its context actions (a missing action
		# would pass to the list, which would move the cursor without entry). CH+/CH- take the entry to the ends.
		self._mutare = None
		self["mutare"] = ActionMap(["OkCancelActions", "DirectionActions", "ListboxActions", "MenuActions"], {
			"ok": self.mutareGata, "cancel": self.mutareRenunta, "menu": self.nothing,
			"up": self._mutareSus, "down": self._mutareJos, "left": self._mutareStanga, "right": self._mutareDreapta,
			"upRepeated": self._mutareSus, "downRepeated": self._mutareJos,
			"leftRepeated": self._mutareStanga, "rightRepeated": self._mutareDreapta,
			"leftUp": self.nothing, "rightUp": self.nothing, "upUp": self.nothing, "downUp": self.nothing,
			"moveUp": self._mutareSus, "moveDown": self._mutareJos,
			"pageUp": self._mutareInceput, "moveTop": self._mutareInceput,
			"pageDown": self._mutareSfarsit, "moveEnd": self._mutareSfarsit}, -1)
		self["mutare"].setEnabled(False)
		if self._modColoane:
			# MCL1312A: left / right between levels (mirrored in Arabic), before the native list (which would do page up /
			# down); up / down remain for the list.
			self["coloane_sageti"] = ActionMap(["DirectionActions"], {
				"left": self._coloaneStanga, "right": self._coloaneDreapta,
				"leftRepeated": self.nothing, "rightRepeated": self.nothing,
				"leftUp": self.nothing, "rightUp": self.nothing}, -1)
		self["sortare_culori"] = ActionMap(["ColorActions"], {
			"red": self._sortareFabrica, "green": self.mutareGata,
			"yellow": self._sortareAscunde, "blue": self.nothing}, -2)
		self["sortare_culori"].setEnabled(False)

		a = parent.get("title", "") or None
		a = a and _(a)
		if a is None:
			a = _(parent.get("text", ""))
		self["title"] = StaticText(a)
		# foreign skins (standard menu names): colored button texts (empty: our menu doesn't use them)
		# and selected entry picture (hidden); only under a skin other than HD Satelit.
		from Components.HdsNumeStandard import adauga
		from Components.Pixmap import Pixmap
		for tasta in ("key_red", "key_green", "key_yellow", "key_blue"):
			adauga(self, tasta, StaticText)
		adauga(self, "menuimage", Pixmap, ascuns=True)
		# and named elements of the menu_mainmenu screen from foreign skins (Premium-FHD: <widget name="red">,
		# <widget name="description"> and <widget source="description">): empty, our menu has no descriptions and colored buttons;
		# Label, so the same name works both as name= and as source= (skin.py: source= on a screen element).
		from Components.Label import Label
		# description: also in our skin (0.7.7, description of the selected entry; HdsMenuBase shows it below the list, with its
		# line): there the source (StaticText, source=); under a foreign skin Label, so the same name works both as name= and as
		# source= (skin.py binds source= to a screen element only under a foreign skin).
		if "description" not in self:
			from Components.HdsNumeStandard import temaStraina
			self["description"] = Label("") if temaStraina() else StaticText("")
		for nume in ("red", "green", "yellow", "blue"):
			adauga(self, nume, lambda: Label(""))
		self.menu_title = a
		# and window title (Title source): skins draw it in the top bar, and without it the bar remains empty.
		self.setTitle(a)

	def hdsJosOcupat(self):
		"""TST2312A (Components/HdsSagetiButoane.py): while an entry is moved with the arrows, DOWN moves it, it does not go to the buttons"""
		return getattr(self, "_mutare", None) is not None

	def _pornirePregateste(self):
		if self._pornireInchisa:
			return
		from enigma import eTimer
		ceas = getattr(self, "_pornireCeas", None)
		if ceas is not None:
			ceas.stop()
		self._pornireCeas = eTimer()
		self._pornireCeas.callback.append(self._pornireVerifica)
		self._pornireCeas.start(100, True)

	def _pornireVerifica(self):
		if self._pornireInchisa or self._pornireGata:
			return
		if self._pornireActualizator(False):
			self._pornireCeas.start(100, True)
			return
		self._pornireGata = True
		capacitate = tuple(SystemInfo.get(k, False) for k in ("HdsMultiboot", "HdsKexecInstalabil"))
		if capacitate == self._pornireCapacitate:
			return
		vecheCapacitate, self._pornireCapacitate = self._pornireCapacitate, capacitate
		ales = self._intrareCurenta()
		cheie = HdsMeniuOrdine.cheieTuplu(ales) if ales else None
		schimbate = {k for k, vechi, nou in zip(("HdsMultiboot", "HdsKexecInstalabil"), vecheCapacitate,
			capacitate) if vechi != nou}
		noduri = [x for x in self._pornireNoduri if x.get("requires", "").lstrip("!") in schimbate]
		# Keep a plugin's replacement for an XML entry, if it supplied one.
		inlocuite = {x[2] for x in self._listaToata if x[2] not in self._pornireRanduri or
			x != self._pornireRanduri[x[2]]}
		noduri = [x for x in noduri if x.get("entryID", "undefined") not in inlocuite]
		ids = {x.get("entryID", "undefined") for x in noduri}
		lista = [x for x in self._listaToata if x[2] not in ids]
		for nod in noduri:
			if nod.tag == "menu":
				self.addMenu(lista, nod)
			else:
				self.addItem(lista, nod)
		lista.sort(key=lambda x: int(x[3]))
		if lista != self._listaToata:
			self._listaToata = lista
			if ales and self._flatlist and ales == self._flatlist[0]:
				self._puneLista(self._listaVazuta(), 0)
			else:
				self._refaLista(cheie)

	def _pornireInchide(self):
		self._pornireInchisa = True
		ceas = getattr(self, "_pornireCeas", None)
		if ceas is not None:
			ceas.stop()

	def _listaAlege(self):
		self["menu"].setIndex(self._alesInitial)

	def _listaCirculara(self, pas):
		if getattr(self, "_mutare", None) is not None:
			return 0
		try:
			pornit = config.usage.hds_meniu_circular.value
		except AttributeError:
			return 0
		if not pornit:
			return 0
		lista = self["menu"]
		n, i = len(lista.list), lista.index
		if n > 1 and ((pas < 0 and i == 0) or (pas > 0 and i == n - 1)):
			lista.index = n - 1 if pas < 0 else 0
			return 1
		return 0

	def _listaSusCircular(self):
		return self._listaCirculara(-1)

	def _listaJosCircular(self):
		return self._listaCirculara(1)

	def descriereAleasa(self):
		"""Description of the currently selected entry (list or tiles), translated; "" when it has none."""
		try:
			x = self._intrareCurenta()
		except Exception:
			x = None
		if not x or len(x) < 3:
			return ""
		cheie = HdsMeniuOrdine.cheieTuplu(x)
		text = textDescriere(descrieriMeniu().get(cheie, ""))
		return descriereCuAnunt(cheie, text)

	def _puneDescrierea(self, *argumente):
		text = (_("UP/DOWN: choose. LEFT/RIGHT: move. YELLOW: show/hide. RED: defaults. GREEN: save. EXIT: cancel.")
			if (getattr(self, "_mutare", None) or {}).get("sortare") else self.descriereAleasa())
		for nume in ("description", "dala_descriere"):
			if nume in self:
				try:
					self[nume].setText(text)
				except Exception as e:
					print("[Menu] descrierea: %s" % e)

	def _panouMeniu(self):
		self["meniu_semnal_titlu"] = StaticText(_("Semnal / tuner"))
		self["meniu_urmatoarea"] = StaticText(_(
			"Nu sunt informații despre emisiunea următoare."))
		try:
			import skin
			if not _pregatestePanouriMeniu(skin):
				return
			self["meniu_urmatoarea"] = _sursaUrmatoarei(self.session.screen["Event_Next"])
		except Exception as e:
			print("[Menu] panoul emisiunii urmatoare: %s" % type(e).__name__)

	def _indexDupaEntryID(self, entryID):
		if entryID is None:
			return None
		for i, x in enumerate(self._flatlist):
			if x[2] == entryID or HdsMeniuOrdine.cheieTuplu(x) == entryID:
				return i
		return None

	# ------------------------------------------------------------ order and hiding (HdsMeniuOrdine).
	def _inceputIntrari(self):
		return int(bool(self._flatlist and self._flatlist[0][2] == ID_RAND_CAUTARE))

	def _arataCautarea(self):
		if not _campCautareVizibil(config) or self.parentNode.get("hdsSectiune") in _ID_CAUTARE_XML:
			return False
		try:
			return self._cheieMeniu != "mainmenu" or bool(config.usage.hds_cautare_principal.value)
		except AttributeError:
			return True

	def _actualizeazaCautarea(self):
		if getattr(self, "_mutare", None) is not None or bool(self._inceputIntrari()) == self._arataCautarea():
			return
		curent = self._intrareCurenta()
		cheie = HdsMeniuOrdine.cheieTuplu(curent) if curent and curent[2] != ID_RAND_CAUTARE else None
		if self._modColoane:
			self._coloaneCache.clear()
			self._coloaneUrmNod = False
		self._refaLista(cheie)

	def _cifreAfisate(self):
		"""Numbers are a display choice; absence of the key preserves old behavior, and buttons remain active."""
		try:
			return bool(config.usage.hds_cifre_meniu.value)
		except (AttributeError, KeyError):
			return True

	def _cifreExtinse(self):
		return HdsDale.cifreExtinse(len(self._flatlist) - self._inceputIntrari())

	def _cifraIntrare(self, i):
		inceput = self._inceputIntrari()
		return HdsDale.cifraIntrare(i - inceput, len(self._flatlist) - inceput)

	def _listaAfisata(self):
		# In the list with at most nine rows, numbers are not drawn (as before). With the tenth row, numbers are written in
		# front of the names so it's clear that 0 opens it. The "Do not hide numbers" setting, not the shortcuts.
		if not self._cifreAfisate() or not self._cifreExtinse():
			rez = self._flatlist
		else:
			rez = []
			for i, x in enumerate(self._flatlist):
				cifra = self._cifraIntrare(i)
				rez.append((("%s  %s" % (cifra, x[0])) if cifra is not None else x[0],) + x[1:])
		if getattr(self, "_modColoane", False):
			rez = [self._randColoana(x) for x in rez]
		if hasattr(self, "_lupa"):
			# Native template skips None cells. Keep indices 0..8 intact for menu actions.
			rez = [tuple(x) + (None,) * (9 - len(x)) + ((x[0] + "…", self._lupa, "")
				if x[2] == ID_RAND_CAUTARE else (None, None, None)) for x in rez]
		return rez

	def _campCautare(self):
		"""Draw the search field inside the scrolling row, keeping the native hit target."""
		if not getattr(self["menu"], "downstream_elements", None):
			return
		conv = self._dalaConvertor()
		if conv is None or not conv.template.get("template") or hasattr(self, "_lupa"):
			return
		from enigma import RT_VALIGN_CENTER, RT_HALIGN_LEFT, RT_HALIGN_RIGHT
		from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmapAlphaBlend
		w = conv.content.getItemSize().width()
		h = conv.template["itemHeight"]
		if not isinstance(h, int) or w < 4*h:
			return
		w -= h // 3
		gap, icon = max(2, h // 14), h // 2
		rtl = self._coloaneRtlSigur()
		self._lupa = _incarca(os.path.join(_dosarSkin(), "meniu", "alb", "cauta.png"), icon, icon)
		# Cover the ordinary row with a field only where column 9 has a prompt.
		base = dict(font=0, flags=RT_VALIGN_CENTER | (RT_HALIGN_RIGHT if rtl else RT_HALIGN_LEFT),
			color=0xE2EDFF, color_sel=0xFFFFFF, backcolor=0x142946, backcolor_sel=0x2353A3)
		entries = [
			MultiContentEntryText(pos=(0, gap), size=(w, h - 2*gap), text=11, border_width=max(1, h//30),
				border_color=0x84BCFA, **base),
			MultiContentEntryText(pos=(gap if rtl else h, gap*2), size=(w - h - gap*2, h - gap*4), text=9, **base),
			MultiContentEntryPixmapAlphaBlend(pos=(w - (h+icon)//2 if rtl else (h-icon)//2, (h-icon)//2),
				size=(icon, icon), png=10)]
		conv.template["template"] = list(conv.template["template"]) + entries
		conv._templateApplied = False
		conv.setTemplate()
		i = self["menu"].getIndex()
		self["menu"].list = self._listaAfisata()
		self["menu"].setIndex(i or 0)

	def _listaVazuta(self):
		"""Rows on screen: search row, then entries in user order, without hidden ones (or with their sign,
		when shown: "Show hidden entries" or chosen from search)."""
		try:
			vazute, semne = HdsMeniuOrdine.aplica(self._cheieMeniu, self._listaToata, aratate=self._aratate)
		except Exception as e:
			print("[Menu] ordinea omului: %s" % e)
			vazute, semne = self._listaToata, [False] * len(self._listaToata)
		list = [_cuSemnAscuns(x) if ascunsa else x for x, ascunsa in zip(vazute, semne)]
		# "Search in menu", first row (see ID_RAND_CAUTARE).
		if self._arataCautarea():
			list.insert(0, intrareMeniu(_("Caută în meniu"), self.cautaSetari, ID_RAND_CAUTARE, 0, glif="cauta"))
		return list

	def _refaLista(self, cheie=None):
		"""Rows again, in place (after a move, a hide, Show hidden entries, Factory order), with the cursor
		on the `cheie` entry (or on the first row below search)."""
		lista = self._listaVazuta()
		inceput = int(bool(lista and lista[0][2] == ID_RAND_CAUTARE))
		i = min(inceput, max(0, len(lista) - 1))
		if cheie is not None:
			for k in range(inceput, len(lista)):
				if HdsMeniuOrdine.cheieTuplu(lista[k]) == cheie:
					i = k
					break
		self._puneLista(lista, i)

	def _puneLista(self, lista, i):
		"""`lista` rows on screen, with cursor on row i (list or tiles: numbers, window, name)."""
		self._flatlist = self.list = lista
		# in move mode, numbers open nothing: the bottom line remains that of the move (_mutareTexte).
		mut = getattr(self, "_mutare", None) is not None
		self["dala_t_cifre"].setText("" if mut else ("0-9" if self._cifreExtinse() else "1-9"))
		if self._modDale:
			if not self._dalaGata:
				self._dalaAles = i
				return
			self._dalaIntrari = [self._dalaDescriere(k, x) for k, x in enumerate(lista)]
			self._dalaAles = i
			self._dalaInceput = HdsDale.fereastra(i // HdsDale.COLOANE, self._dalaInceput, HdsDale.randuri(len(lista)))
			self._dalaRefa()
		else:
			self["menu"].list = self._listaAfisata()
			self["menu"].setIndex(i)

	def _cheiVazute(self):
		return [HdsMeniuOrdine.cheieTuplu(x) for x in self._flatlist[self._inceputIntrari():]]

	def _optiuniOrdine(self):
		"""MENU rows for the selected entry: move, hide or show, then those for the whole menu."""
		rez = []
		# getCurrent gives False without drawn list (a foreign skin without it): nothing selected.
		curent = self._intrareCurenta() or None
		chei = self._cheiVazute()
		cheie = HdsMeniuOrdine.cheieTuplu(curent) if curent is not None and curent[2] != ID_RAND_CAUTARE else None
		if cheie is not None and cheie in chei:
			# name without the "(hidden)" sign: from the unchanged entry.
			original = [x for x in self._listaToata if HdsMeniuOrdine.cheieTuplu(x) == cheie]
			x = original[0] if original else curent
			nume = x[4] if len(x) > 4 else x[0]
			i = chei.index(cheie)
			# 0.8.0 FX3: with Sortare automata A-Z the order is the alphabet, so there is nothing to move
			az = HdsMeniuOrdine.sortareAZ()
			if HdsMeniuOrdine.sortareRapida() and not az:
				rez.append((_("Sorting"), boundFunction(self.pornesteSortarea, cheie)))
			if len(chei) > 1 and not az:
				# MNA: move with arrows, first; steps below remain (they work even without the move map).
				rez.append((_("Mută „%s” cu săgețile") % nume, boundFunction(self.pornesteMutarea, cheie)))
			if i > 0 and not az:
				rez.append((_("Mută mai sus „%s”") % nume, boundFunction(self.mutaIntrarea, cheie, -1)))
			if i < len(chei) - 1 and not az:
				rez.append((_("Mută mai jos „%s”") % nume, boundFunction(self.mutaIntrarea, cheie, 1)))
			if i > 1 and not az:
				rez.append((_("Mută la început"), boundFunction(self.mutaIntrarea, cheie, -len(chei))))
			if i < len(chei) - 2 and not az:
				rez.append((_("Mută la sfârșit"), boundFunction(self.mutaIntrarea, cheie, len(chei))))
			if cheie in HdsMeniuOrdine.ascunse(self._cheieMeniu):
				rez.append((_("Arată din nou „%s”") % nume, boundFunction(self.ascundeIntrarea, cheie, False)))
			else:
				rez.append((_("Ascunde „%s”") % nume, boundFunction(self.ascundeIntrarea, cheie, True)))
		toate = [HdsMeniuOrdine.cheieTuplu(x) for x in self._listaToata]
		n = HdsMeniuOrdine.nrAscunse(self._cheieMeniu, toate)
		if HdsMeniuOrdine.aratAscunse():
			rez.append((_("Nu mai arăta intrările ascunse"), self.comutaAscunse))
		elif n:
			rez.append((_("Arată intrările ascunse (%d)") % n, self.comutaAscunse))
		if HdsMeniuOrdine.personalizat(self._cheieMeniu):
			rez.append((_("Ordinea din fabrică a acestui meniu"), self.ordineaDinFabrica))
		if HdsMeniuOrdine.setari() is not None:
			rez.append((_("Sortare automată A-Z: %s") % (_("Da") if HdsMeniuOrdine.sortareAZ() else _("Nu")),
				self.comutaSortareAZ))
		return rez

	def comutaSortareAZ(self):
		curent = self._intrareCurenta() or None
		if HdsMeniuOrdine.seteazaSortareAZ(not HdsMeniuOrdine.sortareAZ()):
			self._refaLista(HdsMeniuOrdine.cheieTuplu(curent) if curent is not None else None)

	def mutaIntrarea(self, cheie, pas):
		if HdsMeniuOrdine.muta(self._cheieMeniu, self._cheiVazute(), cheie, pas) is not None:
			self._refaLista(cheie)

	def ascundeIntrarea(self, cheie, da=True):
		chei = self._cheiVazute()
		if not HdsMeniuOrdine.ascunde(self._cheieMeniu, cheie, da):
			return
		if not da:
			self._aratate.discard(cheie)
			self._refaLista(cheie)
			return
		# cursor on the neighbor after (or before, at the end); with hidden entries shown, it stays on it.
		vecina = cheie
		if not HdsMeniuOrdine.aratAscunse() and cheie in chei:
			i = chei.index(cheie)
			rest = chei[i + 1:] + chei[:i][::-1]
			vecina = rest[0] if rest else None
		self._aratate.discard(cheie)
		self._refaLista(vecina)

	def comutaAscunse(self):
		curent = self._intrareCurenta() or None
		HdsMeniuOrdine.comutaAratAscunse()
		self._refaLista(HdsMeniuOrdine.cheieTuplu(curent) if curent is not None else None)

	def ordineaDinFabrica(self):
		curent = self._intrareCurenta() or None
		HdsMeniuOrdine.fabrica(self._cheieMeniu)
		self._aratate.clear()
		self._refaLista(HdsMeniuOrdine.cheieTuplu(curent) if curent is not None else None)

	# ------------------------------------------------------------ move mode with arrows (MNA).
	def pornesteSortarea(self, cheie):
		if not HdsMeniuOrdine.sortareRapida() or HdsMeniuOrdine.sortareAZ() or self._mutare is not None:
			return False
		toate = [HdsMeniuOrdine.cheieTuplu(x) for x in self._listaToata]
		if cheie not in toate or HdsMeniuOrdine.setari() is None:
			return False
		randuri, _semne = HdsMeniuOrdine.aplica(self._cheieMeniu, self._listaToata, aratate=toate)
		self._mutare = {"cheie": cheie, "randuri": randuri, "schimbat": False, "sortare": True,
			"ascunse": HdsMeniuOrdine.ascunse(self._cheieMeniu), "fabrica": False,
			"baza": (HdsMeniuOrdine.ordine(self._cheieMeniu), HdsMeniuOrdine.ascunse(self._cheieMeniu))}
		self["mutare"].setEnabled(True)
		self["sortare_culori"].setEnabled(True)
		self["actions"].setEnabled(False)
		if self._modDale:
			self["dala_sageti"].setEnabled(False)
		if self._modColoane:
			self["coloane_sageti"].setEnabled(False)
		self._mutareTexte()
		self._mutareArata()
		return True

	def _sortareAlege(self, pas):
		m = self._mutare
		chei = [HdsMeniuOrdine.cheieTuplu(x) for x in m["randuri"]]
		i = max(0, min(len(chei) - 1, chei.index(m["cheie"]) + pas))
		m["cheie"] = chei[i]
		self._mutareArata()

	def _sortareAscunde(self):
		m = self._mutare
		if not m or not m.get("sortare"):
			return
		m["ascunse"].symmetric_difference_update((m["cheie"],))
		m["schimbat"], m["fabrica"] = True, False
		self._mutareArata()

	def _sortareFabrica(self):
		m = self._mutare
		if not m or not m.get("sortare"):
			return
		m["randuri"], m["ascunse"] = list(self._listaToata), set()
		m["schimbat"], m["fabrica"] = True, True
		self._mutareArata()

	def pornesteMutarea(self, cheie):
		"""MENU > Move "X" with arrows: arrows move the entry in place, OK saves the order (a single write), EXIT leaves it
		as it was. Without settings (order cannot be saved) it doesn't start."""
		randuri = list(self._flatlist[self._inceputIntrari():])
		chei = [HdsMeniuOrdine.cheieTuplu(x) for x in randuri]
		if self._mutare is not None or cheie not in chei or len(chei) < 2 or HdsMeniuOrdine.setari() is None:
			return False
		original = [x for x in self._listaToata if HdsMeniuOrdine.cheieTuplu(x) == cheie]
		x = original[0] if original else randuri[chei.index(cheie)]
		self._mutare = {"cheie": cheie, "randuri": randuri, "schimbat": False}
		self["mutare"].setEnabled(True)
		self["actions"].setEnabled(False)
		if self._modDale:
			self["dala_sageti"].setEnabled(False)
		if self._modColoane:
			self["coloane_sageti"].setEnabled(False)
		self._mutareTexte(x[4] if len(x) > 4 else x[0])
		self._mutareArata()
		return True

	def _mutareArata(self):
		m = self._mutare
		semn = _("%s (se mută)")
		if semn.count("%s") != 1:
			semn = "%s (se mută)"
		inceput = self._inceputIntrari()
		lista = list(self._flatlist[:inceput])
		ales = inceput
		for k, x in enumerate(m["randuri"]):
			if m.get("sortare") and HdsMeniuOrdine.cheieTuplu(x) in m["ascunse"]:
				x = _cuSemnAscuns(x)
			if HdsMeniuOrdine.cheieTuplu(x) == m["cheie"]:
				# name with the move sign; eighth value keeps the key (like _cuSemnAscuns).
				x = (semn % x[0], x[1], x[2], x[3], semn % (x[4] if len(x) > 4 else x[0])) + tuple(x[5:7]) + \
					(HdsMeniuOrdine.cheieTuplu(x),)
				ales = k + inceput
			lista.append(x)
		self._puneLista(lista, ales)
		self._puneDescrierea()

	def _mutareTexte(self, nume=None):
		"""Title and bottom line: in mode, what buttons do now; after, the usual ones (_surseJos)."""
		mut = self._mutare is not None
		titlu = (_("Mută „%s” cu săgețile") % nume) if mut else self.menu_title
		sortare = bool((self._mutare or {}).get("sortare"))
		if sortare:
			titlu = _("Sorting")
		for culoare, text in (("red", _("Defaults")), ("green", _("Save")), ("yellow", _("Show/hide"))):
			for sursa in (culoare, "key_" + culoare):
				if sursa in self:
					self[sursa].setText(text if sortare else "")
		try:
			self.setTitle(titlu)
			self["title"].setText(titlu)
		except Exception as e:
			print("[Menu] titlul mutarii: %s" % e)
		self["dala_ok"].setText(_("Gata") if mut else _("Deschide"))
		self["dala_exit"].setText(_("Renunță") if mut else _("Înapoi"))
		self["dala_t_cifre"].setText("" if mut else ("0-9" if self._cifreExtinse() else "1-9"))
		self["dala_cifre"].setText("" if mut else _("Direct"))
		if mut:
			for nume_sursa in ("dala_t_text", "dala_text", "dala_galben"):
				self[nume_sursa].setText("")
		else:
			self._actualizeazaTasteMeniu()

	def _mutarePas(self, pas):
		m = self._mutare
		if m is None:
			return
		randuri = m["randuri"]
		chei = [HdsMeniuOrdine.cheieTuplu(x) for x in randuri]
		if m["cheie"] not in chei:
			return
		i = chei.index(m["cheie"])
		# between rows below "Search in menu" (which remains first).
		j = max(0, min(len(randuri) - 1, i + pas))
		if i == j:
			return
		randuri.insert(j, randuri.pop(i))
		m["schimbat"] = True
		if m.get("sortare"):
			m["fabrica"] = False
		self._mutareArata()

	def _mutareSus(self):
		pas = -HdsDale.COLOANE if self._modDale else -1
		if (self._mutare or {}).get("sortare"):
			self._sortareAlege(-1)
		else:
			self._mutarePas(pas)

	def _mutareJos(self):
		pas = HdsDale.COLOANE if self._modDale else 1
		if (self._mutare or {}).get("sortare"):
			self._sortareAlege(1)
		else:
			self._mutarePas(pas)

	def _mutareStanga(self):
		self._mutarePas(-1)

	def _mutareDreapta(self):
		self._mutarePas(1)

	def _mutareInceput(self):
		if self._mutare is not None:
			if self._mutare.get("sortare"):
				self._sortareAlege(-len(self._mutare["randuri"]))
			else:
				self._mutarePas(-len(self._mutare["randuri"]))

	def _mutareSfarsit(self):
		if self._mutare is not None:
			if self._mutare.get("sortare"):
				self._sortareAlege(len(self._mutare["randuri"]))
			else:
				self._mutarePas(len(self._mutare["randuri"]))

	def mutareGata(self):
		m = self._mutare
		if m is None:
			return
		if m["schimbat"]:
			chei = [HdsMeniuOrdine.cheieTuplu(x) for x in m["randuri"]]
			if m.get("sortare"):
				if not HdsMeniuOrdine.salveazaAranjarea(self._cheieMeniu, chei, m["ascunse"], m["baza"], m["fabrica"]):
					from Screens.MessageBox import MessageBox
					self.session.open(MessageBox, _("Menu changes could not be saved. The settings may have changed elsewhere. Cancel and open Sorting again."), type=MessageBox.TYPE_ERROR)
					return
				self._aratate.difference_update(m["ascunse"])
			else:
				HdsMeniuOrdine.salveazaOrdinea(self._cheieMeniu, chei)
		self._mutareIesi()

	def mutareRenunta(self):
		self._mutareIesi()

	def _mutareIesi(self):
		"""Exit mode: maps back, usual texts and rows from the saved order (at EXIT, the previous one), with
		cursor on the moved entry."""
		m = self._mutare
		if m is None:
			return
		self._mutare = None
		self["mutare"].setEnabled(False)
		self["sortare_culori"].setEnabled(False)
		self["actions"].setEnabled(True)
		if self._modDale:
			self["dala_sageti"].setEnabled(True)
		if self._modColoane:
			self["coloane_sageti"].setEnabled(True)
		self._mutareTexte()
		self._refaLista(m["cheie"])

	def alegeIntrarea(self, entryID):
		"""Cursor on the entry with the given entryID (Search settings, list/tile toggle), in both modes. A
		hidden entry, searched, is shown in this menu (with its sign) so it can be opened."""
		i = self._indexDupaEntryID(entryID)
		if i is None and entryID:
			cheie = HdsMeniuOrdine.cheieIntrare(entryID)
			if any(x[2] == entryID for x in self._listaToata):
				self._aratate.add(cheie)
				self._refaLista(cheie)
				i = self._indexDupaEntryID(entryID)
		if i is None:
			return False
		if self._modDale:
			if self._dalaGata:
				self._dalaMuta(i)
			else:
				self._dalaAles = i
		else:
			self["menu"].setIndex(i)
		return True

	def _surseJos(self):
		"""Bottom line, in both modes (HdsMenuDaleJos or HdsMenuListaJos panel from skin): button names are not translated;
		hints follow the currently chosen shortcuts."""
		self["dala_t_ok"] = StaticText("OK")
		try:
			from Components.HdsControlere import semn_iesire
			self["dala_t_exit"] = StaticText(semn_iesire())
		except Exception:
			self["dala_t_exit"] = StaticText("EXIT")
		self["dala_t_cifre"] = StaticText("0-9" if self._cifreExtinse() else "1-9")
		self["dala_t_text"] = StaticText("")
		self["dala_ok"] = StaticText(_("Deschide"))
		self["dala_exit"] = StaticText(_("Înapoi"))
		self["dala_cifre"] = StaticText(_("Direct"))
		self["dala_text"] = StaticText("")
		self["dala_galben"] = StaticText("")
		self._actualizeazaTasteMeniu()

	def _actualizeazaTasteMeniu(self):
		"""Upon returning from settings, drawn buttons have the same meaning as the action map."""
		if getattr(self, "_mutare", None) is not None:
			return
		cauta = sens_tasta("menu", "text", config=config) == "search_settings"
		aspect = sens_tasta("menu", "yellow", config=config) == "toggle_layout"
		self["dala_t_text"].setText("TEXT" if cauta else "MENU")
		self["dala_text"].setText(_("Caută") if cauta else _("Opțiuni"))
		self["dala_galben"].setText(_numeAspect(self._aspectUrmator()) if aspect and self._aspectUrmator() != self._aspectAcum()
			else "")

	def _aspectAcum(self):
		return "dale" if self._modDale else ("coloane" if getattr(self, "_modColoane", False) else "lista")

	def _aspectUrmator(self):
		"""Layout given by the yellow button here (MCL1312A: list -> tiles -> columns -> list)."""
		return HdsMeniuColoane.urmatorul(self._aspectAcum(), dale=skinulAreDale(), coloane=coloaneIncap())

	# ------------------------------------------------------------ column mode (MCL1312A).
	def _coloanePregateste(self):
		"""Columns: parents (from the Menu screen below, otherwise from menu.xml), submenu preview, and screen
		written in code for their layout (a skin with the MenuColoane screen has its own)."""
		self._coloaneRtl = HdsMeniuColoane.esteRtl(HdsMeniuColoane.limbaActuala())
		self._coloaneCache = {}
		self._coloaneStramosi = self._stramosiDinEcran()
		if self._coloaneStramosi is None:
			self._coloaneStramosi = self._stramosiDinXml()
		self._coloaneAsezare = HdsMeniuColoane.asezare(len(self._coloaneStramosi), True)
		self.skin = HdsMeniuColoane.ecran(self._coloaneAsezare, self._coloaneRtl,
			HdsMeniuColoane.esteAraba(HdsMeniuColoane.limbaActuala()))
		self._coloaneUrmNod = False
		nr = 0
		for fel, k in self._coloaneAsezare:
			if fel == "p":
				col = self._coloaneStramosi[k]
				self["coloana_p%d" % nr] = List(col["randuri"])
				self["titlu_p%d" % nr] = StaticText(col["titlu"])
				nr += 1
		self["coloana_urm"] = List([])
		self["titlu_urm"] = StaticText("")
		self["titlu_curent"] = StaticText("")
		self["ruta"] = StaticText("")
		self["menu"].onSelectionChanged.append(self._coloanaUrmatoare)
		self.onLayoutFinish.append(self._coloaneAsaza)

	def _coloaneAsaza(self):
		"""When laying out the screen: selected row of each parent (path to here), title, and preview."""
		nr = 0
		for fel, k in self._coloaneAsezare:
			if fel == "p":
				try:
					self["coloana_p%d" % nr].setIndex(self._coloaneStramosi[k]["ales"])
				except Exception as e:
					print("[Menu] coloana parintelui: %s" % e)
				nr += 1
		self["titlu_curent"].setText(self.menu_title or "")
		self["ruta"].setText(HdsMeniuColoane.cale([c["titlu"] for c in self._coloaneStramosi] + [self.menu_title]))
		self._coloaneFaraTaste()
		self._coloanaUrmatoare()

	def _coloaneFaraTaste(self):
		"""Parent columns and preview are for viewing only: their lists don't take up / down / page (UPC1312A, like for Abu
		Omar). Buttons remain for the current list even when a skin with its MenuColoane screen writes them in another order."""
		nume = ["coloana_urm"] + ["coloana_p%d" % i for i in range(sum(1 for fel, _k in self._coloaneAsezare if fel == "p"))]
		for n in nume:
			for c in getattr(self[n], "downstream_elements", ()):
				for r in getattr(c, "downstream_elements", ()):
					inst = getattr(r, "instance", None)
					if inst is not None and hasattr(inst, "allowNativeKeys"):
						inst.allowNativeKeys(False)

	def _nodSubmeniu(self, x):
		"""<menu> node that entry x opens, or None (a setting, a screen, a command, search)."""
		f = x[1] if x and len(x) > 1 else None
		if not isinstance(f, boundFunction):
			return None
		if getattr(f.fnc, "__func__", None) is Menu.deschideMeniu and f.args:
			return f.args[0]
		if len(f.args) >= 3 and isinstance(f.args[1], type) and issubclass(f.args[1], Menu):
			return f.args[2]
		return None

	def _randColoana(self, x):
		"""Current list row: entry tuple with its key on 7 (HdsMeniuOrdine.cheieTuplu gives the same) and submenu
		arrow on 8."""
		x = tuple(x)
		if len(x) < 7:
			x = x + (None,) * (7 - len(x))
		if len(x) < 8:
			x = x + (HdsMeniuOrdine.cheieTuplu(x),)
		return x[:8] + ((HdsMeniuColoane.sageata(self._coloaneRtlSigur()) if self._nodSubmeniu(x) is not None else ""),) + x[9:]

	def _coloaneRtlSigur(self):
		rtl = getattr(self, "_coloaneRtl", None)
		if rtl is None:
			rtl = self._coloaneRtl = HdsMeniuColoane.esteRtl(HdsMeniuColoane.limbaActuala())
		return rtl

	def _coloanaProprie(self):
		"""Column of this menu, as seen by a submenu opened from it: title, name and arrows, selected row."""
		try:
			ales = self["menu"].getIndex() or 0
		except Exception:
			ales = 0
		randuri = [(x[0], x[8] if len(x) > 8 else "") for x in self["menu"].list]
		return {"titlu": self.menu_title or "", "randuri": randuri, "ales": ales}

	def _stramosiDinEcran(self):
		"""Parents from the Menu screen (in columns) from which this was opened, or None when not opened from one."""
		sesiune = self.session
		candidati = []
		stiva = getattr(sesiune, "dialog_stack", None) or []
		if stiva:
			candidati.append(stiva[-1][0])
		candidati.append(getattr(sesiune, "current_dialog", None))
		for p in candidati:
			if p is None or p is self or not isinstance(p, Menu) or not getattr(p, "_modColoane", False):
				continue
			try:
				if p._nodSubmeniu(p._intrareCurenta()) is self.parentNode:
					return list(p._coloaneStramosi) + [p._coloanaProprie()]
			except Exception as e:
				print("[Menu] coloanele parintelui: %s" % e)
		return None

	def _stramosiDinXml(self):
		"""Parents from menu.xml (menu opened from search or after yellow button): name from file, without extensions."""
		rez = []
		parinti = _parinti()
		copil = self.parentNode
		nod = parinti.get(copil)
		while nod is not None and nod.tag == "menu":
			randuri, noduri = self._randuriNod(nod)
			ales = 0
			for i, n in enumerate(noduri):
				if n is copil:
					ales = i
					break
			rez.insert(0, {"titlu": _titluNod(nod), "randuri": randuri, "ales": ales})
			copil, nod = nod, parinti.get(nod)
		return rez

	def _randuriNod(self, nod):
		"""(rows (name, arrow), submenu nodes or None) of the `nod` menu, from menu.xml, in order and
		without entries hidden by user; for preview and parents from file. Once per node."""
		cheie = id(nod)
		if cheie in self._coloaneCache:
			return self._coloaneCache[cheie]
		nivel = config.usage.setup_level.index
		intrari = []
		for x in nod:
			if x.tag not in ("item", "menu"):
				continue
			req = x.get("requires")
			if req and (SystemInfo.get(req[1:], False) if req[0] == "!" else not SystemInfo.get(req, False)):
				continue
			if x.tag == "item" and int(x.get("level", 0)) > nivel:
				continue
			if x.get("entryID") in _ID_CAUTARE_XML and not nod.get("hdsSectiune"):
				continue
			copil = None
			if x.tag == "menu":
				copil = x
			elif x.get("meniu"):
				copil = nodMeniu(x.get("meniu"))
			text = x.get("text") or ""
			if not text and x.find("setup") is not None:
				text = getSetupTitle(x.find("setup").get("id"))
			intrari.append(intrareMeniu(_(text) if text else "??", copil, x.get("entryID", "undefined"), x.get("weight", 50)))
		intrari.sort(key=lambda t: int(t[3]))
		try:
			intrari, _semne = HdsMeniuOrdine.aplica(HdsMeniuOrdine.cheieMeniu(nod), intrari)
		except Exception as e:
			print("[Menu] ordinea coloanei: %s" % e)
		s = HdsMeniuColoane.sageata(self._coloaneRtlSigur())
		randuri = [(t[0], s if t[1] is not None else "") for t in intrari]
		noduri = [t[1] for t in intrari]
		if _campCautareVizibil(config) and HdsMeniuOrdine.cheieMeniu(nod) != "mainmenu" and nod.get("hdsSectiune") not in _ID_CAUTARE_XML:
			randuri.insert(0, (_("Caută în meniu"), ""))
			noduri.insert(0, None)
		self._coloaneCache[cheie] = (randuri, noduri)
		return randuri, noduri

	def _coloanaUrmatoare(self):
		"""Preview: in the free column next to it, the submenu of the selected entry (empty for a setting or screen).
		The list changes only when the submenu changes, so up / down remains fast."""
		if not any(fel == "u" for fel, _k in self._coloaneAsezare):
			return
		x = self._intrareCurenta() or None
		nod = self._nodSubmeniu(x) if x is not None else None
		if nod is self._coloaneUrmNod:
			return
		self._coloaneUrmNod = nod
		if nod is None:
			self["coloana_urm"].list = []
			self["titlu_urm"].setText("")
			return
		randuri, _noduri = self._randuriNod(nod)
		self["coloana_urm"].list = randuri
		self["titlu_urm"].setText(_titluNod(nod))

	def _coloaneInapoi(self):
		"""One level back (like EXIT), only from a submenu; from the main menu it closes nothing."""
		if self._coloaneStramosi:
			self.closeNonRecursive()

	def _coloaneInainte(self):
		"""Enter the chosen submenu (as OK); it does nothing on a setting or screen: those are opened with OK."""
		x = self._intrareCurenta() or None
		if x is not None and self._nodSubmeniu(x) is not None:
			self.okbuttonClick()

	def _coloaneStanga(self):
		if self._coloaneRtl:
			self._coloaneInainte()
		else:
			self._coloaneInapoi()

	def _coloaneDreapta(self):
		if self._coloaneRtl:
			self._coloaneInapoi()
		else:
			self._coloaneInainte()

	# ------------------------------------------------------------ tile mode
	def _dalaSurse(self):
		from Components.Label import Label
		from Components.Pixmap import Pixmap
		from Components.Slider import Slider
		self["menu"] = List([])
		self["dala_aleasa"] = StaticText("")
		self["dala_cale"] = Label("")
		self["dala_pozitie"] = StaticText("")
		self["dala_sus"] = StaticText("")
		self["dala_jos"] = StaticText("")
		self["dala_sageata_sus"] = Pixmap()
		self["dala_sageata_jos"] = Pixmap()
		self["dala_bara"] = Slider(0, 1)
		self["dala_masura"] = Label("")
		self["dala_descriere"] = StaticText("")
		self._textLucru = _("ÎN LUCRU")
		self._textNetestat = _("NETESTAT")

	def _dalaPregateste(self):
		"""Screen layout: measurement, template (text size, language, screen scale), rows."""
		try:
			import skin
			procent = skin.getFontScalePercent()
			scara = HdsDale.Scara.din(getattr(skin, "_scaraHds", [None])[0])
		except Exception:
			procent, scara = 100, HdsDale.Scara()
		self._dalaGeom = g = HdsDale.geometrie(procent)
		self._dalaScara = scara
		self._dalaCulori = HdsDale.culoriDale(_culoriSkin())
		self._dalaDosar = _dosarSkin()
		self._dalaFonduri = {}
		w, h = HdsDale.marimeFond(g, scara)
		for stare in HdsDale.STARI_FOND:
			cale = os.path.join(self._dalaDosar, "meniu", "dala", "%s-%d.png" % (stare, g["procent_fond"]))
			self._dalaFonduri[stare] = _incarca(cale, w, h)
		latimi = (HdsDale.latimeEticheta(self._dalaLatime(self._textLucru, g["eticheta_font"]), g),
			HdsDale.latimeEticheta(self._dalaLatime(self._textNetestat, g["eticheta_font"]), g))
		self._dalaPuneSablon(latimi)
		self._dalaIntrari = [self._dalaDescriere(i, x) for i, x in enumerate(self._flatlist)]
		self._dalaCale()
		self._dalaSageti()
		try:
			self["dala_masura"].hide()
		except Exception:
			pass
		self["menu"].onSelectionChanged.append(self._dalaSelectieLista)
		# the selected row does not look different (the chosen tile comes from the tuple): moving it does not redraw anything
		self._dalaInstanta = None
		for r in self.renderer:
			inst = getattr(r, "instance", None)
			if hasattr(inst, "entryPartChanged"):
				self._dalaInstanta = inst
				inst.setRedrawOnSelection(False)
				break
		n = len(self._flatlist)
		self._dalaAles = max(0, min(self._dalaAles, n - 1))
		self._dalaInceput = HdsDale.fereastra(self._dalaAles // HdsDale.COLOANE, 0, HdsDale.randuri(n))
		self._dalaGata = True
		self._dalaRefa()

	def _dalaLatime(self, text, marime):
		"""The width of a text on a row, with the tile font at `marime` px (hidden label dala_masura)."""
		cheie = (marime, text)
		if cheie in _LATIMI:
			return _LATIMI[cheie]
		w = 0
		try:
			from enigma import gFont
			eticheta = self["dala_masura"].instance
			eticheta.setFont(gFont(HdsDale.FONT_DALA, int(marime)))
			eticheta.setText(text)
			w = int(eticheta.calculateSize().width())
		except Exception:
			w = 0
		if w <= 0 and text:
			# without measurement (skin without label): wide, so the name does not go out of the tile
			w = len(text) * int(marime) * 62 // 100
		_LATIMI[cheie] = w
		return w

	def _dalaConvertor(self):
		for el in self["menu"].downstream_elements:
			if hasattr(el, "template") and hasattr(el, "setTemplate") and getattr(el, "content", None) is not None:
				return el
		return None

	def _dalaPuneSablon(self, latimi):
		"""The tile template made here (geometry at text size and labels as their text) put in place of the one from the skin;
		if not possible, the one from the skin remains (100 %), which uses the same places from the tuple."""
		try:
			from enigma import gFont
			conv = self._dalaConvertor()
			if conv is None:
				print("[Menu] dale: lista nu are TemplatedMultiContent, ramane sablonul din skin")
				return False
			g, s = self._dalaGeom, self._dalaScara
			sablon = HdsDale.sablon(g, latimi, _MC(), s)
			fonturi = [gFont(f, m) for f, m in HdsDale.fonturi(g, s)]
			h = s.h(HdsDale.INALTIME_RAND)
			conv.template = {"template": sablon, "itemHeight": h, "fonts": fonturi}
			for i, f in enumerate(fonturi):
				conv.content.setFont(i, f)
			conv.content.setTemplate(sablon)
			conv.content.setItemHeight(h)
			return True
		except Exception as e:
			print("[Menu] dale: sablonul nu s-a pus: %s" % e)
			return False

	def _dalaDescriere(self, i, x):
		"""What does not change on move for entry i: the broken name, if it fits, the digit, the status, the icon."""
		g = self._dalaGeom
		simplu = x[4] if len(x) > 4 else x[0]
		# the "UNTESTED" / "IN PROGRESS" tile label only for the shown statuses (Components/HdsStareMeniu.py: none)
		stare = _hdsAratata(x[5] if len(x) > 5 else None)
		glif = (x[6] if len(x) > 6 else None) or HdsDale.GLIF_INTRARE
		maxim = g["nume_l"] - HdsDale.REZERVA_NUME
		randuri, incape = HdsDale.rupeNume(simplu, lambda t: self._dalaLatime(t, g["nume_font"]), maxim)
		# the digits count the rows under "Search in menu" (row 0, without digit)
		return {"simplu": simplu, "rupt": "\n".join(randuri), "incape": incape, "stare": stare, "glif": glif,
			"cifra": self._cifraIntrare(i) if self._cifreAfisate() else None}

	def _dalaPictograma(self, glif, aleasa):
		g, s = self._dalaGeom, self._dalaScara
		culoare = HdsDale.culoarePictograma(aleasa, self._dalaCulori["luminos"])
		p = g["pictograma"]
		w, h = s.l(p), s.h(p)
		cale = os.path.join(self._dalaDosar, "meniu", culoare, glif + ".png")
		ptr = _incarca(cale, w, h)
		if ptr is None and glif != HdsDale.GLIF_INTRARE:
			ptr = _incarca(os.path.join(self._dalaDosar, "meniu", culoare, HdsDale.GLIF_INTRARE + ".png"), w, h)
		return ptr

	def _dalaDala(self, i, aleasa):
		d = self._dalaIntrari[i]
		c = self._dalaCulori
		fond = self._dalaFonduri.get("aleasa" if aleasa else "normala")
		peUnRand = aleasa and not d["incape"]
		return {
			"fond": fond,
			"plat": "" if fond is None else None,
			"plat_fond": c["marca"] if aleasa else c["cartonas"],
			"plat_chenar": c["marca_deschis"] if aleasa else c["cartonas"],
			"pictograma": self._dalaPictograma(d["glif"], aleasa),
			"nume": None if peUnRand else d["rupt"],
			"nume_rand": d["simplu"] if peUnRand else None,
			"culoare_nume": c["nume_ales"] if aleasa else c["nume"],
			"cifra": d["cifra"],
			"culoare_cifra": c["cifra_aleasa"] if aleasa else c["cifra"],
			"fond_cifra": c["cifra_aleasa_fond"] if aleasa else c["cifra_fond"],
			"eticheta_lucru": self._textLucru if d["stare"] == "in-lucru" else None,
			"eticheta_netestat": self._textNetestat if d["stare"] == "netestat" else None,
		}

	def _construiesteRandDala(self, rand):
		"""The tuple of row `rand` (from the whole grid) with the currently chosen tile."""
		n = len(self._flatlist)
		inceput = rand * HdsDale.COLOANE
		dale = [self._dalaDala(i, i == self._dalaAles) for i in range(inceput, min(n, inceput + HdsDale.COLOANE))]
		afisaj = self._dalaAles if inceput <= self._dalaAles < inceput + HdsDale.COLOANE else inceput
		nume = self._dalaIntrari[afisaj]["simplu"] if afisaj < n else ""
		return HdsDale.tupluRand(dale, self._dalaCulori, nume)

	def _dalaRanduriVazute(self):
		total = HdsDale.randuri(len(self._flatlist))
		sfarsit = min(total, self._dalaInceput + HdsDale.RANDURI_VIZIBILE)
		return [self._construiesteRandDala(r) for r in range(self._dalaInceput, sfarsit)]

	def _dalaRefa(self):
		"""All rows seen again (at opening and when the window moves)."""
		self._dalaMut = True
		try:
			self["menu"].list = self._dalaRanduriVazute()
			self["menu"].index = self._dalaAles // HdsDale.COLOANE - self._dalaInceput
		finally:
			self._dalaMut = False
		self._dalaStare()

	def _dalaMuta(self, nou):
		n = len(self._flatlist)
		if not self._dalaGata or not n or nou is None:
			return
		nou = max(0, min(int(nou), n - 1))
		vechi = self._dalaAles
		self._dalaAles = nou
		inceput = HdsDale.fereastra(nou // HdsDale.COLOANE, self._dalaInceput, HdsDale.randuri(n))
		if inceput != self._dalaInceput:
			self._dalaInceput = inceput
			self._dalaRefa()
			return
		self._dalaMut = True
		try:
			randuri = sorted(set((vechi // HdsDale.COLOANE, nou // HdsDale.COLOANE)))
			lista = self["menu"].list
			for r in randuri:
				k = r - self._dalaInceput
				if 0 <= k < len(lista):
					lista[k] = self._construiesteRandDala(r)
			self["menu"].index = nou // HdsDale.COLOANE - self._dalaInceput
		finally:
			self._dalaMut = False
		self._dalaRedeseneaza(vechi)
		self._dalaRedeseneaza(nou)
		self._dalaStare()

	def hdsGestMouse(self, fel, x=None, y=None, **optiuni):
		if self._modDale and self._dalaGata and fel == "rotita":
			pasi = max(-12, min(12, int(optiuni.get("pasi") or 0)))
			self._dalaMuta(max(0, min(len(self._flatlist) - 1, self._dalaAles + pasi)))
			return {"facut": "derulare", "ecran": type(self).__name__, "rand": self._dalaAles}
		if not self._modDale or not self._dalaGata or fel not in ("clic", "dublu"):
			return None
		from Components.HdsMouseEcran import punctInWidget
		p = punctInWidget(self._dalaInstanta and self["menu"] or None, x, y)
		# List source has instance in renderer, not directly on component.
		if p is None and self._dalaInstanta is not None:
			inst = self._dalaInstanta
			pos, marime = inst.getAbsolutePosition(), inst.size()
			if inst.isVisible() and x is not None and y is not None and pos.x() <= x < pos.x() + marime.width() and pos.y() <= y < pos.y() + marime.height():
				p = (x - pos.x(), y - pos.y(), marime.width(), marime.height())
		if p is None:
			return None
		rez = {"facut": "nimic", "ecran": type(self).__name__}
		px, py = p[:2]
		s = self._dalaScara
		rand = py // max(1, s.h(HdsDale.INALTIME_RAND))
		for c, stanga in enumerate(HdsDale.DALE_X):
			if s.x(stanga) <= px < s.x(stanga) + s.l(HdsDale.LATIME_DALA):
				i = (self._dalaInceput + rand) * HdsDale.COLOANE + c
				if i < len(self._flatlist):
					self._dalaMuta(i)
					self.okbuttonClick()
					rez.update(facut="ok", rand=i)
				break
		return rez

	def _dalaRedeseneaza(self, i):
		"""Only tile i is redrawn (with the surrounding glow), not the whole row: the other two have not changed."""
		n = HdsDale.COLOANE
		k = i // n - self._dalaInceput
		inst = self._dalaInstanta
		if inst is None:
			self["menu"].entry_changed(k)
			return
		g, s = self._dalaGeom, self._dalaScara
		st = g["stralucire"]
		inst.entryPartChanged(k, s.x(HdsDale.DALE_X[i % n] - st), s.l(HdsDale.LATIME_DALA + 2 * st))

	def _dalaSelectieLista(self):
		"""The list moved by itself (Page +/-, CH +/-): same column on the row chosen by it."""
		if self._dalaMut or not self._dalaGata:
			return
		idx = self["menu"].index
		if idx is None:
			return
		rand = self._dalaInceput + idx
		nou = min(rand * HdsDale.COLOANE + self._dalaAles % HdsDale.COLOANE, len(self._flatlist) - 1)
		if nou != self._dalaAles:
			self._dalaMuta(nou)

	def _dalaStanga(self):
		self._dalaMuta(HdsDale.stanga(self._dalaAles, len(self._flatlist)))

	def _dalaDreapta(self):
		self._dalaMuta(HdsDale.dreapta(self._dalaAles, len(self._flatlist)))

	def _dalaSus(self):
		self._dalaMuta(HdsDale.sus(self._dalaAles, len(self._flatlist)))

	def _dalaJos(self):
		self._dalaMuta(HdsDale.jos(self._dalaAles, len(self._flatlist)))

	def _dalaStare(self):
		"""The name of the chosen tile (front display), position, rows hidden above and below, position bar."""
		n = len(self._flatlist)
		total = HdsDale.randuri(n)
		if 0 <= self._dalaAles < n:
			self["dala_aleasa"].setText(self._dalaIntrari[self._dalaAles]["simplu"])
		self._puneDescrierea()
		vizibile = HdsDale.RANDURI_VIZIBILE
		s = GD.stare(total, vizibile, self._dalaInceput)
		multe, sus, jos = s["multe"], s["sus"], s["jos"]
		self["dala_pozitie"].setText(_("Poziția %d din %d") % (self._dalaAles + 1, n) if multe else "")
		self["dala_sus"].setText(_("Rânduri mai sus: %d") % sus if sus else "")
		self["dala_jos"].setText(_("Rânduri mai jos: %d") % jos if jos else "")
		for nume, vizibil in (("dala_sageata_sus", sus), ("dala_sageata_jos", jos), ("dala_bara", multe)):
			try:
				if vizibil:
					self[nume].show()
				else:
					self[nume].hide()
			except Exception:
				pass
		bara = getattr(self["dala_bara"], "instance", None)
		if multe and bara is not None:
			try:
				GD.puneBara(bara, s)
			except Exception as e:
				print("[Menu] bara de pozitie: %s" % e)

	def _dalaSageti(self):
		"""Scroll arrows in the palette color (light on dark palettes, dark on light ones)."""
		culoare = HdsDale.culoarePictograma(False, self._dalaCulori["luminos"])
		for nume, fisier in (("dala_sageata_sus", "sageata-sus"), ("dala_sageata_jos", "sageata-jos")):
			inst = getattr(self[nume], "instance", None)
			if inst is None:
				continue
			try:
				s = inst.size()
				ptr = _incarca(os.path.join(self._dalaDosar, "meniu", culoare, fisier + ".png"), s.width(), s.height())
				if ptr is not None:
					inst.setPixmap(ptr)
			except Exception as e:
				print("[Menu] sageata %s: %s" % (fisier, e))

	def _dalaRenderer(self, sursa):
		for r in self.renderer:
			if getattr(r, "source", None) is sursa:
				return r
		return None

	def _dalaCale(self):
		"""Menu path in submenus ("Main menu › Settings"), next to the title, from the parents' titles."""
		cale = caleMeniu(self.parentNode)
		eticheta = getattr(self["dala_cale"], "instance", None)
		if len(cale) < 2 or eticheta is None:
			try:
				self["dala_cale"].hide()
			except Exception:
				pass
			return
		titlu = self._dalaRenderer(self["Title"])
		ti = getattr(titlu, "instance", None) if titlu is not None else None
		if ti is None:
			return
		try:
			from enigma import ePoint, eSize
			masura = self["dala_masura"].instance
			masura.setFont(ti.getFont())
			masura.setText(self.menu_title or "")
			lt = int(masura.calculateSize().width())
			p, s = ti.position(), ti.size()
			x = p.x() + lt + self._dalaScara.l(20)
			latime = p.x() + s.width() - x
			if latime < self._dalaScara.l(120):
				self["dala_cale"].hide()
				return
			# full path, or without the current menu (it is already the title) when it does not fit; otherwise it scrolls
			masura.setFont(eticheta.getFont())
			text = " › ".join(cale)
			masura.setText(text)
			if int(masura.calculateSize().width()) > latime and len(cale) > 2:
				text = " › ".join(cale[:-1])
			self["dala_cale"].setText(text)
			ps = eticheta.position()
			eticheta.move(ePoint(x, ps.y()))
			eticheta.resize(eSize(latime, eticheta.size().height()))
		except Exception as e:
			print("[Menu] calea meniului: %s" % e)

	# ------------------------------------------------------------ keys
	def keyNumberGlobal(self, number):
		print("menu keyNumber:", number)
		# 0 does not reach the search row, nor its screen field.
		if number == 0 and not self._cifreExtinse():
			return 0
		inceput = self._inceputIntrari()
		i = HdsDale.dupaCifra(number, len(self._flatlist) - inceput)
		if i is None:
			return
		if self._modDale:
			# the digit targets the entry from the flat list (as in list mode), not the row from the grid
			self._dalaMuta(i + inceput)
			self.okbuttonClick()
			return
		self["menu"].setIndex(i + inceput)
		self.okbuttonClick()

	def keyGalben(self):
		if sens_tasta("menu", "yellow", config=config) == "toggle_layout":
			self.comutaAspect()

	def comutaAspect(self):
		"""List -> tiles -> columns -> list in place. The same menu opens again with the next form and with the same
		chosen entry; when it closes, this one also closes with the same result (EXIT back one level, MENU the whole menu)."""
		if not self._modDale and not skinulAreDale() and not coloaneIncap():
			return
		try:
			from Components import HdsSkinuri
			HdsSkinuri.comutaAspect()
			getattr(configfile, "saveInBackground", configfile.save)()
		except Exception as e:
			print("[Menu] aspectul meniului nu s-a schimbat: %s" % e)
			return
		curent = self._intrareCurenta()
		self.session.openWithCallback(self._dupaComutare, self.__class__, self.parentNode, curent and curent[2])

	def _dupaComutare(self, *rezultat):
		self.close(*rezultat)

	def keyCautaSetari(self):
		if sens_tasta("menu", "text", config=config) == "search_settings":
			self.cautaSetari()

	def keyOptiuni(self):
		"""Screen actions remain accessible with optional shortcuts turned off."""
		from Screens.ChoiceBox import ChoiceBox
		lista = [(_("Caută în meniu"), self.cautaSetari), (_("Aspectul meniului") + ": " + _numeAspect(self._aspectUrmator()),
			self.comutaAspect),
			(_("Închide meniul"), self.closeRecursive)]
		# HDSatelit: moving and hiding the chosen entry, after search (the menu remains good even if the order does not work)
		try:
			lista[1:1] = self._optiuniOrdine()
		except Exception as e:
			print("[Menu] optiunile ordinii: %s" % e)
		if not _campCautareVizibil(config):
			lista.pop(0)
		def ales(raspuns):
			if raspuns is not None:
				raspuns[1]()
		self.session.openWithCallback(ales, ChoiceBox, title=_("Opțiunile ecranului"), list=lista)

	def _hdsAmanaRandatorii(self):
		"""MNV1812A: the labels and bars of the menu (the Pro panel on the right: channel, signal, EPG, receiver) are not
		updated while the menu is hidden, only when it is shown again (Components/Element.py, _hdsAmanabil). Only the exact
		Label and Progress renderers: their changed only reads the current state of the source."""
		try:
			from Components.Renderer.Label import Label as RandatorEticheta
			from Components.Renderer.Progress import Progress as RandatorBara
			from Components.Renderer.Pixmap import Pixmap as RandatorPoza
			from Components.Renderer.FixedLabel import FixedLabel as RandatorFix
		except ImportError:
			return
		for randator in self.renderer:
			# MNV1812B: every renderer falls asleep only at the next turn of the loop (Components/Renderer/Renderer.py), so
			# from a menu to a submenu and back the shared converters of the Pro panel stay awake
			randator._hdsAdormireAmanata = True
			# MNV1812B: the exact Pixmap too (its changed only sets the current picture of the source): the network icon
			# of the panel pushed its picture into the hidden copies of all ~20 kept menus at every waking
			if type(randator) in (RandatorEticheta, RandatorBara, RandatorPoza):
				randator._hdsAmanabil = True
			elif type(randator) is not RandatorFix:
				continue
			# VIT2212A: their visibility too (Components/Converter/ConditionalShowHide.py)
			randator._hdsVizAmanabil = True
			for sursa in randator.sources:
				sursa._hdsTreji = sursa._hdsVizTreji = None

	def _hdsCautiCevaIntrare(self):
		try:
			from Components import HdsCautiCeva
			HdsCautiCeva.laMeniu(self)
		except Exception as e:
			print("[Menu] Cauti ceva: %s" % e)

	def _hdsCautiCevaIesire(self):
		try:
			from Components import HdsCautiCeva
			HdsCautiCeva.laIesire(self)
		except Exception as e:
			print("[Menu] Cauti ceva: %s" % e)

	def cautaSetari(self):
		"""Open the live search directly, including when main menu grouping is enabled."""
		try:
			from Screens.HdsCautaSetari import HdsCautaSetari
		except ImportError as e:
			print("[Menu] Cauta setari: %s" % e)
			return
		self.session.openWithCallback(self.menuClosed, HdsCautaSetari)

	def closeNonRecursive(self):
		self.close(False)

	def closeRecursive(self):
		self.close(True)

	def createSummary(self):
		if self._modDale:
			return MenuDaleSummary
		return MenuSummary


def _parinti():
	"""{node: its parent} for menu.xml (ElementTree does not hold parents), done once."""
	if not _PARINTI:
		for p in mdom.getroot().iter():
			for c in p:
				_PARINTI[c] = p
	return _PARINTI


_PARINTI = {}


def nodMeniu(cheie):
	"""The <menu> node with the key given from menu.xml, or None."""
	for nod in mdom.getroot().iter("menu"):
		if nod.get("key") == cheie:
			return nod
	return None


def _titluNod(nod):
	t = nod.get("title", "") or None
	return _(t) if t else _(nod.get("text", "") or "")


def caleMeniu(nod):
	"""Menu titles from the main menu up to `nod` (inclusive)."""
	cale = []
	parinti = _parinti()
	if nod is not None and nod.get("hdsSectiune"):
		cale.append(_titluNod(nod))
		original = next((x for x in mdom.getroot().iter("item") if x.get("entryID") == nod.get("hdsSectiune")), None)
		nod = parinti.get(original)
	while nod is not None and nod.tag == "menu":
		cale.insert(0, _titluNod(nod))
		nod = parinti.get(nod)
	return cale


# ---------------------------------------------------------------- MNU1512A: submenus built once and reused Eduard
# (15.12.2026 09:13-09:17): "you enter the main menu and then the submenu and it barely loads, it takes seconds";
# OpenATV on the same receiver is "instant". Measured with probe MNU1512A (from call to displayed screen and
# idle loop): building a Menu (readSkin + applySkin, with the Pro theme panel of 56 elements and 41 of converters
# and tile icons) takes 40 ms on the classic theme and 150 ms on the Pro theme on Zgemma H8.2H SE, 300-900 ms
# on Viper 4K V20, at EVERY opening. Now a submenu screen is built only once and then shown again (like the main
# menu prepared in the stage and the channel list), as long as nothing that makes it has changed (semnSubmeniu).
# pregatesteSubmeniuri can do them all beforehand, in the boot stage.
_SUBMENIURI = {}		# id(node) -> [sign, screen, used]; the screen holds the node (parentNode), so the id is not reused
MAX_SUBMENIURI = 32
REFOLOSIRE = True
# under so much free memory new screens are no longer kept (Zgemma H8.2H Plus has ~80-100 MB free in work, so the threshold
# must be under them; the cost of a kept screen is to be measured, see STAGE-MNU1512A)
MEMORIE_MINIMA_KB = 48 * 1024
_ceasFolosire = [0]


def _memorieLiberaKb():
	try:
		with open("/proc/meminfo") as f:
			for rand in f:
				if rand.startswith("MemAvailable:"):
					return int(rand.split()[1])
	except (OSError, ValueError, IndexError):
		pass
	return None


def refolosirePornita():
	return REFOLOSIRE


def semnSubmeniu(nod):
	"""Everything that changes the rows or the shape of a submenu: if it differs from the one at construction, the screen is made again."""
	from Components.HdsPluginPolicy import extensionConfig
	from Plugins.Plugin import PluginDescriptor
	try:
		from Tools import HdsCautareTema
		generatie = HdsCautareTema._generatie
	except ImportError:
		generatie = None
	try:
		import skin
		procent = skin.getFontScalePercent()
		alt = skin.altSkinActiv() if hasattr(skin, "altSkinActiv") else None
	except Exception:
		procent, alt = None, None
	c = HdsMeniuOrdine.setari()
	extensii = extensionConfig()
	cerute = []
	idMeniu = None
	for x in nod:
		r = x.get("requires")
		if r:
			cerute.append((r, bool(SystemInfo.get(r.lstrip("!"), False))))
		if x.tag == "id":
			idMeniu = x.get("val")
		cheie = x.get("meniu")
		if cheie:
			cerute.append(("meniu", cheie, nodMeniu(cheie) is not None))
	return (generatie, procent, alt, id(mdom.getroot()), config.usage.setup_level.index, getattr(config.skin, "layout_meniu",
		None) and config.skin.layout_meniu.value, config.osd.language.value, grupeazaPrincipal(),
		getattr(getattr(config.usage, "hds_meniu_circular", None), "value", None),
		extensii.ascunse.value if extensii is not None else "",
		c.ordine.value if c else "", c.ascunse.value if c else "", HdsMeniuOrdine.sortareAZ(), HdsMeniuOrdine._STARE["arata"],
		tuple(cerute), tuple(id(p) for p in plugins.getPlugins(PluginDescriptor.WHERE_MENU)),
		repr(menuupdater.getUpdatedMenu(idMeniu)) if idMeniu and menuupdater.updatedMenuAvailable(idMeniu) else "")


def _deschis(session, ecran):
	return ecran is session.current_dialog or any(d[0] is ecran for d in session.dialog_stack)


def _potrivitRefolosirii(nod):
	"""Column layout is not reused (each level keeps its neighbors). Menus with multiple boot entries are
	also reused: on each reopen they re-read their capacity (Menu.hdsLaRedeschidere, Menu._pornire*)."""
	try:
		if aspectColoane() and coloaneIncap():
			return False
	except Exception:
		return False
	return True


def _uita(session, cheie):
	intrare = _SUBMENIURI.pop(cheie, None)
	if intrare is not None and not _deschis(session, intrare[1]):
		try:
			session.deleteDialog(intrare[1])
		except Exception as e:
			print("[Menu] submeniul refolosit nu s-a sters: %s" % e)


def _construieste(session, nod, cuRezumat=False):
	"""Submenu screen `nod`, built and remembered (or None). cuRezumat: and the small screen in front, from before."""
	if not refolosirePornita() or not _potrivitRefolosirii(nod):
		return None
	cheie = id(nod)
	semn = semnSubmeniu(nod)
	intrare = _SUBMENIURI.get(cheie)
	if intrare is not None:
		if intrare[0] == semn and not _deschis(session, intrare[1]) and getattr(intrare[1], "instance", None) is not None:
			return intrare[1]
		if _deschis(session, intrare[1]):
			# the same menu is already open lower in the stack (menu= leads to the same node on another path): a new one, not remembered
			return None
		if intrare[0] != semn:
			try:
				parti = [i for i, (a, b) in enumerate(zip(intrare[0], semn)) if a != b]
				if 14 in parti:
					parti.append([x for x in semn[14] if x not in intrare[0][14]])
				print("[Menu] submeniul %s se reface: semnul s-a schimbat la %s" % (nod.get("key") or nod.get("text"), parti))
			except Exception:
				pass
		_uita(session, cheie)
	libera = _memorieLiberaKb()
	if libera is not None and libera < MEMORIE_MINIMA_KB:
		return None
	while len(_SUBMENIURI) >= MAX_SUBMENIURI:
		# the one used for the longest time and which is not open now
		libere = [(v[2], k) for k, v in _SUBMENIURI.items() if not _deschis(session, v[1])]
		if not libere:
			return None
		_uita(session, min(libere)[1])
	ecran = session.instantiateDialog(Menu, nod)
	if ecran is None:
		return None
	ecran.hdsRefolosit = True
	# and the small screen in front (MenuSummary) remains between openings, like in the channel list (mytest.hdsPregatesteRezumat); it
	# closes together with the screen, when it exits from those remembered
	ecran.hdsPastreazaRezumat = True

	def inchideRezumat(e=ecran):
		rezumat = e.__dict__.pop("_hdsRezumat", None)
		if rezumat is not None:
			rezumat.doClose()
	ecran.onClose.append(inchideRezumat)
	if cuRezumat and hasattr(session, "hdsPregatesteRezumat"):
		try:
			session.hdsPregatesteRezumat(ecran)
		except Exception as e:
			print("[Menu] rezumatul submeniului: %s" % e)
	_SUBMENIURI[cheie] = [semn, ecran, 0]
	return ecran


def deschideRefolosit(session, nod, callback):
	"""Shows submenu `nod` from the already built screen (it builds it the first time). -> True if it opened like that; False
	when it must be opened as before (reuse turned off, menu already open in the stack, low memory, an error)."""
	try:
		ecran = _construieste(session, nod)
		if ecran is None:
			return False
		_ceasFolosire[0] += 1
		_SUBMENIURI[id(nod)][2] = _ceasFolosire[0]
		ecran.hdsLaRedeschidere()
		session.execDialog(ecran)
		ecran.isTmp = False
		ecran.callback = callback
		return True
	except Exception as e:
		print("[Menu] submeniul refolosit: %s, se deschide ca inainte" % e)
		_SUBMENIURI.pop(id(nod), None)
		return False


def submeniuriDin(nod, adancime):
	"""The <menu> nodes (and those named with menu=) under `nod`, up to `adancime` levels, without repetitions."""
	rez, vazute = [], set()

	def coboara(n, nivel):
		for x in n:
			tinta = None
			if x.tag == "menu":
				tinta = x
			elif x.tag == "item" and x.get("meniu"):
				tinta = nodMeniu(x.get("meniu"))
			if tinta is None or id(tinta) in vazute:
				continue
			r = x.get("requires")
			if r and bool(SystemInfo.get(r.lstrip("!"), False)) == r.startswith("!"):
				continue
			vazute.add(id(tinta))
			rez.append(tinta)
			if nivel < adancime:
				coboara(tinta, nivel + 1)
	coboara(nod, 1)
	return rez


def pregatesteSubmeniuri(session, adancime=2, plafon_s=None):
	"""MNU1512A: main menu submenus (up to `adancime` levels) built beforehand, so the first opening is as
	fast as the second. For the boot stage (before the interface, when no one presses anything). ->
	(built, deja_gata, seconds)."""
	from time import monotonic
	inceput = monotonic()
	radacina = mdom.getroot()
	if radacina.tag == "menuxml":
		gasit = radacina.find(".//menu[@key='mainmenu']")
		radacina = gasit if gasit is not None else radacina.find("./menu")
	construite = gata = 0
	if radacina is None or not refolosirePornita():
		return 0, 0, 0.0
	for nod in submeniuriDin(radacina, adancime):
		if plafon_s is not None and monotonic() - inceput > plafon_s:
			break
		inainte = _SUBMENIURI.get(id(nod))
		try:
			ecran = _construieste(session, nod, cuRezumat=True)
		except Exception as e:
			print("[Menu] pregatirea submeniului %s: %s" % (nod.get("key"), e))
			continue
		if ecran is None:
			continue
		if inainte is not None and inainte[1] is ecran:
			gata += 1
		else:
			construite += 1
	durata = monotonic() - inceput
	print("[Menu] submeniuri pregatite: %d construite, %d gata, %.0f ms" % (construite, gata, durata * 1000))
	_pornesteReverificarea(session)
	return construite, gata, durata


# MNU1512A: some capabilities (SystemInfo) are published after the stage (on .122 HdsAfisaj at 2-3 s after it) and change
# the sign of some submenus made in the stage (Settings > System and devices, Settings > Image: 220-284 ms at the first opening).
# In the first minute after the interface, once at REVERIFICARE_PAS_S, at most one such submenu is remade, only when the
# user stays on the channel bar and hasn't pressed any key recently; its opening remains reuse.
REVERIFICARE_PAS_S = 5
REVERIFICARE_TOTAL_S = 90
_reverificare = {"ceas": None, "pana": 0.0}


def _pornesteReverificarea(session):
	from time import monotonic
	try:
		from enigma import eTimer
	except ImportError:
		return
	_reverificare["pana"] = monotonic() + REVERIFICARE_TOTAL_S
	ceas = _reverificare["ceas"]
	if ceas is None:
		ceas = _reverificare["ceas"] = eTimer()
		ceas.callback.append(lambda: _pasReverificare(session))
	ceas.start(REVERIFICARE_PAS_S * 1000, False)


def _pasReverificare(session):
	from time import monotonic
	ceas = _reverificare["ceas"]
	if monotonic() > _reverificare["pana"] or not _SUBMENIURI:
		ceas.stop()
		return
	try:
		from Tools import HdsRaspunsTaste
		if HdsRaspunsTaste.ramas_s() > 0:
			return
		from Screens.InfoBar import InfoBar
		if InfoBar.instance is None or session.current_dialog is not InfoBar.instance:
			return
	except Exception:
		return
	for semn, ecran, _f in list(_SUBMENIURI.values()):
		nod = getattr(ecran, "parentNode", None)
		if nod is None or _deschis(session, ecran):
			continue
		try:
			if semnSubmeniu(nod) != semn:
				_construieste(session, nod, cuRezumat=True)
				return
		except Exception as e:
			print("[Menu] reverificarea submeniului: %s" % e)
			return


class MainMenu(Menu):
	#add file load functions for the xml-file

	def __init__(self, *x):
		self.skinName = "Menu"
		Menu.__init__(self, *x)

	def close(self, *retval):
		# EXIT invalidates the read even if the object remains for another opening.
		citire = getattr(self, "_citireCodMeniu", None)
		if citire is not None:
			citire.inchide()
			if citire.inchide in self.onClose:
				self.onClose.remove(citire.inchide)
			del self._citireCodMeniu
		return Menu.close(self, *retval)
