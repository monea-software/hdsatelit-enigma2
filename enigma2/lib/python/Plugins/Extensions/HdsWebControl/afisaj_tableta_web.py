# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Network display: access only to screen, event stream, and QR pairing."""
import hmac
import html
import json
from urllib.parse import urlsplit

COOKIE = b"hds_display"
_icoana_png = None
# AFC1512A: tablet screen kept on at http://<receiver>/display, where the browser does not provide Wake Lock (only HTTPS
# or localhost): a silent, looped 2s, 64x64 movie, background color, while the display is visible. Chrome keeps the screen
# on for a movie that runs only if the movie is visible and large enough (tested on Redmi Pad 15.12: at 4x4 px no, full
# screen yes), so the movie sits under the frame, full screen, same color as the page background. Created by us: ffmpeg
# -f lavfi -i color=c=0x0C1828:s=64x64:r=1:d=2 -c:v libvpx -b:v 8k -an (webm) and -c:v libx264 -profile:v baseline
# -pix_fmt yuv420p -an -movflags +faststart (mp4), no metadata.
VIDEO_TREAZ = (("video/webm", "GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQJChYECGFOAZwEAAAAAAAH4EU2bdLpNu4tTq4QVSalmU6yBoU27i1OrhBZUrmtTrIHGTbuMU6uEElTDZ1OsggEiTbuMU6uEHFO7a1OsggHi7AEAAAAAAABZAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAVSalmoCrXsYMPQkBNgIRMYXZmV0GETGF2ZkSJiECfQAAAAAAAFlSua9euAQAAAAAAAE7XgQFzxYgAAAAAAAAAAZyBACK1nIN1bmSIgQCGhVZfVlA4g4EBI+ODhDuaygDgkLCBQLqBQJqBAlWwhFW5gQFV7oEA7AEAAAAAAAACAAASVMNn0HNzzWPAi2PFiAAAAAAAAAABZ8iYRaOHRU5DT0RFUkSHi0xhdmMgbGlidnB4Z8ihRaOIRFVSQVRJT05Eh5MwMDowMDowMi4wMDAwMDAwMDAAH0O2debngQCjtYEAAIAQAwCdASpAAEAAAMcIhYWImYSIBIICdPJbmYVVkQe7MXoA/v6UgHI7CG7Dl1xc2Q3go6qBA+gAcQIAAxAQABgHYBA2YuaZgCFDAFaoAP7/dHA+1MEkZS/9CjZRL5gcU7trkbuPs4EAt4r3gQHxggF38IED"),
	("video/mp4", "AAAAIGZ0eXBpc29tAAACAGlzb21pc28yYXZjMW1wNDEAAAMHbW9vdgAAAGxtdmhkAAAAAAAAAAAAAAAAAAAD6AAAB9AAAQAAAQAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAAAlZ0cmFrAAAAXHRraGQAAAADAAAAAAAAAAAAAAABAAAAAAAAB9AAAAAAAAAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAAEAAAABAAAAAAAAkZWR0cwAAABxlbHN0AAAAAAAAAAEAAAfQAAAAAAABAAAAAAHObWRpYQAAACBtZGhkAAAAAAAAAAAAAAAAAABAAAAAgABVxAAAAAAALWhkbHIAAAAAAAAAAHZpZGUAAAAAAAAAAAAAAABWaWRlb0hhbmRsZXIAAAABeW1pbmYAAAAUdm1oZAAAAAEAAAAAAAAAAAAAACRkaW5mAAAAHGRyZWYAAAAAAAAAAQAAAAx1cmwgAAAAAQAAATlzdGJsAAAAuXN0c2QAAAAAAAAAAQAAAKlhdmMxAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAAAAEAAQABIAAAASAAAAAAAAAABDExhdmMgbGlieDI2NAAAAAAAAAAAAAAAAAAAAAAAAAAAGP//AAAAL2F2Y0MBQsAK/+EAF2dCwArZBCbARAAAAwAEAAADAAg8SJkgAQAFaMuDyyAAAAAQcGFzcAAAAAEAAAABAAAAFGJ0cnQAAAAAAAAKlAAAAAAAAAAYc3R0cwAAAAAAAAABAAAAAgAAQAAAAAAUc3RzcwAAAAAAAAABAAAAAQAAABxzdHNjAAAAAAAAAAEAAAABAAAAAgAAAAEAAAAcc3RzegAAAAAAAAAAAAAAAgAAApsAAAAKAAAAFHN0Y28AAAAAAAAAAQAAAzcAAAA9dWR0YQAAADVtZXRhAAAAAAAAACFoZGxyAAAAAAAAAABtZGlyYXBwbAAAAAAAAAAAAAAAAAhpbHN0AAAACGZyZWUAAAKtbWRhdAAAAnAGBf//bNxF6b3m2Ui3lizYINkj7u94MjY0IC0gY29yZSAxNjUgcjMyMjMgMDQ4MGNiMCAtIEguMjY0L01QRUctNCBBVkMgY29kZWMgLSBDb3B5bGVmdCAyMDAzLTIwMjUgLSBodHRwOi8vd3d3LnZpZGVvbGFuLm9yZy94MjY0Lmh0bWwgLSBvcHRpb25zOiBjYWJhYz0wIHJlZj0zIGRlYmxvY2s9MTowOjAgYW5hbHlzZT0weDE6MHgxMTEgbWU9aGV4IHN1Ym1lPTcgcHN5PTEgcHN5X3JkPTEuMDA6MC4wMCBtaXhlZF9yZWY9MSBtZV9yYW5nZT0xNiBjaHJvbWFfbWU9MSB0cmVsbGlzPTEgOHg4ZGN0PTAgY3FtPTAgZGVhZHpvbmU9MjEsMTEgZmFzdF9wc2tpcD0xIGNocm9tYV9xcF9vZmZzZXQ9LTIgdGhyZWFkcz0yIGxvb2thaGVhZF90aHJlYWRzPTEgc2xpY2VkX3RocmVhZHM9MCBucj0wIGRlY2ltYXRlPTEgaW50ZXJsYWNlZD0wIGJsdXJheV9jb21wYXQ9MCBjb25zdHJhaW5lZF9pbnRyYT0wIGJmcmFtZXM9MCB3ZWlnaHRwPTAga2V5aW50PTI1MCBrZXlpbnRfbWluPTEgc2NlbmVjdXQ9NDAgaW50cmFfcmVmcmVzaD0wIHJjX2xvb2thaGVhZD00MCByYz1jcmYgbWJ0cmVlPTEgY3JmPTIzLjAgcWNvbXA9MC42MCBxcG1pbj0wIHFwbWF4PTY5IHFwc3RlcD00IGlwX3JhdGlvPTEuNDAgYXE9MToxLjAwAIAAAAAjZYiEBb///wRRQABQZ8cAAQuI4AAg2ycnJ1111111111114AAAAAGQZo4CvhG"))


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
	# receiver's Wi-Fi network (HSP1512A): anyone connected to it knows its password, so they see the display without pairing
	# (phone opens page automatically, without second QR code)
	try:
		from Components import HdsReteaWifiReceptor as R
		if R.lucrator.dinRetea(W._adresaClient(request)):
			return True
	except Exception:
		pass
	cookie = _cookie(request)
	if cookie:
		return T.valid(cookie)
	return W._verificaAcces(request)[1] is None


