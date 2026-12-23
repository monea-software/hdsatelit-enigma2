# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDriverLipsa.py: the user plugs in a Wi-Fi stick or USB network adapter whose driver is not in the image; the receiver automatically
# fetches the driver from our feed, starts it, and notifies on screen when ready, with nothing to choose (0.7.4, 11.11.2026:
# drivers in feed, not in image, installed automatically; "keep it simple" rule).
#
# USB ID -> package map: MAP (data/hds-drivere-pachete.json, in /usr/share/enigma2), MADE by the tool from built
# packages (tool harta_drivere.py from the build repository: aliases from the .modinfo section of
# modules, on each machine), not handwritten. Only one package from the map, on the receiver machine (architectures in
# /etc/opkg/arch.conf), reaches opkg.
#
# When:
#   - Plugins/SystemPlugins/Hotplug: kernel event "add" on a USB interface (DEVTYPE=usb_interface, with MODALIAS); after
#     ASTEPTARE_MS, if the interface still has no driver (udev already loaded the module, if it was on the receiver), it
#     searches in the map; "add" on the whole device (DEVTYPE=usb_device) for sticks that start as CD (SWITCHING);
#   - at boot, a single pass through /sys/bus/usb/devices (stick left in the port), after INTARZIERE_PORNIRE_MS;
#     also then, an interface without a driver caught by a module that is on the receiver but did not load (from the
#     image or feed, brought by menu update or Extensions after the board was already in the port, like the internal
#     Wi-Fi board of Vu+ Solo4K, connected via USB) receives "add" once in uevent: udev loads the module without
#     rebooting the receiver (forum 1024; the update restarts only the interface, and udev no longer sends the board
# event). How: same opkg job as for Extensions and missing Python modules (Components/HdsExtensiiLucru.Job, same log
# hds-extensii.log), one at a time; with opkg busy it retries after PAS_ASTEPTARE_MS. Lists of our missing or old sources:
# first opkg update. The package is installed only if the newest version is in an HD Satelit feed
# (Components/HdsModuleLipsa.provenance). After installation (module postinst does depmod) "add" is written in the interface
# uevent: udev loads the module (80-drivers.rules), without the man removing the stick; at SWITCHING, the stick CD udev rule
# calls usb_modeswitch, the stick returns with its Wi-Fi ID, and the driver comes at the next event. Without
# internet (lists not downloaded): it retries by itself at PAS_FARA_INTERNET_MS, at most MAX_ESECURI_LISTE times (one hour);
# a failed installation with still fresh lists is resumed once, after a new download of the lists (which, without
# internet, fails and enters the same retry). After the hour, the package is not remembered: a new connection or boot asks
# for it again. On
# screen: the image's small message (Screens/HdsAnuntRetea), non-modal. In web page: /network, "USB Adapters" card
# (stareWeb(): what is currently being installed and the latest messages, same texts as on the
# TV). DVB USB tuners (VU+ Turbo / Turbo2 on Vu+, "type": "tuner" in map, 12.11.2026): the vtuner bridge
# (lib/dvb/hdsvtuner.cpp) connects USB tuners only at interface startup, so a tuner plugged in while running (driver just
# installed or already on the receiver) appears in Tuner settings after restarting the interface: the receiver states this and
# asks once per session "Restart interface now?" (Yes: TryQuitMainloop 3, which checks itself if a recording is in progress; in
# standby the prompt appears upon wake-up); on the web page, the button in the "USB Adapters" card (repornesteInterfata).
# Without internet, from the add-on file on the stick (step 4d, 12.11.2026; from 13.11.2026 the file is no longer on the image
# page, and from 0.7.5 drivers from the feed are in the image on all models with eMMC; reading remains for those who already
# have it): when lists do not download or the package is
# not in the online lists, if the file hdsatelit-<base>-<model>-completari.zip (or the unzipped folder) is on a stick, the
# driver for the plugged-in stick (package from map and "with") is taken from it, with the same verification as
# the online feed (Components/HdsLimbaRestaurare.instaleazaDinStick: signed stare.json, signed indexes, sums); only the
# driver for this stick, not all drivers in the file. Upon plugging in the stick with the file (stickNou, from the hotplug
# listener of HdsLimbaRestaurare), Wi-Fi sticks without a driver are searched again and their driver comes from
# the stick. A single attempt per package and session (no loop). Does not import anything from enigma at load (tests on PC);
# ROOT puts a folder in front of system paths, only for tests. Do not discard.
import fnmatch
import json
import os
import re
import time

RADACINA = ""
HARTA = "/usr/share/enigma2/hds-drivere-pachete.json"
OPKG_INFO = "/var/lib/opkg/info"
# module aliases on the receiver (depmod writes them at the installation of each kernel-module-*) and the running kernel
MODULE_ALIAS = "/lib/modules/%s/modules.alias"
NUCLEU = "/proc/sys/kernel/osrelease"
ASTEPTARE_MS = 4000
INTARZIERE_PORNIRE_MS = 25000
PAS_ASTEPTARE_MS = 60000
PAS_URMATOR_MS = 1500
PAS_FARA_INTERNET_MS = 300000
MAX_ESECURI_LISTE = 12
VERIFICARE_DUPA_MS = 5000
DURATA_MESAJ_MS = 9000
MAX_ULTIMELE = 8
REPORNIRE_DUPA_MS = 1500
# sticks that start as CD with the driver on it (Realtek "ZeroCD"); image udev rule (40-realtek-zerocd.rules) switches
# them with usb_modeswitch, if installed
COMUTARE = {"0bda:1a2b": "usb-modeswitch"}

