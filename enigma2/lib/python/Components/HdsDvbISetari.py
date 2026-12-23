# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbISetari: DVB-I settings (channel lists via internet) and their reloading, in one place for the
# TV screens (Screens/HdsDvbI.py: HdsDvbISetup and HdsDvbIReloadNow) and for the /dvb-i web page
# (HdsWebControl/internet_web.py).
#
# Settings reside in /etc/enigma2/hdsdvbi.conf, in the plugin format (Plugins/SystemPlugins/HdsDvbI/plugin.py,
# which reads it at boot): active, interval_refresh, predefined (checked list keys), url (one line for each custom
# address). Previously, the screen had its own read/write copy, which lost interval_refresh (it always wrote
# 3600); here everything is read and written, and writing goes through a .nou file and a rename.
#
# Reloading: same as on the TV (reincarca_acum from the plugin, on its own thread), with the state kept here (in
# progress, success, error, time), so the web page can see a reload started from the TV. Before reloading, the plugin
# manager receives the current settings from the file: it used to read them only once, at boot, so a checked list or an
# address added in the meantime would not download until a reboot.
#
# Additionally: country (country = DEU, from DVB-I registries: Components/HdsDvbIRegistru), region (region
# =, from downloaded lists), manually added or removed country lists (lista_oprita / lista_pusa, one line each) and
# automatic internet switch (reserve = yes / no, Components/HdsDvbIRezerva); screen rows and header (randuriSetari,
# rezumatEcran), same in the web page. Manually added addresses (url) and predefined lists remain as an advanced option.
#
# The file imports nothing from enigma2 at load: PC tests provide their own plugin.

import os
import sys
import time

CALE_CONFIG = "/etc/enigma2/hdsdvbi.conf"
INTERVAL_IMPLICIT = "3600"
MAX_URL = 1024
MAX_URL_URI = 64
MAX_REINCARCARE_S = 600   # lists download with 15s per list; more than that means a lost thread


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect; text is translated at usage with _()"""
	return text


# fara_liste (0.6.2): reload finished with nothing to download (plugin: _FARA_LISTE); the screen and web page then
# say TEXT_FARA_LISTE, not "finished successfully"
_REINCARCARE = {"in_curs": False, "gata": False, "succes": None, "eroare": "", "ora": 0, "fara_liste": False}
TEXT_FARA_LISTE = N_("Nu e nicio listă DVB-I de descărcat: alege țara sau pune o adresă în Adrese puse de mână "
	"(avansat).")


def _plugin(plugin=None):
	if plugin is not None:
		return plugin
	from Plugins.SystemPlugins.HdsDvbI import plugin as p
	return p


# AS1128: the native player discovers the video track but shows no frames
# on either transport. Match only verified public URLs, never channel names
# or arbitrary manifests from the same server.
_ANIXE_HLS = "https://wow.anixa.tv/live/anixehd2/playlist.m3u8"
_TV_5002 = {
	"https://wow.anixa.tv/live/anixehd2/manifest_mvnumber.mpd": _ANIXE_HLS,
	_ANIXE_HLS: _ANIXE_HLS,
}


def fluxuriTv5002():
	"""Source to playback URL for one refresh, including subsequent probe rewrites."""
	if os.access("/usr/bin/exteplayer3", os.X_OK):
		try:
			from Components.HdsIptvSurse import serviceAppPornit
			if serviceAppPornit():
				return dict(_TV_5002)
		except ImportError:
			pass
	return {}


def listePredefinite(plugin=None):
	"""[(key, description, address, country)] from the DVB-I plugin (only one list, its own); [] if the plugin is missing."""
	try:
		return [(cheie, descriere, adresa, tara) for cheie, adresa, descriere, tara in _plugin(plugin).LISTE_PREDEFINITE]
	except Exception as eroare:
		print("[HdsDvbISetari] listele predefinite: %s" % eroare)
		return []


def implicit():
	return {"activ": "da", "interval_refresh": INTERVAL_IMPLICIT, "url_uri": [], "predefinite": [], "tara": "",
		"regiune": "", "liste_oprite": [], "liste_puse": [], "rezerva": "da", "toate_tarile": "nu", "liste_proba": "nu", "rtl_italia": "nu", "mediaset_locale": "nu", "liste_publice": "nu"}


def taraReceptorului():
	"""3-letter receiver country code: from the chosen location (Components/HdsLocul), otherwise from the menu language
	(Components/HdsListeCabluTerestru.tara_alfa3); "" when unknown."""
	try:
		from Components import HdsListeCabluTerestru as L
	except Exception:
		return ""
	try:
		from Components import HdsLocul
		t = (HdsLocul.stare().get("tara") or "").strip().upper()
		if _codTara(t):
			return t
		if L.ALFA3.get(t):
			return L.ALFA3[t]
	except Exception:
		pass
	try:
		t = L.tara_alfa3() or ""
		return t if _codTara(t) else ""
	except Exception:
		return ""


def _cuTaraReceptorului(config, tara=None):
	"""No country row in file (country never chosen): receiver country, so its lists are fetched automatically;
	"tara_automata" shows it. An empty "tara =" row (No country, chosen by user) remains empty."""
	tara = taraReceptorului() if tara is None else tara
	config["tara"] = tara
	config["tara_automata"] = bool(tara)
	return config


def citeste(cale=None, tara_receptorului=None):
	"""Settings from file (plugin format); without file, defaults. Without country row, receiver country
	(_cuTaraReceptorului; tara_receptorului is for tests)."""
	config = implicit()
	cale = cale or CALE_CONFIG
	if not os.path.exists(cale):
		if cale == CALE_CONFIG:
			_memoreaza(config)
		return _cuTaraReceptorului(config, tara_receptorului)
	scrisa = False
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			for linie in f:
				linie = linie.strip()
				if not linie or linie.startswith("#") or "=" not in linie:
					continue
				cheie, val = linie.split("=", 1)
				cheie, val = cheie.strip().lower(), val.strip()
				if cheie == "activ":
					config["activ"] = val.lower()
				elif cheie == "interval_refresh":
					config["interval_refresh"] = val
				elif cheie == "url":
					if val:
						config["url_uri"].append(val)
				elif cheie == "predefinite":
					config["predefinite"] = [x.strip() for x in val.split(",") if x.strip()]
				elif cheie == "tara":
					scrisa = True
					config["tara"] = val.upper() if _codTara(val.upper()) else ""
				elif cheie == "regiune":
					config["regiune"] = val if _regiuneBuna(val) else ""
				elif cheie in ("lista_oprita", "lista_pusa"):
					lista = config["liste_oprite" if cheie == "lista_oprita" else "liste_puse"]
					if urlBun(val) and val not in lista and len(lista) < MAX_URL_URI:
						lista.append(val)
				elif cheie == "rezerva":
					config["rezerva"] = val.lower()
				elif cheie == "toate_tarile":
					config["toate_tarile"] = val.lower()
				elif cheie == "liste_publice":
					config["liste_publice"] = val.lower()
				elif cheie == "rtl_italia":
					config["rtl_italia"] = val.lower()
				elif cheie == "mediaset_locale":
					config["mediaset_locale"] = val.lower()
				elif cheie == "liste_proba":
					config["liste_proba"] = val.lower()
	except (IOError, OSError) as eroare:
		print("[HdsDvbISetari] citirea %s: %s" % (cale, eroare))
	if not scrisa:
		_cuTaraReceptorului(config, tara_receptorului)
	from Components import HdsDvbIItalia as Italia
	for cheie in ("url_uri", "liste_oprite", "liste_puse"):
		config[cheie] = list(dict.fromkeys(Italia.adresaActuala(a) for a in config.get(cheie, [])))
	if cale == CALE_CONFIG:
		_memoreaza(config)
	return config


def _memoreaza(config):
	from Components import HdsSalvareLista
	HdsSalvareLista.memoreaza(config)


def scrie(config, cale=None, plugin=None):
	"""Do not overwrite existing page save with list save."""
	from Components import HdsSalvareLista as L
	if (cale is None or cale == CALE_CONFIG) and L._OCUPAT[0]:
		return False
	if not L._ZAVOR.acquire(False):
		return False
	try:
		return _scrie(config, cale, plugin)
	finally:
		L._ZAVOR.release()


def _scrie(config, cale=None, plugin=None):
	"""Write settings in plugin format. -> True if written."""
	cale = cale or CALE_CONFIG
	chei = ", ".join(c for c, _d, _a, _t in listePredefinite(plugin))
	linii = [
		"# Configurare HdsDvbI: HDSatelit DVB-I over Internet",
		"# activ = da / nu",
		"activ = %s" % config.get("activ", "da"),
		"# interval_refresh = secunde intre reincarcari automate (0 = dezactivat)",
		"interval_refresh = %s" % config.get("interval_refresh", INTERVAL_IMPLICIT),
		"# predefinite = cheile listelor predefinite separate prin virgula",
		"# Cheile disponibile: %s" % chei,
		"predefinite = %s" % ", ".join(config.get("predefinite", [])),
		"# url = URL personal DVB-I (adauga cate o linie pentru fiecare URL)",
	]
	for url in config.get("url_uri", []):
		linii.append("url = %s" % url)
	linii += [
		"# tara = codul tarii (3 litere, ca DEU) din registrele DVB-I; listele ei se iau singure",
		"# ITA: Italia Internet este lista inclusa in imagine; lista nationala retrasa nu se mai descarca.",
		"tara = %s" % config.get("tara", ""),
		"# regiune = regiunea din lista (numerotarea canalelor dupa tabelul ei)",
		"regiune = %s" % config.get("regiune", ""),
		"# rezerva = da / nu: trecerea singura pe internet cand satelitul nu se receptioneaza",
		"rezerva = %s" % config.get("rezerva", "da"),
		"# toate_tarile = da / nu: si listele celorlalte tari, dupa ale tarii alese, grupate pe tari (TODO 1883)",
		"toate_tarile = %s" % config.get("toate_tarile", "da"),
		"# liste_proba = da / nu: si listele de proba ale registrelor, din toate tarile (DVI2)",
		"liste_proba = %s" % config.get("liste_proba", "da"),
		"rtl_italia = %s" % ("da" if rtlItaliaPornit(config) else "nu"),
		"mediaset_locale = %s" % ("da" if mediasetLocalePornit(config) else "nu"),

		"liste_publice = %s" % ("da" if publicePornit(config) else "nu"),
		"# lista_oprita / lista_pusa = listele tarii scoase sau adaugate de mana (cate un rand)",
	]
	for url in config.get("liste_oprite", []):
		linii.append("lista_oprita = %s" % url)
	for url in config.get("liste_puse", []):
		linii.append("lista_pusa = %s" % url)
	nou = cale + ".nou"
	try:
		with open(nou, "w", encoding="utf-8") as f:
			f.write("\n".join(linii) + "\n")
		os.replace(nou, cale)
		if cale == CALE_CONFIG:
			def notifica():
				_memoreaza(config)
				m = sys.modules.get("Components.HdsDvbIRezerva")
				if m is not None:
					m.rezervaSchimbata(rezervaPornita(config))
			import threading
			if threading.current_thread() is threading.main_thread():
				notifica()
			else:
				from twisted.internet import reactor
				reactor.callFromThread(notifica)
		return True
	except (IOError, OSError) as eroare:
		print("[HdsDvbISetari] scrierea %s: %s" % (cale, eroare))
		try:
			os.unlink(nou)
		except OSError:
			pass
		return False


def esteActiv(config):
	return str(config.get("activ", "da")).lower() in ("da", "yes", "1", "true")


def numarListe(config, registru=None):
	"""number of lists downloaded: those of the chosen country, checked predefined ones, and manually added addresses (no duplicates)"""
	return len(adreseDeDescarcat(config, registru))


def textStare(config, registru=None):
	"""Status row on TV: "DVB-I: ACTIVE | Lists: 2"."""
	return _("DVB-I: %s | Liste: %d") % (_("ACTIV") if esteActiv(config) else _("INACTIV"), numarListe(config, registru))


def comutaActiv(config):
	"""Yellow on TV: active <-> inactive."""
	config["activ"] = "nu" if esteActiv(config) else "da"


def comutaPredefinita(config, cheie, plugin=None):
	"""OK on a predefined list: checked <-> unchecked. -> False for an unknown key (nothing changed)."""
	if cheie not in [c for c, _d, _a, _t in listePredefinite(plugin)]:
		return False
	predefinite = set(config.get("predefinite", []))
	if cheie in predefinite:
		predefinite.discard(cheie)
	else:
		predefinite.add(cheie)
	config["predefinite"] = sorted(predefinite)
	return True


def urlBun(url):
	"""A custom address: http:// or https://, no spaces and no control characters (file has one line per address)."""
	if not url or len(url) > MAX_URL:
		return False
	if url in ("hds:italia-internet", "hds:rtl-italia", "hds:mediaset-locale"):
		return True
	if not url.startswith(("http://", "https://")):
		return False
	return not any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url)


