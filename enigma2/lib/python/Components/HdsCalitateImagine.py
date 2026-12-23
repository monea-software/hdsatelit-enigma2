# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCalitateImagine.py: "Picture quality" and "HDR output". A single logic for the TV screen
# (Screens/HdsCalitateImagine.py), web page (HdsWebControl/calitate_imagine_web.py) and PC tests.
#
# BOARD QUALITY BLOCK (HiSilicon, /proc/msp/pq; the same commands through /dev/hi_pq on boards without that file,
# HdsProfilCuloare.DriverNod). The driver receives text commands, one per write, and shows the
# status on read. Commands used here, only from the whitelist (comandaPermisa):
#   bright|contrast|hue|satu <0..100> colors (brightness, contrast, hue, saturation); 50 = factory; also changes the
#                                                graphic layer, i.e., the menus too
#   sharp|tnr|snr|db|dm|dci|acm <0..100> strength of a module (dci = adaptive contrast, acm = colors)
#   sharp|tnr|snr|db|dm|dci|acm enable|disable module on or off (the choice applies to all channels)
#   sharp|tnr|snr|db|dci|acm demoon|demooff, all demooff, demomode fixr|fixl half-screen comparison The second
# word that is not enable, disable, demoon or demooff is read by the driver as a number ("tnr off" sets strength 0),
# and the write returns success even for a rejected command: hence the whitelist and reading back after writing.
# The driver keeps nothing across a reboot (starts with 50 and modules on), and strengths are the same for all
# channels: profiles are written at every profile change (difference from what is in the driver). The board chooses
# by itself, based on source width, which modules work: on SD all; on HD blocks, contours and frame noise remain
# off no matter how much you turn them on; on 4K temporal noise is unproven. A module turned off by the board
# reads "off" even if the choice is "on": reading back compares on/off only for modules the board allows.
#
# PROFILES: channel class by video width (<= 720 SD, <= 1920 HD, larger 4K, same thresholds as the driver) x type of
# image sent to TV (SDR, HDR10, HLG: chosen HDR output, and at "Auto" the channel gamut). The profile is chosen at
# evVideoSizeChanged and evVideoGammaChanged (gamut comes shortly after) and is written only when it changes. Without
# image (radio) nothing is written. With "Settings by channel" on No, factory values are written.
#
# COLOR PROFILE (Components/HdsProfilCuloare.py): Standard = the receiver as from the factory, Mild / Improved = our own
# profile on top of its table, on SDR channels, with "Settings by channel" on. It adds to the profile values above, does
# not replace them.
#
# HDR OUTPUT (/proc/stb/video/hdmi_hdrtype): the platform program reads the text at every channel startup (auto
# = by channel, hdr10, hlg, none = SDR; empty or other text = SDR). It is written at startup and at every channel
# startup
# if it changed (different TV, SD video mode), and the new choice restarts the channel and queries the TV. Only
# on receivers where the file exists without a list of choices (on others, the "HDR type" row is in Settings > Video)
# and only choices the TV declares (/proc/msp/disp1, then /proc/msp/hdmi0_sink). hdmi_colorimetry is not touched (it
# belongs to "HDMI Colors", Components/VideoOutput.py). ZAP
# PATH: at evStart (before tuning: any millisecond here delays the command to the tuner) nothing is read
# from /proc/msp.. What the TV declares (disp1, hdmi0_sink) is remembered; at evStart the HDR text is written
# from the remembered TV and from the video mode read on the spot (/proc/stb, direct), usually the same text, so
# nothing to write. The TV is read again on a thread, only after LINISTE_TV_S without zap (at most once
# every INTERVAL_TV_S): a new text (different TV) is written from there and seen from the next channel; screens
# and page (alegeriHdr) read it on the
# spot anyway. Before, the two reads on thread enigma2 (via HdsProcFundal, at most 0,2 s each) kept the
# listener 56-611 ms on the test
# receiver. In the interface session, capability, TV and mode are prepared together on a single worker.
# Navigation delays first playback until the photo is handed to the UI. On error, the driver's output remains,
# playback continues and verification resumes. Changing the mode invalidates the photo; TV re-reading remains after silence.
# Autonomous instances, without session integration, keep synchronous reading.
#
# The file imports nothing from enigma2 on load: PC tests load it without a receiver.

import os
import errno
import _thread
import re
import threading
import time

CALE_PQ = "/proc/msp/pq"
CALE_HDR = "/proc/stb/video/hdmi_hdrtype"
CALE_HDR_ALEGERI = "/proc/stb/video/hdmi_hdrtype_choices"
CALE_DISP = "/proc/msp/disp1"
CALE_SINK = "/proc/msp/hdmi0_sink"
CALE_MOD_VIDEO = "/proc/stb/video/videomode"

MAX_COMANDA = 250          # the driver receives under 256 bytes
FABRICA = 50
PAS = 5
VALORI = tuple(range(0, 101, PAS))
SECUNDE_COMPARATIE = 60    # comparison started from web stops itself
SECUNDE_INCERCARE = 180    # values tried from web, not kept, revert themselves
SECUNDE_ALTERNARE = 2.5    # "Comparison" of the color profile: so long on each of the two, by turns; the eye forgets the
TURE_ALTERNARE = 6         # first one when the change comes slower
SECUNDE_INTREBARE = 20     # query after a new HDR output (as in Settings > Video)
LINISTE_TV_S = 10.0        # TV is read again only after so many seconds without zap (not near zap)
INTERVAL_TV_S = 60.0       # and at most once in so many seconds

