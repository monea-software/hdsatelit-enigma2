# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMotorTuner.py - tunerul care are motorul: care e, cine il mai foloseste, luarea si darea lui inapoi, acordul.
#
# Il folosesc comenzile motorului (Components/HdsMotorComenzi.py) si tinerea minte a pozitiei
# (Components/HdsMotorPozitie.py). La import nu se atinge nimic din enigma: `enigma`, `nimmanager`,
# `NavigationInstance` se iau numai in functii, ca probele de pe PC sa poata pune obiecte false.
#
# De unde vine fiecare lucru (lib/dvb si lib/python ale noastre):
#   - tunerele cu motor       config.Nims (NimManager.py:977-1001; mod simplu „positioner" sau LNB avansat „1_2")
#   - tunerele legate         configMode satposdepends / loopthrough / equal cu connectedTo (NimManager.py:165-180)
#   - luarea tunerului,       Components/HdsGasireSemnal.py (LuareTuner, transpondere, acordeaza): un singur modul
#     transponderele, acordul de acord pentru Gasire semnal si pentru motor
#   - starea si semnalul      frontend.getFrontendStatus(dict) (frontend.cpp:1355-1400)
#   - programul               NavigationInstance (Navigation.py:53, :83, :103, :111)
import os
import sys
import time
import json
import hashlib
import tempfile
import threading

# peste cat timp o citire a semnalului e socotita prea lunga pentru bucla principala; atunci citirile stau 5 s, apoi se
# reiau. Inainte se opreau pentru tot restul sesiunii (proba MOT0612A pe .110, hi3716: dupa o citire lunga omul care isi
# cauta satelitul ramanea fara semnal)
CITIRE_SEMNAL_MAX_S = 0.05
PAUZA_CITIRE_LENTA_S = 5
FISIER_LACAT_PROBA = "/etc/enigma2/hds-fara-motor"


def acum():
	"""ceasul pentru durate (secunde). Probele de pe PC il inlocuiesc cu unul pe care il misca ele."""
	return time.monotonic()


def acumPerete():
	"""ora adevarata (secunde de la 1970), pentru cronometrele de inregistrare"""
	return time.time()


def jurnal(text):
	"""un rand scurt in jurnalul enigma2, numai la schimbari (niciodata pe fiecare bataie de ceas)"""
	print("[HdsMotor] %s" % text)


def cronometru(functie):
	"""un eTimer legat de o functie, pe ambele feluri de legare din imagini (callback sau timeout.connect)"""
	from enigma import eTimer
	t = eTimer()
	try:
		t.callback.append(functie)
	except AttributeError:
		t.legatura_hds = t.timeout.connect(functie)
	return t


def controlSec():
	try:
		from enigma import eDVBSatelliteEquipmentControl
		return eDVBSatelliteEquipmentControl.getInstance()
	except Exception:
		return None


# urma comenzilor de motor (lib/dvb/hdsurmamotor.cpp, /home/root/logs/hds-motor.log): cat ramane valabila cererea
# anuntata nucleului; comenzile pleaca dupa tonul oprit si 13 V (cel mult 500 ms) sau dupa secventa nucleului
CERERE_MOTOR_MS = 8000


def anuntaCererea(text):
	"""Spune nucleului cine cere urmatoarele comenzi de motor ("ecran: motor pas", "web: gasire semnal"): randul din
	urma motorului le arata la "cerere", valabil CERERE_MOTOR_MS. True daca nucleul a primit-o; pe o imagine fara urma
	sau pe PC nu face nimic."""
	sec = controlSec()
	anunta = getattr(sec, "hdsMotorCerere", None) if sec is not None else None
	if anunta is None:
		return False
	try:
		anunta(str(text)[:90], CERERE_MOTOR_MS)
		return True
	except Exception:
		return False


def lacatProba():
	"""cu /etc/enigma2/hds-fara-motor se pot trimite numai oprirea si pornirea limitelor (proba pe receptor)"""
	return os.path.exists(FISIER_LACAT_PROBA)


# ------------------------------------------------------------------ tunerele

def _nimmanager():
	from Components.NimManager import nimmanager
	return nimmanager


def _nims():
	from Components.config import config
	return config.Nims


def numeTuner(slot):
	"""„A", „B"... (asa scrie pe spatele receptorului)"""
	return chr(ord("A") + int(slot))


def tunereSatelit():
	"""sloturile care pot primi satelit si nu sunt oprite in Setari tuner"""
	sloturi = []
	try:
		nm = _nimmanager()
		nims = _nims()
		for nim in nm.nim_slots:
			try:
				if nim.isCompatible("DVB-S") and nims[nim.slot].configMode.value != "nothing":
					sloturi.append(nim.slot)
			except Exception:
				continue
	except Exception:
		return []
	return sloturi


def areMotor(slot):
	"""True numai daca tunerul chiar trimite comenzi de motor: mod simplu cu „positioner" (USALS), sau un LNB avansat
	cu DiSEqC 1.2. getRotorSatListForNim (NimManager.py:989-993) spune „cu motor" si pentru un LNB 3601-3604 fara 1.2,
	deci aici se verifica si modul LNB-ului (revizia m5g.6)."""
	try:
		nim = _nims()[slot]
		mod = nim.configMode.value
		if mod == "simple":
			return nim.diseqcMode.value == "positioner"
		if mod != "advanced":
			return False
		for sat in list(nim.advanced.sat.values()):
			try:
				numar = int(sat.lnb.value)
				if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2":
					return True
			except Exception:
				continue
	except Exception:
		return False
	return False


