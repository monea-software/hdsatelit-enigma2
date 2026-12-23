# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsOrdineAcces.py (0.8.0, CAS1, request of Eduard 28.11.2026 12:25, after assistance AS270): the order of access systems
# learned on the channel, for modules in the OSCam family (OSCam, OSCam-emu, NCam: the <x>.dvbapi file from the chosen module's folder).
#
# WHY. A channel can have multiple access systems (CAIDs) at the same time (simulcrypt: bTV Comedy on 13E has 0604, 06E1, 09BD,
# 1EC0, 1878). The module chooses the order according to <x>.dvbapi: in the OSCam source (module-dvbapi.c, dvbapi_resort_ecmpids)
# the first "P:" line that matches a channel CAID gives it the highest weight and stops other priorities: the other
# CAIDs remain in the "non-priority round", and the module's channel memory (oscam.ccache, what worked last time) no longer
# matters at all. A CAID that does not respond costs two clienttimeout waits (5 s factory default) for each of its ECM
# PIDs, only then does the next one come. Thus, a general "P: 0604" line put by a user or coming with a package from forums
# left VIVACOM channels without image at AS270 (28.11); with a "P: 09BD" above them, they worked immediately.
#
# Learn only from a confirmed reply for this service and connection. A silent
# window is inconclusive, even when a priority or an old exclusion exists.
# A fresh refusal can supply a missing priority only if a different CAID
# succeeds on the same connection. Removing obsolete rules still uses the
# persistent reload queue with its recording, PiP, stream and rate limits.
#
# OUR BLOCK stays at the top of the file, between MARCA_INCEPUT and MARCA_SFARSIT (the module ignores comments, and the top
# line wins, so ours is the first for its channel; an I: from above removes the CAID before the P: lines see it). The user's lines never change and are never deleted; with the setting on
# No, the block exits the file at the first opportunity (when changing the setting). One line per channel (the module format
# receives a single SID per line), at most RANDURI_MAXIM, the old ones exit first. Writing in one piece (new file,
# os.replace). The module reads <x>.dvbapi only at startup, so a new line works from the next module startup; until then the
# channel runs on the CAID the module reached by itself.
#
# What we don't know from Python: the provider (PROVID) of each ECM PID; a user's line with a provider is taken as a match when
# the CAID matches. Learned state: FISIER_STARE (json), for the settings page and for probes.
#
# The top part imports nothing from enigma2 (PC probes: tests/test_cas1_acces_optim_080.py).

import _thread
import io
import json
import os
import re
import threading
import time

DOSAR_STARE = "/etc/enigma2"
FISIER_STARE = "hds-ordine-acces.json"
FISIER_REVENIRE = "hds-ordine-acces-revenire.json"
REVENIRE_VERIFICARE_S = 5.0
FEREASTRA_S = 20.0          # how long we wait for the control word after zap (module self-crash: 2 x 5s per PID)
VERIFICARE_MS = 1000
RANDURI_MAXIM = 300
REPORNIRE_CANAL_S = 1800    # at most one module restart per channel in 30 minutes
REPORNIRE_ORICE_S = 300     # and at most one every 5 minutes, regardless of the channel
DVBAPI_MAXIM = 512 * 1024
MARCA_INCEPUT = "# HD Satelit: ordinea invatata pe canal (inceput). Randurile de aici le scrie receptorul; ale tale raman mai jos."
MARCA_SFARSIT = "# HD Satelit: ordinea invatata pe canal (sfarsit)"
SEMNE_FAMILIE = (".server", ".user", ".dvbapi")