CULOARE = "culoare"
MODUL = "modul"


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated upon use."""
	return text


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# (setting key, driver command, section in /proc/msp/pq, type, label, description)
REGLAJE = (
	("luminozitate", "bright", "brightness", CULOARE, N_("Luminozitate"),
		N_("Cât de luminoasă e imaginea. Schimbă și meniurile.")),
	("contrast", "contrast", "contrast", CULOARE, N_("Contrast"),
		N_("Diferența dintre părțile întunecate și cele luminoase. Schimbă și meniurile.")),
	("saturatie", "satu", "saturation", CULOARE, N_("Saturație"),
		N_("Cât de puternice sunt culorile. Schimbă și meniurile.")),
	("nuanta", "hue", "hue", CULOARE, N_("Nuanță"),
		N_("Mută culorile spre verde sau spre roșu, pentru fețe naturale. Schimbă și meniurile.")),
	("claritate", "sharp", "sharp", MODUL, N_("Claritate"),
		N_("Contururi mai precise după mărirea imaginii. Prea mult face margini albe în jurul obiectelor.")),
	("zgomot", "tnr", "tnr", MODUL, N_("Reducerea zgomotului"),
		N_("Liniștește purecii din imagine de la un cadru la altul. Prea mult lasă urme în spatele mișcării.")),
	("zgomot_cadru", "snr", "snr", MODUL, N_("Zgomotul din cadru"),
		N_("Netezește zonele plate ale fiecărui cadru. Prea mult face fețele și iarba ca de plastic.")),
	("blocuri", "db", "db", MODUL, N_("Pătrățelele compresiei"),
		N_("Șterge marginile pătrățelelor care apar pe canalele cu debit mic.")),
	("contururi", "dm", "dm", MODUL, N_("Zgomotul de pe contururi"),
		N_("Șterge tremurul din jurul literelor și al marginilor ascuțite.")),
	("contrast_adaptiv", "dci", "acc", MODUL, N_("Contrast adaptiv"),
		N_("Receptorul potrivește singur contrastul după fiecare scenă.")),
	("culori", "acm", "acm", MODUL, N_("Îmbunătățirea culorilor"),
		N_("Culori mai vii și pielea mai naturală.")),
)
CHEI = tuple(r[0] for r in REGLAJE)
REGLAJ = dict((r[0], r) for r in REGLAJE)
CULORI = tuple(r[0] for r in REGLAJE if r[3] == CULOARE)
MODULE = tuple(r[0] for r in REGLAJE if r[3] == MODUL)
# modules that have half-screen comparison in the driver (contours and base colors do not)
CU_COMPARATIE = ("claritate", "zgomot", "zgomot_cadru", "blocuri", "contrast_adaptiv", "culori")

CLASE = (("sd", N_("SD")), ("hd", N_("HD")), ("uhd", N_("4K")))
DINAMICI = (("sdr", "SDR"), ("hdr10", "HDR10"), ("hlg", "HLG"))
PROFILURI = tuple("%s_%s" % (c, d) for c, n in CLASE for d, m in DINAMICI)
# which settings work on each class (read on receiver: on HD the board keeps db, dm and snr off)
PE_CLASA = {
	"sd": CHEI,
	"hd": CULORI + ("claritate", "zgomot", "contrast_adaptiv", "culori"),
	"uhd": CULORI + ("claritate", "contrast_adaptiv", "culori"),
}

IESIRI_HDR = (
	("auto", N_("Automat, după canal")),
	("hdr10", N_("Mereu HDR10")),
	("hlg", N_("Mereu HLG")),
	("none", N_("Oprită (SDR)")),
)
HDR_IMPLICIT = "auto"
# video modes in which the board does not send HDR (SD displays)
MODURI_SD = ("576i", "576p", "480i", "480p", "pal", "ntsc")

_RX_COMANDA = re.compile(
	r"(?:(?:bright|contrast|hue|satu) (?:\d|[1-9]\d|100)"
	r"|(?:sharp|tnr|snr|db|dm|dci|acm) (?:\d|[1-9]\d|100|enable|disable)"
	r"|(?:sharp|tnr|snr|db|dci|acm|all) (?:demoon|demooff)"
	r"|demomode (?:fixr|fixl)|mode (?:debug|normal))")


def comandaPermisa(comanda):
	"""True only for commands from the whitelist (see file header), written exactly."""
	return bool(comanda) and len(comanda) < MAX_COMANDA and _RX_COMANDA.fullmatch(comanda) is not None


def _jurnal(text):
	print("[HdsCalitateImagine] %s" % text)


def _inFir(functie):
	"""function on a daemon thread (TV reads after evStart); PC tests run it on the spot"""
	t = threading.Thread(target=functie, name="HdsCalitateImagineTv")
	t.daemon = True
	t.start()


def _procFundal(functie, *argumente):
	# driver files (/proc/msp, /proc/hisi), read from the main thread: via background thread
	# (Components/HdsProcFundal.py); without module (PC tests), directly.
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	return HdsProcFundal.citeste(functie, *argumente)


def _citesteText_direct(cale):
	try:
		with open(cale, "rb") as f:
			return f.read().decode("utf-8", "replace")
	except (IOError, OSError):
		return None


def _citesteText(cale):
	"""Like _readText_direct; driver files (/proc/msp, /proc/hisi) are read on the background thread."""
	return _procFundal(_citesteText_direct, cale)


def _scrieText(cale, text):
	try:
		with open(cale, "wb") as f:
			f.write(text.encode("ascii"))
		return True
	except (IOError, OSError, UnicodeError) as e:
		_jurnal("scrierea %r in %s a esuat: %s" % (text, cale, e))
		return False


# ---------------------------------------------------------------- reading driver texts

def _camp(text, cheie):
	m = re.search(r"(?:^|\s)%s\s*:\s*(\S+)" % re.escape(cheie), text or "", re.M)
	return m.group(1) if m else None


def clasaDupaLatime(latime):
	"""sd / hd / uhd based on image width (driver thresholds), None if no image."""
	try:
		latime = int(latime)
	except (TypeError, ValueError):
		return None
	if latime <= 0:
		return None
	if latime <= 720:
		return "sd"
	if latime <= 1920:
		return "hd"
	return "uhd"


def _clasaSursei(text):
	"""class from the driver's "Source : HD(1920*1080)" row (width in parentheses), or None."""
	m = re.search(r"Source\s*:\s*\w*\((\d+)\s*\*\s*(\d+)\)", text or "")
	return clasaDupaLatime(m.group(1)) if m else None


def citestePq(text):
	"""Status from /proc/msp/pq: {"colors": {key: n}, "modules": {key: {"on", "strength", "demo"}}, "source": class},
	only what is found in the text; None if no text or no algorithm section."""
	if not text or "Algorithm Information" not in text:
		return None
	rez = {"culori": {}, "module": {}, "sursa": _clasaSursei(text)}
	for cheie, comanda, sectiune, fel, eticheta, descriere in REGLAJE:
		if fel == CULOARE:
			m = re.search(r"HD %s\s*:\s*(\d+)" % sectiune, text)
			if m:
				rez["culori"][cheie] = int(m.group(1))
			continue
		m = re.search(r"-{3,}\s*%s\s*-{3,}(.*?)(?=-{3,}\s*\w[\w ]*-{3,}|={5,}|$)" % re.escape(sectiune), text, re.S)
		if not m:
			continue
		bloc = m.group(1)
		stare = {}
		v = _camp(bloc, "module")
		if v is not None:
			stare["pornit"] = v.lower() == "on"
		v = _camp(bloc, "strength")
		if v is not None and v.isdigit():
			stare["tarie"] = int(v)
		v = _camp(bloc, "demo")
		if v is not None:
			stare["demo"] = v.lower() == "on"
		rez["module"][cheie] = stare
	return rez


def televizorHdr(text_disp, text_sink):
	"""What the TV declares: {"known", "hdr10", "hlg"}. First /proc/msp/disp1 (bHdr10Support, bHlgSupport), then the
	HdrCap section from /proc/msp/hdmi0_sink; known = False without a valid EDID.
	Except for one case: disp1 with ALL HDR flags on N (HDR10, HLG, BT2020: didn't read the TV) and a valid EDID that
	declares HDR. On Viper 4K V20 with a HDR10/HLG TV (LG, 2023) disp1 remained like that (read when the TV was not
	connected), and the image wrote none and output SDR; then the EDID is believed, and platforma_vede = False (the
	platform program, which decides after disp1, cannot do auto: the image does it, hdrPentruCanal)."""
	rez = {"stiut": False, "hdr10": False, "hlg": False}
	h10 = _camp(text_disp, "bHdr10Support")
	hlg = _camp(text_disp, "bHlgSupport")
	b2020 = _camp(text_disp, "bBT2020Support")
	if text_sink and (_camp(text_sink, "CapIsValid") or "").upper() not in ("YES", "Y", "TRUE", "1"):
		return rez
	s1 = _camp(text_sink, "HdrEotfSt2084")
	s2 = _camp(text_sink, "HdrEotfHLG")
	e10, ehlg = (s1 or "").upper() == "YES", (s2 or "").upper() == "YES"
	disp_gol = h10 is not None and all((x or "N").upper() != "Y" for x in (h10, hlg, b2020))
	if disp_gol and (e10 or ehlg):
		rez.update(stiut=True, hdr10=e10, hlg=ehlg, platforma_vede=False)
		return rez
	if h10 is not None or hlg is not None:
		rez.update(stiut=True, hdr10=(h10 or "").upper() == "Y", hlg=(hlg or "").upper() == "Y")
		return rez
	if s1 is not None or s2 is not None:
		rez.update(stiut=True, hdr10=e10, hlg=ehlg)
	return rez


def hdrPentruCanal(gama, tv):
	"""Automatically done by the image: the platform program decides based on bHdr10Support from disp1, which on HiSilicon
	can remain N with an HDR TV, so auto written in the file resulted in SDR. Here, based on channel gamma (0 SDR, 1
	HDR, 2 HDR10, 3 HLG) and what the TV declares in EDID: hdr10, hlg or none."""
	if gama in (1, 2) and tv.get("hdr10"):
		return "hdr10"
	if gama == 3:
		if tv.get("hlg"):
			return "hlg"
		if tv.get("hdr10"):
			return "hdr10"
	return "none"


def alegeriHdr(tv):
	""""HDR Output" values that the TV receives: Automatic only with HDR10 and HLG (the platform program
	checks only HDR10, then sends HLG for an HLG channel); "Off" always."""
	rez = []
	if tv.get("hdr10") and tv.get("hlg"):
		rez.append("auto")
	if tv.get("hdr10"):
		rez.append("hdr10")
	if tv.get("hlg"):
		rez.append("hlg")
	rez.append("none")
	return rez


