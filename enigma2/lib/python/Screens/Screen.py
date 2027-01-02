# Modified by moneasoftware.com and hdsatelit.com, 2026
from Tools.Profile import profile

profile("LOAD:GUISkin")
from Components.GUISkin import GUISkin
profile("LOAD:Source")
from Components.Sources.Source import Source
profile("LOAD:GUIComponent")
from Components.GUIComponent import GUIComponent
profile("LOAD:eRCInput")
from enigma import eRCInput
import sys


def _apelEcran(functie):
	try:
		from Components.HdsApelLent import cheama
	except ImportError:
		return functie()
	return cheama(functie)


def _verificareNovacam(ecran):
	# The native screen starts its worker in the constructor, before onShown.
	# Its two server checks can outlive both the labels and the session.
	modul = sys.modules.get("Plugins.Extensions.NovacamPro.check")
	if getattr(modul, "Check", None) is not type(ecran):
		return
	original = getattr(ecran, "_Check__startME", None)
	if not callable(original):
		return

	def verifica(*args, **kwargs):
		if ecran.closing:
			return
		try:
			return original(*args, **kwargs)
		except KeyError as exc:
			# Only a direct lookup of a removed widget, never a nested request error.
			cadru = exc.__traceback__.tb_next
			if (ecran.closing and cadru is not None and cadru.tb_next is None
					and exc.args in (("message",), ("title",), ("buttonok",)) and exc.args[0] not in ecran):
				return
			raise
		except AttributeError as exc:
			if ecran.closing and exc.obj is ecran and exc.name == "session":
				return
			raise

	ecran._Check__startME = verifica


