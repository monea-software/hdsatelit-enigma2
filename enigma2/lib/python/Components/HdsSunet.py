# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSunet.py: AC3 audio output and DTS to TV (HDMI) and optical output: "Auto" or "Manual".
#
# The driver has two switches, /proc/stb/audio/ac3 and /proc/stb/audio/dts, each with "downmix" (receiver
# decodes and sends stereo PCM) and "passthrough" (stream leaves unchanged; decoded by TV or soundbar). On
# HiSilicon (Dinobot drivers) AC3+ (E-AC3) it has no dedicated switch: it follows the ac3 switch.
#
# Manual: determines existing settings config.av.downmix_ac3 and config.av.downmix_dts (Components/AVSwitch.py). Auto:
# switches are set after the device connected via HDMI announces itself (EDID), read only from what the driver shows:
#   - /proc/msp/hdmi0_sink, AudioCap section (HiSilicon: NO.x blocks with CodeType and MaxChannelNum);
#   - Raw CEA-861 audio data from EDIDRawData or /proc/stb/hdmi/raw_edid.
#   - Without proc EDID, try the HiSilicon driver cache or a single connected DRM HDMI output.
#   A format passes through unchanged only if the device announces it with more than 2 channels; without valid
#   EDID, stereo. When the receiver's decoder for a format is missing (the "AUD LIB" section in /proc/msp/avplay00
#   has other libraries, but not this one), the format passes through unchanged if the device receives it,
# otherwise there is no other way. In Automatic, manual settings are not touched: they remain for "Manual". A human-made
# change to them (isChanged: value differs from saved) switches output to "Manual"; redoing them
# (cancel, load, boot) does not. Writing to /proc/stb/audio goes through AVSwitch.writeAudioChoice, only when the value
# differs from the file, and on HiSilicon of the last written (showiframe may react to each write; _faraCitireDriver
# says why not read). Reevaluation in Automatic: at boot, at setting change, and at each channel start (evStart,
# before sound starts), at most once at PAUZA_CITIRE_S after a valid read; after a read without EDID (TV off
# or not yet ready), at each channel start. On the SDK
# with a common Dolby switch, the track format chooses between the device's AC3 and E-AC3 capabilities.
# evUpdatedInfo brings initial info; selectTrack does not emit it, so screens explicitly announce track changed.
#
# status(): what is sent for the running track and why (info bar, screens, web interface); the type of a movie track
# (servicemp3: "audio/x-ac3", "E-AC-3"...) is brought to the channel names (felNormal). pistaPreferata():
# when AC3 actually leaves unchanged and track setting is on Yes, between tracks with the same language as the
# chosen track, AC3 passes first, then AC3+. A manual choice ("memorized" reason) does not change. The setting
# row is shown only when Components/HdsPisteLimbi.py calls it (pistaLegata, SystemInfo["HdsSunetPista"]).
# keep(): while working, a change of AC3 / DTS rows is remembered for Manual without touching the driver (web
# interface, when the same request also sets the output).
#
# DTS recoded in AC3 (from 0.4.0 image): GStreamer element hdsdtsac3 (recipe gstreamer1.0-plugin-hds-dts-ac3)
# receives movie DTS from dcaparse and outputs AC3 5.1; the dvbaudiosink patch (gstreamer1.0-plugin-dvbmediasink.bbappend)
# no longer receives audio/x-dts when SETARE_DTS_AC3 starts with "1", so decodebin puts the element between parser and
# sink, and the AC3 goes on the AC3 path (ac3 switch: unchanged on Auto with a TV that receives it or on Manual with AC3
# downmix on No). The sink reads the file at format negotiation: the change applies from the next movie. The
# config.av.hds_dts_ac3 setting (factory off: those who have DTS now see no change) and its row
# (SystemInfo["HdsSunetDtsAc3"]) exist only when the element is in the image; on 0.3.x nothing is seen and nothing is written.
# The file is written only when what it says differs from the setting (eMMC).
#
# The upper part does not import enigma: it is tested on PC with fake /proc trees (HDS_PROBA_SUNET = their root;
# /proc/stb/audio nodes come from AVSwitch.audioRoot, so from HDS_PROBA_STB_AUDIO).

from __future__ import absolute_import

import os
import re
import threading
import time

IESIRE_MANUAL = "manual"
IESIRE_AUTO = "auto"
IESIRE_IMPLICIT = IESIRE_MANUAL

DOWNMIX = "downmix"
TRECERE = "passthrough"
COMUTATOARE = ("ac3", "dts")

SINK = "proc/msp/hdmi0_sink"
EDID_BINAR = "proc/stb/hdmi/raw_edid"
HDMI_HI = "dev/hi_hdmi"
DRM = "sys/class/drm"
AVPLAY = ("proc/msp/avplay00", "proc/msp/avplay01")
SOUND = "proc/msp/sound0"
MAX_OCTETI = 65536
PAUZA_CITIRE_S = 20.0
PAUZA_DECODOARE_S = 600.0     # known decoders (AUD LIB) are re-read at most this often (FAH1612P)
PAUZA_STARE_S = 5.0          # stare() called frequently (bar, web): without EDID, it is re-read at most once every 5 s
ASTEPTARE_NAVIGARE_MS = 2000
INCERCARI_NAVIGARE = 90
# DTS transcoded to AC3: GStreamer plugin of the hdsdtsac3 element and the setting read by dvbaudiosink (relative to root)
ELEMENT_DTS_AC3 = "usr/lib/gstreamer-1.0/libgsthdsdtsac3.so"
SETARE_DTS_AC3 = "etc/enigma2/hds-dts-ac3"

# format names, as in enigma (lib/service/servicedvb.cpp: MPEG, AC3, AC3+, AAC, AAC-HE, DTS, DTS-HD, LPCM)
FORMATE_DRIVER = {
	"L-PCM": "PCM", "LPCM": "PCM", "PCM": "PCM", "AC3": "AC3", "EAC3": "AC3+", "E-AC3": "AC3+", "DDP": "AC3+",
	"DTS": "DTS", "DTS-HD": "DTS-HD", "DTSHD": "DTS-HD", "MAT": "TrueHD", "MLP": "TrueHD", "TRUEHD": "TrueHD",
	"AAC": "AAC", "MP3": "MP3", "MPEG1": "MPEG", "MPEG2": "MPEG", "DRA": "DRA",
}
# format codes from the CEA-861 audio block (Short Audio Descriptor)
FORMATE_CEA = {1: "PCM", 2: "AC3", 3: "MPEG", 4: "MP3", 5: "MPEG", 6: "AAC", 7: "DTS", 10: "AC3+", 11: "DTS-HD",
	12: "TrueHD"}
