# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Afisaj de retea: acces numai la ecran, flux de evenimente si asociere QR."""
import hmac
import html
import json
from urllib.parse import urlsplit

COOKIE = b"hds_display"
_icoana_png = None


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def _antete(request):
	request.setHeader(b"cache-control", b"private, no-store")
	request.setHeader(b"referrer-policy", b"no-referrer")
	request.setHeader(b"x-content-type-options", b"nosniff")
	request.setHeader(b"x-frame-options", b"DENY")


def _cookie(request):
	v = request.getCookie(COOKIE) or b""
	return v.decode("ascii", "replace") if isinstance(v, bytes) else v


def _local(request):
	from . import plugin as W
	return W._esteAdresaLocala(W._adresaClient(request))


def _acces(request):
	from Components import HdsAfisajTableta as T
	from . import plugin as W
	if not _local(request):
		return False
	cookie = _cookie(request)
	if cookie:
		return T.valid(cookie)
	return W._verificaAcces(request)[1] is None


def _eroare(request, cod=403):
	request.setResponseCode(cod)
	request.setHeader(b"content-type", b"text/plain; charset=utf-8")
	return _t("Acces permis doar din rețeaua locală.").encode("utf-8")


class Client:
	"""Un singur cadru retinut. Un browser lent nu strange o coada de PNG-uri."""
	def __init__(self, request, serviciu):
		self.request, self.serviciu = request, serviciu
		self.pauza, self.inchis = False, False
		self.ultim, self.asteapta = None, None

	def cadru(self, amprenta, png):
		if self.inchis or amprenta == self.ultim:
			return
		if self.pauza:
			self.asteapta = amprenta, png
			return
		self.ultim = amprenta
		self._scrie(b"event: cadru\ndata: " + png + b"\n\n")

	def _scrie(self, data):
		try:
			self.request.write(data)
		except Exception:
			self.stopProducing()

	def bate(self):
		if not self.pauza and not self.inchis:
			self._scrie(b": hds\n\n")

	def pauseProducing(self):
		self.pauza = True

	def resumeProducing(self):
		self.pauza = False
		if self.asteapta is not None:
			v, self.asteapta = self.asteapta, None
			self.cadru(*v)

	def stopProducing(self):
		if not self.inchis:
			self.inchis = True
			self.asteapta = None
			self.serviciu.scoate(self)

	def inchide(self, motiv):
		if self.inchis:
			return
		self._scrie(b"event: " + motiv.encode("ascii") + b"\ndata: {}\n\n")
		self.stopProducing()
		try:
			self.request.unregisterProducer()
			self.request.finish()
		except Exception:
			pass


def raspunde(request):
	"""None inseamna ruta veche. Accesul limitat nu ajunge niciodata la editor/API."""
	from Components import HdsAfisajTableta as T
	ce = request.args.get(b"panou", [b""])[0]
	if ce not in (b"ecran", b"flux", b"manifest", b"icoana", b"asociere", b"legatura"):
		return None
	_antete(request)
	if not _local(request):
		return _eroare(request)
	if ce == b"icoana":
		return _icoana(request)
	if ce == b"ecran":
		request.hdsFaraCadru = True
		request.setHeader(b"content-type", b"text/html; charset=utf-8")
		d = dict((k, _t(v)) for k, v in T.TEXTE.items())
		from Components import HdsAfisaj as A
		from Components import HdsAfisajPagini as P
		d["activ"] = P.setari(A._cfg())["panou_ecran_browser"] == "da"
		d.update(plin=_t("Ecran complet"), asteapta=_t("Se pregătește afișajul..."),
			oprit=_t("Al doilea ecran este oprit. Îl poți porni din setările afișajului."))
		corp = PAGINA.replace("__TEXTE__", json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")).replace(
			"__TITLU__", html.escape(d["titlu"])).encode("utf-8")
		from . import plugin as W
		if b"token" in request.args and W._jetonValid(request):
			return _ecranCuCheieVeche(request, corp)
		return corp
	if ce == b"manifest":
		request.setHeader(b"content-type", b"application/manifest+json")
		start = "/display?panou=ecran"
		cookie = _cookie(request)
		if T.valid(cookie):
			# Unele instalari folosesc alt spatiu de cookie-uri decat fila browserului.
			# Fragmentul ramane local pe dispozitiv si se schimba iar in cookie la pornire.
			start += "#hds-display=" + cookie
		return json.dumps(dict(name=_t(T.TEXTE["titlu"]), short_name="HD Satelit",
			start_url=start, scope="/display", display="standalone",
			background_color="#0C1828", theme_color="#0C1828",
			icons=[dict(src="/display?panou=icoana", sizes="512x512", type="image/png", purpose="any maskable")])).encode("utf-8")
	if ce == b"asociere":
		if request.method != b"POST":
			return _eroare(request, 405)
		v = request.content.read(128).decode("ascii", "replace")
		if not T.valid(v):
			return _eroare(request, 401)
		request.addCookie(COOKIE, v.encode("ascii"), path=b"/display", httpOnly=True,
			sameSite="strict", secure=bool(request.isSecure()), max_age=b"31536000")
		return b"{}"
	if ce == b"legatura":
		return _legatura(request)
	if not _acces(request):
		return _eroare(request, 401)
	from Components import HdsAfisaj as A
	from Components import HdsAfisajPagini as P
	if P.setari(A._cfg())["panou_ecran_browser"] != "da":
		return _eroare(request)
	try:
		dim = T.marime(request.args.get(b"w", [b"800"])[0], request.args.get(b"h", [b"480"])[0])
	except (ValueError, TypeError, OverflowError):
		return _eroare(request, 400)
	from . import plugin as W
	from twisted.web.server import NOT_DONE_YET
	serviciu = T.porneste(getattr(W, "_sesiune", None))
	client = Client(request, serviciu)
	# Capacitatea se verifica inainte sa se deschida raspunsul SSE.
	if len(serviciu.clienti) >= serviciu.MAX_CLIENTI or (dim not in serviciu.clienti.values() and len(set(serviciu.clienti.values())) >= serviciu.MAX_MARIMI):
		return _eroare(request, 429)
	request.setHeader(b"content-type", b"text/event-stream; charset=utf-8")
	request.setHeader(b"x-accel-buffering", b"no")
	request.registerProducer(client, True)
	request.notifyFinish().addBoth(lambda _: client.stopProducing())
	request.write(b"retry: 2000\n\n")
	serviciu.adauga(client, dim)
	return NOT_DONE_YET


