# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ecran_web.py: http://ADDRESS/ecran, the screen of the receiver on another television or on a computer of the house: the channel it
# shows, its menus over it, and the keys of that television sent back to it. Nothing else on the page (Eduard, 24.12.2026).
#
# Routes (the common gate of the web interface: local network, then the browser):
#   GET /ecran, /screen       the page. Without the common frame of the pages (cadru_web.py, request.hdsFaraCadru)
#   GET /ecran/ecran.js       its script, with the texts translated; GET /ecran/mouse.js: mouse-ecran.js, as in the panel
#   GET /api/ecran-strat      the graphic layer, pushed (osd_flux.py); the socket leaves Twisted, like that of the picture. With
#                             ?nou=1 (a page just opened, not one that ties itself again) the receiver is taken out of standby
#   POST /api/ecran-trezeste  out of standby, for the OK pressed on a page that says so
#   /api/ecran-televizoare    GET: the LG televisions of the house; POST: opens the page on one of them (card() in the page /tv)
# The picture is the transmission of the page /tv (tv_web.py, /api/tv-*), with the common player; the keys go to /api/remotecontrol
# and the pointer to /api/mouse.
#
# WHILE A PAGE IS OPEN every key given to the interface, from anywhere, wakes the reader of the layer (osd_flux.trezeste) after the
# key has done its work: the function bound here only starts a timer of 0 ms, so that the reading does not take time from the
# screen that is being made. Without a page nothing is bound and nothing runs.
#
# STANDBY: a page that opens wakes the receiver, without turning on the television connected to it (HdsStandbyTv.trezesteFaraTv).
# CULCARE_S after the last page has gone, it goes back to standby, the same way, only if a page woke it and nobody has used it
# since: a key that did not come from the web (its own remote control, the front panel, CEC) means that somebody is there. Not
# while something records, will record soon, works in the background (HdsOprireAutomata.motivAmanare) or is sent to somebody
# else; then it is asked again every minute.
#
# THREAD: render_* runs on the enigma2 thread. The file imports nothing from enigma2 on load: on a PC the page is made with
# paginaText().

import json
import os
import sys
import time


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_): the text is translated when served."""
	return text


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# the texts of ecran.js (TEXTE: same keys, same Romanian)
TEXTE = {
	"ok": N_("Apasă OK pe telecomandă"),
	"ok_pc": N_("Apasă o tastă sau dă clic"),
	"taste": N_("Săgeți, OK, cifre, P+ și P-. Ține OK apăsat pentru Meniu, Ghid și Înapoi."),
	"taste_pc": N_("Săgeți, Enter, Esc = Înapoi, M = Meniu, E = Ghid, I = Info, PageUp și PageDown = canal, F1-F4 = culori; sau mouse-ul."),
	"taste_app": N_("Săgeți, OK, Înapoi, Meniu, cifre, P+ și P-, ca pe telecomanda receptorului. Ține apăsat Înapoi ca să ieși din aplicație."),
	"fara_imagine": N_("Ce arată acum receptorul nu se poate vedea aici; meniurile merg."),
	"cursor": N_("Pune cursorul pe un rând și apasă OK. Pentru Meniu și Înapoi apasă OK pe un loc gol."),
	"fara_sunet": N_("Fără sunet până la prima tastă"),
	"standby": N_("Receptorul e în standby. Apasă OK ca să-l pornești."),
	"reincerc": N_("Receptorul nu răspunde, reîncerc..."),
	"fara_strat": N_("Meniul acestui receptor nu se poate arăta aici; tastele merg."),
	"meniu": N_("Meniu"),
	"lista": N_("Listă"),
	"ghid": N_("Ghid"),
	"info": N_("Info"),
	"inapoi": N_("Înapoi"),
	"canal_sus": "P+",
	"canal_jos": "P-",
	"volum": N_("Volum %s"),
}
TITLU = N_("Ecranul receptorului")
SEMN_TEXTE = "/*__TEXTE__*/null"
FISIER_JS = "ecran.js"
PRIORITATE = -0x7FFFFFFD        # before everything that may stop a key; it never stops one itself
CULCARE_S = 180
TASTA_WEB_S = 0.5               # a key seen so soon after one given by the web interface is that one

PAGINA = """<!DOCTYPE html>
<html lang="__LIMBA__" translate="no">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLU__</title>
<style>
html,body{margin:0;height:100%;background:#000;overflow:hidden;font-family:sans-serif;color:#fff;}
/* the player of the other pages, without what is around its picture; no rounded corners and no filters over it (player.js, .hp-ecran) */
.ec-player .hp-bara,.ec-player .hp-stare,.ec-player .hp-detalii,.ec-player .hp-extra,.ec-player .hp-mesaj,.ec-player .hp-semn{display:none !important;}
.ec-player .hp-cadru canvas.ec-strat{z-index:6;pointer-events:none;}
.ec-player video{transition:none !important;}
/* in our Android application the picture is under the page, shown by the television itself (hdsVideo, ecran.js) */
html.ec-nativ,html.ec-nativ body,html.ec-nativ .ec-player,html.ec-nativ .ec-player .hp-ecran,html.ec-nativ .ec-player .hp-cadru{background:transparent !important;}
html.ec-nativ .ec-player video,html.ec-nativ .ec-player .hp-imagine{display:none !important;}
#nota,#sfat{position:fixed;left:50%;transform:translateX(-50%);z-index:2147483100;max-width:86vw;box-sizing:border-box;padding:.5em 1em;border-radius:.4em;
  background:rgba(8,13,29,.86);font-size:2.6vh;line-height:1.35;text-align:center;pointer-events:none;display:none;}
