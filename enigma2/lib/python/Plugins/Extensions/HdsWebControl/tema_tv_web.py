# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# tema_tv_web.py: "Interface theme" from TV (Classic / Pro / Simple) in the web interface (HdsWebControl).
#
# On TV: Menu > Interface and appearance > Interface theme (Screens/HdsTemaInterfata.py). Here: same three themes,
# same setting (config.skin.tema_tv), same logic (Components/HdsTemaTv.py) and same interface restart on the
# safe path (TryQuitMainloop 3). The theme here is only for the TV: web page theme (Settings > Web interface
# appearance, hds_tema cookie and config.plugins.hdswebcontrol.tema_web) is not read and not changed.
#
# Routes (common gate of HdsJsonResource; what changes something requires, with cookie, POST, same origin
#   and CSRF header): GET /api/theme-tv themes, chosen theme, current screen theme, if restart is needed
#   POST /api/theme-tv-set?theme=classic|pro|simple choose theme (seen on TV after interface restart) POST
#   /api/theme-tv-restart restart interface (TryQuitMainloop 3) POST
#   /api/theme-tv-reload RLS6: theme read again (and skin_user*.xml), without restart (skin.reincarcaTema) GET
#   /api/theme-tv-photo?id=classic|pro|simple theme preview (JPEG from skin package) POST
#   /api/theme-tv-resolution?resolution=auto|1080|1440&apply=now|startup 0.7.5: HD theme interface resolution Satelit,
#                                            1080p or 2K (Components/HdsRezolutieTv.py; pair of "Interface resolution"
#                                            screen); in page only where board can 2K. 0.7.7 (SK2): and Automatic (2K
#                                            only on 2160p output), with what it uses now GET
#   /api/theme-tv-background 0.7.6 (TPR): Pro theme backgrounds (from receiver and server, read on a thread), chosen background,
#                                            work in progress (Components/HdsFundalPro.py; pair of "Pro theme
#                                            background" screen) POST
#   /api/theme-tv-background-select?background=<id> set background ("" = Pro without background); the one from server is downloaded,
#                                            then interface restarts itself
#   GET /api/theme-tv-background-photo?background=<id> background preview (JPEG)
#   GET /theme-tv page
#
# The module imports nothing from enigma2 on load (PC tests provide config and paths).

MAXIM_POZA = 512 * 1024


def _tema(T=None):
	if T is not None:
		return T
	from Components import HdsTemaTv
	return HdsTemaTv


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _rezolutie(R=None):
	if R is not None:
		return R
	from Components import HdsRezolutieTv
	return HdsRezolutieTv


def _peEcran():
	"""current interface width (1920 or 2560), or None on PC"""
	try:
		from enigma import getDesktop
		return getDesktop(0).size().width()
	except Exception:
		return None


def stareRezolutie(R=None, config=None, latime=None, **cai):
	""""Interface resolution" part from GET /api/theme-tv: se_alege (board can 2K or is already on 2K),
	chosen, pe_ecran, reason for a return to 1080p; at Automatic chosen (SK2) and label "(chosen, now 2K)" as on TV"""
	R = _rezolutie(R)
	latime = _peEcran() if latime is None else latime
	pe_ecran = (R.R1440 if latime and latime >= R.MARIMI[R.R1440][0] else R.R1080) if latime else None
	aleasa = R.aleasa(config)
	return {
		"se_alege": bool(R.seAlege(config, **{k: v for k, v in cai.items() if k in ("hifb", "proc", "limita")})),
		"aleasa": aleasa,
		"pe_ecran": pe_ecran,
		"valori": [{"id": v, "nume": _t(R.NUME[v]), "descriere": _t(R.DESCRIERE[v]),
			"eticheta": R.eticheta(v, aleasa, pe_ecran, _t)} for v in R.VALORI],
		# CSC1912A: no note = "" (gettext("") is the catalogue header, shown on the page as a red error before)
		"refuz": R.textRefuz(R.citesteRefuz(cai.get("refuz")), _t) or (_t(nota) if (nota := R.notaScalare(config)) else ""),
	}


