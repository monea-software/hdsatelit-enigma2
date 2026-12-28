# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""E2A2412A, the TRIAL inside the Android application: a channel from the internet is given by its address to the application, which plays it under the
interface with the player of Android. Enigma2 itself is not changed. In the real application the way is another one: gstreamer and the demux of Enigma2 stay,
and the application is only the decoder (R/STADIU-E2A2412A.md); there the service is Enigma2's own and tells the bar everything by itself."""
import os
import socket
import sys
import time

from Plugins.Plugin import PluginDescriptor
from enigma import eEPGCache, eServiceReference, eSocketNotifier, eTimer, iPlayableService, iPlayableServicePtr, iServiceInformation

SOCLU = os.environ.get("HDS_REDARE")
NUME = {getattr(iServiceInformation, n): n for n in ("sServiceref", "sProvider", "sVideoWidth", "sVideoHeight") if hasattr(iServiceInformation, n)}


class Info:
	"""what the bar asks about the channel (iServiceInformation), from its reference and from the size told by the application"""
	def __init__(self, serviciu):
		self.s = serviciu

	def getName(self, *_a):
		return self.s.ref.getName() or ""

	def getInfo(self, ce, *_a):
		n = NUME.get(ce)
		if n in ("sServiceref", "sProvider"):
			return iServiceInformation.resIsString
		return {"sVideoWidth": self.s.lat, "sVideoHeight": self.s.inalt}.get(n) or iServiceInformation.resNA

	def getInfoString(self, ce, *_a):
		return self.s.ref.toString() if NUME.get(ce) == "sServiceref" else ""

	def getEvent(self, care):
		"""as servicemp3.cpp does: now (0) and next (1) from the guide of Enigma2, nothing when the guide has nothing"""
		return eEPGCache.getInstance().lookupEventTime(self.s.ref, -1, care)

	def __getattr__(self, n):
		if n.startswith("__"):
			raise AttributeError(n)
		return lambda *a, **k: None


class Serviciu:
	"""stands where Enigma2 keeps the service that plays; everything but info() is "not here", as a player without that part answers"""
	__class__ = property(lambda self: iPlayableServicePtr)		# Converter/ServiceName asks isinstance()

	def __init__(self, ref):
		self.ref, self.lat, self.inalt = ref, 0, 0
		self._info = Info(self)

	def info(self):
		return self._info

	def __getattr__(self, n):
		if n.startswith("__"):
			raise AttributeError(n)
		return lambda *a, **k: None


class Legatura:
	"""the socket to the application: PLAY, STOP and the marks of the start go there, SIZE comes back"""
	def __init__(self, citit):
		self.s = self.cititor = None
		self.citit, self.rest = citit, b""

	def spune(self, text):
		"""one line to the application; it may have been started again meanwhile"""
		for _i in range(2):
			try:
				if self.s is None:
					self.s = socket.socket(socket.AF_UNIX)
					self.s.connect("\0" + SOCLU)
					self.cititor = eSocketNotifier(self.s.fileno(), 1 | 8 | 16)		# and when the application is gone
					self.cititor.callback.append(self.vine)
				self.s.sendall(text.encode("utf-8") + b"\n")
				return True
			except OSError as e:
				print("[HdsAndroid] %s" % e)
				self.inchide()
		return False

	def inchide(self):
		if self.cititor is not None:
			self.cititor.stop()
		if self.s is not None:
			self.s.close()
		self.s = self.cititor = None

	def vine(self, _fd=None):
		try:
			b = self.s.recv(4096)
		except OSError:
			b = b""
		if not b:
			self.inchide()
			return
		*linii, self.rest = (self.rest + b).split(b"\n")
		for l in linii:
			self.citit(l.decode("utf-8", "replace").split())


