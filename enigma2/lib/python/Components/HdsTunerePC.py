# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTunerePC.py: placile de tuner DVB puse direct in calculator (PCI, PCIe, USB) pe HD Satelit OS si pe HD Satelit Linux
# (PCP1312A, 15.12.2026, NOTA 12:35-12:37: „omul baga placa si o vede Enigma2, ca pe receptor”; pe Linux, daca placa e,
# dar fara /dev/dvb, mesaj scurt cu ce lipseste si cum se pune, cu un clic unde se poate; pentru testeri un ecran „Tunere”
# cu ce s-a gasit si un raport automat).
#
# CE CITESTE (numai /sys, fara lspci/lsusb, care pot lipsi pe distributia omului):
#   /sys/bus/pci/devices/*/{vendor,device,subsystem_vendor,subsystem_device,class,driver}
#   /sys/bus/usb/devices/*/{idVendor,idProduct,manufacturer,product} si driverul interfetelor (<dev>:<cfg>.<if>/driver)
#   /sys/class/dvb/dvb<A>.frontend<F>/device: placa careia ii apartine fiecare tuner deschis de Linux (/dev/dvb/adapterA)
#   /dev/dvb/adapterA/frontendF, deschis numai pentru citire, FE_GET_INFO: numele demodulatorului si felul (S/S2, T/T2, C)
# STAREA unei placi (a doua parere 15.12: lipsa /dev/dvb nu dovedeste lipsa firmware-ului):
#   STARE_MERGE        are cel putin un tuner in /sys/class/dvb
#   STARE_FARA_DRIVER  nicio interfata a ei nu e legata de un driver (modulul lipseste din nucleu sau nu s-a incarcat)
#   STARE_FIRMWARE     driver legat, fara tuner, iar jurnalul nucleului spune ce fisier de firmware n-a gasit
#   STARE_INITIALIZARE driver legat, fara tuner, cauza nestiuta („Inițializare eșuată”)
# „Repara automat” (numai HD Satelit Linux, functia reparatie): pachetele potrivite distributiei (Ubuntu: modulele din
# linux-modules-extra-<nucleu> si linux-firmware; Debian: firmware-misc-nonfree; Fedora: linux-firmware), printr-o singura
# cerere pkexec, apoi modprobe si o noua cautare. Driverele din afara nucleului (TBS, SAA716x) nu au pachet: legatura
# producatorului. Pe HD Satelit OS nu se instaleaza nimic (nucleul si firmware-ul nostru au tot ce stim): lipsa = raport.
#
# Partea de sus nu importa enigma (probele de pe PC: teste/test_pcp1312a_tunere_pc.py).

import errno
import json
import os
import re
import struct
import time

STARE_MERGE = "merge"
STARE_FARA_DRIVER = "fara_driver"
STARE_FIRMWARE = "fara_firmware"
STARE_INITIALIZARE = "initializare"
# PCP1312A: o interfata legata de „usbfs” = un program o foloseste direct (librtlsdr pentru radioul DAB desprinde driverul DVB); nu e o problema
STARE_FOLOSIT = "folosit"

FEL_S, FEL_S2, FEL_T, FEL_T2, FEL_C, FEL_COMBO = "DVB-S", "DVB-S2", "DVB-T", "DVB-T2", "DVB-C", "combo"

TBS_LEGATURA = "https://github.com/tbsdtv/linux_media/wiki"
SAA716X_LEGATURA = "https://github.com/tbsdtv/linux_media/wiki"