def tunereCuMotor():
	"""[(slot, „A")] pentru tunerele de satelit care au motor"""
	return [(slot, numeTuner(slot)) for slot in tunereSatelit() if areMotor(slot)]


def tunereLegate(slot):
	"""sloturile care folosesc aceeasi antena prin tunerul cu motor (satposdepends, loopthrough, equal)"""
	legate = []
	try:
		nm = _nimmanager()
		nims = _nims()
		for nim in nm.nim_slots:
			if nim.slot == slot:
				continue
			try:
				c = nims[nim.slot]
				if c.configMode.value in ("satposdepends", "loopthrough", "equal") and int(c.connectedTo.value) == int(slot):
					legate.append(nim.slot)
			except Exception:
				continue
	except Exception:
		return []
	return legate


def sateliti(slot):
	"""[(orbital 0..3599, nume)] pentru tunerul cu motor, in ordinea din satellites.xml"""
	try:
		return [(int(x[0]), x[1]) for x in _nimmanager().getRotorSatListForNim(slot)]
	except Exception:
		return []


def primitDeNucleu(slot, orbital):
	"""True cand nucleul are satelitul `orbital` pe tunerul `slot`, deci un acord pe el poate pune tensiunea si DiSEqC.
	Din d45ed988b NimManager.SecConfigure nu da nucleului satelitii USALS sub orizont din locul antenei (hdsSubOrizont),
	iar cu locul nestabilit niciun satelit USALS (hdsFaraLoc); aceeasi regula o are refuzul lui "Mergi la satelit"
	(refuzFaraLoc, HdsLocul.refuzUsals). Pozitiile memorate fara USALS raman ale nucleului."""
	try:
		sub = _nimmanager().sec.hdsSubOrizontSloturi.get(slot, ())
	except Exception:
		sub = ()
	if int(orbital) in sub:
		return False
	return refuzFaraLoc(slot, int(orbital)) is None


def satelitiPrimiti(slot):
	"""sateliti(slot) fara cei pe care nucleul nu ii are (primitDeNucleu): referinta comenzilor motorului si lista
	"Mergi la satelit" (televizor si web). Desenul rotirii foloseste mai departe lista intreaga (cei sub orizont stau sub
	linia orizontului)."""
	return [(o, n) for o, n in sateliti(slot) if primitDeNucleu(slot, o)]


def numeSatelit(orbital):
	try:
		nume = _nimmanager().getSatName(orbital)
	except Exception:
		return ""
	return nume if nume and nume != "N/A" else ""


def pozitieLegata(slot, pozitie):
	"""orbitalul satelitului pe care setarile avansate il leaga de pozitia memorata N (fara USALS), altfel -1"""
	try:
		nim = _nims()[slot]
		if nim.configMode.value != "advanced":
			return -1
		for orbital, sat in list(nim.advanced.sat.items()):
			try:
				numar = int(sat.lnb.value)
				if not numar or int(orbital) >= 3600 or sat.usals.value:
					continue
				if nim.advanced.lnb[numar].diseqcMode.value == "1_2" and int(sat.rotorposition.value) == int(pozitie):
					return int(orbital)
			except Exception:
				continue
	except Exception:
		return -1
	return -1


def _locStabilit():
	"""locul antenei (Components/HdsLocul.py): fara el copiile din Setari tuner nu inseamna nimic (implicitul neutru)"""
	try:
		from Components import HdsLocul
		return HdsLocul.stabilit()
	except Exception:
		return False


def refuzFaraLoc(slot, orbital=None):
	"""textul refuzului unei miscari USALS cu locul nestabilit (Mergi la satelit), altfel None"""
	try:
		from Components import HdsLocul
		return HdsLocul.refuzUsals(slot, orbital)
	except Exception as e:
		jurnal("locul antenei nu se poate citi: %r" % (e,))
		return None


def coordonateUsals(slot):
	"""(„45,300 N", „23,270 E") din Setari tuner, in limba meniului (Components/HdsGrade.py), ca ecranul sa spuna cu ce
	lucreaza USALS; None daca nu se stiu sau daca locul antenei nu e stabilit (atunci nucleul nu primeste nicio miscare
	USALS)"""
	if not _locStabilit():
		return None
	try:
		nim = _nims()[slot]
		if nim.configMode.value == "simple":
			sursa = nim
		else:
			sursa = None
			for sat in list(nim.advanced.sat.values()):
				numar = int(sat.lnb.value)
				if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2":
					sursa = nim.advanced.lnb[numar]
					break
			if sursa is None:
				return None
		try:
			from Components import HdsGrade
		except ImportError:  # pe PC, in teste, Components e chiar dosarul modulului
			import HdsGrade
		lat = float(sursa.latitude.float)
		lon = float(sursa.longitude.float)
		if sursa.latitudeOrientation.value != "north":
			lat = -lat
		if sursa.longitudeOrientation.value != "east":
			lon = -lon
		return HdsGrade.latitudine(lat, 3), HdsGrade.longitudine(lon, 3)
	except Exception:
		return None