def anunta(ev):
	"""An event only for what is written on the screen (channel, now, next). Whoever watches the players (reconnection, black screen, HDR) is not told:
	it would look for the picture of a decoder that is not there and could start again a channel that plays well."""
	from Components.PerServiceDisplay import PerServiceBase
	try:
		PerServiceBase.event(ev)
	except Exception as e:
		print("[HdsAndroid] the bar: %r" % (e,))


SUNETE = {1: "MPEG", 2: "MP3", 3: "AAC", 4: "AAC LATM", 5: "Dolby Digital", 6: "Dolby Digital Plus", 9: "DTS"}		# numbers of sistem/ecran.c


def altSunet(nav, codec, refuzate):
	"""The television cannot decode this sound (many boxes have no Dolby): another track of the channel is taken, if it has one of another kind; when there is
	none, the person is told, with the words of the image. The picture goes on in both cases."""
	s = nav.getCurrentService()
	a = s and s.audioTracks()
	acum = a.getCurrentTrack() if a else -1
	felul = lambda i: a.getTrackInfo(i).getDescription().upper()
	if a:
		refuzate.add(felul(acum) if acum >= 0 else "")
		for i in range(a.getNumberOfTracks()):
			if i != acum and felul(i) not in refuzate:
				print("[HdsAndroid] the sound %s is not decoded here, the track %d (%s) instead" % (SUNETE.get(codec), i, felul(i)))
				a.selectTrack(i)
				return i
	from Components import HdsFilmRedare
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	Notifications.AddPopup(text=_(HdsFilmRedare.TXT_CANAL_FARA_SUNET) + "\n" + HdsFilmRedare._sunet(SUNETE.get(codec, "?")), type=MessageBox.TYPE_INFO, timeout=8, id="HdsAndroidSunet")
	return -1


def T(cheie, **_k):
	"""the texts of the application, texte.json: {key: {language: text}}. A language that is missing gets the English one, never another."""
	from Components.Language import language
	if not T.texte:
		import json
		with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "texte.json"), encoding="utf-8") as f:
			T.texte.update(json.load(f))
	l = language.getLanguage() or ""
	t = T.texte[cheie]
	return t.get(l) or t.get(l[:2]) or t["en"]
T.texte = {}


def setari():
	"""config.plugins.hdsandroid.fundal: Enigma2 stays started when the person leaves the application. The application reads the same row (Sistem.ramane)."""
	from Components.config import config, ConfigInteger, ConfigSubsection, ConfigYesNo
	if "hdsandroid" not in config.plugins.content.items:
		config.plugins.hdsandroid = ConfigSubsection()
		with open("/proc/meminfo") as f:
			mult = int(f.readline().split()[1]) >= 1600000		# kB: a television of 2 GB tells less, what its chip keeps is taken off; as in Sistem.ramane
		config.plugins.hdsandroid.fundal = ConfigYesNo(default=mult)
		config.plugins.hdsandroid.banda = ConfigInteger(default=0, limits=(0, 99))		# how many times the keys were shown (telecomanda.py)
	return config.plugins.hdsandroid


def meniu(menuid, **_k):
	return [(T("meniu"), deschide, "hds_android", 90)] if menuid == "gui_menu" else []


def deschide(session, **_k):
	from Components.ActionMap import ActionMap
	from Components.ConfigList import ConfigListScreen
	from Components.config import configfile, getConfigListEntry
	from Components.Label import Label
	from Components.Sources.StaticText import StaticText
	from Screens.Screen import Screen

	class HdsAndroidSetari(Screen, ConfigListScreen):
		def __init__(self, session):
			Screen.__init__(self, session)
			self.skinName = ["HdsAndroidSetari", "Setup"]		# only here: Screen.__init__ puts the name of the class
			ConfigListScreen.__init__(self, [getConfigListEntry(T("ramane"), setari().fundal)], session=session)
			self.setTitle(T("meniu"))
			self["key_red"], self["key_green"] = StaticText(_("Cancel")), StaticText(_("Save"))
			self["description"] = Label(T("ramane_ce"))
			self["actiuni"] = ActionMap(["SetupActions", "ColorActions"], {"ok": self.salveaza, "green": self.salveaza, "save": self.salveaza, "cancel": self.renunta, "red": self.renunta}, -2)

		def salveaza(self):
			setari().fundal.save()
			configfile.save()
			self.close()

		def renunta(self):
			setari().fundal.cancel()
			self.close()
	session.open(HdsAndroidSetari)


