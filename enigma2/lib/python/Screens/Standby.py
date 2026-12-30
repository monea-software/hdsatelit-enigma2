# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.config import config
from Components.AVSwitch import AVSwitch
from Components.SystemInfo import SystemInfo
from GlobalActions import globalActionMap
from enigma import eDVBVolumecontrol
import os

inStandby = None

# SCART / AUX / ENCODER switching only where the driver has the input (on u57 it does not exist: no error row in the log)
_ARE_AVS = os.path.exists("/proc/stb/avs/0/input")


def _standbyTv(functie, *argumente):
	"""HDMI output and TV (Components/HdsStandbyTv.py); an error does not stop standby."""
	try:
		from Components import HdsStandbyTv
		getattr(HdsStandbyTv, functie)(*argumente)
	except Exception as e:
		print("[Standby] HdsStandbyTv.%s: %r" % (functie, e))

def stergeStandbyDinCoada():
	"""HDSatelit 0.7.4: removes from the notification queue standby requests not yet opened (requested from
	web, by a timer, or by a plugin while a window was open on the TV). Called on exit from standby, by any means,
	and by web on wake-up: otherwise an old request starts standby much later, when the window closes (test
	receiver SF8008, 11.11.2026: an OK after 12 minutes). Returns how many requests it removed."""
	try:
		from Tools import Notifications
		import sys
		etapa = sys.modules.get("Components.HdsEtapaPornire")
		vechi = []
		# also the one the boot stage has not given back yet
		for coada in (Notifications.notifications, etapa.notificariTinute() if etapa is not None else []):
			for n in [n for n in coada if n[1] is Standby]:
				coada.remove(n)
				vechi.append(n)
	except Exception as e:
		print("[Standby] coada notificarilor: %r" % e)
		return 0
	if vechi:
		print("[Standby] %d cereri de standby scoase din coada" % len(vechi))
	return len(vechi)


class Standby(Screen):
	def Power(self):
		print("leave standby")
		# 0.8.0: wake-up reason (key, web, assistance, CEC) found on the spot, from the call stack (HdsStandbyTv.laPower)
		_standbyTv("laPower")
		self.close(True)

	def setMute(self):
		if (eDVBVolumecontrol.getInstance().isMuted()):
			self.wasMuted = 1
			print("mute already active")
		else:	
			self.wasMuted = 0
			eDVBVolumecontrol.getInstance().volumeToggleMute()

	def leaveMute(self):
		if self.wasMuted == 0:
			eDVBVolumecontrol.getInstance().volumeToggleMute()

	def __init__(self, session):
		Screen.__init__(self, session)
		self.avswitch = AVSwitch()

		print("enter standby")

		self["actions"] = ActionMap( [ "StandbyActions" ],
		{
			"power": self.Power
		}, -1)

		globalActionMap.setEnabled(False)

		#mute adc
		self.setMute()

		self.paused_service = None
		self.prev_running_service = None
		if self.session.current_dialog:
			if self.session.current_dialog.ALLOW_SUSPEND == Screen.SUSPEND_STOPS:
				#get currently playing service reference
				self.prev_running_service = getattr(self.session.nav, "getCurrentlyPlayingServiceOrGroup",
					self.session.nav.getCurrentlyPlayingServiceReference)()
				# Read the locked transponder before stopping the service. Never delay standby on failure.
				try:
					from Components import HdsTunerB
					HdsTunerB.incearca_proba1()
				except Exception as e:
					print("[HdsTunerB] standby: %r" % (e,))
				self.session.nav.stopService()
			elif self.session.current_dialog.ALLOW_SUSPEND == Screen.SUSPEND_PAUSES:
				self.paused_service = self.session.current_dialog
				self.paused_service.pauseService()

		#set input to vcr scart
		if _ARE_AVS:
			if SystemInfo["ScartSwitch"]:
				self.avswitch.setInput("SCART")
			else:
				self.avswitch.setInput("AUX")
		self.onFirstExecBegin.append(self.__onFirstExecBegin)
		self.onClose.append(self.__onClose)

	def __onClose(self):
		global inStandby
		inStandby = None
		# a standby request queued before standby (a window was open) no longer starts after wake-up
		stergeStandbyDinCoada()
		# HDMI output turned on before the channel (startups overlap), after inStandby = None (HDMI color
		# check no longer sees standby); at any exit: key, web, timer
		_standbyTv("laIesire")
		if _ARE_AVS:
			self.avswitch.setInput("ENCODER")
		# We remove mute after HDMI startup, before channel resumption.
		# The driver can lose unmute sent while the output is off.
		self.leaveMute()
		if self.prev_running_service:
			self.session.nav.playService(self.prev_running_service)
		elif self.paused_service:
			self.paused_service.unPauseService()
		self.session.screen["Standby"].boolean = False
		globalActionMap.setEnabled(True)

	def __onFirstExecBegin(self):
		global inStandby
		inStandby = self
		# HDMI output off (and CEC to TV) after inStandby is set, before the announcement to the display
		_standbyTv("laIntrare")
		self.session.screen["Standby"].boolean = True
		config.misc.standbyCounter.value += 1

	def createSummary(self):
		return StandbySummary

