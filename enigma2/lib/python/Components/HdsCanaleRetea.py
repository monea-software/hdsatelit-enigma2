# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCanaleRetea.py (WIN3012A, 30.12.2026): HD Satelit on a computer (Windows, Linux, OS) takes the channels of a receiver in the home network, without a stick.
#
# WHY (HD Satelit Windows 0.8.2.1, as a tester saw it): the program found the Zgemma of the house by itself and chose it as network fallback tuner, but a new installation has no satellite channel, so
# there was nothing to watch through it: no Hotbird in the list, and the import knew only sticks. The list that fits the receiver best is the one on the receiver.
#
# WHAT IT DOES
#  - surse(): the receivers found by the search of the network fallback tuner (Components/HdsTunerRezerva.py) which give their list become sources of "Import channels and
#    settings" (Components/HdsImportSurse.py), on the television screen and on the /import page, above the sticks;
#  - descarca(): the list itself, into the preparation folder of the import; from there on it is an import like any other (backup of the current list, reload, messages);
#  - la_pornire(): a computer without any satellite channel looks after the start for such receivers and asks a single question: its channels here (Yes / No), or, with several
#    receivers, which one's; the receiver becomes the network fallback tuner, so the channels start at once. Whatever the answer, the question does not come again
#    (config.usage.hds_canale_retea); the import stays in the menu. Without a receiver in the house: no question, nothing on the screen, and the network is searched at most on
#    CAUTARI days. "Don't ask again", said to the search for network tuners (config.usage.hds_cauta_tuner_retea), counts here too.
#    dupa_rezerva(): the same question when the person chooses the fallback tuner by hand;
#  - pastreaza_ale_omului(): the list is added to what the person has here, it does not take its place.
#
# HOW THE LIST IS READ, nothing is written on the receiver and no channel or tuner of it is touched:
#  - OpenWebif (OpenATV, OpenPLi and the others): /file?dir=/etc/enigma2 names the files, /file?file= gives one (the way in which these images copy the list of a fallback receiver);
#  - HD Satelit: the archive of its channel editor (/api/channel-editor-export), the session opened and closed by us.
# Only the list files are taken: lamedb, lamedb5, bouquets.*, userbouquet.*. A receiver that asks for a password is named in the texts under the source list, with what to do.
#
# HDS_RECEPTOARE_PROBA (tests only): "ip:web port:stream port:name;..." instead of the search.

import json
import os
import re
import socket
import threading
import time

PORT_WEB = 80
TERMEN_S = 4.0                      # one answer of a receiver
TERMEN_CAUTARE_S = 15.0             # the search of the whole home network
MAX_LISTA = 512 * 1024              # the names of the files
MAX_FISIER = 24 * 1024 * 1024       # one file (a lamedb with every satellite has 3-6 MB)
MAX_FISIERE = 1500
CAUTARI = 3                         # searches after the start, each on another day, as long as nothing is found
DUPA_PORNIRE_MS = 20000             # after the start: the first screens and questions of the start come first
DOSAR = "/etc/enigma2"
PREFIXE = ("bouquets.", "userbouquet.", "subbouquet.")


def N_(text):
	"""Marker for xgettext, no effect: texts are translated upon use."""
	return text


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsCanaleRetea] %s" % text)


T_INTREBARE = N_("%s is in your home network. Do you want its channels on this computer too? You watch them here through the receiver, which has to stay on.")
T_CARE = N_("Which receiver's channels do you want on this computer too? You watch them here through that receiver, which has to stay on.")
T_GATA = N_("The channels of %s are on this computer now. Open the channel list and choose one: the picture comes through the receiver.")
T_ADAUGATE = N_("Added: %s. Your own bouquets stayed as they were.")
T_INLOCUITE = N_("The list of the receiver replaced these bouquets: %s.")
T_COPIA = N_("The list from before is in the backup %s; to go back to it, choose it in “%s”.")
T_NEREUSIT = N_("The channels of %s could not be brought: %s. Other ways: %s.")
T_NU_RASPUNDE = N_("the receiver does not answer")
T_PAROLA = N_("%s asks for a password. In “%s” choose “%s” and write user:password@%s, then search again.")
T_FARA_LISTA = N_("the receiver does not give its channel list")


class Parola(Exception):
	"""The receiver asks for a user name and a password."""