class Screen(dict, GUISkin):

	SUSPEND_NONE, SUSPEND_STOPS, SUSPEND_PAUSES = list(range(3))
	ALLOW_SUSPEND = False

	global_screen = None

	# Flag for screens receiving responses from a background thread: the screen sets self.inchis (or self._inchis) =
	# False in __init__; doClose clears __dict__, so a response arriving after closing reads the class value (True) and
	# exits, instead of AttributeError (which stops enigma2 from the thread clock)
	inchis = True
	_inchis = True
	# After doClose, instance attributes disappear; delayed responses can check the state.
	closing = True

	# URG2812A: no components in execution: a screen that never started (its opening failed) or that is already closed can be put aside by the next one
	active_components = None

	def __init__(self, session, parent = None, mandatoryWidgets = None, enableHelp = False):
		dict.__init__(self)
		self.closing = False
		self.skinName = self.__class__.__name__
		if self.skinName == "Check":
			_verificareNovacam(self)
		self.session = session
		self.parent = parent
		GUISkin.__init__(self)

		self.onClose = [ ]
		self.onFirstExecBegin = [ ]
		self.onExecBegin = [ ]
		# Third-party plugins place functions here that are called when the screen exits execution (as in other images)
		self.onExecEnd = [ ]
		self.onShown = [ ]
		if self.__class__.__module__ == "Plugins.Extensions.Online4TechPanel" or self.__class__.__module__.startswith("Plugins.Extensions.Online4TechPanel."):
			def conservaSursa():
				try:
					from Components.HdsSurseExtensii import deschidePanou
					deschidePanou(self)
				except Exception as e:
					print("[Screen] Online4TechPanel: %s" % type(e).__name__)
			self.onFirstExecBegin.append(conservaSursa)
		if self.__class__.__module__.startswith("Plugins.Extensions.MyTranslator."):
			def propuneMarimea():
				try:
					from Components.HdsSubtitrariAspect import myTranslatorPropune
					myTranslatorPropune(self)
				except Exception as e:
					print("[Screen] MyTranslator: %s" % type(e).__name__)
			self.onFirstExecBegin.append(propuneMarimea)

		self.onShow = [ ]
		self.onHide = [ ]
		if self.skinName == "IPAudioPlusScreen":
			def verificaSunet():
				from Components.HdsIPAudio import urmarestePornireaPlus
				urmarestePornireaPlus(self)
			self.onFirstExecBegin.append(verificaSunet)

		self.execing = False
		
		self.shown = True
		# already shown is false until the screen is really shown (after creation)
		self.already_shown = False

		self.renderer = [ ]

		# in order to support screens *without* a help,
		# we need the list in every screen. how ironic.
		self.helpList = [ ]

		self.close_on_next_exec = None

		# stand alone screens (for example web screens)
		# don't care about having or not having focus.
		self.stand_alone = False
		self.keyboardMode = None

		# Plugins written for other images (FileCommander file manager): mandatoryWidgets
		# = elements without which a skin screen is rejected there and the one written in the code is used;
		# our skins do not have those plugins' screens, so the list is only preserved here.
		# enableHelp=True: HELP key opens screen help (helpList), like in HelpableScreen; key_help is the key
		# label, which their skins show. The context is ours, HelpActions (data/keymap.xml).
		self.mandatoryWidgets = mandatoryWidgets
		if enableHelp:
			from Components.ActionMap import ActionMap
			from Components.Sources.StaticText import StaticText
			self["helpActions"] = ActionMap(["HelpActions"], {"displayHelp": self.showHelp})
			self["key_help"] = StaticText(_("HELP"))

	def showHelp(self):
		"""Screen help (rows added by HelpableActionMap in helpList), like HelpableScreen"""
		from Screens.HelpMenu import HelpMenu
		self.session.openWithCallback(self.callHelpAction, HelpMenu, self.helpList)

	def callHelpAction(self, *args):
		if args:
			(actionmap, context, action) = args
			actionmap.action(context, action)

	def saveKeyboardMode(self):
		rcinput = eRCInput.getInstance()
		self.keyboardMode = rcinput.getKeyboardMode()

	def setKeyboardModeAscii(self):
		rcinput = eRCInput.getInstance()
		rcinput.setKeyboardMode(rcinput.kmAscii)

	def setKeyboardModeNone(self):
		rcinput = eRCInput.getInstance()
		rcinput.setKeyboardMode(rcinput.kmNone)

	def restoreKeyboardMode(self):
		rcinput = eRCInput.getInstance()
		if self.keyboardMode is not None:
			rcinput.setKeyboardMode(self.keyboardMode)

	def execBegin(self):
		# A previous screen warning does not belong to the opening window.
		modulBara = sys.modules.get("Screens.InfoBar")
		bara = getattr(getattr(modulBara, "InfoBar", None), "instance", None)
		semn = getattr(bara, "unhandledKeyDialog", None)
		if semn is not None and semn is not self:
			semn.hide()
		self.active_components = [ ]
		if self.close_on_next_exec is not None:
			tmp = self.close_on_next_exec
			self.close_on_next_exec = None
			self.execing = True
			self.close(*tmp)
		else:
			single = self.onFirstExecBegin
			self.onFirstExecBegin = []
			for x in self.onExecBegin + single:
				try:
					_apelEcran(x)
				except Exception:
					from Components.HdsPluginExtern import ascultatorCazut
					if not ascultatorCazut(x):
						raise
					return
				if not self.stand_alone and self.session.current_dialog != self:
					return

#			assert self.session == None, "a screen can only exec once per time"
#			self.session = session

			for val in list(dict.values(self)) + self.renderer:
				val.execBegin()
				if not self.stand_alone and self.session.current_dialog != self:
					return
				self.active_components.append(val)

			self.execing = True
	
			for x in self.onShown:
				_apelEcran(x)
	
	def execEnd(self):
		active_components = self.active_components
		if active_components is None:
			# ended already (a screen opened before the closed one had left, see Session.hdsTerminaInchiderea in mytest.py); ended a second time, it stopped the interface
			print("[Screen] execEnd twice: %s" % type(self).__name__)
			return
#		for (name, val) in self.items():
		self.active_components = None
		for val in active_components:
			val.execEnd()