class StandbySummary(Screen):
	skin = """
	<screen position="0,0" size="132,64">
		<widget source="global.CurrentTime" render="Label" position="0,0" size="132,64" font="Regular;40" halign="center">
			<convert type="ClockToText" />
		</widget>
		<widget source="session.RecordState" render="FixedLabel" text=" " position="0,0" size="132,64" zPosition="1" >
			<convert type="ConfigEntryTest">config.usage.blinking_display_clock_during_recording,True,CheckSourceBoolean</convert>
			<convert type="ConditionalShowHide">Blink</convert>
		</widget>
	</screen>"""

from enigma import quitMainloop as _quitMainloop, iRecordableService
from Screens.MessageBox import MessageBox
from time import time, sleep
try:
	from time import monotonic
except ImportError:
	monotonic = time
from Components.Task import job_manager

inTryQuitMainloop = False

# Imported before menus (mytest.py): same decision as in the web page.
try:
	from Components import HdsDreamboxRecuperare
	SystemInfo["HdsDreamboxRecuperare"] = HdsDreamboxRecuperare.stare()["disponibil"]
except ImportError:
	SystemInfo["HdsDreamboxRecuperare"] = False

# HDSatelit: names of exit codes requested by other images' plugins (TryQuitMainloop(session, QUIT_RESTART)); same values
# as in tools/enigma2.sh.in (1 shutdown, 2 receiver reboot, 3 interface reboot)
QUIT_SHUTDOWN = 1
QUIT_REBOOT = 2
QUIT_RESTART = 3
# rest of the names from other images, with their numbers: plugins load without error. Our startup script
# (tools/enigma2.sh.in) does 1 shutdown, 2 reboot, 4 front display update; 5 takes it as a crash; the
# other codes start the interface again (like 3)
QUIT_UPGRADE_FP = 4
QUIT_ERROR_RESTART = 5
QUIT_DEBUG_RESTART = 6
QUIT_KODI = 15
QUIT_MAINT = 16
QUIT_RETROGAMING = 17
QUIT_UPGRADE_PROGRAM = 42
QUIT_IMAGE_RESTORE = 43
QUIT_UPGRADE_FRONTPANEL = 44
QUIT_WOLSHUTDOWN = 45
IESIRE_CEAS_S = 20          # exit comes after this even if the clock correction did not finish
_ceasIesire = []            # the timer of that limit, kept until the loop ends