def adaugaUrl(config, url):
	"""Blue on TV (Add URL). -> (success, message)."""
	url = (url or "").strip()
	# ADR0512A: "http//host/list", "htp://", "host/list" without schema correct themselves (Components/HdsAdresa.py)
	from Components import HdsAdresa
	url = HdsAdresa.pentruCamp(url, urlBun)
	if not urlBun(url):
		# 0.6.2: "address" (already translated text), like the web page; urlBun also rejects spaces
		return False, _("Adresa trebuie să înceapă cu http:// sau https:// și să nu aibă spații sau semne speciale.")
	url_uri = config.setdefault("url_uri", [])
	if len(url_uri) >= MAX_URL_URI:
		return False, _("Sunt prea multe adrese proprii. Șterge una înainte.")
	url_uri.append(url)
	return True, ""


def stergeUrl(config, index):
	"""OK on a custom address: removes it from the list. -> removed address or None."""
	url_uri = config.get("url_uri", [])
	if 0 <= index < len(url_uri):
		return url_uri.pop(index)
	return None


# ------------------------------------------------------------------ country, region, country lists
# Country is chosen from DVB-I registry countries (Components/HdsDvbIRegistru: response remembered on disk). Country
# lists that are not test ones are taken automatically; user can remove one (lista_oprita) or add a test one
# (lista_pusa). Manually added addresses (url) and predefined lists remain as advanced option. Region comes from downloaded
# lists (RegionList), and numbering uses its LCN table.
MAX_REGIUNE = 128


def _codTara(text):
	return len(text) == 3 and text.isalpha() and text.isupper()


def _regiuneBuna(text):
	return 0 < len(text) <= MAX_REGIUNE and not any(c.isspace() or ord(c) < 32 or c in ",=#" for c in text)


