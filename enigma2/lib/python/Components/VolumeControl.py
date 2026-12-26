# Modified by moneasoftware.com and hdsatelit.com, 2026
from enigma import eDVBVolumecontrol, eTimer
from Tools.Profile import profile
from Screens.Volume import Volume
from Screens.Mute import Mute
from GlobalActions import globalActionMap
from .config import config, ConfigSubsection, ConfigInteger, ConfigYesNo

profile("VolumeControl")

MUT_Z = 10
# VOL8: volume bar in the middle stays over the channel bar (bottom, y 802..1034), under the mute sign
VOL_MIJLOC_Z = 9
# a volume key repeat arrives every ~100-200 ms while held; two separate presses are slower than this
REPETARE_S = 0.35


def _setariSunet():
	"""Components/HdsSetariSunet.py (volume step, volume remembered per channel), or None: without it the step remains 5."""
	try:
		from Components import HdsSetariSunet
		return HdsSetariSunet
	except Exception as e:
		print("[VolumeControl] Components/HdsSetariSunet.py nu se poate incarca: %s" % e)
		return None


def _inStandby():
	try:
		from Screens.Standby import inStandby
		return inStandby is not None
	except Exception:
		return False


#TODO .. move this to a own .py file
def initAudioConfig():
	"""Settings are read before the first channel can start, not after the first screen."""
	if "audio" not in config.content.items:
		config.audio = ConfigSubsection()
	if "volume" not in config.audio.content.items:
		config.audio.volume = ConfigInteger(default=100, limits=(0, 100))
	if "hds_mut" not in config.audio.content.items:
		config.audio.hds_mut = ConfigYesNo(default=False)
	config.audio.hds_mut.save_forced = True


def pregatesteSunet():
	"""The saved level reaches the driver before Navigation and decoder startup."""
	initAudioConfig()
	vc = eDVBVolumecontrol.getInstance()
	vol = config.audio.volume.value
	vc.setVolume(vol, vol)
	mut = bool(config.audio.hds_mut.value) or vol == 0
	if bool(vc.isMuted()) != mut:
		vc.volumeToggleMute()


