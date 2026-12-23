# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# resetare_web.py: two entries from Menu > Settings > System & Devices in the web interface (HdsWebControl):
# - /reset-factory: Return to factory settings (factory_reset; on TV the code from data/menu.xml, with the
#   question from Screens/FactoryReset.py). Here: what is lost and what remains, a mandatory checkbox (I understand that
#   all settings are lost, verified here, not just on the page), two-step confirmation, then the same steps as on the TV
#   (Components/HdsResetareFabrica.reseteaza), started after 1.5s so the response leaves before the interface exits.
# - /cleanup: Disk cleanup (hds_cleanup_wizard, Screens/CleanupWizard.py): same two categories, with folder and size,
#   emptying one with two-step confirmation and result (deleted files, freed space), from the same logic
#   (Components/HdsCuratenie.py).
# Both actions are done only from the connected browser (not with ?token=).
#
# Routes (common gateway of HdsJsonResource; anything that changes requires cookie, POST, same
#   origin and CSRF header): GET /api/reset-factory if factory values exist, ongoing recordings
#   POST /api/reset-factory-execute?understand=1&step=ask question and
#   code POST /api/reset-factory-execute?understand=1&code=<code> reset (over 1,5 s; interface exits and
#   starts again) POST /api/reset-factory-execute?step=cancel code
#   no longer good GET /api/cleanup categories with sizes (on a thread) POST
#   /api/cleanup-clear?category=tmp|opkg_cache&step=ask|cancel, or &code=<code> (emptying, on
#   a thread) GET /reset-factory, GET /cleanup pages
#
# THREAD: sizes and emptying read entire folders, so they run on a thread (meniu_comun_web.peFir), one at a time;
# the response leaves from thread enigma2. Reset runs on thread enigma2, like on the TV (it stops the interface).
# The file imports nothing from enigma2 on load: PC tests provide their modules (R, Cu, A) and folders.

CONFIRMARE_RESETARE = "resetare-fabrica"
CONFIRMARE_CURATENIE = "curatenie"
DUPA_MS = 1500
TIMP_FIR_S = 300
CHEI_RESETARE = ("inteleg", "pas", "cod", "antena")
CHEI_CURATENIE = ("categorie", "pas", "cod")

# only one disk job at a time, in the whole process (sizes or emptying)
_FIR = {"marimi": [False], "golire": [False]}


def _mc():
	from . import meniu_comun_web
	return meniu_comun_web


def _t(text):
	return _mc()._t(text)


def _r(R=None):
	if R is not None:
		return R
	from Components import HdsResetareFabrica
	return HdsResetareFabrica


def _cu(Cu=None):
	if Cu is not None:
		return Cu
	from Components import HdsCuratenie
	return HdsCuratenie


def _a(A=None):
	if A is not None:
		return A
	from Components import HdsAlimentare
	return HdsAlimentare


def _inregistrari(sesiune):
	try:
		return len(sesiune.nav.getRecordings() or [])
	except Exception:
		return 0


# ------------------------------------------------------------------ return to factory settings

def stareResetare(R=None, sesiune=None):
	"""For GET /api/reset-factory."""
	return {"result": True, "implicite": bool(_r(R).implicitele()), "inregistrari": _inregistrari(sesiune)}


def _detaliiResetare(R, sesiune):
	d = [_t("Se pierd toate setările: listele de canale și favoritele, canalele găsite la scanare, setările antenei și "
		"ale tunerelor, programările înregistrărilor, setările interfeței web și browserele conectate la ea."),
		_t("Înregistrările de pe disc sau stick rămân."),
		_t("Interfața iese și pornește din nou singură. Browserul intră apoi din nou direct (cu parola ta numai dacă ai pus-o).")]
	if _inregistrari(sesiune):
		d.append(_t("Înregistrările în curs se opresc."))
	if not R.implicitele():
		d.append(_t("Dosarul cu valorile din fabrică lipsește pe acest receptor: după revenire interfața pornește fără "
			"setări și fără liste de canale."))
	return d


