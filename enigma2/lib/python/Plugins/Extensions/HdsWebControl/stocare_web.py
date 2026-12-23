# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# stocare_web.py: "Recording path" in the web interface (HdsWebControl).
#
# Every screen or setting on the receiver has a counterpart in the web interface. On the TV: Screens/HdsLocInregistrari.py
# screen (from menu and red button, when there is nowhere to record). Here: current recording path, free space,
# connected disks (with the status of each), those the receiver cannot read, and the "Use for recordings" button
# for each good disk. Like on the TV, when the path is not good: the disk the receiver will choose itself on the
# first recording ("automatic") or the prompt, when there are multiple disks and none remembered
# (Components/HdsLocInregistrari.decision). The choice made here is remembered the same way.
#
# SINGLE LOGIC: disks, reading them on a thread, preparing the chosen disk (movie folder, no formatting), and
# settings are in Components/HdsLocInregistrari.py; texts are the same as on the TV (texts(), textLucru()).
#
# Routes (common gateway of HdsJsonResource: local network, then ?token= or associated browser cookie;
# anything that changes something requires cookie, POST, same origin,
#   and panel CSRF header): GET /api/storage recording path, disks, reading and preparation in progress
#   POST /api/storage-use?point=/media/usb use disk for recordings (only one disk from the list)
#   POST /api/storage-name-media?device=sda1&name=usb2 name from /media (empty:
#   Automatic) POST /api/storage-notices?on=1|0 "On-screen notification when inserting or removing storage" option
#   (Components/HdsAnuntStocare) GET /storage page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread; here only /proc/mounts and /sys are read, free space
# is read on a thread (Components/HdsLocInregistrari.cereStare), and the page asks again while reading or
# preparation is in progress. The file imports nothing from enigma2 on load: PC tests provide their own module (L).

import time

# how long (seconds from start) the result of the last preparation is shown on the page.
VARSTA_LUCRU = 300


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _l(L=None):
	if L is not None:
		return L
	from Components import HdsLocInregistrari
	return HdsLocInregistrari


def _anunturi(A=None):
	"""Announcement upon inserting/removing storage (Components/HdsAnuntStocare.stareWeb): option and latest announcements,
	with receiver time written. None when the module is missing (PC tests without it)."""
	try:
		if A is None:
			from Components import HdsAnuntStocare as A
		st = A.stareWeb()
	except Exception:
		return None
	ultimele = []
	for u in st.get("ultimele") or []:
		ultimele.append({"cand": u.get("cand") or 0, "ora": time.strftime("%d.%m %H:%M", time.localtime(u.get("cand") or 0)),
			"fel": u.get("fel") or "", "disc": u.get("disc") or "", "text": u.get("text") or ""})
	return {"pornit": bool(st.get("pornit")), "ultimele": ultimele}


def seteazaAnunturi(argumente, L=None, A=None):
	"""POST /api/storage-notices?on=1|0: same option as in the menu (Automatic disk shutdown)."""
	valoare = argumente.get("pornit", "")
	if valoare not in ("0", "1"):
		rez = stare(L, A=A)
		rez.update({"result": False, "message": _t(N_("Nu s-a trimis nicio alegere."))})
		return rez
	if A is None:
		from Components import HdsAnuntStocare as A
	A.setPornit(valoare == "1")
	rez = stare(L, A=A)
	rez.update({"result": True, "message": _t(N_("Anunțul pe ecran este pornit.")) if valoare == "1" else _t(N_("Anunțul pe ecran este oprit."))})
	return rez


