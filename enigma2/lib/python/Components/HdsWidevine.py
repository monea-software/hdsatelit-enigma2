# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsWidevine.py: Widevine module (movie protection for Netflix and other services with an account) on the user's receiver.
# Eduard, 13.11.2026 09:12: the module is brought from Google to the user's receiver ONLY after the user sees the Google license text
# and what it means (the module comes from Google, not from us) and presses "Accept"; without acceptance, nothing.
#
# UNIQUE PATH of the module in the image: /home/root/.local/share/widevine/libwidevinecdm.so (+ manifest.json alongside, with
# version). Media Center (HdsMediaCenter plugin) links it in the cdm folder of its profile; HD Satelit Browser takes it with
# --widevine-cdm-path. The module is ~10 MB (on receiver memory). The ~1,2 GB archive from which it is extracted is deleted
# afterward; it stays in internal memory when it has LIBER_INTERN_KB free (no stick, 1f rule, 13.11.2026), otherwise on stick/disk.
#
# Usage:
#   install(session, ready=None) screen: license, "Do not accept" / "Accept", then background download and a
#                                        message at the end; ready(True|False, text) at the end (or ready(False, ...) on
#   refusal) pornesteDescarcarea(accept, ready) without screen (web page /tv-apps, after the user has checked
#   accept there) status() {"phase": nothing|working|ready|error, "percent": n, "message": text}, for web installed(),
#   version(), textLicenta() Program
# that downloads: Components/HdsWidevineGoogle.py (python3, outside enigma2), started with eConsoleAppContainer.
# The module imports nothing from enigma2 upon loading (PC tests use it directly).

import json
import os

DOSAR = "/home/root/.local/share/widevine"
MODUL = DOSAR + "/libwidevinecdm.so"
MANIFEST = DOSAR + "/manifest.json"
PROGRAM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "HdsWidevineGoogle.py")
PYTHON = "/usr/bin/python3"
HDD = "/media/hdd"
MONTARI = "/proc/mounts"
LUCRU_INTERN = "/home/root/.cache"       # on internal memory: <LUCRU_INTERN>/hds-widevine, deleted after
LIBER_INTERN_KB = 2560 * 1024            # arhiva (~1,24 GB) plus 1 GB ramas liber (HdsWidevineGoogle.LOC_PESTE_FLASH)


def N_(text):
	return text


# Google license text, word for word (Chromium, third_party/widevine/LICENSE): untranslated, it is the legal text.
LICENTA_GOOGLE = (
	'Google LLC and its affiliates ("Google") own all legal right, title and interest in and to the content decryption '
	'module software ("Software") and related documentation, including any intellectual property rights in the '
	'Software. You may not use, modify, sell, or otherwise distribute the Software without a separate license '
	'agreement with Google. The Software is not open source software.\n\n'
	'If you are interested in licensing the Software, please contact www.widevine.com')
TEXT_INAINTE = N_("Pentru Netflix și alte servicii cu cont, receptorul are nevoie de modulul Widevine. Modulul este "
	"al Google, nu al nostru: receptorul tău îl descarcă direct de pe serverele Google (aproximativ 1,2 GB pe un stick "
	"sau în memoria receptorului, șterși după, apoi rămân doar 10 MB). HD Satelit nu îl distribuie și nu îl modifică. "
	"Licența Google:")
TEXT_INTREBARE = N_("Accepți licența Google și descarci modulul?")
TEXT_FARA_STICK = N_("Descărcarea are nevoie de 2,5 GB liberi în memoria receptorului sau de un stick USB cu cel puțin "
	"1,5 GB liberi. Pune un stick și încearcă din nou.")