def _jetonGata():
	"""Tablet token is read on a thread (HdsAfisajTableta.porneste, at interface startup). Until read, a tablet with
	a cookie receives 503 (retry), not 401 ("link restored"): otherwise, after any restart, the tablet that asked too
	early remained off (seen on .122, 15.12, AFC1512A)."""
	from Components import HdsAfisajTableta as T
	if T._jeton:
		return True
	from twisted.internet import reactor
	def citeste():
		try:
			T.legatura()
		except OSError:
			pass
	reactor.callInThread(citeste)
	return False


def _eroare(request, cod=403):
	request.setResponseCode(cod)
	request.setHeader(b"content-type", b"text/plain; charset=utf-8")
	return _t("Acces permis doar din rețeaua locală.").encode("utf-8")


class Client:
	"""A single frame retained. A slow browser does not build a queue of PNGs."""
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
	"""None means old route. Limited access never reaches the editor/API."""
	from Components import HdsAfisajTableta as T
	ce = request.args.get(b"panou", [b""])[0]
	if ce not in (b"ecran", b"flux", b"manifest", b"icoana", b"asociere", b"legatura", b"verifica"):
		return None
	_antete(request)
	if not _local(request):
		return _eroare(request)
	if ce == b"icoana":
		return _icoana(request)
	if ce == b"ecran":
		request.hdsFaraCadru = True
		try:
			# with shared internet, the phone that accessed the page now receives "has internet" status (HSP1512A)
			from Components import HdsReteaWifiReceptor as R
			from . import plugin as W
			R.lucrator.aVazutPagina(W._adresaClient(request))
		except Exception:
			pass
		request.setHeader(b"content-type", b"text/html; charset=utf-8")
		d = dict((k, _t(v)) for k, v in T.TEXTE.items())
		from Components import HdsAfisaj as A
		from Components import HdsAfisajPagini as P
		d["activ"] = P.setari(A._cfg())["panou_ecran_browser"] == "da"
		d.update(plin=_t("Ecran complet"), asteapta=_t("Se pregătește afișajul..."),
			oprit=_t("Al doilea ecran este oprit. Îl poți porni din setările afișajului."))
		corp = PAGINA.replace("__TREAZ__", json.dumps(VIDEO_TREAZ)).replace(
			"__TEXTE__", json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")).replace(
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
			# Some installations use a different cookie space than the browser tab. The
			# fragment remains local on the device and changes back to the cookie at startup.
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
	if _cookie(request) and not _jetonGata():
		request.setHeader(b"retry-after", b"2")
		return _eroare(request, 503)
	if not _acces(request):
		return _eroare(request, 401)
	if ce == b"verifica":
		# AFC1512A: after an interface (or receiver) restart, the browser closes the stream entirely (EventSource does
		# not resume after a bad response); the page asks here if the link is good (204), restored (401), or stopped (403)
		from Components import HdsAfisaj as A
		from Components import HdsAfisajPagini as P
		if P.setari(A._cfg())["panou_ecran_browser"] != "da":
			return _eroare(request, 403)
		request.setResponseCode(204)
		return b""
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
	# Capacity is checked before the SSE response opens.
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
	"""Old favorites with the general key receive only the new display cookie."""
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
#treaz{position:fixed;left:0;top:0;width:100vw;height:100vh;z-index:-1;object-fit:cover;pointer-events:none}
</style></head><body><main id="monitor"><img id="imagine" alt="__TITLU__"></main><p id="mesaj" role="status"></p>
<div id="butoane"><button id="plin"></button><button id="aprins"></button><button id="instaleaza"></button></div><script>
"use strict";const T=__TEXTE__,$=id=>document.getElementById(id);
$('plin').textContent=T.plin;$('aprins').textContent=T.aprins;$('instaleaza').textContent=T.pornire;
let flux=null,resize=null,ascunde=null,blocare=null,instalare=null,oprit=false;
function mesaj(t){$('mesaj').textContent=t;}
function arata(){clearTimeout(ascunde);$('butoane').classList.remove('ascuns');ascunde=setTimeout(()=>$('butoane').classList.add('ascuns'),6000);}
let cereBlocare=false,treaz=null;
function tineTreaz(){if(document.hidden)return;if(!treaz){treaz=document.createElement('video');treaz.muted=true;treaz.loop=true;
treaz.setAttribute('muted','');treaz.setAttribute('playsinline','');treaz.setAttribute('aria-hidden','true');treaz.id='treaz';
__TREAZ__.forEach(([t,d])=>{const s=document.createElement('source');s.type=t;s.src='data:'+t+';base64,'+d;treaz.append(s);});
document.body.append(treaz);}treaz.play().catch(()=>mesaj(T.aprins_manual));}
async function aprins(){if(document.hidden||blocare||cereBlocare)return;cereBlocare=true;try{if(navigator.wakeLock&&window.isSecureContext){const nou=await navigator.wakeLock.request('screen');if(document.hidden){await nou.release();return;}blocare=nou;nou.addEventListener('release',()=>{if(blocare===nou)blocare=null;});}
else tineTreaz();}catch(_){tineTreaz();}finally{cereBlocare=false;}}
function inchide(){if(flux){flux.close();flux=null;}}
function odihna(){inchide();if(blocare){blocare.release().catch(()=>{});blocare=null;}if(treaz)treaz.pause();}
function porneste(){if(document.hidden||oprit)return;inchide();mesaj(T.asteapta);
const dpr=Math.min(devicePixelRatio||1,1.75),w=Math.max(160,Math.round(innerWidth*dpr)),h=Math.max(160,Math.round(innerHeight*dpr));
flux=new EventSource('/display?panou=flux&w='+w+'&h='+h);
flux.addEventListener('cadru',ev=>{$('imagine').src='data:image/jpeg;base64,'+ev.data;mesaj('');pauza=2000;fara=0;aprins();});
flux.addEventListener('revocat',()=>{oprit=true;odihna();mesaj(T.revocat);});
flux.addEventListener('oprit',()=>{inchide();mesaj(T.oprit);verifica();});
flux.onerror=()=>{mesaj(T.asteapta);if(flux&&flux.readyState===EventSource.CLOSED){inchide();verifica();}};
// ecranul ramane aprins cat se reia legatura; dupa 10 minute fara receptor (stins, scos din priza) tableta se poate stinge
if(!fara||Date.now()-fara<600000)aprins();}
let reia=null,pauza=2000,fara=0;
function verifica(){if(!fara)fara=Date.now();clearTimeout(reia);reia=setTimeout(async()=>{if(oprit||document.hidden)return;
if(Date.now()-fara>600000&&(treaz||blocare)){if(blocare){blocare.release().catch(()=>{});blocare=null;}if(treaz)treaz.pause();}
let cod=0;
try{cod=(await fetch('/display?panou=verifica',{cache:'no-store'})).status;}catch(_){}
if(cod===401){oprit=true;odihna();mesaj(T.revocat);return;}
pauza=Math.min(pauza*2,30000);if(cod===403){mesaj(T.oprit);verifica();return;}porneste();},pauza);}
async function intrare(){const fragment=new URLSearchParams(location.hash.slice(1)),jeton=fragment.get('hds-display');
if(new URLSearchParams(location.search).has('token'))history.replaceState(null,'','/display?panou=ecran'+location.hash);
if(jeton){history.replaceState(null,'','/display?panou=ecran');try{const r=await fetch('/display?panou=asociere',{method:'POST',body:jeton,cache:'no-store'});if(!r.ok){mesaj(T.revocat);return;}$('manifest').href='/display?panou=manifest&paired=1';}catch(_){mesaj(T.asteapta);return;}}
if(T.activ)porneste();else mesaj(T.oprit);}
$('plin').onclick=async()=>{try{if(document.documentElement.requestFullscreen)await document.documentElement.requestFullscreen();else if(document.documentElement.webkitRequestFullscreen)document.documentElement.webkitRequestFullscreen();}catch(_){}await aprins();};
$('aprins').onclick=aprins;window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();instalare=e;});
$('instaleaza').onclick=async()=>{if(instalare){await instalare.prompt();instalare=null;}else mesaj(T.manual);};
document.addEventListener('visibilitychange',()=>{if(document.hidden)odihna();else porneste();});
window.addEventListener('pagehide',odihna);window.addEventListener('pageshow',e=>{if(e.persisted)porneste();});
window.addEventListener('resize',()=>{clearTimeout(resize);resize=setTimeout(porneste,250);});
document.addEventListener('pointerdown',arata);arata();intrare();
</script></body></html>'''