# device formats that open each switch
FORMATE_COMUTATOR = {"ac3": ("AC3",), "dts": ("DTS", "DTS-HD")}
# driver decoding libraries (libHA.AUDIO.<NAME>.decode.so) for each switch; PASSTHROUGH ones only
# wrap the stream, they do not decode
DECODOARE = {"ac3": ("AC33", "AC3", "DOLBYPLUS", "DDP", "EAC3", "MS12", "DOLBYMS12"), "dts": ("DTSS", "DTS", "DTSHD", "DTSM6")}

FELURI_AC3 = ("AC3", "AC3+")
FELURI_DTS = ("DTS", "DTS-HD")
NUME_FEL = {"MPEG": "MP2", "AC3": "AC3", "AC3+": "AC3+", "AAC": "AAC", "AAC-HE": "HE-AAC", "DTS": "DTS",
	"DTS-HD": "DTS-HD", "LPCM": "PCM"}
# movie tracks (lib/service/servicemp3.cpp): description is the GStreamer caps name ("audio/x-ac3") or the codec label
# given by the demuxer ("AC-3 (ATSC A/52)", "E-AC-3", "DTS-HD MA"); the beginning is compared, in the order
# here (longest first)
FELURI_FILM = (("AUDIO/X-EAC3", "AC3+"), ("AUDIO/X-AC3", "AC3"), ("AUDIO/X-DTS", "DTS"), ("E-AC-3", "AC3+"),
	("E-AC3", "AC3+"), ("EAC3", "AC3+"), ("AC-3", "AC3"), ("DTS-HD", "DTS-HD"), ("DTS", "DTS"))


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon display."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# reason texts (reason code -> text); %(format)s = format name, %(channels)s = "5.1"
MOTIVE = {
	"tv-primeste": N_("Televizorul primește %(format)s (până la %(canale)s) și îl decodează el."),
	"tv-nu-primeste": N_("Televizorul nu primește %(format)s, deci receptorul îl decodează și trimite stereo."),
	"tv-stereo": N_("Televizorul primește %(format)s numai stereo, deci receptorul îl decodează el."),
	"fara-edid": N_("Televizorul nu a spus ce sunet primește (poate e stins), deci receptorul trimite stereo."),
	"fara-decodor-tv": N_("Receptorul nu are decodor pentru %(format)s; sunetul pleacă neschimbat și îl decodează televizorul."),
	"fara-decodor": N_("Receptorul nu are decodor pentru %(format)s, iar televizorul nu îl primește: pista aceasta poate fi fără sunet. Alege altă pistă de sunet."),
	"manual-trecere": N_("Manual: %(rand)s este pe Nu, deci sunetul pleacă neschimbat."),
	"manual-trecere-fara-tv": N_("Manual: %(rand)s este pe Nu, dar televizorul nu anunță %(format)s. Dacă nu se aude, pune Ieșirea sunetului pe Automat."),
	"manual-downmix": N_("Manual: %(rand)s este pe Da, deci receptorul îl decodează și trimite stereo."),
	"aac": N_("Receptorul decodează AAC și trimite stereo."),
	"mp2": N_("Sunetul MP2 are cel mult două canale."),
	"alt": N_("Receptorul decodează sunetul și trimite stereo."),
}
TEXT_TRIMIS = N_("Sunet: %s, trimis neschimbat la televizor")
TEXT_DECODAT = N_("Sunet: %s, decodat în receptor, stereo")
TEXT_STEREO = N_("Sunet: %s, stereo")
TEXT_VOLUM = N_("Volumul se reglează de la televizor sau de la bara de sunet.")
TEXT_MESAJ_TRECERE = N_("Sunetul AC3 pleacă acum neschimbat spre televizor. Volumul se reglează de la televizor sau de la bara de sunet.")
TEXT_DOLBY_LIPSA = N_("Sunetul Dolby încă nu este decodat pe acest model.")
RAND_COMUTATOR = {"ac3": "AC3 downmix", "dts": "DTS downmix"}
DOLBY_COMUN = N_("Dolby Digital / Dolby Digital+ în stereo")
AJUTOR_DOLBY_COMUN = N_("Da: AC3 și E-AC3 sunt decodate în receptor și trimise stereo. Nu: pleacă neschimbate prin HDMI spre televizor sau amplificator. Dolby Atmos se verifică separat cu o sursă și un sistem audio compatibile.")

# what was read and what was written (memory only)
_STARE = {"tv": None, "tv_t": 0.0, "tv_valid": False, "decodoare": None, "decizie": None, "scris": {}, "nav": None,
	"incercari": 0, "ceas": None, "aplic": False, "pornit": False, "pastreaza": False, "pista_legata": False,
	"dolby_comun": None}


# ---------------------------------------------------------------- reading (clean, without enigma)

def radacina():
	return os.environ.get("HDS_PROBA_SUNET") or "/"


def _cale(rad, relativ):
	return os.path.join(rad or radacina(), relativ)


def _citeste(cale, binar=False):
	try:
		with open(cale, "rb") as f:
			date = f.read(MAX_OCTETI)
	except (IOError, OSError):
		return None
	if binar:
		return date
	try:
		return date.decode("utf-8", "replace")
	except Exception:
		return None


# /proc reads of the HiSilicon driver (/proc/msp/avplay00 and the others, /proc/hisi, /proc/stb/hdmi) are done ONLY
# in a background thread: on Octagon SF8008 reading of /proc/msp/avplay00 remained blocked in kernel, on the main
# thread, and the watchdog stopped the unresponsive interface. The main thread waits for the read at most
# ASTEPTARE_CITIRE_S (a good /proc read takes under a millisecond), then uses what was already read (None = unknown).
# A read that does not finish within TIMP_CITIRE_S marks the driver "blocked" for as long as that read is still running:
# no new thread is started (stuck threads would pile up) and the sound is decided as without data (decoder assumed
# present). Once the read ends, even late, the driver is read again (FAH1612P, AS1034 viper4k: one slow read under
# boot load, 1.2 s on /proc/msp/avplay00, used to leave Automatic without the TV EDID until the interface
# restarted; same rule as Components/HdsProcFundal.py). One read thread at a time.
PROC_IN_FUNDAL = ("proc/msp/", "proc/hisi/", "proc/stb/hdmi/")
ASTEPTARE_CITIRE_S = 0.2
TIMP_CITIRE_S = 1.0
_FUNDAL = {"fir": None, "pornit_t": 0.0, "blocat": False, "citite": {}}
_FUNDAL_LACAT = threading.Lock()


def citireBlocata():
	"""True while a driver read from /proc has not answered for more than TIMP_CITIRE_S (until it ends)."""
	_verificaFirul()
	return _FUNDAL["blocat"]


