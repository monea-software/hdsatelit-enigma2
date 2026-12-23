# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptv4K: what internet channels that have 4K, UHD, HDR (and others of the same kind) in the name or group actually send. Many
# are 720p or 1080p with "4K" in the name. From each, a few seconds are read via the local relay, on the /proba/ path
# (Components/HdsIptvAdrese.py: same unique account connection, without touching the watched channel's metrics),
#   with gst-launch-1.0 -v souphttpsrc location=<local_address> ! parsebin ! fakesink
# which gives the parsed headers (width, height, frames, codec, color), without a decoder: it works for HEVC Main 10 too, and shows
# nothing on the screen.
#
# RULES: one channel at a time, with a pause; never while the user is watching an internet channel (the relay has a live stream):
# the search stops itself and starts over next time. Started from the menu (Screens/HdsIptv4K.py), from the web (/iptv-4k), or once
# a week (HdsIptvLucru._zilnic, only with config.usage.hds_iptv_4k set to Yes; No by default, 14.11.2026). The setting stops only
# the background search: groups and labels come from the results of a user-started search.
# RESULT: hds_iptv/4k.json {"time": when the last full search finished, "channels": {"<source>/<key>": [width, height, codec, hdr,
# time, ref, name]}}. From it: "4K true" and "HDR" groups from the IPTV root (HdsIptvSurse.scrieBuchete, grupe()) and the label from
# the channel list (eticheta(): "4K HDR10", "actually 1080p"). PAIRS (Full
# HD receivers, Components/HdsIptvFullHd.py): the same channel without 4K in the name, from the same group, is also read, so the relay brings
# it in place of the 4K channel only when it actually sends under 4K (on .129 |AR| WARNER BROS 1 was sending all 3840x2160). Their results
# stay separate, in 4k.json under "pairs" (perechi()): they do not enter groups, labels, and search lists.
#
# The top part imports nothing from enigma2: PC tests use it as is.

import glob
import json
import os
import re
import subprocess
import threading
import time

from Components import HdsIptvSurse as I
from Components import HdsIptvClient as C

CANDIDAT = re.compile(r"4K|UHD|2160|3840|HDR|8K|DOLBY ?VISION|\bDV\b", re.I)
ZILE_VALABIL = 7
SECUNDE_PROBA = 10
PAUZA_S = 2
LINISTE_S = 5            # the relay sent something to the user in the last so many seconds: the user is watching, nothing is checked.
SCRIE_LA = 10            # results are written to disk after so many checked channels (and at the end).
PRIMELE_ESUATE = 10      # so many channels in a row without any response at the start: the search stops and resumes next time
# after a search where nothing responded (expired account, server or internet down), the weekly one resumes only after that (first, second,
# then always the third pause), not at every step of the daily clock (60 s); started by the user from the menu or web: anytime.
PAUZE_DUPA_ESEC_S = (15 * 60, 3600, 3 * 3600)
LATIME_4K = 3200         # 3840x1600 (widescreen film) is also 4K.
GRUPA_4K = "4K adevărat"
GRUPA_HDR = "HDR"
FISIER_4K = I.PREFIX_GRUPA + "4k_adevarat.tv"
FISIER_HDR = I.PREFIX_GRUPA + "4k_hdr.tv"

_lacat = threading.Lock()
_fir = None
_opreste = False
_stare = {"lucreaza": False, "facute": 0, "total": 0, "gasite": 0, "hdr": 0, "mesaj": "", "inceput": 0}
_cache = (None, ({}, {}))
_esecuri = [0, 0.0]      # searches in a row where nothing responded, and when the last one finished (time.monotonic).


def _caleRezultate():
	return I._cale("4k.json")


# ------------------------------------------------------------------ what is read from the stream

_W = re.compile(r"width=\(int\)(\d+)")
_H = re.compile(r"height=\(int\)(\d+)")
_FR = re.compile(r"framerate=\(fraction\)(\d+)/(\d+)")
_COL = re.compile(r"colorimetry=\(string\)([a-z0-9:-]+)")
_VIDEO = re.compile(r"(video/x-h265|video/x-h264|video/mpeg|video/x-av1|video/x-vp9)[^\"\n]*width=\(int\)\d+[^\"\n]*")


