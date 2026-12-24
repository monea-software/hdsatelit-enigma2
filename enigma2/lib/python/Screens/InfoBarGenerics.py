# Modified by moneasoftware.com and hdsatelit.com, 2026
from .ChannelSelection import ChannelSelection, BouquetSelector, SilentBouquetSelector

from Components.ActionMap import ActionMap, HelpableActionMap
from Components.ActionMap import NumberActionMap
from Components.Harddisk import harddiskmanager
from Components.Input import Input
from Components.Label import Label
from Components.PluginComponent import plugins
from Components.ServiceEventTracker import ServiceEventTracker
from Components.Sources.Boolean import Boolean
from Components.config import config, ConfigBoolean, ConfigClock, ConfigSelection
from Components.SystemInfo import SystemInfo
from Components.UsageConfig import preferredInstantRecordPath, defaultMoviePath
from .EpgSelection import EPGSelection
from Plugins.Plugin import PluginDescriptor

from .Screen import Screen
from Screens.ChoiceBox import ChoiceBox
from Screens.HdsDishMotor import HdsDishMotor
from Screens.EventView import EventViewEPGSelect, EventViewSimple
from Screens.InputBox import InputBox
from Screens.MessageBox import MessageBox
from Screens.MinuteInput import MinuteInput
from Screens.TimerSelection import TimerSelection
from Screens.PictureInPicture import PictureInPicture
from Screens.SubtitleDisplay import SubtitleDisplay
from Screens.RdsDisplay import RdsInfoDisplay, RassInteractive
from Screens.TimeDateInput import TimeDateInput
from Screens.UnhandledKey import UnhandledKey
from ServiceReference import ServiceReference

from Tools import Notifications
from Tools.Directories import fileExists

from enigma import eTimer, eServiceCenter, eDVBServicePMTHandler, iServiceInformation, \
	iPlayableService, eServiceReference, eEPGCache, eActionMap

from time import time, localtime, strftime
from time import monotonic as _hdsMonoton
from bisect import insort

def _hdsPregatesteReleulT2():
	"""ZAP1812A (18.12.2026): the DVB-T2 relay (Hds/DabT2) checks every zap of a plain satellite channel against its list of
	carrier transponders (T2-MI feeds) and the lamedb transponders; the first zap after the boot read both on the interface
	thread, right after it appeared (~43.000 calls on the PC cost gate, poarta_cost_pc.py). Read here, in the boot stage
	(hdsEtapaLista), before the interface (Eduard 14.12: the boot prepares everything); the zap then uses the copies in
	memory, read again only when they change (Controlor.lista, lamedb.transpondere_receptor). Without the relay
	installed: nothing."""
	try:
		import sys
		if "Hds.DabT2.coordonator" not in sys.modules:
			return
		from Hds.DabT2 import coordonator, lamedb
		controlori = list(getattr(coordonator.obtine(), "controlori", {}).values())
		if not controlori:
			return
		lamedb.transpondere_t2mi()
		for controlor in controlori:
			citeste = getattr(controlor, "lista", None)
			if callable(citeste):
				citeste()
	except Exception as eroare:
		print("[InfoBar] etapa, lista releului DVB-T2: %s" % type(eroare).__name__)


# imported at boot stage (hdsEtapaLista), not at first list opening (VDU1612A)
_HDS_MODULE_PRIMA_LISTA = ("Components.HdsIptvClasic", "Components.HdsRadioDate")

from RecordTimer import RecordTimerEntry, RecordTimer

# hack alert!
from .Menu import MainMenu, mdom


def __getattr__(nume):
	# Keep the public import for extensions without loading the dialog at boot.
	if nume == "SecondInfoBar":
		from Screens.SecondInfoBar import SecondInfoBar
		return SecondInfoBar
	raise AttributeError(nume)


class _StreamRelayLaCerere(object):
	"""HDSatelit 0.7.0: `streamrelay`, the name under which plugins and web interfaces written for other images search
	for Stream Relay (checkService, streamrelayChecker, reload, toggle, data). The module (Components/HdsStreamRelay.py)
	loads only at the first use of a name, so importing this file costs nothing extra."""

	def __getattr__(self, nume):
		if nume.startswith("__"):
			raise AttributeError(nume)
		from Components import HdsStreamRelay
		return getattr(HdsStreamRelay.releu(), nume)


streamrelay = _StreamRelayLaCerere()

class InfoBarDish:
	def __init__(self):
		# HDSatelit: instead of the small border with a blinking picture (Screens/Dish.py, kept for skins
		# that request it by name), the panel with direction, degrees, satellites and the rotating antenna.
		self.dishDialog = self.session.instantiateDialog(HdsDishMotor)
		# 0.7.4: the panel has zPosition 150 in skin, above the menus; while another screen is over the bar (menu, channel
		# list, settings: execEnd) it stays hidden, and when the bar is in front again (execBegin) it can appear again
		self.onExecBegin.append(self.hdsPanouMotorInFata)
		self.onExecEnd.append(self.hdsPanouMotorInSpate)

	def hdsPanouMotorInFata(self):
		self.dishDialog.hdsInFata(True)

	def hdsPanouMotorInSpate(self):
		self.dishDialog.hdsInFata(False)

class InfoBarUnhandledKey:
	def __init__(self):
		self.unhandledKeyDialog = self.session.instantiateDialog(UnhandledKey)
		self.hideUnhandledKeySymbolTimer = eTimer()
		self.hideUnhandledKeySymbolTimer.callback.append(self.unhandledKeyDialog.hide)
		self.checkUnusedTimer = eTimer()
		self.checkUnusedTimer.callback.append(self.checkUnused)
		self.onLayoutFinish.append(self.unhandledKeyDialog.hide)
		eActionMap.getInstance().bindAction('', -0x7FFFFFFF, self.actionA) #highest prio
		eActionMap.getInstance().bindAction('', 0x7FFFFFFF, self.actionB) #lowest prio
		# HDSatelit: Back key without purpose on the current screen does EXIT (actionInapoi); just before it actionB
		eActionMap.getInstance().bindAction('', 0x7FFFFFFF - 1, self.actionInapoi)
		self.inapoiNefolosita = None
		# Give the active YouTube list or player first refusal before generic Back handlers.
		eActionMap.getInstance().bindAction('', -0x7FFFFFFF + 1, self.actionInapoiYouTube)
		self.inapoiYouTube = None
		self.flags = (1<<1);
		self.uflags = 0;
		self.hdsTasteApasate = {}
		self.hdsTastaIncheiata = None

	#this function is called on every keypress!
	def actionA(self, key, flag):
		from Components.HdsMouseEcran import gestMouseActiv
		# Modifiers, reserved code, and mouse events are not unused keys.
		if gestMouseActiv():
			if flag == 0:
				self.flags = self.uflags = 0
			return 0
		if key <= 0 or key in (29, 42, 54, 56, 97, 100, 125, 126) or 0x100 <= key < 0x160 or flag not in (0, 1, 2, 3):
			return 0
		if flag == 0:
			self.flags = self.uflags = 0
			self.hdsTasteApasate[key] = [0, 0, self.session.current_dialog]
		self.flags |= 1 << flag
		apasare = self.hdsTasteApasate.get(key)
		if apasare is not None:
			apasare[0] |= 1 << flag
			if flag == 1:
				self.hdsTastaIncheiata = (key, apasare)
				self.checkUnusedTimer.start(0, True)
		return 0

	#this function is only called when no other action has handled this key
	def actionB(self, key, flag):
		from Components.HdsMouseEcran import gestMouseActiv
		apasare = self.hdsTasteApasate.get(key)
		if not gestMouseActiv() and apasare is not None and flag in (0, 1, 2, 3):
			self.uflags |= 1 << flag
			apasare[1] |= 1 << flag

	# HDSatelit 0.7.4 (Eduard, 12.11.2026: "cannot exit menu when pressing back"): the remote control Back key (KEY_BACK
	# 158, "RECALL" on Octagon SF8008 and SF8008 MINI; KEY_LAST 405, "BACK" on Uclan Ustym 4K PRO; other models lack it)
	# performs EXIT where the current screen does not assign it another role. Where it has a role (previous channel in the
	# bar, subchannels, on-screen keyboard, hotkeys, browser and HbbTV apps, which take the key first), a higher-level binding
	# takes it and the key does not reach here. Only what no one else has taken reaches here: the press is remembered, and
	# upon release (so that release-based bindings, flags="b", also get their turn), a full EXIT (press and release) is
	# sent. Back key presses are captured (1) so that the unused key symbol does not appear: the key performs EXIT.
	TASTE_INAPOI = (158, 405)  # KEY_BACK, KEY_LAST
	KEY_EXIT = 174
	DISPOZITIV_INAPOI = "dreambox advanced remote control (native)"

	def actionInapoiYouTube(self, key, flag):
		if flag == 0:
			self.inapoiYouTube = None
		if key != 158:
			return 0
		if flag == 0:
			ecran = getattr(self.session, "current_dialog", None)
			if not getattr(ecran, "execing", False) or getattr(ecran, "closing", False):
				return 0
			# Use each screen's own exit action, including history, overlays and stop confirmation.
			# Keep editing, browser navigation and live TV on their original paths.
			modul, nume = type(ecran).__module__, type(ecran).__name__
			if modul == "Screens.HdsYouTube" and nume in ("HdsYouTube", "HdsYouTubeRedare"):
				context, actiune = "OkCancelActions", "cancel"
			elif modul == "Plugins.Extensions.YouTube.YouTubeUi" and nume in ("YouTubeMain", "YouTubePlayer"):
				context, actiune = (("WizardActions", "back") if nume == "YouTubeMain"
					else ("MoviePlayerActions", "leavePlayer"))
			else:
				return 0
			iesiri = []
			for harta in dict.values(ecran) if isinstance(ecran, dict) else ecran.values():
				if not isinstance(harta, ActionMap) or not harta.enabled or not harta.exec_active or not harta.bound:
					continue
				if context in harta.contexts and actiune in harta.actions and actiune not in harta.disbledActions:
					iesiri.append((harta.prio, harta))
			if not iesiri:
				return 0
			self.inapoiNefolosita = None
			self.inapoiYouTube = (ecran, min(iesiri, key=lambda x: x[0])[1], context, actiune)
			return 1
		apasare = self.inapoiYouTube
		if apasare is None:
			return 0
		if flag == 1:
			# Clear before call: this may close the screen or open a dialog.
			self.inapoiYouTube = None
			ecran, harta, context, actiune = apasare
			if (getattr(self.session, "current_dialog", None) is ecran and getattr(ecran, "execing", False)
					and not getattr(ecran, "closing", False) and harta.enabled and harta.exec_active
					and harta.bound and any(harta is h for h in (dict.values(ecran) if isinstance(ecran, dict) else ecran.values()))
					and actiune in harta.actions and actiune not in harta.disbledActions):
				harta.action(context, actiune)
		return 1

	def actionInapoi(self, key, flag):
		if key not in self.TASTE_INAPOI:
			return 0
		if flag == 0:
			self.inapoiNefolosita = key
			return 1
		if self.inapoiNefolosita != key:
			return 0
		if flag == 1:
			self.inapoiNefolosita = None
			harta = eActionMap.getInstance()
			harta.keyPressed(self.DISPOZITIV_INAPOI, self.KEY_EXIT, 0)
			harta.keyPressed(self.DISPOZITIV_INAPOI, self.KEY_EXIT, 1)
		return 1

	def checkUnused(self):
		incheiata, self.hdsTastaIncheiata = self.hdsTastaIncheiata, None
		if incheiata is None:
			return
		key, apasare = incheiata
		if self.hdsTasteApasate.get(key) is apasare:
			del self.hdsTasteApasate[key]
		if apasare[0] & 3 == 3 and apasare[0] == apasare[1] and apasare[2] is self.session.current_dialog:
			print("[Intrare] tasta fara actiune: %d, ecran: %s" % (key, type(apasare[2]).__name__))
			self.unhandledKeyDialog.show()
			self.hideUnhandledKeySymbolTimer.start(2000, True)

	def showUnhandledKey(self):
		"""unused key symbol, also requested by plugins written for other images (InfoBar.instance.showUnhandledKey(),
		FileCommander on OK with nothing to choose)"""
		self.unhandledKeyDialog.show()
		self.hideUnhandledKeySymbolTimer.start(2000, True)

class InfoBarShowHide:
	""" InfoBar show/hide control, accepts toggleShow and hide actions, might start
	fancy animations. """
	STATE_HIDDEN = 0
	STATE_HIDING = 1
	STATE_SHOWING = 2
	STATE_SHOWN = 3

	def __init__(self):
		self["ShowHideActions"] = ActionMap( ["InfobarShowHideActions"] ,
			{
				"toggleShow": self.toggleShow,
				"hide": self.hdsIesirePrivire,
			}, 1) # lower prio to make it possible to override ok and cancel..

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.serviceStarted,
			})

		self.__state = self.STATE_SHOWN
		self.__locked = 0

		self.secondInfoBarScreen = None
		self._hdsSecondaLucrare = None
		self._hdsSecondaEcran = None
		self._hdsSecondaCheie = None
		self._hdsSecondaEsecuri = 0
		self._hdsSecondaCeruta = False
		self._hdsSecondaOprita = False
		self._hdsSecondaCeas = eTimer()
		self._hdsSecondaCeas.callback.append(self._hdsSecondaPregateste)
		from sys import modules
		profil = getattr(modules.get("Components.HdsPaznic"), "memoriePutina", None)
		self._hdsSecondaLaCerere = bool(profil and profil())
		if not self._hdsSecondaLaCerere:
			self._hdsSecondaCeas.start(1, True)

		self.hideTimer = eTimer()
		self.hideTimer.callback.append(self.doTimerHide)
		self.startHideTimer()

		self.onShow.append(self.__onShow)
		self.onHide.append(self.__onHide)
		# API1 (0.8.0): plugin functions called on showing (True) and hiding (False) the bar, as in OE-Alliance
		# (Bitrate and skin settings plugins: connectShowHideNotifier / disconnectShowHideNotifier)
		self.onShowHideNotifiers = []
		# The mixin also belongs to MoviePlayer: closing it cancels preparation and releases the dialog.
		self.onClose.append(self.__hdsCuratenieSecondInfoBar)

	def _hdsSecondaSemn(self):
		from Tools import HdsCautareTema
		s = self.session.desktop.size()
		return (HdsCautareTema._generatie, config.skin.primary_skin.value,
			config.osd.language.value, s.width(), s.height(),
			getattr(getattr(config.usage, "hds_bara_ip_local", None), "value", False),
			getattr(getattr(config.usage, "hds_postere", None), "value", False))

	def _hdsSecondaElibereaza(self):
		lucrare, self._hdsSecondaLucrare = self._hdsSecondaLucrare, None
		ecran, self._hdsSecondaEcran = self._hdsSecondaEcran, None
		if lucrare is not None:
			lucrare["anuleaza"]()
		if ecran is not None:
			self.session.deleteDialog(ecran)
		vechi, self.secondInfoBarScreen = self.secondInfoBarScreen, None
		if vechi is not None:
			self.session.deleteDialog(vechi)

	def _hdsSecondaPregateste(self):
		if self._hdsSecondaOprita:
			return
		if self._hdsSecondaLaCerere and not self._hdsSecondaCeruta:
			return
		semn = self._hdsSecondaSemn()
		if semn != self._hdsSecondaCheie:
			vizibila = self._hdsSecondaVizibila()
			self._hdsSecondaCeruta |= vizibila
			self._hdsSecondaElibereaza()
			if vizibila and self.execing:
				self.show()
				self.hideTimer.stop()
			self._hdsSecondaCheie = semn
			self._hdsSecondaEsecuri = 0
		if self.secondInfoBarScreen is None and self._hdsSecondaLucrare is None:
			from Tools.HdsRaspunsTaste import cedeaza_interfata
			if cedeaza_interfata(self._hdsSecondaCeas, fundal=not self._hdsSecondaCeruta):
				return
			import skin
			ecran = None
			try:
				# Keep construction on the GUI thread, after yielding to pending keys.
				from Screens.SecondInfoBar import SecondInfoBar
				ecran = self.session.create(SecondInfoBar, ())
				if ecran is None:
					raise RuntimeError("SecondInfoBar: fabrica fara ecran")
				ecran.hdsProprietar = self
				self._hdsSecondaEcran = ecran
				self._hdsSecondaLucrare = skin.pregatesteEcranInEtape(ecran, self.session.desktop,
					lambda gata: self._hdsSecondaGata(gata, semn), self._hdsSecondaEsuata,
					fundal=lambda: not self._hdsSecondaCeruta)
				self._hdsSecondaLucrare["grupeazaLaCerere"] = not self._hdsSecondaLaCerere
			except Exception as eroare:
				self._hdsSecondaEsuata(ecran, eroare)
				return
		# On-demand dialogs check the theme and language on the next request.
		if not self._hdsSecondaLaCerere:
			self._hdsSecondaCeas.start(1000, True)

	def _hdsSecondaGata(self, ecran, semn):
		if ecran is not self._hdsSecondaEcran:
			return
		self._hdsSecondaLucrare = None
		if self._hdsSecondaOprita or semn != self._hdsSecondaSemn():
			self._hdsSecondaElibereaza()
			if not self._hdsSecondaOprita:
				self._hdsSecondaCeas.start(1, True)
			return
		self._hdsSecondaEcran = None
		self.secondInfoBarScreen = ecran
		self._hdsSecondaEsecuri = 0
		ecran.hide()
		if self._hdsSecondaCeruta:
			self.hdsArataADoua()

	def _hdsSecondaEsuata(self, ecran, eroare):
		if ecran is not None and ecran is not self._hdsSecondaEcran:
			return
		self._hdsSecondaEsecuri += 1
		if self._hdsSecondaEsecuri == 1:
			print("[SecondInfoBar] pregatirea: %s" % type(eroare).__name__)
		self._hdsSecondaLucrare = None
		if ecran is not None and ecran is self._hdsSecondaEcran:
			import skin
			if getattr(ecran, "hdsSursaTema", None) in getattr(skin, "dosareSkinStraine", ()):
				# Same reserve as Session, but rebuilt through slices.
				skin.ecranFaraTema(ecran)
			self._hdsSecondaEcran = None
			self.session.deleteDialog(ecran)
		# Cooperative resume, without synchronous readSkin hidden in the first key.
		if not self._hdsSecondaOprita:
			self._hdsSecondaCeas.start(min(30000, 1000 * (2 ** min(5, self._hdsSecondaEsecuri - 1))), True)

	def __hdsCuratenieSecondInfoBar(self):
		self._hdsSecondaOprita = True
		self._hdsSecondaCeruta = False
		self._hdsSecondaCeas.stop()
		self._hdsSecondaElibereaza()

	# HDSatelit: the second bar (technical page, SecondInfoBar) no longer has a duration. It stays on
	# screen until OK or EXIT (its keys, Screens/SecondInfoBar.py) or until another screen opens (Session.execEnd
	# hides InfoBar, therefore it too, via hide() below). The hideTimer timer is only for the first bar.
	def _hdsSecondaVizibila(self):
		return bool(getattr(self, "secondInfoBarScreen", None) and self.secondInfoBarScreen.shown)

	def serviceStarted(self):
		# zap while the second bar is visible (0 key, web, timer, auto-zap): it remains open and is refreshed for the
		# new service (its converters receive evStart; pages take it from 1). We do not close it: it
		# would also close upon a restart of the same service, without the user having pressed OK or EXIT. doShow() shows
		# the first bar only when the two do not overlap on screen.
		if self.execing:
			if config.usage.show_infobar_on_zap.value:
				self.doShow()

	def __onShow(self):
		self.__state = self.STATE_SHOWN
		self._hdsAnuntaAratarea(True)
		self.startHideTimer()

	def _hdsAnuntaAratarea(self, aratata):
		for fnc in list(getattr(self, "onShowHideNotifiers", ())):
			try:
				fnc(aratata)
			except Exception as e:
				print("[InfoBarGenerics] onShowHideNotifiers %r: %s" % (fnc, e))

	def connectShowHideNotifier(self, fnc):
		if fnc not in self.onShowHideNotifiers:
			self.onShowHideNotifiers.append(fnc)

	def disconnectShowHideNotifier(self, fnc):
		if fnc in self.onShowHideNotifiers:
			self.onShowHideNotifiers.remove(fnc)

	def startHideTimer(self):
		if getattr(self, "_hdsSecondaLaCerere", False) and self._hdsSecondaCeruta:
			return
		if getattr(self, "_hdsSecondaCeruta", False):
			return
		if self.__state == self.STATE_SHOWN and not self.__locked:
			# seconds from the chosen value (the list also has 12, 15, 20, 30 s, so the position is no longer the number of seconds)
			try:
				secunde = int(config.usage.infobar_timeout.value)
			except (TypeError, ValueError):
				secunde = 8
			if secunde > 0:
				self.hideTimer.start(secunde * 1000, True)

	def __onHide(self):
		self.__state = self.STATE_HIDDEN
		self._hdsAnuntaAratarea(False)

	def _hdsBareSuprapuse(self):
		"""True when the first and second bars overlap on screen, according to the windows placed by the active skin (their actual
		position and size). Without windows or on error: True (the first bar does not sit over the second)."""
		try:
			a = self.instance
			b = self.secondInfoBarScreen.instance
			pa, sa, pb, sb = a.position(), a.size(), b.position(), b.size()
			ax, ay, aw, ah = pa.x(), pa.y(), sa.width(), sa.height()
			bx, by, bw, bh = pb.x(), pb.y(), sb.width(), sb.height()
		except Exception:
			return True
		if min(aw, ah, bw, bh) <= 0:
			return True
		return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah

	def doShow(self):
		# automatic displays of the first bar (zap, new broadcast, after scrolling) do not close the second bar. HDSatelit
		# when the skin places them without overlap (second bar as a window above), the first bar also
		# shows, with its timer (doTimerHide then hides only the first bar), so that the new channel name is visible; when
		# they overlap (second bar full screen) only the second remains, which refreshes itself for the new service
		# (its header has the channel number and name).
		if self._hdsSecondaVizibila() and self._hdsBareSuprapuse():
			return
		self.show()
		self.startHideTimer()

	def doTimerHide(self):
		self.hideTimer.stop()
		if getattr(self, "_hdsSecondaLaCerere", False) and self._hdsSecondaCeruta:
			return
		# A queued timeout or an automatic zap must not cancel an explicit OK.
		if getattr(self, "_hdsSecondaCeruta", False):
			return
		# hides only the first bar; the second closes only from its own keys
		if self.__state == self.STATE_SHOWN:
			if self._hdsSecondaVizibila():
				Screen.hide(self)
			else:
				self.hide()

	def hide(self):
		self._hdsSecondaCeruta = False
		if getattr(self, "_hdsSecondaLaCerere", False):
			self._hdsSecondaCeas.stop()
			if self._hdsSecondaLucrare is not None:
				self._hdsSecondaElibereaza()
		if hasattr(self, "secondInfoBarScreen") and self.secondInfoBarScreen and self.secondInfoBarScreen.shown:
			self.secondInfoBarScreen.hide()
		Screen.hide(self)

	def hdsInchidePipLaIesire(self):
		"""EXIT closes PiP only from viewing, with the live bar in front."""
		if (not isinstance(self, InfoBarChannelSelection) or not self.execing
			or self.session.current_dialog is not self or self._hdsSecondaVizibila()
			or not getattr(self.session, "pipshown", False)):
			return False
		if getattr(self.servicelist, "dopipzap", False):
			self.servicelist.togglePipzap()
		self.showPiP()
		return True

	def hdsScoateFixarea(self):
		# EXIT from any bar releases only the lock added by pinning.
		if getattr(self, "hdsBaraFixa", False):
			self.hdsBaraFixa = False
			self.unlockShow()
			self.hideTimer.stop()

	def hdsIesirePrivire(self):
		if not self.hdsInchidePipLaIesire():
			radio = getattr(self, "hdsRadio", None)
			if (radio is not None and getattr(radio, "numai_sunet", False) and radio.vizibil
					and radio._inFata() and radio.iesire()):
				return
			# getattr: tests on PC copy only some methods to a test bar
			arata = getattr(self, "hdsExitArataBara", None)
			if arata is not None and arata():
				return
			self.hdsScoateFixarea()
			self.hide()

	def keyHide(self):
		"""Names from other images (OE-Alliance) for EXIT on the bar; external skins request it (Obsidian FHD 1.8.0, timeshift.py):
		without it, the skin gave an error and message on screen at every startup and channel change (AS148, 0.8.0)."""
		return self.hdsIesirePrivire()

	def hdsExitArataBara(self):
		"""NEU9: with "EXIT while watching TV" = "show" (Components/HdsTasteRapide, hds_exit_privire), EXIT on the live bar with nothing
		on screen (bar and second bar hidden, bar in front) shows the bar, like OK. Factory (hide) does nothing: EXIT hides it.
		True if it showed it."""
		try:
			from Components.HdsTasteRapide import optiune
			if optiune("hds_exit_privire") != "arata":
				return False
		except Exception as e:
			print("[InfoBarGenerics] EXIT la privit: %s" % e)
			return False
		if (not isinstance(self, InfoBarChannelSelection) or not self.execing
				or self.session.current_dialog is not self or self._hdsSecondaVizibila()
				or self.__state != self.STATE_HIDDEN):
			return False
		self.show()
		return True

	def toggleShow(self):
		# The OK option belongs only to the channel bar, while it is the active screen.
		lista = getattr(self, "_hdsListaDinOk", None)
		if lista is not None and lista():
			return
		iptv = getattr(self, "_hdsIptvClasic", None)
		if iptv is not None and iptv(mini=True):
			return
		if getattr(self, "_hdsSecondaCeruta", False):
			self._hdsSecondaCeruta = False
			self.hide()
			self.hideTimer.stop()
			return
		if self.__state == self.STATE_SHOWN:
			self.hdsArataADoua()
		elif hasattr(self, "secondInfoBarScreen") and self.secondInfoBarScreen and self.secondInfoBarScreen.shown:
			self.secondInfoBarScreen.hide()
			self.hideTimer.stop()
		elif self.__state == self.STATE_HIDDEN:
			self.show()

	def hdsEtapaSeconda(self):
		"""VDU1412A 20:40 (Eduard 20:32, Components/HdsEtapaPornire.py): the second bar is built entirely before the interface
		is shown, not in slices after it. Hidden (not requested by the user, so _hdsSecondaGata does not show it).
		True = ready."""
		if getattr(self, "_hdsSecondaOprita", False) or not hasattr(self, "_hdsSecondaCeas"):
			return False
		if self._hdsSecondaLaCerere:
			return self.secondInfoBarScreen is not None
		self._hdsSecondaCeas.stop()
		# A key pressed during startup (still in queue) delays preparation startup once (cedeaza_interfata); not a second time.
		for _i in range(2):
			if self.secondInfoBarScreen is not None or self._hdsSecondaLucrare is not None:
				break
			self._hdsSecondaPregateste()
			self._hdsSecondaCeas.stop()
		lucrare = self._hdsSecondaLucrare
		if lucrare is not None:
			lucrare["termina"]()
		gata = self.secondInfoBarScreen is not None
		if not gata and not self._hdsSecondaOprita:
			# Reserve: slices after the interface (as before the stage).
			self._hdsSecondaCeas.start(1, True)
		else:
			# Only observing skin/language change, as after a slice-based preparation.
			self._hdsSecondaCeas.start(1000, True)
		return gata

	def hdsArataADoua(self):
		"""Show the second bar without the first, like OK from the first bar. Called by the second bar after a screen
		opened from it (timer, guide, broadcast menu): Session.execEnd hid the bar, and execBegin shows only the first."""
		if not self.execing or getattr(self, "_hdsSecondaOprita", False):
			return False
		second = getattr(self, "secondInfoBarScreen", None)
		schimbata = hasattr(self, "_hdsSecondaCheie") and self._hdsSecondaCheie != self._hdsSecondaSemn()
		if second is None or schimbata:
			# Keep the first bar responsive while the GUI timer builds the second.
			# Wake an existing job immediately, including one paused after a key.
			self._hdsSecondaCeruta = True
			self.hideTimer.stop()
			lucrare = getattr(self, "_hdsSecondaLucrare", None)
			if schimbata or lucrare is None:
				self._hdsSecondaCeas.start(1, True)
			else:
				lucrare["ceas"].start(1, True)
			return True
		self._hdsSecondaCeruta = False
		Screen.hide(self)
		self.__state = self.STATE_HIDDEN
		if not second.shown:
			second.show()
		self.hideTimer.stop()
		return True

	def lockShow(self):
		self.__locked = self.__locked + 1
		if self.execing:
			self.show()
			self.hideTimer.stop()

	def unlockShow(self):
		self.__locked = self.__locked - 1
		if self.execing:
			self.startHideTimer()

	def hdsComutaBaraFixa(self):
		"""Key with the "Fixed info bar" action (Components/HdsTasteRapide, CR4 0.7.8, tfrc LinuxSat 164191, TODO 18.11
		17:38): the first press shows the first bar and keeps it on screen, even during subsequent zaps, without a timer (lockShow);
		the second press of the same key removes and hides it. The bar duration chosen for all zaps remains untouched. EXIT
		hides it and removes it from fixed (hdsIesirePrivire); the state is not kept across a reboot."""
		if getattr(self, "hdsBaraFixa", False):
			self.hdsBaraFixa = False
			self.unlockShow()
			self.hideTimer.stop()
			self.hide()
			return False
		self.hdsBaraFixa = True
		second = getattr(self, "secondInfoBarScreen", None)
		if second is not None and second.shown:
			second.hide()
		self.lockShow()
		return True

#	def startShow(self):
#		self.instance.m_animation.startMoveAnimation(ePoint(0, 600), ePoint(0, 380), 100)
#		self.__state = self.STATE_SHOWN
#
#	def startHide(self):
#		self.instance.m_animation.startMoveAnimation(ePoint(0, 380), ePoint(0, 600), 100)
#		self.__state = self.STATE_HIDDEN

