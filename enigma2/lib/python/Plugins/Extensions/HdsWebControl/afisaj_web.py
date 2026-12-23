# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# afisaj_web.py: "Front display" in the web interface (HdsWebControl), the pair of the TV screen.
#
# On TV: Menu > Settings > System and devices > Front display (Screens/HdsAfisaj.py). Here: same
# groups and choices (Components/HdsAfisajDate.py), each with the exact drawing of the 4 digits for the current
# value (or example), search, rotation list (order, duration, short label), short messages, wait, settings
# (scroll speed, day and night brightness, your text, time from another city), display clocks (timer, stopwatch)
# and "Character" mode (its settings and expressions, each animated on the page and passed once to the actual display
# on click), from the same logic (Components/HdsAfisaj.py, Components/HdsAfisajPersonaj.py). The page
# creates the drawings from masks (same drawing as HdsAfisajLitere.svg), so the receiver only sends numbers.
# Changes are made on the page first; the actual display shows them immediately (preview, unsaved), and "Save"
# writes them once (one write to settings, not one per click).
#
# Routes (common gateway of HdsJsonResource; anything that changes something requires, with cookie, POST,
#   same origin and CSRF header): GET /api/display display status, settings, rotation list, groups (with
#   checked items) GET /api/display?grupa=<id> plus group choices, with drawings of the current value (or
#   example) GET /api/display?catalog=1 plus all choices (id, name, group, example drawing): search GET
#   /api/display?orase=1 plus time zones for "Time from another city" (several hundred; page requests them once)
#   POST /api/display-set?lista=..&evenimente=..&asteptare=..&viteza=..&luminozitate=..&luminozitate_noapte=..
#        &noapte_de_la=..&noapte_pana_la=..&text=..&personaj=..&personaj_ritm=..&personaj_noaptea=..
#                                                          saves and applies (any of them) POST
#   /api/display-set?personaj_arata=<expression> character expression once on display, now, without
#   saving POST /api/display-set?previzualizare=1&lista=..&asteptare=.. display shows
#   list, without saving POST /api/display-set?previzualizare=0 display returns to saved
#   list POST /api/display-set?functionare=ora|canal|stins old form (scripts)
#   POST /api/display-set?minutar=<minutes> | ?cronometru=starts|stops|zero
#        display clocks, on the spot, without saving
#   (not settings) GET /display page
#
# Page labels, notes and script messages pass through _t() (LABELS, NOTE, TEXTE_JS and, for the character,
# HdsAfisajPersonaj.ETICHETE_WEB instead of __P_<KEY>__), and lang is the receiver language; choice names,
# expression names and API messages come already translated from HdsAfisaj, HdsAfisajDate and
# HdsAfisajPersonaj. THREAD: render_GET / render_POST runs on thread enigma2; a group means at most a few dozen short
# reads (values from memory, tuner remembered 0,5 s); the catalog uses only examples and is remembered by language.
# The file imports nothing from enigma2 on load: PC tests provide their own modules (A, D).

