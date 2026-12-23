# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCautareTv.py (SCN1312A, 0.8.2): the TV during channel search.
#
# Eduard, 13.12.2026 21:40 (Supreme SF8008): search on satellite (Hotbird, satellite tuner) and behind and to the right of
# the window remained the FROZEN image of the cable channel (other tuner). The search screen always stopped the channel
# (nav.stopService), and the HiSilicon decoder holds the last frame (zapmode "hold").
#
# Now:
# - trebuie_oprit(): the channel stops only when its tuner is actually one of the search tuners or linked to them
#   (loopthrough / "equal to" / "second cable of", Unicable linked to the same cable, same FBC set); for cable and
#   terrestrial, any other cable/terrestrial tuner (they can share the same jack); a stream from the local server (8001,
#   17999) holds a tuner we don't know, so it stops; a channel without a tuner (IPTV, a recording) continues. What
#   cannot be known for sure = stopped, as before.
# - when the channel has stopped, the screen puts a black background under it (Screens/HdsEcranNegru.HdsEcranNegruFond), so the
#   frozen frame is no longer visible; coverage via OSD, without writes in /proc/stb/video (same path as IPF1 for the 4K message).
#
# The file imports nothing from enigma on loading (PC tests use functions with fake objects).


NECUNOSCUT = "necunoscut"
SERVERE_LOCALE = ("127.0.0.1:8001", "localhost:8001", "127.0.0.1:17999", "localhost:17999",
	"127.0.0.1%3a8001", "127.0.0.1%3A8001", "localhost%3a8001", "localhost%3A8001",
	"127.0.0.1%3a17999", "127.0.0.1%3A17999")


def _ref_text(ref):
	try:
		return ref.toString() or ""
	except Exception:
		return ""


def _e_dvb_viu(text):
	"""DVB reference of a channel tuned on a tuner (1:...), not a recording (which has the path in field 11)."""
	parti = text.split(":")
	if len(parti) < 10 or parti[0] != "1":
		return False
	cale = ":".join(parti[10:]).strip() if len(parti) > 10 else ""
	return not cale


def tunerul_canalului(nav):
	"""Tuner held by the currently running channel: its number, None when channel holds no tuner (nothing started,
	IPTV, playing a recording) or UNKNOWN (a DVB channel without tuner_number, a local server stream)."""
	try:
		ref = nav.getCurrentlyPlayingServiceReference()
	except Exception:
		return NECUNOSCUT
	if ref is None:
		return None
	text = _ref_text(ref)
	if not text or any(s in text for s in SERVERE_LOCALE):
		return NECUNOSCUT
	try:
		serviciu = nav.getCurrentService()
		fe = serviciu.frontendInfo() if serviciu is not None else None
		date = fe.getAll(True) if fe is not None else None
	except Exception:
		date = None
	tuner = (date or {}).get("tuner_number") if isinstance(date, dict) else None
	if isinstance(tuner, int) and tuner >= 0:
		return tuner
	return NECUNOSCUT if _e_dvb_viu(text) else None


def _e_satelit(nimmgr, slot):
	try:
		return bool(nimmgr.nim_slots[slot].isCompatible("DVB-S"))
	except Exception:
		return None