def capuri(text):
	"""From gst-launch -v output: {"w", "h", "cod", "fps", "hdr"} or None without video."""
	m = _VIDEO.search(text or "")
	if not m:
		return None
	v = m.group(0)
	w, h = _W.search(v), _H.search(v)
	if not w or not h:
		return None
	cod = {"video/x-h265": "HEVC", "video/x-h264": "H.264", "video/mpeg": "MPEG", "video/x-av1": "AV1", "video/x-vp9": "VP9"}[m.group(1)]
	fr = _FR.search(v)
	fps = round(int(fr.group(1)) / float(fr.group(2)), 2) if fr and int(fr.group(2)) else 0
	col = (_COL.search(v).group(1) if _COL.search(v) else "").lower()
	hdr = ""
	if "dolby" in v.lower() or "dvhe" in v.lower():
		hdr = "Dolby Vision"
	elif "pq" in col or "smpte2084" in col:
		hdr = "HDR10"
	elif "hlg" in col or "arib-std-b67" in col:
		hdr = "HLG"
	return {"w": int(w.group(1)), "h": int(h.group(1)), "cod": cod, "fps": fps, "hdr": hdr}


def eticheta4k(r):
	"""Short text for a result [width, height, codec, hdr, ...]: "4K HDR10", "4K", "actually 1080p", ""."""
	if not r or not r[0]:
		return ""
	w, h, hdr = r[0], r[1], r[3]
	if w >= LATIME_4K:
		return ("4K " + hdr) if hdr else "4K"
	inaltime = 1080 if h >= 1000 or w >= 1900 else 720 if h >= 700 or w >= 1200 else 576 if h >= 500 else h
	return (_t("de fapt %dp") % inaltime) + ((" " + hdr) if hdr else "")


def _t(text):
	try:
		return _(text)  # noqa: F821  (gettext placed by enigma2 in builtins)
	except NameError:
		return text


def N_(text):
	return text


N_("de fapt %dp")
N_("4K adevărat")  # GRUPA_4K, translated to _translated (marked here: GRUPA_4K is written before N_)


# ------------------------------------------------------------------ candidates and results

def candidati(dosar=None):
	"""[(sid, key, ref, name)] of internet channels with 4K/UHD/HDR... in the name or group, each once, in list order."""
	rez, vazute = [], set()
	for f in sorted(glob.glob(os.path.join(dosar or I.DIRECTOR, I.PREFIX_GRUPA + "*.tv"))):
		if f.endswith((FISIER_4K, FISIER_HDR)):
			continue
		grupa, ref = "", None
		try:
			with open(f, encoding="utf-8", errors="replace") as fis:
				for r in fis:
					r = r.rstrip("\r\n")
					if r.startswith("#NAME "):
						grupa = r[6:]
					elif r.startswith("#SERVICE "):
						ref = r[9:]
					elif r.startswith("#DESCRIPTION ") and ref:
						nume = r[13:]
						sid, cheie = I.desparteCale(ref)
						if sid is not None and (CANDIDAT.search(nume) or CANDIDAT.search(grupa)) and (sid, cheie) not in vazute:
							vazute.add((sid, cheie))
							rez.append((sid, cheie, ref, nume))
						ref = None
		except (IOError, OSError):
			continue
	return rez


def candidatiPerechi(dosar=None):
	"""On Full HD receivers: [(sid, key, ref, name)] of channels without 4K in the name that can be the pair of a channel with 4K in the
	name from the same group (Components/HdsIptvFullHd.perechiDeMasurat), each once. On other receivers: []."""
	try:
		from Components import HdsIptvFullHd as F
		if not F.placaFullHd():
			return []
	except Exception:
		return []
	rez, vazute = [], set()
	for f in sorted(glob.glob(os.path.join(dosar or I.DIRECTOR, I.PREFIX_GRUPA + "*.tv"))):
		if f.endswith((FISIER_4K, FISIER_HDR)):
			continue
		grupa, ref, intrari = "", None, []
		try:
			with open(f, encoding="utf-8", errors="replace") as fis:
				for r in fis:
					r = r.rstrip("\r\n")
					if r.startswith("#NAME "):
						grupa = r[6:]
					elif r.startswith("#SERVICE "):
						ref = r[9:]
					elif r.startswith("#DESCRIPTION ") and ref:
						sid, cheie = I.desparteCale(ref)
						if sid is not None:
							intrari.append(((sid, cheie), r[13:], grupa, ref))
						ref = None
		except (IOError, OSError):
			continue
		for x in F.perechiDeMasurat(intrari):
			if x[0] not in vazute:
				vazute.add(x[0])
				rez.append((x[0][0], x[0][1], x[3], x[1]))
	return rez


