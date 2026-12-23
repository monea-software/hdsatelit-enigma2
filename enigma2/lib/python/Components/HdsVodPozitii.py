# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Movies and series: where you left off (on movie and episode), what you watched, favorites, and tracks watched at last playback.

Everything stays in memory; flash (/etc/enigma2/hds_vod.json) is written only when something changes and at most once
every SCRIE_LA_S during playback, plus at movie stop. A small file, with a cap (MAX_POZITII, MAX_FAVORITE).
Title key: "<source>/<key>" (key = v<id>.<ext> for movie, e<id>.<ext> for episode, s<id> for series).
"""
import json
import os
import threading
import time

CALE = "/etc/enigma2/hds_vod.json"
SCRIE_LA_S = 300
MAX_POZITII = 300
MAX_FAVORITE = 500
MIN_POZITIE_S = 60              # under one minute is not "continue"
VAZUT_PROCENT = 0.94            # after this much (or with less than VAZUT_REST_S remaining) the movie is watched
VAZUT_REST_S = 240
_lacat = threading.Lock()
_date = None
_schimbat = False
_scris = time.monotonic()        # first write without "force" comes only after SCRIE_LA_S (not at the start of every movie)


def _gol():
	return {"v": 1, "poz": {}, "fav": {}}


def _curat(d):
	if not isinstance(d, dict):
		return _gol()
	rez = _gol()
	for camp in ("poz", "fav"):
		v = d.get(camp)
		if isinstance(v, dict):
			rez[camp] = dict((str(k)[:120], x) for k, x in v.items() if isinstance(x, dict))
	if isinstance(d.get("sursa"), str) and len(d["sursa"]) <= 40:
		rez["sursa"] = d["sursa"]
	if isinstance(d.get("vederi"), dict):
		rez["vederi"] = dict((str(k)[:400], x) for k, x in d["vederi"].items() if isinstance(x, dict))
	return rez


def _incarca():
	global _date
	if _date is None:
		try:
			with open(CALE, encoding="utf-8") as f:
				_date = _curat(json.load(f))
		except (IOError, OSError, ValueError):
			_date = _gol()
	return _date


def ultimaSursa():
	"""The source used last in "Movies and series" (TV and web page open on it), or ""."""
	with _lacat:
		return _incarca().get("sursa", "")


def puneSursa(sursa_id):
	global _schimbat
	with _lacat:
		d = _incarca()
		if sursa_id and d.get("sursa") != sursa_id:
			d["sursa"] = str(sursa_id)[:40]
			_schimbat = True


MAX_VEDERI = 60


def vedere(k):
	"""The order and the filters chosen for a library in the grid (Components/HdsVodBiblioteca.py): {"sort", "invers", "nevazute"...}"""
	with _lacat:
		return dict(_incarca().get("vederi", {}).get(k) or {})


def puneVedere(k, alese):
	global _schimbat
	with _lacat:
		v = _incarca().setdefault("vederi", {})
		v.pop(k, None)
		if alese:
			v[k] = dict(alese)
		while len(v) > MAX_VEDERI:
			del v[next(iter(v))]
		_schimbat = True


def cheie(sursa_id, cheie_titlu):
	return "%s/%s" % (sursa_id, cheie_titlu)


def _meta(meta):
	"""What is kept about title to appear in "Continue watching" without network."""
	meta = meta or {}
	rez = {}
	for k, maxim in (("nume", 200), ("poza", 1024), ("fundal", 1024), ("tip", 10), ("serial", 20), ("serial_nume", 200), ("sezon", 6), ("numar", 6)):
		v = meta.get(k)
		if isinstance(v, (str, int)) and str(v):
			rez[k] = str(v)[:maxim]
	return rez


def noteaza(k, pozitie_s, durata_s, meta=None, subtitrari=None, audio=None, forteaza=False):
	"""Current position (seconds). Writes to flash only on force (stop) or after SCRIE_LA_S from the last write."""
	global _schimbat
	from Components.HdsVod import activ
	if not activ("continua"):
		return
	try:
		pozitie_s, durata_s = max(0, int(pozitie_s)), max(0, int(durata_s or 0))
	except (TypeError, ValueError):
		return
	with _lacat:
		d = _incarca()
		vechi = d["poz"].get(k) or {}
		rand = dict(vechi, p=pozitie_s, d=durata_s or vechi.get("d", 0), t=int(time.time()))
		rand.update(_meta(meta))
		if durata_s and (pozitie_s >= durata_s * VAZUT_PROCENT or durata_s - pozitie_s <= VAZUT_REST_S):
			rand["vazut"] = 1
		if subtitrari is not None:
			rand["sub"] = [str(x)[:40] for x in subtitrari][:12]
		if audio is not None:
			rand["aud"] = [str(x)[:40] for x in audio][:12]
		if rand != vechi:
			d["poz"][k] = rand
			_schimbat = True
		if len(d["poz"]) > MAX_POZITII:
			for x in sorted(d["poz"], key=lambda x: d["poz"][x].get("t", 0))[:len(d["poz"]) - MAX_POZITII]:
				del d["poz"][x]
	if forteaza or time.monotonic() - _scris >= SCRIE_LA_S:
		scrie()


def pozitie(k):
	"""Second from where to continue, or 0 (new or watched to the end)."""
	with _lacat:
		r = _incarca()["poz"].get(k) or {}
	p = r.get("p", 0)
	from Components.HdsVod import activ
	if not activ("continua"):
		return 0
	return p if p >= MIN_POZITIE_S and not r.get("vazut") else 0


def stare(k):
	"""{p, d, watched, sub, aud} or {}."""
	with _lacat:
		return dict(_incarca()["poz"].get(k) or {})


def progres(k):
	"""0..1 for bar on poster: 1 = watched, 0 = not started."""
	r = stare(k)
	if r.get("vazut"):
		return 1.0
	if r.get("d") and r.get("p", 0) >= MIN_POZITIE_S:
		return min(1.0, float(r["p"]) / r["d"])
	return 0.0


def continua(sursa_id=None, maxim=30):
	"""What you started and didn't finish, most recent first: [(key, row)]. For series only the last episode remains."""
	from Components.HdsVod import activ
	if not activ("continua"):
		return []
	with _lacat:
		poz = dict(_incarca()["poz"])
	rez, seriale = [], set()
	for k, r in sorted(poz.items(), key=lambda x: -x[1].get("t", 0)):
		if sursa_id and not k.startswith(sursa_id + "/"):
			continue
		if r.get("vazut") or r.get("p", 0) < MIN_POZITIE_S:
			continue
		if r.get("serial"):
			if r["serial"] in seriale:
				continue
			seriale.add(r["serial"])
		rez.append((k, r))
		if len(rez) >= maxim:
			break
	return rez