def grupa_tunerului(nimmgr, slot):
	"""Satellite tuners sharing signal with `slot` (including itself): links in configuration in both directions
	(loopthrough, equal, satposdepends, Unicable linked) and FBC set. Reads configuration only."""
	sloturi = list(range(len(getattr(nimmgr, "nim_slots", []) or [])))
	parinte = dict((s, s) for s in sloturi)

	def radacina(s):
		while parinte.get(s, s) != s:
			s = parinte[s]
		return s

	def uneste(a, b):
		if a in parinte and b in parinte:
			parinte[radacina(a)] = radacina(b)

	seturi_fbc = {}
	for s in sloturi:
		try:
			cfg = nimmgr.getNimConfig(s)
		except Exception:
			cfg = None
		mod = getattr(getattr(cfg, "configMode", None), "value", None)
		if mod in ("loopthrough", "equal", "satposdepends"):
			try:
				uneste(s, int(cfg.connectedTo.value))
			except (AttributeError, TypeError, ValueError):
				pass
		try:
			avansat = cfg.advanced
			if avansat.unicableconnected.value:
				uneste(s, int(avansat.unicableconnectedTo.value))
		except (AttributeError, KeyError, TypeError, ValueError):
			pass
		nim = nimmgr.nim_slots[s]
		if getattr(nim, "fbc_role", 0):
			cheie = getattr(nim, "fbc_set_id", None)
			if cheie is not None:
				seturi_fbc.setdefault(cheie, []).append(s)
	for membri in seturi_fbc.values():
		for s in membri[1:]:
			uneste(membri[0], s)
	if slot not in parinte:
		return {slot}
	r = radacina(slot)
	return set(s for s in sloturi if radacina(s) == r)


def tunere_cautare(scanList):
	tunere = []
	for trecere in scanList or ():
		try:
			feid = int(trecere["feid"])
		except (KeyError, TypeError, ValueError):
			return None
		if feid not in tunere:
			tunere.append(feid)
	return tunere


def trebuie_oprit(nimmgr, scanList, tuner):
	"""True when the channel from `tuner` (tunerul_canalului) must be stopped for the `scanList` search."""
	if tuner is None:
		return False
	if tuner == NECUNOSCUT:
		return True
	tunere = tunere_cautare(scanList)
	if not tunere:
		return True
	sat_canal = _e_satelit(nimmgr, tuner)
	for feid in tunere:
		if feid == tuner:
			return True
		sat_cautare = _e_satelit(nimmgr, feid)
		if sat_canal is None or sat_cautare is None:
			return True
		if sat_cautare and sat_canal:
			try:
				if tuner in grupa_tunerului(nimmgr, feid):
					return True
			except Exception:
				return True
		elif not sat_cautare and not sat_canal:
			# cable / terrestrial: two tuners can be on the same jack (combo, shared cable); as before
			return True
	return False


def hotarare(nav, nimmgr, scanList):
	"""(stop, tuner) for search screen; any error = stopped, as before."""
	try:
		tuner = tunerul_canalului(nav)
		return trebuie_oprit(nimmgr, scanList, tuner), tuner
	except Exception as e:
		print("[HdsCautareTv] hotararea: %r" % (e,))
		return True, NECUNOSCUT


def nota_intrerupere(slot, nimmgr=None):
	"""Row from search preparation (ScanerTerestru / ScanerCablu / ScanerAtsc, and web page, which uses the same
	preparation): "Channel interrupting..." only when it actually interrupts; when current channel is on another
	tuner, says it continues. Without Navigation (PC tests) or at any error: previous text."""
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		if nimmgr is None:
			from Components.NimManager import nimmanager as nimmgr
		if (nav is not None and slot is not None and nav.getCurrentlyPlayingServiceReference() is not None
				and not trebuie_oprit(nimmgr, [{"feid": slot}], tunerul_canalului(nav))):
			return _("Canalul de acum merge mai departe: căutarea folosește alt tuner.")
	except Exception:
		pass
	return _("Canalul se întrerupe pe durata căutării.")


# ---- type of found channels (summary, list from screen, right panel) ---- The
# kernel gives only service_type DECLARED in SDT (EN 300 468, 87 table), not resolution and not video stream from
# PMT. So the summary says only what the channel declares, by codec, and nothing called HD without proof (Eduard
# 13.12 21:48: "how does it know they are HD and
#   4K if it didn't scan them in detail?"): 0x11 MPEG-2 (HD) ->
#   "mpeg2" 0x16, 0x19, 0x1c MPEG-4 AVC / H.264 (SD, HD, 3D) ->
#   "h264" 0x1f HEVC / H.265 (any resolution) -> "hevc" 0x20 HEVC
#   UHD (declared UHD) -> "uhd" (counted also at HEVC; the only "4K" with proof) 0x01, 0x86, 0xc3 "digital
#   television" without codec -> "tv" (undeclared: on cable and H.264 HD channels have 0x01) True HD/4K asks
# for real resolution (PMT/video stream): proposed as option, not done (would lengthen search).

