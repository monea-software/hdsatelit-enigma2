# Modified by moneasoftware.com and hdsatelit.com, 2026
from .config import config, ConfigSlider, ConfigSelection, ConfigYesNo, \
	ConfigEnableDisable, ConfigSubsection, ConfigBoolean, ConfigSelectionNumber, ConfigNothing, NoSave, ConfigSubDict
from enigma import eAVSwitch, getDesktop
from .SystemInfo import SystemInfo
from os import path as os_path
import os

# Audio to TV. The u57 driver has only /proc/stb/audio/ac3 and dts for audio, each with "downmix
# passthrough" in *_choices; showiframe reads them when audio starts. The switch appears only when the driver
# list has "downmix", default Yes (downmix), written at every start, so the driver receives a known value
# from the beginning (stereo, which any TV can play). Writing (writeAudioChoice): only a value from the driver's
# *_choices list, without "\n"; a write error is caught and logged. General AC3 / PCM delays are shown only when their files exist
# (missing on u57, so adjustment would have no effect). HDS_PROBA_STB_AUDIO = different folder, only for PC
# tests (emulator), like HDS_PROBA_MOUNTS from Harddisk.py. "Audio
# output" (Components/HdsSunet.py): on Manual, AC3 / DTS downmix rows write as above; on Automatic, HdsSunet
# sets the switches after announcing the TV, and the rows remain settings for Manual (a manual change switches
# output to Manual). Without HdsSunet (missing module), everything works as on Manual.
STB_AUDIO = "/proc/stb/audio/"
AUDIO_CHOICES = {}   # name -> driver list (*_choices), read once, in InitAVSwitch
# nodes that toggleAC3Downmix just wrote: the setting notifier does not write them a second time
AUDIO_WRITTEN_BY_KEY = set()
# name -> last written value: on HiSilicon, switches are not read from the driver (HdsSunet._valoareNod)
AUDIO_SCRIS = {}


def audioRoot():
	return os.environ.get("HDS_PROBA_STB_AUDIO") or STB_AUDIO


def _mesonAudio():
	try:
		from Components import HdsIesireMeson
	except ImportError:
		return None
	return HdsIesireMeson if HdsIesireMeson.audioActiv() else None


def _hdsSunet():
	"""Components.HdsSunet or None (missing or broken module: audio works as on Manual)."""
	try:
		from Components import HdsSunet
		return HdsSunet
	except ImportError:
		return None
	except Exception as err:
		print("[AVSwitch] Components/HdsSunet.py nu se poate incarca: %s" % err)
		return None


def _scrieDinRand(name, element):
	"""AC3 / DTS downmix row notifiers: True when the row value is currently written to the driver (Manual); on
	Automatic, the switch belongs to HdsSunet, and a manual change switches output to Manual, which writes everything."""
	sunet = _hdsSunet()
	if sunet is None:
		return True
	try:
		return sunet.laSchimbareDeMana(name, element)
	except Exception as err:
		print("[AVSwitch] iesirea sunetului: %s" % err)
		return True


def _downmixEfectiv(name, element):
	"""What the switch does now (True = downmix): on Automatic from driver, otherwise row value."""
	sunet = _hdsSunet()
	if sunet is not None:
		try:
			if sunet.automat():
				valoare = sunet.efectiv(name)
				if valoare in ("downmix", "passthrough"):
					return valoare == "downmix"
		except Exception as err:
			print("[AVSwitch] iesirea sunetului: %s" % err)
	return bool(element.value)


def _randDownmix(name):
	"""config.av.downmix_<name> or None (ConfigSubsection gives KeyError, not AttributeError, for a missing name)."""
	try:
		return getattr(config.av, "downmix_" + name)
	except (KeyError, AttributeError):
		return None


def downmixAcum(name):
	"""For screens showing AC3 / DTS downmix (AUDIO screen, bar): True if `name` audio ("ac3", "dts") is currently
	downmixed to stereo in the receiver, False if it leaves unchanged, None without switch. On "Audio output: Automatic",
	the saved row sleeps, so we read what the driver does."""
	element = _randDownmix(name)
	if element is None:
		return None
	return _downmixEfectiv(name, element)


