# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# ecran_pornire_web.py: "Startup screen" in web interface (HdsWebControl), the pair of the screen on TV
# (Screens/HdsEcranPornire.py). Same data and same commands, from the same module, Components/HdsEcranePornire.py.
#
# The page has the same layout as the screen on TV: at the top the groups ("All", "Logo", "Nature", ..., "My photos" when
# they exist), below are the screens in rows and columns (borders arrange themselves based on space, even on phone), with
# the "currently set" sign on the one set and "delete" on those that can be deleted (not the factory screen, nor the one currently
# set), then "Restore deleted screens" when the user has deleted one. At the bottom, the bar with the chosen screen,
# "Set on receiver" and "Factory screen" (blue key on TV); further down, sending a personal photo, with photo limit. Photos
# have no text: the row with sites and version is written by the receiver over the photo, at startup. The page is in
# Romanian, so the names of the groups and screens also come in Romanian (list("ro")).
#
# Routes (all via HdsJsonResource common gateway: local network, then ?token= or associated browser
# cookie; any state-changing operation requires cookie, POST, same origin,
#   and panel CSRF header): GET /api/screens groups, screens, own photos, current screen
#   GET /api/screens?community=1 completes list from server, on separate thread GET
#   /api/screen-photo?source=gallery|own|community&id=.. thumbnail
#   POST /api/screen-select?source=..&id=.. sets screen (separate
#   thread) POST /api/screen-delete?source=gallery|own&id=.. deletes a screen from gallery or
#                                                     own photo (no source: own photo with that
#   id, otherwise gallery screen) POST /api/screen-at-location "Put back
#   deleted screens" POST /api/screen-upload?name=.. photo as raw bytes in body (application/octet-stream;
#                                                     size limit enforced by _CerereHds from
#   plugin.py after path) GET /screens page
#
# THREAD: setting and converting a photo write to flash and can take several seconds, so they are NOT done on thread enigma2
# (it would freeze the TV): separate thread + simple dictionary + eTimer which sends the response (callLater does not wake
# the image reactor loop). The job flag falls only when the thread has finished, not at the "took too long" response:
# otherwise a second request would start a second conversion next to the first. The file imports nothing from enigma2 on
# load: PC tests provide fake providers.

import hashlib
import json
import threading
import time

try:
	from twisted.web.server import NOT_DONE_YET
except ImportError:          # on PC, without Twisted
	NOT_DONE_YET = 1


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _ep():
	from Components import HdsEcranePornire
	return HdsEcranePornire


def _sigla():
	from Components import HdsSiglaAnimata
	return HdsSiglaAnimata


def _jurnal(text):
	try:
		from . import plugin
		plugin._jurnal(text)
	except Exception:
		print("[HdsWebControl] %s" % text)


def _adresa(request):
	try:
		from . import plugin
		return plugin._adresaClient(request)
	except Exception:
		return "?"


def _arg(request, cheie, implicit=b""):
	return request.args.get(cheie, [implicit])[0].decode("ascii", "replace")


def _rezolutie():
	try:
		from enigma import getDesktop
		d = getDesktop(0).size()
		return "1920x1080" if d.width() >= 1920 and d.height() >= 1080 else "1280x720"
	except Exception:
		return "1920x1080"


def date(limba="ro", ep=None, rezolutie="1920x1080", comunitate=True, contributor=None, privat=None):
	"""Body of GET /api/screens: exactly what the TV screen uses. private: receiver proof for the user's
	private logos (ep.contextPrivat(), read on the reactor thread)."""
	ep = ep or _ep()
	optiuni = {"comunitate": comunitate, "rezolutie": rezolutie}
	if contributor:
		optiuni["contributor"] = contributor
	if privat:
		optiuni["privat"] = privat
	d = ep.lista(limba, **optiuni)
	d["result"] = True
	return d


class _Stare(object):
	"""Only one job of each type at a time in the entire process: one photo conversion, one screen setting."""
	conversie = [False]
	punere = [False]
	ceasuri = []
	legaturi = {}
	poze = threading.BoundedSemaphore(4)