LEGATURA = '<a href="/display">Afișajul din față</a>'
# page preview lasts without a new page request (the page refreshes it every 10s while it has unsaved changes):
# a page closed without "Save" or "Cancel" does not leave the display on the unsaved list
TERMEN_PREVIZUALIZARE_S = 120


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated at display time with _t()."""
	return text


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _a(A=None):
	if A is not None:
		return A
	from Components import HdsAfisaj
	return HdsAfisaj


def _d(D=None):
	if D is not None:
		return D
	from Components import HdsAfisajDate
	return HdsAfisajDate


def _p():
	from Components import HdsAfisajPersonaj
	return HdsAfisajPersonaj


def _esteColor(A):
	return bool(getattr(A, "colorConfigurabil", getattr(A, "esteColor", lambda: False))())


def _colorAlegere(A, D, d, f, v=None, color=None):
	"""Full text of the value or example, for color preview."""
	if not (_esteColor(A) if color is None else color):
		return {}
	from Components import HdsAfisajColor as C
	pereche = D.pereche(d, f, v.valoare(d)) if v is not None else None
	if pereche is None:
		pereche = D.pereche(d, f, D.exemplu(d, f))
	return {"color_text": C.textColor(pereche, 0, d.id, f.id)}


# ---------------------------------------------------------------- data

_VALORI = {}


def _valori(A):
	"""Reader of current values (same as the TV screen), with the display session started. Kept between
	requests so CPU percentage and network speed have the previous reading."""
	afisaj = getattr(A, "_afisaj", None)
	sesiune = afisaj.session if afisaj is not None else None
	v = _VALORI.get("v")
	if v is None or v.session is not sesiune or not isinstance(v, A.Valori):
		v = A.Valori(sesiune)
		_VALORI["v"] = v
	else:
		v.reimprospateaza()
	return v


def _desen(desen):
	return {"cadre": [list(c) for c in desen.cadre], "durate": list(desen.durate), "bucla": bool(desen.bucla)}


def _nota(D, d):
	"""Choice note: date note and cost of reading (same as on the TV)."""
	cost = getattr(D, "notaCost", None)
	parti = [_t(d.nota) if d.nota else "", cost(d) if cost is not None else ""]
	return " ".join(p for p in parti if p)


def _descriere(D, d, f):
	"""Text fields of a choice: name, format (only when date has multiple), short label that can go first
	(only when format does not already write it), and note."""
	are = getattr(D, "areEticheta", None)
	scurt = D.SCURT.get(d.id, "") if (are(d, f) if are is not None else D.SCURT.get(d.id)) else ""
	return {"id": D.idAlegere(d, f), "text": D.textAlegere(d, f), "data": _t(d.eticheta),
		"format": _t(f.eticheta) if len(d.formate) > 1 else "", "grupa": d.grupa, "scurt": scurt, "nota": _nota(D, d)}


def _intrare(A, D, v, i, viteza, color=None):
	desen, exemplu = v.desen(i.d, i.f, viteza)
	rez = _descriere(D, i.d, i.f)
	rez.update({"durata": i.durata, "durata_text": A.textDurata(i.durata), "eticheta": bool(i.eticheta),
		"desen": _desen(desen) if desen is not None else None, "exemplu": exemplu})
	rez.update(_colorAlegere(A, D, i.d, i.f, v, color))
	return rez


def _alegeri(A, D, alegeri, viteza, v=None, color=None):
	"""Rows of a group (or search) with the drawing of the current value, otherwise the example."""
	rez = []
	color = _esteColor(A) if color is None else color
	for d, f in alegeri:
		if v is None:
			desen, exemplu = D.desenExemplu(d, f, viteza), True
		else:
			desen, exemplu = v.desen(d, f, viteza)
		x = _descriere(D, d, f)
		x.update({"desen": _desen(desen) if desen is not None else None, "exemplu": exemplu})
		x.update(_colorAlegere(A, D, d, f, v, color))
		rez.append(x)
	return rez


_CATALOG = {}


def _limba():
	"""Receiver language for lang (e.g., "de" from "de_DE"); "ro" without readable language (PC tests)."""
	try:
		from Components.Language import language
		cod = (language.getLanguage() or "").split("_")[0].lower()
	except Exception:
		cod = ""
	if 2 <= len(cod) <= 3 and cod.isalpha():
		return cod
	return "ro"


def catalog(A=None, D=None, stare_curenta=None):
	"""Examples are kept in memory by language, speed, and temperature unit."""
	A, D = _a(A), _d(D)
	viteza = _viteza(A, stare_curenta)
	try:
		from Components import HdsVremea
		unitate = HdsVremea.setari().get("unitate", "C")
	except (ImportError, AttributeError, KeyError):
		unitate = "C"
	cheie = (_limba(), viteza, _esteColor(A), unitate)
	if cheie not in _CATALOG:
		_CATALOG.clear()
		_CATALOG[cheie] = _alegeri(A, D, D.toateAlegerile(), viteza)
	return _CATALOG[cheie]


def _viteza(A, stare_curenta=None):
	try:
		return int((stare_curenta if stare_curenta is not None else A.stare()).get("viteza") or 300)
	except (TypeError, ValueError):
		return 300


def _luminaAsteptare():
	"""Display brightness in standby (config.lcd.standby, Components/Lcd.py): the element, or None when the receiver does
	not have a display with adjustable brightness. On the color display, the lcd menu from the TV is not visible."""
	try:
		from Components.config import config
		e = getattr(config.lcd, "standby", None)
	except (ImportError, AttributeError):
		return None
	return e if e is not None and hasattr(e, "min") and hasattr(e, "max") else None


def _puneLuminaAsteptare(valoare):
	"""Writes brightness in standby; immediately visible only in standby (its notification sets the light), otherwise
	day light remains. Without adjustable display or number, nothing changes."""
	e = _luminaAsteptare()
	try:
		n = int(valoare)
	except (TypeError, ValueError):
		return
	if e is None:
		return
	e.value = max(e.min, min(e.max, n))
	e.save()
	try:
		from Components.config import config, configfile
		configfile.save()
		from Screens.Standby import inStandby
		if inStandby is None:
			config.lcd.bright.apply()
	except Exception as eroare:
		print("[afisaj_web] luminozitatea in asteptare: %s" % eroare)


def stare(A=None, D=None, grupa=None, cu_catalog=False, cu_orase=False, alegere_color=None):
	"""For GET /api/display. City time zones (several hundred) only with cu_orase: the page requests them once."""
	A, D = _a(A), _d(D)
	if alegere_color:
		d, f = D.alegere(alegere_color)
		if d is None or f is None or D.idAlegere(d, f) != alegere_color:
			raise ValueError(_t("Alegerea nu este validă."))
	s = A.stare()
	color = _esteColor(A)
	rez = {"result": True}
	rez.update(s)
	if color and not s.get("color"):
		rez["color"] = dict(latime=800, inaltime=480, browser=True)
	viteza = _viteza(A, s)
	v = _valori(A)
	lista = A.citesteLista(s["lista"])
	evenimente = A.citesteEvenimente(s["evenimente"])
	rez["lista_intrari"] = [_intrare(A, D, v, i, viteza, color) for i in lista]
	rez["presetari"] = D.presetari(color)
	ids_presetari = set(p.split("@")[0] for r in rez["presetari"] for p in r["lista"].split(","))
	rez["presetari_alegeri"] = _alegeri(A, D, [D.alegere(p) for p in sorted(ids_presetari)],
		viteza, color=color)
	rez["alegeri_setari"] = {
		"stapan_afisaj": [list(a) for a in A.alegeriStapanAfisaj()] if s.get("extensie_afisaj") else [],
		"control_afisaj": [list(a) for a in A.alegeriControlAfisaj()],
		"asteptare": [list(a) for a in A.alegeriAsteptare()],
		"viteza": [list(a) for a in A.alegeriViteza()],
		"luminozitate": [list(a) for a in A.alegeriLuminozitate()],
		"luminozitate_noapte": [list(a) for a in A.alegeriLuminozitateNoapte()],
		"noapte_de_la": [list(a) for a in A.alegeriNoapteDeLa()],
		"noapte_pana_la": [list(a) for a in A.alegeriNoaptePanaLa()],
		"minutar": [list(a) for a in A.alegeriMinutar()],
	}
	if s.get("mono_disponibil"):
		rez["alegeri_setari"]["mono_hds"] = [list(a) for a in A.alegeriMonocrom()]
	la = _luminaAsteptare()
	if la is not None:
		rez["lumina_asteptare"] = str(la.value)
		rez["alegeri_setari"]["lumina_asteptare"] = [[str(n), str(n)] for n in range(la.min, la.max + 1)]
	elif A.areLuminaPanou():
		rez["alegeri_setari"]["luminozitate_asteptare"] = rez["alegeri_setari"]["luminozitate"]
	if "luminozitate_asteptare" not in rez["alegeri_setari"]:
		rez.pop("luminozitate_asteptare", None)
	P = _p()
	if color:
		# value of our themes starts with their file; "#theme" = large theme (page previews it)
		rez["afisaj_hds"] = getattr(A, "AFISAJ_HDS", "HDSatelit/display/skin_display.xml")
		rez["alegeri_setari"]["tema_afisaj"] = [list(a) for a in A.alegeriTemaAfisaj()]
		rez["alegeri_setari"]["color_live"] = [list(a) for a in A.alegeriColorLive()]
		rez["alegeri_setari"]["color_osd_zoom"] = [list(a) for a in A.alegeriColorOsdZoom()]
		rez["alegeri_setari"]["color_osd_canal"] = [list(a) for a in A.alegeriColorOsdCanal()]
		rez["alegeri_setari"]["color_picon"] = [list(a) for a in A.alegeriColorPicon()]
		rez["alegeri_setari"]["color_bara"] = [list(a) for a in A.alegeriColorBara()]
		rez["alegeri_setari"]["color_animatii"] = [list(a) for a in A.alegeriColorAnimatii()]
	for cheie in P.CHEI:
		rez["alegeri_setari"][cheie] = [list(a) for a in P.ALEGERI[cheie]()]
	rez["personaj_expresii"] = P.pentruWeb()
	if color:
		from Components import HdsAfisajColor as C
		for expresie in rez["personaj_expresii"]:
			id_ = expresie["id"]
			e = P.expresie(id_)
			expresie["color_imagine"] = "afisaj-color/480x320/personaj/%s.png" % id_
			expresie["color_cadre"] = [C.pozaExpresie(e, n) for n in range(len(e.cadre))]
	if cu_orase:
		rez["alegeri_setari"]["oras"] = [[v, D.orasDinNume(t) if v else t] for v, t in A.alegeriOras()]
	rez["durate"] = [[dur, A.textDurata(dur)] for dur in A.DURATE]
	ids_lista = set(i.id() for i in lista)
	id_asteptare = A.ALEGERE_ASTEPTARE.get(s["asteptare"])
	grupe = []
	for g, nume in D.GRUPE:
		bifate = 0
		for d, f in D.alegeriGrupa(g):
			id_ = D.idAlegere(d, f)
			if (g == D.GRUPA_EVENIMENTE and d.id in evenimente and evenimente[d.id].id == f.id) or id_ in ids_lista \
					or id_ == id_asteptare:
				bifate += 1
		grupe.append([g, _t(nume), bifate])
	rez["grupe"] = grupe
	rez["grupa_evenimente"] = D.GRUPA_EVENIMENTE
	rez["grupa_asteptare"] = D.GRUPA_ASTEPTARE
	rez["asteptare_alegeri"] = dict(A.ALEGERE_ASTEPTARE)
	rez["max_lista"] = A.MAX_LISTA
	if grupa and grupa in [g for g, _n in D.GRUPE]:
		rez["grupa"] = grupa
		rez["alegeri"] = _alegeri(A, D, D.alegeriGrupa(grupa), viteza, v, color)
	if cu_catalog:
		rez["catalog"] = catalog(A, D, s)
	if color and alegere_color:
		from Components import HdsAfisajColor as C
		# Only the viewed choice, not the entire group or catalog.
		_png, _cale, revizie = C.cadruPrevizualizare(alegere=alegere_color, valori=v)
		rez["color_selectat"] = {"alegere": alegere_color, "revizie": revizie}
	return rez


MESAJ_FARA_ALEGERE = N_("Lipsește ce se schimbă: lista, evenimente, asteptare, viteza, luminozitate, "
	"luminozitate_noapte, noapte_de_la, noapte_pana_la, text, oras, control_afisaj, tema_afisaj, minutar, cronometru "
	"sau previzualizare.")
MESAJ_PREVIZUALIZARE = N_("Afișajul arată lista de pe pagină. Nu e salvată încă.")
MESAJ_FARA_PREVIZUALIZARE = N_("Afișajul arată din nou lista salvată.")
CHEI_SETEAZA = ("luminozitate_asteptare", "lista", "evenimente", "asteptare", "viteza", "luminozitate", "luminozitate_noapte", "noapte_de_la",
	"noapte_pana_la", "text", "functionare", "oras", "personaj", "personaj_ritm", "personaj_noaptea", "color_live",
	"color_picon", "color_osd_zoom", "color_osd_canal", "control_afisaj", "tema_afisaj", "color_bara", "color_animatii", "mono_hds", "stapan_afisaj",
	"color_tema")   # color_tema: theme choice from the tablet box (AFC1512A), without the display theme file


def seteaza(argumente, A=None, D=None):
	"""POST /api/display-set: a foreign value changes nothing."""
	A, D = _a(A), _d(D)
	if "personaj_arata" in argumente:
		# a character expression, once on the display, now (preview, no save)
		reusit, mesaj = A.arataExpresia(argumente.get("personaj_arata"))
		rez = stare(A, D)
		rez.update({"result": bool(reusit), "message": mesaj})
		return rez
	if "minutar" in argumente or "cronometru" in argumente:
		# display clocks: immediately, no save
		if "minutar" in argumente:
			reusit, mesaj = A.minutar(argumente.get("minutar"))
		else:
			reusit, mesaj = A.cronometru(argumente.get("cronometru"))
		rez = stare(A, D)
		rez.update({"result": bool(reusit), "message": mesaj})
		return rez
	if "previzualizare" in argumente:
		if argumente.get("previzualizare") == "0":
			A.previzualizeaza(None)
			mesaj = _t(MESAJ_FARA_PREVIZUALIZARE)
			reusit = True
		else:
			lista = argumente.get("lista", "")
			intrari, eroare = A.valideazaLista(lista)
			asteptare = argumente.get("asteptare")
			if asteptare is not None and asteptare not in A.ASTEPTARE:
				intrari, eroare = None, _t("Alegerea pentru așteptare nu există.")
			if eroare:
				reusit, mesaj = False, eroare
			else:
				A.previzualizeaza(A.scrieLista(intrari), asteptare, TERMEN_PREVIZUALIZARE_S)
				reusit, mesaj = True, _t(MESAJ_PREVIZUALIZARE)
		rez = stare(A, D)
		rez.update({"result": reusit, "message": mesaj})
		return rez
	valori = dict((k, argumente[k]) for k in CHEI_SETEAZA if k in argumente)
	if any(k.startswith("panou_") for k in argumente):
		from Components import HdsAfisajPagini as PP
		valori.update((k, argumente[k]) for k in PP.CHEI if k in argumente)
	leduri = {k: argumente[k] for k in argumente if k.startswith("led_")}
	if leduri:
		valori["leduri"] = leduri
	if "lumina_asteptare" in argumente and not valori:
		_puneLuminaAsteptare(argumente.get("lumina_asteptare"))
		# brightness chosen in display (day, night) is set again, as after A.seteaza
		af = getattr(A, "_afisaj", None)
		if af is not None and hasattr(af, "reporneste"):
			af.lumina = None
			af.reporneste()
		rez = stare(A, D)
		rez.update({"result": True, "message": _t("Salvat.")})
		return rez
	if not valori:
		rez = stare(A, D)
		rez.update({"result": False, "message": _t(MESAJ_FARA_ALEGERE)})
		return rez
	try:
		reusit, mesaj = A.seteaza(**valori)
	except Exception as eroare:
		import traceback
		print("[afisaj_web] salvarea afisajului: %s" % eroare)
		traceback.print_exc()
		return {"result": False, "message": _t("Setările afișajului nu au fost salvate (%s).") % eroare}
	if reusit and "lumina_asteptare" in argumente:
		_puneLuminaAsteptare(argumente.get("lumina_asteptare"))
	rez = stare(A, D)
	rez.update({"result": bool(reusit), "message": mesaj})
	return rez


def faraLegaturaDacaLipseste(pagina, A=None):
	"""Panel and /screens: link to /display remains only on a receiver with a front display; same decision as the
	entry in menu.xml (requires="HdsAfisaj")."""
	try:
		modul = _a(A)
		if modul.disponibil() or getattr(modul, "afisajConfigurabil", lambda: False)() or getattr(modul, "controaleLed", lambda **k: [])(citeste=False):
			return pagina
	except Exception as eroare:
		print("[afisaj_web] disponibil: %s" % eroare)
	# by address, not by text: page is translated into the receiver's language
	import re
	legatura = r'<a href="%s">[^<]*</a>' % re.escape(re.search(r'href="([^"]+)"', LEGATURA).group(1))
	return re.sub(legatura, "", re.sub("  " + legatura + "\n", "", pagina))


def argumente(request):
	"""Request arguments as text: {key: text}, no token; "text" preserves spaces, others
	trimmed. RULE 0 (until 1.0): all fields, integer value, no filter on key names."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie == "token":
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = u"%s" % v if cheie == "text" else (u"%s" % v).strip()
	return rez


def alegereColorCeruta(request):
	valori = request.args.get(b"alegere_color")
	if valori is None:
		return None
	if len(valori) != 1:
		raise ValueError(_t("Alegerea nu este validă."))
	valoare = valori[0].decode("ascii") if isinstance(valori[0], bytes) else valori[0]
	if not isinstance(valoare, str) or len(valoare) > 120:
		raise ValueError(_t("Alegerea nu este validă."))
	return valoare