def fundal(session, da):
	"""the person left the application or came back: the channel stops and starts again as in the standby of a receiver"""
	from Screens import Standby
	if da and Standby.inStandby is None:
		session.open(Standby.Standby)
	elif not da and Standby.inStandby is not None:
		Standby.inStandby.Power()


# Screens that can do nothing without a tuner, and rows of settings about tuners (Menu.openSetup). The menus stay where Enigma2 has them.
CU_TUNER = ("Screens.ScanerSatelit", "Screens.ScanerMaiMultiSateliti", "Screens.ScanerOarba", "Screens.ScanerCablu", "Screens.ScanerTerestru", "Screens.ConfigLNB",
	"Screens.HdsDishMotor", "Screens.Satfinder", "Screens.HdsCulegereTotala", "hds_tuner_rezerva", "hds_tuner_aspect", "sec")


def fara():
	"""no tuner yet: the first version has only what comes from the internet"""
	from Components.NimManager import nimmanager
	return not nimmanager.nim_slots


def listaTunerelor():
	"""Where the list of the tuners would be empty (Tuner settings of Enigma2) it is said why. With a tuner, everything is as on a receiver."""
	from Screens import Satconfig
	c = Satconfig.NimSelection
	if hasattr(c, "hdsAndroid"):
		return
	c.hdsAndroid = vechi = c.updateList

	def updateList(self, *a):
		if type(self) is not c or not fara():
			return vechi(self, *a)
		self.list = [("hds_android", T("tunere"), T("tunere_ce"), None)]
		self["nimlist"].setList(self.list)
		if "key_green" in self:
			self["key_green"].setText("")		# nothing to select
	c.updateList = updateList
	facut = c.__init__

	def __init__(self, *a, **k):
		facut(self, *a, **k)
		if type(self) is c and fara():
			self["key_green"].setText("")
	c.__init__ = __init__


def tunere():
	from Screens.Menu import Menu
	from Screens.MessageBox import MessageBox
	ruleaza, reglaje = Menu._runScreenGata, Menu.openSetup

	def lipsa(self):
		self.session.open(MessageBox, T("tunere_lipsa"), MessageBox.TYPE_INFO)

	def _runScreenGata(self, arg):
		if arg[0] in CU_TUNER and fara():
			return lipsa(self)
		if arg[0] == "Screens.Satconfig":
			listaTunerelor()
		return ruleaza(self, arg)

	def openSetup(self, dialog):
		return lipsa(self) if dialog in CU_TUNER and fara() else reglaje(self, dialog)
	Menu._runScreenGata, Menu.openSetup = _runScreenGata, openSetup
	if "Screens.Satconfig" in sys.modules:
		listaTunerelor()


# What the image brings, changes or updates by itself on a receiver: here the system comes and changes only with the application. The person's own choices
# in the menus (extensions, languages) are not touched, except those that go through the same place.
SINGURE = ("HdsLimbaRestaurare", "HdsCompletariAutomate", "HdsCodecuriFeed", "HdsDriverLipsa", "HdsModuleLipsa", "HdsReinstalare", "HdsActualizari", "HdsImagineOnline",
	"HdsAnuntStocare")		# the messages about the disks of the television, which an application can neither repair nor format