def setDownmix(name, downmix):
	"""AC3 / DTS downmix changed by human from a screen (AUDIO screen, bar): value is set (notifier writes it), "Audio
	output" switches to Manual if it was on Automatic (a single write to driver, with new value) and everything is
	saved. False without switch."""
	element = _randDownmix(name)
	if element is None:
		return False
	element.value = bool(downmix)
	sunet = _hdsSunet()
	if sunet is not None:
		try:
			sunet.treciPeManual()
		except Exception as err:
			print("[AVSwitch] iesirea sunetului: %s" % err)
	element.save()
	return True


def readAudioChoices(name, root=None):
	"""list from /proc/stb/audio/<name>_choices; [] when file is missing or unreadable"""
	if name == "ac3" and _mesonAudio() is not None:
		return ["downmix", "passthrough"]
	try:
		with open(os.path.join(root or audioRoot(), name + "_choices")) as f:
			return f.read().split()
	except (IOError, OSError):
		return []


def writeAudioChoice(name, value, root=None):
	"""writes `value` to /proc/stb/audio/<name> only if it is in the driver list; True if write succeeded"""
	choices = AUDIO_CHOICES.get(name) or []
	if value not in choices:
		print("[AVSwitch] %s: %s is not in %s_choices (%s), nothing written" % (name, value, name, " ".join(choices)))
		return False
	if name in AUDIO_TINUT and value != "downmix":
		AUDIO_TINUT[name] = value
		print("[AVSwitch] %s: %s waits until the dubbing ends (stereo now)" % (name, value))
		return True
	path = os.path.join(root or audioRoot(), name)
	try:
		meson = _mesonAudio() if name == "ac3" else None
		if meson is not None:
			if not meson.audioScrie(value):
				return False
		else:
			with open(path, "w") as f:
				f.write(value)
	except (IOError, OSError) as err:
		print("[AVSwitch] writing %s to %s failed: %s" % (value, path, err))
		return False
	AUDIO_SCRIS[name] = value
	print("[AVSwitch] %s = %s" % (path, value))
	if name == "ac3":
		# equalizer takes AC-3 / E-AC-3 audio only when it does not leave unchanged to the amplifier (HdsEgalizator)
		try:
			from Components import HdsEgalizator
			HdsEgalizator.laComutatorAc3()
		except Exception as err:
			print("[AVSwitch] egalizatorul la comutatorul ac3: %s" % err)
	return True


# PRP2112A: while the dubbing is on (HdsDublaj.legaIesirea), the switches stay on downmix: with Dolby or DTS sent as they are
# the voice of the receiver does not reach the TV. What the settings ask meanwhile is kept here and written at the end.
# The caller does it only between two services: a write during playback can leave the driver without sound.
AUDIO_TINUT = {}


def tineStereo(da, root=None):
	"""hold every switch that has "downmix" on it (da=True), or give it back to the settings; True when a switch changed"""
	schimbat = False
	if da:
		for name in ("ac3", "ac3plus", "dts", "aac"):
			if name in AUDIO_TINUT:
				continue
			choices = AUDIO_CHOICES.get(name) or readAudioChoices(name, root)
			if "downmix" not in choices:
				continue
			try:
				with open(os.path.join(root or audioRoot(), name)) as f:
					acum = f.read().strip()
			except (IOError, OSError):
				acum = ""
			acum = acum if acum in choices else AUDIO_SCRIS.get(name)
			if acum is None or acum == "downmix":
				if acum and name in AUDIO_CHOICES:
					AUDIO_TINUT[name] = acum		# a change of the setting to "unchanged" waits too
				continue
			if name not in AUDIO_CHOICES:
				AUDIO_CHOICES[name] = choices
			if writeAudioChoice(name, "downmix", root):
				AUDIO_TINUT[name] = acum
				schimbat = True
		return schimbat
	tinute = dict(AUDIO_TINUT)
	AUDIO_TINUT.clear()
	for name, value in tinute.items():
		# the setting as it is now (it may have changed meanwhile), else what was there
		element = {"ac3": "downmix_ac3", "dts": "downmix_dts"}.get(name)
		sunet = _hdsSunet()
		try:
			automat = sunet is not None and sunet.automat()
		except Exception:
			automat = False
		if element and not automat:
			try:
				value = "downmix" if getattr(config.av, element).value else "passthrough"
			except (AttributeError, KeyError):
				pass
		if value and value != "downmix" and writeAudioChoice(name, value, root):
			schimbat = True
	if tinute:
		try:
			sunet = _hdsSunet()
			if sunet is not None and sunet.automat():
				sunet.aplica(fortat=True)
		except Exception as err:
			print("[AVSwitch] iesirea sunetului: %s" % err)
	return schimbat


