# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Video output on Dreambox One and Dreambox Two (Amlogic S922X, meson64 family; MES0412A, 04.12.2026).

The Dream driver on these receivers does not use /proc/stb/video (videomode, videomode_choices, videomode_preferred):
HDMI output is changed via /sys/class/display/mode, with names like "1080p50hz", and modes the TV takes are read from
/sys/class/amhdmitx/amhdmitx0/disp_cap (the preferred one with "*"). Components/VideoOutput.py reads and writes
only /proc/stb/video/<name>; those names are translated here, so that screens (Settings > Video, startup wizard,
channel-based switching) remain unchanged. After a mode change, the video layer is set again to full screen
(/sys/class/video/axis, in the pixels of the new mode). On other receivers active() is False and nothing changes.

Image aspect ratio (4:3 / 16:9) is set by lib/driver/avswitch.cpp in /sys/class/video/screen_mode, and the video window
from menus by lib/gui/evideo.cpp, in /sys/class/video/axis and axis_pip.
"""
import os
import json

DISPLAY_MODE = "/sys/class/display/mode"
DISP_CAP = "/sys/class/amhdmitx/amhdmitx0/disp_cap"
AXA = "/sys/class/video/axis"
VIDEO = "/sys/class/video/"
HPD = "/sys/class/amhdmitx/amhdmitx0/hpd_state"
PROC_VIDEO = "/proc/stb/video/"
PHY = "/sys/class/amhdmitx/amhdmitx0/phy"
STANDBY = "/tmp/hds-meson-hdmi.json"
DIGITAL_RAW = "/sys/class/audiodsp/digital_raw"
# a mode without frequency in the name has this frequency (as in VideoOutput.IMPLIED_RATES): 1080p = 1080p 60 Hz
IMPLICIT = {"2160": "60", "1080": "60", "720": "60", "576": "50", "480": "60"}
# Amlogic output modes on Two/One, in image names (fixed list: driver has no file with them)
MODURI = ("480i", "576i", "480p", "576p", "720p50", "720p", "1080i50", "1080i", "1080p24", "1080p25", "1080p30",
	"1080p50", "1080p", "2160p24", "2160p25", "2160p30", "2160p50", "2160p")
NUMITE = {"pal": "576i50hz", "ntsc": "480i60hz"}
MARIMI = {"480": (720, 480), "576": (720, 576), "720": (1280, 720), "1080": (1920, 1080), "2160": (3840, 2160)}


def activ(radacina=""):
	"""True on a receiver with Amlogic output (/sys/class/display/mode) and no /proc/stb/video/videomode"""
	return os.path.exists(radacina + DISPLAY_MODE) and not os.path.exists(radacina + PROC_VIDEO + "videomode")


def audioRadacina():
	return os.environ.get("HDS_PROBA_MESON") or ""


def audioActiv():
	radacina = audioRadacina()
	return activ(radacina) and os.path.exists(radacina + DIGITAL_RAW)


def audioCiteste():
	valoare = (_citeste(audioRadacina() + DIGITAL_RAW) or "").strip()
	return "downmix" if valoare == "0" else ("passthrough" if valoare in ("1", "2") else None)


def audioScrie(valoare):
	if not audioActiv() or valoare not in ("downmix", "passthrough"):
		return False
	return _scrie(audioRadacina() + DIGITAL_RAW, "0" if valoare == "downmix" else "1")


def initAudioConfig():
	"""Keys read by the audio service from settings, applied after saving settings."""
	from Components.config import config, ConfigSelection
	from Components.SystemInfo import SystemInfo
	SystemInfo["HdsSunetMeson"] = audioActiv()
	if not SystemInfo["HdsSunetMeson"]:
		return
	for cheie, implicit, valori in (
		("transcodeac3plus", "force_ac3", ("downmix", "passthrough", "force_ac3")),
		("dtshd", "downmix", ("downmix", "passthrough")),
		("truehd", "downmix", ("downmix", "passthrough")),
		("ac4", "hdmi_best", ("downmix", "hdmi_best")),
		("transcodeaac", "off", ("off", "force_ac3"))):
		if cheie not in config.av.dict():
			etichete = {"downmix": _("Stereo"), "passthrough": _("Neschimbat"),
				"force_ac3": _("Recodat în AC3"), "hdmi_best": _("După televizor"), "off": _("Oprit")}
			setattr(config.av, cheie, ConfigSelection(default=implicit, choices=[(v, etichete[v]) for v in valori]))


def _desparte(mod):
	"""("1080", "p", "50") from "1080p50" or "1080p50hz"; None for other names"""
	mod = (mod or "").strip().lower()
	if mod.endswith("hz"):
		mod = mod[:-2]
	i = 0
	while i < len(mod) and mod[i].isdigit():
		i += 1
	if not i or i >= len(mod) or mod[i] not in "ip":
		return None
	rezolutie, scanare, frecventa = mod[:i], mod[i], mod[i + 1:]
	if frecventa and not frecventa.isdigit():
		return None
	return rezolutie, scanare, frecventa


def laNoi(mod):
	"""driver name -> image name: "1080p50hz" -> "1080p50", "1080p60hz" -> "1080p", "576i50hz" -> "576i";
	None for what is not our mode (smpte, "null" = output off)"""
	parti = _desparte(mod)
	if not parti:
		return None
	rezolutie, scanare, frecventa = parti
	if rezolutie not in IMPLICIT:
		return None
	if not frecventa or frecventa == IMPLICIT[rezolutie]:
		return rezolutie + scanare
	return rezolutie + scanare + frecventa


def laDriver(mod):
	"""image name -> driver name: "1080p50" -> "1080p50hz", "1080p" -> "1080p60hz", "pal" -> "576i50hz";
	None for an unknown name"""
	if mod in NUMITE:
		return NUMITE[mod]
	parti = _desparte(mod)
	if not parti:
		return None
	rezolutie, scanare, frecventa = parti
	if rezolutie not in IMPLICIT:
		return None
	return "%s%s%shz" % (rezolutie, scanare, frecventa or IMPLICIT[rezolutie])


def _citeste(cale):
	try:
		with open(cale) as f:
			return f.read()
	except (IOError, OSError):
		return None


def _scrie(cale, text):
	try:
		with open(cale, "w") as f:
			f.write(text)
		return True
	except (IOError, OSError) as err:
		print("[HdsIesireMeson] scrierea %s in %s a cazut: %s" % (text, cale, err))
		return False


def dezactivareVideo(radacina=""):
	return (_citeste(radacina + VIDEO + "disable_video") or "").strip()


def verificaStratVideo(initial, radacina=""):
	"""Inspect VD1 after two advancing DVB samples. Never change HDMI, PiP or zap policy."""
	def citeste(cale):
		return (_citeste(radacina + cale) or "").strip() or "?"

	mod = citeste(DISPLAY_MODE)
	hpd = citeste(HPD)
	iesire = citeste(VIDEO + "video_global_output")
	latime = citeste(VIDEO + "frame_width")
	inaltime = citeste(VIDEO + "frame_height")
	axa = citeste(AXA)
	politica = citeste(VIDEO + "blackout_policy")
	stare = dezactivareVideo(radacina)
	text = "VD1 disable_video=%s initial=%s global=%s cadre=%sx%s axis=%s blackout=%s mod=%s hpd=%s" % (
		stare or "?", initial or "?", iesire, latime, inaltime, axa, politica, mod, hpd)
	# 2 normally clears on the first new frame. Never cancel it during a transition.
	if (stare != initial or stare not in ("1", "2") or iesire != "1" or hpd != "1"
			or not laNoi(mod) or iesirePornita(radacina) is not True
			or not (latime.isdecimal() and inaltime.isdecimal() and int(latime) and int(inaltime))):
		return False, text
	if dezactivareVideo(radacina) != stare:
		return False, text + " tranzitie"
	scris = _scrie(radacina + VIDEO + "disable_video", "0")
	dupa = dezactivareVideo(radacina)
	return True, text + " scris=%d dupa=%s" % (scris, dupa or "?")


def _stareStandby(radacina):
	try:
		with open(radacina + STANDBY) as stream:
			stare = json.load(stream)
		if stare.get("nod") == PHY and stare.get("valoare") in ("0", "1"):
			return stare
		if stare.get("nod") == DISPLAY_MODE and laDriver(stare.get("valoare")):
			return stare
	except (IOError, OSError, ValueError, TypeError, AttributeError):
		pass
	return None


def _salveazaStandby(stare, radacina):
	cale = radacina + STANDBY
	try:
		with open(cale + ".nou", "w") as stream:
			json.dump(stare, stream)
		os.replace(cale + ".nou", cale)
		return True
	except (IOError, OSError):
		return False


def iesirePornita(radacina=""):
	if not activ(radacina):
		return None
	phy = _citeste(radacina + PHY)
	if phy is not None and phy.strip() in ("0", "1"):
		return phy.strip() == "1"
	mod = (_citeste(radacina + DISPLAY_MODE) or "").strip()
	return False if mod == "null" else (True if laDriver(mod) else None)


def opreste(radacina=""):
	"""Preserves state across GUI restart; PHY does not stop the decoder's internal clock."""
	if not activ(radacina):
		return False
	stare = _stareStandby(radacina)
	if stare is None or iesirePornita(radacina) is True:
		nod = PHY if os.path.exists(radacina + PHY) else DISPLAY_MODE
		valoare = (_citeste(radacina + nod) or "").strip()
		if (nod == PHY and valoare not in ("0", "1")) or (nod == DISPLAY_MODE and not laDriver(valoare)):
			return False
		stare = {"nod": nod, "valoare": valoare}
		if not _salveazaStandby(stare, radacina):
			return False
	return _scrie(radacina + stare["nod"], "0" if stare["nod"] == PHY else "null")