def uita(k):
	global _schimbat
	with _lacat:
		if _incarca()["poz"].pop(k, None) is not None:
			_schimbat = True
	scrie()


def favorit(k):
	with _lacat:
		return k in _incarca()["fav"]


def comutaFavorit(k, meta=None):
	"""Add or remove; -> True if now favorite. Written immediately (user pressed a key)."""
	global _schimbat
	with _lacat:
		fav = _incarca()["fav"]
		if k in fav:
			del fav[k]
			acum = False
		else:
			fav[k] = dict(_meta(meta), t=int(time.time()))
			while len(fav) > MAX_FAVORITE:
				del fav[min(fav, key=lambda x: fav[x].get("t", 0))]
			acum = True
		_schimbat = True
	scrie()
	return acum


def favorite(sursa_id=None):
	with _lacat:
		fav = dict(_incarca()["fav"])
	return [(k, r) for k, r in sorted(fav.items(), key=lambda x: -x[1].get("t", 0)) if not sursa_id or k.startswith(sursa_id + "/")]


def scrie():
	global _schimbat, _scris
	with _lacat:
		if not _schimbat or _date is None:
			return
		text = json.dumps(_date, ensure_ascii=False, separators=(",", ":"))
		_schimbat = False
		_scris = time.monotonic()
	try:
		tmp = CALE + ".tmp"
		with open(tmp, "w", encoding="utf-8") as f:
			f.write(text)
		os.replace(tmp, CALE)
	except (IOError, OSError) as e:
		print("[HdsVodPozitii] nu pot scrie:", e)


def _pentruProbe():
	"""Tests on PC: memory from zero."""
	global _date, _schimbat, _scris
	_date, _schimbat, _scris = None, False, time.monotonic()
