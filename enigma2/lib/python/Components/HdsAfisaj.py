# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAfisaj.py: afisajul din fata al receptorului (4 cifre de 7 segmente): ce arata, in ce ordine si cat.
#
# Driverul (Viper 4K V20, FD650 prin firedtv.ko): /dev/dbox/oled0 e legatura udev spre dispozitivul misc oled0. Fiecare
# octet scris aprinde pe pozitia lui o forma fixa din tabela driverului; octetii ii da Components/HdsAfisajLitere.py
# (octeti()), dupa tabelul nostru de litere. Se scriu mereu 4 octeti (o pozitie nescrisa nu ramane goala), niciodata
# „:” (un sir cu „:” nu se afiseaza deloc). In asteptare, Components/HdsStandbyTv.py scrie „off” in
# /proc/stb/hdmi/output; inainte scrie in /proc/stb/power/vfd „1” cand asteptarea arata ceva (arataInAsteptare), ca
# driverul sa lase afisajul aprins, si „0” la „nimic” (driverul goleste afisajul si nu mai primeste texte pana la „on”).
# La iesirea din asteptare ultimul sir se uita, deci textul se scrie din nou dupa „on”. Calea se poate schimba cu
# HDS_AFISAJ_DISPOZITIV (emulatorul scrie intr-un fisier).
#
# Ce arata (config.hds_afisaj):
#   - lista: lista de rotire, alegeri din Components/HdsAfisajDate.py („grupa.nume:format”), fiecare cu durata ei
#     („@secunde”; 0 = automat: 5 s un text care incape, cat tine derularea unul lung) si, optional, cu eticheta scurta
#     inainte („+e”, 1 s). O alegere fara valoare acum (nu se inregistreaza, nu e radio) se sare; cand nicio alegere
#     nu are valoare, afisajul arata ora. O singura alegere in lista sta pe afisaj; un text lung trece pana iese si reia.
#   - evenimente: mesajele scurte care trec in fata listei (volumul, mut, cifrele tastate, canalul nou, REC, USB,
#     semnalul pierdut, pornirea interfetei), fiecare cu formatul ales; in asteptare nu se arata.
#   - asteptare: ora, ora si data pe rand, ora si urmatoarea inregistrare, sau nimic.
#   - viteza derularii, luminozitatea (ziua si noaptea, cu orele noptii) si textul tau.
# Setarea veche „functionare” (ora, numarul canalului, nimic), salvata, trece o data in lista (initConfig).
#
# Modul „Personaj” (Components/HdsAfisajPersonaj.py, config.hds_afisaj.personaj*): ochi si o gura desenate din segmente.
# O expresie trece ca un mesaj scurt cu sursa „personaj”, la evenimente (pornirea, asteptarea, zap-ul, semnalul pierdut,
# eroarea, inregistrarea, volumul, noaptea) si la intamplare; un mesaj scurt adevarat are intaietate, iar dupa expresie
# afisajul revine la ce arata, ca dupa orice mesaj. Planificarea o face HdsAfisajPersonaj.Personaj, pe acelasi ceas.
#
# FIRUL: un singur eTimer, pe firul enigma2. La fiecare pas: cadrul urmator al desenului (calculat o data, cand se
# schimba valoarea), o scriere de 4 octeti numai cand difera de ultima, apoi ceasul se pune pana la urmatoarea
# schimbare (cadrul urmator, sfarsitul alegerii, reimprospatarea valorii, cel mult DORMI_MAXIM_S). Valorile se citesc
# numai pentru alegerea aratata acum si cel mult cu perioada din catalog; citirile de disc (Lucru) merg pe un fir
# separat, iar afisajul ia rezultatul la pasul urmator. Nimic nu se scrie pe eMMC: setarile se salveaza numai din
# seteaza() (ecranul si pagina web, la OK). Numarul canalului se numara o data pe zap, numai cand lista il foloseste,
# pe lista C++ a buchetului (cel mult MAX_CANALE_NUMARATE intrari); o lista care nu e buchet nu se numara deloc.
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC il folosesc direct.

import _thread
import errno
import os
import sys
import threading
import time

try:
	from Components import HdsAfisajLitere as L
	from Components import HdsAfisajDate as D
	from Components import HdsAfisajPersonaj as P
except ImportError:     # probele de pe PC incarca modulele singure
	import HdsAfisajLitere as L
	import HdsAfisajDate as D
	import HdsAfisajPersonaj as P

DISPOZITIV = os.environ.get("HDS_AFISAJ_DISPOZITIV") or "/dev/dbox/oled0"
LUMINOZITATE = "/proc/stb/lcd/oled_brightness"
# primul Viper 4K (V10, driverul hi-dvb.ko): luminozitatea e in /proc/stb/fp/oled_brightness, iar lcd/oled_brightness
# si power/vfd lipsesc
LUMINOZITATE_FP = "/proc/stb/fp/oled_brightness"
LATIME = L.LATIME
GOL = " " * LATIME
MAX_CANALE_NUMARATE = 5000
MAX_LISTA = 24

LISTA_IMPLICITA = "ceas.ora:24"
# mesajele pornite implicit: volumul, mutul, cifrele tastate, canalul nou (numarul, apoi numele derulat), antena care se
# roteste, inregistrarea care porneste, cautarea canalelor si actualizarea imaginii (procentul)
EVENIMENTE_IMPLICITE = ("evenimente.volum:n,evenimente.mut:mut,evenimente.cifre:cifre,evenimente.zap:numar_nume,"
	"evenimente.motor:sageti_grade,evenimente.rec:rec,evenimente.cautare:pr,evenimente.actualizare:upd")
ORA = "ceas.ora:24"
ASTEPTARE = ("ora", "ora_data", "rec", "stins")
ASTEPTARE_IMPLICIT = "ora"
ALEGERE_ASTEPTARE = {"ora": "asteptare.ora:24", "ora_data": "asteptare.ora_data:alternat",
	"rec": "asteptare.rec:alternat", "stins": "asteptare.stins:gol"}
# alegerile de dinainte de lista de rotire: raman pentru setarile salvate si pentru scripturi (?functionare=)
FUNCTIONARE = ("ora", "canal", "stins")
FUNCTIONARE_IMPLICIT = "ora"
LISTA_DIN_FUNCTIONARE = {"ora": "ceas.ora:24", "canal": "canal.numar:dreapta", "stins": "texte.nimic:gol"}
VITEZE = ("200", "300", "450", "600")
VITEZA_IMPLICITA = "300"
DURATE = (0, 2, 3, 5, 8, 10, 15, 30)       # secunde; 0 = automat
DURATA_FIXA_S = 5.0          # automat, pentru un text care incape
DURATA_BUCLA_S = 4.0         # automat, cel putin atat pentru inel, sageti, alternat
ETICHETA_MS = 1000
MESAJ_S = 3.0
CIFRE_S = 3.5                # cifrele tastate raman atat dupa ultima cifra (ca fereastra NumberZap)
CIFRE_DUPA_OK_S = 1.0        # dupa OK cifrele raman pana la zap (evStart le incheie), cel mult atat
MOTOR_ASTEAPTA_S = 5.0       # dupa un zap, cat se urmareste daca porneste antena cu motor
MOTOR_PAS_S = 1.0            # cat merge antena: starea ei, o data pe secunda
MOTOR_MESAJ_S = 2.0          # mesajul antenei tine atat dupa ultima stare „se misca”
DORMI_MAXIM_S = 60.0
TOLERANTA_S = 0.005          # un pas venit cu atat mai devreme (rotunjirea ceasului) conteaza ca la timp
# Luminozitatea FD650: valoarea hex se imparte la 37. Prima treapta este 37 (25 hex), deci ramane aprinsa.
# Treptele salvate 2-7 isi pastreaza valorile; stingerea are acum o alegere separata.
TREPTE_LUMINA = ("25", "4a", "6f", "de", "103", "128", "21e")
# Qviart DUAL 4K (masina dagsmv200, MACHINEBUILD dual; FD650 prin hi_keyled.ko, scris de hi_drv_intf.ko din
# dags-dvb-modules 20230818). Nu are /dev/dbox/oled0. Citit in driver: /dev/dbox/lcd0 primeste NUMAI scrieri de exact
# 5 octeti „HH:MM” (H 0-23, M 0-59) si atunci arata ora; orice alt text e ignorat fara eroare. Ora scrisa ultima data
# (g_LcdTimeH/M) e cea pe care driverul o da microcontrolerului pentru oprirea completa, dar numai la ioctl-ul 0x123456
# pe lcd0, pe care nu-l trimite nici enigma2 al nostru, nici alte imagini: efectul asupra „00:00” de dupa oprire e neprobat.
# /proc/progress (procentul
# pornirii, Tools/Profile.py) deseneaza „Ld”+procent pana la prima ora scrisa: „Ld99” ramas pe afisaj. Deci pe acest
# model afisajul arata numai ora (ca alte imagini, cu tema afisajului de 7 segmente), scrisa iar la DAGS_REIMPROSPATARE_S.
MASINI_DAGS = ("dual", "dagsmv200")
DISPOZITIV_DAGS = "/dev/dbox/lcd0"
DAGS_REIMPROSPATARE_S = 10.0
# /proc/stb/lcd/oled_brightness pe dagsmv200: valoare hex; driverul cunoaste numai aceste sapte valori (treptele FD650
# 1-7), „0” stinge; orice alta valoare e ignorata (din TREPTE_LUMINA numai 25 si 21e ar fi mers). Neprobat pe aparat.
TREPTE_LUMINA_DAGS = ("25", "51", "76", "102", "127", "153", "178")
# V10: nodul din fp citeste un numar zecimal ("level=%d" in hi-dvb.ko), 0-255 ca la lib/gdi/lcd.cpp; treptele
# luminii pe V10 se probeaza pe aparat
TREPTE_LUMINA_FP = ("1", "42", "84", "127", "169", "212", "255")
# LCD color: treptele 2-7 pastreaza rotunjirea folosita de API-ul LCD.
TREPTE_LUMINA_COLOR = ("1", "42", "85", "128", "170", "212", "255")
LUMINA_NESCHIMBATA = "neschimbat"
LUMINA_OPRITA = "oprit"
NOAPTE_LA_FEL = "la_fel"
ORE_NOAPTE_DE_LA = ("18", "19", "20", "21", "22", "23", "0")
ORE_NOAPTE_PANA_LA = ("5", "6", "7", "8", "9")
NOAPTE_DE_LA_IMPLICIT = "22"
NOAPTE_PANA_LA_IMPLICIT = "7"
MAX_TEXT = 60
MINUTAR_MINUTE = (0, 1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120)
CRONOMETRU = ("porneste", "opreste", "zero")
RENUMARARE_S = 30.0          # pagina web: numarul canalului numarat din nou cel mult atat de des

# deschiderea dispozitivului: fara blocare si fara terminal de control (steagurile lipsesc pe PC, in probe)
_DESCHIDERE = os.O_WRONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0)

# id-urile care cer numarul canalului (numararea trece prin buchet: numai cand trebuie)
_CER_NUMARUL = ("canal.numar", "canal.numar_nume", "canal.cate")
# mesajele canalului de dinainte, incheiate la zap
_SE_INCHEIE_LA_ZAP = ("evenimente.cifre", "evenimente.zap", "evenimente.fara_semnal")
# evenimentele serviciului dupa care informatiile lui (imaginea, sunetul, emisiunea) se citesc din nou
_EV_INFO = ("evUpdatedInfo", "evUpdatedEventInfo", "evVideoSizeChanged", "evVideoFramerateChanged",
	"evVideoProgressiveChanged", "evVideoGammaChanged")
# mesajele scurte care sunt si evenimente ale personajului (expresia trece dupa mesaj, cand mesajul e ales)
_PERSONAJ_LA_MESAJ = {"evenimente.pornire": "pornire", "evenimente.eroare": "eroare", "evenimente.rec": "rec",
	"evenimente.volum": "volum", "evenimente.mut": "mut"}
# evenimentele unei inregistrari care a esuat; dupa unul, sfarsitul inregistrarii nu mai aduce zambetul
_REC_ESUAT = ("evRecordFailed", "evRecordWriteError", "evRecordAborted")
REC_ESUAT_S = 120.0


def N_(text):
	return text


# mesajele lui skin.alegeAfisaj (in skin.py sunt siruri simple, nemarcate), traduse aici la afisare: _(mesaj_tema)
N_("Tema de afisaj nu este instalata.")
N_("Tema de afisaj nu poate fi citita.")
N_("Tema de afisaj se aplica la repornirea interfetei.")


# Numai controale cu valori cunoscute, sub cele doua directoare ale panoului. Nu se creeaza noduri.
_LED_DESCRIERI = (
	("ledpowercolor", N_("Culoarea LED-ului la funcționare"), "culoare"),
	("ledstandbycolor", N_("Culoarea LED-ului în așteptare"), "culoare"),
	("ledsuspendledcolor", N_("Culoarea LED-ului la oprire completă"), "culoare"),
	("power4x7on", N_("Afișajul la funcționare"), "pornit"),
	("power4x7suspend", N_("Afișajul la oprire completă"), "pornit"),
)
# power4x7*: alimentarea afisajului de 4 cifre (Octagon SF8008, Uclan Ustym 4K PRO, aceeasi placa), nu un LED. Driverul
# primeste „on” / „off” si se citeste „1” / „0”: un „1” scris il lasa pe 0 (probat pe un SF8008), deci scrierea trece
# prin _scrie4x7. power4x7standby nu e setare: urmeaza alegerea „In asteptare” (aprins cand asteptarea arata ceva, stins
# la „nimic”), ca /proc/stb/power/vfd pe Viper 4K. Driverul il tine pe 0 de la pornire, iar fara el afisajul ramanea
# negru in standby cu „Ora” aleasa (Ustym 4K PRO pe 0.7.3).
NODURI_4X7_ASTEPTARE = ["/proc/stb/fp/power4x7standby", "/proc/stb/lcd/power4x7standby"]
_ASTEPTARE_SCRISE = {}
LED_CONTROALE = tuple("led_%s_%s" % (dosar, nume)
	for dosar in ("fp", "lcd") for nume, _titlu, _fel in _LED_DESCRIERI)
LED_NODURI = {"led_%s_%s" % (dosar, nume): "/proc/stb/%s/%s" % (dosar, nume)
	for dosar in ("fp", "lcd") for nume, _titlu, _fel in _LED_DESCRIERI}
_LED_DATE = {"led_%s_%s" % (dosar, nume): (titlu, fel)
	for dosar in ("fp", "lcd") for nume, titlu, fel in _LED_DESCRIERI}
_LED_SCRISE = {}
_LED_ERORI = set()
# Familia „ledpowercolor” (driverul HiSilicon al producatorului: Amiko Viper 4K V10, hi-dvb.ko; Octagon SF8008 / MINI,
# Uclan Ustym 4K PRO, Qviart DUAL 4K si placile lor): ledul din fata arata NUMAI culoarea din /proc/stb/fp/ledpowercolor;
# ledstandbycolor nu e luata singura in standby, iar ledsuspendledcolor merge la oprirea completa (microcontrolerul).
# Ca in OE-Alliance (aceleasi masini), in standby se scrie in ledpowercolor culoarea „în așteptare”, iar la iesire cea „la
# funcționare” (Wlad, forum 948 #2172: pe V10 ledul nu-si schimba culoarea in standby). Culorile au nume (1 albastru,
# 2 rosu, 3 violet; pe DUAL numai albastru), iar din fabrica, ca in OE-Alliance: albastru la functionare, violet in
# asteptare, rosu la oprirea completa. Cu „Neschimbată” aleasa la functionare, culoarea citita la intrarea in standby se
# pune la loc (tinuta in LED_PUTERE_SALVAT, tmpfs: si dupa o repornire a interfetei in standby).
MASINI_LED_PUTERE = ("viper4k", "sf8008", "sf8008m", "ustym4kpro", "ustym4ks2ottx", "beyonwizv2", "dual", "dagsmv200",
	"sfx6008", "sx88v2", "sx888")
