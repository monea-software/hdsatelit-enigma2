# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTunerCautaRetea.py (TRD1212A, 12.12.2026, requested by Eduard): when no local tuner can receive the channel (no local tuner
# exists, it is busy, or it is not set for the channel's satellite), the image searches ALONE in the local network for tuners of other
# receivers and, when it finds one that can receive the signal, it asks only once: "I found the
#   receiver tuner <name> (<model>) on the network, which can receive the signal. Do you use it?" with Yes / No /
# Don't ask again. On Yes, the found receiver becomes "Network fallback tuner" (Components/HdsTunerRezerva.py: the channel comes
# through the 8001 stream of the receiver, without PIN and without reboot) and the channel starts immediately. It works the
# same on receivers and in HD Satelit Windows / Linux / OS (same image).
#
# FINDING, three ways (a single search on a thread, at most once per VECHIME_S):
#  - HdsTunerRetea plugin servers (39715 port): UDP question "HDSTR?" (broadcast), the "HDSTR!" response has the model, tuners
#    (type, state) and, from the 0.1.5 plugin, the orbital positions set on each tuner (`sateliti`): only this way is it known for sure
#    that the tuner can receive a satellite;
#  - stream servers of other receivers (mDNS _e2stream._tcp, Components/HdsTunerRezerva.py), with the model and tuners from
#    OpenWebif (/api/deviceinfo); without our plugin, only cable and terrestrial can be asserted (tuner type), never the satellite
#    (it is not known what satellite it has set);
#  - SAT>IP servers (SSDP): they are found and written to the log, but NOT offered: the image has no SAT>IP client (rtsp),
#    so it cannot use their tuner.
#
# Setting (Network fallback tuner, setup.xml): config.usage.hds_cauta_tuner_retea, enabled by default; "Don't ask again" disables
# it. "No" does not ask again for the same receiver for PAUZA_NU_S. Never a question if the fallback is already chosen.
#
# The module imports nothing from enigma2 on load: PC tests use it directly.

import json
import socket
import threading
import time

PORT_PLUGIN = 39715
PORT_FLUX = 8001
TERMEN_UDP_S = 1.2
TERMEN_HTTP_S = 1.0
VECHIME_S = 60.0        # a search newer than this is not redone
PAUZA_NU_S = 1800.0     # after "No" it does not ask again for the same receiver
SSDP = ("239.255.255.250", 1900)
ST_SATIP = "urn:ses-com:device:SatIPServer:1"

CODURI_CAUTARE = ("fara_tuner", "tuner_nesetat", "multistream_fara_tuner", "fara_tuner_tip")   # verdict codes from HdsEcranNegru (fara_tuner_tip: FAL1612K, no terrestrial/cable tuner at all)
FEL_SATELIT, FEL_CABLU, FEL_TERESTRU = "s", "c", "t"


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
	print("[HdsTunerCautaRetea] %s" % text)


T_INTREBARE = N_("Am găsit tunerul receptorului %s (%s) în rețea, care poate recepționa semnalul. Îl folosești?")
T_INTREBARE_FARA_MODEL = N_("Am găsit tunerul receptorului %s în rețea, care poate recepționa semnalul. Îl folosești?")
T_DA = N_("Da")
T_NU = N_("Nu")
T_NU_MAI = N_("Nu mai întreba")
T_TITLU = N_("Tuner găsit în rețea")


# ------------------------------------------------------------------ matching the tuner with the channel

def feluri_din_tip(tip):
	""""DVB-S2X" -> {"s"}, "DVB-C" -> {"c"}, "DVB-C/T" and "DVB-C,T/T2" -> {"c", "t"}; ATSC, ISDB, unknown -> set()."""
	t = str(tip or "").upper().replace(" ", "")
	if t in ("S", "C", "T"):
		return {t.lower()}
	if not t.startswith("DVB-"):
		return set()
	rez = set()
	for parte in t[4:].replace(",", "/").split("/"):
		if parte[:1] in ("S", "C", "T"):
			rez.add(parte[:1].lower())
	return rez


