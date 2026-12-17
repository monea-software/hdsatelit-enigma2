# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# cauta_setari_web.py: „Caută în meniu” (fost „Caută setări”) in interfata web (HdsWebControl), perechea ecranului de pe televizor
# Screens/HdsCautaSetari.py: cautarea este primul rand din orice pagina a meniului TV.
#
# Acelasi index si aceleasi reguli ca pe televizor (Components/HdsCautaSetari.py): meniurile, intrarile si randurile de
# setari pe care le arata acum meniul receptorului (level=, requires=, conditional=), cautate in limba meniului si in
# romana, fara diacritice si fara majuscule. La fiecare rezultat: drumul din meniu, valoarea de acum (numai la setarile
# simple: Da / Nu, alegeri, numere), descrierea, si
# - pagina web potrivita: un rand din setup.xml duce la pagina generica /settings?id=<cheie>&setare=<setarea> (pagina il
#   alege si il arata); o intrare, la pagina ei (web= din menu.xml) sau la /settings?id=<cheie> pentru un <setup>; un
#   rand al ecranelor noastre, la pagina ecranului (web=); un meniu fara pagina, la /menu;
# - „Deschide pe televizor”: ecranul se deschide pe televizor cu cursorul pe rand (Components/HdsCautaSetari.deschide).
#   Cererea trimite numai cheia rezultatului din index; modulul, ecranul si setarea vin din index, adica din fisierele
#   imaginii, nu din retea. Nu se deschid din web intrarile <code>, oprirea si repornirea receptorului si extensiile
#   (ca la /menu); pentru ele ramane telecomanda.
# Campul „Caută în meniu” e si in capul panoului, al paginii /menu si al paginii /settings (trimite la pagina aceasta).
#
# Rute (poarta comuna a HdsJsonResource; ce schimba ceva cere, cu cookie, POST, aceeasi origine si antetul CSRF):
#   GET  /api/search-settings?q=<text>                 rezultatele (cel mult 60, cele mai potrivite intai)
#   POST /api/search-settings-tv?cheie=<cheie>  deschide rezultatul pe televizor
#   POST /api/search-settings-fix?cheie=a:<id>  CAU0512A: „Repara” la un raspuns pentru o problema deasa
#                                               (Components/HdsCautaRaspunsuri.repara: numai reparatiile imaginii)
#   GET  /search-settings                              pagina (?q=<text> cauta pe loc)
# Raspunsurile la problemele dese (fel „raspuns”) au in plus: textul cu starea de acum, butonul „Repara” cand e ceva de
# reparat, „Deschide pe televizor” si pagina web ale tintei lor si legatura la pagina de ajutor (/help#p=<cheie>).
#
# FIRUL: render_GET / render_POST asteapta pregatirea XML pe lucratorul comun cu TV;
# publicarea indexului si raspunsul HTTP raman pe firul enigma2/reactor.

MAX_TEXT = 60
MAX_CHEIE = 200


