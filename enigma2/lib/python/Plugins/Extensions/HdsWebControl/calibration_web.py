# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Same calibration patterns in web preview and fullscreen receiver OSD."""
import html


def N_(text):
	return text


LABELS = {"TITLE": N_("Display calibration"), "SHOW": N_("Show on receiver"), "CLOSE": N_("Close on receiver"),
	"NOTE": N_("The browser preview is scaled and can show different colours. Judge the fullscreen receiver pattern on the display."),
	"COLOUR": N_("Colour"), "DELAY": N_("Audio delay (ms)"), "SAVE": N_("Save"),
	"PCM": N_("PCM"), "BITSTREAM": N_("Bitstream")}
TEXTE_PAGINA = {"html": (), "js": ()}


def _traducePagina(template, fel="pagina"):
	from .traducere_pagini import traduce
	return traduce(template, TEXTE_PAGINA, fel)


def _c():
	from . import meniu_comun_web
	return meniu_comun_web


def _model():
	from Components import HdsCalibrare
	return HdsCalibrare


def _media():
	from Components import HdsCalibrareMedia
	return HdsCalibrareMedia


def state():
	from Screens import HdsCalibrare as S
	active = S.ACTIVE
	media = _media()
	keys = [p[0] for p in media.MEDIA]
	patterns = []
	for key, title, help in _model().PATTERNS+media.MEDIA:
		native = key in keys or bool(media.mediaPath(key))
		if native:help = media.NATIVE_HELP.get(key, help)
		patterns.append([key, _c()._t(title), _c()._t(help), native])
	return {"result": True, "patterns": patterns,
		"delays": media.delayState(),
		"active": active is not None, "key": active.key if active else "ebu", "variant": active.variant if active else 0,
		"width": active.width if active else 1280, "height": active.height if active else 720}


def show(args):
	from Screens import HdsCalibrare as S
	key = args.get("key", "ebu")
	if key not in [p[0] for p in _model().PATTERNS+_media().MEDIA]:
		return {"result": False, "message": _c()._t("Unknown calibration pattern.")}
	try:variant = int(args.get("variant", "0")) % len(_model().COLOURS)
	except (TypeError, ValueError):return {"result": False, "message": _c()._t("Invalid colour selection.")}
	if args.get("close") == "1":
		if S.ACTIVE:S.ACTIVE.close()
	elif S.ACTIVE:
		S.ACTIVE.select(key, variant)
	else:
		session = _c().sesiune()
		busy = _c().ocupat(session) if session else True
		if not session or busy:
			return {"result": False, "message": _c()._t("The receiver is busy. Close the current screen first.")}
		session.open(S.HdsCalibrare, key, variant)
	return state()


def delay(args):
	from Screens import HdsCalibrare as S
	if not S.ACTIVE:
		return {"result": False, "message": _c()._t("Open the calibration test on the receiver first.")}
	if args.get("save", "0") not in ("0", "1"):
		return {"result": False, "message": _c()._t("Invalid audio delay.")}
	if not S.ACTIVE.adjust(args.get("kind"), args.get("value"), save=args.get("save")=="1"):
		return {"result": False, "message": _c()._t("This audio delay is unavailable or outside its supported range.")}
	return state()


def rute(baza, resource):
	class State(baza):
		def render_GET(self, request):return self._raspunde(request, state())
	class Show(baza):
		schimbaCeva = True
		def render_POST(self, request):
			return self._raspunde(request, show(_c().argumente(request, ("key", "variant", "close"), 32)))
	class Preview(baza):
		def render_GET(self, request):
			args = _c().argumente(request, ("key", "variant"), 32)
			try:svg = _model().svg(args.get("key", "ebu"), 1280, 720, int(args.get("variant", "0")))
			except (ValueError, TypeError):return self._eroare(request, _c()._t("Unknown calibration pattern."), 400)
			request.setHeader(b"content-type", b"image/svg+xml; charset=utf-8")
			request.setHeader(b"cache-control", b"no-store")
			return svg.encode("utf-8")
	class Media(baza):
		def render_GET(self, request):
			key = _c().argumente(request, ("key",), 32).get("key", "")
			path = _media().mediaPath(key)
			if not path:return self._eroare(request, _c()._t("Calibration video unavailable for this output mode."), 404)
			from twisted.web.static import File
			return File(path).render_GET(request)
	class Delay(baza):
		schimbaCeva = True
		def render_POST(self, request):
			return self._raspunde(request, delay(_c().argumente(request, ("kind", "value", "save"), 32)))
	class Page(resource.Resource):
		isLeaf = True
		def render_GET(self, request):return _c().pagina(request, page)
	return {b"calibration": State(), b"calibration-show": Show(), b"calibration-preview": Preview(),
		b"calibration-media": Media(), b"calibration-delay": Delay()}, {b"calibration": Page()}


