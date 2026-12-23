# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSetariSunet.py: volume and audio delay, via the original sound card driver. On TV:
# Menu > Audio & Sound Tracks > "Volume and delay" (data/setup.xml, hds_setari_sunet); current track delay
# also in AUDIO screen (Screens/AudioSelection.py). In web: /volume-delay (volum_intarziere_web.py). All use
# only the functions from here.
#
# What it does (verified on receiver binaries):
# - volume step (1..10): volume keys (Components/VolumeControl.py) go up and down with it, on the usual volume
#   path (AUDIO_SET_MIXER, lib/dvb/volume.cpp);
# - how long the volume bar stays on screen after the last press (1..10 s, 3 as before), in Components/VolumeControl.py;
# - Volume and mute share a position. External skins keep their own layout and number visibility.
# - remembered mute (config.audio.hds_mut, from VolumeControl): restored on the first channel after boot (mutLaPornire);
# - remembered volume per channel: on every volume change (VolumeControl.volSave, and from web) the volume is noted
#   for the current channel; on channel start (evStart, before its audio starts) the remembered volume is set, if it
#   has one. A channel without remembered volume keeps the current volume. On the first channel start after receiver
#   boot, the saved volume (config.audio.volume) is set: otherwise the card stays at 100 until the first press;
# - equal volume between channels: sound card engine AVC (command "avc" from /proc/msp/sound0), in two steps: Light (slowly
#   brings channel and commercial volumes closer) and Strong (and the difference between loud and quiet smaller). This
#   chip's engine has no other compressor (DRC on output is missing), so the requested compression is the Strong step;
# - 0.7.7 (VOL, dorinelu forum 795 #2702/#2704, Vu+ Solo 4K): on Broadcom (Vu+, AX HD51 and others) equal volume
#   is the driver's Auto Volume Level, on the standard OE-Alliance path, like other images: /proc/stb/audio/avl_choices
#   tells the outputs ("dac spdif hdmi none" on Vu+ Solo SE, from support 07.11), and /proc/stb/audio/avl
#   receives the chosen output or "none" (a write, no newline, like OE-Alliance). The driver has no steps,
#   so row choices are Off and its outputs (HDMI, Optical, Analog), with other help (ROWS, HdsSunetAvl key).
#   The row is shown based on files in /proc, not model. On HiSilicon (/proc/msp or /proc/hisi folder)
#   hi_dvb's avl files are not touched at all: reading them stops the kernel (esteHisilicon);
# - HDMI and optical audio delay: output compensation on the board ("HDMI0 delaycomps N", "SPDIF0 delaycomps
#   N", 0..500 ms), to which the current track delay, stored per channel and track, is added. The sum is written only
#   when it differs from the board's value (DelayComps(Nms) in /proc/msp/sound0): at channel startup, when
#   changing the track or audio output (changing AC3 without changes stops and restarts the track on the board), at
#   standby exit, and when settings change. Balance
# is not included: the driver does not receive it via any path open to the image.
# With factory settings (step 5, no memory, AVC off, 0 delays), nothing is written to the board.
#
# The top part does not import enigma: it is tested on PC with a fake /proc (HDS_PROBA_SUNET = its root, like HdsSunet).

from __future__ import absolute_import

import json
import os
import re
import time
import _thread

PLACA = "proc/msp/sound0"
MAX_OCTETI_PLACA = 65536
# adjusted outputs: (setting key, output name in driver)
IESIRI = (("hdmi", "HDMI0"), ("optic", "SPDIF0"))
INTARZIERE_MAX = 500          # ms, driver limit (help from card module: 0~500, 1 ms step)
INTARZIERE_PAS = 10
PISTA_MIN = -250              # track delay is added to output delay; sum remains in 0..500
PISTA_MAX = 250
PAS_MIN, PAS_MAX, PAS_IMPLICIT = 1, 10, 5
# how long the volume bar stays on screen after the last press, in seconds (3 = how long it always stayed, Components/VolumeControl.py)
AFISARE_MIN, AFISARE_MAX, AFISARE_IMPLICIT = 1, 10, 3
# how long the mute sign stays on screen, in seconds; "0" = always (as it stayed before). tfrc, LinuxSat 164122 #970392: to go
# away by itself, like the volume bar. Front display shows it further (Components/HdsAfisaj.py only listens to onShow).
AFISARE_MUT_IMPLICIT = 5
# 0.7.7 (OSD, support 906594): on boot with remembered mute (and at volume 0) the mute sign stays on screen at least that
# long, even if the setting above is shorter: the TV turns on slowly via HDMI/CEC and would miss 5 s; "Always" remains
# always. At the MUTE key, the user's setting remains.
MUT_PORNIRE_MIN_MS = 15000
VOLUM_EGAL = ("oprit", "usor", "puternic")
# equal volume on Broadcom (driver's Auto Volume Level, OE-Alliance path): choices and written value
AVL_ALEGERI = "proc/stb/audio/avl_choices"
AVL = "proc/stb/audio/avl"
AVL_OPRIT = "none"
AVL_IESIRI = ("hdmi", "spdif", "dac")    # menu order, like OE-Alliance (Off, HDMI, S/PDIF, DAC)
MAX_OCTETI_AVL = 256
# AVC attributes in steps (driver limits: threshold -39..-17 dB, gain 0..8 dB, limit -16..-6 dB, attack and release
# 20..2000 ms). Writing order: each command changes an attribute and checks them all, so times first, then gain,
# threshold and limit (limit always remains above threshold). Values are starting points, to be adjusted by ear.
AVC = {
	"usor": (("attacktime", 200), ("releasetime", 2000), ("gain", 3), ("thrhd", -20), ("limit", -6)),
	"puternic": (("attacktime", 50), ("releasetime", 500), ("gain", 6), ("thrhd", -30), ("limit", -10)),
}
FISIER = "/etc/enigma2/hdsatelit/sunet-canale.json"
MAX_CANALE = 3000
MAX_OCTETI = 1024 * 1024
MAX_CHEIE = 200
PAUZA_SCRIERE_S = 3.0
# delay checks after an event (ms): card restarts track shortly after channel start
VERIFICARI_START = (400, 1500, 4000)
VERIFICARI_PISTA = (300, 1500)
VERIFICARI_IESIRE = (500, 2000, 5000)
VERIFICARI_STANDBY = (1000, 3000)
ASTEPTARE_NAVIGARE_MS = 2000
INCERCARI_NAVIGARE = 90

_STARE = {"memorie": None, "pornit": False, "nav": None, "ceas_nav": None, "incercari": 0, "ceas": None,
	"verificari": [], "volum_initial": False, "mut_initial": False, "ceas_volum": None, "ceas_scriere": None,
	"avc_scris": None, "erori": {}, "standby_legat": False,
	"placa_de_verificat": False, "avl": [], "radio": None, "citire_radio": None,
	"ceas_radio": None, "radio_cerut": False}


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