def _verificaFirul():
	fir = _FUNDAL["fir"]
	if fir is None or not fir.is_alive():
		if _FUNDAL["blocat"]:
			# the slow read has ended: read the driver again (FAH1612P)
			_FUNDAL["blocat"] = False
			print("[HdsSunet] citirea din /proc a driverului s-a terminat (%s): citesc din nou driverul"
				% getattr(fir, "hds_cale", "?"))
		return
	if not _FUNDAL["blocat"] and time.time() - _FUNDAL["pornit_t"] > TIMP_CITIRE_S:
		_FUNDAL["blocat"] = True
		print("[HdsSunet] citirea din /proc a driverului nu raspunde de %.1f s (%s): nu mai citesc cat timp nu se termina"
			% (time.time() - _FUNDAL["pornit_t"], getattr(fir, "hds_cale", "?")))


def _citesteInFir(cale, binar, cititor):
	t0 = time.time()
	date = cititor(cale) if cititor else _citeste(cale, binar)
	durata = time.time() - t0
	if cititor:
		threading.current_thread().hds_date = date
	else:
		with _FUNDAL_LACAT:
			_FUNDAL["citite"][(cale, binar)] = date
	if durata > TIMP_CITIRE_S:
		# logged only; the driver is not blocked for the rest of the session (FAH1612P)
		print("[HdsSunet] citirea lui %s a durat %.1f s" % (cale, durata))


def _citesteProc(cale, binar=False, cititor=None):
	"""Share one bounded worker for driver files and the optional HDMI reader."""
	_verificaFirul()
	if not _FUNDAL["blocat"]:
		fir = _FUNDAL["fir"]
		if fir is None or not fir.is_alive():
			fir = threading.Thread(target=_citesteInFir, args=(cale, binar, cititor), name="HdsSunetProc")
			fir.daemon = True
			fir.hds_cale = cale
			_FUNDAL["fir"], _FUNDAL["pornit_t"] = fir, time.time()
			fir.start()
			fir.join(ASTEPTARE_CITIRE_S)
			_verificaFirul()
			if cititor and not fir.is_alive() and not _FUNDAL["blocat"]:
				return getattr(fir, "hds_date", None)
	if cititor:
		return None  # Never reuse the previous sink after a timeout.
	with _FUNDAL_LACAT:
		return _FUNDAL["citite"].get((cale, binar))


def _citesteDriver(rad, relativ, binar=False):
	"""A /proc tree file: driver files (PROC_IN_FUNDAL) via background thread, others directly."""
	cale = _cale(rad, relativ)
	if relativ.startswith(PROC_IN_FUNDAL) and threading.current_thread() is threading.main_thread():
		return _citesteProc(cale, binar)
	return _citeste(cale, binar)


def _sectiune(text, nume):
	"""Text between the "---- <name> ----" header and the next header, or None."""
	m = re.search(r"-{3,}\s*" + re.escape(nume) + r"\s*-{3,}[^\n]*\n", text or "")
	if not m:
		return None
	rest = text[m.end():]
	n = re.search(r"^\s*-{3,}", rest, re.M)
	return rest[:n.start()] if n else rest


def _adauga(rez, fmt, canale):
	if not fmt:
		return
	vechi = rez.get(fmt)
	if vechi is None or (canale or 0) > vechi:
		rez[fmt] = canale or 0


def formateDinSink(text):
	"""AudioCap section from /proc/msp/hdmi0_sink -> {"PCM": 2, "AC3": 6, "AC3+": 6}; {} when EDID is valid
	but without section; None when driver says EDID is invalid or file is missing."""
	if not text:
		return None
	if re.search(r"CapIsValid\s*:\s*NO\b", text) or re.search(r"CapFromSink\s*:\s*NO\b", text):
		return None
	bloc = _sectiune(text, "AudioCap")
	if bloc is None:
		return {}
	rez = {}
	for parte in re.split(r"NO\.\d+\s*:", bloc):
		m = re.search(r"CodeType\s*:\s*(\S+)", parte)
		if not m:
			continue
		cod = m.group(1).strip().upper()
		fmt = FORMATE_DRIVER.get(cod, cod)
		c = re.search(r"MaxChannelNum\s*:\s*(\d+)", parte)
		_adauga(rez, fmt, int(c.group(1)) if c else 0)
	return rez


def edidDinText(text):
	"""EDID bytes from the EDIDRawData section of hdmi0_sink ("0x00,0xff,..."), or b"" when missing."""
	bloc = _sectiune(text or "", "EDIDRawData")
	if not bloc:
		return b""
	octeti = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", bloc)]
	return bytes(bytearray(octeti))


def formateDinEdid(date):
	"""Audio block from CEA-861 extensions of a raw EDID -> {"PCM": 2, "AC3": 6, ...}; None when EDID is missing or lacks
	the correct header; {} when it lacks CEA extension or audio block."""
	if not date or len(date) < 128:
		return None
	date = bytearray(date)
	if date[0:8] != bytearray(b"\x00\xff\xff\xff\xff\xff\xff\x00"):
		return None
	rez = {}
	for start in range(128, len(date) - 127, 128):
		bloc = date[start:start + 128]
		if bloc[0] != 0x02:
			continue
		sfarsit = bloc[2]
		if sfarsit < 4 or sfarsit > 127:
			continue
		i = 4
		while i < sfarsit:
			antet = bloc[i]
			eticheta, lungime = (antet >> 5) & 7, antet & 0x1f
			if eticheta == 1:
				for j in range(i + 1, min(i + 1 + lungime, sfarsit) - 2, 3):
					cod = (bloc[j] >> 3) & 0x0f
					_adauga(rez, FORMATE_CEA.get(cod), (bloc[j] & 7) + 1)
			i += 1 + lungime
	return rez


def _edidHi(cale):
	"""Read port zero's cached EDID without starting a session or forcing a DDC refresh."""
	try:
		import fcntl
		import struct
		# Hi3798 HDMI_READ_EDID: port, valid byte + padding, length, 512 bytes.
		buf = bytearray(524)
		with open(cale, "rb", buffering=0) as f:
			if fcntl.ioctl(f.fileno(), 0xc20c2319, buf) != 0:
				return None
		valid, size = struct.unpack_from("<B3xI", buf, 4)
		if valid == 1 and 128 <= size <= 512:
			return buf[12:12 + size]
	except (ImportError, OSError):
		pass
	return None


def _edidValid(date):
	"""Reject incomplete or corrupt blocks before considering passthrough."""
	return (date is not None and len(date) >= 128 and date[:8] == b"\x00\xff\xff\xff\xff\xff\xff\x00"
		and len(date) == 128 * (1 + date[126])
		and all(sum(date[i:i + 128]) % 256 == 0 for i in range(0, len(date), 128)))


def _edidAlternativ(rad):
	"""Prefer the SDK cache, then try a single connected DRM HDMI output."""
	cale = _cale(rad, HDMI_HI)
	if os.path.exists(cale):
		date = _edidHi(cale)
		if _edidValid(date):
			return date
	drm = _cale(rad, DRM)
	try:
		ports = [os.path.join(drm, n) for n in os.listdir(drm)
			if re.match(r"^card\d+-HDMI-[AB]-\d+$", n)]
	except OSError:
		return None
	active = [p for p in ports if (_citeste(os.path.join(p, "status")) or "").strip() == "connected"]
	if len(active) != 1:
		return None
	date = _citeste(os.path.join(active[0], "edid"), binar=True)
	return date if _edidValid(date) else None


