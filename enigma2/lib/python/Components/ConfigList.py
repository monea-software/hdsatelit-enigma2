# Modified by moneasoftware.com and hdsatelit.com, 2026
from .HTMLComponent import HTMLComponent
from .GUIComponent import GUIComponent
from .config import KEY_LEFT, KEY_RIGHT, KEY_HOME, KEY_END, KEY_0, KEY_DELETE, KEY_BACKSPACE, KEY_OK, KEY_TOGGLEOW, KEY_ASCII, KEY_TIMEOUT, KEY_NUMBERS, ConfigElement, ConfigText, ConfigPassword
from Components.ActionMap import NumberActionMap, ActionMap
from enigma import eListbox, eListboxPythonConfigContent, eRCInput, eTimer
from Screens.MessageBox import MessageBox


# HDSatelit: on-screen keyboard for any text field. In any screen with ConfigListScreen (Setup
# from setup.xml and screens that do not bind OK themselves), OK and TEXT key on a text field (ConfigText, ConfigPassword;
# not numbers and not folders) open Screens/VirtualKeyBoard with the current value (for empty password: saved value
# is shown, and an empty password leaves the password as it was). Typing with digits, like SMS, remains. Screens with
# their own OK call deschideTastatura(session, element, titlu, gata).

def esteTextDeScris(el):
	"""True for a text field written with the on-screen keyboard (ConfigText, ConfigPassword, ConfigSearchText), False
	for numbers (ConfigNumber), folders (ConfigDirectory), and the rest."""
	clase = [c.__name__ for c in type(el).__mro__]
	if "ConfigNumber" in clase or "ConfigDirectory" in clase:
		return False
	return "ConfigText" in clase


def _dinTastatura():
	"""Last key came from a real keyboard (Components/HdsTastaturaUsb.py); without module, False."""
	try:
		from Components.HdsTastaturaUsb import dinTastatura
	except ImportError:
		return False
	return dinTastatura()


def deschideTastatura(session, el, titlu="", gata=None):
	"""On-screen keyboard for field `el`. On OK, the value is set and setting notifiers are informed (changed); gata
	receives the text (None on exit without change). The window with digit letters is hidden while open."""
	from Screens.VirtualKeyBoard import VirtualKeyBoard
	parola = "ConfigPassword" in [c.__name__ for c in type(el).__mro__]
	from Components.HdsAsistentaControl import campSecret
	secret = campSecret(el, titlu)
	fereastra = getattr(el, "help_window", None)
	if fereastra is not None:
		try:
			fereastra.hide()
		except Exception:
			fereastra = None

	def laInchidere(text=None):
		if text and secret:
			from Components.HdsAsistentaControl import cereOprirePentruSecret
			if cereOprirePentruSecret(session):
				text = None
		if fereastra is not None:
			try:
				fereastra.show()
			except Exception:
				pass
		if text is not None and parola and not text:
			text = None              # Empty password: previous password remains
		if text is not None:
			el.value = text
			if parola:
				# Password written now: row shows it in clear until save (Components/config.ConfigPassword)
				el.scrisa = True
			try:
				el.marked_pos = len(el.text)
			except Exception:
				pass
			el.changed()
		if gata is not None:
			gata(text)
	return session.openWithCallback(laInchidere, VirtualKeyBoard, title=titlu,
		text=el.value or "", hdsSecret=secret)


