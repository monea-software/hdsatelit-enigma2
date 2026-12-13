# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAjutor.py: ajutorul receptorului, fara internet si fara poze (din 0.6.8). Aceleasi pagini ca ajutorul online
# (stb.hdsatelit.com/ajutor), numai textul, in romana si in engleza; celelalte limbi ale interfetei vad paginile in
# engleza, cu textele din jurul lor (titluri, butoane, numele partilor) in limba lor.
#
# Datele vin in pachetul hdsatelit-ajutor (separat de enigma2, se actualizeaza prin feed cand se schimba textele), in
# DOSAR: index.json (capitolele, paginile, tabelul ecran -> pagina, textele din jur in cele 13 limbi), <limba>.dat
# (paginile, fiecare comprimata separat cu dictionarul de la inceputul fisierului; locul ei in index.json) si
# cauta-<limba>.dat (cuvintele fiecarei pagini, pentru cautare). Le scrie unealta site-ului, din aceeasi sursa ca
# paginile lui de ajutor. Fara pachet, ecranele
# spun ca ajutorul nu e instalat (TEXT_LIPSA) si nimic altceva nu se schimba.
#
# Folosesc modulul: tasta HELP pe orice ecran (porneste(), din mytest.py: o legare globala a tastelor, cu prioritatea
# imediat dupa navigator si HbbTV, care o primesc intai cat sunt pe ecran), ecranele Screens/HdsAjutor.py („Ajutor” din
# meniul principal: capitolele, paginile, cautarea) si pagina web /help (HdsWebControl/ajutor_web.py).
#
# Ecranul -> pagina (pagina_ecranului): numele clasei ecranului si ale bazelor ei, cheia setup.xml a ecranului Setup,
# intrarea de meniu care l-a deschis (meniul de dedesubt are cursorul pe ea), argumentul cu care s-a deschis (felul
# scanarii, repornirea, ghidul multiplu), cheia submeniului; rezerva: pagina meniului de dedesubt, apoi cuprinsul.
#
# Nimic nu se incarca pana la prima folosire (fara cost la pornire, la zap sau in meniu); fisierul nu importa nimic
# din enigma2 la incarcare, deci merge si in probele de pe PC.

import io
import json
import os
import re
import zlib

try:
	_
except NameError:
	def _(text):
		return text

DOSAR = "/usr/share/hdsatelit-ajutor"
# imediat dupa -0x7FFFFFFF (navigatorul, HbbTV, culegerea canalelor si captura le leaga acolo si iau tastele cat
# sunt pe ecran), inaintea oricarei harti de taste a ecranelor
PRIORITATE_TASTE = -0x7FFFFFFE
KEY_HELP = 138
FLAG_MAKE = 0
CAUTARE_MAXIM = 60
LIMBI_TEXT_IMPLICIT = ("ro", "en")

# ecranele peste care HELP nu deschide nimic: receptorul e in standby (televizorul poate fi stins)
FARA_AJUTOR = ("Standby", "StandbySummary")

def N_(text):
	"""Marcaj pentru catalog; limba mesajului se alege la folosire, din dictionar."""
	return text


