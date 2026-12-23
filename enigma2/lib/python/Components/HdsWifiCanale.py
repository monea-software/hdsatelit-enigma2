# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsWifiCanale.py: the "How crowded is the Wi-Fi" utility (from 0.4.4), same logic on the TV
# (Screens/HdsUnelteRetea.py, HdsWifiCanaleScreen) and in the web interface (HdsWebControl/unelte_retea_web.py, /wifi-channels).
#
# From the results of a Wi-Fi scan (each access point heard, with frequency and signal strength), it calculates,
# for channels 1-13 in the 2,4 GHz band:
#   - how many networks are heard on each channel and how loudly;
#   - how loaded each channel is: a network presses on its channel and, less and less, on the 4 channels on either
#     side (a 20 MHz channel has 4 neighboring channels that overlap with it): WEIGHTS. A network that is heard
#     loudly presses more than one barely heard (power());
#   - the clearest channel to recommend for the router, with an explanation in simple words. Channels 1, 6 and 11 do not
#     overlap with each other, so they are chosen first, unless another is much clearer; 12 and 13 (allowed in Europe)
#     are not recommended unless they are much clearer, because some phones and laptops do not see them.
# The network the receiver is connected to (and its other points: same name, or same physical address except for the last
# octet, like the guest network of the same router) is not counted: the advice is where to move the user's router itself.
#
# Scanning: first via wpa_supplicant (wpa_cli scan / scan_results: the same process that handles connection, so two
# scans don't clash on the card), and when the supplicant does not start or respond, via "iwlist <card> scan". Nothing
# is sent to the network except the card's usual scan (probe request), the same as for the network list.
#
# The module imports nothing from enigma2 on load: PC tests use it directly.

import re

CANALE = tuple(range(1, 14))
# how much a network presses on a channel located at 0, 1, 2, 3, 4 channels from it (further: none)
PONDERI = (1.0, 0.8, 0.6, 0.4, 0.2)
NESUPRAPUSE = (1, 6, 11)
# how much is added to the load when a channel is chosen (to win 1, 6, 11 at a small difference)
ADAOS_SUPRAPUS = 0.35
ADAOS_12_13 = 0.15
# "just as free": the difference below which it is not worth changing the router channel
DIFERENTA_MICA = 0.25
PRAG_LIBER = 0.6
PRAG_FOARTE = 1.8
# a load of this much fills the bar
INCARCARE_PLINA = 3.0

LIBER = "liber"
AGLOMERAT = "aglomerat"
FOARTE = "foarte_aglomerat"


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


# ---------------------------------------------------------------- frequencies, channels, powers

def canal(frecventa):
	"""The channel in the 2.4 GHz band for the frequency in MHz (2412 -> 1 ... 2472 -> 13, 2484 -> 14), otherwise None."""
	try:
		f = int(frecventa)
	except (TypeError, ValueError):
		return None
	if f == 2484:
		return 14
	if 2412 <= f <= 2472 and (f - 2407) % 5 == 0:
		return (f - 2407) // 5
	return None


def frecventa_canal(c):
	return 2484 if c == 14 else 2407 + 5 * c


def banda(frecventa):
	try:
		f = int(frecventa)
	except (TypeError, ValueError):
		return ""
	if 2400 <= f < 2500:
		return "2.4"
	if 4900 <= f < 5900:
		return "5"
	if 5925 <= f < 7125:
		return "6"
	return ""


def dbm(semnal):
	"""Power in dBm: negative values are already dBm; positive ones (some drivers give 0-100 percentages) are brought
	to a value close in dBm (100% = -50, 0% = -100), like WlanTools.signalPercent rule returned."""
	if semnal is None:
		return None
	try:
		s = float(semnal)
	except (TypeError, ValueError):
		return None
	if s < 0:
		return int(round(s))
	return int(round(min(100.0, s) / 2.0 - 100.0))


def putere(d):
	"""How much a network presses according to its power (0.05 .. 1): -45 dBm or louder = 1, -70 dBm = 0.5, -95 dBm = 0.05."""
	if d is None:
		return 0.05
	return max(0.05, min(1.0, (d + 95.0) / 50.0))


def treapta(d):
	"""Signal steps (1..4), same thresholds as the network icon (HdsStareRetea.treapta_wifi)."""
	if d is None:
		return 0
	if d >= -55:
		return 4
	if d >= -65:
		return 3
	if d >= -75:
		return 2
	return 1