def _hdsAfisajCifre(cifre):
	"""HDSatelit: the front display shows the typed digits (Components/HdsAfisaj.py); None = window closed."""
	try:
		from Components import HdsAfisaj
		if cifre is None:
			HdsAfisaj.cifreGata()
		else:
			HdsAfisaj.cifre(cifre)
	except Exception as e:
		print("[NumberZap] afisajul din fata: %r" % (e,))

# HBV1312A (Emi2027, SF8008): the enigma2 loop (lib/base/ebase.cpp) runs timers that have reached their deadline first and
# only then reads keys. After an interface thread lock longer than the digit window, the window closed with „21” before „0”,
# pressed in time and waiting in the queue, was read. The window starts from the last RECEIVED digit: at the deadline, keys
# in the queue are read first (a short pass, over 0 ms, so the loop reaches poll), and if the timer arrived much later
# than it should have (interface locked), a few more short passes.
HDS_CIFRE_MS = 3000
HDS_CIFRE_INTARZIAT_MS = 150
HDS_CIFRE_GRATIE_MS = 200
HDS_CIFRE_GRATII = 5


class NumberZap(Screen):
	def quit(self):
		self.Timer.stop()
		_hdsAfisajCifre(None)
		self.close(0)

	def keyOK(self):
		self.Timer.stop()
		_hdsAfisajCifre(None)
		# SMG1512A: each digit received and the chosen number, in the log (forum 683: it can be seen if a missing digit reached the
		# interface; a digit without a turn here did not come from the remote)
		print("[NumberZap] numarul %s" % self["number"].getText())
		self.close(int(self["number"].getText()))

	def hdsPornesteFereastra(self, ms=HDS_CIFRE_MS):
		self.hdsAsteptat = ms
		self.hdsPornit = _hdsMonoton()
		self.Timer.start(ms, True)

	def hdsExpirat(self):
		"""Window timer: first a short pass, so keys already arrived are read; then it closes with the typed
		number, unless it arrived much too late (interface thread was locked): then one more short pass, at
		most HDS_CIFRE_GRATII times in total."""
		intarziere = (_hdsMonoton() - self.hdsPornit) * 1000 - self.hdsAsteptat
		if self.hdsGratii == 0 or (intarziere > HDS_CIFRE_INTARZIAT_MS and self.hdsGratii < HDS_CIFRE_GRATII):
			self.hdsGratii += 1
			self.hdsPornesteFereastra(HDS_CIFRE_GRATIE_MS)
			return
		self.keyOK()

	def keyNumberGlobal(self, number):
		self.hdsGratii = 0
		self.hdsPornesteFereastra()		#reset timer
		self.field = self.field + str(number)
		print("[NumberZap] cifra %s -> %s" % (number, self.field))
		self["number"].setText(self.field)
		_hdsAfisajCifre(self.field)
		self.hdsNumeCanal()
		if len(self.field) >= 4:
			self.keyOK()

	def hdsNumeCanal(self):
		"""HDSatelit: next to the digits, the name of the starting channel and its bouquet (skin servicename and servicenumber widgets);
		without the search function (a plugin that opens NumberZap with two arguments) they remain empty."""
		if self.hdsCauta is None:
			return
		try:
			ref, buchet = self.hdsCauta(int(self.field))
			nume = ServiceReference(ref).getServiceName() if ref is not None else ""
		except Exception as e:
			print("[NumberZap] numele canalului: %r" % (e,))
			return
		if buchet is None:
			return
		self["servicename"].setText(nume or _("Niciun canal cu acest număr"))
		self["servicenumber"].setText(buchet or "")

	def __init__(self, session, number, hdsCauta=None):
		Screen.__init__(self, session)
		self.field = str(number)
		print("[NumberZap] prima cifra %s" % self.field)
		self.hdsCauta = hdsCauta

		self["channel"] = Label(_("Channel:"))

		self["number"] = Label(self.field)
		self["servicename"] = Label("")
		self["servicenumber"] = Label("")
		_hdsAfisajCifre(self.field)
		self.hdsNumeCanal()

		self["actions"] = NumberActionMap( [ "SetupActions" ],
			{
				"cancel": self.quit,
				"ok": self.keyOK,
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
			})

		self.Timer = eTimer()
		self.Timer.callback.append(self.hdsExpirat)
		self.hdsGratii = 0
		self.hdsPornesteFereastra()

class InfoBarNumberZap:
	""" Handles an initial number for NumberZapping """
	def __init__(self):
		self["NumberActions"] = NumberActionMap( [ "NumberActions"],
			{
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
			})

	def keyNumberGlobal(self, number):
#		print "You pressed number " + str(number)
		if number == 0:
			if isinstance(self, InfoBarPiP) and self.pipHandles0Action():
				self.pipDoHandle0Action()
			else:
				self.servicelist.recallPrevService()
		else:
			if "TimeshiftActions" in self and not self.timeshift_enabled:
				self.session.openWithCallback(self.numberEntered, NumberZap, number, self.hdsCanalDupaNumar)

	def numberEntered(self, retval):
#		print self.servicelist
		if retval > 0:
			self.zapToNumber(retval)

	def searchNumberHelper(self, serviceHandler, num, bouquet):
		servicelist = serviceHandler.list(bouquet)
		if not servicelist is None:
			while num:
				serviceIterator = servicelist.getNext()
				if not serviceIterator.valid(): #check end of list
					break
				# numbered signs (Fast Scan) take the place of a number, as in OE-Alliance
				playable = not (serviceIterator.flags & (eServiceReference.isMarker|eServiceReference.isDirectory)) or (serviceIterator.flags & eServiceReference.isNumberedMarker)
				if playable:
					num -= 1;
			if not num: #found service with searched number ?
				if serviceIterator.flags & eServiceReference.isMarker:
					# the number belongs to a sign (the operator does not use it): nothing starts, as in OE-Alliance
					return None, 0
				return serviceIterator, 0
		return None, num

	def hdsZapLaNumarRetea(self, number):
		"""HDSatelit: when the current list is a network list (operator cable, in its number order,
		Components/HdsRetele.py), digits lead to the channel with that operator number (23 = TVR 1), like on the operator
		receiver; a number the network does not have starts nothing. -> True if the number was handled here."""
		sl = self.servicelist
		if getattr(sl, "hdsReteaRadacinii", None) is None:
			return False
		try:
			root = sl.getRoot()
			if root is None:
				# after startup the list is not yet filled: the remembered location, if it is a network list
				capat = [x for x in (sl.lastroot.value or "").split(";") if x][-1:]
				if not capat or sl.hdsReteaRadacinii(eServiceReference(capat[0])) is None:
					return False
				sl.restoreRoot()
				root = sl.getRoot()
			# network file changed since list filling (a scan, a manually placed file): current numbers
			laZi = getattr(sl, "hdsReteaLaZi", None)
			if root is not None and laZi is not None:
				laZi()
				root = sl.getRoot()
			if root is None or sl.hdsReteaRadacinii(root) is None:
				return False
			ref = sl.hdsNumarInRetea(number)
		except Exception as e:
			print("[NumberZap] numarul operatorului: %r" % (e,))
			return False
		if ref is not None:
			sl.setCurrentSelection(ref)
			sl.zap()
		return True

	def hdsCanalDupaNumar(self, number):
		"""HDSatelit: without zap, the channel that zapToNumber(number) would start and its bouquet name (for the
		NumberZap window). -> (eServiceReference or None, bouquet name or "")."""
		sl = self.servicelist
		if getattr(sl, "hdsReteaRadacinii", None) is not None:
			root = sl.getRoot()
			if root is not None and sl.hdsReteaRadacinii(root) is not None:
				return sl.hdsNumarInRetea(number), ""
			if root is None:
				# list still unfilled after startup: zapToNumber rebuilds it first (maybe it is a network list), so here it is not
				# guessed (None, None: window remains without a name)
				return None, None
		bouquet = sl.bouquet_root
		service = None
		serviceHandler = eServiceCenter.getInstance()
		laNumar = getattr(sl, "hdsCanalLaNumar", None)
		if laNumar is not None:
			# 0.7.6 (LPN): as in zapToNumber
			service, gasit = laNumar(number)
			if gasit is not None:
				bouquet = gasit
		elif not config.usage.multibouquet.value:
			service, number = self.searchNumberHelper(serviceHandler, number, bouquet)
		else:
			bouquetlist = serviceHandler.list(bouquet)
			if bouquetlist is not None:
				while number:
					bouquet = bouquetlist.getNext()
					if not bouquet.valid():
						break
					if bouquet.flags & eServiceReference.isDirectory:
						service, number = self.searchNumberHelper(serviceHandler, number, bouquet)
		if service is None:
			return None, ""
		buchet = ServiceReference(bouquet).getServiceName() if config.usage.multibouquet.value else ""
		return service, buchet

	def zapToNumber(self, number):
		if self.hdsZapLaNumarRetea(number):
			return
		bouquet = self.servicelist.bouquet_root
		service = None
		serviceHandler = eServiceCenter.getInstance()
		# HDSatelit 0.7.6 (LPN, TODO 15.11 10:03 (FRZ)): the search below took channel by channel (getNext) all channels
		# of the bouquets before the number, for each typed number (tens of thousands of rows with internet bouquets). The
		# channel list is now made from its remembered numbering (ChannelSelection.hdsCanalLaNumar): bouquets numbered once,
		# each from a single list, and only up to the one searched. The old search remains for a list without a
		# method (searchNumberHelper remains for extensions that call it).
		laNumar = getattr(self.servicelist, "hdsCanalLaNumar", None)
		if laNumar is not None:
			service, gasit = laNumar(number)
			if gasit is not None:
				bouquet = gasit
		elif not config.usage.multibouquet.value:
			service, number = self.searchNumberHelper(serviceHandler, number, bouquet)
		else:
			bouquetlist = serviceHandler.list(bouquet)
			if not bouquetlist is None:
				while number:
					bouquet = bouquetlist.getNext()
					if not bouquet.valid(): #check end of list
						break
					if bouquet.flags & eServiceReference.isDirectory:
						service, number = self.searchNumberHelper(serviceHandler, number, bouquet)
		if not service is None:
			# HDSatelit: after starting on the last channel the
			# list has no root until the first opening (hds_startup_suprimat), and the comparison with None throws ValueError
			# in SWIG: a digit pressed then stopped enigma2 (bsodFatal). Test: tests/test_info_scurt.py.
			root = self.servicelist.getRoot()
			if root is None or root != bouquet: #already in correct bouquet?
				self.servicelist.clearPath()
				if self.servicelist.bouquet_root != bouquet:
					self.servicelist.enterPath(self.servicelist.bouquet_root)
				self.servicelist.enterPath(bouquet)
			self.servicelist.setCurrentSelection(service) #select the service in servicelist
			self.servicelist.zap()

config.misc.initialchannelselection = ConfigBoolean(default = True)