_RAND = re.compile(r"^\s*([A-Za-z])\s*:\s*[0-9A-Fa-f]{1,4}")


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect."""
	return text


TEXT_NIMIC = N_("Încă niciun canal: receptorul învață singur când o regulă din fișierul modulului pune întâi un sistem care nu răspunde.")
TEXT_CATE = N_("Canale cu ordinea învățată: %d (sisteme ocolite pe canalul lor: %d).")
TEXT_OPRIT = N_("Oprită: modulul folosește numai regulile tale din fișierul lui.")


def _jurnal(text):
	print("[HdsOrdineAcces] %s" % text)


# ------------------------------------------------------------------ the <x>.dvbapi file
def citesteRand(rand, detalii=False):
	"""A P: / I: line -> {'type', 'caid', 'provid', 'srvid', 'force'}; None for comments, empty lines, and other types.
	Like the module: '#' or '/' at start = comment, '@' = ':', empty SID or '0' = any channel, SID with '=' (name from
	srvid) = unknown to us (-1). At P:, a second word "1" = force (module stops trying anything else)."""
	t = rand.strip()
	if not t or t[0] in "#/":
		return None
	t = t.split("#", 1)[0].split("/", 1)[0].replace("@", ":")
	m = _RAND.match(t)
	if not m:
		return None
	fel = m.group(1).lower()
	if fel not in ("p", "i"):
		return None
	cuvinte = t.split(":", 1)[1].split()
	campuri = cuvinte[0].split(":") if cuvinte else []
	try:
		caid = int(campuri[0], 16)
		provid = int(campuri[1], 16) if len(campuri) > 1 and campuri[1] else 0
	except (ValueError, IndexError):
		return None
	s = campuri[2] if len(campuri) > 2 else ""
	if s.startswith("="):
		srvid = -1
	else:
		try:
			srvid = int(s, 16) if s else 0
		except ValueError:
			srvid = -1
	forta = fel == "p" and len(cuvinte) > 1 and cuvinte[1][:1] == "1"
	r = {"fel": fel, "caid": caid, "provid": provid, "srvid": srvid, "forta": forta}
	if detalii:
		# PID/CHID restrictions cannot be confirmed from an ECM status line.
		r["restrans"] = any(v.strip("0") for v in campuri[3:])
	return r


def imparte(text):
	"""text -> (user lines, our block lines), each a list of texts, without markers."""
	om, noi = [], []
	in_bloc = False
	for r in text.splitlines():
		s = r.strip()
		if s == MARCA_INCEPUT:
			in_bloc = True
			continue
		if s == MARCA_SFARSIT:
			in_bloc = False
			continue
		(noi if in_bloc else om).append(r)
	return om, noi


def reguliOm(text, detalii=False):
	return [x for x in (citesteRand(r, detalii) for r in imparte(text)[0]) if x]


def _sePotriveste(regula, caid, srvid):
	return regula["caid"] == caid and (regula["srvid"] == 0 or regula["srvid"] == srvid)


def primulDupaOm(reguli, caids, srvid):
	"""The CAID that user rules put first on the channel (first P: line matching a channel CAID, skipping CAIDs
	bypassed by an I: line above), plus if it is forced: (caid, force) or (None, False)."""
	ocolite = set()
	for r in reguli:
		for c in caids:
			if c in ocolite or not _sePotriveste(r, c, srvid):
				continue
			if r["fel"] == "i":
				ocolite.add(c)
				continue
			return c, r["forta"]
	return None, False


def prioritatiEsuate(reguli, sid, ultime, esecuri):
	"""Compare final local outcomes with the user's active priorities, without editing them."""
	rang = {}
	for index, r in enumerate(reguli):
		if r["caid"] not in ultime or r["srvid"] not in (0, sid):
			continue
		c = r["caid"]
		if c in rang or (r["provid"] and r["provid"] != ultime[c][2]):
			continue
		rang[c] = index if r["fel"] == "p" and not r["restrans"] else -1
	bune = [c for c, (_t, ok, _p) in ultime.items() if ok and rang.get(c, 0) >= 0]
	bun = min(bune, key=lambda c: (rang.get(c, len(reguli)), -ultime[c][0])) if bune else 0
	rele = [c for c in rang if c in esecuri and 0 <= rang[c] < rang.get(bun, len(reguli))]
	return rele, bun


def ocolite(e):
	"""CAIDs bypassed by an entry (I: on channel); old entries with a single "caid" also work."""
	if not e:
		return []
	if isinstance(e.get("ocolite"), list):
		return [int(c) for c in e["ocolite"]]
	return [int(e["caid"])] if "caid" in e else []


LAMEDB = "/etc/enigma2/lamedb"
_catalog = {"semn": None, "servicii": {}}


def serviciiPeSid(cale=LAMEDB):
	"""SID -> entire services from the local list, formats 4 and 5, read on
	wire. An absent or incomplete list never proves the SID is unique."""
	try:
		st = os.stat(cale)
		semn = (cale, st.st_mtime_ns, st.st_size)
		if semn == _catalog["semn"]:
			return _catalog["servicii"]
		if st.st_size > 32 * 1024 * 1024:
			return {}
		with io.open(cale, encoding="utf-8", errors="replace") as f:
			text = f.read()
	except (IOError, OSError):
		return {}
	rez = {}
	if text.startswith("eDVB services /5/"):
		randuri = [r[2:].split(",", 1)[0] for r in text.splitlines() if r.startswith("s:")]
	elif "\nservices\n" in text and "\nend\n" in text.split("\nservices\n", 1)[1]:
		randuri = text.split("\nservices\n", 1)[1].split("\nend", 1)[0].splitlines()[::3]
	else:
		return {}
	for rand in randuri:
		try:
			sid, _ns, tsid, onid = [int(x, 16) for x in rand.split(":")[:4]]
		except (ValueError, TypeError):
			return {}
		rez.setdefault(sid, set()).add(cheie(sid, tsid, onid))
	_catalog.update({"semn": semn, "servicii": rez})
	return rez


def numaiServiciiUnice(invatate, catalog):
	"""OSCam/NCam cannot write TSID/ONID in an I: rule; we do not expand a rule to another service."""
	return {k: e for k, e in invatate.items() if catalog.get(e.get("srvid")) == {k}}


def _identitate(e, k):
	try:
		sid, tsid, onid = [int(x, 16) for x in k.split(":")]
		e.update({"srvid": sid, "tsid": tsid, "onid": onid})
	except (ValueError, TypeError):
		pass


def randuriBloc(invatate):
	"""{key: entry} -> I: lines of the block, newest first (one SID per line, as the module requires)."""
	rez = []
	for _k, e in sorted(invatate.items(), key=lambda kv: -kv[1].get("t", 0)):
		for c in ocolite(e):
			rez.append("I: %04X:000000:%04X" % (c & 0xFFFF, e["srvid"] & 0xFFFF))
	return rez


