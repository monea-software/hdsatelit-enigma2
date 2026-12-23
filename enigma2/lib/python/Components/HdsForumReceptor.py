# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsForumReceptor.py: model forum on the receiver (screens in Screens/HdsForumReceptor.py and web
# page /forum-receiver). Client for receiver forum routes (SERVER_FORUM: subject, picture, message) and forum
# token from the testers' server (forum-token, with profile identifier and key from Components/HdsBetaTester.py).
#
# - read(before=None): model subject, at most 20 messages; with the token (only registered beta testers) his messages
#   waiting for the moderator and write rights also come. Without a token (visitor, or token refused) only
#   reading.
# - send(text, cai_poze): the token, each picture in pieces of at most PIECE bytes (base64 in gzip compressed JSON, a "load"
#   of 16 hex digits chosen here), then the message. Requests to the forum have their own pace (_Pace), under the
#   server limit; "too many" from the server are retried after a pause.
# - the token is kept only in memory, until JETON_REZERVA_S before expiration. Without a profile on the tester server, the receiver
#   creates one itself (route `profil`, without a public name: the forum gives it a name until the person chooses one), then requests the
#   token again. Upon sending, while the server does not yet have the newly given agreement (it leaves via queue), the token is requested a
#   few more times, at ASTEPTARE_ACORD_S.
# - descarcaPoza(address): message images, on a thread, in DOSAR_POZE (RAM), with a size limit.
#
# Everything that talks to servers runs on threads (Work); screens and the web page wait for .ready. Technical errors remain in
# the log; the user sees only a short text (textEroare) after requesting something.
#
# Forum address: SERVER_FORUM; for tests, a file in RAM (CALE_SERVER_PROBA) can provide another server, only http://
# to 127.0.0.1 or the local network (same rule as the testers' server).
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import base64
import hashlib
import json
import os
import re
import threading
import time

SERVER_FORUM = "https://stb.hdsatelit.com/forum/api/receptor/"
CALE_SERVER_PROBA = "/tmp/hds-forum-server"
PROTOCOL = 1

BUCATA = 160 * 1024
BUCATI_MAX = 25
POZA_MAX = BUCATA * BUCATI_MAX
POZE_MAX = 4
TEXT_MIN = 2
TEXT_MAX = 20000
MESAJE_PE_PAGINA = 20
JETON_REZERVA_S = 120
TIMP_CERERE_S = 30
REINCERCARI = 4
PAUZA_PREA_MULTE_S = 10
ASTEPTARE_ACORD_S = 20
INCERCARI_ACORD = 6

# pace of requests to the forum: the server receives at most 30 per minute from one address, with a burst of 15
RITM_PE_SECUNDA = 0.45
RITM_RAFALA = 10

DOSAR_POZE = "/tmp/hds-forum-poze"
POZA_DESCARCATA_MAX = 6 * 1024 * 1024
POZE_DOSAR_MAX = 24 * 1024 * 1024

