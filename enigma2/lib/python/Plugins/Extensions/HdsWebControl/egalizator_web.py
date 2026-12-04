# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# egalizator_web.py: „Egalizator” in interfata web (HdsWebControl), perechea ecranului de pe televizor
# (Meniu > Audio & Sound Tracks > Egalizator, Screens/HdsEgalizator.py).
#
# O SINGURA LOGICA: setarile, presetarile, memoria pe post, textele starii si motorul sunt in
# Components/HdsEgalizator.py; aici numai citirea argumentelor, verificarea lor si pagina.
#
# Rute (poarta comuna a HdsJsonResource: reteaua locala, apoi ?token= sau cookie-ul browserului asociat; ce schimba
# ceva cere, cu cookie, POST, aceeasi origine si antetul CSRF al panoului):
#   GET  /api/equalizer             setarile (si cele obisnuite, „globale”), presetarile, postul de acum, starea in
#                                    cuvinte, datele tehnice pe randuri („tehnic”), starea motorului (bruta, pentru
#                                    „Text brut”)
#   POST /api/equalizer-set     pornit=0|1, presetare=<cheie>, benzi=b0,...,b9 (-24..18), noapte=0|1, nivel=-12..12,
#                                    pe_post=0|1, volum=auto|aici|placa, placa=<nume ALSA>, tv=0|1|placa (si la canalele
#                                    TV; "placa" numai pe HiSilicon: egalizatorul placii, 5 benzi, fara intarziere),
#                                    potrivire_tv=-300..300 (ms, din 10 in 10: sunetul fata de imagine la TV); cu
#                                    incearca=1 valorile
#                                    se aud pe loc fara sa se salveze (glisoarele, cat le misti); renunta=1 pune inapoi
#                                    ce e salvat. O singura valoare gresita nu schimba nimic. pe_post=0 fara alte
#                                    valori: postul uita reglajele lui, cele obisnuite raman cum erau.
#                                    salveaza_manual=1 memoreaza benzile, nivelul si comprimarea in Manual.
#                                    noapte ramane citibil pentru compatibilitate; pagina il alege prin presetare.
#                                    efect=<identificator din efecte> alege efectul si pastreaza restul in Manual.
#   GET  /equalizer                 pagina
#
# FIRUL: render_GET / render_POST ruleaza pe firul enigma2; apelurile sunt scurte (motorul noteaza setarile si raspunde
# din memorie). Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC dau modulul lor (E).

MAX_TEXT = 80
CHEI = ("pornit", "presetare", "benzi", "noapte", "nivel", "pe_post", "volum", "placa", "incearca", "renunta", "tv",
	"potrivire_tv", "salveaza_manual", "efect")