# HDSatelit: found a real bug -- config.tv.lastservice.value IS SAVED at
# every zap (ChannelSelection.saveChannel), but NOTHING read it back at startup. The code
# below (firstRun) only opens the channel list, once, ONLY if lastservice is empty (first
# startup ever) -- at the second startup and up, nothing happens at all, hence the black
# screen reported during testing. Added startupService(), called always (not just at
# first startup), which retunes to lastservice or the option chosen below.
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: the module loads before the chosen language,
	so choice texts remain msgids and ConfigSelection translates them on display (getText, getMulti)."""
	return text


config.usage.hds_pornire = ConfigSelection(default="last", choices=[
	("last", N_("Ultimul canal urmărit")),
	("allsat", N_("Lista tuturor sateliților (include și Cablu/Terestru)")),
	("favorite", N_("Favorite")),
	("radio", N_("Radio")),
	("toate", N_("Toate canalele")),
	# 0.7.5 (LCS, orion_bilo, wall LinuxSat 7480): channel chosen in the channel list with MENU > Start on this channel
	# (config.usage.hds_pornire_canal, Components/HdsListaSetari.py) or from web (/channels)
	("canal", N_("Un canal ales")),
])
# MLW (0.7.5): with A chosen channel, the row also shows the channel name (setting state, above the help, on TV and in
# web; Components/HdsListaSetari.stare_pornire)
try:
	from Components.HdsListaSetari import stare_pornire as _hdsStarePornire
	config.usage.hds_pornire.hdsStare = _hdsStarePornire
except ImportError:
	pass


def hds_canal_de_dupa(serviceHandler, buchet_text, mort_text, exista, cel_mult=500):
	"""HDSatelit 0.7.6 (LP2, TODO 15.11 11:13 (LPN)): startup channel when the last watched channel no longer exists (deleted at a
	rescan): in the bouquet where it was (last place from config.tv.lastroot), the first channel after it that exists, and after the
	end from the beginning; when it is no longer in the bouquet, the first that exists. Folders, signs and hidden rows are skipped.
	The bouquet comes from a single list (getContent "S"), channels are queried one by one (exists = _hdsServiciulExista), at most
	cel_mult. The channel is compared without the name at the end (first 11 fields). -> eServiceReference or None (then startup continues
	down the chain, as before)."""
	if not buchet_text or not mort_text:
		return None
	lista = serviceHandler.list(eServiceReference(buchet_text))
	if lista is None:
		return None
	try:
		texte = lista.getContent("S", False)
	except Exception:
		texte = None
	if not texte:
		return None
	cheie = ":".join(mort_text.split(":")[:11]).upper()
	locul = None
	for i, t in enumerate(texte):
		if ":".join(t.split(":")[:11]).upper() == cheie:
			locul = i
			break
	ordine = texte if locul is None else texte[locul + 1:] + texte[:locul]
	sari = eServiceReference.isDirectory | eServiceReference.isMarker | getattr(eServiceReference, "isInvisible", 512)
	for t in ordine:
		if cel_mult <= 0:
			break
		try:
			f = int(t.split(":", 2)[1])
		except (ValueError, IndexError):
			continue
		if f & sari:
			continue
		cel_mult -= 1
		ref = eServiceReference(t)
		if ref.valid() and exista(ref):
			return ref
	return None


class InfoBarChannelSelection:
	""" ChannelSelection - handles the channelSelection dialog and the initial
	channelChange actions which open the channelSelection dialog """
	def __init__(self):
		# HDSatelit: the channel from the small remembered channel file, when it is newer than settings (a shutdown
		# without clean exit after the channel stayed a minute on screen), before the list is made and before the first
		# zap (Components/HdsCanalTinut.py)
		try:
			from Components.HdsCanalTinut import la_pornire
			la_pornire()
		except Exception as e:
			print("[InfoBar] HdsCanalTinut: %r" % (e,))
		#instantiate forever
		self.servicelist = self.session.instantiateDialog(ChannelSelection)
		self.onClose.append(self._hdsInchideListaAudio)

		# black screen at startup:
		# ChannelSelection has its own internal mechanism (lastChannelRootTimer,
		# 100ms after creation -> __onCreate() -> zap() on config.tv.lastservice), COMPLETELY independent
		# of startupService() below. The two clashed: at hds_pornire != "last" (e.g.,
		# Favorite/Radio/All), 100ms later the tuning was anyway pulled towards lastservice, silently
		# ignoring the user's choice; at hds_pornire == "last", both started the same playService()
		# almost simultaneously (double evStart, see also the counter bug in
		# InfoBarServiceErrorPopupSupport below). A single source of truth: HDSatelit is the source
		# (startupService() below, with the reserve chain); the internal mechanism is suppressed.
		self.servicelist.hds_startup_suprimat = True

		# HDSatelit: REAL BUG, introduced with startupService() below
		# -- the ActionMap registration ("ChannelSelectActions", Up/Down/zapUp/
		# zapDown/openServiceList keys) ended up, by mistake, INSIDE startupService(), so it was
		# registered ONLY when that method actually ran. At the first startup ever
		# (config.tv.lastservice empty), the firstRun() branch below is taken, startupService()
		# never runs, so channel change keys were NOT bound AT ALL -- exactly the "screen
		# without active service, nothing responds" state reported during testing. Moved back
		# unconditionally to __init__, where it was before the bug was introduced.
		self["ChannelSelectActions"] = HelpableActionMap(self, "InfobarChannelSelection",
			{
				"switchChannelUp": (self.switchChannelUp, _("open servicelist(up)")),
				"switchChannelDown": (self.switchChannelDown, _("open servicelist(down)")),
				"zapUp": (self.zapUp, _("previous channel")),
				"zapDown": (self.zapDown, _("next channel")),
				"historyBack": (self.historyBack, _("previous channel in history")),
				"historyNext": (self.historyNext, _("next channel in history")),
				"openServiceList": (self.openServiceList, _("open servicelist")),
			})
		# Only horizontal arrows: CH+/- and other keys keep their actions.
		self["HdsVolumPrivitActions"] = ActionMap(["HdsVolumPrivitActions"], {
			"maiIncet": lambda: self._hdsVolumPrivit(False),
			"maiTare": lambda: self._hdsVolumPrivit(True),
		}, prio=-2)
		# HDSatelit: help (HELP) says what the up arrow opens, after setting
		try:
			config.usage.hds_sageata_sus.addNotifier(self._hdsAjutorSageata, initial_call=True, immediate_feedback=False)
		except Exception as e:
			print("[InfoBar] sageata sus:", e)

		from os import environ as _hdsMediu
		if _hdsMediu.get("HDS_MOD_SIGUR") == "1":
			# HBC1112A: safe mode (after 5 shutdowns in 10 minutes): the last channel does not start by itself; it may even be the
			# one where the interface crashed, and the user must reach the safe mode screen and assistance. The channel is
			# chosen manually (channel list) or returns with "Start normally".
			print('[InfoBar] pornire: modul sigur -> niciun canal pornit singur')
		elif config.misc.initialchannelselection.value and not config.tv.lastservice.value:
			print('[InfoBar] pornire: config.tv.lastservice gol -> firstRun (deschide lista, fara auto-play)')
			self.onShown.append(self.firstRun)
		else:
			# Not the first startup -- without this it remained a black screen at any subsequent startup.
			print('[InfoBar] pornire: config.tv.lastservice=%r -> startupService' % config.tv.lastservice.value)
			self.onShown.append(self.startupService)

	def hdsEtapaLista(self):
		"""VDU1412A 15.12 (Components/HdsEtapaPornire.py): the channel list root is set in the startup stage, before the interface
		(ChannelSelection.hdsPregatesteLista, until now at 300 s), so that the first opening of the list after the interface no longer
		sets the mode and no longer fills the list on the spot. True = list has the mode."""
		# VDU1612A 16.12: modules imported by first UP/DOWN arrow or OK when viewing (_hdsSageata, openServiceList:
		# _hdsIptvClasic, _hdsListaOrigineAudio) are imported here, before interface. On Viper .122 at ~9 s after interface
		# the two small .pyc files waited for disk 250 + 267 ms (probe VDU16), up to 1,5 s in test PRZ1512A (v3).
		for nume in _HDS_MODULE_PRIMA_LISTA:
			try:
				__import__(nume)
			except Exception as eroare:
				print("[InfoBar] etapa, modulul listei %s: %s" % (nume, eroare))
		_hdsPregatesteReleulT2()
		lista = getattr(self, "servicelist", None)
		pregateste = getattr(lista, "hdsPregatesteLista", None)
		if pregateste is None:
			return False
		pregateste()
		return bool(getattr(lista, "hdsModPus", False))

	def hdsPornesteInainteaNotificarii(self):
		"""Called by InfoBarNotifications.checkNotifications just before opening a notification over the bar. At startup,
		startupService waits in onShown, and the bar does not show while the notification ("What's new" after an
		update) is open over it: the channel started only upon its closing. Here
		the startup happens now, behind the notification, only when it would directly play the last channel (the "Last watched
		channel" choice, with a channel that exists): other choices open the channel list, which must not cover
		the notification, so they remain at onShown, as before. Without notifications nothing changes."""
		if self.startupService not in self.onShown:
			return False
		if (config.usage.hds_pornire.value or "last") != "last":
			return False
		ref_text = config.tv.lastservice.value
		if not ref_text:
			return False
		ref = eServiceReference(ref_text)
		try:
			from Components.HdsCanalTinut import e_film
			if e_film(ref):
				return False
		except ImportError:
			pass
		if not ref.valid() or not self._hdsServiciulExista(ref):
			return False
		print("[InfoBar] pornire: notificare la pornire -> canalul porneste in spatele ei")
		precedent = getattr(self, '_hdsServiciuPornire', None)
		self._hdsServiciuPornire = (ref.toString(), True)
		try:
			self.startupService()
		finally:
			self._hdsServiciuPornire = precedent
		return True

	def _hdsServiciulExista(self, ref):
		verificat = getattr(self, '_hdsServiciuPornire', None)
		if verificat is not None and verificat[0] == ref.toString():
			return verificat[1]
		# ref.valid() only checks if the string parses
		# correctly as eServiceReference, NOT if the service still exists in lamedb/current
		# bouquets (e.g., after a rescan that deleted the respective transponder). Static info
		# request (no tuning): a missing service has no real name. A stream (internet channel:
		# 4097/5001/5002 or 1:...:http, with address in reference) has no name in the saved reference, and
		# eStaticServiceMP3Info::getName returns empty for a "://" address: it was considered missing and, with an internet
		# channel as the last watched, startup opened the satellite list without starting anything (test receiver,
		# 13.11.2026). A stream is started: if the address no longer responds, it reports playback. Only the local relay channel
		# (127.0.0.1:8897) of a user-deleted source is missing: stergeSursa also removes channels-<source>.json
		# (Components/HdsIptvSurse.py), the relay no longer has it, and startup moves on down the chain, like a missing DVB
		# channel. A single state, without reading sources.
		cale = ref.getPath() or ""
		if "://" in cale:
			try:
				from Components import HdsIptvSurse
				sid = HdsIptvSurse.desparteCale(cale)[0]
				if sid is not None:
					return fileExists(HdsIptvSurse._caleCanale(sid))
			except Exception as e:
				print("[InfoBar] canalul de internet: %r" % (e,))
			return True
		try:
			# 0.7.6 (LP2, TODO 15.11 11:13 (LPN)): the kernel queries with the reference WITHOUT the name at the end. The last watched
			# channel (config.tv.lastservice) is kept with the name from the bouquet, and eStaticServiceDVBInformation::getName provides the
			# name from the reference without searching in lamedb: a DVB channel deleted during a rescan seemed to exist and startup proceeded
			# to a dead channel. Without a name, a channel from lamedb provides its name (eDVBService::getName), a deleted one returns empty.
			# A sub-channel (parent TSID in reference) is not in lamedb: it remains queried by name, as before.
			intrebat = ref
			campuri = ref.toString().split(":")
			if len(campuri) > 11 and campuri[11] and not campuri[8].strip("0"):
				intrebat = eServiceReference(":".join(campuri[:11]))
			info = eServiceCenter.getInstance().info(intrebat)
			if info is None:
				return False
			name = info.getName(intrebat)
			return bool(name) and name != intrebat.toString()
		except Exception:
			return False

	def _hdsCanalDeDupa(self, ref_text):
		"""0.7.6 (LP2): last watched channel no longer exists: the channel after it in the bouquet it was in (hds_canal_de_dupa),
		so the TV starts on a channel instead of opening the list. -> eServiceReference or None."""
		try:
			locul = [x for x in (config.tv.lastroot.value or "").split(";") if x]
			if not locul:
				return None
			return hds_canal_de_dupa(eServiceCenter.getInstance(), locul[-1], ref_text, self._hdsServiciulExista)
		except Exception as e:
			print("[InfoBar] canalul de dupa cel sters: %r" % (e,))
			return None

	def _hdsSaritLaPornire(self, ref_text):
		"""GTV1812A (Components/HdsCanalBlocat.py): True when `ref_text` is the channel the previous interface stopped on
		(watchdog restart of a held interface, crash) and must not start by itself again.
		A mistake here starts the channel as before."""
		try:
			from Components import HdsCanalBlocat
			return HdsCanalBlocat.sarit(ref_text)
		except Exception as e:
			print("[InfoBar] canalul blocat: %r" % (e,))
			return False

	def _hdsPornesteInLoculBlocat(self, ref_text, alege=True, rezerva=True):
		"""GTV1812A: instead of the skipped channel, the last good DVB channel (HdsCanalBlocat.rezerva: satellite, cable or
		terrestrial). With `alege` it also becomes the last channel (settings, list position and the small file written now),
		so a clean reboot or a pulled plug later does not land on the skipped channel again. Without a replacement nothing is
		started. A short message, in the menu language, says which channel was skipped and why."""
		from Components import HdsCanalBlocat
		ref = None
		if rezerva:
			ref = HdsCanalBlocat.rezerva(self._hdsServiciulExista, getattr(self.servicelist, "history_tv", None))
		if ref is not None:
			print("[InfoBar] startupService: canalul care a blocat interfata e sarit -> %r" % ref.toString())
			self.session.nav.playService(ref)
			if alege:
				self.servicelist.saveChannel(ref)
				aseaza = getattr(self, "_hdsAseazaCanalPornire", None)
				if aseaza is not None:
					aseaza(ref, False)
			istoric = getattr(self, "_hdsIstoricPornire", None)
			if istoric is not None:
				istoric(ref)
		else:
			print("[InfoBar] startupService: canalul care a blocat interfata e sarit, niciun alt canal pornit")
			if alege:
				self.servicelist.saveChannel(None)
		if alege:
			try:
				from Components.HdsCanalTinut import scrie_daca_s_a_schimbat
				scrie_daca_s_a_schimbat(fundal=True)
			except Exception as e:
				print("[InfoBar] canalul tinut minte dupa canalul sarit: %r" % (e,))
		HdsCanalBlocat.programeazaMesaj(ref_text, ref)

	def _hdsListaAreContinut(self):
		# CORRECTION -- first assumption (ref.valid() on
		# getCurrentSelection()) still wrong, confirmed with a second real test with capture: on an
		# empty list, "current selection" is the bouquet/root reference itself (a directory marker,
		# which is "valid()" as a reference even if it has NO channels inside) -- so it still remained
		# on empty Favorites. The correct solution, found by reading Components/ServiceList.py:
		# getRootServices() (line ~179) actually ENUMERATES the content of the current
		# root via eServiceCenter.list()+getNext() (the same API used everywhere in this file for
		# bouquet lists) and returns an empty Python list if the root has nothing -- without "marker vs
		# real channel" ambiguity. self.servicelist is the ChannelSelection screen; the actual
		# ServiceList widget is self.servicelist.servicelist (see ChannelSelectionBase.__init__).
		try:
			return bool(self.servicelist.servicelist.getRootServices())
		except Exception:
			return False

	def startupService(self):
		# called either automatically from onShown (normal startup) or directly from firstRun() (first
		# startup ever) -- in the second case it was not added to onShown, so remove() would
		# throw ValueError if we didn't first verify it is actually there.
		if self.startupService in self.onShown:
			self.onShown.remove(self.startupService)
		# A desktop starts at its main menu; receiver startup choices stay stored unchanged.
		import os
		if os.name == "nt" and os.environ.get("HDS_PC") == "1":
			self.mainMenu()
			return
		print('[InfoBar] startupService: alegere=%r lastservice=%r' % (config.usage.hds_pornire.value, config.tv.lastservice.value))
		alegere = config.usage.hds_pornire.value
		if not alegere:
			alegere = "last"

		# empty screen at startup on Favorites with no channels added:
		# if the chosen option (default or user-set) leads to an empty list
		# OR to a channel missing from lamedb, it no longer stays on a black screen -- it moves to the
		# next option in the chain, until one actually has content. The chain starts with the chosen
		# option, then the rest, in the order from the Settings menu (without repetition).
		self._hdsLantPornire = [alegere] + [o for o in ("last", "allsat", "toate", "favorite", "radio") if o != alegere]
		if alegere == "canal":
			# chosen channel is missing (deleted, other list): as before, last watched channel and the rest of the chain
			self._hdsLantPornire = ["canal", "last", "allsat", "toate", "favorite", "radio"]
		if alegere == "last" and getattr(self, '_hdsPornireInternetFaraAntena', lambda: False)():
			return
		# Only the synchronous startup request may settle a fixed switch inline.
		try:
			from enigma import hdsSetStartupTune
		except ImportError:
			return self._hdsIncercarePornire(0)
		previous = hdsSetStartupTune(True)
		try:
			self._hdsIncercarePornire(0)
		finally:
			hdsSetStartupTune(previous)

	def _hdsPornireInternetFaraAntena(self):
		"""A last DVB-S channel without a configured antenna makes room for the first local TV stream."""
		text = config.tv.lastservice.value
		def fara_antena():
			try:
				from Components.NimManager import nimmanager
				from Components.HdsTunerRezerva import urlFolosit
				p = text.split(':')
				# with a fallback tuner in the network, the satellite channel plays from the other receiver
				return (p[0] == '1' and len(p) > 10 and not p[10] and
					(int(p[6], 16) >> 16) not in (0xEEEE, 0xFFFF) and not nimmanager.getConfiguredSats() and not urlFolosit())
			except (ImportError, AttributeError, ValueError, IndexError):
				return False
		if not fara_antena():
			return False
		from Components.HdsListaSetari import cere_primul_internet_tv
		from Screens.ChannelSelection import hds_stare_numerotare_la_zi
		versiune = getattr(hds_stare_numerotare_la_zi, 'versiune', 0)
		nav = self.session.nav
		anterior = nav.getCurrentlyPlayingServiceReference()
		anterior = anterior.toString() if anterior is not None else None
		vechi = getattr(self, '_hdsInternetPornire', None)
		if vechi is not None:
			vechi['inchide']()
		stare = self._hdsInternetPornire = {'oprit': False, 'lucrare': None}
		def inchide():
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
			if inchide in self.onClose:
				self.onClose.remove(inchide)
		stare['inchide'] = inchide
		self.onClose.append(inchide)
		def gata(ref_text):
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			if stare['oprit'] or self._hdsInternetPornire is not stare:
				return
			curent = nav.getCurrentlyPlayingServiceReference()
			curent = curent.toString() if curent is not None else None
			if curent != anterior or config.tv.lastservice.value != text or config.usage.hds_pornire.value != 'last':
				return
			if getattr(hds_stare_numerotare_la_zi, 'versiune', 0) != versiune:
				self._hdsPornireInternetFaraAntena()
				return
			if not ref_text or not fara_antena():
				self._hdsIncercarePornire(0)
				return
			if getattr(self, "_hdsSaritLaPornire", lambda r: False)(ref_text):
				# GTV1812A: the first internet channel is the one that stopped the previous interface: none is started
				self._hdsPornesteInLoculBlocat(ref_text, alege=False, rezerva=False)
				return
			ref = eServiceReference(ref_text)
			if ref.valid():
				nav.playService(ref)
				self.servicelist.saveChannel(ref)
				self._hdsIstoricPornire(ref)
		try:
			stare['lucrare'] = cere_primul_internet_tv(gata)
		except Exception:
			gata('')
		return True

	def _hdsPornesteCuNume(self, ref, radio):
		from Components.HdsListaSetari import cere_nume_din_buchete
		nav = self.session.nav
		anterior = nav.getCurrentlyPlayingServiceReference()
		anterior = anterior.toString() if anterior is not None else None
		stare = getattr(self, '_hdsNumePornire', None)
		if stare is not None:
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
		stare = self._hdsNumePornire = {'oprit': False, 'lucrare': None}
		def inchide():
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
		self.onClose.append(inchide)
		def gata(nume):
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			if stare['oprit']:
				return
			curent = nav.getCurrentlyPlayingServiceReference()
			curent = curent.toString() if curent is not None else None
			if curent != anterior:
				return
			if nume:
				ref.setName(nume)
			nav.playService(ref)
			aseaza = getattr(self, '_hdsAseazaCanalPornire', None)
			if aseaza is not None:
				aseaza(ref, radio)
			istoric = getattr(self, '_hdsIstoricPornire', None)
			if istoric is not None:
				istoric(ref, radio)
		try:
			stare['lucrare'] = cere_nume_din_buchete(ref.toString(), gata)
		except Exception:
			gata('')

	def _hdsAseazaCanalPornire(self, ref, radio):
		"""Keep the startup service and its bouquet together until the user takes over."""
		from Components.HdsListaSetari import cere_cale_din_buchete
		from Screens.ChannelSelection import hds_stare_numerotare_la_zi
		sl, nav = self.servicelist, self.session.nav
		stare = getattr(self, '_hdsLocPornire', None)
		if stare is not None:
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
		stare = self._hdsLocPornire = {'oprit': False, 'lucrare': None}
		# With a separate radio screen setModeRadio leaves the main list on TV.
		separat = radio and sl.lastroot is getattr(config.tv, 'lastroot', None)
		lista = config.radio if separat else sl
		radacina = lista.lastroot
		loc = radacina.value
		drum = list(sl.servicePath)
		generatie = getattr(hds_stare_numerotare_la_zi, 'versiune', 0)
		def inchide():
			stare['oprit'] = True
			if stare['lucrare'] is not None:
				stare['lucrare'].opreste()
		self.onClose.append(inchide)
		def gata(cale):
			if stare['oprit']:
				return
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			if not cale:
				return
			curent = nav.getCurrentlyPlayingServiceReference()
			if curent is None or curent != ref or lista.lastroot is not radacina or radacina.value != loc:
				return
			if sl.servicePath != drum:
				return
			if getattr(hds_stare_numerotare_la_zi, 'versiune', 0) != generatie:
				return
			# First use (including CH+/-) and cancel restore both values.
			serviciu = getattr(lista, 'lastservice', None)
			if serviciu is not None and serviciu.value != ref.toString():
				serviciu.value = ref.toString()
				serviciu.save()
			if separat or not getattr(sl, 'hdsModPus', True):
				# Initialize TV once, without loading the old bouquet first.
				radacina.value = ''.join(text + ';' for text in cale)
				radacina.save()
				if not separat:
					sl.setModeTv()
			else:
				sl.clearPath()
				for text in cale:
					sl.enterPath(eServiceReference(text))
				sl.setCurrentSelection(ref)
				sl.saveRoot()
			if not separat:
				# This is a confirmed tune, not a pending TV/radio preview.
				sl.revertMode = None
			from Components.HdsCanalTinut import programeaza_scrierea
			programeaza_scrierea()
			nou = [eServiceReference(text) for text in cale] + [ref]
			if not separat and sl.history and sl.history[-1][-1] == ref and sl.history[-1][:-1] != nou[:-1]:
				sl.history[-1] = nou
				if hasattr(sl, "hdsSalveazaIstoric"):
					sl.hdsSalveazaIstoric()
		try:
			stare['lucrare'] = cere_cale_din_buchete(ref.toString(), radio, gata)
		except Exception as e:
			if inchide in self.onClose:
				self.onClose.remove(inchide)
			print('[InfoBar] buchetul canalului de pornire: %s' % type(e).__name__)

	def _hdsIncercarePornire(self, index):
		lant = self._hdsLantPornire
		if index >= len(lant):
			# found on a real capture and confirmed via
			# emulator with even an empty lamedb: chain exhausted -> setModeTv() alone, without any explicit
			# showXxx() after it, falls back to the default root from config.tv.lastroot (Favorites) via
			# restoreRoot() -- exactly the empty "Select channel (TV) Favorites" screen from the capture, with
			# the identical title, confirmed line by line in the log). This means the receiver really has NO
			# channels scanned anywhere (not just in Favorites) -- the correct message is not "no signal",
			# but the clear notification below, not an unmotivated empty
			# screen. bug found during live testing of the message: session.open(MessageBox,
			# ...) followed immediately by execDialog(self.servicelist) leaves the message COVERED by the channel
			# screen (both are full-screen dialogs, the latter shown covers the former) -- verified with real
			# capture at 5s and 8s, the message is not visible at all. Solution: channels are shown only
			# AFTER the message closes (callback), not concurrently.
			print('[InfoBar] startupService: lant epuizat, niciun canal nicaieri -- mesaj catre utilizator')
			self.servicelist.setModeTv()
			self.session.openWithCallback(lambda *a: self.session.execDialog(self.servicelist),
				MessageBox, _("Niciun canal găsit. Mergi la Scanare canale din Meniu."), MessageBox.TYPE_INFO, timeout=10)
			return
		incercare = lant[index]
		if incercare == "canal":
			ref_text = getattr(config.usage, "hds_pornire_canal", None) and config.usage.hds_pornire_canal.value
			# GTV1812A (getattr: PC tests copy only some methods to a test bar): the chosen channel stopped the previous
			# interface; the choice itself stays as the user set it
			if ref_text and getattr(self, "_hdsSaritLaPornire", lambda r: False)(ref_text):
				self._hdsPornesteInLoculBlocat(ref_text, alege=False)
				return
			if ref_text:
				ref = eServiceReference(ref_text)
				if ref.valid() and self._hdsServiciulExista(ref):
					try:
						from Components.HdsCanalTinut import e_radio
						radio = e_radio(ref)
					except ImportError:
						radio = False
					if radio:
						# a radio station: radio list, like zap from the list, then the station
						self.servicelist.setModeRadio()
					# 0.7.6 (LPN, TODO 15.11 08:58 (MLW)): an internet channel kept without a name (chosen before the reference was kept with
					# the name) takes the name from the user's bouquets, so the bar doesn't show the address or nothing
					try:
						if not ref.getName() and ref.getPath():
							if getattr(self, 'onClose', None) is not None:
								self._hdsPornesteCuNume(ref, radio)
								return
							from Components.HdsListaSetari import nume_din_buchete
							nume = nume_din_buchete(ref_text)
							if nume:
								ref.setName(nume)
					except Exception as e:
						print("[InfoBar] numele canalului de pornire: %r" % (e,))
					self.session.nav.playService(ref)
					aseaza = getattr(self, '_hdsAseazaCanalPornire', None)
					if aseaza is not None:
						aseaza(ref, radio)
					# getattr: tests on PC copy only some methods to a test bar
					istoric = getattr(self, "_hdsIstoricPornire", None)
					if istoric is not None:
						istoric(ref, radio)
					return
			self._hdsIncercarePornire(index + 1)
			return
		if incercare == "last":
			ref_text = config.tv.lastservice.value
			if ref_text and getattr(self, "_hdsSaritLaPornire", lambda r: False)(ref_text):
				# GTV1812A: not the channel the previous interface stopped on, and not the one after it in its (online) bouquet
				self._hdsPornesteInLoculBlocat(ref_text)
				return
			if ref_text:
				ref = eServiceReference(ref_text)
				try:
					from Components.HdsCanalTinut import e_film
					film = e_film(ref)
				except ImportError:
					film = False
				if film:
					# a movie kept as the last channel by an older version: the last satellite channel instead
					from Components import HdsCanalBlocat
					ref = HdsCanalBlocat.rezerva(self._hdsServiciulExista, getattr(self.servicelist, "history_tv", None))
					if ref is None:
						self._hdsIncercarePornire(index + 1)
						return
					print("[InfoBar] startupService: ultimul serviciu era un film -> %r" % ref.toString())
					self.servicelist.saveChannel(ref)
				if ref.valid() and self._hdsServiciulExista(ref):
					self.session.nav.playService(ref)
					istoric = getattr(self, "_hdsIstoricPornire", None)
					if istoric is not None:
						istoric(ref)
					return
				# 0.7.6 (LP2): channel no longer exists (deleted at a rescan): the channel after it in the same bouquet, not the list
				urmator = self._hdsCanalDeDupa(ref_text) if ref.valid() else None
				if urmator is not None:
					print("[InfoBar] startupService: ultimul canal nu mai exista -> %r" % urmator.toString())
					self.session.nav.playService(urmator)
					istoric = getattr(self, "_hdsIstoricPornire", None)
					if istoric is not None:
						istoric(urmator)
					return
			self._hdsIncercarePornire(index + 1)  # lastservice empty/invalid/missing -- next one
			return
		elif incercare == "allsat":
			self.servicelist.setModeTv()
			self.servicelist.showSatellites()
		elif incercare == "favorite":
			self.servicelist.setModeTv()
			self.servicelist.showFavourites()
		elif incercare == "radio":
			self.servicelist.setModeRadio()
		elif incercare == "toate":
			self.servicelist.setModeTv()
			self.servicelist.showAllServices()
		else:
			self._hdsIncercarePornire(index + 1)
			return
		# CORRECTION (found with real tests, with capture): immediate, synchronous content
		# verification (right after showXxx()) gives correct results for raw data (getRoot/
		# getRootServices correctly read the new root), BUT the screen ACTUALLY displayed (title,
		# visual list) remained, during tests, on the OLD state when two showXxx() ran one after
		# another without any pause -- Enigma2 seems to need a main loop turn to process the
		# root change up to the GUI widget. A short timer (50ms), the same pattern already used in
		# this code (lastChannelRootTimer, 100ms), solves it -- verified directly: with it, the
		# chain actually moves from empty Favorites to the next option with real content.
		t = eTimer()
		self._hdsTimerPornire = t  # kept on self, otherwise the garbage-collector might delete it
		t.callback.append(boundFunction(self._hdsVerificaSiContinuaPornire, index))
		t.start(50, True)

	def _hdsIstoricPornire(self, ref, radio=False):
		"""The channel started by the chain enters the channel list history (ChannelSelection.hdsIstoricPornire), so that after the
		first zap 0 (previous channel) and history back return to it. A radio station started with a separate radio list (without common
		radio mode) does not enter the TV list history, like in search (hdsPornesteGasit). A mistake here does not stop startup."""
		metoda = "hdsIstoricRadio" if radio and not config.usage.e1like_radio_mode.value else "hdsIstoricPornire"
		pune = getattr(getattr(self, "servicelist", None), metoda, None)
		if pune is None:
			return
		try:
			pune(ref)
		except Exception as e:
			print("[InfoBar] istoricul canalului de pornire: %r" % (e,))

	def _hdsVerificaSiContinuaPornire(self, index):
		are = self._hdsListaAreContinut()
		print('[InfoBar] startupService: incercare=%r are_continut=%r' % (self._hdsLantPornire[index], are))
		if are:
			self._hdsDeschideListaPornire()
			return
		self._hdsIncercarePornire(index + 1)

	def _hdsDeschideListaPornire(self, pas=0):
		"""0.7.7 (DLG): channel list at the end of the startup chain. The chain builds the list on the
		interface thread (a few seconds on a small receiver), and a key pressed in the meantime (DOWN, UP, OK) opens it already;
		opened once more from here, the list ended up twice in the stack and the second EXIT stopped the interface (processDelayHds).
		The list opens only if it is not already open and InfoBar is the top screen. With another screen on top (a startup
		window, a question, the menu) it waits until InfoBar returns; if in the meantime the list was opened or a channel is running,
		it does not open again."""
		s = self.session
		lista = self.servicelist
		if s.current_dialog is lista or any(d[0] is lista for d in s.dialog_stack):
			print("[InfoBar] startupService: lista de canale e deja deschisa (o tasta apasata la pornire), n-o deschid a doua oara")
			return
		if pas and s.nav.getCurrentlyPlayingServiceOrGroup() is not None:
			print("[InfoBar] startupService: merge deja un canal, lista de canale nu se mai deschide")
			return
		if s.current_dialog is self:
			if pas:
				print("[InfoBar] startupService: InfoBar e iar ecranul de sus, deschid lista de canale")
			if getattr(self, "_hdsIptvClasic", lambda: False)():
				return
			s.execDialog(lista)
			return
		if not pas:
			print("[InfoBar] startupService: deasupra e %s, lista de canale se deschide cand revine InfoBar" % s.current_dialog.__class__.__name__)
		t = eTimer()
		self._hdsTimerPornire = t
		t.callback.append(boundFunction(self._hdsDeschideListaPornire, pas + 1))
		t.start(500, True)

	def showTvChannelList(self, zap=False):
		self._hdsRadioListaExplicita = None
		self.servicelist.setModeTv()
		if zap:
			self.servicelist.zap()
		if getattr(self, "_hdsIptvClasic", lambda: False)():
			return
		self.session.execDialog(self.servicelist)

	def showRadioChannelList(self, zap=False):
		alege = getattr(self, "_hdsAlegeListaRadioAudio", None)
		if alege is not None:
			alege()
		self.servicelist.setModeRadio()
		if zap:
			self.servicelist.zap()
		self.session.execDialog(self.servicelist)

	def firstRun(self):
		self.onShown.remove(self.firstRun)
		config.misc.initialchannelselection.value = False
		config.misc.initialchannelselection.save()
		# HDSatelit: before it opened the channel list directly (switchChannelDown),
		# regardless of the option chosen by the user in "What to show at startup" -- on a
		# completely empty list (no channel scanned yet, the usual case at a first-time startup)
		# this looked identical to an empty/black screen. Now it uses the same logic
		# from startupService() (Favorites/Satellites/Radio/All when chosen), consistent with any
		# subsequent startup -- "last" has nothing to restore (no lastservice exists yet at
		# first startup), it remains on opening the list, as before.
		self.startupService()

	def historyBack(self):
		self.servicelist.historyBack()

	def historyNext(self):
		self.servicelist.historyNext()

	def _hdsInchideListaAudio(self):
		self._hdsListaAudioInchisa = True
		self._hdsRadioListaExplicita = None

	def _hdsIstoricListaAudio(self):
		lista = getattr(self, "servicelist", None)
		istoric = getattr(lista, "history", ())
		poz = getattr(lista, "history_pos", -1)
		return istoric[poz] if 0 <= poz < len(istoric) else None

	def _hdsAlegeListaRadioAudio(self):
		# A single entry kept as a marker, without references to windows. Even the same station chosen explicitly from Radio
		# remains on the radio path; a subsequent zap from the TV bouquet writes another entry in the history.
		self._hdsRadioListaExplicita = self._hdsIstoricListaAudio() or True

	def _hdsListaOrigineAudio(self, sus=None):
		"""Current list of an audio service from a TV bouquet, without changing playback or mode."""
		sesiune = getattr(self, "session", None)
		lista = getattr(self, "servicelist", None)
		if sesiune is None or lista is None or getattr(self, "_hdsListaAudioInchisa", False):
			return False
		if getattr(lista, "mode", -1) != 0 or getattr(self, "hdsListaRadioDeschisa", False):
			return False
		if getattr(lista, "movemode", False) or getattr(lista, "bouquet_mark_edit", 0):
			return False
		ref = sesiune.nav.getCurrentlyPlayingServiceReference()
		if ref is None or not ref.valid():
			return False
		if not self._hdsPeRadio():
			from Components.HdsRadioDate import este_radio_ref
			if not este_radio_ref(ref.toString()):
				return False
		original = getattr(sesiune.nav, "getCurrentServiceReferenceOriginal", None)
		original = original() if original is not None else None
		if original is not None and original.valid():
			ref = original
		intrare = self._hdsIstoricListaAudio()
		explicit = getattr(self, "_hdsRadioListaExplicita", None)
		if (explicit is True and intrare is None) or (explicit is not None and intrare is explicit):
			return False
		if intrare and len(intrare) > 1 and intrare[-1] == ref:
			cale = intrare[:-1]
		elif explicit is None and lista.getCurrentSelection() == ref:
			# Startup without history: only the exact selection, never the simple radio type of the service.
			cale = getattr(lista, "servicePath", ())[:]
		else:
			return False
		if not cale or any(not r.valid() for r in cale):
			return False
		buchet = cale[-1].getPath()
		parti = buchet.split('"')
		if 'FROM BOUQUET "' not in buchet or len(parti) < 3 or not parti[1].endswith(".tv"):
			return False
		continut = eServiceCenter.getInstance().list(cale[-1])
		if continut is None or ref.toString() not in (continut.getContent("S", True) or ()):
			return False
		# Like setHistoryPath from the list API: servicePath is the TV list alias, so it modifies in place.
		if list(getattr(lista, "servicePath", ())) != list(cale):
			del lista.servicePath[:]
			lista.servicePath += cale
			lista.setRoot(cale[-1])
		lista.setCurrentSelection(ref)
		self._hdsRadioListaExplicita = None
		if sus is not None:
			from Components.HdsSageti import cursor_pe_canal
			if not cursor_pe_canal():
				if sus:
					lista.moveUp()
				else:
					lista.moveDown()
		sesiune.execDialog(lista)
		return True

	def _hdsPeRadio(self):
		radio = getattr(self, "hdsRadio", None)
		if radio is not None and radio.radio:
			return True
		separat = getattr(self, "_hdsRadioSeparat", None)
		if separat is not None and separat():
			return True
		return getattr(self.servicelist, "mode", 0) == 1

	def _hdsRadioSeparat(self):
		"""A radio station is running (service type 2 or 0x0A in reference: satellite radio, DAB+ from satellite, online
		radio), and the radio has its own list (ChannelSelectionRadio, "separate radio mode" off), so the bar list is on TV.
		Only by reference, not by radio screen state: with the radio screen off in settings (or while its map is not started)
		keys arrive here, and the bar list would take them to a TV channel (rafejo, Vu+ Uno 4K SE, 801 forum #2183: in
		the DAB radio list, changing the station led to the TV list). A TV channel with only sound is not a radio station."""
		if config.usage.e1like_radio_mode.value or getattr(self.servicelist, "mode", 0) == 1:
			return False
		radio = getattr(self, "hdsRadio", None)
		if radio is not None and getattr(radio, "numai_sunet", False):
			return False
		try:
			from Components import HdsRadioDate as RD
			ref_text = RD.ref_curenta(self.session)[1]
			return bool(ref_text) and RD.este_radio_ref(ref_text) and not RD.este_fisier(ref_text)
		except Exception as e:
			print("[InfoBarGenerics] postul de radio de acum: %s" % e)
			return False

	def _hdsZapRadio(self, directie):
		"""P+ / P- (and left / right) on a radio station with a separate radio list: next station (1) or previous (-1) from the
		radio list chosen last time (HdsRadioDate.neighbor, like the radio screen), not a channel from the bar's TV list.
		-> True when the key is the radio's (and when there is no radio list chosen yet: then it does nothing)."""
		if not self._hdsRadioSeparat():
			return False
		try:
			from Components import HdsRadioDate as RD
			nou = RD.vecin(RD.ref_curenta(self.session)[1], directie)
			if nou is not None:
				self.session.nav.playService(nou)
				config.radio.lastservice.value = nou.toString()
				config.radio.lastservice.save()
		except Exception as e:
			print("[InfoBarGenerics] postul de radio urmator: %s" % e)
		return True

	def _hdsListaRadioSeparata(self):
		"""Channel list requested on a radio station with a separate radio list (CH+ / CH- on remotes that open the list, OK
		with "list" while watching): radio list, with the running station, not the TV list. -> True if it opened it."""
		arata_radio = getattr(self, "showRadio", None)
		if arata_radio is None or not self._hdsRadioSeparat():
			return False
		arata_radio()
		return True

	def _hdsTastePrivitActive(self):
		"""Only on the active bar, without a second bar and without the scroll keys of a movie or timeshift."""
		if not self.execing or self.session.current_dialog is not self:
			return False
		if self._hdsSecondaVizibila():
			return False
		derulare = self.get("SeekActions")
		return not (derulare is not None and derulare.enabled)

	def _hdsFluxInDirect(self):
		"""On the active bar a live internet stream is running (IPTV 4097/5001/5002 from lists or user bouquets), played normally:
		with the "volume" setting, left/right remain on volume even when the stream can be seeked (Ozgur, Vu+ Solo SE, e-mail 6318). Movies,
		series, archive shows, files, pause, started seeking and timeshift remain on seeking (Components/HdsIptvSurse.fluxInDirect)."""
		if not self.execing or self.session.current_dialog is not self or self._hdsSecondaVizibila():
			return False
		joc = getattr(self, "SEEK_STATE_PLAY", None)
		if joc is not None and getattr(self, "seekstate", joc) != joc:
			return False
		if getattr(self, "timeshift_enabled", False):
			return False
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return False
		try:
			from Components.HdsIptvSurse import fluxInDirect
			if not fluxInDirect(ref.type, ref.getPath()):
				return False
			serviciu = self.session.nav.getCurrentService()
			cautare = serviciu and serviciu.seek()
			lungime = cautare.getLength() if cautare else None
			# a movie or an archive show has length; a live stream does not (0 or error)
			return not (lungime and not lungime[0] and lungime[1] > 0)
		except Exception as e:
			print("[InfoBarGenerics] fluxul in direct: %s" % e)
			return False

	def _hdsVolumPrivit(self, maiTare):
		alegere = getattr(config.usage, "hds_stanga_dreapta_privire", None)
		if getattr(alegere, "value", "actual") != "volum":
			return 0
		# getattr: tests on PC copy only some methods to a test bar
		flux = getattr(self, "_hdsFluxInDirect", None)
		if not self._hdsTastePrivitActive() and not (flux is not None and flux()):
			return 0
		from Components.VolumeControl import VolumeControl
		volum = VolumeControl.instance
		if volum is not None:
			if maiTare:
				volum.volUp()
			else:
				volum.volDown()
		return 1

	def _hdsListaDinOk(self):
		alegere = getattr(config.usage, "hds_ok_privire", None)
		if getattr(alegere, "value", "bara") != "lista":
			return False
		flux = getattr(self, "_hdsFluxInDirect", None)
		if not self._hdsTastePrivitActive() and not (flux is not None and flux()):
			return False
		self.openServiceList()
		return True

	def _hdsAjutorSageata(self, element=None):
		from Components.HdsSageti import sageata
		texte = {"radio": _("Lista de canale radio"), "tv": _("Lista de canale TV"),
			"current": _("Lista modului curent (TV sau radio)")}
		sus = texte.get(sageata(True)) or (_("previous channel") if sageata(True) == "zap_invers" else _("next channel"))
		jos = texte.get(sageata(False)) or (_("next channel") if sageata(False) == "zap_invers" else _("previous channel"))
		harta = self.get("ChannelSelectActions") if hasattr(self, "get") else None
		for (h, context, actiuni) in getattr(self, "helpList", []):
			if h is harta:
				for i, (actiune, _vechi) in enumerate(actiuni):
					if actiune == "switchChannelUp":
						actiuni[i] = (actiune, sus)
					elif actiune == "switchChannelDown":
						actiuni[i] = (actiune, jos)

	def _hdsSageata(self, sus):
		"""HDSatelit: UP and DOWN arrows while watching, according to the "Up and down arrows while watching" setting
		(Components/HdsSageti.py). Radio list on TV: list only, with the cursor on the last radio station; the TV channel runs
		until a station is chosen (unlike the RADIO key, which starts the radio). TV list on radio: like the TV key. List
		you are already in: current list, one row up or down. Channel change has two directions, depending on choice."""
		from Components.HdsSageti import sageata
		fel = sageata(sus)
		if fel == "current":
			origine = getattr(self, "_hdsListaOrigineAudio", None)
			if origine is not None and origine(sus):
				return
			fel = "radio" if self._hdsPeRadio() else "tv"
		if fel in ("zap", "zap_invers"):
			if sus == (fel == "zap"):
				self.zapDown()
			else:
				self.zapUp()
			return
		peRadio = getattr(self.servicelist, "mode", 0) == 1
		if fel == "radio" and not peRadio and getattr(self, "showRadio", None) is not None:
			self.showRadio(faraPornire=True)
			return
		if fel == "tv" and peRadio and getattr(self, "showTv", None) is not None:
			self.showTv()
			return
		if getattr(self, "_hdsIptvClasic", lambda: False)():
			return
		import Components.HdsSageti as hds_sageti
		pe_canal = getattr(hds_sageti, "cursor_pe_canal", None)
		if pe_canal is not None and pe_canal():
			self.servicelist.hdsCursorLaDeschidere()
		elif sus:
			self.servicelist.moveUp()
		else:
			self.servicelist.moveDown()
		self.session.execDialog(self.servicelist)

	def switchChannelUp(self):
		self._hdsSageata(True)

	def switchChannelDown(self):
		self._hdsSageata(False)

	def _hdsIptvClasic(self, mini=False):
		from Components.HdsIptvClasic import deschide
		return deschide(self, mini=mini)

	def openServiceList(self):
		origine = getattr(self, "_hdsListaOrigineAudio", None)
		if origine is not None and origine():
			return
		iptv = getattr(self, "_hdsIptvClasic", None)
		if iptv is not None and iptv():
			return
		# getattr: PC tests copy only the methods from here onto a test bar
		lista_radio = getattr(self, "_hdsListaRadioSeparata", None)
		if lista_radio is not None and lista_radio():
			return
		self.session.execDialog(self.servicelist)

	def zapUp(self):
		from Components.HdsTasteRapide import schimba_buchet_la_zap, asezare_neutrino
		asezare = asezare_neutrino(config) and getattr(self, "hdsAsezarePrivitActiva", lambda: True)()
		zap_radio = getattr(self, "_hdsZapRadio", None)
		if zap_radio is not None and zap_radio(-1):
			return
		if asezare:
			curent = self.servicelist.getCurrentSelection()
			if curent is None or not curent.valid():
				return
		if self.servicelist.inBouquet():
			prev = self.servicelist.getCurrentSelection()
			if prev:
				prev = prev.toString()
				while True:
					if schimba_buchet_la_zap(config, asezare):
						if self.servicelist.atBegin():
							self.servicelist.prevBouquet()
					self.servicelist.moveUp()
					cur = self.servicelist.getCurrentSelection()
					if not cur or (not (cur.flags & 64)) or cur.toString() == prev:
						break
		else:
			self.servicelist.moveUp()
		self.servicelist.zap()

	def zapDown(self):
		from Components.HdsTasteRapide import schimba_buchet_la_zap, asezare_neutrino
		asezare = asezare_neutrino(config) and getattr(self, "hdsAsezarePrivitActiva", lambda: True)()
		zap_radio = getattr(self, "_hdsZapRadio", None)
		if zap_radio is not None and zap_radio(1):
			return
		if asezare:
			curent = self.servicelist.getCurrentSelection()
			if curent is None or not curent.valid():
				return
		if self.servicelist.inBouquet():
			prev = self.servicelist.getCurrentSelection()
			if prev:
				prev = prev.toString()
				while True:
					if schimba_buchet_la_zap(config, asezare) and self.servicelist.atEnd():
						self.servicelist.nextBouquet()
					else:
						self.servicelist.moveDown()
					cur = self.servicelist.getCurrentSelection()
					if not cur or (not (cur.flags & 64)) or cur.toString() == prev:
						break
		else:
			self.servicelist.moveDown()
		self.servicelist.zap()

class _HdsMeniuInPregatire(Screen):
	"""The first frame of the menu remains operable while elements are being prepared."""
	def __init__(self, session, nod):
		from xml.etree.ElementTree import Element, SubElement, tostring
		import skin
		aspect = config.skin.layout_meniu.value
		# MCL1312A: with the columns layout the frame has the width of the columns (MenuColoane screen is written in code, Components/HdsMeniuColoane)
		nume = {"dale": "MenuDale", "coloane": "MenuColoane"}.get(aspect, "Menu")
		element, _cale = skin.lookupScreen(nume, 0)
		atribute = dict(element.attrib) if element is not None else dict(position="72,40", size="1776,1000" if aspect == "coloane" else "1000,1000", flags="wfNoBorder", backgroundColor="hdsPanelDialog")
		atribute["name"] = "HdsMeniuInPregatire"
		cadru = Element("screen", atribute)
		SubElement(cadru, "widget", dict(source="Title", render="Label", position="32,24", size="900,56", font="HdsRegular;36", transparent="1"))
		self.skin = tostring(cadru, encoding="unicode")
		Screen.__init__(self, session)
		self.setTitle(_(nod.get("title") or nod.get("text") or ""))
		self["actions"] = ActionMap(["OkCancelActions", "MenuActions"], {"cancel": lambda: self.close(False), "menu": lambda: self.close(False)})


class InfoBarMenu:
	""" Handles a menu action, to open the (main) menu """
	_hdsMeniuOprit = True
	def __init__(self):
		self["MenuActions"] = HelpableActionMap(self, "InfobarMenuActions",
			{
				"mainMenu": (self.mainMenu, _("Enter main menu...")),
			})
		self.session.infobar = None
		self._hdsMeniuPregatit = None
		self._hdsMeniuLucrare = None
		self._hdsMeniuParinte = None
		self._hdsMeniuCerut = False
		self._hdsMeniuCadru = None
		self._hdsMeniuEsec = False
		self._hdsMeniuOprit = False
		self._hdsMeniuCeas = eTimer()
		self._hdsMeniuCeas.callback.append(self._hdsMeniuConstruieste)
		self.onLayoutFinish.append(self._hdsMeniuPorneste)
		self.onClose.append(self._hdsMeniuInchide)

	@staticmethod
	def _hdsMeniuNod():
		menu = mdom.getroot()
		if menu.tag == "menuxml":
			gasit = menu.find(".//menu[@key='mainmenu']")
			if gasit is None:
				gasit = menu.find("./menu")
			menu = gasit if gasit is not None else menu[0]
		return menu

	def _hdsMeniuSemn(self):
		from Components import HdsMeniuOrdine
		from Components.HdsPluginPolicy import extensionConfig
		from Screens.Menu import menuupdater
		from Tools import HdsCautareTema
		c = HdsMeniuOrdine.setari()
		extensii = extensionConfig()
		return (id(mdom.getroot()), HdsCautareTema._generatie,
			config.usage.setup_level.index, config.skin.layout_meniu.value, config.osd.language.value,
			getattr(getattr(config.usage, "hds_pluginuri_meniu_principal", None), "value", True),
			getattr(getattr(config.usage, "hds_meniu_submeniuri", None), "value", False),
			extensii.ascunse.value if extensii is not None else "",
			c.ordine.value if c else "", c.ascunse.value if c else "", HdsMeniuOrdine.sortareAZ(),
			HdsMeniuOrdine._STARE["arata"],
			tuple(SystemInfo.get(k) for k in ("HdsSportPrincipal", "HdsFilmePrincipal", "HdsCautarePrincipal", "HdsIptvConfigurat")),
			tuple(id(p) for p in plugins.getPlugins(PluginDescriptor.WHERE_MENU)),
			repr(menuupdater.getUpdatedMenu("mainmenu")) if menuupdater.updatedMenuAvailable("mainmenu") else "")

	def _hdsMeniuPorneste(self):
		if not self._hdsMeniuOprit and not self._hdsMeniuEsec:
			self._hdsMeniuCeas.start(1, True)
			# VDU1412A: requested menu while preparation was waiting for the window after the key (background=) resumes it immediately.
			lucrare = self._hdsMeniuLucrare
			if self._hdsMeniuCerut and lucrare is not None:
				lucrare["ceas"].start(1, True)

	def _hdsMeniuConstruieste(self):
		if self._hdsMeniuOprit or self._hdsMeniuLucrare is not None:
			return
		from Tools.HdsRaspunsTaste import cedeaza_interfata
		if cedeaza_interfata(self._hdsMeniuCeas, fundal=not self._hdsMeniuCerut):
			return
		import skin
		if skin.altSkinActiv():
			return
		vechi = self._hdsMeniuPregatit
		if vechi is not None and self._hdsMeniuCheie == self._hdsMeniuSemn():
			return
		self._hdsMeniuPregatit = None
		if vechi is not None:
			self.session.deleteDialog(vechi)
		try:
			self._hdsMeniuCheie = self._hdsMeniuSemn()
			meniu = MainMenu(self.session, self._hdsMeniuNod())
			self._hdsMeniuLucrare = skin.pregatesteEcranInEtape(meniu, self.session.desktop, self._hdsMeniuGata, self._hdsMeniuEsuat,
				fundal=lambda: not self._hdsMeniuCerut)
		except Exception as eroare:
			self._hdsMeniuEsuat(None, eroare)

	def _hdsMeniuGata(self, meniu):
		self._hdsMeniuLucrare = None
		if self._hdsMeniuOprit:
			meniu.session.deleteDialog(meniu)
			return
		if self._hdsMeniuCheie != self._hdsMeniuSemn():
			self.session.deleteDialog(meniu)
			self._hdsMeniuPorneste()
			return
		pregatesteRezumat = getattr(self.session, "hdsPregatesteRezumat", None)
		if callable(pregatesteRezumat) and not getattr(meniu, "_hdsRezumatIncercat", False):
			# Not even the small display summary is built on the key.
			# We use the same session contract as the permanent list.
			meniu._hdsRezumatIncercat = True
			rezumat = None
			try:
				import skin
				clasa = meniu.createSummary()
				rezumat = clasa(self.session, meniu)
				meniu._hdsRezumat = rezumat
				nume = getattr(meniu, "skinName", ())
				meniu._hdsRezumatSemn = (clasa, tuple(nume) if isinstance(nume, list) else nume,
					getattr(meniu, "skinSummary", None), meniu.__dict__.get("skin_summary"), self.session.summary_desktop)
				sesiune = self.session
				def inchideRezumat():
					actual = getattr(meniu, "_hdsRezumat", None)
					meniu._hdsRezumat = None
					if actual is not None:
						sesiune.deleteDialog(actual)
				meniu.onClose.append(inchideRezumat)
				self._hdsMeniuParinte = meniu
				self._hdsMeniuLucrare = skin.pregatesteEcranInEtape(rezumat, self.session.summary_desktop,
					lambda gata: self._hdsMeniuRezumatGata(meniu), self._hdsMeniuRezumatEsuat,
					fundal=lambda: not self._hdsMeniuCerut)
				return
			except Exception as eroare:
				self._hdsMeniuParinte = None
				meniu._hdsRezumat = None
				meniu.hdsPastreazaRezumat = False
				if rezumat is not None:
					self.session.deleteDialog(rezumat)
				print("[HdsTemaFelii] pregatirea rezumatului: %s" % type(eroare).__name__)
		self._hdsMeniuPregatit = meniu
		cadru = self._hdsMeniuCadru
		if self._hdsMeniuCerut and self.session.current_dialog is cadru and cadru is not None:
			cadru.close(True)

	def _hdsMeniuRezumatGata(self, meniu):
		self._hdsMeniuParinte = None
		meniu.hdsPastreazaRezumat = True
		self._hdsMeniuGata(meniu)

	def _hdsMeniuRezumatEsuat(self, rezumat, eroare):
		meniu = self._hdsMeniuParinte
		self._hdsMeniuParinte = None
		meniu._hdsRezumat = None
		meniu.hdsPastreazaRezumat = False
		self.session.deleteDialog(rezumat)
		print("[HdsTemaFelii] pregatirea rezumatului: %s" % type(eroare).__name__)
		self._hdsMeniuGata(meniu)

	def _hdsMeniuEsuat(self, meniu, eroare):
		print("[HdsTemaFelii] pregatirea meniului: %s" % type(eroare).__name__)
		self._hdsMeniuEsec = True
		self._hdsMeniuLucrare = None
		if meniu is not None:
			try:
				self.session.deleteDialog(meniu)
			except Exception:
				pass
		cadru = self._hdsMeniuCadru
		if self._hdsMeniuCerut and cadru is not None and self.session.current_dialog is cadru:
			cadru.close(True)

	def _hdsMeniuArata(self):
		meniu = self._hdsMeniuPregatit
		self._hdsMeniuCerut = False
		self.session.infobar = self
		# The object and summary remain ready between openings, like the channel list.
		alege = getattr(meniu, "_listaAlege", None)
		if callable(alege) and not getattr(meniu, "_modDale", False):
			alege()
		self.session.execDialog(meniu)
		meniu.isTmp = False
		meniu.callback = self.mainMenuClosed

	def _hdsMeniuDupaCadru(self, continua=False):
		self._hdsMeniuCadru = None
		self._hdsMeniuCerut = False
		if self._hdsMeniuOprit or not continua:
			self.mainMenuClosed()
			return
		if self._hdsMeniuPregatit is not None:
			self._hdsMeniuArata()
		else:
			self.session.openWithCallback(self.mainMenuClosed, MainMenu, self._hdsMeniuNod())

	def _hdsMeniuInchide(self):
		self._hdsMeniuOprit = True
		self._hdsMeniuCeas.stop()
		lucrare = self._hdsMeniuLucrare
		self._hdsMeniuLucrare = None
		parinte = getattr(self, "_hdsMeniuParinte", None)
		self._hdsMeniuParinte = None
		if lucrare is not None:
			ecran = lucrare["anuleaza"]()
			if parinte is not None and getattr(parinte, "_hdsRezumat", None) is ecran:
				parinte._hdsRezumat = None
			self.session.deleteDialog(ecran)
		if parinte is not None:
			self.session.deleteDialog(parinte)
		meniu = self._hdsMeniuPregatit
		self._hdsMeniuPregatit = None
		if meniu is not None:
			self.session.deleteDialog(meniu)

	def _hdsMeniuTerminaPeTasta(self, eticheta="pe tasta"):
		"""VDU1412A 18:25 (Eduard 10.12 13:01 "not even the first 2 minutes"): MENU pressed before slice preparation is ready
		no longer shows the empty frame _HdsMenuInPreparation filled after 1,5-2,8 s: remaining steps (menu, then
		small display summary) run on the spot. True = prepared menu is ready to be shown."""
		from time import monotonic
		inceput = monotonic()
		self._hdsMeniuCerut = True
		try:
			for _i in range(4):
				if self._hdsMeniuPregatit is not None and self._hdsMeniuCheie == self._hdsMeniuSemn():
					print("[HdsTemaFelii] meniu %s: cale=termina ms=%.0f" % (eticheta, (monotonic() - inceput) * 1000))
					return True
				if self._hdsMeniuOprit or self._hdsMeniuEsec:
					return False
				lucrare = self._hdsMeniuLucrare
				if lucrare is None and _i == 0:
					# Preparation not started yet (delayed by key window or after a close): starts now, requested. A key still
					# in the queue delays startup once (cedeaza_interfata); the second time it does not.
					for _j in range(2):
						self._hdsMeniuCeas.stop()
						self._hdsMeniuConstruieste()
						lucrare = self._hdsMeniuLucrare
						if lucrare is not None:
							break
					self._hdsMeniuCeas.stop()
				if lucrare is None:
					return False
				# Even with False (failed summary still leaves the menu ready) the loop checks the state again.
				lucrare["termina"]()
			return False
		except Exception as eroare:
			print("[HdsTemaFelii] meniu %s: %s" % (eticheta, type(eroare).__name__))
			return False
		finally:
			self._hdsMeniuCerut = False

	def hdsEtapaMeniu(self):
		"""VDU1412A 20:40 (Eduard 20:32, Components/HdsEtapaPornire.py): main menu, with small display summary
		and theme index, is all built before the interface is shown. True = menu prepared is ready."""
		if self._hdsMeniuOprit or self._hdsMeniuEsec:
			return False
		self._hdsMeniuCeas.stop()
		gata = self._hdsMeniuTerminaPeTasta(eticheta="in etapa pornirii")
		if not gata and not self._hdsMeniuOprit and not self._hdsMeniuEsec and self._hdsMeniuLucrare is None:
			# Reserve: slices after the interface.
			self._hdsMeniuCeas.start(1, True)
		return gata

	def _hdsMeniuDirect(self):
		"""Nothing started yet (or old key, failure): menu is built directly, like on a35. Slice preparation is not removed:
		it resumes in the background after closing the menu (mainMenuClosed)."""
		from time import monotonic
		inceput = monotonic()
		self._hdsMeniuCerut = False
		self._hdsMeniuCeas.stop()
		lucrare = self._hdsMeniuLucrare
		if lucrare is not None:
			# Started work (menu or summary) resumes from the beginning after closing.
			self._hdsMeniuLucrare = None
			parinte = self._hdsMeniuParinte
			self._hdsMeniuParinte = None
			ecran = lucrare["anuleaza"]()
			if parinte is not None and getattr(parinte, "_hdsRezumat", None) is ecran:
				parinte._hdsRezumat = None
			try:
				self.session.deleteDialog(ecran)
				if parinte is not None:
					self.session.deleteDialog(parinte)
			except Exception:
				pass
		self.session.openWithCallback(self.mainMenuClosed, MainMenu, self._hdsMeniuNod())
		print("[HdsTemaFelii] meniu pe tasta: cale=direct ms=%.0f" % ((monotonic() - inceput) * 1000))

	def mainMenu(self):
		self._hdsMeniuPrincipal()
		# CAN2112B: once, over the menu, never over a channel: what is missing from a small image and where to put it. The module that
		# knows it is loaded at startup (HdsLimbaRestaurare); the key does not load anything.
		import sys
		completari = sys.modules.get("Components.HdsCompletariAutomate")
		if completari is not None and completari.DE_ARATAT[0] and isinstance(self.session.current_dialog, MainMenu):
			repornire = sys.modules.get("Components.HdsRepornireHotarata")
			if repornire is None or not repornire.hotarata():
				completari.arata(self.session)

	def _hdsMeniuPrincipal(self):
		import skin
		if not skin.altSkinActiv() and not self._hdsMeniuEsec:
			self.session.infobar = self
			if self._hdsMeniuPregatit is not None and self._hdsMeniuCheie == self._hdsMeniuSemn():
				self._hdsMeniuArata()
			elif self._hdsMeniuTerminaPeTasta():
				self._hdsMeniuArata()
			else:
				self._hdsMeniuDirect()
			return
		print("loading mainmenu XML...")
		menu = mdom.getroot()
		if menu.tag == "menuxml":
			# direct truth test on an XML element
			# (ElementTree) instead of "is not None" -- an Element found but without children is
			# FALSE at "or" (Python warning 3.12+, __bool__ on Element is deprecated), so the "or" chain
			# could skip a found-but-empty menu and wrongly choose the next alternative.
			gasit = menu.find(".//menu[@key='mainmenu']")
			if gasit is None:
				gasit = menu.find("./menu")
			if gasit is None:
				gasit = menu[0]
			menu = gasit
		assert menu.tag == "menu", "root element in menu must be 'menu'!"

		self.session.infobar = self
		# so we can access the currently active infobar from screens opened from within the mainmenu
		# at the moment used from the SubserviceSelection

		self.session.openWithCallback(self.mainMenuClosed, MainMenu, menu)

	def mainMenuClosed(self, *val):
		self.session.infobar = None
		self._hdsMeniuPorneste()

class InfoBarSimpleEventView:
	""" Opens the Eventview for now/next """
	def __init__(self):
		self["EPGActions"] = HelpableActionMap(self, "InfobarEPGActions",
			{
				"showEventInfo": (self.openEventView, _("show event details")),
				"showInfobarOrEpgWhenInfobarAlreadyVisible": self.showEventInfoWhenNotVisible,
			})

	def showEventInfoWhenNotVisible(self):
		if self.shown:
			self.openEventView()
		else:
			self.toggleShow()
			return 1

	def openEventView(self):
		epglist = [ ]
		self.epglist = epglist
		service = self.session.nav.getCurrentService()
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		# "service.info()" without guard
		# that service is not None -- crash if Info is pressed without any current service playing.
		# Same guard as in getNowNext() (line 736 of this file).
		info = service and service.info()
		ptr = info and info.getEvent(0)
		if ptr:
			epglist.append(ptr)
		ptr = info and info.getEvent(1)
		if ptr:
			epglist.append(ptr)
		if epglist:
			self.session.open(EventViewSimple, epglist[0], ServiceReference(ref), self.eventViewCallback)

	def eventViewCallback(self, setEvent, setService, val): #used for now/next displaying
		epglist = self.epglist
		if len(epglist) > 1:
			tmp = epglist[0]
			epglist[0] = epglist[1]
			epglist[1] = tmp
			setEvent(epglist[0])

class SimpleServicelist:
	def __init__(self, services):
		self.services = services
		self.length = len(services)
		self.current = 0

	def selectService(self, service):
		if not self.length:
			self.current = -1
			return False
		else:
			self.current = 0
			while self.services[self.current].ref != service:
				self.current += 1
				if self.current >= self.length:
					return False
		return True

	def nextService(self):
		if not self.length:
			return
		if self.current+1 < self.length:
			self.current += 1
		else:
			self.current = 0

	def prevService(self):
		if not self.length:
			return
		if self.current-1 > -1:
			self.current -= 1
		else:
			self.current = self.length - 1

	def currentService(self):
		if not self.length or self.current >= self.length:
			return None
		return self.services[self.current]

def hdsPornestePlugin(plugin, session, servicelist=None):
	"""runPlugin from the bar and from the movie player. A descriptor opens according to its signature (PluginDescriptor.open);
	image rows from the SUB key (Screens/AudioSelection.py) are simple functions, with session= and optionally servicelist=."""
	deschide = getattr(plugin, "deschide", None)
	if deschide is not None:
		deschide(session, servicelist)
	elif servicelist is not None:
		plugin(session = session, servicelist = servicelist)
	else:
		plugin(session = session)

class InfoBarEPG:
	""" EPG - Opens an EPG list when the showEPGList action fires """
	def __init__(self):
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evUpdatedEventInfo: self.__evEventInfoChanged,
			})

		self.is_now_next = False
		self.dlg_stack = [ ]
		self.bouquetSel = None
		self.eventView = None
		self["EPGActions"] = HelpableActionMap(self, "InfobarEPGActions",
			{
				"showEventInfo": (self.openEventView, _("show EPG...")),
				"showEventInfoPlugin": (self.showEventInfoPlugins, _("list of EPG views...")),
				"showInfobarOrEpgWhenInfobarAlreadyVisible": self.showEventInfoWhenNotVisible,
			})

	def showEventInfoWhenNotVisible(self):
		if self.shown:
			self.openEventView()
		else:
			self.toggleShow()
			return 1

	def zapToService(self, service):
		if not service is None:
			# HDSatelit: guide opened by short INFO immediately
			# after startup comes with list root None; comparison with None throws ValueError in SWIG ("invalid null
			# reference in method 'eServiceReference___ne__'"), so red ("Zap") stopped enigma2 (bsodFatal). Same from the
			# guide opened by Multi EPG (EventView) and from bouquet selection. Test: tests/test_info_scurt.py.
			root = self.servicelist.getRoot()
			if root is None or root != self.epg_bouquet: #already in correct bouquet?
				self.servicelist.clearPath()
				if self.servicelist.bouquet_root != self.epg_bouquet:
					self.servicelist.enterPath(self.servicelist.bouquet_root)
				self.servicelist.enterPath(self.epg_bouquet)
			self.servicelist.setCurrentSelection(service) #select the service in servicelist
			return self.servicelist.zap()

	def getBouquetServices(self, bouquet):
		services = [ ]
		servicelist = eServiceCenter.getInstance().list(bouquet)
		if not servicelist is None:
			while True:
				service = servicelist.getNext()
				if not service.valid(): #check if end of list
					break
				if service.flags & (eServiceReference.isDirectory | eServiceReference.isMarker): #ignore non playable services
					continue
				services.append(ServiceReference(service))
		return services

	def openBouquetEPG(self, bouquet, withCallback=True, services=None):
		# HDSatelit: returns True when the guide opened (openMultiServiceEPGSilent otherwise switches to the
		# channel guide); services = channels already read, so a large list is not traversed twice
		if services is None:
			services = self.getBouquetServices(bouquet)
		if services:
			self.epg_bouquet = bouquet
			# graphic guide (Screens/HdsGhidGrafic.py, RW2): with 'TV guide as grid' setting (factory No) or chosen
			# from 'Choose guide type'; same place for EPG, held INFO, Multi EPG from details and guide without EPG
			grila = getattr(self, "hds_grila_o_data", False) or getattr(getattr(config.usage, "hds_ghid_grafic", None), "value", False)
			self.hds_grila_o_data = False
			if grila:
				return self.hdsDeschideGrila(bouquet, services, withCallback)
			if withCallback:
				self.dlg_stack.append(self.session.openWithCallback(self.closed, EPGSelection, services, self.zapToService, None, self.changeBouquetCB))
			else:
				self.session.open(EPGSelection, services, self.zapToService, None, self.changeBouquetCB)
			return True
		return False

	def hdsDeschideGrila(self, bouquet, services, withCallback=True):
		from Screens.HdsGhidGrafic import HdsGhidGrafic
		buchete = self.servicelist.getBouquetList() or []
		nume = ""
		cheie = bouquet.toCompareString()
		for n, b in buchete:
			if b.toCompareString() == cheie:
				nume = n
				break
		if not nume:
			nume = ServiceReference(bouquet).getServiceName()
		argumente = (HdsGhidGrafic, services, self.zapToService, None, self.changeBouquetCB)
		optiuni = {"buchete": buchete, "alegeBuchet": self.hdsAlegeBuchetGrila, "numeBuchet": nume, "ghidLista": True}

		def inchisa(ret=False, lista=None):
			# MENU > 'Guide in list' closes the grid with its channels; the list opens only now, after closing
			if withCallback:
				self.closed(ret)
			if lista:
				self.hdsGhidInLista(lista)
		ecran = self.session.openWithCallback(inchisa, *argumente, **optiuni)
		if withCallback:
			self.dlg_stack.append(ecran)
		return True

	def hdsAlegeBuchetGrila(self, bouquet, epg, nume=""):
		"""blue key from the graphic guide: other bouquet; switching from the guide uses it (epg_bouquet)"""
		services = self.getBouquetServices(bouquet)
		if services:
			self.epg_bouquet = bouquet
		# an empty bouquet is shown empty ("Bouquet has no channels."), the old one does not remain without any sign
		epg.setServices(services, nume)

	def hdsGhidInLista(self, services):
		"""MENU > 'Guide in list' from the graphic guide: same bouquet in the regular guide, opened after closing the grid"""
		if services:
			self.dlg_stack.append(self.session.openWithCallback(self.closed, EPGSelection, services, self.zapToService, None,
				self.changeBouquetCB))

	def hdsGhidGrafic(self):
		"""'Graphic guide' from 'Choose guide type': grid of the current bouquet, whatever the setting"""
		self.hds_grila_o_data = True
		try:
			self.hdsGhidBuchetCurent()
		finally:
			self.hds_grila_o_data = False

	def changeBouquetCB(self, direction, epg):
		if self.bouquetSel:
			if direction > 0:
				self.bouquetSel.down()
			else:
				self.bouquetSel.up()
			bouquet = self.bouquetSel.getCurrent()
			services = self.getBouquetServices(bouquet)
			if services:
				self.epg_bouquet = bouquet
				epg.setServices(services)

	def closed(self, ret=False):
		closedScreen = self.dlg_stack.pop()
		# Screen is a dict, and Session.processDelay calls doClose (which clears it) before this callback: the closed screen
		# is false and equal to any other closed screen. Identity is compared; otherwise the reference remained and
		# __evEventInfoChanged wrote on the closed window (GUISkin.setTitle: 'EventViewEPGSelect' without 'instance').
		if self.bouquetSel is not None and closedScreen is self.bouquetSel:
			self.bouquetSel = None
		elif self.eventView is not None and closedScreen is self.eventView:
			self.eventView = None
			# is_now_next not reset here -- remained True
			# after the screen closed, and the next event change (__evEventInfoChanged) triggered
			# "assert self.eventView" on None -> AssertionError on any channel change
			# after closing a now/next screen.
			self.is_now_next = False
		if ret:
			dlgs=len(self.dlg_stack)
			if dlgs > 0:
				self.dlg_stack[dlgs-1].close(dlgs > 1)

	def openMultiServiceEPG(self, withCallback=True):
		bouquets = self.servicelist.getBouquetList()
		if bouquets is None:
			cnt = 0
		else:
			cnt = len(bouquets)
		if config.usage.multiepg_ask_bouquet.value:
			self.openMultiServiceEPGAskBouquet(bouquets, cnt, withCallback)
		else:
			self.openMultiServiceEPGSilent(bouquets, cnt, withCallback)

	def hdsGhidBuchetCurent(self):
		"""Short EPG opens the current list guide without prompting for the bouquet."""
		bouquets = self.servicelist.getBouquetList() or []
		self.openMultiServiceEPGSilent(bouquets, len(bouquets), True)

	def openMultiServiceEPGAskBouquet(self, bouquets, cnt, withCallback):
		if cnt > 1: # show bouquet list
			if withCallback:
				self.bouquetSel = self.session.openWithCallback(self.closed, BouquetSelector, bouquets, self.openBouquetEPG, enableWrapAround=True)
				self.dlg_stack.append(self.bouquetSel)
			else:
				self.bouquetSel = self.session.open(BouquetSelector, bouquets, self.openBouquetEPG, enableWrapAround=True)
		elif cnt == 1:
			self.openBouquetEPG(bouquets[0][1], withCallback)

	def openMultiServiceEPGSilent(self, bouquets, cnt, withCallback):
		# bouquets can be None (see openMultiServiceEPG, cnt=0
		# but bouquets remains None) -- "for bouquet in bouquets" crashes with TypeError, exactly when
		# pressing Info when the current channel has no EPG (default flow branch).
		bouquets = bouquets or []
		root = self.servicelist.getRoot()
		services = self.getBouquetServices(root) if root is not None else []
		if not services:
			# HDSatelit: after booting on the last
			# channel, the channel list has no root until the first open (hds_startup_suprimat, above), and
			# root.toCompareString() on None stopped enigma2 (any exception from a key reaches bsodFatal:
			# lib/python/python.cpp, main/bsod.cpp). A root without channels ("Satellites", added by the list after flash,
			# bouquet list after FAV, providers) opened nothing. Now, in both cases: the bouquet containing the active
			# channel; if not in any bouquet, the channel guide. Test: tests/test_info_scurt.py.
			root = self.hdsBuchetulCanalului(bouquets)
			if root is None:
				self.openSingleServiceEPG()
				return
			services = None
		rootstr = root.toCompareString()
		current = 0
		for bouquet in bouquets:
			if bouquet[1].toCompareString() == rootstr:
				break
			current += 1
		if current >= cnt:
			current = 0
		if cnt > 1: # create bouquet list for bouq+/-
			# HDSatelit: bouquet position in the list (current), not the number of its first channel
			# (getBouquetNumOffset), which caused Bouquet+/- in the guide to start from a different bouquet.
			self.bouquetSel = SilentBouquetSelector(bouquets, True, current)
		# HDSatelit: even without a bouquet list (cnt 0) the list guide opens; if still nothing opened,
		# the channel guide: short INFO on a channel without EPG always opens a guide.
		if not self.openBouquetEPG(root, withCallback, services):
			self.bouquetSel = None
			self.openSingleServiceEPG()

	def hdsBuchetulCanalului(self, bouquets):
		"""the bouquet (from the bouquet list) containing the active channel, or None."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return None
		refstr = ref.toCompareString()
		for bouquet in bouquets:
			for service in self.getBouquetServices(bouquet[1]):
				if service.ref.toCompareString() == refstr:
					return bouquet[1]
		return None

	def changeServiceCB(self, direction, epg):
		if self.serviceSel:
			if direction > 0:
				self.serviceSel.nextService()
			else:
				self.serviceSel.prevService()
			epg.setService(self.serviceSel.currentService())

	def SingleServiceEPGClosed(self, ret=False):
		self.serviceSel = None

	def openSingleServiceEPG(self):
		ref=self.session.nav.getCurrentlyPlayingServiceReference()
		if ref:
			if self.servicelist.getMutableList() is not None: # bouquet in channellist
				current_path = self.servicelist.getRoot()
				services = self.getBouquetServices(current_path)
				self.serviceSel = SimpleServicelist(services)
				if self.serviceSel.selectService(ref):
					self.session.openWithCallback(self.SingleServiceEPGClosed, EPGSelection, ref, serviceChangeCB = self.changeServiceCB)
				else:
					self.session.openWithCallback(self.SingleServiceEPGClosed, EPGSelection, ref)
			else:
				self.session.open(EPGSelection, ref)

	def showEventInfoPlugins(self):
		list = [(p.name, boundFunction(self.runPlugin, p)) for p in plugins.getPlugins(where = PluginDescriptor.WHERE_EVENTINFO)]
		list.append((_("Ghidul canalului curent"), self.openSingleServiceEPG))
		list.append((_("Ghidul buchetului curent"), self.hdsGhidBuchetCurent))
		list.append((_("Ghid grafic"), self.hdsGhidGrafic))
		self.session.openWithCallback(self.EventInfoPluginChosen, ChoiceBox,
			title=_("Alege tipul de ghid"), list=list, skin_name="EPGExtensionsList")

	def runPlugin(self, plugin):
		# in this bar, this method comes before InfoBarPlugins.runPlugin: any plugin from the blue button passes through here.
		hdsPornestePlugin(plugin, self.session, self.servicelist)

	def EventInfoPluginChosen(self, answer):
		if answer is not None:
			answer[1]()

	def openSimilarList(self, eventid, refstr):
		self.session.open(EPGSelection, refstr, None, eventid)

	def getNowNext(self):
		epglist = [ ]
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		ptr = info and info.getEvent(0)
		if ptr:
			epglist.append(ptr)
		ptr = info and info.getEvent(1)
		if ptr:
			epglist.append(ptr)
		self.epglist = epglist

	def __evEventInfoChanged(self):
		# only the info window opened from here and the only one in the stack receives the new event (not a guide placed alone
		# in the stack, not a closed window).
		if self.is_now_next and len(self.dlg_stack) == 1 and self.eventView is not None and self.dlg_stack[0] is self.eventView:
			self.getNowNext()
			if self.epglist:
				self.eventView.setEvent(self.epglist[0])

	def openEventView(self):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		self.getNowNext()
		epglist = self.epglist
		if not epglist:
			self.is_now_next = False
			epg = eEPGCache.getInstance()
			ptr = ref and ref.valid() and epg.lookupEventTime(ref, -1)
			if ptr:
				epglist.append(ptr)
				ptr = epg.lookupEventTime(ref, ptr.getBeginTime(), +1)
				if ptr:
					epglist.append(ptr)
		else:
			self.is_now_next = True
		if epglist:
			self.eventView = self.session.openWithCallback(self.closed, EventViewEPGSelect, self.epglist[0], ServiceReference(ref), self.eventViewCallback, self.openSingleServiceEPG, self.openMultiServiceEPG, self.openSimilarList)
			self.dlg_stack.append(self.eventView)
		else:
			print("no epg for the service avail.. so we show multiepg instead of eventinfo")
			self.openMultiServiceEPG(False)

	def eventViewCallback(self, setEvent, setService, val): #used for now/next displaying
		epglist = self.epglist
		if len(epglist) > 1:
			tmp = epglist[0]
			epglist[0]=epglist[1]
			epglist[1]=tmp
			setEvent(epglist[0])

class InfoBarRdsDecoder:
	"""provides RDS and Rass support/display"""
	def __init__(self):
		self.rds_display = self.session.instantiateDialog(RdsInfoDisplay)
		self.rass_interactive = None
		# foreign skins (standard names): source RdsDecoder in the bar, for radio text (RDS); only under another skin.
		from Components.HdsNumeStandard import adauga

		def rds(nav=self.session.nav):
			# imported only under foreign skin (add call factory only then).
			from Components.Sources.RdsDecoder import RdsDecoder
			return RdsDecoder(nav)
		adauga(self, "RdsDecoder", rds)

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evEnd: self.__serviceStopped,
				iPlayableService.evUpdatedRassSlidePic: self.RassSlidePicChanged
			})

		self["RdsActions"] = ActionMap(["InfobarRdsActions"],
		{
			"startRassInteractive": self.startRassInteractive
		},-1)

		self["RdsActions"].setEnabled(False)

		self.onLayoutFinish.append(self.rds_display.show)
		self.rds_display.onRassInteractivePossibilityChanged.append(self.RassInteractivePossibilityChanged)

	def RassInteractivePossibilityChanged(self, state):
		self["RdsActions"].setEnabled(state)

	def RassSlidePicChanged(self):
		if not self.rass_interactive:
			service = self.session.nav.getCurrentService()
			decoder = service and service.rdsDecoder()
			if decoder:
				decoder.showRassSlidePicture()

	def __serviceStopped(self):
		if self.rass_interactive is not None:
			rass_interactive = self.rass_interactive
			self.rass_interactive = None
			rass_interactive.close()

	def startRassInteractive(self):
		self.rds_display.hide()
		self.rass_interactive = self.session.openWithCallback(self.RassInteractiveClosed, RassInteractive)

	def RassInteractiveClosed(self, *val):
		if self.rass_interactive is not None:
			self.rass_interactive = None
			self.RassSlidePicChanged()
		self.rds_display.show()

class InfoBarSeek:
	"""handles actions like seeking, pause"""

	SEEK_STATE_PLAY = (0, 0, 0, ">")
	SEEK_STATE_PAUSE = (1, 0, 0, "||")
	SEEK_STATE_EOF = (1, 0, 0, "END")

	def __init__(self, actionmap = "InfobarSeekActions"):
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evSeekableStatusChanged: self.__seekableStatusChanged,
				iPlayableService.evStart: self.__serviceStarted,

				iPlayableService.evEOF: self.__evEOF,
				iPlayableService.evSOF: self.__evSOF,
			})
		self.fast_winding_hint_message_showed = False

		class InfoBarSeekActionMap(HelpableActionMap):
			def __init__(self, screen, *args, **kwargs):
				HelpableActionMap.__init__(self, screen, *args, **kwargs)
				self.screen = screen

			def action(self, contexts, action):
				print("action:", action)
				if action[:5] == "seek:":
					time = int(action[5:])
					self.screen.doSeekRelative(time * 90000)
					return 1
				elif action[:8] == "seekdef:":
					key = int(action[8:])
					time = (-config.seek.selfdefined_13.value, False, config.seek.selfdefined_13.value,
						-config.seek.selfdefined_46.value, False, config.seek.selfdefined_46.value,
						-config.seek.selfdefined_79.value, False, config.seek.selfdefined_79.value)[key-1]
					self.screen.doSeekRelative(time * 90000)
					return 1					
				else:
					return HelpableActionMap.action(self, contexts, action)

		self["SeekActions"] = InfoBarSeekActionMap(self, actionmap,
			{
				"playpauseService": self.playpauseService,
				"pauseService": (self.pauseService, _("pause")),
				"unPauseService": (self.unPauseService, _("continue")),

				"seekFwd": (self.seekFwd, _("skip forward")),
				"seekFwdManual": (self.seekFwdManual, _("skip forward (enter time)")),
				"seekBack": (self.seekBack, _("skip backward")),
				"seekBackManual": (self.seekBackManual, _("skip backward (enter time)"))
			}, prio=-1)
			# give them a little more priority to win over color buttons

		self["SeekActions"].setEnabled(False)

		self.seekstate = self.SEEK_STATE_PLAY
		self.lastseekstate = self.SEEK_STATE_PLAY

		self.onPlayStateChanged = [ ]

		self.lockedBecauseOfSkipping = False

		self.__seekableStatusChanged()
		self.__hdsPregatesteAsteptarea()

	# HDSatelit (SLT0412A, 04.12.2026): ServiceApp (exteplayer3, gstplayer; 4097 with "replace servicemp3", 5001,
	# 5002, so also MediaPlayer2) sends evStart before starting the player and never sends
	# evSeekableStatusChanged. With our patch 0007 (without positive duration it doesn't seek) isCurrentlySeekable()
	# is 0 at evStart, and __seekableStatusChanged leaves SeekActions unlocked for the whole movie: 1/3/4/6/7/9, <<
	# >>, pause did nothing and didn't reach the log. When the service has a seek interface but is not yet seekable,
	# the query repeats rarely (steps below, ~1 minute from start and again from the first evUpdatedInfo, which
	# ServiceApp gives one second after actual start); the first query after start also requests the movie length.
	# A live stream (no length) remains unseekable: digits remain on channel change. DVB channels don't enter
	# here (they send evSeekableStatusChanged).
	HDS_PASI_DERULARE = (500, 1000, 1000, 2000, 2000, 3000, 5000, 5000, 10000, 10000, 20000)

	def __hdsPregatesteAsteptarea(self):
		self.__hdsPas = 0
		self.__hdsCeasDerulare = eTimer()
		self.__hdsCeasDerulare.callback.append(self.__hdsVerificaDerularea)
		self.__hdsUrmaritorDerulare = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__hdsAsteaptaDerularea,
				iPlayableService.evUpdatedInfo: self.__hdsLaPrimaInfo,
			})
		self.__hdsDupaInfo = False
		inchidere = getattr(self, "onClose", None)
		if isinstance(inchidere, list):
			inchidere.append(self.__hdsCeasDerulare.stop)
		self.__hdsAsteaptaDerularea()

	def __hdsDerulareAsteptata(self):
		"""True when the current service has a seek interface, is not a DVB channel, and seek keys are disabled."""
		if self["SeekActions"].enabled:
			return False
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type == 1:
			return False
		service = self.session.nav.getCurrentService()
		return service is not None and service.seek() is not None

	def __hdsAsteaptaDerularea(self):
		"""On service start: if not yet seekable, ask again after HDS_PASI_DERULARE."""
		self.__hdsCeasDerulare.stop()
		self.__hdsPas = 0
		self.__hdsDupaInfo = False
		if self.__hdsDerulareAsteptata():
			self.__hdsCeasDerulare.start(self.HDS_PASI_DERULARE[0], True)

	def __hdsLaPrimaInfo(self):
		"""The first evUpdatedInfo after evStart (ServiceApp: player actually started) resumes steps from the beginning."""
		if self.__hdsDupaInfo:
			return
		self.__hdsDupaInfo = True
		self.__hdsCeasDerulare.stop()
		self.__hdsPas = 0
		if self.__hdsDerulareAsteptata():
			self.__hdsCeasDerulare.start(self.HDS_PASI_DERULARE[0], True)

	def __hdsVerificaDerularea(self):
		"""Only transition unseekable -> seekable: without setSeekState at every step (unpause not requested)."""
		if not self.__hdsDerulareAsteptata():
			return
		if self.isSeekable():
			print("[InfoBarSeek] serviciul a devenit derulabil dupa %d verificari: tastele derularii pornesc" % (self.__hdsPas + 1))
			self.__seekableStatusChanged()
			return
		self.__hdsPas += 1
		if self.__hdsPas < len(self.HDS_PASI_DERULARE):
			self.__hdsCeasDerulare.start(self.HDS_PASI_DERULARE[self.__hdsPas], True)

	def makeStateForward(self, n):
		return (0, n, 0, ">> %dx" % n)

	def makeStateBackward(self, n):
		return (0, -n, 0, "<< %dx" % n)

	def makeStateSlowMotion(self, n):
		return (0, 0, n, "/%d" % n)

	def isStateForward(self, state):
		return state[1] > 1

	def isStateBackward(self, state):
		return state[1] < 0

	def isStateSlowMotion(self, state):
		return state[1] == 0 and state[2] > 1

	def getHigher(self, n, lst):
		for x in lst:
			if x > n:
				return x
		return False

	def getLower(self, n, lst):
		lst = lst[:]
		lst.reverse()
		for x in lst:
			if x < n:
				return x
		return False

	def showAfterSeek(self):
		if isinstance(self, InfoBarShowHide):
			self.doShow()

	def up(self):
		pass

	def down(self):
		pass

	def __filmDinFisier(self):
		"""A movie or song played by servicemp3 (type 4097): board decoder has no slow motion, and in pause >> and
		<< start seeking (jumps between keyframes, lib/service/servicemp3.cpp)."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		return ref is not None and ref.type == 4097

	def __mesajFaraDerulare(self, seek):
		"""Digit jumps work, winding doesn't: a recording without image yet, or a movie from the network in its first
		moments (later the winding on the bar takes it, hdsDeruleaza)."""
		if self.fast_winding_hint_message_showed or not (seek.isCurrentlySeekable() & 1):
			return False
		text = _("Derularea rapidă nu merge acum. Poți sări înainte sau înapoi cu tastele 1, 3, 4, 6, 7 și 9.")
		self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=10)
		self.fast_winding_hint_message_showed = True
		return True

	# HDSatelit (FLM2112B, Eduard 21.12.2026 11:23): >> and << on a movie from the network open the winding on the bar
	# (Components/HdsDerulare.py): the movie waits, the place runs, Play or OK makes a single jump there. None = not open.
	hdsDerulare = None

	def hdsDeruleaza(self, directie, muta=0):
		"""`>>` (1), `<<` (-1) or a move by `muta` seconds (mouse, web). -> True when the winding on the bar took it; False when
		something else plays (file, recording, channel, live stream) or another screen is in front."""
		if self.hdsDerulare is not None:
			if directie:
				self.hdsDerulare.apasa(directie)
			if muta:
				self.hdsDerulare.muta(muta)
			return True
		if not self.execing or self.session.current_dialog is not self or self.seekstate == self.SEEK_STATE_EOF:
			return False
		from Components import HdsDerulare
		loc = HdsDerulare.locul(self.session)
		if loc is None:
			return False
		self.__hdsPeLoc, self.__hdsDeUnde = self.seekstate == self.SEEK_STATE_PAUSE, loc[0]
		self.setSeekState(self.SEEK_STATE_PAUSE)
		poze = getattr(self, "hdsPozeDerulare", None)
		self.hdsDerulare = self.session.openWithCallback(self.__hdsDupaDerulare, HdsDerulare.ecran(), loc, directie, muta, poze and poze())
		if self.hdsDerulare is None:
			self.setSeekState(self.SEEK_STATE_PLAY)
			return False
		self.__hdsServiciuDerulat = self.session.nav.getCurrentlyPlayingServiceReference()
		return True

	def __hdsDupaDerulare(self, rezultat=None):
		self.hdsDerulare = None
		if self.session.nav.getCurrentlyPlayingServiceReference() != self.__hdsServiciuDerulat:
			return          # something else started meanwhile
		if rezultat == "stop":
			leave = getattr(self, "leavePlayer", None)
			if leave is not None:
				leave()
				return
			rezultat = None
		if rezultat is not None:
			self.doSeekRelative(int((rezultat - self.__hdsDeUnde) * 90000))
		if rezultat is not None or not self.__hdsPeLoc:
			self.setSeekState(self.SEEK_STATE_PLAY)

	def getSeek(self):
		if getattr(getattr(self, "hdsIntarziere", None), "stare", "oprit") != "oprit":
			return None		# IAT2112A: a live channel whose picture waits for the translation keeps the keys of a live channel
		service = self.session.nav.getCurrentService()
		if service is None:
			return None

		seek = service.seek()

		if seek is None or not seek.isCurrentlySeekable():
			return None

		return seek

	def isSeekable(self):
		if self.getSeek() is None:
			return False
		return True

	def __seekableStatusChanged(self):