#nota{top:4vh;} #sfat{bottom:4vh;}
#nota.ec-arata,#sfat.ec-arata{display:block;}
#banda{position:fixed;left:0;right:0;bottom:0;z-index:2147483200;display:none;justify-content:center;flex-wrap:wrap;gap:1vh;padding:2vh 2vw;background:rgba(8,13,29,.92);}
#banda.ec-arata{display:flex;}
#banda.ec-arata~#sfat{bottom:16vh;}
#banda button{min-width:7.2vw;height:8.4vh;padding:0 1vw;border:.35vh solid rgba(255,255,255,.18);border-radius:.8vh;background:#16213f;color:#fff;font:600 2.9vh sans-serif;cursor:pointer;}
#banda button:hover,#banda button.ales{background:#ffc845;border-color:#ffc845;color:#101728;}
</style>
</head>
<body>
<div id="ecran"></div>
<div id="nota" role="status"></div>
<div id="banda"></div>
<div id="sfat" role="status"></div>
<script>window.HDS_ECRAN = __CONFIG__;</script>
<script src="/tv/mpegts.js"></script>
<script src="/tv/player.js"></script>
<script src="/ecran/mouse.js"></script>
<script src="/ecran/ecran.js"></script>
</body>
</html>
"""


# The first page of the web interface, opened on a television: one large button, already chosen, so that a single OK shows the screen
# of the receiver (coordinator, 24.12.2026). The page stays what it is, for whoever wants the settings. window.stop(): the panel keeps
# all the connections of the browser to the receiver busy, and without it the click waited 4-7 s for a free one.
TELEVIZOARE = ("Tizen", "Web0S", "SMART-TV", "SmartTV", "Smart TV", "GoogleTV", "Android TV", "BRAVIA", "HbbTV", "NetCast", "VIDAA", "TitanOS", "; AFT")
TEXT_BUTON = N_("Ecranul receptorului")
TEXT_BUTON_SUB = N_("Canalul de acum și meniurile lui, pe tot ecranul. Apasă OK.")
BUTON = """<style>#hdsEcranTv{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.4em;min-height:34vh;margin:0 0 20px;
border:6px solid #ffc845;border-radius:14px;background:#24439c;color:#fff;font-size:5vh;font-weight:700;text-decoration:none;text-align:center;outline:none;}
#hdsEcranTv small{font-size:2.6vh;font-weight:400;}#hdsEcranTv:focus,#hdsEcranTv:hover{background:#ffc845;color:#101728;}</style>
<a id="hdsEcranTv" href="/ecran">__TEXT__<small>__SUB__</small></a>
<script>addEventListener("load",function(){var a=document.getElementById("hdsEcranTv"),b=document.getElementById("hds-receptoare");
if(a){if(b){a.parentNode.insertBefore(b,a.nextSibling);}a.focus();
a.addEventListener("click",function(e){e.preventDefault();window.stop();location.href=a.href;});}});</script>
"""


def eTelevizor(ua):
	return any(x in (ua or "") for x in TELEVIZOARE)


def in_panou(pagina, ua):
	"""The panel with the large button first, when the browser is a television's."""
	if not eTelevizor(ua) or pagina.count("<body>\n") != 1:
		return pagina
	return pagina.replace("<body>\n", "<body>\n" + BUTON.replace("__TEXT__", _html(_t(TEXT_BUTON))).replace("__SUB__", _html(_t(TEXT_BUTON_SUB))), 1)