_NUME_PACHET = re.compile(r"^[a-z0-9][a-z0-9+.\-]{0,120}\Z")
_MODALIAS = re.compile(r"^usb:v[0-9A-F]{4}p[0-9A-F]{4}[0-9A-Za-z*]{0,80}\Z")

_harta = [None]
_index = [None]      # (map, machine, {vendor: [(package, alias)]}, [(package, alias)]) for pachetePentru
_aliasuri = [None]   # [(pattern, module)] from modules.alias (usb: only), read when needed, once per pass
_pornite = set()     # interfaces to which the boot pass wrote "add" for an unloaded module (once per session)
_asteapta = {}       # devpath -> modalias, waiting for the driver from udev
_coada = []          # [{"package", "name", "devices": {devpath: modalias}}]
_rezultat = {}       # package -> {"status": installed | failed | missing | refused | nu_porneste, "reason"}
_ultimele = []       # [{"when", "text", "status"}] for the web page, at most MAX_ULTIMELE
_usb_generatie = 0
_usb_citire = False
_usb_inchis = False
_usb_iesire = None
_stare = {"sesiune": None, "pornit": False, "ceas": None, "lucrare": None, "liste": False, "esecuri_liste": 0,
	"masina": None, "ceasuri": [], "forteaza": False, "tuner": None, "stick": None}


def N_(text):
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _cuNume(nume, fraza, frazaUsb, *alte):
	"""The message about the "name" device: phrase (first %s = real name of the stick, a proper noun) or, when the stick
	does not state its name and received the "USB adapter" piece, frazaUsb, written in full. In Icelandic, Finnish, and Estonian,
	the noun is declined based on its position in the phrase, so a piece translated only once does not fit in all phrases.
	other = other parameters of the phrase (in frazaUsb without the name)."""
	if nume == _t("adaptorul USB"):
		return frazaUsb % alte if alte else frazaUsb
	return fraza % ((nume,) + alte)


def _jurnal(text):
	print("[HdsDriverLipsa] %s" % text)


def _c(cale):
	return RADACINA + cale if RADACINA else cale


def _citeste(cale):
	try:
		with open(_c(cale), encoding="utf-8", errors="replace") as f:
			return f.read().strip()
	except OSError:
		return ""


# ---------------------------------------------------------------- map

def harta():
	"""{package: {"name", "alias": [...], "machines": [...]}} from MAP, read once; {} when missing or broken"""
	if _harta[0] is None:
		h = {}
		try:
			with open(_c(HARTA), encoding="utf-8") as f:
				date = json.load(f)
			if date.get("format") == 1 and isinstance(date.get("drivere"), dict):
				for p, d in date["drivere"].items():
					if _NUME_PACHET.match(p) and isinstance(d, dict) and isinstance(d.get("alias"), list):
						h[p] = {"nume": str(d.get("nume") or p), "alias": [a for a in d["alias"] if isinstance(a, str)],
							"masini": [m for m in d.get("masini") or [] if isinstance(m, str)],
							"alias_masini": {m: [a for a in v if isinstance(a, str)] for m, v in (d.get("alias_masini") or {}).items() if isinstance(v, list)},
							"cu_masini": {m: [x for x in v if isinstance(x, str) and _NUME_PACHET.match(x)] for m, v in (d.get("cu_masini") or {}).items() if isinstance(v, list)},
							# firmware requested by the module (the package that puts it), installed along with the driver
							"cu": [x for x in d.get("cu") or [] if isinstance(x, str) and _NUME_PACHET.match(x)],
							# "tuner": a DVB tuner (appears in Tuner Settings after interface reboot)
							"fel": str(d.get("fel") or "")}
		except (OSError, ValueError, AttributeError) as e:
			_jurnal("harta %s: %s" % (HARTA, e))
		_harta[0] = h
	return _harta[0]


def _insotitoare(pachet):
	el = harta().get(pachet, {})
	return el.get("cu_masini", {}).get(masina(), el.get("cu", []))


def _complet(pachet):
	return instalat(pachet) and all(instalat(p) for p in _insotitoare(pachet))


def masina():
	"""receiver machine architecture (from arch.conf) that appears in the map: u57, sf8008, gbmv200 ...; None otherwise"""
	if _stare["masina"] is None:
		toate = set()
		for d in harta().values():
			toate.update(d["masini"])
		gasita = ""
		try:
			from Components import HdsPachete
			arh = HdsPachete.citeste_configurarea(RADACINA or "/").arhitecturi
			gasita = next((a for a in sorted(arh, key=lambda x: -arh[x]) if a in toate), "")
		except Exception as e:
			_jurnal("arch.conf: %r" % (e,))
		_stare["masina"] = gasita
	return _stare["masina"] or None


def _aliasuriPeProducator(m):
	"""({vendor: [(package, alias)]}, [(package, alias)]) for machine m, built once per map. An alias whose vendor
	field (usb:vXXXX) is literal can only match a modalias with the same vendor, so pachetePentru compares only those plus
	the few aliases with a wildcard vendor. Brute force over all the machine's aliases (over a thousand on sf8008, 8565 in
	the map) compiled every pattern with fnmatch and held
	the main thread ~3 s at the boot pass on sf8008 (AS131, hds-taste.log: keys delayed up to 2917 ms)."""
	h = harta()
	idx = _index[0]
	if idx is None or idx[0] is not h or idx[1] != m:
		pe = {}
		oricare = []
		for p, d in sorted(h.items()):
			if m not in d["masini"]:
				continue
			for a in d.get("alias_masini", {}).get(m, d["alias"]):
				v = a[5:9] if a.startswith("usb:v") else ""
				if len(v) == 4 and not any(c in v for c in "*?["):
					pe.setdefault(v, []).append((p, a))
				else:
					oricare.append((p, a))
		idx = _index[0] = (h, m, pe, oricare)
	return idx[2], idx[3]