def _legatura(request):
	from . import plugin as W
	from Components import HdsAfisajTableta as T
	mod, eroare = W._verificaAcces(request, True)
	secret, browser = W._sesiuneDinCerere(request)
	csrf = request.getHeader("x-hds-csrf") or ""
	origine = request.getHeader("origin") or ""
	host = request.getHeader("host") or ""
	if request.method != b"POST" or eroare or mod != "browser" or browser is None or not origine or urlsplit(origine).netloc != host or not hmac.compare_digest(csrf, W.csrfPentru(secret)):
		return _eroare(request)
	refa = request.args.get(b"refa", [b"0"])[0] == b"1"
	base = origine.rstrip("/")
	from . import https_web as H
	https = H.stare(host)
	if https["pornit"]:
		base = https["adresa"].rsplit("/", 1)[0]
	from twisted.internet import threads
	from twisted.web.server import NOT_DONE_YET
	def lucru():
		from Components.HdsQr import matrice
		from PIL import Image, ImageDraw
		import io
		import base64
		adresa = base + "/display?panou=ecran#hds-display=" + T.legatura(refa)
		m = matrice(adresa)
		im = Image.new("RGB", ((len(m)+8)*6, (len(m)+8)*6), "white")
		d = ImageDraw.Draw(im)
		for y, rand in enumerate(m):
			for x, v in enumerate(rand):
				if v:
					d.rectangle(((x+4)*6, (y+4)*6, (x+5)*6-1, (y+5)*6-1), fill="black")
		b = io.BytesIO(); im.save(b, format="PNG")
		return dict(adresa=adresa, qr=base64.b64encode(b.getvalue()).decode("ascii"))
	def gata(rez):
		if refa and T._serviciu is not None:
			T._serviciu.revoca()
		if not getattr(request, "_disconnected", False):
			request.setHeader(b"content-type", b"application/json; charset=utf-8")
			request.write(json.dumps(rez).encode("utf-8"));request.finish()
	def esec(f):
		if not getattr(request, "_disconnected", False):
			request.setResponseCode(500);request.write(b"{}");request.finish()
	threads.deferToThread(lucru).addCallbacks(gata, esec)
	return NOT_DONE_YET


def _ecranCuCheieVeche(request, corp):
	"""Favoritele vechi cu cheia generala primesc numai cookie-ul nou de afisaj."""
	from Components import HdsAfisajTableta as T
	from twisted.internet import threads
	from twisted.web.server import NOT_DONE_YET
	def gata(jeton):
		if not getattr(request, "_disconnected", False):
			request.addCookie(COOKIE, jeton.encode("ascii"), path=b"/display", httpOnly=True,
				sameSite="strict", secure=bool(request.isSecure()), max_age=b"31536000")
			request.write(corp);request.finish()
	def esec(f):
		if not getattr(request, "_disconnected", False):
			request.setResponseCode(503);request.finish()
	threads.deferToThread(T.legatura).addCallbacks(gata, esec)
	return NOT_DONE_YET


def _icoana(request):
	global _icoana_png
	request.setHeader(b"content-type", b"image/png")
	if _icoana_png is not None:
		return _icoana_png
	from twisted.internet import threads
	from twisted.web.server import NOT_DONE_YET
	def lucru():
		from Components import HdsAfisajRandare as R
		import io
		im = R.Image.new("RGB", (512, 512), "#0C1828")
		d = R.ImageDraw.Draw(im)
		f = R.font("sans", 145)
		b = d.textbbox((0, 0), "HD", font=f)
		d.text(((512-b[2]+b[0])/2-b[0], (512-b[3]+b[1])/2-b[1]), "HD", font=f, fill="#42DDE5")
		out = io.BytesIO();im.save(out, format="PNG")
		return out.getvalue()
	def gata(png):
		global _icoana_png
		_icoana_png = png
		if not getattr(request, "_disconnected", False):
			request.write(png);request.finish()
	def esec(f):
		if not getattr(request, "_disconnected", False):
			request.setResponseCode(500);request.finish()
	threads.deferToThread(lucru).addCallbacks(gata, esec)
	return NOT_DONE_YET


