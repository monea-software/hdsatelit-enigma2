# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsScanareUltima.py - result of the last service scan: which transponders were attempted (with or without signal) and ALL
# services read from SDT on them, old and new. It is provided by the web interface GET /api/scan-latest route
# (Plugins/Extensions/HdsWebControl/scanare_web.py).
#
# Why: lamedb also keeps services that are no longer broadcast, so one cannot see what a scan found from it. The kernel
# (eDVBScan, via eComponentScan.getFoundServices and getScannedTransponders) keeps the complete list of the current scan;
# Components/ServiceScan.py copies it here at the end of each pass and at shutdown. The channel list and lamedb are not
# touched here.
#
# Who passes through here: any scan opened in Screens/ServiceScan.py (by satellite, manual, by operator, multi-satellite,
# cable, terrestrial, from remote control or from web via /api/scan-start). Detailed scan (channel by channel,
# Components/HdsCulegereTotala.py) and DAB+ / DVB-T2 satellite scan do not read the SDT through the kernel, so they do
# not change the result here.
#
# Recording format:
#   - a new scan replaces the previous recording even from boot ("status": "in_curs"); after each finished
#     pass its transponders and services are added; at the end "status": "finished" (or "stopped", if it
#     closed before the end, with what had been read until then);
#   - "type" comes from the scan list ("hds_fel", put by HD Satelit screens and web: "satellite/automatic"); without it,
#     reception type ("satellite", "cable", "terrestrial");
#   - times are local, ISO, without timezone ("2026-01-31T21:05:09"), according to the receiver clock.
#
# Network (from NIT table, only for scans with network search: cable by operator, automatic and full band; satellite
# and terrestrial with network search enabled): the keys below appear ONLY when they have a value, so old keys and the
# response of a kernel without NIT remain exactly as before.
#   - in "transponders": "tsid", "onid" (from SDT, as in "tp"; for transponders without signal, from NIT), "nid"
#     (network ID from NIT read on that transponder), "mod" for cable ("QAM64", "QAM256", "auto"...);
#   - in "services": "lcn" and "lcn_vizibil" (logical channel number from NIT, after sid, tsid and onid);
#     "lcn_vizibil" is missing when the chosen descriptor has no visibility sign (0x86 under PDS 0x1A0);
#   - "networks": [{"nid", "name", "pds": [private_data_specifier], "multiplexes": [{"tsid", "onid", "system",
#     "f_khz", ...}], "lcn": [{"tsid", "onid", "sid", "lcn", "visible", "tag", "pds"}], "private": [{"tag", "pds", "hex"}]}]:
#     everything the network announced, including untuned frequencies (lib/dvb/hdsretea.h). In "lcn", "visible" is
#     missing likewise, for rows in 0x86; a 0x86 read as numbers no longer appears in "private".
#
# "pozitii_fara_tv" (key appears only for a multi-position scan, when one yielded no TV channels): [{"pos", "radio",
# "caught", "attempted"}], same positions as the row at the end of the scan on the screen.
#
# Storage: in memory and in /tmp/hds-scanare-ultima.json (RAM): remains after an interface restart (the watchdog restarts
# it sometimes at night, between a scan and its reading), disappears on receiver reboot and does not write to flash memory
# (after a full satellite scan the file has hundreds of KB). The ready-made response (bytes) is kept, so the route does not
# rebuild the JSON for every request on the enigma2 thread. Written to .nou and then os.replace.
# On import, nothing from enigma is touched.
import json
import os
import time

FISIER = "/tmp/hds-scanare-ultima.json"
SERVICII_MEMORATE = 12000

