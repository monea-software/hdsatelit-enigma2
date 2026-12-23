# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# marime_text_web.py: "Text size" in the web interface (HdsWebControl).
#
# On the receiver: Menu > Interface and appearance > Text size (Screens/FontSetup.py). Here: same percentage, same limits
# and steps, same test, from the same logic (Components/HdsMarimeText.py). Page test changes immediately in the browser;
# on the receiver, the new size is visible in screens opened after saving.
#
# Routes (common gateway of HdsJsonResource; anything that changes something requires, with cookie,
#   POST, same origin and CSRF header): GET /api/size-text saved percentage,
#   limits, and test POST /api/size-text-set?procent=80..130
#   save and apply GET /size-text page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread (a setting and a small file). The module imports nothing
# from enigma2 upon loading: PC tests provide their module (M), settings (config), and skin.


def _m(M=None):
	if M is not None:
		return M
	from Components import HdsMarimeText
	return HdsMarimeText


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def stare(M=None, config=None):
	"""GET /api/size-text."""
	M = _m(M)
	rez = M.stare(config, traducere=_t)
	rez["result"] = True
	return rez


def seteaza(argumente, M=None, config=None, skin_modul=None, configfile=None):
	"""POST /api/size-text-set: a foreign value changes nothing."""
	M = _m(M)
	procent = argumente.get("procent")
	if procent is None:
		rez = stare(M, config)
		rez.update({"result": False, "message": _t("Se alege cu procent=80..130.")})
		return rez
	bun, rezultat = M.seteaza(procent, config=config, skin_modul=skin_modul, configfile=configfile)
	rez = stare(M, config)
	if bun:
		rez.update({"result": True,
			"message": _t("Salvat: %s. Pe televizor se vede în ecranele deschise de acum.") % M.text(rezultat)})
	else:
		rez.update({"result": False, "message": _t(rezultat)})
	return rez