TEXT_INCEPE = N_("Modulul Widevine se descarcă de la Google. Durează câteva minute; poți folosi receptorul între timp.")
TEXT_GATA = N_("Modulul Widevine e instalat (versiunea %s).")
TEXT_EROARE = N_("Modulul Widevine nu s-a putut instala: %s")
TEXT_OCUPAT = N_("Modulul Widevine se descarcă deja.")
TEXT_TIMP = N_("Descărcarea continuă. Mai sunt aproximativ %d minute.")
TEXT_TITLU = N_("Licența Google pentru modulul Widevine")
TEXT_ACCEPT = N_("Accept")
TEXT_NU_ACCEPT = N_("Nu accept")
MOTIVE = {
	2: N_("Google nu mai oferă imaginea din care se ia modulul."),
	6: N_("loc prea puțin pentru descărcare."),
	7: N_("modulul nu s-a găsit în imaginea Google."),
	8: N_("fișierul primit nu e pentru acest receptor."),
	9: N_("descărcarea s-a întrerupt. Verifică internetul și încearcă din nou."),
}

_stare = {"faza": "nimic", "procent": 0, "mesaj": ""}
_lucru = {"c": None, "rest": b"", "gata": None, "versiune": "", "eroare": None}


def instalat(modul=MODUL):
	return os.path.isfile(modul)


def versiune(manifest=MANIFEST):
	try:
		with open(manifest, "r") as f:
			return str(json.load(f).get("version") or "")
	except (IOError, OSError, ValueError, AttributeError):
		return ""


def textLicenta(traducere=None):
	t = traducere or (lambda s: s)
	return t(TEXT_INAINTE) + "\n\n" + LICENTA_GOOGLE + "\n\n" + t(TEXT_INTREBARE)


def liberKb(dosar):
	try:
		s = os.statvfs(dosar)
		return s.f_bavail * s.f_frsize // 1024
	except (OSError, AttributeError):
		return 0


def mediu(montari=MONTARI, hdd=HDD, intern=LUCRU_INTERN, liber=None):
	"""Archive location: internal memory when it has LIBER_INTERN_KB free, otherwise hdd if mounted, otherwise first USB stick
	(/media/usb...); None if no space."""
	if liber is None:
		liber = liberKb(os.path.dirname(intern))
	if liber >= LIBER_INTERN_KB:
		try:
			if not os.path.isdir(intern):
				os.makedirs(intern)
			return intern
		except OSError:
			pass
	parinte = hdd.rsplit("/", 1)[0] + "/"
	alt = None
	try:
		with open(montari, "r") as f:
			randuri = f.read().splitlines()
	except (IOError, OSError):
		return None
	for r in randuri:
		c = r.split()
		if len(c) < 2:
			continue
		if c[1] == hdd and c[0].startswith("/dev/"):
			return hdd
		if alt is None and c[1].startswith(parinte + "usb") and "/" not in c[1][len(parinte):] and \
				(c[0].startswith("/dev/sd") or (c[0].startswith("/dev/mmcblk") and not c[0].startswith("/dev/mmcblk0"))):
			alt = c[1]
	return alt


def argumente(dosar, program=PROGRAM, python=PYTHON):
	"""Command line (for eConsoleAppContainer.execute: the program, then argv with argv[0])."""
	return (python, "python3", program, "--instaleaza", "--accept-licenta", "--dosar", dosar, "--tinta", DOSAR)