def _disc(L, d, automat=None):
	"""A disk for the page, with sizes written as on the TV. `automat`: the disk the receiver chooses itself for
	the first recording."""
	bun = d.get("bun")
	if bun is False:
		stare = L.textMotivDisc(d.get("motiv"))
	elif d.get("folosit"):
		stare = _t("aici se salvează înregistrările")
	elif automat and d["punct"] == automat:
		stare = _t("aici se vor salva")
	elif bun is None:
		stare = _t("se citește")
	else:
		stare = _t("se poate folosi")
	return {
		"punct": d["punct"],
		"nume": d["nume"],
		"dispozitiv": d.get("dispozitiv") or "",
		"eticheta": d.get("eticheta") or "",
		"nume_media": L.numeMedia(d.get("dispozitiv")) if hasattr(L, "numeMedia") else None,
		"fel": d.get("fel") or "",
		"bun": bun,
		"folosit": bool(d.get("folosit")),
		"automat": bool(automat) and d["punct"] == automat,
		"are_movie": d.get("are_movie"),
		"liber": d.get("liber"),
		"total": d.get("total"),
		"liber_text": L.marime(d.get("liber")),
		"total_text": L.marime(d.get("total")),
		"stare": stare,
		# type, link, file system (as on the TV); the disk from which the image starts.
		"fisa": L.fisaDisc(d, cu_liber=False) if hasattr(L, "fisaDisc") else "",
		"tip": d.get("tip") or "",
		"legatura": d.get("legatura") or "",
		"imagine": bool(d.get("imagine")),
		"eroare_montare": dict(d.get("eroare_montare") or {}),
		# a stick set to read-only: link to verification (Disks page).
		"repara": _t("Repară") if d.get("motiv") == "numai_citire" and d.get("dispozitiv") and not d.get("imagine") and
			not d.get("protejat") else "",
	}


def _necitit(L, n):
	"""A disk the receiver cannot read; `disc`: the whole disk (sda), for the 'Format' link."""
	rez = {"dispozitiv": n["dispozitiv"], "nume": n["nume"], "fel": n.get("fel") or "",
		"disc": L.discul(n["dispozitiv"]) if hasattr(L, "discul") else "",
		"eroare_montare": dict(n.get("eroare_montare") or {})}
	# disk label (0.7.1) only when it has one; the page doesn't use it here, and the old row format remains the same.
	if n.get("eticheta"):
		rez["eticheta"] = n["eticheta"]
	if hasattr(L, "fisaDisc"):
		rez["fisa"] = L.fisaDisc(n)
	return rez


def stare(L=None, acum=None, din_nou=False, A=None):
	"""For GET /api/storage.: First collect a finished preparation (settings are placed on this thread); its result is given
	at most VARSTA_LUCRU seconds from start (the page shows it only if it requested it; work in progress is shown anyway).
	`detaliu` has only explanations about location: the status of each disk is in the page table."""
	L = _l(L)
	acum = time.time() if acum is None else acum
	lucru = L.culege()
	cand = L.candidati()
	necit = L.necitite()
	cale = L.locInregistrari()
	citire, se_citeste = L.cereStare(cand, cale, True) if din_nou else L.cereStare(cand, cale)
	if citire is not None and "cand" in citire:
		cand, necit = citire["cand"], citire.get("necit") or []
	t = L.texte(citire, cand, necit, L.SCOP_MENIU, cale, None, se_citeste)
	if citire is not None:
		discuri = citire.get("discuri") or []
	else:
		discuri = [dict(c, bun=None, motiv="", liber=None, total=None, are_movie=None, folosit=False) for c in cand]
	rez = {
		"result": True,
		"titlu": t["titlu"],
		"text": t["text"],
		"detaliu": t.get("detaliu_loc", t["detaliu"]),
		"bun": t["bun"],
		"automat": t.get("automat"),
		"intrebare": bool(t.get("intrebare")),
		"loc": cale,
		"timeshift": L.locTimeshift(),
		"se_citeste": bool(se_citeste),
		"discuri": [_disc(L, d, t.get("automat")) for d in discuri],
		# `disc`: the whole disk (sda), for the 'Format' link to the Disks page.
		"necitite": [_necitit(L, n) for n in necit],
		"lucru": None,
		"nume_lucru": L.stareNumeMedia() if hasattr(L, "stareNumeMedia") else None,
		# on-screen announcement when inserting/removing storage: option and latest announcements.
		"anunturi": _anunturi(A),
	}
	if lucru is not None and (lucru["stare"] == L.LUCRU_IN_LUCRU or acum - (lucru.get("timp") or 0) < VARSTA_LUCRU):
		text, detaliu = L.textLucru(lucru)
		# `timp` (receiver clock, at preparation start): the page distinguishes a preparation started after its request from an
		# older one on the same disk.
		rez["lucru"] = {"stare": lucru["stare"], "aplicat": bool(lucru.get("aplicat")), "punct": lucru.get("punct"),
			"text": text, "detaliu": detaliu, "timp": lucru.get("timp") or 0}
	return rez


