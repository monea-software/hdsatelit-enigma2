# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# traducere_subtitrari_web.py: "Subtitle translation" in the web interface (HdsWebControl), the pair of the TV
# screen (Screens/HdsTraducereSubtitrari.py) for automatic translation of text subtitles (teletext, files, and text
# read from DVB subtitles). Also here, as on TV: "Translate bottom bar" (bar: titles of current and next show on the
# bottom bar, with translation on), "Translate EPG" (epg) and guide counter, from Components/HdsTraducereEpg.py
# (status has bar, bara_activ and traducere_pornita); "Translate teletext", "Translated teletext"
# (teletext_mod), "Translate HbbTV" (hbbtv) and their counter, from Components/HdsTraducereTexte.py (status
# "texte_tradus"; zero with what=texts).
#
# SINGLE LOGIC: settings (config.hds_traducere), services, keys, test, counter, instructions, and privacy text come
# from Components/HdsTraducereSubtitrari.py, exactly what the screen uses. Notifications placed by the module
# on settings link the core (eSubtitleWidget) by themselves to any change saved from here.
#
# KEYS: can only be written and deleted. Responses only say if a service has a key (chei().stare()), never the key; the
# key is received ONLY from a POST request body: written in the address (which remains in browser history and logs) it
# is rejected and not saved. Twisted mixes arguments from the address with those from the body in request.args, so
# the address is read separately from request.uri. A server's key (LibreTranslate, compatible OpenAI, own address) is
# linked to the address saved then and leaves only towards it (T.cheiePentru): an address changed from here to
# another server does not receive the old key. As long as the key file was set aside at startup (could no longer be
# read on this receiver), the status has chei_din_nou (T.textCheiDinNou), shown next to the key, as on TV.
#
# Routes (all via common gateway HdsJsonResource: local network, then ?token= or associated browser cookie;
# changes require cookie, POST, same origin, and panel CSRF header): GET
#   /api/translation-subtitles values, choices, what each service requires, which service has a key, what is
#                                               missing, privacy, instructions for all services, and translator
#                                               status (counter, test, pause) POST
#   /api/translation-subtitles-set any of the values (and reserves=code,code in order); a bad value
#                                               rejects everything (nothing changed); principal=<code > alone:
#   "Make main" POST /api/translation-subtitles-key body: service=<code >&key=<key> (empty key =
#                                               deleted); for service=own the key is the value of the
#   own address header POST /api/translation-subtitles-test starts "Test translation"; result comes in the
#   status from GET POST /api/translation-subtitles-zero counter
#   set to zero GET /translation-subtitles page
#
# SERVICES appear in the order from T.SERVICES (Azure first, the factory one), with short label (T.LABELS) under the
# choice; automatic payment warning (Google Cloud) is shown under the service choice and before the steps in the
# instructions.
#
# OWN ADDRESS (own): its rows (template-address, method, body, body type, header name, response type, path)
# are seen only when chosen; body and its type only at POST, path only at JSON response. Header value is the
# password field of the key (key route, service=own). At save, a bad address is refused (scheme, username and password,
# spaces, places in server name, http outside the house, receiver address itself: T.clasaAdresa, same for LibreTranslate
# / compatible OpenAI addresses, with the message translated from the module), a bad header name or path, a body
# too long or with control characters; missing {text} and broken JSON body tells them "what is missing" (fields
# are saved one by one, so they cannot be requested all at once). Body is kept on a single line
# (T.curataCorp).
# BACKUP SERVICES: list in order (config.hds_traducere.reserves, T.reserves / T.rezerveValide), with Up, Down,
# Remove and Add (only services not already in the chain), saved via set (reserves=code,code); status of each
# (running, waiting, stopped after key refusals, stopped until settings change, unused for missing fields)
# and counter (on reserve, rows of each service, passes) come from state(); main status stays next to
# its name. SERVICES STOPPED after key refusals (state()["stopped"]: what happened and what to do,
# texts already translated from the module, like the message on TV) are shown in the probe card. GROQ AND
# CLOUDFLARE WORKERS: model (model_groq, model_cloudflare; models proposed from T.MODELE_GROQ and
# T.MODELE_CLOUDFLARE in the field list) and, at Cloudflare, account ID (cont_cloudflare, 32 hex characters, verified
# on save with T.contCloudflareBun, as on TV). Azure
# REGION is chosen from a list (T.REGIUNI_AZURE, with Global); an old value from outside the list remains shown
# as such. At test: Details (exact error code) and the region found by itself. Counter: On time, waiting = translation
# arrived while the screen was waiting empty (original not seen); Translated after display = only when the original
# was actually seen. Above, link
# to the step-by-step page (/translation-configuration). Translation (test, last pages) is written in the
# color of the translation displayed under the original on TV (#fff3b0, lib/gui/esubtitle.cpp), original white.
#
# MAIN SERVICE: top of the "Main service: ..." reserve card; next to each ready service ("ready" status, T.serviciiGata:
# complete fields) is the "Make main" button, both in the reserve list and below it for ready services not in the list.
# The button sends principal=<code_id> to settings, alone in the request (T.punePrincipal: the new main exits the reserves,
# the former enters first; saved on the spot). The step-by-step page (/translation-configuration) sends the same. LANGUAGE:
# response messages (value refusal, "Saved."), error types, key status, and new page texts (the "Translate bottom
# bar" row, its status in the guide card) pass through _t (enigma2 translation, menu language), so the message is in
# a single language even when the advice comes translated from the module (T.textMotivAdresa). The field names in the
# refusal message are those from the TV (already translated). Page texts arrive in GET status ("texts"); the
# script overlays them on the Romanian ones in the HTML (which remain for those without the language).
# KEY STATUS: from T.stareCheie, as on the TV: "Key set for another server (host): not starting..." when the key
# is linked to an address other than the current one (cheie_oprita), with a warning class. The "must be reset" note
# is red only for services requiring a key; for others, a gentle yellow note.
#
# CHANNELS WITHOUT TRANSLATION (like the TV row): status has channels = T.stareCanale() ({"now": key, name and off, or
# None; "off": list}). The "Translation on current channel (Yes/No)" row and "Remove from list" enter unsaved
# changes, like the rest of the page; on Save: canal_acum=0|1 (the channel currently running) and scoate_canal=
# keys separated by a new line, placed with T.puneOpritPeCanal after other settings.
#
# THREAD: render_GET / render_POST runs on the enigma2 thread (the reactor is the enigma2 loop); calls are short, the probe
# runs on its own thread (in the module). The file imports nothing on load: PC probes provide their own module (T).

MAX_ADRESA_PROPRIE = 500  # template address of the own address
CONTOR_WEB_S = 5
PROBA_WEB_S = 15          # how long the page tracks a test
PROBA_GARDA_S = 20        # an "in progress" test older than this no longer stops a new one

ALEGERI = ("serviciu", "limba", "afisare", "sincron", "ritm", "tarziu", "citire", "propriu_metoda", "propriu_tip_corp", "propriu_raspuns",
	"teletext_mod")
# hds_fara_cheie: the row on the page has "hidden" class (reserve server is off, see
# Components/HdsTraducereSubtitrari.SERVER_FARA_CHEIE); the user's value is read and sent unchanged.
DA_NU = ("pornit", "dvb", "bara", "epg", "epg_lista", "citire_nvidia", "teletext", "hbbtv", "hds_fara_cheie")
TEXTE = ("regiune", "adresa_libre", "adresa_openai", "model_gemini", "model_openai", "model_groq", "model_nvidia",
	"model_cloudflare", "cont_cloudflare")
ADRESE = ("adresa_libre", "adresa_openai")
TEXTE_PROPRIU = ("propriu_adresa", "propriu_corp", "propriu_antet", "propriu_cale")
CHEI_VALORI = ("pornit", "serviciu", "limba", "afisare", "sincron", "ritm", "tarziu", "citire", "dvb", "bara", "epg", "epg_lista",
	"citire_nvidia") + TEXTE + \
	("propriu_metoda", "propriu_tip_corp", "propriu_raspuns") + TEXTE_PROPRIU + \
	("teletext", "teletext_mod", "hbbtv", "hds_fara_cheie")