#		print "seekable status changed!"
		if getattr(getattr(self, "hdsIntarziere", None), "stare", "oprit") != "oprit":
			self["SeekActions"].setEnabled(False)
			return		# no "play" here: the picture may be waiting
		derulabil = self.isSeekable()
		if bool(self["SeekActions"].enabled) != bool(derulabil):
			print("[InfoBarSeek] context=%s activ=%s" % (self["SeekActions"].contexts, bool(derulabil)))
		if not derulabil:
			self["SeekActions"].setEnabled(False)
#			print "not seekable, return to play"
			self.setSeekState(self.SEEK_STATE_PLAY)
		else:
			self["SeekActions"].setEnabled(True)
#			print "seekable"

	def __serviceStarted(self):
		self.fast_winding_hint_message_showed = False
		self.seekstate = self.SEEK_STATE_PLAY
		self.__seekableStatusChanged()

	def setSeekState(self, state):
		service = self.session.nav.getCurrentService()

		if service is None:
			return False

		if not self.isSeekable():
			if state not in (self.SEEK_STATE_PLAY, self.SEEK_STATE_PAUSE):
				state = self.SEEK_STATE_PLAY

		pauseable = service.pause()

		if pauseable is None:
			print("not pauseable.")
			state = self.SEEK_STATE_PLAY

		anterior = self.seekstate
		self.seekstate = state

		if pauseable is not None:
			if self.seekstate[0]:
				print("resolved to PAUSE")
				pauseable.pause()
			elif self.seekstate[1]:
				print("resolved to FAST FORWARD")
				if pauseable.setFastForward(self.seekstate[1]):
					self.__hdsSaltInLocDeDerulare(anterior)
			elif self.seekstate[2]:
				print("resolved to SLOW MOTION")
				if pauseable.setSlowMotion(self.seekstate[2]):
					self.__hdsSaltInLocDeDerulare(anterior)
			else:
				print("resolved to PLAY")
				pauseable.unpause()

		for c in self.onPlayStateChanged:
			c(self.seekstate)

		self.checkSkipShowHideLock()
		# screen protection (Screens/ScreenSaver.py): pause requests it, resume stops it.
		if hasattr(self, "screenSaverTimerStart"):
			self.screenSaverTimerStart()

		return True

	def __hdsSaltInLocDeDerulare(self, anterior):
		"""HDSatelit (SLT0412A): service refused fast seeking (ServiceApp: setFastForward and setSlowMotion always return -1,
		without other effect), and the bar would have shown ">> 2x" with the movie playing normally: << and >> seemed to do
		nothing. Outside DVB channels (there the board decoder, as before) the state remains the previous one (play or
		pause), and << and >> jump back or forward as much as keys 1 and 3. Held, they request the seek time as before."""
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type == 1:
			return
		directie = -1 if self.seekstate[1] < 0 else 1
		self.seekstate = anterior if anterior in (self.SEEK_STATE_PLAY, self.SEEK_STATE_PAUSE) else self.SEEK_STATE_PLAY
		secunde = config.seek.selfdefined_13.value
		print("[InfoBarSeek] derularea rapida refuzata de serviciu: salt de %+d s in locul ei" % (directie * secunde))
		self.doSeekRelative(directie * secunde * 90000)

	def playpauseService(self):
		if self.seekstate != self.SEEK_STATE_PLAY:
			self.unPauseService()
		else:
			self.pauseService()

	def pauseService(self):
		if self.seekstate == self.SEEK_STATE_PAUSE:
			if config.seek.on_pause.value == "play":
				self.unPauseService()
			elif config.seek.on_pause.value == "step":
				self.doSeekRelative(1)
			elif config.seek.on_pause.value == "last":
				self.setSeekState(self.lastseekstate)
				self.lastseekstate = self.SEEK_STATE_PLAY
		else:
			if self.seekstate != self.SEEK_STATE_EOF:
				self.lastseekstate = self.seekstate
			self.setSeekState(self.SEEK_STATE_PAUSE);

	def unPauseService(self):
		print("unpause")
		if self.seekstate == self.SEEK_STATE_PLAY:
			return 0
		reia = getattr(self, "hdsReiaPc", None)     # InfoBarTimeshift
		if reia is not None and reia():
			return
		self.setSeekState(self.SEEK_STATE_PLAY)

	def doSeek(self, pts):
		seekable = self.getSeek()
		if seekable is None:
			return
		seekable.seekTo(pts)

	def doSeekRelative(self, pts):
		seekable = self.getSeek()
		if seekable is None:
			print("[InfoBarSeek] salt relativ pts=%s: serviciul nu ofera derulare" % pts)
			return
		prevstate = self.seekstate

		if self.seekstate == self.SEEK_STATE_EOF:
			if prevstate == self.SEEK_STATE_PAUSE:
				self.setSeekState(self.SEEK_STATE_PAUSE)
			else:
				self.setSeekState(self.SEEK_STATE_PLAY)
		rezultat = seekable.seekRelative(pts<0 and -1 or 1, abs(pts))
		print("[InfoBarSeek] salt relativ pts=%s rezultat=%s" % (pts, rezultat))
		if abs(pts) > 100 and config.usage.show_infobar_on_skip.value:
			self.showAfterSeek()

	def seekFwd(self):
		if self.hdsDeruleaza(1):
			return
		seek = self.getSeek()
		if seek and not (seek.isCurrentlySeekable() & 2):
			if self.__mesajFaraDerulare(seek):
				return
			return 0 # trade as unhandled action
		if self.seekstate == self.SEEK_STATE_PLAY:
			self.setSeekState(self.makeStateForward(int(config.seek.enter_forward.value)))
		elif self.seekstate == self.SEEK_STATE_PAUSE:
			if len(config.seek.speeds_slowmotion.value) and not self.__filmDinFisier():
				self.setSeekState(self.makeStateSlowMotion(config.seek.speeds_slowmotion.value[-1]))
			else:
				self.setSeekState(self.makeStateForward(int(config.seek.enter_forward.value)))
		elif self.seekstate == self.SEEK_STATE_EOF:
			pass
		elif self.isStateForward(self.seekstate):
			speed = self.seekstate[1]
			if self.seekstate[2]:
				speed //= self.seekstate[2]
			speed = self.getHigher(speed, config.seek.speeds_forward.value)
			self.setSeekState(self.makeStateForward(speed) if speed else self.SEEK_STATE_PLAY)
		elif self.isStateBackward(self.seekstate):
			speed = -self.seekstate[1]
			if self.seekstate[2]:
				speed //= self.seekstate[2]
			speed = self.getLower(speed, config.seek.speeds_backward.value)
			if speed:
				self.setSeekState(self.makeStateBackward(speed))
			else:
				self.setSeekState(self.SEEK_STATE_PLAY)
		elif self.isStateSlowMotion(self.seekstate):
			speed = self.getLower(self.seekstate[2], config.seek.speeds_slowmotion.value) or config.seek.speeds_slowmotion.value[0]
			self.setSeekState(self.makeStateSlowMotion(speed))

	def seekBack(self):
		if self.hdsDeruleaza(-1):
			return
		seek = self.getSeek()
		if seek and not (seek.isCurrentlySeekable() & 2):
			if self.__mesajFaraDerulare(seek):
				return
			return 0 # trade as unhandled action
		seekstate = self.seekstate
		if seekstate == self.SEEK_STATE_PLAY:
			self.setSeekState(self.makeStateBackward(int(config.seek.enter_backward.value)))
		elif seekstate == self.SEEK_STATE_EOF:
			self.setSeekState(self.makeStateBackward(int(config.seek.enter_backward.value)))
			self.doSeekRelative(-6)
		elif seekstate == self.SEEK_STATE_PAUSE:
			if self.__filmDinFisier():
				# a movie has no step-by-step back: << from pause starts seeking backward.
				self.setSeekState(self.makeStateBackward(int(config.seek.enter_backward.value)))
			else:
				self.doSeekRelative(-1)
		elif self.isStateForward(seekstate):
			speed = seekstate[1]
			if seekstate[2]:
				speed //= seekstate[2]
			speed = self.getLower(speed, config.seek.speeds_forward.value)
			if speed:
				self.setSeekState(self.makeStateForward(speed))
			else:
				self.setSeekState(self.SEEK_STATE_PLAY)
		elif self.isStateBackward(seekstate):
			speed = -seekstate[1]
			if seekstate[2]:
				speed //= seekstate[2]
			speed = self.getHigher(speed, config.seek.speeds_backward.value)
			self.setSeekState(self.makeStateBackward(speed) if speed else self.SEEK_STATE_PLAY)
		elif self.isStateSlowMotion(seekstate):
			speed = self.getHigher(seekstate[2], config.seek.speeds_slowmotion.value)
			if speed:
				self.setSeekState(self.makeStateSlowMotion(speed))
			else:
				self.setSeekState(self.SEEK_STATE_PAUSE)

	def seekFwdManual(self):
		self.session.openWithCallback(self.fwdSeekTo, MinuteInput)

	def fwdSeekTo(self, minutes):
		print("Seek", minutes, "minutes forward")
		self.doSeekRelative(minutes * 60 * 90000)

	def seekBackManual(self):
		self.session.openWithCallback(self.rwdSeekTo, MinuteInput)

	def rwdSeekTo(self, minutes):
		print("rwdSeekTo")
		self.doSeekRelative(-minutes * 60 * 90000)

	def checkSkipShowHideLock(self):
		wantlock = self.seekstate != self.SEEK_STATE_PLAY

		# Release our own lock even if the option was switched off meanwhile
		# (web /movies or TV menu during pause/seek); otherwise the bar stays forever.
		if self.lockedBecauseOfSkipping and not wantlock:
			self.unlockShow()
			self.lockedBecauseOfSkipping = False

		if config.usage.show_infobar_on_skip.value:
			if wantlock and not self.lockedBecauseOfSkipping:
				self.lockShow()
				self.lockedBecauseOfSkipping = True

	def calcRemainingTime(self):
		seekable = self.getSeek()
		if seekable is not None:
			len = seekable.getLength()
			try:
				tmp = self.cueGetEndCutPosition()
				if tmp:
					len = [False, tmp]
			except:
				pass
			pos = seekable.getPlayPosition()
			speednom = self.seekstate[1] or 1
			speedden = self.seekstate[2] or 1
			if not len[0] and not pos[0]:
				if len[1] <= pos[1]:
					return 0
				time = (len[1] - pos[1])*speedden//(90*speednom)
				return time
		return False
		
	def __evEOF(self):
		if self.seekstate == self.SEEK_STATE_EOF or getattr(getattr(self, "hdsIntarziere", None), "stare", "oprit") != "oprit":
			return

		# if we are seeking forward, we try to end up ~1s before the end, and pause there.
		seekstate = self.seekstate
		if self.seekstate != self.SEEK_STATE_PAUSE:
			self.setSeekState(self.SEEK_STATE_EOF)

		if seekstate not in (self.SEEK_STATE_PLAY, self.SEEK_STATE_PAUSE): # if we are seeking
			seekable = self.getSeek()
			if seekable is not None:
				seekable.seekTo(-1)
		if seekstate == self.SEEK_STATE_PLAY: # regular EOF
			self.doEofInternal(True)
		else:
			self.doEofInternal(False)

	def doEofInternal(self, playing):
		pass		# Defined in subclasses

	def __evSOF(self):
		if getattr(getattr(self, "hdsIntarziere", None), "stare", "oprit") != "oprit":
			return
		self.setSeekState(self.SEEK_STATE_PLAY)
		self.doSeek(0)