def quitMainloop(*args):
	"""Exit of the interface. While Components/HdsCeas corrects the clock with the access module stopped (FAE16128), the loop
	lives until the module runs again, at most IESIRE_CEAS_S; otherwise it ends at once."""
	import sys
	ceas = sys.modules.get("Components.HdsCeas")
	facut = []

	def gata():
		if not facut:
			facut.append(True)
			_quitMainloop(*args)

	if ceas is None:
		gata()
		return
	try:
		ceas.pregatesteOprirea(gata)
	except Exception as e:
		print("[Standby] exit during the clock correction: %r" % (e,))
		gata()
	if not facut:
		try:
			from enigma import eTimer
			limita = eTimer()
			limita.callback.append(gata)
			limita.start(IESIRE_CEAS_S * 1000, True)
			_ceasIesire.append(limita)
		except Exception as e:
			print("[Standby] the limit of the exit: %r" % (e,))


quitMainloopCode = 1
# 0.7.7 (UPD): code of the exit that started from TryQuitMainloop (close with True), None until then
iesireCeruta = None
iesireSpreRecuperare = False
# 0.7.8 (SSO): time (monotonic) of the request and of quitMainloop, for exit steps (Components/HdsPaznic.pasIesire)
iesireCerutaLa = None
iesireQuitLa = None
TVinStandby = None

# HDSatelit (0.7.4, LinuxSat 164125 #969426): while opkg is running (a menu update or an extension is installing),
# enigma2 exit would stop it halfway: eConsoleAppContainer sends it SIGKILL on destruction (lib/base/console.cpp), opkg
# status remains on the old version, files remain mixed and the interface does not start anymore. Then TryQuitMainloop does
# not exit: it says on the TV that it is waiting, checks at PAS_INSTALARE_MS and does what was requested (shutdown, reboot)
# by itself, after opkg has finished and nothing is being recorded. OK or EXIT gives up. Code 4 (front display) does
# not wait. asteaptaInstalarea: such a window is on screen (update web page shows it).
PAS_INSTALARE_MS = 2000
asteaptaInstalarea = False


def _instalareInCurs():
	"""True while opkg is running or while an update is installing (Components/HdsActualizari.instalare_in_curs)"""
	try:
		from Components.HdsActualizari import instalare_in_curs
		return instalare_in_curs()
	except Exception as e:
		print("[TryQuitMainloop] instalarea in curs: %r" % (e,))
		return False


def _textInstalare(retvalue):
	if retvalue == QUIT_SHUTDOWN:
		return _("Se instalează pachete software. Receptorul se oprește singur după ce se termină instalarea.") + "\n" + \
			_("OK sau EXIT: renunți.")
	if retvalue == QUIT_REBOOT:
		return _("Se instalează pachete software. Receptorul repornește singur după ce se termină instalarea.") + "\n" + \
			_("OK sau EXIT: renunți.")
	return _("Se instalează pachete software. Interfața repornește singură după ce se termină instalarea.") + "\n" + \
		_("OK sau EXIT: renunți.")


# HDSatelit 0.7.7 (OSD; e-mail 6416, Vu+ Solo SE; TODO 15.11 14:22): text on the TV at interface exit, as in OE-Alliance
# (same class, QuitMainloopScreen, with "text" widget, so skins and plugins written for it find it). Before, TryQuitMainloop
# exited on the spot, with the screen unchanged, and the user did not know what was happening. The main loop no
# longer gets to draw a window shown just before quitMainloop, so the drawing is requested on the spot (desktop.paint)
# and rendering is awaited, at most RANDARE_ASTEAPTA_S. On shutdown (code 1) the drawing time goes to
# Components/HdsStandbyTv.laOprire, which stops HDMI only after the text has stayed at least a second on screen. While the
# receiver is in standby (TV and HDMI output are already off) nothing is shown; codes 4 (front display) and 5 (crash)
# have no text. The other codes start the interface again (tools/enigma2.sh.in), so "Interface restarting...". The drawing
# is requested once and rendering is awaited; requested again only at REPICTARE_S (window animation can keep the drawing at
# most 100 ms after a close): requested at every step, it would keep the rendering queue always busy and the wait would go
# to the end. RANDARE_ASTEAPTA_S is only the border; the exit waits as long as the drawing takes.
RANDARE_ASTEAPTA_S = 1.5
REPICTARE_S = 0.12