def hdrDeScris(alegere, tv, mod_video, gama=None):
	"""Text written in hdmi_hdrtype: none on SD modes; the choice, when the TV receives it or it's unknown what
	it declares (TV off: the choice made for it remains); otherwise none. auto with a known TV, which the platform
	program doesn't see (platforma_vede False), and the channel gamut known: the concrete text, hdrPentruCanal."""
	if (mod_video or "").strip() in MODURI_SD:
		return "none"
	if not tv.get("stiut"):
		return alegere if alegere in dict(IESIRI_HDR) else "none"
	if (alegere == "auto" and gama is not None and not tv.get("platforma_vede", True)
			and (tv.get("hdr10") or tv.get("hlg"))):
		return hdrPentruCanal(gama, tv)
	return alegere if alegere in alegeriHdr(tv) else "none"


CALE_CULORI = "/proc/stb/video/hdmi_colorimetry"
CULORI_HDR = "bt2020ncl"   # HDR10/HLG with BT.709 in AVI InfoFrame = washed out colors; measured: with bt2020ncl the output is
CULORI_SDR = "bt709"       # "Extended" (BT.2020), YCbCr 4:2:2 12-bit; bt709 = what VideoOutput.HdmiColors also writes.


def culoriPentru(hdr_scris):
	"""Colorimetry matching the written HDR text: BT.2020 for HDR10/HLG, otherwise None (remains at "HDMI Colors")."""
	return CULORI_HDR if hdr_scris in ("hdr10", "hlg") else None


_iesire = {"hdr": None}


def iesireHdr():
	"""HDR text written now (hdr10, hlg, none, auto) or None: Components/VideoOutput.HdmiColors writes BT.2020 instead of
	BT.709 while HDR is outputting."""
	return _iesire["hdr"]


def dinamica(scris, gama):
	"""Type of image sent to the TV: based on the text written in hdmi_hdrtype (None = receiver without this output, then
	based on channel) and channel gamma (0 SDR, 1 HDR, 2 HDR10, 3 HLG)."""
	if scris == "hdr10":
		return "hdr10"
	if scris == "hlg":
		return "hlg"
	if scris == "none":
		return "sdr"
	if gama in (1, 2):
		return "hdr10"
	if gama == 3:
		return "hlg"
	return "sdr"


def numeProfil(profil):
	"""„HD, SDR”, tradus."""
	clasa, din = profil.split("_", 1)
	return "%s, %s" % (_t(dict(CLASE)[clasa]), dict(DINAMICI)[din])


def numeIesireHdr(valoare):
	return _t(dict(IESIRI_HDR).get(valoare, valoare))


def textValoare(cheie, valoare):
	""""Off" for 0 on a module, otherwise the number."""
	if REGLAJ[cheie][3] == MODUL and int(valoare) == 0:
		return _t("Oprit")
	return "%d" % int(valoare)


def comenziPentru(dorit, avut):
	"""Commands that take the driver from `avut` (known state: {"colors": {}, "modules": {key: {"on", "strength"}}}, or
	None) to `dorit` ({key: 0..100}; at modules 0 = off, strength remains). Only what differs, in SETTINGS order."""
	avut = avut or {"culori": {}, "module": {}}
	comenzi = []
	for cheie, comanda, sectiune, fel, eticheta, descriere in REGLAJE:
		if cheie not in dorit:
			continue
		v = max(0, min(100, int(dorit[cheie])))
		if fel == CULOARE:
			if avut["culori"].get(cheie) != v:
				comenzi.append("%s %d" % (comanda, v))
			continue
		a = avut["module"].get(cheie) or {}
		if v == 0:
			if a.get("pornit") is not False:
				comenzi.append("%s disable" % comanda)
			continue
		if a.get("pornit") is not True:
			comenzi.append("%s enable" % comanda)
		if a.get("tarie") != v:
			comenzi.append("%s %d" % (comanda, v))
	return comenzi


def _aplicaPeStare(stare, comanda):
	"""State known after a written command (for `avut` and for the simulated driver)."""
	cuv = comanda.split()
	inv = dict((r[1], r[0]) for r in REGLAJE)
	if cuv[0] in ("bright", "contrast", "hue", "satu"):
		stare["culori"][inv[cuv[0]]] = int(cuv[1])
		return
	if cuv[0] in inv:
		m = stare["module"].setdefault(inv[cuv[0]], {})
		if cuv[1] == "enable":
			m["pornit"] = True
		elif cuv[1] == "disable":
			m["pornit"] = False
		elif cuv[1] == "demoon":
			m["demo"] = True
		elif cuv[1] == "demooff":
			m["demo"] = False
		else:
			m["tarie"] = int(cuv[1])
		return
	if cuv[0] == "all" and cuv[1] == "demooff":
		for m in stare["module"].values():
			m["demo"] = False


def stareFabrica():
	return {"culori": dict((k, FABRICA) for k in CULORI),
		"module": dict((k, {"pornit": True, "tarie": FABRICA, "demo": False}) for k in MODULE)}


def valoriFabrica(clasa=None):
	chei = PE_CLASA.get(clasa, CHEI)
	return dict((k, FABRICA) for k in chei)


# ---------------------------------------------------------------- driver (real or simulated)

class Driver(object):
	"""/proc/msp/pq: read() the text, write(command) a command (open, write, close, like echo)."""

	def __init__(self, cale=None):
		self.cale = cale or CALE_PQ

	def citeste(self):
		return _citesteText(self.cale)

	def scrie(self, comanda):
		return _scrieText(self.cale, comanda + "\n")


class DriverSimulat(object):
	"""PC emulator: commands are remembered and shown in the same format as the driver, so the screen and page
	can be tested; nothing reaches a board."""

	def __init__(self, latime=1920, inaltime=1080):
		self.stare = stareFabrica()
		self.latime = latime
		self.inaltime = inaltime
		self.scrise = []

	def scrie(self, comanda):
		self.scrise.append(comanda)
		_aplicaPeStare(self.stare, comanda)
		_jurnal("simulare: %s" % comanda)
		return True

	def citeste(self):
		clasa = clasaDupaLatime(self.latime)
		nume = {"sd": "SD", "hd": "HD", "uhd": "UHD"}.get(clasa, "HD")
		r = ["=== Picture Information ==="]
		for cheie, comanda, sectiune, fel, eticheta, descriere in REGLAJE:
			if fel == CULOARE:
				r.append("HD %-16s: %d" % (sectiune, self.stare["culori"][cheie]))
		r.append("Source              : %s(%d*%d)" % (nume, self.latime, self.inaltime))
		r.append("=== Algorithm Information ===")
		for cheie, comanda, sectiune, fel, eticheta, descriere in REGLAJE:
			if fel != MODUL:
				continue
			m = self.stare["module"][cheie]
			pornit = m.get("pornit") and cheie in PE_CLASA.get(clasa, CHEI)
			r.append("------------------------------------ %s ------------------------------------" % sectiune)
			r.append("bind to             : vdp                 module              : %s" % ("on" if pornit else "off"))
			r.append("strength            : %d                  demo                : %s" % (m.get("tarie", FABRICA),
				"on" if m.get("demo") else "off"))
		r.append("=" * 40)
		return "\n".join(r) + "\n"


# ---------------------------------------------------------------- settings

CULOARE_STANDARD, CULOARE_IMBUNATATIT = "standard", "imbunatatit"
PROFILURI_CULOARE = ((CULOARE_STANDARD, N_("Standard")), ("discret", N_("Discret")), (CULOARE_IMBUNATATIT, N_("Îmbunătățit")))
DESCRIERE_CULOARE = N_("Culori mai vii și contrast mai bun, cu aspect natural. Standard = reglajul din fabrică al receptorului.")


def numeCuloare(valoare):
	return _t(dict(PROFILURI_CULOARE).get(valoare, valoare))


FEREASTRA_JOS, FEREASTRA_COLT = "jos", "colt"
FERESTRE = ((FEREASTRA_JOS, N_("Jos, pe toată lățimea")), (FEREASTRA_COLT, N_("Mică, sus în stânga")))


