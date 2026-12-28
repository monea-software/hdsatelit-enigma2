# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""TNR2512A: the tuners of the network. "Tuner settings" of Enigma2 shows the receivers of the house by their names; OK on one brings its lists of channels here and from then on
they play from its tuners (port 8001), as channels of type 1 through our own demultiplexer (tuner.so): bar, guide, subtitles, teletext, pause and recording are Enigma2's.
The searching and the way of a channel through another receiver are the image's (Components/HdsTunerCautaRetea.py, HdsTunerRezerva.py, "Network fallback tuner"); what this file adds:
  - the rows in the list of the tuners, where the image has none without a tuner of its own;
  - the channels: any Enigma2 gives its bouquets through its web interface (/web/getservices); they are written here as bouquets with the same references, and their names in lamedb;
  - the guide: now and next of the lists, and all the days of the channel that is watched, from the same place;
  - the address: the names "receiver.local" are not found in an Android application, so the number is used, and searched for again by the name when it no longer answers.
Without Enigma2 it can be tried on the PC (proba-retea.py)."""
import json
from http.client import HTTPException
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote
from urllib.request import urlopen

DOSAR = "/etc/enigma2"
STARE = DOSAR + "/hdsandroid-retea.json"
PREFIX = "userbouquet.hdsretea."		# only these files are ours: a new choice writes them again, the person's own lists are not touched
RADACINI = (("tv", ""), ("radio", '1:7:2:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.radio" ORDER BY bouquet'))
CEL_MULT, TERMEN_S = 200, 8		# bouquets; seconds for one answer of the receiver
GHID_S, GHID_CANAL_S = 3600, 3 * 3600		# how old the guide of the lists, and of one channel, may be
_REF = re.compile(r"(\d+):(\d+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):")


def spune(t):
	print("[HdsAndroid] network: %s" % t)


# ------------------------------------------------------------------ the web interface of a receiver

def cere(web, cale, deschide=urlopen):
	with deschide("http://%s%s" % (web, cale), timeout=TERMEN_S) as r:
		b = r.read(32 << 20)
	# some images write bytes that XML does not allow in the names and in the texts of the guide
	return ET.fromstring(re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f]", "", b.decode("utf-8", "replace")))


def servicii(web, ref="", deschide=urlopen):
	"""[(reference, name)]: the bouquets (without ref), or what is in one of them"""
	x = cere(web, "/web/getservices" + ("?sRef=" + quote(ref) if ref else ""), deschide)
	return [((s.findtext("e2servicereference") or "").strip(), (s.findtext("e2servicename") or "").strip()) for s in x.iter("e2service")]


def frecventa(web, deschide=urlopen):
	"""Add the live transponder when the receiver's bouquets omit its channels."""
	def date(path):
		with deschide("http://%s/api/channels-%s" % (web, path), timeout=TERMEN_S) as src:
			return json.loads(src.read(2 << 20))
	acum = date("now")
	ref = str(acum.get("ref") or "")
	k = canal(ref)
	if not k or k[0] in (2, 10) or not re.fullmatch(r"[a-fA-F0-9:]+", ref):
		return []
	rez = [(ref, str(acum.get("nume") or ""))]
	poz = k[4] >> 16
	if poz > 3599:
		return rez
	for start in range(0, 1000, 200):
		try:
			page = date("list?fila=tv&buchet=toate&poz=%d&acces=fta&cate=200&de_la=%d" % (poz, start))
		except (OSError, HTTPException, ValueError):
			break
		rows = page.get("randuri") if isinstance(page, dict) else None
		if not isinstance(rows, list):
			break
		for row in rows:
			if not isinstance(row, dict):
				continue
			x = str(row.get("ref") or "")
			if not re.fullmatch(r"[a-fA-F0-9:]+", x):
				continue
			key = canal(x)
			if key and key[2:] == k[2:] and not any(canal(v) == key for v, _n in rez):
				rez.append((x, str(row.get("nume") or "")))
		if page.get("gata") or len(rows) < 200:
			break
	return rez


