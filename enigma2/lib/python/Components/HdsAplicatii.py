# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAplicatii: "Apps" menu (0.7.5), like on smart TVs: a grid of cards; each card is an app. The screen is
# Screens/HdsAplicatii.py, the web pair HdsWebControl/aplicatii_tv_web.py (/tv-apps). Here reside the
# parts without a screen (list, order, hiding, moving in the grid, key map, command line), so PC tests can
# use them directly. The module imports nothing from enigma2 at load.
#
# An app now is a SHORTCUT: a site for TV opened full-screen in the image browser (Plugins/Extensions/HdsNavigator,
# launcher module.MOD_APLICATIE). Shortcut fields: id short name (lowercase, digits,
#   hyphen): order, hiding, profile folder; title what is written on the card (service name,
#   untranslated); description a row for the band below the
#   grid (translated on display, N_ here); url opened address; agent FULL
#   user agent, or "tv" = the
#   TV's chosen in settings (agentTv); given (--agent) only when the engine program knows the option; addition
#             text added to the end of the engine
#   agent (--agent-added) when the full agent cannot be given; script key script put on the page
#   (--script), only when the program knows it and the file exists; keys key map (HARTI_TASTE),
#   translated by enigma2 before reaching the navigator; engine "wpe" (hds-navigator, in
#   image) or "chromium" (hds-chromium, separate package, when it exists); factory catalog preference.
#             The user can choose another browser for shortcuts. motor_obligatoriu: engine
#   requested by catalog; DRM Widevine requires Chromium, except for cards with "engine": "wpe" when our
#             navigator has the EME library (OCDM_WPE; WEB0512A, Netflix);
#   deviations "0" = our navigator starts with --no-site-deviations (WebKit no longer changes agent on some sites,
#             e.g., Firefox on www.netflix.com); empty = WebKit deviations remain, as before (WEB0512A); color
#   card background (#RRGGBB); poster = optional image in DOSAR_POSTERE/<id>.png. Only legal services,
# without commercial DRM: without Widevine/PlayReady they cannot be played, so they do not receive a card.
#
# A package can put in DOSAR_PACHETE a <id>.json file with the same fields (shortcut) or with the fields of an installable
# app (below); the card appears automatically, and upon package deletion it disappears.
#
# STORE (round 2, Eduard 13.11.2026 08:54: Kodi, HD Satelit Browser and our navigator "as apps", with Install
# / Update / Uninstall / Start). An installable app ("package" type) is a enigma2 plugin from our feed; the status
# is NOT kept separately: it is read at opening from the image's opkg catalog (Components/HdsPachete,
# same as Extensions: installed version, feed version, size) and from the plugin folder, so the app appears in the
# grid however it is installed (from card, from Extensions, from an .ipk file). Installation, update, and
# deletion pass through the image's usual path (Components/HdsExtensiiLucru: plan, HdsExtensiiActiune window
# with confirmation and progress, hds-extensii.log log; in web, /api/extensii-* routes). Installable app
# fields: id, title, description, color
#   like shortcuts (titlu_tradus "1": title goes through translation); package opkg name
#   (enigma2-plugin-*: image catalog shows only plugins); folder plugin folder under
#   Plugins/ (e.g., "Extensions/HdsMediaCenter"): plugin.py there = installed; start "module:function" called
#   with session (e.g., "Plugins.Extensions.HdsMediaCenter.plugin:porneste"); picture name of picture in plugin
#   folder (when installed); otherwise <id>.png from DOSAR_POSTERE (from image). Apps in the image ("image" type,
# e.g., navigator) have only "Start". Why the list is in the image and not a
# signed file downloaded from the feed (1f rule): the opkg catalog already comes from the feed (versions,
# sizes, updates), without new download, without new signature, and without fallback when network is missing;
# a new app without a new image comes as a package that puts <id>.json here.
#
# Key map (MOD_APLICATIE module): the navigator does not grab the remote control, and the enigma2 binding on
# all keys sends it to the navigator via the map. On TV apps ("tv" map): Back/RECALL arrives as Escape (that is how
# "back" works in YouTube for TV; the previous page in history would exit the app), colors, MENU, INFO and TEXT
# do not reach the navigator (they would open address bar, favorites, navigator menu), volume and mute remain
# with enigma2 (TASTE_ENIGMA2), EXIT and Back go back one step in the app.

import json
import hashlib
import os
import re
import sys

DOSAR_PACHETE = "/usr/share/enigma2/hds-aplicatii"
DOSAR_POSTERE = "/usr/share/enigma2/hds-aplicatii"     # card pictures (data/hds-aplicatii in image)
DOSAR_PLUGINURI = "/usr/lib/enigma2/python/Plugins"
DOSAR_DATE = "/home/root/.local/share/hds-aplicatii"
DOSAR_CACHE = "/tmp/hds-aplicatii-cache"

PROGRAME = {"wpe": "/usr/bin/hds-navigator", "chromium": "/usr/bin/hds-chromium"}
MOTOR_IMPLICIT = "wpe"

COLOANE = 4
RANDURI_VIZIBILE = 2

# Linux codes (input-event-codes.h)
KEY_ESC = 1
KEY_MUTE = 113
KEY_VOLUMEDOWN = 114
KEY_VOLUMEUP = 115
KEY_POWER = 116
KEY_REWIND = 168
KEY_FASTFORWARD = 208
KEY_MENU = 139
KEY_BACK = 158
KEY_EXIT = 174
KEY_INFO = 358
KEY_TEXT = 388
KEY_RED = 398
KEY_GREEN = 399
KEY_YELLOW = 400
KEY_BLUE = 401
KEY_LAST = 405
KEY_PREVIOUS = 412

# keys that remain with enigma2 while the application is on screen (link returns 0, so they go to the global map)
TASTE_ENIGMA2 = frozenset((KEY_VOLUMEUP, KEY_VOLUMEDOWN, KEY_MUTE))
OPRITA = None   # key does not reach anywhere

HARTI_TASTE = {
	# applications made for TV (YouTube TV and others like it): Back = Escape
	"tv": {
		KEY_FASTFORWARD: KEY_FASTFORWARD, KEY_REWIND: KEY_REWIND,
		KEY_BACK: KEY_ESC, KEY_LAST: KEY_ESC, KEY_PREVIOUS: KEY_ESC,
		KEY_RED: OPRITA, KEY_GREEN: OPRITA, KEY_YELLOW: OPRITA, KEY_BLUE: OPRITA,
		KEY_MENU: OPRITA, KEY_INFO: OPRITA, KEY_TEXT: OPRITA,
	},
	# regular sites (pages with links): Back = previous page, BLUE = indicator (as in browser)
	"pagina": {
		KEY_RED: OPRITA, KEY_GREEN: OPRITA, KEY_YELLOW: OPRITA,
		KEY_MENU: OPRITA, KEY_INFO: OPRITA,
	},
}


def N_(text):
	return text


# Shortcuts in the image. New ones are added here (or as a package, DOSAR_PACHETE), only with verified addresses.
SCURTATURI_IMAGINE = (
	{
		"id": "youtube",
		"titlu": "YouTube",
		"descriere": N_("YouTube pentru televizor. Te conectezi cu telefonul, la yt.be/activate."),
		"url": "https://www.youtube.com/tv",
		"agent": "tv",          # TV agent chosen in browser settings (default: the addition below)
		"adaos": "SMART-TV",
		"script": "",
		"taste": "tv",
		"motor": "wpe",
		"culoare": "#C4302B",
	},
	# Our sites in TV mode (Eduard, 13.11.2026 09:06): same site, ready for remote control (large letters, visible focus,
	# no ads) via ?tv=1 and HDS-TV addition to agent; key navigation is handled by the site's tv-mod.js (source: tools
	# repository, tools/mod-tv/). "page" map: Back = previous page, handled by browser (also works on a foreign site
	# opened from a link; from the first page it closes the application); OK on a box = enigma2 keyboard (test on test receiver).
	# 0.7.7 (TVR, Eduard 16.11.2026 13:09): HD Satelit news comes from our server (stb.hdsatelit.com/tv/), not
	# from www.hdsatelit.com: interface made for TV (no ads, no JavaScript, arrows, OK, Back), in menu language (browser
	# sends it in Accept-Language via --language), with translated articles; receiver no longer touches site hosting
	# (heavy pages crashed at 30s on weak receivers, and hosting security put some receivers on CAPTCHA). Server source:
	# tools repository, tools/stb/tv/.
	{
		"id": "hdsatelit",
		"titlu": "HD Satelit",
		"descriere": N_("Știrile HD Satelit pe televizor: satelit, cablu, operatori, receptoare."),
		"url": "https://stb.hdsatelit.com/tv/",
		"agent": "",
		"adaos": "HDS-TV",
		"script": "",
		"taste": "pagina",
		"motor": "wpe",
		"culoare": "#374EA1",
	},
	{
		"id": "satbase",
		"titlu": "SatBase",
		"descriere": N_("Frecvențele și canalele sateliților. Cauți cu tastatura de pe ecran."),
		"url": "https://satbase.hdsatelit.com/?tv=1",
		"agent": "",
		"adaos": "HDS-TV",
		"script": "",
		"taste": "pagina",
		"motor": "wpe",
		"culoare": "#0E8A7E",
	},
	{
		"id": "stb",
		"titlu": "HD Satelit E2",
		"descriere": N_("Imaginea HD Satelit: receptoarele, noutățile, ajutorul și forumul."),
		"url": "https://stb.hdsatelit.com/tv/imagine/",
		"agent": "",
		"adaos": "HDS-TV",
		"script": "",
		"taste": "pagina",
		"motor": "wpe",
		"culoare": "#6E4BD8",
	},
)