TIPURI_TV = (0x01, 0x11, 0x16, 0x19, 0x1c, 0x1f, 0x20, 0x86, 0xc3)
TIPURI_MPEG2 = (0x11,)
TIPURI_H264 = (0x16, 0x19, 0x1c)
TIPURI_HEVC = (0x1f, 0x20)
TIPURI_UHD = (0x20,)
TIPURI_RADIO = (0x02, 0x0a)
CODECURI = ("mpeg2", "h264", "hevc", "nedeclarat")   # disjoint buckets: their sum = TV
CHEI_NUMARARE = ("tv", "mpeg2", "h264", "hevc", "uhd", "nedeclarat", "radio")


def felul(tip, nume=""):
	""""mpeg2", "h264", "hevc", "uhd" (HEVC declared UHD), "tv" (TV with type without codec), "radio" or "data" (anything
	not TV or radio: PPV Bundle, DI622, IEPG Data, ...). Only by declared type; name doesn't matter."""
	if tip in TIPURI_RADIO:
		return "radio"
	if tip not in TIPURI_TV:
		return "date"
	if tip in TIPURI_UHD:
		return "uhd"
	if tip in TIPURI_HEVC:
		return "hevc"
	if tip in TIPURI_H264:
		return "h264"
	if tip in TIPURI_MPEG2:
		return "mpeg2"
	return "tv"


def numara_fel(n, fel):
	"""Adds a TV/radio service of type `fel` to the `n` count (CHEI_NUMARARE keys); False for "data"."""
	if fel == "radio":
		n["radio"] = n.get("radio", 0) + 1
		return True
	if fel == "date":
		return False
	n["tv"] = n.get("tv", 0) + 1
	if fel == "uhd":
		n["uhd"] = n.get("uhd", 0) + 1
		fel = "hevc"
	k = fel if fel in CODECURI else "nedeclarat"
	n[k] = n.get(k, 0) + 1
	return True


def text_codecuri(n, scurt=False, randuri=False):
	""""MPEG-2: 3 · MPEG-4 (H.264): 120 · HEVC (H.265): 9 (4K: 2) · undeclared type: 300" (only what is not 0), or ""
	when there is no TV channel. short: for panel and screen when space is limited ("H.264 120 · HEVC 9 (4K 2) ·
	undeclared 300"); rows: "undeclared" on second row (panel: long label scrolls, doesn't split itself). Codec
	names are not translated; "undeclared type" is."""
	parti = []
	sep = u" " if scurt else u": "
	for k, eticheta in (("mpeg2", u"MPEG-2"), ("h264", u"H.264" if scurt else u"MPEG-4 (H.264)"),
			("hevc", u"HEVC" if scurt else u"HEVC (H.265)")):
		v = n.get(k) or 0
		if v:
			t = eticheta + sep + u"%d" % v
			if k == "hevc" and n.get("uhd"):
				t += u" (4K" + sep + u"%d)" % n["uhd"]
			parti.append(t)
	v = n.get("nedeclarat") or 0
	if not v:
		return u" · ".join(parti)
	nedeclarat = (_t("nedeclarat") if scurt else _t("tip nedeclarat")) + sep + u"%d" % v
	if randuri and parti:
		return u" · ".join(parti) + u"\n" + nedeclarat
	return u" · ".join(parti + [nedeclarat])


# ---- previous list, for "missing" ----

def _lamedb(dosar):
	# Match the database loaded by eDVBDB. Older scans could leave a stale
	# v5 alongside it, even when both files now have identical timestamps.
	for nume in ("lamedb", "lamedb5"):
		cale = "%s/%s" % (dosar, nume)
		try:
			with open(cale, "rb") as f:
				linii = f.read().decode("utf-8", "replace").splitlines()
		except (IOError, OSError):
			continue
		if nume == "lamedb5":
			return nume, linii, 0
		try:
			start = linii.index("services") + 1
		except ValueError:
			continue
		# A complete empty section is valid. Only count an end marker at
		# a record boundary, since a service name can itself be "end".
		if any(linii[i] == "end" for i in range(start, len(linii), 3)):
			return nume, linii, start
	return None, None, 0