def foloseste(argumente, L=None):
	"""POST /api/storage-use?point=...: only a disk from the current list (candidates), never an arbitrary path from
	the request; preparation runs on a thread, the page tracks /api/storage.."""
	L = _l(L)
	punct = argumente.get("punct", "")
	cand = L.candidati()
	if not punct or punct not in [c["punct"] for c in cand]:
		rez = stare(L)
		rez.update({"result": False, "message": _t("Discul ales nu mai este conectat. Alege din nou.")})
		return rez
	pornit, mesaj = L.foloseste(punct, cand, L.SCOP_MENIU)
	rez = stare(L)
	if pornit:
		text, _detaliu = L.textLucru(L.stareLucru())
		rez.update({"result": True, "message": text})
	else:
		rez.update({"result": False, "message": mesaj})
	return rez


def argumente(request):
	"""Request arguments as text: {key: text}, no token; only known keys."""
	permise = set(("punct", "dispozitiv", "nume", "pornit", "oferta"))
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in permise:
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def alegeNumeMedia(argumente, L=None):
	"""POST /api/storage-name-media: same choice as on the TV, only for a partition from the current list."""
	L = _l(L)
	dispozitiv = argumente.get("dispozitiv", "")
	cand = L.candidati()
	if not dispozitiv or dispozitiv not in [c.get("dispozitiv") for c in cand]:
		rez = {"result": False, "message": _t("Discul ales nu mai este conectat. Alege din nou."), "amanat": False}
	elif "nume" not in argumente:
		rez = {"result": False, "message": _t(N_("Nu s-a trimis niciun nume.")), "amanat": False}
	else:
		rez = L.alegeNumeMedia(dispozitiv, argumente["nume"], oferta=argumente.get("oferta", ""))
	starea = stare(L)
	starea.update(rez)
	return starea


