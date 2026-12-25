# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""The common web part of /tailscale and /zerotier (ZTT2112A), the pair of Screens/HdsReteaPrivata.py: the same worker as the TV
screen, the same messages, a button for each colour key."""
import builtins
import json


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


def rute(baza, resource, nume, M, actiuni, continut):
	"""{b'nume', b'nume-action'} for /api and the page /nume."""
	from . import vpn_web as V

	class Stare(baza):
		def render_GET(self, request):
			M.manager.cere()
			s = M.manager.stare()
			return self._raspunde(request, dict(s, mesaj=M.text(s)))

	class Actiune(baza):
		schimbaCeva = True

		def render_POST(self, request):
			actiune = V._arg(request, 'action', 20)
			return self._raspunde(request, dict(result=actiune in actiuni and M.manager.cere(actiune, V._arg(request, 'value', 64))))

	class Pagina(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from .meniu_comun_web import pagina
			return pagina(request, continut)
	cheie = nume.encode('ascii')
	return {cheie: Stare(), cheie + b'-action': Actiune()}, {cheie: Pagina()}


def pagina_html(stil, config_pagina, nume, titlu, texte, corp, script):
	"""`corp`: what is specific to the page, between the state and the buttons; `script`: arata(s), called with every new state."""
	texte = dict(texte, instaleaza=_('Instalează'), porneste=_('Pornește'), opreste=_('Oprește'),
		ocupat=_('Operația nu a pornit. Încearcă din nou.'), rupt=_('Receptorul nu răspunde. Reîncerc singur.'))
	return '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>''' + titlu + '''</title><style>''' + stil + '''
	#stare{font-size:1.25em;margin:.6em 0}main button,main input{font:inherit;padding:.5em .9em;margin:.25em .4em .25em 0}[hidden]{display:none!important}</style></head>
	<body><main><h1>''' + titlu + '''</h1><p id="stare" role="status"></p>''' + corp + '''
	<p><button id="instaleaza" hidden></button><button id="porneste" hidden></button><button id="opreste" hidden></button></p>
	<p id="ajutor"></p></main><script>
	const CONFIG=''' + config_pagina + ''',TXT=''' + json.dumps(texte, ensure_ascii=False).replace('<', '\\u003c') + ''';
	const $=id=>document.getElementById(id);let inchis=false;
	for(const k in TXT){const e=$(k);if(e)e.textContent=TXT[k];}
	async function citeste(){try{const r=await fetch('/api/''' + nume + '''');if(!r.ok)throw 0;const s=await r.json();$('stare').textContent=s.mesaj;
	$('instaleaza').hidden=s.instalat;$('porneste').hidden=!s.instalat||s.pornit;$('opreste').hidden=!s.instalat||!s.pornit;
	for(const b of document.querySelectorAll('main button'))b.disabled=!!s.lucreaza;arata(s);}catch(e){$('stare').textContent=TXT.rupt;}}
	async function cere(actiune,valoare){try{const r=await fetch('/api/''' + nume + '''-action',{method:'POST',headers:{'X-HDS-CSRF':CONFIG.csrf||CONFIG.csrf_token||''},body:new URLSearchParams({action:actiune,value:valoare||''})});
	if(!r.ok||!(await r.json()).result)throw 0;await citeste();}catch(e){$('stare').textContent=TXT.ocupat;}}
	for(const k of ['instaleaza','porneste','opreste'])$(k).onclick=()=>cere(k);
	''' + script + '''
	window.addEventListener('pagehide',()=>inchis=true);(async function ritm(){if(inchis)return;await citeste();setTimeout(ritm,1500);})();
	</script></body></html>'''