def felul_tunerului(tip):
	"""First type of the type ("s", "c", "t") or ""."""
	f = feluri_din_tip(tip)
	for x in (FEL_SATELIT, FEL_CABLU, FEL_TERESTRU):
		if x in f:
			return x
	return ""


def feluri_tuner(t):
	"""Types that a tuner can receive from the plugin response (type and, for multi-type tuners, all modes)."""
	rez = set()
	for tip in [t.get("tip")] + list(t.get("moduri") or []):
		rez |= feluri_din_tip(tip)
	return rez


def tuner_potrivit(t, fel, orbital=None):
	"""The `t` tuner (from the plugin response) can receive the channel type `fel` (and from satellite `orbital`, in tenths of a
	degree, as enigma2 has it): 0 = no, 1 = yes. On satellite, the position is required to be in `sateliti` (plugin 0.1.5)."""
	if fel not in feluri_tuner(t):
		return False
	if fel == FEL_SATELIT:
		sat = t.get("sateliti")
		if orbital is None or not isinstance(sat, list) or not sat:
			return False       # without the list, nothing is asserted (old plugin or unset tuner)
		return int(orbital) in [int(x) for x in sat]
	return True


def _rang_stare(stare):
	return {"liber": 0, "ocupat": 1, "retea": 2}.get(stare, 1)


def potrivire(cand, fel, orbital=None):
	"""(can, rank) for a found receiver: can = has a tuner that receives the channel; low rank = better (free tuner)."""
	if cand.get("sursa") == "satip":
		return False, 9          # without SAT>IP client it is not used
	tunere = cand.get("tunere") or []
	pot = [t for t in tunere if tuner_potrivit(t, fel, orbital)]
	if pot:
		return True, min(_rang_stare(t.get("stare")) for t in pot)
	if cand.get("sursa") == "flux" and fel in (FEL_CABLU, FEL_TERESTRU):
		# without our plugin: tuner type from OpenWebif is enough for cable and terrestrial
		if any(fel in feluri_tuner(t) for t in tunere):
			return True, 3
	return False, 9


def alege(candidati, fel, orbital=None, ignorate=(), proprii=()):
	"""The best receiver that can receive the channel, or None. `ignorate` = addresses that were recently told "No"."""
	bune = []
	for c in candidati:
		ip = c.get("ip")
		if not ip or ip in ignorate or ip in proprii:
			continue
		poate, rang = potrivire(c, fel, orbital)
		if poate:
			bune.append((rang, 0 if c.get("sursa") == "plugin" else 1, c.get("nume") or "", c))
	if not bune:
		return None
	bune.sort(key=lambda x: x[:3])
	return bune[0][3]


# ------------------------------------------------------------------ search

def _tinte_difuzare(adrese_locale=None):
	"""Broadcast addresses: 255.255.255.255 and x.y.z.255 for each IPv4 address of the receiver."""
	tinte = ["255.255.255.255"]
	try:
		if adrese_locale is None:
			from Components import HdsAparateRetea as A
			adrese_locale = A._adrese_locale()
		for ip in adrese_locale or []:
			p = ip.split(".")
			if len(p) == 4 and not ip.startswith("127."):
				d = ".".join(p[:3] + ["255"])
				if d not in tinte:
					tinte.append(d)
	except Exception:
		pass
	return tinte


