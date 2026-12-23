# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# piste.py: "Sound and subtitles" in the web interface (HdsWebControl).
#
# Every screen or choice made on the receiver has a counterpart
# in the web interface. The detailed display (second bar, page 3) now allows selection of the audio track, subtitle,
# audio channel, and downmix; these are the same lists and choices, from the browser.
#
# SINGLE LOGIC: lists and choices come from Components/Converter/HdsCommon.py, exactly what the TV display uses:
# same lists (Reader.track_list / sub_list, hence same track number), same selection functions (piste_alege_audio,
# piste_alege_subtitrare, piste_alege_canal), which call the image module Components/HdsPisteLimbi.py (remembers the
# choice made manually on the channel). After a selection, if the display is open on the TV, it redraws
# (HdsCommon.page_refresh) so the marker moves there too.
#
# Routes (all through the common HdsJsonResource gate: local network, then ?token= or associated browser
# cookie; anything that changes something requires, with cookie, POST, same
#   origin and the panel's CSRF header): GET /api/tracks
#   lists and status POST
#   /api/track-audio?index=N POST /api/subtitle?id=<type-pid-shop-page>
#   or ?id=stopped POST /api/channel-audio?n=0|1|2 left,
#   stereo, right POST
#   /api/downmix?type=ac3|dts&on=0|1 GET /tracks
# Teletext page and HbbTV do not open from web (they are TV screens); page only says if they exist.
#
# THREAD: render_GET / render_POST runs on thread enigma2 (reactor is loop enigma2), calls are short
# and direct, no threads. File imports nothing from enigma2 on load: PC tests give a false HdsCommon.


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


MAX_TEXT = 40


def _hc(C=None):
	if C is not None:
		return C
	from Components.Converter import HdsCommon
	return HdsCommon


def _serviciu():
	"""(service played, subtitle owner: InfoBar or MoviePlayer bar). Either can be None."""
	service = prop = None
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		service = nav.getCurrentService() if nav is not None else None
	except Exception:
		service = None
	try:
		from Components.HdsPisteLimbi import infobarActiv
		prop = infobarActiv()
	except Exception:
		prop = None
	return service, prop


class _Sursa(object):
	__slots__ = ("service",)

	def __init__(self, service):
		self.service = service


def id_subtitrare(e):
	"""Subtitle ID in address: type-pid-page-shop (first four fields of tuple)."""
	try:
		return "-".join(["%d" % int(x) for x in e[:4]])
	except Exception:
		return ""


def stare(C=None, service=None, prop=None, cu_serviciu=True):
	"""Lists and status, for GET /api/tracks."""
	C = _hc(C)
	if cu_serviciu:
		service, prop = _serviciu()
	rez = {"result": True, "activ": service is not None, "audio": [], "subtitrari": [], "fara_subtitrari": True,
		"canal_audio": None, "downmix_ac3": None, "downmix_dts": None, "hbbtv_semnalat": False, "teletext": False}
	if service is None:
		return rez
	r = C.Reader(_Sursa(service), None)
	rows, cur = r.track_list()
	for i, (codec, limba, pid) in enumerate(rows):
		rez["audio"].append({"index": i, "codec": codec, "limba": limba, "pid": pid, "pornita": i == cur})
	subs, scur = r.sub_list()
	try:
		from Components.HdsPisteLimbi import ascunsaAcum
		if ascunsaAcum():
			scur = None		# SPS2112A: read only by the voice: for the person the subtitles are off
	except Exception:
		pass
	for e in subs:
		pornita = C.same_sub(e, scur)
		try:
			fel = int(e[0])
		except Exception:
			fel = -1
		cod_limba = e[4] if len(e) > 4 else ""
		if fel == 1 and not C.language_name(cod_limba):
			# Same fallback as TV list, only when teletext has no declared language.
			try:
				from Screens.AudioSelection import limbaSubtitrare
			except ImportError:
				pass
			else:
				cod_limba = limbaSubtitrare(e, r.gets("sServiceref"))
		eticheta = tuple(e[:4]) + (cod_limba,) + tuple(e[5:])
		rez["subtitrari"].append({"id": id_subtitrare(e), "tip": fel, "text": C.sub_text(eticheta),
			"limba": C.language_name(cod_limba), "pornita": pornita, "nu_vine": _nuVine(e, r) if fel == 1 else ""})
	try:
		from Components import HdsVorbireTV as V
		pornita = V.selectata(prop)
		rez["subtitrari"].append({"id": "din-vorbire", "tip": -1, "text": _t("Din vorbire (tradus)"), "limba": "", "pornita": pornita})
	except ImportError:
		pornita = False
	rez["fara_subtitrari"] = scur is None and not pornita
	# SUB1912A: the switch "Translated into <language>" next to the subtitles, as in Subtitle selection on the TV
	rez["traducere"] = None
	if subs:
		try:
			from Components import HdsTraducereSubtitrari as T
			rez["traducere"] = {"text": T.textRandTradusa(), "pornita": T.traducereActivaAici()}
		except Exception as e:
			print("[HdsWebControl] translation row: %s" % e.__class__.__name__)
	rez["canal_audio"] = C.piste_canal(service)
	ex = C.sel_extras(r)
	for tip in ("ac3", "dts"):
		c = C._cfg_downmix(tip) if tip in ex else None
		rez["downmix_" + tip] = bool(c.value) if c is not None else None
	# HbbTV: same source as TV display (HdsCommon.hbbtv_semnalat: kernel with sHBBTVUrl, otherwise track
	# base, Components/HdsPisteCanale.py); None = unknown. Before: always "no"
	# on HDSatelit image, whose kernel does not read AIT.
	semnalat = getattr(C, "hbbtv_semnalat", None)
	rez["hbbtv_semnalat"] = semnalat(r) if semnalat is not None else bool(r.gets("sHBBTVUrl"))
	rez["teletext"] = r.geti("sTXTPID") > 0
	return rez