class Refuz(Exception):
	"""The receiver answers, but not with what was asked."""


# ------------------------------------------------------------------ the receiver over the network

class Client(object):
	"""Requests to one receiver, in one session (cookies), never through a proxy and never to another host."""

	def __init__(self, ip, port=PORT_WEB, cont="", termen=TERMEN_S):
		self.ip, self.port, self.cont, self.termen = ip, int(port), cont, termen
		self.prajituri = {}

	def cere(self, cale, limita=MAX_LISTA, metoda="GET", termen=None):
		"""(bytes, headers) of an answer 200; Parola, Refuz or OSError."""
		antete = {"Connection": "close", "User-Agent": "HDSatelit", "Accept": "*/*"}
		if metoda == "POST":
			antete.update({"Origin": "http://%s" % self._gazda(), "Referer": "http://%s/" % self._gazda(), "Content-Length": "0"})
		if self.prajituri:
			antete["Cookie"] = "; ".join("%s=%s" % p for p in self.prajituri.items())
		if self.cont:
			import base64
			antete["Authorization"] = "Basic " + base64.b64encode(self.cont.encode("utf-8")).decode("ascii")
		import http.client      # only when a receiver is asked, not at every start of the interface
		c = http.client.HTTPConnection(self.ip, self.port, timeout=termen or self.termen)
		try:
			c.request(metoda, cale, headers=antete)
			r = c.getresponse()
			for v in r.headers.get_all("Set-Cookie") or ():
				nume, egal, val = v.split(";", 1)[0].partition("=")
				if egal:
					self.prajituri[nume.strip()] = val.strip()
			if r.status in (401, 403):
				raise Parola()
			if r.status != 200:
				raise Refuz("HTTP %d" % r.status)
			date = r.read(limita + 1)
			if len(date) > limita:
				raise Refuz("over %d bytes" % limita)
			return date, r.headers
		except http.client.HTTPException as e:
			raise Refuz(e.__class__.__name__)
		finally:
			c.close()

	def _gazda(self):
		return self.ip if self.port == 80 else "%s:%d" % (self.ip, self.port)

	def json(self, cale, metoda="GET", termen=None):
		try:
			return json.loads(self.cere(cale, metoda=metoda, termen=termen)[0].decode("utf-8", "replace"))
		except ValueError:
			raise Refuz("not JSON")


def de_adus(nume):
	"""A file of the channel list, by its name only (no path, nothing hidden)."""
	return nume in ("lamedb", "lamedb5") or (nume.startswith(PREFIXE) and "/" not in nume and "\\" not in nume and not nume.endswith((".del", ".bak", ".swp")))


def fisierele(client):
	"""Names of the list files of an OpenWebif receiver; [] when it has none or does not have /file."""
	try:
		d = client.json("/file?dir=" + DOSAR)
	except Refuz:
		return []
	if isinstance(d, list):      # some versions put the answer in a list
		d = d[0] if d and isinstance(d[0], dict) else {}
	if not isinstance(d, dict) or not isinstance(d.get("files"), list):
		return []
	nume = [str(f).replace("\\", "/").rsplit("/", 1)[-1] for f in d["files"][:20000]]
	return sorted(set(n for n in nume if de_adus(n)))[:MAX_FISIERE]


def e_hdsatelit(client):
	try:
		d = client.json("/api/about")
	except Refuz:
		return False
	info = d.get("info") if isinstance(d, dict) and isinstance(d.get("info"), dict) else d
	text = json.dumps(info).lower() if isinstance(info, dict) else ""
	return "hdsatelit" in text or "hd satelit" in text


