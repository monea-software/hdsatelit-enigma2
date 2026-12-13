# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsGasireSemnal.py - logica pentru „Găsire semnal”: tunerele, sateliții, transponderele, luarea tunerului,
# oprirea și punerea la loc a canalului, acordul (DVB-S și DVB-S2; din GST7 și DVB-T/T2 și DVB-C), așteptarea
# motorului, citirea semnalului, verdictul și textele. Ecranul de pe televizor (Screens/Satfinder.py) și pagina web citesc același dicționar
# (Masurare.stare()), ca să nu existe două adevăruri.
#
# Acordul se face într-un singur loc: LuareTuner și acordeaza() de
# aici le folosește și ecranul motorului, nu se scriu a doua oară.
#
# Ce primește nucleul nu se hotărăște aici: regulile (motiv_refuz, listele de FEC, modulații, roll-off,
# transpondere_satelit, in_parametri) sunt scrise o singură dată în Screens/ScanerSatelit.py și se iau de acolo,
# leneș (funcția _reguli), fără să se încarce vreun ecran.
#
# Bucla principală nu stă niciodată: totul merge pe eTimer (alocarea cu reîncercare la 150 ms, citirea la 250 ms,
# paza la 5 s, canalul datorat după o cedare la 1 s). Nicio așteptare, niciun sleep, niciun fir.
#
# Pozițiile rămân brute peste tot (0..3599; 5,0° vest = 3550). Nucleul face singur USALS din ele; o traducere în
# -50 ar trimite antena spre 5,0° EST (sec.cpp: SatLon = abs(orbital_position) / 10).

import os
import sys
import time

from Components.HdsMotorStare import stareMotor, secundeText
from Components import HdsSemnalDetalii as SignalDetails

# ---------------------------------------------------------------- constante
# Câmpurile structurii eDVBFrontendParametersSatellite (lib/dvb/frontendparms.h). Numai ele ajung la nucleu.
CAMPURI_NUCLEU = ("frequency", "symbol_rate", "polarisation", "fec", "inversion", "orbital_position",
	"system", "modulation", "rolloff", "pilot")
# Fluxul unui transponder multistream DVB-S2 (aceeasi structura; lib/dvb/hdsmultistream.h): fluxul (ISI), secventa PLS si
# codul ei. Merg la nucleu numai cand transponderul le cere (ScanerSatelit.are_multistream); un transponder obisnuit
# ramane cu cele 10 campuri de mai sus, ca pana acum. Valorile implicite sunt ale structurii: fara filtru, Gold 0.
CAMPURI_FLUX = ("is_id", "pls_mode", "pls_code")
CAMPURI_T2MI = ("t2mi_plp_id", "t2mi_pid")
FLUX_IMPLICIT = {"is_id": -1, "pls_mode": 1, "pls_code": 0}

SISTEM_DVB_S, SISTEM_DVB_S2 = 0, 1

PAS_CITIRE_MS = 250           # citirea frontendului
PAS_ALOCARE_MS = 150          # reîncercarea alocării după oprirea canalului
ALOCARE_MAXIM_S = 3.0         # fluxul 8001 dă drumul tunerului abia când bucla prelucrează închiderea
PAS_PAZA_MS = 5000            # înregistrările programate și pagina web
WEB_FARA_CERERE_S = 30        # pagina web închisă: măsurarea se oprește singură
PAS_DATORIE_MS = 1000         # canalul oprit de măsurare și rămas fără stăpân după o cedare: pornește când tunerul e liber
INREGISTRARE_OPRIRE_S = 90    # măsurarea dă tunerul înapoi cu 90 s înainte de începutul unei înregistrări
INREGISTRARE_ANUNT_S = 600    # sub 10 minute se spune de dinainte
PRINDERI_LA_RAND = 2          # „Semnal prins” = blocat la 2 citiri la rând, cu motorul oprit
MARJA_PRINDERE_S = 3          # peste timpul de prindere al nucleului (calcLockTimeout)
VARF_S = 10                   # vârful calității, pentru aliniere
TOLERANTA_FRECVENTA_KHZ = 2000
DETALII_MAXIM = 2             # câte mesaje încap sub listă (skin: 1000 x 168, HdsRegular 28)
MESAJ_SCURT_S = 6
# Nivelul cel mai mare pe care il poate da driverul tunerului: GetSignalStrength (hi_tuner.ko) tine procentul facut din
# AGC intre 3 si 98, iar FE_READ_SIGNAL_STRENGTH il da inmultit cu 655 (la_suta(98 * 655) = 97). Scara in dBm a
# tunerului RF lipseste (fisa lui nu e publica), deci 'prea puternic' nu are un prag in dBm: semnul e nivelul tinut la
# acest plafon cel putin VARF_S secunde, cu tunerul care nu prinde transponderul sau l-a pierdut. Cu semnalul prins nu
# se spune nimic: si calitatea e taiata la 98, iar un prag sub care ar fi rea nu e masurat.
NIVEL_PLAFON = 98 * 655

# Ideal Es/N0, normal FECFRAME: ETSI EN 302 307-1 V1.4.1, table 13.
# Selected parameters and measured MODCOD use the same DVB-S2 reference table.
SNR_REFERINTA = SignalDetails.IDEAL


def referinta_db(tp):
	"""Ideal reference for an explicit DVB-S2 modulation and FEC; never inferred from SNR or Auto."""
	if not tp or tp.get("system") != 1 or fel_tp(tp) != FEL_SATELIT:
		return None
	return SNR_REFERINTA.get(tp.get("modulation"), {}).get(tp.get("fec", tp.get("fec_inner")))


def text_referinta(tp):
	try:
		from Components.config import config
		activ = config.usage.hds_semnal_referinta.value
	except (ImportError, AttributeError, KeyError):
		activ = False
	db = referinta_db(tp) if activ else None
	return _("DVB-S2 reference Es/N0 (selected parameters): %.2f dB.") % db if db is not None else ""

# TRL6 (dnevnik, forum 683 #3576): lista canalelor de pe transponderul prins, citita din PAT si SDT actual (ETSI EN
# 300 468), fara scanare si fara nicio scriere in lista de canale. Doua filtre de sectiune pe demuxul canalului brut
# (SursaDemux din Components/HdsAnalizaFlux.py, deschise fara blocare); un eTimer la PAS_CANALE_MS ia ce s-a strans,
# cel mult CANALE_CITIRI_PE_PAS citiri pe filtru, fara nicio asteptare (ca restul modulului: niciun fir, niciun sleep).
# Fiecare filtru se inchide cand tabelul lui e intreg; totul se inchide la CANALE_TERMEN_S, la transponder nou, la
# oprire si la cedare.
CANALE_TERMEN_S = 6.0         # SDT actual se repeta cel putin o data la 2 s, PAT de cateva ori pe secunda
PAS_CANALE_MS = 100
CANALE_CITIRI_PE_PAS = 16
PID_PAT, PID_SDT = 0x0000, 0x0011
TID_PAT, TID_SDT = 0x00, 0x42
# service_type din descriptorul 0x48 (EN 300 468, tabelul 87)
TIPURI_TV = (0x01, 0x11, 0x16, 0x19, 0x1F, 0x20)
TIPURI_RADIO = (0x02, 0x0A)

# GSW2 (Eduard 27.11.2026 16:07-16:36):
# - A: transponderul cerut e chiar al programului de acum, pe acelasi tuner: masurarea NU ia tunerul si NU opreste
#   programul; citeste nivelul, calitatea, BER si blocarea din frontendul serviciului care merge (getFrontendStatus pe
#   serviciul curent, ca bara de informatii si pagina „Informatii canal”). Tunerul se ia numai pentru alt transponder.
# - C: blocarea pe satelitul cerut termina asteptarea motorului pe loc (citirea noastra, a programului, sau semnalul
#   programului de acum pe acelasi satelit, cum s-a vazut pe .129 la 16:01: televizorul prinsese in 8 s).
# - D: satelitii in afara cursei motoarelor USALS (unghiul de motor peste UNGHI_MOTOR_MAXIM) sau sub ELEVATIE_MINIMA
#   din locul antenei se marcheaza (Octagon .134, 53,0°V: mergi_la_unghi -82,1 si nicio miscare); din ANT0712A
#   comanda pleaca fara intrebare, iar motivul e un rand sub masurare (Masurare._departe, detalii).
UNGHI_MOTOR_MAXIM = 75.0
ELEVATIE_MINIMA = 5.0
SOSIRE_DUPA_ACORD_S = 3.0     # blocarea citita mai devreme poate fi a transponderului de dinainte (inainte de SET_FRONTEND)
PROGRAM_LIPSA_S = 3.0         # modul A: programul oprit (zap in curs) atata timp inainte ca masurarea lui sa se opreasca
PROGRAM_VERIFICARE_S = 1.0    # modul A: cat de des se verifica daca programul e tot pe transponderul masurat
CANAL_PROGRAM = object()      # modul A: canalele de pe transponder vin de pe demuxul programului
PROGRAM_FARA_SEMNAL_S = 15    # modul A: programul fara semnal atata timp -> masurarea ia tunerul, ca sa poata acorda

# timer.py:9-10 (TimerEntry.StateWaiting, StatePrepared)
TIMER_ASTEPTARE, TIMER_PREGATIT = 0, 1

# Fazele măsurării (stare()["faza"])
FAZE = ("oprita", "fara_tuner", "fara_sateliti", "alocare", "ocupat", "inregistrare", "inregistrare_programata",
	"refuzat", "acord", "motor", "prins", "fara_semnal", "pierdut", "standby")
FAZE_CU_CITIRE = ("acord", "motor", "prins", "fara_semnal", "pierdut")