def pachetePentru(modalias):
	"""packages from the map that catch the modalias of a USB interface, on the receiver machine"""
	m = masina()
	if not m or not modalias or not _MODALIAS.match(modalias):
		return []
	pe, oricare = _aliasuriPeProducator(m)
	gasite = set()
	for p, a in pe.get(modalias[5:9], []) + oricare:
		if p not in gasite and fnmatch.fnmatchcase(modalias, a):
			gasite.add(p)
	return sorted(gasite)


def instalat(pachet):
	return os.path.exists(_c("%s/%s.control" % (OPKG_INFO, pachet)))


def aliasuriModule():
	"""[(pattern, module)] for usb: from modules.alias of the running kernel; [] without file"""
	if _aliasuri[0] is None:
		lista = []
		nucleu = _citeste(NUCLEU)
		if nucleu and "/" not in nucleu and nucleu not in (".", ".."):
			try:
				with open(_c(MODULE_ALIAS % nucleu), encoding="utf-8", errors="replace") as f:
					for rand in f:
						b = rand.split()
						if len(b) == 3 and b[0] == "alias" and b[1].startswith("usb:"):
							lista.append((b[1], b[2]))
			except OSError as e:
				_jurnal("modules.alias: %s" % e)
		_aliasuri[0] = lista
	return _aliasuri[0]


def modulNepornit(modalias):
	"""Module on the receiver that catches the modalias of a USB interface and is not loaded (/sys/module/<name>
	missing); None when no module catches it or all that catch it are already loaded (driver refused the interface,
	so a new "add" would change nothing)."""
	if not modalias or not _MODALIAS.match(modalias):
		return None
	producator = modalias[5:9]
	for tipar, modul in aliasuriModule():
		# ~2000 usb aliases: those with another manufacturer written in full ("usb:vXXXX...") are no longer compared with fnmatch
		v = tipar[5:9]
		if v != producator and not any(c in v for c in "*?["):
			continue
		if fnmatch.fnmatchcase(modalias, tipar) and not os.path.isdir(_c("/sys/module/%s" % modul.replace("-", "_"))):
			return modul
	return None


def numeDispozitiv(devpath, pachet=None):
	"""stick name, as it says on USB (manufacturer and product); otherwise the chip from the map"""
	baza = "/sys" + devpath
	for cale in (baza, os.path.dirname(baza)):
		produs = _citeste(cale + "/product")
		if produs:
			producator = _citeste(cale + "/manufacturer")
			if producator and producator.lower() not in produs.lower():
				produs = "%s %s" % (producator, produs)
			return produs[:60]
	if pachet and pachet in harta():
		return harta()[pachet]["nume"]
	return _t("adaptorul USB")


# ---------------------------------------------------------------- USB events

def eveniment(ev):
	"""From Hotplug.handleEvent, for SUBSYSTEM == "usb"."""
	global _usb_generatie
	try:
		if ev.get("SUBSYSTEM") != "usb":
			return
		devpath = ev.get("DEVPATH") or ""
		if not devpath.startswith("/devices/"):
			return
		_usb_generatie += 1
		actiune = ev.get("ACTION")
		if actiune == "remove":
			_asteapta.pop(devpath, None)
			return
		if actiune != "add":
			return
		if ev.get("DEVTYPE") == "usb_interface" and ev.get("MODALIAS"):
			if not harta():
				return
			_asteapta[devpath] = ev["MODALIAS"]
			_intarzie(ASTEPTARE_MS, lambda: verifica(devpath))
		elif ev.get("DEVTYPE") == "usb_device":
			_comutare(devpath, ev.get("PRODUCT") or "")
	except Exception as e:
		_jurnal("eveniment: %r" % (e,))


def _idDinProdus(produs):
	"""PRODUCT=bda/1a2b/200 -> "0bda:1a2b" """
	b = produs.split("/")
	if len(b) < 2:
		return ""
	try:
		return "%04x:%04x" % (int(b[0], 16), int(b[1], 16))
	except ValueError:
		return ""


def _comutare(devpath, produs):
	pachet = COMUTARE.get(_idDinProdus(produs))
	if pachet is None:
		return None
	if instalat(pachet):
		return None
	return cere(pachet, devpath, "", numeDispozitiv(devpath))


