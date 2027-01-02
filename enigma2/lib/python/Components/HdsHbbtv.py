# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HbbTV on the played channel: applications announced by the AIT read by the core (lib/dvb/pmt.cpp with lib/dvb/hdsait.cpp)
and the application started by the RED key. Nothing on screen here: the red sign in the bar is drawn by the
skin (Components/Converter/HdsCommon.hbbtv_rosu -> arata_semn), and startup on RED is in Components/HdsHbbtvPornire.py.

SETTING THE SIGN (semn_rosu_pornit): config.plugins.hdsnavigator.hbbtv_semn, "Red sign HbbTV in bar" in Settings
> Internet Sources > Web navigator settings (HbbTV runs in the same navigator), enabled by default. Above it the
main setting "HbbTV" (hbbtv_pornit, 0.2.8): disabled, no sign is shown and nothing starts.

SOURCE (iServiceInformation, only on played channel, not in recordings and file playback):
  sAITPID AIT PID in PMT: -1 unread PMT (or cached program), 0 no HbbTV AIT, otherwise the PID; sHBBTVAit
  getInfoObject -> {"pid", "version", "applications": [...]}: AIT read on that PID (version -1 while unread),
                 with texts as bytes (names with DVB encoding prefix); evHBBTVInfo
  event on a new, changed (different version), or disappeared AIT (AIT PID removed from PMT). Same
applications, from raw sections: Components/HdsAnalizaFlux.citeste_ait (same reading rules, same dictionary
after ait_text), so the rest of the module has a single application format: "org", "id", "code", "name", "language",
"address", "path", "priority", "visibility", "bound", "profiles", "labels", "transports", "usage",
"limits", "ages".

CHOICE AT RED (aplicatie_rosu): AUTOSTART application with the highest priority, otherwise PRESENT with the highest priority;
in case of a tie, the first from AIT. KILL, DISABLED and other codes are not chosen. The requested profile and version do
not stop the choice here: summary() tells them (versiune_ceruta, supported), and the startup decides.

ADDRESS (url_complet): first address of the first HTTP transport + path from simple_application_location; a path that
is already a full address remains as is. The address is read as in the navigator (normalizeaza_adresa): HGTV on 19,2E has
in AIT "http:/de.container.enhanced.live/hgtv/" (a single slash), which the navigator opens as "http://...".
numai_carusel: application has only carousel transport (DSM-CC), without HTTP.

CHANNEL BASE (grupa_ap, hb_din_stare; notes them Components/HdsCulegereCanale.py): group "ap" = [applications to start,
autostart 0/1, transport of the application from RED "h" / "c" / "hc", AIT version, base address without parameters,
name, list]; "hb" = 1 only when the read AIT has an application to start, 0 only when the PMT does not have AIT
HbbTV. List (lista_baza, only when AIT has applications to start) = each AUTOSTART or PRESENT application, the one from
RED first, then in the order from AIT: [code, organisation_id, application_id, its transport, full startup address
(url_complet, with parameters), address length when cut at MAX_URL_BAZA (0 = full), name]; at most MAX_APLICATII_BAZA
and at most MAX_LISTA_BAZA bytes in the form written in the base (ensure_ascii), cut from the tail. The
list has fewer elements than the first field of the group = cut.