class VolumeControl:
	instance = None
	# HDSatelit 0.8.0 (VLY0): who wants to know the new volume after VOL+/VOL-/MUTE (fn(level, mute, ms)). As long as the web browser
	# keeps the screen (YouTube application and others from Applications) enigma2 cannot draw (fbClass.lock), so the volume bar is
	# drawn by the browser (Plugins/Extensions/HdsNavigator/lansator.py); steps and MUTE remain those from here.
	ascultatori = []
	"""Volume control, handles volUp, volDown, volMute actions and display
	a corresponding dialog"""
	def __init__(self, session):
		global globalActionMap
		globalActionMap.actions["volumeUp"]=self.volUp
		globalActionMap.actions["volumeDown"]=self.volDown
		globalActionMap.actions["volumeMute"]=self.volMute

		assert not VolumeControl.instance, "only one VolumeControl instance is allowed!"
		VolumeControl.instance = self

		initAudioConfig()
		# HDSatelit: mute remembered separately; saved volume remains the chosen level even while sound is muted. Written once, it remains
		# in settings even when it is No (save_forced): this is how it is known that the saved volume is the level, not 0 for mute as
		# before (Components/HdsSetariSunet.mutLaPornire sets it back to the first channel after startup)

		self.session = session
		self.volumeDialog = self._faVolum()
		# HDSatelit 0.7.7 (OSD, 906594 assistance): mute sign above the channel bar (at boot the bar stays on screen as long as the
		# sign; in the Pro skin the sign falls over the clock box in the bar and remained hidden under it, test on receiver). MUT_Z
		# under screen protection (20) and under output text (120).
		self.muteDialog = session.instantiateDialog(Mute, zPosition=MUT_Z)

		self.hideVolTimer = eTimer()
		self.hideVolTimer.callback.append(self.volHide)
		# HDSatelit: mute sign leaves on its own after the "How long the mute sign stays on screen" setting (0 = always)
		self.hideMutTimer = eTimer()
		self.hideMutTimer.callback.append(self.mutHide)

		vol = config.audio.volume.value
		self.volumeDialog.setValue(vol)
		self._volctrl = None
		self._ascultaLocul()
		self._comutatorSunet()

	def _comutatorSunet(self):
		"""REP2512K: on the Novaler Multibox boards a switch of the driver chooses between the TV channels and the programs that play through ALSA"""
		try:
			from Components import HdsComutatorSunet
			if HdsComutatorSunet.porneste(lambda: bool(self.volctrl and self.volctrl.isMuted())) is not None:
				VolumeControl.ascultatori.append(lambda nivel, mut, ms: HdsComutatorSunet.verifica())
		except Exception as e:
			print("[VolumeControl] comutatorul sunetului: %s" % e)

	def _faVolum(self):
		"""Both centred overlays sit above the information bar and below mute."""
		try:
			from Screens.Volume import locBara
			centrat = locBara() in ("mijloc", "sus_centrat")
		except Exception:
			centrat = False
		if centrat:
			return self.session.instantiateDialog(Volume, zPosition=VOL_MIJLOC_Z)
		return self.session.instantiateDialog(Volume)

	def _ascultaLocul(self):
		"""VOL8: "Volume bar location" and "Show number next to volume bar" (Components/HdsSetariSunet.py) change on the
		spot, from the TV or web: windows are recreated."""
		try:
			c = config.hds_setari_sunet
			c.loc_volum.addNotifier(self.refaFerestrele, initial_call=False)
			c.numar_volum.addNotifier(self.refaFerestrele, initial_call=False)
			bara = getattr(getattr(config, "usage", None), "hds_bara_sus", None)
			if bara is not None:
				bara.addNotifier(self._laPozitiaBarei, initial_call=False)
		except Exception as e:
			print("[VolumeControl] locul barei de volum: %s" % e)

	def _laPozitiaBarei(self, *args):
		if self.volumeDialog.skinName == "VolumeSusCentrat":
			self.refaFerestrele()

	def refaFerestrele(self, *args):
		"""Bar and mute sign again, according to the chosen location and number; the bar is shown for the usual duration, so the user can see
		where it is now, and the mute sign remains on screen if it was there."""
		# Screen.shown is True even before the first showing (already_shown False): on screen = both
		mutVizibil = bool(getattr(self.muteDialog, "shown", False) and getattr(self.muteDialog, "already_shown", True))
		for d in (self.volumeDialog, self.muteDialog):
			try:
				self.session.deleteDialog(d)
			except Exception as e:
				print("[VolumeControl] fereastra veche: %s" % e)
		self.volumeDialog = self._faVolum()
		self.muteDialog = self.session.instantiateDialog(Mute, zPosition=MUT_Z)
		vc = self.volctrl
		if vc is not None:
			self.volumeDialog.setValue(0 if vc.isMuted() else vc.getVolume())
		else:
			self.volumeDialog.setValue(config.audio.volume.value)
		if mutVizibil:
			self.muteDialog.show()
		self.volumeDialog.show()
		self.hideVolTimer.start(self.afisareMs(), True)

	@property
	def volctrl(self):
		if getattr(self, "_volctrl", None) is None:
			try:
				self._volctrl = eDVBVolumecontrol.getInstance()
			except Exception as e:
				print("[VolumeControl] getInstance error:", e)
				return None
		return self._volctrl

	def volSave(self):
		if not self.volctrl:
			return
		# HDSatelit: level, and whether sound is muted (before it was written as 0, and at startup the level was lost); mute separately
		config.audio.volume.value = self.volctrl.getVolume()
		config.audio.volume.save()
		self.mutSave()
		# HDSatelit: volume remembered on the current channel (when setting is Yes), and the one reached at mute (level remains)
		s = _setariSunet()
		if s is not None:
			try:
				s.laVolumSalvat(self.volctrl.getVolume())
			except Exception as e:
				print("[VolumeControl] volumul canalului: %s" % e)

	def mutSave(self):
		"""HDSatelit: current mute in config.audio.hds_mut, except for standby (standby sets and removes mute on its own)."""
		if not self.volctrl or _inStandby():
			return
		config.audio.hds_mut.value = bool(self.volctrl.isMuted())
		config.audio.hds_mut.save()
		s = _setariSunet()
		if s is not None:
			try:
				s.laMutSalvat()
			except Exception as e:
				print("[VolumeControl] mutul: %s" % e)

	def pas(self):
		"""Volume key step (Menu > Audio & Sound Tracks > Volume and delay), 5 without setting."""
		s = _setariSunet()
		try:
			return s.pasVolum() if s is not None else 5
		except Exception:
			return 5

	def afisareMs(self):
		"""How long the volume bar stays on screen (Menu > Audio & Sound Tracks > Volume and delay), 3000 ms without setting."""
		s = _setariSunet()
		try:
			return s.afisareVolumMs() if s is not None else 3000
		except Exception:
			return 3000

	def afisareMutMs(self):
		"""How long the mute sign stays on screen (same page), 0 = always; 5000 ms without setting."""
		s = _setariSunet()
		try:
			return s.afisareMutMs() if s is not None else 5000
		except Exception:
			return 5000

	def arataMut(self, minimMs=0):
		"""Mute icon on screen, hidden by the clock (except "Always"). minimMs: minimum time on screen (0.7.7,
		mute on boot, Components/HdsSetariSunet.MUT_PORNIRE_MIN_MS); "Always" stays always."""
		self.muteDialog.show()
		self.hideMutTimer.stop()
		ms = self.afisareMutMs()
		if ms > 0:
			self.hideMutTimer.start(max(ms, minimMs), True)

	def mutHide(self):
		self.muteDialog.hide()

	def volUp(self):
		self.setVolume(+1)

	def volDown(self):
		self.setVolume(-1)

	def pasTinut(self, direction, acum=None):
		"""0.8.0 (tamiciav7): the step for this press. A volume key held down repeats (keymap flags "mr"); a call in the
		same direction within REPETARE_S of the previous one is a repeat and uses "Volume step while key is held"
		(HdsSetariSunet.pasVolumLung, equal to the normal step by default). The first press keeps the normal step."""
		import time
		acum = time.monotonic() if acum is None else acum
		ultim = getattr(self, "_ultimaApasare", None)
		self._ultimaApasare = (direction, acum)
		tinut = ultim is not None and ultim[0] == direction and 0 <= acum - ultim[1] <= REPETARE_S
		if not tinut:
			return self.pas()
		s = _setariSunet()
		try:
			return s.pasVolumLung() if s is not None else self.pas()
		except Exception:
			return self.pas()

	def setVolume(self, direction):
		if not self.volctrl:
			return
		oldvol = self.volctrl.getVolume()
		pas = self.pasTinut(direction)
		if direction > 0:
			self.volctrl.volumeUp(pas, pas)
		else:
			self.volctrl.volumeDown(pas, pas)
		is_muted = self.volctrl.isMuted()
		vol = self.volctrl.getVolume()
		self.volumeDialog.show()
		if is_muted:
			self.volMute() # unmute
		elif not vol:
			self.volMute(False, True) # mute but dont show mute symbol
		if self.volctrl.isMuted():
			self.volumeDialog.setValue(0)
		else:
			self.volumeDialog.setValue(self.volctrl.getVolume())
		self.volSave()
		self.hideVolTimer.start(self.afisareMs(), True)
		self.anuntaVolum()

	def anuntaVolum(self):
		"""VLY0: current volume (0 when muted, like the bar), mute status and bar duration, for listeners; one listener's error does not
		break the volume."""
		if not VolumeControl.ascultatori or not self.volctrl:
			return
		mut = bool(self.volctrl.isMuted())
		nivel = 0 if mut else int(self.volctrl.getVolume())
		ms = self.afisareMs()
		for f in list(VolumeControl.ascultatori):
			try:
				f(nivel, mut, ms)
			except Exception as e:
				print("[VolumeControl] ascultatorul volumului: %s" % e)

	def volHide(self):
		self.volumeDialog.hide()

	def volMute(self, showMuteSymbol=True, force=False):
		if not self.volctrl:
			return
		vol = self.volctrl.getVolume()
		if vol or force:
			self.volctrl.volumeToggleMute()
			if self.volctrl.isMuted():
				if showMuteSymbol:
					self.arataMut()
				self.volumeDialog.setValue(0)
			else:
				self.hideMutTimer.stop()
				self.muteDialog.hide()
				self.volumeDialog.setValue(vol)
			self.mutSave()
			self.anuntaVolum()