def _registru(registru=None):
	if registru is not None:
		return registru
	from Components import HdsDvbIRegistru
	return HdsDvbIRegistru.cuListeLocale(HdsDvbIRegistru.incarca())


def _R():
	from Components import HdsDvbIRegistru
	return HdsDvbIRegistru


# A list removed by the user from the channel list does not return automatically. By default, the "Internet Channels
# (DVB-I)" bouquet is in the list and empty, with an explanation (DVB-I plugin, _asiguraBuchetul); when the
# user removes it from the channel list (Screens/ChannelSelection.removeBouquet), the flag below remembers this:
# the plugin no longer writes or links it, neither at boot nor at hourly reload. List downloading, status, and internet switching continue.
# The "Show list in channel list" row (DVB-I screen and web page) puts it back or removes it. The flag is a file
# separate from hdsdvbi.conf (writing settings would fix the chosen country), one word per line: tv, radio; in
# /etc/enigma2, so also in the settings copy.
CALE_SCOASA = "/etc/enigma2/hdsdvbi.scoasa"
FELURI_BUCHET = {"userbouquet.hdsdvbi.tv": "tv", "userbouquet.hdsdvbi.radio": "radio"}
R_IN_LISTA = "in_lista"


def felBuchet(fisier):
	"""'tv' / 'radio' for the file (or path, or reference with FROM BOUQUET) of a DVB-I bouquet, otherwise None."""
	text = fisier or ""
	if 'FROM BOUQUET "' in text:
		text = text.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]
	return FELURI_BUCHET.get(os.path.basename(text))


def listeScoase(cale=None):
	"""Types removed by the user from the channel list: set of 'tv', 'radio'."""
	try:
		with open(cale or CALE_SCOASA, "r", encoding="utf-8", errors="replace") as f:
			return set(c for c in f.read().split() if c in ("tv", "radio"))
	except (IOError, OSError):
		return set()


def tineMinteScoasa(feluri, scoasa=True, cale=None):
	"""Removed list flag set (scoasa=True) or cleared for given types. If no types remain, the file is
	deleted. -> True if something changed."""
	cale = cale or CALE_SCOASA
	vechi = listeScoase(cale)
	nou = (vechi | set(feluri)) if scoasa else (vechi - set(feluri))
	if nou == vechi:
		return False
	if scoasa:
		_pazaStieDeOm()
	try:
		if not nou:
			os.unlink(cale)
			return True
		tmp = cale + ".nou"
		with open(tmp, "w", encoding="utf-8") as f:
			f.write("".join("%s\n" % x for x in sorted(nou)))
		os.replace(tmp, cale)
		return True
	except (IOError, OSError) as eroare:
		print("[HdsDvbISetari] semnul listei scoase: %s" % eroare)
		return False


def _pazaStieDeOm():
	"""Image bouquet guard (Components/HdsBucheteOrfane, one-minute clock) re-links DVB-I TV and DVB-I Radio when both are
	missing at once, like after a channel list loaded by another program; current removal is by the user, like in the
	channel editor: the guard remembers it and does not put them back. Only if the guard is loaded (no import here)."""
	import sys
	O = sys.modules.get("Components.HdsBucheteOrfane")
	try:
		if O is not None and isinstance(getattr(O, "_PAZA", None), dict):
			O._PAZA["omul"] = True
	except Exception as eroare:
		print("[HdsDvbISetari] paza buchetelor: %s" % eroare)


def scoasaDeOm(fisier, cale=None):
	"""The user removed the `fisier` bouquet from the channel list (name, path, or reference): if it is DVB-I, it no longer
	puts itself back. -> True if it was remembered now."""
	fel = felBuchet(fisier)
	return bool(fel) and tineMinteScoasa([fel], True, cale)


def inListaDeCanale(cale_bouquets=None, cale=None):
	"""Row "Show list in channel list": yes when the DVB-I TV bouquet is actually in bouquets.tv and not removed by the user."""
	if "tv" in listeScoase(cale):
		return False
	try:
		with open(cale_bouquets or "/etc/enigma2/bouquets.tv", "r", encoding="utf-8", errors="replace") as f:
			return 'FROM BOUQUET "userbouquet.hdsdvbi.tv"' in f.read()
	except (IOError, OSError):
		return False


def comutaInLista(plugin=None, cale=None, cale_bouquets=None):
	"""OK on "Show list in channel list" row (and Yes/No from web): DVB-I list (TV and radio) put back in channel
	list, or removed, on the spot. -> True if currently in list."""
	return puneInLista(not inListaDeCanale(cale_bouquets, cale), plugin, cale)


def puneInLista(da, plugin=None, cale=None):
	"""DVB-I list put in channel list (yes) or removed (no): flag, then linking via plugin (without plugin only the
	flag). With yes, lists are also downloaded again so the empty bouquet fills up. -> yes."""
	tineMinteScoasa(["tv", "radio"], not da, cale)
	try:
		p = _plugin(plugin)
	except Exception:
		p = None
	try:
		if p is not None and hasattr(p, "legaInLista"):
			p.legaInLista(da)
	except Exception as eroare:
		print("[HdsDvbISetari] legarea listei DVB-I: %s" % eroare)
	if da and p is not None and getattr(p, "_manager", None) is not None:
		reincarca(plugin=p)
	return bool(da)


def rezervaPornita(config):
	return str(config.get("rezerva", "da")).lower() in ("da", "yes", "1", "true")


def comutaRezerva(config):
	config["rezerva"] = "nu" if rezervaPornita(config) else "da"


# TODO 1883 (Eduard 29.10.2026 13:24): "That is where lists from all countries go, per country, regardless of whether it is from
# Romania or other countries. As an additional source of channels that, if they work in that country, good, if not, also good." With
# toate_tarile (default yes), after the chosen country's lists come the real lists (not test ones) of other countries and those
# without a country, grouped by country (in a bouquet with a country tag: DVB-I plugin, grupeAdrese). Nothing is removed; the
# country choice remains (its lists first, the region). Registries provide the TARGET countries of a list, not whether it is blocked
# outside them: the "works only in <country>" label is applied only to channels that the local check (HdsDvbIIncercare) found
# disabled for the user's country, using the list's country (DVB-I plugin, "country" from channel state).
#
# DVI2 (0.8.0, Eduard 26.11.2026 17:32, assistants AS232/AS237: Lanus, SF8008 Italy, switched country 12 times to see the
# channels): "I thought DVB-I complete lists could be accessed and tested by anyone, regardless of the country". Now: registry
# test lists (and those of other countries) are also included by default (liste_proba = yes; one Yes/No line on screen and in
# web removes them all at once); any list of the chosen country is removed or added with OK (lista_oprita); checks
# remain when changing country (only the region is checked). The chosen country provides only the order (its lists first),
# the region, and the label. "No country" remains the "only manually added addresses" choice (as in the web page).

def toateTarilePornit(config):
	return str(config.get("toate_tarile", "da")).lower() in ("da", "yes", "1", "true")


def comutaToateTarile(config):
	config["toate_tarile"] = "nu" if toateTarilePornit(config) else "da"


def probaPornit(config):
	"""DVI2: and registry test lists (default yes)"""
	return str(config.get("liste_proba", "da")).lower() in ("da", "yes", "1", "true")


def comutaProba(config):
	config["liste_proba"] = "nu" if probaPornit(config) else "da"


def rtlItaliaPornit(config):
	return str(config.get("rtl_italia", "nu")).lower() in ("da", "yes", "1", "true")