# mesajul de pe ecran cand pachetul ajutorului lipseste (index.json are textele, dar aici nu e niciun index)
TEXT_LIPSA = {
	"ro": N_("Ajutorul nu e instalat pe acest receptor."),
	"en": "The help is not installed on this receiver.",
	"de": "Die Hilfe ist auf diesem Receiver nicht installiert.",
	"fr": "L'aide n'est pas installée sur ce récepteur.",
	"es": "La ayuda no está instalada en este receptor.",
	"it": "L'aiuto non è installato su questo ricevitore.",
	"hu": "A súgó nincs telepítve ezen a vevőn.",
	"cs": "Nápověda není v tomto přijímači nainstalována.",
	"pl": "Pomoc nie jest zainstalowana w tym odbiorniku.",
	"pt": "A ajuda não está instalada neste recetor.",
	"nl": "De help is niet geïnstalleerd op deze ontvanger.",
	"ru": "Справка не установлена на этом приёмнике.",
	"tr": "Yardım bu alıcıda kurulu değil.",
}
# textele din jur cand index.json nu le are (pachet mai vechi decat codul) sau cand pachetul lipseste: atunci ecranul
# tastelor (HELP) si cautarea le cer tot de aici, iar fara ele aratau cheia (indemn_pagina, tastele_ecranului pe ALBASTRU:
# proba REL8 pe receptorul de proba, 0.7.7 fara hdsatelit-ajutor, 17.11.2026). Toate cheile ecranelor si ale paginii web,
# ca in index.json 2026.11.17.
TEXTE_REZERVA = {
	"ro": {"ajutor": "Ajutor", "inchide": "Închide", "cuprins": "Cuprins", "cauta": "Caută",
		"taste": _("Tastele acestui ecran"), "pagina_din": "Pagina %d din %d", "pagini_n": "%d pagini",
		"gasite_n": "%d găsite", "tastele_ecranului": "Tastele ecranului",
		"indemn_pagina": "Sus/Jos: rândul · Stânga/Dreapta: pagina", "indemn_legatura": "OK: deschide pagina legată",
		"cauta_titlu": "Caută în ajutor", "nimic_gasit": "Nicio pagină nu se potrivește cu căutarea.",
		"fara_pagina": "Ecranul acesta nu are încă o pagină de ajutor. Alege din cuprins.",
		"pagina_lipsa": "Pagina nu se găsește în ajutor.", "cand": "Când o schimbi", "din_fabrica": "Din fabrică",
		"valori": "Valori", "in_engleza": "Ajutorul nu e tradus încă în limba ta: îl vezi în engleză."},
	"en": {"ajutor": "Help", "inchide": "Close", "cuprins": "Contents", "cauta": "Search",
		"taste": _("Keys on this screen"), "pagina_din": "Page %d of %d", "pagini_n": "%d pages",
		"gasite_n": "%d found", "tastele_ecranului": "Screen keys",
		"indemn_pagina": "Up/Down: row · Left/Right: page", "indemn_legatura": "OK: open the linked page",
		"cauta_titlu": "Search the help", "nimic_gasit": "No page matches the search.",
		"fara_pagina": "This screen does not have a help page yet. Choose one from the contents.",
		"pagina_lipsa": "The page is not in the help.", "cand": "When to change it", "din_fabrica": "Default",
		"valori": "Values", "in_engleza": "The help is not translated into your language yet, so you see it in English."},
}


def _jurnal(text):
	print("[HdsAjutor] %s" % text)


# ------------------------------------------------------------------ textul de cautare
# ACEEASI functie ca fa_ajutor_receptor.py normalizeaza (proba le compara): litere mici, fara diacritice, orice alt semn
# decat litere si cifre devine spatiu. Fara unicodedata (pachet separat in imagine).
_FARA_SEMNE = {}
for _din, _in in (("ăâáàäãåā", "a"), ("îíìïī", "i"), ("șşśš", "s"), ("țţť", "t"), ("éèëêěē", "e"), ("óòöôõőø", "o"),
		("úùüûůűū", "u"), ("çćč", "c"), ("ñńň", "n"), ("ýÿ", "y"), ("žźż", "z"), ("ř", "r"), ("ď", "d"), ("ğ", "g"),
		("ł", "l"), ("ı", "i"), ("ß", "ss")):
	for _c in _din:
		_FARA_SEMNE[ord(_c)] = _in


def normalizeaza(text):
	t = (text or "").lower().translate(_FARA_SEMNE)
	return " ".join("".join(c if c.isalnum() else " " for c in t).split())


# ------------------------------------------------------------------ datele
_tinut = {"dosar": None, "semn": None, "index": None, "dictionare": {}}


def dosar():
	return DOSAR


def _semn(cale):
	try:
		s = os.stat(cale)
		return (s.st_mtime, s.st_size)
	except OSError:
		return None


def index():
	"""index.json al pachetului (tinut in memorie cat nu se schimba fisierul), sau None cand pachetul lipseste ori
	fisierul e stricat"""
	cale = os.path.join(dosar(), "index.json")
	semn = _semn(cale)
	if semn is None:
		_tinut.update(dosar=None, semn=None, index=None, dictionare={})
		return None
	if _tinut["semn"] == semn and _tinut["dosar"] == dosar() and _tinut["index"] is not None:
		return _tinut["index"]
	try:
		with io.open(cale, encoding="utf-8") as f:
			idx = json.load(f)
		if not isinstance(idx, dict) or not idx.get("pagini") or not idx.get("capitole"):
			raise ValueError("index fara pagini")
	except Exception as e:
		_jurnal("index.json: %s" % e)
		idx = None
	_tinut.update(dosar=dosar(), semn=semn, index=idx, dictionare={})
	return idx


