# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# scanare_import_web.py: "Import channels and settings" in the web interface (HdsWebControl).
#
# Every screen on the receiver has a counterpart in the web interface. On TV: Menu > Scan > Import channels and
# settings (Plugins/Extensions/HdsImportSetari/plugin.py). Here: same sources (USB sticks first), same choices,
# same import, from the same module (Components/HdsImportSurse.py): searching, unzipping, backing up, and writing
# files on the import thread, reloading the channel list on the enigma2 thread, one import at a time for TV
# and web. Settings go into settings.din-copie and take effect at the next interface restart (the /settings-from-backup
# page shows their status and restarts it).
#
# Routes (common gateway of HdsJsonResource: local network, then ?token= or associated browser cookie; anything
# that changes something requires cookie, POST, same origin, and panel
#   CSRF header): GET /api/import-sources[?cauta=1] found sources (no new search, except for the first request
#                                          and cauta=1), search and import status, result of the last
#   import POST /api/import?sursa=<id>&canale=1&tunere=1&temporizatoare=0&retea=0&picon=1&generale=1&acces=1&pachete=1
#                                          starts the import (access modules: files copied as-is and
#                                          packages reinstalled, like on TV; plugins: offer only, then installed
#                                          via /api/extensions-install, like in Extensions) POST
#   POST /api/import-other-image?raspuns=da|nu|antena-N|ascunde   first boot answer or summary dismissal
#   POST /api/import-load?nume=<file> backup archive sent from computer, raw bytes in body
#                                          (application/octet-stream, max 32 MB, plugin.py CALE_IMPORT_INCARCA): written
#                                          to /tmp (HdsImportSurse.salveaza_din_calculator, on a separate thread),
#                                          verified, then appears in the source list, on TV and here (Bogdanici13, forum
#   795; TODO 09.11 16:54) GET /import page
#
# First-boot question (Components/HdsImportAltaImagine.py): on TV it is a Yes/No box; here the same question, with
# the source, in the top card of the page, as long as it is open, then the summary (what was brought and what was not)
# and interface restart (/api/settings-from-backup-restart) when antenna settings await it. Status comes in
# /api/import-sources ("alta_imagine"); the answer given on one side closes the question on the other.
#
# THREAD: render_GET / render_POST runs on the enigma2 thread; they respond immediately (searching and unzipping run on
# their own thread, and the page asks again). The file imports nothing from enigma2 on load: PC tests provide their
# own module (M).

_LUCRARI = []    # ongoing tasks (the eTimer of a Task not kept alive is collected and the result no longer arrives)


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _m(M=None):
	if M is not None:
		return M
	from Components import HdsImportSurse
	return HdsImportSurse


def _a(A=None):
	if A is not None:
		return A
	from Components import HdsImportAltaImagine
	return HdsImportAltaImagine


def _texte_setari():
	try:
		from Components import HdsSetariDinCopie
		return HdsSetariDinCopie.texteStare()
	except Exception:
		return []


def banda_panou(A=None):
	"""Banner text on the first page of the interface (plugin.py, /api/statusinfo) while the first boot question is open,
	otherwise "". Does not throw."""
	try:
		return _a(A).banda_panou()
	except Exception:
		return ""


def stare_alta_imagine(A=None):
	"""State of the first boot question for the page; {} when it cannot be read."""
	try:
		return _a(A).stare_publica()
	except Exception:
		return {}


def alta_imagine(a, A=None):
	"""Only the receiver resolves an antenna index to a slot."""
	A = _a(A)
	raspuns = a.get("raspuns", "")
	if raspuns == "ascunde":
		A.ascunde_rezumatul_web()
		return {"result": True, "message": "", "alta_imagine": A.stare_publica()}
	if isinstance(raspuns, str) and raspuns.startswith("antena-"):
		ok, mesaj = A.raspunde(raspuns, "web")
	elif raspuns in ("da", "nu"):
		ok, mesaj = A.raspunde(raspuns == "da", "web")
	else:
		return {"result": False, "message": _t("Răspuns necunoscut.")}
	return {"result": bool(ok), "message": mesaj, "alta_imagine": A.stare_publica()}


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


