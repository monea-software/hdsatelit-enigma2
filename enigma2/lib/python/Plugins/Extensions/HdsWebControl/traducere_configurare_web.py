# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# traducere_configurare_web.py: "Subtitle translation: step-by-step configuration" in the web interface (HdsWebControl).
# The phone arrives here from the QR code on the TV translation screen (the code has the simple page address, no
# token); the page works the same from a PC. Steps: choose service, create key on official page (opened in a new tab),
# paste key, and the receiver tests it on the spot; upon success, it saves it, starts translation, and shows
# confirmation on the TV. For the home server (LibreTranslate, Ollama), the receiver searches the home network.
#
# SINGLE LOGIC: key recognition, address normalization, model selection, test, save, and search are in
# Components/HdsConfigurareTraducere.py (C); settings, keys, service names, and instructions in
# Components/HdsTraducereSubtitrari.py (T). This file verifies arguments, starts tasks, and shows status.
# "Own address" is not configured here (page /translation-subtitles, all settings).
#
# KEY: received ONLY from a POST request body; written in the address (which remains in browser history and
# logs) it is rejected and starts nothing. Twisted mixes arguments from the address with those from the body in
# request.args, so the address is read separately from request.uri. Responses never contain a key: module C status
# is keyless, key name fields are removed, and any text containing a saved key or the key received in the request
# is replaced before sending.
#
# Routes (all via HdsJsonResource common gateway: local network, then ?token= or associated browser
# cookie; any change requires cookie, POST, same origin and panel CSRF header):
#   GET /api/translation-configuration status: current selection, configuration job (step, trial, model,
#                                             error and action), network search, instructions, Azure regions POST
#   /api/translation-configuration-key body: key, service (auto or code), region, fara_proba (0 / 1),
#                                             account (Cloudflare account ID, 32 hex chars; empty = from
#                                             settings) or just action=groq_mytranslator for saved Groq
#   key POST /api/translation-configuration-server service (libre / openai), address, model (empty = receiver
#   chooses) POST /api/translation-configuration-model model: change current service model and retry
#   POST /api/translation-configuration-search search home network servers GET
#   /translation-configuration page Copy to
# MyTranslator responds only with result and message. Other routes also include status.
#
# MAIN SERVICE: a key pasted for a service other than the main one enters reserves when the main one is running (C,
# configurare.rezerva): the result says translation remains on the main one and has the "Make main" button. When other
# services are ready (acum.gata, from T.serviciiGata), "Now on receiver" says which is the main one and shows each
# with "Make main". The button sends principal=<code > to POST /api/translation-subtitles-set (page with all
# settings, T.punePrincipal: new main exits reserves, former enters first; saved on the spot), then the page re-reads
# its status. WHERE IT WORKS:
# service names in Now on receiver, in reserves, and in ready ones have (on internet or local) in parentheses
# (based on the address provided, T.numeCuLoc); 1 step buttons receive the same from 'locations' status.
#
# PAGE: everything coming from the receiver is placed only with textContent; external links only https, in a new tab,
# with rel="noopener noreferrer". While a task is running, the page requests status at URMARIRE_MS, at most
# URMARIRE_MAX_S (or URMARIRE_MODEL_S from startup, if a step said the model is loading on the computer; search
# at most CAUTARE_MAX_S).
# Translation test is written in the TV translation color (#fff3b0, lib/gui/esubtitle.cpp).
#
# THREAD: render_GET / render_POST runs on thread enigma2; calls are short, tasks run on their own threads (in
# C). The file imports nothing on load: PC tests provide their modules (T and C).


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text

CHEIE_MIN_ASCUNS = 6      # shorter text is not searched in responses (would spoil common texts)
URMARIRE_MS = 1000
PRAG_LENT_MS = 1000       # slower test: "too slow for timely subtitles" warning, and without "slow"
URMARIRE_MAX_S = 30
URMARIRE_MODEL_S = 90     # "Loading model on computer..." can take up to a minute
CAUTARE_MAX_S = 25        # module stops itself after at most 15 s

SERVERE = ("libre", "openai")
# button order in step 1 ("house" = home server, "auto" = "I already have a key")
ORDINE = ("azure", "gemini", "casa", "auto", "deepl", "groq", "nvidia", "cloudflare", "google")
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use with _t."""
	return text


# labels under service names, when T.LABELS (service -> text) is missing or service doesn't have it
ETICHETE_PAGINA = {
	"azure": N_("Recomandat pentru subtitrări zilnice"),
	"gemini": N_("Cel mai simplu de pornit, fără card; se poate opri dacă te uiți mult"),
	"casa": N_("Fără limită, mai lent pe calculatoarele obișnuite"),
	"nvidia": N_("Cont gratuit cu limită de cereri"),
	"groq": N_("Pentru utilizare ocazională, ca rezervă"),
	"cloudflare": N_("Gratuit; ajunge pentru câteva filme pe zi"),
}
ASCUNSE = ("propriu",)    # not configured here
CAMPURI_CHEIE = ("cheie", "chei", "api_key", "key", "antet_valoare")

# short steps next to "Open key page" button (all steps come from T.instructions)
PASI_SCURTI = {
	"gemini": (
		N_("Pe pagina deschisă intră cu contul tău Google; prima dată accepți termenii."),
		N_("Apasă „Create API key” și copiază cheia."),
		N_("Nu adăuga card la proiect: așa rămâi pe gratuit."),
	),
	"azure": (
		N_("Intră cu contul Microsoft. Abonamentul Azure gratuit cere un card, numai pentru verificare."),
		N_("Pe pagina deschisă: „Resource group”, „Create new”; „Region” Global; un nume; „Pricing tier” Free F0; apoi "
		"„Review + create” și „Create”."),
		N_("La resursă deschide „Keys and Endpoint” și copiază „KEY 1”."),
		N_("După 30 de zile Microsoft cere trecerea abonamentului pe „Pay as you go”: fă-o; cât rămâi pe Free F0 nu se "
		"plătește nimic."),
	),
	"deepl": (
		N_("Pe pagina deschisă intră în contul tău DeepL (sau fă unul) și completează numele și adresa: așa adaugi "
			"planul gratuit „Developer”, fără de care contul n-are chei."),
		N_("Confirmă emailul, apasă „Start building for free” și copiază cheia de la „Get API key”. "
			"Mai târziu o găsești la „Cheile tale DeepL”, mai jos."),
	),
	"groq": (
		N_("Pe pagina deschisă intră cu emailul sau cu contul tău Google."),
		N_("Apasă „Create API Key”, scrie un nume și copiază cheia (începe cu gsk_); Groq o arată o singură dată."),
		N_("Nu adăuga card la cont, ca să rămâi pe planul gratuit."),
	),
	"cloudflare": (
		N_("Pe pagina deschisă intră în contul Cloudflare (sau fă unul gratuit): se deschide pagina "
			"„Workers AI”. Apasă „Use REST API”."),
		N_("Apasă „Create a Workers AI API Token”, apoi „Create API Token” și „Copy API Token”; copiază și "
			"„Account ID”, de la „Get Account ID”."),
		N_("Nu trece contul pe planul plătit („Workers Paid”), ca să rămâi pe gratuit."),
	),
	"google": (
		N_("Pe pagina deschisă alege proiectul tău (cu facturarea pornită) și pornește „Cloud Translation API”, dacă "
			"nu "
		"e pornit."),
		N_("Apasă „Create credentials”, „API key” și copiază cheia."),
		N_("Ca să nu plătești, coboară cota pe zi a „Cloud Translation API” (vezi toți pașii, mai jos)."),
	),
}


def _tr(T=None):
	"""Components.HdsTraducereSubtitrari (or module provided by tests)"""
	if T is not None:
		return T
	from Components import HdsTraducereSubtitrari
	return HdsTraducereSubtitrari


def _cf(C=None):
	"""Components.HdsConfigurareTraducere (or the module provided by probes), loaded on first request"""
	if C is not None:
		return C
	from Components import HdsConfigurareTraducere
	return HdsConfigurareTraducere


def textBun(v):
	"""RULE 0, WEB8: any length and any character, except NULL and line endings
	(CR, LF), which would break the line in the settings file."""
	return not any(c in "\x00\r\n" for c in v)


def regiuneBuna(v):
	"""Azure resource region: letters, numbers, hyphens (e.g., westeurope)"""
	return 0 < len(v) and all((c.isalnum() and ord(c) < 128) or c in "-_" for c in v)


def contBun(v):
	"""Cloudflare account ID: 32 hex characters (from Account ID)"""
	return len(v) == 32 and all(c in "0123456789abcdef" for c in v)


def doarHttps(adresa):
	"""address if https, without spaces, quotes, and control characters; otherwise "" """
	if not isinstance(adresa, str) or not adresa.startswith("https://"):
		return ""
	if any(ord(c) <= 32 or 127 <= ord(c) < 160 or c in "\"'<>\\`" for c in adresa):
		return ""
	return adresa


def _secunde(ms):
	try:
		return ("%.2f s" % (float(ms) / 1000.0)).replace(".", ",")
	except (TypeError, ValueError):
		return None


def _instructiuni(T, serviciu):
	try:
		return dict(T.instructiuni(serviciu) or {})
	except Exception:
		return {}


def serviciiCuCheie(T):
	"""what the key route can receive: auto (receiver recognizes the service) and services that require a key"""
	return ["auto"] + [c for c in T.SERVICII if c not in ASCUNSE and "cheie" in T.CERE.get(c, ())]


def _nume(T, cod, s=None):
	"""name of the service it works with, in parentheses: (on internet) or (local), after the provided address (T.numeCuLoc)"""
	try:
		return T.numeCuLoc(cod, s) if hasattr(T, "numeCuLoc") else T.numeServiciu(cod)
	except Exception:
		return T.numeServiciu(cod)


def servicii(T):
	"""For step 2: name (title Key for ...), key page (https only), short steps, and all
	instructions for each service."""
	rez = {}
	for c in T.SERVICII:
		if c in ASCUNSE:
			continue
		d = _instructiuni(T, c)
		rez[c] = {
			"nume": T.numeServiciu(c),
			"cere_cheie": "cheie" in T.CERE.get(c, ()),
			"pagina_cheie": doarHttps(d.get("pagina_cheie", "")),
			"pasi_scurti": list(d.get("pasi") or []) if c == "nvidia" else [_t(p) for p in PASI_SCURTI.get(c, ())],
			"titlu": d.get("titlu") or "",
			"avertisment": d.get("avertisment") or "",
			"pasi": list(d.get("pasi") or []),
			"cota": d.get("cota") or "",
			"depasire": d.get("depasire") or "",
			"sursa": doarHttps(d.get("sursa", "")),
			"legaturi": [{"text": l.get("text") or "", "url": doarHttps(l.get("url", ""))}
				for l in d.get("legaturi") or () if doarHttps(l.get("url", ""))],
		}
	return rez


def _valoare(s, camp):
	try:
		return getattr(s, camp).value or ""
	except AttributeError:
		return ""


def _rezerve(T, s, principal):
	"""config.hds_traducere.reserves (ordered list of backup services, codes separated by comma, created in the page with
	all settings): None when the setting does not exist; otherwise [{"code", "name"}] in order, without unknown
	codes, without the main service, and without duplicates"""
	try:
		element = s.rezerve          # ConfigSubsection returns KeyError (not AttributeError) for a missing setting
	except (KeyError, AttributeError):
		return None
	rez = []
	for cod in str(getattr(element, "value", "") or "").split(","):
		cod = cod.strip()
		if cod in T.SERVICII and cod != principal and cod not in [r["cod"] for r in rez]:
			rez.append({"cod": cod, "nume": _nume(T, cod, s)})
	return rez


def acum(T):
	"""What is currently set on the receiver: service (main), if it has a key, if translation is on, last probe,
	reserves, and services ready to become main (ready: [{"code", "name"}], T.serviciiGata)."""
	s = T.initConfig()
	serv = s.serviciu.value
	chei = dict(T.chei().stare())
	try:
		cfg = T.configuratia(s)
		# with advice about ready-made subtitles, as in /translation-subtitles (SBR, lordjedy, TODO 15.11 06:40)
		lipsa = T.textCeLipsesteCuSfat(cfg, s) if hasattr(T, "textCeLipsesteCuSfat") else T.textCeLipseste(cfg)
	except Exception:
		cfg, lipsa = None, ""
	try:
		fel_cheie, text_cheie = T.stareCheie(cfg) if cfg is not None and hasattr(T, "stareCheie") else ("", "")
	except Exception:
		fel_cheie, text_cheie = "", ""
	try:
		din_nou = T.textCheiDinNou() if hasattr(T, "textCheiDinNou") else ""
	except Exception:
		din_nou = ""
	proba = None
	try:
		p = T.instanta().ultima_proba
	except Exception:
		p = None
	if p:
		proba = dict((k, v) for k, v in p.items() if k != "laRezultat")
		proba["timp"] = _secunde(proba.get("ms")) if proba.get("ms") is not None else None
	gata = []
	try:
		if hasattr(T, "serviciiGata"):
			gata = [{"cod": c, "nume": _nume(T, c, s)} for c in T.serviciiGata(s)]
	except Exception:
		gata = []
	return {
		"serviciu": serv,
		"serviciu_nume": _nume(T, serv, s),
		"pornit": bool(s.pornit.value),
		"cere_cheie": "cheie" in T.CERE.get(serv, ()),
		"cheie_pusa": bool(chei.get(serv)),
		"cheie": (T.chei().citeste() or {}).get(serv, ""),
		"mytranslator": callable(getattr(T, "campGroqMyTranslator", None)) and T.campGroqMyTranslator() is not None,
		"cheie_oprita_text": text_cheie if fel_cheie == "oprita" else "",
		"chei": chei,
		"adresa": {"libre": _valoare(s, "adresa_libre"), "openai": _valoare(s, "adresa_openai")}.get(serv, ""),
		"model": {"gemini": _valoare(s, "model_gemini"), "openai": _valoare(s, "model_openai"),
			"nvidia": _valoare(s, "model_nvidia"), "groq": _valoare(s, "model_groq"),
			"cloudflare": _valoare(s, "model_cloudflare")}.get(serv, ""),
		# Cloudflare account ID (not secret: it is in the request address); the key step proposes it
		"cont_cloudflare": _valoare(s, "cont_cloudflare"),
		"lipsa_text": lipsa,
		"chei_din_nou": din_nou,
		"proba": proba,
		"rezerve": _rezerve(T, s, serv),
		"gata": gata,
		"diagnostic": T.diagnosticPornire(s=s) if hasattr(T, "diagnosticPornire") else {},
	}


TEXT_AUTOMAT = N_("Automat (receptorul încearcă singur Global și regiunile uzuale)")


def numeRegiuni(T):
	"""{code: name from portal} from T.REGIUNI_AZURE (code, name pairs), when it exists"""
	rez = {}
	for r in getattr(T, "REGIUNI_AZURE", None) or ():
		if isinstance(r, (list, tuple)) and len(r) > 1:
			rez[str(r[0])] = str(r[1])
	return rez


def _regiuni(lista, nume=None):
	"""[[code, text]]: "" = Automatic (first); others "Portal name (code)\""""
	nume = nume or {}
	rez = []
	for r in lista or ():
		if isinstance(r, (list, tuple)) and r:
			cod, n = str(r[0]), str(r[1] if len(r) > 1 else "")
		else:
			cod, n = str(r), ""
		n = n or nume.get(cod, "")
		if any(cod == x[0] for x in rez):
			continue
		if not cod:
			text = _t(TEXT_AUTOMAT)
		elif n and n != cod:
			text = "%s (%s)" % (n, cod)
		else:
			text = cod
		rez.append([cod, text])
	return rez


