# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# margini_web.py: "Screen margins" (overscan) in the web interface (HdsWebControl).
#
# On the receiver: Menu > Interface and appearance > Screen margins (Screens/OSDCalibration.py). Here: the same four
# margins, same limits (0 - 5% of the side), same writing to driver, from the same logic (Components/HdsMargini.py); a drawing
# of the screen with chosen margins and the button that opens the test frame on the receiver (/api/menu-tv,
# meniu_web.py).
#
# Routes (common gateway of HdsJsonResource; anything that changes something requires, with
#   cookie, POST, same origin and CSRF header): GET /api/screen-margins margins, limits, if
#   receiver has the driver POST /api/screen-margins-set?sus=&dreapta=&jos=&stanga= save and
#   apply (missing side remains as is) GET /screen-margins page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread (settings and five small files from /proc). The module imports
# nothing from enigma2 upon loading: PC tests provide their module (M) and settings (config).


def _m(M=None):
	if M is not None:
		return M
	from Components import HdsMargini
	return HdsMargini


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _sesiune():
	try:
		from .meniu_comun_web import sesiune
	except ImportError:
		return None
	return sesiune()


def _ecran():
	dlg = getattr(_sesiune(), "current_dialog", None)
	if dlg is not None:
		from Screens.OSDCalibration import OSDCalibration
		if isinstance(dlg, OSDCalibration):
			return dlg
	return None


def stare(M=None, config=None, latime=None, inaltime=None, cale=None):
	"""GET /api/screen-margins."""
	M = _m(M)
	rez = M.stare(config, latime, inaltime, cale or M.CALE_FB, traducere=_t)
	rez["result"] = True
	dlg = _ecran()
	if dlg is not None and dlg.proba:
		rez.update(proba=dlg.proba.id, faza=dlg.proba.faza, preview=dlg.margini,
			ajutor=M.ajutorPotrivire(dlg.proba.faza, _t))
	return rez


def _ocupat(session):
	from .meniu_comun_web import ocupat
	return ocupat(session)


def _comanda(args, rez):
	# The receiver owns the timer even when the browser goes away.
	op = args.get("operatie")
	dlg = _ecran()
	if op == "start" and rez["driver"] and not rez.get("proba"):
		if dlg is None:
			from Screens.OSDCalibration import OSDCalibration
			session = _sesiune()
			if session is None:
				return False
			refuz = _ocupat(session)
			if refuz:
				rez["message"] = refuz
				return False
			dlg = session.open(OSDCalibration)
			if not isinstance(dlg, OSDCalibration):
				return False
			dlg.dinWeb = True
		dlg.potriveste()
		if not dlg.proba:
			rez["message"] = _m().ajutorPotrivire("error", _t)
			return False
		return True
	if dlg is None or not dlg.proba or args.get("proba") != dlg.proba.id:
		return False
	if op == "stop" and dlg.proba.faza != "confirm":
		dlg.alegeLatura()
	elif op == "save" and dlg.proba.faza == "confirm":
		dlg.salveaza()
	elif op == "cancel":
		dlg.renunta()
	else:
		return False
	return True


def seteaza(argumente, M=None, config=None, latime=None, inaltime=None, cale=None, configfile=None):
	"""POST /api/screen-margins-set."""
	M = _m(M)
	rez = stare(M, config, latime, inaltime, cale)
	if "operatie" in argumente or rez.get("proba"):
		if not _comanda(argumente, rez):
			rez["result"] = False
			rez.setdefault("message", _t("Verifică pe receptor dacă potrivirea este activă."))
			return rez
		rez = stare(M, config, latime, inaltime, cale)
		if argumente["operatie"] == "save":
			rez["message"] = "Salvat: %s." % rez["text"]
		return rez
	if not any(argumente.get(l) not in (None, "") for l in M.LATURI):
		rez.update({"result": False,
			"message": _t("Se dă cel puțin una dintre sus, dreapta, jos, stanga (în pixeli).")})
		return rez
	bun, rezultat = M.seteaza(argumente, config, latime, inaltime, cale or M.CALE_FB, configfile)
	rez = stare(M, config, latime, inaltime, cale)
	if bun:
		dlg = _ecran()
		if dlg is not None:
			dlg.inainte = dict(rez["margini"])
			dlg.margini = dict(dlg.inainte)
			dlg.arata()
		rez.update({"result": True, "message": "Salvat: %s." % rez["text"]})
	else:
		rez.update({"result": False, "message": _t(rezultat)})
	return rez