class ConfigList(HTMLComponent, GUIComponent, object):
	def __init__(self, list, session = None):
		GUIComponent.__init__(self)
		self.l = eListboxPythonConfigContent()
		from skin import getParameter
		self.l.setSeperation(max(0, getParameter("ConfigListSeperator", 200)))
		self.timer = eTimer()
		self.list = list
		self.onSelectionChanged = [ ]
		self.current = None
		self.session = session
		# EST1: called at every screen boot (ConfigListScreen wraps plugin map OK here)
		self.hdsLaPornire = [ ]

	def execBegin(self):
		rcinput = eRCInput.getInstance()
		rcinput.setKeyboardMode(rcinput.kmAscii)
		self.timer.callback.append(self.timeout)
		for f in list(getattr(self, "hdsLaPornire", ())):
			try:
				f()
			except Exception as e:
				print("[ConfigList] la pornire: %r" % (e,))

	def execEnd(self):
		rcinput = eRCInput.getInstance()
		rcinput.setKeyboardMode(rcinput.kmNone)
		self.timer.callback.remove(self.timeout)

	def toggle(self):
		selection = self.getCurrent()
		if not selection or len(selection) < 2:
			return
		schimba = getattr(selection[1], "toggle", None)
		if callable(schimba):
			schimba()
			self.invalidateCurrent()
		else:
			self.handleKey(KEY_RIGHT)

	def handleKey(self, key, callback=None):
		# Callback (other images): called after the setting received the key (their screens give it entryChanged)
		selection = self.getCurrent()
		if selection and len(selection) > 1 and selection[1].enabled:
			if getattr(selection[1], "isReadOnly", lambda: False)():
				return False
			if key in KEY_NUMBERS or key == KEY_ASCII:
				from Components.HdsAsistentaControl import campSecret, cereOprirePentruSecret
				if campSecret(selection[1], selection[0]) and cereOprirePentruSecret(self.session):
					return
			selection[1].handleKey(key)
			self.invalidateCurrent()
			if key in KEY_NUMBERS:
				self.timer.start(1000, 1)
			if callback is not None:
				callback()
			return True
		return False

	def getCurrent(self, full=True):
		return self.l.getCurrentSelection()

	# HDSatelit: navigation with names from other images (plugins written for them call self["config"])
	def _muta(self, directie):
		if self.instance is not None:
			self.instance.moveSelection(getattr(self.instance, directie))

	def goTop(self):
		self._muta("moveTop")

	def goPageUp(self):
		self._muta("pageUp")

	def goLineUp(self):
		self._muta("moveUp")

	def goLineDown(self):
		self._muta("moveDown")

	def goPageDown(self):
		self._muta("pageDown")

	def goBottom(self):
		self._muta("moveEnd")

	moveTop = goTop
	pageUp = goPageUp
	moveUp = goLineUp
	moveDown = goLineDown
	pageDown = goPageDown
	moveBottom = goBottom

	def selectionEnabled(self, enabled):
		if self.instance is not None:
			self.instance.setSelectionEnable(enabled)

	def enableAutoNavigation(self, enabled):
		"""In our case, the native list cannot be unbound from Python (see MenuList.enableAutoNavigation); the choice is kept."""
		self.navigareAutomata = bool(enabled)

	def campSecretActual(self):
		from Components.HdsAsistentaControl import campSecret
		rand = self.getCurrent()
		return bool(rand and len(rand) >= 2 and campSecret(rand[1], rand[0]))
	
	def getCurrentIndex(self):
		return self.l.getCurrentSelectionIndex()
	
	def setCurrentIndex(self, index):
		if self.instance is not None:
			self.instance.moveSelectionTo(index)
	
	def invalidateCurrent(self):
		self.l.invalidateEntry(self.l.getCurrentSelectionIndex())

	def invalidate(self, entry):
		# when the entry to invalidate does not exist, just ignore the request.
		# this eases up conditional setup screens a lot.
		if entry in self.__list:
			self.l.invalidateEntry(self.__list.index(entry))

	GUI_WIDGET = eListbox
	
	def selectionChanged(self):
		# Rows with the third element (getConfigListEntry(text, config, cheie)) are also settings: without >= 2, screens
		# with such rows did not know about cursor movement (description remained that of the first row)
		if isinstance(self.current,tuple) and len(self.current) >= 2:
			self.current[1].onDeselect(self.session)
		self.current = self.getCurrent()
		if isinstance(self.current,tuple) and len(self.current) >= 2:
			self.current[1].onSelect(self.session)
		else:
			return
		for x in self.onSelectionChanged:
			x()

	def postWidgetCreate(self, instance):
		instance.selectionChanged.get().append(self.selectionChanged)
		instance.setContent(self.l)
		if hasattr(instance, "setScrollMargin"):
			from Components.Renderer.Listbox import margineDerulare  # Here, not at load: ConfigList loads even without GUI
			instance.setScrollMargin(margineDerulare())
	
	def preWidgetRemove(self, instance):
		if isinstance(self.current,tuple) and len(self.current) >= 2:
			self.current[1].onDeselect(self.session)
		instance.selectionChanged.get().remove(self.selectionChanged)
		instance.setContent(None)

	def setList(self, l):
		self.timer.stop()
		self.__list = l
		self.l.setList(self.__list)

		if l is not None:
			for x in l:
				assert len(x) < 2 or isinstance(x[1], ConfigElement), "entry in ConfigList " + str(x[1]) + " must be a ConfigElement"

	def getList(self):
		return self.__list

	list = property(getList, setList)

	def timeout(self):
		self.handleKey(KEY_TIMEOUT)

	def isChanged(self):
		is_changed = False
		for x in self.list:
			if len(x) > 1:
				is_changed |= x[1].isChanged()

		return is_changed

