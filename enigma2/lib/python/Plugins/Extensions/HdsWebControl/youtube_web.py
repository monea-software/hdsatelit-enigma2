# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Web page "YouTube", http://hdsatelit.local/youtube (0.8.0, YTN1): the pair of the native screen
# Screens/HdsYouTube.py. The same lists (Home, Search, Live, Watched, a channel, a playlist), the same data
# (Components/HdsYouTube.py, no account), and "On the TV": the film plays on the receiver (only the film id is sent:
# /web/zap cuts long references at 600 characters).
#
#   GET  /api/youtube?fel=acasa|cauta|live|vazute|canal|lista|inrudite&q=&id=&cont=&capat=
#   POST /api/youtube-play?id=<11-character film id>
#   GET  /api/youtube-settings                       the two settings of the TV screen's MENU, with their choices
#   POST /api/youtube-settings?calitate=&deschide=   the same, saved
#   GET  /api/youtube-photo?fel=film|canal|lista&id=  the picture of a tile, brought by the receiver (YTM1212A)
# The network work runs on a thread (deferToThread), never on the main loop.
# YTN3 (0.8.x): tiles like the TV screen's: the 320x180 picture with the length (or "live") on it, the title on two
# lines, the channel and the views under it; a click on the picture plays the film on the TV (opens a channel/playlist).
#
# THE PICTURES (YTM1212A, 12.12.2026): the pages' CSP (plugin._anteteHtml) has img-src 'self', so the
# https://i.ytimg.com/... addresses the page used to put in <img> were blocked by every browser (broken picture icons
# under the titles). The page now asks the receiver, like the forum (forum_web.py) and Movies and series
# (filme_seriale_web.py): /api/youtube-photo?fel=&id= carries only the kind and the id, never an address. The receiver
# takes the address the TV tile uses (HdsYouTubeDale.poza_dala: a film's 320x180 mqdefault, built here from the id; a
# channel's or playlist's own picture, remembered from the list answer in _ADRESE_POZE) and downloads it once into the
# TV screen's cache (YouTube.poza: /tmp/hds-youtube/poze, at most MAX_POZE files), so the TV and the web share the
# files. Downloads run on a small pool of their own (POZE_FIRE threads, each with its HTTPS connections kept open), not
# on the reactor's shared pool. A picture that does not come answers 404; the page tries again, then hides it.
import os
import re
import threading
from collections import OrderedDict


def _t(text):
	if not text:
		return ""
	try:
		return _(text)
	except NameError:
		return text


def N_(text):
	return text


def _account_state(state):
	state = dict(state)
	for key in ("message", "limitations"):
		state[key] = _t(state.get(key) or "")
	for key in ("steps", "page_steps"):
		state[key] = [_t(text) for text in state.get(key, [])]
	return state


_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_ID_LISTA = re.compile(r"^[A-Za-z0-9_-]{2,64}$")
# the id of a tile's picture: a film, a channel, a playlist (the account's playlists are "GACC_" + Google's id)
_ID_POZA = re.compile(r"^[A-Za-z0-9_-]{2,140}$")
FELURI_POZA = ("film", "canal", "lista")
MAX_ADRESE_POZE = 1000          # channel and playlist picture addresses remembered from the list answers
POZE_FIRE = 3                   # pictures downloaded at the same time
MAX_OCTETI_POZA = 1024 * 1024

_ADRESE_POZE = OrderedDict()    # "fel:id" -> the address YouTube gave for that channel or playlist
_lacatPoze = threading.Lock()
_poze = {"yt": None, "fire": None}
_legaturi = threading.local()   # the kept HTTPS connections, one set per download thread


def adresaPozaYouTube(fel, id_):
	"""the address of a tile's picture, as the TV tile takes it (HdsYouTubeDale.poza_dala); "" when not known"""
	if fel == "film":
		return "https://i.ytimg.com/vi/%s/mqdefault.jpg" % id_ if _ID.match(id_ or "") else ""
	with _lacatPoze:
		return _ADRESE_POZE.get("%s:%s" % (fel, id_), "")


def cuPozaWeb(e):
	"""a copy of a list item with "poza_web", the receiver's own address of its picture ("" when it has none); the
	channel's or playlist's picture address is remembered for /api/youtube-photo. A copy: the watched list and the
	queue are the state the TV screen keeps."""
	if not isinstance(e, dict):
		return e
	e = dict(e)
	fel, id_ = e.get("fel"), e.get("id") or ""
	e["poza_web"] = ""
	if fel not in FELURI_POZA or not _ID_POZA.match(id_):
		return e
	if fel != "film":
		u = e.get("poza") or ""
		if not (isinstance(u, str) and u.startswith("https://")):
			return e
		cheie = "%s:%s" % (fel, id_)
		with _lacatPoze:
			_ADRESE_POZE.pop(cheie, None)
			_ADRESE_POZE[cheie] = u
			while len(_ADRESE_POZE) > MAX_ADRESE_POZE:
				_ADRESE_POZE.popitem(last=False)
	elif not _ID.match(id_):
		return e
	e["poza_web"] = "/api/youtube-photo?fel=%s&id=%s" % (fel, id_)
	return e


def _httpPastrat(url, date=None, antete=None, termen=10):
	"""GET with the HTTPS connections of this download thread kept open (the TLS handshake is most of a thumbnail's
	time on a weak receiver), like the TV screen's tile downloader"""
	from Components.HdsYouTube import _ia_pastrat
	if not hasattr(_legaturi, "d"):
		_legaturi.d = {}
	return _ia_pastrat(_legaturi.d, url, antete, termen)


def tipPoza(octeti):
	"""the picture's type from its first bytes (avatars can be PNG or WebP)"""
	if octeti[:8] == b"\x89PNG\r\n\x1a\n":
		return b"image/png"
	if octeti[:4] == b"RIFF" and octeti[8:12] == b"WEBP":
		return b"image/webp"
	if octeti[:4] == b"GIF8":
		return b"image/gif"
	return b"image/jpeg"