def stare(T=None, R=None, **cai):
	"""GET /api/theme-tv."""
	T = _tema(T)
	rez = T.stare(traducere=_t, **{k: v for k, v in cai.items() if k not in ("hifb", "proc", "limita", "refuz", "latime")})
	try:
		rez["rezolutie"] = stareRezolutie(R, cai.get("config"), **{k: v for k, v in cai.items() if k in ("hifb", "proc",
			"limita", "refuz", "latime")})
	except Exception as eroare:
		rez["rezolutie"] = {"se_alege": False, "eroare": str(eroare)}
	rez["result"] = True
	rez["progres_colorat"] = bool(_progres(cai.get("config")).value)
	return rez


def _progres(config=None):
	if config is None:
		from Components.config import config
	return config.skin.progres_colorat


def seteazaRezolutie(argumente, R=None, config=None, sesiune=None, **cai):
	"""POST /api/theme-tv-resolution: same choice as on TV; apply=now restarts the interface."""
	R = _rezolutie(R)
	mod = argumente.get("aplicare", "pornire")
	if mod not in ("acum", "pornire"):
		return {"result": False, "message": _t("Alege Aplică acum sau La următoarea pornire.")}
	valoare = argumente.get("rezolutie", "")
	if valoare == R.R1440 and not R.seAlege(config, **{k: v for k, v in cai.items() if k in ("hifb", "proc", "limita")}):
		return {"result": False, "message": _t("Receptorul acesta nu poate interfața 2K.")}
	if mod == "acum" and sesiune is None:
		return {"result": False, "message": _t("Interfața nu este gata pentru repornire.")}
	schimbat, mesaj = R.alege(valoare, config)
	rez = {"result": valoare in R.VALORI, "message": _t(mesaj), "rezolutie": stareRezolutie(R, config, **cai)}
	if schimbat and mod == "acum":
		rez.update(reporneste(sesiune))
		rez["reporneste"] = bool(rez["result"])
	return rez


def seteaza(argumente, T=None, config=None, configfile=None, sesiune=None, **cai):
	"""POST /api/theme-tv-set."""
	if "progres_colorat" in argumente:
		valoare = argumente["progres_colorat"]
		if valoare not in ("0", "1") or "tema" in argumente or "varianta" in argumente:
			return {"result": False, "message": _t("Alege Da sau Nu pentru bara de progres colorată.")}
		setare = _progres(config)
		setare.value = valoare == "1"
		setare.save()
		if configfile is None:
			from Components.config import configfile
		configfile.save()
		return {"result": True, "progres_colorat": bool(setare.value),
			"message": _t("Alegerea barei de progres a fost salvată.")}
	T = _tema(T)
	mod = argumente.get("aplicare", "pornire")
	if mod not in ("acum", "pornire"):
		return {"result": False, "message": _t("Alege Aplică acum sau La următoarea pornire.")}
	if mod == "acum" and sesiune is None:
		return {"result": False, "message": _t("Interfața nu este gata pentru repornire.")}
	bun, mesaj, schimbata = T.seteaza(argumente.get("tema", ""), config=config, configfile=configfile,
		dosar=cai.get("dosar"), exista=cai.get("exista"), traducere=_t, dom_skins=cai.get("dom_skins"),
		varianta=argumente.get("varianta"))
	rez = stare(T, config=config, **cai)
	if bun and schimbata:
		mesaj = mesaj + " " + _t("Se vede pe televizor după repornirea interfeței.")
	rez.update({"result": bun, "message": mesaj})
	if bun and schimbata and mod == "acum":
		rez.update(reporneste(sesiune))
		rez["reporneste"] = bool(rez["result"])
	return rez


_CEAS = {}


def reporneste(sesiune, dupa_ms=1500):
	"""POST /api/theme-tv-restart: same path as "Restart interface" from menu (TryQuitMainloop 3), after
	`dupa_ms`, so the request response leaves before the interface shuts down (in emulator, without waiting, the request
	remained unanswered)."""
	if sesiune is None:
		return {"result": False, "message": _t("Interfața nu este gata pentru repornire.")}

	def acum():
		from Screens.Standby import TryQuitMainloop
		sesiune.open(TryQuitMainloop, 3)
	if dupa_ms <= 0:
		acum()
	else:
		from enigma import eTimer
		t = eTimer()
		try:
			_CEAS["legatura"] = t.timeout.connect(acum)
		except AttributeError:
			t.callback.append(acum)
		t.start(dupa_ms, True)
		_CEAS["ceas"] = t
	return {"result": True, "message": _t("Interfața se repornește. Pagina se reîncarcă singură în câteva secunde.")}