class ConfigListScreen:
	def __init__(self, list, session = None, on_change = None, fullUI = False, allowDefault = False, **altele):
		# HDSatelit: fullUI/allowDefault (other images) are received; in our case, screen keys remain today's,
		# and keyDefault (sets default values) can be called by the screen. Messages and save notifiers as there.
		self.fullUI = fullUI
		self.allowDefault = allowDefault
		if not isinstance(getattr(self, "onSave", None), type([])):
			self.onSave = []
		# API1 (0.8.0): list of functions on row change, as in OE-Alliance; plugins (Blindscan) traverse it directly. The list
		# already made by the screen (before __init__) remains its own.
		if not isinstance(getattr(self, "onChangedEntry", None), type([])):
			self.onChangedEntry = []
		self.cancelMsg = _("Really close without saving settings?")
		self.restartMsg = _("Repornești interfața acum?")
		self.closeParameters = ()
		self["config_actions"] = NumberActionMap(["SetupActions", "MenuActions", "InputAsciiActions", "KeyboardInputActions"],
		{
			"gotAsciiCode": self.keyGotAscii,
			"ok": self.keyOK,
			"menu": self.keyMenu,
			"left": self.keyLeft,
			"right": self.keyRight,
			"home": self.keyHome,
			"end": self.keyEnd,
			"deleteForward": self.keyDelete,
			"deleteBackward": self.keyBackspace,
			"toggleOverwrite": self.keyToggleOW,
			"1": self.keyNumberGlobal,
			"2": self.keyNumberGlobal,
			"3": self.keyNumberGlobal,
			"4": self.keyNumberGlobal,
			"5": self.keyNumberGlobal,
			"6": self.keyNumberGlobal,
			"7": self.keyNumberGlobal,
			"8": self.keyNumberGlobal,
			"9": self.keyNumberGlobal,
			"0": self.keyNumberGlobal
		}, -1) # to prevent left/right overriding the listbox

		self["VirtualKB"] = ActionMap(["VirtualKeyboardActions"],
		{
			"showVirtualKeyboard": self.KeyText,
		}, -2)
		self["VirtualKB"].setEnabled(False)
		
		self["config"] = ConfigList(list, session = session)
		
		if on_change is not None:
			self.__changed = on_change
		else:
			self.__changed = lambda: None
		
		if not self.handleInputHelpers in self["config"].onSelectionChanged:
			self["config"].onSelectionChanged.append(self.handleInputHelpers)
		# EST1: OK on a text field opens the keyboard even when the plugin map takes OK and does nothing on the row
		try:
			self["config"].hdsLaPornire.append(self._imbracaOkStrain)
		except Exception:
			pass
		# Themes from other images place "HelpWindow" (keyboard picture) here; only under a foreign theme (HdsNumeStandard)
		try:
			from Components.HdsNumeStandard import adauga
			from Components.Pixmap import Pixmap
			adauga(self, "HelpWindow", Pixmap, ascuns=True)
		except Exception as e:
			print("[ConfigList] HelpWindow: %r" % (e,))
		self._hdsDescriereTemaStraina()

	def _hdsDescriereTemaStraina(self):
		"""Other image themes put "description" (Label) on settings screens, the text of the chosen row; Obsidian-FHD otherwise
		refuses the tuner screen (NimSetup: "component 'description' not found"). Only under a foreign theme, only when the
		screen does not already have one; it is written only while it is entirely ours (a screen that sets its own "description" keeps it)."""
		try:
			from Components.HdsNumeStandard import adauga
			from Components.Label import Label
			descriere = adauga(self, "description", lambda: Label(" "))
			if descriere is None:
				return
			self._hdsDescriere = descriere
			self["config"].onSelectionChanged.append(self._hdsScrieDescriere)
			# A method: GUISkin calls only methods from onLayoutFinish (the rest is skin code)
			pornire = getattr(self, "onLayoutFinish", None)
			if isinstance(pornire, list):
				pornire.append(self._hdsScrieDescriere)
		except Exception as e:
			print("[ConfigList] description: %r" % (e,))

	def _hdsScrieDescriere(self):
		try:
			element = getattr(self, "_hdsDescriere", None)
			if element is not None and self.get("description") is element:
				text = self.getCurrentDescription()
				element.setText(text if isinstance(text, str) and text else " ")
		except Exception as e:
			print("[ConfigList] description: %r" % (e,))

	# Names required by plugins
	def getCurrentEntry(self):
		cur = self["config"].getCurrent()
		return cur[0] if cur else ""

	def getCurrentItem(self):
		cur = self["config"].getCurrent()
		return cur[1] if cur and len(cur) > 1 else None

	def getCurrentValue(self):
		item = self.getCurrentItem()
		return str(item.getText()) if item is not None else ""

	def getCurrentDescription(self):
		cur = self["config"].getCurrent()
		return cur[2] if cur and len(cur) > 2 else ""

	def changedEntry(self):
		for x in getattr(self, "onChangedEntry", ()):
			x()

	def keySelect(self):
		self.keyOK()

	def keyText(self):
		self.KeyText()

	def _mutaLista(self, directie):
		lista = self["config"].instance
		if lista is not None:
			lista.moveSelection(getattr(lista, directie))

	def keyUp(self):
		self._mutaLista("moveUp")

	def keyDown(self):
		self._mutaLista("moveDown")

	def keyPageUp(self):
		self._mutaLista("pageUp")

	def keyPageDown(self):
		self._mutaLista("pageDown")

	def closeRecursive(self):
		self.close(True)

	def handleInputHelpers(self):
		cur = self["config"].getCurrent()
		# TEXT key opens keyboard on any text field, even in screens without VKeyIcon (Setup)
		self["VirtualKB"].setEnabled(bool(cur is not None and len(cur) > 1 and esteTextDeScris(cur[1])))
		if self["config"].getCurrent() is not None and len(self["config"].getCurrent()) > 1:
			if isinstance(self["config"].getCurrent()[1], ConfigText) or isinstance(self["config"].getCurrent()[1], ConfigPassword):
				if "VKeyIcon" in self:
					self["VirtualKB"].setEnabled(True)
					self["VKeyIcon"].boolean = True
				if "HelpWindow" in self:
					# Under a foreign theme, HelpWindow is placed by HdsNumeStandard and without drawing (instance None), and some fields lack
					# help_window: otherwise the interface crashed when opening screens with text fields (AGL, 13.11.2026: Navigator settings,
					# Beta tester, IPTV); ConfigDirectory (a ConfigText) never makes a help_window: File Commander settings, "Default folder"
					# row, crashed even under our theme (support 946155, 14.11.2026; in OE-Alliance same guard, help_window and ...)
					fereastra = getattr(self["config"].getCurrent()[1], "help_window", None)
					if fereastra is not None and fereastra.instance is not None and self["HelpWindow"].instance is not None:
						helpwindowpos = self["HelpWindow"].getPosition()
						from enigma import ePoint
						self["config"].getCurrent()[1].help_window.instance.move(ePoint(helpwindowpos[0],helpwindowpos[1]))
			else:
				if "VKeyIcon" in self:
					self["VirtualKB"].setEnabled(False)
					self["VKeyIcon"].boolean = False
		else:
			if "VKeyIcon" in self:
				self["VirtualKB"].setEnabled(False)
				self["VKeyIcon"].boolean = False

	def KeyText(self):
		cur = self["config"].getCurrent()
		if cur is None or len(cur) < 2 or not esteTextDeScris(cur[1]):
			return
		deschideTastatura(self.session, cur[1], cur[0], self._dupaTastatura)

	def _dupaTastatura(self, text=None):
		if text is not None:
			self["config"].invalidate(self["config"].getCurrent())
			self.__changed()

	def VirtualKeyBoardCallback(self, callback = None):
		if callback is not None and len(callback):
			self["config"].getCurrent()[1].setValue(callback)
			self["config"].invalidate(self["config"].getCurrent())
			
	def keyOK(self):
		cur = self["config"].getCurrent()
		if cur is not None and len(cur) > 1 and esteTextDeScris(cur[1]):
			# Enter from a real keyboard: text is written directly in the field, without on-screen keyboard
			# (Components/HdsTastaturaUsb.py); OK from remote control opens it, as before
			if _dinTastatura():
				self["config"].handleKey(KEY_OK)
				return
			self.KeyText()           # OK on a text field: on-screen keyboard
			return
		# FUR: screen of a foreign plugin that binds its own OK (another active screen map with "ok") receives it, as in
		# OE-Alliance, where the settings list takes OK only after screen maps (ConfigListActions, prio 1). Here,
		# config_actions has prio -1 and took OK before: button-rows (ConfigNothing, in our case a ConfigSelection) no
		# longer did anything (AIFury: FuryEpg, Wlad forum 948 #2869). Image screens and text fields remain as before.
		try:
			cedez = ConfigListScreen._okDinListaNoastra(self) and ConfigListScreen._okAlEcranului(self)
		except Exception:
			cedez = False   # A copy of the method without the rest of the class: previous behavior
		if cedez:
			return 0
		from Components.config import ConfigSelection, ConfigBoolean
		# OK changes only the current value; page is saved with GREEN.
		if cur is not None and len(cur) > 1 and isinstance(cur[1], (ConfigSelection, ConfigBoolean)):
			self["config"].handleKey(KEY_RIGHT)
			self.__changed()
			return
		self["config"].handleKey(KEY_OK)

	# Contexts in keymap.xml that bind OK key to "ok" action
	CONTEXTE_OK = ("OkCancelActions", "OkActions", "OkSaveActions", "SetupActions", "WizardActions", "MsgBoxActions",
		"InputBoxActions", "MinuteInputActions", "PiPSetupActions", "TeletextActions", "CCcamInfoActions")

	def _okDinListaNoastra(self):
		"""FUR: True when keyOK is called by the config_actions map itself (OK key reached it), not by screen code:
		a plugin that binds OK to inherited keyOK or calls it from its handler (and from Cython code, without its own
		Python frame) receives previous behavior (changed value, keyboard)."""
		try:
			import sys
			cadru = sys._getframe(2)
			modul = sys.modules.get("Components.HdsApelLent")
			# Dispatcher measurement adds exactly this call, without
			# changing key owner. A plugin handler remains its own handler.
			if cadru.f_code is getattr(getattr(modul, "cheama", None), "__code__", None):
				cadru = cadru.f_back
			return cadru is not None and cadru.f_locals.get("self") is self.get("config_actions")
		except Exception:
			return False
		finally:
			cadru = None

	def _okAlEcranului(self):
		"""FUR: True when the screen is of a foreign plugin (not image: skin.modulImagine) and has, besides
		config_actions, an active map that binds OK ("ok" in a context that receives it): then OK is its own."""
		try:
			from skin import modulImagine
			if modulImagine(self.__class__.__module__) or not hasattr(self, "items"):
				return False
			proprii = self.get("config_actions")
			for nume, harta in list(dict.items(self)):
				if harta is proprii or nume == "config_actions" or not getattr(harta, "enabled", False):
					continue
				actiuni = getattr(harta, "actions", None)
				contexte = getattr(harta, "contexts", None) or ()
				if isinstance(actiuni, dict) and "ok" in actiuni and any(c in ConfigListScreen.CONTEXTE_OK for c in contexte):
					return True
		except Exception:
			return False
		return False

	# EST1 (22.11.2026; Mihai, Octagon SF8008 0.7.7, EStalker "Add Playlist": OK on "Server URL" did not open keyboard).
	# A foreign plugin that binds its own OK (its map takes OK before config_actions, see FUR) and does nothing
	# on a text row leaves the user without a keyboard (only TEXT key remained). The "ok" function of its maps is
	# wrapped at screen boot: first the plugin's runs, unchanged; if it did nothing (same window in front, screen
	# still on, same list, same row, same value) and the row is a text to be written, the on-screen keyboard
	# opens, as with TEXT. What the plugin does with OK (a window, another row, another value) remains its own.
	def _imbracaOkStrain(self):
		try:
			from skin import modulImagine
			if modulImagine(self.__class__.__module__):
				return
		except Exception:
			return
		proprii = (self.get("config_actions"), self.get("VirtualKB"))
		for nume, harta in list(dict.items(self)):
			if nume in ("config_actions", "VirtualKB") or any(harta is p for p in proprii if p is not None):
				continue
			actiuni = getattr(harta, "actions", None)
			if not isinstance(actiuni, dict) or "ok" not in actiuni:
				continue
			f = actiuni["ok"]
			if not callable(f) or getattr(f, "hdsOkTastatura", False):
				continue
			if getattr(f, "__func__", None) in (ConfigListScreen.keyOK, ConfigListScreen.KeyText, ConfigListScreen.keySelect, ConfigListScreen.keyText) and getattr(f, "__self__", None) is self:
				continue      # Our OK, inherited: already opens keyboard
			actiuni["ok"] = self._okImbracat(f)

	def _okImbracat(self, f):
		ecran = self

		def ok(*a, **k):
			try:
				inainte = ecran._stareOk()
			except Exception:
				inainte = None   # Plugin's OK runs anyway, as before
			res = f(*a, **k)
			if res == 0:
				return res     # Key goes further (config_actions -> keyOK)
			try:
				if inainte is not None and ecran._stareOk() == inainte:
					ecran._tastaturaDupaOk()
			except Exception as e:
				print("[ConfigList] tastatura dupa OK: %r" % (e,))
			return res
		ok.hdsOkTastatura = True
		ok.hdsOkOriginal = f
		return ok

	def _stareOk(self):
		"""What is seen from the screen before and after plugin's OK; None when the row is not a text to be written."""
		lista = self["config"]
		cur = lista.getCurrent()
		if cur is None or len(cur) < 2 or not esteTextDeScris(cur[1]):
			return None
		sesiune = getattr(self, "session", None)
		try:
			index = lista.getCurrentIndex()
		except Exception:
			index = None
		return (id(getattr(sesiune, "current_dialog", None)), getattr(self, "execing", True), id(lista.list),
			len(lista.list or ()), index, id(cur[1]), cur[1].value)

	def _tastaturaDupaOk(self):
		"""What our keyOK does on a text row: Enter from a real keyboard writes in the field, OK from
		remote control opens on-screen keyboard."""
		if _dinTastatura():
			self["config"].handleKey(KEY_OK)
			return
		self.KeyText()

	def keyMenu(self):
		"""MENU: all values of a ConfigSelection, without page save."""
		from Components.config import ConfigSelection
		cur = self["config"].getCurrent()
		if cur is None or len(cur) < 2 or not isinstance(cur[1], ConfigSelection) or not cur[1].enabled:
			return 0
		el = cur[1]
		alegeri = [(_(el.description[v]) or str(v), v) for v in el.choices]
		from Screens.ChoiceBox import ChoiceBox
		def ales(raspuns):
			if raspuns is not None and el.enabled and any(len(r) > 1 and r[1] is el for r in self["config"].list):
				el.value = raspuns[1]
				self["config"].invalidate(cur)
				self.__changed()
		try:
			selectat = el.index
		except ValueError:
			# A saved/default value may be absent from a plugin's choices. Moving the cursor does not change that value.
			selectat = 0
		self.session.openWithCallback(ales, ChoiceBox, title=cur[0], list=alegeri, selection=selectat)
		return 1

	def keyLeft(self):
		self["config"].handleKey(KEY_LEFT)
		self.__changed()

	def keyRight(self):
		self["config"].handleKey(KEY_RIGHT)
		self.__changed()

	def keyHome(self):
		self["config"].handleKey(KEY_HOME)
		self.__changed()

	def keyEnd(self):
		self["config"].handleKey(KEY_END)
		self.__changed()

	def keyDelete(self):
		self["config"].handleKey(KEY_DELETE)
		self.__changed()

	def keyBackspace(self):
		self["config"].handleKey(KEY_BACKSPACE)
		self.__changed()

	def keyToggleOW(self):
		self["config"].handleKey(KEY_TOGGLEOW)
		self.__changed()

	def keyGotAscii(self):
		self["config"].handleKey(KEY_ASCII)
		self.__changed()

	def keyNumberGlobal(self, number):
		self["config"].handleKey(KEY_0 + number)
		self.__changed()
		
	def saveAll(self):
		for x in self["config"].list:
			if len(x) > 1:
				x[1].save()

	# keySave and keyCancel are just provided in case you need them.
	# you have to call them by yourself.
	def keySave(self):
		# save notifiers (addSaveNotifier, other images) before saving
		for notifier in list(self.__dict__.get("onSave", ())):
			notifier()
		self.saveAll()
		self.close()
	
	def cancelConfirm(self, result):
		if not result:
			return

		for x in self["config"].list:
			if len(x) > 1:
				x[1].cancel()
		getattr(self, "cancelConfirmed", self.close)()

	def keyCancel(self):
		# Asks when there are changes; closing goes through cancelConfirmed (subclasses from other images overwrite it)
		self.closeParameters = ()
		if self["config"].isChanged():
			self.session.openWithCallback(self.cancelConfirm, MessageBox, getattr(self, "cancelMsg", None) or _("Really close without saving settings?"))
		else:
			getattr(self, "cancelConfirmed", self.close)()

	# HDSatelit: rest of the API from other images of settings screens (plugins written for it call or
	# overwrite them). Exit, save, and keys above work as before on our screens.
	def closeConfigList(self, closeParameters=()):
		self.closeParameters = closeParameters
		if self["config"].isChanged():
			self.session.openWithCallback(self.cancelConfirm, MessageBox, getattr(self, "cancelMsg", None) or _("Really close without saving settings?"))
		else:
			self.cancelConfirmed()

	def cancelConfirmed(self):
		self.close(*getattr(self, "closeParameters", ()))

	def setCancelMessage(self, msg):
		self.cancelMsg = _("Really close without saving settings?") if msg is None else msg

	def setRestartMessage(self, msg):
		self.restartMsg = _("Repornești interfața acum?") if msg is None else msg

	def addSaveNotifier(self, notifier):
		if not callable(notifier):
			raise TypeError("[ConfigList] notifier must be callable")
		self.__dict__.setdefault("onSave", []).append(notifier)

	def removeSaveNotifier(self, notifier):
		lista = self.__dict__.get("onSave", [])
		while notifier in lista:
			lista.remove(notifier)

	def clearSaveNotifiers(self):
		self.onSave = []

	def entryChanged(self):
		self.__changed()

	def _tastaSetare(self, tasta):
		self["config"].handleKey(tasta)
		self.__changed()

	def keyTop(self):
		self["config"].goTop()

	def keyBottom(self):
		self["config"].goBottom()

	def keyFirst(self):
		self._tastaSetare(KEY_HOME)

	def keyLast(self):
		self._tastaSetare(KEY_END)

	def keyToggle(self):
		self._tastaSetare(KEY_TOGGLEOW)

	def keyErase(self):
		# Other images: deletes field text; in our case: a text field is cleared, the rest does not change
		cur = self.getCurrentItem()
		if cur is not None and esteTextDeScris(cur):
			cur.setValue("")
			self["config"].invalidateCurrent()
			self.__changed()

	def keyDefault(self):
		for rand in self["config"].getList():
			if len(rand) > 1 and hasattr(rand[1], "default"):
				try:
					rand[1].setValue(rand[1].default)
				except Exception:
					continue
				self["config"].invalidate(rand)
		self.__changed()

	def suspendAllActionMaps(self):
		self.actionMapStates = []
		for nume in self.__hartile():
			self.actionMapStates.append((nume, self[nume].enabled))
			self[nume].setEnabled(False)

	def resumeAllActionMaps(self):
		for nume, stare in getattr(self, "actionMapStates", ()):
			if nume in self:
				self[nume].setEnabled(stare)

	def __hartile(self):
		return [k for k in dict.keys(self) if isinstance(self[k], ActionMap)]

	def showHelpWindow(self):
		self.displayHelp(True)

	def hideHelpWindow(self):
		self.displayHelp(False)

	def displayHelp(self, state):
		cur = self.getCurrentItem()
		fereastra = getattr(cur, "help_window", None) if cur is not None else None
		if fereastra is not None:
			fereastra.show() if state else fereastra.hide()

	def noNativeKeys(self):
		"""Other images: the list no longer moves the cursor by itself (in our case the native list remains bound; the choice is kept)."""
		self["config"].enableAutoNavigation(False)

	def createSummary(self):
		from Screens.Setup import SetupSummary
		return SetupSummary

	def run(self):
		self.keySave()