# the card of the page /tv: the address for any television, and the button for an LG, which opens the page by itself
# (Components/HdsTelevizoareCasa.py). Also from a phone: the television in the living room gets the receiver's screen without a remote.
CARD = """<section class="card" id="ecranCard">
  <h2>__TITLU__</h2>
  <p class="nota">__ORICARE__ <a href="/ecran"><strong>__ADRESA__</strong></a></p>
  <div class="butoane"><button id="ecranCauta">__CAUTA__</button></div>
  <ul class="lista" id="ecranTv"></ul>
  <p class="mesaj" id="ecranMesaj" role="status"></p>
</section>
<script>
(function(){
  var X = __TEXTE__;
  function e(id){ return document.getElementById(id); }
  function spune(t, rau){ e("ecranMesaj").textContent = t || ""; e("ecranMesaj").classList.toggle("eroare", !!rau); }
  function cade(){ spune(X.nu_raspunde, true); }
  document.addEventListener("DOMContentLoaded", function(){
    e("ecranCauta").addEventListener("click", function(){
      var b = this; b.disabled = true; e("ecranTv").textContent = ""; spune(X.caut);
      cerere("/api/ecran-televizoare").then(function(d){
        b.disabled = false;
        spune(d.televizoare && d.televizoare.length ? "" : (d.message || X.nimic), !(d.televizoare && d.televizoare.length));
        (d.televizoare || []).forEach(function(tv){
          var li = document.createElement("li"), n = document.createElement("span"), o = document.createElement("button");
          n.className = "nume"; n.textContent = tv.nume; o.textContent = X.deschide;
          o.addEventListener("click", function(){
            var q = new URLSearchParams(); q.set("ip", tv.ip); q.set("nume", tv.nume); q.set("id", tv.id);
            o.disabled = true; spune(X.asteapta.replace("%s", tv.nume));
            cerere("/api/ecran-televizoare", "POST", q).then(function(d){ o.disabled = false; spune(d.message, !d.result); }, function(){ o.disabled = false; cade(); });
          });
          li.appendChild(n); li.appendChild(o); e("ecranTv").appendChild(li);
        });
      }, function(){ b.disabled = false; cade(); });
    });
  });
})();
</script>"""
T_CARD = {
	"titlu": N_("Ecranul receptorului pe alt televizor"),
	"oricare": N_("Canalul și meniurile receptorului, pe tot ecranul, comandate cu telecomanda acelui televizor. În navigatorul lui scrii adresa:"),
	"cauta": N_("Caută televizoarele LG din casă"),
	"caut": N_("Caut televizoarele..."),
	"deschide": N_("Deschide aici ecranul"),
	"asteapta": N_("Se deschide pe %s. Prima dată, televizorul întreabă dacă primește receptorul: acceptă pe el."),
	"nu_raspunde": N_("Receptorul nu răspunde."),
}


