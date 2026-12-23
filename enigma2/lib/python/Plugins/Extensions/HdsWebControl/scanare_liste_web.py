# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# scanare_liste_web.py: "Default channel lists" in the web interface (HdsWebControl).
#
# Every screen on the receiver has a counterpart in the web interface. On TV: Menu > Scan > Default channel
# lists (Screens/HdsListeImplicite.py, advanced mode). Here: same text and same rows, from the same
# functions (HdsListeImplicite.actiuni, are_liste), each with its own web page: satellite, cable,
# terrestrial scan (only for receiver tuners) and import (/import). The old list package wizard has no web
# page; when the image has packages, its row says it opens from the TV.
#
# Routes (common gateway of
#   HdsJsonResource): GET /api/lists-defaults text, rows (key, text, explanation, web
#   page) GET /lists-defaults page
#
# THREAD: render_GET runs on the enigma2 thread; it reads at most a few small .info files. The file imports nothing from
# enigma2 on load: PC tests provide their own module (M).


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _m(M=None):
	if M is not None:
		return M
	from Screens import HdsListeImplicite
	return HdsListeImplicite


def stare(M=None):
	"""GET /api/lists-defaults."""
	M = _m(M)
	cu_liste = M.are_liste()
	return {
		"result": True,
		"titlu": M._t("Liste implicite de canale"),
		"are_liste": cu_liste,
		"text": M.text_intro(cu_liste),
		"actiuni": M.actiuni(M.are_tuner, cu_liste),
	}


def rute(baza, resource, M=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		"""GET /api/lists-defaults: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PaginaResource(resource.Resource):
		"""GET /lists-defaults: page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	return {b"lists-defaults": StareResource()}, PaginaResource()


def pagina(request):
	"""Same gate as /settings-from-backup: local network, then ?token= or associated browser cookie."""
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


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__", config_pagina)


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Liste implicite de canale</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .acum{font-size:1rem;line-height:1.45;margin:0 0 8px;}
  a.actiune{display:block;padding:12px 14px;margin:8px 0 0;border-radius:8px;border:1px solid var(--bordura);color:inherit;text-decoration:none;min-height:44px;}
  a.actiune:hover{background:rgba(255,255,255,.04);}
  .titlu{font-weight:600;display:block;}
  .desc{display:block;color:var(--text-slab);font-size:.85rem;line-height:1.4;margin-top:2px;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;}
  .eroare{color:#ffb4a8;}
</style>
</head>
<body>
<main>
<h1 id="titlu">Liste implicite de canale</h1>
<section class="card">
  <p class="acum" id="text">Se citește...</p>
  <div id="actiuni"></div>
</section>
<p class="mesaj" id="mesaj"></p>
</main>
<script>
var CFG = __CONFIG__;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
fetch(adresa("/api/lists-defaults"), {cache: "no-store", credentials: "same-origin"}).then(function(r){
  if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
  return r.json();
}).then(function(d){
  if(!d.result){ $("text").textContent = d.message || "Receptorul nu a putut citi listele."; return; }
  $("titlu").textContent = d.titlu || "Liste implicite de canale";
  $("text").textContent = d.text;
  var c = $("actiuni"); c.textContent = "";
  (d.actiuni || []).forEach(function(a){
    var l = document.createElement(a.web ? "a" : "div"); l.className = "actiune";
    if(a.web){ l.href = adresa(a.web); }
    var t = document.createElement("span"); t.className = "titlu"; t.textContent = a.text;
    var e = document.createElement("span"); e.className = "desc";
    e.textContent = a.web ? a.explicatie : a.explicatie + " Se deschide de pe televizor.";
    l.appendChild(t); l.appendChild(e); c.appendChild(l);
  });
}).catch(function(){ $("mesaj").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; $("mesaj").className = "mesaj eroare"; });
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
		N_("Liste implicite de canale"),
		N_("Se citește..."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul nu a putut citi listele."),
		N_("Liste implicite de canale"),
		N_("Se deschide de pe televizor."),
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