def pozaWeb(fel, id_, adresa, yt, http=None):
	"""on a download thread: (bytes, type) of a tile's picture, from the TV screen's cache or downloaded into it; None"""
	if not adresa:
		return None
	cale = yt.poza({"fel": fel, "id": id_}, adresa, http or _httpPastrat)
	if not cale:
		return None
	try:
		with open(cale, "rb") as f:
			octeti = f.read(MAX_OCTETI_POZA)
	except (IOError, OSError):
		return None
	if not octeti:
		return None
	return octeti, tipPoza(octeti)


def _ytPoze():
	"""one YouTube object for the pictures (made on the reactor thread, once: it reads the state file)"""
	if _poze["yt"] is None:
		from Components import HdsYouTube as Y
		_poze["yt"] = Y.YouTube()
	return _poze["yt"]


def _firePoze():
	"""the pictures' own thread pool (POZE_FIRE threads), stopped with the reactor"""
	if _poze["fire"] is None:
		from twisted.internet import reactor
		from twisted.python.threadpool import ThreadPool
		fire = ThreadPool(0, POZE_FIRE, "HdsYouTubeWebPoze")
		fire.start()
		reactor.addSystemEventTrigger("during", "shutdown", fire.stop)
		_poze["fire"] = fire
	return _poze["fire"]


def _arg(request, cheie, implicit=b""):
	return request.args.get(cheie, [implicit])[0].decode("utf-8", "replace").strip()


def _yt():
	from Components import HdsYouTube as Y
	from Screens.HdsYouTube import limba
	return Y, Y.YouTube(limba())


RUBRICI_WEB = {"jocuri": "FEtopics_gaming", "stiri": "FEtopics_news", "sport": "FEtopics_sports",
 "podcast": "FEtopics_podcasts", "live": "FEtopics_live"}


def paginaCont(session, action="account", video=""):
	from Components.HdsYouTubePagina import adresa, deschide
	adresa(action, video)
	deschide(session, action, video)
	return {"result": True, "message": _t(N_('Pagina contului YouTube se deschide pe receptor. Autentificarea rămâne în navigatorul receptorului.'))}


def _tara():
	"""the country of the charts, as on the TV (MENU > Country); "" outside the receiver (PC tests)"""
	try:
		from Screens.HdsYouTube import taraTopuri
		return taraTopuri() or ""
	except Exception:
		return ""


def liste(fel, q="", id_="", cont="", capat="browse", Y=None, yt=None, fila="videos"):
	"""the list for the page: {"result", "elemente", "cont", "capat"}"""
	if Y is None:
		Y, yt = _yt()
	tara = _tara()
	if tara:
		yt.gl = tara
	if cont:
		bun = capat in ("browse", "search", "next") or re.match(r"^tv:([A-Z]{2})?$", capat or "") is not None
		e, c = yt.continua(capat if bun else "browse", cont)
	elif fel == "acasa":
		e, c, capat = yt.acasa() + ("browse",)
	elif fel == "muzica":
		e, c = yt.muzica(tara)
		capat = "tv:" + (tara or "")
	elif fel in RUBRICI_WEB and not (fel == "live" and q):
	 # the topic pages of the TV screen (YTN2); "live" with a word typed is still a search of live streams
		e, c = yt.rubrica(RUBRICI_WEB[fel])
		capat = "tv:"
	elif fel in ("cauta", "live"):
		if not q:
			return {"result": True, "elemente": [], "cont": None, "capat": "search", "cautari": yt.stare.cautari()}
		if fel == "cauta":
			yt.stare.adauga_cautare(q)
		e, c = yt.cauta(q, "live" if fel == "live" else "film")
		capat = "search"
	elif fel == "vazute":
		e, c, capat = yt.stare.vazute(), None, "browse"
	elif fel == "coada":
		e, c, capat = yt.stare.coada(), None, "browse"
	elif fel in ("subscriptions", "my-playlists", "account-history", "watch-later"):
		from Components.HdsYouTubeCont import account, Error
		google = account()
		kind = {"subscriptions":"subscriptions", "my-playlists":"playlists",
			"account-history":"history", "watch-later":"watch-later"}[fel]
		if not google.status()["linked"]:
			from Components.HdsYouTubeCont import list_message
			return {"result":False, "message":list_message(kind, False, _t), "account_required":True}
		try:
			e, c = google.lista(kind)
		except Error:
			from Components.HdsYouTubeCont import list_message
			return {"result":False, "message":list_message(kind, google.status()["linked"], _t)}
		capat = "browse"
	elif fel == "canal" and _ID_LISTA.match(id_):
		if fila not in ("videos", "playlists", "streams"):
			return {"result": False, "message": _t(N_("Invalid channel page."))}
		e, c, capat = yt.canal(id_, fila=fila) + ("browse",)
	elif fel == "lista" and _ID_LISTA.match(id_):
		e, c, capat = yt.lista(id_) + ("browse",)
	elif fel == "inrudite" and _ID.match(id_):
		e, c, capat = yt.inrudite(id_) + ("next",)
	else:
		return {"result": False, "message": _t(N_("Cererea nu e bună."))}
	return {"result": True, "elemente": [cuPozaWeb(x) for x in (e or [])], "cont": c, "capat": capat,
		"cautari": yt.stare.cautari()}


def setari(argumente=None):
	"""the TV screen's MENU settings (config.plugins.hdsyoutube): quality and how YouTube opens from Applications"""
	from Components.config import config
	import Screens.HdsYouTube  # noqa: F401  (defines config.plugins.hdsyoutube)
	c = config.plugins.hdsyoutube
	schimbat = False
	for cheie in ("calitate", "deschide", "aspect", "date_bara", "redare_auto", "urmeaza", "repetare", "amestecare", "subtitrari", "piste_audio", "multicanal", "formate_avansate", "hdr", "cont_pagina", "bara_completa"):
		v = (argumente or {}).get(cheie)
		element = getattr(c, cheie)
		if v and v in [x for x, _n in element.choices.choices] and v != element.value:
			element.value = v
			element.save()
			schimbat = True
 # the country of the charts (YTN2): Automat or any country the screen offers
	from Screens.HdsYouTube import tari, taraAutomata, numeTara
	tariBune = tari()
	v = ((argumente or {}).get("tara") or "").strip()
	if v and (v == "auto" or v in [x for x, _n in tariBune]) and v != c.tara.value:
		c.tara.value = v
		c.tara.save()
		schimbat = True
	if schimbat:
		c.save()
		config.save()
	rez = dict((k, {"valoare": getattr(c, k).value,
	 "alegeri": [[x, _t(n)] for x, n in getattr(c, k).choices.choices]}) for k in ("calitate", "deschide", "aspect", "date_bara", "redare_auto", "urmeaza", "repetare", "amestecare", "subtitrari", "piste_audio", "multicanal", "formate_avansate", "hdr", "cont_pagina", "bara_completa"))
	rez["tara"] = {"valoare": c.tara.value if c.tara.value != "AUTO" else "auto",
	 "alegeri": [["auto", u"%s (%s)" % (_t("Automat"), numeTara(taraAutomata()))]] + [[x, n] for x, n in tariBune]}
	return {"result": True, "setari": rez}