SISTEM_SATELIT, SISTEM_CABLU, SISTEM_TERESTRU = 0, 1, 2      # iDVBFrontend.feSatellite / feCable / feTerrestrial
POLARIZARI = {0: "H", 1: "V", 2: "L", 3: "R"}                 # eDVBFrontendParametersSatellite.Polarisation_*
SCAN_ONLY_FREE = 64                                            # eComponentScan.scanOnlyFree
SISTEM_ATSC = 3                                              # iDVBFrontend.feATSC (ATS0312A, USB ATSC tuners)
SISTEME = {SISTEM_SATELIT: "satelit", SISTEM_CABLU: "cablu", SISTEM_TERESTRU: "terestru", SISTEM_ATSC: "atsc"}
# cable modulation in kernel (eDVBFrontendParametersCable.Modulation_*); in NIT descriptor 0 = undefined
MOD_CABLU = {0: "auto", 1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256"}
MOD_SATELIT = {0: "auto", 1: "QPSK", 2: "8PSK", 3: "16QAM"}  # modulation_type from descriptor 0x43
# FEC_inner from delivery descriptors (EN 300 468, tables 35 and 39); 15 = no convolutional coding
FEC = {1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10", 15: "fara"}
# when same service has multiple numbers: HD simulcast (0x88), NorDig v2 (0x87), 0x83, then 0x86 (PDS 0x1A0)
PRIORITATE_LCN = {0x88: 0, 0x87: 1, 0x83: 2, 0x86: 3}
TIPURI_TV = frozenset((1, 17, 22, 25, 31, 32, 134, 195))       # as service_types_tv from Screens/ChannelSelection.py
TIPURI_RADIO = frozenset((2, 10))                              # as service_types_radio

_STARE = {"octeti": None, "citit_fisier": False}


def _jurnal(text):
	print("[HdsScanareUltima] %s" % text)


def ora(secunde=None):
	"""Local ISO time, to the second, no timezone: 2026-01-31T21:05:09."""
	return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() if secunde is None else secunde))


def _int(v, implicit=0):
	try:
		return int(v)
	except (TypeError, ValueError):
		return implicit


