# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Pagina web a retelei Wi-Fi a receptorului (/receiver-wifi), pereche cu Meniu > Retea & Internet > Reteaua Wi-Fi a
receptorului (Screens/HdsReteaWifiReceptor.py), si fereastra de logare a acelei retele (portal): verificarile de
internet ale telefoanelor legate la receptor primesc pagina afisajului (/display), ca telefonul s-o deschida singur.
Lucrul il face Components/HdsReteaWifiReceptor.py (HSP1512A, 0.8.2)."""
import builtins


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


def _client(request):
	try:
		a = request.getClientAddress()
		return getattr(a, "host", None)
	except Exception:
		try:
			return request.getClientIP()
		except Exception:
			return None


def portal(request):
	"""Din _CerereHds.process, pentru ORICE cerere, inaintea rutelor. True daca cererea era o verificare de internet
	venita din reteaua receptorului si a primit raspunsul ei (pagina afisajului sau „are internet”)."""
	from Components import HdsReteaWifiReceptor as R
	if not R.activa():
		return False
	cale = request.path.decode("latin-1", "replace") if isinstance(request.path, bytes) else (request.path or "")
	gazda = request.getHeader(b"host") or b""
	gazda = gazda.decode("latin-1", "replace") if isinstance(gazda, bytes) else gazda
	rez = R.lucrator.portal(cale, gazda, _client(request))
	if rez is None:
		return False
	request.site = request.channel.site
	request.setHeader(b"cache-control", b"no-store, no-cache, must-revalidate")
	request.setHeader(b"connection", b"close")
	if rez[0] == "logare":
		# 302 = „retea cu logare”: Android, iOS si Windows deschid singure adresa din Location
		request.setResponseCode(302)
		request.setHeader(b"location", rez[1].encode("ascii"))
		request.setHeader(b"content-type", b"text/html; charset=utf-8")
		request.write(('<!doctype html><meta http-equiv="refresh" content="0;url=%s"><a href="%s">HD Satelit</a>'
			% (rez[1], rez[1])).encode("ascii"))
	else:
		cod, tip, corp = rez[1]
		request.setResponseCode(cod)
		request.setHeader(b"content-type", tip)
		if corp:
			request.write(corp)
	request.finish()
	return True


def rute(baza, resource):
	from Components import HdsReteaWifiReceptor as R
	from . import vpn_web as V

	class Stare(baza):
		def render_GET(self, request):
			st = R.lucrator.stare()
			st["mesaj"] = R.text(st)
			st["qr_matrice"] = _matrice(st["qr"]) if st["poate"] and st["qr"] else []
			return self._raspunde(request, st)

	class Actiune(baza):
		schimbaCeva = True

		def render_POST(self, request):
			actiune = V._arg(request, "action", 20)
			ok = actiune in ("porneste", "opreste", "parola", "internet") and R.lucrator.cere(actiune)
			return self._raspunde(request, dict(result=bool(ok)))

	class Pagina(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from .meniu_comun_web import pagina
			return pagina(request, continut)
	return {b"receiver-wifi": Stare(), b"receiver-wifi-action": Actiune()}, {b"receiver-wifi": Pagina()}


def _matrice(text):
	try:
		from Components.HdsQr import matrice
		return ["".join("1" if v else "0" for v in rand) for rand in matrice(text)]
	except Exception:
		return []


def continut(stil, config_pagina):
	import json
	texte = dict(titlu=_("Rețeaua Wi-Fi a receptorului"), nume=_("Numele rețelei"), parola=_("Parola"),
		porneste=_("Pornește"), opreste=_("Oprește"), parola_noua=_("Parolă nouă"),
		internet=_("Împarte internetul"), da=_("Yes"), nu=_("No"),
		pas1=_("1. Pe telefon sau tabletă scanează codul cu camera (sau alege rețeaua și scrie parola)."),
		pas2=_("2. După conectare telefonul deschide singur afișajul receptorului."),
		web=_("Interfața web: %s"), aparate=_("Aparate legate"),
		eroare=_("Operația nu a pornit. Așteaptă operația în curs și încearcă din nou."))
	return '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title></title><style>''' + stil + '''
.hw-mare{font-size:2.2em;font-weight:bold;letter-spacing:.04em;margin:.1em 0 .5em}.hw-et{opacity:.8;margin:0}
.hw-rand{display:flex;flex-wrap:wrap;gap:1.5em;align-items:flex-start}.hw-qr{background:#fff;padding:12px;border-radius:8px}
.hw-bt button{margin:.3em .4em .3em 0}</style></head>
<body><main><h1 id="titlu"></h1><p id="stare"></p>
<div class="hw-rand"><div id="date"><p class="hw-et" id="et_nume"></p><p class="hw-mare" id="nume"></p>
<p class="hw-et" id="et_parola"></p><p class="hw-mare" id="parola"></p></div><canvas class="hw-qr" id="qr" width="10" height="10"></canvas></div>
<p class="hw-bt"><button id="comuta"></button><button id="parola_noua"></button><button id="internet"></button></p>
<p id="pasi"></p><p id="internet_text"></p><ul id="aparate"></ul></main><script>
const CONFIG=''' + config_pagina + ''', TXT=''' + json.dumps(texte, ensure_ascii=False).replace("<", "\\u003c") + ''';
const $=id=>document.getElementById(id);let closed=false,ultim='';
document.title=TXT.titlu;$('titlu').textContent=TXT.titlu;$('et_nume').textContent=TXT.nume;$('et_parola').textContent=TXT.parola;
$('parola_noua').textContent=TXT.parola_noua;
function qr(m){const c=$('qr');if(!m.length){c.style.display='none';return;}c.style.display='';const p=Math.max(3,Math.floor(260/(m.length+8)));
c.width=c.height=(m.length+8)*p;const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.fillStyle='#000';
m.forEach((r,y)=>{for(let x=0;x<r.length;x++)if(r[x]==='1')g.fillRect((x+4)*p,(y+4)*p,p,p);});}
async function read(){try{const r=await fetch('/api/receiver-wifi',{cache:'no-store'});if(!r.ok)throw Error();const s=await r.json();
$('stare').textContent=s.mesaj;$('date').style.display=s.poate?'':'none';$('nume').textContent=s.ssid;$('parola').textContent=s.parola;
const k=s.qr_matrice.join('');if(k!==ultim){ultim=k;qr(s.qr_matrice);}
$('comuta').textContent=s.pornita?TXT.opreste:TXT.porneste;$('internet').textContent=TXT.internet+': '+(s.internet?TXT.da:TXT.nu);
$('internet').style.display=s.internet_posibil?'':'none';for(const b of ['comuta','parola_noua','internet']){const ok=s.poate||(b==='comuta'&&s.fara_programe);$(b).disabled=s.ocupat||!ok;$(b).style.display=ok?'':'none';}
if(!s.internet_posibil)$('internet').style.display='none';
const pasi=[TXT.pas1,TXT.pas2];if(s.merge&&s.adresa_web)pasi.push(TXT.web.replace('%s',s.adresa_web));$('pasi').textContent=s.poate?pasi.join(' '):'';
$('internet_text').textContent=s.internet_posibil?'':s.internet_motiv;
const ul=$('aparate');ul.textContent='';for(const a of s.aparate){const li=document.createElement('li');li.textContent=(a.nume||a.mac)+' '+a.ip;ul.appendChild(li);}
}catch(e){$('stare').textContent=TXT.eroare;}}
async function action(k){try{const r=await fetch('/api/receiver-wifi-action',{method:'POST',headers:{'X-HDS-CSRF':CONFIG.csrf||CONFIG.csrf_token||''},body:new URLSearchParams({action:k})});
if(!r.ok||!(await r.json()).result)throw Error();await read();}catch(e){$('stare').textContent=TXT.eroare;}}
$('comuta').onclick=()=>action($('comuta').textContent===TXT.opreste?'opreste':'porneste');$('parola_noua').onclick=()=>action('parola');$('internet').onclick=()=>action('internet');
window.addEventListener('pagehide',()=>closed=true);async function poll(){if(closed)return;await read();if(!closed)setTimeout(poll,1500);}poll();
</script></body></html>'''