def porneste_pe_fir(request, lucru, steag, timeout_s, fabrica_ceas=None, jpeg=False):
	"""`lucru` (no parameters, prepared on the reactor thread) runs on a separate thread; response is sent by a
	eTimer on thread enigma2. `lucru` returns its response body (body, cod_http). `steag` is [bool], set to True while
	the thread runs. Returns NOT_DONE_YET."""
	if fabrica_ceas is None:
		from enigma import eTimer as fabrica_ceas
	rezultat = {}
	pornit = time.time()

	def fir():
		try:
			corp = lucru()
			cod = 200
			if isinstance(corp, tuple):
				corp, cod = corp
			if jpeg and isinstance(corp, bytes):
				rezultat["gata"] = (corp, cod)
				return
			# The gallery can be large; its encoding is part of the background
			# job. The request object remains exclusively on the reactor thread.
			codor = json.JSONEncoder(ensure_ascii=False)
			corp = b"".join(parte.encode("utf-8", "replace") for parte in codor.iterencode(corp))
			rezultat["gata"] = (corp, cod)
		except Exception as eroare:
			rezultat["eroare"] = str(eroare)
		finally:
			if jpeg:
				_Stare.poze.release()
			steag[0] = False        # the task has truly finished

	def trimite(corp, cod=200):
		try:
			if jpeg and cod == 200:
				tag = b'"' + hashlib.sha256(corp).hexdigest().encode("ascii") + b'"'
				request.setHeader(b"etag", tag)
				request.setHeader(b"content-type", b"image/jpeg")
				request.setHeader(b"cache-control", b"private, max-age=86400")
				request.setHeader(b"x-content-type-options", b"nosniff")
				if request.getHeader(b"if-none-match") == tag:
					cod, corp = 304, b""
			else:
				request.setHeader(b"content-type", b"application/json; charset=utf-8")
				request.setHeader(b"cache-control", b"no-store")
			request.setResponseCode(cod)
			request.write(corp if isinstance(corp, bytes) else
				json.dumps(corp, ensure_ascii=False).encode("utf-8", "replace"))
			request.finish()
		except Exception as eroare:
			_jurnal("ecran de pornire: nu am putut trimite raspunsul (client plecat?): %s" % eroare)

	ceas = fabrica_ceas()
	_Stare.ceasuri.append(ceas)

	def opreste():
		try:
			ceas.stop()
		except Exception:
			pass
		try:
			_Stare.legaturi.pop(id(ceas), None)
			_Stare.ceasuri.remove(ceas)
		except ValueError:
			pass

	def verifica():
		if "gata" in rezultat:
			opreste()
			gata = rezultat["gata"]
			if isinstance(gata, tuple):
				trimite(gata[0], gata[1])
			else:
				trimite(gata)
		elif "eroare" in rezultat:
			opreste()
			_jurnal("ecran de pornire: eroare in firul separat: %s" % rezultat["eroare"])
			trimite({"result": False, "message": _t("Eroare pe receptor la ecranul de pornire.")}, 500)
		elif time.time() - pornit > timeout_s:
			opreste()
			trimite({"result": False, "message": _t("A durat prea mult.")}, 504)

	try:
		ceas.callback.append(verifica)
	except AttributeError:
		_Stare.legaturi[id(ceas)] = ceas.timeout.connect(verifica)
	steag[0] = True
	try:
		t = threading.Thread(target=fir)
		t.daemon = True
		t.start()
	except Exception as eroare:
		# OSW2012A: "can't start new thread" (little memory) must not leave the flag set forever, the timer
		# registered or the photo slot taken; the request gets 503 at once
		steag[0] = False
		opreste()
		if jpeg:
			_Stare.poze.release()
		_jurnal("ecran de pornire: firul separat nu a pornit: %s" % eroare)
		trimite({"result": False, "message": _t("Receptorul este ocupat. Încearcă din nou.")}, 503)
		return NOT_DONE_YET
	ceas.start(40 if jpeg else 150, False)
	return NOT_DONE_YET