def _jurnal(text):
	print("[HdsSetariSunet] %s" % text)


def notaVolum(si=None):
	"""Same explanation at first boot, in settings and on the web page."""
	if si is None:
		from Components.SystemInfo import SystemInfo
		si = SystemInfo
	if si.get("HdsSunetAvc") or si.get("HdsSunetAvl"):
		return ""
	return _t("Receptorul nu are egalizare automată a volumului. Poți activa «Volumul ținut minte pe canal» în Volum și întârziere și regla fiecare canal o dată.")


# ---------------------------------------------------------------- rows (TV and web, same texts)

# (web key, attribute from config.hds_setari_sunet, label, short help, required SystemInfo key or None)
RANDURI = (
	("pas", "pas_volum", N_("Pasul volumului"),
		N_("Cât crește sau scade volumul la o apăsare pe tastele de volum (volumul merge de la 0 la 100)."), None),
	# 0.8.0 (FX1, tamiciav7 LinuxSat 232449 #501374): a separate step while the key is held (Components/VolumeControl.py)
	("pas_lung", "pas_volum_lung", N_("Pasul volumului cât ții tasta apăsată"),
		N_("Cât crește sau scade volumul la fiecare repetare cât ții apăsată tasta de volum. Ca pasul volumului: la fel ca la o apăsare."), None),
	("afisare", "afisare_volum", N_("Cât stă volumul pe ecran"),
		N_("Câte secunde rămâne bara volumului pe ecran după ultima apăsare pe tastele de volum."), None),
	("mut", "afisare_mut", N_("Cât stă semnul de mut pe ecran"),
		N_("Câte secunde rămâne semnul de mut pe ecran după apăsarea pe MUTE. Mereu: semnul stă până pornește din nou sunetul."), None),
	# VolumeControl applies both choices immediately, including changes from the web.
	("loc", "loc_volum", N_("Locul barei de volum"),
		N_("Alege unde apar bara de volum și semnul de mut. Cu «La mijloc» vezi o bară mare în partea de jos a ecranului. Cu «Sus, centrat» vezi o bară compactă pe un rând. Alte teme își păstrează bara proprie."), None),
	("numar", "numar_volum", N_("Arată numărul lângă bara de volum"),
		N_("Da: lângă bara de volum se vede și nivelul, de la 0 la 100."), None),
	("canal", "volum_pe_canal", N_("Volumul ținut minte pe canal"),
		N_("Da: fiecare canal pornește cu volumul la care l-ai lăsat. Un canal la care nu ai schimbat volumul îl păstrează pe cel de acum."), None),
	("egal", "volum_egal", N_("Volum egal între canale"),
		N_("Placa de sunet apropie singură volumul: canalele și reclamele tari se aud mai încet, cele încete mai tare. Puternic micșorează și diferența dintre tare și încet (bun noaptea). Nu lucrează când sunetul pleacă neschimbat spre televizor."),
		"HdsSunetAvc"),
	# same row on Broadcom (driver's Auto Volume Level): choices are outputs, so different help
	("egal", "volum_egal", N_("Volum egal între canale"),
		N_("Receptorul apropie singur volumul: canalele și reclamele tari se aud mai încet, cele încete mai tare. Alege pe unde asculți: HDMI, optic sau analogic. Nu lucrează când sunetul pleacă neschimbat spre televizor."),
		"HdsSunetAvl"),
	("egal_software", "volum_software", N_("Volum egal măsurat din sunet"),
		N_("Receptorul măsoară nivelul mediu al fiecărui canal și potrivește volumul automat. AC3 și DTS trebuie decodate pe receptor (PCM), nu trimise direct spre televizor."),
		"HdsSunetSoftware"),
	("hdmi", "intarziere_hdmi", N_("Întârzierea sunetului pe HDMI"),
		N_("Când buzele se mișcă după sunet, întârzie sunetul spre televizor. Sunetul se poate numai întârzia, nu grăbi."),
		"HdsSunetIntarziere"),
	("optic", "intarziere_optic", N_("Întârzierea sunetului pe optic"),
		N_("La fel, pentru bara de sunet sau amplificatorul legat la ieșirea optică a receptorului."),
		"HdsSunetIntarziere"),
	("ac3", "av.generalAC3delay", N_("AC3 audio delay (ms)"),
		N_("Adjust sound timing when voices do not match lip movements."), "HdsIntarziereGenerala"),
	("pcm", "av.generalPCMdelay", N_("PCM audio delay (ms)"),
		N_("Adjust sound timing when voices do not match lip movements."), "HdsIntarziereGenerala"),
)
LOC_VOLUM = (("dreapta", N_("Sus în dreapta")), ("mijloc", N_("La mijloc")), ("sus_centrat", N_("Sus, centrat")))
LOC_VOLUM_IMPLICIT = "dreapta"
NUME_VOLUM_EGAL = {"oprit": N_("Oprit"), "usor": N_("Ușor"), "puternic": N_("Puternic")}
NUME_AVL = {"hdmi": "HDMI", "spdif": N_("Optic"), "dac": N_("Analogic")}
ETICHETA_PISTA = N_("Întârzierea pistei pe acest canal")
AJUTOR_PISTA = N_("Se adună la întârzierea ieșirii, numai pentru pista de sunet de acum a canalului de acum. Se ține minte.")


def textMs(ms):
	""""120 ms", "+40 ms", "−40 ms" (typographic minus, reads well from 3 m)."""
	ms = int(ms)
	return (u"−%d ms" % -ms) if ms < 0 else u"%d ms" % ms


def textMsPista(ms):
	ms = int(ms)
	return (u"+%d ms" % ms) if ms > 0 else textMs(ms)


def alegeriIntarziere():
	return [(str(v), textMs(v)) for v in range(0, INTARZIERE_MAX + 1, INTARZIERE_PAS)]


def alegeriPista():
	return [(str(v), textMsPista(v)) for v in range(PISTA_MIN, PISTA_MAX + 1, INTARZIERE_PAS)]


def alegeriPas():
	return [(str(v), str(v)) for v in range(PAS_MIN, PAS_MAX + 1)]


def alegeriPasLung():
	"""„Ca pasul volumului” (0, from the factory: the same step as a single press), then 1 ... 10."""
	return [("0", N_("Ca pasul volumului"))] + alegeriPas()


def alegeriAfisare():
	""""1 s" ... "10 s": second symbol, like "ms" for delays, same in any language and without plural."""
	return [(str(v), "%d s" % v) for v in range(AFISARE_MIN, AFISARE_MAX + 1)]


def alegeriAfisareMut():
	"""Choices: Always, then 1 s ... 10 s (Always text is translated on display, like other choices)."""
	return [("0", N_("Mereu"))] + alegeriAfisare()


