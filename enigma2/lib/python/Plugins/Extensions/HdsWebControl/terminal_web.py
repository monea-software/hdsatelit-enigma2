# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Optional web terminal through the same access gate as receiver settings."""
import html
import json


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def _arg(request, name):
	value = (request.args.get(name.encode("ascii")) or [b""])[0]
	return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value)


def action(request, operation):
	from Components import HdsTerminal as T
	from Components.config import config, configfile
	setting = config.plugins.hdswebcontrol.terminal
	if operation == "setting":
		value = _arg(request, "enabled")
		if value not in ("0", "1"):
			return {"result": False}
		setting.value = value == "1"
		setting.save()
		configfile.save()
	if not setting.value:
		T.manager.closeAll()
		return {"result": operation in ("setting", "state"), "enabled": False}
	if operation in ("setting", "state"):
		return {"result": True, "enabled": True}
	if operation == "open":
		key = T.manager.open()
		return {"result": key is not None, "id": key,
			"message": "" if key else _t("Close another terminal before opening a new one.")}
	key = _arg(request, "id")
	session = T.manager.get(key)
	if session is None:
		return {"result": False, "message": _t("The terminal session has ended.")}
	if operation == "close":
		T.manager.close(key)
		return {"result": True}
	if operation == "input":
		return {"result": session.write(_arg(request, "text"))}
	return dict(session.read(), result=True)


def rute(base, resource):
	api = {}
	for operation in ("state", "setting", "open", "read", "input", "close"):
		def respond(self, request):
			try:
				return self._raspunde(request, action(request, self.operation))
			except Exception:
				return self._eroare(request, _t("The terminal could not be opened."), 500)
		attributes = {"operation": operation, "schimbaCeva": operation != "state"}
		attributes["render_GET" if operation == "state" else "render_POST"] = respond
		api[("terminal-" + operation).encode("ascii")] = type("TerminalResource", (base,), attributes)()

	class Page(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from . import plugin as P
			_mode, error = P._verificaAcces(request, False)
			if error is not None:
				request.setResponseCode(error[0])
				return html.escape(error[1]).encode("utf-8")
			P._anteteHtml(request)
			secret, browser = P._sesiuneDinCerere(request)
			cfg = P._configPanou(P.csrfPentru(secret) if browser is not None else "",
				P._jetonConfigurat() if P._jetonValid(request) else "", "")
			return pagina(cfg).encode("utf-8")

	return api, Page()


def pagina(cfg):
	labels = {"title": _t("Terminal"), "enabled": _t("Enable the web terminal"),
		"open": _t("Open terminal"), "close": _t("Close terminal"), "send": _t("Send"),
		"command": _t("Command"), "stopped": _t("The terminal session has ended.")}
	markup = '''<!doctype html><html><head><meta charset="utf-8"><title>__TITLE__</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>
body{font:18px sans-serif;margin:24px;background:#101722;color:#f4f5f7}button,input{font:inherit;padding:10px}
pre{height:60vh;overflow:auto;background:#060a10;padding:16px;white-space:pre-wrap;overflow-wrap:anywhere}
form{display:flex;gap:8px}input[type=text]{flex:1;min-width:0}button{cursor:pointer}
</style></head><body><h1>__TITLE__</h1><label><input id="enabled" type="checkbox"> __ENABLED__</label>
<p><button id="open">__OPEN__</button> <button id="close">__CLOSE__</button> <button id="interrupt">Ctrl+C</button></p>
<pre id="output" aria-live="off"></pre><form id="form"><input id="input" type="text" autocomplete="off" spellcheck="false" aria-label="__COMMAND__"><button>__SEND__</button></form>
<p id="status" role="status"></p><script>
"use strict";
const CFG=__CFG__,STOPPED=__STOPPED__,$=id=>document.getElementById(id);let key="",timer=null,busy=false;
function call(op,data,keepalive){
 const params=new URLSearchParams(data||{});if(key)params.set("id",key);
 let url="/api/terminal-"+op;if(CFG.jeton)url+="?token="+encodeURIComponent(CFG.jeton);
 return fetch(url,{method:op==="state"?"GET":"POST",credentials:"same-origin",cache:"no-store",keepalive:!!keepalive,
 headers:{"Content-Type":"application/x-www-form-urlencoded","X-HDS-CSRF":CFG.csrf||""},body:op==="state"?undefined:params}).then(r=>r.json());
}
function status(d){$("status").textContent=d.message||"";return d;}
function close(){clearTimeout(timer);if(key){call("close",{},true).catch(()=>{});key="";}}
function poll(){if(!key)return;call("read").then(d=>{status(d);if(!d.result){key="";return;}
 $("output").textContent=(d.text||"").replace(/\\x1b\\[[0-?]*[ -/]*[@-~]/g,"").replace(/\\r/g,"");
 $("output").scrollTop=$("output").scrollHeight;if(d.finished){$("status").textContent=STOPPED;key="";}else timer=setTimeout(poll,500);
}).catch(()=>{close();$("status").textContent=STOPPED;});}
$("enabled").onchange=()=>{if(!$("enabled").checked)close();call("setting",{enabled:$("enabled").checked?"1":"0"}).then(status).catch(()=>{});};
$("open").onclick=()=>{if(key||busy)return;busy=true;call("open").then(d=>{status(d);if(d.result){key=d.id;poll();$("input").focus();}}).finally(()=>{busy=false;});};
$("close").onclick=close;$("interrupt").onclick=()=>{if(key)call("input",{text:"\\u0003"}).then(status);};
$("form").onsubmit=e=>{e.preventDefault();if(!key||busy)return;busy=true;call("input",{text:$("input").value+"\\n"}).then(d=>{status(d);if(d.result)$("input").value="";}).finally(()=>{busy=false;});};
window.addEventListener("pagehide",close);call("state").then(d=>{$("enabled").checked=!!d.enabled;}).catch(()=>{});
</script></body></html>'''
	for name, text in labels.items():
		if name != "stopped":
			markup = markup.replace("__" + name.upper() + "__", html.escape(text))
	return markup.replace("__CFG__", cfg).replace("__STOPPED__", json.dumps(labels["stopped"]).replace("<", "\\u003c"))
