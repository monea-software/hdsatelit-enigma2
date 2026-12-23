# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPasiDecriptare.py: channel decryption steps on the TV, as a short live log, with time calculated from
# channel start: request to the access module (systems and CAIDs from PMT), module responses and their time, lack of
# response, image decrypted or stopped (from decoder), CI module status and messages. Visible on TV under the encrypted
# channel message (Screens/HdsEcranNegru.py), in the web interface on the TV page (player.js) and at the Access
# row in the panel (HdsWebControl/pasi_decriptare_web.py, GET /api/steps-decryption), from the same functions.
#
# GENERAL, FOR ANY ACCESS MODULE (software or CI). Nothing in this file belongs to a specific module:
# - request: enigma2 sends to any software module, when PMT is ready, the CAIDs and ECM PIDs of the channel (CA PMT,
#   lib/dvb/pmt.cpp, eDVBCAService), on the SOCKET the module listens on (enigma2 is the client); CI modules receive the
#   channel through their slot. From Python, the same CAIDs and ECM PIDs are seen (sCAIDPIDs, then sCAIDs) and the time they
#   were found; the existing socket says a software module is listening, CI slots ready and matched to the channel (enigma2
#   rule, HdsCommon.ci_slot_matches) say the request passes through the CI module;
# - response: the status file usually written by software modules after each response, generically parsed by
#   Components/HdsEcm.py (HdsCommon.ecm_info). From here, ONLY the CAID, ECM PID, response time, and file time
#   are used; a missing field is not shown. Readers, addresses, ports, protocols, and network steps are not
#   read here and do not go anywhere; the file content is not written to receiver logs. A response counts only
#   if it is written after channel start, is for a channel CAID and, when the PMT provides the ECM PIDs
#   for the CAID, for one of them (same rule as HdsCommon.ecm_active);
# - decoder: image comes or not (Components/HdsEcranNegru.Urmaritor.imagine: decoder frame counter
#   or video size event);
# - CI modules: slot status (no module, starting, ready) and module MMI messages. Messages are read only by Screens/Ci.py
#   (MMIDialog.showScreen), because enigma2 gives them only once (getMMIScreen); from there they come to mesaj_ci().
#
# WHO CALLS: Components/HdsEcranNegru.Tracker, which anyway tracks the played channel (once per second while waiting for the image,
# once every two seconds when it arrives), calls noteaza_din() only with the setting turned on; web route and TV page read
# only what was noted (date_web), without another read.
#
# SETTING: config.usage.hds_pasi_decriptare (setup.xml at usage, next to the explanations on the black screen, so also
# in the settings web page and in Search settings), off by default. Off: no extra reading, nothing new on TV, and the
# web route responds with an empty list.
#
# The top part imports nothing from enigma2: PC tests provide the photos, clock and HdsCommon module.

import os
import time

SOCKET = "/tmp/camd.socket"     # socket on which a software module listens (lib/dvb/pmt.cpp connects here)
MAX_EVENIMENTE = 40             # how long the log of a channel is kept (first row, the request, always remains)
RANDURI_TV = 5                  # how many rows are visible on TV (Screens/HdsEcranNegru.py, PASI_RANDURI)
RANDURI_WEB = 12                # number of rows returned by the web route
SISTEME_CERERE = 2              # how many CAIDs are named in the request row (those with the same system name in a
                                # single group: "NDS VideoGuard (CAID 098C, 098D)"); rest: and N more
PRAG_FARA_RASPUNS_S = 3         # after so many seconds without a written response, the live row "no response written"
FARA_RASPUNS_MAX_S = 999
MESAJ_CI_MAX = 100
MESAJ_CI_DUBLU_S = 5.0          # the same CI message repeated in that time is not written a second time

# types of events
CERERE = "cerere"
CERERE_CI = "cerere_ci"
FARA_MODUL = "fara_modul"
RASPUNS = "raspuns"
FARA_RASPUNS = "fara_raspuns"
IMAGINE = "imagine"
IMAGINE_OPRITA = "imagine_oprita"
IMAGINE_DIN_NOU = "imagine_din_nou"
CI_GATA = "ci_gata"
CI_PORNESTE = "ci_porneste"
CI_SCOS = "ci_scos"
CI_MESAJ = "ci_mesaj"