# ---------------------------------------------------------------- sound card (clean, without enigma)

def radacina():
	return os.environ.get("HDS_PROBA_SUNET") or "/"


def _cale(rad, relativ):
	return os.path.join(rad or radacina(), relativ)


def limiteaza(v, jos, sus):
	"""Nearest integer, down..up; bad texts (and "1e999", "nan") give 0 brought down..up."""
	try:
		v = int(round(float(v)))
	except (TypeError, ValueError, OverflowError):
		v = 0
	return jos if v < jos else (sus if v > sus else v)


_RAND_IESIRE = re.compile(r"^\s*([A-Z]+[0-9]+):\s*Status\(([^)]*)\)(.*)$")


def iesiriDinText(text):
	"""Output rows from /proc/msp/sound0 -> {"HDMI0": {"state", "mute", "volume", "delay"}, ...}; missing values
	remain None."""
	rez = {}
	for rand in (text or "").splitlines():
		m = _RAND_IESIRE.match(rand)
		if not m:
			continue
		rest = m.group(3)
		d = {"stare": m.group(2).strip(), "mut": None, "volum": None, "intarziere": None}
		x = re.search(r"\bMute\((on|off)\)", rest)
		if x:
			d["mut"] = x.group(1) == "on"
		x = re.search(r"\bVol\((\d+)", rest)
		if x:
			d["volum"] = int(x.group(1))
		x = re.search(r"\bDelayComps\((\d+)\s*ms\)", rest)
		if x:
			d["intarziere"] = int(x.group(1))
		rez[m.group(1)] = d
	return rez


def _procFundal(functie, *argumente):
	# driver files (/proc/msp, /proc/hisi), read from the main thread: via background thread
	# (Components/HdsProcFundal.py); without module (PC tests), directly.
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	return HdsProcFundal.citeste(functie, *argumente)


def _citestePlacaText(cale):
	try:
		with open(cale, "rb") as f:
			return f.read(MAX_OCTETI_PLACA).decode("utf-8", "replace")
	except (IOError, OSError):
		return None


def citestePlaca(rad=None):
	"""Card outputs (iesiriDinText) or None when /proc/msp/sound0 is missing (other receiver, PC)."""
	text = _procFundal(_citestePlacaText, _cale(rad, PLACA))
	if text is None:
		return None
	return iesiriDinText(text)


def areIntarziere(rad=None):
	"""Card shows output compensation on HDMI or optical."""
	placa = citestePlaca(rad)
	return bool(placa) and any((placa.get(n) or {}).get("intarziere") is not None for k, n in IESIRI)


def areAvc(rad=None):
	""""avc" command belongs to the same driver (hi_aiao) that makes /proc/msp/sound0 (its command table); it is applied
	by the software sound engine (hi_adsp, iMedia AVC)."""
	return bool(citestePlaca(rad))


def esteHisilicon(rad=None):
	"""HiSilicon driver: /proc/msp and /proc/hisi folders appear with its modules, before hi_dvb (which makes /proc/stb)
	and enigma2; same sign as HdsSunet._faraCitireDriver. There hi_dvb also has /proc/stb/audio/avl and avl_choices,
	but reading them stops the kernel (Oops in proc_audio_avl_read on SF8008 and Viper 4K), so the avl path does not touch
	them at all, not even looking for them."""
	return os.path.isdir(_cale(rad, "proc/msp")) or os.path.isdir(_cale(rad, "proc/hisi"))


def iesiriAvl(rad=None):
	"""Outputs that the Broadcom driver levels (/proc/stb/audio/avl_choices), in menu order: [] on
	HiSilicon (nothing opens), no files, no write permission in /proc/stb/audio/avl or no "none" in
	choices (leveling would have no way to stop). Unknown words are not shown."""
	if esteHisilicon(rad):
		return []
	cale = _cale(rad, AVL)
	if not os.path.isfile(cale) or not os.access(cale, os.W_OK):
		return []
	try:
		with open(_cale(rad, AVL_ALEGERI), "rb") as f:
			cuvinte = f.read(MAX_OCTETI_AVL).decode("ascii", "replace").split()
	except (IOError, OSError):
		return []
	if AVL_OPRIT not in cuvinte:
		return []
	return [i for i in AVL_IESIRI if i in cuvinte]


def alegeriVolumEgal(iesiri=None):
	""""Equal volume between channels" row choices: HiSilicon (and without driver) Off, Light, Strong, AVC steps;
	Broadcom Off and driver's Auto Volume Level outputs (iesiriAvl)."""
	if iesiri:
		return [("oprit", NUME_VOLUM_EGAL["oprit"])] + [(i, NUME_AVL[i]) for i in iesiri if i in NUME_AVL]
	return [(k, NUME_VOLUM_EGAL[k]) for k in VOLUM_EGAL]


def scrieAvl(valoare, rad=None):
	"""Chosen output (or "none") in /proc/stb/audio/avl, a write without newline, like OE-Alliance. -> True when it
	worked. On HiSilicon it is never written (esteHisilicon)."""
	if esteHisilicon(rad):
		return False
	try:
		with open(_cale(rad, AVL), "w") as f:
			f.write(valoare)
	except (IOError, OSError) as e:
		n = _STARE["erori"].get("avl", 0)
		if n < 3:
			_jurnal("driverul a refuzat volumul egal „%s”: %s" % (valoare, e))
		_STARE["erori"]["avl"] = n + 1
		return False
	_jurnal("volumul egal (Auto Volume Level): %s" % valoare)
	return True


def pePas(ms, jos=PISTA_MIN, sus=PISTA_MAX):
	"""Delay brought to the nearest multiple of INTARZIERE_PAS, rounded down..up."""
	ms = limiteaza(ms, jos, sus)
	return limiteaza(int(round(ms / float(INTARZIERE_PAS))) * INTARZIERE_PAS, jos, sus)


def intarziereTotala(baza, adaos):
	return limiteaza(limiteaza(baza, 0, INTARZIERE_MAX) + limiteaza(adaos, PISTA_MIN, PISTA_MAX), 0, INTARZIERE_MAX)


def comenziIntarziere(dorit, placa):
	"""desired = {"HDMI0": ms, ...}; card = citestePlaca(). -> commands for outputs showing a different value. Without a card
	(None) or without the output row, nothing is written: this is not this driver."""
	rez = []
	if not placa:
		return rez
	for k, nume in IESIRI:
		if nume not in dorit:
			continue
		acum = (placa.get(nume) or {}).get("intarziere")
		if acum is None:
			continue
		ms = limiteaza(dorit[nume], 0, INTARZIERE_MAX)
		if acum != ms:
			rez.append("%s delaycomps %d" % (nume, ms))
	return rez