def instalat():
	return index() is not None


def versiune():
	idx = index()
	return (idx or {}).get("versiune") or ""


def limba_interfetei():
	"""codul de doua litere al limbii interfetei („ro”, „en”, „de” ...), „ro” cand nu se poate afla"""
	try:
		from Components.Language import language
		cod = (language.getLanguage() or "").split("_")[0].lower()
	except Exception:
		cod = ""
	return cod or "ro"


def limba_ui(limba=None):
	"""limba textelor din jur: limba interfetei daca e una dintre cele 13, altfel engleza"""
	limba = limba or limba_interfetei()
	idx = index() or {}
	if limba in (idx.get("limbi") or TEXT_LIPSA):
		return limba
	return "en"


def limba_text(limba=None):
	"""limba paginilor: a interfetei cand paginile o au (romana, engleza), altfel engleza"""
	limba = limba or limba_interfetei()
	idx = index() or {}
	limbi = idx.get("limbi_text") or LIMBI_TEXT_IMPLICIT
	return limba if limba in limbi else ("en" if "en" in limbi else limbi[0])


def in_engleza(limba=None):
	"""True cand paginile se arata in alta limba decat a interfetei"""
	limba = limba or limba_interfetei()
	return limba_text(limba) != limba


def text_cu(cheie, limba, valori):
	"""text(cheie) % valori, fara sa poata cadea: un index de ajutor lipsa sau vechi (fara cheie, sau cu alte locuri de
	format) facea TypeError in ecranul ajutorului si oprea interfata (rafejo, Vu+ Uno4K SE, 0.7.3, 11.11.2026: tasta Help,
	„not all arguments converted” la pagina_din). Se incearca limba, engleza, romana si rezerva; la urma valorile goale."""
	if not isinstance(valori, tuple):
		valori = (valori,)
	limba = limba_ui(limba)
	texte = (index() or {}).get("texte") or {}
	for L in (limba, "en", "ro"):
		for t in ((texte.get(L) or {}).get(cheie), (TEXTE_REZERVA.get(L) or {}).get(cheie)):
			if t:
				try:
					return t % valori
				except (TypeError, ValueError, KeyError):
					pass
	return u" ".join(u"%s" % v for v in valori)


def text(cheie, limba=None):
	"""un text din jurul paginilor, in limba interfetei (rezerva: engleza, apoi romana, apoi cheia)"""
	limba = limba_ui(limba)
	if cheie == "lipsa":
		return TEXT_LIPSA.get(limba) or TEXT_LIPSA["en"]
	texte = (index() or {}).get("texte") or {}
	for L in (limba, "en", "ro"):
		t = (texte.get(L) or {}).get(cheie) or (TEXTE_REZERVA.get(L) or {}).get(cheie)
		if t:
			return t
	return cheie


def capitole(limba=None):
	"""[{"i", "cod", "adresa", "titlu", "pagini": [index]}] in ordinea capitolelor; paginile dupa titlu, ca pe site"""
	idx = index()
	if not idx:
		return []
	L = limba_text(limba)
	rez = []
	for i, c in enumerate(idx["capitole"]):
		pagini = sorted(c.get("pagini") or [], key=lambda p: (titlu_pagina(p, L) or "").lower())
		rez.append({"i": i, "cod": c.get("cod") or "", "adresa": c.get("adresa") or "",
			"titlu": (c.get("t") or {}).get(L) or (c.get("t") or {}).get("ro") or "", "pagini": pagini})
	return rez


def numar_pagini():
	return len((index() or {}).get("pagini") or [])


def _pagina_index(i):
	idx = index()
	if not idx or not isinstance(i, int) or not 0 <= i < len(idx["pagini"]):
		return None
	return idx["pagini"][i]