def page(style, config):
	C = _c()
	text = _traducePagina(PAGE)
	for key, value in LABELS.items():text = text.replace("__%s__" % key, html.escape(C._t(value)))
	return C.sablon(text.replace("__STYLE__", "__STIL_COMUN__").replace("__SCRIPT__", "__SCRIPT_COMUN__"), style, config)


PAGE = '''<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>__STYLE__ main{max-width:1100px;margin:auto} img{width:100%;background:black} button,select{margin:8px}</style></head>
<body><main><h1>__TITLE__</h1><select id="test"></select><label>__COLOUR__ <input id="variant" type="number" min="0" max="4" value="0"></label>
<button id="show">__SHOW__</button><button id="close">__CLOSE__</button><p id="help"></p><p>__NOTE__</p>
<img id="preview" alt=""><video id="videoPreview" style="width:100%;display:none" controls loop muted playsinline></video>
<fieldset><legend>__DELAY__</legend><label>__PCM__ <input id="pcm" type="number" min="-1000" max="1000" step="5"></label>
<label>__BITSTREAM__ <input id="bitstream" type="number" min="-1000" max="1000" step="5"></label><button id="saveDelay">__SAVE__</button></fieldset>
<p id="message" role="status"></p></main><script>__SCRIPT__
var patterns=[], stateNow=null;
function preview(){var k=document.getElementById('test').value,v=document.getElementById('variant').value;
 var p=patterns.find(function(p){return p[0]===k;})||[], video=document.getElementById('videoPreview');
 document.getElementById('preview').style.display=p[3]?'none':'block';video.style.display=p[3]?'block':'none';
 if(p[3]){video.src=adresa('/api/calibration-media?key='+encodeURIComponent(k));}
 else {video.pause();video.removeAttribute('src');video.load();document.getElementById('preview').src=adresa('/api/calibration-preview?key='+encodeURIComponent(k)+'&variant='+encodeURIComponent(v));}
 document.getElementById('help').textContent=p[2]||'';}
function updateDelays(d){stateNow=d;['pcm','bitstream'].forEach(function(k){var e=document.getElementById(k),s=(d.delays||{})[k]||{};
 e.disabled=!d.active||!s.available;if(document.activeElement!==e){e.value=s.value||0;}});document.getElementById('saveDelay').disabled=!d.active;}
function apply(close){var q=new URLSearchParams({key:document.getElementById('test').value,variant:document.getElementById('variant').value,close:close?'1':'0'});
 return cerere('/api/calibration-show','POST',q)
 .then(function(d){document.getElementById('message').textContent=d.message||'';if(d.result){updateDelays(d);}}).catch(nimicNuRaspunde);}
function changeDelay(k,save){return cerere('/api/calibration-delay','POST',new URLSearchParams({kind:k,value:document.getElementById(k).value,save:save?'1':'0'}))
 .then(function(d){document.getElementById('message').textContent=d.message||'';if(d.result){updateDelays(d);}}).catch(nimicNuRaspunde);}
cerere('/api/calibration').then(function(d){patterns=d.patterns||[];
 patterns.forEach(function(p){var o=document.createElement('option');o.value=p[0];o.textContent=p[1];document.getElementById('test').appendChild(o);});
 document.getElementById('test').value=d.key||'ebu';document.getElementById('variant').value=d.variant||0;preview();updateDelays(d);}).catch(nimicNuRaspunde);
document.getElementById('test').onchange=preview;document.getElementById('variant').onchange=preview;
document.getElementById('show').onclick=function(){apply(false);};document.getElementById('close').onclick=function(){apply(true);};
['pcm','bitstream'].forEach(function(k){document.getElementById(k).onchange=function(){changeDelay(k,false);};});
document.getElementById('saveDelay').onclick=function(){['pcm','bitstream'].forEach(function(k){if(!document.getElementById(k).disabled){changeDelay(k,true);}});};
setInterval(function(){if(!document.hidden){cerere('/api/calibration').then(updateDelays).catch(nimicNuRaspunde);}},2000);
</script></body></html>'''