def comenziAvc(nivel):
	"""Commands for AVC step: off -> "avc off"; otherwise attributes, then "avc on"."""
	if nivel not in AVC:
		return ["avc off"]
	return ["avc %s %d" % (nume, v) for nume, v in AVC[nivel]] + ["avc on"]


def scrieComenzi(comenzi, rad=None, cazute=None):
	"""Each command in a separate write to /proc/msp/sound0 (the driver takes one command per write). -> how many succeeded.
	A command refused by the driver gives a write error (and "proc cmd is fault" in the kernel log); with `cazute`
	(a list), refused commands are added to it."""
	bune = 0
	cale = _cale(rad, PLACA)
	for c in comenzi:
		try:
			with open(cale, "w", encoding="utf-8") as f:
				f.write(c + "\n")
			bune += 1
		except (IOError, OSError) as e:
			cheie = c.split(" ")[0] + " " + (c.split(" ")[1] if " " in c else "")
			n = _STARE["erori"].get(cheie, 0)
			if n < 3:
				_jurnal("placa a refuzat „%s”: %s" % (c, e))
			_STARE["erori"][cheie] = n + 1
			if cazute is not None:
				cazute.append(c)
	if comenzi:
		_jurnal("scris in placa: %s (%d din %d)" % ("; ".join(comenzi), bune, len(comenzi)))
	return bune


# ---------------------------------------------------------------- channels and their memory (clean)

def cheieCanal(text):
	"""Service reference -> channel key: DVB "sid:tsid:onid:space" (hexadecimal, without service type), stream
	"url:" + address; files (recordings, movies) have no key (None)."""
	try:
		t = (text or u"").strip()
	except AttributeError:
		return None
	campuri = t.split(":")
	if len(campuri) < 10:
		return None
	cale = campuri[10] if len(campuri) > 10 else u""
	if cale:
		if cale.startswith("/"):
			return None
		return (u"url:" + cale)[:MAX_CHEIE]
	try:
		sid, tsid, onid, spatiu = [int(x or "0", 16) for x in campuri[3:7]]
	except ValueError:
		return None
	if not (sid or tsid or onid or spatiu):
		return None
	return u"%x:%x:%x:%x" % (sid, tsid, onid, spatiu)


def _curataIntrare(v):
	if not isinstance(v, dict):
		return None
	rez = {}
	vol = v.get("v")
	if isinstance(vol, int) and not isinstance(vol, bool) and 1 <= vol <= 100:
		rez["v"] = vol
	piste = v.get("i")
	if isinstance(piste, dict):
		i = {}
		for k, ms in list(piste.items())[:32]:
			if isinstance(k, str) and re.match(r"^-?\d{1,5}$", k) and isinstance(ms, int) and not isinstance(ms, bool):
				ms = pePas(ms)
				if ms:
					i[k] = ms
		if i:
			rez["i"] = i
	if not rez:
		return None
	t = v.get("t")
	rez["t"] = t if isinstance(t, int) and not isinstance(t, bool) else 0
	return rez


class MemorieCanale(object):
	"""Volume and track delay remembered on the channel, in FILE (JSON). Writing is delayed PAUZA_SCRIERE_S after the
	last change (repeated presses do not write to the receiver memory every time): .new + fsync + os.replace. A
	corrupted file does not stop anything (it starts from zero)."""

	def __init__(self, cale=FISIER, ceas=time.time, maxCanale=MAX_CANALE):
		self.cale = cale
		self.ceas = ceas
		self.maxCanale = maxCanale
		self.date = None
		self.de_scris_la = None

	def _incarca(self):
		if self.date is not None:
			return self.date
		self.date = {}
		try:
			if os.path.getsize(self.cale) > MAX_OCTETI:
				_jurnal("%s e prea mare: il ignor" % self.cale)
				return self.date
			with open(self.cale, "rb") as f:
				obiect = json.loads(f.read(MAX_OCTETI + 1).decode("utf-8"))
		except (IOError, OSError):
			return self.date
		except (ValueError, UnicodeDecodeError):
			_jurnal("%s nu se poate citi: pornesc de la zero" % self.cale)
			return self.date
		canale = obiect.get("canale") if isinstance(obiect, dict) else None
		if isinstance(canale, dict):
			for k, v in list(canale.items())[:self.maxCanale]:
				if isinstance(k, str) and 0 < len(k) <= MAX_CHEIE:
					c = _curataIntrare(v)
					if c:
						self.date[k] = c
		return self.date

	def _schimbat(self, cheie):
		d = self._incarca()
		if cheie in d:
			d[cheie]["t"] = int(self.ceas())
		while len(d) > self.maxCanale:
			vechi = min(d.items(), key=lambda kv: (kv[1].get("t", 0), kv[0]))[0]
			del d[vechi]
		self.de_scris_la = self.ceas() + PAUZA_SCRIERE_S

	def volum(self, cheie):
		if not cheie:
			return None
		return (self._incarca().get(cheie) or {}).get("v")

	def noteazaVolum(self, cheie, v):
		"""Volume 1..100 for channel (0 is not remembered: it is mute made from volume). -> True if changed."""
		if not cheie or len(cheie) > MAX_CHEIE:
			return False
		v = limiteaza(v, 0, 100)
		if v <= 0:
			return False
		d = self._incarca()
		intrare = d.setdefault(cheie, {"t": 0})
		if intrare.get("v") == v:
			return False
		intrare["v"] = v
		self._schimbat(cheie)
		return True

	def intarziere(self, cheie, pid):
		if not cheie or pid is None:
			return 0
		return ((self._incarca().get(cheie) or {}).get("i") or {}).get(str(int(pid)), 0)

	def noteazaIntarziere(self, cheie, pid, ms):
		"""Delay of channel track `pid` (ms, -250..250, from 10 to 10; 0 forgets it). -> True if changed."""
		if not cheie or pid is None or len(cheie) > MAX_CHEIE:
			return False
		ms = pePas(ms)
		d = self._incarca()
		intrare = d.get(cheie) or {"t": 0}
		piste = dict(intrare.get("i") or {})
		k = str(int(pid))
		if piste.get(k, 0) == ms:
			return False
		if ms:
			piste[k] = ms
		else:
			piste.pop(k, None)
		if piste:
			intrare["i"] = piste
		else:
			intrare.pop("i", None)
		if "v" in intrare or "i" in intrare:
			d[cheie] = intrare
		else:
			d.pop(cheie, None)
		self._schimbat(cheie)
		return True

	def numarVolume(self):
		return sum(1 for v in self._incarca().values() if "v" in v)

	def numarPiste(self):
		return sum(len(v.get("i") or {}) for v in self._incarca().values())

	def uitaVolume(self):
		"""Forgets volumes of all channels (track delays remain). -> how many were forgotten."""
		d = self._incarca()
		n = 0
		for k in list(d.keys()):
			if "v" in d[k]:
				n += 1
				del d[k]["v"]
				if "i" not in d[k]:
					del d[k]
		if n:
			self.de_scris_la = self.ceas()
		return n

	def scrieDaca(self, fortat=False):
		"""Writes file if time has come (or forced and there is something to write). -> True if written."""
		if self.de_scris_la is None or (not fortat and self.ceas() < self.de_scris_la):
			return False
		text = json.dumps({"versiune": 1, "canale": self._incarca()}, ensure_ascii=True, separators=(",", ":"),
			sort_keys=True)
		nou = self.cale + ".nou"
		try:
			dosar = os.path.dirname(self.cale)
			if dosar and not os.path.isdir(dosar):
				os.makedirs(dosar)
			with open(nou, "wb") as f:
				f.write(text.encode("ascii"))
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou, self.cale)
		except (IOError, OSError) as e:
			_jurnal("%s nu s-a putut scrie: %s" % (self.cale, e))
			try:
				os.unlink(nou)
			except OSError:
				pass
			return False
		self.de_scris_la = None
		return True