def verifica(devpath, modalias=None, laPornire=False, decizii=None):
	"""USB interface without driver after waiting: package from map in queue (or already installed module started again). laPornire:
	iterating through sticks remaining in the port at startup (a tuner with a driver is already linked to the bridge)."""
	try:
		if decizii is None:
			modalias = modalias or _asteapta.pop(devpath, None)
			_asteapta.pop(devpath, None)
		baza = _c("/sys" + devpath)
		if not modalias or not os.path.isdir(baza):
			return None
		# A bridge may already be loaded, but missing the frontend or firmware
		# added by the new table. We also complete the old installation.
		for p in pachetePentru(modalias):
			if any(not instalat(x) for x in _insotitoare(p)) and p not in _rezultat:
				if decizii is not None:
					decizii.append(("cere", p, devpath, modalias, numeDispozitiv(devpath, p)))
					return p
				return cere(p, devpath, modalias, numeDispozitiv(devpath, p))
		if os.path.exists(baza + "/driver"):
			if laPornire:
				return None
			# a USB DVB tuner with driver on receiver, plugged on the fly: the bridge links it only at interface reboot
			tuner = next((p for p in pachetePentru(modalias) if harta()[p]["fel"] == "tuner"), None)
			if tuner:
				tunerConectat(numeDispozitiv(devpath, tuner))
			return None
		pachete = pachetePentru(modalias)
		gata = [p for p in pachete if _complet(p)]
		if gata and gata[0] not in _rezultat:
			if decizii is not None:
				decizii.append(("instalat", gata[0], devpath, modalias))
				return None
			_dejaInstalat(gata[0], devpath, modalias)
			return None
		if laPornire and devpath not in _pornite:
			# module is on receiver, but not loaded: menu or Extensions update put it after the card was already in
			# the port (and image drivers, which are not in the map); udev loads it at a new "add" (forum 1024)
			modul = modulNepornit(modalias)
			if modul:
				if decizii is not None:
					decizii.append(("reincarca", modul, devpath, modalias))
					return None
				_pornite.add(devpath)
				_jurnal("modulul %s e pe receptor, nepornit; interfata %s fara driver: add din nou" % (modul, devpath))
				_reincarca({devpath: modalias})
				return None
		if not pachete:
			return None
		# same ID in two drivers (product came out with two chips, like 050d:7050 for rt2500usb and rt73usb): next package only
		# when the previous one is on the receiver and the stick still has no driver
		for p in pachete:
			if not _complet(p) and p not in _rezultat:
				if decizii is not None:
					decizii.append(("cere", p, devpath, modalias, numeDispozitiv(devpath, p)))
					return p
				return cere(p, devpath, modalias, numeDispozitiv(devpath, p))
		return None
	except Exception as e:
		_jurnal("verifica %s: %r" % (devpath, e))
		return None


def trecereLaPornire(decizii=None):
	"""Sticks left in port at boot: interfaces without driver and CD sticks."""
	n = 0
	# Module aliases are re-read on every pass (only if an interface lacks a driver): an installation performed in
	# the same session (before stickNou) may change them.
	_aliasuri[0] = None
	try:
		dosar = _c("/sys/bus/usb/devices")
		for nume in sorted(os.listdir(dosar)):
			cale = os.path.join(dosar, nume)
			try:
				devpath = os.path.realpath(cale)[len(_c("/sys")):]
			except OSError:
				continue
			if os.path.exists(_c("/sys%s/bInterfaceNumber" % devpath)):
				# interfata (1-1:1.0): are modalias; dispozitivul intreg (1-1) are idVendor
				modalias = _citeste("/sys%s/modalias" % devpath)
				if modalias and verifica(devpath, modalias, laPornire=True, decizii=decizii):
					n += 1
			else:
				v, p = _citeste("/sys%s/idVendor" % devpath), _citeste("/sys%s/idProduct" % devpath)
				if v and p:
					if decizii is None:
						if _comutare(devpath, "%s/%s" % (v, p)):
							n += 1
					else:
						pachet = COMUTARE.get(_idDinProdus("%s/%s" % (v, p)))
						if pachet and not instalat(pachet):
							decizii.append(("cere", pachet, devpath, "", numeDispozitiv(devpath)))
							n += 1
	except OSError as e:
		_jurnal("trecerea la pornire: %s" % e)
	return n


def cere(pachet, devpath, modalias, nume):
	"""Packet queued for the device at devpath, or None (already attempted in this session, bad name)."""
	if not _NUME_PACHET.match(pachet or "") or pachet in _rezultat:
		return None
	el = next((x for x in _coada if x["pachet"] == pachet), None)
	if el is None:
		if not _coada and _stare["lucrare"] is None:
			_stare["esecuri_liste"] = 0
		el = {"pachet": pachet, "nume": nume, "dispozitive": {}, "incercari": 0}
		_coada.append(el)
		_jurnal("in coada: %s pentru %s (%s)" % (pachet, nume, modalias or devpath))
	el["dispozitive"][devpath] = modalias
	if _stare["pornit"]:
		_programeaza(PAS_URMATOR_MS)
	return pachet


# ---------------------------------------------------------------- work, one at a time

def porneste(session):
	"""From Hotplug (autostart, with session): startup iteration and queue start after INTARZIERE_PORNIRE_MS."""
	_stare["sesiune"] = session
	if _stare["pornit"]:
		return
	_stare["pornit"] = True
	_intarzie(INTARZIERE_PORNIRE_MS, _dupaPornire)


def _dupaPornire():
	global _usb_citire, _usb_iesire
	if _usb_inchis or _usb_citire:
		return
	if RADACINA:
		_dupaPornireDirect()
		return
	try:
		from twisted.internet import reactor
		if _usb_iesire is None:
			_usb_iesire = reactor.addSystemEventTrigger("before", "shutdown", _inchidePornirea)
		_usb_citire = True
		reactor.callInThread(_citestePornirea, reactor, _usb_generatie)
	except Exception as e:
		_usb_citire = False
		_jurnal("citirea USB la pornire: %r" % (e,))
		_intarzie(5000, _dupaPornire)


def _dupaPornireDirect():
	if harta():
		trecereLaPornire()
	if _coada:
		_programeaza(PAS_URMATOR_MS)


def _citestePornirea(reactor, generatie):
	decizii = []
	try:
		if harta():
			trecereLaPornire(decizii=decizii)
	except Exception as e:
		_jurnal("citirea USB la pornire: %r" % (e,))
		reactor.callFromThread(_aplicaPornirea, None, generatie)
		return
	reactor.callFromThread(_aplicaPornirea, decizii, generatie)