def initConfig():
	"""config.hds_calitate: on, iesire_hdr and one choice for each setting of each profile (<profile>_<setting>,
	only the settings of its class). Labels remain untranslated here (config is done before language); ConfigSelection
	and the web page translate them on display."""
	from Components.config import config
	if "hds_calitate" in config.content.items:
		return
	from Components.config import ConfigSubsection, ConfigSelection, ConfigYesNo
	config.hds_calitate = ConfigSubsection()
	config.hds_calitate.pornit = ConfigYesNo(default=True)
	config.hds_calitate.iesire_hdr = ConfigSelection(default=HDR_IMPLICIT, choices=list(IESIRI_HDR))
	# "Color profile" (Components/HdsProfilCuloare.py), used on SDR channels while the settings by channel are on
	config.hds_calitate.profil_culoare = ConfigSelection(default=CULOARE_STANDARD, choices=list(PROFILURI_CULOARE))
	# where the TV screen sits: wide at the bottom (factory) or small in the top left corner (FAA7MED, forum 588 #3888)
	config.hds_calitate.fereastra = ConfigSelection(default=FEREASTRA_JOS, choices=list(FERESTRE))
	# Text pairs are identical for all profiles. Each element keeps its
	# editable list, without recreating thousands of pairs at boot.
	culori = [(str(v), str(v)) for v in VALORI]
	module = [(str(v), N_("Oprit") if v == 0 else str(v)) for v in VALORI]
	for profil in PROFILURI:
		clasa = profil.split("_")[0]
		for cheie in PE_CLASA[clasa]:
			alegeri = list(module if REGLAJ[cheie][3] == MODUL else culori)
			setattr(config.hds_calitate, "%s_%s" % (profil, cheie),
				ConfigSelection(default=str(FABRICA), choices=alegeri))


def element(profil, cheie):
	"""Config setting of a profile setting, or None (setting that is not of the class)."""
	from Components.config import config
	return config.hds_calitate.content.items.get("%s_%s" % (profil, cheie))


def elementeProfil(profil):
	clasa = profil.split("_")[0]
	return [(cheie, element(profil, cheie)) for cheie in PE_CLASA[clasa]]


def toateElementele():
	from Components.config import config
	rez = [config.hds_calitate.pornit, config.hds_calitate.iesire_hdr, config.hds_calitate.profil_culoare]
	for profil in PROFILURI:
		rez += [e for k, e in elementeProfil(profil)]
	return rez


def valoriProfil(profil, salvate=False):
	"""{key: n} of the profile: current values of settings (those on screen, even unsaved) or, with saved=True, the
	saved ones."""
	rez = {}
	for cheie, e in elementeProfil(profil):
		if salvate:
			v = e.saved_value if e.saved_value is not None else e.default
		else:
			v = e.value
		try:
			rez[cheie] = int(v)
		except (TypeError, ValueError):
			rez[cheie] = FABRICA
	return rez


# ---------------------------------------------------------------- status and application

