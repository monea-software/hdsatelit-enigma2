# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Perechea web a ecranului „Tunerele calculatorului” (Screens/HdsTunerePC.py, Components/HdsTunerePC.py; PCP1312A 15.12.2026):
aceeasi lista de placi, acelasi raport si acelasi „Repara automat” (pe HD Satelit Linux cererea de parola apare pe calculator)."""
import html
import json
import threading

from Components import HdsTunerePC as T

_LUCRU = {"ruleaza": False, "text": ""}


def stare():
	placi = T.gaseste()
	sistem = T.sistemPC()
	r = T.reparatie(placi, sistem or "linux") if placi else {"comanda": None, "text": ""}
	return {"result": True, "sistem": sistem, "placi": [dict(p, text_stare=T.textStare(p)) for p in placi],
		"poate_repara": sistem == "linux" and bool(r.get("comanda")), "reparatie": r.get("text", ""),
		"lucru": dict(_LUCRU)}


def _repara():
	placi = T.gaseste()
	r = T.reparatie(placi, T.sistemPC() or "linux")
	if not r.get("comanda"):
		return {"result": False, "message": r["text"]}
	if _LUCRU["ruleaza"]:
		return {"result": False, "message": T._("Repararea rulează deja.")}
	_LUCRU.update(ruleaza=True, text=r["text"])

	def lucreaza():
		bun, text = T.ruleazaReparatia(r)
		_LUCRU.update(ruleaza=False, text=(T._("Gata: tunerele merg.") if bun and not T.probleme(T.gaseste()) else
			T._("Am pus ce lipsea, dar placa tot nu e pregătită: scoate-o și bag-o din nou sau repornește calculatorul.") if bun else
			T._("Nu a mers: %s") % text))
	threading.Thread(target=lucreaza, name="HdsTunerePCWeb", daemon=True).start()
	return {"result": True, "message": r["text"]}


def rute(baza, resource):
	class StareResource(baza):
		def render_GET(self, request):
			if not T.sistemPC():
				return self._eroare(request, T._("Tunerele calculatorului sunt numai pe HD Satelit OS și HD Satelit Linux."), 404)
			return self._raspunde(request, stare())

	class RaportResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			bun, text = T.trimiteRaport(T.gaseste())
			return self._raspunde(request, {"result": bun, "message": text})

	class ReparaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			return self._raspunde(request, _repara())

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from . import plugin as P
			if not T.sistemPC():
				request.setResponseCode(404)
				return T._("Tunerele calculatorului sunt numai pe HD Satelit OS și HD Satelit Linux.").encode("utf-8")
			P._anteteHtml(request)
			if P.PARAM_JETON in request.args and P._jetonValid(request):
				cfg = P._configPanou("", P._jetonConfigurat(), "")
			else:
				secret, browser = P._sesiuneDinCerere(request)
				if browser is None:
					return P._PAGINA_ASOCIERE.encode("utf-8")
				cfg = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
			return pagina_text(P._STIL_COMUN, cfg).encode("utf-8")
	return {b"computer-tuners": StareResource(), b"computer-tuners-report": RaportResource(),
		b"computer-tuners-repair": ReparaResource()}, PaginaResource()


def pagina_text(stil="", config_pagina="{}"):
	t = lambda s: html.escape(T._(s))
	texte = {"merg": T._("%(n)d plăci găsite, %(b)d merg."), "niciuna": T._("Nicio placă de tuner în calculator. Bagi placa (PCI, PCIe sau USB) și lista se reface singură."),
		"driver": T._("Driver"), "modul": T._("Modulul potrivit"), "tunere": T._("Tunere"), "firmware": T._("Firmware lipsă"),
		"legatura": T._("Driverul producătorului")}
	return PAGINA.replace("__STIL__", stil).replace("__CONFIG__", config_pagina).replace("__TITLU__", t("Tunerele calculatorului")) \
		.replace("__RAPORT__", t("Trimite raportul")).replace("__REPARA__", t("Repară automat")).replace("__CAUTA__", t("Caută din nou")) \
		.replace("__TEXTE__", json.dumps(texte).replace("<", "\\u003c"))


PAGINA = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLU__</title>
<style>__STIL__
main{max-width:980px;margin:24px auto;padding:24px;background:var(--panou,#171e31);border-radius:16px;color:var(--text,#f2f4f8)}
h1{font-size:1.55rem;margin:0 0 18px}.placa{padding:12px 0;border-bottom:1px solid var(--bordura,#35415c)}.placa b{display:block}
.stare{color:#e3ba65}.stare.merge{color:#6fcf97}.det{opacity:.8;font-size:.92rem;overflow-wrap:anywhere}
.butoane{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}button{font:inherit;padding:10px 16px;border:1px solid var(--bordura,#35415c);border-radius:8px;background:var(--fundal,#10162a);color:inherit;cursor:pointer}
button[hidden]{display:none}#mesaj{min-height:1.5em;color:#e3ba65}@media(max-width:600px){main{margin:0;padding:16px}}</style></head>
<body><main><h1>__TITLU__</h1><p id="nota"></p><section id="placi"></section>
<div class="butoane"><button id="raport">__RAPORT__</button><button id="repara" hidden>__REPARA__</button><button id="cauta">__CAUTA__</button></div>
<p id="mesaj" role="status"></p></main>
<script>
const CFG=__CONFIG__, TX=__TEXTE__;
function url(p){return CFG.jeton?p+(p.includes('?')?'&':'?')+'token='+encodeURIComponent(CFG.jeton):p;}
async function cere(p,m){let h={};if(CFG.csrf)h['X-HDS-CSRF']=CFG.csrf;let r=await fetch(url(p),{method:m||'GET',credentials:'same-origin',cache:'no-store',headers:h});if(r.status===401){location.href='/';return null;}return r.json();}
function esc(s){let d=document.createElement('div');d.textContent=s==null?'':String(s);return d.innerHTML;}
async function arata(){let d=await cere('/api/computer-tuners');if(!d)return;let ps=d.placi||[];
let bune=ps.filter(p=>p.stare==='merge').length;document.getElementById('nota').textContent=ps.length?TX.merg.replace('%(n)d',ps.length).replace('%(b)d',bune):TX.niciuna;
document.getElementById('placi').innerHTML=ps.map(p=>'<div class="placa"><b>'+esc([p.producator,p.model].filter(Boolean).join(' ')||p.id)+' ['+esc(p.fel||'?')+', '+esc(p.magistrala.toUpperCase())+']</b>'
+'<span class="stare'+(p.stare==='merge'?' merge':'')+'">'+esc(p.text_stare)+'</span><div class="det">'+esc(p.id)+' · '+esc(TX.driver)+': '+esc(p.driver||'-')+' · '+esc(TX.modul)+': '+esc(p.modul||'-')
+(p.tunere.length?' · '+esc(TX.tunere)+': '+esc(p.tunere.join(', ')):'')+(p.firmware.length?' · '+esc(TX.firmware)+': '+esc(p.firmware.join(', ')):'')
+(p.legatura?' · '+esc(TX.legatura)+': <a href="'+esc(p.legatura)+'" target="_blank" rel="noopener">'+esc(p.legatura)+'</a>':'')+'</div></div>').join('');
document.getElementById('repara').hidden=!d.poate_repara;if(d.lucru&&d.lucru.text)document.getElementById('mesaj').textContent=d.lucru.text;}
async function apasa(p){try{let d=await cere(p,'POST');if(d)document.getElementById('mesaj').textContent=d.message||'';}catch(e){document.getElementById('mesaj').textContent=String(e);}arata();}
document.getElementById('raport').onclick=()=>apasa('/api/computer-tuners-report');
document.getElementById('repara').onclick=()=>apasa('/api/computer-tuners-repair');
document.getElementById('cauta').onclick=arata;
arata();setInterval(()=>{if(!document.hidden)arata();},5000);
</script></body></html>"""
