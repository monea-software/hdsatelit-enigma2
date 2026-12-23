# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAfisaj.py: receiver front display (4 digits of 7 segments): what it shows, in what order and for how long.
#
# Driver (Viper 4K V20, FD650 via firedtv.ko): /dev/dbox/oled0 is the udev link to the misc oled0 device. Each byte written
# lights up a fixed shape from the driver table at its position; bytes are provided by Components/HdsAfisajLitere.py (bytes()),
# according to our letter table. 4 bytes are always written (an unwritten position does not remain empty), never ":" (a
# string with ":" is not displayed at all). In standby, Components/HdsStandbyTv.py writes "off" in
# /proc/stb/hdmi/output; before that, it writes "1" in /proc/stb/power/vfd when standby shows something (arataInAsteptare),
# so the driver leaves the display on, and "0" for "nothing" (the driver clears the display and receives no more text until "on").
# Upon exiting standby, the last string is forgotten, so the text is written again after "on". The path can be changed
# with HDS_AFISAJ_DISPOZITIV (the emulator writes to a file).
#
# Ce arata (config.hds_afisaj):
#   - list: rotation list, choices from Components/HdsAfisajDate.py („group.name:format”), each with its duration („@seconds”;
#     0 = automatic: 5 s for a text that fits, as long as scrolling takes for a long one) and, optionally, with a short label
#     before („+e”, 1 s). A choice without value now (not recording, not radio) is skipped; when no choice has value, the
#     display shows the time. A single choice in the list stays on display; a long text scrolls until it exits and restarts.
#   - events: short messages passing in front of the list (volume, mute, typed digits, new channel, REC, USB, lost
#     signal, interface startup), each with the chosen format; in standby they are not shown.
#   - standby: time, time and date on separate lines, time and next recording, or nothing.
#   - scroll speed, brightness (day and night, with night hours) and your text. The old
# "operation" setting (time, channel number, nothing), if saved, migrates once to the list (initConfig).
#
# "Character" module (Components/HdsAfisajPersonaj.py, config.hds_afisaj.personaj*): eyes and a mouth drawn from segments.
# An expression passes as a short message with source "character", at events (startup, standby, zap, signal lost, error,
# recording, volume, night) and at random; a real short message has priority, and after the expression, the display returns
# to what it was showing, as after any message. Scheduling is handled by HdsAfisajPersonaj.Personaj, on the same clock.
#
# THREAD: a single eTimer, on the enigma2 thread. At each step: the next frame of the drawing (calculated once,
# when the value changes), a write of 4 bytes only when it differs from the last one, then the clock is set
# until the next change (next frame, end of selection, value refresh, at most DORMI_MAXIM_S). Values are read only
# for the currently shown selection and at most with the period from the catalog; disk reads (Work) run on a
# separate thread, and the display takes the result at the next step. Nothing is written to eMMC: settings are
# saved only from set() (screen and web page, on OK). Channel number is counted once per zap, only when the list uses
# it, on the bouquet's C++ list (at most MAX_CANALE_NUMARATE entries); a list that is not a bouquet is not counted
# at all. The file imports nothing from enigma2 at load time: PC tests use it directly.

import _thread
import errno
import os
import sys
import threading
import time

try:
	from Components import HdsAfisajLitere as L
	from Components import HdsAfisajDate as D
	from Components import HdsAfisajPersonaj as P
except ImportError:     # PC tests load modules independently
	import HdsAfisajLitere as L
	import HdsAfisajDate as D
	import HdsAfisajPersonaj as P

DISPOZITIV = os.environ.get("HDS_AFISAJ_DISPOZITIV") or "/dev/dbox/oled0"
LUMINOZITATE = "/proc/stb/lcd/oled_brightness"
# first Viper 4K (V10, hi-dvb.ko driver): brightness is in /proc/stb/fp/oled_brightness, while lcd/oled_brightness and
# power/vfd are missing
LUMINOZITATE_FP = "/proc/stb/fp/oled_brightness"
LATIME = L.LATIME
GOL = " " * LATIME
MAX_CANALE_NUMARATE = 5000
MAX_LISTA = 24

LISTA_IMPLICITA = "ceas.ora:24"
# messages enabled by default: volume, mute, typed digits, new channel (number, then scrolled name),
# rotating dish, starting recording, channel scan and image update (percentage)
EVENIMENTE_IMPLICITE = ("evenimente.volum:n,evenimente.mut:mut,evenimente.cifre:cifre,evenimente.zap:numar_nume,"
	"evenimente.motor:sageti_grade,evenimente.rec:rec,evenimente.cautare:pr,evenimente.actualizare:upd")
ORA = "ceas.ora:24"
ASTEPTARE = ("ora", "ora_data", "rec", "stins")
ASTEPTARE_IMPLICIT = "ora"
ALEGERE_ASTEPTARE = {"ora": "asteptare.ora:24", "ora_data": "asteptare.ora_data:alternat",
	"rec": "asteptare.rec:alternat", "stins": "asteptare.stins:gol"}
# selections before the rotation list: remain for saved settings and scripts (?operation=)
FUNCTIONARE = ("ora", "canal", "stins")
FUNCTIONARE_IMPLICIT = "ora"
LISTA_DIN_FUNCTIONARE = {"ora": "ceas.ora:24", "canal": "canal.numar:dreapta", "stins": "texte.nimic:gol"}
VITEZE = ("200", "300", "450", "600")
VITEZA_IMPLICITA = "300"
DURATE = (0, 2, 3, 5, 8, 10, 15, 30)       # seconds; 0 = automatic
DURATA_FIXA_S = 5.0          # automatic, for text that fits
DURATA_BUCLA_S = 4.0         # automatic, at least this much for ring, arrows, alternating
ETICHETA_MS = 1000
MESAJ_S = 3.0
CIFRE_S = 3.5                # typed digits remain this long after the last digit (like NumberZap window)
CIFRE_DUPA_OK_S = 1.0        # after OK digits remain until zap (evStart ends them), at most this long
MOTOR_ASTEAPTA_S = 5.0       # after a zap, how long to monitor if the motor dish starts
MOTOR_PAS_S = 1.0            # while dish is moving: its status, once per second
MOTOR_MESAJ_S = 2.0          # dish message lasts this long after the last "moving" status
DORMI_MAXIM_S = 60.0
TOLERANTA_S = 0.005          # a step arriving this much earlier (clock rounding) counts as on time
# FD650 brightness: hex value is divided by 37. The first step is 37 (25 hex), so it remains lit.
# Saved steps 2-7 keep their values; turning off now has a separate selection.
TREPTE_LUMINA = ("25", "4a", "6f", "de", "103", "128", "21e")
# Qviart DUAL 4K (machine dagsmv200, MACHINEBUILD dual; FD650 via hi_keyled.ko, written by hi_drv_intf.ko from
# dags-dvb-modules 20230818). No /dev/dbox/oled0.. Read in driver: /dev/dbox/lcd0 receives ONLY writes of exactly 5
# bytes "HH:MM" (H 0-23, M 0-59) and then shows the time; any other text is ignored without error. The last written time
# (g_LcdTimeH/M) is what the driver gives the microcontroller for full shutdown, but only at the 0x123456 ioctl on lcd0,
# which neither our enigma2 nor other images send: the effect on "00:00" after shutdown is untested. /proc/progress (startup
# percentage, Tools/Profile.py)
# draws "Ld"+percentage until the first time is written: "Ld99" left on the display. So on this model, the display
# shows only the time (like other images, with the 7 segment display theme), written again at DAGS_REIMPROSPATARE_S.
MASINI_DAGS = ("dual", "dagsmv200")
DISPOZITIV_DAGS = "/dev/dbox/lcd0"
DAGS_REIMPROSPATARE_S = 10.0
# /proc/stb/lcd/oled_brightness on dagsmv200: hex value; the driver knows only these seven values (FD650 1-7 steps), "0"
# turns off; any other value is ignored (from TREPTE_LUMINA only 25 and 21e would have worked). Untested on device.
TREPTE_LUMINA_DAGS = ("25", "51", "76", "102", "127", "153", "178")
# V10: node in fp reads a decimal number ("level=%d" in hi-dvb.ko), 0-255 as in lib/gdi/lcd.cpp; light
# steps on V10 are tested on device
TREPTE_LUMINA_FP = ("1", "42", "84", "127", "169", "212", "255")
# Color LCD: steps 2-7 keep the rounding used by the LCD API.
TREPTE_LUMINA_COLOR = ("1", "42", "85", "128", "170", "212", "255")
LUMINA_SALVATA = "/var/volatile/tmp/hds-afisaj-lumina-inainte"
LUMINA_NESCHIMBATA = "neschimbat"
LUMINA_OPRITA = "oprit"
NOAPTE_LA_FEL = "la_fel"
ORE_NOAPTE_DE_LA = ("18", "19", "20", "21", "22", "23", "0")
ORE_NOAPTE_PANA_LA = ("5", "6", "7", "8", "9")
NOAPTE_DE_LA_IMPLICIT = "22"
NOAPTE_PANA_LA_IMPLICIT = "7"
MAX_TEXT = 60
MINUTAR_MINUTE = (0, 1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120)
CRONOMETRU = ("porneste", "opreste", "zero")
RENUMARARE_S = 30.0          # web page: channel number counted again at most this often

# device opening: without blocking and without control terminal (flags missing on PC, in tests)
_DESCHIDERE = os.O_WRONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0)

# ids that request the channel number (counting goes through bouquet: only when needed)
_CER_NUMARUL = ("canal.numar", "canal.numar_nume", "canal.cate")
# previous channel messages, ended at zap
_SE_INCHEIE_LA_ZAP = ("evenimente.cifre", "evenimente.zap", "evenimente.fara_semnal")
# service events after which its information (image, sound, broadcast) is read again
_EV_INFO = ("evUpdatedInfo", "evUpdatedEventInfo", "evVideoSizeChanged", "evVideoFramerateChanged",
	"evVideoProgressiveChanged", "evVideoGammaChanged")
# short messages that are also character events (expression passes after message, when message is chosen)
_PERSONAJ_LA_MESAJ = {"evenimente.pornire": "pornire", "evenimente.eroare": "eroare", "evenimente.rec": "rec",
	"evenimente.volum": "volum", "evenimente.mut": "mut"}
# events of a failed recording; after one, the end of recording no longer brings the smile
_REC_ESUAT = ("evRecordFailed", "evRecordWriteError", "evRecordAborted")
REC_ESUAT_S = 120.0


def N_(text):
	return text


# skin.alegeAfisaj messages (in skin.py they are simple, unmarked strings), translated here on display: _(mesaj_tema)
N_("Tema de afisaj nu este instalata.")
N_("Tema de afisaj nu poate fi citita.")
N_("Tema de afisaj se aplica la repornirea interfetei.")


# Only controls with known values, under the two panel directories. No nodes are created.
_LED_DESCRIERI = (
	("ledpowercolor", N_("Culoarea LED-ului la funcționare"), "culoare"),
	("ledstandbycolor", N_("Culoarea LED-ului în așteptare"), "culoare"),
	("ledsuspendledcolor", N_("Culoarea LED-ului la oprire completă"), "culoare"),
	("power4x7on", N_("Afișajul la funcționare"), "pornit"),
	("power4x7suspend", N_("Afișajul la oprire completă"), "pornit"),
)
# power4x7*: display power of 4 digits (Octagon SF8008, Uclan Ustym 4K PRO, same board), not an LED. The driver receives
# "on" / "off" and reads "1" / "0": a written "1" leaves it on 0 (tested on a SF8008), so the write goes through _scrie4x7.
# power4x7standby is not a setting: the "Standby" choice follows (lit when standby shows something, off at "nothing"), like
# /proc/stb/power/vfd on Viper 4K. The driver keeps it on 0 from startup, and without it, the display remained black
# in standby with the chosen "Time" (Ustym 4K PRO on 0.7.3).
NODURI_4X7_ASTEPTARE = ["/proc/stb/fp/power4x7standby", "/proc/stb/lcd/power4x7standby"]
_ASTEPTARE_SCRISE = {}
LED_CONTROALE = tuple("led_%s_%s" % (dosar, nume)
	for dosar in ("fp", "lcd") for nume, _titlu, _fel in _LED_DESCRIERI)
LED_NODURI = {"led_%s_%s" % (dosar, nume): "/proc/stb/%s/%s" % (dosar, nume)
	for dosar in ("fp", "lcd") for nume, _titlu, _fel in _LED_DESCRIERI}
_LED_DATE = {"led_%s_%s" % (dosar, nume): (titlu, fel)
	for dosar in ("fp", "lcd") for nume, titlu, fel in _LED_DESCRIERI}
_LED_SCRISE = {}
_LED_ERORI = set()
# "ledpowercolor" family (manufacturer's HiSilicon driver: Amiko Viper 4K V10, hi-dvb.ko; Octagon SF8008 / MINI,
# Uclan Ustym 4K PRO, Qviart DUAL 4K and their boards): the front LED shows ONLY the color from /proc/stb/fp/ledpowercolor;
# ledstandbycolor is not taken alone in standby, and ledsuspendledcolor goes to full shutdown (microcontroller).
# As in OE-Alliance (same machines), in standby, the "standby" color is written to ledpowercolor, and on exit, the
# "operation" one (Wlad, forum 948 #2172: on V10 the LED does not change color in standby). Colors have names (1
# blue, 2 red, 3 purple; on DUAL only blue), and from the factory, as in OE-Alliance: blue for operation, purple
# in standby, red for full shutdown. With "Unchanged" chosen for operation, the color read at standby entry is
# put back (kept in LED_PUTERE_SALVAT, tmpfs: even after an interface restart in standby).
MASINI_LED_PUTERE = ("viper4k", "sf8008", "sf8008m", "ustym4kpro", "ustym4ks2ottx", "beyonwizv2", "dual", "dagsmv200",
	"sfx6008", "sx88v2", "sx888", "og2s4k", "spiderx4k", "ironplus")
MASINI_LED_ALBASTRU = ("dual", "dagsmv200")     # panel has only blue
LED_IMPLICIT_FAMILIE = {"led_fp_ledpowercolor": "1", "led_fp_ledstandbycolor": "3", "led_fp_ledsuspendledcolor": "2"}
LED_PUTERE_SALVAT = "/tmp/hds-led-putere"
_LED_STANDBY_LEGAT = []

# The panel latches the effect only after both light settings have been reapplied.
LED_FRONTAL_NODURI = tuple("/proc/stb/fp/led_" + k for k in ("blink", "fade", "color", "brightness"))
_EFECTE_FRONTALE = {"fix": ("00000000", "00000000"), "clipire": ("000710ff", "00000007")}


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsAfisaj] %s" % text)


def satfinderScena(masurare=None):
	"""Color panel Satfinder source, from measurement already started on TV or web."""
	if masurare is None:
		GS = sys.modules.get("Components.HdsGasireSemnal")
		if GS is None:
			return None
		masurare = GS._masurare
	if masurare is None or masurare.faza not in ("acord", "motor", "prins", "fara_semnal", "pierdut"):
		return None
	st = masurare.stare()
	return dict(pagina="satfinder", titlu=_("Găsire semnal"),
		calitate=st.get("calitate_la_suta"), nivel=st.get("nivel_la_suta"),
		blocat=bool(st.get("blocat")), detaliu=st.get("tp_text", ""))


# ---------------------------------------------------------------- rotation list

