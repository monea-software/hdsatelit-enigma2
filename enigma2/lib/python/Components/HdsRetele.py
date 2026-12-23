# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRetele.py - networks read during scan from NIT table, kept on the receiver: network name, announced frequencies,
# and channel numbers given by the operator. Used by screens, not just the result for programmers
# (/api/scan-latest, Components/HdsScanareUltima.py, which keeps only the last scan and only in /tmp):
#   - end of scan (Components/ServiceScan.py): network found, how many frequencies it announces, how many channels have a number;
#   - channel list (Screens/ChannelSelection.py): network list in operator number order, with its number next to
#     the channel, and remote control digits lead to it; user lists (bouquets.tv, userbouquet.*) are not touched;
#   - info bar and channel info (Components/Converter/HdsInfo.py, Components/HdsInformatiiCanal.py):
#     network name and operator number;
#   - web interface (scan result, channel list, channel info).
#
# The FILE file is written at the end of a finished scan that read the NIT (cable by operator, automatic, full band and,
# for info only, on a frequency; satellite and terrestrial with network search). A new scan of the same network
# (same reception type, same network ID and, for satellite, same position) updates it; other networks remain. A
# scan with network search (complete) replaces the network; one without (cable on a frequency, NIT read for info only)
# saw only the chosen multiplex and MERGES with what was there (_merge): nothing is lost, names and numbers come from the
# new NIT, channels of the scanned multiplex from the new scan. Written to .new, fsync, then os.replace: after a power
# failure, either the old or the new file remains, never a half-written one. ASCII only (on the receiver, Python runs
# with ASCII locale). A corrupted file is read as empty and rewritten on the next scan (data comes anytime from
# the signal); one that cannot be read for another reason is not overwritten. Format: {"v": 1, "networks": [{
# "key":
#   "cable:53" | "terrestrial:N"
#     | "satellite:<position>:<nid>", "system": "cable" | "terrestrial" | "satellite", "nid": network ID, "pos":
#     orbital position in tenths (satellite) or null, "name": name from NIT, "updated": scan time (local,
#     ISO), "pds": [private_data_specifier], "numbers": how many numbers the network announced, "fara_canal":
#     how many numbers did not have the channel in the scan,
#     "multiplexes": [{"tsid", "onid", "f_khz", ...}] (announced frequencies, as in /api/scan-latest),
#     "channels": [{"lcn", "key": "sid:ns:tsid:onid" (hex), "name", "type"(, "hidden": true)}] (in number order), "fara_numar":
#     [{"key", "name", "type"}] (network channels without a number; only when the network has numbers)}]} The
# network list in the channel list is rooted in a kernel request with a network sign (cale_lista,
# retea_din_cale): the kernel can read it anytime (location channels, by name), and the channel list fills it in number
# order. Nothing
# from enigma is touched during import.
import json
import os
import re
import time

FISIER = "/etc/enigma2/hds-retele.json"
V = 1
MAX_RETELE = 32            # oldest go first
MAX_CANALE = 4096          # on network, numbered and without number
MAX_MULTIPLEXURI = 512
MAX_OCTETI = 4 * 1024 * 1024
VERIFICARE_S = 2.0         # how often cache reading looks at the file (bar requests it on every change)

POZ_CABLU, POZ_TERESTRU = 0xFFFF, 0xEEEE
TIPURI_TV = (1, 17, 22, 25, 31, 32, 134, 195)     # as service_types_tv from Screens/ChannelSelection.py
TIPURI_RADIO = (2, 10)
SEMN = "hdsretea"                                 # network sign in list path (whole word, letters and digits only)

# generation: increments on every read of a changed file (network list compared to the one at load, generation())
_CACHE = {"cale": None, "semn": None, "date": None, "verificat": 0.0, "index": None, "eroare": False, "generatie": 0}


def _jurnal(text):
	print("[HdsRetele] %s" % text)


def _int(v, implicit=0):
	try:
		return int(v)
	except (TypeError, ValueError):
		return implicit


def _monoton():
	return getattr(time, "monotonic", time.time)()


def ora(secunde=None):
	return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() if secunde is None else secunde))