def _citesteDoc():
	"""(channels, pairs) from 4k.json, remembered after the file."""
	global _cache
	try:
		st = os.stat(_caleRezultate())
		semn = (st.st_mtime, st.st_size)
	except OSError:
		return {}, {}
	if _cache[0] == semn:
		return _cache[1]
	try:
		with open(_caleRezultate(), encoding="utf-8") as f:
			d = json.load(f)
		d = d if isinstance(d, dict) else {}
	except (IOError, OSError, ValueError):
		d = {}
	canale, pp = d.get("canale"), d.get("perechi")
	rez = (canale if isinstance(canale, dict) else {}, pp if isinstance(pp, dict) else {})
	_cache = (semn, rez)
	return rez


def rezultate():
	"""{"<source>/<key>": [width, height, codec, hdr, time, ref, name]} (read again when the file changes)."""
	return _citesteDoc()[0]


def perechi():
	"""As results(), for pairs read on Full HD receivers (see file header)."""
	return _citesteDoc()[1]


def _oraUltima():
	try:
		with open(_caleRezultate(), encoding="utf-8") as f:
			return int(json.load(f).get("ora") or 0)
	except (IOError, OSError, ValueError, AttributeError, TypeError):
		return 0


def _dinSurse(date, ids):
	return {k: v for k, v in date.items() if k.partition("/")[0] in ids}


def curataSurse(surse):
	"""Drop stale measurements under the source lock, including Full HD alternatives."""
	ids = {s["id"] for s in surse}
	canale, pp = _citesteDoc()
	if any(k.partition("/")[0] not in ids for date in (canale, pp) for k in date):
		_scrieRezultate(_dinSurse(canale, ids), pp=_dinSurse(pp, ids))


def _scrieRezultate(canale, ora=None, pp=None, verifica_surse=False):
	global _cache
	with I._LACAT:
		if pp is None:
			pp = perechi()
		if verifica_surse:
			# A scan can outlive a deletion, even that of the last source.
			ids = {s["id"] for s in I.citesteSurse()}
			if not ids:
				return
			canale, pp = _dinSurse(canale, ids), _dinSurse(pp, ids)
		d = {"ora": ora if ora is not None else _oraUltima(), "canale": canale, "perechi": pp}
		I._asiguraDosar()
		I._scrie(_caleRezultate(), json.dumps(d, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), 0o600)
		_cache = (None, ({}, {}))


def eticheta(cale, verificate=None):
	"""Label from the channel list of a checked channel, or ""."""
	sid, cheie = I.desparteCale(cale)
	if verificate is None:
		verificate = rezultate()
	return eticheta4k(verificate.get("%s/%s" % (sid, cheie))) if sid is not None else ""


def _tradus(text):
	"""Group name in the receiver's language (written like this in the bouquet; upon language change, at the next IPTV
	list rebuild). Without catalog (PC probes), the text itself."""
	try:
		return _(text)
	except NameError:
		return text


def grupe():
	"""[(file, name, [(ref, channel name)])] for IPTV root: "True 4K" and "HDR", only when they have channels (after a search, started
	by the user or the weekly one; the hds_iptv_4k setting only stops the background search)."""
	r4k, rhdr = [], []
	for k, v in sorted(rezultate().items(), key=lambda kv: (kv[1][6] if len(kv[1]) > 6 else "")):
		if len(v) < 7 or not v[5]:
			continue
		if v[0] >= LATIME_4K:
			r4k.append((v[5], v[6]))
		if v[3]:
			rhdr.append((v[5], v[6]))
	rez = []
	if r4k:
		rez.append((FISIER_4K, _tradus(GRUPA_4K), r4k))
	if rhdr:
		rez.append((FISIER_HDR, GRUPA_HDR, rhdr))
	return rez


# ------------------------------------------------------------------ verification