def argumente(request):
	"""Request arguments as text: {key: text}, without token."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie == "token":
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def rute(baza, resource, M=None):
	"""({name: resource under /api}, {name: page resource}). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class SeteazaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, seteaza(argumente(request), M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	return ({b"size-text": StareResource(), b"size-text-set": SeteazaResource()},
		{b"size-text": PaginaResource()})


def pagina(request):
	"""Same gateway as /watchdog: only from home, with the associated browser or ?token=."""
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
	"""Path from TV to screen (meniu_web.drumHtml); without package (PC tests) it remains "Menu"."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("hds_font_setup"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mărimea textului</title>
<style>__STIL_COMUN__
  main{max-width:860px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .reglaj{display:grid;grid-template-columns:minmax(0,1fr) minmax(140px,2fr) 4.5em;gap:14px;align-items:center;}
  .reglaj label{font-size:1rem;}
  .reglaj input[type=range]{width:100%;min-height:44px;accent-color:#9fb4ff;}
  .procent{font-weight:700;font-size:1.15rem;text-align:right;color:#9fb4ff;}
  .capete{display:flex;justify-content:space-between;color:var(--text-slab);font-size:.82rem;grid-column:2;margin-top:-10px;}
  .proba{background:#10162a;border-radius:8px;padding:12px 14px;overflow:hidden;}
  .proba div{white-space:nowrap;overflow:hidden;line-height:1.5;}
  .proba .ales{background:#374ea1;color:#fff;border-radius:4px;padding:0 10px;margin:4px 0;}
  .proba .setare{display:flex;justify-content:space-between;gap:12px;}
  .proba .setare span:last-child{font-weight:700;color:#9fb4ff;}
  .proba .mic{color:#c9d2e3;}
  .butoane{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px;}
  .butoane button{min-height:44px;padding:8px 16px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  .butoane button.principal{background:var(--albastru);border-color:var(--albastru);color:#fff;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  @media (max-width:560px){ .reglaj{grid-template-columns:1fr 4.5em;} .reglaj label{grid-column:1 / span 2;} .capete{grid-column:1;} }
</style>
</head>
<body>
<main>
<h1>Mărimea textului</h1>
<p class="mesaj" id="incarcare">Se citește setarea...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <div class="reglaj">
      <label for="procent">Mărimea tuturor textelor</label>
      <input type="range" id="procent" min="80" max="130" step="5" value="100" aria-describedby="valoare">
      <span class="procent" id="valoare">100%</span>
      <div class="capete"><span id="minim">80%</span><span id="maxim">130%</span></div>
    </div>
    <p class="nota">Proba, cu mărimea aleasă:</p>
    <div class="proba" id="proba"></div>
    <div class="butoane">
      <button type="button" class="principal" id="salveaza">Salvează</button>
      <button type="button" id="implicit">Înapoi la 100%</button>
      <button type="button" id="renunta">Renunță</button>
    </div>
    <p class="mesaj" id="mesaj"></p>
  </section>
  <p class="nota" id="salvat"></p>
  <p class="nota">Procentul se aplică la toate textele de pe televizor, în ecranele pe care le deschizi după salvare. Același reglaj e pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var STARE = null;
// marimile skinului HDSatelit la 1920 se arata aici la jumatate (titlul de 40 devine 20 px la 100%)
var SCARA = 0.5;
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
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function familie(f){ return f === "Bold" ? "700" : "400"; }
function proba(){
  var p = parseInt($("procent").value, 10);
  $("valoare").textContent = p + "%";
  var c = $("proba"); c.textContent = "";
  var r = {};
  (STARE.proba || []).forEach(function(x){ r[x.cheie] = x; });
  function rand(x, clasa){
    // randul probei care nu incape se deruleaza (hds-derulant, cadru_web.py)
    var d = document.createElement("div"); d.className = "hds-derulant" + (clasa ? " " + clasa : "");
    d.textContent = x.text; d.style.fontSize = (x.baza * p / 100 * SCARA).toFixed(1) + "px"; d.style.fontWeight = familie(x.familie);
    if(x.familie === "Fixed"){ d.style.fontStretch = "condensed"; }
    return d;
  }
  if(r.proba_titlu){ c.appendChild(rand(r.proba_titlu)); }
  if(r.proba_rand){ c.appendChild(rand(r.proba_rand)); }
  if(r.proba_ales){ c.appendChild(rand(r.proba_ales, "ales")); }
  if(r.proba_setare && r.proba_valoare){
    var s = document.createElement("div"); s.className = "setare";
    var a = rand(r.proba_setare), b = rand(r.proba_valoare);
    var sa = document.createElement("span"), sb = document.createElement("span");
    sa.textContent = a.textContent; sa.style.cssText = a.style.cssText; sb.textContent = b.textContent; sb.style.cssText = b.style.cssText;
    s.appendChild(sa); s.appendChild(sb); c.appendChild(s);
  }
  if(r.proba_mic){ c.appendChild(rand(r.proba_mic, "mic")); }
  mesaj(p === STARE.procent ? "" : "Nesalvat: " + p + "%. Salvat acum: " + STARE.text + ".");
}
function arata(d){
  STARE = d;
  var i = $("procent"); i.min = d.minim; i.max = d.maxim; i.step = d.pas; i.value = d.procent;
  $("minim").textContent = d.minim + "%"; $("maxim").textContent = d.maxim + "%";
  $("salvat").textContent = "Salvat acum: " + d.text + ". Din fabrică: " + d.implicit + "%.";
  proba();
}
function citeste(){
  return cerere("/api/size-text").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi setarea."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
$("procent").addEventListener("input", proba);
$("implicit").addEventListener("click", function(){ $("procent").value = STARE.implicit; proba(); });
$("renunta").addEventListener("click", function(){ $("procent").value = STARE.procent; proba(); });
$("salveaza").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("procent", $("procent").value);
  mesaj("Se salvează...");
  cerere("/api/size-text-set", "POST", q).then(function(d){
    if(d.procent !== undefined){ arata(d); }
    mesaj(d.message, !d.result);
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
});
citeste();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Mărimea textului"),
		N_("Se citește setarea..."),
		N_("Mărimea tuturor textelor"),
		N_("Proba, cu mărimea aleasă:"),
		N_("Salvează"),
		N_("Înapoi la 100%"),
		N_("Renunță"),
		N_("Procentul se aplică la toate textele de pe televizor, în ecranele pe care le deschizi după "
			"salvare. Același reglaj e pe televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Nesalvat:"),
		N_("%. Salvat acum:"),
		N_("Salvat acum:"),
		N_(". Din fabrică:"),
		N_("Receptorul nu a putut citi setarea."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se salvează..."),
		N_("Receptorul nu răspunde."),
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