# Tabelul placilor cunoscute. Cheia: (magistrala, "vvvv:dddd") sau (magistrala, "vvvv:*") pentru un producator care face numai
# tunere. Valoarea: producator, model, fel, modulul din nucleu (sau "" pentru driver din afara nucleului), legatura.
# Placile pe puntile generice (SAA7146, CX23885, CX88) se recunosc dupa punte; modelul exact il da FE_GET_INFO cand merge.
PLACI = {
	("pci", "13d0:2103"): ("TechniSat (B2C2)", "SkyStar 2 / AirStar 2 / CableStar 2 (FlexCop)", FEL_S, "b2c2_flexcop_pci", ""),
	("pci", "1131:7146"): ("TechnoTrend / TechniSat / KNC1", "punte SAA7146 (SkyStar 1, budget, budget-CI, premium)", FEL_S,
		"budget", ""),
	("pci", "dd01:*"): ("Digital Devices", "Cine / Octopus / Max", FEL_COMBO, "ddbridge", ""),
	("pci", "14f1:8852"): ("Hauppauge / DVBSky / TeVii / TBS", "punte CX23885", FEL_COMBO, "cx23885", ""),
	("pci", "14f1:8880"): ("Hauppauge / DVBSky / TeVii / TBS", "punte CX23887/8", FEL_COMBO, "cx23885", ""),
	("pci", "14f1:8802"): ("Hauppauge / TeVii / DVBWorld", "punte CX2388x", FEL_COMBO, "cx88_dvb", ""),
	("pci", "195d:1105"): ("DVBWorld / Axess", "punte DM1105", FEL_S, "dm1105", ""),
	("pci", "1822:4e35"): ("Twinhan / Azurewave / Terratec", "punte Mantis", FEL_COMBO, "mantis", ""),
	("pci", "18c3:0720"): ("Digital Devices / Linux4Media", "punte nGene", FEL_COMBO, "ngene", ""),
	("pci", "18c3:0710"): ("Digital Devices / Linux4Media", "punte nGene", FEL_COMBO, "ngene", ""),
	("pci", "1ade:3038"): ("DVBSky / TechnoTrend", "punte SMI (S950 v3, S952 v3, S2-4200)", FEL_S2, "smipcie", ""),
	("pci", "1b55:*"): ("NetUP", "Universal DVB", FEL_COMBO, "netup_unidvb", ""),
	("pci", "1131:7160"): ("TechnoTrend / KNC1 / TBS", "punte SAA716x", FEL_S2, "", SAA716X_LEGATURA),
	("pci", "544d:*"): ("TBS", "placa TBS PCIe", FEL_COMBO, "", TBS_LEGATURA),
	("usb", "0af7:0101"): ("TechniSat (B2C2)", "SkyStar USB 2 (FlexCop)", FEL_S, "b2c2_flexcop_usb", ""),
	("usb", "14f7:0500"): ("TechniSat", "SkyStar USB HD", FEL_S2, "dvb_usb_technisat_usb2", ""),
	("usb", "0bda:2838"): ("Realtek", "stick RTL2832U", FEL_T2, "dvb_usb_rtl28xxu", ""),
	("usb", "0bda:2832"): ("Realtek", "stick RTL2832U", FEL_T2, "dvb_usb_rtl28xxu", ""),
	("usb", "0572:6831"): ("DVBSky", "S960", FEL_S2, "dvb_usb_dvbsky", ""),
	("usb", "0572:960c"): ("DVBSky", "S960C (CI)", FEL_S2, "dvb_usb_dvbsky", ""),
	("usb", "0572:680c"): ("DVBSky", "T680C (CI)", FEL_T2, "dvb_usb_dvbsky", ""),
	("usb", "0572:0320"): ("DVBSky", "T330", FEL_T2, "dvb_usb_dvbsky", ""),
	("usb", "734c:*"): ("TBS", "tuner TBS USB", FEL_COMBO, "", TBS_LEGATURA),
	("usb", "0b48:*"): ("TechnoTrend", "TT-connect", FEL_COMBO, "dvb_usb_ttusb2", ""),
	("usb", "9022:*"): ("TeVii", "tuner TeVii USB", FEL_S2, "dvb_usb_dw2102", ""),
	("usb", "2013:*"): ("PCTV", "tuner PCTV USB", FEL_COMBO, "em28xx_dvb", ""),
	("usb", "2040:*"): ("Hauppauge", "WinTV USB", FEL_COMBO, "em28xx_dvb", ""),
	("usb", "048d:9135"): ("ITE", "stick IT9135", FEL_T, "dvb_usb_af9035", ""),
	("usb", "15a4:9016"): ("Afatech", "stick AF9015", FEL_T, "dvb_usb_af9015", ""),
}