# DRM services (Eduard, 13.11.2026, via coordinator at 09:13: Widevine YES, module is brought by the user's receiver from Google,
# with license shown and accepted). "drm": "widevine" = only with Chromium engine (WPE does not have Widevine) and with
# module on receiver; without module, card offers "Install Widevine module" (INSTALATOR_WIDEVINE). Cards are HIDDEN
# ("visible": "0") until successful test on receiver; they are shown by a package from the feed that sets VISIBLE (without
# new image). Agent: Chrome for PC (their sites do not give playback for TV agents without their application). Prime
# Video and paid movies from YouTube DO NOT receive card (with L3 they give only SD quality).
AGENT_CHROME_PC = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/152.0.0.0 "
	"Safari/537.36")
SCURTATURI_DRM = (
	# WEB0512A (05.12.2026, TODO 05.12 12:42, AS470/AS463): Netflix starts in our browser (wpe engine, movie on board
	# decoder, like WVN1) where WebKit has EME library (OCDM_WPE); otherwise it remains HD Satelit Browser.
	# netflix-fara-vp9.js (added by hds-navigator r52) requests H.264 instead of VP9/AV1. Netflix page needs libsoup with all
	# zstd frames (libsoup .hds1), and movies from GNF0312A guard in WebKit; both come with the rare WebKit series, that's
	# why the card remains hidden ("visible": "0") until then.
	{"id": "netflix", "titlu": "Netflix", "url": "https://www.netflix.com/browse", "drm": "widevine", "vizibil": "0",
		"descriere": N_("Contul tău Netflix, în navigatorul HD Satelit Browser, cu modulul Widevine. Cel mult 720p."),
		"agent": AGENT_CHROME_PC, "taste": "pagina", "motor": "wpe", "script": "netflix-fara-vp9.js", "culoare": "#B20710"},
	{"id": "disney-plus", "titlu": "Disney+", "url": "https://www.disneyplus.com/", "drm": "widevine", "vizibil": "0",
		"descriere": N_("Contul tău Disney+, în navigatorul HD Satelit Browser, cu modulul Widevine. Cel mult 720p."),
		"agent": AGENT_CHROME_PC, "taste": "pagina", "motor": "chromium", "script": "servicii-taste.js", "culoare": "#0B2C6B"},
	{"id": "hbo-max", "titlu": "HBO Max", "url": "https://play.hbomax.com/", "drm": "widevine", "vizibil": "0",
		"descriere": N_("Contul tău HBO Max, în navigatorul HD Satelit Browser, cu modulul Widevine. Cel mult 720p."),
		"agent": AGENT_CHROME_PC, "taste": "pagina", "motor": "chromium", "script": "servicii-taste.js", "culoare": "#2A1B7A"},
	{"id": "skyshowtime", "titlu": "SkyShowtime", "url": "https://www.skyshowtime.com/", "drm": "widevine", "vizibil": "0",
		"descriere": N_("Your SkyShowtime account in HD Satelit Browser with Widevine."),
		"agent": AGENT_CHROME_PC, "taste": "pagina", "motor": "chromium", "script": "servicii-taste.js", "culoare": "#185D73"},
)
# Widevine module and its installer (coordinator, 13.11.2026 09:30): ONE path, common for HD Satelit Browser
# (--widevine-cdm-path) and Media Center (link from its cdm folder, made by KOD package); installer is
# Components/HdsWidevine.install(session, ready=None) (Google license shown and accepted, then download; KOD writes it).
WIDEVINE_CAI = ("/home/root/.local/share/widevine/libwidevinecdm.so",)
# WVN1/WEB0512A: our browser's EME library (libocdm1 package, brought by WebKit with EME on ARM). Where it exists,
# Widevine cards with "engine": "wpe" start in hds-navigator, without HD Satelit Browser.
OCDM_WPE = "/usr/lib/libocdm.so.1"
INSTALATOR_WIDEVINE = "Components.HdsWidevine:instaleaza"     # function(session, ready) that shows license and downloads
VIZIBILE = DOSAR_PACHETE + "/vizibile.json"                    # {"netflix": true, ...} added by a package from the feed
CERE_WIDEVINE = "widevine"     # card status: service requires module, which is missing
TEXT_CERE_WIDEVINE = N_("Cere modulul Widevine")
TEXT_FARA_INSTALATOR_WIDEVINE = N_("Modulul Widevine nu se poate instala încă din acest receptor. Urmărește noutățile de pe forum.")


def widevinePrezent(exista=os.path.exists):
	return any(exista(c) for c in WIDEVINE_CAI)


def vizibilePrinFeed(fisier=None, masina=None):
	"""IDs shown by the package from the feed (VISIBLE); {} without file or with corrupted file."""
	try:
		with open(fisier or VIZIBILE, "rb") as f:
			d = json.loads(f.read(16 * 1024).decode("utf-8"))
	except (IOError, OSError, ValueError, UnicodeDecodeError):
		return {}
	if not isinstance(d, dict):
		return {}
	# Only read the machine identity if there are services to match.
	if "schema" in d:
		if not isinstance(d.get("servicii"), dict) or not d["servicii"]:
			return {}
		if masina is None:
			from Components.HdsPlatforma import masinaDinReguli
			masina = masinaDinReguli()
		if type(d.get("schema")) is not int or d["schema"] != 1 or not masina or d.get("masina") != masina:
			return {}
		d = d["servicii"]
	return dict((k, True) for k, v in d.items() if isinstance(k, str) and v is True)


def instaleazaWidevine(session, gata=None, importa=None):
	"""Starts module installation (INSTALATOR_WIDEVINE: license, acceptance, download); None if it started, otherwise
	text for the user."""
	modul, functie = INSTALATOR_WIDEVINE.split(":", 1)
	try:
		if importa is None:
			import importlib
			importa = importlib.import_module
		f = getattr(importa(modul), functie)
	except Exception:
		return TEXT_FARA_INSTALATOR_WIDEVINE
	f(session, gata)
	return None


# Text under the card when video playback is missing from the engine (image's WPE is built without video until the batch
# that brings it): interface works, movies do not. Shown only on applications that need video.
CER_VIDEO = frozenset(("youtube",))
STARE_FARA_VIDEO = N_("Fără filme încă")    # sub card (scurt, incape)
TEXT_FARA_VIDEO = N_("Filmele nu pornesc încă: redarea video vine cu actualizarea navigatorului.")   # in the bottom band

_ID_BUN = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
_CULOARE_BUNA = re.compile(r"^#[0-9a-fA-F]{6}$")
CAMPURI = ("id", "titlu", "descriere", "url", "agent", "adaos", "script", "taste", "motor", "motor_obligatoriu", "culoare", "drm", "vizibil",
	"dupa", "abateri")


