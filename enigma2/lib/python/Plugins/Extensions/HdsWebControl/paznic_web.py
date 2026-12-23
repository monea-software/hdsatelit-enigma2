# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# paznic_web.py: "Receiver guard" in the web interface (HdsWebControl).
#
# Every setting on the receiver has a pair in the web
# interface. On TV: Menu > System & Devices > Receiver guard (Screens/HdsPaznic.py). Here: same two settings
# (interface restart when it stops responding, wait), same status and last rows from the guard log, from the
# same logic (Components/HdsPaznic.py). Above the status, as much as the guard says, information about picture
# and movie memory (stare.avertisment, when missing); below the status, measured decoder memory
# (stare.memorie_driver, Components/HdsMemorieDriver.py), then the last crash from an external plugin (stare.plugin_tinut,
# PZI0612A: same text as the message on TV). Information only, no alarm. Pair of the setting
# "Free decoder memory in standby" (config.hds_paznic.repornire_noapte). AVH0112A: and "Force restart when shutdown
# hangs" (config.hds_paznic.repornire_fortata, default Yes; /etc/init.d/hds-oprire-paza from hdsatelit-watchdog).
#
# Routes (common gate HdsJsonResource; anything changing requires cookie, POST, same
#   origin, and CSRF header): GET /api/watchdog settings, choices, status,
#   and log POST /api/watchdog-set?interface=0|1&wait=60|120|300&night=0|1&forced=0|1
#   changes and saves (any) GET /watchdog page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread; calls are short (read two small files). The file
# imports nothing from enigma2 on load: PC tests provide their module (P) and settings (config).


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _p(P=None):
	if P is not None:
		return P
	from Components import HdsPaznic
	return HdsPaznic


def _setari(P, config=None):
	if config is None:
		P.initConfig()
		from Components.config import config
	return bool(config.hds_paznic.interfata.value), int(config.hds_paznic.asteptare.value)


def _noapte(config=None):
	"""config.hds_paznic.repornire_noapte (Components/HdsMemorieDriver.py); missing or unread = Yes, as from factory."""
	try:
		if config is None:
			from Components import HdsMemorieDriver
			HdsMemorieDriver.initConfig()
			from Components.config import config
		v = getattr(config.hds_paznic, "repornire_noapte", None)
		return True if v is None else bool(v.value)
	except Exception:
		return True


def _fortat(P, config=None):
	"""config.hds_paznic.repornire_fortata (Components/HdsPaznic.py); missing or unread = Yes, as from factory."""
	try:
		if config is None:
			P.initConfig()
			from Components.config import config
		v = getattr(config.hds_paznic, "repornire_fortata", None)
		return True if v is None else bool(v.value)
	except Exception:
		return True


def stare(P=None, config=None):
	"""For GET /api/watchdog."""
	P = _p(P)
	interfata, asteptare = _setari(P, config)
	return {
		"result": True,
		"interfata": interfata,
		"asteptare": asteptare,
		"noapte": _noapte(config),
		"fortat": _fortat(P, config),
		"asteptari": [[s, P.textDurata(s)] for s in P.ASTEPTARI_PERMISE_S],
		"stare": P.stare(),
		"jurnal": P.ultimeleRanduriJurnal(randuri=8),
	}


def seteaza(argumente, P=None, config=None):
	"""POST /api/watchdog-set: a foreign value changes nothing."""
	P = _p(P)
	interfata = argumente.get("interfata")
	asteptare = argumente.get("asteptare")
	noapte = argumente.get("noapte")
	fortat = argumente.get("fortat")
	if noapte is not None and noapte not in ("0", "1"):
		rez = stare(P, config)
		rez.update({"result": False, "message": _t("Se alege cu noapte=1 sau noapte=0.")})
		return rez
	if fortat is not None and fortat not in ("0", "1"):
		rez = stare(P, config)
		rez.update({"result": False, "message": _t("Se alege cu fortat=1 sau fortat=0.")})
		return rez
	if interfata is None and asteptare is None and noapte is None and fortat is None:
		rez = stare(P, config)
		rez.update({"result": False, "message": _t("Se alege cu interfata=0|1 sau asteptare=60|120|300.")})
		return rez
	if interfata is not None and interfata not in ("0", "1"):
		rez = stare(P, config)
		rez.update({"result": False, "message": _t("Se alege cu interfata=1 sau interfata=0.")})
		return rez
	schimbari = {"interfata": None if interfata is None else interfata == "1", "asteptare": asteptare}
	if noapte is not None:
		schimbari["noapte"] = noapte == "1"
	if fortat is not None:
		schimbari["fortat"] = fortat == "1"
	reusit, mesaj = P.seteaza(**schimbari)
	rez = stare(P, config)
	rez.update({"result": bool(reusit), "message": mesaj})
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


