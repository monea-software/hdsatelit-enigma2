# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# montare_web.py: /mount-disks page, the pair for the "Disk mounting" screen on the TV
# (Screens/HdsMontareDiscuri.py). Same logic (Components/HdsMontareDiscuri.py): location of each disk in /media (hdd,
# usb, usb2.., mmc, label; persists after reboot), unmounting for safe removal, and remounting. GET /api/mount-disks
#   disks and current work POST /api/mount-disks-work?disc=<sdb1>&fel=loc&nume=<usb|gol>&oferta=<row
#   offer> chosen location, applied instantly POST /api/mount-disks-work?disc=<sdb1>&fel=demontare|montare 0.8.3
#   (MOW, by UID/UOT): location is chosen for the DISPLAYED
# disk. The row from /api/mount-disks has the offer field (UUID, link, and term of the read disk, see Harddisk.mediaNameInfo);
# the page sends it unchanged, and the backend refuses if the disk on sdb1 has changed in the meantime or the
# offer has expired. Missing offer results in an empty string (refusal), not None. No confirmation (nothing is
# lost); refusal (a recording or timeshift is writing to the disk, swap is on) comes with the reason, as on TV.
# Disk reading runs on a thread, with a term (HdsStocareDisc.cere); the page asks again while waiting. The file
# imports nothing from enigma2 at load time (PC tests provide module M). 0.7.8 (MDP): the disk from
# which the image boots comes without choices and without buttons, with its note (M.notaRand): why it remains mounted
# and where recordings are saved; its location and unmounting are refused in M.porneste, as on TV.

TERMEN_CITIRE_S = 3
MAX_DISC = 40
MAX_NUME = 40
MAX_OFERTA = 1024   # Same margin as Harddisk.mediaNameOfferValid (common parser cuts nothing).


def _t(text):
	from .meniu_comun_web import _t as t
	return t(text)


def N_(text):
	return text


def _c():
	from . import meniu_comun_web
	return meniu_comun_web


def _m(M=None):
	if M is not None:
		return M
	from Components import HdsMontareDiscuri
	return HdsMontareDiscuri


def _lucru(M):
	l = M.stareLucru()
	if l is None:
		return None
	return dict({"fel": l["fel"], "disc": l["dispozitiv"], "stare": l["stare"], "text": l["mesaj"]},
		**{k: l[k] for k in ("diagnostic", "dosar") if k in l})


CHEIE_CITIRE = ("montare-discuri-web",)


def stare(M=None, cere=None, citireTerminata=None):
	"""GET /api/mount-disks: {"result", "discuri": [...], "asteapta", "lucru"}."""
	M = _m(M)
	if cere is None:
		from Components.HdsStocareDisc import cere, stare as citireTerminata
	elif citireTerminata is None:
		citireTerminata = lambda cheie: None
	# 0.7.7 (DRG, darog69, Vu+ Duo4K, forum 789 #2619): reading result is kept for 1 s, and the page asks again after
	# 0.7 s; on a busy receiver, the second request came after the result had expired, a new reading started, and the page
	# remained at "Reading disks...". Reading finished between two requests is now taken before another starts.
	terminata = citireTerminata(CHEIE_CITIRE)
	rez = cere(CHEIE_CITIRE, M.lista, termen=TERMEN_CITIRE_S, varsta=1)
	if rez["stare"] == "asteapta" and terminata is not None and terminata.get("stare") == "gata":
		rez = terminata
	date = {"result": True, "discuri": [], "asteapta": False, "lucru": _lucru(M)}
	if rez["stare"] == "asteapta":
		date["asteapta"] = True
	elif rez["stare"] != "gata":
		date.update(result=False, message=_t("Discul nu răspunde la timp. Încearcă din nou."))
	else:
		repara = getattr(M, "reparaNecunoscute", None)
		if repara is not None:
			# Mounted disks that the manager does not know enter its list again (on the interface thread).
			repara(rez["valoare"] or [])
		nota = getattr(M, "notaRand", None)
		for r in rez["valoare"] or []:
			date["discuri"].append(dict(r, text_stare=M.textStare(r), nota=nota(r) if nota is not None else ""))
	return date


def lucru(argumente, M=None):
	"""POST /api/mount-disks-work: same work as on TV."""
	M = _m(M)
	fel = argumente.get("fel", "")
	disc = argumente.get("disc", "")
	nume = argumente.get("nume") if fel in (M.LOC, getattr(M, "RECUPERARE", "recuperare"), "copie_integrala") else None
	if fel == M.LOC and nume is None:
		return {"result": False, "message": _t("Alege un nume din listă."), "lucru": _lucru(M)}
	if fel == M.LOC:
		# Offer of the displayed row, unchanged; without it, an empty string, which the backend refuses (None would be the old contract).
		oferta = argumente.get("oferta")
		bun, mesaj = M.porneste(fel, disc, nume, oferta=oferta if isinstance(oferta, str) else "")
	else:
		bun, mesaj = M.porneste(fel, disc, nume)
	return {"result": bool(bun), "message": mesaj, "lucru": _lucru(M)}