def rute(baza, resource, A=None, D=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		"""GET /api/display: read-only."""

		def render_GET(self, request):
			try:
				a = argumente(request)
				return self._raspunde(request, stare(A, D, a.get("grupa"),
					a.get("catalog") == "1", a.get("orase") == "1", alegereColorCeruta(request)))
			except (ValueError, UnicodeError) as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 400)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class SeteazaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, seteaza(argumente(request), A, D))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class PaginaResource(resource.Resource):
		"""GET /display: "Front display" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

		def render_POST(self, request):
			from . import afisaj_tableta_web as TW
			rez = TW.raspunde(request)
			if rez is None:
				request.setResponseCode(405)
				return b""
			return rez

	class PostaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			from twisted.internet import threads
			from twisted.web.server import NOT_DONE_YET
			from Components.HdsAfisajSurse import salveazaPosta
			a = argumente(request)
			parola = (request.args.get(b"password") or [b""])[0]
			if isinstance(parola, bytes):
				try:
					parola = parola.decode("utf-8", "strict")
				except UnicodeError:
					return self._eroare(request, _t("Salvarea nu a reușit."), 400)
			def raspunde(rez):
				if not getattr(request, "_disconnected", False):
					request.write(self._raspunde(request, rez));request.finish()
			def gata(cale):
				ok, mesaj = _a(A).seteaza(panou_cont_posta=cale)
				raspunde({"result":ok,"message":mesaj})
			def eroare(f):
				raspunde({"result":False,"message":_t("Salvarea nu a reușit.")})
			threads.deferToThread(salveazaPosta, a.get("server", ""), a.get("username", ""),
				parola, a.get("port", "993")).addCallbacks(gata, eroare)
			return NOT_DONE_YET

	api = {
		b"display": StareResource(),
		b"display-set": SeteazaResource(),
		b"display-mail": PostaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same port as /watchdog and /cpu."""
	from . import afisaj_tableta_web as TW
	rez = TW.raspunde(request)
	if rez is not None:
		return rez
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
	if b"panou" in request.args:
		from . import afisaj_panou_web as PW
		return PW.raspunde(request, config_pagina, P._STIL_COMUN)
	if b"cadru" in request.args:
		return cadru(request)
	if b"imagine" in request.args:
		valori = request.args.get(b"imagine") or [b""]
		cale = valori[0].decode("ascii", "replace") if isinstance(valori[0], bytes) else valori[0]
		return imagine(request, cale)
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def cadru(request):
	"""PNG shared with LCD. Called only after authenticated page port. Client
	selects only an ID from the catalog and an existing frame, never a path.
	"""
	import hashlib
	import re
	from Components import HdsAfisajColor as C
	def argument(nume, implicit="", maxim=120):
		valori = request.args.get(nume.encode("ascii"), [implicit])
		if len(valori) != 1:
			raise ValueError("argument")
		v = valori[0].decode("ascii") if isinstance(valori[0], bytes) else valori[0]
		if not isinstance(v, str) or len(v) > maxim:
			raise ValueError("argument")
		return v
	try:
		if argument("cadru") != "1":
			raise ValueError("cadru")
		alegere, expresie, n = argument("alegere"), argument("expresie"), argument("n", "0", 3)
		# Theme and picon chosen on page, not saved: known values only.
		tema, picon = argument("tema", "", 20), argument("picon", "", 20)
		if (tema and tema not in _a().TEME_COLOR) or (picon and picon not in _a().VALORI["color_picon"]):
			raise ValueError("tema")
		if (tema or picon) and (alegere or expresie):
			raise ValueError("cadru")
		if not re.fullmatch(r"[0-9]{1,3}", n) or int(n) > 255 or (alegere and expresie):
			raise ValueError("cadru")
		n = int(n)
		if alegere:
			D = _d()
			d, f = D.alegere(alegere)
			if d is None or f is None or D.idAlegere(d, f) != alegere:
				raise ValueError("alegere")
		if expresie:
			e = _p().expresie(expresie)
			if e is None or n >= len(e.cadre):
				raise ValueError("expresie")
		elif n:
			raise ValueError("cadru")
	except (ValueError, TypeError, UnicodeError):
		request.setResponseCode(400)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return b"cerere nevalida"
	try:
		if tema or picon:
			date, _cale, revizie = C.cadruTema(tema or _a().temaColor(), picon or None, _valori(_a()))
		else:
			date, _cale, revizie = C.cadruPrevizualizare(alegere=alegere, expresie=expresie,
				cadru=n, valori=_valori(_a()) if alegere else None)
		if not isinstance(date, bytes) or len(date) > 2 * 1024 * 1024 or not date.startswith(b"\x89PNG\r\n\x1a\n"):
			raise ValueError("PNG")
	except Exception:
		request.setResponseCode(503)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return b"cadrul nu este disponibil"
	etag = ('"' + hashlib.sha256(date).hexdigest() + '"').encode("ascii")
	request.setHeader(b"content-type", b"image/png")
	request.setHeader(b"cache-control", b"private, no-cache")
	request.setHeader(b"etag", etag)
	vechi = request.getHeader("if-none-match") if hasattr(request, "getHeader") else None
	if vechi == etag or vechi == etag.decode("ascii"):
		request.setResponseCode(304)
		return b""
	return date


def imagine(request, cale):
	"""PNG only from local display catalog, after page port."""
	import os
	import re
	from Components import HdsAfisajColor as C
	potrivire = r"^afisaj-color/(480x320|400x240)/(personaj/[a-z0-9_]+|stari/[0-9]{2})\.png$"
	date, fisier, tip = None, None, b"image/png"
	if re.fullmatch(potrivire, cale):
		baza = os.path.realpath(C.DOSAR)
		local = os.path.realpath(os.path.join(os.path.dirname(baza), cale))
		if local.startswith(baza + os.sep):
			fisier = local
	elif cale == "picon":
		fisier = getattr(getattr(_a(), "_afisaj", None), "_picon", None)
	if fisier:
		try:
			with open(fisier, "rb") as f:
				date = f.read(2 * 1024 * 1024 + 1)
			if len(date) > 2 * 1024 * 1024:
				date = None
			elif cale == "picon" and date.startswith(b"\xff\xd8"):
				tip = b"image/jpeg"
			elif not date.startswith(b"\x89PNG\r\n\x1a\n"):
				date = None
		except (IOError, OSError):
			pass
	if date is None:
		request.setResponseCode(404)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return b"nu exista"
	request.setHeader(b"content-type", tip)
	request.setHeader(b"cache-control", b"no-store" if cale == "picon" else b"private, max-age=86400")
	return date