def memorie():
	if _STARE["memorie"] is None:
		_STARE["memorie"] = MemorieCanale()
	return _STARE["memorie"]


# ---------------------------------------------------------------- settings (with enigma, late imports)

def initConfig():
	"""config.hds_setari_sunet and SystemInfo keys; from Components/AVSwitch.InitAVSwitch, before menus."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigYesNo
	from Components.SystemInfo import SystemInfo
	# Broadcom: driver's Auto Volume Level outputs, known from module loading (before enigma2)
	iesiri = iesiriAvl()
	if "hds_setari_sunet" not in config.content.items:
		config.hds_setari_sunet = ConfigSubsection()
		c = config.hds_setari_sunet
		# choice texts remain untranslated here (language not yet set); ConfigSelection and web translate them on display
		c.pas_volum = ConfigSelection(choices=alegeriPas(), default=str(PAS_IMPLICIT))
		c.pas_volum_lung = ConfigSelection(choices=alegeriPasLung(), default="0")
		c.afisare_volum = ConfigSelection(choices=alegeriAfisare(), default=str(AFISARE_IMPLICIT))
		c.afisare_mut = ConfigSelection(choices=alegeriAfisareMut(), default=str(AFISARE_MUT_IMPLICIT))
		c.loc_volum = ConfigSelection(choices=list(LOC_VOLUM), default=LOC_VOLUM_IMPLICIT)
		c.numar_volum = ConfigYesNo(default=False)
		c.volum_pe_canal = ConfigYesNo(default=False)
		c.volum_software = ConfigYesNo(default=False)
		c.volum_egal = ConfigSelection(choices=alegeriVolumEgal(iesiri), default="oprit")
		c.intarziere_hdmi = ConfigSelection(choices=alegeriIntarziere(), default="0")
		c.intarziere_optic = ConfigSelection(choices=alegeriIntarziere(), default="0")
	_STARE["avl"] = list(iesiri)
	SystemInfo["HdsSunetIntarziere"] = areIntarziere()
	SystemInfo["HdsIntarziereGenerala"] = bool(SystemInfo.get("CanAC3Delay")) and not SystemInfo["HdsSunetIntarziere"]
	SystemInfo["HdsSunetAvc"] = areAvc()
	SystemInfo["HdsSunetAvl"] = bool(iesiri)
	SystemInfo["HdsSunetSoftware"] = _softwareDisponibil()


def _softwareDisponibil():
	from Components.SystemInfo import SystemInfo
	return not (SystemInfo.get("HdsSunetAvc") or SystemInfo.get("HdsSunetAvl"))


def _laSoftware(el=None):
	from Components import HdsVolumMasurat
	HdsVolumMasurat.actualizeaza()


def _opresteSoftware():
	# Do not load module on every channel change with factory setting.
	import sys
	m = sys.modules.get("Components.HdsVolumMasurat")
	if m is not None:
		m.opreste()


def _c():
	from Components.config import config
	return config.hds_setari_sunet


def _valoare(atribut, implicit=None):
	try:
		return getattr(_c(), atribut).value
	except Exception:
		return implicit


def pasVolum():
	"""Volume key step (1..10); 5 without settings."""
	return limiteaza(_valoare("pas_volum", PAS_IMPLICIT), PAS_MIN, PAS_MAX)


def pasVolumLung():
	"""The step while a volume key is held (1..10); "0" (from the factory) = pasVolum()."""
	v = limiteaza(_valoare("pas_volum_lung", 0), 0, PAS_MAX)
	return v if v > 0 else pasVolum()


def afisareVolumMs():
	"""How long volume bar stays on screen (Components/VolumeControl.py), in ms; 3000 without settings."""
	return 1000 * limiteaza(_valoare("afisare_volum", AFISARE_IMPLICIT), AFISARE_MIN, AFISARE_MAX)


def afisareMutMs():
	"""How long mute sign stays on screen (Components/VolumeControl.py), in ms; 0 = always; 5000 without settings."""
	v = limiteaza(_valoare("afisare_mut", AFISARE_MUT_IMPLICIT), 0, AFISARE_MAX)
	return 1000 * v


def locVolum():
	"""Use the factory position for missing or unknown values."""
	v = _valoare("loc_volum", LOC_VOLUM_IMPLICIT)
	return v if v in [k for k, t in LOC_VOLUM] else LOC_VOLUM_IMPLICIT


def numarVolum():
	"""VOL8: level number next to volume bar (HD Satelit theme); False without settings."""
	return bool(_valoare("numar_volum", False))


def volumPeCanal():
	return bool(_valoare("volum_pe_canal", False))


def intarziereIesire(cheie):
	return limiteaza(_valoare("intarziere_" + cheie, 0), 0, INTARZIERE_MAX)


# ---------------------------------------------------------------- current channel and track

def _nav():
	try:
		import NavigationInstance
		return NavigationInstance.instance
	except Exception:
		return None


def canalAcum():
	"""(key, name) of the running channel, or (None, "")."""
	nav = _nav()
	try:
		ref = nav.getCurrentlyPlayingServiceReference() if nav else None
	except Exception:
		ref = None
	if ref is None:
		return None, u""
	try:
		text = ref.toString()
	except Exception:
		text = u""
	nume = u""
	try:
		from ServiceReference import ServiceReference
		nume = ServiceReference(ref).getServiceName() or u""
	except Exception:
		pass
	return cheieCanal(text), nume


def pistaAcum():
	"""(pid, description) of the running audio track, or (None, "")."""
	nav = _nav()
	try:
		service = nav.getCurrentService() if nav else None
		audio = service and service.audioTracks()
		if not audio:
			return None, u""
		i = audio.getCurrentTrack()
		if i is None or i < 0 or i >= audio.getNumberOfTracks():
			return None, u""
		info = audio.getTrackInfo(i)
		pid = info.getPID()
		limba = (info.getLanguage() or u"").strip()
		text = (info.getDescription() or u"").strip()
		if limba:
			text = (u"%s, %s" % (text, limba)) if text else limba
		return (pid if isinstance(pid, int) and pid >= 0 else None), text
	except Exception:
		return None, u""


def intarzierePista():
	"""For AUDIO screen and web: {"key", "channel", "pid", "track", "ms"} or None (no DVB channel or no track)."""
	cheie, nume = canalAcum()
	pid, text = pistaAcum()
	if not cheie or pid is None:
		return None
	return {"cheie": cheie, "canal": nume, "pid": pid, "pista": text, "ms": memorie().intarziere(cheie, pid)}


def seteazaIntarzierePista(ms, cheie=None, pid=None):
	"""Current track delay (or given one), remembered, written on the spot to the card. -> set value or None."""
	if cheie is None or pid is None:
		p = intarzierePista()
		if p is None:
			return None
		cheie, pid = p["cheie"], p["pid"]
	ms = pePas(ms)
	if memorie().noteazaIntarziere(cheie, pid, ms):
		_scrieMaiTarziu()
	verifica()
	return ms


# ---------------------------------------------------------------- application to the card

def intarzieriDorite(adaos=None):
	"""{"HDMI0": ms, "SPDIF0": ms} for current track."""
	if adaos is None:
		p = intarzierePista()
		adaos = p["ms"] if p else 0
	return dict((nume, intarziereTotala(intarziereIesire(k), adaos)) for k, nume in IESIRI)


def verifica(rad=None):
	"""Sets delays in the card where they differ. -> written commands."""
	try:
		from Components.SystemInfo import SystemInfo
		if not SystemInfo.get("HdsSunetIntarziere"):
			return []
	except Exception:
		pass
	placa = citestePlaca(rad)
	comenzi = comenziIntarziere(intarzieriDorite(), placa)
	if comenzi:
		scrieComenzi(comenzi, rad)
	return comenzi


def _caleVolumEgal():
	"""“avl” (Broadcom, driver Auto Volume Level), “avc” (HiSilicon, board found), or None (no driver)."""
	try:
		from Components.SystemInfo import SystemInfo
	except Exception:
		return "avc"
	if SystemInfo.get("HdsSunetAvl") and _STARE["avl"]:
		return "avl"
	return "avc" if SystemInfo.get("HdsSunetAvc") else None


def aplicaAvc(fortat=False, rad=None):
	"""Sets the volume level: on HiSilicon, AVC step in /proc/msp/sound0; on Broadcom, output in /proc/stb/audio/avl. The
	HiSilicon board does not show AVC in /proc, and /proc/stb/audio/avl is not readable, so it is written only on change,
	at boot (when not off: off is the driver state at boot), and after standby (forced)."""
	cale = _caleVolumEgal()
	if cale is None:
		return []
	permise = (("oprit",) + tuple(_STARE["avl"])) if cale == "avl" else VOLUM_EGAL
	nivel = _valoare("volum_egal", "oprit")
	if nivel not in permise:
		nivel = "oprit"
	scris = _STARE["avc_scris"]
	if not fortat and (scris == nivel or (scris is None and nivel == "oprit")):
		_STARE["avc_scris"] = nivel
		return []
	if fortat and nivel == "oprit" and scris in (None, "oprit"):
		return []
	if cale == "avl":
		valoare = AVL_OPRIT if nivel == "oprit" else nivel
		if scrieAvl(valoare, rad):
			_STARE["avc_scris"] = nivel
		return [valoare]
	comenzi = comenziAvc(nivel)
	cazute = []
	scrieComenzi(comenzi, rad, cazute)
	if cazute:
		# An attribute rejected due to others (all checked on every change) is applied after they are set.
		_jurnal("AVC: se scriu din nou %d comenzi refuzate" % len(cazute))
		scrieComenzi(cazute, rad)
	_STARE["avc_scris"] = nivel
	return comenzi


# ---------------------------------------------------------------- volume

def _volumControl():
	try:
		from enigma import eDVBVolumecontrol
		return eDVBVolumecontrol.getInstance()
	except Exception:
		return None


def volumAcum():
	"""Read the current channel's level, which can differ from the saved startup level."""
	vc = _volumControl()
	if vc is not None:
		try:
			return {"valoare": int(vc.getVolume()), "mut": bool(vc.isMuted())}
		except Exception:
			pass
	return None