def _aplicaPornirea(decizii, generatie=None):
	"""The queue and clocks belong to the interface, not the worker that read sysfs."""
	global _usb_citire
	_usb_citire = False
	if _usb_inchis:
		return
	if decizii is None or (generatie is not None and generatie != _usb_generatie):
		_intarzie(1000, _dupaPornire)
		return
	for d in decizii:
		fel, pachet, devpath, modalias = d[:4]
		if fel == "cere":
			cere(pachet, devpath, modalias, d[4])
		elif fel == "instalat" and pachet not in _rezultat:
			_dejaInstalat(pachet, devpath, modalias)
		elif fel == "reincarca" and devpath not in _pornite:
			_pornite.add(devpath)
			_reincarca({devpath: modalias})
	if _coada:
		_programeaza(PAS_URMATOR_MS)


def _inchidePornirea():
	global _usb_inchis
	_usb_inchis = True


def _intarzie(ms, functie):
	try:
		from enigma import eTimer
	except ImportError:
		return
	t = eTimer()

	def gata():
		if t in _stare["ceasuri"]:
			_stare["ceasuri"].remove(t)
		functie()
	t.callback.append(gata)
	_stare["ceasuri"].append(t)
	t.start(ms, True)


def _programeaza(ms):
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _stare["ceas"] is None:
		_stare["ceas"] = eTimer()
		_stare["ceas"].callback.append(_urmatorul)
	if not _stare["ceas"].isActive():
		_stare["ceas"].start(ms, True)


def _M():
	from Components import HdsModuleLipsa
	return HdsModuleLipsa


def _X():
	from Components import HdsExtensiiLucru
	return HdsExtensiiLucru


def _ocupat():
	try:
		X = _X()
		if X.lucrareInCurs() or X.descarcareInCurs():
			return True
	except Exception:
		pass
	try:
		return bool(_M()._opkgRuleaza())
	except Exception:
		return False


def _noteaza(text, stare):
	if not text:
		return
	_ultimele.insert(0, {"cand": int(time.time()), "text": text, "stare": stare})
	del _ultimele[MAX_ULTIMELE:]


def _mesaj(text, stare="lucru"):
	_noteaza(text, stare)
	s = _stare["sesiune"]
	if s is None or not text:
		return
	try:
		from Screens import HdsAnuntRetea
		HdsAnuntRetea.arata(s, text, "", DURATA_MESAJ_MS)
	except Exception as e:
		_jurnal("mesaj: %r" % (e,))


def _urmatorul():
	"""First packet in the queue: source lists, origin, opkg job. Called by clock."""
	try:
		if not _coada or _stare["lucrare"] is not None:
			return
		if _ocupat():
			_programeaza(PAS_ASTEPTARE_MS)
			return
		el = _coada[0]
		# A fresh installation can have no network until this adapter works.
		if not el.get("stickIncercat") and dinStick(el, prioritar=True):
			return
		M = _M()
		conf = M._configurare()
		if not _stare["liste"] and (_stare.get("forteaza") or M.listeVechi(conf)):
			_stare["liste"] = True
			_stare["forteaza"] = False
			_actualizeazaListele()
			return
		versiune, motiv = M.provenienta(el["pachet"], conf)
		if versiune is None:
			if motiv == "lipsa" and not _stare["liste"]:
				_stare["liste"] = True
				_actualizeazaListele()
				return
			# Not in online lists: might be in the additions file on the stick.
			if motiv == "lipsa" and dinStick(el):
				return
			_coada.pop(0)
			if motiv == "lipsa":
				text = _cuNume(el["nume"], _t("Pentru %s nu există încă driver în feedul HD Satelit."),
					_t("Pentru adaptorul USB nu există încă driver în feedul HD Satelit."))
			else:
				text = _cuNume(el["nume"], _t("Driverul pentru %s are o versiune mai nouă în altă sursă; nu îl instalez singur."),
					_t("Driverul pentru adaptorul USB are o versiune mai nouă în altă sursă; nu îl instalez singur."))
			_rezultat[el["pachet"]] = {"stare": "lipsa" if motiv == "lipsa" else "refuzat", "motiv": text}
			_jurnal("%s nu se instaleaza: %s" % (el["pachet"], motiv))
			_mesaj(text, "eroare")
			_programeaza(PAS_URMATOR_MS)
			return
		_pornesteLucrarea(el, versiune)
	except Exception as e:
		_jurnal("urmatorul: %r" % (e,))


def _actualizeazaListele():
	X = _X()
	_jurnal("opkg update inainte de driver")
	inainte = _M().semnInainte()
	d = X.pornesteDescarcarea()

	def gata(eveniment_, parametru):
		if eveniment_ == X.IpkgComponent.EVENT_DONE:
			d.removeCallback(gata)
			# A dead foreign source (added by a person, a plugin, or brought by settings copy) does not stop the driver from our feed.
			if _M().listeBune(parametru, inainte):
				_stare["esecuri_liste"] = 0
				_programeaza(PAS_URMATOR_MS)
			else:
				_jurnal("opkg update: cod %s" % parametru)
				listaCazuta()
	d.addCallback(gata)