def reseteaza(argumente, R=None, A=None, sesiune=None, fabrica_ceas=None, iesire=None):
	"""POST /api/reset-factory-execute, in two steps and only with the checkbox (understand=1). The refusal for ?token= is given by the resource."""
	R = _r(R)
	MC = _mc()
	pas = argumente.get("pas", "")
	if pas == "renunta":
		MC.uita(CONFIRMARE_RESETARE)
		return {"result": True, "message": _t("Nu s-a făcut nimic.")}
	if argumente.get("inteleg") != "1":
		return {"result": False, "message": _t("Bifează întâi că înțelegi că se pierd toate setările.")}
	cheie = 'antena' if argumente.get('antena') == '1' else ''
	if pas == "intreaba":
		detalii = _detaliiResetare(R, sesiune)
		if cheie:
			detalii.append(_t("Setările antenei și ale tunerelor rămân. Celelalte setări se resetează."))
		return MC.raspunsIntrebare(CONFIRMARE_RESETARE, cheie, _t("Sigur revii la setările din fabrică?"),
			_t("Da, revino la setările din fabrică"), detalii)
	if not MC.verifica(CONFIRMARE_RESETARE, cheie, argumente.get("cod", "")):
		return MC.codGresit()
	MC.jurnal("revenirea la setarile din fabrica, ceruta din web")

	def acum():
		if argumente.get('antena') == '1':
			R.reseteaza(iesire=iesire, pastreaza_antena=True)
		else:
			R.reseteaza(iesire=iesire)

	_a(A).programeaza(acum, DUPA_MS, fabrica_ceas, nume="resetare")
	return {"result": True, "reseteaza": True, "message": _t("Revenirea la setările din fabrică a început. Interfața "
		"pornește din nou; pagina se reîncarcă singură când receptorul răspunde și cere conectarea browserului.")}


# ------------------------------------------------------------------ disk cleanup

def marimi(Cu=None):
	"""For GET /api/cleanup (on a thread: reads entire folders)."""
	return {"result": True, "categorii": _cu(Cu).marimi()}


def _ocupatDisc():
	return {"result": False, "ocupat": True, "message": _t("Se lucrează deja pe disc. Încearcă din nou peste câteva "
		"secunde.")}


def golesteIntrebare(argumente, Cu=None):
	"""Non-threaded steps of POST /api/cleanup-clear: key, discard, question, code. -> (response, None) or (None,
	key) when the code is good and emptying can start."""
	Cu = _cu(Cu)
	MC = _mc()
	cheie = argumente.get("categorie", "")
	c = Cu.categorie(cheie)
	if c is None:
		return {"result": False, "message": _t("Categorie necunoscută.")}, None
	_cheie, eticheta, cale, _excluse = c
	pas = argumente.get("pas", "")
	if pas == "renunta":
		MC.uita(CONFIRMARE_CURATENIE, cheie)
		return {"result": True, "message": _t("Nu s-a făcut nimic.")}, None
	if pas == "intreaba":
		return MC.raspunsIntrebare(CONFIRMARE_CURATENIE, cheie, _t("Ștergi conținutul: %s?") % eticheta,
			_t("Da, golește"), [_t("Calea: %s") % cale, _t("Acțiunea nu poate fi anulată."),
			_t("Fișierele folosite acum de programe și steagul probei prin stick se păstrează singure.")]), None
	if _FIR["golire"][0] or _FIR["marimi"][0]:
		return _ocupatDisc(), None
	if not MC.verifica(CONFIRMARE_CURATENIE, cheie, argumente.get("cod", "")):
		return MC.codGresit(), None
	return None, cheie