def regiuniAzure(T, C):
	"""list of regions for step 2: from T.REGIUNI_AZURE (pairs), otherwise from C.REGIUNI_AZURE; Automatic first"""
	sursa = getattr(T, "REGIUNI_AZURE", None) or getattr(C, "REGIUNI_AZURE", None) or [""]
	rez = _regiuni(sursa, numeRegiuni(T))
	rez = [r for r in rez if r[0]]
	return [["", _t(TEXT_AUTOMAT)]] + rez


def _faraCampuriCheie(o):
	return o


def _stareModul(obiect, T):
	d = _faraCampuriCheie(dict(obiect.stare() or {}))
	if "regiuni" in d:
		d["regiuni"] = _regiuni(d["regiuni"], numeRegiuni(T))
	return d


def etichete(T):
	"""{code from ORDER: label}: from T.LABELS when it exists (key "home", or "libre" / "openai" for the home
	server), otherwise ETICHETE_PAGINA"""
	rez = dict((k, _t(v)) for k, v in ETICHETE_PAGINA.items())
	din_t = getattr(T, "ETICHETE", None)
	if not isinstance(din_t, dict):
		return rez
	for cod in ORDINE:
		for cheie in ((cod, "libre", "openai") if cod == "casa" else (cod,)):
			text = din_t.get(cheie)
			if isinstance(text, str) and text.strip() and textBun(text.strip()):
				try:
					rez[cod] = T._t(text.strip()) if hasattr(T, "_t") else text.strip()
				except Exception:
					rez[cod] = text.strip()
				break
	return rez


def locuri(T):
	"""{code from step 1: where it works}, placed by script in parentheses after the name on buttons: internet services
	on internet, home server locally (T.etichetaLoc, T.ETICHETE_LOC); {} with a module without them"""
	if not hasattr(T, "etichetaLoc"):
		return {}
	rez = {}
	for cod in ("azure", "gemini", "deepl", "groq", "nvidia", "cloudflare", "google"):
		try:
			rez[cod] = T.etichetaLoc(cod)
		except Exception:
			pass
	try:
		rez["casa"] = T._t(T.ETICHETE_LOC[T.LOC_CASA])
	except Exception:
		pass
	return rez


def _stareBruta(T, C):
	return {
		"result": True,
		"acum": acum(T),
		"servicii": servicii(T),
		"configurare": _stareModul(C.configurator(), T),
		"cautare": _stareModul(C.cautare(), T),
		"regiuni_azure": regiuniAzure(T, C),
		"etichete": etichete(T),
		"locuri": locuri(T),
	}


def ascundeCheile(d, T, primite=()):
	return d


def stare(T=None, C=None):
	"""For GET /api/translation-configuration (and the response of other routes, with "message")."""
	T = _tr(T)
	return ascundeCheile(_stareBruta(T, _cf(C)), T)


def _raspuns(T, C, rezultat, mesaj, primite=()):
	d = _stareBruta(T, C)
	d["result"] = bool(rezultat)
	d["message"] = mesaj if isinstance(mesaj, str) else str(mesaj or "")
	return ascundeCheile(d, T, primite)


def cheie(argumente, din_adresa, T=None, C=None):
	"""POST /api/translation-configuration-key. `din_adresa` = names of arguments written in the address. All checks are
	done BEFORE starting anything; messages do not repeat anything received."""
	T = _tr(T)
	if argumente.get("actiune") == "groq_mytranslator":
		ok, mesaj = T.folosesteGroqMyTranslator()
		return {"result": ok, "message": mesaj}
	C = _cf(C)
	valoare = argumente.get("cheie", "")
	curata = "".join(valoare.split())
	if not curata:
		return _raspuns(T, C, False, _t("Lipește întâi cheia."))
	serviciu = argumente.get("serviciu", "") or "auto"
	if serviciu not in serviciiCuCheie(T):
		return _raspuns(T, C, False, _t("Serviciu necunoscut. Nu s-a pornit nimic."), (valoare,))
	regiune = argumente.get("regiune", "").strip()
	if regiune and not regiuneBuna(regiune):
		return _raspuns(T, C, False, _t("Regiunea e greșită: litere, cifre și liniuțe, de exemplu westeurope. Nu s-a "
			"pornit nimic."), (valoare,))
	cont = argumente.get("cont", "").strip().lower()
	if cont and not contBun(cont):
		return _raspuns(T, C, False, _t("ID-ul contului Cloudflare are 32 de litere și cifre (de la „Account ID”). "
			"Cheia nu a plecat nicăieri."), (valoare,))
	fara_proba = argumente.get("fara_proba", "0") or "0"
	if fara_proba not in ("0", "1"):
		return _raspuns(T, C, False, _t("Valoare greșită pentru „fără probă” (0 sau 1). Nu s-a pornit nimic."),
			(valoare,))
	# cleaning (spaces, new lines, prefixes like "DeepL-Auth-Key ") is done by module C
	if cont:
		reusit, mesaj = C.configurator().porneste_cheie(valoare.strip(), serviciu=serviciu, regiune=regiune,
			fara_proba=fara_proba == "1", cont=cont)
	else:
		reusit, mesaj = C.configurator().porneste_cheie(valoare.strip(), serviciu=serviciu, regiune=regiune,
			fara_proba=fara_proba == "1")
	return _raspuns(T, C, reusit, mesaj, (valoare,))


def server(argumente, T=None, C=None):
	"""POST /api/translation-configuration-server: home server (LibreTranslate or compatible OpenAI / Ollama)."""
	T = _tr(T)
	C = _cf(C)
	serviciu = argumente.get("serviciu", "")
	if serviciu not in SERVERE:
		return _raspuns(T, C, False, _t("Felul serverului e necunoscut: LibreTranslate sau Ollama (compatibil OpenAI). "
			"Nu s-a pornit nimic."))
	adresa = argumente.get("adresa", "").strip()
	model = argumente.get("model", "").strip()
	if not adresa:
		return _raspuns(T, C, False, _t("Scrie adresa serverului, de exemplu 192.168.1.50."))
	if not textBun(adresa) or not textBun(model):
		return _raspuns(T, C, False, _t("Adresa sau modelul sunt prea lungi sau au caractere nepermise. Nu s-a pornit "
			"nimic."))
	normalizeaza = getattr(C, "normalizeazaAdresa", None)
	if normalizeaza is not None:
		adresa, eroare = normalizeaza(serviciu, adresa)
		if eroare or not adresa:
			return _raspuns(T, C, False, _t("%s Nu s-a pornit nimic.") % (eroare or _t("Adresa e greșită.")))
	reusit, mesaj = C.configurator().porneste_server(serviciu, adresa, model)
	return _raspuns(T, C, reusit, mesaj)