def textIesire(cod):
	"""Text on the TV for the code given to quitMainloop; "" when nothing is shown."""
	if cod == QUIT_SHUTDOWN:
		return _("Receptorul se oprește...")
	if cod == QUIT_REBOOT:
		return _("Receptorul repornește...")
	if cod in (QUIT_UPGRADE_FP, QUIT_ERROR_RESTART):
		return ""
	return _("Interfața repornește...")


class QuitMainloopScreen(Screen):
	"""Full-screen window with the exit text (see textIesire). The skin can draw it by the name from OE-Alliance."""
	skin = """<screen name="QuitMainloopScreen" position="0,0" size="1920,1080" flags="wfNoBorder" backgroundColor="#000a0e1a" zPosition="120">
		<widget name="text" position="120,440" size="1680,200" font="Regular;54" halign="center" valign="center" foregroundColor="#00f0f6fc" backgroundColor="#000a0e1a" transparent="1" />
	</screen>"""

	def __init__(self, session, retvalue=QUIT_SHUTDOWN):
		Screen.__init__(self, session)
		try:
			from Tools.ScaledSkin import scaledSkin
			self.skin = scaledSkin(QuitMainloopScreen.skin, 1920)   # skin is written on 1920 pixels
		except Exception:
			pass
		from Components.Label import Label
		self["text"] = Label(textIesire(retvalue))


class HdsTextIesire(QuitMainloopScreen):
	"""Same window with our skin, when QuitMainloopScreen from the chosen theme cannot be applied."""
	def __init__(self, session, retvalue=QUIT_SHUTDOWN):
		QuitMainloopScreen.__init__(self, session, retvalue)
		self.skinName = ["HdsTextIesire"]


_ecranIesire = []     # window kept until exit (otherwise Python destroys it before drawing)


def _deseneazaAcum(desktop):
	"""Drawing of windows shown now, on the spot, and waiting for rendering (gRC), at most RANDARE_ASTEAPTA_S. True
	when rendering is finished. paint() can leave the drawing for later (window animation takes at most 100 ms after a
	close), so it is requested again, but only at REPICTARE_S."""
	capat = monotonic() + RANDARE_ASTEAPTA_S
	urmatorul = 0
	while True:
		try:
			if monotonic() >= urmatorul:
				desktop.paint()
				urmatorul = monotonic() + REPICTARE_S
			sleep(0.01)
			if desktop.captureReady():
				return True
		except Exception as e:
			print("[TryQuitMainloop] desenul textului de iesire: %r" % (e,))
			return False
		if monotonic() >= capat:
			return False


def arataTextIesire(session, cod):
	"""Exit text on TV, drawn on the spot (see textIesire). Returns the drawing time (monotonic) or None when nothing
	was shown. Does not throw: exit does not depend on it."""
	text = textIesire(cod)
	if not text or inStandby is not None or session is None:
		return None
	try:
		from enigma import getDesktop
		desktop = getDesktop(0)
	except Exception as e:
		print("[TryQuitMainloop] textul de iesire: %r" % (e,))
		return None
	for nume in ("hdsAnimatieElibereaza", "hdsAnimatieFaraPas"):
		try:
			getattr(desktop, nume)()
		except Exception:
			pass
	ecran = None
	for clasa in (QuitMainloopScreen, HdsTextIesire):
		try:
			ecran = session.instantiateDialog(clasa, retvalue=cod)
			break
		except Exception as e:
			print("[TryQuitMainloop] %s: %r" % (clasa.__name__, e))
	if ecran is None:
		return None
	_ecranIesire.append(ecran)
	try:
		ecran.instance.setAnimationMode(0)
		ecran.show()
	except Exception as e:
		print("[TryQuitMainloop] textul de iesire: %r" % (e,))
		return None
	inceput = monotonic()
	gata = _deseneazaAcum(desktop)
	acum = monotonic()
	print("[TryQuitMainloop] textul de iesire pe ecran (cod %s): %s in %d ms" % (cod,
		"desenat" if gata else "randarea neconfirmata", int((acum - inceput) * 1000)))
	return acum