def coordonateUsalsNumere(slot):
	"""(latitudine, longitudine) in grade, nord si est pozitive, din aceleasi setari ca coordonateUsals, adica cele cu
	care nucleul calculeaza comanda 6E (sec.cpp:505-514); None daca nu se stiu. Nicio valoare inventata aici: unghiul
	real de rotire (Components/HdsMotorViteza.py) se calculeaza numai din ce e scris in Setari tuner. Cu locul antenei
	nestabilit: None."""
	if not _locStabilit():
		return None
	try:
		nim = _nims()[slot]
		if nim.configMode.value == "simple":
			sursa = nim
		else:
			sursa = None
			for sat in list(nim.advanced.sat.values()):
				numar = int(sat.lnb.value)
				if numar and nim.advanced.lnb[numar].diseqcMode.value == "1_2":
					sursa = nim.advanced.lnb[numar]
					break
			if sursa is None:
				return None
		lat = float(sursa.latitude.float)
		lon = float(sursa.longitude.float)
		if sursa.latitudeOrientation.value != "north":
			lat = -lat
		if sursa.longitudeOrientation.value != "east":
			lon = -lon
		return lat, lon
	except Exception:
		return None


# ------------------------------------------------------------------ cine mai foloseste antena

def _navigatie():
	try:
		import NavigationInstance
		return NavigationInstance.instance
	except Exception:
		return None


def inregistrarePeAntena(slot):
	"""True daca o inregistrare foloseste tunerul cu motor sau unul legat de el. Daca tunerul unei inregistrari nu se
	poate citi, raspunsul e True (partea sigura: nu miscam antena sub o inregistrare)."""
	nav = _navigatie()
	if nav is None:
		return False
	try:
		inregistrari = nav.getRecordings() or []
	except Exception:
		return False
	folosite = set([slot] + tunereLegate(slot))
	for rec in inregistrari:
		try:
			date = rec.frontendInfo().getFrontendData()
			numar = date.get("tuner_number", -1) if date else -1
		except Exception:
			numar = -1
		if numar < 0 or numar in folosite:
			return True
	return False


def secundePanaLaInregistrare():
	"""Cate secunde mai sunt pana PORNESTE urmatoarea inregistrare sau urmatorul cronometru de schimbare a canalului;
	None daca nu e nimic programat. Inceputul inregistrarii vine din HdsGasireSemnal.urmatoarea_inregistrare (numai
	cronometrele in asteptare sau pregatite): getNextRecordingTime() intoarce -1 fara cronometre si SFARSITUL unei
	inregistrari care merge (RecordTimer.py:700-707), care ar opri degeaba motorul. Cronometrele de schimbare a
	canalului (getNextZapTime, RecordTimer.py:692-698) iau si ele tunerul, deci se numara (revizia m5c)."""
	nav = _navigatie()
	if nav is None:
		return None
	cele = []
	try:
		inceput = _gasire().urmatoarea_inregistrare()
		if inceput is not None and inceput > 0:
			cele.append(inceput)
	except Exception as e:
		jurnal("inregistrarile programate nu se pot citi: %r" % (e,))
	try:
		zap = nav.RecordTimer.getNextZapTime()
		if zap is not None and zap > 0:
			cele.append(zap)
	except Exception:
		pass
	if not cele:
		return None
	return min(cele) - acumPerete()


def motivIndisponibil():
	"""textul care spune de ce nu se pot da comenzi, sau None"""
	if not tunereSatelit():
		return _("Receptorul nu are niciun tuner de satelit, deci motorul nu se poate comanda de aici.")
	if not tunereCuMotor():
		return _("Niciun tuner nu e setat cu motor. Motorul se alege în Setări tuner (DiSEqC 1.2 sau USALS).")
	return None


# ------------------------------------------------------------------ transponderele (din modulul comun)

def _gasire():
	"""Components/HdsGasireSemnal: luarea tunerului, transponderele si acordul sunt scrise o singura data acolo
	(un singur modul de acord); se importa aici, in functie, ca la import sa nu se incarce nimic"""
	from Components import HdsGasireSemnal
	return HdsGasireSemnal


def _s2(slot):
	try:
		return bool(_nimmanager().nim_slots[slot].isCompatible("DVB-S2"))
	except Exception:
		return False


class _ListaTp(list):
	"""Transponderele unui satelit; `prinse` = cate dintre primele au prins semnal pe acest receptor."""
	prinse = 0


def _prinseDeAici(orbital):
	"""(tsid, onid) ale transponderelor satelitului care au prins semnal pe acest receptor (istoricul semnalului);
	multime goala cand istoricul nu stie nimic."""
	try:
		from Components import HdsIstoricSemnal as I
		gasite = set()
		for cheie, _valoare in I.istoric().transpondere_pe_pozitie(orbital):
			_ns, tsid, onid = (int(x, 16) for x in cheie.split(":"))
			gasite.add((tsid, onid))
		return gasite
	except Exception as e:
		jurnal("istoricul semnalului pentru %s nu se poate citi: %r" % (orbital, e))
		return set()


