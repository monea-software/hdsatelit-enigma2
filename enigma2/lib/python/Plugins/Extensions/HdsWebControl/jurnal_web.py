# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# jurnal_web.py: "What's new" in web interface (HdsWebControl), pair of the screen on TV
# (Screens/HdsJurnalVersiuni.py). Same two parts, from the same module (Components/HdsJurnalVersiuni.sections):
# top what's new (versions not yet seen, or the running version), below "Previous versions", without duplicates.
# As on TV, the previous ones are brought only when asked for (button "Older versions"), then stay collapsed (<details>):
# each opens on touch, so the page doesn't have meters to scroll on phone.
# Types have the colors from TV (new green, fixed yellow, improved light blue).
#
# From web the log is ONLY read: "last seen version" is remembered by the screen on the receiver. If the phone were to
# check it too, the screen that shows itself at first startup after an update would not show anymore.
#
# Routes (via common gateway of HdsJsonResource):
#   GET /api/log {"version", "date", "build", "seen", "titlu_sus", "top": [versions], "bottom":
#                        [versions], "news": [unseen entries, with version], "versions": [all installed
#   versions]}; ?prima=1 brings only what is at the top, "partial" says that there are older ones (?prima=0) GET /log
# page The file imports nothing from enigma2 on load: PC tests give a fake module.


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _limba():
	"""Interface language, two letters, as on TV; Romanian on PC."""
	try:
		from Components.Language import language
		return str(language.getLanguage() or "ro")[:2].lower()
	except Exception:
		return "ro"


def _J():
	from Components import HdsJurnalVersiuni
	return HdsJurnalVersiuni


def date(J=None, lista=None):
	"""Body of GET /api/log. A missing or corrupted file means empty lists, not an error."""
	pasi = date_pasi(J, lista)
	while True:
		try:
			next(pasi)
		except StopIteration as gata:
			return gata.value


def date_pasi(J=None, lista=None):
	"""Transformation is yielded after each entry, without copying all languages."""
	J = J or _J()
	if lista is None:
		lista = J.versiuni()
	curent = J.build_curent()
	vazut = J.ultima_vazuta()
	ruleaza = J.versiunea_care_ruleaza(lista, curent)
	sus, jos = J.sectiuni(lista, vazut, curent)
	limba = _limba()

	def intrare(x):
		return {"fel": x["fel"], "eticheta": J.eticheta_tradusa(x["fel"]), "text": J.text(x, limba)}

	reprezentari = {}
	for v in sus + jos:
		xs = []
		for x in v['intrari']:
			xs.append(intrare(x))
			yield
		reprezentari[id(v)] = {
			"versiune": v["versiune"],
			"build": v["build"],
			"data": v["data"],
			"instalata": ruleaza is not None and v["build"] == ruleaza["build"],
			"intrari": xs,
		}
		yield

	noutati = []
	for v in J.versiuni_noi(lista, vazut, curent):
		for x in v['intrari']:
			rand = intrare(x)
			rand["versiune"] = v["versiune"]
			rand["data"] = v["data"]
			noutati.append(rand)
			yield
	if len(sus) == 1 and not (getattr(lista, 'meta', None) and len(J.sectiuni(lista.meta, vazut, curent)[0]) > 1):
		titlu = _t("Ce e nou în versiunea %s") % sus[0]["versiune"]
	elif sus:
		titlu = _t("Ce e nou de la ultima actualizare")
	else:
		titlu = ""
	return {
		"result": True,
		"build": curent,
		"versiune": ruleaza["versiune"] if ruleaza else "",
		"data": ruleaza["data"] if ruleaza else "",
		"vazut": vazut,
		"titlu_sus": titlu,
		"partial": getattr(lista, "partial", False),
		"sus": [reprezentari[id(v)] for v in sus],
		"jos": [reprezentari[id(v)] for v in jos],
		"noutati": noutati,
		"versiuni": [reprezentari[id(v)] for v in sus + jos],
	}