def cuvant_semnal(d):
	return {4: _("foarte bun"), 3: _("bun"), 2: _("slab"), 1: _("foarte slab")}.get(treapta(d), _("necunoscut"))


# ---------------------------------------------------------------- reading search

def _ssid_wpa(text):
	from Components import WlanTools
	return WlanTools.decodeSsid(text)


def _ssid_bytes(text):
	"""The SSID (bytes) from the text with \\xNN and simple escapes (wpa_cli and iwlist write them the same)."""
	try:
		return _ssid_wpa(text)
	except ImportError:
		pass
	rez = bytearray()
	i = 0
	while i < len(text):
		c = text[i]
		if c == "\\" and i + 1 < len(text):
			n = text[i + 1]
			if n == "x" and re.match(r"[0-9a-fA-F]{2}", text[i + 2:i + 4] or ""):
				rez.append(int(text[i + 2:i + 4], 16))
				i += 4
				continue
			simple = {"\\": 0x5c, "\"": 0x22, "e": 0x1b, "n": 0x0a, "r": 0x0d, "t": 0x09}
			if n in simple:
				rez.append(simple[n])
				i += 2
				continue
		rez.extend(c.encode("utf-8"))
		i += 1
	return bytes(rez)


def _nume(ssid):
	if not ssid or not ssid.strip(b"\0"):
		return ""
	return ssid.decode("utf-8", "replace")


def _punct(bssid, frecventa, semnal, ssid):
	f = None
	try:
		f = int(frecventa)
	except (TypeError, ValueError):
		pass
	d = dbm(semnal)
	return {"bssid": (bssid or "").lower(), "frecventa": f, "canal": canal(f), "banda": banda(f), "dbm": d,
		"treapta": treapta(d), "ssid": ssid, "nume": _nume(ssid), "ascunsa": not _nume(ssid)}


def citeste_scan_results(text):
	"""Each access point from the "wpa_cli scan_results" output (bssid, frequency, signal, flags, ssid), and hidden ones (they
	also occupy the channel). Ad-hoc and mesh are skipped."""
	rez = []
	for rand in (text or "").splitlines():
		if not rand or rand.startswith("bssid"):
			continue
		c = rand.split("\t", 4)
		if len(c) != 5:
			continue
		bssid, frecventa, semnal, steaguri, ssid = c
		if "[IBSS]" in steaguri or "[MESH]" in steaguri:
			continue
		try:
			int(frecventa)
			int(semnal)
		except ValueError:
			continue
		rez.append(_punct(bssid, frecventa, int(semnal), _ssid_bytes(ssid)))
	return rez


_CELULA = re.compile(r"Cell\s+\d+\s*-\s*Address:\s*([0-9A-Fa-f:]{17})")
_ESSID = re.compile(r'ESSID:"(.*)"\s*$')
_CANAL = re.compile(r"(?:^|\s)Channel[:=]\s*(\d+)")
_CANAL_PAR = re.compile(r"\(Channel\s+(\d+)\)")
_FRECV = re.compile(r"Frequency[:=]\s*([0-9.]+)\s*(GHz|MHz)?")
_SEMNAL_DBM = re.compile(r"Signal level[:=]\s*(-?\d+)\s*dBm")
_SEMNAL_PROC = re.compile(r"Signal level[:=]\s*(\d+)\s*/\s*(\d+)")
_CALITATE = re.compile(r"Quality[:=]\s*(\d+)\s*/\s*(\d+)")
_MOD = re.compile(r"Mode:\s*(\S+)")