def faraBloc(text):
	"""User text, byte by byte (with its line endings), without our block."""
	rez = []
	in_bloc = False
	for r in text.splitlines(True):
		s = r.strip()
		if s == MARCA_INCEPUT:
			in_bloc = True
			continue
		if in_bloc:
			if s == MARCA_SFARSIT:
				in_bloc = False
			continue
		rez.append(r)
	return "".join(rez)


def textNou(text, invatate):
	"""The file with our block put back at the top (or removed, when nothing is learned); user text untouched."""
	om = faraBloc(text)
	bloc = randuriBloc(invatate)
	if not bloc:
		return om
	sf = "\r\n" if "\r\n" in om else "\n"
	return sf.join([MARCA_INCEPUT] + bloc + [MARCA_SFARSIT]) + sf + om


def _citeste(cale):
	# newline="": user line endings (Windows CRLF) remain as they are
	with io.open(cale, "r", encoding="utf-8", errors="replace", newline="") as f:
		return f.read(DVBAPI_MAXIM)


def scrieFisier(cale, invatate):
	"""Puts the block in `cale` (only a file that exists: without a file, the module has no user rules). True if changed."""
	if not os.path.isfile(cale) or os.path.islink(cale) or os.path.getsize(cale) > DVBAPI_MAXIM:
		return False
	vechi = _citeste(cale)
	nou = textNou(vechi, invatate)
	if nou == vechi:
		return False
	tmp = cale + ".hds-nou"
	with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
		f.write(nou)
	try:
		os.chmod(tmp, os.stat(cale).st_mode & 0o7777)
	except OSError:
		pass
	os.replace(tmp, cale)
	return True


def fisierDvbapi(dosar, modul=None):
	"""module's <folder>/<x>.dvbapi (OSCam family, like Components/HdsSrvid.prefix_familie), or None."""
	try:
		from Components import HdsSrvid
		x = HdsSrvid.prefix_familie(dosar, modul)
	except ImportError:
		x = _prefix(dosar, modul)
	if not x:
		return None
	return os.path.join(dosar, x + ".dvbapi")


def _prefix(dosar, modul=None):
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return None
	cand = [n[:-5] for n in nume if n.endswith(".conf") and len(n) > 5 and any((n[:-5] + s) in nume for s in SEMNE_FAMILIE)]
	if modul:
		p = [x for x in cand if modul.lower().startswith(x.lower())]
		if p:
			return max(p, key=len)
	return cand[0] if len(cand) == 1 else None


# ------------------------------------------------------------------ decision (without enigma2)
def cheie(srvid, tsid, onid):
	return "%04x:%04x:%04x" % (srvid & 0xFFFF, tsid & 0xFFFF, onid & 0xFFFF)


def hotarare(invatate, incercate, k, caids, srvid, reguli, raspuns, acum):
	"""Return (changed, restart, reason). Only a confirmed CAID can update state."""
	caids = [c for c in caids if c > 0]
	if len(set(caids)) < 2:
		return False, False, "un_singur_caid"
	if not raspuns or raspuns not in caids:
		return False, False, "fara_regula_om" if not reguli and k not in invatate else "fara_raspuns"
	e = invatate.get(k)
	if e is not None:
		_identitate(e, k)
	ale_noastre = [{"fel": "i", "caid": c, "provid": 0, "srvid": srvid, "forta": False} for c in ocolite(e)]
	u, _forta = primulDupaOm(ale_noastre + list(reguli), caids, srvid)
	are_rand = any(r["fel"] == "p" and _sePotriveste(r, raspuns, srvid) for r in reguli)
	if u is not None and u != raspuns and not are_rand:
		# Parallel prioritized replies cannot prove that the first priority failed.
		nou = dict(e or {"srvid": srvid})
		nou["ocolite"] = ocolite(e) + [u]
		nou.pop("caid", None)
		nou["t"] = acum
		_identitate(nou, k)
		invatate[k] = nou
		incercate.pop(k, None)
		_taie(invatate)
		return True, False, "invatat"
	if e is None:
		return False, False, "merge"
	# Drop an exclusion once the corresponding user priority is gone.
	if not any(r["fel"] == "p" and _sePotriveste(r, c, srvid) for r in reguli for c in ocolite(e)):
		del invatate[k]
		return True, False, "scos_nefolositor"
	e["t"] = acum
	return False, False, "la_zi"


def _taie(invatate):
	if len(invatate) <= RANDURI_MAXIM:
		return
	for k, _e in sorted(invatate.items(), key=lambda kv: kv[1].get("t", 0))[:len(invatate) - RANDURI_MAXIM]:
		del invatate[k]


def citesteStare(dosar=DOSAR_STARE):
	try:
		with io.open(os.path.join(dosar, FISIER_STARE), "r", encoding="utf-8") as f:
			d = json.load(f)
		inv = d.get("invatate") or {}
		inc = d.get("incercate") or {}
		if isinstance(inv, dict) and isinstance(inc, dict):
			return inv, inc
	except (IOError, OSError, ValueError, AttributeError):
		pass
	return {}, {}


def scrieStare(invatate, incercate, dosar=DOSAR_STARE):
	cale = os.path.join(dosar, FISIER_STARE)
	tmp = cale + ".hds-nou"
	with io.open(tmp, "w", encoding="utf-8") as f:
		f.write(json.dumps({"invatate": invatate, "incercate": incercate}, sort_keys=True))
	os.replace(tmp, cale)