def sursa_publica(M, s):
	"""What the page sees from a source (without internal keys)."""
	return {
		"id": s["id"],
		"text": M.text_sursa(s),
		"descriere": M.descriere_sursa(s),
		"mediu": s["mediu"],
		"mediu_nume": s["mediu_nume"],
		"data": M.data_text(s.get("timp")),
		"canale": bool(s.get("canale")),
		"setari": bool(s.get("setari")),
		"temporizatoare": bool(s.get("temporizatoare")),
		"buchete": int(s.get("buchete") or 0),
		"retea": bool(s.get("retea")),
		"picon": bool(s.get("picon")),
		"pachete": bool(s.get("pachete")),
		"acces": bool(s.get("acces")),
	}


def surse(a, M=None, texte_setari=None, A=None):
	"""GET /api/import-sources: first request (or search=1) starts the search; others read the common state."""
	M = _m(M)
	st = M.stare()
	if a.get("cauta") == "1" or (st["surse"] is None and not st["cauta"]):
		try:
			M.porneste_cautarea()
		except Exception as eroare:
			return {"result": False, "message": _t("Căutarea nu a pornit: %s.") % eroare}
	st = M.stare()
	lista = [sursa_publica(M, s) for s in (st["surse"] or [])]
	return {
		"result": True,
		"cauta": bool(st["cauta"]),
		"cautat": bool(st["cand"]),
		"surse": lista,
		"fara": M.text_fara_surse() if not lista and not st["cauta"] else "",
		# skipped backup archives (cannot be read), same rows as on TV
		"necitite": M.text_necitite(st.get("necitite")) if hasattr(M, "text_necitite") and not st["cauta"] else [],
		"alegeri": [c for c, _camp in M.ALEGERI],
		"campuri": dict(M.ALEGERI),
		"etichete": dict((c, M.eticheta_alegere(c)) for c, _camp in M.ALEGERI),
		"ajutor": dict((c, M.ajutor_alegere(c)) for c, _camp in M.ALEGERI),
		"implicite": dict(M.ALEGERI_IMPLICITE),
		"ocupat": M.ocupat(),
		"ultimul": st["ultimul"],
		"setari": texte_setari() if texte_setari else _texte_setari(),
		"alta_imagine": stare_alta_imagine(A),
	}


def porneste(a, M=None):
	"""POST /api/import: source preparation, backup and import on their thread (M.porneste_importul), then
	channel list reload on the enigma2 thread; responds immediately."""
	M = _m(M)
	s = M.sursa_dupa_id(a.get("sursa", ""))
	if s is None:
		return {"result": False, "message": _t("Copia aleasă nu mai este în listă. Caută din nou.")}
	alegeri = M.alegeri_efective(dict((c, a.get(c) == "1") for c, _camp in M.ALEGERI), s)
	if not any(alegeri.values()):
		return {"result": False, "message": _t("Alege cel puțin un lucru de importat.")}
	lucrare = []
	terminat = []

	def _gata(rezultat):
		terminat.append(True)
		for l in lucrare:
			if l in _LUCRARI:
				_LUCRARI.remove(l)

	try:
		l = M.porneste_importul(s, alegeri, _gata)
	except Exception as eroare:
		return {"result": False, "message": str(eroare)}
	if l is None:
		return {"result": False, "message": _t("Un import e deja în curs. Așteaptă să se termine.")}
	if not terminat:
		lucrare.append(l)
		_LUCRARI.append(l)
	return {"result": True, "message": _t("Importul a pornit.")}


class _Incarcare(object):
	scrie = [False]      # only one archive written at a time


def incarca(a, octeti, M=None):
	"""POST /api/import-load route work (on a separate thread): archive written and verified; its source ID, so the page can
	select it itself after the new search."""
	import time
	M = _m(M)
	if M.ocupat():
		return {"result": False, "message": _t("Un import e deja în curs. Așteaptă să se termine.")}
	try:
		cale = M.salveaza_din_calculator(a.get("nume", ""), octeti)
	except ValueError as eroare:
		return {"result": False, "message": str(eroare)}
	gasite = M.copii_calculator(time.time() + M.TERMEN_S)
	import posixpath
	return {"result": True, "id": gasite[0]["id"] if gasite else "",
		"message": _t("Arhiva %s a ajuns pe receptor. Alege ce se importă, apoi Importă.") % posixpath.basename(cale)}


