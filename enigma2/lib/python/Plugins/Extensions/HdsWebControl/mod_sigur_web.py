# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# mod_sigur_web.py: "Safe mode" in the web interface (HdsWebControl).
#
# Any screen on the receiver has a web interface counterpart. On TV: safe mode message, the first screen after 5
# unexpected interface shutdowns in 10 minutes, and the "What happened" screen (Screens/HdsModSigur.py). Here: the same
# message, the same choices (only when the interface is actually running in safe mode, like on the TV), the same rows
# by group and, as an option, the raw text of the files (shutdown log, error reports, counter), without the rows
# with the web token or passwords. Outside of safe mode, the page shows shutdowns and the last error.
#
# SINGLE LOGIC: state, choices, and texts are in Components/HdsModSigur.py.
#
# Routes (common gate of HdsJsonResource: local network, then ?token= or the associated browser
# cookie; anything that changes something requires cookie, POST,
#   same origin and panel CSRF header): GET /api/safe-mode state, texts, choices, rows, raw file
#   list POST /api/safe-mode-select?choice=normal|settings request for enigma2.sh, then interface
#                                                    restart after 1,5 s (TryQuitMainloop 3; on TV it
#   may require confirmation) GET /api/safe-mode-raw?page=<n> raw text of a file (short
#   title, path separately) GET /safe-mode page (state is read again at 60 s)
#
# THREAD: render_GET / render_POST runs on the enigma2 thread. State and raw text read files of tens of KiB, so on the
# receiver they are read on a thread (Components/HdsModSigur.peFir), and the response leaves after (NOT_DONE_YET);
# without Twisted (PC tests) on the spot. The file imports nothing from enigma2 on load: PC tests provide their module
# (M).

import json

try:
	from twisted.web.server import NOT_DONE_YET
except ImportError:          # On PC, without Twisted: responses leave on the spot.
	NOT_DONE_YET = None

try:
	from html import escape as _escape
except ImportError:  # Python 2 (old tests).
	from cgi import escape as _escape


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _m(M=None):
	if M is not None:
		return M
	from Components import HdsModSigur
	return HdsModSigur


def stare(M=None):
	"""For GET /api/safe-mode."""
	M = _m(M)
	s = M.stare()
	if s.get("activ"):
		mesaj, explicatie = M.textMesaj(), M.textExplicatie(s)
		alegeri = [{"cheie": c, "titlu": t, "descriere": d, "se_poate": bool(p)} for c, t, d, p in M.alegeri(s)
			if c != "detalii"]
	else:
		mesaj = _t("Receptorul merge normal.")
		explicatie = _t("Modul sigur pornește singur după %d opriri neașteptate ale interfeței în 10 minute. "
			"Poate opri temporar extensiile indicate de jurnalul căderii. Aici și pe receptor poți alege cum continui.") % M.PRAG
		alegeri = []
	return {
		"result": True,
		"activ": bool(s.get("activ")),
		"titlu": M.titlu(),
		"mesaj": mesaj,
		"explicatie": explicatie,
		"alegeri": alegeri,
		"randuri": [list(r) for r in M.randuri(s)],
		"pagini": [{"titlu": t, "cale": c} for t, c, _x in M.paginiBrute(cu_text=False)],
	}


def bandaPanou(M=None):
	"""Panel banner text (/api/statusinfo, "mod_sigur" key): "" outside of safe mode. Cheap: environment only."""
	try:
		return _m(M).textPanou()
	except Exception:
		return ""


def textFonturi(M=None):
	"""Phrase for /api/fonts ("mod_sigur" key): "" outside of safe mode."""
	try:
		return _m(M).textPentruFonturi()
	except Exception:
		return ""


