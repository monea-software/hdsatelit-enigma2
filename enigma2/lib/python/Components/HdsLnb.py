# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLnb.py - satellite tuner LNB, read from the TRUE tuner settings and planned before any writing. The
# module writes nothing and does not request enigma on import, so it also runs on PC, in tests.
#
# A single truth: config.Nims[n], the same one shown by "Tuner settings" (Screens/Satconfig.py) and sent to
# the SecConfigure.update() core (Components/NimManager.py: simple module 134-250, advanced 252-480). The
# "LNB configuration" screen (Screens/ConfigLNB.py) and the web page use the same functions from here;
# writing, signal test, and return are in HdsLnbAplicare.py.
#
# What the core knows about the LNB (from code, not assumed):
#   - simple mode: LNB is ALWAYS universal 9750/10600, threshold 11700 (NimManager.py:59-62); voltage by
#     polarization and tone by band (73-80, 97-103), with one exception: for DiSEqC A/B and A/B/C/D with
#     "Set Voltage and 22KHz" off, 13 V fixed and no tone (199-213, 84-85);
#   - advanced mode: type on each LNB (advanced.lnb[k].lof: universal_lnb, unicable, c_band, user_defined,
#     NimManager.py:1098-1102), oscillators in MHz (1316-1318, multiplied by 1000 at 325-327 and 340-342);
#     voltage and tone on each satellite (advanced.sat[x], 1357-1379); "all satellites" = sat[3601..3604] to LNB
#     33..36 (267-275), with voltage and tone taken from sat[3601..3604] (455-459);
#   - high band when frequency is STRICTLY above threshold (sec.cpp:374-375), oscillator by band (379),
#     intermediate frequency = |f - oscillator| (384-386), tuner refused if it falls outside 900-2200 MHz
#     (218-224), voltage by polarization (389-396), tone by band (397-402). All kernel frequencies are in kHz.

import hashlib

FI_MIN_KHZ = 900000
FI_MAX_KHZ = 2200000
# "never high band" threshold: upper limit of the threshold field (NimManager.py:1316-1318)
PRAG_MEREU_JOS = 99999
OSCILATOR_10750 = 10750
NIMIC_CONECTAT = 3601
TOTI_SATELITII = (3601, 3602, 3603, 3604)
LNB_MOTOR = 33

TIP_UNIVERSAL = "universal"
TIP_UN_OSCILATOR = "un_oscilator_10750"
TIP_BANDA_C = "banda_c"
TIP_BANDA_C_5750 = "banda_c_5750"
TIP_BANDA_C_BANDSTACKED = "banda_c_bandstacked"
TIP_BANDA_C_5150_5750 = "banda_c_5150_5750"
TIP_PERSONALIZAT = "personalizat"
TIP_UNICABLE = "unicable"
TIPURI_DE_ALES = (TIP_UNIVERSAL, TIP_UN_OSCILATOR, TIP_BANDA_C, TIP_PERSONALIZAT, TIP_BANDA_C_5750, TIP_BANDA_C_BANDSTACKED, TIP_BANDA_C_5150_5750)

DIFERA = "difera"
PORTURI = ("A", "B", "C", "D")
COMANDA_PORT = {"A": "AA", "B": "AB", "C": "BA", "D": "BB"}
NUMAR_PORT = {"A": 1, "B": 2, "C": 3, "D": 4}
MOTOR = "motor"
# chosen satellites, in this order, for "Calculation test" when the running channel is not on the shown LNB
PREFERATI = (130, 192, 235, 282, 3592, 90)

# fields the user can change, on each LNB
CAMPURI_LNB = ("tip", "lofl", "lofh", "prag", "tensiune", "ton", "tensiune_marita", "comanda")


# ------------------------------------------------------------------ texts for the user

def textTip(tip):
	if tip == TIP_UNIVERSAL:
		return _("Universal (9750/10600, prag 11700)")
	if tip == TIP_UN_OSCILATOR:
		return _("Un oscilator 10750 (Ku)")
	if tip == TIP_BANDA_C:
		return _("Banda C (5150)")
	if tip == TIP_BANDA_C_5750:
		return _("Banda C (5750)")
	if tip == TIP_BANDA_C_BANDSTACKED:
		return _("Banda C bandstacked (V=5150, H=5750)")
	if tip == TIP_BANDA_C_5150_5750:
		return _("Banda C 5150/5750 (L/H=5150, R/V=5750)")
	if tip == TIP_PERSONALIZAT:
		return _("Personalizat")
	if tip == TIP_UNICABLE:
		return _("Unicable (se schimbă din Setări tuner)")
	return tip


def ajutorBandstacked():
	return _("Bandstacked: V folosește 5150 MHz, H folosește 5750 MHz, indiferent de frecvență sau tensiune. "
		"Tonul automat rămâne oprit. Tensiunea și tonul fix se aleg după instalație.")


def ajutorCircular():
	return _("L și H folosesc 5150 MHz, R și V folosesc 5750 MHz pe același cablu. "
		"Oscilatorul este ales după polarizare. Alege tensiunea fixă cerută de LNB; tonul automat rămâne oprit.")


def textTensiune(valoare):
	if valoare == "polarization":
		return _("după polarizare (13 V / 18 V)")
	if valoare == "13V":
		return _("13 V mereu")
	if valoare == "18V":
		return _("18 V mereu")
	if valoare == DIFERA:
		return _("diferă pe sateliți (rămân cum sunt)")
	return valoare


def textTon(valoare):
	if valoare == "band":
		return _("după bandă")
	if valoare == "on":
		return _("pornit mereu")
	if valoare == "off":
		return _("oprit mereu")
	if valoare == DIFERA:
		return _("diferă pe sateliți (rămân cum sunt)")
	return valoare


def textPortBrut(octet, motor=False):
	"""Decode the fixed switch bits of a committed byte as sent by SEC."""
	port = PORTURI[(octet >> 2) & 3]
	biti = (_("V jos"), _("V sus"), _("H jos"), _("H sus"))[octet & 3]
	text = _("Input %d (port %s, %s)") % (octet - 0xF0 + 1, port, biti)
	text += " [0x%02X]" % octet
	return _("Atenție! %s") % text if motor else text


INTRARI_11 = tuple("u%d" % i for i in range(1, 17))


def textPort(comanda):
	"""Describe the committed command without changing its stored value."""
	if comanda in INTRARI_11:
		return _("1.1 uncommitted: Intrarea %d") % int(comanda[1:])
	if comanda in (None, "", "none"):
		return _("fără")
	for port in PORTURI:
		if COMANDA_PORT[port] == comanda:
			return port
	try:
		numar = int(comanda)
	except (TypeError, ValueError):
		return comanda
	if 0xF0 <= numar <= 0xFF:
		return textPortBrut(numar)
	return comanda


def alegeriPort():
	"""Preserve existing committed keys for both editors."""
	rez = [("none", textPort("none"))]
	for port in PORTURI:
		rez.append((COMANDA_PORT[port], port))
	for y in range(16):
		rez.append((str(0xF0 | y), textPort(str(0xF0 | y))))
	rez.extend((u, textPort(u)) for u in INTRARI_11)
	return rez


def ajutorPort():
	return _("Pentru un comutator DiSEqC 1.1, alege intrarea uncommitted. Aceasta înlocuiește comanda committed și tonul scurt.")


def ajutorIntrari():
	return _("Alege sateliții pentru celelalte intrări cu LNB universal. Lasă intrările nefolosite pe „fără”.")


def textDiseqc(lnb):
	"""Read-only DiSEqC port for the LNB screen and web page."""
	if lnb.get("diseqc") == "1_2":
		octet = _intSauNimic(lnb.get("comanda"))
		if octet is not None and 0xF0 <= octet <= 0xFF:
			return "%s: %s" % (_("1.2, motor"), textPortBrut(octet, motor=True))
		return _("1.2, motor")
	if lnb.get("diseqc") == "none":
		return _("fără")
	if lnb.get("toneburst") in ("A", "B") and lnb.get("comanda") in (None, "", "none"):
		return _("toneburst %s") % lnb["toneburst"]
	return textPort(lnb.get("comanda"))