def liniiStare(traducere=None, dosar=DOSAR_STARE, pornita=None):
	"""Lines for the settings screen and its web page (hdsStare)."""
	t = traducere or (lambda x: x)
	if pornita is None:
		try:
			from Components.config import config
			pornita = config.misc.hds_acces_ordine.value
		except Exception:
			pornita = True
	if not pornita:
		return [t(TEXT_OPRIT)]
	inv, _inc = citesteStare(dosar)
	if not inv:
		return [t(TEXT_NIMIC)]
	return [t(TEXT_CATE) % (len(inv), sum(len(ocolite(e)) for e in inv.values()))]


# ------------------------------------------------------------------ on receiver
def dosareAlese():
	"""[(<x>.dvbapi, module suffix, type)] of chosen running modules, with existing file. On a wire."""
	from Components import HdsModuleAcces as H
	sistem = H.SistemCuMemorie(H.SistemAcces())
	stari = H.feluri_de_aratat(sistem)
	alese = {}
	for st in stari:
		e = st.ales_emulator()
		if e is not None and e.pids:
			alese[(st.fel, e.sufix)] = True
	rez = []
	for d in H.dosare_configurare(sistem, stari):
		if (d.get("fel"), d.get("sufix")) in alese and d.get("exista") and d.get("dosar"):
			f = fisierDvbapi(sistem.cale(d["dosar"].rstrip("/") or "/"), d["sufix"])
			if f and "/.hds-import/" in f.replace(os.sep, "/"):
				f = os.path.realpath(f)  # the private copy of OSCam has a link to the file of the user
			if f and os.path.isfile(f) and f not in [x for x, _s, _f in rez]:
				rez.append((f, d["sufix"], d["fel"]))
	return rez


class _S(object):
	nav = None
	sesiune = None
	ceas = None
	zap = None              # {'ref', 'k', 'srvid', 'caids', 't', 'gata'}
	lacat = threading.Lock()
	ultimaRepornire = -1e12
	reporniri = {}
	deRepornit = None       # Kept for state observers. Learning never requests a restart.
	inLucru = 0             # how many wires are deciding now (clock does not stop until all finish; PRF0312A T2-1: number)
	deInvatat = None        # response is known; writing waits for the first image
	ceasLucru = None
	reveniri = None          # persistent log, separate from learned rules
	revenireCerere = None    # prepared on wire; consumed by interface clock
	revenireInCurs = None
	revenireRezultate = []
	revenireFir = False
	revenireVerifica = 0.0
	revenireSerie = 0
	revenireText = None


def _pornita():
	try:
		from Components.config import config
		return bool(config.misc.hds_acces_ordine.value)
	except Exception:
		return False


def _info():
	from enigma import iServiceInformation
	s = _S.nav.getCurrentService() if _S.nav else None
	info = s and s.info()
	if not info:
		return None
	ref = _S.nav.getCurrentlyPlayingServiceReference()
	if ref is None or ref.getPath() or ref.type != 1:
		return None
	caids = info.getInfoObject(iServiceInformation.sCAIDs) or []
	try:
		caids = [int(c) & 0xFFFF for c in caids]
	except (TypeError, ValueError):
		return None
	sid = info.getInfo(iServiceInformation.sSID)
	tsid = info.getInfo(iServiceInformation.sTSID)
	onid = info.getInfo(iServiceInformation.sONID)
	if sid is None or sid < 0:
		return None
	return ref.toString(), sid, tsid if tsid > 0 else 0, onid if onid > 0 else 0, caids


def _eveniment(ev):
	try:
		from enigma import iPlayableService as I
		if ev == I.evStart:
			_S.deInvatat = None
			if _S.ceasLucru is not None:
				_S.ceasLucru.stop()
			_S.zap = {"t": time.time(), "mono": time.monotonic(), "gata": False, "caids": None}
		elif ev == I.evUpdatedInfo and _S.zap is not None and not _S.zap["gata"] and _S.zap["caids"] is None:
			if not _pornita():
				return
			x = _info()
			if x is None:
				return
			ref, sid, tsid, onid, caids = x
			if len(set(caids)) < 2:
				return
			_S.zap.update({"ref": ref, "srvid": sid, "k": cheie(sid, tsid, onid), "caids": caids})
			if _S.ceas is not None:
				_S.ceas.start(VERIFICARE_MS, False)
		elif (_S.zap is not None and (not _S.zap["gata"] or _S.deInvatat is not None) and ev in tuple(
			getattr(I, name, None) for name in ("evVideoSizeChanged", "evVideoProgressiveChanged",
				"evVideoFramerateChanged", "evVideoGammaChanged"))):
			ref = _S.nav.getCurrentlyPlayingServiceReference() if _S.nav else None
			if ref is not None and ref.type == 1 and not ref.getPath():
				_S.zap["imagine_ref"] = ref.toString()
		elif ev in (I.evEnd, I.evStopped):
			_S.deInvatat = None
			if _S.ceasLucru is not None:
				_S.ceasLucru.stop()
			if _S.zap is not None:
				_S.zap["gata"] = True
	except Exception as e:
		_jurnal("evenimentul %s: %r" % (ev, e))