def formateTv(rad=None):
	"""Return HDMI audio formats and channel counts, or None for an unknown sink."""
	text = _citesteDriver(rad, SINK)
	rez = formateDinSink(text)
	if rez:
		return rez
	if text is not None and rez is None:
		return None             # HiSilicon driver says it has no valid EDID
	edid = edidDinText(text) if text else b""
	if not edid:
		edid = _citesteDriver(rad, EDID_BINAR, binar=True) or b""
	if not edid and (os.path.exists(_cale(rad, HDMI_HI)) or os.path.isdir(_cale(rad, DRM))):
		edid = _citesteProc(rad or radacina(), binar=True, cititor=_edidAlternativ)
	din_edid = formateDinEdid(edid)
	if din_edid:
		return din_edid
	return rez if rez is not None else din_edid


def _decodoareMsp(rad=None):
	"""{"ac3": True/False/None, "dts": ...}: if the driver has the decoder for each switch, from "AUD LIB" (avplay00).
	None = unknown (missing file, empty list)."""
	rez = dict((n, None) for n in COMUTATOARE)
	for rel in AVPLAY:
		text = _citesteDriver(rad, rel)
		if not text:
			continue
		bloc = _sectiune(text, "AUD LIB")
		if bloc is None:
			continue
		nume = set(n.upper() for n in re.findall(r"libHA\.AUDIO\.([A-Za-z0-9_]+)\.(?:decode|codec)\.so", bloc))
		if not nume:
			continue
		for n in COMUTATOARE:
			rez[n] = any(d in nume for d in DECODOARE[n])
		return rez
	return rez


def decodoare(rad=None):
	rez = _decodoareMsp(rad)
	if rez.get("ac3") is None and faraDolby(rad):
		rez["ac3"] = False
	return rez


BIBLIOTECI_PLACA = "usr/lib/hisilicon"     # ZGEMMA H8 (h8): platform decoders, without /proc/msp
_FARA_DOLBY = {}
DECODOR_MULTI = "MULTI"
OPENSSL_10 = ("libssl.so.1.0.0", "libcrypto.so.1.0.0")
LOCURI_OPENSSL_10 = (BIBLIOTECI_PLACA, "usr/lib", "lib")