class Intrare(object):
	"""A selection from the rotation list: data, format, duration (seconds, 0 = automatic) and short label before."""
	__slots__ = ("d", "f", "durata", "eticheta")

	def __init__(self, d, f, durata=0, eticheta=False):
		self.d = d
		self.f = f
		self.durata = durata
		self.eticheta = eticheta

	def id(self):
		return D.idAlegere(self.d, self.f)

	def text(self):
		t = self.id()
		if self.durata:
			t += "@%d" % self.durata
		if self.eticheta:
			t += "+e"
		return t

	def __eq__(self, alt):
		return isinstance(alt, Intrare) and self.text() == alt.text()

	def __ne__(self, alt):
		return not self.__eq__(alt)

	__hash__ = None


def durataPotrivita(durata):
	"""Closest duration among DURATIONS."""
	try:
		durata = int(durata)
	except (TypeError, ValueError):
		return 0
	return min(DURATE, key=lambda x: (abs(x - durata), -x))


def _parteLista(parte):
	""""group.name:format@duration+e" -> Entry or None."""
	parte = parte.strip()
	eticheta = parte.endswith("+e")
	if eticheta:
		parte = parte[:-2]
	alegerea, _sep, durata = parte.partition("@")
	d, f = D.alegere(alegerea)
	if d is None or d.grupa in (D.GRUPA_EVENIMENTE, D.GRUPA_ASTEPTARE):
		return None
	return Intrare(d, f, durataPotrivita(durata) if durata else 0, eticheta and D.areEticheta(d, f))


def citesteLista(text):
	"""Rotation list from saved text; what is no longer known is skipped."""
	rez = []
	for parte in (text or "").split(","):
		if not parte.strip():
			continue
		i = _parteLista(parte)
		if i is not None:
			rez.append(i)
		if len(rez) >= MAX_LISTA:
			break
	return rez


def scrieLista(intrari):
	return ",".join(i.text() for i in intrari)


def valideazaLista(text):
	"""(list, None) or (None, message) for text coming from screen or web: an unknown selection changes
	nothing."""
	rez = []
	for parte in (text or "").split(","):
		if not parte.strip():
			continue
		i = _parteLista(parte)
		if i is None:
			return None, _("Alegerea „%s” nu există.") % parte.strip()[:40]
		rez.append(i)
	if len(rez) > MAX_LISTA:
		return None, _("Lista de rotire poate avea cel mult %d alegeri.") % MAX_LISTA
	return rez, None


def citesteEvenimente(text):
	"""{id data: Format} for chosen short messages."""
	rez = {}
	for parte in (text or "").split(","):
		d, f = D.alegere(parte.strip())
		if d is not None and d.grupa == D.GRUPA_EVENIMENTE:
			rez[d.id] = f
	return rez


def valideazaEvenimente(text):
	rez = {}
	for parte in (text or "").split(","):
		if not parte.strip():
			continue
		d, f = D.alegere(parte.strip())
		if d is None or d.grupa != D.GRUPA_EVENIMENTE:
			return None, _("Alegerea „%s” nu există.") % parte.strip()[:40]
		rez[d.id] = f
	return rez, None


def scrieEvenimente(evenimente):
	"""Saved text, in catalog order (so two identical saves give the same text)."""
	return ",".join(D.idAlegere(d, evenimente[d.id]) for d in D.CATALOG if d.id in evenimente)


def textDurata(durata):
	if not durata:
		return _("automat")
	return _("%d s") % durata


# ---------------------------------------------------------------- settings

def alegeriFunctionare():
	return [("ora", _("Ora")), ("canal", _("Numărul canalului")), ("stins", _("Nimic (afișaj stins)"))]


def alegeriAsteptare():
	return [("ora", _("Ora")), ("ora_data", _("Ora și data, pe rând")), ("rec", _("Ora și următoarea înregistrare")),
		("stins", _("Nimic (afișaj stins)"))]


def alegeriViteza():
	return [("200", _("Repede")), ("300", _("Normală")), ("450", _("Încet")), ("600", _("Foarte încet"))]


def alegeriLuminozitate():
	return [(LUMINA_NESCHIMBATA, _("Neschimbată")), (LUMINA_OPRITA, _("Oprit"))] + [
		(str(i), _("Treapta %d din 7") % i) for i in range(1, 8)]


def alegeriLuminozitateNoapte():
	return [(NOAPTE_LA_FEL, _("La fel ca ziua")), (LUMINA_OPRITA, _("Oprit"))] + [
		(str(i), _("Treapta %d din 7") % i) for i in range(1, 8)]


def _masina():
	"""Receiver machine (SystemInfo machinebuild, from image rules: "viper4k"), or "" when unknown
	(test PC)."""
	try:
		from Components.SystemInfo import SystemInfo
		m = SystemInfo.get("machinebuild")
		if m and m != "unknown":
			return str(m).lower()
	except Exception:
		pass
	return ""


def familieLedPutere():
	"""True on machines where the LED shows only /proc/stb/fp/ledpowercolor (MASINI_LED_PUTERE)."""
	return _masina() in MASINI_LED_PUTERE


def tineCipAprins():
	"""This family's panel can remain locked after its power is cut. In
	standby we empty the text; chip remains powered until wake-up.
	"""
	return _masina() in ("novaler4kpro", "multiboxpro")


def ledImplicit(cheie):
	"""Factory value of an LED control: on ledpowercolor family blue at operation, purple in standby and red at
	full shutdown (as in OE-Alliance), otherwise "Unchanged" (nothing written)."""
	m = _masina()
	if m in MASINI_LED_PUTERE and m not in MASINI_LED_ALBASTRU:
		return LED_IMPLICIT_FAMILIE.get(cheie, LUMINA_NESCHIMBATA)
	return LUMINA_NESCHIMBATA


def alegeriLed(cheie):
	"""Driver values, common to screen and web page. Colors depend on panel."""
	date = _LED_DATE.get(cheie)
	if date is None:
		return []
	alegeri = [(LUMINA_NESCHIMBATA, _("Neschimbată")), ("0", _("Oprit"))]
	if date[1] == "culoare":
		masina = _masina()
		if masina in MASINI_LED_ALBASTRU:
			alegeri.append(("1", _("Albastru")))
		elif masina in MASINI_LED_PUTERE:
			alegeri.extend((("1", _("Albastru")), ("2", _("Roșu")), ("3", _("Violet"))))
		else:
			alegeri.extend((str(i), _("Culoarea %d") % i) for i in (1, 2, 3))
	else:
		alegeri.append(("1", _("Pornit")))
	return alegeri


_LED_VAZUTE = None
_LED_FARA_JURNAL = []
_IO_LENT_PANA = {}


def _inainteIO(cale):
	if time.monotonic() < _IO_LENT_PANA.get(cale, 0):
		raise OSError(errno.EAGAIN, 'Afisajul raspunde greu; scrierea se reia automat.')
	return time.monotonic()


def _dupaIO(cale, inceput):
	acum = time.monotonic()
	if acum - inceput >= .1:
		if len(_IO_LENT_PANA) >= 32:
			_IO_LENT_PANA.pop(next(iter(_IO_LENT_PANA), None), None)
		_IO_LENT_PANA[cale] = acum + 30
		_jurnal('nodul %s a raspuns in %.3f s; pauza 30 s intre incercari' % (cale, acum-inceput))


def _jurnalNoduriPanou():
	"""Once, when no known LED node exists: names of panel nodes, as assistance to see what the driver offers."""
	for dosar in ("/proc/stb/fp", "/proc/stb/lcd"):
		try:
			nume = sorted(n for n in os.listdir(dosar) if len(n) <= 48)[:80]
		except OSError:
			continue
		_jurnal("fara LED cunoscut; %s are: %s" % (dosar, " ".join(nume) or "nimic"))


def controaleLed(citeste=True):
	"""Only LEDs offered by the present driver; no node is assumed by model."""
	global _LED_VAZUTE
	c = _cfg()
	rez = []
	semn = tuple((k, LED_NODURI[k]) for k in LED_CONTROALE)
	inainte = time.monotonic()
	if _LED_VAZUTE is not None and _LED_VAZUTE[0] == semn and inainte < _LED_VAZUTE[1]:
		chei = _LED_VAZUTE[2]
	else:
		chei = [k for k in LED_CONTROALE if os.path.exists(LED_NODURI[k])]
		if time.monotonic() - inainte >= .1:
			_LED_VAZUTE = semn, time.monotonic()+30, chei
		if not chei and not _LED_FARA_JURNAL:
			_LED_FARA_JURNAL.append(True)
			_jurnalNoduriPanou()
	for cheie in chei:
		nod = LED_NODURI[cheie]
		actual = None
		if citeste:
			try:
				with open(nod, "r", encoding="ascii") as f:
					actual = f.read(32).strip()
			except (IOError, OSError, UnicodeError):
				pass
		titlu = _(_LED_DATE[cheie][0])
		aceleasi = [k for k in chei if _LED_DATE[k][0] == _LED_DATE[cheie][0]]
		if len(aceleasi) > 1:
			titlu = _("%s (%d)") % (titlu, aceleasi.index(cheie) + 1)
		rez.append({"cheie": cheie, "titlu": titlu, "nod": nod,
			"alegeri": alegeriLed(cheie), "valoare": getattr(c, cheie).value,
			"eroare": nod in _LED_ERORI, "actual": actual})
	return rez


def _citesteNod(nod):
	try:
		with open(nod, "r", encoding="ascii") as f:
			return f.read(32).strip()
	except (IOError, OSError, UnicodeError):
		return None


def _scrieNod(nod, text):
	# Without O_CREAT: a node withdrawn by the driver between detection and write remains absent.
	inainte = _inainteIO(nod)
	try:
		fd = os.open(nod, _DESCHIDERE | os.O_TRUNC)
		with os.fdopen(fd, "w", encoding="ascii") as f:
			f.write(text)
	finally:
		_dupaIO(nod, inainte)


def _profilLedFrontal():
	"""Recognize the panel protocol without assuming a model, color or brightness."""
	profil = []
	for nod in LED_FRONTAL_NODURI:
		v = _citesteNod(nod)
		if not v or len(v) != 8 or any(c not in "0123456789abcdefABCDEF" for c in v):
			return None
		profil.append(v.lower())
	return tuple(profil) if tuple(profil[:2]) in _EFECTE_FRONTALE.values() else None


def _aplicaLedFrontal(element, trezire=False):
	if not trezire and _inAsteptareAcum():
		return
	from Components.HdsAfisajCompat import permite
	if not permite("leduri"):
		return
	initial = _profilLedFrontal()
	efect = _EFECTE_FRONTALE.get(element.value)
	if not initial or not efect or initial[:2] == efect:
		return
	dorit = efect + initial[2:]
	try:
		for nod, valoare in zip(LED_FRONTAL_NODURI, dorit):
			_scrieNod(nod, valoare + "\n")
		if _profilLedFrontal() != dorit:
			raise OSError("panel readback mismatch")
	except OSError as eroare:
		_jurnal("front LED: %s" % eroare)
		# A failed register must not prevent restoration of the remaining ones.
		for nod, valoare in zip(LED_FRONTAL_NODURI, initial):
			try:
				_scrieNod(nod, valoare + "\n")
			except OSError as e:
				_jurnal("front LED restore %s: %s" % (nod, e))


def _e4x7(nod):
	return "power4x7" in os.path.basename(nod)


def _scrie4x7(nod, pornit):
	"""A power4x7* node: first "on" / "off" (SF8008 / Ustym 4K PRO driver), then, if read-back does not show the
	value, digit ("1" / "0", other driver). -> the text that stuck (or the last one tried)."""
	cifra = "1" if pornit else "0"
	text = cifra
	for text in (("on" if pornit else "off"), cifra):
		_scrieNod(nod, text)
		if _citesteNod(nod) in (cifra, text):
			return text
	return text


_4x7Lacat = threading.Lock()
_4x7Cereri = {}
_4x7Esuate = set()
_4x7Activ = None
_4x7Pornit = False


def _preia4x7():
	with _4x7Lacat:
		esuate = tuple(_4x7Esuate)
		_4x7Esuate.clear()
	for nod in esuate:
		_LED_SCRISE.pop(nod, None)
		_ASTEPTARE_SCRISE.pop(nod, None)


def _scrie4x7Fundal(nod, pornit):
	"""A single writer for display nodes; last selection remains in queue."""
	global _4x7Pornit, _4x7Activ
	with _4x7Lacat:
		if _4x7Activ == (nod, pornit):
			_4x7Cereri.pop(nod, None)
			return
		if nod not in _4x7Cereri and len(_4x7Cereri) >= 8:
			raise OSError(errno.EBUSY, "Scrierea afisajului este ocupata")
		_4x7Cereri[nod] = pornit
		if _4x7Pornit:
			return
		_4x7Pornit = True
	def lucru():
		global _4x7Pornit, _4x7Activ
		while True:
			with _4x7Lacat:
				if not _4x7Cereri:
					_4x7Pornit = False
					_4x7Activ = None
					return
				nod = next(iter(_4x7Cereri))
				pornit = _4x7Cereri.pop(nod)
				_4x7Activ = (nod, pornit)
			try:
				_scrie4x7(nod, pornit)
			except Exception as e:
				with _4x7Lacat:
					_4x7Esuate.add(nod)
				_jurnal("afisajul pe fir: %s" % type(e).__name__)
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		with _4x7Lacat:
			_4x7Pornit = False
			_4x7Esuate.update(_4x7Cereri)


def aplicaAfisajInAsteptare(forteaza=False):
	"""power4x7standby after the "Standby" choice (arataInAsteptare). Same gates as /proc/stb/power/vfd in
	Components/HdsStandbyTv.py: "power" resource left to the image and without the manufacturer's screen for the
	display. Called at startup, at save, and at standby entry; writes only when the desired value changes."""
	_preia4x7()
	noduri = [n for n in NODURI_4X7_ASTEPTARE if os.path.exists(n)]
	if not noduri:
		return True
	from Components.HdsAfisajCompat import permite
	if not permite("alimentare"):
		_ASTEPTARE_SCRISE.clear()
		return True
	try:
		from Components.HdsFunctiiImagine import disponibil as functieImagine
		if functieImagine("afisaj"):
			return True
	except ImportError:  # old tests load only this module
		pass
	pornit = arataInAsteptare()
	reusit = True
	for nod in noduri:
		if not forteaza and _ASTEPTARE_SCRISE.get(nod) == pornit:
			continue
		try:
			_scrie4x7Fundal(nod, pornit)
			_ASTEPTARE_SCRISE[nod] = pornit
		except (IOError, OSError) as eroare:
			reusit = False
			_ASTEPTARE_SCRISE.pop(nod, None)
			_jurnal("nu pot scrie afisajul in asteptare %s: %s" % (nod, eroare))
	return reusit