def _accesSchimbat():
	if _S.zap is not None and _S.zap.get("ref"):
		try:
			from Components import HdsSoftCsa
			_S.zap["conexiune"] = HdsSoftCsa.serviciu(_S.zap["ref"]).get("conexiune")
		except Exception:
			_S.zap["conexiune"] = None
	if _S.zap is not None and not _S.zap.get("gata") and getattr(_S, "ceasEveniment", None) is not None:
		_S.ceasEveniment.start(0, True)


def _imagineDovedita(z):
	"""True with image, None while confirming PTS, False without video progress."""
	if z.get("imagine_ref") == z.get("ref"):
		return True
	try:
		from enigma import iServiceInformation
		s = _S.nav.getCurrentService() if _S.nav else None
		info = s and s.info()
		pts = info.getInfo(iServiceInformation.sUser + 40) if info else -1
	except (AttributeError, TypeError, RuntimeError):
		return False
	if pts < 0:
		return False
	acum = time.monotonic()
	vechi = z.get("proba_pts")
	if vechi is None:
		z["proba_pts"] = (pts, acum)
		return None
	if pts != vechi[0]:
		return True
	return False if acum - vechi[1] >= 1.0 else None


def _raspunsServiciu(z, d, elapsed):
	"""Prefer protocol 3. A shared ecm.info file cannot identify a service by itself."""
	try:
		if not d.get("conexiune") or cheie(d["sid"], d["tsid"], d["onid"]) != z["k"]:
			return None, {}
	except (KeyError, TypeError):
		return None, {}
	caid = d.get("caid")
	if caid and caid in z["caids"] and 0 <= d.get("ecm_varsta_ms", -1) <= elapsed * 1000 + 50:
		return caid, {}
	try:
		from Components import HdsDiagnosticAcces
		diag = HdsDiagnosticAcces.stare(z["ref"])
	except ImportError:
		diag = {}
	now = time.time()
	start = z["t"]
	if abs(now - start - elapsed) > 1:
		return None, {}
	# A reconnection may have happened more recently than the channel change.
	if d.get("capmt_varsta_ms", -1) >= 0:
		start = max(start, now - d["capmt_varsta_ms"] / 1000.0 - 0.05)
	if not start <= diag.get("t", 0) <= now:
		diag = {}
	# Only request the asynchronous cache when there is service-specific evidence.
	found = diag.get("caid") if diag.get("rezultat") == "found" else None
	word = caid if 0 <= d.get("cw_varsta_ms", -1) <= (now - start) * 1000 + 50 else None
	if not found and not word:
		return None, diag
	try:
		from Components import HdsEcm
		ecm = HdsEcm.stareFundal()
	except (ImportError, OSError, RuntimeError):
		return None, diag
	c = ecm.get("caid")
	if (c and c in z["caids"] and c in (found, word) and ecm.get("ms", -1) >= 0
			and start <= ecm.get("mtime", 0) <= now):
		return c, diag
	return None, diag


def _laCeas():
	"""Poll only during the observation window of a multi-system service."""
	z = _S.zap
	if not _pornita():
		if z is not None: z["gata"] = True
		if _S.ceas is not None: _S.ceas.stop()
		return
	if z is None or z["gata"] or z.get("caids") is None:
		if not _S.inLucru and _S.ceas is not None:
			_S.ceas.stop()
		return
	try:
		from Components import HdsSoftCsa
		d = HdsSoftCsa.serviciu(z["ref"])
	except Exception:
		d = {}
	elapsed = time.monotonic() - z["mono"]
	raspuns, diag = _raspunsServiciu(z, d, elapsed)
	if raspuns is None:
		if diag.get("rezultat") in ("timeout", "notfound") and diag.get("caid") in z["caids"]:
			z["esec_caid"] = diag["caid"]
			z["esec_conexiune"] = d["conexiune"]
		# Wait for parallel replies. Expiry never starts a worker or a reload.
		if elapsed >= FEREASTRA_S:
			z["gata"] = True
		return
	z["conexiune"] = z["dovada_conexiune"] = d["conexiune"]
	z["module_semn"] = _semnModule()
	z["gata"] = True
	# A log entry can reach the diagnostic poll after a newer native reply.
	# Use the sample time, not the poll time, to preserve later failures.
	if (raspuns is not None and d.get("caid") == raspuns
			and 0 <= d.get("ecm_varsta_ms", -1) <= elapsed * 1000 + 50):
		z["raspuns_la"] = time.time() - d["ecm_varsta_ms"] / 1000.0
	_pePeFir(dict(z), raspuns)


def _pePeFir(z, raspuns):
	# File discovery and writes can wait until the first picture.
	if not raspuns:
		return
	if _S.ceasLucru is not None:
		_S.deInvatat = (z, raspuns)
		_S.ceasLucru.start(250, True)
		return
	_pornesteLucru(z, raspuns)


def _invataDupaImagine():
	cerere = _S.deInvatat
	if cerere is None:
		return
	z, raspuns = cerere
	if not _raspunsIncaBun(z, raspuns):
		_S.deInvatat = None
		return
	curent = _S.zap
	if not _pornita() or curent is None or curent.get("mono") != z.get("mono") or curent.get("ref") != z.get("ref"):
		_S.deInvatat = None
		return
	acum = time.monotonic()
	# Video event is already delivered by the service. We do not add repeated
	# PTS readings in the first second of the zap for a write that can wait.
	if curent.get("imagine_ref") == curent.get("ref"):
		if "imagine_confirmata" not in curent:
			curent["imagine_confirmata"] = acum
		if acum - curent["imagine_confirmata"] >= 1.0:
			_S.deInvatat = None
			_pornesteLucru(z, raspuns)
			return
	if acum - z.get("mono", acum) >= FEREASTRA_S:
		_S.deInvatat = None
		_pornesteLucru(z, raspuns)
		return
	_S.ceasLucru.start(250, True)