def listaCazuta():
	"""opkg update failed (usually without internet: user only has the Wi-Fi stick without a driver): it retries itself at
	PAS_FARA_INTERNET_MS (when the user connects the cable, the driver comes without another step), at most MAX_ESECURI_LISTE times."""
	_stare["esecuri_liste"] += 1
	primul = _coada[0] if _coada else None
	# No internet: driver from the additions file on the stick, if any.
	if primul is not None and dinStick(primul):
		# Next in queue retries the lists (and, without internet, the stick again), not "no driver in feed".
		_stare["liste"] = False
		return
	if primul is not None and _stare["esecuri_liste"] == 1:
		# 0.7.5 (Eduard 13.11.2026 11:44): the additions file is no longer on the image page, so the message points only to the cable.
		_mesaj(_cuNume(primul["nume"], _t("Driverul pentru %s se ia din feedul HD Satelit, dar receptorul nu are internet acum. "
			"Leagă receptorul la internet prin cablu: driverul se instalează singur."),
			_t("Driverul pentru adaptorul USB se ia din feedul HD Satelit, dar receptorul nu are internet acum. Leagă receptorul "
			"la internet prin cablu: driverul se instalează singur.")), "asteapta")
	if _stare["esecuri_liste"] < MAX_ESECURI_LISTE:
		_stare["liste"] = False
		_programeaza(PAS_FARA_INTERNET_MS)
		return
	del _coada[:]
	_jurnal("listele surselor nu se descarca (%d incercari); la urmatoarea conectare sau pornire, din nou" % _stare["esecuri_liste"])
	_stare["esecuri_liste"] = 0
	_stare["liste"] = False


def planDriver(el, versiune):
	"""opkg job plan (Components/HdsExtensiiLucru.Lucrare) for the driver in the queue."""
	X = _X()
	pachete = [el["pachet"]] + [x for x in _insotitoare(el["pachet"]) if not instalat(x)]
	argumente = X.opkgArguments("install", pachete)
	if argumente is None:
		return None
	titlu = _cuNume(el["nume"], _t("driverul pentru %s"), _t("driverul pentru adaptorul USB"))
	return {"fel": "instaleaza", "titlu": titlu, "nume": titlu, "subtitlu": el["pachet"], "icoana": "altele", "randuri": [],
		"nota": "", "externe": [], "notaCuloare": "", "buton": N_("Instalează"), "argumente": argumente, "repornire": False,
		"pachete": pachete, "tinte": [{"nume": el["pachet"], "titlu": el["pachet"], "la": versiune, "de": "", "acces": False}],
		"automat": True}


def _pornesteLucrarea(el, versiune):
	X = _X()
	plan = planDriver(el, versiune)
	if plan is None:
		_coada.pop(0)
		_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": _t("Numele pachetului nu este valid.")}
		return
	_stare["lucrare"] = el
	l = X.Lucrare(plan)

	def ascultator(eveniment_, *date):
		if eveniment_ == "gata":
			l.lasa(ascultator)
			dupaLucrare(el, l)
	l.asculta(ascultator)
	_jurnal("instalez %s %s pentru %s" % (el["pachet"], versiune, el["nume"]))
	_mesaj(_seInstaleaza(el["nume"]))
	l.porneste()


def _seInstaleaza(nume):
	return _cuNume(nume, _t("Se instalează driverul pentru %s."), _t("Se instalează driverul pentru adaptorul USB."))


def dupaLucrare(el, lucrare):
	"""End of opkg job: the stick receives the driver (add in uevent), then verification and message."""
	try:
		if el in _coada:
			_coada.remove(el)
		_stare["lucrare"] = None
		rez = getattr(lucrare, "rezultat", None) or {}
		if not rez.get("reusit") and el.get("incercari", 0) < 1:
			# Maybe there was no internet (lists were still fresh, so they didn't download): first the lists, then again.
			el["incercari"] = el.get("incercari", 0) + 1
			_coada.insert(0, el)
			_stare["liste"] = False
			_stare["forteaza"] = True
			_jurnal("%s n-a mers (%s): listele din nou, apoi o incercare" % (el["pachet"], rez.get("stare")))
			return
		if not rez.get("reusit"):
			motiv = rez.get("stare") or _t("Operațiunea nu a reușit.")
			_rezultat[el["pachet"]] = {"stare": "esuat", "motiv": motiv}
			_mesaj(_cuNume(el["nume"], _t("Driverul pentru %s nu s-a instalat: %s"),
				_t("Driverul pentru adaptorul USB nu s-a instalat: %s"), motiv), "eroare")
			return
		_rezultat[el["pachet"]] = {"stare": "instalat", "motiv": ""}
		_jurnal("%s instalat pentru %s" % (el["pachet"], el["nume"]))
		_reincarca(el["dispozitive"])
		if el["pachet"] in COMUTARE.values():
			# CD stick switches and returns with a different ID: its driver comes at the next event, no message here.
			return
		_intarzie(VERIFICARE_DUPA_MS, lambda: verificaDupa(el))
	except Exception as e:
		_jurnal("dupaLucrare: %r" % (e,))
	finally:
		if _coada:
			_programeaza(PAS_URMATOR_MS)


def _reincarca(dispozitive):
	""""add" in the uevent of each interface: the kernel sends the event again, udev loads the newly installed module
	(80-drivers.rules) or switches the CD stick (40-realtek-zerocd.rules)."""
	for devpath in dispozitive:
		try:
			with open(_c("/sys%s/uevent" % devpath), "w") as f:
				f.write("add\n")
		except OSError as e:
			_jurnal("uevent %s: %s" % (devpath, e))


def _dejaInstalat(pachet, devpath, modalias):
	"""An opkg record says nothing about binding in the running kernel."""
	_rezultat[pachet] = {"stare": "instalat", "motiv": ""}
	el = {"pachet": pachet, "dispozitive": {devpath: modalias}, "existent": True}
	_reincarca(el["dispozitive"])
	if harta()[pachet]["fel"] != "tuner":
		el["nume"] = numeDispozitiv(devpath, pachet)
		_intarzie(VERIFICARE_DUPA_MS, lambda: verificaDupa(el))


