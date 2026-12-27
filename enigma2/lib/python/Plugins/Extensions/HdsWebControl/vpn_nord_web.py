# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""The same NordVPN recommendation choices as the receiver, with the shared browser gate."""
import builtins


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


def rute(baza, resource):
	from Components import HdsVpnNord as N
	from . import vpn_web as V
	class State(baza):
		def render_GET(self, request):
			return self._raspunde(request, N.state(V._arg(request, "country", 2)))
	class Change(baza):
		schimbaCeva = True
		def render_POST(self, request):
			if V.nivel(request) != "asociat":
				return self._raspunde(request, {"result": False, "message": _(V.NEASOCIAT)}, 403)
			action = V._arg(request, "action", 12)
			if action == "settings":
				N.save(V._arg(request, "automatic") == "1", V._arg(request, "load") == "1")
				ok = True
			elif action == "refresh":
				ok = N.refresh(V._arg(request, "country", 2))
			elif action == "opened":
				N.opened()
				ok = True
			elif action == "choose":
				ok = N.choose(V._arg(request, "country", 2), V._arg(request, "host", 90)) is not None
			else:
				ok = False
			return self._raspunde(request, {"result": ok})
	class Page(resource.Resource):
		isLeaf = True
		def render_GET(self, request):
			from .meniu_comun_web import pagina
			return pagina(request, page)
	return {b"vpn-nord": State(), b"vpn-nord-change": Change()}, {b"vpn-nord": Page()}


def page(stil, config_pagina):
	# DOM text is always assigned with textContent; provider metadata is never HTML.
	import json
	words = json.dumps(dict(automatic=_("Refresh recommended servers on opening"), load=_("Sort servers by load"),
		refresh=_("Refresh"), nearby=_("Recommended nearby servers"), account=_("Set up NordVPN service credentials"), busy=_("Refreshing in the background...")))
	return '''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
	<title>NordVPN</title><style>''' + stil + '''</style></head><body><main><h1>NordVPN</h1>
	<p><a href="/vpn">VPN</a> · <a id="account" href="/vpn-provider"></a></p><label><input id="automatic" type="checkbox"><span id="label-automatic"></span></label>
	<label><input id="load" type="checkbox"><span id="label-load"></span></label>
	<p><select id="countries"></select> <button id="refresh"></button></p>
	<p id="status"></p><div id="servers"></div></main><script>
	const CONFIG=''' + config_pagina + ''';const TXT=''' + words.replace('<', '\\u003c') + ''';
	const $=id=>document.getElementById(id);let initialized=false;
	$('label-automatic').textContent=TXT.automatic;$('label-load').textContent=TXT.load;$('refresh').textContent=TXT.refresh;$('account').textContent=TXT.account;
	function request(path, body){let h={};if(body){h["X-HDS-CSRF"]=CONFIG.csrf||CONFIG.csrf_token||"";}return fetch(path,{method:body?"POST":"GET",headers:h,body:body?new URLSearchParams(body):undefined}).then(r=>r.json());}
	function change(data){return request('/api/vpn-nord-change',data).then(read);}
	function read(){return request('/api/vpn-nord?country='+encodeURIComponent($('countries').value)).then(s=>{
	  $('automatic').checked=s.automatic;$('load').checked=s.load;$('status').textContent=s.busy?TXT.busy:s.error||s.message||'';
	  const selected=$('countries').value;$('countries').textContent='';let o=document.createElement('option');o.value='';o.textContent=TXT.nearby;$('countries').appendChild(o);
	  s.countries.forEach(c=>{let o=document.createElement('option');o.value=c.code;o.textContent=c.name;$('countries').appendChild(o);});$('countries').value=selected;
	  $('servers').textContent='';s.servers.forEach(x=>{let b=document.createElement('button');b.textContent=x.host+' ('+x.load+'%)';b.onclick=()=>change({action:'choose',country:selected,host:x.host});$('servers').appendChild(b);});
	  if(!initialized){initialized=true;if(s.automatic)change({action:'opened'});}
	});}
	$('countries').onchange=()=>change({action:'refresh',country:$('countries').value});$('refresh').onclick=()=>change({action:'refresh',country:$('countries').value});
	['automatic','load'].forEach(id=>$(id).onchange=()=>change({action:'settings',automatic:$('automatic').checked?'1':'0',load:$('load').checked?'1':'0'}));
	read();setInterval(read,1500);
	</script></body></html>'''