def rute(baza, resource, ep=None, fabrica_ceas=None, sigla=None):
	"""Resources: ({name: resource under /api}, page resource /screens). `baza` is HdsJsonResource from plugin.py."""

	def m():
		return ep or _ep()

	class SiglaResource(baza):
		def render_GET(self, request):
			return self._raspunde(request, dict(result=True, **(sigla or _sigla()).stare()))

	class SiglaSetareResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			alegere = _arg(request, b"activa")
			if alegere not in ("da", "nu"):
				return self._eroare(request, _t("Alege Da sau Nu."), 400)
			try:
				stare = (sigla or _sigla()).seteaza(alegere == "da")
			except OSError:
				return self._eroare(request, _t("Nu s-a putut salva alegerea."), 500)
			return self._raspunde(request, dict(result=True, **stare))

	class EcraneResource(baza):
		"""GET /api/screens: read-only."""

		def render_GET(self, request):
			M, rez = m(), _rezolutie()
			contributor = request.args.get(b"contributor", [b""])[0].decode("utf-8", "replace")
			if _arg(request, b"comunitate") != "1":
				return self._raspunde(request, date(ep=M, rezolutie=rez, comunitate=False,
					contributor=contributor))
			privat = M.contextPrivat() if hasattr(M, "contextPrivat") else None
			return porneste_pe_fir(request, lambda: date(ep=M, rezolutie=rez, contributor=contributor,
				privat=privat), [False], 180, fabrica_ceas)

	class PozaResource(baza):
		"""GET /api/screen-photo: path is created by the MODULE from the identifier, verified with realpath;
		nothing coming over the network enters a path as-is. Read-only."""

		def render_GET(self, request):
			M = m()
			source, ident = _arg(request, b"sursa", b"galerie"), _arg(request, b"id")
			if source == "comunitate":
				if not _Stare.poze.acquire(False):
					return self._eroare(request, _t("A durat prea mult."), 503)

				def photo():
					result = M.previzualizareComunitate(ident)
					if not result.get("ok"):
						return {"result": False}, 404
					with open(result["path"], "rb") as stream:
						return stream.read(512 * 1024)

				return porneste_pe_fir(request, photo, [False], 100, fabrica_ceas, jpeg=True)
			cale = M.caleMic(source, ident)
			if cale is None:
				return self._eroare(request, _t("Previzualizarea cerută nu există."), 404)
			tip = M.tipulPozei(cale)
			if tip is None:
				return self._eroare(request, _t("Previzualizarea cerută nu este o poză."), 404)
			try:
				with open(cale, "rb") as f:
					octeti = f.read()
			except OSError as eroare:
				return self._eroare(request, "nu am putut citi previzualizarea: %s" % eroare, 500)
			request.setResponseCode(200)
			request.setHeader(b"content-type", tip.encode("ascii"))
			# changes only when the user uploads a different photo: 5-minute cache saves the receiver from dozens of reads
			request.setHeader(b"cache-control", b"private, max-age=300")
			request.setHeader(b"x-content-type-options", b"nosniff")
			return octeti

	class AlegeResource(baza):
		"""POST /api/screen-select: sets the screen on a separate thread (HdsEcranePornire.aplica). Does not restart the interface
		and does not touch showiframe; the screen is visible at the next boot. Same path as OK on the TV."""
		schimbaCeva = True

		def render_POST(self, request):
			return self.render_GET(request)

		def render_GET(self, request):
			if _Stare.punere[0]:
				return self._eroare(request, _t("Receptorul pune deja un ecran. Încearcă din nou peste câteva clipe."), 503)
			sursa = _arg(request, b"sursa", b"galerie")
			id_ecran = _arg(request, b"id")
			client = _adresa(request)
			M = m()
			rez = _rezolutie()

			def lucru():
				bun, mesaj = M.aplica(sursa, id_ecran, rez)
				if not bun:
					return {"result": False, "message": mesaj}, 400
				_jurnal("ecran de pornire schimbat in %s/%s, de la %s" % (sursa, id_ecran, client))
				return {"result": True, "message": mesaj, "sursa": sursa, "id": id_ecran}

			return porneste_pe_fir(request, lucru, _Stare.punere, 180, fabrica_ceas)

	class StergeResource(baza):
		"""POST /api/screen-delete: deletes a screen from the gallery or a custom photo (not the factory screen, nor the one
		currently set or chosen; rules are module-specific). Only small files and a list, so done immediately."""
		schimbaCeva = True

		def render_POST(self, request):
			return self.render_GET(request)

		def render_GET(self, request):
			id_ecran = _arg(request, b"id")
			sursa = _arg(request, b"sursa") or None
			bun, mesaj = m().sterge(id_ecran, sursa)
			if bun:
				_jurnal("ecran de pornire sters: %s/%s, de la %s" % (sursa or "?", id_ecran, _adresa(request)))
			return self._raspunde(request, {"result": bool(bun), "message": mesaj, "id": id_ecran}, 200 if bun else 400)

	class LaLocResource(baza):
		"""POST /api/screen-at-location: "Restore deleted screens" (forgets the list of deleted gallery screens)."""
		schimbaCeva = True

		def render_POST(self, request):
			return self.render_GET(request)

		def render_GET(self, request):
			bun, mesaj = m().laLoc()
			return self._raspunde(request, {"result": bool(bun), "message": mesaj}, 200 if bun else 400)

	class UrcaResource(baza):
		"""POST /api/screen-upload?nume=<filename>, with PHOTO AS RAW BYTES in body: Twisted parses nothing on the enigma2
		thread and writes nothing to /tmp. The photo is verified BY CONTENT and is NEVER written over the active screen:
		it is saved in the custom photos folder, converted there, and only then is the resulting .mvi file applied."""
		schimbaCeva = True

		def render_GET(self, request):
			return self._eroare(request, _t("Poza se trimite cu POST."), 405)

		def render_POST(self, request):
			M = m()
			if _Stare.conversie[0]:
				return self._eroare(request, _t("Receptorul pregătește deja o poză. Încearcă din nou peste câteva clipe."), 503)
			try:
				request.content.seek(0)
				octeti = request.content.read(M.MAX_POZA + 1)
			except Exception as eroare:
				return self._eroare(request, "nu am putut citi poza: %s" % eroare)
			nume = request.args.get(b"nume", [b""])[0].decode("utf-8", "replace")
			# cheap checks are done here, on the reactor thread: a rejection starts no thread
			fel, _latime, _inaltime, eroare = M.verificaPoza(octeti)
			if fel is None:
				return self._raspunde(request, {"result": False, "message": eroare}, 400)
			_jurnal("poza de ecran de pornire primita (%d octeti, %s) de la %s" % (len(octeti), fel, _adresa(request)))

			def lucru():
				return M.primestePoza(octeti, nume)

			return porneste_pe_fir(request, lucru, _Stare.conversie, 180, fabrica_ceas)

	class PaginaResource(resource.Resource):
		"""GET /screens: "Startup screen" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"screen-animation": SiglaResource(),
		b"screen-animation-set": SiglaSetareResource(),
		b"screens": EcraneResource(),
		b"screen-photo": PozaResource(),
		b"screen-select": AlegeResource(),
		b"screen-delete": StergeResource(),
		b"screen-at-location": LaLocResource(),
		b"screen-upload": UrcaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gateway as the panel: local network, then ?token= or the associated browser cookie; an unconnected browser receives the
	association page. The page changes settings on the receiver, so it receives the CSRF token with the cookie."""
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
	# short footer: "All pages" list (former panel footer) is in the frame menu (cadru_web.py)
	text = pagina_text(P._STIL_COMUN, config_pagina)
	legaturi = getattr(P, "_legaturiDisponibile", None)
	if legaturi is not None:
		text = legaturi(text)
	return text.encode("utf-8", "replace")


SUBSOL_SCURT = """<footer>
  <a href="/log">Ce e nou</a>
  <a href="/menu">Tot meniul receptorului</a>
</footer>"""