def loc_din_ns(ns):
	"""DVB namespace location: "cable", "terrestrial" or orbital position in tenths (0..3599), as in the kernel."""
	sus = (_int(ns) & 0xFFFFFFFF) >> 16
	if sus == POZ_CABLU:
		return "cablu"
	if sus == POZ_TERESTRU:
		return "terestru"
	return sus % 3600


def sistem_din_loc(loc):
	return loc if loc in ("cablu", "terestru") else "satelit"


def parti_cheie(cheie):
	"""Service key ("sid:ns:tsid:onid", hex) -> (sid, ns, tsid, onid), or None."""
	try:
		sid, ns, tsid, onid = (int(x, 16) for x in str(cheie).split(":"))
	except (ValueError, TypeError):
		return None
	return sid, ns & 0xFFFFFFFF, tsid, onid


def din_ref(ref):
	"""DVB reference (text "1:0:type:sid:tsid:onid:ns:..." or eServiceReference) -> (sid, ns, tsid, onid), or None
	(stream, folder, marker)."""
	if ref is None:
		return None
	text = ref if isinstance(ref, str) else None
	if text is None:
		try:
			text = ref.toString()
		except Exception:
			return None
	parti = text.split(":")
	if len(parti) < 10 or (len(parti) > 10 and parti[10]):
		return None
	try:
		if int(parti[0]) != 1 or int(parti[1] or "0") & 0x47:
			return None
		sid, tsid, onid, ns = (int(p or "0", 16) for p in parti[3:7])
	except ValueError:
		return None
	if not sid:
		return None
	return sid, ns & 0xFFFFFFFF, tsid, onid


def refstr(canal):
	"""Channel reference from file, as in lamedb: "1:0:<type>:<sid>:<tsid>:<onid>:<ns>:0:0:0:"."""
	p = parti_cheie(canal.get("cheie"))
	if p is None:
		return None
	sid, ns, tsid, onid = p
	return "1:0:%X:%X:%X:%X:%X:0:0:0:" % (_int(canal.get("tip"), 1) or 1, sid, tsid, onid, ns)


# ------------------------------------------------------------------ from scan result

def _cheie_retea(sistem, nid, poz):
	if sistem == "satelit":
		return "satelit:%d:%d" % (_int(poz), nid)
	return "%s:%d" % (sistem, nid)


def _locuri_pe_nid(transpondere):
	"""RCZ1412A: {nid: {location: number of transponders}} from scanned transponders, single pass (as in _network_location)."""
	rez = {}
	for t in transpondere:
		if not t.get("tp"):
			continue
		try:
			loc = loc_din_ns(int(t["tp"].split(":")[0], 16))
		except (ValueError, IndexError):
			continue
		numar = rez.setdefault(t.get("nid"), {})
		numar[loc] = numar.get(loc, 0) + 1
	return rez


def _locul_retelei(r, transpondere, pe_nid=None):
	"""Network location: from scanned transponders that read it (nid), otherwise from announced frequencies.
	pe_nid: _locations_by_nid(transponders), already done (din_scanare does it once for all networks)."""
	if pe_nid is not None:
		numar = pe_nid.get(r.get("nid")) or {}
	else:
		numar = {}
		for t in transpondere:
			if t.get("nid") != r.get("nid") or not t.get("tp"):
				continue
			try:
				loc = loc_din_ns(int(t["tp"].split(":")[0], 16))
			except (ValueError, IndexError):
				continue
			numar[loc] = numar.get(loc, 0) + 1
	if numar:
		return sorted(numar.items(), key=lambda x: (-x[1], str(x[0])))[0][0]
	sisteme = {}
	for m in r.get("multiplexuri") or []:
		s = m.get("sistem")
		if s in ("cablu", "terestru"):
			sisteme[s] = sisteme.get(s, 0) + 1
		elif s == "satelit" and m.get("poz") is not None:
			p = _int(m.get("poz"))
			sisteme[p % 3600] = sisteme.get(p % 3600, 0) + 1
	if sisteme:
		return sorted(sisteme.items(), key=lambda x: (-x[1], str(x[0])))[0][0]
	return None


