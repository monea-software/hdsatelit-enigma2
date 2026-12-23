# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMabrSetari: DVB-MABR (IP multicast) settings and SAP session search, in a single place for the TV screen
# (Screens/HdsDvbMABR.py, Menu > Settings > Internet Sources > DVB-MABR) and for the /mabr web page
# (HdsWebControl/internet_web.py).
#
# Settings stay in /etc/enigma2/hdsmabr.conf: active, autodiscover (SAP/SD&S discovery), interface (no row on
# screen; it is kept) and a group = address:port row for each multicast group added manually. STATUS,
# honestly: the entry is marked as in progress in the menu. No part of the receiver reads hdsmabr.conf yet, and the
# SAP listening module (Plugins.SystemPlugins.HdsComun.dvb_nit_ip) is not in the image: the search says so.
#
# The file imports nothing from enigma2 upon loading.

import os
import threading
import time

CALE_CONFIG = "/etc/enigma2/hdsmabr.conf"
MAX_GRUPURI = 64
SECUNDE_CAUTARE = 5.0

_CAUTARE = {"in_curs": False, "rezultat": None, "ora": 0}


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect; text is translated at usage with _()"""
	return text


# SAP listening module is not in the image (see above): what the search says, on TV and web page /mabr
TEXT_FARA_CAUTARE = N_("Căutarea grupurilor anunțate în rețea nu e încă în acest software. Grupurile se adaugă de mână.")


def implicit():
	return {"activ": "da", "autodiscover": "da", "interfata": "", "grupuri": []}


def citeste(cale=None):
	config = implicit()
	cale = cale or CALE_CONFIG
	if not os.path.exists(cale):
		return config
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			for linie in f:
				linie = linie.strip()
				if not linie or linie.startswith("#") or "=" not in linie:
					continue
				cheie, val = linie.split("=", 1)
				cheie, val = cheie.strip().lower(), val.strip()
				if cheie in ("activ", "autodiscover"):
					config[cheie] = val.lower()
				elif cheie == "interfata":
					config["interfata"] = val
				elif cheie == "grup" and ":" in val:
					parti = val.split(":")
					if len(parti) == 2:
						try:
							config["grupuri"].append((parti[0].strip(), int(parti[1].strip())))
						except ValueError:
							pass
	except (IOError, OSError) as eroare:
		print("[HdsMabrSetari] citirea %s: %s" % (cale, eroare))
	return config


def scrie(config, cale=None):
	"""-> True if written (via a .new file and a rename)."""
	cale = cale or CALE_CONFIG
	linii = [
		"# Configurare HdsDvbMABR: DVB-MABR IP Multicast HDSatelit",
		"activ = %s" % config.get("activ", "da"),
		"autodiscover = %s" % config.get("autodiscover", "da"),
		"interfata = %s" % config.get("interfata", ""),
	]
	for adresa, port in config.get("grupuri", []):
		linii.append("grup = %s:%d" % (adresa, port))
	nou = cale + ".nou"
	try:
		with open(nou, "w", encoding="utf-8") as f:
			f.write("\n".join(linii) + "\n")
		os.replace(nou, cale)
		return True
	except (IOError, OSError) as eroare:
		print("[HdsMabrSetari] scrierea %s: %s" % (cale, eroare))
		try:
			os.unlink(nou)
		except OSError:
			pass
		return False


def pornit(config, cheie):
	"""active / autodiscover as true or false (yes, 1)."""
	return str(config.get(cheie, "da")).lower() in ("da", "yes", "1", "true")


def textStare(config):
	"""Top row of the TV screen."""
	return _("DVB-MABR: %s | Autodiscover SAP: %s | Grupuri manuale: %d") % (
		_("ACTIV") if pornit(config, "activ") else _("INACTIV"),
		_("DA") if pornit(config, "autodiscover") else _("NU"),
		len(config.get("grupuri", [])))


def comuta(config, cheie):
	"""OK or Yellow on "DVB-MABR active" and "Autodiscover SAP/SD&S" rows. -> False for other keys."""
	if cheie not in ("activ", "autodiscover"):
		return False
	config[cheie] = "nu" if pornit(config, cheie) else "da"
	return True


def textGrup(adresa, port):
	return "udp://@%s:%d" % (adresa, port)


def adaugaGrup(config, text):
	"""Row "+ Add manual group": address:port text, with same checks and messages as on TV. ->
	(success, message)."""
	text = (text or "").strip()
	if ":" not in text:
		return False, _("Format invalid: trebuie adresa:port (ex. 239.1.1.1:9000).")
	adresa, _sep, port_txt = text.rpartition(":")
	adresa = adresa.strip()
	try:
		port = int(port_txt.strip())
	except ValueError:
		return False, _("Port invalid: %s") % port_txt[:20]
	if not (0 < port <= 65535):
		return False, _("Port în afara intervalului 1-65535.")
	parti_ip = adresa.split(".")
	if len(parti_ip) != 4 or not all(p.isdigit() and len(p) <= 3 and 0 <= int(p) <= 255 for p in parti_ip):
		return False, _("Adresa IP invalidă: %s") % adresa[:40]
	adresa = ".".join(str(int(p)) for p in parti_ip)
	if not (224 <= int(parti_ip[0]) <= 239):
		return False, _("Adresa %s nu e multicast (224.0.0.0 - 239.255.255.255).") % adresa
	grupuri = config.setdefault("grupuri", [])
	if (adresa, port) in grupuri:
		return False, _("Grupul udp://@%s:%d e deja în listă.") % (adresa, port)
	if len(grupuri) >= MAX_GRUPURI:
		return False, _("Sunt prea multe grupuri. Șterge unul înainte.")
	grupuri.append((adresa, port))
	return True, _("Adăugat: udp://@%s:%d") % (adresa, port)


def stergeGrup(config, index):
	"""OK on a group: removes it. -> (address, port) removed or None."""
	grupuri = config.get("grupuri", [])
	if 0 <= index < len(grupuri):
		return grupuri.pop(index)
	return None


# ------------------------------------------------------------------ SAP session search.
# Search result: {"sessions": [{"address", "port", "name"}], "error": ""}; the screen and page write it in their own
# way (on TV the first 3 sessions, on web all), with the same message when there is no session or an error occurs.
def cautaSesiuni(interfata, asculta=None):
	"""The actual search (takes SECUNDE_CAUTARE); runs on a separate thread."""
	try:
		if asculta is None:
			from Plugins.SystemPlugins.HdsComun import dvb_nit_ip
			asculta = dvb_nit_ip.asculta_sap
		sesiuni = asculta(interfata=interfata, timeout=SECUNDE_CAUTARE) or []
		return {"sesiuni": [{"adresa": str(s.adresa_multicast), "port": int(s.port), "nume": str(s.nume or "")}
			for s in sesiuni], "eroare": ""}
	except ImportError:
		# 0.6.2: human text (before the module name, "dvb_nit_ip"); same on TV and web (mesajCautare)
		return {"sesiuni": [], "eroare": _(TEXT_FARA_CAUTARE)}
	except Exception as eroare:
		return {"sesiuni": [], "eroare": _("Eroare căutare: %s") % eroare}


def mesajCautare(rezultat):
	"""Message of a search without sessions (error or "no session"); "" when there are sessions."""
	if rezultat.get("eroare"):
		return rezultat["eroare"]
	if not rezultat.get("sesiuni"):
		return _("Nicio sesiune MABR descoperită în rețea.")
	return ""


def stareCautare():
	return dict(_CAUTARE)


def cauta(interfata, la_gata=None, asculta=None, pe_fir=True):
	"""Blue (Search SAP): search on a separate thread; `la_gata(rezultat)` comes on thread enigma2
	(reactor.callFromThread). -> False if a search is already in progress."""
	acum = time.time()
	# a search "in progress" for more than 60 s no longer responds (takes SECUNDE_CAUTARE): does not stop
	if _CAUTARE["in_curs"] and acum - _CAUTARE["ora"] < 60:
		return False
	_CAUTARE.update(in_curs=True, rezultat=None, ora=acum)

	def _gata(rezultat):
		_CAUTARE.update(in_curs=False, rezultat=rezultat)
		if la_gata is not None:
			la_gata(rezultat)

	def _fir():
		rezultat = cautaSesiuni(interfata, asculta)
		try:
			from twisted.internet import reactor
			reactor.callFromThread(_gata, rezultat)
		except ImportError:
			_gata(rezultat)

	if pe_fir:
		threading.Thread(target=_fir, name="HdsMabr-sap", daemon=True).start()
	else:
		_fir()
	return True