CHANNEL STATE (Tracker): played channel events (from unified collection, Components/HdsCulegereCanale.py, which is
the only listener on nav.event; or directly from nav.event, with pe_nav=True) keep state() up to date, and listeners
(asculta) are called on every change. The upper part is clean (without enigma), so it is tested on PC
(test_hbbtv_ait.py)."""

from __future__ import absolute_import

import io
import json
import os
import re

COD_AUTOSTART, COD_PRESENT, COD_DESTROY, COD_KILL, COD_DISABLED = 0x01, 0x02, 0x03, 0x04, 0x07
PROTOCOL_CARUSEL, PROTOCOL_HTTP = 0x0001, 0x0003
TIP_HBBTV = 0x0010
# HbbTV 1.5 (ETSI TS 102 796 V1.2.1): version declared by the navigator up to HTML5 with video
VERSIUNE_SUSTINUTA = (1, 2, 1)
# HbbTV part of the User-Agent header: HbbTV/<spec_version> (<capabilities>; <manufacturer>; <model>;
# <soft_version>; <board_version>; <reserved>) (ETSI TS 102 796 V1.2.1, chap. 7.3.2.4); HbbTV 1.5 = V1.2.1
AGENT_SABLON = "HbbTV/%d.%d.%d (%s; %s; %s; %s; ; )"
# family format (ETSI TS 102 796 V1.4.1, chap. 7.3.2.4): ... <board_version>; <family>; <reserved>)
AGENT_SABLON_FAMILIE = "HbbTV/%d.%d.%d (%s; %s; %s; %s; %s; %s;)"
MAX_ADRESA_BAZA = 120
MAX_NUME_BAZA = 32
# application list of the ap group: how many applications, how long an address (site length), how many bytes the whole list
MAX_APLICATII_BAZA = 16
MAX_URL_BAZA = 500
MAX_LISTA_BAZA = 2048
CITIRE_MS = 300

_ADRESA_INTREAGA = ("http://", "https://", "dvb://")
# "http:" or "https:" followed by any number of "/" or "\" (and zero), then host: form corrected by the navigator
_SCHEMA_WEB = re.compile(r"^(https?):[/\\]*(?=[^/\\\s])", re.I)


def _jurnal(text):
	print("[HdsHbbtv] %s" % text)


def hbbtv_pornit(config=None):
	"""Main setting "HbbTV" (config.plugins.hdsnavigator.hbbtv, 0.2.8: user can turn off HbbTV completely if they feel
	it burdens the receiver), ENABLED by default. Disabled: no red sign, RED and Portal start
	nothing, automatic startup does not occur, and the core no longer reads the AIT (lib/service/servicedvb.cpp no longer requests
	the filter). When the setting does not exist or cannot be read: enabled, like default. HBC1112A:
	in interface safe mode (HDS_MOD_SIGUR=1, after 5 crashes in 10 minutes) HbbTV is always disabled, and when the key is
	missing from the interface (HdsNavigator plugin not loaded) the user choice is read from the settings file, just
	like the core (lib/dvb/hdshbbtvpermis.h); previously a missing key meant enabled, even if the user had turned it off."""
	if _mod_sigur():
		return False
	try:
		if config is None:
			from Components.config import config
		value = config.plugins.hdsnavigator.hbbtv.value
	except Exception:
		value = None
	if value is None or value == "":
		return _din_settings() is not False
	if isinstance(value, str):
		return value.strip().lower() not in _OFF_VALUES
	return bool(value)


def _mod_sigur():
	return os.environ.get("HDS_MOD_SIGUR") == "1"


CALE_SETARI = "/etc/enigma2/settings"
CHEIE_SETARE = "config.plugins.hdsnavigator.hbbtv"
_OFF_VALUES = ("false", "no", "0", "off")


def _din_settings(cale=None):
	"""Choice from the settings file: False (disabled), True (enabled) or None (key not written or file unreadable); the
	last appearance of the key matters (same rule as hdshbbtvpermis::dinSettings)."""
	rez = None
	try:
		with io.open(cale or CALE_SETARI, "r", encoding="utf-8", errors="replace") as f:
			text = f.read(2 * 1024 * 1024)
	except (IOError, OSError):
		return None
	prefix = CHEIE_SETARE + "="
	for rand in text.split("\n"):
		if rand.startswith(prefix):
			rez = rand[len(prefix):].strip().lower() not in _OFF_VALUES
	return rez


def semn_rosu_pornit(config=None):
	"""Red sign setting in bar (config.plugins.hdsnavigator.hbbtv_semn, created by
	Plugins/Extensions/HdsNavigator/setari.py on startup). While setting does not exist: enabled, like default."""
	try:
		if config is None:
			from Components.config import config
		return bool(config.plugins.hdsnavigator.hbbtv_semn.value)
	except Exception:
		return True


def _flux():
	"""Components/HdsAnalizaFlux (DVB texts and application dictionary), imported as needed."""
	try:
		from Components import HdsAnalizaFlux as A
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		import HdsAnalizaFlux as A
	return A


def _int(v, implicit=-1):
	return v if isinstance(v, int) and not isinstance(v, bool) else implicit


def _octeti(v):
	if isinstance(v, (bytes, bytearray)):
		return bytes(v)
	if isinstance(v, str):
		return v.encode("latin-1", "replace")
	return b""


# ---------------------------------------------------------------- applications in kernel

def _transport_nucleu(t):
	if not isinstance(t, dict):
		return None
	return {"protocol": _int(t.get("protocol"), 0), "eticheta": _int(t.get("eticheta"), 0),
		"la_distanta": _int(t.get("la_distanta"), 0), "onid": _int(t.get("onid"), 0), "tsid": _int(t.get("tsid"), 0),
		"sid": _int(t.get("sid"), 0), "tag": _int(t.get("tag")),
		"adrese": [_octeti(x) for x in (t.get("adrese") or ())][:8],
		"extensii": [_octeti(x) for x in (t.get("extensii") or ())][:8]}


def _aplicatie_nucleu(a):
	if not isinstance(a, dict):
		return None
	rez = {"org": _int(a.get("org"), 0), "id": _int(a.get("id"), 0), "cod": _int(a.get("cod"), 0),
		"prioritate": _int(a.get("prioritate")), "vizibilitate": _int(a.get("vizibilitate")),
		"legat": _int(a.get("legat")), "utilizare": _int(a.get("utilizare")),
		"nume": _octeti(a.get("nume")), "limba": _octeti(a.get("limba")), "cale": _octeti(a.get("cale")),
		"profile": [list(p)[:4] for p in (a.get("profile") or ()) if isinstance(p, (list, tuple)) and len(p) >= 4],
		"etichete": [x for x in (a.get("etichete") or ()) if _int(x) >= 0],
		"limite": [_octeti(x) for x in (a.get("limite") or ())],
		"varste": [[_octeti(v[0]), _int(v[1], 0)] for v in (a.get("varste") or ()) if isinstance(v, (list, tuple))
			and len(v) >= 2],
		"transporturi": [x for x in (_transport_nucleu(t) for t in (a.get("transporturi") or ())) if x is not None]}
	return _flux().ait_text(rez)


def din_nucleu(d):
	"""Core dictionary (getInfoObject(sHBBTVAit)) -> {"pid", "version", "applications": [application as in
	HdsAnalizaFlux.citeste_ait]}; any unexpected shape returns an empty list, not an exception."""
	rez = {"pid": -1, "versiune": -1, "aplicatii": []}
	if not isinstance(d, dict):
		return rez
	rez["pid"] = _int(d.get("pid"))
	rez["versiune"] = _int(d.get("versiune"))
	aplicatii = d.get("aplicatii")
	for a in aplicatii if isinstance(aplicatii, (list, tuple)) else ():
		try:
			x = _aplicatie_nucleu(a)
		except Exception as e:
			_jurnal("aplicatia din nucleu: %s" % e)
			x = None
		if x is not None:
			rez["aplicatii"].append(x)
	return rez


def din_sectiuni(sectiuni):
	"""Raw AIT sections (e.g., from a capture) -> same format as din_nucleu: only HbbTV sections without
	test_application_flag, of the same version as the first read, applications in section order (no duplicates)."""
	A = _flux()
	rez = {"pid": -1, "versiune": -1, "aplicatii": []}
	vazute = set()
	for s in sectiuni or ():
		t = A.citeste_ait(s)
		if not t or t["tip"] != TIP_HBBTV or t["test"]:
			continue
		if rez["versiune"] < 0:
			rez["versiune"] = t["versiune"]
		elif t["versiune"] != rez["versiune"]:
			continue
		for a in t["aplicatii"]:
			if (a["org"], a["id"]) not in vazute:
				vazute.add((a["org"], a["id"]))
				rez["aplicatii"].append(a)
	return rez


def din_info(info, info_const):
	"""iServiceInformation of the played channel -> AIT state: {"pid": sAITPID, "version", "applications"}. Read AIT is
	taken only when on the PID from the current PMT (in timeshift PMT belongs to the file, AIT to the live channel)."""
	rez = {"pid": -1, "versiune": -1, "aplicatii": []}
	if info is None or info_const is None or not hbbtv_pornit():
		return rez

	try:
		from Components.HdsDvbIHbbtv import din_info as din_info_ip
		internet = din_info_ip(info, info_const)
		if internet is not None:
			return internet
	except ImportError:
		pass
	w = getattr(info_const, "sAITPID", None)
	if w is None:
		return rez
	try:
		pid = info.getInfo(w)
	except Exception:
		return rez
	rez["pid"] = _int(pid)
	if rez["pid"] <= 0:
		return rez
	w = getattr(info_const, "sHBBTVAit", None)
	try:
		d = info.getInfoObject(w) if w is not None else None
	except Exception:
		d = None
	ait = din_nucleu(d)
	if ait["pid"] == rez["pid"]:
		rez["versiune"], rez["aplicatii"] = ait["versiune"], ait["aplicatii"]
	return rez


# ---------------------------------------------------------------- selection and address

def transporturi(a, protocol):
	return [t for t in (a or {}).get("transporturi") or () if t.get("protocol") == protocol]


def numai_carusel(a):
	return bool(transporturi(a, PROTOCOL_CARUSEL)) and not transporturi(a, PROTOCOL_HTTP)


def normalizeaza_adresa(adresa):
	"""An address from AIT read as by a navigator (WHATWG URL, http and https schemes): spaces and control characters at
	the ends removed, tab, CR and LF removed from anywhere, and after "http:" or "https:" any string of "/" or "\\" becomes
	"//" (some stations write "http:/gazda/..." with a single slash, and the navigator opens it). The scheme is written
	in lowercase. Anything else (dvb://, a relative path) remains as is."""
	if not isinstance(adresa, str) or not adresa:
		return adresa
	u = re.sub(r"[\t\r\n]", u"", adresa).strip(u"".join(chr(i) for i in range(0x21)))
	m = _SCHEMA_WEB.match(u)
	if m is None:
		return u
	return m.group(1).lower() + u"://" + u[m.end():]


def adresa_baza(a):
	"""First address of the first HTTP transport (in order of labels), browser-normalized, or ""."""
	for t in transporturi(a, PROTOCOL_HTTP):
		if t.get("adrese"):
			return normalizeaza_adresa(t["adrese"][0])
	return u""


def url_complet(a):
	"""Startup address of an application via HTTP: URL_base followed by the initial path, glued as they are (ETSI TS 102 809
	chap. 5.3.6), or "" without HTTP transport. A path that is already a full address remains as is. The base (and a
	full path) are read as in the navigator (normalizeaza_adresa): "http:/gazda/" is "http://host/"."""
	baza = adresa_baza(a)
	if not baza:
		return u""
	cale = (a or {}).get("cale") or u""
	if _SCHEMA_WEB.match(cale.lstrip()):
		cale = normalizeaza_adresa(cale)
	if cale.lower().startswith(_ADRESA_INTREAGA):
		return cale
	return baza + cale


def versiune_ceruta(a):
	"""Highest version (major, minor, micro) from application profiles, or None without application_descriptor."""
	v = [tuple(p[1:4]) for p in (a or {}).get("profile") or () if len(p) >= 4]
	return max(v) if v else None


def de_pornit(aplicatii):
	return [a for a in aplicatii or () if a.get("cod") in (COD_AUTOSTART, COD_PRESENT)]


def aplicatie_rosu(aplicatii):
	"""Application starting on RED: AUTOSTART with the highest priority, otherwise PRESENT with the highest priority;
	on a tie, the first one in AIT. None when there is none."""
	for cod in (COD_AUTOSTART, COD_PRESENT):
		alese = [a for a in aplicatii or () if a.get("cod") == cod]
		if alese:
			cea_mai_mare = max(_int(a.get("prioritate")) for a in alese)
			return next(a for a in alese if _int(a.get("prioritate")) == cea_mai_mare)
	return None


def rezumat(stare, versiune_maxima=VERSIUNE_SUSTINUTA):
	"""AIT state of the channel -> {"are_hbbtv": True / False / None, "pid", "version", "applications", "chosen",
	"autostart", "url", "numai_carusel", "versiune_ceruta", "supported"}."""
	st = stare or {}
	pid, versiune = _int(st.get("pid")), _int(st.get("versiune"))
	aplicatii = st.get("aplicatii") or []
	a = aplicatie_rosu(aplicatii)
	ceruta = versiune_ceruta(a) if a else None
	if pid == 0:
		are = False
	elif versiune >= 0:
		are = bool(de_pornit(aplicatii))
	else:
		are = None
	return {"are_hbbtv": are, "pid": pid, "versiune": versiune, "aplicatii": len(de_pornit(aplicatii)), "aleasa": a,
		"autostart": bool(a and a.get("cod") == COD_AUTOSTART), "url": url_complet(a) if a else u"",
		"numai_carusel": numai_carusel(a) if a else False, "versiune_ceruta": ceruta,
		"sustinuta": None if ceruta is None else ceruta <= tuple(versiune_maxima)}


def agent_hbbtv(producator, model, versiune, capabilitati="", placa="", familie=""):
	"""Part HbbTV added to the navigator's User-Agent: declared version is VERSIUNE_SUSTINUTA (HbbTV 1.5), without
	capabilities (+DRM, +PVR, +DL are not in the image), board version and reserved field empty. Fields keep only
	letters, digits, space and . _ + - (without ; and parentheses, which would break the header). With
	`familie`, form with family (AGENT_SABLON_FAMILIE)."""
	def curat(text, implicit):
		t = re.sub(r"[^A-Za-z0-9 ._+-]", "", str(text or ""))
		return " ".join(t.split())[:40] or implicit
	campuri = tuple(VERSIUNE_SUSTINUTA) + (curat(capabilitati, ""), curat(producator, "HD Satelit"),
		curat(model, "receptor"), curat(versiune, "0"))
	fam = curat(familie, "")
	if fam:
		return AGENT_SABLON_FAMILIE % (campuri + (curat(placa, ""), fam))
	return AGENT_SABLON % campuri


def arata_semn(info, info_const, config=None):
	"""Red sign in the bar (HdsInfo HbbtvRosu): the AIT read on the played channel has an application to start on RED
	(and via carousel only: RED then says it does not work yet) and the sign setting is enabled."""
	if not hbbtv_pornit(config) or not semn_rosu_pornit(config):
		return False
	return rezumat(din_info(info, info_const))["are_hbbtv"] is True


# ---------------------------------------------------------------- channel database

def hb_din_stare(stare):
	"""1 when the read AIT has an application to start, 0 when the PMT has no HbbTV AIT, otherwise None (not written)."""
	st = stare or {}
	pid, versiune = _int(st.get("pid")), _int(st.get("versiune"))
	if pid == 0:
		return 0
	if pid > 0 and versiune >= 0 and de_pornit(st.get("aplicatii")):
		return 1
	return None


def _transport(a):
	return ("h" if transporturi(a, PROTOCOL_HTTP) else "") + ("c" if transporturi(a, PROTOCOL_CARUSEL) else "")


def _json(valoare):
	# format in which the database writes it (HdsBazaCanale._json): list size is measured like this
	return json.dumps(valoare, separators=(",", ":"), ensure_ascii=True)


def aplicatie_baza(a):
	"""An application from the ap group list: [code, organisation_id, application_id, transport, full startup address,
	its length when cut at MAX_URL_BAZA (0 = full), name]. Address is url_complet ("" without HTTP transport)."""
	adresa = url_complet(a)
	lungime = 0
	if len(adresa) > MAX_URL_BAZA:
		adresa, lungime = adresa[:MAX_URL_BAZA], len(adresa)
	return [_int(a.get("cod"), 0), _int(a.get("org"), 0), _int(a.get("id"), 0), _transport(a), adresa, lungime,
		(a.get("nume") or u"")[:MAX_NUME_BAZA]]


def lista_baza(aplicatii):
	"""Applications to start (AUTOSTART and PRESENT) for the ap group: the one from RED first, then the others in the order from
	AIT; at most MAX_APLICATII_BAZA, and the written list (_json) at most MAX_LISTA_BAZA bytes, cut from the tail. The first
	always enters (an application has at most ~700 bytes)."""
	rosu = aplicatie_rosu(aplicatii)
	if rosu is None:
		return []
	lista = []
	for a in ([rosu] + [x for x in de_pornit(aplicatii) if x is not rosu])[:MAX_APLICATII_BAZA]:
		e = aplicatie_baza(a)
		if lista and len(_json(lista + [e])) > MAX_LISTA_BAZA:
			break
		lista.append(e)
	return lista


def grupa_ap(stare):
	"""Group "ap" of the base (Components/HdsBazaCanale.py), or None while AIT has not been read. With applications to start it also
	has the list of applications (lista_baza) at position 6; positions 0-5 remain as before."""
	st = stare or {}
	pid, versiune = _int(st.get("pid")), _int(st.get("versiune"))
	if pid == 0:
		return [0, 0, "", -1, "", ""]
	if pid < 0 or versiune < 0:
		return None
	aplicatii = st.get("aplicatii") or []
	a = aplicatie_rosu(aplicatii)
	transport = _transport(a) if a is not None else ""
	adresa = adresa_baza(a).split("?", 1)[0].split("#", 1)[0][:MAX_ADRESA_BAZA] if a else ""
	nume = (a.get("nume") or "")[:MAX_NUME_BAZA] if a else ""
	rez = [len(de_pornit(aplicatii)), 1 if any(x.get("cod") == COD_AUTOSTART for x in aplicatii) else 0, transport,
		versiune, adresa, nume]
	lista = lista_baza(aplicatii)
	if lista:
		rez.append(lista)
	return rez


def grupe_baza(stare):
	"""{"hb": .., "ap": ..} only with what is known (for HdsBazaCanale.update)."""
	grupe = {}
	hb = hb_din_stare(stare)
	if hb is not None:
		grupe["hb"] = hb
	ap = grupa_ap(stare)
	if ap is not None:
		grupe["ap"] = ap
	return grupe


# ---------------------------------------------------------------- played channel

class Urmaritor(object):
	"""AIT state of the played channel, kept up to date from its events (event(ev)): evStart / evEnd clear
	it, evUpdatedInfo and evHBBTVInfo reread it (after CITIRE_MS, a single time for multiple close events).
	pe_nav=True: puts itself in nav.event. listen(f): f(state) at every change, on thread enigma2."""

	def __init__(self, nav, evenimente=None, info_const=None, fabrica_ceas=None, pe_nav=True):
		if evenimente is None:
			from enigma import iPlayableService as evenimente
		if info_const is None:
			from enigma import iServiceInformation as info_const
		self.nav = nav
		self.ev = evenimente
		self.info_const = info_const
		self._ev_citire = tuple(x for x in (getattr(evenimente, n, None) for n in ("evUpdatedInfo", "evHBBTVInfo"))
			if x is not None)
		self._ev_gol = tuple(x for x in (getattr(evenimente, n, None) for n in ("evStart", "evEnd")) if x is not None)
		self._ascultatori = []
		self._stare = self._gol()
		self.citiri = 0
		if fabrica_ceas is None:
			from enigma import eTimer as fabrica_ceas
		self.ceas = fabrica_ceas()
		self.ceas.callback.append(self._citeste)
		self.pe_nav = pe_nav
		if pe_nav:
			nav.event.append(self.eveniment)

	@staticmethod
	def _gol(ref=""):
		return {"ref": ref, "pid": -1, "versiune": -1, "aplicatii": []}

	def eveniment(self, ev):
		# called from C++ (Navigation.dispatchEvent, without try) or from the collection listener: no exception escapes
		try:
			if ev in self._ev_gol or (ev in self._ev_citire and not hbbtv_pornit()):
				self.clearAIT()
			elif ev in self._ev_citire:
				self.ceas.start(CITIRE_MS, True)
		except Exception as e:
			_jurnal("eveniment %s: %s" % (ev, e))

	def clearAIT(self):
		self.ceas.stop()
		self._pune(self._gol())

	def _citeste(self):
		try:
			if not hbbtv_pornit():
				# HbbTV disabled from settings (or safe mode): no reading, no application, nothing in log
				self._pune(self._gol())
				return
			self.citiri += 1
			ref = self.nav.getCurrentlyPlayingServiceReference()
			service = self.nav.getCurrentService()
			text = ref.toString() if ref is not None else ""
			st = din_info(service.info() if service is not None else None, self.info_const)
			st["ref"] = text
			self._pune(st)
		except Exception as e:
			_jurnal("citirea AIT: %s" % e)

	@staticmethod
	def _semn(st):
		return (st.get("ref"), st.get("pid"), st.get("versiune"),
			tuple((a.get("org"), a.get("id"), a.get("cod"), url_complet(a)) for a in st.get("aplicatii") or ()))

	def _pune(self, st):
		if self._semn(st) == self._semn(self._stare):
			return
		self._stare = st
		r = rezumat(st)
		if r["aleasa"] is not None:
			_jurnal("AIT v%d pe PID %d: %d aplicatii de pornit, la ROSU %s (%s)" % (r["versiune"], r["pid"],
				r["aplicatii"], r["url"] or (u"carusel" if r["numai_carusel"] else u"fara adresa"), r["aleasa"]["nume"]))
		for f in list(self._ascultatori):
			# A previous listener may have ended playback or disabled HbbTV.
			if self._stare is not st:
				break
			try:
				f(dict(st))
			except Exception as e:
				_jurnal("ascultatorul starii: %s" % e)

	def stare(self):
		return dict(self._stare)

	def rezumat(self):
		return rezumat(self._stare)

	def asculta(self, functie):
		if functie not in self._ascultatori:
			self._ascultatori.append(functie)

	def nu_mai_asculta(self, functie):
		while functie in self._ascultatori:
			self._ascultatori.remove(functie)

	def opreste(self):
		self.ceas.stop()
		if self.pe_nav:
			try:
				self.nav.event.remove(self.eveniment)
			except ValueError:
				pass


_URMARITOR = []


def porneste(session, pe_nav=True):
	"""A single time: tracker of the played channel (Components/HdsCulegereCanale.starts requests it with pe_nav=False
	and gives it the events). -> tracker."""
	if not _URMARITOR:
		_URMARITOR.append(Urmaritor(session.nav, pe_nav=pe_nav))
	return _URMARITOR[0]


def urmaritor():
	"""Tracker started, or None."""
	return _URMARITOR[0] if _URMARITOR else None