_HEX16 = re.compile(r"\A[0-9a-f]{16}\Z")


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon display."""
	return text


# "Translated from ..." as a whole phrase in the source language (the language name is declined differently in each language); the same on the
# receiver and on the web
TRADUS_DIN = {
	"ro": N_("Tradus din română"), "en": N_("Tradus din engleză"), "de": N_("Tradus din germană"),
	"fr": N_("Tradus din franceză"), "es": N_("Tradus din spaniolă"), "it": N_("Tradus din italiană"),
	"hu": N_("Tradus din maghiară"), "cs": N_("Tradus din cehă"), "pl": N_("Tradus din poloneză"),
	"pt": N_("Tradus din portugheză"), "nl": N_("Tradus din neerlandeză"), "ru": N_("Tradus din rusă"),
	"tr": N_("Tradus din turcă"), "uk": N_("Tradus din ucraineană"),
	"sr": N_("Tradus din sârbă"), "hr": N_("Tradus din croată"), "sk": N_("Tradus din slovacă"),
	"bg": N_("Tradus din bulgară"), "el": N_("Tradus din greacă"), "ar": N_("Tradus din arabă"),
}


def textTradus(limba):
	""""Translated from English" for the source language of a translated message; a language without a phrase: "Automatically translated"; without language:
	""."""
	limba = limba.strip().lower()[:8] if isinstance(limba, str) else ""
	if not re.match(r"\A[a-z]{2,3}\Z", limba):
		return ""
	return _t(TRADUS_DIN.get(limba, N_("Tradus automat")))


# A message waiting for approval comes with pictures without an address (the forum does not show them to anyone yet): the author sees the phrase in
# their place, so they know they have been sent.
TEXT_POZE_ASCUNSE = N_("Pozele se văd după aprobare.")


def pozeAscunse(mesaj):
	"""The message has pictures that the forum does not show yet (no address)."""
	poze = mesaj.get("poze") if isinstance(mesaj, dict) else None
	return isinstance(poze, list) and any(isinstance(p, dict) and not p.get("adresa") for p in poze)


def textCuPozeAscunse(text, mesaj):
	"""Message text, with the hidden picture phrase on a new line when applicable."""
	if not pozeAscunse(mesaj):
		return text
	return (text + "\n" if text else "") + _t(TEXT_POZE_ASCUNSE)


def _t(text):
	"""Translation enigma2, or the text itself (PC tests)."""
	if not text:
		return text or ""
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsForumReceptor] %s" % text)


def _beta():
	from Components import HdsBetaTester
	return HdsBetaTester


# ------------------------------------------------------------------ human-readable texts

ERORI = {
	"cont": N_("Verifică numele și parola contului HD Satelit, apoi încearcă din nou."),
	"cont_expirat": N_("Contul a fost deconectat. Conectează-l din nou sau alege Nu la scrierea cu contul tău."),
	"jeton": N_("Legătura cu forumul a expirat. Încearcă din nou."),
	"fara_acord": N_("Serverul nu are încă acordul tău. Mai încearcă peste câteva minute."),
	"cheie": N_("Cheia profilului nu corespunde înscrierii. Poate lipsi din copia setărilor. Poți reface înscrierea; mesajele tale sunt păstrate."),
	"nume_luat": N_("Numele e deja folosit. Alege altul."),
	"nume": N_("Numele public are 2-40 de semne: litere, cifre, spațiu, punct, liniuță."),
	"neinscris": N_("Ca să scrii pe forum, devino beta tester."),
	"blocat": N_("Nu mai poți scrie pe forum de pe acest receptor."),
	"inchis": N_("Subiectul e închis: nu se mai pot scrie mesaje."),
	"prea_multe": N_("Prea multe mesaje într-un timp scurt. Mai încearcă peste câteva minute."),
	"text": N_("Mesajul e gol sau prea lung."),
	"model": N_("Forumul nu are încă un subiect pentru acest receptor."),
	"subiect": N_("Forumul nu are încă un subiect pentru acest receptor."),
	"poza": N_("O poză nu a putut fi urcată: trebuie să fie JPG sau PNG, de cel mult 4 MB."),
	"poze": N_("Un mesaj poate avea cel mult 4 poze."),
	"fara_internet": N_("Receptorul nu ajunge la forum. Verifică legătura la internet."),
	"server": N_("Forumul nu răspunde acum. Încearcă mai târziu."),
}


def textEroare(cod):
	"""Short text for the user of an error code (from servers or the client)."""
	if cod == "disc":
		return _t(_beta().CHEIE_DISC)
	return _t(ERORI.get(cod) or ERORI["server"])


# ------------------------------------------------------------------ the addresses

def serverValid(adresa):
	return _beta().serverValid(adresa)


def adresaForum():
	"""SERVER_FORUM, or the test server from CALE_SERVER_PROBA (only http:// to 127.0.0.1 or the local network)."""
	try:
		with open(CALE_SERVER_PROBA, "rb") as f:
			proba = f.read(256).decode("utf-8", "replace").strip()
	except (OSError, IOError):
		proba = ""
	if proba.startswith("http://") and serverValid(proba):
		return proba if proba.endswith("/") else proba + "/"
	return SERVER_FORUM


def _origine(adresa):
	m = re.match(r"\A(https?://[^/?#]+)", adresa or "")
	return m.group(1) if m else ""


def adresaPoza(adresa, forum=None):
	"""Absolute address of a picture from the `subiect` response, only from the same server as the forum; otherwise ""."""
	adresa = (adresa or "").strip()
	origine = _origine(forum or adresaForum())
	if not origine or not adresa or any(c in adresa for c in "\r\n\t <>\"'\\"):
		return ""
	if adresa.startswith("/") and not adresa.startswith("//"):
		return origine + adresa
	if _origine(adresa) == origine:
		return adresa
	return ""


def limbaForum(limba=None):
	"""Receiver language in forum format: two lowercase letters ('ro_RO' -> 'ro')."""
	if limba is None:
		limba = _beta().limba()
	m = re.match(r"\A([A-Za-z]{2})", limba or "")
	return m.group(1).lower() if m else "ro"


# ------------------------------------------------------------------ requests

class EroareForum(Exception):
	def __init__(self, cod, text=""):
		Exception.__init__(self, cod)
		self.cod = cod
		self.text = text   # text for the user when it is other than ERRORS[code] (receiver clock, from HdsCeasHttps)


def _faraInternet(e):
	"""EroareForum for a failed request: if the receiver clock is to blame (the certificate seems invalid after a flash),
	the text of HdsCeasHttps; otherwise the usual text of fara_internet."""
	try:
		from Components import HdsCeasHttps
		text = HdsCeasHttps.mesaj(e) or ""
	except Exception:
		text = ""
	return EroareForum("fara_internet", text)


def _posteaza(url, corp, timp=TIMP_CERERE_S):
	"""POST gzip compressed JSON (like the tester server) -> (HTTP code, dict). A network error -> EroareForum."""
	B = _beta()
	_brut, gz = B.comprima(corp)
	try:
		cod, octeti = B._posteazaHttp(url, gz, timp)
	except Exception as e:
		_jurnal("cererea %s: %s" % (url.rsplit("/", 1)[-1] or url, B._mesajEroare(e)))
		raise _faraInternet(e)
	return cod, B._json(octeti)


def codDinRaspuns(cod, raspuns):
	"""Error code of a response that is not 2xx: `eroare` from JSON, otherwise by HTTP code (nginx gives HTML at 413/429)."""
	eroare = raspuns.get("eroare") if isinstance(raspuns, dict) else None
	if isinstance(eroare, str) and re.match(r"\A[a-z_]{1,32}\Z", eroare):
		return eroare
	if cod == 429:
		return "prea_multe"
	if cod == 413:
		return "poza"
	return "server"


class _Ritm(object):
	"""Pace of requests to the forum (a bucket that empties with `pe_secunda`): at most `rafala` at once,
	then wait. Runs only on threads."""

	def __init__(self, pe_secunda=RITM_PE_SECUNDA, rafala=RITM_RAFALA, ceas=None, doarme=None):
		self.pe_secunda = pe_secunda
		self.rafala = rafala
		self.ceas = ceas or time.monotonic
		self.doarme = doarme or time.sleep
		self.nivel = 0.0
		self.ultim = None
		self.lacat = threading.Lock()

	def asteapta(self):
		with self.lacat:
			acum = self.ceas()
			if self.ultim is not None:
				self.nivel = max(0.0, self.nivel - (acum - self.ultim) * self.pe_secunda)
			self.ultim = acum
			pauza = 0.0
			if self.nivel + 1 > self.rafala:
				pauza = (self.nivel + 1 - self.rafala) / self.pe_secunda
			self.nivel += 1
		if pauza > 0:
			self.doarme(pauza)


_ritm = _Ritm()


def cereForum(ruta, corp, forum=None, ritm=None, doarme=None):
	"""A request to the forum, with pace and retry on 'too many' -> response (dict) or EroareForum."""
	forum = forum or adresaForum()
	ritm = ritm or _ritm
	doarme = doarme or time.sleep
	for incercare in range(REINCERCARI):
		ritm.asteapta()
		cod, raspuns = _posteaza(forum + ruta, corp)
		if 200 <= cod < 300 and raspuns.get("ok") is True:
			return raspuns
		eroare = codDinRaspuns(cod, raspuns)
		if eroare == "prea_multe" and incercare + 1 < REINCERCARI:
			_jurnal("%s: prea multe cereri, astept" % ruta)
			doarme(PAUZA_PREA_MULTE_S * (incercare + 1))
			continue
		_jurnal("%s: %s %s" % (ruta, cod, eroare))
		raise EroareForum(eroare)
	raise EroareForum("prea_multe")


# ------------------------------------------------------------------ token

_jeton = {"jeton": "", "id": "", "expira": 0.0, "nume": "", "cont": None}
_lacat_jeton = threading.Lock()
_profil_refuzat = None
INTREBARE_REINSCRIERE = N_("Refaci înscrierea cu un profil nou? Mesajele scrise și cele netrimise sunt păstrate. Va trebui să alegi din nou numele public și să legi contul de forum, dacă îl foloseai.")


def _golesteJetonul():
	"""Caller holds _lacat_jeton."""
	_jeton.update({"jeton": "", "id": "", "expira": 0.0, "nume": "", "cont": None})


def uitaJetonul():
	"""The token (and the name known with it) is forgotten: the next request takes a new one, with the current name
	(after a public name change, and from Public Appearance)."""
	with _lacat_jeton:
		_golesteJetonul()


def verificaProfil(identificator, cod, raspuns):
	"""Discard stale forum identity after a portal change, even if the display name is identical."""
	with _lacat_jeton:
		if _jeton["id"] != identificator:
			return
		if cod == 403 and raspuns.get("eroare") == "fara_acord":
			_golesteJetonul()
		elif 200 <= cod < 300 and raspuns.get("ok") is True:
			if "legat" in raspuns:
				cont = raspuns.get("cont") if raspuns["legat"] is True else None
				if cont != _jeton["cont"]:
					_golesteJetonul()
			elif "profil" in raspuns:
				profil = raspuns["profil"] or {}
				if not isinstance(profil, dict):
					return
				cont = profil.get("cont")
				if cont != _jeton["cont"] or (cont or profil.get("nume_public") or "") != _jeton["nume"]:
					_golesteJetonul()


def _context():
	"""Capture config on main; defer all disk access to the worker."""
	B = _beta()
	b = B.initConfig()
	inscris = B.inscris(b)
	return {"inscris": inscris, "id": b.id.value if inscris else "", "profil": B.contextProfil(b),
		"limba": limbaForum(), "model": B._modelTinut()[0]}


def _identitateProfil(ctx):
	p = ctx.get("profil") or {}
	return ctx.get("id"), p.get("generatie"), p.get("revizie")


def profilDeRefacut():
	"""Only a refusal received for the current registration allows re-registration."""
	ctx = _context()
	with _lacat_jeton:
		return bool(ctx["inscris"] and _profil_refuzat == _identitateProfil(ctx))


def reinscrieProfil():
	global _profil_refuzat
	if not profilDeRefacut():
		return False, textEroare("neinscris")
	ok, text = _beta().reinscrieProfil()
	if ok:
		uitaJetonul()
		with _lacat_jeton:
			_profil_refuzat = None
	return ok, text


def reinscrieProfilFundal(gata=None):
	"""Capture and finalization on the UI, archiving and settings on the worker only."""
	def dupa(l):
		global _profil_refuzat
		if l.reusit:
			uitaJetonul()
			with _lacat_jeton:
				_profil_refuzat = None
		if gata is not None:
			gata(l)
	if not profilDeRefacut():
		from types import SimpleNamespace
		l = SimpleNamespace(gata=True, reusit=False, mesaj=textEroare("neinscris"), cod="", rezultat=None)
		if gata is not None:
			gata(l)
		return l
	return _beta().reinscrieProfilFundal(gata=dupa)


def _actual(ctx):
	"""Reject work captured before deletion or a changed consent."""
	B = _beta()
	p = ctx.get("profil")
	if p is not None and (p["generatie"] != B._GENERATIE or p["revizie"] != B._REVIZIE_ACORD):
		raise EroareForum("neinscris")


def _cerereTesteri(ctx, ruta, cu_amprenta=False, **campuri):
	"""Use the shared deletion/consent/profile lane, on this worker only."""
	B = _beta()
	_actual(ctx)
	c = B.cerereProfilContext(ctx["profil"], ruta, **campuri)
	c.fara_amprenta = not cu_amprenta
	c.run()
	_actual(ctx)
	if c.eroare_profil:
		raise EroareForum(c.eroare_profil)
	if c.eroare:
		raise EroareForum("fara_internet")
	return c.cod, c.raspuns


def _model(ctx):
	if not ctx.get("model"):
		ctx["model"] = _beta().modelSiPaza()[0]
	if not ctx["model"]:
		raise EroareForum("model")
	return ctx["model"]


def _faProfil(ctx):
	"""The receiver profile at the testers server (`profile` route), without public name and without e-mail."""
	cod, raspuns = _cerereTesteri(ctx, "profil", nume_public=None, email=None)
	if not (200 <= cod < 300):
		eroare = codDinRaspuns(cod, raspuns)
		_jurnal("profil: %s %s" % (cod, eroare))
		if eroare == "cheie":
			_marcheazaProfilRefuzat(ctx)
		raise EroareForum(eroare)


def _marcheazaProfilRefuzat(ctx):
	global _profil_refuzat
	with _lacat_jeton:
		_actual(ctx)
		_profil_refuzat = _identitateProfil(ctx)


def jeton(ctx, nou=False, acum=None, doarme=None):
	"""Forum token (on a thread): from memory, or requested from the tester server (forum-token) -> token or EroareForum
	(fara_acord, key, prea_multe, ...). Without a profile, it creates one itself and requests again. With
	ctx["asteapta_acord"], at fara_acord it tries INCERCARI_ACORD more times (the newly given agreement is still in the queue)."""
	global _profil_refuzat
	if not ctx.get("inscris"):
		raise EroareForum("neinscris")
	_actual(ctx)
	doarme = doarme or time.sleep
	acum_ = time.monotonic() if acum is None else acum
	p = ctx["profil"]
	identitate = (p["server"], p["generatie"], p["revizie"])
	with _lacat_jeton:
		_actual(ctx)
		if not nou and _jeton["jeton"] and _jeton["id"] == ctx["id"] and \
				_jeton.get("identitate") == identitate and acum_ < _jeton["expira"] - JETON_REZERVA_S:
			return _jeton["jeton"]
	profil_facut = False
	asteptari = 0
	cu_amprenta = False
	while True:
		cod, raspuns = _cerereTesteri(ctx, "forum-jeton", cu_amprenta=cu_amprenta)
		if 200 <= cod < 300 and raspuns.get("ok") is True and isinstance(raspuns.get("jeton"), str):
			break
		eroare = codDinRaspuns(cod, raspuns)
		_jurnal("forum-jeton: %s %s" % (cod, eroare))
		if eroare == "cheie" and not cu_amprenta:
			# TAM1112A: profile key lost on a reinstallation; server replaces it if receiver fingerprint matches
			cu_amprenta = True
			continue
		if eroare == "cheie":
			_marcheazaProfilRefuzat(ctx)
		if eroare == "fara_profil" and not profil_facut:
			_faProfil(ctx)
			profil_facut = True
			continue
		if eroare == "fara_acord" and ctx.get("asteapta_acord") and asteptari < INCERCARI_ACORD:
			asteptari += 1
			doarme(ASTEPTARE_ACORD_S)
			continue
		raise EroareForum(eroare)
	if acum is None:
		acum_ = time.monotonic()
	try:
		expira_s = max(60, min(24 * 3600, int(raspuns.get("expira_s") or 3600)))
	except (TypeError, ValueError):
		expira_s = 3600
	nume = raspuns.get("nume") if isinstance(raspuns.get("nume"), str) else ""
	cont = raspuns.get("cont") if isinstance(raspuns.get("cont"), str) else None
	with _lacat_jeton:
		_actual(ctx)
		if _profil_refuzat == _identitateProfil(ctx):
			_profil_refuzat = None
		_jeton.update({"jeton": raspuns["jeton"][:4096], "id": ctx["id"], "expira": acum_ + expira_s,
			"cont": cont, "identitate": identitate})
		_jeton["nume"] = nume[:80]
		return _jeton["jeton"]


def _tineNumeleForumului(raspuns, ctx, jeton_folosit):
	"""A late topic reply must not restore a name from a previous token."""
	nume = raspuns.get("nume") if isinstance(raspuns, dict) else None
	if isinstance(nume, str) and nume.strip():
		with _lacat_jeton:
			_actual(ctx)
			if jeton_folosit == _jeton["jeton"]:
				_jeton["nume"] = nume.strip()[:80]


# ------------------------------------------------------------------ tasks (threads)

class Lucrare(threading.Thread):
	"""A work with the forum on a thread: .ready, .success, .message (text for the user on failure), .result, .code (error
	code, "" on success), .step (what it is doing now, for the screen), .cod_jeton (why the token failed on read, or "")."""

	def __init__(self, functie, nume="hds-forum"):
		threading.Thread.__init__(self, name=nume)
		self.daemon = True
		self._functie = functie
		self.gata = False
		self.reusit = False
		self.mesaj = ""
		self.rezultat = None
		self.cod = ""
		self.pas = ""
		self.cod_jeton = ""

	def run(self):
		try:
			self.rezultat = self._functie(self)
			self.reusit = True
		except EroareForum as e:
			self.cod = e.cod
			self.mesaj = e.text or textEroare(e.cod)
		except Exception as e:
			_jurnal("%s: %s: %s" % (self.name, type(e).__name__, e))
			self.cod = "server"
			self.mesaj = textEroare("server")
		self._functie = None
		self.gata = True


def _porneste(functie, nume, porneste=True):
	l = Lucrare(functie, nume)
	if porneste:
		l.start()
	return l


def _forum(ctx):
	"""Resolve the test address on the worker and reuse it for this operation."""
	if "forum" not in ctx:
		ctx["forum"] = adresaForum()
	return ctx["forum"]


def _cuCont(ctx,corp):
	from Components import HdsForumCont as C
	try: corp.update(C.campuri(ctx))
	except ValueError: raise EroareForum('cont_expirat') from None
	return corp


def contStare():
	from Components import HdsForumCont as C
	ctx=_context()
	row=C.citeste(ctx['id'])
	return {'activ':row['activ'],'nume':row['nume'],'conectat':bool(row['jeton'])}


def contComanda(ce,nume='',parola='',activ=False,porneste=True):
	from Components import HdsForumCont as C
	ctx=_context()
	def lucru(l):
		try:
			_actual(ctx)
			if not ctx.get('inscris'): raise EroareForum('neinscris')
			cere=lambda route,body:cereForum(route,body,_forum(ctx))
			if ce=='conecteaza': return C.conecteaza(ctx,nume,parola,C.posteazaWww,cere,jeton,_actual)
			if ce=='deconecteaza': return C.deconecteaza(ctx,cere,jeton,_actual)
			if ce=='activeaza': return C.activeaza(ctx,activ,_actual)
			raise EroareForum('cont')
		except ValueError as error:
			code=str(error)
			raise EroareForum(code if code in ERORI or code=='disc' else 'server') from None
		except EroareForum:
			raise
		except Exception:
			raise EroareForum('server') from None
	return _porneste(lucru,'hds-forum-cont',porneste)


def _citeste(lucrare, ctx, inainte):
	_forum(ctx)
	model = _model(ctx)
	corp = {"v": PROTOCOL, "model": model, "limba": ctx["limba"]}
	if inainte is not None:
		corp["inainte"] = int(inainte)
	if ctx.get("inscris"):
		try:
			corp["jeton"] = jeton(ctx)
		except EroareForum as e:
			lucrare.cod_jeton = e.cod
		_cuCont(ctx,corp)
	try:
		r = cereForum("subiect", corp, ctx["forum"])
	except EroareForum as e:
		if e.cod != "jeton" or "jeton" not in corp:
			raise
		# remembered token is no longer good: a new one, once
		uitaJetonul()
		corp["jeton"] = jeton(ctx, nou=True)
		r = cereForum("subiect", corp, ctx["forum"])
	if "jeton" in corp:
		_actual(ctx)
		_tineNumeleForumului(r, ctx, corp["jeton"])
	return r


def citeste(inainte=None, porneste=True):
	"""Model subject -> Work; .result = `subiect` response ({subject, messages, mai_vechi, poti_scrie, name}).
	before: the message number from which the oldest ones are read."""
	ctx = _context()
	return _porneste(lambda l: _citeste(l, ctx, inainte), "hds-forum-citeste", porneste)


# ------------------------------------------------------------------ new messages (forum row badge) The highest
# message number seen in the forum screen or its page, per topic, in a small file next to the tester status. The tester
# menu and /beta-tester page show how many messages have arrived since then. The first calculation (or another topic,
# by another model) keeps what is now as seen: a new tester doesn't see the whole topic as new.

FISIER_VAZUT = "forum-vazut.json"
VERIFICARE_WEB_S = 300
_noi = {"n": 0, "cand": None, "lucreaza": False}


def ngettext(unu, multe, n):
	"""Translated plural (Components.HdsPlural: Form, whose % also works without a number in the form for 1)."""
	try:
		from Components.HdsPlural import ngettext as plural
	except ImportError:
		return unu if n == 1 else multe
	return plural(unu, multe, n)


def textMesajeNoi(n):
	"""Forum row badge: "" with no new messages."""
	if not isinstance(n, int) or n <= 0:
		return ""
	return ngettext("un mesaj nou", "%d mesaje noi", n) % n


def _caleVazut():
	return os.path.join(_beta().DOSAR, FISIER_VAZUT)


def _subiectSiUltimul(rezultat):
	"""(subject number, highest message number) from a read; (None, None) without them."""
	r = rezultat if isinstance(rezultat, dict) else {}
	s = r.get("subiect") if isinstance(r.get("subiect"), dict) else {}
	subiect = s.get("nr")
	numere = [m.get("nr") for m in (r.get("mesaje") if isinstance(r.get("mesaje"), list) else [])
		if isinstance(m, dict) and isinstance(m.get("nr"), int) and not isinstance(m.get("nr"), bool)]
	if not isinstance(subiect, int) or isinstance(subiect, bool) or not numere:
		return None, None
	return subiect, max(numere)


def _citesteVazut():
	try:
		with open(_caleVazut(), "r") as f:
			d = json.load(f)
	except (IOError, OSError, ValueError):
		return {}
	return d if isinstance(d, dict) else {}


def _scrieVazut(subiect, nr):
	cale = _caleVazut()
	try:
		if not os.path.isdir(os.path.dirname(cale)):
			os.makedirs(os.path.dirname(cale))
		with open(cale + ".nou", "w") as f:
			json.dump({"subiect": subiect, "nr": nr}, f)
		os.replace(cale + ".nou", cale)
	except (IOError, OSError) as e:
		_jurnal("mesajele vazute: %s" % e)


def tineVazut(rezultat):
	"""After reading the latest messages in the forum screen or its page: everything there is seen."""
	subiect, nr = _subiectSiUltimul(rezultat)
	if subiect is None:
		return
	d = _citesteVazut()
	if d.get("subiect") != subiect or not isinstance(d.get("nr"), int) or d["nr"] < nr:
		_scrieVazut(subiect, nr)
	_noi["n"] = 0
	_noi["cand"] = time.monotonic()


def mesajeNoi(rezultat):
	"""How many messages from the read are after the last seen; keeps the number for the web page (mesajeNoiCunoscute)."""
	subiect, nr = _subiectSiUltimul(rezultat)
	if subiect is None:
		return 0
	d = _citesteVazut()
	vazut = d.get("nr")
	if d.get("subiect") != subiect or not isinstance(vazut, int) or isinstance(vazut, bool):
		_scrieVazut(subiect, nr)
		n = 0
	else:
		n = sum(1 for m in rezultat.get("mesaje") or []
			if isinstance(m, dict) and isinstance(m.get("nr"), int) and m["nr"] > vazut)
	_noi["n"] = n
	_noi["cand"] = time.monotonic()
	return n


def mesajeNoiCunoscute():
	"""Last found number (tester menu or verificaMesajeNoi), without request to the forum."""
	return _noi["n"]


def verificaMesajeNoi(dupa_s=VERIFICARE_WEB_S):
	"""For the /beta-tester page, which does not wait for the forum: a read on a thread, at most one every dupa_s seconds; the
	number then comes in mesajeNoiCunoscute(). -> True if one started now."""
	if _noi["lucreaza"] or (_noi["cand"] is not None and time.monotonic() - _noi["cand"] < dupa_s):
		return False
	_noi["lucreaza"] = True
	_noi["cand"] = time.monotonic()
	ctx = _context()

	def lucru():
		try:
			l = _porneste(lambda task: _citeste(task, ctx, None), "hds-forum-citeste", False)
			l.run()
			if l.reusit:
				with _beta()._LACAT:
					_actual(ctx)
					mesajeNoi(l.rezultat)
		except Exception as e:
			_jurnal("mesajele noi: %s" % e)
		finally:
			_noi["lucreaza"] = False
	t = threading.Thread(target=lucru, name="hds-forum-noi")
	t.daemon = True
	t.start()
	return True


def cereJetonul(porneste=True):
	"""The token, prepared while the person writes (and the profile, if missing) -> Job; .result = {name, account}."""
	ctx = _context()
	ctx["asteapta_acord"] = True

	def lucru(_l):
		jeton(ctx)
		with _lacat_jeton:
			_actual(ctx)
			return {"nume": _jeton["nume"], "cont": _jeton["cont"]}
	return _porneste(lucru, "hds-forum-jeton", porneste)


def textValid(text):
	text = curataText(text)
	return TEXT_MIN <= len(text) <= TEXT_MAX


def curataText(text):
	"""Text written by person: no control characters (except newline and tab), no trailing/leading spaces."""
	text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
	return "".join(c for c in text if c >= " " or c in "\n\t").strip()


def _bucati(octeti):
	return [octeti[i:i + BUCATA] for i in range(0, len(octeti), BUCATA)] or [b""]


def _urcaPoza(ctx, cale_poza, ritm=None):
	"""A picture in chunks -> forum attachment id."""
	try:
		with open(cale_poza, "rb") as f:
			octeti = f.read(POZA_MAX + 1)
	except (OSError, IOError) as e:
		_jurnal("poza %s: %s" % (cale_poza, e))
		raise EroareForum("poza")
	if not octeti or len(octeti) > POZA_MAX or not (octeti[:3] == b"\xff\xd8\xff" or octeti[:8] == b"\x89PNG\r\n\x1a\n"):
		raise EroareForum("poza")
	bucati = _bucati(octeti)
	incarcare = os.urandom(8).hex()
	poza = None
	for i, bucata in enumerate(bucati):
		corp = {"v": PROTOCOL, "jeton": jeton(ctx), "incarcare": incarcare, "bucata": i, "bucati": len(bucati),
			"date": base64.b64encode(bucata).decode("ascii")}
		_cuCont(ctx,corp)
		try:
			r = cereForum("poza", corp, ctx["forum"], ritm)
		except EroareForum as e:
			if e.cod != "jeton":
				raise
			uitaJetonul()
			corp["jeton"] = jeton(ctx, nou=True)
			r = cereForum("poza", corp, ctx["forum"], ritm)
		poza = r.get("poza")
	if poza is None or isinstance(poza, bool):
		_jurnal("poza: ultima bucata fara id")
		raise EroareForum("poza")
	return poza


def _trimite(lucrare, ctx, text, cai_poze, ritm=None):
	_forum(ctx)
	text = curataText(text)
	if not (TEXT_MIN <= len(text) <= TEXT_MAX):
		raise EroareForum("text")
	cai_poze = list(cai_poze or [])
	if len(cai_poze) > POZE_MAX:
		raise EroareForum("poze")
	model = _model(ctx)
	jeton(ctx)
	ids = []
	for k, c in enumerate(cai_poze):
		lucrare.pas = _t("Se urcă poza %(k)d din %(n)d...") % {"k": k + 1, "n": len(cai_poze)}
		ids.append(_urcaPoza(ctx, c, ritm))
	lucrare.pas = _t("Se trimite mesajul...")
	corp = {"v": PROTOCOL, "jeton": jeton(ctx), "model": model, "limba": ctx["limba"], "text": text, "poze": ids}
	_cuCont(ctx,corp)
	try:
		r = cereForum("mesaj", corp, ctx["forum"], ritm)
	except EroareForum as e:
		if e.cod != "jeton":
			raise
		uitaJetonul()
		corp["jeton"] = jeton(ctx, nou=True)
		r = cereForum("mesaj", corp, ctx["forum"], ritm)
	m = r.get("mesaj") if isinstance(r.get("mesaj"), dict) else {}
	return {"nr": m.get("nr"), "stare": m.get("stare") or "aprobat"}


def trimite(text, cai_poze, porneste=True, ritm=None):
	"""New message -> Job (token, picture chunks, message); .result = {nr, status}; status "waiting" = at
	moderator (seen only by the receiver who wrote it)."""
	ctx = _context()
	ctx["asteapta_acord"] = True
	return _porneste(lambda l: _trimite(l, ctx, text, cai_poze, ritm), "hds-forum-trimite", porneste)


def _schimbaNume(ctx, nume):
	if not ctx.get("inscris"):
		raise EroareForum("neinscris")
	cod, raspuns = _cerereTesteri(ctx, "profil", cu_amprenta=True, nume_public=nume)
	if not (200 <= cod < 300):
		eroare = codDinRaspuns(cod, raspuns)
		_jurnal("profil: %s %s" % (cod, eroare))
		raise EroareForum(eroare)
	uitaJetonul()
	with _lacat_jeton:
		_actual(ctx)
		_jeton["nume"] = nume
	# a new token and a subject read: the forum learns the new name on the spot (and for old messages)
	try:
		corp = {"v": PROTOCOL, "model": _model(ctx), "limba": ctx["limba"], "jeton": jeton(ctx, nou=True)}
		_tineNumeleForumului(cereForum("subiect", corp, _forum(ctx)), ctx, corp["jeton"])
	except EroareForum as e:
		_jurnal("numele nou la forum: %s" % e.cod)
	with _lacat_jeton:
		_actual(ctx)
		return {"nume": _jeton["nume"] or nume}


def schimbaNume(nume, porneste=True):
	"""New public name (testers server `profile` route) -> Job; .result = {"nume": new name}. After success: new
	token and a subject read, so the forum shows the new name on the spot. Inappropriate name: Job finished
	with .code = "nume", without request."""
	B = _beta()
	nume = B.textNume(nume, B.NUME_PUBLIC_MAX + 1)
	if not B.numePublicValid(nume):
		l = Lucrare(lambda _l: None, "hds-forum-nume")
		l.cod = "nume"
		l.mesaj = textEroare("nume")
		l.gata = True
		return l
	ctx = _context()
	return _porneste(lambda _l: _schimbaNume(ctx, nume), "hds-forum-nume", porneste)


def poateScrie():
	"""Beta tester registered (posting on the forum)."""
	try:
		return _beta().inscris()
	except Exception:
		return False


def numePublic():
	"""The name the person appears with on the forum: the one known from the token or the forum (and the name given by the forum when the
	person hasn't chosen one), otherwise the public name kept in settings; "" when not yet known."""
	with _lacat_jeton:
		if _jeton["nume"] or _jeton["jeton"]:
			return _jeton["nume"]
	try:
		return _beta().initConfig().public.value or ""
	except Exception:
		return ""


# ------------------------------------------------------------------ time and pictures

def oraLocala(cand, acum=None):
	"""'AAAA-LL-ZZTHH:MMZ' (UTC) -> 'today, HH:MM' / 'yesterday, HH:MM' / 'DD.MM.YYYY, HH:MM' in receiver time."""
	m = re.match(r"\A(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})", cand or "")
	if not m:
		return ""
	import calendar
	try:
		s = calendar.timegm((int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), 0,
			0, 0, 0))
	except (ValueError, OverflowError):
		return ""
	t = time.localtime(s)
	n = time.localtime(time.time() if acum is None else acum)
	ora = time.strftime("%H:%M", t)
	if (t.tm_year, t.tm_yday) == (n.tm_year, n.tm_yday):
		return _t("azi, %s") % ora
	ieri = time.localtime(time.mktime(n) - 24 * 3600)
	if (t.tm_year, t.tm_yday) == (ieri.tm_year, ieri.tm_yday):
		return _t("ieri, %s") % ora
	return "%s, %s" % (time.strftime("%d.%m.%Y", t), ora)