def din_scanare(corp, acum=None):
	"""Result of a scan (format from Components/HdsScanareUltima.py: "networks", "services", "transponders") ->
	networks to keep, in file format. Channels with numbers are services with "lcn" (number chosen by
	HdsScanareUltima after descriptors) that appear in that network's numbers; "lcn_vizibil" false = hidden."""
	if not isinstance(corp, dict):
		return []
	transpondere = [t for t in corp.get("transpondere") or [] if isinstance(t, dict)]
	servicii = [s for s in corp.get("servicii") or [] if isinstance(s, dict)]
	actualizat = corp.get("sfarsit") or ora(acum)
	# RCZ1412A (receiver reports 0.8.0: interface thread busy at end of search, median 6,9 s, up to 27,7 s,
	# 45 of receivers, most often in parti_cheie/<genexpr> and loc_din_ns here): the key of each service and the
	# location of each transponder were unpacked again for EVERY network in the NIT (networks x services; on 19,2E
	# tens of networks and thousands of services), and the function is called twice (summary and update). Now once, grouped
	# by location / nid; service order remains that of the body, so the result is the same.
	try:
		pe_nid = _locuri_pe_nid(transpondere)
	except (TypeError, AttributeError):
		# a transponder with unexpected format: location is searched as before, network by network
		pe_nid = None
	pe_loc = {}
	for s in servicii:
		p = parti_cheie(s.get("cheie"))
		if p is not None:
			pe_loc.setdefault(loc_din_ns(p[1]), []).append((p, s, _int(s.get("lcn"), 0) if "lcn" in s else 0))
	rez = []
	for r in corp.get("retele") or []:
		if not isinstance(r, dict) or r.get("nid") is None:
			continue
		nid = _int(r.get("nid"))
		try:
			loc = _locul_retelei(r, transpondere, pe_nid) if pe_nid is not None else _locul_retelei(r, transpondere)
		except TypeError:
			loc = _locul_retelei(r, transpondere)
		if loc is None:
			continue
		sistem = sistem_din_loc(loc)
		triplete = set()
		for n in r.get("lcn") or []:
			try:
				triplete.add((_int(n["sid"]), _int(n["tsid"]), _int(n["onid"])))
			except (KeyError, TypeError):
				continue
		multiplexuri = []
		tps = set()
		for m in (r.get("multiplexuri") or [])[:MAX_MULTIPLEXURI]:
			if isinstance(m, dict):
				multiplexuri.append(dict(m))
				tps.add((_int(m.get("tsid"), -1), _int(m.get("onid"), -1)))
		canale, fara, gasite = [], [], set()
		for p, s, lcn in pe_loc.get(loc, ()):
			sid, ns, tsid, onid = p
			# row is created only for services entering the network (numbered channel or its multiplex)
			cu_numar = lcn > 0 and (sid, tsid, onid) in triplete
			if not cu_numar and (tsid, onid) not in tps:
				continue
			rand = {"cheie": "%x:%x:%x:%x" % (sid, ns, tsid, onid), "nume": (s.get("nume") or u"").strip(),
				"tip": _int(s.get("tip"))}
			if cu_numar:
				rand = dict(lcn=lcn, **rand)
				if s.get("lcn_vizibil") is False:
					rand["ascuns"] = True
				canale.append(rand)
				gasite.add((sid, tsid, onid))
			else:
				fara.append(rand)
		canale.sort(key=lambda c: (c["lcn"], c["cheie"]))
		fara.sort(key=lambda c: (c["nume"].lower(), c["cheie"]))
		retea = {"cheie": _cheie_retea(sistem, nid, loc), "sistem": sistem, "nid": nid,
			"poz": loc if sistem == "satelit" else None, "nume": (r.get("nume") or u"").strip(),
			"actualizat": actualizat, "pds": sorted(set(_int(x) for x in r.get("pds") or [])),
			"numere": len(triplete), "fara_canal": len(triplete - gasite), "multiplexuri": multiplexuri,
			"canale": canale[:MAX_CANALE], "fara_numar": fara[:max(0, MAX_CANALE - len(canale))] if canale else []}
		if r.get("trunchiat"):
			retea["trunchiat"] = True
		rez.append(retea)
	return rez


# ------------------------------------------------------------------ file