def _t(text):
	"""Traducerea enigma2; un text gol ramane gol (gettext ar da antetul fisierului .po)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsWebControl] cauta setari: %s" % text)


def _C():
	from Components import HdsCautaSetari
	return HdsCautaSetari


def _sw():
	from . import scanare_web
	return scanare_web


def _paginaWeb(i):
	"""Pagina web a rezultatului (vezi capul fisierului), sau "" cand ecranul n-are pereche decat pe televizor."""
	from urllib.parse import quote
	if i.fel == "raspuns":
		t = (i.date or {}).get("tinta")
		return _paginaWeb(t) if t is not None else ""
	if i.fel == "rand" and i.setup:
		return "/settings?id=%s&setare=%s" % (quote(i.setup, safe=""), quote(i.setare, safe=""))
	if i.web:
		return i.web
	if i.fel == "intrare" and i.setup:
		return "/settings?id=%s" % quote(i.setup, safe="")
	if i.fel == "grup":
		return "/menu"
	return ""


def _raspuns(i, C, config):
	"""Campurile in plus ale unui raspuns la o problema deasa (CAU0512A)."""
	from Components import HdsCautaRaspunsuri as R
	r = i.date["raspuns"]
	s = R.stare(r, config)
	t = R.tinta(i)
	merge = bool(t is not None and C.poateDeschide(t)[0])
	ajutor = "/help#p=%s" % r["ajutor"] if R.paginaAjutor(r) is not None else ""
	return {"ajutor": s["text"], "repara": s["repara"], "tinta": t.cheie if merge else "",
		"tinta_titlu": t.titlu if t is not None else "", "pagina_ajutor": ajutor, "televizor": merge}


def rezultat(i, C, config=None):
	merge, _fel = C.poateDeschide(i)
	web = _paginaWeb(i)
	if i.fel == "raspuns":
		rez = {"cheie": i.cheie, "fel": i.fel, "titlu": i.titlu, "drum": i.drumText(_t), "valoare": "", "web": web,
			"motiv": ""}
		try:
			rez.update(_raspuns(i, C, config))
		except Exception as eroare:
			_jurnal("raspunsul %s: %s" % (i.cheie, eroare))
			rez.update({"ajutor": i.ajutor, "repara": "", "tinta": "", "televizor": False})
		return rez
	return {
		"cheie": i.cheie,
		"fel": i.fel,
		"titlu": i.titlu,
		"drum": i.drumText(_t),
		"valoare": C.valoare(i, config),
		"ajutor": i.ajutor,
		"web": web,
		"televizor": merge,
		# o intrare cu pagina web (de exemplu resetarea sau oprirea, cu confirmare in pagina) nu are motiv
		"motiv": "" if merge or web else _t("Se deschide numai din telecomandă."),
	}


def cauta(text, config=None, SystemInfo=None, idx=None):
	"""GET /api/search-settings?q=: {"result", "text", "numar", "rezultate"}."""
	C = _C()
	text = (text or "")[:MAX_TEXT]
	if idx is None:
		idx = C.index(config=config, SystemInfo=SystemInfo)
	rez = [rezultat(i, C, config) for i in idx.cauta(text)]
	return {"result": True, "text": text, "numar": len(rez), "rezultate": rez,
		"in_lucru": bool(getattr(idx, '_pluginuri', False) and C._LECTURA_PLUGIN is not None)}


def deschide(cheie, sesiune=None, config=None, SystemInfo=None, laRezultat=None, idx=None):
	"""POST /api/search-settings-tv?cheie=: deschide pe televizor un rezultat din indexul de acum."""
	C = _C()
	if idx is None:
		idx = C.index(config=config, SystemInfo=SystemInfo)
	i = idx.dupaCheie((cheie or "")[:MAX_CHEIE])
	if i is None:
		return {"result": False, "message": _t("Rezultatul nu mai e în meniu. Caută din nou.")}
	merge, _fel = C.poateDeschide(i)
	if not merge:
		return {"result": False, "message": _t("Se deschide numai din telecomandă.")}
	W = _sw()
	if sesiune is None:
		sesiune = W._sesiune()
	refuz = W._ocupat(sesiune)
	if refuz:
		return {"result": False, "message": refuz}
	def raspuns(dlg):
		if dlg is None:
			return {"result": False, "message": _t("Ecranul nu s-a deschis pe televizor. Detalii în jurnalul receptorului.")}
		return {"result": True, "message": _t("S-a deschis pe televizor: %s.") % i.nume}

	try:
		dlg = C.deschide(sesiune, i, config=config,
			laDeschidere=(lambda dlg: laRezultat(raspuns(dlg))) if laRezultat else None)
	except Exception as eroare:
		_jurnal("deschiderea %s pe televizor: %s" % (i.cheie, eroare))
		return {"result": False, "message": _t("Ecranul nu s-a deschis pe televizor (%s).") % eroare}
	if isinstance(dlg, C.DeschiderePlugin):
		return dlg
	if dlg is None:
		return {"result": False, "message": _t("Ecranul nu s-a deschis pe televizor. Detalii în jurnalul receptorului.")}
	return {"result": True, "message": _t("S-a deschis pe televizor: %s.") % i.nume}


def repara(cheie, config=None, SystemInfo=None, idx=None):
	"""POST /api/search-settings-fix?cheie=a:<id>: „Repara” la un raspuns din indexul de acum."""
	C = _C()
	if idx is None:
		idx = C.index(config=config, SystemInfo=SystemInfo)
	i = idx.dupaCheie((cheie or "")[:MAX_CHEIE])
	if i is None or i.fel != "raspuns":
		return {"result": False, "message": _t("Rezultatul nu mai e în meniu. Caută din nou.")}
	from Components import HdsCautaRaspunsuri as R
	ok, mesaj = R.repara(i.date["raspuns"], config)
	return {"result": bool(ok), "message": mesaj}


def argumente(request):
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in ("q", "cheie"):
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def rute(baza, resource):
	def dupaIndex(obiect, request, functie):
		imediate = []
		asteapta = [False]
		def gata(idx, eroare):
			if getattr(request, "_disconnected", False):
				return
			rezultat = (obiect._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)
				if eroare is not None else functie(idx))
			if not asteapta[0]:
				imediate.append(rezultat)
			else:
				from twisted.web.server import NOT_DONE_YET
				if rezultat != NOT_DONE_YET:
					request.write(rezultat)
					request.finish()
		anuleaza = _C().pregatesteIndex(gata)
		if imediate:
			return imediate[0]
		asteapta[0] = True
		try:
			request.notifyFinish().addErrback(anuleaza)
		except Exception:
			anuleaza()
			raise
		from twisted.web.server import NOT_DONE_YET
		return NOT_DONE_YET

	class CautaResource(baza):
		def render_GET(self, request):
			return dupaIndex(self, request, lambda idx: self._cautaPregatit(request, idx))

		def _cautaPregatit(self, request, idx):
			try:
				return self._raspunde(request, cauta(argumente(request).get("q", ""), idx=idx))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class TelevizorResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			return dupaIndex(self, request, lambda idx: self._deschidePregatit(request, idx))

		def _deschidePregatit(self, request, idx):
			try:
				def gata(rez):
					if not getattr(request, "_disconnected", False):
						request.write(self._raspunde(request, rez))
						request.finish()
				rez = deschide(argumente(request).get("cheie", ""), laRezultat=gata, idx=idx)
				if isinstance(rez, _C().DeschiderePlugin):
					from twisted.web.server import NOT_DONE_YET
					try:
						request.notifyFinish().addErrback(rez.anuleaza)
					except Exception:
						rez.anuleaza()
						raise
					return NOT_DONE_YET
				return self._raspunde(request, rez)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)

	class ReparaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			return dupaIndex(self, request, lambda idx: self._reparaPregatit(request, idx))

		def _reparaPregatit(self, request, idx):
			try:
				return self._raspunde(request, repara(argumente(request).get("cheie", ""), idx=idx))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {b"search-settings": CautaResource(), b"search-settings-tv": TelevizorResource(),
		b"search-settings-fix": ReparaResource()}
	return api, PaginaResource()


def pagina(request):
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
<title>Caută în meniu</title>
<style>__STIL_COMUN__
  main{max-width:880px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  form.cauta{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 6px;}
  form.cauta input{flex:1 1 270px;min-width:0;min-height:48px;padding:8px 12px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;font-size:1.05rem;}
  form.cauta input:focus{outline:2px solid #85baff;outline-offset:1px;}
  main :is(button,a):focus-visible{outline:3px solid #85baff;outline-offset:3px;}
  form.cauta button{min-width:7em;flex:1 0 auto;font-size:1rem;color:#fff;}
  #confirma{background:#09683c;}
  #sterge{background:#91323d;}
  .stare{display:flex;justify-content:space-between;gap:12px;color:var(--text-slab);font-size:.85rem;min-height:1.3em;margin:4px 0 10px;}
  .rezultat{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:10px 14px;margin:0 0 8px;}
  .rezultat .cap{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 12px;align-items:baseline;}
  .rezultat .titlu{font-size:1rem;}
  .rezultat .valoare{color:#9fb4ff;font-size:.9rem;}
  .rezultat .drum{color:var(--text-slab);font-size:.82rem;margin:2px 0 0;}
  .rezultat .ajutor{color:var(--text-slab);font-size:.82rem;line-height:1.4;margin:6px 0 0;}
  .rezultat .actiuni{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:8px 0 0;}
  .rezultat .motiv{color:var(--text-slab);font-size:.8rem;}
  .rezultat.raspuns{border-color:#5b7bd5;}
  button.repara{background:#2f5d3a;border-color:#46b06a;}
  button{min-height:40px;padding:6px 12px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;font-size:.85rem;cursor:pointer;}
  .mesaj{margin:8px 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
</style>
</head>
<body>
<main>
<h1>Caută în meniu</h1>
<form class="cauta" id="forma" action="/search-settings" method="get" role="search">
  <input type="search" id="text" name="q" maxlength="60" placeholder="Scrie un cuvânt, de exemplu subtitrări" aria-label="Caută în meniu" autocomplete="off" autofocus enterkeyhint="search">
  <button type="button" id="sterge">Șterge</button>
  <button type="submit" id="confirma">Confirmă</button>
</form>
<div class="stare"><span id="numar" aria-live="polite"></span><a id="meniu" href="/menu">Tot meniul receptorului</a></div>
<p class="mesaj" id="mesaj">Scrie câteva litere din numele meniului sau al setării.</p>
<div id="rezultate"></div>
</main>
<script>
var CFG = __CONFIG__;
var ceas = null, numarCerere = 0, pending = false, focusRequested = false;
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
function element(tag, clasa, text){ var e = document.createElement(tag); if(clasa){ e.className = clasa; } if(text){ e.textContent = text; } return e; }
function deschide(cheie){
  var q = new URLSearchParams(); q.set("cheie", cheie);
  mesaj("Se deschide pe televizor...");
  cerere("/api/search-settings-tv", "POST", q).then(function(d){ mesaj(d.message, !d.result); }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
function repara(cheie){
  var q = new URLSearchParams(); q.set("cheie", cheie);
  mesaj("Se repară pe receptor...");
  cerere("/api/search-settings-fix", "POST", q).then(function(d){ mesaj(d.message, !d.result); if(d.result){ setTimeout(cauta, 1500); } }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
function rezultat(r){
  var div = element("div", "rezultat" + (r.fel === "raspuns" ? " raspuns" : ""));
  div.dataset.key = r.cheie || r.titlu;
  var cap = element("div", "cap");
  cap.appendChild(element("span", "titlu", r.titlu));
  if(r.valoare){ cap.appendChild(element("span", "valoare", r.valoare)); }
  div.appendChild(cap);
  div.appendChild(element("div", "drum", r.drum));
  if(r.ajutor){ div.appendChild(element("p", "ajutor", r.ajutor)); }
  var a = element("div", "actiuni");
  if(r.repara){ var p = element("button", "repara", r.repara); p.type = "button"; p.addEventListener("click", function(){ repara(r.cheie); }); a.appendChild(p); }
  if(r.web){ var l = element("a", "", "Pagina web"); l.href = adresa(r.web); a.appendChild(l); }
  if(r.pagina_ajutor){ var h = element("a", "", "Pagina de ajutor"); h.href = adresa(r.pagina_ajutor); a.appendChild(h); }
  if(r.televizor){ var b = element("button", "", "Deschide pe televizor"); b.type = "button"; b.addEventListener("click", function(){ deschide(r.tinta || r.cheie); }); a.appendChild(b); }
  else if(r.motiv){ a.appendChild(element("span", "motiv", r.motiv)); }
  div.appendChild(a);
  return div;
}
function arata(d){
  var c = $("rezultate"), active = document.activeElement;
  var row = c.contains(active) && active.closest(".rezultat");
  c.textContent = "";
  $("numar").textContent = "Rezultate: " + d.numar;
  mesaj(d.numar ? "" : "Nimic din meniu nu se potrivește. Încearcă un alt cuvânt sau mai puține litere.");
  d.rezultate.forEach(function(r){ c.appendChild(rezultat(r)); });
  if(row){
    var same = Array.from(c.children).find(function(item){ return item.dataset.key === row.dataset.key; });
    var target = same && Array.from(same.querySelectorAll("a, button")).find(function(item){
      return item.textContent === active.textContent && item.tagName === active.tagName;
    });
    (target || $("text")).focus();
  } else if(focusRequested){
    var first = c.querySelector("a, button");
    if(first){ first.focus(); focusRequested = false; }
  }
}
function cauta(refresh){
  clearTimeout(ceas);
  var text = $("text").value.trim();
  var nr = ++numarCerere;
  pending = !!text;
  if(refresh !== true){
    focusRequested = false;
    $("rezultate").textContent = ""; $("numar").textContent = ""; mesaj("");
  }
  try { history.replaceState(null, "", adresa(location.pathname + (text ? "?q=" + encodeURIComponent(text) : ""))); } catch(e) {}
  if(!text){ mesaj("Scrie câteva litere din numele meniului sau al setării."); return; }
  cerere("/api/search-settings?q=" + encodeURIComponent(text)).then(function(d){
    if(nr !== numarCerere){ return; }
    pending = !!(d.result && d.in_lucru);
    if(!d.result){ focusRequested = false; mesaj(d.message, true); return; }
    arata(d);
    if(pending){ ceas = setTimeout(function(){ cauta(true); }, 200); }
    else { focusRequested = false; }
  }).catch(function(){ if(nr === numarCerere){ pending = focusRequested = false; mesaj("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.", true); } });
}
function focusFirst(){
  var first = $("rezultate").querySelector("a, button");
  if(first){ first.focus(); }
  else if(pending){ focusRequested = true; }
  else { $("text").focus(); }
}
$("text").addEventListener("keydown", function(ev){
  if(ev.key === "ArrowDown" && !ev.isComposing){ ev.preventDefault(); focusFirst(); }
});
$("rezultate").addEventListener("keydown", function(ev){
  var target = ev.target, row = target.closest(".rezultat"), next;
  if(!row || ev.altKey || ev.metaKey || ev.ctrlKey){ return; }
  if(ev.key === "ArrowDown" || ev.key === "ArrowUp"){
    var step = ev.key === "ArrowDown" ? "nextElementSibling" : "previousElementSibling";
    while((row = row[step]) && !(next = row.querySelector("a, button"))){}
    if(!next){ next = $("text"); }
  } else if(ev.key === "ArrowRight" || ev.key === "ArrowLeft"){
    var actions = Array.from(row.querySelectorAll("a, button"));
    next = actions[actions.indexOf(target) + (ev.key === "ArrowRight" ? 1 : -1)];
  } else if(ev.key === "Escape"){ next = $("text"); }
  if(next){ ev.preventDefault(); next.focus(); }
});
$("text").addEventListener("input", cauta);
$("sterge").addEventListener("click", function(){
  var t = $("text");
  t.value = ""; t.focus(); cauta();
});
$("forma").addEventListener("submit", function(ev){
  ev.preventDefault();
  focusFirst();
});
$("meniu").href = adresa("/menu");
var inceput = new URLSearchParams(location.search).get("q") || "";
if(inceput){ $("text").value = inceput.slice(0, 60); cauta(); }
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- traducerea paginilor
# Textele sabloanelor de mai sus, traduse la cerere in limba receptorului (traducere_pagini.py). Un text
# nou sau schimbat in sablon se scrie si aici (proba textelor paginilor web il cere).
def N_(text):
	"""Marcaj pentru xgettext (po/Makefile.am, --keyword=N_), fara efect: textele se traduc la folosire."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Caută în meniu"),
		N_("Tot meniul receptorului"),
		N_("Scrie câteva litere din numele meniului sau al setării."),
		N_("Șterge"),
		N_("Confirmă"),
		N_("Scrie un cuvânt, de exemplu subtitrări"),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Se deschide pe televizor..."),
		N_("Receptorul nu răspunde."),
		N_("Pagina web"),
		N_("Deschide pe televizor"),
		N_("Se repară pe receptor..."),
		N_("Pagina de ajutor"),
		N_("Rezultate:"),
		N_("Nimic din meniu nu se potrivește. Încearcă un alt cuvânt sau mai puține litere."),
		N_("Scrie câteva litere din numele meniului sau al setării."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Sablonul in limba receptorului; fara pachetul HdsWebControl (probele de pe PC), sablonul ca atare."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- sfarsitul traducerii paginilor