def cere_plugin(fabrica_soclu=None, tinte=None, termen=TERMEN_UDP_S, ceas=None, port=PORT_PLUGIN):
	"""UDP question of the HdsTunerRetea plugin: list of receivers that respond, [{"ip", "name", "model", "tuners", "server_id",
	"source": "plugin", "url"}]. Responses without the correct format are skipped."""
	fabrica = fabrica_soclu or socket.socket
	ceas = ceas or time.time
	s = fabrica(socket.AF_INET, socket.SOCK_DGRAM)
	rez, vazute = [], set()
	try:
		try:
			s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
		except Exception:
			pass
		cerere = b"HDSTR?" + json.dumps({"v": 1, "cerere": int(ceas() * 1000) & 0x7FFFFFFF}).encode("ascii")
		for t in (tinte if tinte is not None else _tinte_difuzare()):
			try:
				s.sendto(cerere, (t, port))
			except Exception:
				pass
		sfarsit = ceas() + termen
		while True:
			ramas = sfarsit - ceas()
			if ramas <= 0:
				break
			try:
				s.settimeout(ramas)
				date, (ip, _p) = s.recvfrom(4096)
			except Exception:
				break
			if not date.startswith(b"HDSTR!"):
				continue
			try:
				j = json.loads(date[6:].decode("utf-8"))
			except Exception:
				continue
			if not isinstance(j, dict) or not j.get("server_pornit", True):
				continue
			adresa = j.get("ip") if isinstance(j.get("ip"), str) and j.get("ip") else ip
			if adresa in vazute:
				continue
			vazute.add(adresa)
			rez.append({"ip": adresa, "nume": str(j.get("nume") or adresa), "model": _model(j), "tunere": list(j.get("tunere") or []),
				"server_id": str(j.get("server_id") or ""), "sursa": "plugin", "url": "http://%s:%d" % (adresa, PORT_FLUX)})
	finally:
		try:
			s.close()
		except Exception:
			pass
	return rez


def _model(j):
	marca, model = str(j.get("marca") or "").strip(), str(j.get("model") or "").strip()
	if marca and model and not model.lower().startswith(marca.lower()):
		return "%s %s" % (marca, model)
	return model or marca


def _http_json(ip, cale, termen=TERMEN_HTTP_S, port=80):
	import urllib.request
	try:
		with urllib.request.urlopen("http://%s:%d%s" % (ip, port, cale), timeout=termen) as r:
			return json.loads(r.read(65536).decode("utf-8", "replace"))
	except Exception:
		return None


def deviceinfo(ip, http_json=None):
	"""Model and tuners from OpenWebif (/api/deviceinfo) of a receiver: ({"model", "tuners": [{"type", "name", "state"}]}). Without
	OpenWebif: ({"model": "", "tuners": []})."""
	j = (http_json or _http_json)(ip, "/api/deviceinfo")
	if not isinstance(j, dict):
		return {"model": "", "tunere": []}
	tunere = []
	for t in j.get("tuners") or []:
		if isinstance(t, dict):
			tip = t.get("type") or t.get("name") or ""
			# "Tuner A: DVB-S2" or "DVB-S2": type is the last word with a dash
			cuvinte = [c.strip(" ,;:()") for c in str(tip).replace(":", " ").split()]
			gasit = next((c for c in reversed(cuvinte) if c.upper().startswith("DVB") and feluri_din_tip(c)), "")
			tunere.append({"tip": gasit or str(tip), "nume": str(t.get("name") or ""), "stare": "necunoscut"})
		elif isinstance(t, str):
			tunere.append({"tip": t, "nume": t, "stare": "necunoscut"})
	marca, model = str(j.get("brand") or "").strip(), str(j.get("model") or "").strip()
	return {"model": ("%s %s" % (marca, model)).strip() if marca and not model.lower().startswith(marca.lower()) else (model or marca),
		"tunere": tunere}


def cere_flux(receptoare_mdns, proprii=(), vazute=(), http_json=None):
	"""Receivers with stream server (HdsTunerRezerva.Cautare) that do not respond to our plugin, completed from OpenWebif."""
	rez = []
	for r in receptoare_mdns or []:
		ip = r.get("ip")
		if not ip or ip in proprii or ip in vazute:
			continue
		info = deviceinfo(ip, http_json)
		rez.append({"ip": ip, "nume": str(r.get("nume") or ip), "model": info["model"], "tunere": info["tunere"],
			"server_id": "", "sursa": "flux", "url": "http://%s:%d" % (ip, int(r.get("port") or PORT_FLUX))})
	return rez