MASINI_LED_ALBASTRU = ("dual", "dagsmv200")     # panoul are numai albastru
LED_IMPLICIT_FAMILIE = {"led_fp_ledpowercolor": "1", "led_fp_ledstandbycolor": "3", "led_fp_ledsuspendledcolor": "2"}
LED_PUTERE_SALVAT = "/tmp/hds-led-putere"
_LED_STANDBY_LEGAT = []


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsAfisaj] %s" % text)


def satfinderScena(masurare=None):
	"""Sursa Satfinder a panoului color, din masurarea deja pornita pe TV sau web."""
	if masurare is None:
		GS = sys.modules.get("Components.HdsGasireSemnal")
		if GS is None:
			return None
		masurare = GS._masurare
	if masurare is None or masurare.faza not in ("acord", "motor", "prins", "fara_semnal", "pierdut"):
		return None
	st = masurare.stare()
	return dict(pagina="satfinder", titlu=_("Găsire semnal"),
		calitate=st.get("calitate_la_suta"), nivel=st.get("nivel_la_suta"),
		blocat=bool(st.get("blocat")), detaliu=st.get("tp_text", ""))


# ---------------------------------------------------------------- lista de rotire

class Intrare(object):
	"""O alegere din lista de rotire: data, formatul, durata (secunde, 0 = automat) si eticheta scurta inainte."""
	__slots__ = ("d", "f", "durata", "eticheta")

	def __init__(self, d, f, durata=0, eticheta=False):
		self.d = d
		self.f = f
		self.durata = durata
		self.eticheta = eticheta

	def id(self):
		return D.idAlegere(self.d, self.f)

	def text(self):
		t = self.id()
		if self.durata:
			t += "@%d" % self.durata
		if self.eticheta:
			t += "+e"
		return t

	def __eq__(self, alt):
		return isinstance(alt, Intrare) and self.text() == alt.text()

	def __ne__(self, alt):
		return not self.__eq__(alt)

	__hash__ = None


def durataPotrivita(durata):
	"""Cea mai apropiata durata dintre DURATE."""
	try:
		durata = int(durata)
	except (TypeError, ValueError):
		return 0
	return min(DURATE, key=lambda x: (abs(x - durata), -x))


def _parteLista(parte):
	"""„grupa.nume:format@durata+e” -> Intrare sau None."""
	parte = parte.strip()
	eticheta = parte.endswith("+e")
	if eticheta:
		parte = parte[:-2]
	alegerea, _sep, durata = parte.partition("@")
	d, f = D.alegere(alegerea)
	if d is None or d.grupa in (D.GRUPA_EVENIMENTE, D.GRUPA_ASTEPTARE):
		return None
	return Intrare(d, f, durataPotrivita(durata) if durata else 0, eticheta and D.areEticheta(d, f))


def citesteLista(text):
	"""Lista de rotire din textul salvat; ce nu se mai cunoaste se sare."""
	rez = []
	for parte in (text or "").split(","):
		if not parte.strip():
			continue
		i = _parteLista(parte)
		if i is not None:
			rez.append(i)
		if len(rez) >= MAX_LISTA:
			break
	return rez


def scrieLista(intrari):
	return ",".join(i.text() for i in intrari)


def valideazaLista(text):
	"""(lista, None) sau (None, mesajul) pentru un text venit din ecran sau din web: o alegere necunoscuta nu schimba
	nimic."""
	rez = []
	for parte in (text or "").split(","):
		if not parte.strip():
			continue
		i = _parteLista(parte)
		if i is None:
			return None, _("Alegerea „%s” nu există.") % parte.strip()[:40]
		rez.append(i)
	if len(rez) > MAX_LISTA:
		return None, _("Lista de rotire poate avea cel mult %d alegeri.") % MAX_LISTA
	return rez, None


def citesteEvenimente(text):
	"""{id data: Format} pentru mesajele scurte alese."""
	rez = {}
	for parte in (text or "").split(","):
		d, f = D.alegere(parte.strip())
		if d is not None and d.grupa == D.GRUPA_EVENIMENTE:
			rez[d.id] = f
	return rez


def valideazaEvenimente(text):
	rez = {}
	for parte in (text or "").split(","):
		if not parte.strip():
			continue
		d, f = D.alegere(parte.strip())
		if d is None or d.grupa != D.GRUPA_EVENIMENTE:
			return None, _("Alegerea „%s” nu există.") % parte.strip()[:40]
		rez[d.id] = f
	return rez, None


def scrieEvenimente(evenimente):
	"""Textul salvat, in ordinea catalogului (ca doua salvari la fel sa dea acelasi text)."""
	return ",".join(D.idAlegere(d, evenimente[d.id]) for d in D.CATALOG if d.id in evenimente)


def textDurata(durata):
	if not durata:
		return _("automat")
	return _("%d s") % durata


# ---------------------------------------------------------------- setarile

def alegeriFunctionare():
	return [("ora", _("Ora")), ("canal", _("Numărul canalului")), ("stins", _("Nimic (afișaj stins)"))]


def alegeriAsteptare():
	return [("ora", _("Ora")), ("ora_data", _("Ora și data, pe rând")), ("rec", _("Ora și următoarea înregistrare")),
		("stins", _("Nimic (afișaj stins)"))]


def alegeriViteza():
	return [("200", _("Repede")), ("300", _("Normală")), ("450", _("Încet")), ("600", _("Foarte încet"))]


def alegeriLuminozitate():
	return [(LUMINA_NESCHIMBATA, _("Neschimbată")), (LUMINA_OPRITA, _("Oprit"))] + [
		(str(i), _("Treapta %d din 7") % i) for i in range(1, 8)]


def alegeriLuminozitateNoapte():
	return [(NOAPTE_LA_FEL, _("La fel ca ziua")), (LUMINA_OPRITA, _("Oprit"))] + [
		(str(i), _("Treapta %d din 7") % i) for i in range(1, 8)]


def _masina():
	"""Masina receptorului (SystemInfo machinebuild, din regulile imaginii: „viper4k”), sau „” cand nu se stie (PC-ul
	probelor)."""
	try:
		from Components.SystemInfo import SystemInfo
		m = SystemInfo.get("machinebuild")
		if m and m != "unknown":
			return str(m).lower()
	except Exception:
		pass
	return ""


def familieLedPutere():
	"""True pe masinile la care ledul arata numai /proc/stb/fp/ledpowercolor (MASINI_LED_PUTERE)."""
	return _masina() in MASINI_LED_PUTERE


def tineCipAprins():
	"""Panoul acestei familii poate ramane blocat dupa oprirea alimentarii lui.
	In standby golim textul; cipul ramane alimentat pana la trezire.
	"""
	return _masina() in ("novaler4kpro", "multiboxpro")


def ledImplicit(cheie):
	"""Valoarea din fabrica a unui control LED: pe familia ledpowercolor albastru la functionare, violet in asteptare si
	rosu la oprirea completa (ca in OE-Alliance), altfel „Neschimbată” (nimic scris)."""
	m = _masina()
	if m in MASINI_LED_PUTERE and m not in MASINI_LED_ALBASTRU:
		return LED_IMPLICIT_FAMILIE.get(cheie, LUMINA_NESCHIMBATA)
	return LUMINA_NESCHIMBATA


def alegeriLed(cheie):
	"""Valorile driverului, comune ecranului si paginii web. Culorile depind de panou."""
	date = _LED_DATE.get(cheie)
	if date is None:
		return []
	alegeri = [(LUMINA_NESCHIMBATA, _("Neschimbată")), ("0", _("Oprit"))]
	if date[1] == "culoare":
		masina = _masina()
		if masina in MASINI_LED_ALBASTRU:
			alegeri.append(("1", _("Albastru")))
		elif masina in MASINI_LED_PUTERE:
			alegeri.extend((("1", _("Albastru")), ("2", _("Roșu")), ("3", _("Violet"))))
		else:
			alegeri.extend((str(i), _("Culoarea %d") % i) for i in (1, 2, 3))
	else:
		alegeri.append(("1", _("Pornit")))
	return alegeri


_LED_VAZUTE = None
_LED_FARA_JURNAL = []
_IO_LENT_PANA = {}


def _inainteIO(cale):
	if time.monotonic() < _IO_LENT_PANA.get(cale, 0):
		raise OSError(errno.EAGAIN, 'Afisajul raspunde greu; scrierea se reia automat.')
	return time.monotonic()


def _dupaIO(cale, inceput):
	acum = time.monotonic()
	if acum - inceput >= .1:
		if len(_IO_LENT_PANA) >= 32:
			_IO_LENT_PANA.pop(next(iter(_IO_LENT_PANA), None), None)
		_IO_LENT_PANA[cale] = acum + 30
		_jurnal('nodul %s a raspuns in %.3f s; pauza 30 s intre incercari' % (cale, acum-inceput))


def _jurnalNoduriPanou():
	"""O singura data, cand niciun nod de LED cunoscut nu exista: numele nodurilor panoului, ca asistenta sa vada ce ofera driverul."""
	for dosar in ("/proc/stb/fp", "/proc/stb/lcd"):
		try:
			nume = sorted(n for n in os.listdir(dosar) if len(n) <= 48)[:80]
		except OSError:
			continue
		_jurnal("fara LED cunoscut; %s are: %s" % (dosar, " ".join(nume) or "nimic"))


def controaleLed(citeste=True):
	"""Numai LED-urile oferite de driverul prezent; niciun nod nu este presupus dupa model."""
	global _LED_VAZUTE
	c = _cfg()
	rez = []
	semn = tuple((k, LED_NODURI[k]) for k in LED_CONTROALE)
	inainte = time.monotonic()
	if _LED_VAZUTE is not None and _LED_VAZUTE[0] == semn and inainte < _LED_VAZUTE[1]:
		chei = _LED_VAZUTE[2]
	else:
		chei = [k for k in LED_CONTROALE if os.path.exists(LED_NODURI[k])]
		if time.monotonic() - inainte >= .1:
			_LED_VAZUTE = semn, time.monotonic()+30, chei
		if not chei and not _LED_FARA_JURNAL:
			_LED_FARA_JURNAL.append(True)
			_jurnalNoduriPanou()
	for cheie in chei:
		nod = LED_NODURI[cheie]
		actual = None
		if citeste:
			try:
				with open(nod, "r", encoding="ascii") as f:
					actual = f.read(32).strip()
			except (IOError, OSError, UnicodeError):
				pass
		titlu = _(_LED_DATE[cheie][0])
		aceleasi = [k for k in chei if _LED_DATE[k][0] == _LED_DATE[cheie][0]]
		if len(aceleasi) > 1:
			titlu = _("%s (%d)") % (titlu, aceleasi.index(cheie) + 1)
		rez.append({"cheie": cheie, "titlu": titlu, "nod": nod,
			"alegeri": alegeriLed(cheie), "valoare": getattr(c, cheie).value,
			"eroare": nod in _LED_ERORI, "actual": actual})
	return rez


def _citesteNod(nod):
	try:
		with open(nod, "r", encoding="ascii") as f:
			return f.read(32).strip()
	except (IOError, OSError, UnicodeError):
		return None


def _scrieNod(nod, text):
	# Fara O_CREAT: un nod retras de driver intre detectie si scriere ramane absent.
	inainte = _inainteIO(nod)
	try:
		fd = os.open(nod, _DESCHIDERE | os.O_TRUNC)
		with os.fdopen(fd, "w", encoding="ascii") as f:
			f.write(text)
	finally:
		_dupaIO(nod, inainte)


def _e4x7(nod):
	return "power4x7" in os.path.basename(nod)


def _scrie4x7(nod, pornit):
	"""Un nod power4x7*: intai „on” / „off” (driverul SF8008 / Ustym 4K PRO), apoi, daca citirea inapoi nu arata
	valoarea, cifra („1” / „0”, alt driver). -> textul care s-a prins (sau ultimul incercat)."""
	cifra = "1" if pornit else "0"
	text = cifra
	for text in (("on" if pornit else "off"), cifra):
		_scrieNod(nod, text)
		if _citesteNod(nod) in (cifra, text):
			return text
	return text


_4x7Lacat = threading.Lock()
_4x7Cereri = {}
_4x7Esuate = set()
_4x7Activ = None
_4x7Pornit = False


def _preia4x7():
	with _4x7Lacat:
		esuate = tuple(_4x7Esuate)
		_4x7Esuate.clear()
	for nod in esuate:
		_LED_SCRISE.pop(nod, None)
		_ASTEPTARE_SCRISE.pop(nod, None)


def _scrie4x7Fundal(nod, pornit):
	"""Un singur scriitor pentru nodurile afisajului; ultima alegere ramane in coada."""
	global _4x7Pornit, _4x7Activ
	with _4x7Lacat:
		if _4x7Activ == (nod, pornit):
			_4x7Cereri.pop(nod, None)
			return
		if nod not in _4x7Cereri and len(_4x7Cereri) >= 8:
			raise OSError(errno.EBUSY, "Scrierea afisajului este ocupata")
		_4x7Cereri[nod] = pornit
		if _4x7Pornit:
			return
		_4x7Pornit = True
	def lucru():
		global _4x7Pornit, _4x7Activ
		while True:
			with _4x7Lacat:
				if not _4x7Cereri:
					_4x7Pornit = False
					_4x7Activ = None
					return
				nod = next(iter(_4x7Cereri))
				pornit = _4x7Cereri.pop(nod)
				_4x7Activ = (nod, pornit)
			try:
				_scrie4x7(nod, pornit)
			except Exception as e:
				with _4x7Lacat:
					_4x7Esuate.add(nod)
				_jurnal("afisajul pe fir: %s" % type(e).__name__)
	try:
		import _thread
		_thread.start_new_thread(lucru, ())
	except Exception:
		with _4x7Lacat:
			_4x7Pornit = False
			_4x7Esuate.update(_4x7Cereri)


def aplicaAfisajInAsteptare(forteaza=False):
	"""power4x7standby dupa alegerea „In asteptare” (arataInAsteptare). Aceleasi porti ca /proc/stb/power/vfd in
	Components/HdsStandbyTv.py: resursa „alimentare” lasata imaginii si fara ecranul producatorului pentru afisaj.
	Se cheama la pornire, la salvare si la intrarea in standby; scrie numai cand valoarea dorita se schimba."""
	_preia4x7()
	noduri = [n for n in NODURI_4X7_ASTEPTARE if os.path.exists(n)]
	if not noduri:
		return True
	from Components.HdsAfisajCompat import permite
	if not permite("alimentare"):
		_ASTEPTARE_SCRISE.clear()
		return True
	try:
		from Components.HdsFunctiiImagine import disponibil as functieImagine
		if functieImagine("afisaj"):
			return True
	except ImportError:  # probele vechi incarca numai acest modul
		pass
	pornit = arataInAsteptare()
	reusit = True
	for nod in noduri:
		if not forteaza and _ASTEPTARE_SCRISE.get(nod) == pornit:
			continue
		try:
			_scrie4x7Fundal(nod, pornit)
			_ASTEPTARE_SCRISE[nod] = pornit
		except (IOError, OSError) as eroare:
			reusit = False
			_ASTEPTARE_SCRISE.pop(nod, None)
			_jurnal("nu pot scrie afisajul in asteptare %s: %s" % (nod, eroare))
	return reusit