def transpondereBune(orbital, slot=None):
	"""transponderele satelitului pe care nucleul le primeste (aceeasi filtrare ca la scanare si la Gasire semnal);
	cele care au prins semnal pe acest receptor stau primele (lista are `prinse` = cate sunt)"""
	try:
		lista, _sarite = _gasire().transpondere(orbital, s2=_s2(slot) if slot is not None else True)
	except Exception as e:
		jurnal("transponderele pentru %s nu se pot citi: %r" % (orbital, e))
		return []
	prinse = _prinseDeAici(orbital)
	cu_semnal = [e["tp"] for e in lista if (e.get("tsid", -1), e.get("onid", -1)) in prinse]
	celelalte = [e["tp"] for e in lista if (e.get("tsid", -1), e.get("onid", -1)) not in prinse]
	rez = _ListaTp(cu_semnal + celelalte)
	rez.prinse = len(cu_semnal)
	return rez


# Referintele locale sunt numai candidati la acord, niciodata dovada pozitiei antenei.
REFERINTE_DISC_MAX = 256
REFERINTE_SAT_MAX = 64
REFERINTE_VARSTA_S = 90 * 86400
BAZA_MAX_OCTETI = 16 * 1024 * 1024
BAZA_MAX_TP = 16384


def transponderReferinta(tp, orbital, slot=None):
	"""Copie stricta a parametrilor acceptati de acord; None pentru date straine/incompatibile."""
	try:
		campuri = ("frequency", "symbol_rate", "polarisation", "fec", "inversion", "orbital_position",
			"system", "modulation", "rolloff", "pilot")
		if not isinstance(tp, dict) or any(type(tp.get(k)) is not int for k in campuri):
			return None
		d = {k: tp[k] for k in campuri}
		if not 0 <= orbital < 3600 or d["orbital_position"] != orbital:
			return None
		if not 0 < d["frequency"] <= 100000000 or not 0 < d["symbol_rate"] <= 100000000:
			return None
		if d["inversion"] not in (0, 1, 2) or d["rolloff"] not in (0, 1, 2) or d["pilot"] not in (0, 1, 2):
			return None
		for k in ("is_id", "pls_mode", "pls_code"):
			if k in tp:
				if type(tp[k]) is not int:
					return None
				d[k] = tp[k]
		if not -1 <= d.get("is_id", -1) <= 255 or d.get("pls_mode", 1) not in (0, 1, 2) or not 0 <= d.get("pls_code", 0) <= 262143:
			return None
		r = _gasire()._reguli()
		if r.motiv_refuz(d):
			return None
		if slot is not None:
			if d["system"] != 0 and not _s2(slot):
				return None
			if r.cere_tuner_multistream(d) and not _gasire()._poate_flux(_nimmanager(), slot):
				return None
			from Components import HdsLimiteTuner
			minim, maxim = HdsLimiteTuner.limite_sr(slot, orbital)
			if (minim is not None and d["symbol_rate"] < minim) or (maxim is not None and d["symbol_rate"] > maxim):
				return None
		return d
	except Exception:
		return None


def amprentaReferinte(slot):
	"""Setarile curente ale tunerului/LNB-urilor, fara citire de disc si fara a le salva in fisier."""
	def valori(c):
		if hasattr(c, "dict"):
			return {str(k): valori(v) for k, v in c.dict().items()}
		return c.value
	try:
		text = json.dumps([valori(_nims()[slot]), _s2(slot)], sort_keys=True, default=str)
		return hashlib.sha256(text.encode("utf-8")).hexdigest()
	except Exception:
		return ""


def _citesteLimitat(cale, limita):
	with open(cale, "r", encoding="utf-8", errors="replace") as f:
		text = f.read(limita + 1)
	if len(text) > limita:
		raise ValueError("fisier prea mare")
	return text


def _bazaReferinte(director):
	"""Formatul Dreambox lamedb /3/ si /4/ (lib/dvb/hdsmultistream.h), numai pe worker.
	Buchetele dau prioritate transponderului unui serviciu existent; o referinta lipsa nu inventeaza parametri.
	"""
	text = _citesteLimitat(os.path.join(director, "lamedb"), BAZA_MAX_OCTETI)
	randuri = text.splitlines()
	if not randuri or randuri[0].strip() not in ("eDVB services /3/", "eDVB services /4/"):
		return {}
	v3 = "/3/" in randuri[0]
	transpondere, servicii, preferate = {}, set(), set()
	sectiune, cheie, i = "", None, 1
	while i < len(randuri):
		s = randuri[i].strip()
		i += 1
		if s in ("transponders", "services", "end"):
			sectiune, cheie = s, None
			continue
		try:
			if sectiune == "transponders":
				if s == "/":
					cheie = None
				elif s.startswith("s ") and cheie is not None:
					a = [int(x) for x in s[2:].split(":")]
					if len(a) < 6 or len(a) > 16:
						continue
					if v3:
						a.insert(6, 0)
					orb = a[4] + 3600 if a[4] < 0 else a[4]
					if not 0 <= orb < 3600 or cheie[0] >> 16 != orb:
						continue
					tp = dict(zip(("frequency", "symbol_rate", "polarisation", "fec", "orbital_position", "inversion"), a[:6]))
					tp["orbital_position"] = orb
					for j, k, implicit in ((7,"system",0),(8,"modulation",1),(9,"rolloff",0),(10,"pilot",2)):
						tp[k] = a[j] if len(a) > j else implicit
					if len(a) >= 14:
						tp.update(is_id=a[11], pls_code=a[12], pls_mode=a[13])
					# T2-MI nu dovedeste satelitul prin simplul lock al purtatoarei.
					if len(a) > 14 and a[14] >= 0:
						continue
					if len(transpondere) < BAZA_MAX_TP:
						transpondere[cheie] = tp
				else:
					v = tuple(int(x,16) for x in s.split(":"))
					cheie = v if len(v) == 3 else None
			elif sectiune == "services":
				a = s.split(":")
				if len(a) >= 5:
					servicii.add(tuple(int(x,16) for x in a[:4]))
					i += 2  # numele si furnizorul nu sunt referinte
		except (ValueError, IndexError):
			cheie = None
	# Limite comune tuturor buchetelor, inclusiv listele IPTV mari.
	buget = 4 * 1024 * 1024
	nr_fisiere = 0
	for nume in sorted(os.listdir(director)):
		if not (nume.startswith("userbouquet.") and nume.endswith((".tv", ".radio"))):
			continue
		if buget <= 0 or nr_fisiere >= 128:
			break
		nr_fisiere += 1
		limita = min(buget, 1024*1024)
		buget -= limita
		try:
			text_b = _citesteLimitat(os.path.join(director,nume), limita)
			buget += limita - len(text_b)
			for s in text_b.splitlines():
				if not s.startswith("#SERVICE "):
					continue
				a = s[9:].strip().split(":")
				if len(a) < 11 or a[0] != "1" or int(a[1],16) != 0 or any(a[10:]):
					continue
				v = tuple(int(a[j],16) for j in (3,6,4,5))
				if v in servicii:
					preferate.add(v[1:])
		except (OSError, ValueError):
			continue
	rez = {}
	for key, tp in sorted(transpondere.items(), key=lambda e: e[0] not in preferate):
		lista = rez.setdefault(tp["orbital_position"], [])
		if len(lista) < 512:
			lista.append(tp)
	return rez