def citesteRand(rand):
	"""One program row -> changes _status; returns ("done", version), ("error", code, text) or None."""
	rand = rand.strip()
	if rand.startswith("PROCENT "):
		try:
			_stare["procent"] = max(0, min(100, int(rand[8:])))
		except ValueError:
			pass
	elif rand.startswith("STARE "):
		_stare["mesaj"] = rand[6:]
	elif rand.startswith("RAMAS "):
		try:
			secunde = max(0, int(rand[6:]))
			_stare["ramas_secunde"] = secunde
			_stare["mesaj"] = _tr()(TEXT_TIMP) % max(1, (secunde + 59) // 60)
		except ValueError:
			pass
	elif rand.startswith("GATA"):
		return ("gata", rand[4:].strip())
	elif rand.startswith("EROARE "):
		p = rand[7:].split(" ", 1)
		try:
			cod = int(p[0])
		except ValueError:
			cod = 0
		return ("eroare", cod, p[1] if len(p) > 1 else "")
	return None


def _date(data):
	if isinstance(data, str):
		data = data.encode("utf-8", "replace")
	tot = _lucru["rest"] + data
	randuri = tot.split(b"\n")
	_lucru["rest"] = randuri.pop()
	for r in randuri:
		rez = citesteRand(r.decode("utf-8", "replace"))
		if rez and rez[0] == "gata":
			_lucru["versiune"] = rez[1]
		elif rez and rez[0] == "eroare":
			_lucru["eroare"] = rez


def textEroare(eroare, traducere=None):
	t = traducere or (lambda s: s)
	cod, detaliu = eroare[1], eroare[2]
	return t(TEXT_EROARE) % (t(MOTIVE[cod]) if cod in MOTIVE else detaliu)


def _sfarsit(cod):
	tr = _tr()
	gata = _lucru["gata"]
	_lucru["c"] = None
	if cod == 0 and instalat():
		_stare.update(faza="gata", procent=100, mesaj=tr(TEXT_GATA) % (_lucru["versiune"] or versiune() or "?"))
		ok = True
	else:
		e = _lucru["eroare"] or ("eroare", cod, "cod %s" % cod)
		_stare.update(faza="eroare", mesaj=textEroare(e, tr))
		ok = False
	if gata:
		try:
			gata(ok, _stare["mesaj"])
		except Exception as e:
			print("[HdsWidevine] gata: %r" % (e,))


def _tr():
	try:
		return _
	except NameError:
		return lambda s: s


def stare():
	return dict(_stare)


def pornesteDescarcarea(accept, gata=None, dosar=None):
	"""Without screen: starts the program if the user has accepted the license. Returns (True, "") or (False, the reason)."""
	tr = _tr()
	if not accept:
		return False, ""
	if _lucru["c"] is not None:
		return False, tr(TEXT_OCUPAT)
	dosar = dosar or mediu()
	if not dosar:
		return False, tr(TEXT_FARA_STICK)
	from enigma import eConsoleAppContainer
	c = eConsoleAppContainer()
	_lucru.update(c=c, rest=b"", gata=gata, versiune="", eroare=None)
	_stare.update(faza="lucreaza", procent=0, mesaj=tr(TEXT_INCEPE), ramas_secunde=None)
	c.dataAvail.append(_date)
	c.appClosed.append(_sfarsit)
	if c.execute(*argumente(dosar)):
		_lucru["c"] = None
		_stare.update(faza="eroare", mesaj=tr(TEXT_EROARE) % "python3")
		return False, _stare["mesaj"]
	return True, ""


def instaleaza(session, gata=None):
	"""The screen: Google license and the question (default "Don't accept"), then background download and a message at the end."""
	from Screens.MessageBox import MessageBox
	tr = _tr()

	def laSfarsit(ok, text):
		try:
			from Tools import Notifications
			Notifications.AddNotification(MessageBox, text, type=MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR,
				timeout=15)
		except Exception as e:
			print("[HdsWidevine] mesajul de la sfarsit: %r" % (e,))
		if gata:
			gata(ok, text)

	def raspuns(da):
		if not da:
			if gata:
				gata(False, "")
			return
		ok, motiv = pornesteDescarcarea(True, laSfarsit)
		if ok:
			session.open(MessageBox, tr(TEXT_INCEPE), type=MessageBox.TYPE_INFO, timeout=8)
		else:
			session.open(MessageBox, motiv, type=MessageBox.TYPE_INFO, timeout=15)
			if gata:
				gata(False, motiv)

	# buttons: "Don't accept" first (chosen when opened), "Accept" second; EXIT = don't accept
	session.openWithCallback(raspuns, MessageBox, textLicenta(tr), type=MessageBox.TYPE_YESNO,
		list=[(tr(TEXT_NU_ACCEPT), False), (tr(TEXT_ACCEPT), True)], title=tr(TEXT_TITLU))