def comutaRtlItalia(config):
	config["rtl_italia"] = "nu" if rtlItaliaPornit(config) else "da"


def mediasetLocalePornit(config):
	return str(config.get('mediaset_locale', 'nu')).lower() in ('da', 'yes', '1', 'true')


def comutaMediasetLocale(config):
	config['mediaset_locale'] = 'nu' if mediasetLocalePornit(config) else 'da'

def publicePornit(config):
	return str(config.get("liste_publice", "nu")).lower() in ("da", "yes", "1", "true")


def comutaPublice(config):
	config["liste_publice"] = "nu" if publicePornit(config) else "da"


def listeleAltorTari(config, registru=None):
	"""[{"address", "list", "provider", "country", "test"}]: lists from registries that are not of the chosen country (and not
	removed by user; DVI2: and test ones, as long as liste_proba is on), with group country (first target country; "" = no country),
	by country name (those without country at the end), then by name; [] with toate_tarile off"""
	if not toateTarilePornit(config):
		return []
	tara = (config.get("tara") or "").upper()
	oprite = set(config.get("liste_oprite", []))
	cu_proba = probaPornit(config)
	rez = []
	for l in _registru(registru).get("liste", []):
		if l.get("suplimentara") and not publicePornit(config):
			continue
		if (l.get("proba") and not cu_proba) or l["adresa"] in oprite:
			continue
		tinte = [t.upper() for t in l.get("tari", [])]
		if tara and tara in tinte:
			continue
		rez.append({"adresa": l["adresa"], "lista": l.get("lista", ""), "furnizor": l.get("furnizor", ""),
			"tara": tinte[0] if tinte else "", "proba": bool(l.get("proba"))})
	nume = dict((t, cheieNume(numeTara(t))) for t in set(x["tara"] for x in rez if x["tara"]))
	rez.sort(key=lambda x: (not x["tara"], nume.get(x["tara"], ""), x["proba"], x["lista"].lower()))
	return rez


def grupeAdrese(config, registru=None):
	"""{address: country code} for bouquet markers (DVB-I plugin): chosen country's lists -> its country,
	others -> their group country ("" = no country); {} with toate_tarile off (bouquet as before, no markers)"""
	if not toateTarilePornit(config):
		return {}
	rez = {}
	tara = (config.get("tara") or "").upper()
	if tara:
		for l in listeleTarii(config, registru):
			if l["aleasa"]:
				rez[l["adresa"]] = tara
	for l in listeleAltorTari(config, registru):
		rez.setdefault(l["adresa"], l["tara"])
	return rez


def tariDinRegistre(registru=None, config=None):
	"""[(code, how many lists, how many are not test)] from the remembered registry response. REP0112A (G6): with
	"Include additional public DVB-I lists" on No (default; and without config) only lists that are not additional, same rule
	as listeleTarii and adreseDeDescarcat: countries and numbers are those of the used lists, as in 0.8.0"""
	liste = _registru(registru).get("liste", [])
	if not publicePornit(config if config is not None else implicit()):
		liste = [l for l in liste if not l.get("suplimentara")]
	return _R().tari(liste)


def seteazaTara(config, tara):
	"""new country (3-letter code or "" = no country): old country's region is forgotten; DVI2: lists removed or added by user
	remain (previously they were deleted, and the user switched country to see other lists' channels).
	-> False for a bad code (nothing changed)"""
	tara = (tara or "").strip().upper()
	if tara and not _codTara(tara):
		return False
	if tara != config.get("tara", ""):
		config["tara"] = tara
		config["regiune"] = ""
	return True


def seteazaRegiune(config, regiune):
	regiune = (regiune or "").strip()
	if regiune and not _regiuneBuna(regiune):
		return False
	config["regiune"] = regiune
	return True


def listeleTarii(config, registru=None):
	"""[{"address", "list", "provider", "test", "chosen"}] for chosen country: first real ones, then test ones;
	[] without country"""
	R = _R()
	liste = R.aleTarii(_registru(registru).get("liste", []), config.get("tara", ""))
	oprite = set(config.get("liste_oprite", []))
	puse = set(config.get("liste_puse", []))
	cu_proba = probaPornit(config)
	rez = []
	for l in liste:
		if l.get("suplimentara") and not publicePornit(config):
			continue
		proba = bool(l.get("proba"))
		# DVI2: with liste_proba on (default) and test ones are chosen until the user removes them; off, as before:
		# only manually added ones (lista_pusa)
		aleasa = (l["adresa"] in puse) if (proba and not cu_proba) else (l["adresa"] not in oprite)
		rez.append({"adresa": l["adresa"], "lista": l.get("lista", ""), "furnizor": l.get("furnizor", ""),
			"proba": proba, "aleasa": aleasa})
	rez.sort(key=lambda x: x["proba"])
	return rez


def comutaListaTarii(config, adresa, registru=None):
	"""OK on a country list: chosen <-> removed. -> False for an address that is not of the country (nothing changed)"""
	for l in listeleTarii(config, registru):
		if l["adresa"] != adresa:
			continue
		cheie = "liste_puse" if (l["proba"] and not probaPornit(config)) else "liste_oprite"
		lista = config.setdefault(cheie, [])
		if adresa in lista:
			lista.remove(adresa)
		elif len(lista) < MAX_URL_URI:
			lista.append(adresa)
		else:
			return False
		return True
	return False


def adreseDeDescarcat(config, registru=None, plugin=None):
	"""download addresses, in order and without duplicates: chosen country lists, other countries' lists, then checked predefined
	ones, then manually added addresses. Without country ("No country": only manually added addresses), nothing from
	registries."""
	rez = []
	if config.get("tara"):
		try:
			rez += [l["adresa"] for l in listeleTarii(config, registru) if l["aleasa"]]
		except Exception as eroare:
			print("[HdsDvbISetari] listele tarii: %s" % eroare)
		try:
			rez += [l["adresa"] for l in listeleAltorTari(config, registru)]
		except Exception as eroare:
			print("[HdsDvbISetari] listele celorlalte tari: %s" % eroare)
	if config.get("tara") == "ITA" and rtlItaliaPornit(config):
		from Components import HdsDvbIItalia as Italia
		if Italia.ADRESA not in rez:
			rez.append(Italia.RTL_ADRESA)
	bifate = set(config.get("predefinite", []))
	if config.get('tara') == 'ITA' and mediasetLocalePornit(config):
		rez.append('hds:mediaset-locale')
	rez += [a for c, _d, a, _t in listePredefinite(plugin) if c in bifate]
	rez += list(config.get("url_uri", []))
	vazute = set()
	unice = []
	for a in rez:
		if a not in vazute:
			vazute.add(a)
			unice.append(a)
	return unice


