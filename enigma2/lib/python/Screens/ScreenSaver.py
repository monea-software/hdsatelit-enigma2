# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ScreenSaver.py: screen protection (screensaver). After a time without any key, only a logo that moves from time to
# time remains on a black screen, so the TV does not stay with the same image for tens of minutes.
#
# Acelasi mecanism si aceleasi nume ca in enigma2 OE-Alliance (din sursele GPL enigma2 (OE-Alliance), commitul
# 03eeb0ea5, Screens/ScreenSaver.py si InfoBarGenerics.InfoBarScreenSaver), ca pluginurile scrise pentru ele sa mearga:
# - ScreenSaver class (and old Screensaver name), with "picture" widget and skin name "ScreenSaver" / "Screensaver";
# - InfoBarScreenSaver mixin (also used by plugin players from Screens.InfoBarGenerics or Screens.ScreenSaver), with
#   the clock start method in both forms: screenSaverTimerStart and ScreenSaverTimerStart;
# - settings config.usage.screenSaverStartTimer (seconds; 0 = off), screenSaverMoveTimer (how long the logo stays in place)
#   and screenSaverMode (0 black screen, 1 logo, 2 channel logo), set by Components/HdsRadioSetari.initProtectie.
#
# When the timer starts (ScreenSaverTimerStart, upon returning the screen to the front, when starting a service, on
# pause, when changing the "audio only" verdict and at every key):
# - pause (seekstate[0]), as in OE-Alliance;
# - an audio file or radio station (type 2 / 0x0A) when the radio screen is not visible (the radio screen has its own rest);
# - an audio-only TV channel (Components/HdsEcranNegru.py, NUMAI_SUNET), with the setting "On audio-only channels" set to
#   "Screen protection" or "both" (Components/HdsRadioSetari.py). Compared
# to OE-Alliance: time is counted from the last key (the key listener stays attached only while the timer runs), and the
# first key pressed with the protection on screen only closes it (its press and release do not reach other screens).
#
# Other types of protection (clocks, images) are added in TYPES, with their value in HdsRadioSetari.PROTECTIE_FEL.

from os.path import isfile, splitext
from random import randrange

from enigma import ePoint, eSize, eTimer, eActionMap, getDesktop

from Components.config import config
from Components.Pixmap import Pixmap
from Screens.Screen import Screen
from Tools.ScaledSkin import scaledSkin

SIGLA = "hds-protectie-sigla.png"
MARGINE = 40                 # px on 1920: TV overscan
MUTARE_IMPLICIT_S = 10
STEAG_APASAT = 0
STEAG_ELIBERAT = 1
# key listener priority: before all maps (OE-Alliance: -maxsize - 1; here the smallest int on 32
# bits, as on any receiver)
PRIO_TASTE = -0x7FFFFFFF - 1

# config.usage.screenSaverMode values (OE-Alliance)
FEL_NEGRU = 0
FEL_SIGLA = 1
FEL_SIGLA_CANAL = 2
FELURI = (FEL_NEGRU, FEL_SIGLA, FEL_SIGLA_CANAL)
# 0.7.5 (R075): screensaver chosen in the Screensaver menu (Components/HdsRadioSetari.PROTECTIE_FEL_ALES). Its window comes
# from Screens.HdsScreensaver.ecranAles(), calculated at EVERY start ("Automatic" switches between day and night,
# "Sequential" moves to the next); ScreenSaver from here remains a fallback when the chosen screensaver cannot be opened.
FEL_ALES = 3

try:
	from Components.MovieList import AUDIO_EXTENSIONS
except ImportError:
	AUDIO_EXTENSIONS = frozenset((".mp3", ".mp2", ".m4a", ".flac", ".ogg", ".wav", ".wma", ".ac3", ".aac"))