def _citeste_fisier(cale):
	"""-> (data, se_poate_scrie). Missing or corrupted: empty, it is written; other read error: empty, NOT overwritten."""
	try:
		with open(cale, "rb") as f:
			octeti = f.read(MAX_OCTETI + 1)
	except (IOError, OSError) as e:
		if getattr(e, "errno", None) == 2:
			return {"v": V, "retele": []}, True
		_jurnal("%s nu se poate citi: %r" % (cale, e))
		return {"v": V, "retele": []}, False
	if len(octeti) > MAX_OCTETI:
		_jurnal("%s e prea mare, il ignor" % cale)
		return {"v": V, "retele": []}, True
	try:
		date = json.loads(octeti.decode("utf-8"))
	except (ValueError, UnicodeDecodeError, RecursionError) as e:
		_jurnal("%s stricat, il scriu din nou la urmatoarea scanare: %r" % (cale, e))
		return {"v": V, "retele": []}, True
	if not isinstance(date, dict) or not isinstance(date.get("retele"), list):
		return {"v": V, "retele": []}, True
	if _int(date.get("v")) > V:
		_jurnal("%s e scris de o versiune mai noua, nu il schimb" % cale)
		return date, False
	return date, True


def _scrie_fisier(cale, date):
	nou = cale + ".nou"
	try:
		octeti = json.dumps(date, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
		with open(nou, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
		return True
	except Exception as e:
		_jurnal("%s nu s-a putut scrie: %r" % (cale, e))
		try:
			os.remove(nou)
		except OSError:
			pass
		return False


def _scanate(corp):
	"""(tsid, onid) of transponders that gave tables in scan `corp` (have "tp")."""
	rez = set()
	for t in corp.get("transpondere") or []:
		if isinstance(t, dict) and t.get("tp"):
			try:
				_ns, tsid, onid = (int(x, 16) for x in str(t["tp"]).split(":"))
			except ValueError:
				continue
			rez.add((tsid, onid))
	return rez


def _numere_nit(corp, nid):
	"""(sid, tsid, onid) -> (number, visible or None) from the `nid` network NIT of the scan, chosen as for scanned
	services (Components/HdsScanareUltima.py, same descriptor order)."""
	from Components import HdsScanareUltima
	retele = [dict(r, lcn=r.get("lcn") or []) for r in corp.get("retele") or []
		if isinstance(r, dict) and _int(r.get("nid"), -1) == nid]
	return HdsScanareUltima._numere(retele)


def _uneste(vechi, nou, scanate, numere):
	"""Network `nou` (din_scanare, after a scan WITHOUT network search, so only the chosen multiplex) merged with
	`vechi` (same key, from file, e.g., from a previous network search). Nothing that was there is lost:
	  - names, PDSs and announced numbers come from the new NIT (NIT is the same across the network); empty name = the old one;
	  - multiplexes: those from the new NIT, plus old ones missing from it;
	  - channels of multiplexes scanned now (`scanate`, (tsid, onid)) are the new ones (their SDT is up to date); old channels
	    from other multiplexes remain, with the number and hidden sign from the new NIT when the NIT has the service (`numere`),
	    otherwise as they were. A channel that receives a number moves among the numbered ones.
	New channels without service do not appear: rows come only from scanned services (now or before)."""
	rez = dict(nou)
	if not rez.get("nume"):
		rez["nume"] = (vechi.get("nume") or u"").strip()
	rez["pds"] = sorted(set(nou.get("pds") or []) | set(_int(x) for x in vechi.get("pds") or []))
	anuntate = set((_int(m.get("tsid"), -1), _int(m.get("onid"), -1)) for m in nou.get("multiplexuri") or [])
	multiplexuri = list(nou.get("multiplexuri") or [])
	for m in vechi.get("multiplexuri") or []:
		if isinstance(m, dict) and (_int(m.get("tsid"), -1), _int(m.get("onid"), -1)) not in anuntate:
			multiplexuri.append(dict(m))
	rez["multiplexuri"] = multiplexuri[:MAX_MULTIPLEXURI]
	canale, fara = list(nou.get("canale") or []), list(nou.get("fara_numar") or [])
	vazute = set(c.get("cheie") for c in canale + fara)
	for c in (vechi.get("canale") or []) + (vechi.get("fara_numar") or []):
		if not isinstance(c, dict):
			continue
		p = parti_cheie(c.get("cheie"))
		if p is None or (p[2], p[3]) in scanate or c.get("cheie") in vazute:
			continue
		vazute.add(c.get("cheie"))
		rand = {"cheie": c.get("cheie"), "nume": (c.get("nume") or u"").strip(), "tip": _int(c.get("tip"))}
		lcn, ascuns = _int(c.get("lcn"), 0), bool(c.get("ascuns"))
		gasit = numere.get((p[0], p[2], p[3]))
		if gasit is not None and _int(gasit[0]) > 0:
			lcn, ascuns = _int(gasit[0]), gasit[1] is False
		if lcn > 0:
			rand = dict(lcn=lcn, **rand)
			if ascuns:
				rand["ascuns"] = True
			canale.append(rand)
		else:
			fara.append(rand)
	canale.sort(key=lambda c: (c["lcn"], c["cheie"]))
	fara.sort(key=lambda c: (c["nume"].lower(), c["cheie"]))
	rez["canale"] = canale[:MAX_CANALE]
	rez["fara_numar"] = fara[:max(0, MAX_CANALE - len(rez["canale"]))] if rez["canale"] else []
	if numere:
		cu_rand = set()
		for c in rez["canale"]:
			p = parti_cheie(c.get("cheie"))
			if p is not None:
				cu_rand.add((p[0], p[2], p[3]))
		rez["numere"] = len(numere)
		rez["fara_canal"] = len(set(numere) - cu_rand)
	else:
		rez["numere"], rez["fara_canal"] = _int(vechi.get("numere")), _int(vechi.get("fara_canal"))
	return rez


def actualizeaza(corp, cale=None, acum=None, completa=True):
	"""Scan networks `corp` enter the file, other networks remain. `completa` (scan with network search): each
	replaces the network with the same key; otherwise (cable on a frequency, NIT for info only) it merges with
	it (_merge). -> written keys (empty list: no network in scan or file could not be written). Do not discard."""
	try:
		noi = din_scanare(corp, acum)
	except Exception as e:
		_jurnal("retelele scanarii: %r" % (e,))
		return []
	if not noi:
		return []
	cale = cale or FISIER
	date, se_poate = _citeste_fisier(cale)
	if not se_poate:
		return []
	if not completa:
		try:
			dupa_cheie = dict((r.get("cheie"), r) for r in date.get("retele") or [] if isinstance(r, dict))
			scanate = _scanate(corp)
			noi = [_uneste(dupa_cheie[r["cheie"]], r, scanate, _numere_nit(corp, r["nid"]))
				if isinstance(dupa_cheie.get(r["cheie"]), dict) else r for r in noi]
		except Exception as e:
			# an old network with unexpected format: file remains as it was, data comes again at next scan
			_jurnal("unirea cu reteaua de dinainte: %r" % (e,))
			return []
	chei = set(r["cheie"] for r in noi)
	vechi = [r for r in date.get("retele") or [] if isinstance(r, dict) and r.get("cheie") not in chei]
	toate = noi + vechi
	if len(toate) > MAX_RETELE:
		toate = noi + sorted(vechi, key=lambda r: str(r.get("actualizat") or ""), reverse=True)[:max(0, MAX_RETELE - len(noi))]
	toate.sort(key=lambda r: ({"cablu": 0, "terestru": 1}.get(r.get("sistem"), 2), str(r.get("nume") or "").lower(),
		str(r.get("cheie"))))
	date = dict(date, v=V, retele=toate)
	if not _scrie_fisier(cale, date):
		return []
	uita()
	return [r["cheie"] for r in noi]


def uita():
	"""Next read goes to file again (after a write, in probes)."""
	_CACHE.update(cale=None, semn=None, date=None, verificat=0.0, index=None)


def semn_fisier(cale=None):
	"""Current file signature, or None (missing): size, write time and inode time (in ns), inode and disk. A
	file placed over the old one (copied to .new, then mv; os.replace) has a different inode; one written in-place
	has a different inode time, even with the same size and write time set back (cp -p, scp -p, touch -r)."""
	try:
		st = os.stat(cale or FISIER)
	except OSError:
		return None
	return (st.st_size, getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), getattr(st, "st_ctime_ns", 0),
		st.st_ino, st.st_dev)


def citeste(cale=None, acum_la_fisier=False):
	"""File data ({"v", "networks"}), kept in memory; the file is looked at again at most once at
	VERIFICARE_S (semn_fisier), or even now (acum_la_fisier). No file: empty networks."""
	cale = cale or FISIER
	acum = _monoton()
	if (not acum_la_fisier and _CACHE["cale"] == cale and _CACHE["date"] is not None and
			acum - _CACHE["verificat"] < VERIFICARE_S):
		return _CACHE["date"]
	semn = semn_fisier(cale)
	if _CACHE["cale"] != cale or semn != _CACHE["semn"] or _CACHE["date"] is None:
		date = {"v": V, "retele": []}
		if semn is not None:
			date, _scrie = _citeste_fisier(cale)
		_CACHE.update(cale=cale, semn=semn, date=date, index=None, generatie=_CACHE["generatie"] + 1)
	_CACHE["verificat"] = acum
	return _CACHE["date"]


def generatie(cale=None):
	"""Version of data read from file, after the file was checked just now: different number = different file
	from previous read (a new scan, a manually placed file, one deleted). Network list (Screens/ChannelSelection.py,
	hdsReteaLaZi) keeps the one from load: different generation = list is reloaded."""
	citeste(cale, acum_la_fisier=True)
	return _CACHE["generatie"]


def retele(cale=None):
	return [r for r in citeste(cale).get("retele") or [] if isinstance(r, dict)]


def retea(cheie, cale=None):
	for r in retele(cale):
		if r.get("cheie") == cheie:
			return r
	return None


def _index(cale=None):
	"""(service (sid, tsid, onid, location) -> (network, channel), multiplex (tsid, onid, location) -> network), from cache."""
	date = citeste(cale)
	if _CACHE["index"] is not None and _CACHE["index"][0] is date:
		return _CACHE["index"][1], _CACHE["index"][2]
	servicii, muxuri = {}, {}
	for r in date.get("retele") or []:
		if not isinstance(r, dict):
			continue
		loc = r.get("poz") if r.get("sistem") == "satelit" else r.get("sistem")
		for m in r.get("multiplexuri") or []:
			muxuri.setdefault((_int(m.get("tsid"), -1), _int(m.get("onid"), -1), loc), r)
		for c in (r.get("canale") or []) + (r.get("fara_numar") or []):
			p = parti_cheie(c.get("cheie"))
			if p is not None:
				servicii.setdefault((p[0], p[2], p[3], loc_din_ns(p[1])), (r, c))
				muxuri.setdefault((p[2], p[3], loc_din_ns(p[1])), r)
	_CACHE["index"] = (date, servicii, muxuri)
	return servicii, muxuri


def pentru_ref(ref, cale=None):
	"""What is known about channel `ref` (text or eServiceReference): {"network": network name, "nid", "cheie_retea",
	"system", "lcn": operator number or None, "sid", "tsid", "onid", "ns"}, or None (channel outside
	kept networks, stream, folder)."""
	p = din_ref(ref)
	if p is None:
		return None
	sid, ns, tsid, onid = p
	loc = loc_din_ns(ns)
	try:
		servicii, muxuri = _index(cale)
	except Exception as e:
		_jurnal("indexul retelelor: %r" % (e,))
		return None
	gasit = servicii.get((sid, tsid, onid, loc))
	r, canal = gasit if gasit is not None else (muxuri.get((tsid, onid, loc)), None)
	if r is None:
		return None
	lcn = canal.get("lcn") if canal is not None else None
	return {"retea": r.get("nume") or u"", "nid": r.get("nid"), "cheie_retea": r.get("cheie"), "sistem": r.get("sistem"),
		"lcn": lcn if lcn else None, "sid": sid, "tsid": tsid, "onid": onid, "ns": ns}


# ------------------------------------------------------------------ network list (channel list)

def are_lista(r):
	"""The network has its list in the channel list: at least one numbered channel."""
	return bool(r and any(not c.get("ascuns") for c in r.get("canale") or []))


def liste_ascunse(cale=None):
	"""User choices, by network key, independent of scan data."""
	return set(x for x in citeste(cale).get("liste_ascunse", []) if isinstance(x, str))


def ascunde_lista(cheie, ascunde=True, cale=None):
	"""Hide/show only the network folder. Channels and operator numbers remain intact."""
	cale = cale or FISIER
	date, se_poate = _citeste_fisier(cale)
	if not se_poate or not any(r.get("cheie") == cheie for r in date.get("retele", []) if isinstance(r, dict)):
		return False
	ascunse = set(x for x in date.get("liste_ascunse", []) if isinstance(x, str))
	if ascunde:
		ascunse.add(cheie)
	else:
		ascunse.discard(cheie)
	if not _scrie_fisier(cale, dict(date, liste_ascunse=sorted(ascunse))):
		return False
	uita()
	return True


def retele_cu_lista(loc=None, cale=None):
	"""Networks with list, all or only those of a location ("cable", "terrestrial", position), in file order."""
	rez = []
	ascunse = liste_ascunse(cale)
	for r in retele(cale):
		if not are_lista(r) or r.get("cheie") in ascunse:
			continue
		if loc is not None and (r.get("poz") if r.get("sistem") == "satelit" else r.get("sistem")) != loc:
			continue
		rez.append(r)
	return rez


def _de_felul(c, radio):
	return _int(c.get("tip")) in (TIPURI_RADIO if radio else TIPURI_TV)


def randuri_lista(cheie, radio=False, cale=None):
	"""Network list rows: [(number or 0, text reference, name)]: first numbered channels, in number order
	(gaps remain empty; two channels with the same number both remain), then network channels without number, by
	name. Operator-hidden ones do not enter. TV only or radio only."""
	r = retea(cheie, cale)
	if r is None:
		return []
	rez = []
	for c in r.get("canale") or []:
		if not c.get("ascuns") and _de_felul(c, radio):
			s = refstr(c)
			if s:
				rez.append((_int(c.get("lcn")), s, c.get("nume") or u""))
	for c in r.get("fara_numar") or []:
		if _de_felul(c, radio):
			s = refstr(c)
			if s:
				rez.append((0, s, c.get("nume") or u""))
	return rez


def ref_pentru_numar(cheie, numar, radio=False, cale=None):
	"""Channel with operator number `numar` from the network list (the first, when there are two), or None."""
	for n, s, _nume in randuri_lista(cheie, radio, cale):
		if n == numar:
			return s
	return None


def semn(cheie):
	"""Network key as a single kernel request word (letters and digits only): "hdsreteacablu53"."""
	return SEMN + re.sub(r"[^a-z0-9]", "x", str(cheie).lower())


def cale_lista(r, service_types):
	"""Root path of network list `r`, by service types of the list (service_types from channel list,
	"1:7:1:0:0:0:0:0:0:0:(type == 1) || ..."): channels of the network location with its flag, a request the kernel
	knows (a service name cannot be the flag, so the condition is always true)."""
	i = service_types.rfind(":")
	loc = POZ_CABLU if r.get("sistem") == "cablu" else POZ_TERESTRU if r.get("sistem") == "terestru" else _int(r.get("poz"))
	return "%s(satellitePosition == %d) && (name != %s) && %s ORDER BY name" % (service_types[:i + 1], loc,
		semn(r.get("cheie")), service_types[i + 1:])


_SEMN_IN_CALE = re.compile(r"\(name != (" + SEMN + r"[a-z0-9]+)\)")


def retea_din_cale(cale, fisier=None):
	"""Network key whose list is the root with path `cale`, or None (other list; network no longer in file)."""
	m = _SEMN_IN_CALE.search(cale or "")
	if m is None:
		return None
	for r in retele(fisier):
		if semn(r.get("cheie")) == m.group(1):
			return r.get("cheie")
	return None


def e_cale_de_retea(cale):
	"""Path has the flag of a network list (even if the network is no longer in file)."""
	return _SEMN_IN_CALE.search(cale or "") is not None


# ------------------------------------------------------------------ summary at the end of the scan

def rezumat(corp):
	"""Networks of a scan, for scan screen and web: [{"name", "nid", "system", "frequencies": how many multiplexes
	announced, "cu_numar": channels with number found, "tv", "radio": among them, "fara_canal"}]."""
	rez = []
	for r in din_scanare(corp):
		vazute = [c for c in r["canale"] if not c.get("ascuns")]
		rez.append({"nume": r["nume"], "nid": r["nid"], "sistem": r["sistem"], "cheie": r["cheie"], "poz": r["poz"],
			"frecvente": len(r["multiplexuri"]), "cu_numar": len(vazute),
			"tv": sum(1 for c in vazute if _de_felul(c, False)), "radio": sum(1 for c in vazute if _de_felul(c, True)),
			"fara_canal": r["fara_canal"]})
	return rez