def aplicaLeduri(forteaza=False):
	"""Apply existing LED settings, without file creation and without repeated writes; then display in standby."""
	asteptare = aplicaAfisajInAsteptare(forteaza)
	from Components.HdsAfisajCompat import permite
	if not permite("leduri"):
		_LED_SCRISE.clear()
		_LED_ERORI.clear()
		return asteptare
	reusit = asteptare
	for control in controaleLed(citeste=False):
		nod, valoare = control["nod"], control["valoare"]
		if valoare == LUMINA_NESCHIMBATA:
			_LED_SCRISE.pop(nod, None)
			_LED_ERORI.discard(nod)
			continue
		if not isinstance(valoare, str) or valoare not in dict(control["alegeri"]):
			continue
		if not forteaza and _LED_SCRISE.get(nod) == valoare:
			continue
		try:
			if _e4x7(nod) and valoare in ("0", "1"):
				_scrie4x7Fundal(nod, valoare == "1")
			else:
				_scrieNod(nod, valoare)
			_LED_SCRISE[nod] = valoare
			_LED_ERORI.discard(nod)
		except (IOError, OSError) as eroare:
			reusit = False
			if nod not in _LED_ERORI:
				_jurnal("nu pot scrie LED-ul %s: %s" % (nod, eroare))
			_LED_ERORI.add(nod)
	if _inAsteptareAcum():
		# settings saved from web while receiver is in standby: LED remains on standby color
		reusit = aplicaLedInAsteptare(True) is not False and reusit
	return reusit


def _inAsteptareAcum():
	import sys
	m = sys.modules.get("Screens.Standby")
	return getattr(m, "inStandby", None) is not None


def aplicaLedInAsteptare(inAsteptare):
	"""ledpowercolor family (MASINI_LED_PUTERE): in standby the "standby" color in ledpowercolor, on exit the "operation"
	one (or, with "Unchanged", the color read at entry). Returns True if it wrote, None if it had nothing to do,
	False on a failed write. Other machines: nothing (their driver changes the LED itself, or has no nodes)."""
	if not familieLedPutere():
		return None
	nod = LED_NODURI.get("led_fp_ledpowercolor")
	if not nod or not os.path.exists(nod):
		return None
	from Components.HdsAfisajCompat import permite
	if not permite("leduri"):
		return None
	c = _cfg()
	putere = c.led_fp_ledpowercolor.value
	asteptare = c.led_fp_ledstandbycolor.value if os.path.exists(LED_NODURI.get("led_fp_ledstandbycolor", "")) \
		else LUMINA_NESCHIMBATA
	try:
		if inAsteptare:
			if asteptare == LUMINA_NESCHIMBATA:
				return None
			if putere == LUMINA_NESCHIMBATA and not os.path.exists(LED_PUTERE_SALVAT):
				inainte = _citesteNod(nod)
				if inainte:
					with open(LED_PUTERE_SALVAT, "w", encoding="ascii") as f:
						f.write(inainte)
			_scrieNod(nod, asteptare)
			_LED_SCRISE.pop(nod, None)       # aplicaLeduri writes the operation color again on exit
			return True
		valoare = putere
		if valoare == LUMINA_NESCHIMBATA:
			valoare = None
			if os.path.exists(LED_PUTERE_SALVAT):
				with open(LED_PUTERE_SALVAT, "r", encoding="ascii") as f:
					valoare = f.read(32).strip() or None
		if os.path.exists(LED_PUTERE_SALVAT):
			os.remove(LED_PUTERE_SALVAT)
		if valoare is None:
			return None
		_scrieNod(nod, valoare)
		if putere != LUMINA_NESCHIMBATA:
			_LED_SCRISE[nod] = valoare
		return True
	except (IOError, OSError, UnicodeError) as eroare:
		_jurnal("nu pot scrie LED-ul in asteptare %s: %s" % (nod, eroare))
		return False


def _laStandbyLed(element=None):
	"""config.misc.standbyCounter: entry into standby (inStandby is already set); exit via onClose."""
	import sys
	ecran = getattr(sys.modules.get("Screens.Standby"), "inStandby", None)
	if ecran is None:
		return
	aplicaLedInAsteptare(True)
	try:
		if _laIesireStandbyLed not in ecran.onClose:
			ecran.onClose.append(_laIesireStandbyLed)
	except AttributeError:
		pass


def _laIesireStandbyLed():
	aplicaLedInAsteptare(False)
	frontal = getattr(_cfg(), "led_frontal", None)
	if frontal is not None:
		_aplicaLedFrontal(frontal, trezire=True)


def legaLedInAsteptare():
	"""Subscribe once for power LEDs and panels with a separate blink controller."""
	if _LED_STANDBY_LEGAT:
		return False
	from Components.config import config
	frontal = getattr(config.hds_afisaj, "led_frontal", None)
	if frontal is None and not familieLedPutere():
		return False
	config.misc.standbyCounter.addNotifier(_laStandbyLed, initial_call=False)
	_LED_STANDBY_LEGAT.append(True)
	if frontal is not None and _inAsteptareAcum():
		_laStandbyLed()
	if not _inAsteptareAcum() and os.path.exists(LED_PUTERE_SALVAT):
		aplicaLedInAsteptare(False)      # interface restarted in standby: operation color back
	return True


def alegeriNoapteDeLa():
	return [(h, _("de la ora %s") % h) for h in ORE_NOAPTE_DE_LA]


def alegeriNoaptePanaLa():
	return [(h, _("până la ora %s") % h) for h in ORE_NOAPTE_PANA_LA]


def alegeriOras():
	"""Timezones for "Time from another city" (image list, /etc/timezone.xml), with "none" first."""
	return [("", _("niciunul"))] + D.fusurile()


def alegeriMinutar():
	return [("0", _("Oprit"))] + [(str(m), _("%d minute") % m) for m in MINUTAR_MINUTE if m]


def alegeriCronometru():
	return [("porneste", _("Pornește")), ("opreste", _("Oprește")), ("zero", _("De la zero"))]


def textMinutar(acum=None):
	"""Timer status, as text: "off" or remaining time."""
	s = D.minutarRamas(time.time() if acum is None else acum)
	if s is None:
		return _("oprit")
	return _("rămas %s") % ("%d:%02d" % divmod(s, 60))


def textCronometru(acum=None):
	v = D.cronometruScurs(time.time() if acum is None else acum)
	if v is None:
		return _("la zero, oprit")
	text = "%d:%02d" % divmod(v[0], 60)
	return (_("merge: %s") if v[1] else _("oprit la %s")) % text


def minutar(minute):
	"""Starts timer on display (0 = stops it). Returns (success, message)."""
	try:
		minute = int(minute)
	except (TypeError, ValueError):
		return False, _("Valoarea „%s” nu se poate alege aici.") % ("%s" % minute)[:20]
	if minute not in MINUTAR_MINUTE:
		return False, _("Valoarea „%s” nu se poate alege aici.") % ("%d" % minute)
	D.pornesteMinutar(minute)
	actualizeaza()
	return True, (_("Minutarul numără %d minute.") % minute) if minute else _("Minutarul e oprit.")


def cronometru(ce):
	"""Timer on display: "start", "stop", "zero". Returns (success, message)."""
	if ce not in CRONOMETRU:
		return False, _("Valoarea „%s” nu se poate alege aici.") % ("%s" % ce)[:20]
	D.cronometru(ce)
	actualizeaza()
	return True, textCronometru()


def caleLumina():
	"""(brightness node, its steps): lcd/oled_brightness when it exists (Viper 4K V20, V30, V40, as before), otherwise
	fp/oled_brightness (first Viper 4K, V10), otherwise (None, None)"""
	if os.path.exists(LUMINOZITATE):
		if profilOra():
			return LUMINOZITATE, TREPTE_LUMINA_DAGS
		return LUMINOZITATE, TREPTE_LUMINA_COLOR if _lcdDuo2() is not None else TREPTE_LUMINA
	if os.path.exists(LUMINOZITATE_FP):
		return LUMINOZITATE_FP, TREPTE_LUMINA_FP
	return None, None


def areLuminaPanou():
	"""The text panel writes brightness directly, unlike bitmap and color LCDs."""
	return (os.path.exists(LUMINOZITATE) or os.path.exists(LUMINOZITATE_FP)) and not esteColor() and not monocromDisponibil()


def _luminaBruta(cale):
	"""Preserve driver spelling (decimal or hex), including a zero level."""
	v = _citesteNod(cale) or ""
	cifre = v[2:] if v.lower().startswith("0x") else v
	return v if 0 < len(cifre) <= 8 and all(c in "0123456789abcdefABCDEF" for c in cifre) else ""


def valoareLumina(treapta, trepte):
	"""Hardware value: 0 turns off, all seven steps have positive values."""
	if treapta == 0:
		return "0"
	return trepte[max(1, min(len(trepte), int(treapta))) - 1]


def disponibil(cale=None):
	"""Receiver has front display (device exists)."""
	if cale is None and monocromDisponibil():
		return True
	if cale is None:
		lcd = _lcdDuo2()
		if lcd is not None:
			return lcd.detected()
	if cale is None and not esteColor():
		try:
			from Components.HdsFunctiiImagine import disponibil as functieImagine
		except ImportError:  # old tests load only this module
			functieImagine = None
		if functieImagine is not None and functieImagine("afisaj"):
			# A single controller writes the display: the manufacturer's one.
			return False
	if cale is None and _dagsKeyled():
		HdsAfisajDags = _modulDags()
		if HdsAfisajDags is not None and HdsAfisajDags.disponibil(_masina()):
			return True
	return os.path.exists(cale or caleDispozitiv()) or (cale is None and esteColor())


def profilOra():
	"""Qviart DUAL 4K (dagsmv200): display is written via /dev/dbox/lcd0 and shows only "HH:MM" time."""
	return _masina() in MASINI_DAGS and not os.path.exists("/dev/dbox/oled0")


def caleDispozitiv():
	"""Device of those 4 digits: /dev/dbox/lcd0 on dagsmv200 (without HDS_AFISAJ_DISPOZITIV), otherwise DEVICE."""
	if not os.environ.get("HDS_AFISAJ_DISPOZITIV") and profilOra():
		return DISPOZITIV_DAGS
	return DISPOZITIV


def _dagsKeyled():
	"""NEU1212A (union 0.8.1): Qviart DUAL 4K has two paths, both untested on device. KDS0912A: /dev/dbox/lcd0
	with "HH:MM" (manufacturer driver path, as in other images) when it exists; ASR1212Q: segment masks
	via /dev/hi_keyled (HdsAfisajDags) only when lcd0 is missing. Final choice after test on receiver."""
	return (_masina() in MASINI_DAGS and not os.environ.get("HDS_AFISAJ_DISPOZITIV")
		and not (profilOra() and os.path.exists(DISPOZITIV_DAGS)))


def _modulDags():
	try:
		from Components import HdsAfisajDags
	except ImportError:
		return None
	return HdsAfisajDags


def _lcdDuo2():
	# Query the existing native instance in memory; no model/device IO here.
	clasa = getattr(sys.modules.get("enigma"), "eDBoxLCD", None)
	if clasa is not None:
		lcd = clasa.getInstance()
		identifica = getattr(lcd, "isHdsDuo2", None)
		if identifica is not None and identifica():
			return lcd
	return None


class _PregatireColor(object):
	"""A single background read; only the complete photo leaves the worker."""
	def __init__(self):
		self.fotografie = None
		self.pornit = False
		self.reia = 0.0
		self.zavor = _thread.allocate_lock()

	def cere(self):
		if self.fotografie is not None or self.pornit or time.monotonic() < self.reia:
			return
		if not self.zavor.acquire(False):
			return
		try:
			if self.fotografie is None and not self.pornit and time.monotonic() >= self.reia:
				self.pornit = True
				try:
					_thread.start_new_thread(self._culege, ())
				except (RuntimeError, OSError):
					self.pornit = False
					self.reia = time.monotonic() + 1.0
		finally:
			self.zavor.release()

	def _culege(self):
		try:
			# Import and cold reads remain together, without Enigma objects.
			from Components.HdsAfisajDetectie import pregateste
			self.fotografie = (pregateste(),)
		except Exception:
			# A failed preparation does not mean the panel is missing.
			self.reia = time.monotonic() + 1.0
		finally:
			self.pornit = False


_COLOR = {}
_COLOR_PREGATIRE = _PregatireColor()
_COLOR_CEAS = None
_COLOR_INCHIS = False
_COLOR_SESIUNE = []


def _opresteCeasColor():
	global _COLOR_CEAS
	ceas, _COLOR_CEAS = _COLOR_CEAS, None
	if ceas is not None:
		ceas.stop()
		ceas.callback[:] = []


def _actualizeazaInfoColor():
	"""Configured consumers receive the result late on the interface thread."""
	config = getattr(sys.modules.get("Components.config"), "config", None)
	c = getattr(config, "hds_afisaj", None)
	info = getattr(sys.modules.get("Components.SystemInfo"), "SystemInfo", None)
	if c is not None and info is not None:
		_puneSemnale(info, c)


def _cereColor():
	global _COLOR_CEAS
	if _COLOR_INCHIS or "info" in _COLOR:
		return
	_COLOR_PREGATIRE.cere()
	if _COLOR_CEAS is not None or threading.current_thread() is not threading.main_thread():
		return
	clasa = getattr(sys.modules.get("enigma"), "eTimer", None)
	if clasa is None:
		return
	ceas = clasa()
	_COLOR_CEAS = ceas
	def publica():
		if _COLOR_INCHIS or _COLOR_CEAS is not ceas:
			return
		fotografie = _COLOR_PREGATIRE.fotografie
		if fotografie is None:
			_COLOR_PREGATIRE.cere()
			ceas.start(50, True)
			return
		marime = fotografie[0]
		_COLOR["info"] = (dict(zip(("latime", "inaltime", "bpp"), marime))
			if marime is not None else None)
		_opresteCeasColor()
		try:
			_actualizeazaInfoColor()
		except Exception as eroare:
			_jurnal("metadatele afisajului: %r" % (eroare,))
		if _COLOR_SESIUNE:
			session = _COLOR_SESIUNE.pop()
			_pornesteAfisaj(session)
	ceas.callback.append(publica)
	ceas.start(0, True)


def colorInfo():
	"""Only memory on GUI; unknown is not memorized as absent panel."""
	if "info" in _COLOR:
		return _COLOR["info"]
	_cereColor()
	return None


def esteColor():
	return colorInfo() is not None


def colorConfigurabil():
	if esteColor():
		return True
	try:
		return _cfg().panou_ecran_browser.value == "da"
	except AttributeError:
		return False


def alegeriColorLive():
	texte = {"nu": _("Nu"), "imagine": _("Numai imaginea"),
		"osd": _("Imaginea cu OSD"), "osd_singur": _("Numai OSD")}
	try:
		from Components.HdsAfisajColor import IesireLive
	except ImportError:
		return [("nu", texte["nu"])]
	return [(m, texte[m]) for m in IesireLive().capabilitati()]


def alegeriColorOsdCanal():
	return [("nu", _("Nu")), ("da", _("Da"))]


def alegeriColorOsdZoom():
	return [(str(z), "%d%%" % z) for z in (100, 125, 150, 175, 200)]


def alegeriColorPicon():
	# "langa_nume" (default): the picon in the right panel of the channel page; the other two take the whole display
	return [("nu", _("Deloc")), ("langa_nume", _("Lângă numele canalului")),
		("singur", _("Piconul singur")), ("nume_ora", _("Piconul cu numele si ora"))]


# Color display themes drawn by us: "orbit" is the HD Satelit theme so far (rotation list, all pages); the others
# show the watched channel with large letters (Components/HdsAfisajRandare._temaMare), while you watch TV.
AFISAJ_HDS = "HDSatelit/display/skin_display.xml"
# Themes with picon (picon_*) take the channel picon without other settings; those with the current program also have its progress
# bar, after "Colored progress bar" (Components/HdsAfisajScena.TEME_CU_PICON, TEME_CU_BARA).
TEME_COLOR = ("orbita", "picon_mare", "text_mare", "ora_urmatoarea", "picon_ora", "picon_emisiune", "picon_ora_emisiune", "canal_progres_ora")
TEMA_COLOR_IMPLICITA = "orbita"