def omulSeUita():
	"""The user is watching (or just starting) an internet channel: nothing is checked. True when a request of theirs is open in the relay (and
	while connecting, before the first byte: the first frame can come even after 15 s) or when the relay sent them something recently (for
	HLS, segments come with separate requests, every few seconds)."""
	try:
		from Components import HdsIptvAdrese as A
	except Exception:
		return False
	if getattr(A, "_deschise_omului", 0) > 0:
		return True
	m = A._masura
	return m is not None and time.monotonic() - m.ultim < (A.PAUZA_HLS_S if m.hls else LINISTE_S)


def adresaProba(sid, cheie):
	return "http://127.0.0.1:%d/proba/%s/%s" % (I.PORT, sid, cheie)


def citesteCanal(sid, cheie, secunde=SECUNDE_PROBA):
	"""Headers of a channel (headers()) or None. gst-launch stops as soon as video headers appear (usually in 2-4 s), at most after
	`secunde`: with ~2.000 candidates in a large subscription, the search takes hours, not days."""
	import selectors
	cmd = ["gst-launch-1.0", "-v", "souphttpsrc", "location=" + adresaProba(sid, cheie), "!", "parsebin", "!", "fakesink"]
	try:
		p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
	except OSError:
		return None
	text, rez = b"", None
	limita = time.monotonic() + secunde
	sel = selectors.DefaultSelector()
	sel.register(p.stdout, selectors.EVENT_READ)
	try:
		while rez is None:
			ramas = limita - time.monotonic()
			if ramas <= 0 or not sel.select(ramas):
				break
			b = os.read(p.stdout.fileno(), 65536)
			if not b:
				break
			text = (text + b)[-262144:]
			if b"width=(int)" in b or b"width=(int)" in text[-70000:]:
				rez = capuri(text.decode("utf-8", "replace"))
	finally:
		sel.close()
		if p.poll() is None:
			p.kill()
		try:
			p.communicate(timeout=5)
		except Exception:
			pass
	return rez if rez is not None else capuri(text.decode("utf-8", "replace"))


def stare():
	with _lacat:
		return dict(_stare)


def deContinuat(acum=None):
	"""True when a search has not reached the end: there are unread candidates in the last ZILE_VALABIL days, but also some read ones (stopped by
	the user, by a pause, by a reboot). Manual start continues from there (start(all=False)); otherwise (nothing read yet, or everything read
	recently) it takes everything from the start."""
	lista = candidati()
	if not lista:
		return False
	vechi = rezultate()
	acum = int(acum or time.time())
	citite = sum(1 for c in lista if 0 <= acum - int((vechi.get("%s/%s" % (c[0], c[1])) or [0, 0, 0, 0, 0])[4]) < ZILE_VALABIL * 86400)
	return 0 < citite < len(lista)


def porneste(tot=False, citeste=None, asteapta=time.sleep):
	"""Starts the search on a thread (only once). all=True: also channels checked recently. -> False if already running or stopped."""
	global _fir, _opreste
	with _lacat:
		if _fir is not None:
			return False
		_opreste = False
		_stare.update({"lucreaza": True, "facute": 0, "total": 0, "gasite": 0, "hdr": 0, "mesaj": "", "inceput": int(time.time())})
		_fir = threading.Thread(target=_bucla, args=(tot, citeste or citesteCanal, asteapta), name="HdsIptv4K")
		_fir.daemon = True
		_fir.start()
	return True


def opreste():
	global _opreste
	_opreste = True


def deRulat(acum=None, ceas=time.monotonic):
	"""Weekly search is due (function started, sources, no full search for ZILE_VALABIL days, not in the pause after a
	search without any response)."""
	if not I.optiune("4k") or not I.areSurse():
		return False
	if _esecuri[0] and ceas() - _esecuri[1] < PAUZE_DUPA_ESEC_S[min(_esecuri[0], len(PAUZE_DUPA_ESEC_S)) - 1]:
		return False
	acum = acum or time.time()
	return not 0 <= acum - _oraUltima() < ZILE_VALABIL * 86400


T_OPRITA_PRIVIRE = N_("Oprită: te uiți la un canal de internet. Continuă data viitoare.")
T_GATA = N_("Gata.")
T_NU_RASPUNDE = C.E_NU_RASPUNDE      # same text as for playback, already translated.