def titlu_pagina(i, limba=None):
	p = _pagina_index(i)
	if p is None:
		return ""
	L = limba_text(limba) if limba not in ("ro", "en") else limba
	return (p.get("t") or {}).get(L) or (p.get("t") or {}).get("ro") or ""


def capitol_pagina(i):
	p = _pagina_index(i)
	return p.get("cap") if p else None


def cheie_pagina(i):
	"""„capitol/pagina”, ca adresa paginii pe site"""
	p = _pagina_index(i)
	return p.get("c") if p else None


def index_cheie(cheie):
	idx = index()
	if not idx or not cheie:
		return None
	cheie = cheie.strip("/")
	for i, p in enumerate(idx["pagini"]):
		if p.get("c") == cheie:
			return i
	return None


def cai_web(i):
	p = _pagina_index(i)
	return list(p.get("web") or []) if p else []


def adresa_online(i, limba=None):
	"""adresa paginii pe site (cu poze), in limba paginilor"""
	idx = index() or {}
	ch = cheie_pagina(i)
	if not ch:
		return ""
	site = (idx.get("site") or "https://stb.hdsatelit.com").rstrip("/")
	return "%s%s/ajutor/%s/" % (site, "" if limba_text(limba) == "ro" else "/en", ch)


def _dictionar(L):
	idx = index()
	if L in _tinut["dictionare"]:
		return _tinut["dictionare"][L]
	loc = (idx.get("dictionar") or {}).get(L) or [0, 0]
	zd = b""
	if loc[1]:
		with open(os.path.join(dosar(), "%s.dat" % L), "rb") as f:
			f.seek(loc[0])
			zd = f.read(loc[1])
	_tinut["dictionare"][L] = zd
	return zd


def pagina(i, limba=None):
	"""Textul unei pagini: {"t": titlu, "p": [[parte, [element]]]}, sau None. Elementele, dupa parte (ultimul camp e
	pagina legata sau -1):
	  la_ce_foloseste, cum_ajungi, ce_vezi, diferente_receptoare, legat_de: [text, legatura]
	  randuri:    [nume, valori, din_fabrica, ce_face, cand_o_schimbi, legatura]
	  taste:      [tasta, ce_face, legatura]
	  pas_cu_pas: [titlu, [pasi], legatura]
	  probleme:   [problema, solutie, legatura]
	Se citeste numai pagina ceruta (locul ei din index.json), nimic tinut in memorie."""
	p = _pagina_index(i)
	if p is None:
		return None
	L = limba_text(limba) if limba not in ("ro", "en") else limba
	loc = (p.get("poz") or {}).get(L)
	if not loc:
		return None
	try:
		zd = _dictionar(L)
		with open(os.path.join(dosar(), "%s.dat" % L), "rb") as f:
			f.seek(loc[0])
			b = f.read(loc[1])
		d = zlib.decompressobj(zlib.MAX_WBITS, zd) if zd else zlib.decompressobj()
		pg = json.loads((d.decompress(b) + d.flush()).decode("utf-8"))
		if not isinstance(pg, dict) or not isinstance(pg.get("p"), list):
			raise ValueError("pagina fara parti")
		return actualizeaza_taste(pg, context_pagina(i), pagina_key=cheie_pagina(i))
	except Exception as e:
		_jurnal("pagina %s (%s): %s" % (i, L, e))
		return None


def context_pagina(i):
	from Components.HdsTasteRapide import CONTEXTE_ECRANE
	if (cheie_pagina(i) or "").endswith("/sagetile-sus-si-jos-la-privit"):
		return "live"
	e = (index() or {}).get("ecrane") or {}
	for clasa, context in CONTEXTE_ECRANE.items():
		if clasa == "ConfigListScreen":
			continue
		if i in (e.get("clase") or {}).get(clasa, []):
			return context
	# A concrete page keeps its own keys, even when also indexed as generic settings.
	if any(i in pagini for clasa, pagini in (e.get("clase") or {}).items() if clasa != "ConfigListScreen"):
		return None
	if i in (e.get("setup") or {}).values():
		return "setup"
	if i in (e.get("meniuri") or {}).values():
		return "menu"
	if i in (e.get("clase") or {}).get("ConfigListScreen", []):
		return "setup"
	return None