def _cheiePagina(P):
	"""Key limited to watchdog; script key does not leave for the page."""
	import hashlib
	import hmac
	jeton = P._jetonConfigurat()
	if not jeton:
		return ""
	return hmac.new(jeton.encode("utf-8"), b"hds-paznic-v1", hashlib.sha256).hexdigest()


def rute(baza, resource, P=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class PaznicResource(baza):
		def render(self, request):
			from . import plugin as Web
			cheie = Web._antet(request, b"x-hds-paznic")
			if not cheie or Web.PARAM_JETON in request.args:
				return super().render(request)
			# RULE 0, WEB8: with page key, without checking it, network, method, and
			# CSRF header
			return resource.Resource.render(self, request)

	class StareResource(PaznicResource):
		"""GET /api/watchdog: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(P))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class SeteazaResource(PaznicResource):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, seteaza(argumente(request), P))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class PaginaResource(resource.Resource):
		"""GET /watchdog: "Receiver Watchdog" page."""
		isLeaf = True

		def render_GET(self, request):
			corp = pagina(request)
			from . import cadru_web, paza_model_web, plugin as Web
			if (Web.PARAM_JETON in request.args and Web._jetonValid(request)
					and cadru_web.deImbracat(request, corp) and not paza_model_web.inPaza()):
				# The frame is made here without script keys. The common wrapper
				# receives a page already prepared for inline display.
				secret, _browser = Web._sesiuneDinCerere(request)
				csrf = Web.csrfPentru(secret) if secret else ""
				html = corp.decode("utf-8", "surrogateescape")
				ctx = cadru_web.context(request, html, Web, "", csrf)
				corp = cadru_web.imbraca(html, ctx).encode("utf-8", "surrogateescape")
				# Avoids a second context read by the common frame.
				request.setHeader(b"content-disposition", b"inline")
			return corp

	api = {
		b"watchdog": StareResource(),
		b"watchdog-set": SeteazaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /acceleration and /clock."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	request.setHeader(b"referrer-policy", b"no-referrer")
	cheie = ""
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		cheie = _cheiePagina(P)
		config_pagina = P._configPanou(P.csrfPentru(cheie), "", "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina, cheie).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	"""Path from TV to screen (meniu_web.drumHtml); module loaded alone, without package (tests from PC),
	has no menu, so it remains "Menu"."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina, cheie=""):
	import json
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__CHEIE_PAZNIC__", json.dumps(cheie)).replace("__DRUM_MENIU__",
		_drumMeniu("hds_paznic"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="referrer" content="no-referrer">
<script>
var curenta = new URL(location.href);
if(curenta.searchParams.has("token")){
  curenta.searchParams.delete("token");
  history.replaceState(null, "", curenta.pathname + curenta.search + curenta.hash);
}
</script>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Paznicul receptorului</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .rand{display:grid;grid-template-columns:1fr minmax(150px,220px);gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .rand:last-child{border-bottom:0;}
  .rand label{font-size:.98rem;}
  .rand select{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;}
  .acum{font-size:1rem;line-height:1.45;margin:0;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .jurnal{font-family:monospace;font-size:.78rem;line-height:1.4;white-space:pre-wrap;word-break:break-word;color:var(--text-slab);margin:0;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .info{margin:0 0 10px;}
  .ascuns{display:none;}
  @media (max-width:560px){ .rand{grid-template-columns:1fr;} }
</style>
</head>
<body>
<main>
<h1>Paznicul receptorului</h1>
<p class="mesaj" id="incarcare">Se citește starea...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <p class="acum info ascuns" id="avertisment"></p>
    <p class="acum" id="stare"></p>
    <p class="nota" id="memorie"></p>
    <p class="nota ascuns" id="pluginTinut"></p>
    <p class="nota" id="reporniri"></p>
  </section>
  <section class="card">
    <div class="rand">
      <label for="interfata">Repornește interfața când nu mai răspunde</label>
      <select id="interfata"><option value="1">Da</option><option value="0">Nu</option></select>
    </div>
    <div class="rand" id="randAsteptare">
      <label for="asteptare">Așteaptă înainte de repornire</label>
      <select id="asteptare"></select>
    </div>
    <div class="rand">
      <label for="noapte">Eliberează memoria decodorului în standby</label>
      <select id="noapte"><option value="1">Da</option><option value="0">Nu</option></select>
    </div>
    <div class="rand">
      <label for="fortat">Repornește forțat când oprirea se agață</label>
      <select id="fortat"><option value="1">Da</option><option value="0">Nu</option></select>
    </div>
  </section>
  <p class="nota">Paznicul repornește interfața numai când nu mai dă semn de viață și nici interfața web nu răspunde. În timpul unei scanări, al citirii pistelor sau al unei rotiri de antenă așteaptă. Paznicul plăcii rămâne mereu pornit. Când memoria decodorului nu mai ajunge, receptorul o eliberează singur după câteva minute de standby, fără înregistrări în curs sau în următoarele 30 de minute: se repornește fără să aprindă televizorul și rămâne în standby. Aceleași setări sunt pe televizor, în __DRUM_MENIU__.</p>
  <p class="nota">Dacă oprirea sau repornirea receptorului nu se termină în 2 minute, receptorul se repornește (sau se stinge) singur, ca să nu fie nevoie să-l scoți din priză.</p>
  <section class="card">
    <p class="nota">Jurnalul paznicului, ultimele rânduri</p>
    <pre class="jurnal" id="jurnal"></pre>
  </section>
  <p class="mesaj" id="mesaj"></p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var CHEIE_PAZNIC = __CHEIE_PAZNIC__;
function $(id){ return document.getElementById(id); }
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", referrerPolicy: "no-referrer", headers: {}};
  if(CHEIE_PAZNIC){ optiuni.headers["X-HDS-Paznic"] = CHEIE_PAZNIC; }
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(cale, optiuni).then(function(r){
    if(r.status === 401 && !CHEIE_PAZNIC){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function arata(d){
  if(document.activeElement !== $("interfata")){ $("interfata").value = d.interfata ? "1" : "0"; }
  if(document.activeElement !== $("noapte")){ $("noapte").value = d.noapte === false ? "0" : "1"; }
  if(document.activeElement !== $("fortat")){ $("fortat").value = d.fortat === false ? "0" : "1"; }
  if(document.activeElement !== $("asteptare")){
    var s = $("asteptare"); s.textContent = "";
    (d.asteptari || []).forEach(function(a){ var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; s.appendChild(o); });
    s.value = String(d.asteptare);
  }
  $("randAsteptare").classList.toggle("ascuns", !d.interfata);
  var st = d.stare || {};
  $("avertisment").textContent = st.avertisment || "";
  $("avertisment").classList.toggle("ascuns", !st.avertisment);
  $("stare").textContent = st.text || "";
  $("memorie").textContent = (st.memorie_driver || {}).text || "";
  $("pluginTinut").textContent = st.plugin_tinut || "";
  $("pluginTinut").classList.toggle("ascuns", !st.plugin_tinut);
  var r = [];
  if(st.reporniri){ r.push("Reporniri ale interfeței de la pornirea receptorului: " + st.reporniri + "."); }
  if(st.ultima_actiune_ora){ r.push("Ultima: " + new Date(st.ultima_actiune_ora * 1000).toLocaleString("ro-RO") + "."); }
  $("reporniri").textContent = r.join(" ");
  $("jurnal").textContent = (d.jurnal || []).join("\\n") || "Jurnalul este gol.";
}
function citeste(){
  return cerere("/api/watchdog").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi starea."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
function trimite(cheie, valoare){
  var q = new URLSearchParams(); q.set(cheie, valoare);
  mesaj("Se salvează...");
  cerere("/api/watchdog-set", "POST", q).then(function(d){ mesaj(d.message, !d.result); if(d.asteptari){ arata(d); } })
    .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
$("interfata").addEventListener("change", function(){ trimite("interfata", $("interfata").value); });
$("asteptare").addEventListener("change", function(){ trimite("asteptare", $("asteptare").value); });
$("noapte").addEventListener("change", function(){ trimite("noapte", $("noapte").value); });
$("fortat").addEventListener("change", function(){ trimite("fortat", $("fortat").value); });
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
		N_("Paznicul receptorului"),
		N_("Se citește starea..."),
		N_("Repornește interfața când nu mai răspunde"),
		N_("Da"),
		N_("Nu"),
		N_("Așteaptă înainte de repornire"),
		N_("Eliberează memoria decodorului în standby"),
		N_("Repornește forțat când oprirea se agață"),
		N_("Paznicul repornește interfața numai când nu mai dă semn de viață și nici interfața web nu "
			"răspunde. În timpul unei scanări, al citirii pistelor sau al unei rotiri de antenă așteaptă. "
			"Paznicul plăcii rămâne mereu pornit. Când memoria decodorului nu mai ajunge, receptorul o "
			"eliberează singur după câteva minute de standby, fără înregistrări în curs sau în următoarele 30 "
			"de minute: se repornește fără să aprindă televizorul și rămâne în standby. Aceleași setări sunt "
			"pe televizor, în __DRUM_MENIU__."),
		N_("Dacă oprirea sau repornirea receptorului nu se termină în 2 minute, receptorul se repornește (sau "
			"se stinge) singur, ca să nu fie nevoie să-l scoți din priză."),
		N_("Jurnalul paznicului, ultimele rânduri"),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Reporniri ale interfeței de la pornirea receptorului:"),
		N_("Ultima:"),
		N_("Jurnalul este gol."),
		N_("Receptorul nu a putut citi starea."),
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