class ReferinteLocale(object):
	"""Un singur worker pentru baza locala si fisierul separat al referintelor cu lock.
	GUI citeste fotografii inlocuite atomic; workerul nu atinge enigma, config sau obiectele pozitiei.
	"""
	def __init__(self, director):
		self.director = director
		self.cale = os.path.join(director, "hds-motor-referinte.json")
		self.baza, self.invatate = {}, []
		self.ocupat, self.citit = False, False
		self.pregatire = True
		self.pornita_la = acum()
		self._lacat = threading.Lock()
		self._de_scris = []
		self._urmatoarea = 0
		self._stampilat = None
		self.cere(force=True)

	def cere(self, force=False, referinta=None):
		with self._lacat:
			if referinta is not None:
				self._de_scris.append(referinta)
				self._de_scris = self._de_scris[-REFERINTE_DISC_MAX:]
			if self.ocupat or (not force and referinta is None and acum() < self._urmatoarea):
				return
			self.ocupat = True
			self.pregatire = True
			self.pornita_la = acum()
			self._urmatoarea = acum() + 30
		threading.Thread(target=self._lucreaza, name="hds-motor-referinte", daemon=True).start()

	def _curate(self, randuri):
		acum_s, alese, numere, sateliti = acumPerete(), [], {}, set()
		for r in randuri[:REFERINTE_DISC_MAX * 2]:
			try:
				slot, sat, ora, semn, tp = (r[k] for k in ("slot","sat","ora","amprenta","tp"))
				if type(slot) is not int or not 0 <= slot < 32 or type(sat) is not int or not 0 <= sat < 3600:
					continue
				if type(ora) not in (int,float) or not 0 <= acum_s - ora <= REFERINTE_VARSTA_S:
					continue
				if not isinstance(semn,str) or len(semn) != 64 or any(c not in "0123456789abcdef" for c in semn):
					continue
				if not isinstance(tp,dict) or len(tp) > 13 or any(type(v) is not int for v in tp.values()):
					continue
				k = slot,sat
				if numere.get(k,0) >= 4 or (sat not in sateliti and len(sateliti) >= REFERINTE_SAT_MAX):
					continue
				if any(x["slot"] == slot and x["sat"] == sat and x["tp"] == tp for x in alese):
					continue
				numere[k] = numere.get(k,0)+1
				sateliti.add(sat)
				alese.append(dict(slot=slot,sat=sat,ora=ora,amprenta=semn,tp=dict(tp)))
				if len(alese) >= REFERINTE_DISC_MAX:
					break
			except (KeyError,TypeError,ValueError):
				continue
		return alese

	def _scrie(self, randuri):
		fd, nou = tempfile.mkstemp(prefix=".hds-motor-ref-", suffix=".nou", dir=self.director)
		try:
			with os.fdopen(fd,"w",encoding="utf-8") as f:
				json.dump({"versiune":1,"referinte":randuri},f,sort_keys=True)
				f.flush()
				os.fsync(f.fileno())
			os.replace(nou,self.cale)
		finally:
			if os.path.exists(nou):
				os.unlink(nou)

	def _stampila(self):
		cai = ["lamedb"] + sorted(n for n in os.listdir(self.director) if n.startswith("userbouquet.") and n.endswith((".tv",".radio")))[:128]
		stampila = []
		for nume in cai:
			try:
				s = os.stat(os.path.join(self.director,nume))
				stampila.append((nume,s.st_mtime_ns,s.st_size,s.st_ino))
			except OSError:
				stampila.append((nume,None))
		return stampila

	def _lucreaza(self):
		try:
			if not self.citit:
				try:
					d = json.loads(_citesteLimitat(self.cale,256*1024))
					if d.get("versiune") == 1 and isinstance(d.get("referinte"),list):
						self.invatate = self._curate(d["referinte"])
				except (OSError,ValueError,TypeError,AttributeError):
					pass
			try:
				stampila = self._stampila()
				if stampila != self._stampilat:
					baza = _bazaReferinte(self.director)
					if stampila == self._stampila():
						self.baza = baza
						self._stampilat = stampila
					else:
						self._urmatoarea = 0  # schimbare in timpul citirii: reluare la bataia urmatoare
			except (OSError,ValueError):
				self.baza = {}
			self.citit = True
			self.pregatire = False
			while True:
				with self._lacat:
					randuri, self._de_scris = self._de_scris, []
					if not randuri:
						self.ocupat = False
						return
				self.invatate = self._curate(list(reversed(randuri)) + self.invatate)
				self._scrie(self.invatate)
		except Exception as e:
			jurnal("referintele motorului nu pot fi pastrate: %r" % (e,))
			self.pregatire = False
			with self._lacat:
				self.ocupat = False