def _drumMeniu(id_intrare):
	"""Path from TV to screen (meniu_web.drumHtml); module loaded alone, without package (tests from PC),
	has no menu, so it remains "Menu"."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


# Fixed page labels: __T_<KEY>__ in PAGE, translated and escaped for HTML (same texts as on
# TV, thus same translations).
ETICHETE = {
	"SIMPLU": N_("Alegere simplă"),
	"SIMPLU_NOTA": N_("Alege lista, apoi Salvează. Catalogul complet rămâne mai jos."),
	"LEDURI": N_("Ledurile de pe panou"),
	"LEDURI_NOTA": N_("Alegerile se aplică după salvare și la pornirea receptorului."),
	"TITLU": N_("Afișajul din față"),
	"INCARCARE": N_("Se citește starea..."),
	"GRUPE": N_("Grupe"),
	"CAUTA": N_("Caută"),
	"CAUTA_LOC": N_("Caută o alegere"),
	"CAUTA_EXEMPLU": N_("De exemplu: temperatura, canal, volumul."),
	"ROTIRE": N_("Lista de rotire"),
	"SETARI": N_("Setări"),
	"VREMEA": N_("Vremea: orașul și unitatea temperaturii"),
	"CONTROL_AFISAJ": N_("Controlul afișajului"),
	"STAPAN_AFISAJ": N_("Cine folosește afișajul"),
	"CONTROL_NOTA": N_("Schimbarea se aplică după salvare."),
	"TEMA_AFISAJ": N_("Tema afișajului"),
	"TEMA_NOTA": N_("Sus vezi cum arată canalul în tema aleasă. O temă din afară se aplică după repornirea "
		"interfeței."),
	"ASTEPTARE": N_("În așteptare"),
	"VITEZA": N_("Viteza derulării"),
	"LUMINA_ZI": N_("Luminozitatea, ziua"),
	"LUMINA_NOAPTE": N_("Luminozitatea, noaptea"),
	"LUMINA_PANOU": N_("Luminozitatea în așteptare"),
	"LUMINA_ASTEPTARE": N_("Luminozitatea în așteptare (0-10)"),
	"NOAPTE_DE_LA": N_("Noaptea începe"),
	"NOAPTE_PANA_LA": N_("Noaptea se termină"),
	"TEXT": N_("Textul tău"),
	"ORAS": N_("Ora din alt oraș"),
	"COLOR_LIVE": N_("Imaginea de pe televizor"),
	"COLOR_OSD_ZOOM": N_("Mărirea OSD numai pe afișaj"),
	"COLOR_OSD_CANAL": N_("Canal și siglă când OSD este gol"),
	"COLOR_PICON": N_("Pictograma canalului"),
	"COLOR_BARA": N_("Bara de progres colorată"),
	"COLOR_ANIMATII": N_("Animațiile afișajului"),
	"COLOR_NOTA1": N_("Imaginea de pe televizor are prioritate."),
	"COLOR_NOTA2": N_("Alege Nu ca să reapară pictograma și lista de rotire."),
	"CEASURI": N_("Ceasurile afișajului"),
	"MINUTAR": N_("Minutarul"),
	"CRONOMETRU": N_("Cronometrul"),
	"PORNESTE": N_("Pornește"),
	"OPRESTE": N_("Oprește"),
	"ZERO": N_("De la zero"),
	"CEASURI_NOTA": N_("Pornesc pe loc, fără Salvează. Se văd pe afișaj când sunt în lista de rotire (grupa „Ora și data”)."),
	"SALVEAZA": N_("Salvează"),
	"RENUNTA": N_("Renunță la schimbări"),
}

# note under choices: %s is the path from the TV menu (HTML made by meniu_web.drumHtml)
NOTA = N_("Afișajul din fața receptorului are 4 cifre. Alegerile bifate trec pe rând, fiecare cât ai ales; un text "
	"lung se derulează. Mesajele scurte trec în fața listei câteva secunde. Aceleași alegeri sunt pe televizor, în %s.")
NOTA_COLOR = (
	N_("Alegerile bifate trec pe rând, fiecare cât ai ales."),
	N_("Textele se văd întregi, iar Personajul are poze color."),
	N_("Mesajele scurte trec în fața listei câteva secunde."),
	N_("Aceleași alegeri sunt pe televizor, în %s."),
)

# Script messages, translated on receiver and provided to page as JSON (TXT); display status has same
# texts as TV screen.
TEXTE_JS = {
	"oras_vremea": N_("Caută orașul %s pentru vreme"),
	"neasteptat": N_("Receptorul a răspuns neașteptat (HTTP %s)."),
	"necitit": N_("Receptorul nu a putut citi starea."),
	"nu_raspunde_retea": N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
	"nu_raspunde": N_("Receptorul nu răspunde."),
	"se_salveaza": N_("Se salvează..."),
	"fara_afisaj": N_("Receptorul acesta nu are afișaj în față."),
	"nepornit": N_("Afișajul pornește după ce receptorul termină pornirea."),
	"nu_primeste": N_("Afișajul nu primește textul. Repornește receptorul."),
	"arata": N_("Acum afișajul arată: %s"),
	"arata_asteptare": N_("În așteptare, afișajul arată: %s"),
	"stins": N_("Acum afișajul este stins."),
	"exemplu": N_("Acum nu are ce arăta; desenul e un exemplu."),
	"gol": N_("Lista e goală: afișajul arată ora."),
	"nimic": N_("Nimic de arătat aici."),
	"gasite": N_("Găsite pentru „%s”: %d"),
	"sus": N_("Mută mai sus"),
	"jos": N_("Mută mai jos"),
	"scoate": N_("Scoate din listă"),
	"eticheta": N_("eticheta"),
	"nesalvat": N_("Ai schimbări nesalvate. Salvează le păstrează."),
	"max_lista": N_("Lista de rotire poate avea cel mult %d alegeri."),
	"evenimente": N_("Mesajele scurte trec în fața listei câteva secunde, când se întâmplă ceva."),
	"asteptare": N_("În așteptare: alegi una"),
	"acum": N_("Acum pe afișaj"),
	"text_gol": N_("Îl scrii în Setări, la „Textul tău”."),
	"durata": N_("Durata: %s"),
	"poza_lipsa": N_("Poza nu este disponibilă."),
	"pictograma": N_("Pictograma canalului"),
}


def _json(obiect):
	"""JSON for inside <script>: no "</" (cannot close the script)."""
	import json
	return json.dumps(obiect, ensure_ascii=False).replace("</", "<\\/")


def pagina_text(stil, config_pagina):
	import html
	from Components import HdsAfisajPagini as PP
	text = _traducePagina(PAGINA).replace('<main>', '<main><p><a href="/display?panou=editor">' +
		html.escape(_t(PP.TITLU)) + '</a> | <a href="/display?panou=ecran">' +
		html.escape(_t(PP.ETICHETE["ecran"])) + '</a></p>')
	for cheie, eticheta in ETICHETE.items():
		text = text.replace("__T_%s__" % cheie, html.escape(_t(eticheta), quote=True))
	for cheie, eticheta in _p().ETICHETE_WEB.items():
		text = text.replace("__P_%s__" % cheie, html.escape(_t(eticheta), quote=True))
	nota = _t(NOTA)
	try:
		if _esteColor(_a()):
			nota = " ".join(_t(parte) for parte in NOTA_COLOR)
	except (ImportError, AttributeError):
		pass
	nota = html.escape(nota, quote=False)
	nota = nota.replace("%s", _drumMeniu("hds_afisaj"), 1) if "%s" in nota else nota
	texte_js = dict((k, _t(v)) for k, v in TEXTE_JS.items())
	texte_js["personaj"] = _p().titlu()
	return (text.replace("__LIMBA__", _limba()).replace("__NOTA__", nota)
		.replace("__TEXTE_JS__", _json(texte_js))
		.replace("__STIL_COMUN__", stil).replace("__CONFIG__", config_pagina))


PAGINA = """<!DOCTYPE html>
<html lang="__LIMBA__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__T_TITLU__</title>
<style>__STIL_COMUN__
  main{max-width:1180px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:.9rem;margin:0 0 10px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:14px;margin:0 0 12px;}
  .sus{display:grid;grid-template-columns:auto 1fr;gap:16px;align-items:center;}
  .mare svg{display:block;max-width:100%;height:auto;}
  .mare.color{width:480px;max-width:100%;background:#000d21;color:#dce9f4;
    padding:0;box-sizing:border-box;}
  .mare.color img{display:block;width:100%;height:auto;object-fit:contain;}
  .color-text{white-space:pre-wrap;overflow-wrap:anywhere;font-size:1.15rem;line-height:1.4;}
  .color-mic{max-width:40%;font-size:.85rem;overflow-wrap:anywhere;color:var(--text-slab);}
  .color-poza{width:72px;height:48px;object-fit:contain;flex:0 0 auto;}
  .ales-nume{font-size:1.1rem;font-weight:700;margin:0 0 4px;}
  .ales-detaliu{margin:0 0 4px;}
  .ales-nota,.nota{color:var(--text-slab);font-size:.85rem;line-height:1.45;margin:0;}
  .coloane{display:grid;grid-template-columns:minmax(180px,.8fr) minmax(260px,1.6fr) minmax(240px,1.1fr);gap:12px;}
  .lista{display:flex;flex-direction:column;gap:4px;max-height:560px;overflow:auto;}
  .rand{display:flex;align-items:center;gap:10px;min-height:44px;padding:6px 8px;border-radius:8px;border:1px solid transparent;
    background:#171b22;color:var(--text);font:inherit;text-align:left;cursor:pointer;width:100%;}
  .rand:hover,.rand:focus{border-color:#3a4a66;outline:none;}
  .rand.ales{border-color:#6c8cff;background:#1d2433;}
  .rand .nume{flex:1;min-width:0;}
  .rand .mic{color:var(--text-slab);font-size:.82rem;}
  .rand .numar{color:#4fd18b;font-weight:700;}
  .casuta{width:20px;height:20px;border-radius:4px;background:#2a3350;flex:0 0 auto;position:relative;}
  .casuta.bifat::after{content:"";position:absolute;inset:5px;border-radius:2px;background:#4fd18b;}
  .rand svg{flex:0 0 auto;}
  .cauta{display:flex;gap:6px;margin:0 0 4px;}
  .cauta-exemplu{margin:0 0 8px;}
  .linii{flex:1;min-width:0;display:flex;flex-direction:column;}
  .linii .mic{color:var(--text-slab);font-size:.82rem;white-space:nowrap;overflow:hidden;}
  .lista-nota{margin:0 0 6px;}
  .cauta input,.setare select,.setare input,.intrare select{min-height:40px;padding:6px 8px;border-radius:8px;
    border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;min-width:0;}
  .cauta input{flex:1;}
  .intrare{display:grid;grid-template-columns:1fr auto;gap:6px;padding:8px;border-radius:8px;background:#171b22;}
  .intrare .rand-sus{display:flex;align-items:center;gap:8px;grid-column:1/-1;}
  .intrare .unelte{display:flex;flex-wrap:wrap;gap:6px;grid-column:1/-1;align-items:center;}
  .intrare label.mic{display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 6px;cursor:pointer;}
  .intrare input[type=checkbox]{width:22px;height:22px;margin:0;}
  button.mic{min-height:36px;padding:4px 10px;border-radius:8px;border:1px solid var(--bordura);background:#232a35;color:var(--text);font:inherit;cursor:pointer;}
  button.mic:disabled{opacity:.4;cursor:default;}
  .setari{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px;}
  .setare{display:flex;flex-direction:column;gap:4px;}
  .setare label{font-size:.9rem;color:var(--text-slab);}
  .butoane{display:flex;flex-wrap:wrap;gap:10px;align-items:center;}
  .butoane button{min-height:44px;padding:8px 16px;border-radius:8px;border:0;font:inherit;cursor:pointer;color:#fff;}
  .salveaza{background:var(--verde);}
  .renunta{background:#4a5160;}
  .mesaj{margin:8px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  h2.sub{margin:14px 0 8px;}
  .expresii{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:6px;}
  .personaj-mare{margin:0 0 10px;}
  .ascuns{display:none;}
  .coloane>.card{min-width:0;}
  @media (max-width:900px){ .coloane{grid-template-columns:minmax(0,1fr);} .lista{max-height:none;} .sus{grid-template-columns:minmax(0,1fr);} }
</style>
</head>
<body>
<main>
<h1>__T_TITLU__</h1>
<p class="mesaj" id="incarcare">__T_INCARCARE__</p>
<div id="continut" class="ascuns">
  <section class="card sus">
    <div class="mare" id="mare" aria-hidden="true"></div>
    <div>
      <p class="ales-nume" id="alesNume"></p>
      <p class="ales-detaliu" id="alesDetaliu" role="status"></p>
      <p class="ales-nota" id="alesNota"></p>
    </div>
  </section>
  <section class="card">
    <h2>__T_SIMPLU__</h2>
    <p class="nota">__T_SIMPLU_NOTA__</p>
    <div id="presetari" class="actiuni"></div>
  </section>
  <div class="coloane">
    <section class="card">
      <h2>__T_GRUPE__</h2>
      <div class="cauta"><input id="cauta" type="search" placeholder="__T_CAUTA_LOC__" aria-label="__T_CAUTA_LOC__" aria-describedby="cautaExemplu"></div>
      <p class="nota cauta-exemplu" id="cautaExemplu">__T_CAUTA_EXEMPLU__</p>
      <div class="lista" id="grupe"></div>
    </section>
    <section class="card">
      <h2 id="titluAlegeri"></h2>
      <div class="lista" id="alegeri"></div>
    </section>
    <section class="card">
      <h2 id="titluRotire">__T_ROTIRE__</h2>
      <div class="lista" id="rotire"></div>
    </section>
  </div>
  <section class="card">
    <h2>__T_SETARI__</h2>
    <p><a id="vremeaLegatura" href="/weather" target="_blank" rel="noopener">__T_VREMEA__</a></p>
    <div id="leduriSectiune" class="ascuns">
      <h3>__T_LEDURI__</h3>
      <p class="nota">__T_LEDURI_NOTA__</p>
      <div id="leduri" class="setari"></div>
    </div>
    <div class="setari">
      <div class="setare extensie-setare ascuns"><label for="s_stapan_afisaj">__T_STAPAN_AFISAJ__</label><select id="s_stapan_afisaj" data-cheie="stapan_afisaj"></select></div>
      <div class="setare">
        <label for="s_control_afisaj">__T_CONTROL_AFISAJ__</label>
        <select id="s_control_afisaj" data-cheie="control_afisaj"
          aria-describedby="s_control_stare control_nota"></select>
        <p class="nota" id="s_control_stare" role="status"></p>
        <p class="nota" id="control_nota">__T_CONTROL_NOTA__</p>
      </div>
      <div class="setare"><label for="s_asteptare">__T_ASTEPTARE__</label><select id="s_asteptare" data-cheie="asteptare"></select></div>
      <div class="setare"><label for="s_viteza">__T_VITEZA__</label><select id="s_viteza" data-cheie="viteza"></select></div>
      <div class="setare"><label for="s_luminozitate">__T_LUMINA_ZI__</label><select id="s_luminozitate" data-cheie="luminozitate"></select></div>
      <div class="setare"><label for="s_luminozitate_noapte">__T_LUMINA_NOAPTE__</label><select id="s_luminozitate_noapte" data-cheie="luminozitate_noapte"></select></div>
      <div class="setare lumina-panou-setare ascuns"><label for="s_luminozitate_asteptare">__T_LUMINA_PANOU__</label><select id="s_luminozitate_asteptare" data-cheie="luminozitate_asteptare"></select></div>
      <div class="setare lumina-asteptare-setare ascuns"><label for="s_lumina_asteptare">__T_LUMINA_ASTEPTARE__</label><select id="s_lumina_asteptare" data-cheie="lumina_asteptare"></select></div>
      <div class="setare mono-setare ascuns"><label for="s_mono_hds">Tema HD Satelit pe afișajul monocrom</label><select id="s_mono_hds" data-cheie="mono_hds"></select></div>
      <div class="setare"><label for="s_noapte_de_la">__T_NOAPTE_DE_LA__</label><select id="s_noapte_de_la" data-cheie="noapte_de_la"></select></div>
      <div class="setare"><label for="s_noapte_pana_la">__T_NOAPTE_PANA_LA__</label><select id="s_noapte_pana_la" data-cheie="noapte_pana_la"></select></div>
      <div class="setare"><label for="s_text">__T_TEXT__</label><input id="s_text" maxlength="60" data-cheie="text"></div>
      <div class="setare"><label for="s_oras">__T_ORAS__</label><select id="s_oras" data-cheie="oras"></select></div>
      <div class="setare color-setare ascuns">
        <label for="s_tema_afisaj">__T_TEMA_AFISAJ__</label>
        <select id="s_tema_afisaj" data-cheie="tema_afisaj" aria-describedby="tema_nota"></select>
        <p class="nota" id="tema_nota">__T_TEMA_NOTA__</p>
      </div>
      <div class="setare color-setare ascuns">
        <label for="s_color_live">__T_COLOR_LIVE__</label>
        <select id="s_color_live" data-cheie="color_live"></select>
		<label for="s_color_osd_zoom">__T_COLOR_OSD_ZOOM__</label>
		<select id="s_color_osd_zoom" data-cheie="color_osd_zoom"></select>
		<label for="s_color_osd_canal">__T_COLOR_OSD_CANAL__</label>
		<select id="s_color_osd_canal" data-cheie="color_osd_canal"></select>
      </div>
      <div class="setare color-setare ascuns">
        <label for="s_color_picon">__T_COLOR_PICON__</label>
        <select id="s_color_picon" data-cheie="color_picon"></select>
      </div>
      <div class="setare color-setare ascuns">
        <label for="s_color_bara">__T_COLOR_BARA__</label>
        <select id="s_color_bara" data-cheie="color_bara"></select>
      </div>
      <div class="setare color-setare ascuns">
        <label for="s_color_animatii">__T_COLOR_ANIMATII__</label>
        <select id="s_color_animatii" data-cheie="color_animatii"></select>
      </div>
    </div>
    <p class="nota color-setare ascuns">__T_COLOR_NOTA1__ __T_COLOR_NOTA2__</p>
  </section>
  <section class="card">
    <h2>__T_CEASURI__</h2>
    <div class="setari">
      <div class="setare"><label for="c_minutar">__T_MINUTAR__</label><select id="c_minutar"></select>
        <p class="nota" id="c_minutar_stare" role="status"></p></div>
      <div class="setare"><label>__T_CRONOMETRU__</label>
        <div class="butoane"><button class="mic" type="button" data-ce="porneste">__T_PORNESTE__</button>
        <button class="mic" type="button" data-ce="opreste">__T_OPRESTE__</button>
        <button class="mic" type="button" data-ce="zero">__T_ZERO__</button></div>
        <p class="nota" id="c_cronometru_stare" role="status"></p></div>
    </div>
    <p class="nota">__T_CEASURI_NOTA__</p>
  </section>
  <section class="card" id="personaj">
    <h2>__P_TITLU__</h2>
    <p class="nota">__P_NOTA__</p>
    <div class="setari">
      <div class="setare"><label for="s_personaj">__P_PORNIT__</label><select id="s_personaj" data-cheie="personaj"></select></div>
      <div class="setare"><label for="s_personaj_ritm">__P_RITM__</label><select id="s_personaj_ritm" data-cheie="personaj_ritm"></select></div>
      <div class="setare"><label for="s_personaj_noaptea">__P_NOAPTEA__</label><select id="s_personaj_noaptea" data-cheie="personaj_noaptea"></select>
        <p class="nota">__P_NOTA_NOAPTEA__</p></div>
    </div>
    <h2 class="sub">__P_EXPRESII__</h2>
    <div class="mare personaj-mare" id="personajMare" aria-hidden="true"></div>
    <div class="expresii" id="expresii"></div>
  </section>
  <section class="card">
    <div class="butoane">
      <button class="salveaza" id="salveaza" type="button">__T_SALVEAZA__</button>
      <button class="renunta" id="renunta" type="button">__T_RENUNTA__</button>
    </div>
    <p class="mesaj" id="mesaj" role="status"></p>
    <p class="nota">__NOTA__</p>
  </section>
</div>
</main>
<script>
var CFG = __CONFIG__;
var TXT = __TEXTE_JS__;
var S = null, GRUPA = null, CATALOG = null, ALES = null, CADRU = 0, CEAS = null;
var LUCRU = null;   // schimbarile de pe pagina: {lista:[{id,durata,eticheta}], evenimente:{data:format}, setari:{}}
var CUNOSCUTE = {}; // id alegere -> alegerea (din grupele citite, din cautare si din lista salvata)
var ORASE = null;   // fusurile pentru „Ora din alt oraș”, cerute o singura data (orase=1)
var PREV = false;   // afisajul arata o lista nesalvata trimisa de pagina
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
$("vremeaLegatura").href = adresa("/weather");
function optiuniCerere(metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return optiuni;
}
function cerere(cale, metoda, date){
  return fetch(adresa(cale), optiuniCerere(metoda, date)).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: TXT.neasteptat.replace("%s", r.status)}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function el(tip, clasa, text){ var e = document.createElement(tip); if(clasa){ e.className = clasa; } if(text !== undefined){ e.textContent = text; } return e; }
function tine(lista){ (lista || []).forEach(function(a){ if(a && a.id){ CUNOSCUTE[a.id] = a; } }); }
// ---------------------------------------------------------------- desenul (ca HdsAfisajLitere.svg)
var GROS = 10, LAT = 56, INALT = 100, PAS = 74;
function oriz(x0, x1, y){ var t = GROS / 2; return [[x0, y], [x0 + t, y - t], [x1 - t, y - t], [x1, y], [x1 - t, y + t], [x0 + t, y + t]]; }
function vert(x, y0, y1){ var t = GROS / 2; return [[x, y0], [x + t, y0 + t], [x + t, y1 - t], [x, y1], [x - t, y1 - t], [x - t, y0 + t]]; }
var G = (function(){ var s = GROS / 2, st = s, dr = LAT - s, sus = s, mij = INALT / 2, jos = INALT - s, g = 1.5;
  return [[1, oriz(st + g, dr - g, sus)], [2, vert(dr, sus + g, mij - g)], [4, vert(dr, mij + g, jos - g)], [8, oriz(st + g, dr - g, jos)],
    [16, vert(st, mij + g, jos - g)], [32, vert(st, sus + g, mij - g)], [64, oriz(st + g, dr - g, mij)]]; })();
function svg(masti, inaltime, exemplu){
  var n = Math.max(1, masti.length), m = 12, lat = m * 2 + PAS * (n - 1) + LAT + 12, inalt = m * 2 + INALT;
  var aprins = exemplu ? "#9a2f29" : "#ff3b30", stins = "#2a1414";
  var p = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + lat + ' ' + inalt + '" width="' + Math.round(inaltime * lat / inalt) + '" height="' + inaltime + '"><rect width="100%" height="100%" rx="8" fill="#0b0b0b"/>'];
  for(var i = 0; i < masti.length; i++){
    var x0 = m + i * PAS, y0 = m;
    for(var k = 0; k < G.length; k++){
      var pts = G[k][1].map(function(q){ return (x0 + q[0]).toFixed(1) + "," + (y0 + q[1]).toFixed(1); }).join(" ");
      p.push('<polygon points="' + pts + '" fill="' + ((masti[i] & G[k][0]) ? aprins : stins) + '"/>');
    }
    p.push('<circle cx="' + (x0 + LAT + 7) + '" cy="' + (y0 + INALT - 5) + '" r="5" fill="' + ((masti[i] & 128) ? aprins : stins) + '"/>');
  }
  p.push("</svg>");
  return p.join("");
}
function pozaColor(cale, clasa, nume){
  var p = el("img", clasa); p.src = adresa("/display?imagine=" + encodeURIComponent(cale)); p.alt = nume || "";
  p.addEventListener("error", function(){
    if(p.parentNode){ p.parentNode.replaceChild(el("span", "color-text", TXT.poza_lipsa), p); }
  });
  return p;
}
function mic(desen, exemplu, a){
  if(S && S.color){ return el("span", "color-mic", a && a.color_text || ""); }
  var s = el("span"); s.innerHTML = svg(desen ? desen.cadre[0] : [0, 0, 0, 0], 30, exemplu); return s.firstChild;
}
function colorMare(c, text, imagine, nume){
  c.textContent = ""; c.classList.add("color"); c.removeAttribute("aria-hidden");
  if(imagine){ c.appendChild(pozaColor(imagine, "", nume)); }
  else { c.appendChild(el("div", "color-text", text || "")); }
}
function cadruColor(c, alegere, expresie, n, nume, extra){
  var selectat = S.color_selectat, revizie;
  if(alegere && selectat && selectat.alegere === alegere){ revizie = selectat.revizie; }
  else { revizie = (S.color_cadru || "") + ":" + (ALES && ALES.color_text || ""); }
  revizie += ":" + (S.color_animatii || "nu") + ":" + (S.color_bara || "da");
  var q = new URLSearchParams(); q.set("cadru", "1");
  if(alegere){ q.set("alegere", alegere); }
  if(expresie){ q.set("expresie", expresie); }
  // tema si piconul alese pe pagina (nesalvate): cum arata canalul privit cu ele
  if(extra && extra.tema){ q.set("tema", extra.tema); revizie += ":" + extra.tema; }
  if(extra && extra.picon){ q.set("picon", extra.picon); revizie += ":" + extra.picon; }
  q.set("n", String(n)); q.set("v", revizie);
  var url = adresa("/display?" + q.toString());
  c.classList.add("color"); c.removeAttribute("aria-hidden"); c.setAttribute("aria-label", nume || TXT.acum);
  var lat = Number(S.color.latime) || 480, inalt = Number(S.color.inaltime) || 320;
  c.style.aspectRatio = lat + " / " + inalt;
  if(c.dataset.cadru === url){ return; }
  var p = el("img"); p.alt = nume || TXT.acum; p.width = lat; p.height = inalt;
  p.addEventListener("error", function(){
    if(p.parentNode){ p.parentNode.replaceChild(el("span", "color-text", TXT.poza_lipsa), p); delete c.dataset.cadru; }
  });
  p.src = url; c.textContent = ""; c.appendChild(p); c.dataset.cadru = url;
}
// ---------------------------------------------------------------- desenul mare, animat
function arataMare(){
  if(CEAS){ clearTimeout(CEAS); CEAS = null; }
  var d = ALES && ALES.desen, masti = S ? S.masti : [0, 0, 0, 0], ex = false;
  if(d){ masti = d.cadre[CADRU % d.cadre.length]; ex = !!ALES.exemplu; }
  var pm = $("personajMare"), personaj = ALES && ALES.grupa === "personaj";
  if(S && S.color){
    var id = ALES && !personaj ? ALES.id : "", expr = personaj ? ALES.id.slice(9) : "";
    var n = personaj && d && d.cadre.length ? CADRU % d.cadre.length : 0;
    var extra = ALES && ALES.grupa === "tema" ? {tema: ALES.tema, picon: ALES.picon} : null;
    cadruColor($("mare"), id, expr, n, ALES ? ALES.data : TXT.acum, extra);
    if(pm){ pm.classList.toggle("color", !!personaj);
      if(personaj){ cadruColor(pm, "", expr, n, ALES.data); }
      else { pm.textContent = ""; delete pm.dataset.cadru; } }
  } else {
    $("mare").innerHTML = svg(masti, 110, ex);
  // expresia aleasa a personajului si langa lista ei, cadru cu cadru
    if(pm){ pm.innerHTML = personaj ? svg(masti, 80, false) : ""; }
  }
  if(d && d.cadre.length > 1 && (!(S && S.color) || (personaj && S.color_animatii === "da"))){
    var ms = d.durate[CADRU % d.cadre.length] || 1000;
    CEAS = setTimeout(function(){ CADRU = (CADRU + 1) % d.cadre.length; arataMare(); }, Math.max(100, ms));
  }
}
// randurile „Tema afișajului” si „Pictograma canalului”: desenul mare arata canalul privit cu alegerea de pe pagina
function temaDin(v){ var p = String(v || "").split("#"); return p[0] === S.afisaj_hds ? (p[1] || "orbita") : null; }
function arataTema(cheie){
  if(!S || !S.color){ return; }
  // tema aleasa pe pagina, si pentru pictograma (o tema din afara n-are previzualizare: pictograma in HD Satelit)
  var tema = temaDin(LUCRU.setari.tema_afisaj) || (cheie === "color_picon" ? "orbita" : null);
  if(!tema){ return; }
  var s = $("s_" + cheie), nume = "", o = s.options || [];
  for(var i = 0; i < o.length; i++){ if(o[i].value === s.value){ nume = o[i].textContent; } }
  ALES = {id: "", grupa: "tema", data: nume, text: nume, tema: tema, picon: LUCRU.setari.color_picon || "nu"};
  CADRU = 0;
  $("alesNume").textContent = nume; $("alesDetaliu").textContent = ""; $("alesNota").textContent = "";
  arataMare();
}
function alege(a, detaliu, nota){
  ALES = a; CADRU = 0;
  $("alesNume").textContent = a ? (a.data || a.text) : TXT.acum;
  $("alesDetaliu").textContent = detaliu || (a && a.format ? a.format : "");
  $("alesNota").textContent = nota || (a ? ((a.exemplu && a.grupa !== S.grupa_evenimente && a.grupa !== S.grupa_asteptare ? TXT.exemplu + " " : "") + (a.nota || "")) : "");
  arataMare();
}
// ---------------------------------------------------------------- lucrul de pe pagina
function lucruDinStare(s){
  var ev = {}; (s.evenimente || "").split(",").forEach(function(p){ if(p){ var q = p.split(":"); ev[q[0]] = q[1]; } });
  var leduri = {}; (s.leduri || []).forEach(function(c){ leduri[c.cheie] = c.valoare; });
  return {lista: (s.lista_intrari || []).map(function(i){ return {id: i.id, durata: i.durata, eticheta: i.eticheta}; }),
    evenimente: ev, leduri: leduri, setari: {stapan_afisaj: s.stapan_afisaj || "auto", control_afisaj: s.control_afisaj || "auto", mono_hds: s.mono_hds || "nu",
    asteptare: s.asteptare, viteza: s.viteza, luminozitate: s.luminozitate,
    luminozitate_asteptare: s.luminozitate_asteptare,
    luminozitate_noapte: s.luminozitate_noapte, noapte_de_la: s.noapte_de_la, noapte_pana_la: s.noapte_pana_la, text: s.text_tau || "",
    oras: s.oras || "", personaj: s.personaj, personaj_ritm: s.personaj_ritm, personaj_noaptea: s.personaj_noaptea,
    tema_afisaj: s.tema_afisaj || "", color_live: s.color_live || "nu", color_osd_zoom: s.color_osd_zoom || "100", color_osd_canal: s.color_osd_canal || "nu", color_picon: s.color_picon || "nu",
    color_bara: s.color_bara || "da", color_animatii: s.color_animatii || "nu", lumina_asteptare: s.lumina_asteptare}};
}
function textLista(){ return LUCRU.lista.map(function(i){ return i.id + (i.durata ? "@" + i.durata : "") + (i.eticheta ? "+e" : ""); }).join(","); }
function textEvenimente(){ return Object.keys(LUCRU.evenimente).sort().map(function(k){ return k + ":" + LUCRU.evenimente[k]; }).join(","); }
function schimbat(){ return S && (textLista() !== S.lista || textEvenimente() !== (S.evenimente || "").split(",").filter(Boolean).sort().join(",") ||
  (S.leduri || []).some(function(c){ return LUCRU.leduri[c.cheie] !== c.valoare; }) ||
  ["asteptare", "viteza", "luminozitate", "luminozitate_noapte", "noapte_de_la", "noapte_pana_la", "personaj", "personaj_ritm",
    "personaj_noaptea"].some(function(k){ return LUCRU.setari[k] !== S[k]; }) ||
  (LUCRU.setari.oras || "") !== (S.oras || "") ||
  (LUCRU.setari.stapan_afisaj || "auto") !== (S.stapan_afisaj || "auto") ||
  (LUCRU.setari.control_afisaj || "auto") !== (S.control_afisaj || "auto") ||
  (S.mono_disponibil && LUCRU.setari.mono_hds !== (S.mono_hds || "nu")) ||
  (S.color && (LUCRU.setari.tema_afisaj || "") !== (S.tema_afisaj || "")) ||
  (S.color && ["color_live", "color_picon", "color_animatii", "color_osd_canal"].some(function(k){ return LUCRU.setari[k] !== (S[k] || "nu"); })) ||
  (S.color && LUCRU.setari.color_bara !== (S.color_bara || "da")) ||
  (S.color && LUCRU.setari.color_osd_zoom !== (S.color_osd_zoom || "100")) ||
  LUCRU.setari.luminozitate_asteptare !== S.luminozitate_asteptare ||
  (S.lumina_asteptare !== undefined && LUCRU.setari.lumina_asteptare !== S.lumina_asteptare) ||
  LUCRU.setari.text !== (S.text_tau || "")); }
function vizibilSchimbat(){ return S && (textLista() !== S.lista || LUCRU.setari.asteptare !== S.asteptare); }
function bifat(a){
  var data = a.id.split(":")[0];
  if(a.grupa === S.grupa_evenimente){ return LUCRU.evenimente[data] === a.id.split(":")[1]; }
  if(a.grupa === S.grupa_asteptare){ return S.asteptare_alegeri[LUCRU.setari.asteptare] === a.id; }
  return LUCRU.lista.some(function(i){ return i.id === a.id; });
}
function comuta(a){
  var data = a.id.split(":")[0], fmt = a.id.split(":")[1];
  if(a.grupa === S.grupa_evenimente){ if(bifat(a)){ delete LUCRU.evenimente[data]; } else { LUCRU.evenimente[data] = fmt; } }
  else if(a.grupa === S.grupa_asteptare){ Object.keys(S.asteptare_alegeri).forEach(function(k){ if(S.asteptare_alegeri[k] === a.id){ LUCRU.setari.asteptare = k; } }); $("s_asteptare").value = LUCRU.setari.asteptare; }
  else if(bifat(a)){ LUCRU.lista = LUCRU.lista.filter(function(i){ return i.id !== a.id; }); }
  else if(data === "texte.liber" && !(LUCRU.setari.text || "").trim()){ mesaj(TXT.text_gol, true); $("s_text").focus(); return; }
  else if(LUCRU.lista.length >= S.max_lista){ mesaj(TXT.max_lista.replace("%d", S.max_lista), true); return; }
  else { LUCRU.lista.push({id: a.id, durata: 0, eticheta: false}); }
  dupaSchimbare();
}
function gasesteAlegere(id){ return CUNOSCUTE[id] || null; }
function grupaDin(id){ return id.split(".")[0]; }
// ---------------------------------------------------------------- desenul coloanelor
function pastreaza(fa){
  // redesenarea nu muta focusul si derularea: acelasi buton (data-cheie) primeste din nou focusul
  var act = document.activeElement, cheie = act && act.dataset ? act.dataset.cheie : null, sus = {};
  ["grupe", "alegeri", "rotire"].forEach(function(n){ sus[n] = $(n).scrollTop; });
  fa();
  ["grupe", "alegeri", "rotire"].forEach(function(n){ $(n).scrollTop = sus[n]; });
  if(cheie){
    var nou = null;
    document.querySelectorAll("[data-cheie]").forEach(function(e){ if(!nou && e.dataset.cheie === cheie){ nou = e; } });
    if(nou && nou !== document.activeElement){ try { nou.focus({preventScroll: true}); } catch(e){ nou.focus(); } }
  }
}
function deseneazaGrupe(){
  var c = $("grupe"); c.textContent = "";
  (S.grupe || []).forEach(function(g){
    var b = el("button", "rand" + (GRUPA && GRUPA.id === g[0] && !cautat() ? " ales" : "")); b.type = "button"; b.dataset.cheie = "g:" + g[0];
    var n = numarBifate(g[0]);
    b.appendChild(el("span", "nume", g[1]));
    if(n){ b.appendChild(el("span", "numar", String(n))); }
    b.addEventListener("click", function(){ $("cauta").value = ""; citesteGrupa(g[0]); });
    c.appendChild(b);
  });
}
function numarBifate(g){
  if(g === S.grupa_evenimente){ return Object.keys(LUCRU.evenimente).length; }
  if(g === S.grupa_asteptare){ return 1; }
  return LUCRU.lista.filter(function(i){ return grupaDin(i.id) === g; }).length;
}
function cautat(){ return ($("cauta").value || "").trim(); }
function fara(t){ return (t || "").normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase(); }
function linii(a){
  var d = el("span", "linii");
  d.appendChild(el("span", "nume", a.data || a.text));
  // randul mic care nu incape se deruleaza (hds-derulant, cadru_web.py), numai la randul ales, cu mouse-ul sau focusul
  if(a.format){ d.appendChild(el("span", "mic hds-derulant", a.format)); }
  return d;
}
function deseneazaAlegeri(){
  var c = $("alegeri"); c.textContent = ""; var lista, q = cautat();
  if(q && CATALOG){
    var cuvinte = fara(q).split(/\\s+/).filter(Boolean), numeGrupe = {};
    (S.grupe || []).forEach(function(g){ numeGrupe[g[0]] = g[1]; });
    lista = CATALOG.filter(function(a){ var t = fara(a.text + " " + (numeGrupe[a.grupa] || "")); return cuvinte.every(function(w){ return t.indexOf(w) !== -1; }); });
    $("titluAlegeri").textContent = TXT.gasite.replace("%s", q).replace("%d", lista.length);
  } else {
    lista = (GRUPA && GRUPA.alegeri) || [];
    var nume = ""; (S.grupe || []).forEach(function(g){ if(GRUPA && g[0] === GRUPA.id){ nume = g[1]; } });
    $("titluAlegeri").textContent = nume;
    var nota = GRUPA && GRUPA.id === S.grupa_evenimente ? TXT.evenimente : (GRUPA && GRUPA.id === S.grupa_asteptare ? TXT.asteptare : "");
    if(nota){ c.appendChild(el("p", "nota lista-nota", nota)); }
  }
  if(!lista.length){
    if(q && pareOras(q)){
      var a = el("a", "rand", TXT.oras_vremea.replace("%s", q));
      a.href = adresa("/weather?q=" + encodeURIComponent(q)); a.target = "_blank"; a.rel = "noopener";
      c.appendChild(a);
    } else { c.appendChild(el("p", "nota", TXT.nimic)); }
    return;
  }
  lista.forEach(function(a){
    var b = el("button", "rand hds-derulant-rand" + (ALES && ALES.id === a.id ? " ales" : "")); b.type = "button"; b.dataset.cheie = "a:" + a.id;
    var casuta = el("span", "casuta" + (bifat(a) ? " bifat" : "")); b.appendChild(casuta);
    b.appendChild(linii(a));
    b.appendChild(mic(a.desen, a.exemplu, a));
    b.addEventListener("click", function(){ comuta(a); alege(a); pastreaza(deseneazaAlegeri); });
    b.addEventListener("focus", function(){ alege(a); });
    b.addEventListener("mouseenter", function(){ alege(a); });
    c.appendChild(b);
  });
}
function deseneazaRotirea(){
  var c = $("rotire"); c.textContent = "";
  $("titluRotire").textContent = document.querySelector("#titluRotire").dataset.titlu + " (" + LUCRU.lista.length + ")";
  if(!LUCRU.lista.length){ c.appendChild(el("p", "nota", TXT.gol)); return; }
  LUCRU.lista.forEach(function(i, k){
    var a = gasesteAlegere(i.id) || {id: i.id, text: i.id, grupa: grupaDin(i.id)};
    var d = el("div", "intrare hds-derulant-rand");
    var sus = el("div", "rand-sus");
    var l = el("span", "linii");
    l.appendChild(el("span", "nume", (k + 1) + ". " + (a.data || a.text)));
    var jos = [a.format || "", i.eticheta && a.scurt ? a.scurt : "", TXT.durata.replace("%s", textDurata(i.durata))].filter(Boolean).join(" \\u00b7 ");
    l.appendChild(el("span", "mic hds-derulant", jos));
    sus.appendChild(l);
    sus.appendChild(mic(a.desen, a.exemplu, a));
    sus.addEventListener("click", function(){ alege(a); });
    d.appendChild(sus);
    var u = el("div", "unelte");
    var s = document.createElement("select"); s.setAttribute("aria-label", TXT.durata.replace("%s", "")); s.dataset.cheie = "r:" + k + ":durata";
    (S.durate || []).forEach(function(p){ var o = el("option", "", p[1]); o.value = p[0]; s.appendChild(o); });
    s.value = String(i.durata); s.addEventListener("change", function(){ i.durata = parseInt(s.value, 10) || 0; dupaSchimbare(); });
    u.appendChild(s);
    if(a.scurt){ var lb = el("label", "mic"); var cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = !!i.eticheta; cb.dataset.cheie = "r:" + k + ":eticheta";
      cb.addEventListener("change", function(){ i.eticheta = cb.checked; dupaSchimbare(); }); lb.appendChild(cb); lb.appendChild(document.createTextNode(" " + TXT.eticheta + " " + a.scurt)); u.appendChild(lb); }
    [["\\u2191", TXT.sus, -1, "sus"], ["\\u2193", TXT.jos, 1, "jos"]].forEach(function(p){
      var b = el("button", "mic", p[0]); b.type = "button"; b.title = p[1]; b.setAttribute("aria-label", p[1]); b.dataset.cheie = "r:" + k + ":" + p[3];
      b.disabled = (p[2] < 0 && k === 0) || (p[2] > 0 && k === LUCRU.lista.length - 1);
      b.addEventListener("click", function(){ var j = k + p[2]; var t = LUCRU.lista[k]; LUCRU.lista[k] = LUCRU.lista[j]; LUCRU.lista[j] = t; dupaSchimbare(); });
      u.appendChild(b);
    });
    var x = el("button", "mic", TXT.scoate); x.type = "button"; x.dataset.cheie = "r:" + k + ":scoate";
    x.addEventListener("click", function(){ LUCRU.lista.splice(k, 1); dupaSchimbare(); });
    u.appendChild(x);
    d.appendChild(u);
    c.appendChild(d);
  });
}
function textDurata(d){ var t = ""; (S.durate || []).forEach(function(p){ if(String(p[0]) === String(d)){ t = p[1]; } }); return t; }
function deseneazaSetari(){
  document.querySelectorAll(".extensie-setare").forEach(e=>e.classList.toggle("ascuns",!S.extensie_afisaj));
  deseneazaLeduri();
  deseneazaPresetari();
  $("s_control_stare").textContent = (S.compatibilitate && S.compatibilitate.text) || "";
  document.querySelectorAll(".color-setare").forEach(function(e){ e.classList.toggle("ascuns", !S.color); });
  document.querySelectorAll(".mono-setare").forEach(function(e){ e.classList.toggle("ascuns", !S.mono_disponibil); });
  document.querySelectorAll(".lumina-panou-setare").forEach(function(e){ e.classList.toggle("ascuns", S.luminozitate_asteptare === undefined); });
  document.querySelectorAll(".lumina-asteptare-setare").forEach(function(e){ e.classList.toggle("ascuns", S.lumina_asteptare === undefined); });
  document.querySelectorAll(".setare select[data-cheie]").forEach(function(s){
    var cheie = s.dataset.cheie; if(document.activeElement === s){ return; }
    var alegeri = cheie === "oras" ? (ORASE || []) : (S.alegeri_setari[cheie] || []);
    if(cheie !== "oras" || s.options.length !== alegeri.length){
      s.textContent = "";
      alegeri.forEach(function(p){ var o = el("option", "", p[1]); o.value = p[0]; s.appendChild(o); });
    }
    s.value = LUCRU.setari[cheie];
  });
  if(document.activeElement !== $("s_text")){ $("s_text").value = LUCRU.setari.text || ""; }
  deseneazaCeasuri();
}
function pareOras(q){
  return q.length >= 2 && q.length <= 60 && /\\p{L}/u.test(q) && /^[\\p{L}\\p{M} ',\\-]+$/u.test(q);
}
function deseneazaPresetari(){
  var c = $("presetari"); if(c.childElementCount){ return; }
  (S.presetari || []).forEach(function(p){
    var b = el("button", "", p.titlu); b.type = "button";
    b.addEventListener("click", function(){
      LUCRU.lista = p.lista.split(",").map(function(t){
        var parti = t.split("@"); return {id: parti[0], durata: Number(parti[1] || 0), eticheta: false};
      });
      dupaSchimbare();
    });
    c.appendChild(b);
  });
}
function deseneazaLeduri(){
  var c = $("leduri"), controale = S.leduri || [];
  $("leduriSectiune").classList.toggle("ascuns", !controale.length);
  if(c.contains(document.activeElement)){ return; }
  c.textContent = "";
  controale.forEach(function(d){
    var rand = el("div", "setare"), label = el("label", "", d.titlu), s = el("select");
    s.id = "s_" + d.cheie; label.htmlFor = s.id;
    (d.alegeri || []).forEach(function(p){ var o = el("option", "", p[1]); o.value = p[0]; s.appendChild(o); });
    s.value = LUCRU.leduri[d.cheie];
    s.addEventListener("change", function(){ LUCRU.leduri[d.cheie] = s.value; mesaj(TXT.nesalvat); });
    rand.appendChild(label); rand.appendChild(s); c.appendChild(rand);
  });
}
function deseneazaCeasuri(){
  var s = $("c_minutar");
  if(document.activeElement !== s){
    s.textContent = "";
    (S.alegeri_setari.minutar || []).forEach(function(p){ var o = el("option", "", p[1]); o.value = p[0]; s.appendChild(o); });
    s.value = "0";
  }
  $("c_minutar_stare").textContent = S.minutar_text || "";
  $("c_cronometru_stare").textContent = S.cronometru_text || "";
}
function ceas(cheie, valoare){
  var q = new URLSearchParams(); q.set(cheie, valoare);
  cerere("/api/display-set", "POST", q).then(function(d){
    mesaj(d.message, !d.result);
    if(d.result){ S.minutar_text = d.minutar_text; S.cronometru_text = d.cronometru_text; $("c_minutar").blur(); deseneazaCeasuri(); }
  }).catch(function(){ mesaj(TXT.nu_raspunde, true); });
}
// ---------------------------------------------------------------- personajul: expresiile
function expresie(x){ return {id: "personaj:" + x.id, data: x.nume, text: x.nume, format: x.cand, desen: x.desen,
  color_imagine: x.color_imagine, color_cadre: x.color_cadre, exemplu: false, nota: "", grupa: "personaj"}; }
function deseneazaPersonaj(){
  var c = $("expresii"); c.textContent = "";
  (S.personaj_expresii || []).forEach(function(x){
    var a = expresie(x);
    var b = el("button", "rand hds-derulant-rand" + (ALES && ALES.id === a.id ? " ales" : "")); b.type = "button"; b.dataset.cheie = "p:" + x.id;
    if(S.color){ b.appendChild(pozaColor(x.color_imagine, "color-poza", x.nume)); }
    else {
      var s = el("span");
      s.innerHTML = svg(x.desen.cadre[x.fata] || x.desen.cadre[0], 30, false);
      b.appendChild(s.firstChild);
    }
    var l = el("span", "linii"); l.appendChild(el("span", "nume", x.nume)); l.appendChild(el("span", "mic hds-derulant", x.cand)); b.appendChild(l);
    // clic: desenul mare o arata cadru cu cadru, iar afisajul adevarat o data
    b.addEventListener("click", function(){ alege(a); pastreaza(deseneazaPersonaj); arataPeAfisaj(x.id); });
    b.addEventListener("focus", function(){ alege(a); });
    b.addEventListener("mouseenter", function(){ alege(a); });
    c.appendChild(b);
  });
}
function arataPeAfisaj(id){
  var q = new URLSearchParams(); q.set("personaj_arata", id);
  cerere("/api/display-set", "POST", q).then(function(d){ mesaj(d.message, !d.result); }).catch(function(){ mesaj(TXT.nu_raspunde, true); });
}
function deseneazaTot(){ pastreaza(function(){ deseneazaGrupe(); deseneazaAlegeri(); deseneazaRotirea(); deseneazaSetari(); deseneazaPersonaj(); }); }
// ---------------------------------------------------------------- previzualizarea pe afisajul adevarat
function trimitePrevizualizarea(){
  var q = new URLSearchParams(); q.set("previzualizare", "1"); q.set("lista", textLista()); q.set("asteptare", LUCRU.setari.asteptare);
  PREV = true;
  return cerere("/api/display-set", "POST", q).then(function(d){
    if(!d.result){ mesaj(d.message, true); }
    else { S.masti = d.masti; S.text = d.text; S.color_text = d.color_text; S.color_imagine = d.color_imagine; }
  }).catch(function(){});
}
function opresteSubPrevizualizarea(){
  var q = new URLSearchParams(); q.set("previzualizare", "0");
  PREV = false;
  return cerere("/api/display-set", "POST", q).catch(function(){});
}
function dupaSchimbare(){
  pastreaza(function(){ deseneazaGrupe(); deseneazaAlegeri(); deseneazaRotirea(); });
  mesaj(schimbat() ? TXT.nesalvat : "");
  if(vizibilSchimbat()){ trimitePrevizualizarea(); } else if(PREV){ opresteSubPrevizualizarea(); }
}
// ---------------------------------------------------------------- citirea
function stareAcum(d){
  var acum, text = d.color ? d.color_text : d.text;
  var compatibilitate = d.compatibilitate || {};
  if(d.color && !text && d.color_imagine){ text = d.color_imagine === "picon" ? TXT.pictograma : TXT.personaj; }
  if(!d.disponibil){ acum = TXT.fara_afisaj; }
  else if(compatibilitate.cedat && compatibilitate.text){ acum = compatibilitate.text; }
  else if(!d.pornit){ acum = TXT.nepornit; }
  else if(!d.scris){ acum = TXT.nu_primeste; }
  else if(text){
    acum = (d.in_asteptare ? TXT.arata_asteptare : TXT.arata).replace("%s", text);
  }
  else { acum = TXT.stins; }
  return acum;
}
function primeste(d){
  var prima = !S;
  var tituri = document.querySelector("#titluRotire"); if(!tituri.dataset.titlu){ tituri.dataset.titlu = tituri.textContent; }
  tine(d.lista_intrari);
  tine(d.presetari_alegeri);
  tine(d.catalog);
  tine(d.alegeri);
  if(d.color && ALES && ALES.grupa !== "personaj" && CUNOSCUTE[ALES.id]){ ALES = CUNOSCUTE[ALES.id]; }
  if(d.alegeri_setari && d.alegeri_setari.oras){ ORASE = d.alegeri_setari.oras; }
  S = d;
  if(prima || !schimbat()){ LUCRU = lucruDinStare(d); }
  if(d.alegeri){ GRUPA = {id: d.grupa, alegeri: d.alegeri}; }
  if(d.catalog){ CATALOG = d.catalog; }
  $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
  deseneazaTot();
  if(!ALES){ alege(null, stareAcum(d), ""); }
  else if(d.color){ arataMare(); }
}
function citesteGrupa(g){
  cerere("/api/display?grupa=" + encodeURIComponent(g)).then(function(d){ if(d.result){ primeste(d); } }).catch(function(){ mesaj(TXT.nu_raspunde, true); });
}
function citeste(){
  var q = []; if(GRUPA){ q.push("grupa=" + encodeURIComponent(GRUPA.id)); } if(!ORASE){ q.push("orase=1"); }
  if(S && S.color && ALES && ALES.id && ALES.grupa !== "personaj"){ q.push("alegere_color=" + encodeURIComponent(ALES.id)); }
  var cale = "/api/display" + (q.length ? "?" + q.join("&") : "");
  return cerere(cale).then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || TXT.necitit; return; }
    primeste(d);
    if(!ALES){ arataMare(); }
  }).catch(function(){ $("incarcare").textContent = TXT.nu_raspunde_retea; });
}
$("cauta").addEventListener("input", function(){
  if(!CATALOG){ cerere("/api/display?catalog=1").then(function(d){ if(d.result){ tine(d.catalog); if(GRUPA){ tine(GRUPA.alegeri); } CATALOG = d.catalog; pastreaza(function(){ deseneazaAlegeri(); deseneazaGrupe(); }); } }); }
  deseneazaAlegeri(); deseneazaGrupe();
});
document.querySelectorAll(".setare select[data-cheie]").forEach(function(s){ s.addEventListener("change", function(){
  LUCRU.setari[s.dataset.cheie] = s.value; dupaSchimbare();
  if(s.dataset.cheie === "tema_afisaj" || s.dataset.cheie === "color_picon"){ arataTema(s.dataset.cheie); }
}); });
$("c_minutar").addEventListener("change", function(){ ceas("minutar", $("c_minutar").value); });
document.querySelectorAll("[data-ce]").forEach(function(b){ b.addEventListener("click", function(){ ceas("cronometru", b.dataset.ce); }); });
$("s_text").addEventListener("input", function(){ LUCRU.setari.text = $("s_text").value; mesaj(schimbat() ? TXT.nesalvat : ""); });
$("salveaza").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("lista", textLista()); q.set("evenimente", textEvenimente());
  Object.keys(LUCRU.leduri).forEach(function(k){ q.set(k, LUCRU.leduri[k]); });
  if(S.extensie_afisaj){q.set("stapan_afisaj",LUCRU.setari.stapan_afisaj || "auto");}
  ["control_afisaj", "asteptare", "viteza", "luminozitate", "luminozitate_noapte", "noapte_de_la",
    "noapte_pana_la", "text", "oras", "personaj",
    "personaj_ritm", "personaj_noaptea"].forEach(function(k){ q.set(k, LUCRU.setari[k] || ""); });
  if(S.color){
    q.set("color_osd_zoom", LUCRU.setari.color_osd_zoom || "100");
    q.set("tema_afisaj", LUCRU.setari.tema_afisaj || "");
    ["color_live", "color_picon", "color_animatii", "color_osd_canal"].forEach(function(k){ q.set(k, LUCRU.setari[k] || "nu"); });
    q.set("color_bara", LUCRU.setari.color_bara || "da");
  }
  if(S.mono_disponibil){q.set("mono_hds",LUCRU.setari.mono_hds || "nu");}
  if(S.luminozitate_asteptare !== undefined){ q.set("luminozitate_asteptare", LUCRU.setari.luminozitate_asteptare); }
  if(S.lumina_asteptare !== undefined){ q.set("lumina_asteptare", LUCRU.setari.lumina_asteptare || S.lumina_asteptare); }
  mesaj(TXT.se_salveaza);
  cerere("/api/display-set", "POST", q).then(function(d){
    var cedat = d.compatibilitate && d.compatibilitate.cedat;
    mesaj(d.message, !d.result || (d.leduri || []).some(function(c){ return c.eroare; }) ||
      (d.pornit && !d.scris && !cedat));
    if(d.result){ PREV = false; S = null; primeste(d); }
  }).catch(function(){ mesaj(TXT.nu_raspunde, true); });
});
$("renunta").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("previzualizare", "0");
  PREV = false;
  cerere("/api/display-set", "POST", q).then(function(d){ S = null; ALES = null; primeste(d); mesaj(d.message); }).catch(function(){ mesaj(TXT.nu_raspunde, true); });
});
// pagina inchisa sau parasita cu o previzualizare trimisa: afisajul revine la lista salvata (fetch cu keepalive, ca sa
// plece si cand pagina se inchide, cu antetul CSRF cerut de poarta); receptorul o opreste oricum singur, la termen
window.addEventListener("pagehide", function(){
  if(!PREV){ return; }
  var q = new URLSearchParams(); q.set("previzualizare", "0");
  var o = optiuniCerere("POST", q); o.keepalive = true;
  try { fetch(adresa("/api/display-set"), o); } catch(e){}
  PREV = false;
});
document.addEventListener("visibilitychange", function(){ if(!document.hidden && LUCRU && vizibilSchimbat()){ trimitePrevizualizarea(); } });
citeste().then(function(){ if(S && S.grupe && S.grupe.length){ citesteGrupa(S.grupe[0][0]); } });
setInterval(function(){
  if(document.hidden){ return; }
  citeste();
  if(PREV && vizibilSchimbat()){ trimitePrevizualizarea(); }   // reinnoieste termenul previzualizarii
}, 10000);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
	),
	"js": (
		N_("browser deconectat"),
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