def goleste(cheie, Cu=None):
	"""Actual emptying (on a thread), like Yes on screen: result and new sizes."""
	Cu = _cu(Cu)
	_cheie, eticheta, cale, _excluse = Cu.categorie(cheie)
	exista, sterse, eliberati = Cu.goleste(cheie)
	if not exista:
		rez = {"result": False, "message": _t("Dosarul %s nu există pe acest receptor.") % cale}
	else:
		rez = {"result": True, "sterse": sterse, "eliberati": eliberati,
			"message": _t("%s: %d fișiere șterse, %s eliberați.") % (eticheta, sterse, Cu.formatMB(eliberati))}
	rez["categorii"] = Cu.marimi()
	return rez


def _sigur(lucru):
	"""work() on thread; an exception becomes an error response (not the common thread text)."""
	def f():
		try:
			return lucru()
		except Exception as eroare:
			return {"result": False, "message": _t("Eroare pe receptor: %s") % eroare}, 500
	return f


# ------------------------------------------------------------------ routes

def rute(baza, resource, R=None, Cu=None, A=None, sesiune=None, fabrica_ceas=None, iesire=None):
	"""({name: resource under /api}, {name: page resource}). `baza` is HdsJsonResource from plugin.py; `sesiune` is a
	function that returns the enigma2 session (implicitly the one held by plugin.py)."""
	MC = _mc()

	def _ses():
		try:
			return sesiune() if sesiune is not None else MC.sesiune()
		except Exception:
			return None

	class StareResetareResource(baza):
		"""GET /api/reset-factory: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stareResetare(R, _ses()))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class ReseteazaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			refuz = MC.numaiBrowser(request)
			if refuz:
				return self._eroare(request, refuz, 403)
			try:
				arg = MC.argumente(request, CHEI_RESETARE, 40)
				return self._raspunde(request, reseteaza(arg, R, A, _ses(), fabrica_ceas, iesire))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # with ?token= refused; from browser port requires POST.

	class CuratenieResource(baza):
		"""GET /api/cleanup: read-only, on a thread."""

		def render_GET(self, request):
			if _FIR["marimi"][0] or _FIR["golire"][0]:
				return self._raspunde(request, _ocupatDisc())
			return MC.peFir(request, _sigur(lambda: marimi(Cu)), _FIR["marimi"], TIMP_FIR_S, fabrica_ceas)

	class GolesteResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			refuz = MC.numaiBrowser(request)
			if refuz:
				return self._eroare(request, refuz, 403)
			try:
				args = MC.argumente(request, CHEI_CURATENIE, 40)
				if args.get("categorie") == "memorie" and args.get("pas") == "curata":
					if request.method != b"POST":
						return self._eroare(request, "POST", 405)
					if _FIR["golire"][0] or _FIR["marimi"][0]:
						return self._raspunde(request, _ocupatDisc())
					from Components import HdsJurnalSistem
					return MC.peFir(request, _sigur(HdsJurnalSistem.curataMemoria), _FIR["golire"], TIMP_FIR_S, fabrica_ceas)
				raspuns, cheie = golesteIntrebare(args, Cu)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)
			if raspuns is not None:
				return self._raspunde(request, raspuns)
			MC.jurnal("curatenia discului din web: %s" % cheie)
			return MC.peFir(request, _sigur(lambda: goleste(cheie, Cu)), _FIR["golire"], TIMP_FIR_S, fabrica_ceas)

		def render_GET(self, request):
			return self.render_POST(request)   # with ?token= refused; from browser port requires POST.

	class AutomataResource(baza):
		schimbaCeva = True

		def render_GET(self, request):
			from Components import HdsCuratenieAutomata as A
			return self._raspunde(request, {"result": True, "pornit": A.stare()})

		def render_POST(self, request):
			refuz = MC.numaiBrowser(request)
			if refuz:
				return self._eroare(request, refuz, 403)
			try:
				arg = MC.argumente(request, ("pornit",), 3)
				if arg.get("pornit") not in ("da", "nu"):
					return self._eroare(request, _t("Alege Da sau Nu."), 400)
				from Components import HdsCuratenieAutomata as A
				return self._raspunde(request, A.alege(arg["pornit"] == "da"))
			except Exception:
				return self._eroare(request, _t("Setarea nu s-a putut salva."), 500)

	class PaginaResetare(resource.Resource):
		"""GET /reset-factory."""
		isLeaf = True

		def render_GET(self, request):
			return MC.pagina(request, pagina_resetare)

	class PaginaCuratenie(resource.Resource):
		"""GET /cleanup."""
		isLeaf = True

		def render_GET(self, request):
			return MC.pagina(request, pagina_curatenie)

	api = {
		b"reset-factory": StareResetareResource(),
		b"reset-factory-execute": ReseteazaResource(),
		b"cleanup": CuratenieResource(),
		b"cleanup-clear": GolesteResource(),
		b"cleanup-automatic": AutomataResource(),
	}
	return api, {b"reset-factory": PaginaResetare(), b"cleanup": PaginaCuratenie()}


def pagina_resetare(stil, config_pagina):
	MC = _mc()
	return MC.sablon(_traducePagina(PAGINA_RESETARE), stil, config_pagina,
		{"__DRUM_MENIU__": MC.drumHtml("factory_reset")})


def pagina_curatenie(stil, config_pagina):
	MC = _mc()
	return MC.sablon(_traducePagina(PAGINA_CURATENIE), stil, config_pagina,
		{"__DRUM_MENIU__": MC.drumHtml("hds_cleanup_wizard")})


PAGINA_RESETARE = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Revenire la setările din fabrică</title>
<style>__STIL_COMUN__
__STIL_PAGINI__
  .bifa{display:flex;align-items:center;gap:10px;min-height:44px;margin:12px 0 0;cursor:pointer;}
  .legatura{display:inline-flex;align-items:center;min-height:44px;}
</style>
</head>
<body>
<main>
<h1>Revenire la setările din fabrică</h1>
<section class="card">
  <h2>Ce se pierde</h2>
  <p class="intrebare">La revenirea la setările din fabrică se pierd TOATE setările receptorului.</p>
  <p class="nota">Se pierd: listele de canale și favoritele, canalele găsite la scanare, setările antenei și ale tunerelor (inclusiv datele sateliților), programările înregistrărilor, setările interfeței web și browserele conectate la ea.</p>
  <p class="nota">Rămân: înregistrările de pe disc sau stick.</p>
  <p class="nota">După revenire interfața pornește din nou singură. Browserul intră apoi din nou direct (cu parola ta numai dacă ai pus-o). Dacă ai schimbat portul interfeței web, ea răspunde din nou pe portul 80.</p>
  <p class="nota eroare ascuns" id="faraImplicite">Dosarul cu valorile din fabrică lipsește pe acest receptor: după revenire interfața pornește fără setări și fără liste de canale.</p>
  <p class="nota ascuns" id="cuInregistrari">O înregistrare e în curs: se oprește la revenire.</p>
  <label class="bifa" for="inteleg"><input type="checkbox" id="inteleg"> Înțeleg că se pierd toate setările</label>
  <label class="bifa" for="antena"><input type="checkbox" id="antena"> Păstrează setările antenei și ale tunerelor</label>
  <p class="nota">Dacă alegi păstrarea antenei, configurația tunerelor rămâne; lista de canale se caută din nou.</p>
  <p><a href="/scan/satelit/operator">Caută canale pe sateliții țării</a></p>
  <div class="butoane"><button type="button" class="rosu" id="reseteaza" disabled>Revenire la setările din fabrică</button></div>
</section>
<p class="mesaj" id="mesaj"></p>
<div id="confirmare" class="card ascuns"></div>
<p class="nota">Pentru a face loc pe disc fără să pierzi setările, folosește curățenia discului. Același ecran e pe televizor, în __DRUM_MENIU__.</p>
<div class="butoane"><a class="legatura" href="/cleanup">Curățenia discului</a></div>
</main>
<script>__SCRIPT_COMUN__
var asteapta = false;
function citeste(){
  cerere("/api/reset-factory").then(function(d){
    if(!d.result){ mesaj(d.message, true); return; }
    $("faraImplicite").classList.toggle("ascuns", !!d.implicite);
    $("cuInregistrari").classList.toggle("ascuns", !d.inregistrari);
  }).catch(function(){ if(!asteapta){ nimicNuRaspunde(); } });
}
function asteaptaRevenirea(){
  // interfata iese la 1,5 s dupa raspuns; dupa ce nu mai raspunde si raspunde iar, se deschide pagina de conectare
  asteapta = true;
  var cazut = false, pornit = Date.now();
  function incearca(){
    fetch("/", {cache: "no-store", credentials: "same-origin"}).then(function(){
      if(cazut || Date.now() - pornit > 180000){ location.replace("/"); return; }
      setTimeout(incearca, 3000);
    }).catch(function(){ cazut = true; setTimeout(incearca, 3000); });
  }
  setTimeout(incearca, 4000);
}
$("inteleg").addEventListener("change", function(){ $("reseteaza").disabled = !$("inteleg").checked; });
$("reseteaza").addEventListener("click", function(){
  if(!$("inteleg").checked){ return; }
  var q = new URLSearchParams(); q.set("inteleg", "1");
  q.set("antena", $("antena").checked ? "1" : "0");
  cuConfirmare("/api/reset-factory-execute", q, function(d){
    if(d.result && d.reseteaza){ $("reseteaza").disabled = true; $("inteleg").disabled = true; asteaptaRevenirea(); }
  });
});
citeste();
</script>
</body>
</html>
"""