def notaVolumMic(volum):
	if not volum or not 0 <= volum["valoare"] < 30:
		return ""
	if volum["mut"]:
		return _t(N_("Sunetul receptorului e oprit. Volumul e la %d din 100.")) % volum["valoare"]
	return _t(N_("Volumul receptorului e mic (%d din 100). Îl poți mări cu VOL+.")) % volum["valoare"]


def ajutorVolum(text):
	nota = notaVolumMic(volumAcum())
	return nota + "\n" + text if nota and text else nota or text


def urmaresteVolum(ecran):
	"""Refresh open settings on remote and web changes without polling."""
	from Components.config import config
	audio = getattr(config, "audio", None)
	if audio is None:
		return

	nota = notaVolumMic(volumAcum())

	def actualizeaza(element):
		nonlocal nota
		noua = notaVolumMic(volumAcum())
		if noua != nota:
			nota = noua
			ecran.updateDescription()

	for element in (audio.volume, audio.hds_mut):
		element.addNotifier(actualizeaza, initial_call=False)
		ecran.onClose.append(lambda el=element: el.removeNotifier(actualizeaza))


def _volumSalvat():
	"""config.audio.volume (set by Components/VolumeControl.py at interface boot), or None so far."""
	try:
		from Components.config import config
		return limiteaza(config.audio.volume.value, 0, 100)
	except Exception:
		return None


def _mutSalvat():
	"""Mute state remembered (config.audio.hds_mut, from Components/VolumeControl.py): (mute, written), where written = setting
	was saved at least once, meaning the saved volume is the chosen level and whether sound is muted. Previous settings
	do not have this: there, volume 0 means sound was muted at an unknown level. (False, False) without setting."""
	try:
		from Components.config import config
		el = config.audio.hds_mut
	except Exception:
		return False, False
	return bool(el.value), el.saved_value is not None


def laVolumSalvat(vol):
	"""From VolumeControl.volSave (keys, web): volume is remembered for the current channel when the setting is Yes.
	Volume changed by the user before the first channel remains as set (neither volume nor saved mute will override it)."""
	_STARE["volum_initial"] = True
	_STARE["mut_initial"] = True
	if not volumPeCanal():
		return False
	cheie = canalAcum()[0]
	if cheie and memorie().noteazaVolum(cheie, vol):
		_scrieMaiTarziu()
		return True
	return False


def laMutSalvat():
	"""From VolumeControl.volMute (MUTE key, web): mute state set or unset by the user before the first channel remains as set."""
	_STARE["mut_initial"] = True