def liste(web, deschide=urlopen):
	"""[("tv" or "radio", name of the bouquet, its reference there, [(reference, name)])], without the empty ones"""
	r = []
	for fel, radacina in RADACINI:
		try:
			b = servicii(web, radacina, deschide)
		except Exception as e:
			if fel == "tv":
				raise
			spune("no radio lists: %r" % (e,))
			continue
		for ref, nume in b[:CEL_MULT]:
			if not ref.startswith("1:7:"):
				continue
			c = [x for x in servicii(web, ref, deschide) if x[0]]
			if any(canal(x[0]) for x in c):
				r.append((fel, nume, ref, c))
	try:
		live = frecventa(web, deschide)
	except (OSError, HTTPException, ValueError, TypeError, AttributeError):
		live = []
	if live and {canal(ref) for ref, _n in live}.difference(canal(ref) for _, _, _, rows in r for ref, _n in rows):
		r.insert(0, ("tv", _("Pe frecvența curentă"), "", live))
	return r


def canal(ref):
	"""a channel of a tuner: the first seven fields as numbers; None for markers, bouquets and what comes from the internet"""
	m = _REF.match(ref)
	if not m or m[1] != "1" or int(m[2]) & 0x47 or "://" in ref or "%3a//" in ref.lower():
		return None
	return tuple(int(x, 16) for x in m.groups()[2:7])


# ------------------------------------------------------------------ the files of Enigma2

def lamedb(vechi, canale):
	"""the text of lamedb (version 4) with the names of `canale` {(type, sid, tsid, onid, namespace): name}: what is there stays, also its transponders"""
	if vechi and not vechi.startswith("eDVB services /4/"):
		raise ValueError("unsupported lamedb")
	if not vechi:
		vechi = "eDVB services /4/\ntransponders\nend\nservices\nend\nHave a lot of bugs!\n"
	l = vechi.split("\n")
	k = l.index("services") + 1
	z = l.index("end", k)
	are = set()
	for i in range(k, z - 2, 3):
		p = l[i].split(":")
		try:
			id_canal = (int(p[0], 16), int(p[2], 16), int(p[3], 16), int(p[1], 16))
			are.add(id_canal)
			if l[i + 1].strip().lower() in ("", "<n/a>", "n/a"):
				l[i + 1] = canale.get((int(p[4]),) + id_canal) or "%X:%X:%X" % id_canal[:3]
		except (ValueError, IndexError):
			pass
	noi = []
	for (tip, sid, tsid, onid, ns), nume in canale.items():
		if (sid, tsid, onid, ns) not in are:
			are.add((sid, tsid, onid, ns))
			noi += ["%04x:%08x:%04x:%04x:%d:0" % (sid, ns, tsid, onid, tip), nume.replace("\n", " "), "p:"]
	return "\n".join(l[:z] + noi + l[z:])


def buchet(nume, continut):
	r = ["#NAME " + nume.replace("\n", " ")]
	for ref, n in continut:
		if "\n" in ref or "\r" in ref:
			continue
		n = n.replace("\n", " ")
		if ref.startswith("1:64:"):
			r += ["#SERVICE " + ":".join(ref.split(":")[:10]) + "::" + n, "#DESCRIPTION " + n]
		elif canal(ref):
			r.append("#SERVICE " + ":".join(ref.split(":")[:10]) + ":")
		elif "%3a//" in ref.lower() and not re.search(r"%3a//(127\.|localhost|0\.0\.0\.0)", ref, re.I):		# an internet channel plays from here; one of a relay inside that receiver does not
			r += ["#SERVICE " + ref, "#DESCRIPTION " + n]
	return "\n".join(r) + "\n"


def citeste(cale):
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			return f.read()
	except OSError:
		return ""


def pune(cale, text):
	with open(cale + ".nou", "w", encoding="utf-8") as f:
		f.write(text)
	os.replace(cale + ".nou", cale)