def alegeTransponder(bune):
	"""transponderul de referinta: intai unul care a prins semnal pe acest receptor (daca istoricul stie), apoi unul
	DVB-S cu rata mare (prinde cel mai usor), altfel primul"""
	if not bune:
		return None
	candidati = list(bune)[:getattr(bune, "prinse", 0)] or bune
	for tp in candidati:
		if tp.get("system") == 0 and tp.get("symbol_rate", 0) >= 20000000:
			return tp
	return candidati[0]


def transponderText(tp):
	"""„11362 H 22000 DVB-S 3/4" (acelasi text ca in Gasire semnal)"""
	if not tp:
		return ""
	try:
		return _gasire().text_transponder(tp)
	except Exception:
		return ""


def programPeTuner(slot):
	"""(transponder, are_semnal) pentru programul care merge acum, citit inainte de oprirea lui, daca e pe tunerul
	`slot`; altfel (None, False). Traducerea cheilor din getTransponderData(True) („polarization", „fec_inner",
	frontend.cpp:1065-1077; revizia m5a) o face HdsGasireSemnal.transponder_din_serviciu."""
	nav = _navigatie()
	try:
		serviciu = nav and nav.getCurrentService()
		info = serviciu and serviciu.frontendInfo()
		if not info:
			return None, False
		date = info.getFrontendData() or {}
		if date.get("tuner_number", -1) != slot:
			return None, False
		tp = _gasire().transponder_din_serviciu(serviciu, [o for o, _n in sateliti(slot)])
		if tp is None:
			return None, False
		return tp, bool(_stareServiciu(info).get("tuner_locked"))
	except Exception as e:
		jurnal("programul curent nu se poate citi: %r" % (e,))
		return None, False


def _stareServiciu(info):
	"""getFrontendStatus al serviciului nu are argument si intoarce dictionarul (iservice.h:452); imaginile vechi
	cer un dictionar de umplut"""
	try:
		stare = info.getFrontendStatus()
	except TypeError:
		stare = {}
		info.getFrontendStatus(stare)
	return stare or {}


def programulCurentPeSlot(slot):
	"""(pe_slot, are_semnal) pentru programul care merge acum; folosit de HdsMotorPozitie"""
	nav = _navigatie()
	try:
		serviciu = nav and nav.getCurrentService()
		info = serviciu and serviciu.frontendInfo()
		if not info:
			return False, False
		date = info.getFrontendData() or {}
		if date.get("tuner_number", -1) != slot:
			return False, False
		return True, bool(_stareServiciu(info).get("tuner_locked"))
	except Exception:
		return False, False


def sesiuneInfoBar():
	"""sesiunea in care sta PiP-ul (revizia m5g.1); din web nu avem alta"""
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance and InfoBar.instance.session
	except Exception:
		return None


def ecranStandby():
	try:
		from Screens import Standby
		return Standby.inStandby
	except Exception:
		return None


def programCurent():
	"""referinta programului care merge acum, sau None cand nu merge nimic. Arunca daca nu se poate citi (cine intreaba
	alege atunci partea sigura: nu porneste nimic peste)."""
	nav = _navigatie()
	if nav is None:
		raise RuntimeError("fara NavigationInstance")
	return nav.getCurrentlyPlayingServiceReference()


def pornesteProgramul(ref):
	nav = _navigatie()
	if nav is None:
		return False
	nav.playService(ref)
	return True


def tunerLaAltcineva():
	"""True cat tunerul unic e tinut de cineva prin coordonatorul HdsComun (Gasire semnal, DAB+, T2-MI): acelasi obiect
	din sys.modules pe care il folosesc ei (coordonator.py, obtine(); HdsGasireSemnal._coordonator)"""
	m = sys.modules.get("hdsatelit_hds_coordonator")
	coord = getattr(m, "coordonator", None) if m is not None else None
	return coord is not None and getattr(coord, "detinator", None) is not None


# ------------------------------------------------------------------ tunerul luat