def _stivaSDK(cale):
	"""Check the ARM32 program headers without executing vendor code."""
	import struct
	try:
		with open(cale, "rb") as f:
			h = f.read(52)
			if len(h) != 52 or h[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<HH", h, 16) != (3, 40):
				return False
			inceput, = struct.unpack_from("<I", h, 28)
			pas, numar = struct.unpack_from("<HH", h, 42)
			if inceput < 52 or not 32 <= pas <= 256 or not 1 <= numar <= 4096:
				return False
			f.seek(inceput)
			tabel = f.read(pas * numar)
		if len(tabel) != pas * numar:
			return False
		stive = [struct.unpack_from("<I", tabel, p + 24)[0] for p in range(0, len(tabel), pas)
			if struct.unpack_from("<I", tabel, p)[0] == 0x6474e551]
		return stive == [6]
	except (OSError, ValueError, struct.error):
		return False


def multiSeIncarca(rad=None, numaiOEM=False):
	"""Respect the driver's lookup order. A bad OEM copy shadows the system copy."""
	baza = _cale(rad, BIBLIOTECI_PLACA)
	# The new SDK uses unversioned names in its own directory only.
	if not os.path.isfile(os.path.join(baza, OPENSSL_10[0])) and os.path.isfile(os.path.join(baza, "libssl.so")):
		return all(_stivaSDK(os.path.join(baza, n)) for n in ("libssl.so", "libcrypto.so"))
	locuri = (BIBLIOTECI_PLACA,) if numaiOEM else LOCURI_OPENSSL_10
	for nume in OPENSSL_10:
		for loc in locuri:
			cale = _cale(rad, os.path.join(loc, nume))
			if os.path.isfile(cale):
				if not _stivaSDK(cale):
					return False
				break
		else:
			return False
	return True


# What the driver process actually loaded (hidden, /dev/exe): it loads the board's HA decoders at startup, so its
# maps show if MULTI could be loaded. On ZGEMMA H8.2H Plus, the SDK's OpenSSL 1.0 is named libssl.so / libcrypto.so
# (no suffix), on H8 SE and H9 libssl.so.1.0.0: file names are not enough, the process tells the truth.
MAPS_DECODOR_HA = "libHA.AUDIO."
MAPS_MULTI = "libHA.AUDIO.MULTI."
MAPS_MAX_OCTETI = 1048576


MULTI_NEVAZUT = "nevazut"


def multiIncarcat(rad=None):
	"""True when a process with libHA.AUDIO decoders loaded (driver process) also has MULTI in maps, False when
	it has HA decoders but not MULTI (could not load), MULTI_NEVAZUT when there are processes but none have HA decoders
	yet (driver process hasn't loaded them yet: unknown), None only when root has no processes at all (test roots,
	unpacked images)."""
	proc = _cale(rad, "proc")
	try:
		pids = [p for p in os.listdir(proc) if p.isdigit()]
	except OSError:
		pids = []
	if not pids:
		return None
	vazut = False
	for p in pids:
		try:
			with open(os.path.join(proc, p, "maps"), "rb") as f:
				text = f.read(MAPS_MAX_OCTETI).decode("latin-1")
		except (IOError, OSError):
			continue
		if MAPS_DECODOR_HA not in text:
			continue
		if MAPS_MULTI in text:
			return True
		vazut = True
	return False if vazut else MULTI_NEVAZUT


def faraDolby(rad=None):
	"""True when the board has no AC-3 / E-AC-3 decoder: AUD LIB (avplay00) says ac3 False, or, without /proc/msp (ZGEMMA
	H8.2H Plus, measured at DLB1), in usr/lib/hisilicon there are libHA.AUDIO.*.decode.so decoders but no Dolby
	(only AC3PASSTHROUGH), and MULTI is missing or not loaded. If MULTI loaded, the driver process says so
	(multiIncarcat, its maps); as long as the process hasn't loaded the decoders, the answer is "no Dolby" and is not
	remembered; only on roots without processes (test roots, unpacked images) do files OpenSSL 1.0 (multiSeIncarca)
	decide. Libraries are read only without /proc/msp; with /proc/msp and AUD LIB not yet read, the answer is False and
	not remembered. A certain answer is found once per boot (libraries do not change while the interface runs)."""
	cheie = rad or radacina()
	if cheie in _FARA_DOLBY:
		return _FARA_DOLBY[cheie]
	d = _decodoareMsp(rad).get("ac3")
	if d is not None:
		rez = not d
	elif os.path.isdir(_cale(rad, "proc/msp")):
		return False
	else:
		try:
			nume = os.listdir(_cale(rad, BIBLIOTECI_PLACA))
		except OSError:
			nume = []
		dec = set(m.group(1).upper() for m in
			(re.match(r"libHA\.AUDIO\.([A-Za-z0-9_]+)\.(?:decode|codec)\.so$", n) for n in nume) if m)
		multi = DECODOR_MULTI in dec
		incarcat = multiIncarcat(rad) if multi else False
		if incarcat is None:
			# With no live process, the files may change between probes.
			return bool(dec) and not any(x in dec for x in DECODOARE["ac3"]) and not multiSeIncarca(rad)
		elif incarcat is MULTI_NEVAZUT:
			# driver process hasn't loaded decoders yet: "no Dolby" (MPEG track, as is certain), not remembered
			return not any(x in dec for x in DECODOARE["ac3"])
		rez = bool(dec) and not any(x in dec for x in DECODOARE["ac3"]) and not incarcat
	_FARA_DOLBY[cheie] = rez
	return rez


def pistaFaraDolby(piste, index, curenta, motiv=None, rad=None):
	"""After language-based selection (index None = remains `curenta`): on a board without Dolby decoder, with AC-3 decoded by the
	receiver (switch ac3 is not on passthrough), track AC3 / AC3+ chosen is mute (DVB channels do not pass through FFmpeg). Then
	a track that is not Dolby, first with the same primary language, then any (without audio description); without another track,
	`index` unchanged."""
	if not piste or not faraDolby(rad) or efectiv("ac3") == TRECERE:
		return index
	ales = index if index is not None else curenta
	pista = None
	for p in piste:
		if p.get("index") == ales:
			pista = p
			break
	if pista is None or (pista.get("fel") or "").upper() not in FELURI_AC3:
		return index
	limba = _limbaPistei(pista)
	cand = [p for p in piste if (p.get("fel") or "").upper() not in FELURI_AC3 and not p.get("descriere")]
	if not cand:
		return index
	cand.sort(key=lambda p: (0 if limba and _limbaPistei(p) == limba else 1, p.get("index")))
	return cand[0]["index"]


def formatIesire(rad=None):
	"""What the driver shows is currently going out on HDMI and optical (/proc/msp/sound0: "DataFormat(PCM)"):
	{"hdmi": "PCM", "optic": "PCM"}, with None where unknown."""
	text = _citesteDriver(rad, SOUND) or ""
	rez = {"hdmi": None, "optic": None}
	for cheie, eticheta in (("hdmi", "HDMI"), ("optic", "SPDIF")):
		m = re.search(eticheta + r"\s+Status\s*:[^\n]*?DataFormat\(([^)]*)\)", text)
		if m:
			rez[cheie] = m.group(1).strip() or None
	return rez


def textCanale(n):
	if not n:
		return u""
	return {1: u"mono", 2: u"stereo", 3: u"2.1", 6: u"5.1", 7: u"6.1", 8: u"7.1"}.get(int(n), u"%d" % int(n))


def textTv(tv):
	""""PCM stereo, AC3 5.1, AC3+ 5.1" (only format names and channels announced by the device)."""
	if not tv:
		return u""
	ordine = ("PCM", "AC3", "AC3+", "DTS", "DTS-HD", "TrueHD", "AAC", "MPEG", "MP3")
	chei = sorted(tv.keys(), key=lambda k: (ordine.index(k) if k in ordine else len(ordine), k))
	return u", ".join((u"%s %s" % (k, textCanale(tv[k]))).strip() for k in chei)


# ---------------------------------------------------------------- the decision (clean)

def decide(tv, dec=None, fel=None):
	"""Auto: {"ac3": (value, reason, format), "dts": (...)}. tv = formateTv() (None = unknown); dec =
	decodoare() (None or None values = decoder assumed present). type is the common Dolby control track."""
	dec = dec or {}
	rez = {}
	for n in COMUTATOARE:
		formate = ("AC3+",) if n == "ac3" and felNormal(fel) == "AC3+" else FORMATE_COMUTATOR[n]
		fmt = formate[0]
		anuntat = bool(tv) and any(f in tv for f in formate)
		canale = max([tv.get(f) or 0 for f in formate if f in tv] + [0]) if anuntat else 0
		fara_decodor = dec.get(n) is False
		if fara_decodor:
			rez[n] = (TRECERE, "fara-decodor-tv", fmt) if anuntat else (DOWNMIX, "fara-decodor", fmt)
		elif tv is None:
			rez[n] = (DOWNMIX, "fara-edid", fmt)
		elif anuntat and canale > 2:
			rez[n] = (TRECERE, "tv-primeste", fmt)
		elif anuntat:
			rez[n] = (DOWNMIX, "tv-stereo", fmt)
		else:
			rez[n] = (DOWNMIX, "tv-nu-primeste", fmt)
	return rez


def felNormal(fel):
	"""track type with channel names (AC3, AC3+, DTS, DTS-HD...), and for movie tracks (FELURI_FILM)"""
	fel = (fel or "").strip().upper()
	if fel in NUME_FEL:
		return fel
	for inceput, nume in FELURI_FILM:
		if fel.startswith(inceput):
			return nume
	return fel


def comutatorPentru(fel):
	fel = felNormal(fel)
	if fel in FELURI_AC3:
		return "ac3"
	if fel in FELURI_DTS:
		return "dts"
	return None


def areDtsAc3(rad=None):
	"""True when the image has the hdsdtsac3 element (from 0.4.0): only then the setting and its row exist"""
	return os.path.isfile(_cale(rad, ELEMENT_DTS_AC3))


def dtsAc3Scris(rad=None):
	"""What dvbaudiosink sees now: True when the setting file starts with "1" (missing = off)"""
	date = _citeste(_cale(rad, SETARE_DTS_AC3), binar=True)
	return bool(date) and date[:1] == b"1"


def scrieDtsAc3(pornit, rad=None):
	"""File for dvbaudiosink ("1" / "0"), written (.new, then moved over) only when what it says differs from `pornit`:
	stopped without file writes nothing. True if written."""
	pornit = bool(pornit)
	if dtsAc3Scris(rad) == pornit:
		return False
	cale = _cale(rad, SETARE_DTS_AC3)
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(b"1\n" if pornit else b"0\n")
		os.replace(nou, cale)
	except (IOError, OSError) as e:
		print("[HdsSunet] DTS recodat in AC3: %s nu s-a scris: %s" % (cale, e))
		return False
	print("[HdsSunet] DTS recodat in AC3: %s" % ("pornit" if pornit else "oprit"))
	return True


def _laSchimbareaDtsAc3(element):
	scrieDtsAc3(element.value)


def textMotiv(cod, fmt=u"", canale=0, rand=u""):
	sablon = MOTIVE.get(cod)
	if not sablon:
		return u""
	try:
		return _t(sablon) % {"format": fmt, "canale": textCanale(canale) or u"5.1", "rand": _t(rand)}
	except Exception:
		return _t(sablon)


# ---------------------------------------------------------------- settings and writing (with enigma, late imports)

def _config():
	from Components.config import config
	return config


def _setare(nume):
	try:
		return getattr(_config().av, nume)
	except Exception:
		return None


def areComutatoare():
	try:
		from Components.AVSwitch import AUDIO_CHOICES
	except Exception:
		return False
	return any(DOWNMIX in (AUDIO_CHOICES.get(n) or ()) and TRECERE in (AUDIO_CHOICES.get(n) or ()) for n in COMUTATOARE)


def dolbyComun():
	"""HiSilicon SDK with a single switch for AC3/E-AC3, without a distinct ac3plus
	node. Detection once per boot; driver audio nodes are not read."""
	if _STARE["dolby_comun"] is not None:
		return _STARE["dolby_comun"]
	try:
		from Components.AVSwitch import AUDIO_CHOICES, audioRoot
		alegeri = AUDIO_CHOICES.get("ac3") or ()
		_STARE["dolby_comun"] = (os.path.isdir(_cale(None, BIBLIOTECI_PLACA))
			and not os.path.exists(os.path.join(audioRoot(), "ac3plus"))
			and DOWNMIX in alegeri and TRECERE in alegeri)
		return _STARE["dolby_comun"]
	except Exception:
		return False


def randDolby():
	"""Label and help for the same switch, for AUDIO and web."""
	if dolbyComun():
		return DOLBY_COMUN, AJUTOR_DOLBY_COMUN
	return RAND_COMUTATOR["ac3"], None


def initConfig():
	"""New settings, before AC3 / DTS downmix settings (Components/AVSwitch.InitAVSwitch), without notifiers."""
	from Components.config import config, ConfigSelection, ConfigYesNo
	from Components.SystemInfo import SystemInfo
	# short labels (Setup list has 1176 px even for enlarged letters); what each means is told by the row description. Texts
	# remain untranslated: setting is done at boot, before the language is active, and ConfigSelection and the web
	# page translate them upon display.
	config.av.hds_sunet_iesire = ConfigSelection(choices=[
		(IESIRE_AUTO, N_("Automat")),
		(IESIRE_MANUAL, N_("Manual"))], default=IESIRE_IMPLICIT)
	config.av.hds_sunet_pista51 = ConfigYesNo(default=True)
	config.av.hds_sunet_mesaj = ConfigYesNo(default=False)
	SystemInfo["HdsSunet"] = areComutatoare()
	SystemInfo["HdsDolbyComun"] = dolbyComun()
	_STARE["pista_legata"] = SystemInfo["HdsSunet"] and _pistaLegataAcum()
	SystemInfo["HdsSunetPista"] = _STARE["pista_legata"]
	# DTS transcoded to AC3: only with the element in the image; the notifier makes the file like the setting even at boot (e.g.,
	# after a copy of settings is restored), without writing when already the same
	SystemInfo["HdsSunetDtsAc3"] = False
	try:
		if areDtsAc3():
			config.av.hds_dts_ac3 = ConfigYesNo(default=False)
			config.av.hds_dts_ac3.addNotifier(_laSchimbareaDtsAc3, initial_call=True)
			SystemInfo["HdsSunetDtsAc3"] = True
	except Exception as e:
		print("[HdsSunet] DTS recodat in AC3: %s" % e)


def _pistaLegataAcum():
	"""True when Components/HdsPisteLimbi.py calls pistaPreferata during track selection (_pista51 function);
	without it the "Choose AC3 track yourself" row would have no effect, so it is not shown on TV or web"""
	try:
		from Components import HdsPisteLimbi
	except Exception:
		return False
	return hasattr(HdsPisteLimbi, "_pista51")


def pistaLegata():
	return bool(_STARE.get("pista_legata"))


class pastreaza(object):
	"""with pastreaza(): a change in AC3 / DTS downmix rows made in the meantime does not write to the driver and
	does not switch output to Manual (laSchimbareDeMana); the value remains for Manual. Afterwards, switches
	are set only once (apply or output notifier)."""

	def __enter__(self):
		_STARE["pastreaza"] = True
		return self

	def __exit__(self, *a):
		_STARE["pastreaza"] = False
		return False


def automat():
	el = _setare("hds_sunet_iesire")
	return el is not None and el.value == IESIRE_AUTO and areComutatoare()


def _faraCitireDriver():
	"""On HiSilicon, files in /proc/stb/audio are not read: on some SF8008 boards, the hi_dvb read function stops the kernel
	(proc_audio_ac3_read, NULL pointer; report 481062, 0.6.26). The enigma2 main thread dies at boot, the process remains
	zombie and the screen black. What is in the switch is the last value written by the image (AVSwitch.AUDIO_SCRIS)."""
	return os.path.isdir(_cale(None, "proc/msp"))


def _valoareNod(nume):
	try:
		if nume == "ac3":
			try:
				from Components import HdsIesireMeson
			except ImportError:
				HdsIesireMeson = None
			if HdsIesireMeson is not None and HdsIesireMeson.audioActiv():
				return HdsIesireMeson.audioCiteste()
		from Components.AVSwitch import AUDIO_SCRIS, audioRoot
		if _faraCitireDriver():
			return AUDIO_SCRIS.get(nume)
		with open(os.path.join(audioRoot(), nume)) as f:
			return f.read().strip()
	except Exception:
		return None


def efectiv(nume):
	"""What is currently in the switch: DOWNMIX, PASS or None (no switch)."""
	v = _valoareNod(nume)
	if v in (DOWNMIX, TRECERE):
		return v
	return _STARE["scris"].get(nume)


def _scrie(nume, valoare):
	"""Writes to the switch only when it differs from what is there. True if written."""
	try:
		from Components.AVSwitch import AUDIO_CHOICES, writeAudioChoice
	except Exception:
		return False
	if valoare not in (AUDIO_CHOICES.get(nume) or ()):
		return False
	if _valoareNod(nume) == valoare:
		_STARE["scris"][nume] = valoare
		return False
	if writeAudioChoice(nume, valoare):
		_STARE["scris"][nume] = valoare
		return True
	return False


def _mesajVolum():
	"""Once per receiver: at the first pass of AC3 audio to pass-through."""
	el = _setare("hds_sunet_mesaj")
	if el is None or el.value:
		return
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(_t(TEXT_MESAJ_TRECERE), MessageBox.TYPE_INFO, 15, "HdsSunetVolum")
	except Exception as e:
		print("[HdsSunet] mesajul despre volum: %s" % e)
		return
	el.value = True
	el.save()


def valoriManuale():
	rez = {}
	for n in COMUTATOARE:
		el = _setare("downmix_" + n)
		if el is not None:
			rez[n] = DOWNMIX if el.value else TRECERE
	return rez


def citesteTv(fortat=False, acum=None, pauzaInvalid=0.0):
	"""Device formats, re-read at most once every PAUZA_CITIRE_S after a valid read and at most once every
	`pauzaInvalid` seconds after one without EDID (forced = anyway)."""
	acum = time.time() if acum is None else acum
	trecut = acum - _STARE["tv_t"]
	if (fortat or not _STARE["tv_t"] or trecut < 0 or trecut >= PAUZA_CITIRE_S
			or (not _STARE["tv_valid"] and trecut >= pauzaInvalid)):
		tv = formateTv()
		_STARE["tv"], _STARE["tv_t"], _STARE["tv_valid"] = tv, acum, tv is not None
		# The decoders (AUD LIB in /proc/msp/avplay00) are loaded by the driver and do not change on a zap: once known,
		# they are re-read at most every PAUZA_DECODOARE_S, not on every channel start (FAH1612P: on viper4k each zap
		# re-read avplay00 with a 0.2 s wait on the main thread).
		cunoscute = _STARE["decodoare"] is not None and any(v is not None for v in _STARE["decodoare"].values())
		vechime = acum - _STARE.get("decodoare_t", 0.0)
		if not cunoscute or vechime < 0 or vechime >= PAUZA_DECODOARE_S:
			dec = decodoare()
			if any(v is not None for v in dec.values()) or _STARE["decodoare"] is None:
				_STARE["decodoare"] = dec
				if any(v is not None for v in dec.values()):
					_STARE["decodoare_t"] = acum
	return _STARE["tv"]


def aplica(fortat=False, acum=None, laPornire=False, fel=None):
	"""Sets switches according to setting: in Auto according to connected device, in Manual according to AC3 / DTS
	downmix rows. Returns {name: desired value}. At boot (before interface) no message is set."""
	if not areComutatoare():
		return {}
	if automat():
		citesteTv(fortat, acum)
		if fel is None and dolbyComun():
			try:
				fel = felPistei(_STARE["nav"].getCurrentService())
			except Exception:
				pass
		decizie = decide(_STARE["tv"], _STARE["decodoare"], fel)
		_STARE["decizie"] = decizie
		dorit = dict((n, decizie[n][0]) for n in decizie)
	else:
		_STARE["decizie"] = None
		dorit = valoriManuale()
	inainte_ac3 = efectiv("ac3")
	_STARE["aplic"] = True
	try:
		for n in COMUTATOARE:
			if n in dorit:
				_scrie(n, dorit[n])
	finally:
		_STARE["aplic"] = False
	if dorit.get("ac3") == TRECERE and inainte_ac3 != TRECERE and not laPornire:
		_mesajVolum()
	return dorit


def laSchimbareaPistei(service):
	"""selectTrack does not emit evUpdatedInfo: AUDIO and web explicitly announce the new track."""
	if automat() and dolbyComun():
		aplica(fel=felPistei(service))


def treciPeManual():
	"""Output switches to Manual (and is saved); its notifier sets switches according to AC3 / DTS rows."""
	el = _setare("hds_sunet_iesire")
	if el is None or el.value == IESIRE_MANUAL:
		return False
	el.value = IESIRE_MANUAL
	el.save()
	print("[HdsSunet] iesirea sunetului trece pe Manual (schimbare de mana a randurilor AC3 / DTS)")
	_redeseneazaRandul(el)
	return True


def _redeseneazaRandul(el):
	"""The open screen showing the "Audio output" row (A/V Settings: change was made on another row of it)
	redraws the row with the new value; ConfigList only redraws the current row by itself."""
	try:
		from Screens.InfoBar import InfoBar
		sesiune = InfoBar.instance.session
		lista = sesiune.current_dialog["config"]
		randuri = lista.list
	except Exception:
		return
	for rand in randuri or ():
		if isinstance(rand, tuple) and len(rand) > 1 and rand[1] is el:
			try:
				lista.invalidate(rand)
			except Exception as e:
				print("[HdsSunet] randul iesirii nu s-a redesenat: %s" % e)
			return


def laSchimbareDeMana(nume, element):
	"""From AC3 / DTS downmix setting notifiers (AVSwitch): True if AVSwitch must write the value now. In Manual:
	yes. In Auto: a human-made change switches output to Manual (which writes everything); otherwise the switch belongs
	to Auto and nothing is written. In pastreaza(): nothing is written and output remains as is."""
	if _STARE.get("pastreaza"):
		return False
	if not automat():
		return True
	try:
		schimbat = element.isChanged()
	except Exception:
		schimbat = False
	if schimbat:
		treciPeManual()
	return False


def _laSchimbareaIesirii(element):
	aplica(fortat=True, laPornire=not _STARE["pornit"])


def _laEveniment(ev):
	try:
		from enigma import iPlayableService
		if ev in (iPlayableService.evStart, getattr(iPlayableService, "evEnd", -1)):
			_STARE["dolby_anuntat"] = None
			try:
				from Tools import Notifications
				Notifications.RemovePopup("HdsSunetDolby")
			except (ImportError, AttributeError):
				pass
		# NEU1212A: no return after Dolby announcement (AVR1212B), so that 082 re-evaluation at evUpdatedInfo with dolbyComun() remains
		if ev == getattr(iPlayableService, "evUpdatedInfo", -1):
			try:
				_anuntaDolby()
			except (AttributeError, RuntimeError):
				pass
		if ev != iPlayableService.evStart and not (dolbyComun()
				and ev == getattr(iPlayableService, "evUpdatedInfo", -1)):
			return
	except Exception:
		return
	if automat():
		try:
			aplica()
		except Exception as e:
			print("[HdsSunet] reevaluarea la pornirea canalului: %s" % e)


def _legaNavigarea():
	"""Connects to service events when Navigation exists (created after InitAVSwitch)."""
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
	except Exception:
		nav = None
	if nav is not None:
		if _laEveniment not in nav.event:
			nav.event.append(_laEveniment)
		_STARE["nav"] = nav
		print("[HdsSunet] legat la pornirea canalelor (reevaluarea pe Automat)")
		return
	_STARE["incercari"] += 1
	if _STARE["incercari"] < INCERCARI_NAVIGARE and _STARE["ceas"] is not None:
		_STARE["ceas"].start(ASTEPTARE_NAVIGARE_MS, True)
	else:
		print("[HdsSunet] fara Navigation dupa %d incercari: Automat nu se mai reevalueaza la pornirea canalelor"
			% _STARE["incercari"])


def porneste():
	"""After AC3 / DTS downmix settings: output notifier (sets switches once now) and link to
	channel startup."""
	el = _setare("hds_sunet_iesire")
	if el is None:
		return
	el.addNotifier(_laSchimbareaIesirii, initial_call=True)
	_STARE["pornit"] = True
	try:
		from enigma import eTimer
		ceas = eTimer()
		ceas.callback.append(_legaNavigarea)
		_STARE["ceas"] = ceas
		ceas.start(ASTEPTARE_NAVIGARE_MS, True)
	except Exception as e:
		print("[HdsSunet] fara reevaluare la pornirea canalelor: %s" % e)


# ---------------------------------------------------------------- track 5.1 (for Components/HdsPisteLimbi.py)

def prefera51():
	"""True when between tracks of the same AC3 / AC3+ language it must pass forward: setting is on Yes and ac3
	switch is effectively on pass-through (not manual setting, which sleeps in Auto)."""
	el = _setare("hds_sunet_pista51")
	if el is None or not el.value:
		return False
	return efectiv("ac3") == TRECERE


def _limbaPistei(p):
	limbi = p.get("limbi") or ()
	return limbi[0] if limbi else None


def pistaPreferata(piste, index, curenta, motiv=None):
	"""After language-based selection (HdsPisteLimbi.alegePistaAudio: index, reason; index None = remains `curenta`): index
	of track AC3 (then AC3+) with the same primary language as the chosen track, when prefera51(); otherwise `index`.
	`piste` = common form from HdsPisteLimbi (index, type, languages, description)."""
	if motiv == "memorat" or not piste:
		return index
	ales = index if index is not None else curenta
	pista = None
	for p in piste:
		if p.get("index") == ales:
			pista = p
			break
	if pista is None or (pista.get("fel") or "").upper() == "AC3":
		return index
	if not prefera51():
		return index
	limba = _limbaPistei(pista)
	cand = [p for p in piste if (p.get("fel") or "").upper() in FELURI_AC3 and not p.get("descriere")
		and _limbaPistei(p) == limba]
	if not cand:
		return index
	cand.sort(key=lambda p: (FELURI_AC3.index((p.get("fel") or "").upper()), 0 if p.get("index") == curenta else 1,
		p.get("index")))
	ales_nou = cand[0]["index"]
	if (pista.get("fel") or "").upper() == "AC3+" and ales_nou == ales:
		return index
	return ales_nou


# ---------------------------------------------------------------- status, for bar, screens and web

def felPistei(service):
	"""Type of the running audio track ("AC3", "MPEG", ...) or None."""
	try:
		audio = service and service.audioTracks()
		if not audio:
			return None
		i = audio.getCurrentTrack()
		if i is None or i < 0:
			return None
		info = audio.getTrackInfo(i)
		return (info.getDescription() or "").strip().upper() or None
	except Exception:
		return None


def mesajDolby(service):
	"""Only the board's DVB decoder; software players can decode Dolby themselves."""
	if service is None or efectiv("ac3") == TRECERE:
		return ""
	try:
		from enigma import iServiceInformation
		info = service.info()
		ref = info.getInfoString(iServiceInformation.sServiceref) if info is not None else ""
		if ref.split(":", 1)[0] != "1":
			return ""
		tracks = service.audioTracks()
		n = tracks.getNumberOfTracks() if tracks is not None else 0
		if n and all(felNormal(tracks.getTrackInfo(i).getDescription()) in FELURI_AC3 for i in range(n)) and faraDolby():
			# The running driver can still lack MULTI after the fix is installed.
			import sys
			updates = sys.modules.get("Components.HdsActualizari")
			if updates and updates.actualizari.repornire:
				mesaj = updates.text_driver_nou(radacina(), doar_dolby=True)
				if mesaj:
					return mesaj
			return _t(TEXT_DOLBY_LIPSA)
	except Exception:
		pass
	return ""


def _anuntaDolby():
	nav = _STARE.get("nav")
	if nav is None:
		return
	service = nav.getCurrentService()
	mesaj = mesajDolby(service)
	ref = nav.getCurrentlyPlayingServiceReference()
	cheie = ref.toCompareString() if ref is not None else None
	if mesaj and cheie is not None and _STARE.get("dolby_anuntat") != cheie:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(mesaj, MessageBox.TYPE_INFO, 10, "HdsSunetDolby")
		_STARE["dolby_anuntat"] = cheie


def stare(fel=None, service=None, cuDriver=False):
	"""What is sent for the running track and why. `fel` = track type (or from `service`). Returns:
	{"output": auto/manual, "type", "format" (screen name), "sent" (True = unchanged, False = decoded,
	None = no switch), "text" ("Sound: AC3, sent unchanged to TV"), "reason", "volume" (volume text, only
	on send), "tv" (device formats or None), "tv_text", "switches" {ac3, dts}, "driver" (only with
	cuDriver: {"hdmi", "optic"} from /proc/msp/sound0)}."""
	if fel is None and service is not None:
		fel = felPistei(service)
	fel = felNormal(fel)
	auto = automat()
	tv = citesteTv(pauzaInvalid=PAUZA_STARE_S)
	comutatoare = dict((n, efectiv(n)) for n in COMUTATOARE)
	rez = {"iesire": IESIRE_AUTO if auto else IESIRE_MANUAL, "fel": fel or None, "format": None, "trimis": None,
		"text": u"", "motiv": u"", "volum": u"", "tv": tv, "tv_text": textTv(tv), "comutatoare": comutatoare}
	if cuDriver:
		rez["driver"] = formatIesire()
	if not fel:
		return rez
	fmt = NUME_FEL.get(fel, fel)
	rez["format"] = fmt
	mesaj = mesajDolby(service)
	if mesaj:
		rez["text"] = mesaj
		return rez
	n = comutatorPentru(fel)
	if n is None or comutatoare.get(n) is None:
		rez["text"] = _t(TEXT_STEREO) % fmt
		cod = "aac" if fel.startswith("AAC") else ("mp2" if fel == "MPEG" else "alt")
		rez["motiv"] = textMotiv(cod)
		return rez
	trimis = comutatoare[n] == TRECERE
	rez["trimis"] = trimis
	rez["text"] = (_t(TEXT_TRIMIS) if trimis else _t(TEXT_DECODAT)) % fmt
	canale = 0
	if tv:
		formate = ("AC3+",) if fel == "AC3+" else FORMATE_COMUTATOR[n]
		canale = max([tv.get(f, 0) or 0 for f in formate] + [0])
	if auto:
		decizie = decide(tv, _STARE["decodoare"], fel if dolbyComun() else None)
		cod = decizie[n][1]
		rez["motiv"] = textMotiv(cod, decizie[n][2] if cod.startswith("fara-decodor") else fmt, canale)
	else:
		anuntat = bool(tv) and (fel in tv if fel == "AC3+" else any(f in tv for f in FORMATE_COMUTATOR[n]))
		if trimis:
			cod = "manual-trecere" if (anuntat or tv is None) else "manual-trecere-fara-tv"
		else:
			cod = "manual-downmix"
		rez["motiv"] = textMotiv(cod, fmt, canale, randDolby()[0] if n == "ac3" else RAND_COMUTATOR[n])
	if trimis:
		rez["volum"] = _t(TEXT_VOLUM)
	return rez