def volumLaPornireaCanalului():
	"""Volume to set at current channel boot: the one remembered for the channel (setting Yes), otherwise, only for the first
	channel after boot, the saved one; otherwise None (volume remains)."""
	v = None
	if volumPeCanal():
		v = memorie().volum(canalAcum()[0])
	if v is None and not _STARE["volum_initial"]:
		v = _volumSalvat()
		if v is None:
			return None           # VolumeControl not yet initialized: retrying (_aplicaVolum).
		_STARE["volum_initial"] = True
		if v <= 0 and not _mutSalvat()[1]:
			# Settings from before remembered mute: volSave wrote 0 when sound was muted; started this way, the receiver
			# would be silent without a mute icon; board volume remains as before.
			return None
	return v


def mutLaPornire(v):
	"""On the first channel after receiver startup (only once): (pune_mut, arata_semnul). The remembered mute returns; a saved
	volume 0 without mute (set that way from web) is treated as muted, so the receiver doesn't start silent without any sign.
	0.7.7 (OSD, support 906594): the mute sign is shown at startup whenever mute is set, and at level 0 (the user had lowered
	the volume to 0, and the receiver started without sound and without any sign on the screen), like in other images; it
	stays on screen for at least MUT_PORNIRE_MIN_MS. While the receiver is in standby, nothing is done (standby sets and
	removes mute itself): it is tried on the next channel. (False, False) when there is nothing to do. `v` = volume set
	now (None = remains the card's)."""
	if _STARE["mut_initial"]:
		return False, False
	if _inStandby():
		return False, False
	_STARE["mut_initial"] = True
	mut, scris = _mutSalvat()
	if not scris:
		return False, False
	nivel = v if v is not None else _volumSalvat()
	if mut or nivel == 0:
		return True, True
	return False, False


def _inStandby():
	try:
		from Screens.Standby import inStandby
		return inStandby is not None
	except Exception:
		return False


def _aplicaVolum():
	v = volumLaPornireaCanalului()
	if v is None and not _STARE["volum_initial"]:
		_ceasVolum(2000)          # VolumeControl not yet initialized.
		return None
	vc = _volumControl()
	if vc is None:
		return None
	try:
		if v is not None and vc.getVolume() != v:
			vc.setVolume(v, v)    # Mute remains as it was (volume.cpp: setVolume does not touch mute).
			_jurnal("volumul canalului: %d" % v)
		pune, semn = mutLaPornire(v)
		if pune and not vc.isMuted():
			vc.volumeToggleMute()
			_jurnal("mutul tinut minte, pus la pornire")
		if v is None and not pune:
			return None
		try:
			from Components.VolumeControl import VolumeControl
			inst = VolumeControl.instance
			if inst is not None:
				inst.volumeDialog.setValue(0 if vc.isMuted() else vc.getVolume())
				if pune and semn:
					# Icon disappears automatically after the "Mute icon duration" setting, at boot after at least
					# MUT_PORNIRE_MIN_MS ("Always" stays forever).
					arata = getattr(inst, "arataMut", None)
					if arata is not None:
						arata(MUT_PORNIRE_MIN_MS)
					else:
						inst.muteDialog.show()
		except Exception:
			pass
	except Exception as e:
		_jurnal("volumul nu s-a pus: %s" % e)
		return None
	return v


def _ceasVolum(ms):
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _STARE["ceas_volum"] is None:
		_STARE["ceas_volum"] = eTimer()
		_STARE["ceas_volum"].callback.append(_aplicaVolum)
	_STARE["ceas_volum"].start(ms, True)


def uitaVolume():
	n = memorie().uitaVolume()
	if n:
		memorie().scrieDaca(fortat=True)
	return n


# ---------------------------------------------------------------- memory writing and deferred checks

def _scrieMaiTarziu():
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _STARE["ceas_scriere"] is None:
		_STARE["ceas_scriere"] = eTimer()
		_STARE["ceas_scriere"].callback.append(_laCeasScriere)
	_STARE["ceas_scriere"].start(int(PAUZA_SCRIERE_S * 1000) + 100, True)


def _laCeasScriere():
	mem = memorie()
	if not mem.scrieDaca() and mem.de_scris_la is not None:
		_scrieMaiTarziu()


def scrieAcum():
	return memorie().scrieDaca(fortat=True)


def programeaza(intarzieri_ms):
	"""Delay checks over `intarzieri_ms` (current ms), via a single enigma2 clock."""
	try:
		from enigma import eTimer
	except ImportError:
		return
	acum = time.time()
	for ms in intarzieri_ms:
		_STARE["verificari"].append(acum + ms / 1000.0)
	_STARE["verificari"].sort()
	if _STARE["ceas"] is None:
		_STARE["ceas"] = eTimer()
		_STARE["ceas"].callback.append(_laCeasVerificare)
	_porneste_ceas()


def _porneste_ceas():
	if not _STARE["verificari"] or _STARE["ceas"] is None:
		return
	ms = max(0, int((_STARE["verificari"][0] - time.time()) * 1000))
	_STARE["ceas"].start(ms, True)


def _laCeasVerificare():
	acum = time.time() + 0.05
	_STARE["verificari"] = [t for t in _STARE["verificari"] if t > acum]
	if _STARE.get("placa_de_verificat"):
		_STARE["placa_de_verificat"] = False
		_reverificaPlaca()
	try:
		verifica()
	except Exception as e:
		_jurnal("intarzierea: %s" % e)
	_porneste_ceas()


def laSchimbareaPistei():
	"""From the AUDIO screen, after choosing another track."""
	programeaza(VERIFICARI_PISTA)
	_sincronRadio()


def _sincronRadio():
	"""Radio that does not start with board sync on PCR (boards with libreader): Components/HdsSincronRadio.py."""
	_STARE["radio_cerut"] = True
	try:
		if _STARE["radio"] is not None:
			HdsSincronRadio = _STARE["radio"]
			HdsSincronRadio.incepe(_STARE["nav"])
			return
		if _STARE["citire_radio"] is not None:
			return
		if _STARE["ceas_radio"] is None:
			from enigma import eTimer
			_STARE["ceas_radio"] = eTimer()
			_STARE["ceas_radio"].callback.append(_preiaSincronRadio)
		cerere = {"gata": False}
		_STARE["citire_radio"] = cerere
		try:
			_thread.start_new_thread(_incarcaSincronRadio, (cerere,))
		except Exception:
			_STARE["citire_radio"] = None
			raise
		_STARE["ceas_radio"].start(50, False)
	except Exception as e:
		_jurnal("sincronul radioului: %s" % e)