def cere_satip(fabrica_soclu=None, termen=TERMEN_UDP_S, ceas=None):
	"""SAT>IP servers (SSDP M-SEARCH): [{"ip", "name": "", "source": "satip"}]. Found only to be written to the log."""
	fabrica = fabrica_soclu or socket.socket
	ceas = ceas or time.time
	s = fabrica(socket.AF_INET, socket.SOCK_DGRAM)
	rez, vazute = [], set()
	try:
		cerere = ("M-SEARCH * HTTP/1.1\r\nHOST: %s:%d\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\nST: %s\r\n\r\n" % (SSDP[0], SSDP[1], ST_SATIP)).encode("ascii")
		try:
			s.sendto(cerere, SSDP)
		except Exception:
			return rez
		sfarsit = ceas() + termen
		while True:
			ramas = sfarsit - ceas()
			if ramas <= 0:
				break
			try:
				s.settimeout(ramas)
				date, (ip, _p) = s.recvfrom(4096)
			except Exception:
				break
			text = date.decode("latin-1", "replace")
			if ST_SATIP.lower() in text.lower() and ip not in vazute:
				vazute.add(ip)
				rez.append({"ip": ip, "nume": "", "model": "", "tunere": [], "server_id": "", "sursa": "satip", "url": ""})
	finally:
		try:
			s.close()
		except Exception:
			pass
	return rez


def cauta(proprii=(), receptoare_mdns=None, **extra):
	"""A full search: plugin, then stream servers (without those already found), then SAT>IP. Without throwing errors."""
	gasite = []
	try:
		gasite += [c for c in cere_plugin(**extra.get("plugin", {})) if c["ip"] not in proprii]
	except Exception as e:
		_jurnal("pluginul: %r" % (e,))
	try:
		gasite += cere_flux(receptoare_mdns, proprii, [c["ip"] for c in gasite], extra.get("http_json"))
	except Exception as e:
		_jurnal("fluxul: %r" % (e,))
	try:
		for c in cere_satip(**extra.get("satip", {})):
			if c["ip"] not in proprii and c["ip"] not in [g["ip"] for g in gasite]:
				_jurnal("SAT>IP gasit la %s: nefolosit (imaginea nu are client SAT>IP)" % c["ip"])
	except Exception as e:
		_jurnal("SAT>IP: %r" % (e,))
	return gasite


# ------------------------------------------------------------------ the question

def text_intrebare(c):
	"""Question text for the found receiver `c` (translated)."""
	nume = c.get("nume") or c.get("ip") or ""
	model = c.get("model") or ""
	if model and model.lower() != nume.lower():
		return _t(T_INTREBARE) % (nume, model)
	return _t(T_INTREBARE_FARA_MODEL) % nume