# DVI2 (Eduard 26.11.2026 17:39): country names in the user's language, whatever the country (menu in Italian: "Germania",
# in Turkish: "Almanya"), and order by translated name, as in antenna location and YouTube (YTN3): common image
# table, Components/HdsLocul (245 countries, translated in all menu languages; numeTaraAfisat, cheieAfisare with
# Romanian alphabet in Romanian). DVB-I registries give 3-letter codes: ISO 3166-1 alpha-3 + alpha-2 pairs below
# (data, not text; XKX = Kosovo, as in GeoNames). What is not there: short table from HdsListeCabluTerestru, then code.
_ISO3 = ("ABWAW AFGAF AGOAO AIAAI ALAAX ALBAL ANDAD AREAE ARGAR ARMAM ASMAS ATAAQ ATFTF ATGAG AUSAU AUTAT AZEAZ BDIBI "
	"BELBE BENBJ BESBQ BFABF BGDBD BGRBG BHRBH BHSBS BIHBA BLMBL BLRBY BLZBZ BMUBM BOLBO BRABR BRBBB BRNBN BTNBT "
	"BVTBV BWABW CAFCF CANCA CCKCC CHECH CHLCL CHNCN CIVCI CMRCM CODCD COGCG COKCK COLCO COMKM CPVCV CRICR CUBCU "
	"CUWCW CXRCX CYMKY CYPCY CZECZ DEUDE DJIDJ DMADM DNKDK DOMDO DZADZ ECUEC EGYEG ERIER ESHEH ESPES ESTEE ETHET "
	"FINFI FJIFJ FLKFK FRAFR FROFO FSMFM GABGA GBRGB GEOGE GGYGG GHAGH GIBGI GINGN GLPGP GMBGM GNBGW GNQGQ GRCGR "
	"GRDGD GRLGL GTMGT GUFGF GUMGU GUYGY HKGHK HMDHM HNDHN HRVHR HTIHT HUNHU IDNID IMNIM INDIN IOTIO IRLIE IRNIR "
	"IRQIQ ISLIS ISRIL ITAIT JAMJM JEYJE JORJO JPNJP KAZKZ KENKE KGZKG KHMKH KIRKI KNAKN KORKR KWTKW LAOLA LBNLB "
	"LBRLR LBYLY LCALC LIELI LKALK LSOLS LTULT LUXLU LVALV MACMO MAFMF MARMA MCOMC MDAMD MDGMG MDVMV MEXMX MHLMH "
	"MKDMK MLIML MLTMT MMRMM MNEME MNGMN MNPMP MOZMZ MRTMR MSRMS MTQMQ MUSMU MWIMW MYSMY MYTYT NAMNA NCLNC NERNE "
	"NFKNF NGANG NICNI NIUNU NLDNL NORNO NPLNP NRUNR NZLNZ OMNOM PAKPK PANPA PCNPN PERPE PHLPH PLWPW PNGPG POLPL "
	"PRIPR PRKKP PRTPT PRYPY PSEPS PYFPF QATQA REURE ROURO RUSRU RWARW SAUSA SDNSD SENSN SGPSG SGSGS SHNSH SJMSJ "
	"SLBSB SLESL SLVSV SMRSM SOMSO SPMPM SRBRS SSDSS STPST SURSR SVKSK SVNSI SWESE SWZSZ SXMSX SYCSC SYRSY TCATC "
	"TCDTD TGOTG THATH TJKTJ TKLTK TKMTM TLSTL TONTO TTOTT TUNTN TURTR TUVTV TWNTW TZATZ UGAUG UKRUA UMIUM URYUY "
	"USAUS UZBUZ VATVA VCTVC VENVE VGBVG VIRVI VNMVN VUTVU WLFWF WSMWS YEMYE ZAFZA ZMBZM ZWEZW XKXXK")
_ALFA2 = {}


def _locul():
	try:
		from Components import HdsLocul
		return HdsLocul
	except Exception:
		return None


def numeTara(cod):
	"""country name in chosen language: common image table (Components/HdsLocul, DVI2), then short table
	from Components/HdsListeCabluTerestru; code if in neither"""
	if not cod:
		return _("Nicio țară")
	if not _ALFA2:
		_ALFA2.update((x[:3], x[3:]) for x in _ISO3.split())
	L = _locul()
	if L is not None and _ALFA2.get(cod):
		try:
			nume = L.numeTaraAfisat(_ALFA2[cod])
			if nume and nume != _ALFA2[cod]:
				return nume
		except Exception as eroare:
			print("[HdsDvbISetari] numele tarii %s: %s" % (cod, eroare))
	try:
		from Components.HdsListeCabluTerestru import nume_tara
		return nume_tara(cod)
	except Exception:
		return cod


def cheieNume(text):
	"""DVI2: sort key of a displayed name, as in antenna location (HdsLocul.cheieAfisare: Romanian alphabet in Romanian,
	otherwise letters without marks); without HdsLocul, letters without marks and without uppercase"""
	L = _locul()
	if L is not None:
		try:
			return L.cheieAfisare(text or "")
		except Exception:
			pass
	import unicodedata
	t = unicodedata.normalize("NFKD", text or "")
	return ("".join(c for c in t if not unicodedata.combining(c)).lower(), text or "")


def tariOrdonate(registru=None, config=None):
	"""[(code, name, how many lists, how many are not test)] in name order (in chosen language); config as in tariDinRegistre"""
	rez = [(cod, numeTara(cod), n, reale) for cod, n, reale in tariDinRegistre(registru, config)]
	rez.sort(key=lambda x: cheieNume(x[1]))
	return rez


def tariVecine(config, pas, registru=None):
	"""previous country (step -1) or next (step +1) in name order; after the last comes "no country" ("")"""
	coduri = [""] + [c for c, _n, _a, _b in tariOrdonate(registru, config)]
	tara = config.get("tara", "")
	i = coduri.index(tara) if tara in coduri else 0
	return coduri[(i + pas) % len(coduri)]


def _dateStare(stare=None):
	if stare is not None:
		return stare
	try:
		from Components import HdsDvbIDate
		return HdsDvbIDate.stare()
	except Exception:
		return {}


def faraListe(stare=None):
	"""(True, country) when the last DVB-I reload found that the current country (3-letter code) has no lists in
	registries (Plugins/SystemPlugins/HdsDvbI, status "fara_liste"); otherwise (False, ""). Used by channel list (OK
	and empty DVB-I bouquet text) and list web page."""
	try:
		st = _dateStare(stare) or {}
		if st.get("fara_liste") and st.get("tara"):
			return True, st.get("tara")
	except Exception as e:
		print("[HdsDvbISetari] starea DVB-I: %s" % e)
	return False, ""


def regiuniTarii(config, stare=None, registru=None):
	"""[(id, name, level)] chosen regions of downloaded country lists (without non-selectable groups), no duplicates;
	[] when lists have no regions"""
	adrese = set(l["adresa"] for l in listeleTarii(config, registru) if l["aleasa"]) if config.get("tara") else set()
	rez, vazute = [], set()
	for l in _dateStare(stare).get("liste") or []:
		if l.get("adresa") not in adrese:
			continue
		for r in l.get("regiuni") or []:
			if r.get("alegere") and r.get("id") not in vazute:
				vazute.add(r["id"])
				rez.append((r["id"], r.get("nume") or r["id"], int(r.get("nivel") or 0)))
	return rez


def numeRegiune(config, stare=None, registru=None):
	reg = config.get("regiune", "")
	if not reg:
		return _("toată țara")
	for rid, nume, _n in regiuniTarii(config, stare, registru):
		if rid == reg:
			return nume
	return reg


def regiuneVecina(config, pas, stare=None, registru=None):
	ids = [""] + [r for r, _n, _v in regiuniTarii(config, stare, registru)]
	reg = config.get("regiune", "")
	i = ids.index(reg) if reg in ids else 0
	return ids[(i + pas) % len(ids)]


