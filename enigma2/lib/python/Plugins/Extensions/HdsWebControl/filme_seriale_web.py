# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Web page "Movies and series" (/movies-series): pair of the screen on the TV (Screens/HdsFilmeSeriale.py), rule from
24.09.2026. Same source (Components/HdsVod.py), same rows (Continue watching, Favorites, Recently added, categories),
movie and series page, search, favorites, and "Play" starts the movie on the TV from where you left off.

Posters pass through the receiver (/api/vod-photo, with the picture sign, not its address): the browser does not see the
provider host, and the receiver shrinks them once, in the same cache
as the screen. The whole library (tabs, grid, order and filters, letters, folders) is the one of the TV: Components/HdsVodBiblioteca.py;
the request of a grid goes as text in arg. API: GET /api/vod-sources; GET /api/vod?type=categories|row|recent|details|search&id=&type=&arg= (or
&request=<key>); GET /api/vod-local?id=&type=; GET /api/vod-photo?s=&l=&h=&type=; POST /api/vod-play (id, key, de_la), POST
/api/vod-favourite. Emby / Jellyfin servers (Components/HdsVodServere): GET /api/vod-servers; POST /api/vod-server (type=search:
network search; type=about: address -> the server's own name and its users; type=add: address, user, password; type=remove: id),
then GET /api/vod-server?job= until ready (network runs on a thread, page and TV do not wait). Password is never returned to the page.
0.7.7 (FLM): /movies-series?source=<id> opens directly on that account (the 'Movies and series' button on an Xtream account
card from /iptv; on TV the row under the card, Screens/IptvSetup); an unknown ID opens the page as usual.
"""
import json
import os
import re
import threading
import time
import uuid


def _(text):
	from .meniu_comun_web import _t
	return _t(text)


def N_(text):
	return text


def _V():
	from Components import HdsVod
	return HdsVod


def _P():
	from Components import HdsVodPoze
	return HdsVodPoze


def _Z():
	from Components import HdsVodPozitii
	return HdsVodPozitii


_SID = re.compile(r"^[0-9a-f]{8}$")
_CHEIE = re.compile(r"^([ves][0-9A-Za-z]{1,40}(\.[A-Za-z0-9]{1,5})?|[0-9a-f]{12}(-[0-9]{1,5})?)$")   # Xtream: numbers; Emby: numbers;
# Jellyfin: hex; disk: sum; 0.7.7 (FLM2): movies of an M3U playlist, channel key (HdsIptvSurse.cheieDinNume: 12 hex, -n).
_FELURI = ("categorii", "rand", "recente", "detalii", "cauta", "randacasa", "file", "pagina", "litera", "optiuni")


def _titluPublic(t, sid, Z, P):
	"""A title without addresses: the photo becomes its sign; progress and favorite are added."""
	t = dict(t)
	for camp in ("poza", "poster", "fundal"):
		if t.get(camp):
			t[camp] = P.semn(t[camp])
	cheie = t.get("cheie") or ""
	if cheie:
		k = Z.cheie(sid, cheie)
		t["progres"] = round(Z.progres(k), 3)
		t["pozitie"] = Z.pozitie(k)
	if t.get("vazut") or t.get("parte"):
		t["progres"] = 1 if t.get("vazut") else max(t.get("progres") or 0, round(t["parte"], 3))
	if t.get("sezoane"):
		t["sezoane"] = [dict(sz, episoade=[_titluPublic(e, sid, Z, P) for e in sz["episoade"]]) for sz in t["sezoane"]]
	return t


def raspunsPublic(rez, sid, Z=None, P=None):
	Z, P = Z or _Z(), P or _P()
	rez = dict(rez)
	if isinstance(rez.get("titluri"), list):
		rez["titluri"] = [_titluPublic(t, sid, Z, P) for t in rez["titluri"]]
	if isinstance(rez.get("detalii"), dict):
		d = _titluPublic(rez["detalii"], sid, Z, P)
		d["descriere"], d["traducere"] = _V().descriereTradusa(d.get("descriere", ""))
		if d.get("tip") == "seriale":
			d["favorit"] = Z.favorit(Z.cheie(sid, "s" + d["id"]))
		elif d.get("cheie"):
			k = Z.cheie(sid, d["cheie"])
			d["favorit"] = Z.favorit(k)
			st = Z.stare(k)
			d["subtitrari"], d["audio_vazut"] = st.get("sub") or [], st.get("aud") or []
		rez["detalii"] = d
	if "message" in rez and rez["message"]:
		rez["message"] = _(rez["message"])
	return rez


def _pozitiiServer(rez, src):
	"""Emby/Jellyfin servers keep the position (seen on another device too): the page shows the position from there."""
	if src is None or not src.continuaPeServer:
		return rez
	for t in (rez.get("titluri") or []) + ([rez["detalii"]] if isinstance(rez.get("detalii"), dict) else []):
		for x in [t] + [e for sz in t.get("sezoane") or [] for e in sz.get("episoade") or []]:
			p = src.pozitieServer(x.get("cheie") or "") if x.get("cheie") else None
			if p is not None:
				x["pozitie"] = p
	return rez


def vod(arg, V=None, Z=None, P=None):
	V = V or _V()
	cerere = arg.get("cerere", "")
	sid = arg.get("id", "")
	if not _SID.match(sid):
		return {"result": False, "message": _(V.E_FARA_SURSA)}
	if not cerere:
		fel = arg.get("fel", "")
		if fel not in _FELURI and fel != "vedere":
			return {"result": False, "message": _(V.E_LIPSA)}
		if fel == "categorii" and arg.get("arg") == "aleasa":
			(Z or _Z()).puneSursa(sid)              # chosen by the person and it has movies: TV and page open on it next time
			(Z or _Z()).scrie()
			return {"result": True}
		if fel == "vedere":
			return _vedere(arg, Z or _Z())
		cerere = V.cere(fel, sid, arg.get("tip", "") or "filme", arg.get("arg", ""))
		if not cerere:
			return {"result": False, "message": _(V.E_OCUPAT)}
	rez = V.rezultat(cerere)
	rez["cerere"] = cerere
	rez = raspunsPublic(rez, sid, Z, P)
	if not rez.get("lucreaza"):
		rez = _pozitiiServer(rez, V.sursa(sid))
	return rez


def _vedere(arg, Z):
	"""The order and filters of a library, the same on the TV and here: arg = the request; "+" in front keeps them."""
	from Components import HdsVodBiblioteca as B
	text = arg.get("arg", "")
	c = B.citeste(text.lstrip("+"))
	cheie = arg.get("id", "") + "/" + B.cheieVedere(c)
	if text.startswith("+"):
		Z.puneVedere(cheie, B.dePastrat(c, arg.get("gen", "")))
		Z.scrie()
		return {"result": True}
	c, gen = B.cuVederea(c, Z.vedere(cheie))
	return {"result": True, "cerere": c, "gen": gen}


def locale(arg, V=None, Z=None, P=None):
	"""Rows without network: Continue watching and Favorites."""
	V, Z, P = V or _V(), Z or _Z(), P or _P()
	sid, tip = arg.get("id", ""), arg.get("tip", "filme")
	if not _SID.match(sid):
		return {"result": False, "message": _(V.E_FARA_SURSA)}

	def titlu(k, r):
		cheie = k.split("/", 1)[1]
		t = {"nume": r.get("nume") or cheie, "poza": P.semn(r["poza"]) if r.get("poza") else "", "tip": r.get("tip") or "filme"}
		if cheie.startswith("s"):
			t.update(id=cheie[1:], tip="seriale")
		elif r.get("serial"):
			t.update(id=r["serial"], tip="seriale", nume=r.get("serial_nume") or t["nume"], episod=cheie,
				sub=_("S%s E%s") % (r.get("sezon", "?"), r.get("numar", "?")))
		else:
			t.update(id=cheie[1:].split(".")[0], cheie=cheie, progres=round(Z.progres(k), 3), pozitie=Z.pozitie(k))
		return t
	src = V.sursa(sid)
	cont = [titlu(k, r) for k, r in Z.continua(sid) if not tip or (r.get("tip") or "filme") == tip]
	if src is not None and src.continuaPeServer:
		cont = []               # 'Continue where you left off' row comes from the server, with the categories.
	fav = [titlu(k, r) for k, r in Z.favorite(sid) if not tip or (r.get("tip") or "filme") == tip]
	return {"result": True, "continua": cont, "favorite": fav, "recente": V.activ("recente")}


def reda(arg, V=None, Z=None, zap=None):
	"""Starts on TV, in the movie player, where you left off (de_la=0: from the beginning)."""
	V, Z = V or _V(), Z or _Z()
	sid, cheie = arg.get("id", ""), arg.get("cheie", "")
	if not _SID.match(sid) or not _CHEIE.match(cheie) or cheie[0] == "s":
		return {"result": False, "message": _(V.E_LIPSA)}
	src = V.sursa(sid)
	if src is None:
		return {"result": False, "message": _(V.E_FARA_SURSA)}
	meta = {"nume": arg.get("nume", "")[:200] or cheie, "tip": "seriale" if cheie[0] == "e" and src.fel != "m3u" else "filme"}
	for camp in ("serial", "serial_nume", "sezon", "numar"):
		if arg.get(camp):
			meta[camp] = arg[camp][:200]
	poza = _P().adresaSemn(arg.get("poza", ""))
	if poza:
		meta["poza"] = poza
	de_la = Z.pozitie(Z.cheie(sid, cheie)) if arg.get("de_la", "1") != "0" else 0
	if arg.get("de_la", "1") != "0" and src.continuaPeServer and src.pozitieServer(cheie) is not None:
		de_la = src.pozitieServer(cheie)
	(zap or _zapPlayer)(src, cheie, meta, de_la)
	return {"result": True, "message": _(N_("Pornește pe televizor.")) + ((" " + _(N_("Continuă de la %s.")) % _ora(de_la)) if de_la else "")}


def _ora(s):
	return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)


def _zapPlayer(src, cheie, meta, de_la):
	"""On the enigma2 thread (web requests come on it): opens the movie player over what is on the screen."""
	from Screens.HdsFilmeSeriale import reda as redaTv
	from . import meniu_comun_web as M
	redaTv(M.sesiune(), src, cheie, meta, de_la)


def favorit(arg, V=None, Z=None, P=None):
	V, Z, P = V or _V(), Z or _Z(), P or _P()
	sid, cheie = arg.get("id", ""), arg.get("cheie", "")
	if not _SID.match(sid) or not _CHEIE.match(cheie):
		return {"result": False, "message": _(V.E_LIPSA)}
	poza = P.adresaSemn(arg.get("poza", ""))
	acum = Z.comutaFavorit(Z.cheie(sid, cheie), {"nume": arg.get("nume", "")[:200], "poza": poza or "",
		"tip": "seriale" if cheie[0] == "s" else "filme"})
	return {"result": True, "favorit": acum, "message": _(N_("Adăugat la favorite.")) if acum else _(N_("Scos de la favorite."))}


def poza(arg, P=None):
	"""-> (JPEG bytes, None) or (None, HTTP code). 404 = not ready yet (page tries again)."""
	P = P or _P()
	adresa = P.adresaSemn(arg.get("s", ""))
	if not adresa:
		return None, 410
	try:
		l, h = int(arg.get("l", "0")), int(arg.get("h", "0"))
	except ValueError:
		return None, 400
	fel = arg.get("fel", "poster")
	if fel not in ("poster", "lat", "fundal") or not (16 <= l <= 1280 and 16 <= h <= 720):
		return None, 400
	cale = P.cere(adresa, l, h, fel)
	if not cale:
		return None, 404
	try:
		with open(cale, "rb") as f:
			return f.read(2 * 1024 * 1024), None
	except (IOError, OSError):
		# Stick removed: photo leaves cache and is brought again (page tries again at 404).
		P.lipsa(cale)
		return None, 404


# ------------------------------------------------------------------ Emby / Jellyfin servers

def _S():
	from Components import HdsVodServere
	return HdsVodServere


_lucrariServer = {}
_lacatServer = threading.Lock()


def servere(arg=None, S=None):
	S = S or _S()
	return {"result": True, "servere": S.publice()}


def _inFundal(functie, *argumente):
	cheie = uuid.uuid4().hex[:16]
	with _lacatServer:
		for k in [k for k, v in _lucrariServer.items() if time.monotonic() - v["ora"] > 600]:
			del _lucrariServer[k]
		if len(_lucrariServer) >= 8:
			return ""
		_lucrariServer[cheie] = {"ora": time.monotonic(), "rez": None}

	def lucru():
		try:
			rez = functie(*argumente)
		except Exception as e:
			print("[HdsWebControl] server media: %s" % type(e).__name__)
			rez = {"result": False, "message": _(_S().E_SERVER)}
		with _lacatServer:
			if cheie in _lucrariServer:
				_lucrariServer[cheie]["rez"] = rez
	fir = threading.Thread(target=lucru, name="HdsWebVodServer")
	fir.daemon = True
	fir.start()
	return cheie


def server(arg, S=None, fundal=None):
	"""POST: type=search (fel_server) | add (fel_server, address, user, password) | remove (id). Search and login on a thread."""
	S = S or _S()
	fundal = fundal or _inFundal
	fel, fs = arg.get("fel", ""), arg.get("fel_server", "")
	if fel == "scoate":
		ok = S.scoate(arg.get("id", ""))
		return {"result": ok, "servere": S.publice()}
	if fs not in S.FELURI:
		return {"result": False, "message": _(S.E_ADRESA)}
	if fel == "cauta":
		cheie = fundal(lambda: {"result": True, "gasite": S.descopera(2.0, (fs,))})
	elif fel == "despre":
		if not S.adresaBuna(arg.get("adresa", "")):
			return {"result": False, "message": _(S.E_ADRESA)}

		def despre():
			adresa = S.adresaBuna(arg.get("adresa", ""))
			d = S.despre(adresa)
			return {"result": True, "nume": S.numeAfisat(d["nume"], adresa), "utilizatori": d["utilizatori"]}
		cheie = fundal(despre)
	elif fel == "adauga":
		if not S.adresaBuna(arg.get("adresa", "")):
			return {"result": False, "message": _(S.E_ADRESA)}

		def adauga():
			ok, mesaj, sid = S.adauga(fs, arg.get("adresa", ""), arg.get("utilizator", ""), arg.get("parola", ""))
			return {"result": ok, "message": "" if ok else _(mesaj), "id": sid, "servere": S.publice()}
		cheie = fundal(adauga)
	else:
		return {"result": False, "message": _(_V().E_LIPSA)}
	if not cheie:
		return {"result": False, "message": _(_V().E_OCUPAT)}
	return {"result": True, "lucreaza": True, "lucrare": cheie}


def stareServer(arg):
	with _lacatServer:
		v = _lucrariServer.get(arg.get("lucrare", ""))
	if v is None:
		return {"result": False, "message": _(_V().E_EXPIRAT)}
	if v["rez"] is None:
		return {"result": True, "lucreaza": True, "lucrare": arg.get("lucrare", "")}
	return dict(v["rez"], lucreaza=False)


def _argumente(request, chei, maxim=200):
	rez = {}
	for c in chei:
		v = request.args.get(c.encode("ascii"), [b""])[0].decode("utf-8", "replace")
		rez[c] = v.strip()
	return rez


def rute(baza, resource):
	from . import meniu_comun_web as M

	def _eroare():
		return _("Filmele și serialele nu se pot citi acum. Încearcă din nou.")

	def citire(functie, chei):
		class Citire(baza):
			def render_GET(self, request):
				try:
					return self._raspunde(request, functie(_argumente(request, chei)))
				except Exception as e:
					print("[HdsWebControl] filme si seriale: %s" % type(e).__name__)
					return self._eroare(request, _eroare(), 503)
		return Citire()

	def schimbare(functie, chei):
		class Schimbare(baza):
			schimbaCeva = True

			def render_POST(self, request):
				try:
					return self._raspunde(request, functie(_argumente(request, chei)))
				except Exception as e:
					print("[HdsWebControl] filme si seriale: %s" % type(e).__name__)
					return self._eroare(request, _eroare(), 503)
		return Schimbare()

	class Surse(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, {"result": True, "surse": _V().publicSurse(), "ultima": _Z().ultimaSursa(),
					"postere_mari": _V().activ("postere_mari")})
			except Exception as e:
				print("[HdsWebControl] filme si seriale: %s" % type(e).__name__)
				return self._eroare(request, _eroare(), 503)

	class Server(baza):
		schimbaCeva = True

		def render_GET(self, request):
			try:
				return self._raspunde(request, stareServer(_argumente(request, ("lucrare",), 40)))
			except Exception as e:
				print("[HdsWebControl] filme si seriale: %s" % type(e).__name__)
				return self._eroare(request, _eroare(), 503)

		def render_POST(self, request):
			try:
				return self._raspunde(request, server(_argumente(request, ("fel", "fel_server", "adresa", "utilizator", "parola", "id"))))
			except Exception as e:
				print("[HdsWebControl] filme si seriale: %s" % type(e).__name__)
				return self._eroare(request, _eroare(), 503)

	class Poza(baza):
		def render_GET(self, request):
			octeti, cod = poza(_argumente(request, ("s", "l", "h", "fel"), 40))
			if octeti is None:
				request.setResponseCode(cod)
				request.setHeader(b"cache-control", b"no-store")
				return b""
			request.setHeader(b"content-type", b"image/jpeg")
			request.setHeader(b"cache-control", b"private, max-age=86400")
			return octeti

	class Pagina(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			return M.pagina(request, pagina_text)

	api = {
		b"vod-sources": Surse(),
		b"vod": citire(vod, ("fel", "id", "tip", "arg", "cerere")),
		b"vod-local": citire(locale, ("id", "tip")),
		b"vod-photo": Poza(),
		b"vod-play": schimbare(reda, ("id", "cheie", "de_la", "nume", "poza", "serial", "serial_nume", "sezon", "numar")),
		b"vod-favourite": schimbare(favorit, ("id", "cheie", "nume", "poza")),
		b"vod-servers": citire(servere, ()),
		b"vod-server": Server(),
	}
	return api, {b"movies-series": Pagina()}


def texte():
	return {k: _(v) for k, v in {
		"neasteptat": N_("Receptorul a răspuns neașteptat."),
		"nuRaspunde": N_("Receptorul nu răspunde. Verifică dacă este pornit și în aceeași rețea."),
		"faraSursa": N_("Nu ai niciun cont IPTV cu filme. Adaugă contul primit de la furnizor la IPTV."),
		"incarca": N_("Se încarcă..."), "gol": N_("Nimic aici încă."), "continua": N_("Continuă să vizionezi"),
		"favorite": N_("Favorite"), "recente": N_("Adăugate recent"), "filme": N_("Filme"), "seriale": N_("Seriale"),
		"rezultate": N_("Rezultate pentru „%s”"), "reda": N_("Redă pe televizor"), "inceput": N_("Redă de la început"),
		"continuaDe": N_("Continuă de la %s"), "adaugaFav": N_("Adaugă la favorite"), "scoateFav": N_("Scoate de la favorite"),
		"sezonul": N_("Sezonul %s"), "nota": N_("Nota %s"), "regia": N_("Regia: %s"), "actori": N_("Actori: %s"),
		"imagine": N_("Imagine: %s"), "audio": N_("Audio: %s"), "subtitrari": N_("Subtitrări: %s"), "inapoi": N_("Înapoi"),
		"caut": N_("Caut în tot catalogul; rezultatele apar pe măsură ce le găsesc."), "h": N_("%d h %02d min"), "min": N_("%d min"),
		"faraServer": N_("Nu ai încă un server %s. Îl caut în rețea; scrii apoi utilizatorul și parola."),
		"cautServer": N_("Caut serverul %s în rețea..."), "nuGasit": N_("Nu l-am găsit în rețea. Scrie adresa lui mai jos."),
		"adresa": N_("Adresa serverului"), "utilizator": N_("Utilizatorul"), "parola": N_("Parola"),
		"adauga": N_("Adaugă serverul"), "scoate": N_("Scoate serverul"), "maLeg": N_("Mă conectez la server..."),
		"legat": N_("Gata: serverul %s este adăugat."), "cautaIar": N_("Caută din nou în rețea"),
		"faraDisc": N_("Nu am găsit filme pe discuri, stick-uri sau în locurile din rețea."),
		"faraFilme": N_("Nu am găsit filme în %s."),
		"maConectez": N_("Mă conectez la %s..."), "nuRaspundeSursa": N_("%s nu răspunde acum. Mai încerc; filmele apar singure când răspunde."),
		"configureaza": N_("Configurează %s"), "configureazaIptv": N_("Configurează IPTV"), "configureazaDisc": N_("Configurează discurile"),
		"acasa": N_("Acasă"), "colectii": N_("Colecții"), "genuri": N_("Genuri"), "foldere": N_("Foldere"), "toate": N_("Toate (%s)"),
		"din": N_("%s din %s"), "titluri": N_("Titluri: %s"), "golFiltru": N_("Niciun titlu cu filtrele alese."), "sortare": N_("Sortare"),
		"dupaNume": N_("După nume"), "dupaAdaugate": N_("După data adăugării"), "dupaAn": N_("După an"), "dupaNota": N_("După notă"),
		"invers": N_("Ordinea inversă"), "nevazute": N_("Numai nevăzute"), "numaiFavorite": N_("Numai favorite"), "genul": N_("Genul: %s"),
		"anul": N_("Anul: %s"), "oricare": N_("oricare"),
		"maUit": N_("Mă uit la server..."), "utilizatorDe": N_("Utilizatorul de pe serverul %s"),
	}.items() if k != "grupe"} | {"grupe": dict((g, _(t)) for g, t in _V().GRUPE)}


def pagina_text(stil, config_pagina):
	from html import escape
	from .meniu_comun_web import STIL_PAGINI
	text = PAGINA.replace("__STIL_COMUN__", stil).replace("__STIL_PAGINI__", STIL_PAGINI)
	for cheie, valoare in {"__TITLU__": _("Filme și seriale"), "__CAUTA__": _("Caută"), "__CAUTA_ETICHETA__": _("Caută filme și seriale"),
			"__CONT__": _("Contul")}.items():
		text = text.replace(cheie, escape(valoare, quote=True))
	text = text.replace("__CONFIG__", config_pagina)
	return _cuLimba(text.replace("__TEXTE__", json.dumps(texte(), ensure_ascii=True).replace("</", "<\\/")))


# FSV (15.11.2026): texts over the background (title, description, rows, title page) have background shadow, like on the TV
# (Screens/HdsFilmeSeriale.py); background is the same dark photo (HdsVodPoze.MASTI["background"]).
PAGINA = """<!doctype html>
<html lang="ro"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLU__</title><style>__STIL_COMUN__ __STIL_PAGINI__
body{background:#0b1020} main{max-width:1600px!important;width:auto}
#fundal{position:fixed;inset:0;background-size:cover;background-position:center top;opacity:.55;z-index:-1;transition:background-image .3s}
.bara{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.fila{background:#10162a;border:0;color:#c9d2e3;padding:10px 18px;font-size:17px;cursor:pointer}
.fila.aleasa{background:#374ea1;color:#f2f4f8}
#mesaj{margin:6px 0 0;min-height:0}#info{min-height:150px;max-width:900px}#info h2{font-size:32px;margin:12px 0 4px}#meta{color:#c9d2e3}#desc{color:#c9d2e3;max-height:4.8em;overflow:hidden}
.vrand h3{margin:18px 0 8px;font-size:19px}
.vpostere{display:flex;gap:12px;overflow-x:auto;padding-bottom:8px;scroll-snap-type:x proximity}
.poster{flex:0 0 140px;min-width:0;max-width:140px;cursor:pointer;scroll-snap-align:start;background:none;border:0;padding:0;color:#c9d2e3;text-align:center}
.poster .img{position:relative;width:140px;height:210px;background:#1a2340;border:3px solid transparent;display:flex;align-items:center;justify-content:center;overflow:hidden;font-size:13px;padding:4px;box-sizing:border-box}
.poster .n{width:100%;max-height:100%;overflow:hidden}
.poster.lat{flex-basis:260px;max-width:260px}.poster.lat .img{width:260px;height:146px}
.vod-postere-mari .poster:not(.lat){flex-basis:clamp(180px,calc((100vw - 160px) / 6),300px);max-width:300px}
.vod-postere-mari .poster:not(.lat) .img{width:100%;height:auto;aspect-ratio:2/3}
.poster img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.poster:hover .img,.poster:focus .img{border-color:#374ea1}
.poster .t{font-size:13px;margin-top:4px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.poster .t span,.poster .n span{display:block}
.poster .vod-lung{display:block;white-space:nowrap;line-height:1.6;-webkit-line-clamp:unset}
.poster .vod-lung span{display:inline-block;min-width:100%}
.poster:hover .vod-lung span,.poster:focus-within .vod-lung span{animation:vodTitlu var(--durata,10s) linear infinite alternate}
@keyframes vodTitlu{0%,15%{transform:translateX(0)}85%,100%{transform:translateX(var(--drum))}}
.progres{position:absolute;left:0;right:0;bottom:0;height:6px;background:#000}.progres i{display:block;height:100%;background:#374ea1}
.progres i.plin{background:#4fd18b}
.bifa{position:absolute;top:0;right:0;width:26px;height:26px;background:#4fd18b;color:#0b1020;display:flex;align-items:center;justify-content:center;font-weight:700}
#grila{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:16px 14px;margin-top:12px}
#grila .poster{flex:none;max-width:none;width:100%}#grila .poster .img{width:100%;height:auto;aspect-ratio:2/3}
#grila .poster .a{color:#aeb9cc;font-size:12px;margin-top:2px}#grila .dosar .n{font-weight:700;font-size:16px}
#sus{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin-top:12px}#drum{font-size:16px;color:#c9d2e3}#drum button{background:none;border:0;color:#9fb4ff;padding:4px 0;cursor:pointer;font:inherit}
#numar{margin-left:auto;font-weight:700}#vedere{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin-top:8px}#vedere label{display:flex;gap:6px;align-items:center}
#vedere input{width:auto;min-height:0}#litere{display:flex;flex-wrap:wrap;gap:2px;margin-top:8px}#litere button{background:#10162a;border:0;color:#c9d2e3;min-width:30px;min-height:32px;padding:4px 6px;cursor:pointer}
#pagina{display:flex;gap:24px;flex-wrap:wrap}#pagina h2{font-size:34px;margin:0 0 6px}#pagina .mare{width:240px;height:360px;background:#1a2340;object-fit:cover}
#gol{text-align:center;padding:60px 16px}#gol p{font-size:22px;font-weight:600;margin:0 0 18px}
#pagina .dreapta{flex:1;min-width:280px}.piste{color:#f2f4f8}.oameni{color:#aeb9cc}
.ascuns{display:none!important}
main>h1,#info,.vrand h3,.poster .t,#pagina .dreapta{text-shadow:0 1px 3px #0b1020,0 0 2px #0b1020}
</style></head><body><div id="fundal"></div><main><pre id="pwvDateSalvate" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre>
<h1>__TITLU__</h1>
<section class="card"><div class="bara" id="grupe" role="tablist"></div>
<div id="server" class="ascuns"><p id="serverText"></p><div class="bara" id="gasite"></div>
<div class="bara"><input id="sAdresa" maxlength="200" placeholder="192.168.1.10:8096" autocomplete="off"></div>
<p id="serverNume" class="ascuns"></p><div class="bara" id="utilizatori"></div>
<div class="bara"><input id="sUtilizator" maxlength="100" autocomplete="username"><input id="sParola" type="text" maxlength="200" autocomplete="current-password">
<button type="button" id="sAdauga"></button><button type="button" id="sCauta"></button></div></div>
<div class="bara" id="baraFilme">
<span class="bara" id="file" role="tablist"></span>
<input type="search" id="text" maxlength="80" aria-label="__CAUTA_ETICHETA__" placeholder="__CAUTA_ETICHETA__">
<button type="button" id="cauta">__CAUTA__</button>
<label id="contEticheta" class="ascuns">__CONT__ <select id="cont"></select></label>
<button type="button" id="sScoate" class="ascuns"></button></div>
<p id="mesaj" class="mesaj" role="status" aria-live="polite"></p></section>
<section id="gol" class="ascuns" role="status" aria-live="polite"><p id="golText"></p><button type="button" class="principal" id="golButon"></button></section>
<section id="biblioteca" class="ascuns"><div id="sus"><span id="drum"></span><span id="numar"></span></div>
<div id="vedere"><select id="sortare"></select><label><input type="checkbox" id="invers"><span></span></label><label><input type="checkbox" id="nevazute"><span></span></label>
<label><input type="checkbox" id="favorite"><span></span></label><select id="gen"></select><select id="an"></select></div>
<div id="litere"></div><div id="grila"></div></section>
<section id="acasa"><div id="info"><h2 id="titlu"></h2><div id="meta"></div><p id="desc"></p></div><div id="randuri"></div></section>
<section id="detalii" class="card ascuns"><button type="button" id="inapoi"></button><div id="pagina"></div></section>
</main><script>
"use strict";
var CFG=__CONFIG__, T=__TEXTE__;
var S={sid:"",tip:"filme",randuri:[],cat:[],catPus:0,detalii:{},cereri:0,pagina:0,mari:false,inLucru:0,areFilme:false,tinut:false,despre:0};
function $(id){return document.getElementById(id)}
function el(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
function cale(c){if(CFG.jeton)c+=(c.indexOf("?")<0?"?":"&")+"token="+encodeURIComponent(CFG.jeton);return c}
function cerere(c,metoda,date){
 var opt={method:metoda||"GET",cache:"no-store",credentials:"same-origin",headers:{}};
 if(CFG.csrf)opt.headers["X-HDS-CSRF"]=CFG.csrf;
 if(date){opt.headers["Content-Type"]="application/x-www-form-urlencoded";opt.body=date.toString()}
 return fetch(cale(c),opt).then(function(r){
  if(r.status===401&&!CFG.jeton){location.replace("/");throw new Error()}
  return r.json().catch(function(){return {result:false,message:T.neasteptat}})
 })
}
function mesaj(t){$("mesaj").textContent=t||""}
function durata(s){if(!s)return "";var m=Math.round(s/60);return m>=60?T.h.replace("%d",Math.floor(m/60)).replace("%02d",("0"+m%60).slice(-2)):T.min.replace("%d",m)}
function ora(s){var h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60;return (h?h+":"+("0"+m).slice(-2):m)+":"+("0"+x).slice(-2)}
function nota(n){return n?T.nota.replace("%s",n.replace(".",",")):""}
function meta(d){return [d.an,durata(d.durata),nota(d.nota),d.gen,d.varsta].filter(Boolean).join("  ·  ")}
function lucrare(q){
 var pauza=100;                                    /* a page of the grid is ready in 0,1-0,2 s; a long work is asked rarely */
 return cerere("/api/vod?"+q.toString()).then(function asteapta(d){
  if(d.lucreaza){return new Promise(function(r){setTimeout(r,pauza);pauza=Math.min(500,pauza*1.6)}).then(function(){return cerere("/api/vod?id="+S.sid+"&cerere="+encodeURIComponent(d.cerere))}).then(function(x){if(x.lucreaza&&x.titluri&&q.onPartial)q.onPartial(x.titluri);return asteapta(x)})}
  return d})
}
function cere(fel,arg,tip){var q=new URLSearchParams();q.set("fel",fel);q.set("id",S.sid);q.set("tip",tip||S.tip);q.set("arg",arg||"");return q}
function imagine(box,semn,l,h,fel){
 if(!semn)return;var i=new Image(),n=0;i.alt="";i.loading="lazy";i.style.opacity=0;i.onload=function(){i.style.opacity=1};      /* the name stays until the picture is here */
 i.onerror=function(){if(++n<12)setTimeout(function(){i.src=src+"&r="+n},1000+300*n);else i.remove()};
 var src=cale("/api/vod-photo?s="+semn+"&l="+l+"&h="+h+"&fel="+fel);i.src=src;box.appendChild(i)
}
function deruleazaPoster(b){
 b.querySelectorAll(".t,.n").forEach(function(c){
  var s=c.firstElementChild;c.classList.remove("vod-lung");
  var lung=s.scrollWidth>c.clientWidth+1||c.scrollHeight>c.clientHeight+1;
  c.classList.toggle("vod-lung",lung);
  var drum=lung?Math.max(0,s.scrollWidth-c.clientWidth):0;s.style.setProperty("--drum",(-drum)+"px");
  s.style.setProperty("--durata",Math.max(4,drum/30+3)+"s")
 })
}
var marimePoster=typeof ResizeObserver!=="undefined"?new ResizeObserver(function(entries){
 entries.forEach(function(e){deruleazaPoster(e.target)})
}):null;
function poster(t,lat){
 var b=el("button","poster"+(lat?" lat":""));b.type="button";
 var box=el("div","img"),n=el("div","n");n.appendChild(el("span","",t.nume));box.appendChild(n);
 b.appendChild(box);imagine(box,t.poza,lat?320:S.mari?320:162,lat?180:S.mari?480:243,lat?"lat":"poster");
 if(t.progres>=1)box.appendChild(el("div","bifa","\u2713"));
 if(t.progres>0){var p=el("div","progres"),i=el("i",t.progres>=1?"plin":"");i.style.width=Math.round(t.progres*100)+"%";p.appendChild(i);box.appendChild(p)}
 var titre=el("div","t");titre.appendChild(el("span","",t.sub||t.nume));b.appendChild(titre);
 function ales(){deruleazaPoster(b);arata(t);if(marimePoster){marimePoster.disconnect();marimePoster.observe(b)}}
 b.addEventListener("focus",ales);b.addEventListener("mouseenter",ales);
 b.addEventListener("click",function(){if(t.toate)deschideGrila(t.toate,t.titlu,false);else deschide(t)});return b
}
function rand(titlu,titluri,lat){
 var r=el("div","vrand");r.appendChild(el("h3","",titlu));var p=el("div","vpostere");
 if(titluri===null)p.appendChild(el("p","nota",T.incarca));else if(!titluri.length)p.appendChild(el("p","nota",T.gol));
 else{titluri.forEach(function(t){p.appendChild(poster(t,lat))});if(!S.aratat&&$("acasa").contains(document.activeElement)===false){S.aratat=true;arata(titluri[0])}}r.appendChild(p);return r
}
var infoT=null;
function arata(t){
 $("titlu").textContent=t.nume;$("meta").textContent=[t.an,nota(t.nota)].filter(Boolean).join("  ·  ");$("desc").textContent="";
 clearTimeout(infoT);if(!t.id)return;infoT=setTimeout(function(){detalii(t).then(function(d){if(!d)return;$("titlu").textContent=d.nume||t.nume;$("meta").textContent=meta(d);$("desc").textContent=d.descriere||"";fundal(d)})},400)
}
function fundal(d){var s=d.fundal||d.poster;$("fundal").style.backgroundImage=s?"url('"+cale("/api/vod-photo?s="+s+"&l=960&h=540&fel=fundal")+"')":""}
function detalii(t){
 var k=(t.tip||S.tip)+t.id,sursa=S.sid,generatie=S.cereri;
 if(S.detalii[k]&&S.detalii[k].traducere!=="lucru")return Promise.resolve(S.detalii[k]);
 return lucrare(cere("detalii",t.id,t.tip||S.tip)).then(function(d){
  if(sursa!==S.sid || generatie!==S.cereri)return null;
  if(d.result){d.detalii._cerere=d.cerere;S.detalii[k]=d.detalii;return d.detalii}mesaj(d.message);return null})
}
/* the open source: its name in every text, and what is said when it has nothing or does not answer */
function sursa(){return G.surse.filter(function(s){return s.id===S.sid})[0]||{}}
function arataGol(text){
 $("gol").classList.toggle("ascuns",!text);$("acasa").classList.toggle("ascuns",!!text);if(!text)return;
 var srv=G.grupa==="emby"||G.grupa==="jellyfin";$("golText").textContent=text;
 $("golButon").textContent=srv?T.configureaza.replace("%s",T.grupe[G.grupa]):G.grupa==="iptv"?T.configureazaIptv:T.configureazaDisc
}
function verifica(tura){
 if(tura!==S.cereri||!S.sid)return;
 if(S.areFilme){
  arataGol("");
  if(!S.tinut&&(!G.incerc||!G.ultima)){S.tinut=true;G.ultima=S.sid;cerere("/api/vod?fel=categorii&arg=aleasa&id="+S.sid+"&tip=filme")}
  G.incerc=null;return
 }
 if(S.inLucru>0)return;
 if(S.catPus<S.cat.length){maiMulte();return}
 if(urmatoarea(false))return;
 arataGol(G.grupa==="disc"?T.faraDisc:T.faraFilme.replace("%s",sursa().afisat))
}
function gataRand(tura,titluri){if(tura!==S.cereri)return;S.inLucru--;if(titluri&&titluri.length)S.areFilme=true;verifica(tura)}
/* first opening: a source with nothing gives way to the next one; the source used last stays when it only does not answer */
function urmatoarea(nuRaspunde){
 var l=G.incerc;if(!l||!l.length)return false;
 var acum=l[0];
 if(nuRaspunde&&acum===G.ultima){G.incerc=null;return false}
 if(!G.prima||nuRaspunde&&!G.primaTace){G.prima=acum;G.primaTace=nuRaspunde}
 l.shift();
 var tinta=l[0];
 if(!tinta){G.incerc=null;if(G.prima===acum)return false;tinta=G.prima}
 var s=G.surse.filter(function(x){return x.id===tinta})[0];
 grupa(s.grupa,s.id,true);return true
}
function faraRaspuns(tura,d){
 if(S.tace===tura)return;S.tace=tura;              /* movies and series ask the same server: said once */
 if(urmatoarea(true))return;
 var spune=S.areFilme?mesaj:arataGol;              /* favorites kept on the receiver stay on the page */
 if(!d.trecator){spune(d.message);return}
 G.legatura=G.legatura||Date.now();
 spune((Date.now()-G.legatura>25000?T.nuRaspundeSursa:T.maConectez).replace("%s",sursa().afisat));
 setTimeout(function(){if(tura===S.cereri)porneste(true)},4000)
}
function mii(n){var l=document.documentElement.lang.slice(0,2);return String(n).replace(/\\B(?=(\\d{3})+$)/g,/en|zh|ar/.test(l)?",":/ro|de|es|it|nl|pt|tr|el|hr|sl|sr|da|is|ca|fy/.test(l)?".":"\\u00a0")}
function cuToate(titluri,total,c,titlu){return total?titluri.concat([{nume:T.toate.replace("%s",mii(total)),toate:c,titlu:titlu}]):titluri}
/* the home page: movies and series together, each row ends with the tile that opens all of them */
function porneste(iar){
 var tura=++S.cereri;S.aratat=false;$("randuri").innerHTML="";S.cat=[];S.catPus=0;S.inLucru=5;S.areFilme=false;S.tinut=false;
 L.drum=[];puneFila("acasa");$("biblioteca").classList.add("ascuns");
 if(!iar){G.legatura=0;arataGol("");$("detalii").classList.add("ascuns")}
 S.conectez=T.maConectez.replace("%s",sursa().afisat);if(G.grupa!=="disc"&&!iar)mesaj(S.conectez);
 cereFile();
 var cont=$("randuri"),locale=el("div"),continua=[el("div"),el("div")];continua.concat(locale).forEach(function(x){cont.appendChild(x)});
 cerere("/api/vod-local?tip=&id="+S.sid).then(function(d){
  if(tura!==S.cereri||!d.result)return;
  if(d.continua.length)locale.appendChild(rand(T.continua,d.continua,false));
  if(d.favorite.length)locale.appendChild(rand(T.favorite,d.favorite,false));
  gataRand(tura,d.continua.concat(d.favorite))});
 ["filme","seriale"].forEach(function(tip,nr){
  var loc=el("div");cont.appendChild(loc);
  lucrare(cere("recente","",tip)).then(function arata(d){if(tura!==S.cereri)return;var t=d.result?d.titluri||[]:[];
   if(!t.length&&d.aduce){var q=new URLSearchParams();q.set("id",S.sid);q.set("cerere",d.aduce);return lucrare(q).then(function(x){x.aduce="";return arata(x)})}
   t.forEach(function(x){x.tip=x.tip||tip});
   if(t.length)loc.appendChild(rand(T.recente+"  ·  "+T[tip],cuToate(t,d.total,{fel:"titluri",tip:tip,sort:"adaugate"},T[tip]),false));gataRand(tura,t)});
  lucrare(cere("categorii","",tip)).then(function(d){if(tura!==S.cereri)return;if($("mesaj").textContent===S.conectez)mesaj("");
   if(!d.result){faraRaspuns(tura,d);return}G.legatura=0;
   d.categorii.forEach(function(c){c.tip=tip;if(c.id==="continua"&&nr)c.nume+="  ·  "+T.seriale});
   d.categorii.filter(function(c){return c.id==="continua"}).forEach(function(c){puneCategoria(c,continua[nr])});
   d.categorii=d.categorii.filter(function(c){return c.id!=="continua"});
   S.cat=nr?S.cat.concat(d.categorii):S.cat.slice(0,S.catPus).concat(d.categorii,S.cat.slice(S.catPus));maiMulte();gataRand(tura)})
 })
}
function puneCategoria(c,cont){
  var tura=S.cereri,r=rand(c.nume,null,false);cont.appendChild(r);S.inLucru++;
  lucrare(cere("randacasa",c.id,c.tip)).then(function(d){if(tura!==S.cereri)return;var t=d.result?d.titluri:[];t.forEach(function(x){x.tip=x.tip||c.tip});
   if(t.length)cont.replaceChild(rand(c.nume,c.id==="continua"?t:cuToate(t,d.total,{fel:"titluri",tip:c.tip,"in":c.id},c.nume),false),r);else r.remove();gataRand(tura,t)})
}
function maiMulte(){var acum=S.cat.slice(S.catPus,S.catPus+4);S.catPus+=4;acum.forEach(function(c){puneCategoria(c,$("randuri"))})}
/* ---- the whole library: tabs, grid, order and filters, letters, folders (the same requests as on the TV) */
var L={fila:"acasa",file:[],de:"",drum:[],total:0,puse:0,lucru:false,tura:0,dorit:0,sus:0};
function cereFile(){
 if(L.de===S.sid)return;L.de=S.sid;L.file=[];puneFila(L.fila);var sid=S.sid;
 lucrare(cere("file","")).then(function(d){if(sid!==S.sid)return;if(!d.result){L.de="";return}L.file=d.file;puneFila(L.fila)})
}
function puneFila(f){
 L.fila=f;var c=$("file"),lista=[{id:"acasa"}].concat(L.file.length?L.file:[{id:"filme"},{id:"seriale"}]);c.innerHTML="";
 lista.forEach(function(x){if(!T[x.id])return;var b=buton(T[x.id],"fila"+(x.id===f?" aleasa":""),function(){
  G.incerc=null;if(x.id==="acasa"){porneste();return}
  L.fila=x.id;deschideGrila(x.cerere||{fel:G.grupa==="iptv"?"categorii":"titluri",tip:x.id},T[x.id],false)});b.setAttribute("role","tab");c.appendChild(b)})
}
function deschideGrila(c,titlu,adauga){
 var tura=++S.cereri;if(!adauga){L.drum=[];if(c.tip&&L.fila==="acasa")L.fila=c.tip}
 puneFila(L.fila);$("acasa").classList.add("ascuns");$("detalii").classList.add("ascuns");$("gol").classList.add("ascuns");$("biblioteca").classList.remove("ascuns");mesaj("");
 ++L.tura;L.lucru=true;$("grila").innerHTML="";$("numar").textContent="";$("litere").classList.add("ascuns");$("vedere").classList.add("ascuns");   /* until its order is known */
 var q=cere("vedere",JSON.stringify(c));
 cerere("/api/vod?"+q.toString()).then(function(d){if(tura!==S.cereri)return;L.drum.push({c:d.result?d.cerere:c,titlu:titlu,gen:d.gen||""});grila()}).catch(function(){mesaj(T.nuRaspunde)})
}
function drum(){
 var d=$("drum");d.innerHTML="";
 L.drum.forEach(function(x,i){
  if(i)d.appendChild(document.createTextNode("  ›  "));
  if(i<L.drum.length-1)d.appendChild(buton(x.titlu,"",function(){L.drum=L.drum.slice(0,i+1);grila()}));else d.appendChild(document.createTextNode(x.titlu))})
}
function grila(deLa){
 var c=L.drum[L.drum.length-1].c,tura=++L.tura;L.total=0;L.puse=deLa||0;L.sus=L.puse;L.lucru=false;$("grila").innerHTML="";$("numar").textContent="";drum();
 var titluri=c.fel==="titluri"||c.fel==="colectii"||!!c["in"];$("vedere").classList.toggle("ascuns",!titluri);
 $("sortare").value=c.sort||"nume";$("invers").checked=!!c.invers;$("nevazute").checked=!!c.nevazute;$("favorite").checked=!!c.favorite;
 $("litere").classList.toggle("ascuns",(c.sort||"nume")!=="nume"||c.fel==="categorii");
 optiuni(c,titluri,tura);aduce(tura)
}
function optiuni(c,titluri,tura){
 var gen=$("gen"),an=$("an");[gen,an].forEach(function(s){s.innerHTML="";s.classList.add("ascuns")});if(!titluri)return;
 var ultim=L.drum[L.drum.length-1];
 lucrare(cere("optiuni",JSON.stringify(c))).then(function(d){if(tura!==L.tura||!d.result)return;
  function pune(s,sablon,lista,ales){if(!lista.length)return;s.classList.remove("ascuns");[["",T.oricare]].concat(lista).forEach(function(x){var o=el("option","",sablon.replace("%s",x[1]));o.value=x[0];o.dataset.nume=x[1];s.appendChild(o)});s.value=ales||""}
  if(c.fel==="titluri"&&(!c.gen||ultim.gen))pune(gen,T.genul,d.genuri,c.gen);pune(an,T.anul,d.ani.map(function(a){return [a,a]}),c.an)})
}
function dala(t){
 var b=el("button","poster"+(t.dosar?" dosar":""));b.type="button";
 var box=el("div","img"),n=el("div","n");n.appendChild(el("span","",t.nume));box.appendChild(n);b.appendChild(box);imagine(box,t.poza,320,480,"poster");
 if(t.progres>=1)box.appendChild(el("div","bifa","\u2713"));
 if(t.progres>0){var p=el("div","progres"),i=el("i",t.progres>=1?"plin":"");i.style.width=Math.round(t.progres*100)+"%";p.appendChild(i);box.appendChild(p)}
 if(t.poza||!t.dosar){var titre=el("div","t");titre.appendChild(el("span","",t.nume));b.appendChild(titre)}
 var a=[t.an,t.nota?t.nota.replace(".",","):"",t.numar?mii(t.numar):""].filter(Boolean).join("  ·  ");if(a)b.appendChild(el("div","a",a));
 b.addEventListener("click",function(){if(t.dosar)deschideGrila(t.dosar,t.nume,true);else if(t.id)deschide(t)});return b
}
function aduce(tura){
 if(L.lucru||tura!==L.tura||L.puse&&L.puse>=L.total&&L.total)return;L.lucru=true;
 var de=Math.floor(L.puse/42)*42;
 lucrare(cere("pagina",de+"|"+JSON.stringify(L.drum[L.drum.length-1].c))).then(function(d){
  if(tura!==L.tura)return;L.lucru=false;
  if(!d.result){mesaj(d.message);if(d.trecator)setTimeout(function(){aduce(tura)},4000);return}
  mesaj("");L.total=d.total;
  d.titluri.slice(L.puse-de).forEach(function(t){$("grila").appendChild(dala(t))});L.puse=de+d.titluri.length;
  $("numar").textContent=L.sus?T.din.replace("%s",mii(L.sus+1)).replace("%s",mii(L.total)):$("vedere").classList.contains("ascuns")?mii(L.total):T.titluri.replace("%s",mii(L.total));
  if(!L.total)$("grila").appendChild(el("p","nota",L.drum[L.drum.length-1].c.nevazute||L.drum[L.drum.length-1].c.favorite||L.drum[L.drum.length-1].c.an||L.drum[L.drum.length-1].gen?T.golFiltru:T.gol));
  if(d.titluri.length&&L.puse<L.total&&document.body.offsetHeight<innerHeight+scrollY+900)aduce(tura)
 }).catch(function(){L.lucru=false;mesaj(T.nuRaspunde)})
}
function schimbaVederea(camp,valoare){
 var d=L.drum[L.drum.length-1],c=Object.assign({},d.c);if(valoare)c[camp]=valoare;else delete c[camp];
 if(camp==="sort"&&valoare==="nume")delete c.sort;if(camp==="sort")delete c.invers;if(camp==="gen")d.gen=valoare?$("gen").selectedOptions[0].dataset.nume:"";
 d.c=c;var q=cere("vedere","+"+JSON.stringify(c));q.set("gen",d.gen||"");cerere("/api/vod?"+q.toString());grila()
}
function litera(l){
 var c=L.drum[L.drum.length-1].c,tura=L.tura;
 lucrare(cere("litera",l+"|"+JSON.stringify(c))).then(function(d){if(tura===L.tura&&d.result)grila(d.dosare?d.loc_dosare:d.loc)})
}
[["nume","dupaNume"],["adaugate","dupaAdaugate"],["an","dupaAn"],["nota","dupaNota"]].forEach(function(x){var o=el("option","",T[x[1]]);o.value=x[0];$("sortare").appendChild(o)});
$("sortare").setAttribute("aria-label",T.sortare);$("sortare").addEventListener("change",function(){schimbaVederea("sort",this.value)});
[["invers","invers"],["nevazute","nevazute"],["favorite","numaiFavorite"]].forEach(function(x){$(x[0]).nextElementSibling.textContent=T[x[1]];$(x[0]).addEventListener("change",function(){schimbaVederea(x[0],this.checked)})});
["gen","an"].forEach(function(x){$(x).addEventListener("change",function(){schimbaVederea(x,this.value)})});
"#ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("").forEach(function(l){$("litere").appendChild(buton(l,"",function(){litera(l)}))});
window.addEventListener("scroll",function(){
 if(innerHeight+scrollY<=document.body.offsetHeight-900)return;
 if(!$("biblioteca").classList.contains("ascuns"))aduce(L.tura);else if(!$("acasa").classList.contains("ascuns")&&S.catPus<S.cat.length)maiMulte()});
function buton(text,cls,f){var b=el("button",cls||"",text);b.type="button";b.addEventListener("click",f);return b}
function reda(t,d,deLa,extra){
 var q=new URLSearchParams();q.set("id",S.sid);q.set("cheie",t.cheie);q.set("de_la",deLa?"1":"0");q.set("nume",t.nume||"");q.set("poza",t.poza||d.poster||"");
 Object.keys(extra||{}).forEach(function(k){q.set(k,extra[k])});
 cerere("/api/vod-play","POST",q).then(function(r){mesaj(r.message)}).catch(function(){mesaj(T.nuRaspunde)})
}
function favorit(cheie,nume,poza,b){
 var q=new URLSearchParams();q.set("id",S.sid);q.set("cheie",cheie);q.set("nume",nume);q.set("poza",poza||"");
 cerere("/api/vod-favourite","POST",q).then(function(r){mesaj(r.message);if(r.result)b.textContent=r.favorit?T.scoateFav:T.adaugaFav})
}
function deschide(t){
	var generatie = S.cereri, sursa = S.sid, pagina=++S.pagina;
 S.loc=scrollY;$("acasa").classList.add("ascuns");$("biblioteca").classList.add("ascuns");$("detalii").classList.remove("ascuns");var p=$("pagina");p.innerHTML="";p.appendChild(el("p","nota",T.incarca));scrollTo(0,0);
 detalii(t).then(function(d){
	if(pagina!==S.pagina || generatie!==S.cereri || sursa!==S.sid)return;
  p.innerHTML="";if(!d)return;fundal(d);
  var st=el("div");var img=el("div","mare");img.style.position="relative";st.appendChild(img);imagine(img,d.poster||t.poza,240,360,"poster");p.appendChild(st);
  var dr=el("div","dreapta");p.appendChild(dr);
  dr.appendChild(el("h2","",d.nume||t.nume));dr.appendChild(el("p","",meta(d)));var descriere=el("p","",d.descriere||"");dr.appendChild(descriere);
	function traducereNoua(){
		if(pagina!==S.pagina || generatie!==S.cereri || sursa!==S.sid || !descriere.isConnected || $("detalii").classList.contains("ascuns"))return;
		var q=new URLSearchParams();q.set("id",sursa);q.set("cerere",d._cerere);
		lucrare(q).then(function(rez){
			var n=rez.result&&rez.detalii;
			if(!n || pagina!==S.pagina || generatie!==S.cereri || sursa!==S.sid || !descriere.isConnected)return;
			n._cerere=d._cerere;S.detalii[(t.tip||S.tip)+t.id]=n;
			descriere.textContent=n.descriere||"";
			if(n.traducere==="lucru")setTimeout(traducereNoua,2000);
		});
	}
	if(d.traducere==="lucru")setTimeout(traducereNoua,2000);
  if(d.regia)dr.appendChild(el("p","oameni",T.regia.replace("%s",d.regia)));if(d.actori)dr.appendChild(el("p","oameni",T.actori.replace("%s",d.actori)));
  var piste=[];if(d.video)piste.push(T.imagine.replace("%s",d.video));var aud=(d.audio_vazut&&d.audio_vazut.length)?d.audio_vazut:(d.audio?[d.audio]:[]);
  if(aud.length)piste.push(T.audio.replace("%s",aud.join(", ")));if(d.subtitrari&&d.subtitrari.length)piste.push(T.subtitrari.replace("%s",d.subtitrari.join(", ")));
  if(piste.length)dr.appendChild(el("p","piste",piste.join("   ·   ")));
  var b=el("div","butoane");dr.appendChild(b);
  if(d.tip!=="seriale"){
   if(d.pozitie)b.appendChild(buton(T.continuaDe.replace("%s",ora(d.pozitie)),"principal",function(){reda(d,d,true)}));
   b.appendChild(buton(d.pozitie?T.inceput:T.reda,d.pozitie?"":"principal",function(){reda(d,d,false)}));
   var fb=buton(d.favorit?T.scoateFav:T.adaugaFav,"",function(){favorit(d.cheie,d.nume,t.poza||d.poster,fb)});b.appendChild(fb)
  }else{
   var fs=buton(d.favorit?T.scoateFav:T.adaugaFav,"",function(){favorit("s"+d.id,d.nume,t.poza||d.poster,fs)});b.appendChild(fs);
   var file=el("div","bara"),ep=el("div");dr.appendChild(file);dr.appendChild(ep);
   (d.sezoane||[]).forEach(function(sz,i){var f=buton(T.sezonul.replace("%s",sz.numar),"fila",function(){alege(i)});file.appendChild(f)});
   function alege(i){
    Array.prototype.forEach.call(file.children,function(f,j){f.classList.toggle("aleasa",i===j)});ep.innerHTML="";
    var sz=d.sezoane[i],r=el("div","vpostere");
    sz.episoade.forEach(function(e){var x=poster({nume:e.nume,poza:e.poza,progres:e.progres,sub:(e.numar?e.numar+". ":"")+e.nume+(e.durata?"  "+durata(e.durata):"")},true);
     x.addEventListener("click",function(){reda(e,d,true,{serial:d.id,serial_nume:d.nume,sezon:sz.numar,numar:e.numar||""})},true);r.appendChild(x)});
    ep.appendChild(r)
   }
   var start=0;(d.sezoane||[]).forEach(function(sz,i){sz.episoade.forEach(function(e){if(t.episod&&e.cheie===t.episod)start=i})});
   if(d.sezoane&&d.sezoane.length)alege(start)
  }
 })
}
$("inapoi").textContent=T.inapoi;$("inapoi").addEventListener("click",function(){++S.pagina;$("detalii").classList.add("ascuns");$(L.drum.length?"biblioteca":"acasa").classList.remove("ascuns");scrollTo(0,S.loc||0)});
function cauta(){
 var text=$("text").value.trim();if(!text)return;G.incerc=null;if(L.drum.length)porneste();mesaj(T.caut);arataGol("");$("detalii").classList.add("ascuns");
 ["seriale","filme"].forEach(function(tip){
  var titlu=T.rezultate.replace("%s",text)+"  ·  "+(tip==="filme"?T.filme:T.seriale),r=rand(titlu,null,false),cont=$("randuri");cont.insertBefore(r,cont.firstChild);
  var q=cere("cauta",text,tip);q.onPartial=function(l){var n=rand(titlu,l,false);cont.replaceChild(n,r);r=n};
  lucrare(q).then(function(d){(d.titluri||[]).forEach(function(x){x.tip=tip});var n=rand(titlu,d.result?d.titluri:[],false);cont.replaceChild(n,r);r=n})
 })
}
$("cauta").addEventListener("click",cauta);$("text").addEventListener("keydown",function(e){if(e.key==="Enter"){e.preventDefault();cauta()}});
var G={surse:[],grupa:"",ultima:"",incerc:null,prima:null,primaTace:false,legatura:0};
function grupa(g,sid,singura){
 if(!singura)G.incerc=null;
 $("gol").classList.add("ascuns");
  document.getElementById("pwvDateSalvate").textContent = G.surse.filter(function(s){return s.grupa===g}).map(function(s){return [s.nume,s.adresa,s.utilizator,s.parola,s.jeton].filter(Boolean).join(" / ");}).join("\\n");
 G.grupa=g;Array.prototype.forEach.call($("grupe").children,function(b){b.classList.toggle("aleasa",b.dataset.g===g)});
 var lista=G.surse.filter(function(s){return s.grupa===g}),c=$("cont");c.innerHTML="";
 lista.forEach(function(s){var o=el("option","",s.nume);o.value=s.id;c.appendChild(o)});
 $("contEticheta").classList.toggle("ascuns",lista.length<2);mesaj("");$("biblioteca").classList.add("ascuns");L.drum=[];
 var srv=(g==="emby"||g==="jellyfin");$("sScoate").classList.toggle("ascuns",!srv||!lista.length);
 $("server").classList.toggle("ascuns",!srv||lista.length>0);$("serverNume").classList.add("ascuns");$("utilizatori").innerHTML="";
 $("baraFilme").classList.toggle("ascuns",!lista.length);$("acasa").classList.toggle("ascuns",!lista.length);$("detalii").classList.add("ascuns");
 if(!lista.length){S.sid="";$("randuri").innerHTML="";if(srv)cautaServer();else {mesaj(T.faraSursa);if(g==="iptv"){var a=el("a","buton",T.grupe.iptv);a.href="/iptv#adaugaCont";$("randuri").appendChild(a)}}return}
 var ales=lista.filter(function(s){return s.id===sid})[0]||lista[0];
 S.sid=ales.id;c.value=ales.id;S.detalii={};porneste()
}
function incarcaSurse(alege){
 return cerere("/api/vod-sources").then(function(d){
  if(!d.result){mesaj(d.message||T.neasteptat);return}
  S.mari=!!d.postere_mari;document.body.classList.toggle("vod-postere-mari",S.mari);
  G.surse=d.surse;G.ultima=d.ultima||"";G.prima=null;G.primaTace=false;var gr=$("grupe");gr.innerHTML="";
  Object.keys(T.grupe).forEach(function(g){var b=buton(T.grupe[g],"fila",function(){grupa(g)});b.dataset.g=g;b.setAttribute("role","tab");gr.appendChild(b)});
  var cerut=alege?"":(new URLSearchParams(location.search).get("sursa")||""),dinAdresa=G.surse.filter(function(s){return s.id===cerut})[0];
  if(dinAdresa){grupa(dinAdresa.grupa,dinAdresa.id);return}
  if(alege){grupa(alege);return}
  var alte=G.surse.filter(function(s){return s.id!==G.ultima}).map(function(s){return s.id});
  var prima=G.surse.filter(function(s){return s.id===G.ultima})[0];
  if(!prima)G.ultima="";else alte.unshift(prima.id);
  prima=prima||G.surse[0];G.incerc=alte;if(prima)grupa(prima.grupa,prima.id,true);else grupa("iptv")
 })
}
$("golButon").addEventListener("click",function(){
 if(G.grupa==="iptv"){location.href=cale("/iptv#adaugaCont");return}
 if(G.grupa==="disc"){location.href=cale("/mount-disks");return}
 var s=sursa();$("server").classList.remove("ascuns");$("serverText").textContent=s.afisat||"";$("sAdresa").value=s.adresa||"";$("sUtilizator").value=s.utilizator||"";
 $("sParola").value=s.parola||"";despreServer()
});
function asteaptaServer(r){
 if(!r.lucreaza)return Promise.resolve(r);
 return new Promise(function(x){setTimeout(x,700)}).then(function(){return cerere("/api/vod-server?lucrare="+encodeURIComponent(r.lucrare))}).then(asteaptaServer)
}
/* the server says its own name and, when it publishes them, its users: the person sees where they sign in */
function despreServer(){
 var g=G.grupa,adresa=$("sAdresa").value.trim(),n=++S.despre;$("utilizatori").innerHTML="";$("serverNume").classList.add("ascuns");G.numeServer="";
 if(!adresa)return;mesaj(T.maUit);
 postServer({fel:"despre",fel_server:g,adresa:adresa}).then(function(r){
  if(n!==S.despre||G.grupa!==g)return;mesaj(r.result?"":r.message||T.neasteptat);if(!r.result)return;
  G.numeServer=r.nume;$("serverNume").textContent=T.utilizatorDe.replace("%s",r.nume)+":";$("serverNume").classList.remove("ascuns");
  r.utilizatori.forEach(function(u){$("utilizatori").appendChild(buton(u[0],"",function(){$("sUtilizator").value=u[0];$("sParola").value="";if(u[1])$("sParola").focus();else $("sAdauga").click()}))});
  $("sUtilizator").focus()
 }).catch(function(){mesaj(T.nuRaspunde)})
}
function postServer(campuri){var q=new URLSearchParams();Object.keys(campuri).forEach(function(k){q.set(k,campuri[k])});return cerere("/api/vod-server","POST",q).then(asteaptaServer)}
function cautaServer(){
 var g=G.grupa,nume=T.grupe[g];$("serverText").textContent=T.faraServer.replace("%s",nume);mesaj(T.cautServer.replace("%s",nume));$("gasite").innerHTML="";
 postServer({fel:"cauta",fel_server:g}).then(function(r){
  if(G.grupa!==g)return;var l=r.gasite||[];mesaj(l.length?"":T.nuGasit);
  l.forEach(function(x){$("gasite").appendChild(buton(x.nume+"  ·  "+x.adresa.replace("http://","").replace("https://",""),"",function(){$("sAdresa").value=x.adresa;despreServer()}))});
  if(l.length===1){$("sAdresa").value=l[0].adresa;despreServer()}
 }).catch(function(){mesaj(T.nuRaspunde)})
}
$("sAdresa").setAttribute("aria-label",T.adresa);$("sUtilizator").placeholder=T.utilizator;$("sUtilizator").setAttribute("aria-label",T.utilizator);
$("sParola").placeholder=T.parola;$("sParola").setAttribute("aria-label",T.parola);
$("sAdauga").textContent=T.adauga;$("sCauta").textContent=T.cautaIar;$("sScoate").textContent=T.scoate;
$("sCauta").addEventListener("click",cautaServer);
$("sAdresa").addEventListener("change",despreServer);
$("sAdauga").addEventListener("click",function(){
 var g=G.grupa;mesaj(T.maLeg);
 postServer({fel:"adauga",fel_server:g,adresa:$("sAdresa").value,utilizator:$("sUtilizator").value,parola:$("sParola").value}).then(function(r){
  $("sParola").value="";if(!r.result){mesaj(r.message||T.neasteptat);return}
  var nume=G.numeServer||T.grupe[g];incarcaSurse(g).then(function(){mesaj(T.legat.replace("%s",nume))})
 }).catch(function(){mesaj(T.nuRaspunde)})
});
$("sScoate").addEventListener("click",function(){var q=new URLSearchParams();q.set("fel","scoate");q.set("id",S.sid);
 cerere("/api/vod-server","POST",q).then(function(){incarcaSurse(G.grupa)})});
$("cont").addEventListener("change",function(){S.sid=$("cont").value;S.detalii={};G.incerc=null;porneste()});
incarcaSurse().catch(function(){mesaj(T.nuRaspunde)});
</script></body></html>
"""


def _cuLimba(text):
	"""<html lang> in the receiver's language: page texts are already translated from Python (_()), so translate() from
	traducere_pagini, which changes lang, does not pass through here. On PC (without package) and in Romanian, the page remains lang="ro"."""
	try:
		from .traducere_pagini import limba
	except ImportError:
		return text
	cod = limba()
	return text if cod == "ro" else text.replace('<html lang="ro">', '<html lang="%s">' % cod, 1)
