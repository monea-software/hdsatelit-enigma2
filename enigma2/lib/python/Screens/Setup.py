# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen
from Components.ActionMap import NumberActionMap
from Components.config import config, ConfigNothing
from Components.SystemInfo import SystemInfo
from Components.ConfigList import ConfigListScreen
try:
	from Components.ConfigList import esteTextDeScris
except ImportError:          # a ConfigList without keyboard (PC probes with substitutes)
	def esteTextDeScris(el):
		return False
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from enigma import eEnv

import xml.etree.ElementTree
from gettext import dgettext

# HDSatelit: "(in progress)" / "(untested)" signs; without module, simple name (settings work anyway)
try:
	from Components.HdsStareMeniu import textNod as _hdsTextNod
except ImportError:
	def _hdsTextNod(nod, traducere, text=None):
		return text if text is not None else traducere(nod.get("text") or "??")

# FIXME: use resolveFile!
# read the setupmenu
# setup.xml opens binary: ElementTree takes encoding from file (UTF-8, texts have diacritics), not from locale; in
# text mode, with C locale (boot from receiver, without LANG), reading crashed with UnicodeDecodeError.
try:
	# first we search in the current path
	setupfile = open('data/setup.xml', 'rb')
except:
	# if not found in the current path, we use the global datadir-path
	setupfile = open(eEnv.resolve('${datadir}/enigma2/setup.xml'), 'rb')
setupdom = xml.etree.ElementTree.parse(setupfile)
setupfile.close()

# HDSatelit: help text of selected row stays in a fixed label ("description",
# 1176x144 in skin HDSatelit: 3 whole rows); a longer one was cut at the bottom (at 130% about 20 of texts from
# setup.xml). Keys are the list's, so text that does not fit is shown on pages that change themselves at AJUTOR_PAGINA_MS,
# with AJUTOR_URMARE at the end of those that continue, from the first page to each newly selected row.
AJUTOR_PAGINA_MS = 6000
AJUTOR_URMARE = u" \u2026"


def imparteAjutorul(text, incape, urmare=AJUTOR_URMARE):
	"""Text on pages that fit the label (fits(text) -> bool, measured by the label itself): at spaces, as many words
	per page as possible, with `urmare` at the end of pages that continue. Text that fits remains one page; a word that
	does not fit even by itself remains on its own page."""
	if not text or incape(text):
		return [text]
	cuvinte = text.split(" ")
	pagini = []
	i = 0
	while i < len(cuvinte):
		rest = " ".join(cuvinte[i:])
		if incape(rest):
			pagini.append(rest)
			break
		# largest end with words[i:end] + continuation that fits (binary search; more words, taller)
		bun, jos, sus = i + 1, i + 1, len(cuvinte) - 1
		while jos <= sus:
			mij = (jos + sus) // 2
			if incape(" ".join(cuvinte[i:mij]) + urmare):
				bun, jos = mij, mij + 1
			else:
				sus = mij - 1
		pagini.append(" ".join(cuvinte[i:bun]) + urmare)
		i = bun
	return pagini


def _xmlPlugin(plugin):
	"""Root of the setup.xml in a plugin folder (plugin="Extensions/Name"), or None when it cannot be read."""
	from Tools.Directories import resolveFilename, SCOPE_PLUGINS
	cale = resolveFilename(SCOPE_PLUGINS, "%s/setup.xml" % plugin.strip("/"))
	try:
		with open(cale, "rb") as f:
			return xml.etree.ElementTree.parse(f).getroot()
	except Exception as e:
		print("[Setup] %s: %r" % (cale, e))
		return None


def _traducere(domeniu):
	"""Translation of screen texts: plugin domain (PluginLanguageDomain), then image domain; without domain,
	only image domain."""
	if not domeniu:
		return lambda text: _(text)

	def tradu(text):
		tradus = dgettext(domeniu, text)
		return tradus if tradus != text else _(text)
	return tradu


class SetupError(Exception):
    def __init__(self, message):
        self.msg = message

    def __str__(self):
        return self.msg


def _iconTastatura():
	"""Some skins require a widget with a name, others a boolean source with the same name."""
	from Components.Pixmap import Pixmap

	class Icon(Pixmap):
		boolean = property(lambda self: self.visible,
			lambda self, value: self.show() if value else self.hide())
	return Icon()