class Calitate(object):
	"""State for a enigma2 on. driver = Driver/DriverSimulat (tests give another); read/write = functions
	for HDR files (tests give others); clock = time.monotonic; timer = eTimer factory."""

	def __init__(self, driver=None, simulare=False, citeste=None, scrie=None, ceas=None, timer=None, asincron=False):
		self.simulare = simulare
		self.driver = driver if driver is not None else (DriverSimulat() if simulare else Driver())
		self.citesteFisier = citeste or _citesteText
		self.scrieFisier = scrie or _scrieText
		self.ceas = ceas or time.monotonic
		self.faTimer = timer
		self.avut = None            # known driver state (read at boot, then after every write)
		self.profilScris = None     # profile written last time ("factory" with settings off)
		self.incercat = False       # in driver there are attempted, unsaved values
		self.comparatie = None      # setting key with comparison on
		self.hdrScris = None        # last text written in hdmi_hdrtype
		self.gamaHdr = None         # channel gamut after which "Auto" is written (hdrDupaGama; None = unknown)
		self.gamaStiuta = False
		self.repornitPentruHdr = False   # next evStart is our restart for HDR
		self.cerutPentruHdr = False     # on this zap it has already restarted once
		self.culoriScrise = None    # what I wrote in hdmi_colorimetry
		self.latime = 0
		self.inaltime = 0
		self.gama = 0
		self.spuse = set()          # mismatches reported in the log (once each)
		self.timerComparatie = None
		self.timerIncercare = None
		self.culoare = None         # Components/HdsProfilCuloare.ProfilCuloare, made at the first use
		self.culoareIncercata = None   # color profile seen now without being saved (screen, comparison by turns)
		self.alternare = None       # {"tura", "inapoi", "spune"} while the two color profiles change by turns
		self.timerAlternare = None
		self.timerCuloare = None
		self.intrebare = None       # {"value", "before", "term"} how long to wait after a new HDR output
		self.tvMinte = None         # what the TV declares, read last time (tv()); used at evStart
		self.modMinte = None        # video mode read last time (modVideo()); used at evStart
		self.oferitHdr = None       # hdrOferit(), found once (platform program files do not appear and disappear)
		self.lacatHdr = threading.Lock()   # scrieHdr from the enigma2 thread and from the TV thread
		self.firTv = False          # thread that reads the TV after zaps is running
		self.ultimulZap = 0.0       # the (monotonic) clock of the last evStart
		self.tvCitit = 0.0          # clock of the last TV read. Session
		# factory activates UI preparation; autonomous instances keep
		# their contract synchronous (no navigation or event loop).
		self.hdrAsincron = asincron and timer is not None and not simulare
		self.timerHdr = None
		self.timerTv = None
		self.onHdrChanged = []     # notifications on the interface thread, after the full snapshot
		self._hdrGeneratie = 0
		self._hdrPregatit = False
		self._hdrFir = False
		self._hdrRezultat = None
		self._hdrOprit = False
		self._hdrCerere = None
		self._hdrExtensii = None
		self._hdrNotificatori = []
		self._hdrCulori = None
		self._hdrNav = None
		self._hdrReincearcaLa = 0.0
		self._hdrEroare = False
		# Detection requires only the presence of the section, not the values of each
		# profile. Full analysis remains at citesteStarea, when the values are used.
		text = None if self.simulare else self.driver.citeste()
		if text is None and driver is None and not self.simulare:
			# same chip and same driver without its text file (ZGEMMA H8.2H SE): the commands go through /dev/hi_pq
			from Components.HdsProfilCuloare import DriverNod, Placa, numaiNodul
			if numaiNodul(CALE_PQ):
				self.driver = DriverNod(Placa())
				text = self.driver.citeste()
		self.oferit = self.simulare or bool(text and "Algorithm Information" in text)

	# ---- what exists

	def hdrOferit(self):
		"""Platform program's HDR file, without the list of choices (with the list, the row is in Settings > Video)."""
		if self.simulare:
			return True
		if self.hdrAsincron:
			self.pregatesteHdr()
			return self.oferitHdr
		if self.oferitHdr is None:
			self.oferitHdr = (os.path.exists(CALE_HDR) and not os.path.exists(CALE_HDR_ALEGERI)
				and os.path.exists(CALE_DISP))
		return self.oferitHdr

	def tv(self):
		"""TV snapshot in session; direct read for autonomous instances."""
		if self.simulare:
			return {"stiut": True, "hdr10": True, "hlg": True}
		if self.hdrAsincron:
			self.pregatesteHdr()
			return dict(self.tvMinte or {"stiut": False, "hdr10": False, "hlg": False})
		self.tvMinte = televizorHdr(self.citesteFisier(CALE_DISP), self.citesteFisier(CALE_SINK))
		self.tvCitit = self.ceas()
		return self.tvMinte

	def modVideo(self):
		"""Video mode from the same HDR snapshot; direct read for autonomous instances."""
		if self.simulare:
			return "1080p50"
		if self.hdrAsincron:
			self.pregatesteHdr()
			return self.modMinte
		self.modMinte = (self.citesteFisier(CALE_MOD_VIDEO) or "").strip()
		return self.modMinte

	def alegeriHdr(self):
		""""HDR Output" row values for the current TV; [] when the row is not shown."""
		if not self.hdrOferit():
			return []
		tv = self.tv()
		if not (tv.get("hdr10") or tv.get("hlg")):
			return []
		return alegeriHdr(tv)

	def invalideazaHdr(self, *argumente):
		"""New video mode or TV changed: do not publish a read started before the event."""
		if self._hdrOprit or not self.hdrAsincron:
			return
		self._hdrGeneratie += 1
		self._hdrPregatit = False
		self._hdrReincearcaLa = 0.0
		self._hdrEroare = False
		# The config notifier precedes the mode write. Reading starts at the next tick.
		self._pornesteTimer("timerHdr", 0.025, self._preiaHdr)

	def pregatesteHdr(self):
		"""A single background read; neither waiting nor synchronous reserve on the interface."""
		if (self._hdrOprit or not self.hdrAsincron or self._hdrPregatit or self._hdrFir
				or self.ceas() < self._hdrReincearcaLa):
			return
		generatie, oferit = self._hdrGeneratie, self.oferitHdr
		self._hdrFir = True
		self._pornesteTimer("timerHdr", 0.025, self._preiaHdr)

		def lucru():
			try:
				def exista(cale):
					try:
						os.stat(cale)
						return True
					except OSError as e:
						if e.errno in (errno.ENOENT, errno.ENOTDIR):
							return False
						raise
				if oferit is None:
					oferit_nou = exista(CALE_HDR) and not exista(CALE_HDR_ALEGERI) and exista(CALE_DISP)
				else:
					oferit_nou = oferit
				tv, mod, culori = None, None, False
				if oferit_nou:
					disp, sink = self.citesteFisier(CALE_DISP), self.citesteFisier(CALE_SINK)
					mod = self.citesteFisier(CALE_MOD_VIDEO)
					if mod is None or not mod.strip() or (disp is None and sink is None):
						raise IOError("date HDR indisponibile")
					tv, mod = televizorHdr(disp, sink), mod.strip()
					try:
						culori = exista(CALE_CULORI)
					except OSError:
						culori = False  # optional node; does not stop HDR output or initial playback
				rezultat = (oferit_nou, tv, mod, culori)
			except Exception as e:
				rezultat = None
				_jurnal("pregatirea HDR: %s" % e)
			# Mailbox only; state and writes belong to the interface.
			self._hdrRezultat = (generatie, rezultat)
		try:
			_thread.start_new_thread(lucru, ())
		except Exception as e:
			self._hdrRezultat = (generatie, None)
			_jurnal("pornirea pregatirii HDR: %s" % e)

	def _preiaHdr(self):
		if self._hdrOprit:
			return
		if self._hdrNav is not None and getattr(self._hdrNav, "_hdsShuttingDown", False):
			self.opresteHdr()
			return
		if self._hdrRezultat is None:
			if not self._hdrFir:
				self.pregatesteHdr()
			else:
				self._pornesteTimer("timerHdr", 0.025, self._preiaHdr)
			return
		generatie, rezultat = self._hdrRezultat
		self._hdrRezultat, self._hdrFir = None, False
		if generatie != self._hdrGeneratie:
			self.pregatesteHdr()
			return
		if rezultat is None:
			# Unknown does not mean lack of HDR. On error we keep the driver output,
			# let playback continue and retry; without blocking all channels.
			self._hdrEroare = True
			self._hdrReincearcaLa = self.ceas() + 1
			self._pornesteTimer("timerHdr", 1, self._preiaHdr)
			self._reiaRedareaHdr()
			return
		self._hdrEroare = False
		self.oferitHdr, self.tvMinte, self.modMinte, self._hdrCulori = rezultat
		self.tvCitit = self.ceas()
		self._hdrPregatit = True
		self.scrieHdr(forteaza=self.hdrScris is None)
		if self.oferitHdr:
			self._pornesteTimer("timerTv", LINISTE_TV_S, self.citesteTvMaiTarziu)
		for functie in tuple(self.onHdrChanged):
			try:
				functie()
			except Exception as e:
				_jurnal("notificarea HDR: %s" % e)
		self._reiaRedareaHdr()

	def _reiaRedareaHdr(self):
		cerere, self._hdrCerere = self._hdrCerere, None
		if cerere is not None:
			nav, ref, generatie_zap, original = cerere
			if (getattr(nav, "pnav", None) is not None and not getattr(nav, "_hdsShuttingDown", False)
					and nav.hdsGeneratieZap == generatie_zap
					and nav.getCurrentlyPlayingServiceReference() == ref):
				nav.playService(original if original is not None else ref, forceRestart=True)

	def inainteDeRedare(self, nav, ref, event=None, infobar=None):
		"""Common Navigation barrier: first player waits for the snapshot and HDR write, without blocking the UI."""
		if self._hdrOprit:
			return ref
		if self._hdrEroare:
			self.pregatesteHdr()
			return ref
		if not self._hdrPregatit:
			self._hdrCerere = (nav, ref, nav.hdsGeneratieZap, getattr(nav, "originalPlayingServiceReference", None))
			self.pregatesteHdr()
			return ref, True
		self.scrieHdr()
		return ref

	def opresteHdr(self):
		"""A late read no longer publishes and does not restart a service after stop."""
		self._hdrOprit = True
		self._hdrGeneratie += 1
		self._hdrCerere = None
		self._opresteTimer("timerHdr")
		self._opresteTimer("timerTv")
		if self._hdrExtensii is not None and self.inainteDeRedare in self._hdrExtensii:
			self._hdrExtensii.remove(self.inainteDeRedare)
		for element in self._hdrNotificatori:
			element.removeNotifier(self.invalideazaHdr)
		self._hdrNotificatori = []
		self.onHdrChanged[:] = []

	# ---- current profile

	def clasa(self):
		return clasaDupaLatime(self.latime)

	def profilAcum(self):
		"""Current channel profile, or None if no image."""
		c = self.clasa()
		if c is None:
			return None
		scris = self.hdrScris if self.hdrOferit() else None
		return "%s_%s" % (c, dinamica(scris, self.gama))

	def textAcum(self):
		""""Now" row of the screen and page."""
		p = self.profilAcum()
		if p is None:
			return _t("Acum nu e nicio imagine (radio sau niciun canal pornit).")
		return _t("Acum: canal %(clasa)s, %(latime)dx%(inaltime)d, imagine %(dinamica)s.") % {
			"clasa": _t(dict(CLASE)[p.split("_")[0]]), "latime": self.latime, "inaltime": self.inaltime,
			"dinamica": dict(DINAMICI)[p.split("_")[1]]}

	# ---- color profile

	def _culoare(self):
		if self.culoare is None:
			from Components.HdsProfilCuloare import Placa, PlacaSimulata, ProfilCuloare, cipProbat
			self.culoare = ProfilCuloare(PlacaSimulata() if self.simulare else Placa(), lambda c: self._scrie([c]),
				peste=self._pesteCuloare if self.faTimer is not None else None,
				cip=(lambda: True) if self.simulare else cipProbat)
		return self.culoare

	def _pesteCuloare(self, secunde, functie):
		t = self.timerCuloare = self.faTimer(functie)
		t.start(int(secunde * 1000))

	def culoareOferita(self):
		"""The "Color profile" row: only where the driver answers with its contrast curves."""
		return self.oferit and self._culoare().oferit()

	def culoareAcum(self):
		"""Color profile seen now: the one being tried, otherwise the saved one."""
		return self.culoareIncercata or culoareSalvata()

	def culoarePentru(self, profil):
		"""Color profile in use on a channel of this profile, None = Standard: SDR only, with the settings by channel on."""
		from Components.config import config
		ales = self.culoareAcum()
		if (ales != CULOARE_STANDARD and profil is not None and profil.endswith("_sdr")
				and config.hds_calitate.pornit.value and self.culoareOferita()):
			return ales
		return None

	def incearcaCuloarea(self, valoare):
		"""The color profile seen at once, unsaved; undone by renunta(), kept by dupaSalvare()."""
		self.opresteAlternarea()
		self.culoareIncercata = valoare
		self.incercat = True
		self.profilScris = None
		self.aplica()

	def alternareOferita(self):
		p = self.profilAcum()
		return p is not None and p.endswith("_sdr") and self.faTimer is not None and self.culoareOferita()

	def pornesteAlternarea(self, spune=None):
		"""Standard and the chosen profile (Improved when Standard is chosen) by turns on the whole screen: the driver has
		half a screen only for "with / without a module", and none for colors. spune(name) at every change, spune(None)
		at the end."""
		if not self.alternareOferita():
			return False
		self.opresteComparatia()
		self.opresteAlternarea()
		ales = self.culoareAcum()
		self.alternare = {"tura": 0, "inapoi": self.culoareIncercata, "spune": spune,
			"cu": ales if ales != CULOARE_STANDARD else CULOARE_IMBUNATATIT}
		self._alterneaza()
		return True

	def _alterneaza(self):
		a = self.alternare
		if a is None:
			return
		if a["tura"] >= 2 * TURE_ALTERNARE:
			self.opresteAlternarea()
			return
		self.culoareIncercata = a["cu"] if a["tura"] % 2 else CULOARE_STANDARD
		a["tura"] += 1
		self.profilScris = None
		self.aplica()
		if a["spune"] is not None:
			a["spune"](numeCuloare(self.culoareIncercata))
		self._pornesteTimer("timerAlternare", SECUNDE_ALTERNARE, self._alterneaza)

	def opresteAlternarea(self):
		self._opresteTimer("timerAlternare")
		a, self.alternare = self.alternare, None
		if a is None:
			return False
		self.culoareIncercata = a["inapoi"]
		self.profilScris = None
		self.aplica()
		if a["spune"] is not None:
			a["spune"](None)
		return True

	# ---- writing to driver

	def citesteStarea(self):
		"""Driver state after read: colors and strengths exact, on only where the read says "on" (a module read "off"
		might be turned off by the board on the current source, so its choice remains unknown)."""
		s = citestePq(self.driver.citeste())
		if s is None:
			return None
		avut = {"culori": dict(s["culori"]), "module": {}}
		for cheie, m in s["module"].items():
			a = {}
			if "tarie" in m:
				a["tarie"] = m["tarie"]
			if m.get("pornit"):
				a["pornit"] = True
			avut["module"][cheie] = a
		return avut

	def _scrie(self, comenzi):
		scrise = 0
		for comanda in comenzi:
			if not comandaPermisa(comanda):
				_jurnal("comanda refuzata: %r" % comanda)
				continue
			if self.driver.scrie(comanda):
				scrise += 1
				if self.avut is not None:
					_aplicaPeStare(self.avut, comanda)
		return scrise

	def _verifica(self, dorit, eticheta, saturatie=0):
		"""Read back: strength and colors exact; on/off only for modules that the board leaves on the current
		source. saturatie = what the color profile added on the video, seen in the same text."""
		s = citestePq(self.driver.citeste())
		if s is None:
			return
		clasa = s.get("sursa")
		for cheie, v in dorit.items():
			if REGLAJ[cheie][3] == CULOARE:
				bun = s["culori"].get(cheie, v) in ((v, min(100, v + saturatie)) if cheie == "saturatie" else (v,))
			else:
				m = s["module"].get(cheie, {})
				bun = v == 0 or m.get("tarie", v) == v
				if bun and clasa is not None and cheie in PE_CLASA.get(clasa, ()) and "pornit" in m:
					bun = m["pornit"] == (v != 0)
			semn = (eticheta, cheie)
			if not bun and semn not in self.spuse:
				self.spuse.add(semn)
				_jurnal("dupa %s, %s nu are valoarea scrisa (%d); driverul arata altceva" % (eticheta, cheie, v))

	def aplica(self, profil=None, valori=None, forteaza=False):
		"""Writes the profile to the driver (from now on, if missing) with the saved values, or `valori` (attempt).
		With "Settings by channel" on No, factory values. Returns the number of commands written."""
		if not self.oferit:
			return 0
		from Components.config import config
		if self.avut is None:
			self.avut = self.citesteStarea() or {"culori": {}, "module": {}}
		profil = profil or self.profilAcum()
		if profil is None:
			return 0
		if valori is None:
			if config.hds_calitate.pornit.value:
				valori = valoriProfil(profil, salvate=True)
				eticheta = profil
			else:
				# only class settings: others do not work on the current source and are written to their class channel
				valori = valoriFabrica(profil.split("_")[0])
				eticheta = "fabrica_" + profil.split("_")[0]
		else:
			eticheta = profil + " (incercare)"
		ales = self.culoarePentru(profil)
		if ales:
			eticheta += " " + ales
		if not forteaza and eticheta == self.profilScris and not self.incercat:
			return 0
		culoare = self._culoare()
		if ales and "claritate" in valori:
			valori = dict(valori, claritate=culoare.claritate(ales, valori["claritate"]))
		if ales and not valori.get("culori", FABRICA):
			# the profile holds faces through this very module: with it off, skin would take all the added color
			valori = dict(valori, culori=FABRICA)
		n = self._scrie(comenziPentru(valori, self.avut))
		self.profilScris = eticheta
		# noise inside the frame: on SD it is the person's row, above SD only the profile turns it on
		culoare.aplica(ales, None if profil.startswith("sd_") else FABRICA)
		if n:
			self._verifica(valori, eticheta, culoare.pasiSaturatie(ales))
		return n

	def incearca(self, profil, valori, web=False):
		"""Values from the screen or page, unsaved, written on the spot if the profile is of the current channel (otherwise they cannot
		be seen). web=True: they revert by themselves after SECUNDE_INCERCARE without "Keep". True when they were written."""
		if not self.oferit or profil != self.profilAcum():
			return False
		self.aplica(profil, valori)
		self.incercat = True
		if web:
			self._pornesteTimer("timerIncercare", SECUNDE_INCERCARE, self.renunta)
		return True

	def renunta(self):
		"""Back to saved values (after EXIT or after "Cancel")."""
		self._opresteTimer("timerIncercare")
		self.opresteAlternarea()
		self.culoareIncercata = None
		self.incercat = False
		self.profilScris = None
		self.aplica()

	def dupaSalvare(self):
		"""After "Keep": current profile written again with saved values."""
		self._opresteTimer("timerIncercare")
		self.opresteAlternarea()
		self.culoareIncercata = None
		self.incercat = False
		self.profilScris = None
		self.aplica()

	# ---- split-screen comparison

	def comparatieOferita(self, cheie):
		return self.oferit and cheie in CU_COMPARATIE and cheie in PE_CLASA.get(self.clasa(), ())

	def pornesteComparatia(self, cheie, secunde=None):
		"""Right half with the setting, left half without. seconds: it stops itself (web)."""
		if not self.comparatieOferita(cheie):
			return False
		comanda = REGLAJ[cheie][1]
		self._scrie(["all demooff", "demomode fixr", "%s demoon" % comanda])
		self.comparatie = cheie
		if secunde:
			self._pornesteTimer("timerComparatie", secunde, self.opresteComparatia)
		return True

	def opresteComparatia(self):
		self._opresteTimer("timerComparatie")
		if self.comparatie is None:
			return False
		self._scrie(["all demooff", "demomode fixl"])
		self.comparatie = None
		return True

	# ---- HDR output

	def scrieHdr(self, forteaza=False, alegere=None, tv=None, mod=None):
		"""Text for the current TV and video mode, written only when it differs from the last (or forces). tv/mod given
		(those remembered, at evStart; those read on thread) = without any read; otherwise read now."""
		if self.hdrAsincron and (self._hdrOprit or not self._hdrPregatit):
			self.pregatesteHdr()
			return self.hdrScris
		if not self.hdrOferit():
			return None
		if alegere is None:
			from Components.config import config
			alegere = config.hds_calitate.iesire_hdr.value
		tv = self.tv() if tv is None else tv
		text = hdrDeScris(alegere, tv, self.modVideo() if mod is None else mod, gama=self.gamaHdr)
		with self.lacatHdr:
			if text != self.hdrScris or forteaza:
				if self.simulare:
					_jurnal("simulare: %s = %s" % (CALE_HDR, text))
					ok = True
				else:
					ok = self.scrieFisier(CALE_HDR, text)
				if ok:
					if text != self.hdrScris:
						_jurnal("iesirea HDR: %s (alegerea %s)" % (text, alegere))
					self.hdrScris = text
					_iesire["hdr"] = text
					self.scrieCulori(text)
			return self.hdrScris

	def scrieCulori(self, text):
		"""BT.2020 on HDMI while outputting HDR10/HLG, BT.709 back to SDR (only if we changed it)."""
		culori = culoriPentru(text)
		dorit = culori or (CULORI_SDR if self.culoriScrise == CULORI_HDR else None)
		if dorit is None or dorit == self.culoriScrise:
			return
		if not (self._hdrCulori if self.hdrAsincron else os.path.exists(CALE_CULORI)):
			return
		if self.simulare:
			_jurnal("simulare: %s = %s" % (CALE_CULORI, dorit))
			self.culoriScrise = dorit
		elif self.scrieFisier(CALE_CULORI, dorit):
			self.culoriScrise = dorit

	def hdrDupaGama(self, nav=None):
		"""At Automatic: channel gamma came (evVideoGammaChanged). If it requests a different HDR text than the one
		written at zap, it writes it and starts the channel again once (the platform program reads the file only
		at channel start)."""
		if not self.hdrOferit() or self.cerutPentruHdr or (self.tvMinte or {}).get("platforma_vede", True):
			return False
		from Components.config import config
		if config.hds_calitate.iesire_hdr.value != "auto":
			return False
		self.gamaHdr = self.gama
		inainte = self.hdrScris
		if self.scrieHdr(tv=self.tvMinte, mod=self.modMinte) == inainte or nav is None:
			return False
		self.cerutPentruHdr = True       # a single restart per zap
		ref = nav.getCurrentlyPlayingServiceReference()
		self.repornitPentruHdr = ref is not None
		if ref is None:
			return False
		_jurnal("iesirea HDR %s -> %s dupa gama canalului: canalul porneste din nou" % (inainte, self.hdrScris))
		nav.playService(ref, checkParentalControl=False, forceRestart=True)
		return True

	def hdrLaZap(self):
		"""In session, evStart uses the photo prepared before the player; no reading on UI. Autonomous
		instances read the mode directly. The TV is re-read after LINISTE_TV_S without zap."""
		if self.hdrAsincron:
			self.ultimulZap = self.ceas()
			self.pregatesteHdr()
			if self._hdrPregatit:
				self.scrieHdr()
				self.citesteTvMaiTarziu()
			return self.hdrScris
		if not self.hdrOferit():
			return None
		from Components.config import config
		alegere = config.hds_calitate.iesire_hdr.value
		self.ultimulZap = self.ceas()
		if self.simulare or self.tvMinte is None:
			return self.scrieHdr(alegere=alegere)
		self.scrieHdr(alegere=alegere, tv=self.tvMinte, mod=self.modVideo())
		self.citesteTvMaiTarziu()
		return self.hdrScris

	def citesteTvMaiTarziu(self):
		"""A single thread: waits for LINISTE_TV_S from the last zap (new zaps extend it), then, if the previous read
		is older than INTERVAL_TV_S, it reads the TV and writes a new text (different TV) on the spot. On the SF8008
		test unit, the thread read near the zap (0, 2 s after evStart) delayed the command to the tuner (7 out of 22
		zaps with ~200 ms extra): the driver does not support reads from /proc/msp during the zap."""
		if self.hdrAsincron:
			# Reuse the unique reader and handover on UI, without writes on the worker.
			if (self.ceas() - self.tvCitit >= INTERVAL_TV_S
					and self.ceas() - self.ultimulZap >= LINISTE_TV_S and not self._hdrFir):
				self.invalideazaHdr()
			elif not self._hdrOprit:
				self._pornesteTimer("timerTv", LINISTE_TV_S, self.citesteTvMaiTarziu)
			return
		if self.firTv:
			return
		self.firTv = True

		def lucru():
			try:
				while True:
					ramas = self.ultimulZap + LINISTE_TV_S - self.ceas()
					if ramas <= 0:
						break
					time.sleep(min(ramas, LINISTE_TV_S))
				if self.ceas() - self.tvCitit < INTERVAL_TV_S:
					return
				from Components.config import config
				tv = televizorHdr(self.citesteFisier(CALE_DISP), self.citesteFisier(CALE_SINK))
				self.tvMinte, self.tvCitit = tv, self.ceas()
				# current choice and mode (the human might have changed them while waiting for the thread)
				self.scrieHdr(alegere=config.hds_calitate.iesire_hdr.value, tv=tv,
					mod=(self.citesteFisier(CALE_MOD_VIDEO) or "").strip())
			except Exception as e:
				_jurnal("televizorul, dupa zap: %s" % e)
			finally:
				self.firTv = False
		_inFir(lucru)

	# ---- service events

	def laEveniment(self, ev, nav=None):
		try:
			from enigma import iPlayableService, iServiceInformation
		except ImportError:
			return
		if ev == iPlayableService.evStart:
			self.latime = self.inaltime = 0
			# In Auto mode, the zap text follows the previous channel's range (usually the same); hdrDupaGama
			# corrects it.
			if self.repornitPentruHdr:
				self.repornitPentruHdr = False      # our start, after gamma: the written text remains
			else:
				self.gamaHdr = self.gama if self.gamaStiuta else None
				self.cerutPentruHdr = False
			self.gama = 0
			self.opresteComparatia()
			self.opresteAlternarea()
			self.hdrLaZap()
			return
		marime = ev == iPlayableService.evVideoSizeChanged
		gama = ev == getattr(iPlayableService, "evVideoGammaChanged", None)
		if not (marime or gama):
			return
		service = nav.getCurrentService() if nav is not None else None
		info = service and service.info()
		if not info:
			return
		self.latime = max(0, info.getInfo(iServiceInformation.sVideoWidth))
		self.inaltime = max(0, info.getInfo(iServiceInformation.sVideoHeight))
		s_gama = getattr(iServiceInformation, "sGamma", None)
		if s_gama is not None:
			g = info.getInfo(s_gama)
			self.gama = g if g in (0, 1, 2, 3) else 0
			self.gamaStiuta = True
			if gama:
				self.hdrDupaGama(nav)
		if self.incercat:
			self.renunta()
		else:
			self.aplica()

	# ---- clocks

	def _pornesteTimer(self, nume, secunde, functie):
		if self.faTimer is None:
			return
		t = getattr(self, nume)
		if t is None:
			t = self.faTimer(functie)
			setattr(self, nume, t)
		t.start(int(secunde * 1000))

	def _opresteTimer(self, nume):
		t = getattr(self, nume)
		if t is not None:
			t.stop()