def receptoarele(termen):
	"""[{"nume", "ip", "web", "url", "cont", "primeste"}] of the last search (a new one when it is old), at most until `termen` (time.time())."""
	proba = os.environ.get("HDS_RECEPTOARE_PROBA")
	if proba:
		rez = []
		for p in proba.split(";"):
			b = p.split(":", 3)
			if len(b) == 4:
				rez.append({"nume": b[3], "ip": b[0], "web": int(b[1]), "url": "http://%s:%s" % (b[0], b[2]), "cont": "", "primeste": True})
		return rez
	from Components import HdsTunerRezerva as R
	c = R.cautare()
	if c.veche():
		c.porneste(la_gata=R._dupaCautare)
	while c.rezultat()["stare"] == "lucreaza" and time.time() < termen:
		time.sleep(0.2)
	rez, vazute = [], set()
	gasite = list(c.rezultat()["receptoare"])
	# the one chosen by hand, also when the search does not see it (another part of the network), and with its password
	ales = R.urlFolosit()
	if ales:
		gazda = R.gazda(ales).rsplit("@", 1)[-1].rsplit(":", 1)[0]
		cont = ales.split("://", 1)[-1].rsplit("@", 1)[0] if "@" in ales else ""
		for r in gasite:
			if gazda in (r.get("ip"), r.get("gazda")):
				r["cont"] = cont
				break
		else:
			gasite.insert(0, {"nume": gazda, "gazda": gazda, "ip": gazda, "url": ales, "cont": cont, "primeste": True})
	for r in gasite:
		if r.get("ip") and r["ip"] not in vazute:
			vazute.add(r["ip"])
			rez.append({"nume": R.eticheta(r), "ip": r["ip"], "web": PORT_WEB, "url": r.get("url") or "", "cont": r.get("cont") or "", "primeste": bool(r.get("primeste"))})
	return rez


# ------------------------------------------------------------------ sources for Components/HdsImportSurse.py

def sursa(r):
	"""The source of one receiver (the form of HdsImportSurse._sursa), or None when it gives no list. Raises Parola."""
	from Components import HdsImportSurse as I
	client = Client(r["ip"], r["web"], r["cont"])
	try:
		nume = fisierele(client)
		cum = "fisiere"
		if "lamedb" not in nume and "lamedb5" not in nume:
			if not e_hdsatelit(client):
				return None
			nume, cum = [], "editor"
	except OSError:
		return None
	cuprins = I.cuprins_dosar(nume) if nume else {"canale": True, "buchete": 0}
	if not cuprins or not cuprins.get("canale"):
		return None
	return {"id": "retea:%s:%d" % (r["ip"], r["web"]), "cale": "http://%s/" % r["ip"], "fel": "retea", "dosar_arhiva": "", "arhiva_interioara": "", "mediu": "retea",
		"mediu_nume": I.nume_mediu({"fel": "retea", "eticheta": r["nume"]}), "punct": "", "rel": r["nume"], "imagine": "", "timp": 0, "canale": True,
		"lamedb": True, "lamedb5": "lamedb" not in nume and "lamedb5" in nume, "setari": False, "temporizatoare": False, "buchete": cuprins.get("buchete", 0),
		"retea": False, "picon": False, "pachete": False, "acces": False, "extra": [], "receptor": dict(r), "cum": cum, "fisiere": nume}


def surse(termen, cu_parola=None):
	"""Sources of all the receivers found, asked at the same time; cu_parola (list) receives the names of those with a password."""
	from concurrent.futures import ThreadPoolExecutor
	gasite = receptoarele(min(termen, time.time() + TERMEN_CAUTARE_S))
	if not gasite:
		return []

	def una(r):
		try:
			return sursa(r)
		except Parola:
			if cu_parola is not None:
				cu_parola.append((r["nume"], r["ip"]))
		except Exception as e:
			_jurnal("%s: %r" % (r["ip"], e))
		return None
	with ThreadPoolExecutor(max_workers=8, thread_name_prefix="hds-canale-retea") as pool:
		rez = [s for s in pool.map(una, gasite[:32]) if s]
	_jurnal("%d receivers, %d with a list (%s)" % (len(gasite), len(rez), ", ".join(s["receptor"]["ip"] for s in rez)))
	return rez


def _din_editor(client, lucru):
	"""The archive of the channel editor of an HD Satelit receiver, unpacked into `lucru`. None or the reason."""
	from Components import HdsImportSurse as I
	eu = "pc%s" % os.urandom(6).hex()
	client.cere("/", limita=8 * 1024 * 1024)
	client.json("/api/channel-editor-open?eu=" + eu, metoda="POST")
	try:
		pana = time.time() + 40
		while True:
			try:
				date, antete = client.cere("/api/channel-editor-export?fel=tar.gz&eu=" + eu, limita=MAX_FISIER, termen=20)
				if date[:2] == b"\x1f\x8b":
					break
			except Refuz:       # the list is still being read there
				pass
			if time.time() > pana:
				return _t(T_FARA_LISTA)
			time.sleep(0.7)
	finally:
		try:
			client.json("/api/channel-editor-close?eu=" + eu, metoda="POST")
		except (OSError, Refuz, Parola):
			pass
	cale = os.path.join(lucru, ".lista.tar.gz")
	with open(cale, "wb") as f:
		f.write(date)
	try:
		gasit = I.cuprins_arhiva(cale)
		if not gasit:
			return _t(T_FARA_LISTA)
		return I._scoate_din_arhiva(I._arhive(), cale, gasit[0], lucru, I.MAX_MEMBRI, I.MAX_OCTETI, I.MAX_DECOMPRIMAT)
	finally:
		os.remove(cale)