def context_ajutor(dialog):
	"""Keep a known screen's page ahead of the generic ConfigListScreen contract."""
	from Components import HdsTasteRapide as T
	context = T.context_ecran(dialog)
	nume = _clase(dialog)
	if context == "setup" and "ConfigListScreen" in nume:
		# Explicit key profiles still apply, including the user's personal profile.
		if not any(n != "ConfigListScreen" and n in T.CONTEXTE_ECRANE for n in nume):
			clase = ((index() or {}).get("ecrane") or {}).get("clase") or {}
			if any(clase.get(n) for n in nume if n != "ConfigListScreen"):
				return None
	return context


def actualizeaza_taste(pg, context=None, dialog=None, config=None, pagina_key=None):
	"""Textul pachetului de ajutor urmeaza profilul instalat, inclusiv cu pachet vechi."""
	from Components import HdsTasteRapide as T
	if config is None:
		try:
			from Components.config import config
		except ImportError:
			config = T.config_fabrica()
	context = context_ajutor(dialog) if dialog is not None else context
	pagina_key = pagina_key or (pg or {}).get("taste_pagina") or ""
	if pagina_key and pg is not None and not pg.get("taste_acces_corectat"):
		lista_lung = (T.actiune_efectiva("subtitle_short", config) != "subtitle"
			and T.actiune_efectiva("subtitle_long", config) == "subtitle")
		def acces(e):
			if isinstance(e, list):
				return [acces(x) for x in e]
			if (isinstance(e, str) and not pagina_key.endswith("/telecomanda-televizorului")
				and "Pornește-o cu SUBT" not in e):
				return re.sub(r"\b(SUBT(?:ITLE)?)\b(?! \()",
					lambda m: m.group(1) + (" " + _("(apăsare lungă)") if lista_lung else ""), e)
			return e
		pg = dict(pg, p=acces(pg.get("p", [])), taste_acces_corectat=True)
	if context is None:
		if pagina_key.endswith("/search-settings") and pg is not None:
			def cautare(e):
				if isinstance(e, list):
					return [cautare(x) for x in e]
				if isinstance(e, str) and "MENU" in e and re.search(r"închide tot|closes all", e):
					return _("MENU închide căutarea. În setări, MENU arată valorile setării; EXIT revine.")
				return e
			return dict(pg, p=cautare(pg.get("p", [])))
		return pg
	stare = {}
	if context in ("live", "radio", "timeshift") and dialog is not None:
		stare["pip"] = bool(getattr(getattr(dialog, "session", None), "pipshown", False))
		try:
			from Screens.InfoBar import hdsHbbtvDisponibil
			stare["hbbtv"] = hdsHbbtvDisponibil(dialog)
		except ImportError:
			pass
	profil = T.profil_context("setup" if context == "button_setup" else context, config, **stare)
	texte = dict((r["key"], r["text_short"]) for r in profil)

	def descrie(chei):
		return "; ".join("%s: %s" % (k.upper(), texte[k]) for k in chei) + "."

	def revizuieste(text):
		if not isinstance(text, str):
			return text
		if pagina_key.endswith("/ecranul-radio"):
			if re.search(r"GALBEN|ALBASTRU|YELLOW|BLUE", text):
				from Components import HdsRadioSetari as Radio
				return _(Radio.DESCRIERI["taste_colorate"])
			if re.search(r"(?:celor 8 rânduri|eight rows|8 rows)", text):
				return _("Setările includ și alegerea comenzilor colorate ale radioului.")
		# Numerele meniului raman valabile: arborele nu se schimba in aceasta fisa.
		if context == "menu" and re.search(r"MENU.*(?:închide|inchide|closes)", text):
			return descrie(("menu",))
		chei = []
		for k, expresie in (("fav", r"\bFAV\b"), ("info", r"\bINFO\b"), ("epg", r"\bEPG\b"),
			("subtitle", r"\bSUBT(?:ITLE)?\b"), ("green", r"\b(?:VERDE|GREEN)\b|tasta verde"),
			("yellow", r"\b(?:GALBEN|YELLOW)\b|tasta galben"), ("blue", r"\b(?:ALBASTRU|BLUE)\b|tasta albastr")):
			if re.search(expresie, text) and context in ("live", "radio", "timeshift", "movie_list", "channel_list", "menu"):
				chei.append(k)
		if context == "channel_list" and re.search(r"OK.*(?:lung|ținut|tinut|held|long)", text):
			return "OK " + T.text_actiune(T.sens_tasta(context, "ok", True, config)) + "."
		if context == "movie_list" and re.search(r"STOP|Oprești redarea|Opresti redarea", text):
			return "STOP: " + T.text_actiune(T.sens_tasta("movie", "stop", config=config)) + "."
		if context in ("live", "radio") and re.search(r"(?:SUS|JOS|săge).*lista (?:TV|radio)", text):
			return descrie(("up", "down"))
		return descrie(chei) if chei else text

	def element(e):
		return [element(x) if isinstance(x, list) else revizuieste(x) for x in e]

	rez = dict(pg or {"t": T.text_actiune("help"), "p": []})
	pagina_key = pagina_key or rez.get("taste_pagina") or ""
	parti = [[nume, [element(e) for e in elemente]] for nume, elemente in rez.get("p", []) if nume != "taste"]
	for parte, randuri in parti:
		if parte != "randuri":
			continue
		for rand in randuri:
			if len(rand) < 6:
				continue
			label = normalizeaza(str(rand[0]))
			if "sagetile sus si jos" in label or ("arrow" in label and "watch" in label):
				rand[1] = ", ".join(_(t) for t in ("Lista modului curent", "Sus lista radio, jos lista TV",
					"Sus lista TV, jos lista radio", "Ambele deschid lista TV", "Ambele deschid lista radio",
					"Schimbă canalul (sus: următorul)", "Schimbă canalul (sus: anteriorul)"))
				rand[2] = _("Lista modului curent")
				rand[3] = _("Din fabrică, ambele deschid lista modului curent, fără să schimbe recepția.")
			if "oprirea unui film" in label or ("stop" in label and "movie" in label):
				rand[2] = T.text_actiune("movielist")
	if pagina_key.endswith("/ecranul-radio"):
		from Components import HdsRadioSetari as Radio
		valori = lambda k: ", ".join(_(t) for _v, t in Radio.ALEGERI.get(k, ())) if k not in Radio.DA_NU else _("Yes") + ", " + _("No")
		fabrica = lambda k: (_("Yes") if Radio.IMPLICITE[k] else _("No")) if k in Radio.DA_NU else _(Radio.text_alegere(k, Radio.IMPLICITE[k]))
		noi = [[_(Radio.ETICHETE[k]), valori(k), fabrica(k), _(Radio.DESCRIERI[k]), "", -1] for k in Radio.ORDINE]
		parti = [[p, noi if p == "randuri" else r] for p, r in parti]
	if context == "button_setup":
		# Acest ecran are acum si apasari scurte si pluginuri instalate.
		# pe randurile sagetilor: schimbarea canalului si volumul (cererea lui Ozgur, 11.11.2026)
		sageti = {"up_short": _("Poți alege și Canalul următor sau Canalul anterior."),
			"down_short": _("Poți alege și Canalul următor sau Canalul anterior."),
			"left_short": _("Poți alege și Mai tare sau Mai încet, ca tastele de volum."),
			"right_short": _("Poți alege și Mai tare sau Mai încet, ca tastele de volum.")}
		parti = [["la_ce_foloseste", [[_("Alegi funcția tastelor și pluginurile instalate. VERDE salvează, ROȘU sau EXIT anulează."), -1]]],
			["randuri", [[T.text_tasta(k, text), _("Funcțiile tastelor și pluginurile instalate"),
				T.text_actiune(T.FUNCTII_OBISNUITE.get(k, T.VALORI_IMPLICITE[k])), sageti.get(k, ""), "", -1]
				for k, text in T.SCURTE + T.BUTOANE]]]
	rez["p"] = [["taste", T.taste_ajutor(context, config, **stare)]] + parti
	rez["taste_context"] = context
	rez["taste_contract"] = profil
	rez["taste_pagina"] = pagina_key
	return rez