def _caleLocala(adresa):
	ext = ".png" if adresa.lower().split("?")[0].endswith(".png") else ".jpg"
	return os.path.join(DOSAR_POZE, hashlib.sha1(adresa.encode("utf-8")).hexdigest()[:24] + ext)


def _citesteHttp(url, maxim):
	from urllib.request import Request, urlopen
	r = urlopen(Request(url, headers={"User-Agent": "hdsatelit-receptor/1", "Accept": "image/*"}), timeout=TIMP_CERERE_S)
	try:
		return r.getcode(), r.read(maxim + 1)
	finally:
		r.close()


def _faLoc(limita=POZE_DOSAR_MAX):
	"""Oldest downloaded pictures are deleted until the folder falls below the limit."""
	try:
		f = []
		for n in os.listdir(DOSAR_POZE):
			c = os.path.join(DOSAR_POZE, n)
			s = os.stat(c)
			f.append((s.st_mtime, c, s.st_size))
	except OSError:
		return
	f.sort()
	total = sum(x[2] for x in f)
	while f and total > limita:
		_mt, c, m = f.pop(0)
		try:
			os.remove(c)
		except OSError:
			pass
		total -= m


def _descarca(adresa, citeste=None):
	c = _caleLocala(adresa)
	if os.path.isfile(c):
		return c
	cod, octeti = (citeste or _citesteHttp)(adresa, POZA_DESCARCATA_MAX)
	if cod != 200 or len(octeti) > POZA_DESCARCATA_MAX or not (octeti[:3] == b"\xff\xd8\xff" or
			octeti[:8] == b"\x89PNG\r\n\x1a\n"):
		_jurnal("poza descarcata: %s, %d octeti" % (cod, len(octeti or b"")))
		raise EroareForum("server")
	try:
		os.makedirs(DOSAR_POZE, exist_ok=True)
		_faLoc(POZE_DOSAR_MAX - len(octeti))
		nou = c + ".nou"
		with open(nou, "wb") as f:
			f.write(octeti)
		os.replace(nou, c)
	except (OSError, IOError) as e:
		_jurnal("poza descarcata: %s" % e)
		raise EroareForum("server")
	return c


def descarcaPoza(adresa, porneste=True, citeste=None):
	"""Picture of a message (address from `subiect` response) on a thread -> Work; .result = local path."""
	forum = adresaForum()

	def lucru(_l):
		url = adresaPoza(adresa, forum)
		if not url:
			raise EroareForum("server")
		try:
			return _descarca(url, citeste)
		except EroareForum:
			raise
		except Exception as e:
			_jurnal("poza descarcata: %s" % e)
			raise _faraInternet(e)
	return _porneste(lucru, "hds-forum-poza", porneste)


def golestePozele():
	"""Downloaded pictures are deleted (on closing the forum)."""
	try:
		for n in os.listdir(DOSAR_POZE):
			try:
				os.remove(os.path.join(DOSAR_POZE, n))
			except OSError:
				pass
	except OSError:
		pass
