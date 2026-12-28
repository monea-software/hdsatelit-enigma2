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
No text of its own: every phrase is one the image already has in all languages. Without Enigma2 it can be tried on the PC (proba-retea.py)."""
import json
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
			are.add((int(p[0], 16), int(p[2], 16), int(p[3], 16), int(p[1], 16)))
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
				nume.setdefault(k, x)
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

def scurt(c):
	"""what stands under the name: the model and the kinds of its tuners, each once"""
	feluri = []
	for t in c.get("tunere") or []:
		x = str(t.get("tip") or "").strip()
		if x and x not in feluri:
			feluri.append(x)
	return ", ".join(x for x in [c.get("model") or ""] + feluri if x) or c.get("ip") or ""


def caut():
	"""the receivers of the house, with their models and tuners (the image's own search); on a thread, ~3 s"""
	from Components import HdsTunerCautaRetea as C
	return [c for c in C._cauta_reala(C._proprii()) if c.get("url")]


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
			for e in list(self.ecrane):
				e()
			if gata:
				gata()
		self.fir(lambda: caut(), terminat)

	def randuri(self):
		"""the rows of the list of the tuners"""
		from Components import HdsTunerRezerva as Z
		r, ip = [], self.ales.get("ip")
		gasite = list(self.gasite)
		if ip and ip not in [c["ip"] for c in gasite]:
			gasite.insert(0, dict(self.ales))
		for c in gasite:
			t = scurt(c)
			if c["ip"] == ip:
				t = "%s. %s" % (t, _("Tunerul din rețea e folosit acum."))
			r.append(("hds_retea", c.get("nume") or c["ip"], t, None, c))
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
			return scrie(toate, self.dosar) + ([x[2] for x in toate],)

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
			self.ales = {"nume": c.get("nume"), "ip": c["ip"], "web": web, "url": c["url"], "model": c.get("model"), "tunere": c.get("tunere"), "buchete": buchete}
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
		"""At the start: the receiver may have another address now. It is searched for by its name, nobody has to choose again."""
		if not self.ales:
			return
		from Components import HdsTunerRezerva as Z

		def raspunde():
			g = self.ales["url"].split("://", 1)[1]
			return Z._conecteaza(g.rsplit(":", 1)[0], g.rsplit(":", 1)[1])

		def raspuns(da):
			if da is True:
				return self.ghidul_listelor()

			def gasit():
				c = next((x for x in self.gasite if x.get("nume") == self.ales.get("nume")), None)
				if c and c["ip"] != self.ales["ip"]:
					spune("the receiver has another address")
					self.ales.update(ip=c["ip"], web=c.get("web") or c["ip"], url=c["url"])
					pune(self.cale, json.dumps(self.ales))
					self.rezerva(c["url"])
				if c:
					self.ghidul_listelor()
			self.cauta(gasit)
		self.fir(raspunde, raspuns)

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
		if r.cand is None or time.monotonic() - r.cand > 60:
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
	r.verifica()