def legaturi(pg):
	"""paginile legate dintr-o pagina, in ordinea in care apar, fara repetari"""
	rez = []
	for _parte, elemente in (pg or {}).get("p") or []:
		for e in elemente:
			if isinstance(e, list) and e and isinstance(e[-1], int) and e[-1] >= 0 and e[-1] not in rez:
				rez.append(e[-1])
	return rez


def cauta(intrebare, limba=None, maxim=CAUTARE_MAXIM):
	"""Paginile care au toate cuvintele intrebarii (fiecare ca inceput de cuvant, fara diacritice): [index], cele cu
	cuvintele in titlu intai, apoi dupa cate cuvinte se potrivesc intreg. Cuvintele de o litera nu se cauta (in afara
	cifrelor)."""
	idx = index()
	cuvinte = [w for w in normalizeaza(intrebare).split() if len(w) > 1 or w.isdigit()]
	if not idx or not cuvinte:
		return []
	L = limba_text(limba) if limba not in ("ro", "en") else limba
	try:
		with open(os.path.join(dosar(), "cauta-%s.dat" % L), "rb") as f:
			text_cautare = zlib.decompress(f.read()).decode("utf-8")
	except Exception as e:
		_jurnal("cautarea (%s): %s" % (L, e))
		return []
	gasite = []
	for rand in text_cautare.split("\n"):
		parti = rand.split("\t")
		if len(parti) != 3 or not parti[0].isdigit():
			continue
		titlu, corp = " " + parti[1] + " ", " " + parti[2] + " "
		scor = 0
		for w in cuvinte:
			in_titlu = (" " + w) in titlu
			in_corp = (" " + w) in corp
			if not in_titlu and not in_corp:
				scor = None
				break
			scor += (10 if in_titlu else 0) + (2 if (" " + w + " ") in corp or (" " + w + " ") in titlu else 1)
		if scor is not None:
			gasite.append((-scor, int(parti[0])))
	gasite.sort()
	return [i for _s, i in gasite[:maxim]]


