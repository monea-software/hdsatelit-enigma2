# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""TV Bluetooth pairing exposed through the authenticated web gateway."""
from . import meniu_comun_web as MC


def N_(text):
	return text


def _(text):
	import builtins
	return builtins.__dict__.get("_", lambda s: s)(text)


def rute(baza, resource):
	from Components.HdsBluetooth import manager

	class Stare(baza):
		def render_GET(self, request):
			return self._raspunde(request, manager.stare())

	class Comanda(baza):
		schimbaCeva = True

		def render_POST(self, request):
			args = MC.argumente(request, ("actiune", "id", "tip"), lung=40)
			return self._raspunde(request, manager.porneste(args.get("actiune", ""), args.get("id", ""), args.get("tip", "telecomanda")))

	# the film and IPTV sound in a headset, the same object as the row of the TV screen (Components/HdsBluetoothSunet.py)
	class StareSunet(baza):
		def render_GET(self, request):
			from Components import HdsBluetoothSunet as S
			S.sunet.porneste()
			s = S.sunet.stare()
			s.update(poate=S.poate(), nod=S.areNod(), eticheta=S.sunet.eticheta())
			return self._raspunde(request, s)

	class ComandaSunet(baza):
		schimbaCeva = True

		def render_POST(self, request):
			from Components import HdsBluetoothSunet as S
			args = MC.argumente(request, ("actiune", "adresa", "intarziere"))
			actiune = args.get("actiune", "")
			if actiune == "citeste":
				return self._raspunde(request, S.sunet.citeste())
			if actiune == "intarziere":
				try:
					return self._raspunde(request, S.sunet.intarziere(int(args.get("intarziere", "0"))))
				except ValueError:
					return self._raspunde(request, {"result": False, "message": ""})
			return self._raspunde(request, S.sunet.alege(args.get("adresa", "")))

	class Pagina(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from . import plugin as P
			if not P._esteAdresaLocala(P._adresaClient(request)):
				request.setResponseCode(403)
				return b""
			P._anteteHtml(request)
			secret, browser = P._sesiuneDinCerere(request)
			if browser is None:
				return P._PAGINA_ASOCIERE.encode("utf-8")
			cfg = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
			from .traducere_pagini import traduce
			return MC.sablon(traduce(PAGINA, TEXTE_PAGINA), P._STIL_COMUN, cfg).encode("utf-8")

	# BTF1512A: game controllers (Components/HdsControlere.py), same object as the screen on the TV
	class StareControlere(baza):
		def render_GET(self, request):
			from Components import HdsControlere as H
			H.porneste()
			m = H.manager()
			familie = MC.argumente(request, ("familie",), lung=20).get("familie") or m.familie_implicita()
			if familie not in dict(H.FAMILII):
				familie = m.familie_implicita()
			return self._raspunde(request, {"result": True, "familie": familie, "controlere": m.lista(),
				"familii": [{"id": f, "nume": _(n)} for f, n in H.FAMILII],
				"schimbat": m.profiluri.schimbat(familie),
				"actiuni": [{"id": a, "nume": e, "butoane": b} for a, e, b in m.tabel_actiuni(familie)],
				"invatare": m.stare_invatare()})

	class ComandaControlere(baza):
		schimbaCeva = True

		def render_POST(self, request):
			from Components import HdsControlere as H
			m = H.manager()
			args = MC.argumente(request, ("actiune", "familie", "tinta"), lung=20)
			actiune, familie, tinta = args.get("actiune", ""), args.get("familie", ""), args.get("tinta", "")
			if familie not in dict(H.FAMILII):
				return self._raspunde(request, {"result": False, "message": _("Controler necunoscut.")})
			if actiune == "invata" and m.invata(familie, tinta):
				return self._raspunde(request, {"result": True})
			if actiune == "renunta":
				m.renunta()
				return self._raspunde(request, {"result": True})
			if actiune == "fabrica":
				return self._raspunde(request, {"result": m.profiluri.fabrica(familie),
					"message": _("Am pus la loc profilul din fabrică.")})
			return self._raspunde(request, {"result": False, "message": _("Comandă necunoscută.")})

	return {b"bluetooth": Stare(), b"bluetooth-command": Comanda(), b"bluetooth-audio": StareSunet(),
		b"bluetooth-audio-command": ComandaSunet(), b"controllers": StareControlere(),
		b"controllers-command": ComandaControlere()}, Pagina()


PAGINA = """<!DOCTYPE html><html lang="ro"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Bluetooth</title>
<style>__STIL_COMUN__ __STIL_PAGINI__</style></head><body><main>
<h1>Bluetooth</h1><p><label>Alege dispozitivul <select id="tip"><option value="telecomanda">Telecomandă Bluetooth</option><option value="tastatura">Tastatură Bluetooth</option><option value="casti">Căști și boxe Bluetooth</option><option value="controler">Controler de jocuri (PlayStation 4/5, Xbox)</option></select></label></p>
<p>Pune dispozitivul în modul de asociere, apoi apasă Caută.</p>
<p>Vu+ BLE: ține AUDIO + MENU apăsate 5 secunde, apoi apasă Caută. TV POWER + OK configurează televizorul și volumul.</p>
<button type="button" id="cauta">Caută</button><p id="mesaj" role="status"></p><div id="lista"></div>
<section id="sunet" hidden><h2>Sunetul receptorului în cască Bluetooth</h2>
<p><select id="casca" aria-label="Sunetul receptorului în cască Bluetooth"></select></p><p><label>Întârzierea sunetului în cască (ms) <input type="number" id="intarziere" min="-300" max="300" step="20" value="0"></label></p><p id="mesajSunet" role="status"></p></section>
<section id="controlere" hidden><h2>Controlere de jocuri</h2>
<p>PS4: ține apăsate SHARE și PS până clipește repede lumina. PS5: ține apăsate CREATE și PS până clipește lumina din jurul touchpad-ului. Xbox: ține apăsat butonul mic de asociere de sus până clipește repede sigla. Apoi apasă Caută și alege controlerul. Pe cablu USB merge fără asociere.</p>
<p id="conectate"></p>
<p><label>Tastele pentru <select id="familie"></select></label> <button type="button" id="fabrica">Profilul din fabrică</button></p>
<p id="mesajControlere" role="status"></p><table id="tabelControlere"></table></section>
<p><a href="/input-devices">Repetarea tastelor</a> <a href="/remotes">Asocierea tastelor</a></p>
</main><script>__SCRIPT_COMUN__
function comanda(actiune, id){
  var q = new URLSearchParams(); q.set("actiune", actiune); q.set("tip", $("tip").value); if(id){q.set("id", id);}
  return cerere("/api/bluetooth-command", "POST", q).then(function(d){
    if(!d.result){$("mesaj").textContent = d.message || "";} citeste();
  }).catch(nimicNuRaspunde);
}
var ceas = null, citire = 0, eraOcupat = false;
function citeste(){
  var nr = ++citire;
  if(ceas){clearTimeout(ceas); ceas = null;}
  cerere("/api/bluetooth").then(function(s){
    if(nr !== citire){return;}
    if(!s.result){$("mesaj").textContent = s.message || ""; return;}
    $("mesaj").textContent = s.message || ""; $("cauta").disabled = s.ocupat;
    if(eraOcupat && !s.ocupat){reciteSunet();} eraOcupat = s.ocupat;
    $("lista").textContent = "";
    if($("tip").value === "casti"){ceas = setTimeout(citeste, s.ocupat ? 700 : 3000); return;}
    s.dispozitive.forEach(function(r){
      var p = document.createElement("p"), b = document.createElement("button"); b.type = "button";
      var stare = r.fara_nume ? (r.asociata ? "asociat" : "nou") : (r.asociata ? "asociată" : "nouă");
      b.textContent = r.nume + " - " + (r.conectata ? "legătură Bluetooth activă" : stare);
      b.disabled = s.ocupat; b.addEventListener("click", function(){comanda("asociaza", r.id);});
      p.appendChild(b);
      if(r.asociata){
        var sterge = document.createElement("button"); sterge.type = "button"; sterge.textContent = "Dezasociază";
        sterge.disabled = s.ocupat; sterge.addEventListener("click", function(){comanda("dezasociaza", r.id);}); p.appendChild(sterge);
      }
      $("lista").appendChild(p);
    });
    ceas = setTimeout(citeste, s.ocupat ? 700 : 3000);
  }).catch(nimicNuRaspunde);
}
var ceasSunet = null, alegeSunet = false, citireSunet = 0;
function citesteSunet(){
  var nr = ++citireSunet;
  if(ceasSunet){clearTimeout(ceasSunet); ceasSunet = null;}
  cerere("/api/bluetooth-audio").then(function(s){
    if(nr !== citireSunet){return;}
    if(!s.result || !s.poate){return;}
    $("sunet").hidden = $("tip").value !== "casti"; $("mesajSunet").textContent = s.message || "";
    var sel = $("casca");
    if(!alegeSunet){
      sel.textContent = "";
      var nu = document.createElement("option"); nu.value = ""; nu.textContent = "Nu"; sel.appendChild(nu);
      var gasit = !s.adresa;
      s.dispozitive.forEach(function(r){
        var o = document.createElement("option"); o.value = r.id; o.textContent = r.nume; sel.appendChild(o);
        if(r.id === s.adresa){gasit = true;}
      });
      if(!gasit){var a = document.createElement("option"); a.value = s.adresa; a.textContent = s.nume || s.adresa; sel.appendChild(a);}
      sel.value = s.adresa || "";
    }
    sel.disabled = s.ocupat;
    if(document.activeElement !== $("intarziere")){$("intarziere").value = s.intarziere || 0;}
    ceasSunet = setTimeout(citesteSunet, s.ocupat ? 700 : 3000);
  }).catch(nimicNuRaspunde);
}
$("casca").addEventListener("focus", function(){alegeSunet = true;});
$("casca").addEventListener("blur", function(){alegeSunet = false;});
$("casca").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("adresa", this.value); alegeSunet = false;
  cerere("/api/bluetooth-audio-command", "POST", q).then(function(d){
    if(!d.result){$("mesajSunet").textContent = d.message || "";} citesteSunet();
  }).catch(nimicNuRaspunde);
});
$("intarziere").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("actiune", "intarziere"); q.set("intarziere", this.value);
  cerere("/api/bluetooth-audio-command", "POST", q).then(citesteSunet).catch(nimicNuRaspunde);
});
$("cauta").addEventListener("click", function(){comanda("cauta");});
$("tip").addEventListener("change", function(){
  ++citire; ++citireSunet; $("lista").textContent = "";
  $("sunet").hidden = this.value !== "casti"; citeste(); reciteSunet();
});
var ceasControlere = null, familieAleasa = "";
function citesteControlere(){
  if(ceasControlere){clearTimeout(ceasControlere); ceasControlere = null;}
  if($("tip").value !== "controler"){$("controlere").hidden = true; return;}
  $("controlere").hidden = false;
  cerere("/api/controllers?familie=" + encodeURIComponent(familieAleasa)).then(function(s){
    if(!s.result){return;}
    familieAleasa = s.familie;
    var sel = $("familie");
    if(document.activeElement !== sel){
      sel.textContent = "";
      s.familii.forEach(function(f){var o = document.createElement("option"); o.value = f.id; o.textContent = f.nume; sel.appendChild(o);});
      sel.value = s.familie;
    }
    $("conectate").textContent = s.controlere.length ? "Conectat: " + s.controlere.map(function(c){return c.nume + " (" + (c.legatura === "bluetooth" ? "Bluetooth" : "cablu USB") + ")";}).join(", ") : "Niciun controler conectat.";
    var inv = s.invatare || {};
    if(inv.invata){$("mesajControlere").textContent = "Apasă pe controler butonul pe care îl vrei (încă " + inv.secunde + " s).";}
    var tab = $("tabelControlere"); tab.textContent = "";
    s.actiuni.forEach(function(a){
      var tr = document.createElement("tr"), t1 = document.createElement("td"), t2 = document.createElement("td"), t3 = document.createElement("td");
      t1.textContent = a.nume; t2.textContent = a.butoane.length ? a.butoane.join(", ") : "niciun buton";
      var b = document.createElement("button"); b.type = "button"; b.textContent = "Apasă butonul dorit"; b.disabled = !!inv.invata;
      b.addEventListener("click", function(){
        var q = new URLSearchParams(); q.set("actiune", "invata"); q.set("familie", familieAleasa); q.set("tinta", a.id);
        cerere("/api/controllers-command", "POST", q).then(citesteControlere).catch(nimicNuRaspunde);
      });
      t3.appendChild(b); tr.appendChild(t1); tr.appendChild(t2); tr.appendChild(t3); tab.appendChild(tr);
    });
    ceasControlere = setTimeout(citesteControlere, inv.invata ? 400 : 3000);
  }).catch(nimicNuRaspunde);
}
$("familie").addEventListener("change", function(){familieAleasa = this.value; citesteControlere();});
$("fabrica").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("actiune", "fabrica"); q.set("familie", familieAleasa);
  cerere("/api/controllers-command", "POST", q).then(function(d){$("mesajControlere").textContent = d.message || ""; citesteControlere();}).catch(nimicNuRaspunde);
});
$("tip").addEventListener("change", citesteControlere);
if(new URLSearchParams(location.search).get("tip") === "controler"){$("tip").value = "controler";}
familieAleasa = new URLSearchParams(location.search).get("familie") || "";
citesteControlere();
comanda("citeste");
function reciteSunet(){
  cerere("/api/bluetooth-audio-command", "POST", new URLSearchParams("actiune=citeste")).then(citesteSunet, citesteSunet);
}
reciteSunet();
</script></body></html>"""

TEXTE_PAGINA = {
	"html": (N_("Bluetooth"), N_("Telecomandă Bluetooth"), N_("Tastatură Bluetooth"), N_("Căști și boxe Bluetooth"),
		N_("Alege dispozitivul"), N_("Pune dispozitivul în modul de asociere, apoi apasă Caută."),
		N_("Vu+ BLE: ține AUDIO + MENU apăsate 5 secunde, apoi apasă Caută. TV POWER + OK configurează televizorul și volumul."),
		N_("Caută"), N_("Repetarea tastelor"), N_("Asocierea tastelor"),
		N_("Sunetul receptorului în cască Bluetooth"), N_("Întârzierea sunetului în cască (ms)"),
		N_("Controler de jocuri (PlayStation 4/5, Xbox)"), N_("Controlere de jocuri"), N_("Tastele pentru"),
		N_("Profilul din fabrică"),
		N_("PS4: ține apăsate SHARE și PS până clipește repede lumina. PS5: ține apăsate CREATE și PS până clipește lumina din jurul touchpad-ului. Xbox: ține apăsat butonul mic de asociere de sus până clipește repede sigla. Apoi apasă Caută și alege controlerul. Pe cablu USB merge fără asociere.")),
	"js": (N_("legătură Bluetooth activă"), N_("asociată"), N_("nouă"), N_("asociat"), N_("nou"),
		N_("Nu"), N_("Dezasociază"), N_("Conectat: "),
		N_("Niciun controler conectat."), N_("cablu USB"), N_("niciun buton"), N_("Apasă butonul dorit"),
		N_("Apasă pe controler butonul pe care îl vrei (încă ")),
}