def _pornesteLucru(z, raspuns):
	def lucru():
		# Wait for startup before running background discovery and writes.
		if raspuns is not None:
			try:
				from Components import HdsDateFundal
				HdsDateFundal.asteaptaPornirea()
			except Exception:
				pass
		with _S.lacat:
			try:
				_lucreaza(z, raspuns)
			except Exception as e:
				_jurnal("hotararea: %r" % (e,))
			finally:
				_S.inLucru = max(0, _S.inLucru - 1)
	_S.inLucru += 1
	try:
		# Startup does not wait for the worker to receive the Python lock.
		_thread.start_new_thread(lucru, ())
	except Exception as e:
		_S.inLucru = max(0, _S.inLucru - 1)
		_jurnal("firul: %r" % (e,))


LEGATURI_MODULE = ("/etc/init.d/softcam", "/etc/init.d/cardserver")
FISIERE_TINUTE_S = 600.0
_fisiere = {"semn": None, "t": -1e12, "val": []}


def _semnModule():
	rez = []
	for c in LEGATURI_MODULE:
		try:
			rez.append(os.readlink(c))
		except OSError:
			rez.append("")
	return tuple(rez)


def fisiereTinute(acum=None, citeste=None):
	"""dosareAlese() remembered as long as the module selection doesn't change (links from /etc/init.d) and at most
	FISIERE_TINUTE_S: reading modules makes hundreds of calls in /proc, so it is not done at every zap."""
	acum = time.time() if acum is None else acum
	semn = _semnModule()
	if (_fisiere["semn"] == semn and 0 <= acum - _fisiere["t"] < FISIERE_TINUTE_S
			and all(os.path.isfile(f) for f, _s, _fel in _fisiere["val"])):
		return _fisiere["val"]
	val = (citeste or dosareAlese)()
	_fisiere.update({"semn": semn, "t": acum, "val": val})
	return val


def _aceeasiGeneratie(z):
	curent = _S.zap
	return (curent is not None and all(curent.get(c) == z.get(c) for c in ("ref", "k", "mono"))
		and z.get("module_semn") == _semnModule()
		and curent.get("conexiune") == z.get("conexiune"))


def _raspunsIncaBun(z, raspuns):
	# Only on interface wire: service objects are not read on the worker.
	try:
		from Components import HdsSoftCsa
		d = HdsSoftCsa.serviciu(z["ref"])
		return (raspuns is not None and _aceeasiGeneratie(z) and d.get("conexiune") == z.get("dovada_conexiune")
			and _raspunsServiciu(z, d, time.monotonic() - z["mono"])[0] == raspuns)
	except (ImportError, KeyError, TypeError):
		return False


def _incarcaReveniri():
	if _S.reveniri is None:
		# A transient read error must leave the journal unloaded for the next tick.
		try:
			with io.open(os.path.join(DOSAR_STARE, FISIER_REVENIRE), encoding="utf-8") as f:
				date = json.load(f)
			_S.reveniri = date if isinstance(date, dict) else {}
		except (FileNotFoundError, ValueError):
			_S.reveniri = {}
	return _S.reveniri


def _scrieReveniri():
	text = json.dumps(_S.reveniri, sort_keys=True)
	if text == _S.revenireText:
		return
	cale = os.path.join(DOSAR_STARE, FISIER_REVENIRE)
	with io.open(cale + ".hds-nou", "w", encoding="utf-8") as f:
		f.write(text)
	os.replace(cale + ".hds-nou", cale)
	_S.revenireText = text


def _aplicaBloc(cale, inv, sufix, fel, k=""):
	# Intention is saved BEFORE withdrawal to disk. A write failure or
	# interface restart cannot lose the debt to the module's memory.
	try:
		vechi = _citeste(cale)
	except OSError:
		vechi = ""
	vechi_i = {r.strip() for r in imparte(vechi)[1] if r.strip()}
	if vechi_i - set(randuriBloc(inv)):
		r = _incarcaReveniri()
		_S.revenireSerie = max(time.monotonic_ns(), _S.revenireSerie + 1)
		if cale not in r:
			acum = time.time()
			r[cale] = {"fel": fel, "sufix": sufix, "k": k, "id": _S.revenireSerie,
				"dupa": max(acum, _S.ultimaRepornire + REPORNIRE_ORICE_S,
					_S.reporniri.get(k, -1e12) + REPORNIRE_CANAL_S), "stare": "asteapta_disc"}
		else:
			# Another withdrawal during the operation requires a new confirmation.
			r[cale] = dict(r[cale], id=_S.revenireSerie, stare="asteapta_disc")
		_scrieReveniri()
		_jurnal("revenire programata %s: %s" % (sufix, r[cale]["stare"]))
	return scrieFisier(cale, inv)


