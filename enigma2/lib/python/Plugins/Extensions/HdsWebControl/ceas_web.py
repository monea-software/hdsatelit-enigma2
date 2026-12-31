# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ceas_web.py: "Date and time" in the web interface (HdsWebControl).
#
# Any setting on the receiver has a pair in the web interface.
# On the TV: Settings > System and devices > Date and time (Screens/Time.py): timezone, time source (Internet,
# then transponder / Internet only / transponder only), NTP server, "Sync now" and status. Here: same settings,
# same status, and same button, from the same logic (Components/HdsCeas.py).
#
# Routes (common gate of HdsJsonResource: local network, then ?token= or the associated browser cookie;
# anything that changes something requires cookie, POST, same
#   origin, and panel CSRF header): GET /api/clock receiver time, settings with their choices,
#   and status POST /api/clock-set?source=..&server=..&zone=.. changes and saves (any of them);
#                                                     fus_automat=1|0: timezone by internet (Components/HdsFusTara.py);
#   a chosen timezone switches it to 0 POST /api/clock-sync a
#   synchronization via Internet now GET /clock page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread; calls are short (NTP starts a separate process and
# does not wait for it). The file imports nothing from enigma2 at loading: tests on PC give their module (C).

import time
import sys
from Tools.HdsFormatOra import ora12, textOra

def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _c(C=None):
	if C is not None:
		return C
	from Components import HdsCeas
	return HdsCeas


def stare(C=None, acum=None):
	"""For GET /api/clock."""
	C = _c(C)
	acum = time.time() if acum is None else acum
	s = C.stare()
	return {
		"result": True,
		"ora": textOra("%d.%m.%Y %H:%M:%S", time.localtime(acum)),
		"ora_12": ora12(),
		"ora_utc": int(acum),
		"fus": C.fusCurent(),
		"fus_sistem": bool(getattr(C, "fusSistem", lambda: sys.platform == "win32")()),
		"fusuri": C.fusuri(),
		# zone by internet (Yes) or chosen by user (No), like the row on the TV
		"fus_automat": bool(getattr(C, "fusAutomat", lambda: True)()),
		"fus_automat_alegeri": [["1", _t("Da")], ["0", _t("Nu")]],
		"fus_text": getattr(C, "textFus", lambda: "")(),
		"sursa": s["mod"],
		"surse": [[m, C.textMod(m)] for m in C.MODURI],
		"server": s["server"],
		"server_tara": bool(s.get("server_tara", False)),
		"server_efectiv": s.get("server_efectiv", s["server"]),
		"servere": [[v, _t(t)] for (v, t) in C.SERVERE],
		"in_curs": s["in_curs"],
		"confirmata": s["confirmata"],
		# time status, like on the "Date and time" screen (provisional, saved, secure, and source)
		"stare_ceas": s.get("stare_ceas", ""),
		"sigura": s.get("confirmata"),
		"transponder_pornit": s["transponder_pornit"],
		"sursa_text": s["sursa_text"],
		"ultima_text": s["ultima_text"],
		"ultima": s["ultima"],
	}


def seteaza(argumente, C=None):
	"""POST /api/clock-set: a foreign value changes nothing (nor do others sent with it)."""
	C = _c(C)
	sursa = argumente.get("sursa")
	server = argumente.get("server")
	fus = argumente.get("fus")
	fus_automat = argumente.get("fus_automat")
	server_tara = argumente.get("server_tara")
	ora_12 = argumente.get("ora_12")
	if sursa is None and server is None and fus is None and fus_automat is None and server_tara is None and ora_12 is None:
		rez = stare(C)
		rez.update({"result": False, "message": _t("Nu s-a trimis nimic de schimbat (sursa, server sau fus).")})
		return rez
	extra = {}
	if ora_12 is not None:
		if ora_12 not in ("0", "1"):
			return {"result": False, "message": _t("Alegerea pentru ceasul de 12 ore nu este validă.")}
		extra["ora_12"] = ora_12 == "1"
	if server_tara is not None:
		if server_tara not in ("0", "1"):
			return {"result": False, "message": _t("Invalid choice for the regional NTP server.")}
		extra["server_tara"] = server_tara == "1"
	if fus_automat is not None:
		# only 1 or 0; anything else arrives as text and is refused by HdsCeas.seteaza (without any change)
		extra["fus_automat"] = {"1": True, "0": False}.get(fus_automat, fus_automat)
	reusit, mesaj = C.seteaza(mod=sursa, server=server, fus=fus, **extra)
	rez = stare(C)
	rez.update({"result": bool(reusit), "message": mesaj})
	return rez