def oraText(ora, acum=None):
	"""'today, 19:40' or '16.10, 19:40'; '' without time"""
	if not ora:
		return ""
	t = time.localtime(ora)
	a = time.localtime(time.time() if acum is None else acum)
	if t[:3] == a[:3]:
		return _("azi, %s") % time.strftime("%H:%M", t)
	return time.strftime("%d.%m, %H:%M", t)


def rezumatEcran(config, registru=None, stare=None, reincarcare=None, acum=None):
	"""(color, major status, details) for screen and web page header: color "good", "amber", "bad" or "weak".
	Only what was found: downloaded lists, channels, time; no assumptions."""
	stare = _dateStare(stare)
	reincarcare = reincarcare if reincarcare is not None else stareReincarcare()
	tara = config.get("tara", "")
	liste = stare.get("liste") or []
	ok = [l for l in liste if l.get("ok")]
	canale = len(stare.get("canale") or [])
	cap = numeTara(tara) if tara else _("Fără țară")
	if not esteActiv(config):
		return "slab", _("DVB-I oprit"), _("Listele nu se mai descarcă. Pornește DVB-I din Adrese puse de mână (avansat).")
	if reincarcare.get("in_curs"):
		return "chihlimbar", _("Se reîncarcă listele DVB-I..."), _("Listele se descarcă acum de pe internet.")
	if tara == "ITA":
		from Components import HdsDvbIItalia as Italia
		alte_italiene = [l for l in listeleTarii(config, registru) if l["adresa"] != Italia.ADRESA and not l["proba"]]
		if not alte_italiene and Italia.ADRESA in adreseDeDescarcat(config, registru):
			return "chihlimbar", Italia.NUME, _(Italia.MESAJ)
	ale_tarii = set(l["adresa"] for l in listeleTarii(config, registru) if l["aleasa"]) if tara else set()
	rezultate_tara = dict((l.get("adresa"), l) for l in liste if l.get("adresa") in ale_tarii)
	if ale_tarii and ale_tarii == set(rezultate_tara) and all(
			not l.get("ok") and l.get("cod") in (404, 410) for l in rezultate_tara.values()):
		return "chihlimbar", _("Your country currently has no public DVB-I list"), _(
			"All selected lists for this country have been removed from their servers (HTTP 404/410). "
			"The receiver checks again automatically. Previously saved channels are kept.")
	if not tara and not adreseDeDescarcat(config, registru):
		return "slab", _("Nicio țară aleasă"), _("Alege țara: listele ei de canale se iau singure din registrele DVB-I și se actualizează din oră în oră.")
	if tara and not adreseDeDescarcat(config, registru):
		if not listeleTarii(config, registru):
			return "chihlimbar", "%s · %s" % (cap, _("nicio listă încă")), _(
				"Registrele DVB-I nu au încă nicio listă pentru această țară. Receptorul verifică singur în fiecare zi.")
		return "chihlimbar", "%s · %s" % (cap, _("nicio listă aleasă")), _(
			"Registrele DVB-I nu au pentru această țară decât liste de probă. Poți bifa una mai jos, ca s-o încerci.")
	if liste and not ok:
		return "rau", _("Nicio listă nu s-a putut descărca"), _("Ultima încercare: %s. Canalele de dinainte rămân.") % (
			oraText(stare.get("ora"), acum) or "?")
	if not liste:
		return "chihlimbar", "%s · %s" % (cap, _("listele nu s-au descărcat încă")), _(
			"Apasă Verde ca să le descarci acum.")
	text = "%s · %s %d · %s %d" % (cap, _("liste:"), len(ok), _("canale:"), canale)
	detalii = _("Listele se iau singure din registrele DVB-I și se actualizează din oră în oră. Ultima actualizare: %s.") % (
		oraText(stare.get("ora"), acum) or "?")
	if len(ok) < len(liste):
		detalii += " " + _("Liste care nu s-au descărcat: %d.") % (len(liste) - len(ok))
	return "bun", text, detalii


def textIncercari(rez, incercare=None):
	"""row with channels tested from home; res = {status: count} (Components/HdsDvbIDate.rezumat)"""
	if incercare and incercare.get("in_curs"):
		return _("Se încearcă din casă canalele: %d din %d") % (incercare.get("facute", 0), incercare.get("total", 0))
	total = sum(rez.values())
	if not total:
		return _("Canalele încercate din casă: niciun canal în listă")
	if rez.get("", 0) == total:
		return _("Canalele încercate din casă: încă neîncercate")
	text = _("Canalele încercate din casă: merg %d, oprite pentru țara ta %d, adrese moarte %d, fără răspuns %d") % (
		rez.get("merge", 0), rez.get("oprit_tara", 0), rez.get("adresa_moarta", 0), rez.get("nu_raspunde", 0))
	if rez.get("drm"):
		# DRM1: encrypted with DRM (Components/HdsDvbIIncercare.DRM); remain in channel list with their label (DVI2)
		text += ". " + _("Protejate (DRM), pe care receptorul nu le poate decripta: %d") % rez["drm"]
	return text


def numarAscunse(stare=None):
	"""EPG2: (how many channels are hidden from bouquet until they work again, how many addresses were removed from lists: test clips
	and images), from DVB-I status"""
	stare = _dateStare(stare)
	ascunse = sum(1 for c in stare.get("canale") or [] if c.get("ascuns"))
	scoase = stare.get("scoase")
	try:
		n_scoase = sum(int(v) for v in scoase.values()) if isinstance(scoase, dict) else 0
	except (TypeError, ValueError):
		n_scoase = 0
	return ascunse, n_scoase


def textAscunse(stare=None):
	"""EPG2: phrase from the test row explanation: channels that don't work from home do not appear in the channel list
	until they work again, test clips and images don't enter at all; with current numbers. DVI2 (Eduard 26.11.2026 17:34-17:36,
	"don't hide anything"): those blocked for the country (started with VPN) and those with DRM remain in the list, with
	their label. DRL0412A: and why DRM ones cannot be played (TEXT_DRM_LICENTA, short; startup message has full explanation)"""
	ascunse, scoase = numarAscunse(stare)
	text = _("Canalele blocate pentru țara ta și cele protejate (DRM) rămân în lista de canale, cu eticheta lor: pe cele "
		"blocate le poți porni cu VPN-ul. Cele cu adresă moartă sau fără răspuns nu apar până merg din nou; clipurile și "
		"imaginile de probă din liste nu intră deloc.")
	if ascunse or scoase:
		text += " " + _("Acum ascunse: %d, scoase: %d.") % (ascunse, scoase)
	return text + " " + _(TEXT_DRM_LICENTA)


def textFaraRegistre(raspuns):
	"""message when no registry provided lists: what was asked and what each answered (only what was measured)"""
	parti = []
	for r in (raspuns or {}).get("registre", []):
		adresa = r.get("adresa", "")
		gazda = adresa.split("/")[2] if "://" in adresa else adresa
		parti.append("%s: %s" % (gazda, _("nu a răspuns") if r.get("liste", -1) < 0 else _("liste: %d") % r.get("liste", 0)))
	if parti:
		return _("Niciun registru DVB-I nu a dat liste (%s). Verifică legătura receptorului la internet.") % "; ".join(parti)
	return _("Niciun registru DVB-I nu a dat liste. Verifică legătura receptorului la internet.")


def canaleLista(stare, adresa):
	"""how many channels (TV and radio) the list provided at the last download in the bouquet (EPG2: without those hidden until they work
	again), or None if not downloaded"""
	for l in stare.get("liste") or []:
		if l.get("adresa") == adresa and l.get("ok"):
			return max(0, int(l.get("tv", 0)) + int(l.get("radio", 0)) - int(l.get("ascunse", 0) or 0))
	return None