def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use with _t."""
	return text


NUME_CAMP = {
	"pornit": N_("Traducerea automată"), "serviciu": N_("Serviciul"), "limba": N_("Limba traducerii"),
		"afisare": N_("Afișarea"), "sincron": N_("Imaginea și traducerea"),
		"ritm": N_("Subtitrările live și din vorbire"),
	"tarziu": N_("Traducerea care întârzie"), "citire": N_("Timpul de citire"), "dvb": N_("Și subtitrările DVB"),
	"regiune": N_("Regiunea"),
	"adresa_libre": N_("Adresa serverului LibreTranslate"), "adresa_openai": N_("Adresa serverului compatibil OpenAI"),
	"model_gemini": N_("Modelul Gemini"), "model_openai": N_("Modelul serverului compatibil OpenAI"),
	"model_nvidia": N_("Modelul NVIDIA"), "model_groq": N_("Modelul Groq"),
	"model_cloudflare": N_("Modelul Cloudflare Workers"),
	"cont_cloudflare": N_("ID-ul contului Cloudflare"),
	"propriu_adresa": N_("Adresa-șablon"), "propriu_metoda": N_("Metoda"), "propriu_corp": N_("Corpul cererii"),
	"propriu_tip_corp": N_("Felul corpului"), "propriu_antet": N_("Numele antetului"), "propriu_raspuns": N_("Felul "
		"răspunsului"),
	"propriu_cale": N_("Calea traducerii"), "rezerve": N_("Serviciile de rezervă"), "bara": N_("Tradu bara de jos"),
	"citire_nvidia": N_("Citește subtitrările traduse cu NVIDIA"), "epg": N_("Tradu EPG"),
	"epg_lista": N_("Tradu titlurile din lista de canale"),
	"principal": N_("Serviciul principal"), "teletext": N_("Tradu teletextul"),
	"teletext_mod": N_("Teletextul tradus"), "hbbtv": N_("Tradu HbbTV"),
	"canal_acum": N_("Traducerea pe canalul de acum"), "scoate_canal": N_("Canalele fără traducere"),
}


# why the reserves list is not good (T.rezerveValide)
SFAT_REZERVE = {
	"necunoscut": N_("Lista rezervelor are un serviciu necunoscut."),
	"dublura": N_("Un serviciu apare de două ori în lista rezervelor."),
	"principal": N_("Serviciul ales nu intră și în lista rezervelor."),
}
# status of a service in the chain (T.instance().stareLant)
TEXT_STARE_SERVICIU = {"merge": N_("gata"), "setari": N_("oprit până schimbi setările"), "lipsa": N_("nu se folosește")}
# what is added to the message of a refused own address value
SFAT_PROPRIU = {
	"adresa_gresita": N_("Adresa-șablon începe cu https:// (sau http:// pentru un server din rețeaua de acasă), fără "
		"spații, fără nume și parolă și fără locuri în numele serverului."),
	"propriu_http": N_("O adresă http:// merge numai pentru un server din rețeaua de acasă (de exemplu 192.168.1.50); "
		"pentru un server de pe internet scrie https://."),
	"propriu_antet": N_("Numele antetului are numai litere, cifre și - _ . (de exemplu Authorization); Host, "
		"Content-Type și Content-Length nu se pot alege."),
	"propriu_cale": N_("Calea are chei și numere despărțite prin punct, fără spații (de exemplu "
		"data.translations.0.translatedText)."),
	"propriu_corp": N_("Corpul are cel mult %d de semne, fără caractere de control."),
}

# error types (Components/HdsTraducereSubtitrari.FELURI_EROARE) -> how the page writes them
TEXT_EROARE = {"cheie": N_("cheie refuzată"), "cota": N_("cota terminată"), "retea": N_("fără rețea"),
	"termen": N_("prea lent"), "raspuns": N_("răspuns neașteptat"), "limba": N_("limbă netradusă"),
	"lipsa": N_("lipsă date"), "adresa": N_("adresă refuzată")}
# where a translation from "latest" came from
TEXT_DE_UNDE = {"memorie": N_("memorie"), "serviciu": N_("serviciu"), "rezerva": N_("rezervă"), "sarita": N_("sărită")}

_PROBA_PORNITA = [None]   # time.monotonic() at the last test started from here
# field names in the refusal message: label from the receiver (already translated) and its service
NUME_CAMP_TV = {
	"pornit": N_("Traducerea subtitrărilor"), "dvb": N_("Și subtitrările DVB (imagini)"),
	"regiune": N_("Regiunea (numai dacă resursa nu e Global)"), "propriu_adresa": N_("Adresa (șablon)"),
	"propriu_corp": N_("Corpul cererii (șablon)"), "propriu_antet": N_("Numele antetului (opțional)"),
	"propriu_cale": N_("Calea traducerii în răspuns"),
}
NUME_CAMP_SERVICIU = {
	"adresa_libre": (N_("Adresa serverului"), N_("LibreTranslate")), "adresa_openai": (N_("Adresa serverului"),
		N_("OpenAI")),
	"model_gemini": (N_("Modelul"), N_("Gemini")), "model_openai": (N_("Modelul"), N_("OpenAI")),
}


def _t(text):
	"""Translation enigma2 (the _ function from builtins, searched at each call), or the text itself without it (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def numeCamp(camp):
	"""field name in the refusal message, translated (label from the receiver)"""
	if camp in NUME_CAMP_SERVICIU:
		eticheta, serviciu = NUME_CAMP_SERVICIU[camp]
		return "%s (%s)" % (_t(eticheta), serviciu)
	return _t(NUME_CAMP_TV.get(camp) or NUME_CAMP[camp])


def textEroare(fel, necunoscut=None):
	"""name of an error type, translated; an unknown type gives `necunoscut` (implicitly the type itself)"""
	return _t(TEXT_EROARE.get(fel, (fel or "") if necunoscut is None else necunoscut))


def texte_pagina():
	"""page texts that change according to the receiver's language; the script overlays them on the Romanian ones in HTML"""
	return {
		"citire_nvidia": _t("Citește subtitrările traduse cu NVIDIA"),
		"citire_nvidia_nota": _tr().notaCitireNvidia(),
		"bara": _t("Tradu bara de jos"),
		"bara_nota": _t("Traduce titlurile emisiunii de acum și ale celei următoare de pe bara de jos, cu aceleași "
			"servicii și chei. Merge când traducerea subtitrărilor e pornită și folosește foarte puțin din cotă: "
			"fiecare titlu se cere o singură dată. INFO de pe bară arată textul original. Cu „Tradu EPG” pornită, bara "
			"se traduce oricum."),
		"bara_prin_epg": _t("se traduce prin „Tradu EPG”"),
		"bara_oprita": _t("oprită"),
		"bara_fara_traducere": _t("pornită, dar traducerea automată e oprită"),
		"bara_pornita": _t("pornită"),
		"bara_necompletat": _t("pornită, dar serviciul nu e completat"),
		"principal": _t("Serviciul principal"),
		"fa_principal": _t("Fă-l principal"),
		"alte_gata": _t("Alte servicii gata de folosit, care nu sunt în lista rezervelor:"),
		"teletext": _t("Tradu teletextul"),
		"teletext_nota": _t(
			"Traduce paginile de teletext pe care le deschizi (tasta TEXT) în limba traducerii, cu aceleași "
			"servicii și chei. Pagina apare întâi în original, apoi tradusă. În teletext, AUDIO arată originalul "
			"paginii, iar MENU are aceleași alegeri. Consumă din cota serviciului, de aceea din fabrică e oprită; "
			"un text tradus o dată nu se mai cere."),
		"teletext_mod": _t("Teletextul tradus"),
		"teletext_mod_nota": _t(
			"În pagină: rândurile traduse iau locul celor originale, în cele 40 de coloane ale paginii, cu "
			"aceleași culori; ce nu încape se taie cu „…”. Într-un panou: pagina originală, mai mică, în stânga, "
			"și traducerea întreagă în dreapta."),
		"hbbtv": _t("Tradu HbbTV"),
		"hbbtv_nota": _t(
			"Traduce textele văzute din aplicațiile HbbTV (tasta ROȘIE), ca „Traduce pagina” din browsere: numai "
			"textele de pe ecran, nu adresele, codul sau câmpurile de scris. Pagina apare întâi în original. "
			"Consumă din cota serviciului, de aceea din fabrică e oprită. Aplicațiile deschise pe https rămân "
			"deocamdată în original."),
		"texte_titlu": _t("Ce s-a tradus din teletext și HbbTV"),
	}


def _epg(E=None):
	"""Components.HdsTraducereEpg (guide translation), module provided by tests, or None"""
	if E is not None:
		return E
	try:
		from Components import HdsTraducereEpg
		return HdsTraducereEpg
	except Exception:
		return None


def _stareEpg(E=None):
	"""guide translation status for the page (separate counter), or None"""
	E = _epg(E)
	if E is None:
		return None
	st = dict(E.instanta().stare())
	c = dict(st.get("contor") or {})
	erori = c.get("erori") or {}
	c["erori_lista"] = [[f, textEroare(f), n] for f, n in sorted(erori.items()) if n]
	c["timp_mediu"] = _secunde(c.get("ms_mediu"))
	c["de_la_ora"] = _oraDin(c.get("de_la"))
	c["ultimele"] = [dict(p, timp=_secunde(p.get("ms"))) for p in c.get("ultimele") or []]
	if c.get("ultima_eroare"):
		c["ultima_eroare"] = dict(c["ultima_eroare"])
		c["ultima_eroare"]["fel_text"] = textEroare(c["ultima_eroare"].get("fel"), "")
	st["contor"] = c
	return st


def _texte(X=None):
	"""Components.HdsTraducereTexte (teletext and HbbTV), module provided by tests, or None"""
	if X is not None:
		return X
	try:
		from Components import HdsTraducereTexte
		return HdsTraducereTexte
	except Exception:
		return None


def _stareTexte(X=None):
	"""teletext and HbbTV translation status for the page: {type: {on, active, memory, pe_disc, counter}}"""
	X = _texte(X)
	if X is None:
		return None
	rez = {}
	for fel in X.FELURI:
		st = dict(X.stare(fel))
		c = dict(st.get("contor") or {})
		c.pop("ultimele", None)
		c["timp_mediu"] = _secunde(c.get("ms_mediu"))
		c["de_la_ora"] = _oraDin(c.get("de_la"))
		if c.get("ultima_eroare"):
			c["ultima_eroare"] = dict(c["ultima_eroare"])
			c["ultima_eroare"]["fel_text"] = textEroare(c["ultima_eroare"].get("fel"), "")
		rez[fel] = {"pornit": st.get("pornit"), "activ": st.get("activ"), "memorie": st.get("memorie"),
			"pe_disc": st.get("pe_disc"), "contor": c}
	return rez


def _tr(T=None):
	"""Components.HdsTraducereSubtitrari (or module provided by tests)"""
	if T is not None:
		return T
	from Components import HdsTraducereSubtitrari
	return HdsTraducereSubtitrari


def _secunde(ms):
	return None if ms is None else ("%.2f s" % (ms / 1000.0)).replace(".", ",")


def _durata(secunde):
	secunde = int(secunde or 0)
	if secunde >= 60:
		return "%d min %d s" % (secunde // 60, secunde % 60) if secunde % 60 else "%d min" % (secunde // 60)
	return "%d s" % secunde


def _oraDin(de_la):
	if not de_la:
		return None
	import time
	try:
		return time.strftime("%H:%M", time.localtime(de_la))
	except (TypeError, ValueError, OverflowError, OSError):
		return None


def _optiuni(element):
	"""[[code, text]] from a ConfigSelection, in its order"""
	return [[c, element.description[c]] for c in element.choices]


def valori(s, T=None):
	T = _tr(T)
	return {
		"pornit": bool(s.pornit.value), "serviciu": s.serviciu.value, "limba": s.limba.value,
		"hds_fara_cheie": bool(_valoare(s, "hds_fara_cheie", False)),
		"afisare": s.afisare.value, "tarziu": s.tarziu.value, "dvb": bool(s.dvb.value),
		"regiune": s.regiune.value or "", "adresa_libre": s.adresa_libre.value or "",
		"adresa_openai": s.adresa_openai.value or "", "model_gemini": s.model_gemini.value or "",
		"model_openai": s.model_openai.value or "",
		"model_nvidia": _valoare(s, "model_nvidia", "") or "",
		"model_groq": _valoare(s, "model_groq", "") or "",
		"model_cloudflare": _valoare(s, "model_cloudflare", "") or "",
		"cont_cloudflare": _valoare(s, "cont_cloudflare", "") or "",
		"propriu_adresa": s.propriu_adresa.value or "", "propriu_metoda": s.propriu_metoda.value,
		"propriu_corp": s.propriu_corp.value or "", "propriu_tip_corp": s.propriu_tip_corp.value,
		"propriu_antet": s.propriu_antet.value or "", "propriu_raspuns": s.propriu_raspuns.value,
		"propriu_cale": s.propriu_cale.value or "",
		"rezerve": list(T.rezerve(s)),
		"bara": bool(_valoare(s, "bara", True)),
		"citire_nvidia": bool(_valoare(s, "citire_nvidia", False)),
		"epg": bool(_valoare(s, "epg", False)),
		"epg_lista": bool(_valoare(s, "epg_lista", False)),
		"citire": _valoare(s, "citire", "normal"),
		"sincron": _valoare(s, "sincron", "da"),
		"ritm": _valoare(s, "ritm", "propozitii"),
		"teletext": bool(_valoare(s, "teletext", False)),
		"teletext_mod": _valoare(s, "teletext_mod", "pagina"),
		"hbbtv": bool(_valoare(s, "hbbtv", False)),
	}


def fabricatie(s):
	"""Factory values, for the hidden settings sign; does not change configuration."""
	rez = dict((camp, getattr(s, camp).default) for camp in CHEI_VALORI)
	rez["rezerve"] = [c for c in s.rezerve.default.split(",") if c]
	return rez


def _valoare(s, camp, implicit):
	"""value of a setting that may be missing (ConfigSubsection raises KeyError, not AttributeError)"""
	try:
		return getattr(s, camp).value
	except (KeyError, AttributeError):
		return implicit


def alegeri(T, s):
	"""Choices, like on the receiver; "Menu language" also states the current menu language."""
	try:
		meniu = "%s (%s)" % (s.limba.description["meniu"], T.numeLimba(T.limbaMeniului()))
	except Exception:
		meniu = s.limba.description["meniu"]
	return {
		# with what each works: (on internet) or (local), according to the set address (T.numeCuLoc); from them
		# and the reserves list, Add a service and the main service row on the page
		"serviciu": [[c, T.numeCuLoc(c, s) if hasattr(T, "numeCuLoc") else T.numeServiciu(c)] for c in T.SERVICII],
		"limba": [["meniu", meniu]] + [[c, T.numeLimba(c)] for c, n in T.LIMBI_TINTA],
		"afisare": _optiuni(s.afisare),
		"tarziu": _optiuni(s.tarziu),
		"citire": _optiuni(s.citire),
		"sincron": _optiuni(s.sincron),
		"ritm": _optiuni(s.ritm),
		"propriu_metoda": _optiuni(s.propriu_metoda),
		"propriu_tip_corp": _optiuni(s.propriu_tip_corp),
		"propriu_raspuns": _optiuni(s.propriu_raspuns),
		"teletext_mod": _optiuni(s.teletext_mod) if _valoare(s, "teletext_mod", None) is not None else [],
	}


def _stareTraducator(T):
	"""instance().status() with texts ready-made for the page (times in seconds with comma, error names);
	module dictionaries do not change"""
	st = dict(T.instanta().stare())
	c = dict(st.get("contor") or {})
	erori = c.get("erori") or {}
	c["erori_lista"] = [[f, textEroare(f), erori[f]] for f in T.FELURI_EROARE if erori.get(f)]
	c["timp_mediu"] = _secunde(c.get("ms_mediu"))
	c["timp_max"] = _secunde(c.get("ms_max"))
	c["de_la_ora"] = _oraDin(c.get("de_la"))
	ultimele = []
	for p in c.get("ultimele") or []:
		q = dict(p)
		q["timp"] = _secunde(p.get("ms"))
		q["de_unde_text"] = (_t(TEXT_DE_UNDE[p.get("de_unde")]) if p.get("de_unde") in TEXT_DE_UNDE else
			(p.get("de_unde") or ""))
		ultimele.append(q)
	c["ultimele"] = ultimele
	if c.get("ultima_eroare"):
		c["ultima_eroare"] = dict(c["ultima_eroare"])
		c["ultima_eroare"]["fel_text"] = textEroare(c["ultima_eroare"].get("fel"), "")
	nume = dict((cod, T.numeServiciu(cod)) for cod in T.SERVICII)
	c["pe_servicii_lista"] = [[cod, nume[cod], (c.get("pe_servicii") or {})[cod]] for cod in T.SERVICII
		if (c.get("pe_servicii") or {}).get(cod)]
	treceri = []
	for t in c.get("treceri") or []:
		q = dict(t)
		q["text"] = _t("%s: de la %s la %s (%s%s)") % (t.get("ora", ""), nume.get(t.get("de_la"), t.get("de_la")),
			nume.get(t.get("la"), t.get("la")), textEroare(t.get("motiv"), t.get("motiv") or ""),
			_t(", limita pe zi") if t.get("pe_zi") else "")
		treceri.append(q)
	c["treceri"] = treceri
	lant = []
	for x in st.get("lant") or []:
		q = dict(x)
		if x.get("serviciu") == "groq" and x.get("pe_zi") and x.get("motiv") == "cota":
			q["stare_text"] = _t("limita zilnică atinsă, reîncerc peste %s") % _durata(x.get("asteapta_s"))
			if st.get("pauza_s"):
				st["cota_groq"] = u" ".join((T.textCotaGroq(None), _t("Reîncerc peste %s.") %
					_durata(x.get("asteapta_s")), _t("Vrei să alegi alt serviciu de traducere?")))
		elif x.get("stare") == "asteapta":
			q["stare_text"] = _t("așteaptă încă %s (%s)") % (_durata(x.get("asteapta_s")),
				textEroare(x.get("motiv"), ""))
		elif x.get("stare") == "lipsa":
			q["stare_text"] = _t("nu se folosește: %s") % (x.get("lipsa_text") or _t("lipsesc câmpuri"))
		elif x.get("stare") == "setari":
			q["stare_text"] = "%s (%s)" % (_t(TEXT_STARE_SERVICIU["setari"]), textEroare(x.get("motiv"), ""))
		elif x.get("stare") == "refuzat":
			q["stare_text"] = _t("oprit: cheia refuzată de %d ori la rând") % (x.get("refuzuri_oprire") or
				x.get("refuzuri") or 0)
		else:
			q["stare_text"] = _t(TEXT_STARE_SERVICIU.get(x.get("stare"), ""))
		lant.append(q)
	st["lant"] = lant
	st["contor"] = c
	if st.get("proba"):
		p = dict(st["proba"])
		p.pop("laRezultat", None)
		p["timp"] = _secunde(p.get("ms"))
		st["proba"] = p
	st["pauza_text"] = _durata(st.get("pauza_s")) if st.get("pauza_s") else ""
	# services turned off after key refusals: full text (what happened, what to do), like on the receiver
	st["oprite_text"] = u" ".join(u"%s %s" % (o.get("text") or u"", o.get("ce_faci") or u"")
		for o in st.get("oprite") or [])
	return st


def _valoriChei(T):
	if hasattr(T.chei(), "citeste_toate"):
		return T.chei().citeste_toate()
	return {k: [v] for k, v in T.chei().citeste().items()}


def stare(T=None):
	"""For GET /api/translation-subtitles (and response of other routes, with "message"). Without any key: from
	configuration (which has the key) only the text of missing items and privacy leaves."""
	T = _tr(T)
	s = T.initConfig()
	cfg = T.configuratia(s)
	fel_cheie, text_cheie = T.stareCheie(cfg) if hasattr(T, "stareCheie") else ("", "")
	din_nou = T.textCheiDinNou() if hasattr(T, "textCheiDinNou") else ""
	cere_cheie = "cheie" in T.CERE.get(cfg["serviciu"], ())
	rez = {
		"result": True,
		"valori": valori(s, T),
		"fabricatie": fabricatie(s),
		"regiuni": [[c, _t("Global") if not c else "%s (%s)" % (n, c)] for c, n in getattr(T, "REGIUNI_AZURE", ())],
		"alegeri": alegeri(T, s),
		"cere": dict((c, list(T.CERE.get(c, ()))) for c in T.SERVICII),
		"chei": T.chei().stare(),
		"chei_valori": _valoriChei(T),
		"chei_din_nou": din_nou,
		"chei_din_nou_bland": (T.textCheiDinNouBland() if hasattr(T, "textCheiDinNouBland") else "") if din_nou and
			not cere_cheie else "",
		"cheie_oprita": cfg.get("cheie_oprita") or "",
		"cheie_fel": fel_cheie,
		"cheie_text": text_cheie,
		"texte": texte_pagina(),
		# SBR: with subtitle advice ready-made from the internet when nothing in the chain works (like on the receiver)
		"lipsa_text": T.textCeLipsesteCuSfat(cfg, s) if hasattr(T, "textCeLipsesteCuSfat") else T.textCeLipseste(cfg),
		"confidentialitate": T.textConfidentialitate(cfg),
		"instructiuni": dict((c, T.instructiuni(c)) for c in T.SERVICII),
		"feluri_eroare": [[f, textEroare(f)] for f in T.FELURI_EROARE],
		"implicite": {"model_gemini": getattr(T, "MODEL_GEMINI_IMPLICIT", ""),
			"model_nvidia": getattr(T, "MODEL_NVIDIA_IMPLICIT", ""),
			"model_groq": getattr(T, "MODEL_GROQ_IMPLICIT", ""),
			"model_cloudflare": getattr(T, "MODEL_CLOUDFLARE_IMPLICIT", "")},
		# models proposed for Groq and Cloudflare Workers (list under the field, on the page)
		"modele_propuse": {"nvidia": list(getattr(T, "MODELE_NVIDIA", ())), "groq": list(getattr(T, "MODELE_GROQ", ())),
			"cloudflare": list(getattr(T, "MODELE_CLOUDFLARE", ()))},
		"stare": _stareTraducator(T),
		"epg": _stareEpg(),
		"texte_tradus": _stareTexte(),
		"gata": list(T.serviciiGata(s)) if hasattr(T, "serviciiGata") else [],
		"stari_chei": T.chei().stare_chei() if hasattr(T.chei(), "stare_chei") else {},
		"canale": T.stareCanale() if hasattr(T, "stareCanale") else {"acum": None, "oprite": []},
		"fara_cheie": list(T.textFaraCheie(s)) if T.poateFaraCheie(s) else [],
	}
	return T.faraSecrete(rez) if hasattr(T, "faraSecrete") else rez


def _cuMesaj(T, rezultat, mesaj):
	d = stare(T)
	d["result"] = rezultat
	d["message"] = mesaj
	return d


def textBun(v):
	"""RULE 0, WEB8: any length and any character, except NULL and line endings
	(CR, LF), which would break the line in the settings file."""
	return not any(c in "\x00\r\n" for c in v)


def regiuneBuna(v):
	"""Azure resource region: letters, numbers, hyphens (e.g., westeurope)"""
	return all((c.isalnum() and ord(c) < 128) or c in "-_" for c in v)


def corpBun(v):
	"""template body received from the page: new lines and tabs allowed (converted to spaces), other control characters not"""
	return not any((ord(c) < 32 and c not in u"\r\n\t") or 127 <= ord(c) < 160 for c in v)


def motivPropriu(T, camp, v):
	"""an own address value (already without trailing spaces): "" if good, otherwise the key from SFAT_PROPRIU"""
	if not v:
		return ""
	if camp == "propriu_adresa":
		if len(v) > MAX_ADRESA_PROPRIE:
			return "adresa_gresita"
		return T.motivAdresaPropriu(v)
	if camp == "propriu_antet":
		return "" if T.numeAntetBun(v) else "propriu_antet"
	if camp == "propriu_cale":
		return "" if textBun(v) and T.caleBuna(v) else "propriu_cale"
	if camp == "propriu_corp":
		return "" if corpBun(v) and len(T.curataCorp(v)) <= T.MAX_CORP_PROPRIU else "propriu_corp"
	return ""


def _sfat(T, motiv, valoare=""):
	"""what is added to the message of a refused value: translated SFAT_PROPRIU; address of the receiver itself with the translated text
	from the module (same as on the receiver)"""
	if motiv == "adresa_receptor":
		return T.textMotivAdresa(motiv, valoare)
	return _t(SFAT_PROPRIU[motiv]) % T.MAX_CORP_PROPRIU if motiv == "propriu_corp" else _t(SFAT_PROPRIU[motiv])


def _principal(argumente, T, s, configfile=None):
	""""Make main" (main=<code_>, alone in request): T.punePrincipal, then service and reserves saved"""
	if any(camp in argumente for camp in CHEI_VALORI + ("rezerve",)):
		return _cuMesaj(T, False, _t("Valoare greșită pentru: %s.") % numeCamp("principal") + " " +
			_t("Nu s-a schimbat nimic."))
	inainte = (s.serviciu.value, s.rezerve.value)
	reusit, mesaj = T.punePrincipal(argumente["principal"], s)
	if not reusit:
		return _cuMesaj(T, False, mesaj)
	if (s.serviciu.value, s.rezerve.value) != inainte:
		s.serviciu.save()
		s.rezerve.save()
	if configfile is None:
		from Components.config import configfile
	if not _salveazaSetariConfirmat(configfile, ("serviciu", "rezerve")):
		return _cuMesaj(T, False, _t("Setările nu s-au putut salva. Încearcă din nou."))
	return _cuMesaj(T, True, mesaj)


def _faraCheie(T, s, configfile=None):
	"""fara_cheie=1, alone in the request: translation on with Google without a key (T.pornesteFaraCheie), then saved"""
	T.pornesteFaraCheie(s)
	campuri = ("pornit", "serviciu", "rezerve")
	for camp in campuri:
		getattr(s, camp).save()
	if configfile is None:
		from Components.config import configfile
	if not _salveazaSetariConfirmat(configfile, campuri):
		return _cuMesaj(T, False, _t("Setările nu s-au putut salva. Încearcă din nou."))
	return _cuMesaj(T, True, _t("Salvat fără probă: traducerea subtitrărilor e pornită, cu %s.") % T.numeServiciu(s.serviciu.value))


def _salveazaSetariConfirmat(configfile, campuri):
	"""save() does not return a result. Rereading only verifies request fields, including reverting to default."""
	from Components.config import config
	text = dict(rand.split("=", 1) for rand in config.pickle().splitlines() if "=" in rand)
	chei = ["config.hds_traducere." + n for n in campuri]
	try:
		configfile.save()
		with open(configfile.CONFIG_FILE, encoding="utf-8", errors="surrogateescape") as f:
			citite = dict(rand.rstrip("\n").split("=", 1) for rand in f if "=" in rand)
		return all(citite.get(n) == text.get(n) for n in chei)
	except Exception:
		return False


def seteaza(argumente, T=None, configfile=None, din_adresa=(), doar_proba=False, laGata=None, verificata=None):
	"""POST /api/translation-subtitles-set: only given keys; all are verified BEFORE any change (a ConfigSelection
	received with an unknown value would silently set the default value); a bad value refuses everything.
	main=<code_> is a separate request ("Make main", _principal), and so is fara_cheie=1 (_faraCheie)."""
	T = _tr(T)
	s = T.initConfig()
	modificari = []
	if "chei_noi" in argumente:
		import json
		try:
			brut = argumente["chei_noi"]
			modificari = json.loads(brut)
			if not isinstance(modificari, list):
				raise ValueError()
			for m in modificari:
				if not isinstance(m, dict) or set(m) - set(("serviciu", "valoare", "indice")) or \
						not isinstance(m.get("valoare"), str):
					raise ValueError()
		except (ValueError, TypeError):
			return _cuMesaj(T, False, _t("Cheile trimise nu sunt valide. Nu s-a schimbat nimic."))
	if "principal" in argumente:
		if modificari or doar_proba:
			return _cuMesaj(T, False, _t("Nu s-a schimbat nimic."))
		return _principal(argumente, T, s, configfile)
	if "fara_cheie" in argumente:
		if argumente["fara_cheie"] != "1" or modificari or doar_proba or any(c in argumente for c in CHEI_VALORI + ("rezerve",)):
			return _cuMesaj(T, False, _t("Nu s-a schimbat nimic."))
		return _faraCheie(T, s, configfile)
	noi = {}
	rele = []
	sfaturi = []
	adresa_rea = False		# a LibreTranslate address / OpenAI compatible with bad format (not of the receiver itself)
	for camp in CHEI_VALORI:
		if camp not in argumente:
			continue
		v = argumente[camp]
		if camp in TEXTE_PROPRIU:
			v = v.strip()
			motiv = motivPropriu(T, camp, v)
			if motiv:
				rele.append(camp)
				sfat = _sfat(T, motiv, v)
				if sfat not in sfaturi:
					sfaturi.append(sfat)
			else:
				noi[camp] = T.curataCorp(v) if camp == "propriu_corp" else v
		elif camp in ALEGERI:
			if v in list(getattr(s, camp).choices):
				noi[camp] = v
			else:
				rele.append(camp)
		elif camp in DA_NU:
			if v in ("0", "1"):
				noi[camp] = v == "1"
			else:
				rele.append(camp)
		else:
			v = v.strip()
			if camp == "cont_cloudflare":
				v = v.lower()
			if not textBun(v) or (camp in ADRESE and v and not T.adresaBuna(v)) or \
					(camp == "regiune" and not regiuneBuna(v)):
				rele.append(camp)
				adresa_rea = adresa_rea or camp in ADRESE
			elif camp == "cont_cloudflare" and v and not T.contCloudflareBun(v):
				# Cloudflare account ID: 32 hex characters (field text, like on the receiver)
				rele.append(camp)
				sfat = _t("Pentru %s lipsește: %s.") % (T.numeServiciu("cloudflare"), _t(T._TEXT_CAMP["cont_gresit"]))
				if sfat not in sfaturi:
					sfaturi.append(sfat)
			elif camp in ADRESE and v and T.clasaAdresa(v) == T.RECEPTOR:
				rele.append(camp)
				sfat = _sfat(T, "adresa_receptor", v)
				if sfat not in sfaturi:
					sfaturi.append(sfat)
			else:
				noi[camp] = v
	if "rezerve" in argumente:
		lista, eroare, rau = T.rezerveValide(argumente["rezerve"], noi.get("serviciu", s.serviciu.value))
		if eroare:
			rele.append("rezerve")
			sfaturi.append(_t(SFAT_REZERVE[eroare]))
		else:
			noi["rezerve"] = ",".join(lista)
	elif "serviciu" in noi:
		lista = T.faraPrincipal(s.rezerve.value, noi["serviciu"])
		if lista != s.rezerve.value:
			noi["rezerve"] = lista
	# channels without translation: placed after other settings (_putChannels)
	canal, scoase = None, []
	if "canal_acum" in argumente and not doar_proba:
		cheie_canal, nume_canal = T.canalDeAcum() if hasattr(T, "canalDeAcum") else (None, u"")
		if argumente["canal_acum"] not in ("0", "1") or not cheie_canal:
			rele.append("canal_acum")
		else:
			canal = (cheie_canal, argumente["canal_acum"] == "0", nume_canal)
	if "scoate_canal" in argumente and not doar_proba:
		scoase = [c.strip() for c in argumente["scoate_canal"].split("\n") if c.strip()]
		if not scoase or not hasattr(T, "puneOpritPeCanal") or len(scoase) > getattr(T, "MAX_CANALE_OPRITE", 2000):
			rele.append("scoate_canal")
	if rele:
		mesaj = _t("Valoare greșită pentru: %s.") % ", ".join(numeCamp(c) for c in rele)
		if adresa_rea:
			mesaj += " " + _t("Adresa începe cu http:// sau https://, fără nume și parolă în ea.")
		for sfat in sfaturi:
			mesaj += " " + sfat
		return _cuMesaj(T, False, mesaj + " " + _t("Nu s-a schimbat nimic."))
	if not noi and not modificari and not doar_proba and canal is None and not scoase:
		return _cuMesaj(T, False, _t("Nu s-a trimis nicio alegere."))
	if modificari or doar_proba or hasattr(T, "cereProbaSalvare"):
		from types import SimpleNamespace
		local = SimpleNamespace(**dict((camp, SimpleNamespace(value=noi.get(camp, getattr(s, camp).value)))
			for camp in CHEI_VALORI + ("rezerve",)))
		if doar_proba or hasattr(T, "cereProbaSalvare"):
			reusit, mesaj, date, legaturi = T.chei().pregatesteMaiMulte(modificari, s=local)
			if not reusit:
				return _cuMesaj(T, False, mesaj)
			cfg = T.configuratia(local, cheile=dict((c, l[0]) for c, l in date.items() if l), legaturi=legaturi)
			cfg["_temporara"] = True
			if doar_proba:
				return proba(T, cfg=cfg)
			if T.cereProbaSalvare(T.configuratia(s, serviciu=cfg["serviciu"]), cfg):
				if verificata is not None and cfg != verificata:
					return _cuMesaj(T, False, _t("Translation settings changed during the test. "
						"Save again to check the new values."))
				if verificata is None:
					if laGata is None:
						return _cuMesaj(T, False, _t("Check the model and server before saving."))
					prima = (valori(s, T), s.rezerve.value, T.chei().citeste(), T.chei().legaturi())
					def gata(rez):
						if prima != (valori(s, T), s.rezerve.value, T.chei().citeste(), T.chei().legaturi()):
							laGata(_cuMesaj(T, False, _t("Translation settings changed during the test. "
								"Save again to check the new values.")))
						elif rez.get("stare") != "ok":
							laGata(_cuMesaj(T, False, _t("Settings were not saved: %s") % rez.get("traducere", "")))
						else:
							try:
								rezultat = seteaza(argumente, T, configfile, din_adresa, verificata=cfg)
							except Exception as eroare:
								rezultat = _cuMesaj(T, False, _t("Eroare pe receptor (%s).") %
									eroare.__class__.__name__)
							laGata(rezultat)
					T.instanta().proba(gata, cfg)
					return None
		if modificari:
			reusit, mesaj, asteptate_chei, legaturi = T.chei().pregatesteMaiMulte(modificari, s=local)
			if not reusit:
				return _cuMesaj(T, False, mesaj)
			reusit, mesaj = T.chei().schimbaMaiMulte(modificari, s=local)
			if not reusit:
				return _cuMesaj(T, False, mesaj)
			try:
				magazin = T.chei()
				citite = T.Chei(magazin.cale, identitate=magazin.identitate()).citeste_toate()
				if any(citite.get(m["serviciu"], []) != asteptate_chei.get(m["serviciu"], []) for m in modificari):
					raise OSError("Cheile nu se confirma")
			except Exception:
				return _cuMesaj(T, False, _t("Cheia nu s-a putut salva pe receptor."))
	for camp in CHEI_VALORI + ("rezerve",):
		if camp in noi:
			element = s.rezerve if camp == "rezerve" else getattr(s, camp)
			if element.value != noi[camp]:
				element.value = noi[camp]
	for camp in noi:
		(s.rezerve if camp == "rezerve" else getattr(s, camp)).save()
	if configfile is None:
		from Components.config import configfile
	if not _salveazaSetariConfirmat(configfile, noi) or not _puneCanalele(T, canal, scoase):
		rez = _cuMesaj(T, False, _t("Setările nu s-au putut salva. Încearcă din nou."))
		# Keys have their own writing. Form retry does not repeat deletions already made.
		rez["chei_salvate"] = bool(modificari)
		return rez
	rez = _cuMesaj(T, True, _t("Cheia și setările sunt salvate pe receptor.") if modificari else _t("Salvat."))
	if s.pornit.value and hasattr(T, "diagnosticPornire"):
		diagnostic = T.diagnosticPornire(s=s)
		if not diagnostic.get("poate_traduce"):
			rez["diagnostic_pornire"] = diagnostic
	return rez


def _puneCanalele(T, canal, scoase):
	"""Channels without translation, after other settings: removed from list, then current channel (key, off, name).
	-> False if file could not be written"""
	bine = True
	for cheie in scoase:
		bine = T.puneOpritPeCanal(cheie, False) and bine
	if canal is not None:
		bine = T.puneOpritPeCanal(canal[0], canal[1], canal[2]) and bine
	return bine


def _raspunsCheie(T, rezultat, mesaj):
	"""Key route reply: which service has a key and the saved values (Rule 0: the local web shows keys in clear;
	the support channel hides them in HdsAsistentaControl)."""
	return {"result": rezultat, "message": mesaj, "chei": T.chei().stare(),
		"chei_valori": _valoriChei(T)}


def cheie(argumente, din_adresa, T=None):
	"""POST /api/translation-subtitles-key. `din_adresa` = names of arguments written in the address."""
	T = _tr(T)
	if "cheie" in din_adresa:
		return _raspunsCheie(T, False, _t("Cheia nu se trimite în adresă: adresa rămâne în istoricul browserului și în "
			"jurnale. Trimite-o în corpul cererii POST. Nu s-a salvat nimic."))
	serviciu = argumente.get("serviciu", "")
	if serviciu not in T.SERVICII:
		return _raspunsCheie(T, False, _t("Serviciu necunoscut. Nu s-a schimbat nimic."))
	if "cheie" not in argumente:
		return _raspunsCheie(T, False, _t("Lipsește câmpul „cheie” (gol înseamnă ștergerea cheii). Nu s-a schimbat "
			"nimic."))
	valoare = argumente["cheie"]
	indice = argumente.get("indice", None)
	if indice is not None and indice != "":
		try:
			indice = int(indice)
		except (ValueError, TypeError):
			indice = None
	else:
		indice = None
	if indice is not None:
		reusit, mesaj = T.chei().schimba(serviciu, valoare, indice=indice)
	else:
		reusit, mesaj = T.chei().schimba(serviciu, valoare)
	return _raspunsCheie(T, bool(reusit), mesaj)


def proba(T=None, cfg=None):
	"""POST /api/translation-subtitles-test: starts test and responds on the spot; page tracks status from GET."""
	import time
	T = _tr(T)
	t = T.instanta()
	p = t.ultima_proba or {}
	if p.get("stare") == "lucru" and _PROBA_PORNITA[0] is not None and \
			time.monotonic() - _PROBA_PORNITA[0] < PROBA_GARDA_S:
		return _cuMesaj(T, True, _t("Proba merge deja; rezultatul vine în câteva secunde."))
	_PROBA_PORNITA[0] = time.monotonic()
	if (t.proba() if cfg is None else t.proba(cfg=cfg)):
		return _cuMesaj(T, True, "Proba a pornit.")
	return _cuMesaj(T, False, (t.ultima_proba or {}).get("traducere") or _t("Proba nu a putut porni."))


def contorLaZero(T=None, ce="", E=None, X=None):
	"""POST /api/translation-subtitles-zero[?ce=epg|texts]: subtitle counter, guide (ce=epg) or
	teletext and HbbTV (ce=texts)"""
	T = _tr(T)
	if ce == "texte":
		X = _texte(X)
		if X is not None:
			for fel in X.FELURI:
				X.instanta(fel).puneContorulLaZero()
		return _cuMesaj(T, True, _t("Contorul e pus la zero."))
	if ce == "epg":
		E = _epg(E)
		if E is not None:
			E.instanta().puneContorulLaZero()
		return _cuMesaj(T, True, _t("Contorul ghidului e pus la zero."))
	T.instanta().puneContorulLaZero()
	return _cuMesaj(T, True, _t("Contorul e pus la zero."))


def argumente(request):
	"""Request arguments as full text, without token. RULE 0 (until after 1.0): all fields, without truncation and without
	filtering on key names."""
	rez = {}
	for nume, val in (getattr(request, "args", None) or {}).items():
		if isinstance(nume, bytes):
			nume = nume.decode("utf-8", "replace")
		if nume == "token":
			continue
		v = (val or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[nume] = str(v)
	return rez


def cheiDinAdresa(request):
	"""Names of arguments written in the address (request.args mixes them with those from the body)."""
	uri = getattr(request, "uri", b"") or b""
	if isinstance(uri, bytes):
		uri = uri.decode("utf-8", "replace")
	from urllib.parse import urlsplit, parse_qsl
	try:
		return set(k for k, v in parse_qsl(urlsplit(uri).query, keep_blank_values=True))
	except ValueError:
		return set(["cheie"])     # unreadable address: key is not received


def rute(baza, resource, T=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py; T is the module
	provided by tests (default Components.HdsTraducereSubtitrari, loaded at first request)."""

	class StareResource(baza):
		"""GET /api/translation-subtitles: read only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(T))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor (%s).") % eroare.__class__.__name__, 500)

	class _Schimba(baza):
		schimbaCeva = True

		def fa(self, request):
			raise NotImplementedError

		def render_POST(self, request):
			try:
				return self._raspunde(request, self.fa(request))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor (%s).") % eroare.__class__.__name__, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class SeteazaResource(_Schimba):
		def render_POST(self, request):
			rezultate = []
			asteapta = [False]
			def gata(rez):
				if asteapta[0]:
					if not getattr(request, "_disconnected", False):
						request.write(self._raspunde(request, rez))
						request.finish()
				else:
					rezultate.append(rez)
			try:
				rez = seteaza(argumente(request), T, din_adresa=cheiDinAdresa(request), laGata=gata)
				if rez is not None or rezultate:
					return self._raspunde(request, rez if rez is not None else rezultate[0])
				from twisted.web.server import NOT_DONE_YET
				asteapta[0] = True
				return NOT_DONE_YET
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor (%s).") % eroare.__class__.__name__, 500)

		def fa(self, request):
			return seteaza(argumente(request), T, din_adresa=cheiDinAdresa(request))

		def render_GET(self, request):
			return self.render_POST(request)

	class ProbaResource(_Schimba):
		def fa(self, request):
			date = argumente(request)
			return seteaza(date, T, din_adresa=cheiDinAdresa(request), doar_proba=True)

		def render_GET(self, request):
			return self.render_POST(request)

	class ZeroResource(_Schimba):
		def fa(self, request):
			return contorLaZero(T, argumente(request).get("ce", ""))

	class CheieResource(baza):
		"""POST /api/translation-subtitles-key: POST only, key only from body; error does not repeat anything received."""
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, cheie(argumente(request), cheiDinAdresa(request), T))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor (%s).") % eroare.__class__.__name__, 500)

		def render_GET(self, request):
			return self._eroare(request, _t("Cheia se trimite numai cu POST, în corpul cererii. Nu s-a salvat nimic."),
				405)

	class PaginaResource(resource.Resource):
		"""GET /translation-subtitles: "Subtitle translation" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"translation-subtitles": StareResource(),
		b"translation-subtitles-set": SeteazaResource(),
		b"translation-subtitles-key": CheieResource(),
		b"translation-subtitles-test": ProbaResource(),
		b"translation-subtitles-zero": ZeroResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /subtitles: local network, then ?token= or associated browser cookie; an unconnected browser
	receives the association page. The page changes something on the receiver, so with cookie it receives the CSRF token."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	"""Path from TV to screen (meniu_web.drumHtml); module loaded alone, without package (tests from PC),
	has no menu, so it remains "Menu"."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina):
	from html import escape
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("hds_traducere_subtitrari")).replace("__CONTOR_MS__", str(CONTOR_WEB_S * 1000)).replace(
		"__PROBA_MS__", str(PROBA_WEB_S * 1000)).replace("__MAX_CORP__", str(MAX_CORP_WEB)).replace(
		"__MAX_ADRESA__", str(MAX_ADRESA_PROPRIE)).replace("__EXEMPLU_GOOGLE__", escape(_tr().exempluGoogleFaraCheie()))


MAX_CORP_WEB = 1000       # = T.MAX_CORP_PROPRIU (file does not import module on load)


# Everything coming from the receiver (subtitle texts, errors, instructions) is placed only with textContent; instruction
# source address only if it starts with http:// or https://.
PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Traducerea subtitrărilor</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;overflow-wrap:anywhere;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:1rem;margin:0 0 4px;color:var(--text-slab);font-weight:600;}
  h3{font-size:1rem;margin:10px 0 6px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:14px 16px;margin:0 0 12px;}
  .rand{display:grid;grid-template-columns:1fr minmax(150px,330px);gap:8px 10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .rand label{font-size:.98rem;}
  .rand select,.rand input{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;min-width:0;}
  .rand .tot{grid-column:1/-1;}
  .rand textarea{min-height:88px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;min-width:0;resize:vertical;}
  a.configurare{display:inline-flex;align-items:center;min-height:44px;padding:10px 14px;margin:0 0 12px;border-radius:8px;border:1px solid var(--bordura);background:var(--panou);color:var(--text);font-weight:600;text-decoration:none;max-width:100%;}
  .butoane{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0 0;}
  .rand .butoane{margin:0;}
  button{min-height:44px;padding:10px 14px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;cursor:pointer;}
  button:disabled{opacity:.55;cursor:default;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .rand .nota{margin:0;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .avertisment{color:#f0c674;background:rgba(240,198,116,.12);border:1px solid rgba(240,198,116,.45);border-radius:8px;padding:8px 10px;margin:10px 0 0;line-height:1.45;}
  .traducere-sub{color:#fff3b0;}
  .lipsa{color:#ffb4a8;background:rgba(192,57,43,.14);border:1px solid rgba(192,57,43,.45);border-radius:8px;padding:8px 10px;margin:10px 0 0;line-height:1.45;}
  .cheie-pusa{color:#8fd19e;} .cheie-lipsa{color:#f0c674;}
  .ascuns{display:none !important;}
  dl.valori{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:8px 0;font-size:.92rem;}
  dl.valori dt{color:var(--text-slab);} dl.valori dd{margin:0;}
  ol.pasi{margin:6px 0;padding:0 0 0 22px;line-height:1.5;}
  ol.pasi li{margin:0 0 4px;}
  ol.pasi li .butoane{margin:6px 0 4px;}
  ul.alte{margin:6px 0;padding:0 0 0 22px;line-height:1.5;}
  ul.alte li .butoane{margin:6px 0 4px;}
  ul.erori{margin:6px 0;padding:0 0 0 18px;line-height:1.5;font-size:.92rem;}
  a.sursa{display:inline-block;padding:12px 0;}
  .tabel{overflow-x:auto;margin:8px 0 0;}
  .tabel table{border-collapse:collapse;width:100%;font-size:.85rem;}
  .tabel th,.tabel td{text-align:left;padding:5px 6px;border-bottom:1px solid var(--bordura);vertical-align:top;}
  .tabel th{color:var(--text-slab);font-weight:600;}
  .tabel td.text{min-width:9em;}
  .tabel td.fix{white-space:nowrap;}
  @media (max-width:520px){ .rand{grid-template-columns:1fr;gap:6px;}
    dl.valori.lung{grid-template-columns:1fr;gap:0;} dl.valori.lung dd{margin:0 0 6px;}
    .tabel thead{display:none;} .tabel tr{display:block;padding:6px 0;border-bottom:1px solid var(--bordura);}
    .tabel td{display:inline;border:0;padding:0 8px 0 0;} .tabel td.text{display:block;min-width:0;padding:3px 0 0;} }
  .cheie-extra-rand{padding:6px 0;border-top:1px solid var(--bordura);}
  .stare-cheie{font-size:.85rem;display:block;margin:2px 0 4px;}
  .stare-merge{color:#8fd19e;} .stare-cota,.stare-gresita{color:#ffb4a8;}
  .stare-nefolosita{color:var(--text-slab);}
</style>
</head>
<body>
<main>
<h1>Traducerea subtitrărilor</h1>
<p><a class="configurare" id="legatura-configurare" href="/translation-configuration">Configurare pas cu pas (recunoaște cheia, caută serverul din casă)</a></p>
<p class="mesaj" id="incarcare">Se citesc setările...</p>
<div id="continut" class="ascuns">
  <section class="card" id="card-salvare">
    <div class="butoane"><button type="button" id="salveaza">Salvează</button><button type="button" id="renunta">Renunță</button><button type="button" id="toate-reglajele" aria-expanded="false">Toate reglajele</button></div>
    <p class="nota" id="reglaje-ascunse"></p>
    <p class="nota">Setările și cheile se păstrează numai când apeși Salvează. Renunță anulează toate schimbările tale.</p>
    <p class="mesaj" id="mesaj-salvare"></p>
    <p class="nota" id="diagnostic-pista"></p>
    <p class="nota" id="diagnostic-serviciu"></p>
    <a class="ascuns" id="alege-pista-ocr" href="/tracks">Alege explicit altă pistă pentru OCR și traducere</a>
  </section>
  <section class="card" id="card-traducere">
    <h2>Traducerea</h2>
    <div class="ascuns" id="fara-cheie"><div class="butoane"><button type="button" id="porneste-fara-cheie"></button></div><p class="nota" id="nota-fara-cheie"></p></div>
    <div class="rand" id="rand-pornit"><label for="alege-pornit">Traducerea automată</label><select id="alege-pornit"></select></div>
    <div class="rand ascuns" id="rand-canal_acum">
      <label for="alege-canal_acum">Traducerea pe canalul de acum</label><select id="alege-canal_acum"></select>
      <p class="nota tot" id="canal-acum-nume"></p>
      <p class="nota tot">Nu: pe canalul acesta subtitrările nu se mai traduc și nu mai pornesc singure pentru traducere.</p>
    </div>
    <div class="ascuns" id="canale-oprite"><h3>Canalele fără traducere</h3><ul class="alte" id="canale-oprite-lista"></ul></div>
    <div class="rand" id="rand-serviciu"><label for="alege-serviciu">Serviciul</label><select id="alege-serviciu"></select></div>
    <div class="rand ascuns" id="rand-hds_fara_cheie"><label for="alege-hds_fara_cheie">HD Satelit fără cheie, ca rezervă</label><select id="alege-hds_fara_cheie"></select></div>
    <p class="nota ascuns" id="eticheta-serviciu"></p>
    <p class="avertisment ascuns" id="avertisment-serviciu"></p>
    <div class="rand ascuns" id="rand-propriu_adresa">
      <label for="camp-propriu_adresa">Adresa-șablon</label>
      <input type="text" id="camp-propriu_adresa" maxlength="__MAX_ADRESA__" autocomplete="off" autocapitalize="off" spellcheck="false" inputmode="url" placeholder="http://192.168.1.50:5000/translate">
      <p class="nota tot">Locurile: {text} textul de tradus, {sursa} limba subtitrării (sau auto când nu se știe), {tinta} limba traducerii (de exemplu ro). Începe cu https://; http:// merge numai pentru un server din rețeaua de acasă.</p>
    </div>
    <div class="rand ascuns" id="rand-propriu_metoda"><label for="alege-propriu_metoda">Metoda</label><select id="alege-propriu_metoda"></select></div>
    <div class="rand ascuns" id="rand-propriu_tip_corp"><label for="alege-propriu_tip_corp">Felul corpului</label><select id="alege-propriu_tip_corp"></select></div>
    <div class="rand ascuns" id="rand-propriu_corp">
      <label for="camp-propriu_corp">Corpul cererii</label>
      <textarea class="tot" id="camp-propriu_corp" maxlength="__MAX_CORP__" rows="4" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder='{"q": "{text}", "source": "{sursa}", "target": "{tinta}", "format": "text"}'></textarea>
      <p class="nota tot">La JSON pune locurile între ghilimele, de exemplu "q": "{text}". La formular, de exemplu q={text}&amp;target={tinta}.</p>
    </div>
    <div class="rand ascuns" id="rand-propriu_antet">
      <label for="camp-propriu_antet">Numele antetului</label>
      <input type="text" id="camp-propriu_antet" maxlength="64" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Authorization">
      <p class="nota tot">Opțional, numai dacă serverul cere o cheie. Valoarea lui se pune mai jos, ca o cheie.</p>
    </div>
    <div class="rand" id="rand-cheie">
      <label for="cheie" id="eticheta-cheie">Cheia API</label>
      <input type="text" id="cheie" lang="en" dir="ltr" autocomplete="off" autocapitalize="off"
        spellcheck="false" placeholder="lipește cheia aici">
      <p class="nota tot"><span id="cheie-stare"></span> <span id="cheie-optionala" class="ascuns">Cheia e opțională: numai dacă serverul cere cheie.</span><span id="cheie-antet" class="ascuns">Valoarea antetului, de exemplu Bearer, un spațiu și cheia ta; pleacă numai dacă ai scris numele antetului.</span></p>
      <p class="lipsa tot ascuns" id="chei-din-nou"></p>
      <div class="butoane tot"><button type="button" id="cheie-sterge">Șterge cheia</button></div>
      <p class="nota tot">Cheia se păstrează pe receptor, criptată; se vede și după salvare.</p>
      <div id="chei-extra" class="tot"></div>
      <div class="butoane tot" id="cheie-adauga-bloc"><button type="button" id="cheie-adauga">Adaugă încă o cheie</button></div>
    </div>
    <div class="rand ascuns" id="rand-propriu_raspuns"><label for="alege-propriu_raspuns">Felul răspunsului</label><select id="alege-propriu_raspuns"></select></div>
    <div class="rand ascuns" id="rand-propriu_cale">
      <label for="camp-propriu_cale">Calea traducerii</label>
      <input type="text" id="camp-propriu_cale" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="translatedText">
      <p class="nota tot">Chei și numere (de la 0) despărțite prin punct, de exemplu translatedText sau data.translations.0.translatedText; * ia toate elementele, lipite în ordine (de exemplu 0.*.0).</p>
    </div>
    <p class="nota ascuns" id="exemplu-google" style="overflow-wrap:anywhere">__EXEMPLU_GOOGLE__</p>
    <p class="nota ascuns" id="ajutor-propriu">Exemplu, un LibreTranslate al tău din casă: adresa http://192.168.1.50:5000/translate, metoda POST, corpul JSON {"q": "{text}", "source": "{sursa}", "target": "{tinta}", "format": "text"}, răspunsul JSON, calea translatedText. În acest exemplu, fiecare rând de subtitrare pleacă într-o cerere separată. Dacă proba nu merge, mesajul arată începutul răspunsului serverului.</p>
    <div class="rand" id="rand-regiune">
      <label for="camp-regiune">Regiunea</label>
      <select id="camp-regiune"></select>
      <p class="nota tot">Regiunea resursei Translator, ca în portal (Overview › Location), de exemplu Germany West Central (germanywestcentral). Global dacă resursa e „Global”; altfel de exemplu westeurope. Dacă nu o știi, apasă „Probează traducerea”: receptorul o caută singur.</p>
    </div>
    <div class="rand" id="rand-adresa_libre">
      <label for="camp-adresa_libre">Adresa serverului</label>
      <input type="text" id="camp-adresa_libre" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="http://192.168.1.50:5000">
      <p class="nota tot">Adresa serverului LibreTranslate, de exemplu http://192.168.1.50:5000</p>
    </div>
    <div class="rand" id="rand-adresa_openai">
      <label for="camp-adresa_openai">Adresa serverului</label>
      <input type="text" id="camp-adresa_openai" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="http://192.168.1.50:11434">
      <p class="nota tot">De exemplu http://192.168.1.50:11434 pentru Ollama sau http://192.168.1.50:1234 pentru LM Studio.</p>
    </div>
    <div class="rand" id="rand-model_gemini">
      <label for="camp-model_gemini">Modelul</label>
      <input type="text" id="camp-model_gemini" autocomplete="off" autocapitalize="off" spellcheck="false">
      <p class="nota tot" id="nota-model_gemini"></p>
    </div>
    <div class="rand" id="rand-model_openai">
      <label for="camp-model_openai">Modelul</label>
      <input type="text" id="camp-model_openai" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="gemma3:4b">
      <p class="nota tot">Numele modelului de pe server, de exemplu gemma3:4b sau qwen2.5:7b.</p>
    </div>
    <div class="rand" id="rand-cont_cloudflare">
      <label for="camp-cont_cloudflare">ID-ul contului Cloudflare</label>
      <input type="text" id="camp-cont_cloudflare" autocomplete="off" autocapitalize="off" spellcheck="false">
      <p class="nota tot">32 de litere și cifre, din panoul Cloudflare, la Account ID.</p>
    </div>
    <div class="rand" id="rand-model_groq">
      <label for="camp-model_groq">Modelul</label>
      <input type="text" id="camp-model_groq" list="modele-groq" autocomplete="off" autocapitalize="off" spellcheck="false">
      <datalist id="modele-groq"></datalist>
      <p class="nota tot" id="nota-model_groq"></p>
    </div>
    <div class="rand" id="rand-model_nvidia">
      <label for="camp-model_nvidia">Modelul</label>
      <input type="text" id="camp-model_nvidia" list="modele-nvidia" autocomplete="off" autocapitalize="off" spellcheck="false">
      <datalist id="modele-nvidia"></datalist>
      <p class="nota tot" id="nota-model_nvidia"></p>
    </div>
    <div class="rand" id="rand-model_cloudflare">
      <label for="camp-model_cloudflare">Modelul</label>
      <input type="text" id="camp-model_cloudflare" list="modele-cloudflare" autocomplete="off" autocapitalize="off" spellcheck="false">
      <datalist id="modele-cloudflare"></datalist>
      <p class="nota tot" id="nota-model_cloudflare"></p>
    </div>
    <p class="nota">Regiunea, adresa, modelul și cheile se salvează împreună cu celelalte setări.</p>
    <p class="lipsa ascuns" id="lipsa"></p>
    <p class="mesaj" id="mesaj-traducere"></p>
  </section>
  <section class="card" id="card-rezerve">
    <h2>Servicii de rezervă</h2>
    <p id="rezerve-principal"></p>
    <p class="nota">Când serviciul ales nu poate traduce (prea multe cereri, limita pe zi, cheie refuzată, fără răspuns), cererea trece singură la următorul din listă care are câmpurile completate; primul revine după ce îi trece așteptarea. Lista se face din servicii diferite.</p>
    <ol class="pasi" id="rezerve-lista"></ol>
    <p class="nota ascuns" id="rezerve-gol">Nicio rezervă: la o eroare, traducerea așteaptă.</p>
    <div class="ascuns" id="alte-gata"><p class="nota" id="alte-gata-titlu">Alte servicii gata de folosit, care nu sunt în lista rezervelor:</p><ul class="alte" id="alte-gata-lista"></ul></div>
    <div class="rand" id="rand-rezerva"><label for="alege-rezerva">Adaugă un serviciu</label><select id="alege-rezerva"></select><div class="butoane tot"><button type="button" id="rezerva-adauga">Adaugă</button></div></div>
    <p class="nota">Cheia, adresa sau modelul unei rezerve se pun alegând-o pe rând la „Serviciul” (sau din configurarea pas cu pas).</p>
    <p class="mesaj" id="mesaj-rezerve"></p>
  </section>
  <section class="card" id="card-afisare">
    <h2>Cum se arată</h2>
    <div class="rand" id="rand-limba"><label for="alege-limba">Limba traducerii</label><select id="alege-limba"></select></div>
    <div class="rand" id="rand-afisare">
      <label for="alege-afisare">Afișarea</label><select id="alege-afisare"></select>
      <p class="nota tot">Sub original, traducerea se scrie cu <span class="traducere-sub">galben deschis</span>, ca s-o deosebești de original.</p>
    </div>
    <div class="rand" id="rand-sincron">
      <label for="alege-sincron">Imaginea și traducerea</label><select id="alege-sincron"></select>
      <p class="nota tot">Ca textul și vocea să iasă odată cu imaginea, receptorul are nevoie de câteva secunde ca să asculte și să traducă. Cât timp traducerea sau dublajul sunt pornite, canalele care trebuie traduse pornesc cu o întârziere de până la 20 de secunde.</p>
      <p class="nota tot">Canalele în limba ta și cele cu subtitrare în limba ta pornesc imediat.</p>
      <p class="nota tot">E nevoie de un stick USB sau de un disc legat la receptor.</p>
    </div>
    <div class="rand" id="rand-ritm">
      <label for="alege-ritm">Subtitrările live și din vorbire</label><select id="alege-ritm"></select>
      <p class="nota tot">„Propoziții întregi”: la subtitrările live și la cele din vorbire, textul vine întreg, odată cu vocea dublajului, la 10-15 secunde după vorbire. „Imediat”: bucăți scurte, pe măsură ce vin. Subtitrările obișnuite, de film, vin ca înainte.</p>
    </div>
    <div class="rand" id="rand-tarziu">
      <label for="alege-tarziu">Traducerea care întârzie</label><select id="alege-tarziu"></select>
      <p class="nota tot">Originalul nu apare înaintea traducerii: până vine ea, ecranul rămâne gol. „Se pune când vine”: traducerea se așteaptă. „Rămâne originalul”: după 2 secunde apare originalul și rămâne netradus. Un rând care nu se poate traduce (eroare, prea multe cereri) apare în original, cu „(netradus)” în față.</p>
    </div>
    <div class="rand" id="rand-citire">
      <label for="alege-citire">Timpul de citire</label><select id="alege-citire"></select>
      <p class="nota tot">Cât stă cel puțin pe ecran o subtitrare tradusă, după lungimea ei. Obișnuit: cam 17 semne pe secundă, între 1,5 și 7 secunde. Mai lung și Cel mai lung: mai mult timp pentru citit. Subtitrarea tradusă stă oricum cel puțin cât ar fi stat originalul, iar următoarea apare după ea.</p>
    </div>
    <div class="rand" id="rand-dvb">
      <label for="alege-dvb">Și subtitrările DVB (imagini)</label><select id="alege-dvb"></select>
      <p class="nota tot">Subtitrările DVB sunt imagini: textul lor se citește întâi cu recunoașterea textului (OCR), apoi se traduce.</p>
    </div>
    <div class="rand" id="rand-bara">
      <label for="alege-bara" id="eticheta-bara">Tradu bara de jos</label><select id="alege-bara"></select>
      <p class="nota tot" id="nota-bara">Traduce titlurile emisiunii de acum și ale celei următoare de pe bara de jos, cu aceleași servicii și chei. Merge când traducerea subtitrărilor e pornită și folosește foarte puțin din cotă: fiecare titlu se cere o singură dată. INFO de pe bară arată textul original. Cu „Tradu EPG” pornită, bara se traduce oricum.</p>
    </div>
    <div class="rand" id="rand-citire_nvidia">
      <label for="alege-citire_nvidia" id="eticheta-citire_nvidia"></label><select id="alege-citire_nvidia"></select>
      <p class="nota tot" id="nota-citire_nvidia"></p>
    </div>
    <div class="rand" id="rand-epg">
      <label for="alege-epg">Tradu EPG</label><select id="alege-epg"></select>
      <p class="nota tot">Traduce automat titlurile și descrierile emisiunilor care sunt pe ecran (bara de jos, a doua bară, ghidul, detaliile emisiunii, pagina Ghidul canalului) în limba traducerii, cu aceleași servicii și chei. Consumă din cota serviciului, de aceea din fabrică e oprită. Textul deja în limba ta nu se trimite, iar o traducere ținută minte nu se mai cere. În detaliile emisiunii, pe televizor, INFO arată textul original.</p>
    </div>
    <div class="rand" id="rand-epg_lista">
      <label for="alege-epg_lista">Tradu titlurile din lista de canale</label><select id="alege-epg_lista"></select>
      <p class="nota tot">Cu „Tradu EPG” activată, se traduc titlurile emisiunilor în curs de pe canalele vizibile în listă. Traducerile consumă din cota serviciului.</p>
    </div>
    <div class="rand" id="rand-teletext">
      <label for="alege-teletext" id="eticheta-teletext">Tradu teletextul</label><select id="alege-teletext"></select>
      <p class="nota tot" id="nota-teletext">Traduce paginile de teletext pe care le deschizi (tasta TEXT) în limba traducerii, cu aceleași servicii și chei. Pagina apare întâi în original, apoi tradusă. În teletext, AUDIO arată originalul paginii, iar MENU are aceleași alegeri. Consumă din cota serviciului, de aceea din fabrică e oprită; un text tradus o dată nu se mai cere.</p>
    </div>
    <div class="rand" id="rand-teletext_mod">
      <label for="alege-teletext_mod" id="eticheta-teletext_mod">Teletextul tradus</label><select id="alege-teletext_mod"></select>
      <p class="nota tot" id="nota-teletext_mod">În pagină: rândurile traduse iau locul celor originale, în cele 40 de coloane ale paginii, cu aceleași culori; ce nu încape se taie cu „…”. Într-un panou: pagina originală, mai mică, în stânga, și traducerea întreagă în dreapta.</p>
    </div>
    <div class="rand" id="rand-hbbtv">
      <label for="alege-hbbtv" id="eticheta-hbbtv">Tradu HbbTV</label><select id="alege-hbbtv"></select>
      <p class="nota tot" id="nota-hbbtv">Traduce textele văzute din aplicațiile HbbTV (tasta ROȘIE), ca „Traduce pagina” din browsere: numai textele de pe ecran, nu adresele, codul sau câmpurile de scris. Pagina apare întâi în original. Consumă din cota serviciului, de aceea din fabrică e oprită. Aplicațiile deschise pe https rămân deocamdată în original.</p>
    </div>
    <p class="mesaj" id="mesaj-afisare"></p>
  </section>
  <section class="card" id="card-confidentialitate">
    <h2>Confidențialitate</h2>
    <p id="confidentialitate"></p>
  </section>
  <section class="card" id="card-proba">
    <h2>Probează traducerea</h2>
    <p class="nota">Trimite o frază de probă serviciului ales și arată traducerea, cât a durat și ce serviciu a răspuns.</p>
    <p class="nota eroare ascuns" id="oprite"></p>
    <div class="butoane"><button type="button" id="proba">Probează traducerea</button></div>
    <dl class="valori lung ascuns" id="proba-rezultat">
      <dt>Originalul</dt><dd id="proba-original"></dd>
      <dt id="proba-eticheta">Traducerea</dt><dd id="proba-traducere"></dd>
      <dt id="proba-timp-eticheta">Timpul</dt><dd id="proba-timp"></dd>
      <dt>Serviciul</dt><dd id="proba-serviciu"></dd>
      <dt id="proba-detaliu-eticheta">Detalii</dt><dd id="proba-detaliu"></dd>
    </dl>
    <p class="mesaj" id="mesaj-proba"></p>
  </section>
  <section class="card" id="card-instructiuni">
    <h2>Instrucțiuni pas cu pas</h2>
    <div class="rand" id="rand-instructiuni"><label for="alege-instructiuni">Arată instrucțiunile pentru</label><select id="alege-instructiuni"></select></div>
    <h3 id="instr-titlu"></h3>
    <p class="nota ascuns" id="instr-curand">Instrucțiunile vin în curând.</p>
    <p class="avertisment ascuns" id="instr-avertisment"></p>
    <ol class="pasi" id="instr-pasi"></ol>
    <ul class="legaturi ascuns" id="instr-legaturi"></ul>
    <p class="nota" id="instr-cota"></p>
    <p class="nota" id="instr-depasire"></p>
    <p class="nota" id="instr-verificat"></p>
    <a class="sursa ascuns" id="instr-sursa" target="_blank" rel="noopener"></a>
  </section>
  <section class="card" id="card-contor">
    <h2>Ce s-a tradus</h2>
    <p class="nota ascuns" id="contor-tv"></p>
    <dl class="valori" id="contor-valori"></dl>
    <ul class="erori" id="contor-erori"></ul>
    <p class="nota eroare ascuns" id="contor-pauza"></p>
    <div class="ascuns" id="cota-groq">
      <p role="status" id="cota-groq-text"></p>
      <div class="butoane">
        <button type="button" id="cota-groq-da">Da</button>
        <button type="button" id="cota-groq-nu">Nu</button>
      </div>
    </div>
    <p class="nota ascuns" id="contor-ultima"></p>
    <h3 class="ascuns" id="contor-treceri-titlu">Treceri la alt serviciu</h3>
    <ul class="erori ascuns" id="contor-treceri"></ul>
    <div class="tabel"><table><thead><tr><th>Ora</th><th>Originalul</th><th>Traducerea</th><th>De unde</th><th>Timpul</th></tr></thead><tbody id="contor-ultimele"></tbody></table></div>
    <p class="nota" id="contor-de-la"></p>
    <div class="butoane"><button type="button" id="contor-zero">Pune contorul la zero</button></div>
    <p class="mesaj" id="mesaj-contor"></p>
  </section>
  <section class="card ascuns" id="card-contor-epg">
    <h2>Ce s-a tradus din EPG</h2>
    <dl class="valori" id="contor-epg-valori"></dl>
    <ul class="erori" id="contor-epg-erori"></ul>
    <p class="nota ascuns" id="contor-epg-ultima"></p>
    <div class="tabel"><table><thead><tr><th>Ora</th><th>Originalul</th><th>Traducerea</th><th>Serviciul</th><th>Timpul</th></tr></thead><tbody id="contor-epg-ultimele"></tbody></table></div>
    <p class="nota" id="contor-epg-de-la"></p>
    <div class="butoane"><button type="button" id="contor-epg-zero">Pune contorul ghidului la zero</button></div>
    <p class="mesaj" id="mesaj-contor-epg"></p>
  </section>
  <section class="card ascuns" id="card-contor-texte">
    <h2 id="contor-texte-titlu">Ce s-a tradus din teletext și HbbTV</h2>
    <dl class="valori" id="contor-texte-valori"></dl>
    <div class="butoane"><button type="button" id="contor-texte-zero">Pune contorul la zero</button></div>
    <p class="mesaj" id="mesaj-contor-texte"></p>
  </section>
  <p class="nota">Aceleași setări sunt pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var ALEGERI = ["pornit", "serviciu", "limba", "afisare", "sincron", "ritm", "tarziu", "citire", "dvb", "bara", "epg", "epg_lista", "citire_nvidia", "propriu_metoda", "propriu_tip_corp", "propriu_raspuns", "teletext", "teletext_mod", "hbbtv", "hds_fara_cheie"];
var AFISARE = {limba: 1, afisare: 1, sincron: 1, ritm: 1, tarziu: 1, citire: 1, dvb: 1, bara: 1, epg: 1, epg_lista: 1, citire_nvidia: 1, teletext: 1, teletext_mod: 1, hbbtv: 1};
var TEXTE = ["regiune", "adresa_libre", "adresa_openai", "model_gemini", "model_openai", "model_groq", "model_nvidia", "model_cloudflare", "cont_cloudflare"];
var TEXTE_PROPRIU = ["propriu_adresa", "propriu_corp", "propriu_antet", "propriu_cale"];
var PROPRIU = ["propriu_adresa", "propriu_metoda", "propriu_tip_corp", "propriu_corp", "propriu_antet", "propriu_raspuns", "propriu_cale"];
var DA_NU = {pornit: [["1", "Pornită"], ["0", "Oprită"]], dvb: [["1", "Da"], ["0", "Nu"]], bara: [["1", "Da"], ["0", "Nu"]], citire_nvidia: [["1", "Da"], ["0", "Nu"]], epg: [["1", "Da"], ["0", "Nu"]], epg_lista: [["1", "Da"], ["0", "Nu"]], teletext: [["1", "Da"], ["0", "Nu"]], hbbtv: [["1", "Da"], ["0", "Nu"]], hds_fara_cheie: [["1", "Da"], ["0", "Nu"]]};
var CONTOR_MS = __CONTOR_MS__, PROBA_MS = __PROBA_MS__;
var ultim = null;
var instrAles = null;
var probaPana = 0;
var initiale = null, schimbari = {}, cheiNoi = {}, cheiAdaugate = {}, cheiSterse = {}, toateReglajele = false, extraActiv = null;
var editariCamp = {}, probaLocala = null;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(id, text, eroare){ var m = $(id); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function sterge(el){ while(el.firstChild){ el.removeChild(el.firstChild); } }
function arata(el, da){ el.classList.toggle("ascuns", !da); }
function umple(s, alegeri, valoare){
  sterge(s);
  var gasit = false;
  alegeri.forEach(function(a){
    var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; s.appendChild(o);
    if(a[0] === valoare){ gasit = true; }
  });
  s.value = gasit ? valoare : (alegeri.length ? alegeri[0][0] : "");
}
function seVedeCamp(camp, serv, cere){
  if(camp === "regiune"){ return serv === "azure"; }
  var p = camp.split("_");
  return p[1] === serv && cere.indexOf(p[0]) !== -1;
}
function seVedePropriu(camp, v){
  if(v.serviciu !== "propriu"){ return false; }
  if(camp === "propriu_corp" || camp === "propriu_tip_corp"){ return v.propriu_metoda === "POST"; }
  if(camp === "propriu_cale"){ return v.propriu_raspuns !== "text"; }
  return true;
}
function puneTot(d, fortat){
  if(d.valori){
    initiale = JSON.parse(JSON.stringify(d.valori));
    d = Object.assign({}, d, {valori: Object.assign({}, d.valori, schimbari)});
  }
  ["valori", "fabricatie", "alegeri", "cere", "chei", "chei_valori", "chei_din_nou", "chei_din_nou_bland", "cheie_fel", "cheie_text", "texte", "lipsa_text", "confidentialitate", "instructiuni", "feluri_eroare", "implicite", "modele_propuse", "regiuni", "stare", "epg", "texte_tradus", "gata", "stari_chei", "canale", "fara_cheie"].forEach(function(k){
    if(d[k] !== undefined){ ultim[k] = d[k]; }
  });
  var v = ultim.valori;
  ALEGERI.forEach(function(k){
    var s = $("alege-" + k);
    if(!fortat && document.activeElement === s){ return; }
    umple(s, DA_NU[k] || ultim.alegeri[k] || [], DA_NU[k] ? (v[k] ? "1" : "0") : String(v[k]));
  });
  TEXTE.concat(TEXTE_PROPRIU).forEach(function(k){
    var i = $("camp-" + k);
    if(k === "regiune"){
      if(fortat || document.activeElement !== i){
        var reg = (ultim.regiuni || []).slice(), are = false;
        reg.forEach(function(a){ if(a[0] === (v.regiune || "")){ are = true; } });
        if(!are){ reg.push([v.regiune, v.regiune]); }
        umple(i, reg, v.regiune || "");
      }
      return;
    }
    if(fortat || document.activeElement !== i){ i.value = v[k] || ""; }
  });
  var implicit = (ultim.implicite || {}).model_gemini || "";
  $("camp-model_gemini").placeholder = implicit;
  paragraf("nota-model_gemini", implicit ? "Implicit " + implicit + "." : "");
  ["groq", "nvidia", "cloudflare"].forEach(function(c){
    var imp = (ultim.implicite || {})["model_" + c] || "", dl = $("modele-" + c);
    $("camp-model_" + c).placeholder = imp;
    paragraf("nota-model_" + c, imp ? "Implicit " + imp + "." : "");
    sterge(dl);
    (((ultim.modele_propuse || {})[c]) || []).forEach(function(m){ var o = document.createElement("option"); o.value = m; dl.appendChild(o); });
  });
  var serv = v.serviciu, cere = ultim.cere[serv] || [];
  paragraf("avertisment-serviciu", ((ultim.instructiuni || {})[serv] || {}).avertisment || "");
  paragraf("eticheta-serviciu", ((ultim.instructiuni || {})[serv] || {}).eticheta || "");
  TEXTE.forEach(function(k){ arata($("rand-" + k), seVedeCamp(k, serv, cere)); });
  PROPRIU.forEach(function(k){ arata($("rand-" + k), seVedePropriu(k, v)); });
  var propriu = serv === "propriu";
  arata($("rand-cheie"), serv !== "microsoft" && serv !== "google_gratuit");
  arata($("ajutor-propriu"), propriu);
  arata($("exemplu-google"), propriu);
  $("eticheta-cheie").textContent = propriu ? "Valoarea antetului" : "Cheia API";
  $("cheie").placeholder = propriu ? "de exemplu Bearer și cheia" : "lipește cheia aici";
  var pusa = !!(ultim.chei && ultim.chei[serv]);
  if(cheiNoi[serv] && cheiNoi[serv]["toate"] !== undefined){ pusa = !!cheiNoi[serv]["toate"]; }
  var oprita = pusa && ultim.cheie_fel === "oprita";
  var st = $("cheie-stare");
  st.textContent = (serv === initiale.serviciu ? ultim.cheie_text : "") || (pusa ? "Cheie pusă" : "Fără cheie");
  if(cheiNoi[serv] || $("cheie").value.trim()){
    st.textContent = "Cheie introdusă local, nesalvată (Salvează)";
  }
  st.textContent += ((ultim.chei_valori || {})[serv] || []).length ? ": " + ((ultim.chei_valori || {})[serv] || []).join(" / ") : "";
  st.classList.toggle("cheie-pusa", pusa && !oprita); st.classList.toggle("cheie-lipsa", !pusa || oprita);
  arata($("cheie-optionala"), !propriu && cere.indexOf("cheie") === -1);
  arata($("cheie-antet"), propriu);
  $("cheie-sterge").disabled = !pusa;
  var dn = $("chei-din-nou"), bland = !!ultim.chei_din_nou_bland;
  dn.textContent = bland ? ultim.chei_din_nou_bland : (ultim.chei_din_nou || ""); arata(dn, !!ultim.chei_din_nou);
  dn.classList.toggle("lipsa", !bland); dn.classList.toggle("avertisment", bland);
  $("eticheta-bara").textContent = tx("bara", "Tradu bara de jos");
  if(ultim.texte && ultim.texte.bara_nota){ $("nota-bara").textContent = ultim.texte.bara_nota; }
  ["citire_nvidia", "teletext", "teletext_mod", "hbbtv"].forEach(function(k){
    var e = $("eticheta-" + k); e.textContent = tx(k, e.textContent);
    var n = $("nota-" + k); n.textContent = tx(k + "_nota", n.textContent);
  });
  var l = $("lipsa"), editat = Object.keys(schimbari).length || Object.keys(cheiNoi).length || $("cheie").value.trim();
  l.textContent = editat ? "Schimbări nesalvate." : (ultim.lipsa_text || ""); arata(l, !!l.textContent);
  $("confidentialitate").textContent = (editat ? "Setările salvate: " : "") + (ultim.confidentialitate || "");
  var fc = editat ? [] : (ultim.fara_cheie || []);
  $("porneste-fara-cheie").textContent = fc[0] || ""; $("nota-fara-cheie").textContent = fc[1] || ""; arata($("fara-cheie"), !!fc.length);
  puneInstructiuni(fortat);
  puneProba();
  puneContor();
  puneContorEpg();
  puneContorTexte();
  puneRezerve();
  puneCheiExtra(v.serviciu);
  puneCanale(fortat);
  puneVedere();
}
function puneCanale(fortat){
  var c = ultim.canale || {}, acum = c.acum, s = $("alege-canal_acum"), scoase = schimbari.scoate_canal || [];
  arata($("rand-canal_acum"), !!acum && !!ultim.valori.pornit);
  if(acum){
    if(fortat || document.activeElement !== s){ umple(s, [["1", "Da"], ["0", "Nu"]], schimbari.canal_acum !== undefined ? schimbari.canal_acum : (acum.oprit ? "0" : "1")); }
    paragraf("canal-acum-nume", acum.nume || "");
  }
  var ul = $("canale-oprite-lista"); sterge(ul);
  var lista = (c.oprite || []).filter(function(x){ return scoase.indexOf(x.cheie) === -1; });
  lista.forEach(function(x){
    var li = document.createElement("li");
    var n = document.createElement("span"); n.textContent = x.nume || x.cheie; li.appendChild(n);
    var b = document.createElement("div"); b.className = "butoane";
    var bt = document.createElement("button"); bt.type = "button"; bt.textContent = "Scoate";
    bt.addEventListener("click", function(){
      schimbari.scoate_canal = scoase.concat([x.cheie]);
      puneTot({}, true);
      mesaj("mesaj-traducere", "Schimbări nesalvate.");
    });
    b.appendChild(bt); li.appendChild(b); ul.appendChild(li);
  });
  arata($("canale-oprite"), !!lista.length);
}

function campLocal(camp, valoare){
  if(JSON.stringify(valoare) !== JSON.stringify(ultim.valori[camp])){ editariCamp[camp] = (editariCamp[camp] || 0) + 1; }
  if(JSON.stringify(valoare) === JSON.stringify(initiale[camp])){ delete schimbari[camp]; }
  else { schimbari[camp] = valoare; }
  ultim.valori[camp] = valoare;
}
function retine(q, unde){
  q.forEach(function(v, k){
    if(k === "principal"){
      var vechi = ultim.valori.serviciu, l = (ultim.valori.rezerve || []).filter(function(c){ return c !== v && c !== vechi; });
      if(vechi !== v){ l.unshift(vechi); }
      campLocal("rezerve", l); campLocal("serviciu", v);
    } else { campLocal(k, DA_NU[k] ? v === "1" : (k === "rezerve" ? v.split(",").filter(Boolean) : v)); }
  });
  puneTot({}, true);
  mesaj(unde, "Schimbări nesalvate.");
}
function puneVedere(){
  var avansate = ["tarziu", "citire", "bara", "epg_lista", "citire_nvidia", "teletext", "teletext_mod", "hbbtv"];
  avansate.forEach(function(k){ arata($("rand-" + k), toateReglajele); });
  ["card-rezerve", "chei-extra", "cheie-adauga-bloc"].forEach(function(k){ arata($(k), toateReglajele); });
  var ascunse = avansate.concat(["rezerve"]), serv = ultim.valori.serviciu, cere = ultim.cere[serv] || [];
  TEXTE.forEach(function(k){ if(!seVedeCamp(k, serv, cere)){ ascunse.push(k); } });
  PROPRIU.forEach(function(k){ if(!seVedePropriu(k, ultim.valori)){ ascunse.push(k); } });
  var n = ascunse.filter(function(k){ return JSON.stringify(ultim.valori[k]) !== JSON.stringify((ultim.fabricatie || {})[k]); }).length;
  paragraf("reglaje-ascunse", !toateReglajele && n ? "Reglaje ascunse diferite de fabrică: " + n + "." : "");
  $("toate-reglajele").textContent = toateReglajele ? "Reglajele uzuale" : "Toate reglajele";
  $("toate-reglajele").setAttribute("aria-expanded", String(toateReglajele));
}
function puneContorTexte(){
  var x = ultim.texte_tradus;
  arata($("card-contor-texte"), !!x);
  if(!x){ return; }
  $("contor-texte-titlu").textContent = tx("texte_titlu", "Ce s-a tradus din teletext și HbbTV");
  var dl = $("contor-texte-valori"); sterge(dl);
  [["teletext", tx("teletext", "Tradu teletextul")], ["hbbtv", tx("hbbtv", "Tradu HbbTV")]].forEach(function(p){
    var e = x[p[0]]; if(!e){ return; }
    var c = e.contor || {};
    valoare(dl, p[1], e.pornit ? (e.activ ? "pornită" : "pornită, dar serviciul nu e completat") : "oprită");
    valoare(dl, "Texte traduse", String(c.bucati || 0) + ", " + String(c.semne || 0) + " semne trimise (din cota serviciului), " + String(c.cereri || 0) + " cereri");
    valoare(dl, "Deja în limba ta (netrimise)", String(c.deja_in_limba || 0));
    valoare(dl, "Traduceri ținute minte", String(e.memorie || 0) + (e.pe_disc ? " (și pe stick sau disc)" : " (numai până la repornire)"));
    var u = c.ultima_eroare;
    if(u){ valoare(dl, "Ultima eroare", (u.ora || "") + ": " + (u.text || "")); }
  });
}
function puneContorEpg(){
  var e = ultim.epg;
  arata($("card-contor-epg"), !!e);
  if(!e){ return; }
  var c = e.contor || {};
  var dl = $("contor-epg-valori"); sterge(dl);
  valoare(dl, tx("bara", "Tradu bara de jos"), textBara(e));
  valoare(dl, "Tradu EPG", e.pornit ? (e.activ ? "pornită" : "pornită, dar serviciul nu e completat") : "oprită");
  valoare(dl, "Texte traduse", String(c.bucati || 0));
  valoare(dl, "Semne trimise (din cota serviciului)", String(c.semne || 0));
  valoare(dl, "Cereri", String(c.cereri || 0));
  valoare(dl, "Deja în limba ta (netrimise)", String(c.deja_in_limba || 0));
  valoare(dl, "Sărite (nu mai erau pe ecran)", String(c.sarite || 0));
  valoare(dl, "Pe rezervă", String(c.pe_rezerva || 0));
  valoare(dl, "Traduceri ținute minte", String(e.memorie || 0) + (e.pe_disc ? " (și pe stick sau disc)" : " (numai până la repornire)"));
  valoare(dl, "Timpul mediu", c.timp_mediu || "-");
  var ul = $("contor-epg-erori"); sterge(ul);
  var erori = c.erori_lista || [];
  if(!erori.length){ var li0 = document.createElement("li"); li0.textContent = "Nicio eroare."; ul.appendChild(li0); }
  erori.forEach(function(x){ var li = document.createElement("li"); li.textContent = x[1] + ": " + x[2]; ul.appendChild(li); });
  var u = c.ultima_eroare;
  paragraf("contor-epg-ultima", u ? "Ultima eroare, la " + (u.ora || "") + ": " + (u.text || "") : "");
  var t = $("contor-epg-ultimele"); sterge(t);
  (c.ultimele || []).forEach(function(p){
    var r = document.createElement("tr");
    celula(r, p.ora || "", "fix");
    celula(r, p.original || "", "text");
    celula(r, p.traducere || "", "text traducere-sub");
    celula(r, numeServ(p.serviciu || ""), "fix");
    celula(r, p.timp || "", "fix");
    t.appendChild(r);
  });
  paragraf("contor-epg-de-la", c.de_la_ora ? "Numărate de la ora " + c.de_la_ora + "." : "");
}
function tx(cheie, ro){ return (ultim && ultim.texte && ultim.texte[cheie]) || ro; }
function textBara(e){
  if(e.pornit){ return tx("bara_prin_epg", "se traduce prin „Tradu EPG”"); }
  if(!e.bara){ return tx("bara_oprita", "oprită"); }
  if(!e.traducere_pornita){ return tx("bara_fara_traducere", "pornită, dar traducerea automată e oprită"); }
  return e.bara_activ ? tx("bara_pornita", "pornită") : tx("bara_necompletat", "pornită, dar serviciul nu e completat");
}
function numeServ(cod){ var n = cod; (ultim.alegeri.serviciu || []).forEach(function(a){ if(a[0] === cod){ n = a[1]; } }); return n; }
function puneRezerve(){
  var v = ultim.valori, lista = (v.rezerve || []).slice(), stari = {}, gata = ultim.gata || [];
  ((ultim.stare || {}).lant || []).forEach(function(x){ stari[x.serviciu] = x; });
  var sp = stari[v.serviciu];
  $("rezerve-principal").textContent = tx("principal", "Serviciul principal") + ": " + numeServ(v.serviciu) +
    (sp && sp.stare_text && sp.stare !== "merge" ? " (" + sp.stare_text + ")" : "") + ".";
  var ol = $("rezerve-lista"); sterge(ol);
  lista.forEach(function(cod, i){
    var li = document.createElement("li");
    var n = document.createElement("span"); n.textContent = numeServ(cod); li.appendChild(n);
    var x = stari[cod];
    if(x && x.stare_text){ var st = document.createElement("span"); st.className = "nota"; st.textContent = " (" + x.stare_text + ")"; li.appendChild(st); }
    var b = document.createElement("div"); b.className = "butoane";
    [["Sus", i > 0, i - 1], ["Jos", i < lista.length - 1, i + 1], ["Scoate", true, -1]].forEach(function(a){
      var bt = document.createElement("button"); bt.type = "button"; bt.textContent = a[0]; bt.disabled = !a[1];
      bt.addEventListener("click", function(){
        var l = lista.slice();
        if(a[2] < 0){ l.splice(i, 1); } else { var t = l[a[2]]; l[a[2]] = l[i]; l[i] = t; }
        salveazaRezerve(l);
      });
      b.appendChild(bt);
    });
    if(gata.indexOf(cod) !== -1){ b.appendChild(butonPrincipal(cod)); }
    li.appendChild(b); ol.appendChild(li);
  });
  arata(ol, !!lista.length);
  arata($("rezerve-gol"), !lista.length);
  var libere = (ultim.alegeri.serviciu || []).filter(function(a){ return a[0] !== v.serviciu && lista.indexOf(a[0]) === -1; });
  var s = $("alege-rezerva");
  if(document.activeElement !== s){ umple(s, libere, s.value); }
  $("rezerva-adauga").disabled = !libere.length;
  var alte = gata.filter(function(c){ return lista.indexOf(c) === -1; });
  var ul = $("alte-gata-lista"); sterge(ul);
  alte.forEach(function(cod){
    var li = document.createElement("li");
    var n = document.createElement("span"); n.textContent = numeServ(cod); li.appendChild(n);
    var b = document.createElement("div"); b.className = "butoane"; b.appendChild(butonPrincipal(cod)); li.appendChild(b);
    ul.appendChild(li);
  });
  arata($("alte-gata"), !!alte.length);
  $("alte-gata-titlu").textContent = tx("alte_gata", "Alte servicii gata de folosit, care nu sunt în lista rezervelor:");
}
function butonPrincipal(cod){
  var bt = document.createElement("button"); bt.type = "button"; bt.id = "fa-principal-" + cod; bt.textContent = tx("fa_principal", "Fă-l principal");
  bt.addEventListener("click", function(){ var q = new URLSearchParams(); q.set("principal", cod); trimite(q, "mesaj-rezerve"); });
  return bt;
}
function salveazaRezerve(l){ var q = new URLSearchParams(); q.set("rezerve", l.join(",")); trimite(q, "mesaj-rezerve"); }
function puneCheiExtra(serv){
  var container = $("chei-extra");
  if(!container){ return; }
  if(extraActiv && document.activeElement === extraActiv){ return; }
  sterge(container);
  var stari = (ultim.stari_chei || {})[serv] || [];
  if(cheiSterse[serv]){ stari = []; }
  for(var idx = 1; idx < stari.length; idx++){
    var s = stari[idx] || {};
    var div = document.createElement("div"); div.className = "cheie-extra-rand tot";
    var et = document.createElement("span");
    et.className = "stare-cheie stare-" + (s.stare || "nefolosita");
    et.textContent = (idx + 1) + ". " + (s.stare_text || "");
    if(cheiNoi[serv] && cheiNoi[serv][idx] !== undefined){
      et.textContent = (idx + 1) + ". Cheie introdusă local, nesalvată (Salvează)";
    }
    et.textContent += (((ultim.chei_valori || {})[serv] || [])[idx] || "") ? ": " + ((ultim.chei_valori || {})[serv] || [])[idx] : "";
    div.appendChild(et);
    var b = document.createElement("div"); b.className = "butoane";
    var bt = document.createElement("button"); bt.type = "button"; bt.textContent = "Șterge";
    (function(i){ bt.addEventListener("click", function(){
      if(!confirm("Ștergi cheia acestui serviciu de pe receptor?")){ return; }
      var q = new URLSearchParams(); q.set("serviciu", serv); q.set("cheie", ""); q.set("indice", String(i));
      trimiteCheie(q);
    }); })(idx);
    b.appendChild(bt); div.appendChild(b); container.appendChild(div);
  }
  var blocAdauga = $("cheie-adauga-bloc");
  if(blocAdauga){ arata(blocAdauga, stari.length < 10); }
  var nr = cheiAdaugate[serv] || 0;
  for(var n = 0; n < nr; n++){
    (function(i){
      var div = document.createElement("div"); div.className = "cheie-extra-rand tot";
      var et = document.createElement("span"); et.className = "stare-cheie";
      var stareLocala = (cheiNoi[serv] || {})[i] ? "Cheie introdusă local, nesalvată (Salvează)" : "Cheie nouă";
      et.textContent = (i + 1) + ". " + stareLocala;
      div.appendChild(et);
      var inp = document.createElement("input"); inp.type = "text"; inp.lang = "en"; inp.dir = "ltr";
      inp.placeholder = "lipește cheia aici"; inp.autocomplete = "off"; inp.autocapitalize = "off"; inp.spellcheck = false;
      inp.addEventListener("input", function(){
        if(!cheiNoi[serv]){ cheiNoi[serv] = {}; }
        cheiNoi[serv][i] = inp.value.trim();
      });
      inp.addEventListener("focus", function(){ extraActiv = inp; });
      div.appendChild(inp); container.appendChild(div);
    })(stari.length + n);
  }
}
function paragraf(id, text){ var p = $(id); p.textContent = text || ""; arata(p, !!text); }
function puneInstructiuni(fortat){
  var s = $("alege-instructiuni");
  var serv = instrAles || ultim.valori.serviciu;
  if(fortat || document.activeElement !== s){ umple(s, ultim.alegeri.serviciu || [], serv); }
  var d = (ultim.instructiuni || {})[serv] || {};
  var pasi = d.pasi || [], gol = !pasi.length;
  $("instr-titlu").textContent = d.titlu || "";
  var ol = $("instr-pasi"); sterge(ol);
  pasi.forEach(function(p){ var li = document.createElement("li"); li.textContent = p; ol.appendChild(li); });
  arata(ol, !gol);
  var ul = $("instr-legaturi"), nl = 0;
  if(ul){
    sterge(ul);
    (gol ? [] : (d.legaturi || [])).forEach(function(l){
      if(!l || !/^https:/.test(l.url || "")){ return; }
      var li = document.createElement("li"), a = document.createElement("a");
      a.href = l.url; a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = l.text || l.url;
      li.appendChild(a); ul.appendChild(li); nl++;
    });
    arata(ul, nl > 0);
  }
  arata($("instr-curand"), gol);
  paragraf("instr-avertisment", gol ? "" : (d.avertisment || ""));
  paragraf("instr-cota", gol || !d.cota ? "" : "Cât e gratuit: " + d.cota);
  paragraf("instr-depasire", gol || !d.depasire ? "" : "La depășire: " + d.depasire);
  paragraf("instr-verificat", gol ? "" : d.verificat);
  var a = $("instr-sursa");
  if(!gol && /^https?:\\/\\//.test(d.sursa || "")){ a.href = d.sursa; a.textContent = "Pagina oficială: " + d.sursa; arata(a, true); }
  else { a.textContent = ""; arata(a, false); }
}
function puneProba(){
  var p = ultim.stare && ultim.stare.proba;
  arata($("proba-rezultat"), !!p);
  if(!p){ return; }
  if(probaLocala && probaLocala.activa && p.stare !== "lucru"){
    var local = probaLocala; probaLocala = null;
    if(p.regiune_gasita !== undefined && local.serviciu === "azure" && ultim.valori.serviciu === "azure" &&
        local.editari === (editariCamp.regiune || 0) && local.serviciuEditari === (editariCamp.serviciu || 0)){
      campLocal("regiune", p.regiune_gasita);
      $("camp-regiune").value = p.regiune_gasita;
    }
  }
  var lucru = p.stare === "lucru", eroare = p.stare === "eroare";
  $("proba-original").textContent = p.original || "";
  $("proba-eticheta").textContent = eroare ? "Eroarea" : "Traducerea";
  var t = $("proba-traducere");
  t.textContent = lucru ? "Se traduce..." : (p.traducere || "");
  t.classList.toggle("eroare", eroare);
  t.classList.toggle("traducere-sub", !eroare && !lucru);
  $("proba-timp").textContent = p.timp || "";
  arata($("proba-timp"), !!p.timp); arata($("proba-timp-eticheta"), !!p.timp);
  $("proba-serviciu").textContent = p.serviciu || "";
  $("proba-detaliu").textContent = p.detaliu || "";
  arata($("proba-detaliu"), !!p.detaliu); arata($("proba-detaliu-eticheta"), !!p.detaliu);
  if(p.nota && !lucru){ mesaj("mesaj-proba", p.nota); }
  $("proba").disabled = lucru && Date.now() < probaPana;
}
function valoare(dl, eticheta, text){
  var dt = document.createElement("dt"); dt.textContent = eticheta; dl.appendChild(dt);
  var dd = document.createElement("dd"); dd.textContent = text; dl.appendChild(dd);
}
function celula(r, text, clasa){ var td = document.createElement("td"); td.textContent = text; td.className = clasa; r.appendChild(td); }
function puneDiagnostic(){
  var s = ultim.stare || {}, d = s.diagnostic || {}, h = s.diagnostic_serviciu || {};
  $("diagnostic-pista").textContent = d.mesaj || "";
  $("diagnostic-serviciu").textContent = h.mesaj || "";
  var a = $("alege-pista-ocr");
  a.href = adresa("/tracks");
  arata(a, !!d.alternativa_pista);
}
var cotaGroqVazuta = false;
function puneCotaGroq(text){
  if(!text){ cotaGroqVazuta = false; }
  $("cota-groq-text").textContent = text || "";
  arata($("cota-groq"), !!text && !cotaGroqVazuta);
}
function raspunsGroq(da){
  cotaGroqVazuta = true;
  arata($("cota-groq"), false);
  if(da){ $("alege-serviciu").focus(); }
}
$("cota-groq-da").addEventListener("click", function(){ raspunsGroq(true); });
$("cota-groq-nu").addEventListener("click", function(){ raspunsGroq(false); });
function puneContor(){
  puneDiagnostic();
  var s = ultim.stare || {}, c = s.contor || {};
  // televizorul stins: nimic nu se traduce, de aceea contorul sta (fraza tradusa vine de la receptor)
  paragraf("contor-tv", s.tv_stins_text || "");
  var dl = $("contor-valori"); sterge(dl);
  valoare(dl, "Pagini", String(c.pagini || 0));
  valoare(dl, "Din memorie", String(c.din_memorie || 0));
  valoare(dl, "La timp, în așteptare", String(c.in_asteptare || 0));
  valoare(dl, "Traduse după afișare", String(c.dupa_afisare || 0));
  valoare(dl, "Sărite", String(c.sarite || 0));
  valoare(dl, "Cereri", String(c.cereri || 0));
  valoare(dl, "Pe rezervă", String(c.pe_rezerva || 0));
  valoare(dl, "Lucrează acum", s.lucreaza_nume || (s.pauza_s ? "niciun serviciu (pauză)" : "-"));
  (c.pe_servicii_lista || []).forEach(function(x){ valoare(dl, "Rânduri de la " + x[1], String(x[2])); });
  valoare(dl, "Timpul mediu", c.timp_mediu || "-");
  valoare(dl, "Cel mai lung", c.timp_max || "-");
  var ul = $("contor-erori"); sterge(ul);
  var erori = c.erori_lista || [];
  if(!erori.length){ var li0 = document.createElement("li"); li0.textContent = "Nicio eroare."; ul.appendChild(li0); }
  erori.forEach(function(e){ var li = document.createElement("li"); li.textContent = e[1] + ": " + e[2]; ul.appendChild(li); });
  puneCotaGroq(s.cota_groq);
  paragraf("contor-pauza", s.pauza_s ? "Traducerea stă în pauză după erori încă " + s.pauza_text + "." : "");
  paragraf("oprite", s.oprite_text || "");
  var u = c.ultima_eroare;
  paragraf("contor-ultima", u ? "Ultima eroare, la " + (u.ora || "") + ": " + (u.text || "") + (u.detaliu ? " (" + u.detaliu + ")" : "") : "");
  var tr = $("contor-treceri"); sterge(tr);
  (c.treceri || []).forEach(function(x){ var li = document.createElement("li"); li.textContent = x.text || ""; tr.appendChild(li); });
  arata(tr, !!(c.treceri || []).length); arata($("contor-treceri-titlu"), !!(c.treceri || []).length);
  var t = $("contor-ultimele"); sterge(t);
  (c.ultimele || []).forEach(function(p){
    var r = document.createElement("tr");
    celula(r, p.ora || "", "fix");
    celula(r, p.original || "", "text");
    celula(r, p.traducere || "", "text traducere-sub");
    celula(r, p.de_unde_text || "", "fix");
    celula(r, p.timp || "", "fix");
    t.appendChild(r);
  });
  paragraf("contor-de-la", c.de_la_ora ? "Numărate de la ora " + c.de_la_ora + "." : "");
}
function trimite(q, unde){
  retine(q, unde);
}
function improspateaza(){
  return cerere("/api/translation-subtitles").then(function(d){ if(d.result){ puneTot(d, false); } return d; });
}
function trimiteCheie(q){
  var serv = q.get("serviciu"), idx = q.get("indice");
  if(!cheiNoi[serv]){ cheiNoi[serv] = {}; }
  if(idx === null && !q.get("cheie")){ cheiNoi[serv] = {}; cheiAdaugate[serv] = 0; cheiSterse[serv] = true; }
  cheiNoi[serv][idx === null ? "toate" : idx] = q.get("cheie") || "";
  puneTot({}, false);
  mesaj("mesaj-traducere", "Cheie introdusă local, nesalvată (Salvează)");
}
function retineCheia(){
  var i = $("cheie"), v = i.value.trim();
  if(v){
    var serv = ultim.valori.serviciu;
    if(!cheiNoi[serv]){ cheiNoi[serv] = {}; }
    cheiNoi[serv].toate = v;
    i.value = "";
  }
}
function listaChei(){
  var lista = [];
  Object.keys(cheiNoi).forEach(function(serv){
    var m = cheiNoi[serv];
    if(cheiSterse[serv] && m.toate){ lista.push({serviciu: serv, valoare: ""}); }
    if(m.toate !== undefined){ lista.push({serviciu: serv, valoare: m.toate}); }
    var indici = Object.keys(m).filter(function(k){ return k !== "toate"; });
    var existente = cheiSterse[serv] ? 0 : ((ultim.stari_chei || {})[serv] || []).length;
    var sterse = indici.filter(function(k){ return !m[k] && Number(k) < existente; }).sort(function(a,b){ return Number(b)-Number(a); });
    sterse.forEach(function(k){ lista.push({serviciu: serv, valoare: "", indice: Number(k)}); });
    var urmator = Math.max(m.toate ? 1 : 0, existente - sterse.length);
    indici.filter(function(k){ return !!m[k]; }).sort(function(a,b){ return Number(a)-Number(b); }).forEach(function(k){
      var idx = Number(k) >= existente ? urmator++ : Number(k) - sterse.filter(function(x){ return Number(x) < Number(k); }).length;
      lista.push({serviciu: serv, valoare: m[k], indice: idx});
    });
  });
  return lista;
}
function dateSchimbari(){
  TEXTE.concat(TEXTE_PROPRIU).forEach(function(k){
    var v = $("camp-" + k).value.trim();
    if(v !== String(ultim.valori[k] || "")){ campLocal(k, v); }
  });
  retineCheia();
  var q = new URLSearchParams();
  Object.keys(schimbari).forEach(function(k){
    var v = schimbari[k]; q.set(k, k === "rezerve" ? v.join(",") : (k === "scoate_canal" ? v.join("\\n") : (DA_NU[k] ? (v ? "1" : "0") : v)));
  });
  var lista = listaChei();
  if(lista.length){ q.set("chei_noi", JSON.stringify(lista)); }
  return q;
}
$("porneste-fara-cheie").addEventListener("click", function(){
  var q = new URLSearchParams(), b = this; q.set("fara_cheie", "1"); b.disabled = true;
  mesaj("mesaj-salvare", "Se salvează...");
  cerere("/api/translation-subtitles-set", "POST", q).then(function(d){
    b.disabled = false; if(d.valori){ puneTot(d, true); } mesaj("mesaj-salvare", d.message || "", !d.result);
  }).catch(function(){ b.disabled = false; mesaj("mesaj-salvare", "Receptorul nu răspunde.", true); });
});
$("salveaza").addEventListener("click", function(){
  var q = dateSchimbari(), lista = listaChei();
  if(!Object.keys(schimbari).length && !lista.length){ mesaj("mesaj-salvare", "Nu s-a schimbat nimic."); return; }
  $("salveaza").disabled = true;
  mesaj("mesaj-salvare", "Se salvează...");
  cerere("/api/translation-subtitles-set", "POST", q).then(function(d){
    $("salveaza").disabled = false;
    if(d.result || d.chei_salvate){
      cheiNoi = {}; cheiAdaugate = {}; cheiSterse = {}; extraActiv = null; $("cheie").value = "";
    }
    if(d.result){ schimbari = {}; probaLocala = null; }
    if(d.valori){ puneTot(d, true); }
    var diagnostic = d.diagnostic_pornire || {};
    mesaj("mesaj-salvare", [d.message || "", diagnostic.mesaj || ""].join(" ").trim(), !d.result);
    if(d.result){ ["mesaj-traducere", "mesaj-afisare", "mesaj-rezerve"].forEach(function(k){ mesaj(k, d.message); }); }
  }).catch(function(){ $("salveaza").disabled = false; mesaj("mesaj-salvare", "Receptorul nu răspunde.", true); });
});
$("renunta").addEventListener("click", function(){
  schimbari = {}; cheiNoi = {}; cheiAdaugate = {}; cheiSterse = {}; extraActiv = null; probaLocala = null; $("cheie").value = "";
  ultim.valori = JSON.parse(JSON.stringify(initiale));
  puneTot({}, true);
  mesaj("mesaj-salvare", "Schimbările au fost anulate.");
  ["mesaj-traducere", "mesaj-afisare", "mesaj-rezerve"].forEach(function(k){ mesaj(k, ""); });
});
$("toate-reglajele").addEventListener("click", function(){ toateReglajele = !toateReglajele; puneVedere(); });
function urmaresteProba(){
  improspateaza().then(function(){
    var p = ultim.stare && ultim.stare.proba;
    if(p && p.stare === "lucru"){
      if(Date.now() < probaPana){ setTimeout(urmaresteProba, 1000); }
      else { mesaj("mesaj-proba", "Serviciul nu a răspuns în " + Math.round(PROBA_MS / 1000) + " secunde.", true); $("proba").disabled = false; }
    } else { mesaj("mesaj-proba", p && p.nota || ""); }
  }).catch(function(){ if(Date.now() < probaPana){ setTimeout(urmaresteProba, 1000); } });
}
ALEGERI.forEach(function(k){
  var s = $("alege-" + k);
  s.addEventListener("change", function(){
    if(k === "serviciu"){ retineCheia(); }
    var q = new URLSearchParams(); q.set(k, s.value);
    if(k === "serviciu"){ instrAles = null; }
    trimite(q, AFISARE[k] ? "mesaj-afisare" : "mesaj-traducere");
  });
});
TEXTE.concat(TEXTE_PROPRIU).forEach(function(k){
  var i = $("camp-" + k);
  i.addEventListener("change", function(){ var q = new URLSearchParams(); q.set(k, i.value.trim()); trimite(q, "mesaj-traducere"); });
});
$("alege-canal_acum").addEventListener("change", function(){
  var s = $("alege-canal_acum"), acum = (ultim.canale || {}).acum, initial = acum && acum.oprit ? "0" : "1";
  if(s.value === initial){ delete schimbari.canal_acum; } else { schimbari.canal_acum = s.value; }
  puneTot({}, true);
  mesaj("mesaj-traducere", "Schimbări nesalvate.");
});
if(CFG.jeton){ $("legatura-configurare").href = adresa("/translation-configuration"); }
$("cheie").addEventListener("input", function(){ puneTot({}, false); });
$("cheie").addEventListener("keydown", function(e){ if(e && e.key === "Enter"){ $("salveaza").click(); } });
$("cheie-sterge").addEventListener("click", function(){
  if(!confirm("Ștergi cheia acestui serviciu de pe receptor?")){ return; }
  var q = new URLSearchParams(); q.set("serviciu", ultim.valori.serviciu); q.set("cheie", "");
  trimiteCheie(q);
});
$("cheie-adauga").addEventListener("click", function(){
  var serv = ultim.valori.serviciu;
  var stari = (ultim.stari_chei || {})[serv] || [];
  if(cheiSterse[serv]){ stari = []; }
  if(stari.length + (cheiAdaugate[serv] || 0) >= 10){ return; }
  cheiAdaugate[serv] = (cheiAdaugate[serv] || 0) + 1;
  puneCheiExtra(serv);
});
$("rezerva-adauga").addEventListener("click", function(){
  var c = $("alege-rezerva").value;
  if(!c){ return; }
  var l = (ultim.valori.rezerve || []).slice(); l.push(c); salveazaRezerve(l);
});
$("alege-instructiuni").addEventListener("change", function(){
  var v = $("alege-instructiuni").value;
  instrAles = v === ultim.valori.serviciu ? null : v;
  puneInstructiuni(true);
});
$("proba").addEventListener("click", function(){
  var q = dateSchimbari();
  var local = {serviciu: ultim.valori.serviciu, editari: editariCamp.regiune || 0,
    serviciuEditari: editariCamp.serviciu || 0, activa: false};
  probaLocala = local;
  mesaj("mesaj-proba", "Se trimite proba...");
  $("proba").disabled = true;
  cerere("/api/translation-subtitles-test", "POST", q).then(function(d){
    if(d.result && probaLocala === local){ local.activa = true; }
    mesaj("mesaj-proba", d.message, !d.result);
    probaPana = d.result ? Date.now() + PROBA_MS : 0;
    if(d.valori){ puneTot(d, false); }
    if(d.result){ setTimeout(urmaresteProba, 1000); } else { $("proba").disabled = false; }
  }).catch(function(){ mesaj("mesaj-proba", "Receptorul nu răspunde.", true); $("proba").disabled = false; });
});
$("contor-zero").addEventListener("click", function(){
  mesaj("mesaj-contor", "Se pune contorul la zero...");
  cerere("/api/translation-subtitles-zero", "POST", new URLSearchParams()).then(function(d){
    mesaj("mesaj-contor", d.message, !d.result); if(d.valori){ puneTot(d, false); }
  }).catch(function(){ mesaj("mesaj-contor", "Receptorul nu răspunde.", true); });
});
$("contor-texte-zero").addEventListener("click", function(){
  mesaj("mesaj-contor-texte", "Se pune contorul la zero...");
  var q = new URLSearchParams(); q.set("ce", "texte");
  cerere("/api/translation-subtitles-zero", "POST", q).then(function(d){
    mesaj("mesaj-contor-texte", d.message, !d.result); if(d.valori){ puneTot(d, false); }
  }).catch(function(){ mesaj("mesaj-contor-texte", "Receptorul nu răspunde.", true); });
});
$("contor-epg-zero").addEventListener("click", function(){
  mesaj("mesaj-contor-epg", "Se pune contorul la zero...");
  var q = new URLSearchParams(); q.set("ce", "epg");
  cerere("/api/translation-subtitles-zero", "POST", q).then(function(d){
    mesaj("mesaj-contor-epg", d.message, !d.result); if(d.valori){ puneTot(d, false); }
  }).catch(function(){ mesaj("mesaj-contor-epg", "Receptorul nu răspunde.", true); });
});
function seVede(){ return document.visibilityState === "visible"; }
setInterval(function(){ if(ultim && seVede()){ improspateaza().catch(function(){}); } }, CONTOR_MS);
document.addEventListener("visibilitychange", function(){ if(ultim && seVede()){ improspateaza().catch(function(){}); } });
function citeste(){
  cerere("/api/translation-subtitles").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi setările."; return; }
    ultim = {};
    arata($("incarcare"), false); arata($("continut"), true);
    puneTot(d, true);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
citeste();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
		N_("HD Satelit fără cheie, ca rezervă"),
		N_("Salvează"),
		N_("Renunță"),
		N_("Toate reglajele"),
		N_("Setările și cheile se păstrează numai când apeși Salvează. Renunță anulează toate schimbările tale."),
		N_("Regiunea, adresa, modelul și cheile se salvează împreună cu celelalte setări."),
		N_("Traducerea subtitrărilor"),
		N_("Configurare pas cu pas (recunoaște cheia, caută serverul din casă)"),
		N_("Se citesc setările..."),
		N_("Traducerea"),
		N_("Traducerea automată"),
		N_("Serviciul"),
		N_("Adresa-șablon"),
		N_("Locurile: {text} textul de tradus, {sursa} limba subtitrării (sau auto când nu se știe), "
			"{tinta} limba traducerii (de exemplu ro). Începe cu https://; http:// merge numai pentru un "
			"server din rețeaua de acasă."),
		N_("Metoda"),
		N_("Felul corpului"),
		N_("Corpul cererii"),
		N_("La JSON pune locurile între ghilimele, de exemplu \"q\": \"{text}\". La formular, de exemplu "
			"q={text}&amp;target={tinta}."),
		N_("Numele antetului"),
		N_("Opțional, numai dacă serverul cere o cheie. Valoarea lui se pune mai jos, ca o cheie."),
		N_("Cheia API"),
		N_("Cheia e opțională: numai dacă serverul cere cheie."),
		N_("Valoarea antetului, de exemplu Bearer, un spațiu și cheia ta; pleacă numai dacă ai scris numele "
			"antetului."),
		N_("Șterge cheia"),
		N_("Cheia se păstrează pe receptor, criptată; se vede și după salvare."),
		N_("Adaugă încă o cheie"),
		N_("Felul răspunsului"),
		N_("Calea traducerii"),
		N_("Chei și numere (de la 0) despărțite prin punct, de exemplu translatedText sau "
			"data.translations.0.translatedText; * ia toate elementele, lipite în ordine (de exemplu 0.*.0)."),
		N_("Exemplu, un LibreTranslate al tău din casă: adresa http://192.168.1.50:5000/translate, metoda "
			"POST, corpul JSON {\"q\": \"{text}\", \"source\": \"{sursa}\", \"target\": \"{tinta}\", \"format\": \"text\"}, "
			"răspunsul JSON, calea translatedText. În acest exemplu, fiecare rând de subtitrare pleacă într-o cerere separată. "
			"Dacă proba nu merge, mesajul arată începutul răspunsului serverului."),
		N_("Regiunea"),
		N_("Regiunea resursei Translator, ca în portal (Overview › Location), de exemplu Germany West "
			"Central (germanywestcentral). Global dacă resursa e „Global”; altfel de exemplu westeurope. "
			"Dacă nu o știi, apasă „Probează traducerea”: receptorul o caută singur."),
		N_("Adresa serverului"),
		N_("Adresa serverului LibreTranslate, de exemplu http://192.168.1.50:5000"),
		N_("De exemplu http://192.168.1.50:11434 pentru Ollama sau http://192.168.1.50:1234 pentru LM "
			"Studio."),
		N_("Modelul"),
		N_("Numele modelului de pe server, de exemplu gemma3:4b sau qwen2.5:7b."),
		N_("ID-ul contului Cloudflare"),
		N_("32 de litere și cifre, din panoul Cloudflare, la Account ID."),
		N_("Servicii de rezervă"),
		N_("Când serviciul ales nu poate traduce (prea multe cereri, limita pe zi, cheie refuzată, fără "
			"răspuns), cererea trece singură la următorul din listă care are câmpurile completate; primul "
			"revine după ce îi trece așteptarea. Lista se face din servicii diferite."),
		N_("Nicio rezervă: la o eroare, traducerea așteaptă."),
		N_("Alte servicii gata de folosit, care nu sunt în lista rezervelor:"),
		N_("Adaugă un serviciu"),
		N_("Adaugă"),
		N_("Cheia, adresa sau modelul unei rezerve se pun alegând-o pe rând la „Serviciul” (sau din "
			"configurarea pas cu pas)."),
		N_("Cum se arată"),
		N_("Limba traducerii"),
		N_("Afișarea"),
		N_("Sub original, traducerea se scrie cu <span class=\"traducere-sub\">galben deschis</span>, ca s-o "
			"deosebești de original."),
		N_("Imaginea și traducerea"),
		N_("Ca textul și vocea să iasă odată cu imaginea, receptorul are nevoie de câteva secunde ca să asculte și să traducă. Cât timp traducerea sau dublajul sunt pornite, canalele care trebuie traduse pornesc cu o întârziere de până la 20 de secunde."),
		N_("Canalele în limba ta și cele cu subtitrare în limba ta pornesc imediat."),
		N_("E nevoie de un stick USB sau de un disc legat la receptor."),
		N_("Subtitrările live și din vorbire"),
		N_("„Propoziții întregi”: la subtitrările live și la cele din vorbire, textul vine întreg, odată cu vocea dublajului, la 10-15 secunde după vorbire. „Imediat”: bucăți scurte, pe măsură ce vin. Subtitrările obișnuite, de film, vin ca înainte."),
		N_("Traducerea care întârzie"),
		N_("Originalul nu apare înaintea traducerii: până vine ea, ecranul rămâne gol. „Se pune când vine”: "
			"traducerea se așteaptă. „Rămâne originalul”: după 2 secunde apare originalul și rămâne "
			"netradus. Un rând care nu se poate traduce (eroare, prea multe cereri) apare în original, cu "
			"„(netradus)” în față."),
		N_("Timpul de citire"),
		N_("Cât stă cel puțin pe ecran o subtitrare tradusă, după lungimea ei. Obișnuit: cam 17 semne pe "
			"secundă, între 1,5 și 7 secunde. Mai lung și Cel mai lung: mai mult timp pentru citit. "
			"Subtitrarea tradusă stă oricum cel puțin cât ar fi stat originalul, iar următoarea apare după "
			"ea."),
		N_("Și subtitrările DVB (imagini)"),
		N_("Alege explicit altă pistă pentru OCR și traducere"),
		N_("Subtitrările DVB sunt imagini: textul lor se citește întâi cu recunoașterea textului (OCR), "
			"apoi se traduce."),
		N_("Tradu bara de jos"),
		N_("Traduce titlurile emisiunii de acum și ale celei următoare de pe bara de jos, cu aceleași "
			"servicii și chei. Merge când traducerea subtitrărilor e pornită și folosește foarte puțin din "
			"cotă: fiecare titlu se cere o singură dată. INFO de pe bară arată textul original. Cu „Tradu "
			"EPG” pornită, bara se traduce oricum."),
		N_("Tradu EPG"),
		N_("Tradu titlurile din lista de canale"),
		N_("Cu „Tradu EPG” activată, se traduc titlurile emisiunilor în curs de pe canalele vizibile în listă. Traducerile consumă din cota serviciului."),
		N_("Traduce automat titlurile și descrierile emisiunilor care sunt pe ecran (bara de jos, a doua "
			"bară, ghidul, detaliile emisiunii, pagina Ghidul canalului) în limba traducerii, cu aceleași "
			"servicii și chei. Consumă din cota serviciului, de aceea din fabrică e oprită. Textul deja în "
			"limba ta nu se trimite, iar o traducere ținută minte nu se mai cere. În detaliile emisiunii, pe "
			"televizor, INFO arată textul original."),
		N_("Tradu teletextul"),
		N_("Traduce paginile de teletext pe care le deschizi (tasta TEXT) în limba traducerii, cu aceleași "
			"servicii și chei. Pagina apare întâi în original, apoi tradusă. În teletext, AUDIO arată "
			"originalul paginii, iar MENU are aceleași alegeri. Consumă din cota serviciului, de aceea din "
			"fabrică e oprită; un text tradus o dată nu se mai cere."),
		N_("Teletextul tradus"),
		N_("În pagină: rândurile traduse iau locul celor originale, în cele 40 de coloane ale paginii, cu "
			"aceleași culori; ce nu încape se taie cu „…”. Într-un panou: pagina originală, mai mică, în "
			"stânga, și traducerea întreagă în dreapta."),
		N_("Tradu HbbTV"),
		N_("Traduce textele văzute din aplicațiile HbbTV (tasta ROȘIE), ca „Traduce pagina” din browsere: "
			"numai textele de pe ecran, nu adresele, codul sau câmpurile de scris. Pagina apare întâi în "
			"original. Consumă din cota serviciului, de aceea din fabrică e oprită. Aplicațiile deschise pe "
			"https rămân deocamdată în original."),
		N_("Confidențialitate"),
		N_("Probează traducerea"),
		N_("Trimite o frază de probă serviciului ales și arată traducerea, cât a durat și ce serviciu a "
			"răspuns."),
		N_("Originalul"),
		N_("Timpul"),
		N_("Detalii"),
		N_("Instrucțiuni pas cu pas"),
		N_("Arată instrucțiunile pentru"),
		N_("Instrucțiunile vin în curând."),
		N_("Ce s-a tradus"),
		N_("Treceri la alt serviciu"),
		N_("Ora"),
		N_("De unde"),
		N_("Pune contorul la zero"),
		N_("Ce s-a tradus din EPG"),
		N_("Pune contorul ghidului la zero"),
		N_("Ce s-a tradus din teletext și HbbTV"),
		N_("Aceleași setări sunt pe televizor, în __DRUM_MENIU__."),
		N_("Authorization"),
		N_("lipește cheia aici"),
		N_("translatedText"),
		N_("gemma3:4b"),
		# channels without translation
		N_("Traducerea pe canalul de acum"),
		N_("Nu: pe canalul acesta subtitrările nu se mai traduc și nu mai pornesc singure pentru traducere."),
		N_("Canalele fără traducere"),
	),
	"js": (
		N_("Reglajele uzuale"),
		N_("Reglaje ascunse diferite de fabrică:"),
		N_("Schimbări nesalvate."),
		N_("Cheie introdusă local, nesalvată (Salvează)"),
		N_("Cheie nouă"),
		N_("Setările salvate:"),
		N_("Schimbările au fost anulate."),
		N_("Pornită"),
		N_("Oprită"),
		N_("Da"),
		N_("Nu"),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Implicit"),
		N_("Valoarea antetului"),
		N_("Cheia API"),
		N_("de exemplu Bearer și cheia"),
		N_("lipește cheia aici"),
		N_("Cheie pusă"),
		N_("Fără cheie"),
		N_("Șterge"),
		N_("Tradu bara de jos"),
		N_("Ce s-a tradus din teletext și HbbTV"),
		N_("Tradu teletextul"),
		N_("Tradu HbbTV"),
		N_("pornită"),
		N_("pornită, dar serviciul nu e completat"),
		N_("oprită"),
		N_("Texte traduse"),
		N_("semne trimise (din cota serviciului),"),
		N_("cereri"),
		N_("Deja în limba ta (netrimise)"),
		N_("Traduceri ținute minte"),
		N_("(și pe stick sau disc)"),
		N_("(numai până la repornire)"),
		N_("Ultima eroare"),
		N_("Tradu EPG"),
		N_("Semne trimise (din cota serviciului)"),
		N_("Cereri"),
		N_("Sărite (nu mai erau pe ecran)"),
		N_("Pe rezervă"),
		N_("Timpul mediu"),
		N_("Nicio eroare."),
		N_("Ultima eroare, la"),
		N_("Numărate de la ora"),
		N_("se traduce prin „Tradu EPG”"),
		N_("pornită, dar traducerea automată e oprită"),
		N_("Serviciul principal"),
		N_("Sus"),
		N_("Jos"),
		N_("Scoate"),
		N_("Alte servicii gata de folosit, care nu sunt în lista rezervelor:"),
		N_("Fă-l principal"),
		N_("Cât e gratuit:"),
		N_("La depășire:"),
		N_("Pagina oficială:"),
		N_("Eroarea"),
		N_("Traducerea"),
		N_("Se traduce..."),
		N_("Pagini"),
		N_("Din memorie"),
		N_("La timp, în așteptare"),
		N_("Traduse după afișare"),
		N_("Sărite"),
		N_("Lucrează acum"),
		N_("niciun serviciu (pauză)"),
		N_("Rânduri de la"),
		N_("Cel mai lung"),
		N_("Traducerea stă în pauză după erori încă"),
		N_("Se salvează..."),
		N_("Cheia și setările sunt salvate pe receptor."),
		N_("Setările sunt salvate pe receptor."),
		N_("Receptorul nu răspunde."),
		N_("Serviciul nu a răspuns în"),
		N_("secunde."),
		N_("Ștergi cheia acestui serviciu de pe receptor?"),
		N_("Se trimite proba..."),
		N_("Se pune contorul la zero..."),
		N_("Receptorul nu a putut citi setările."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		# 0.7.4 (h2 batch of translations): template texts missing from the list
		N_("Toate reglajele"),
		N_(". Cheie introdusă local, nesalvată (Salvează)"),
		N_("Nu s-a schimbat nimic."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