def porneste(radacina=""):
	if not activ(radacina):
		return False
	stare = _stareStandby(radacina)
	if stare is None:
		return False
	# A newer configuration has already reignited the output; we do not restore the old mode over it.
	if iesirePornita(radacina) is True:
		try:
			os.remove(radacina + STANDBY)
			return True
		except OSError:
			return False
	if not _scrie(radacina + stare["nod"], stare["valoare"]):
		return False
	try:
		os.remove(radacina + STANDBY)
	except OSError:
		return False
	return True


def moduriTelevizor(radacina=""):
	"""modes the TV takes (disp_cap), in image names, the preferred ("*") one first; [] without TV"""
	text = _citeste(radacina + DISP_CAP) or ""
	moduri = []
	preferat = None
	for rand in text.split():
		mod = laNoi(rand.replace("*", ""))
		if not mod or mod not in MODURI or mod in moduri:
			continue
		if "*" in rand and preferat is None:
			preferat = mod
		moduri.append(mod)
	if preferat:
		moduri.remove(preferat)
		moduri.insert(0, preferat)
	return moduri


def citeste(nume, radacina=""):
	"""text that VideoOutput would read from /proc/stb/video/<name>; None for a file that does not exist here"""
	if nume in ("zapmode", "zapmode_choices"):
		valoare = (_citeste(radacina + "/sys/class/video/blackout_policy") or "").strip()
		if valoare not in ("0", "1"):
			return None
		return "mute hold" if nume.endswith("_choices") else ("mute" if valoare == "1" else "hold")
	if nume == "videomode":
		return laNoi(_citeste(radacina + DISPLAY_MODE))
	if nume == "videomode_choices":
		return " ".join(MODURI)
	if nume in ("videomode_preferred", "videomode_edid"):
		moduri = moduriTelevizor(radacina)
		return " ".join(moduri) if moduri else None
	return None