# ------------------------------------------------------------------ lists that do not respond (DVK, 15.11.2026)
# A list that does not respond stays in increasing pause (Components/HdsDvbISurse, DVJ). DVB-I screen, advanced
# screen and web page say for each list how long it hasn't responded and when it will be tried again. Data comes from
# the same status as the plugin (plugin._sources()): a second file read would lag, because status is read once.
TEXT_SEMN_NU_RASPUNDE = N_("nu răspunde")
# DRL0412A: why protected channels cannot be played, short, in test row
# explanation (textAscunse) and in /dvb-i web page note (HdsWebControl/internet_web.py); full explanation is in
# the channel startup message (Components/HdsFilmRedare.TXT_DRM_LICENTA)
TEXT_DRM_LICENTA = N_("Canalele protejate (DRM) nu se pot reda pe receptor: de obicei, licența lor PlayReady este contra cost și se dă numai producătorilor de receptoare.")


def _surse(plugin=None):
	try:
		f = getattr(_plugin(plugin), "_surse", None)
		return f() if f is not None else None
	except Exception:
		return None


def _deCand(secunde):
	"""'Not responding for 3 days.' from seconds passed since first failure (days over a day, hours under a day)"""
	ore = int(max(0, secunde)) // 3600
	zile = ore // 24
	if zile >= 2:
		# Romanian: 20-99 (and 100, 200 ...) require "de" before the noun
		if zile % 100 == 0 or zile % 100 >= 20:
			return _("Nu răspunde de %d de zile.") % zile
		return _("Nu răspunde de %d zile.") % zile
	if zile == 1:
		return _("Nu răspunde de o zi.")
	if ore >= 20:
		return _("Nu răspunde de %d de ore.") % ore
	if ore >= 2:
		return _("Nu răspunde de %d ore.") % ore
	if ore == 1:
		return _("Nu răspunde de o oră.")
	return _("Nu răspunde de mai puțin de o oră.")


def textNuRaspunde(adresa, surse=None, acum=None, plugin=None):
	"""'' if list responds (or wasn't tested), otherwise full phrase: 'Not responding for 3 days. Next
	attempt: today, 14:30.' Read-only; nothing for the user to choose or confirm."""
	su = surse if surse is not None else _surse(plugin)
	if su is None or not adresa:
		return ""
	try:
		v = su.faraRaspuns(adresa)
	except Exception:
		return ""
	if not v:
		return ""
	prima, _urmatoarea = v
	acum = time.time() if acum is None else acum
	if acum < prima - 300:
		# receiver clock is behind (boot before NTP): neither duration nor pause time are true, and the
		# plugin tries it anyway at the next pass (HdsDvbISurse.inPauza, CEAS_INAPOI_S); we say nothing
		return ""
	text = _deCand(acum - prima)
	try:
		pana = su.inPauza(adresa, acum)
	except Exception:
		pana = 0
	if pana:
		return "%s %s" % (text, _("Următoarea încercare: %s.") % oraText(pana, acum))
	return "%s %s" % (text, _("Se încearcă din nou la următoarea reîncărcare."))


def stariAdrese(adrese, surse=None, acum=None, plugin=None):
	"""{address: textNuRaspunde} only for addresses that do not respond (web page, advanced screen)"""
	su = surse if surse is not None else _surse(plugin)
	rez = {}
	if su is None:
		return rez
	for a in adrese or []:
		t = textNuRaspunde(a, su, acum)
		if t:
			rez[a] = t
	return rez


# actions of TV screen rows (Screens/HdsDvbI.py HdsDvbISetup)
R_TARA = "tara"
R_REGIUNE = "regiune"
R_LISTA = "lista"
R_REZERVA = "rezerva"
R_TOATE = "toate_tarile"
R_PROBA = "liste_proba"
R_RTL = "rtl_italia"
R_MEDIASET = 'mediaset_locale'
TEXT_MEDIASET = N_('Include Mediaset din listele mele')
AJUTOR_MEDIASET = N_('Da: folosește cele patru canale Mediaset publice deja existente în listele receptorului. Nu adaugă conturi, parole sau adrese de mână. Este o completare locală, separată de lista națională DVB-I.')

R_PUBLIC = "liste_publice"
TEXT_PUBLIC = N_("Include listele publice suplimentare DVB-I")
AJUTOR_PUBLIC = N_("Adaugă listele publicate în registrul DVB, inclusiv 3Cat, radiourile Get Me Radio și listele de demonstrație disponibile. Siglele vin direct de la sursele din liste. Disponibilitatea canalelor depinde de furnizor și de țară.")
TEXT_RTL = N_("Include și canalele RTL Italia")
AJUTOR_RTL = N_("Adaugă în buchetul DVB-I cele nouă canale RTL din surse oficiale de internet, când țara aleasă este Italia. Sunt o completare, separată de lista națională DVB-I; dacă Italia Internet este deja aleasă, canalele apar o singură dată.")
R_INCERCARI = "incercari"
R_AVANSAT = "avansat"
R_INCHIDE = "inchide"


