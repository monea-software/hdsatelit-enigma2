# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""/image-additions (CAN2112B): the pair of Screens/HdsCompletari.py: the same rows, the same answers, the same two actions, from
Components/HdsCompletariAutomate. Requests only read the last picture; the work is done by its thread."""
import json
from html import escape

from Components import HdsCompletariAutomate as C
from .meniu_comun_web import _t


def rute(baza, resource):
	from . import vpn_web as V

	class Stare(baza):
		def render_GET(self, request):
			C.manager.proaspat()
			return self._raspunde(request, C.vedere(C.manager.date))

	class Actiune(baza):
		schimbaCeva = True

		def render_POST(self, request):
			actiune, grupa = V._arg(request, "action", 20), V._arg(request, "value", 20)
			d = C.manager.date
			bun = actiune in ("stick", "intern") and d["gata"] and (not grupa or any(g["id"] == grupa for g in d["grupe"]))
			return self._raspunde(request, {"result": bun and C.manager.cere(actiune, grupa)})

	class Pagina(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from .meniu_comun_web import pagina
			C.vazut()
			return pagina(request, sablon)
	return {b"image-additions": Stare(), b"image-additions-action": Actiune()}, {b"image-additions": Pagina()}


def sablon(stil, config_pagina):
	titlu = escape(_t("Completările imaginii"))
	texte = json.dumps({"stick": _t("Pune pe stick"), "intern": _t("Pune în memoria internă"), "citesc": _t("Se citesc datele..."),
		"ocupat": _t("Operația nu a pornit. Încearcă din nou."), "rupt": _t("Receptorul nu răspunde. Reîncerc singur.")},
		ensure_ascii=False).replace("<", "\\u003c")
	return """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>""" + titlu + """</title><style>""" + stil + """
	main .rand{border-top:1px solid #8884;padding:.7em 0}.rand b{display:block}.rand small{display:block;margin:.2em 0 .4em}
	.rand button{font:inherit;padding:.5em .9em;margin:.2em .5em .2em 0}#mesaj:empty,#loc:empty{display:none}</style></head>
	<body><main><h1>""" + titlu + """</h1><p id="intro" role="status"></p><p id="loc"></p><p id="mesaj" role="status"><b></b></p><div id="lista"></div></main><script>
	const CONFIG=""" + config_pagina + """,TXT=""" + texte + """;
	const $=id=>document.getElementById(id);let ultima='';$('intro').textContent=TXT.citesc;
	function nod(fel,text){const e=document.createElement(fel);e.textContent=text;return e;}
	function arata(s){if(!s.gata)return;const semn=JSON.stringify(s);if(semn===ultima)return;ultima=semn;
	$('intro').textContent=s.intro;$('loc').textContent=[s.memorie,s.stick].filter(Boolean).join(' · ');$('mesaj').textContent=s.mesaj;
	$('lista').replaceChildren(...s.randuri.map(r=>{const d=nod('div','');d.className='rand';d.append(nod('b',r.nume),nod('span',r.stare));
	if(r.alege){d.append(nod('small',r.detalii));for(const a of ['stick','intern']){const b=nod('button',TXT[a]);b.disabled=s.lucreaza;b.onclick=()=>cere(a,r.id);d.append(b);}}
	return d;}));}
	async function citeste(){try{const r=await fetch('/api/image-additions');if(!r.ok)throw 0;arata(await r.json());}catch(e){ultima='';$('intro').textContent=TXT.rupt;}}
	async function cere(actiune,grupa){for(const b of document.querySelectorAll('main button'))b.disabled=true;
	try{const r=await fetch('/api/image-additions-action',{method:'POST',headers:{'X-HDS-CSRF':CONFIG.csrf||CONFIG.csrf_token||''},body:new URLSearchParams({action:actiune,value:grupa})});
	if(!r.ok||!(await r.json()).result)throw 0;}catch(e){$('mesaj').textContent=TXT.ocupat;}ultima='';await citeste();}
	(async function ritm(){if(!document.hidden)await citeste();setTimeout(ritm,1500);})();
	</script></body></html>"""