PAGINA_CURATENIE = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Curățenia discului</title>
<style>__STIL_COMUN__
__STIL_PAGINI__
  .rand .dreapta{display:flex;align-items:center;justify-content:flex-end;gap:10px;flex-wrap:wrap;}
  .rand .marime{font-variant-numeric:tabular-nums;}
  .legatura{display:inline-flex;align-items:center;min-height:44px;}
</style>
</head>
<body>
<main>
<h1>Curățenia discului</h1>
<section class="card">
  <h2>Curățare automată</h2>
  <p>Programările încheiate și jurnalele de cădere se păstrează 14 zile. Copiile automate păstrează numărul ales la Copia setărilor. Copiile făcute de mână rămân.</p>
  <label for="automat">Curățare automată</label>
  <select id="automat"><option value="nu">Nu</option><option value="da">Da</option></select>
  <button type="button" id="salveaza_automat">Salvează</button>
</section>
<section class="card">
  <h2>Ce se poate goli</h2>
  <p class="mesaj" id="incarcare">Se calculează mărimile...</p>
  <div id="randuri"></div>
  <div class="butoane"><button type="button" id="din_nou">Calculează din nou</button></div>
  <p class="nota">Șterge doar fișiere temporare și pachete descărcate; nu atinge niciodată canale, înregistrări, programări sau setări. Fișierele folosite acum de programe și steagul probei prin stick rămân.</p>
  <div class="butoane"><a class="legatura" href="/reset-factory">Resetarea completă: Revenire la setările din fabrică</a></div>