def aplicaLeduri(forteaza=False):
	"""Aplica setarile LED existente, fara creare de fisiere si fara scrieri repetate; apoi afisajul in asteptare."""
	asteptare = aplicaAfisajInAsteptare(forteaza)
	from Components.HdsAfisajCompat import permite
	if not permite("leduri"):
		_LED_SCRISE.clear()
		_LED_ERORI.clear()
		return asteptare
	reusit = asteptare
	for control in controaleLed(citeste=False):
		nod, valoare = control["nod"], control["valoare"]
		if valoare == LUMINA_NESCHIMBATA:
			_LED_SCRISE.pop(nod, None)
			_LED_ERORI.discard(nod)
			continue
		if not isinstance(valoare, str) or valoare not in dict(control["alegeri"]):
			continue
		if not forteaza and _LED_SCRISE.get(nod) == valoare:
			continue
		try:
			if _e4x7(nod) and valoare in ("0", "1"):
				_scrie4x7Fundal(nod, valoare == "1")
			else:
				_scrieNod(nod, valoare)
			_LED_SCRISE[nod] = valoare
			_LED_ERORI.discard(nod)
		except (IOError, OSError) as eroare:
			reusit = False
			if nod not in _LED_ERORI:
				_jurnal("nu pot scrie LED-ul %s: %s" % (nod, eroare))
			_LED_ERORI.add(nod)
	if _inAsteptareAcum():
		# setarile salvate din web cat receptorul e in standby: ledul ramane pe culoarea de asteptare
		reusit = aplicaLedInAsteptare(True) is not False and reusit
	return reusit


def _inAsteptareAcum():
	import sys
	m = sys.modules.get("Screens.Standby")
	return getattr(m, "inStandby", None) is not None


def aplicaLedInAsteptare(inAsteptare):
	"""Familia ledpowercolor (MASINI_LED_PUTERE): in standby culoarea „în așteptare” in ledpowercolor, la iesire cea „la
	funcționare” (sau, cu „Neschimbată”, culoarea citita la intrare). Intoarce True daca a scris, None daca n-a avut ce
	face, False la o scriere esuata. Alte masini: nimic (driverul lor isi schimba singur ledul, sau nu are noduri)."""
	if not familieLedPutere():
		return None
	nod = LED_NODURI.get("led_fp_ledpowercolor")
	if not nod or not os.path.exists(nod):
		return None
	from Components.HdsAfisajCompat import permite
	if not permite("leduri"):
		return None
	c = _cfg()
	putere = c.led_fp_ledpowercolor.value
	asteptare = c.led_fp_ledstandbycolor.value if os.path.exists(LED_NODURI.get("led_fp_ledstandbycolor", "")) \
		else LUMINA_NESCHIMBATA
	try:
		if inAsteptare:
			if asteptare == LUMINA_NESCHIMBATA:
				return None
			if putere == LUMINA_NESCHIMBATA and not os.path.exists(LED_PUTERE_SALVAT):
				inainte = _citesteNod(nod)
				if inainte:
					with open(LED_PUTERE_SALVAT, "w", encoding="ascii") as f:
						f.write(inainte)
			_scrieNod(nod, asteptare)
			_LED_SCRISE.pop(nod, None)       # aplicaLeduri scrie din nou culoarea de functionare la iesire
			return True
		valoare = putere
		if valoare == LUMINA_NESCHIMBATA:
			valoare = None
			if os.path.exists(LED_PUTERE_SALVAT):
				with open(LED_PUTERE_SALVAT, "r", encoding="ascii") as f:
					valoare = f.read(32).strip() or None
		if os.path.exists(LED_PUTERE_SALVAT):
			os.remove(LED_PUTERE_SALVAT)
		if valoare is None:
			return None
		_scrieNod(nod, valoare)
		if putere != LUMINA_NESCHIMBATA:
			_LED_SCRISE[nod] = valoare
		return True
	except (IOError, OSError, UnicodeError) as eroare:
		_jurnal("nu pot scrie LED-ul in asteptare %s: %s" % (nod, eroare))
		return False


def _laStandbyLed(element=None):
	"""config.misc.standbyCounter: intrarea in standby (inStandby e deja pus); iesirea prin onClose."""
	import sys
	ecran = getattr(sys.modules.get("Screens.Standby"), "inStandby", None)
	if ecran is None:
		return
	aplicaLedInAsteptare(True)
	try:
		if _laIesireStandbyLed not in ecran.onClose:
			ecran.onClose.append(_laIesireStandbyLed)
	except AttributeError:
		pass


def _laIesireStandbyLed():
	aplicaLedInAsteptare(False)


def legaLedInAsteptare():
	"""O data, din porneste: ledul urmeaza standby-ul pe familia ledpowercolor (numai acolo)."""
	if _LED_STANDBY_LEGAT or not familieLedPutere():
		return False
	from Components.config import config
	config.misc.standbyCounter.addNotifier(_laStandbyLed, initial_call=False)
	_LED_STANDBY_LEGAT.append(True)
	if not _inAsteptareAcum() and os.path.exists(LED_PUTERE_SALVAT):
		aplicaLedInAsteptare(False)      # interfata repornita in standby: culoarea de functionare la loc
	return True


def alegeriNoapteDeLa():
	return [(h, _("de la ora %s") % h) for h in ORE_NOAPTE_DE_LA]


def alegeriNoaptePanaLa():
	return [(h, _("până la ora %s") % h) for h in ORE_NOAPTE_PANA_LA]


def alegeriOras():
	"""Fusurile pentru „Ora din alt oraș” (lista imaginii, /etc/timezone.xml), cu „niciunul” intai."""
	return [("", _("niciunul"))] + D.fusurile()


def alegeriMinutar():
	return [("0", _("Oprit"))] + [(str(m), _("%d minute") % m) for m in MINUTAR_MINUTE if m]


def alegeriCronometru():
	return [("porneste", _("Pornește")), ("opreste", _("Oprește")), ("zero", _("De la zero"))]


def textMinutar(acum=None):
	"""Starea minutarului, ca text: „oprit” sau timpul ramas."""
	s = D.minutarRamas(time.time() if acum is None else acum)
	if s is None:
		return _("oprit")
	return _("rămas %s") % ("%d:%02d" % divmod(s, 60))


def textCronometru(acum=None):
	v = D.cronometruScurs(time.time() if acum is None else acum)
	if v is None:
		return _("la zero, oprit")
	text = "%d:%02d" % divmod(v[0], 60)
	return (_("merge: %s") if v[1] else _("oprit la %s")) % text


def minutar(minute):
	"""Porneste minutarul de pe afisaj (0 = il opreste). Intoarce (reusit, mesaj)."""
	try:
		minute = int(minute)
	except (TypeError, ValueError):
		return False, _("Valoarea „%s” nu se poate alege aici.") % ("%s" % minute)[:20]
	if minute not in MINUTAR_MINUTE:
		return False, _("Valoarea „%s” nu se poate alege aici.") % ("%d" % minute)
	D.pornesteMinutar(minute)
	actualizeaza()
	return True, (_("Minutarul numără %d minute.") % minute) if minute else _("Minutarul e oprit.")


def cronometru(ce):
	"""Cronometrul de pe afisaj: „porneste”, „opreste”, „zero”. Intoarce (reusit, mesaj)."""
	if ce not in CRONOMETRU:
		return False, _("Valoarea „%s” nu se poate alege aici.") % ("%s" % ce)[:20]
	D.cronometru(ce)
	actualizeaza()
	return True, textCronometru()


def caleLumina():
	"""(nodul luminozitatii, treptele lui): lcd/oled_brightness cand exista (Viper 4K V20, V30, V40, ca inainte),
	altfel fp/oled_brightness (primul Viper 4K, V10), altfel (None, None)"""
	if os.path.exists(LUMINOZITATE):
		if profilOra():
			return LUMINOZITATE, TREPTE_LUMINA_DAGS
		return LUMINOZITATE, TREPTE_LUMINA_COLOR if _lcdDuo2() is not None else TREPTE_LUMINA
	if os.path.exists(LUMINOZITATE_FP):
		return LUMINOZITATE_FP, TREPTE_LUMINA_FP
	return None, None


def valoareLumina(treapta, trepte):
	"""Valoarea hardware: 0 stinge, toate cele sapte trepte au valori pozitive."""
	if treapta == 0:
		return "0"
	return trepte[max(1, min(len(trepte), int(treapta))) - 1]


def disponibil(cale=None):
	"""Receptorul are afisaj in fata (dispozitivul exista)."""
	if cale is None and monocromDisponibil():
		return True
	if cale is None:
		lcd = _lcdDuo2()
		if lcd is not None:
			return lcd.detected()
	if cale is None and not esteColor():
		try:
			from Components.HdsFunctiiImagine import disponibil as functieImagine
		except ImportError:  # probele vechi incarca numai acest modul
			functieImagine = None
		if functieImagine is not None and functieImagine("afisaj"):
			# Un singur controler scrie afisajul: cel al producatorului.
			return False
	if cale is None and _dagsKeyled():
		HdsAfisajDags = _modulDags()
		if HdsAfisajDags is not None and HdsAfisajDags.disponibil(_masina()):
			return True
	return os.path.exists(cale or caleDispozitiv()) or (cale is None and esteColor())


def profilOra():
	"""Qviart DUAL 4K (dagsmv200): afisajul se scrie prin /dev/dbox/lcd0 si arata numai ora „HH:MM”."""
	return _masina() in MASINI_DAGS and not os.path.exists("/dev/dbox/oled0")


def caleDispozitiv():
	"""Dispozitivul celor 4 cifre: /dev/dbox/lcd0 pe dagsmv200 (fara HDS_AFISAJ_DISPOZITIV), altfel DISPOZITIV."""
	if not os.environ.get("HDS_AFISAJ_DISPOZITIV") and profilOra():
		return DISPOZITIV_DAGS
	return DISPOZITIV


def _dagsKeyled():
	"""NEU1212A (unirea 0.8.1): Qviart DUAL 4K are doua cai, ambele neprobate pe aparat. KDS0912A: /dev/dbox/lcd0 cu
	„HH:MM” (calea driverului producatorului, ca in alte imagini) cand exista; ASR1212Q: mastile de segmente
	prin /dev/hi_keyled (HdsAfisajDags) numai cand lcd0 lipseste. Alegerea finala dupa proba pe receptor."""
	return (_masina() in MASINI_DAGS and not os.environ.get("HDS_AFISAJ_DISPOZITIV")
		and not (profilOra() and os.path.exists(DISPOZITIV_DAGS)))


def _modulDags():
	try:
		from Components import HdsAfisajDags
	except ImportError:
		return None
	return HdsAfisajDags


def _lcdDuo2():
	# Query the existing native instance in memory; no model/device IO here.
	clasa = getattr(sys.modules.get("enigma"), "eDBoxLCD", None)
	if clasa is not None:
		lcd = clasa.getInstance()
		identifica = getattr(lcd, "isHdsDuo2", None)
		if identifica is not None and identifica():
			return lcd
	return None


class _PregatireColor(object):
	"""O singura citire in fundal; numai fotografia completa paraseste lucratorul."""
	def __init__(self):
		self.fotografie = None
		self.pornit = False
		self.reia = 0.0
		self.zavor = _thread.allocate_lock()

	def cere(self):
		if self.fotografie is not None or self.pornit or time.monotonic() < self.reia:
			return
		if not self.zavor.acquire(False):
			return
		try:
			if self.fotografie is None and not self.pornit and time.monotonic() >= self.reia:
				self.pornit = True
				try:
					_thread.start_new_thread(self._culege, ())
				except (RuntimeError, OSError):
					self.pornit = False
					self.reia = time.monotonic() + 1.0
		finally:
			self.zavor.release()

	def _culege(self):
		try:
			# Importul si citirile reci raman impreuna, fara obiecte Enigma.
			from Components.HdsAfisajDetectie import pregateste
			self.fotografie = (pregateste(),)
		except Exception:
			# O pregatire esuata nu inseamna ca panoul lipseste.
			self.reia = time.monotonic() + 1.0
		finally:
			self.pornit = False


_COLOR = {}
_COLOR_PREGATIRE = _PregatireColor()
_COLOR_CEAS = None
_COLOR_INCHIS = False
_COLOR_SESIUNE = []


def _opresteCeasColor():
	global _COLOR_CEAS
	ceas, _COLOR_CEAS = _COLOR_CEAS, None
	if ceas is not None:
		ceas.stop()
		ceas.callback[:] = []


def _actualizeazaInfoColor():
	"""Consumatorii configurati primesc rezultatul tardiv pe firul interfetei."""
	config = getattr(sys.modules.get("Components.config"), "config", None)
	c = getattr(config, "hds_afisaj", None)
	info = getattr(sys.modules.get("Components.SystemInfo"), "SystemInfo", None)
	if c is not None and info is not None:
		_puneSemnale(info, c)


def _cereColor():
	global _COLOR_CEAS
	if _COLOR_INCHIS or "info" in _COLOR:
		return
	_COLOR_PREGATIRE.cere()
	if _COLOR_CEAS is not None or threading.current_thread() is not threading.main_thread():
		return
	clasa = getattr(sys.modules.get("enigma"), "eTimer", None)
	if clasa is None:
		return
	ceas = clasa()
	_COLOR_CEAS = ceas
	def publica():
		if _COLOR_INCHIS or _COLOR_CEAS is not ceas:
			return
		fotografie = _COLOR_PREGATIRE.fotografie
		if fotografie is None:
			_COLOR_PREGATIRE.cere()
			ceas.start(50, True)
			return
		marime = fotografie[0]
		_COLOR["info"] = (dict(zip(("latime", "inaltime", "bpp"), marime))
			if marime is not None else None)
		_opresteCeasColor()
		try:
			_actualizeazaInfoColor()
		except Exception as eroare:
			_jurnal("metadatele afisajului: %r" % (eroare,))
		if _COLOR_SESIUNE:
			session = _COLOR_SESIUNE.pop()
			_pornesteAfisaj(session)
	ceas.callback.append(publica)
	ceas.start(0, True)


def colorInfo():
	"""Numai memoria pe GUI; necunoscut nu se memoreaza drept panou absent."""
	if "info" in _COLOR:
		return _COLOR["info"]
	_cereColor()
	return None


def esteColor():
	return colorInfo() is not None


def colorConfigurabil():
	if esteColor():
		return True
	try:
		return _cfg().panou_ecran_browser.value == "da"
	except AttributeError:
		return False


def alegeriColorLive():
	texte = {"nu": _("Nu"), "imagine": _("Numai imaginea"),
		"osd": _("Imaginea cu OSD"), "osd_singur": _("Numai OSD")}
	try:
		from Components.HdsAfisajColor import IesireLive
	except ImportError:
		return [("nu", texte["nu"])]
	return [(m, texte[m]) for m in IesireLive().capabilitati()]


def alegeriColorOsdCanal():
	return [("nu", _("Nu")), ("da", _("Da"))]


def alegeriColorOsdZoom():
	return [(str(z), "%d%%" % z) for z in (100, 125, 150, 175, 200)]


def alegeriColorPicon():
	# „langa_nume” (implicit): piconul in placa din dreapta a paginii canalului; celelalte doua iau tot afisajul
	return [("nu", _("Deloc")), ("langa_nume", _("Lângă numele canalului")),
		("singur", _("Piconul singur")), ("nume_ora", _("Piconul cu numele si ora"))]


# Temele afisajului color desenate de noi: „orbita” e tema HD Satelit de pana acum (lista de rotire, toate paginile);
# celelalte arata canalul privit cu litere mari (Components/HdsAfisajRandare._temaMare), cat te uiti la televizor.
AFISAJ_HDS = "HDSatelit/display/skin_display.xml"
# Temele cu picon (picon_*) iau piconul canalului fara alta setare; cele cu emisiunea de acum au si bara ei de progres,
# dupa „Bara de progres colorată” (Components/HdsAfisajScena.TEME_CU_PICON, TEME_CU_BARA).
TEME_COLOR = ("orbita", "picon_mare", "text_mare", "ora_urmatoarea", "picon_ora", "picon_emisiune", "picon_ora_emisiune", "canal_progres_ora")
TEMA_COLOR_IMPLICITA = "orbita"