def _nuVine(e, r):
	"""Next to a teletext subtitle: "The channel is not currently sending subtitles on page 777." when channel teletext
	arrives, but the page does not (Components/HdsSubtitrareLipsa.py, same mark as TV message); otherwise ""."""
	try:
		from Components import HdsSubtitrareLipsa
		if not HdsSubtitrareLipsa._mesajPornit():
			return ""
		return HdsSubtitrareLipsa.text_pentru_web(e, r.gets("sServiceref") or "")
	except Exception:
		return ""


def _dupa(C, ok, mesaj_ok, mesaj_rau):
	if ok:
		try:
			C.page_refresh()
		except Exception:
			pass
	return {"result": bool(ok), "message": mesaj_ok if ok else mesaj_rau}


def alege_audio(index, C=None, service=None, cu_serviciu=True):
	C = _hc(C)
	if cu_serviciu:
		service = _serviciu()[0]
	try:
		index = int(index)
	except Exception:
		return {"result": False, "message": _t("Pista audio nu e un număr.")}
	if service is None:
		return {"result": False, "message": _t("Nu rulează niciun canal.")}
	rows = C.Reader(_Sursa(service), None).track_list()[0]
	if not 0 <= index < len(rows):
		return {"result": False, "message": _t("Pista audio nu există (poate s-a schimbat canalul).")}
	return _dupa(C, C.piste_alege_audio(service, index), _t("Pista audio aleasă."), _t("Pista audio nu s-a putut "
		"alege."))


def alege_subtitrare(id_ales, C=None, service=None, prop=None, cu_serviciu=True):
	C = _hc(C)
	if cu_serviciu:
		service, prop = _serviciu()
	if service is None:
		return {"result": False, "message": _t("Nu rulează niciun canal.")}
	if id_ales == "din-vorbire":
		if prop is None:
			return {"result": False}
		from Components import HdsVorbireTV as V
		return {"result": V.alege(prop)}
	if id_ales == "traducere":
		from Components import HdsTraducereSubtitrari as T
		stare_noua = T.comutaPeCanal()
		if stare_noua == T.STARE_CONFIGURARE:
			return {"result": False, "message": _t("Pune întâi un serviciu de traducere în pagina Traducerea subtitrărilor.")}
		return {"result": True, "message": _t("Traducerea e pornită pe canalul acesta.") if stare_noua == T.STARE_PORNITA
			else _t("Traducerea e oprită pe canalul acesta.")}
	if id_ales == "oprit":
		t = None
	else:
		subs = C.Reader(_Sursa(service), None).sub_list()[0]
		t = None
		for e in subs:
			if id_subtitrare(e) == id_ales:
				t = e
				break
		if t is None:
			return {"result": False, "message": _t("Subtitrarea nu există (poate s-a schimbat canalul).")}
	return _dupa(C, C.piste_alege_subtitrare(prop, t), _t("Subtitrările s-au schimbat."), _t("Subtitrarea nu s-a putut "
		"alege."))


def alege_canal(n, C=None, service=None, cu_serviciu=True):
	C = _hc(C)
	if cu_serviciu:
		service = _serviciu()[0]
	try:
		n = int(n)
	except Exception:
		n = -1
	if n not in (0, 1, 2):
		return {"result": False, "message": _t("Canalul audio e 0 (stânga), 1 (stereo) sau 2 (dreapta).")}
	if service is None or C.piste_canal(service) is None:
		return {"result": False, "message": _t("Canalul audio nu se poate alege aici.")}
	return _dupa(C, C.piste_alege_canal(service, n), _t("Canalul audio s-a schimbat."), _t("Canalul audio nu s-a putut "
		"schimba."))