def rute(baza, resource):
	class PaginaContResource(baza):
		schimbaCeva = True

		def render_GET(self, request):
			return self._eroare(request, _t(N_("Se trimite cu POST.")), 405)

		def render_POST(self, request):
			action, video = _arg(request, b"action"), _arg(request, b"id")
			from Components.HdsYouTubePagina import adresa
			try:
				adresa(action, video)
			except ValueError:
				return self._eroare(request, _t(N_('Pagina contului nu este validă.')), 400)
			try:
				from Screens.InfoBar import InfoBar
				return self._raspunde(request, paginaCont(InfoBar.instance.session, action, video))
			except Exception:
				return self._eroare(request, _t(N_('Pagina YouTube nu a putut fi deschisă pe receptor. Încearcă din nou din Aplicații.')), 503)

	class AccountResource(baza):
		def render_GET(self, request):
			from Components.HdsYouTubeCont import account
			google = account()
			state = google.status()
			if not state["linked"] or state.get("display_name"):
				return self._raspunde(request, {"result":True, "account":_account_state(state)})
			from twisted.internet.threads import deferToThread
			from twisted.web.server import NOT_DONE_YET
			closed = [False]
			request.notifyFinish().addErrback(lambda error:closed.__setitem__(0,True))
			def work():
				google = account()
				if google.status()["linked"] and not google.status().get("display_name"):
					try:
						from Screens.HdsYouTube import numeContGoogle
						numeContGoogle(google)
					except Exception:
						pass
				return {"result":True, "account":_account_state(google.status())}
			def done(result):
				if not closed[0] and not getattr(request, "finished", False):
					request.write(self._raspunde(request,result))
					request.finish()
			deferToThread(work).addCallbacks(done,lambda error:done({"result":False,
				"message":_t(N_("Conectarea contului Google nu este disponibilă acum."))}))
			return NOT_DONE_YET

		def render_POST(self, request):
			from twisted.internet.threads import deferToThread
			from twisted.web.server import NOT_DONE_YET
			from Components.HdsYouTubeCont import account, Error
			action = _arg(request, b"action")
			if action not in ("start", "poll", "disconnect"):
				return self._eroare(request, _t(N_("Invalid account action.")), 400)
			closed = [False]
			request.notifyFinish().addErrback(lambda error:closed.__setitem__(0,True))
			def work():
				try:
					return {"result":True, "account":_account_state(getattr(account(),action)())}
				except Error as error:
					return {"result":False,"message":_t(str(error))}
			def done(result):
				if not closed[0] and not getattr(request, "finished", False):
					request.write(self._raspunde(request,result))
					request.finish()
			deferToThread(work).addCallbacks(done,lambda error:done({"result":False,"message":_t(N_("Conectarea contului Google nu este disponibilă acum."))}))
			return NOT_DONE_YET

	class ListeResource(baza):
		def render_GET(self, request):
			from twisted.internet.threads import deferToThread
			from twisted.web.server import NOT_DONE_YET
			argumente = dict((k, _arg(request, k.encode())) for k in ("fel", "q", "id", "cont", "capat", "fila"))
			inchisa = [False]

			def deconectata(_motiv):
				inchisa[0] = True

			def gata(rez):
				if not inchisa[0] and not getattr(request, "finished", False):
					request.write(self._raspunde(request, rez))
					request.finish()

			def esec(motiv):
				print("[HdsWebControl] youtube: %s" % motiv.getErrorMessage())
				gata({"result": False, "message": _t(N_("Această listă nu s-a putut încărca. Încearcă din nou."))})

			request.notifyFinish().addErrback(deconectata)
			deferToThread(liste, argumente["fel"] or "acasa", argumente["q"][:200], argumente["id"], argumente["cont"],
				argumente["capat"] or "browse", fila=argumente["fila"] or "videos").addCallbacks(gata, esec)
			return NOT_DONE_YET

	class RedaResource(baza):
		schimbaCeva = True

		def render_GET(self, request):
			return self._eroare(request, _t(N_("Se trimite cu POST.")), 405)

		def render_POST(self, request):
			vid = _arg(request, b"id")
			lista = _arg(request, b"lista")
			coada = _arg(request, b"coada") == "1"
			if (lista and not _ID_LISTA.fullmatch(lista)) or not (coada or lista or _ID.fullmatch(vid)):
				return self._eroare(request, _t(N_("Filmul nu e bun.")), 400)
			try:
				from Screens.InfoBar import InfoBar
				from Screens.HdsYouTube import redaId
				redaId(InfoBar.instance.session, vid, lista=lista or None, coada=coada)
				return self._raspunde(request, {"result": True, "message": _t(N_("Filmul pornește pe televizor."))})
			except Exception as e:
				print("[HdsWebControl] youtube-play: %s" % e)
				return self._eroare(request, _t(N_("Eroare pe receptor.")), 500)

	class CoadaResource(baza):
		schimbaCeva = True

		def render_GET(self, request):
			return self._raspunde(request, liste("coada"))

		def render_POST(self, request):
			Y, yt = _yt()
			op = _arg(request, b"op")
			if op == "sterge-vazute":
				yt.stare.sterge_vazute()
			elif op in ("adauga", "sterge", "goleste"):
				try:
					yt.stare.modifica_coada(op, {"id": _arg(request, b"id"), "titlu": _arg(request, b"titlu")[:200]})
				except ValueError:
					return self._eroare(request, _t(N_("The queue is full or the video id is invalid.")), 400)
			else:
				return self._eroare(request, _t(N_("Invalid queue action.")), 400)
			return self._raspunde(request, {"result": True, "elemente": [cuPozaWeb(x) for x in yt.stare.coada()]})

	class SetariResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, setari())
			except Exception as e:
				print("[HdsWebControl] youtube-settings: %s" % e)
				return self._eroare(request, _t(N_("Eroare pe receptor.")), 500)

		def render_POST(self, request):
			try:
				return self._raspunde(request, setari(dict((k, _arg(request, k.encode())) for k in ("calitate", "deschide", "tara", "aspect", "date_bara", "redare_auto", "urmeaza", "repetare", "amestecare", "subtitrari", "piste_audio", "multicanal", "formate_avansate", "hdr", "cont_pagina", "bara_completa"))))
			except Exception as e:
				print("[HdsWebControl] youtube-settings: %s" % e)
				return self._eroare(request, _t(N_("Eroare pe receptor.")), 500)

	class PozaResource(baza):
		"""GET /api/youtube-photo?fel=&id=: a tile's picture through the receiver (YTM1212A); 404 with an empty body
		when it does not come (the page tries again, then hides the picture)"""

		def render_GET(self, request):
			from twisted.internet import reactor
			from twisted.internet.threads import deferToThreadPool
			from twisted.web.server import NOT_DONE_YET
			fel, id_ = _arg(request, b"fel"), _arg(request, b"id")
			adresa = adresaPozaYouTube(fel, id_) if fel in FELURI_POZA and _ID_POZA.match(id_) else ""
			if not adresa:
				return lipsa(request)
			inchisa = [False]

			def gata(rez):
				if inchisa[0] or getattr(request, "finished", False):
					return
				if not rez:
					request.write(lipsa(request))
				else:
					request.setResponseCode(200)
					request.setHeader(b"content-type", rez[1])
					request.setHeader(b"cache-control", b"private, max-age=86400")
					request.setHeader(b"x-content-type-options", b"nosniff")
					request.write(rez[0])
				request.finish()

			def esec(motiv):
				print("[HdsWebControl] youtube-photo: %s" % motiv.getErrorMessage())
				gata(None)

			request.notifyFinish().addErrback(lambda _motiv: inchisa.__setitem__(0, True))
			deferToThreadPool(reactor, _firePoze(), pozaWeb, fel, id_, adresa, _ytPoze()).addCallbacks(gata, esec)
			return NOT_DONE_YET

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			from .meniu_comun_web import pagina as pagina_comuna
			return pagina_comuna(request, pagina_text)

	return {b"youtube": ListeResource(), b"youtube-play": RedaResource(), b"youtube-queue": CoadaResource(), b"youtube-settings": SetariResource(), b"youtube-account": AccountResource(), b"youtube-account-page": PaginaContResource(), b"youtube-photo": PozaResource()}, PaginaResource()