from Screens.PVRState import PVRState, TimeshiftState

class InfoBarPVRState:
	def __init__(self, screen=PVRState, force_show = False):
		self.onPlayStateChanged.append(self.__playStateChanged)
		self.pvrStateDialog = self.session.instantiateDialog(screen)
		self.onShow.append(self._mayShow)
		self.onHide.append(self.pvrStateDialog.hide)
		self.force_show = force_show

	def _mayShow(self):
		if self.execing and self.seekstate != self.SEEK_STATE_PLAY:
			self.pvrStateDialog.show()

	def __playStateChanged(self, state):
		playstateString = state[3]
		# ">", "||", ">> 8x" are signs; movie end is stated in words.
		self.pvrStateDialog["state"].setText(_("Sfârșit") if playstateString == "END" else playstateString)
		# foreign skins: status icon and speed (PVRState.stareTema, MOH 0.7.5).
		stareTema = getattr(self.pvrStateDialog, "stareTema", None)
		if stareTema is not None:
			stareTema(playstateString)

		# if we return into "PLAY" state, ensure that the dialog gets hidden if there will be no infobar displayed
		if not config.usage.show_infobar_on_skip.value and self.seekstate == self.SEEK_STATE_PLAY and not self.force_show:
			self.pvrStateDialog.hide()
		else:
			self._mayShow()

class InfoBarTimeshiftState(InfoBarPVRState):
	def __init__(self):
		InfoBarPVRState.__init__(self, screen=TimeshiftState, force_show = True)
		self.__hideTimer = eTimer()
		self.__hideTimer.callback.append(self.__hideTimeshiftState)

	def _mayShow(self):
		if self.execing and self.timeshift_enabled:
			self.pvrStateDialog.show()
			if self.seekstate == self.SEEK_STATE_PLAY and not self.shown:
				self.__hideTimer.start(5*1000, True)

	def __hideTimeshiftState(self):
		self.pvrStateDialog.hide()

class InfoBarShowMovies:

	# i don't really like this class.
	# it calls a not further specified "movie list" on up/down/movieList,
	# so this is not more than an action map
	def __init__(self):
		self["MovieListActions"] = HelpableActionMap(self, "InfobarMovieListActions",
			{
				"movieList": (self.showMovies, _("movie list")),
				"up": (self.showMovies, _("movie list")),
				"down": (self.showMovies, _("movie list"))
			})

# InfoBarTimeshift requires InfoBarSeek, instantiated BEFORE!

# Hrmf.
#
# Timeshift works the following way:
#                                         demux0   demux1                    "TimeshiftActions" "TimeshiftActivateActions" "SeekActions"
# - normal playback                       TUNER    unused      PLAY               enable                disable              disable
# - user presses "yellow" button.         FILE     record      PAUSE              enable                disable              enable
# - user presess pause again              FILE     record      PLAY               enable                disable              enable
# - user fast forwards                    FILE     record      FF                 enable                disable              enable
# - end of timeshift buffer reached       TUNER    record      PLAY               enable                enable               disable
# - user backwards                        FILE     record      BACK  # !!         enable                disable              enable
#

# in other words:
# - when a service is playing, pressing the "timeshiftStart" button ("yellow") enables recording ("enables timeshift"),
# freezes the picture (to indicate timeshift), sets timeshiftMode ("activates timeshift")
# now, the service becomes seekable, so "SeekActions" are enabled, "TimeshiftEnableActions" are disabled.
# - the user can now PVR around
# - if it hits the end, the service goes into live mode ("deactivates timeshift", it's of course still "enabled")
# the service looses it's "seekable" state. It can still be paused, but just to activate timeshift right
# after!
# the seek actions will be disabled, but the timeshiftActivateActions will be enabled
# - if the user rewinds, or press pause, timeshift will be activated again

# note that a timeshift can be enabled ("recording") and
# activated (currently time-shifting).