class TryQuitMainloop(MessageBox):
	def __init__(self, session, retvalue=1, timeout=-1, default_yes=True, spreRecuperare=False):
		# Resolve before recording prompts, installation waits and the watchdog exit mark.
		if retvalue == QUIT_RESTART:
			try:
				from Components.HdsPlatforma import dreamOaspete
				if dreamOaspete():
					retvalue = QUIT_REBOOT
			except ImportError:
				pass
		self.retval = retvalue
		self._spreRecuperare = spreRecuperare
		self._ceasInstalare = None
		if retvalue != 4 and _instalareInCurs():
			if getattr(self, "_hdsRecuperare", None) is not None:
				raise ValueError(_("Se instalează pachete software. Încearcă recuperarea după terminarea instalării."))
			self.__asteaptaInstalarea(session, retvalue)
			return
		recordings = session.nav.getRecordings()
		jobs = len(job_manager.getPendingJobs())
		self.connected = False
		reason = ""
		next_rec_time = -1
		if not recordings:
			next_rec_time = session.nav.RecordTimer.getNextRecordingTime()	
		if recordings or (next_rec_time > 0 and (next_rec_time - time()) < 360):
			reason = _("Recording(s) are in progress or coming up in few seconds!") + '\n'
		if jobs:
			if jobs == 1:
				job = job_manager.getPendingJobs()[0]
				reason += "%s: %s (%d%%)\n" % (job.getStatustext(), job.name, int(100*job.progress/float(job.end)))
			else:
				reason += (_("%d jobs are running in the background!") % jobs) + '\n'
		if reason or (getattr(self, "_hdsRecuperare", None) is not None and
				not getattr(self, "_hdsRecuperareConfirmata", False)):
			if getattr(self, "_hdsRecuperare", None) is not None:
				MessageBox.__init__(self, session, reason + _("Repornești în modul de recuperare?") + "\n" +
					_("Pentru revenire poate fi necesar accesul fizic la receptor."),
					type=MessageBox.TYPE_YESNO, timeout=-1, default=False)
			elif retvalue == 1:
				alegeri = None
				if recordings:
					from Components import HdsAlimentare
					anuleaza = HdsAlimentare.oprireDupaInregistrareActiva()
					alegeri = [(_("Yes"), True), (_("No"), False),
						(_("Anulează oprirea după înregistrare"), "anuleaza-dupa-inregistrare") if anuleaza else
						(_("Oprește la sfârșitul înregistrării"), "dupa-inregistrare")]
				MessageBox.__init__(self, session, reason+_("Really shutdown now?"), type = MessageBox.TYPE_YESNO,
					timeout = timeout, default = default_yes, list=alegeri)
			elif retvalue == 2:
				MessageBox.__init__(self, session, reason+_("Really reboot now?"), type = MessageBox.TYPE_YESNO, timeout = timeout, default = default_yes)
			elif retvalue == 4:
				pass
			else:
				MessageBox.__init__(self, session, reason+_("Really restart now?"), type = MessageBox.TYPE_YESNO, timeout = timeout, default = default_yes)
			self.skinName = "MessageBox"
			session.nav.record_event.append(self.getRecordEvent)
			self.connected = True
			self.onShow.append(self.__onShow)
			self.onHide.append(self.__onHide)
		else:
			self.skin = """<screen position="0,0" size="0,0"/>"""
			Screen.__init__(self, session)
			self.close(True)

	def getRecordEvent(self, recservice, event):
		if event == iRecordableService.evEnd:
			recordings = self.session.nav.getRecordings()
			if not recordings: # no more recordings exist
				rec_time = self.session.nav.RecordTimer.getNextRecordingTime()
				if rec_time > 0 and (rec_time - time()) < 360:
					self.initTimeout(360) # wait for next starting timer
					self.startTimer()
				else:
					self.close(True) # immediate shutdown
		elif event == iRecordableService.evStart:
			self.stopTimer()

	# HDSatelit: waiting window while opkg is running (see PAS_INSTALARE_MS)
	def __asteaptaInstalarea(self, session, retvalue):
		global asteaptaInstalarea
		self.connected = False
		self._instalareGata = False
		MessageBox.__init__(self, session, _textInstalare(retvalue), type=MessageBox.TYPE_INFO, timeout=-1)
		self.skinName = "MessageBox"
		from enigma import eTimer
		self._ceasInstalare = eTimer()
		try:
			self._legaturaInstalare = self._ceasInstalare.timeout.connect(self.__verificaInstalarea)
		except AttributeError:
			self._ceasInstalare.callback.append(self.__verificaInstalarea)
		self._ceasInstalare.start(PAS_INSTALARE_MS, False)
		asteaptaInstalarea = True
		self.onShow.append(self.__onShow)
		self.onHide.append(self.__onHide)
		print("[TryQuitMainloop] se instaleaza pachete: codul %s asteapta sfarsitul instalarii" % retvalue)

	def __verificaInstalarea(self):
		if self._ceasInstalare is None or _instalareInCurs():
			return
		try:
			if self.session.nav.getRecordings():
				return
		except Exception:
			pass
		print("[TryQuitMainloop] instalarea s-a terminat: codul %s" % self.retval)
		self._instalareGata = True
		self.close(True)

	def close(self, value):
		if value in ("dupa-inregistrare", "anuleaza-dupa-inregistrare"):
			from Components import HdsAlimentare
			if value == "dupa-inregistrare":
				HdsAlimentare.opresteDupaInregistrare(self.session)
			else:
				HdsAlimentare.anuleazaOprireaDupaInregistrare()
			value = False
		global asteaptaInstalarea
		# getattr: a foreign class made from TryQuitMainloop, with its own __init__, does not have the field
		if getattr(self, "_ceasInstalare", None) is not None:
			self._ceasInstalare.stop()
			self._ceasInstalare = None
			asteaptaInstalarea = False
			if not self._instalareGata:
				# OK or EXIT on the waiting window: user gives up, like on No for a question
				print("[TryQuitMainloop] asteptarea instalarii oprita de om: codul %s nu se mai face" % self.retval)
				value = False
		if self.connected:
			self.connected=False
			self.session.nav.record_event.remove(self.getRecordEvent)
		if value:
			try:
				from Components import HdsAlimentare
				HdsAlimentare.anuleazaOprireaDupaInregistrare()
			except Exception:
				pass
			# HDSatelit: the channel you were watching, in its small file, before shutdown or reboot, no matter how long it stayed
			# on screen (settings writes it enigma2 at clean exit; Components/HdsCanalTinut.py)
			try:
				from Components.HdsCanalTinut import scrie_acum
				scrie_acum()
			except Exception as e:
				print("[TryQuitMainloop] canalul tinut minte: %r" % (e,))
			# HDSatelit 0.7.7 (UPD, dorinelu forum 795 #2668): exit code that is actually starting now (and without question,
			# when the window is not shown at all), for the exit sign (Components/HdsPaznic._codIesireCeruta): after a
			# hung exit, the watchdog stops it, and enigma2.sh does everything that was requested (receiver reboot, shutdown)
			global iesireCeruta, iesireCerutaLa, iesireQuitLa, iesireSpreRecuperare
			iesireCeruta = self.retval
			# Publish the destination only after confirmation, including delayed exits.
			iesireSpreRecuperare = getattr(self, "_spreRecuperare", False)
			try:
				from Components import HdsStandbyDupaCurent
				HdsStandbyDupaCurent.oprirePlanificata(self.retval)
			except Exception as e:
				print('[TryQuitMainloop] semnul opririi planificate: %s' % type(e).__name__)
			iesireCerutaLa = monotonic()
			# HDSatelit 0.7.7 (OSD): exit text on TV ("Receiver shutting down..." and others), drawn on the spot,
			# before CEC and HDMI turn off the screen
			desenat = arataTextIesire(getattr(self, "session", None), self.retval)
			# HDSatelit: on full shutdown (not reboot) the TV receives via CEC the same message as on standby
			# entry, when "Turn off TV (CEC)" is chosen (Components/HdsStandbyTv.py); HDMI stops only after the
			# text has stayed at least a second on screen
			if self.retval == 1:
				if desenat is None:
					_standbyTv("laOprire")
				else:
					_standbyTv("laOprire", desenat)
			iesireQuitLa = monotonic()
			quitMainloop(self.retval)
		else:
			MessageBox.close(self, True)

	def __onShow(self):
		global inTryQuitMainloop, quitMainloopCode
		inTryQuitMainloop = True
		# Other images: exit code requested, read by plugins (Screens.Standby.quitMainloopCode)
		quitMainloopCode = getattr(self, "retval", quitMainloopCode)

	def __onHide(self):
		global inTryQuitMainloop
		inTryQuitMainloop = False