def lipsa(request):
	"""the answer for a picture that is not there: 404, empty, not kept by the browser"""
	request.setResponseCode(404)
	request.setHeader(b"content-type", b"text/plain; charset=utf-8")
	request.setHeader(b"cache-control", b"no-store")
	return b""


def pagina_text(stil, config):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__", config)


PAGINA = r"""<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>YouTube</title>
<style>__STIL_COMUN__
#yt{width:100%;max-width:1200px;margin:0 auto;padding-bottom:24px;box-sizing:border-box;}
#yt *{box-sizing:border-box;min-width:0;}
h1{font-size:1.6rem;margin:0 0 6px;}
.intro{color:var(--text-slab);margin:0 0 14px;line-height:1.5;}
.bara{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 12px;}
button{font:inherit;color:var(--text);background:var(--panou);border:1px solid var(--bordura);border-radius:8px;
 padding:8px 14px;min-height:44px;cursor:pointer;}
button.ales{background:var(--panou);border-color:var(--accent);box-shadow:inset 0 -3px var(--accent);color:var(--text);}
.bara button.ales:focus,.bara button.ales:hover{background:var(--accent);border-color:var(--accent);color:#fff;box-shadow:none;}
#googlePanel{border:1px solid var(--bordura);border-radius:8px;padding:14px;margin:0 0 14px;}
#googleConnect{margin:0 0 14px;background:var(--accent);color:#fff;}
.cont-icon{width:1.1em;height:1.1em;vertical-align:middle;fill:currentColor;}
button:focus-visible,input:focus-visible{outline:3px solid var(--accent);outline-offset:2px;}
form{display:flex;gap:8px;margin:0 0 12px;}
input[type=search]{flex:1;font:inherit;color:var(--text);background:var(--panou);border:1px solid var(--bordura);border-radius:8px;padding:8px 12px;min-height:44px;}
.stare{padding:10px 14px;border:1px solid var(--bordura);border-radius:8px;background:var(--panou);margin:0 0 12px;}
.stare.rau{color:#ffb4ab;border-color:#a84d47;}
.raft{grid-column:1/-1;margin:14px 0 0;font-size:1rem;}
.cautari{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 12px;}
.cautari button{min-height:36px;padding:4px 10px;font-size:.9rem;}
#titlu{font-size:1.15rem;margin:0 0 10px;}
#lista{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px 12px;}
.card{background:transparent;border:0;display:flex;flex-direction:column;}
.card .poza{position:relative;display:block;width:100%;aspect-ratio:16/9;background:#141b30;border-radius:8px;overflow:hidden;
 padding:0;min-height:0;border:0;cursor:pointer;}
.card .poza:focus-visible{outline:4px solid #fff;outline-offset:2px;}
.card img{width:100%;height:100%;object-fit:cover;display:block;}
.card .canal-poza img{object-fit:contain;}
.durata{position:absolute;right:6px;bottom:6px;background:rgba(10,10,10,.85);color:#fff;border-radius:4px;padding:1px 6px;
 font-size:.8rem;font-weight:600;}
.durata.direct{background:#c4302b;text-transform:uppercase;}
.card .corp{padding:8px 2px 0;display:flex;flex-direction:column;gap:3px;flex:1;}
.card .nume{font-weight:600;line-height:1.3;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;}
.card .mic{color:var(--text-slab);font-size:.88rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.card .butoane{display:flex;gap:6px;flex-wrap:wrap;margin-top:auto;padding-top:6px;}
#mai{margin:14px auto 0;display:block;}
.setari{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0 0;padding-top:12px;border-top:1px solid var(--bordura);}
.setari label{display:flex;flex-direction:column;gap:4px;color:var(--text-slab);font-size:.9rem;}
.setari select{font:inherit;color:var(--text);background:var(--panou);border:1px solid var(--bordura);border-radius:8px;padding:8px;min-height:44px;}
[hidden]{display:none!important;}
</style>
</head>
<body>
<main id="yt">
<h1>YouTube</h1>
<p class="intro">Cauți aici și pornești filmul pe receptor. Poți conecta contul Google cu un cod.</p>
<button type="button" id="googleConnect">Conectează contul Google</button>
<div class="bara">
<button type="button" data-fel="acasa" class="ales">Acasă</button>
<button type="button" id="contulMeu"><svg class="cont-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="7" r="4"/><path d="M4 22v-4a8 8 0 0 1 16 0v4z"/></svg> Contul meu</button>
<button type="button" data-fel="muzica">Muzică</button>
<button type="button" data-fel="jocuri">Jocuri</button>
<button type="button" data-fel="stiri">Știri</button>
<button type="button" data-fel="sport">Sport</button>
<button type="button" data-fel="podcast">Podcasturi</button>
<button type="button" data-fel="live">În direct</button>
<button type="button" data-fel="cauta">Caută</button>
<button type="button" data-fel="vazute">Văzute</button>
<button type="button" data-fel="coada">Queue</button>
<button type="button" id="redaCoada">Play queue</button>
<button type="button" id="golesteCoada">Clear queue</button>
<button type="button" id="stergeVazute">Clear watched videos</button>
</div>
<div class="bara" id="googleTabs" hidden>
<button type="button" data-fel="subscriptions">Abonamente</button>
<button type="button" data-fel="account-history">Istoricul contului</button>
<button type="button" data-fel="watch-later">Vizionez mai târziu</button>
<button type="button" data-fel="my-playlists">Playlisturile mele</button>
</div>
<section id="googlePanel" hidden aria-label="Contul meu">
<p id="googleState" dir="auto" role="status" aria-live="polite"></p><div id="googleSteps" dir="auto"></div><p><a id="googleUrl" target="_blank" rel="noopener noreferrer"></a> <strong id="googleCode"></strong></p>
<button type="button" id="googleLink" disabled>Conectează contul Google</button><button type="button" id="googleDisconnect" disabled>Disconnect</button>
<button type="button" id="googleRetry" hidden>Încearcă din nou.</button>
<canvas id="googleQr" width="264" height="264" hidden aria-label="Cod QR pentru conectarea Google"></canvas>
<p id="googleLimits"></p>
</section>
<form id="forma" hidden><input type="search" id="q" placeholder="Ce cauți pe YouTube?" aria-label="Ce cauți pe YouTube?"><button type="submit">Caută</button></form>
<div class="cautari" id="cautari"></div>
<div class="stare" id="stare" role="status" aria-live="polite" hidden></div>
<h2 id="titlu"></h2>
<p><a href="/tracks">Audio and subtitles</a></p>
<details><summary>Google account</summary>
<button type="button" id="googleUnlink" disabled>Deconectează contul nativ</button>
<p>Pagina oficială folosește contul conectat în navigatorul receptorului.</p>
<button type="button" data-cont="account" style="background:#185db0;color:white">Deschide contul în pagina YouTube</button>
<button type="button" data-cont="home">Recomandările contului</button>
<button type="button" data-cont="history">Istoricul contului</button>
<button type="button" data-cont="watch-later">Vizionează mai târziu</button>
<button type="button" data-cont="disconnect">Disconnect pagina contului YouTube</button>
</details>
<div id="lista"></div>
<button type="button" id="mai" hidden>Mai multe</button>
<div class="setari"><label>Calitatea<select id="calitate"></select></label><label>YouTube din Aplicații<select id="deschide"></select></label><label>Țara<select id="tara"></select></label><label>Aspect<select id="aspect"></select></label><label>Datele detaliate în bara de redare<select id="date_bara"></select></label><label>Redare automată<select id="redare_auto"></select></label><label>Anunțul clipului următor<select id="urmeaza"></select></label><label>Repeat<select id="repetare"></select></label><label>Shuffle<select id="amestecare"></select></label><label>Subtitles<select id="subtitrari"></select></label><label>Additional audio tracks (next video)<select id="piste_audio"></select></label><label>Multichannel sound (5.1, next video)<select id="multicanal"></select></label><label>Hardware VP9/AV1 (next video)<select id="formate_avansate"></select></label><label>HDR on supported hardware (next video)<select id="hdr"></select></label><label>Pentru cont folosește pagina YouTube<select id="cont_pagina"></select></label><label>A doua bară cu toate componentele imaginii<select id="bara_completa"></select></label></div>
</main>
<script>
var CFG=__CONFIG__;
var FEL="acasa", CONT=null, CAPAT="browse", STIVA=[], LIST_GEN=0;
function adresa(cale){return CFG.jeton?cale+(cale.indexOf("?")<0?"?":"&")+"token="+encodeURIComponent(CFG.jeton):cale;}
function el(id){return document.getElementById(id);}
function mesaj(t,rau){var s=el("stare");s.hidden=!t;s.textContent=t||"";s.className="stare"+(rau?" rau":"");}
async function cere(cale,post){
 var opt={credentials:"same-origin",cache:"no-store",headers:{}};
 if(post){opt.method="POST";if(CFG.csrf){opt.headers["X-HDS-CSRF"]=CFG.csrf;}}
 var r=await fetch(adresa(cale),opt),d;
 try{d=await r.json();}catch(e){throw new Error("Receptorul a răspuns neașteptat.");}
 if(!r.ok||!d.result){var err=new Error(d.message||"Nu am putut termina. Încearcă din nou.");err.hds=true;throw err;}
 return d;
}
function eroare(e){return e&&e.hds&&e.message?e.message:"Receptorul nu răspunde. Verifică legătura și încearcă din nou.";}
var googleTimer,googleLinked=false,googleAccount=null,googleBusy=false,googleWaiting=false,chosenTab=null,chosenMainTab=null;
var ACCOUNT_KINDS=["subscriptions","my-playlists","account-history","watch-later"];
var CONT_PAGINA=false,googlePage=false;
async function deschideCont(action,id){
 try{var d=await cere("/api/youtube-account-page?action="+encodeURIComponent(action)+"&id="+encodeURIComponent(id||""),true);mesaj(d.message,false);}
 catch(e){mesaj(eroare(e),true);}
}
document.querySelectorAll("button[data-cont]").forEach(function(b){b.addEventListener("click",function(){
 var action=b.getAttribute("data-cont");
 if(action==="account"){conecteazaGoogle(true);}else{deschideCont(action);}
});});
function googleState(d){
 var a=d.account,wasLinked=googleLinked;googleAccount=a;googleLinked=!!a.linked;
 el("googleConnect").hidden=googleLinked&&!CONT_PAGINA;el("googleTabs").hidden=false;
 el("googleConnect").textContent=CONT_PAGINA||!a.client_available?"Deschide contul în pagina YouTube":el("googleLink").textContent;
 el("googleUnlink").disabled=!googleLinked;
 var accountButton=el("contulMeu");accountButton.lastChild.textContent=googleLinked?" "+"Cont: %s".replace("%s",a.display_name||"Conectat"):" "+"Cont";
 var page=googlePage||(!a.client_available&&!a.linked);
 el("googleState").textContent=page?"":a.message||(a.linked?"Google account linked.":"No Google account is linked.");
 var steps=page?a.page_steps:a.pending?["Pe telefon deschide google.com/device și scrie codul afișat.","Alege contul Google și confirmă. Abonamentele apar automat pe receptor."]:a.steps;el("googleSteps").textContent="";
 (steps||[]).forEach(function(t){var li=document.createElement("p");li.dir="auto";li.textContent=t;el("googleSteps").appendChild(li);});
 var polling=!!(a.pending&&a.seconds>0),pending=polling&&!page;
 el("googleCode").textContent=pending?a.code:"";el("googleUrl").textContent=pending?a.url:"";
 if(pending&&a.url){el("googleUrl").href=a.url;}else{el("googleUrl").removeAttribute("href");}
 var qr=el("googleQr"),matrix=pending?a.qr:null;qr.hidden=!(matrix&&matrix.length);
 if(!qr.hidden){var ctx=qr.getContext("2d"),step=Math.floor(qr.width/(matrix.length+8));ctx.fillStyle="white";ctx.fillRect(0,0,qr.width,qr.height);ctx.fillStyle="black";
 matrix.forEach(function(row,y){row.forEach(function(v,x){if(v){ctx.fillRect((x+4)*step,(y+4)*step,step,step);}});});}
 el("googleLimits").textContent=page?"":a.limitations||"";
 el("googleLink").hidden=!a.client_available||a.linked;
 el("googleRetry").hidden=a.client_available||a.linked||a.pending;
 el("googleLink").disabled=googleBusy||!a.client_available||a.linked||a.pending;
 el("googleDisconnect").hidden=page;el("googleDisconnect").disabled=!a.linked&&!a.pending;
 clearTimeout(googleTimer);if(polling){googleTimer=setTimeout(function(){googleAction("poll");},Math.max(1000,Math.min(a.seconds,a.poll_after||1)*1000));}
 if(pending){googleWaiting=true;el("googlePanel").hidden=false;}
 if(googleLinked&&!wasLinked&&googleWaiting){googleWaiting=false;el("googlePanel").hidden=true;alegeFila(document.querySelector('[data-fel="subscriptions"]'));}
}
async function googleAction(action){
 if(googleBusy){return;}googleBusy=true;el("googleLink").disabled=true;el("googleConnect").disabled=true;
 try{var d=await cere("/api/youtube-account?action="+action,true);googleBusy=false;googleState(d);if(action==="disconnect"){googleWaiting=false;el("googlePanel").hidden=true;alegeFila(document.querySelector('[data-fel="acasa"]'));}}
 catch(e){
  mesaj(eroare(e),true);
  var current=googleAccount;
  try{current=(await cere("/api/youtube-account")).account;}catch(ignore){}
  googleBusy=false;
  if(current){googleState({account:current});}
 }
 finally{googleBusy=false;el("googleConnect").disabled=false;}
}
async function conecteazaGoogle(page,retry){
 if(googleBusy){return;}
 googlePage=page||(!retry&&(!googleAccount||!googleAccount.client_available));
 googleWaiting=!googlePage;el("googlePanel").hidden=false;
 if(googleAccount){googleState({account:googleAccount});}
 if(googlePage){
  googleBusy=true;
  try{await deschideCont("account");}finally{googleBusy=false;if(googleAccount&&googleAccount.pending){googleState({account:googleAccount});}}
 }else{googleAction("start");}
}
el("googleConnect").addEventListener("click",async function(){await googleSettings;await googleStatus;conecteazaGoogle(CONT_PAGINA);});
el("contulMeu").addEventListener("click",async function(){await googleStatus;if(googleLinked){alegeFila(document.querySelector('[data-fel="subscriptions"]'));}else{conecteazaGoogle(false);}});
el("googleLink").addEventListener("click",function(){conecteazaGoogle(false);});
el("googleRetry").addEventListener("click",function(){conecteazaGoogle(false,true);});
el("googleDisconnect").addEventListener("click",function(){googleAction("disconnect");});
el("googleUnlink").addEventListener("click",function(){googleAction("disconnect");});
var googleStatus=cere("/api/youtube-account").then(googleState).catch(function(){});
// the tile's picture comes through the receiver (/api/youtube-photo, YTM1212A): the pages allow only img-src 'self'.
// One that does not come is asked again twice, then hidden (no broken picture icon).
function poza(p,src){var i=document.createElement("img"),n=0;i.loading="lazy";i.alt="";
 i.onerror=function(){if(++n<3){setTimeout(function(){i.src=src+"&r="+n;},1500*n);}else{i.remove();}};
 i.src=src;p.appendChild(i);}
function buton(text,f){var b=document.createElement("button");b.type="button";b.textContent=text;b.addEventListener("click",f);return b;}
function card(e){
 if(e.fel==="raft"){var h=document.createElement("h3");h.className="raft";h.textContent=e.titlu;return h;}
 var c=document.createElement("div");c.className="card";
 var p=document.createElement("button");p.type="button";p.className="poza"+(e.fel==="canal"?" canal-poza":"");p.title=e.titlu;
 if(e.poza_web){poza(p,adresa(e.poza_web));}
 if(e.live||((e.fel==="film"||e.fel==="lista")&&e.durata)){var d=document.createElement("span");d.className="durata"+(e.live?" direct":"");d.textContent=e.live?"în direct":e.durata;p.appendChild(d);}
 p.addEventListener("click",function(){if(e.fel==="film"){pePoza(e);}else if(e.fel==="canal"||e.fel==="lista"){deschide(e.fel,"",e.id,e.titlu);}});
 c.appendChild(p);
 var corp=document.createElement("div");corp.className="corp";
 var n=document.createElement("div");n.className="nume";n.title=e.titlu;
 n.appendChild(document.createTextNode((e.fel==="canal"?"Canal: ":e.fel==="lista"?"Listă: ":"")+e.titlu));
 corp.appendChild(n);
 var a=document.createElement("div");a.className="mic";
 if(e.autor_id&&e.autor){a.appendChild(buton(e.autor,function(){deschide("canal","",e.autor_id,e.autor);}));}
 else{a.textContent=e.autor||"";}if(e.autor){corp.appendChild(a);}
 var m=document.createElement("div");m.className="mic";m.textContent=[e.vizionari,e.data].filter(Boolean).join("  ·  ");if(m.textContent){corp.appendChild(m);}
 var bs=document.createElement("div");bs.className="butoane";
 if(e.fel==="film"){
  bs.appendChild(buton("Add to queue",function(){coada("adauga",e);}));
  if(FEL==="coada"){bs.appendChild(buton("Remove from queue",function(){coada("sterge",e);}));}
  bs.appendChild(buton("Pe televizor",function(){pePoza(e);}));
  bs.appendChild(buton("Asemănătoare",function(){deschide("inrudite","",e.id,"Asemănătoare: "+e.titlu);}));
 }
 if(e.fel==="canal"){
  [["Videos","videos"],["Playlists","playlists"],["Live streams","streams"]].forEach(function(tab){bs.appendChild(buton(tab[0],function(){deschide("canal","",e.id,e.titlu,tab[1]);}));});
 }
 if(e.fel==="lista"){bs.appendChild(buton("Play all",function(){redaLista(e.id);}));bs.appendChild(buton("Deschide",function(){deschide("lista","",e.id,e.titlu);}));}
 if(e.fel==="film"&&e.autor_id){bs.appendChild(buton("Canalul",function(){deschide("canal","",e.autor_id,e.autor);}));}
 if(e.fel==="film"){bs.appendChild(buton("Deschide clipul în pagina contului YouTube",function(){deschideCont("video",e.id);}));}
 corp.appendChild(bs);c.appendChild(corp);return c;
}
async function pePoza(e){mesaj("Pornesc filmul pe televizor...",false);try{var d=await cere("/api/youtube-play?id="+encodeURIComponent(e.id),true);mesaj(d.message||"Filmul pornește pe televizor.",false);}catch(x){mesaj(eroare(x),true);}}
async function coada(op,e){
 try{await cere("/api/youtube-queue?op="+encodeURIComponent(op)+"&id="+encodeURIComponent(e&&e.id||"")+"&titlu="+encodeURIComponent(e&&e.titlu||""),true);
 if(FEL==="coada"){incarca("coada","","","Queue");}else if(op==="sterge-vazute"&&FEL==="vazute"){incarca("vazute","","","Văzute");}
 }catch(x){mesaj(eroare(x),true);}
}
async function redaLista(id){try{var d=await cere("/api/youtube-play?"+(id?"lista="+encodeURIComponent(id):"coada=1"),true);mesaj(d.message||"",false);}catch(x){mesaj(eroare(x),true);}}
el("redaCoada").addEventListener("click",function(){redaLista("");});
el("golesteCoada").addEventListener("click",function(){coada("goleste");});
el("stergeVazute").addEventListener("click",function(){coada("sterge-vazute");});
function arata(d,titlu,adauga){
 var l=el("lista");if(!adauga){l.textContent="";}
 el("titlu").textContent=titlu||"";
 (d.elemente||[]).forEach(function(e){l.appendChild(card(e));});
 CONT=d.cont||null;CAPAT=d.capat||"browse";el("mai").hidden=!CONT;
 if(!adauga){mesaj((d.elemente||[]).length?"":(FEL==="cauta"||FEL==="live")&&!el("q").value?"":"Nu am găsit nimic aici.",false);}
 var cs=el("cautari");cs.textContent="";
 if(FEL==="cauta"){(d.cautari||[]).forEach(function(t){cs.appendChild(buton(t,function(){el("q").value=t;incarca("cauta",t);}));});}
}
async function incarca(fel,q,id,titlu,fila){
 if(ACCOUNT_KINDS.indexOf(fel)>=0&&!googleLinked){++LIST_GEN;var names={"subscriptions":"abonamentele","my-playlists":"playlisturile tale","account-history":"istoricul contului","watch-later":"lista Vizionez mai târziu"};mesaj("Leagă contul Google ca să vezi %s. Apasă butonul Cont.".replace("%s",names[fel]),false);return;}
 var generation=++LIST_GEN;
 mesaj("Se încarcă...",false);
 try{var d=await cere("/api/youtube?fel="+fel+"&q="+encodeURIComponent(q||"")+"&id="+encodeURIComponent(id||"")+"&fila="+encodeURIComponent(fila||"videos"));if(generation===LIST_GEN){arata(d,titlu||(q?"Caută: "+q:""));}}
 catch(e){if(generation===LIST_GEN){mesaj(eroare(e),true);}}
}
function deschide(fel,q,id,titlu,fila){incarca(fel,q,id,titlu,fila);}
function alegeFila(b){
 if(!b){return;}
 FEL=b.getAttribute("data-fel");
 if(chosenTab&&chosenTab!==b){chosenTab.classList.remove("ales");chosenTab.setAttribute("aria-selected","false");}
 b.classList.add("ales");b.setAttribute("aria-selected","true");chosenTab=b;
 var main=ACCOUNT_KINDS.indexOf(FEL)>=0?el("contulMeu"):b;
 if(chosenMainTab&&chosenMainTab!==main){chosenMainTab.classList.remove("ales");}
 main.classList.add("ales");chosenMainTab=main;
 el("forma").hidden=!(FEL==="cauta"||FEL==="live");
 if(FEL!=="cauta"&&FEL!=="live"){el("q").value="";}
 el("lista").textContent="";el("titlu").textContent="";el("mai").hidden=true;
 if(FEL==="cauta"||FEL==="live"){el("q").focus();}
 incarca(FEL,el("q").value,"",b.textContent);
}
document.querySelectorAll(".bara button[data-fel]").forEach(function(b){if(b.classList.contains("ales")){chosenTab=chosenMainTab=b;}b.addEventListener("click",function(){alegeFila(b);});});
el("forma").addEventListener("submit",function(ev){ev.preventDefault();var q=el("q").value.trim();if(q){incarca(FEL,q);}});
el("mai").addEventListener("click",async function(){
 if(!CONT){return;}
 var generation=LIST_GEN;
 try{var d=await cere("/api/youtube?cont="+encodeURIComponent(CONT)+"&capat="+CAPAT);if(generation===LIST_GEN){arata(d,el("titlu").textContent,true);}}catch(e){if(generation===LIST_GEN){mesaj(eroare(e),true);}}
});
function setari(d){
 CONT_PAGINA=!!(d.setari.cont_pagina&&d.setari.cont_pagina.valoare==="da");["calitate","deschide","tara","aspect","date_bara","redare_auto","urmeaza","repetare","amestecare","subtitrari","piste_audio","multicanal","formate_avansate","hdr","cont_pagina","bara_completa"].forEach(function(k){if(!d.setari[k]){return;}var s=el(k);s.textContent="";d.setari[k].alegeri.forEach(function(a){var o=document.createElement("option");o.value=a[0];o.textContent=a[1];o.selected=a[0]===d.setari[k].valoare;s.appendChild(o);});});if(typeof googleAccount!=="undefined"&&googleAccount){googleState({account:googleAccount});}}
["calitate","deschide","tara","aspect","date_bara","redare_auto","urmeaza","repetare","amestecare","subtitrari","piste_audio","multicanal","formate_avansate","hdr","cont_pagina","bara_completa"].forEach(function(k){el(k).addEventListener("change",async function(){try{setari(await cere("/api/youtube-settings?"+k+"="+encodeURIComponent(el(k).value),true));mesaj("Setarea s-a salvat.",false);}catch(e){mesaj(eroare(e),true);}});});
var googleSettings=cere("/api/youtube-settings").then(setari).catch(function(){});
incarca("acasa","","","Acasă");
</script>
</body>
</html>"""