# FE_GET_INFO = _IOR('o', 61, struct dvb_frontend_info): nume[128] + 10 x u32 (type, freq min/max/step/tol, sr min/max/tol,
# notifier_delay, caps) = 168 octeti
FE_GET_INFO = 0x80A86F3D
FE_CAN_2G_MODULATION = 0x10000000
FELURI_FE = {0: FEL_S, 1: FEL_C, 2: FEL_T}

RE_FIRMWARE = re.compile(r"(?:Direct firmware load for (\S+) failed|firmware file '?([\w./-]+)'? not found|"
	r"[Ff]irmware (\S+\.fw) (?:not found|failed))")


def N_(text):
	return text


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _citeste(cale, implicit=""):
	try:
		with open(cale, "rb") as f:
			return f.read(4096).decode("utf-8", "replace").strip()
	except (IOError, OSError):
		return implicit


def _hex4(text):
	text = (text or "").strip().lower()
	if text.startswith("0x"):
		text = text[2:]
	return text.zfill(4)[-4:] if text else ""


def _driver(cale):
	d = os.path.join(cale, "driver")
	return os.path.basename(os.path.realpath(d)) if os.path.islink(d) else ""


def placiPci(rad="/"):
	baza = os.path.join(rad, "sys/bus/pci/devices")
	rez = []
	for n in sorted(os.listdir(baza)) if os.path.isdir(baza) else []:
		c = os.path.join(baza, n)
		rez.append({"magistrala": "pci", "adresa": n, "cale": os.path.realpath(c),
			"id": "%s:%s" % (_hex4(_citeste(os.path.join(c, "vendor"))), _hex4(_citeste(os.path.join(c, "device")))),
			"sub": "%s:%s" % (_hex4(_citeste(os.path.join(c, "subsystem_vendor"))), _hex4(_citeste(os.path.join(c, "subsystem_device")))),
			"clasa": _citeste(os.path.join(c, "class")), "driver": _driver(c), "nume": ""})
	return rez


def placiUsb(rad="/"):
	baza = os.path.join(rad, "sys/bus/usb/devices")
	rez = []
	for n in sorted(os.listdir(baza)) if os.path.isdir(baza) else []:
		if ":" in n or n.startswith("usb"):
			continue
		c = os.path.join(baza, n)
		ven = _hex4(_citeste(os.path.join(c, "idVendor")))
		if not ven:
			continue
		drivere, usbfs = [], False
		for i in sorted(os.listdir(c)):
			if i.startswith(n + ":"):
				d = _driver(os.path.join(c, i))
				usbfs = usbfs or d == "usbfs"
				if d and d not in ("usbhid", "hub", "usbfs") and d not in drivere:
					drivere.append(d)
		nume = " ".join(x for x in (_citeste(os.path.join(c, "manufacturer")), _citeste(os.path.join(c, "product"))) if x)
		rez.append({"magistrala": "usb", "adresa": n, "cale": os.path.realpath(c),
			"id": "%s:%s" % (ven, _hex4(_citeste(os.path.join(c, "idProduct")))), "sub": "", "clasa": "",
			"driver": ",".join(drivere), "nume": nume, "usbfs": usbfs})
	return rez


def tunereDvb(rad="/"):
	"""[(adaptor, frontend, calea placii)] din /sys/class/dvb."""
	baza = os.path.join(rad, "sys/class/dvb")
	rez = []
	for n in sorted(os.listdir(baza)) if os.path.isdir(baza) else []:
		m = re.match(r"dvb(\d+)\.frontend(\d+)$", n)
		if not m:
			continue
		rez.append((int(m.group(1)), int(m.group(2)), os.path.realpath(os.path.join(baza, n, "device"))))
	return sorted(rez)     # dvb2 before dvb10, the order in which enigma2 counts them


SISTEME_SATELIT, SISTEME_CABLU, SISTEME_TERESTRU, SISTEME_ATSC = (4, 5, 6, 17), (1, 18), (3, 16), (2, 11)     # SYS_* of linux/dvb/frontend.h