def _adresaPagina():
	try:
		from Screens.HdsTransmisie import adresaEcran
		return adresaEcran() or "/ecran"
	except Exception:
		return "/ecran"


def card():
	from Components import HdsTelevizoareCasa as C
	texte = dict((k, _t(T_CARD[k])) for k in ("caut", "deschide", "asteapta", "nu_raspunde"))
	texte["nimic"] = _t(C.T_NIMIC)
	return (CARD.replace("__TITLU__", _html(_t(T_CARD["titlu"]))).replace("__ORICARE__", _html(_t(T_CARD["oricare"]))).replace("__CAUTA__", _html(_t(T_CARD["cauta"])))
		.replace("__ADRESA__", _html(_adresaPagina())).replace("__TEXTE__", json.dumps(texte, ensure_ascii=True).replace("<", "\\u003c")))


def _html(text):
	return text.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")


def paginaText(csrf, limba="ro"):
	return PAGINA.replace("__LIMBA__", _html(limba)).replace("__TITLU__", _html(_t(TITLU))).replace("__CONFIG__",
		json.dumps({"csrf": csrf or ""}, ensure_ascii=True).replace("<", "\\u003c"))


def scriptText():
	"""ecran.js with its texts in the language of the menu (JSON, only ASCII)."""
	with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), FISIER_JS), "rb") as f:
		js = f.read().decode("utf-8")
	return js.replace(SEMN_TEXTE, json.dumps(dict((k, _t(v)) for k, v in TEXTE.items()), ensure_ascii=True, sort_keys=True), 1)


# ---------------------------------------------------------------- the keys that wake the reader
_LEGAT = {}
_STARE = {"serviciu": "", "trezit": False}       # a page has taken the receiver out of standby and nobody else has used it since


def _tasta(cod, faza):
	"""Bound before all the others while a page is open: only starts the timer. 0 = the key goes on."""
	try:
		_LEGAT["ceas"].start(0, True)
		if _STARE["trezit"]:
			from . import plugin as P
			if time.monotonic() - P._tasta_web[0] > TASTA_WEB_S:
				_STARE["trezit"] = False
	except Exception as e:
		print("[ecran_web] tasta: %r" % (e,))
	return 0


def _dupaTasta():
	from . import osd_flux
	osd_flux.trezeste()


def dupaGest():
	"""After a gesture of the pointer (mouse_web.py), which may choose a row without any key."""
	if _LEGAT:
		_LEGAT["ceas"].start(0, True)


def leagaTastele():
	if _LEGAT:
		return
	from enigma import eActionMap, eTimer
	ceas = eTimer()
	ceas.callback.append(_dupaTasta)
	_LEGAT["ceas"] = ceas
	eActionMap.getInstance().bindAction("", PRIORITATE, _tasta)
	from . import plugin as P
	nav = getattr(P._sesiune, "nav", None)
	if nav is not None:
		nav.event.append(_serviciu)
		_LEGAT["nav"] = nav
		_serviciu()


def _serviciu(_eveniment=None):
	"""The channel the receiver is on, for the pages that show its picture by themselves (our Android application)."""
	nav = _LEGAT.get("nav")
	try:
		ref = nav.getCurrentlyPlayingServiceReference()
		acum = ref.toString() if ref is not None else ""
	except Exception:
		acum = ""
	if acum != _STARE["serviciu"]:
		_STARE["serviciu"] = acum
		from . import osd_flux
		osd_flux.trezeste(False)


def dezleagaTastele():
	ceas = _LEGAT.pop("ceas", None)
	if ceas is None:
		return
	from enigma import eActionMap
	eActionMap.getInstance().unbindAction("", _tasta)
	ceas.stop()
	nav = _LEGAT.pop("nav", None)
	if nav is not None and _serviciu in nav.event:
		nav.event.remove(_serviciu)


