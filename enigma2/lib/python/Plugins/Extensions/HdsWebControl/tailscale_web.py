# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from gettext import gettext as _


def rute(baza, resource):
	from Components import HdsTailscale as T
	from . import vpn_web as V
	class Stare(baza):
		def render_GET(self, request):
			T.manager.cere()
			s = T.manager.stare()
			s['mesaj'] = T.text(s)
			return self._raspunde(request, s)
	class Actiune(baza):
		schimbaCeva = True
		def render_POST(self, request):
			actiune = V._arg(request, 'action', 20)
			ok = actiune in ('citeste', 'instaleaza', 'porneste', 'opreste', 'retele') and T.manager.cere(actiune, V._arg(request, 'value', 512))
			return self._raspunde(request, dict(result=bool(ok)))
	class Pagina(resource.Resource):
		isLeaf = True
		def render_GET(self, request):
			from .meniu_comun_web import pagina
			return pagina(request, continut)
	return {b'tailscale':Stare(), b'tailscale-action':Actiune()}, {b'tailscale':Pagina()}


def continut(stil, config_pagina):
	import json
	texte = dict(porneste=_('Pornește și conectează'), opreste=_('Oprește'), instaleaza=_('Instalează'),
		citeste=_('Reîmprospătează'), retele=_('Salvează rețeaua locală'),
		lan=_('Rețeaua locală, cu masca ei (exemplu: 192.168.1.0/24)'),
		ajutor=_('Deschide legătura pe telefon pentru autentificare. Aprobă rutele și accesul în contul tău Tailscale. Lasă câmpul gol pentru a retrage rutele.'),
		eroare=_('Operația nu a pornit. Verifică rețeaua introdusă sau așteaptă operația în curs.'))
	return '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Tailscale</title><style>'''+stil+'''</style></head>
	<body><main><h1>Tailscale</h1><p id="status"></p><p><a id="url" target="_blank" rel="noopener"></a></p>
	<p id="help"></p><p><button id="porneste"></button><button id="opreste"></button><button id="instaleaza"></button><button id="citeste"></button></p>
	<label id="label" for="lan"></label><p><input id="lan" placeholder="192.168.1.0/24"><button id="retele"></button></p></main><script>
	const CONFIG='''+config_pagina+''', TXT='''+json.dumps(texte,ensure_ascii=False).replace('<','\\u003c')+''';
	const $=id=>document.getElementById(id);let edited=false,closed=false;
	$('label').textContent=TXT.lan;$('help').textContent=TXT.ajutor;$('lan').oninput=()=>edited=true;
	async function read(){try{const r=await fetch('/api/tailscale');if(!r.ok)throw Error();const s=await r.json();
	$('status').textContent=s.mesaj;$('url').textContent=s.legatura;$('url').href=s.legatura||'#';if(!edited)$('lan').value=s.retele;
	for(const k of ['porneste','opreste','instaleaza','retele'])$(k).disabled=s.ocupat;
	}catch(e){$('status').textContent=TXT.eroare;}}
	async function action(k){try{let r=await fetch('/api/tailscale-action',{method:'POST',headers:{'X-HDS-CSRF':CONFIG.csrf||CONFIG.csrf_token||''},body:new URLSearchParams({action:k,value:k==='retele'?$('lan').value:''})});
	if(!r.ok||!(await r.json()).result)throw Error();if(k==='retele')edited=false;await read();}catch(e){$('status').textContent=TXT.eroare;}}
	for(const k of ['porneste','opreste','instaleaza','citeste','retele']){$(k).textContent=TXT[k];$(k).onclick=()=>action(k);}
	window.addEventListener('pagehide',()=>closed=true);async function poll(){if(closed)return;await read();if(!closed)setTimeout(poll,1500);}action('citeste');poll();
	</script></body></html>'''
