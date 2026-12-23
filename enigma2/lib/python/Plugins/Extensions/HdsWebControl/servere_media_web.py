# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# /media-servers (JLF1312A, 0.8.2): pair of the Menu > Settings > Network > Media servers screen (Screens/HdsServereMedia.py),
# with the same logic (Components/HdsServereMedia.py): server status, start/stop (first start brings the package from
# the feed), DLNA engine and folders. Common JSON gate requires POST and CSRF for changes.


def N_(text):
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _motor():
	from Components import HdsServereMedia
	return HdsServereMedia


def _arg(request, nume, maxim=300):
	v = (request.args.get(nume.encode("ascii")) or [b""])[0][:maxim * 4]
	return v.decode("utf-8", "replace")[:maxim]


def rute(baza, resource, M=None):
	M = M or _motor()

	class Stare(baza):
		def render_GET(self, request):
			d = M.starePublica()
			d["result"] = True
			return self._raspunde(request, d)

	class Schimba(baza):
		schimbaCeva = True

		def render_POST(self, request):
			actiune = _arg(request, "action", 20)
			id_ = _arg(request, "id", 20)
			ok, mesaj = False, ""
			if actiune == "toggle":
				ok, mesaj = M.comuta(id_)
			elif actiune == "engine":
				ok = M.schimbaMotorDlna(_arg(request, "engine", 20))
			elif actiune == "folders":
				fel = _arg(request, "kind", 20)
				if fel in M.FELURI_DOSARE:
					cale = _arg(request, "path", 300).strip()
					M.puneDosare(fel, [cale] if cale else [])
					ok = True
			return self._raspunde(request, dict(M.starePublica(), result=bool(ok), message=mesaj))

	class Pagina(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from .meniu_comun_web import pagina
			return pagina(request, pagina_text)
	return {b"media-servers": Stare(), b"media-servers-set": Schimba()}, {b"media-servers": Pagina()}


def pagina_text(stil, configurare):
	from .meniu_comun_web import SCRIPT_COMUN, STIL_PAGINI
	text = _traducePagina(PAGINA)
	return text.replace("__STIL__", stil + STIL_PAGINI).replace("__SCRIPT__", SCRIPT_COMUN).replace("__CONFIG__", configurare)


PAGINA = """<!doctype html>
<html lang="ro"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Servere media</title><style>__STIL__</style></head><body><main>
<h1>Servere media</h1>
<p>Receptorul devine serverul filmelor și al muzicii din casă. Prima pornire a unui server îl instalează singură.</p>
<div id="servere"></div>
<section class="card"><h2>Motorul DLNA</h2><select id="motor"><option value="minidlna">MiniDLNA (mic, implicit)</option><option value="gerbera">Gerbera (mai multe funcții)</option></select></section>
<section class="card"><h2>Dosarele</h2><p>Gol = dosarele găsite singure (movie, music, picture de pe discuri și stickuri).</p>
<label for="video">Filme</label><input id="video" placeholder="/media/hdd/movie"><button data-fel="video">Salvează</button>
<label for="muzica">Muzică</label><input id="muzica" placeholder="/media/hdd/music"><button data-fel="muzica">Salvează</button>
<label for="poze">Poze</label><input id="poze" placeholder="/media/hdd/picture"><button data-fel="poze">Salvează</button></section>
<p id="mesaj" role="status" aria-live="polite"></p></main>
<script>__SCRIPT__
var CUVINTE={pornit:"Oprește",oprit:"Pornește",cazut:"Pornește",lipsa:"Instalează și pornește"};
var initial=true;
function arata(d){
  var c=$("servere");c.textContent="";
  if(!(d.servere||[]).length){var g=document.createElement("p");g.textContent=d.nimic||"";c.appendChild(g);}
  (d.servere||[]).forEach(function(s){
    var sec=document.createElement("section");sec.className="card";
    var h=document.createElement("h2");h.textContent=s.titlu;sec.appendChild(h);
    var p=document.createElement("p");p.textContent=s.descriere;sec.appendChild(p);
    var st=document.createElement("p");st.textContent=s.text_stare;sec.appendChild(st);
    var n=document.createElement("p");
    if(s.adresa && s.stare==="pornit"){var a=document.createElement("a");a.href=s.adresa.replace("hdsatelit.local",location.hostname);a.textContent=s.adresa;a.target="_blank";n.appendChild(a);}
    else{n.textContent=s.nota;}
    sec.appendChild(n);
    if(s.disponibil && CUVINTE[s.stare]){
      var b=document.createElement("button");b.textContent=CUVINTE[s.stare];b.disabled=!!d.ocupat;
      b.addEventListener("click",function(){trimite({action:"toggle",id:s.id});});sec.appendChild(b);
    }
    c.appendChild(sec);
  });
  $("motor").value=d.motor_dlna||"minidlna";
  if(initial){initial=false;["video","muzica","poze"].forEach(function(f){$(f).value=((d.dosare||{})[f]||{}).alese&&d.dosare[f].alese[0]||"";});}
  if(d.mesaj){mesaj(d.mesaj,!!d.eroare);}
}
function trimite(o){var q=new URLSearchParams();Object.keys(o).forEach(function(k){q.set(k,o[k]);});
  return cerere("/api/media-servers-set","POST",q).then(function(d){if(d.message){mesaj(d.message,!d.result);}arata(d);}).catch(nimicNuRaspunde);}
function citeste(){cerere("/api/media-servers").then(arata).catch(nimicNuRaspunde);}
$("motor").addEventListener("change",function(){trimite({action:"engine",engine:$("motor").value});});
Array.prototype.forEach.call(document.querySelectorAll("button[data-fel]"),function(b){
  b.addEventListener("click",function(){var f=b.getAttribute("data-fel");trimite({action:"folders",kind:f,path:$(f).value});});});
citeste();setInterval(citeste,3000);
</script></body></html>"""


TEXTE_PAGINA = {
	"html": (
		N_("Servere media"),
		N_("Receptorul devine serverul filmelor și al muzicii din casă. Prima pornire a unui server îl instalează singură."),
		N_("Motorul DLNA"), N_("MiniDLNA (mic, implicit)"), N_("Gerbera (mai multe funcții)"), N_("Dosarele"),
		N_("Gol = dosarele găsite singure (movie, music, picture de pe discuri și stickuri)."),
		N_("Filme"), N_("Muzică"), N_("Poze"), N_("Salvează"),
	),
	"js": (
		N_("Oprește"), N_("Pornește"), N_("Instalează și pornește"),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