def _pregatesteReveniri():
	"""Perform disk I/O and module discovery under the worker lock."""
	r = _incarcaReveniri()
	while _S.revenireRezultate:
		cale, ident, ok = _S.revenireRezultate[0]
		e = r.get(cale)
		if e is not None and e["id"] == ident:
			if ok is True:
				del r[cale]
			elif ok is None:
				e.update(stare="asteapta_protectii", dupa=time.time() + 30.0)
			else:
				# Keep the channel deadline across UI restarts after a failed attempt.
				e.update(stare="reincarcare_esuat", dupa=max(e["dupa"], time.time() + REPORNIRE_ORICE_S))
		# Keep even the last acknowledgement queued until the empty journal is durable.
		_scrieReveniri()
		_S.revenireRezultate.pop(0)
	if not r or _S.revenireInCurs is not None or _S.revenireCerere is not None:
		return
	_scrieReveniri()
	acum = time.time()
	pending = [(cale, e) for cale, e in r.items() if e["stare"] == "asteapta_disc" or acum >= e["dupa"]]
	if not pending:
		return
	# A stopped process can still have the same selection link. Refresh before
	# dispatch and keep the selection observed BEFORE discovery for the UI check.
	semn = _semnModule()
	if (acum - _fisiere["t"] >= 30.0 or any(acum >= e["dupa"] and (cale, e["sufix"], e["fel"]) in _fisiere["val"]
			for cale, e in pending)):
		_fisiere["t"] = -1e12
	fisiere = fisiereTinute()
	if semn != _semnModule():
		return
	sigure = None
	for cale, e in pending:
		if (cale, e["sufix"], e["fel"]) not in fisiere:
			e["stare"] = "asteapta_modul"
			continue
		if sigure is None:
			inv = citesteStare()[0] if _pornita() else {}
			sigure = numaiServiciiUnice(inv, serviciiPeSid()) if inv else {}
		try:
			scrieFisier(cale, sigure)
			# A skipped write is not proof that the disk already matches.
			text = _citeste(cale)
			if text != textNou(text, sigure):
				continue
		except OSError:
			continue
		if e["stare"] not in ("reincarcare_esuat", "asteapta_protectii"):
			e["stare"] = "asteapta_limite"
		if acum >= e["dupa"]:
			cerere = (cale, dict(e), semn)
			# Only a persisted reservation can delay or launch a restart.
			e["dupa"] = time.time() + max(REPORNIRE_ORICE_S, REPORNIRE_CANAL_S)
			try:
				_scrieReveniri()
			except OSError:
				e["dupa"] = cerere[1]["dupa"]
				raise
			_S.revenireCerere = cerere
			return
	_scrieReveniri()


def _laRevenire():
	"""Separate clock: continues even without a channel, or with learning stopped."""
	cerere, _S.revenireCerere = _S.revenireCerere, None
	if cerere is not None and _S.revenireInCurs is None:
		cale, e, semn = cerere
		if ((_S.reveniri or {}).get(cale, {}).get("id") == e["id"]
				and semn == _semnModule() and _poateReporni(e["k"], time.time())):
			_S.revenireInCurs = (cale, e["id"])
			def gata(rezultat):
				if _S.revenireInCurs != (cale, e["id"]):
					return
				_S.revenireRezultate.append((cale, e["id"], bool((rezultat or {}).get("ok"))))
				_S.revenireInCurs = None
			if _reporneste(e["fel"], e["sufix"], la_final=gata):
				# Count accepted operations even when the callback reports failure.
				_S.ultimaRepornire = time.time()
				_S.reporniri[e["k"]] = _S.ultimaRepornire
			elif _S.revenireInCurs == (cale, e["id"]):
				# Busy or protected, no operation started and no callback is due.
				_S.revenireRezultate.append((cale, e["id"], None))
				_S.revenireInCurs = None
		else:
			_S.revenireRezultate.append((cale, e["id"], None))
	acum = time.monotonic()
	if _S.revenireFir or acum < _S.revenireVerifica:
		return
	_S.revenireVerifica = acum + REVENIRE_VERIFICARE_S
	if _S.reveniri == {} and not _S.revenireRezultate:
		return
	_S.revenireFir = True
	def lucru():
		try:
			with _S.lacat:
				_pregatesteReveniri()
		except Exception as e:
			_jurnal("revenirea: %r" % (e,))
		finally:
			_S.revenireFir = False
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		_S.revenireFir = False


TACUTE = ("merge", "fara_regula_om", "un_singur_caid")