def toggleAC3Downmix():
	"""AUDIO key held: toggles AC3 downmix; it is also saved,
	like the row in the AUDIO key screen. Returns the new value (True = downmix) or None when the receiver lacks the
	switch or driver write failed (first write, then change setting; otherwise
	the bar message announces a change the driver didn't receive, and the saved setting no longer tells the truth).
	A single write to /proc/stb/audio/ac3 per press: setting change no longer goes through the InitAVSwitch
	notifier (previously the same value was written twice, and showiframe can react to each write). On "Audio
	output: Automatic", it toggles relative to what the driver does now, and output switches to Manual (key is a
	manual choice)."""
	if not SystemInfo.get("CanDownmixAC3"):
		return None
	element = config.av.downmix_ac3
	downmix = not _downmixEfectiv("ac3", element)
	if not writeAudioChoice("ac3", downmix and "downmix" or "passthrough"):
		return None
	AUDIO_WRITTEN_BY_KEY.add("ac3")
	try:
		element.value = downmix
	finally:
		AUDIO_WRITTEN_BY_KEY.discard("ac3")
	element.save()
	sunet = _hdsSunet()
	if sunet is not None:
		try:
			sunet.treciPeManual()
		except Exception as err:
			print("[AVSwitch] iesirea sunetului: %s" % err)
	return downmix

class AVSwitch:
	def readAvailableModes(self):
		"""Driver modes, as a list of names; empty list if unreadable."""
		try:
			with open("/proc/stb/video/videomode_choices") as f:
				return f.read().split()
		except OSError:
			return []

	def setInput(self, input):
		INPUT = { "ENCODER": 0, "SCART": 1, "AUX": 2 }
		eAVSwitch.getInstance().setInput(INPUT[input])

	def setColorFormat(self, value):
		eAVSwitch.getInstance().setColorFormat(value)

	def setAspectRatio(self, value):
		eAVSwitch.getInstance().setAspectRatio(value)

	def setSystem(self, value):
		eAVSwitch.getInstance().setVideomode(value)

	def getOutputAspect(self):
		valstr = config.av.aspectratio.value
		if valstr in ("4_3_letterbox", "4_3_panscan"): # 4:3
			return (4,3)
		elif valstr == "16_9": # auto ... 4:3 or 16:9
			try:
				aspect_str = open("/proc/stb/vmpeg/0/aspect", "r").read()
				if aspect_str == "1": # 4:3
					return (4,3)
			except IOError:
				pass
		elif valstr in ("16_9_always", "16_9_letterbox"): # 16:9
			pass
		elif valstr in ("16_10_letterbox", "16_10_panscan"): # 16:10
			return (16,10)
		return (16,9)

	def getFramebufferScale(self):
		aspect = self.getOutputAspect()
		fb_size = getDesktop(0).size()
		return (aspect[0] * fb_size.height(), aspect[1] * fb_size.width())

	def getAspectRatioSetting(self):
		valstr = config.av.aspectratio.value
		if valstr == "4_3_letterbox":
			val = 0
		elif valstr == "4_3_panscan":
			val = 1
		elif valstr == "16_9":
			val = 2
		elif valstr == "16_9_always":
			val = 3
		elif valstr == "16_10_letterbox":
			val = 4
		elif valstr == "16_10_panscan":
			val = 5
		elif valstr == "16_9_letterbox":
			val = 6
		return val

	def setAspectWSS(self, aspect=None):
		if not config.av.wss.value:
			value = 2 # auto(4:3_off)
		else:
			value = 1 # auto
		eAVSwitch.getInstance().setWSS(value)

	# HDSatelit: automatic resolution switcher of other images requests these two names on the AVSwitch object (iAVSwitch).
	# List and change go through Plugins/SystemPlugins/Videomode (modes given by VideoOutput, temporary change, not saved).
	def getModeList(self, port):
		"""[(resolution, [frequencies])] for the given output; [] when unobtainable"""
		try:
			from Plugins.SystemPlugins.Videomode.VideoHardware import video_hw
			return video_hw.getModeList(port)
		except Exception as e:
			print("[AVSwitch] getModeList: %r" % (e,))
			return []

	def setMode(self, port, mode, rate, force=None):
		"""temporarily changes resolution and frequency; False for a choice the image does not have"""
		try:
			from Plugins.SystemPlugins.Videomode.VideoHardware import video_hw
			return video_hw.setMode(port, mode, rate)
		except Exception as e:
			print("[AVSwitch] setMode: %r" % (e,))
			return False

	# HDSatelit: frequency table and name next to it from OE-Alliance, read by plugins before setMode (RetroGaming:
	# avSwitch.rates[resolution]["60Hz"] before starting RetroArch). Also from Videomode (VideoHardware), from the
	# same list as getModeList and setMode: what rates shows, setMode receives. Empty when unobtainable.
	@property
	def rates(self):
		"""{resolution: {"50Hz": {50: driver mode}, ...}}; {} when unobtainable"""
		return _videoHw("rates", {})

	@property
	def modes(self):
		"""{"HDMI": [resolutions]}; {} when unobtainable"""
		return _videoHw("modes", {})

	@property
	def widescreenModes(self):
		"""widescreen resolutions (excluding 576/480)"""
		return _videoHw("widescreen_modes", ())

	# same table under the name from Videomode (VideoHardware), requested by plugins looking for it on the AVSwitch object
	widescreen_modes = widescreenModes

	def isModeAvailable(self, port, mode, rate, availableModes=None):
		return bool(_videoHw("isModeAvailable", False, port, mode, rate))

	def isWidescreenMode(self, port, mode):
		return bool(_videoHw("isWidescreenMode", False, port, mode))

	def getPortList(self):
		return _videoHw("getPortList", [])