def citeste_iwlist(text):
	"""Each cell from the "iwlist <card> scan" output (wireless-tools). Signal: "Signal level=-48 dBm"; when the driver
	gives only percentages ("Signal level=78/100" or only "Quality=52/70"), the percentage. Ad-hoc is skipped."""
	rez = []
	cur = None

	def gata(x):
		if x is None:
			return
		if (x.get("mod") or "").lower() in ("ad-hoc", "mesh"):
			return
		f = x.get("frecventa")
		if f is None and x.get("canal_text") is not None:
			c = x["canal_text"]
			if 1 <= c <= 14:
				f = frecventa_canal(c)
		semnal = x.get("dbm")
		if semnal is None:
			semnal = x.get("procent", x.get("procent_calitate"))
		rez.append(_punct(x["bssid"], f, semnal, x.get("ssid", b"")))

	for rand in (text or "").splitlines():
		m = _CELULA.search(rand)
		if m:
			gata(cur)
			cur = {"bssid": m.group(1)}
			continue
		if cur is None:
			continue
		s = rand.strip()
		m = _ESSID.search(s)
		if m:
			cur["ssid"] = _ssid_bytes(m.group(1))
			continue
		m = _FRECV.search(s)
		if m:
			try:
				v = float(m.group(1))
				cur["frecventa"] = int(round(v * 1000)) if (m.group(2) or "GHz") == "GHz" and v < 100 else int(round(v))
			except ValueError:
				pass
			m2 = _CANAL_PAR.search(s)
			if m2 and "canal_text" not in cur:
				cur["canal_text"] = int(m2.group(1))
			continue
		m = _CANAL.search(s)
		if m:
			cur["canal_text"] = int(m.group(1))
			continue
		m = _MOD.search(s)
		if m:
			cur["mod"] = m.group(1)
		m = _SEMNAL_DBM.search(s)
		if m:
			v = int(m.group(1))
			if v < 0:
				cur["dbm"] = v
		else:
			m = _SEMNAL_PROC.search(s)
			if m and int(m.group(2)) > 0:
				cur["procent"] = 100.0 * int(m.group(1)) / int(m.group(2))
		m = _CALITATE.search(s)
		if m and int(m.group(2)) > 0 and "procent" not in cur:
			cur["procent_calitate"] = 100.0 * int(m.group(1)) / int(m.group(2))
	gata(cur)
	return rez


# ---------------------------------------------------------------- channel loading and recommendation

def _acelasi_router(a, b):
	"""Two physical addresses that differ only in the last octet: the same router (guest network, different SSID)."""
	a = (a or "").lower().split(":")
	b = (b or "").lower().split(":")
	return len(a) == 6 and len(b) == 6 and a[:5] == b[:5]


def ale_mele(puncte, bssid_meu=None, ssid_meu=None):
	"""Points that are the user's network: the very one the receiver is connected to, the others with the same name and
	the other networks of the same router."""
	rez = set()
	if not bssid_meu and not ssid_meu:
		return rez
	for i, p in enumerate(puncte):
		if bssid_meu and (p["bssid"] == bssid_meu.lower() or _acelasi_router(p["bssid"], bssid_meu)):
			rez.add(i)
		elif ssid_meu and p["ssid"] and p["ssid"] == ssid_meu:
			rez.add(i)
	return rez


def nivel(incarcare):
	if incarcare < PRAG_LIBER:
		return LIBER
	if incarcare < PRAG_FOARTE:
		return AGLOMERAT
	return FOARTE


def text_nivel(n):
	return {LIBER: _("liber"), AGLOMERAT: _("aglomerat"), FOARTE: _("foarte aglomerat")}.get(n, n)


def incarcari(puncte, mele=()):
	"""{channel: load} for channels 1-13, from 2.4 GHz points that are not the user's."""
	rez = dict((c, 0.0) for c in CANALE)
	for i, p in enumerate(puncte):
		if i in mele or p["canal"] is None:
			continue
		for c in CANALE:
			dist = abs(c - p["canal"])
			if dist < len(PONDERI):
				rez[c] += putere(p["dbm"]) * PONDERI[dist]
	return rez


def scor(c, incarcare):
	return incarcare + (0.0 if c in NESUPRAPUSE else ADAOS_SUPRAPUS) + (ADAOS_12_13 if c >= 12 else 0.0)


def recomandat(inc, al_meu=None):
	"""Channel with the lowest score (load, plus additions for channels overlapping with two of 1/6/11 and for
	12-13); in case of a tie, the user's current router channel (no useless changes requested), then the
	lowest."""
	cel_mai_bun = min(CANALE, key=lambda c: (round(scor(c, inc[c]), 6), c))
	if al_meu in inc and round(scor(al_meu, inc[al_meu]), 6) <= round(scor(cel_mai_bun, inc[cel_mai_bun]), 6):
		return al_meu
	return cel_mai_bun