class InfoBarTimeshift:
	def checkTimeshiftRunning(self, returnFunction):
		"""Name requested by plugins: before zap we ask if we stop timeshift; here the answer is always yes."""
		returnFunction(True)

	def timeshiftEnabled(self):
		"""The service also sees pause started or stopped directly by a plugin."""
		try:
			ts = self.getTimeshift()
			if ts is not None:
				return bool(ts.isTimeshiftEnabled())
		except (AttributeError, RuntimeError):
			# Uninitialized bar or service without this method.
			pass
		return bool(getattr(self, "timeshift_enabled", False))

	def __init__(self):
		self["TimeshiftActions"] = HelpableActionMap(self, "InfobarTimeshiftActions",
			{
				"timeshiftStart": (self.startTimeshift, _("start timeshift")),  # the "yellow key"
				# Plugins can install or remove the stop hook after the bar opens.
				"timeshiftStop": (lambda: self.stopTimeshift(), _("stop timeshift"))
			}, prio=1)
		self["TimeshiftActivateActions"] = ActionMap(["InfobarTimeshiftActivateActions"],
			{
				"timeshiftActivateEnd": self.activateTimeshiftEnd, # something like "rewind key"
				"timeshiftActivateEndAndPause": self.activateTimeshiftEndAndPause  # something like "pause key"
			}, prio=-1) # priority over record

		self.timeshift_enabled = 0
		self.timeshift_state = 0
		self.ts_rewind_timer = eTimer()
		self.ts_rewind_timer.callback.append(self.rewindService)

		self.hdsCeasTampon = eTimer()
		self.hdsCeasTampon.callback.append(self.hdsTamponTerminat)
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__serviceStarted,
				iPlayableService.evSeekableStatusChanged: self.__seekableStatusChanged,
				getattr(iPlayableService, "evHdsTimeshiftEnded", -1000): self.__timeshiftEnded
			})

	def hdsTamponTerminat(self):
		"""LOT2212C: a buffer that grows no more is given up as soon as the channel is live (now, or after what was saved was
		watched): its space comes back, and the next PAUSE starts a new one instead of saving nothing. From a timer: inside the
		event the service would drop the recorder that is sending it."""
		ts = self.getTimeshift()
		if not self.timeshift_enabled or ts is None:
			return
		if ts.isTimeshiftActive():
			self.hdsCeasTampon.start(2000, True)
			return
		ts.stopTimeshift()
		self.timeshift_enabled = 0
		self.__seekableStatusChanged()

	def __timeshiftEnded(self):
		"""LOT2212C: the service does not write the buffer any more (storage almost full, 4 GB on FAT32); what it holds still
		plays. The buffer of a late picture is given up by its own module."""
		try:
			from Components import HdsAnuntStocare, HdsImagineIntarziata
			if not HdsImagineIntarziata.activa(self):
				HdsAnuntStocare.pauzaOprita()
				self.hdsCeasTampon.start(1000, True)
		except Exception as e:
			print("[InfoBarTimeshift] the end of the buffer: %r" % (e,))

	def getTimeshift(self):
		service = self.session.nav.getCurrentService()
		return service and service.timeshift()

	def hdsLocTimeshiftAles(self, ales=False):
		if ales:
			self.startTimeshift()

	def hdsLocTimeshiftRau(self, loc, motiv, HdsStocare):
		"""Pause location is not a real disk: 'Recording location' screen (Screens/HdsLocInregistrari.py), after
		which pause starts again."""
		try:
			from Screens.HdsLocInregistrari import HdsLocInregistrari
		except ImportError:
			HdsLocInregistrari = None
		if HdsLocInregistrari is None:
			self.session.open(MessageBox, HdsStocare.mesajTimeshift(motiv, loc), MessageBox.TYPE_ERROR)
		else:
			self.session.openWithCallback(self.hdsLocTimeshiftAles, HdsLocInregistrari, loc, motiv, "timeshift")

	def hdsFaraTimeshift(self):
		"""Service has no pause or its start failed. Kernel says why only in log
		(lib/service/servicedvb.cpp, timeshift/startTimeshift), so the cause is searched here, in the same order
		(Components/HdsStocare.cauzaFaraTimeshift): no video track, location not a disk, under 1 GB free. True when
		the cause is known and the user received its message (or location screen)."""
		try:
			from Components import HdsStocare
			loc = HdsStocare.locPornireTimeshift(config.usage)
			service = self.session.nav.getCurrentService()
			info = service and service.info()
			if info is None:
				return False          # no service: general message, not the radio one.
			vpid = info.getInfo(iServiceInformation.sVideoPID)
			# same video track as in kernel (m_have_video_pid: 0 < pid < 0x2000).
			cauza, valoare = HdsStocare.cauzaFaraTimeshift(loc, 0 < vpid < 0x2000)
		except (ImportError, AttributeError, KeyError, TypeError):
			return False
		print("[InfoBarTimeshift] fara pauza: %s %s (%s)" % (cauza or "-", valoare, loc))
		if cauza == HdsStocare.TS_FARA_VIDEO:
			self.session.open(MessageBox, HdsStocare.mesajTimeshiftFaraVideo(), MessageBox.TYPE_INFO)
		elif cauza == HdsStocare.TS_LOC:
			self.hdsLocTimeshiftRau(loc, valoare, HdsStocare)
		elif cauza == HdsStocare.TS_SPATIU:
			self.session.open(MessageBox, HdsStocare.mesajTimeshiftSpatiu(loc, valoare), MessageBox.TYPE_ERROR)
		else:
			return False
		return True

	def startTimeshift(self):
		print("enable timeshift")
		if getattr(getattr(self, "hdsIntarziere", None), "stare", "oprit") != "oprit":
			# IAT2112A: the buffer of the late picture becomes the timeshift of the person when it is on their disk; one kept in
			# memory is given up and theirs starts as soon as the live picture is back
			if self.hdsIntarziere.preda():
				self.timeshift_enabled = 1
				self.setSeekState(self.SEEK_STATE_PAUSE)
				self.__seekableStatusChanged()
			else:
				self.hds_ts_timer = eTimer()
				self.hds_ts_timer.callback.append(self.startTimeshift)
				self.hds_ts_timer.start(1200, True)
			return 0
		ts = self.getTimeshift()
		if ts is None:
			# HDSatelit: cause, when it can be found (hdsFaraTimeshift); otherwise general message.
			if self.hdsFaraTimeshift():
				return 0
			# simple phrase, then technical detail (like black screen messages).
			self.session.open(MessageBox, _("Acest canal nu poate fi pus pe pauză.") + "\n\n" +
				_("Detaliu tehnic: %s") % _("serviciul nu are timeshift"), MessageBox.TYPE_ERROR)
			print("no ts interface")
			return 0
		# HDSatelit: default timeshift location, /media/hdd/, is in RAM on Viper 4K V20
		# (tmpfs of 64 KB): only on a real mounted disk, otherwise "Recording location" screen
		# (Screens/HdsLocInregistrari.py); after selection timeshift starts again from here.
		if not self.timeshift_enabled:
			loc = ""
			try:
				from Components import HdsStocare
				loc = config.usage.timeshift_path.value
				bun, motiv = HdsStocare.verificaDisc(loc)
			except (ImportError, AttributeError, KeyError):
				bun = True
			if not bun and motiv in ("lipsa", "ram", "intern"):
				rezerva = HdsStocare.locPornireTimeshift(config.usage)
				if rezerva != loc:
					loc, bun = rezerva, True
			if not bun:
				self.hdsLocTimeshiftRau(loc, motiv, HdsStocare)
				return 0

		if self.timeshift_enabled:
			print("hu, timeshift already enabled?")
		else:
			if not ts.startTimeshift():
				self.timeshift_enabled = 1
				try:
					# 0.8.0: on FAT32 pause stops at 4 GB without any event; announcement and limit clock.
					from Components import HdsAnuntStocare
					HdsAnuntStocare.pauzaPornita(self, loc)
				except Exception:
					pass

				# we remove the "relative time" for now.
				#self.pvrStateDialog["timeshift"].setRelative(time.time())

				# PAUSE.
				#self.setSeekState(self.SEEK_STATE_PAUSE)
				self.activateTimeshiftEnd(False)

				# enable the "TimeshiftEnableActions", which will override
				# the startTimeshift actions
				self.__seekableStatusChanged()
			else:
				print("timeshift failed")
				if self.hdsFaraTimeshift():
					return 0
				try:
					loc = config.usage.timeshift_path.value
				except (AttributeError, KeyError):
					loc = ""
				self.session.open(MessageBox, _("Pauza nu a pornit. Verifică discul sau stick-ul USB ales pentru timeshift.") +
					"\n\n" + _("Detaliu tehnic: %s") % (_("timeshift nu a pornit în %s") % loc), MessageBox.TYPE_ERROR)

	def stopTimeshift(self):
		if not self.timeshift_enabled:
			return 0
		print("disable timeshift")
		ts = self.getTimeshift()
		if ts is None:
			return 0
		self.session.openWithCallback(self.stopTimeshiftConfirmed, MessageBox, _("Stop Timeshift?"), MessageBox.TYPE_YESNO)

	def stopTimeshiftConfirmed(self, confirmed):
		if not confirmed:
			return

		ts = self.getTimeshift()
		if ts is None:
			return

		ts.stopTimeshift()
		self.timeshift_enabled = 0
		self.hdsCurataPauza()

		# disable actions
		self.__seekableStatusChanged()

	# activates timeshift, and seeks to (almost) the end
	def activateTimeshiftEnd(self, back = True):
		ts = self.getTimeshift()
		print("activateTimeshiftEnd")

		if ts is None:
			return

		if ts.isTimeshiftActive():
			print("!! activate timeshift called - but shouldn't this be a normal pause?")
			self.pauseService()
		else:
			print("play, ...")
			ts.activateTimeshift() # activate timeshift will automatically pause
			self.setSeekState(self.SEEK_STATE_PAUSE)

		if back:
			self.ts_rewind_timer.start(200, 1)

	def hdsReiaPc(self):
		"""PCL2412A: on a PC what the pause of a tuner channel has saved cannot be shown yet (it needs the demultiplexer of a board), and going on left
		an empty screen: the channel is opened again, from what is on air. True when done; False on a receiver and for anything else."""
		ts = self.getTimeshift()
		if ts is None or not self.timeshift_enabled or not ts.isTimeshiftActive():
			return False
		from Components.HdsResursePC import pePC
		if not pePC():
			return False
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		self.setSeekState(self.SEEK_STATE_PLAY)
		ts.stopTimeshift()
		self.timeshift_enabled = 0
		self.session.nav.playService(ref, forceRestart = True)
		self.hdsCurataPauza()
		return True

	def hdsCurataPauza(self):
		"""PCL2412A: on a PC, the files of the pauses that are over (Windows does not delete an open file, so each pause left its own)."""
		from Components.HdsResursePC import pePC
		if not pePC():
			return

		def sterge():
			import os
			loc = config.usage.timeshift_path.value or "/media/hdd/"
			try:
				nume = [n for n in os.listdir(loc) if n.startswith("timeshift.")]
			except OSError:
				nume = []
			for n in nume:
				try:
					os.remove(os.path.join(loc, n))
				except OSError:
					pass          # still in use: at the next pause
		self.hdsCeasPauza = eTimer()
		self.hdsCeasPauza.callback.append(sterge)
		self.hdsCeasPauza.start(5000, True)

	def rewindService(self):
		self.setSeekState(self.makeStateBackward(int(config.seek.enter_backward.value)))

	# same as activateTimeshiftEnd, but pauses afterwards.
	def activateTimeshiftEndAndPause(self):
		print("activateTimeshiftEndAndPause")
		#state = self.seekstate
		self.activateTimeshiftEnd(False)

	def __seekableStatusChanged(self):
		enabled = False

#		print "self.isSeekable", self.isSeekable()
#		print "self.timeshift_enabled", self.timeshift_enabled

		# when this service is not seekable, but timeshift
		# is enabled, this means we can activate
		# the timeshift
		if not self.isSeekable() and self.timeshift_enabled:
			enabled = True

#		print "timeshift activate:", enabled
		self["TimeshiftActivateActions"].setEnabled(enabled)

	def __serviceStarted(self):
		self.hdsCeasTampon.stop()
		self.timeshift_enabled = False
		self.__seekableStatusChanged()

from Screens.PiPSetup import PiPSetup

class InfoBarExtensions:
	EXTENSION_SINGLE = 0
	EXTENSION_LIST = 1

	def __init__(self):
		self.list = []

		self["InstantExtensionsActions"] = HelpableActionMap(self, "InfobarExtensions",
			{
				"extensions": (self.showExtensionSelection, _("view extensions...")),
			}, 1) # lower priority
		# 12.11.2026 (requested on LinuxSat): first row of the blue button list opens Conditional Access
		# menu (modules, decryption info, Stream Relay, CI slots), as in OE-Alliance images.
		self.addExtension((lambda: _("Acces condiționat"), self.hdsAccesConditionat, lambda: True))

	def hdsAccesConditionat(self):
		from Components.HdsTasteRapide import cauta_meniu
		nod = cauta_meniu(mdom.getroot(), "cam_menu")
		if nod is None:
			print("[InfoBarExtensions] meniul cam_menu lipseste din menu.xml")
			return
		self.session.infobar = self
		inchis = getattr(self, "mainMenuClosed", None)
		if inchis is not None:
			self.session.openWithCallback(inchis, MainMenu, nod)
		else:
			self.session.open(MainMenu, nod)

	def addExtension(self, extension, key = None, type = EXTENSION_SINGLE):
		self.list.append((type, extension, key))

	def updateExtension(self, extension, key = None):
		self.extensionsList.append(extension)
		if key is not None:
			if key in self.extensionKeys:
				key = None

		if key is None:
			for x in self.availableKeys:
				if x not in self.extensionKeys:
					key = x
					break

		if key is not None:
			self.extensionKeys[key] = len(self.extensionsList) - 1

	def updateExtensions(self):
		self.extensionsList = []
		self.availableKeys = [ "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "red", "green", "yellow", "blue" ]
		self.extensionKeys = {}
		# rows chosen by user (Colored buttons and hotkeys > Blue button list, web /list-blue); without choice the
		# source is self.list untouched, so the factory list is the one from before.
		sursa = self.list
		try:
			from Components.HdsTasteRapide import sursa_listei
			sursa = sursa_listei(self, self.list)
		except ImportError:
			pass
		except Exception as e:
			print("[InfoBarExtensions] lista albastra aleasa: %s: %s" % (type(e).__name__, e))
		for x in sursa:
			if x[0] == self.EXTENSION_SINGLE:
				self.updateExtension(x[1], x[2])
			else:
				for y in x[1]():
					self.updateExtension(y[0], y[1])


	def showExtensionSelection(self):
		self.updateExtensions()
		extensionsList = self.extensionsList[:]
		keys = []
		list = []
		for x in self.availableKeys:
			if x in self.extensionKeys:
				entry = self.extensionKeys[x]
				extension = self.extensionsList[entry]
				if extension[2]():
					list.append((extension[0](), extension))
					keys.append(x)
				extensionsList.remove(extension)
		# Available entries without a shortcut follow the keyed ones.
		for extension in extensionsList:
			if extension[2]():
				list.append((extension[0](), extension))
				keys.append("")

		from Components.config import config
		usage = getattr(config, "usage", None)
		if getattr(getattr(usage, "hds_albastru_extensii", None), "value", False):
			def openPluginBrowser():
				from Screens.PluginBrowser import PluginBrowser
				self.session.open(PluginBrowser)

			# Append after key assignment so existing shortcuts keep their positions.
			label = _("Extensii și aplicații")
			list.append((label, (lambda: label, openPluginBrowser, lambda: True)))
			keys.append("")

		if getattr(getattr(usage, "hds_panou_grafic", None), "value", False) and list:
			from Screens.HdsPanouUnelte import HdsPanouUnelte
			self.session.openWithCallback(self.extensionCallback, HdsPanouUnelte, list)
			return
		if not list:
			# 0.2.6: image functions are in the menu, so without extensions added by user the
			# list is empty: a message instead of a window without any row. Extensions exist, but cannot be opened from here: one that
			# requests the channel list, in the movie player.
			from Components.HdsExtensiiLucru import pluginuriAlbastru
			if pluginuriAlbastru(plugins):
				text = _("Nu sunt pluginuri care se pot deschide acum.")
			else:
				text = _("Nu ai extensii instalate. Le poți adăuga din meniu, la Extensii.")
			self.session.open(MessageBox, text, MessageBox.TYPE_INFO, timeout=8)
			return
		# the list wraps around at both ends with "Circular navigation in list menus" (config.usage.hds_meniu_circular, Nu
		# from the factory) (tamiciav7, LinuxSat 232449 #501189).
		circular = getattr(getattr(usage, "hds_meniu_circular", None), "value", False)
		self.session.openWithCallback(self.extensionCallback, ChoiceBox, title=_("Please choose an extension..."), list = list, keys = keys, skin_name = "ExtensionsList", enableWrapAround = bool(circular))

	def extensionCallback(self, answer=None):
		if answer is not None:
			answer[1][1]()

from Tools.BoundFunction import boundFunction

# depends on InfoBarExtensions

class InfoBarPlugins:
	def __init__(self):
		self.addExtension(extension = self.getPluginList, type = InfoBarExtensions.EXTENSION_LIST)

	def getPluginName(self, name):
		return name

	def getPluginList(self):
		"""Blue key list: image functions (rows added with addExtension) and only plugins that register themselves in the
		extensions list (WHERE_EXTENSIONSMENU, HdsExtensiiLucru.pluginuriAlbastru), as in OE-Alliance images; the
		entire inventory, including plugins that didn't load with their reason, is in Extensions and applications, on
		GREEN. By name, without those requesting the channel list where it doesn't exist (movie player); the reason for a
		failed open is next to the name."""
		from Components.HdsExtensiiLucru import pluginuriAlbastru
		l = []
		cuLista = isinstance(self, InfoBarChannelSelection)
		for p in pluginuriAlbastru(plugins):
			if cuLista or not p.cereListaCanale():
				motiv = p.motivDeschidere()
				nume = "%s · %s" % (p.name, motiv) if motiv else str(p.name)
				l.append(((boundFunction(self.getPluginName, nume), boundFunction(self.runPlugin, p), lambda: True), None, str(p.name)))
		l.sort(key = lambda e: e[2].lower()) # sort by name
		return l

	def runPlugin(self, plugin):
		if isinstance(self, InfoBarChannelSelection):
			hdsPornestePlugin(plugin, self.session, self.servicelist)
		else:
			hdsPornestePlugin(plugin, self.session)

	def hdsMotivPlugin(self, e):
		self.session.open(MessageBox, plugins.textMotiv(e), MessageBox.TYPE_INFO)

from Components.Task import job_manager
class InfoBarJobman:
	def __init__(self):
		self.addExtension(extension = self.getJobList, type = InfoBarExtensions.EXTENSION_LIST)

	def getJobList(self):
		return [((boundFunction(self.getJobName, job), boundFunction(self.showJobView, job), lambda: True), None) for job in job_manager.getPendingJobs()]

	def getJobName(self, job):
		return "%s: %s (%d%%)" % (job.getStatustext(), job.name, int(100*job.progress/float(job.end)))

	def showJobView(self, job):
		from Screens.TaskView import JobView
		job_manager.in_background = False
		self.session.openWithCallback(self.JobViewCB, JobView, job)
	
	def JobViewCB(self, in_background):
		job_manager.in_background = in_background

# depends on InfoBarExtensions
class InfoBarPiP:
	# name requested by plugins: zap in the PiP window
	def togglePipzap(self):
		if self.session.pipshown and hasattr(self.servicelist, "togglePipzap"):
			self.servicelist.togglePipzap()

	def __init__(self):
		try:
			self.session.pipshown
		except:
			self.session.pipshown = False
		if SystemInfo.get("NumVideoDecoders", 1) > 1:
			if (self.allowPiP):
				self.addExtension((self.getShowHideName, self.showPiP, lambda: True), "blue")
				self.addExtension((self.getMoveName, self.movePiP, self.pipShown), "green")
				self.addExtension((self.getSwapName, self.swapPiP, self.pipShown), "yellow")
			else:
				self.addExtension((self.getShowHideName, self.showPiP, self.pipShown), "blue")
				self.addExtension((self.getMoveName, self.movePiP, self.pipShown), "green")

	def pipShown(self):
		return self.session.pipshown

	def pipHandles0Action(self):
		return self.pipShown() and config.usage.pip_zero_button.value != "standard"

	def getShowHideName(self):
		if self.session.pipshown:
			return _("Disable Picture in Picture")
		else:
			return _("Activate Picture in Picture")

	def getSwapName(self):
		return _("Swap Services")

	def getMoveName(self):
		return _("Move Picture in Picture")

	def showPiP(self):
		if self.session.pipshown:
			del self.session.pip
			self.session.pipshown = False
		else:
			self.session.pip = self.session.instantiateDialog(PictureInPicture)
			self.session.pip.show()
			newservice = self.session.nav.getCurrentlyPlayingServiceReference()
			if self.session.pip.playService(newservice):
				self.session.pipshown = True
				self.session.pip.servicePath = self.servicelist.getCurrentServicePath()
			else:
				self.session.pipshown = False
				del self.session.pip
			self.session.nav.playService(newservice)

	def swapPiP(self):
		swapservice = self.session.nav.getCurrentlyPlayingServiceReference()
		if self.session.pip.servicePath:
			servicepath = self.servicelist.getCurrentServicePath()
			pipref=self.session.pip.getCurrentService()
			# HDSatelit 0.7.5: 0 changes images from the factory (pip_zero_button "swap"); without history on the big
			# screen (before first zap) or without service in PiP there is nothing to change, so no crash.
			if not servicepath or pipref is None:
				return
			ref=servicepath[len(servicepath)-1]
			self.session.pip.playService(swapservice)
			self.servicelist.setCurrentServicePath(self.session.pip.servicePath)
			if pipref.toString() != ref.toString(): # is a subservice ?
				self.session.nav.stopService() # stop portal
				self.session.nav.playService(pipref) # start subservice
			self.session.pip.servicePath=servicepath

	def movePiP(self):
		self.session.open(PiPSetup, pip = self.session.pip)

	def pipDoHandle0Action(self):
		use = config.usage.pip_zero_button.value
		if "swap" == use:
			self.swapPiP()
		elif "swapstop" == use:
			self.swapPiP()
			self.showPiP()
		elif "stop" == use:
			self.showPiP()

from RecordTimer import parseEvent, RecordTimerEntry

class InfoBarInstantRecord:
	"""Instant Record - handles the instantRecord action in order to
	start/stop instant records"""
	def __init__(self):
		self["InstantRecordActions"] = HelpableActionMap(self, "InfobarInstantRecord",
			{
				"instantRecord": (self.instantRecord, _("Instant Record...")),
			})
		self.recording = []

	def stopCurrentRecording(self, entry = -1):
		if entry is not None and entry != -1:
			self.session.nav.RecordTimer.removeEntry(self.recording[entry])
			self.recording.remove(self.recording[entry])

	def startInstantRecording(self, limitEvent = False):
		serviceref = self.session.nav.getCurrentlyPlayingServiceReference()

		# try to get event info
		event = None
		try:
			service = self.session.nav.getCurrentService()
			epg = eEPGCache.getInstance()
			event = epg.lookupEventTime(serviceref, -1, 0)
			if event is None:
				info = service.info()
				ev = info.getEvent(0)
				event = ev
		except:
			pass

		begin = int(time())
		end = begin + 3600	# dummy
		name = "instant record"
		description = ""
		eventid = None

		if event is not None:
			curEvent = parseEvent(event)
			name = curEvent[2]
			description = curEvent[3]
			eventid = curEvent[4]
			if limitEvent:
				end = curEvent[1]
		else:
			if limitEvent:
				self.session.open(MessageBox, _("No event info found, recording indefinitely."), MessageBox.TYPE_INFO)

		if isinstance(serviceref, eServiceReference):
			serviceref = ServiceReference(serviceref)

		recording = RecordTimerEntry(serviceref, begin, end, name, description, eventid, dirname = preferredInstantRecordPath())
		recording.dontSave = True
		# HDSatelit: manually started recording is always decrypted on the spot (Components/HdsDecodare.py).
		recording.hdsDecodareMaiTarziu = False

		if event is None or limitEvent == False:
			recording.autoincrease = True
			recording.setAutoincreaseEnd()

		simulTimerList = self.session.nav.RecordTimer.record(recording)

		if simulTimerList is None:	# no conflict
			self.recording.append(recording)
		else:
			if len(simulTimerList) > 1: # with other recording
				name = simulTimerList[1].name
				# day with name in menu language and digits (strftime('%c') gave day and month name in English).
				from Components.config import _dataText
				name_date = ' '.join((name, _dataText('%a %d.%m.%Y %H:%M', localtime(simulTimerList[1].begin))))
				print("[TIMER] conflicts with", name_date)
				recording.autoincrease = True	# start with max available length, then increment
				if recording.setAutoincreaseEnd():
					self.session.nav.RecordTimer.record(recording)
					self.recording.append(recording)
					self.session.open(MessageBox, _("Record time limited due to conflicting timer %s") % name_date, MessageBox.TYPE_INFO)
				else:
					self.session.open(MessageBox, _("Couldn't record due to conflicting timer %s") % name, MessageBox.TYPE_INFO)
			else:
				# HDSatelit 0.3.0: without raw reference in phrase; at DVB-T2 / DAB+ from satellite limit stated in plain
				# language (Components/HdsInregistrariProgramate.mesajNeinregistrabil).
				from Components import HdsInregistrariProgramate as HIP
				self.session.open(MessageBox, HIP.mesajNeinregistrabil(serviceref, _), MessageBox.TYPE_INFO)
			recording.autoincrease = False

	def isInstantRecordRunning(self):
		print("self.recording:", self.recording)
		if self.recording:
			for x in self.recording:
				if x.isRunning():
					return True
		return False

	def recordQuestionCallback(self, answer):
		print("pre:\n", self.recording)

		if answer is None or answer[1] == "no":
			return
		list = []
		recording = self.recording[:]
		for x in recording:
			if not x in self.session.nav.RecordTimer.timer_list:
				self.recording.remove(x)
			elif x.dontSave and x.isRunning():
				list.append((x, False))

		if answer[1] == "changeduration":
			if len(self.recording) == 1:
				self.changeDuration(0)
			else:
				self.session.openWithCallback(self.changeDuration, TimerSelection, list)
		elif answer[1] == "changeendtime":
			if len(self.recording) == 1:
				self.setEndtime(0)
			else:
				self.session.openWithCallback(self.setEndtime, TimerSelection, list)
		elif answer[1] == "stop":
			if len(self.recording) == 1:
				self.stopCurrentRecording(0)
			else:
				self.session.openWithCallback(self.stopCurrentRecording, TimerSelection, list)
		elif answer[1] in ( "indefinitely" , "manualduration", "manualendtime", "event"):
			self.startInstantRecording(limitEvent = answer[1] in ("event", "manualendtime") or False)
			if answer[1] == "manualduration":
				self.changeDuration(len(self.recording)-1)
			elif answer[1] == "manualendtime":
				self.setEndtime(len(self.recording)-1)
		print("after:\n", self.recording)

	def setEndtime(self, entry):
		if entry is not None and entry >= 0:
			self.selectedEntry = entry
			self.endtime=ConfigClock(default = self.recording[self.selectedEntry].end)
			dlg = self.session.openWithCallback(self.TimeDateInputClosed, TimeDateInput, self.endtime)
			dlg.setTitle(_("Please change recording endtime"))

	def TimeDateInputClosed(self, ret):
		if len(ret) > 1:
			if ret[0]:
				localendtime = localtime(ret[1])
				print("stopping recording at", strftime("%c", localendtime))
				if self.recording[self.selectedEntry].end != ret[1]:
					self.recording[self.selectedEntry].autoincrease = False
				self.recording[self.selectedEntry].end = ret[1]
				self.session.nav.RecordTimer.timeChanged(self.recording[self.selectedEntry])

	def changeDuration(self, entry):
		if entry is not None and entry >= 0:
			self.selectedEntry = entry
			self.session.openWithCallback(self.inputCallback, InputBox, title=_("How many minutes do you want to record?"), text="5", maxSize=False, type=Input.NUMBER)

	def inputCallback(self, value):
		if value is not None:
			print("stopping recording after", int(value), "minutes.")
			entry = self.recording[self.selectedEntry]
			if int(value) != 0:
				entry.autoincrease = False
			entry.end = int(time()) + 60 * int(value)
			self.session.nav.RecordTimer.timeChanged(entry)

	def hdsLocAles(self, ales=False):
		if ales:
			self.instantRecord()

	def instantRecord(self):
		# HDSatelit 0.3.0: a DVB-T2 program / DAB+ station from satellite (local relay) cannot be recorded yet: limit
		# stated on the spot, before disk choice and "Start recording?" question; with a recording started, choices
		# remain (stopping it), and "add recording" reaches the same message (startInstantRecording).
		if not self.isInstantRecordRunning():
			from Components import HdsInregistrariProgramate as HIP
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			if HIP.felNeinregistrabil(ref):
				self.session.open(MessageBox, HIP.mesajNeinregistrabil(ref, _), MessageBox.TYPE_INFO)
				return
		dir = preferredInstantRecordPath()
		if not dir or not fileExists(dir, 'w'):
			dir = defaultMoviePath()
		# HDSatelit: only on a real mounted disk (Components/HdsStocare.verificaDisc: folder exists, not in RAM, not
		# internal memory); otherwise "Recording location" screen (Screens/HdsLocInregistrari.py), with connected
		# disks and "Use <disk> for recordings"; after selection recording starts again from here. verificaDisc
		# gives "missing" when folder doesn't exist, so it also covers the old check with stat().
		try:
			from Components import HdsStocare
			bun, motiv = HdsStocare.verificaDisc(dir)
		except ImportError:
			bun, motiv = True, ""
		if not bun:
			try:
				from Screens.HdsLocInregistrari import HdsLocInregistrari
			except ImportError:
				# screen not installed: clear message, without disk choice.
				self.session.open(MessageBox, HdsStocare.mesajInregistrare(motiv, dir), MessageBox.TYPE_ERROR)
				return
			self.session.openWithCallback(self.hdsLocAles, HdsLocInregistrari, dir, motiv, "inregistrare")
			return

		if self.isInstantRecordRunning():
			dlg = self.session.openWithCallback(self.recordQuestionCallback, ChoiceBox, \
				title=_("A recording is currently running.\nWhat do you want to do?"), \
				list=((_("stop recording"), "stop"), \
				(_("add recording (stop after current event)"), "event"), \
				(_("add recording (indefinitely)"), "indefinitely"), \
				(_("add recording (enter recording duration)"), "manualduration"), \
				(_("add recording (enter recording endtime)"), "manualendtime"), \
				(_("change recording (duration)"), "changeduration"), \
				(_("change recording (endtime)"), "changeendtime"), \
				(_("do nothing"), "no")))
			dlg.setTitle(_("Record"))
		else:
			dlg = self.session.openWithCallback(self.recordQuestionCallback, ChoiceBox, \
				title=_("Start recording?"), \
				list=((_("add recording (stop after current event)"), "event"), \
				(_("add recording (indefinitely)"), "indefinitely"), \
				(_("add recording (enter recording duration)"), "manualduration"), \
				(_("add recording (enter recording endtime)"), "manualendtime"), \
				(_("don't record"), "no")))
			dlg.setTitle(_("Record"))

from Tools.ISO639 import LanguageCodes

class InfoBarAudioSelection:
	# HDSatelit: short AUDIO key opens sound screen, held ~1 s toggles AC3
	# downmix and shows a message, like in newer enigma2 (data/keymap.xml,
	# flags "b" and "l"). Our kernel from 2011 also sends the release after long
	# press (newer enigma2 changes it to flagStop), so like the POWER key (mytest.py, PowerKey): press clears the sign,
	# long press sets it, release opens screen only without sign.
	def __init__(self):
		self["AudioSelectionAction"] = HelpableActionMap(self, "InfobarAudioSelectionActions",
			{
				"audioSelection": (self.audioSelection, _("Audio Options...")),
				"audioSelectionPressed": self.audioSelectionPressed,
				"audioSelectionReleased": (self.audioSelectionReleased, _("Audio Options...")),
				"audioSelectionLong": (self.audioDownmixToggle, _("Toggle AC3 downmix")),
			})
		self.audioLongPressed = False

	def audioSelection(self):
		from Screens.AudioSelection import AudioSelection
		self.session.openWithCallback(self.audioSelected, AudioSelection, infobar=self)

	def audioSelected(self, ret=None):
		print("[infobar::audioSelected]", ret)

	def audioSelectionPressed(self):
		self.audioLongPressed = False

	def audioSelectionReleased(self):
		if self.audioLongPressed:
			self.audioLongPressed = False
		else:
			self.audioSelection()

	def audioDownmixToggle(self):
		self.audioLongPressed = True
		from Components.AVSwitch import toggleAC3Downmix
		downmix = toggleAC3Downmix()
		if downmix is None:
			return self.audioSelection()
		print("[InfoBarAudioSelection] AC3 downmix is now %s" % (downmix and "on" or "off"))
		if downmix:
			text = _("AC3 downmix on: AC3 sound goes out as stereo.")
		else:
			text = _("AC3 downmix off: AC3 sound goes unchanged to the TV.")
		Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=5, id="AC3DownmixToggle")