class SetupSummary(Screen):

	def __init__(self, session, parent):

		Screen.__init__(self, session, parent = parent)
		# a plugin screen does not necessarily have a setup_title
		titlu = getattr(parent, "setup_title", None) or (parent.getTitle() if hasattr(parent, "getTitle") else "")
		self["SetupTitle"] = StaticText(_(titlu) if titlu else "")
		self["SetupEntry"] = StaticText("")
		self["SetupValue"] = StaticText("")
		# names from other images for the same texts (skins written for it have <widget source="entry"/"value">)
		self["entry"] = StaticText("")
		self["value"] = StaticText("")
		self.onShow.append(self.addWatcher)
		self.onHide.append(self.removeWatcher)

	def addWatcher(self):
		# HDSatelit: a plugin screen with SetupSummary does not necessarily have a onChangedEntry list (BitrateViewer): it receives it here
		if not isinstance(getattr(self.parent, "onChangedEntry", None), list):
			self.parent.onChangedEntry = []
		self.parent.onChangedEntry.append(self.selectionChanged)
		self.parent["config"].onSelectionChanged.append(self.selectionChanged)
		self.selectionChanged()

	def removeWatcher(self):
		for lista in (getattr(self.parent, "onChangedEntry", None), self.parent["config"].onSelectionChanged):
			if lista is not None and self.selectionChanged in lista:
				lista.remove(self.selectionChanged)

	def selectionChanged(self):
		self["SetupEntry"].text = self["entry"].text = self.parent.getCurrentEntry()
		self["SetupValue"].text = self["value"].text = self.parent.getCurrentValue()