# ------------------------------------------------------------------ ecranul -> pagina
def _clase(obj):
	try:
		return [c.__name__ for c in type(obj).__mro__]
	except Exception:
		return []


def _intrare_meniu(dialog):
	"""entryID-ul intrarii pe care sta cursorul unui ecran Menu (Screens/Menu.py), sau None"""
	if dialog is None or "Menu" not in _clase(dialog):
		return None
	try:
		x = dialog._intrareCurenta()
		return x[2] if x else None
	except Exception:
		return None


def _pagina_meniu(dialog, e):
	"""pagina unui ecran Menu: submeniul dupa cheia lui, meniul principal dupa clasa"""
	nume = _clase(dialog)
	if "Menu" not in nume:
		return None
	nod = getattr(dialog, "parentNode", None)
	cheie = nod.get("key") if nod is not None and hasattr(nod, "get") else None
	if "MainMenu" in nume or cheie == "mainmenu":
		lista = (e.get("clase") or {}).get("MainMenu") or []
		return lista[0] if lista else None
	return (e.get("meniuri") or {}).get(cheie)


def pagina_ecranului(dialog, dedesubt=()):
	"""Pagina de ajutor a ecranului `dialog` (indexul ei) sau None (atunci: cuprinsul). `dedesubt` = ecranele de sub
	el, de la cel mai apropiat (session.dialog_stack intors)."""
	idx = index()
	if not idx or dialog is None:
		return None
	e = idx.get("ecrane") or {}
	dedesubt = list(dedesubt or ())
	# bara a doua (ecran fara stiva, pus de bara de canale): cand e pe ecran, pagina ei
	a_doua = getattr(dialog, "secondInfoBarScreen", None)
	if a_doua is not None and getattr(a_doua, "shown", False):
		dedesubt.insert(0, dialog)
		dialog = a_doua
	nume = _clase(dialog)
	if "Menu" in nume:
		i = _pagina_meniu(dialog, e)
		if i is not None:
			return i
	if "Setup" in nume:
		i = (e.get("setup") or {}).get(getattr(dialog, "setup", None))
		if i is not None:
			return i
	intrare = _intrare_meniu(dedesubt[0]) if dedesubt else None
	din_meniu = (e.get("intrari") or {}).get(intrare) if intrare else None
	clase = e.get("clase") or {}
	# Generic settings are a fallback, even when their mixin comes first in the MRO.
	for n in [n for n in nume if n != "ConfigListScreen"] + [n for n in nume if n == "ConfigListScreen"]:
		lista = clase.get(n)
		if not lista:
			continue
		if len(lista) == 1:
			return lista[0]
		arg = (e.get("argumente") or {}).get(n)
		if arg:
			v = getattr(dialog, arg[0], None)
			if v is not None and ("%s" % v) in arg[1]:
				return arg[1]["%s" % v]
		if din_meniu in lista:
			return din_meniu
		return lista[0]
	if din_meniu is not None:
		return din_meniu
	# rezerva: pagina celui mai apropiat meniu de dedesubt care are pagina (randurile lui descriu si ecranul acesta)
	for d in dedesubt:
		i = _pagina_meniu(d, e)
		if i is not None:
			return i
	return None


