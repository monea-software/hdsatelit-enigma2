# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Lista IPTV compacta: aceleasi buchete, grila, favorite si zap ca pe receptor.

Referintele cu adrese raman aici. Browserul primeste numai identificatorii opaci
ai listei comune. Fiecare grupa se pregateste intr-o felie a buclei interfetei.
"""
import hashlib
import time

from . import canale_web as W

_cataloguri = {}
_canale = {}


def _text(text):
	return W.curat(text, maxim=len(str(text or "")))


def _nume(ref):
	nume = ref.getName()
	if not nume:
		from ServiceReference import ServiceReference
		nume = ServiceReference(ref).getServiceName()
	return nume or W._t("Canale")


def _lista():
	from Screens.InfoBar import InfoBar
	return getattr(InfoBar.instance, "servicelist", None)


def _argumente(request):
	rez = {}
	for k in ("grupa", "id", "text", "de", "t0", "actiune", "vedere", "eveniment"):
		v = (request.args.get(k.encode("ascii")) or [b""])[0]
		rez[k] = (v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v))[:256]
	return rez


def _numar(s, implicit=0):
	try:
		return max(0, int(s))
	except (ValueError, TypeError):
		return implicit


def _genCatalog(lista, vedere="buchete"):
	from Components import HdsIptvClasic as C
	k = (C.alegere(), vedere)
	v = _cataloguri.get(k)
	if v is not None and time.monotonic() - v[0] < 60:
		return v[1]
	rez, canale, alfabet = [], {}, {}
	for nume, ref, sid in C.grupe(lista, vedere=vedere):
		randuri = C.canale(ref)
		loturi = [(nume, randuri)]
		if vedere == "alfabet":
			for r in randuri:
				kref = W.ref_publica(r.toString())
				if kref in canale:
					continue
				canale[kref] = (r, ref)
				alfabet.setdefault((r.getName().strip()[:1] or "#").upper(), []).append(r)
			yield
			continue
		for eticheta, rand in loturi:
			if not rand:
				continue
			gid = hashlib.sha256((ref.toString() + "#" + eticheta).encode("utf-8")).hexdigest()[:20]
			rez.append((gid, eticheta, ref, sid, rand))
			for r in rand:
				canale[W.ref_publica(r.toString())] = (r, ref)
		yield
	if vedere == "alfabet":
		for litera, rand in sorted(alfabet.items()):
			gid = "litera-" + hashlib.sha256(litera.encode("utf-8")).hexdigest()[:12]
			rez.append((gid, litera, None, None, sorted(rand, key=lambda r: r.getName().casefold())))
	if len(_cataloguri) >= 8:
		_cataloguri.clear()
		_canale.clear()
	_cataloguri[k] = (time.monotonic(), rez)
	_canale.update(canale)
	return rez


def _semnal(lista):
	try:
		from .canal_info_web import casete_semnal
		s = lista.session.nav.getCurrentService()
		return casete_semnal(s.frontendInfo() if s is not None else None)
	except (AttributeError, ImportError):
		return []


def gen_lista(arg, lista=None, epg=None):
	from Components import HdsIptvClasic as C, HdsGhidGrila as G, HdsFavorite as F
	from enigma import eEPGCache
	lista = lista or _lista()
	if lista is None:
		return 503, {"result": False, "message": W._t("Se încarcă...")}
	vedere = arg.get("vedere") if arg.get("vedere") in ("sateliti", "furnizori", "alfabet") else "buchete"
	catalog = yield from W.gen_unul_pe_fel(("iptv-clasic-catalog", C.alegere(), vedere), lambda: _genCatalog(lista, vedere))
	favorite = F.chei(F.ref_favorite("tv"))
	gid, text = arg.get("grupa", ""), arg.get("text", "").casefold()
	curent = lista.session.nav.getCurrentlyPlayingServiceReference()
	implicit = next((g for g in catalog if curent is not None and any(G.cheie(r) == G.cheie(curent) for r in g[4])), catalog[0] if catalog else None)
	g = next((g for g in catalog if g[0] == gid), implicit)
	if gid == "recente":
		from Components.HdsIstoricCanale import intrari
		randuri = [lista.history[r["index"]][-1] for r in intrari(lista.history, lista.history_pos)
			if C.activ(ref=lista.history[r["index"]][-1])]
		for r in randuri:
			k = W.ref_publica(r.toString())
			if k not in _canale:
				cale = next((p for p in lista.history if p and p[-1] == r), [])
				_canale[k] = (r, cale[-2] if len(cale) > 1 else None)
	elif gid == "favorite":
		from enigma import eServiceReference
		b = eServiceReference(F.ref_favorite("tv"))
		randuri = C.canale(b)
		for r in randuri:
			_canale[W.ref_publica(r.toString())] = (r, b)
	else:
		randuri = g[4] if g else []
	if text:
		if gid not in ("favorite", "recente"):
			randuri, vazute = [], set()
			for g_cautare in catalog:
				for r in g_cautare[4]:
					k = W.ref_publica(r.toString())
					if k not in vazute:
						vazute.add(k)
						randuri.append(r)
		randuri = [r for r in randuri if text in _nume(r).casefold()]
	de = _numar(arg.get("de"))
	acum = int(time.time())
	t0 = max(G.aliniaza(acum), min(_numar(arg.get("t0"), G.aliniaza(acum)), acum + 7 * 86400))
	refs = randuri[de:de + 8]
	epg = epg or eEPGCache.getInstance()
	date = G.citeste(epg, [G.cheie(r) for r in refs], t0, t0 + 7200)
	prezent = date if t0 <= acum else G.citeste(epg, [G.cheie(r) for r in refs], acum, acum + 7200)
	from Components.HdsIptvSigle import cereReferinte
	cereReferinte([r.toString() for r in refs])
	curent = lista.session.nav.getCurrentlyPlayingServiceReference()
	canale = []
	def eveniment(e, r):
		if e is None:
			return None
		descriere = ""
		try:
			ev = epg.lookupEventId(r, e[0])
			if ev is not None:
				descriere = " ".join(t for t in (ev.getShortDescription(), ev.getExtendedDescription()) if t)
		except (AttributeError, TypeError):
			pass
		return {"id": e[0], "inceput": e[1], "durata": e[2], "titlu": _text(e[3]), "descriere": _text(descriere)}
	for i, r in enumerate(refs):
		ev = prezent.get(G.cheie(r), [])
		e = next((e for e in ev if e[1] <= acum < G.sfarsitul(e)), None)
		urm = next((v for v in ev if v[1] >= G.sfarsitul(e)), None) if e else next((v for v in ev if v[1] > acum), None)
		canale.append({"id": W.ref_publica(r.toString()), "nume": _text(_nume(r)), "numar": de + i + 1,
			"favorit": F.cheie(r.toString()) in favorite, "acum": curent is not None and G.cheie(curent) == G.cheie(r),
			"acum_epg": eveniment(e, r), "urmator": eveniment(urm, r),
			"emisiuni": [{"id": e[0], "inceput": e[1], "durata": e[2], "titlu": _text(e[3])}
				for e in G.vizibile(date.get(G.cheie(r), []), t0, t0 + 7200)]})
	redat = None
	if curent is not None:
		kid = W.ref_publica(curent.toString())
		if kid not in _canale:
			_canale[kid] = (curent, None)
		redat = next((c for c in canale if c["id"] == kid), None)
		if redat is None:
			ev = G.citeste(epg, [G.cheie(curent)], acum, acum + 7200).get(G.cheie(curent), [])
			e = next((e for e in ev if e[1] <= acum < G.sfarsitul(e)), None)
			urm = next((v for v in ev if v[1] >= G.sfarsitul(e)), None) if e else next((v for v in ev if v[1] > acum), None)
			redat = {"id": kid, "nume": _text(_nume(curent)), "acum_epg": eveniment(e, curent), "urmator": eveniment(urm, curent)}
	return 200, {"result": True, "grupa": gid if gid in ("favorite", "recente") else (g[0] if g else ""), "redat": redat,
		"grupe": [{"id": g[0], "nume": _text(g[1]), "numar": len(g[4])} for g in catalog], "canale": canale,
		"total": len(randuri), "de": de, "t0": t0, "t1": t0 + 7200,
		"semnal": _semnal(lista), "ore": [{"t": t, "text": s} for t, s in G.ore(t0, t0 + 7200)]}


def schimba(arg, lista=None):
	from Components import HdsIptvClasic as C, HdsFavorite as F
	lista = lista or _lista()
	canal = _canale.get(arg.get("id", ""))
	if lista is None or canal is None:
		return 404, {"result": False, "message": W._t("Lista s-a schimbat. Deschide din nou sursa.")}
	r, buchet = canal
	actiune = arg.get("actiune")
	if actiune == "porneste":
		C.porneste(lista, r, buchet)
	elif actiune == "favorit":
		F.pune(r.toString(), not F.este_in(r.toString(), tip="tv"), tip="tv", nume=r.getName())
	elif actiune == "detalii":
		from enigma import eEPGCache
		ev = eEPGCache.getInstance().lookupEventId(r, _numar(arg.get("eveniment")))
		text = " ".join(t for t in (ev.getEventName(), ev.getShortDescription(), ev.getExtendedDescription()) if t) if ev is not None else ""
		return 200, {"result": True, "text": _text(text)}
	elif actiune == "arhiva":
		from .internet_web import arhivaIptv
		return 200, arhivaIptv({}, ref_text=r.toString())
	else:
		return 400, {"result": False}
	return 200, {"result": True}


def rute(baza, resource, NOT_DONE_YET=None):
	class ListaResource(baza):
		def render_GET(self, request):
			def gata(cod, corp):
				try:
					request.write(self._raspunde(request, corp, cod))
					request.finish()
				except Exception:
					pass
			lucru = W.PeBucati(gen_lista(_argumente(request)), gata, W._m(None), termen_s=30)
			request.notifyFinish().addErrback(lucru.opreste)
			lucru.porneste()
			return NOT_DONE_YET

	class SchimbaResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			cod, corp = schimba(_argumente(request))
			return self._raspunde(request, corp, cod)

	class SiglaResource(baza):
		def render_GET(self, request):
			from Tools.PiconResolver import cauta_sigla_fundal
			from Components.HdsIptvSigle import cauta, MAX_OCTETI
			c = _canale.get(_argumente(request).get("id", ""))
			cale = (cauta_sigla_fundal(c[0], nume=c[0].getName()) or cauta(c[0].toString())) if c else ""
			try:
				with open(cale, "rb") as f:
					date = f.read(MAX_OCTETI + 1)
				if len(date) > MAX_OCTETI:
					raise ValueError()
			except (OSError, ValueError):
				request.setResponseCode(404)
				return b""
			request.setHeader(b"content-type", b"image/png" if date.startswith(b"\x89PNG") else b"image/jpeg")
			request.setHeader(b"x-content-type-options", b"nosniff")
			return date

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			return W.pagina(request, sablon=pagina_text)

	return {b"iptv-classic-list": ListaResource(), b"iptv-classic-change": SchimbaResource(),
		b"iptv-classic-logo": SiglaResource()}, PaginaResource()


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL__", stil).replace("__CONFIG__", config_pagina)


PAGINA = r"""<!DOCTYPE html><html lang="ro" class="iptv-prezentare"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Canale</title><style>__STIL__
*{box-sizing:border-box}body{margin:0;background:#10162a;color:#f2f4f8}
main{font-family:var(--font,sans-serif);font-size:17px;padding:18px 24px;max-width:1920px;margin:auto;--ipt-accent:var(--accent,#9fb4ff);--ipt-luminos:#9fb4ff;--ipt-marca:#374ea1;--ipt-celula:#282d3f;--ipt-acum:#404555;--ipt-gri:#aeb9cc}
main nav{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
main :is(button,a,input,select){font:inherit;color:inherit;background:var(--ipt-celula);border:1px solid #53638a;border-radius:8px;padding:8px 10px;cursor:pointer;text-decoration:none;min-width:0}
main :is(button,a,input,select):focus-visible{outline:2px solid var(--ipt-accent);outline-offset:-2px}main button[aria-pressed=true],main button.ales{border:2px solid var(--ipt-accent);background:var(--ipt-marca)}
.entete{display:flex;gap:24px;align-items:center;height:44px;margin-bottom:10px}.entete strong{flex:1;min-width:0}.sus{display:grid;grid-template-columns:minmax(0,1fr) min(24.1667vw,464px);gap:32px;margin-bottom:10px}.sus>div{min-width:0}.sus h2{margin:8px 0;font-size:30px}.info{padding:10px 0}.info nav{margin-top:16px}.info p{margin:10px 0}
#descriere{color:#c9d2e3;line-height:24px;max-height:72px;overflow:auto;white-space:normal;overflow-wrap:anywhere}
.preview{position:relative;aspect-ratio:16/9;border:2px solid #53638a;border-radius:14px;overflow:hidden;background:radial-gradient(ellipse at 70% 20%,#2a3350,#172036 70%);display:grid;place-items:center}.preview iframe{position:absolute;inset:0;width:100%;height:100%;border:0}.preview iframe[hidden]{display:none}
.mini{position:absolute;bottom:8px;left:8px;right:8px;border-radius:10px;padding:8px;background:#10162ac9;display:grid;grid-template-columns:42px minmax(0,1fr);column-gap:10px;row-gap:2px;align-items:center;pointer-events:none}.mini[hidden]{display:none}#mini-sigla{grid-column:1;grid-row:1/3}.mini .sigla{width:42px;height:42px}.mini-cap{display:flex;gap:8px;align-items:baseline;min-width:0;grid-column:2}.mini-cap .numar{flex:none}.mini-cap .text{flex:1}.mini p{margin:0}.mini .urmator{font-size:12px;color:var(--ipt-gri)}.mini progress{height:3px;margin:4px 0}.mini .date-mini{min-width:0;grid-column:2}
.corp{display:grid;grid-template-columns:17% minmax(0,1fr);gap:16px}.grupe{overflow:auto;max-height:560px}.grupe button{display:flex;align-items:center;gap:8px;width:100%;text-align:left;margin-bottom:8px;height:56px}.grupe button .text{flex:1}.grupe .numar{flex:none}.grila{min-width:0;overflow:auto}
.ipt-rand{display:grid;grid-template-columns:26% minmax(0,1fr);gap:8px;height:64px;padding-bottom:8px}.ipt-rand.antet{height:38px;align-items:center;color:var(--ipt-gri);font-size:14px;line-height:18px}.ipt-rand.antet>.ore,.ipt-rand.antet>.coloane{grid-column:2;grid-row:1}
.canal{display:flex;align-items:center;gap:10px;text-align:left;min-width:0;border:2px solid transparent}.numar{font-size:13px;color:var(--ipt-gri)}.canal .text{flex:1;min-width:0}.sigla{display:grid;place-items:center;position:relative;flex:none;width:44px;height:44px;border-radius:8px;background:#2a3350;font-size:16px;overflow:hidden}.sigla img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}.sigla img[hidden]{display:none}.canal.redat .numar{color:var(--ipt-luminos)}
.ore,.programe{position:relative;min-width:0;height:100%}.ore{overflow:hidden}.ore span{position:absolute;white-space:nowrap;top:50%;transform:translateY(-50%)}.coloane{display:none}.programe>.gol{position:absolute;inset:0;display:flex;align-items:center;padding:0 14px;border-radius:8px;background:var(--ipt-celula);color:var(--ipt-gri)}.lista .programe>.gol{display:none}
.emisiune{position:absolute;top:0;bottom:0;text-align:left;overflow:hidden;padding:8px 12px;border:2px solid transparent;border-radius:8px;max-width:100%}#iptv-clasic .emisiune.acum{background:var(--ipt-acum)}#iptv-clasic .emisiune.ales{border:2px solid var(--ipt-luminos);background:var(--ipt-marca)}
.acum-urmeaza{display:none;height:100%;border-radius:8px;background:var(--ipt-celula);border:2px solid transparent;min-width:0;grid-template-columns:58% minmax(0,1fr);align-items:center}.acum-urmeaza .acum{padding:0 14px;min-width:0}.acum-urmeaza .urmator{padding:0 14px;border-left:1px solid #404658;font-size:.82em;color:var(--ipt-gri);min-width:0}.acum-urmeaza progress{height:4px;margin-top:6px}.acum-urmeaza.ales{background:var(--ipt-marca);border-color:var(--ipt-luminos)}.acum-urmeaza.ales .urmator{color:#c9d2e3;border-left-color:#5a6488}
.lista .acum-urmeaza{display:grid}.lista .emisiune{display:none}.lista .ore{display:none}.lista .coloane{display:grid;grid-template-columns:58% minmax(0,1fr);height:100%;align-items:center}.lista .coloane .text{padding:0 16px}
.text{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}.text span{display:inline;white-space:nowrap}.text.ruleaza{ text-overflow:clip }.text.ruleaza span{display:inline-block;animation:derulare var(--timp,12s) linear infinite alternate}
@keyframes derulare{0%,15%{transform:translateX(0)}85%,100%{transform:translateX(var(--decalaj))}}
main progress{display:block;width:100%;height:5px;border:0;border-radius:4px;overflow:hidden;background:#404555;accent-color:var(--ipt-accent)}main progress::-webkit-progress-bar{background:#404555}main progress::-webkit-progress-value{background:var(--ipt-luminos)}main progress::-moz-progress-bar{background:var(--ipt-luminos)}main progress[hidden]{display:none}
#mesaj{min-height:20px;font-size:14px;color:#c9d2e3}#arhiva{max-height:50vh;overflow:auto}#arhiva button{display:block;width:100%;text-align:left}#semnal-panel{padding:8px}.jos{margin-top:12px}
html.iptv-prezentare #hdsRandSus{display:none}html.iptv-prezentare .hds-antet{margin-bottom:8px}#iptv-clasic .entete{height:32px}#iptv-clasic>nav button,#iptv-clasic>nav a,#iptv-clasic>nav select,#iptv-clasic>nav input{min-height:32px;height:32px;padding:4px 8px}#iptv-clasic .ipt-rand{height:56px}#iptv-clasic .ipt-rand.antet{height:34px}#iptv-clasic .acum-urmeaza{font-size:17px;line-height:20px}
#iptv-clasic button.ales,#iptv-clasic button[aria-pressed=true]{border:2px solid var(--ipt-luminos)}#iptv-clasic .canal.ales{background:var(--ipt-marca);border:2px solid var(--ipt-luminos)}#previzualizare{align-self:start;margin-top:24px;z-index:1}#iptv-clasic .ipt-rand{margin:0;min-height:0;padding:0 0 8px;line-height:normal}#iptv-clasic .canal{min-height:0;padding:4px 8px;line-height:normal;font-weight:400}#iptv-clasic .emisiune{min-height:0}#iptv-clasic .info button{min-height:32px}
@media(max-width:1300px){main{font-size:15px}.ipt-rand{height:52px}.sigla{width:34px;height:34px}.canal{gap:6px;padding:4px}.info nav{margin-top:10px}.sus h2{font-size:24px}.grupe button{height:44px}.info p{margin:8px 0}#descriere{line-height:20px;max-height:60px}}
@media(max-height:800px) and (min-width:701px){main{padding-top:8px}main nav{margin-bottom:6px;gap:6px}.entete{height:30px;margin-bottom:6px}.info{padding:0}.sus h2{margin:0 0 6px;font-size:23px}.info p{margin:6px 0}.info nav{margin-top:8px}.info button{font-size:13px;padding:6px}#iptv-clasic .ipt-rand{height:38px;padding-bottom:4px}#iptv-clasic .ipt-rand.antet{height:24px}.sus{margin-bottom:4px}.jos{margin-top:6px}.ipt-rand.antet{font-size:13px;line-height:16px}.canal .sigla{width:30px;height:30px;font-size:12px}.canal{font-size:14px}#iptv-clasic .acum-urmeaza{font-size:14px;line-height:17px}.acum-urmeaza progress{height:3px;margin-top:3px}#iptv-clasic .jos button{font-size:12px;padding:6px;min-height:32px;height:32px}.mini{font-size:13px}#descriere{line-height:19px;max-height:38px}}
@media(max-width:700px){main{font-size:14px;padding:10px}.corp{grid-template-columns:26% minmax(0,1fr);gap:8px}.ipt-rand{grid-template-columns:40% minmax(0,1fr);height:60px}.canal .sigla{width:26px;height:26px;font-size:11px}.canal .numar{display:none}.sus{grid-template-columns:minmax(0,1fr);gap:8px}.preview{width:100%;max-width:464px;justify-self:end}.sus h2{font-size:22px}.grupe button{padding:6px}.grupe .numar{display:none}.entete{gap:8px}main input{width:100%}.info nav{margin-top:8px}.acum-urmeaza,.lista .coloane{grid-template-columns:minmax(0,1fr)}.acum-urmeaza .urmator{border-left:0;padding-top:0}#iptv-clasic .acum-urmeaza{font-size:15px;line-height:18px}.acum-urmeaza progress{margin-top:3px}.lista .coloane .text+.text{display:none}}
</style></head><body><main id="iptv-clasic"><nav><strong>Canale</strong><a href="/iptv">Surse</a><a href="/settings?id=hds_lista_canale">Aspectul listei de canale</a><a href="/movies-series">Filme și seriale</a>
<select id="radacina" aria-label="Liste"><option value="buchete">Buchete</option><option value="sateliti">Sateliți</option><option value="furnizori">Furnizori</option><option value="alfabet">A-Z</option></select><button id="favorite">Favorite</button><button id="recente">Recente</button><input id="cauta" aria-label="Caută" placeholder="Caută"><button id="vedere">Listă / grilă</button></nav>
<header class="entete"><strong id="grupa-nume" class="text">Canale TV</strong><span id="data"></span><time id="ceas"></time></header>
<section class="sus"><div class="info"><h2 id="titlu">Canale TV</h2><p id="program"></p><progress id="progres" max="100" value="0" hidden></progress><p id="descriere"></p><nav><button id="porneste">Pornește pe receptor</button><button id="stea">Adaugă / scoate din favorite</button><button id="trecute">Emisiunile trecute</button><button id="info">Semnalul canalului redat</button></nav><p id="mesaj" role="status"></p><div id="semnal-panel" hidden></div></div><div class="preview"><button id="previzualizare">Previzualizare</button><iframe title="Previzualizare" src="about:blank" id="preview" hidden></iframe><div class="mini" id="mini" hidden><span id="mini-sigla"></span><div class="mini-cap"><span id="mini-numar" class="numar"></span><strong id="mini-nume" class="text"></strong></div><div class="date-mini"><p id="mini-acum"></p><progress id="mini-progres" max="100" value="0"></progress><p id="mini-urmator" class="urmator"></p></div></div></div></section>
<div class="corp"><aside class="grupe" id="grupe"></aside><section class="grila" id="grila"></section></div>
<nav class="jos"><button id="paginaSus">CH+ Pagină</button><button id="paginaJos">CH- Pagină</button><button id="inapoi">Ora anterioară</button><button id="acum">Acum</button><button id="inainte">Ora următoare</button></nav><section id="arhiva" hidden></section></main>
<script>
var CFG=__CONFIG__,S={vedere:"buchete",grupa:'',de:0,t0:0,ales:null,date:null},generatie=0;
function $(s){return document.getElementById(s)}
function url(p){return p+(CFG.jeton?(p.includes('?')?'&':'?')+'token='+encodeURIComponent(CFG.jeton):'')}
async function cere(p,date){var o={credentials:'same-origin',cache:'no-store',headers:{}};if(CFG.csrf)o.headers['X-HDS-CSRF']=CFG.csrf;if(date){o.method='POST';o.headers['Content-Type']='application/x-www-form-urlencoded';o.body=new URLSearchParams(date)}var r=await fetch(url(p),o);var d=await r.json();if(!r.ok||d.result===false)throw Error(d.message||r.status);return d}
function mesaj(e){$('mesaj').textContent=e.message||String(e||'')}
function text(s){var n=document.createElement('span');n.className='text';var t=document.createElement('span');t.textContent=s;n.appendChild(t);return n}
function deruleaza(){document.querySelectorAll('.text').forEach(function(n){if(!n.firstChild||!n.firstChild.getBoundingClientRect)return;var delta=n.firstChild.getBoundingClientRect().width-n.clientWidth;var activ=!!n.closest('.ales,:focus,[aria-pressed=true],.info,.mini');n.classList.toggle('ruleaza',activ&&delta>1);n.style.setProperty('--decalaj',-Math.max(0,delta)+'px');n.style.setProperty('--timp',Math.max(6,delta/28)+'s')})}
function puneText(id,s){var n=$(id);n.classList.add('text');n.textContent='';var t=document.createElement('span');t.textContent=s;n.appendChild(t)}
function puneDescriere(s){var n=$('descriere');n.classList.remove('text');n.textContent=s;n.scrollTop=0}
function ora(t){return new Date(t*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}
function proc(e){return e?Math.max(0,Math.min(100,(Date.now()/1000-e.inceput)*100/Math.max(1,e.durata))):0}
function logo(c){var n=document.createElement('span');n.className='sigla';n.textContent=(c.nume.trim().split(/\s+/).slice(0,2).map(function(x){return x[0]}).join('')||'TV').toUpperCase();var im=document.createElement('img');im.alt='';im.src=url('/api/iptv-classic-logo?id='+c.id);im.onerror=function(){im.hidden=true;var k=Number(im.dataset.reincercari||0);if(k<2){im.dataset.reincercari=String(k+1);setTimeout(function(){if(im.isConnected){im.src=url('/api/iptv-classic-logo?id='+c.id+'&v='+(k+1))}},1500*(k+1))}};im.onload=function(){im.hidden=false};n.appendChild(im);return n}
function alege(c,e){S.ales=c;document.querySelectorAll('[data-canal]').forEach(function(n){n.classList.toggle('ales',n.dataset.canal===c.id)});e=e||c.acum_epg;puneText('titlu',e?e.titlu:c.nume);$('stea').setAttribute('aria-pressed',String(c.favorit));puneText('program',e?ora(e.inceput)+' - '+ora(e.inceput+e.durata)+'   '+c.nume:'Fără program în ghid');puneDescriere(e&&e.descriere||'');$('progres').hidden=!e||e.durata<=0;$('progres').value=proc(e);requestAnimationFrame(deruleaza)}
function mini(c){$('mini').hidden=!c;if(!c)return;$('mini-sigla').replaceChildren(logo(c));$('mini-numar').textContent=c.numar||'';puneText('mini-nume',c.nume);puneText('mini-acum',c.acum_epg?'Acum  '+ora(c.acum_epg.inceput)+'   '+c.acum_epg.titlu:'Fără program în ghid');puneText('mini-urmator',c.urmator?'Urmează  '+ora(c.urmator.inceput)+'   '+c.urmator.titlu:'');$('mini-progres').hidden=!c.acum_epg||c.acum_epg.durata<=0;$('mini-progres').value=proc(c.acum_epg)}
function acumUrmeaza(c){var n=document.createElement('div');n.className='acum-urmeaza';n.dataset.canal=c.id;var a=document.createElement('div');a.className='acum';a.appendChild(text(c.acum_epg?c.acum_epg.titlu:'Fără program în ghid'));var p=document.createElement('progress');p.max=100;p.value=proc(c.acum_epg);p.hidden=!c.acum_epg||c.acum_epg.durata<=0;a.appendChild(p);n.appendChild(a);var u=text(c.urmator?ora(c.urmator.inceput)+'  '+c.urmator.titlu:'');u.classList.add('urmator');n.appendChild(u);return n}
async function incarca(){var g=++generatie,focus=document.activeElement,focusId=focus&&focus.dataset&&focus.dataset.focus;try{var d=await cere('/api/iptv-classic-list?'+new URLSearchParams({grupa:S.grupa,de:S.de,t0:S.t0,text:$('cauta').value,vedere:S.vedere}));if(g!==generatie)return;S.date=d;S.grupa=d.grupa;S.t0=d.t0;$('semnal-panel').textContent=(d.semnal||[]).map(function(x){return x.eticheta+': '+x.valoare}).join(' | ');var grupa=d.grupe.find(function(x){return x.id===S.grupa});puneText('grupa-nume',grupa?grupa.nume:$('radacina').selectedOptions[0].textContent);mini(d.redat);$('grupe').textContent='';d.grupe.forEach(function(x){var b=document.createElement('button');b.appendChild(text(x.nume));if(x.numar!=null){var k=document.createElement('span');k.className='numar';k.textContent=x.numar;b.appendChild(k)}b.dataset.focus='grupa-'+x.id;b.setAttribute('aria-pressed',String(x.id===S.grupa));b.onclick=function(){S.grupa=x.id;S.de=0;incarca()};$('grupe').appendChild(b)});var grid=$('grila');grid.textContent='';var head=document.createElement('div');head.className='ipt-rand antet';head.appendChild(text('Canale TV'));var ore=document.createElement('div');ore.className='ore';d.ore.forEach(function(x){var n=document.createElement('span');n.textContent=x.text;n.style.left=((x.t-d.t0)/72)+'%';ore.appendChild(n)});head.appendChild(ore);var col=document.createElement('div');col.className='coloane';col.appendChild(text('Acum'));col.appendChild(text('Urmează'));head.appendChild(col);grid.appendChild(head);
d.canale.forEach(function(c){var r=document.createElement('div');r.className='ipt-rand';var b=document.createElement('button');b.className='canal'+(c.acum?' redat':'');b.dataset.canal=c.id;b.dataset.focus='canal-'+c.id;var nr=document.createElement('span');nr.className='numar';nr.textContent=c.numar;b.appendChild(nr);b.appendChild(logo(c));b.appendChild(text(c.nume));b.onclick=function(){alege(c);action('porneste')};b.onfocus=function(){alege(c)};r.appendChild(b);var p=document.createElement('div');p.className='programe';if(!c.emisiuni.length){var g=text('Fără program în ghid');g.classList.add('gol');p.appendChild(g)}c.emisiuni.forEach(function(e){var n=document.createElement('button'),t=Date.now()/1000;n.className='emisiune'+(e.inceput<=t&&t<e.inceput+e.durata?' acum':'');n.dataset.focus='epg-'+c.id+'-'+e.id;n.style.left=((Math.max(e.inceput,d.t0)-d.t0)/72)+'%';n.style.width='calc('+((Math.min(e.inceput+e.durata,d.t1)-Math.max(e.inceput,d.t0))/72)+'% - 8px)';n.appendChild(text(e.titlu));n.onfocus=function(){alege(c,e);n.classList.add('ales')};n.onblur=function(){n.classList.remove('ales')};n.onclick=function(){alege(c,e);detalii(e.id)};p.appendChild(n)});p.appendChild(acumUrmeaza(c));r.appendChild(p);grid.appendChild(r)});var old=S.ales&&d.canale.find(function(c){return c.id===S.ales.id});S.ales=old||d.canale[0]||null;if(S.ales)alege(S.ales);else{puneText('titlu','Niciun canal găsit');puneText('program','');puneDescriere('');$('progres').hidden=true}if(focusId){var f=Array.from(document.querySelectorAll('[data-focus]')).find(function(n){return n.dataset.focus===focusId});if(f)f.focus({preventScroll:true})}deruleaza()}catch(e){if(g===generatie)mesaj(e)}}
async function detalii(eveniment){if(!S.ales)return;var id=S.ales.id;try{var d=await cere('/api/iptv-classic-change',{id:id,actiune:'detalii',eveniment:eveniment});if(S.ales&&S.ales.id===id){puneDescriere(d.text);deruleaza()}}catch(e){mesaj(e)}}
async function action(a){if(!S.ales||(a==='arhiva'&&!S.arhiva))return;var id=S.ales.id;try{var d=await cere('/api/iptv-classic-change',{id:id,actiune:a});if(a==='arhiva'){if(S.ales&&S.ales.id===id)arhiva(d);return}if(a==='porneste')mesaj('Canalul pornește pe receptor.');await incarca()}catch(e){mesaj(e)}}
function arhiva(d){var p=$('arhiva');p.hidden=false;p.textContent='';var inchide=document.createElement('button');inchide.textContent='Înapoi';inchide.onclick=function(){S.arhiva=false;p.hidden=true};p.appendChild(inchide);if(d.asteapta){mesaj('Se încarcă...');setTimeout(function(){action('arhiva')},600);return}if(!d.canal){mesaj('Canalul nu are arhivă la furnizor.');return}(d.programe||[]).forEach(function(x,i){var b=document.createElement('button');b.appendChild(text(x.text));b.onclick=async function(){try{await cere('/api/iptv-archive-start',{canal:d.id,i:i});mesaj('Emisiunea pornește pe receptor.')}catch(e){mesaj(e)}};p.appendChild(b)});deruleaza()}
$('porneste').onclick=function(){action('porneste')};$('stea').onclick=function(){action('favorit')};$('trecute').onclick=function(){S.arhiva=true;action('arhiva')};$('info').onclick=function(){$('semnal-panel').hidden=!$('semnal-panel').hidden};
['favorite','recente'].forEach(function(id){$(id).onclick=function(){S.grupa=id;S.de=0;incarca()}});
$('radacina').onchange=function(){S.vedere=this.value;S.grupa='';S.de=0;incarca()};var cautare;$('cauta').oninput=function(){clearTimeout(cautare);cautare=setTimeout(function(){S.de=0;incarca()},250)};
$('vedere').onclick=function(){$('grila').classList.toggle('lista');if($('grila').classList.contains('lista')&&S.ales)alege(S.ales);deruleaza()};$('paginaSus').onclick=function(){S.de=Math.max(0,S.de-8);incarca()};$('paginaJos').onclick=function(){if(S.date&&S.de+8<S.date.total)S.de+=8;incarca()};
$('inainte').onclick=function(){S.t0+=3600;incarca()};$('inapoi').onclick=function(){S.t0-=3600;incarca()};$('acum').onclick=function(){S.t0=0;incarca()};
$('previzualizare').onclick=function(){$('preview').hidden=false;$('preview').src=url('/tv');this.hidden=true};window.addEventListener('resize',deruleaza);document.addEventListener('focusin',deruleaza);setInterval(function(){if(!document.hidden)incarca()},60000);function ceas(){var d=new Date();$('data').textContent=d.toLocaleDateString();$('ceas').textContent=d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}ceas();setInterval(ceas,30000);incarca();
</script></body></html>"""


def N_(text):
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Canale"),
		N_("Surse"),
		N_("Aspectul listei de canale"),
		N_("Filme și seriale"),
		N_("Buchete"),
		N_("Sateliți"),
		N_("Furnizori"),
		N_("A-Z"),
		N_("Liste"),
		N_("Favorite"),
		N_("Recente"),
		N_("Caută"),
		N_("Listă / grilă"),
		N_("Canale TV"),
		N_("Pornește pe receptor"),
		N_("Adaugă / scoate din favorite"),
		N_("Emisiunile trecute"),
		N_("Previzualizare"),
		N_("Semnalul canalului redat"),
		N_("CH+ Pagină"),
		N_("CH- Pagină"),
		N_("Ora anterioară"),
		N_("Ora următoare"),
		N_("Acum"),
		N_("Înapoi"),
	),
	"js": (
		N_("Fără program în ghid"), N_("Acum"), N_("Urmează"),		N_("Înapoi"),		N_("Canale TV"),
		N_("Niciun canal găsit"),
		N_("Se încarcă..."),
		N_("Canalul nu are arhivă la furnizor."),
		N_("Canalul pornește pe receptor."),
		N_("Emisiunea pornește pe receptor."),
	),
}


def _traducePagina(sablon):
	from .traducere_pagini import traduce
	return traduce(sablon, TEXTE_PAGINA)