# Numele valorilor, pentru afișare. FEC Auto se traduce la folosire.
NUME_FEC = {1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10"}
NUME_MODULATIE = {1: "QPSK", 2: "8PSK", 4: "16APSK", 5: "32APSK"}
NUME_ROLLOFF = {0: "0,35", 1: "0,25", 2: "0,20"}

# GST7 (Tolek7, Satedu, 22.11.2026): si tunerele terestre (DVB-T/T2) si de cablu (DVB-C), incorporate sau USB. Lista
# tunerelor ia sistemul pe care e pus acum tunerul: tipul ales in Setari tuner la tunerele cu mai multe tipuri
# (NimManager pune slot.type), iar la tunerul combinat DVB-T2/C ce e legat la el (config.Nims[n].hds_fel).
# Transponderul lor e in unitatile nucleului, facut de Components/HdsListeCabluTerestru.py (tp_terestru: frecventa in
# Hz; tp_cablu: frecventa in kHz, rata in simboluri/s), cu campurile structurilor eDVBFrontendParametersTerrestrial si
# ...Cable. Felul se vede din campuri (fel_tp), deci transponderul de satelit ramane exact cum era, fara nicio cheie
# in plus. Alimentarea de 5 V a antenei terestre o pune nucleul la acord, din Setari tuner (frontend.cpp,
# config.Nims.N.terrestrial_5V); aici numai se spune cum e setata.
FEL_SATELIT, FEL_TERESTRU, FEL_CABLU = "S", "T", "C"
SECUNDE_PRINDERE_TC = 5       # frontend.cpp, calcLockTimeout: 5 s la cablu si la terestru
SR_CABLU_LISTA_GOALA = 6900000  # rata cea mai folosita in Europa, pentru rasterul de cablu fara furnizor
NUME_LATIME = {0: "8 MHz", 1: "7 MHz", 2: "6 MHz", 4: "5 MHz", 5: "1,712 MHz", 6: "10 MHz"}
NUME_QAM_CABLU = {1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256"}


def _reguli():
	"""Regulile nucleului, scrise o singură dată în Screens/ScanerSatelit.py (numai funcțiile fără ecran)."""
	from Screens import ScanerSatelit
	return ScanerSatelit


def _nim():
	from Components.NimManager import nimmanager
	return nimmanager


def _liste():
	"""Listele si regulile de cablu si terestru (frecventele, ce primeste nucleul), scrise o singura data."""
	from Components import HdsListeCabluTerestru
	return HdsListeCabluTerestru


def fel_tp(tp):
	"""S (satelit), T (terestru) sau C (cablu), dupa campurile transponderului."""
	if tp and "bandwidth" in tp:
		return FEL_TERESTRU
	if tp and "fec_inner" in tp:
		return FEL_CABLU
	return FEL_SATELIT


def campuri_tp(tp):
	"""Campurile structurii din nucleu pentru felul transponderului (la satelit si fluxul, care poate lipsi)."""
	fel = fel_tp(tp)
	if fel == FEL_TERESTRU:
		return _liste().CAMPURI_TERESTRU + _liste().CAMPURI_DVBT2
	if fel == FEL_CABLU:
		return _liste().CAMPURI_CABLU
	return CAMPURI_NUCLEU + CAMPURI_FLUX + CAMPURI_T2MI


def _intreg(v, implicit):
	try:
		return int(v)
	except (TypeError, ValueError):
		return implicit


def flux_tp(tp):
	"""{"is_id", "pls_mode", "pls_code"} cand transponderul cere un flux sau o secventa PLS, altfel {} (transponder
	obisnuit, fara nimic in plus pentru nucleu). Ce lipseste ia valoarea implicita a structurii."""
	if not tp or not any(tp.get(k) is not None for k in CAMPURI_FLUX):
		return {}
	ms = dict((k, _intreg(tp.get(k), FLUX_IMPLICIT[k])) for k in CAMPURI_FLUX)
	return ms if _reguli().are_multistream(ms) else {}


def cheie_flux(tp):
	"""Fluxul ca pereche comparabila: (ISI sau -1, (secventa, cod) sau None la secventa implicita). Fluxul 0 cu
	secventa implicita (coada ":0:0:1" a listelor facute pe alte imagini) e acelasi transponder cu cel fara flux, ca in
	nucleu la alegerea tunerului (hdsmultistream.h, cereTunerMultistream)."""
	ms = flux_tp(tp)
	if not ms or not _reguli().cere_tuner_multistream(ms):
		return (-1, None)
	isi = ms["is_id"] if 0 <= ms["is_id"] <= 255 else -1
	pls = None if _reguli()._pls_implicit(ms["pls_mode"], ms["pls_code"]) else (ms["pls_mode"], ms["pls_code"])
	return (isi, pls)


def t2mi_tp(tp):
	"""PID si PLP distincte de ISI/PLS. PLP 0 este activ; -1 opreste decapsularea."""
	if not tp or not any(tp.get(k) is not None for k in CAMPURI_T2MI):
		return {}
	return {"t2mi_plp_id": _intreg(tp.get("t2mi_plp_id"), -1),
		"t2mi_pid": _intreg(tp.get("t2mi_pid"), 4096)}


def cheie_t2mi(tp):
	t = t2mi_tp(tp)
	return (t["t2mi_plp_id"], t["t2mi_pid"]) if t.get("t2mi_plp_id", -1) >= 0 else None


def suporta_t2mi(slot):
	"""Acord nativ pe frontendul DVB ales, nu pe numarul slotului. Finderul nu porneste releul."""
	try:
		s = next(s for s in _nim().nim_slots if s.slot == slot)
		fe = s.frontend_id
		from enigma import eDVBFrontendParametersSatellite
		return (s.isCompatible("DVB-S2") and fe is not None and int(fe) >= 0
			and hasattr(eDVBFrontendParametersSatellite(), "t2mi_plp_id")
			and os.path.exists("/proc/stb/frontend/%d/t2mi" % int(fe)))
	except (AttributeError, TypeError, ValueError, StopIteration):
		return False


def refuz_t2mi(tp, slot=None):
	"""Aceeasi plaja manuala ca in scaner. Fara PLP activ nu se cere suport nativ."""
	t = t2mi_tp(tp)
	plp = t.get("t2mi_plp_id", -1)
	if plp == -1:
		return ""
	if tp.get("system") != SISTEM_DVB_S2 or not 0 <= plp <= 255 or not 32 <= t["t2mi_pid"] <= 8190:
		return _("T2-MI cere DVB-S2, un PLP între 0 și 255 și un PID între 32 și 8190.")
	if slot is not None and not suporta_t2mi(slot):
		return _("Tunerul ales nu are decapsulare T2-MI nativă. Alege un tuner cu suport T2-MI.")
	return ""


def copie_tp(tp):
	"""Numai campurile nucleului. La satelit toate cele 10 trebuie sa fie (ca pana acum), iar fluxul se adauga numai
	cand transponderul il cere (flux_tp); PID/PLP explicite se pastreaza inclusiv cu PLP=-1.
	La terestru system si plp_id pot lipsi (None = nestiut)."""
	if fel_tp(tp) == FEL_SATELIT:
		rez = dict((k, tp[k]) for k in CAMPURI_NUCLEU)
		rez.update(flux_tp(tp))
		rez.update(t2mi_tp(tp))
		return rez
	return dict((k, tp.get(k)) for k in campuri_tp(tp))


def _nav():
	import NavigationInstance
	return NavigationInstance.instance


def _coordonator():
	"""Coordonatorul DAB+ / DVB-T2 din satelit, dacă e încărcat: Hds/DabT2/coordonator.py ține obiectul în
	sys.modules sub acest nume. Fără el, None."""
	m = sys.modules.get("hdsatelit_hds_coordonator")
	return getattr(m, "coordonator", None) if m is not None else None


def _ecran_standby():
	"""Ecranul Standby deschis acum, sau None. Screens.Standby e încărcat de la pornire (mytest.py), deci nu se
	importă aici: se ia din module."""
	modul = sys.modules.get("Screens.Standby")
	return getattr(modul, "inStandby", None) if modul is not None else None


# ---------------------------------------------------------------- liste pentru ecran și web
def polarizari():
	return [(0, _("Orizontală")), (1, _("Verticală")), (2, _("Circulară stânga")), (3, _("Circulară dreapta"))]


def sisteme(s2=True):
	return [(SISTEM_DVB_S, "DVB-S"), (SISTEM_DVB_S2, "DVB-S2")] if s2 else [(SISTEM_DVB_S, "DVB-S")]


def fec_dvbs():
	"""FEC-urile DVB-S: cele primite de nucleu (FEC_DVBS), fără „Niciuna” (15), care nu descrie un transponder."""
	return [(f, _("Auto") if f == 0 else NUME_FEC[f]) for f in _reguli().FEC_DVBS if f in NUME_FEC or f == 0]


def fec_dvbs2():
	"""FEC-urile DVB-S2: exact FEC_DVBS2 (fără Auto: nucleul refuză DVB-S2 cu FEC Auto, frontend.cpp prepare_sat)."""
	return [(f, NUME_FEC[f]) for f in _reguli().FEC_DVBS2]


def modulatii_dvbs2():
	return [(m, NUME_MODULATIE[m]) for m in _reguli().MOD_DVBS2]


def rolloffuri():
	return [(r, NUME_ROLLOFF[r]) for r in _reguli().ROLLOFF_VALIDE]


def piloti():
	return [(2, _("Auto")), (0, _("Oprit")), (1, _("Pornit"))]


# ---------------------------------------------------------------- texte mici
def text_pozitie(poz):
	"""192 -> „19,2°E”; 3550 -> „5,0°V”, scrisă ca în scaner (Screens/ScanerSatelit.py, text_pozitie), ca aceeași
	poziție să nu apară în două feluri. Numai pentru afișare, nucleul primește poziția brută."""
	return _reguli().text_pozitie(poz)


def text_transponder(tp):
	"""„11766 V 27500 DVB-S2 8PSK 3/4” sau „10758 V 22000 DVB-S 3/4” (cifre și prescurtări)."""
	if fel_tp(tp) != FEL_SATELIT:
		return text_tc(tp)
	pol = "HVLR"[tp["polarisation"]] if 0 <= tp["polarisation"] <= 3 else "?"
	fec = _("Auto") if tp["fec"] == 0 else NUME_FEC.get(tp["fec"], str(tp["fec"]))
	if tp["system"] == SISTEM_DVB_S2:
		text = "%d %s %d DVB-S2 %s %s" % (tp["frequency"] // 1000, pol, tp["symbol_rate"] // 1000,
			NUME_MODULATIE.get(tp["modulation"], "?"), fec)
		# fluxurile aceleiasi purtatoare se deosebesc in lista: „flux 4”, „PLS Root 8” (ScanerSatelit.text_multistream)
		ms = flux_tp(tp)
		if ms:
			text += " " + _reguli().text_multistream(ms)
		if cheie_t2mi(tp) is not None:
			text += " " + _("T2-MI PLP %d, PID %d.") % cheie_t2mi(tp)
		return text
	return "%d %s %d DVB-S %s" % (tp["frequency"] // 1000, pol, tp["symbol_rate"] // 1000, fec)


def text_tc(tp):
	"""Terestru: „474 MHz, canalul 21, 8 MHz, DVB-T2” (fara sistem stiut: „DVB-T2/T”); cablu: „346 MHz, 6900 kSymb/s,
	QAM256”."""
	L = _liste()
	if fel_tp(tp) == FEL_TERESTRU:
		parti = ["%s MHz" % L.mhz(tp.get("frequency", 0))]
		canal = L.canal_din_frecventa(tp.get("frequency", 0))
		if canal is not None:
			parti.append(_("canalul %d") % canal)
		parti.append(NUME_LATIME.get(tp.get("bandwidth"), _("lățime Auto")))
		sistem = tp.get("system")
		parti.append({L.SISTEM_DVBT: "DVB-T", L.SISTEM_DVBT2: "DVB-T2"}.get(sistem, "DVB-T2/T"))
		return ", ".join(parti)
	return "%s MHz, %d kSymb/s, %s" % (L.mhz(tp.get("frequency", 0) * 1000), tp.get("symbol_rate", 0) // 1000,
		NUME_QAM_CABLU.get(tp.get("modulation"), _("modulație Auto")))


def latimi():
	"""Latimile de banda terestre pe care le primeste nucleul (ca scanerul terestru: 8, 7, 6 MHz si Auto)."""
	return [(0, "8 MHz"), (1, "7 MHz"), (2, "6 MHz"), (3, _("Auto"))]


def sisteme_terestre():
	return [(1, "DVB-T2"), (0, "DVB-T")]


def modulatii_cablu():
	return [(0, _("Auto"))] + sorted(NUME_QAM_CABLU.items())


def timp_prindere_s(tp):
	"""Cât așteaptă nucleul prinderea, după rata de simbol (lib/dvb/frontend.cpp, calcLockTimeout)."""
	if fel_tp(tp) != FEL_SATELIT:
		return SECUNDE_PRINDERE_TC
	sr = tp.get("symbol_rate", 0) if tp else 0
	if sr > 20000000:
		return 5
	if sr > 10000000:
		return 10
	return 20


def interval_incercare_s(tp):
	return timp_prindere_s(tp) + MARJA_PRINDERE_S


def plafon_din(din, nivel, acum):
	"""De cand sta nivelul la plafonul driverului (NIVEL_PLAFON), pe ceasul monoton; None cand nivelul e sub el sau nu
	se stie."""
	try:
		if nivel is None or int(nivel) < NIVEL_PLAFON:
			return None
	except (TypeError, ValueError):
		return None
	return acum if din is None else din


def intrare_prea_puternica(faza, din, acum):
	"""Semnalul care intra poate fi prea puternic (sau o interferenta): tunerul nu prinde transponderul sau l-a
	pierdut, iar nivelul sta la plafonul driverului de cel putin VARF_S secunde."""
	return faza in ("fara_semnal", "pierdut") and din is not None and acum - din >= VARF_S


def la_suta(valoare):
	"""0..65535 -> 0..100 (ca FrontendInfo), None rămâne None."""
	if valoare is None:
		return None
	try:
		return max(0, min(100, int(valoare) * 100 // 65536))
	except (TypeError, ValueError):
		return None


def _text_sarite(n):
	"""Câte transpondere ale satelitului lipsesc din listă, cu forma românească: singularul cu litere, pluralul fără
	"de" ("20 transpondere")."""
	if n == 1:
		return _("Un transponder al satelitului nu apare aici, fiindcă imaginea nu îl poate acorda încă.")
	return _("%d transpondere ale satelitului nu apar aici, fiindcă imaginea nu le poate acorda încă.") % n


# ---------------------------------------------------------------- tunere, sateliți, transpondere
def _loc_antena(slot):
	"""(latitudine, longitudine) ale antenei cu motor în modul simplu (config.Nims, nord și est pozitive), sau
	None. În modul avansat coordonatele sunt pe LNB și nu le folosim aici. Cu locul antenei nestabilit
	(Components/HdsLocul.py) tot None: orizontul nu se ghicește după copia neutră."""
	try:
		from Components import HdsLocul
		if not HdsLocul.stabilit():
			return None
	except Exception:
		return None
	try:
		from Components.config import config
		n = config.Nims[slot]
		if n.configMode.value != "simple" or n.diseqcMode.value != "positioner":
			return None
		lat, lon = float(n.latitude.float), float(n.longitude.float)
		if n.latitudeOrientation.value == "south":
			lat = -lat
		if n.longitudeOrientation.value == "west":
			lon = -lon
		return lat, lon
	except (AttributeError, IndexError, KeyError, TypeError, ValueError):
		return None


def _sub_orizont(poz, loc):
	if loc is None:
		return False
	from Components.DishMath import elevation, orbitalToDegrees
	return elevation(orbitalToDegrees(poz), loc[0], loc[1]) < 0


def unghi_si_elevatie(poz, loc):
	"""(unghiul motorului USALS in grade, est pozitiv; elevatia in grade) pentru pozitia orbitala bruta, din locul
	antenei; (None, None) fara loc. Unghiul e cel pe care il trimite nucleul (DishMath.motorAngle, ca sec.cpp); sub
	orizont unghiul nu se calculeaza (None)."""
	if loc is None:
		return None, None
	from Components.DishMath import elevation, motorAngle, orbitalToDegrees
	grade = orbitalToDegrees(poz)
	try:
		el = elevation(grade, loc[0], loc[1])
	except (ValueError, ZeroDivisionError):
		return None, None
	if el < 0:
		return None, el
	try:
		return motorAngle(grade, loc[0], loc[1]), el
	except (ValueError, ZeroDivisionError):
		return None, el


def N_(text):
	"""textul marcat pentru traducere (xgettext), tradus abia la afisare cu _()"""
	return text


# EXIT (televizor) sau "Oprește" (web) cu antena in drum si fara canal de pus la loc: iesirea merge direct (ANT0712A),
# iar randul acesta spune ce se intampla cu antena (pana atunci era intrebarea "Ieși?" / "Oprești măsurarea?")
TEXT_OPRITA_DIN_DRUM = N_("Antena s-a oprit din drum; merge unde trebuie la următorul canal de satelit.")


def motiv_departe(poz, loc):
	"""De ce satelitul e departe pentru motor: "sub_orizont", "jos" (sub ELEVATIE_MINIMA), "cursa" (unghiul de motor peste
	UNGHI_MOTOR_MAXIM) sau "" (in regula, ori locul antenei nu se stie). Din ANT0712A comanda pleaca oricum; motivul ramane
	un rand de informatie (text_departe)."""
	unghi, el = unghi_si_elevatie(poz, loc)
	if el is None:
		return ""
	if el < 0:
		return "sub_orizont"
	if unghi is not None and abs(unghi) > UNGHI_MOTOR_MAXIM:
		return "cursa"
	if el < ELEVATIE_MINIMA:
		return "jos"
	return ""


def _grade_text(x):
	return ("%.1f" % x).replace(".", ",") + "°"


def text_departe(sat):
	"""Randul de informatie pentru un satelit departat (sat: un element din tunere()["sateliti"]), sau "". Pana la
	ANT0712A era intrebarea dinaintea comenzii, cu acelasi text urmat de intrebare; cererea: "Pe receptor nu
	mișcă nicio antenă fără un «Da». Mișcă ce vrei", deci comanda pleaca direct, iar motivul se spune sub masurare."""
	motiv = sat.get("departe") or ""
	nume = _reguli().nume_satelit(sat["poz"], sat["nume"])
	if motiv == "cursa":
		return _("%s cere motorului unghiul %s, dincolo de cursa obișnuită a motoarelor (cel mult aproximativ %d°): de "
			"obicei motorul nu se mișcă deloc spre el.") % (nume, _grade_text(sat.get("unghi") or 0), int(UNGHI_MOTOR_MAXIM))
	if motiv == "jos":
		return _("%s stă la numai %s deasupra orizontului din locul antenei: semnalul ajunge greu, iar motorul merge până "
			"aproape de capăt.") % (nume, _grade_text(sat.get("elevatie") or 0))
	if motiv == "sub_orizont":
		return _("%s e sub orizont în locul antenei, deci nu se poate recepționa.") % nume
	return ""


def departe_tp(slot, tp):
	"""(motivul, randul de informatie) pentru satelitul transponderului `tp` pe tunerul cu motor `slot` (ANT0712A: in
	locul intrebarii), sau ("", "") cand satelitul e bun, locul antenei nu se stie sau tp nu e de satelit. Nu arunca."""
	try:
		if tp is None or fel_tp(tp) != FEL_SATELIT:
			return "", ""
		loc = _loc_antena(slot)
		if loc is None:
			return "", ""
		poz = int(tp["orbital_position"])
		motiv = motiv_departe(poz, loc)
		if not motiv:
			return "", ""
		unghi, el = unghi_si_elevatie(poz, loc)
		nume = ""
		try:
			for x in _nim().getSatListForNim(slot):
				if int(x[0]) == poz:
					nume = x[1]
					break
		except Exception:
			pass
		sat = {"poz": poz, "nume": nume, "departe": motiv, "unghi": round(unghi, 1) if unghi is not None else None,
			"elevatie": round(el, 1) if el is not None else None}
		return motiv, text_departe(sat)
	except Exception:
		return "", ""


def satelit_din(tuner, poz):
	for s in (tuner or {}).get("sateliti") or []:
		if s["poz"] == poz:
			return s
	return None


def tunere():
	"""Tunerele de satelit: [{"slot", "nume", "s2", "motor", "sateliti": [{"poz", "nume", "vizibil", "departe", "unghi",
	"elevatie"}]}], întâi cele cu sateliți configurați. Un tuner nesetat („nothing”) rămâne în listă, fără sateliți, ca
	ecranul să spună că trebuie configurat, nu că nu există. Cu motor, lista are toți sateliții (NimManager.getSatListForNim);
	cei în afara cursei motorului sau prea jos (GSW2, motiv_departe) trec după cei buni, iar cei aflați sub orizontul
	locului la sfârșit, marcați, fiindcă motorul ar merge până la capăt degeaba."""
	nim = _nim()
	rez = []
	for s in nim.nim_slots:
		if not s.isCompatible("DVB-S"):
			fel = _fel_tuner(s)
			if fel is not None:
				rez.append({"slot": s.slot, "nume": s.friendly_full_description, "fel": fel, "s2": False,
					"motor": False, "sateliti": []})
			continue
		motor = bool(nim.getRotorSatListForNim(s.slot))
		loc = _loc_antena(s.slot) if motor else None
		vazuti, departe, nevazuti = [], [], []
		for x in nim.getSatListForNim(s.slot):
			poz = int(x[0])
			motiv = motiv_departe(poz, loc)
			unghi, el = unghi_si_elevatie(poz, loc)
			sat = {"poz": poz, "nume": x[1], "vizibil": motiv != "sub_orizont", "departe": motiv,
				"unghi": round(unghi, 1) if unghi is not None else None, "elevatie": round(el, 1) if el is not None else None}
			(nevazuti if motiv == "sub_orizont" else departe if motiv else vazuti).append(sat)
		rez.append({"slot": s.slot, "nume": s.friendly_full_description, "fel": FEL_SATELIT,
			"s2": s.isCompatible("DVB-S2"), "ms": _poate_flux(nim, s.slot), "t2mi": suporta_t2mi(s.slot), "motor": motor,
			"sateliti": vazuti + departe + nevazuti})
	return sorted(rez, key=lambda t: not t["sateliti"])


def _poate_flux(nim, slot):
	"""Tunerul poate alege fluxul unui transponder multistream (ScanerSatelit.tuner_multistream). Nu arunca."""
	try:
		return bool(_reguli().tuner_multistream(nim, slot))
	except Exception:
		return False


def pozitie_implicita(tuner):
	"""Satelitul de la care pornesc pagina si ecranul cand programul de acum nu e pe un tuner de satelit (IPTV, fisier,
	nimic redat; GSW2 D): pozitia prinsa ultima data cu semnal (HdsMotorPozitie.pozitieConfirmata), apoi
	config.misc.lastrotorposition, apoi primul satelit din cursa motorului. Niciodata unul departat (53,0°V pe .134)."""
	sateliti = (tuner or {}).get("sateliti") or []
	buni = [s["poz"] for s in sateliti if not s.get("departe")]
	candidati = []
	m = sys.modules.get("Components.HdsMotorPozitie")
	f = getattr(m, "pozitieConfirmata", None) if m is not None else None
	if f is not None:
		try:
			candidati.append(int(f(tuner["slot"])))
		except Exception:
			pass
	try:
		from Components.config import config
		candidati.append(int(config.misc.lastrotorposition.value))
	except Exception:
		pass
	for poz in candidati:
		if poz in buni:
			return poz
	if buni:
		return buni[0]
	return sateliti[0]["poz"] if sateliti else None


def _fel_tuner(s):
	"""T, C sau None pentru un tuner care nu e de satelit. isCompatible urmeaza tipul ales acum (NimManager pune
	slot.type dupa Setari tuner); tunerul combinat DVB-T2/C (tipul „DVB-C/T”) e pe ce a spus omul ca e legat la el."""
	t, c = s.isCompatible("DVB-T"), s.isCompatible("DVB-C")
	if t and c:
		try:
			from Components.config import config
			ales = config.Nims[s.slot].hds_fel.value
		except (AttributeError, IndexError, KeyError, TypeError):
			ales = "terestru"
		return FEL_CABLU if ales == "cablu" else FEL_TERESTRU
	if t:
		return FEL_TERESTRU
	if c:
		return FEL_CABLU
	return None


def alimentare_5v(slot):
	"""True / False: alimentarea de 5 V a antenei terestre, cum e in Setari tuner (o pune nucleul la acord); None
	cand tunerul nu are setarea."""
	try:
		from Components.config import config
		return bool(config.Nims[slot].terrestrial_5V.value)
	except (AttributeError, IndexError, KeyError, TypeError):
		return None


def _unic(lista):
	vazute, rez = set(), []
	for tp in lista:
		cheie = tuple(sorted(tp.items()))
		if cheie not in vazute:
			vazute.add(cheie)
			rez.append(tp)
	return rez


def frecvente_tc(slot, fel):
	"""Frecventele de ales pentru un tuner terestru sau de cablu: ([{"tp", "text"}], numele listei).
	Terestru: regiunea aleasa in Setari tuner (terrestrial.xml); fara ea, tabelul canalelor (VHF III 5-12, UHF 21-69,
	sau 21-48 in tarile in care banda 700 MHz e a telefoniei mobile, ca "Toata banda").
	Cablu: furnizorul ales in Setari tuner (cables.xml, cand tipul cautarii e „Furnizor”); altfel prima lista din tara
	receptorului; altfel rasterul de
	8 MHz de la 122 la 858 MHz, cu 6900 kSymb/s si modulatia Auto."""
	L = _liste()
	nim = _nim()
	try:
		from Components.config import config
		n = config.Nims[slot]
		if fel == FEL_TERESTRU:
			nume = nim.terrestrialsList[n.terrestrial.index][0]
		elif n.cable.scan_type.value == "provider":
			# ca NimManager.getTranspondersCable: furnizorul conteaza numai cand e ales la „Tipul cautarii”
			nume = nim.cablesList[n.cable.scan_provider.index][0]
		else:
			nume = ""
	except (AttributeError, IndexError, KeyError, TypeError, ValueError):
		nume = ""
	try:
		toate = L.liste_terestre() if fel == FEL_TERESTRU else L.liste_cablu()
	except Exception as e:
		print("[HdsGasireSemnal] listele de frecvente: %s" % e)
		toate = []
	gasita = next((x for x in toate if nume and x.get("nume") == nume and x.get("transpondere")), None)
	if gasita is None and fel == FEL_CABLU:
		try:
			tara = L.tara_alfa3()
		except Exception:
			tara = None
		gasita = next((x for x in toate if tara and x.get("tara") == tara and x.get("transpondere")), None)
	if gasita is not None:
		lista, nume = list(gasita["transpondere"]), gasita.get("nume", nume)
	elif fel == FEL_TERESTRU:
		# UHF1: fara regiune, acelasi tabel ca "Toata banda" (UHF9): pana la canalul 48 in tarile in care banda
		# 700 MHz e a telefoniei mobile, altfel pana la 69 (tara receptorului, dupa limba meniului)
		tara = L.tara_utilizatorului()
		lista = L.maturare_terestru(True, tara=tara)
		if L.ultimul_canal_uhf(tara) == L.ULTIMUL_CANAL_FARA_700:
			nume = _("canalele terestre (VHF 5-12, UHF 21-48)")
		else:
			nume = _("canalele terestre (VHF 5-12, UHF 21-69)")
	else:
		lista = [L.tp_cablu(f * 1000, SR_CABLU_LISTA_GOALA, L.CAB_MOD_AUTO) for f in L.FRECVENTE_CABLU_MHZ]
		nume = _("frecvențele de cablu 122-858 MHz")
	lista = [copie_tp(tp) for tp in _unic(lista) if fel_tp(tp) == fel]
	return [{"tp": tp, "text": text_transponder(tp)} for tp in lista], nume


def potriveste_tc(tp, lista):
	"""Indicele frecventei din lista care e cea a lui tp (la 1 MHz), sau -1; la cablu si aceeasi rata."""
	if tp is None:
		return -1
	fel = fel_tp(tp)
	unitate = 1000000 if fel == FEL_TERESTRU else 1000
	for i, e in enumerate(lista):
		t = e["tp"]
		if fel_tp(t) != fel or abs(t.get("frequency", 0) - tp.get("frequency", 0)) > unitate:
			continue
		if fel == FEL_CABLU and abs(t.get("symbol_rate", 0) - tp.get("symbol_rate", 0)) > 1000:
			continue
		return i
	return -1


def transponder_din_campuri_tc(valori, fel):
	"""Frecventa scrisa de mana: (tp, "") sau (None, text pentru om). Terestru: frecventa (MHz, cu virgula sau punct),
	latime, sistem (0 DVB-T, 1 DVB-T2), PLP automat. Cablu: frecventa (MHz), sr (kSymb/s), mod."""
	L = _liste()
	hz = L.hz_din_mhz(valori.get("frecventa"))
	if fel == FEL_TERESTRU:
		if not hz:
			return None, _("Introdu frecvența în MHz, de exemplu 474.")
		sistem = _int(valori.get("sistem"))
		latime = _int(valori.get("latime"))
		tp = L.tp_terestru(hz, latime if latime is not None else L.TER_BW_8,
			sistem=sistem if sistem in (0, 1) else L.SISTEM_DVBT2)
		motiv = L.motiv_refuz_terestru(tp)
	else:
		sr = _int(valori.get("sr"))
		if not hz or not sr or sr <= 0:
			return None, _("Introdu frecvența (MHz) și rata de simbol (kSymb/s).")
		mod = _int(valori.get("mod"))
		tp = L.tp_cablu(hz // 1000, sr * 1000, mod if mod is not None else L.CAB_MOD_AUTO)
		motiv = L.motiv_refuz_cablu(tp)
	if motiv:
		return None, _("Frecvență pe care tunerul nu o poate acorda: %s") % motiv
	return copie_tp(tp), ""


def transponder_din_serviciu_tc(serviciu, fel, slot):
	"""Frecventa canalului terestru sau de cablu care merge pe acest tuner, citita inainte de oprirea lui, sau None
	(cheile: frontend.cpp, PutTerrestrialDataToDict / PutCableDataToDict)."""
	if serviciu is None:
		return None
	info = serviciu.frontendInfo()
	if info is None:
		return None
	d = info.getTransponderData(True)
	if not d or d.get("tuner_type") != ("DVB-T" if fel == FEL_TERESTRU else "DVB-C"):
		return None
	try:
		fe = info.getFrontendData() or {}
	except Exception:
		fe = {}
	if fe.get("tuner_number") not in (None, slot):
		return None
	L = _liste()
	if fel == FEL_TERESTRU:
		sistem = d.get("system")
		plp = d.get("plp_id")
		tp = L.tp_terestru(d.get("frequency", 0), d.get("bandwidth", L.TER_BW_AUTO),
			d.get("constellation", L.TER_MOD_AUTO), sistem=sistem if sistem in (0, 1) else None,
			plp=plp if sistem == L.SISTEM_DVBT2 and isinstance(plp, int) and 0 <= plp <= 255 else None)
		if tp["bandwidth"] not in L.TER_BENZI:
			tp["bandwidth"] = L.TER_BW_AUTO
		if tp["modulation"] not in L.TER_MODULATII:
			tp["modulation"] = L.TER_MOD_AUTO
		motiv = L.motiv_refuz_terestru(tp)
	else:
		tp = L.tp_cablu(d.get("frequency", 0), d.get("symbol_rate", 0), d.get("modulation", L.CAB_MOD_AUTO))
		if tp["modulation"] not in L.CAB_MODULATII:
			tp["modulation"] = L.CAB_MOD_AUTO
		motiv = L.motiv_refuz_cablu(tp)
	return None if motiv else copie_tp(tp)


def text_satelit(sat):
	"""Numele satelitului cu poziția scrisă ca în scaner și ca în rândul „Antena:”: „13.0E Hot Bird 13F/13G” din
	satellites.xml devine „13,0°E Hot Bird 13F/13G” (ScanerSatelit.nume_satelit)."""
	nume = _reguli().nume_satelit(sat["poz"], sat["nume"])
	if not sat.get("vizibil", True):
		return "%s (%s)" % (nume, _("sub orizont"))
	if sat.get("departe") == "cursa":
		return "%s (%s)" % (nume, _("în afara cursei motorului"))
	if sat.get("departe") == "jos":
		return "%s (%s)" % (nume, _("prea jos pe cer"))
	return nume


def transpondere(poz, s2=True, multistream=True):
	"""Transponderele satelitului pe care tunerul le poate acorda: ([{"tp", "tsid", "onid"}], câte_sarite).
	„tp” are cele 10 câmpuri ale nucleului și, la un transponder multistream, fluxul (copie_tp); tsid/onid (-1 =
	necunoscut) vin din satellites.xml și stau separat, ca să nu ajungă pe structura nucleului. multistream=False
	(tunerul nu poate alege fluxul): cele care cer un tuner multistream trec la sărite (ScanerSatelit)."""
	r = _reguli()
	lista_xml = _nim().getTransponders(poz) or []
	rez, nr_sarite = [], 0
	for x in lista_xml:
		# Pastreaza legatura cu randul XML, inclusiv cand aceeasi purtatoare are alte PID/PLP si alte ID-uri.
		bune, sarite = r.transpondere_satelit(poz, [x], multistream)
		nr_sarite += len(sarite)
		for tp in bune:
			if len(x) > 16 and x[15] >= 0:
				tp.update(t2mi_plp_id=x[15], t2mi_pid=x[16])
			if (tp["system"] == SISTEM_DVB_S2 and not s2) or refuz_t2mi(tp):
				nr_sarite += 1
				continue
			tsid, onid = (x[10], x[11]) if len(x) > 11 else (-1, -1)
			rez.append({"tp": copie_tp(tp), "tsid": tsid, "onid": onid})
	return rez, nr_sarite


def potriveste(tp, lista):
	"""Indicele transponderului din listă care e același cu tp (aceeași polarizare, frecvența la ±2 MHz, rata la
	±1 %, același flux la multistream), cel mai apropiat, sau -1. lamedb și satellites.xml pot diferi cu câțiva kHz;
	fluxurile aceleiași purtătoare sunt transpondere diferite (alt TSID, alte canale)."""
	gasit, dif_min = -1, None
	flux = cheie_flux(tp)
	for i, e in enumerate(lista):
		t = e["tp"]
		if t["polarisation"] != tp["polarisation"]:
			continue
		if cheie_flux(t) != flux or cheie_t2mi(t) != cheie_t2mi(tp):
			continue
		dif = abs(t["frequency"] - tp["frequency"])
		if dif > TOLERANTA_FRECVENTA_KHZ:
			continue
		if abs(t["symbol_rate"] - tp["symbol_rate"]) > max(1000, t["symbol_rate"] // 100):
			continue
		if dif_min is None or dif < dif_min:
			gasit, dif_min = i, dif
	return gasit


def _int(v):
	try:
		return int(v)
	except (TypeError, ValueError):
		return None


def _flux_din_campuri(multistream, is_id, pls_mod, pls_cod):
	"""Fluxul bătut de mână ({"is_id", "pls_mode", "pls_code"} sau {}, cu textul de eroare): „multistream” pe Da,
	„is_id” gol = numai codul PLS. Aceleași reguli și texte ca la căutarea cu date introduse manual
	(ScanerSatelit.transponder_manual)."""
	r = _reguli()
	if not r._da(multistream):
		return {}, ""
	text_isi = str(is_id if is_id is not None else "").strip()
	isi = _intreg(text_isi, -2) if text_isi else -1
	if not -1 <= isi <= r.ISI_MAX:
		return {}, _("Fluxul (ISI) e un număr între 0 și %d. Lasă-l gol dacă știi numai codul PLS.") % r.ISI_MAX
	mod = _intreg(pls_mod, 1)
	if mod not in (0, 1, 2):
		mod = 1
	cod = _intreg(pls_cod, 0)
	if not 0 <= cod <= r.PLS_COD_MAX:
		return {}, _("Codul PLS e un număr între 0 și %d.") % r.PLS_COD_MAX
	return flux_tp({"is_id": isi, "pls_mode": mod, "pls_code": cod}), ""


def transponder_din_campuri(valori, poz, s2=True, multistream=True):
	"""Transponderul bătut de mână, EXACT cum a fost bătut: (tp, "") sau (None, text pentru om).
	valori: frecventa (MHz), sr (kSymb/s), pol, sistem, fec, mod, rolloff, pilot; la un transponder multistream și
	multistream (Da/Nu), is_id, pls_mod, pls_cod. Nimic nu se înlocuiește din satellites.xml (revizia, punctul 5): ce
	se acordează e ce arată câmpurile."""
	r = _reguli()
	frecventa, sr = _int(valori.get("frecventa")), _int(valori.get("sr"))
	if not frecventa or not sr or frecventa <= 0 or sr <= 0:
		return None, _("Introdu frecvența (MHz) și rata de simbol (kSymb/s) ale transponderului.")
	sistem = _int(valori.get("sistem"))
	if sistem == SISTEM_DVB_S2 and not s2:
		return None, _("Tunerul nu are DVB-S2. Alege un transponder DVB-S.")
	pol, fec = _int(valori.get("pol")), _int(valori.get("fec"))
	tp = {"frequency": frecventa * 1000, "symbol_rate": sr * 1000, "polarisation": pol, "fec": fec,
		"inversion": 2, "orbital_position": _int(poz), "system": sistem, "modulation": 1, "rolloff": 0, "pilot": 2}
	if sistem == SISTEM_DVB_S:
		if fec not in r.FEC_DVBS:
			return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _("FEC pe care nucleul nu îl are")
	elif sistem == SISTEM_DVB_S2:
		tp["modulation"] = _int(valori.get("mod"))
		tp["rolloff"] = _int(valori.get("rolloff"))
		tp["pilot"] = _int(valori.get("pilot"))
		if tp["rolloff"] not in r.ROLLOFF_VALIDE:
			return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _("roll-off pe care nucleul nu îl are")
		if tp["pilot"] not in (0, 1, 2):
			return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _("pilot necunoscut")
	if tp["orbital_position"] is None:
		return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _("satelit necunoscut")
	ms, eroare = _flux_din_campuri(valori.get("multistream"), valori.get("is_id"), valori.get("pls_mod"),
		valori.get("pls_cod"))
	if eroare:
		return None, eroare
	if ms:
		if not multistream and r.cere_tuner_multistream(ms):
			return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % _(
				"multistream, iar tunerul nu poate alege fluxul")
		tp.update(ms)
	if valori.get("t2mi") is not None:
		if r._da(valori.get("t2mi")):
			plp, pid = _int(valori.get("t2mi_plp")), _int(valori.get("t2mi_pid"))
			if (sistem != SISTEM_DVB_S2 or plp is None or pid is None
					or not 0 <= plp <= 255 or not 32 <= pid <= 8190):
				return None, _("T2-MI cere DVB-S2, un PLP între 0 și 255 și un PID între 32 și 8190.")
			tp.update(t2mi_plp_id=plp, t2mi_pid=pid)
		else:
			pid = _intreg(valori.get("t2mi_pid"), 4096)
			# Fara optiune activa, valorile implicite ale structurii pastreaza acordul obisnuit cu zece campuri.
			if pid != 4096:
				tp.update(t2mi_plp_id=-1, t2mi_pid=pid)
	motiv = r.motiv_refuz(tp)
	if motiv:
		return None, _("Transponder pe care imaginea nu îl poate acorda: %s") % motiv
	return tp, ""


def transponder_din_serviciu(serviciu, pozitii):
	"""Transponderul canalului care merge, citit ÎNAINTE de oprirea lui, sau None. Numai un canal de satelit de
	pe unul din sateliții tunerului (cheile: lib/dvb/frontend.cpp, PutSatelliteDataToDict; „polarization” cu z,
	rolloff și pilot numai la DVB-S2)."""
	if serviciu is None:
		return None
	info = serviciu.frontendInfo()
	if info is None:
		return None
	d = info.getTransponderData(True)
	if not d or d.get("tuner_type") != "DVB-S":
		return None
	tp = {"frequency": d.get("frequency", 0), "symbol_rate": d.get("symbol_rate", 0),
		"polarisation": d.get("polarization", -1), "fec": d.get("fec_inner", 0), "inversion": d.get("inversion", 2),
		"orbital_position": d.get("orbital_position"), "system": d.get("system", SISTEM_DVB_S),
		"modulation": d.get("modulation", 1), "rolloff": d.get("rolloff", 0), "pilot": d.get("pilot", 2)}
	if tp["orbital_position"] not in pozitii:
		return None
	if tp["inversion"] not in (0, 1, 2):
		tp["inversion"] = 2
	if tp["system"] == SISTEM_DVB_S:
		tp["rolloff"], tp["pilot"] = 0, 2
	# fluxul canalului (frontend.cpp, PutSatelliteDataToDict: is_id, pls_mode, pls_code), ca acordul sa ia acelasi flux
	tp.update(flux_tp(d))
	if cheie_t2mi(d) is not None:
		tp.update(t2mi_tp(d))
	if _reguli().motiv_refuz(tp):
		return None
	return tp


# ---------------------------------------------------------------- programul de acum (GSW2)
def _date_transponder(serviciu):
	"""getTransponderData(True) al serviciului care merge, sau None (citit inainte de oprirea lui)."""
	try:
		info = serviciu.frontendInfo() if serviciu is not None else None
		return dict(info.getTransponderData(True) or {}) if info is not None else None
	except Exception:
		return None


class _InfoOprit(object):
	"""frontendInfo() pentru programul oprit de masurare: transponderul citit inainte de oprire (sau din lista de
	canale), fara tuner stiut."""

	def __init__(self, date):
		self.date = dict(date or {})

	def getTransponderData(self, original):
		return dict(self.date)

	def getFrontendData(self):
		return {}


class _ServiciuOprit(object):
	def __init__(self, date):
		self._info = _InfoOprit(date)

	def frontendInfo(self):
		return self._info


def _date_din_lista(ref):
	"""Transponderul unui program dupa referinta lui, din lista de canale (cand nu s-a citit inainte de oprire)."""
	try:
		from enigma import eServiceCenter, iServiceInformation
		info = eServiceCenter.getInstance().info(ref)
		return info.getInfoObject(ref, iServiceInformation.sTransponderData) if info is not None else None
	except Exception:
		return None


def program_acum(lista_tunere=None, oprit=None, date_oprit=None):
	"""Programul de acum si transponderul lui: {"slot", "tp", "ref", "merge", "slot_serviciu"} sau None.
	merge=True: programul ruleaza, deci semnalul se citeste din frontendul lui; merge=False: l-a oprit masurarea
	(oprit = referinta lui, date_oprit = transponderul citit inainte de oprire). Tunerul programului (tuner_number)
	se incearca intai, ca pe receptoarele cu mai multe sloturi pe acelasi cablu (FBC)."""
	nav = _nav()
	serviciu = nav.getCurrentService() if nav is not None else None
	ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
	merge = serviciu is not None
	if serviciu is None:
		if oprit is None:
			return None
		date = date_oprit or _date_din_lista(oprit)
		if not date:
			return None
		serviciu, ref = _ServiciuOprit(date), oprit
	slot_serviciu = None
	try:
		slot_serviciu = (serviciu.frontendInfo().getFrontendData() or {}).get("tuner_number")
	except Exception:
		pass
	lista = lista_tunere if lista_tunere is not None else tunere()
	for t in sorted(lista, key=lambda x: x["slot"] != slot_serviciu):
		try:
			if t.get("fel", FEL_SATELIT) != FEL_SATELIT:
				tp = transponder_din_serviciu_tc(serviciu, t["fel"], t["slot"])
			else:
				tp = transponder_din_serviciu(serviciu, [s["poz"] for s in t["sateliti"]])
		except Exception as e:
			print("[HdsGasireSemnal] transponderul programului: %r" % (e,))
			tp = None
		if tp is not None:
			return {"slot": t["slot"], "tp": tp, "ref": ref, "merge": merge, "slot_serviciu": slot_serviciu}
	return None


def acelasi_transponder(a, b):
	"""True cand a si b sunt acelasi transponder (satelit: aceeasi pozitie, polarizare, frecventa la ±2 MHz, rata la
	±1 %; terestru si cablu: potriveste_tc)."""
	if not a or not b or fel_tp(a) != fel_tp(b):
		return False
	if fel_tp(a) == FEL_SATELIT:
		return a.get("orbital_position") == b.get("orbital_position") and potriveste(a, [{"tp": b}]) == 0
	return potriveste_tc(a, [{"tp": b}]) == 0


def stare_program():
	"""getFrontendStatus al programului care merge (dictionarul nucleului, ca la bara de informatii), sau None fara
	program pe tuner. La serviciu functia nu are argument (servicedvb.cpp); forma veche, cu dictionarul de umplut,
	ramane pentru imagini vechi."""
	nav = _nav()
	serviciu = nav.getCurrentService() if nav is not None else None
	info = serviciu.frontendInfo() if serviciu is not None else None
	if info is None:
		return None
	try:
		d = info.getFrontendStatus()
	except TypeError:
		d = {}
		info.getFrontendStatus(d)
	return dict(d or {})


def _program_blocat():
	try:
		return bool((stare_program() or {}).get("tuner_locked"))
	except Exception:
		return False


def demux_program():
	"""Demuxul programului care merge (getStreamingData), pentru canalele de pe transponder in modul A, sau -1."""
	try:
		s = _nav().getCurrentService()
		date = s.stream().getStreamingData() if s is not None and s.stream() is not None else None
		d = (date or {}).get("demux", -1)
		return int(d) if d is not None else -1
	except Exception:
		return -1


def acordeaza(frontend, tp):
	"""Acordul direct pe frontendul unui canal brut, ca Components/TuneTest.py: cele 10 câmpuri ale nucleului și, la
	un transponder multistream, fluxul (ISI, secvența și codul PLS; copie_tp), setDVBS(parm, False) (motorul se mișcă singur prin SEC, ca la orice schimbare de canal), apoi frontend.tune.
	Întoarce codul nucleului: 0 = secvența a pornit; altceva = refuz înainte de orice mișcare (satelit fără
	configurare, frecvența intermediară în afara benzii LNB-ului, DVB-S2 fără FEC real)."""
	if fel_tp(tp) != FEL_SATELIT:
		return acordeaza_tc(frontend, tp)
	from enigma import eDVBFrontendParametersSatellite, eDVBFrontendParameters
	parm = _reguli().in_parametri(eDVBFrontendParametersSatellite, copie_tp(tp))
	fp = eDVBFrontendParameters()
	fp.setDVBS(parm, False)
	cod = frontend.tune(fp)
	return 0 if cod is None else int(cod)


def acordeaza_tc(frontend, tp):
	"""Acordul terestru (setDVBT) sau de cablu (setDVBC) pe canalul brut, cu structura facuta de
	HdsListeCabluTerestru.in_parametri. La terestru tp are mereu sistemul (Masurare il alege cand lista nu il spune);
	PLP-ul fara valoare ramane cel implicit al structurii (No_PLP_Id)."""
	from enigma import eDVBFrontendParameters
	L = _liste()
	t = copie_tp(tp)
	fp = eDVBFrontendParameters()
	if fel_tp(tp) == FEL_TERESTRU:
		from enigma import eDVBFrontendParametersTerrestrial
		if t.get("system") not in (L.SISTEM_DVBT, L.SISTEM_DVBT2):
			t["system"] = L.SISTEM_DVBT2
		if t["system"] != L.SISTEM_DVBT2:
			t["plp_id"] = None
		parm, _nepuse = L.in_parametri(eDVBFrontendParametersTerrestrial, t)
		fp.setDVBT(parm)
	else:
		from enigma import eDVBFrontendParametersCable
		parm, _nepuse = L.in_parametri(eDVBFrontendParametersCable, t)
		fp.setDVBC(parm)
	cod = frontend.tune(fp)
	return 0 if cod is None else int(cod)


# ---------------------------------------------------------------- canalele de pe transponder (TRL6)
class TabelCanale(object):
	"""Sectiunile unui tabel (PAT sau SDT actual) dintr-un transport: aceeasi extensie, aceeasi versiune, current_next
	1; o versiune noua o ia de la capat. intreg() = toate numerele de sectiune pana la last_section_number."""

	def __init__(self, tid):
		self.tid = tid
		self.cheie = None
		self.ultima = None
		self.sectiuni = {}

	def primeste(self, date):
		from Components.HdsAnalizaFlux import antet, sectiune
		s = sectiune(date)
		if s is None or s[0] != self.tid or len(s) < 12 or not s[5] & 1:
			return
		_tid, ext, ver, nr, ultima = antet(s)
		onid = ((s[8] << 8) | s[9]) if self.tid == TID_SDT and len(s) >= 15 else None
		if nr > ultima:
			return
		if (ext, ver, ultima, onid) != self.cheie:
			self.cheie, self.ultima, self.sectiuni = (ext, ver, ultima, onid), ultima, {}
		self.sectiuni[nr] = s

	def intreg(self):
		return self.ultima is not None and all(k in self.sectiuni for k in range(self.ultima + 1))

	def lista(self):
		return [self.sectiuni[k] for k in sorted(self.sectiuni)]


def servicii_sdt(sectiuni):
	"""Sectiunile SDT actual -> {sid: {"nume", "furnizor", "tip", "codat"}}. "codat" e free_CA_mode din bucla
	serviciului (1 = cel putin o componenta e codata)."""
	from Components.HdsAnalizaFlux import descriptori, sectiune, text_dvb
	rez = {}
	for date in sectiuni or []:
		s = sectiune(date)
		if s is None or s[0] != TID_SDT or len(s) < 15:
			continue
		i, sfarsit = 11, len(s) - 4
		for _pas in range(len(s)):
			if i + 5 > sfarsit:
				break
			sid = (s[i] << 8) | s[i + 1]
			n = ((s[i + 3] & 0x0F) << 8) | s[i + 4]
			rec = {"nume": u"", "furnizor": u"", "tip": None, "codat": bool(s[i + 3] & 0x10)}
			for tag, c in descriptori(s, i + 5, min(i + 5 + n, sfarsit)):
				if tag == 0x48 and len(c) >= 2:
					rec["tip"] = c[0]
					np = c[1]
					rec["furnizor"] = text_dvb(c[2:2 + np], 60)
					j = 2 + np
					if j < len(c):
						rec["nume"] = text_dvb(c[j + 1:j + 1 + c[j]], 60)
			rez[sid] = rec
			i += 5 + n
	return rez


def programe_pat(sectiuni):
	"""Sectiunile PAT -> (tsid, [program_number]) fara programul 0 (NIT); (None, []) fara PAT."""
	from Components.HdsAnalizaFlux import citeste_pat
	tsid, programe = None, set()
	for date in sectiuni or []:
		d = citeste_pat(date)
		if d is None:
			continue
		tsid = d["tsid"]
		programe.update(d["programe"])
	return tsid, sorted(programe)


def fel_serviciu(tip):
	if tip in TIPURI_TV:
		return "tv"
	if tip in TIPURI_RADIO:
		return "radio"
	return "date" if tip is not None else ""


def lista_canale(programe, servicii, are_sdt):
	"""Randurile listei: serviciile din PAT (ce chiar se emite) si cele din SDT actual, o data fiecare. Cu SDT, dupa
	nume (fara nume la coada); fara SDT numai numerele din PAT, codarea necunoscuta (None)."""
	rez = []
	for sid in sorted(set(programe or []) | set(servicii or {})):
		s = (servicii or {}).get(sid) or {}
		rez.append({"sid": sid, "nume": s.get("nume") or u"", "furnizor": s.get("furnizor") or u"",
			"fel": fel_serviciu(s.get("tip")), "codat": s.get("codat") if are_sdt and s else None,
			"in_pat": sid in (programe or [])})
	rez.sort(key=lambda r: (not r["nume"], r["nume"].lower(), r["sid"]))
	return rez


def rezultat_canale(pat, sdt):
	"""Cele doua tabele stranse (TabelCanale) -> {"canale", "tsid", "onid", "pat", "sdt", "sdt_intreg"}."""
	tsid, programe = programe_pat(pat.lista())
	are_sdt = bool(sdt.sectiuni)
	cheie = sdt.cheie or (None, None, None, None)
	return {"canale": lista_canale(programe, servicii_sdt(sdt.lista()), are_sdt),
		"tsid": tsid if tsid is not None else cheie[0], "onid": cheie[3], "pat": bool(pat.sectiuni), "sdt": are_sdt,
		"sdt_intreg": sdt.intreg()}


def text_canal(c):
	"""Un rand al listei: numele (sau numarul serviciului), felul si codarea."""
	nume = c["nume"] or (_("Serviciul %d") % c["sid"])
	semne = []
	if c["fel"] == "tv":
		semne.append(_("TV"))
	elif c["fel"] == "radio":
		semne.append(_("radio"))
	elif c["fel"] == "date":
		semne.append(_("date"))
	if c["codat"] is True:
		semne.append(_("codat"))
	elif c["codat"] is False:
		semne.append(_("liber"))
	return "%s (%s)" % (nume, ", ".join(semne)) if semne else nume


def text_canale(stare):
	"""Textul ferestrei "Canalele de aici" de pe televizor, din Masurare.stare(): starea citirii, apoi lista."""
	cs = stare.get("canale_stare") or ""
	if cs == "se_citeste":
		return _("Se citesc canalele de pe transponder...")
	if cs == "necitit":
		return stare.get("canale_mesaj") or _("Canalele nu s-au putut citi.")
	if cs != "citit":
		return _("Canalele se citesc după ce semnalul e recepționat.")
	randuri = [stare.get("canale_rezumat") or ""]
	randuri += [text_canal(c) for c in stare.get("canale") or []]
	randuri.append("")
	randuri.append(_("Nimic nu s-a salvat în lista de canale. Ca să le adaugi, apasă verde (Caută canale)."))
	return "\n".join(randuri)


def rezumat_canale(rez):
	canale = rez.get("canale") or []
	if not canale:
		return _("Transponderul nu anunță niciun canal.")
	if not rez.get("sdt"):
		return _("Servicii pe transponder: %d. Numele lipsesc: transponderul nu trimite tabelul SDT, se văd numai "
			"numerele din PAT.") % len(canale)
	codate = len([c for c in canale if c["codat"] is True])
	return _("Canale pe transponder: %d (libere: %d, codate: %d).") % (len(canale), len(canale) - codate, codate)


def anunta_motorul(text):
	"""Urma motorului (lib/dvb/hdsurmamotor.cpp, hds-motor.log): inaintea unui acord al masurarii, care poate misca
	antena prin USALS, nucleul afla cine il cere ("ecran: gasire semnal", "web: gasire semnal"); aceeasi functie ca la
	comenzile motorului (Components/HdsMotorTuner.anuntaCererea). Fara ea (PC, imagine veche): nimic."""
	try:
		from Components import HdsMotorTuner
		return HdsMotorTuner.anuntaCererea(text)
	except Exception:
		return False


def urmatoarea_inregistrare():
	"""Ora de ÎNCEPUT a celei mai apropiate înregistrări programate (secunde, ca time()), sau None.
	Numai timerele în așteptare sau pregătite, nu cele „doar comutare” și nu cele dezactivate. Nu se folosește
	getNextRecordingTime(): întoarce -1 fără timere și SFÂRȘITUL unei înregistrări care merge (revizia, punctul 6)."""
	try:
		lista = _nav().RecordTimer.timer_list
	except AttributeError:
		return None
	cel_mai_devreme = None
	for t in lista:
		if getattr(t, "justplay", False) or getattr(t, "disabled", False):
			continue
		if getattr(t, "state", None) not in (TIMER_ASTEPTARE, TIMER_PREGATIT):
			continue
		if cel_mai_devreme is None or t.begin < cel_mai_devreme:
			cel_mai_devreme = t.begin
	return cel_mai_devreme


def _inregistrare_pe_tuner(slot):
	"""True dacă o înregistrare care merge folosește tunerul (sau nu se știe pe care tuner e)."""
	try:
		inregistrari = _nav().getRecordings() or []
	except AttributeError:
		return False
	for rec in inregistrari:
		info = rec.frontendInfo()
		date = info.getFrontendData() if info is not None else None
		if not date or date.get("tuner_number") in (None, slot):
			return True
	return False


def _adrese_transmisie():
	"""Adresele aparatelor care primesc acum un canal prin receptor (transmisia in retea, portul 8001): sesiunile
	serverului local al imaginii (Hds/DabT2/server8001.py), altfel lista streamserverului enigma2. None daca nu se
	poate afla; [] daca nu e nicio transmisie. O adresa locala (127.0.0.1, ::1) e chiar receptorul (pagina /tv din
	panoul web trece prin el)."""
	adrese = None
	try:
		from Hds.DabT2 import server8001
		server = server8001.obtine()
	except Exception:
		server = None
	if server is not None:
		adrese = []
		for ses in list(getattr(server, "sesiuni", None) or []):
			if getattr(ses, "eroare", None):
				continue
			a = getattr(ses, "adresa", None)
			adrese.append(str(a[0] if isinstance(a, (list, tuple)) and a else a or ""))
	if not adrese:
		try:
			from enigma import eStreamServer
			lista = eStreamServer.getInstance().getConnectedClients()
		except Exception:
			lista = None
		if isinstance(lista, (list, tuple)):
			adrese = (adrese or []) + [str(c[0]) if isinstance(c, (list, tuple)) and c else "" for c in lista]
	return adrese


def _local(adresa):
	a = (adresa or "").lower()
	if a.startswith("::ffff:"):
		a = a[7:]
	return a in ("", "::1", "localhost") or a.startswith("127.")


def mesaj_tuner_ocupat(adrese):
	"""Textul de sub lista cand tunerul e tinut de o transmisie in retea: de ce si ce poti face. "" fara transmisie
	(atunci ramane textul obisnuit, cu transmisia sau extensia)."""
	if not adrese:
		return ""
	afara = []
	for a in adrese:
		a = a[7:] if a.lower().startswith("::ffff:") else a
		if not _local(a) and a not in afara:
			afara.append(a)
	text = _("Un canal se trimite acum în rețea (spre un telefon, un calculator sau pagina /tv a panoului web) și ține "
		"tunerul. Oprește redarea acolo, apoi apasă galben.")
	if afara:
		text += " " + _("Primește canalul: %s.") % ", ".join(afara[:3])
	return text


def _ora(t):
	return time.strftime("%H:%M", time.localtime(t))


# ---------------------------------------------------------------- luarea tunerului
def nucleu_cazut(cale="/proc/sys/kernel/tainted"):
	"""Bitul D semnaleaza un Oops/BUG in pornirea curenta; P/O/W nu inseamna cadere.
	Citeste numai contorul nucleului, fara ioctl, jurnal sau noduri ale driverului.
	Dupa un Oops, alocarea sincronizata cu driverul poate astepta definitiv un mutex.
	"""
	try:
		with open(cale, "r") as f:
			return bool(int(f.read(32).strip()) & 128)
	except (IOError, OSError, ValueError):
		return False


def text_nucleu_cazut():
	return _("Nucleul receptorului a raportat o eroare internă. Am oprit măsurarea pentru a evita blocarea interfeței. "
		"După terminarea înregistrărilor, repornește receptorul complet din meniu, apoi revino aici.")


class LuareTuner(object):
	"""Un tuner de satelit luat pentru acord direct (canal brut), cu oprirea și punerea la loc a canalului.

	Ordinea din Components/TuneTest.py:51-59: se încearcă întâi; canalul se oprește NUMAI dacă alocarea e refuzată
	(un canal de cablu sau din rețea nu se înnegrește degeaba); apoi se reîncearcă la 150 ms, cel mult 3 s. O
	înregistrare nu se oprește niciodată. Canalul oprit se ține minte o singură dată (după scaner nu se
	suprascrie) și se pune la loc la eliberare. Dacă între timp cineva a cerut alt canal (din web sau de la
	telecomandă), se pornește acela, nu cel vechi.

	Folosită de Masurare (aici) și de ecranul motorului."""

	def __init__(self, nume, la_cedare=None):
		self.nume = nume              # îl citește coordonatorul HdsComun
		self.la_cedare = la_cedare
		self.slot = -1
		self.canal = None
		self.frontend = None
		self.oldref = None
		self.date_oprit = None        # GSW2: transponderul canalului oprit, citit inainte de oprire
		self.blocat_oprit = False     # GSW2: canalul oprit avea semnal cand l-am oprit (modul A il porneste la loc)
		self.am_oprit_canalul = False
		self._la_gata = None
		self._termen = 0.0
		self._sesiune = None
		self._ceas = None
		self._cerere = 0
		self._coordonator_luat = None
		self._generatie_oprire = None

	def are_tuner(self):
		return self.frontend is not None

	def asteapta(self):
		return self._la_gata is not None

	def _timer(self):
		if self._ceas is None:
			from enigma import eTimer
			self._ceas = eTimer()
			self._ceas.callback.append(self._reincearca)
		return self._ceas

	def ia(self, slot, la_gata, sesiune=None):
		"""Cere tunerul. la_gata(True, "") sau la_gata(False, "ocupat" | "inregistrare"); pe loc sau din eTimer."""
		if self._refuza_nucleu(la_gata):
			return
		if self.frontend is not None and self.slot == slot:
			la_gata(True, "")
			return
		if self.frontend is not None:
			self._da_drumul()
		self._anuleaza_asteptarea()
		self.slot, self._la_gata, self._sesiune = slot, la_gata, sesiune
		coord = _coordonator()
		if coord is not None:
			self._coordonator_luat = coord
			coord.cere_tuner(self)      # DAB+ / T2-MI cedează acum, sincron
		if self._incearca():
			return
		if self._refuza_nucleu(self._la_gata):
			return
		if _inregistrare_pe_tuner(slot) or (sesiune is not None and getattr(sesiune, "pipshown", False)):
			motiv = "inregistrare" if _inregistrare_pe_tuner(slot) else "ocupat"
			self.elibereaza()
			la_gata(False, motiv)
			return
		try:
			self._opreste_canalul()
		except Exception as e:
			print("[HdsGasireSemnal] oprirea canalului a esuat: %r" % (e,))
			self.elibereaza()
			la_gata(False, "ocupat")
			return
		self._termen = time.monotonic() + ALOCARE_MAXIM_S
		self._timer().start(PAS_ALOCARE_MS, True)

	def _incearca(self):
		cerere = self._cerere
		if self._la_gata is None:
			return True
		from enigma import eDVBResourceManager
		canal = eDVBResourceManager.getInstance().allocateRawChannel(self.slot)
		if cerere != self._cerere:
			return True
		if canal is None:
			return False
		frontend = canal.getFrontend()
		if cerere != self._cerere:
			return True
		if frontend is None:
			return False
		self.canal, self.frontend = canal, frontend
		# Callbackul poate inchide imediat: nici stiva noastra nu mai tine rezervarea raw la restaurare.
		frontend = None
		canal = None
		la_gata, self._la_gata = self._la_gata, None
		if la_gata is not None:
			la_gata(True, "")
		return True

	def _reincearca(self):
		if self._la_gata is None:
			return
		if self._refuza_nucleu(self._la_gata):
			return
		if self._incearca():
			return
		if time.monotonic() < self._termen:
			self._timer().start(PAS_ALOCARE_MS, True)
			return
		# tot refuzat: canalul pornește la loc imediat, nu rămâne oprit degeaba
		motiv = "inregistrare" if _inregistrare_pe_tuner(self.slot) else "ocupat"
		la_gata, self._la_gata = self._la_gata, None
		self._elibereaza_la_coordonator()
		self.pune_canalul_la_loc()
		la_gata(False, motiv)

	def _refuza_nucleu(self, la_gata):
		if not nucleu_cazut():
			return False
		astepta = self._la_gata is not None
		self._la_gata = None
		if self._ceas is not None:
			self._ceas.stop()
		if astepta:
			self._elibereaza_la_coordonator()
		print("[HdsGasireSemnal] nucleul a raportat Oops/BUG; nu realoc tunerul")
		la_gata(False, "nucleu")
		return True

	def _opreste_canalul(self):
		nav = _nav()
		if not self.am_oprit_canalul:
			# canalul de pus la loc se ține minte numai la PRIMA oprire: după scaner (care pornește singur un
			# canal la ieșire) se oprește ce merge atunci, dar la sfârșit pornește tot canalul de la început
			self.oldref = nav.getCurrentlyPlayingServiceReference()
			# GSW2: transponderul lui, citit inainte de oprire (butonul „Transponderul canalului de acum”)
			self.date_oprit = _date_transponder(nav.getCurrentService())
			self.blocat_oprit = _program_blocat()
			self.am_oprit_canalul = True
		try:
			nav.stopService()
		finally:
			self._generatie_oprire = getattr(nav, "hdsGeneratieZap", None)

	def _cererea_de_revenire(self, nav):
		acum = nav.getCurrentlyPlayingServiceReference()
		zap_nou = (self._generatie_oprire is not None and
			getattr(nav, "hdsGeneratieZap", None) != self._generatie_oprire)
		if acum is None and zap_nou:
			# Dupa refuzul playerului, Navigation poate sterge numai referinta curenta.
			acum = getattr(nav, "originalPlayingServiceReference", None)
		return acum, zap_nou

	def pune_canalul_la_loc(self):
		if not self.am_oprit_canalul:
			return
		if nucleu_cazut():
			# Repornirea programului ar intra iar in driverul care a raportat Oops.
			return
		nav = _nav()
		acum, zap_nou = self._cererea_de_revenire(nav)
		vechi = self.oldref
		self.am_oprit_canalul, self.oldref = False, None
		standby = _ecran_standby()
		if standby is not None:
			ref = acum if acum is not None else getattr(standby, "prev_running_service", None)
			if ref is None:
				ref = vechi
			if ref is not None:
				standby.prev_running_service = ref
			return
		if acum is not None:
			# după oprirea noastră referința e None; dacă nu mai e, s-a cerut între timp alt canal, care nu a
			# putut acorda cât țineam tunerul: acela pornește din nou, nu cel vechi (revizia, punctul 9)
			nav.playService(acum, forceRestart=True)
		elif vechi is not None and not zap_nou:
			nav.playService(vechi)

	def uita_canalul(self):
		"""Canalul oprit de noi nu mai pornește de aici: îl pornește altcineva (ecranul Standby, la trezire).
		Întoarce referința lui, sau None."""
		vechi = self.oldref if self.am_oprit_canalul else None
		if self.am_oprit_canalul:
			acum, zap_nou = self._cererea_de_revenire(_nav())
			if zap_nou:
				standby = _ecran_standby()
				vechi = acum if acum is not None else (getattr(standby, "prev_running_service", None) or vechi
					if standby is not None else None)
		self.am_oprit_canalul, self.oldref = False, None
		return vechi

	def preia_canalul_cerut(self):
		"""Canalul cerut între timp (zap din web sau de la telecomandă), care nu a putut acorda cât ținem tunerul, se
		oprește acum și devine cel pus la loc la eliberare (sau dat mai departe de uita_canalul), în locul celui oprit
		de noi. Numai cu tunerul în mână. Întoarce referința lui, sau None."""
		if self.frontend is None:
			return None
		acum = _nav().getCurrentlyPlayingServiceReference()
		if acum is None:
			return None
		self.oldref, self.am_oprit_canalul = acum, True
		self.date_oprit = _date_transponder(_nav().getCurrentService())
		self.blocat_oprit = _program_blocat()
		try:
			_nav().stopService()
		finally:
			self._generatie_oprire = getattr(_nav(), "hdsGeneratieZap", None)
		return acum

	def _elibereaza_la_coordonator(self):
		coord, self._coordonator_luat = self._coordonator_luat, None
		if coord is not None:
			try:
				coord.elibereaza_tuner(self)
			except Exception as e:
				print("[HdsGasireSemnal] restituirea la coordonator a esuat: %r" % (e,))

	def _anuleaza_asteptarea(self):
		self._cerere += 1
		self._la_gata = None
		if self._ceas is not None:
			try:
				self._ceas.stop()
			except Exception as e:
				print("[HdsGasireSemnal] oprirea reincercarii a esuat: %r" % (e,))

	def _da_drumul(self):
		# canalul brut se lasă: frontendul se închide singur după 3 s dacă nu îl ia nimeni (lib/dvb/dvb.h, dec_use)
		self.frontend = None
		self.canal = None
		self._sesiune = None
		self._elibereaza_la_coordonator()

	def elibereaza(self, reda_canalul=True):
		self._anuleaza_asteptarea()
		self._da_drumul()
		if reda_canalul:
			self.pune_canalul_la_loc()

	def cedeaza(self, motiv):
		"""Chemată de coordonatorul HdsComun când o extensie cere tunerul: îl dăm înapoi pe loc."""
		self._anuleaza_asteptarea()
		self.frontend = None
		self.canal = None
		self._sesiune = None
		self._coordonator_luat = None
		if self.la_cedare is not None:
			self.la_cedare(motiv)


# ---------------------------------------------------------------- măsurarea
class Masurare(object):
	"""O singură măsurare deodată (un tuner). Ecranul o preia oricând; web-ul primește refuz cât e deschis ecranul.

	Cine cere: porneste, schimba, reacordeaza, opreste și arata_refuz primesc `cine`. Numai ecranul de pe televizor
	spune cine="ecran"; orice alt apelant (pagina web, sau cine uită să spună) e tratat ca web-ul: cât e deschis
	ecranul primește (False, motivul), iar măsurarea de pe televizor rămâne neatinsă. Toate întorc (reușit, text)."""

	def __init__(self):
		self.tuner = LuareTuner("Găsire semnal", la_cedare=self._la_cedare)
		self.faza = "oprita"
		self.slot = -1
		self.s2 = True
		self.tp = None
		self.extra = {}
		self.cine = ""
		self.sesiune = None
		self.ecran_deschis = False
		self._ascultatori = []
		self._ceas_citire = None
		self._ceas_paza = None
		self._standby_legat = False
		self._pas_ms = PAS_CITIRE_MS
		self._durate = []
		self._lent_scris = False
		self._generatie_tp = 0
		# ANT0712A: satelitul departat (afara cursei, prea jos, sub orizont) se acordeaza fara intrebare; motivul ramane
		# un rand sub lista (detalii), cat ramane acelasi transponder: (motivul, textul)
		self._departe = ("", "")
		self.tsid = self.onid = None
		self.tsid_stare = ""           # "", "se_citeste", "citit", "necitit"
		self._tsid_in_asteptare = False
		# TRL6: canalele de pe transponder (cere_canale); _canale_jeton se schimba la orice transponder nou sau oprire
		self.canale = None
		self.canale_stare = ""         # "", "se_citeste", "citit", "necitit"
		self.canale_mesaj = ""
		self.canale_rezumat = ""
		self._canale_jeton = 0
		self._canale_lucru = None      # {"sursa", "fd": {fd: pid}, "rest", "tabele", "pornit"}
		self._ceas_canale = None
		self.sursa_canale = None       # demux -> sursa (probele dau una falsa); implicit SursaDemux
		self._tp_dupa_motor = None
		self._mesaj = ""               # detaliul fazei (refuzul, standby, înregistrarea)
		self._mesaj_scurt = ("", 0.0)  # un rând pentru câteva secunde (galbenul în mersul motorului)
		self._eveniment = ""           # pentru web: „preluată de televizor”, „oprită: pagina nu mai cere”
		self._motor_la_refuz = False
		self._motor = {}
		self._motor_era = False
		self._ultima_cerere_web = 0.0
		self._inregistrare_la = None
		self.incercari = 0
		self._t_acord = 0.0
		self._t_baza = 0.0
		self._blocate = 0
		self._varfuri = []
		self._signal_history = SignalDetails.History()
		self._signal_driver = {}
		self._signal_driver_at = 0
		self._signal_network = {}
		self._signal_network_reader = None
		self._signal_network_attempted = False
		self._in_driver = None         # (frontend, transponder) trimise ultima dată nucleului
		self._varf_asteapta = False    # citirile nu intră în vârf până iese nucleul din TUNING (vezi _acordeaza)
		# canalul oprit de măsurare și rămas fără stăpân după o cedare, cu paza lui (verificarea finală, Mediu A)
		self._program_datorat = None
		self._ceas_datorie = None
		self._sistem_acordat = None    # GST7: DVB-T sau DVB-T2 trimis ultima data, cand lista nu spune sistemul
		# GSW2: modul A = transponderul programului de acum, citit din frontendul lui, fara tunerul nostru
		self.din_program = False
		self._program_ref = None
		self._program_lipsa_de = None
		self._program_verificat = 0.0
		self._program_la_tuner = False  # programul a ramas fara semnal si masurarea a luat tunerul (text pentru om)
		self._motor_sosit = False       # C: blocarea pe satelitul cerut a terminat asteptarea motorului la acest acord
		self._blocate_sosire = 0
		self._goleste()

	# ---- ceasuri
	def _ceas(self, nume, functie):
		ceas = getattr(self, nume)
		if ceas is None:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(functie)
			setattr(self, nume, ceas)
		return ceas

	def _porneste_citirea(self, ms=None):
		self._ceas("_ceas_citire", self._pas).start(self._pas_ms if ms is None else ms, True)

	def _opreste_citirea(self):
		SignalDetails.tone(0, False)
		if self._signal_network_reader is not None:
			self._signal_network_reader.stop()
			self._signal_network_reader = None
		self._signal_network_attempted = False
		if self._ceas_citire is not None:
			self._ceas_citire.stop()

	def _porneste_paza(self):
		self._ceas("_ceas_paza", self._pazeste).start(PAS_PAZA_MS, True)

	def _opreste_paza(self):
		if self._ceas_paza is not None:
			self._ceas_paza.stop()

	# ---- ascultători
	def asculta(self, functie):
		if functie not in self._ascultatori:
			self._ascultatori.append(functie)

	def nu_mai_asculta(self, functie):
		if functie in self._ascultatori:
			self._ascultatori.remove(functie)

	def _notifica(self):
		if not self._ascultatori:
			return
		s = self.stare()
		for f in list(self._ascultatori):
			f(s)

	# ---- valori
	def _goleste(self, si_varful=True):
		self.nivel = None
		self.nivel_afisat = None
		self.calitate = None
		self.calitate_db = None
		self.ber = None
		self.blocat = False
		self.stare_tuner = ""
		self._blocate = 0
		if si_varful:
			self._varfuri = []
			self._signal_history.reset()
			self._signal_driver = {}
			self._signal_driver_at = 0
			self._signal_network = {}
			self._plafon_din = None

	def _seteaza_tp(self, tp, extra):
		nou = copie_tp(tp)
		schimbat = self.tp is None or fel_tp(self.tp) != fel_tp(tp) or any(self.tp.get(k) != nou.get(k)
			for k in campuri_tp(tp))
		self.tp = nou
		self.extra = dict(extra or {})
		self._departe = departe_tp(self.slot, nou)
		if schimbat:
			self._generatie_tp += 1
			self.tsid = self.onid = None
			self.tsid_stare = ""
			self.uita_canalele()

	def _faza(self, faza):
		self.faza = faza

	def _verifica(self, tp):
		fel = fel_tp(tp)
		if fel != FEL_SATELIT:
			motiv = _liste().motiv_refuz_terestru(tp) if fel == FEL_TERESTRU else _liste().motiv_refuz_cablu(tp)
			return _("Frecvență pe care tunerul nu o poate acorda: %s") % motiv if motiv else ""
		if tp["system"] == SISTEM_DVB_S2 and not self.s2:
			return _("Tunerul nu are DVB-S2. Alege un transponder DVB-S.")
		motiv = refuz_t2mi(tp, self.slot)
		if motiv:
			return motiv
		motiv = _reguli().motiv_refuz(tp)
		if motiv:
			return _("Transponder pe care imaginea nu îl poate acorda: %s") % motiv
		return ""

	def _leaga_standby(self):
		if self._standby_legat:
			return
		from Components.config import config
		# initial_call=False: altfel tunerul s-ar da înapoi chiar la legare (ca HdsDishMotor.py)
		config.misc.standbyCounter.addNotifier(self._la_standby, initial_call=False)
		self._standby_legat = True

	# ---- pornire, schimbare, oprire
	def _refuza_nucleu(self):
		"""Opreste si masurarea deja activa, nu numai o noua alocare de tuner."""
		if not nucleu_cazut():
			return False
		self._opreste_paza()
		for ceas in (self._ceas_canale, self._ceas_datorie):
			if ceas is not None:
				ceas.stop()
		self._generatie_tp += 1
		self._tsid_in_asteptare = False
		self._canale_jeton += 1
		self._tp_dupa_motor = None
		self._mesaj_scurt = ("", 0.0)
		self.canale = None
		self.canale_stare = "necitit"
		self.canale_mesaj = text_nucleu_cazut()
		self.canale_rezumat = ""
		self._refuz(text_nucleu_cazut())
		return True

	def _cine(self, cine):
		"""Numai ecranul spune „ecran”; orice altceva e web-ul."""
		return "ecran" if cine == "ecran" else "web"

	def _refuz_pentru(self, cine):
		"""Motivul refuzului pentru cel care cere, sau "": cât e deschis ecranul, web-ul nu atinge măsurarea."""
		if cine != "ecran" and self.ecran_deschis:
			return _("Găsirea semnalului e deschisă pe televizor.")
		return ""

	def porneste(self, slot, tp, cine="web", sesiune=None, extra=None, s2=True):
		"""Pornește măsurarea pe slot, cu transponderul tp (cele 10 câmpuri). Întoarce (True, "") sau (False, text)."""
		cine = self._cine(cine)
		refuz = self._refuz_pentru(cine)
		if refuz:
			return False, refuz
		if self._refuza_nucleu():
			return False, self._mesaj
		if cine == "web":
			self._ultima_cerere_web = time.monotonic()
		preluata = cine == "ecran" and self.cine == "web" and (self.tuner.are_tuner() or self.tuner.asteapta())
		self._eveniment = _("Măsurarea pornită din web a fost preluată de televizor.") if preluata else ""
		self.cine, self.sesiune, self.s2 = cine, sesiune, s2
		self._mesaj, self._motor_la_refuz, self._tp_dupa_motor = "", False, None
		self._mesaj_scurt = ("", 0.0)
		# fiecare pornire măsoară din nou cât durează citirea (măsurarea e una singură pe proces)
		self._durate, self._pas_ms = [], PAS_CITIRE_MS
		self._opreste_citirea()
		self._goleste()
		self.din_program, self._program_la_tuner = False, False
		if (slot is None or slot < 0 or tp is None) and self.tuner.are_tuner():
			self.tuner.elibereaza(reda_canalul=False)
		if slot is None or slot < 0:
			self.slot, self.tp = -1, None
			self._faza("fara_tuner")
			self._notifica()
			return False, _("Receptorul nu are niciun tuner de satelit, deci aici nu se poate măsura semnalul.")
		if tp is None:
			self.slot, self.tp = slot, None
			self._faza("fara_sateliti")
			self._notifica()
			return False, _("Tunerul nu are niciun satelit configurat. Configurează antena în „Setări tuner”, apoi revino aici.")
		self._leaga_standby()
		if self.tuner.are_tuner() and self.tuner.slot != slot:
			self.tuner.elibereaza(reda_canalul=False)
		self.slot = slot
		self._seteaza_tp(tp, extra)
		self.incercari = 0
		eroare = self._verifica(self.tp)
		if eroare:
			self._refuz(eroare)
			return False, eroare
		# GSW2 A: transponderul programului de acum, pe acelasi tuner: fara tunerul nostru, programul merge mai departe
		self._preia_datoria()
		prog = self._program_pentru(slot, self.tp)
		if prog is not None and self._porneste_din_program(prog):
			return True, ""
		if prog is not None and prog["merge"] and stare_program():
			# programul merge stiut fara semnal: masurarea ia tunerul ca sa acordeze, iar cand prinde transponderul lui
			# il da inapoi programului (_preda_programului); o stare goala (imagine veche) nu se socoteste
			self._program_la_tuner = True
		inceput = urmatoarea_inregistrare()
		if inceput is not None and inceput - time.time() <= INREGISTRARE_OPRIRE_S:
			if self.tuner.are_tuner() or self.tuner.am_oprit_canalul:
				self.tuner.elibereaza(reda_canalul=True)
			self._faza("inregistrare_programata")
			self._mesaj = _("La %s începe o înregistrare programată și are nevoie de tuner. Măsoară după ce se termină.") % _ora(inceput)
			self._notifica()
			return False, self._mesaj
		self._porneste_paza()
		if self.tuner.are_tuner():
			return self._acordeaza()
		self._faza("alocare")
		self._notifica()
		self.tuner.ia(slot, self._dupa_alocare, sesiune)
		return True, ""

	def _dupa_alocare(self, ok, motiv):
		if not ok:
			self._opreste_paza()
			self._goleste()
			if motiv == "nucleu":
				self._refuz(text_nucleu_cazut())
				self._notifica()
				return
			# tunerul tinut de o transmisie in retea: textul spune de ce si ce poti face (verdictul se schimba si el)
			self._mesaj = mesaj_tuner_ocupat(_adrese_transmisie()) if motiv == "ocupat" else ""
			self._ocupat_transmisie = bool(self._mesaj)
			self._faza(motiv)
			self._notifica()
			return
		self._acordeaza()

	# ---- modul A (GSW2): transponderul programului de acum
	def _program_pentru(self, slot, tp):
		"""Programul de acum, daca tp e chiar transponderul lui pe acelasi tuner, altfel None. Un program oprit de
		masurare (am_oprit_canalul) conteaza si el: pornește la loc, iar masurarea il citeste."""
		oprit = self.tuner.oldref if self.tuner.am_oprit_canalul else None
		try:
			p = program_acum(oprit=oprit, date_oprit=getattr(self.tuner, "date_oprit", None) if oprit is not None else None)
		except Exception as e:
			print("[HdsGasireSemnal] programul de acum: %r" % (e,))
			return None
		if p is None or p["slot"] != slot or p.get("slot_serviciu") not in (None, slot):
			return None
		return p if acelasi_transponder(tp, p["tp"]) else None

	def _porneste_din_program(self, prog):
		"""Modul A. Un program care merge fara semnal nu are imagine de pastrat: atunci masurarea ia tunerul, ca pana
		acum, ca sa poata acorda din nou (False). Un program oprit de noi porneste la loc si se citeste."""
		if prog["merge"]:
			st = stare_program()
			if not st or not st.get("tuner_locked"):
				return False
		elif not getattr(self.tuner, "blocat_oprit", False):
			# programul oprit de noi nu avea semnal: nu are imagine de pus la loc, masurarea pastreaza tunerul
			return False
		if self.tuner.are_tuner() or self.tuner.asteapta() or self.tuner.am_oprit_canalul:
			self.tuner.elibereaza(reda_canalul=True)
		self.din_program = True
		self._program_la_tuner = False
		self._program_ref = prog["ref"]
		self._program_lipsa_de = None
		self._program_verificat = time.monotonic()
		self._porneste_paza()
		self._tsid_din_program()
		self._in_driver = None
		# programul pus la loc acum e inca in acord: citirile din TUNING nu intra in varf
		self._varf_asteapta = not prog["merge"]
		self._motor_sosit, self._blocate_sosire = False, 0
		self._mesaj = ""
		self.incercari = 1
		self._t_acord = self._t_baza = time.monotonic()
		self._faza("acord")
		self._notifica()
		self._porneste_citirea()
		return True

	def _tsid_din_program(self):
		"""TS ID si ON ID din referinta programului (1:0:tip:SID:TSID:ONID:...): programul merge, deci sunt ale
		transponderului de pe care vine imaginea."""
		ref = self._program_ref
		try:
			tsid, onid = ref.getUnsignedData(2), ref.getUnsignedData(3)
		except AttributeError:
			try:
				parti = str(ref).split(":")
				tsid, onid = int(parti[4], 16), int(parti[5], 16)
			except (IndexError, ValueError):
				tsid = onid = None
		if tsid is None or onid is None:
			self.tsid_stare = "necitit"
		else:
			self.tsid, self.onid, self.tsid_stare = int(tsid), int(onid), "citit"

	def _citeste_program(self):
		"""Starea frontendului programului (dict) sau None cand pasul s-a incheiat aici (programul lipseste inca putin,
		ori masurarea lui s-a oprit). O data pe secunda se verifica si ca programul e tot pe transponderul masurat."""
		acum = time.monotonic()
		t0 = acum
		d = stare_program()
		if d is None:
			if self._program_lipsa_de is None:
				self._program_lipsa_de = acum
			if acum - self._program_lipsa_de >= PROGRAM_LIPSA_S:
				self._opreste_programul(_("Programul de acum s-a oprit, deci s-a oprit și măsurarea lui. Apasă "
					"„Pornește măsurarea” ca să măsori din nou."))
				return None
			self._notifica()
			self._porneste_citirea()
			return None
		self._masoara_pasul(time.monotonic() - t0)
		self._program_lipsa_de = None
		if acum - self._program_verificat >= PROGRAM_VERIFICARE_S:
			self._program_verificat = acum
			try:
				serviciu = _nav().getCurrentService()
				if fel_tp(self.tp) == FEL_SATELIT:
					date = _date_transponder(serviciu) or {}
					tp = transponder_din_serviciu(serviciu, [date.get("orbital_position")])
				else:
					tp = transponder_din_serviciu_tc(serviciu, fel_tp(self.tp), self.slot)
			except Exception:
				tp = None
			if tp is not None and not acelasi_transponder(self.tp, tp):
				self._opreste_programul(_("Programul de acum a trecut pe alt transponder, deci s-a oprit măsurarea "
					"celui de dinainte. Apasă „Transponderul canalului de acum” ca să-l măsori pe cel nou."))
				return None
		return d

	def _opreste_programul(self, text):
		self._opreste(reda_canalul=False)
		self._eveniment = text
		self._notifica()

	def _din_program_la_tuner(self):
		"""Programul a ramas fara semnal (imaginea s-a dus oricum): masurarea ia tunerul, ca sa poata acorda singura
		din nou la fiecare interval (reacordarea programului dupa pierdere nu e sigura pe orice tuner). Cand prinde din
		nou transponderul programului, tunerul se da inapoi programului (_preda_programului)."""
		self.din_program = False
		self._program_la_tuner = True
		self._opreste_citirea()
		self._goleste()
		self._faza("alocare")
		self._notifica()
		self.tuner.ia(self.slot, self._dupa_alocare, self.sesiune)

	def _preda_programului(self):
		"""Masurarea a prins transponderul programului pe care l-a oprit fiindca nu avea semnal: programul porneste la
		loc (acum cu semnal) si masurarea continua in modul A. True daca s-a facut."""
		if not self._program_la_tuner or not self.tuner.am_oprit_canalul:
			return False
		self.tuner.blocat_oprit = True
		prog = self._program_pentru(self.slot, self.tp)
		if prog is None:
			return False
		print("[HdsGasireSemnal] semnalul a revenit pe transponderul programului: tunerul se da inapoi programului")
		return self._porneste_din_program(prog)

	def schimba(self, tp, extra=None, cine="web"):
		"""Alt transponder pe același tuner (din ecran sau din web). Întoarce (reușit, text)."""
		cine = self._cine(cine)
		refuz = self._refuz_pentru(cine)
		if refuz:
			return False, refuz
		if self._refuza_nucleu():
			return False, self._mesaj
		if tp is None or self.slot < 0:
			return False, _("Măsurarea nu e pornită.")
		if cine == "web":
			self._ultima_cerere_web = time.monotonic()
		eroare = self._verifica(tp)
		if eroare:
			self._seteaza_tp(tp, extra)
			self._tp_dupa_motor = None
			self._refuz(eroare)
			return False, eroare
		if (self.faza == "motor" and self.tp is not None and self.tuner.are_tuner() and fel_tp(tp) == FEL_SATELIT
				and fel_tp(self.tp) == FEL_SATELIT and tp["orbital_position"] == self.tp["orbital_position"]):
			# același satelit cât merge motorul: un acord acum ar uita poziția de plecare (estimarea dispare,
			# timpul maxim devine 6 minute); se acordează după oprire (revizia, punctul 4)
			self._tp_dupa_motor = (copie_tp(tp), dict(extra or {}))
			self._notifica()
			return True, ""
		self._tp_dupa_motor = None
		self._seteaza_tp(tp, extra)
		self.incercari = 0
		if self.tuner.are_tuner() and self._program_pentru(self.slot, self.tp) is not None:
			# GSW2 A: inapoi pe transponderul programului oprit de noi: porneste il pune la loc si il citeste
			return self.porneste(self.slot, self.tp, cine, self.sesiune, self.extra, self.s2)
		if not self.tuner.are_tuner() or self.tuner.slot != self.slot:
			# fără tuner (după standby, după scaner) măsurarea pornește din nou și e a celui care cere acum: o cerere
			# din web face o măsurare a web-ului, cu paza ei de 30 s, nu una „a ecranului” rămasă fără pază. Un tuner
			# ținut pe alt slot decât cel arătat nu se acordează: porneste îl dă înapoi și ia slotul arătat.
			return self.porneste(self.slot, self.tp, cine, self.sesiune, self.extra, self.s2)
		return self._acordeaza()

	def reacordeaza(self, cine="web"):
		"""Același transponder, din nou (tasta galbenă). Întoarce (reușit, text)."""
		cine = self._cine(cine)
		refuz = self._refuz_pentru(cine)
		if refuz:
			return False, refuz
		if self._refuza_nucleu():
			return False, self._mesaj
		if cine == "web":
			self._ultima_cerere_web = time.monotonic()
		if self.tp is None or self.slot < 0:
			return False, _("Măsurarea nu e pornită.")
		if self.faza == "motor":
			self._mesaj_scurt = (_("Antena se rotește: acordul din nou se face după ce se oprește."),
				time.monotonic() + MESAJ_SCURT_S)
			self._notifica()
			return False, self._mesaj_scurt[0]
		if not self.tuner.are_tuner() or self.tuner.slot != self.slot:
			return self.porneste(self.slot, self.tp, cine, self.sesiune, self.extra, self.s2)
		eroare = self._verifica(self.tp)
		if eroare:
			self._refuz(eroare)
			return False, eroare
		self.incercari = 0
		return self._acordeaza(ce="gasire semnal, reacordare")

	def opreste(self, reda_canalul=True, cine="web"):
		"""Dă tunerul înapoi și, dacă i se cere, pornește canalul oprit de noi. Întoarce (reușit, text)."""
		refuz = self._refuz_pentru(self._cine(cine))
		if refuz:
			return False, refuz
		self._opreste(reda_canalul)
		return True, ""

	def _opreste(self, reda_canalul=True):
		"""Oprirea: din opreste() și din modul (paza, standby). Ascultătorii rămân (ecranul și-l scoate singur la
		închidere), deci după scaner barele se mișcă din nou (revizia, punctul 18)."""
		self._opreste_citirea()
		self._opreste_paza()
		self._generatie_tp += 1
		self._tsid_in_asteptare = False
		self._tp_dupa_motor = None
		if not reda_canalul:
			# cine oprește fără canal (scanerul pornit din verde, standby-ul) ține el canalul de pus la loc: cel datorat
			# după o cedare trece înapoi în LuareTuner, ca paza datoriei să nu-l pornească peste scaner
			self._preia_datoria()
		self.tuner.elibereaza(reda_canalul)
		self._goleste()
		self.uita_canalele()
		self._motor, self._motor_era = {}, False
		self.din_program, self._program_la_tuner = False, False
		self._faza("oprita")
		self._notifica()

	def arata_refuz(self, text, slot=None, cine="web"):
		"""Câmpurile nu descriu un transponder care se poate acorda (de exemplu frecvența lipsă): nimic nu pleacă
		spre nucleu, iar ecranul spune de ce. Întoarce (reușit, text)."""
		refuz = self._refuz_pentru(self._cine(cine))
		if refuz:
			return False, refuz
		if slot is not None and slot >= 0:
			if slot != self.tuner.slot and (self.tuner.are_tuner() or self.tuner.asteapta()):
				# tunerul ținut e al altui slot: se dă înapoi, ca la porneste pe alt tuner (canalul oprit rămâne de pus
				# la loc la oprire). Altfel ecranul și pagina ar arăta slotul nou, iar acordul următor ar pleca pe
				# frontendul celui vechi (verificarea finală, Mediu 1)
				self.tuner.elibereaza(reda_canalul=False)
			self.slot = slot
		self._tp_dupa_motor = None
		self.din_program = False
		self._refuz(text)
		return True, ""

	def tine_viu(self):
		"""Pagina web o cheamă la fiecare cerere de stare; fără ea 30 s, măsurarea se oprește singură."""
		self._ultima_cerere_web = time.monotonic()

	def spune_scurt(self, text):
		"""Un rând scurt deasupra detaliilor (o tastă care acum nu are ce face spune de ce). Cât merge citirea, rândul
		dispare după câteva secunde; fără citire rămâne până la următoarea pornire."""
		self._mesaj_scurt = (text, time.monotonic() + MESAJ_SCURT_S)
		self._notifica()

	def iesirea_opreste_antena(self):
		"""True când motorul se mișcă și la ieșire nu se pune niciun canal la loc: fără canal, frontendul se închide
		după 3 s și îi taie tensiunea, deci antena rămâne în drum (revizia, punctul 1)."""
		if self.din_program:
			return False    # GSW2 A: frontendul e al programului, care ramane pornit
		in_mers = self.faza == "motor" or (self.faza == "refuzat" and self._motor_la_refuz)
		return in_mers and not (self.tuner.am_oprit_canalul and self.tuner.oldref is not None)

	# ---- acordul
	def _acordeaza(self, faza="acord", ce="gasire semnal"):
		if self._refuza_nucleu():
			return False, self._mesaj
		self._opreste_citirea()
		# la reacordarea singură a aceluiași transponder vârful din ultimele 10 s rămâne (ajută la aliniere)
		self._goleste(si_varful=faza == "acord")
		m = self._stare_motor()
		se_misca = bool(m.get("se_misca"))
		if fel_tp(self.tp) != FEL_SATELIT:
			return self._acordeaza_tc(faza)
		anunta_motorul("%s: %s" % (self.cine or "web", ce))
		cod = acordeaza(self.tuner.frontend, self.tp)
		if cod != 0:
			self._motor_la_refuz = se_misca
			self._refuz(_("Tunerul nu poate acorda %s: frecvența nu intră în banda LNB-ului sau satelitul lipsește din setările tunerului.") % text_transponder(self.tp))
			return False, self._mesaj
		in_driver = self._in_driver
		if in_driver is None or in_driver[0] is not self.tuner.frontend or in_driver[1] != self.tp:
			# alt transponder (sau alt tuner): până la SET_FRONTEND driverul arată încă transponderul de dinainte, cu
			# nucleul în TUNING (frontend.cpp, tune; cu motorul, câteva secunde: sec.cpp); până iese nucleul din
			# TUNING, citirile nu intră în vârful calității
			self._varf_asteapta = True
		self._in_driver = (self.tuner.frontend, dict(self.tp))
		self._motor_la_refuz = False
		self._mesaj = ""
		self.incercari += 1
		self._t_acord = self._t_baza = time.monotonic()
		self._motor_sosit, self._blocate_sosire = False, 0
		self._faza(faza)
		self._notifica()
		self._porneste_citirea()
		return True, ""

	def _tp_acordat(self):
		"""Transponderul cum a plecat ultima data spre nucleu: la terestrul fara sistem in lista, cu DVB-T2 sau DVB-T
		cel incercat acum (pentru texte)."""
		if self.tp is None or self._sistem_acordat is None or fel_tp(self.tp) != FEL_TERESTRU:
			return self.tp
		return dict(self.tp, system=self._sistem_acordat)

	def _acordeaza_tc(self, faza):
		"""Acordul terestru sau de cablu (fara motor, fara LNB). Cand lista nu spune daca e DVB-T sau DVB-T2, incercarile
		le iau pe rand: intai DVB-T2 (cele mai multe retele de acum), apoi DVB-T, la fiecare reacordare singura.
		self.tp ramane cel ales (fara sistem), ca ecranul sa nu vada alt transponder la fiecare incercare."""
		L = _liste()
		tp = self.tp
		self._sistem_acordat = None
		if fel_tp(tp) == FEL_TERESTRU and tp.get("system") not in (L.SISTEM_DVBT, L.SISTEM_DVBT2):
			self._sistem_acordat = (L.SISTEM_DVBT2, L.SISTEM_DVBT)[self.incercari % 2]
			tp = dict(tp, system=self._sistem_acordat)
		cod = acordeaza(self.tuner.frontend, tp)
		if cod != 0:
			self._motor_la_refuz = False
			self._refuz(_("Tunerul nu poate acorda %s.") % text_transponder(tp))
			return False, self._mesaj
		self._varf_asteapta = True
		self._in_driver = (self.tuner.frontend, dict(tp))
		self._motor_la_refuz = False
		self._mesaj = ""
		self.incercari += 1
		self._t_acord = self._t_baza = time.monotonic()
		self._motor_sosit, self._blocate_sosire = False, 0
		self._faza(faza)
		self._notifica()
		self._porneste_citirea()
		return True, ""

	def _refuz(self, text):
		"""Refuz (din Python sau din nucleu): citirea se oprește și cifrele se golesc, ca ecranul să nu arate semnalul
		altui transponder rămas în driver sub „nu poate acorda” (revizia, punctul 2)."""
		self._opreste_citirea()
		self._goleste()
		self._mesaj = text
		self._faza("refuzat")
		self._notifica()

	def _reacord_singur(self):
		"""Reacordarea singură în „fără semnal” și „semnal pierdut”: nucleul doar marchează FAILED și nu știm dacă
		driverul mai caută după timpul lui (frontend.cpp, timeout). În modul A nu se acordează frontendul programului:
		după PROGRAM_FARA_SEMNAL_S fără semnal măsurarea ia tunerul (_din_program_la_tuner)."""
		if self.din_program:
			self._din_program_la_tuner()
			return
		self._acordeaza(faza=self.faza, ce="gasire semnal, reacordare singura")

	def _interval_reacord(self):
		"""Cât se așteaptă fără semnal până la reacordarea singură; în modul A mai mult (o picătură de ploaie nu oprește
		programul): de două ori intervalul, cel puțin PROGRAM_FARA_SEMNAL_S."""
		interval = interval_incercare_s(self.tp)
		if self.din_program:
			return max(PROGRAM_FARA_SEMNAL_S, 2 * interval)
		return interval

	# ---- citirea
	def _program_pe_satelit(self, poz):
		"""True cand programul de acum merge pe acelasi tuner, pe satelitul poz (semnalul lui spune ca antena e acolo)."""
		try:
			serviciu = _nav().getCurrentService()
			info = serviciu.frontendInfo() if serviciu is not None else None
			if info is None:
				return False
			d = info.getTransponderData(True) or {}
			slot = (info.getFrontendData() or {}).get("tuner_number")
		except Exception:
			return False
		return d.get("tuner_type") == "DVB-S" and d.get("orbital_position") == poz and slot in (None, self.slot)

	def _sosit_cu_semnal(self, d, acum):
		"""C (MOT1h): antena e pe satelitul cerut cand tunerul e blocat PRINDERI_LA_RAND citiri la rand, cel devreme la
		SOSIRE_DUPA_ACORD_S dupa acord (inainte, blocarea poate fi a transponderului de dinainte), sau cand programul de
		acum, pe acelasi tuner si pe acelasi satelit, are semnal (bara de informatii). Tinta motorului, cand se stie,
		trebuie sa fie satelitul cerut. O data gasita, sosirea ramane pana la acordul urmator."""
		if self.tp is None or fel_tp(self.tp) != FEL_SATELIT:
			return False
		poz = self.tp["orbital_position"]
		la = self._motor.get("la_orbital", -1)
		if la is not None and la >= 0 and la != poz:
			return False
		blocat = bool(d.get("tuner_locked")) and acum - self._t_acord >= SOSIRE_DUPA_ACORD_S
		program = bool(self._motor.get("semnal_prins")) and self._program_pe_satelit(poz)
		if self._motor_sosit:
			if blocat or program:
				return True
			# semnalul s-a dus cat nucleul inca spune ca motorul merge: inapoi la asteptare, fara reacordare in mers
			self._motor_sosit, self._blocate_sosire = False, 0
			return False
		self._blocate_sosire = self._blocate_sosire + 1 if (blocat or program) else 0
		if self._blocate_sosire >= PRINDERI_LA_RAND:
			self._motor_sosit = True
			print("[HdsGasireSemnal] semnal prins pe %s: asteptarea motorului se termina (%s)" % (
				poz, "tunerul masurarii" if blocat else "programul de acum"))
			return True
		return False

	def _stare_motor(self):
		m = stareMotor()
		return m if m.get("slot") == self.slot else {}

	def _masoara_pasul(self, durata):
		"""Pasul citirii după media ultimelor 8 citiri: 250 ms; 500 ms peste 20 ms; 1 s peste 60 ms. Coboară la loc
		când citirile sunt iar repezi (o înregistrare care scrie pe disc încetinește citirea numai o vreme)."""
		self._durate = (self._durate + [durata])[-8:]
		medie = sum(self._durate) / len(self._durate)
		if medie > 0.060:
			self._pas_ms = 1000
			if not self._lent_scris:
				print("[HdsGasireSemnal] citirea frontendului dureaza %d ms, citesc o data pe secunda" % int(medie * 1000))
				self._lent_scris = True
		elif medie > 0.020:
			self._pas_ms = 500
		else:
			self._pas_ms = PAS_CITIRE_MS

	def _pas(self):
		if self.faza not in FAZE_CU_CITIRE:
			return
		if self._refuza_nucleu():
			return
		if self.din_program:
			# GSW2 A: frontendul programului de acum (tunerul e al lui), fara acord de la noi
			d = self._citeste_program()
			if d is None:
				return
		else:
			fe = self.tuner.frontend
			if fe is None:
				return
			d = {}
			t0 = time.monotonic()
			fe.getFrontendStatus(d)
			self._masoara_pasul(time.monotonic() - t0)
		acum = time.monotonic()
		self.stare_tuner = d.get("tuner_state") or ""
		self._motor = self._stare_motor()
		# C: blocarea pe satelitul cerut termina asteptarea motorului, chiar daca nucleul mai spune „se misca”
		misca = bool(self._motor.get("se_misca"))
		if misca and self._sosit_cu_semnal(d, acum):
			misca = False
			self._motor = dict(self._motor, se_misca=False, sosit_cu_semnal=True)
		# FE_READ_STATUS poate arăta încă blocarea transponderului de dinainte până când secvența SEC ajunge la
		# SET_FRONTEND (cu motorul, aproape o secundă după acord). Starea nucleului iese din TUNING numai prin
		# evenimentul noului acord (frontend.cpp, feEvent), deci în TUNING blocarea citită nu se crede (afară de C:
		# blocarea ținută după SOSIRE_DUPA_ACORD_S, cu nucleul încă în așteptarea motorului).
		self.blocat = bool(d.get("tuner_locked")) and (self.stare_tuner != "TUNING" or self._motor_sosit)
		# SEM 0.7.5: frontend.cpp da 0 la nivel si la calitate fara semnal prins; nivelul brut (cu tunerul neprins) ramane
		# numai pentru semnul de semnal prea puternic (plafon_din). Pe imaginile fara cheia noua: nivelul de pana acum.
		self.nivel_afisat = d.get("tuner_signal_power")
		self.nivel = d.get("tuner_signal_power_raw", self.nivel_afisat)
		self.calitate = d.get("tuner_signal_quality")
		self.calitate_db = d.get("tuner_signal_quality_db")
		self.ber = d.get("tuner_bit_error_rate")
		if fel_tp(self.tp) == FEL_SATELIT:
			from Components.HdsRezervaSemnal import store
			store().sample(("measure", id(self)), self.tp, d, moving=misca or self._varf_asteapta)
		if self.stare_tuner != "TUNING" or self._motor_sosit:
			# nucleul a primit evenimentul acordului de acum sau i-a trecut timpul (feEvent, timeout): driverul e pe
			# transponderul ales, deci și citirile din TUNING ale reacordărilor lui de acum încolo sunt ale lui
			self._varf_asteapta = False
		calitate = la_suta(self.calitate)
		if calitate is not None and not self._varf_asteapta and not misca:
			# în vârf intră numai citirile transponderului ales, cu antena oprită
			self._varfuri.append((acum, calitate))
		self._varfuri = [(t, v) for t, v in self._varfuri if acum - t <= VARF_S]
		self._signal_history.sample(acum, calitate if not self._varf_asteapta and not misca else None)
		SignalDetails.tone(calitate if self.blocat else 0, self.cine == "ecran")
		if not self.blocat or misca or self._varf_asteapta:
			self._signal_driver = {}
		elif SignalDetails.enabled("hds_semnal_referinta") and acum - self._signal_driver_at >= 1:
			self._signal_driver_at = acum
			self._signal_driver = {}
			try:
				if self.din_program:
					self._signal_driver = dict(_nav().getCurrentService().frontendInfo().getTransponderData(False) or {})
				else:
					self.tuner.frontend.getTransponderData(self._signal_driver, False)
			except Exception:
				pass
		if misca or self._varf_asteapta:
			# cat se misca antena sau cat driverul arata inca transponderul de dinainte, nivelul nu e al celui ales
			self._plafon_din = None
		elif self.stare_tuner != "TUNING":
			# in TUNING (si la reacordarea singura a aceluiasi transponder, la fiecare interval_incercare_s, mai scurt
			# decat VARF_S pe ratele mari) citirea nu se crede: numaratoarea ramane cum era
			self._plafon_din = plafon_din(self._plafon_din, self.nivel, acum)
		if misca:
			# cât se mișcă antena: nici verdict, nici acord nou; cifrele sunt citiri adevărate din timpul mersului
			self._motor_era = True
			self._blocate = 0
			self._faza("motor")
		else:
			if self._motor_era:
				self._motor_era = False
				self._t_baza = acum
				if self._tp_dupa_motor is not None:
					tp, extra = self._tp_dupa_motor
					self._tp_dupa_motor = None
					self._seteaza_tp(tp, extra)
					self.incercari = 0
					self._acordeaza(ce="gasire semnal, dupa motor")
					return
				if self.faza == "motor":
					self._faza("acord")
			if self.blocat:
				self._blocate += 1
				if self._blocate >= PRINDERI_LA_RAND and self.faza != "prins":
					self._faza("prins")
					self._mesaj = ""
					if self._preda_programului():
						return
					self._cere_tsid()
			else:
				self._blocate = 0
				if self.faza == "prins":
					self._faza("pierdut")
					self._t_baza = acum
				elif self.faza == "acord" and acum - self._t_baza >= self._interval_reacord():
					self._faza("fara_semnal")
					self._reacord_singur()
					return
				elif self.faza in ("fara_semnal", "pierdut") and acum - self._t_baza >= self._interval_reacord():
					self._reacord_singur()
					return
		if self.faza == "prins" and SignalDetails.enabled("hds_semnal_retea") and not self._signal_network_attempted:
			self._signal_network_attempted = True
			try:
				demux = demux_program() if self.din_program else self.tuner.canal.reserveDemux()
				if isinstance(demux, (tuple, list)):
					demux = demux[0]
				if isinstance(demux, int) and demux >= 0:
					self._signal_network_reader = SignalDetails.NetworkReader(demux, self._signal_network.update,
						lambda: (self.tsid, self.onid))
			except Exception as error:
				print("[HdsSignalNIT] %s" % error)
		self._notifica()
		self._porneste_citirea()

	# ---- TS ID / ON ID
	def _cere_tsid(self):
		if self._tsid_in_asteptare or self.tsid_stare == "citit" or self.tuner.canal is None:
			return
		generatie = self._generatie_tp
		self.tsid_stare = "se_citeste"
		cod = self.tuner.canal.requestTsidOnid(lambda tsid, onid: self._tsid_onid(generatie, tsid, onid))
		if cod is not None and cod != 0:
			# fără demux liber nucleul refuză pe loc (lib/dvb/dvb.cpp, requestTsidOnid)
			self.tsid_stare = "necitit"
			return
		self._tsid_in_asteptare = True

	def _tsid_onid(self, generatie, tsid, onid):
		self._tsid_in_asteptare = False
		if generatie != self._generatie_tp:
			# răspunsul e pentru un transponder de dinainte: se aruncă (revizia, punctul 16)
			if self.faza == "prins":
				self._cere_tsid()
			return
		if tsid is None or onid is None:
			self.tsid_stare = "necitit"
		else:
			self.tsid, self.onid, self.tsid_stare = int(tsid), int(onid), "citit"
			if self._signal_network_reader is not None:
				self._signal_network.update(SignalDetails.network_info(self._signal_network_reader.sections.values(), self.tsid, self.onid))
		self._notifica()

	# ---- canalele de pe transponder (TRL6)
	def cere_canale(self, cine="web"):
		"""Deschide doua filtre (PAT, SDT actual) pe demuxul canalului brut; un eTimer le citeste fara asteptare
		(_citeste_canalele). Rezultatul vine in stare() (canale, canale_stare) si la ascultatori. Nimic nu se scrie in
		lista de canale. Intoarce (reusit, text)."""
		refuz = self._refuz_pentru(cine)
		if refuz:
			return False, refuz
		if self._refuza_nucleu():
			return False, self._mesaj
		if self.faza != "prins" or (self.tuner.canal is None and not self.din_program):
			return False, _("Canalele se citesc după ce semnalul e recepționat.")
		if self.canale_stare == "se_citeste":
			return True, ""
		self.uita_canalele()
		jeton = self._canale_jeton
		if self.din_program:
			# GSW2 A: tabelele vin de pe demuxul programului de acum (filtre de sectiune in plus, programul nu se opreste)
			demux = demux_program()
		else:
			try:
				demux = self.tuner.canal.reserveDemux()
				if isinstance(demux, (tuple, list)):
					demux = demux[0] if demux else -1
			except Exception as e:
				print("[HdsGasireSemnal] demuxul pentru canale: %s" % e)
				demux = -1
		if not isinstance(demux, int) or demux < 0:
			self._canale_gata(jeton, None, _("Nu am demux liber pentru citirea canalelor. Încearcă din nou."))
			return False, self.canale_mesaj
		lucru = {"sursa": None, "fd": {}, "rest": {}, "tabele": {PID_PAT: TabelCanale(TID_PAT),
			PID_SDT: TabelCanale(TID_SDT)}, "pornit": time.monotonic(), "canal": self._canal_canale()}
		try:
			if self.sursa_canale is not None:
				lucru["sursa"] = self.sursa_canale(demux)
			else:
				from Components.HdsAnalizaFlux import SursaDemux
				lucru["sursa"] = SursaDemux(demux)
			for pid, tid in ((PID_PAT, TID_PAT), (PID_SDT, TID_SDT)):
				fd = lucru["sursa"].sectiuni(pid, tid)
				lucru["fd"][fd], lucru["rest"][fd] = pid, b""
		except Exception as e:
			self._canale_lucru = lucru
			self.uita_canalele()
			self._canale_gata(self._canale_jeton, None, _("Canalele nu se pot citi: %s") % e)
			return False, self.canale_mesaj
		self._canale_lucru = lucru
		self.canale_stare = "se_citeste"
		self._ceas("_ceas_canale", self._citeste_canalele).start(PAS_CANALE_MS, True)
		self._notifica()
		return True, ""

	def _canal_canale(self):
		"""De unde vin tabelele: canalul brut al masurarii, sau programul de acum (modul A, GSW2)."""
		return CANAL_PROGRAM if self.din_program else self.tuner.canal

	def _inchide_filtrele(self, lucru):
		for fd in list(lucru["fd"]):
			try:
				lucru["sursa"].inchide(fd)
			except Exception as e:
				print("[HdsGasireSemnal] filtrul canalelor: %s" % e)
		lucru["fd"].clear()

	def uita_canalele(self):
		"""Transponder nou, oprire sau cedare: filtrele se inchid, lista de dinainte nu mai e a acestui transponder."""
		lucru, self._canale_lucru = self._canale_lucru, None
		if lucru is not None:
			self._inchide_filtrele(lucru)
		if self._ceas_canale is not None:
			self._ceas_canale.stop()
		self._canale_jeton += 1
		self.canale = None
		self.canale_stare = ""
		self.canale_mesaj = self.canale_rezumat = ""

	def _citeste_canalele(self):
		"""Din eTimer: un pas al citirii (_citeste_canalele_pas). O eroare neasteptata (date ciudate in imparte,
		TabelCanale.primeste, rezultat_canale) nu lasa citirea agatata in "se_citeste" cu filtrele deschise: filtrele
		se inchid, temporizatorul se opreste, iar omul vede ca nu s-au putut citi."""
		try:
			self._citeste_canalele_pas()
		except Exception as e:
			print("[HdsGasireSemnal] citirea canalelor: %r" % (e,))
			if self.canale_stare != "se_citeste":
				return  # rezultatul era deja pus (a cazut un ascultator din _notifica): ramane
			self.uita_canalele()
			self._canale_gata(self._canale_jeton, None, _("Canalele nu se pot citi: %s") % e)
			self._notifica()

	def _citeste_canalele_pas(self):
		"""Ce s-a strans in filtre, fara asteptare (filtrele sunt deschise fara blocare), cel mult
		CANALE_CITIRI_PE_PAS citiri pe filtru. Filtrul unui tabel intreg se inchide pe loc."""
		if self._refuza_nucleu():
			return
		lucru = self._canale_lucru
		if lucru is None:
			return
		if self._canal_canale() is not lucru["canal"]:
			# tunerul a fost dat inapoi sau luat din nou pe alt drum (alt slot): tabelele nu mai sunt ale lui
			self.uita_canalele()
			self._notifica()
			return
		from Components.HdsAnalizaFlux import imparte
		eroare = ""
		for fd, pid in list(lucru["fd"].items()):
			tabel = lucru["tabele"][pid]
			for _i in range(CANALE_CITIRI_PE_PAS):
				try:
					buf = lucru["sursa"].citeste(fd)
				except Exception as e:
					eroare = str(e)
					buf = None
				if not buf:
					if buf == b"":
						lucru["rest"][fd] = b""          # tamponul filtrului a fost depasit: se ia de la sectiunea urmatoare
					break
				bucati, lucru["rest"][fd] = imparte(buf, lucru["rest"][fd])
				for s in bucati:
					tabel.primeste(s)
			if tabel.intreg() or eroare:
				try:
					lucru["sursa"].inchide(fd)
				except Exception:
					pass
				del lucru["fd"][fd]
		expirat = time.monotonic() - lucru["pornit"] >= CANALE_TERMEN_S
		if lucru["fd"] and not expirat:
			self._ceas("_ceas_canale", self._citeste_canalele).start(PAS_CANALE_MS, True)
			return
		self._inchide_filtrele(lucru)
		self._canale_lucru = None
		pat, sdt = lucru["tabele"][PID_PAT], lucru["tabele"][PID_SDT]
		if not pat.sectiuni and not sdt.sectiuni:
			mesaj = _("Canalele nu se pot citi: %s") % eroare if eroare else _("Nu a venit niciun tabel de pe transponder "
				"în %d s. Semnalul poate fi prea slab; încearcă din nou.") % int(CANALE_TERMEN_S)
			self._canale_gata(self._canale_jeton, None, mesaj)
		else:
			self._canale_gata(self._canale_jeton, rezultat_canale(pat, sdt), "")
		self._notifica()

	def _canale_gata(self, jeton, rez, mesaj):
		if jeton != self._canale_jeton:
			return
		if rez is None:
			self.canale, self.canale_stare, self.canale_mesaj, self.canale_rezumat = None, "necitit", mesaj, ""
			return
		self.canale = rez["canale"]
		self.canale_stare = "citit"
		self.canale_mesaj = ""
		self.canale_rezumat = rezumat_canale(rez)

	# ---- paza: înregistrări, pagina web
	def _pazeste(self):
		if self._refuza_nucleu():
			return
		acum = time.time()
		inceput = urmatoarea_inregistrare()
		self._inregistrare_la = None
		if inceput is not None and inceput - acum <= INREGISTRARE_OPRIRE_S:
			self._opreste(reda_canalul=True)
			self._mesaj = _("Înregistrarea programată la %s are nevoie de tuner. Măsurarea s-a oprit și canalul a pornit la loc.") % _ora(inceput)
			self._faza("inregistrare_programata")
			self._notifica()
			return
		if inceput is not None and inceput - acum <= INREGISTRARE_ANUNT_S:
			self._inregistrare_la = inceput
		if self.cine == "web" and time.monotonic() - self._ultima_cerere_web > WEB_FARA_CERERE_S:
			self._opreste(reda_canalul=True)
			self._eveniment = _("Măsurarea s-a oprit: pagina web nu mai cere starea.")
			self._notifica()
			return
		self._porneste_paza()

	# ---- standby, coordonatorul
	def _la_standby(self, *argumente):
		if self._program_datorat is not None and _ecran_standby() is not None:
			# canalul datorat după o cedare trece acum la ecranul Standby, nu abia la bătaia pazei: o trezire în mai
			# puțin de o secundă l-ar pierde
			self._pazeste_datoria()
		if not (self.tuner.are_tuner() or self.tuner.asteapta() or self.tuner.am_oprit_canalul or self.din_program):
			return
		self._opreste(reda_canalul=False)
		self._preda_canalul_la_standby()
		self._mesaj = _("Receptorul a intrat în standby și tunerul a fost eliberat. Apasă galben ca să măsori din nou.")
		self._faza("standby")
		self._notifica()

	def _preda_canalul_la_standby(self):
		"""Standby.__init__ a ținut minte canalul de atunci, adică niciunul, fiindcă măsurarea îl oprise
		(Screens/Standby.py:51-57), deci la trezire n-ar porni nimic. Canalul oprit de noi trece la ecranul Standby,
		care îl pornește la trezire (__onClose), iar măsurarea îl uită: altfel, la următoarea măsurare, l-ar pune peste
		canalul ales după trezire. Dacă Standby ține minte alt canal (pornit între timp), rămâne acela.
		Screens.Standby e încărcat de la pornire (mytest.py), deci nu se importă aici: se ia din module. Ecranul
		Standby își pune inStandby înainte să crească contorul care ne cheamă (Standby.py, __onFirstExecBegin)."""
		ecran = _ecran_standby()
		if ecran is None:
			return      # fără ecranul Standby canalul rămâne al măsurării și pornește la oprirea ei
		vechi = self.tuner.uita_canalul()
		if vechi is not None and not getattr(ecran, "prev_running_service", None):
			ecran.prev_running_service = vechi

	def _la_cedare(self, motiv):
		"""Tunerul l-a luat altcineva prin coordonator (ecranul sau pagina „Rotirea antenei”, DAB+, T2-MI). Canalul
		oprit de măsurare nu mai rămâne în LuareTuner: acolo ar sta fără limită (paza se oprește aici, deci nici
		oprirea de la 30 s fără pagină nu mai vine) și ar porni mai târziu, la ieșirea din altă măsurare, peste canalul
		ales între timp. Trece în datoria măsurării și pornește când tunerul se eliberează (verificarea finală,
		Mediu A; ca HdsMotorComenzi.cedeaza, G3)."""
		self._opreste_citirea()
		self._opreste_paza()
		self._goleste()
		self.uita_canalele()
		self._datoreaza(self.tuner.uita_canalul())
		self._mesaj = _("Tunerul a fost cerut de altă funcție a receptorului. Apasă galben ca să măsori din nou.")
		self._ocupat_transmisie = False
		self._faza("ocupat")
		self._notifica()

	# ---- canalul datorat după o cedare
	def _datoreaza(self, ref):
		if ref is None:
			return
		if self._program_datorat is None:
			self._program_datorat = ref
		self._ceas("_ceas_datorie", self._pazeste_datoria).start(PAS_DATORIE_MS, True)

	def _pazeste_datoria(self):
		"""O dată pe secundă cât există canalul datorat (ca HdsMotorComenzi._programulDatorat). Pornește numai când
		tunerul nu mai e ținut de nimeni prin coordonator, nu merge niciun canal și nu e deschis ecranul Standby. Un
		canal pornit între timp rămâne și datoria se stinge; în standby canalul trece la ecranul Standby, care îl
		pornește la trezire (Screens/Standby.py, __onClose)."""
		if self._refuza_nucleu():
			return
		ref = self._program_datorat
		if ref is None:
			return
		nav = _nav()
		if nav is None:
			self._program_datorat = None
			return
		if nav.getCurrentlyPlayingServiceReference() is not None:
			self._program_datorat = None
			print("[HdsGasireSemnal] canalul oprit de masurare ramane oprit: intre timp a pornit alt canal")
			return
		ecran = _ecran_standby()
		if ecran is not None:
			self._program_datorat = None
			if not getattr(ecran, "prev_running_service", None):
				ecran.prev_running_service = ref
			return
		coord = _coordonator()
		if coord is not None and getattr(coord, "detinator", None) is not None:
			self._ceas_datorie.start(PAS_DATORIE_MS, True)
			return
		self._program_datorat = None
		print("[HdsGasireSemnal] tunerul s-a eliberat; canalul oprit de masurare porneste din nou")
		nav.playService(ref)

	def _preia_datoria(self):
		"""Măsurarea ia din nou tunerul (sau se oprește fără canal) înainte să pornească canalul datorat: îl ține
		LuareTuner, care îl pune la loc la oprire ca pe orice canal oprit de ea (ca TunerMotor.tineMinteProgramul).
		Dacă între timp merge alt canal, rămâne acela."""
		ref, self._program_datorat = self._program_datorat, None
		if self._ceas_datorie is not None:
			self._ceas_datorie.stop()
		if ref is None or self.tuner.am_oprit_canalul:
			return
		nav = _nav()
		if nav is not None and nav.getCurrentlyPlayingServiceReference() is None:
			self.tuner.am_oprit_canalul, self.tuner.oldref = True, ref

	# ---- ce se arată
	def _unghi_cerut(self):
		"""Unghiul trimis motorului (din comanda 6E) sau, fara el, cel calculat din locul antenei pentru tinta."""
		m = self._motor
		if m.get("unghi_motor") is not None:
			return m["unghi_motor"]
		la = m.get("la_orbital", -1)
		if (la is None or la < 0) and self.tp is not None and fel_tp(self.tp) == FEL_SATELIT:
			la = self.tp["orbital_position"]
		if la is None or la < 0:
			return None
		return unghi_si_elevatie(la, _loc_antena(self.slot))[0]

	def _text_motor(self):
		m = self._motor
		unghi = self._unghi_cerut()
		if unghi is not None and abs(unghi) > UNGHI_MOTOR_MAXIM:
			# GSW2 D (Octagon .134, 53,0°V: -82,1 si nicio miscare): nu spunem „se roteste” cand de obicei nu se misca
			return _("Motorul a primit unghiul %s, dincolo de cursa lui obișnuită (cel mult aproximativ %d°): de obicei "
				"antena nu se mișcă deloc. Alege un satelit din cursă sau oprește măsurarea.") % (_grade_text(unghi),
				int(UNGHI_MOTOR_MAXIM))
		if m.get("intarziat") or m.get("asteptare_trecuta"):
			return _("Timpul estimat al rotirii a trecut și semnalul nu a venit: se poate ca antena să nu se fi mișcat "
				"(motor fără curent, cablu, limită). Verifică motorul sau oprește măsurarea.")
		prima = {"est": _("Antena se rotește spre est."), "vest": _("Antena se rotește spre vest.")}.get(
			m.get("directie"), _("Antena se rotește."))
		if m.get("de_la_orbital", -1) >= 0 and m.get("secunde_ramase") is not None:
			return prima + " " + _("Mai are aproximativ %s (estimat).") % secundeText(m["secunde_ramase"])
		ramas = _timp_maxim_ramas(self.slot)
		if ramas is not None:
			return prima + " " + _("Poziția de plecare nu e cunoscută: mersul poate ține încă până la %s.") % secundeText(ramas)
		return prima

	def verdict(self):
		return {
			"oprita": _("Măsurare oprită"),
			"fara_tuner": _("Niciun tuner de satelit"),
			"fara_sateliti": _("Niciun satelit configurat"),
			"alocare": _("Se acordează"),
			"ocupat": _("Tunerul e folosit de o transmisie") if getattr(self, "_ocupat_transmisie", False) else
				_("Tunerul e ocupat"),
			"inregistrare": _("Tunerul înregistrează"),
			"inregistrare_programata": _("Urmează o înregistrare"),
			"refuzat": _("Nu se poate acorda"),
			"acord": _("Se acordează"),
			"motor": _("Aștept motorul"),
			"prins": _("Semnal recepționat"),
			"fara_semnal": _("Fără semnal"),
			"pierdut": _("Semnal pierdut"),
			"standby": _("Măsurare oprită"),
		}[self.faza]

	def _varf(self):
		return max(v for t, v in self._varfuri) if self._varfuri else None

	def detalii(self):
		"""Mesajele de sub listă, cel mai important întâi, cel mult DETALII_MAXIM (revizia, punctul 7)."""
		f = self.faza
		lista = []
		scurt, pana_la = self._mesaj_scurt
		if scurt and time.monotonic() < pana_la:
			lista.append(scurt)
		scurt_aratat = bool(lista)
		canal_oprit = _("Canalul s-a oprit cât timp măsori și pornește la loc când ieși.") \
			if self.tuner.am_oprit_canalul and self.tuner.oldref is not None else ""
		if self.din_program:
			canal_oprit = _("Același transponder ca programul de acum: se citește tunerul lui, programul nu se oprește.")
		elif self._program_la_tuner and canal_oprit:
			canal_oprit = _("Programul de acum a rămas fără semnal, deci măsurarea a luat tunerul ca să acordeze din nou. "
				"Programul pornește la loc când oprești.")
		inregistrare = _("La %s începe o înregistrare programată. Măsurarea se oprește singură cu un minut și jumătate înainte.") % _ora(self._inregistrare_la) \
			if self._inregistrare_la is not None else ""
		varf = self._varf()
		text_varf = _("Cea mai bună calitate în ultimele 10 s: %d %%.") % varf if varf is not None else ""
		text_atenuator = _("Nivelul e la maximul tunerului, dar semnalul nu se recepționează: poate fi prea puternic sau o "
			"interferență. Încearcă un atenuator de linie.") if self.prea_puternic() else ""
		fara_lista = _("Satelitul nu are transpondere în lista lui: se măsoară valorile bătute de mână.") \
			if self.extra.get("fara_lista") else ""
		interval = interval_incercare_s(self.tp)
		fel = fel_tp(self.tp)
		if f == "fara_semnal" and fel != FEL_SATELIT:
			lista += [inregistrare, _("Niciun semnal în %d s. Se încearcă singur din nou la fiecare %d s (încercarea %d).") % (
				timp_prindere_s(self.tp), interval, max(1, self.incercari))]
			if self._sistem_acordat is not None:
				lista.append(_("Lista nu spune dacă frecvența e DVB-T sau DVB-T2: încerc pe rând amândouă."))
			if fel == FEL_TERESTRU and alimentare_5v(self.slot) is False:
				lista.append(_("Alimentarea antenei (5 V) e oprită în Setări tuner. O antenă cu amplificator are nevoie de ea."))
			lista.append(text_varf)
			return [x for x in lista if x][:DETALII_MAXIM]
		if f == "fara_tuner":
			lista.append(_("Receptorul nu are niciun tuner de satelit, deci aici nu se poate măsura semnalul."))
		elif f == "fara_sateliti":
			lista.append(_("Tunerul nu are niciun satelit configurat. Configurează antena în „Setări tuner”, apoi revino aici."))
		elif f == "ocupat" and fel != FEL_SATELIT:
			lista.append(self._mesaj or _("Tunerul e folosit de o transmisie în rețea sau de o extensie. Oprește-o, apoi apasă galben."))
		elif f == "inregistrare" and fel != FEL_SATELIT:
			lista.append(_("Tunerul înregistrează acum. Găsirea semnalului merge după terminarea înregistrării."))
		elif f == "ocupat":
			lista.append(self._mesaj or _("Tunerul de satelit e folosit de o transmisie în rețea sau de o extensie. Oprește-o, apoi apasă galben."))
		elif f == "inregistrare":
			lista.append(_("Tunerul de satelit înregistrează acum. Găsirea semnalului merge după terminarea înregistrării."))
		elif f in ("inregistrare_programata", "standby"):
			lista.append(self._mesaj)
		elif f == "refuzat":
			lista.append(self._mesaj)
			if self._motor_la_refuz:
				lista.append(_("Antena poate fi încă în mișcare spre satelitul de dinainte."))
		elif f == "alocare":
			lista.append(canal_oprit)
		elif f == "acord":
			lista += [inregistrare, fara_lista, canal_oprit]
			if self.extra.get("sarite"):
				lista.append(_text_sarite(self.extra["sarite"]))
		elif f == "motor":
			lista.append(self._text_motor())
			if self._tp_dupa_motor is not None:
				lista.append(_("Se acordează după ce antena se oprește."))
			else:
				lista.append(_("Cifrele sunt din timpul mersului. Verdictul vine după ce antena se oprește."))
		elif f == "prins":
			lista += [inregistrare, self._text_retea(), text_varf, canal_oprit]
		elif f == "fara_semnal":
			if self.din_program:
				lista += [inregistrare, text_atenuator, _("Programul de acum nu are semnal. Mișcă antena încet; dacă semnalul "
					"nu vine în %d s, măsurarea ia tunerul ca să acordeze din nou.") % self._interval_reacord(), text_varf]
			else:
				lista += [inregistrare, text_atenuator, fara_lista,
					_("Niciun semnal în %d s. Se încearcă singur din nou la fiecare %d s (încercarea %d). Mișcă antena încet.") % (
						timp_prindere_s(self.tp), interval, max(1, self.incercari)),
					text_varf]
		elif f == "pierdut":
			if self.din_program:
				pierdut = _("Programul de acum a pierdut semnalul. Mișcă antena încet; dacă semnalul nu revine în %d s, "
					"măsurarea ia tunerul ca să acordeze din nou.") % self._interval_reacord()
			else:
				pierdut = _("Semnalul s-a pierdut. Se încearcă din nou la fiecare %d s.") % self._interval_reacord()
			lista += [inregistrare, text_atenuator, pierdut, text_varf]
		lista = [x for x in lista if x]
		motiv_departe_, text_departe_ = getattr(self, "_departe", ("", ""))
		# satelitul departat, acordat fara intrebare (ANT0712A): de ce semnalul poate lipsi, pe locul de dupa randul
		# principal al fazei (si dupa randul scurt, cat se vede); in mersul motorului, pentru "cursa" spune deja
		# _text_motor acelasi lucru
		if (text_departe_ and f in ("acord", "motor", "fara_semnal")
				and not (f == "motor" and motiv_departe_ == "cursa") and fel_tp(self.tp) == FEL_SATELIT):
			lista.insert(min(len(lista), 2 if scurt_aratat else 1), text_departe_)
		rez = lista[:DETALII_MAXIM]
		extra = []
		referinta_afisata = False
		if SignalDetails.enabled("hds_semnal_referinta") and self.blocat:
			threshold = SignalDetails.reference(self._signal_driver)
			if threshold is not None:
				measured = self.calitate_db
				text = _("Ideal Es/N0: %.2f dB") % threshold
				if isinstance(measured, (int, float)) and 0 < measured < 10000:
					text = _("Measured SNR: %.2f dB; ") % (measured / 100.0) + text
					margin = self._rezerva().get("margin_db")
					if margin is not None:
						text += "; " + _("Margin above the ideal DVB-S2 threshold: %+.2f dB") % margin
				extra.append(text)
				referinta_afisata = True
		if SignalDetails.enabled("hds_semnal_istoric"):
			extra.append(_("Last minute: %s; peak: %s%%") %
				(self._signal_history.graph(time.monotonic()), self._signal_history.peak if self._signal_history.peak is not None else "?"))
		if SignalDetails.enabled("hds_semnal_retea") and self._signal_network:
			name = str(self._signal_network.get("name") or self._signal_network.get("network_id"))
			text = _("NIT: %s") % (name if len(name) <= 32 else name[:31] + "\u2026")
			if self._signal_network.get("orbital_position") is not None:
				text += "; " + text_pozitie(self._signal_network["orbital_position"])
			extra.append(text)
		if len(extra) > DETALII_MAXIM:
			extra = [extra[0] + "; " + "; ".join(extra[DETALII_MAXIM:])] + extra[1:DETALII_MAXIM]
		rezultat = rez[:max(0, DETALII_MAXIM - len(extra))] + extra
		if self.faza in ("prins", "pierdut") and fel_tp(self.tp) == FEL_SATELIT:
			rezerva = self._textRezerva(referinta_afisata)
			if rezultat:
				rezultat[0] += ". " + rezerva
			else:
				rezultat.append(rezerva)
		return rezultat

	def mod(self):
		if self.din_program and self.faza in FAZE_CU_CITIRE:
			return "program"
		if self.tuner.are_tuner() or self.tuner.asteapta():
			return "tuner"
		return ""

	def mod_text(self):
		mod = self.mod()
		if mod == "program":
			return _("Transponderul programului de acum: măsurarea citește tunerul lui, iar imaginea și sunetul merg mai "
				"departe.")
		if mod == "tuner" and self.tuner.am_oprit_canalul and self.tuner.oldref is not None:
			if self._program_la_tuner:
				return _("Programul de acum a rămas fără semnal: măsurarea a luat tunerul ca să acordeze din nou, iar "
					"programul pornește la loc când oprești măsurarea.")
			return _("Alt transponder decât al programului de acum: măsurarea a luat tunerul, iar programul e oprit până "
				"oprești măsurarea.")
		if mod == "tuner":
			return _("Măsurarea are tunerul ei; programul de acum nu e oprit.")
		return ""

	def prea_puternic(self):
		"""Semnul de semnal prea puternic sau de interferenta (intrare_prea_puternica), pentru acum."""
		return intrare_prea_puternica(self.faza, getattr(self, "_plafon_din", None), time.monotonic())

	def _calitate_db_tc(self):
		if fel_tp(self.tp) == FEL_SATELIT or not isinstance(self.calitate_db, int):
			return None
		return round(self.calitate_db / 100.0, 1)

	def _rezerva(self):
		from Components.HdsRezervaSemnal import store
		if not self.tp or fel_tp(self.tp) != FEL_SATELIT:
			return {}
		info = store().info(self.tp, la_suta(self.calitate), self.calitate_db)
		threshold = SignalDetails.reference(self._signal_driver) if self.blocat else None
		info["ideal_db"] = threshold
		info["margin_db"] = round(info["db"] - threshold, 2) if info.get("db") is not None and threshold is not None else None
		return info

	def _textRezerva(self, referinta_afisata=False):
		info = self._rezerva()
		parts = []
		if info.get("db") is not None and not referinta_afisata:
			parts.append(_("Signal quality: %.2f dB") % info["db"])
		if info.get("margin_db") is not None and not referinta_afisata and SignalDetails.enabled("hds_semnal_referinta"):
			parts.append(_("Margin above the ideal DVB-S2 threshold: %+.2f dB") % info["margin_db"])
		if info.get("last_loss_percent") is not None:
			parts.append(_("Last signal loss followed a reading of %d%%; current margin: %+d percentage points") %
				(info["last_loss_percent"], info["margin_percent"] or 0))
		parts.append(_("BER 0 means reception above the threshold, not maximum signal quality."))
		return ". ".join(parts)

	def _text_retea(self):
		if self.tsid_stare != "citit":
			return ""
		tsid_asteptat, onid_asteptat = self.extra.get("tsid", -1), self.extra.get("onid", -1)
		if onid_asteptat is None or onid_asteptat < 0:
			return ""
		if self.onid != onid_asteptat:
			return _("ON ID %d, iar în lista satelitului e %d. Antena poate fi pe alt satelit.") % (self.onid, onid_asteptat)
		if tsid_asteptat is None or tsid_asteptat < 0 or self.tsid != tsid_asteptat:
			return ""
		return _("Rețea confirmată: TS ID și ON ID sunt cele din lista satelitului.")

	def _text_id(self, valoare):
		if self.tsid_stare == "citit":
			return str(valoare)
		if self.tsid_stare == "se_citeste":
			return _("se citește")
		if self.tsid_stare == "necitit":
			return _("necitit")
		return ""

	def _text_antena(self):
		if self.tp is None:
			return ""
		if fel_tp(self.tp) == FEL_TERESTRU:
			return _("terestră (DVB-T/T2)")
		if fel_tp(self.tp) == FEL_CABLU:
			return _("cablu (DVB-C)")
		m = self._motor
		if self.faza == "motor" and m.get("la_orbital", -1) >= 0:
			return "%s %s" % (_("spre"), text_pozitie(m["la_orbital"]))
		if self.faza == "motor":
			return _("se rotește")
		return text_pozitie(self.tp["orbital_position"])

	def stare(self):
		"""Starea ca dicționar simplu (numere și texte, nimic din enigma), pentru ecran și pentru web."""
		citeste = self.faza in FAZE_CU_CITIRE
		varf = self._varf()
		motor = dict(self._motor) if self._motor else {}
		detalii = self.detalii()
		return {
			"faza": self.faza,
			"verdict": self.verdict(),
			"detalii": detalii,
			"eveniment": self._eveniment,
			"detinator": self.cine,
			"slot": self.slot,
			"tp": dict(self.tp) if self.tp else None,
			"tp_text": text_transponder(self._tp_acordat()) if self.tp else "",
			# GST7: felul tunerului masurat (S, T, C) si, la terestru, alimentarea antenei din Setari tuner
			"fel": fel_tp(self.tp) if self.tp else "",
			"alimentare_5v": alimentare_5v(self.slot) if self.tp and fel_tp(self.tp) == FEL_TERESTRU else None,
			"pozitie_text": self._text_antena(),
			# pe ecran si in web: 0 fara semnal prins, ca in bara de informatii (SEM 0.7.5)
			"nivel_brut": self.nivel_afisat if citeste else None,
			"calitate_bruta": self.calitate if citeste else None,
			"nivel_la_suta": la_suta(self.nivel_afisat) if citeste else None,
			"calitate_la_suta": la_suta(self.calitate) if citeste else None,
			"calitate_db": self._rezerva().get("db") if citeste else None,
			"rezerva_semnal": self._rezerva() if citeste else {},
			# GST7: la terestru si cablu, calitatea in dB cand tunerul o da (sutimi de dB din frontend.cpp); altfel None
			"calitate_db_tc": self._calitate_db_tc() if citeste else None,
			"ber": self.ber if citeste else None,
			"blocat": bool(self.blocat) if citeste else False,
			"stare_tuner": self.stare_tuner if citeste else "",
			"varf_calitate_10s": varf,
			"istoric_60s": self._signal_history.values(time.monotonic()) if SignalDetails.enabled("hds_semnal_istoric") else [],
			"varf_sesiune": self._signal_history.peak if SignalDetails.enabled("hds_semnal_istoric") else None,
			"referinta_db": SignalDetails.reference(self._signal_driver) if SignalDetails.enabled("hds_semnal_referinta") else None,
			"retea_nit": dict(self._signal_network) if SignalDetails.enabled("hds_semnal_retea") else {},
			# nivelul sta la plafonul driverului si tunerul nu prinde: poate fi prea puternic (sfatul e in detalii)
			"prea_puternic": self.prea_puternic() if citeste else False,
			"incercari": self.incercari,
			"secunde": int(time.monotonic() - self._t_acord) if citeste else 0,
			"motor": motor,
			"motor_text": self._text_motor() if self.faza == "motor" else "",
			"acord_dupa_motor": self._tp_dupa_motor is not None,
			"tsid": self.tsid if self.tsid_stare == "citit" else None,
			"onid": self.onid if self.tsid_stare == "citit" else None,
			"tsid_text": self._text_id(self.tsid),
			"onid_text": self._text_id(self.onid),
			"tsid_asteptat": self.extra.get("tsid", -1),
			"onid_asteptat": self.extra.get("onid", -1),
			# TRL6: canalele de pe transponder, citite la cerere (cere_canale)
			"canale": [dict(c) for c in self.canale] if self.canale is not None else None,
			"canale_stare": self.canale_stare,
			"canale_mesaj": self.canale_mesaj,
			"canale_rezumat": self.canale_rezumat,
			"canale_se_pot_citi": self.faza == "prins",
			"canal_oprit": bool(self.tuner.am_oprit_canalul),
			# GSW2: "program" = transponderul programului de acum, citit din tunerul lui (programul merge); "tuner" =
			# masurarea are tunerul ei; "" = nimic (oprita, refuz)
			"mod": self.mod(),
			"mod_text": self.mod_text(),
			"canal_datorat": self._program_datorat is not None,
			"iesirea_opreste_antena": self.iesirea_opreste_antena(),
		}


def _timp_maxim_ramas(slot):
	"""Cât mai poate merge motorul după nucleu (mrt din sec.cpp minus cât a trecut), în secunde, sau None."""
	try:
		from enigma import eDVBSatelliteEquipmentControl
		sec = eDVBSatelliteEquipmentControl.getInstance()
		maxim = int(sec.hdsRotorSeconds(slot))
		trecut = int(sec.hdsRotorElapsedMs(slot))
	except (ImportError, AttributeError):
		return None
	if maxim <= 0 or trecut < 0:
		return None
	return max(0, maxim - trecut // 1000)


_masurare = None


def masurare():
	"""Măsurarea unică a procesului (ecranul și web-ul o împart)."""
	global _masurare
	if _masurare is None:
		_masurare = Masurare()
	return _masurare