class HdsRepornireRecuperare(TryQuitMainloop):
	"""Normal reboot after confirmation and native recovery request."""

	def __init__(self, session, cerere=None, confirmat=False):
		from Components import HdsDreamboxRecuperare as R
		self._hdsRecuperare = None
		self._hdsRecuperareRefuz = False
		self._hdsRecuperareConfirmata = bool(confirmat)
		try:
			if inTryQuitMainloop:
				raise ValueError(_("Răspunde întâi întrebării de repornire de pe receptor."))
			if _instalareInCurs():
				raise ValueError(_("Se instalează pachete software. Încearcă recuperarea după terminarea instalării."))
			self._hdsRecuperare = cerere if cerere is not None else R.rezerva()
			TryQuitMainloop.__init__(self, session, QUIT_REBOOT, default_yes=False, spreRecuperare=True)
			self.onClose.append(lambda: R.elibereaza(self._hdsRecuperare))
		except Exception as e:
			R.elibereaza(cerere if cerere is not None else self._hdsRecuperare)
			self._hdsRecuperareRefuz = True
			self.connected = False
			MessageBox.__init__(self, session, str(e), type=MessageBox.TYPE_INFO)
			self.skinName = "MessageBox"

	def getRecordEvent(self, recservice, event):
		# The end of a recording does not count as Yes for recovery.
		pass

	def close(self, value):
		from Components import HdsDreamboxRecuperare as R
		if self._hdsRecuperareRefuz:
			value = False
		elif value:
			try:
				if _instalareInCurs():
					raise ValueError(_("Se instalează pachete software. Încearcă recuperarea după terminarea instalării."))
				value = R.pregateste(self._hdsRecuperare)
			except Exception as e:
				value = False
				print("[HdsDreamboxRecuperare] boot_mode: %r" % e)
				from Tools import Notifications
				Notifications.AddPopup(_("Cererea de recuperare a eșuat. Receptorul nu repornește."),
					MessageBox.TYPE_INFO, 10, "HdsDreamboxRecuperare")
		if not value:
			R.elibereaza(self._hdsRecuperare)
		TryQuitMainloop.close(self, value)
		self.connected = False