class _Timer(object):
	def __init__(self, functie):
		from enigma import eTimer
		self.t = eTimer()
		self.t.callback.append(functie)

	def start(self, ms):
		self.t.start(ms, True)

	def stop(self):
		self.t.stop()


_STARE = {"calitate": None, "sesiune": None}


def calitate():
	"""Receiver state (starts), or one made now (screen opened in tests without start)."""
	if _STARE["calitate"] is None:
		_STARE["calitate"] = _faCalitate()
	return _STARE["calitate"]


def _faCalitate():
	simulare = False
	try:
		from Components.SystemInfo import SystemInfo
		simulare = bool(SystemInfo.get("HdsVideoSimulation")) and not os.path.exists(CALE_PQ)
	except ImportError:
		pass
	try:
		from enigma import eTimer
		timer = _Timer if eTimer is not None else None
	except ImportError:
		timer = None
	return Calitate(simulare=simulare, timer=timer, asincron=True)


def disponibil():
	return calitate().oferit


# Screen rows for "Search settings" (Components/HdsCautaSetari.inregistreaza): row text, setting, words.
RANDURI_CAUTARE = (
	(N_("Reglajele după canal"), "config.hds_calitate.pornit", N_("calitate imagine profil")),
	(N_("Profil de culoare"), "config.hds_calitate.profil_culoare", N_("culori vii contrast natural imagine îmbunătățit")),
	(N_("Ieșire HDR"), "config.hds_calitate.iesire_hdr", "HDR HDR10 HLG SDR"),
	(N_("Claritate"), "", N_("claritate imagine ascuțire")),
	(N_("Reducerea zgomotului"), "", N_("zgomot purici")),
	(N_("Luminozitate"), "", ""),
	(N_("Contrast"), "", ""),
	(N_("Saturație"), "", N_("culori")),
)