def argumente(request):
	C = _c()
	rez = C.argumente(request, ("disc", "fel"), MAX_DISC)
	rez.update(C.argumente(request, ("nume",), MAX_NUME))
	rez.update(C.argumente(request, ("oferta",), MAX_OFERTA))
	return rez


def rute(baza, resource, M=None):
	"""({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class Stare(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class Lucru(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, lucru(argumente(request), M))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class Pagina(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			return _c().pagina(request, pagina)

	api = {
		b"mount-disks": Stare(),
		b"mount-disks-work": Lucru(),
	}
	return api, Pagina()


def pagina(stil, config_pagina):
	C = _c()
	return C.sablon(_traducePagina(PAGINA), stil, config_pagina, {"__DRUM_MENIU__": C.drumHtml("hds_montare_discuri")})


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Montarea discurilor</title>
<style>__STIL_COMUN__ __STIL_PAGINI__
  main{max-width:820px;margin:0 auto;}
  .disc{border-bottom:1px solid var(--bordura);padding:10px 0;}
  .disc:last-child{border-bottom:0;}
  .disc .nume{font-weight:600;overflow-wrap:anywhere;}
  .disc .mic{color:var(--text-slab);font-size:.85rem;overflow-wrap:anywhere;}
  .disc .camp{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;}
  .disc select{flex:1 1 180px;min-width:0;min-height:44px;}
  .ascuns{display:none;}
</style>
</head>
<body>
<main>
<h1>Montarea discurilor</h1>
<p class="mesaj" id="incarcare">Se citesc discurile...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <h2>Stick-urile, hard diskurile și cardurile</h2>
    <p class="nota" id="gol">Niciun hard disk și niciun stick USB găsit.</p>
    <div id="discuri"></div>
  </section>
  <p class="mesaj" id="mesaj"></p>
  <p class="nota">Locul ales se aplică pe loc și rămâne și după repornire. Dosarele înregistrărilor și locul ghidului TV merg după disc. Un disc demontat se poate scoate în siguranță; dacă nu-l scoți, rămâne demontat până la „Montează la loc” sau până la repornire.</p>
  <p class="nota">Același ecran este pe televizor, în __DRUM_MENIU__.</p>
</div>
</main>
<script>
__SCRIPT_COMUN__
var CEAS = null, SEMN = null, AFISATE = [];
function programeaza(f, ms){ if(CEAS){ clearTimeout(CEAS); } CEAS = setTimeout(f, ms); }
// oferta randului: [dispozitiv, UUID, legatura, termen, numar]; fiecare citire are termen si numar noi. Semnul listei tine
// numai discul (primele trei), ca lista sa nu se refaca la fiecare citire si alegerea deschisa sa nu se inchida.
function discOferta(o){
  try { var v = JSON.parse(o); if(Array.isArray(v)){ return v.slice(0, 3); } } catch(e){}
  return o;
}
function semnDiscuri(discuri){
  return discuri.map(function(k){
    var c = {}; Object.keys(k).forEach(function(x){ c[x] = x === "oferta" ? discOferta(k.oferta || "") : k[x]; }); return c;
  });
}
function trimite(k, fel, nume){
  var q = new URLSearchParams(); q.set("disc", k.dispozitiv); q.set("fel", fel);
  if(nume !== null){ q.set("nume", nume); q.set("oferta", k.oferta || ""); }
  mesaj("Se lucrează...");
  cerere("/api/mount-disks-work", "POST", q).then(function(d){ mesaj(d.message, !d.result); SEMN = null; citeste(); }).catch(nimicNuRaspunde);
}
function buton(text, apasat){
  var b = document.createElement("button"); b.type = "button"; b.textContent = text; b.addEventListener("click", apasat); return b;
}
function disc(k, ocupat, lucru){
  var div = document.createElement("div"); div.className = "disc";
  var n = document.createElement("div"); n.className = "nume"; n.textContent = k.nume + (k.marime ? "  " + k.marime : ""); div.appendChild(n);
  var m = document.createElement("div"); m.className = "mic"; m.textContent = (k.loc && k.loc_afisat ? k.text_stare.replace(k.loc, k.loc_afisat) : k.text_stare) + (k.sistem ? " (" + k.sistem + ")" : ""); div.appendChild(m);
  if(k.nota){ var o = document.createElement("div"); o.className = "mic"; o.textContent = k.nota; div.appendChild(o); }
  var camp = document.createElement("div"); camp.className = "camp";
  if(k.alegeri.length){
    var s = document.createElement("select"); s.setAttribute("aria-label", "Locul de montare");
    k.alegeri.forEach(function(a){ var o = document.createElement("option"); o.value = a[0]; o.textContent = a[0] ? a[1] : "Automat (primul nume liber)"; s.appendChild(o); });
    s.value = k.ales; s.disabled = ocupat;
    s.addEventListener("change", function(){ trimite(k, "loc", s.value); });
    camp.appendChild(s);
  }
  if(k.schimb_hdd){ var h = buton("Use /media/hdd (keep existing data)", function(){ trimite(k, "schimb_hdd", null); }); h.disabled = ocupat; camp.appendChild(h); }
  if(k.poate_demonta){ var b = buton("Demontează", function(){ trimite(k, "demontare", null); }); b.disabled = ocupat; camp.appendChild(b); }
  if(k.poate_monta){ var c = buton("Montează la loc", function(){ trimite(k, "montare", null); }); c.disabled = ocupat; camp.appendChild(c); }
  if(k.poate_recupera){ (k.destinatii_recuperare || []).forEach(function(d){
    var r = buton("Recuperează numai prin citire în %s".replace("%s", d[1]), function(){ trimite(k, "recuperare", d[0]); }); r.disabled = ocupat; camp.appendChild(r);
    var copy = buton("Copiază tot discul pe %s".replace("%s", d[1]), function(){ trimite(k, "copie_integrala", d[0]); });
    copy.disabled = ocupat; camp.appendChild(copy);
  }); }
  if(ocupat && lucru && lucru.fel === "recuperare" && lucru.disc === k.dispozitiv){ camp.appendChild(buton("Oprește recuperarea", function(){ trimite(k, "opreste_recuperare", null); })); }
  div.appendChild(camp);
  return div;
}
function arata(d){
  $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
  var ocupat = !!(d.lucru && d.lucru.stare === "in_lucru");
  if(ocupat){ mesaj(d.lucru.text); }
  var semn = JSON.stringify([semnDiscuri(d.discuri), ocupat]);
  if(semn !== SEMN){
    SEMN = semn; AFISATE = d.discuri;
    var c = $("discuri"); c.textContent = "";
    d.discuri.forEach(function(k){ c.appendChild(disc(k, ocupat, d.lucru)); });
    $("gol").classList.toggle("ascuns", d.discuri.length > 0);
  } else {
    // aceleasi discuri (acelasi UUID si aceeasi legatura): randul afisat ia termenul nou al ofertei lui; alt disc reface lista
    d.discuri.forEach(function(k, i){ AFISATE[i].oferta = k.oferta; });
  }
  if(!ocupat && d.lucru && SEMN_LUCRU !== d.lucru.text){ SEMN_LUCRU = d.lucru.text; mesaj(d.lucru.text, d.lucru.stare === "eroare"); }
  programeaza(citeste, ocupat ? 1000 : 4000);
}
var SEMN_LUCRU = null;
function citeste(){
  if(document.hidden){ programeaza(citeste, 4000); return; }
  cerere("/api/mount-disks").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi discurile."; programeaza(citeste, 5000); return; }
    if(d.asteapta){ programeaza(citeste, 700); return; }
    arata(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; programeaza(citeste, 10000); });
}
citeste();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
TEXTE_PAGINA = {
	"html": (
		N_("Montarea discurilor"),
		N_("Se citesc discurile..."),
		N_("Stick-urile, hard diskurile și cardurile"),
		N_("Niciun hard disk și niciun stick USB găsit."),
		N_("Locul ales se aplică pe loc și rămâne și după repornire. Dosarele înregistrărilor și locul ghidului TV merg "
			"după disc. Un disc demontat se poate scoate în siguranță; dacă nu-l scoți, rămâne demontat până la „Montează "
			"la loc” sau până la repornire."),
		N_("Același ecran este pe televizor, în __DRUM_MENIU__."),
	),
	"js": (
		N_("Se lucrează..."),
		N_("Locul de montare"),
		N_("Automat (primul nume liber)"),
		N_("Use /media/hdd (keep existing data)"),
		N_("Demontează"),
		N_("Montează la loc"),
		N_("Recuperează numai prin citire în %s"),
		N_("Copiază tot discul pe %s"),
		N_("Oprește recuperarea"),
		N_("Receptorul nu a putut citi discurile."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