def _lucreaza(z, raspuns):
	# Even catalog cleanup can queue a reload. Reject missing evidence before any I/O.
	if not raspuns or raspuns not in z["caids"]:
		return
	if "mono" in z and not _aceeasiGeneratie(z):
		return
	fisiere = fisiereTinute()
	if not fisiere:
		return
	cale = fisiere[0][0]
	reguli = reguliOm(_citeste(cale))
	# Only a different CAID on the same connection proves an alternative.
	if (raspuns != z.get('esec_caid') and z.get('dovada_conexiune')
			and z.get('esec_conexiune') == z.get('dovada_conexiune')
			and _aceeasiGeneratie(z) and z.get('esec_caid') in z['caids']
			and primulDupaOm(reguli, z['caids'], z['srvid'])[0] is None):
		reguli = reguli + [{'fel': 'p', 'caid': z['esec_caid'], 'provid': 0,
			'srvid': z['srvid'], 'forta': False}]
	invatate, incercate = citesteStare()
	catalog = serviciiPeSid()
	sigure = numaiServiciiUnice(invatate, catalog)
	if catalog.get(z["srvid"]) != {z["k"]}:
		for f, _s, _fel in fisiere:
			_aplicaBloc(f, sigure, _s, _fel, z["k"])
		return
	if z["k"] not in invatate and not any(r["fel"] == "p" and _sePotriveste(r, c, z["srvid"]) for r in reguli for c in z["caids"]):
		return
	if cale in _incarcaReveniri():
		return
	acum = time.time()
	schimbat, _, motiv = hotarare(invatate, incercate, z["k"], z["caids"], z["srvid"], reguli, raspuns, acum)
	if motiv not in TACUTE:
		_jurnal("canal %s, %d sisteme, raspuns %04X: %s" % (z["k"], len(z["caids"]), raspuns, motiv))
	if not schimbat:
		if motiv == "la_zi":
			scrieStare(invatate, incercate)
		return
	if not _pornita() or ("mono" in z and not _aceeasiGeneratie(z)):
		return
	scrieStare(invatate, incercate)
	for f, _s, _fel in fisiere:
		try:
			if _aplicaBloc(f, numaiServiciiUnice(invatate, catalog), _s, _fel, z["k"]):
				_jurnal("%s: %d randuri invatate" % (f, len(invatate)))
		except (IOError, OSError) as e:
			_jurnal("%s: %r" % (f, e))


def _poateReporni(k, acum):
	if acum - _S.ultimaRepornire < REPORNIRE_ORICE_S or acum - _S.reporniri.get(k, -1e12) < REPORNIRE_CANAL_S:
		return False
	try:
		if _S.nav is not None and _S.nav.getRecordings():
			return False
	except Exception:
		return False
	if _S.sesiune is not None and getattr(_S.sesiune, "pipshown", False):
		return False
	return not _fluxuri()


def _fluxuri():
	"""Stream server clients (8001): they do not appear in getRecordings() (lib/nav/core.cpp counts only recordings
	started via navigation), and module restart would cut their image. On a failed read: yes (we do not restart)."""
	try:
		import enigma
		srv = getattr(enigma, "eStreamServer", None)
		if srv is None:
			return False
		return bool(srv.getInstance().getConnectedClients())
	except Exception:
		return True


def _reporneste(fel, sufix, la_final=None):
	"""On enigma2 wire: chosen module, restarted through the same path as the modules screen (HdsModuleAcces.Operation)."""
	try:
		from Components import HdsModuleAcces as H
		if H.in_curs():
			return False
		if ((_S.nav is not None and _S.nav.getRecordings()) or _fluxuri()
			or (_S.sesiune is not None and getattr(_S.sesiune, "pipshown", False))):
			return False
		def gata(r):
			_jurnal("repornit %s: %s" % (sufix, (r or {}).get("motiv")))
			if la_final is not None:
				la_final(r)
		op = H.Operatie("reporneste", fel=fel, sufix=sufix, la_final=gata)
		return op.porneste()
	except Exception as e:
		_jurnal("repornirea: %r" % (e,))
		return False


def setareSchimbata(_el=None):
	"""Setting set to No: our block exits files (user lines remain); on Yes, the block returns from the kept state."""
	_S.deInvatat = None
	if _S.ceasLucru is not None:
		_S.ceasLucru.stop()
	_fisiere["t"] = -1e12
	def lucru():
		with _S.lacat:
			try:
				inv = citesteStare()[0] if _pornita() else {}
				fisiere = fisiereTinute()
				if not fisiere:
					return
				# Without rules, we remove our block without parsing the channel list.
				sigure = numaiServiciiUnice(inv, serviciiPeSid()) if inv else {}
				for f, _s, _fel in fisiere:
					_aplicaBloc(f, sigure, _s, _fel)
			except Exception as e:
				_jurnal("setarea: %r" % (e,))
	try:
		_thread.start_new_thread(lucru, ())
	except Exception as e:
		_jurnal("firul setarii: %r" % (e,))


def porneste(session):
	"""From interface startup (Components/HdsModuleLipsa.start): link to service events."""
	_S.sesiune = session
	_S.nav = getattr(session, "nav", None)
	if _S.nav is None:
		return
	try:
		import sys
		from Components import HdsDiagnosticAcces
		HdsDiagnosticAcces.porneste(session, sys.modules[__name__])
	except Exception as e:
		_jurnal('diagnosticul accesului: %s' % type(e).__name__)
	try:
		from enigma import eTimer
		_S.ceasRevenire = eTimer()
		_S.ceasRevenire.callback.append(_laRevenire)
		_S.ceasRevenire.start(VERIFICARE_MS, False)
		_S.ceas = eTimer()
		_S.ceas.callback.append(_laCeas)
		_S.ceasLucru = eTimer()
		_S.ceasLucru.callback.append(_invataDupaImagine)
	except Exception as e:
		_jurnal("ceasul: %r" % (e,))
		return
	_S.nav.event.append(_eveniment)
	try:
		from enigma import eHdsAccesEvents
		_S.evenimente = eHdsAccesEvents.getInstance()
		_S.ceasEveniment = eTimer()
		_S.ceasEveniment.callback.append(_laCeas)
		_S.evenimente.changed.get().append(_accesSchimbat)
	except (ImportError, AttributeError):
		pass
	setareSchimbata()