PAGINA = r'''<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="theme-color" content="#0C1828">
<meta name="referrer" content="no-referrer"><link id="manifest" rel="manifest" href="/display?panou=manifest" crossorigin="use-credentials">
<link rel="apple-touch-icon" href="/display?panou=icoana">
<title>__TITLU__</title><style>
*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;background:#0C1828;color:#DCE9F4;font-family:Arial,sans-serif;overflow:hidden}
#monitor{position:fixed;inset:0}#imagine{display:block;width:100%;height:100%;object-fit:contain}
#butoane{position:fixed;bottom:max(10px,env(safe-area-inset-bottom));right:10px;display:flex;flex-wrap:wrap;gap:8px;max-width:95vw;transition:opacity .3s}
.ascuns{opacity:0;pointer-events:none}button{padding:10px;background:#1f344b;color:white;border:1px solid #42DDE5;border-radius:8px;cursor:pointer}
#mesaj{position:fixed;top:10px;left:4%;right:4%;text-align:center;background:#0C1828dd;padding:8px;font-size:clamp(15px,3vw,26px)}#mesaj:empty{display:none}
</style></head><body><main id="monitor"><img id="imagine" alt="__TITLU__"></main><p id="mesaj" role="status"></p>
<div id="butoane"><button id="plin"></button><button id="aprins"></button><button id="instaleaza"></button></div><script>
"use strict";const T=__TEXTE__,$=id=>document.getElementById(id);
$('plin').textContent=T.plin;$('aprins').textContent=T.aprins;$('instaleaza').textContent=T.pornire;
let flux=null,resize=null,ascunde=null,blocare=null,instalare=null,oprit=false;
function mesaj(t){$('mesaj').textContent=t;}
function arata(){clearTimeout(ascunde);$('butoane').classList.remove('ascuns');ascunde=setTimeout(()=>$('butoane').classList.add('ascuns'),6000);}
let cereBlocare=false;
async function aprins(){if(document.hidden||blocare||cereBlocare)return;cereBlocare=true;try{if(navigator.wakeLock){const nou=await navigator.wakeLock.request('screen');if(document.hidden){await nou.release();return;}blocare=nou;nou.addEventListener('release',()=>{if(blocare===nou)blocare=null;});}
else mesaj(T.aprins_manual);}catch(_){mesaj(T.aprins_manual);}finally{cereBlocare=false;}}
function inchide(){if(flux){flux.close();flux=null;}if(blocare){blocare.release().catch(()=>{});blocare=null;}}
function porneste(){if(document.hidden||oprit)return;inchide();mesaj(T.asteapta);
const dpr=Math.min(devicePixelRatio||1,1.75),w=Math.max(160,Math.round(innerWidth*dpr)),h=Math.max(160,Math.round(innerHeight*dpr));
flux=new EventSource('/display?panou=flux&w='+w+'&h='+h);
flux.addEventListener('cadru',ev=>{$('imagine').src='data:image/png;base64,'+ev.data;mesaj('');});
['revocat','oprit'].forEach(n=>flux.addEventListener(n,()=>{oprit=true;inchide();mesaj(T[n]);}));
flux.onerror=()=>mesaj(flux&&flux.readyState===EventSource.CLOSED?T.revocat:T.asteapta);aprins();}
async function intrare(){const fragment=new URLSearchParams(location.hash.slice(1)),jeton=fragment.get('hds-display');
if(new URLSearchParams(location.search).has('token'))history.replaceState(null,'','/display?panou=ecran'+location.hash);
if(jeton){history.replaceState(null,'','/display?panou=ecran');try{const r=await fetch('/display?panou=asociere',{method:'POST',body:jeton,cache:'no-store'});if(!r.ok){mesaj(T.revocat);return;}$('manifest').href='/display?panou=manifest&paired=1';}catch(_){mesaj(T.asteapta);return;}}
if(T.activ)porneste();else mesaj(T.oprit);}
$('plin').onclick=async()=>{try{if(document.documentElement.requestFullscreen)await document.documentElement.requestFullscreen();else if(document.documentElement.webkitRequestFullscreen)document.documentElement.webkitRequestFullscreen();}catch(_){}await aprins();};
$('aprins').onclick=aprins;window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();instalare=e;});
$('instaleaza').onclick=async()=>{if(instalare){await instalare.prompt();instalare=null;}else mesaj(T.manual);};
document.addEventListener('visibilitychange',()=>{if(document.hidden)inchide();else porneste();});
window.addEventListener('pagehide',inchide);window.addEventListener('pageshow',e=>{if(e.persisted)porneste();});
window.addEventListener('resize',()=>{clearTimeout(resize);resize=setTimeout(porneste,250);});
document.addEventListener('pointerdown',arata);arata();intrare();
</script></body></html>'''