def alegeriColorTema():
	return [("orbita", _("HD Satelit")), ("picon_mare", _("Picon mare și numele canalului")),
		("text_mare", _("Ora și numele canalului, foarte mari")),
		("ora_urmatoarea", _("Ora mare și emisiunea următoare")),
		("picon_ora", _("Picon și ora")), ("picon_emisiune", _("Picon și emisiunea de acum")),
		("picon_ora_emisiune", _("Picon, ora și emisiunea de acum")),
		("canal_progres_ora", _("Canalul sus, progres, ora și tunerul"))]


def valoareTema(fisier, tema):
	"""Valoarea din lista „Tema afișajului”: fisierul temei de afisaj, plus „#tema” pentru temele noastre mari."""
	if fisier == AFISAJ_HDS and tema in TEME_COLOR and tema != TEMA_COLOR_IMPLICITA:
		return fisier + "#" + tema
	return fisier


def citesteTema(valoare):
	"""(fisierul, tema color) dintr-o valoare a listei „Tema afișajului”; tema e None la temele din afara."""
	fisier, _diez, tema = (valoare or "").partition("#")
	if fisier == AFISAJ_HDS:
		return fisier, tema or TEMA_COLOR_IMPLICITA
	return valoare, None


def alegeriColorBara():
	return [("da", _("Da")), ("nu", _("Nu"))]


def alegeriColorAnimatii():
	return [("nu", _("Nu")), ("da", _("Da"))]


def alegeriControlAfisaj():
	return [("auto", _("Automat")),
		("extern", _("Pluginul sau tema de afisaj"))]


def alegeriStapanAfisaj():
	return [("auto", _("Automat")), ("imagine", _("HD Satelit")), ("plugin", "LCD4Linux")]


def extensieAfisajInstalata():
	from Components.HdsAfisajStapan import instalat
	return instalat()


def afisajConfigurabil(c=None):
	c = c or _cfg()
	return (disponibil() or any(os.path.exists(LED_NODURI[k]) for k in LED_CONTROALE) or extensieAfisajInstalata() or
		any(getattr(c, "panou_" + k).value == "da" for k in ("rama_samsung", "rama_pearl", "ecran_browser")))


def monocromDisponibil():
	try:
		import skin
		return skin.afisajMonocromDisponibil()
	except Exception:
		return False


def alegeriMonocrom():
	return [("nu", _("Nu")), ("da", _("Da"))]


def monocromAles():
	try:
		import skin
		return "da" if skin.config.skin.hds_mono.value else "nu"
	except Exception:
		return "nu"


def alegeriTemaAfisaj():
	"""Lista „Tema afișajului”: pe afisajul color, temele noastre (HD Satelit si cele mari, pe loc), apoi temele de
	afisaj din afara (skin_display*.xml, dupa repornirea interfetei)."""
	try:
		import skin
		lista = list(skin.listaAfisaje())
	except ImportError:
		lista = [(AFISAJ_HDS, _("HD Satelit"))]
	if not colorConfigurabil():
		return lista
	ale_noastre = [(valoareTema(AFISAJ_HDS, t), e) for t, e in alegeriColorTema()]
	return ale_noastre + [(v, e) for v, e in lista if v != AFISAJ_HDS]


def _temaAfisaj():
	try:
		from Components.config import config
		return config.skin.display_skin.value
	except AttributeError:
		return AFISAJ_HDS


def _afisajExternIncarcat():
	"""Tema de afisaj din afara incarcata acum (skin.afisajExternActiv), sau ""."""
	try:
		import skin
		f = getattr(skin, "afisajExternActiv", None)
		return f() if callable(f) else ""
	except Exception:
		return ""


def temaColor():
	"""Tema color aleasa (TEME_COLOR); „orbita” cand setarea lipseste."""
	try:
		v = _cfg().color_tema.value
	except Exception:
		return TEMA_COLOR_IMPLICITA
	return v if v in TEME_COLOR else TEMA_COLOR_IMPLICITA


def temaAfisajAleasa():
	"""Valoarea randului „Tema afișajului” (ecranul si pagina web): fisierul temei, cu „#tema” la temele mari."""
	fisier = _temaAfisaj()
	return valoareTema(fisier, temaColor()) if colorConfigurabil() else fisier


def _migreaza(c):
	"""Setarea veche „functionare”, salvata (numarul canalului sau nimic), trece o singura data in lista de rotire;
	apoi se goleste, ca sa nu treaca din nou. Se scrie pe disc la urmatoarea salvare a setarilor."""
	vechi = c.functionare.saved_value
	if c.lista.saved_value is None and vechi in LISTA_DIN_FUNCTIONARE and vechi != FUNCTIONARE_IMPLICIT:
		c.lista.value = LISTA_DIN_FUNCTIONARE[vechi]
		c.lista.save()
		_jurnal("setarea veche functionare=%s trece in lista: %s" % (vechi, c.lista.value))
	if vechi is not None:
		c.functionare.value = FUNCTIONARE_IMPLICIT
		c.functionare.save()
	_treceRamasPeHm(c)


# HDSatelit 0.7.5: data redare.ramas (cat mai e din film) avea numai formatul "minus" (-89). Cine o alesese trece o
# singura data pe "hm_ms" (1H26 peste o ora, 5648 = 56:48 sub o ora; cererea unui tester), cu durata si eticheta
# pastrate. Semnul din "trecute" se pune si cand nu era nimic de trecut, ca o alegere facuta dupa actualizare sa ramana.
TRECERE_RAMAS = "ramas_hm"


def _treceRamasPeHm(c):
	trecute = [t for t in (c.trecute.value or "").split(",") if t]
	if TRECERE_RAMAS in trecute:
		return
	vechi = "redare.ramas:minus"
	parti = (c.lista.value or "").split(",")
	noi = []
	for parte in parti:
		p = parte.strip()
		if p == vechi or p.startswith(vechi + "@") or p.startswith(vechi + "+"):
			p = "redare.ramas:hm_ms" + p[len(vechi):]
			noi.append(p)
		else:
			noi.append(parte)
	nou = ",".join(noi)
	if nou != (c.lista.value or ""):
		c.lista.value = nou
		c.lista.save()
		_jurnal("cat mai e din film: formatul cu minus trece pe ore si minute: %s" % nou)
	trecute.append(TRECERE_RAMAS)
	c.trecute.value = ",".join(trecute)
	c.trecute.save()


def initConfig():
	"""config.hds_afisaj si SystemInfo["HdsAfisaj"] (intrarea din meniu)."""
	_cereColor()
	from Components.config import config
	if "hds_afisaj" in config.content.items:
		# LCD0612A: o prima initializare cazuta la mijloc (config.hds_afisaj facut, semnalele nu) nu mai lasa meniul
		# fara Front Panel Display pana la repornire: urmatorul apel (porneste din mytest) le pune.
		_semnaleLipsa(config.hds_afisaj)
		return
	from Components.config import ConfigSubsection, ConfigSelection, ConfigText
	c = ConfigSubsection()
	config.hds_afisaj = c
	c.control_afisaj = ConfigSelection(default="auto", choices=alegeriControlAfisaj())
	c.stapan_afisaj = ConfigSelection(default="auto", choices=alegeriStapanAfisaj())
	c.lista = ConfigText(default=LISTA_IMPLICITA, fixed_size=False)
	c.functionare = ConfigSelection(default=FUNCTIONARE_IMPLICIT, choices=alegeriFunctionare())
	c.asteptare = ConfigSelection(default=ASTEPTARE_IMPLICIT, choices=alegeriAsteptare())
	c.evenimente = ConfigText(default=EVENIMENTE_IMPLICITE, fixed_size=False)
	c.viteza = ConfigSelection(default=VITEZA_IMPLICITA, choices=alegeriViteza())
	c.luminozitate = ConfigSelection(default=LUMINA_NESCHIMBATA, choices=alegeriLuminozitate())
	c.luminozitate_noapte = ConfigSelection(default=NOAPTE_LA_FEL, choices=alegeriLuminozitateNoapte())
	c.noapte_de_la = ConfigSelection(default=NOAPTE_DE_LA_IMPLICIT, choices=alegeriNoapteDeLa())
	c.noapte_pana_la = ConfigSelection(default=NOAPTE_PANA_LA_IMPLICIT, choices=alegeriNoaptePanaLa())
	c.text = ConfigText(default="", fixed_size=False)
	c.oras = ConfigText(default="", fixed_size=False)        # fusul orei din alt oras (de ex. „Asia/Tokyo”)
	c.personaj = ConfigSelection(default=P.PORNIT_IMPLICIT, choices=P.alegeriPornit())
	c.personaj_ritm = ConfigSelection(default=P.RITM_IMPLICIT, choices=P.alegeriRitm())
	c.personaj_noaptea = ConfigSelection(default=P.NOAPTEA_IMPLICIT, choices=P.alegeriNoaptea())
	c.color_live = ConfigSelection(default="nu", choices=[
		("nu", _("Nu")), ("imagine", _("Numai imaginea")),
		("osd", _("Imaginea cu OSD")), ("osd_singur", _("Numai OSD"))])
	c.color_osd_zoom = ConfigSelection(default="100", choices=alegeriColorOsdZoom())
	c.color_osd_canal = ConfigSelection(default="nu", choices=alegeriColorOsdCanal())
	# piconul langa numele canalului, pornit din fabrica (forumul nostru 1013 #1597); cine a salvat alta alegere o pastreaza
	c.color_picon = ConfigSelection(default="langa_nume", choices=alegeriColorPicon())
	c.color_tema = ConfigSelection(default=TEMA_COLOR_IMPLICITA, choices=alegeriColorTema())
	c.color_bara = ConfigSelection(default="da", choices=alegeriColorBara())
	c.color_animatii = ConfigSelection(default="nu", choices=alegeriColorAnimatii())
	from Components import HdsAfisajPagini as PP
	for cheie, _titlu in PP.OPTIUNI:
		setattr(c, "panou_" + cheie, ConfigSelection(default="nu", choices=alegeriPanou()))
	for cheie, _titlu in PP.CAMPURI:
		if cheie in PP.ALEGERI_CAMPURI:
			setattr(c, "panou_" + cheie, ConfigSelection(default=PP.ALEGERI_CAMPURI[cheie][0][0], choices=PP.ALEGERI_CAMPURI[cheie]))
		else:
			setattr(c, "panou_" + cheie, ConfigText(default="", fixed_size=False))
	c.panou_plan = ConfigText(default="{}", fixed_size=False)
	for cheie in LED_CONTROALE:
		setattr(c, cheie, ConfigSelection(default=ledImplicit(cheie), choices=alegeriLed(cheie)))
	# trecerile facute o singura data (_migreaza), despartite prin virgula; nu se arata nicaieri
	c.trecute = ConfigText(default="", fixed_size=False)
	try:
		_migreaza(c)
	except Exception as e:
		_jurnal("setarea veche: %r" % (e,))
	try:
		from Components.SystemInfo import SystemInfo
	except Exception as e:
		_jurnal("SystemInfo: %r" % (e,))
	else:
		_puneSemnale(SystemInfo, c)


def _configurabilSigur(c):
	try:
		return afisajConfigurabil(c)
	except Exception as e:
		_jurnal("afisajConfigurabil: %r; intrarea ramane dupa dispozitiv si leduri" % (e,))
		return disponibil() or any(os.path.exists(LED_NODURI[k]) for k in LED_CONTROALE)


def _tftExtern():
	"""LCD0612A: TFT-ul color separat al Vu+ Duo2 (/dev/lcd2), pe care il deseneaza numai LCD4linux (tipul 9), cu
	extensia pusa. Pe Duo2 HdsAfisajColor ramane fals (eDBoxLCD e VFD-ul 140x32, motorul color nu are voie pe el)."""
	if _lcdDuo2() is None or esteColor():
		return False
	# extensia incarcata, nu numai fisierele ei: o extensie care nu s-a incarcat nu are ce deschide
	from Components.HdsAfisajStapan import MODUL
	return sys.modules.get(MODUL) is not None


def _semnaleLipsa(c):
	try:
		from Components.SystemInfo import SystemInfo
	except Exception:
		return
	if any(k not in SystemInfo for k in ("HdsAfisaj", "HdsAfisajColor", "HdsAfisajSimplu")):
		_puneSemnale(SystemInfo, c)


def _puneSemnale(info, c):
	"""Semnalele afisajului pentru meniu si /menu in web, fiecare separat. LCD0612A (forum 792 #6341 si #6377, adam59,
	Vu+ Duo2 0.8.0 A5): pana acum toate stateau intr-un singur try, cu afisajConfigurabil (nou in A5) primul; o eroare
	acolo lasa nepuse si HdsAfisajColor/HdsAfisajSimplu, iar intrarile Front Panel Display (afisajul mic si cel color)
	disparea; config.hds_afisaj era deja facut, deci nici un initConfig ulterior nu le mai punea."""
	def pune(cheie, calcul):
		try:
			info[cheie] = bool(calcul())
		except Exception as e:
			_jurnal("semnalul %s: %r" % (cheie, e))
	# Pe LCD color, compatibilitatea cedeaza separat lumina si desenul.
	pune("HdsAfisajColor", esteColor)
	pune("HdsAfisajSimplu", lambda: info.get("Display", False) and not esteColor())
	pune("HdsAfisajTftExtern", _tftExtern)
	pune("HdsAfisaj", lambda: _configurabilSigur(c))
	_jurnal("semnale: " + " ".join("%s=%s" % (k, info.get(k, "-")) for k in
		("Display", "HdsAfisaj", "HdsAfisajColor", "HdsAfisajSimplu", "HdsAfisajTftExtern")))


def _cfg():
	from Components.config import config
	initConfig()
	return config.hds_afisaj


# valorile permise ale setarilor cu alegeri (ecranul si pagina web)
VALORI = {
	"control_afisaj": ("auto", "extern"),
	"stapan_afisaj": ("auto", "imagine", "plugin"),
	"asteptare": ASTEPTARE,
	"viteza": VITEZE,
	"luminozitate": (LUMINA_NESCHIMBATA, LUMINA_OPRITA) + tuple(str(i) for i in range(1, 8)),
	"luminozitate_noapte": (NOAPTE_LA_FEL, LUMINA_OPRITA) + tuple(str(i) for i in range(1, 8)),
	"noapte_de_la": ORE_NOAPTE_DE_LA,
	"noapte_pana_la": ORE_NOAPTE_PANA_LA,
	"personaj": P.PORNIT,
	"personaj_ritm": P.RITMURI,
	"personaj_noaptea": P.NOAPTEA,
	"color_live": ("nu", "imagine", "osd", "osd_singur"),
	"color_osd_zoom": ("100", "125", "150", "175", "200"),
	"color_osd_canal": ("nu", "da"),
	"color_picon": ("nu", "langa_nume", "singur", "nume_ora"),
	"color_tema": TEME_COLOR,
	"color_bara": ("da", "nu"),
	"color_animatii": ("da", "nu"),
}


def alegeriPanou():
	return [("nu", _("No")), ("da", _("Yes"))]


