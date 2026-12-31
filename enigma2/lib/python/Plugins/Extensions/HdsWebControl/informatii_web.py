# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# informatii_web.py: "System Information" in the web interface (HdsWebControl).
#
# On TV: Menu > System Information > About image, Device & Hardware, Tuner Overview, Memory Status, Storage &
# Disks, Network Status (Screens/Information.py) and HDMI Information (Screens/HdsHdmiInfo.py). Here, the same texts from
# the same code: the text of each screen is taken directly from its populate() function (writes to self["text"]),
# and HDMI Information from Components/HdsHdmiDate.py (reads + columns), like on the TV. Read-only.
#
# Routes (common gate HdsJsonResource):
#   GET /api/information?page=about|receiver|tuners|memory|storage|network|hdmi
#   GET /information/<page> page (address from menu.xml; without <page>, "About image")
#
# THREAD: render_GET runs on the enigma2 thread. Temperatures use only the citireFundal cache shared with the TV;
# the first response may say they are being read, and the next refresh receives the worker's measurement.


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


# (page key, class from Screens/Information.py, screen title from the TV)
PAGINI = (
	("despre", "HdsAbout", N_("Despre imagine")),
	("receptor", "HdsReceiverInfo", N_("Receptor și procesor")),
	("tunere", "HdsTunerInfo", N_("Tunere")),
	("memorie", "HdsMemoryInfo", N_("Memorie")),
	("stocare", "HdsStorageInfo", N_("Discuri și stocare")),
	("retea", "HdsNetworkInfo", N_("Rețea")),
)
_PAGE_PATHS = {'despre': 'about', 'receptor': 'receiver', 'tunere': 'tuners', 'memorie': 'memory', 'stocare': 'storage', 'retea': 'network', 'hdmi': 'hdmi'}
_PAGE_IDS = {path: key for key, path in _PAGE_PATHS.items()}

RADACINA_HDMI = "/"        # Tests put a folder with fake /proc/msp here.


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


class _Text(object):
	def __init__(self):
		self.text = ""

	def setText(self, text):
		self.text = text


class _Ecran(dict):
	"""What the screen's populate() uses: self["text"].setText(...)."""
	# The web page has its own controls (e.g. the internal memory cleanup button); populate() leaves out the TV key rows.
	WEB = True


def _textEcran(clasa, Information=None):
	if Information is None:
		from Screens import Information
	cls = getattr(Information, clasa)
	e = _Ecran()
	e["text"] = _Text()
	cls.populate(e)
	return e["text"].text


def _coloanaOsd(O=None):
	"""Last capture common with the log; the web request does not start driver reads."""
	_ = _t
	try:
		if O is None:
			from Components import HdsStareOsd as O
		stare = O.ultima()
	except Exception:
		stare = None
	coloana = [{"titlu": _("Stare OSD și ieșire HDMI")}]

	def rand(eticheta, valoare, ton="normal"):
		lipsa = valoare is None or valoare == ""
		coloana.append({"eticheta": eticheta, "valoare": _("lipsă") if lipsa else valoare,
			"ton": "stins" if lipsa else ton})

	if stare is None:
		rand(_("Captură"), _("indisponibilă"), "stins")
		return coloana
	proaspat = bool(stare.get("proaspat"))
	rand(_("Captură"), _("actualizată") if proaspat else _("veche"), "normal" if proaspat else "atentie")
	complet = stare.get("complet") is True
	rand(_("Integritatea capturii"), _("completă") if complet else _("incompletă"), "normal" if complet else "atentie")
	tranzitie = stare.get("tranzitie")
	rand(_("Tranziție în lot"), (_("da") if tranzitie else _("nu")) if tranzitie is not None else None,
		"atentie" if tranzitie else "normal")
	varsta = stare.get("varsta")
	rand(_("Vechimea capturii"), (_("%s s") % ("%.1f" % max(0.0, varsta)).replace(".", ","))
		if varsta is not None else None)
	rand(_("Date /proc/msp"), _("disponibile") if stare.get("msp") else _("indisponibile"))
	conectat = stare.get("conectat")
	rand(_("Cablu HDMI la captură"), (_("conectat") if conectat else _("deconectat")) if conectat is not None else None)
	rand(_("Afișaj (Formt/DispMode)"), stare.get("disp"))
	rand(_("Culoare (OutColorSpace)"), stare.get("out_color"))
	rand(_("Semnal TMDS"), stare.get("tmds"))
	gp0 = stare.get("gp0")
	rand(_("OSD (GP0 Output)"), (_("x=%s, y=%s; %s x %s") % tuple(gp0)) if gp0 is not None else None)
	moduri = stare.get("moduri") or {}
	rand(_("Mod video (videomode)"), moduri.get("videomode"))
	rand(_("Mod la 50 Hz (videomode_50hz)"), moduri.get("videomode_50hz"))
	rand(_("Mod la 60 Hz (videomode_60hz)"), moduri.get("videomode_60hz"))
	rand(_("Mod la 24 Hz (videomode_24hz)"), moduri.get("videomode_24hz"))
	return coloana


