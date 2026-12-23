# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# opensubtitles.py: OpenSubtitles.com source, through their official REST API v1 (https://api.opensubtitles.com/api/v1).
#
# Their rules, respected here:
# - an application key ("Api-Key"), of the project or written by the user. The key is not in the code: it comes from
#   download settings (accounts, encrypted) or from the FISIER_CHEIE file put by the image; without it the source does not search;
# - each user with their account (username, not e-mail address, and password); download requires the account (20 per day
#   with a free account, 1000 with VIP; counter resets at midnight UTC);
# - User-Agent "HDSatelit vX.Y"; at most 5 requests per second (retea.py); parameters in alphabetical order;
# - rare login: the token is kept for DURATA_JETON_S (20 hours, they give it for 24) in FISIER_JETON (/tmp, 0600, deleted at
#   reboot); after a 401 at login, no more attempts are made with the same data (their login limits);
# - download link expires in 3 hours: not kept, used on the spot;
# - on the free plan they can put an ad at the beginning or end of the subtitle (it is said in settings).
# Search: for a movie from a file by title, year and fingerprint; for a movie from a TV channel (tv.py) by imdb_id (number
# without "tt") or tmdb_id, then by title and year if there is nothing. In results: copy fps (for speed on TV) and the
# sign of auto-translated subtitles (ai_translated, machine_translated), put at the end of the list.
# Nothing from tokens, passwords or keys reaches the log.

import hashlib
import json
import os
import time

from .. import retea
from .. import limbi as LB
from . import EroareSursa, imdbBun, fpsDin

ID = "opensubtitles"
NUME = "OpenSubtitles.com"
ADRESA = "https://www.opensubtitles.com"
BAZA = "https://api.opensubtitles.com/api/v1"
FISIER_CHEIE = "/usr/share/hdsatelit/opensubtitles-aplicatie.key"
FISIER_JETON = "/tmp/hds-opensubtitles-jeton.json"
DURATA_JETON_S = 20 * 3600
MAX_REZULTATE = 60

_NEREUSITE = set()     # fingerprints (sha256) of login data rejected with 401: no more attempts


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def cheieAplicatie(conturi):
	cheie = (conturi or {}).get("os_cheie_aplicatie", "")
	if cheie:
		return cheie
	try:
		with open(FISIER_CHEIE, "r") as f:
			return f.read(256).strip()
	except (OSError, IOError):
		return ""


def configurat(conturi):
	return bool(cheieAplicatie(conturi))


def _antete(conturi, jeton=None):
	a = {"Api-Key": cheieAplicatie(conturi), "Accept": "application/json"}
	if jeton:
		a["Authorization"] = "Bearer %s" % jeton
	return a


def _amprentaCont(conturi):
	text = "%s\n%s" % ((conturi or {}).get("os_utilizator", ""), (conturi or {}).get("os_parola", ""))
	return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _citesteJeton(conturi, ceas=time.time):
	try:
		with open(FISIER_JETON, "r") as f:
			d = json.load(f)
		if d.get("cont") == _amprentaCont(conturi) and ceas() - float(d.get("t", 0)) < DURATA_JETON_S and d.get("jeton"):
			return d["jeton"], d.get("baza") or BAZA
	except (OSError, IOError, ValueError, TypeError, AttributeError):
		pass
	return None, None