def alege(argumente, M=None, sesiune=None):
	"""POST /api/safe-mode-select: "normal" or "setari", only in safe mode; then interface restart."""
	M = _m(M)
	alegere = (argumente.get("alegere") or "").strip()
	if alegere not in ("normal", "setari"):
		return {"result": False, "message": _t("Alegere necunoscută.")}
	if not M.activ():
		return {"result": False, "message": _t("Receptorul nu este în modul sigur.")}
	ok, text = M.pornesteNormal() if alegere == "normal" else M.punInapoiSetarile()
	if not ok:
		return {"result": False, "message": text}
	# TryQuitMainloop asks on TV when a recording is in progress or close: the response here cannot know what is chosen
	# there, so it states it (at "No" the request is deleted and safe mode continues).
	intreaba = sesiune is not None and M.repornireCuIntrebare(sesiune)
	if not M.reporneste(sesiune, dupa_ms=1500):
		return {"result": True, "message": text + " " + _t("Alegerea se aplică la următoarea repornire a interfeței.")}
	if intreaba:
		return {"result": True, "message": text + " " + _t("Pe televizor se cere o confirmare: o înregistrare e în curs "
			"sau începe curând. Alegerea se face numai dacă răspunzi Da acolo.")}
	if getattr(M, "codRepornire", lambda: 3)() == 2:
		return {"result": True, "message": text + " " + _t("Receptorul se repornește. Pagina se reîncarcă singură când răspunde din nou.")}
	return {"result": True, "message": text + " " + _t("Interfața se repornește. Pagina se reîncarcă singură în "
		"câteva secunde.")}


def brut(argumente, M=None):
	"""GET /api/safe-mode-raw?pagina=<n>: raw text of a file, without secrets."""
	M = _m(M)
	pagini = M.paginiBrute()
	try:
		n = int(argumente.get("pagina") or 0)
	except ValueError:
		n = 0
	if not pagini:
		return {"result": False, "message": _t("Nu există niciun fișier de arătat.")}
	n %= len(pagini)
	titlu, cale, text = pagini[n]
	return {"result": True, "pagina": n, "numar": len(pagini), "titlu": titlu, "cale": cale, "text": text}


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