def vecine(puncte, c, mele=()):
	"""How many networks (besides the user's) are heard on channel c and those overlapping with it (at most 4 on one side)."""
	return sum(1 for i, p in enumerate(puncte) if i not in mele and p["canal"] is not None and
		abs(p["canal"] - c) < len(PONDERI))


def analiza(puncte, bssid_meu=None, ssid_meu=None, poarta=""):
	"""Everything the screen and page show: channels 1-13 (networks, load, bar percentage, level), heard networks
	(strongest first), recommended channel, user's router channel, and explanation."""
	mele = ale_mele(puncte, bssid_meu, ssid_meu)
	inc = incarcari(puncte, mele)
	al_meu = None
	for i in sorted(mele):
		if puncte[i]["canal"] is not None and (not bssid_meu or puncte[i]["bssid"] == bssid_meu.lower()):
			al_meu = puncte[i]["canal"]
			break
	if al_meu is None:
		for i in sorted(mele):
			if puncte[i]["canal"] is not None:
				al_meu = puncte[i]["canal"]
				break
	rec = recomandat(inc, al_meu)
	canale = []
	for c in CANALE:
		canale.append({"canal": c, "retele": sum(1 for i, p in enumerate(puncte) if i not in mele and p["canal"] == c),
			"incarcare": round(inc[c], 2), "procent": int(round(min(100.0, 100.0 * inc[c] / INCARCARE_PLINA))),
			"nivel": nivel(inc[c]), "nivel_text": text_nivel(nivel(inc[c])), "al_meu": c == al_meu, "recomandat": c == rec})
	retele = []
	for i, p in enumerate(puncte):
		retele.append({"nume": p["nume"] or _("(rețea ascunsă)"), "bssid": p["bssid"], "canal": p["canal"],
			"banda": p["banda"], "dbm": p["dbm"], "treapta": p["treapta"], "semnal": cuvant_semnal(p["dbm"]),
			"a_mea": i in mele})
	retele.sort(key=lambda r: (-(r["dbm"] if r["dbm"] is not None else -999), r["nume"].lower()))
	pe24 = [p for p in puncte if p["canal"] is not None]
	alte = [p for p in puncte if p["canal"] is None]
	return {
		"canale": canale,
		"retele": retele,
		"recomandat": rec,
		"al_meu": al_meu,
		"numar": len(pe24),
		"numar_alte_benzi": len(alte),
		"explicatie": explicatie(puncte, mele, inc, rec, al_meu, poarta),
	}


def explicatie(puncte, mele, inc, rec, al_meu, poarta=""):
	"""A few simple phrases: which channel, why, and how to change it."""
	fraze = []
	n_rec = vecine(puncte, rec, mele)
	if not [p for i, p in enumerate(puncte) if i not in mele and p["canal"] is not None]:
		fraze.append(_("Receptorul nu găsește nicio altă rețea de 2,4 GHz: orice canal e liber."))
	elif n_rec == 0:
		fraze.append(_("Pe canalul %d și pe cele de lângă el nu e nicio altă rețea.") % rec)
	elif nivel(inc[rec]) == LIBER:
		fraze.append(_("Pe canalul %d și pe cele de lângă el sunt %d rețele, dar cu semnal slab.") % (rec, n_rec))
	else:
		fraze.append(_("Pe canalul %d și pe cele de lângă el sunt %d rețele: e cel mai puțin aglomerat, dar tot nu e liber.")
			% (rec, n_rec))
	if al_meu is not None:
		if al_meu == rec:
			fraze.append(_("Routerul tău e deja pe acest canal. Nu e nevoie de nicio schimbare."))
		elif al_meu in inc and scor(al_meu, inc[al_meu]) - scor(rec, inc[rec]) < DIFERENTA_MICA:
			fraze.append(_("Routerul tău e pe canalul %d, aproape la fel de liber. Schimbarea ar ajuta puțin.") % al_meu)
		elif al_meu in inc:
			fraze.append(_("Routerul tău e pe canalul %d, unde sunt %d rețele vecine. Pe canalul %d ar fi mai puțină înghesuială.")
				% (al_meu, vecine(puncte, al_meu, mele), rec))
		else:
			fraze.append(_("Routerul tău e pe canalul %d. Pe canalul %d ar fi mai puțină înghesuială.") % (al_meu, rec))
	else:
		fraze.append(_("Receptorul nu e legat prin Wi-Fi, deci nu știe care e rețeaua ta: în socoteală intră toate rețelele găsite."))
	if rec in NESUPRAPUSE:
		fraze.append(_("Canalele 1, 6 și 11 nu se suprapun unul cu altul; de aceea sunt alese întâi."))
	else:
		fraze.append(_("Canalele 1, 6 și 11 sunt mai aglomerate aici; canalul %d e totuși mai liber.") % rec)
	if poarta:
		fraze.append(_("Canalul se schimbă din pagina routerului (de obicei http://%s), la setările Wi-Fi de 2,4 GHz.") % poarta)
	else:
		fraze.append(_("Canalul se schimbă din pagina routerului, la setările Wi-Fi de 2,4 GHz."))
	return fraze