def tipuriTuner(sisteme, fel=""):
	"""The types of a tuner as NimManager names them, one for each antenna input or way of use, from the systems of the kernel; without them (an old driver) from
	the kind that FE_GET_INFO gives."""
	s = set(sisteme)
	if not s:
		return [fel] if fel in (FEL_S, FEL_S2, FEL_C) else ["DVB-T"] if fel in (FEL_T, FEL_T2) else []
	tipuri = []
	if s.intersection(SISTEME_SATELIT):
		tipuri.append("DVB-S2" if 6 in s else "DVB-S")
	cablu, terestru = s.intersection(SISTEME_CABLU), s.intersection(SISTEME_TERESTRU)
	if cablu or terestru:
		tipuri.append("DVB-C/T" if cablu and terestru else "DVB-C" if cablu else "DVB-T")
	if s.intersection(SISTEME_ATSC):
		tipuri.append("ATSC")
	return tipuri


def textNimSockets(rad="/", sisteme=None, multistream=None, info=None):
	"""LNX3112A (31.12.2026): the tuners of the computer in the form of /proc/bus/nim_sockets, which only the boards of receivers have: without it NimManager had no
	tuner at all, a card was seen in "Tuners of the computer" and could not be set or used. "" without a tuner and outside HD Satelit Linux and HD Satelit OS.
	The number is counted over all the cards, as in eDVBAdapterLinux::scanDevices (each card has a frontend0)."""
	randuri = []
	for nr, (a, f, cale) in enumerate(tunereDvb(rad)):
		nume, fel = (info or infoFrontend)(a, f, rad)
		tipuri = tipuriTuner(sisteme(f, a) if sisteme else [], fel)
		randuri.append("NIM Socket %d:" % nr)
		if not tipuri:
			randuri.append("\tempty")     # busy, no right to open it, or a system enigma2 does not have
			continue
		randuri += ["\tType: %s" % tipuri[0], "\tName: %s%s" % (nume or "DVB", " (USB)" if "/usb" in cale else ""), "\tFrontend_Device: %d" % nr]
		if len(tipuri) > 1:
			randuri += ["\tMode %d: %s" % x for x in enumerate(tipuri)]
		if multistream and tipuri[0] == "DVB-S2":
			randuri.append("\tMultistream: %s" % ("yes" if multistream(f, a) else "no"))
	return "\n".join(randuri) + "\n" if randuri else ""


def nimSocketsSauPC(text, rad="/"):
	"""`text` of /proc/bus/nim_sockets as it was read; only when it is empty and this is a computer, the rows of its own tuners (web page, report, assistance)."""
	if text or not sistemPC():
		return text
	try:
		return textNimSockets(rad)
	except Exception as e:
		print("[HdsTunerePC] the rows of the tuners: %r" % (e,))
		return text


def infoFrontend(adaptor, frontend, rad="/"):
	"""(numele demodulatorului, felul) prin FE_GET_INFO, sau ("", "") cand nu se poate deschide."""
	cale = os.path.join(rad, "dev/dvb/adapter%d/frontend%d" % (adaptor, frontend))
	try:
		import fcntl
		fd = os.open(cale, os.O_RDONLY | os.O_NONBLOCK)
	except (ImportError, OSError):
		return "", ""
	try:
		buf = bytearray(168)
		fcntl.ioctl(fd, FE_GET_INFO, buf, True)
	except (IOError, OSError):
		return "", ""
	finally:
		os.close(fd)
	nume = bytes(buf[:128]).split(b"\0", 1)[0].decode("utf-8", "replace").strip()
	tip = struct.unpack_from("=I", buf, 128)[0]
	caps = struct.unpack_from("=I", buf, 164)[0]
	fel = FELURI_FE.get(tip, "")
	if caps & FE_CAN_2G_MODULATION and fel:
		fel = {FEL_S: FEL_S2, FEL_T: FEL_T2, FEL_C: "DVB-C2"}.get(fel, fel)
	return nume, fel