def reincarca(functie=None):
	"""POST /api/theme-tv-reload: same action as "Reload theme" key (skin.reincarcaTema), on the interface thread
	(web requests run in enigma2 loop)."""
	if functie is None:
		from skin import reincarcaTema as functie
	bun, mesaj = functie()
	return {"result": bool(bun), "message": mesaj}


def poza(argumente, T=None, dosar=None):
	"""(JPEG bytes, None) or (None, reason). Only theme previews from the skin package."""
	T = _tema(T)
	cale = T.cale_poza(argumente.get("id", ""), dosar)
	if cale is None:
		return None, _t("Se cere id=clasic, id=pro sau id=simplu.")
	try:
		with open(cale, "rb") as f:
			date = f.read(MAXIM_POZA + 1)
	except (IOError, OSError):
		return None, _t("Previzualizarea lipsește.")
	if len(date) > MAXIM_POZA or date[:3] != b"\xff\xd8\xff":
		return None, _t("Previzualizarea nu e bună.")
	return date, None


def argumente(request):
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in ("tema", "id", "aplicare", "rezolutie", "fundal", "varianta", "progres_colorat"):
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


# ---------------------------------------------------------------- Pro theme background (TPR, 0.7.6)
def _fundal(F=None):
	if F is not None:
		return F
	from Components import HdsFundalPro
	return HdsFundalPro


def stareFundal(F=None, **cai):
	"""GET /api/theme-tv-background: rows (id, name, source, chosen, are_poza), note, work in progress; starts reading the
	catalog from the server on a thread when not fresh"""
	F = _fundal(F)
	F.citesteServer()
	teme, motiv, citeste = F.server()
	s = F.stare(server=teme, motiv=motiv, traducere=_t, **cai)
	randuri = [{"id": r["id"], "nume": r["nume"], "sursa": r["sursa"], "aleasa": r["aleasa"],
		"are_poza": bool(r.get("previzualizare"))} for r in s["randuri"]]
	l = F.stareLucru()
	return {"result": True, "ales": s["ales"], "randuri": randuri, "nota": s["nota"], "descriere": s["descriere"],
		"se_citeste": citeste, "lucru": {"id": l["id"], "lucreaza": l["lucreaza"], "bun": l["bun"], "mesaj": l["mesaj"],
		"repornire": l["repornire"]}}


def alegeFundal(argumente, F=None, sesiune=None, **cai):
	"""POST /api/theme-tv-background-select: same step as OK on TV"""
	F = _fundal(F)
	id_ = argumente.get("fundal", "")
	if id_ and not F.valid(id_):
		return {"result": False, "message": _t("Fundal necunoscut.")}
	if F.stareLucru()["lucreaza"]:
		return {"result": False, "message": _t("Alt fundal se pune acum. Încearcă peste câteva secunde.")}
	if not F.porneste(id_, sesiune=sesiune, traducere=_t, **cai):
		return {"result": False, "message": _t("Fundal necunoscut.")}
	return {"result": True, "message": _t("Se pune fundalul. Interfața se repornește singură când e gata.")}


def pozaFundal(argumente, F=None, **cai):
	"""(JPEG bytes, None) or (None, reason): preview of a row from the background list"""
	F = _fundal(F)
	id_ = argumente.get("fundal", "")
	teme, motiv, _c = F.server()
	rand = next((r for r in F.stare(server=teme, motiv=motiv, **cai)["randuri"] if r["id"] == id_ and id_), None)
	cale = rand.get("previzualizare") if rand else ""
	if not cale:
		return None, _t("Previzualizarea lipsește.")
	try:
		with open(cale, "rb") as f:
			date = f.read(MAXIM_POZA + 1)
	except (IOError, OSError):
		return None, _t("Previzualizarea lipsește.")
	if len(date) > MAXIM_POZA or date[:3] != b"\xff\xd8\xff":
		return None, _t("Previzualizarea nu e bună.")
	return date, None