def seteaza(lista=None, asteptare=None, evenimente=None, viteza=None, luminozitate=None, luminozitate_noapte=None,
		noapte_de_la=None, noapte_pana_la=None, text=None, functionare=None, oras=None, personaj=None, personaj_ritm=None,
		personaj_noaptea=None, color_live=None, color_picon=None, color_osd_zoom=None, color_osd_canal=None,
		color_bara=None, color_animatii=None,
		control_afisaj=None, tema_afisaj=None, leduri=None, color_tema=None, mono_hds=None, stapan_afisaj=None, **panou):
	"""Schimba, salveaza si aplica pe loc (ecranul si pagina web). Intoarce (reusit, mesaj); o valoare straina nu
	schimba nimic. `tema_afisaj` e valoarea listei „Tema afișajului”: fisierul temei de afisaj, cu „#tema” la temele
	noastre mari (aplicate pe loc); numai o tema din afara (alt fisier) cere repornirea interfetei."""
	from Components.config import configfile
	c = _cfg()
	if mono_hds is not None and mono_hds not in ("da", "nu"):
		return False, _("Valoarea „%s” nu se poate alege aici.") % str(mono_hds)[:20]
	from Components import HdsAfisajStapan as ST
	ST.alegere()
	if stapan_afisaj is not None and not extensieAfisajInstalata():
		return False, _("Alegerea nu este validă.")
	if mono_hds == "da" and not monocromDisponibil():
		return False, _("Receptorul acesta nu are afișaj în față.")
	if tema_afisaj is not None and tema_afisaj not in dict(alegeriTemaAfisaj()):
		return False, _("Tema de afisaj nu exista.")
	tema_fisier, repornire = None, False
	if tema_afisaj is not None:
		tema_fisier, tema = citesteTema(tema_afisaj)
		if tema is not None and colorConfigurabil():
			color_tema = tema
		# alegerea fisierului se scrie mereu (explicita: o tema TV straina nu mai pune skin_display-ul ei peste al
		# nostru); repornirea trebuie numai cand se schimba fisierul sau cand alegi tema noastra peste una din afara
		# incarcata acum
		repornire = tema_fisier != _temaAfisaj() or (tema is not None and bool(_afisajExternIncarcat()))
	noi = {}
	if panou:
		from Components import HdsAfisajPagini as PP
		import json
		if set(panou) - set(PP.CHEI):
			return False, _(PP.EROARE)
		for cheie, v in panou.items():
			if not isinstance(v, str):
				return False, _(PP.EROARE)
			if not PP.sursaValida(cheie, v):
				return False, _("Alegerea nu este validă.")
			if cheie in {"panou_" + n for n, _t in PP.OPTIUNI} and v not in ("da", "nu"):
				return False, _(PP.EROARE)
			if cheie[6:] in PP.ALEGERI_CAMPURI and v not in dict(PP.ALEGERI_CAMPURI[cheie[6:]]):
				return False, _(PP.EROARE)
			if cheie == "panou_plan":
				try:
					v = json.dumps(PP.valideaza(v), ensure_ascii=False, separators=(",", ":"))
				except ValueError:
					return False, _(PP.EROARE)
			elif len(v) > 1024 or any(ord(c) < 32 for c in v):
				return False, _(PP.EROARE)
			noi[cheie] = v
	if leduri is not None:
		if not isinstance(leduri, dict):
			return False, _("Setările LED-urilor nu sunt valide.")
		for cheie, valoare in leduri.items():
			if cheie not in LED_CONTROALE or (valoare != LUMINA_NESCHIMBATA
					and not os.path.exists(LED_NODURI[cheie])):
				return False, _("Controlul LED nu este disponibil.")
			if not isinstance(valoare, str) or valoare not in dict(alegeriLed(cheie)):
				return False, _("Valoarea LED-ului nu este acceptată.")
			noi[cheie] = valoare
	if color_live is not None and color_live != "nu":
		if not esteColor() or color_live not in dict(alegeriColorLive()):
			return False, _("Driverul nu ofera acest mod live pe afisaj.")
	if color_picon is not None and color_picon != "nu" and not colorConfigurabil():
		return False, _("Receptorul nu are ecran color.")
	if functionare is not None:
		if functionare not in FUNCTIONARE:
			return False, _("Alegerea pentru receptorul pornit nu există.")
		lista = LISTA_DIN_FUNCTIONARE[functionare]
	if lista is not None:
		intrari, eroare = valideazaLista(lista)
		if eroare:
			return False, eroare
		noi["lista"] = scrieLista(intrari)
	if evenimente is not None:
		ev, eroare = valideazaEvenimente(evenimente)
		if eroare:
			return False, eroare
		noi["evenimente"] = scrieEvenimente(ev)
	valori = {"asteptare": asteptare, "viteza": viteza, "luminozitate": luminozitate,
		"luminozitate_noapte": luminozitate_noapte, "noapte_de_la": noapte_de_la, "noapte_pana_la": noapte_pana_la,
		"personaj": personaj, "personaj_ritm": personaj_ritm,
		"personaj_noaptea": personaj_noaptea, "color_live": color_live,
		"color_picon": color_picon, "color_osd_zoom": color_osd_zoom, "color_osd_canal": color_osd_canal,
		"control_afisaj": control_afisaj, "stapan_afisaj": stapan_afisaj,
		"color_bara": color_bara, "color_animatii": color_animatii, "color_tema": color_tema}
	for cheie in sorted(VALORI):
		v = valori[cheie]
		if v is None:
			continue
		if v not in VALORI[cheie]:
			if cheie == "asteptare":
				return False, _("Alegerea pentru așteptare nu există.")
			return False, _("Valoarea „%s” nu se poate alege aici.") % v[:20]
		noi[cheie] = v
	if text is not None:
		noi["text"] = u"".join(ch for ch in u"%s" % text if ch >= u" ")[:MAX_TEXT].strip()
	if oras is not None:
		if oras and oras not in dict(D.fusurile()):
			return False, _("Valoarea „%s” nu se poate alege aici.") % oras[:20]
		noi["oras"] = oras
	if tema_fisier is not None:
		import skin
		reusit, mesaj_tema = skin.alegeAfisaj(tema_fisier, salveaza=False)
		if not reusit:
			return False, _(mesaj_tema)
	for cheie, v in noi.items():
		el = getattr(c, cheie)
		el.value = v
		el.save()
	if mono_hds is not None:
		import skin
		repornire = repornire or (skin.config.skin.hds_mono.value != (mono_hds == "da"))
		skin.config.skin.hds_mono.value = mono_hds == "da"
		skin.config.skin.hds_mono.save()
	configfile.save()
	from Components.SystemInfo import SystemInfo
	SystemInfo["HdsAfisaj"] = afisajConfigurabil(c)
	from Components import HdsAfisajTableta as AT
	AT.actualizeaza()
	if panou:
		PP.actualizeaza()
	if stapan_afisaj is not None:
		ST.schimba(stapan_afisaj)
		if ST.stare()["tranzitie"]:
			return True, _(ST.ASTEPTARE)
		if ST.stare()["eroare"]:
			return True, _(ST.EROARE)
	leduri_ok = aplicaLeduri(forteaza=leduri is not None)
	if _afisaj is None:
		if not leduri_ok:
			return True, _("Salvat, dar LED-urile nu au putut fi schimbate.")
		return True, (_("Salvat. Tema se aplica dupa repornirea interfetei.")
			if repornire else _("Salvat."))
	_afisaj.citesteSetarile()
	_afisaj.previzualizare = None
	_afisaj.previzualizareAsteptare = None
	_afisaj.previzualizarePana = None
	_afisaj.lumina = None
	_afisaj.reporneste()
	if not leduri_ok:
		return True, _("Salvat, dar LED-urile nu au putut fi schimbate.")
	if repornire:
		return True, _("Salvat. Tema se aplica dupa repornirea interfetei.")
	from Components.HdsAfisajCompat import permite
	if not permite("lcd" if esteColor() else "text"):
		return True, _("Salvat.")
	if _afisaj.eroare is not None:
		return True, _("Salvat, dar afișajul nu primește textul. Repornește receptorul.")
	return True, _("Salvat. Afișajul s-a schimbat pe loc.")


def previzualizeaza(lista=None, asteptare=None, termen=None):
	"""Ecranul de alegere si pagina web: afisajul adevarat arata lista de pe ecran inainte de salvare (None = inapoi la
	cea salvata). `termen` (secunde, pagina web): previzualizarea se stinge singura daca nu vine alta cerere pana atunci
	(o pagina inchisa fara „Salvează” sau „Renunță” nu lasa afisajul pe lista nesalvata)."""
	for motor in _motoare():
		intrari = citesteLista(lista) if lista is not None else None
		asteptare_ = asteptare if lista is not None else None
		pana = (motor.ceas() + termen) if (termen and lista is not None) else None
		if intrari is not None and intrari == motor.previzualizare and asteptare_ == motor.previzualizareAsteptare:
			motor.previzualizarePana = pana
			continue
		motor.previzualizare = intrari
		motor.previzualizareAsteptare = asteptare_
		motor.previzualizarePana = pana
		motor.reporneste()


def arePrevizualizare():
	"""Afisajul arata acum o lista nesalvata (ecranul sau pagina web)."""
	return any(m.previzualizare is not None for m in _motoare())


# ---------------------------------------------------------------- numarul canalului

def _numarDinLista(referinte, cheie, deplasare, cheieDe, esteCanal):
	"""Numarul canalului `cheie` intr-un buchet: deplasare + pozitia lui printre canale (1, 2, ...), sau None."""
	n = 0
	for i, r in enumerate(referinte):
		if i >= MAX_CANALE_NUMARATE:
			return None
		if not esteCanal(r):
			continue
		n += 1
		if cheieDe(r) == cheie:
			return deplasare + n
	return None


def _cateDinLista(referinte, esteCanal):
	"""Cate canale are buchetul (fara marcaje si dosare), sau None peste MAX_CANALE_NUMARATE intrari."""
	n = 0
	for i, r in enumerate(referinte):
		if i >= MAX_CANALE_NUMARATE:
			return None
		if esteCanal(r):
			n += 1
	return n


def esteBuchet(radacina, dosar):
	"""Lista de pe televizor are numere numai intr-un buchet, cu aceeasi conditie ca ChannelSelection.setRoot: calea are
	„FROM BOUQUET”, nu e lista buchetelor („FROM BOUQUET "bouquets.”) si radacina e un dosar. Toate canalele, satelitii
	si furnizorii nu au numere."""
	try:
		cale = radacina.getPath()
		return "FROM BOUQUET" in cale and 'FROM BOUQUET "bouquets.' not in cale and bool(radacina.flags & dosar)
	except Exception:
		return False


def _serviciulRedat(session):
	"""Referinta serviciului redat: Navigation are, dupa versiune, getCurrentlyPlayingServiceOrGroup sau numai
	getCurrentlyPlayingServiceReference (cea din imagine)."""
	nav = getattr(session, "nav", None)
	citeste = getattr(nav, "getCurrentlyPlayingServiceOrGroup", None) or getattr(nav,
		"getCurrentlyPlayingServiceReference", None)
	return citeste() if citeste is not None else None


def numarSiCate(session, cate=False):
	"""(numarul canalului redat, cate canale are buchetul listei) din lista de canale de pe televizor; None unde nu se
	poate afla (niciodata o exceptie: il cheama si ecranul, si afisajul). Canalele se numara numai cu cate=True."""
	try:
		from enigma import eServiceCenter, eServiceReference
		from Screens.InfoBar import InfoBar
	except ImportError:
		return None, None
	try:
		infobar = InfoBar.instance
		lista = getattr(infobar, "servicelist", None) if infobar else None
		ref = _serviciulRedat(session)
	except Exception as e:
		_jurnal("serviciul redat: %r" % (e,))
		return None, None
	if lista is None or ref is None:
		return None, None
	try:
		radacina = lista.getRoot()
		# lista unei retele de cablu (Components/HdsRetele.py): numarul dat de operator, ca pe bara si in lista
		retea = getattr(lista, "hdsReteaRadacinii", None)
		generatie = _fisierulRetelelor(radacina) if retea is not None else None
		cheie = retea(radacina) if (retea is not None and radacina is not None) else None
		if cheie is not None:
			return _numarInRetea(lista, cheie, ref, cate, generatie)
		if radacina is None or not esteBuchet(radacina, eServiceReference.isDirectory):
			return None, None
		continut = eServiceCenter.getInstance().list(radacina)
		if continut is None:
			return None, None
		referinte = continut.getContent("R", False)
		deplasare = lista.getBouquetNumOffset(radacina)
	except Exception as e:
		_jurnal("numarul canalului: %r" % (e,))
		return None, None
	fara = eServiceReference.isDirectory | eServiceReference.isMarker
	try:
		# semnele numerotate (Fast Scan) tin locul unui numar, ca in lista si in OE-Alliance (isNumberedMarker = 256)
		semn = getattr(eServiceReference, "isNumberedMarker", 256)
		esteCanal = lambda r: not (r.flags & fara) or bool(r.flags & semn)
		numar = _numarDinLista(referinte, ref.toCompareString(), deplasare, lambda r: r.toCompareString(), esteCanal)
		return numar, (_cateDinLista(referinte, esteCanal) if cate else None)
	except Exception as e:
		_jurnal("numararea canalelor: %r" % (e,))
		return None, None


def _fisierulRetelelor(radacina):
	"""Versiunea fisierului retelelor (Components/HdsRetele.generatie: fisierul privit chiar acum, citit numai daca s-a
	schimbat) cand radacina listei e lista unei retele, altfel None. Pentru celelalte liste fisierul nu se priveste."""
	try:
		from Components import HdsRetele
		if radacina is not None and HdsRetele.e_cale_de_retea(radacina.getPath()):
			return HdsRetele.generatie()
	except Exception as e:
		_jurnal("fisierul retelelor: %r" % (e,))
	return None


def _numarInRetea(lista, cheie, ref, cate, generatie=None):
	"""(numarul operatorului al canalului redat, cate canale cu numar are lista retelei) sau (None, ...), dupa fisierul
	retelelor de acum (`generatie`, din _fisierulRetelelor). Un zap care ocoleste lista (din web, din ghid) dupa o
	scanare noua sau un fisier pus de mana: numarul vine din fisierul nou, iar lista retelei, umpluta din fisierul de
	dinainte, se umple din nou o data (hdsReteaLaZi), ca numaratoarea sa fie cea noua. Fisier neschimbat: numai
	privirea fisierului (os.stat), fara citire si fara umplerea listei."""
	try:
		from Components import HdsRetele
		info = HdsRetele.pentru_ref(ref.toString())
	except Exception as e:
		_jurnal("numarul operatorului: %r" % (e,))
		return None, None
	numar = info.get("lcn") if info and info.get("cheie_retea") == cheie else None
	if not cate:
		return (numar or None), None
	laZi = getattr(lista, "hdsReteaLaZi", None)
	if generatie is not None and laZi is not None and getattr(lista, "hdsGeneratieRetea", None) != generatie:
		try:
			laZi()
		except Exception as e:
			_jurnal("lista retelei la zi: %r" % (e,))
	return (numar or None), len(getattr(lista, "hdsNumereRetea", None) or {})


def numarCanal(session):
	"""Numarul canalului redat (cifrele telecomenzii duc la el), sau None."""
	return numarSiCate(session)[0]


# ---------------------------------------------------------------- afisajul

class _Arata(object):
	"""Ce sta pe afisaj: desenul unei alegeri, cadrul lui, cand s-a citit valoarea si pana cand sta."""
	__slots__ = ("intrare", "desen", "cadru", "cadruLa", "pana", "cititLa", "pereche", "repeta", "sursa")

	def __init__(self, intrare, desen, pereche, acum, sursa):
		self.intrare = intrare
		self.desen = desen
		self.pereche = pereche
		self.cadru = 0
		self.cadruLa = acum
		self.cititLa = acum
		self.pana = None
		self.repeta = desen.bucla
		self.sursa = sursa

	def masti(self):
		return self.desen.cadre[self.cadru]


class _DataPersonaj(object):
	__slots__ = ("id", "perioada")

	def __init__(self, id_):
		self.id = id_
		self.perioada = 0


class _IntrarePersonaj(object):
	"""O expresie a personajului pe afisaj, in locul alegerii unui mesaj scurt: id-ul „personaj.<expresia>”."""
	__slots__ = ("d", "expresie")

	def __init__(self, expresie):
		self.expresie = expresie
		self.d = _DataPersonaj("personaj." + expresie.id)

	def id(self):
		return self.d.id