# ---------------------------------------------------------------- standby
_CULCARE = {}


def inStandby():
	S = sys.modules.get("Screens.Standby")
	return getattr(S, "inStandby", None) is not None


def trezeste():
	"""-> True when the receiver was in standby."""
	if not inStandby():
		return False
	from Components import HdsStandbyTv
	if HdsStandbyTv.trezesteFaraTv("ecranul receptorului, cerut pe alt televizor sau calculator"):
		_STARE["trezit"] = True
		return True
	return False


def _ultimaPlecata():
	"""The last page has gone (enigma2 thread)."""
	if not _STARE["trezit"]:
		dezleagaTastele()
		return
	if "ceas" not in _CULCARE:
		from enigma import eTimer
		ceas = eTimer()
		ceas.callback.append(_culca)
		_CULCARE["ceas"] = ceas
	_CULCARE["ceas"].start(CULCARE_S * 1000, True)


def motivTreaz(sesiune, vii):
	"""Why the receiver stays awake now, or ""; `vii`: transmissions still running."""
	from Components import HdsOprireAutomata
	if vii:
		return "o transmisie merge"
	return HdsOprireAutomata.motivAmanare(sesiune)


def _culca():
	from . import osd_flux, tv_web
	from . import plugin as P
	if osd_flux.flux().pagini():
		return
	if _STARE["trezit"] and not inStandby():
		if motivTreaz(P._sesiune, tv_web._m(None, None).vii()):
			_CULCARE["ceas"].start(60000, True)
			return
		from Components import HdsStandbyTv
		print("[ecran_web] nimeni nu mai are ecranul deschis: receptorul se intoarce in standby")
		HdsStandbyTv.standbyFaraTv()
	_STARE["trezit"] = False
	dezleagaTastele()


# ---------------------------------------------------------------- routes
def _limba():
	try:
		from Components.Language import language
		return (language.getLanguage() or "en")[:2]
	except Exception:
		return "en"


def pagina(request):
	from . import plugin as P
	from . import tv_web
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	request.setHeader(b"content-security-policy", tv_web.CSP_TV)
	secret, browser = P._sesiuneDinCerere(request)
	if browser is None:
		return P._PAGINA_ASOCIERE.encode("utf-8")
	request.hdsFaraCadru = True
	return paginaText(P.csrfPentru(secret), _limba()).encode("utf-8")


def script(request, nume):
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		return b""
	request.setHeader(b"x-content-type-options", b"nosniff")
	request.setHeader(b"cache-control", b"no-cache")
	try:
		if nume == "ecran.js":
			corp = scriptText()
		elif nume == "mouse.js":
			from . import mouse_web
			corp = mouse_web.scriptTradus()
		else:
			raise OSError(nume)
	except OSError:
		request.setResponseCode(404)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return b"404"
	request.setHeader(b"content-type", b"application/javascript; charset=utf-8")
	return corp.encode("utf-8")


def preiaSoclul(request, F, m, la_gol=None):
	"""Writes the header of the layer and gives a copy of the socket to osd_flux, like tv_web.predaSoclul. -> True when it worked.
	`m`: the manager of the transmissions, whose queue brings the end back to the enigma2 thread (HdsTransmisie.cere)."""
	from . import osd_flux, tv_web
	transport = getattr(request, "transport", None) or getattr(getattr(request, "channel", None), "transport", None)
	if transport is None or not hasattr(transport, "fileno"):
		return False
	try:
		fd = os.dup(transport.fileno())
	except (OSError, ValueError):
		return False
	try:
		transport.pauseProducing()
	except Exception:
		pass
	canal = getattr(request, "channel", None)
	if canal is not None and hasattr(canal, "setTimeout"):
		try:
			canal.setTimeout(None)
		except Exception:
			pass
	tv_web._pazesteSoclul(fd)
	if not tv_web._T(None).trimiteTot(fd, osd_flux.ANTET_HTTP):
		os.close(fd)
		return False

	m._pornesteTrezirea()
	F.ataseaza(fd, lambda: m.cere(_inchide, transport, F, la_gol))
	_subtitrarea()
	return True