def _scrieJeton(conturi, jeton, baza, ceas=time.time):
	try:
		fd = os.open(FISIER_JETON + ".nou", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(fd, "w") as f:
			json.dump({"cont": _amprentaCont(conturi), "jeton": jeton, "baza": baza, "t": ceas()}, f)
		os.replace(FISIER_JETON + ".nou", FISIER_JETON)
	except (OSError, IOError):
		pass


def uitaJetonul():
	"""When changing or deleting the account: the old token is no longer good."""
	try:
		os.unlink(FISIER_JETON)
	except OSError:
		pass
	_NEREUSITE.clear()


def autentifica(conturi):
	"""-> (token, base address) or raises EroareSursa. Reuses the remembered token."""
	if not configurat(conturi):
		raise EroareSursa(_t("An OpenSubtitles application key is required. Create one in your OpenSubtitles.com profile under API Consumers and enter it in subtitle download settings."))
	utilizator = (conturi or {}).get("os_utilizator", "")
	parola = (conturi or {}).get("os_parola", "")
	if not utilizator or not parola:
		raise EroareSursa(_t("Pentru descărcări de pe OpenSubtitles scrie în setări contul tău (gratuit)."))
	jeton, baza = _citesteJeton(conturi)
	if jeton:
		return jeton, baza
	amprenta = _amprentaCont(conturi)
	if amprenta in _NEREUSITE:
		raise EroareSursa(_t("OpenSubtitles nu a primit numele sau parola. Verifică-le în setări (numele de utilizator, nu adresa de e-mail)."))
	cod, antete, corp = retea.cerere("POST", BAZA + "/login", _antete(conturi), corp_json={"username": utilizator,
		"password": parola})
	d = retea.json_din(corp) or {}
	if cod in (400, 401):
		_NEREUSITE.add(amprenta)
		raise EroareSursa(_t("OpenSubtitles nu a primit numele sau parola. Verifică-le în setări (numele de utilizator, nu adresa de e-mail)."))
	if cod == 429:
		raise EroareSursa(_t("OpenSubtitles cere o pauză între autentificări. Încearcă peste un minut."))
	if cod != 200 or not d.get("token"):
		raise EroareSursa(_t("OpenSubtitles nu răspunde cum trebuie (cod %d).") % cod)
	baza = d.get("base_url") or ""
	baza = ("https://%s/api/v1" % baza) if baza and "/" not in baza else BAZA
	_scrieJeton(conturi, d["token"], baza)
	return d["token"], baza


def _limbiOs(limbi):
	coduri = []
	for c in limbi or ():
		d = LB.DOUA.get(c)
		if d == "pt":
			d = "pt-pt"
		if d and d not in coduri:
			coduri.append(d)
	return sorted(coduri)


def cauta(film, limbi, conturi, amprenta=None):
	if not configurat(conturi):
		raise EroareSursa(_t("An OpenSubtitles application key is required. Create one in your OpenSubtitles.com profile under API Consumers and enter it in subtitle download settings."))
	imdb = imdbBun(film.get("imdb"))
	tmdb = (u"%s" % (film.get("tmdb") or u"")).strip()
	if film.get("serial") and imdb and film.get("sezon") is not None:
		# series episode: SERIES ID (parent_imdb_id) with season and episode; without fallback to another type of search
		rez = _cauta({"languages": ",".join(_limbiOs(limbi)), "parent_imdb_id": int(imdb[2:]),
			"season_number": film["sezon"], "episode_number": film.get("episod")}, conturi)
		if rez:
			return rez
	elif imdb or tmdb.isdigit():
		# movie from a TV channel: by ID (imdb_id is the number without "tt"), then by title if there is nothing
		parametri = {"languages": ",".join(_limbiOs(limbi))}
		if imdb:
			parametri["imdb_id"] = int(imdb[2:])
		else:
			parametri["tmdb_id"] = int(tmdb)
		rez = _cauta(parametri, conturi)
		if rez:
			return rez
	parametri = {"languages": ",".join(_limbiOs(limbi)), "query": (film.get("titlu") or "").lower(),
		"year": film.get("an") or None, "moviehash": amprenta or None}
	if film.get("sezon") is not None:
		parametri["season_number"] = film["sezon"]
		parametri["episode_number"] = film.get("episod")
	return _cauta(parametri, conturi)


def _intSauNone(v):
	try:
		return int(v)
	except (TypeError, ValueError):
		return None


def _imdbSerie(detalii):
	"""IMDb ID of the series from the source fields (feature_details.parent_imdb_id), "tt..." or "" without it."""
	try:
		return "tt%07d" % int(detalii.get("parent_imdb_id"))
	except (TypeError, ValueError):
		return u""


def _cauta(parametri, conturi):
	cod, antete, corp = retea.cerere("GET", BAZA + "/subtitles", _antete(conturi), parametri)
	if cod == 401 or cod == 403:
		raise EroareSursa(_t("OpenSubtitles nu primește cheia aplicației (cod %d).") % cod)
	if cod == 429:
		raise EroareSursa(_t("Prea multe cereri către OpenSubtitles. Încearcă peste câteva secunde."))
	if cod != 200:
		raise EroareSursa(_t("OpenSubtitles nu răspunde cum trebuie (cod %d).") % cod)
	d = retea.json_din(corp) or {}
	rez = []
	for x in (d.get("data") or [])[:MAX_REZULTATE]:
		a = x.get("attributes") or {}
		fisiere = a.get("files") or []
		if not fisiere or not fisiere[0].get("file_id"):
			continue
		detalii = a.get("feature_details") or {}
		rez.append({"sursa": ID, "id": str(fisiere[0]["file_id"]), "limba": LB.canonic(a.get("language")) or "und",
			"nume": a.get("release") or fisiere[0].get("file_name") or detalii.get("title") or "",
			"descarcari": a.get("download_count"), "potrivire": bool(a.get("moviehash_match")),
			"surzi": bool(a.get("hearing_impaired")),
			"detalii": " ".join(str(v) for v in (detalii.get("title"), detalii.get("year")) if v),
			"fisier": fisiere[0].get("file_name") or "", "fps": fpsDin(a.get("fps")),
			"serie_imdb": _imdbSerie(detalii), "sezon": _intSauNone(detalii.get("season_number")),
			"episod": _intSauNone(detalii.get("episode_number")),
			"automata": bool(a.get("ai_translated") or a.get("machine_translated"))})
	return rez


def descarca(rezultat, conturi):
	jeton, baza = autentifica(conturi)
	cod, antete, corp = retea.cerere("POST", baza + "/download", _antete(conturi, jeton),
		corp_json={"file_id": int(rezultat["id"])})
	d = retea.json_din(corp) or {}
	if cod == 401:
		uitaJetonul()
		raise EroareSursa(_t("Autentificarea la OpenSubtitles a expirat. Încearcă din nou."))
	if cod == 406 or (cod == 200 and not d.get("link") and d.get("remaining") == 0):
		raise EroareSursa(_t("Ai ajuns la numărul de descărcări pe azi la OpenSubtitles (se reface la %s).") %
			(d.get("reset_time_utc") or d.get("reset_time") or _t("miezul nopții UTC")))
	if cod == 429:
		raise EroareSursa(_t("Prea multe cereri către OpenSubtitles. Încearcă peste câteva secunde."))
	if cod != 200 or not d.get("link"):
		raise EroareSursa(_t("OpenSubtitles nu a dat fișierul (cod %d).") % cod)
	cod2, antete2, octeti = retea.cerere("GET", d["link"], {"Accept": "*/*"})
	if cod2 != 200 or not octeti:
		raise EroareSursa(_t("Fișierul nu s-a putut aduce de la OpenSubtitles (cod %d).") % cod2)
	mesaj = ""
	if d.get("remaining") is not None:
		mesaj = _t("Descărcări rămase azi la OpenSubtitles: %s.") % d["remaining"]
	return octeti, d.get("file_name") or rezultat.get("fisier") or "subtitrare.srt", mesaj


def verifica(conturi):
	"""Authentication and download counter (for "Check")."""
	jeton, baza = autentifica(conturi)
	cod, antete, corp = retea.cerere("GET", baza + "/infos/user", _antete(conturi, jeton))
	d = (retea.json_din(corp) or {}).get("data") or {}
	if cod != 200:
		return _t("Contul OpenSubtitles merge.")
	nivel = _t("VIP") if d.get("vip") else _t("gratuit")
	return _t("Contul OpenSubtitles merge (%s). Descărcări rămase azi: %s din %s.") % (nivel,
		d.get("remaining_downloads", "?"), d.get("allowed_downloads", "?"))


def iesire(conturi):
	"""/logout when changing the account (the old token is no longer needed)."""
	jeton, baza = _citesteJeton(conturi)
	if jeton:
		try:
			retea.cerere("DELETE", baza + "/logout", _antete(conturi, jeton))
		except retea.EroareRetea:
			pass
	uitaJetonul()