def _reper_satelit(repere, cheie, parametri):
	"""Keep the original satellite tuning data, before the scan writes any new services."""
	try:
		ns, tsid, onid = (int(x, 16) for x in cheie.split(":"))
		f, sr, pol, _fec, poz = map(int, parametri.split(":", 5)[:5])
	except ValueError:
		return
	if -1800 <= poz < 3600 and ns >> 16 == poz % 3600:
		repere.append((tsid, onid, poz % 3600, f, pol, sr))


def citeste_lamedb(dosar="/etc/enigma2", repere=None):
	"""{(namespace, tsid, onid): {sid: (name, type)}} from channel list on disk (lamedb5 or lamedb), or None."""
	fel, linii, i = _lamedb(dosar)
	if fel is None:
		return None
	rez = {}

	def pune(sid, ns, tsid, onid, tip, nume):
		try:
			cheie = (int(ns, 16) & 0xFFFFFFFF, int(tsid, 16), int(onid, 16))
			rez.setdefault(cheie, {})[int(sid, 16)] = (nume, int(tip))
		except ValueError:
			pass

	if fel == "lamedb5":
		for linie in linii:
			if repere is not None and linie.startswith("t:"):
				cheie, sep, parametri = linie[2:].partition(",s:")
				if sep:
					_reper_satelit(repere, cheie, parametri)
			if not linie.startswith("s:"):
				continue
			antet, _v, rest = linie[2:].partition(",")
			parti = antet.split(":")
			if len(parti) < 5:
				continue
			nume = rest[1:rest.find('"', 1)] if rest.startswith('"') else ""
			pune(parti[0], parti[1], parti[2], parti[3], parti[4], nume)
		return rez
	if repere is not None:
		for nr, linie in enumerate(linii):
			if linie == "end":
				break
			if nr and linie.lstrip().startswith("s "):
				_reper_satelit(repere, linii[nr - 1], linie.lstrip()[2:])
	while i + 1 < len(linii) and linii[i] != "end":
		parti = linii[i].split(":")
		if len(parti) >= 5:
			pune(parti[0], parti[1], parti[2], parti[3], parti[4], linii[i + 1])
		i += 3
	return rez


class Instantaneu(object):
	"""Previous list, read on a thread at the beginning of the search (nothing on the enigma2 thread); `date` None until finished."""

	def __init__(self, dosar="/etc/enigma2", porneste=True):
		self.date = None
		self.repere = ()
		self.dosar = dosar
		if porneste:
			import threading
			fir = threading.Thread(target=self._citeste, name="hds-cautare-lista")
			fir.daemon = True
			fir.start()

	def _citeste(self):
		try:
			repere = []
			self.date = citeste_lamedb(self.dosar, repere)
			self.repere = repere
		except Exception as e:
			print("[HdsCautareTv] lista de dinainte: %r" % (e,))


