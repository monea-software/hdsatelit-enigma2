# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistentaFlux.py: operatia "flux" a Asistentei (Components/HdsAsistentaBroker.op_flux). Spune ce flux prinde acum
# tunerul canalului deschis, din tabelele RECEPTIONATE, nu din lista de canale (lamedb): TSID-ul din PAT si SDT, ONID-ul
# din SDT, reteaua (ID si nume) din NIT actual, descriptorul de livrare al transponderului prins (pozitia orbitala,
# frecventa, polarizarea, rata) si primele nume de servicii. Asa echipa afla pe ce satelit e antena fara scanare si fara
# nicio scriere (randul TODO 14.11 19:42, AS26: acolo pozitia s-a dedus din rasterul frecventelor).
#
# Numai citire: trei filtre de sectiune (PAT pe PID 0, SDT actual 0x42 pe PID 0x11, NIT actual 0x40 pe PID 0x10) pe
# demultiplexorul serviciului redat, deschise prin SursaDemux din Components/HdsAnalizaFlux.py (acelasi fel de filtru ca
# eDVBSectionReader). Canalul omului nu se schimba, tunerul nu se muta, nimic nu se scrie pe disc. Filtrele se inchid in
# finally; toata citirea dureaza cel mult TERMEN_S (NIT se repeta cel putin o data la 10 s). Ruleaza pe firul sesiunii
# de asistenta, nu pe firul enigma2: de pe firul enigma2 se ia numai demuxul si referinta (Screens/HdsAsistentaSemn._flux).
#
# "flux POZITIE FRECVENTA POL [RATA]" (TODO 15.11 01:55): acelasi citit pe un tuner LIBER acordat pe transponderul cerut,
# fara sa se schimbe canalul omului (ia_tuner_liber, mai jos; tunerul il ia si il elibereaza Screens/HdsAsistentaSemn).
# "flux POZITIE FRECVENTA POL RATA|- ISI|- [PLS COD]" (TODO 15.11 09:24, SC2): un transponder multistream, cu fluxul si
# secventa PLS ajunse la nucleu (HdsGasireSemnal.acordeaza, copie_tp), pe un tuner care poate alege fluxul; un ISI care nu
# e pe purtatoare se acordeaza cu parametrii ei din satellites.xml, ca sa se vada ce raporteaza driverul.
#
# Partea de sus nu importa nimic din enigma2: probele de pe PC dau o sursa falsa (sectiuni facute de ele).

import re
import time
from gettext import gettext as _
from threading import Event

from Components.HdsAnalizaFlux import SursaDemux, antet, citeste_pat, descriptori, imparte, sectiune, text_dvb, _u16

TERMEN_S = 12.0            # toata citirea; NIT actual vine cel putin o data la 10 s
PAS_MS = 100               # un pas al buclei (poll)
CITIRI_PE_PAS = 64         # citiri pe filtru intr-un pas (driverul poate da o sectiune la o citire)
CITIRE = 65536
MAX_SERVICII = 12          # numele de servicii aratate
MAX_TRANSPORTURI = 400     # transporturile din NIT tinute minte

PID_PAT, PID_NIT, PID_SDT = 0x0000, 0x0010, 0x0011
TID_PAT, TID_NIT, TID_SDT = 0x00, 0x40, 0x42