# HDSatelit 0.8.0 (RBT0; Vu+ Duo 4K Lite, 3 freezes on 2 receivers, STAGE-CEC9): a plugin called `reboot` directly (in the form
# that performs the system call on the spot) while enigma2 was still running; the Vu+ driver would then release CEC and video
# under enigma2 (Oops in nexus) and the receiver would remain frozen. /sbin/reboot, /sbin/halt and /sbin/poweroff are
# now hds-oprire-curata (hdsatelit-clean-shutdown recipe from layer): with enigma2 on, I write CERERE_OPRIRE (code=2 reboot,
# code=1 shutdown; de= who requested it) and send SIGUSR2 to enigma2. Here the signal triggers the same exit as from the menu
# (code kept for watchdog, channel remembered, CEC on shutdown, quitMainloop), so enigma2 shuts down cleanly, then
# tools/enigma2.sh performs the requested reboot or shutdown. Without a prompt window. Reboot from the menu does not pass through
# here. The signal is caught only on the main thread (signal.signal); the Python handler runs between two interpreter steps, the exit
# is then performed from a eTimer, not from the handler.
CERERE_OPRIRE = "/tmp/hds-oprire-ceruta"
_cerereOprire = {"timer": None}


def citesteCerereaDeOprire(cale=None):
	"""(code, who) from CERERE_OPRIRE (small file in RAM), deleted after reading; code 2 when missing or not 1 / 2."""
	cale = cale or CERERE_OPRIRE
	cod, cine = QUIT_REBOOT, ""
	try:
		with open(cale, "r") as f:
			for rand in f.read(4096).splitlines():
				k, _s, v = rand.partition("=")
				if k == "cod" and v.strip() in ("1", "2"):
					cod = int(v.strip())
				elif k == "de":
					cine = v.strip()[:120]
		os.remove(cale)
	except Exception:
		pass
	return cod, cine