def _numeSatelit(nm, orbital):
	try:
		nume = nm.getSatName(orbital)
	except Exception:
		nume = ""
	if not nume or nume == "N/A":
		# satellite without name in satellites.xml: position in menu language (Components/HdsGrade.py)
		try:
			from Components.HdsGrade import pozitieOrbitala
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			from HdsGrade import pozitieOrbitala
		return pozitieOrbitala(orbital) or str(orbital)
	return nume


def _listaNume(nm, orbitali):
	nume = [_numeSatelit(nm, o) for o in orbitali]
	if len(nume) <= 2:
		return ", ".join(nume)
	return _("%s și încă %d") % (", ".join(nume[:2]), len(nume) - 2)


# ------------------------------------------------------------------ traversing the config tree

def _esteSectiune(nod):
	"""ConfigSubsection: has `content` in __dict__ (config.py:1552-1556); its __getattr__ raises KeyError,
	so hasattr is not used"""
	d = getattr(nod, "__dict__", None)
	return isinstance(d, dict) and "content" in d and isinstance(getattr(d["content"], "items", None), dict)


def _esteNimic(nod):
	"""ConfigNothing: place of `advanced` in simple mode (NimManager.py:1476)"""
	try:
		from Components.config import ConfigNothing
	except Exception:
		return type(nod).__name__ == "ConfigNothing"
	return isinstance(nod, ConfigNothing)


def _intSauNimic(text):
	try:
		return int(text)
	except (TypeError, ValueError):
		return None


def _copil(nod, parte):
	if _esteSectiune(nod):
		return nod.__dict__["content"].items.get(parte)
	if isinstance(nod, dict):
		numar = _intSauNimic(parte)
		if numar is not None and dict.__contains__(nod, numar):
			return dict.__getitem__(nod, numar)
		if dict.__contains__(nod, parte):
			return dict.__getitem__(nod, parte)
		return None
	if isinstance(nod, list):
		numar = _intSauNimic(parte)
		if numar is not None and 0 <= numar < len(nod):
			return list.__getitem__(nod, numar)
		return None
	return None


def element(radacina, cale):
	"""Element from `cale` (e.g., "advanced.lnb.33.lofl") under config.Nims[n], or None."""
	nod = radacina
	for parte in cale.split("."):
		nod = _copil(nod, parte)
		if nod is None:
			return None
	return nod


def _cheieSortare(cheie):
	numar = _intSauNimic(cheie)
	return (0, numar, "") if numar is not None else (1, 0, str(cheie))


def frunze(nod, prefix=""):
	"""(path, element) for each leaf under `node`, in stable order; ConfigNothing is also a leaf"""
	if _esteSectiune(nod):
		copii = nod.__dict__["content"].items
		for nume in sorted(copii, key=_cheieSortare):
			for x in frunze(copii[nume], prefix + "." + nume if prefix else nume):
				yield x
	elif isinstance(nod, dict):
		for cheie in sorted(dict.keys(nod), key=_cheieSortare):
			for x in frunze(dict.__getitem__(nod, cheie), prefix + "." + str(cheie) if prefix else str(cheie)):
				yield x
	elif isinstance(nod, list):
		for i in range(len(nod)):
			for x in frunze(list.__getitem__(nod, i), prefix + "." + str(i) if prefix else str(i)):
				yield x
	else:
		yield prefix, nod


def textElement(el):
	"""value as text, as in settings (tostring, config.py:82-84 and subclasses)"""
	return el.tostring(el.value)


def amprenta(cfg):
	"""sha1 on all tuner values: web page sends it back upon application, so a plan made on a
	state that changed in the meantime (from TV or "Tuner settings") is not applied"""
	h = hashlib.sha1()
	for cale, el in frunze(cfg):
		if _esteNimic(el):
			continue
		try:
			h.update(("%s=%s\n" % (cale, textElement(el))).encode("utf-8", "replace"))
		except Exception:
			h.update(("%s=?\n" % cale).encode("utf-8"))
	return h.hexdigest()


def _valoare(sectiune, nume, implicit=None):
	el = _copil(sectiune, nume)
	if el is None or _esteNimic(el):
		return implicit
	try:
		return el.value
	except Exception:
		return implicit


def _nimmanager():
	from Components.NimManager import nimmanager
	return nimmanager


# ------------------------------------------------------------------ oscillators and core calculation

class OscilatoareBandstacked(tuple):
	"""Keep the three numerical values of the API; the mode is not a frequency threshold."""
	dupa_polarizare = True


class OscilatoareCirculare(OscilatoareBandstacked):
	circular = True


def oscilatoareKhz(lnb):
	"""(low, high, threshold) in kHz, exactly as the kernel sets them for the LNB type (NimManager.py:304-342); None for
	Unicable (there the intermediate frequency is chosen by the switch, and the kernel does not check 900-2200, sec.cpp:216)"""
	tip = lnb.get("tip")
	if tip == TIP_UNIVERSAL:
		return 9750000, 10600000, 11700000
	if tip == TIP_BANDA_C:
		return 5150000, 5150000, 5150000
	if tip == TIP_BANDA_C_5750:
		return 5750000, 5750000, 5750000
	if tip == TIP_BANDA_C_BANDSTACKED:
		return OscilatoareBandstacked((5150000, 5750000, 0))
	if tip == TIP_BANDA_C_5150_5750:
		return OscilatoareCirculare((5750000, 5150000, 0))
	if tip == TIP_UN_OSCILATOR:
		return OSCILATOR_10750 * 1000, OSCILATOR_10750 * 1000, PRAG_MEREU_JOS * 1000
	if tip == TIP_PERSONALIZAT:
		return int(lnb.get("lofl") or 0) * 1000, int(lnb.get("lofh") or 0) * 1000, int(lnb.get("prag") or 0) * 1000
	return None


def calcul(osc, frecventa_khz, polarizare, tensiune="polarization", ton="band"):
	"""what the kernel does for a transponder (sec.cpp:218-224, 374-402), with frequency in kHz and polarization as
	in satellites.xml (0 H, 1 V, 2 L, 3 R; "vertical" bit is 1, frontendparms.h:16)"""
	jos, sus, prag = osc
	dupa_polarizare = getattr(osc, "dupa_polarizare", False)
	permise = (0, 1, 2, 3) if getattr(osc, "circular", False) else (0, 1)
	if dupa_polarizare and polarizare not in permise:
		return {"banda_sus": False, "oscilator_khz": None, "fi_khz": None,
			"acceptat": False, "volti": None, "ton": False}
	banda_sus = not dupa_polarizare and frecventa_khz > prag
	oscilator = (jos if polarizare & 1 else sus) if dupa_polarizare else (sus if banda_sus else jos)
	fi = abs(int(frecventa_khz) - int(oscilator))
	vertical = bool(int(polarizare) & 1)
	if tensiune == "13V":
		volti = 13
	elif tensiune == "18V":
		volti = 18
	else:
		volti = 13 if vertical else 18
	if ton == "on":
		ton_pornit = True
	elif ton == "off":
		ton_pornit = False
	else:
		ton_pornit = banda_sus
	return {"banda_sus": banda_sus, "oscilator_khz": oscilator, "fi_khz": fi,
		"acceptat": FI_MIN_KHZ <= fi <= FI_MAX_KHZ, "volti": volti, "ton": ton_pornit}


def _transpondere(nm, orbital):
	try:
		return list(nm.getTransponders(orbital) or [])
	except Exception:
		return []