def N_(text):
	"""Marker for xgettext, no effect: text is translated upon use."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# ---------------------------------------------------------------- texts

T_CERERE = N_("Cerere către modulul de acces: %s")
T_CERERE_CI = N_("Cerere către modulul CI %(modul)s: %(sisteme)s")
T_FARA_MODUL = N_("Niciun modul de acces nu ascultă, deci cererea nu pleacă: %s")
T_RASPUNS_MS = N_("Răspuns de la modulul de acces pentru %(sistem)s în %(ms)d ms")
T_RASPUNS = N_("Răspuns de la modulul de acces pentru %s")
T_FARA_RASPUNS = N_("Modulul de acces nu a scris niciun răspuns de %d s")
T_IMAGINE = N_("Imaginea s-a decriptat.")
T_IMAGINE_OPRITA = N_("Imaginea s-a oprit.")
T_IMAGINE_DIN_NOU = N_("Imaginea a pornit din nou.")
T_CI_GATA = N_("Modulul CI %s este gata.")
T_CI_PORNESTE = N_("Modulul CI din slotul %d pornește.")
T_CI_SCOS = N_("Modulul CI din slotul %d a fost scos.")
T_CI_MESAJ = N_("Modulul CI spune: %s")
T_SI_INCA = N_("și încă %d")
# row from setup.xml (same texts there; here only for xgettext and tests)
T_SETARE = N_("Arată pașii decriptării")
T_SETARE_DESCRIERE = N_("Da: la canalele criptate, sub mesajul de pe ecranul negru și în interfața web apar pașii decriptării pe măsură ce se întâmplă: cererea către modulul de acces, răspunsurile și timpul lor, imaginea decriptată, mesajele modulului CI. Nu: nimic din toate acestea.")


# ---------------------------------------------------------------- setting

def initConfig():
	"""config.usage.hds_pasi_decriptare, disabled by default. Can be called multiple times."""
	try:
		from Components.config import config, ConfigYesNo
		try:
			config.usage.hds_pasi_decriptare
		except (KeyError, AttributeError):
			# ConfigSubsection gives KeyError (not AttributeError) for a missing key
			config.usage.hds_pasi_decriptare = ConfigYesNo(default=False)
	except Exception as e:
		print("[HdsPasiDecriptare] setarea: %s" % e)


def pornit():
	"""True only with the setting enabled; without setting (other config file, tests): False."""
	try:
		from Components.config import config
		return bool(config.usage.hds_pasi_decriptare.value)
	except Exception:
		return False


# ---------------------------------------------------------------- helpers

def _monoton():
	try:
		return time.monotonic()
	except AttributeError:
		return time.time()


def _c(C=None):
	if C is not None:
		return C
	try:
		from Components.Converter import HdsCommon
		return HdsCommon
	except Exception:
		return None


def _curat(text, n=120):
	"""Text coming from outside (CI module name, its message): no control characters, no extra spaces, trimmed."""
	try:
		t = text if isinstance(text, str) else str(text)
	except Exception:
		return u""
	t = u"".join(c if (c >= u" " and c != u"\x7f") else u" " for c in t)
	return u" ".join(t.split())[:n]


def _int(v, implicit=-1):
	try:
		return int(v)
	except (TypeError, ValueError):
		return implicit


def _secunde(x, C=None):
	"""1.4 -> "1,4" (language decimal separator, HdsCommon.fmt_dec), with comma fallback on PC."""
	C = _c(C)
	try:
		if C is not None:
			s = C.fmt_dec(x, 1)
			if s:
				return s
	except Exception:
		pass
	return (u"%.1f" % float(x)).replace(u".", u",")


def _nume_sistem(caid, C=None):
	"""System name from skin table (HdsCommon.caid_name), "" when not in table."""
	C = _c(C)
	try:
		return (C.caid_name(caid) or u"") if C is not None else u""
	except Exception:
		return u""


def _grup(nume, caids):
	"""NDS VideoGuard (CAID 098C, 098D); without name: CAID 0500."""
	coduri = u", ".join(u"%04X" % (c & 0xFFFF) for c in caids)
	return (u"%s (CAID %s)" % (nume, coduri)) if nume else (u"CAID %s" % coduri)


def _sistem(caid, C=None):
	"""Viaccess (CAID 0500); without name in skin table: CAID 0500."""
	caid = _int(caid) & 0xFFFF
	return _grup(_nume_sistem(caid, C), [caid])


def _sisteme(lista, C=None):
	"""First SISTEME_CERERE CAIDs from the list [(caid, pid)], in PMT order, then N more. CAIDs named with
	the same system stay in one group, with the name once: "NDS VideoGuard (CAID 098C, 098D) and 1 more",
	not "NDS VideoGuard (CAID 098C), NDS VideoGuard (CAID 098D) and 1 more" (TV row is shorter)."""
	caids = []
	for caid, _pid in lista:
		caid = _int(caid)
		if caid > 0 and caid not in caids:
			caids.append(caid)
	grupuri = []
	for caid in caids[:SISTEME_CERERE]:
		nume = _nume_sistem(caid & 0xFFFF, C)
		for g in grupuri:
			if nume and g[0] == nume:
				g[1].append(caid)
				break
		else:
			grupuri.append((nume, [caid]))
	text = u", ".join(_grup(nume, c) for nume, c in grupuri)
	rest = len(caids) - SISTEME_CERERE
	if rest > 0:
		text = text + u" " + _t(T_SI_INCA) % rest
	return text


# ---------------------------------------------------------------- channel log

class Jurnal(object):
	"""Decryption steps of a played channel, from its start (t0, monotonic clock; t0_perete, wall clock,
	for status file time). Events: [seconds from start, type, parameters]."""

	def __init__(self, ref, t0, t0_perete):
		self.ref = ref or u""
		self.t0 = t0
		self.t0_perete = t0_perete
		self.ev = []
		self.criptat = None
		self.cerere = None         # CAIDs from request (tuple), None while not sent
		self.t_cerere = None
		self.modul = None          # "soft", "ci" or "" (no module) at request
		self.ecm_mtime = None      # status file time seen last time
		self.raspunsuri = 0
		self.fara = None           # live row "no response written"
		self.img = None            # image, as seen last time on the encrypted channel
		self.decriptat = False     # image came at least once
		self.ci = {}               # slot -> last seen status
		self.ci_ultim = (None, -1000.0)

	def _adauga(self, t, fel, **p):
		e = [max(0.0, float(t)), fel, p]
		self.ev.append(e)
		if len(self.ev) > MAX_EVENIMENTE:
			# first row (usually request) remains; the oldest one after it leaves
			del self.ev[1]
		return e

	def noteaza(self, f, acum, perete):
		"""A channel snapshot (see noteaza_din): what changed from the previous one becomes an event."""
		rel = max(0.0, acum - self.t0)
		criptat = f.get("criptat")
		if criptat is not True:
			# free channel or still unknown (no PMT): nothing to show
			if self.criptat is not True:
				self.criptat = criptat
			return
		self.criptat = True
		caidpids = [(c, p) for c, p in (f.get("caidpids") or []) if _int(c) > 0]
		caids = [c for c in (f.get("caids") or []) if _int(c) > 0]
		canal = set(c for c, _p in caidpids) | set(caids)
		# 1. request: once, when PMT is read and channel has CAIDs
		if self.cerere is None and f.get("pmt") and canal:
			lista = caidpids or [(c, -1) for c in caids]
			self.cerere = tuple(c for c, _p in lista)
			self.t_cerere = rel
			modul = f.get("modul") or ("", -1, u"")
			self.modul = modul[0]
			if modul[0] == "ci":
				self._adauga(rel, CERERE_CI, lista=lista, modul=_curat(modul[2], 40))
			elif modul[0] == "soft":
				self._adauga(rel, CERERE, lista=lista)
			else:
				self._adauga(rel, FARA_MODUL, lista=lista)
		# 2. module response, from status file (only CAID, PID, time, clock)
		e = f.get("ecm") or {}
		mt = e.get("mtime")
		if mt is not None and mt != self.ecm_mtime:
			prima = self.ecm_mtime is None
			self.ecm_mtime = mt
			ceas_bun = self.t0_perete <= perete + 5.0
			# first view: only a response written after start (clock set back: nothing certain, so nothing); a change
			# seen after start is a new response, written now
			nou = (not prima) or (ceas_bun and mt >= self.t0_perete - 1.0)
			caid = _int(e.get("caid"))
			pid = _int(e.get("pid"), 0)
			pids = [p for c, p in caidpids if c == caid and 0 < p < 0x1FFF]
			if nou and caid > 0 and caid in canal and not (pid > 0 and pids and pid not in pids):
				# response time from file time, when clocks match; otherwise time it was seen
				t = (mt - self.t0_perete) if ceas_bun else rel
				if not -1.0 <= t <= rel + 1.0:
					t = rel
				ms = _int(e.get("ms"))
				self._adauga(max(0.0, min(rel, t)), RASPUNS, caid=caid, ms=ms if 0 <= ms < 600000 else -1)
				self.raspunsuri += 1
				self.fara = None
		# 3. lack of response (only for software module: CI modules do not write status file)
		if self.cerere is not None and self.modul == "soft" and self.raspunsuri == 0 and not self.decriptat:
			s = int(rel - self.t_cerere)
			if s >= PRAG_FARA_RASPUNS_S:
				s = min(s, FARA_RASPUNS_MAX_S)
				if self.fara is None:
					self.fara = self._adauga(self.t_cerere + PRAG_FARA_RASPUNS_S, FARA_RASPUNS, s=s)
				else:
					self.fara[2]["s"] = s
		# 4. image, from decoder
		img = f.get("imagine")
		if img is True and self.img is not True:
			self._adauga(rel, IMAGINE_DIN_NOU if self.decriptat else IMAGINE)
			self.decriptat = True
			self.fara = None
		elif img is False and self.img is True:
			self._adauga(rel, IMAGINE_OPRITA)
		if img is not None:
			self.img = img
		# 5. CI slot status (only changes after start)
		for slot, stare, nume in f.get("ci") or []:
			vechi = self.ci.get(slot)
			self.ci[slot] = stare
			if vechi is None or vechi == stare:
				continue
			if stare == 2:
				self._adauga(rel, CI_GATA, modul=_curat(nume, 40) or (u"%d" % (slot + 1)))
			elif stare == 1:
				self._adauga(rel, CI_PORNESTE, slot=slot + 1)
			elif stare == 0:
				self._adauga(rel, CI_SCOS, slot=slot + 1)

	def mesaj_ci(self, text, acum):
		text = _curat(text, MESAJ_CI_MAX)
		if not text:
			return
		vechi, cand = self.ci_ultim
		if vechi == text and acum - cand < MESAJ_CI_DUBLU_S:
			return
		self.ci_ultim = (text, acum)
		self._adauga(max(0.0, acum - self.t0), CI_MESAJ, text=text)

	# ---- texts

	def text(self, e, C=None):
		t, fel, p = e
		if fel == CERERE:
			return _t(T_CERERE) % _sisteme(p["lista"], C)
		if fel == CERERE_CI:
			return _t(T_CERERE_CI) % {"modul": p.get("modul") or u"", "sisteme": _sisteme(p["lista"], C)}
		if fel == FARA_MODUL:
			return _t(T_FARA_MODUL) % _sisteme(p["lista"], C)
		if fel == RASPUNS:
			sistem = _sistem(p["caid"], C)
			if p.get("ms", -1) >= 0:
				return _t(T_RASPUNS_MS) % {"sistem": sistem, "ms": p["ms"]}
			return _t(T_RASPUNS) % sistem
		if fel == FARA_RASPUNS:
			return _t(T_FARA_RASPUNS) % p["s"]
		if fel == IMAGINE:
			return _t(T_IMAGINE)
		if fel == IMAGINE_OPRITA:
			return _t(T_IMAGINE_OPRITA)
		if fel == IMAGINE_DIN_NOU:
			return _t(T_IMAGINE_DIN_NOU)
		if fel == CI_GATA:
			return _t(T_CI_GATA) % p["modul"]
		if fel == CI_PORNESTE:
			return _t(T_CI_PORNESTE) % p["slot"]
		if fel == CI_SCOS:
			return _t(T_CI_SCOS) % p["slot"]
		if fel == CI_MESAJ:
			return _t(T_CI_MESAJ) % p["text"]
		return u""

	def alese(self, n):
		"""At most n events: first (request) and last n - 1."""
		if n <= 0 or self.criptat is not True:
			return []
		if len(self.ev) <= n:
			return list(self.ev)
		return [self.ev[0]] + self.ev[-(n - 1):] if n > 1 else self.ev[-1:]

	def randuri(self, n=RANDURI_TV, C=None):
		"""Rows for TV: "+0,4 s Request to access module: ..."."""
		return [u"+%s s   %s" % (_secunde(e[0], C), self.text(e, C)) for e in self.alese(n)]

	def web(self, n=RANDURI_WEB, C=None):
		return [{"t": u"+%s s" % _secunde(e[0], C), "text": self.text(e, C), "fel": e[1]} for e in self.alese(n)]


# ---------------------------------------------------------------- rows in the box on the TV
#
# The steps are a single label with multiple rows ("\n"), so the scrolling of rows that don't fit (lib/gui/elabel, only for
# single-row labels) does not touch it, and the label (noWrap) used to cut the long row at the edge of the box, in the middle
# of the word. Here a row wider than the box breaks between words on the next row, with the continuation aligned after
# the time; the font remains the chosen one (and with the text enlarged), no word is cut. The measurement is given by the
# label itself (Screens/HdsEcranNegru.py): with noWrap, calculateSize gives the full width of a row.

SEPARATOR = u"   "              # between time and text, as in Journal.rows
MEMORIE_MAX = 100               # how many broken rows the window remembers (live row changes every second)


def _indent(cap, masoara):
	"""Spaces as wide as the time with separator ("+1,5 s "), measured with the same font; "" when not possible."""
	if not cap:
		return u""
	spatiu = (masoara(u"x" + u" " * 10 + u"x") - masoara(u"xx")) / 10.0
	latime = masoara(cap + u"x") - masoara(u"x")
	if spatiu <= 0 or latime <= 0:
		return u""
	return u" " * int(round(latime / spatiu))


def _rupe(rand, latime, masoara):
	"""A line broken between words into lines of at most `latime` pixels. Each line contains as many words
	as fit (binary search, few measurements); a word wider than the box remains whole on its line."""
	if masoara(rand) <= latime:
		return [rand]
	timp, sep, text = rand.partition(SEPARATOR)
	cap = timp + sep if sep else u""
	if not sep:
		text = rand
	cuvinte = text.split(u" ")
	indent = _indent(cap, masoara)
	rez = []
	inceput = cap
	i = 0
	while i < len(cuvinte):
		jos, sus = 1, len(cuvinte) - i
		while jos < sus:
			mijloc = (jos + sus + 1) // 2
			if masoara(inceput + u" ".join(cuvinte[i:i + mijloc])) <= latime:
				jos = mijloc
			else:
				sus = mijloc - 1
		rez.append(inceput + u" ".join(cuvinte[i:i + jos]))
		i += jos
		inceput = indent
	return rez


def asezate(randuri, latime, masoara, n=RANDURI_TV, memorie=None):
	"""Step lines (Log.lines) for a box of `latime` pixels and `n` font lines. measure(text) = width in pixels of
	the text on a single line, with the label's font. A wider line breaks between words (_break). When broken lines
	exceed n: the request (first step) and the newest steps that fit entirely. `memorie` (a window dictionary) holds
	the already broken lines. Without measurement (an error): the lines as they are, the newest n."""
	randuri = list(randuri or [])
	try:
		grupuri = []
		for rand in randuri:
			gata = memorie.get(rand) if memorie is not None else None
			if gata is None:
				gata = _rupe(rand, latime, masoara)
				if memorie is not None:
					if len(memorie) >= MEMORIE_MAX:
						memorie.clear()
					memorie[rand] = gata
			grupuri.append(gata)
	except Exception as e:
		print("[HdsPasiDecriptare] randurile pe televizor: %s: %s" % (type(e).__name__, e))
		return randuri[-n:] if n > 0 else []
	if sum(len(g) for g in grupuri) <= n:
		return [r for g in grupuri for r in g]
	primul = grupuri[0][:n]
	loc = n - len(primul)
	noi = []
	for g in reversed(grupuri[1:]):
		if len(g) > loc:
			break
		noi.insert(0, g)
		loc -= len(g)
	return primul + [r for g in noi for r in g]


# ---------------------------------------------------------------- channel log on the TV

_STARE = {"tv": None}


def jurnal_tv():
	return _STARE["tv"]


def uita():
	"""No log (probes; setting off deletes nothing, just stops recording and showing)."""
	_STARE["tv"] = None


def _modul(r, C, sloturi):
	"""Where the request goes: ("ci", slot, name) through the CI module ready and matching the channel, ("soft", -1, "") when a
	software module listens on SOCKET, otherwise ("", -1, "")."""
	for slot, stare, nume in sloturi:
		try:
			if stare == 2 and C.ci_slot_matches(r, slot):
				return ("ci", slot, nume)
		except Exception:
			continue
	try:
		if os.path.exists(SOCKET):
			return ("soft", -1, u"")
	except Exception:
		pass
	return ("", -1, u"")


def _sloturi(C):
	"""[(slot, state, name)] of CI slots: state 0 no module, 1 starting, 2 ready (eDVBCI_UI.getState)."""
	rez = []
	try:
		n = C.cam_slots()
		ui = C._ci_ui() if n > 0 else None
	except Exception:
		return rez
	if ui is None:
		return rez
	for slot in range(n):
		stare = C._ci_state(ui, slot)
		if stare in (0, 1, 2):
			rez.append((slot, stare, C.ci_module_name(slot) if stare == 2 else u""))
	return rez


def noteaza_din(r, C, d, t0, acum=None, perete=None):
	"""Called by Tracker.photo (only with the setting on) for the played DVB channel: `r` = HdsCommon.Reader,
	`d` = black screen photo (ref, encrypted, pmt, caids, image), `t0` = channel startup (tracker's
	monotonic clock). Returns lines for the TV (at most RANDURI_TV), empty for a free channel."""
	acum = _monoton() if acum is None else acum
	perete = time.time() if perete is None else perete
	ref = d.get("ref") or u""
	j = _STARE["tv"]
	if j is None or j.ref != ref or j.t0 != t0:
		j = Jurnal(ref, t0, perete - max(0.0, acum - t0))
		_STARE["tv"] = j
	f = {"criptat": d.get("criptat") is True, "pmt": bool(d.get("pmt")), "caids": list(d.get("caids") or []),
		"imagine": d.get("imagine")}
	if f["criptat"]:
		try:
			f["caidpids"] = list(r.caidpids())
		except Exception:
			f["caidpids"] = []
		try:
			raspuns = C.ecm_info() or {}
		except Exception:
			raspuns = {}
		# only these four fields come out of the status file
		f["ecm"] = dict((k, raspuns[k]) for k in ("caid", "pid", "ms", "mtime") if k in raspuns)
		f["ci"] = _sloturi(C)
		if j.cerere is None:
			f["modul"] = _modul(r, C, f["ci"])
	try:
		j.noteaza(f, acum, perete)
	except Exception as e:
		print("[HdsPasiDecriptare] %s: %s" % (type(e).__name__, e))
	return j.randuri(RANDURI_TV, C)


def mesaj_ci(slot, ecran, acum=None):
	"""An MMI screen of a CI module (list from getMMIScreen: ("TITLE", text), ("TEXT", text, ...), ...), provided
	by Screens/Ci.py when showing it. With the setting on, its title and texts enter the channel log on the TV."""
	if not pornit():
		return
	j = _STARE["tv"]
	if j is None or not ecran:
		return
	parti = []
	try:
		for intrare in ecran:
			if len(intrare) > 1 and intrare[0] in ("TITLE", "SUBTITLE", "TEXT", "BOTTOM"):
				t = _curat(intrare[1], MESAJ_CI_MAX)
				if t and t not in parti:
					parti.append(t)
	except Exception:
		return
	if parti:
		j.mesaj_ci(u" · ".join(parti), _monoton() if acum is None else acum)


def date_web(C=None):
	"""For GET /api/steps-decryption: {result, enabled, ref, encrypted, decrypted, steps: [{t, text, type}]}.
	Setting off: empty list, no reading."""
	corp = {"result": True, "pornit": False, "ref": u"", "criptat": False, "decriptat": False, "pasi": []}
	if not pornit():
		return corp
	corp["pornit"] = True
	j = _STARE["tv"]
	if j is None:
		return corp
	corp.update({"ref": j.ref, "criptat": j.criptat is True, "decriptat": j.img is True, "pasi": j.web(RANDURI_WEB, C)})
	return corp