# ------------------------------------------------------------------ tasta HELP
def _ecranStrainCuHelp(d):
	"""True cand ecranul de sus e al unui plugin strain (are o harta facuta de codul pluginului, Components/ActionMap.py
	_hartaStraina, sau clasa lui e dintr-un plugin din afara imaginii) si are o harta legata acum care da HELP unei actiuni
	a lui (HelpableScreen, displayHelp / displayHelpLong din HelpActions.straine). Atunci HELP e al pluginului, ca in
	OE-Alliance. Ecranele noastre si pluginurile imaginii: False, ajutorul imaginii ramane. Orice nelamurire: False."""
	try:
		from Components.ActionMap import ActionMap, SUFIX_STRAINE
		harti = [v for v in d.values() if isinstance(v, ActionMap) and getattr(v, "bound", False)]
		if not harti:
			return False
		if not any(getattr(h, "straine", False) for h in harti):
			import sys
			modul = sys.modules.get(type(d).__module__)
			cale = (getattr(modul, "__file__", None) or "").replace("\\", "/")
			if "/Plugins/" not in cale:
				return False
			from Components.HdsPluginuriImagine import pluginImagine
			if pluginImagine(cale):
				return False
		from Tools.KeyBindings import queryKeyBinding
		for h in harti:
			contexte = list(h.contexts)
			if getattr(h, "straine", False):
				contexte += [c + SUFIX_STRAINE for c in h.contexts]
			oprite = getattr(h, "disbledActions", ())
			for ctx in contexte:
				for actiune in h.actions:
					if actiune in oprite:
						continue
					for tasta, _steaguri in queryKeyBinding(ctx, actiune):
						if tasta == KEY_HELP:
							return True
	except Exception as e:
		_jurnal("tasta HELP, ecranul strain: %s" % e)
	return False


class _Tasta(object):
	"""Legarea globala a tastei HELP: pe orice ecran deschide pagina lui de ajutor (Screens/HdsAjutor.py)."""

	def __init__(self, session):
		self.session = session
		self.prinsa = False

	def __call__(self, cod, steag):
		if cod != KEY_HELP:
			return 0
		if steag != FLAG_MAKE:
			# ridicarea si repetarea tastei apasate de noi nu mai merg la ecranele de dedesubt
			return 1 if self.prinsa else 0
		self.prinsa = False
		try:
			s = self.session
			d = s.current_dialog
			nume = _clase(d)
			if d is None or any(n in FARA_AJUTOR for n in nume):
				return 0
			if any(n.startswith("HdsAjutor") for n in nume):
				return 0
			if _ecranStrainCuHelp(d):
				# ecranul unui plugin strain care leaga el insusi HELP: tasta ajunge la plugin (displayHelp,
				# displayHelpLong), ca in OE-Alliance; apasarea, tinerea si eliberarea trec toate (prinsa ramane False)
				return 0
			dedesubt = [x[0] for x in reversed(getattr(s, "dialog_stack", None) or [])]
			from Screens.HdsAjutor import deschideDinEcran
			deschideDinEcran(s, d, dedesubt)
			self.prinsa = True
			return 1
		except Exception as e:
			_jurnal("tasta HELP: %s" % e)
			return 0


_legata = [None]


def porneste(session):
	"""Leaga tasta HELP pentru toate ecranele (o data, din mytest.py). Nu citeste nimic de pe disc."""
	if _legata[0] is not None:
		return
	from enigma import eActionMap
	t = _Tasta(session)
	eActionMap.getInstance().bindAction("", PRIORITATE_TASTE, t)
	_legata[0] = t