def _subsolTradus(subsol):
	"""Footer link names in the menu language (footer is inserted after page translation; names are
	in the plugin.py page registry, marked there for po)."""
	import re

	def tradus(m):
		t = _t(m.group(2)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
		return m.group(1) + t + m.group(3)
	return re.sub(r'(<a href="[^"]*">)([^<]+)(</a>)', tradus, subsol)


def pagina_text(stil, config_pagina, subsol=SUBSOL_SCURT):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__SUBSOL__", _subsolTradus(subsol))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ecranul de pornire</title>
<style>__STIL_COMUN__
  body{padding-bottom:110px;}
  main{max-width:1100px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 6px;}
  .sub{margin:0 0 14px;color:var(--text-slab);font-size:.85rem;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:14px;margin:16px 0;}
  .card h2{font-size:.95rem;margin:0 0 10px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .grupe{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px;}
  .grupe button{background:#242a33;color:var(--text);border:1px solid var(--bordura);border-radius:999px;padding:8px 16px;font-size:.9rem;cursor:pointer;min-height:44px;}
  .grupe button.activ{background:var(--accent);border-color:var(--accent);color:#fff;}
  .ecrane{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px;}
  .ecran{position:relative;background:#0d1014;border:2px solid var(--bordura);border-radius:10px;overflow:hidden;display:flex;flex-direction:column;}
  .ecran.ales{border-color:var(--accent);}
  .ecran .alege{background:none;border:none;padding:0;margin:0;text-align:left;color:var(--text);font:inherit;cursor:pointer;display:block;width:100%;}
  .ecran .alege:focus-visible{outline:3px solid #7fb8ff;outline-offset:-3px;}
  .ecran .poza{aspect-ratio:16/9;background:#000;display:flex;align-items:center;justify-content:center;}
  .ecran .poza img{width:100%;height:100%;object-fit:cover;display:block;}
  .ecran .gol{color:var(--text-slab);font-size:.8rem;padding:8px;text-align:center;}
  .ecran .nume{display:block;padding:10px;font-size:.9rem;min-height:44px;box-sizing:border-box;}
  .ecran .numere{display:block;padding:0 10px 10px;color:var(--text-slab);
    font-size:.85rem;overflow-wrap:anywhere;}
  .ordine{display:inline-flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 12px 8px 0;}
  .ordine select{font:inherit;max-width:100%;min-height:44px;padding:6px;
    background:var(--panou);color:var(--text);border:1px solid var(--bordura);border-radius:8px;}
  .clasament table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:.85rem;}
  .clasament th,.clasament td{padding:6px 3px;text-align:right;overflow-wrap:anywhere;}
  .clasament th:first-child,.clasament td:first-child{width:40%;text-align:left;}
  .clasament button{background:none;border:0;color:var(--accent);font:inherit;text-align:left;
    cursor:pointer;min-height:44px;padding:4px 0;max-width:100%;overflow-wrap:anywhere;}
  .clasament button:focus-visible{outline:3px solid #7fb8ff;outline-offset:2px;}
  .ecran .semn{position:absolute;left:8px;top:8px;font-size:.8rem;color:#10162a;background:#4fd18b;border-radius:999px;padding:3px 10px;white-space:nowrap;pointer-events:none;}
  .ecran .sterge{background:none;border:none;border-top:1px solid var(--bordura);color:var(--text-slab);font:inherit;font-size:.85rem;cursor:pointer;text-decoration:underline;min-height:44px;padding:0 10px;text-align:left;}
  .ecran .sterge:focus-visible{outline:3px solid #7fb8ff;outline-offset:-3px;}
  .la-loc{margin:12px 0 0;display:none;align-items:center;gap:10px;flex-wrap:wrap;}
  .urcare{display:flex;flex-wrap:wrap;gap:10px;align-items:center;}
  .urcare input[type=file]{color:var(--text-slab);font:inherit;max-width:100%;min-height:44px;}
  .buton{background:var(--accent);color:#fff;border:none;border-radius:8px;padding:11px 18px;font-size:.95rem;cursor:pointer;min-height:44px;}
  .buton.al-doilea{background:#242a33;color:var(--text);border:1px solid var(--bordura);}
  .buton[disabled]{background:#3a424e;color:#8891a0;cursor:default;}
  .bara{position:fixed;left:var(--cadru-stanga,0px);right:0;bottom:var(--cadru-jos,0px);background:var(--panou);border-top:1px solid var(--bordura);padding:10px 16px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;}
  .bara .ce{font-size:.9rem;color:var(--text-slab);overflow-wrap:anywhere;flex:1 1 200px;}
  .bara .butoane{display:flex;gap:10px;flex-wrap:wrap;}
  .stare{font-size:.85rem;color:var(--text-slab);margin-top:10px;min-height:1.2em;}
  .rau{color:#ff9a8f;}
  .bun{color:#8fe0b0;}
  footer{color:var(--text-slab);font-size:.8rem;display:flex;flex-wrap:wrap;gap:8px 18px;}
</style>
</head>
<body>
<main>
<h1>Ecranul de pornire</h1>
<p class="sub">Alege poza pe care o arată receptorul când pornește. Se vede de la următoarea pornire.</p>
<section class="card">
  <label for="siglaAnimata">Sigla animată la pornire</label>
  <select id="siglaAnimata" disabled><option value="da">Da</option><option value="nu">Nu</option></select>
  <p class="sub" id="stareSiglaAnimata" role="status"></p>
</section>
<p class="sub" id="notaComunitate" role="status"></p>
<p class="sub"><span>Aprecierile se dau pe site, cu contul:</span>
<a href="https://stb.hdsatelit.com/sigle-de-pornire/" target="_blank" rel="noopener noreferrer">https://stb.hdsatelit.com/sigle-de-pornire/</a></p>
<label class="ordine"><span>Ordine</span><select id="ordine">
<option value="implicit">Implicită</option>
<option value="likes">Cele mai apreciate</option>
<option value="downloads">Cele mai descărcate</option>
</select></label>
<label class="ordine"><span>Contributor</span><select id="contributor">
<option value="">Toți</option>
</select></label>
<button class="buton al-doilea" id="reincarcaLista" type="button">Reîncarcă lista</button>
<p class="sub" id="notaContributori" role="status"></p>
<section class="card clasament" id="clasamentContributori" hidden>
  <h2>Clasamentul contributorilor</h2>
  <table>
    <thead><tr><th scope="col">Contributor</th><th scope="col">Sigle aprobate</th><th scope="col">Aprecieri primite</th><th scope="col">XP</th></tr></thead>
    <tbody id="randuriContributori"></tbody>
  </table>
</section>
<div class="grupe" id="grupe"></div>
<div class="ecrane" id="ecrane"></div>
<div class="stare" id="stareGrila"></div>
<div class="la-loc" id="laLoc">
  <button class="buton al-doilea" id="punelaloc" type="button">Pune la loc ecranele șterse</button>
</div>

<div class="card">
  <h2>Poza mea</h2>
  <p class="sub" id="explicatieUrcare">Poți pune o poză a ta, JPG sau PNG.</p>
  <div class="urcare">
    <input type="file" id="fisier" accept="image/jpeg,image/png">
    <button class="buton" id="trimite" disabled>Trimite poza</button>
  </div>
  <div class="stare" id="stareUrcare"></div>
</div>

__SUBSOL__
</main>

<div class="bara">
  <span class="ce" id="ce">Se încarcă lista...</span>
  <span class="butoane">
    <button class="buton al-doilea" id="fabrica" type="button" disabled>Ecranul din fabrică</button>
    <button class="buton" id="pune" type="button" disabled>Pune pe receptor</button>
  </span>
</div>

<script>
var CFG = __CONFIG__;
var DATE = null;
var ALES = null;
var GRUP = "toate";
var CONTRIBUTOR = "";
var LISTA_GENERATIE = 0;
var COMUNITATE_CERUTA = false;
var COMUNITATE_LUCRU = false;
var pozePagina = [], inTransfer = 0, cadruPoze = 0;

function programeazaPoze(){
  if(!cadruPoze){ cadruPoze = requestAnimationFrame(actualizeazaPoze); }
}

function actualizeazaPoze(){
  cadruPoze = 0;
  var h = window.innerHeight, vizibile = [], vecine = [];
  pozePagina.forEach(function(p){
    var r = p.box.getBoundingClientRect();
    if(r.bottom <= 0 || r.top >= h * 2){
      if(!p.busy && p.img.hasAttribute("src")){
        p.img.style.visibility = "hidden";
        p.img.removeAttribute("src");
      }
    } else if(!p.busy && !p.img.hasAttribute("src") && !p.wait){
      (r.top < h ? vizibile : vecine).push(p);
    }
  });
  vizibile.concat(vecine).slice(0, 2 - inTransfer).forEach(function(p){
    inTransfer++;
    p.busy = true;
    function gata(ok){
      p.img.onload = p.img.onerror = null;
      p.busy = false;
      inTransfer--;
      if(ok){
        p.img.style.visibility = "";
      } else {
        p.img.removeAttribute("src");
        p.wait = true;
        if(!p.retry){
          p.retry = true;
          setTimeout(function(){ p.wait = false; programeazaPoze(); }, 2000);
        } else {
          p.img.replaceWith(document.createTextNode("fără previzualizare"));
        }
      }
      programeazaPoze();
    }
    p.img.onload = function(){ gata(true); };
    p.img.onerror = function(){ gata(false); };
    p.img.src = p.url;
  });
}
window.addEventListener("scroll", programeazaPoze, {passive:true, capture:true});
window.addEventListener("resize", programeazaPoze);

function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function anteteCerere(){
  var a = {};
  if(CFG.csrf){ a["X-HDS-CSRF"] = CFG.csrf; }
  return a;
}
function cerere(cale, metoda){
  return fetch(adresa(cale), {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: anteteCerere()})
    .then(function(r){
      if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
      return r.json().then(function(d){ d._cod = r.status; return d; });
    });
}
function pozaUrl(sursa, id){
  return adresa("/api/screen-photo?sursa=" + encodeURIComponent(sursa) + "&id=" + encodeURIComponent(id));
}
function spune(unde, text, fel){
  var e = document.getElementById(unde);
  e.textContent = text;
  e.className = "stare" + (fel ? " " + fel : "");
}
function toateEcranele(){
  if(!DATE){ return []; }
  var lista = DATE.lista || (DATE.ecrane || []).concat(DATE.proprii || []);
  var ordine = document.getElementById("ordine").value;
  if(ordine !== "likes" && ordine !== "downloads"){ return lista; }
  return lista.map(function(x, i){ return {x:x, i:i}; }).sort(function(a,b){
    return (b.x[ordine] || 0) - (a.x[ordine] || 0) || a.i - b.i;
  }).map(function(a){ return a.x; });
}
function esteActiv(x){
  return DATE && DATE.activ && DATE.activ.sursa === x.sursa && DATE.activ.id === x.id;
}
function numeImplicit(){
  var gasit = ((DATE && DATE.ecrane) || []).filter(function(x){ return x.id === DATE.implicit; })[0];
  return gasit ? gasit.nume : "";
}

function alegeContributor(id){
  CONTRIBUTOR = id;
  GRUP = "toate";
  document.getElementById("contributor").value = id;
  deseneazaGrupe();
  deseneazaEcrane();
  return cereComunitate(++LISTA_GENERATIE, CONTRIBUTOR);
}

function deseneazaContributori(){
  var camp = document.getElementById("contributor");
  camp.textContent = "";
  var toti = document.createElement("option");
  toti.value = "";
  toti.textContent = "Toți";
  camp.appendChild(toti);
  (DATE.contributori || []).forEach(function(x){
    if(!x.id){ return; }
    var optiune = document.createElement("option");
    optiune.value = x.id;
    optiune.textContent = x.nume + " (" + x.sigle + ")";
    camp.appendChild(optiune);
  });
  if(CONTRIBUTOR && !Array.from(camp.options).some(function(x){ return x.value === CONTRIBUTOR; })){
    CONTRIBUTOR = "";
  }
  camp.value = CONTRIBUTOR;
  var randuri = document.getElementById("randuriContributori");
  randuri.textContent = "";
  var clasament = (DATE.clasament_contributori || []).slice(0, 10);
  document.getElementById("clasamentContributori").hidden = !clasament.length || !!DATE.nota_contributori;
  document.getElementById("notaContributori").textContent = DATE.nota_contributori || "";
  clasament.forEach(function(x, i){
    var rand = document.createElement("tr");
    var nume = document.createElement("td");
    var buton = document.createElement("button");
    buton.type = "button";
    buton.textContent = (i + 1) + ". " + x.nume;
    buton.onclick = function(){
      GRUP = "toate";
      deseneazaGrupe();
      alegeContributor(x.id);
    };
    nume.appendChild(buton);
    rand.appendChild(nume);
    [x.sigle, x.likes, x.xp].forEach(function(n){
      var celula = document.createElement("td");
      celula.textContent = n;
      rand.appendChild(celula);
    });
    randuri.appendChild(rand);
  });
}

// aceleasi grupe ca pe televizor: „Toate”, apoi cele din lista (numai cele cu ecrane), „Pozele mele” la urma
function deseneazaGrupe(){
  var cutie = document.getElementById("grupe");
  cutie.textContent = "";
  var grupe = [{id: "toate", nume: "Toate"}].concat(DATE.grupe || []);
  grupe.forEach(function(g){
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = g.nume;
    if(g.id === GRUP){ b.className = "activ"; }
    b.onclick = function(){ GRUP = g.id; deseneazaGrupe(); deseneazaEcrane(); };
    cutie.appendChild(b);
  });
}

// fiecare ecran: un cartonas cu doua butoane, „alege” (poza si numele) si, unde se poate, „șterge”
function deseneazaEcrane(){
  var cutie = document.getElementById("ecrane");
  cutie.textContent = "";
  pozePagina = [];
  var vizibile = toateEcranele().filter(function(x){
    return (GRUP === "toate" || x.grup === GRUP) &&
      (!CONTRIBUTOR || (x.contributor && x.contributor.id === CONTRIBUTOR));
  });
  if(ALES && !vizibile.some(function(x){ return x.sursa === ALES.sursa && x.id === ALES.id; })){
    ALES = null;
  }
  vizibile.forEach(function(x){
    var carte = document.createElement("div");
    carte.className = "ecran" + (ALES && ALES.sursa === x.sursa && ALES.id === x.id ? " ales" : "");
    var b = document.createElement("button");
    b.type = "button";
    b.className = "alege";
    b.onclick = function(){
      ALES = {sursa: x.sursa, id: x.id, nume: x.nume};
      var vechi = cutie.querySelector(".ales");
      if(vechi){ vechi.classList.remove("ales"); }
      carte.classList.add("ales");
      potrivesteBara(); };

    var poza = document.createElement("span");
    poza.className = "poza";
    if(x.are_poza){
      var img = document.createElement("img");
      img.decoding = "async";
      img.alt = x.nume;
      img.style.visibility = "hidden";
      pozePagina.push({img: img, box: poza, url: pozaUrl(x.sursa, x.id) +
        "&v=" + encodeURIComponent(x.preview_tag || x.cand || 0)});
      poza.appendChild(img);
    } else {
      var gol = document.createElement("span");
      gol.className = "gol";
      gol.textContent = "fără previzualizare";
      poza.appendChild(gol);
    }
    b.appendChild(poza);
    var nume = document.createElement("span");
    nume.className = "nume";
    nume.textContent = x.eticheta || x.nume;
    b.appendChild(nume);
    if(Number.isInteger(x.likes) && Number.isInteger(x.downloads)){
      var numere = document.createElement("span");
      numere.className = "numere";
      numere.textContent = "Aprecieri: " + x.likes + " | " + "Descărcări: " + x.downloads;
      b.appendChild(numere);
    }
    carte.appendChild(b);
    if(esteActiv(x)){
      var semn = document.createElement("span");
      semn.className = "semn";
      semn.textContent = "pus acum";
      carte.appendChild(semn);
    }
    if(x.se_sterge){
      var st = document.createElement("button");
      st.className = "sterge";
      st.type = "button";
      st.textContent = x.sursa === "propriu" ? "șterge poza" : "șterge din galerie";
      st.onclick = function(){ stergeEcran(x); };
      carte.appendChild(st);
    }
    cutie.appendChild(carte);
  });
  if(!cutie.children.length){
    var p = document.createElement("p");
    p.className = "sub";
    p.textContent = CONTRIBUTOR ? "Nu este niciun ecran pentru acest contributor." :
      "Nu este niciun ecran în această grupă.";
    cutie.appendChild(p);
  }
  programeazaPoze();
  potrivesteBara();
}

function potrivesteBara(){
  document.getElementById("pune").disabled = !ALES;
  document.getElementById("fabrica").disabled = !(DATE && DATE.implicit);
  document.getElementById("ce").textContent = ALES ? ("Ales: " + ALES.nume) : "Atinge un ecran ca să îl alegi.";
}

function adresaListei(comunitate, contributor){
  var parametri = [];
  if(comunitate){ parametri.push("comunitate=1"); }
  if(contributor){ parametri.push("contributor=" + encodeURIComponent(contributor)); }
  return "/api/screens" + (parametri.length ? "?" + parametri.join("&") : "");
}
function primesteDate(d){
    DATE = d;
    deseneazaContributori();
    document.getElementById("notaComunitate").textContent = d.nota_comunitate || "";
    var exista = [{id: "toate"}].concat(d.grupe || []).some(function(g){ return g.id === GRUP; });
    if(!exista){ GRUP = "toate"; }
    var mb = Math.round((d.max_octeti || 0) / 1048576);
    var cate = d.max_proprii || 6;
    var ai = (d.proprii || []).length;
    var text = "Poți pune o poză a ta, JPG sau PNG, de cel mult " + mb + " MB. Receptorul o aduce la 1920x1080, fără deformare. " +
      "Poți avea cel mult " + cate + " poze proprii; acum ai " + ai + ".";
    if(ai >= cate){ text += " Șterge una înainte de a trimite alta."; }
    if(!d.poate_converti){ text += " Acest receptor nu are încă unealta care face ecranul dintr-o poză."; }
    document.getElementById("explicatieUrcare").textContent = text;
    document.getElementById("fisier").disabled = !d.poate_converti || ai >= cate;
    document.getElementById("laLoc").style.display = d.sterse ? "flex" : "none";
    document.getElementById("punelaloc").textContent = "Pune la loc ecranele șterse (" + (d.sterse || 0) + ")";
    deseneazaGrupe();
    deseneazaEcrane();
    potrivesteBara();
}
function cereComunitate(generatie, contributor){
  COMUNITATE_CERUTA = true;
  COMUNITATE_LUCRU = true;
  return cerere(adresaListei(true, contributor)).then(function(r){
    if(generatie !== LISTA_GENERATIE || contributor !== CONTRIBUTOR){ return; }
    if(!r.result){ throw new Error(r.message || "nu am putut citi lista"); }
    primesteDate(r);
    if(contributor !== CONTRIBUTOR){ COMUNITATE_CERUTA = false; return incarca(); }
  }).catch(function(){
    if(generatie !== LISTA_GENERATIE || contributor !== CONTRIBUTOR){ return; }
    document.getElementById("notaComunitate").textContent =
      "Siglele comunității apar când există rețea.";
    document.getElementById("clasamentContributori").hidden = true;
    document.getElementById("notaContributori").textContent =
      "Clasamentul contributorilor apare când există rețea.";
  }).then(function(){
    if(generatie === LISTA_GENERATIE){ COMUNITATE_LUCRU = false; }
  });
}
function incarca(){
  var generatie = ++LISTA_GENERATIE, contributor = CONTRIBUTOR;
  COMUNITATE_LUCRU = false;
  return cerere(adresaListei(false, contributor)).then(function(d){
    if(generatie !== LISTA_GENERATIE || contributor !== CONTRIBUTOR){ return; }
    if(!d.result){ throw new Error(d.message || "nu am putut citi lista"); }
    primesteDate(d);
    if(contributor !== CONTRIBUTOR){ return incarca(); }
    if(!COMUNITATE_CERUTA || (CONTRIBUTOR && !d.comunitate_online && !d.nota_contributori)){
      return cereComunitate(generatie, CONTRIBUTOR);
    }
  }).catch(function(e){
    if(generatie !== LISTA_GENERATIE){ return; }
    document.getElementById("ce").textContent = "Eroare: " + e.message;
  });
}

document.getElementById("reincarcaLista").onclick = function(){
  if(COMUNITATE_LUCRU){ return; }
  COMUNITATE_CERUTA = false;
  incarca();
};
document.getElementById("ordine").onchange = deseneazaEcrane;
document.getElementById("contributor").onchange = function(){ alegeContributor(this.value); };

document.getElementById("pune").onclick = function(){
  if(!ALES){ return; }
  puneEcranul(ALES.sursa, ALES.id, this);
};

// Ecranul pus de imagine.
document.getElementById("fabrica").onclick = function(){
  if(!DATE || !DATE.implicit){ return; }
  ALES = {sursa: "galerie", id: DATE.implicit, nume: numeImplicit() || DATE.implicit};
  deseneazaEcrane();
  puneEcranul("galerie", DATE.implicit, this);
};

function puneEcranul(sursa, id, buton){
  buton.disabled = true;
  document.getElementById("ce").textContent = "Se descarcă dacă lipsește și se pune ecranul...";
  return cerere("/api/screen-select?sursa=" + encodeURIComponent(sursa) + "&id=" + encodeURIComponent(id), "POST")
    .then(function(d){
      var mesaj = d.message || (d.result ? "Gata." : "Nu s-a putut.");
      document.getElementById("ce").textContent = mesaj;
      return incarca().then(function(){ document.getElementById("ce").textContent = mesaj; });
    })
    .catch(function(e){ document.getElementById("ce").textContent = "Eroare: " + e.message; })
    .then(function(){
      document.getElementById("pune").disabled = !ALES;
      document.getElementById("fabrica").disabled = !(DATE && DATE.implicit);
    });
}

function stergeEcran(x){
  var intrebare = x.sursa === "propriu" ? ("Ștergi poza „" + x.nume + "”?") :
    ("Ștergi „" + x.nume + "” din galerie? Îl aduci înapoi cu „Pune la loc ecranele șterse”.");
  if(!window.confirm(intrebare)){ return; }
  cerere("/api/screen-delete?sursa=" + encodeURIComponent(x.sursa) + "&id=" + encodeURIComponent(x.id), "POST").then(function(d){
    if(ALES && ALES.sursa === x.sursa && ALES.id === x.id){ ALES = null; }
    return incarca().then(function(){ spune("stareGrila", d.message || "", d.result ? "bun" : "rau"); });
  }).catch(function(e){ spune("stareGrila", "Eroare: " + e.message, "rau"); });
}

document.getElementById("punelaloc").onclick = function(){
  cerere("/api/screen-at-location", "POST").then(function(d){
    return incarca().then(function(){ spune("stareGrila", d.message || "", d.result ? "bun" : "rau"); });
  }).catch(function(e){ spune("stareGrila", "Eroare: " + e.message, "rau"); });
};

document.getElementById("fisier").onchange = function(){
  var f = this.files && this.files[0];
  document.getElementById("trimite").disabled = !f;
  if(!f){ spune("stareUrcare", ""); return; }
  var mare = DATE && DATE.max_octeti ? DATE.max_octeti : 8388608;
  if(f.size > mare){
    var are = (Math.round(f.size / 104857.6) / 10).toString().replace(".", ",");
    spune("stareUrcare", "Poza are " + are + " MB, peste limita de " + Math.round(mare / 1048576) + " MB.", "rau");
    document.getElementById("trimite").disabled = true;
    return;
  }
  spune("stareUrcare", "Gata de trimis: " + f.name);
};

document.getElementById("trimite").onclick = function(){
  var camp = document.getElementById("fisier");
  var f = camp.files && camp.files[0];
  if(!f){ return; }
  var buton = this;
  buton.disabled = true;
  spune("stareUrcare", "Se trimite poza...");
  var antete = anteteCerere();
  antete["Content-Type"] = "application/octet-stream";
  fetch(adresa("/api/screen-upload?nume=" + encodeURIComponent(f.name)), {
    method: "POST", body: f, cache: "no-store", credentials: "same-origin", headers: antete
  }).then(function(r){
    if(r.status === 413){ throw new Error("poza este prea mare pentru receptor"); }
    return r.json();
  }).then(function(d){
    spune("stareUrcare", d.message || (d.result ? "Gata." : "Nu s-a putut."), d.result ? "bun" : "rau");
    if(d.result){
      camp.value = ""; ALES = null; GRUP = "proprii"; CONTRIBUTOR = "";
    }
    return incarca();
  }).catch(function(e){
    spune("stareUrcare", "Eroare: " + e.message, "rau");
  }).then(function(){
    buton.disabled = !(camp.files && camp.files[0]);
  });
};

function arataSiglaAnimata(d){
  var alegere = document.getElementById("siglaAnimata");
  alegere.value = d.activa ? "da" : "nu";
  alegere.disabled = false;
  document.getElementById("stareSiglaAnimata").textContent = d.message || "";
}
document.getElementById("siglaAnimata").onchange = function(){
  this.disabled = true;
  cerere("/api/screen-animation-set?activa=" + this.value, "POST").then(function(d){
    if(!d.result){ throw new Error(d.message || "Nu s-a putut."); }
    arataSiglaAnimata(d);
  }).catch(function(e){
    spune("stareSiglaAnimata", "Eroare: " + e.message, "rau");
    cerere("/api/screen-animation").then(arataSiglaAnimata);
  });
};
cerere("/api/screen-animation").then(arataSiglaAnimata).catch(function(e){
  spune("stareSiglaAnimata", "Eroare: " + e.message, "rau");
});
incarca();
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
		N_("Sigla animată la pornire"), N_("Da"), N_("Nu"),
		N_("Ecranul de pornire"),
		N_("Alege poza pe care o arată receptorul când pornește. Se vede de la următoarea pornire."),
		N_("Pune la loc ecranele șterse"),
		N_("Poza mea"),
		N_("Poți pune o poză a ta, JPG sau PNG."),
		N_("Trimite poza"),
		N_("Se încarcă lista..."),
		N_("Ecranul din fabrică"),
		N_("Pune pe receptor"),
		N_("Reîncarcă lista"),
		N_("Aprecierile se dau pe site, cu contul:"),
		N_("Ordine"), N_("Implicită"),
		N_("Cele mai apreciate"), N_("Cele mai descărcate"),
		N_("Contributor"), N_("Toți"), N_("Clasamentul contributorilor"),
		N_("Sigle aprobate"), N_("Aprecieri primite"),
	),
	"js": (
		N_("Aprecieri:"), N_("Descărcări:"),
		N_("Siglele comunității apar când există rețea."),
		N_("Toți"),
		N_("Clasamentul contributorilor apare când există rețea."),
		N_("Nu este niciun ecran pentru acest contributor."),
		N_("browser deconectat"),
		N_("Toate"),
		N_("fără previzualizare"),
		N_("pus acum"),
		N_("șterge poza"),
		N_("șterge din galerie"),
		N_("Nu este niciun ecran în această grupă."),
		N_("Ales:"),
		N_("Atinge un ecran ca să îl alegi."),
		N_("nu am putut citi lista"),
		N_("Poți pune o poză a ta, JPG sau PNG, de cel mult"),
		N_("MB. Receptorul o aduce la 1920x1080, fără deformare."),
		N_("Poți avea cel mult"),
		N_("Șterge una înainte de a trimite alta."),
		N_("Acest receptor nu are încă unealta care face ecranul dintr-o poză."),
		N_("Pune la loc ecranele șterse ("),
		N_("Eroare:"),
		N_("Se pune..."),
		N_("Gata."),
		N_("Nu s-a putut."),
		N_("Ștergi poza „"),
		N_("Ștergi „"),
		N_("” din galerie? Îl aduci înapoi cu „Pune la loc ecranele șterse”."),
		N_("Poza are"),
		N_("MB, peste limita de"),
		N_("Gata de trimis:"),
		N_("Se trimite poza..."),
		N_("poza este prea mare pentru receptor"),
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