def model(argumente, T=None, C=None):
	"""POST /api/translation-configuration-model: another model for the currently chosen service, with probe."""
	T = _tr(T)
	C = _cf(C)
	nume = argumente.get("model", "").strip()
	if not nume:
		return _raspuns(T, C, False, _t("Alege un model."))
	if not textBun(nume):
		return _raspuns(T, C, False, _t("Numele modelului e prea lung sau are caractere nepermise. Nu s-a pornit "
			"nimic."))
	reusit, mesaj = C.configurator().porneste_model(nume)
	return _raspuns(T, C, reusit, mesaj)


def cauta(T=None, C=None):
	"""POST /api/translation-configuration-search: searching for servers on the home network."""
	T = _tr(T)
	C = _cf(C)
	reusit, mesaj = C.cautare().porneste()
	return _raspuns(T, C, reusit, mesaj)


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


def rute(baza, resource, T=None, C=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py; T and C are the
	modules provided by probes (default Components.HdsTraducereSubtitrari and Components.HdsConfigurareTraducere,
	loaded on first request)."""

	class StareResource(baza):
		"""GET /api/translation-configuration: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(T, C))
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

	class ServerResource(_Schimba):
		def fa(self, request):
			return server(argumente(request), T, C)

	class ModelResource(_Schimba):
		def fa(self, request):
			return model(argumente(request), T, C)

	class CautaResource(_Schimba):
		def fa(self, request):
			return cauta(T, C)

	class CheieResource(baza):
		"""POST /api/translation-configuration-key: POST only, key only from body; error does not repeat anything received."""
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, cheie(argumente(request), cheiDinAdresa(request), T, C))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor (%s).") % eroare.__class__.__name__, 500)

		def render_GET(self, request):
			return self._eroare(request, _t("Cheia se trimite numai cu POST, din pagină. Nu s-a salvat nimic."), 405)

	class PaginaResource(resource.Resource):
		"""GET /translation-configuration: page "Subtitle translation: step-by-step configuration"."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"translation-configuration": StareResource(),
		b"translation-configuration-key": CheieResource(),
		b"translation-configuration-server": ServerResource(),
		b"translation-configuration-model": ModelResource(),
		b"translation-configuration-search": CautaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /translation-subtitles: local network, then ?token= or the associated browser cookie; an unconnected
	browser receives the association page. The page changes something on the receiver, so with a cookie it receives the CSRF
	token."""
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
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("hds_traducere_subtitrari")).replace("__URMARIRE_MS__", str(URMARIRE_MS)).replace(
		"__URMARIRE_MAX_MS__", str(URMARIRE_MAX_S * 1000)).replace("__URMARIRE_MODEL_MS__",
		str(URMARIRE_MODEL_S * 1000)).replace("__CAUTARE_MAX_MS__", str(CAUTARE_MAX_S * 1000)).replace(
		"__PRAG_LENT_MS__", str(PRAG_LENT_MS))


