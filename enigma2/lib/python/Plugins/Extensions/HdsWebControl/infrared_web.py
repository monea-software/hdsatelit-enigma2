# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Driver IR code-set test, sharing the TV deadline and rollback."""
import html


def N_(text):
	return text


LABELS = {"TITLE": N_("Infrared remote control"), "ENABLE": N_("Use an alternative infrared remote?"),
	"CODE": N_("Infrared code set"), "TEST": N_("Test"), "KEEP": N_("Keep"), "CANCEL": N_("Cancel"),
	"BLUETOOTH": N_("Bluetooth pairing"), "USB": N_("USB button learning")}
TEXTE_PAGINA = {"html": (), "js": ()}


def _traducePagina(template, fel="pagina"):
	from .traducere_pagini import traduce
	return traduce(template, TEXTE_PAGINA, fel)


def _c():
	from . import meniu_comun_web
	return meniu_comun_web


def _control():
	from Components.HdsTelecomandaIR import controller
	return controller()


def state():
	d = _control().state()
	d["choices"] = [(k, _c()._t(v)) for k, v in d["choices"]]
	d["help"] = _c()._t(d["help"])
	d["message"] = _c()._t(d["message"])
	return dict(d, result=True)


def action(args):
	c = _control()
	try:
		verb = args.get("action")
		if verb == "test":
			if args.get("enabled") not in ("0", "1"):
				raise ValueError("enabled")
			ok = c.begin(args["enabled"] == "1", int(args.get("type", "")))
		elif verb in ("keep", "cancel") and isinstance(args.get("ticket"), str) and len(args["ticket"]) == 24:
			ok = c.confirm(args["ticket"]) if verb == "keep" else c.cancel(args["ticket"])
		else:
			raise ValueError("action")
	except (ValueError, TypeError, OSError):
		return {"result": False, "message": _c()._t("Invalid infrared remote operation.")}

	d = state()
	d["result"] = ok
	if ok and verb == "test" and c.pending:
		d["ticket"] = c.pending["ticket"]
	return d


def rute(baza, resource):
	class State(baza):
		def render_GET(self, request):return self._raspunde(request, state())
	class Action(baza):
		schimbaCeva = True
		def render_POST(self, request):
			return self._raspunde(request, action(_c().argumente(request, ("action", "enabled", "type", "ticket"), 32)))
	class Page(resource.Resource):
		isLeaf = True
		def render_GET(self, request):return _c().pagina(request, page)
	return {b"infrared": State(), b"infrared-action": Action()}, {b"infrared": Page()}


def page(style, config):
	C = _c()
	text = _traducePagina(PAGE)
	for key, value in LABELS.items():text = text.replace("__%s__" % key, html.escape(C._t(value)))
	return C.sablon(text.replace("__STYLE__", "__STIL_COMUN__").replace("__SCRIPT__", "__SCRIPT_COMUN__"), style, config)


PAGE = '''<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>__STYLE__ main{max-width:800px;margin:auto} button,select{margin:8px}</style></head>
<body><main><h1>__TITLE__</h1><p id="help"></p>
<label><input type="checkbox" id="enabled">__ENABLE__</label><label>__CODE__ <select id="type"></select></label>
<button id="test">__TEST__</button><button id="keep" disabled>__KEEP__</button><button id="cancel" disabled>__CANCEL__</button>
<p id="message" role="status"></p><p id="remaining"></p><p><a href="/bluetooth">__BLUETOOTH__</a> | <a href="/remotes">__USB__</a></p>
</main><script>__SCRIPT__
var ticket='',initial=true;
function show(d){var sel=document.getElementById('type');
 if(!sel.options.length){(d.choices||[]).forEach(function(p){var o=document.createElement('option');o.value=p[0];o.textContent=p[1];sel.appendChild(o);});}
 if(initial){sel.value=d.type;document.getElementById('enabled').checked=d.enabled;initial=false;}
 document.getElementById('help').textContent=d.help||'';document.getElementById('message').textContent=d.message||'';
 document.getElementById('remaining').textContent=d.pending?d.remaining:'';
 document.getElementById('test').disabled=!d.available||d.pending;
 document.getElementById('keep').disabled=document.getElementById('cancel').disabled=!d.pending||!ticket;
 if(!d.pending){ticket='';}}
function apply(a){var q=new URLSearchParams({action:a,ticket:ticket,enabled:document.getElementById('enabled').checked?'1':'0',type:document.getElementById('type').value});
 cerere('/api/infrared-action','POST',q).then(function(d){if(d.ticket){ticket=d.ticket;}show(d);}).catch(nimicNuRaspunde);}
['test','keep','cancel'].forEach(function(a){document.getElementById(a).onclick=function(){apply(a);};});
function poll(){cerere('/api/infrared').then(show).catch(nimicNuRaspunde);}
poll();setInterval(function(){if(document.visibilityState==='visible'){poll();}},1000);
</script></body></html>'''