#		assert self.session != None, "execEnd on non-execing screen!"
#		self.session = None
		self.execing = False
		for x in list(getattr(self, "onExecEnd", ())):
			x()
	
	# never call this directly - it will be called from the session!
	def doClose(self):
		self.closing = True
		self.hide()
		for x in self.onClose:
			x()
		
		# fixup circular references
		del self.helpList
		GUISkin.close(self)

		# first disconnect all render from their sources.
		# we might split this out into a "unskin"-call,
		# but currently we destroy the screen afterwards
		# anyway.
		for val in self.renderer:
			val.disconnectAll()  # disconnected converter/sources and probably destroy them. Sources will not be destroyed.

		del self.session
		for (name, val) in list(dict.items(self)):
			val.destroy()
			del self[name]

		self.renderer = [ ]

		# really delete all elements now
		self.__dict__.clear()
	
	def close(self, *retval):
		if not self.execing:
			self.close_on_next_exec = retval
		else:
			self.session.close(self, *retval)

	def setFocus(self, o):
		self.instance.setFocus(o.instance)

	# HDSatelit 0.7.4 (OE-Alliance): window animation, requested by plugins (usually setAnimationMode(0) on their
	# windows that appear frequently): 0x00 off, 0x01 on show, 0x10 on hide, 0x11 both (Components/HdsAnimatiiFerestre.py)
	def setAnimationMode(self, mode):
		if self.instance:
			self.instance.setAnimationMode(mode)

	def show(self):
		if (self.shown and self.already_shown) or not self.instance:
			return
		self.shown = True
		self.already_shown = True
		self.instance.show()
		mod_joc = sys.modules.get("Components.HdsModJoc")
		if mod_joc is not None:
			mod_joc.screen(self, True)
		for x in self.onShow:
			x()
		for val in list(dict.values(self)) + self.renderer:
			if isinstance(val, GUIComponent) or isinstance(val, Source):
				val.onShow()

	def hide(self):
		if not self.shown or not self.instance:
			return
		self.shown = False
		self.instance.hide()
		mod_joc = sys.modules.get("Components.HdsModJoc")
		if mod_joc is not None:
			mod_joc.screen(self, False)
		for x in self.onHide:
			x()
		for val in list(dict.values(self)) + self.renderer:
			if isinstance(val, GUIComponent) or isinstance(val, Source):
				val.onHide()

	def __repr__(self):
		return str(type(self))

	# HDSatelit: signatures from other images (plugins written for them): setTitle(title, showPath) (menu path is not shown
	# for us), screen snapshot (setImage/getImage: name is kept, our skins do not have the screen snapshot)
	def setTitle(self, title, showPath=True):
		GUISkin.setTitle(self, title)

	title = property(lambda self: self.getTitle(), lambda self, titlu: self.setTitle(titlu))

	def setImage(self, image, source=None):
		self.screenImage = image
		# Themes from other images place "Image" (screen snapshot) here; only under a foreign, hidden theme (HdsNumeStandard)
		try:
			from Components.HdsNumeStandard import adauga
			from Components.Pixmap import Pixmap
			adauga(self, "Image", Pixmap, ascuns=True)
		except Exception as e:
			print("[Screen] Image: %r" % (e,))

	def getImage(self):
		return getattr(self, "screenImage", None)

	def callLater(self, function):
		"""function() on the next pass of the main loop"""
		from enigma import eTimer
		self.__ceasMaiTarziu = eTimer()
		self.__ceasMaiTarziu.callback.append(function)
		self.__ceasMaiTarziu.start(0, True)

	def getRelatedScreen(self, name):
		if name == "session":
			return self.session.screen
		elif name == "parent":
			return self.parent
		elif name == "global":
			return self.global_screen
		else:
			return None

class ScreenSummary(Screen):
	"""The small screen of a plugin on the display of the receiver: the clock and the title of the screen, unless the theme has its own <name>Summary."""
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="global.CurrentTime" render="Label" position="0,0" size="132,20" font="Regular;16" halign="center" valign="center">
			<convert type="ClockToText">WithSeconds</convert>
		</widget>
		<widget source="Title" render="Label" position="0,24" size="132,40" font="Regular;18" halign="center" valign="center" />
	</screen>"""

	def __init__(self, session, parent):
		from Components.Sources.StaticText import StaticText
		Screen.__init__(self, session, parent=parent)
		titlu = parent.getTitle() if hasattr(parent, "getTitle") else ""
		self["Title"] = StaticText(titlu)
		nume = parent.skinName if isinstance(parent.skinName, list) else [parent.skinName]
		self.skinName = ["%sSummary" % x for x in nume] + ["%s_summary" % x for x in nume] + ["ScreenSummary"]
		self.skin = parent.__dict__.get("skinSummary", self.skin)