def _acordFaraMotor(frontend, tp):
	"""acordul pe frontendul unui canal brut FARA comanda de motor: nucleul pune comutatoarele, tensiunea si tonul, dar
	nu trimite comanda de motor (setDVBS(parm, True), sec.cpp:497-498); aceleasi campuri (HdsGasireSemnal.copie_tp: cele
	10 ale nucleului si fluxul unui transponder multistream) si aceeasi conversie (ScanerSatelit.in_parametri) ca
	HdsGasireSemnal.acordeaza. Intoarce codul nucleului (0 = pornit); arunca
	la o greseala."""
	from enigma import eDVBFrontendParametersSatellite, eDVBFrontendParameters
	from Screens.ScanerSatelit import in_parametri
	g = _gasire()
	parm = in_parametri(eDVBFrontendParametersSatellite, g.copie_tp(tp))
	fp = eDVBFrontendParameters()
	fp.setDVBS(parm, True)
	cod = frontend.tune(fp)
	return 0 if cod is None else int(cod)


def acordFaraMotor(frontend, tp):
	"""acordul fara comanda de motor (verificarea readucerii pe alt transponder al aceluiasi satelit,
	Components/HdsMotorPozitie.py): codul nucleului, -1 la o greseala (nu arunca)"""
	if frontend is None or not tp:
		return -1
	try:
		return _acordFaraMotor(frontend, tp)
	except Exception as e:
		jurnal("acordul fara motor a dat eroare: %r" % (e,))
		return -1