def _bucla(tot, citeste, asteapta):
	global _fir
	try:
		# Standalone bouquets can also be scanned without a source registry.
		cu_registru = os.path.isfile(I._caleSurse())
		lista = candidati()
		# on Full HD receivers and pairs without 4K of 4K channels, after them; their results separately (see file header).
		in_lista = set((c[0], c[1]) for c in lista)
		perechi_lista = [c for c in candidatiPerechi() if (c[0], c[1]) not in in_lista]
		de_pereche = set((c[0], c[1]) for c in perechi_lista)
		vechi = dict(rezultate())
		vechi_p = dict(perechi())

		def _vechi(c):
			return (vechi_p if (c[0], c[1]) in de_pereche else vechi).get("%s/%s" % (c[0], c[1]))
		acum = int(time.time())
		de_facut = [c for c in lista + perechi_lista if tot or acum - int((_vechi(c) or [0, 0, 0, 0, 0])[4]) >= ZILE_VALABIL * 86400]
		# those that gave nothing last time, at the queue: a string of dead channels does not stop the search at PRIMELE_ESUATE
		de_facut.sort(key=lambda c: 1 if int((_vechi(c) or [1, 0, 0, 0, 1])[0]) == 0 else 0)
		with _lacat:
			_stare["total"] = len(de_facut)
		ids = {c[0] for c in lista}
		canale = _dinSurse(vechi, ids)
		pp = _dinSurse(vechi_p, ids | {c[0] for c in perechi_lista})
		intreaga = True
		intrerupta = False       # stopped by the user or because the user is watching: not an unanswered search
		reusite = 0
		for i, (sid, cheie, ref, nume) in enumerate(de_facut):
			if _opreste:
				intreaga, intrerupta = False, True
				break
			if omulSeUita():
				intreaga, intrerupta = False, True
				with _lacat:
					_stare["mesaj"] = T_OPRITA_PRIVIRE
				break
			c = citeste(sid, cheie)
			k = "%s/%s" % (sid, cheie)
			if omulSeUita():
				# user started a channel during the test: test aborted, not a result
				intreaga, intrerupta = False, True
				with _lacat:
					_stare["mesaj"] = T_OPRITA_PRIVIRE
				break
			# a channel that returned nothing (dead, server down, internet down) remains "unknown" with time 0: retried
			# next time, not counted as verified for a week
			tinta = pp if (sid, cheie) in de_pereche else canale
			if c:
				tinta[k] = [c["w"], c["h"], c["cod"], c["hdr"], int(time.time()), ref, nume]
			elif len(tinta.get(k) or ()) > 3 and tinta[k][0]:
				# responded another time: keep what was read then (a failed test does not remove it from "True 4K"), to be retried
				tinta[k] = list(tinta[k][:4]) + [0, ref, nume]
			else:
				tinta[k] = [0, 0, "", "", 0, ref, nume]
			if c:
				reusite += 1
			with _lacat:
				_stare["facute"] = i + 1
				_stare["gasite"] = sum(1 for v in canale.values() if v[0] >= LATIME_4K)
				_stare["hdr"] = sum(1 for v in canale.values() if v[3])
			if (i + 1) % SCRIE_LA == 0:
				_scrieRezultate(canale, pp=pp, verifica_surse=cu_registru)
			if not reusite and i + 1 >= PRIMELE_ESUATE:
				# all first attempts failed (account expired, server or internet down): do not cycle through the list in vain
				with _lacat:
					_stare["mesaj"] = T_NU_RASPUNDE
				break
			asteapta(PAUZA_S)
		if de_facut and not reusite and not intrerupta:
			intreaga = False      # nothing read (internet or server down): weekly search resumes, does not wait 7 days
			_esecuri[0], _esecuri[1] = _esecuri[0] + 1, time.monotonic()    # but after a pause (deRulat)
		elif reusite:
			_esecuri[0] = 0
		_scrieRezultate(canale, int(time.time()) if intreaga else None, pp, verifica_surse=cu_registru)
		with _lacat:
			if intreaga:
				_stare["mesaj"] = T_GATA
		try:
			from Components import HdsIptvLucru as L
			L.cere(L._REFACERE, True)   # "True 4K" and "HDR" groups in the IPTV root
		except Exception as e:
			print("[HdsIptv4K] buchetele: %s" % type(e).__name__)
	except Exception as e:
		print("[HdsIptv4K] cautarea: %s" % type(e).__name__)
	finally:
		with _lacat:
			_stare["lucreaza"] = False
			_fir = None