def rute(baza, resource, L=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		"""GET /api/storage: reads; collects a finished preparation."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(L, din_nou=bool(request.args.get(b"nou"))))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class FolosesteResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, foloseste(argumente(request), L=L))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class NumeMediaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, alegeNumeMedia(argumente(request), L=L))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)

	class AnunturiResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, seteazaAnunturi(argumente(request), L=L))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)

	class PaginaResource(resource.Resource):
		"""GET /storage: "Recording location" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"storage": StareResource(),
		b"storage-use": FolosesteResource(),
		b"storage-name-media": NumeMediaResource(),
		b"storage-notices": AnunturiResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /languages and /watchdog."""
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
		_drumMeniu("hds_loc_inregistrari"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Locul înregistrărilor</title>
<style>__STIL_COMUN__
  main{max-width:820px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:.95rem;margin:0 0 10px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .loc{font-size:1.05rem;line-height:1.45;margin:0;}
  .loc.rau{color:#ffb4a8;}
  .loc.intrebare{color:var(--text);font-weight:600;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  button.verde{background:var(--verde);border-color:var(--verde);color:#fff;}
  button:disabled{opacity:.5;cursor:default;}
  .nume-media{display:block;margin-top:8px;font-size:.85rem;color:var(--text-slab);}
  .nume-media select{display:block;max-width:100%;min-height:44px;margin-top:4px;padding:6px 10px;border:1px solid var(--bordura);border-radius:8px;background:#242a33;color:var(--text);font:inherit;}
  table{width:100%;border-collapse:collapse;font-size:.92rem;}
  td,th{padding:8px 6px;border-bottom:1px solid var(--bordura);text-align:left;vertical-align:middle;}
  th{color:var(--text-slab);font-weight:normal;}
  td.actiune{text-align:right;width:1%;white-space:nowrap;}
  td.nume{overflow-wrap:break-word;}
  tr.discul.cu-raspuns td{border-bottom:0;}
  tr.raspuns td{padding-top:0;}
  .mic{color:var(--text-slab);font-size:.85rem;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;}
  tr.raspuns .mesaj{margin:0;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  @media (max-width:560px){
    #tabel thead{display:none;}
    #tabel, #tabel tbody, #tabel tr, #tabel td{display:block;width:auto;}
    #tabel tr{padding:10px 0;border-bottom:1px solid var(--bordura);}
    #tabel tr.discul.cu-raspuns{border-bottom:0;padding-bottom:4px;}
    #tabel tr.raspuns{padding:0 0 10px;}
    #tabel td{border:0;padding:3px 0;text-align:left;}
    #tabel td.liber, #tabel td.stare{display:inline;}
    #tabel td.liber:not(:empty)::before{content:"Liber: ";color:var(--text-slab);}
    #tabel td.liber:not(:empty) + td.stare::before{content:" · ";color:var(--text-slab);}
    #tabel td.actiune{white-space:normal;padding-top:8px;}
    #tabel td.actiune button{width:100%;}
  }
</style>
</head>
<body>
<main>
<h1>Locul înregistrărilor</h1>
<p><button type="button" id="actualizeaza">Actualizează</button></p>
<p class="mesaj" id="incarcare">Se citesc discurile...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <h2>Unde se salvează</h2>
    <p class="loc" id="text"></p>
    <p class="nota" id="detaliu"></p>
  </section>
  <section class="card">
    <h2>Discurile conectate</h2>
    <p class="nota">Numele ales în /media se aplică la următoarea montare a discului.</p>
    <p class="nota ascuns" id="alege">Alege discul pe care se salvează înregistrările.</p>
    <p class="nota" id="fara">Nu este conectat niciun stick USB sau hard disk.</p>
    <table id="tabel"><thead><tr><th>Discul</th><th>Liber</th><th>Starea</th><th></th></tr></thead><tbody id="discuri"></tbody></table>
    <div id="mesaj" class="ascuns"></div>
    <p class="nota ascuns" id="notaFoloseste">„Folosește pentru înregistrări” face pe disc dosarul movie, dacă lipsește. Nu se șterge și nu se formatează nimic.</p>
  </section>
  <section class="card">
    <h2>Cum alege receptorul</h2>
    <p class="nota">La prima înregistrare (tasta roșie, pauză, o emisiune programată din ghid sau de aici), receptorul caută singur stick-urile și hard diskurile. Dacă e unul singur, îl folosește și face pe el dosarul movie. Dacă sunt mai multe, te întreabă o dată pe care și ține minte alegerea; dacă nu răspunzi până pornește o înregistrare programată, ia singur discul cu cel mai mult loc liber. Memoria internă a receptorului nu se folosește niciodată: e prea mică.</p>
    <p class="nota">Când imaginea pornește de pe un disc mare, el apare aici ca Discul de pornire și receptorul îl alege singur, dacă nu ai ales alt disc. Dosarul movie stă în afara imaginii, deci înregistrările rămân și după o actualizare.</p>
    <p class="nota">Când legi un hard disk și înregistrările stau încă pe un stick sau pe un card, într-un loc pe care nu l-ai ales tu, receptorul le mută singur pe hard disk și îți spune o dată. După ce alegi tu un loc, aici sau pe televizor, nu mai mută nimic singur.</p>
  </section>
  <section class="card ascuns" id="cardAnunturi">
    <h2>Ultimele discuri puse și scoase</h2>
    <p class="nota ascuns" id="faraAnunturi">De la pornirea receptorului nu a fost pus și nu a fost scos niciun stick, hard disk sau card.</p>
    <ul id="anunturi"></ul>
    <p><label><input type="checkbox" id="anuntPornit"> Anunț pe ecran când pui sau scoți o stocare</label></p>
    <p class="nota">Pe receptor anunțul apare peste orice meniu, iar tasta INFO sau EPG deschide detaliile și formatarea. În standby nu apare nimic.</p>
    <p class="mesaj ascuns" id="mesajAnunturi"></p>
  </section>
  <section class="card ascuns" id="cardNecitite">
    <h2>Discuri pe care receptorul nu le poate citi</h2>
    <ul id="necitite"></ul>
    <p class="nota">Verifică mai întâi mesajul discului. Pentru un disc fără sistem de fișiere, poți folosi Formatează din pagina Discurile. Formatarea șterge tot de pe el.</p>
  </section>
  <p class="nota">Locul fiecărui fel de înregistrare (programate, imediate, timeshift) se alege în <a data-cale="/recording-locations" href="/recording-locations" style="color:inherit">Locurile înregistrărilor</a>; formatarea și verificarea discurilor în <a data-cale="/disks" href="/disks" style="color:inherit">Discurile</a>.</p>
  <p class="nota">Același ecran este pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var CEAS = null;
// discul pentru care pagina aceasta a apasat „Folosește”: numai rezultatul lui se arata (lucrul in curs, oricum)
var CERUT = null;
// raspunsul imediat al cererii (trimisa, refuzata, receptorul nu raspunde): {punct, text, detaliu, eroare}
var RASPUNS = null;
// `timp` al pregatirii stiute cand s-a apasat „Folosește”: numai o pregatire pornita dupa cerere (alt timp) ii tine locul
var LUCRU_LA_CERERE = null;
var ULTIMA = null;
var ULTIMUL_MESAJ = "";
var NUME_RASPUNS = null;
var NUME_OCUPAT = null;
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
function inLucru(d){ return d.lucru && (d.lucru.stare === "in_lucru" || (d.lucru.stare === "gata" && !d.lucru.aplicat)); }
function lucruNou(l){ return !!l && l.timp !== LUCRU_LA_CERERE; }
function lucruNouPe(d, punct){ return !!d.lucru && d.lucru.punct === punct && lucruNou(d.lucru); }
function dinLucru(l){ return {text: l.text, detaliu: l.detaliu, eroare: l.stare === "eroare"}; }
// fraza simpla, apoi explicatia mai mica, separat
function raspunsHtml(loc, r){
  loc.textContent = "";
  var p = document.createElement("p"); p.className = "mesaj" + (r.eroare ? " eroare" : ""); p.textContent = r.text || "";
  loc.appendChild(p);
  if(r.detaliu){ var n = document.createElement("p"); n.className = "nota"; n.textContent = r.detaliu; loc.appendChild(n); }
}
// ce se arata langa un disc: raspunsul cererii de acum (trimisa, refuzata), apoi lucrul pe el pornit dupa cerere sau in
// curs (pornit de oriunde); o pregatire mai veche pe acelasi disc nu acopera refuzul
function raspunsPentru(d, punct){
  if(CERUT === punct && lucruNouPe(d, punct)){ return dinLucru(d.lucru); }
  if(RASPUNS && RASPUNS.punct === punct){ return RASPUNS; }
  if(d.lucru && d.lucru.punct === punct && (inLucru(d) || CERUT === punct)){ return dinLucru(d.lucru); }
  return null;
}
function alegereNumeMedia(k, ocupat){
  var info = k.nume_media;
  if(!info || !(info.alegeri || []).length){ return null; }
  var et = document.createElement("label"); et.className = "nume-media"; et.appendChild(document.createTextNode("Numele în /media"));
  var s = document.createElement("select");
  info.alegeri.forEach(function(a){ var o = document.createElement("option"); o.value = a[0]; o.textContent = a[1]; s.appendChild(o); });
  s.value = info.valoare || "";
  s.disabled = ocupat || NUME_OCUPAT !== null;
  s.addEventListener("change", function(){ schimbaNumeMedia(k, s.value); });
  et.appendChild(s);
  if(info.mesaj){ var m = document.createElement("div"); m.className = "nota"; m.textContent = info.mesaj; et.appendChild(m); }
  return et;
}
function eroareMontare(parinte, eroare){
  if(!eroare || !eroare.motiv){ return; }
  var mesaj = document.createElement("div"); mesaj.className = "nota eroare"; mesaj.textContent = eroare.motiv; parinte.appendChild(mesaj);
  if(!eroare.detalii){ return; }
  var detalii = document.createElement("details"); var titlu = document.createElement("summary"); titlu.textContent = "Detalii"; detalii.appendChild(titlu);
  var text = document.createElement("div"); text.className = "mic"; text.textContent = eroare.detalii; detalii.appendChild(text); parinte.appendChild(detalii);
}
function arata(d){
  ULTIMA = d;
  if(NUME_OCUPAT !== null && d.nume_lucru && !d.nume_lucru.in_lucru && d.nume_lucru.dispozitiv === NUME_OCUPAT){
    NUME_RASPUNS = {dispozitiv: NUME_OCUPAT, text: d.nume_lucru.message, detaliu: "", eroare: !d.nume_lucru.result, amanat: !!d.nume_lucru.amanat};
    NUME_OCUPAT = null;
  }
  if(NUME_RASPUNS && NUME_RASPUNS.amanat && (d.discuri || []).some(function(k){ return k.dispozitiv === NUME_RASPUNS.dispozitiv && k.nume_media && !k.nume_media.amanat; })){ NUME_RASPUNS = null; }
  $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
  $("text").textContent = d.text || "";
  $("text").classList.toggle("rau", !d.bun && !d.se_citeste && !d.intrebare);
  $("text").classList.toggle("intrebare", !!d.intrebare);
  $("alege").classList.toggle("ascuns", !d.intrebare);
  $("detaliu").textContent = d.detaliu || "";
  var corp = $("discuri"); corp.textContent = "";
  var ocupat = inLucru(d);
  var aratat = false;
  var butoane = 0;
  (d.discuri || []).forEach(function(k){
    var tr = document.createElement("tr"); tr.className = "discul";
    var n = document.createElement("td"); n.className = "nume"; n.textContent = k.nume;
    var mic = document.createElement("div"); mic.className = "mic"; mic.textContent = k.punct + (k.fel ? " (" + k.fel + ")" : "");
    n.appendChild(mic);
    if(k.fisa){ var fi = document.createElement("div"); fi.className = "mic"; fi.textContent = k.fisa; n.appendChild(fi); }
    eroareMontare(n, k.eroare_montare);
    var alegere = alegereNumeMedia(k, ocupat); if(alegere){ n.appendChild(alegere); }
    var l = document.createElement("td"); l.className = "liber"; l.textContent = k.liber_text ? (k.liber_text + " din " + k.total_text) : "";
    var s = document.createElement("td"); s.className = "stare"; s.textContent = k.stare;
    var a = document.createElement("td"); a.className = "actiune";
    if(k.bun !== false && !k.folosit){
      var b = document.createElement("button"); b.type = "button"; b.className = "verde";
      b.textContent = (ocupat && d.lucru.punct === k.punct) ? "Se pregătește..." : "Folosește pentru înregistrări";
      b.disabled = ocupat || NUME_OCUPAT !== null;
      b.addEventListener("click", function(){ foloseste(k); });
      a.appendChild(b);
      butoane++;
    }
    if(k.repara){
      // verificarea se face in pagina Discurile; aici numai drumul spre ea
      var rp = document.createElement("a"); rp.href = adresa("/disks?f=verificare"); rp.textContent = k.repara; rp.style.color = "inherit";
      a.appendChild(rp);
    }
    tr.appendChild(n); tr.appendChild(l); tr.appendChild(s); tr.appendChild(a); corp.appendChild(tr);
    var r = NUME_RASPUNS && NUME_RASPUNS.dispozitiv === k.dispozitiv ? NUME_RASPUNS : raspunsPentru(d, k.punct);
    if(r){
      aratat = true;
      tr.classList.add("cu-raspuns");
      var rr = document.createElement("tr"); rr.className = "raspuns";
      var td = document.createElement("td"); td.colSpan = 4; raspunsHtml(td, r);
      rr.appendChild(td); corp.appendChild(rr);
    }
  });
  var are = (d.discuri || []).length > 0;
  $("tabel").classList.toggle("ascuns", !are);
  $("fara").classList.toggle("ascuns", are);
  $("notaFoloseste").classList.toggle("ascuns", !butoane);
  var nc = $("necitite"); nc.textContent = "";
  (d.necitite || []).forEach(function(k){
    var li = document.createElement("li"); li.textContent = k.nume + (k.fisa ? ": " + k.fisa : "");
    eroareMontare(li, k.eroare_montare);
    if(k.disc && !(k.eroare_montare && k.eroare_montare.motiv)){
      // formatarea se face in pagina Discurile, cu intrebarea ei; aici numai drumul spre ea
      var a = document.createElement("a"); a.href = adresa("/disks?f=formatare"); a.textContent = "Formatează";
      a.style.color = "inherit"; a.style.marginLeft = "12px";
      li.appendChild(a);
    }
    nc.appendChild(li);
  });
  $("cardNecitite").classList.toggle("ascuns", !(d.necitite || []).length);
  arataAnunturi(d.anunturi);
  // discul apasat nu mai e in lista (scos intre timp): raspunsul sub discuri, adus in fata ochilor
  var sus = null;
  if(!aratat && CERUT !== null){
    // refuzul cererii de acum inaintea unei pregatiri mai vechi pe acelasi disc; numai o pregatire pornita dupa cerere il
    // inlocuieste
    if(RASPUNS && !lucruNouPe(d, CERUT)){ sus = RASPUNS; }
    else if(d.lucru && d.lucru.punct === CERUT && (lucruNou(d.lucru) || !RASPUNS)){ sus = dinLucru(d.lucru); }
  }
  if(!aratat && NUME_RASPUNS){ sus = NUME_RASPUNS; }
  var m = $("mesaj");
  m.classList.toggle("ascuns", !sus);
  if(sus){
    raspunsHtml(m, sus);
    if(sus.text !== ULTIMUL_MESAJ && m.scrollIntoView){ m.scrollIntoView({block: "nearest"}); }
  }
  ULTIMUL_MESAJ = sus ? sus.text : "";
  if(d.se_citeste || ocupat || NUME_OCUPAT !== null){ programeaza(250); }
  else if(CEAS){ clearTimeout(CEAS); CEAS = null; }
}
function arataAnunturi(a){
  $("cardAnunturi").classList.toggle("ascuns", !a);
  if(!a){ return; }
  var ul = $("anunturi"); ul.textContent = "";
  (a.ultimele || []).forEach(function(u){
    var li = document.createElement("li");
    var ora = document.createElement("span"); ora.className = "mic"; ora.textContent = u.ora + "  ";
    li.appendChild(ora);
    li.appendChild(document.createTextNode(u.text));
    if(u.fel === "numai_citire"){ li.style.fontWeight = "bold"; }
    li.style.whiteSpace = "pre-line"; li.style.margin = "0 0 8px";
    ul.appendChild(li);
  });
  $("faraAnunturi").classList.toggle("ascuns", !!(a.ultimele || []).length);
  $("anuntPornit").checked = !!a.pornit;
}
function schimbaAnunturi(){
  var q = new URLSearchParams(); q.set("pornit", $("anuntPornit").checked ? "1" : "0");
  var m = $("mesajAnunturi");
  cerere("/api/storage-notices", "POST", q).then(function(d){
    m.classList.remove("ascuns"); m.classList.toggle("eroare", !d.result);
    m.textContent = d.message || "";
    if(d.anunturi){ arataAnunturi(d.anunturi); }
  }).catch(function(){
    m.classList.remove("ascuns"); m.classList.add("eroare"); m.textContent = "Receptorul nu răspunde.";
  });
}
function programeaza(ms){ if(CEAS){ clearTimeout(CEAS); } CEAS = setTimeout(citeste, ms); }
function citeste(dinNou){
  return cerere("/api/storage" + (dinNou === true ? "?nou=1" : "")).then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi discurile."; return; }
    arata(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă este pornit și în aceeași rețea."; });
}
function foloseste(k){
  NUME_RASPUNS = null;
  var q = new URLSearchParams(); q.set("punct", k.punct);
  CERUT = k.punct;
  LUCRU_LA_CERERE = (ULTIMA && ULTIMA.lucru) ? ULTIMA.lucru.timp : null;
  RASPUNS = {punct: k.punct, text: "Se trimite...", detaliu: "", eroare: false};
  if(ULTIMA){ arata(ULTIMA); }
  cerere("/api/storage-use", "POST", q).then(function(d){
    RASPUNS = d.result ? null : {punct: k.punct, text: d.message || "Receptorul nu a putut porni pregătirea.", detaliu: "", eroare: true};
    if(d.discuri){ arata(d); } else { citeste(); }
  }).catch(function(){
    RASPUNS = {punct: k.punct, text: "Receptorul nu răspunde.", detaliu: "", eroare: true};
    if(ULTIMA){ arata(ULTIMA); }
  });
}
function schimbaNumeMedia(k, nume){
  var q = new URLSearchParams(); q.set("dispozitiv", k.dispozitiv); q.set("nume", nume); q.set("oferta", (k.nume_media || {}).oferta || "");
  NUME_OCUPAT = k.dispozitiv;
  NUME_RASPUNS = {dispozitiv: k.dispozitiv, text: "Se trimite...", detaliu: "", eroare: false};
  if(ULTIMA){ arata(ULTIMA); }
  cerere("/api/storage-name-media", "POST", q).then(function(d){
    if(!d.in_lucru){ NUME_OCUPAT = null; }
    NUME_RASPUNS = {dispozitiv: k.dispozitiv, text: d.message || "Numele nu se poate schimba acum.", detaliu: "", eroare: !d.result, amanat: !!d.amanat};
    if(d.discuri){ arata(d); } else { citeste(); }
  }).catch(function(){
    NUME_OCUPAT = null;
    NUME_RASPUNS = {dispozitiv: k.dispozitiv, text: "Receptorul nu răspunde.", detaliu: "", eroare: true};
    if(ULTIMA){ arata(ULTIMA); }
  });
}
// legaturile spre paginile vecine pastreaza cheia din adresa (modul ?token=)
Array.prototype.forEach.call(document.querySelectorAll("a[data-cale]"), function(a){ a.href = adresa(a.getAttribute("data-cale")); });
$("actualizeaza").addEventListener("click", function(){ citeste(true); });
$("anuntPornit").addEventListener("change", schimbaAnunturi);
citeste(true);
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
		N_("Locul înregistrărilor"),
		N_("Actualizează"),
		N_("Se citesc discurile..."),
		N_("Unde se salvează"),
		N_("Discurile conectate"),
		N_("Numele ales în /media se aplică la următoarea montare a discului."),
		N_("Alege discul pe care se salvează înregistrările."),
		N_("Nu este conectat niciun stick USB sau hard disk."),
		N_("Discul"),
		N_("Liber"),
		N_("Starea"),
		N_("„Folosește pentru înregistrări” face pe disc dosarul movie, dacă lipsește. Nu se șterge și nu "
			"se formatează nimic."),
		N_("Cum alege receptorul"),
		N_("La prima înregistrare (tasta roșie, pauză, o emisiune programată din ghid sau de aici), "
			"receptorul caută singur stick-urile și hard diskurile. Dacă e unul singur, îl folosește și face "
			"pe el dosarul movie. Dacă sunt mai multe, te întreabă o dată pe care și ține minte alegerea; "
			"dacă nu răspunzi până pornește o înregistrare programată, ia singur discul cu cel mai mult loc "
			"liber. Memoria internă a receptorului nu se folosește niciodată: e prea mică."),
		N_("Când imaginea pornește de pe un disc mare, el apare aici ca Discul de pornire și receptorul îl "
			"alege singur, dacă nu ai ales alt disc. Dosarul movie stă în afara imaginii, deci înregistrările "
			"rămân și după o actualizare."),
		N_("Când legi un hard disk și înregistrările stau încă pe un stick sau pe un card, într-un loc pe care nu l-ai ales tu, "
			"receptorul le mută singur pe hard disk și îți spune o dată. După ce alegi tu un loc, aici sau pe televizor, nu mai "
			"mută nimic singur."),
		N_("Ultimele discuri puse și scoase"),
		N_("De la pornirea receptorului nu a fost pus și nu a fost scos niciun stick, hard disk sau card."),
		N_("Anunț pe ecran când pui sau scoți o stocare"),
		N_("Pe receptor anunțul apare peste orice meniu, iar tasta INFO sau EPG deschide detaliile și formatarea. În standby nu apare nimic."),
		N_("Discuri pe care receptorul nu le poate citi"),
		N_("Verifică mai întâi mesajul discului. Pentru un disc fără sistem de fișiere, poți folosi Formatează din pagina Discurile. Formatarea șterge tot de pe el."),
		N_("Locul fiecărui fel de înregistrare (programate, imediate, timeshift) se alege în <a "
			"data-cale=\"/recording-locations\" href=\"/recording-locations\" style=\"color:inherit\">Locurile "
			"înregistrărilor</a>; formatarea și verificarea discurilor în <a data-cale=\"/disks\" "
			"href=\"/disks\" style=\"color:inherit\">Discurile</a>."),
		N_("Același ecran este pe televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("din"),
		N_("Se pregătește..."),
		N_("Folosește pentru înregistrări"),
		N_("Numele în /media"),
		N_("Detalii"),
		N_("Numele nu se poate schimba acum."),
		N_("Formatează"),
		N_("Receptorul nu a putut citi discurile."),
		N_("Receptorul nu răspunde. Verifică dacă este pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("Receptorul nu a putut porni pregătirea."),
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