def _subtitrarea():
	"""A page has come or gone: the text hidden by the dubbing is shown while a page is open (HdsDublaj.ascuns)."""
	D = sys.modules.get("Components.HdsDublaj")
	try:
		if D is not None and D.activ():
			D.puneAscunderea()
	except Exception as e:
		print("[ecran_web] subtitrarea dublajului: %r" % (e,))


def _inchide(transport, F, la_gol):
	try:
		transport.loseConnection()
	except Exception:
		pass
	_subtitrarea()
	if la_gol is not None and not F.pagini():
		la_gol()


def rute(HdsJsonResource, resource, amanat):
	class StratResource(HdsJsonResource):
		def render_GET(self, request):
			from . import osd_flux, tv_web
			from . import plugin as P
			if P._sesiuneDinCerere(request)[1] is None:
				return self._eroare(request, _t("Cerere respinsă: lipsește antetul paginii."), 403)
			F = osd_flux.flux()
			F.standby = inStandby
			F.serviciu = lambda: _STARE["serviciu"]
			leagaTastele()
			if (request.args.get(b"nou") or [b""])[0] == b"1":
				trezeste()
			if not preiaSoclul(request, F, tv_web._m(None, None), _ultimaPlecata):
				if not F.pagini():
					_ultimaPlecata()
				return self._eroare(request, _t("Stratul nu se poate citi acum."), 500)
			return amanat

	class TrezesteResource(HdsJsonResource):
		schimbaCeva = True

		def render_POST(self, request):
			return self._raspunde(request, {"result": True, "trezit": trezeste()})

	class TelevizoareResource(HdsJsonResource):
		"""GET: the LG televisions that are on. POST ip, id, nume: opens the page of the screen on that one; answers when it is open or
		refused, up to a minute the first time, while the television asks its owner."""
		schimbaCeva = True

		def render_GET(self, request):
			from Components import HdsTelevizoareCasa as C
			return self._asteapta(request, lambda spune: C.cauta(), lambda tv, e: {"result": e is None, "televizoare": tv or []})

		def render_POST(self, request):
			from Components import HdsTelevizoareCasa as C
			ip, id_tv, nume = ((request.args.get(k) or [b""])[0].decode("utf-8", "replace") for k in (b"ip", b"id", b"nume"))
			adresa = _adresaPagina()
			if not ip or "/" not in adresa.strip("/"):
				return self._eroare(request, _t(C.T_FARA) % nume)
			tv = {"ip": ip, "id": id_tv or ip, "nume": nume or ip}
			return self._asteapta(request, lambda spune: C.deschide(tv, "http://" + adresa),
				lambda _r, e: {"result": e is None, "message": _t(C.T_DESCHIS) % tv["nume"] if e is None else C.textEroare(tv["nume"], e)})

		def _asteapta(self, request, functie, raspuns):
			from Components import HdsTelevizoareCasa as C
			plecat = []
			request.notifyFinish().addErrback(plecat.append)

			def gata(rezultat, eroare):
				if not plecat:
					request.write(self._raspunde(request, raspuns(rezultat, eroare)))
					request.finish()

			C.peFir(functie, gata)
			return amanat

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			rest = [p.decode("ascii", "replace") if isinstance(p, bytes) else p for p in (getattr(request, "postpath", None) or []) if p]
			return script(request, rest[0]) if rest else pagina(request)

	return {b"ecran-strat": StratResource(), b"ecran-trezeste": TrezesteResource(), b"ecran-televizoare": TelevizoareResource()}, PaginaResource()