# ---------------------------------------------------------------- search (on thread enigma2, without waiting)

_ultima = [None]


def ultima():
	"""Last result (from the TV or web page), or None."""
	return _ultima[0]


class Cautare(object):
	"""A search on the `placa` card. gata(result) is called once, on the enigma2 thread: result = {"stare": "gata",
	"sursa": "wpa_cli" / "iwlist", ...analysis()} or {"stare": "eroare", "mesaj": ...}. `control`: WlanControl factory
	(probes return a fake one); `poarta`: the function providing the router address (for the router page phrase)."""

	def __init__(self, placa, gata, control=None, poarta=None, ceas=None):
		if control is None:
			from Components.WlanControl import WlanControl as control
		self.placa = placa
		self.gata_fn = gata
		self.control = control(placa)
		self.poarta = poarta or _poarta_implicita
		self.ceas = ceas
		self.terminata = False
		self.oprita = False

	def porneste(self):
		self.control.ensureSupplicant(self._pornit)

	def opreste(self):
		self.oprita = True
		self.control.stop()

	def _pornit(self, bun):
		if self.oprita:
			return
		if not bun:
			self._iwlist()
			return
		self.control.scan(self._cautat, raw=True)

	def _cautat(self, text):
		if self.oprita:
			return
		if text is None:
			self._iwlist()
			return
		puncte = citeste_scan_results(text)
		self.control.status(lambda st: self._cu_stare(puncte, st, "wpa_cli"))

	def _cu_stare(self, puncte, st, sursa):
		if self.oprita:
			return
		bssid = ssid = None
		if (st or {}).get("wpa_state") == "COMPLETED":
			bssid = st.get("bssid")
			ssid = _ssid_bytes(st.get("ssid", "")) if st.get("ssid") else None
		self._termina(puncte, bssid, ssid, sursa)

	def _iwlist(self):
		def sus(_cod, _iesire):
			if self.oprita:
				return
			self.control.execute(("iwlist", self.placa, "scan"), cautat)

		def cautat(cod, iesire):
			if self.oprita:
				return
			if cod != 0 or "Cell" not in (iesire or ""):
				if cod == 0 and "No scan results" in (iesire or ""):
					self._termina([], None, None, "iwlist")
					return
				self._eroare(_("Căutarea rețelelor n-a reușit. Încearcă din nou."))
				return
			self._termina(citeste_iwlist(iesire), None, None, "iwlist")
		self.control.execute(("ip", "link", "set", self.placa, "up"), sus)

	def _termina(self, puncte, bssid, ssid, sursa):
		if self.terminata:
			return
		self.terminata = True
		try:
			poarta = self.poarta() or ""
		except Exception:
			poarta = ""
		rez = analiza(puncte, bssid, ssid, poarta)
		rez["stare"] = "gata"
		rez["sursa"] = sursa
		rez["placa"] = self.placa
		_ultima[0] = rez
		self.gata_fn(rez)

	def _eroare(self, mesaj):
		if self.terminata:
			return
		self.terminata = True
		self.gata_fn({"stare": "eroare", "mesaj": mesaj, "placa": self.placa})


def _poarta_implicita():
	try:
		from Components import HdsStareRetea
		return HdsStareRetea.legatura().get("poarta") or ""
	except Exception:
		return ""


def placi_wifi(sysfs="/sys/class/net"):
	"""Receiver Wi-Fi cards (by WlanTools.getWlanDriver), in name order."""
	import os
	try:
		from Components import WlanTools
		nume = sorted(os.listdir(sysfs))
	except (ImportError, OSError):
		return []
	return [n for n in nume if WlanTools.getWlanDriver(n, sysfs) is not None]