def _sesiune():
	try:
		from . import plugin as W
		return W._sesiune
	except Exception:
		return None


def rute(baza, resource, T=None):
	"""({name: resource under /api}, {name: page resource}). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(T))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	def _scrie(functie):
		class ScrieResource(baza):
			schimbaCeva = True

			def render_POST(self, request):
				try:
					return self._raspunde(request, functie(argumente(request)))
				except Exception as eroare:
					return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

			def render_GET(self, request):
				return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST
		return ScrieResource()

	class PozaResource(baza):
		def render_GET(self, request):
			try:
				date, motiv = poza(argumente(request), T)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)
			if date is None:
				return self._eroare(request, motiv, 404)
			request.setHeader(b"content-type", b"image/jpeg")
			request.setHeader(b"cache-control", b"private, max-age=86400")
			return date

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	class StareFundalResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, stareFundal())
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class PozaFundalResource(baza):
		def render_GET(self, request):
			try:
				date, motiv = pozaFundal(argumente(request))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)
			if date is None:
				return self._eroare(request, motiv, 404)
			request.setHeader(b"content-type", b"image/jpeg")
			request.setHeader(b"cache-control", b"private, max-age=3600")
			return date

	return ({b"theme-tv": StareResource(), b"theme-tv-set": _scrie(lambda a: seteaza(a, T, sesiune=_sesiune())),
		b"theme-tv-restart": _scrie(lambda a: reporneste(_sesiune())), b"theme-tv-photo": PozaResource(),
		b"theme-tv-reload": _scrie(lambda a: reincarca()),
		b"theme-tv-resolution": _scrie(lambda a: seteazaRezolutie(a, sesiune=_sesiune())),
		b"theme-tv-background": StareFundalResource(), b"theme-tv-background-select": _scrie(lambda a: alegeFundal(a, sesiune=_sesiune())),
		b"theme-tv-background-photo": PozaFundalResource()},
		{b"theme-tv": PaginaResource()})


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
		_drumMeniu("hds_tema_interfata"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tema interfeței de pe televizor</title>
<style>__STIL_COMUN__
  main{max-width:1040px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 6px;}
  .sub{color:var(--text-slab);margin:0 0 14px;font-size:.92rem;line-height:1.45;}
  .teme{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;display:flex;flex-direction:column;gap:8px;}
  .card.aleasa{border-color:var(--albastru);box-shadow:0 0 0 1px var(--albastru);}
  .cap{display:flex;justify-content:space-between;align-items:baseline;gap:10px;}
  .cap h2{font-size:1.1rem;margin:0;}
  .eticheta{font-size:.78rem;color:var(--text-slab);white-space:nowrap;}
  .eticheta.acum{color:#4fd18b;}
  .eticheta.dupa{color:#f5b83d;}
  .poza{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;background:#10162a;display:block;}
  .scurt{font-weight:600;margin:0;font-size:.95rem;}
  .descriere{font-size:.9rem;line-height:1.45;margin:0;}
  .card button,.repornire button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:var(--albastru);color:#fff;font:inherit;cursor:pointer;align-self:flex-start;}
  .card button:disabled{opacity:.5;cursor:default;}
  .card button[disabled]{background:#242a33;color:var(--text-slab);cursor:default;}
  .repornire{margin:14px 0 0;display:flex;gap:12px;align-items:center;flex-wrap:wrap;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:12px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  .rezolutie{margin:18px 0 0;}
  .rezolutie h2{font-size:1.1rem;margin:0 0 6px;}
  .alegeri{display:flex;gap:10px;flex-wrap:wrap;margin:8px 0 0;}
  .alegeri button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:var(--panou);color:inherit;font:inherit;cursor:pointer;}
  .alegeri button.aleasa{border-color:var(--albastru);box-shadow:0 0 0 1px var(--albastru);}
  .progres-exemplu{height:12px;background:#2a3350;border-radius:6px;overflow:hidden;position:relative;}
  .progres-exemplu i{position:absolute;inset:0;border-radius:6px;}
  .progres-exemplu i.epg{background:linear-gradient(to right,#4fd18b 0%,#f1c40f 33.333333%,#f5902d 66.666667%,#ff6b5e 100%);}
  .progres-exemplu i.signal,.progres-exemplu i.quality{background:linear-gradient(to right,#ff6b5e 0%,#f5902d 33.333333%,#f1c40f 66.666667%,#4fd18b 100%);}
  .progres-exemplu i.uniform{background:#9fb4ff;}
  .progres-exemplu i.quality.uniform{background:#4fd18b;}
  .progres-rand{display:grid;grid-template-columns:1fr 70px;gap:12px;align-items:center;}
  #bare label{display:flex;gap:12px;align-items:center;flex-wrap:wrap;}
</style>
</head>
<body>
<main>
<h1>Tema interfeței de pe televizor</h1>
<p class="sub">Cum arată meniurile, lista de canale, ghidul și barele de informații pe televizor. Tema paginilor web e o altă setare și rămâne cum e.</p>
<p class="nota">Aplică acum repornește interfața. La următoarea pornire păstrează alegerea fără repornire.</p>
<p><a id="vremeaLegatura" href="/weather">Vremea pe televizor și pe afișaj</a></p>
<p class="mesaj" id="incarcare">Se citește tema...</p>
<div id="continut" class="ascuns">
  <p class="mesaj eroare ascuns" id="altSkin"></p>
  <label>Varianta de culori <select id="varianta"></select></label>
  <div class="teme" id="teme"></div>
  <section class="card rezolutie" id="bare">
    <h2>Bara de progres colorată</h2>
    <label>Alegerea de pe receptor <select id="progresColorat"><option value="1">Da</option><option value="0">Nu</option></select></label>
    <p class="descriere">Previzualizare cu valori de exemplu. Emisiunea trece de la verde la roșu; semnalul, de la roșu la verde. Cu Nu, rămâne culoarea uniformă a temei.</p>
    <label>Valoare de exemplu <input id="progresExemplu" type="range" min="0" max="100" value="50"></label>
    <span>Emisiune</span>
    <div class="progres-rand"><div class="progres-exemplu"><i id="progresEpg"></i></div><output id="progresEpgNumar"></output></div>
    <span>Semnal</span>
    <div class="progres-rand"><div class="progres-exemplu"><i id="progresSemnal"></i></div><output id="progresSemnalNumar"></output></div>
    <span>Calitate</span>
    <div class="progres-rand"><div class="progres-exemplu"><i id="progresCalitate"></i></div><output id="progresCalitateNumar"></output></div>
  </section>
  <div class="repornire ascuns" id="repornire">
    <span id="repornire_text"></span>
    <button type="button" id="reporneste">Repornește interfața acum</button>
  </div>
  <div class="repornire">
    <span>Ai schimbat fișierul temei (skin_user)? Îl vezi fără repornire.</span>
    <button type="button" id="reincarca">Reîncarcă tema</button>
  </div>
  <section class="card rezolutie ascuns" id="rezolutie">
    <h2>Rezoluția interfeței</h2>
    <p class="descriere" id="rezolutie_text"></p>
    <p class="mesaj eroare ascuns" id="rezolutie_refuz"></p>
    <div class="alegeri" id="rezolutie_alegeri"></div>
    <p class="nota">Alegerea repornește interfața. La 2K animațiile ferestrelor pot fi puțin mai lente. Dacă 2K nu pornește, receptorul revine singur la 1080p.</p>
  </section>
  <section class="card rezolutie ascuns" id="fundal">
    <h2>Fundalul temei Pro</h2>
    <p class="descriere" id="fundal_text"></p>
    <p class="nota" id="fundal_nota"></p>
    <div class="teme" id="fundal_alegeri"></div>
    <p class="mesaj" id="fundal_mesaj"></p>
  </section>
  <p class="mesaj" id="mesaj"></p>
  <p class="nota">Tema se vede pe televizor după repornirea interfeței: câteva secunde, receptorul nu se oprește și canalul pornește din nou. Culorile rămân cele alese la Setări skin. Același ecran e pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
var CFG = __CONFIG__;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
$("vremeaLegatura").href = adresa("/weather");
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
function baraExemplu(id, valoare, rol){
  var valida = typeof valoare === "number" && Number.isFinite(valoare);
  var procent = valida ? Math.max(0, Math.min(100, valoare)) : 0;
  var b = $(id), colorat = $("progresColorat").value === "1";
  b.className = rol + (colorat ? "" : " uniform");
  // Keep the full ramp and clip the visible part, including its rounded moving end.
  b.style.clipPath = "inset(0 " + (100 - procent) + "% 0 0 round 6px)";
  b.parentElement.nextElementSibling.textContent = valida ? procent + "%" : "Indisponibil";
}
function previzualizeazaBare(){
  var v = Number($("progresExemplu").value);
  baraExemplu("progresEpg", v, "epg");
  baraExemplu("progresSemnal", v, "signal");
  baraExemplu("progresCalitate", v, "quality");
}
$("progresExemplu").addEventListener("input", previzualizeazaBare);
$("progresColorat").addEventListener("change", function(){
  var b = $("progresColorat"), q = new URLSearchParams();
  q.set("progres_colorat", b.value); b.disabled = true;
  cerere("/api/theme-tv-set", "POST", q).then(function(d){
    if(typeof d.progres_colorat === "boolean"){ b.value = d.progres_colorat ? "1" : "0"; }
    mesaj(d.message, !d.result); previzualizeazaBare();
    if(!d.result){ citeste(); }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); citeste(); })
    .finally(function(){ b.disabled = false; });
});
function arata(d){
  $("progresColorat").value = d.progres_colorat ? "1" : "0";
  previzualizeazaBare();
  var v = $("varianta"); v.textContent = ""; var butoane = []; v.disabled = d.skin_imaginii === false;
  d.variante.forEach(function(a){ v.add(new Option(a.nume, a.id)); });
  v.value = d.varianta;
  var c = $("teme"); c.textContent = "";
  d.teme.forEach(function(t){
    var card = document.createElement("section"); card.className = "card" + (t.aleasa ? " aleasa" : "");
    var cap = document.createElement("div"); cap.className = "cap";
    var h = document.createElement("h2"); h.textContent = t.nume + " · " + t.eticheta; cap.appendChild(h);
    var e = document.createElement("span"); e.className = "eticheta";
    if(!t.disponibila){ e.textContent = "lipsește din skin"; }
    else if(t.aleasa && t.activa){ e.textContent = "tema de acum"; e.classList.add("acum"); }
    else if(t.aleasa){ e.textContent = "aleasă, după repornire"; e.classList.add("dupa"); }
    else if(t.activa){ e.textContent = "pe ecran până la repornire"; }
    cap.appendChild(e); card.appendChild(cap);
    var img = document.createElement("img"); img.className = "poza"; img.alt = "Previzualizarea temei " + t.nume;
    img.src = adresa("/api/theme-tv-photo?id=" + encodeURIComponent(t.id));
    img.addEventListener("error", function(){ img.classList.add("ascuns"); });
    card.appendChild(img);
    var s = document.createElement("p"); s.className = "scurt"; s.textContent = t.scurt; card.appendChild(s);
    var de = document.createElement("p"); de.className = "descriere"; de.textContent = t.descriere; card.appendChild(de);
    var b = document.createElement("button"); b.type = "button";
    b.textContent = "Aplică acum";
    b.addEventListener("click", function(){ alege(t.id, "acum"); });
    card.appendChild(b);
    var maiTarziu = document.createElement("button"); maiTarziu.type = "button";
    maiTarziu.textContent = "La următoarea pornire";
    function actualizeaza(){
      var blocat = !t.disponibila || v.disabled;
      maiTarziu.disabled = blocat || (t.aleasa && v.value === d.varianta);
      b.disabled = blocat || (maiTarziu.disabled && t.activa && v.value === d.varianta_activa);
    }
    butoane.push(actualizeaza);
    actualizeaza();
    maiTarziu.addEventListener("click", function(){ alege(t.id, "pornire"); });
    card.appendChild(maiTarziu);
    c.appendChild(card);
  });
  v.onchange = function(){ butoane.forEach(function(f){ f(); }); };
  $("altSkin").textContent = d.nota_skin || "";
  $("altSkin").classList.toggle("ascuns", !d.nota_skin);
  $("repornire").classList.toggle("ascuns", !d.repornire);
  if(d.repornire){
    var ales = d.teme.filter(function(t){ return t.aleasa; })[0];
    $("repornire_text").textContent = "Tema " + (ales ? ales.nume : "") + " se vede pe televizor după repornirea interfeței.";
  }
}
function arataRezolutie(r){
  var s = $("rezolutie");
  s.classList.toggle("ascuns", !(r && r.se_alege));
  if(!r || !r.se_alege){ return; }
  var c = $("rezolutie_alegeri"); c.textContent = "";
  $("rezolutie_refuz").textContent = r.refuz || "";
  $("rezolutie_refuz").classList.toggle("ascuns", !r.refuz);
  r.valori.forEach(function(v){
    if(v.id === "auto"){ $("rezolutie_text").textContent = v.descriere; }
    var b = document.createElement("button"); b.type = "button";
    if(v.id === "auto"){ b.textContent = v.eticheta || v.nume; }
    else { b.textContent = v.nume + (v.id === r.aleasa ? " · " + (r.pe_ecran && r.pe_ecran !== r.aleasa ? "aleasă, după repornire" : "pe ecran acum") : ""); }
    if(v.id === r.aleasa){ b.classList.add("aleasa"); }
    b.addEventListener("click", function(){ alegeRezolutie(v.id); });
    c.appendChild(b);
  });
}
function alegeRezolutie(id){
  var q = new URLSearchParams(); q.set("rezolutie", id); q.set("aplicare", "acum");
  mesaj("Se salvează rezoluția...");
  cerere("/api/theme-tv-resolution", "POST", q).then(function(d){
    if(d.rezolutie){ arataRezolutie(d.rezolutie); } mesaj(d.message, !d.result);
    if(d.result && d.reporneste){ setTimeout(function(){ location.reload(); }, 20000); }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
function citeste(){
  return cerere("/api/theme-tv").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi tema."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d);
    arataRezolutie(d.rezolutie);
    if(location.hash === "#rezolutie" && d.rezolutie && d.rezolutie.se_alege){ $("rezolutie").scrollIntoView(); }
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
function alege(id, aplicare){
  var q = new URLSearchParams(); q.set("tema", id); q.set("varianta", $("varianta").value); q.set("aplicare", aplicare);
  mesaj("Se salvează tema...");
  cerere("/api/theme-tv-set", "POST", q).then(function(d){
    if(d.teme){ arata(d); } mesaj(d.message, !d.result);
    if(d.result && d.reporneste){ setTimeout(function(){ location.reload(); }, 15000); }
  })
    .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
var fundalCeas = null;
function arataFundal(d){
  if(!d || !d.result){ return; }
  $("fundal").classList.remove("ascuns");
  $("fundal_text").textContent = d.descriere || "";
  $("fundal_nota").textContent = d.se_citeste ? "Se citesc fundalurile de pe server..." : (d.nota || "");
  var c = $("fundal_alegeri"); c.textContent = "";
  d.randuri.forEach(function(r){
    var card = document.createElement("section"); card.className = "card" + (r.aleasa ? " aleasa" : "");
    var h = document.createElement("h2"); h.textContent = r.nume; card.appendChild(h);
    if(r.are_poza){
      var img = document.createElement("img"); img.className = "poza"; img.alt = "Previzualizarea fundalului " + r.nume;
      img.src = adresa("/api/theme-tv-background-photo?fundal=" + encodeURIComponent(r.id));
      img.addEventListener("error", function(){ img.classList.add("ascuns"); });
      card.appendChild(img);
    }
    var b = document.createElement("button"); b.type = "button";
    b.textContent = r.aleasa ? "Fundalul de acum" : (r.sursa === "server" ? "Descarcă și pune" : "Pune fundalul");
    b.disabled = r.aleasa || d.lucru.lucreaza;
    b.addEventListener("click", function(){ alegeFundal(r.id); });
    card.appendChild(b);
    c.appendChild(card);
  });
  var m = $("fundal_mesaj");
  if(d.lucru.lucreaza){ m.textContent = "Se pune fundalul..."; m.classList.remove("eroare"); }
  else if(d.lucru.mesaj){ m.textContent = d.lucru.mesaj; m.classList.toggle("eroare", d.lucru.bun === false); }
  clearTimeout(fundalCeas);
  if(d.se_citeste || d.lucru.lucreaza){ fundalCeas = setTimeout(citesteFundal, 2000); }
  if(d.lucru.bun && d.lucru.repornire){ setTimeout(function(){ location.reload(); }, 20000); }
}
function citesteFundal(){
  return cerere("/api/theme-tv-background").then(arataFundal).catch(function(){});
}
function alegeFundal(id){
  var q = new URLSearchParams(); q.set("fundal", id);
  var m = $("fundal_mesaj"); m.textContent = "Se pune fundalul..."; m.classList.remove("eroare");
  cerere("/api/theme-tv-background-select", "POST", q).then(function(d){
    m.textContent = d.message || ""; m.classList.toggle("eroare", !d.result);
    if(d.result){ setTimeout(citesteFundal, 1500); }
  }).catch(function(){ m.textContent = "Receptorul nu răspunde."; m.classList.add("eroare"); });
}
citesteFundal();
$("reporneste").addEventListener("click", function(){
  mesaj("Se repornește interfața...");
  cerere("/api/theme-tv-restart", "POST", new URLSearchParams()).then(function(d){
    mesaj(d.message, !d.result);
    if(d.result){ setTimeout(function(){ location.reload(); }, 15000); }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
});
$("reincarca").addEventListener("click", function(){
  mesaj("Se reîncarcă tema...");
  cerere("/api/theme-tv-reload", "POST", new URLSearchParams()).then(function(d){
    mesaj(d.message, !d.result);
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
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
		N_("Bara de progres colorată"),
		N_("Alegerea de pe receptor"),
		N_("Da"), N_("Nu"),
		N_("Previzualizare cu valori de exemplu. Emisiunea trece de la verde la roșu; semnalul, de la roșu la verde. Cu Nu, rămâne culoarea uniformă a temei."),
		N_("Valoare de exemplu"),
		N_("Emisiune"), N_("Semnal"), N_("Calitate"),
		N_("Aplică acum repornește interfața. La următoarea pornire păstrează alegerea fără repornire."),
		N_("Varianta de culori"),
		N_("Tema interfeței de pe televizor"),
		N_("Vremea pe televizor și pe afișaj"),
		N_("Cum arată meniurile, lista de canale, ghidul și barele de informații pe televizor. Tema "
			"paginilor web e o altă setare și rămâne cum e."),
		N_("Se citește tema..."),
		N_("Repornește interfața acum"),
		N_("Ai schimbat fișierul temei (skin_user)? Îl vezi fără repornire."),
		N_("Reîncarcă tema"),
		N_("Rezoluția interfeței"),
		N_("Fundalul temei Pro"),
		N_("Alegerea repornește interfața. La 2K animațiile ferestrelor pot fi puțin mai lente. Dacă 2K nu pornește, receptorul "
			"revine singur la 1080p."),
		N_("Tema se vede pe televizor după repornirea interfeței: câteva secunde, receptorul nu se oprește "
			"și canalul pornește din nou. Culorile rămân cele alese la Setări skin. Același ecran e pe "
			"televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("Indisponibil"),
		N_("Aplică acum"),
		N_("La următoarea pornire"),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("lipsește din skin"),
		N_("tema de acum"),
		N_("aleasă, după repornire"),
		N_("pe ecran până la repornire"),
		N_("Previzualizarea temei"),
		N_("Tema"),
		N_("se vede pe televizor după repornirea interfeței."),
		N_("Receptorul nu a putut citi tema."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se salvează tema..."),
		N_("Receptorul nu răspunde."),
		N_("Se repornește interfața..."),
		N_("Se reîncarcă tema..."),
		N_("Se salvează rezoluția..."),
		# 0.7.5 (PRB, 14.11.2026): template texts missing from the list
		N_("pe ecran acum"),
		# 0.7.6 (TPR): Pro theme background
		N_("Se citesc fundalurile de pe server..."),
		N_("Previzualizarea fundalului"),
		N_("Fundalul de acum"),
		N_("Descarcă și pune"),
		N_("Pune fundalul"),
		N_("Se pune fundalul..."),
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