def scurtaturaBuna(s):
	"""Cleaned shortcut (new dict) or None if it cannot be used: clean id, http(s) address, no control characters
	in texts (they go to the browser command line)."""
	if not isinstance(s, dict):
		return None
	r = {}
	for k in CAMPURI:
		v = s.get(k, "")
		if v is None:
			v = ""
		if not isinstance(v, str):
			return None
		if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in v):
			return None
		r[k] = v.strip()
	if not _ID_BUN.match(r["id"]) or not r["titlu"]:
		return None
	if not (r["url"].startswith("https://") or r["url"].startswith("http://")):
		return None
	if r["taste"] not in HARTI_TASTE:
		r["taste"] = "tv"
	if r["motor"] not in PROGRAME:
		r["motor"] = MOTOR_IMPLICIT
	if r["motor_obligatoriu"] and r["motor_obligatoriu"] not in PROGRAME:
		return None
	if not _CULOARE_BUNA.match(r["culoare"]):
		r["culoare"] = "#374EA1"
	if r["drm"] not in ("", "widevine"):
		return None
	r["vizibil"] = "0" if r["vizibil"] == "0" else "1"
	r["abateri"] = "0" if r["abateri"] == "0" else ""
	if r["script"] and ("/" in r["script"] or r["script"].startswith(".")):
		r["script"] = ""   # only a filename from the scripts folder, not a path
	return r


def aplicatiiDinPachete(dosar=None):
	"""Shortcuts added by packages from the feed (one <id>.json each); corrupted ones are skipped."""
	dosar = dosar or DOSAR_PACHETE
	r = []
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return r
	for n in nume:
		if not n.endswith(".json") or n == "vizibile.json":
			continue
		try:
			with open(os.path.join(dosar, n), "rb") as f:
				date = json.loads(f.read(64 * 1024).decode("utf-8"))
		except (IOError, OSError, ValueError, UnicodeDecodeError):
			continue
		s = magazinBun(date) if isinstance(date, dict) and date.get("pachet") else scurtaturaBuna(date)
		if s is not None:
			s["din_pachet"] = "1"
			r.append(s)
	return r


def toate(dosar=None):
	"""All known applications, in factory order: shortcuts from image, applications from image and installable
	ones, then those from packages (no duplicates)."""
	r, vazute = [], set()
	din_imagine = ([scurtaturaBuna(x) for x in SCURTATURI_IMAGINE] + [magazinBun(x) for x in MAGAZIN_IMAGINE] +
		[scurtaturaBuna(x) for x in SCURTATURI_DRM])
	for s in din_imagine + aplicatiiDinPachete(dosar):
		if s is not None and s["id"] not in vazute:
			vazute.add(s["id"])
			r.append(s)
	if dosar is None:
		candidati = pluginuriPentruAplicatii()
		if candidati:
			favorite = listaId(initConfig().favorite.value)
			r.extend(a for a in candidati if a["id"] in favorite)
	return r


def pluginuriPentruAplicatii(pluginuri=None):
	"""Already loaded extension descriptors; without importing or modifying them."""
	try:
		from Components import HdsExtensiiLucru as L
		if pluginuri is None:
			from Components.PluginComponent import plugins
			pluginuri = L.unulPePlugin(L.pluginuriDeDeschis(plugins), plugins)
		rez = []
		for p in pluginuri:
			cheie = L.idPlugin(getattr(p, "path", ""))
			if not cheie:
				continue
			ident = "plugin-" + hashlib.sha256(cheie.encode("utf-8")).hexdigest()[:16]
			rez.append({"id": ident, "fel": FEL_IMAGINE, "titlu": p.name,
				"descriere": getattr(p, "description", "") or "", "culoare": "#374EA1",
				"plugin_favorit": True, "_plugin": p})
		return rez
	except ImportError:
		return []


def salveazaPluginFavorit(ident, da=True):
	if not any(a["id"] == ident for a in pluginuriPentruAplicatii()):
		return False
	c = initConfig()
	valori = listaId(c.favorite.value)
	if da and ident not in valori:
		valori.append(ident)
	elif not da and ident in valori:
		valori.remove(ident)
	c.favorite.value = textId(valori)
	c.favorite.save()
	return True


# ------------------------------------------------------------ store: installable applications

FEL_SCURTATURA, FEL_PACHET, FEL_IMAGINE = "scurtatura", "pachet", "imagine"
# store statuses; None = card is not shown (neither installed, nor in feed)
INSTALAT, ACTUALIZARE, DISPONIBIL = "instalat", "actualizare", "disponibil"
# Web browser on receivers without it in the image (NVM, 0.7.7: Vu+ Solo SE and other MIPS with small internal memory): "Web
# browser" card remains visible; CERE_NAVIGATOR = can be installed from feed (OK installs it, without another question, via
# Components/HdsLimbaRestaurare.cereNavigator, like OCR), NU_INCAPE = free space in root is too small (card says it before
# OK, with numbers, in the bottom bar). After installation the card switches itself to Installed and shortcuts appear.
CERE_NAVIGATOR, NU_INCAPE = "navigator", "nu-incape"
TEXTE_STARE = {
	"widevine": N_("Cere modulul Widevine"),
	INSTALAT: N_("Instalat"),
	ACTUALIZARE: N_("Actualizare disponibilă"),
	DISPONIBIL: N_("Disponibil"),
	CERE_NAVIGATOR: N_("Disponibil"),
	NU_INCAPE: N_("Nu încape"),
}

MAGAZIN_IMAGINE = (
	{
		"id": "iptv",
		"fel": FEL_IMAGINE,
		"titlu": N_("IPTV (M3U / Stalker / Xtream)"),
		"titlu_tradus": "1",
		"descriere": N_("Add or manage your internet TV playlists and accounts."),
		"pornire": "Screens.IptvSetup:deschideDinAplicatii",
		"culoare": "#237B67",
	},
	# 0.7.8 (CR3, Eduard 16.11.2026 16:25 and 18.11.2026: "cannot find movies and series menu"): image screen
	# Screens/HdsFilmeSeriale (until now only in Settings > Internet sources) as application; works even without browser
	# (Vu+ Solo SE). Title and description are those of the menu entry (already translated).
	{
		"id": "filme-seriale",
		"fel": FEL_IMAGINE,
		"titlu": N_("Filme și seriale"),
		"titlu_tradus": "1",
		"descriere": N_("Alegi ce vrei să urmărești din catalogul contului tău de televiziune prin internet."),
		"pornire": "Screens.HdsFilmeSeriale:deschide",
		"culoare": "#7A2E8E",
	},
	{
		"id": "navigator",
		"fel": FEL_IMAGINE,
		"titlu": N_("Navigator web"),
		"titlu_tradus": "1",
		"descriere": N_("Navigatorul imaginii: orice pagină web, cu telecomanda. EXIT te întoarce aici."),
		"pornire": "Plugins.Extensions.HdsNavigator.plugin:deschideNavigator",
		"program": "/usr/bin/hds-navigator",
		"culoare": "#2D5BA8",
	},
	# NSF0512A (Eduard 05.12.2026 13:23: browser on weak receivers, "to run from their receivers", without server): small
	# web browser (NetSurf on framebuffer: netsurf-fb package and HdsNavigatorMic plugin, in the feed of all
	# architectures). On receivers without the big browser the card is proposed (Available, OK installs it); where
	# /usr/bin/hds-navigator (fara_program) exists it is shown only after the user installs it from Extensions (Eduard 05.12
	# 22:09: two cards, the small one extra). The "Web browser" card above remains unchanged (on MIPS OK still installs the
	# big one on stick, NAV8). The package also puts the card in DOSAR_PACHETE (navigator-mic.json), for images without the row.
	{
		"id": "navigator-mic",
		"fel": FEL_PACHET,
		"titlu": N_("Navigator web mic"),
		"titlu_tradus": "1",
		"descriere": N_("Pagini web simple, direct pe receptor: săgețile mută săgeata, OK deschide, VERDE scrii adresa, EXIT ieși."),
		"pachet": "enigma2-plugin-extensions-hdsnavigatormic",
		"dosar": "Extensions/HdsNavigatorMic",
		"pornire": "Plugins.Extensions.HdsNavigatorMic.plugin:porneste",
		"fara_program": "/usr/bin/hds-navigator",
		"culoare": "#3A6EA5",
	},
	{
		"id": "hdsatelit-browser",
		"fel": FEL_PACHET,
		"titlu": "HD Satelit Browser",
		"descriere": N_("Navigatorul HD Satelit construit din sursele Chromium, pe tot ecranul, cu telecomanda."),
		"pachet": "enigma2-plugin-extensions-hdsatelit-browser",
		"dosar": "Extensions/HdsatelitBrowser",
		"pornire": "Plugins.Extensions.HdsatelitBrowser.plugin:porneste",
		"poza": "plugin_mare.png",
		"culoare": "#0E7C86",
	},
	{
		"id": "media-center",
		"fel": FEL_PACHET,
		# Kodi brand policy (kodi.wiki, Official:Distribution_Policy): modified versions without XBMC Foundation
		# approval do not use the logo. Eduard (13.11, via coordinator 09:13): name "Media Center", our neutral
		# picture, "Powered by Kodi" in description, with brand note (required by policy at first use).
		"titlu": "Media Center",
		"descriere": N_("Filme, muzică și poze de pe stick, disc sau din rețea, pe tot ecranul."),
		"dupa": "Powered by Kodi®. Kodi® is a registered trademark of the XBMC Foundation.",
		"pachet": "enigma2-plugin-extensions-hdsmediacenter",
		"dosar": "Extensions/HdsMediaCenter",
		"pornire": "Plugins.Extensions.HdsMediaCenter.plugin:porneste",
		"culoare": "#1F3A5F",
	},
	# CTV1 (Eduard, 26.11.2026 22:02 and 22:49): "Legal Online TV Channels", list of free TV channels from external feed Monea
	# Software, as an application with Install / Installed. The package puts the same card in DOSAR_PACHETE (with it the card appears
	# after installation even without this row); the row here shows it EVEN BEFORE, when the package is only in the feed.
	{
		"id": "legal-online-tv",
		"fel": FEL_PACHET,
		"titlu": "Legal Online TV Channels",
		"descriere": N_("Canale TV gratuite de pe internet, din paginile oficiale ale televiziunilor, verificate la două zile."),
		"pachet": "enigma2-plugin-extensions-legalonlinetv",
		"dosar": "Extensions/LegalOnlineTV",
		"pornire": "Plugins.Extensions.LegalOnlineTV.plugin:porneste",
		"culoare": "#0B7A55",
	},
	# RAD1 (Eduard, 26.11.2026 23:42): "Our online radio to be installed also in and from Applications": RadioOnline
	# plugin from Monea Software external feed, with Install / Installed and start from card.
	{
		"id": "radio-online",
		"fel": FEL_PACHET,
		"titlu": N_("Radio online"),
		"titlu_tradus": "1",
		"descriere": N_("Posturi de radio de pe internet"),
		"pachet": "enigma2-plugin-extensions-radioonline",
		"dosar": "Extensions/RadioOnline",
		"pornire": "Plugins.Extensions.RadioOnline.plugin:_porneste",
		"poza": "plugin.png",
		"culoare": "#B4442E",
	},
)