def verificaFI(lnb, nm, sateliti=None):
	"""how many known transponders (satellites.xml, nimmanager.getTransponders, frequency in kHz) can be tuned
	with the LNB, on the WHOLE set of satellites it serves (on motor: all)"""
	rez = {"total_tp": 0, "bune_tp": 0, "total_sat": 0, "bune_sat": 0, "pe_satelit": {}, "cunoscut": True}
	osc = oscilatoareKhz(lnb)
	if osc is None:
		rez["cunoscut"] = False
		return rez
	for orbital in (lnb.get("sateliti") if sateliti is None else sateliti):
		tp = _transpondere(nm, orbital)
		if not tp:
			continue
		bune = 0
		for t in tp:
			if calcul(osc, t[1], t[3])["acceptat"]:
				bune += 1
		rez["pe_satelit"][orbital] = (bune, len(tp))
		rez["total_tp"] += len(tp)
		rez["bune_tp"] += bune
		rez["total_sat"] += 1
		if bune:
			rez["bune_sat"] += 1
	return rez


def _polLitera(polarizare):
	return {0: "H", 1: "V", 2: "L", 3: "R"}.get(int(polarizare), "?")


def probaDeCalcul(lnb, nm, serviciu=None, model=None):
	""""Calculation test" row text: a real transponder from one of the LNB's satellites and what the kernel does with
	it. The running channel is taken, if it is on this LNB, otherwise a known satellite. With `model`, only satellites the
	LNB actually serves (a satellite with its own specific LNB does not pass through "all satellites", R1)."""
	osc = oscilatoareKhz(lnb)
	if osc is None:
		return _("LNB-ul Unicable se configurează din Setări tuner.")
	sateliti = list(lnb.get("sateliti") or [])
	if model is not None:
		sateliti = satelitiServiti(model, lnb) or sateliti
	alegere = None
	if serviciu and serviciu.get("orbital") in sateliti and serviciu.get("frecventa"):
		alegere = (serviciu["orbital"], serviciu["frecventa"], serviciu.get("polarizare", 0))
	if alegere is None:
		ordine = [o for o in PREFERATI if o in sateliti] + [o for o in sateliti if o not in PREFERATI]
		prima = None
		for orbital in ordine:
			tp = sorted(_transpondere(nm, orbital), key=lambda t: t[1])
			if tp and prima is None:
				prima = (orbital, tp[0][1], tp[0][3])
			for t in tp:
				if calcul(osc, t[1], t[3])["acceptat"]:
					alegere = (orbital, t[1], t[3])
					break
			if alegere is not None:
				break
		if alegere is None:
			alegere = prima
	if alegere is None:
		return _("Nu știu niciun transponder de pe acești sateliți.")
	orbital, frecventa, polarizare = alegere
	tensiune = lnb.get("tensiune") if lnb.get("tensiune") != DIFERA else "polarization"
	ton = lnb.get("ton") if lnb.get("ton") != DIFERA else "band"
	c = calcul(osc, frecventa, polarizare, tensiune, ton)
	cap = _numeSatelit(nm, orbital)
	if not c["acceptat"]:
		return _("%s, %d MHz %s: %s") % (cap, frecventa // 1000, _polLitera(polarizare),
			_("nu se poate acorda (FI în afara 900-2200 MHz)"))
	# tone with msgids "on" / "off" (translated in all languages: ro "pornit" /
	# "oprit"); "oprit" was common with CamSetup.py and was translated "stopped" ("tone stopped")
	return _("%s, %d MHz %s: FI %d MHz, %s, ton %s") % (cap, frecventa // 1000, _polLitera(polarizare),
		c["fi_khz"] // 1000, "%d V" % c["volti"], _("on") if c["ton"] else _("off"))


# ------------------------------------------------------------------ tuner reading

def _lnb(**campuri):
	lnb = {"id": "", "eticheta": "", "numar": None, "port": None, "sateliti": [], "toti": False,
		"tip": TIP_UNIVERSAL, "lofl": 9750, "lofh": 10600, "prag": 11700,
		"tensiune": "polarization", "ton": "band", "tensiune_marita": False,
		"diseqc": "none", "comanda": "none", "toneburst": "none", "fast": False,
		"editabil_tip": True, "editabil_rest": False, "editabil_port": False}
	lnb.update(campuri)
	return lnb


def _tipDinConfig(sectiune):
	lof = _valoare(sectiune, "lof", "universal_lnb")
	lofl = int(_valoare(sectiune, "lofl", 9750) or 0)
	lofh = int(_valoare(sectiune, "lofh", 10600) or 0)
	prag = int(_valoare(sectiune, "threshold", 11700) or 0)
	if lof == "universal_lnb":
		return TIP_UNIVERSAL, 9750, 10600, 11700
	if lof == "c_band":
		return TIP_BANDA_C, 5150, 5150, 5150
	if lof == "c_band_5150_5750":
		return TIP_BANDA_C_5150_5750, 5750, 5150, 0
	if lof == "c_band_bandstacked":
		return TIP_BANDA_C_BANDSTACKED, 5150, 5750, 0
	if lof == "c_band_5750" or (lof == "user_defined" and lofl == lofh == prag == 5750):
		return TIP_BANDA_C_5750, 5750, 5750, 5750
	if lof == "unicable":
		return TIP_UNICABLE, lofl, lofh, prag
	if lofl == lofh == OSCILATOR_10750 and prag == PRAG_MEREU_JOS:
		return TIP_UN_OSCILATOR, lofl, lofh, prag
	return TIP_PERSONALIZAT, lofl, lofh, prag


def _unic(valori):
	valori = set(valori)
	if len(valori) == 1:
		return valori.pop()
	return DIFERA


def _citesteSimplu(model, cfg, nm):
	dm = _valoare(cfg, "diseqcMode", "single")
	model["diseqcMode"] = dm
	fast = False
	tensiune, ton = "polarization", "band"
	if dm in ("diseqc_a_b", "diseqc_a_b_c_d"):
		# only here does it send update() fastDiSEqC and setVoltageTone (NimManager.py:199-213)
		fast = bool(_valoare(cfg, "simpleDiSEqCOnlyOnSatChange", False))
		if not _valoare(cfg, "simpleDiSEqCSetVoltageTone", True):
			tensiune, ton = "13V", "off"
	if dm == "positioner":
		sateliti = [x[0] for x in nm.satList]
		model["lnburi"].append(_lnb(id=MOTOR, eticheta=_("Motor: toți sateliții"), numar=LNB_MOTOR, sateliti=sateliti,
			toti=True, diseqc="1_2", tensiune=tensiune, ton=ton))
		model["antena"] = _("motor USALS, toți sateliții")
		model["motor"] = True
		return
	porturi = {"single": ("A",), "toneburst_a_b": ("A", "B"), "diseqc_a_b": ("A", "B"),
		"diseqc_a_b_c_d": PORTURI}.get(dm, ())
	trimite = bool(_valoare(cfg, "simpleSingleSendDiSEqC", False))
	for port in porturi:
		el = _copil(cfg, "diseqc" + port)
		try:
			orbital = el.orbital_position
		except Exception:
			orbital = None
		if orbital is None or orbital == NIMIC_CONECTAT:
			continue
		if dm == "single":
			diseqc, comanda, toneburst = ("1_0", "AA", "none") if trimite else ("none", "none", "none")
			eticheta = _numeSatelit(nm, orbital)
		elif dm == "toneburst_a_b":
			diseqc, comanda, toneburst = "1_0", "none", port
			eticheta = _("Port %s: %s") % (port, _numeSatelit(nm, orbital))
		else:
			diseqc, comanda, toneburst = "1_0", COMANDA_PORT[port], "none"
			eticheta = _("Port %s: %s") % (port, _numeSatelit(nm, orbital))
		positions = [orbital]
		neighbor = getattr(el, "hdsNeighbor", None)
		if neighbor is not None and neighbor.value != "3601":
			positions.append(int(neighbor.value))
			eticheta += " + " + _numeSatelit(nm, positions[-1])
		model["lnburi"].append(_lnb(id=port, eticheta=eticheta, numar=NUMAR_PORT[port], port=port,
			sateliti=positions, diseqc=diseqc, comanda=comanda, toneburst=toneburst, fast=fast,
			tensiune=tensiune, ton=ton, editabil_port=dm != "toneburst_a_b"))
	if dm == "single":
		model["antena"] = _("un singur LNB, cu DiSEqC pe portul A") if trimite else _("un singur LNB, fără DiSEqC")
	elif dm == "toneburst_a_b":
		model["antena"] = _("toneburst A/B")
	elif dm == "diseqc_a_b":
		model["antena"] = _("comutator DiSEqC A/B")
	elif dm == "diseqc_a_b_c_d":
		model["antena"] = _("comutator DiSEqC A/B/C/D")


def _citesteAvansat(model, cfg, nm):
	adv = _copil(cfg, "advanced")
	sat = _copil(adv, "sat") if adv is not None else None
	lnburi = _copil(adv, "lnb") if adv is not None else None
	if sat is None or lnburi is None:
		model["motiv"] = _("Nu pot citi setările tunerului %s.") % model["litera"]
		return
	pe_lnb = {}
	toti = set()
	# same grouping as updateAdvanced (NimManager.py:267-283)
	for x in TOTI_SATELITII:
		s = _copil(sat, str(x))
		numar = _intSauNimic(_valoare(s, "lnb", "0")) if s is not None else 0
		if numar:
			pe_lnb.setdefault(numar, []).extend([y[0] for y in nm.satList])
			toti.add(numar)
	for y in nm.satList:
		s = _copil(sat, str(y[0]))
		numar = _intSauNimic(_valoare(s, "lnb", "0")) if s is not None else 0
		if numar:
			pe_lnb.setdefault(numar, []).append(y[0])
	for numar in sorted(pe_lnb):
		sectiune = _copil(lnburi, str(numar))
		if sectiune is None or not _esteSectiune(sectiune):
			continue
		tip, lofl, lofh, prag = _tipDinConfig(sectiune)
		if numar > 32:
			sati = [_copil(sat, str(3604 - (36 - numar)))]
		else:
			sati = [_copil(sat, str(o)) for o in pe_lnb[numar]]
		sati = [s for s in sati if s is not None]
		dm = _valoare(sectiune, "diseqcMode", "none")
		csw = _valoare(sectiune, "commitedDiseqcCommand", "none") if dm != "none" else "none"
		ucsw = _valoare(sectiune, "uncommittedDiseqcCommand", "0") if dm == "1_1" else "0"
		# A cascade keeps its committed selector until a standalone input is requested.
		comanda = "u" + ucsw if csw == "none" and ucsw != "0" else csw
		if numar in toti:
			eticheta = _("Motor: toți sateliții") if numar == LNB_MOTOR else _("Motor (LNB %d): toți sateliții") % numar
			model["motor"] = True
		else:
			eticheta = _("LNB %d: %s") % (numar, _listaNume(nm, pe_lnb[numar]))
			if dm == "1_2":
				model["motor"] = True
		model["lnburi"].append(_lnb(id=str(numar), eticheta=eticheta, numar=numar, sateliti=list(pe_lnb[numar]),
			toti=numar in toti, tip=tip, lofl=lofl, lofh=lofh, prag=prag,
			tensiune=_unic([_valoare(s, "voltage", "polarization") for s in sati]) if sati else "polarization",
			ton=_unic([_valoare(s, "tonemode", "band") for s in sati]) if sati else "band",
			tensiune_marita=bool(_valoare(sectiune, "increased_voltage", False)),
			diseqc=dm, comanda=comanda, ucsw=ucsw,
			intrare=_valoare(sectiune, "uncommittedDiseqcCommand", "0") if dm == "1_1" else "0",
			toneburst=_valoare(sectiune, "toneburst", "none"), fast=bool(_valoare(sectiune, "fastDiseqc", False)),
			editabil_tip=tip != TIP_UNICABLE, editabil_rest=tip != TIP_UNICABLE,
			editabil_port=tip != TIP_UNICABLE and dm in ("none", "1_0", "1_1") and numar not in toti))
	if len(model["lnburi"]) == 1:
		model["antena"] = model["lnburi"][0]["eticheta"]
	elif model["lnburi"]:
		# number after noun: in Romanian "20 de LNB-uri", but "2 LNB-uri"; this way the text is good for any number
		model["antena"] = _("LNB-uri: %d") % len(model["lnburi"])


def _pozitiiPort(lnb):
	from Components.HdsGrade import pozitieOrbitala
	sateliti = lnb["sateliti"]
	text = ", ".join(pozitieOrbitala(o) for o in sateliti[:5])
	return text if len(sateliti) <= 5 else _("%s și încă %d") % (text, len(sateliti) - 5)


def avertismentePorturi(model, alegeri=None):
	"""Check fixed switch paths on one tuner, including proposed edits."""
	ocupate = {}
	faraPort = []
	avertismente = []
	for lnb in model["lnburi"]:
		# Each entry already groups all satellites assigned to one LNB.
		if not lnb["editabil_port"] or lnb["toti"] or not lnb["sateliti"]:
			continue
		if alegeri:
			lnb = _lnbCuAlegeri(lnb, alegeri["lnb"].get(lnb["id"], {}))
		comanda, intrare = lnb["comanda"], lnb["intrare"]
		if comanda == "none" and intrare == "0":
			# Toneburst can be intentional. Never infer the wiring from the LNB number.
			if lnb["diseqc"] == "1_0":
				nume = "%s (%s)" % (_("LNB %d") % lnb["numar"], _pozitiiPort(lnb))
				if lnb["toneburst"] in ("A", "B"):
					nume = _("%s (Toneburst %s)") % (nume, lnb["toneburst"])
				faraPort.append(nume)
			continue
		cale = (comanda, intrare, lnb["toneburst"])
		primul = ocupate.setdefault(cale, lnb)
		if primul is lnb:
			continue
		parti = []
		if intrare != "0":
			parti.append(_("intrarea %s (DiSEqC 1.1)") % intrare)
		if comanda != "none":
			port = textPort(comanda)
			parti.append(_("portul %d (%s)") % (NUMAR_PORT[port], comanda) if port in NUMAR_PORT else port)
		avertismente.append(_("LNB %d (%s) și LNB %d (%s) folosesc același port DiSEqC. Verifică %s.") % (
			primul["numar"], _pozitiiPort(primul), lnb["numar"], _pozitiiPort(lnb), " + ".join(parti)))
	if faraPort:
		avertismente.append(_("DiSEqC 1.0 fără comandă de port pentru %s. "
			"Numărul LNB-ului nu selectează portul. Dacă ai comutator, alege portul la care e legat cablul "
			"(1 = AA, 2 = AB, 3 = BA, 4 = BB).") % ", ".join(faraPort))
	return avertismente


def tunereSatelit(nm=None):
	nm = nm or _nimmanager()
	try:
		return list(nm.getNimListOfType("DVB-S"))
	except Exception:
		return []


def numeTuner(slot, nm=None):
	nm = nm or _nimmanager()
	try:
		nume = nm.getNimName(slot)
	except Exception:
		nume = ""
	return "%s: %s" % (chr(ord("A") + slot), nume) if nume else chr(ord("A") + slot)


def citeste(slot, nm=None):
	"""tuner model, same for screen and web page"""
	nm = nm or _nimmanager()
	litera = chr(ord("A") + slot)
	model = {"slot": slot, "litera": litera, "nume": numeTuner(slot, nm), "mod": "nothing", "diseqcMode": "",
		"editabil": False, "motiv": "", "diseqc13V": False, "lnburi": [], "antena": "", "amprenta": "",
		"motor": False}
	try:
		cfg = nm.getNimConfig(slot)
		model["amprenta"] = amprenta(cfg)
		mod = _valoare(cfg, "configMode", "nothing")
		model["mod"] = mod
		model["diseqc13V"] = bool(_valoare(cfg, "diseqc13V", False))
		if mod == "simple":
			_citesteSimplu(model, cfg, nm)
		elif mod == "advanced":
			_citesteAvansat(model, cfg, nm)
		elif mod in ("equal", "loopthrough", "satposdepends"):
			spre = _intSauNimic(_valoare(cfg, "connectedTo", ""))
			model["motiv"] = _("Tunerul %s folosește setările tunerului %s.") % (
				litera, chr(ord("A") + spre) if spre is not None else "?")
		else:
			model["motiv"] = _("Tunerul %s nu e configurat. Configurează-l întâi din Setări tuner.") % litera
	except Exception as eroare:
		print("[HdsLnb] citirea tunerului %s: %s" % (litera, eroare))
		model["motiv"] = _("Nu pot citi setările tunerului %s.") % litera
		model["lnburi"] = []
	if not model["motiv"] and not model["lnburi"]:
		model["motiv"] = _("Pe tunerul %s nu e legat niciun satelit. Alege sateliții din Setări tuner.") % litera
	model["editabil"] = not model["motiv"]
	return model


def textMod(model):
	if model["mod"] == "simple":
		return _("%s (mod simplu)") % model["nume"]
	if model["mod"] == "advanced":
		return _("%s (mod avansat)") % model["nume"]
	return model["nume"]


def lnbPentruSatelit(slot, orbital, nm=None, model=None):
	"""The LNB serving a satellite, with "all satellites" (sat[3601..3604]) included; specific satellite
	allocation takes precedence. The info bar has the same rule written for it (HdsCommon._adv_sat_lnb,
	without import from here: converter reads at every bar change); test_V3_bara_si_ecranul_dau_acelasi_lnb keeps
	them equal."""
	model = model or citeste(slot, nm)
	anume = [l for l in model["lnburi"] if orbital in l["sateliti"] and not l["toti"]]
	if anume:
		return anume[0]
	toate = [l for l in model["lnburi"] if orbital in l["sateliti"]]
	return toate[0] if toate else None


def _lnbDupaSatelit(model):
	"""orbital -> ID of the LNB serving it, by lnbPentruSatelit rule (first LNB with specific allocation,
	otherwise first "all satellites"), calculated once for the whole tuner"""
	ales = {}
	for toti in (False, True):
		for lnb in model["lnburi"]:
			if bool(lnb["toti"]) == toti:
				for orbital in lnb["sateliti"]:
					ales.setdefault(orbital, lnb["id"])
	return ales


def satelitiServiti(model, lnb):
	"""satellites the LNB actually serves at tuning: those for which lnbPentruSatelit chooses it. A satellite with
	its own specific LNB does not pass through "all satellites", although the kernel puts it in both (NimManager.py:267-283;
	canTune keeps the first LNB on equality, sec.cpp:230). Signal test, IF counting, and channel warning are
	done only on them. In LNB list order, no duplicates."""
	ales = _lnbDupaSatelit(model)
	rez, vazuti = [], set()
	for orbital in lnb["sateliti"]:
		if orbital not in vazuti and ales.get(orbital) == lnb["id"]:
			vazuti.add(orbital)
			rez.append(orbital)
	return rez


def satelitiAtinsi(model, cai):
	"""satellites whose tuning path is changed by writing the given paths (relative to config.Nims[slot]): those served
	by a changed LNB (advanced.lnb.N.*, while advanced.sat.3601-3604.* are the voltage and tone of LNBs 33-36, as
	in _tintaAvansat), a satellite with its own settings (advanced.sat.X.*) and, for any other path (mode, 13 V
	commands, simple mode, "all satellites" allocation), all tuner satellites"""
	toti = set()
	for lnb in model["lnburi"]:
		toti.update(lnb["sateliti"])
	numere, rez = set(), set()
	for cale in cai:
		parti = cale.split(".")
		numar = _intSauNimic(parti[2]) if len(parti) > 3 and parti[0] == "advanced" else None
		if numar is not None and parti[1] == "lnb":
			numere.add(numar)
		elif numar is not None and parti[1] == "sat" and numar in TOTI_SATELITII and parti[3] != "lnb":
			numere.add(numar - 3604 + 36)
		elif numar is not None and parti[1] == "sat" and numar not in TOTI_SATELITII:
			rez.add(numar)
		else:
			return sorted(toti)
	for lnb in model["lnburi"]:
		if lnb["numar"] in numere:
			rez.update(satelitiServiti(model, lnb))
	return sorted(rez)


def tunereCuAcelasiLnb(nm, slot, cu_motor=False):
	"""slots whose frontends use the tuner's LNB `slot`: itself, "equal to" tuners, and linked ones (LNB
	mask, NimManager.py:47-56 and 291-299) and, when it comes to the motor LNB, the second motor cable
	(satposdepends, 86-89 and 363-366). Dictionaries are those made by the last sec.update() (143-181)."""
	rez = set([slot])
	sec = getattr(nm, "sec", None)
	for nume in (("equal", "linked", "satposdepends") if cu_motor else ("equal", "linked")):
		try:
			rez.update(int(x) for x in (getattr(sec, nume, None) or {}).get(slot, []))
		except Exception:
			pass
	return rez


def receptorCuMotor(nm=None, model=None):
	"""a motor on any satellite tuner of the receiver (`model` = tuner already read, so it is not read again)"""
	nm = nm or _nimmanager()
	if model is not None and model.get("motor"):
		return True
	for slot in tunereSatelit(nm):
		if model is not None and slot == model.get("slot"):
			continue
		try:
			if citeste(slot, nm).get("motor"):
				return True
		except Exception:
			continue
	return False


def avertismentMotor():
	"""sec.update() forgets the motor position on ALL frontends (sec.cpp:1020-1021), whichever tuner changed,
	so the command goes out again at the first tuning on the motor: at test, if test is on motor, otherwise
	at the next channel change"""
	return _("După aplicare, receptorul trimite din nou comanda motorului la prima acordare pe motor (proba de "
		"semnal sau următoarea schimbare de canal). Dacă antena e deja acolo, abia se mișcă.")


# ------------------------------------------------------------------ draft and plan

def alegeriDinModel(model):
	alegeri = {"diseqc13V": model["diseqc13V"], "lnb": {}}
	for lnb in model["lnburi"]:
		alegeri["lnb"][lnb["id"]] = dict((c, lnb[c]) for c in CAMPURI_LNB)
	return alegeri


def alegeriSatelitFix(model, nm=None):
	"""Full list of satellites for a fixed LNB, including western positions."""
	lnburi = model.get("lnburi") or []
	if not model.get("editabil") or len(lnburi) != 1:
		return []
	l = lnburi[0]
	if l["toti"] or l["diseqc"] == "1_2" or l["tip"] == TIP_UNICABLE or len(l["sateliti"]) != 1:
		return []
	if model["mod"] == "simple" and model.get("diseqcMode") != "single":
		return []
	nm = nm or _nimmanager()
	return [(str(s[0]), _numeSatelit(nm, s[0])) for s in nm.satList if 0 <= s[0] < 3600]


def _planSatelitFix(model, alegeri, nm, serviciu):
	"""Fixed satellite choice, with confirmation and existing return for LNB."""
	poz = str(alegeri["satelit"])
	permise = dict(alegeriSatelitFix(model, nm))
	if poz not in permise:
		return {"oprire": _("Satelitul nu se poate alege pentru acest LNB.")}
	vechi = model["lnburi"][0]
	din = vechi["sateliti"][0]
	spre = int(poz)
	nou = dict(model)
	nou["lnburi"] = [dict(vechi, sateliti=[spre])]
	ciorna = dict(alegeri)
	ciorna.pop("satelit", None)
	plan = planifica(nou, ciorna, nm, serviciu)
	if plan["oprire"] == _("Nu ai schimbat nimic."):
		plan["oprire"] = ""
	if plan["oprire"]:
		return plan
	tinta = []
	cfg = nm.getNimConfig(model["slot"])
	if model["mod"] == "simple" and not plan["trece_in_avansat"]:
		tinta.append(("diseqcA", str(spre)))
	elif model["mod"] == "advanced":
		tinta += [("advanced.sat.%d.lnb" % din, "0"), ("advanced.sat.%d.lnb" % spre, str(vechi["numar"]))]
		for camp, implicit in (("voltage", "polarization"), ("tonemode", "band"), ("usals", "true"),
				("rotorposition", "1")):
			cale = "advanced.sat.%d.%s" % (spre, camp)
			if cale not in dict(plan["tinta"]):
				el = element(cfg, "advanced.sat.%d.%s" % (din, camp))
				tinta.append((cale, textElement(el) if el is not None else implicit))
	for cale, text in tinta:
		el = element(cfg, cale)
		inainte = None if el is None else textElement(el)
		plan["tinta"].append((cale, text))
		if inainte != text:
			plan["schimbari"].append((cale, inainte, text))
	plan["schimbare_satelit"] = (din, spre)
	plan["sateliti"] = sorted(set(plan["sateliti"] + [spre]))
	plan["rezumat"].insert(0, _("Satelit: %s în loc de %s. Antena rămâne fixă.") %
		(permise[poz], _numeSatelit(nm, din)))
	return plan


def _lnbCuAlegeri(lnb, alegere):
	nou = dict(lnb)
	nou.update(alegere)
	if nou["tip"] == TIP_UNIVERSAL:
		nou["lofl"], nou["lofh"], nou["prag"] = 9750, 10600, 11700
	elif nou["tip"] == TIP_BANDA_C:
		nou["lofl"], nou["lofh"], nou["prag"] = 5150, 5150, 5150
	elif nou["tip"] == TIP_BANDA_C_5750:
		nou["lofl"], nou["lofh"], nou["prag"] = 5750, 5750, 5750
	elif nou["tip"] == TIP_BANDA_C_BANDSTACKED:
		nou["lofl"], nou["lofh"], nou["prag"] = 5150, 5750, 0
	elif nou["tip"] == TIP_BANDA_C_5150_5750:
		nou["lofl"], nou["lofh"], nou["prag"] = 5750, 5150, 0
	elif nou["tip"] == TIP_UN_OSCILATOR:
		nou["lofl"], nou["lofh"], nou["prag"] = OSCILATOR_10750, OSCILATOR_10750, PRAG_MEREU_JOS
	return nou


def lnbDupaAlegeri(model, alegeri, lnb_id):
	for lnb in model["lnburi"]:
		if lnb["id"] == lnb_id:
			return _lnbCuAlegeri(lnb, alegeri["lnb"].get(lnb_id, {}))
	return None


def _lnbSchimbat(lnb, nou):
	if nou["tip"] != lnb["tip"]:
		return True
	if nou["tip"] == TIP_PERSONALIZAT and (nou["lofl"], nou["lofh"], nou["prag"]) != (lnb["lofl"], lnb["lofh"], lnb["prag"]):
		return True
	for camp in ("tensiune", "ton", "tensiune_marita", "comanda"):
		if nou[camp] != lnb[camp]:
			return True
	return False


def schimbate(model, alegeri):
	"""IDs of LNBs that differ from the tuner"""
	rez = []
	for lnb in model["lnburi"]:
		if _lnbSchimbat(lnb, _lnbCuAlegeri(lnb, alegeri["lnb"].get(lnb["id"], {}))):
			rez.append(lnb["id"])
	return rez


def satelitiIntrari(model, nm):
	"""Unused positions for additional universal LNBs on the same fixed switch."""
	if not model.get("editabil") or model.get("motor") or not any(l["editabil_port"] for l in model["lnburi"]):
		return []
	ocupati = _lnbDupaSatelit(model)
	return [("", _("fără"))] + [(str(o), _numeSatelit(nm, o)) for o, *_ in getattr(nm, "satList", ())
		if 0 <= o < 3600 and o not in ocupati]


def _adaugaIntrari(model, alegeri, nm):
	"""Extend the draft only. Never reuse an assigned LNB or satellite."""
	ocupate = set()
	for l in model["lnburi"]:
		port = alegeri["lnb"].get(l["id"], {}).get("comanda", l["comanda"])
		if port in INTRARI_11:
			ocupate.add(port)
		elif l.get("ucsw", "0") != "0" and l["comanda"] not in INTRARI_11:
			ocupate.add("u" + l["ucsw"])
	sateliti = dict(satelitiIntrari(model, nm))
	folosite = {l["numar"] for l in model["lnburi"]}
	libere = iter(n for n in range(1, 33) if n not in folosite)
	lnburi = list(model["lnburi"])
	if not set(alegeri["intrari"]).issubset(INTRARI_11):
		return None, _("Intrare DiSEqC 1.1 necunoscută.")
	for port in INTRARI_11:
		if port not in alegeri["intrari"]:
			continue
		poz = alegeri["intrari"][port]
		if not ocupate or port in ocupate or not poz or poz not in sateliti:
			return None, _("Verifică intrările DiSEqC 1.1 și sateliții aleși. Folosește fiecare o singură dată.")
		nr = next(libere, None)
		if nr is None:
			return None, _("Nu mai sunt LNB-uri libere pe acest tuner.")
		lnburi.append(_lnb(id=str(nr), numar=nr, sateliti=[int(poz)], eticheta=sateliti.pop(poz),
			editabil_port=True, nou=True))
		alegeri["lnb"][str(nr)] = {"comanda": port}
	return dict(model, lnburi=lnburi), None


def areSchimbari(model, alegeri):
	if alegeri.get("intrari"):
		return True
	if "satelit" in alegeri and len(model.get("lnburi") or []) == 1:
		if str(alegeri["satelit"]) != str(model["lnburi"][0]["sateliti"][0]):
			return True
	return bool(schimbate(model, alegeri)) or bool(alegeri.get("diseqc13V")) != bool(model["diseqc13V"])


def valideaza(model, alegeri):
	"""user's typo, stated before preview, or None"""
	for lnb in model["lnburi"]:
		nou = _lnbCuAlegeri(lnb, alegeri["lnb"].get(lnb["id"], {}))
		if nou["comanda"] != lnb["comanda"]:
			if not lnb["editabil_port"] or nou["comanda"] not in dict(alegeriPort()):
				return _("%s: această valoare nu se poate schimba aici (%s).") % (lnb["eticheta"], _("Port DiSEqC"))
			if nou["comanda"] in INTRARI_11 and any(
					alegeri["lnb"].get(l["id"], {}).get("comanda", l["comanda"]) == nou["comanda"]
					for l in model["lnburi"] if l is not lnb):
				return _("Intrarea DiSEqC 1.1 este deja folosită de alt LNB.")
		if nou["tip"] != TIP_PERSONALIZAT:
			continue
		if int(nou["lofl"] or 0) <= 0:
			return _("Oscilatorul de jos nu poate fi 0.")
		if int(nou["lofh"] or 0) < int(nou["lofl"] or 0):
			return _("Oscilatorul de sus nu poate fi mai mic decât cel de jos.")
	return None


def _textDa(valoare):
	# same words as ConfigYesNo (config.py:439)
	return _("yes") if valoare else _("no")


def _tintaConversie(model, alegeri, cfg, nm, tinta, rezumat, oprire):
	"""simple -> advanced, with ALL fields written explicitly: upon transition, `advanced` takes old values remaining
	in settings (config.py:1558-1571), so nothing is left to default"""
	dm = model["diseqcMode"]
	pe_lnb = {}
	for lnb in model["lnburi"]:
		numar = lnb["numar"]
		if not lnb["toti"]:
			for orbital in lnb["sateliti"]:
				if orbital in pe_lnb:
					oprire.append(_("Același satelit e pe două porturi (%s). Schimbă întâi din Setări tuner.")
						% _numeSatelit(nm, orbital))
				pe_lnb[orbital] = numar
	tinta.append(("configMode", "advanced"))
	for y in nm.satList:
		tinta.append(("advanced.sat.%d.lnb" % y[0], str(pe_lnb.get(y[0], 0))))
	are_motor = any(l["toti"] for l in model["lnburi"])
	for x in TOTI_SATELITII:
		tinta.append(("advanced.sat.%d.lnb" % x, str(LNB_MOTOR) if (are_motor and x == 3601) else "0"))
	_initializareLnb(model["lnburi"], alegeri, cfg, tinta, rezumat)
	if are_motor:
		rezumat.insert(0, _("Tunerul trece din modul simplu în modul avansat. Sateliții și motorul rămân aceiași."))
	elif alegeri.get("intrari"):
		rezumat.insert(0, _("Tunerul trece automat în modul avansat."))
	else:
		rezumat.insert(0, _("Tunerul trece din modul simplu în modul avansat, cu aceiași sateliți."))
	if dm not in ("single", "toneburst_a_b", "diseqc_a_b", "diseqc_a_b_c_d", "positioner"):
		oprire.append(_("Nu pot citi setările tunerului %s.") % model["litera"])


def _initializareLnb(lnburi, alegeri, cfg, tinta, rezumat):
	for lnb in lnburi:
		nou = _lnbCuAlegeri(lnb, alegeri["lnb"].get(lnb["id"], {}))
		baza = "advanced.lnb.%d." % lnb["numar"]
		tinta.extend(_campuriLof(baza, nou))
		_portLnb(baza, lnb, nou, tinta, rezumat, initial=True)
		tinta.append((baza + "increased_voltage", "false"))
		tinta.append((baza + "fastDiseqc", "true" if lnb["fast"] else "false"))
		tinta.append((baza + "sequenceRepeat", "false"))
		tinta.append((baza + "commandOrder1_0", "ct"))
		tinta.append((baza + "diseqcRepeats", "none"))
		tinta.append((baza + "prio", "-1"))
		if lnb["toti"]:
			for camp in ("longitude", "longitudeOrientation", "latitude", "latitudeOrientation", "powerMeasurement",
					"powerThreshold", "turningSpeed", "fastTurningBegin", "fastTurningEnd"):
				el = _copil(cfg, camp)
				if el is not None and not _esteNimic(el):
					tinta.append((baza + camp, textElement(el)))
			pozitii = [3601]
		else:
			pozitii = lnb["sateliti"]
		for orbital in pozitii:
			s = "advanced.sat.%d." % orbital
			tinta.append((s + "voltage", lnb["tensiune"]))
			tinta.append((s + "tonemode", lnb["ton"]))
			tinta.append((s + "usals", "true"))
			tinta.append((s + "rotorposition", "1"))
		if nou["tip"] != lnb["tip"] or nou["tip"] == TIP_PERSONALIZAT:
			rezumat.append(_("%s: %s în loc de %s") % (lnb["eticheta"], _textTipCuCifre(nou), textTip(lnb["tip"])))


def _textTipCuCifre(lnb):
	if lnb["tip"] == TIP_PERSONALIZAT:
		return "%s %d/%d, %s %d" % (textTip(lnb["tip"]), int(lnb["lofl"]), int(lnb["lofh"]), _("prag"), int(lnb["prag"]))
	return textTip(lnb["tip"])


def _campuriLof(baza, nou):
	tip = nou["tip"]
	if tip == TIP_UNIVERSAL:
		return [(baza + "lof", "universal_lnb"), (baza + "lofl", "9750"), (baza + "lofh", "10600"),
			(baza + "threshold", "11700")]
	if tip == TIP_BANDA_C:
		return [(baza + "lof", "c_band"), (baza + "lofl", "5150"), (baza + "lofh", "5150"),
			(baza + "threshold", "5150")]
	if tip == TIP_BANDA_C_5750:
		return [(baza + "lof", "c_band_5750"), (baza + "lofl", "5750"), (baza + "lofh", "5750"),
			(baza + "threshold", "5750")]
	if tip == TIP_BANDA_C_5150_5750:
		return [(baza + "lof", "c_band_5150_5750"), (baza + "lofl", "5750"), (baza + "lofh", "5150"),
			(baza + "threshold", "0")]
	if tip == TIP_BANDA_C_BANDSTACKED:
		return [(baza + "lof", "c_band_bandstacked"), (baza + "lofl", "5150"), (baza + "lofh", "5750"),
			(baza + "threshold", "0")]
	return [(baza + "lof", "user_defined"), (baza + "lofl", str(int(nou["lofl"]))),
		(baza + "lofh", str(int(nou["lofh"]))), (baza + "threshold", str(int(nou["prag"])))]


def _portLnb(baza, lnb, nou, tinta, rezumat, initial=False):
	port = nou["comanda"]
	schimbat = port != lnb["comanda"]
	if not initial and not schimbat:
		return
	u = port in INTRARI_11
	mod = "1_2" if lnb["numar"] > 32 else lnb["diseqc"]
	if u:
		mod = "1_1"
	elif schimbat and mod == "none":
		mod = "1_0"
	if initial or mod != lnb["diseqc"]:
		tinta.append((baza + "diseqcMode", mod))
	tinta.append((baza + "commitedDiseqcCommand", "none" if u else port))
	if initial or u or mod != lnb["diseqc"]:
		tinta.append((baza + "toneburst", lnb["toneburst"] if initial and not u else "none"))
	if initial or u or lnb["comanda"] in INTRARI_11 or mod != lnb["diseqc"]:
		tinta.append((baza + "commandOrder", "cut" if u else "ct"))
		tinta.append((baza + "uncommittedDiseqcCommand", port[1:] if u else "0"))
	if lnb.get("nou"):
		rezumat.append("%s: %s (%s)" % (textPort(port), lnb["eticheta"], textTip(nou["tip"])))
	elif schimbat:
		rezumat.append(_("%s: %s în loc de %s") % ("%s, %s" % (lnb["eticheta"], _("Port DiSEqC")),
			textPort(port), textPort(lnb["comanda"])))


def _tintaAvansat(model, alegeri, tinta, rezumat):
	for lnb in model["lnburi"]:
		nou = _lnbCuAlegeri(lnb, alegeri["lnb"].get(lnb["id"], {}))
		if lnb.get("nou"):
			tinta.append(("advanced.sat.%d.lnb" % lnb["sateliti"][0], str(lnb["numar"])))
			_initializareLnb([lnb], alegeri, None, tinta, rezumat)
			continue
		if not _lnbSchimbat(lnb, nou):
			continue
		baza = "advanced.lnb.%d." % lnb["numar"]
		if lnb["numar"] > 32:
			pozitii = [3604 - (36 - lnb["numar"])]
		else:
			pozitii = list(lnb["sateliti"])
		if nou["tip"] != lnb["tip"] or (nou["tip"] == TIP_PERSONALIZAT and
				(nou["lofl"], nou["lofh"], nou["prag"]) != (lnb["lofl"], lnb["lofh"], lnb["prag"])):
			if lnb["tip"] != TIP_UNICABLE:
				tinta.extend(_campuriLof(baza, nou))
				rezumat.append(_("%s: %s în loc de %s") % (lnb["eticheta"], _textTipCuCifre(nou), _textTipCuCifre(lnb)))
		if nou["tensiune"] != lnb["tensiune"] and nou["tensiune"] != DIFERA:
			for orbital in pozitii:
				tinta.append(("advanced.sat.%d.voltage" % orbital, nou["tensiune"]))
			rezumat.append(_("%s: %s în loc de %s") % ("%s, %s" % (lnb["eticheta"], _("Tensiune")),
				textTensiune(nou["tensiune"]), textTensiune(lnb["tensiune"])))
		if nou["ton"] != lnb["ton"] and nou["ton"] != DIFERA:
			for orbital in pozitii:
				tinta.append(("advanced.sat.%d.tonemode" % orbital, nou["ton"]))
			rezumat.append(_("%s: %s în loc de %s") % ("%s, %s" % (lnb["eticheta"], _("Ton 22 kHz")),
				textTon(nou["ton"]), textTon(lnb["ton"])))
		if bool(nou["tensiune_marita"]) != bool(lnb["tensiune_marita"]):
			tinta.append((baza + "increased_voltage", "true" if nou["tensiune_marita"] else "false"))
			rezumat.append(_("%s: %s în loc de %s") % ("%s, %s" % (lnb["eticheta"], _("Tensiune mărită (cablu lung)")),
				_textDa(nou["tensiune_marita"]), _textDa(lnb["tensiune_marita"])))
		_portLnb(baza, lnb, nou, tinta, rezumat)


def planifica(model, alegeri, nm=None, serviciu=None):
	"""What to write, without touching anything. The plan
	has: target - ordered list (path, text) under config.Nims[slot], with ALL fields of the new
	state; changes - (path, before, after) for each path in the target that differs (before None = new
	field); summary - lines for the user; warnings; stop (why it cannot be applied, empty if it can);
	satellites - orbitals served by the changed LNBs (signal test is performed only on them)."""
	nm = nm or _nimmanager()
	if "satelit" in alegeri:
		lnburi = model.get("lnburi") or []
		if not lnburi or not lnburi[0]["sateliti"] or str(alegeri["satelit"]) != str(lnburi[0]["sateliti"][0]):
			return _planSatelitFix(model, alegeri, nm, serviciu)
	cfg = nm.getNimConfig(model["slot"])
	plan = {"slot": model["slot"], "tinta": [], "schimbari": [], "rezumat": [], "avertismente": [], "oprire": "",
		"trece_in_avansat": False, "amprenta": model["amprenta"], "sateliti": [], "lnb_schimbate": [],
		"motor": bool(model.get("motor")), "motor_schimbat": False, "fel": "schimbare"}
	if not model["editabil"]:
		plan["oprire"] = model["motiv"]
		return plan
	if alegeri.get("intrari"):
		alegeri = dict(alegeri, lnb=dict(alegeri["lnb"]))
		model, eroare = _adaugaIntrari(model, alegeri, nm)
		if eroare:
			plan["oprire"] = eroare
			return plan
		plan["adaugati"] = sorted(int(p) for p in alegeri["intrari"].values())
	greseala = valideaza(model, alegeri)
	if greseala:
		plan["oprire"] = greseala
		return plan
	ids = schimbate(model, alegeri)
	plan["lnb_schimbate"] = ids
	# The motorized LNB is among those changed (or the 13V commands, which apply to all): then the motor's
	# second cable also uses the change (NimManager.py:86-89, 363-366)
	pe_id = dict((l["id"], l) for l in model["lnburi"])
	plan["motor_schimbat"] = any(pe_id[i]["toti"] or pe_id[i]["diseqc"] == "1_2" for i in ids) or \
		(bool(alegeri.get("diseqc13V")) != bool(model["diseqc13V"]) and bool(model.get("motor")))
	legate = tunereCuAcelasiLnb(nm, model["slot"], plan["motor_schimbat"])
	tinta, rezumat, oprire = plan["tinta"], plan["rezumat"], []
	if bool(alegeri.get("diseqc13V")) != bool(model["diseqc13V"]):
		tinta.append(("diseqc13V", "true" if alegeri.get("diseqc13V") else "false"))
		rezumat.append(_("%s: %s în loc de %s") % ("%s, %s" % (_("Tuner"), _("Comenzi DiSEqC la 13 V")),
			_textDa(alegeri.get("diseqc13V")), _textDa(model["diseqc13V"])))
		# applies to all tuner satellites
		for lnb in model["lnburi"]:
			plan["sateliti"].extend(lnb["sateliti"])
	if model["mod"] == "simple":
		conversie = any(pe_id[i]["comanda"] != alegeri["lnb"][i].get("comanda", pe_id[i]["comanda"])
			or alegeri["lnb"][i].get("tip", pe_id[i]["tip"]) != TIP_UNIVERSAL for i in ids)
		if conversie:
			plan["trece_in_avansat"] = True
			_tintaConversie(model, alegeri, cfg, nm, tinta, rezumat, oprire)
	elif model["mod"] == "advanced":
		_tintaAvansat(model, alegeri, tinta, rezumat)
		plan["avertismente"].extend(avertismentePorturi(model, alegeri))
	for lnb in model["lnburi"]:
		if lnb["id"] in ids:
			# only the satellites that the LNB actually serves: those with a specific LNB go through their own LNB (R1)
			plan["sateliti"].extend(satelitiServiti(model, lnb))
	plan["sateliti"] = sorted(set(plan["sateliti"]))
	# IF: stop only when the new LNB cannot tune anything from everything it serves (revision, B1)
	for lnb_id in ids:
		nou = lnbDupaAlegeri(model, alegeri, lnb_id)
		serviti = satelitiServiti(model, nou)
		if not serviti:
			# a second "all satellites" (the core uses the first one) or an LNB whose satellites all have their own specific
			# LNB: nothing passes through it during tuning, so it has nothing to stop or count
			continue
		fi = verificaFI(nou, nm, serviti)
		if not fi["cunoscut"] or fi["total_tp"] == 0:
			if fi["cunoscut"]:
				plan["avertismente"].append(_("Pe %s nu știu niciun transponder, deci nu pot verifica frecvența "
					"intermediară.") % _listaNume(nm, serviti))
			continue
		if fi["bune_tp"] == 0:
			oprire.append(_("Cu acest LNB, receptorul nu poate acorda niciun transponder de pe %s: frecvența "
				"intermediară iese din 900-2200 MHz.") % _listaNume(nm, serviti))
			continue
		if fi["bune_tp"] < fi["total_tp"]:
			# digits follow nouns, so the text is correct even for "20 de" (Romanian requires "de" from 20 upwards)
			plan["avertismente"].append("%s: %s" % (nou["eticheta"], _("Cu acest LNB se pot acorda numai o parte "
				"din transponderele cunoscute: %d din %d, pe sateliți: %d din %d.") % (fi["bune_tp"], fi["total_tp"],
				fi["bune_sat"], fi["total_sat"])))
		# the channel can also run on an "equal to" or linked tuner, which uses the same LNB
		if serviciu and serviciu.get("slot") in legate and serviciu.get("orbital") in serviti \
				and serviciu.get("frecventa"):
			osc = oscilatoareKhz(nou)
			if osc is not None and not calcul(osc, serviciu["frecventa"], serviciu.get("polarizare", 0))["acceptat"]:
				plan["avertismente"].append(_("Canalul care rulează acum (pe %s) nu se mai poate acorda cu acest LNB.")
					% _numeSatelit(nm, serviciu["orbital"]))
	if tinta and receptorCuMotor(nm, model):
		plan["avertismente"].append(avertismentMotor())
	if oprire:
		plan["oprire"] = oprire[0]
	for cale, text in tinta:
		el = element(cfg, cale)
		inainte = None if (el is None or _esteNimic(el)) else textElement(el)
		if inainte != text:
			plan["schimbari"].append((cale, inainte, text))
	if not plan["schimbari"] and not plan["oprire"]:
		plan["oprire"] = _("Nu ai schimbat nimic.")
	return plan


def detalii(plan):
	""""Details" lines: each path in config.Nims.N, before and after; "no LNB" assignments of the remaining satellites
	are gathered into a single line"""
	randuri = []
	fara_lnb = 0
	for cale, inainte, dupa in plan["schimbari"]:
		if inainte is None and dupa == "0" and cale.startswith("advanced.sat.") and cale.endswith(".lnb"):
			# "all satellites" 2-4 (3602-3604) are not satellites: they enter the same line, without being counted
			if _intSauNimic(cale.split(".")[2]) not in TOTI_SATELITII:
				fara_lnb += 1
			continue
		randuri.append("config.Nims.%d.%s: %s -> %s" % (plan["slot"], cale, _("(nou)") if inainte is None else inainte,
			dupa))
	if fara_lnb:
		randuri.append(_("Sateliți fără LNB anume (advanced.sat.*.lnb = 0): încă %d.") % fara_lnb)
	return randuri