def rute(baza, resource, M=None, sesiune=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py;
	`sesiune` is a function that returns the enigma2 session (plugin._session is set only at session startup)."""

	def _ses():
		try:
			return sesiune() if sesiune is not None else None
		except Exception:
			return None

	def _peFir(obiect, request, lucru):
		"""work() on a thread (Components/HdsModSigur.peFir), response sent from the enigma2 thread; without Twisted on the spot."""
		if NOT_DONE_YET is None:
			return obiect._raspunde(request, lucru())

		def gata(rez, eroare):
			try:
				if eroare is not None:
					request.write(obiect._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500))
				else:
					request.write(obiect._raspunde(request, rez))
				request.finish()
			except Exception as e:
				print("[HdsWebControl] mod sigur: raspunsul nu a plecat (browserul a plecat?): %s" % e)
		_m(M).peFir(lucru, gata)
		return NOT_DONE_YET

	class StareResource(baza):
		"""GET /api/safe-mode: read-only."""

		def render_GET(self, request):
			try:
				return _peFir(self, request, lambda: stare(M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class AlegeResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, alege(argumente(request), M, _ses()))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class BrutResource(baza):
		"""GET /api/safe-mode-raw: read-only."""

		def render_GET(self, request):
			try:
				arg = argumente(request)
				return _peFir(self, request, lambda: brut(arg, M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PaginaResource(resource.Resource):
		"""GET /safe-mode: "Safe mode" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"safe-mode": StareResource(),
		b"safe-mode-select": AlegeResource(),
		b"safe-mode-raw": BrutResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gateway as /settings-from-backup and /acceleration."""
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
	return pagina_text(P._STIL_COMUN, config_pagina, _limba()).encode("utf-8", "replace")


def _limba():
	"""Interface language code for <html lang> ("ro", "de" ...), "ro" if it cannot be determined."""
	try:
		from Components.Language import language
		cod = (language.getLanguage() or "").split("_")[0].lower()
	except Exception:
		cod = ""
	cod = "".join(ch for ch in cod if "a" <= ch <= "z")[:3]
	return cod or "ro"


def _e(text):
	return _escape(text or "", quote=True)


def texteScript():
	"""Texts used by the page script, translated, as JSON (the script has no texts of its own)."""
	return json.dumps({
		"nuRaspunde": _t("Receptorul nu răspunde. Verifică dacă este pornit și în aceeași rețea."),
		"neasteptat": _t("Receptorul a răspuns neașteptat."),
		"seAplica": _t("Se aplică alegerea..."),
		"textBrut": _t("Text brut"),
		"peScurt": _t("Pe scurt"),
	}, ensure_ascii=True).replace("</", "<\\/")


def pagina_text(stil, config_pagina, limba="ro"):
	inlocuiri = {
		"__STIL_COMUN__": stil,
		"__CONFIG__": config_pagina,
		"__TEXTE__": texteScript(),
		"__LIMBA__": _e(limba),
		"__TITLU__": _e(_t("Mod sigur")),
		"__SE_CITESTE__": _e(_t("Se citește starea...")),
		"__ALEGERI__": _e(_t("Ce poți face")),
		"__CE_S_A_INTAMPLAT__": _e(_t("Ce s-a întâmplat")),
		"__TEXT_BRUT__": _e(_t("Text brut")),
		"__NOTA_BRUT__": _e(_t("Fișierele așa cum sunt pe receptor, fără rândurile cu parole sau cu cheia interfeței web.")),
		"__FISIERUL__": _e(_t("Fișierul:")),
		"__NOTA_TV__": _e(_t("Pe televizor, același mesaj apare singur la pornire, în modul sigur, și din Meniu > "
			"Informații despre sistem > Mod sigur.")),
	}
	text = PAGINA
	for cheie, valoare in inlocuiri.items():
		text = text.replace(cheie, valoare)
	return text


PAGINA = """<!DOCTYPE html>
<html lang="__LIMBA__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLU__</title>
<style>__STIL_COMUN__
  main{max-width:860px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:.95rem;margin:0 0 10px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .card.avertizare{border-color:#f5b83d;}
  .mare{font-size:1.1rem;line-height:1.45;margin:0 0 8px;font-weight:bold;}
  .acum{font-size:.98rem;line-height:1.45;margin:0;}
  .alegere{padding:10px 0;border-bottom:1px solid var(--bordura);}
  .alegere:last-child{border-bottom:0;}
  .alegere p{margin:6px 0 0;color:var(--text-slab);font-size:.9rem;line-height:1.45;}
  button{min-height:44px;padding:8px 16px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  button.principal{background:#f5b83d;border-color:#f5b83d;color:#101828;}
  button:disabled{opacity:.5;cursor:default;}
  select{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;max-width:100%;}
  table{width:100%;border-collapse:collapse;font-size:.92rem;}
  td{padding:7px 6px;border-bottom:1px solid var(--bordura);text-align:left;vertical-align:top;word-break:break-word;}
  td.eticheta{color:var(--text-slab);width:34%;}
  tr.grupa td{color:#9fb4ff;font-weight:bold;padding-top:14px;border-bottom:1px solid #2a3350;}
  tr.linie td{padding-top:3px;padding-bottom:3px;}
  tr.nota td{color:var(--text-slab);font-size:.82rem;padding-top:2px;}
  .bun{color:#4fd18b;} .atentie{color:#f5b83d;} .rau{color:#ff6b5e;} .stins{color:#8a94a6;}
  pre{white-space:pre-wrap;word-break:break-word;background:#0f1216;border:1px solid var(--bordura);border-radius:8px;padding:10px;font-size:.8rem;max-height:60vh;overflow:auto;}
  .butoane{display:flex;flex-wrap:wrap;gap:10px;align-items:center;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  #caleBrut{overflow-wrap:anywhere;word-break:break-all;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  @media (max-width:560px){ td.eticheta{width:40%;} }
</style>
</head>
<body>
<main>
<h1>__TITLU__</h1>
<p class="mesaj" id="incarcare">__SE_CITESTE__</p>
<div id="continut" class="ascuns">
  <section class="card" id="cardStare"><p class="mare" id="mesajMare"></p><p class="acum" id="explicatie"></p></section>
  <section class="card ascuns" id="cardAlegeri"><h2>__ALEGERI__</h2><div id="alegeri"></div></section>
  <section class="card"><h2>__CE_S_A_INTAMPLAT__</h2><table><tbody id="randuri"></tbody></table></section>
  <section class="card"><h2>__TEXT_BRUT__</h2>
    <div class="butoane"><button type="button" id="comutaBrut">__TEXT_BRUT__</button><select id="fisier" class="ascuns"></select></div>
    <p class="nota">__NOTA_BRUT__</p>
    <p class="nota ascuns" id="caleBrut">__FISIERUL__ <code id="cale"></code></p>
    <pre id="brut" class="ascuns"></pre>
  </section>
  <p class="mesaj" id="mesaj"></p>
  <p class="nota">__NOTA_TV__</p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var T = __TEXTE__;
var brutVizibil = false, ocupat = false;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("deconectat"); }
    return r.json().catch(function(){ return {result: false, message: T.neasteptat + " (HTTP " + r.status + ")"}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function celula(rand, text, clasa){ var td = document.createElement("td"); td.textContent = text; if(clasa){ td.className = clasa; } rand.appendChild(td); return td; }
function arataRanduri(randuri){
  var corp = $("randuri"); corp.textContent = "";
  randuri.forEach(function(r){
    var tr = document.createElement("tr");
    if(r[0] === "titlu"){ tr.className = "grupa"; celula(tr, r[1]).colSpan = 2; }
    else if(r[0] === "linie" || r[0] === "nota"){ tr.className = r[0]; celula(tr, "", "eticheta"); celula(tr, r[1]); }
    else { celula(tr, r[1], "eticheta"); celula(tr, r[2], r[3] === "normal" ? "" : r[3]); }
    corp.appendChild(tr);
  });
}
function arataAlegeri(alegeri){
  var d = $("alegeri"); d.textContent = "";
  $("cardAlegeri").classList.toggle("ascuns", !alegeri.length);
  alegeri.forEach(function(a, i){
    var div = document.createElement("div"); div.className = "alegere";
    var b = document.createElement("button"); b.type = "button"; b.textContent = a.titlu;
    if(i === 0){ b.className = "principal"; }
    b.disabled = !a.se_poate || ocupat;
    b.addEventListener("click", function(){ if(a.cheie === "asistenta"){ location.href = "/assistance"; return; } alege(a.cheie); });
    var p = document.createElement("p"); p.textContent = a.descriere;
    div.appendChild(b); div.appendChild(p); d.appendChild(div);
  });
}
function arataFisiere(pagini){
  var s = $("fisier"), ales = s.value; s.textContent = "";
  pagini.forEach(function(p, i){ var o = document.createElement("option"); o.value = i; o.textContent = p.titlu; s.appendChild(o); });
  if(ales && ales < pagini.length){ s.value = ales; }
}
function citeste(){
  return cerere("/api/safe-mode").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || T.neasteptat; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    $("mesajMare").textContent = d.mesaj; $("explicatie").textContent = d.explicatie;
    $("cardStare").classList.toggle("avertizare", !!d.activ);
    arataAlegeri(d.alegeri || []); arataRanduri(d.randuri || []); arataFisiere(d.pagini || []);
  }).catch(function(){ $("incarcare").textContent = T.nuRaspunde; });
}
function citesteBrut(){
  cerere("/api/safe-mode-raw?pagina=" + encodeURIComponent($("fisier").value || "0")).then(function(d){
    $("brut").textContent = d.result ? d.text : (d.message || T.neasteptat);
    $("cale").textContent = d.result ? d.cale : ""; $("caleBrut").classList.toggle("ascuns", !d.result);
  }).catch(function(){ $("brut").textContent = T.nuRaspunde; });
}
function alege(cheie){
  if(ocupat){ return; }
  ocupat = true;
  Array.prototype.forEach.call(document.querySelectorAll("#alegeri button"), function(b){ b.disabled = true; });
  mesaj(T.seAplica);
  cerere("/api/safe-mode-select?alegere=" + encodeURIComponent(cheie), "POST").then(function(d){
    mesaj(d.message, !d.result);
    if(d.result){ setTimeout(function(){ location.reload(); }, 20000); } else { ocupat = false; citeste(); }
  }).catch(function(){ mesaj(T.nuRaspunde, true); ocupat = false; });
}
$("comutaBrut").addEventListener("click", function(){
  brutVizibil = !brutVizibil;
  $("brut").classList.toggle("ascuns", !brutVizibil); $("fisier").classList.toggle("ascuns", !brutVizibil);
  if(!brutVizibil){ $("caleBrut").classList.add("ascuns"); }
  $("comutaBrut").textContent = brutVizibil ? T.peScurt : T.textBrut;
  if(brutVizibil){ citesteBrut(); }
});
$("fisier").addEventListener("change", citesteBrut);
citeste();
setInterval(function(){ if(!ocupat){ citeste(); } }, 60000);
</script>
</body>
</html>
"""