SKIN = """
<screen name="ScreenSaver" position="0,0" size="1920,1080" backgroundColor="#00000000" flags="wfNoBorder" zPosition="20">
	<widget name="picture" position="0,0" size="440,80" alphatest="blend" transparent="1" zPosition="1" />
</screen>"""


def _jurnal(text):
	print("[ScreenSaver] %s" % text)


def _valoare(nume, implicit):
	try:
		return int(getattr(config.usage, nume).value)
	except Exception:
		return implicit


def secundePornire():
	"""config.usage.screenSaverStartTimer: after how many seconds without keys the protection starts; 0 = off."""
	try:
		from Components import HdsRadioSetari as S
		return S.secunde_protectie()
	except Exception:
		return _valoare("screenSaverStartTimer", 0)


def caleSigla():
	try:
		from Tools.Directories import resolveFilename, SCOPE_SKIN_IMAGE
		cale = resolveFilename(SCOPE_SKIN_IMAGE, SIGLA)
	except Exception:
		cale = "/usr/share/enigma2/" + SIGLA
	return cale if isfile(cale) else None


class ScreenSaver(Screen):
	"""Protection window: black screen over the entire screen and "picture" widget (logo), moved randomly every
	screenSaverMoveTimer seconds, within the screen, with MARGIN all around."""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = ["ScreenSaver", "Screensaver"]
		self.skin = scaledSkin(SKIN)
		self["picture"] = Pixmap()
		self.cale = None
		self.marime = None
		self.ecranW = self.ecranH = 0
		self.margine = MARGINE
		self.movePictureTimer = eTimer()
		self.movePictureTimer.callback.append(self.movePicture)
		self.onLayoutFinish.append(self.layoutFinished)
		self.onShow.append(self.showScreenSaver)
		self.onHide.append(self.hideScreenSaver)

	def layoutFinished(self):
		try:
			self.ecranW = self.instance.size().width()
			self.ecranH = self.instance.size().height()
			self.margine = max(8, MARGINE * self.ecranW // 1920)
			s = self["picture"].instance.size()
			self.marime_sigla = (s.width(), s.height())
			try:
				self["picture"].instance.setPixmapScale(4 | 8)   # logo fits in the widget, with its proportions
			except Exception:
				pass
		except Exception as e:
			_jurnal("asezarea: %s" % e)
			self.marime_sigla = (0, 0)

	def _pune(self, cale, marime):
		inst = self["picture"].instance
		if cale != self.cale:
			inst.setPixmapFromFile(cale)
			self.cale = cale
		if marime != self.marime:
			inst.resize(eSize(*marime))
			self.marime = marime

	def _siglaCanal(self):
		"""Path and size of the running channel logo (picon), or None."""
		try:
			from Components.Renderer.Picon import getPiconName
			from Tools.LoadPixmap import LoadPixmap
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			cale = getPiconName(ref.toString()) if ref is not None else None
			if not cale or not isfile(cale):
				return None
			px = LoadPixmap(cale)
			if px is None:
				return None
			f = float(self.ecranW) / 1920 if self.ecranW else 1.0
			return cale, (max(1, int(px.size().width() * f * 1.5)), max(1, int(px.size().height() * f * 1.5)))
		except Exception as e:
			_jurnal("sigla canalului: %s" % e)
			return None

	def showScreenSaver(self):
		fel = _valoare("screenSaverMode", FEL_SIGLA)
		ales = None
		if fel == FEL_SIGLA_CANAL:
			ales = self._siglaCanal()
		if ales is None and fel != FEL_NEGRU:
			cale = caleSigla()
			if cale is not None:
				ales = (cale, self.marime_sigla)
		if ales is None:
			self["picture"].hide()
			return
		try:
			self._pune(*ales)
			self["picture"].show()
			self.movePicture()
		except Exception as e:
			_jurnal("sigla: %s" % e)
			self["picture"].hide()

	def hideScreenSaver(self):
		self.movePictureTimer.stop()

	def movePicture(self, timerActive=True):
		w, h = self.marime or (0, 0)
		maxX = max(1, self.ecranW - w - 2 * self.margine)
		maxY = max(1, self.ecranH - h - 2 * self.margine)
		try:
			self["picture"].instance.move(ePoint(self.margine + randrange(maxX), self.margine + randrange(maxY)))
		except Exception as e:
			_jurnal("mutarea: %s" % e)
		if timerActive:
			self.movePictureTimer.startLongTimer(max(1, _valoare("screenSaverMoveTimer", MUTARE_IMPLICIT_S)))


# old name (plugins written for other OE-Alliance images)
Screensaver = ScreenSaver


def _refAudio(ref):
	"""A radio station (type 2 or 0x0A) or an audio file, by reference (as in OE-Alliance)."""
	try:
		campuri = ref.toString().split(":")
	except Exception:
		return False
	if len(campuri) > 2 and campuri[2].upper() in ("2", "A"):
		return True
	return len(campuri) > 10 and splitext(campuri[10])[1].lower() in AUDIO_EXTENSIONS


class InfoBarScreenSaver:
	"""Protection mixin for the bar and players (and plugins'). Requests from the screen: session, execing,
	hide / show, onExecBegin / onExecEnd; seekstate is used only if it exists."""

	def __init__(self):
		self.screenSaverTimer = eTimer()
		self.screenSaverTimer.callback.append(self.screenSaverTimeout)
		self.screenSaver = None
		self.__rezerva = None       # ScreenSaver window from here (types 0, 1, 2)
		self.__ales = None          # chosen screensaver window (type FEL_ALES), created as needed
		self.__tastaLegata = False
		self.__inghite = None
		try:
			self.screenSaver = self.session.instantiateDialog(ScreenSaver)
			self.screenSaver.hide()
			self.__rezerva = self.screenSaver
		except Exception as e:
			_jurnal("fereastra nu se poate face: %s" % e)
		# name from other images (some plugins read it)
		self.screensaver = self.screenSaver
		if hasattr(self, "onExecBegin"):
			self.onExecBegin.append(self.__onExecBegin)
			self.onExecEnd.append(self.__onExecEnd)
		if hasattr(self, "onClose"):
			self.onClose.append(self.__onClose)
		try:
			from Components.ServiceEventTracker import ServiceEventTracker
			from enigma import iPlayableService
			self.__urmarire_protectie = ServiceEventTracker(screen=self, eventmap={
				iPlayableService.evStart: self.__serviciuPornit,
			})
		except Exception as e:
			_jurnal("urmarirea serviciului: %s" % e)

	# ---- when needed

	def screenSaverCerut(self):
		"""What is currently running requests screen protection (see Screens/ScreenSaver.py header)."""
		session = self.session
		if getattr(session, "pipshown", False):
			return False
		stare = getattr(self, "seekstate", None)
		if stare and stare[0]:
			return True
		try:
			ref = session.nav.getCurrentlyPlayingServiceOrGroup()
		except Exception:
			ref = None
		try:
			from Components import HdsRadioSetari as S
		except ImportError:
			S = None
		if ref is not None and _refAudio(ref):
			return not (S is not None and S.ecran_radio_vizibil())
		if S is not None and S.numai_sunet_protectie():
			# audio-only TV channel: the verdict is held by the bar's black screen connection (Screens/HdsEcranNegru.py)
			return bool(getattr(getattr(self, "hdsEcranNegru", None), "numai_sunet", False))
		return False

	def screenSaverTimerStart(self):
		if getattr(self, "screenSaverTimer", None) is None:
			return    # called (e.g., from InfoBarSeek.setSeekState) before the mixin's __init__
		secunde = secundePornire()
		if secunde and self.screenSaverCerut():
			self.screenSaverTimer.startLongTimer(secunde)
			self.__legaTasta(True)
		else:
			self.screenSaverTimer.stop()
			if not (self.screenSaver is not None and self.screenSaver.shown):
				self.__legaTasta(False)

	# old name (older OE-Alliance; also called by plugin players)
	ScreenSaverTimerStart = screenSaverTimerStart

	def screenSaverTimeout(self):
		if self.screenSaver is None or not getattr(self, "execing", True):
			return
		try:
			from Screens import Standby
			if Standby.inStandby or getattr(Standby, "inTryQuitMainloop", False):
				return
		except ImportError:
			pass
		if not self.screenSaverCerut():
			return
		self.screenSaver = self.screensaver = self.__fereastraDeAratat()
		self.hide()
		pvr = getattr(self, "pvrStateDialog", None)
		if pvr is not None:
			try:
				pvr.hide()
			except Exception:
				pass
		self.screenSaver.show()
		self.__legaTasta(True)

	def __fereastraDeAratat(self):
		"""Current start window: with type FEL_ALES, chosen screensaver (class requested again each time, and window
		created again only when the class has changed; hidden, it stops its own clocks); otherwise, or when it
		cannot be opened, ScreenSaver from here."""
		if _valoare("screenSaverMode", FEL_SIGLA) != FEL_ALES:
			return self.__rezerva
		try:
			from Screens.HdsScreensaver import ecranAles
			clasa = ecranAles()
		except Exception as e:
			_jurnal("screensaverul ales: %s" % e)
			return self.__rezerva
		if self.__ales is not None and self.__ales.__class__ is not clasa:
			try:
				self.session.deleteDialog(self.__ales)
			except Exception:
				pass
			self.__ales = None
		if self.__ales is None:
			try:
				self.__ales = self.session.instantiateDialog(clasa)
				self.__ales.hide()
			except Exception as e:
				_jurnal("screensaverul ales nu se poate deschide: %s" % e)
				self.__ales = None
				return self.__rezerva
		return self.__ales

	# ---- keys

	def __legaTasta(self, da):
		if da and not self.__tastaLegata:
			eActionMap.getInstance().bindAction("", PRIO_TASTE, self.screenSaverKeyPress)
			self.__tastaLegata = True
		elif not da and self.__tastaLegata:
			eActionMap.getInstance().unbindAction("", self.screenSaverKeyPress)
			self.__tastaLegata = False

	def screenSaverKeyPress(self, key, flag):
		"""Any key resets the time. With the protection on screen, the first key only closes it: the
		press and other flags of the same key (repeat, hold, release) stop here."""
		if self.__inghite is not None:
			if key == self.__inghite:
				if flag == STEAG_ELIBERAT:
					self.__inghite = None
					self.screenSaverTimerStart()
				return 1
			self.__inghite = None
		if self.screenSaver is not None and self.screenSaver.shown:
			self.screenSaver.hide()
			try:
				self.show()
			except Exception:
				pass
			if flag == STEAG_APASAT:
				self.__inghite = key
			else:
				self.screenSaverTimerStart()
			return 1
		if self.screenSaverTimer.isActive():
			self.screenSaverTimer.startLongTimer(secundePornire() or 1)
		return 0

	# ---- screen and service

	def __serviciuPornit(self):
		if self.screenSaver is not None and self.screenSaver.shown:
			self.screenSaver.hide()
		self.screenSaverTimerStart()

	def __onExecBegin(self):
		self.screenSaverTimerStart()

	def __onExecEnd(self):
		if self.screenSaver is not None and self.screenSaver.shown:
			self.screenSaver.hide()
		self.__inghite = None
		self.screenSaverTimer.stop()
		self.__legaTasta(False)

	def __onClose(self):
		self.screenSaverTimer.stop()
		self.__legaTasta(False)
		for fereastra in (self.__rezerva, self.__ales):
			if fereastra is not None:
				try:
					self.session.deleteDialog(fereastra)
				except Exception:
					pass
		self.screenSaver = self.screensaver = self.__rezerva = self.__ales = None
