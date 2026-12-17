# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCautareTv.py (SCN1312A, 0.8.2): televizorul in timpul cautarii de canale.
#
# Eduard, 13.12.2026 21:40 (Supreme SF8008): cauta pe satelit (Hotbird, tunerul de satelit) si in spate si in dreapta
# ferestrei ramanea imaginea INGHETATA a canalului de pe cablu (alt tuner). Ecranul de cautare oprea canalul mereu
# (nav.stopService), iar decodorul HiSilicon tine ultimul cadru (zapmode „hold”).
#
# Acum:
# - trebuie_oprit(): canalul se opreste numai cand tunerul lui e chiar unul din tunerele cautarii sau legat de ele
#   (loopthrough / „equal to” / „second cable of”, Unicable legat de acelasi cablu, acelasi set FBC); la cablu si
#   terestru, orice alt tuner de cablu/terestru (pot imparti aceeasi mufa); un flux de la serverul local (8001, 17999)
#   tine un tuner pe care nu-l stim, deci se opreste; un canal fara tuner (IPTV, o inregistrare) merge mai departe.
#   Ce nu se poate afla sigur = oprit, ca inainte.
# - cand canalul s-a oprit, ecranul pune sub el fondul negru (Screens/HdsEcranNegru.HdsEcranNegruFond), ca nu se mai
#   vada cadrul inghetat; acoperire prin OSD, fara scrieri in /proc/stb/video (aceeasi cale ca IPF1 la mesajul 4K).
#
# Fisierul nu importa nimic din enigma la incarcare (probele de pe PC folosesc functiile cu obiecte false).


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
	"""Referinta DVB a unui canal acordat pe tuner (1:...), nu o inregistrare (care are calea in campul 11)."""
	parti = text.split(":")
	if len(parti) < 10 or parti[0] != "1":
		return False
	cale = ":".join(parti[10:]).strip() if len(parti) > 10 else ""
	return not cale


def tunerul_canalului(nav):
	"""Tunerul tinut de canalul care merge acum: numarul lui, None cand canalul nu tine niciun tuner (nimic pornit,
	IPTV, o inregistrare redata) sau NECUNOSCUT (un canal DVB fara tuner_number, un flux al serverului local)."""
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
	"""Tunerele de satelit care impart semnalul cu `slot` (inclusiv el): legaturile din configurare in ambele sensuri
	(loopthrough, equal, satposdepends, Unicable legat) si setul FBC. Citeste numai configurarea."""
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
	"""True cand canalul de pe `tuner` (tunerul_canalului) trebuie oprit pentru cautarea `scanList`."""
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
			# cablu / terestru: doua tunere pot fi pe aceeasi mufa (combo, cablu impartit); ca inainte
			return True
	return False


def hotarare(nav, nimmgr, scanList):
	"""(opreste, tuner) pentru ecranul de cautare; orice eroare = oprit, ca inainte."""
	try:
		tuner = tunerul_canalului(nav)
		return trebuie_oprit(nimmgr, scanList, tuner), tuner
	except Exception as e:
		print("[HdsCautareTv] hotararea: %r" % (e,))
		return True, NECUNOSCUT


def nota_intrerupere(slot, nimmgr=None):
	"""Randul din pregatirea cautarii (ScanerTerestru / ScanerCablu / ScanerAtsc, si pagina web, care foloseste aceeasi
	pregatire): „Canalul se întrerupe...” numai cand chiar se intrerupe; cand canalul de acum e pe alt tuner, spune ca
	merge mai departe. Fara Navigation (probele de pe PC) sau la orice eroare: textul de dinainte."""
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


# ---- felul canalelor gasite (rezumatul, lista din ecran, panoul din dreapta) ----
# Nucleul da numai service_type DECLARAT in SDT (EN 300 468, tabelul 87), nu rezolutia si nu fluxul video din PMT. Deci
# rezumatul spune numai ce declara canalul, pe codec, si nimic numit HD fara dovada (Eduard 13.12 21:48: „de unde stie
# ca sunt HD si 4K daca nu le-a scanat detaliat?”):
#   0x11                MPEG-2 (HD)                         -> "mpeg2"
#   0x16, 0x19, 0x1c    MPEG-4 AVC / H.264 (SD, HD, 3D)     -> "h264"
#   0x1f                HEVC / H.265 (orice rezolutie)      -> "hevc"
#   0x20                HEVC UHD (declarat UHD)             -> "uhd" (numarat si la HEVC; singurul „4K” cu dovada)
#   0x01, 0x86, 0xc3    „televiziune digitala” fara codec   -> "tv" (nedeclarat: pe cablu si canalele H.264 HD au 0x01)
# HD/4K adevarat cere rezolutia reala (PMT/fluxul video): propus ca optiune, nefacut (ar lungi cautarea).

TIPURI_TV = (0x01, 0x11, 0x16, 0x19, 0x1c, 0x1f, 0x20, 0x86, 0xc3)
TIPURI_MPEG2 = (0x11,)
TIPURI_H264 = (0x16, 0x19, 0x1c)
TIPURI_HEVC = (0x1f, 0x20)
TIPURI_UHD = (0x20,)
TIPURI_RADIO = (0x02, 0x0a)
CODECURI = ("mpeg2", "h264", "hevc", "nedeclarat")   # galeti disjuncte: suma lor = TV
CHEI_NUMARARE = ("tv", "mpeg2", "h264", "hevc", "uhd", "nedeclarat", "radio")


