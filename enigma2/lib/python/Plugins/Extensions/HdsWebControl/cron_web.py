# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Aceeasi lista cron ca pe receptor, prin resursele web existente."""
import html
import json
from Components import HdsCron as C


def rute(baza, resource):
	from . import meniu_comun_web as W
	class Stare(baza):
		def render_GET(self, request):
			return self._raspunde(request, C.citeste())
	class Schimba(baza):
		schimbaCeva = True
		def render_POST(self, request):
			a = W.argumente(request, ("actiune", "revizie", "index", "rand"))
			return self._raspunde(request, C.modifica(a.get("actiune"), a.get("revizie"), a.get("index", -1), a.get("rand", "")))
	class Pagina(resource.Resource):
		isLeaf = True
		def render_GET(self, request):
			return W.pagina(request, pagina)
	return {b"cron": Stare(), b"cron-write": Schimba()}, Pagina()


def pagina(stil, config):
	from . import meniu_comun_web as W
	text = PAGE
	for key, value in LABELS.items():
		text = text.replace("__" + key + "__", html.escape(W._t(value)))
	text = text.replace("__TEXTS__", json.dumps({k: W._t(v) for k, v in LABELS.items()}, ensure_ascii=True).replace("<", "\\u003c"))
	return W.sablon(text, stil, config)


def N_(text):
	return text


LABELS = {"TITLE": N_("Sarcini periodice (Cron)"), "HELP": N_("Scrie minutul, ora, ziua, luna, ziua săptămânii și comanda. Exemplu: */5 * * * * /usr/script/sarcina.sh"),
	"ADD": N_("Adaugă"), "EDIT": N_("Schimbă"), "REMOVE": N_("Șterge"), "CANCEL": N_("Renunță"), "SAVE": N_("Salvează"), "LINE": N_("Rând cron")}
TEXTE_PAGINA = {"html": (), "js": ()}
PAGE = '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>__STIL_COMUN__ main{max-width:1000px;margin:auto;padding:16px}li{overflow-wrap:anywhere;margin:12px 0}button{margin:4px}input{width:100%;box-sizing:border-box}</style></head>
<body><main><h1>__TITLE__</h1><p>__HELP__</p><p id="mesaj" role="status"></p><ul id="rows"></ul>
<button id="add">__ADD__</button><div id="editor" hidden><label>__LINE__<input id="line"></label>
<button id="save">__SAVE__</button><button id="cancel">__CANCEL__</button></div></main>
<script>__SCRIPT_COMUN__</script><script>
const texts=__TEXTS__;
let state=null,draft=null;
function show(d){if(d.message){document.getElementById('mesaj').textContent=d.message;}if(!d.randuri){return;}
 state=d;const list=document.getElementById('rows');list.replaceChildren();d.randuri.forEach(function(line,n){
 const li=document.createElement('li'),text=document.createElement('span');text.textContent=line;li.append(text);
 const edit=document.createElement('button');edit.textContent=texts.EDIT;edit.onclick=function(){openEditor(n,line);};li.append(edit);
 const del=document.createElement('button');del.textContent=texts.REMOVE;del.onclick=function(){write('sterge',n,'',state.revizie);};li.append(del);list.append(li);});}
function openEditor(n,line){draft={index:n,revision:state.revizie};document.getElementById('line').value=line;document.getElementById('editor').hidden=false;document.getElementById('line').focus();}
function write(action,n,line,revision){const p=new URLSearchParams({actiune:action,index:n,rand:line,revizie:revision});
 return cerere('/api/cron-write','POST',p).then(function(d){show(d);if(d.result){draft=null;document.getElementById('editor').hidden=true;}}).catch(nimicNuRaspunde);}
document.getElementById('add').onclick=function(){openEditor(-1,'*/5 * * * * ');};
document.getElementById('cancel').onclick=function(){draft=null;document.getElementById('editor').hidden=true;};
document.getElementById('save').onclick=function(){if(draft){write(draft.index<0?'adauga':'schimba',draft.index,document.getElementById('line').value,draft.revision);}};
cerere('/api/cron').then(show).catch(nimicNuRaspunde);
</script></body></html>'''