def _videoHw(nume, gol, *argumente):
	"""`nume` name of video_hw (called with `argumente` when it is a function); `gol` when Videomode is missing or crashes"""
	try:
		from Plugins.SystemPlugins.Videomode.VideoHardware import video_hw
		valoare = getattr(video_hw, nume)
		return valoare(*argumente) if callable(valoare) else valoare
	except Exception as e:
		print("[AVSwitch] %s: %r" % (nume, e))
		return gol

def InitAVSwitch():
	config.av = ConfigSubsection()
	# Dictionary requested on load; empty, without notifiers and without video mode changes.
	config.av.videorate = ConfigSubDict()
	config.av.yuvenabled = ConfigBoolean(default=False)
	colorformat_choices = {"cvbs": _("CVBS"), "rgb": _("RGB"), "svideo": _("S-Video")}
	
	# when YUV is not enabled, don't let the user select it
	if config.av.yuvenabled.value:
		colorformat_choices["yuv"] = _("YPbPr")

	config.av.colorformat = ConfigSelection(choices=colorformat_choices, default="rgb")
	# default 16:9 (widescreen TV), not 4:3 Letterbox (with 4:3 /proc/stb/video/aspect remained 4:3 on a widescreen TV).
	# "16_9_always" writes aspect "16:9" and policy "panscan" (lib/driver/avswitch.cpp); on these HiSilicon drivers
	# "panscan" shows 4:3 broadcasts with black side bars, undistorted (driver inverts names: panscan actually does
	# pillarbox), and "letterbox" would crop them top and bottom. "16_9" would write aspect "any", untested on HiSilicon. A user-saved choice
	# remains (4:3 Letterbox, the former default, was not saved, so it does not exist in settings).
	config.av.aspectratio = ConfigSelection(choices={
			"4_3_letterbox": _("4:3 Letterbox"),
			"4_3_panscan": _("4:3 PanScan"), 
			"16_9": _("16:9"), 
			"16_9_always": _("16:9 always"),
			"16_10_letterbox": _("16:10 Letterbox"),
			"16_10_panscan": _("16:10 PanScan"), 
			"16_9_letterbox": _("16:9 Letterbox")},
			default = "16_9_always")

	config.av.aspect = ConfigSelection(choices={
			"4_3": _("4:3"),
			"16_9": _("16:9"), 
			"16_10": _("16:10"),
			"auto": _("Automatic")},
			default = "auto")
	config.av.policy_169 = ConfigSelection(choices={
				# TRANSLATORS: (aspect ratio policy: black bars on top/bottom) in doubt, keep english term.
			"letterbox": _("Letterbox"), 
				# TRANSLATORS: (aspect ratio policy: cropped content on left/right) in doubt, keep english term
			"panscan": _("Pan&Scan"),  
				# TRANSLATORS: (aspect ratio policy: display as fullscreen, even if this breaks the aspect)
			"scale": _("Just Scale")},
			default = "letterbox")
	config.av.policy_43 = ConfigSelection(choices={
				# TRANSLATORS: (aspect ratio policy: black bars on left/right) in doubt, keep english term.
			"pillarbox": _("Pillarbox"), 
				# TRANSLATORS: (aspect ratio policy: cropped content on left/right) in doubt, keep english term
			"panscan": _("Pan&Scan"),  
				# TRANSLATORS: (aspect ratio policy: display as fullscreen, with stretching the left/right)
			"nonlinear": _("Nonlinear"),  
				# TRANSLATORS: (aspect ratio policy: display as fullscreen, even if this breaks the aspect)
			"scale": _("Just Scale")},
			default = "pillarbox")
	config.av.tvsystem = ConfigSelection(choices = {"pal": _("PAL"), "ntsc": _("NTSC"), "multinorm": _("multinorm")}, default="pal")
	config.av.wss = ConfigEnableDisable(default = True)
	config.av.defaultac3 = ConfigYesNo(default = False)
	config.av.generalAC3delay = ConfigSelectionNumber(-1000, 1000, 5, default = 0)
	config.av.generalPCMdelay = ConfigSelectionNumber(-1000, 1000, 5, default = 0)
	config.av.vcrswitch = ConfigEnableDisable(default = False)

	iAVSwitch = AVSwitch()

	def setColorFormat(configElement):
		map = {"cvbs": 0, "rgb": 1, "svideo": 2, "yuv": 3}
		iAVSwitch.setColorFormat(map[configElement.value])

	def setAspectRatio(configElement):
		map = {"4_3_letterbox": 0, "4_3_panscan": 1, "16_9": 2, "16_9_always": 3, "16_10_letterbox": 4, "16_10_panscan": 5, "16_9_letterbox" : 6}
		iAVSwitch.setAspectRatio(map[configElement.value])

	def setSystem(configElement):
		map = {"pal": 0, "ntsc": 1, "multinorm" : 2}
		iAVSwitch.setSystem(map[configElement.value])

	def setWSS(configElement):
		iAVSwitch.setAspectWSS()

	# this will call the "setup-val" initial
	config.av.colorformat.addNotifier(setColorFormat)
	config.av.aspectratio.addNotifier(setAspectRatio)
	# HD drivers list their modes; writing "pal" there at every start would force 576i50 (Video setup handles them)
	if not os_path.exists("/proc/stb/video/videomode_choices"):
		config.av.tvsystem.addNotifier(setSystem)
	# rows in A/V Settings that cannot change anything on this receiver are hidden (data/setup.xml, requires=):
	# "TV System" when the driver lists its modes (the above notifier is not set), "Color Format" without
	# /proc/stb/avs/0/colorformat (lib/driver/avswitch.cpp writes only there; on u57 all /proc/stb/avs is missing).
	# WSS remains: /proc/stb/denc/0/wss exists for analog output (CVBS).
	SystemInfo["HdsSistemTv"] = not os_path.exists("/proc/stb/video/videomode_choices")
	SystemInfo["HdsFormatCuloareAnalog"] = os_path.exists("/proc/stb/avs/0/colorformat")
	config.av.wss.addNotifier(setWSS)

	iAVSwitch.setInput("ENCODER") # init on startup
	SystemInfo["ScartSwitch"] = eAVSwitch.getInstance().haveScartSwitch()

	# audio (see comment at the beginning of the file); SystemInfo keys always exist, True or False
	root = audioRoot()
	meson = _mesonAudio()
	SystemInfo["HdsSunetMeson"] = meson is not None
	if meson is not None:
		meson.initAudioConfig()
	for name in ("ac3", "dts"):
		AUDIO_CHOICES[name] = readAudioChoices(name, root)

	# "Sound output" occurs before AC3 / DTS rows: their notifiers read it at the very first call
	# (on Auto, the row value is not written at boot; HdsSunet.porneste writes it once)
	sunet = _hdsSunet()
	if sunet is not None:
		try:
			sunet.initConfig()
		except Exception as err:
			print("[AVSwitch] iesirea sunetului: %s" % err)
			sunet = None

	can_downmix = "downmix" in AUDIO_CHOICES["ac3"]
	SystemInfo["CanDownmixAC3"] = can_downmix
	if can_downmix:
		def setAC3Downmix(configElement):
			if "ac3" in AUDIO_WRITTEN_BY_KEY:
				return      # Held AUDIO key has already written the value (toggleAC3Downmix)
			if _scrieDinRand("ac3", configElement):
				writeAudioChoice("ac3", configElement.value and "downmix" or "passthrough")
		config.av.downmix_ac3 = ConfigYesNo(default = True)
		config.av.downmix_ac3.addNotifier(setAC3Downmix)

	# DTS: on receiver /proc/stb/audio/dts remained empty under HDSatelit; the test TV does not support DTS, so the default
	# (downmix, stereo) is the only one with sound there
	can_downmix_dts = "downmix" in AUDIO_CHOICES["dts"]
	SystemInfo["CanDownmixDTS"] = can_downmix_dts
	if can_downmix_dts:
		def setDTSDownmix(configElement):
			if _scrieDinRand("dts", configElement):
				writeAudioChoice("dts", configElement.value and "downmix" or "passthrough")
		config.av.downmix_dts = ConfigYesNo(default = True)
		config.av.downmix_dts.addNotifier(setDTSDownmix)

	if sunet is not None:
		try:
			sunet.porneste()
		except Exception as err:
			print("[AVSwitch] iesirea sunetului: %s" % err)

	# Volume and sound delay (Components/HdsSetariSunet.py): volume step, per-channel volume, automatic volume
	# control (AVC), and HDMI/optical delay via the sound card; after sound output, whose changes it listens to
	try:
		from Components import HdsSetariSunet
		HdsSetariSunet.initConfig()
		HdsSetariSunet.porneste()
	except Exception as err:
		print("[AVSwitch] volumul si intarzierea sunetului: %s" % err)

	# General delays are written from C++ (lib/dvb/decoder.cpp, setHwAC3Delay / setHwPCMDelay) at channel boot
	SystemInfo["CanAC3Delay"] = os_path.exists(os.path.join(root, "audio_delay_bitstream"))
	SystemInfo["CanPCMDelay"] = os_path.exists(os.path.join(root, "audio_delay_pcm"))

	try:
		can_osd_alpha = open("/proc/stb/video/alpha", "r") and True or False
	except:
		can_osd_alpha = False

	SystemInfo["CanChangeOsdAlpha"] = can_osd_alpha

	def setAlpha(config):
		# LNX3112A: readable and not writable on a computer with a kernel module that makes /proc/stb: the refusal stopped the program at start
		try:
			with open("/proc/stb/video/alpha", "w") as f:
				f.write(str(config.value))
		except OSError as e:
			print("[AVSwitch] alpha: %s" % e)

	if can_osd_alpha:
		config.av.osd_alpha = ConfigSlider(default=255, limits=(0,255))
		config.av.osd_alpha.addNotifier(setAlpha)

	# HDSatelit: config.av.scaler_sharpness was already written below, fully functional
	# (REAL verified on physical receiver: /proc/stb/vmpeg/0/pep_scaler_sharpness exists on u57),
	# but had no "requires" in SystemInfo, so setup.xml could not show it to the user -- dead code,
	# Repaired here, at the flag source.
	SystemInfo["CanScalerSharpness"] = os_path.exists("/proc/stb/vmpeg/0/pep_scaler_sharpness")
	if os_path.exists("/proc/stb/vmpeg/0/pep_scaler_sharpness"):
		def setScaler_sharpness(config):
			myval = int(config.value)
			try:
				print("--> setting scaler_sharpness to: %0.8X" % myval)
				open("/proc/stb/vmpeg/0/pep_scaler_sharpness", "w").write("%0.8X" % myval)
				open("/proc/stb/vmpeg/0/pep_apply", "w").write("1")
			except IOError:
				print("couldn't write pep_scaler_sharpness")

		config.av.scaler_sharpness = ConfigSlider(default=13, limits=(0,26))
		config.av.scaler_sharpness.addNotifier(setScaler_sharpness)
	else:
		config.av.scaler_sharpness = NoSave(ConfigNothing())

# Name required by plugins
iAVSwitch = AVSwitch()
avSwitch = iAVSwitch