# Subtitle list and SUBT key gesture are common to the bar and players.
class InfoBarSubtitleSelection:
	def __init__(self, prio=0):
		self.hdsSubtitleLung = False
		self.hdsSubtitleApasata = False
		self["SubtitleSelectionAction"] = HelpableActionMap(self, "InfobarSubtitleSelectionActions",
			{
				"subtitlesPressed": self.hdsSubtitleApasat,
				"subtitlesLong": (self.hdsSubtitleTinut, _("Lista subtitrărilor")),
				"subtitles": (self.hdsSubtitleEliberat, _("Pornește sau oprește ultima subtitrare")),
				"subtitleSelection": (self.subtitleSelection, _("Subtitle Options...")),
			}, prio=prio)

	def subtitleSelection(self):
		from Screens.AudioSelection import SubtitleSelection
		self.session.openWithCallback(self.subtitleSelected, SubtitleSelection, infobar=self)

	def subtitleSelected(self, ret=None):
		print("[infobar::subtitleSelected]", ret)

class InfoBarSubserviceSelection:
	def __init__(self):
		self["SubserviceSelectionAction"] = HelpableActionMap(self, "InfobarSubserviceSelectionActions",
			{
				# GREEN opens subchannels or action chosen in key editor.
				"subserviceSelection": (self.subserviceSelection, _("Subcanalele sau acțiunea aleasă pentru VERDE")),
			})

		self["SubserviceQuickzapAction"] = HelpableActionMap(self, "InfobarSubserviceQuickzapActions",
			{
				"nextSubservice": (self.nextSubservice, _("Switch to next subservice")),
				"prevSubservice": (self.prevSubservice, _("Switch to previous subservice"))
			}, -1)
		self["SubserviceQuickzapAction"].setEnabled(False)

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evUpdatedEventInfo: self.checkSubservicesAvail
			})

		self.bsel = None

	def checkSubservicesAvail(self):
		# Events of the same service can come in a burst from zap resolution.
		# Native reading remains on UI, once after the burst, for that service.
		if getattr(self, '_subserviceOprit', False) or getattr(self, '_subserviceAsteapta', False):
			return
		if not hasattr(self, '_subserviceTimer'):
			self._subserviceTimer = eTimer()
			self._subserviceTimer.callback.append(self._verificaSubservices)
			inchideri = getattr(self, 'onClose', None)
			if isinstance(inchideri, list):
				inchideri.append(self._opresteSubservices)
		self._subserviceAsteapta = True
		self._subserviceTimer.start(50, True)

	def _opresteSubservices(self):
		self._subserviceOprit = True
		self._subserviceTimer.stop()

	def _verificaSubservices(self):
		self._subserviceAsteapta = False
		if getattr(self, '_subserviceOprit', False):
			return
		service = self.session.nav.getCurrentService()
		subservices = service and service.subServices()
		if not subservices or subservices.getNumberOfSubservices() == 0:
			self["SubserviceQuickzapAction"].setEnabled(False)

	def nextSubservice(self):
		self.changeSubservice(+1)

	def prevSubservice(self):
		self.changeSubservice(-1)

	def changeSubservice(self, direction):
		service = self.session.nav.getCurrentService()
		subservices = service and service.subServices()
		n = subservices and subservices.getNumberOfSubservices()
		if n and n > 0:
			selection = -1
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			idx = 0
			while idx < n:
				if subservices.getSubservice(idx).toString() == ref.toString():
					selection = idx
					break
				idx += 1
			if selection != -1:
				selection += direction
				if selection >= n:
					selection=0
				elif selection < 0:
					selection=n-1
				newservice = subservices.getSubservice(selection)
				if newservice.valid():
					del subservices
					del service
					self.session.nav.playService(newservice, False)

	def subserviceSelection(self):
		service = self.session.nav.getCurrentService()
		subservices = service and service.subServices()
		self.bouquets = self.servicelist.getBouquetList()
		n = subservices and subservices.getNumberOfSubservices()
		selection = 0
		if n and n > 0:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			tlist = []
			idx = 0
			while idx < n:
				i = subservices.getSubservice(idx)
				if i.toString() == ref.toString():
					selection = idx
				tlist.append((i.getName(), i))
				idx += 1

			if self.bouquets and len(self.bouquets):
				keys = ["red", "blue", "",  "0", "1", "2", "3", "4", "5", "6", "7", "8", "9" ] + [""] * n
				if config.usage.multibouquet.value:
					tlist = [(_("Quickzap"), "quickzap", service.subServices()), (_("Add to bouquet"), "CALLFUNC", self.addSubserviceToBouquetCallback), ("--", "")] + tlist
				else:
					tlist = [(_("Quickzap"), "quickzap", service.subServices()), (_("Add to favourites"), "CALLFUNC", self.addSubserviceToBouquetCallback), ("--", "")] + tlist
				selection += 3
			else:
				tlist = [(_("Quickzap"), "quickzap", service.subServices()), ("--", "")] + tlist
				keys = ["red", "",  "0", "1", "2", "3", "4", "5", "6", "7", "8", "9" ] + [""] * n
				selection += 2

			self.session.openWithCallback(self.subserviceSelected, ChoiceBox, title=_("Please select a subservice..."), list = tlist, selection = selection, keys = keys, skin_name = "SubserviceSelection")

	def subserviceSelected(self, service):
		del self.bouquets
		if not service is None:
			if isinstance(service[1], str):
				if service[1] == "quickzap":
					from Screens.SubservicesQuickzap import SubservicesQuickzap
					self.session.open(SubservicesQuickzap, service[2])
			else:
				self["SubserviceQuickzapAction"].setEnabled(True)
				self.session.nav.playService(service[1], False)

	def addSubserviceToBouquetCallback(self, service):
		if len(service) > 1 and isinstance(service[1], eServiceReference):
			self.selectedSubservice = service
			if self.bouquets is None:
				cnt = 0
			else:
				cnt = len(self.bouquets)
			if cnt > 1: # show bouquet list
				self.bsel = self.session.openWithCallback(self.bouquetSelClosed, BouquetSelector, self.bouquets, self.addSubserviceToBouquet)
			elif cnt == 1: # add to only one existing bouquet
				self.addSubserviceToBouquet(self.bouquets[0][1])
				self.session.open(MessageBox, _("Service has been added to the favourites."), MessageBox.TYPE_INFO)

	def bouquetSelClosed(self, confirmed):
		self.bsel = None
		del self.selectedSubservice
		if confirmed:
			self.session.open(MessageBox, _("Service has been added to the selected bouquet."), MessageBox.TYPE_INFO)

	def addSubserviceToBouquet(self, dest):
		self.servicelist.addServiceToBouquet(dest, self.selectedSubservice[1])
		if self.bsel:
			self.bsel.close(True)
		else:
			del self.selectedSubservice

class InfoBarAdditionalInfo:
	def __init__(self):

		self["RecordingPossible"] = Boolean(fixed=harddiskmanager.HDDCount() > 0 and config.misc.rcused.value == 1)
		self["TimeshiftPossible"] = self["RecordingPossible"]
		harddiskmanager.on_partition_list_change.append(self._hdsDiskActionsChanged)
		self.onClose.append(self._hdsDiskActionsClosed)
		self["ShowTimeshiftOnYellow"] = Boolean(fixed=(not config.misc.rcused.value == 0))
		self["ShowAudioOnYellow"] = Boolean(fixed=config.misc.rcused.value == 0)
		self["ShowRecordOnRed"] = Boolean(fixed=config.misc.rcused.value == 1)
		self["ExtensionsAvailable"] = Boolean(fixed=1)

	def _hdsDiskActionsChanged(self, *args):
		self["RecordingPossible"].boolean = harddiskmanager.HDDCount() > 0 and config.misc.rcused.value == 1

	def _hdsDiskActionsClosed(self):
		if self._hdsDiskActionsChanged in harddiskmanager.on_partition_list_change:
			harddiskmanager.on_partition_list_change.remove(self._hdsDiskActionsChanged)

class InfoBarNotifications:
	def __init__(self):
		self.onExecBegin.append(self.checkNotifications)
		Notifications.notificationAdded.append(self.checkNotificationsIfExecing)
		self.onClose.append(self.__removeNotification)

	def __removeNotification(self):
		Notifications.notificationAdded.remove(self.checkNotificationsIfExecing)

	def checkNotificationsIfExecing(self):
		if self.execing:
			self.checkNotifications()

	def checkNotifications(self):
		notifications = Notifications.notifications
		if not notifications or getattr(self, "_notificationOpening", False):
			return
		# PRIM2212: from the decision of a restart until it is done, "What's new" and the like stay in the queue. The module is loaded
		# at startup (mytest.py).
		import sys
		hotarata = sys.modules.get("Components.HdsRepornireHotarata")
		n = notifications[0] if hotarata is None else hotarata.urmatoarea(notifications)
		if n is None:
			return
		self._notificationOpening = True
		try:
			# Keep the entry pending until the session has actually opened its dialog.
			pornire = getattr(self, "hdsPornesteInainteaNotificarii", None)
			if pornire is not None:
				try:
					pornire()
				except Exception as e:
					print("[InfoBar] pornirea inaintea notificarii: %r" % (e,))
			cb = n[0]
			if "onSessionOpenCallback" in n[3]:
				n[3]["onSessionOpenCallback"]()
				del n[3]["onSessionOpenCallback"]
			try:
				if cb is not None:
					dlg = self.session.openWithCallback(cb, n[1], *n[2], **n[3])
				else:
					dlg = self.session.open(n[1], *n[2], **n[3])
			except RuntimeError as e:
				if getattr(self, "_notificationFailure", None) is not n:
					self._notificationFailure = n
					print("[InfoBar] notification still pending: %s" % e.__class__.__name__)
				return
			if dlg is None:
				# The screen fell (Session.open has logged it) or a plugin's request waits elsewhere. Kept in the queue, it was
				# built again at every return to the bar, until the third error in 30 s restarted the interface.
				notifications[:] = [x for x in notifications if x is not n]
				self._notificationOpening = False
				self.checkNotificationsIfExecing()      # the next one does not wait for another screen to close
				return
			self._notificationFailure = None
			notifications[:] = [x for x in notifications if x is not n]
			d = (n[4], dlg)
			Notifications.current_notifications.append(d)
			dlg.onClose.append(boundFunction(self.__notificationClosed, d))
		finally:
			self._notificationOpening = False

	def __notificationClosed(self, d):
		Notifications.current_notifications.remove(d)

class InfoBarServiceNotifications:
	def __init__(self):
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evEnd: self.serviceHasEnded
			})

	def serviceHasEnded(self):
		print("service end!")

		try:
			self.setSeekState(self.SEEK_STATE_PLAY)
		except:
			pass