def argumente(request):
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in ("sus", "dreapta", "jos", "stanga", "operatie", "proba"):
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

	return ({b"screen-margins": StareResource(), b"screen-margins-set": SeteazaResource()},
		{b"screen-margins": PaginaResource()})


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
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("hds_osd_calibration"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Marginile ecranului</title>
<style>__STIL_COMUN__
  main{max-width:860px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .desen{position:relative;width:100%;aspect-ratio:16/9;background:#0b0f1d;border-radius:6px;overflow:hidden;}
  .desen .cadru{position:absolute;border:3px solid #f5b83d;box-sizing:border-box;}
  .desen .zona{position:absolute;left:3.75%;top:3.7%;width:92.5%;height:92.6%;border:1px solid #9fb4ff;box-sizing:border-box;}
  .desen .eticheta{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);color:#c9d2e3;font-size:.85rem;text-align:center;}
  .laturi{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 18px;margin-top:14px;}
  .latura{display:grid;grid-template-columns:5.5em 44px minmax(3.5em,1fr) 44px;gap:6px;align-items:center;}
  .latura label{font-size:.98rem;}
  .latura input{min-height:44px;width:100%;box-sizing:border-box;padding:6px 8px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;text-align:center;}
  .latura button,.butoane button{min-height:44px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  .butoane{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px;}
  .butoane button{padding:8px 16px;}
  .butoane button.principal{background:var(--albastru);border-color:var(--albastru);color:#fff;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:8px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  @media (max-width:560px){ .laturi{grid-template-columns:1fr;} }
</style>
</head>
<body>
<main>
<h1>Marginile ecranului</h1>
<p class="mesaj" id="incarcare">Se citesc marginile...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <div class="desen" aria-hidden="true"><div class="zona"></div><div class="cadru" id="cadru"></div><div class="eticheta" id="eticheta"></div></div>
    <div id="manual">
    <div class="laturi" id="laturi"></div>
    <div class="butoane">
      <button type="button" class="principal" id="salveaza">Salvează</button>
      <button type="button" id="implicite">Înapoi la implicite</button>
      <button type="button" id="televizor">Arată cadrul pe televizor</button>
    </div>
    </div>
    <div class="butoane">
      <button type="button" id="potrivire">Potrivire asistată</button>
      <button type="button" class="ascuns" id="opreste">OK</button>
      <button type="button" class="ascuns principal" id="confirma">Salvează</button>
      <button type="button" class="ascuns" id="renunta">Renunță</button>
    </div>
    <p class="nota" id="ajutor" role="status"></p>
    <p class="mesaj" id="mesaj"></p>
  </section>
  <p class="nota" id="nota"></p>
  <p class="nota">Cadrul galben e marginea imaginii, linia albastră e zona în care stau ferestrele meniului. Mărește o margine până când, pe televizor, cadrul se vede întreg. Același reglaj e pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var STARE = null;
var LATURI = [["sus", "Sus"], ["dreapta", "Dreapta"], ["jos", "Jos"], ["stanga", "Stânga"]];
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
function valori(){ var v = {}; LATURI.forEach(function(l){ v[l[0]] = parseInt($("m_" + l[0]).value, 10) || 0; }); return v; }
function desen(){
  if(!STARE){ return; }
  var v = STARE.preview || valori(), W = STARE.latime, H = STARE.inaltime, c = $("cadru");
  c.style.left = (v.stanga * 100 / W) + "%"; c.style.top = (v.sus * 100 / H) + "%";
  c.style.width = ((W - v.stanga - v.dreapta) * 100 / W) + "%"; c.style.height = ((H - v.sus - v.jos) * 100 / H) + "%";
  // numele laturilor din LATURI (traduse), in aceeasi ordine: sus, dreapta, jos, stanga
  $("eticheta").textContent = LATURI.map(function(l){ return l[1] + " " + v[l[0]] + " px"; }).join(" · ");
}
function pune(nume, v){
  var i = $("m_" + nume), max = STARE.maxim[nume];
  i.value = Math.max(0, Math.min(max, v)); desen();
}
function construieste(){
  var c = $("laturi"); c.textContent = "";
  LATURI.forEach(function(l){
    var d = document.createElement("div"); d.className = "latura";
    var e = document.createElement("label"); e.htmlFor = "m_" + l[0]; e.textContent = l[1];
    var minus = document.createElement("button"); minus.type = "button"; minus.textContent = "−"; minus.setAttribute("aria-label", l[1] + ": mai mică");
    var i = document.createElement("input"); i.type = "number"; i.id = "m_" + l[0]; i.min = 0; i.step = STARE.pas; i.max = STARE.maxim[l[0]]; i.inputMode = "numeric";
    var plus = document.createElement("button"); plus.type = "button"; plus.textContent = "+"; plus.setAttribute("aria-label", l[1] + ": mai mare");
    minus.addEventListener("click", function(){ pune(l[0], (parseInt(i.value, 10) || 0) - STARE.pas); });
    plus.addEventListener("click", function(){ pune(l[0], (parseInt(i.value, 10) || 0) + STARE.pas); });
    i.addEventListener("input", desen);
    d.appendChild(e); d.appendChild(minus); d.appendChild(i); d.appendChild(plus); c.appendChild(d);
  });
}
var control = 0, verificare;
function arata(d){
  clearTimeout(verificare);
  var activ = !!d.proba, oprit = d.faza === "confirm";
  $("manual").classList.toggle("ascuns", activ);
  $("potrivire").classList.toggle("ascuns", activ || !d.driver);
  $("opreste").classList.toggle("ascuns", !activ || oprit);
  $("confirma").classList.toggle("ascuns", !activ || !oprit);
  $("renunta").classList.toggle("ascuns", !activ);
  if($("ajutor").textContent !== (d.ajutor || "")){ $("ajutor").textContent = d.ajutor || ""; }
  if(activ){ verificare = setTimeout(citeste, 1000); }
  var prima = !STARE; STARE = d;
  if(prima){ construieste(); }
  LATURI.forEach(function(l){ var i = $("m_" + l[0]); i.max = d.maxim[l[0]]; i.value = d.margini[l[0]]; });
  $("nota").textContent = d.nota + " " + "Cel mult 5 la sută din latură: %s stânga și dreapta, %s sus și jos."
    .replace("%s", d.maxim.stanga + " px").replace("%s", d.maxim.sus + " px");
  desen();
}
function citeste(){
  var id = ++control;
  return cerere("/api/screen-margins").then(function(d){
    if(id !== control){ return; }
    if(!d.result && STARE){ throw new Error(d.message); }
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi marginile."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    if(STARE && STARE.proba){ mesaj(""); }
    arata(d);
  }).catch(function(){
    if(id !== control){ return; }
    if(STARE){
      mesaj("Receptorul nu răspunde.", true);
      if(STARE.proba){ verificare = setTimeout(citeste, 3000); }
      return;
    }
    $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
function trimite(v){
  var q = new URLSearchParams(); Object.keys(v).forEach(function(k){ q.set(k, v[k]); });
  mesaj("Se salvează...");
  cerere("/api/screen-margins-set", "POST", q).then(function(d){ if(d.margini){ arata(d); } mesaj(d.message, !d.result); })
    .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
function potriveste(op){
  var q = new URLSearchParams(), id = ++control;
  clearTimeout(verificare);
  q.set("operatie", op);
  if(STARE.proba){ q.set("proba", STARE.proba); }
  cerere("/api/screen-margins-set", "POST", q).then(function(d){
    if(id !== control){ return; }
    if(d.margini){ arata(d); } else if(STARE.proba){ verificare = setTimeout(citeste, 1000); }
    mesaj(d.message, !d.result);
  }).catch(function(){
    if(id === control){ mesaj("Receptorul nu răspunde.", true); citeste(); }
  });
}
$("potrivire").addEventListener("click", function(){ potriveste("start"); });
$("opreste").addEventListener("click", function(){ potriveste("stop"); });
$("confirma").addEventListener("click", function(){ potriveste("save"); });
$("renunta").addEventListener("click", function(){ potriveste("cancel"); });
$("salveaza").addEventListener("click", function(){ trimite(valori()); });
$("implicite").addEventListener("click", function(){ trimite({sus: 0, dreapta: 0, jos: 0, stanga: 0}); });
$("televizor").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("id", "hds_osd_calibration");
  cerere("/api/menu-tv", "POST", q).then(function(d){ mesaj(d.message, !d.result); }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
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
		N_("Marginile ecranului"),
		N_("Se citesc marginile..."),
		N_("Salvează"),
		N_("Înapoi la implicite"),
		N_("Arată cadrul pe televizor"),
		N_("Potrivire asistată"),
		N_("Renunță"),
		N_("Cadrul galben e marginea imaginii, linia albastră e zona în care stau ferestrele meniului. "
			"Mărește o margine până când, pe televizor, cadrul se vede întreg. Același reglaj e pe "
			"televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("Sus"),
		N_("Dreapta"),
		N_("Jos"),
		N_("Stânga"),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_(": mai mică"),
		N_("Cel mult 5 la sută din latură: %s stânga și dreapta, %s sus și jos."),
		N_("Receptorul nu a putut citi marginile."),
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