class Cautator(object):
	"""Auto-search status. For testing: search (search function), show (display prompt), clock, setting (function
	that indicates if search is on), stop (stop setting), alege_rezerva (set receiver as backup), restart
	(restart channel), own (receiver addresses), pe_loc (tests: wireless)."""

	def __init__(self, cauta=None, arata=None, ceas=None, setare=None, opreste=None, alege_rezerva=None, reporneste=None,
			proprii=None, pe_loc=False, rezerva_pornita=None):
		self.cauta = cauta or _cauta_reala
		self.arata = arata or _arata_real
		self.ceas = ceas or time.time
		self.setare = setare or _setare_pornita
		self.opreste = opreste or _opreste_setarea
		self.alege_rezerva = alege_rezerva or _alege_rezerva
		self.reporneste = reporneste or _reporneste
		self.proprii = proprii or _proprii
		self.rezerva_pornita = rezerva_pornita or _rezerva_pornita
		self.pe_loc = pe_loc
		self._zavor = threading.Lock()
		self.lucreaza = False
		self.intreaba = False       # a question is on screen
		self.curenta = None         # {"text", "when", "session", "sref", "close"} while the question is on screen (TV and web)
		self.ultima = None          # time of last search
		self.nu_pana = {}           # ip -> time until it is no longer asked
		self.jurnal = []

	def la_verdict(self, session, cod, sref, fel, orbital=None):
		"""Called from the black screen tracker at every verdict (often): starts search only when needed. True
		when a search has started."""
		if cod not in CODURI_CAUTARE or not sref or fel not in (FEL_SATELIT, FEL_CABLU, FEL_TERESTRU):
			return False
		with self._zavor:
			if self.lucreaza or self.intreaba:
				return False
			acum = self.ceas()
			if self.ultima is not None and acum - self.ultima < VECHIME_S:
				return False
			try:
				if not self.setare() or self.rezerva_pornita():
					return False
			except Exception:
				return False
			self.lucreaza = True
			self.ultima = acum
		if self.pe_loc:
			self._lucreaza(session, sref, fel, orbital)
		else:
			threading.Thread(target=self._lucreaza, args=(session, sref, fel, orbital), name="hds-cauta-tuner").start()
		return True

	def _lucreaza(self, session, sref, fel, orbital):
		try:
			proprii = list(self.proprii())
			gasite = self.cauta(proprii)
			acum = self.ceas()
			ignorate = [ip for ip, pana in self.nu_pana.items() if pana > acum]
			c = alege(gasite, fel, orbital, ignorate, proprii)
			self.jurnal.append((len(gasite), c.get("ip") if c else None))
			if c is None:
				_jurnal("niciun tuner din retea care poate primi %s (%d receptoare gasite)" % (sref, len(gasite)))
				return
			with self._zavor:
				if self.intreaba:
					return
				self.intreaba = True
			text = text_intrebare(c)
			q = {"text": text, "cand": c, "session": session, "sref": sref, "inchide": None}
			self.curenta = q
			dlg = self.arata(session, text, lambda r: self.raspuns(r, c, session, sref, q))
			q["inchide"] = getattr(dlg, "close", None) if dlg is not None else None
		finally:
			with self._zavor:
				self.lucreaza = False

	def raspuns(self, r, c, session, sref, q=None):
		"""r: "yes" | "no" | "nu_mai" (or None on close = No). Only the first response (TV or web) counts."""
		with self._zavor:
			if q is not None and self.curenta is not q:
				return
			self.curenta = None
			self.intreaba = False
		if r == "da":
			_jurnal("Da: %s (%s) devine tunerul de rezerva din retea" % (c.get("nume"), c.get("ip")))
			self.alege_rezerva(c)
			self.reporneste(session)
		elif r == "nu_mai":
			_jurnal("Nu mai intreba: cautarea automata oprita")
			self.opreste()
		else:
			self.nu_pana[c.get("ip")] = self.ceas() + PAUZA_NU_S


	def intrebare_curenta(self):
		"""Question on screen for web: {"text", "responses": [{"id", "text"}]} or None."""
		q = self.curenta
		if not q:
			return None
		return {"text": q["text"], "raspunsuri": [{"id": "retea_da", "text": _t(T_DA)}, {"id": "retea_nu", "text": _t(T_NU)},
			{"id": "retea_nu_mai", "text": _t(T_NU_MAI)}]}

	def raspunde_web(self, fapta):
		"""Response given from web: (HTTP code, message). Also closes the question on TV."""
		q = self.curenta
		if not q:
			return 409, _t("Nicio întrebare despre tunere din rețea nu e pe ecran acum.")
		r = {"retea_da": "da", "retea_nu": "nu", "retea_nu_mai": "nu_mai"}.get(fapta)
		if r is None:
			return 400, _t("Răspunsul nu e cunoscut.")
		inchide = q.get("inchide")
		if inchide is not None:
			try:
				inchide(None)       # close the window on TV; the response is given by the call below, only once
			except Exception:
				pass
		self.raspuns(r, q["cand"], q["session"], q["sref"], q)
		return 200, {"da": _t("Tunerul din rețea e folosit acum."), "nu": _t("Bine, nu îl folosesc."),
			"nu_mai": _t("Bine, nu mai caut tunere în rețea.")}[r]


# ------------------------------------------------------------------ links with enigma2 (not touched during tests)

def _proprii():
	try:
		from Components import HdsTunerRezerva as R
		return R._adrese_proprii()
	except Exception:
		return []


def _cauta_reala(proprii):
	mdns = []
	try:
		from Components import HdsTunerRezerva as R
		R.cautare().porneste(pe_loc=True)       # search thread is already ours
		mdns = R.cautare().rezultat()["receptoare"]
	except Exception as e:
		_jurnal("mDNS: %r" % (e,))
	return cauta(proprii, mdns)