_PORNIRE_BUNA = re.compile(r"^Plugins(\.[A-Za-z_][A-Za-z0-9_]*)+:[A-Za-z_][A-Za-z0-9_]*$")
# 0.7.8 (CR3): applications in the image (FEL_IMAGINE) can also start an image screen (Screens.<Module>:<function>)
_PORNIRE_ECRAN = re.compile(r"^Screens\.[A-Za-z_][A-Za-z0-9_]*:[A-Za-z_][A-Za-z0-9_]*$")
_DOSAR_BUN = re.compile(r"^(Extensions|SystemPlugins)/[A-Za-z0-9_]+$")
_NUME_PACHET_BUN = re.compile(r"^enigma2-plugin-[a-z0-9][a-z0-9.+-]*$")
_POZA_BUNA = re.compile(r"^[A-Za-z0-9_.-]+\.(png|jpg)$")


def magazinBun(s):
	"""Cleaned store application (new dict) or None: clean id, start a module from Plugins, package an enigma2 plugin,
	folder and picture without paths."""
	if not isinstance(s, dict):
		return None
	r = {}
	for k in ("id", "titlu", "descriere", "culoare", "fel", "pachet", "dosar", "pornire", "poza", "program", "titlu_tradus",
			"dupa", "vizibil", "fara_program"):
		v = s.get(k, "")
		if v is None:
			v = ""
		if not isinstance(v, str) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in v):
			return None
		r[k] = v.strip()
	r["fel"] = r["fel"] if r["fel"] in (FEL_PACHET, FEL_IMAGINE) else FEL_PACHET
	pornire_buna = _PORNIRE_BUNA.match(r["pornire"]) or (r["fel"] == FEL_IMAGINE and _PORNIRE_ECRAN.match(r["pornire"]))
	if not _ID_BUN.match(r["id"]) or not r["titlu"] or not pornire_buna:
		return None
	if r["fel"] == FEL_PACHET and not (_NUME_PACHET_BUN.match(r["pachet"]) and _DOSAR_BUN.match(r["dosar"])):
		return None
	if r["poza"] and not _POZA_BUNA.match(r["poza"]):
		r["poza"] = ""
	if not _CULOARE_BUNA.match(r["culoare"]):
		r["culoare"] = "#374EA1"
	return r


def fel(a):
	return a.get("fel") or FEL_SCURTATURA


def pluginInstalat(a, exista=os.path.exists, si_pyc=True):
	"""Application plugin folder has plugin.py (or plugin.pyc, when si_pyc): plugin is on receiver. Warning:
	enigma2 leaves plugin.pyc in folder after opkg removes the package (compiled file is not the package's), so .pyc
	matters only when opkg catalog is not read yet."""
	if not a.get("dosar"):
		return False
	baza = DOSAR_PLUGINURI + "/" + a["dosar"] + "/plugin."
	return exista(baza + "py") or (si_pyc and exista(baza + "pyc"))


def youtubeNativ(exista=os.path.exists):
	"""True when native YouTube screen is in the image (YTN1)"""
	baza = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Screens", "HdsYouTube.")
	return exista(baza + "py") or exista(baza + "pyc")


def stareMagazin(a, catalog=None, exista=os.path.exists, *, prin_feed=None):
	"""INSTALLED / UPDATE / AVAILABLE, or None when card is not shown. Shortcuts are INSTALLED when the program
	they start with is on the receiver (program(): their engine or image browser); without any (Vu+ Solo SE and other
	MIPS, where browser is not in image, SNV 0.7.6) it is not shown, like the menu entry. Browser card without program
	remains visible, with CERE_NAVIGATOR (OK installs it from feed) or NU_INCAPE (NVM 0.7.7). `catalog`:
	Components/HdsPachete.Catalog (None while not read: then only what is seen on disk). fara_program
	(NSF0512A; Eduard 05.12 22:09): when that program exists (small browser next to big browser) the card is no longer
	proposed as Available, but is shown if the package is installed (from Extensions), next to the big one's card."""
	f = fel(a)
	# The engines supplied for the receiver use Linux ABI and framebuffer devices.
	# The common catalog is not a Windows installation of these programs.
	if (sys.platform == "win32" or os.environ.get("HDS_PROGRAM") == "linux" or os.path.exists("/etc/hdsatelit-os")) and \
			a.get("id") in ("navigator", "navigator-mic", "hdsatelit-browser"):
		return None
	if a.get("vizibil") == "0":
		if prin_feed is None:
			prin_feed = vizibilePrinFeed()
		if not prin_feed.get(a.get("id")):
			return None
	numai_instalat = bool(a.get("fara_program") and exista(a["fara_program"]))
	pachet = pachetDinCatalog(a, catalog)
	if a.get("id") in ("navigator", "youtube") and pachet is not None:
		if pachet.instalat:
			return ACTUALIZARE if pachet.actualizare else INSTALAT
		if a.get("id") == "youtube" and pachet.se_poate_instala:
			return DISPONIBIL
	if a.get("id") == "youtube" and youtubeNativ(exista):
		# YTN9 (0.8.0, Eduard 26.11 21:50): native YouTube (Screens/HdsYouTube) does not require the browser, so the card is
		# shown even on receivers without browser (ZGEMMA H8, Vu+ Solo SE and other MIPS)
		return INSTALAT
	if f == FEL_SCURTATURA:
		if not exista(program(a, exista)[1]):
			return None
		if a.get("drm") == "widevine":
			if motorObligatoriu(a, exista) == "chromium" and not exista(PROGRAME["chromium"]):
				return None          # WPE without EME library does not have Widevine: without HD Satelit Browser it is not shown
			if not widevinePrezent(exista):
				return CERE_WIDEVINE
		return INSTALAT
	if f == FEL_IMAGINE:
		if not a.get("program") or exista(a["program"]):
			return INSTALAT
		if a.get("id") == "navigator" and a["program"] == PROGRAME["wpe"]:
			# ZGEMMA H8 (ZGA1): machine feeds do not have hds-navigator, so the card is not shown (without "Available ~170 MB")
			if navigatorInFeed() is False:
				return None
			return stareNavigatorLipsa()
		return None
	p = catalog.pachete.get(a["pachet"]) if catalog is not None else None
	if p is not None and p.actualizare:
		return ACTUALIZARE
	# with catalog read, opkg decides (installed from card, from Extensions or from an .ipk: all go through
	# opkg); folder counts only for a plugin put by hand (unknown to opkg) and only after plugin.py
	if p is not None:
		instalat = p.instalat
	elif catalog is not None:
		instalat = pluginInstalat(a, exista, si_pyc=False)
	else:
		instalat = pluginInstalat(a, exista)
	if instalat:
		return INSTALAT
	if numai_instalat:
		return None
	if p is not None and p.se_poate_instala:
		return DISPONIBIL
	return None