def alegeriColorTema():
	return [("orbita", _("HD Satelit")), ("picon_mare", _("Picon mare și numele canalului")),
		("text_mare", _("Ora și numele canalului, foarte mari")),
		("ora_urmatoarea", _("Ora mare și emisiunea următoare")),
		("picon_ora", _("Picon și ora")), ("picon_emisiune", _("Picon și emisiunea de acum")),
		("picon_ora_emisiune", _("Picon, ora și emisiunea de acum")),
		("canal_progres_ora", _("Canalul sus, progres, ora și tunerul"))]


def valoareTema(fisier, tema):
	"""Value from "Display theme" list: theme file, plus "#theme" for our large themes."""
	if fisier == AFISAJ_HDS and tema in TEME_COLOR and tema != TEMA_COLOR_IMPLICITA:
		return fisier + "#" + tema
	return fisier


def citesteTema(valoare):
	"""(file, color theme) from a value of "Display theme" list; theme is None for external themes."""
	fisier, _diez, tema = (valoare or "").partition("#")
	if fisier == AFISAJ_HDS:
		return fisier, tema or TEMA_COLOR_IMPLICITA
	return valoare, None


def alegeriColorBara():
	return [("da", _("Da")), ("nu", _("Nu"))]


def alegeriColorAnimatii():
	return [("nu", _("Nu")), ("da", _("Da"))]


def alegeriControlAfisaj():
	return [("auto", _("Automat")),
		("extern", _("Pluginul sau tema de afisaj"))]


def alegeriStapanAfisaj():
	return [("auto", _("Automat")), ("imagine", _("HD Satelit")), ("plugin", "LCD4Linux")]


def extensieAfisajInstalata():
	from Components.HdsAfisajStapan import instalat
	return instalat()


def afisajConfigurabil(c=None):
	c = c or _cfg()
	return (disponibil() or any(os.path.exists(LED_NODURI[k]) for k in LED_CONTROALE) or extensieAfisajInstalata() or
		any(getattr(c, "panou_" + k).value == "da" for k in ("rama_samsung", "rama_pearl", "ecran_browser")))


def monocromDisponibil():
	try:
		import skin
		return skin.afisajMonocromDisponibil()
	except Exception:
		return False


def alegeriMonocrom():
	return [("nu", _("Nu")), ("da", _("Da"))]


def monocromAles():
	try:
		import skin
		return "da" if skin.config.skin.hds_mono.value else "nu"
	except Exception:
		return "nu"


def alegeriTemaAfisaj():
	""""Display theme" list: on the color display, our themes (HD Satelit and the large ones, in place), then external
	display themes (skin_display*.xml, after interface restart)."""
	try:
		import skin
		lista = list(skin.listaAfisaje())
	except ImportError:
		lista = [(AFISAJ_HDS, _("HD Satelit"))]
	if not colorConfigurabil():
		return lista
	ale_noastre = [(valoareTema(AFISAJ_HDS, t), e) for t, e in alegeriColorTema()]
	return ale_noastre + [(v, e) for v, e in lista if v != AFISAJ_HDS]


def _temaAfisaj():
	try:
		from Components.config import config
		return config.skin.display_skin.value
	except AttributeError:
		return AFISAJ_HDS


def _afisajExternIncarcat():
	"""External display theme loaded now (skin.afisajExternActiv), or ""."""
	try:
		import skin
		f = getattr(skin, "afisajExternActiv", None)
		return f() if callable(f) else ""
	except Exception:
		return ""


def temaColor():
	"""Chosen color theme (TEME_COLOR); "orbit" when the setting is missing."""
	try:
		v = _cfg().color_tema.value
	except Exception:
		return TEMA_COLOR_IMPLICITA
	return v if v in TEME_COLOR else TEMA_COLOR_IMPLICITA


def temaAfisajAleasa():
	"""Value of "Display theme" row (screen and web page): theme file, with "#theme" for large themes."""
	fisier = _temaAfisaj()
	return valoareTema(fisier, temaColor()) if colorConfigurabil() else fisier


def _migreaza(c):
	"""Old "operation" setting, saved (channel number or nothing), migrates once to the rotation list; then
	it is cleared, so it doesn't migrate again. Written to disk at next settings save."""
	vechi = c.functionare.saved_value
	if c.lista.saved_value is None and vechi in LISTA_DIN_FUNCTIONARE and vechi != FUNCTIONARE_IMPLICIT:
		c.lista.value = LISTA_DIN_FUNCTIONARE[vechi]
		c.lista.save()
		_jurnal("setarea veche functionare=%s trece in lista: %s" % (vechi, c.lista.value))
	if vechi is not None:
		c.functionare.value = FUNCTIONARE_IMPLICIT
		c.functionare.save()
	_treceRamasPeHm(c)


# HDSatelit 0.7.5: playback.remaining time (how much is left of the movie) had only "minus" format (-89). Whoever chose
# it migrates once to "hm_ms" (1H26 over an hour, 5648 = 56:48 under an hour; tester's request), with duration and label
# preserved. The sign from "elapsed" is also set when there was nothing to migrate, so a choice made after update remains.
TRECERE_RAMAS = "ramas_hm"


def _treceRamasPeHm(c):
	trecute = [t for t in (c.trecute.value or "").split(",") if t]
	if TRECERE_RAMAS in trecute:
		return
	vechi = "redare.ramas:minus"
	parti = (c.lista.value or "").split(",")
	noi = []
	for parte in parti:
		p = parte.strip()
		if p == vechi or p.startswith(vechi + "@") or p.startswith(vechi + "+"):
			p = "redare.ramas:hm_ms" + p[len(vechi):]
			noi.append(p)
		else:
			noi.append(parte)
	nou = ",".join(noi)
	if nou != (c.lista.value or ""):
		c.lista.value = nou
		c.lista.save()
		_jurnal("cat mai e din film: formatul cu minus trece pe ore si minute: %s" % nou)
	trecute.append(TRECERE_RAMAS)
	c.trecute.value = ",".join(trecute)
	c.trecute.save()


def initConfig():
	"""config.hds_afisaj and SystemInfo["HdsAfisaj"] (menu entry)."""
	_cereColor()
	from Components.config import config
	if "hds_afisaj" in config.content.items:
		# LCD0612A: a first initialization failed in the middle (config.hds_afisaj done, signals not) no longer leaves
		# the menu without Front Panel Display until restart: next call (starts from mytest) sets them.
		_semnaleLipsa(config.hds_afisaj)
		return
	from Components.config import ConfigSubsection, ConfigSelection, ConfigText
	c = ConfigSubsection()
	config.hds_afisaj = c
	c.control_afisaj = ConfigSelection(default="auto", choices=alegeriControlAfisaj())
	c.stapan_afisaj = ConfigSelection(default="auto", choices=alegeriStapanAfisaj())
	c.lista = ConfigText(default=LISTA_IMPLICITA, fixed_size=False)
	c.functionare = ConfigSelection(default=FUNCTIONARE_IMPLICIT, choices=alegeriFunctionare())
	c.asteptare = ConfigSelection(default=ASTEPTARE_IMPLICIT, choices=alegeriAsteptare())
	c.evenimente = ConfigText(default=EVENIMENTE_IMPLICITE, fixed_size=False)
	c.viteza = ConfigSelection(default=VITEZA_IMPLICITA, choices=alegeriViteza())
	c.luminozitate = ConfigSelection(default=LUMINA_NESCHIMBATA, choices=alegeriLuminozitate())
	c.luminozitate_asteptare = ConfigSelection(default=LUMINA_NESCHIMBATA, choices=alegeriLuminozitate())
	c.luminozitate_noapte = ConfigSelection(default=NOAPTE_LA_FEL, choices=alegeriLuminozitateNoapte())
	c.noapte_de_la = ConfigSelection(default=NOAPTE_DE_LA_IMPLICIT, choices=alegeriNoapteDeLa())
	c.noapte_pana_la = ConfigSelection(default=NOAPTE_PANA_LA_IMPLICIT, choices=alegeriNoaptePanaLa())
	c.text = ConfigText(default="", fixed_size=False)
	c.oras = ConfigText(default="", fixed_size=False)        # timezone for another city (e.g., "Asia/Tokyo")
	c.personaj = ConfigSelection(default=P.PORNIT_IMPLICIT, choices=P.alegeriPornit())
	c.personaj_ritm = ConfigSelection(default=P.RITM_IMPLICIT, choices=P.alegeriRitm())
	c.personaj_noaptea = ConfigSelection(default=P.NOAPTEA_IMPLICIT, choices=P.alegeriNoaptea())
	c.color_live = ConfigSelection(default="nu", choices=[
		("nu", _("Nu")), ("imagine", _("Numai imaginea")),
		("osd", _("Imaginea cu OSD")), ("osd_singur", _("Numai OSD"))])
	c.color_osd_zoom = ConfigSelection(default="100", choices=alegeriColorOsdZoom())
	c.color_osd_canal = ConfigSelection(default="nu", choices=alegeriColorOsdCanal())
	# picon next to channel name, enabled from factory (our forum 1013 #1597); whoever saved another choice keeps it.
	c.color_picon = ConfigSelection(default="langa_nume", choices=alegeriColorPicon())
	c.color_tema = ConfigSelection(default=TEMA_COLOR_IMPLICITA, choices=alegeriColorTema())
	c.color_bara = ConfigSelection(default="da", choices=alegeriColorBara())
	c.color_animatii = ConfigSelection(default="nu", choices=alegeriColorAnimatii())
	from Components import HdsAfisajPagini as PP
	for cheie, _titlu in PP.OPTIUNI:
		setattr(c, "panou_" + cheie, ConfigSelection(default="nu", choices=alegeriPanou()))
	for cheie, _titlu in PP.CAMPURI:
		if cheie in PP.ALEGERI_CAMPURI:
			setattr(c, "panou_" + cheie, ConfigSelection(default=PP.ALEGERI_CAMPURI[cheie][0][0], choices=PP.ALEGERI_CAMPURI[cheie]))
		else:
			setattr(c, "panou_" + cheie, ConfigText(default="", fixed_size=False))
	c.panou_plan = ConfigText(default="{}", fixed_size=False)
	for cheie in LED_CONTROALE:
		setattr(c, cheie, ConfigSelection(default=ledImplicit(cheie), choices=alegeriLed(cheie)))
	if all(os.access(n, os.R_OK | os.W_OK) for n in LED_FRONTAL_NODURI) and _profilLedFrontal():
		c.led_frontal = ConfigSelection(default="fix", choices=[
			("fix", _("Lumină fixă")), ("clipire", _("Clipire"))])
		c.led_frontal.addNotifier(_aplicaLedFrontal, initial_call=False)
	# migrations done once (_migrate), separated by comma; shown nowhere.
	c.trecute = ConfigText(default="", fixed_size=False)
	try:
		_migreaza(c)
	except Exception as e:
		_jurnal("setarea veche: %r" % (e,))
	try:
		from Components.SystemInfo import SystemInfo
	except Exception as e:
		_jurnal("SystemInfo: %r" % (e,))
	else:
		_puneSemnale(SystemInfo, c)


def _configurabilSigur(c):
	try:
		return afisajConfigurabil(c)
	except Exception as e:
		_jurnal("afisajConfigurabil: %r; intrarea ramane dupa dispozitiv si leduri" % (e,))
		return disponibil() or any(os.path.exists(LED_NODURI[k]) for k in LED_CONTROALE)


def _tftExtern():
	"""LCD0612A: Vu+ Duo2's separate color TFT (/dev/lcd2), which only LCD4linux draws (type 9), with extension
	applied. On Duo2 HdsAfisajColor remains false (eDBoxLCD is the 140x32 VFD, color engine is not allowed on it)."""
	if _lcdDuo2() is None or esteColor():
		return False
	# extension loaded, not just its files: an extension that didn't load has nothing to open
	from Components.HdsAfisajStapan import MODUL
	return sys.modules.get(MODUL) is not None


def _semnaleLipsa(c):
	try:
		from Components.SystemInfo import SystemInfo
	except Exception:
		return
	if any(k not in SystemInfo for k in ("HdsAfisaj", "HdsAfisajColor", "HdsAfisajSimplu")):
		_puneSemnale(SystemInfo, c)


def _puneSemnale(info, c):
	"""Menu and web /menu display signals, separated. LCD0612A (forum 792 #6341 and #6377, adam59, Vu+ Duo2 0.8.0
	A5): previously all were in a single thread, with afisajConfigurabil (new in A5) first; an error there left
	HdsAfisajColor/HdsAfisajSimplu unset, and Front Panel Display entries (small and color displays) disappeared;
	config.hds_afisaj was already set, so no subsequent initConfig would set them."""
	def pune(cheie, calcul):
		try:
			info[cheie] = bool(calcul())
		except Exception as e:
			_jurnal("semnalul %s: %r" % (cheie, e))
	# On color LCD, compatibility handles light and drawing separately.
	pune("HdsAfisajColor", esteColor)
	pune("HdsAfisajSimplu", lambda: info.get("Display", False) and not esteColor())
	pune("HdsAfisajTftExtern", _tftExtern)
	pune("HdsLedFrontal", lambda: hasattr(c, "led_frontal"))
	pune("HdsAfisaj", lambda: _configurabilSigur(c))
	_jurnal("semnale: " + " ".join("%s=%s" % (k, info.get(k, "-")) for k in
		("Display", "HdsAfisaj", "HdsAfisajColor", "HdsAfisajSimplu", "HdsAfisajTftExtern")))


def _cfg():
	from Components.config import config
	initConfig()
	return config.hds_afisaj


# Allowed settings values for choices (screen and web page).
VALORI = {
	"control_afisaj": ("auto", "extern"),
	"stapan_afisaj": ("auto", "imagine", "plugin"),
	"asteptare": ASTEPTARE,
	"viteza": VITEZE,
	"luminozitate": (LUMINA_NESCHIMBATA, LUMINA_OPRITA) + tuple(str(i) for i in range(1, 8)),
	"luminozitate_asteptare": (LUMINA_NESCHIMBATA, LUMINA_OPRITA) + tuple(str(i) for i in range(1, 8)),
	"luminozitate_noapte": (NOAPTE_LA_FEL, LUMINA_OPRITA) + tuple(str(i) for i in range(1, 8)),
	"noapte_de_la": ORE_NOAPTE_DE_LA,
	"noapte_pana_la": ORE_NOAPTE_PANA_LA,
	"personaj": P.PORNIT,
	"personaj_ritm": P.RITMURI,
	"personaj_noaptea": P.NOAPTEA,
	"color_live": ("nu", "imagine", "osd", "osd_singur"),
	"color_osd_zoom": ("100", "125", "150", "175", "200"),
	"color_osd_canal": ("nu", "da"),
	"color_picon": ("nu", "langa_nume", "singur", "nume_ora"),
	"color_tema": TEME_COLOR,
	"color_bara": ("da", "nu"),
	"color_animatii": ("da", "nu"),
}


def alegeriPanou():
	return [("nu", _("No")), ("da", _("Yes"))]


