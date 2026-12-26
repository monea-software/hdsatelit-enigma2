# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Game controllers (PlayStation 4/5, Xbox, gamepads and sticks with remote control) command the receiver like a remote control,
via USB cable and Bluetooth, with the same code (BTF1512A, Eduard 15.12.2026 18:19-18:20).

Path: kernel makes the controller a /dev/input/eventN device (hid-sony, hid-playstation, xpad, hid-generic; on
Bluetooth via hidp or uhid). lib/driver/rcinput.cpp opens any new eventN and grabs it exclusively (EVIOCGRAB), but
forwards only EV_KEY: the cross (ABS_HAT0X/Y), sticks and analog triggers (EV_ABS) did not reach. Here, in the same
process: we find the controller by what it knows how to send (gamepad or joystick buttons + axes), take back its
C++ socket (EVIOCGRAB 0 on its descriptor from /proc/self/fd), take it exclusively ourselves and read events. Each button
or direction becomes a receiver remote control key (eRCMapper.inject, like the virtual remote from web): press, repeat while
held (like a real remote, so also long press) and release.

Profiles: one factory default for each family (playstation, xbox, generic), chosen automatically by USB/Bluetooth ID
(Sony 054c, Microsoft 045e or xpad driver; the rest generic). Buttons are named by their location (south = X/Cross or A,
east = Circle or B...), and the code each button sends depends on the driver that bound (hid-sony/hid-playstation vs
hid-generic, on the same controller): LAYOUTS below, chosen by what the device knows (EVIOCGBIT). The user
changes any key from the Screens/HdsControlere.py screen or the /bluetooth web page ("Press the button on the controller
you want for OK") and reverts to the factory profile. Changes: /etc/enigma2/hds-controlere.json.

No imports from enigma2 on load: the logic part is tested on PC (tests/test_btf1512a_controlere.py).
"""
import json
import os
import struct
import threading
import time

CALE_PROFILURI = "/etc/enigma2/hds-controlere.json"
VERSIUNE_FISIER = 1


def N_(text):
	return text


def _(text):
	try:
		import builtins
		return builtins.__dict__.get("_", lambda s: s)(text)
	except Exception:
		return text


EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_RY, ABS_RZ, ABS_GAS, ABS_BRAKE, ABS_HAT0X, ABS_HAT0Y = 0, 1, 2, 3, 4, 5, 9, 10, 0x10, 0x11
BTN_JOYSTICK, BTN_GAMEPAD, BTN_C, BTN_Z, BTN_THUMBR = 0x120, 0x130, 0x132, 0x135, 0x13e
BTN_DPAD_UP, BTN_TRIGGER_HAPPY1 = 0x220, 0x2c0
BUS_USB, BUS_BLUETOOTH = 0x03, 0x05

# ---------------------------------------------------------------- actions (receiver remote control keys)
ACTIUNI = (
	("ok", N_("OK"), 352), ("iesire", N_("Ieșire (EXIT)"), 174), ("meniu", N_("Meniu"), 139),
	("info", N_("Info"), 358), ("epg", N_("EPG (ghidul TV)"), 365),
	("sus", N_("Sus"), 103), ("jos", N_("Jos"), 108), ("stanga", N_("Stânga"), 105), ("dreapta", N_("Dreapta"), 106),
	("canal_plus", N_("Canal +"), 402), ("canal_minus", N_("Canal -"), 403),
	("volum_plus", N_("Volum +"), 115), ("volum_minus", N_("Volum -"), 114),
	("rosu", N_("Roșu"), 398), ("verde", N_("Verde"), 399), ("galben", N_("Galben"), 400), ("albastru", N_("Albastru"), 401),
	("text", N_("Text (teletext)"), 388), ("audio", N_("Audio"), 392), ("subtitrari", N_("Subtitrări"), 370),
	("tv", N_("TV (înapoi la televizor)"), 377), ("mut", N_("Fără sunet"), 113), ("radio", N_("Radio"), 385),
	("pauza", N_("Pauză"), 119), ("redare", N_("Redare"), 207), ("stop", N_("Stop"), 128),
	("redare_pauza", N_("Redare / Pauză, ținut: Stop"), 164), ("acasa", N_("Meniu principal"), 172),
	("comenzi", N_("Toate comenzile"), 357),
	("inregistrare", N_("Înregistrare"), 167), ("derulare_inapoi", N_("Derulare înapoi"), 168),
	("derulare_inainte", N_("Derulare înainte"), 208), ("anterior", N_("< (anterior)"), 412), ("urmator", N_("> (următor)"), 407),
	("fav", "FAV", 364), ("power", N_("Pornire / standby (POWER)"), 116),
	("cifra_1", "1", 2), ("cifra_2", "2", 3), ("cifra_3", "3", 4), ("cifra_4", "4", 5), ("cifra_5", "5", 6),
	("cifra_6", "6", 7), ("cifra_7", "7", 8), ("cifra_8", "8", 9), ("cifra_9", "9", 10), ("cifra_0", "0", 11),
)
# a button with two keys: the first at a short press (sent when it is let go), the second when it is held this long
ACTIUNE_TINUTA = {"redare_pauza": "stop"}
TINERE_S = 0.6
COD_ACTIUNE = dict((a[0], a[2]) for a in ACTIUNI)
ETICHETA_ACTIUNE = dict((a[0], a[1]) for a in ACTIUNI)
NIMIC = ""


def cod_actiune(actiune):
	"""Linux code of an action key: name from ACTIONS or "code:N" (any key, from remote control tables)."""
	if actiune in COD_ACTIUNE:
		return COD_ACTIUNE[actiune]
	if isinstance(actiune, str) and actiune.startswith("cod:") and actiune[4:].isdigit():
		cod = int(actiune[4:])
		return cod if 0 < cod < 0x300 else None
	return None


def actiune_valida(actiune):
	return actiune == NIMIC or cod_actiune(actiune) is not None


def eticheta_actiune(actiune):
	if actiune in ETICHETA_ACTIUNE:
		return _(ETICHETA_ACTIUNE[actiune])
	if cod_actiune(actiune) is not None:
		return _("tasta %s") % actiune[4:]
	return _("nimic")

# ---------------------------------------------------------------- physical buttons (names by location) and their labels
DIRECTII = ("sus", "jos", "stanga", "dreapta")
BUTOANE_BAZA = ("sud", "est", "vest", "nord", "l1", "r1", "l2", "r2", "select", "start", "mod", "l3", "r3", "inapoi", "meniu", "touchpad", "mute") + \
	tuple("dpad_" + d for d in DIRECTII) + tuple("st_" + d for d in DIRECTII) + tuple("dr_" + d for d in DIRECTII)
BUTOANE_GENERICE = tuple("b%d" % i for i in range(1, 17))

_DIR_ETICHETE = {"sus": N_("sus"), "jos": N_("jos"), "stanga": N_("stânga"), "dreapta": N_("dreapta")}
ETICHETE = {
	"playstation": {"sud": N_("X (Cruce)"), "est": N_("Cerc"), "vest": N_("Pătrat"), "nord": N_("Triunghi"), "l1": "L1", "r1": "R1",
		"l2": "L2", "r2": "R2", "select": "Share / Create", "start": "Options", "mod": "PS", "l3": N_("L3 (stick stânga apăsat)"),
		"r3": N_("R3 (stick dreapta apăsat)"), "touchpad": N_("Touchpad apăsat"), "mute": N_("Mute (PS5)")},
	"xbox": {"sud": "A", "est": "B", "vest": "X", "nord": "Y", "l1": "LB", "r1": "RB", "l2": "LT", "r2": "RT",
		"select": "View / Back", "start": "Menu / Start", "mod": "Xbox", "l3": N_("LS (stick stânga apăsat)"),
		"r3": N_("RS (stick dreapta apăsat)")},
	# "inapoi" and "meniu": the two small buttons, a back arrow and three lines, of the gamepads sold for Android TV boxes; our fonts do not
	# have those signs, the Greek letter looks like the second one
	"generic": {"sud": N_("Butonul de jos"), "est": N_("Butonul din dreapta"), "vest": N_("Butonul din stânga"),
		"nord": N_("Butonul de sus"), "l1": N_("Umăr stânga"), "r1": N_("Umăr dreapta"), "l2": N_("Trăgaci stânga"),
		"r2": N_("Trăgaci dreapta"), "select": "Select / Back", "start": "Start", "mod": "Home", "l3": "L3", "r3": "R3", "inapoi": N_("Înapoi"), "meniu": "Ξ"},
}
FAMILII = (("playstation", N_("PlayStation 4 / 5")), ("xbox", N_("Xbox")), ("generic", N_("Alte controlere și telecomenzi")),
	("ir_usb", N_("Telecomanda prin receptor IR pe USB")))

# ---------------------------------------------------------------- USB IR receivers (Eduard 15.12 19:16) The
# USB IR receiver (mceusb, imon, rc-core sticks) provides an evdev node with EV_MSC/MSC_SCAN: decoded IR code (NEC,
# RC-5, RC-6). A code from profile ir_usb becomes a profile key; a key the kernel already knows (MCE map in kernel,
# rc-rc6-mce) passes through as is. Profile buttons: "ir_<hex code>" and "key_<Linux code>".
# Factory profile: receiver remote Amiko Viper 4K (extended NEC, address 0x02 0xCD, so code 0x02CDxx, like
# the built-in sensor; table in Components/HdsTelecomenziDate.py, BUTOANE_VIPER). Other remotes: "Learn remote".
IR_PROTOCOALE = ("nec", "rc-5", "rc-6")
# known USB IR receivers (mceusb, imon), for when the kernel doesn't bind them to rc-core (test and kernels without rc-core)
IR_USB_ID = frozenset(("0471:0815", "045e:006d", "1784:0001", "1784:0006", "1784:0007", "1784:0008", "1784:000a", "1784:0011",
	"0609:031d", "0609:0322", "0609:0334", "0609:0353", "03ee:2501", "1509:9242", "1308:c001", "147a:e015", "147a:e016",
	"147a:e017", "147a:e018", "15c2:0036", "15c2:0038", "15c2:003c", "15c2:0041", "15c2:0042", "15c2:0043", "15c2:0044",
	"15c2:0045", "15c2:ffdc", "15c2:0034", "1934:5168", "0dfc:0001", "2304:0225", "1460:9150", "0bc7:0006", "1b80:d3b2"))
_VIPER_NEC = ((116, 0x0C), (113, 0x02), (373, 0x31), (227, 0x32), (438, 0x33), (2, 0x06), (3, 0x60), (4, 0x61), (5, 0x62),
	(6, 0x63), (7, 0x64), (8, 0x65), (9, 0x66), (10, 0x09), (412, 0x01), (11, 0x05), (407, 0x43), (365, 0x44), (358, 0x4C),
	(103, 0x55), (105, 0x03), (352, 0x1A), (106, 0x41), (108, 0x5B), (139, 0x46), (174, 0x42), (392, 0x50), (388, 0x11),
	(370, 0x00), (115, 0x0A), (114, 0x40), (402, 0x1C), (403, 0x18), (398, 0x14), (399, 0x10), (400, 0x52), (401, 0x56),
	(393, 0x4B), (150, 0x47), (395, 0x15), (359, 0x45), (165, 0x4D), (168, 0x67), (208, 0x68), (163, 0x69), (119, 0x0B),
	(128, 0x5D), (207, 0x59), (167, 0x51), (377, 0x04), (138, 0x4A), (364, 0x13), (385, 0x54))
NEC_VIPER = 0x02CD00


def eticheta_buton(familie, buton):
	if buton.startswith("dpad_"):
		return _("Crucea %s") % _(_DIR_ETICHETE[buton[5:]])
	if buton.startswith("st_"):
		return _("Stick stânga %s") % _(_DIR_ETICHETE[buton[3:]])
	if buton.startswith("dr_"):
		return _("Stick dreapta %s") % _(_DIR_ETICHETE[buton[3:]])
	if buton.startswith("b") and buton[1:].isdigit():
		return _("Butonul %s") % buton[1:]
	eticheta = ETICHETE.get(familie, {}).get(buton) or ETICHETE["generic"].get(buton)
	if eticheta:
		return _(eticheta)
	if buton.startswith("ir_"):
		if familie == "ir_usb" and buton in FABRICA.get("ir_usb", {}) and buton.startswith("ir_%04x" % (NEC_VIPER >> 8)):
			return _("telecomanda receptorului (Viper)")
		return _("Codul IR 0x%s") % buton[3:]
	if buton.startswith("key_"):
		return _("Tasta %s din nucleu") % buton[4:]
	return buton


# receivers with the remote of an Android box: the key that sends EXIT has a back arrow on it, and the remote has no coloured keys
TELECOMANDA_CU_INAPOI = ("hk1box", "hk1rboxr1")


def semn_iesire():
	"""The sign of that key for a small button drawn on the screen, next to the word for what it does: EXIT, or the back arrow."""
	return "EXIT" if taste_iesire()[0] == "EXIT" else "<"


def taste_iesire():
	"""The names of the keys that do EXIT, as written on what the user holds, for the texts that say how to close a screen: the key of
	the remote (EXIT, or Back on the remote of an Android box), then the button of each connected gamepad (Circle, B)."""
	nume = "EXIT"
	try:
		from boxbranding import getMachineBuild
		if getMachineBuild() in TELECOMANDA_CU_INAPOI:
			nume = _("Înapoi")
		else:
			from Components.HdsSagetiButoane import faraCulori
			if faraCulori():
				nume = _("Înapoi")
	except Exception:
		pass          # no such module, a PC: a receiver remote
	rez = [nume]
	m = _STARE.get("m")
	familii = [c["familie"] for c in m.lista()] if m is not None else []
	for familie in familii:
		if familie == "ir_usb":
			continue             # a remote through an infrared receiver, not a gamepad
		harta = m.profiluri.harta(familie)
		buton = next((b for b in butoane_familie(familie, harta) if harta.get(b) == "iesire"), None)
		eticheta = eticheta_buton(familie, buton) if buton else ""
		if eticheta and eticheta not in rez:
			rez.append(eticheta)
	return rez


def butoane_familie(familie, harta=None):
	"""Buttons shown for a family, in screen order."""
	if familie == "ir_usb":
		return tuple(sorted(harta or FABRICA["ir_usb"]))
	if familie == "playstation":
		return tuple(b for b in BUTOANE_BAZA if b not in ("inapoi", "meniu"))
	baza = tuple(b for b in BUTOANE_BAZA if b not in ("touchpad", "mute"))
	return baza + BUTOANE_GENERICE if familie == "generic" else baza


# ---------------------------------------------------------------- factory profiles (Eduard 15.12 18:19)
# RBX2212A (Eduard 23.12.2026, with a controller in hand): Select = sound and subtitles, not teletext; Start = play / pause; the Home button
# (PS, Xbox) = the main menu, as the house key of a remote, not the channel list; the left stick
# pressed = the list of all the commands (Components/HdsComenziEcran.py). Teletext stays in the list of all the commands.
_COMUN = {"sud": "ok", "est": "iesire", "vest": "info", "nord": "epg", "l1": "canal_minus", "r1": "canal_plus",
	"l2": "volum_minus", "r2": "volum_plus", "start": "redare_pauza", "select": "audio", "mod": "acasa", "l3": "comenzi", "r3": "subtitrari",
	"inapoi": "iesire", "meniu": "meniu"}
for _d in DIRECTII:
	_COMUN["dpad_" + _d] = _d
	_COMUN["st_" + _d] = _d
# the four colored keys on the right stick, clockwise from left: red, green, yellow, blue
_COMUN.update({"dr_stanga": "rosu", "dr_sus": "verde", "dr_dreapta": "galben", "dr_jos": "albastru"})
FABRICA = {
	"playstation": dict(_COMUN, touchpad="meniu", mute="mut"),
	"xbox": dict(_COMUN),
	"generic": dict(_COMUN, b1="ok", b2="iesire", b3="info", b4="epg", b5="canal_minus", b6="canal_plus", b7="volum_minus",
		b8="volum_plus", b9="audio", b10="redare_pauza", b11="audio", b12="subtitrari"),
}
_DUPA_COD = dict((a[2], a[0]) for a in ACTIUNI)
FABRICA["ir_usb"] = dict(("ir_%06x" % (NEC_VIPER | c), _DUPA_COD.get(k, "cod:%d" % k)) for k, c in _VIPER_NEC)

# ---------------------------------------------------------------- mappings: evdev code -> button,
# hid-playstation axes (PS5, PS4 from 5.12) and hid-sony from 4.10 (PS4): Linux codes by location
SONY_NOU = {0x130: "sud", 0x131: "est", 0x133: "nord", 0x134: "vest", 0x136: "l1", 0x137: "r1", 0x138: "l2", 0x139: "r2",
	0x13a: "select", 0x13b: "start", 0x13c: "mod", 0x13d: "l3", 0x13e: "r3"}
# hid-generic (PS5 on our 3.x/4.x kernels) and hid-sony older than 4.10 (PS4, like on .122): buttons 1..15 from
# descriptor, in Sony order: Square, Cross, Circle, Triangle, L1, R1, L2, R2, Share/Create, Options, L3, R3, PS, Touchpad, Mute
SONY_VECHI = {0x130: "vest", 0x131: "sud", 0x132: "est", 0x133: "nord", 0x134: "l1", 0x135: "r1", 0x136: "l2", 0x137: "r2",
	0x138: "select", 0x139: "start", 0x13a: "l3", 0x13b: "r3", 0x13c: "mod", 0x13d: "touchpad", 0x13e: "mute"}
# xpad (Xbox 360/One wired) and Xbox One/Series on Bluetooth via hid-generic: BTN_X (0x133) is the left X button
XBOX = {0x130: "sud", 0x131: "est", 0x133: "vest", 0x134: "nord", 0x136: "l1", 0x137: "r1", 0x13a: "select", 0x13b: "start",
	0x13c: "mod", 0x13d: "l3", 0x13e: "r3", 0x2c0: "dpad_stanga", 0x2c1: "dpad_dreapta", 0x2c2: "dpad_sus", 0x2c3: "dpad_jos"}
# generic: Linux gamepad codes by their direction; joystick (BTN_TRIGGER...) and the rest as numbered buttons
GENERIC = {0x130: "sud", 0x131: "est", 0x133: "nord", 0x134: "vest", 0x136: "l1", 0x137: "r1", 0x138: "l2", 0x139: "r2",
	0x13a: "select", 0x13b: "start", 0x13c: "mod", 0x13d: "l3", 0x13e: "r3",
	0x220: "dpad_sus", 0x221: "dpad_jos", 0x222: "dpad_stanga", 0x223: "dpad_dreapta"}
for _i in range(16):
	GENERIC[BTN_JOYSTICK + _i] = "b%d" % (_i + 1)
for _a in (XBOX, GENERIC):
	_a.update({0x9e: "inapoi", 0x8b: "meniu"})          # KEY_BACK, KEY_MENU

# axes: (left stick), (right stick), (left trigger, right or None when triggers are buttons)
AXE = {
	"sony_nou": ((ABS_X, ABS_Y), (ABS_RX, ABS_RY), None),
	"sony_vechi": ((ABS_X, ABS_Y), (ABS_Z, ABS_RZ), None),
	"xbox_usb": ((ABS_X, ABS_Y), (ABS_RX, ABS_RY), (ABS_Z, ABS_RZ)),
	"xbox_bt": ((ABS_X, ABS_Y), (ABS_Z, ABS_RZ), (ABS_BRAKE, ABS_GAS)),
	"generic": ((ABS_X, ABS_Y), (ABS_Z, ABS_RZ), None),
	"generic_rx": ((ABS_X, ABS_Y), (ABS_RX, ABS_RY), None),
}
ASEZARI = {"sony_nou": SONY_NOU, "sony_vechi": SONY_VECHI, "xbox_usb": XBOX, "xbox_bt": XBOX, "generic": GENERIC,
	"generic_rx": GENERIC}

CALE_DATE = "/usr/share/enigma2/hds-intrari-profiluri.json"
FORMAT_DATE = 1


def date_comune():
	"""Tables shared with PC apps (HD Satelit OS / Linux / Windows, PCP1312A): data/hds-intrari-profiluri.json. Made
	from the code above (python3 HdsControlere.py --date > data/hds-intrari-profiluri.json); the image reads it at
	boot (incarca_date), so a change only in the file reaches both receiver and PC."""
	return {
		"format": FORMAT_DATE,
		"despre": "Profilurile de taste ale controlerelor (PlayStation, Xbox, generice) si ale receptoarelor IR pe USB. "
			"actiuni: tastele telecomenzii receptorului (cod = codul Linux din input-event-codes.h). familii: butoanele "
			"(nume dupa loc: sud = X/Cruce sau A, est = Cerc sau B, vest = Patrat sau X, nord = Triunghi sau Y; dpad_*, "
			"st_* = stick stanga, dr_* = stick dreapta; b1..b16 = butoanele numerotate ale joystickurilor; ir_<cod hex> = "
			"codul IR decodat (MSC_SCAN), key_<cod> = tasta data de nucleu) si profilul din fabrica (buton -> actiune; "
			"actiunea poate fi si cod:N = orice tasta Linux). asezari: codul evdev -> buton, dupa driverul care s-a legat, "
			"si axele (stick stanga, stick dreapta, tragacii). Alegerea: familia dupa ID (vendor), asezarea dupa "
			"capabilitati (vezi alege_asezarea in Components/HdsControlere.py).",
		"actiuni": [{"id": a, "eticheta": e, "cod": c} for a, e, c in ACTIUNI],
		"familii": dict((f, {"nume": n, "butoane": dict((b, eticheta_buton(f, b)) for b in butoane_familie(f)),
			"fabrica": FABRICA[f]}) for f, n in FAMILII),
		"detectie": {"playstation": {"vendor": ["054c"]}, "xbox": {"vendor": ["045e"], "driver": ["xpad"]},
			"ir_usb": {"rc_core": True, "usb": sorted(IR_USB_ID), "protocoale": list(IR_PROTOCOALE)}},
		"asezari": dict((n, {"butoane": dict(("0x%03x" % c, b) for c, b in sorted(ASEZARI[n].items())),
			"stick_stanga": list(AXE[n][0]), "stick_dreapta": list(AXE[n][1]),
			"tragaci": list(AXE[n][2]) if AXE[n][2] else None}) for n in sorted(ASEZARI)),
		"praguri": {"apasare": 0.55, "eliberare": 0.35, "repetare_prima_ms": 400, "repetare_ms": 110,
			"ir_eliberare_ms": 200, "invatare_s": 15},
	}


def incarca_date(cale=CALE_DATE):
	"""Factory profiles, labels and layouts from the shared file, if valid; otherwise those in the code remain."""
	try:
		with open(cale, encoding="utf-8") as f:
			d = json.load(f)
		if d.get("format") != FORMAT_DATE:
			return False
		actiuni = tuple((str(a["id"]), str(a["eticheta"]), int(a["cod"])) for a in d["actiuni"])
		asezari = dict((n, dict((int(c, 16), str(b)) for c, b in v["butoane"].items())) for n, v in d["asezari"].items())
		axe = dict((n, (tuple(v["stick_stanga"]), tuple(v["stick_dreapta"]), tuple(v["tragaci"]) if v.get("tragaci") else None))
			for n, v in d["asezari"].items())
		fabrica = dict((f, dict(v["fabrica"])) for f, v in d["familii"].items())
	except (OSError, ValueError, KeyError, TypeError, AttributeError):
		return False
	global ACTIUNI
	ACTIUNI = actiuni
	COD_ACTIUNE.clear()
	COD_ACTIUNE.update((a[0], a[2]) for a in actiuni)
	ETICHETA_ACTIUNE.clear()
	ETICHETA_ACTIUNE.update((a[0], a[1]) for a in actiuni)
	for f, harta in fabrica.items():
		FABRICA[f] = dict((b, a) for b, a in harta.items() if actiune_valida(a))
	# labels made from translated pieces (cross, sticks, numbered buttons, IR codes) remain made in code
	dinamice = ("dpad_", "st_", "dr_", "ir_", "key_")
	for f, v in d["familii"].items():
		ETICHETE.setdefault(f, {}).update((b, e) for b, e in v.get("butoane", {}).items()
			if e and not b.startswith(dinamice) and not (b[:1] == "b" and b[1:].isdigit()))
	ASEZARI.update(asezari)
	AXE.update(axe)
	return True


PRAG_APASARE, PRAG_ELIBERARE = 0.55, 0.35      # from half stick travel / from trigger travel
REPETARE_PRIMA_MS, REPETARE_MS = 400, 110        # like a remote control: long press = 4-th repeat (main/enigma.cpp)
TERMEN_INVATARE = 15.0


def e_controler(chei, axe):
	"""A controller knows gamepad or joystick buttons and has axes (cross or sticks)."""
	are_butoane = any(BTN_JOYSTICK <= c <= BTN_THUMBR for c in chei) or any(BTN_TRIGGER_HAPPY1 <= c < BTN_TRIGGER_HAPPY1 + 4 for c in chei)
	are_axe = any(a in axe for a in (ABS_X, ABS_Y, ABS_HAT0X, ABS_HAT0Y))
	return are_butoane and are_axe


def alege_familia(vendor, driver=""):
	if vendor == 0x054c:
		return "playstation"
	if vendor == 0x045e or driver == "xpad":
		return "xbox"
	return "generic"


def alege_asezarea(familie, chei, axe, bus, driver=""):
	if familie == "playstation":
		return "sony_vechi" if (BTN_C in chei or BTN_Z in chei) else "sony_nou"
	if familie == "xbox":
		return "xbox_usb" if (driver == "xpad" or bus != BUS_BLUETOOTH or ABS_BRAKE not in axe) else "xbox_bt"
	return "generic_rx" if (ABS_RX in axe and ABS_RY in axe and ABS_Z not in axe) else "generic"


# ---------------------------------------------------------------- profiles (factory + user changes)
class Profiluri(object):
	def __init__(self, cale=CALE_PROFILURI):
		self.cale = cale
		self.schimbari = {}
		self.citeste()

	def citeste(self):
		self.schimbari = {}
		try:
			with open(self.cale, encoding="utf-8") as f:
				date = json.load(f)
			for fam, harta in (date.get("familii") or {}).items():
				if fam in FABRICA and isinstance(harta, dict):
					self.schimbari[fam] = dict((str(b), str(a)) for b, a in harta.items() if actiune_valida(str(a)))
		except (OSError, ValueError, AttributeError):
			pass

	def salveaza(self):
		date = {"versiune": VERSIUNE_FISIER, "familii": self.schimbari}
		try:
			nou = self.cale + ".nou"
			with open(nou, "w", encoding="utf-8") as f:
				json.dump(date, f, ensure_ascii=False, indent=1, sort_keys=True)
			os.replace(nou, self.cale)
			return True
		except OSError:
			return False

	def harta(self, familie):
		h = dict(FABRICA.get(familie, FABRICA["generic"]))
		h.update(self.schimbari.get(familie, {}))
		return h

	def seteaza(self, familie, buton, actiune):
		if familie not in FABRICA or not actiune_valida(actiune):
			return False
		s = self.schimbari.setdefault(familie, {})
		if FABRICA[familie].get(buton, NIMIC) == actiune:
			s.pop(buton, None)
		else:
			s[buton] = actiune
		if not s:
			self.schimbari.pop(familie, None)
		return self.salveaza()

	def fabrica(self, familie):
		self.schimbari.pop(familie, None)
		return self.salveaza()

	def schimbat(self, familie):
		return bool(self.schimbari.get(familie))


# ---------------------------------------------------------------- a controller: evdev events -> buttons pressed/released
class Controler(object):
	def __init__(self, nume, vendor, product, bus, chei, axe, driver="", cale=""):
		self.nume, self.vendor, self.product, self.bus, self.cale, self.driver = nume, vendor, product, bus, cale, driver
		self.familie = alege_familia(vendor, driver)
		self.asezare = alege_asezarea(self.familie, chei, axe, bus, driver)
		self.coduri = ASEZARI[self.asezare]
		self.chei = frozenset(chei)
		stick, dreapta, tragaci = AXE[self.asezare]
		self.axe = dict(axe)            # cod -> (min, max)
		self.valori = {}
		self.stick = [p for p in (("st_", stick), ("dr_", dreapta)) if p[1][0] in self.axe and p[1][1] in self.axe]
		self.tragaci = [p for p in (("l2", tragaci[0] if tragaci else None), ("r2", tragaci[1] if tragaci else None)) if p[1] in self.axe]
		self.directie = {}               # prefix -> stick direction held now
		self.apasate = set()
		self.schimbate = set()
		self.vazute = set()              # codes already written in the log

	def _primaOara(self, cod, buton):
		"""Once for every code: a clone may send another code than its label says, or none; the log tells which."""
		if cod not in self.vazute and len(self.vazute) < 64:
			self.vazute.add(cod)
			print("[HdsControlere] %s: codul 0x%03x = %s" % (self.nume, cod, buton or "fara loc in profil"))

	def areButon(self, buton):
		"""False when the device does not have the button (it does not declare any of its codes and none has come)."""
		if buton.startswith(("dpad_", "st_", "dr_")):
			return True              # axes
		coduri = [c for c, b in self.coduri.items() if b == buton]
		return not coduri or any(c in self.chei or c in self.vazute for c in coduri)

	def legatura(self):
		return "bluetooth" if self.bus == BUS_BLUETOOTH else "usb"

	def _norm(self, cod, valoare):
		mn, mx = self.axe.get(cod, (0, 255))
		if mx <= mn:
			return 0.0
		return (2.0 * (valoare - mn) / (mx - mn)) - 1.0       # -1 .. 1

	def evenimente(self, lista):
		"""list of (type, code, value[, time]); returns [(button, pressed)] in the order they changed."""
		iesire = []
		for e in lista:
			tip, cod, valoare = e[0], e[1], e[2]
			if tip == EV_KEY:
				buton = self.coduri.get(cod)
				if buton is None and BTN_TRIGGER_HAPPY1 <= cod < BTN_TRIGGER_HAPPY1 + 16 and self.asezare.startswith("generic"):
					buton = "b%d" % (cod - BTN_TRIGGER_HAPPY1 + 17)
				if valoare == 1:
					self._primaOara(cod, buton)
				if buton is not None and valoare in (0, 1):
					self._pune(buton, valoare == 1, iesire)
			elif tip == EV_ABS:
				self.valori[cod] = valoare
				if cod == ABS_HAT0X:
					self._pune("dpad_stanga", valoare < 0, iesire)
					self._pune("dpad_dreapta", valoare > 0, iesire)
				elif cod == ABS_HAT0Y:
					self._pune("dpad_sus", valoare < 0, iesire)
					self._pune("dpad_jos", valoare > 0, iesire)
				else:
					self.schimbate.add(cod)
			elif tip == EV_SYN and self.schimbate:
				self._axe(iesire)
				self.schimbate.clear()
		return iesire

	def _pune(self, buton, apasat, iesire):
		if apasat and buton not in self.apasate:
			self.apasate.add(buton)
			iesire.append((buton, True))
		elif not apasat and buton in self.apasate:
			self.apasate.discard(buton)
			iesire.append((buton, False))

	def _axe(self, iesire):
		for prefix, (ax, ay) in self.stick:
			if ax not in self.schimbate and ay not in self.schimbate:
				continue
			x = self._norm(ax, self.valori.get(ax, sum(self.axe[ax]) // 2))
			y = self._norm(ay, self.valori.get(ay, sum(self.axe[ay]) // 2))
			vechi = self.directie.get(prefix)
			marime = max(abs(x), abs(y))
			if abs(x) >= abs(y):
				nou = "dreapta" if x > 0 else "stanga"
			else:
				nou = "jos" if y > 0 else "sus"
			if marime >= PRAG_APASARE:
				pass
			elif vechi is not None and marime >= PRAG_ELIBERARE:
				nou = vechi
			else:
				nou = None
			if ("l3" if prefix == "st_" else "r3") in self.apasate:
				nou = None         # whoever presses the stick also moves it a little: no arrow or color out of that
			if nou != vechi:
				if vechi is not None:
					self._pune(prefix + vechi, False, iesire)
				if nou is not None:
					self._pune(prefix + nou, True, iesire)
				self.directie[prefix] = nou
		for buton, cod in self.tragaci:
			if cod not in self.schimbate:
				continue
			v = (self._norm(cod, self.valori.get(cod, self.axe[cod][0])) + 1.0) / 2.0
			if v >= PRAG_APASARE:
				self._pune(buton, True, iesire)
			elif v < PRAG_ELIBERARE:
				self._pune(buton, False, iesire)

	def expirate(self, acum):
		return []

	def elibereaza_tot(self):
		iesire = [(b, False) for b in sorted(self.apasate)]
		self.apasate.clear()
		self.directie.clear()
		return iesire


EV_MSC, MSC_SCAN = 4, 4
IR_ELIBERARE_S = 0.2            # without other code in that (NEC repeats at 108 ms, RC-6 at ~114 ms), IR key is released


class ControlerIr(Controler):
	"""USB IR receiver: MSC_SCAN -> "ir_<code >" button (held as long as repeats come), EV_KEY -> "key_<code >" when IR
	code is not in profile (kernel MCE map passes through)."""

	def __init__(self, nume, vendor, product, bus, cale="", ceas=time.time):
		# clock: CLOCK_REALTIME, as the time set by the kernel in each input_event (default evdev clock)
		self.nume, self.vendor, self.product, self.bus, self.cale, self.driver = nume, vendor, product, bus, cale, "rc"
		self.familie, self.asezare = "ir_usb", "ir"
		self.axe, self.directie = {}, {}
		self.ceas = ceas
		self.apasate = set()
		self.ir = None                  # IR button held now
		self.pana = 0.0
		self.suprimate = set()          # kernel keys hidden by an IR code from the profile
		self.mapat = lambda buton: False
		self.cadru_scan = None
		self.cadru_taste = []
		self.cadru_ora = None

	def evenimente(self, lista):
		iesire = []
		for e in lista:
			tip, cod, valoare = e[0], e[1], e[2]
			if len(e) > 3:
				self.cadru_ora = e[3]
			if tip == EV_MSC and cod == MSC_SCAN:
				self.cadru_scan = valoare & 0xffffffff
			elif tip == EV_KEY:
				self.cadru_taste.append((cod, valoare))
			elif tip == EV_SYN:
				self._cadru(iesire)
		return iesire

	def _cadru(self, iesire):
		# kernel time: repeats remaining in queue while loop was busy do not look like new presses
		acum = self.cadru_ora if self.cadru_ora is not None else self.ceas()
		ascunde = False
		if self.cadru_scan is not None:
			buton = "ir_%06x" % self.cadru_scan
			if buton != self.ir or acum > self.pana:
				if self.ir is not None:
					self._pune(self.ir, False, iesire)
				self.ir = buton
				self._pune(buton, True, iesire)
			self.pana = acum + IR_ELIBERARE_S
			ascunde = self.mapat(buton)
		for cod, valoare in self.cadru_taste:
			if valoare == 1 and ascunde:
				self.suprimate.add(cod)
			elif valoare == 0 and cod in self.suprimate:
				self.suprimate.discard(cod)
			elif valoare in (0, 1) and cod not in self.suprimate:
				self._pune("key_%d" % cod, valoare == 1, iesire)
		self.cadru_scan, self.cadru_taste, self.cadru_ora = None, [], None

	def expirate(self, acum):
		acum = self.ceas()
		if self.ir is not None and acum > self.pana:
			iesire = []
			self._pune(self.ir, False, iesire)
			self.ir = None
			return iesire
		return []

	def elibereaza_tot(self):
		self.ir = None
		return Controler.elibereaza_tot(self)


def e_receptor_ir(msc, usb_id, rc_core, bus=BUS_USB):
	"""USB IR receiver: has MSC_SCAN, is on USB (receiver's IR sensor, like meson-ir or gpio-ir on rc-core, DO NOT
	touch) and is an rc-core device or a known USB IR receiver."""
	return MSC_SCAN in msc and bus == BUS_USB and (rc_core or usb_id in IR_USB_ID)


# ---------------------------------------------------------------- manager: buttons -> keys, repeats, learning
class Manager(object):
	def __init__(self, injecteaza, profiluri=None, ceas=time.monotonic):
		self.injecteaza = injecteaza    # (code, type) type: 0 press, 1 release, 2 repeat
		self.profiluri = profiluri if profiluri is not None else Profiluri()
		self.ceas = ceas
		self.lock = threading.RLock()
		self.controlere = {}            # path -> (fd, notifier)
		self.tinute = {}                # (key, button) -> [code, next repeat, code when held (None: an ordinary key, 0: already sent)]
		self.invatare = None            # {"family", "action", "until"}
		self.rezultat = None            # {"family", "action", "button"} after learning
		self.ultimele = []              # last keys sent (for test and web page)

	def adauga(self, cheie, controler):
		with self.lock:
			fam = controler.familie
			controler.mapat = lambda buton, fam=fam: self.profiluri.harta(fam).get(buton, NIMIC) != NIMIC
			self.controlere[cheie] = controler

	def scoate(self, cheie):
		with self.lock:
			c = self.controlere.pop(cheie, None)
			if c is not None:
				self._butoane(cheie, c, c.elibereaza_tot())

	def evenimente(self, cheie, lista):
		with self.lock:
			c = self.controlere.get(cheie)
			if c is None:
				return
			self._butoane(cheie, c, c.evenimente(lista))

	def _butoane(self, cheie, c, schimbari):
		acum = self.ceas()
		harta = self.profiluri.harta(c.familie)
		invatat = False
		for buton, apasat in schimbari:
			if self.invatare is not None:
				if acum > self.invatare["pana"]:
					self.invatare = None
				elif apasat:
					inv = self.invatare
					self.invatare = None
					self.profiluri.seteaza(c.familie, buton, inv["actiune"])
					self.rezultat = {"familie": c.familie, "actiune": inv["actiune"], "buton": buton}
					invatat = True
					continue
				else:
					continue
			if invatat and apasat:
				continue                # rest of presses from the same packet (kernel key of the learned IR code)
			k = (cheie, buton)
			if apasat:
				actiune = harta.get(buton, NIMIC) if buton in harta or not buton.startswith("key_") else "cod:" + buton[4:]
				cod = cod_actiune(actiune)
				if cod is None or k in self.tinute:
					continue
				tinut = cod_actiune(ACTIUNE_TINUTA.get(actiune))
				self.tinute[k] = [cod, acum + (REPETARE_PRIMA_MS / 1000.0 if tinut is None else TINERE_S), tinut]
				if tinut is None:
					self._trimite(cod, 0)
			else:
				self._lasa(self.tinute.pop(k, None))

	def _lasa(self, t, renunta=False):
		"""A held button let go: the end of its key, or the whole short press when it was waiting to see if it is held."""
		if t is None or (t[2] is not None and (t[2] == 0 or renunta)):
			return
		if t[2]:
			self._trimite(t[0], 0)
		self._trimite(t[0], 1)

	def _trimite(self, cod, fel):
		self.ultimele = (self.ultimele + [(cod, fel)])[-40:]
		try:
			self.injecteaza(cod, fel)
		except Exception as e:
			print("[HdsControlere] tasta %d nu a plecat: %r" % (cod, e))

	def repeta(self):
		"""Called often while something is held; returns True if something is still held."""
		with self.lock:
			acum = self.ceas()
			for cheie, c in list(self.controlere.items()):
				expirate = c.expirate(acum)
				if expirate:
					self._butoane(cheie, c, expirate)
			for t in self.tinute.values():
				if acum >= t[1] and t[2] is None:
					t[1] = acum + REPETARE_MS / 1000.0
					self._trimite(t[0], 2)
				elif acum >= t[1] and t[2]:
					self._trimite(t[2], 0)
					self._trimite(t[2], 1)
					t[2] = 0
			if self.invatare is not None and acum > self.invatare["pana"]:
				self.invatare = None
			return bool(self.tinute) or any(getattr(c, "ir", None) for c in self.controlere.values())

	def invata(self, familie, actiune, termen=TERMEN_INVATARE):
		if not actiune_valida(actiune):
			return False
		with self.lock:
			for k in list(self.tinute):
				self._lasa(self.tinute.pop(k), renunta=True)
			self.rezultat = None
			self.invatare = {"familie": familie, "actiune": actiune, "pana": self.ceas() + termen}
		return True

	def renunta(self):
		with self.lock:
			self.invatare = None

	def stare_invatare(self):
		with self.lock:
			if self.invatare is not None and self.ceas() > self.invatare["pana"]:
				self.invatare = None
			if self.invatare is not None:
				return {"invata": True, "actiune": self.invatare["actiune"],
					"secunde": max(0, int(self.invatare["pana"] - self.ceas() + 0.99))}
			return {"invata": False, "rezultat": dict(self.rezultat) if self.rezultat else None}

	def lista(self):
		with self.lock:
			return [{"nume": c.nume, "familie": c.familie, "legatura": c.legatura(), "asezare": c.asezare,
				"id": "%04x:%04x" % (c.vendor, c.product)} for c in self.controlere.values()]

	def tabel(self, familie):
		"""Rows of a family's profile: [(button, button label, action, action label)]."""
		harta = self.profiluri.harta(familie)
		randuri = []
		for b in butoane_familie(familie, harta):
			a = harta.get(b, NIMIC)
			randuri.append((b, eticheta_buton(familie, b), a, eticheta_actiune(a)))
		return randuri

	def tabel_actiuni(self, familie):
		"""Rows on remote control keys (like for games): [(action, label, [labels of buttons that trigger it])]."""
		harta = self.profiluri.harta(familie)
		toate = butoane_familie(familie, harta)
		randuri = []
		for a, eticheta, _cod in ACTIUNI:
			butoane = [eticheta_buton(familie, b) for b in toate if harta.get(b) == a]
			randuri.append((a, _(eticheta), butoane))
		# keys from remote control tables not in the list (code:N), at the end
		for a in sorted(set(v for v in harta.values() if v.startswith("cod:")), key=lambda v: int(v[4:])):
			randuri.append((a, eticheta_actiune(a), [eticheta_buton(familie, b) for b in toate if harta.get(b) == a]))
		return randuri

	def familie_implicita(self):
		with self.lock:
			for c in self.controlere.values():
				return c.familie
		return "playstation"


# ---------------------------------------------------------------- link with kernel (ioctl) and enigma2
def _ioc(directie, nr, marime, tip="E"):
	if hasattr(os, "uname") and os.uname().machine.startswith("mips"):
		d = {"n": 1, "r": 2, "w": 4}[directie]
		return (d << 29) | (marime << 16) | (ord(tip) << 8) | nr
	d = {"n": 0, "w": 1, "r": 2}[directie]
	return (d << 30) | (marime << 16) | (ord(tip) << 8) | nr


EVIOCGID = _ioc("r", 0x02, 8)
EVIOCGRAB = _ioc("w", 0x90, 4)
MARIME_EVENIMENT = struct.calcsize("ll") + 8
FORMAT_EVENIMENT = "llHHi"


def EVIOCGNAME(lungime):
	return _ioc("r", 0x06, lungime)


def EVIOCGBIT(ev, lungime):
	return _ioc("r", 0x20 + ev, lungime)


def EVIOCGABS(ax):
	return _ioc("r", 0x40 + ax, 24)


def _biti(fd, ev, numar):
	import fcntl
	buf = bytearray((numar + 7) // 8)
	try:
		fcntl.ioctl(fd, EVIOCGBIT(ev, len(buf)), buf, True)
	except OSError:
		return set()
	return set(i for i in range(numar) if buf[i // 8] >> (i % 8) & 1)


def dosar_rc(cale):
	"""rc-core folder (/sys/class/rc/rcN) of the node, if it is a kernel IR receiver, otherwise None."""
	baza = "/sys/class/input/%s/device/device" % os.path.basename(cale)
	if os.path.exists(os.path.join(baza, "protocols")):
		return os.path.realpath(baza)
	return None


def porneste_protocoalele(dosar):
	"""NEC, RC-5 and RC-6 enabled on the IR receiver (receiver remotes are NEC, MCE is RC-6)."""
	for p in IR_PROTOCOALE:
		try:
			with open(os.path.join(dosar, "protocols"), "w") as f:
				f.write("+" + p)
		except OSError:
			pass


def citeste_dispozitiv(cale):
	"""(name, vendor, product, bus, keys, axes {code: (min, max)}, driver, type) or None; type: "controller" or "ir"."""
	import fcntl
	try:
		fd = os.open(cale, os.O_RDONLY | os.O_NONBLOCK)
	except OSError:
		return None
	try:
		chei = _biti(fd, EV_KEY, 0x300)
		axe_biti = _biti(fd, EV_ABS, 0x40)
		msc = _biti(fd, EV_MSC, 8)
		ident = bytearray(8)
		fcntl.ioctl(fd, EVIOCGID, ident, True)
		bus, vendor, product, _versiune = struct.unpack("HHHH", bytes(ident))
		nume = bytearray(128)
		fcntl.ioctl(fd, EVIOCGNAME(len(nume)), nume, True)
		nume = bytes(nume).split(b"\0", 1)[0].decode("utf-8", "replace")
		# receiver's own devices (its remote, panel; eRCMapper::isOwnDevice) remain with rcinput.cpp
		if nume.startswith("dreambox "):
			return None
		if e_controler(chei, axe_biti):
			fel = "controler"
		elif e_receptor_ir(msc, "%04x:%04x" % (vendor, product), dosar_rc(cale) is not None, bus):
			fel = "ir"
		else:
			return None
		axe = {}
		for ax in axe_biti:
			info = bytearray(24)
			try:
				fcntl.ioctl(fd, EVIOCGABS(ax), info, True)
				_v, mn, mx = struct.unpack("iii", bytes(info[:12]))
				axe[ax] = (mn, mx)
			except OSError:
				pass
	except (OSError, struct.error):
		return None
	finally:
		os.close(fd)
	driver = ""
	try:
		legatura = "/sys/class/input/%s/device/device/driver" % os.path.basename(cale)
		if os.path.exists(legatura):
			driver = os.path.basename(os.path.realpath(legatura))
	except OSError:
		pass
	return nume, vendor, product, bus, chei, axe, driver, fel


def elibereaza_priza_cpp(cale):
	"""rcinput.cpp descriptors (same process) on the controller node: EVIOCGRAB 0, so the socket is ours."""
	import fcntl
	for fd in os.listdir("/proc/self/fd"):
		try:
			if os.readlink("/proc/self/fd/" + fd) == cale:
				# EVIOCGRAB argument is the value itself (0/1), not a pointer: a buffer would have meant "take"
				fcntl.ioctl(int(fd), EVIOCGRAB, 0)
		except (OSError, ValueError):
			pass


class Cititor(object):
	"""In enigma2: searches for controllers (at boot and every 2 s, only when /dev/input changes), reads them and provides keys."""

	def __init__(self, manager):
		from enigma import eTimer
		self.manager = manager
		self.deschise = {}              # path -> (fd, notifier)
		self.vazute = None
		self.cautare = eTimer()
		self.cautare.callback.append(self.cauta)
		self.repetare = eTimer()
		self.repetare.callback.append(self._repeta)
		self.cauta()
		self.cautare.start(2000)

	def cauta(self):
		try:
			noduri = sorted(n for n in os.listdir("/dev/input") if n.startswith("event"))
		except OSError:
			return
		if noduri == self.vazute:
			return
		self.vazute = noduri
		for cale in list(self.deschise):
			if os.path.basename(cale) not in noduri:
				self.inchide(cale)
		for n in noduri:
			cale = "/dev/input/" + n
			if cale not in self.deschise:
				try:
					self.deschide(cale)
				except Exception as e:   # a strange device does not stop the search for others
					print("[HdsControlere] %s: %r" % (cale, e))

	def deschide(self, cale):
		import fcntl
		from enigma import eSocketNotifier
		info = citeste_dispozitiv(cale)
		if info is None:
			return
		nume, vendor, product, bus, chei, axe, driver, fel = info
		if fel == "ir":
			dosar = dosar_rc(cale)
			if dosar:
				porneste_protocoalele(dosar)
		try:
			fd = os.open(cale, os.O_RDONLY | os.O_NONBLOCK)
		except OSError:
			return
		elibereaza_priza_cpp(cale)
		try:
			fcntl.ioctl(fd, EVIOCGRAB, 1)
		except OSError as e:
			print("[HdsControlere] %s: EVIOCGRAB %r" % (cale, e))
		if fel == "ir":
			c = ControlerIr(nume, vendor, product, bus, cale)
		else:
			c = Controler(nume, vendor, product, bus, chei, axe, driver, cale)
		self.manager.adauga(cale, c)
		n = eSocketNotifier(fd, 1)
		n.callback.append(lambda _ev, cale=cale: self.citeste(cale))
		self.deschise[cale] = (fd, n)
		print("[HdsControlere] controler %s (%04x:%04x, %s, %s, %s)" % (nume, vendor, product, c.familie, c.asezare, c.legatura()))

	def inchide(self, cale):
		fd, n = self.deschise.pop(cale, (None, None))
		self.manager.scoate(cale)
		if fd is not None:
			try:
				os.close(fd)
			except OSError:
				pass

	def citeste(self, cale):
		fd = self.deschise.get(cale, (None, None))[0]
		if fd is None:
			return
		try:
			date = os.read(fd, MARIME_EVENIMENT * 64)
		except BlockingIOError:
			return
		except OSError:
			self.inchide(cale)
			return
		if not date:
			self.inchide(cale)
			return
		lista = []
		for i in range(0, len(date) - MARIME_EVENIMENT + 1, MARIME_EVENIMENT):
			s, u, tip, cod, valoare = struct.unpack_from(FORMAT_EVENIMENT, date, i)
			lista.append((tip, cod, valoare, s + u / 1e6))
		self.manager.evenimente(cale, lista)
		if (self.manager.tinute or getattr(self.manager.controlere.get(cale), "ir", None)) and not self.repetare.isActive():
			self.repetare.start(40)

	def _repeta(self):
		# IR codes that arrived while the main loop was busy (a menu opening) are read BEFORE deciding that
		# the IR key was released; otherwise a held key would release and press again
		for cale, c in list(self.manager.controlere.items()):
			if getattr(c, "ir", None):
				self.citeste(cale)
		if not self.manager.repeta():
			self.repetare.stop()


def _injecteaza(cod, fel):
	try:
		from enigma import eRCMapper
		m = eRCMapper.getInstance()
	except Exception:
		m = None
	if m is not None:
		try:
			from Components.HdsComenziEcran import dinControler
		except ImportError:
			m.inject(cod, fel)
		else:
			dinControler(m.inject, cod, fel)
		return
	from enigma import eActionMap
	eActionMap.getInstance().keyPressed("dreambox advanced remote control (native)", cod, fel)


_STARE = {}


def manager():
	"""Common manager (screen, web page); without enigma2 (PC) it reads nothing."""
	if "m" not in _STARE:
		incarca_date()
		_STARE["m"] = Manager(_injecteaza)
	return _STARE["m"]


def porneste(session=None):
	"""Started once, from Screens/InfoBar.py. Not on HD Satelit OS (there SDL provides controllers)."""
	if "c" in _STARE:
		return _STARE["c"]
	_STARE["c"] = None
	incarca_date()
	if os.path.exists("/etc/hdsatelit-os") or not os.path.isdir("/dev/input"):
		return None
	try:
		_STARE["c"] = Cititor(manager())
	except Exception as e:
		print("[HdsControlere] nu a pornit: %r" % (e,))
	return _STARE["c"]


if __name__ == "__main__":
	import sys
	if "--date" in sys.argv:
		json.dump(date_comune(), sys.stdout, ensure_ascii=False, indent=1, sort_keys=True)
		sys.stdout.write("\n")