def mutaReglajeleSimple():
	"""A board that had the simple page (Components/HdsReglajeImagine.py, config.hds_reglaje) and now gets this one: what
	the person had chosen there is copied once in all the SDR profiles. The old settings stay as they are."""
	from Components.config import config, ConfigSubsection, ConfigText, ConfigYesNo
	if "hds_reglaje" in config.content.items:
		return 0
	config.hds_calitate.din_simple = ConfigYesNo(default=False)
	if config.hds_calitate.din_simple.value:
		return 0
	config.hds_reglaje = ConfigSubsection()
	mutate = 0
	for cheie in CULORI + ("claritate",):
		vechi = ConfigText(default="")
		setattr(config.hds_reglaje, cheie, vechi)
		if not vechi.value.isdigit():
			continue
		v = str(max(0, min(100, int(round(int(vechi.value) / float(PAS))) * PAS)))
		for profil in PROFILURI:
			e = element(profil, cheie) if profil.endswith("_sdr") else None
			if e is not None:
				e.value = v
				e.save()
		mutate += 1
	if mutate:
		from Components.config import configfile
		config.hds_calitate.din_simple.value = True
		config.hds_calitate.din_simple.save()
		configfile.save()
		_jurnal("%d reglaje luate din pagina simpla" % mutate)
	return mutate