def _t(text):
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi daca nu exista (pe PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _e(E=None):
	if E is not None:
		return E
	from Components import HdsEgalizator
	return HdsEgalizator


def stare(E=None):
	"""Pentru GET /api/equalizer."""
	E = _e(E)
	s = E.stareCompleta()
	s["result"] = True
	s["avertizare_tv"] = E.avertizareTv() if hasattr(E, "avertizareTv") else ""
	s["presetari"] = [{"cheie": p[0], "nume": _t(p[1]), "benzi": list(p[2]), "noapte": bool(p[3])} for p in E.PRESETARI]
	m = s["manual"]
	s["presetari"].append({"cheie": E.MANUAL, "nume": _t(E.NUME_MANUAL), "benzi": list(m["benzi"]),
		"noapte": m["noapte"], "nivel": m["nivel"], "efect": m["efect"]})
	s["nume_manual"] = _t(E.NUME_MANUAL)
	s["efecte"] = [[cheie, nume] for cheie, nume in E.numeEfecte()]
	s["etichete"] = list(E.ETICHETE)
	s["limite"] = {"db_min": E.DB_MIN, "db_max": E.DB_MAX, "nivel_min": E.NIVEL_MIN, "nivel_max": E.NIVEL_MAX}
	s["volum_alegeri"] = [["auto", _t("Automat")], ["aici", _t("În egalizator")], ["placa", _t("Pe placa de sunet")]]
	s["potrivire_tv_alegeri"] = [[v, t] for v, t in E.alegeriPotrivireTv()]
	return s


def _intreg(text, jos, sus):
	try:
		v = int(text)
	except (TypeError, ValueError):
		return None
	return v if jos <= v <= sus else None


def _citeste(argumente, E):
	"""Argumentele -> (valorile bune, None) sau (None, mesajul de eroare)."""
	v = {}
	if argumente.get("tv") == "placa":
		if not getattr(E, "placaExista", lambda: False)():
			return None, _t("Egalizatorul plăcii de sunet există numai pe receptoarele HiSilicon.")
		v["tv_placa"] = True
		argumente = dict(argumente, tv="1")
	elif "tv" in argumente:
		v["tv_placa"] = False
	for cheie in ("pornit", "noapte", "pe_post", "incearca", "renunta", "tv", "salveaza_manual"):
		if cheie in argumente:
			if argumente[cheie] not in ("0", "1"):
				return None, _t("„%s” se alege cu 1 (da) sau 0 (nu).") % cheie
			v[cheie] = argumente[cheie] == "1"
	if "presetare" in argumente:
		if argumente["presetare"] not in E.CHEI_PRESETARI + (E.MANUAL,):
			return None, _t("Presetarea „%s” nu există.") % argumente["presetare"][:40]
		v["presetare"] = argumente["presetare"]
	if "efect" in argumente:
		efect = argumente["efect"]
		if not isinstance(efect, str) or efect not in tuple(e[0] for e in E.EFECTE):
			return None, _t("Alege un efect din listă.")
		v["efect"] = efect
	if "benzi" in argumente:
		parti = argumente["benzi"].split(",")
		benzi = [_intreg(x.strip(), E.DB_MIN, E.DB_MAX) for x in parti]
		if len(benzi) != E.BENZI or None in benzi:
			return None, _t("Benzile se dau ca %d numere între %d și %d, cu virgulă între ele.") % (E.BENZI, E.DB_MIN, E.DB_MAX)
		v["benzi"] = benzi
	if "nivel" in argumente:
		n = _intreg(argumente["nivel"], E.NIVEL_MIN, E.NIVEL_MAX)
		if n is None:
			return None, _t("Nivelul se dă ca număr între %d și %d.") % (E.NIVEL_MIN, E.NIVEL_MAX)
		v["nivel"] = n
	if "volum" in argumente:
		if argumente["volum"] not in E.VOLUM_ALEGERI:
			return None, _t("Volumul se alege cu auto, aici sau placa.")
		v["volum"] = argumente["volum"]
	if "placa" in argumente:
		p = argumente["placa"]
		if not p or not all(ch.isalnum() or ch in ":,_-." for ch in p):
			return None, _t("Numele plăcii de sunet are numai litere, cifre și : , _ - .")
		v["placa"] = p
	if "potrivire_tv" in argumente:
		n = _intreg(argumente["potrivire_tv"], E.POTRIVIRE_TV_MIN, E.POTRIVIRE_TV_MAX)
		if n is None or n % E.POTRIVIRE_TV_PAS:
			return None, _t("Potrivirea cu imaginea se dă în milisecunde, din 10 în 10, între %d și %d.") % (
				E.POTRIVIRE_TV_MIN, E.POTRIVIRE_TV_MAX)
		v["potrivire_tv"] = n
	return v, None


def seteaza(argumente, E=None):
	"""POST /api/equalizer-set."""
	E = _e(E)
	v, eroare = _citeste(argumente, E)
	if eroare:
		rez = stare(E)
		rez.update({"result": False, "message": eroare})
		return rez
	if v.get("renunta"):
		E.aplica()
		rez = stare(E)
		rez.update({"result": True, "message": _t("Am pus înapoi reglajele păstrate.")})
		return rez
	if v.get("incearca"):
		E.incearca(benzi=v.get("benzi"), noapte=v.get("noapte"), nivel=v.get("nivel"), presetare_=v.get("presetare"),
			pornit=v.get("pornit"), pePost=v.get("pe_post"), efect=v.get("efect"), tv=v.get("tv"), tvPlaca=v.get("tv_placa"))
		rez = stare(E)
		rez.update({"result": True, "message": _t("Se aude acum. Apasă „Păstrează” ca să rămână.")})
		return rez
	valori = dict((k, v[k]) for k in ("pornit", "benzi", "noapte", "nivel", "volum", "placa", "tv", "efect") if k in v)
	if "potrivire_tv" in v:
		valori["potrivireTv"] = v["potrivire_tv"]
	if "tv_placa" in v:
		valori["tvPlaca"] = v["tv_placa"]
	if "presetare" in v:
		valori["presetare_"] = v["presetare"]
	if "pe_post" in v:
		valori["pePost"] = v["pe_post"]
	if "salveaza_manual" in v:
		valori["salveazaManual"] = v["salveaza_manual"]
	if not valori:
		rez = stare(E)
		rez.update({"result": False, "message": _t("Nu s-a trimis nicio setare.")})
		return rez
	E.seteaza(**valori)
	rez = stare(E)
	rez.update({"result": True, "message": _t("Reglaj salvat în presetarea „Manual”.") if v.get("salveaza_manual")
		else _t("Păstrat. Se aude și pe televizor.")})
	return rez


def argumente(request):
	"""Argumentele cererii ca text: {cheie: text}, fara token; numai cheile cunoscute."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in CHEI:
			continue
		if cheie == "efect":
			# Identificator exact: nu transformam liste/numere in text si nu reparam date gresite.
			# Repetarea campului, octetii invalizi si spatiile sunt refuzate inaintea oricarei scrieri.
			if cheie in rez or not isinstance(valori, (list, tuple)) or len(valori) != 1:
				rez[cheie] = None
				continue
			v = valori[0]
			if isinstance(v, bytes):
				try:
					v = v.decode("utf-8")
				except UnicodeDecodeError:
					v = None
			rez[cheie] = v if isinstance(v, str) else None
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def rute(baza, resource, E=None):
	"""Resursele: ({nume: resursa de sub /api}, resursa paginii). `baza` e HdsJsonResource din plugin.py."""

	class StareResource(baza):
		"""GET /api/equalizer: numai citire."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(E))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class SeteazaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, seteaza(argumente(request), E=E))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # numai cu ?token= (scripturi); din browser poarta cere POST

	class PaginaResource(resource.Resource):
		"""GET /equalizer: pagina „Egalizator”."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"equalizer": StareResource(),
		b"equalizer-set": SeteazaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Aceeasi poarta ca /languages si /watchdog."""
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
	"""Drumul de pe televizor spre ecran (meniu_web.drumHtml); modulul incarcat singur (probele de pe PC) da „Meniu”."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("hds_egalizator"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Egalizator</title>
<style>__STIL_COMUN__
  main{max-width:980px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:.95rem;margin:0 0 10px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .acum{font-size:1.02rem;line-height:1.45;margin:0 0 6px;}
  .acum.bine{color:#7ee0a8;} .acum.rau{color:#ffd24d;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .rand{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 0 12px;}
  button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  button.ales{background:var(--albastru);border-color:var(--albastru);color:#fff;}
  button.verde{background:var(--verde);border-color:var(--verde);color:#fff;}
  button:disabled{opacity:.5;cursor:default;}
  select,input[type=text]{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;}
  .comutator{display:flex;align-items:center;gap:10px;min-height:44px;font-size:1rem;}
  .comutator input{width:22px;height:22px;}
  .zona-benzi{overflow-x:auto;padding:5px;margin:-5px;}
  .benzi{box-sizing:border-box;position:relative;display:grid;grid-template-columns:repeat(11,minmax(26px,1fr));gap:4px;align-items:end;margin-top:12px;padding:6px 30px;min-width:398px;}
  .benzi:focus-within{outline:3px solid var(--albastru);outline-offset:2px;}
  .banda:focus-within{background:var(--albastru);border-radius:6px;}
  .banda{display:flex;flex-direction:column;align-items:center;gap:6px;position:relative;z-index:1;}
  .banda .val{font-weight:bold;font-size:.9rem;min-height:1.2em;white-space:nowrap;}
  .banda .et{color:var(--text-slab);font-size:.8rem;white-space:nowrap;}
  .scurt{display:none;}
  .sina{position:relative;height:220px;width:36px;}
  .urma,.umplere,.zero{position:absolute;pointer-events:none;}
  .urma{left:calc(50% - 2px);width:4px;top:8px;bottom:8px;background:#485465;border-radius:3px;}
  .umplere{left:calc(50% - 3px);width:6px;background:#9fb4ff;border-radius:3px;}
  .zero{left:calc(50% - 8px);width:16px;height:1px;background:#a6afbf;}
  .banda input[type=range]{position:relative;writing-mode:vertical-lr;direction:rtl;height:100%;width:100%;margin:0;appearance:none;-webkit-appearance:none;background:transparent;cursor:pointer;}
  .banda input[type=range]::-webkit-slider-runnable-track{width:16px;height:100%;background:transparent;border:0;}
  .banda input[type=range]::-webkit-slider-thumb{appearance:none;-webkit-appearance:none;width:16px;height:16px;margin:0;border:1px solid #ccd6ff;border-radius:50%;background:#9fb4ff;}
  .banda input[type=range]::-moz-range-track{width:16px;height:100%;background:transparent;border:0;}
  .banda input[type=range]::-moz-range-progress{background:transparent;}
  .banda input[type=range]::-moz-range-thumb{box-sizing:border-box;width:16px;height:16px;border:1px solid #ccd6ff;border-radius:50%;background:#9fb4ff;}
  .banda.nivel{border-left:1px solid var(--bordura);}
  #spectru{position:absolute;left:0;top:0;width:100%;height:100%;z-index:0;pointer-events:none;}
  .stins .banda input[type=range]{filter:grayscale(1);opacity:.45;}
  .stins .umplere{background:#667085;}
  table{width:100%;border-collapse:collapse;font-size:.9rem;}
  td{padding:6px 4px;border-bottom:1px solid var(--bordura);vertical-align:top;}
  td.e{color:var(--text-slab);width:45%;}
  pre{white-space:pre-wrap;word-break:break-word;font-size:.8rem;background:#0f1216;padding:10px;border-radius:8px;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  details summary{cursor:pointer;min-height:32px;}
  @media (max-width:800px){ .benzi{gap:2px;min-width:378px;} .sina{height:170px;width:26px;} .banda .et{font-size:.75rem;min-height:1.3em;} .banda .val{font-size:.75rem;} .lung{display:none;} .scurt{display:inline;} }
</style>
</head>
<body>
<main>
<h1>Egalizator</h1>
<p class="mesaj" id="incarcare">Se citesc reglajele...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <h2>Acum</h2>
    <p class="acum" id="acum"></p>
    <p class="nota" id="detaliu"></p>
  </section>
  <section class="card" id="reglaje">
    <h2>Reglaje</h2>
    <div class="rand">
      <label class="comutator"><input type="checkbox" id="pornit"> Egalizator</label>
      <label class="comutator">Presetare <select id="presetari"></select></label>
      <button type="button" id="manual">Reglaj manual</button>
      <label class="comutator" id="rand_post"><input type="checkbox" id="pe_post"> <span id="text_post">Pentru acest post</span></label>
      <label class="comutator">Efecte speciale <select id="efecte"></select></label>
      <label class="comutator">La canalele TV <select id="tv"><option value="1">Da</option><option value="placa" id="tv_placa" hidden>Prin placă</option><option value="0">Nu</option></select></label>
      <p class="nota ascuns" id="nota_placa">Prin placă: la canalele TV benzile le aplică placa de sunet, la fiecare canal și fără nicio întârziere, adunate în 5 benzi. Efectele speciale și comprimarea se aud numai la radio.</p>
      <p class="nota" id="avertizare_tv"></p>
    </div>
    <p class="nota">Oprit din fabrică. Lucrează la posturile de radio și la canalele TV cu sunet MPEG, AAC sau Dolby (AC-3, E-AC-3). Pe unele receptoare poate produce distorsiuni sau întreruperi; atunci oprește-l.</p>
    <p class="nota ascuns" id="comprimare">Comprimare activă. Alegi altă presetare sau modifici o coloană pentru a o opri.</p>
    <div class="zona-benzi"><div class="benzi" id="benzi"><canvas id="spectru" aria-hidden="true"></canvas></div></div>
    <p class="nota">Barele din spate arată cât de tare se aude fiecare bandă acum. Sus: mai mult, jos: mai puțin, câte 1 dB (valorile sunt în dB, frecvențele în Hz).</p>
    <p class="nota">Stânga/dreapta: coloana. Sus/jos: 1 dB. Enter: salvezi Manual. Escape: căsuțe.</p>
    <div class="rand" style="margin-top:12px">
      <button type="button" class="verde" id="pastreaza">Păstrează</button>
      <button type="button" id="renunta">Renunță</button>
      <span class="nota" id="nepastrat"></span>
    </div>
    <p class="nota">Păstrează salvează reglajele. Renunță reface reglajele păstrate înaintea probei.</p>
    <p class="mesaj" id="mesaj"></p>
    <p class="nota" id="avertizare_tv" role="status"></p>
  </section>
  <section class="card">
    <details id="avansat">
      <summary>Pentru probe și potriviri</summary>
      <table>
        <tr><td class="e">Volumul telecomenzii</td><td><select id="volum"></select></td></tr>
        <tr><td class="e">Placa de sunet (ALSA)</td><td><input type="text" id="placa" maxlength="64"> <button type="button" id="pune_placa">Pune</button></td></tr>
        <tr><td class="e">Potrivirea cu imaginea la TV</td><td><select id="potrivire_tv"></select></td></tr>
      </table>
      <p class="nota">Automat: receptorul vede singur dacă volumul telecomenzii se aplică și sunetului cu egalizator. Placa de sunet rămâne „default”, afară de probe.</p>
      <p class="nota">La canalele TV egalizatorul ține sunetul după imagine. Dacă buzele se mișcă după sunet, alege un număr cu +; dacă sunetul vine după buze, unul cu −.</p>
      <h2 style="margin-top:14px">Sunetul cu egalizator</h2>
      <table id="tehnic"></table>
      <p><button type="button" id="brut">Text brut</button></p>
      <pre id="text_brut" class="ascuns"></pre>
    </details>
  </section>
  <p class="nota">Aceleași reglaje sunt pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var D = null, SCHIMBAT = false, CEAS_INCERCARE = null, COADA = Promise.resolve();
var NOAPTE = false, PRESETARE = "normal", MANUAL = false, REVIZIE = 0, EFECT = "fara";
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var o = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ o.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){ o.headers["Content-Type"] = "application/x-www-form-urlencoded"; o.body = date.toString(); }
  return fetch(adresa(cale), o).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(t, e){ var m = $("mesaj"); m.textContent = t || ""; m.classList.toggle("eroare", !!e); }
function numar(v){ v = parseInt(v, 10); return (v > 0 ? "+" : (v < 0 ? "\\u2212" : "")) + Math.abs(v); }
function db(v){ return numar(v) + " dB"; }
function valoare(el, v){
  el.textContent = "";
  var a = document.createElement("span"); a.className = "lung"; a.textContent = db(v);
  var b = document.createElement("span"); b.className = "scurt"; b.textContent = numar(v);
  el.appendChild(a); el.appendChild(b);
}
function scurt(et){ return et.replace(" kHz", "k").replace(" Hz", ""); }
function benziAcum(){ var b = []; for(var i = 0; i < 10; i++){ b.push(parseInt($("b" + i).value, 10)); } return b; }
function construieste(d){
  var c = $("benzi");
  d.etichete.concat(["Nivel"]).forEach(function(et, i){
    var col = document.createElement("div"); col.className = "banda" + (i === 10 ? " nivel" : "");
    var v = document.createElement("div"); v.className = "val"; v.id = "v" + i;
    var r = document.createElement("input"); r.type = "range"; r.id = i === 10 ? "nivel" : "b" + i; r.step = 1;
    r.min = i === 10 ? d.limite.nivel_min : d.limite.db_min; r.max = i === 10 ? d.limite.nivel_max : d.limite.db_max;
    r.setAttribute("aria-label", et);
    var sina = document.createElement("div"); sina.className = "sina";
    ["urma", "umplere", "zero"].forEach(function(nume){
      var linie = document.createElement("span"); linie.className = nume; linie.id = nume + i;
      linie.setAttribute("aria-hidden", "true"); sina.appendChild(linie);
    });
    sina.appendChild(r);
    r.addEventListener("input", function(){ valoare($("v" + i), r.value); reglajManual(); schimbare(); deseneaza(); });
    r.addEventListener("keydown", function(e){
      if(e.key === "ArrowLeft" || e.key === "ArrowRight"){
        e.preventDefault(); var j = (i + (e.key === "ArrowRight" ? 1 : 10)) % 11; $(j === 10 ? "nivel" : "b" + j).focus();
      } else if(e.key === "ArrowUp" || e.key === "ArrowDown"){
        e.preventDefault(); r.value = Math.max(+r.min, Math.min(+r.max, +r.value + (e.key === "ArrowUp" ? 1 : -1)));
        r.dispatchEvent(new Event("input"));
      } else if(e.key === "Enter"){
        e.preventDefault(); MANUAL = true; pastreaza();
      } else if(e.key === "Escape"){
        e.preventDefault(); $("manual").focus();
      }
    });
    var e = document.createElement("div"); e.className = "et";
    var el = document.createElement("span"); el.className = "lung"; el.textContent = et;
    var es = document.createElement("span"); es.className = "scurt"; es.textContent = scurt(et);
    e.appendChild(el); e.appendChild(es);
    col.appendChild(v); col.appendChild(sina); col.appendChild(e); c.appendChild(col);
  });
  d.volum_alegeri.forEach(function(a){ var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; $("volum").appendChild(o); });
  d.efecte.forEach(function(a){ var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; $("efecte").appendChild(o); });
  (d.potrivire_tv_alegeri || []).forEach(function(a){ var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; $("potrivire_tv").appendChild(o); });
}
function presetari(d){
  var c = $("presetari"), chei = d.presetari.map(function(p){ return p.cheie + ":" + p.nume; }).join("|");
  if(c.getAttribute("data-chei") !== chei){
    c.textContent = "";
    d.presetari.forEach(function(p){
      var b = document.createElement("option"); b.value = p.cheie; b.textContent = p.nume;
      c.appendChild(b);
    });
    c.setAttribute("data-chei", chei);
  }
  c.value = PRESETARE;
}
function aplicaPresetare(p){
  for(var i = 0; i < 10; i++){ $("b" + i).value = p.benzi[i]; valoare($("v" + i), p.benzi[i]); }
  if(p.nivel !== undefined){ $("nivel").value = p.nivel; valoare($("v10"), p.nivel); }
  NOAPTE = p.noapte; EFECT = p.efect || "fara"; $("efecte").value = EFECT;
  PRESETARE = p.cheie; MANUAL = false; presetari(D); schimbare(); deseneaza();
}
function arataReglaje(d){
  $("pornit").checked = d.pornit; NOAPTE = d.noapte; PRESETARE = d.presetare; MANUAL = false;
  EFECT = d.efect; $("efecte").value = EFECT;
  for(var i = 0; i < 10; i++){ $("b" + i).value = d.benzi[i]; valoare($("v" + i), d.benzi[i]); }
  $("nivel").value = d.nivel; valoare($("v10"), d.nivel);
  $("pe_post").checked = d.pe_post; $("pe_post").disabled = !d.post.cheie;
  $("text_post").textContent = d.post.cheie ? ("Numai pentru " + (d.post.nume || "acest post")) : "Pentru acest post (nu merge niciun post)";
  $("volum").value = d.volum; $("placa").value = d.placa;
  $("tv_placa").hidden = !d.placa_peq;
  $("tv").value = d.tv ? ((d.placa_peq && d.tv_placa) ? "placa" : "1") : "0"; $("potrivire_tv").value = String(d.potrivire_tv);
  $("nota_placa").classList.toggle("ascuns", $("tv").value !== "placa");
  presetari(d); SCHIMBAT = false; $("nepastrat").textContent = "";
  $("comprimare").classList.toggle("ascuns", !NOAPTE);
}
function arataStarea(d){
  $("avertizare_tv").textContent = d.avertizare_tv || "";
  var a = $("acum"); a.textContent = d.text || "";
  a.classList.toggle("bine", d.bine === true); a.classList.toggle("rau", d.bine === false);
  $("detaliu").textContent = d.detaliu || "";
  $("avertizare_tv").textContent = d.avertizare_tv || "";
  $("reglaje").classList.toggle("stins", !$("pornit").checked);
  var m = d.motor || {}, t = $("tehnic"); t.textContent = "";
  // datele pe randuri, in cuvinte (Components/HdsEgalizator.randuriTehnice); cele brute numai in „Text brut”
  (d.tehnic || []).forEach(function(x){ if(!x[1]){ return; } var tr = document.createElement("tr");
    var a1 = document.createElement("td"); a1.className = "e"; a1.textContent = x[0];
    var a2 = document.createElement("td"); a2.textContent = x[1]; tr.appendChild(a1); tr.appendChild(a2); t.appendChild(tr); });
  $("text_brut").textContent = JSON.stringify(m, null, 1);
  deseneaza();
}
// drumul butonului fiecarui glisor, masurat pe pagina (pe telefon randurile de text au alta inaltime decat pe ecran lat):
// x la mijlocul glisorului, sus / jos unde ajunge centrul butonului la maxim / minim.
// Butonul de 16 px are aceeasi dimensiune in ambele motoare de browser.
var BUTON_JUMATATE = 8;
function drumGlisor(i, baza){
  var el = $(i === 10 ? "nivel" : "b" + i), r = el.getBoundingClientRect();
  return {x: r.left + r.width / 2 - baza.left, sus: r.top - baza.top + BUTON_JUMATATE,
    jos: r.bottom - baza.top - BUTON_JUMATATE, min: +el.min, max: +el.max};
}
function yDb(v, g){
  return g.sus + (g.max - v) / (g.max - g.min) * (g.jos - g.sus);
}
function scala(x, g, px, aliniere){
  x.textAlign = aliniere; x.textBaseline = "middle";
  [g.max, 0, g.min].forEach(function(v){ x.fillText(numar(v), px, yDb(v, g)); });
}
function deseneaza(){
  var cv = $("spectru"), c = $("benzi"); if(!cv || !D || !$("b0")){ return; }
  cv.width = c.clientWidth; cv.height = c.clientHeight;
  var x = cv.getContext("2d"); x.clearRect(0, 0, cv.width, cv.height);
  var sp = (D.motor && D.motor.spectru && (D.motor.stare === "merge" || D.motor.stare === "fara-date")) ? D.motor.spectru : null;
  var baza = c.getBoundingClientRect(), g = [];
  for(var i = 0; i < 11; i++){
    var d = drumGlisor(i, baza), zero = yDb(0, d), py = yDb(+$(i === 10 ? "nivel" : "b" + i).value, d);
    g.push(d);
    $("umplere" + i).style.top = (Math.min(zero, py) - d.sus + BUTON_JUMATATE) + "px";
    $("umplere" + i).style.height = Math.abs(py - zero) + "px";
    $("zero" + i).style.top = (zero - d.sus + BUTON_JUMATATE) + "px";
  }
  var w = g.length > 1 ? g[1].x - g[0].x : cv.width / 11;
  x.fillStyle = $("pornit").checked ? "rgba(90,110,180,.35)" : "rgba(100,110,130,.2)";
  if(sp){ for(var k = 0; k < 10; k++){ var n = Math.max(-60, Math.min(0, sp[k])); var hh = (n + 60) / 60 * (g[k].jos - g[k].sus); x.fillRect(g[k].x - w * .3, g[k].jos - hh, w * .6, hh); } }
  var zero = yDb(0, g[0]);
  x.strokeStyle = "rgba(102,112,133,.8)"; x.lineWidth = 1; x.beginPath(); x.moveTo(g[0].x - w / 2, zero); x.lineTo(g[9].x + w / 2, zero); x.stroke();
  var zn = yDb(0, g[10]);
  x.beginPath(); x.moveTo(g[10].x - w * .3, zn); x.lineTo(g[10].x + w * .3, zn); x.stroke();
  x.fillStyle = "#a6afbf"; x.font = "11px sans-serif";
  scala(x, g[0], g[0].x - w / 2 - 4, "right");
  scala(x, g[10], g[10].x + w / 2 + 4, "left");
  x.strokeStyle = $("pornit").checked ? "#9fb4ff" : "#667085"; x.lineWidth = 3; x.beginPath();
  benziAcum().forEach(function(v, i){ var py = yDb(v, g[i]); if(i){ x.lineTo(g[i].x, py); } else { x.moveTo(g[i].x, py); } });
  x.stroke();
}
function trimite(valori){
  var q = new URLSearchParams(); Object.keys(valori).forEach(function(k){ q.set(k, valori[k]); });
  COADA = COADA.then(function(){ return cerere("/api/equalizer-set", "POST", q); }).then(function(d){
    if(!d.result){ mesaj(d.message, true); return d; }
    D = d; arataStarea(d); return d;
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
  return COADA;
}
function valori(){
  return {pornit: $("pornit").checked ? "1" : "0", presetare: PRESETARE, benzi: benziAcum().join(","), noapte: NOAPTE ? "1" : "0", nivel: $("nivel").value, pe_post: $("pe_post").checked ? "1" : "0", efect: EFECT};
}
function schimbare(){
  mesaj("");
  REVIZIE++;
  $("comprimare").classList.toggle("ascuns", !NOAPTE);
  SCHIMBAT = true; $("nepastrat").textContent = "Ai schimbări nepăstrate: se aud acum, dar rămân numai după „Păstrează”.";
  $("reglaje").classList.toggle("stins", !$("pornit").checked);
  clearTimeout(CEAS_INCERCARE);
  CEAS_INCERCARE = setTimeout(function(){ var v = valori(); v.incearca = "1"; trimite(v); }, 150);
}
function citeste(cuReglaje){
  var r = REVIZIE;
  return cerere("/api/equalizer").then(function(d){
    if(r !== REVIZIE){ return; }
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi reglajele."; return; }
    var prima = !D; D = d;
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    if(prima){ construieste(d); }
    if(prima || cuReglaje || !SCHIMBAT){ arataReglaje(d); }
    arataStarea(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică să fie pornit și în aceeași rețea."; });
}
function reglajManual(){
  PRESETARE = "manual"; NOAPTE = false; MANUAL = true; $("presetari").value = PRESETARE;
}
function alegeEfect(){
  var efect = $("efecte").value;
  if(efect === EFECT){ return; }
  EFECT = efect; PRESETARE = "manual"; MANUAL = true; $("presetari").value = PRESETARE;
  schimbare(); clearTimeout(CEAS_INCERCARE);
  var v = valori(); v.incearca = "1"; trimite(v);
}
// Selectul nativ emite input si la sageti; change acopera browserele care confirma la inchidere.
$("efecte").addEventListener("input", alegeEfect);
$("efecte").addEventListener("change", alegeEfect);
$("pornit").addEventListener("change", schimbare);
// „Numai pentru acest post” debifat: se vad (si se aud) reglajele obisnuite, ale tuturor posturilor; bifat: cele de acum
// raman si devin ale postului la „Păstrează”
$("pe_post").addEventListener("change", function(){
  if(!$("pe_post").checked && D && D.globale){
    var g = D.globale;
    for(var i = 0; i < 10; i++){ $("b" + i).value = g.benzi[i]; valoare($("v" + i), g.benzi[i]); }
    NOAPTE = g.noapte; $("nivel").value = g.nivel; valoare($("v10"), g.nivel);
    EFECT = g.efect; $("efecte").value = EFECT;
    PRESETARE = g.presetare; MANUAL = false; presetari(D);
  }
  schimbare(); deseneaza();
});
$("presetari").addEventListener("change", function(){
  var p = D.presetari.filter(function(p){ return p.cheie === $("presetari").value; })[0];
  if(p.cheie === "manual"){
    p = Object.assign({}, $("pe_post").checked ? D.manual : D.manual_global, {cheie: "manual"});
  }
  aplicaPresetare(p);
});
$("manual").addEventListener("click", function(){ $("b0").focus(); });
$("manual").addEventListener("keydown", function(e){ if(e.key === "ArrowDown"){ e.preventDefault(); $("b0").focus(); } });
var CASUTE = ["pornit", "presetari", "manual", "pe_post", "efecte"];
CASUTE.forEach(function(id, i){ $(id).addEventListener("keydown", function(e){
  if(id === "efecte"){ return; } // Sageti, Home/End si cautare prin litere: comportamentul selectului nativ.
  if(e.key === "ArrowLeft" || e.key === "ArrowRight"){
    e.preventDefault(); var pas = e.key === "ArrowRight" ? 1 : CASUTE.length - 1, j = (i + pas) % CASUTE.length;
    if($(CASUTE[j]).disabled){ j = (j + pas) % CASUTE.length; } $(CASUTE[j]).focus();
  }
}); });
function pastreaza(){
  clearTimeout(CEAS_INCERCARE); var r = REVIZIE;
  var v = valori(); v.salveaza_manual = MANUAL ? "1" : "0";
  trimite(v).then(function(d){ if(d && d.result && r === REVIZIE){ REVIZIE++; mesaj(d.message); arataReglaje(d); } });
}
$("pastreaza").addEventListener("click", pastreaza);
$("renunta").addEventListener("click", function(){
  clearTimeout(CEAS_INCERCARE); var r = ++REVIZIE;
  trimite({renunta: "1"}).then(function(d){ if(d && d.result && r === REVIZIE){ REVIZIE++; mesaj(d.message); arataReglaje(d); } });
});
$("volum").addEventListener("change", function(){ trimite({volum: $("volum").value}).then(function(d){ if(d && d.result){ mesaj(d.message); } }); });
$("pune_placa").addEventListener("click", function(){ trimite({placa: $("placa").value}).then(function(d){ if(d && d.result){ mesaj(d.message); } }); });
$("tv").addEventListener("change", function(){ $("nota_placa").classList.toggle("ascuns", $("tv").value !== "placa"); trimite({tv: $("tv").value}).then(function(d){ if(d && d.result){ mesaj(d.message); } }); });
$("potrivire_tv").addEventListener("change", function(){ trimite({potrivire_tv: $("potrivire_tv").value}).then(function(d){ if(d && d.result){ mesaj(d.message); } }); });
$("brut").addEventListener("click", function(){ $("text_brut").classList.toggle("ascuns"); });
window.addEventListener("resize", deseneaza);
citeste(true);
setInterval(function(){ if(!document.hidden){ citeste(false); } }, 1000);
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
		N_("Păstrează salvează reglajele. Renunță reface reglajele păstrate înaintea probei."),
		N_("Egalizator"),
		N_("Se citesc reglajele..."),
		N_("Acum"),
		N_("Reglaje"),
		N_("Presetare"),
		N_("Reglaj manual"),
		N_("Comprimare activă. Alegi altă presetare sau modifici o coloană pentru a o opri."),
		N_("Stânga/dreapta: coloana. Sus/jos: 1 dB. Enter: salvezi Manual. Escape: căsuțe."),
		N_("Pentru acest post"),
		N_("Efecte speciale"),
		N_("Barele din spate arată cât de tare se aude fiecare bandă acum. Sus: mai mult, jos: mai puțin, "
			"câte 1 dB (valorile sunt în dB, frecvențele în Hz)."),
		N_("Păstrează"),
		N_("Renunță"),
		N_("Pentru probe și potriviri"),
		N_("Volumul telecomenzii"),
		N_("Placa de sunet (ALSA)"),
		N_("Pune"),
		N_("La canalele TV"),
		N_("Da"),
		N_("Nu"),
		N_("Prin placă"),
		N_("Prin placă: la canalele TV benzile le aplică placa de sunet, la fiecare canal și fără nicio întârziere, "
			"adunate în 5 benzi. Efectele speciale și comprimarea se aud numai la radio."),
		N_("Potrivirea cu imaginea la TV"),
		N_("Automat: receptorul vede singur dacă volumul telecomenzii se aplică și sunetului cu egalizator. "
			"Placa de sunet rămâne „default”, afară de probe."),
		N_("La canalele TV egalizatorul ține sunetul după imagine. Dacă buzele se mișcă după "
			"sunet, alege un număr cu +; dacă sunetul vine după buze, unul cu −."),
		N_("Oprit din fabrică. Lucrează la posturile de radio și la canalele TV cu sunet MPEG, AAC sau Dolby (AC-3, E-AC-3). Pe unele receptoare poate produce distorsiuni sau întreruperi; atunci oprește-l."),
		N_("Sunetul cu egalizator"),
		N_("Text brut"),
		N_("Aceleași reglaje sunt pe televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Nivel"),
		N_("Numai pentru"),
		N_("Pentru acest post (nu merge niciun post)"),
		N_("Receptorul nu răspunde."),
		N_("Ai schimbări nepăstrate: se aud acum, dar rămân numai după „Păstrează”."),
		N_("Receptorul nu a putut citi reglajele."),
		N_("Receptorul nu răspunde. Verifică să fie pornit și în aceeași rețea."),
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