def alege_downmix(tip, pornit, C=None, service=None, cu_serviciu=True):
	C = _hc(C)
	if cu_serviciu:
		service = _serviciu()[0]
	if tip not in ("ac3", "dts"):
		return {"result": False, "message": _t("Downmix-ul e ac3 sau dts.")}
	if pornit not in ("0", "1"):
		return {"result": False, "message": _t("pornit trebuie să fie 0 sau 1.")}
	c = C._cfg_downmix(tip)
	if service is None or c is None or tip not in C.sel_extras(C.Reader(_Sursa(service), None)):
		return {"result": False, "message": _t("Receptorul nu are această alegere.")}
	if bool(c.value) == (pornit == "1"):
		return {"result": True, "message": _t("Era deja așa.")}
	return _dupa(C, C.alege_extra(service, tip), "Downmix-ul s-a schimbat.", _t("Downmix-ul nu s-a putut schimba."))


def argumente(request):
	"""Request arguments as text: {key: text}."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie == "token":
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def rute(baza, resource, C=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class PisteResource(baza):
		"""GET /api/tracks: lists and status. Read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(C))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class _Schimba(baza):
		schimbaCeva = True

		def fa(self, a):
			raise NotImplementedError

		def render_POST(self, request):
			try:
				return self._raspunde(request, self.fa(argumente(request)))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class PistaAudioResource(_Schimba):
		def fa(self, a):
			return alege_audio(a.get("index", ""), C)

	class SubtitrareResource(_Schimba):
		def fa(self, a):
			return alege_subtitrare(a.get("id", ""), C)

	class CanalAudioResource(_Schimba):
		def fa(self, a):
			return alege_canal(a.get("n", ""), C)

	class DownmixResource(_Schimba):
		def fa(self, a):
			return alege_downmix(a.get("tip", ""), a.get("pornit", ""), C)

	class PaginaResource(resource.Resource):
		"""GET /tracks: "Sound and subtitles" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"tracks": PisteResource(),
		b"track-audio": PistaAudioResource(),
		b"subtitle": SubtitrareResource(),
		b"channel-audio": CanalAudioResource(),
		b"downmix": DownmixResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /scan: local network, then ?token= or associated browser cookie; an unconnected browser
	receives the association page. The page changes something on the receiver, so with cookie it receives the CSRF token."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__", config_pagina)


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sunet și subtitrări</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .card h2{font-size:1rem;margin:0 0 10px;}
  .lista{display:grid;grid-template-columns:1fr;gap:8px;}
  .lista button{min-height:44px;padding:10px 12px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;text-align:left;cursor:pointer;}
  .lista button[aria-pressed="true"]{border-color:var(--accent);box-shadow:inset 6px 0 0 var(--accent);}
  .lista button[disabled]{opacity:.5;cursor:default;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
</style>
</head>
<body>
<main>
<h1>Sunet și subtitrări</h1>
<p class="mesaj" id="incarcare">Se citește canalul...</p>
<div id="continut" class="ascuns">
  <section class="card"><h2>Sunet</h2><div class="lista" id="audio"></div></section>
  <section class="card"><h2>Subtitrări</h2><div class="lista" id="subtitrari"></div></section>
  <section class="card" id="card-alte"><h2>Alte alegeri</h2><div class="lista" id="alte"></div>
    <p class="nota" id="info"></p></section>
  <p class="nota ascuns" id="film">Acum rulează un film din fișier: fișierele de subtitrare de lângă el, întârzierea și codarea sunt în pagina <a id="spreFilm" href="/subtitles-movie">Subtitrările filmului</a>.</p>
  <p class="nota">Alegerea făcută aici e aceeași cu cea din afișajul detaliat de pe televizor (tasta OK de două ori, apoi pagina „Video, audio”) și rămâne ținută minte pentru canalul acesta.</p>
  <p class="mesaj" id="mesaj"></p>
</div>
</main>
<script>
var CFG = __CONFIG__;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function goleste(e){ while(e.firstChild){ e.removeChild(e.firstChild); } }
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function buton(parinte, text, pornit, actiune){
  var b = document.createElement("button");
  b.type = "button";
  b.textContent = text;
  b.setAttribute("aria-pressed", pornit ? "true" : "false");
  b.addEventListener("click", actiune);
  parinte.appendChild(b);
  return b;
}
function trimite(cale, p){
  mesaj("Se schimbă...");
  cerere(cale, "POST", p).then(function(d){ mesaj(d.message, !d.result); citeste(); })
    .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
var CANALE = ["Stânga", "Stereo", "Dreapta"];
function deseneaza(d){
  var a = $("audio"), s = $("subtitrari"), x = $("alte");
  goleste(a); goleste(s); goleste(x);
  if(!d.activ){ $("incarcare").textContent = "Nu rulează niciun canal."; $("incarcare").classList.remove("ascuns"); $("continut").classList.add("ascuns"); return; }
  $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
  if(!d.audio.length){ var n = document.createElement("p"); n.className = "nota"; n.textContent = "Nicio pistă audio."; a.appendChild(n); }
  d.audio.forEach(function(p){
    var t = [p.codec, p.limba, p.pid > 0 ? "PID " + p.pid : ""].filter(Boolean).join(" · ");
    buton(a, t || ("Pista " + (p.index + 1)), p.pornita, function(){
      var q = new URLSearchParams(); q.set("index", p.index); trimite("/api/track-audio", q);
    });
  });
  buton(s, "Fără subtitrări", d.fara_subtitrari, function(){
    var q = new URLSearchParams(); q.set("id", "oprit"); trimite("/api/subtitle", q);
  });
  d.subtitrari.forEach(function(p){
    buton(s, p.text || p.id, p.pornita, function(){
      var q = new URLSearchParams(); q.set("id", p.pornita ? "oprit" : p.id); trimite("/api/subtitle", q);
    });
    if(p.nu_vine){ var n = document.createElement("p"); n.className = "nota"; n.textContent = p.nu_vine; s.appendChild(n); }
  });
  if(d.traducere){
    buton(s, d.traducere.text, d.traducere.pornita, function(){
      var q = new URLSearchParams(); q.set("id", "traducere"); trimite("/api/subtitle", q);
    });
  }
  var alte = 0;
  if(d.canal_audio !== null){
    alte++;
    CANALE.forEach(function(nume, i){
      buton(x, "Canal audio: " + nume, d.canal_audio === i, function(){
        var q = new URLSearchParams(); q.set("n", i); trimite("/api/channel-audio", q);
      });
    });
  }
  ["ac3", "dts"].forEach(function(tip){
    if(d["downmix_" + tip] === null){ return; }
    alte++;
    var pornit = d["downmix_" + tip];
    buton(x, "Downmix " + tip.toUpperCase() + ": " + (pornit ? "pornit" : "oprit"), pornit, function(){
      var q = new URLSearchParams(); q.set("tip", tip); q.set("pornit", pornit ? "0" : "1"); trimite("/api/downmix", q);
    });
  });
  var hb = d.hbbtv_semnalat === true ? "da" : (d.hbbtv_semnalat === false ? "nu" : "nu se știe");
  $("info").textContent = "HbbTV semnalat: " + hb + " · Teletext: " + (d.teletext ? "da" : "nu");
}
function citeste(){
  cerere("/api/tracks").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi canalul."; return; }
    deseneaza(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
  // cat merge un film din fisier, legatura spre pagina lui (subtitrari_film_web.py)
  cerere("/api/subtitles-movie").then(function(d){
    $("film").classList.toggle("ascuns", !(d && d.film));
  }).catch(function(){});
}
$("spreFilm").href = adresa("/subtitles-movie");
citeste();
setInterval(function(){ if(!document.hidden){ citeste(); } }, 5000);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Sunet și subtitrări"),
		N_("Se citește canalul..."),
		N_("Sunet"),
		N_("Subtitrări"),
		N_("Alte alegeri"),
		N_("Acum rulează un film din fișier: fișierele de subtitrare de lângă el, întârzierea și codarea "
			"sunt în pagina <a id=\"spreFilm\" href=\"/subtitles-movie\">Subtitrările filmului</a>."),
		N_("Alegerea făcută aici e aceeași cu cea din afișajul detaliat de pe televizor (tasta OK de două "
			"ori, apoi pagina „Video, audio”) și rămâne ținută minte pentru canalul acesta."),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Se schimbă..."),
		N_("Receptorul nu răspunde."),
		N_("Stânga"),
		N_("Stereo"),
		N_("Dreapta"),
		N_("Nu rulează niciun canal."),
		N_("Nicio pistă audio."),
		N_("Pista"),
		N_("Fără subtitrări"),
		N_("Canal audio:"),
		N_("Downmix"),
		N_("nu se știe"),
		N_("HbbTV semnalat:"),
		N_("· Teletext:"),
		N_("Receptorul nu a putut citi canalul."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