def stergeSiglaPornire(radacina=""):
	"""On first screen, release frame retained by showiframe on Meson DRM."""
	if not os.path.exists(radacina + "/usr/sbin/gtx-hdmimode"):
		return False
	if (_citeste(radacina + "/sys/class/graphics/fb0/name") or "").strip() != "mesondrmfb":
		return False
	# VIDEO_DISABLE_FORNEXT (2): driver reactivates plane on first new frame
	# and keeps playback already active. With 1 would block next channel too.
	nod = radacina + "/sys/class/video/disable_video"
	return os.path.exists(nod) and _scrie(nod, "2")


def _modHK1(mod, radacina):
	# Vout may already indicate 1080p with CRTC stopped. Start KMS after Enigma2
	# configured fb0. On HK1 mesondrmfb skips first plane after set_par.
	import subprocess
	hdmi = radacina + "/sys/class/drm/card0-HDMI-A-1/enabled"
	blank = radacina + "/sys/class/graphics/fb0/blank"

	def aplica(argument):
		try:
			subprocess.run([radacina + "/usr/sbin/gtx-hdmimode", argument], check=True, timeout=5)
			return True
		except (OSError, subprocess.SubprocessError) as err:
			print("[HdsIesireMeson] HDMI %s: %s" % (argument, err))
			return False

	pornire = (_citeste(hdmi) or "").strip() != "enabled"
	if pornire:
		# Retain image on mode chosen from EDID even if saved one is rejected.
		if not aplica("--start") or not _scrie(blank, "0"):
			return False
		if (_citeste(hdmi) or "").strip() != "enabled":
			return False
	# On interface restart mode may already be good, but fb0 has changed.
	if (_citeste(radacina + DISPLAY_MODE) or "").strip() == mod:
		return pornire or _scrie(blank, "0")
	return aplica(mod) and _scrie(blank, "0")