def _incarcaSincronRadio(cerere):
	"""Import only on worker: module reading may wait for the disk for a few seconds."""
	try:
		from Components import HdsSincronRadio
		cerere["modul"] = HdsSincronRadio
	except Exception as e:
		cerere["eroare"] = str(e)
	finally:
		cerere["gata"] = True


def _preiaSincronRadio():
	"""UI clock uses the last navigation; an import finished after standby does not start the radio."""
	cerere = _STARE["citire_radio"]
	if cerere is None or not cerere["gata"]:
		return
	_STARE["ceas_radio"].stop()
	_STARE["citire_radio"] = None
	_STARE["radio"] = cerere.get("modul")
	if cerere.get("eroare"):
		_jurnal("sincronul radioului: %s" % cerere["eroare"])
	elif _STARE["radio_cerut"]:
		_sincronRadio()


# ---------------------------------------------------------------- events

def _laEveniment(ev):
	try:
		from enigma import iPlayableService
	except Exception:
		return
	if ev == iPlayableService.evStart:
		_opresteSoftware()
		# The first zap sample runs synchronously. Restore the channel volume first.
		try:
			_aplicaVolum()
		except Exception as e:
			_jurnal("volumul la pornirea canalului: %s" % e)
		try:
			from Components import HdsJurnalZapAudio
			HdsJurnalZapAudio.incepe(_STARE["nav"])
		except Exception:
			pass
		# Board is searched again at the first check after zap (VERIFICARI_START), not here: at evStart, before
		# tuning, reading /proc/msp/sound0 (twice, via background thread) held the listener for ~11 ms on the test receiver.
		_STARE["placa_de_verificat"] = True
		programeaza(VERIFICARI_START)
		_sincronRadio()
		if _valoare("volum_software", False):
			_laSoftware()
	elif ev == getattr(iPlayableService, "evUpdatedInfo", -1):
		programeaza(VERIFICARI_PISTA)
		_sincronRadio()
	elif ev == getattr(iPlayableService, "evEnd", -2):
		_opresteSoftware()


def _reverificaPlaca():
	"""Board (/proc/msp/sound0) appears when showiframe opens the sound; if it wasn't there at interface boot, its
	rows are shown from the first channel that finds it (and the chosen AVC is applied then)."""
	try:
		from Components.SystemInfo import SystemInfo
	except Exception:
		return
	if not SystemInfo.get("HdsSunetIntarziere") and areIntarziere():
		SystemInfo["HdsSunetIntarziere"] = True
		_jurnal("placa de sunet gasita dupa pornire: intarzierea pe iesiri se poate regla")
	if not SystemInfo.get("HdsSunetAvc") and areAvc():
		SystemInfo["HdsSunetAvc"] = True
		SystemInfo["HdsSunetSoftware"] = False
		_opresteSoftware()
		aplicaAvc()


def _laSchimbareaIntarzierii(el):
	verifica()


def _laSchimbareaAvc(el):
	aplicaAvc()


def _laSchimbareaIesirii(el):
	# AC3 sent unchanged or decoded: board stops and restarts the track; delay is checked afterwards.
	programeaza(VERIFICARI_IESIRE)


def _laStandby(el):
	_opresteSoftware()
	_STARE["radio_cerut"] = False
	try:
		from Components import HdsJurnalZapAudio
		HdsJurnalZapAudio.inchide()
	except Exception:
		pass
	try:
		if _STARE["radio"] is not None:
			HdsSincronRadio = _STARE["radio"]
			HdsSincronRadio.opreste()
	except Exception:
		pass
	try:
		from Screens.Standby import inStandby
		if inStandby is not None and _dupaStandby not in inStandby.onClose:
			inStandby.onClose.append(_dupaStandby)
	except Exception as e:
		_jurnal("standby: %s" % e)


def _dupaStandby():
	if _valoare("volum_software", False):
		_laSoftware()
	try:
		aplicaAvc(fortat=True)
	except Exception as e:
		_jurnal("AVC dupa standby: %s" % e)
	programeaza(VERIFICARI_STANDBY)


def _legaNavigarea():
	nav = _nav()
	if nav is not None:
		if _laEveniment not in nav.event:
			nav.event.append(_laEveniment)
		_STARE["nav"] = nav
		# Startup channel started before binding, so its evStart was lost: volume and mute now.
		try:
			if nav.getCurrentlyPlayingServiceReference() is not None:
				_aplicaVolum()
				if _valoare("volum_software", False):
					_laSoftware()
		except Exception as e:
			_jurnal("volumul canalului de pornire: %s" % e)
		return
	_STARE["incercari"] += 1
	if _STARE["incercari"] < INCERCARI_NAVIGARE and _STARE["ceas_nav"] is not None:
		_STARE["ceas_nav"].start(ASTEPTARE_NAVIGARE_MS, True)
	else:
		_jurnal("fara Navigation dupa %d incercari" % _STARE["incercari"])


def porneste():
	"""After initConfig (Components/AVSwitch.InitAVSwitch): setting notifiers, chosen AVC (if not
	off), link at channel boot and standby exit."""
	if _STARE["pornit"]:
		return
	_STARE["pornit"] = True
	c = _c()
	c.intarziere_hdmi.addNotifier(_laSchimbareaIntarzierii, initial_call=False)
	c.intarziere_optic.addNotifier(_laSchimbareaIntarzierii, initial_call=False)
	c.volum_egal.addNotifier(_laSchimbareaAvc, initial_call=True)
	if hasattr(c, "volum_software"):
		c.volum_software.addNotifier(_laSoftware, initial_call=False)
	from Components.config import config
	try:
		av = config.av.content.items     # A missing subsection triggers KeyError (ConfigSubsection.__getattr__).
	except Exception:
		av = {}
	for nume in ("hds_sunet_iesire", "downmix_ac3", "downmix_dts"):
		el = av.get(nume)
		if el is not None:
			el.addNotifier(_laSchimbareaIesirii, initial_call=False)
	try:
		config.misc.standbyCounter.addNotifier(_laStandby, initial_call=False)
		_STARE["standby_legat"] = True
	except Exception as e:
		_jurnal("fara legatura la standby: %s" % e)
	try:
		from enigma import eTimer
		_STARE["ceas_nav"] = eTimer()
		_STARE["ceas_nav"].callback.append(_legaNavigarea)
		_STARE["ceas_nav"].start(ASTEPTARE_NAVIGARE_MS, True)
	except ImportError:
		pass


# ---------------------------------------------------------------- status, for web

def stare(rad=None):
	"""Settings, what the board shows, current channel and track, how many volumes are remembered."""
	placa = citestePlaca(rad)
	rez = {"placa": None, "pista": intarzierePista(), "volume_tinute": memorie().numarVolume(),
		"piste_tinute": memorie().numarPiste(), "volum": volumAcum()}
	if placa:
		rez["placa"] = dict((nume, (placa.get(nume) or {}).get("intarziere")) for k, nume in IESIRI)
	return rez