class InfoBarCueSheetSupport:
	CUT_TYPE_IN = 0
	CUT_TYPE_OUT = 1
	CUT_TYPE_MARK = 2
	CUT_TYPE_LAST = 3

	ENABLE_RESUME_SUPPORT = False

	def __init__(self, actionmap = "InfobarCueSheetActions"):
		self["CueSheetActions"] = HelpableActionMap(self, actionmap,
			{
				"jumpPreviousMark": (self.jumpPreviousMark, _("jump to previous marked position")),
				"jumpNextMark": (self.jumpNextMark, _("jump to next marked position")),
				"toggleMark": (self.toggleMark, _("toggle a cut mark at the current position"))
			}, prio=1)

		self.cut_list = [ ]
		self.is_closing = False
		self.__asteaptaReluarea = False
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__serviceStarted,
				iPlayableService.evCuesheetChanged: self.__cuesheetChanged,
			})
		self.onClose.append(self.__scoateIntrebarea)

	def __scoateIntrebarea(self):
		"""LOT2212M (RAF1312S): the resume question of a closed player is no longer asked. It waited in the queue, the channel
		bar showed it over the channel and OK called the closed player, which stopped enigma2."""
		Notifications.notifications[:] = [x for x in Notifications.notifications if x[0] != self.playLastCB]

	def __serviceStarted(self):
		if self.is_closing:
			return
		print("new service started! trying to download cuts!")
		self.downloadCuesheet()
		self.__asteaptaReluarea = False

		if self.ENABLE_RESUME_SUPPORT and not self.__intreabaReluarea():
			# a movie from file reads its signs on its thread (lib/service/servicemp3.cpp): they come after start, with
			# the first evCuesheetChanged, and the question is asked then, only once (service reference not yet known
			# at evStart: Navigation sets it after start). Monotonous clock: a time correction (NTP, transponder
			# time) between start and sign reading doesn't lose the question.
			from time import monotonic
			self.__asteaptaReluarea = monotonic()

	def __cuesheetChanged(self):
		if not self.__asteaptaReluarea or self.is_closing:
			return
		from time import monotonic
		asteptat = monotonic() - self.__asteaptaReluarea
		self.__asteaptaReluarea = False
		self.downloadCuesheet()
		if 0 <= asteptat < 30:
			self.__intreabaReluarea()

	def __textLoc(self, last):
		"""Location remembered as on web page and bar: "30:36" for a movie under an hour, "0:30:36" for a longer one."""
		lungime = None
		seek = self.__getSeekable()
		if seek is not None:
			r = seek.getLength()
			if r and not r[0] and r[1] > 0:
				lungime = r[1]
		try:
			from Components.HdsFilmRedare import textTimp
		except ImportError:
			l = last // 90000
			return "%d:%02d:%02d" % (l // 3600, l % 3600 // 60, l % 60)
		return textTimp(last, lungime)

	def __intreabaReluarea(self):
		"""Resume question (or direct resume) after last position in list; True if list has one. A movie
		started from web page ("Resume" or "From beginning") brings the answer in hdsPornireFilm =
		(answer, movie path), without question on TV; answer is used only for that movie."""
		last = None
		for (pts, what) in self.cut_list:
			if what == self.CUT_TYPE_LAST:
				last = pts
		if last is None:
			return False

		self.resume_point = last
		mod = config.usage.on_movie_start.value
		ales = getattr(self, "hdsPornireFilm", None)
		if ales:
			self.hdsPornireFilm = None
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			if ref is not None and ref.getPath() == ales[1]:
				mod = ales[0]
		if mod == "ask":
			# same words as in movie list and on web page ("You left off at 1:01:03.")
			Notifications.AddNotificationWithCallback(self.playLastCB, MessageBox, _("Reiei de unde ai rămas?") + "\n" + (_("Ai rămas la %s.") % self.__textLoc(last)), timeout=10)
		elif mod == "resume":
# TRANSLATORS: The string "Resuming playback" flashes for a moment
# TRANSLATORS: at the start of a movie, when the user has selected
# TRANSLATORS: "Resume from last position" as start behavior.
# TRANSLATORS: The purpose is to notify the user that the movie starts
# TRANSLATORS: in the middle somewhere and not from the beginning.
# TRANSLATORS: (Some translators seem to have interpreted it as a
# TRANSLATORS: question or a choice, but it is a statement.)
			Notifications.AddNotificationWithCallback(self.playLastCB, MessageBox, _("Resuming playback"), timeout=2, type=MessageBox.TYPE_INFO)
		return True

	def playLastCB(self, answer):
		punct = getattr(self, "resume_point", None)
		if answer == True and punct is not None:
			self.doSeek(punct)
		self.hideAfterResume()

	def hideAfterResume(self):
		if isinstance(self, InfoBarShowHide):
			self.hide()

	def __getSeekable(self):
		service = self.session.nav.getCurrentService()
		if service is None:
			return None
		return service.seek()

	def cueGetCurrentPosition(self):
		seek = self.__getSeekable()
		if seek is None:
			return None
		r = seek.getPlayPosition()
		if r[0]:
			return None
		return int(r[1])

	def cueGetEndCutPosition(self):
		ret = False
		isin = True
		for cp in self.cut_list:
			if cp[1] == self.CUT_TYPE_OUT:
				if isin:
					isin = False
					ret = cp[0]
			elif cp[1] == self.CUT_TYPE_IN:
				isin = True
		return ret
		
	def jumpPreviousNextMark(self, cmp, start=False):
		current_pos = self.cueGetCurrentPosition()
		if current_pos is None:
 			return False
		mark = self.getNearestCutPoint(current_pos, cmp=cmp, start=start)
		if mark is not None:
			pts = mark[0]
		else:
			return False

		self.doSeek(pts)
		return True

	def jumpPreviousMark(self):
		# we add 5 seconds, so if the play position is <5s after
		# the mark, the mark before will be used
		self.jumpPreviousNextMark(lambda x: -x-5*90000, start=True)

	def jumpNextMark(self):
		if not self.jumpPreviousNextMark(lambda x: x-90000):
			self.doSeek(-1)

	def getNearestCutPoint(self, pts, cmp=abs, start=False):
		# can be optimized
		beforecut = True
		nearest = None
		bestdiff = -1
		instate = True
		if start:
			bestdiff = cmp(0 - pts)
			if bestdiff >= 0:
				nearest = [0, False]
		for cp in self.cut_list:
			if beforecut and cp[1] in (self.CUT_TYPE_IN, self.CUT_TYPE_OUT):
				beforecut = False
				if cp[1] == self.CUT_TYPE_IN:  # Start is here, disregard previous marks
					diff = cmp(cp[0] - pts)
					if start and diff >= 0:
						nearest = cp
						bestdiff = diff
					else:
						nearest = None
						bestdiff = -1
			if cp[1] == self.CUT_TYPE_IN:
				instate = True
			elif cp[1] == self.CUT_TYPE_OUT:
				instate = False
			elif cp[1] in (self.CUT_TYPE_MARK, self.CUT_TYPE_LAST):
				diff = cmp(cp[0] - pts)
				if instate and diff >= 0 and (nearest is None or bestdiff > diff):
					nearest = cp
					bestdiff = diff
		return nearest

	def toggleMark(self, onlyremove=False, onlyadd=False, tolerance=5*90000, onlyreturn=False):
		current_pos = self.cueGetCurrentPosition()
		if current_pos is None:
			print("not seekable")
			return

		nearest_cutpoint = self.getNearestCutPoint(current_pos)

		if nearest_cutpoint is not None and abs(nearest_cutpoint[0] - current_pos) < tolerance:
			if onlyreturn:
				return nearest_cutpoint
			if not onlyadd:
				self.removeMark(nearest_cutpoint)
		elif not onlyremove and not onlyreturn:
			self.addMark((current_pos, self.CUT_TYPE_MARK))

		if onlyreturn:
			return None

	def addMark(self, point):
		insort(self.cut_list, point)
		self.uploadCuesheet()
		self.showAfterCuesheetOperation()

	def removeMark(self, point):
		self.cut_list.remove(point)
		self.uploadCuesheet()
		self.showAfterCuesheetOperation()

	def showAfterCuesheetOperation(self):
		if isinstance(self, InfoBarShowHide):
			self.doShow()

	def __getCuesheet(self):
		service = self.session.nav.getCurrentService()
		if service is None:
			return None
		return service.cueSheet()

	def uploadCuesheet(self):
		cue = self.__getCuesheet()

		if cue is None:
			print("upload failed, no cuesheet interface")
			return
		cue.setCutList(self.cut_list)

	def downloadCuesheet(self):
		cue = self.__getCuesheet()

		if cue is None:
			print("download failed, no cuesheet interface")
			self.cut_list = [ ]
		else:
			self.cut_list = cue.getCutList()

def _hdsLeagaIptvPe(infobar):
	"""Loading window and internet channel signs (Components/HdsIptvRedare.py): player events, on channel bar."""
	try:
		from Components import HdsIptvRedare
		leg = HdsIptvRedare.Legatura(infobar)
	except Exception as e:
		print("[InfoBarGenerics] IPTV:", e)
		return None
	# 0.7.5: internet channel that was playing and stopped starts itself again (Components/HdsIptvReconectare.py,
	# Yes/No config.usage.hds_iptv_reconectare); a second tracker, so loading window remains untouched.
	try:
		from Components import HdsIptvReconectare
		rec = HdsIptvReconectare.Legatura(infobar)
		urm_rec = ServiceEventTracker(screen=infobar, eventmap=
			{
				iPlayableService.evStart: rec.laStart,
				iPlayableService.evVideoSizeChanged: rec.laPornit,
				iPlayableService.evUser + 17: rec.laPornit,
				# ServiceApp (exteplayer3, gstplayer) doesn't give evUser+17: evUpdatedInfo = started, only when it actually plays (IRC).
				iPlayableService.evUpdatedInfo: rec.laInfo,
				# IPT8: code says if a crash before first image is retried (transient: EOF yes, codec refused no).
				iPlayableService.evEOF: rec.laEsec,
				iPlayableService.evUser + 10: lambda: rec.laEsec(10),
				iPlayableService.evUser + 11: lambda: rec.laEsec(11),
				iPlayableService.evUser + 12: lambda: rec.laEsec(12),
				iPlayableService.evUser + 16: lambda: rec.laEsec(16),
			})
	except Exception as e:
		print("[InfoBarGenerics] IPTV, reconectarea:", e)
		rec = urm_rec = None
	return leg, rec, urm_rec, ServiceEventTracker(screen=infobar, eventmap=
		{
			iPlayableService.evStart: leg.laStart,
			iPlayableService.evEnd: leg.laEnd,
			iPlayableService.evVideoSizeChanged: leg.laPornit,
			iPlayableService.evUser + 17: leg.laPornit,
			iPlayableService.evBuffering: leg.laTampon,
			iPlayableService.evEOF: leg.laEsec,
			iPlayableService.evUser + 10: leg.laEsec,
			iPlayableService.evUser + 11: leg.laEsec,
			iPlayableService.evUser + 12: leg.laEsec,
			iPlayableService.evUser + 16: leg.laEsec,
		})


class InfoBarFilmRefuz:
	"""A movie from file (or stream played by servicemp3, type 4097) that the receiver cannot play. servicemp3 gives
	reason in sUser+15 and announces with evUser+10, +11, +12 or +16; texts are in Components/HdsFilmRedare.py.
	Image without path to board, format without component, file that doesn't read or start: in movie player
	(leavePlayerConfirmed) window with message, which stays until OK or EXIT, then movie list, with cursor
	on movie after the refused one; in main bar (internet channel from channel list) message that leaves by
	itself after MESAJ_CANAL_S, with phrases about channel, and channel remains selected. Sound only without path:
	short message, movie continues. Only once per movie (per channel)."""

	MESAJ_CANAL_S = 8
	# DRL0412A: DRM message of a channel also says why (license PlayReady, Components/HdsFilmRedare.TXT_DRM_LICENTA), so it stays
	# long enough to be read: MESAJ_SEMNE_PE_S signs per second, between MESAJ_CANAL_S and MESAJ_LUNG_MAX_S (any key closes it).
	MESAJ_SEMNE_PE_S = 15
	MESAJ_LUNG_MAX_S = 30

	def __init__(self):
		self.__filmSpus = False
		self.__filmUrmarire = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: self.__filmPornit,
				iPlayableService.evUser + 10: self.__filmFaraDrum,
				iPlayableService.evUser + 11: self.__filmFaraDrum,
				iPlayableService.evUser + 12: self.__filmFaraDrum,
				iPlayableService.evUser + 16: self.__filmFaraDrum,
			})

	def __filmPornit(self):
		self.__filmSpus = False
		Notifications.RemovePopup(id = "HdsFilm")

	def __filmFaraDrum(self):
		# True: a refusal stated (once per movie); "sound": only short message that movie plays without sound, after which
		# a refusal coming later (file corrupted on seek) is still stated, and movie stops.
		if self.__filmSpus is True:
			return
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type not in (4097, 5001, 5002):
			return
		service = self.session.nav.getCurrentService()
		info = service and service.info()
		# main bar: internet channel from channel list, without movie list behind.
		peCanal = getattr(self, "leavePlayerConfirmed", None) is None
		if peCanal:
			try:
				from Components import HdsDvbIRezerva
				if HdsDvbIRezerva.arataRefuzAcces(ref, info):
					self.__filmSpus = True
					return
			except Exception as eroare:
				print("[InfoBarFilmRefuz] mesajul DVB-I: %s" % type(eroare).__name__)
		try:
			from Components import HdsFilmRedare
		except ImportError as eroare:
			# without text module (image built without it) simple message remains, without Traceback.
			print("[InfoBarFilmRefuz] fara Components.HdsFilmRedare: %s" % eroare)
			self.__filmSpus = True
			if peCanal:
				Notifications.AddPopup(text = _("Canalul nu se poate reda pe acest receptor."), type = MessageBox.TYPE_ERROR, timeout = self.MESAJ_CANAL_S, id = "HdsFilm")
				return
			Notifications.AddNotificationWithCallback(self.__dupaRefuz, MessageBox, _("Filmul nu se poate reda pe acest receptor."), MessageBox.TYPE_ERROR)
			return
		verdict = HdsFilmRedare.verdictDinInfo(info, ref.getPath(), canal = peCanal)
		if verdict is None or (self.__filmSpus and not verdict.refuza):
			return
		if peCanal and verdict.refuza and self.__pornireaContinua(verdict.fel):
			# IPT8: channel hasn't given image yet and Components/HdsIptvReconectare starts it again by itself (provider still
			# starting it, souphttpsrc gave up at 15 s): message waits; after PORNIRE_S, at final crash, it is stated as before.
			print("[InfoBarFilmRefuz] %s inainte de prima imagine: canalul porneste din nou, mesajul asteapta" % verdict.fel)
			return
		if HdsFilmRedare.esteDecodor(verdict) and self.__decodorFaraMesaj(HdsFilmRedare, ref, peCanal, verdict):
			return
		try:
			from Components import HdsSoftwareVideo
			self.__filmSpus = True
			if HdsSoftwareVideo.propose(self.session, ref, info, verdict):
				return
			self.__filmSpus = False
		except Exception as error:
			self.__filmSpus = False
			print("[InfoBarFilmRefuz] software video: %s" % type(error).__name__)
		self.__filmSpus = True if verdict.refuza else "sunet"
		if peCanal and verdict.fel in ("fisier", "eroare") and verdict.tehnic == "stream-error dns":
			verdict.titlu = _("Numele serverului canalului nu se găsește (DNS).")
			verdict.detaliu = ""
		print("[InfoBarFilmRefuz] %s, se opreste: %s (%s)" % (verdict.fel, verdict.refuza, verdict.tehnic))
		if peCanal:
			# on a channel we don't wait for OK: message leaves by itself (also on next channel, __filmPornit); the one with DRM, longer
			# (also says why, DRL0412A), stays long enough to be read (__secundeMesaj).
			Notifications.RemovePopup(id = "HdsFilm")
			Notifications.AddPopup(text = verdict.text(), type = MessageBox.TYPE_ERROR if verdict.refuza else MessageBox.TYPE_INFO, timeout = self.__secundeMesaj(verdict), id = "HdsFilm")
			return
		if verdict.refuza:
			Notifications.RemovePopup(id = "HdsFilm")
			Notifications.AddNotificationWithCallback(self.__dupaRefuz, MessageBox, verdict.text(), MessageBox.TYPE_ERROR)
		else:
			Notifications.AddPopup(text = verdict.text(), type = MessageBox.TYPE_INFO, timeout = 8, id = "HdsFilm")

	def __secundeMesaj(self, verdict):
		"""How long channel message stays on screen: MESAJ_CANAL_S, and the one with DRM (longer) by text length."""
		if getattr(verdict, "fel", "") != "drm":
			return self.MESAJ_CANAL_S
		return max(self.MESAJ_CANAL_S, min(self.MESAJ_LUNG_MAX_S, -(-len(verdict.text()) // self.MESAJ_SEMNE_PE_S)))

	def __pornireaContinua(self, fel):
		try:
			from Components import HdsIptvReconectare
		except ImportError:
			return False
		return HdsIptvReconectare.pornireaContinua(16, fel)

	def __decodorFaraMesaj(self, HdsFilmRedare, ref, peCanal, verdict):
		"""Type "decoder" (decoder memory missing): no internal defect on screen. Receiver rebuilds
		memory by itself (Components/HdsMemorieDriver.refacereFilm: reboot, with its pauses, and movie started after
		it), with a short phrase on screen; with mapping back in place movie starts again. -> True when it handled
		everything; False when usual verdict remains (only "Movie cannot start now.")."""
		try:
			from Components import HdsMemorieDriver
		except ImportError as eroare:
			print("[InfoBarFilmRefuz] fara Components.HdsMemorieDriver: %s" % eroare)
			return False
		if HdsMemorieDriver.reluareInCurs():
			# after reboot for movie: movie starts again by itself, when daemon has mapping.
			self.__filmSpus = True
			print("[InfoBarFilmRefuz] decodor, reluarea de dupa repornire e in curs: niciun mesaj")
			return True
		fapta = HdsMemorieDriver.refacereFilm(self.session, ref.toString(), peCanal, verdict.tehnic)
		print("[InfoBarFilmRefuz] decodor: %s (%s)" % (fapta, verdict.tehnic))
		if fapta == HdsMemorieDriver.FAPTA_REINCEARCA:
			# mapping is back: same movie again, a bit later (not from service event starting).
			self.__filmSpus = True
			HdsMemorieDriver.programeaza(1, lambda: self.session.nav.playService(ref))
			return True
		if fapta != HdsMemorieDriver.FAPTA_REPORNESTE:
			return False
		self.__filmSpus = True
		v = HdsFilmRedare.verdictRefacere(verdict.tehnic, canal = peCanal)
		Notifications.RemovePopup(id = "HdsFilm")
		Notifications.AddPopup(text = v.text(), type = MessageBox.TYPE_INFO, timeout = HdsMemorieDriver.FILM_ARATARE_S + 5, id = "HdsFilm")
		return True

	def __dupaRefuz(self, *raspuns):
		# in movie player: back to list, with cursor on movie after the refused one (OK in list doesn't start
		# it again); in main bar nothing, channel remains selected.
		if getattr(self, "is_closing", False):
			return
		# YTP1: screen closed before message answer (Screen.doClose clears session and empties __dict__, but class
		# methods remain): leavePlayerConfirmed of a plugin would crash on self.session.
		if getattr(self, "session", None) is None:
			print("[InfoBarFilmRefuz] %s s-a inchis inainte de raspuns: nu mai duc la lista de filme" % self.__class__.__name__)
			return
		leave = getattr(self, "leavePlayerConfirmed", None)
		if leave is not None:
			self.hdsListaUrmatorul = True
			leave((True, "movielist"))


# Name requested by plugin screens: same events and error messages of image player. DVB tuning
# handling from InfoBarServiceErrorPopupSupport is not touched.
InfoBarGstreamerErrorPopupSupport = InfoBarFilmRefuz


class InfoBarSummary(Screen):
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="global.CurrentTime" render="Label" position="62,46" size="82,18" font="Regular;16" >
			<convert type="ClockToText">WithSeconds</convert>
		</widget>
		<widget source="session.RecordState" render="FixedLabel" text=" " position="62,46" size="82,18" zPosition="1" >
			<convert type="ConfigEntryTest">config.usage.blinking_display_clock_during_recording,True,CheckSourceBoolean</convert>
			<convert type="ConditionalShowHide">Blink</convert>
		</widget>
		<widget source="session.CurrentService" render="Label" position="6,4" size="120,42" font="Regular;18" >
			<convert type="ServiceName">Name</convert>
		</widget>
		<widget source="session.Event_Now" render="Progress" position="6,46" size="46,18" borderWidth="1" >
			<convert type="EventTime">Progress</convert>
		</widget>
	</screen>"""

# for picon:  (path="piconlcd" will use LCD picons)
#		<widget source="session.CurrentService" render="Picon" position="6,0" size="120,64" path="piconlcd" >
#			<convert type="ServiceName">Reference</convert>
#		</widget>

class InfoBarSummarySupport:
	def __init__(self):
		pass

	def createSummary(self):
		return InfoBarSummary

class InfoBarMoviePlayerSummary(Screen):
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="global.CurrentTime" render="Label" position="62,46" size="64,18" font="Regular;16" halign="right" >
			<convert type="ClockToText">WithSeconds</convert>
		</widget>
		<widget source="session.RecordState" render="FixedLabel" text=" " position="62,46" size="64,18" zPosition="1" >
			<convert type="ConfigEntryTest">config.usage.blinking_display_clock_during_recording,True,CheckSourceBoolean</convert>
			<convert type="ConditionalShowHide">Blink</convert>
		</widget>
		<widget source="session.CurrentService" render="Label" position="6,4" size="120,42" font="Regular;18" >
			<convert type="ServiceName">Name</convert>
		</widget>
		<widget source="session.CurrentService" render="Progress" position="6,46" size="56,18" borderWidth="1" >
			<convert type="ServicePosition">Position</convert>
		</widget>
	</screen>"""

class InfoBarMoviePlayerSummarySupport:
	def __init__(self):
		pass

	def createSummary(self):
		return InfoBarMoviePlayerSummary

class InfoBarTeletextPlugin:
	def __init__(self):
		self.teletext_plugin = None

		for p in plugins.getPlugins(PluginDescriptor.WHERE_TELETEXT):
			self.teletext_plugin = p

		self["TeletextActions"] = HelpableActionMap(self, "InfobarTeletextActions",
			{
				"startTeletext": (self.startTeletext, _("View teletext..."))
			})

	def startTeletext(self):
		service = self.session.nav.getCurrentService()
		info = service.info() if service is not None else None
		are_ttx = info is not None and info.getInfo(iServiceInformation.sTXTPID) >= 0
		if are_ttx and self.teletext_plugin is not None:
			self.teletext_plugin(session=self.session, service=service)
			return
		# TTX1012A (Eduard 10.12 13:25, Zgemma H8: "no teletext viewer exists"): no teletext plugin installed,
		# image viewer (Screens/HdsTeletext.py, like hdsTeletextSauMesaj from Screens/InfoBar.py); it also shows
		# copies saved on a channel without teletext. The messages below remain only when even that is missing.
		try:
			from Screens.HdsTeletext import deschide
		except ImportError:
			deschide = None
		if deschide is not None and deschide(self.session):
			return
		from Screens.MessageBox import MessageBox
		if not are_ttx:
			self.session.open(MessageBox, _("This channel does not broadcast teletext."), MessageBox.TYPE_INFO, timeout=5)
		else:
			self.session.open(MessageBox, _("No teletext viewer is installed."), MessageBox.TYPE_INFO, timeout=5)

def _hdsOcr(nume, *argumente):
	# HDSatelit: DVB subtitles read as text (Components/HdsOcrSubtitrari.py): chosen track
	# language (pre-loaded model), track off, service off on standby/exit. An error here never stops
	# subtitles (without OCR, pictures are shown, as before).
	try:
		from Components import HdsOcrSubtitrari
		return getattr(HdsOcrSubtitrari, nume)(*argumente)
	except Exception as e:
		print("[InfoBarSubtitleSupport] OCR %s: %s" % (nume, e))

def _hdsSubtitrareInterioara(pista):
	"""AVA2112A: a text subtitle inside a film: its lines are read ahead for the translation and the dubbing voice (HdsFilmAvans)"""
	try:
		if pista and int(pista[0]) == 2 and int(pista[1]) < 50:
			from Components import HdsFilmAvans
			HdsFilmAvans.interior()
	except Exception as e:
		print("[InfoBarGenerics] inner subtitle: %s" % type(e).__name__)


def _hdsSubtitrareLipsa(nume, *argumente):
	# HDSatelit: a chosen teletext subtitle that the channel does not send (page declared in PMT, but no headers
	# in stream): a short message after ~20 s (Components/HdsSubtitrareLipsa.py). An error here does not affect
	# subtitles.
	try:
		from Components import HdsSubtitrareLipsa
		return getattr(HdsSubtitrareLipsa, nume)(*argumente)
	except Exception as e:
		print("[InfoBarSubtitleSupport] subtitrare lipsa %s: %s" % (nume, e))

class InfoBarSubtitleSupport(object):
	def subtitleSelection(self):
		return InfoBarSubtitleSelection.subtitleSelection(self)

	def subtitleSelected(self, ret=None):
		return InfoBarSubtitleSelection.subtitleSelected(self, ret)

	# HDSatelit: for every channel and
	# every recording, when tracks are known (evUpdatedInfo), audio and subtitle are chosen via
	# Components/HdsPisteLimbi.py: manual choice remembered on the channel, then preferences (audio: receiver
	# language, English, channel track; subtitle: only in receiver language, otherwise nothing). Audio is
	# also chosen here, not in InfoBarAudioSelection: all screens that have InfoBarAudioSelection (InfoBar, MoviePlayer,
	# MediaPlayer, SubservicesQuickzap) also have this one, and a single event tracker is enough. The subtitle remembered by
	# the kernel by PID (getCachedSubtitle) no longer starts automatically: if there is no subtitle in the chosen
	# language, nothing starts. Without the module (still missing from Components/Makefile.am) the old path remains.
	# The flags remember for which tracks it was already chosen, so the choice is not repeated at every evUpdatedInfo
	# and does not fight with what the user starts from the menu.
	def __init__(self):
		object.__init__(self)
		self.subtitle_window = self.session.instantiateDialog(SubtitleDisplay)
		self.__subtitles_enabled = False

		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evEnd: self.__serviceStopped,
				iPlayableService.evUpdatedInfo: self.__updatedInfo
			})
		self.cached_subtitle_checked = False
		self.__selected_subtitle = None
		self.__semn_sunet = None
		self.__semn_subtitrare = None
		self.hdsPistePornire = None
		self.hdsVorbire = None
		try:
			from Components.HdsPistePornire import Legatura
			self.hdsPistePornire = Legatura(self)
		except Exception:
			# Some builds ship the speech engine without the optional track bridge.
			try:
				from Components.HdsVorbireTV import Legatura
				self.hdsVorbire = Legatura(self)
			except Exception as error:
				print("[InfoBarSubtitleSupport] speech: %s" % type(error).__name__)
		if not isinstance(self, InfoBarSubtitleSelection) and callable(getattr(self, "subtitleSelection", None)):
			InfoBarSubtitleSelection.__init__(self, prio=-2)

	def hdsSubtitleApasat(self):
		self.hdsSubtitleLung = False
		self.hdsSubtitleApasata = True

	def hdsSubtitleTinut(self):
		if not self.hdsSubtitleApasata or self.hdsSubtitleLung:
			return
		self.hdsSubtitleLung = True
		self.hdsSubtitleApasata = False
		self.hdsSubtitleActiune(True)

	def hdsSubtitleEliberat(self):
		if not self.hdsSubtitleApasata:
			return
		self.hdsSubtitleApasata = False
		self.hdsSubtitleActiune(False)

	def hdsSubtitleActiune(self, lung):
		from Components.HdsTasteRapide import actiune_efectiva
		actiune = actiune_efectiva("subtitle_long" if lung else "subtitle_short")
		if actiune == "subtitle_toggle":
			self.hdsComutaSubtitrarea()
		elif actiune == "subtitle":
			self.subtitleSelection()
		elif actiune not in ("none", "default"):
			from Screens.InfoBar import hdsFaActiuneaLunga
			try:
				hdsFaActiuneaLunga(self, actiune)
			except Exception as eroare:
				print("[InfoBar] actiunea subtitrarii %s: %s" % (actiune, eroare))

	def hdsNoteazaAlegerea(self, pista):
		"""The SUBT key is a manual choice, like in the Audio and subtitle menu: the started track (or None = off) is
		remembered on the channel (Components/HdsPisteLimbi.noteazaSubtitrare), both after zap and after interface
		restart. Before (until 0.7.4) stopping with SUBT lasted only until the next automatic choice, and the subtitle
		in the receiver language started again after interface restart (darog69, forum 479 #2242). An error here does
		not affect the subtitle."""
		try:
			from Components import HdsPisteLimbi
			HdsPisteLimbi.noteazaSubtitrare(self.session, tuple(pista) if pista else None)
		except Exception as e:
			print("[InfoBarSubtitleSupport] alegerea tastei SUBT nu s-a tinut minte: %s" % e)

	def hdsComutaSubtitrarea(self):
		"""The last track of this service, including movie subtitles."""
		if self.hdsVorbire and self.hdsVorbire.lucrator:
			self.hdsVorbire.opreste()
			self.hdsNoteazaAlegerea(None)
			Notifications.AddPopup(text=_("Subtitrarea din vorbire oprită"), type=MessageBox.TYPE_INFO,
				timeout=2, id="HdsSubtitleToggle")
			return
		try:
			from Components.HdsPisteLimbi import ascunsaAcum
			ascunsa = ascunsaAcum()		# SPS2112A: read only by the voice: this key brings it on the screen
		except Exception:
			ascunsa = False
		if self.subtitles_enabled and not ascunsa:
			self.setSubtitlesEnable(False)
			self.hdsNoteazaAlegerea(None)
			Notifications.AddPopup(text=_("Subtitrare oprită"), type=MessageBox.TYPE_INFO,
				timeout=2, id="HdsSubtitleToggle")
			return
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		cheie = ref.toString() if ref is not None else ""
		ultima = getattr(self, "hdsUltimaSubtitrare", None)
		sub = self.getCurrentServiceSubtitle()
		lista = (sub.getSubtitleList() or []) if sub is not None else []
		pista = None
		if ultima and ultima[0] == cheie:
			pista = next((x for x in lista if tuple(x[:4]) == tuple(ultima[1][:4])), None)
		if pista is None:
			self.subtitleSelection()
			return
		self.setSelectedSubtitle(pista)
		self.setSubtitlesEnable(True)
		self.hdsNoteazaAlegerea(pista)
		if not self.subtitles_enabled:
			return
		nume = _("Pista %d") % (lista.index(pista) + 1)
		try:
			from Components.HdsPisteLimbi import subtitrareDinTuplu, numeLimba
			detalii = subtitrareDinTuplu(pista)
			if detalii:
				nume = {"dvb": _("DVB"), "ttx": _("Teletext"), "fisier": _("Text")}.get(detalii["fel"], nume)
				if detalii.get("pagina"):
					nume += " " + detalii["pagina"]
				limba = ", ".join(numeLimba(c) for c in detalii.get("limbi", [])) or detalii.get("text", "")
				if limba:
					nume += " (%s)" % limba
		except Exception as eroare:
			print("[InfoBarSubtitleSupport] eticheta subtitrarii: %s" % eroare)
		Notifications.AddPopup(text=_("Subtitrare pornită: %s") % nume, type=MessageBox.TYPE_INFO,
			timeout=2, id="HdsSubtitleToggle")

	def __serviceStopped(self):
		if getattr(self, "hdsPistePornire", None):
			self.hdsPistePornire.suspenda()
		elif getattr(self, "hdsVorbire", None):
			self.hdsVorbire.suspenda()
		self.cached_subtitle_checked = False
		self.__semn_sunet = None
		self.__semn_subtitrare = None
		if self.__subtitles_enabled:
			if self.subtitle_window is not None:
				self.subtitle_window.hide()
			self.__subtitles_enabled = False
			self.__selected_subtitle = None
			if getattr(self, "hdsPistePornire", None):
				self.hdsPistePornire.pistaOprita()
			_hdsSubtitrareLipsa("opreste")

	def __updatedInfo(self):
		if getattr(self, "hdsPistePornire", None):
			self.hdsPistePornire.serviciuActualizat()
		try:
			from Components import HdsPisteLimbi
		except ImportError:
			HdsPisteLimbi = None
		except Exception as e:
			print("[InfoBarSubtitleSupport] Components/HdsPisteLimbi.py nu se poate incarca: %s" % e)
			HdsPisteLimbi = None
		if HdsPisteLimbi is not None:
			try:
				self.__semn_sunet = HdsPisteLimbi.aplicaAudio(self.session, self.__semn_sunet)
			except Exception as e:
				print("[InfoBarSubtitleSupport] sunetul dupa limba nu s-a putut alege: %s" % e)
			try:
				self.__semn_subtitrare = HdsPisteLimbi.aplicaSubtitrare(self, self.__semn_subtitrare)
				self.cached_subtitle_checked = True
				return
			except Exception as e:
				print("[InfoBarSubtitleSupport] subtitrarea dupa limba nu s-a putut alege: %s" % e)
		if not self.cached_subtitle_checked:
			self.cached_subtitle_checked = True
			subtitle = self.getCurrentServiceSubtitle()
			self.setSelectedSubtitle(subtitle and subtitle.getCachedSubtitle())
			if self.__selected_subtitle:
				self.setSubtitlesEnable(True)

	def hdsAlegeDinNou(self):
		"""Audio and subtitle of the running service, chosen again as at its start (flags forgotten). For the bar, after the
		movie player closed by a channel started over the movie (Screens/InfoBar.py, hdsDupaPlayer): the channel start
		events were received by the player, not the bar. If the track list has not arrived yet, the choice is made
		by the next evUpdatedInfo, as with any zap."""
		self.cached_subtitle_checked = False
		self.__semn_sunet = None
		self.__semn_subtitrare = None
		self.__updatedInfo()

	def getCurrentServiceSubtitle(self):
		service = self.session.nav.getCurrentService()
		return service and service.subtitle()

	def setSubtitlesEnable(self, enable=True):
		subtitle = self.getCurrentServiceSubtitle()
		if enable:
			if self.__selected_subtitle:
				if subtitle and not self.__subtitles_enabled:
					subtitle.enableSubtitles(self.subtitle_window.instance, self.selected_subtitle)
					self.subtitle_window.show()
					self.__subtitles_enabled = True
					if getattr(self, "hdsPistePornire", None):
						self.hdsPistePornire.pistaAleasa(self.selected_subtitle)
					_hdsSubtitrareInterioara(self.selected_subtitle)
					ref = self.session.nav.getCurrentlyPlayingServiceReference()
					_hdsSubtitrareLipsa("pazeste", self.selected_subtitle, ref.toString() if ref is not None else "")
		else:
			if self.__selected_subtitle:
				self.hdsTineMinteSubtitrarea(self.__selected_subtitle)
			if subtitle:
				subtitle.disableSubtitles(self.subtitle_window.instance)
			self.__selected_subtitle = False
			self.__subtitles_enabled = False
			self.subtitle_window.hide()
			if getattr(self, "hdsPistePornire", None):
				self.hdsPistePornire.pistaOprita()
			_hdsSubtitrareLipsa("opreste")

	def setSelectedSubtitle(self, subtitle):
		self.__selected_subtitle = subtitle
		if subtitle:
			self.hdsTineMinteSubtitrarea(subtitle)

	def hdsTineMinteSubtitrarea(self, subtitle):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		self.hdsUltimaSubtitrare = (ref.toString() if ref is not None else "", tuple(subtitle))

	# HDSatelit (ACZ1512A): OE-Alliance methods called by movie plugins (ArchivCZSK at movie start, after the
	# language chosen in it; SubsSupport, E2iPlayer and others): enableSubtitle(track) starts or changes the track (None
	# = stop), restartSubtitle() restarts the chosen one. Without them ArchivCZSK crashed with AttributeError in
	# setup_tracks and the subtitle in the language chosen in the plugin did not start. The choice coming from a plugin is
	# not remembered on the channel as a manual choice (hdsNoteazaAlegerea remains only for the SUBT key and menu).
	def enableSubtitle(self, selectedSubtitle):
		if getattr(self.subtitle_window, "instance", None) is None:
			return
		subtitle = self.getCurrentServiceSubtitle()
		if subtitle and selectedSubtitle:
			try:
				pista = tuple(selectedSubtitle)
			except TypeError:
				print("[InfoBarSubtitleSupport] enableSubtitle: pista nu e un tuplu: %r" % (selectedSubtitle,))
				return
			if self.__subtitles_enabled and self.__selected_subtitle and tuple(self.__selected_subtitle) == pista:
				return
			# setSubtitlesEnable starts only a stopped subtitle; the service changes the started track itself
			self.__subtitles_enabled = False
			self.setSelectedSubtitle(pista)
			self.setSubtitlesEnable(True)
		else:
			self.setSubtitlesEnable(False)

	def restartSubtitle(self):
		pista = self.__selected_subtitle
		if pista:
			self.__subtitles_enabled = False
			self.setSelectedSubtitle(pista)
			self.setSubtitlesEnable(True)

	subtitles_enabled = property(lambda self: self.__subtitles_enabled, setSubtitlesEnable)
	selected_subtitle = property(lambda self: self.__selected_subtitle, setSelectedSubtitle)

class InfoBarServiceErrorPopupSupport:
	def __init__(self):
		self.__event_tracker = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evTuneFailed: self.__tuneFailed,
				iPlayableService.evStart: self.__serviceStarted,
				iPlayableService.evUpdatedInfo: self.__serviceStarted,
				iPlayableService.evUpdatedEventInfo: self.__serviceStarted,
			})
		# unique sentinel (not None and never a real reference string), so the first call of
		# __serviceStarted() below always fully initializes the state (last_error/retry_count), regardless
		# of whether a service is actually running during construction or not.
		self.__retry_ref = object()
		self.hdsEcranNegru = None
		self.__hdsPornesteEcranNegru()
		self.__serviceStarted()

	def __hdsPornesteEcranNegru(self):
		"""The message in the middle of the screen while the channel remains black (Screens/HdsEcranNegru.py), only
		on the channel bar: MoviePlayer also uses this mixin, but error windows remain there. The key map (OK = action, EXIT
		= hide) stays on the bar at priority -1, started only while the message is visible; its execBegin / execEnd tell the
		message when the bar is the front screen. Without the module or with a broken skin, the error windows remain."""
		if not isinstance(self, InfoBarChannelSelection):
			return
		self.hdsIptvRedare = _hdsLeagaIptvPe(self)
		try:
			from Screens import HdsEcranNegru
		except ImportError as e:
			print("[InfoBarGenerics] mesajul de ecran negru lipseste:", e)
			return
		leg = HdsEcranNegru.faLegatura(self)
		if leg is None:
			return
		self.hdsEcranNegru = leg
		self["HdsEcranNegruActions"] = HdsEcranNegru.HartaEcranNegru(leg, {"toggleShow": leg.ok, "hide": leg.iesire}, prio=-1)
		leg.legaHarta(self["HdsEcranNegruActions"])
		# evStart at every start, and of the same channel (waking from standby, returning from MoviePlayer, after
		# scan): __serviceStarted below calls laStart only when the reference changes, and the tracker would count
		# the seconds without image from before the stop
		self.__hds_urmarire = ServiceEventTracker(screen=self, eventmap=
			{
				iPlayableService.evStart: leg.laStart,
				iPlayableService.evTunedIn: lambda: leg.laEveniment("evTunedIn"),
				iPlayableService.evUpdatedInfo: lambda: leg.laEveniment("evUpdatedInfo"),
				iPlayableService.evVideoSizeChanged: lambda: leg.laEveniment("evVideoSizeChanged"),
				iPlayableService.evVideoFramerateChanged: lambda: leg.laEveniment("evVideoFramerateChanged"),
				iPlayableService.evVideoProgressiveChanged: lambda: leg.laEveniment("evVideoProgressiveChanged"),
				iPlayableService.evEnd: lambda: leg.laEveniment("evEnd"),
			})

	def __hdsMesajPornit(self):
		if self.hdsEcranNegru is None:
			return False
		from Components import HdsEcranNegru
		return HdsEcranNegru.pornit()

	def __serviceStarted(self):
		# evStart can start again for the SAME service
		# (internal tuning retries), not just at a real channel change -- unconditional counter
		# reset meant that the threshold of 3 attempts from __tuneFailed() was NEVER reached, the
		# placeholder message "Tuning..." appeared for 3 seconds and then disappeared without
		# showing the actual error (regression from an older fix; before it showed the error message
		# directly). Now it resets -- and RemovePopup runs -- ONLY when the reference has actually
		# changed (real zap to another channel), not at every evStart on the same channel. This
		# also fixes the premature overwriting of the actual error message (RemovePopup no
		# longer runs in the middle of a retry on the same channel).
		cur_ref = self.session.nav.getCurrentlyPlayingServiceReference()
		cur_ref_str = cur_ref and cur_ref.toString()
		if cur_ref_str == self.__retry_ref:
			return
		self.__retry_ref = cur_ref_str
		self.last_error = None
		self.__retry_count = 0
		Notifications.RemovePopup(id = "ZapError")
		if self.hdsEcranNegru is not None:
			self.hdsEcranNegru.laStart()

	def __tuneFailed(self):
		# with the black screen message on, the error appears in the middle of the screen while the channel remains black; radio,
		# PiP and services that do not receive a verdict (HdsEcranNegru.analyze) do not have a message on screen, so for them
		# the short error window below remains
		if self.__hdsMesajPornit():
			Notifications.RemovePopup(id = "ZapError")
			self.hdsEcranNegru.laEveniment("evTuneFailed")
			if self.hdsEcranNegru.primesteVerdict():
				return
		try:
			if config.usage.hide_zap_errors.value:
				Notifications.RemovePopup(id = "ZapError")
				return
		except Exception:
			pass

		service = self.session.nav.getCurrentService()
		info = service and service.info()
		error = info and info.getInfo(iServiceInformation.sDVBState)

		self.__retry_count = getattr(self, "_InfoBarServiceErrorPopupSupport__retry_count", 0) + 1

		# Keep one live PAT error window per channel as the diagnostic arrives.
		hdsSursa = None
		if error in (eDVBServicePMTHandler.eventNoPAT, eDVBServicePMTHandler.eventNoPATEntry) and self.hdsEcranNegru is not None:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			if ref is not None:
				hdsSursa = (self.hdsEcranNegru, ref.toString())
				for ident, dialog in Notifications.current_notifications:
					if ident == "ZapError" and getattr(dialog, "hdsSursa", None) == hdsSursa:
						return
				for notification in Notifications.notifications:
					if notification[4] == "ZapError" and notification[3].get("hdsSursa") == hdsSursa:
						return

		# If it is still trying to tune (first attempts), we show a friendly message
		if error == eDVBServicePMTHandler.eventTuneFailed and self.__retry_count < 3:
			Notifications.AddPopup(text = _("Se acordează... așteaptă"), type = MessageBox.TYPE_INFO, timeout = 3, id = "ZapError")
			return

		if error == self.last_error and self.__retry_count >= 3:
			error = None
		else:
			self.last_error = error

		# texts from Components/HdsEcranNegru.py (same as the on-screen message and the web): first the phrase in plain
		# language, then the technical detail, smaller, in the window with the message layout (Screens/HdsEcranNegru.py,
		# HdsEcranNegruFereastra); without it, MessageBox with the same text
		if error is not None:
			from Components import HdsEcranNegru
			fel = HdsEcranNegru.fel_din_info(info)
			verdict = HdsEcranNegru.verdict_eroare(HdsEcranNegru.eroare_acordare(error), fel, HdsEcranNegru.nume_din_info(info))
			if verdict is not None:
				try:
					from Screens.HdsEcranNegru import HdsEcranNegruFereastra
					Notifications.RemovePopup(id = "ZapError")
					if hdsSursa is not None:
						class FereastraNoPAT(HdsEcranNegru.FereastraEroareVie, HdsEcranNegruFereastra):
							pass
						Notifications.AddNotificationWithID("ZapError", FereastraNoPAT, verdict, 5, hdsSursa=hdsSursa)
					else:
						Notifications.AddNotificationWithID("ZapError", HdsEcranNegruFereastra, verdict, 5)
					return
				except Exception as e:
					print("[InfoBarGenerics] fereastra de eroare: %s" % e)
			error = HdsEcranNegru.text_fereastra(verdict) or None

		if error is not None:
			Notifications.AddPopup(text = error, type = MessageBox.TYPE_ERROR, timeout = 5, id = "ZapError")
		else:
			Notifications.RemovePopup(id = "ZapError")

# ---------------------------------------------------------------- playback position, names required by plugins (streams without .cuts file)
_FISIER_POZITII = "/etc/enigma2/resumepoints.pkl"
_POZITII_MAXIM = 50
resumePointCache = {}
_pozitiiIncarcate = [False]


def loadResumePoints():
	import pickle
	try:
		with open(_FISIER_POZITII, "rb") as f:
			return pickle.load(f)
	except Exception as e:
		print("[InfoBarGenerics] pozitiile de redare:", e)
		return {}


def _pozitii():
	if not _pozitiiIncarcate[0]:
		_pozitiiIncarcate[0] = True
		resumePointCache.update(loadResumePoints())
	return resumePointCache


def saveResumePoints():
	import pickle
	try:
		with open(_FISIER_POZITII, "wb") as f:
			pickle.dump(_pozitii(), f, pickle.HIGHEST_PROTOCOL)
	except Exception as e:
		print("[InfoBarGenerics] pozitiile de redare:", e)


def setResumePoint(session):
	serviciu = session.nav.getCurrentService()
	ref = session.nav.getCurrentlyPlayingServiceOrGroup()
	cautare = serviciu and serviciu.seek()
	if not cautare or ref is None:
		return
	pozitie = cautare.getPlayPosition()
	if pozitie[0]:
		return
	lungime = cautare.getLength()
	pozitii = _pozitii()
	pozitii[ref.toString()] = [int(time()), pozitie[1], lungime[1] if lungime and not lungime[0] else None]
	if len(pozitii) > _POZITII_MAXIM:
		del pozitii[min(pozitii, key=lambda k: pozitii[k][0])]
	saveResumePoints()


def getResumePoint(session):
	ref = session.nav.getCurrentlyPlayingServiceOrGroup()
	if ref is not None:
		rand = _pozitii().get(ref.toString())
		if rand:
			rand[0] = int(time())
			return rand[1]
	return None


def delResumePoint(ref):
	if _pozitii().pop(ref.toString(), None) is not None:
		saveResumePoints()


class _PozitiiRedare(object):
	"""OE-Alliance (OEA10): resumePointsInstance, the object required by MovieManager, M3U IPTV and ZDFMediathek: same
	positions and same file as the functions above (resumePointCache is their dictionary, read at first use)."""
	resumePointFile = _FISIER_POZITII

	@property
	def resumePointCache(self):
		return _pozitii()

	def loadResumePoints(self):
		return loadResumePoints()

	def saveResumePoints(self):
		saveResumePoints()

	def setResumePoint(self, session):
		setResumePoint(session)

	def getResumePoint(self, session):
		return getResumePoint(session)

	def delResumePoint(self, ref):
		delResumePoint(ref)

	def cleanCache(self):
		pass


resumePointsInstance = _PozitiiRedare()


class InfoBarAspectSelection:
	"""OE-Alliance (OEA10): the mixin required by plugin players (IPTVPlayer, MediaPlayer of other images): the key from
	InfobarAspectSelectionActions chooses the image format, i.e., our config.av.aspect setting (same as in Settings > Video)."""
	STATE_HIDDEN = 0
	STATE_ASPECT = 1
	STATE_RESOLUTION = 2

	def __init__(self):
		self["AspectSelectionAction"] = HelpableActionMap(self, "InfobarAspectSelectionActions",
			{
				"aspectSelection": (self.aspectSelection, _("Formatul imaginii")),
			})

	def aspectSelection(self):
		from Components.config import config
		setare = config.av.aspect
		valori = list(setare.choices)
		lista = [(setare.description[v], v) for v in valori]
		ales = valori.index(setare.value) if setare.value in valori else 0
		self.session.openWithCallback(self.aspectSelected, ChoiceBox, title=_("Formatul imaginii"), list=lista, selection=ales)

	def aspectSelected(self, rezultat):
		if rezultat:
			from Components.config import config
			config.av.aspect.value = rezultat[1]
			config.av.aspect.save()

	def ExGreen_toggleGreen(self, arg=""):
		self.aspectSelection()

	def resolutionSelection(self):
		self.aspectSelection()


# Screen protection (screensaver): the mixin is in Screens/ScreenSaver.py, here remains the name that plugin
# players import (from Screens.InfoBarGenerics import InfoBarScreenSaver), as in enigma2 OE-Alliance.
from Screens.ScreenSaver import InfoBarScreenSaver  # noqa: E402,F401
