# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Aceeasi lucrare ca pe televizor. Poarta JSON comuna cere POST si CSRF.
def N_(text):
	return text


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def _motor():
	from Components import HdsParteaDoua
	return HdsParteaDoua


def rute(baza, resource, P=None):
	P = P or _motor()
	class Stare(baza):
		def render_GET(self, request):
			return self._raspunde(request, dict(P.starePublica(), result=True))

	class Porneste(baza):
		schimbaCeva = True
		def render_POST(self, request):
			punct = (request.args.get(b"punct") or [b""])[0].decode("utf-8", "replace")
			ident = (request.args.get(b"ident") or [b""])[0].decode("utf-8", "replace") or None
			d = P.starePublica()
			if d.get("in_pregatire") or not d.get("descris"):
				return self._raspunde(request, {"result": False, "message": _t("Alege un stick disponibil.")})
			if d.get("montat"):
				if punct or ident:
					return self._raspunde(request, {"result": False, "message": _t("Stickul ales nu mai este disponibil sau nu are loc.")})
				punct, ident = None, None
			elif not ident or not P.alegereDisponibila(d, punct, ident):
				return self._raspunde(request, {"result": False, "message": _t("Stickul ales nu mai este disponibil sau nu are loc.")})
			ok = P.lucrare.porneste(punct, ident=ident)
			return self._raspunde(request, dict(P.starePublica(), result=ok,
				message=_t("Operatia a pornit.") if ok else _t("Alta operatie este in lucru sau interfata trebuie repornita.")))

	class Pagina(resource.Resource):
		isLeaf = True
		def render_GET(self, request):
			from .meniu_comun_web import pagina
			return pagina(request, pagina_text)
	return {b"part-two": Stare(), b"part-two-start": Porneste()}, Pagina()


def pagina_text(stil, configurare):
	from .meniu_comun_web import SCRIPT_COMUN, STIL_PAGINI
	text = _traducePagina(PAGINA)
	return text.replace("__STIL__", stil + STIL_PAGINI).replace("__SCRIPT__", SCRIPT_COMUN).replace("__CONFIG__", configurare)


PAGINA = """<!doctype html>
<html lang="ro"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Partea a doua pe stick</title><style>__STIL__</style></head><body><main>
<h1>Partea a doua pe stick</h1>
<section class="card"><p id="stare">Se citeste starea...</p><p id="limita"></p><p id="necesar"></p>
<label for="stick" id="eticheta">Stick USB</label><select id="stick"></select>
<p id="spatiu"></p><button id="porneste">Instaleaza / actualizeaza</button></section>
<p id="mesaj" role="status" aria-live="polite"></p></main>
<script>__SCRIPT__
var ultima = null, trimitere = false;
function arata(d){
  ultima=d;
  $("stare").textContent=d.mesaj || (d.montat ? "Stick montat" : "Niciun stick legat");
  $("limita").textContent=d.limita || "";
  $("necesar").textContent=d.explicatie_stick || "";
  var select=$("stick"), ales=select.value;
  select.textContent="";
  (d.candidati || []).forEach(function(c){
    var o=document.createElement("option");o.value=c.punct;
    o.textContent=c.punct+" ("+c.liber_mib+" "+"MiB liberi"+")";select.appendChild(o);
  });
  if(Array.from(select.options).some(function(o){return o.value===ales;})){select.value=ales;}
  select.hidden=!!d.legat || !d.descris || !!d.stick_unic;$("eticheta").hidden=select.hidden;
  $("spatiu").hidden=!!d.legat || !d.descris;$("porneste").hidden=!d.descris;
  $("spatiu").textContent="Se folosesc "+(d.marime_mib || 1024)+" MiB pe stick, fara stergerea fisierelor existente.";
  $("porneste").disabled=trimitere || !!d.ocupat || !d.descris || (!d.montat && (!!d.legat || !(d.candidati || []).length));
  $("porneste").textContent=d.ocupat ? "Asteapta..." : (d.montat ? "Actualizeaza partea a doua" : (d.actiune_unic || "Instaleaza pe stick"));
}
function citeste(){cerere("/api/part-two").then(arata).catch(nimicNuRaspunde);}
$("porneste").addEventListener("click",function(){
  if(!ultima || $("porneste").disabled){return;}
  var q=new URLSearchParams();
  if(!ultima.montat){
    var c=ultima.stick_unic || (ultima.candidati || []).find(function(x){return x.punct===$("stick").value;});
    if(!c){return;}
    if(!ultima.stick_unic && !window.confirm("Folosesc spațiu pe stickul %s pentru limbile suplimentare? Fișierele existente rămân.".replace("%s",c.punct)+"\\n\\n"+(ultima.explicatie_stick || ""))){return;}
    q.set("punct",c.punct);if(c.ident){q.set("ident",c.ident);}
  }
  trimitere=true;
  $("porneste").disabled=true;
  cerere("/api/part-two-start","POST",q).then(function(d){trimitere=false;mesaj(d.message,!d.result);citeste();}).catch(function(e){trimitere=false;nimicNuRaspunde(e);citeste();});
});
citeste();setInterval(citeste,3000);
</script></body></html>"""


TEXTE_PAGINA = {
	"html": (
		N_("Partea a doua pe stick"), N_("Se citeste starea..."), N_("Stick USB"),
		N_("Instaleaza / actualizeaza"),
	),
	"js": (
		N_("Stick montat"), N_("Niciun stick legat"), N_("MiB liberi"),
		N_("Se folosesc"), N_("MiB pe stick, fara stergerea fisierelor existente."),
		N_("Asteapta..."), N_("Actualizeaza partea a doua"), N_("Instaleaza pe stick"),
		N_("Folosesc spațiu pe stickul %s pentru limbile suplimentare? Fișierele existente rămân."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Sablonul in limba receptorului; fara pachetul HdsWebControl (probele de pe PC), sablonul ca atare."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