def locNavigator():
	"""(required, free) in bytes (Components/HdsLimbaRestaurare.locNavigator); (0, None) when it cannot be found"""
	try:
		from Components import HdsLimbaRestaurare
	except ImportError:
		return 0, None
	return HdsLimbaRestaurare.locNavigator()


LISTE_OPKG = "/var/lib/opkg/lists"
PACHET_NAVIGATOR = b"hds-navigator"
_NAVIGATOR_FEED = {}     # list sign (name, mtime, size) -> True/False


def navigatorInFeed(dosar=None):
	"""True / False after lists downloaded by opkg update (a "Package: hds-navigator" stanza), None without any list.
	Result is kept as long as lists remain the same (card is rebuilt often)."""
	dosar = dosar or LISTE_OPKG
	try:
		nume = sorted(os.listdir(dosar))
	except OSError:
		return None
	semn = []
	for n in nume:
		cale = os.path.join(dosar, n)
		try:
			st = os.stat(cale)
		except OSError:
			continue
		if os.path.isfile(cale):
			semn.append((n, int(st.st_mtime), st.st_size))
	if not semn:
		return None
	semn = (dosar, tuple(semn))
	if semn in _NAVIGATOR_FEED:
		return _NAVIGATOR_FEED[semn]
	cauta = re.compile(rb"(?m)^Package:[ \t]*" + re.escape(PACHET_NAVIGATOR) + rb"[ \t\r]*$")
	gasit = False
	for n, _m, _s in semn[1]:
		try:
			with open(os.path.join(dosar, n), "rb") as f:
				if cauta.search(f.read(64 * 1024 * 1024)):
					gasit = True
					break
		except (IOError, OSError):
			continue
	_NAVIGATOR_FEED.clear()
	_NAVIGATOR_FEED[semn] = gasit
	return gasit


def _restaurare():
	try:
		from Components import HdsLimbaRestaurare
		return HdsLimbaRestaurare
	except ImportError:
		return None


def stareNavigatorLipsa():
	"""CERE_NAVIGATOR or NU_INCAPE for the navigator card when the program is missing. NAV8 (0.8.0, Eduard 26.11.2026 07:50):
	when it doesn't fit in internal memory, it installs on a USB stick or disk ext4 (CERE_NAVIGATOR, card says where); NU_INCAPE
	only without any space (card says which stick is needed) or when the stick with the navigator is not inserted. The
	navigator from a stick inserted just now (mounted after interface boot) links here and the card switches to Installed."""
	L = _restaurare()
	if L is None:
		trebuie, liber = locNavigator()
		return NU_INCAPE if liber is not None and liber < trebuie else CERE_NAVIGATOR
	S = L._stick()
	if S.idLegat() and S.gasesteStick():
		S.repara()
		if os.access(PROGRAME["wpe"], os.X_OK):
			return INSTALAT
	if L.navigatorDinCompletari():
		# CAN2112B: OK installs it on the stick or, without one, opens the screen where the user chooses
		return CERE_NAVIGATOR
	_trebuie, liber = locNavigator()
	return CERE_NAVIGATOR if L.planNavigator(liber_intern=liber)["unde"] in (S.INTERN, S.STICK) else NU_INCAPE