# Everything coming from the receiver (messages, steps, addresses, models, translations) is placed only with textContent; an
# external link receives href only if the address starts with https://.
PAGINA = r"""<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Configurarea traducerii</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;overflow-wrap:anywhere;}
  h1{font-size:1.25rem;margin:0 0 6px;line-height:1.3;}
  h2{font-size:1.05rem;margin:0 0 10px;}
  h3{font-size:.98rem;margin:14px 0 6px;}
  p{line-height:1.45;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:14px 16px;margin:0 0 12px;}
  .alegeri{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;}
  .alegere{display:flex;flex-direction:column;align-items:flex-start;gap:4px;width:100%;min-width:0;min-height:76px;padding:12px 14px;border-radius:10px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;text-align:left;cursor:pointer;}
  .alegere strong{font-size:1.02rem;}
  .alegere .desc{color:var(--text-slab);font-size:.86rem;line-height:1.35;}
  .alegere.recomandat{border-color:#3d7a57;}
  .alegere.ales{border-color:var(--accent);box-shadow:inset 0 0 0 2px var(--accent);}
  .eticheta{color:#8fd19e;font-size:.84rem;font-style:normal;font-weight:600;line-height:1.35;}
  .eticheta.rec{display:inline-block;background:var(--accent);color:#fff;border-radius:6px;padding:1px 8px;font-size:.78rem;}
  button{min-height:44px;padding:10px 14px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;cursor:pointer;}
  button:disabled{opacity:.55;cursor:default;}
  .mare{display:flex;align-items:center;justify-content:center;width:100%;min-height:52px;margin:10px 0 0;padding:12px 16px;border-radius:10px;font-weight:600;font-size:1.02rem;text-align:center;text-decoration:none;}
  .principal{background:var(--accent);border:1px solid var(--accent);color:#fff;}
  a.mare{color:#fff;}
  input,select{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;min-width:0;}
  label{display:block;margin:12px 0 6px;}
  .cu-buton{display:flex;gap:8px;}
  .cu-buton input{flex:1 1 auto;}
  .cu-buton button{flex:0 0 auto;}
  .nota{color:var(--text-slab);font-size:.86rem;margin:8px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .bine{color:#8fd19e;font-weight:600;font-size:1.05rem;margin:0 0 8px;}
  .avertisment{color:#f0c674;background:rgba(240,198,116,.12);border:1px solid rgba(240,198,116,.45);border-radius:8px;padding:8px 10px;margin:10px 0 0;line-height:1.45;}
  .traducere-sub{color:#fff3b0;}
  .ascuns{display:none !important;}
  a.leg{display:inline-block;padding:12px 0;line-height:20px;margin:0 18px 0 0;}
  dl.valori{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:8px 0;font-size:.92rem;}
  dl.valori dt{color:var(--text-slab);}
  dl.valori dd{margin:0;min-width:0;}
  ol.pasi,ul.lista{margin:8px 0;padding:0 0 0 22px;line-height:1.5;}
  ol.pasi li,ul.lista li{margin:0 0 5px;}
  details{margin:10px 0 0;}
  summary{padding:11px 0;line-height:22px;cursor:pointer;color:#7fb8ff;}
  .gasit{border:1px solid var(--bordura);border-radius:10px;padding:10px 12px;margin:10px 0 0;background:#171b21;}
  .gasit p{margin:0 0 4px;}
  .lucru{color:#f0c674;}
  table.timpi{border-collapse:collapse;width:100%;font-size:.88rem;margin:6px 0 0;}
  table.timpi th,table.timpi td{text-align:left;padding:5px 6px;border-bottom:1px solid var(--bordura);}
  table.timpi th{color:var(--text-slab);font-weight:600;}
  footer{margin:6px 0 0;}
  @media (max-width:520px){ dl.valori.lung{grid-template-columns:1fr;gap:0;} dl.valori.lung dd{margin:0 0 6px;} }
</style>
</head>
<body>
<main>
<h1>Traducerea subtitrărilor: configurare pas cu pas</h1>
<p class="nota">Alegi serviciul, lipești cheia (sau alegi serverul din casă), iar receptorul o probează pe loc.</p>
<p class="mesaj" id="incarcare">Se citește starea...</p>
<p class="mesaj eroare ascuns" id="mesaj-conexiune" role="status"></p>
<div id="continut" class="ascuns">
  <section class="card" id="card-acum">
    <h2>Acum pe receptor</h2>
    <dl class="valori" id="acum-valori"></dl>
    <p class="avertisment ascuns" id="acum-din-nou"></p>
    <p class="nota ascuns" id="acum-lipsa"></p>
    <dl class="valori lung ascuns" id="acum-proba">
      <dt>Originalul</dt><dd id="acum-proba-original"></dd>
      <dt id="acum-proba-eticheta">Traducerea</dt><dd id="acum-proba-traducere"></dd>
    </dl>
    <div class="ascuns" id="acum-principal-bloc">
      <p id="acum-principal"></p>
      <div id="acum-alte"></div>
    </div>
    <p class="mesaj ascuns" id="mesaj-principal"></p>
    <div class="ascuns" id="plugin-groq">
      <p class="nota">Înlocuiește cheia din MyTranslator cu prima cheie Groq salvată pe receptor.</p>
      <button type="button" class="mare" id="cheie-plugin">Folosește cheia și în pluginurile instalate</button>
      <p class="mesaj" id="mesaj-plugin" role="status"></p>
    </div>
  </section>
  <section class="card" id="card-serviciu">
    <h2>1. Alege serviciul</h2>
    <div class="alegeri" id="alegeri">
      <button type="button" class="alegere recomandat" id="alege-azure" aria-pressed="false"><strong>Azure Translator</strong><em class="eticheta rec" id="eticheta-azure">Recomandat pentru subtitrări zilnice</em><span class="desc">2 milioane de caractere pe lună, gratuit (planul Free F0). Cardul se cere la înscriere numai pentru verificare; pe F0 nu se plătește nimic. După 30 de zile contul trece pe „Pay as you go”, fără cost cât rămâi pe F0.</span></button>
      <button type="button" class="alegere" id="alege-gemini" aria-pressed="false"><strong>Gemini</strong><em class="eticheta" id="eticheta-gemini">Cel mai simplu de pornit, fără card; se poate opri dacă te uiți mult</em><span class="desc">Cheia o faci cu contul tău Google. La subtitrări continue poate da „prea multe cereri”.</span></button>
      <button type="button" class="alegere" id="alege-casa" aria-pressed="false"><strong>Serverul din casa ta</strong><em class="eticheta" id="eticheta-casa">Fără limită, mai lent pe calculatoarele obișnuite</em><span class="desc">LibreTranslate sau Ollama pe un calculator din casă. Nimic nu iese din casă.</span></button>
      <button type="button" class="alegere" id="alege-auto" aria-pressed="false"><strong>Am deja o cheie</strong><span class="desc">O lipești, iar receptorul recunoaște singur serviciul.</span></button>
      <button type="button" class="alegere" id="alege-deepl" aria-pressed="false"><strong>DeepL API</strong><span class="desc">Plan gratuit Developer: 1.000.000 de caractere, o singură dată.</span></button>
      <button type="button" class="alegere" id="alege-groq" aria-pressed="false"><strong>Groq</strong><em class="eticheta" id="eticheta-groq">Pentru utilizare ocazională, ca rezervă</em><span class="desc">La subtitrări, limita gratuită se poate atinge în câteva minute.</span></button>
      <button type="button" class="alegere" id="alege-nvidia" aria-pressed="false"><strong>NVIDIA</strong><em class="eticheta" id="eticheta-nvidia"></em></button>
      <button type="button" class="alegere" id="alege-cloudflare" aria-pressed="false"><strong>Cloudflare Workers</strong><em class="eticheta" id="eticheta-cloudflare">Gratuit; ajunge pentru câteva filme pe zi</em><span class="desc">Din panoul Cloudflare iei un jeton și ID-ul contului.</span></button>
      <button type="button" class="alegere" id="alege-google" aria-pressed="false"><strong>Google Cloud Translation</strong><span class="desc">Cere card; peste cota gratuită plătești automat.</span></button>
    </div>
    <p class="nota" id="nota-volum">Pentru subtitrări multe (filme întregi, zilnic) e recomandat Azure Translator, planul Free F0: 2 milioane de caractere pe lună; cardul se cere numai la înscriere, iar pe F0 nu se plătește nimic. Gemini e gratuit pentru folosire ocazională, dar la subtitrări continue poate da „prea multe cereri” după câteva minute.</p>
    <p class="nota">„Adresă proprie” (alt serviciu, cu adresa lui) și toate celelalte setări sunt pe pagina cu toate setările:</p>
    <p><a class="leg" href="/translation-subtitles">Toate setările traducerii</a></p>
  </section>
  <section class="card ascuns" id="card-cheie">
    <h2 id="cheie-titlu">2. Cheia</h2>
    <p class="avertisment ascuns" id="cheie-avertisment"></p>
    <div id="cheie-pagina-bloc">
      <a class="mare principal ascuns" id="cheie-pagina" target="_blank" rel="noopener noreferrer">Deschide pagina cheii</a>
      <ol class="pasi" id="cheie-pasi"></ol>
      <ul class="legaturi ascuns" id="cheie-legaturi"></ul>
      <p>Apoi întoarce-te aici și lipește cheia.</p>
      <details id="cheie-toti"><summary>Toți pașii și cât e gratuit</summary>
        <ol class="pasi" id="cheie-toti-pasi"></ol>
        <p class="nota ascuns" id="cheie-cota"></p>
        <p class="nota ascuns" id="cheie-depasire"></p>
      </details>
    </div>
    <p class="ascuns" id="cheie-auto-nota">Lipește cheia. Receptorul recunoaște serviciul și probează cheia.</p>
    <label for="cheie">Lipește cheia</label>
    <input type="text" id="cheie" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="2048" placeholder="lipește cheia aici">
    <div class="ascuns" id="regiune-bloc">
      <label for="alege-regiune">Regiunea resursei Azure</label>
      <select id="alege-regiune"></select>
      <p class="nota">Regiunea o găsești în portal, la resursa Translator: Overview › Location. Dacă nu știi, lasă „Automat”.</p>
    </div>
    <div class="ascuns" id="cont-bloc">
      <label for="cont-cloudflare">ID-ul contului Cloudflare</label>
      <input type="text" id="cont-cloudflare" maxlength="32" autocomplete="off" autocapitalize="off" spellcheck="false">
      <p class="nota">32 de litere și cifre, din panoul Cloudflare, la Account ID.</p>
    </div>
    <button type="button" class="mare principal" id="cheie-trimite">Verifică și salvează</button>
    <p class="nota">Cheia pleacă numai spre receptor, se păstrează criptată și se vede și după salvare.</p>
    <p class="mesaj" id="mesaj-cheie"></p>
  </section>
  <section class="card ascuns" id="card-casa">
    <h2>2. Serverul din casa ta</h2>
    <p class="nota">Pe un calculator din casă rulează LibreTranslate sau Ollama. Receptorul îl caută în rețeaua de acasă, alege singur modelul și face proba.</p>
    <button type="button" class="mare principal" id="cauta">Caută în rețeaua de acasă</button>
    <p class="mesaj" id="cauta-progres"></p>
    <div id="gasite"></div>
    <div class="ascuns" id="negasit">
      <p id="negasit-titlu">Nu am găsit niciun server în rețea.</p>
      <div id="ajutor"></div>
      <p><a class="leg ascuns" id="instalare-ollama" target="_blank" rel="noopener noreferrer">Instalarea Ollama (pagina oficială)</a><a class="leg ascuns" id="instalare-libre" target="_blank" rel="noopener noreferrer">Instalarea LibreTranslate (pagina oficială)</a></p>
    </div>
    <p class="mesaj" id="mesaj-casa"></p>
    <details id="manual"><summary>Scriu eu adresa (pentru cine vrea)</summary>
      <label for="server-fel">Felul serverului</label>
      <select id="server-fel"><option value="openai">Ollama sau alt server compatibil OpenAI</option><option value="libre">LibreTranslate</option></select>
      <label for="server-adresa">Adresa calculatorului</label>
      <input type="text" id="server-adresa" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="192.168.1.50">
      <p class="nota">Ajunge adresa IP; portul îl pune receptorul (11434 la Ollama, 5000 la LibreTranslate).</p>
      <label for="server-model">Modelul (numai la Ollama; gol = îl alege receptorul)</label>
      <input type="text" id="server-model" autocomplete="off" autocapitalize="off" spellcheck="false">
      <button type="button" class="mare" id="server-trimite">Folosește adresa</button>
    </details>
  </section>
  <section class="card ascuns" id="card-rezultat">
    <h2>3. Proba</h2>
    <div class="ascuns" id="rez-lucru">
      <p class="lucru" id="rez-pas"></p>
      <p class="nota" id="rez-rabdare">Proba durează de obicei câteva secunde.</p>
    </div>
    <div class="ascuns" id="rez-ok">
      <p class="bine" id="rez-titlu">Gata. Cheia merge.</p>
      <div class="ascuns" id="rez-rezerva-bloc">
        <p id="rez-rezerva"></p>
        <button type="button" class="mare principal ascuns" id="rez-fa-principal">Fă-l principal</button>
      </div>
      <div class="avertisment ascuns" id="rez-lent-bloc">
        <p id="rez-lent"></p>
        <button type="button" class="mare principal" id="lent-gemini">Folosește Gemini (gratuit, fără card)</button>
        <button type="button" class="mare" id="lent-model">Alege un model mai mic</button>
      </div>
      <dl class="valori lung">
        <dt id="rez-original-et">Originalul</dt><dd id="rez-original"></dd>
        <dt id="rez-traducere-et">Traducerea</dt><dd class="traducere-sub" id="rez-traducere"></dd>
        <dt>Serviciul</dt><dd id="rez-serviciu"></dd>
        <dt id="rez-model-et">Modelul</dt><dd id="rez-model"></dd>
        <dt id="rez-timp-et">Timpul</dt><dd id="rez-timp"></dd>
      </dl>
      <div class="ascuns" id="rez-incercate"><h3>Modelele încercate</h3><table class="timpi"><thead><tr><th>Modelul</th><th>Timpul</th></tr></thead><tbody id="rez-incercate-rand"></tbody></table></div>
      <div class="ascuns" id="rez-modele-bloc">
        <label for="rez-modele">Alt model</label>
        <select id="rez-modele"></select>
        <button type="button" class="mare" id="rez-model-trimite">Folosește modelul ales</button>
      </div>
      <p class="ascuns" id="rez-pornit">Traducerea e pornită; pe televizor a apărut confirmarea.</p>
      <p class="nota ascuns" id="rez-gemini">Gemini e gratuit pentru folosire ocazională, dar la subtitrări continue poate da „prea multe cereri” după câteva minute. Pentru subtitrări multe (filme întregi, zilnic) e recomandat Azure Translator, planul Free F0 (2 milioane de caractere pe lună, fără plată).</p>
      <div class="ascuns" id="rez-rezerve-bloc">
        <p class="nota">Dacă serviciul cade (cota terminată, prea multe cereri), receptorul trece singur la următorul din lista rezervelor.</p>
        <p id="rez-rezerve"></p>
        <p><a class="leg" href="/translation-subtitles">Lista rezervelor, în toate setările</a></p>
      </div>
      <p class="nota ascuns" id="rez-mesaj-ok"></p>
    </div>
    <div class="ascuns" id="rez-eroare">
      <p class="eroare" id="rez-mesaj"></p>
      <p id="rez-ce-faci"></p>
    </div>
    <div class="ascuns" id="rez-regiune">
      <p id="rez-regiune-mesaj"></p>
      <label for="rez-regiuni">Regiunea resursei</label>
      <select id="rez-regiuni"></select>
      <p class="nota">Regiunea o găsești în portal, la resursa Translator: Overview › Location.</p>
    </div>
    <details class="ascuns" id="rez-detalii"><summary>Detalii</summary><p class="nota" id="rez-detalii-text"></p></details>
    <div class="ascuns" id="din-nou">
      <p class="nota">Din siguranță, receptorul nu păstrează cheia până nu merge: lipește-o din nou.</p>
      <label for="cheie-din-nou">Lipește din nou cheia</label>
      <input type="text" id="cheie-din-nou" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="2048" placeholder="lipește cheia aici">
      <button type="button" class="mare principal ascuns" id="regiune-reincearca">Încearcă din nou cu regiunea aleasă</button>
      <button type="button" class="mare ascuns" id="fara-proba">Salvează cheia fără probă</button>
      <p class="nota ascuns" id="fara-proba-nota">Dacă știi că cheia e bună și receptorul nu ajunge acum la serviciu, o poți salva fără probă.</p>
    </div>
    <p class="mesaj" id="mesaj-rezultat"></p>
  </section>
  <footer>
    <p><a class="leg" href="/translation-subtitles">Toate setările traducerii</a><a class="leg" href="/">Panoul receptorului</a></p>
    <p class="nota">Aceleași setări sunt pe televizor, în __DRUM_MENIU__.</p>
  </footer>
</div>
</main>
<script>
var CFG = __CONFIG__;
var URMARIRE_MS = __URMARIRE_MS__, URMARIRE_MAX_MS = __URMARIRE_MAX_MS__, URMARIRE_MODEL_MS = __URMARIRE_MODEL_MS__, CAUTARE_MAX_MS = __CAUTARE_MAX_MS__;
var PRAG_LENT_MS = __PRAG_LENT_MS__;
var ALEGERI = ["azure", "gemini", "casa", "auto", "deepl", "groq", "nvidia", "cloudflare", "google"];
var CU_CHEIE = {gemini: 1, auto: 1, azure: 1, deepl: 1, google: 1, groq: 1, nvidia: 1, cloudflare: 1};
var FEL_SERVER = {ollama: "openai", libre: "libre"};
var NUME_FEL = {ollama: "Ollama", libre: "LibreTranslate"};
var AJUTOR_PROVIZORIU = [
  "Calculatorul trebuie să fie pornit, cu Ollama, LM Studio sau LibreTranslate pornit.",
  "Ollama răspunde implicit numai pe calculatorul lui. În aplicația Ollama (Windows sau Mac) pornește în setări expunerea în rețea, sau pune variabila OLLAMA_HOST cu valoarea 0.0.0.0:11434 și pornește din nou Ollama.",
  "LM Studio: în fila „Developer” pornește serverul și bifează „Serve on Local Network”.",
  "LibreTranslate trebuie pornit cu --host 0.0.0.0 (în Docker cu -p 5000:5000).",
  "Paravanul calculatorului (Windows Firewall) poate bloca porturile 11434 sau 5000: lasă aplicația să primească legături din rețeaua privată."
];
var ultim = null, ales = null, lucrareMea = "";
var urmarite = {configurare: null, cautare: null};
var generatiePagina = 0, ciornaModificata = false, paginaInchisa = false, idLucrareMea = null;
function ciornaNoua(){
  generatiePagina++; ciornaModificata = true; urmarite.configurare = null;
  puneRezultat();
  mesaj("mesaj-rezultat", "Ai schimbări noi nesalvate. Reia configurarea pentru ele.");
}
var cronometru = null;
var conexiunePierduta = false;
var citireStare = null;
var gasiteAfisate = "";
var alteAfisate = "";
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
function conexiune(text){
  conexiunePierduta = !!text;
  mesaj("mesaj-conexiune", text, true);
  arata($("mesaj-conexiune"), !!text);
}
function sterge(el){ while(el.firstChild){ el.removeChild(el.firstChild); } }
function arata(el, da){ el.classList.toggle("ascuns", !da); }
function paragraf(id, text){ var p = $(id); p.textContent = text || ""; arata(p, !!text); }
function eHttps(a){ return typeof a === "string" && /^https:\/\/[^\s"'<>\\`]+$/.test(a); }
function legatura(a, url){ if(eHttps(url)){ a.href = url; arata(a, true); } else { arata(a, false); } }
function lista(el, texte){
  sterge(el);
  (texte || []).forEach(function(t){ var li = document.createElement("li"); li.textContent = t; el.appendChild(li); });
  arata(el, !!(texte && texte.length));
}
function legaturi(el, lista){
  sterge(el);
  var n = 0;
  (lista || []).forEach(function(l){
    if(!l || !eHttps(l.url)){ return; }
    var li = document.createElement("li"), a = document.createElement("a");
    a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = l.text || l.url;
    legatura(a, l.url); li.appendChild(a); el.appendChild(li); n++;
  });
  arata(el, n > 0);
}
function umple(s, alegeri, valoare){
  sterge(s);
  var gasit = false;
  alegeri.forEach(function(a){
    var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; s.appendChild(o);
    if(a[0] === valoare){ gasit = true; }
  });
  s.value = gasit ? valoare : (alegeri.length ? alegeri[0][0] : "");
}
function regiuni(l){
  return (l || []).map(function(r){
    if(typeof r === "string"){ return [r, r || "Automat"]; }
    return [String(r[0]), String(r[1] === undefined ? r[0] : r[1]) || "Automat"];
  });
}
function valoare(dl, eticheta, text){
  var dt = document.createElement("dt"); dt.textContent = eticheta; dl.appendChild(dt);
  var dd = document.createElement("dd"); dd.textContent = text; dl.appendChild(dd);
}
function textDetalii(c){
  var parti = [];
  if(typeof c.cod === "number"){ parti.push(c.cod >= 1000 ? "codul " + c.cod : "HTTP " + c.cod); }
  else if(c.cod){ parti.push("codul " + c.cod); }
  ["cod_intern", "cod_serviciu"].forEach(function(k){ if(c[k] !== undefined && c[k] !== null && c[k] !== ""){ parti.push("codul " + c[k]); } });
  if(c.detalii){ parti.push(String(c.detalii)); }
  return parti.join(", ");
}
function textRezerve(l, inainte, gol){
  var nume = l.map(function(r){ return String(r.nume || r.cod || ""); }).filter(Boolean);
  return nume.length ? inainte + nume.join(" → ") : gol;
}
function secunde(ms){ return (typeof ms === "number") ? (ms / 1000).toFixed(2).replace(".", ",") + " s" : ""; }
function puneTot(d){
  if(paginaInchisa){ return; }
  ["acum", "servicii", "configurare", "cautare", "regiuni_azure", "etichete", "locuri"].forEach(function(k){ if(d[k] !== undefined){ ultim[k] = d[k]; } });
  puneEtichete();
  puneLocuri();
  puneAcum();
  puneRezultat();
  puneCautare();
}
function puneEtichete(){
  var e = ultim.etichete || {};
  ["azure", "gemini", "casa", "groq", "nvidia", "cloudflare"].forEach(function(k){ var el = $("eticheta-" + k); if(e[k]){ el.textContent = e[k]; } arata(el, !!(e[k] || el.textContent)); });
}
function puneLocuri(){
  var l = ultim.locuri || {};
  Object.keys(l).forEach(function(c){
    var b = $("alege-" + c), st = b && b.firstChild;
    if(!st || st.nodeType === 3){ return; }
    if(st._nume === undefined){ st._nume = st.textContent; }
    st.textContent = st._nume + (l[c] ? " (" + l[c] + ")" : "");
  });
}
function puneAcum(){
  var a = ultim.acum || {};
  arata($("plugin-groq"), !!(a.mytranslator && a.chei && a.chei.groq));
  var dl = $("acum-valori"); sterge(dl);
  valoare(dl, "Serviciul", a.serviciu_nume || a.serviciu || "-");
  if(a.cheie_oprita_text){ valoare(dl, "Cheia", a.cheie_oprita_text); }
  else if(a.cere_cheie){ valoare(dl, "Cheia", a.cheie || "lipsește"); }
  if(a.adresa){ valoare(dl, "Adresa", a.adresa); }
  if(a.model){ valoare(dl, "Modelul", a.model); }
  valoare(dl, "Traducerea", a.pornit ? "pornită" : "oprită");
  if(a.rezerve){ valoare(dl, "Rezervele", textRezerve(a.rezerve, "", "niciuna")); }
  var p = a.proba;
  valoare(dl, "Ultima probă", p ? ((p.stare === "ok" ? "reușită" : p.stare === "lucru" ? "în lucru" : "nereușită") + (p.ora ? ", la " + p.ora : "") + (p.timp ? ", " + p.timp : "")) : "niciuna încă");
  paragraf("acum-din-nou", a.chei_din_nou);
  var diagnostic = a.diagnostic || {};
  paragraf("acum-lipsa", a.lipsa_text || (a.pornit && !diagnostic.poate_traduce ? diagnostic.mesaj : ""));
  var gata = a.gata || [];
  arata($("acum-principal-bloc"), gata.length > 0);
  $("acum-principal").textContent = gata.length ? "Serviciul principal: " + (a.serviciu_nume || a.serviciu || "-") + ". Traducerea pleacă întâi la el, apoi la rezerve, în ordine." : "";
  puneAlte(gata, a.rezerve || []);
  arata($("acum-proba"), !!(p && p.original));
  if(p){
    var eroare = p.stare === "eroare";
    $("acum-proba-original").textContent = p.original || "";
    $("acum-proba-eticheta").textContent = eroare ? "Eroarea" : "Traducerea";
    var t = $("acum-proba-traducere");
    t.textContent = p.stare === "lucru" ? "Se traduce..." : (p.traducere || "");
    t.classList.toggle("eroare", eroare);
    t.classList.toggle("traducere-sub", p.stare === "ok");
  }
}
function puneAlte(gata, rezerve){
  var cheieA = JSON.stringify([gata, rezerve]);
  if(cheieA === alteAfisate){ return; }
  alteAfisate = cheieA;
  var cutie = $("acum-alte"); sterge(cutie);
  var coduri = rezerve.map(function(r){ return r.cod; });
  gata.forEach(function(g){
    var div = document.createElement("div"); div.className = "gasit";
    var p = document.createElement("p");
    var b = document.createElement("strong"); b.textContent = String(g.nume || g.cod || ""); p.appendChild(b);
    var i = coduri.indexOf(g.cod);
    var t = document.createElement("span"); t.className = "nota"; t.textContent = i === -1 ? " (nu e în lista rezervelor)" : " (rezerva " + (i + 1) + ")"; p.appendChild(t);
    div.appendChild(p);
    var bt = document.createElement("button"); bt.type = "button"; bt.className = "mare"; bt.id = "principal-" + g.cod; bt.textContent = "Fă-l principal";
    bt.addEventListener("click", function(){ faPrincipal(g.cod, bt, scriePrincipal); });
    div.appendChild(bt);
    cutie.appendChild(div);
  });
}
function scriePrincipal(text, eroare){ var m = $("mesaj-principal"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); arata(m, !!text); }
function scrieRezultat(text, eroare){ mesaj("mesaj-rezultat", text, eroare); }
function faPrincipal(cod, buton, scrie){
  scrie("Se salvează...", false);
  if(buton){ buton.disabled = true; }
  var q = new URLSearchParams(); q.set("principal", cod);
  cerere("/api/translation-subtitles-set", "POST", q).then(function(d){
    if(buton){ buton.disabled = false; }
    scrie(d.message || (d.result ? "Salvat." : "Nu s-a schimbat nimic."), !d.result);
    return improspateaza();
  }).catch(function(){ if(buton){ buton.disabled = false; } scrie("Receptorul nu răspunde.", true); });
}
function alege(c){
  ales = c;
  ALEGERI.forEach(function(k){
    var b = $("alege-" + k);
    b.classList.toggle("ales", k === c);
    b.setAttribute("aria-pressed", k === c ? "true" : "false");
  });
  arata($("card-cheie"), !!CU_CHEIE[c]);
  arata($("card-casa"), c === "casa");
  if(CU_CHEIE[c]){ puneCheie(c); } else { puneCasa(); }
  var card = $(c === "casa" ? "card-casa" : "card-cheie");
  if(card.scrollIntoView){ card.scrollIntoView({behavior: "smooth", block: "start"}); }
}
function puneCheie(c){
  var s = (ultim.servicii || {})[c] || {};
  var auto = c === "auto";
  $("cheie-titlu").textContent = auto ? "2. Lipește cheia" : "2. Cheia pentru " + (s.nume || c);
  paragraf("cheie-avertisment", auto ? "" : s.avertisment);
  arata($("cheie-pagina-bloc"), !auto);
  arata($("cheie-auto-nota"), auto);
  legatura($("cheie-pagina"), auto ? "" : s.pagina_cheie);
  lista($("cheie-pasi"), auto ? [] : s.pasi_scurti);
  legaturi($("cheie-legaturi"), auto ? [] : s.legaturi);
  lista($("cheie-toti-pasi"), s.pasi || []);
  paragraf("cheie-cota", s.cota ? "Cât e gratuit: " + s.cota : "");
  paragraf("cheie-depasire", s.depasire ? "La depășire: " + s.depasire : "");
  arata($("cheie-toti"), !auto && !!(s.pasi && s.pasi.length));
  arata($("regiune-bloc"), c === "azure");
  if(c === "azure"){ umple($("alege-regiune"), regiuni(ultim.regiuni_azure), ""); }
  arata($("cont-bloc"), c === "cloudflare");
  if(c === "cloudflare" && !$("cont-cloudflare").value){ $("cont-cloudflare").value = (ultim.acum || {}).cont_cloudflare || ""; }
  mesaj("mesaj-cheie", "");
}
function puneCasa(){
  var s = ultim.servicii || {};
  legatura($("instalare-ollama"), (s.openai || {}).pagina_cheie || (s.openai || {}).sursa);
  legatura($("instalare-libre"), (s.libre || {}).pagina_cheie || (s.libre || {}).sursa);
}
function eRetea(c){
  if(c.fel){ return c.fel === "retea" || c.fel === "termen"; }
  return /rețe|internet|nu răspunde/i.test((c.mesaj || "") + " " + (c.ce_faci || ""));
}
function textIncercat(x){
  if(typeof x === "string"){ return [x, ""]; }
  if(x && x.length !== undefined){ return [String(x[0]), typeof x[1] === "number" ? secunde(x[1]) : String(x[1] || "")]; }
  x = x || {};
  var nume = x.model || x.nume || x.serviciu_nume || x.serviciu || "";
  var timp = typeof x.ms === "number" ? secunde(x.ms) : (x.timp || "");
  if(x.eroare || x.mesaj){ timp = (timp ? timp + ", " : "") + (x.eroare || x.mesaj); }
  else if(x.ok === false){ timp = (timp ? timp + ", " : "") + "nu a mers"; }
  return [String(nume), String(timp)];
}
function puneRezultat(){
  var c = ultim.configurare || {};
  var u = urmarite.configurare;
  var st = c.stare;
  if(paginaInchisa || ciornaModificata || (idLucrareMea !== null && c.id !== idLucrareMea)){ st = "nimic"; }
  if(st === "ok" && c.salvat !== true){ st = "eroare"; }
  arata($("card-rezultat"), !!st && st !== "nimic");
  arata($("rez-lucru"), st === "lucru");
  arata($("rez-ok"), st === "ok");
  arata($("rez-eroare"), st === "eroare");
  arata($("rez-regiune"), st === "regiune");
  if(st === "lucru"){
    $("rez-pas").textContent = c.stare === "lucru" && c.pas ? c.pas : "Se pornește proba...";
    $("rez-rabdare").textContent = (c.pas_fel === "incarcare" || /încarc/i.test(c.pas || "")) ? "Încărcarea modelului poate dura până la un minut." : "Proba durează de obicei câteva secunde.";
  }
  if(st === "ok"){
    $("cheie").value = ""; $("cheie-din-nou").value = "";
    var p = c.proba;
    var server = !!c.adresa && (c.serviciu === "libre" || c.serviciu === "openai");
    var rezerva = !!c.rezerva, acumServ = (ultim.acum || {}).serviciu;
    $("rez-titlu").textContent = rezerva ? "Gata. Cheia e salvată ca rezervă." : (p ? (server ? "Gata. Serverul merge." : "Gata. Cheia merge.") : "Gata. Cheia e salvată.");
    arata($("rez-rezerva-bloc"), rezerva);
    $("rez-rezerva").textContent = !rezerva ? "" : (acumServ === c.serviciu ? (c.serviciu_nume || c.serviciu) + " e acum serviciul principal." : (c.mesaj || ""));
    arata($("rez-fa-principal"), rezerva && !!c.serviciu && c.serviciu !== "groq" && acumServ !== c.serviciu);
    ["rez-original", "rez-original-et", "rez-traducere", "rez-traducere-et"].forEach(function(id){ arata($(id), !!p); });
    $("rez-original").textContent = p ? (p.original || "") : "";
    $("rez-traducere").textContent = p ? (p.traducere || "") : "";
    $("rez-serviciu").textContent = c.afisat || c.serviciu_nume || c.serviciu || "";
    $("rez-model").textContent = c.model || "";
    arata($("rez-model"), !!c.model); arata($("rez-model-et"), !!c.model);
    var timp = p ? secunde(typeof p.ms === "number" ? p.ms : c.ms) : "";
    $("rez-timp").textContent = timp;
    arata($("rez-timp"), !!timp); arata($("rez-timp-et"), !!timp);
    var ms = p ? (typeof p.ms === "number" ? p.ms : c.ms) : null;
    var lent = !!p && (!!c.lent || (typeof ms === "number" && ms > PRAG_LENT_MS));
    arata($("rez-lent-bloc"), lent);
    $("rez-lent").textContent = lent ? (c.sfat_lent || ((server ? "Serverul" : "Serviciul") + " e prea lent pentru subtitrări la timp: proba a durat " + secunde(ms) + ", deci traducerea va apărea după original. Folosește un serviciu din internet (Gemini e gratuit, fără card) sau un model mai mic.")) : "";
    arata($("lent-gemini"), lent && c.serviciu !== "gemini");
    arata($("lent-model"), lent && (c.modele || []).length > 1);
    var inc = c.incercate || [];
    arata($("rez-incercate"), inc.length > 1);
    var tb = $("rez-incercate-rand"); sterge(tb);
    inc.forEach(function(x){
      var t = textIncercat(x), r = document.createElement("tr");
      t.forEach(function(v){ var td = document.createElement("td"); td.textContent = v; r.appendChild(td); });
      tb.appendChild(r);
    });
    var modele = c.modele || [];
    arata($("rez-modele-bloc"), modele.length > 0);
    var sm = $("rez-modele");
    if(document.activeElement !== sm){ umple(sm, modele.map(function(m){ return [m, m]; }), c.model || ""); }
    arata($("rez-pornit"), !!c.salvat && !rezerva);
    var diagnostic = (ultim.acum || {}).diagnostic || {};
    $("rez-pornit").textContent = diagnostic.mesaj || "Traducerea e pornită; pe televizor a apărut confirmarea.";
    arata($("rez-gemini"), c.serviciu === "gemini" && !rezerva);
    var rz = (ultim.acum || {}).rezerve;
    arata($("rez-rezerve-bloc"), !!rz);
    $("rez-rezerve").textContent = rz ? textRezerve(rz, "Rezervele: ", "Fără rezerve.") : "";
    paragraf("rez-mesaj-ok", [rezerva ? "" : (p ? c.nota_cheie : c.mesaj),
      (p || rezerva) ? c.nota_rezerve : "", c.ce_faci].filter(Boolean).join(" ").trim());
  }
  if(st === "eroare"){
    $("rez-mesaj").textContent = c.salvat !== true && c.stare === "ok" ? "Salvarea configurării nu s-a putut confirma prin recitire pe receptor." : (c.mesaj || "Proba nu a reușit.");
    $("rez-ce-faci").textContent = c.ce_faci || "";
  }
  if(st === "regiune"){
    $("rez-regiune-mesaj").textContent = [c.mesaj || "", c.ce_faci || ""].join(" ").trim() || "Cheia cere regiunea resursei Azure.";
    var sr = $("rez-regiuni");
    if(document.activeElement !== sr){
      var l = regiuni(c.regiuni && c.regiuni.length ? c.regiuni : ultim.regiuni_azure).filter(function(r){ return r[0] !== ""; });
      umple(sr, l, sr.value);
    }
  }
  var detalii = (st === "eroare" || st === "regiune") ? textDetalii(c) : "";
  arata($("rez-detalii"), !!detalii);
  $("rez-detalii-text").textContent = detalii;
  var retea = st === "eroare" && eRetea(c) && (lucrareMea === "cheie" || (!lucrareMea && !!CU_CHEIE[c.serviciu]));
  arata($("din-nou"), st === "regiune" || retea);
  arata($("regiune-reincearca"), st === "regiune");
  arata($("fara-proba"), retea);
  arata($("fara-proba-nota"), retea);
}
function puneCautare(){
  var c = ultim.cautare || {};
  var g = c.gasite || [];
  var lucru = c.stare === "lucru" || (!!urmarite.cautare && c.stare !== "gata");
  $("cauta").disabled = lucru;
  if(lucru){
    mesaj("cauta-progres", "Caut în rețeaua " + (c.retea || "de acasă") + ": " + (c.progres || 0) + " din " + (c.total || "...") + ".");
  } else if(c.stare === "gata"){
    mesaj("cauta-progres", g.length ? (g.length === 1 ? "Am găsit un server." : "Am găsit " + g.length + " servere.") : "");
  } else {
    mesaj("cauta-progres", c.mesaj || "");
  }
  var cheieG = JSON.stringify(g);
  if(cheieG !== gasiteAfisate){ gasiteAfisate = cheieG; puneGasite(g); }
  var negasit = c.stare === "gata" && !g.length;
  arata($("negasit"), negasit);
  if(negasit){
    $("negasit-titlu").textContent = c.mesaj || "Nu am găsit niciun server în rețea.";
    var aj = $("ajutor"); sterge(aj);
    var texte = c.ajutor ? (typeof c.ajutor === "string" ? c.ajutor.split("\n") : c.ajutor) : AJUTOR_PROVIZORIU;
    var ul = document.createElement("ul"); ul.className = "lista";
    texte.forEach(function(t){ if(String(t).trim()){ var li = document.createElement("li"); li.textContent = String(t); ul.appendChild(li); } });
    aj.appendChild(ul);
    puneCasa();
  }
}
function puneGasite(g){
  var cutie = $("gasite"); sterge(cutie);
  g.forEach(function(s, i){
    var div = document.createElement("div"); div.className = "gasit";
    var p = document.createElement("p");
    var b = document.createElement("strong"); b.textContent = NUME_FEL[s.fel] || String(s.fel || ""); p.appendChild(b);
    var t = document.createElement("span"); t.textContent = " la " + (s.adresa || ""); p.appendChild(t);
    div.appendChild(p);
    var sel = null;
    if(s.fel === "ollama"){
      var modele = s.modele || [];
      if(modele.length){
        var lab = document.createElement("label"); lab.textContent = "Modelul"; lab.setAttribute("for", "gasit-model-" + i); div.appendChild(lab);
        sel = document.createElement("select"); sel.id = "gasit-model-" + i;
        umple(sel, modele.map(function(m){ return [m, m]; }), s.model_ales || "");
        div.appendChild(sel);
        var n = document.createElement("p"); n.className = "nota"; n.textContent = s.model_ales ? "Ales de receptor: " + s.model_ales + ". Îl poți schimba." : "Alege modelul."; div.appendChild(n);
      } else {
        var n0 = document.createElement("p"); n0.className = "nota"; n0.textContent = "Serverul nu are niciun model descărcat. Descarcă unul pe calculator (vezi toate setările), apoi caută din nou."; div.appendChild(n0);
      }
    } else if(s.fel === "libre"){
      var l = document.createElement("p"); l.className = "nota"; l.textContent = "Limbi: " + ((s.limbi || []).join(", ") || "necunoscute"); div.appendChild(l);
      var a = document.createElement("p"); a.className = "nota"; a.textContent = s.are_tinta ? "Are limba traducerii tale." : "Nu are limba traducerii tale: pornește-l și cu limba ta."; div.appendChild(a);
    }
    var bt = document.createElement("button"); bt.type = "button"; bt.className = "mare principal"; bt.id = "gasit-foloseste-" + i; bt.textContent = "Folosește-l";
    bt.addEventListener("click", function(){
      var q = new URLSearchParams();
      q.set("serviciu", FEL_SERVER[s.fel] || "openai"); q.set("adresa", s.adresa || "");
      var m = sel ? sel.value : (s.model_ales || "");
      if(m){ q.set("model", m); }
      pornesteLucrare("/api/translation-configuration-server", q, "mesaj-casa", "server", bt);
    });
    div.appendChild(bt);
    cutie.appendChild(div);
  });
}
function pornesteLucrare(cale, q, unde, fel, buton){
  var generatie = ++generatiePagina;
  ciornaModificata = true;
  puneRezultat();
  mesaj(unde, "Se trimite...");
  if(buton){ buton.disabled = true; }
  cerere(cale, "POST", q).then(function(d){
    if(buton){ buton.disabled = false; }
    if(paginaInchisa || generatie !== generatiePagina){ return; }
    mesaj(unde, d.message || "", !d.result);
    if(!d.result){ return; }
    var c = d.configurare || {};
    if(c.id === undefined){ return; }
    ciornaModificata = false;
    idLucrareMea = c.id;
    lucrareMea = fel;
    urmarite.configurare = {id: c.id, start: Date.now()};
    mesaj("mesaj-rezultat", "");
    if(d.acum){ puneTot(d); }
    var card = $("card-rezultat");
    if(card.scrollIntoView){ card.scrollIntoView({behavior: "smooth", block: "start"}); }
    continua();
  }).catch(function(){
    if(buton){ buton.disabled = false; }
    if(paginaInchisa || generatie !== generatiePagina){ return; }
    mesaj(unde, "");
    conexiune("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.");
  });
}
function seLucreaza(fel){
  var c = (ultim || {})[fel] || {}, u = urmarite[fel];
  if(!u || paginaInchisa){ return false; }
  if(fel === "configurare"){ return c.stare === "lucru" && (u.id === undefined || c.id === u.id); }
  return c.stare !== "gata" && (c.stare === "lucru" || !u.vazut);
}
function termen(fel){
  var c = (ultim || {})[fel] || {}, u = urmarite[fel];
  if(fel === "cautare"){ return CAUTARE_MAX_MS; }
  if(c.pas_fel === "incarcare" || /încarc/i.test(c.pas || "")){ u.lung = true; }
  return u.lung ? URMARIRE_MODEL_MS : URMARIRE_MAX_MS;
}
function continua(){
  if(paginaInchisa){ return; }
  if(conexiunePierduta){
    if(cronometru === null){ cronometru = setTimeout(pas, URMARIRE_MS); }
    return;
  }
  var lucreaza = false;
  ["configurare", "cautare"].forEach(function(fel){
    var u = urmarite[fel];
    if(!u){ return; }
    if(!seLucreaza(fel)){ urmarite[fel] = null; return; }
    if(Date.now() - u.start > termen(fel)){
      urmarite[fel] = null;
      if(fel === "configurare"){ mesaj("mesaj-rezultat", "Receptorul încă lucrează. Reîncarcă pagina peste puțin timp ca să vezi rezultatul.", true); }
      else { mesaj("cauta-progres", "Căutarea durează prea mult. Încearcă din nou.", true); $("cauta").disabled = false; }
      return;
    }
    lucreaza = true;
  });
  puneRezultat();
  puneCautare();
  if(lucreaza && cronometru === null){ cronometru = setTimeout(pas, URMARIRE_MS); }
}
function pas(){
  cronometru = null;
  improspateaza().then(function(){ continua(); }).catch(function(){ continua(); });
}
function improspateaza(){
  if(citireStare){ return citireStare; }
  var generatie = generatiePagina;
  citireStare = cerere("/api/translation-configuration").then(function(d){
    if(paginaInchisa || generatie !== generatiePagina){ return d; }
    if(d.result){
      conexiune("");
      if(urmarite.cautare && d.cautare && d.cautare.stare === "lucru"){ urmarite.cautare.vazut = true; }
      puneTot(d);
    } else {
      conexiune(d.message || "Receptorul nu a putut citi starea.");
      continua();
    }
    return d;
  }).catch(function(){
    conexiune("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.");
    continua();
  }).then(function(d){
    citireStare = null;
    return d;
  });
  return citireStare;
}
function trimiteCheie(v, serviciu, regiune, faraProba, unde, buton, cont){
  var q = new URLSearchParams();
  q.set("cheie", v); q.set("serviciu", serviciu);
  if(regiune){ q.set("regiune", regiune); }
  if(cont){ q.set("cont", cont); }
  if(faraProba){ q.set("fara_proba", "1"); }
  pornesteLucrare("/api/translation-configuration-key", q, unde, "cheie", buton);
}
function cheiaDinCamp(id, buton, unde){
  var i = $(id), v = i.value.trim();
  if(!v){ mesaj(unde, "Lipește întâi cheia.", true); if(i.focus){ i.focus(); } return ""; }
  // Campul ramane disponibil pentru reluare daca discul refuza salvarea.
  return v;
}
ALEGERI.forEach(function(k){ $("alege-" + k).addEventListener("click", function(){ ciornaNoua(); alege(k); }); });
$("cheie-plugin").addEventListener("click", function(){
  var buton = $("cheie-plugin"), q = new URLSearchParams();
  q.set("actiune", "groq_mytranslator");
  buton.disabled = true;
  mesaj("mesaj-plugin", "Se trimite...");
  cerere("/api/translation-configuration-key", "POST", q).then(function(d){
    mesaj("mesaj-plugin", d.message, !d.result);
  }).catch(function(){
    mesaj("mesaj-plugin", "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.", true);
  }).then(function(){ buton.disabled = false; });
});
$("cheie-trimite").addEventListener("click", function(){
  var v = cheiaDinCamp("cheie", "cheie-arata", "mesaj-cheie");
  if(!v){ return; }
  trimiteCheie(v, CU_CHEIE[ales] ? ales : "auto", ales === "azure" ? $("alege-regiune").value : "", false, "mesaj-cheie", $("cheie-trimite"), ales === "cloudflare" ? $("cont-cloudflare").value.trim() : "");
});
$("cheie").addEventListener("keydown", function(e){ if(e && e.key === "Enter"){ $("cheie-trimite").click(); } });
$("regiune-reincearca").addEventListener("click", function(){
  var v = cheiaDinCamp("cheie-din-nou", "cheie-din-nou-arata", "mesaj-rezultat");
  if(!v){ return; }
  trimiteCheie(v, "azure", $("rez-regiuni").value, false, "mesaj-rezultat", $("regiune-reincearca"));
});
$("fara-proba").addEventListener("click", function(){
  var v = cheiaDinCamp("cheie-din-nou", "cheie-din-nou-arata", "mesaj-rezultat");
  if(!v){ return; }
  var c = ultim.configurare || {};
  var serv = CU_CHEIE[c.serviciu] ? c.serviciu : (CU_CHEIE[ales] ? ales : "auto");
  trimiteCheie(v, serv, serv === "azure" ? (c.regiune || "") : "", true, "mesaj-rezultat", $("fara-proba"), serv === "cloudflare" ? $("cont-cloudflare").value.trim() : "");
});
$("lent-gemini").addEventListener("click", function(){ alege("gemini"); });
$("lent-model").addEventListener("click", function(){
  var s = $("rez-modele");
  if(s.scrollIntoView){ s.scrollIntoView({behavior: "smooth", block: "center"}); }
  if(s.focus){ s.focus(); }
});
$("rez-fa-principal").addEventListener("click", function(){
  var c = ultim.configurare || {};
  if(c.serviciu){ faPrincipal(c.serviciu, $("rez-fa-principal"), scrieRezultat); }
});
$("rez-model-trimite").addEventListener("click", function(){
  var m = $("rez-modele").value;
  if(!m){ mesaj("mesaj-rezultat", "Alege un model.", true); return; }
  var q = new URLSearchParams(); q.set("model", m);
  pornesteLucrare("/api/translation-configuration-model", q, "mesaj-rezultat", "model", $("rez-model-trimite"));
});
$("cauta").addEventListener("click", function(){
  mesaj("cauta-progres", "Se pornește căutarea...");
  $("cauta").disabled = true;
  cerere("/api/translation-configuration-search", "POST", new URLSearchParams()).then(function(d){
    if(d.result){ urmarite.cautare = {start: Date.now(), vazut: !!(d.cautare && d.cautare.stare === "lucru")}; gasiteAfisate = ""; }
    if(d.acum){ puneTot(d); }
    if(!d.result){ mesaj("cauta-progres", d.message || "Căutarea nu a pornit.", true); $("cauta").disabled = false; }
    else { continua(); }
  }).catch(function(){ mesaj("cauta-progres", "Receptorul nu răspunde.", true); $("cauta").disabled = false; });
});
$("server-trimite").addEventListener("click", function(){
  var a = $("server-adresa").value.trim();
  if(!a){ mesaj("mesaj-casa", "Scrie adresa calculatorului, de exemplu 192.168.1.50.", true); return; }
  var q = new URLSearchParams();
  q.set("serviciu", $("server-fel").value); q.set("adresa", a);
  var m = $("server-model").value.trim();
  if(m){ q.set("model", m); }
  pornesteLucrare("/api/translation-configuration-server", q, "mesaj-casa", "server", $("server-trimite"));
});
document.addEventListener("visibilitychange", function(){
  if(ultim && document.visibilityState === "visible" && cronometru === null){ improspateaza().then(continua).catch(function(){}); }
});
function alegereDinAdresa(){
  var m = /[?&]serviciu=([a-z]+)/.exec((typeof location !== "undefined" && location.search) || "");
  if(!m){ return null; }
  var c = m[1] === "libre" || m[1] === "openai" ? "casa" : m[1];
  return ALEGERI.indexOf(c) === -1 ? null : c;
}
function citeste(){
  var generatie = generatiePagina;
  cerere("/api/translation-configuration").then(function(d){
    if(!d.result){
      $("incarcare").textContent = d.message || "Receptorul nu a putut citi starea.";
      setTimeout(citeste, URMARIRE_MS);
      return;
    }
    if(paginaInchisa || generatie !== generatiePagina){ return; }
    ultim = {};
    arata($("incarcare"), false); arata($("continut"), true);
    puneTot(d);
    if((d.configurare || {}).stare === "lucru"){ urmarite.configurare = {start: Date.now()}; }
    if((d.cautare || {}).stare === "lucru"){ urmarite.cautare = {start: Date.now(), vazut: true}; }
    var c = alegereDinAdresa();
    if(c){ alege(c); }
    continua();
  }).catch(function(){
    $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.";
    setTimeout(citeste, URMARIRE_MS);
  });
}
["cheie", "cheie-din-nou", "alege-regiune", "cont-cloudflare", "rez-regiuni", "server-adresa", "server-fel", "server-model", "rez-modele"].forEach(function(id){
  $(id).addEventListener("input", ciornaNoua);
  $(id).addEventListener("change", ciornaNoua);
});
if(typeof window !== "undefined"){ window.addEventListener("pagehide", function(){
  paginaInchisa = true; generatiePagina++;
  if(cronometru !== null){ clearTimeout(cronometru); cronometru = null; }
}); }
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
		N_("Configurarea traducerii"),
		N_("Traducerea subtitrărilor: configurare pas cu pas"),
		N_("Alegi serviciul, lipești cheia (sau alegi serverul din casă), iar receptorul o probează pe loc."),
		N_("Se citește starea..."),
		N_("Acum pe receptor"),
		N_("Înlocuiește cheia din MyTranslator cu prima cheie Groq salvată pe receptor."),
		N_("Folosește cheia și în pluginurile instalate"),
		N_("Originalul"),
		N_("Traducerea"),
		N_("1. Alege serviciul"),
		N_("Azure Translator"),
		N_("Recomandat pentru subtitrări zilnice"),
		N_("2 milioane de caractere pe lună, gratuit (planul Free F0). Cardul se cere la înscriere numai "
			"pentru verificare; pe F0 nu se plătește nimic. După 30 de zile contul trece pe „Pay as you go”, "
			"fără cost cât rămâi pe F0."),
		N_("Gemini"),
		N_("Cel mai simplu de pornit, fără card; se poate opri dacă te uiți mult"),
		N_("Cheia o faci cu contul tău Google. La subtitrări continue poate da „prea multe cereri”."),
		N_("Serverul din casa ta"),
		N_("Fără limită, mai lent pe calculatoarele obișnuite"),
		N_("LibreTranslate sau Ollama pe un calculator din casă. Nimic nu iese din casă."),
		N_("Am deja o cheie"),
		N_("O lipești, iar receptorul recunoaște singur serviciul."),
		N_("DeepL API"),
		N_("Plan gratuit Developer: 1.000.000 de caractere, o singură dată."),
		N_("Groq"),
		N_("Pentru utilizare ocazională, ca rezervă"),
		N_("La subtitrări, limita gratuită se poate atinge în câteva minute."),
		N_("Cloudflare Workers"),
		N_("Gratuit; ajunge pentru câteva filme pe zi"),
		N_("Din panoul Cloudflare iei un jeton și ID-ul contului."),
		N_("Google Cloud Translation"),
		N_("Cere card; peste cota gratuită plătești automat."),
		N_("Pentru subtitrări multe (filme întregi, zilnic) e recomandat Azure Translator, planul Free F0: "
			"2 milioane de caractere pe lună; cardul se cere numai la înscriere, iar pe F0 nu se plătește "
			"nimic. Gemini e gratuit pentru folosire ocazională, dar la subtitrări continue poate da „prea "
			"multe cereri” după câteva minute."),
		N_("„Adresă proprie” (alt serviciu, cu adresa lui) și toate celelalte setări sunt pe pagina cu "
			"toate setările:"),
		N_("Toate setările traducerii"),
		N_("2. Cheia"),
		N_("Deschide pagina cheii"),
		N_("Apoi întoarce-te aici și lipește cheia."),
		N_("Toți pașii și cât e gratuit"),
		N_("Lipește cheia. Receptorul recunoaște serviciul și probează cheia."),
		N_("Lipește cheia"),
		N_("Regiunea resursei Azure"),
		N_("Regiunea o găsești în portal, la resursa Translator: Overview › Location. Dacă nu știi, lasă "
			"„Automat”."),
		N_("ID-ul contului Cloudflare"),
		N_("32 de litere și cifre, din panoul Cloudflare, la Account ID."),
		N_("Verifică și salvează"),
		N_("Cheia pleacă numai spre receptor, se păstrează criptată și se vede și după salvare."),
		N_("2. Serverul din casa ta"),
		N_("Pe un calculator din casă rulează LibreTranslate sau Ollama. Receptorul îl caută în rețeaua de "
			"acasă, alege singur modelul și face proba."),
		N_("Caută în rețeaua de acasă"),
		N_("Nu am găsit niciun server în rețea."),
		N_("Instalarea Ollama (pagina oficială)"),
		N_("Instalarea LibreTranslate (pagina oficială)"),
		N_("Scriu eu adresa (pentru cine vrea)"),
		N_("Felul serverului"),
		N_("Ollama sau alt server compatibil OpenAI"),
		N_("LibreTranslate"),
		N_("Adresa calculatorului"),
		N_("Ajunge adresa IP; portul îl pune receptorul (11434 la Ollama, 5000 la LibreTranslate)."),
		N_("Modelul (numai la Ollama; gol = îl alege receptorul)"),
		N_("Folosește adresa"),
		N_("3. Proba"),
		N_("Proba durează de obicei câteva secunde."),
		N_("Gata. Cheia merge."),
		N_("Fă-l principal"),
		N_("Folosește Gemini (gratuit, fără card)"),
		N_("Alege un model mai mic"),
		N_("Serviciul"),
		N_("Modelul"),
		N_("Timpul"),
		N_("Modelele încercate"),
		N_("Alt model"),
		N_("Folosește modelul ales"),
		N_("Traducerea e pornită; pe televizor a apărut confirmarea."),
		N_("Gemini e gratuit pentru folosire ocazională, dar la subtitrări continue poate da „prea multe "
			"cereri” după câteva minute. Pentru subtitrări multe (filme întregi, zilnic) e recomandat Azure "
			"Translator, planul Free F0 (2 milioane de caractere pe lună, fără plată)."),
		N_("Dacă serviciul cade (cota terminată, prea multe cereri), receptorul trece singur la următorul "
			"din lista rezervelor."),
		N_("Lista rezervelor, în toate setările"),
		N_("Regiunea resursei"),
		N_("Regiunea o găsești în portal, la resursa Translator: Overview › Location."),
		N_("Detalii"),
		N_("Din siguranță, receptorul nu păstrează cheia până nu merge: lipește-o din nou."),
		N_("Lipește din nou cheia"),
		N_("Încearcă din nou cu regiunea aleasă"),
		N_("Salvează cheia fără probă"),
		N_("Dacă știi că cheia e bună și receptorul nu ajunge acum la serviciu, o poți salva fără probă."),
		N_("Panoul receptorului"),
		N_("Aceleași setări sunt pe televizor, în __DRUM_MENIU__."),
		N_("lipește cheia aici"),
	),
	"js": (
		N_("Calculatorul trebuie să fie pornit, cu Ollama, LM Studio sau LibreTranslate pornit."),
		N_("Ollama răspunde implicit numai pe calculatorul lui. În aplicația Ollama (Windows sau Mac) "
			"pornește în setări expunerea în rețea, sau pune variabila OLLAMA_HOST cu valoarea 0.0.0.0:11434 "
			"și pornește din nou Ollama."),
		N_("LM Studio: în fila „Developer” pornește serverul și bifează „Serve on Local Network”."),
		N_("LibreTranslate trebuie pornit cu --host 0.0.0.0 (în Docker cu -p 5000:5000)."),
		N_("Paravanul calculatorului (Windows Firewall) poate bloca porturile 11434 sau 5000: lasă "
			"aplicația să primească legături din rețeaua privată."),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Automat"),
		N_("codul"),
		N_("Serviciul"),
		N_("Cheia"),
		N_("lipsește"),
		N_("Adresa"),
		N_("Modelul"),
		N_("Traducerea"),
		N_("pornită"),
		N_("oprită"),
		N_("Rezervele"),
		N_("Ultima probă"),
		N_("reușită"),
		N_("în lucru"),
		N_("nereușită"),
		N_(", la"),
		N_("niciuna încă"),
		N_("Serviciul principal:"),
		N_(". Traducerea pleacă întâi la el, apoi la rezerve, în ordine."),
		N_("Eroarea"),
		N_("Se traduce..."),
		N_("(nu e în lista rezervelor)"),
		N_("Fă-l principal"),
		N_("Se salvează..."),
		N_("Salvat."),
		N_("Nu s-a schimbat nimic."),
		N_("Receptorul nu răspunde."),
		N_("2. Lipește cheia"),
		N_("2. Cheia pentru"),
		N_("Cât e gratuit:"),
		N_("La depășire:"),
		N_("nu a mers"),
		N_("Se pornește proba..."),
		N_("Încărcarea modelului poate dura până la un minut."),
		N_("Proba durează de obicei câteva secunde."),
		N_("Gata. Cheia e salvată ca rezervă."),
		N_("Gata. Serverul merge."),
		N_("Gata. Cheia merge."),
		N_("Gata. Cheia e salvată."),
		N_("Salvarea configurării nu s-a putut confirma prin recitire pe receptor."),
		N_("Ai schimbări noi nesalvate. Reia configurarea pentru ele."),
		N_("e acum serviciul principal."),
		N_("Serverul"),
		N_("e prea lent pentru subtitrări la timp: proba a durat"),
		N_(", deci traducerea va apărea după original. Folosește un serviciu din internet (Gemini e "
			"gratuit, fără card) sau un model mai mic."),
		N_("Rezervele:"),
		N_("Fără rezerve."),
		N_("Proba nu a reușit."),
		N_("Cheia cere regiunea resursei Azure."),
		N_("Caut în rețeaua"),
		N_("de acasă"),
		N_("din"),
		N_("Am găsit un server."),
		N_("Am găsit"),
		N_("servere."),
		N_("Nu am găsit niciun server în rețea."),
		N_("Ales de receptor:"),
		N_(". Îl poți schimba."),
		N_("Alege modelul."),
		N_("Serverul nu are niciun model descărcat. Descarcă unul pe calculator (vezi toate setările), apoi "
			"caută din nou."),
		N_("Limbi:"),
		N_("Are limba traducerii tale."),
		N_("Nu are limba traducerii tale: pornește-l și cu limba ta."),
		N_("Folosește-l"),
		N_("Se trimite..."),
		N_("Receptorul încă lucrează. Reîncarcă pagina peste puțin timp ca să vezi rezultatul."),
		N_("Căutarea durează prea mult. Încearcă din nou."),
		N_("Lipește întâi cheia."),
		N_("Alege un model."),
		N_("Se pornește căutarea..."),
		N_("Căutarea nu a pornit."),
		N_("Scrie adresa calculatorului, de exemplu 192.168.1.50."),
		N_("Receptorul nu a putut citi starea."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		# 0.7.4 (h2 batch of translations): template texts missing from the list
		N_("Traducerea e pornită; pe televizor a apărut confirmarea."),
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