def cuEticheta(d, desen):
	"""Eticheta scurta a datei (1 s), apoi desenul valorii."""
	scurt = D.SCURT.get(d.id)
	if not scurt or desen.bucla:
		return desen
	cadre = [L.potrivit(scurt)] + desen.cadre
	durate = [ETICHETA_MS] + desen.durate
	return D.Desen(cadre, durate, derulat=True)


class Afisaj(object):
	"""Tine afisajul la zi: rotirea, derularea, mesajele scurte, asteptarea si luminozitatea."""

	def __init__(self, session, cale=None, ceas=None, doarOra=None):
		self.session = session
		self.cale = cale or caleDispozitiv()
		self._dags = None
		if cale is None and _dagsKeyled():
			HdsAfisajDags = _modulDags()
			if HdsAfisajDags is not None and HdsAfisajDags.disponibil(_masina()):
				self._dags = HdsAfisajDags.Panou()
				self.cale = HdsAfisajDags.DISPOZITIV
				doarOra = False
		self.ceas = ceas or time.time
		# dagsmv200 (profilOra): driverul primeste numai „HH:MM”; ce deseneaza motorul nu ajunge pe panou
		self.doarOra = profilOra() if doarOra is None else doarOra
		self.oraScrisa = None       # ultimul „HH:MM” scris cu succes
		self.oraScrisaLa = 0.0      # time.monotonic() la acea scriere
		self.ctx = D.Context(session, self.ceas)
		self.ultim = None           # ultimul sir scris cu succes (octetii, ca text latin-1)
		self.eroare = None          # ultima eroare de scriere (o singura data in jurnal)
		self.inAsteptare = False
		self.lista = []
		self.evenimente = {}
		self.previzualizare = None  # lista de pe ecranul de alegere, inainte de salvare
		self.previzualizareAsteptare = None
		self.previzualizarePana = None  # pagina web: pana cand tine previzualizarea fara o cerere noua
		self.index = 0
		self.arata = None           # alegerea de pe afisaj (lista sau asteptarea)
		self.mesajul = None         # mesajul scurt, peste lista
		self.zap = False
		self.pierdut = False        # tunerul a pierdut semnalul (evTuneFailed)
		self.motorPana = None       # pana cand se urmareste antena cu motor (dupa un zap), sau None
		self.motorMergea = False
		self.reciteste = False
		self.lumina = None          # treapta de luminozitate scrisa
		self.eroareLumina = False
		self.stinsDeAsteptare = False  # 0.8.0 FX3: the light was turned off by standby with "Nimic"
		self.lucrari = {}           # citirile de disc: cheie -> {"rezultat", "cand", "lucreaza"}
		self.zavor = threading.Lock()
		self.firPeLoc = False       # probele de pe PC: citirea de disc pe loc, fara fir
		self.legatVolum = False
		self.oprit = False
		self.pastreazaLaOprire = False  # actualizarea imaginii: „UPD” ramane pe afisaj dupa oprirea interfetei
		self.personaj = P.Personaj()    # modul „Personaj”: ce expresie si cand (setarile in citesteSetarile)
		self.scrisLa = None             # cand s-a scris ultima data (expresiile tin CADRU_MINIM_S intre scrieri)
		self.recEsuatLa = None          # cand a esuat ultima data o inregistrare
		from enigma import eTimer
		self.timer = eTimer()
		self.timer.callback.append(self._laCeas)
		self.citesteSetarile()
		if session is not None:
			nav = session.nav
			nav.event.append(self._laEveniment)
			if isinstance(getattr(nav, "record_event", None), list):
				nav.record_event.append(self._laInregistrare)
		from Components.config import config
		# setarile nu au notificari aici: ecranul si pagina web le schimba prin seteaza(), care aplica pe loc
		config.misc.standbyCounter.addNotifier(self._intraInAsteptare, initial_call=False)
		self._legaUsb(True)

	# ---- setarile ----

	def citesteSetarile(self):
		c = _cfg()
		self.lista = citesteLista(c.lista.value)
		self.evenimente = citesteEvenimente(c.evenimente.value)
		self.personaj.seteaza(c.personaj.value == "pornit", c.personaj_ritm.value, c.personaj_noaptea.value,
			self.ceas())

	def listaActiva(self):
		lista = self.previzualizare if self.previzualizare is not None else self.lista
		return lista or citesteLista(ORA)

	def viteza(self):
		try:
			return int(_cfg().viteza.value)
		except (ValueError, AttributeError):
			return int(VITEZA_IMPLICITA)

	def _trebuieNumar(self):
		ids = set(i.d.id for i in self.listaActiva())
		if ids.intersection(_CER_NUMARUL):
			return True
		f = self.evenimente.get("evenimente.zap")
		return f is not None and f.id in ("numar_nume", "numar")

	# ---- oprirea ----

	def opreste(self):
		self.oprit = True
		self.timer.stop()
		if self.session is not None:
			nav = self.session.nav
			if self._laEveniment in nav.event:
				nav.event.remove(self._laEveniment)
			rec = getattr(nav, "record_event", None)
			if isinstance(rec, list) and self._laInregistrare in rec:
				rec.remove(self._laInregistrare)
		from Components.config import config
		notificari = config.misc.standbyCounter.notifiers
		if self._intraInAsteptare in notificari:
			notificari.remove(self._intraInAsteptare)
		self._legaVolumul(False)
		self._legaUsb(False)
		if not self.pastreazaLaOprire:
			if getattr(self, "doarOra", False):
				# dagsmv200: ultima ora la zi in driver (g_LcdTimeH/M), pentru oprirea completa (neprobat ca ajunge acolo)
				self.scrieOra(forteaza=True)
			else:
				self.scrie(GOL)
		if getattr(self, "_dags", None) is not None:
			try:
				self._dags.opreste()
			except OSError as e:
				_jurnal("inchiderea panoului: %s" % e)

	# ---- scrierea ----

	def scrie(self, sir):
		"""Scrie sirul de LATIME octeti (text latin-1, din HdsAfisajLitere.octeti) in dispozitiv."""
		from Components.HdsAfisajCompat import permite
		if not permite("text", color=False):
			return False
		sir = (sir + GOL)[:LATIME]
		if getattr(self, "doarOra", False):
			if not self.scrieOra():
				return False
			self.ultim = sir
			return True
		try:
			inainte = _inainteIO(self.cale)
			lcd = _lcdDuo2()
			if lcd is not None:
				masti = mastiDinSir(sir)
				if getattr(self, "_duoCompact", False):
					scris = lcd.writeHdsDuo2(*masti, True)
				else:
					scris = lcd.writeHdsDuo2(*masti)
				if scris != 140 * 32:
					raise OSError(errno.EIO, _("Scriere VFD incompletă."))
			elif getattr(self, "_dags", None) is not None:
				self._dags.scrie(mastiDinSir(sir))
			else:
				fd = os.open(self.cale, _DESCHIDERE)
				try:
					os.write(fd, sir.encode("latin-1"))
				finally:
					os.close(fd)
			_dupaIO(self.cale, inainte)
		except (OSError, UnicodeError) as e:
			if 'inainte' in locals():
				_dupaIO(self.cale, inainte)
			if self.eroare != getattr(e, "errno", -1):
				_jurnal("nu pot scrie in %s: %s" % (self.cale, e))
			self.eroare = getattr(e, "errno", -1)
			return False
		self.eroare = None
		self.ultim = sir
		return True

	def scrieOra(self, forteaza=False):
		"""dagsmv200: scrie ora locala „HH:MM” (exact 5 octeti, fara linie noua) in /dev/dbox/lcd0. Fara `forteaza`,
		numai cand s-a schimbat minutul sau au trecut DAGS_REIMPROSPATARE_S (o scriere tarzie in /proc/progress pune
		„Ld..” peste ora)."""
		from Components.HdsAfisajCompat import permite
		if not permite("text", color=False):
			return False
		text = time.strftime("%H:%M", time.localtime(self.ceas()))
		acum = time.monotonic()
		if (not forteaza and self.eroare is None and text == self.oraScrisa
				and acum - self.oraScrisaLa < DAGS_REIMPROSPATARE_S):
			return True
		try:
			inainte = _inainteIO(self.cale)
			try:
				fd = os.open(self.cale, _DESCHIDERE)
				try:
					os.write(fd, text.encode("ascii"))
				finally:
					os.close(fd)
			finally:
				_dupaIO(self.cale, inainte)
		except OSError as e:
			if self.eroare != getattr(e, "errno", -1):
				_jurnal("nu pot scrie ora in %s: %s" % (self.cale, e))
			self.eroare = getattr(e, "errno", -1)
			return False
		self.eroare = None
		self.oraScrisa = text
		self.oraScrisaLa = acum
		return True

	def masti(self):
		"""Mastile de pe afisaj acum (dupa ultimul sir scris)."""
		if getattr(self, "doarOra", False):
			if self.oraScrisa is None:
				return mastiDinSir(None)
			return mastiDinSir(L.octetiText(self.oraScrisa.replace(":", "")).decode("latin-1"))
		return mastiDinSir(self.ultim)

	# ---- pasul ----

	def _laCeas(self):
		if self.oprit:
			return
		try:
			from Components.HdsAfisajCompat import actualizeazaLeduri
			actualizeazaLeduri()
			ms = self.pas()
		except Exception as e:
			_jurnal("pasul afisajului: %r" % (e,))
			ms = int(DORMI_MAXIM_S * 1000)
		if getattr(self, "doarOra", False) and not self.oprit:
			# dagsmv200: ora se tine pe panou si cand pasul motorului cade
			try:
				self.scrieOra()
			except Exception as e:
				_jurnal("ora pe afisaj: %r" % (e,))
		# Vedem repede pornirea sau oprirea unui plugin de afisaj.
		self.timer.start(min(ms, 1000), True)

	def acum(self):
		"""Un pas pe loc (dupa o schimbare), apoi ceasul se pune din nou."""
		self.timer.stop()
		self._laCeas()

	actualizeaza = acum

	def reporneste(self):
		"""Alegerea de acum se ia de la capat (setarile s-au schimbat)."""
		self.arata = None
		self.index = 0
		self.acum()

	def permiteMotor(self):
		from Components.HdsAfisajCompat import permite
		color = hasattr(self, "infoColor")
		return permite("lcd" if color else "text", color=color)


	def pas(self, acum=None):
		"""Un pas: cadrul de acum pe afisaj; intoarce cate ms pana la pasul urmator."""
		if not self.permiteMotor():
			self._cedat = True
			return 1000
		if getattr(self, "_cedat", False):
			self._cedat = False
			self.ultim, self.lumina, self.arata = None, None, None
		acum = self.ceas() if acum is None else acum
		self._legaVolumul(True)
		if self.previzualizarePana is not None and acum + TOLERANTA_S >= self.previzualizarePana:
			# pagina web care a previzualizat s-a inchis fara „Salvează” sau „Renunță”: inapoi la lista salvata
			self.previzualizare = None
			self.previzualizareAsteptare = None
			self.previzualizarePana = None
			self.arata = None
			self.index = 0
		if self.zap:
			self._zapul(acum)
		if self.pierdut:
			self._pierdutul()
		if self.motorPana is not None:
			self._motorul(acum)
		if self.mesajul is not None and acum + TOLERANTA_S >= self.mesajul.pana:
			self.mesajul = None
			self.arata = None      # alegerea intrerupta reia de la capat
		self._personajul(acum)
		if self.mesajul is not None:
			a = self.mesajul
		elif self.inAsteptare:
			a = self._asteptare(acum)
		else:
			a = self._rotire(acum)
		self._avanseaza(a, acum)
		sir = L.octeti(a.masti()).decode("latin-1")
		compact = a.intrare.d.id in ("ceas.ora", "asteptare.ora", "asteptare.ora_data")
		# dupa o scriere cazuta se incearca din nou, chiar daca sirul e acelasi cu ultimul scris
		if sir != self.ultim or self.eroare is not None or compact != getattr(self, "_duoCompact", False):
			self._duoCompact = compact
			if self.scrie(sir):
				self.scrisLa = acum
		self._lumineaza(acum)
		return self._pana(a, acum)

	def _pana(self, a, acum):
		"""Milisecundele pana la pasul urmator: cadrul urmator, sfarsitul alegerii, recitirea valorii, cel mult
		DORMI_MAXIM_S (luminozitatea de noapte, alegerile care reapar)."""
		cand = [acum + DORMI_MAXIM_S]
		ms = a.desen.durate[a.cadru]
		if len(a.desen.cadre) > 1 and ms > 0 and (a.repeta or a.cadru + 1 < len(a.desen.cadre)):
			cand.append(a.cadruLa + ms / 1000.0)
		if a.pana is not None:
			cand.append(a.pana)
		if self.previzualizarePana is not None:
			cand.append(self.previzualizarePana)
		if self.motorPana is not None:
			cand.append(acum + MOTOR_PAS_S)
		if self.mesajul is None:
			r = self._candCiteste(a)
			if r is not None:
				cand.append(r)
		r = self._personajCand(acum)
		if r is not None:
			cand.append(r)
		return max(20, int((min(cand) - acum) * 1000.0 + 0.5))

	def _avanseaza(self, a, acum):
		n = len(a.desen.cadre)
		pasi = 0
		while n > 1 and pasi <= n:
			ms = a.desen.durate[a.cadru]
			if ms <= 0:
				break
			sfarsit = a.cadruLa + ms / 1000.0
			if acum + TOLERANTA_S < sfarsit:
				break
			if a.cadru + 1 < n:
				a.cadru += 1
			elif a.repeta:
				a.cadru = 0
			else:
				break
			a.cadruLa = sfarsit
			pasi += 1
		if pasi > n:
			a.cadruLa = acum     # ceasul a intarziat mult: nu se prind din urma toti pasii

	# ---- valorile ----

	def _valoare(self, d):
		v = D.citeste(d, self.ctx)
		if isinstance(v, D.Lucru):
			return self._dinFir(v, d)
		return v

	def _dinFir(self, lucru, d):
		acum = self.ceas()
		with self.zavor:
			st = self.lucrari.get(lucru.cheie)
			vechi = st is None or (not st["lucreaza"] and acum - st["cand"] >= max(1.0, d.perioada))
		if vechi:
			self._pornesteLucrul(lucru)
			with self.zavor:
				st = self.lucrari.get(lucru.cheie)
		if st is None or st["rezultat"] is None:
			return None
		try:
			return lucru.transforma(st["rezultat"])
		except Exception:
			return None

	def _pornesteLucrul(self, lucru):
		with self.zavor:
			st = self.lucrari.setdefault(lucru.cheie, {"rezultat": None, "cand": 0.0, "lucreaza": False})
			if st["lucreaza"]:
				return
			st["lucreaza"] = True
		ceas = self.ceas

		def lucreaza():
			try:
				r = lucru.functie()
			except Exception:
				r = None
			with self.zavor:
				st["rezultat"] = r
				st["cand"] = ceas()
				st["lucreaza"] = False
		if self.firPeLoc:
			lucreaza()
			return
		fir = threading.Thread(target=lucreaza, name="HdsAfisaj")
		fir.daemon = True
		fir.start()

	def _candCiteste(self, a):
		p = a.intrare.d.perioada
		if p <= 0:
			return None
		if p == 60:
			return (int(a.cititLa // 60) + 1) * 60.0 + 0.2     # inceputul minutului urmator
		if p == 1:
			return int(a.cititLa) + 1.05
		return a.cititLa + p

	def _fa(self, intrare, acum, singur, sursa):
		"""Citeste valoarea si face desenul unei alegeri; None cand nu e nimic de aratat."""
		v = self._valoare(intrare.d)
		per = D.pereche(intrare.d, intrare.f, v)
		desen = D.deseneaza(per, self.viteza(), singur)
		if desen is None:
			return None
		if intrare.eticheta:
			desen = cuEticheta(intrare.d, desen)
		a = _Arata(intrare, desen, per, acum, sursa)
		a.repeta = singur or intrare.durata > 0 or desen.bucla
		if not singur:
			a.pana = acum + self._durata(intrare, desen)
		return a

	def _durata(self, intrare, desen):
		if intrare.durata:
			return float(intrare.durata)
		if desen.fix():
			return DURATA_FIXA_S
		total = desen.durataTotala() / 1000.0
		if desen.bucla:
			return max(DURATA_BUCLA_S, total)
		if desen.durate[-1] <= 0:
			return total + DURATA_FIXA_S
		return total

	def _reciteste(self, a, acum, singur):
		"""Valoarea alegerii de pe afisaj, citita din nou. False cand nu mai e nimic de aratat."""
		a.cititLa = acum
		v = self._valoare(a.intrare.d)
		per = D.pereche(a.intrare.d, a.intrare.f, v)
		if per is None:
			return False
		if per == a.pereche:
			return True
		desen = D.deseneaza(per, self.viteza(), singur)
		if desen is None:
			return False
		if a.intrare.eticheta:
			desen = cuEticheta(a.intrare.d, desen)
		a.pereche = per
		if desen.cadre == a.desen.cadre:
			return True
		if not (a.desen.fix() and desen.fix()):
			a.cadru = 0
			a.cadruLa = acum
		a.desen = desen
		return True

	def _deCitit(self, a, acum):
		r = self._candCiteste(a)
		return r is not None and acum + TOLERANTA_S >= r

	# ---- lista si asteptarea ----

	def _rotire(self, acum):
		lista = self.listaActiva()
		a = self.arata
		if a is None or a.sursa != "rotire":
			return self._porneste(lista, self.index, acum)
		if a.pana is not None and acum + TOLERANTA_S >= a.pana:
			return self._porneste(lista, self.index + 1, acum)
		if self.reciteste or self._deCitit(a, acum):
			self.reciteste = False
			if not self._reciteste(a, acum, len(lista) == 1):
				return self._porneste(lista, self.index + 1, acum)
		return a

	def _porneste(self, lista, start, acum):
		n = len(lista)
		for k in range(n):
			i = (start + k) % n
			a = self._fa(lista[i], acum, n == 1, "rotire")
			if a is not None:
				self.index = i
				self.arata = a
				return a
		# nimic de aratat acum: ora, pana la urmatoarea incercare
		d, f = D.alegere(ORA)
		a = self._fa(Intrare(d, f), acum, True, "rotire")
		a.pana = acum + DURATA_FIXA_S
		self.index = (start - 1) % n if n else 0     # urmatoarea incercare porneste tot de la `start`
		self.arata = a
		return a

	def _asteptare(self, acum):
		a = self.arata
		if a is not None and a.sursa == "asteptare" and not self.reciteste and not self._deCitit(a, acum):
			return a
		self.reciteste = False
		cheie = self.previzualizareAsteptare or _cfg().asteptare.value
		d, f = D.alegere(ALEGERE_ASTEPTARE.get(cheie, ALEGERE_ASTEPTARE[ASTEPTARE_IMPLICIT]))
		nou = self._fa(Intrare(d, f), acum, True, "asteptare")
		if nou is None:
			d, f = D.alegere(ALEGERE_ASTEPTARE["ora"])
			nou = self._fa(Intrare(d, f), acum, True, "asteptare")
		if a is not None and a.sursa == "asteptare" and nou.desen.cadre == a.desen.cadre:
			a.cititLa = acum       # acelasi desen: animatia (ora si data pe rand) merge mai departe
			return a
		self.arata = nou
		return nou

	# ---- mesajele scurte ----

	def mesaj(self, id_data, valoare, secunde=None):
		"""Un mesaj scurt peste lista (volumul, cifrele tastate, canalul nou...), numai daca e ales si receptorul nu e
		in asteptare. Intoarce True daca s-a aratat. Unele mesaje sunt si evenimente ale personajului: expresia lor
		trece dupa mesaj (sau singura, cand mesajul nu e ales)."""
		self._personajEveniment(_PERSONAJ_LA_MESAJ.get(id_data), valoare)
		if not self._puneMesaj(id_data, valoare, secunde):
			return False
		self.acum()
		return True

	def _puneMesaj(self, id_data, valoare, secunde=None):
		f = self.evenimente.get(id_data)
		d = D.DUPA_ID.get(id_data)
		if f is None or d is None or self.inAsteptare or self.oprit:
			return False
		per = D.pereche(d, f, valoare)
		acum = self.ceas()
		m = self.mesajul
		if m is not None and m.intrare.d.id == id_data and m.pereche == per and per is not None and (m.desen.bucla or
				m.desen.fix()):
			# acelasi mesaj, aceeasi valoare, desen fix sau in bucla (antena care merge, progresul care sta): numai tine
			# mai mult, fara sa reia animatia de la capat
			m.pana = max(m.pana, acum + (secunde if secunde is not None else MESAJ_S))
			return True
		desen = D.deseneaza(per, self.viteza())
		if desen is None:
			return False
		if secunde is None:
			if desen.derulat and not desen.bucla:
				secunde = desen.durataTotala() / 1000.0
			else:
				secunde = MESAJ_S
		a = _Arata(Intrare(d, f), desen, per, acum, "mesaj")
		a.pana = acum + secunde
		self.mesajul = a
		return True

	def gataMesaj(self, id_data, dupa=0.0):
		"""Mesajul `id_data` (daca e pe afisaj) se incheie acum, sau peste `dupa` secunde."""
		if self.mesajul is not None and self.mesajul.intrare.d.id == id_data:
			self.mesajul.pana = min(self.mesajul.pana, self.ceas() + dupa)
			self.acum()

	# ---- evenimentele ----

	def _laEveniment(self, ev):
		try:
			from enigma import iPlayableService
		except ImportError:
			return
		if ev == iPlayableService.evStart:
			# lista de canale e deja pe canalul nou dupa ce bucla termina zap-ul: numararea se face atunci, o data;
			# la evEnd nu se scrie nimic (intre doua numere ar aparea ora)
			self.zap = True
			self.timer.start(0, True)
		elif ev == iPlayableService.evTuneFailed:
			# semnalul s-a pierdut (la zap sau pe acelasi canal): numai „----”, daca e ales; canalul e acelasi
			self.pierdut = True
			self.timer.start(0, True)
		elif ev is not None and ev in [getattr(iPlayableService, n, None) for n in _EV_INFO]:
			self.ctx.laInfo()
			self.reciteste = True
			self.timer.start(0, True)

	def _pierdutul(self):
		self.pierdut = False
		self.ctx.laInfo()
		self.reciteste = True
		self._puneMesaj("evenimente.fara_semnal", True)
		self._personajEveniment("semnal", pas=False)

	def _zapul(self, acum=None):
		self.zap = False
		self.ctx.laZap()
		if self._trebuieNumar():
			ids = set(i.d.id for i in self.listaActiva())
			numar, cate = numarSiCate(self.session, "canal.cate" in ids)
			self.ctx.numar = numar
			self.ctx.cate = cate
			self.ctx.numarAflat = True
		if self.arata is not None and self.arata.sursa == "rotire":
			self.arata = None          # alegerea de acum, cu valorile canalului nou
		if self.mesajul is not None and self.mesajul.intrare.d.id in _SE_INCHEIE_LA_ZAP:
			self.mesajul = None        # cifrele tastate au dus aici; numele si semnalul canalului vechi nu mai sunt
		if "evenimente.motor" in self.evenimente:
			self.motorPana = (self.ceas() if acum is None else acum) + MOTOR_ASTEAPTA_S
		if "evenimente.zap" in self.evenimente:
			self._puneMesaj("evenimente.zap", (self.ctx.numar, self.ctx.numeServiciu()))
		self._personajEveniment("canal", pas=False)

	def _motorul(self, acum):
		"""Antena cu motor, dupa un zap: cat se misca, mesajul ei (sagetile sau pozitia); la sosire, pozitia. Starea
		vine din Components/HdsMotorStare.py (o intrebare in nucleu), o data pe secunda, numai in fereastra de dupa zap
		si cat merge antena."""
		s = D.stareMotor()
		if s is not None and s.get("misca"):
			self.motorMergea = True
			self.motorPana = acum + MOTOR_PAS_S * 2
			self._puneMesaj("evenimente.motor", s, MOTOR_MESAJ_S)
			return
		if self.motorMergea:
			self.motorMergea = False
			self.motorPana = None
			if s is not None and s.get("grade") is not None and self._puneMesaj("evenimente.motor", s, MESAJ_S):
				return
			if self.mesajul is not None and self.mesajul.intrare.d.id == "evenimente.motor":
				self.mesajul.pana = acum
			return
		if acum + TOLERANTA_S >= self.motorPana:
			self.motorPana = None

	def _dupaZap(self):
		"""Zap-ul, pe loc (acelasi drum ca dupa evStart)."""
		self.zap = True
		self.acum()

	def _laInregistrare(self, serviciu, ev):
		try:
			from enigma import iRecordableService
		except ImportError:
			return
		if ev == getattr(iRecordableService, "evStart", None):
			if not self.mesaj("evenimente.rec", True):
				self.reciteste = True
				self.timer.start(0, True)
		elif ev == getattr(iRecordableService, "evEnd", None):
			# inregistrarea s-a terminat: zambetul, afara de cazul ca a esuat de curand
			acum = self.ceas()
			if self.recEsuatLa is None or not 0.0 <= acum - self.recEsuatLa <= REC_ESUAT_S:
				self._personajEveniment("rec_gata", pas=False)
			self.reciteste = True
			self.timer.start(0, True)
		elif ev in [getattr(iRecordableService, n, None) for n in _REC_ESUAT]:
			self.recEsuatLa = self.ceas()
			self._personajEveniment("rec_esuat")

	def _laPartitie(self, actiune, partitie):
		if actiune == "add" and getattr(partitie, "is_hotplug", False):
			self.mesaj("evenimente.usb", True)

	def _legaUsb(self, leaga):
		try:
			from Components.Harddisk import harddiskmanager
			lista = harddiskmanager.on_partition_list_change
		except Exception:
			return
		if leaga and self._laPartitie not in lista:
			lista.append(self._laPartitie)
		elif not leaga and self._laPartitie in lista:
			lista.remove(self._laPartitie)

	def _legaVolumul(self, leaga):
		"""Volumul (notificatorul config.audio.volume, scris de VolumeControl la fiecare schimbare) si mutul (fereastra
		Mute). VolumeControl apare dupa pornirea afisajului, deci legarea se incearca la fiecare pas pana reuseste."""
		if leaga == self.legatVolum:
			return
		try:
			from Components.config import config
			from Components.VolumeControl import VolumeControl
			vc = VolumeControl.instance
			volum = config.audio.volume
		except Exception:
			return
		if vc is None:
			return
		mut = getattr(getattr(vc, "muteDialog", None), "onShow", None)
		if leaga:
			volum.addNotifier(self._laVolum, initial_call=False)
			if isinstance(mut, list):
				mut.append(self._laMut)
		else:
			if self._laVolum in volum.notifiers:
				volum.notifiers.remove(self._laVolum)
			if isinstance(mut, list) and self._laMut in mut:
				mut.remove(self._laMut)
		self.legatVolum = leaga

	def _laVolum(self, element):
		try:
			self.mesaj("evenimente.volum", int(element.value))
		except (TypeError, ValueError):
			pass

	def _laMut(self):
		self.mesaj("evenimente.mut", True)

	def _intraInAsteptare(self, element):
		try:
			from Screens.Standby import inStandby
		except ImportError:
			inStandby = None
		if inStandby is None:
			return
		self.inAsteptare = True
		self.mesajul = None
		self.arata = None
		if self._iesiDinAsteptare not in inStandby.onClose:
			inStandby.onClose.append(self._iesiDinAsteptare)
		self._personajEveniment("asteptare", pas=False)
		self.acum()

	def _iesiDinAsteptare(self):
		self.inAsteptare = False
		self.arata = None
		# o scriere din asteptare poate fi aruncata de driver (vfd 0 si „off”): urmatorul sir se scrie oricum
		self.ultim = None
		self._personajEveniment("iesire_asteptare", pas=False)
		self.acum()

	# ---- personajul ----

	def _starePersonaj(self, acum):
		"""Ce trebuie sa stie HdsAfisajPersonaj.Personaj la pasul de acum (HdsAfisajPersonaj.Stare)."""
		m = self.mesajul
		stins = False
		if self.inAsteptare:
			stins = (self.previzualizareAsteptare or _cfg().asteptare.value) == "stins"
		return P.Stare(ocupat=m is not None and m.sursa != "personaj", inExpresie=m is not None and m.sursa == "personaj",
			inAsteptare=self.inAsteptare, stins=stins, noapte=self.esteNoapte(acum),
			previzualizare=self.previzualizare is not None,
			scrieDe=(self.scrisLa + P.CADRU_MINIM_S) if self.scrisLa is not None else 0.0)

	def _personajul(self, acum):
		"""Expresia personajului care incepe acum (a unui eveniment sau la intamplare), ca mesaj cu sursa „personaj”."""
		if not self.personaj.pornit:
			return
		e = self.personaj.pas(acum, self._starePersonaj(acum))
		if e is not None:
			self._puneExpresia(e, acum)

	def _puneExpresia(self, e, acum):
		desen = P.desen(e)
		a = _Arata(_IntrarePersonaj(e), desen, ("personaj", e.id), acum, "personaj")
		a.pana = acum + desen.durataTotala() / 1000.0
		self.mesajul = a

	def _personajCand(self, acum):
		"""Cand vine urmatoarea expresie (pentru ceasul motorului), sau None."""
		if not self.personaj.pornit:
			return None
		return self.personaj.cand(acum, self._starePersonaj(acum))

	def _personajEveniment(self, nume, valoare=None, pas=True):
		"""Un eveniment al personajului. pas=True: in afara pasului motorului, deci pasul se face imediat dupa."""
		if nume is None or self.oprit or not self.personaj.pornit:
			return
		if self.personaj.eveniment(nume, self.ceas(), valoare) and pas:
			self.timer.start(0, True)

	def arataExpresia(self, e):
		"""Previzualizarea din ecran si din pagina web: expresia pe afisaj acum, o data (si cu modul oprit)."""
		self._puneExpresia(e, self.ceas())
		self.acum()

	# ---- luminozitatea ----

	def esteNoapte(self, acum=None):
		"""Ora de acum e in noaptea afisajului („Noaptea începe”, „Noaptea se termină”): luminozitatea si personajul."""
		c = _cfg()
		h = time.localtime(self.ceas() if acum is None else acum).tm_hour
		try:
			de_la, pana_la = int(c.noapte_de_la.value), int(c.noapte_pana_la.value)
		except ValueError:
			de_la, pana_la = int(NOAPTE_DE_LA_IMPLICIT), int(NOAPTE_PANA_LA_IMPLICIT)
		return (h >= de_la or h < pana_la) if de_la > pana_la else (de_la <= h < pana_la)

	def treaptaDorita(self, acum=None):
		"""Treapta 1-7 pentru ora de acum; 0 stinge, None nu schimba lumina."""
		c = _cfg()
		zi, noapte = c.luminozitate.value, c.luminozitate_noapte.value
		if zi == LUMINA_NESCHIMBATA and noapte == NOAPTE_LA_FEL:
			return None
		noaptea = self.esteNoapte(acum)
		if noaptea and noapte != NOAPTE_LA_FEL:
			return 0 if noapte == LUMINA_OPRITA else int(noapte)
		if zi == LUMINA_OPRITA:
			return 0
		# ziua „neschimbata” dupa o noapte mai slaba: inapoi la treapta cea mai mare
		return int(zi) if zi != LUMINA_NESCHIMBATA else len(TREPTE_LUMINA)

	def stinsInAsteptare(self):
		"""0.8.0 FX3: in standby with "Nimic (afișaj stins)" the front light goes off too (brightness 0), not only the
		text. On Vu+ Zero 4K the lit logo stayed on at the day level."""
		return (getattr(self, "inAsteptare", False) and getattr(self, "previzualizareAsteptare", None) is None
			and _cfg().asteptare.value == "stins")

	def _lumineaza(self, acum):
		from Components.HdsAfisajCompat import permite
		if not permite("lumina", color=False):
			self.lumina = None
			return
		cale, trepte = caleLumina()
		if self.stinsInAsteptare() and not tineCipAprins():
			treapta = 0
			self.stinsDeAsteptare = True
		else:
			treapta = self.treaptaDorita(acum)
			if getattr(self, "stinsDeAsteptare", False):
				# out of standby: the level chosen for the hour; with the brightness left unchanged, the top step (as
				# after a dimmer night in treaptaDorita), since the light was turned off by us
				self.stinsDeAsteptare = False
				if treapta is None:
					treapta = len(trepte) if trepte else None
		if self.stinsInAsteptare() and tineCipAprins() and treapta == 0:
			treapta = 1
		if treapta is None or treapta == self.lumina:
			return
		if cale is None:
			return
		try:
			with open(cale, "w", encoding="ascii") as f:
				f.write(valoareLumina(treapta, trepte))
			self.lumina = treapta
			self.eroareLumina = False
		except (IOError, OSError) as e:
			if not self.eroareLumina:
				_jurnal("nu pot scrie luminozitatea: %s" % e)
			self.eroareLumina = True

	# ---- starea, pentru ecran si web ----

	def textAcum(self):
		"""Ce arata afisajul, ca text de citit (ecranul si pagina web): textul intreg al alegerii, fara derulare."""
		a = self.mesajul or self.arata
		if a is None or not a.pereche:
			return u""
		fel, continut = a.pereche
		if fel in ("fix", "dreapta", "derulat", "punct"):
			return L.transcrie(continut)
		if fel == "bara":
			return u"%d%%" % int(round(max(0.0, min(1.0, float(continut))) * 100))
		if fel == "alternat":
			return u" / ".join(L.transcrie(x) for x in continut)
		if fel == "secventa":
			return u" ".join(L.transcrie(x[1]) for x in continut)
		if fel == "personaj":
			return P.textAcum(continut)
		return u""

	def ceArata(self):
		"""(sursa, id-ul alegerii) de pe afisaj acum: sursa e „rotire”, „asteptare” sau „mesaj”."""
		a = self.mesajul or self.arata
		if a is None:
			return None, None
		return a.sursa, a.intrare.id()


# citirile care fac diferente intre doua momente (procesorul, reteaua, debitul frecventei): o citire la deschidere, ca
# prima valoare aratata sa aiba deja una de dinainte
_CU_DIFERENTA = ("receptor.incarcare", "retea.viteza", "semnal.debit")


class Valori(object):
	"""Valorile de acum pentru ecranul de alegere si pentru pagina web: citite cu un Context al lor (numarul canalului
	numarat o data, la deschidere); citirile de disc raman cele tinute de afisaj (sau lipsesc, si se arata exemplul).
	O data se citeste o singura data pe moment (cel mult o data pe secunda, sau cat perioada ei, cel mult VALOARE_S):
	formatele aceleiasi date dintr-o grupa au aceeasi valoare, iar o citire cu diferenta nu se face de doua ori la rand."""

	VALOARE_S = 5.0

	def __init__(self, session):
		self.session = session
		self.ctx = D.Context(session)
		self.numaratLa = 0.0
		self._memo = {}
		for id_ in _CU_DIFERENTA:
			d = D.DUPA_ID.get(id_)
			if d is not None:
				D.citeste(d, self.ctx)

	def reimprospateaza(self):
		"""Inaintea unei noi citiri (pagina web, la cateva secunde): informatiile serviciului se citesc din nou, iar
		citirile care fac diferente (procesorul, reteaua) raman legate de cea de dinainte; numarul canalului se
		numara din nou cel mult o data la RENUMARARE_S."""
		self.ctx.laInfo()
		if self.ctx.ceas() - self.numaratLa >= RENUMARARE_S:
			self.ctx.numarAflat = False
			for id_ in _CER_NUMARUL:
				self._memo.pop(id_, None)

	def _numara(self):
		"""Numarul canalului si cate canale are buchetul: de la afisaj, daca le-a numarat, altfel o data aici."""
		if self.ctx.numarAflat:
			return
		self.ctx.numarAflat = True
		self.numaratLa = self.ctx.ceas()
		a = _afisaj
		if a is not None and a.ctx.numarAflat and a.ctx.cate is not None:
			self.ctx.numar, self.ctx.cate = a.ctx.numar, a.ctx.cate
			return
		try:
			self.ctx.numar, self.ctx.cate = numarSiCate(self.session, True)
		except Exception as e:
			_jurnal("numarul canalului: %r" % (e,))

	def valoare(self, d):
		acum = self.ctx.ceas()
		m = self._memo.get(d.id)
		if m is not None and acum - m[0] < min(self.VALOARE_S, max(1.0, d.perioada)) and acum >= m[0]:
			return m[1]
		v = self._citeste(d)
		self._memo[d.id] = (acum, v)
		return v

	def _citeste(self, d):
		if d.id in _CER_NUMARUL:
			self._numara()
		v = D.citeste(d, self.ctx)
		if isinstance(v, D.Lucru):
			a = _afisaj
			st = a.lucrari.get(v.cheie) if a is not None else None
			if not st or st.get("rezultat") is None:
				return None
			try:
				return v.transforma(st["rezultat"])
			except Exception:
				return None
		return v

	def desen(self, d, f, viteza, singur=False):
		"""(Desen, exemplu) pentru o alegere: valoarea de acum, altfel exemplul (exemplu=True)."""
		desen = D.deseneaza(D.pereche(d, f, self.valoare(d)), viteza, singur)
		if desen is not None:
			return desen, False
		return D.desenExemplu(d, f, viteza, singur), True


def mastiDinSir(sir):
	"""Mastile pe care le aprinde un sir scris in afisaj (inversul lui HdsAfisajLitere.octeti)."""
	if not sir:
		return [L.GOL] * LATIME
	invers = _inversOcteti()
	return [invers.get(ord(c), L.GOL) for c in (sir + GOL)[:LATIME]]


_INVERS = {}


def _inversOcteti():
	if not _INVERS:
		for m, o in L.OCTET_PENTRU_FORMA.items():
			_INVERS[o] = m
	return _INVERS


_afisaj = None


def porneste(session):
	"""Din mytest.py, dupa ce exista sesiunea. Fara afisaj nu face nimic."""
	global _COLOR_INCHIS
	_COLOR_INCHIS = False
	initConfig()
	from Components import HdsAfisajPagini as PP
	PP.porneste(session)
	from Components import HdsAfisajTableta as AT
	AT.porneste(session)
	aplicaLeduri(forteaza=True)
	try:
		legaLedInAsteptare()
	except Exception as e:
		_jurnal("ledul in asteptare: %r" % (e,))
	_pornesteAfisaj(session)


def _pornesteAfisaj(session):
	global _afisaj
	if _COLOR_INCHIS or _afisaj is not None:
		return
	if "info" not in _COLOR:
		# Nu alegem protocolul celor patru cifre cat timp geometria este necunoscuta.
		_COLOR_SESIUNE[:] = [session]
		_cereColor()
		return
	if not disponibil() or monocromDisponibil():
		# Panoul bitmap este scris numai de desktopul LCD, niciodata cu textul celor patru cifre.
		return
	info = colorInfo()
	if info is not None:
		from Components.HdsAfisajColor import Afisaj as AfisajColor
		_afisaj = AfisajColor(session, info=info)
	else:
		_afisaj = Afisaj(session)
	_afisaj.acum()
	_afisaj.mesaj("evenimente.pornire", True)


def opreste():
	"""La iesirea din enigma2: afisajul ramane gol (in oprirea completa il tine microcontrolerul)."""
	global _afisaj, _COLOR_INCHIS
	_COLOR_INCHIS = True
	_COLOR_SESIUNE[:] = []
	_opresteCeasColor()
	from Components import HdsAfisajPagini as PP
	PP.opreste()
	from Components import HdsAfisajTableta as AT
	AT.opreste()
	if _afisaj is not None:
		_afisaj.opreste()
		_afisaj = None


def actualizeaza():
	from Components import HdsAfisajTableta as AT
	AT.actualizeaza()
	aplicaLeduri()
	if _afisaj is not None:
		_afisaj.acum()


def arataInAsteptare():
	"""False numai cand asteptarea e „nimic” (stins); pentru /proc/stb/power/vfd (Components/HdsStandbyTv.py) si
	power4x7standby (aplicaAfisajInAsteptare)."""
	try:
		return _cfg().asteptare.value != "stins"
	except Exception as e:
		_jurnal("asteptarea: %r" % (e,))
		return True


def _motoare():
	from Components import HdsAfisajTableta as AT
	tableta = getattr(AT._serviciu, "motor", None)
	return [m for m in (_afisaj, tableta) if m is not None]


def motorPornit():
	"""Porneste urmarirea antenei si fara zap, pe fiecare afisaj activ."""
	for motor in _motoare():
		try:
			if "evenimente.motor" in motor.evenimente and not motor.inAsteptare:
				motor.motorPana = motor.ceas() + MOTOR_ASTEAPTA_S
				motor.timer.start(0, True)
		except Exception as e:
			_jurnal("motorul: %r" % (e,))


ACTUALIZARE_S = 3600.0


def actualizare(pornita=True, procent=None):
	"""Actualizarea imaginii (ecranul de actualizare, inainte de scriere): „UPD” (sau U si procentul) pe afisaj, daca
	mesajul „Actualizarea imaginii” e ales, si afisajul nu se mai goleste la oprirea interfetei (scrierea merge cu
	enigma2 oprit, deci „UPD” ramane cat scrie). pornita=False: scrierea nu a pornit, afisajul revine. Nu arunca."""
	reusit = False
	for motor in _motoare():
		try:
			if not pornita:
				motor.pastreazaLaOprire = False
				motor.gataMesaj("evenimente.actualizare")
				reusit = True
				continue
			arata = motor.mesaj("evenimente.actualizare", True if procent is None else int(procent), ACTUALIZARE_S)
			motor.pastreazaLaOprire = bool(arata)
			reusit = bool(arata) or reusit
		except Exception as e:
			_jurnal("actualizarea: %r" % (e,))
	return reusit


def arataExpresia(id_expresie):
	"""Ecranul si pagina web: expresia aleasa a personajului pe afisaj, acum, o data (si cu modul oprit). Intoarce
	(reusit, mesaj)."""
	e = P.expresie(id_expresie)
	if e is None:
		return False, _("Valoarea „%s” nu se poate alege aici.") % ("%s" % id_expresie)[:20]
	from Components import HdsAfisajTableta as AT
	tableta = AT.expresie(id_expresie)
	if _afisaj is None:
		return (True, P.textArata(e)) if tableta else (False, _("Afișajul pornește după ce receptorul termină pornirea."))
	try:
		_afisaj.arataExpresia(e)
	except Exception as eroare:
		_jurnal("expresia %s: %r" % (e.id, eroare))
		return False, _("Afișajul nu primește textul. Repornește receptorul.")
	return True, P.textArata(e)


def mesaj(id_data, valoare, secunde=None):
	"""Pentru alte module: un mesaj scurt pe afisaj (de ex. progresul unei cautari). Nu arunca."""
	from Components import HdsAfisajTableta as AT
	tableta = AT.mesaj(id_data, valoare, secunde)
	if _afisaj is None:
		return tableta
	try:
		return _afisaj.mesaj(id_data, valoare, secunde)
	except Exception as e:
		_jurnal("mesaj %s: %r" % (id_data, e))
		return False


def cifre(text):
	"""Cifrele tastate pe telecomanda (fereastra NumberZap), pana la ultima + CIFRE_S."""
	return mesaj("evenimente.cifre", text, CIFRE_S)


def cifreGata():
	"""Fereastra NumberZap s-a inchis: cifrele raman cel mult CIFRE_DUPA_OK_S, pana la zap (evStart le incheie), ca
	intre cifre si canalul nou sa nu apara valorile canalului vechi."""
	for motor in _motoare():
		try:
			motor.gataMesaj("evenimente.cifre", CIFRE_DUPA_OK_S)
		except Exception as e:
			_jurnal("cifrele: %r" % (e,))


def stare():
	"""Pentru ecran si pentru GET /api/afisaj."""
	from Components import HdsAfisajPagini as PP
	c = _cfg()
	from Components.HdsAfisajCompat import stare as stareCompat
	compat = stareCompat(color=esteColor())
	if _afisaj is not None:
		masti = _afisaj.masti() if _afisaj.ultim is not None else [L.GOL] * LATIME
		in_asteptare = _afisaj.inAsteptare
		scris = _afisaj.eroare is None and _afisaj.ultim is not None
		sursa, alegerea = _afisaj.ceArata()
		text = _afisaj.textAcum()
	else:
		masti = [L.GOL] * LATIME
		in_asteptare = False
		scris = False
		sursa, alegerea = None, None
		text = u""
	return {
		"disponibil": disponibil(),
		"pornit": _afisaj is not None,
		"in_asteptare": in_asteptare,
		"scris": scris and not compat["cedat"],
		"control_afisaj": c.control_afisaj.value,
		"stapan_afisaj": c.stapan_afisaj.value,
		"extensie_afisaj": extensieAfisajInstalata(),
		"stapan_stare": __import__("Components.HdsAfisajStapan", fromlist=["stare"]).stare(),
		"compatibilitate": compat,
		"tema_afisaj": temaAfisajAleasa(),
		"mono_disponibil": monocromDisponibil(),
		"mono_hds": monocromAles(),
		"masti": list(masti),
		"desen": L.desenText(masti),
		"text": text,
		"sursa": sursa,
		"alegerea": alegerea,
		"lista": scrieLista(citesteLista(c.lista.value)),
		"evenimente": scrieEvenimente(citesteEvenimente(c.evenimente.value)),
		"asteptare": c.asteptare.value,
		"viteza": c.viteza.value,
		"luminozitate": c.luminozitate.value,
		"luminozitate_noapte": c.luminozitate_noapte.value,
		"leduri": controaleLed(),
		"noapte_de_la": c.noapte_de_la.value,
		"noapte_pana_la": c.noapte_pana_la.value,
		"text_tau": c.text.value,
		"oras": c.oras.value,
		"personaj": c.personaj.value,
		"personaj_ritm": c.personaj_ritm.value,
		"personaj_noaptea": c.personaj_noaptea.value,
		"color": colorInfo(),
		"color_live": getattr(getattr(c, "color_live", None), "value", "nu"),
		"color_osd_zoom": getattr(getattr(c, "color_osd_zoom", None), "value", "100"),
		"color_osd_canal": getattr(getattr(c, "color_osd_canal", None), "value", "nu"),
		"color_picon": getattr(getattr(c, "color_picon", None), "value", "nu"),
		"color_tema": temaColor(),
		"color_bara": getattr(getattr(c, "color_bara", None), "value", "da"),
		"color_animatii": getattr(getattr(c, "color_animatii", None), "value", "nu"),
		"color_cadru": getattr(_afisaj, "color_revizie", ""),
		"color_imagine": ("picon" if getattr(_afisaj, "_picon", "")
			and getattr(_afisaj, "color_imagine", "") == _afisaj._picon
			else getattr(_afisaj, "color_imagine", "")),
		"color_text": getattr(_afisaj, "color_text", ""),
		"color_eroare": getattr(getattr(_afisaj, "live", None), "eroare", ""),
		"minutar": D.minutarRamas(time.time()),
		"minutar_text": textMinutar(),
		"cronometru_text": textCronometru(),
		**PP.setari(c),
		"panou_stare_rame": PP.stareRame(),
	}

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['initConfig', '_scrieNod'])