def seteaza(lista=None, asteptare=None, evenimente=None, viteza=None, luminozitate=None, luminozitate_noapte=None,
		noapte_de_la=None, noapte_pana_la=None, text=None, functionare=None, oras=None, personaj=None, personaj_ritm=None,
		personaj_noaptea=None, color_live=None, color_picon=None, color_osd_zoom=None, color_osd_canal=None,
		color_bara=None, color_animatii=None,
		control_afisaj=None, tema_afisaj=None, leduri=None, color_tema=None, mono_hds=None, stapan_afisaj=None,
		luminozitate_asteptare=None, **panou):
	"""Change, save, and apply immediately (screen and web page). Returns (success, message); an invalid value changes
	nothing. `tema_afisaj` is the value of the "Display theme" list: the theme file, with "#tema" for our large themes
	(applied immediately); only an external theme (different file) requires an interface restart."""
	from Components.config import configfile
	c = _cfg()
	if mono_hds is not None and mono_hds not in ("da", "nu"):
		return False, _("Valoarea „%s” nu se poate alege aici.") % str(mono_hds)[:20]
	from Components import HdsAfisajStapan as ST
	ST.alegere()
	if stapan_afisaj is not None and not extensieAfisajInstalata():
		return False, _("Alegerea nu este validă.")
	if mono_hds == "da" and not monocromDisponibil():
		return False, _("Receptorul acesta nu are afișaj în față.")
	if tema_afisaj is not None and tema_afisaj not in dict(alegeriTemaAfisaj()):
		return False, _("Tema de afisaj nu exista.")
	tema_fisier, repornire = None, False
	if tema_afisaj is not None:
		tema_fisier, tema = citesteTema(tema_afisaj)
		if tema is not None and colorConfigurabil():
			color_tema = tema
		# File selection is always written (explicit: an external TV theme no longer overwrites our skin_display);
		# restart is only needed when the file changes or when selecting our theme over a currently loaded
		# external one.
		repornire = tema_fisier != _temaAfisaj() or (tema is not None and bool(_afisajExternIncarcat()))
	noi = {}
	if panou:
		from Components import HdsAfisajPagini as PP
		import json
		if set(panou) - set(PP.CHEI):
			return False, _(PP.EROARE)
		for cheie, v in panou.items():
			if not isinstance(v, str):
				return False, _(PP.EROARE)
			if not PP.sursaValida(cheie, v):
				return False, _("Alegerea nu este validă.")
			if cheie in {"panou_" + n for n, _t in PP.OPTIUNI} and v not in ("da", "nu"):
				return False, _(PP.EROARE)
			if cheie[6:] in PP.ALEGERI_CAMPURI and v not in dict(PP.ALEGERI_CAMPURI[cheie[6:]]):
				return False, _(PP.EROARE)
			if cheie == "panou_plan":
				try:
					v = json.dumps(PP.valideaza(v), ensure_ascii=False, separators=(",", ":"))
				except ValueError:
					return False, _(PP.EROARE)
			elif len(v) > 1024 or any(ord(c) < 32 for c in v):
				return False, _(PP.EROARE)
			noi[cheie] = v
	if leduri is not None:
		if not isinstance(leduri, dict):
			return False, _("Setările LED-urilor nu sunt valide.")
		for cheie, valoare in leduri.items():
			if cheie not in LED_CONTROALE or (valoare != LUMINA_NESCHIMBATA
					and not os.path.exists(LED_NODURI[cheie])):
				return False, _("Controlul LED nu este disponibil.")
			if not isinstance(valoare, str) or valoare not in dict(alegeriLed(cheie)):
				return False, _("Valoarea LED-ului nu este acceptată.")
			noi[cheie] = valoare
	if color_live is not None and color_live != "nu":
		if not esteColor() or color_live not in dict(alegeriColorLive()):
			return False, _("Driverul nu ofera acest mod live pe afisaj.")
	if color_picon is not None and color_picon != "nu" and not colorConfigurabil():
		return False, _("Receptorul nu are ecran color.")
	if functionare is not None:
		if functionare not in FUNCTIONARE:
			return False, _("Alegerea pentru receptorul pornit nu există.")
		lista = LISTA_DIN_FUNCTIONARE[functionare]
	if lista is not None:
		intrari, eroare = valideazaLista(lista)
		if eroare:
			return False, eroare
		noi["lista"] = scrieLista(intrari)
	if evenimente is not None:
		ev, eroare = valideazaEvenimente(evenimente)
		if eroare:
			return False, eroare
		noi["evenimente"] = scrieEvenimente(ev)
	valori = {"asteptare": asteptare, "viteza": viteza, "luminozitate": luminozitate,
		"luminozitate_asteptare": luminozitate_asteptare,
		"luminozitate_noapte": luminozitate_noapte, "noapte_de_la": noapte_de_la, "noapte_pana_la": noapte_pana_la,
		"personaj": personaj, "personaj_ritm": personaj_ritm,
		"personaj_noaptea": personaj_noaptea, "color_live": color_live,
		"color_picon": color_picon, "color_osd_zoom": color_osd_zoom, "color_osd_canal": color_osd_canal,
		"control_afisaj": control_afisaj, "stapan_afisaj": stapan_afisaj,
		"color_bara": color_bara, "color_animatii": color_animatii, "color_tema": color_tema}
	for cheie in sorted(VALORI):
		v = valori[cheie]
		if v is None:
			continue
		if v not in VALORI[cheie]:
			if cheie == "asteptare":
				return False, _("Alegerea pentru așteptare nu există.")
			return False, _("Valoarea „%s” nu se poate alege aici.") % v[:20]
		noi[cheie] = v
	if text is not None:
		noi["text"] = u"".join(ch for ch in u"%s" % text if ch >= u" ")[:MAX_TEXT].strip()
	if oras is not None:
		if oras and oras not in dict(D.fusurile()):
			return False, _("Valoarea „%s” nu se poate alege aici.") % oras[:20]
		noi["oras"] = oras
	if tema_fisier is not None:
		import skin
		reusit, mesaj_tema = skin.alegeAfisaj(tema_fisier, salveaza=False)
		if not reusit:
			return False, _(mesaj_tema)
	for cheie, v in noi.items():
		el = getattr(c, cheie)
		el.value = v
		el.save()
	if mono_hds is not None:
		import skin
		repornire = repornire or (skin.config.skin.hds_mono.value != (mono_hds == "da"))
		skin.config.skin.hds_mono.value = mono_hds == "da"
		skin.config.skin.hds_mono.save()
	configfile.save()
	from Components.SystemInfo import SystemInfo
	SystemInfo["HdsAfisaj"] = afisajConfigurabil(c)
	from Components import HdsAfisajTableta as AT
	AT.actualizeaza()
	if panou:
		PP.actualizeaza()
	if stapan_afisaj is not None:
		ST.schimba(stapan_afisaj)
		if ST.stare()["tranzitie"]:
			return True, _(ST.ASTEPTARE)
		if ST.stare()["eroare"]:
			return True, _(ST.EROARE)
	leduri_ok = aplicaLeduri(forteaza=leduri is not None)
	if _afisaj is None:
		if not leduri_ok:
			return True, _("Salvat, dar LED-urile nu au putut fi schimbate.")
		return True, (_("Salvat. Tema se aplica dupa repornirea interfetei.")
			if repornire else _("Salvat."))
	_afisaj.citesteSetarile()
	_afisaj.previzualizare = None
	_afisaj.previzualizareAsteptare = None
	_afisaj.previzualizarePana = None
	_afisaj.lumina = None
	_afisaj.reporneste()
	if not leduri_ok:
		return True, _("Salvat, dar LED-urile nu au putut fi schimbate.")
	if repornire:
		return True, _("Salvat. Tema se aplica dupa repornirea interfetei.")
	from Components.HdsAfisajCompat import permite
	if not permite("lcd" if esteColor() else "text"):
		return True, _("Salvat.")
	if _afisaj.eroare is not None:
		return True, _("Salvat, dar afișajul nu primește textul. Repornește receptorul.")
	return True, _("Salvat. Afișajul s-a schimbat pe loc.")


def previzualizeaza(lista=None, asteptare=None, termen=None):
	"""Selection screen and web page: the actual display shows the on-screen list before saving (None = back to
	saved). `termen` (seconds, web page): preview turns off automatically if no new request arrives (a page closed
	without "Save" or "Cancel" does not leave the display on the unsaved list)."""
	for motor in _motoare():
		intrari = citesteLista(lista) if lista is not None else None
		asteptare_ = asteptare if lista is not None else None
		pana = (motor.ceas() + termen) if (termen and lista is not None) else None
		if intrari is not None and intrari == motor.previzualizare and asteptare_ == motor.previzualizareAsteptare:
			motor.previzualizarePana = pana
			continue
		motor.previzualizare = intrari
		motor.previzualizareAsteptare = asteptare_
		motor.previzualizarePana = pana
		motor.reporneste()


def arePrevizualizare():
	"""The display now shows an unsaved list (screen or web page)."""
	return any(m.previzualizare is not None for m in _motoare())


# ---------------------------------------------------------------- channel number

def _numarDinLista(referinte, cheie, deplasare, cheieDe, esteCanal):
	"""Channel number `cheie` in a bouquet: offset + its position among channels (1, 2, ...), or None."""
	n = 0
	for i, r in enumerate(referinte):
		if i >= MAX_CANALE_NUMARATE:
			return None
		if not esteCanal(r):
			continue
		n += 1
		if cheieDe(r) == cheie:
			return deplasare + n
	return None


def _cateDinLista(referinte, esteCanal):
	"""Number of channels in the bouquet (excluding markers and folders), or None over MAX_CANALE_NUMARATE entries."""
	n = 0
	for i, r in enumerate(referinte):
		if i >= MAX_CANALE_NUMARATE:
			return None
		if esteCanal(r):
			n += 1
	return n


def esteBuchet(radacina, dosar):
	"""The TV list has numbers only in a bouquet, with the same condition as ChannelSelection.setRoot: the path has "FROM
	BOUQUET", is not the bouquet list ("FROM BOUQUET "bouquets."), and the root is a folder. All channels, satellites, and
	providers have no numbers."""
	try:
		cale = radacina.getPath()
		return "FROM BOUQUET" in cale and 'FROM BOUQUET "bouquets.' not in cale and bool(radacina.flags & dosar)
	except Exception:
		return False


def _serviciulRedat(session):
	"""Played service reference: Navigation has, depending on the version, getCurrentlyPlayingServiceOrGroup or only
	getCurrentlyPlayingServiceReference (the one in the image)."""
	nav = getattr(session, "nav", None)
	citeste = getattr(nav, "getCurrentlyPlayingServiceOrGroup", None) or getattr(nav,
		"getCurrentlyPlayingServiceReference", None)
	return citeste() if citeste is not None else None


def numarSiCate(session, cate=False):
	"""(played channel number, total channels in the list) from the TV channel list; None where unavailable
	(never an exception: called by both screen and display). Channels are counted only with cate=True."""
	try:
		from enigma import eServiceCenter, eServiceReference
		from Screens.InfoBar import InfoBar
	except ImportError:
		return None, None
	try:
		infobar = InfoBar.instance
		lista = getattr(infobar, "servicelist", None) if infobar else None
		ref = _serviciulRedat(session)
	except Exception as e:
		_jurnal("serviciul redat: %r" % (e,))
		return None, None
	if lista is None or ref is None:
		return None, None
	try:
		radacina = lista.getRoot()
		# Cable network list (Components/HdsRetele.py): number provided by the operator, as on the bar and in the list.
		retea = getattr(lista, "hdsReteaRadacinii", None)
		generatie = _fisierulRetelelor(radacina) if retea is not None else None
		cheie = retea(radacina) if (retea is not None and radacina is not None) else None
		if cheie is not None:
			return _numarInRetea(lista, cheie, ref, cate, generatie)
		if radacina is None or not esteBuchet(radacina, eServiceReference.isDirectory):
			return None, None
		continut = eServiceCenter.getInstance().list(radacina)
		if continut is None:
			return None, None
		referinte = continut.getContent("R", False)
		deplasare = lista.getBouquetNumOffset(radacina)
	except Exception as e:
		_jurnal("numarul canalului: %r" % (e,))
		return None, None
	fara = eServiceReference.isDirectory | eServiceReference.isMarker
	try:
		# Numbered markers (Fast Scan) act as a number, as in the list and in OE-Alliance (isNumberedMarker = 256).
		semn = getattr(eServiceReference, "isNumberedMarker", 256)
		esteCanal = lambda r: not (r.flags & fara) or bool(r.flags & semn)
		numar = _numarDinLista(referinte, ref.toCompareString(), deplasare, lambda r: r.toCompareString(), esteCanal)
		return numar, (_cateDinLista(referinte, esteCanal) if cate else None)
	except Exception as e:
		_jurnal("numararea canalelor: %r" % (e,))
		return None, None


def _fisierulRetelelor(radacina):
	"""Network file version (Components/HdsRetele.generatie: the file currently being viewed, read only if
	changed) when the list root is a network list, otherwise None. For other lists, the file is not checked."""
	try:
		from Components import HdsRetele
		if radacina is not None and HdsRetele.e_cale_de_retea(radacina.getPath()):
			return HdsRetele.generatie()
	except Exception as e:
		_jurnal("fisierul retelelor: %r" % (e,))
	return None


def _numarInRetea(lista, cheie, ref, cate, generatie=None):
	"""(operator number of the played channel, total numbered channels in the network list) or (None, ...), based on
	the current network file (`generatie`, from _fisierulRetelelor). A zap bypassing the list (from web, from
	guide) after a new scan or a manually placed file: the number comes from the new file, and the network list,
	filled from the previous file, is refilled once (hdsReteaLaZi) so the count is the new one. Unchanged
	file: only file check (os.stat), no reading and no list filling."""
	try:
		from Components import HdsRetele
		info = HdsRetele.pentru_ref(ref.toString())
	except Exception as e:
		_jurnal("numarul operatorului: %r" % (e,))
		return None, None
	numar = info.get("lcn") if info and info.get("cheie_retea") == cheie else None
	if not cate:
		return (numar or None), None
	laZi = getattr(lista, "hdsReteaLaZi", None)
	if generatie is not None and laZi is not None and getattr(lista, "hdsGeneratieRetea", None) != generatie:
		try:
			laZi()
		except Exception as e:
			_jurnal("lista retelei la zi: %r" % (e,))
	return (numar or None), len(getattr(lista, "hdsNumereRetea", None) or {})


def numarCanal(session):
	"""Played channel number (remote control digits lead to it), or None."""
	return numarSiCate(session)[0]


# ---------------------------------------------------------------- display

class _Arata(object):
	"""What is on the display: a choice drawing, its frame, when the value was read, and how long it stays."""
	__slots__ = ("intrare", "desen", "cadru", "cadruLa", "pana", "cititLa", "pereche", "repeta", "sursa")

	def __init__(self, intrare, desen, pereche, acum, sursa):
		self.intrare = intrare
		self.desen = desen
		self.pereche = pereche
		self.cadru = 0
		self.cadruLa = acum
		self.cititLa = acum
		self.pana = None
		self.repeta = desen.bucla
		self.sursa = sursa

	def masti(self):
		return self.desen.cadre[self.cadru]


class _DataPersonaj(object):
	__slots__ = ("id", "perioada")

	def __init__(self, id_):
		self.id = id_
		self.perioada = 0