def rute(baza, resource, J=None):
	"""Resources: ({name: resource under /api}, page resource /log). `baza` is HdsJsonResource from plugin.py."""

	class JurnalResource(baza):
		"""GET /api/log: read only."""

		def render_GET(self, request):
			from twisted.web.server import NOT_DONE_YET
			from enigma import eTimer
			import json
			import time
			cititor = J or _J()
			ceas = eTimer()
			stare = {'inchis': False, 'cerere': None, 'pasi': None, 'limba': None,
				'lista': None, 'trimite': False, 'scris': False}

			def abandon(eroare):
				stare['inchis'] = True
				ceas.stop()
				stare['pasi'] = None
				if stare['cerere'] is not None:
					stare['cerere'].inchide()

			def codifica(obiect):
				# JSONEncoder encodes a whole string before yielding. Here, even large
				# strings are escaped in fragments, with the same final JSON.
				if isinstance(obiect, str):
					yield '"'
					for i in range(0, len(obiect), 1024):
						yield json.dumps(obiect[i:i + 1024], ensure_ascii=False)[1:-1]
					yield '"'
				elif isinstance(obiect, dict):
					yield '{'
					for i, (k, v) in enumerate(obiect.items()):
						if i:
							yield ', '
						yield from codifica(k)
						yield ': '
						yield from codifica(v)
					yield '}'
				elif isinstance(obiect, (list, tuple)):
					yield '['
					for i, v in enumerate(obiect):
						if i:
							yield ', '
						yield from codifica(v)
					yield ']'
				else:
					yield json.dumps(obiect)

			def trimite(corp):
				request.setResponseCode(200)
				request.setHeader(b'content-type', b'application/json; charset=utf-8')
				request.setHeader(b'cache-control', b'no-store')
				# Incremental encoder: neither full dumps() nor large body per tick.
				bucati, marime, pasi = [], 0, 0
				for fragment in codifica(corp):
					for i in range(0, len(fragment), 4096):
						bucata = fragment[i:i + 4096].encode('utf-8', 'replace')
						bucati.append(bucata)
						marime += len(bucata)
						pasi += 1
						if marime >= 4096 or pasi >= 64:
							stare['scris'] = True
							request.write(b''.join(bucati))
							bucati, marime, pasi = [], 0, 0
							yield
				if bucati:
					stare['scris'] = True
					request.write(b''.join(bucati))
				request.finish()
				stare['inchis'] = True

			def pas():
				if stare['inchis'] or stare['pasi'] is None:
					return
				if stare['trimite'] and not stare['scris']:
					lista = stare['lista']
					if hasattr(lista, 'actual') and not lista.actual():
						stare['pasi'] = None
						stare['cerere'].cere()
						return
					if stare['limba'] != _limba():
						gata(lista, None)
						return
				try:
					inceput = time.monotonic()
					for _i in range(16):
						next(stare['pasi'])
						if time.monotonic() - inceput >= .004:
							break
				except StopIteration as sfarsit:
					if sfarsit.value is not None:
						lista = stare['lista']
						if hasattr(lista, 'actual') and not lista.actual():
							stare['pasi'] = None
							stare['cerere'].cere()
							return
						if stare['limba'] != _limba():
							gata(lista, None)
							return
						stare['pasi'] = trimite(sfarsit.value)
						stare['trimite'] = True
					else:
						ceas.stop()
						stare['pasi'] = None
						return
				except Exception as eroare:
					abandon(eroare)
					try:
						request.finish()
					except Exception:
						pass
					return
				ceas.start(1, True)

			def gata(lista, eroare):
				if stare['inchis']:
					return
				if eroare:
					request.write(self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500))
					request.finish()
					stare['inchis'] = True
					return
				stare['lista'], stare['limba'] = lista, _limba()
				stare['trimite'] = False
				stare['pasi'] = date_pasi(cititor, lista)
				ceas.start(1, True)

			ceas.callback.append(pas)
			request.notifyFinish().addErrback(abandon)
			args = getattr(request, 'args', {}) or {}
			if args.get(b'prima') in ([b'1'], [b'0']):
				stare['cerere'] = cititor.pregateste(gata, limba=_limba(), curent=cititor.build_curent(),
					complet=True if args[b'prima'] == [b'0'] else cititor.NOI, vazut=cititor.ultima_vazuta())
			else:
				stare['cerere'] = cititor.pregateste(gata)
			return NOT_DONE_YET

	class PaginaResource(resource.Resource):
		"""GET /log: "What's new" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	return {b"log": JurnalResource()}, PaginaResource()


def pagina(request):
	"""Same gate as the panel (local network, then ?token= or associated browser cookie); an unconnected browser receives
	the association page. Page changes nothing, so it doesn't receive the CSRF token."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		_secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou("", "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__", config_pagina)


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ce e nou</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 4px;}
  .subtitlu{color:var(--text-slab);font-size:.85rem;margin:0 0 16px;min-height:1.2em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin-bottom:16px;}
  .card h2{font-size:.95rem;margin:0 0 12px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .versiune{margin-bottom:20px;}
  .versiune:last-child{margin-bottom:0;}
  .versiune h3{font-size:1rem;margin:0 0 2px;}
  .cand{color:var(--text-slab);font-size:.85rem;margin:0 0 8px;}
  details.versiune{margin-bottom:8px;border-bottom:1px solid var(--bordura);}
  details.versiune summary{cursor:pointer;min-height:44px;display:flex;align-items:center;gap:10px;font-size:1rem;font-weight:600;}
  details.versiune summary .cand{margin:0;font-weight:400;}
  details.versiune[open] summary{margin-bottom:6px;}
  ul{list-style:none;margin:0;padding:0;}
  li{display:flex;gap:10px;align-items:flex-start;padding:7px 0;border-bottom:1px solid var(--bordura);font-size:.92rem;line-height:1.45;}
  li:last-child{border-bottom:none;}
  .fel{flex:0 0 auto;min-width:110px;font-size:.8rem;text-transform:uppercase;letter-spacing:.04em;padding:3px 8px;border-radius:999px;text-align:center;color:#10162a;font-weight:600;}
  .f-nou{background:#4fd18b;} .f-reparat{background:#f5b83d;} .f-imbunatatit{background:#9fb4ff;}
  .gol{color:var(--text-slab);font-size:.9rem;margin:0;}
  #maiVechi{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  footer{color:var(--text-slab);font-size:.8rem;display:flex;flex-wrap:wrap;gap:8px 18px;}
  /* pe telefon eticheta sta deasupra textului, altfel randul ar ramane cu doua degete latime */
  @media(max-width:520px){
    li{flex-direction:column;gap:4px;}
    .fel{min-width:0;align-self:flex-start;}
  }
</style>
</head>
<body>
<main>
<h1>Ce e nou</h1>
<p class="subtitlu" id="subtitlu"></p>
<div class="card">
  <h2 id="titluSus">Ce e nou</h2>
  <div id="sus"><p class="gol">Se încarcă...</p></div>
</div>
<div class="card" id="cardJos" style="display:none">
  <h2>Versiunile de dinainte</h2>
  <button type="button" id="maiVechi">Versiunile mai vechi</button>
  <div id="jos"></div>
</div>
<footer><a href="/menu">Tot meniul receptorului</a></footer>
</main>
<script>
var CFG = __CONFIG__;
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function gol(text){
  var p = document.createElement("p");
  p.className = "gol";
  p.textContent = text;
  return p;
}
function randIntrare(x){
  // textele jurnalului intra in pagina NUMAI prin textContent, niciodata ca bucata de HTML
  var li = document.createElement("li");
  var fel = document.createElement("span");
  fel.className = "fel f-" + (x.fel || "");
  fel.textContent = x.eticheta || "";
  var text = document.createElement("span");
  text.textContent = x.text || "";
  li.appendChild(fel);
  li.appendChild(text);
  return li;
}
function listaIntrari(v){
  var ul = document.createElement("ul");
  (v.intrari || []).forEach(function(x){ ul.appendChild(randIntrare(x)); });
  return ul;
}
function numeVersiune(v){
  return "Versiunea " + v.versiune + (v.instalata ? " (instalată acum)" : "");
}
// versiunile de sus: deschise, cu titlu
function listaVersiuni(cutie, versiuni){
  for(var i = 0; i < versiuni.length; i++){
    var v = versiuni[i];
    var sectiune = document.createElement("div");
    sectiune.className = "versiune";
    var titlu = document.createElement("h3");
    titlu.textContent = numeVersiune(v);
    sectiune.appendChild(titlu);
    if(v.data){
      var cand = document.createElement("p");
      cand.className = "cand";
      cand.textContent = "din " + v.data;
      sectiune.appendChild(cand);
    }
    sectiune.appendChild(listaIntrari(v));
    cutie.appendChild(sectiune);
  }
}
// versiunile de dinainte: stranse, fiecare se deschide la atingere
function listaStransa(cutie, versiuni){
  for(var i = 0; i < versiuni.length; i++){
    var v = versiuni[i];
    var d = document.createElement("details");
    d.className = "versiune";
    var s = document.createElement("summary");
    var nume = document.createElement("span");
    nume.textContent = numeVersiune(v);
    s.appendChild(nume);
    var cand = document.createElement("span");
    cand.className = "cand";
    cand.textContent = (v.data ? "din " + v.data + " · " : "") + (v.intrari || []).length + " schimbări";
    s.appendChild(cand);
    d.appendChild(s);
    d.appendChild(listaIntrari(v));
    cutie.appendChild(d);
  }
}
var cerute = false;
function arata(d){
  var sus = document.getElementById("sus");
  var jos = document.getElementById("jos");
  sus.textContent = "";
  jos.textContent = "";
  if(d.versiune){
    document.getElementById("subtitlu").textContent =
      "Versiunea instalată acum: " + d.versiune + (d.data ? (", din " + d.data) : "") + ".";
  }
  if(!d.sus || !d.sus.length){
    document.getElementById("titluSus").textContent = "Ce e nou";
    sus.appendChild(gol("Jurnalul versiunilor nu este disponibil pe acest receptor."));
    document.getElementById("cardJos").style.display = "none";
    return;
  }
  document.getElementById("titluSus").textContent = d.titlu_sus || "Ce e nou";
  listaVersiuni(sus, d.sus);
  document.getElementById("cardJos").style.display = (d.partial || (d.jos && d.jos.length)) ? "" : "none";
  // the older versions: only when asked for, as on TV
  var buton = document.getElementById("maiVechi");
  buton.style.display = cerute ? "none" : "";
  buton.disabled = false;
  if(cerute){ listaStransa(jos, d.jos || []); }
  buton.onclick = function(){
    cerute = true;
    if(!d.partial){ arata(d); return; }
    buton.disabled = true;
    incarca(false);
  };
}
function incarca(prima){
return fetch(adresa(prima ? "/api/log?prima=1" : "/api/log?prima=0"), {cache: "no-store", credentials: "same-origin"}).then(function(r){
  if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
  if(!r.ok){ throw new Error("HTTP " + r.status); }
  return r.json();
}).then(function(d){
  arata(d);
}).catch(function(e){
  if(!prima){
    cerute = false;
    document.getElementById("maiVechi").disabled = false;
    document.getElementById("jos").textContent = "";
    document.getElementById("jos").appendChild(gol("Receptorul nu a răspuns (" + e.message + ")."));
    return;
  }
  document.getElementById("sus").textContent = "";
  document.getElementById("sus").appendChild(gol("Receptorul nu a răspuns (" + e.message + ")."));
  document.getElementById("jos").textContent = "";
});
}
incarca(true);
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
		N_("Ce e nou"),
		N_("Se încarcă..."),
		N_("Versiunile de dinainte"),
		N_("Versiunile mai vechi"),
		N_("Tot meniul receptorului"),
	),
	"js": (
		N_("Versiunea"),
		N_("(instalată acum)"),
		N_("din"),
		N_("schimbări"),
		N_("Versiunea instalată acum:"),
		N_(", din"),
		N_("Ce e nou"),
		N_("Jurnalul versiunilor nu este disponibil pe acest receptor."),
		N_("browser deconectat"),
		N_("Receptorul nu a răspuns ("),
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