def felul(tip, nume=""):
	"""„mpeg2”, „h264”, „hevc”, „uhd” (HEVC declarat UHD), „tv” (TV cu tipul fara codec), „radio” sau „date” (orice nu
	e TV sau radio: PPV Bundle, DI622, IEPG Data, ...). Numai dupa tipul declarat; numele nu conteaza."""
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
	"""Adauga un serviciu TV/radio de felul `fel` in numaratoarea `n` (cheile CHEI_NUMARARE); False pentru „date”."""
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
	"""„MPEG-2: 3 · MPEG-4 (H.264): 120 · HEVC (H.265): 9 (4K: 2) · tip nedeclarat: 300” (numai ce nu e 0), sau "" cand
	nu e niciun canal TV. scurt: pentru panou si ecran cand nu e loc („H.264 120 · HEVC 9 (4K 2) · nedeclarat 300”);
	randuri: „nedeclarat” pe randul al doilea (panoul: eticheta lunga deruleaza, nu se imparte singura). Numele
	codecurilor nu se traduc; „tip nedeclarat” da."""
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


# ---- lista de dinainte, pentru „dispărute” ----

def _lamedb(dosar):
	for nume in ("lamedb5", "lamedb"):
		cale = "%s/%s" % (dosar, nume)
		try:
			with open(cale, "rb") as f:
				return nume, f.read().decode("utf-8", "replace")
		except (IOError, OSError):
			continue
	return None, ""


def citeste_lamedb(dosar="/etc/enigma2"):
	"""{(namespace, tsid, onid): {sid: (nume, tip)}} din lista de canale de pe disc (lamedb5 sau lamedb), sau None."""
	fel, text = _lamedb(dosar)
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
		for linie in text.splitlines():
			if not linie.startswith("s:"):
				continue
			antet, _v, rest = linie[2:].partition(",")
			parti = antet.split(":")
			if len(parti) < 5:
				continue
			nume = rest[1:rest.find('"', 1)] if rest.startswith('"') else ""
			pune(parti[0], parti[1], parti[2], parti[3], parti[4], nume)
		return rez
	linii = text.splitlines()
	try:
		i = linii.index("services") + 1
	except ValueError:
		return rez
	while i + 1 < len(linii) and linii[i] != "end":
		parti = linii[i].split(":")
		if len(parti) >= 5:
			pune(parti[0], parti[1], parti[2], parti[3], parti[4], linii[i + 1])
		i += 3
	return rez


class Instantaneu(object):
	"""Lista de dinainte, citita pe un fir la inceputul cautarii (nimic pe firul enigma2); `date` None pana e gata."""

	def __init__(self, dosar="/etc/enigma2", porneste=True):
		self.date = None
		self.dosar = dosar
		if porneste:
			import threading
			fir = threading.Thread(target=self._citeste, name="hds-cautare-lista")
			fir.daemon = True
			fir.start()

	def _citeste(self):
		try:
			self.date = citeste_lamedb(self.dosar)
		except Exception as e:
			print("[HdsCautareTv] lista de dinainte: %r" % (e,))


def disparute(vechi, transpondere, servicii):
	"""Canalele TV si radio din lista de dinainte de pe transponderele care au dat tabele acum (transpondere: tuplurile
	getScannedTransponders, [6] are id, [7..9] namespace/tsid/onid) si care n-au mai fost gasite (servicii: tuplurile
	getFoundServices). [(nume, tip)] sau None cand lista de dinainte nu se stie."""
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


# ---- lista canalelor gasite din ecranul de cautare ----

def _t(text):
	try:
		return _(text)
	except NameError:
		return text


SEMNE = {"mpeg2": u"MPEG-2", "h264": u"H.264", "hevc": u"HEVC", "uhd": u"HEVC 4K"}


class ListaGasite(object):
	"""Ultimele `lungime` randuri ale listei din ecran (in locul numelor goale din FIFOList): serviciile de date
	(PPV Bundle, DI622, IEPG Data, Fusion BGDL: tip 0x0C si orice nu e TV sau radio) nu intra, ci se numara;
	acelasi nume si fel de mai multe ori (Sky Sport24 x3) e un singur rand cu „×3”, mutat la coada; la dreapta
	numelui codecul declarat (MPEG-2, H.264, HEVC, 4K numai la HEVC declarat UHD), Radio (TV cu tipul fara codec: fara
	semn) si „codat” cand se stie (marcheaza_codate)."""

	def __init__(self, lungime=10):
		self.lungime = lungime
		self.randuri = []          # [nume, felul, numar]
		self.codate = set()        # numele vazute codate (din getFoundServices, pe transponder)
		self.date = 0

	def adauga(self, nume, tip):
		"""True daca lista din ecran s-a schimbat."""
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
		"""True daca s-a schimbat vreun rand din ecran."""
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
	"""Numaratorile a doua treceri (None ramane None)."""
	if a is None:
		return dict(b)
	return dict((k, (a.get(k) + b.get(k)) if a.get(k) is not None and b.get(k) is not None else None) for k in b)


# ---- cautarea in fundal ----
FUNDAL = []   # cautarile lasate in fundal (Components/ServiceScan.hdsMutaInFundal), tinute vii pana la sfarsit


class Gol(object):
	"""Inlocuieste etichetele ecranului inchis: orice metoda chemata nu face nimic si da textul gol."""

	def __getattr__(self, nume):
		if nume.startswith("__"):
			raise AttributeError(nume)
		return lambda *a, **k: ""


def poate_in_fundal(config_usage, scan, canal_oprit, din_asistent):
	"""Cautarea poate trece in fundal: setarea e pornita, cautarea merge, canalul n-a fost oprit (e pe alt tuner), fara
	alegerea rezultatelor la sfarsit (Confirma rezultatele), fara selectia operatorului si nu din asistent."""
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
		return False      # cautarea nu a pornit inca (starea se pune la CScan.doRun)
	return not getattr(scan, "confirmResults", False) and getattr(scan, "hdsOperatorCriteriu", None) is None