TEXTE_PAGINA = {"html": (
 N_('Contul meu'), N_('Conectează contul Google'), N_('Abonamente'), N_('Playlisturile mele'), N_('Deconectează contul nativ'),
 N_('A doua bară cu toate componentele imaginii'),
 N_('Pentru cont folosește pagina YouTube'), N_('Deschide contul în pagina YouTube'),
 N_('Recomandările contului'), N_('Istoricul contului'), N_('Vizionează mai târziu'),
 N_('Disconnect pagina contului YouTube'), N_('Deschide clipul în pagina contului YouTube'),
 N_('Pagina oficială folosește contul conectat în navigatorul receptorului.'),
 N_('Google account'), N_('Disconnect'), N_('Încearcă din nou.'),
 N_('Istoricul contului'), N_('Vizionez mai târziu'), N_('Cod QR pentru conectarea Google'),
 N_('Multichannel sound (5.1, next video)'), N_('Hardware VP9/AV1 (next video)'), N_('HDR on supported hardware (next video)'),
 N_('Additional audio tracks (next video)'),
 N_('Subtitles'), N_('Audio and subtitles'),
 N_('Queue'), N_('Play queue'), N_('Clear queue'), N_('Clear watched videos'), N_('Repeat'), N_('Shuffle'),
 N_("YouTube"),
 N_("Cauți aici și pornești filmul pe receptor. Poți conecta contul Google cu un cod."),
 N_("Acasă"), N_("Caută"), N_("În direct"), N_("Văzute"), N_("Ce cauți pe YouTube?"), N_("Mai multe"),
 N_("Calitatea"), N_("YouTube din Aplicații"), N_("Muzică"), N_("Jocuri"), N_("Știri"), N_("Sport"),
 N_("Podcasturi"), N_("Țara"), N_("Aspect"), N_("Datele detaliate în bara de redare"), N_("Redare automată"), N_("Anunțul clipului următor"),
 ), "js": (
 N_('Cont: %s'), N_('Conectat'), N_('Cont'),
 N_('Leagă contul Google ca să vezi %s. Apasă butonul Cont.'),
 N_('abonamentele'), N_('playlisturile tale'), N_('istoricul contului'), N_('lista Vizionez mai târziu'),
 N_('Pe telefon deschide google.com/device și scrie codul afișat.'),
 N_('Alege contul Google și confirmă. Abonamentele apar automat pe receptor.'),
 N_('Deschide contul în pagina YouTube'),
 N_('Google account linked.'), N_('No Google account is linked.'),
 N_('Videos'), N_('Playlists'), N_('Live streams'),
 N_('Queue'), N_('Add to queue'), N_('Remove from queue'), N_('Play all'),
 N_("Receptorul a răspuns neașteptat."), N_("Nu am putut termina. Încearcă din nou."),
 N_("Receptorul nu răspunde. Verifică legătura și încearcă din nou."),
 N_("în direct"), N_("Canal: "), N_("Listă: "), N_("Pe televizor"), N_("Pornesc filmul pe televizor..."),
 N_("Filmul pornește pe televizor."), N_("Asemănătoare"), N_("Asemănătoare: "), N_("Deschide"), N_("Canalul"),
 N_("Nu am găsit nimic aici."), N_("Se încarcă..."), N_("Caută: "),N_("Setarea s-a salvat."),
)}


def _traducePagina(sablon, fel="pagina"):
	"""the template in the receiver's language; without the HdsWebControl package (PC tests), as it is"""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