def _ecranIntreg(mod, radacina):
	"""video layer to the full screen of the mode that is on HDMI"""
	latime, inaltime = MARIMI.get(_desparte(mod)[0], (1920, 1080))
	_scrie(radacina + AXA, "0 0 %d %d" % (latime - 1, inaltime - 1))


def scrie(nume, valoare, radacina=""):
	"""VideoOutput to write to /proc/stb/video/<name>; True when reached the driver"""
	if nume == "zapmode":
		scris = {"mute": "1", "hold": "0"}.get(valoare)
		if scris is not None:
			if citeste("zapmode", radacina) is not None:
				return _scrie(radacina + "/sys/class/video/blackout_policy", scris)
		return False
	if nume != "videomode":
		print("[HdsIesireMeson] %s nu exista pe acest receptor, nescris" % nume)
		return False
	mod = laDriver(valoare)
	if not mod:
		print("[HdsIesireMeson] modul %s nu se cunoaste, nescris" % valoare)
		return False
	stare = _stareStandby(radacina)
	if stare and stare["nod"] == DISPLAY_MODE and iesirePornita(radacina) is False:
		# A resolution change in standby will be applied on wake-up, without re-triggering HDMI now.
		return _salveazaStandby({"nod": DISPLAY_MODE, "valoare": mod}, radacina)
	boards = (_citeste(radacina + "/proc/device-tree/compatible") or "").split("\0")
	# K5 also skips the first fb0 pan after set_par. Keep sysfs on images without KMS.
	kms = all(os.path.exists(radacina + node) for node in (
		"/usr/sbin/gtx-hdmimode", "/sys/class/drm/card0-HDMI-A-1/enabled", "/sys/class/graphics/fb0/blank"))
	if "hk1,hk1box" in boards or kms and ("mecool,mecoolk5" in boards or "starnet,twin4000" in boards):
		if not _modHK1(mod, radacina):
			return False
	else:
		if not _scrie(radacina + DISPLAY_MODE, mod):
			return False
		# COR1 (STARNET Twin 4000, 23.12.2026): the GTX kernel takes the write without an error, keeps the old mode and says "echo
		# /sys/class/display/mode is disabled" only in its log; with the video layer already at 4K the TV showed a quarter of the picture
		acum = (_citeste(radacina + DISPLAY_MODE) or "").strip()
		if laNoi(acum) and acum != mod and not (kms and _modHK1(mod, radacina)):
			_ecranIntreg(acum, radacina)
			print("[HdsIesireMeson] iesirea video a ramas %s, ceruta %s" % (acum, mod))
			return False
	_ecranIntreg(mod, radacina)
	print("[HdsIesireMeson] iesirea video %s (%s)" % (valoare, mod))
	return True