def _hdmi(D=None, O=None):
	if D is None:
		from Components import HdsHdmiDate as D
	ales = None
	try:
		from Components.config import config
		el = config.av.content.items.get("hds_videomode")
		ales = el.value if el is not None else None
	except Exception:
		ales = None
	s = D.citeste(RADACINA_HDMI)
	coloane = []
	for col in D.coloane(s, ales):
		randuri = []
		for r in col:
			if r[0] == "titlu":
				randuri.append({"titlu": r[1]})
			else:
				randuri.append({"eticheta": r[1], "valoare": r[2], "ton": r[3]})
		coloane.append(randuri)
	import sys
	if sys.platform != 'win32':
		coloane.append(_coloanaOsd(O))
	return {"result": True, "pagina": "hdmi", "titlu": _t(D.TITLU), "coloane": coloane}


def informatii(pagina, Information=None, D=None, O=None):
	"""GET /api/information?pagina=..."""
	pagina = _PAGE_IDS.get(pagina, pagina)
	lista = paginiMeniu()
	if pagina == "hdmi":
		rez = _hdmi(D, O)
	else:
		gasit = [x for x in PAGINI if x[0] == (pagina or "despre")]
		if not gasit:
			return {"result": False, "message": _t("Pagina „%s” nu există.") % (pagina or "")[:20], "pagini": lista}
		cheie, clasa, titlu = gasit[0]
		rez = {"result": True, "pagina": cheie, "titlu": _t(titlu), "text": _textEcran(clasa, Information)}
	rez["pagini"] = lista
	if rez["pagina"] == "despre":
		# Keep reader details on the existing local-only status page.
		rez["pagini"] = lista + [{"id": "cam_info", "titlu": _t("Starea serverelor"), "href": "/conditional-access"}]
	if rez.get("pagina") in ("memorie", "stocare"):
		# FAQ1612J: the same hint and shortcut as green on the TV pages Memory and Disks and storage.
		from Components.HdsJurnalSistem import ofertaSpatiu
		oferta = ofertaSpatiu()
		if oferta:
			rez["spatiu"] = oferta[0]
			rez["mutare"] = "/settings?id=" + oferta[1] + "&setare=config.usage.hds_spatiu_automat"
	if rez.get("pagina") == "memorie":
		from Components import HdsCacheMemorie as C
		rez["cache_manual"] = C.permis()
		rez["cache_ocupat"] = C.stare()["ocupat"]
		# FAS1612G: the same cleanup offer as yellow on the TV page Memorie (POST /api/cleanup-clear, resetare_web.py)
		from Components import HdsJurnalSistem as J
		rez["curatare"] = J.intrebareCuratenie()
		rez["curatare_ocupat"] = J.curatareInCurs()
		rez["curatare_mesaj"] = J.mesajCuratenie()
	for p in lista:
		if p["href"] == "/information/" + _PAGE_PATHS[rez["pagina"]]:
			rez["titlu"] = p["titlu"]
			break
	return rez