def descarca(s, lucru):
	"""The list files of source `s` written into the folder `lucru` (exists, empty). None, or the translated reason for which nothing is imported."""
	from urllib.parse import quote
	r = s["receptor"]
	client = Client(r["ip"], r["web"], r["cont"])
	try:
		if s.get("cum") == "editor":
			return _din_editor(client, lucru)
		total = 0
		for nume in s.get("fisiere") or ():
			if not de_adus(nume):
				continue
			try:
				date, _antete = client.cere("/file?file=" + quote("%s/%s" % (DOSAR, nume), safe="/"), limita=MAX_FISIER, termen=20)
			except Refuz as e:
				if nume in ("lamedb", "lamedb5") or nume.startswith("bouquets."):
					raise
				_jurnal("%s: %s" % (nume, e))
				continue
			if nume in ("lamedb", "lamedb5") and not date.startswith(b"eDVB services"):
				return _t(T_FARA_LISTA)
			total += len(date)
			if total > 2 * MAX_FISIER:
				raise Refuz("the list is too large")
			with open(os.path.join(lucru, nume), "wb") as f:
				f.write(date)
		return None if total else _t(T_FARA_LISTA)
	except Parola:
		return text_parola(r["nume"], r["ip"]).rstrip(".")
	except Refuz as e:
		_jurnal("%s: %s" % (r["ip"], e))
		return _t(T_FARA_LISTA)
	except (OSError, socket.timeout) as e:
		_jurnal("%s: %r" % (r["ip"], e))
		return _t(T_NU_RASPUNDE)


def _citeste(cale):
	with open(cale, "r", encoding="utf-8", errors="surrogateescape", newline="") as f:
		return f.read()