</section>
<p class="mesaj" id="mesaj"></p>
<div id="confirmare" class="card ascuns"></div>
<p class="nota">Același ecran e pe televizor, în __DRUM_MENIU__.</p>
</main>
<script>__SCRIPT_COMUN__
var lucreaza = false;
cerere("/api/cleanup-automatic").then(function(d){
  if(d.result){ $("automat").value = d.pornit ? "da" : "nu"; }
});
$("salveaza_automat").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("pornit", $("automat").value);
  cerere("/api/cleanup-automatic", "POST", q).then(function(d){
    mesaj(d.result ? "Setarea a fost salvată." : d.message || "Setarea nu s-a putut salva.");
  }).catch(function(){ mesaj("Setarea nu s-a putut salva."); });
});
function arata(categorii){
  var r = $("randuri"); r.textContent = "";
  categorii.forEach(function(c){
    var rand = document.createElement("div"); rand.className = "rand";
    var st = document.createElement("div");
    var l = document.createElement("label"); l.textContent = c.eticheta; st.appendChild(l);
    var p = document.createElement("p"); p.className = "nota"; p.textContent = c.exista ? c.cale : c.cale + " (nu există pe acest receptor)"; st.appendChild(p);
    var dr = document.createElement("div"); dr.className = "dreapta";
    var m = document.createElement("span"); m.className = "marime"; m.textContent = c.marime; dr.appendChild(m);
    var b = document.createElement("button"); b.type = "button"; b.className = "rosu"; b.textContent = "Golește";
    b.disabled = !c.exista || lucreaza;
    b.addEventListener("click", function(){ goleste(c.cheie); });
    dr.appendChild(b);
    rand.appendChild(st); rand.appendChild(dr); r.appendChild(rand);
  });
}
function citeste(){
  $("incarcare").classList.remove("ascuns"); $("incarcare").textContent = "Se calculează mărimile...";
  return cerere("/api/cleanup").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi mărimile."; return; }
    $("incarcare").classList.add("ascuns");
    arata(d.categorii || []);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
function goleste(cheie){
  var q = new URLSearchParams(); q.set("categorie", cheie);
  cuConfirmare("/api/cleanup-clear", q, function(d){
    if(d.categorii){ arata(d.categorii); }
  });
}
$("din_nou").addEventListener("click", function(){ mesaj(""); citeste(); });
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
		N_("Păstrează setările antenei și ale tunerelor"),
		N_("Caută canale pe sateliții țării"),
		N_("Dacă alegi păstrarea antenei, configurația tunerelor rămâne; lista de canale se caută din nou."),
		N_("Curățare automată"),
		N_("Programările încheiate și jurnalele de cădere se păstrează 14 zile. Copiile automate păstrează "
			"numărul ales la Copia setărilor. Copiile făcute de mână rămân."),
		N_("Nu"), N_("Da"), N_("Salvează"),
		N_("Revenire la setările din fabrică"),
		N_("Ce se pierde"),
		N_("La revenirea la setările din fabrică se pierd TOATE setările receptorului."),
		N_("Se pierd: listele de canale și favoritele, canalele găsite la scanare, setările antenei și ale "
			"tunerelor (inclusiv datele sateliților), programările înregistrărilor, setările interfeței web "
			"și browserele conectate la ea."),
		N_("Rămân: înregistrările de pe disc sau stick."),
		N_("După revenire interfața pornește din nou singură. Browserul intră apoi din nou direct (cu parola ta "
			"numai dacă ai pus-o). Dacă ai schimbat portul interfeței web, ea răspunde din nou pe portul 80."),
		N_("Dosarul cu valorile din fabrică lipsește pe acest receptor: după revenire interfața pornește "
			"fără setări și fără liste de canale."),
		N_("O înregistrare e în curs: se oprește la revenire."),
		N_("Înțeleg că se pierd toate setările"),
		N_("Pentru a face loc pe disc fără să pierzi setările, folosește curățenia discului. Același ecran "
			"e pe televizor, în __DRUM_MENIU__."),
		N_("Curățenia discului"),
		N_("Ce se poate goli"),
		N_("Se calculează mărimile..."),
		N_("Calculează din nou"),
		N_("Șterge doar fișiere temporare și pachete descărcate; nu atinge niciodată canale, înregistrări, "
			"programări sau setări. Fișierele folosite acum de programe și steagul probei prin stick rămân."),
		N_("Resetarea completă: Revenire la setările din fabrică"),
		N_("Același ecran e pe televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("Setarea a fost salvată."),
		N_("Setarea nu s-a putut salva."),
		N_("(nu există pe acest receptor)"),
		N_("Golește"),
		N_("Se calculează mărimile..."),
		N_("Receptorul nu a putut citi mărimile."),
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