def scrie(toate, dosar=DOSAR):
	"""the lists of a receiver, first in the list of bouquets; -> (how many channels, the reference of the first one)"""
	if not any(canal(ref) for _, _, _, c in toate for ref, _ in c):
		return 0, None
	vechi = citeste(dosar + "/lamedb")
	lamedb(vechi, {})		# validate before replacing any bouquet
	nume, prim, puse = {}, None, {"tv": [], "radio": []}
	for i, (fel, n, _ref, c) in enumerate(toate):
		f = "%s%02d.%s" % (PREFIX, i, fel)
		pune("%s/%s" % (dosar, f), buchet(n, c))
		puse[fel].append(f)
		for ref, x in c:
			k = canal(ref)
			if k:
				if x.strip().lower() not in ("", "<n/a>", "n/a"):
					nume[k] = x
				else:
					nume.setdefault(k, "%X:%X:%X" % k[1:4])
				if prim is None and fel == "tv":
					prim = ":".join(ref.split(":")[:10]) + ":"
	for x in os.listdir(dosar):
		if re.fullmatch(re.escape(PREFIX) + r"[0-9]+\.(tv|radio)", x) and x not in puse["tv"] + puse["radio"]:
			os.unlink("%s/%s" % (dosar, x))
	pune(dosar + "/lamedb", lamedb(vechi, nume))
	for fel, cap, t in (("tv", "Bouquets (TV)", 1), ("radio", "Bouquets (Radio)", 2)):
		cale = "%s/bouquets.%s" % (dosar, fel)
		l = [x for x in (citeste(cale) or "#NAME %s\n" % cap).splitlines() if x.strip() and PREFIX not in x]
		noi = ['#SERVICE 1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (t, f) for f in puse[fel]]
		pune(cale, "\n".join(l[:1] + noi + l[1:]) + "\n")
	return len(nume), prim


# ------------------------------------------------------------------ the guide

def evenimente(x):
	"""{reference: [(start, seconds, title, subtitle, description)]} from an answer of /web/epg..."""
	r = {}
	for e in x.iter("e2event"):
		try:
			t, d = int(e.findtext("e2eventstart") or 0), int(e.findtext("e2eventduration") or 0)
		except ValueError:
			continue
		n = (e.findtext("e2eventtitle") or "").strip()
		if t > 0 and d > 0 and n and n != "None":
			def text(c):
				v = (e.findtext(c) or "").strip()
				return "" if v == "None" else v
			ref = (e.findtext("e2eventservicereference") or "").strip()
			r.setdefault(":".join(ref.split(":")[:10]) + ":", []).append((t, d, n, text("e2eventdescription"), text("e2eventdescriptionextended")))
	return r


# ------------------------------------------------------------------ the choice

def proprii(gasite):
	"""List actual tuners only. A relay without a local frontend isn't another receiver."""
	rez, vazute = [], set()
	for c in gasite:
		ident = c.get("ip")
		tunere = [t for t in c.get("tunere") or [] if isinstance(t, dict)
			and str(t.get("tip") or "").strip() and not t.get("virtual") and not t.get("releu")]
		if ident and ident not in vazute and tunere:
			vazute.add(ident)
			rez.append(dict(c, tunere=tunere))
	return rez


def descopera(citeste):
	prima = citeste()
	bune = proprii(prima)
	if not prima or len(bune) != len(prima) or any(not c.get("model") for c in bune):
		try:
			return proprii(citeste() + bune)
		except OSError:
			pass
	return bune


def scurt(c, duplicat=False):
	feluri = []
	for t in c.get("tunere") or []:
		x = str(t.get("tip") or "").strip()
		if x and x not in feluri:
			feluri.append(x)
	return ", ".join(([c.get("nume") or c["ip"]] if duplicat else []) + feluri)


def caut():
	from Components import HdsTunerCautaRetea as C
	return descopera(lambda: [c for c in C._cauta_reala(C._proprii()) if c.get("url")])


def cauza(stare, semnal, aparat, ref):
	"""Only attribute a lock measurement to the actual service being measured."""
	if str(stare.get("inStandby", stare.get("in_standby", ""))).lower() in ("true", "1"):
		return "standby"
	tunere = aparat.get("tuners") or []
	if tunere and all(isinstance(t, dict) and (t.get("state") or t.get("stare")) in ("busy", "ocupat") for t in tunere):
		return "busy"
	curent = stare.get("currservice_serviceref") or ""
	if canal(ref) and canal(curent) == canal(ref) and semnal.get("result") is True:
		if semnal.get("lock") is False or (semnal.get("tunertype") and semnal.get("snr") == 0):
			return "signal"
	return ""


def verifica_semnal(web, ref):
	from Components.HdsTunerCautaRetea import _http_json
	def date(cale):
		d = _http_json(web, "/api/" + cale)
		return d if isinstance(d, dict) else {}
	return cauza(date("statusinfo"), date("tunersignal"), date("deviceinfo"), ref)


def adapteaza_lista(retea):
	"""A decoder-only client cannot ask a local DVB frontend whether the row will play."""
	from Components import HdsEcranNegru as E
	from Components.ServiceList import ServiceList
	from Components.NimManager import nimmanager
	from enigma import eServiceReference
	ignora, mod, lipsa = ServiceList.setPlayableIgnoreService, ServiceList.setMode, E.fara_tuner_tip

	def prin_retea():
		return bool(retea.ales and not nimmanager.nim_slots)

	def selectie(self, ref):
		return ignora(self, eServiceReference() if prin_retea() else ref)

	def afisare(self, *args, **kwargs):
		rezultat = mod(self, *args, **kwargs)
		if prin_retea():
			ignora(self, eServiceReference())
			if hasattr(self.l, "setFallbackEnabled"):
				self.l.setFallbackEnabled(False)
		return rezultat

	def verifica(ref, *args, **kwargs):
		if not prin_retea() or not isinstance(ref, str) or not canal(ref):
			return lipsa(ref, *args, **kwargs)

	ServiceList.setPlayableIgnoreService = selectie
	ServiceList.setMode = afisare
	E.fara_tuner_tip = verifica


def mesaj(session, retea):
	"""Attach network diagnostics to the existing no-picture window. No I/O on the UI thread."""
	from Components import HdsEcranNegru as E
	from Screens.HdsEcranNegru import LegaturaEcranNegru as Legatura
	from enigma import eActionMap
	verdict, actiune = E._verdict, Legatura.faFapta
	control = {}

	def raspuns(cheie, rezultat):
		if control.get("cheie") == cheie:
			control["motiv"] = rezultat if isinstance(rezultat, str) else ""

	def nou(cod, d, *a, **k):
		v = verdict(cod, d, *a, **k)
		if (cod != E.FARA_SEMNAL or not d.get("rezerva") or not retea.ales
				or d.get("rezerva_nume") or d.get("rezerva_alta")):
			return v
		from Components import HdsTunerRezerva as Z
		if d["rezerva"] not in (Z.textDiagnostic(400), Z.textDiagnostic(503), Z.textDiagnostic(-2)):
			return v
		c = retea.ales
		web = c.get("web") or c["ip"]
		ref = str(d.get("ref") or "")
		cheie = (web, ref)
		if control.get("cheie") != cheie or time.monotonic() - control["cand"] > 30:
			control.update(cheie=cheie, cand=time.monotonic(), motiv="")
			retea.fir(lambda: verifica_semnal(web, ref), lambda r: raspuns(cheie, r))
		v["titlu"] = c.get("model") or c.get("nume") or c["ip"]
		v["text"] = {
			"standby": _("Receptorul este în așteptare. Pornește-l și încearcă din nou."),
			"busy": _("Toate tunerele sunt ocupate. Alege alt receptor sau încearcă mai târziu."),
			"signal": _("Canalul nu are semnal. Verifică antena receptorului sau alege alt canal."),
		}.get(control["motiv"], _("Receptorul nu trimite canalul. Verifică pe receptor dacă se vede canalul."))
		if str(v.get("canal") or "").strip().lower() in ("", "n/a", "<n/a>") and canal(ref):
			v["canal"] = "%X:%X:%X" % canal(ref)[1:4]
		v["text"] += "\n" + _("OK încearcă din nou. GALBEN alege alt receptor.")
		v["fapta"] = {"id": "retea_reia", "text": _("Încearcă din nou")}
		return v

	def fa(self, ce):
		if ce != "retea_reia":
			return actiune(self, ce)
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		if ref is not None:
			control.clear()
			self.ascunde()
			self._acordaDinNou(ref)
			return True
		return False

	def galben(cod, semn):
		if cod != 400 or semn != 0:
			return 0
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		leg = getattr(bara, "hdsEcranNegru", None) or getattr(E, "_STARE", {}).get("legatura")
		if session.current_dialog is bara and leg and leg.vizibil and ((leg.verdict or {}).get("fapta") or {}).get("id") == "retea_reia":
			leg.faFapta(E.F_TUNER)
			return 1
		return 0

	E._verdict, Legatura.faFapta = nou, fa
	eActionMap.getInstance().bindAction("", -0x7ffffff1, galben)
	retea.galben = galben


def identifica(ales, gasite):
	"""Never guess between two receivers with the same name."""
	if ales.get("server_id"):
		# Multiple boxes flashed from one image can advertise the same ID.
		bune = [x for x in gasite if x.get("server_id") == ales["server_id"]
			and (not ales.get("model") or x.get("model") == ales["model"])
			and (not ales.get("nume") or x.get("nume") == ales["nume"])]
		if len(bune) > 1:
			bune = [x for x in bune if x.get("ip") == ales.get("ip")]
	else:
		bune = [x for x in gasite if ales.get("nume") and x.get("nume") == ales["nume"]
			and (not ales.get("model") or x.get("model") == ales["model"])]
	return bune[0] if len(bune) == 1 else None


class Retea(object):
	def __init__(self, sesiune, anunta=None, stare=STARE, dosar=DOSAR):
		self.sesiune, self.anunta, self.cale, self.dosar = sesiune, anunta or (lambda t: None), stare, dosar
		self.importa_acum = False
		self.gasite, self.cand, self.lucreaza, self.ecrane, self.ghiduri = [], None, False, [], {}
		try:
			self.ales = json.loads(citeste(stare) or "{}")
		except ValueError:
			self.ales = {}

	def fir(self, f, gata=None):
		from twisted.internet import reactor

		def lucru():
			try:
				r = f()
			except Exception as e:
				spune("%s: %r" % (getattr(f, "__name__", "work"), e))
				r = e
			if gata:
				reactor.callFromThread(gata, r)
		threading.Thread(target=lucru, name="retea", daemon=True).start()

	# ---- the search
	def cauta(self, gata=None):
		if self.lucreaza:
			return
		self.lucreaza = True
		self.anunta("MULTICAST 1")		# Android gives an application the packets for everybody (mDNS, SSDP) only while it holds a lock

		def terminat(r):
			self.lucreaza, self.cand = False, time.monotonic()
			self.anunta("MULTICAST 0")
			self.gasite = r if isinstance(r, list) else []
			spune("%d receivers" % len(self.gasite))
			try:
				self.actualizeaza()
			except Exception as e:
				spune("refresh: %r" % (e,))
			for e in list(self.ecrane):
				e()
			if gata:
				gata()
		self.fir(lambda: caut(), terminat)

	def randuri(self):
		"""the rows of the list of the tuners"""
		from Components import HdsTunerRezerva as Z
		r, ip = [], self.ales.get("ip")
		gasite = proprii(self.gasite)
		if ip and proprii([self.ales]) and ip not in [c["ip"] for c in gasite]:
			gasite.insert(0, dict(self.ales))
		for c in gasite:
			model = c.get("model") or c.get("nume") or c["ip"]
			t = scurt(c, sum(x.get("model") == model for x in gasite) > 1)
			if c["ip"] == ip and identifica(self.ales, [c]):
				t = "%s. %s" % (t, _("Tunerul din rețea e folosit acum."))
			r.append(("hds_retea", model, t, None, c))
		if not r:
			r.append(("hds_retea", _("Tunerul de rezervă din rețea"), Z._t(Z.T_CAUT if self.lucreaza or self.cand is None else Z.T_NICIUNUL), None, None))
		return r

	# ---- one is chosen
	def alege(self, c, gata=None):
		if self.importa_acum:
			return
		self.importa_acum = True
		web = c.get("web") or c["ip"]

		def aduce():
			toate = liste(web)
			return scrie(toate, self.dosar) + ([x[2] for x in toate if x[2]],)

		def adus(r):
			self.importa_acum = False
			from Screens.MessageBox import MessageBox
			if isinstance(r, Exception) or not r[0]:
				self.sesiune.open(MessageBox, _("Receptorul nu răspunde. Verifică să fie pornit și în aceeași rețea."), MessageBox.TYPE_ERROR)
				if gata:
					gata(False)
				return
			n, prim, buchete = r
			self.ghiduri.clear()
			self.ales = {"server_id": c.get("server_id") or "", "nume": c.get("nume"), "ip": c["ip"], "web": web, "url": c["url"], "model": c.get("model"), "tunere": c.get("tunere"), "buchete": buchete}
			pune(self.cale, json.dumps(self.ales))
			self.rezerva(c["url"])
			from enigma import eDVBDB
			b = eDVBDB.getInstance()
			b.reloadServicelist()
			b.reloadBouquets()
			spune("%d channels in %d lists" % (n, len(buchete)))
			self.sesiune.open(MessageBox, _("Am încărcat %d canale.%s") % (n, ""), MessageBox.TYPE_INFO, timeout=6)
			self.porneste(prim)
			self.ghidul_listelor()
			for e in list(self.ecrane):
				e()
			if gata:
				gata(True)
		self.fir(aduce, adus)

	def rezerva(self, url):
		"""the image's own setting: every channel that has no tuner here comes from there"""
		from Components import HdsTunerRezerva as Z
		from Components.config import config
		el = config.usage.hds_tuner_rezerva
		el.setChoices(Z.alegeri(self.gasite, url), default=Z.OPRIT)
		el.value = url
		el.save()

	def porneste(self, prim):
		"""the first channel, so that the person sees at once that it works; not over a channel of a tuner that already plays"""
		from enigma import eServiceReference
		from Screens.InfoBar import InfoBar
		acum = self.sesiune.nav.getCurrentlyPlayingServiceReference()
		if not prim or (acum and canal(acum.toString())):
			return
		ref = eServiceReference(prim)
		self.sesiune.nav.playService(ref)
		lista = getattr(InfoBar.instance, "servicelist", None)
		if lista is not None:
			try:
				lista.setModeTv()
				# The selection otherwise restores the old Favourites folder the next time OK is pressed.
				lista.enterUserbouquet(eServiceReference('1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s00.tv" ORDER BY bouquet' % PREFIX))
				lista.setCurrentSelection(ref)
				lista.saveChannel(ref)
			except Exception as e:
				spune("the list on the screen: %r" % (e,))

	# ---- the address
	def verifica(self):
		"""Discover even on the first launch or when another unit now holds the old IP."""
		if not self.lucreaza:
			self.cauta()

	def actualizeaza(self):
		if not self.ales or self.importa_acum:
			return
		c = identifica(self.ales, self.gasite)
		if c:
			nou = dict(self.ales, ip=c["ip"], web=c.get("web") or c["ip"], url=c["url"],
				server_id=c.get("server_id") or "", nume=c.get("nume"), model=c.get("model"), tunere=c.get("tunere"))
			if nou != self.ales:
				pune(self.cale, json.dumps(nou))
				self.ales = nou
				self.ghiduri.clear()
				self.rezerva(nou["url"])
			self.ghidul_listelor()

	# ---- the guide
	def importa(self, r):
		from enigma import eEPGCache
		if isinstance(r, dict):
			e = eEPGCache.getInstance()
			spune("guide: %d programmes for %d channels" % (sum(e.importEvents(ref, v) or 0 for ref, v in r.items()), len(r)))

	def ghidul_listelor(self):
		acum = time.monotonic()
		if not self.ales.get("buchete") or acum - self.ghiduri.get("", -GHID_S) < GHID_S:
			return
		self.ghiduri[""] = acum
		web = self.ales["web"]

		def aduce():
			r = {}
			for b in self.ales["buchete"]:
				for fel in ("epgnow", "epgnext"):
					try:
						for k, v in evenimente(cere(web, "/web/%s?bRef=%s" % (fel, quote(b)))).items():
							r.setdefault(k, []).extend(v)
					except Exception as e:
						spune("the guide of a list: %r" % (e,))
			return r
		self.fir(aduce, self.importa)

	def canal_nou(self):
		"""a channel of that receiver has started: all its guide"""
		s = self.sesiune.nav.getCurrentlyPlayingServiceReference()
		ref = s and s.toString()
		if not self.ales or not ref or not canal(ref):
			return
		ref = ":".join(ref.split(":")[:10]) + ":"
		acum = time.monotonic()
		if acum - self.ghiduri.get(ref, -GHID_CANAL_S) < GHID_CANAL_S:
			return
		self.ghiduri[ref] = acum
		web = self.ales["web"]
		self.fir(lambda: evenimente(cere(web, "/web/epgservice?sRef=" + quote(ref))), self.importa)
		self.ghidul_listelor()


def leaga(sesiune, anunta):
	"""once, from plugin.py, when tuner.so is there (HDS_DEMUX): without it a channel of type 1 cannot play"""
	from enigma import iPlayableService
	from Screens import Satconfig
	from . import plugin
	leaga.retea = r = Retea(sesiune, anunta)
	plugin.listaTunerelor()		# its row for "no tuner" must be under ours, not over
	plugin.CU_TUNER = tuple(x for x in plugin.CU_TUNER if x != "hds_tuner_rezerva")		# the address of a receiver may also be written by hand there
	c = Satconfig.NimSelection
	randuri, ok, facut = c.updateList, c.okbuttonClick, c.__init__

	def updateList(self, *a):
		randuri(self, *a)
		if type(self) is not c:
			return
		vechi = [x for x in self.list if x[0] != "hds_android"]		# the row that says there is no tuner
		if not any(x[0] == "hds_tuner_rezerva" for x in vechi):
			from Components import HdsTunerRezerva
			vechi.append(("hds_tuner_rezerva", _("Tuner de rezervă din rețea"), HdsTunerRezerva.stareScurta(), None))
		k = sum(x[3] is not None for x in vechi)		# after the tuners of its own
		self.list = vechi[:k] + r.randuri() + vechi[k:]
		self["nimlist"].setList(self.list)
		if "key_green" in self:
			self["key_green"].setText(_("Selectează"))

	def okbuttonClick(self):
		x = self["nimlist"].getCurrent()
		if not x or x[0] != "hds_retea":
			return ok(self)
		if x[4]:
			r.alege(x[4])
		else:
			r.cauta()
			self.updateList()

	def __init__(self, *a, **k):
		if not r.gasite or r.cand is None or time.monotonic() - r.cand > 60:
			r.cauta()
		facut(self, *a, **k)
		if type(self) is c:
			self["key_green"].setText(_("Selectează"))
			r.ecrane.append(self.updateList)
			self.onClose.append(lambda: r.ecrane.remove(self.updateList))
	c.updateList, c.okbuttonClick, c.__init__ = updateList, okbuttonClick, __init__

	def eveniment(ev):
		if ev == iPlayableService.evStart:
			r.canal_nou()
	sesiune.nav.event.append(eveniment)
	mesaj(sesiune, r)
	adapteaza_lista(r)
	if not os.environ.get("HDS_TELEVIZOR_FALS"):
		r.verifica()