def alti_sateliti(treceri, repere, catalog):
	"""Match actual satellite transports, never a lock or an advertised frequency alone."""
	prinse = {}
	for tps, _servicii, eroare, retele in treceri.values():
		if eroare:
			continue
		# Index each pass separately. The same network ID can recur on another satellite.
		nit = {}
		for r in retele:
			for m in r[3]:
				if len(m) >= 9 and m[2] == 0 and 0 <= m[7] < 3600:
					nit.setdefault((r[0], m[0], m[1]), []).append((m[7], m[3], m[8], m[4] * 1000))
		for t in tps:
			# getScannedTransponders: only tuned rows with an observed channel ID.
			if len(t) < 10 or t[0] != 0 or not t[5] or not t[6] or not 0 <= t[1] < 3600:
				continue
			if not (0 < t[8] < 65535 and 0 < t[9] < 65535):
				continue
			muxuri = nit.get((t[12], t[8], t[9]), ()) if len(t) > 12 and t[12] >= 0 else ()
			prinse.setdefault((t[8], t[9]), []).append((t, muxuri))
	if not prinse:
		return []

	vechi, xml = {}, {}
	for tsid, onid, poz, f, pol, sr in repere:
		if (tsid, onid) in prinse:
			vechi.setdefault((tsid, onid), []).append((poz, f, pol, sr))
	# NimManager already holds satellites.xml. Ignore entries without both IDs.
	for poz, lista in catalog.items():
		for x in lista:
			if len(x) >= 12 and (x[10], x[11]) in prinse:
				xml.setdefault((x[10], x[11]), []).append((poz, x[1], x[3], x[2]))

	def coincide(t, f, pol, sr):
		return (pol == t[3] and 0 <= pol <= 3 and f > 0 and sr > 0 and
			abs(t[2] - f) <= min(2000, sr // 2000) and abs(t[4] - sr) <= sr // 100)

	def aproape(a, b):
		return min((a - b) % 3600, (b - a) % 3600) < 5

	def pozitii(t, date):
		return {p for p, f, pol, sr in date if 0 <= p < 3600 and coincide(t, f, pol, sr)}

	gasite = set()
	for pereche, receptii in prinse.items():
		for t, muxuri in receptii:
			lista = pozitii(t, vechi.get(pereche, ()))
			candidati = pozitii(t, xml.get(pereche, ()))
			# Ignore a reversed east/west flag in the NIT, as in the tuner.
			candidati.update(p for p in pozitii(t, muxuri) if not aproape(t[1], -p))
			# A previous scan may have saved the same carrier under both positions.
			# Resolve that tie only if an independent source confirms one of them.
			if len(candidati) != 1 or not candidati.issubset(lista):
				candidati.update(lista)
			if len(candidati) == 1:
				poz = next(iter(candidati))
				if not aproape(t[1], poz):
					gasite.add((t[1], poz))
	return sorted(gasite)


def disparute(vechi, transpondere, servicii):
	"""TV and radio channels from previous list on transponders that gave tables now (transponders: getScannedTransponders
	tuples, [6] is id, [7..9] namespace/tsid/onid) and which were not found again (services: getFoundServices
	tuples). [(name, type)] or None when previous list is unknown."""
	if vechi is None:
		return None
	gasite = set()
	for s in servicii or ():
		try:
			gasite.add((int(s[1]) & 0xFFFFFFFF, int(s[2]), int(s[3]), int(s[0])))
		except (IndexError, TypeError, ValueError):
			continue
	lipsa = []
	vazute = set()
	for t in transpondere or ():
		try:
			if not t[6]:
				continue
			cheie = (int(t[7]) & 0xFFFFFFFF, int(t[8]), int(t[9]))
		except (IndexError, TypeError, ValueError):
			continue
		if cheie in vazute:
			continue
		vazute.add(cheie)
		for sid, (nume, tip) in (vechi.get(cheie) or {}).items():
			if cheie + (sid,) not in gasite and felul(tip, nume) != "date":
				lipsa.append((nume, tip))
	return lipsa


# ---- list of found channels from search screen ----

def _t(text):
	try:
		return _(text)
	except NameError:
		return text


SEMNE = {"mpeg2": u"MPEG-2", "h264": u"H.264", "hevc": u"HEVC", "uhd": u"HEVC 4K"}


class ListaGasite(object):
	"""Last `lungime` rows of the list on the screen (instead of empty names in FIFOList): data services (PPV Bundle,
	DI622, IEPG Data, Fusion BGDL: type 0x0C and anything that is not TV or radio) do not enter, but are counted;
	same name and type multiple times (Sky Sport24 x3) is a single row with "×3", moved to the end; to the right of
	the name the declared codec (MPEG-2, H.264, HEVC, 4K only for declared UHD HEVC), Radio (TV with type without codec: no
	sign) and "encoded" when known (marcheaza_codate)."""

	def __init__(self, lungime=10):
		self.lungime = lungime
		self.randuri = []          # [name, type, number]
		self.codate = set()        # names seen as encoded (from getFoundServices, on transponder)
		self.date = 0

	def adauga(self, nume, tip):
		"""True if screen list changed."""
		fel = felul(tip, nume)
		if fel == "date":
			self.date += 1
			return False
		for i, r in enumerate(self.randuri):
			if r[0] == nume and r[1] == fel:
				r[2] += 1
				self.randuri.append(self.randuri.pop(i))
				return True
		self.randuri.append([nume, fel, 1])
		del self.randuri[:-self.lungime]
		return True

	def marcheaza_codate(self, nume_codate):
		"""True if any row in screen changed."""
		inainte = [r[0] in self.codate for r in self.randuri]
		self.codate |= set(nume_codate)
		return inainte != [r[0] in self.codate for r in self.randuri]

	def text(self, r):
		semne = []
		eticheta = SEMNE.get(r[1])
		if eticheta:
			semne.append(eticheta)
		elif r[1] == "radio":
			semne.append(_t("Radio"))
		if r[0] in self.codate:
			semne.append(_t("codat"))
		t = r[0] or "?"
		if r[2] > 1:
			t += u" ×%d" % r[2]
		if semne:
			t += u"   " + u" · ".join(semne)
		return t

	def texte(self):
		return [self.text(r) for r in self.randuri]


def numara_trecerea(servicii, vechi=None, cache=None, marcate=()):
	"""Count a single snapshot. Cache stable service metadata only. Access can
	change even for an existing key and is independent of the display name."""
	n = dict.fromkeys(CHEI_NUMARARE, 0)
	n.update(date=0, liber=0, codat=0, nou=0 if vechi is not None else None)
	codate = set()
	if cache is None:
		cache = {}
	for s in servicii or ():
		if len(s) < 8:
			continue
		cheie = s[:5]
		d = cache.get(cheie)
		if d is None:
			try:
				sid, ns, tsid, onid, tip = int(s[0]), int(s[1]) & 0xFFFFFFFF, int(s[2]), int(s[3]), int(s[4])
			except (IndexError, TypeError, ValueError):
				continue
			d = cache[cheie] = (felul(tip, s[5]),
				vechi is not None and sid not in (vechi.get((ns, tsid, onid)) or {}))
		fel, nou = d
		if not numara_fel(n, fel):
			n["date"] += 1
			continue
		if cheie in marcate or s[7]:
			n["codat"] += 1
			codate.add(s[5])
		else:
			n["liber"] += 1
		if nou:
			n["nou"] += 1
	return n, codate


def aduna(a, b):
	"""Counts of two passes (None remains None)."""
	if a is None:
		return dict(b)
	return dict((k, (a.get(k) + b.get(k)) if a.get(k) is not None and b.get(k) is not None else None) for k in b)


# ---- background search ----
FUNDAL = []   # searches left in background (Components/ServiceScan.hdsMutaInFundal), kept alive until end


class Gol(object):
	"""Replaces closed screen labels: any called method does nothing and returns empty text."""

	def __getattr__(self, nume):
		if nume.startswith("__"):
			raise AttributeError(nume)
		return lambda *a, **k: ""


def poate_in_fundal(config_usage, scan, canal_oprit, din_asistent):
	"""Search can move to background: setting is on, search is running, channel was not stopped (is on another
	tuner), no result selection at end (Confirm results), no operator selection and not from assistant."""
	try:
		if not config_usage.hds_scan_fundal.value:
			return False
	except AttributeError:
		return False
	if scan is None or canal_oprit or din_asistent:
		return False
	try:
		if scan.isDone():
			return False
	except AttributeError:
		return False      # search has not started yet (status set at CScan.doRun)
	return not getattr(scan, "confirmResults", False) and getattr(scan, "hdsOperatorCriteriu", None) is None