def _incearcaModul(reactor, el, dispozitive):
	"""Retry missed udev events off the UI thread, using only live kernel aliases."""
	import subprocess

	def ruleaza(program, *args):
		try:
			r = subprocess.run([_c("/sbin/" + program), *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
				timeout=10, encoding="utf-8", errors="replace")
			return "rc=%d %s" % (r.returncode, r.stdout.strip()[:400])
		except (OSError, subprocess.SubprocessError) as e:
			return str(e)

	try:
		vazute = set()
		for d in dispozitive:
			if _usb_inchis:
				return
			alias = _citeste("/sys%s/modalias" % d)
			if (alias in vazute or alias != el["dispozitive"][d] or "*" in alias or not _MODALIAS.match(alias)
					or os.path.exists(_c("/sys%s/driver" % d))):
				continue
			vazute.add(alias)
			# Never select a release from the package name or bypass the kernel ABI check.
			rez = ruleaza("modprobe", "-b", alias)
			_jurnal("%s %s kernel=%s build=%s modprobe=%s vermagic=%s" % (el["pachet"], alias,
				_citeste(NUCLEU), _citeste("/proc/version"), rez, ruleaza("modinfo", "-F", "vermagic", alias)))
	finally:
		reactor.callFromThread(_dupaModul, el)


def _dupaModul(el):
	if not _usb_inchis:
		_intarzie(VERIFICARE_DUPA_MS, lambda: verificaDupa(el, dupaModul=True))


def verificaDupa(el, dupaModul=False):
	"""Check actual binding, including after a single asynchronous modprobe attempt."""
	if _usb_inchis:
		return False
	ramase = [d for d, alias in el["dispozitive"].items() if os.path.isdir(_c("/sys" + d))
		and (not alias or _citeste("/sys%s/modalias" % d) == alias)]
	merg = [d for d in ramase if os.path.exists(_c("/sys%s/driver" % d))]
	if el.get("existent") and (merg or not ramase):
		return True
	if merg and harta().get(el["pachet"], {}).get("fel") == "tuner":
		tunerConectat(el["nume"])
		return True
	if merg or not el["dispozitive"]:
		_mesaj(_cuNume(el["nume"], _t("%s este gata de folosit."), _t("Adaptorul USB este gata de folosit.")), "gata")
		return True
	if not ramase:
		# Stick was removed in the meantime: driver remains installed, works on next connection.
		_noteaza(_cuNume(el["nume"], _t("Driverul pentru %s s-a instalat."), _t("Driverul pentru adaptorul USB s-a instalat.")),
			"gata")
		return True
	if not dupaModul and harta().get(el["pachet"], {}).get("fel") != "tuner" and _citeste(NUCLEU):
		try:
			from twisted.internet import reactor
			reactor.callInThread(_incearcaModul, reactor, el, ramase)
			return False
		except Exception as e:
			_jurnal("modprobe: %r" % (e,))
	_rezultat[el["pachet"]] = {"stare": "nu_porneste", "motiv": ""}
	# Different driver for the same ID (different chip under the same product name): it tries it, without the user having to remove the stick.
	urmatorul = [d for d in ramase if verifica(d, el["dispozitive"].get(d))]
	if urmatorul:
		return False
	_mesaj(_cuNume(el["nume"], _t("Driverul pentru %s s-a instalat, dar adaptorul nu pornește. Scoate-l și bagă-l din nou."),
		_t("Driverul pentru adaptorul USB s-a instalat, dar adaptorul nu pornește. Scoate-l și bagă-l din nou.")), "eroare")
	return False


# ---------------------------------------------------------------- no internet: add-on file from stick

def _L():
	from Components import HdsLimbaRestaurare
	return HdsLimbaRestaurare


class _Rezultat(object):
	"""result of installation from stick, in the form of the opkg task (result = {"success", "status"}) requested by dupaLucrare"""

	def __init__(self, rezultat):
		self.rezultat = rezultat


def dinStick(el, prioritar=False):
	"""Only the matching installation bundle takes precedence over the online feed."""
	try:
		L = _L()
		surse = L.candidatiStick(RADACINA or "/", toate=True)
		if prioritar:
			zip_wifi = "hdsatelit-%s-completari-wifi.zip" % masina()
			surse = [(fel, cale) for fel, cale in surse if fel == "zip" and os.path.basename(cale) == zip_wifi]
		if not surse:
			return False
		from Components.HdsImportSurse import Lucrare
	except Exception as e:
		_jurnal("stick: %r" % (e,))
		return False
	pachete = [el["pachet"]] + [x for x in _insotitoare(el["pachet"]) if not instalat(x)]
	_stare["lucrare"] = el
	_jurnal("%s din fisierul de completari de pe stick, pentru %s" % (el["pachet"], el["nume"]))
	_mesaj(_cuNume(el["nume"], _t("Am găsit completările pe stick. Se instalează driverul pentru %s."),
		_t("Am găsit completările pe stick. Se instalează driverul pentru adaptorul USB.")))

	def gata(rez, eroare):
		_stare["stick"] = None
		rez = rez or {}
		if not eroare and rez.get("amanat") and not rez.get("stick") and not rez.get("puse"):
			# opkg busy or another operation in progress: same packet, later.
			_stare["lucrare"] = None
			_programeaza(PAS_ASTEPTARE_MS)
			return
		reusit = all(p in (rez.get("puse") or []) or instalat(p) for p in pachete)
		if prioritar and not reusit and not rez.get("loc"):
			# An incomplete or stale bundle must not prevent a normal feed lookup.
			el["stickIncercat"] = True
			_stare["lucrare"] = None
			_programeaza(PAS_URMATOR_MS)
			return
		if reusit:
			motiv = ""
		elif rez.get("loc"):
			motiv = _t("Nu este destul loc pe receptor.")
		else:
			motiv = _t("Fișierul cu completările de pe stick nu are driverul pentru acest receptor.")
		# Do not loop between offline installation and refreshing the indexes.
		el["incercari"] = max(1, el.get("incercari", 0))
		dupaLucrare(el, _Rezultat({"reusit": reusit, "stare": motiv}))
	_stare["stick"] = Lucrare(lambda: L.instaleazaDinStick(pachete, RADACINA or "/", surse), gata)
	return True


def stickNou():
	"""From HdsLimbaRestaurare.stickMontat: an additions file is on a newly inserted stick. Wi-Fi sticks without a driver are
	searched again (including those rejected earlier because the driver wasn't in the online lists), and the first in the queue comes
	from the stick, without waiting for internet."""
	try:
		if not _stare["pornit"] or not harta():
			return False
		for p in [p for p, r in _rezultat.items() if r.get("stare") in ("lipsa", "esuat")]:
			del _rezultat[p]
		trecereLaPornire()
		if not _coada or _stare["lucrare"] is not None or _ocupat():
			return False
		if _stare["ceas"] is not None:
			_stare["ceas"].stop()
		return dinStick(_coada[0])
	except Exception as e:
		_jurnal("stickNou: %r" % (e,))
		return False


# ---------------------------------------------------------------- USB tuner: interface restart

def tunerConectat(nume):
	"""A USB DVB tuner has a driver, but the interface doesn't see it yet: message and prompt, once per session."""
	if _stare["tuner"]:
		return False
	_stare["tuner"] = nume
	_jurnal("tuner USB conectat din mers: %s; cere repornirea interfetei" % nume)
	_noteaza(_cuNume(nume, _t("%s este gata. Apare în Setări tuner după repornirea interfeței."),
		_t("Adaptorul USB este gata. Apare în Setări tuner după repornirea interfeței.")), "repornire")
	s = _stare["sesiune"]
	if s is None:
		return True
	try:
		from Screens import Standby
		if Standby.inStandby is not None:
			# In standby no one sees the prompt: it comes when the user turns on the receiver.
			Standby.inStandby.onClose.append(lambda: _intreaba(nume))
			return True
	except Exception:
		pass
	_intreaba(nume)
	return True


def _intreaba(nume):
	s = _stare["sesiune"]
	if s is None:
		return
	from Components.HdsRepornireHotarata import hotarata
	if hotarata():
		# the restart that is coming brings the tuner too
		return
	try:
		from Screens.MessageBox import MessageBox

		def raspuns(da):
			if da:
				repornesteInterfata()
		s.openWithCallback(raspuns, MessageBox, _cuNume(nume, _t("%s este gata. Ca să apară în Setări tuner, interfața trebuie "
			"repornită (câteva secunde). Repornesc interfața acum?"), _t("Adaptorul USB este gata. Ca să apară în Setări tuner, "
			"interfața trebuie repornită (câteva secunde). Repornesc interfața acum?")), MessageBox.TYPE_YESNO)
	except Exception as e:
		_jurnal("intrebarea repornirii: %r" % (e,))


def repornesteInterfata():
	"""Yes to prompt or button on web page: like "Restart interface" from menu (TryQuitMainloop 3)."""
	s = _stare["sesiune"]
	if s is None or not _stare["tuner"]:
		return {"result": False, "message": _t("Nu e nevoie de repornirea interfeței acum.")}
	try:
		from Screens.Standby import TryQuitMainloop
	except Exception as e:
		_jurnal("repornirea interfetei: %r" % (e,))
		return {"result": False, "message": _t("Interfața nu este gata pentru repornire.")}

	def acum():
		try:
			s.open(TryQuitMainloop, 3)
		except Exception as e:
			_jurnal("repornirea interfetei: %r" % (e,))
	# after REPORNIRE_DUPA_MS, so the web page request response leaves before the interface shuts down
	_intarzie(REPORNIRE_DUPA_MS, acum)
	return {"result": True, "message": _t("Interfața repornește; tunerul apare în Setări tuner.")}


# ---------------------------------------------------------------- web page

def stareWeb():
	"""For /api/network ("USB Adapters" card in /network): what is currently installing and latest messages."""
	lucru = _stare["lucrare"]
	return {
		"lucru": _seInstaleaza(lucru["nume"]) if lucru else "",
		"coada": [x["nume"] for x in _coada if x is not lucru],
		"ultimele": [dict(x) for x in _ultimele],
		"harta": bool(harta()),
		# A USB tuner plugged in on the fly waits for interface restart (button in card).
		"repornire": _stare["tuner"] or "",
	}


def _reseteaza():
	"""For testing only: module status as at boot."""
	global _usb_generatie, _usb_citire, _usb_inchis, _usb_iesire
	_usb_generatie, _usb_citire, _usb_inchis, _usb_iesire = 0, False, False, None
	_harta[0] = None
	_index[0] = None
	_aliasuri[0] = None
	_pornite.clear()
	_asteapta.clear()
	del _coada[:]
	_rezultat.clear()
	del _ultimele[:]
	_stare.update(sesiune=None, pornit=False, ceas=None, lucrare=None, liste=False, esecuri_liste=0, masina=None, ceasuri=[],
		forteaza=False, tuner=None, stick=None)