def faraInstalari():
	import importlib
	for m in SINGURE:
		try:
			x = importlib.import_module("Components." + m)
			if callable(getattr(x, "porneste", None)):
				x.porneste = lambda *a, _m=m, **k: print("[HdsAndroid] %s does not start by itself in the application" % _m)
		except Exception as e:
			print("[HdsAndroid] %s: %r" % (m, e))


def semnulIncarcarii():
	"""The skin of 0.8.2 still describes the loading window of older images, so the turning dots of now are an empty box at the top of the screen (gone from the skin of 0.8.3)."""
	from Screens.HdsIptvIncarcare import HdsIptvIncarcare as C
	facut = C.__init__

	def __init__(self, session):
		facut(self, session)
		self.skinName = "HdsIptvPuncte"		# a name that no skin has: the window is as its own code draws it
	C.__init__ = __init__


def faraCeNuMerge():
	from . import ascunse		# the cards and the packages that cannot start in an Android application
	ascunse.ascunde(T)


def leaga(reason, session=None, **_k):
	if reason or session is None or not SOCLU:
		return
	try:
		tunere()
	except Exception as e:
		print("[HdsAndroid] the tuner menus: %r" % (e,))
	if os.environ.get("HDS_DEMUX"):		# tuner.so is there
		try:
			from . import retea
			retea.leaga(session, lambda t: leaga.legatura.spune(t))
		except Exception as e:
			print("[HdsAndroid] the tuners of the network: %r" % (e,))
	nav = session.nav
	reda, opreste = nav._playService, nav.stopService
	are = [None]		# the service of the application

	refuzate = set()		# kinds of sound of this channel that this television does not decode

	def uita(ev):
		if ev == iPlayableService.evStart:
			refuzate.clear()
	nav.event.append(uita)

	def citit(c):
		if len(c) == 2 and c[0] == "SOUND":
			try:
				altSunet(nav, int(c[1]), refuzate)
			except Exception as e:
				print("[HdsAndroid] the other sound: %r" % (e,))
			return
		if len(c) == 2 and c[0] == "BACKGROUND":
			try:
				fundal(session, c[1] == "1")
			except Exception as e:
				print("[HdsAndroid] the standby: %r" % (e,))
			return
		s = are[0]
		if s is not None and len(c) == 3 and c[0] == "SIZE":
			s.lat, s.inalt = int(c[1]), int(c[2])
			for ev in (iPlayableService.evVideoSizeChanged, iPlayableService.evUpdatedInfo, iPlayableService.evUpdatedEventInfo):
				anunta(ev)
	leaga.legatura = legatura = Legatura(citit)
	spune = legatura.spune

	def stopService(*a, **k):
		if are[0] is not None:
			are[0] = nav.currentlyPlayingService = None
			spune("STOP")
			anunta(iPlayableService.evEnd)
		return opreste(*a, **k)

	def _playService(ref, *a, **k):
		cale = ref.getPath() if ref else ""
		if "://" not in cale:
			if are[0] is not None:
				stopService()
			return reda(ref, *a, **k)
		dinNou = k.get("forceRestart", a[1] if len(a) > 1 else False)
		if are[0] is not None and ref == nav.currentlyPlayingServiceReference and not dinNou:
			return 0
		stopService()
		nav.currentlyPlayingServiceReference = nav.currentlyPlayingServiceOrGroup = ref
		if not spune("PLAY " + cale):
			return 1
		are[0] = nav.currentlyPlayingService = Serviciu(ref)
		for ev in (iPlayableService.evStart, iPlayableService.evUpdatedInfo, iPlayableService.evUpdatedEventInfo):
			anunta(ev)
		bara = InfoBar.instance
		if bara is not None:
			try:
				bara.serviceStarted()		# the bar shows itself at a new channel
			except Exception as e:
				print("[HdsAndroid] the bar does not show itself: %r" % (e,))
		return 0

	from Screens.InfoBar import InfoBar
	android = os.environ.get("HDS_PLAYER") == "android"		# without it Enigma2 plays everything itself and the application is only its decoder
	if android:
		nav._playService, nav.stopService = _playService, stopService
		print("[HdsAndroid] the application plays the internet channels")
	masoara = getattr(sys.modules.get("sitecustomize"), "fire", None)		# HDS_TIMPI: who worked until now
	spune("SESSION")
	if masoara:
		masoara("session")

	# The interface is there when the first key acts: the bar of the channel is in front, takes the keys and nothing opened over it for half a second.
	# A window that waits for OK at the first start ("What's new") is told by its name; it may also open a few seconds later.
	from Tools import Notifications
	stare = {"tacte": 0, "gata": 0, "fata": None, "legat": False}

	def deLaBara(b):
		"""what needs the bar of the channel, once, as soon as there is one"""
		stare["legat"] = True
		try:
			from . import mut
			mut.leaga(session, b)
		except Exception as e:
			print("[HdsAndroid] the message of a silent channel: %r" % (e,))
		try:
			from . import telecomanda
			telecomanda.leaga(session, b, lambda: spune("LEAVE"), lambda: T("iesi"))
			telecomanda.banda(session, b, setari().banda, lambda t: spune("KEYS " + t))
		except Exception as e:
			print("[HdsAndroid] the keys: %r" % (e,))

	def vezi():
		b, fata = InfoBar.instance, None
		if b is not None and not stare["legat"]:
			deLaBara(b)
		for _id, d in Notifications.current_notifications:
			if d is session.current_dialog:
				fata = d
		if fata is not stare["fata"]:
			stare["fata"] = fata
			if fata is not None:
				spune("FRONT " + type(fata).__name__)
				if os.environ.get("HDS_PROBA"):
					fata.close()		# nobody is there to press OK
		if stare["gata"]:
			stare["gata"] += 1
			if stare["gata"] > 600:
				ceas.stop()
			return
		bine = b is not None and getattr(b, "already_shown", False) and b.execing and session.current_dialog is b
		stare["tacte"] = stare["tacte"] + 1 if bine else 0
		if stare["tacte"] == 1:
			stare["de"] = time.monotonic()
		if stare["tacte"] >= 6:
			stare["gata"] = 1
			spune("INTERFACE %d" % ((time.monotonic() - stare["de"]) * 1000))
			proba = os.environ.get("HDS_PROBA")		# a test of ours, run by Enigma2 itself when it is ready (proba-canal.py)
			if proba:
				try:
					exec(compile(open(proba, encoding="utf-8").read(), proba, "exec"), {"session": session, "__name__": "proba"})
				except Exception as x:
					print("[HdsAndroid] the test: %r" % (x,))
			if masoara:
				masoara("interface")
			if not proba or os.environ.get("HDS_CANALE"):
				try:
					from . import canale
					leaga.canale = c = eTimer()		# a moment after the first window, so that the first keys do not wait
					c.callback.append(canale.porneste)
					c.start(3000, True)
				except Exception as x:
					print("[HdsAndroid] the first list: %r" % (x,))
	leaga.ceas = ceas = eTimer()
	ceas.callback.append(vezi)
	ceas.start(100)
	acum = nav.getCurrentlyPlayingServiceReference() if hasattr(nav, "getCurrentlyPlayingServiceReference") else None
	if android and acum and "://" in acum.getPath():
		_playService(acum)


def mirror(session, **_k):
	legatura = getattr(leaga, "legatura", None)
	if legatura:
		legatura.spune("MIRROR")


def Plugins(**_k):
	for f in (setari, faraInstalari, faraCeNuMerge, semnulIncarcarii):
		try:
			f()
		except Exception as e:
			print("[HdsAndroid] %s: %r" % (f.__name__, e))
	return [PluginDescriptor(name="HD Satelit Mirror", where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=mirror),
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=leaga), PluginDescriptor(name="HdsAndroid", where=PluginDescriptor.WHERE_MENU, fnc=meniu)]