def sincronizeaza(C=None):
	"""POST /api/clock-sync."""
	C = _c(C)
	pornit, mesaj = C.sincronizeazaAcum()
	rez = stare(C)
	rez.update({"result": bool(pornit), "message": mesaj})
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


def rute(baza, resource, C=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		"""GET /api/clock: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(C))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class _Schimba(baza):
		schimbaCeva = True

		def fa(self, a):
			raise NotImplementedError

		def render_POST(self, request):
			try:
				return self._raspunde(request, self.fa(argumente(request)))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class SeteazaResource(_Schimba):
		def fa(self, a):
			return seteaza(a, C)

	class SincronizeazaResource(_Schimba):
		def fa(self, a):
			return sincronizeaza(C)

	class PaginaResource(resource.Resource):
		"""GET /clock: "Date and time" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"clock": StareResource(),
		b"clock-set": SeteazaResource(),
		b"clock-sync": SincronizeazaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /acceleration: local network, then ?token= or associated browser cookie; an unconnected browser receives the
	association page. The page changes something on the receiver, so with a cookie, it receives the CSRF token."""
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
		_drumMeniu("time_setup"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data și ora</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .ora{font-size:1.6rem;font-variant-numeric:tabular-nums;margin:0 0 6px;}
  .rand{display:grid;grid-template-columns:1fr minmax(150px,300px);gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .rand:last-child{border-bottom:0;}
  .rand label{font-size:.98rem;}
  .rand select{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;max-width:100%;}
  .butoane{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0 0;}
  .butoane button{min-height:44px;padding:10px 14px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;cursor:pointer;}
  .acum{font-size:1rem;line-height:1.45;margin:0;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .nesigura{color:#ffd28a;}
  .ascuns{display:none;}
  @media (max-width:560px){ .rand{grid-template-columns:1fr;} }
</style>
</head>
<body>
<main>
<h1>Data și ora</h1>
<p class="mesaj" id="incarcare">Se citește ora receptorului...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <p class="ora" id="ora"></p>
    <p class="acum" id="sursaText"></p>
    <p class="nota" id="ultimaText"></p>
  </section>
  <section class="card">
    <div class="rand"><label for="ora12">Ceas de 12 ore, cu AM/PM</label><select id="ora12"></select></div>
    <div class="rand">
      <label for="fus">Fus orar</label>
      <select id="fus"></select>
    </div>
    <div class="rand">
      <label for="fusAuto">Fus orar după internet</label>
      <select id="fusAuto"></select>
    </div>
    <p class="nota" id="fusText"></p>
    <div class="rand">
      <label for="sursa">Sursa orei</label>
      <select id="sursa"></select>
    </div>
    <div class="rand" id="randServerTara">
      <label for="serverTara">NTP server for my country</label>
      <select id="serverTara"></select>
    </div>
    <p class="nota" id="serverEfectiv"></p>
    <div class="rand" id="randServer">
      <label for="server">Server NTP</label>
      <select id="server"></select>
    </div>
  </section>
  <div class="butoane"><button type="button" id="sincronizeaza">Sincronizează acum</button></div>
  <p class="nota">Receptorul nu are ceas propriu cu baterie: la pornire ora vine din ultima oră salvată, apoi se ia din Internet (NTP) și, până reușește, din transponderul canalului. Ora de la un singur transponder rămâne provizorie până o confirmă Internetul sau un al doilea transponder; numai ora sigură se salvează. Aceleași setări sunt pe televizor, în __DRUM_MENIU__.</p>
  <p class="mesaj" id="mesaj"></p>
</div>
</main>
<script>
var CFG = __CONFIG__;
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
function umple(sel, alegeri, ales){
  sel.textContent = "";
  alegeri.forEach(function(a){
    var o = document.createElement("option");
    o.value = Array.isArray(a) ? a[0] : a;
    o.textContent = Array.isArray(a) ? a[1] : a;
    sel.appendChild(o);
  });
  sel.value = ales;
}
function arata(d){
  if(document.activeElement !== $("ora12")){ umple($("ora12"), d.fus_automat_alegeri || [], d.ora_12 ? "1" : "0"); }
  document.documentElement.setAttribute("data-ora12", d.ora_12 ? "1" : "0");
  if(document.activeElement !== $("fus")){ umple($("fus"), d.fusuri || [], d.fus); }
  $("fus").disabled = !!d.fus_sistem;
  $("fusAuto").disabled = !!d.fus_sistem;
  if(document.activeElement !== $("fusAuto")){ umple($("fusAuto"), d.fus_automat_alegeri || [], d.fus_automat ? "1" : "0"); }
  $("fusText").textContent = d.fus_text || "";
  if(document.activeElement !== $("sursa")){ umple($("sursa"), d.surse || [], d.sursa); }
  if(document.activeElement !== $("server")){ umple($("server"), d.servere || [], d.server); }
	  if(document.activeElement !== $("serverTara")){ umple($("serverTara"), d.fus_automat_alegeri || [], d.server_tara ? "1" : "0"); }
	  $("serverEfectiv").textContent = d.server_efectiv || d.server || "";
	  $("server").disabled = !!d.server_tara;
	  $("randServerTara").classList.toggle("ascuns", d.sursa === "dvb");
  $("randServer").classList.toggle("ascuns", d.sursa === "dvb");
  $("sincronizeaza").disabled = d.sursa === "dvb" || d.in_curs;
  $("sursaText").textContent = d.sursa_text || "";
  $("sursaText").classList.toggle("nesigura", d.sigura === false);
  $("ultimaText").textContent = (d.ultima_text || "") + (d.in_curs ? " Se sincronizează acum." : "");
  $("ora").textContent = d.ora;
}
function citeste(){
  return cerere("/api/clock").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi ora."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
function trimite(cheie, valoare){
  var q = new URLSearchParams(); q.set(cheie, valoare);
  mesaj("Se salvează...");
  cerere("/api/clock-set", "POST", q).then(function(d){ mesaj(d.message, !d.result); if(d.fusuri){ arata(d); } })
    .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
$("fus").addEventListener("change", function(){ trimite("fus", $("fus").value); });
$("ora12").addEventListener("change", function(){ trimite("ora_12", $("ora12").value); });
$("fusAuto").addEventListener("change", function(){ trimite("fus_automat", $("fusAuto").value); });
$("sursa").addEventListener("change", function(){ trimite("sursa", $("sursa").value); });
$("server").addEventListener("change", function(){ trimite("server", $("server").value); });
$("serverTara").addEventListener("change", function(){ trimite("server_tara", $("serverTara").value); });
$("sincronizeaza").addEventListener("click", function(){
  mesaj("Se sincronizează...");
  cerere("/api/clock-sync", "POST", new URLSearchParams()).then(function(d){
    mesaj(d.message, !d.result); if(d.fusuri){ arata(d); }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
});
citeste();
setInterval(citeste, 5000);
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
		N_("Data și ora"),
		N_("Ceas de 12 ore, cu AM/PM"),
		N_("Se citește ora receptorului..."),
		N_("Fus orar"),
		N_("Fus orar după internet"),
		N_("Sursa orei"),
		N_("Server NTP"),
		N_("NTP server for my country"),
		N_("Sincronizează acum"),
		N_("Receptorul nu are ceas propriu cu baterie: la pornire ora vine din ultima oră salvată, apoi se "
			"ia din Internet (NTP) și, până reușește, din transponderul canalului. Ora de la un singur "
			"transponder rămâne provizorie până o confirmă Internetul sau un al doilea transponder; numai "
			"ora sigură se salvează. Aceleași setări sunt pe televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Se sincronizează acum."),
		N_("Receptorul nu a putut citi ora."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se salvează..."),
		N_("Receptorul nu răspunde."),
		N_("Se sincronizează..."),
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