def cauta(magistrala, id_):
	"""Intrarea din PLACI pentru (magistrala, "vvvv:dddd"), intai exacta, apoi pe producator."""
	return PLACI.get((magistrala, id_)) or PLACI.get((magistrala, id_.split(":")[0] + ":*"))


def firmwareLipsa(jurnal_nucleu):
	"""Fisierele de firmware pe care nucleul spune ca nu le-a gasit (randurile dmesg)."""
	rez = []
	for m in RE_FIRMWARE.finditer(jurnal_nucleu or ""):
		f = next(g for g in m.groups() if g)
		if f not in rez:
			rez.append(f)
	return rez


def jurnalNucleu():
	"""Randurile dmesg; "" cand nu se pot citi (Ubuntu opreste dmesg pentru utilizatori: kernel.dmesg_restrict)."""
	try:
		import subprocess
		p = subprocess.run(["dmesg"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
		return p.stdout.decode("utf-8", "replace") if p.returncode == 0 else ""
	except Exception:
		return ""


def gaseste(rad="/", info=infoFrontend, jurnal=None):
	"""Placile de tuner: cele din tabel si orice alt dispozitiv care are deja un tuner in /sys/class/dvb."""
	tunere = tunereDvb(rad)
	jurnal = jurnalNucleu() if jurnal is None else jurnal
	fw = firmwareLipsa(jurnal)
	rez = []
	dispozitive = placiPci(rad) + placiUsb(rad)
	# LNX3112A: the path of a card starts with the path of every bridge above it: only the nearest device has the tuner, not the PCIe bridges and the USB controller
	aproape = {}
	for a, f, cale in tunere:
		sus = [d["cale"] for d in dispozitive if cale == d["cale"] or cale.startswith(d["cale"] + "/")]
		if sus:
			aproape.setdefault(max(sus, key=len), []).append((a, f))
	for d in dispozitive:
		ale = aproape.get(d["cale"], [])
		t = cauta(d["magistrala"], d["id"])
		if not t and not ale:
			continue
		producator, model, fel, modul, legatura = t or ("", d["nume"] or d["id"], "", "", "")
		p = dict(d, producator=producator, model=model, fel=fel, modul=modul, legatura=legatura,
			tunere=["adapter%d/frontend%d" % x for x in ale], demodulatoare=[], firmware=[])
		for a, f in ale:
			nume, fel_fe = info(a, f, rad)
			if nume:
				p["demodulatoare"].append(nume)
			if fel_fe:
				p["fel"] = fel_fe if not p["fel"] or p["fel"] == FEL_COMBO or len(ale) == 1 else FEL_COMBO
		if ale:
			p["stare"] = STARE_MERGE
		elif d.get("usbfs") and not d["driver"]:
			p["stare"] = STARE_FOLOSIT
		elif not d["driver"]:
			p["stare"] = STARE_FARA_DRIVER
		elif fw:
			p["stare"], p["firmware"] = STARE_FIRMWARE, fw
		else:
			p["stare"] = STARE_INITIALIZARE
		rez.append(p)
	return rez


def probleme(placi):
	return [p for p in placi if p["stare"] not in (STARE_MERGE, STARE_FOLOSIT)]


def semn(placi):
	"""Ce identifica o problema (acelasi raport nu pleaca de doua ori)."""
	return ";".join(sorted("%s=%s" % (p["id"], p["stare"]) for p in probleme(placi)))


def distributie(rad="/"):
	"""(ID, ID_LIKE) din /etc/os-release."""
	# PCP1312A: in HD Satelit Linux lansatorul da distributia gazdei (hdspath muta /etc in dosarul de date al programului)
	if rad == "/" and os.environ.get("HDS_GAZDA_ID"):
		return (os.environ.get("HDS_GAZDA_ID", "").lower(), os.environ.get("HDS_GAZDA_ID_LIKE", "").lower(), os.environ.get("HDS_GAZDA_NUME", ""))
	t = _citeste(os.path.join(rad, "etc/os-release"))
	val = dict(re.findall(r'(?m)^(\w+)="?([^"\n]*)"?$', t))
	return val.get("ID", "").lower(), val.get("ID_LIKE", "").lower(), val.get("PRETTY_NAME", "")


def reparatie(placi, sistem, rad="/", nucleu=None):
	"""Ce face „Repara automat”: {"comanda": [...] sau None, "legatura": "" , "text": fraza pentru om}.
	sistem: "linux" (HD Satelit Linux, pe distributia omului) sau "os" (HD Satelit OS)."""
	pr = probleme(placi)
	if not pr:
		return {"comanda": None, "legatura": "", "text": _("Toate tunerele merg.")}
	if sistem != "linux":
		return {"comanda": None, "legatura": "", "text": _("HD Satelit OS are driverele și firmware-ul tuturor plăcilor pe care "
			"le știm. Raportul a plecat la echipa HD Satelit, ca să adăugăm placa ta.")}
	afara = [p for p in pr if p["stare"] == STARE_FARA_DRIVER and not p["modul"] and p["legatura"]]
	if afara and len(afara) == len(pr):
		p = afara[0]
		return {"comanda": None, "legatura": p["legatura"], "text": _("Placa %s are nevoie de driverul producătorului, care nu "
			"e în nucleul Linux. Instrucțiunile sunt la: %s") % (p["model"], p["legatura"])}
	ident, like, _nume = distributie(rad)
	nucleu = nucleu or os.uname().release
	pachete, module = [], [p["modul"] for p in pr if p["modul"]]
	apt = ident in ("ubuntu", "debian", "linuxmint", "pop", "elementary") or "debian" in like or "ubuntu" in like
	if apt:
		if ident == "ubuntu" or "ubuntu" in like:
			if any(p["stare"] == STARE_FARA_DRIVER for p in pr):
				pachete.append("linux-modules-extra-%s" % nucleu)
			pachete.append("linux-firmware")
		else:
			pachete.append("firmware-misc-nonfree")
		instaleaza = "apt-get install -y %s" % " ".join(pachete)
	elif ident in ("fedora", "rhel", "centos", "rocky", "almalinux") or "fedora" in like:
		pachete.append("linux-firmware")
		instaleaza = "dnf install -y %s" % " ".join(pachete)
	elif ident in ("arch", "manjaro", "endeavouros") or "arch" in like:
		pachete.append("linux-firmware")
		instaleaza = "pacman -S --noconfirm --needed %s" % " ".join(pachete)
	else:
		instaleaza = ""
	pas = [instaleaza] if instaleaza else []
	pas += ["modprobe %s || true" % m for m in sorted(set(module))]
	if not pas:
		return {"comanda": None, "legatura": "", "text": _("Nu știm ce pachete are distribuția ta pentru placă. Raportul "
			"a plecat la echipa HD Satelit.")}
	return {"comanda": ["pkexec", "sh", "-c", "; ".join(pas)], "legatura": afara[0]["legatura"] if afara else "",
		"pachete": pachete, "module": sorted(set(module)),
		"text": _("Instalăm ce lipsește pentru tuner (%s). Calculatorul îți cere parola o singură dată.") %
			", ".join(pachete + sorted(set(module)))}


def textStare(p):
	if p["stare"] == STARE_MERGE:
		return _("Merge") + (" (%s)" % ", ".join(p["demodulatoare"]) if p["demodulatoare"] else "")
	if p["stare"] == STARE_FOLOSIT:
		return _("Folosit de alt program (de exemplu radioul DAB)")
	if p["stare"] == STARE_FARA_DRIVER:
		return _("Fără driver") + (" (%s)" % p["modul"] if p["modul"] else "")
	if p["stare"] == STARE_FIRMWARE:
		return _("Lipsește firmware-ul") + " (%s)" % ", ".join(p["firmware"][:3])
	return _("Inițializare eșuată")


def mesajPornire(placi):
	"""Fraza scurta de la pornire, sau "" cand toate merg."""
	pr = probleme(placi)
	if not pr:
		return ""
	p = pr[0]
	nume = " ".join(x for x in (p["producator"], p["model"]) if x)
	return _("Tunerul %s nu e pregătit: %s.") % (nume, textStare(p).lower()) + \
		("" if len(pr) == 1 else " " + _("Mai sunt %d plăci cu probleme.") % (len(pr) - 1))


def textRaport(placi, rad="/", jurnal=None):
	"""Raportul pentru asistenta: placile, tunerele, sistemul, nucleul si randurile dmesg despre DVB si firmware."""
	ident, like, nume = distributie(rad)
	try:
		nucleu = os.uname().release
	except AttributeError:
		nucleu = ""
	jurnal = jurnalNucleu() if jurnal is None else jurnal
	randuri = ["Tunerele calculatorului", "sistem: %s (%s %s), nucleu %s" % (nume, ident, like, nucleu), ""]
	for p in placi:
		randuri.append("%s %s %s sub %s driver=%s modul=%s stare=%s fel=%s tunere=%s demod=%s firmware=%s" % (
			p["magistrala"], p["adresa"], p["id"], p["sub"] or "-", p["driver"] or "-", p["modul"] or "-", p["stare"],
			p["fel"] or "-", ",".join(p["tunere"]) or "-", ",".join(p["demodulatoare"]) or "-", ",".join(p["firmware"]) or "-"))
		randuri.append("   %s / %s" % (p["producator"] or "?", p["model"] or "?"))
	if not placi:
		randuri.append("nicio placa de tuner gasita")
	randuri += ["", "--- dmesg (dvb, firmware, frontend)"]
	randuri += [r for r in jurnal.splitlines() if re.search(r"dvb|firmware|frontend|demod|tuner", r, re.I)][-60:] or ["-"]
	return "\n".join(randuri)


def amprentaDispozitive(rad="/"):
	"""Se schimba cand se baga sau se scoate o placa (lista din /sys/bus/usb/devices, /sys/bus/pci/devices si /sys/class/dvb)."""
	parti = []
	for d in ("sys/bus/usb/devices", "sys/bus/pci/devices", "sys/class/dvb"):
		c = os.path.join(rad, d)
		parti.append(",".join(sorted(os.listdir(c))) if os.path.isdir(c) else "")
	return "|".join(parti)


def sistemPC():
	""""os" pe HD Satelit OS, "linux" in HD Satelit Linux, "" in rest (receptoare, Windows)."""
	if os.path.exists("/etc/hdsatelit-os"):
		return "os"
	if os.environ.get("HDS_PROGRAM") == "linux":
		return "linux"
	return ""


# ------------------------------------------------------------------ raportul automat (coada beta testerului)

RAPORT_ECRAN = "Tunere PC"
RAPORT_JURNAL = "tunere-pc.txt"
FISIER_TRIMISE = "/etc/enigma2/hds-tunere-pc-raportate.json"


def raportat(semnatura, cale=FISIER_TRIMISE):
	try:
		with open(cale) as f:
			return semnatura in json.load(f)
	except (IOError, OSError, ValueError):
		return False


def tineMinte(semnatura, cale=FISIER_TRIMISE):
	try:
		with open(cale) as f:
			v = json.load(f)
	except (IOError, OSError, ValueError):
		v = []
	v = ([x for x in v if x != semnatura] + [semnatura])[-20:]
	try:
		with open(cale + ".nou", "w") as f:
			json.dump(v, f)
		os.rename(cale + ".nou", cale)
	except (IOError, OSError):
		pass


def trimiteRaport(placi, automat=False, B=None):
	"""Pune raportul in coada beta testerului (pleaca cand e internet). -> (reusit, mesaj pentru om).
	automat=True: numai pentru cei inscrisi si numai o data pentru aceeasi problema."""
	if B is None:
		from Components import HdsBetaTester as B
	b = B._b()
	if not B.inscris(b):
		return False, _("Nu ești înscris în programul de beta testeri.")
	s = semn(placi) or "toate-merg"
	if automat and raportat(s):
		return False, ""
	model, _paza = B._modelTinut()
	pr = probleme(placi)
	text = ("Tunerele calculatorului: " + "; ".join("%s %s" % (p["id"], p["stare"]) for p in pr)) if pr else \
		"Tunerele calculatorului: toate merg (%d)" % len(placi)
	corp = {"v": B.PROTOCOL, "id": b.id.value, "nota": int(b.nota.value), "model": model,
		"versiune": B.versiuneImagine(), "limba": B.limba(), "ore": B._oreTinute(),
		"local": os.urandom(8).hex(), "fel": "greseala" if pr else "intrebare", "text": text, "ecran": RAPORT_ECRAN,
		"jurnal": {"nume": RAPORT_JURNAL, "text": B.coada(textRaport(placi))}, "captura": None}
	if not B.puneInCoada("mesaj", "mesaj", corp, limita=B.PACHET_MAX):
		return False, _("Mesajul e prea mare.")
	tineMinte(s)
	try:
		B._ceruteAcum["trimite"] = True
	except Exception:
		pass
	return True, _("Raportul tunerelor a intrat în coadă și pleacă îndată ce calculatorul are internet.")


# ------------------------------------------------------------------ la pornire si la bagarea/scoaterea unei placi

PRIMA_VERIFICARE_MS = 20000      # dupa pornirea interfetei (driverele USB si firmware-ul au timp sa se incarce)
PAZA_MS = 10000                  # cat de des se uita dupa o placa bagata sau scoasa
DUPA_SCHIMBARE_MS = 5000         # cat asteapta dupa o schimbare (initializarea placii)

_stare = {"session": None, "amprenta": None, "aratate": set(), "ceas": None, "ceasVerifica": None}


def porneste(session):
	"""Din mytest.py: numai pe HD Satelit OS si HD Satelit Linux."""
	if not sistemPC() or _stare["session"] is not None:
		return
	from enigma import eTimer
	_stare["session"] = session
	_stare["ceasVerifica"] = eTimer()
	_stare["ceasVerifica"].callback.append(verifica)
	_stare["ceasVerifica"].start(PRIMA_VERIFICARE_MS, True)
	_stare["ceas"] = eTimer()
	_stare["ceas"].callback.append(_paza)
	_stare["ceas"].start(PAZA_MS, False)


def _paza():
	a = amprentaDispozitive()
	if _stare["amprenta"] is not None and a != _stare["amprenta"]:
		_stare["ceasVerifica"].start(DUPA_SCHIMBARE_MS, True)
	_stare["amprenta"] = a


def verifica():
	"""Cauta placile; o problema noua: raportul automat (o data) si mesajul cu Repara automat / Detalii."""
	_stare["amprenta"] = amprentaDispozitive()
	try:
		placi = gaseste()
	except Exception as e:
		print("[HdsTunerePC] cautarea placilor:", e)
		return
	s = semn(placi)
	if not s or s in _stare["aratate"]:
		return
	_stare["aratate"].add(s)
	try:
		trimiteRaport(placi, automat=True)
	except Exception as e:
		print("[HdsTunerePC] raportul automat:", e)
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	alegeri = [(_("Detalii"), "detalii"), (_("Închide"), None)]
	if sistemPC() == "linux" and reparatie(placi, "linux").get("comanda"):
		alegeri.insert(0, (_("Repară automat"), "repara"))
	Notifications.AddNotificationWithCallback(_raspuns, MessageBox, mesajPornire(placi), MessageBox.TYPE_INFO, list=alegeri)


def _raspuns(alegere):
	session = _stare["session"]
	if not alegere or session is None:
		return
	from Screens.HdsTunerePC import HdsTunerePC
	session.open(HdsTunerePC, repara=(alegere == "repara"))


def ruleazaReparatia(r):
	"""Comanda din reparatie() (pkexec ...), pe un fir. -> (reusit, text)"""
	import subprocess
	try:
		p = subprocess.run(r["comanda"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1800)
	except Exception as e:
		return False, type(e).__name__
	text = p.stdout.decode("utf-8", "replace").strip().splitlines()
	if p.returncode in (126, 127):
		return False, _("Ai refuzat cererea de parolă sau pkexec lipsește.")
	return p.returncode == 0, text[-1] if text else ""