class TunerMotor(object):
	"""Tunerul cu motor, luat prin HdsGasireSemnal.LuareTuner (alocarea cu reincercari, coordonatorul extensiilor,
	oprirea programului numai daca alocarea e refuzata, PiP-ul, punerea programului la loc, cu zapul facut intre timp
	castigator). Aici se adauga numai ce ii trebuie motorului: acordul fara comanda de motor, starea acordului,
	semnalul si predarea programului catre ecranul Standby."""

	def __init__(self, slot, la_cedare):
		self.slot = slot
		self.frontend = None
		self._cerere = 0
		def cedat(motiv):
			self._cerere += 1
			cerere = self._cerere
			try:
				# Cedarea opreste sincron motorul prin frontendul imprumutat, apoi lasa si acest alias.
				if la_cedare is not None:
					la_cedare(motiv)
			finally:
				if cerere == self._cerere:
					self.frontend = None
		self.luare = _gasire().LuareTuner("Rotirea antenei", la_cedare=cedat)
		self._citire_lenta = False
		self._ultimul_semnal = None

	def ia(self, la_gata):
		"""la_gata(True, "") cu frontendul luat, sau la_gata(False, "ocupat" | "inregistrare"); poate veni pe loc"""
		self._cerere += 1
		cerere = self._cerere
		def gata(ok, motiv):
			if cerere != self._cerere:
				return
			if ok:
				self.frontend = self.luare.frontend
				self._citire_lenta = False
			la_gata(ok, motiv)
		self.luare.ia(self.slot, gata, sesiuneInfoBar())

	def programOprit(self):
		return bool(self.luare.am_oprit_canalul)

	def tineMinteProgramul(self, ref):
		"""programul oprit la o cedare de dinainte (HdsMotorComenzi, G3) trece pe luarea de acum: LuareTuner il pune la
		loc la eliberare ca pe orice program oprit de ea (pune_canalul_la_loc), cu zapul facut intre timp castigator.
		Numai daca luarea nu a oprit deja ea un program (acela ramane)."""
		l = self.luare
		if ref is not None and not l.am_oprit_canalul:
			l.am_oprit_canalul, l.oldref = True, ref

	def acorda(self, tp, fara_motor):
		"""Acordul cu motorul (fara_motor=False) e HdsGasireSemnal.acordeaza. Varianta fara comanda de motor
		(nucleul pune comutatoarele, tensiunea si tonul, dar nu trimite comanda de motor, sec.cpp:497-498) nu exista
		acolo; se face aici cu aceleasi campuri (copie_tp) si aceeasi conversie (ScanerSatelit.in_parametri),
		schimband numai setDVBS(parm, True). Intoarce True daca nucleul a primit acordul: pe drumul bun tune() pune
		starea TUNING pe loc (frontend.cpp:2529-2533); pe eroare intoarce un cod si starea ramane cea de dinainte."""
		if self.frontend is None or not tp:
			return False
		# ultima valoare a semnalului e a acordului de dinainte: nu se mai arata in pauza citirii lente
		self._ultimul_semnal = None
		try:
			g = _gasire()
			if not fara_motor:
				cod = g.acordeaza(self.frontend, tp)
			else:
				cod = _acordFaraMotor(self.frontend, tp)
		except Exception as e:
			jurnal("acordul pe tunerul %s a dat eroare: %r" % (numeTuner(self.slot), e))
			return False
		if cod != 0:
			jurnal("nucleul a refuzat acordul pe tunerul %s (cod %d)" % (numeTuner(self.slot), cod))
			return False
		return self.stareAcord() == "TUNING"

	def stareAcord(self):
		"""IDLE / TUNING / FAILED / LOCKED / LOSTLOCK, sau „" daca nu se poate citi"""
		if self.frontend is None:
			return ""
		try:
			d = {}
			self.frontend.getFrontendStatus(d)
			return d.get("tuner_state", "")
		except Exception:
			return ""

	def semnal(self):
		"""{"prins": bool, "calitate": procent sau None, "citit": bool}. „Prins" = blocat si iesit din TUNING (pana
		la SET_FRONTEND, FE_READ_STATUS poate arata inca blocarea de dinainte; aflat de firul Gasire semnal). Calitatea
		vine pe scara 0..65535 si se scaleaza (revizia m5b) cu HdsGasireSemnal.la_suta. O citire mai lunga de 50 ms
		pune citirile pe pauza (PAUZA_CITIRE_LENTA_S; bucla principala nu are voie sa stea)."""
		gol = {"prins": False, "calitate": None, "citit": False}
		if self.frontend is None:
			return gol
		# _citire_lenta: False sau ora pana la care citirile stau, dupa o citire lunga. In pauza: ultima valoare a
		# aceluiasi acord fara miscare intre timp (acorda() si pornirea unei miscari o sterg), altfel „pauza”: randul
		# semnalului ramane gol cateva secunde, nu arata o valoare veche si nici „nu se poate citi”
		if self._citire_lenta and acum() < self._citire_lenta:
			ultimul = getattr(self, "_ultimul_semnal", None)
			return dict(ultimul) if ultimul else dict(gol, pauza=True)
		inceput = acum()
		try:
			d = {}
			self.frontend.getFrontendStatus(d)
		except Exception:
			return gol
		if acum() - inceput > CITIRE_SEMNAL_MAX_S:
			self._citire_lenta = acum() + PAUZA_CITIRE_LENTA_S
			jurnal("citirea semnalului a tinut peste 50 ms pe tunerul %s; urmatoarea peste %d s" % (numeTuner(self.slot), PAUZA_CITIRE_LENTA_S))
		if "tuner_locked" not in d:
			return {"prins": False, "calitate": None, "citit": False}
		prins = bool(d.get("tuner_locked")) and d.get("tuner_state") != "TUNING"
		try:
			calitate = _gasire().la_suta(d.get("tuner_signal_quality"))
		except Exception:
			calitate = None
		try:
			putere = _gasire().la_suta(d.get("tuner_signal_power"))
		except Exception:
			putere = None
		# SNR in dB (frontend.cpp: sutimi de dB; 0 sau 0x12345678 = nu se stie), numai cu semnal: pe ecranul motorului
		# omul vede calitatea, SNR-ul si puterea (AGC) pe acelasi rand (cererea AS535, 06.12.2026)
		rez = {"prins": prins, "calitate": calitate if prins else None, "putere": putere, "citit": True}
		try:
			v = int(d.get("tuner_signal_quality_db"))
			if prins and 0 < v < 0x12345:
				rez["snr_db"] = v / 100.0
		except (TypeError, ValueError):
			pass
		self._ultimul_semnal = rez
		return rez

	def semnalProaspat(self):
		"""(semnal, secunde): o citire noua, fara pauza citirii lente a afisajului, cu aceleasi chei ca semnal(). O
		foloseste numai reglajul fin automat (Components/HdsMotorReglajFin.py), care isi rareste singur citirile dupa cat
		tine una; `secunde` = cat a tinut. semnal() ramane intreg (proba PRM2 il ruleaza singur)."""
		gol = {"prins": False, "calitate": None, "citit": False}
		if self.frontend is None:
			return gol, 0.0
		inceput = acum()
		try:
			d = {}
			self.frontend.getFrontendStatus(d)
		except Exception:
			return gol, acum() - inceput
		durata = acum() - inceput
		if "tuner_locked" not in d:
			return gol, durata
		prins = bool(d.get("tuner_locked")) and d.get("tuner_state") != "TUNING"
		try:
			calitate = _gasire().la_suta(d.get("tuner_signal_quality"))
		except Exception:
			calitate = None
		rez = {"prins": prins, "calitate": calitate if prins else None, "citit": True}
		try:
			v = int(d.get("tuner_signal_quality_db"))
			if prins and 0 < v < 0x12345:
				rez["snr_db"] = v / 100.0
		except (TypeError, ValueError):
			pass
		return rez, durata

	def elibereaza(self, reda_canalul=True, la_standby=False):
		"""Tunerul dat inapoi (nucleul inchide frontendul dupa 3 s, dvb.h:41-47). Cat e deschis ecranul Standby programul
		nu porneste: il primeste ecranul Standby, care il porneste la trezire (Standby.py:71-74).

		`la_standby` fara ecran Standby inseamna ca omul a trezit deja receptorul inainte sa se termine oprirea
		motorului (a doua apasare pe POWER, sub ~1,6 s cat asteapta oprirea dubla): Standby.py:81-84 pune inStandby
		INAINTE de standbyCounter += 1, deci cand lantul a pornit ecranul exista. La inchidere el a pornit
		prev_running_service, care era None (programul il oprisem noi, Standby.py:53-56), deci nu a pornit nimic:
		programul il pune aici LuareTuner, ca la o iesire obisnuita."""
		l = self.luare
		self._cerere += 1
		# Aliasul motorului se lasa inainte de orice callback sau reluare a programului.
		self.frontend = None
		standby = ecranStandby()
		if reda_canalul and standby is not None:
			if l.am_oprit_canalul and standby is not None:
				nav = _navigatie()
				try:
					curent = nav.getCurrentlyPlayingServiceReference()
					if curent is None:
						curent = getattr(nav, "originalPlayingServiceReference", None)
				except Exception:
					curent = None
				ref = curent if curent is not None else getattr(standby, "prev_running_service", None)
				if ref is None:
					ref = l.oldref
				if ref is not None:
					standby.prev_running_service = ref
			l.am_oprit_canalul, l.oldref = False, None
			l.elibereaza(reda_canalul=False)
		else:
			l.elibereaza(reda_canalul=reda_canalul)