def transponder(t):
	"""A row from getScannedTransponders (kernel) -> route format:
	{"tp": "ns:tsid:onid" | None, "pos": orbital position | None, "f_khz", "pol": "H"/"V"/"L"/"R" | None,
	"sr": thousand symbols per second | None, "signal": tuned or not}. Frequency: satellite and cable come in kHz,
	terrestrial in Hz. "tp" missing (None) when transponder yielded no tables (no signal or no PAT/SDT).
	Kernel with NIT gives four more fields (tsid and onid from NIT, nid, cable modulation): of them "tsid", "onid",
	"nid" and "mod", only when known."""
	t = tuple(t)
	sistem, poz, frecventa, pol, sr, acordat, are_id, ns, tsid, onid = t[:10]
	sistem = _int(sistem, -1)
	frecventa = _int(frecventa)
	rez = {"tp": ("%x:%x:%x" % (_int(ns) & 0xFFFFFFFF, _int(tsid), _int(onid))) if are_id else None,
		"poz": None, "f_khz": frecventa, "pol": None, "sr": None, "semnal": bool(acordat)}
	if sistem == SISTEM_SATELIT:
		rez.update(poz=_int(poz), pol=POLARIZARI.get(_int(pol, -1)), sr=_int(sr) // 1000)
		if len(t) >= 15 and _int(t[14], -1) in (0, 1):
			rez['sistem_sat'] = _int(t[14], -1)
	elif sistem == SISTEM_CABLU:
		rez["sr"] = _int(sr) // 1000
	elif sistem in (SISTEM_TERESTRU, SISTEM_ATSC):
		# terrestrial and ATSC come in Hz
		rez["f_khz"] = frecventa // 1000
	if len(t) >= 14:
		nit_tsid, nit_onid, nid, mod = (_int(x, -1) for x in t[10:14])
		if are_id:
			rez.update(tsid=_int(tsid), onid=_int(onid))
		elif nit_tsid >= 0 and nit_onid >= 0:
			rez.update(tsid=nit_tsid, onid=nit_onid)
		if nid >= 0:
			rez["nid"] = nid
		if sistem == SISTEM_CABLU and mod in MOD_CABLU:
			rez["mod"] = MOD_CABLU[mod]
	return rez


def serviciu(s):
	"""A row from getFoundServices (kernel) -> (from SDT?, route format: {"key": "sid:ns:tsid:onid", "type":
	type from SDT, "name", "provider", "caid": [CAIDs from SDT CA identifier descriptor, no duplicates,
	ascending order]})."""
	sid, ns, tsid, onid, tip, nume, furnizor, caid, din_sdt = tuple(s)[:9]
	caiduri = sorted(set(_int(c) for c in (caid or [])))
	return bool(din_sdt), {"cheie": "%x:%x:%x:%x" % (_int(sid), _int(ns) & 0xFFFFFFFF, _int(tsid), _int(onid)),
		"tip": _int(tip), "nume": nume if isinstance(nume, str) else str(nume or ""),
		"furnizor": furnizor if isinstance(furnizor, str) else str(furnizor or ""), "caid": caiduri}


def _mux(m):
	"""A multiplex announced in NIT (kernel: tsid, onid, system, kHz, thousand symbols, modulation, fec, position,
	polarization, S2) -> {"tsid", "onid", "system": "cable" | "satellite" | "terrestrial", "f_khz", and by system: "sr",
	"mod", "fec", for satellite and "pos", "pol", "s2"}."""
	tsid, onid, sistem, f_khz, sr, mod, fec, poz, pol, s2 = (_int(x, -1) for x in tuple(m)[:10])
	rez = {"tsid": tsid, "onid": onid, "sistem": SISTEME.get(sistem, "necunoscut"), "f_khz": f_khz}
	if sistem == SISTEM_CABLU:
		rez["sr"] = sr
		if mod in MOD_CABLU and mod:
			rez["mod"] = MOD_CABLU[mod]
	elif sistem == SISTEM_SATELIT:
		rez.update(sr=sr, poz=poz, pol=POLARIZARI.get(pol), s2=s2 == 1)
		if mod in MOD_SATELIT:
			rez["mod"] = MOD_SATELIT[mod]
	if sistem in (SISTEM_CABLU, SISTEM_SATELIT) and fec in FEC:
		rez["fec"] = FEC[fec]
	return rez


def _lcn(n):
	"""A logical number from NIT (tsid, onid, sid, number, visible, tag, pds, list) -> dictionary; "list" (0x87)
	only when it exists. visible: 1 / 0 (or True / False), -1 when descriptor has no flag (0x86): then "visible"
	is missing, no invented value is set."""
	t = tuple(n)
	tsid, onid, sid, numar = (_int(x) for x in t[:4])
	vizibil = _int(t[4], -1)
	rez = {"tsid": tsid, "onid": onid, "sid": sid, "lcn": numar}
	if vizibil >= 0:
		rez["vizibil"] = vizibil != 0
	rez.update(tag=_int(t[5]), pds=_int(t[6]))
	if _int(t[7], -1) >= 0:
		rez["lista"] = _int(t[7])
	return rez


def _privat(b):
	"""A private descriptor kept raw (tsid, onid, tag, pds, bytes) -> {"tag", "pds", "hex"}, with "tsid" and "onid"
	when from multiplex loop (without them: from network loop)."""
	tsid, onid, tag, pds, octeti = tuple(b)[:5]
	if isinstance(octeti, str):
		octeti = octeti.encode("latin-1", "replace")
	rez = {"tag": _int(tag), "pds": _int(pds), "hex": bytes(bytearray(octeti or b"")).hex()}
	if _int(tsid, -1) >= 0:
		rez = dict(tsid=_int(tsid), onid=_int(onid), **rez)
	return rez


def retea(r):
	"""A network from getNetworks (kernel) -> {"nid", "name", "pds", "multiplexes", "lcn", "private"} (+ "truncated": true
	when kernel left something over the limit)."""
	nid, nume, pds, muxuri, numere, privati, trunchiat = tuple(r)[:7]
	rez = {"nid": _int(nid), "nume": nume if isinstance(nume, str) else str(nume or ""),
		"pds": sorted(set(_int(x) for x in (pds or []))), "multiplexuri": [], "lcn": [], "privati": []}
	for cheie, lista, functie in (("multiplexuri", muxuri, _mux), ("lcn", numere, _lcn), ("privati", privati, _privat)):
		for x in lista or []:
			try:
				rez[cheie].append(functie(x))
			except Exception as e:
				_jurnal("%s: rand sarit: %r" % (cheie, e))
	if trunchiat:
		rez["trunchiat"] = True
	return rez


def _unesteRetele(liste):
	"""Networks of all passes, merged by nid (two tuners can read the same network), no duplicate rows."""
	rez, dupa_nid = [], {}
	for lista in liste:
		for r in lista:
			tinta = dupa_nid.get(r["nid"])
			if tinta is None:
				tinta = {"nid": r["nid"], "nume": r["nume"], "pds": [], "multiplexuri": [], "lcn": [], "privati": []}
				dupa_nid[r["nid"]] = tinta
				tinta["_vazute"] = set()
				rez.append(tinta)
			if not tinta["nume"] and r["nume"]:
				tinta["nume"] = r["nume"]
			tinta["pds"] = sorted(set(tinta["pds"]) | set(r["pds"]))
			for cheie in ("multiplexuri", "lcn", "privati"):
				for x in r.get(cheie, []):
					semn = (cheie,) + tuple(sorted(x.items()))
					if semn not in tinta["_vazute"]:
						tinta["_vazute"].add(semn)
						tinta[cheie].append(x)
			if r.get("trunchiat"):
				tinta["trunchiat"] = True
	for r in rez:
		del r["_vazute"]
	return rez


def _numere(retele):
	"""(sid, tsid, onid) -> (number, visible or None): number chosen after PRIORITATE_LCN, in case of a tie the first one
	read; None when the chosen descriptor has no visibility sign."""
	ales = {}
	for r in retele:
		for n in r["lcn"]:
			cheie = (n["sid"], n["tsid"], n["onid"])
			rang = PRIORITATE_LCN.get(n["tag"], 9)
			if cheie not in ales or rang < ales[cheie][0]:
				ales[cheie] = (rang, n["lcn"], n.get("vizibil"))
	return dict((k, (v[1], v[2])) for k, v in ales.items())


def _pozitii(lista_scanare, rulate):
	"""Orbital positions of started passes, in their order; "cable" and "terrestrial" for the others."""
	pozitii = []
	for trecere in (lista_scanare or [])[:max(1, rulate)]:
		for tp in trecere.get("transponders") or []:
			fel = type(tp).__name__
			if fel.endswith("Satellite"):
				p = _int(getattr(tp, "orbital_position", None), None)
			elif fel.endswith("Cable"):
				p = "cablu"
			elif fel.endswith("Terrestrial"):
				p = "terestru"
			elif fel.endswith("ATSC"):
				p = "atsc"
			else:
				continue
			if p is not None and p not in pozitii:
				pozitii.append(p)
	return pozitii


def pozitii_fara_tv(corp):
	"""From body(): [(position, radio stations, transponders caught, transponders attempted)] for positions searched without
	any TV channel, in order of search; [] for a single-position scan (summary already says it). A position without TV
	does not appear in user's TV list (list shows a position only with a service passing its filter)."""
	incercate, prinse, tv, radio = {}, {}, set(), {}
	for t in corp.get("transpondere", []):
		poz = t.get("poz")
		if poz is not None:
			poz %= 3600
			incercate[poz] = incercate.get(poz, 0) + 1
			if t.get("semnal"):
				prinse[poz] = prinse.get(poz, 0) + 1
	if len(incercate) < 2:
		return []
	for s in corp.get("servicii", []):
		poz = int(s["cheie"].split(":")[1], 16) >> 16
		if s["tip"] in TIPURI_TV:
			tv.add(poz)
		elif s["tip"] in TIPURI_RADIO:
			radio[poz] = radio.get(poz, 0) + 1
	return [(p, radio.get(p, 0), prinse.get(p, 0), n) for p, n in incercate.items() if p not in tv]


def _felDin(lista_scanare):
	"""Scan type: "hds_fel" from the list (screens and web put it), otherwise reception type."""
	for trecere in lista_scanare or []:
		fel = trecere.get("hds_fel")
		if fel:
			return str(fel)
	feluri = []
	for p in _pozitii(lista_scanare, len(lista_scanare or [])):
		f = p if isinstance(p, str) else "satelit"
		if f not in feluri:
			feluri.append(f)
	return "+".join(feluri) or "necunoscut"


class Scanare(object):
	"""Recording of a scan (a ServiceScan window), with all its passes."""

	def __init__(self, lista_scanare, acum=None):
		self.lista = list(lista_scanare or [])
		self.inceput = ora(acum)
		self.sfarsit = None
		self.stare = "in_curs"
		self.treceri = {}            # pass number -> (transponders, services, error, networks)
		self.rulate = 1
		self._serviciiPregatite = {}

	def trecere(self, numar, transpondere, servicii, eroare=None, retele=None):
		"""What the `numar` pass read (kernel rows). A resumed pass (window hidden and shown again) replaces
		its rows, does not duplicate them. `retele`: getNetworks, None at a kernel without it."""
		self.treceri[numar] = (list(transpondere or []), list(servicii or []), eroare, list(retele or []))
		self._serviciiPregatite.pop(numar, None)
		self.rulate = max(self.rulate, numar + 1)

	def corp(self):
		transpondere, servicii, vazute, erori, retele = [], [], set(), [], []
		for numar in sorted(self.treceri):
			tps, svs, eroare, rts = self.treceri[numar]
			lista = []
			for r in rts:
				try:
					lista.append(retea(r))
				except Exception as e:
					_jurnal("retea sarita: %r" % (e,))
			retele.append(lista)
			for t in tps:
				try:
					transpondere.append(transponder(t))
				except Exception as e:
					_jurnal("transponder sarit: %r" % (e,))
			memorate = self._serviciiPregatite.get(numar)
			if memorate is None or memorate[0] is not svs:
				pregatite = []
				for s in svs:
					try:
						pregatite.append(serviciu(s))
					except Exception as e:
						_jurnal("serviciu sarit: %r" % (e,))
				# Limit is on the entire scan, not on each position.
				if len(pregatite) + sum(len(v[1]) for v in self._serviciiPregatite.values()) <= SERVICII_MEMORATE:
					self._serviciiPregatite[numar] = (svs, pregatite)
			else:
				pregatite = memorate[1]
			for din_sdt, date in pregatite:
				rand = dict(date)
				rand["caid"] = list(date["caid"])
				if din_sdt and rand["cheie"] not in vazute:
					vazute.add(rand["cheie"])
					servicii.append(rand)
			if eroare:
				erori.append(eroare)
		retele = _unesteRetele(retele)
		if retele:
			numere = _numere(retele)
			for rand in servicii:
				try:
					sid, _ns, tsid, onid = (int(x, 16) for x in rand["cheie"].split(":"))
				except ValueError:
					continue
				gasit = numere.get((sid, tsid, onid))
				if gasit is not None:
					rand["lcn"] = gasit[0]
					if gasit[1] is not None:
						rand["lcn_vizibil"] = gasit[1]
		doar_libere = any(_int(x.get("flags")) & SCAN_ONLY_FREE for x in self.lista)
		rez = {"result": True, "inceput": self.inceput, "sfarsit": self.sfarsit, "stare": self.stare,
			"fel": _felDin(self.lista), "pozitii": _pozitii(self.lista, self.rulate), "doar_libere": doar_libere,
			"eroare": "; ".join(erori) or None, "transpondere": transpondere, "servicii": servicii}
		if retele:
			rez["retele"] = retele
		fara_tv = pozitii_fara_tv(rez)
		if fara_tv:
			rez["pozitii_fara_tv"] = [{"poz": p, "radio": r, "prinse": c, "incercate": n} for p, r, c, n in fara_tv]
		return rez

	def publica(self, stare=None, acum=None):
		"""Replaces the last scan with this one (memory and /tmp). `stare` "finished" or "stopped" ends it."""
		if stare is not None and stare != "in_curs":
			self.stare = stare
			self.sfarsit = ora(acum)
		corp = self.corp()
		octeti = json.dumps(corp, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
		_STARE["octeti"] = octeti
		_STARE["citit_fisier"] = True        # memory is newer than any remaining file
		_scrie(octeti)
		return corp


def _scrie(octeti):
	nou = FISIER + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(octeti)
		os.replace(nou, FISIER)
	except Exception as e:
		_jurnal("nu am putut scrie %s: %r" % (FISIER, e))


def incepe(lista_scanare, acum=None):
	"""New scan: its record takes the place of the previous one from the start."""
	s = Scanare(lista_scanare, acum)
	s.publica()
	return s


def raspuns():
	"""JSON bytes for route, or None when no scan since receiver boot. After interface
	restart, last scan is read once from /tmp."""
	if _STARE["octeti"] is None and not _STARE["citit_fisier"]:
		_STARE["citit_fisier"] = True
		try:
			with open(FISIER, "rb") as f:
				octeti = f.read()
			if json.loads(octeti.decode("utf-8")).get("result") is True:
				_STARE["octeti"] = octeti
		except (IOError, OSError, ValueError) as e:
			if not isinstance(e, (IOError, OSError)) or getattr(e, "errno", None) != 2:
				_jurnal("%s nu se poate citi: %r" % (FISIER, e))
	return _STARE["octeti"]


def ultima():
	"""Last scan as dictionary (for tests and other modules), or None."""
	octeti = raspuns()
	return json.loads(octeti.decode("utf-8")) if octeti else None