class _IntrarePersonaj(object):
	"""A character expression on the display, instead of a short message choice: "personaj.<expression>" ID."""
	__slots__ = ("d", "expresie")

	def __init__(self, expresie):
		self.expresie = expresie
		self.d = _DataPersonaj("personaj." + expresie.id)

	def id(self):
		return self.d.id


def cuEticheta(d, desen):
	"""Short date label (1 s), then the value drawing."""
	scurt = D.SCURT.get(d.id)
	if not scurt or desen.bucla:
		return desen
	cadre = [L.potrivit(scurt)] + desen.cadre
	durate = [ETICHETA_MS] + desen.durate
	return D.Desen(cadre, durate, derulat=True)


class Afisaj(object):
	"""Keeps the display up to date: rotation, scrolling, short messages, waiting, and brightness."""

	def __init__(self, session, cale=None, ceas=None, doarOra=None):
		self.session = session
		self.cale = cale or caleDispozitiv()
		self._dags = None
		if cale is None and _dagsKeyled():
			HdsAfisajDags = _modulDags()
			if HdsAfisajDags is not None and HdsAfisajDags.disponibil(_masina()):
				self._dags = HdsAfisajDags.Panou()
				self.cale = HdsAfisajDags.DISPOZITIV
				doarOra = False
		self.ceas = ceas or time.time
		# dagsmv200 (profilOra): driver receives only "HH:MM"; what the engine draws does not reach the panel.
		self.doarOra = profilOra() if doarOra is None else doarOra
		self.oraScrisa = None       # Last successfully written "HH:MM".
		self.oraScrisaLa = 0.0      # time.monotonic() at that write
		self.ctx = D.Context(session, self.ceas)
		self.ultim = None           # Last successfully written string (bytes, as latin-1 text).
		self.eroare = None          # last write error (only once in the log)
		self.inAsteptare = False
		self.lista = []
		self.evenimente = {}
		self.previzualizare = None  # List on the selection screen, before saving.
		self.previzualizareAsteptare = None
		self.previzualizarePana = None  # Web page: how long to keep the preview without a new request.
		self.index = 0
		self.arata = None           # Display choice (list or waiting).
		self.mesajul = None         # Short message, over the list.
		self.zap = False
		self.pierdut = False        # tuner lost signal (evTuneFailed)
		self.motorPana = None       # How long to track the motor antenna (after a zap), or None.
		self.motorMergea = False
		self.reciteste = False
		self.lumina = None          # Written brightness level.
		self.eroareLumina = False
		self.lucrari = {}           # Disk reads: key -> {"result", "when", "working"}.
		self.zavor = threading.Lock()
		self.firPeLoc = False       # PC probes: disk read on the spot, wireless.
		self.legatVolum = False
		self.oprit = False
		self.pastreazaLaOprire = False  # Image update: "UPD" remains on the display after interface shutdown.
		self.personaj = P.Personaj()    # "Character" mode: which expression and when (settings in citesteSetarile).
		self.scrisLa = None             # When last written (expressions keep CADRU_MINIM_S between writes).
		self.recEsuatLa = None          # When a recording last failed.
		from enigma import eTimer
		self.timer = eTimer()
		self.timer.callback.append(self._laCeas)
		self.citesteSetarile()
		if session is not None:
			nav = session.nav
			nav.event.append(self._laEveniment)
			if isinstance(getattr(nav, "record_event", None), list):
				nav.record_event.append(self._laInregistrare)
		from Components.config import config
		# Settings have no notifications here: screen and web page change them via seteaza(), which applies immediately.
		config.misc.standbyCounter.addNotifier(self._intraInAsteptare, initial_call=False)
		self._legaUsb(True)

	# ---- settings ----

	def citesteSetarile(self):
		c = _cfg()
		self.lista = citesteLista(c.lista.value)
		self.evenimente = citesteEvenimente(c.evenimente.value)
		self.personaj.seteaza(c.personaj.value == "pornit", c.personaj_ritm.value, c.personaj_noaptea.value,
			self.ceas())

	def listaActiva(self):
		lista = self.previzualizare if self.previzualizare is not None else self.lista
		return lista or citesteLista(ORA)

	def viteza(self):
		try:
			return int(_cfg().viteza.value)
		except (ValueError, AttributeError):
			return int(VITEZA_IMPLICITA)

	def _trebuieNumar(self):
		ids = set(i.d.id for i in self.listaActiva())
		if ids.intersection(_CER_NUMARUL):
			return True
		f = self.evenimente.get("evenimente.zap")
		return f is not None and f.id in ("numar_nume", "numar")

	# ---- stopping ----

	def opreste(self):
		self.oprit = True
		self.timer.stop()
		if self.session is not None:
			nav = self.session.nav
			if self._laEveniment in nav.event:
				nav.event.remove(self._laEveniment)
			rec = getattr(nav, "record_event", None)
			if isinstance(rec, list) and self._laInregistrare in rec:
				rec.remove(self._laInregistrare)
		from Components.config import config
		notificari = config.misc.standbyCounter.notifiers
		if self._intraInAsteptare in notificari:
			notificari.remove(self._intraInAsteptare)
		self._legaVolumul(False)
		self._legaUsb(False)
		if not self.pastreazaLaOprire:
			if getattr(self, "doarOra", False):
				# dagsmv200: last updated time in driver (g_LcdTimeH/M), for full shutdown (not verified if it reaches there).
				self.scrieOra(forteaza=True)
			else:
				self.scrie(GOL)
		if getattr(self, "_dags", None) is not None:
			try:
				self._dags.opreste()
			except OSError as e:
				_jurnal("inchiderea panoului: %s" % e)

	# ---- writing ----

	def scrie(self, sir):
		"""Writes the WIDTH-byte string (latin-1 text, from HdsAfisajLitere.octeti) to the device."""
		from Components.HdsAfisajCompat import permite
		if not permite("text", color=False):
			return False
		sir = (sir + GOL)[:LATIME]
		if getattr(self, "doarOra", False):
			if not self.scrieOra():
				return False
			self.ultim = sir
			return True
		try:
			inainte = _inainteIO(self.cale)
			lcd = _lcdDuo2()
			if lcd is not None:
				masti = mastiDinSir(sir)
				if getattr(self, "_duoCompact", False):
					scris = lcd.writeHdsDuo2(*masti, True)
				else:
					scris = lcd.writeHdsDuo2(*masti)
				if scris != 140 * 32:
					raise OSError(errno.EIO, _("Scriere VFD incompletă."))
			elif getattr(self, "_dags", None) is not None:
				self._dags.scrie(mastiDinSir(sir))
			else:
				fd = os.open(self.cale, _DESCHIDERE)
				try:
					os.write(fd, sir.encode("latin-1"))
				finally:
					os.close(fd)
			_dupaIO(self.cale, inainte)
		except (OSError, UnicodeError) as e:
			if 'inainte' in locals():
				_dupaIO(self.cale, inainte)
			if self.eroare != getattr(e, "errno", -1):
				_jurnal("nu pot scrie in %s: %s" % (self.cale, e))
			self.eroare = getattr(e, "errno", -1)
			return False
		self.eroare = None
		self.ultim = sir
		return True

	def scrieOra(self, forteaza=False):
		"""dagsmv200: writes local time "HH:MM" (exactly 5 bytes, no newline) in /dev/dbox/lcd0. Without `forteaza`,
		only when the minute has changed or DAGS_REIMPROSPATARE_S have passed (a late write in /proc/progress puts "Ld.."
		over the time)."""
		from Components.HdsAfisajCompat import permite
		if not permite("text", color=False):
			return False
		text = time.strftime("%H:%M", time.localtime(self.ceas()))
		acum = time.monotonic()
		if (not forteaza and self.eroare is None and text == self.oraScrisa
				and acum - self.oraScrisaLa < DAGS_REIMPROSPATARE_S):
			return True
		try:
			inainte = _inainteIO(self.cale)
			try:
				fd = os.open(self.cale, _DESCHIDERE)
				try:
					os.write(fd, text.encode("ascii"))
				finally:
					os.close(fd)
			finally:
				_dupaIO(self.cale, inainte)
		except OSError as e:
			if self.eroare != getattr(e, "errno", -1):
				_jurnal("nu pot scrie ora in %s: %s" % (self.cale, e))
			self.eroare = getattr(e, "errno", -1)
			return False
		self.eroare = None
		self.oraScrisa = text
		self.oraScrisaLa = acum
		return True

	def masti(self):
		"""Masks on the display now (after the last written string)."""
		if getattr(self, "doarOra", False):
			if self.oraScrisa is None:
				return mastiDinSir(None)
			return mastiDinSir(L.octetiText(self.oraScrisa.replace(":", "")).decode("latin-1"))
		return mastiDinSir(self.ultim)

	# ---- step ----

	def _laCeas(self):
		if self.oprit:
			return
		try:
			from Components.HdsAfisajCompat import actualizeazaLeduri
			actualizeazaLeduri()
			ms = self.pas()
		except Exception as e:
			_jurnal("pasul afisajului: %r" % (e,))
			ms = int(DORMI_MAXIM_S * 1000)
		if getattr(self, "doarOra", False) and not self.oprit:
			# dagsmv200: time is kept on the panel even when the motor step fails.
			try:
				self.scrieOra()
			except Exception as e:
				_jurnal("ora pe afisaj: %r" % (e,))
		# We quickly see the start or stop of a display plugin.
		self.timer.start(min(ms, 1000), True)

	def acum(self):
		"""One step on the spot (after a change), then the clock is set again."""
		self.timer.stop()
		self._laCeas()

	actualizeaza = acum

	def reporneste(self):
		"""Current choice is restarted (settings changed)."""
		self.arata = None
		self.index = 0
		self.acum()

	def permiteMotor(self):
		from Components.HdsAfisajCompat import permite
		color = hasattr(self, "infoColor")
		return permite("lcd" if color else "text", color=color)


	def pas(self, acum=None):
		"""One step: current frame on the display; returns ms until the next step."""
		if not self.permiteMotor():
			self._cedat = True
			return 1000
		if getattr(self, "_cedat", False):
			self._cedat = False
			self.ultim, self.lumina, self.arata = None, None, None
		acum = self.ceas() if acum is None else acum
		self._legaVolumul(True)
		if self.previzualizarePana is not None and acum + TOLERANTA_S >= self.previzualizarePana:
			# Web page that previewed closed without "Save" or "Cancel": back to the saved list.
			self.previzualizare = None
			self.previzualizareAsteptare = None
			self.previzualizarePana = None
			self.arata = None
			self.index = 0
		if self.zap:
			self._zapul(acum)
		if self.pierdut:
			self._pierdutul()
		if self.motorPana is not None:
			self._motorul(acum)
		if self.mesajul is not None and acum + TOLERANTA_S >= self.mesajul.pana:
			self.mesajul = None
			self.arata = None      # Interrupted choice resumes from the start.
		self._personajul(acum)
		if self.mesajul is not None:
			a = self.mesajul
		elif self.inAsteptare:
			a = self._asteptare(acum)
		else:
			a = self._rotire(acum)
		self._avanseaza(a, acum)
		sir = L.octeti(a.masti()).decode("latin-1")
		compact = a.intrare.d.id in ("ceas.ora", "asteptare.ora", "asteptare.ora_data")
		# After a failed write, it tries again, even if the string is the same as the last written one.
		if sir != self.ultim or self.eroare is not None or compact != getattr(self, "_duoCompact", False):
			self._duoCompact = compact
			if self.scrie(sir):
				self.scrisLa = acum
		self._lumineaza(acum)
		return self._pana(a, acum)

	def _pana(self, a, acum):
		"""Milliseconds until the next step: next frame, end of choice, re-reading the value, at most
		DORMI_MAXIM_S (night brightness, reappearing choices)."""
		cand = [acum + DORMI_MAXIM_S]
		ms = a.desen.durate[a.cadru]
		if len(a.desen.cadre) > 1 and ms > 0 and (a.repeta or a.cadru + 1 < len(a.desen.cadre)):
			cand.append(a.cadruLa + ms / 1000.0)
		if a.pana is not None:
			cand.append(a.pana)
		if self.previzualizarePana is not None:
			cand.append(self.previzualizarePana)
		if self.motorPana is not None:
			cand.append(acum + MOTOR_PAS_S)
		if self.mesajul is None:
			r = self._candCiteste(a)
			if r is not None:
				cand.append(r)
		r = self._personajCand(acum)
		if r is not None:
			cand.append(r)
		return max(20, int((min(cand) - acum) * 1000.0 + 0.5))

	def _avanseaza(self, a, acum):
		n = len(a.desen.cadre)
		pasi = 0
		while n > 1 and pasi <= n:
			ms = a.desen.durate[a.cadru]
			if ms <= 0:
				break
			sfarsit = a.cadruLa + ms / 1000.0
			if acum + TOLERANTA_S < sfarsit:
				break
			if a.cadru + 1 < n:
				a.cadru += 1
			elif a.repeta:
				a.cadru = 0
			else:
				break
			a.cadruLa = sfarsit
			pasi += 1
		if pasi > n:
			a.cadruLa = acum     # Clock lagged significantly: not all steps are caught up.

	# ---- values ----

	def _valoare(self, d):
		v = D.citeste(d, self.ctx)
		if isinstance(v, D.Lucru):
			return self._dinFir(v, d)
		return v

	def _dinFir(self, lucru, d):
		acum = self.ceas()
		with self.zavor:
			st = self.lucrari.get(lucru.cheie)
			vechi = st is None or (not st["lucreaza"] and acum - st["cand"] >= max(1.0, d.perioada))
		if vechi:
			self._pornesteLucrul(lucru)
			with self.zavor:
				st = self.lucrari.get(lucru.cheie)
		if st is None or st["rezultat"] is None:
			return None
		try:
			return lucru.transforma(st["rezultat"])
		except Exception:
			return None

	def _pornesteLucrul(self, lucru):
		with self.zavor:
			st = self.lucrari.setdefault(lucru.cheie, {"rezultat": None, "cand": 0.0, "lucreaza": False})
			if st["lucreaza"]:
				return
			st["lucreaza"] = True
		ceas = self.ceas

		def lucreaza():
			try:
				r = lucru.functie()
			except Exception:
				r = None
			with self.zavor:
				st["rezultat"] = r
				st["cand"] = ceas()
				st["lucreaza"] = False
		if self.firPeLoc:
			lucreaza()
			return
		fir = threading.Thread(target=lucreaza, name="HdsAfisaj")
		fir.daemon = True
		fir.start()

	def _candCiteste(self, a):
		p = a.intrare.d.perioada
		if p <= 0:
			return None
		if p == 60:
			return (int(a.cititLa // 60) + 1) * 60.0 + 0.2     # beginning of the next minute
		if p == 1:
			return int(a.cititLa) + 1.05
		return a.cititLa + p

	def _fa(self, intrare, acum, singur, sursa):
		"""Reads the value and draws a choice; None when there is nothing to show."""
		v = self._valoare(intrare.d)
		per = D.pereche(intrare.d, intrare.f, v)
		desen = D.deseneaza(per, self.viteza(), singur)
		if desen is None:
			return None
		if intrare.eticheta:
			desen = cuEticheta(intrare.d, desen)
		a = _Arata(intrare, desen, per, acum, sursa)
		a.repeta = singur or intrare.durata > 0 or desen.bucla
		if not singur:
			a.pana = acum + self._durata(intrare, desen)
		return a

	def _durata(self, intrare, desen):
		if intrare.durata:
			return float(intrare.durata)
		if desen.fix():
			return DURATA_FIXA_S
		total = desen.durataTotala() / 1000.0
		if desen.bucla:
			return max(DURATA_BUCLA_S, total)
		if desen.durate[-1] <= 0:
			return total + DURATA_FIXA_S
		return total

	def _reciteste(self, a, acum, singur):
		"""Display choice value, re-read. False when there is nothing left to show."""
		a.cititLa = acum
		v = self._valoare(a.intrare.d)
		per = D.pereche(a.intrare.d, a.intrare.f, v)
		if per is None:
			return False
		if per == a.pereche:
			return True
		desen = D.deseneaza(per, self.viteza(), singur)
		if desen is None:
			return False
		if a.intrare.eticheta:
			desen = cuEticheta(a.intrare.d, desen)
		a.pereche = per
		if desen.cadre == a.desen.cadre:
			return True
		if not (a.desen.fix() and desen.fix()):
			a.cadru = 0
			a.cadruLa = acum
		a.desen = desen
		return True

	def _deCitit(self, a, acum):
		r = self._candCiteste(a)
		return r is not None and acum + TOLERANTA_S >= r

	# ---- list and wait ----

	def _rotire(self, acum):
		lista = self.listaActiva()
		a = self.arata
		if a is None or a.sursa != "rotire":
			return self._porneste(lista, self.index, acum)
		if a.pana is not None and acum + TOLERANTA_S >= a.pana:
			return self._porneste(lista, self.index + 1, acum)
		if self.reciteste or self._deCitit(a, acum):
			self.reciteste = False
			if not self._reciteste(a, acum, len(lista) == 1):
				return self._porneste(lista, self.index + 1, acum)
		return a

	def _porneste(self, lista, start, acum):
		n = len(lista)
		for k in range(n):
			i = (start + k) % n
			a = self._fa(lista[i], acum, n == 1, "rotire")
			if a is not None:
				self.index = i
				self.arata = a
				return a
		# Nothing to show now: time, until the next attempt.
		d, f = D.alegere(ORA)
		a = self._fa(Intrare(d, f), acum, True, "rotire")
		a.pana = acum + DURATA_FIXA_S
		self.index = (start - 1) % n if n else 0     # Next attempt starts from `start` again.
		self.arata = a
		return a

	def _asteptare(self, acum):
		a = self.arata
		if a is not None and a.sursa == "asteptare" and not self.reciteste and not self._deCitit(a, acum):
			return a
		self.reciteste = False
		cheie = self.previzualizareAsteptare or _cfg().asteptare.value
		d, f = D.alegere(ALEGERE_ASTEPTARE.get(cheie, ALEGERE_ASTEPTARE[ASTEPTARE_IMPLICIT]))
		nou = self._fa(Intrare(d, f), acum, True, "asteptare")
		if nou is None:
			d, f = D.alegere(ALEGERE_ASTEPTARE["ora"])
			nou = self._fa(Intrare(d, f), acum, True, "asteptare")
		if a is not None and a.sursa == "asteptare" and nou.desen.cadre == a.desen.cadre:
			a.cititLa = acum       # Same drawing: animation (time and date in turn) continues.
			return a
		self.arata = nou
		return nou

	# ---- short messages ----

	def mesaj(self, id_data, valoare, secunde=None):
		"""A short message over the list (volume, typed digits, new channel...), only if selected and receiver is not
		in standby. Returns True if shown. Some messages are also character events: their expression passes after the
		message (or alone, when the message is not selected)."""
		self._personajEveniment(_PERSONAJ_LA_MESAJ.get(id_data), valoare)
		if not self._puneMesaj(id_data, valoare, secunde):
			return False
		self.acum()
		return True

	def _puneMesaj(self, id_data, valoare, secunde=None):
		f = self.evenimente.get(id_data)
		d = D.DUPA_ID.get(id_data)
		if f is None or d is None or self.inAsteptare or self.oprit:
			return False
		per = D.pereche(d, f, valoare)
		acum = self.ceas()
		m = self.mesajul
		if m is not None and m.intrare.d.id == id_data and m.pereche == per and per is not None and (m.desen.bucla or
				m.desen.fix()):
			# Same message, same value, fixed or looped drawing (moving antenna, static progress): just lasts
			# longer, without restarting the animation.
			m.pana = max(m.pana, acum + (secunde if secunde is not None else MESAJ_S))
			return True
		desen = D.deseneaza(per, self.viteza())
		if desen is None:
			return False
		if secunde is None:
			if desen.derulat and not desen.bucla:
				secunde = desen.durataTotala() / 1000.0
			else:
				secunde = MESAJ_S
		a = _Arata(Intrare(d, f), desen, per, acum, "mesaj")
		a.pana = acum + secunde
		self.mesajul = a
		return True

	def gataMesaj(self, id_data, dupa=0.0):
		"""The `id_data` message (if on display) ends now, or in `dupa` seconds."""
		if self.mesajul is not None and self.mesajul.intrare.d.id == id_data:
			self.mesajul.pana = min(self.mesajul.pana, self.ceas() + dupa)
			self.acum()

	# ---- events ----

	def _laEveniment(self, ev):
		try:
			from enigma import iPlayableService
		except ImportError:
			return
		if ev == iPlayableService.evStart:
			# Channel list is already on the new channel after the loop finishes the zap: counting is done then, once; at
			# evEnd nothing is written (time would appear between two numbers).
			self.zap = True
			self.timer.start(0, True)
		elif ev == iPlayableService.evTuneFailed:
			# Signal lost (at zap or on the same channel): only "----", if selected; channel is the same.
			self.pierdut = True
			self.timer.start(0, True)
		elif ev is not None and ev in [getattr(iPlayableService, n, None) for n in _EV_INFO]:
			self.ctx.laInfo()
			self.reciteste = True
			self.timer.start(0, True)

	def _pierdutul(self):
		self.pierdut = False
		self.ctx.laInfo()
		self.reciteste = True
		self._puneMesaj("evenimente.fara_semnal", True)
		self._personajEveniment("semnal", pas=False)

	def _zapul(self, acum=None):
		self.zap = False
		self.ctx.laZap()
		if self._trebuieNumar():
			ids = set(i.d.id for i in self.listaActiva())
			numar, cate = numarSiCate(self.session, "canal.cate" in ids)
			self.ctx.numar = numar
			self.ctx.cate = cate
			self.ctx.numarAflat = True
		if self.arata is not None and self.arata.sursa == "rotire":
			self.arata = None          # Current choice, with new channel values.
		if self.mesajul is not None and self.mesajul.intrare.d.id in _SE_INCHEIE_LA_ZAP:
			self.mesajul = None        # Typed digits led here; old channel name and signal are gone.
		if "evenimente.motor" in self.evenimente:
			self.motorPana = (self.ceas() if acum is None else acum) + MOTOR_ASTEAPTA_S
		if "evenimente.zap" in self.evenimente:
			self._puneMesaj("evenimente.zap", (self.ctx.numar, self.ctx.numeServiciu()))
		self._personajEveniment("canal", pas=False)

	def _motorul(self, acum):
		"""Motor antenna, after a zap: while moving, its message (arrows or position); upon arrival, position. Status
		comes from Components/HdsMotorStare.py (a kernel query), once per second, only in the window after zap and while
		the antenna moves."""
		s = D.stareMotor()
		if s is not None and s.get("misca"):
			self.motorMergea = True
			self.motorPana = acum + MOTOR_PAS_S * 2
			self._puneMesaj("evenimente.motor", s, MOTOR_MESAJ_S)
			return
		if self.motorMergea:
			self.motorMergea = False
			self.motorPana = None
			if s is not None and s.get("grade") is not None and self._puneMesaj("evenimente.motor", s, MESAJ_S):
				return
			if self.mesajul is not None and self.mesajul.intrare.d.id == "evenimente.motor":
				self.mesajul.pana = acum
			return
		if acum + TOLERANTA_S >= self.motorPana:
			self.motorPana = None

	def _dupaZap(self):
		"""Zap, on the spot (same path as after evStart)."""
		self.zap = True
		self.acum()

	def _laInregistrare(self, serviciu, ev):
		try:
			from enigma import iRecordableService
		except ImportError:
			return
		if ev == getattr(iRecordableService, "evStart", None):
			if not self.mesaj("evenimente.rec", True):
				self.reciteste = True
				self.timer.start(0, True)
		elif ev == getattr(iRecordableService, "evEnd", None):
			# Recording finished: smile, unless it failed recently.
			acum = self.ceas()
			if self.recEsuatLa is None or not 0.0 <= acum - self.recEsuatLa <= REC_ESUAT_S:
				self._personajEveniment("rec_gata", pas=False)
			self.reciteste = True
			self.timer.start(0, True)
		elif ev in [getattr(iRecordableService, n, None) for n in _REC_ESUAT]:
			self.recEsuatLa = self.ceas()
			self._personajEveniment("rec_esuat")

	def _laPartitie(self, actiune, partitie):
		if actiune == "add" and getattr(partitie, "is_hotplug", False):
			self.mesaj("evenimente.usb", True)

	def _legaUsb(self, leaga):
		try:
			from Components.Harddisk import harddiskmanager
			lista = harddiskmanager.on_partition_list_change
		except Exception:
			return
		if leaga and self._laPartitie not in lista:
			lista.append(self._laPartitie)
		elif not leaga and self._laPartitie in lista:
			lista.remove(self._laPartitie)

	def _legaVolumul(self, leaga):
		"""Volume (config.audio.volume notifier, written by VolumeControl on every change) and mute (Mute window).
		VolumeControl appears after display startup, so binding is attempted at every step until successful."""
		if leaga == self.legatVolum:
			return
		try:
			from Components.config import config
			from Components.VolumeControl import VolumeControl
			vc = VolumeControl.instance
			volum = config.audio.volume
		except Exception:
			return
		if vc is None:
			return
		mut = getattr(getattr(vc, "muteDialog", None), "onShow", None)
		if leaga:
			volum.addNotifier(self._laVolum, initial_call=False)
			if isinstance(mut, list):
				mut.append(self._laMut)
		else:
			if self._laVolum in volum.notifiers:
				volum.notifiers.remove(self._laVolum)
			if isinstance(mut, list) and self._laMut in mut:
				mut.remove(self._laMut)
		self.legatVolum = leaga

	def _laVolum(self, element):
		try:
			self.mesaj("evenimente.volum", int(element.value))
		except (TypeError, ValueError):
			pass

	def _laMut(self):
		self.mesaj("evenimente.mut", True)

	def _intraInAsteptare(self, element):
		try:
			from Screens.Standby import inStandby
		except ImportError:
			inStandby = None
		if inStandby is None:
			return
		self.inAsteptare = True
		self.mesajul = None
		self.arata = None
		if self._iesiDinAsteptare not in inStandby.onClose:
			inStandby.onClose.append(self._iesiDinAsteptare)
		self._personajEveniment("asteptare", pas=False)
		self.acum()

	def _iesiDinAsteptare(self):
		self.inAsteptare = False
		self.arata = None
		# A write from standby can be discarded by the driver (vfd 0 and "off"): the next string is written anyway.
		self.ultim = None
		self._personajEveniment("iesire_asteptare", pas=False)
		self.acum()

	# ---- character ----

	def _starePersonaj(self, acum):
		"""What HdsAfisajPersonaj.Personaj needs to know at the current step (HdsAfisajPersonaj.Stare)."""
		m = self.mesajul
		stins = False
		if self.inAsteptare:
			stins = (self.previzualizareAsteptare or _cfg().asteptare.value) == "stins"
		return P.Stare(ocupat=m is not None and m.sursa != "personaj", inExpresie=m is not None and m.sursa == "personaj",
			inAsteptare=self.inAsteptare, stins=stins, noapte=self.esteNoapte(acum),
			previzualizare=self.previzualizare is not None,
			scrieDe=(self.scrisLa + P.CADRU_MINIM_S) if self.scrisLa is not None else 0.0)

	def _personajul(self, acum):
		"""Character expression starting now (of an event or random), as a message with source "personaj"."""
		if not self.personaj.pornit:
			return
		e = self.personaj.pas(acum, self._starePersonaj(acum))
		if e is not None:
			self._puneExpresia(e, acum)

	def _puneExpresia(self, e, acum):
		desen = P.desen(e)
		a = _Arata(_IntrarePersonaj(e), desen, ("personaj", e.id), acum, "personaj")
		a.pana = acum + desen.durataTotala() / 1000.0
		self.mesajul = a

	def _personajCand(self, acum):
		"""When the next expression comes (for the motor clock), or None."""
		if not self.personaj.pornit:
			return None
		return self.personaj.cand(acum, self._starePersonaj(acum))

	def _personajEveniment(self, nume, valoare=None, pas=True):
		"""A character event. step=True: outside the motor step, so the step is taken immediately after."""
		if nume is None or self.oprit or not self.personaj.pornit:
			return
		if self.personaj.eveniment(nume, self.ceas(), valoare) and pas:
			self.timer.start(0, True)

	def arataExpresia(self, e):
		"""Preview from screen and web page: expression on display now, once (and with mode off)."""
		self._puneExpresia(e, self.ceas())
		self.acum()

	# ---- luminozitatea ----

	def esteNoapte(self, acum=None):
		"""Current time is in the display night ("Night starts", "Night ends"): brightness and character."""
		c = _cfg()
		h = time.localtime(self.ceas() if acum is None else acum).tm_hour
		try:
			de_la, pana_la = int(c.noapte_de_la.value), int(c.noapte_pana_la.value)
		except ValueError:
			de_la, pana_la = int(NOAPTE_DE_LA_IMPLICIT), int(NOAPTE_PANA_LA_IMPLICIT)
		return (h >= de_la or h < pana_la) if de_la > pana_la else (de_la <= h < pana_la)

	def treaptaDorita(self, acum=None):
		"""Level 1-7 for current time; 0 turns off, None does not change light."""
		c = _cfg()
		zi, noapte = c.luminozitate.value, c.luminozitate_noapte.value
		if zi == LUMINA_NESCHIMBATA and noapte == NOAPTE_LA_FEL:
			return None
		noaptea = self.esteNoapte(acum)
		if noaptea and noapte != NOAPTE_LA_FEL:
			return 0 if noapte == LUMINA_OPRITA else int(noapte)
		if zi == LUMINA_OPRITA:
			return 0
		# Day "unchanged" after a dimmer night: back to the highest level.
		return int(zi) if zi != LUMINA_NESCHIMBATA else len(TREPTE_LUMINA)

	def stinsInAsteptare(self):
		"""0.8.0 FX3: in standby with "Nothing (display off)" the front light goes off too (brightness 0), not only the
		text. On Vu+ Zero 4K the lit logo stayed on at the day level."""
		return (getattr(self, "inAsteptare", False) and getattr(self, "previzualizareAsteptare", None) is None
			and _cfg().asteptare.value == "stins")

	def _treaptaAsteptare(self, acum):
		"""Return a temporary level only for real standby, never for a preview."""
		if not getattr(self, "inAsteptare", False) or getattr(self, "previzualizareAsteptare", None) is not None:
			return None
		alegere = _cfg().luminozitate_asteptare.value
		stins = self.stinsInAsteptare()
		if not stins and alegere == LUMINA_NESCHIMBATA:
			return None
		protejat = tineCipAprins()
		if stins and not protejat:
			return 0
		if alegere == LUMINA_OPRITA:
			return 1 if protejat else 0
		if alegere != LUMINA_NESCHIMBATA:
			return int(alegere)
		# These panels must stay powered even when the text is blank.
		return 1 if self.treaptaDorita(acum) == 0 else None

	def _lumineaza(self, acum):
		from Components.HdsAfisajCompat import permite
		if not permite("lumina", color=False):
			self.lumina = None
			return
		cale, trepte = caleLumina()
		if cale is None:
			return
		# Recover a pending restore once, including after a UI restart.
		if not hasattr(self, "luminaInainte"):
			self.luminaInainte = _luminaBruta(LUMINA_SALVATA) or None
		treapta = self._treaptaAsteptare(acum)
		if treapta is not None:
			if self.luminaInainte is None:
				# An empty string marks an unreadable node. Never sample it again after dimming.
				self.luminaInainte = _luminaBruta(cale)
				if self.luminaInainte:
					try:
						with open(LUMINA_SALVATA, "x", encoding="ascii") as f:
							f.write(self.luminaInainte)
					except OSError:
						pass
			restaureaza = False
		else:
			treapta = self.treaptaDorita(acum)
			restaureaza = self.luminaInainte is not None
			if restaureaza and treapta is None and not self.luminaInainte:
				treapta = len(trepte)
		if not restaureaza and (treapta is None or treapta == self.lumina):
			return
		try:
			with open(cale, "w", encoding="ascii") as f:
				f.write(self.luminaInainte if treapta is None else valoareLumina(treapta, trepte))
			self.lumina = treapta
			if restaureaza:
				self.luminaInainte = None
				try:
					os.remove(LUMINA_SALVATA)
				except OSError:
					pass
			self.eroareLumina = False
		except (IOError, OSError) as e:
			if not self.eroareLumina:
				_jurnal("nu pot scrie luminozitatea: %s" % e)
			self.eroareLumina = True

	# ---- status, for screen and web ----

	def textAcum(self):
		"""What the display shows, as readable text (screen and web page): full choice text, no scrolling."""
		a = self.mesajul or self.arata
		if a is None or not a.pereche:
			return u""
		fel, continut = a.pereche
		if fel in ("fix", "dreapta", "derulat", "punct"):
			return L.transcrie(continut)
		if fel == "bara":
			return u"%d%%" % int(round(max(0.0, min(1.0, float(continut))) * 100))
		if fel == "alternat":
			return u" / ".join(L.transcrie(x) for x in continut)
		if fel == "secventa":
			return u" ".join(L.transcrie(x[1]) for x in continut)
		if fel == "personaj":
			return P.textAcum(continut)
		return u""

	def ceArata(self):
		"""(source, choice ID) on display now: source is "rotation", "waiting", or "message"."""
		a = self.mesajul or self.arata
		if a is None:
			return None, None
		return a.sursa, a.intrare.id()


# Reads that make differences between two moments (CPU, network, frequency rate): a read at opening, so the
# first shown value already has a previous one.
_CU_DIFERENTA = ("receptor.incarcare", "retea.viteza", "semnal.debit")


class Valori(object):
	"""Current values for selection screen and web page: read with their own Context (channel number counted
	once, at opening); disk reads remain those held by the display (or missing, and the example is shown).
	A date is read once per moment (at most once per second, or its period, at most VALOARE_S): formats
	of the same date in a group have the same value, and a read with difference is not done twice in a row."""

	VALOARE_S = 5.0

	def __init__(self, session):
		self.session = session
		self.ctx = D.Context(session)
		self.numaratLa = 0.0
		self._memo = {}
		for id_ in _CU_DIFERENTA:
			d = D.DUPA_ID.get(id_)
			if d is not None:
				D.citeste(d, self.ctx)

	def reimprospateaza(self):
		"""Before a new read (web page, every few seconds): service info is read again, and reads that
		make differences (CPU, network) remain linked to the previous one; channel number is
		recounted at most once at RENUMARARE_S."""
		self.ctx.laInfo()
		if self.ctx.ceas() - self.numaratLa >= RENUMARARE_S:
			self.ctx.numarAflat = False
			for id_ in _CER_NUMARUL:
				self._memo.pop(id_, None)

	def _numara(self):
		"""Channel number and total channels in bouquet: from display, if it counted them, otherwise once here."""
		if self.ctx.numarAflat:
			return
		self.ctx.numarAflat = True
		self.numaratLa = self.ctx.ceas()
		a = _afisaj
		if a is not None and a.ctx.numarAflat and a.ctx.cate is not None:
			self.ctx.numar, self.ctx.cate = a.ctx.numar, a.ctx.cate
			return
		try:
			self.ctx.numar, self.ctx.cate = numarSiCate(self.session, True)
		except Exception as e:
			_jurnal("numarul canalului: %r" % (e,))

	def valoare(self, d):
		acum = self.ctx.ceas()
		m = self._memo.get(d.id)
		if m is not None and acum - m[0] < min(self.VALOARE_S, max(1.0, d.perioada)) and acum >= m[0]:
			return m[1]
		v = self._citeste(d)
		self._memo[d.id] = (acum, v)
		return v

	def _citeste(self, d):
		if d.id in _CER_NUMARUL:
			self._numara()
		v = D.citeste(d, self.ctx)
		if isinstance(v, D.Lucru):
			a = _afisaj
			st = a.lucrari.get(v.cheie) if a is not None else None
			if not st or st.get("rezultat") is None:
				return None
			try:
				return v.transforma(st["rezultat"])
			except Exception:
				return None
		return v

	def desen(self, d, f, viteza, singur=False):
		"""(Drawing, example) for a choice: current value, otherwise example (example=True)."""
		desen = D.deseneaza(D.pereche(d, f, self.valoare(d)), viteza, singur)
		if desen is not None:
			return desen, False
		return D.desenExemplu(d, f, viteza, singur), True


def mastiDinSir(sir):
	"""Masks lit by a string written to the display (inverse of HdsAfisajLitere.octeti)."""
	if not sir:
		return [L.GOL] * LATIME
	invers = _inversOcteti()
	return [invers.get(ord(c), L.GOL) for c in (sir + GOL)[:LATIME]]


_INVERS = {}


def _inversOcteti():
	if not _INVERS:
		for m, o in L.OCTET_PENTRU_FORMA.items():
			_INVERS[o] = m
	return _INVERS


_afisaj = None


def porneste(session):
	"""Start the front panel, including receivers with only an LED."""
	global _COLOR_INCHIS
	_COLOR_INCHIS = False
	initConfig()
	from Components import HdsAfisajPagini as PP
	PP.porneste(session)
	from Components import HdsAfisajTableta as AT
	AT.porneste(session)
	aplicaLeduri(forteaza=True)
	try:
		from Components.config import config
		frontal = getattr(config.hds_afisaj, "led_frontal", None)
		if frontal is not None:
			_aplicaLedFrontal(frontal)
		legaLedInAsteptare()
	except Exception as e:
		_jurnal("front LED startup: %r" % (e,))
	_pornesteAfisaj(session)


def _pornesteAfisaj(session):
	global _afisaj
	if _COLOR_INCHIS or _afisaj is not None:
		return
	if "info" not in _COLOR:
		# We do not choose the four-digit protocol while the geometry is unknown.
		_COLOR_SESIUNE[:] = [session]
		_cereColor()
		return
	if not disponibil() or monocromDisponibil():
		# The bitmap panel is written only by the LCD desktop, never with the four-digit text.
		return
	info = colorInfo()
	if info is not None:
		from Components.HdsAfisajColor import Afisaj as AfisajColor
		_afisaj = AfisajColor(session, info=info)
	else:
		_afisaj = Afisaj(session)
	_afisaj.acum()
	_afisaj.mesaj("evenimente.pornire", True)


def opreste():
	"""On enigma2 exit: display remains empty (in full shutdown it is held by the microcontroller)."""
	global _afisaj, _COLOR_INCHIS
	_COLOR_INCHIS = True
	_COLOR_SESIUNE[:] = []
	_opresteCeasColor()
	from Components import HdsAfisajPagini as PP
	PP.opreste()
	from Components import HdsAfisajTableta as AT
	AT.opreste()
	if _afisaj is not None:
		_afisaj.opreste()
		_afisaj = None


def actualizeaza():
	from Components import HdsAfisajTableta as AT
	AT.actualizeaza()
	aplicaLeduri()
	if _afisaj is not None:
		_afisaj.acum()


def arataInAsteptare():
	"""False only when waiting is "nothing" (off); for /proc/stb/power/vfd (Components/HdsStandbyTv.py) and
	power4x7standby (aplicaAfisajInAsteptare)."""
	try:
		return _cfg().asteptare.value != "stins"
	except Exception as e:
		_jurnal("asteptarea: %r" % (e,))
		return True


def _motoare():
	from Components import HdsAfisajTableta as AT
	tableta = getattr(AT._serviciu, "motor", None)
	return [m for m in (_afisaj, tableta) if m is not None]


def motorPornit():
	"""Starts antenna tracking even without zap, on every active display."""
	for motor in _motoare():
		try:
			if "evenimente.motor" in motor.evenimente and not motor.inAsteptare:
				motor.motorPana = motor.ceas() + MOTOR_ASTEAPTA_S
				motor.timer.start(0, True)
		except Exception as e:
			_jurnal("motorul: %r" % (e,))


ACTUALIZARE_S = 3600.0


def actualizare(pornita=True, procent=None):
	"""Image update (update screen, before writing): "UPD" (or U and percentage) on display, if "Image update" message
	is selected, and the display no longer clears on interface shutdown (writing works with enigma2 stopped,
	so "UPD" remains while writing). started=False: writing has not started, display returns. Do not discard."""
	reusit = False
	for motor in _motoare():
		try:
			if not pornita:
				motor.pastreazaLaOprire = False
				motor.gataMesaj("evenimente.actualizare")
				reusit = True
				continue
			arata = motor.mesaj("evenimente.actualizare", True if procent is None else int(procent), ACTUALIZARE_S)
			motor.pastreazaLaOprire = bool(arata)
			reusit = bool(arata) or reusit
		except Exception as e:
			_jurnal("actualizarea: %r" % (e,))
	return reusit


def arataExpresia(id_expresie):
	"""Screen and web page: selected character expression on display, now, once (and with mode off). Returns
	(success, message)."""
	e = P.expresie(id_expresie)
	if e is None:
		return False, _("Valoarea „%s” nu se poate alege aici.") % ("%s" % id_expresie)[:20]
	from Components import HdsAfisajTableta as AT
	tableta = AT.expresie(id_expresie)
	if _afisaj is None:
		return (True, P.textArata(e)) if tableta else (False, _("Afișajul pornește după ce receptorul termină pornirea."))
	try:
		_afisaj.arataExpresia(e)
	except Exception as eroare:
		_jurnal("expresia %s: %r" % (e.id, eroare))
		return False, _("Afișajul nu primește textul. Repornește receptorul.")
	return True, P.textArata(e)


def mesaj(id_data, valoare, secunde=None):
	"""For other modules: a short message on the display (e.g., search progress). Do not discard."""
	from Components import HdsAfisajTableta as AT
	tableta = AT.mesaj(id_data, valoare, secunde)
	if _afisaj is None:
		return tableta
	try:
		return _afisaj.mesaj(id_data, valoare, secunde)
	except Exception as e:
		_jurnal("mesaj %s: %r" % (id_data, e))
		return False


def cifre(text):
	"""Digits typed on remote (NumberZap window), until the last one + CIFRE_S."""
	return mesaj("evenimente.cifre", text, CIFRE_S)


def cifreGata():
	"""NumberZap window closed: digits remain at most CIFRE_DUPA_OK_S, until zap (evStart ends them), so old
	channel values do not appear between digits and the new channel."""
	for motor in _motoare():
		try:
			motor.gataMesaj("evenimente.cifre", CIFRE_DUPA_OK_S)
		except Exception as e:
			_jurnal("cifrele: %r" % (e,))


def stare():
	"""For screen and for GET /api/afisaj."""
	from Components import HdsAfisajPagini as PP
	c = _cfg()
	from Components.HdsAfisajCompat import stare as stareCompat
	compat = stareCompat(color=esteColor())
	if _afisaj is not None:
		masti = _afisaj.masti() if _afisaj.ultim is not None else [L.GOL] * LATIME
		in_asteptare = _afisaj.inAsteptare
		scris = _afisaj.eroare is None and _afisaj.ultim is not None
		sursa, alegerea = _afisaj.ceArata()
		text = _afisaj.textAcum()
	else:
		masti = [L.GOL] * LATIME
		in_asteptare = False
		scris = False
		sursa, alegerea = None, None
		text = u""
	return {
		"disponibil": disponibil(),
		"pornit": _afisaj is not None,
		"in_asteptare": in_asteptare,
		"scris": scris and not compat["cedat"],
		"control_afisaj": c.control_afisaj.value,
		"stapan_afisaj": c.stapan_afisaj.value,
		"extensie_afisaj": extensieAfisajInstalata(),
		"stapan_stare": __import__("Components.HdsAfisajStapan", fromlist=["stare"]).stare(),
		"compatibilitate": compat,
		"tema_afisaj": temaAfisajAleasa(),
		"mono_disponibil": monocromDisponibil(),
		"mono_hds": monocromAles(),
		"masti": list(masti),
		"desen": L.desenText(masti),
		"text": text,
		"sursa": sursa,
		"alegerea": alegerea,
		"lista": scrieLista(citesteLista(c.lista.value)),
		"evenimente": scrieEvenimente(citesteEvenimente(c.evenimente.value)),
		"asteptare": c.asteptare.value,
		"viteza": c.viteza.value,
		"luminozitate": c.luminozitate.value,
		"luminozitate_asteptare": c.luminozitate_asteptare.value,
		"luminozitate_noapte": c.luminozitate_noapte.value,
		"leduri": controaleLed(),
		"noapte_de_la": c.noapte_de_la.value,
		"noapte_pana_la": c.noapte_pana_la.value,
		"text_tau": c.text.value,
		"oras": c.oras.value,
		"personaj": c.personaj.value,
		"personaj_ritm": c.personaj_ritm.value,
		"personaj_noaptea": c.personaj_noaptea.value,
		"color": colorInfo(),
		"color_live": getattr(getattr(c, "color_live", None), "value", "nu"),
		"color_osd_zoom": getattr(getattr(c, "color_osd_zoom", None), "value", "100"),
		"color_osd_canal": getattr(getattr(c, "color_osd_canal", None), "value", "nu"),
		"color_picon": getattr(getattr(c, "color_picon", None), "value", "nu"),
		"color_tema": temaColor(),
		"color_bara": getattr(getattr(c, "color_bara", None), "value", "da"),
		"color_animatii": getattr(getattr(c, "color_animatii", None), "value", "nu"),
		"color_cadru": getattr(_afisaj, "color_revizie", ""),
		"color_imagine": ("picon" if getattr(_afisaj, "_picon", "")
			and getattr(_afisaj, "color_imagine", "") == _afisaj._picon
			else getattr(_afisaj, "color_imagine", "")),
		"color_text": getattr(_afisaj, "color_text", ""),
		"color_eroare": getattr(getattr(_afisaj, "live", None), "eroare", ""),
		"minutar": D.minutarRamas(time.time()),
		"minutar_text": textMinutar(),
		"cronometru_text": textCronometru(),
		**PP.setari(c),
		"panou_stare_rame": PP.stareRame(),
	}

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['initConfig', '_scrieNod'])