def paginiMeniu():
	"""Category navigation comes from the same tree as on the TV."""
	try:
		from .meniu_web import sectiune
	except ImportError:
		return []
	g = sectiune("info_screen") or {}
	return [{"id": _PAGE_IDS.get(c["web"].rsplit("/", 1)[-1], c["web"].rsplit("/", 1)[-1]), "titlu": c["text"], "href": c["web"]}
		for c in g.get("copii", []) if c.get("web")]


def rute(baza, resource):
	class GolesteCacheResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			from Components import HdsCacheMemorie as C
			ok, mesaj = C.porneste()
			return self._raspunde(request, {"result": ok, "message": _t(mesaj)})

	class InformatiiResource(baza):
		def render_GET(self, request):
			pagina = ""
			valori = (getattr(request, "args", None) or {}).get(b"pagina")
			if valori:
				pagina = valori[0].decode("ascii", "replace")[:20]
			try:
				return self._raspunde(request, informatii(pagina))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	return {b"information": InformatiiResource(), b"memory-clear-cache": GolesteCacheResource()}, PaginaResource()


def pagina(request):
	parts = getattr(request, "postpath", ())
	if parts and (len(parts) != 1 or parts[0] not in {path.encode("ascii") for path in _PAGE_IDS}):
		from twisted.web.resource import NoResource
		return NoResource().render_GET(request)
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
		_drumMeniu("info_screen"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Informații despre receptor</title>
<style>__STIL_COMUN__
  main{max-width:1040px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  nav.file{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px;}
  nav.file button{min-height:40px;padding:6px 12px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;font-size:.88rem;cursor:pointer;}
  nav.file button.ales{background:var(--albastru);border-color:var(--albastru);color:#fff;}
  nav.file a{display:inline-flex;align-items:center;min-height:44px;padding:6px 12px;
    border:1px solid var(--bordura);border-radius:8px;color:var(--text);text-decoration:none;}
  nav.file a[aria-current]{background:var(--albastru);border-color:var(--albastru);color:#fff;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  pre.text{font-family:monospace;font-size:.85rem;line-height:1.45;white-space:pre-wrap;word-break:break-word;margin:0;}
  .coloane{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;}
  .coloane h3{font-size:.95rem;margin:10px 0 6px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .coloane .r{display:flex;justify-content:space-between;gap:10px;padding:4px 0;border-bottom:1px solid var(--bordura);font-size:.88rem;}
  .coloane .r span:last-child{text-align:right;word-break:break-word;}
  .bun{color:#7fdc9a;} .atentie{color:#f5b83d;} .rau{color:#ff8a80;} .stins{color:var(--text-slab);}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
</style>
</head>
<body>
<main>
<h1 id="titlu">Informații despre receptor</h1>
<nav class="file" id="file"></nav>
<section class="card" id="continut"><p class="mesaj" id="mesaj">Se citesc informațiile...</p></section>
<p class="nota">Aceleași ecrane sunt pe televizor, în __DRUM_MENIU__.</p>
</main>
<script>
var CFG = __CONFIG__;
// pagina aleasa: /information/<pagina> (adresa din menu.xml, web=) sau /information?pagina=<pagina>
var PAGINI_URL = {"despre":"about","receptor":"receiver","tunere":"tuners","memorie":"memory","stocare":"storage","retea":"network","hdmi":"hdmi"};
var PAGINI_ID = {"about":"despre","receiver":"receptor","tuners":"tunere","memory":"memorie","storage":"stocare","network":"retea","hdmi":"hdmi"};
var ALES = (PAGINI_ID[location.pathname.split("/")[2]] || new URLSearchParams(location.search).get("pagina") || "despre");
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda){
  var opt = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(metoda === "POST" && CFG.csrf){ opt.headers["X-HDS-CSRF"] = CFG.csrf; }
  return fetch(adresa(cale), opt).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json();
  });
}
function file(d){
  var n = $("file"); n.textContent = "";
  (d.pagini || []).forEach(function(p){
    var b = document.createElement("a"); b.href = adresa(p.href); b.textContent = p.titlu;
    if(p.href === "/information/" + PAGINI_URL[ALES]){ b.setAttribute("aria-current", "page"); }
    n.appendChild(b);
  });
}
// answer of the last cleanup request when it did not reach the worker (refused, disk busy): shown until the next click
var MESAJ_CURATARE = "";
function arata(d){
  var c = $("continut"); c.textContent = "";
  $("titlu").textContent = d.titlu;
  if(d.mutare){
    var info = document.createElement("p"); info.className = "atentie";
    info.textContent = d.spatiu + " ";
    var link = document.createElement("a"); link.href = adresa(d.mutare);
    link.textContent = "Setări de mutare pe stick sau disc";
    info.appendChild(link); c.appendChild(info);
  }
  if(d.curatare || d.curatare_mesaj || (MESAJ_CURATARE && d.pagina === "memorie")){
    var cur = document.createElement("p"); cur.className = "atentie";
    cur.textContent = [MESAJ_CURATARE || d.curatare_mesaj, d.curatare].filter(Boolean).join(" ") + " ";
    if(d.curatare){
      var bc = document.createElement("button"); bc.type = "button";
      bc.textContent = "Curăță acum"; bc.disabled = !!d.curatare_ocupat;
      bc.onclick = function(){
        bc.disabled = true; MESAJ_CURATARE = "";
        cerere("/api/cleanup-clear?categorie=memorie&pas=curata", "POST").then(function(r){
          MESAJ_CURATARE = (r && !r.result && r.message) || "";
          citeste();
        }).catch(function(e){ MESAJ_CURATARE = (e && e.message) || ""; citeste(); });
      };
      cur.appendChild(bc);
    }
    c.appendChild(cur);
  }
  if(d.cache_manual){
    var b = document.createElement("button"); b.type = "button";
    b.textContent = "Clear memory cache"; b.disabled = !!d.cache_ocupat;
    b.onclick = function(){ b.disabled = true; cerere("/api/memory-clear-cache", "POST").then(citeste).catch(citeste); };
    c.appendChild(b);
  }
  if(d.text !== undefined){ var pre = document.createElement("pre"); pre.className = "text"; pre.textContent = d.text; c.appendChild(pre); return; }
  var g = document.createElement("div"); g.className = "coloane";
  (d.coloane || []).forEach(function(col){
    var div = document.createElement("div");
    col.forEach(function(r){
      if(r.titlu !== undefined){ var h = document.createElement("h3"); h.textContent = r.titlu; div.appendChild(h); return; }
      var rd = document.createElement("div"); rd.className = "r";
      var e = document.createElement("span"); e.textContent = r.eticheta; var v = document.createElement("span"); v.textContent = r.valoare; v.className = r.ton || "";
      rd.appendChild(e); rd.appendChild(v); div.appendChild(rd);
    });
    g.appendChild(div);
  });
  c.appendChild(g);
}
function citeste(){
  cerere("/api/information?pagina=" + encodeURIComponent(ALES)).then(function(d){
    file(d);
    if(!d.result){ $("continut").textContent = d.message || "Receptorul nu a putut citi informațiile."; return; }
    arata(d);
  }).catch(function(){ $("continut").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
citeste();
setInterval(function(){ if(ALES === "hdmi" || ALES === "memorie" || ALES === "stocare"){ citeste(); } }, 5000);
setInterval(function(){ if((ALES === "receptor" || ALES === "despre") && document.visibilityState === "visible"){ citeste(); } }, 2000);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
		N_("Informații despre receptor"),
		N_("Se citesc informațiile..."),
		N_("Aceleași ecrane sunt pe televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("Clear memory cache"),
		N_("Setări de mutare pe stick sau disc"),
		N_("Curăță acum"),
		N_("browser deconectat"),
		N_("Receptorul nu a putut citi informațiile."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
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