def rute(baza, resource, M=None, A=None, fabrica_ceas=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class SurseResource(baza):
		"""GET /api/import-sources: read-only (search reads disks, writes nothing)."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, surse(argumente(request), M, A=A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class AltaImagineResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, alta_imagine(argumente(request), A))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class ImportResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, porneste(argumente(request), M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class IncarcaResource(baza):
		"""POST /api/import-load: archive from PC, raw bytes in body."""
		schimbaCeva = True

		def render_GET(self, request):
			return self._eroare(request, _t("Se trimite cu POST."), 405)

		def render_POST(self, request):
			MM = _m(M)
			if _Incarcare.scrie[0]:
				return self._eroare(request, _t("Se scrie încă arhiva de dinainte. Încearcă din nou."), 503)
			try:
				request.content.seek(0)
				octeti = request.content.read(MM.MAX_ARHIVA + 1)
				a = argumente(request)
			except Exception as eroare:
				return self._eroare(request, _t("Nu am putut citi arhiva: %s") % eroare, 400)
			if len(octeti) > MM.MAX_ARHIVA:
				return self._eroare(request, _t("Arhiva e prea mare: cel mult %d MB.") % (MM.MAX_ARHIVA // (1024 * 1024)), 413)
			from .ecran_pornire_web import porneste_pe_fir
			_Incarcare.scrie[0] = True
			return porneste_pe_fir(request, lambda: incarca(a, octeti, MM), _Incarcare.scrie, 120, fabrica_ceas)

	class PaginaResource(resource.Resource):
		"""GET /import: "Import channels and settings" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"import-sources": SurseResource(),
		b"import": ImportResource(),
		b"import-other-image": AltaImagineResource(),
		b"import-load": IncarcaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /settings-from-backup: local network, then ?token= or associated browser cookie; an unconnected browser
	receives the association page. The page changes something on the receiver, so with cookie it receives the CSRF token."""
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
<title>Import canale și setări</title>
<style>__STIL_COMUN__
  main{max-width:820px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:1rem;margin:0 0 10px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .mediu{font-weight:600;margin:12px 0 6px;color:var(--text-slab);}
  .mediu:first-child{margin-top:0;}
  label.sursa{display:flex;gap:10px;align-items:flex-start;padding:8px 6px;border-radius:8px;cursor:pointer;}
  label.sursa:hover{background:rgba(255,255,255,.04);}
  label.sursa input{margin-top:4px;min-width:20px;min-height:20px;}
  label.sursa > span{min-width:0;overflow-wrap:anywhere;}
  .desc{display:block;color:var(--text-slab);font-size:.85rem;line-height:1.4;overflow-wrap:anywhere;white-space:pre-line;}
  label.alegere{display:flex;gap:10px;align-items:center;min-height:44px;cursor:pointer;}
  label.alegere input{min-width:20px;min-height:20px;}
  label.alegere.stins{opacity:.5;cursor:default;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;white-space:pre-line;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  .butoane{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px;}
  #alta-antene:empty{display:none;}
  button{min-height:44px;padding:8px 16px;border-radius:8px;border:1px solid var(--bordura);background:#2a3140;color:#fff;font:inherit;cursor:pointer;}
  button.verde{background:#1f771f;}
  button:disabled{opacity:.5;cursor:default;}
  .card.alta{border-color:#f5b83d;}
  .intrebare{font-size:1.02rem;line-height:1.45;margin:0 0 8px;}
  ul.lista{margin:4px 0 8px 20px;padding:0;line-height:1.55;}
  h3{font-size:.95rem;margin:10px 0 2px;}
</style>
</head>
<body>
<main>
<h1>Import canale și setări</h1>
<section class="card alta ascuns" id="card-alta" aria-live="polite">
  <h2 id="alta-titlu">Canalele din altă imagine</h2>
  <div id="alta-intrebare-bloc">
    <p class="intrebare" id="alta-intrebare"></p>
    <p class="desc" id="alta-sursa"></p>
    <p class="nota" id="alta-ce"></p>
    <div class="butoane"><button type="button" class="verde" id="alta-da">Da, adu-le</button><button type="button" id="alta-nu">Nu</button></div>
    <div class="butoane" id="alta-antene"></div>
  </div>
  <p class="mesaj ascuns" id="alta-lucreaza">Se aduc canalele și setările...</p>
  <div class="ascuns" id="alta-rezumat">
    <div id="alta-rez-bun">
      <h3>Am adus</h3><ul class="lista" id="alta-adus"></ul>
      <h3>Nu am adus</h3><ul class="lista" id="alta-neadus"></ul>
    </div>
    <p class="mesaj ascuns" id="alta-rez-text"></p>
    <div class="butoane"><button type="button" class="verde ascuns" id="alta-reporneste">Repornește interfața acum</button><button type="button" id="alta-ascunde">Am înțeles</button></div>
  </div>
  <p class="mesaj" id="alta-mesaj"></p>
</section>
<section class="card">
  <h2>Copia din care se importă</h2>
  <div id="surse"><p class="mesaj">Se caută copiile...</p></div>
  <div class="butoane"><button type="button" id="cauta">Caută din nou</button><button type="button" id="din-calculator">Trimite o copie din calculator</button></div>
  <input type="file" id="fisier-calculator" class="ascuns" accept=".gz,.tgz,.tar,.bz2,.tbz2,.xz,.txz,.zip">
  <p class="nota">Copia făcută pe altă imagine (arhiva .tar.gz sau .zip cu lista de canale și setările) se poate trimite și din calculator, fără stick.</p>
</section>
<section class="card">
  <h2>Ce se importă</h2>
  <div id="alegeri"></div>
  <div class="butoane"><button type="button" class="verde" id="importa" disabled>Importă</button></div>
  <p class="mesaj" id="mesaj"></p>
</section>
<section class="card ascuns" id="card-pluginuri" aria-live="polite">
  <h2>Pluginurile din copie</h2>
  <p class="nota">Sunt în sursele receptorului și nu sunt instalate. Fiecare are întrebarea lui, ca la Extensii.</p>
  <div id="pluginuri"></div>
  <p class="mesaj" id="mesaj-pluginuri"></p>
</section>
<section class="card ascuns" id="card-setari">
  <h2>Setările importate</h2>
  <div id="setari"></div>
  <p class="nota"><a href="/settings-from-backup">Setările importate</a>: starea lor și repornirea interfeței.</p>
</section>
<p class="nota">Înainte de import, receptorul păstrează canalele și setările de acum într-o copie de siguranță, care
apare apoi în lista de mai sus („Copiile de siguranță de pe receptor”; se păstrează ultimele cinci): cu ea importul se
poate întoarce. Setările
alese intră la următoarea pornire a interfeței. Pe televizor: Meniu, Scanare, Import canale și setări.</p>
</main>
<script>
var CFG = __CONFIG__;
var ETICHETE = {}, AJUTOR = {}, CAMP = {}, ORDINE = [];
var ales = null, surseAcum = [], alegeri = null, asteapta = null, ultimulVazut = null;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function sursaAleasa(){ for(var i = 0; i < surseAcum.length; i++){ if(surseAcum[i].id === ales){ return surseAcum[i]; } } return null; }
function desenAlegeri(){
  var s = sursaAleasa(), c = $("alegeri"); c.textContent = "";
  ORDINE.forEach(function(k){
    var are = !s || s[CAMP[k]];
    var l = document.createElement("label"); l.className = "alegere" + (are ? "" : " stins");
    var i = document.createElement("input"); i.type = "checkbox"; i.id = "a-" + k;
    i.checked = are && !!alegeri[k]; i.disabled = !are;
    i.addEventListener("change", function(){ alegeri[k] = i.checked; });
    var t = document.createElement("span"); t.textContent = ETICHETE[k] + (are ? "" : " (lipsește din copie)");
    if(AJUTOR[k]){ var d = document.createElement("span"); d.className = "desc"; d.textContent = AJUTOR[k]; t.appendChild(d); }
    l.appendChild(i); l.appendChild(t);
    c.appendChild(l);
  });
  $("importa").disabled = !s || asteapta === "import";
}
function desenNecitite(c, d){
  (d.necitite || []).forEach(function(t){ var p = document.createElement("p"); p.className = "nota"; p.textContent = t; c.appendChild(p); });
}
function desenSurse(d){
  var c = $("surse"); c.textContent = "";
  surseAcum = d.surse || [];
  if(!surseAcum.length){
    var p = document.createElement("p"); p.className = "mesaj";
    p.textContent = d.cauta ? "Se caută copiile pe stick-uri, discuri și în memoria receptorului..." : (d.fara || "");
    c.appendChild(p); desenNecitite(c, d); ales = null; desenAlegeri(); return;
  }
  if(!sursaAleasa()){ ales = surseAcum[0].id; }
  var ultim = null;
  surseAcum.forEach(function(s){
    if(s.mediu_nume !== ultim){
      ultim = s.mediu_nume;
      var h = document.createElement("div"); h.className = "mediu"; h.textContent = s.mediu_nume; c.appendChild(h);
    }
    var l = document.createElement("label"); l.className = "sursa";
    var i = document.createElement("input"); i.type = "radio"; i.name = "sursa"; i.checked = s.id === ales;
    i.addEventListener("change", function(){ ales = s.id; desenAlegeri(); });
    var t = document.createElement("span"); t.textContent = s.text;
    var ds = document.createElement("span"); ds.className = "desc"; ds.textContent = s.descriere;
    t.appendChild(ds); l.appendChild(i); l.appendChild(t); c.appendChild(l);
  });
  desenNecitite(c, d);
  desenAlegeri();
}
function desenSetari(texte){
  $("card-setari").classList.toggle("ascuns", !(texte && texte.length));
  var c = $("setari"); c.textContent = "";
  (texte || []).forEach(function(t){ var p = document.createElement("p"); p.className = "nota"; p.textContent = t; c.appendChild(p); });
}
var ceasCiteste = null;
function programeaza(ms){
  if(ceasCiteste){ clearTimeout(ceasCiteste); }
  ceasCiteste = setTimeout(function(){ ceasCiteste = null; citeste(false); }, ms);
}
function lista(ul, texte){
  ul.textContent = "";
  (texte || []).forEach(function(t){ var li = document.createElement("li"); li.textContent = t; ul.appendChild(li); });
}
function mesajAlta(text, eroare){ var m = $("alta-mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
// intrebarea primei porniri (copia altei imagini): aceeasi stare ca pe televizor
var titluAlta = $("alta-titlu").textContent, progresAlta = $("alta-lucreaza").textContent;
function desenAlta(a){
  a = a || {};
  var deschisa = a.stare === "intrebare", lucreaza = a.stare === "da", rez = a.stare === "gata" && a.rezumat;
  $("card-alta").classList.toggle("ascuns", !(deschisa || lucreaza || rez));
  $("alta-intrebare-bloc").classList.toggle("ascuns", !deschisa);
  $("alta-lucreaza").classList.toggle("ascuns", !lucreaza);
  $("alta-rezumat").classList.toggle("ascuns", !rez);
  $("alta-titlu").textContent = a.titlu || titluAlta;
  $("alta-lucreaza").textContent = a.progres || progresAlta;
  if(deschisa){
    var s = a.sursa || {};
    $("alta-da").classList.toggle("ascuns", !!a.numai_antena);
    $("alta-sursa").classList.toggle("ascuns", !!a.numai_antena);
    var grup = $("alta-antene"), n = (a.antene || []).length;
    while(grup.children.length > n){ grup.removeChild(grup.lastChild); }
    (a.antene || []).forEach(function(text, i){
      if(grup.children[i]){ grup.children[i].textContent = text; return; }
      var b = document.createElement("button");
      b.type = "button"; b.textContent = text;
      b.onclick = function(){ raspundeAlta("antena-" + i); };
      grup.appendChild(b);
    });
    $("alta-intrebare").textContent = a.intrebare || "";
    $("alta-sursa").textContent = (s.mediu_nume ? s.mediu_nume + ": " : "") + (s.text || "");
    $("alta-ce").textContent = a.ce_se_aduce || "";
  }
  if(rez){
    var r = a.rezumat;
    $("alta-rez-bun").classList.toggle("ascuns", !r.ok);
    var note = (r.note || []).join("\\n");
    $("alta-rez-text").classList.toggle("ascuns", !!r.ok && !note);
    $("alta-rez-text").textContent = r.ok ? note : (r.text || "");
    lista($("alta-adus"), r.adus); lista($("alta-neadus"), r.neadus);
    if(r.ok && r.pachete && r.pachete.oferite && r.pachete.oferite.length && !pluginuriVazute){
      pluginuriVazute = true; desenPluginuri(r.pachete.oferite);
    }
    $("alta-reporneste").classList.toggle("ascuns", !(r.ok && r.repornire));
  }
}
// oferta pluginurilor din copie: aceeasi intrebare ca la Extensii si aplicatii (/api/extensions-install, doi pasi)
var pluginuriVazute = false;
function mesajPluginuri(text, eroare){ var m = $("mesaj-pluginuri"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function desenPluginuri(oferite){
  var c = $("pluginuri"); c.textContent = "";
  $("card-pluginuri").classList.toggle("ascuns", !(oferite && oferite.length));
  (oferite || []).forEach(function(p){
    var r = document.createElement("div"); r.className = "butoane";
    var t = document.createElement("span"); t.textContent = p[1] || p[0]; t.style.flex = "1"; t.style.alignSelf = "center";
    var b = document.createElement("button"); b.type = "button"; b.textContent = "Instalează";
    b.addEventListener("click", function(){ instaleazaPlugin(p[0], b); });
    r.appendChild(t); r.appendChild(b); c.appendChild(r);
  });
}
function instaleazaPlugin(nume, b){
  var q = "/api/extensions-install?pachet=" + encodeURIComponent(nume);
  b.disabled = true;
  cerere(q + "&pas=intreaba", "POST").then(function(d){
    if(!d.result || !d.confirmare){ mesajPluginuri(d.message, true); b.disabled = false; return; }
    var cf = d.confirmare;
    if(!confirm(cf.intrebare + ((cf.detalii && cf.detalii.length) ? "\\n\\n" + cf.detalii.join("\\n") : ""))){
      cerere(q + "&pas=renunta", "POST").catch(function(){}); b.disabled = false; return;
    }
    return cerere(q + "&cod=" + encodeURIComponent(cf.cod), "POST").then(function(r){
      mesajPluginuri(r.message, !r.result); if(!r.result){ b.disabled = false; }
    });
  }).catch(function(){ mesajPluginuri("Receptorul nu răspunde.", true); b.disabled = false; });
}
function raspundeAlta(r){
  var butoane = $("alta-intrebare-bloc").querySelectorAll("button");
  butoane.forEach(function(b){ b.disabled = true; });
  cerere("/api/import-other-image?raspuns=" + r, "POST").then(function(d){
    mesajAlta(d.message, !d.result);
    if(d.alta_imagine){ desenAlta(d.alta_imagine); }
    programeaza(800);
  }).catch(function(){ mesajAlta("Receptorul nu răspunde.", true); }).then(function(){
    butoane.forEach(function(b){ b.disabled = false; });
  });
}
function citeste(cauta){
  return cerere("/api/import-sources" + (cauta ? "?cauta=1" : "")).then(function(d){
    if(!d.result){ mesaj(d.message || "Receptorul nu a putut citi sursele.", true); return d; }
    if(!alegeri){ alegeri = d.implicite || {canale: true, tunere: true}; }
    if(d.alegeri){ ORDINE = d.alegeri; ETICHETE = d.etichete || {}; AJUTOR = d.ajutor || {}; CAMP = d.campuri || {}; }
    desenSurse(d); desenSetari(d.setari); desenAlta(d.alta_imagine);
    if(asteapta === "import" && !d.ocupat){
      asteapta = null;
      var u = d.ultimul || {mesaje: []};
      mesaj((u.mesaje || []).join("\\n"), !u.ok);
      desenPluginuri((u.pachete || {}).oferite);
      desenAlegeri();
    }
    if(asteapta === "cauta" && !d.cauta){ asteapta = null; }
    var alta = d.alta_imagine || {};
    if(d.cauta || (asteapta === "import") || alta.stare === "da"){ programeaza(1000); }
    else if(alta.stare === "intrebare"){ programeaza(3000); }
    return d;
  }).catch(function(){ mesaj("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.", true); });
}
$("alta-da").addEventListener("click", function(){ raspundeAlta("da"); });
$("alta-nu").addEventListener("click", function(){ raspundeAlta("nu"); });
$("alta-ascunde").addEventListener("click", function(){
  cerere("/api/import-other-image?raspuns=ascunde", "POST").then(function(d){ mesajAlta(""); desenAlta(d.alta_imagine); }).catch(function(){});
});
$("alta-reporneste").addEventListener("click", function(){
  // ANT0712A: fara intrebare; butonul reporneste interfata, iar randul spune ce se intampla
  mesajAlta("Interfața repornește acum, ca să intre setările antenei.");
  cerere("/api/settings-from-backup-restart", "POST").then(function(d){ mesajAlta(d.message || "", !d.result); }).catch(function(){ mesajAlta("Interfața repornește..."); });
});
$("cauta").addEventListener("click", function(){ asteapta = "cauta"; mesaj(""); $("surse").textContent = "Se caută..."; citeste(true); });
$("importa").addEventListener("click", function(){
  var s = sursaAleasa(); if(!s){ return; }
  var q = [];
  ORDINE.forEach(function(k){ q.push(k + "=" + (($("a-" + k) || {}).checked ? "1" : "0")); });
  var retea = ($("a-retea") || {}).checked ? "\\n\\n" + "Rețeaua se schimbă: legătura poate cădea câteva secunde." : "";
  var acces = ($("a-acces") || {}).checked ? "\\n\\n" + "Modulele de acces vin din copie; fișierele lor de acum se păstrează." : "";
  if(!confirm("Canalele și setările alese se înlocuiesc cu cele din:" + "\\n" + s.text + "\\n\\n" +
    "Cele de acum se păstrează într-o copie de siguranță pe receptor. Continui?" + retea + acces)){ return; }
  $("importa").disabled = true; mesaj("Se pregătește copia...");
  cerere("/api/import?sursa=" + encodeURIComponent(s.id) + "&" + q.join("&"), "POST").then(function(d){
    if(!d.result){ mesaj(d.message, true); desenAlegeri(); return; }
    asteapta = "import"; mesaj(d.message); programeaza(800);
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); desenAlegeri(); });
});
$("din-calculator").addEventListener("click", function(){ $("fisier-calculator").click(); });
$("fisier-calculator").addEventListener("change", function(){
  var f = this.files && this.files[0];
  if(!f){ return; }
  if(f.size > 32 * 1024 * 1024){ mesaj("Arhiva e prea mare: cel mult 32 MB.", true); this.value = ""; return; }
  var b = $("din-calculator"), intrare = this;
  b.disabled = true; mesaj("Se trimite arhiva...");
  var optiuni = {method: "POST", cache: "no-store", credentials: "same-origin", headers: {"Content-Type": "application/octet-stream"}, body: f};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  fetch(adresa("/api/import-load?nume=" + encodeURIComponent(f.name)), optiuni).then(function(r){
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  }).then(function(d){
    b.disabled = false; intrare.value = "";
    if(!d.result){ mesaj(d.message, true); return; }
    if(d.id){ ales = d.id; }
    mesaj(d.message); asteapta = "cauta"; citeste(true);
  }).catch(function(){ b.disabled = false; intrare.value = ""; mesaj("Receptorul nu răspunde.", true); });
});
citeste(false);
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
		N_("Import canale și setări"),
		N_("Canalele din altă imagine"),
		N_("Da, adu-le"),
		N_("Nu"),
		N_("Se aduc canalele și setările..."),
		N_("Am adus"),
		N_("Nu am adus"),
		N_("Repornește interfața acum"),
		N_("Am înțeles"),
		N_("Copia din care se importă"),
		N_("Se caută copiile..."),
		N_("Caută din nou"),
		N_("Trimite o copie din calculator"),
		N_("Copia făcută pe altă imagine (arhiva .tar.gz sau .zip cu lista de canale și setările) se poate trimite și din calculator, fără stick."),
		N_("Ce se importă"),
		N_("Importă"),
		N_("Setările importate"),
		N_("Pluginurile din copie"),
		N_("Sunt în sursele receptorului și nu sunt instalate. Fiecare are întrebarea lui, ca la Extensii."),
		N_("<a href=\"/settings-from-backup\">Setările importate</a>: starea lor și repornirea interfeței."),
		N_("Înainte de import, receptorul păstrează canalele și setările de acum într-o copie de siguranță, "
			"care apare apoi în lista de mai sus („Copiile de siguranță de pe receptor”; se păstrează "
			"ultimele cinci): cu ea importul se poate întoarce. Setările alese intră la următoarea pornire a "
			"interfeței. Pe televizor: Meniu, Scanare, Import canale și setări."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Arhiva e prea mare: cel mult 32 MB."),
		N_("Se trimite arhiva..."),
		N_("Instalează"),
		N_("Rețeaua se schimbă: legătura poate cădea câteva secunde."),
		N_("Modulele de acces vin din copie; fișierele lor de acum se păstrează."),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("(lipsește din copie)"),
		N_("Se caută copiile pe stick-uri, discuri și în memoria receptorului..."),
		N_("Receptorul nu răspunde."),
		N_("Receptorul nu a putut citi sursele."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Interfața repornește acum, ca să intre setările antenei."),
		N_("Interfața repornește..."),
		N_("Se caută..."),
		N_("Canalele și setările alese se înlocuiesc cu cele din:"),
		N_("Cele de acum se păstrează într-o copie de siguranță pe receptor. Continui?"),
		N_("Se pregătește copia..."),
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