def _config():
	from Components.config import config
	return config


def _setare_pornita():
	try:
		return bool(_config().usage.hds_cauta_tuner_retea.value)
	except Exception:
		return False


def _rezerva_pornita():
	try:
		from Components import HdsTunerRezerva as R
		return bool(R.urlFolosit())
	except Exception:
		return False


def _opreste_setarea():
	try:
		el = _config().usage.hds_cauta_tuner_retea
		el.value = False
		el.save()
	except Exception as e:
		_jurnal("oprirea setarii: %r" % (e,))


def _alege_rezerva(c):
	"""Set the found receiver as network reserve tuner (same settings row as the user's choice)."""
	from Components import HdsTunerRezerva as R
	u = _config().usage
	url = c.get("url") or ""
	el = u.hds_tuner_rezerva
	el.setChoices(R.alegeri([{"url": url, "nume": c.get("nume") or "", "gazda": c.get("ip") or "", "ip": c.get("ip") or "",
		"port": PORT_FLUX}], url, u.remote_fallback.value), default=R.OPRIT)
	el.value = url
	el.save()       # notifier also writes the OE-Alliance name and links the zap (HdsTunerRezerva._schimbat)
	R._schimbat()


def _reporneste(session):
	"""The channel on screen starts again, now through the network tuner (Navigation.playServiceUltima is linked to _schimbat)."""
	try:
		nav = session.nav
		ref = nav.getCurrentlyPlayingServiceReference()
		if ref is not None:
			nav.playService(ref)
	except Exception as e:
		_jurnal("repornirea canalului: %r" % (e,))


def _arata_real(session, text, la_raspuns):
	"""Question on screen, on enigma2 thread: Yes / No / Don't ask again (No and closing with Exit). Returns an object
	with close() (window), so the web response can close it; window appears after the enigma2 thread opens it."""
	class Maner(object):
		dlg = None

		def close(self, valoare=None):
			from twisted.internet import reactor
			if self.dlg is not None:
				reactor.callFromThread(self.dlg.close, valoare)

	maner = Maner()

	def pe_fir_e2():
		try:
			from Screens.MessageBox import MessageBox
			lista = [(_t(T_DA), "da"), (_t(T_NU), "nu"), (_t(T_NU_MAI), "nu_mai")]
			maner.dlg = session.openWithCallback(la_raspuns, MessageBox, text, MessageBox.TYPE_YESNO, list=lista, default=True,
				title=_t(T_TITLU))
		except Exception as e:
			_jurnal("intrebarea: %r" % (e,))
			la_raspuns(None)
	try:
		from twisted.internet import reactor
		reactor.callFromThread(pe_fir_e2)
	except Exception:
		pe_fir_e2()
	return maner


_CAUTATOR = []


def cautator():
	if not _CAUTATOR:
		_CAUTATOR.append(Cautator())
	return _CAUTATOR[0]


def intrebare_curenta():
	return cautator().intrebare_curenta()


def raspunde_web(fapta):
	return cautator().raspunde_web(fapta)


def laVerdict(session, verdict, d):
	"""Called from HdsEcranNegru.Tracker.calculates with the verdict and channel snapshot. Does not throw errors."""
	try:
		if not verdict or verdict.get("cod") not in CODURI_CAUTARE:
			return False
		sref = d.get("ref")
		fel = d.get("fel")
		orbital = None
		if fel == FEL_SATELIT:
			from Components import HdsLocul
			orbital = HdsLocul.orbitalDinReferinta(sref)
		return cautator().la_verdict(session, verdict["cod"], sref, fel, orbital)
	except Exception as e:
		_jurnal("verdictul: %r" % (e,))
		return False


def initConfig():
	"""config.usage.hds_cauta_tuner_retea (setup.xml, under Network fallback tuner): enabled by default."""
	try:
		from Components.config import config, ConfigYesNo
		try:
			config.usage.hds_cauta_tuner_retea
		except (KeyError, AttributeError):
			config.usage.hds_cauta_tuner_retea = ConfigYesNo(default=True)
	except Exception as e:
		_jurnal("setarea: %r" % (e,))
