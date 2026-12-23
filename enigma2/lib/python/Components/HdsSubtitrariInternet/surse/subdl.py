# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# subdl.py: SubDL source, via their official API (https://api.subdl.com/api/v1/subtitles; files from
# https://dl.subdl.com). Their terms require each user to provide their own key (a free key is not shared between users) and prohibit
# requesting the SubDL account password: only the API key from the account panel is entered in settings. Search by title (and
# year, season, episode); for a movie on a TV channel (tv.py), first by imdb_id (with "tt") or tmdb_id (parameters from
# research; their documentation could not be read from PC, so not tested with their actual response); fps from the fps field
# (or framerate, when it is a number). The download provides a zip archive. The key goes into the request address (as required
# by the API), so the address is never written to the log.

from .. import retea
from .. import limbi as LB
from . import EroareSursa, imdbBun, fpsDin

ID = "subdl"
NUME = "SubDL"
ADRESA = "https://subdl.com"
BAZA = "https://api.subdl.com/api/v1/subtitles"
DESCARCARE = "https://dl.subdl.com"
MAX_REZULTATE = 30


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _cheie(conturi):
	return (conturi or {}).get("subdl_cheie", "")


def configurat(conturi):
	return bool(_cheie(conturi))


def _limbi(limbi):
	return ",".join(sorted(set(LB.DOUA[c].upper() for c in (limbi or ()) if c in LB.DOUA)))


def _cere(parametri, conturi):
	p = dict(parametri)
	p["api_key"] = _cheie(conturi)
	cod, antete, corp = retea.cerere("GET", BAZA, {"Accept": "application/json"}, p)
	d = retea.json_din(corp) or {}
	if cod in (401, 403) or d.get("error") == "not_authorized":
		raise EroareSursa(_t("SubDL nu primește cheia API. Verifică-o în setări."))
	if cod == 429:
		raise EroareSursa(_t("Prea multe cereri către SubDL. Încearcă mai târziu."))
	if cod != 200:
		raise EroareSursa(_t("SubDL nu răspunde cum trebuie (cod %d).") % cod)
	return d


def cauta(film, limbi, conturi, amprenta=None):
	if not configurat(conturi):
		raise EroareSursa(_t("Pentru SubDL scrie în setări cheia ta API (din panoul contului SubDL)."))
	imdb = imdbBun(film.get("imdb"))
	tmdb = (u"%s" % (film.get("tmdb") or u"")).strip()
	if film.get("serial") and imdb and film.get("sezon") is not None:
		# series episode: series ID with season and episode; results carry the series ID from the response
		d = _cere({"languages": _limbi(limbi), "subs_per_page": MAX_REZULTATE, "type": "tv", "imdb_id": imdb,
			"season_number": film["sezon"], "episode_number": film.get("episod")}, conturi)
		rez = _rezultate(d)
		serii = [str(x.get("imdb_id") or "") for x in (d.get("results") or []) if isinstance(x, dict)]
		for r in rez:
			r["serie_imdb"] = imdb if imdb in serii else ""
		if rez:
			return rez
	elif imdb or tmdb.isdigit():
		# movie from a TV channel: by ID (imdb_id with "tt", tmdb_id number), then by title if there is nothing
		parametri = {"languages": _limbi(limbi), "subs_per_page": MAX_REZULTATE, "type": "movie"}
		if imdb:
			parametri["imdb_id"] = imdb
		else:
			parametri["tmdb_id"] = tmdb
		rez = _rezultate(_cere(parametri, conturi))
		if rez:
			return rez
	parametri = {"film_name": film.get("titlu") or film.get("release") or "", "languages": _limbi(limbi),
		"subs_per_page": MAX_REZULTATE, "year": film.get("an") or None}
	if film.get("sezon") is not None:
		parametri.update({"type": "tv", "season_number": film["sezon"], "episode_number": film.get("episod")})
	else:
		parametri["type"] = "movie"
	return _rezultate(_cere(parametri, conturi))


def _intSauNone(v):
	try:
		return int(v)
	except (TypeError, ValueError):
		return None


def _rezultate(d):
	if d.get("status") is False:
		return []
	rez = []
	for x in (d.get("subtitles") or [])[:MAX_REZULTATE]:
		if not x.get("url"):
			continue
		rez.append({"sursa": ID, "id": str(x["url"]), "limba": LB.canonic(x.get("language") or x.get("lang")) or "und",
			"nume": x.get("release_name") or x.get("name") or "", "descarcari": None, "potrivire": False,
			"surzi": bool(x.get("hi")), "detalii": (x.get("author") or "")[:80],
			"fps": fpsDin(x.get("fps")) or fpsDin(x.get("framerate")), "serie_imdb": u"",
			"sezon": _intSauNone(x.get("season")), "episod": _intSauNone(x.get("episode"))})
	return rez


def descarca(rezultat, conturi):
	url = rezultat["id"]
	if not url.startswith("/"):
		raise EroareSursa(_t("SubDL a dat o adresă de fișier neașteptată."))
	cod, antete, corp = retea.cerere("GET", DESCARCARE + url, {"Accept": "*/*"})
	if cod != 200 or not corp:
		raise EroareSursa(_t("Fișierul nu s-a putut aduce de la SubDL (cod %d).") % cod)
	return corp, url.rsplit("/", 1)[-1] or "subdl.zip", ""


def verifica(conturi):
	_cere({"film_name": "test", "subs_per_page": 1}, conturi)
	return _t("Cheia SubDL merge.")