def publicaCapabilitatea():
	"""Settings and the SystemInfo rows (menu entries) only. MNV1812A: also called by the boot stage before the submenus
	are built (Components/HdsEtapaPornire.py), so Settings > Image is not remade after the interface; porneste() repeats it."""
	initConfig()
	c = calitate()
	if c.oferit and not c.simulare and not isinstance(c.driver, Driver) and hasattr(c.driver, "MODULE"):
		mutaReglajeleSimple()
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsCalitateImagine"] = c.oferit
		if c.oferit and not c.simulare:
			# old "Picture Sharpness" row (pep_scaler_sharpness) changes nothing on this board; sharpness is
			# here
			SystemInfo["CanScalerSharpness"] = False
	except ImportError:
		pass
	return c


def porneste(session):
	"""At interface boot, before the first channel: settings, SystemInfo, HDR output and link to services."""
	c = publicaCapabilitatea()
	_STARE["sesiune"] = session
	if not c.oferit:
		_jurnal("blocul de calitate al placii lipseste: meniul nu se arata")
		return c
	try:
		from Components import HdsCautaSetari
		HdsCautaSetari.inregistreaza("hds_calitate_imagine", RANDURI_CAUTARE)
	except Exception as e:
		_jurnal("Caută setări: %s" % e)
	nav = getattr(session, "nav", None)
	if c.hdrAsincron:
		c._hdrNav = nav
		if nav is not None:
			from Navigation import Navigation
			c._hdrExtensii = Navigation.playServiceExtensions
			if c.inainteDeRedare not in c._hdrExtensii:
				c._hdrExtensii.insert(0, c.inainteDeRedare)
		from Components.config import config
		for nume in ("hds_videomode", "hds_videorate_by_channel"):
			element = getattr(getattr(config, "av", None), nume, None)
			if element is not None and hasattr(element, "addNotifier") and element not in c._hdrNotificatori:
				element.addNotifier(c.invalideazaHdr, initial_call=False)
				c._hdrNotificatori.append(element)
		try:
			from twisted.internet import reactor
			reactor.addSystemEventTrigger("before", "shutdown", c.opresteHdr)
		except ImportError:
			pass
		c.pregatesteHdr()
	else:
		c.scrieHdr(forteaza=True)
	def standby(element=None):
		# written again with the first picture after standby, whatever the driver kept
		c.profilScris = None
		if c.culoare is not None:
			c.culoare.uita()
	try:
		from Components.config import config
		config.misc.standbyCounter.addNotifier(standby, initial_call=False)
	except (AttributeError, KeyError, ImportError):
		pass
	if nav is not None:
		def eveniment(ev):
			try:
				c.laEveniment(ev, nav)
			except Exception as e:
				_jurnal("la evenimentul %s: %s" % (ev, e))
		nav.event.append(eveniment)
	return c


# ---------------------------------------------------------------- chosen HDR output (screen and web)

def intrebareText(valoare):
	return _t("Imaginea se vede corect cu ieșirea HDR „%s”?") % numeIesireHdr(valoare)


def incearcaHdr(session, valoare, laSfarsit=None):
	"""New HDR output: written, channel restarted (platform program reads it on channel start), then prompt
	on TV; Yes = saved, No or no response in SECUNDE_INTREBARE = previous one, written and channel
	restarted. laSfarsit (kept, message) after response. Returns (started, message)."""
	from Components.config import config, configfile
	c = calitate()
	el = config.hds_calitate.iesire_hdr
	if valoare not in c.alegeriHdr():
		return False, _t("Televizorul acesta nu primește această ieșire HDR.")
	if c.intrebare is not None:
		return False, _t("Pe televizor așteaptă deja o întrebare.")
	inainte = el.saved_value if el.saved_value is not None else el.default
	if valoare == inainte:
		el.value = valoare
		c.scrieHdr()
		return True, _t("Ieșirea HDR era deja aceasta.")
	from Components import VideoOutput
	el.value = valoare
	c.scrieHdr()
	pe_ecran = VideoOutput.restartService(session.nav)
	c.intrebare = {"valoare": valoare, "inainte": inainte, "termen": c.ceas() + SECUNDE_INTREBARE}

	def raspuns(da):
		c.intrebare = None
		if da:
			el.value = valoare
			el.save()
			configfile.save()
			mesaj = _t("Păstrat: %s.") % numeIesireHdr(valoare)
		else:
			el.value = inainte
			el.save()
			c.scrieHdr()
			VideoOutput.restartService(session.nav)
			mesaj = _t("Ieșirea HDR nu a fost confirmată. A revenit cea de dinainte.")
		c.profilScris = None
		c.aplica()
		if laSfarsit is not None:
			laSfarsit(bool(da), mesaj)

	try:
		from Screens.MessageBox import MessageBox
		from Screens.VideoSetup import ModeQuestion
		text = intrebareText(valoare)
		if not pe_ecran:
			text = _t("Ieșirea HDR se folosește când pornește un canal. O păstrezi?")
		session.openWithCallback(raspuns, ModeQuestion, text, MessageBox.TYPE_YESNO, timeout=SECUNDE_INTREBARE,
			default=False)
	except Exception as e:
		_jurnal("intrebarea pe televizor: %s" % e)
		raspuns(False)
		return False, _t("Întrebarea nu s-a putut deschide pe televizor. A rămas ieșirea de dinainte.")
	return True, _t("Uită-te la televizor și răspunde la întrebare în %d de secunde.") % SECUNDE_INTREBARE


def implicite(profil=None):
	""""Back to defaults": factory values for a profile or for all (profile None), in unsaved
	settings."""
	for p in (PROFILURI if profil is None else (profil,)):
		for cheie, e in elementeProfil(p):
			e.value = str(FABRICA)
	if profil is None:
		from Components.config import config
		config.hds_calitate.profil_culoare.value = CULOARE_STANDARD


def salveaza():
	"""Module settings saved in the settings file (except HDR output, which is kept only after prompt), then
	current profile written again."""
	from Components.config import config, configfile
	schimbate = [e for e in toateElementele() if e is not config.hds_calitate.iesire_hdr and e.isChanged()]
	for e in schimbate:
		e.save()
	if schimbate:
		configfile.save()        # without any change, the settings file (eMMC) is not rewritten
	calitate().dupaSalvare()
	return len(schimbate)


def culoareSalvata():
	from Components.config import config
	e = config.hds_calitate.profil_culoare
	return e.saved_value if e.saved_value is not None else e.default


def pastreazaCuloarea(valoare):
	"""Color profile saved on its own (web page) and seen at once; other unsaved adjustments stay as they are."""
	from Components.config import config, configfile
	e = config.hds_calitate.profil_culoare
	e.value = valoare
	if e.isChanged():
		e.save()
		configfile.save()
	c = calitate()
	c.opresteAlternarea()
	c.culoareIncercata = None
	c.profilScris = None
	c.aplica()


def anuleaza():
	"""Unsaved settings put back (except HDR output, which goes through prompt) and driver to saved
	values."""
	from Components.config import config
	for e in toateElementele():
		if e is not config.hds_calitate.iesire_hdr:
			e.cancel()
	c = calitate()
	c.opresteComparatia()
	c.renunta()

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['_citesteText_direct', '_scrieText', 'porneste'])