def randuriSetari(config, registru=None, stare=None, rez=None, incercare=None, surse=None, acum=None, in_lista=None):
	"""DVB-I screen lines: [(text, action, value, explanation, checkmark)], in the order from the Stitch sheet (dvbi-048);
	checkmark = True / False for country lists (box drawn by screen), None for others. DVK: checked list that does
	not respond has the short sign in the line and the full phrase (since when, next attempt) in the explanation. in_lista:
	line "Show list in channel list" (None = read now, inListaDeCanale)."""
	stare = _dateStare(stare)
	surse = surse if surse is not None else _surse()
	r = [("%s %s" % (_("Țara:"), numeTara(config.get("tara", ""))), R_TARA, None,
		_("STÂNGA/DREAPTA schimbă țara. OK deschide lista țărilor din registrele DVB-I."), None)]
	if config.get("tara") and regiuniTarii(config, stare, registru):
		r.append(("%s %s" % (_("Regiunea:"), numeRegiune(config, stare, registru)), R_REGIUNE, None,
			_("STÂNGA/DREAPTA schimbă regiunea. Ordinea canalelor urmează numerele date pentru regiunea ta."), None))
	for l in listeleTarii(config, registru) if config.get("tara") else []:
		n = canaleLista(stare, l["adresa"])
		text = l["lista"] or l["adresa"]
		if n is not None and l["aleasa"]:
			text += " · %s %d" % (_("canale:"), n)
		elif l["proba"]:
			text += " (%s)" % _("listă de probă")
		expl = _("OK scoate sau pune lista. Furnizor: %s.") % (l["furnizor"] or "?")
		if l["adresa"] == "hds:italia-internet":
			from Components import HdsDvbIItalia as Italia
			expl += " " + _(Italia.MESAJ)
		if l["proba"]:
			expl += " " + _("Listă de probă a registrului: canalele ei pot să nu meargă.")
		nu = textNuRaspunde(l["adresa"], surse, acum) if l["aleasa"] and surse is not None else ""
		if nu:
			text += " · %s" % _(TEXT_SEMN_NU_RASPUNDE)
			expl = "%s %s" % (nu, expl)
		r.append((text, R_LISTA, l["adresa"], expl, bool(l["aleasa"])))
	if config.get("tara") == "ITA":
		r.append(('%s: %s' % (_(TEXT_MEDIASET), _('da') if mediasetLocalePornit(config) else _('nu')),
			R_MEDIASET, None, _(AJUTOR_MEDIASET), None))
		r.append(("%s: %s" % (_(TEXT_RTL), _("da") if rtlItaliaPornit(config) else _("nu")),
			R_RTL, None, _(AJUTOR_RTL), None))
	alte = listeleAltorTari(config, registru) if config.get("tara") and toateTarilePornit(config) else []
	n_alte = len(alte)
	text = "%s %s" % (_("Liste din toate țările:"), (_("da") + (" · %s %d" % (_("liste:"), n_alte) if n_alte else ""))
		if toateTarilePornit(config) else _("nu"))
	expl = _("OK pornește sau oprește. După listele țării tale vin cele ale celorlalte țări, grupate pe țări: canalele merg "
		"dacă furnizorul le lasă și din țara ta.")
	# DVI2: other countries' lists have no rows; those not responding now are seen here (how many, which, and when they are tested
	# again), they don't stay in pause without a sign
	nu_alte = []
	if surse is not None:
		for l in alte:
			nu = textNuRaspunde(l["adresa"], surse, acum)
			if nu:
				nume = l["lista"] or l["adresa"]
				nu_alte.append("%s (%s): %s" % (nume, numeTara(l["tara"]), nu) if l["tara"] else "%s: %s" % (nume, nu))
	if nu_alte:
		text += " · %s %d" % (_(TEXT_SEMN_NU_RASPUNDE) + ":", len(nu_alte))
		expl += " " + " ".join(nu_alte)
	r.append(("%s: %s" % (_(TEXT_PUBLIC), _("da") if publicePornit(config) else _("nu")),
		R_PUBLIC, None, _(AJUTOR_PUBLIC), None))
	r.append((text, R_TOATE, None, expl, None))
	r.append(("%s %s" % (_("Și listele de probă:"), _("da") if probaPornit(config) else _("nu")), R_PROBA, None,
		_("OK pornește sau oprește. Listele de probă ale registrelor, din toate țările, intră și ele: canalele lor pot să "
		"nu meargă."), None))
	r.append(("%s %s" % (_("Trecere singură pe internet când satelitul nu se recepționează:"),
		_("da") if rezervaPornita(config) else _("nu")), R_REZERVA, None,
		_("Când satelitul unui canal nu se recepționează, imaginea vine singură de pe internet, dacă lista are canalul; se întoarce pe satelit când semnalul revine.") + " " +
		_("The same option is in Menu > Settings > Channel list settings: \"When a channel fails to start, automatically switch to the station's DVB-I source\". It is enabled by default and independent of switching to another channel with the same name."), None))
	r.append((textIncercari(rez or {}, incercare), R_INCERCARI, None,
		_("OK încearcă din nou toate canalele, din casa ta. Cele oprite pentru țara ta se pot vedea cu VPN-ul receptorului pornit.")
		+ " " + textAscunse(stare), None))
	if in_lista is None:
		in_lista = inListaDeCanale()
	r.append(("%s: %s" % (_("Arată lista în lista de canale"), _("da") if in_lista else _("nu")), R_IN_LISTA, None,
		_("OK pune lista Canale de pe internet (DVB-I) în lista de canale sau o scoate. Scoasă, nu mai revine singură."),
		None))
	r.append(("%s %d" % (_("Adrese puse de mână și liste predefinite (avansat):"), len(config.get("url_uri", [])) +
		len(config.get("predefinite", []))), R_AVANSAT, None,
		_("OK deschide adresele puse de mână, listele predefinite și pornirea DVB-I."), None))
	r.append((_("Închide"), R_INCHIDE, None, "", None))
	return r


# ------------------------------------------------------------------ registry query (on a thread)
_REGISTRE = {"in_curs": False, "ora": 0}


def stareRegistre():
	return dict(_REGISTRE)


def intreabaRegistrele(la_gata=None, acum=None, intreaba=None, salveaza=None, fir=True):
	"""Query all registers on a thread and write the response to disk; la_gata(response) on thread enigma2 (or in-place,
	without reactor). -> False if a query is already in progress. 'query'/'save'/'thread' are for testing."""
	acum = time.time() if acum is None else acum
	if _REGISTRE["in_curs"] and acum - _REGISTRE["ora"] < MAX_REINCARCARE_S:
		return False
	_REGISTRE.update(in_curs=True, ora=acum)
	R = _R()
	intreaba = intreaba or R.intreabaToate
	salveaza = salveaza or R.salveaza

	def _lucru():
		raspuns = None
		try:
			raspuns = intreaba()
			if raspuns.get("liste"):
				salveaza(raspuns)
		except Exception as eroare:
			print("[HdsDvbISetari] registrele: %s" % eroare)
		_REGISTRE.update(in_curs=False)
		if la_gata is not None:
			try:
				from twisted.internet import reactor
				reactor.callFromThread(la_gata, raspuns)
			except Exception:
				la_gata(raspuns)

	if fir:
		import threading
		threading.Thread(target=_lucru, name="HdsDvbI-registre", daemon=True).start()
	else:
		_lucru()
	return True


# ------------------------------------------------------------------ search now (channel list, web page)
def cautaAcum(la_gata=None, plugin=None):
	"""Latest DVB-I lists now: registers queried again, then reload with settings from file (receiver country
	when the user hasn't chosen another); after that, hourly reload runs automatically. la_gata(success, error) on
	thread enigma2. -> False if a search or reload is already in progress."""
	if _REINCARCARE["in_curs"] and time.time() - _REINCARCARE["ora"] < MAX_REINCARCARE_S:
		return False

	def _dupaRegistre(raspuns):
		if not reincarca(la_gata=la_gata, plugin=plugin) and la_gata is not None:
			la_gata(False, "")
	return intreabaRegistrele(la_gata=_dupaRegistre)


# ------------------------------------------------------------------ reloading
def stareReincarcare():
	return dict(_REINCARCARE)


def reincarca(la_gata=None, plugin=None, acum=None):
	"""Reload now (like DVB-I Reload Now on TV): manager receives settings from file, then plugin.reincarca_acum
	on its thread. `la_gata(success, error)` comes on thread enigma2. -> False if a reload is already in progress
	(does not start a second one)."""
	acum = time.time() if acum is None else acum
	# A reload "in progress" for more than MAX_REINCARCARE_S no longer responds (its thread did not provide the result): it no longer stops.
	if _REINCARCARE["in_curs"] and acum - _REINCARCARE["ora"] < MAX_REINCARCARE_S:
		return False
	p = _plugin(plugin)
	_REINCARCARE.update(in_curs=True, gata=False, succes=None, eroare="", ora=acum, fara_liste=False)
	manager = getattr(p, "_manager", None)
	if manager is not None:
		try:
			manager._config = citeste()
		except Exception as eroare:
			print("[HdsDvbISetari] setarile managerului: %s" % eroare)

	def _gata(succes, eroare=None):
		fara = bool(succes) and bool((getattr(p, "_FARA_LISTE", None) or [False])[0])
		_REINCARCARE.update(in_curs=False, gata=True, succes=bool(succes), eroare=str(eroare or ""), fara_liste=fara)
		if la_gata is not None:
			la_gata(succes, eroare)

	try:
		p.reincarca_acum(la_gata=_gata)
	except Exception as eroare:
		_gata(False, str(eroare))
	return True