def sufixNavigator(stare_):
	"""What is added to the browser card that can be installed (TV and web page): size and where it goes
	("~170 MB · on stick (/media/hdd)")"""
	if stare_ != CERE_NAVIGATOR:
		return ""
	trebuie, _liber = locNavigator()
	L = _restaurare()
	# The screen of the additions says the measured size; this one is only an estimate with a reserve.
	text = " · ~%d MB" % (trebuie // 1048576) if trebuie and (L is None or not L.navigatorDinCompletari()) else ""
	unde = L.textUndeNavigator() if L is not None else ""
	return text + (" · " + unde if unde else "")


def notaNavigator(a):
	"""Explanation in bottom bar (and web page) for browser card that does not fit: numbers and what works"""
	if a.get("id") != "navigator" or a.get("stare") != NU_INCAPE:
		return ""
	trebuie, liber = locNavigator()
	try:
		from Components import HdsLimbaRestaurare
		return HdsLimbaRestaurare.textNavigatorNuIncape(trebuie, liber or 0)
	except ImportError:
		return ""


def instaleazaNavigator(session):
	"""OK on the missing navigator card (TV and web page): installation from the signed feed
	(HdsLimbaRestaurare.cereNavigator). None if it started (messages are given by the installer), otherwise text for the human."""
	try:
		from Components import HdsLimbaRestaurare
	except ImportError:
		return TEXT_NAVIGATOR_FARA_INSTALATOR
	return HdsLimbaRestaurare.cereNavigator(session)


def alegeLocul(session, inchis):
	"""CAN2112B, OK on TV on the card of the missing browser: on an image that keeps it for the stick, without a stick, opens the
	screen where the user puts it in internal memory or reads which stick is needed. False = instaleazaNavigator() does it."""
	L = _restaurare()
	if L is None or not L.navigatorDinCompletari():
		return False
	from Components import HdsCompletariAutomate
	if HdsCompletariAutomate.stickBun():
		return False
	HdsCompletariAutomate.arata(session, "navigator", inchis)
	return True


TEXT_NAVIGATOR_FARA_INSTALATOR = N_("Navigatorul web nu se poate instala din acest receptor.")
TEXT_NAVIGATOR_PORNIT = N_("Se instalează navigatorul web. Durează câteva minute; un mesaj îți spune când e gata.")


PACHETE_GESTIONABILE = {"navigator": "hds-navigator", "youtube": "enigma2-hdsatelit-youtube"}


def numePachet(a):
	return PACHETE_GESTIONABILE.get(a.get("id"), a.get("pachet") or "")


def pachetDinCatalog(a, catalog):
	return catalog.pachete.get(numePachet(a)) if catalog is not None else None


# Match installed extensions by directory, independent of translation or display name.
_ICOANE_PLUGIN = {a["dosar"]: a["id"] for a in MAGAZIN_IMAGINE if a.get("dosar")}
_ICOANE_PLUGIN.update({
	"Extensions/HdsNavigator": "navigator",
	"Extensions/HdsFisiere": "fisiere",
	"Extensions/HdsImportSetari": "import",
	"Extensions/HdsDvbIIndependent": "dvbi",
	"Extensions/DabTerestru": "dab",
	"Extensions/HdsYouTube": "youtube",
	"Extensions/PicturePlayer": "foto",
	"Extensions/MediaPlayer": "muzica",
	"SystemPlugins/HdsDvbI": "dvbi",
})


def icoanaPlugin(dosar, exista=os.path.exists):
	if not isinstance(dosar, str):
		return None
	cheie = "/".join(dosar.replace("\\", "/").rstrip("/").split("/")[-2:])
	nume = _ICOANE_PLUGIN.get(cheie)
	if nume:
		cale = os.path.join(DOSAR_POSTERE, nume + ".png")
		if exista(cale):
			return cale
	return None


def icoanaGenerica():
	return os.path.join(DOSAR_POSTERE, "plugin.png")


def icoaneAplicatie(fel, obj):
	"""Bundled artwork and fallback for installed plugins, shared with the web grid."""
	if fel in ('dinfisier', 'actualizeaza'):
		return os.path.join(DOSAR_POSTERE, "import.png"), None
	if fel == 'plugin':
		dosar = getattr(obj, 'path', None)
	elif fel == 'indisponibil':
		dosar = obj.get('path')
	elif fel == 'pachet' and getattr(obj, 'instalat', False) and getattr(obj, 'dosar_plugin', None):
		dosar = obj.dosar_plugin
	else:
		return None, None
	return icoanaPlugin(dosar), icoanaGenerica()


def pozaPentru(a, exista=os.path.exists):
	"""Prefer bundled artwork over legacy package banners. Keep external plugin images."""
	if a.get("id") is None:
		return None
	p = a.get("_plugin")
	if p is not None:
		# The renderer also supports descriptors which only provide an in-memory pixmap.
		cale = icoanaPlugin(getattr(p, "path", None), exista)
		if cale:
			return cale
		from Screens.HdsExtensii import caiIcoanaPlugin
		locuri = caiIcoanaPlugin("plugin", p)
	else:
		locuri = [os.path.join(DOSAR_POSTERE, a["id"] + ".png")]
		if a.get("dosar") and a.get("poza"):
			locuri.append(os.path.join(DOSAR_PLUGINURI, a["dosar"], a["poza"]))
	for cale in locuri + [icoanaGenerica()]:
		if exista(cale):
			return cale
	return None


def actiuni(a, stare_):
	"""App functionality (in MENU order; the first one is the one triggered by OK)."""
	f = fel(a)
	if stare_ == CERE_WIDEVINE:
		return ["instaleaza-widevine"]
	if stare_ in (CERE_NAVIGATOR, NU_INCAPE):
		return ["instaleaza-navigator"]
	if a.get("gestionabil") and a.get("id") in PACHETE_GESTIONABILE:
		if stare_ == DISPONIBIL:
			return ["instaleaza"]
		if stare_ == ACTUALIZARE:
			return ["porneste", "actualizeaza"] + ([] if a.get("id") == "navigator" else ["dezinstaleaza"])
		if stare_ == INSTALAT:
			return ["porneste"] + ([] if a.get("id") == "navigator" else ["dezinstaleaza"])
	if f != FEL_PACHET:
		return ["porneste"]
	if stare_ == DISPONIBIL:
		return ["instaleaza"]
	if stare_ == ACTUALIZARE:
		return ["porneste", "actualizeaza", "dezinstaleaza"]
	if stare_ == INSTALAT:
		return ["porneste", "dezinstaleaza"]
	return []


def planDezinstalare(a, catalog, **optiuni):
	from Components import HdsAplicatiiEliminare as E
	return E.plan(a, catalog, __import__(__name__, fromlist=['']), **optiuni)


def notaEliminare(a):
	from Components import HdsAplicatiiEliminare as E
	return E.explicatie(a, __import__(__name__, fromlist=['']))


def porneste(session, a, importa=None):
	"""Start app: shortcut in navigator (app mode) or plugin start function. Returns None if started,
	otherwise human-readable text (plugin missing or crashed on startup)."""
	if a.get("plugin_favorit"):
		from Components import HdsExtensiiLucru as L
		p = next((x["_plugin"] for x in pluginuriPentruAplicatii() if x["id"] == a["id"]), None)
		if p is None:
			return TEXT_NU_PORNESTE
		try:
			p.deschide(session, L.listaCanale())
		except Exception as e:
			print("[HdsAplicatii] plugin favorit: %s" % e.__class__.__name__)
			return TEXT_NU_PORNESTE
		return None
	if fel(a) == FEL_SCURTATURA:
		from Plugins.Extensions.HdsNavigator.plugin import deschideAplicatie
		deschideAplicatie(session, a)
		return None
	modul, functie = a["pornire"].split(":", 1)
	try:
		if importa is None:
			import importlib
			importa = importlib.import_module
		f = getattr(importa(modul), functie)
	except Exception as e:
		print("[HdsAplicatii] %s nu se poate porni: %s" % (a["id"], e.__class__.__name__))
		return TEXT_NU_PORNESTE
	try:
		f(session)
	except Exception as e:
		print("[HdsAplicatii] %s a cazut la pornire: %s" % (a["id"], e))
		return TEXT_NU_PORNESTE
	return None


TEXT_NU_PORNESTE = N_("Aplicația e instalată, dar nu pornește. Reinstaleaz-o din MENU sau din Extensii.")


# opkg catalog read on a thread (HdsExtensiiLucru keeps it in memory, same as Extensions and the web page).
_fir_catalog = [None]


def catalogAcum():
	"""Catalog kept in memory if up to date, otherwise None (and starts reading on a thread: catalogGata() signals when ready)."""
	try:
		from Components import HdsExtensiiLucru as L
	except ImportError:
		return None
	c = L.catalogLaZi()
	if c is not None:
		return c
	t = _fir_catalog[0]
	if t is None or not t.is_alive():
		import threading
		t = threading.Thread(target=_citesteCatalog, name="HdsAplicatiiCatalog")
		t.daemon = True
		_fir_catalog[0] = t
		t.start()
	return None


def _citesteCatalog():
	try:
		from Components import HdsExtensiiLucru as L
		L.incarcaCatalog()
	except Exception as e:
		print("[HdsAplicatii] catalogul: %s" % e)


def catalogInLucru():
	t = _fir_catalog[0]
	return t is not None and t.is_alive()


# ------------------------------------------------------------ order and hiding (two strings of IDs)

def listaId(text):
	return [x for x in (text or "").split(",") if _ID_BUN.match(x)]


def textId(ids):
	return ",".join(ids)


def ordonate(aplicatii, ordine):
	"""Apps in user-defined order; new ones (unknown in order) go to the end, in factory order."""
	dupa_id = dict((a["id"], a) for a in aplicatii)
	r = [dupa_id[i] for i in listaId(ordine) if i in dupa_id]
	puse = set(a["id"] for a in r)
	return r + [a for a in aplicatii if a["id"] not in puse]


def vizibile(aplicatii, ordine, ascunse):
	a = set(listaId(ascunse))
	return [x for x in ordonate(aplicatii, ordine) if x["id"] not in a]


def muta(aplicatii, ordine, id_, pas):
	"""New order (text) after moving app `id_` by `pas` places (-1 before, +1 after) among all."""
	ids = [a["id"] for a in ordonate(aplicatii, ordine)]
	if id_ not in ids:
		return textId(ids)
	i = ids.index(id_)
	j = max(0, min(len(ids) - 1, i + pas))
	ids.insert(j, ids.pop(i))
	return textId(ids)


def ascunde(ascunse, id_, da=True):
	ids = [x for x in listaId(ascunse) if x != id_]
	if da:
		ids.append(id_)
	return textId(ids)


# ------------------------------------------------------------ moving in the grid (COLUMNS per row)

def misca(i, n, directie, coloane=COLOANE):
	"""New index after an arrow ("up", "down", "left", "right") in a grid of n cards. Left/right move to the
	adjacent row; down on the last incomplete row goes to the last card; stays in place at edges."""
	if n <= 0:
		return 0
	i = max(0, min(n - 1, i))
	if directie == "dreapta":
		return min(n - 1, i + 1)
	if directie == "stanga":
		return max(0, i - 1)
	if directie == "jos":
		if i + coloane < n:
			return i + coloane
		ultimul_rand = (n - 1) // coloane
		return n - 1 if i // coloane < ultimul_rand else i
	if directie == "sus":
		return i - coloane if i >= coloane else i
	return i


def primulRandVazut(i, inceput, coloane=COLOANE, vizibile_=RANDURI_VIZIBILE):
	"""First row shown on screen, so the chosen card's row is visible (window shifts one row at a time)."""
	rand = i // coloane
	if rand < inceput:
		return rand
	if rand >= inceput + vizibile_:
		return rand - vizibile_ + 1
	return inceput


# ------------------------------------------------------------ boot

def tastaPentruNavigator(harta, cod):
	"""What the enigma2 link with the `cod` key does while the app is on screen: ("enigma2", None) = leaves it enigma2
	(volume), ("off", None) = goes nowhere, ("navigator", cod_nou) = goes to navigator."""
	if cod in TASTE_ENIGMA2:
		return "enigma2", None
	h = HARTI_TASTE.get(harta) if isinstance(harta, str) else harta
	h = h or {}
	if cod in h:
		nou = h[cod]
		if nou is OPRITA:
			return "oprita", None
		return "navigator", nou
	return "navigator", cod


def exitInapoi():
	"""EXIT returns one step; the app decides when it has reached its exit."""
	try:
		from Components.config import config
		return bool(config.usage.hds_aplicatii_exit_inapoi.value)
	except (ImportError, AttributeError):
		return True


def indicatorTv():
	"""Common choice for the navigator indicator in TV apps."""
	try:
		from Components.config import config
		return bool(config.usage.hds_aplicatii_indicator_tv.value)
	except (ImportError, AttributeError):
		return False


_optiuni_program = {}


def optiuniProgram(cale, citeste=None):
	"""New options known by the engine program ("agent", "script"), found once from binary strings (GOption/getopt
	option names are stored there as whole C strings). A program that doesn't know an option would stop at startup, so
	they are not provided without proof."""
	if cale in _optiuni_program:
		return _optiuni_program[cale]
	r = set()
	# Option name as a whole string or its help text from hds-navigator 0.7.5: the linker might keep a short name only
	# as the end of another string (e.g., "script" in "WARNING script"), so the name alone might be missing.
	semne = {"agent": (b"\x00agent\x00", b"User-Agent-ul intreg"),
		"script": (b"\x00script\x00", b"harta tastelor unei aplicatii"),
		# hds-navigator r10 (YTB): app movies start with sound (keys come from enigma2, not as gestures).
		"autoplay": (b"\x00autoplay\x00", b"Filmele paginii pornesc si cu sunet"),
		"youtube-mips": (b"\x00youtube-mips\x00", b"Profilul YouTube TV pentru MIPS"),
		# hds-navigator r52 (WEB0512A): no WebKit deviations on sites (card agent remains even on netflix.com).
		"fara-abateri-site": (b"\x00fara-abateri-site\x00", b"Fara abaterile WebKit"),
		# hds-chromium (CRM): Widevine module folder; without option it takes WIDEVINE_CAI (09:46 coordinator) by itself
		"widevine-cdm-path": (b"\x00widevine-cdm-path\x00",)}
	# Our Chromium launcher is a Python script; options are in quotes.
	if cale == PROGRAME["chromium"]:
		for n in ("agent", "script", "widevine-cdm-path"):
			semne[n] += (('"%s"' % n).encode("ascii"), ("'%s'" % n).encode("ascii"))
	try:
		if citeste is not None:
			date = citeste(cale)
			r.update(n for n, ss in semne.items() if any(s in date for s in ss))
		else:
			# mmap, not read: Chromium program is ~95 MB, and the receiver may have ~200 MB free.
			import mmap
			with open(cale, "rb") as f:
				m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
				try:
					r.update(n for n, ss in semne.items() if any(m.find(s) >= 0 for s in ss))
				finally:
					m.close()
	except (IOError, OSError, ValueError):
		pass
	_optiuni_program[cale] = frozenset(r)
	return _optiuni_program[cale]


def motorObligatoriu(a, exista=None):
	"""Catalog request has priority over user preferences. Widevine: HD Satelit Browser, except for cards with
	"engine": "wpe" (WEB0512A, Netflix) when our navigator has the EME library (OCDM_WPE)."""
	if a.get("drm") == "widevine":
		exista = exista or os.path.exists
		if a.get("motor") == "wpe" and exista(OCDM_WPE) and exista(PROGRAME["wpe"]):
			return "wpe"
		return "chromium"
	return a.get("motor_obligatoriu") if a.get("motor_obligatoriu") in PROGRAME else ""


def program(scurtatura, exista=os.path.exists):
	"""Request, app exception, general choice, then installed reserve."""
	obligatoriu = motorObligatoriu(scurtatura, exista)
	if obligatoriu:
		return obligatoriu, PROGRAME[obligatoriu]
	try:
		motor = preferintaBrowser(scurtatura.get("id", "")) or browserGeneral()
	except ImportError:
		motor = ""
	if motor not in PROGRAME:
		motor = scurtatura.get("motor") or MOTOR_IMPLICIT
	for m in (motor, MOTOR_IMPLICIT, "chromium"):
		if m in PROGRAME and exista(PROGRAME[m]):
			return m, PROGRAME[m]
	return MOTOR_IMPLICIT, PROGRAME[MOTOR_IMPLICIT]


def browsereDisponibile(exista=None):
	exista = exista or os.path.exists
	return [m for m in ("wpe", "chromium") if exista(PROGRAME[m])]


def numeBrowser(motor):
	return N_("HD Satelit Browser") if motor == "chromium" else N_("HD Satelit Navigator")


def alegeriBrowser(aplicatie=False, id_=None, traducere=None):
	t = traducere or (lambda s: s)
	disponibile = browsereDisponibile()
	lista = [("", t(N_("Setarea generală")) if aplicatie else t(N_("Din fabrică (după catalog)")))] + [
		(m, t(numeBrowser(m))) for m in disponibile]
	ales = preferintaBrowser(id_) if aplicatie and id_ else ""
	if ales and ales not in disponibile:
		# We keep the actual visible choice; General must be an explicit change.
		lista.append((ales, t(N_("%s (neinstalat)")) % t(numeBrowser(ales))))
	return lista


def browserGeneral():
	m = initConfig().browser.value
	return m if m in PROGRAME else ""


def _browsereSalvate():
	try:
		d = json.loads(initConfig().browser_aplicatii.value)
	except (ValueError, TypeError):
		return {}
	return {k: v for k, v in d.items() if isinstance(k, str) and _ID_BUN.match(k)
		and isinstance(v, str) and v in PROGRAME} if isinstance(d, dict) else {}


def preferintaBrowser(id_):
	return _browsereSalvate().get(id_, "")


def salveazaBrowser(motor, id_=None):
	"""Immediate save, common to TV/web. We do not change a mandatory request."""
	disponibile = browsereDisponibile()
	c = initConfig()
	if id_ is None:
		if len(disponibile) != 2 or (motor != "" and motor not in disponibile):
			return False
		camp = c.browser
		camp.value = motor
	else:
		a = gaseste(id_)
		if a is None or fel(a) != FEL_SCURTATURA or motorObligatoriu(a):
			return False
		if motor != "" and motor not in disponibile:
			return False
		d = _browsereSalvate()
		if motor:
			d[id_] = motor
		else:
			d.pop(id_, None)
		camp = c.browser_aplicatii
		camp.value = json.dumps(d, sort_keys=True, separators=(",", ":"))
	camp.save()
	from Components.config import configfile
	configfile.save()
	return True


def notaBrowser(a, traducere=None):
	t = traducere or (lambda s: s)
	m = motorObligatoriu(a)
	if a.get("drm") == "widevine" and m == "chromium":
		return t(N_("Folosește HD Satelit Browser: redarea protejată cere Widevine."))
	if m:
		return t(N_("Folosește %s: aplicația cere acest browser.")) % t(numeBrowser(m))
	return ""


DOSAR_SCRIPTURI = "/usr/share/hds-navigator/aplicatii"

# TV agent for apps with "tv" agent (YouTube; Eduard, 31.10.2026 14:35-14:38: "add LG or Samsung agent like
# everyone else", a setting in browser settings, list in a file from the feed). The setting is
# config.plugins.hdsnavigator.agent_tv (HdsNavigator/setari.py), on the TV and in /browser. "default" = browser
# agent with shortcut suffix (tested on test receiver, 13.11.2026). LG and Samsung: tested on PC (WebKit, 13.11.2026: TV
# interface and Escape = back); two Chrome-type agents without TV sign (Hisense, RDK) were sent to youtube.com
# for PC, which is why the list can change without a new image: a package from the feed puts FISIER_AGENTI
# ([{"id", "name", "agent"}, ...]), which replaces the list below (except "default", which remains first).
FISIER_AGENTI = DOSAR_PACHETE + "/agenti-tv.json"
AGENT_IMPLICIT = "implicit"
AGENTI_TV = (
	{"id": "lg", "nume": "LG (webOS)",
		"agent": "Mozilla/5.0 (Web0S; Linux/SmartTV) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/87.0.4280.88 Safari/537.36 WebAppManager"},
	{"id": "samsung", "nume": "Samsung (Tizen)",
		"agent": "Mozilla/5.0 (SMART-TV; LINUX; Tizen 6.0) AppleWebKit/537.36 (KHTML, like Gecko) 76.0.3809.146/6.0 TV Safari/537.36"},
)
TEXT_AGENT_IMPLICIT = N_("Navigatorul imaginii (recomandat)")


def agentiTv(fisier=None):
	"""TV agents: from FISIER_AGENTI if it exists and is good, otherwise AGENTI_TV (without "default")."""
	try:
		with open(fisier or FISIER_AGENTI, "rb") as f:
			date = json.loads(f.read(64 * 1024).decode("utf-8"))
		r = []
		for x in date if isinstance(date, list) else []:
			if not isinstance(x, dict):
				continue
			id_, nume, agent = x.get("id"), x.get("nume"), x.get("agent")
			if (isinstance(id_, str) and _ID_BUN.match(id_) and id_ != AGENT_IMPLICIT and isinstance(nume, str) and nume
					and isinstance(agent, str) and agent and not any(ord(ch) < 0x20 for ch in agent + nume)):
				r.append({"id": id_, "nume": nume[:40], "agent": agent[:400]})
		if r:
			return r
	except (IOError, OSError, ValueError, UnicodeDecodeError):
		pass
	return [dict(x) for x in AGENTI_TV]


def alegeriAgentTv(traducere=None):
	"""Setting choices (value, on-screen text): first "default", then TVs."""
	t = traducere or (lambda s: s)
	return [(AGENT_IMPLICIT, t(TEXT_AGENT_IMPLICIT))] + [(x["id"], x["nume"]) for x in agentiTv()]


def agentTv(ales):
	"""Full agent of the chosen TV; "" for "default" or for one no longer in the list."""
	for x in agentiTv():
		if x["id"] == ales:
			return x["agent"]
	return ""


def argumenteAplicatie(scurtatura, optiuni, exista=os.path.exists, agent_tv=AGENT_IMPLICIT):
	"""App-specific arguments (agent and script), after the program knows (optiuniProgram). The "tv" agent of the
	shortcut means the TV agent chosen in settings (`agent_tv`); with "default", or when the program does not know --agent,
	the suffix remains."""
	a = []
	agent = scurtatura.get("agent") or ""
	if agent == "tv":
		agent = agentTv(agent_tv) if agent_tv and agent_tv != AGENT_IMPLICIT else ""
	adaos = scurtatura.get("adaos") or ""
	if agent and "agent" in optiuni:
		a += ["--agent", agent]
	elif adaos:
		a += ["--agent-adaugat", adaos]
	script = scurtatura.get("script") or ""
	if script and "script" in optiuni:
		cale = DOSAR_SCRIPTURI + "/" + script
		if exista(cale):
			a += ["--script", cale]
	if "autoplay" in optiuni:
		a.append("--autoplay")
	if scurtatura.get("abateri") == "0" and "fara-abateri-site" in optiuni:
		a.append("--fara-abateri-site")
	if scurtatura.get("drm") == "widevine" and "widevine-cdm-path" in optiuni:
		a += ["--widevine-cdm-path", WIDEVINE_CAI[0].rsplit("/", 1)[0]]
	return a


def dosareProfil(id_):
	"""App profile (connection remains even after "Clear data" in navigator) and its cache, in memory."""
	return DOSAR_DATE + "/" + id_, DOSAR_CACHE + "/" + id_


def areVideo():
	"""True when the image WebKit has video playback: the browser's video batch response
	(Components/HdsDecodorWeb.webkit_cu_video, only what is already known, without searching on the enigma2 thread);
	without that module (images up to the video batch) the WebKit is built without video, so False. None while the response is
	not yet known (first second after starting enigma2): the card does not say "no movies" then (status and notaVideo request
	False), and the Apps screen asks again at the next draw."""
	try:
		from Components.HdsDecodorWeb import webkit_cu_video
	except ImportError:
		return False
	try:
		r = webkit_cu_video(numai_stiut=True)
		return None if r is None else bool(r)
	except Exception:
		return False


def stare(scurtatura, video=None):
	"""Short text under the card: "" = "Installed" (from image or package); on movie apps, without video,
	STARE_FARA_VIDEO."""
	if scurtatura.get("id") in CER_VIDEO and video is False and program(scurtatura)[0] == "wpe":
		return STARE_FARA_VIDEO
	return ""


def descriereIntreaga(a, traducere=None, video=None):
	"""Bottom bar and web page text: translated description, then "after" (untranslated, e.g., brand note),
	then video note."""
	t = traducere or (lambda s: s)
	parti = [t(a["descriere"]) if a.get("descriere") else t(a["titlu"]) if a.get("titlu_tradus") else a["titlu"]]
	if a.get("dupa"):
		parti.append(a["dupa"])
	if a.get("taste") == "pagina":
		parti.append(t(N_("ALBASTRU: pointer. Săgeți: mișcare. OK: clic. TEXT: tastatură. EXIT: închide.")))
	nota = notaVideo(a, video)
	if nota:
		parti.append(t(nota))
	nota = notaNavigator(a)
	if nota:
		parti.append(nota)          # already translated (has digits)
	nota = notaBrowser(a, t)
	if nota:
		parti.append(nota)
	return "  ".join(parti)


def notaVideo(scurtatura, video=None):
	"""Explanation placed after description (bar under grid, web page) when the app needs video and doesn't have it."""
	if scurtatura.get("id") in CER_VIDEO and video is False and program(scurtatura)[0] == "wpe":
		return TEXT_FARA_VIDEO
	return ""


# ------------------------------------------------------------ settings (config.plugins.hdsaplicatii)

_config = [None]


def initConfig(config=None):
	"""config.plugins.hdsapps: order and hidden ones (ID strings), created only once."""
	if _config[0] is not None:
		return _config[0]
	from Components.config import ConfigSubsection, ConfigText, ConfigYesNo
	if config is None:
		from Components.config import config
	c = ConfigSubsection()
	c.ordine = ConfigText(default="", fixed_size=False)
	c.ascunse = ConfigText(default="", fixed_size=False)
	c.favorite = ConfigText(default="", fixed_size=False)
	c.iptv = ConfigYesNo(default=True)
	# Empty value keeps the old catalog choice until the user chooses.
	c.browser = ConfigText(default="", fixed_size=False)
	c.browser_aplicatii = ConfigText(default="{}", fixed_size=False)
	config.plugins.hdsaplicatii = c
	_config[0] = c
	return c


def listaPentruOm(cu_ascunse=False, catalog=None, exista=os.path.exists):
	"""Apps in user order (from settings); cu_ascunse=True also gives hidden ones (MENU menu, web page). Each receives
	"status" (stareMagazin); those without status (neither installed nor in feed) do not appear."""
	c = initConfig()
	lista = ordonate(toate(), c.ordine.value) if cu_ascunse else vizibile(toate(), c.ordine.value, c.ascunse.value)
	# Read one consistent snapshot per listing. Pick up feed updates on the next refresh.
	prin_feed = None
	r = []
	for a in lista:
		if a["id"] == "iptv" and not cu_ascunse and not c.iptv.value:
			continue
		if prin_feed is None and a.get("vizibil") == "0":
			prin_feed = vizibilePrinFeed()
		s = stareMagazin(a, catalog, exista, prin_feed=prin_feed)
		if s is not None:
			a = dict(a, stare=s)
			if a.get("id") in PACHETE_GESTIONABILE:
				p = pachetDinCatalog(a, catalog)
				a["gestionabil"] = p is not None and (p.instalat or s == DISPONIBIL)
				a["pachet"] = numePachet(a)
			r.append(a)
	return r


def gaseste(id_):
	for s in toate():
		if s["id"] == id_:
			return s
	return None


def mutaSiSalveaza(id_, pas):
	c = initConfig()
	c.ordine.value = muta(toate(), c.ordine.value, id_, pas)
	c.ordine.save()


def schimba(aplicatii, ordine, id_, vecin):
	"""New order (text) after swapping `id_` and `vecin` (neighbor seen in grid: hidden apps or those not
	currently shown can be between them, which remain in their place)."""
	ids = [a["id"] for a in ordonate(aplicatii, ordine)]
	if id_ in ids and vecin in ids:
		i, j = ids.index(id_), ids.index(vecin)
		ids[i], ids[j] = ids[j], ids[i]
	return textId(ids)


def schimbaSiSalveaza(id_, vecin):
	c = initConfig()
	c.ordine.value = schimba(toate(), c.ordine.value, id_, vecin)
	c.ordine.save()


def ascundeSiSalveaza(id_, da=True):
	c = initConfig()
	if id_.startswith("plugin-"):
		salveazaPluginFavorit(id_, not da)
		return
	if id_ == "iptv":
		c.iptv.value = not da
		c.iptv.save()
		return
	c.ascunse.value = ascunde(c.ascunse.value, id_, da)
	c.ascunse.save()


def esteAscunsa(id_):
	if id_ == "iptv":
		return not initConfig().iptv.value
	return id_ in listaId(initConfig().ascunse.value)


def arataToate():
	c = initConfig()
	c.ascunse.value = ""
	c.ascunse.save()
	c.iptv.value = True
	c.iptv.save()