def iesireCerutaDinAfara(cod=None, cine=""):
	"""Exit requested by hds-oprire-curata: like TryQuitMainloop.close(True), without prompt."""
	global iesireCeruta, iesireCerutaLa, iesireQuitLa
	# A repeated signal can arrive after the request was consumed. Its missing
	# file would otherwise default to reboot and replace an ongoing shutdown.
	if iesireCeruta in (QUIT_SHUTDOWN, QUIT_REBOOT) and iesireCerutaLa is not None:
		return
	if cod is None:
		cod, cine = citesteCerereaDeOprire()
	print("[Standby] %s ceruta din afara (%s) cu interfata pornita: enigma2 se opreste intai curat (cod %d)" % (
		"repornirea" if cod == QUIT_REBOOT else "oprirea", cine or "necunoscut", cod))
	try:
		from Components.HdsCanalTinut import scrie_acum
		scrie_acum()
	except Exception as e:
		print("[Standby] canalul tinut minte: %r" % (e,))
	iesireCeruta = cod
	iesireCerutaLa = monotonic()
	try:
		from Components import HdsStandbyDupaCurent
		HdsStandbyDupaCurent.oprirePlanificata(cod)
	except Exception as e:
		print('[Standby] semnul opririi planificate: %s' % type(e).__name__)
	# on shutdown the TV receives the standby message via CEC, like on menu shutdown (without text on screen: there is no
	# session available here, and the exit does not depend on it)
	if cod == QUIT_SHUTDOWN:
		_standbyTv("laOprire")
	iesireQuitLa = monotonic()
	quitMainloop(cod)


def _laSemnalulDeOprire(semnal=None, cadru=None):
	t = _cerereOprire.get("timer")
	if t is not None:
		t.start(0, True)
	else:
		iesireCerutaDinAfara()


def pornestePrimireaOpririi():
	"""SIGUSR2 -> iesireCerutaDinAfara (on the main thread, at import). Returns True if the signal is caught."""
	try:
		import signal
		from enigma import eTimer
		t = eTimer()
		t.callback.append(iesireCerutaDinAfara)
		_cerereOprire["timer"] = t
		signal.signal(signal.SIGUSR2, _laSemnalulDeOprire)
		return True
	except Exception as e:
		print("[Standby] cererea de oprire din afara (SIGUSR2): %r" % (e,))
		return False


pornestePrimireaOpririi()