class Setup(ConfigListScreen, Screen):

	ALLOW_SUSPEND = True

	def hdsSecDefaults(self):
		if self.setup != "sec":
			return
		for row in self["config"].list:
			if len(row) > 1 and hasattr(row[1], "default"):
				row[1].value = row[1].default
		self["config"].invalidateCurrent()
		self.changedEntry()

	def removeNotifier(self):
		config.usage.setup_level.notifiers.remove(self.levelChanged)

	def levelChanged(self, configElement):
		if self.faceRandurileSingur():
			self.createSetup()
			self.updateDescription()
			return
		list = []
		self.refill(list)
		self["config"].setList(list)
		self.updateDescription()

	def refill(self, list):
		# a plugin screen is searched for first in its setup.xml, then in the image's
		for xmldata in (self.xmlPlugin, setupdom.getroot()):
			if xmldata is None:
				continue
			gasit = False
			for x in xmldata.findall("setup"):
				if x.get("key") != self.setup:
					continue
				gasit = True
				# skin= (other images): screen name in the skin requested by <setup>, before the default ones
				skin = x.get("skin")
				if skin and isinstance(self.skinName, type([])) and skin not in self.skinName:
					self.skinName.insert(0, skin)
				self.pendingHeading = None
				self.addItems(list, x);
				self.setup_title = x.get("title", "")
			if gasit:
				break
		# Action is only for the volume screen; uses the same memory as the button in the web interface.
		if self.setup == "hds_setari_sunet":
			from Components.HdsSetariSunet import notaVolum
			nota = notaVolum(SystemInfo)
			if nota:
				indicatie = ConfigNothing()
				list.insert(0, (_("Egalizare automată indisponibilă"), indicatie))
				self.descriptions[id(indicatie)] = nota
			if self.uitaVolumeSetare is None:
				self.uitaVolumeSetare = ConfigNothing()
			list.append((_("Uită volumele ținute minte"), self.uitaVolumeSetare))
			self.descriptions[id(self.uitaVolumeSetare)] = _("OK: uită volumele tuturor canalelor. Întârzierile pistelor rămân.")

	def createSetup(self, appendItems=None, prependItems=None):
		"""Screen rows again, in the list. A plugin overwrites it when it creates its own rows (the screen
		calls it on open) or calls it with extra rows."""
		lista = (prependItems or [])[:]
		self.refill(lista)
		lista.extend(appendItems or [])
		self.list = lista
		self["config"].setList(lista)

	def faceRandurileSingur(self):
		return type(self).createSetup is not Setup.createSetup

	def __init__(self, session, setup=None, plugin=None, PluginLanguageDomain=None, **altele):
		"""setup: key from setup.xml; plugin ("Extensions/Name"): plugin with its own setup.xml in its folder;
		PluginLanguageDomain: translation domain for its texts. Image screens provide only the key."""
		Screen.__init__(self, session)
		if altele:
			print("[Setup] parametri necunoscuti, ignorati: %s" % ", ".join(sorted(altele)))
		# for the skin: first try a setup_<setupID>, then Setup
		self.skinName = ["setup_" + setup, "Setup" ] if setup else ["Setup"]
		# as in other images: a plugin subclass searches first for the screen with its class name; "SetupX" (OE-Alliance skin
		# format) is the second form of "setup_X": it searches for setup_X, then SetupX, then Setup (also on our screens)
		if setup:
			self.skinName.insert(1, "Setup" + setup)
		if type(self) is not Setup and type(self).__name__ not in self.skinName:
			self.skinName.insert(0, type(self).__name__)
		getattr(self, "setImage", lambda *a: None)(setup, "setup")  # PC tests have a Screen without setImage
		self.plugin = plugin
		self.xmlPlugin = _xmlPlugin(plugin) if plugin else None
		self.traducere = _traducere(PluginLanguageDomain)
		self.setup_title = setup or ""

		self.onChangedEntry = [ ]
		# id(setting) -> help text (description attribute in setup.xml).
		# Not as the third element of the row: ConfigList.selectionChanged calls onSelectionChanged only
		# for two-element rows.
		self.descriptions = {}
		# rows with conditional= attribute (an expression over config) are shown only
		# when the expression is true; the list is rebuilt at every value change, if the screen has such rows
		self.conditionale = False

		self.setup = setup
		self.uitaVolumeSetare = None
		# restart= from setup.xml (other images): id(setting) -> "gui" / "system"
		self.repornire = {}
		self.pendingHeading = None
		self.pluginLanguageDomain = PluginLanguageDomain
		list = []
		self.refill(list)
		self.list = list

		#check for list.entries > 0 else self.close
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		# AS140 (0.8.0): foreign skins (MERCUS-FHD) place in Setup and <widget name="key_yellow"> / "key_blue" (log: "component
		# 'key_yellow' not found (Setup)"); without them the screen would fall back to the default layout. Empty label, like for InfoBar, only
		# under a foreign skin and only if the screen does not already have them.
		from Components.HdsNumeStandard import adauga
		for nume in ("key_yellow", "key_blue"):
			adauga(self, nume, Label)

		self["actions"] = NumberActionMap(["SetupActions"],
			{
				"cancel": self.keyCancel,
				"save": self.keySave,
			}, -2)

		ConfigListScreen.__init__(self, list, session = session, on_change = self.changedEntry)
		from Components.Sources.Boolean import Boolean
		if adauga(self, "VKeyIcon", lambda: Boolean(fixed=False)) is not None:
			ConfigListScreen.handleInputHelpers(self)
		if setup == "sec":
			if "key_blue" not in self:
				self["key_blue"] = Label("")
			self["key_blue"].setText(_("Restore defaults"))
			self["secDefaults"] = NumberActionMap(["ColorActions"], {"blue": self.hdsSecDefaults}, -2)

		# help text of the current row, in the "description" area of the HDSatelit skin (HdsSetupBase); empty for
		# rows without text
		self["description"] = Label("")
		# plugin help footnote (setFootnote); hidden on all other screens
		self["footnote"] = Label("")
		self["footnote"].visible = False

		if self.faceRandurileSingur():
			self.createSetup()
		# ATL (OE-Alliance format): cursor movement calls selectionChanged (of the subclass, if it has one; for
		# us Setup.selectionChanged = updateDescription), linked after createSetup; in __init__ only base changedEntry.
		# A plugin subclass (AtileHD) puts its elements AFTER Setup.__init__, and its changedEntry/selectionChanged use
		# them: called from here, they crashed with KeyError and the screen would not open.
		Setup.changedEntry(self)
		self["config"].onSelectionChanged.append(self.selectionChanged)
		self.onLayoutFinish.append(self.layoutFinished)
		# HDSatelit: a setting with the hdsStare attribute (a function that provides the current state
		# rows, e.g., config.usage.hds_ipv6 from Components/HdsIpv6.py) shows its state above the help text, re-read at
		# STARE_MS while the screen is open
		self.hdsStareText = None
		self.hdsCeasStare = None
		if any(getattr(x[1], "hdsStare", None) is not None for x in list if len(x) > 1):
			from enigma import eTimer
			self.hdsCeasStare = eTimer()
			self.hdsCeasStare.callback.append(self.hdsStareSchimbata)
			self.onClose.append(self.hdsCeasStare.stop)

	STARE_MS = 3000

	def layoutFinished(self):
		if self.setup_title:
			self.setTitle(self.traducere(self.setup_title))
		if self.setup in ("avsetup", "hds_setari_sunet"):
			from Components.HdsSetariSunet import urmaresteVolum
			urmaresteVolum(self)
		self.updateDescription()
		if self.hdsCeasStare is not None:
			self.hdsCeasStare.start(self.STARE_MS, False)

	def hdsStare(self, element):
		"""Current state rows of the setting (hdsStare attribute), or []."""
		f = getattr(element, "hdsStare", None)
		if f is None:
			return []
		try:
			return list(f() or [])
		except Exception as eroare:
			print("[Setup] starea setarii: %s" % eroare)
			return []

	def hdsStareSchimbata(self):
		current = self["config"].getCurrent()
		text = "\n".join(self.hdsStare(current[1])) if current is not None and len(current) > 1 else ""
		if text != self.hdsStareText:
			self.updateDescription()

	def updateDescription(self):
		if self.repornire:
			# settings with restart= from setup.xml: help footnote states what the change requires (as in other images)
			cur = self["config"].getCurrent()
			fel = self.repornire.get(id(cur[1])) if cur is not None and len(cur) > 1 else None
			self.setFootnote(_("* = după schimbare se repornește interfața") if fel == "gui" else
				_("# = după schimbare se repornește receptorul") if fel == "system" else None)
		current = self["config"].getCurrent()
		text = self.descriptions.get(id(current[1]), "") if current is not None and len(current) > 1 else ""
		# Other images: description can be the third element of the row (getConfigListEntry(text, setting, description))
		if not text and current is not None and len(current) > 2 and isinstance(current[2], str):
			text = current[2]
		stare = "\n".join(self.hdsStare(current[1])) if current is not None and len(current) > 1 else ""
		self.hdsStareText = stare
		if stare:
			text = stare + ("\n" + text if text else "")
		# HDSatelit: on a text field, OK opens the on-screen keyboard (Components/ConfigList.deschideTastatura)
		if current is not None and len(current) > 1 and esteTextDeScris(current[1]):
			text = (text + "\n" if text else "") + _("OK: tastatura")
		if self.setup in ("avsetup", "hds_setari_sunet"):
			from Components.HdsSetariSunet import ajutorVolum
			text = ajutorVolum(text)
		self.arataAjutorul(text)

	def arataAjutorul(self, text):
		"""Help text in the label; when it does not fit, on pages that change automatically (imparteAjutorul), measured
		with the label itself (calculateSize, at its width and font)."""
		eticheta = self["description"]
		pagini = [text]
		inst = getattr(eticheta, "instance", None)
		if inst is not None and text:
			try:
				inaltime = inst.size().height()
				# only whole rows, like ScrollLabel: the letter box (calculateSize) of 4 rows can fall below the box
				# height, even if the fourth row is cut off at the bottom (seen in emulator)
				try:
					from enigma import fontRenderClass
					rand = fontRenderClass.getInstance().getLineHeight(inst.getFont())
				except Exception:
					rand = 0
				if rand and 0 < rand <= inaltime:
					inaltime = (inaltime // rand) * rand

				def incape(t):
					inst.setText(t)
					return inst.calculateSize().height() <= inaltime
				pagini = imparteAjutorul(text, incape) or [text]
			except Exception as e:
				print("[Setup] ajutorul pe pagini: %r" % (e,))
				pagini = [text]
		self.paginiAjutor = pagini
		self.paginaAjutor = 0
		eticheta.setText(pagini[0])
		ceas = getattr(self, "ceasAjutor", None)
		if len(pagini) > 1:
			if ceas is None:
				from enigma import eTimer
				ceas = self.ceasAjutor = eTimer()
				ceas.callback.append(self.paginaAjutorUrmatoare)
				self.onClose.append(ceas.stop)
			ceas.start(AJUTOR_PAGINA_MS, False)
		elif ceas is not None:
			ceas.stop()

	def paginaAjutorUrmatoare(self):
		pagini = getattr(self, "paginiAjutor", [])
		if len(pagini) > 1:
			self.paginaAjutor = (self.paginaAjutor + 1) % len(pagini)
			self["description"].setText(pagini[self.paginaAjutor])

	# for summary:
	def hdsPregatesteComponenteTema(self, nume):
		if "VKeyIcon" in nume:
			vechi = self.get("VKeyIcon")
			if vechi is not None and not hasattr(vechi, "GUI_WIDGET"):
				vechi.destroy()
				self["VKeyIcon"] = _iconTastatura()
				ConfigListScreen.handleInputHelpers(self)

	def changedEntry(self):
		if self.conditionale and "config" in self:
			self.refaConditionale()
		for x in self.onChangedEntry:
			x()

	def refaConditionale(self):
		"""list again after conditional=; cursor remains on the same setting (hidden rows are below it)"""
		if self.faceRandurileSingur():
			self.createSetup()
			return
		lista = []
		self.refill(lista)
		vechi = self["config"].list
		# title rows (single element) are compared by text
		cheie = lambda r: id(r[1]) if len(r) > 1 else r[0]
		if [cheie(r) for r in lista] == [cheie(r) for r in vechi]:
			return
		curent = self["config"].getCurrent()
		self.list = lista
		self["config"].setList(lista)
		for i, r in enumerate(lista):
			if curent is not None and len(curent) > 1 and len(r) > 1 and r[1] is curent[1]:
				self["config"].setCurrentIndex(i)
				break
		self.updateDescription()

	@staticmethod
	def conditieAdevarata(expresie, ecran=None):
		"""conditional= from setup.xml; an expression that cannot be evaluated shows the row (no message when only the setting is
		missing: the module that does it is not installed). In the expression, self is the screen (a plugin's setup.xml)."""
		try:
			return bool(eval(expresie, globals(), {"self": ecran}))
		except (KeyError, AttributeError):
			return True
		except Exception as e:
			print("[Setup] conditional %r: %s" % (expresie, e))
			return True

	# HDSatelit: empty list (a plugin that fills it later, BouquetCleanup) or a title row without a setting no longer cause an error; like
	# ConfigListScreen from Components/ConfigList.py
	def getCurrentEntry(self):
		curent = self["config"].getCurrent()
		return curent[0] if curent else ""

	def getCurrentValue(self):
		# without getCurrentItem: SetupSummary calls it even on plugin screens that have only the list (test_compat_lot6_071)
		curent = self["config"].getCurrent()
		return str(curent[1].getText()) if curent is not None and len(curent) > 1 and curent[1] is not None else ""

	def getCurrentItem(self):
		"""Setting of the current row, or None."""
		curent = self["config"].getCurrent()
		return curent[1] if curent is not None and len(curent) > 1 else None

	def getCurrentDescription(self):
		text = self.descriptions.get(id(self.getCurrentItem()), "")
		if not text:
			cur = self["config"].getCurrent()
			if cur is not None and len(cur) > 2 and isinstance(cur[2], str):
				text = cur[2]
		return text

	def setFootnote(self, footnote):
		"""Help footnote; empty or None hides it."""
		self["footnote"].setText(footnote or "")
		self["footnote"].visible = bool(footnote)

	def keyOK(self):
		self.keySelect()

	def keySelect(self):
		"""OK key; a plugin overwrites it to open one of its screens from a row."""
		if self.setup == "hds_setari_sunet" and self.getCurrentItem() is self.uitaVolumeSetare:
			from Components import HdsSetariSunet
			from Screens.MessageBox import MessageBox
			HdsSetariSunet.uitaVolume()
			self.session.open(MessageBox, _("Volumele ținute minte au fost uitate."), MessageBox.TYPE_INFO, timeout=5)
			return
		# HDSatelit: a setting with the hdsDeschide attribute (function(session) -> True if it opened a screen; e.g.,
		# config.usage.hds_piconuri, Components/HdsPiconInstalare.leaga_setarea: without any logo, OK opens the installation)
		f = getattr(self.getCurrentItem(), "hdsDeschide", None)
		if f is not None:
			try:
				if f(self.session):
					return
			except Exception as eroare:
				print("[Setup] hdsDeschide: %s" % eroare)
		ConfigListScreen.keyOK(self)

	def createSummary(self):
		return SetupSummary

	# HDSatelit: the rest of the Setup screen API from other images (plugins that inherit it call it)
	def includeElement(self, element):
		"""Is the element shown (<item>, <if>, <elif>)? level= (settings level; a plugin screen has no other path to its
		settings, so there the level does not hide), requires= (SystemInfo keys or config.* settings, multiple with ';', '!'
		in front = negated) and conditional= (expression)."""
		try:
			nivel = int(element.get("level", 0))
		except ValueError:
			nivel = 0
		if nivel > config.usage.setup_level.index and self.plugin is None:
			return False
		x = element
		requires = x.get("requires")
		if requires:
			for requires in [c.strip() for c in requires.split(";") if c.strip()]:
				negat = requires.startswith("!")
				if negat:
					requires = requires[1:].strip()
				if requires.startswith("config."):
					try:
						valoare = eval(requires).value
						rezultat = bool(valoare) and str(valoare).lower() not in ("0", "disable", "false", "no", "off")
					except Exception as e:
						print("[Setup] requires %r: %r" % (requires, e))
						return False
				else:
					rezultat = bool(SystemInfo.get(requires, False))
				if negat == rezultat:
					return False
		conditional = element.get("conditional")
		if conditional:
			self.conditionale = True
			if not self.conditieAdevarata(conditional, self):
				return False
		return True

	def formatItemText(self, text, data=None):
		"""data="a,b" (other images): values placed in place of %s in the text, when the number matches."""
		if data:
			valori = data.split(",") if isinstance(data, str) else list(data)
			if text.count("%s") == len(valori):
				try:
					return text % tuple(valori)
				except (TypeError, ValueError):
					pass
		return text

	def selectionChanged(self):
		self.updateDescription()

	def getFootnote(self):
		return self["footnote"].getText()

	def getIndexFromItem(self, item):
		if item is None:
			return 0
		lista = self["config"].list
		if item in lista:
			return lista.index(item)
		for i, rand in enumerate(lista):
			if len(rand) > 1 and len(item) > 1 and rand[0] == item[0] and rand[1] is item[1]:
				return i
		return 0

	def moveToItem(self, item):
		if item != self["config"].getCurrent():
			self["config"].setCurrentIndex(self.getIndexFromItem(item))

	def keySave(self):
		"""As in ConfigListScreen; in addition, a setting with restart= (setup.xml) changed asks for a reboot."""
		if self.setup in ("usage", "hds_osd_bara"):
			if any(getattr(config.usage, k, None) is not None and getattr(config.usage, k).isChanged()
					for k in ("hds_bara_reglaj", "hds_bara_margini", "hds_bara_jos")):
				from Components.HdsTemaTv import refaBara
				self.onClose.append(refaBara)
		if self.setup == "hds_lista_canale":
			if getattr(self, "hdsSalvareInCurs", False):
				return
			from Components import HdsSalvareLista as S
			from Components.config import configfile
			self.hdsSalvareInCurs = True
			self.suspendAllActionMaps()
			def gata(ok):
				self.hdsSalvareInCurs = False
				self.resumeAllActionMaps()
				if ok:
					self.close()
				else:
					from Screens.MessageBox import MessageBox
					self.session.open(MessageBox, _("Nu s-a putut salva setarea. Verifică spațiul liber și încearcă din nou."), MessageBox.TYPE_ERROR)
			try:
				for notifier in list(self.__dict__.get("onSave", ())):
					notifier()
				S.salveaza(self["config"].list, config, configfile, gata)
			except Exception:
				gata(False)
			return
		fel = None
		for rand in self["config"].list:
			if len(rand) > 1 and id(rand[1]) in self.repornire and rand[1].isChanged():
				fel = "system" if self.repornire[id(rand[1])] == "system" or fel == "system" else "gui"
		if fel is None:
			return ConfigListScreen.keySave(self)
		if self.setup == "hds_softcsa" and isinstance(config.misc.hds_softcsa.value, str):
			from Screens.MessageBox import MessageBox
			def aplica(da):
				if not da:
					config.misc.hds_softcsa.cancel()
					self["config"].invalidateCurrent()
					return
				from Components.config import configfile
				self.saveAll()
				configfile.save()
				self.__repornire(True, 3)
			self.session.openWithCallback(aplica, MessageBox, _("Interfața va reporni pentru a aplica alegerea."),
				MessageBox.TYPE_YESNO, timeout=5, timeout_default=True,
				list=[(_("Repornește acum"), True), (_("Anulare"), False)])
			return
		for notifier in list(self.__dict__.get("onSave", ())):
			notifier()
		self.saveAll()
		from Screens.MessageBox import MessageBox
		text = _("Repornești receptorul acum?") if fel == "system" else self.restartMsg
		self.session.openWithCallback(lambda da: self.__repornire(da, 2 if fel == "system" else 3), MessageBox, text, MessageBox.TYPE_YESNO)

	def keyCancel(self):
		if not getattr(self, "hdsSalvareInCurs", False):
			return ConfigListScreen.keyCancel(self)

	def __repornire(self, da, cod):
		if da:
			from Screens.Standby import TryQuitMainloop
			self.session.open(TryQuitMainloop, cod)
		self.close()

	def addIf(self, list, nod):
		"""<if conditional="..."> rows <else /> rows </if>, as plugins write in setup.xml; they can be nested.
		The list is rebuilt at every value change, like for rows with conditional=."""
		self.conditionale = True
		activ = self.includeElement(nod)
		gasit = activ
		for copil in nod:
			if copil.tag == "elif":
				# <elif conditional=... requires=... /> (other images): next branch, only if no previous branch worked
				activ = (not gasit) and self.includeElement(copil)
				gasit = gasit or activ
			elif copil.tag == "else":
				activ = not gasit
				gasit = True
			elif activ:
				self.addItems(list, [copil])

	def addItems(self, list, parentNode):
		# texts are translated with the plugin domain, when the screen has one
		_ = self.traducere
		for x in parentNode:
			if x.tag == 'if':
				self.addIf(list, x)
			elif x.tag == 'item':
				item_level = int(x.get("level", 0))

				if not self.levelChanged in config.usage.setup_level.notifiers:
					config.usage.setup_level.notifiers.append(self.levelChanged)
					self.onClose.append(self.removeNotifier)

				if not self.includeElement(x):
					continue

				# HDSatelit: "(in progress)" / "(untested)" sign from the status= attribute (HdsStareMeniu)
				item_text = _hdsTextNod(x, _)
				description = x.get("description")
				if (x.text or "").strip() == "":
					# Other images: an <item> without a setting is the title of the group below it; shown only if a visible
					# setting follows (single-element row: ConfigList skips it, the list draws it as a title)
					self.pendingHeading = (self.formatItemText(item_text, x.get("data")),)
					continue
				try:
					b = eval(x.text)
				except Exception as e:
					# SetareLipsa inherits KeyError. Indexed config lists can raise IndexError.
					# Plugins retain their own fallback for arbitrary expressions.
					missing = x.text.strip().startswith("config.") and isinstance(e, (KeyError, IndexError))
					if self.plugin is None and not missing:
						raise
					section = getattr(self, "setup", None) or "?"
					print("[Setup] %s/%s: skipping %r: %r" % (self.plugin or "core", section, x.text, e))
					continue
				item_text = self.formatItemText(item_text, x.get("data"))
				if b == "":
					continue
				#add to configlist
				item = b
				# the first b is the item itself, ignored by the configList.
				# the second one is converted to string.
				if not isinstance(item, ConfigNothing):
					if any(len(row) > 1 and row[1] is item for row in list):
						continue
					if getattr(self, "pendingHeading", None):
						list.append(self.pendingHeading)
						self.pendingHeading = None
					restart = (x.get("restart") or "").lower()
					if restart == "gui" and not item_text.endswith("*"):
						item_text += " *"
					elif restart == "system" and not item_text.endswith("#"):
						item_text += " #"
					if restart in ("gui", "system"):
						self.repornire[id(item)] = restart
					list.append( (item_text, item) )
					if description:
						self.descriptions[id(item)] = _(description)

MODULE_NAME = __name__.split(".")[-1]


def setupDom(setup=None, plugin=None):
	"""Other images: root of the setup.xml (of the plugin, when given and exists; otherwise the image's)."""
	if plugin:
		radacina = _xmlPlugin(plugin)
		if radacina is not None:
			return radacina
	return setupdom.getroot()


def getSetupTitle(id):
	xmldata = setupdom.getroot()
	for x in xmldata.findall("setup"):
		if x.get("key") == id:
			return x.get("title", "")
	raise SetupError("unknown setup id '%s'!" % repr(id))