def _scrie(cale, text):
	with open(cale, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
		f.write(text)


def _numele(text, nume):
	"""The name of a bouquet as it is seen in the channel list."""
	m = re.search(r"^#NAME[ \t]+(.*?)\s*$", text, re.M)
	return m.group(1) if m and m.group(1) else nume.split(".", 1)[-1].rsplit(".", 1)[0]


def pastreaza_ale_omului(dosar, dest, r):
	"""The list of receiver `r`, brought into the folder `dosar`, changed there before the import so that nothing of the person in `dest` is replaced by it: every bouquet that has
	something in it stays as it is, first in the list, and one of the receiver with the same file name comes under another ("Zgemma H11.S: Favourites (TV)"). On a computer that
	already has a satellite list, which the person now changes for this one, only the bouquets that do not depend on that list stay (channels from the internet).
	Returns the names of the bouquets which are added and those of the bouquets of now that this list replaces (none on a computer without a satellite list). An error (a
	bouquet of the person that cannot be read) stops the import before anything is written."""
	from Components import HdsImportSurse as I
	egal = os.path.normcase         # Windows: the same file, whatever the case of its letters
	fara_lista = not are_canale(os.path.join(dest, "lamedb"))
	coada = "_" + re.sub(r"[^0-9A-Za-z]+", "_", r["ip"])       # brought from this receiver at an import before: its own to replace
	eticheta = re.sub(r"\s*\([^()]*\)$", "", r["nume"]) or r["ip"]      # "Zgemma H11.S (zgemmah11s.local)": the name without the address
	servicii = lambda text: any(I.TIPAR_SERVICIU.match(x.strip()) for x in text.split("\n"))
	trimiteri = lambda text: [egal(I._decodat_ca_nucleul(n)) for n in (I._buchet_din_rand(x) for x in text.split("\n")) if n]
	ale_imaginii = set(egal(n) for n in I.buchete_imagine_pe_receptor(dest))
	ale_mele, legate, inlocuite = {}, set(), []
	for n in sorted(os.listdir(dest)) if os.path.isdir(dest) else ():
		cale = os.path.join(dest, n)
		if not I.TIPAR_BUCHET.match(n) or egal(n) in ale_imaginii or n.rsplit(".", 1)[0].endswith(coada) or not os.path.isfile(cale):
			continue
		text = _citeste(cale)
		if servicii(text) and (fara_lista or I.nu_depinde_de_lista(cale)):
			ale_mele[egal(n)] = n
			legate.update(trimiteri(text))
		elif servicii(text) and not any(egal(x) == egal(n) and _citeste(os.path.join(dosar, x)).replace("\r", "") == text.replace("\r", "") for x in os.listdir(dosar)):
			inlocuite.append(_numele(text, n))      # with channels of the satellite list of now: it goes with that list
	renumite, la_fel = {}, set()
	for n in sorted(os.listdir(dosar)):
		if egal(n) not in ale_mele:
			continue
		cale = os.path.join(dosar, n)
		text = _citeste(cale)
		if text.replace("\r", "") == _citeste(os.path.join(dest, ale_mele[egal(n)])).replace("\r", ""):
			la_fel.add(egal(n))
		elif servicii(text):
			nou = "%s%s.%s" % (n.rsplit(".", 1)[0], coada, n.rsplit(".", 1)[1])
			nume = "#NAME %s: %s" % (eticheta, _numele(text, n))
			_scrie(os.path.join(dosar, nou), re.sub(r"^#NAME[^\r\n]*", lambda m: nume, text, count=1, flags=re.M) if re.search(r"^#NAME", text, re.M) else nume + "\n" + text)
			os.remove(cale)
			renumite[egal(n)] = nou
		else:
			os.remove(cale)
	if renumite:
		def la_noul_nume(m):
			return m.group(1) + renumite.get(egal(I._decodat_ca_nucleul(m.group(2))), m.group(2)) + m.group(3)
		for n in os.listdir(dosar):
			if n.startswith(PREFIXE):
				text = _citeste(os.path.join(dosar, n))
				nou = re.sub(r'(?im)^(#SERVICE\s+1:7:.*?FROM BOUQUET\s+")([^"\r\n]+)(")', la_noul_nume, text)
				if nou != text:
					_scrie(os.path.join(dosar, n), nou)
	aduse = dict((egal(n), n) for n in os.listdir(dosar))
	adaugate = []
	for index in I.INDEXURI_BUCHETE:
		cale = os.path.join(dosar, index)
		if not os.path.isfile(cale):
			continue
		text, vechi = _citeste(cale), ""
		if os.path.isfile(os.path.join(dest, index)):
			vechi = _citeste(os.path.join(dest, index))
		for n in trimiteri(text):
			if n in aduse and n not in la_fel and n not in ale_imaginii:
				continut = _citeste(os.path.join(dosar, aduse[n]))
				if servicii(continut) and _numele(continut, aduse[n]) not in adaugate:
					adaugate.append(_numele(continut, aduse[n]))
		are, randuri = set(trimiteri(text)), []
		for rand in vechi.split("\n"):
			n = trimiteri(rand)
			if n and n[0] in ale_mele and n[0] not in are:
				are.add(n[0])
				randuri.append(rand.rstrip())
		legate.update(trimiteri(vechi))
		for n, nume in ale_mele.items():     # on the disk, but in no list: the import would take it for a bouquet of the list before
			if nume.endswith(index[index.index("."):]) and n not in are and n not in legate:
				randuri.append('#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % nume)
		if randuri:
			capat = "\r\n" if "\r\n" in text else "\n"
			linii = text.split("\n")
			loc = next((i for i, x in enumerate(linii) if x.startswith("#SERVICE")), len(linii))
			if loc == len(linii) and linii[-1] == "":
				loc -= 1
			_scrie(cale, "\n".join(linii[:loc] + [x + capat[:-1] for x in randuri] + linii[loc:]))
	_jurnal("%s: %d bouquets of the person stay, %d of the receiver come under another name, added: %s, replaced: %s" % (r["ip"], len(ale_mele), len(renumite), ", ".join(adaugate),
		", ".join(inlocuite)))
	return adaugate, inlocuite


def text_adaugate(adaugate, inlocuite=()):
	"""What an import from a receiver changed, for the messages of the import: "your own bouquets stayed" only when none of them was replaced."""
	nume = inlocuite or adaugate
	return _t(T_INLOCUITE if inlocuite else T_ADAUGATE) % (", ".join(nume[:5]) + (", …" if len(nume) > 5 else ""))


def text_parola(nume, ip):
	return _t(T_PAROLA) % (nume, _t("Tuner de rezervă din rețea"), _t("Altă adresă"), ip)


def text_nereusit(nume, motiv):
	return _t(T_NEREUSIT) % (nume, motiv.rstrip(". "), " > ".join(_t(t) for t in ("Meniu", "Scanare", "Liste implicite de canale")))


# ------------------------------------------------------------------ the question for a computer without channels

def are_canale(cale=DOSAR + "/lamedb"):
	"""The computer has at least one channel received by a tuner (channels from the internet are not in lamedb)."""
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.rstrip("\r\n") == "services":
					return (f.readline().rstrip("\r\n") or "end") != "end"
	except (OSError, IOError):
		pass
	return False


class Oferta(object):
	"""The single question. For tests: surse, importa, rezerva, intreaba, spune (functions), stare (an object like _Stare), pe_loc."""

	def __init__(self, surse_=None, importa=None, rezerva=None, intreaba=None, spune=None, are=None, stare=None, pe_loc=False):
		self.surse = surse_ or (lambda: surse(time.time() + TERMEN_CAUTARE_S + 10))
		self.importa = importa or _importa
		self.rezerva = rezerva or _pune_rezerva
		self.intreaba = intreaba or _intreaba
		self.spune = spune or _spune
		self.are = are or are_canale
		self.stare = stare or _Stare()
		self.pe_loc = pe_loc
		self.lucreaza = False
		self._zavor = threading.Lock()

	def porneste(self, session, numai=""):
		"""Looks for receivers on a thread, then asks; numai: only about the receiver with this host (the one just chosen as fallback tuner). False when there is nothing to do."""
		with self._zavor:
			if self.lucreaza or self.are() or not (numai or self.stare.se_poate()):
				return False
			self.lucreaza = True
		if not numai:
			self.stare.cautat()
		if self.pe_loc:
			self._cauta(session, numai)
		else:
			threading.Thread(target=self._cauta, args=(session, numai), name="hds-canale-retea", daemon=True).start()
		return True

	def _cauta(self, session, numai):
		gasite = []
		try:
			for s in self.surse():
				r = s["receptor"]
				if not numai or numai in (r["ip"], r["nume"]) or "(%s)" % numai in r["nume"]:
					gasite.append(s)
		except Exception as e:
			_jurnal("search: %r" % (e,))
		if not gasite:
			self.lucreaza = False
			return
		gasite = gasite[:10]
		text = _t(T_CARE) if len(gasite) > 1 else _t(T_INTREBARE) % gasite[0]["receptor"]["nume"]
		self.intreaba(session, text, [s["receptor"]["nume"] for s in gasite], lambda i: self.raspuns(session, gasite[i] if i is not None else None))

	def raspuns(self, session, s):
		"""On the enigma2 thread: the source chosen, or None for No."""
		self.lucreaza = False
		self.stare.gata()
		_jurnal("answer: %s" % (s["receptor"]["ip"] if s else "no"))
		if s and not self.importa(s, lambda rez: self.gata(session, s, rez)):
			self.spune(session, text_nereusit(s["receptor"]["nume"], _t("Un import e deja în curs. Așteaptă să se termine.")), True)

	def gata(self, session, s, rez):
		r = s["receptor"]
		if rez and rez.get("ok"):
			if r.get("primeste") and r.get("url"):
				self.rezerva(r)
			text = [_t(T_GATA) % r["nume"]]
			if rez.get("adaugate") or rez.get("inlocuite"):
				text.append(text_adaugate(rez.get("adaugate") or [], rez.get("inlocuite") or []))
			if rez.get("copie") and rez.get("copie_canale"):      # the first start after an installation has no list to go back to
				text.append(_t(T_COPIA) % (rez["copie"], _t("Import canale și setări")))
			self.spune(session, " ".join(text), False)
		else:
			motiv = " ".join((rez or {}).get("mesaje") or [])
			self.spune(session, text_nereusit(r["nume"], motiv or _t(T_NU_RASPUNDE)), True)


class _Stare(object):
	"""Whether the network is still searched after the start, in config.usage.hds_canale_retea: "" (never yet), "20261231:2" (the day of the last search, how many there were),
	"gata" (the question was answered: it does not come again)."""

	def _config(self):
		from Components.config import config
		return config.usage

	def _pune(self, valoare):
		try:
			el = self._config().hds_canale_retea
			el.value = valoare
			el.save()
		except Exception as e:
			_jurnal("setting: %r" % (e,))

	def _cautari(self):
		zi, _doua, n = self._config().hds_canale_retea.value.partition(":")
		return zi, int(n) if n.isdigit() else 0

	def se_poate(self):
		try:
			zi, n = self._cautari()
			return bool(self._config().hds_cauta_tuner_retea.value) and zi not in ("gata", time.strftime("%Y%m%d")) and n < CAUTARI
		except Exception:
			return False

	def cautat(self):
		self._pune("%s:%d" % (time.strftime("%Y%m%d"), self._cautari()[1] + 1))

	def gata(self):
		self._pune("gata")


def _pe_firul_e2(f):
	try:
		from twisted.internet import reactor
		reactor.callFromThread(f)
	except Exception as e:
		_jurnal("interface thread: %r" % (e,))


def _intreaba(session, text, nume, la_raspuns):
	"""One receiver: Yes / No; several: their names, then No. la_raspuns(the number of the receiver, or None)."""
	def pe_fir():
		try:
			from Screens.MessageBox import MessageBox
			from Components import HdsDeschidereAmanata as A
			lista = [(n, i + 1) for i, n in enumerate(nume)] + [(_t("Nu"), 0)] if len(nume) > 1 else None
			A.deschide(session, MessageBox, text, MessageBox.TYPE_YESNO, list=lista, default=True, callback=lambda r=None: la_raspuns(int(r) - 1 if r else None))
		except Exception as e:
			_jurnal("question: %r" % (e,))
			oferta().lucreaza = False
	_pe_firul_e2(pe_fir)


def _spune(session, text, eroare):
	try:
		from Screens.MessageBox import MessageBox
		from Components import HdsDeschidereAmanata as A
		A.deschide(session, MessageBox, text, MessageBox.TYPE_ERROR if eroare else MessageBox.TYPE_INFO)
	except Exception as e:
		_jurnal("message: %r" % (e,))


def _importa(s, la_sfarsit):
	from Components import HdsImportSurse as I
	alegeri = dict((cheie, cheie == "canale") for cheie, _camp in I.ALEGERI)
	return I.porneste_importul(s, alegeri, la_sfarsit) is not None


def _pune_rezerva(r):
	"""The receiver becomes the network fallback tuner, unless one is already chosen."""
	try:
		from Components import HdsTunerRezerva as R
		from Components import HdsTunerCautaRetea as C
		if not R.urlFolosit():
			C._alege_rezerva({"url": r["url"], "nume": r["nume"], "ip": r["ip"]})
	except Exception as e:
		_jurnal("fallback tuner: %r" % (e,))


_OFERTA, _SESIUNE, _CEAS = [], [None], []


def oferta():
	if not _OFERTA:
		_OFERTA.append(Oferta())
	return _OFERTA[0]


def pe_calculator():
	try:
		from Components.HdsResursePC import pePC
		return pePC()
	except Exception:
		return False


def initConfig():
	"""From HdsTunerRezerva.initConfig."""
	from Components.config import config, ConfigText
	config.usage.hds_canale_retea = ConfigText(default="", fixed_size=False)


def la_pornire(session):
	"""From mytest.py, after the session started. Only on a computer, and only as long as it has no satellite channel."""
	if not pe_calculator():
		return
	_SESIUNE[0] = session
	if are_canale():
		return
	from enigma import eTimer
	ceas = eTimer()
	ceas.callback.append(lambda: oferta().porneste(session))
	ceas.start(DUPA_PORNIRE_MS, True)
	_CEAS[:] = [ceas]


def dupa_rezerva(url):
	"""From HdsTunerRezerva._schimbat: a fallback tuner was chosen, and there is no channel to watch through it."""
	if not url or _SESIUNE[0] is None or not pe_calculator() or are_canale():
		return
	gazda = url.split("://", 1)[-1].rsplit("@", 1)[-1].rsplit(":", 1)[0]
	oferta().porneste(_SESIUNE[0], gazda)