POLARIZARE = ("H", "V", "L", "R")
MODULATIE_S = ("auto", "QPSK", "8PSK", "16QAM")
MODULATIE_C = {1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256"}
FEC_S = {1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10"}


# ---------------------------------------------------------------- partea curata: descriptorii de livrare

def _bcd(octeti):
	"""Cifrele BCD ale octetilor -> numarul (None la o cifra mai mare de 9)."""
	n = 0
	for b in bytearray(octeti):
		hi, lo = b >> 4, b & 0x0F
		if hi > 9 or lo > 9:
			return None
		n = n * 100 + hi * 10 + lo
	return n


def text_pozitie(zecimi, est=True):
	"""Pozitia orbitala in zecimi de grad -> "19.2E" / "30.0W"."""
	if zecimi is None:
		return "?"
	return "%d.%d%s" % (zecimi // 10, zecimi % 10, "E" if est else "W")


def livrare_satelit(c):
	"""satellite_delivery_system_descriptor (0x43, EN 300 468 6.2.13.2) -> dict sau None."""
	c = bytearray(c or b"")
	if len(c) < 11:
		return None
	f = _bcd(c[0:4])                     # 8 cifre, in 10 kHz (011.72750 GHz -> 01172750)
	poz = _bcd(c[4:6])                   # 4 cifre, in zecimi de grad
	b = c[6]
	est = bool(b & 0x80)
	s2 = bool(b & 0x04)
	sr = _bcd(c[7:10] + bytearray([c[10] & 0xF0]))  # FEC nu este o cifra BCD (poate fi si 0xF)
	if sr is not None:
		sr //= 10
	return {"fel": "satelit", "frecventa_mhz": (f / 100.0) if f is not None else None, "pozitie": poz, "est": est,
		"text_pozitie": text_pozitie(poz, est), "polarizare": POLARIZARE[(b >> 5) & 3],
		"sistem": "DVB-S2" if s2 else "DVB-S", "modulatie": MODULATIE_S[b & 3],
		"rata_ks": (sr / 10.0) if sr is not None else None, "fec": FEC_S.get(c[10] & 0x0F),
		"rolloff": ("0.35", "0.25", "0.20")[(b >> 3) & 3] if s2 and ((b >> 3) & 3) < 3 else None}


def livrare_s2(c):
	"""Descriptor 0x79: numai ISI si indexul Gold anuntate explicit, nu valori presupuse."""
	c = bytearray(c or b"")
	if not c:
		return None
	i, rez = 1, {}
	if c[0] & 0x80:
		if len(c) < i + 3:
			return None
		gold = ((c[i] & 3) << 16) | (c[i + 1] << 8) | c[i + 2]
		if gold >= PLS_COD_MAX:
			return None
		rez.update(pls_mode=1, pls_code=gold)
		i += 3
	if c[0] & 0x40:
		if len(c) < i + 1:
			return None
		rez["is_id"] = c[i]
	return rez


def livrare_cablu(c):
	"""cable_delivery_system_descriptor (0x44) -> dict sau None."""
	c = bytearray(c or b"")
	if len(c) < 11:
		return None
	f = _bcd(c[0:4])                     # 8 cifre, in 100 Hz (0312.0000 MHz)
	sr = _bcd(c[7:11])
	if sr is not None:
		sr //= 10
	return {"fel": "cablu", "frecventa_mhz": (f / 10000.0) if f is not None else None,
		"modulatie": MODULATIE_C.get(c[6], "?"), "rata_ks": (sr / 10.0) if sr is not None else None}


def livrare_terestru(c):
	"""terrestrial_delivery_system_descriptor (0x5A) -> dict sau None (frecventa binara, in 10 Hz)."""
	c = bytearray(c or b"")
	if len(c) < 4:
		return None
	f = (c[0] << 24) | (c[1] << 16) | (c[2] << 8) | c[3]
	return {"fel": "terestru", "frecventa_mhz": f / 100000.0}


LIVRARE = {0x43: livrare_satelit, 0x44: livrare_cablu, 0x5A: livrare_terestru}


def text_dvb_curat(b, n=60):
	"""Numele vechi (ASY), pastrat pentru apelanti: acelasi lucru cu HdsAnalizaFlux.text_dvb, care scoate de tot codurile
	de control DVB (0x86/0x87 in mijlocul cuvintelor, 19.2E: "Sky Sport B undesliga") in orice set de caractere. O singura
	functie, nu doua copii (TODO 15.11 01:55)."""
	return text_dvb(b, n)


def citeste_sdt(s):
	"""SDT actual -> {"tsid", "onid", "servicii": {sid: {"nume", "furnizor", "tip"}}}, sau None (ca
	HdsAnalizaFlux.citeste_sdt, cu numele prin text_dvb_curat)."""
	s = sectiune(s)
	if s is None or s[0] not in (0x42, 0x46) or len(s) < 15:
		return None
	servicii = {}
	i, sfarsit = 11, len(s) - 4
	while i + 5 <= sfarsit:
		sid = _u16(s, i)
		n = ((s[i + 3] & 0x0F) << 8) | s[i + 4]
		rec = {"nume": u"", "furnizor": u"", "tip": None}
		for tag, c in descriptori(s, i + 5, min(i + 5 + n, sfarsit)):
			if tag == 0x48 and len(c) >= 2:
				rec["tip"] = c[0]
				np = c[1]
				rec["furnizor"] = text_dvb_curat(c[2:2 + np])
				j = 2 + np
				if j < len(c):
					rec["nume"] = text_dvb_curat(c[j + 1:j + 1 + c[j]])
		servicii[sid] = rec
		i += 5 + n
	return {"tsid": _u16(s, 3), "onid": _u16(s, 8), "servicii": servicii}


def citeste_nit_livrare(s):
	"""NIT actual -> {"retea_id", "nume", "transporturi": [{"tsid", "onid", "livrare"}]}, sau None. Spre deosebire de
	HdsAnalizaFlux.citeste_nit, tine si descriptorul de livrare al fiecarui transport."""
	s = sectiune(s)
	if s is None or s[0] != TID_NIT or len(s) < 16 or not s[1] & 0x80 or not s[5] & 1 or s[6] > s[7]:
		return None
	sfarsit = len(s) - 4
	n = ((s[8] & 0x0F) << 8) | s[9]
	if 10 + n + 2 > sfarsit or not _descriptori_intregi(s, 10, 10 + n):
		return None
	rez = {"retea_id": _u16(s, 3), "nume": u"", "transporturi": []}
	for tag, c in descriptori(s, 10, min(10 + n, sfarsit)):
		if tag == 0x40:
			rez["nume"] = text_dvb_curat(c)
	i = 10 + n
	lungime = ((s[i] & 0x0F) << 8) | s[i + 1]
	i += 2
	capat = i + lungime
	if capat != sfarsit:
		return None
	while i + 6 <= capat:
		tsid, onid = _u16(s, i), _u16(s, i + 2)
		n = ((s[i + 4] & 0x0F) << 8) | s[i + 5]
		if i + 6 + n > capat or not _descriptori_intregi(s, i + 6, i + 6 + n):
			return None
		livrare = None
		s2, s2_valid = {}, True
		for tag, c in descriptori(s, i + 6, min(i + 6 + n, capat)):
			f = LIVRARE.get(tag)
			if f is not None and livrare is None:
				livrare = f(c)
			if tag == 0x79:
				flux = livrare_s2(c)
				if flux is None or any(k in s2 and s2[k] != v for k, v in (flux or {}).items()):
					s2_valid = False
				else:
					s2.update(flux)
		if livrare and livrare["fel"] == "satelit":
			livrare.update(s2)
			livrare["valid"] = s2_valid and all(livrare.get(k) is not None for k in ("frecventa_mhz", "pozitie", "rata_ks"))
		rez["transporturi"].append({"tsid": tsid, "onid": onid, "livrare": livrare})
		i += 6 + n
	if i != capat:
		return None
	return rez


def _descriptori_intregi(s, i, capat):
	while i + 2 <= capat:
		i += 2 + s[i + 1]
	return i == capat


def din_referinta(sref):
	"""Ce spune lista de canale (referinta serviciului): TSID, ONID si pozitia din namespace (satelit), sau felul."""
	parti = (sref or "").split(":")
	rez = {"tsid": None, "onid": None, "ns": None, "text_pozitie": None}
	try:
		rez["tsid"] = int(parti[4], 16)
		rez["onid"] = int(parti[5], 16)
		ns = int(parti[6], 16)
		rez["ns"] = ns
		sus = (ns >> 16) & 0xFFFF
		if sus == 0xFFFF:
			rez["text_pozitie"] = "cablu"
		elif sus == 0xEEEE:
			rez["text_pozitie"] = "terestru"
		elif 0 < sus <= 3600:
			rez["text_pozitie"] = text_pozitie(sus) if sus <= 1800 else text_pozitie(3600 - sus, False)
	except (IndexError, ValueError):
		pass
	return rez


# ---------------------------------------------------------------- transponderul ales, pe un tuner liber
# (TODO 15.11 01:55, flux pe transponder ales) "flux POZITIE FRECVENTA POL [RATA]": acelasi citit, dar pe un tuner LIBER
# acordat pe transponderul cerut, fara sa se schimbe canalul omului. Tunerul se ia ca la scanare si la proba tunerului B
# (eDVBResourceManager.allocateRawChannel: refuza singur tunerele ocupate de canalul deschis, de inregistrari, de
# transmisii si pe cele legate sau dependente de unul ocupat), demuxul cu reserveDemux() al canalului brut. Un tuner cu
# motor se ia numai cand antena lui e deja pe pozitia ceruta (nucleul o stie): op-ul nu misca antena. Fara tuner liber:
# raspuns clar, nimic schimbat. Partea de aici nu atinge enigma2 (alocarea, acordul si celelalte vin ca functii).

POL_TEXT = {"H": 0, "V": 1, "L": 2, "R": 3}   # eDVBFrontendParametersSatellite.Polarisation_*
SISTEM_S, SISTEM_S2 = 0, 1
TOLERANTA_KHZ = 2000                          # satellites.xml si lista pot diferi cu cativa kHz (HdsGasireSemnal)
FARA_INREGISTRARE_S = 60                      # nicio luare de tuner cu o inregistrare programata mai devreme de atat
PAZA_S = TERMEN_S + 20                        # tunerul se elibereaza singur dupa atat, daca sesiunea nu o face
ACORD_S = 15.0
_acord_activ = None
EXEMPLU = "flux 19.2E 11494 H 22000"
EXEMPLU_FLUX = "flux 5.0W 12536 H 30000 4 root 1"
# fluxul unui transponder multistream (ISI, secventa si codul PLS), ca in lib/dvb/frontendparms.h: Root 0, Gold 1, Combo 2
PLS_TEXT = {"ROOT": 0, "GOLD": 1, "COMBO": 2}
PLS_NUME = {0: "Root", 1: "Gold", 2: "Combo"}
ISI_MAX = 255
PLS_COD_MAX = 262143


def pozitie_din_text(t):
	"""19.2E / 5.0W / 13E -> pozitia bruta in zecimi de grad (0..3599; 5.0W = 3550, ca in nimmanager), sau None."""
	m = re.match(r"^([0-9]{1,3})(?:[.,]([0-9]))?([EeWw])$", (t or "").strip())
	if not m:
		return None
	z = int(m.group(1)) * 10 + int(m.group(2) or 0)
	if z > 1800:
		return None
	if m.group(3) in "Ww":
		z = (3600 - z) % 3600
	return z


def text_pozitie_bruta(poz):
	"""Pozitia bruta (0..3599) -> 19.2E / 5.0W."""
	if poz is None:
		return "?"
	return text_pozitie(poz) if poz <= 1800 else text_pozitie(3600 - poz, False)


def _flux_din_argumente(isi_t, mod_t, cod_t):
	"""ISI ("-" = fara filtru, numai PLS), secventa PLS (root, gold, combo) si codul ei -> ({"is_id", "pls_mode",
	"pls_code"} sau None fara niciunul, motivul)."""
	if not (isi_t or mod_t or cod_t):
		return None, ""
	isi = -1
	if isi_t and isi_t != "-":
		try:
			isi = int(isi_t)
		except ValueError:
			isi = -2
		if not 0 <= isi <= ISI_MAX:
			return None, "(fluxul %s nu se intelege: ISI intre 0 si %d sau -, de pilda: %s)" % (isi_t, ISI_MAX, EXEMPLU_FLUX)
	mod = PLS_TEXT.get((mod_t or "gold").upper())
	if mod is None:
		return None, "(secventa PLS %s nu se intelege: root, gold sau combo)" % mod_t
	cod = 0
	if cod_t:
		try:
			cod = int(cod_t)
		except ValueError:
			cod = -1
		if not 0 <= cod <= PLS_COD_MAX:
			return None, "(codul PLS %s nu se intelege: intre 0 si %d)" % (cod_t, PLS_COD_MAX)
	if mod_t and not cod_t:
		return None, "(dupa secventa PLS vine si codul ei, de pilda: %s)" % EXEMPLU_FLUX
	return {"is_id": isi, "pls_mode": mod, "pls_code": cod}, ""


def _pls_implicit(mod, cod):
	"""Secventa PLS implicita in oricare scriere a ei (Gold 0, Combo 0, Root 0 si 1), ca Screens/ScanerSatelit."""
	return cod in (0, 1) if mod == 0 else cod == 0


def cheie_flux(t):
	"""(ISI sau -1, (secventa, cod) sau None) ca HdsGasireSemnal.cheie_flux, fara enigma2: fluxul 0 cu secventa
	implicita e acelasi transponder cu cel fara flux."""
	try:
		isi = int(t.get("is_id", -1))
		mod, cod = int(t.get("pls_mode", 1)), int(t.get("pls_code", 0))
	except (TypeError, ValueError):
		return (-1, None)
	isi = isi if 0 <= isi <= ISI_MAX else -1
	pls = None if _pls_implicit(mod, cod) else (mod, cod)
	if isi <= 0 and pls is None:
		return (-1, None)
	return (isi, pls)


def text_flux(t):
	"""„ flux 4 PLS Root 1”, „ flux 4” sau "" (transponder obisnuit)."""
	isi, pls = cheie_flux(t or {})
	parti = []
	if isi >= 0:
		parti.append("flux %d" % isi)
	if pls is not None:
		parti.append("PLS %s %d" % (PLS_NUME.get(pls[0], "?"), pls[1]))
	return (" " + " ".join(parti)) if parti else ""


def cerere_din_argumente(args):
	"""Argumentele op-ului: [POZITIE, FRECVENTA, POL, RATA, ISI, PLS, COD_PLS], toate optionale in catalog; ultimele
	trei numai pentru un transponder multistream (RATA "-" cand nu se da, de pilda „5.0W 12536 H - 4”).
	-> (None, "") fara niciunul (canalul deschis, ca pana acum), (cerut, "") sau (None, motivul pentru echipa)."""
	a = [(x or "").strip() for x in (args or [])] + ["", "", "", "", "", "", ""]
	poz_t, f_t, pol_t, sr_t, isi_t, mod_t, cod_t = a[:7]
	if sr_t == "-":
		sr_t = ""
	if not (poz_t or f_t or pol_t or sr_t or isi_t or mod_t or cod_t):
		return None, ""
	if not (poz_t and f_t and pol_t):
		return None, "(transponderul cere cel putin POZITIE FRECVENTA POL, de pilda: %s)" % EXEMPLU
	poz = pozitie_din_text(poz_t)
	if poz is None:
		return None, "(pozitia %s nu se intelege: scrie-o ca 19.2E sau 5.0W)" % poz_t
	try:
		f = int(f_t)
	except ValueError:
		f = 0
	if not 2000 <= f <= 30000:
		return None, "(frecventa %s nu se intelege: in MHz, de pilda 11494)" % f_t
	pol = POL_TEXT.get(pol_t.upper())
	if pol is None:
		return None, "(polarizarea %s nu se intelege: H, V, L sau R)" % pol_t
	sr = None
	if sr_t:
		try:
			sr = int(sr_t)
		except ValueError:
			sr = 0
		if not 100 <= sr <= 100000:
			return None, "(rata %s nu se intelege: in kS/s, de pilda 27500)" % sr_t
	flux, motiv = _flux_din_argumente(isi_t, mod_t, cod_t)
	if motiv:
		return None, motiv
	cerut = {"poz": poz, "text_pozitie": text_pozitie_bruta(poz), "frecventa_mhz": f, "pol": pol_t.upper(),
		"polarisation": pol, "rata_ks": sr}
	if flux is not None:
		cerut["flux"] = flux
	return cerut, ""


def text_cerut(cerut):
	return "%s %d MHz %s%s%s" % (cerut["text_pozitie"], cerut["frecventa_mhz"], cerut["pol"],
		(" %d kS/s" % cerut["rata_ks"]) if cerut.get("rata_ks") else "", text_flux(cerut.get("flux")))


def text_tp(tp):
	"""Transponderul acordat (campurile nucleului, cu fluxul la multistream) -> text scurt pentru echipa."""
	return "%s MHz %s %s kS/s, %s%s" % (_num(tp["frequency"] / 1000.0),
		"HVLR"[tp["polarisation"]] if tp.get("polarisation") in (0, 1, 2, 3) else "?", _num(tp["symbol_rate"] / 1000.0),
		"DVB-S2" if tp.get("system") == SISTEM_S2 else "DVB-S", text_flux(tp))


def alege_transponder(cerut, lista):
	"""Transponderul de acordat: cel din satellites.xml (lista = HdsGasireSemnal.transpondere, cu toti parametrii
	nucleului si fluxul) cu aceeasi polarizare, frecventa la +-2 MHz, cand e data rata la 1 % si acelasi flux; cel mai
	apropiat. Un flux cerut care nu e in lista ia parametrii purtatoarei din satellites.xml (alt flux al ei) si fluxul
	cerut, ca sa se vada si ce face driverul cu un ISI care lipseste. Fara purtatoare in lista, cu RATA data: DVB-S cu
	FEC automat (DVB-S2 cere FEC-ul adevarat; un flux cere DVB-S2, deci atunci nu se poate).
	-> (tp, de_unde) sau (None, motivul)."""
	f = cerut["frecventa_mhz"] * 1000
	sr = cerut["rata_ks"] * 1000 if cerut.get("rata_ks") else None
	flux = cerut.get("flux")
	cheie = cheie_flux(flux) if flux is not None else (-1, None)
	gasit, dif_min, purtatoare, dif_p = None, None, None, None
	for e in lista or []:
		t = e.get("tp") or {}
		if t.get("polarisation") != cerut["polarisation"]:
			continue
		dif = abs(int(t.get("frequency", 0)) - f)
		if dif > TOLERANTA_KHZ:
			continue
		if sr is not None and abs(int(t.get("symbol_rate", 0)) - sr) > max(1000, sr // 100):
			continue
		if t.get("system") == SISTEM_S2 and (dif_p is None or dif < dif_p):
			purtatoare, dif_p = t, dif
		if cheie_flux(t) != cheie:
			continue
		if dif_min is None or dif < dif_min:
			gasit, dif_min = t, dif
	if gasit is not None:
		return dict(gasit), "satellites.xml"
	if flux is not None and cheie != (-1, None):
		if purtatoare is None:
			return None, ("(purtatoarea %s nu e in satellites.xml ca DVB-S2: fluxul cere parametrii ei (FEC, modulatie))"
				% text_cerut(cerut))
		tp = dict((k, v) for k, v in purtatoare.items() if k not in ("is_id", "pls_mode", "pls_code"))
		tp.update(flux)
		return tp, "purtatoarea din satellites.xml%s, cu fluxul cerut" % text_flux(purtatoare)
	if sr is None:
		return None, ("(transponderul %s nu e in satellites.xml: da si RATA (kS/s), de pilda: %s)" % (
			text_cerut(cerut), EXEMPLU))
	return ({"frequency": f, "symbol_rate": sr, "polarisation": cerut["polarisation"], "fec": 0, "inversion": 2,
		"orbital_position": cerut["poz"], "system": SISTEM_S, "modulation": 1, "rolloff": 0, "pilot": 2},
		"nu e in satellites.xml: DVB-S cu FEC automat")


def litera(slot):
	return chr(ord("A") + slot) if isinstance(slot, int) and 0 <= slot < 26 else str(slot)


def _referinta_transport(tp, lista):
	"""Identitatea randului ales sta separat de campurile trimise nucleului."""
	identitati = set()
	for e in lista or []:
		if e.get("tp") == tp:
			tsid, onid = e.get("tsid"), e.get("onid")
			if all(isinstance(v, int) and 0 <= v <= 65535 for v in (tsid, onid)):
				identitati.add((tsid, onid))
	if len(identitati) == 1:
		tsid, onid = identitati.pop()
		return {"tsid": tsid, "onid": onid}
	return {}


def _primul(x):
	"""Legaturile SWIG intorc uneori (cod, obiect)."""
	if isinstance(x, (tuple, list)):
		return x[-1] if x else None
	return x


class AcordFlux(object):
	"""Starea nucleului se aplica numai din evenimentul timerului interfetei."""

	def __init__(self, canal, fe, param, timer):
		self.canal, self.fe, self.param = canal, fe, param
		self.timer = timer
		self.pornit = _monoton()
		self.gata = Event()
		self.oprit = Event()
		self.inchis = False
		timer.callback.append(self.tic)
		timer.start(PAS_MS, False)

	def inchide(self, motiv=None):
		"""Numai pe firul interfetei; nu lasa referinte native pe firul sesiunii."""
		global _acord_activ
		if self.inchis:
			return
		self.inchis = True
		if motiv:
			self.param["eroare"] = motiv
		self.param["demux"] = None
		self.oprit.set()
		self.timer.stop()
		self.timer.callback.remove(self.tic)
		self.canal = self.fe = None
		if _acord_activ is self:
			_acord_activ = None
		self.gata.set()

	def tic(self):
		if self.inchis:
			return
		if self.oprit.is_set():
			self.inchide()
			return
		try:
			stare = _primul(self.fe.getState())
			# Nucleul publica stateLock dupa FE_HAS_LOCK, nu la intoarcerea tune().
			if stare == 3:
				if not self.gata.is_set():
					demux = _primul(self.canal.reserveDemux())
					if not isinstance(demux, int) or demux < 0:
						self.inchide(_("Nu s-a putut lua demuxul după acordarea tunerului."))
						return
					self.param["demux"] = demux
					self.gata.set()
			elif self.gata.is_set() or stare in (2, 4, 5):
				self.inchide(_("Tunerul nu are acord stabil pe transponderul cerut."))
			elif _monoton() - self.pornit >= ACORD_S:
				self.inchide(_("Tunerul nu s-a acordat la timp pe transponderul cerut."))
		except Exception as e:
			self.inchide(_("Acordarea tunerului nu se poate verifica: %s") % _eroare(e))


class DetinatorFlux(object):
	"""Referinta tinuta de apelantul de pe firul interfetei, inclusiv paza lui."""

	def __init__(self, acord):
		self.acord = acord

	def __del__(self):
		self.acord.inchide(None if self.acord.oprit.is_set() else _("Citirea fluxului a fost anulată."))


def ia_tuner_liber(cerut, tunere, transpondere, aloca, acordeaza, motiv_refuz=None, pozitie_motor=None,
		inregistrare_curand=False):
	"""Pe firul enigma2: cere acordul unui tuner liber; acordul ramane asincron in rezultat["acord"].
	tunere = HdsGasireSemnal.tunere(); transpondere(poz, s2) = HdsGasireSemnal.transpondere; aloca(slot) = canalul brut
	sau None (ocupat); acordeaza(frontend, tp) = codul nucleului; pozitie_motor(slot) = unde e antena tunerului cu motor
	(None / -1 = nestiut). -> (rezultat, canal): rezultat {"demux", "slot", "litera", "tuner", "tp", "de_unde", "ales"}
	sau {"eroare": text}; demux ramane None pana la stateLock. Canal este detinatorul eliberat pe firul interfetei.
	CitesteText asteapta semnalul numai pe firul sesiunii. Paza apelantului inchide si acordul neterminat."""
	global _acord_activ
	if _acord_activ is not None:
		_acord_activ.inchide(_("Citirea fluxului a fost înlocuită de o operație nouă."))
		_acord_activ = None
	poz, unde = cerut["poz"], cerut["text_pozitie"]
	if inregistrare_curand:
		return {"eroare": "(o inregistrare programata incepe in mai putin de %d s: tunerul nu se ia acum)" %
			FARA_INREGISTRARE_S}, None
	setati = [t for t in tunere or [] if any(s.get("poz") == poz for s in t.get("sateliti") or [])]
	if not setati:
		return {"eroare": "(niciun tuner nu e setat pentru %s (Meniu > Setari tuner): fluxul nu se poate citi)" % unde}, None
	lista, _sarite = transpondere(poz, any(t.get("s2") for t in setati))
	tp, de_unde = alege_transponder(cerut, lista)
	# un flux 1..255 sau o secventa PLS aleasa cere un tuner care alege fluxul (HdsGasireSemnal.tunere, "ms")
	cere_ms = tp is not None and cheie_flux(tp) != (-1, None)
	if tp is None:
		return {"eroare": de_unde}, None
	if motiv_refuz is not None:
		m = motiv_refuz(tp)
		if m:
			return {"eroare": "(transponderul %s nu se poate acorda: %s)" % (text_tp(tp), m)}, None
	ocupate, motor, fara_s2, fara_ms = [], [], [], []
	for t in sorted(setati, key=lambda x: bool(x.get("motor"))):
		slot = t["slot"]
		if tp["system"] == SISTEM_S2 and not t.get("s2"):
			fara_s2.append(litera(slot))
			continue
		if cere_ms and not t.get("ms", True):
			fara_ms.append(litera(slot))
			continue
		if t.get("motor"):
			acum = pozitie_motor(slot) if pozitie_motor is not None else None
			if acum != poz:
				motor.append("%s (antena pe %s)" % (litera(slot), text_pozitie_bruta(acum) if isinstance(acum, int) and
					0 <= acum < 3600 else "nestiut"))
				continue
		canal = _primul(aloca(slot))
		if not canal:
			ocupate.append(litera(slot))
			continue
		fe = _primul(canal.getFrontend())
		if not fe:
			ocupate.append(litera(slot))
			continue
		cod = acordeaza(fe, tp)
		if cod != 0:
			return {"eroare": "(nucleul a refuzat acordul pe tunerul %s, codul %s: %s)" % (litera(slot), cod,
				text_tp(tp))}, None
		from enigma import eTimer
		rez = {"demux": None, "slot": slot, "litera": litera(slot), "tuner": t.get("nume") or "", "tp": tp,
			"de_unde": de_unde, "ales": cerut, "ref": None,
			"referinta_transport": _referinta_transport(tp, lista) if de_unde == "satellites.xml" else {}}
		acord = AcordFlux(canal, fe, rez, eTimer())
		rez["acord"] = acord
		_acord_activ = acord
		return rez, DetinatorFlux(acord)
	parti = []
	if ocupate:
		parti.append("ocupat: %s (canalul deschis, o inregistrare sau o transmisie)" % ", ".join(ocupate))
	if motor:
		parti.append("cu motor, pe alta pozitie: %s (op-ul nu misca antena)" % ", ".join(motor))
	if fara_s2:
		parti.append("fara DVB-S2: %s" % ", ".join(fara_s2))
	if fara_ms:
		parti.append("nu poate alege fluxul (fara multistream): %s" % ", ".join(fara_ms))
	return {"eroare": "(niciun tuner liber pentru %s; %s. Canalul omului nu s-a schimbat.)" % (
		text_cerut(cerut), "; ".join(parti))}, None


# ---------------------------------------------------------------- strangerea sectiunilor

class Tabel(object):
	"""Sectiunile unui tabel (toate numerele de sectiune ale aceleiasi versiuni, cu acelasi table_id_extension)."""

	def __init__(self, tid, acordat=False):
		# acordat: citire dupa o acordare noua (flux cu transponder ales); altfel purtarea veche a canalului deschis
		self.tid = tid
		self.acordat = acordat
		self.ext = None
		self.versiune = None
		self.ultima = None
		self.sectiuni = {}
		self.onid = None

	def primeste(self, s):
		s = sectiune(s)
		if s is None or s[0] != self.tid or len(s) < 12 or not s[1] & 0x80 or not s[5] & 1 or s[6] > s[7]:
			return
		if self.tid == TID_NIT and citeste_nit_livrare(s) is None:
			return
		tid, ext, ver, nr, ultima = antet(s)
		if not self.acordat:
			if self.ext is None:
				self.ext = ext
			elif ext != self.ext:
				return
			onid = _u16(s, 8) if self.tid == TID_SDT and len(s) >= 15 else None
			if self.versiune is not None and (ver, ultima, onid) != (self.versiune, self.ultima, self.onid):
				self.sectiuni = {}
			self.onid = onid
			self.versiune, self.ultima = ver, ultima
			self.sectiuni[nr] = s
			return
		if not s[5] & 1 or nr > ultima:
			return
		onid = _u16(s, 8) if self.tid == TID_SDT and len(s) >= 15 else None
		if (ext, ver, ultima, onid) != (self.ext, self.versiune, self.ultima, self.onid):
			self.sectiuni = {}
		self.ext, self.onid = ext, onid
		self.versiune, self.ultima = ver, ultima
		self.sectiuni[nr] = s

	def gata(self):
		return self.ultima is not None and all(k in self.sectiuni for k in range(self.ultima + 1))

	def lista(self):
		return [self.sectiuni[k] for k in sorted(self.sectiuni)]


def _nit_al_transportului(nit, pat, sdt):
	"""NIT actual include transportul receptionat: perechea TSID/ONID din SDT actual sau, fara SDT, TSID-ul din PAT.
	-> True / False, sau None cand nu exista PAT/SDT cu care sa se compare (NIT ramane folosit, ca inainte)."""
	if sdt.sectiuni and sdt.onid is not None:
		cheie = lambda t: t["tsid"] == sdt.ext and t["onid"] == sdt.onid
	elif pat.sectiuni and pat.ext is not None:
		cheie = lambda t: t["tsid"] == pat.ext
	else:
		return None
	for s in nit.lista():
		d = citeste_nit_livrare(s)
		if d is not None and any(cheie(t) for t in d["transporturi"]):
			return True
	return False


def citeste(sursa, termen=TERMEN_S, ceas=None, anulat=None, acordat=False):
	"""Citeste PAT, SDT actual si NIT actual prin `sursa` (SursaDemux sau una falsa), cel mult `termen` secunde.
	acordat=True (tuner acordat acum pe transponderul cerut): sectiunile altei generatii se arunca, iar PAT, SDT si
	NIT trebuie sa descrie acelasi transport. Altfel (canalul deschis) purtarea veche, neschimbata.
	-> {"pat", "sdt", "nit", "secunde", "erori"} (tabelele neprimite raman None)."""
	ceas = ceas or _monoton
	tabele = {PID_PAT: Tabel(TID_PAT, acordat), PID_SDT: Tabel(TID_SDT, acordat), PID_NIT: Tabel(TID_NIT, acordat)}
	tid = {PID_PAT: TID_PAT, PID_SDT: TID_SDT, PID_NIT: TID_NIT}
	deschise, resturi, erori = {}, {}, []
	pornit = ceas()
	try:
		for pid in (PID_PAT, PID_SDT, PID_NIT):
			try:
				fd = sursa.sectiuni(pid, tid[pid])
				deschise[fd] = pid
				resturi[fd] = b""
			except Exception as e:
				erori.append("filtrul PID 0x%04X: %s" % (pid, _eroare(e)))
		while deschise and ceas() - pornit < termen:
			if anulat is not None and anulat():
				tabele = {pid: Tabel(tid[pid], acordat) for pid in tid}
				erori.append(_("Citirea fluxului a fost întreruptă înainte de terminare."))
				break
			for fd in sursa.asteapta(list(deschise), PAS_MS):
				pid = deschise.get(fd)
				if pid is None:
					continue
				for _i in range(CITIRI_PE_PAS):
					try:
						buf = sursa.citeste(fd, CITIRE)
					except Exception as e:
						erori.append("citirea PID 0x%04X: %s" % (pid, _eroare(e)))
						buf = None
					if not buf:
						break
					bucati, resturi[fd] = imparte(buf, resturi[fd])
					for s in bucati:
						tabele[pid].primeste(s)
				if not acordat and tabele[pid].gata():
					sursa.inchide(fd)
					del deschise[fd]
			pat, sdt = tabele[PID_PAT], tabele[PID_SDT]
			if (acordat and all(t.gata() for t in tabele.values()) and pat.ext == sdt.ext and
					_nit_al_transportului(tabele[PID_NIT], pat, sdt)):
				break
	finally:
		for fd in list(deschise):
			sursa.inchide(fd)
	if anulat is not None and anulat():
		tabele = {pid: Tabel(tid[pid], acordat) for pid in tid}
		if not erori:
			erori.append(_("Citirea fluxului a fost întreruptă înainte de terminare."))
	pat, sdt = tabele[PID_PAT], tabele[PID_SDT]
	if acordat and pat.sectiuni and sdt.sectiuni and pat.ext != sdt.ext:
		erori.append(_("PAT și SDT provin din transporturi diferite; citirea trebuie repetată."))
		tabele = {pid: Tabel(tid[pid], acordat) for pid in tid}
	if (acordat and tabele[PID_NIT].sectiuni and
			_nit_al_transportului(tabele[PID_NIT], tabele[PID_PAT], tabele[PID_SDT]) is False):
		erori.append(_("NIT nu conține transportul PAT/SDT primit; datele lui nu sunt folosite."))
		tabele[PID_NIT] = Tabel(TID_NIT, acordat)
	rez = {"pat": None, "sdt": None, "nit": None, "secunde": round(ceas() - pornit, 1), "erori": erori}
	t = tabele[PID_PAT]
	if t.sectiuni and not acordat:
		rez["pat"] = citeste_pat(t.lista()[0])
	elif t.sectiuni:
		for s in t.lista():
			d = citeste_pat(s)
			if d is not None:
				if rez["pat"] is None:
					rez["pat"] = d
				else:
					rez["pat"]["programe"].update(d["programe"])
	t = tabele[PID_SDT]
	if rez["pat"] is not None:
		rez["pat"]["intreg"] = tabele[PID_PAT].gata()
	if t.sectiuni:
		sdt = None
		for s in t.lista():
			d = citeste_sdt(s)
			if d is None:
				continue
			if sdt is None:
				sdt = d
			else:
				sdt["servicii"].update(d["servicii"])
		if sdt is not None:
			sdt["intreg"] = t.gata()
		rez["sdt"] = sdt
	t = tabele[PID_NIT]
	if t.sectiuni:
		nit = None
		for s in t.lista():
			d = citeste_nit_livrare(s)
			if d is None:
				continue
			if nit is None:
				nit = d
			else:
				nit["transporturi"].extend(d["transporturi"])
				if not nit["nume"]:
					nit["nume"] = d["nume"]
		if nit is not None:
			nit["transporturi"] = nit["transporturi"][:MAX_TRANSPORTURI]
			nit["intreg"] = t.gata()
		rez["nit"] = nit
	return rez


def _monoton():
	try:
		return time.monotonic()
	except AttributeError:
		return time.time()


def _eroare(e):
	return "%s %s" % (type(e).__name__, getattr(e, "strerror", None) or e)


# ---------------------------------------------------------------- textul pentru echipa

def _hexa(n):
	return "0x%04X (%d)" % (n, n) if n is not None else "?"


def _text_livrare(l):
	if not l:
		return "(fara descriptor de livrare)"
	if l["fel"] == "satelit":
		return "%s, %s MHz %s, %s %s, %s kS/s" % (l["text_pozitie"], _num(l["frecventa_mhz"]), l["polarizare"],
			l["sistem"], l["modulatie"], _num(l["rata_ks"]))
	if l["fel"] == "cablu":
		return "cablu, %s MHz, %s, %s kS/s" % (_num(l["frecventa_mhz"]), l["modulatie"], _num(l["rata_ks"]))
	return "terestru, %s MHz" % _num(l["frecventa_mhz"])


def _num(x):
	if x is None:
		return "?"
	return ("%.3f" % x).rstrip("0").rstrip(".")


def _pls_egal(mod, cod, gold):
	"""Compara doua scrieri ale secventei, fara conversie a parametrilor acordarii."""
	if _pls_implicit(mod, cod):
		return gold == 0
	if mod in (1, 2):
		return cod == gold
	if mod != 0 or not 0 < cod <= PLS_COD_MAX:
		return None
	# Aceeasi recurenta EN 302 307 folosita de nucleul propriu, hdsmultistream.h.
	s = 1
	for _i in range(gold):
		s = (s >> 1) | (((s ^ (s >> 7)) & 1) << 17)
	return s == cod


def compara_transport(rez, param):
	"""Contract comun pentru text/asistenta si consumatori web: numai date PSI asociate,
	fara scrieri, acordare sau verdict hardware. Parametrii acordarii nu sunt masuratori RF."""
	d = {"stare": "neconcludent", "motiv": "tabele", "transport": None, "diferente": []}
	pat, sdt, nit = (rez.get(k) for k in ("pat", "sdt", "nit"))
	if not (pat and sdt and nit and pat.get("intreg") and sdt.get("intreg") and nit.get("intreg")):
		return d
	if pat["tsid"] != sdt["tsid"]:
		d["motiv"] = "pat_sdt"
		return d
	transporturi = [t for t in nit["transporturi"] if (t["tsid"], t["onid"]) == (sdt["tsid"], sdt["onid"])]
	if not transporturi or any(t.get("livrare") != transporturi[0].get("livrare") for t in transporturi):
		d["motiv"] = "asociere_nit"
		return d
	l = transporturi[0].get("livrare")
	if not l or l.get("valid") is False:
		d["motiv"] = "descriptor"
		return d
	d["transport"] = transporturi[0]
	ales, tp = param.get("ales") or {}, param.get("tp") or {}
	lista = din_referinta(None if ales else param.get("ref"))
	# La o cerere pe tuner liber referinta canalului redat apartine altui tuner.
	if ales:
		identitate_ceruta = param.get("referinta_transport") or {}
		lista.update(tsid=identitate_ceruta.get("tsid"), onid=identitate_ceruta.get("onid"), text_pozitie=ales.get("text_pozitie"))
	def diferenta(camp, cerut, primit, sursa="cerut"):
		if cerut is not None and primit is not None and cerut != primit:
			d["diferente"].append({"camp": camp, "cerut": cerut, "primit": primit, "sursa": sursa})
	for k in ("tsid", "onid"):
		diferenta(k, lista.get(k), sdt[k], "lista")
	identitate = all(lista.get(k) == sdt[k] for k in ("tsid", "onid"))
	if l["fel"] == "satelit":
		diferenta("text_pozitie", lista.get("text_pozitie"), l.get("text_pozitie"))
		f = ales.get("frecventa_mhz") if ales else (tp["frequency"] / 1000.0 if tp.get("frequency") else None)
		sr = ales.get("rata_ks")
		if sr is None and tp.get("symbol_rate"):
			sr = tp["symbol_rate"] / 1000.0
		pol = ales.get("pol") if ales else (POLARIZARE[tp["polarisation"]] if tp.get("polarisation") in range(4) else None)
		if f is not None and l.get("frecventa_mhz") is not None and abs(f - l["frecventa_mhz"]) > TOLERANTA_KHZ / 1000.0:
			diferenta("frecventa_mhz", f, l["frecventa_mhz"])
		if sr is not None and l.get("rata_ks") is not None and abs(sr - l["rata_ks"]) > max(1.0, sr * .01):
			diferenta("rata_ks", sr, l["rata_ks"])
		diferenta("polarizare", pol, l.get("polarizare"))
		diferenta("sistem", {0: "DVB-S", 1: "DVB-S2"}.get(tp.get("system")), l.get("sistem"), "acord")
		diferenta("modulatie", {1: "QPSK", 2: "8PSK", 3: "16QAM", 4: "16APSK", 5: "32APSK"}.get(tp.get("modulation")),
			l.get("modulatie") if l.get("modulatie") != "auto" else None, "acord")
		diferenta("fec", FEC_S.get(tp.get("fec")), l.get("fec"), "acord")
		diferenta("rolloff", {0: "0.35", 1: "0.25", 2: "0.20"}.get(tp.get("rolloff")), l.get("rolloff"), "acord")
		flux = ales.get("flux") or tp
		isi = flux.get("is_id")
		if isi is not None and 0 <= isi <= ISI_MAX:
			diferenta("is_id", isi, l.get("is_id"))
		if "pls_code" in l and "pls_code" in flux:
			mod, cod = flux.get("pls_mode", 1), flux["pls_code"]
			if _pls_egal(mod, cod, l["pls_code"]) is False:
				diferenta("pls_code", "%s %d" % (PLS_NUME.get(mod, "?"), cod), "Gold %d" % l["pls_code"])
	campuri = {x["camp"] for x in d["diferente"]}
	if campuri & {"tsid", "onid", "text_pozitie", "frecventa_mhz", "polarizare", "is_id", "pls_code"}:
		d["stare"] = "alt_transport"
	elif campuri:
		d["stare"] = "parametri_istorici" if identitate else "parametri_diferiti"
	else:
		d["stare"] = "corespunde"
	d["motiv"] = "nit_asociat"
	return d


def _text_comparatie(d):
	if d["stare"] == "neconcludent":
		return [_("Comparație neconcludentă: sunt necesare PAT, SDT și NIT complete pentru același transport. Lipsa sau incompletitudinea lor nu dovedesc un defect al tunerului.")]
	texte = {"rata_ks": lambda: _("Rata de simboluri: cerută/listă %s kS/s, NIT %s kS/s"),
		"frecventa_mhz": lambda: _("frecventa: cerut %s MHz, NIT spune %s MHz"),
		"polarizare": lambda: _("polarizarea: cerut %s, NIT spune %s"),
		"text_pozitie": lambda: _("Poziția: cerută/listă %s, NIT %s"),
		"sistem": lambda: _("Sistemul: acord %s, NIT %s"), "modulatie": lambda: _("Modulația: acord %s, NIT %s"),
		"fec": lambda: _("FEC: acord %s, NIT %s"), "rolloff": lambda: _("Roll-off: acord %s, NIT %s"),
		"is_id": lambda: _("ISI: cerut %s, NIT %s"), "pls_code": lambda: _("PLS: cerut %s, NIT %s"),
		"tsid": lambda: _("TSID: listă %s, flux %s"), "onid": lambda: _("ONID: listă %s, flux %s")}
	r = []
	for x in d["diferente"]:
		def valoare(v):
			return _num(v) if isinstance(v, (int, float)) else str(v)
		r.append(texte[x["camp"]]() % (valoare(x["cerut"]), valoare(x["primit"])))
	if d["stare"] == "parametri_istorici":
		r.append(_("Intrarea din listă are parametri vechi față de NIT-ul primit pentru același TSID/ONID. Diferența nu dovedește un tuner defect; lista și acordarea rămân neschimbate."))
	elif d["stare"] == "alt_transport":
		r.append(_("Alt transport primit față de identitatea sau parametrii ceruți. Această diferență nu dovedește un defect al tunerului."))
	elif d["stare"] == "parametri_diferiti":
		r.append(_("Parametrii primiți diferă de cei ceruți. Fără TSID/ONID de referință nu se poate confirma o intrare veche; diferența nu dovedește un defect al tunerului."))
	return r


def text(rez, param):
	"""Raspunsul operatiei: ce s-a primit din flux, apoi concluzia (pozitia antenei) si nepotrivirile cu lista."""
	ales = param.get("ales")
	lista = din_referinta(None if ales else param.get("ref"))
	if ales:
		# transponderul cerut de echipa, pe un tuner liber: "lista" e ce s-a cerut (pozitia), nu canalul deschis
		lista["text_pozitie"] = ales.get("text_pozitie")
	pat, sdt, nit = rez.get("pat"), rez.get("sdt"), rez.get("nit")
	comparatie = compara_transport(rez, param)
	if ales:
		r = ["Fluxul de pe transponderul cerut, pe tunerul liber %s (canalul omului neschimbat; citit din demux %s in %s s):"
			% (param.get("litera"), param.get("demux"), rez.get("secunde"))]
		r.append("Cerut: %s; acordat: %s, %s (%s)" % (text_cerut(ales), ales.get("text_pozitie"), text_tp(param["tp"]),
			param.get("de_unde")) if param.get("tp") else "Cerut: %s" % text_cerut(ales))
	else:
		r = ["Fluxul prins acum pe tunerul canalului deschis (citit din demux %s in %s s; nu din lista de canale):" % (
			param.get("demux"), rez.get("secunde"))]
	if param.get("canal"):
		r.append("Canal: %s" % param.get("canal"))
	if param.get("din_cale"):
		r.append("ATENTIE: canalul deschis e o inregistrare sau un flux TS din retea: tabelele sunt ale lui, nu ale antenei.")
	if not ales:
		r.append("Lista de canale spune: TSID %s, ONID %s, pozitia %s" % (_hexa(lista["tsid"]), _hexa(lista["onid"]),
			lista["text_pozitie"] or "?"))
	tsid = onid = None
	if pat:
		tsid = pat["tsid"]
		r.append("PAT: TSID %s, %d programe%s" % (_hexa(pat["tsid"]), len(pat["programe"]),
			", NIT pe PID 0x%04X" % pat["nit"] if pat.get("nit") is not None else ""))
	elif ales:
		r.append("PAT: neprimit (tunerul %s nu prinde transponderul cerut: antena, comutatorul DiSEqC, LNB-ul sau "
			"transponderul oprit)" % param.get("litera"))
	else:
		r.append("PAT: neprimit (tunerul nu are semnal sau demuxul nu primeste nimic)")
	if sdt:
		tsid = sdt["tsid"] if tsid is None else tsid
		onid = sdt["onid"]
		nume = [x["nume"] for _sid, x in sorted(sdt["servicii"].items()) if x.get("nume")]
		furnizori = sorted(set(x["furnizor"] for x in sdt["servicii"].values() if x.get("furnizor")))
		r.append("SDT actual: TSID %s, ONID %s, %d servicii%s" % (_hexa(sdt["tsid"]), _hexa(sdt["onid"]),
			len(sdt["servicii"]), "" if sdt.get("intreg") else " (nu toate sectiunile)"))
		if nume:
			r.append("  servicii: " + ", ".join(nume[:MAX_SERVICII]) + (" ..." if len(nume) > MAX_SERVICII else ""))
		if furnizori:
			r.append("  furnizori: " + ", ".join(furnizori[:6]))
	else:
		r.append("SDT actual: neprimit")
	al_nostru = None
	pozitii = {}
	if nit:
		for t in nit["transporturi"]:
			l = t.get("livrare")
			if l and l["fel"] == "satelit":
				pozitii[l["text_pozitie"]] = pozitii.get(l["text_pozitie"], 0) + 1
		al_nostru = comparatie["transport"]
		r.append("NIT actual: reteaua %s \"%s\", %d transporturi%s" % (_hexa(nit["retea_id"]), nit["nume"],
			len(nit["transporturi"]), "" if nit.get("intreg") else " (nu toate sectiunile)"))
		if pozitii:
			r.append("  pozitiile din descriptorii de livrare: " + ", ".join(
				"%s (%d)" % (p, n) for p, n in sorted(pozitii.items(), key=lambda x: -x[1])))
		r.append("  transportul prins in NIT: " + (_text_livrare(al_nostru.get("livrare")) if al_nostru else
			"(TSID-ul prins nu e in NIT actual)"))
	else:
		r.append("NIT actual: neprimit in %s s (unele fluxuri nu-l trimit pe fiecare transponder)" % rez.get("secunde"))
	# concluzia
	poz = None
	l = al_nostru.get("livrare") if al_nostru else None
	if l and l["fel"] == "satelit":
		poz = l["text_pozitie"]
		r.append("Concluzie: antena e pe %s (descriptorul de livrare al transponderului prins, din NIT)." % poz)
	elif l:
		r.append("Concluzie: transponderul prins e pe %s." % _text_livrare(l))
	else:
		r.append("Concluzie: pozitia nu se poate spune din flux; raman TSID/ONID si numele serviciilor de mai sus.")
	nepotriviri = []
	if lista["tsid"] is not None and tsid is not None and lista["tsid"] != tsid:
		nepotriviri.append("TSID: lista %s, fluxul %s" % (_hexa(lista["tsid"]), _hexa(tsid)))
	if lista["onid"] is not None and onid is not None and lista["onid"] != onid:
		nepotriviri.append("ONID: lista %s, fluxul %s" % (_hexa(lista["onid"]), _hexa(onid)))
	if poz and lista["text_pozitie"] and lista["text_pozitie"] not in ("cablu", "terestru") and poz != lista["text_pozitie"]:
		nepotriviri.append("pozitia: %s %s, fluxul %s" % ("cerut" if ales else "lista", lista["text_pozitie"], poz))
	if comparatie["diferente"]:
		nepotriviri.extend(_text_comparatie(comparatie))
	if nepotriviri:
		r.append(("NEPOTRIVIRE cu transponderul cerut: " if ales else "NEPOTRIVIRE cu lista de canale: ") +
			"; ".join(nepotriviri))
	if comparatie["stare"] == "neconcludent":
		r.extend(_text_comparatie(comparatie))
	for e in rez.get("erori") or []:
		r.append("(eroare: %s)" % e)
	return "\n".join(r)


def citesteText(param, sursa=None, termen=TERMEN_S, ceas=None):
	"""Pe firul sesiunii, asteapta semnalul acordarii; interfata ramane libera."""
	acord = param.get("acord") if param else None
	try:
		if acord is not None:
			if not acord.gata.wait(ACORD_S + 1):
				return 1, _("Tunerul nu s-a acordat la timp pe transponderul cerut.")
			if acord.oprit.is_set() or param.get("eroare"):
				return 1, param.get("eroare") or _("Citirea fluxului a fost anulată.")
		return _citesteText(param, sursa, termen, ceas)
	finally:
		if acord is not None:
			acord.oprit.set()


def _citesteText(param, sursa=None, termen=TERMEN_S, ceas=None):
	"""Operatia "flux" cu parametrii serviciului (HdsAnalizaFlux.parametri) sau ai tunerului liber acordat pe
	transponderul cerut (ia_tuner_liber: "ales", "demux", "litera", "tp"). -> (cod, text)."""
	if not param or not (param.get("ref") or param.get("ales")):
		return 1, "(niciun canal deschis: receptorul e in standby sau nu reda nimic)"
	if param.get("demux") is None:
		return 1, ("(canalul deschis nu vine de pe tuner (televiziune prin internet, fisier) sau demuxul nu se stie: "
			"fluxul nu se poate citi)")
	if sursa is None:
		try:
			sursa = SursaDemux(param["demux"])
		except Exception as e:
			return 1, "(demuxul %s nu se poate deschide: %s)" % (param.get("demux"), _eroare(e))
	acord = param.get("acord")
	rez = citeste(sursa, termen=termen, ceas=ceas, anulat=acord.oprit.is_set if acord is not None else None,
		acordat=bool(param.get("ales")))
	if acord is not None and acord.oprit.is_set():
		return 1, param.get("eroare") or _("Citirea fluxului a fost anulată.")
	cod = 0 if (rez.get("pat") or rez.get("sdt") or rez.get("nit")) else 1
	return cod, text(rez, param)
