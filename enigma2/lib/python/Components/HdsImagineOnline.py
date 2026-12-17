# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImagineOnline.py: imaginea completa a receptorului, luata de pe internet direct pe stick, cu o singura apasare.
# Fereastra e Screens/HdsImagineOnline.py, pagina web HdsWebControl/imagine_online_web.py; amandoua citesc si pornesc
# totul de aici (o singura stare, o singura lucrare odata). Acelasi fisier merge si in pachetul-punte de pe imaginile
# vechi (0.6.x), unde sta intr-un plugin, langa MediuImagine.py si HdsReinstalare.py (de aceea _modul si _mediu).
#
# Drumul, numai dupa „Da” (sau singur in standby):
#   1. lista imaginilor: <server>/feed/<canal>/imagini.json, primita numai cu imagini.json.sig de langa ea, verificata pe
#      octetii primiti cu cheile feedului (Components/HdsSemnatura.py, scopul imagini.json). Modelul e machinebuild= din
#      /etc/hdsatelit-model; versiunea aleasa e cea mai mare, numai mai noua decat cea de acum;
#   2. locul: tinta_scriere citeste /proc/cmdline. Se scrie numai locul din care ruleaza imaginea, dat explicit programului
#      de scriere. Din 0.7.7 si locul de pe stick al pornirii multiple si locurile kexec, ca „Imagine nouă de pe stick”
#      (HdsSoftwareUpdate.tintaScrierii). De pe un disc fara pornire multipla sau dintr-o asezare necunoscuta nu se scrie;
#   3. descarcarea pe stick (hdsatelit/imagine-noua/<fisier>.partial), cu reluare (Range). Fara stick (MIG0312A, 03.12.2026)
#      numai in locul intern sigur (Tools/MediuImagine, LOCUL INTERN: partitia userdata intreaga, in afara locului scris),
#      numai la „Da” (niciodata din standby) si numai pentru o imagine care stie sa ia copia de acolo la prima pornire
#      („loc_intern”: true in lista semnata). Fara niciunul sau cu loc putin nu porneste;
#   4. fisierul se citeste inapoi de pe stick (cache-ul golit), mai mare sau cu alta suma = sters si oprire; apoi cele patru
#      fisiere ale pachetului in dosarul curat, marcajul de model si sumele din el (Components/HdsPazaModel.py);
#   5. copia completa pe stick (Components/HdsCopieSetari.fa_copia), recitita; o copie cazuta opreste tot. La prima
#      pornire o pune la loc HdsCopieSetari.pornire din enigma2.sh, fara intrebari;
#   6. simularea, cu aceleasi argumente; rezultatul trebuie sa numeasca exact fisierele si locul. Chiar inainte de
#      scriere: inregistrarile, mediul, marcajul, fisierele neschimbate, locul;
#   7. scrierea, intr-o sesiune noua: init 4 opreste tot grupul de procese al lui enigma2.sh. Programul reporneste singur.
#   8. la pornirea urmatoare se compara versiunea si locul cu cele scrise pe stick inainte (scriere.json); din MIG0312A si
#      baza scrisa (version= din /etc/hdsatelit-model) cu versiunea imaginii scrise, ca o scriere cazuta pe o punte (unde
#      enigma2 arata deja 0.8.0) sa nu treaca drept buna. Acolo ramane si identitatea copiei facute la pasul 5, ca prima
#      pornire sa o aleaga exact.
# Orice nepotrivire inseamna oprire fara scriere, cu un mesaj simplu; descarcarea ramasa se reia de unde a ramas.
#
# TREAPTA (MIG0312A, 03.12.2026): baza noua e treapta obligatorie. Imaginea se alege fata de BAZA SCRISA, nu
# fata de versiunea care ruleaza (pe punti enigma2 e deja 0.8.0 peste o baza 0.7.x): o imagine de pe o linie x.y mai noua
# decat baza scrisa e treapta, se alege linia urmatoare (cea mai mica mai noua), iar in ea cea mai noua versiune; treapta
# bate oferta din feed (pachetele nu schimba baza) si se pune numai la „Da”, niciodata singura din standby. Pe receptoarele cu
# memorie NAND (meniul nu scrie arhivele lor) refuzul vine inainte de descarcare (motiv_forma), cu calea de pe site; Vu+ 4K
# ramane ca inainte (arhiva se descarca pe stick si ramane acolo, cu mesaj). Unde imaginea nu se poate pune din meniu
# (treapta_fara_meniu), fereastra singura nu propune treapta, ci versiunea din feed, ca inainte.
#
# Marcajul si sumele raman si dupa lista semnata: lista spune ce a publicat serverul, marcajul spune ca pachetul e al
# acestui receptor. Fisierul nu importa nimic din enigma la incarcare (probele de pe PC: teste/test_imagine_online_*.py).
#
# Imaginile altor echipe: aici nu sta niciun nume si nicio adresa. Un plugin le da cu inregistreaza_imagini (vezi acolo) si
# le scoate cu scoate_imagini. Se arata numai cand omul intra in fereastra din meniu sau in pagina web, intr-o sectiune a lor,
# cu starea „Neverificată”; nu apar singure si nu se pun niciodata din standby. Dupa OK vine avertismentul, cu „Nu” ales.
# De la paza raman: numai pe stick, locul care ruleaza, copia completa, simularea stricta. Ce nu se poate cere de la ele:
# marcajul de model si sumele din el; o suma data de plugin se verifica, iar un marcaj gasit in arhiva se respecta.

import errno
import hashlib
import json
import os
import posixpath
import re
import selectors
import shlex
import shutil
import socket
import subprocess
import sys
import time
import zipfile

try:
	from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
	from urllib.parse import urlsplit
	from urllib.error import HTTPError, URLError
	from http.client import HTTPException
except ImportError:  # Python 2 (probe vechi)
	from urllib2 import Request, urlopen, HTTPError, URLError, build_opener, HTTPRedirectHandler
	from urlparse import urlsplit
	from httplib import HTTPException


def N_(text):
	"""Marcheaza un text pentru xgettext (--keyword=N_) fara sa-l traduca acum."""
	return text


def _t(text):
	"""Traducerea enigma2 (functia _ din builtins), sau textul insusi pe PC."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


SERVER = "https://stb.hdsatelit.com"
NUME_LISTA = "imagini.json"
SCOP_LISTA = "imagini.json"
MARIME_LISTA_MAX = 256 * 1024
MARIME_SEMNATURA_MAX = 8 * 1024
TIMP_LISTA = 20
TIMP_DESCARCARE = 60
UA = "hdsatelit-receptor/1"
FORMAT = 1
DOSAR_PE_STICK = "hdsatelit/imagine-noua"
SUFIX_PARTIAL = ".partial"
FIS_SCRIERE = "scriere.json"
FIS_ESEC = "scrieri-esuate.json"
FOLDER_CURAT = ".hds-actualizare-extrasa"
SUBCALE_UPDATE = ("e2", "update")
NUME_MARCAJ = "hdsatelit-model"
NUME_PACHET = ("kernel.bin", "rootfs.tar.bz2", "imageversion", NUME_MARCAJ)
# Arhivele Vu+ 4K: kernel_auto.bin este normalizat dupa poarta de model si loc.
NUME_NUCLEU_VUPLUS = "kernel_auto.bin"
# arhivele familiei Zgemma H9 (h9se/, h9combo/, h9combose/) au nucleul in uImage; primite numai cu marcajul nostru in
# acelasi dosar, sub cheia kernel.bin (PUB0512C, 05.12.2026)
NUME_NUCLEU_UIMAGE = "uImage"
# arhivele receptoarelor cu memorie NAND de pe site (MIG0312A): meniul nu le scrie, raman pe stick (_nume_din_zip)
NUME_FARA_MENIU = ("kernel_cfe_auto.bin", "root_cfe_auto.bin", "rootfs.ubi")
CALE_PROGRAM = "/usr/bin/ofgwrite"
NUME_JURNAL_STICK = "hds-actualizare-jurnal.txt"
JURNAL = "/home/root/logs/hds-imagine-online.log"
MARIME_JURNAL = 256 * 1024
REZERVA_LOC = 128 * 1024 * 1024
BLOC = 1024 * 1024
FSYNC_LA = 32 * 1024 * 1024
TIMP_CITIRE_FARA_PROGRES = 90
PYTHON_CITIRE = "/usr/bin/python3"
INCERCARI_FARA_PROGRES = 6
INCERCARI_DESCARCARE = 30
PAUZA_INCERCARE_S = 20
PRIMA_VERIFICARE = 300
ZI = 24 * 3600
REINCERCARE = 3 * 3600
ASTEPTARE_INREGISTRARE_MS = 60000
ASTEPTARE_STICK_MS = 40000
FEREASTRA_INREGISTRARE_S = 15 * 60
FEREASTRA_STANDBY_S = 3600
STANDBY_DUPA_REPORNIRE = "/tmp/hds-standby-dupa-repornire"
SEMN_STRAINA_VALABIL_S = 2 * 3600
MAX_NUME_STRAIN = 60

_RX_VERSIUNE = re.compile(r"^[0-9]{1,3}(?:\.[0-9]{1,3}){2,3}\Z")
_RX_SHA256 = re.compile(r"^[0-9a-f]{64}\Z")
_RX_MASINA = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}\Z")
_RX_FISIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.zip\Z")
_RX_ADRESA = re.compile(r"^/descarcari/[a-z0-9][a-z0-9._-]{0,63}/[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.zip\Z")
_RX_DATA_ISO = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
_RX_DATA_RO = re.compile(r"^([0-9]{2})\.([0-9]{2})\.([0-9]{4})\Z")
_RX_MMC = re.compile(r"^/dev/mmcblk0p([0-9]{1,3})\Z")
_RX_LOC = re.compile(r"^linuxrootfs([1-9])\Z")
_RX_NUME_PARTITIE = re.compile(r"^[A-Za-z0-9_]{1,32}\Z")
_RX_URL = re.compile(r"^https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/[^\s?#]*\.zip(?:\?[^\s#]*)?\Z")

LUNI = (N_("ianuarie"), N_("februarie"), N_("martie"), N_("aprilie"), N_("mai"), N_("iunie"), N_("iulie"), N_("august"),
	N_("septembrie"), N_("octombrie"), N_("noiembrie"), N_("decembrie"))

# ce se poate spune omului; un singur rand de fiecare, fara cuvinte tehnice
T_DA = N_("Da, actualizează")
T_NU = N_("Nu acum")
T_IMAGINE = N_("Există o imagine nouă pentru receptorul tău: %s. Acum ai %s. O instalez acum? Canalele și setările tale rămân.")
T_VERSIUNE = N_("Există o versiune nouă pentru receptorul tău: %s. Acum ai %s. O instalez acum? Canalele și setările tale rămân.")
# IMN0512A (05.12.2026): treapta pe o punte. Meniurile (pachetele) arata deja versiunea oferita, iar „Acum ai 0.7.1” singur parea o
# imagine mai veche (asa a crezut si agentul nostru de asistenta). Fraza de sus spune ce scrie imaginea noua; dedesubt, de ce
# meniurile arata altceva. Pe pagina web cele doua stau una dupa alta.
T_IMAGINE_PUNTE = N_("Imagine nouă pentru receptorul tău: %(noua)s. Ea aduce la zi imaginea de bază, care e încă %(baza)s. O instalez acum? Canalele și setările tale rămân.")
T_PUNTE_EXPLICA = N_("Meniurile sunt deja %(meniu)s, venite prin actualizări; numai imaginea de bază scrisă pe receptor a rămas %(baza)s.")
T_FARA_STICK = N_("Pune un stick USB și apasă din nou.")
T_FARA_LOC = N_("Pe stick nu e destul loc: trebuie %d MB liberi.")
T_LOC_STRAIN = N_("Receptorul rulează acum de pe stick sau dintr-un loc necunoscut, deci nu pun singur imaginea nouă. O poți lua de pe site.")
T_NUME_STICK = N_("Numele stickului are spații sau semne cu care instalarea nu merge. Schimbă-i numele în calculator (de exemplu HDSATELIT) și apasă din nou.")
T_LA_ZI = N_("Ai cea mai nouă imagine pentru receptorul tău.")
T_FARA_RETEA = N_("Legătura la internet s-a întrerupt. Apasă din nou: descărcarea continuă de unde a rămas.")
T_FARA_SERVER = N_("Serverul de actualizări nu răspunde acum. Încearcă mai târziu.")
T_NESEMNATA = N_("Lista imaginilor nu e semnată de HD Satelit. Nu s-a instalat nimic.")
T_FARA_FISIER = N_("Imaginea nouă nu se găsește pe server. Încearcă mai târziu.")
T_NEPOTRIVIT = N_("Imaginea descărcată nu se potrivește. Nu s-a instalat nimic. Apasă din nou ca s-o descarc iar.")
T_ALT_RECEPTOR = N_("Imaginea nu este pentru acest receptor. Nu s-a instalat nimic.")
# Arhiva Vu+ refuzata de poarta ramane pe stick, iar omul afla ce trebuie verificat.
T_VUPLUS_PE_STICK = N_("Imaginea nouă este pe stick, în dosarul %s. Nu s-a instalat nimic.")
T_VUPLUS = N_("Modelul sau locul de instalare nu a putut fi confirmat. Pornește imaginea din locul pe care vrei să îl "
	"înlocuiești și verifică din nou. Pentru o copie completă veche, fă o copie nouă din Copia completă a imaginii.")
T_STICK_STRICAT = N_("Stickul a fost scos sau are o eroare. Nu s-a instalat nimic.")
T_FARA_COPIE = N_("Copia setărilor nu s-a putut face pe stick. Nu s-a instalat nimic.")
T_SIMULARE = N_("Verificarea de dinainte de instalare n-a ieșit bine. Nu s-a instalat nimic.")
T_OPRIT = N_("Oprit. Nu s-a instalat nimic. Dacă apeși din nou, descărcarea continuă de unde a rămas.")
T_NESCRIS = N_("Imaginea nouă nu s-a instalat. Receptorul a rămas pe %s.")
# IMN0512A (06.12.2026): pe o punte meniurile (Despre) arata deja versiunea noua, deci „a rămas pe 0.7.7” singur le contrazice
T_NESCRIS_PUNTE = N_("Imaginea nouă nu s-a instalat și nu s-a schimbat nimic: imaginea de bază a rămas %(baza)s, iar meniurile tot %(meniu)s.")
# MIG0312A: fara stick, in locul intern sigur (memoria receptorului, in afara locului scris)
T_FARA_LOC_INTERN = N_("În memoria receptorului nu e destul loc pentru imaginea nouă: trebuie %d MB liberi. Pune un stick USB "
	"și apasă din nou.")
T_INTERN_STRICAT = N_("Memoria receptorului nu s-a putut folosi pentru imaginea nouă. Nu s-a instalat nimic. Pune un stick USB "
	"și apasă din nou.")
T_NAND = N_("Pe acest receptor imaginea nouă se pune de pe stick, cu pașii de pe pagina receptorului de pe site. Fă întâi "
	"Copia setărilor pe stick.")
T_FARA_COPIE_INTERN = N_("Copia setărilor nu s-a putut face în memoria receptorului. Nu s-a instalat nimic.")
P_DESCARC_INTERN = N_("Se descarcă imaginea în memoria receptorului: %d%% (%d din %d MB).")
P_VERIFIC_INTERN = N_("Se verifică imaginea din memoria receptorului...")
P_PREGATESC_INTERN = N_("Se pregătește imaginea în memoria receptorului...")
P_COPIE_INTERN = N_("Se face copia completă în memoria receptorului...")
P_CAUT = N_("Se caută imaginea nouă...")
P_DESCARC = N_("Se descarcă imaginea pe stick: %d%% (%d din %d MB).")
P_VERIFIC = N_("Se verifică imaginea de pe stick...")
P_VERIFIC_PROGRES = N_("Se verifică imaginea: %d%% (%d din %d MB).")
T_MEDIU_LENT = N_("Discul nu mai răspunde la verificarea imaginii. Nu s-a instalat nimic. Verifică legătura discului și apasă din nou.")
P_PREGATESC = N_("Se pregătește imaginea pe stick...")
P_COPIE = N_("Se face copia completă pe stick...")
P_INAINTE = N_("Se verifică totul înainte de instalare...")
P_ASTEPT = N_("Instalarea așteaptă să se termine înregistrarea și pornește singură.")
P_SCRIU = N_("Imaginea se instalează acum. Nu opri receptorul: repornește singur, iar canalele și setările revin singure.")
T_FEED_PORNIT = N_("Instalez actualizarea. Canalele, setările și pluginurile rămân. Interfața repornește singură când receptorul e liber.")
T_FEED_OCUPAT = N_("Așteaptă să se termine operația de acum.")
T_COPIE_CERUTA = N_("Setările din copia făcută înainte de instalare se pun la loc acum. Interfața repornește o dată, când receptorul e liber.")
T_COPIE_LIPSA = N_("Introdu stickul folosit la instalare. Setările se vor pune singure la loc.")
# identitatea copiei asteptate, cand dupa o scriere buna copia nu era pe niciun stick (in dosarul restaurarii, ca sa ramana si
# dupa repornire); se cauta la fiecare VERIFICARE_COPIE_MS, pana apare stickul
FIS_COPIE_ASTEPTATA = "copie-asteptata.json"
VERIFICARE_COPIE_MS = 30000
T_STANDBY = N_("Actualizare singură în standby")
T_ALTE = N_("Alte imagini")
T_NEVERIFICATA = N_("Neverificată")
T_INSTALEAZA = N_("Instalează")
T_STRAINA = N_("Nu este imagine HD Satelit, ci %s. Nu știm dacă este compatibilă cu acest receptor, pentru că nu ne aparține și nu o putem verifica.")
T_STRAINA_MODEL = N_("Dacă nu este făcută pentru modelul acestui receptor, receptorul poate rămâne fără pornire până la recuperarea de pe stick.")
T_STRAINA_COPIE = N_("Dacă o instalezi, ea înlocuiește imaginea HD Satelit. Setările și lista de canale se copiază întâi pe stick.")
T_STRAINA_INTREBARE = N_("Continui?")
T_STRAINA_TITLU = N_("Imagine care nu este HD Satelit")
T_STRAINA_DA = N_("Da, continuă")
VALORI_STANDBY = (("amandoua", N_("imaginea și pachetele")), ("majore", N_("numai imaginea")), ("minore", N_("numai pachetele")),
	("oprita", N_("oprită")))

# rezultatele cautarii
NECAUTAT, LA_ZI, OFERTA, LOC_STRAIN, FARA_RETEA, FARA_RASPUNS, NESEMNATA, EROARE = (
	"necautat", "la-zi", "oferta", "loc-strain", "fara-retea", "fara-raspuns", "nesemnata", "eroare")

# radacina receptorului (probele dau un receptor fals) si adresa serverului
RADACINA = None
# fereastra (in punte o pune pluginul, altfel Screens/HdsImagineOnline.py)
ECRAN = None
PAZA_PROPRIE = False
# imaginea are feedul ei (porneste(session, cu_feed=True)): cautarea citeste si stare.json al feedului si alege intre
# imaginea completa si actualizarea din feed (alege_oferta); in puntea de pe 0.6.x ramane False
CU_FEED = False


def _rad():
	return RADACINA or "/"


def _langa(nume):
	"""Modulul `nume`, din fisierul de langa acesta (puntea) sau din dosarul Tools vecin (probele de pe PC)."""
	import importlib.util
	import sys
	aici = os.path.dirname(os.path.abspath(__file__))
	cheie = "HdsImagineOnline_" + nume
	if cheie in sys.modules:
		return sys.modules[cheie]
	for dosar in (aici, os.path.join(aici, "..", "Tools"), os.path.join(aici, "..", "..", "Tools")):
		cale = os.path.join(dosar, nume + ".py")
		if os.path.isfile(cale):
			spec = importlib.util.spec_from_file_location(cheie, cale)
			m = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(m)
			sys.modules[cheie] = m
			return m
	raise ImportError(nume)


def _modul(nume):
	"""Components/<nume>; pe PC, modulul din acelasi dosar."""
	try:
		return __import__("Components." + nume, fromlist=[nume])
	except ImportError:
		return __import__(nume)


def _paza():
	"""Components/HdsPazaModel; in punte, copia adusa de ea: marcajele imaginilor noi au campuri pe care paza veche nu le
	stie, iar o paza veche ar refuza fara folos."""
	return _langa("HdsPazaModel") if PAZA_PROPRIE else _modul("HdsPazaModel")


def _mediu():
	"""Tools/MediuImagine; pe imaginile fara paza numelui de stick (puntea), copia de langa acest fisier."""
	if PAZA_PROPRIE:
		return _langa("MediuImagine")
	try:
		from Tools import MediuImagine as M
		if hasattr(M, "verificaNumeStick") and hasattr(M, "ofgwriteReparat") and hasattr(M, "mutaMontarea"):
			return M
	except ImportError:
		pass
	return _langa("MediuImagine")


def _jurnal(rand):
	"""Un rand in jurnalul din dosarul jurnalelor de pe memoria interna (numai text scurt, nu imagini). Nu arunca."""
	print("[HdsImagineOnline] %s" % rand)
	text = "%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), rand)
	cale = os.path.join(_rad(), JURNAL.lstrip("/"))
	try:
		scrie = getattr(_modul("HdsPachete"), "scrie_jurnal_rotit", None)
		if scrie is not None:
			scrie(cale, text, MARIME_JURNAL, sincron=True)
		elif not os.path.exists(cale) or os.path.getsize(cale) < MARIME_JURNAL:
			os.makedirs(os.path.dirname(cale), exist_ok=True)
			with open(cale, "a", encoding="utf-8") as f:
				f.write(text)
	except Exception:
		pass


# ---------------------------------------------------------------- versiunile si datele

def compara(a, b):
	return _modul("HdsPachete").compara_versiuni(a, b)


def text_data(data):
	"""„2026-11-04” sau „04.11.2026” -> „4 noiembrie 2026”, cu luna in limba receptorului; "" cand nu are forma."""
	m = _RX_DATA_ISO.match(data or "")
	if m:
		an, luna, zi = int(m.group(1)), int(m.group(2)), int(m.group(3))
	else:
		m = _RX_DATA_RO.match(data or "")
		if not m:
			return ""
		zi, luna, an = int(m.group(1)), int(m.group(2)), int(m.group(3))
	if not 1 <= luna <= 12 or not 1 <= zi <= 31:
		return ""
	return "%d %s %d" % (zi, _t(LUNI[luna - 1]), an)


def versiune_cu_data(versiune, data):
	t = text_data(data)
	return "%s (%s)" % (versiune, t) if t else u"%s" % versiune


def _zi(data):
	"""(an, luna, zi) dintr-o data „2026-11-27”, „27.11.2026” sau „20261205” (imagebuild=), ca sa se poata compara; None cand
	nu are forma."""
	data = (data or "").strip()
	m = _RX_DATA_ISO.match(data)
	if m:
		z = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
	elif re.match(r"^[0-9]{8}\Z", data):
		z = (int(data[:4]), int(data[4:6]), int(data[6:]))
	else:
		m = _RX_DATA_RO.match(data)
		if not m:
			return None
		z = (int(m.group(3)), int(m.group(2)), int(m.group(1)))
	return z if 1 <= z[1] <= 12 and 1 <= z[2] <= 31 else None


def constructia_acum(rad=None):
	"""Data constructiei pachetelor care ruleaza: imagebuild= din /etc/image-version (fisierul pachetului enigma2-hdsatelit,
	deci al versiunii care ruleaza, NU al bazei scrise), ca „2026-12-05”; "" cand nu se stie."""
	try:
		with open(os.path.join(rad or _rad(), "etc/image-version"), "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("imagebuild="):
					z = _zi(rand.split("=", 1)[1])
					return "%04d-%02d-%02d" % z if z else ""
	except (IOError, OSError):
		pass
	return ""


def garda_imagine(imagine, baza, acum, constructie_acum="", canal="public"):
	"""IMN0512A (05.12.2026): "" cand imaginea aleasa se poate oferi, altfel motivul (pentru jurnal). Ultima verificare dupa
	alege_imaginea, pe versiune si, unde se poate, pe data constructiei:
	- niciodata o imagine care nu e mai noua decat imaginea de baza scrisa (version= din /etc/hdsatelit-model);
	- in afara treptei, niciodata una care nu e mai noua decat versiunea care ruleaza (pachetul enigma2-hdsatelit);
	- aceeasi versiune o lasa numai „forteaza” pe canalul de proba, si atunci niciodata o arhiva construita inainte de
	  pachetele care ruleaza (data arhivei din lista fata de imagebuild= din /etc/image-version).
	Baza scrisa nu are pe receptor o data de constructie (hdsatelit-model are numai version=; date_versiuni e data publicarii,
	iar arhivele se fac cu o zi inainte: sf8008 0.8.0 din 27.11, versiunea din 28.11), deci fata de baza decide numai
	versiunea. La o versiune mai noua data nu opreste nimic: doua versiuni ies adesea in aceeasi zi (0.7.1 si 0.7.2, 08.11).
	Treapta de pe punte (pachetele arata deja versiunea oferita peste o baza veche) ramane: ea scrie baza la zi, deci se compara
	numai cu baza scrisa (hotararea coordonatorului, 05.12.2026 23:06)."""
	if not imagine:
		return "fara imagine"
	v = u"%s" % (imagine.get("versiune") or "")
	egal_voie = canal == "proba" and imagine.get("forteaza") is True
	if baza:
		c = compara(v, baza)
		if c < 0 or (c == 0 and not egal_voie):
			return "imaginea %s nu e mai noua decat imaginea de baza scrisa %s" % (v, baza)
	if not imagine.get("treapta") and acum:
		c = compara(v, acum)
		if c < 0 or (c == 0 and not egal_voie):
			return "imaginea %s nu e mai noua decat versiunea care ruleaza %s" % (v, acum)
		z, za = _zi(imagine.get("data")), _zi(constructie_acum)
		if c == 0 and z and za and z < za:
			return "imaginea %s e construita pe %s, inainte de pachetele care ruleaza (%s)" % (v, imagine.get("data"),
				constructie_acum)
	return ""


def data_din_jurnal(versiune, rad=None):
	"""Data versiunii din jurnalul imaginii (/usr/share/enigma2/jurnal-versiuni.json); "" cand nu e acolo."""
	try:
		with open(os.path.join(rad or _rad(), "usr/share/enigma2/jurnal-versiuni.json"), "r", encoding="utf-8") as f:
			for v in json.load(f).get("versiuni") or []:
				if v.get("versiune") == versiune:
					return v.get("data") or ""
	except (IOError, OSError, ValueError, AttributeError):
		pass
	return ""


def versiunea_acum(rad=None):
	"""Versiunea care ruleaza acum (a pachetului enigma2-hdsatelit), altfel imaginea scrisa."""
	i = _modul("HdsActualizari").imaginea(rad or _rad())
	return i.get("versiune") or i.get("baza") or ""


def _baza_scrisa(rad=None):
	"""Baza scrisa (version= din /etc/hdsatelit-model, HdsActualizari.imaginea), "" cand nu se stie (puntea pe 0.6.x fara
	ea: atunci alegerea ramane ca inainte, fata de versiunea care ruleaza)."""
	try:
		return _modul("HdsActualizari").imaginea(rad or _rad()).get("baza") or ""
	except Exception:
		return ""


def masina_acum(rad=None):
	"""machinebuild= din regulile modelului: singura sursa buna (/etc/hostname si SystemInfo cad pe nume vechi)."""
	reguli = _paza().citesteReguli(rad or _rad()) or {}
	m = reguli.get("machinebuild") or ""
	return m if _RX_MASINA.match(m) else ""


# ---------------------------------------------------------------- lista semnata

def adresa_lista(canal):
	return "%s/feed/%s/%s" % (SERVER, canal if canal in ("proba", "public") else "public", NUME_LISTA)


def valideaza_lista(d):
	"""Lista greselilor unei liste semnate (goala = buna); aceleasi reguli ca unelte/stb/fa_lista_imagini.py."""
	if not isinstance(d, dict):
		return ["nu e obiect"]
	g = []
	if d.get("format") != FORMAT:
		g.append("format")
	imagini = d.get("imagini")
	if not isinstance(imagini, list):
		return g + ["imagini"]
	for x in imagini:
		if not isinstance(x, dict) or not _RX_MASINA.match(u"%s" % x.get("masina", "")) or \
				not _RX_VERSIUNE.match(u"%s" % x.get("versiune", "")) or \
				not _RX_FISIER.match(u"%s" % x.get("fisier", "")) or not _RX_ADRESA.match(u"%s" % x.get("adresa", "")) or \
				not str(x.get("adresa", "")).endswith("/" + str(x.get("fisier", ""))) or \
				not _RX_SHA256.match(u"%s" % x.get("sha256", "")) or not isinstance(x.get("marime"), int) or \
				isinstance(x.get("marime"), bool) or x.get("marime") <= 0:
			g.append("imagine")
			break
	if not isinstance(d.get("date_versiuni", {}), dict):
		g.append("date_versiuni")
	return g


class _RedirectSigur(HTTPRedirectHandler):
	def __init__(self, oficial=True):
		self.oficial = oficial

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if self.oficial and urlsplit(newurl).scheme.lower() != "https":
			raise URLError("redirect fara HTTPS")
		nou = HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)
		if nou is not None and urlsplit(req.full_url).netloc.lower() != urlsplit(newurl).netloc.lower():
			nou.remove_header("Authorization")
		return nou


def _deschide(cerere, timeout, oficial=True):
	if oficial and urlsplit(cerere.full_url).scheme.lower() != "https":
		raise URLError("adresa fara HTTPS")
	return build_opener(_RedirectSigur(oficial)).open(cerere, timeout=timeout)


def _cere(adresa, credentiale, maxim, deschide=None, timp=TIMP_LISTA):
	"""(corp, None) sau (None, cod): cod = FARA_RASPUNS sau EROARE. Numai GET; fara parole in mesaje."""
	import base64
	antete = {"User-Agent": UA, "Accept": "*/*", "Cache-Control": "no-cache"}
	if credentiale:
		antete["Authorization"] = "Basic " + base64.b64encode(("%s:%s" % credentiale).encode("utf-8")).decode("ascii")
	try:
		r = (deschide or _deschide)(Request(adresa, headers=antete), timeout=timp)
		try:
			corp = r.read(maxim + 1)
		finally:
			r.close()
	except HTTPError as e:
		return None, FARA_RASPUNS if e.code >= 500 else EROARE
	except (URLError, HTTPException, socket.timeout, socket.error, OSError, ValueError):
		return None, FARA_RASPUNS
	if len(corp) > maxim:
		return None, EROARE
	return corp, None


def citeste_lista(canal="public", credentiale=None, deschide=None):
	"""(lista, None) sau (None, cod). Lista trece numai cu semnatura buna, verificata pe octetii primiti. O semnatura care
	nu se potriveste se cere inca o data, impreuna cu lista: publicarea se poate schimba intre cele doua cereri."""
	S = _modul("HdsSemnatura")
	adresa = adresa_lista(canal)
	for _incercare in range(2):
		corp, cod = _cere(adresa, credentiale, MARIME_LISTA_MAX, deschide)
		if cod:
			return None, cod
		semnatura, cod = _cere(adresa + ".sig", credentiale, MARIME_SEMNATURA_MAX, deschide)
		if cod == FARA_RASPUNS:
			return None, cod
		bun, motiv, ident = S.verifica(corp, semnatura, SCOP_LISTA)
		if bun:
			break
		if motiv == S.FARA_VERIFICARE:
			break
	if not bun:
		_jurnal("lista refuzata: %s" % S.text_motiv(motiv, ident))
		return None, NESEMNATA
	try:
		d = json.loads(corp.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return None, NESEMNATA
	g = valideaza_lista(d)
	if g:
		_jurnal("lista semnata, cu forma rea: %s" % ", ".join(g))
		return None, NESEMNATA
	return d, None


def oferta_din_feed(stare, img, canal, rad=None, baza_feed=None):
	"""Oferta "versiune noua" din stare.json al feedului, sau None: numai o versiune care se instaleaza din meniu (fara
	imagine_noua, pe baza receptorului, pe canalul lui) si mai noua decat cea care ruleaza. baza_feed: baza din adresele
	feedului (0.7.9, UNF9: alta decat a receptorului numai pe un feed unic, HdsActualizari.motiv_baza)."""
	if not isinstance(stare, dict) or not isinstance(img, dict) or not img.get("versiune"):
		return None
	if stare.get("imagine_noua") or \
			_modul("HdsActualizari").motiv_baza(stare, baza_feed or img.get("baza"), img.get("baza")) == "baza":
		return None
	if stare.get("canal") and stare.get("canal") != canal:
		return None
	A = _modul("HdsActualizari")
	# ZGO9 (0.8.0): versiunea pentru arhitectura receptorului (un model lasat pe dinafara nu primeste oferta)
	pe_model = getattr(A, "versiunea_receptorului", None)
	v = pe_model(stare, img.get("arhitecturi")) if pe_model else A.versiunea_starii(stare)
	if not v or compara(v, img["versiune"]) <= 0:
		return None
	return {"fel": "feed", "versiune": v, "data": stare.get("data") or "", "acum": img["versiune"],
		"data_acum": data_din_jurnal(img["versiune"], rad)}


def _baza(versiune):
	"""Baza unei versiuni: primele doua parti ("0.7.2" -> "0.7"), ca HdsCopieSetari.baza_versiunii; "" cand nu are forma."""
	parti = u"%s" % (versiune or "")
	parti = parti.split(".")
	return ".".join(parti[:2]) if len(parti) >= 3 and all(p.isdigit() for p in parti[:3]) else ""


def _linie(versiune):
	"""(x, y) al unei versiuni x.y.z (sau x.y.z.w), ca numere; None cand nu are forma."""
	m = re.match(r"^([0-9]{1,3})\.([0-9]{1,3})\.[0-9]{1,3}(?:\.[0-9]{1,3})?\Z", u"%s" % (versiune or ""))
	return (int(m.group(1)), int(m.group(2))) if m else None


def alege_oferta(imagine, feed):
	"""Intre imaginea completa si actualizarea din feed. Feedul cand aduce cel putin aceeasi versiune: pune numai
	pachetele, fara stick si fara instalare de la zero, deci setarile si pluginurile raman pe loc. Imaginea completa
	numai cand e mai noua decat ce da feedul (o baza noua) sau cand feedul nu are nimic. (09.11.2026, darog69: 0.7.2
	era si in feed, dar fereastra a pus imaginea de la zero si setarile s-au pierdut.) Treapta (o baza noua fata de baza
	scrisa, MIG0312A) bate feedul oricum: pachetele nu schimba baza scrisa."""
	if imagine and imagine.get("treapta"):
		return imagine
	if feed and (not imagine or compara(feed["versiune"], imagine["versiune"]) >= 0):
		return feed
	return imagine


def alege_imaginea(lista, masina, acum, canal="public", baza=""):
	"""Cea mai noua imagine a modelului `masina`, numai mai noua decat `acum`; None cand nu e. „forteaza” (o proba pe
	canalul de proba) lasa si aceeasi versiune; pe canalul public nu inseamna nimic.
	TREAPTA (MIG0312A): `baza` e baza scrisa (version= din /etc/hdsatelit-model). Cand lista are imagini ale modelului pe o
	linie x.y mai noua decat baza scrisa, se alege linia urmatoare (cea mai mica mai noua), iar in ea cea mai noua
	versiune, oricare ar fi versiunea care ruleaza (pe punti enigma2 arata deja linia noua); intoarce o copie a intrarii,
	cu "treapta": True. Asa nu se sare peste baza intermediara cand vor fi doua baze noi in lista."""
	imagini = [x for x in (lista or {}).get("imagini") or [] if x.get("masina") == masina]
	linie_baza = _linie(baza)
	if linie_baza is not None:
		trepte = [x for x in imagini if _linie(x.get("versiune")) is not None and _linie(x["versiune"]) > linie_baza]
		if trepte:
			urmatoarea = min(_linie(x["versiune"]) for x in trepte)
			alese = None
			for x in trepte:
				if _linie(x["versiune"]) != urmatoarea:
					continue
				c = 1 if alese is None else compara(x["versiune"], alese["versiune"])
				# la aceeasi versiune, intrarea care stie locul intern („loc_intern”: imaginea refacuta) bate pe cea veche
				if c > 0 or (c == 0 and x.get("loc_intern") is True and alese.get("loc_intern") is not True):
					alese = x
			return dict(alese, treapta=True)
	alese = None
	for x in imagini:
		if x.get("masina") != masina:
			continue
		if acum and compara(x["versiune"], acum) <= 0 and not (canal == "proba" and x.get("forteaza") is True):
			continue
		if alese is None or compara(x["versiune"], alese["versiune"]) > 0:
			alese = x
	return alese


# ---------------------------------------------------------------- imaginile altor echipe (date de un plugin)

_STRAINE = {}


def motiv_forma(rad=None):
	"""Textul pentru om, inainte de descarcare, cand arhivele acestui receptor nu se scriu din meniu: memoria NAND (Vu+ Solo
	SE si Duo2: kernel_cfe_auto.bin si root_cfe_auto.bin; ZGEMMA H8.2H Plus si H8 SE: rootfs.ubi). "" altfel (si Vu+ 4K:
	acolo arhiva se descarca pe stick si ramane, ca inainte, MIG0312A)."""
	try:
		if (_paza().citesteReguli(rad or _rad()) or {}).get("stocare") == "nand":
			return _t(T_NAND)
	except Exception:
		pass
	return ""


def treapta_fara_meniu(oferta, rad=None):
	"""True cand treapta nu are un plan verificabil pe receptor: NAND, model sau loc necunoscut. Atunci fereastra singura nu
	o propune (ar ramane la „Pune un stick” sau la un refuz), ci versiunea din feed, ca inainte; din meniu oferta ramane."""
	if not (oferta or {}).get("treapta"):
		return False
	if motiv_forma(rad):
		return True
	try:
		H = _paza()
		reguli = H.citesteReguli(rad or _rad()) or {}
		masina = (oferta.get("imagine") or {}).get("masina") or reguli.get("machinebuild") or ""
		if reguli.get("familie") == "broadcom" and re.fullmatch(r"vu[a-z0-9]+", masina) and \
				(masina not in getattr(H, "MODELE_SCRIERE_VUPLUS", ()) or masina != reguli.get("machinebuild")):
			return True
	except Exception:
		return False
	tinta = citeste_tinta(rad)
	if not tinta.get("bun"):
		_jurnal("treapta_fara_meniu: %s" % text_loc(tinta))
	return not tinta.get("bun")


def _curat(text, maxim=MAX_NUME_STRAIN):
	return re.sub(r"[\x00-\x1f\x7f]", "", u"%s" % (text or "")).strip()[:maxim]


def inregistreaza_imagini(sectiune, imagini):
	"""Pentru pluginuri: lista imaginilor unei sectiuni, inlocuieste ce avea sectiunea. Se cheama oricand, de pe firul enigma2;
	lista ramane pana la scoate_imagini sau pana la repornirea interfetei, deci pluginul o da la fiecare pornire.
	`sectiune`: titlul sectiunii, deja tradus de plugin (de pilda cel pe care il arata el).
	`imagini`: lista de dict-uri:
		nume     textul aratat, de pilda numele echipei si al imaginii; obligatoriu
		versiune textul versiunii; obligatoriu
		adresa   adresa http:// sau https:// a arhivei .zip (cu kernel.bin si rootfs.tar.bz2 in acelasi dosar); obligatorie
		model    machinebuild, text sau lista (viper4kv20, sf8008); se arata numai pe modelul acesta; obligatoriu
		sha256   suma arhivei, 64 de semne hex; daca e data, se verifica pe stick; fara ea, nu se verifica nimic
		marime   marimea arhivei in octeti; fara ea se cere de la server
	Intoarce cate intrari a primit; una rea se lasa deoparte si se scrie in jurnal. Lista goala scoate sectiunea."""
	bune = []
	for x in imagini or []:
		try:
			nume, versiune = _curat(x.get("nume")), _curat(x.get("versiune"), 30)
			adresa = u"%s" % (x.get("adresa") or "")
			model = x.get("model")
			modele = [model] if isinstance(model, str) else list(model or [])
			suma = (u"%s" % (x.get("sha256") or "")).strip().lower()
			marime = x.get("marime") or 0
			if not nume or not versiune or not _RX_URL.match(adresa) or not modele or \
					not all(isinstance(m, str) and _RX_MASINA.match(m) for m in modele) or \
					(suma and not _RX_SHA256.match(suma)) or not isinstance(marime, int) or isinstance(marime, bool) or marime < 0:
				raise ValueError("forma")
		except (AttributeError, TypeError, ValueError) as e:
			_jurnal("o imagine straina lasata deoparte (%s): %s" % (e, _curat(x, 120)))
			continue
		cale = adresa.split("?", 1)[0].rsplit("/", 1)[-1]
		fisier = re.sub(r"[^A-Za-z0-9._-]", "_", cale).lstrip("._")[-120:] or "imagine.zip"
		fisier = hashlib.sha256(adresa.encode("utf-8")).hexdigest()[:16] + "-" + fisier
		ident = hashlib.sha256(json.dumps([_curat(sectiune), nume, versiune, adresa, modele, suma, marime],
			ensure_ascii=True, sort_keys=True).encode("utf-8")).hexdigest()[:16]
		bune.append({"id": ident, "sectiune": _curat(sectiune), "nume": nume, "versiune": versiune, "url": adresa, "modele": modele,
			"sha256": suma, "marime": marime, "fisier": fisier, "straina": True})
	cheie = _curat(sectiune)
	if bune:
		_STRAINE[cheie] = bune
	else:
		_STRAINE.pop(cheie, None)
	return len(bune)


def scoate_imagini(sectiune=None):
	"""Pentru pluginuri: scoate o sectiune (omul a oprit-o); fara sectiune, toate."""
	if sectiune is None:
		_STRAINE.clear()
	else:
		_STRAINE.pop(_curat(sectiune), None)


def imagini_straine(masina=None):
	"""Intrarile date de pluginuri pentru modelul acesta, in ordinea sectiunilor."""
	masina = masina_acum() if masina is None else masina
	return [x for s in sorted(_STRAINE) for x in _STRAINE[s] if masina in x["modele"]]


def numele_strainei(x):
	return "%s %s" % (x["nume"], x["versiune"])


def text_avertisment_strain(x):
	"""Intrebarea de la OK, cu „Nu” ales: aceleasi fraze ca la imaginea altora de pe stick. Fraza copiei sta dupa un rand gol:
	acolo fereastra intrebarilor are randurile ei mai mici, iar intrebarea ramane la vedere si in limbile cu fraze lungi."""
	return "\n".join((_t(T_STRAINA) % numele_strainei(x), _t(T_STRAINA_MODEL), _t(T_STRAINA_INTREBARE))) + "\n\n" + _t(T_STRAINA_COPIE)


def marime_de_pe_server(adresa, deschide=None):
	"""Marimea arhivei spusa de server (HEAD), None cand nu o spune."""
	try:
		cerere = Request(adresa, headers={"User-Agent": UA})
		cerere.get_method = lambda: "HEAD"
		r = deschide(cerere, timeout=TIMP_LISTA) if deschide else _deschide(cerere, timeout=TIMP_LISTA, oficial=False)
		try:
			n = _intreg(r.headers.get("Content-Length"))
		finally:
			r.close()
	except (URLError, HTTPException, socket.timeout, socket.error, OSError, ValueError):
		return None
	return n if n > 0 else None


# ---------------------------------------------------------------- locul in care se scrie

def _camp(cmdline, cheie):
	for cuvant in (cmdline or "").split():
		if cuvant.startswith(cheie + "="):
			return cuvant[len(cheie) + 1:]
	return ""


def _refuz_loc(motiv):
	return {"bun": False, "motiv": motiv}


FELURI_PORNIRE_MULTIPLA = ("usb", "kexec", "kexec_usb")


def _loc_pornire_multipla(cmdline):
	"""Locul de pe stick al pornirii multiple (STARTUP_5/6 pe Ustym 4K PRO si SF8008: root=/dev/sda2 kernel=/dev/sda1) sau
	un loc kexec (Vu+ 4K, din memorie sau de pe USB): aceleasi forme, aceleasi argumente si aceleasi refuzuri ca la
	„Imagine nouă de pe stick” (Screens/HdsSoftwareUpdate.tintaScrierii, din 0.7.7; USI, 16.11.2026, space71 pe SatFan).
	Nucleul locului kexec e fisierul <loc>/zImage, asa cum il anunta programul de scriere. Puntea de pe 0.6.x si probele
	fara ecran nu au functia: atunci refuz, ca inainte."""
	try:
		from Screens.HdsSoftwareUpdate import tintaScrierii
	except Exception as e:
		_jurnal("locul de pe stick sau kexec: fara tintaScrierii (%s)" % e)
		return _refuz_loc("stick")
	try:
		t = tintaScrierii(cmdline)
	except ValueError as e:
		r = _refuz_loc("stick sau kexec: %s" % e)
		# garda pornirii: la nucleul unui loc pornit cu sistemul altuia omul afla ce s-a intamplat (text) si locul bun (ajutor)
		d = getattr(e, "diagnostic", None) or {}
		if d.get("amestec"):
			r["text"], r["ajutor"] = d.get("motiv") or str(e), d.get("ajutor", "")
		return r
	if t.get("fel") not in FELURI_PORNIRE_MULTIPLA:
		return _refuz_loc("stick")
	return {"bun": True, "fel": t["fel"], "kernel": t["nucleu"], "radacina": t["radacina"], "subdosar": t["subdosar"],
		"loc": int(t["loc"] or 0), "argumente": t["argumente"].split()}


def text_loc(tinta=None):
	"""Textul pentru om cand locul de scriere nu e bun: al garzii pornirii (nucleul unui loc pornit cu sistemul altuia, apoi
	locul bun), altfel T_LOC_STRAIN, ca pana acum. Fara `tinta` se citeste locul de acum."""
	t = citeste_tinta() if tinta is None else tinta
	text = " ".join(x for x in (t.get("text"), t.get("ajutor")) if x) or _t(T_LOC_STRAIN)
	if not t.get("bun") and t.get("motiv"):
		text += "\n" + _t("Etapa: %s. Motivul: %s.") % (t.get("pas") or "tinta_scriere", _curat(t["motiv"], 320))
	return text


def pe_tinta(tinta, dispozitiv, intern=False):
	"""True cand `dispozitiv` (partitia stickului cu pachetul) e chiar o partitie in care se scrie: nucleul locului de pe
	stick (sda1 la STARTUP_5). Radacina locului o refuza deja Tools/MediuImagine (acelasi dispozitiv cu /). intern
	(MIG0312A): pachetul sta in locul intern sigur; pe partitia userdata a unui loc din memorie cu subdosar se scrie numai
	dosarul locului (-m<N>), iar MediuImagine a verificat ca pachetul e in afara lui."""
	def real(d):
		try:
			return os.path.normpath(os.path.realpath(d))
		except (OSError, ValueError):
			return d
	tinte = set(real(d) for d in (tinta.get("kernel"), tinta.get("radacina")) if d and d.startswith("/dev/"))
	if tinta.get("fel") == "kexec_usb" and tinta.get("subdosar"):
		# ASF0312A: locul kexec de pe stick scrie numai dosarul locului; pachetul din afara lui, pe aceeasi partitie, il
		# lasa Tools/MediuImagine (LOCUL KEXEC DE PE STICK), iar cel din el il refuza
		tinte.discard(real(tinta.get("radacina") or ""))
	if intern and tinta.get("subdosar") and not tinta.get("fel") and tinta.get("loc"):
		tinte.discard(real(tinta.get("radacina") or ""))
	return bool(dispozitiv) and real(dispozitiv) in tinte


# LOCUL FARA SUBDOSAR (MBW0912A, 09.12.2026; AS819, Amiko Viper 4K V40: pe 08.12 instalarea a sters imaginile din celelalte
# locuri). Pe pornirea multipla chkroot (Viper 4K V20/V30/V40, Protek 4K X2, DM900/DM920, ET11000) /proc/cmdline nu are
# rootsubdir; initramfs-ul monteaza sistemul din <partitie>/linuxrootfsN, iar locul se vede numai in /proc/self/mountinfo.
# Fara -m programul de scriere sterge toata partitia sistemelor. Aici, ca la „Imagine nouă de pe stick”
# (Screens/HdsSoftwareUpdate, LOCUL FARA rootsubdir), dar fara nimic importat (fisierul merge si in pachetul-punte):
#   - / din /linuxrootfsN al partitiei din root=: numai acel loc, -r<partitie> -c<N> -m<N>; nucleul comun (-k) numai cand
#     al imaginii noi e altul (tinta_de_scris, dupa descarcare) si niciodata singur din standby;
#   - / la radacina partitiei cu alte locuri alaturi, sau locul neclar: refuz (nimic scris singur peste toata partitia;
#     alegerea „toata partitia” se face numai din Actualizare software, cu intrebarea ei);
#   - / la radacina fara alte locuri, sau fara mountinfo (probele de pe PC): ca pana acum.
T_LOCURI_ALATURI = N_("Imaginea pornită acum stă la rădăcina memoriei, lângă imaginile din alte locuri, iar instalarea le-ar "
	"șterge. Nu pun singur imaginea nouă; o poți instala din Actualizare software, unde alegi tu.")
T_LOC_NECLAR = N_("Nu pot stabili sigur din ce loc rulează imaginea pornită acum, deci nu pun singur imaginea nouă, ca să nu "
	"șterg imaginile din celelalte locuri.")
T_NUCLEU_NECITIT = N_("Nucleul este comun tuturor imaginilor de pe receptor, iar partiția lui nu se poate citi. Nu s-a instalat "
	"nimic.")
T_NUCLEU_STANDBY = N_("Imaginea nouă aduce alt nucleu, comun tuturor imaginilor de pe receptor, deci nu o pun singur. Apasă "
	"Da ca s-o instalezi.")
P_NUCLEU_COMUN = N_("Imaginea nouă aduce alt nucleu, comun tuturor imaginilor de pe receptor: se scrie și el, iar toate "
	"imaginile pornesc de acum cu el.")
_RX_LOC_MONTAT = re.compile(r"^/linuxrootfs([1-9][0-9]?)\Z")
_RX_DOSAR_LOC = re.compile(r"^linuxrootfs([1-9][0-9]?)\Z")
_NUCLEU_MAXIM = 64 * 1024 * 1024


def _montare_radacina(rad=None):
	"""(dispozitivul, campul root) al montarii lui / din <rad>/proc/self/mountinfo (ultima, fara „rootfs”: dupa switch_root
	radacina initiala ramane sub cea reala); ("", "") cand nu se intelege; None cand fisierul nu exista (nu e un receptor)."""
	cale = os.path.join(rad or "/", "proc/self/mountinfo")
	if not os.path.exists(cale):
		return None
	try:
		with open(cale) as f:
			text = f.read(262144)
	except (IOError, OSError, ValueError):
		return ("", "")
	gasit = ("", "")
	for rand in text.splitlines():
		parti = rand.split(" - ", 1)
		if len(parti) != 2:
			continue
		a, b = parti[0].split(), parti[1].split()
		if len(a) >= 5 and len(b) >= 2 and a[4] == "/" and b[0] != "rootfs":
			gasit = (b[1], a[3].replace("\\040", " "))
	return gasit


def _locuri_alaturi(rad=None):
	"""Numerele locurilor cu imagine (linuxrootfsN cu etc) langa imaginea pornita la radacina partitiei; None la eroare."""
	dosar = rad or "/"
	try:
		nume = os.listdir(dosar)
	except OSError:
		return None
	rez = []
	for n in nume:
		m = _RX_DOSAR_LOC.match(n)
		cale = os.path.join(dosar, n)
		if m and not os.path.islink(cale) and os.path.isdir(os.path.join(cale, "etc")):
			rez.append(int(m.group(1)))
	return sorted(rez)


def _nucleu_comun(cmdline, kernel, rad=None):
	"""Partitia nucleului comun: kernel= (partitie interna), „kernel” din blkdevparts sau partitia GPT „kernel"; "" altfel."""
	if _RX_MMC.match(kernel or ""):
		return kernel
	try:
		for i, p in enumerate(_paza().partitiiDinCmdline(cmdline) or []):
			if p[0] == "kernel":
				return "/dev/mmcblk0p%d" % (i + 1)
		gpt = _mediu().partitiiGptPeDisc("mmcblk0", os.path.join(rad or "/", "sys/class/block"))
		gasite = [n for n, v in gpt.items() if v == "kernel"]
		if len(gasite) == 1 and _RX_MMC.match("/dev/" + gasite[0]):
			return "/dev/" + gasite[0]
	except Exception as e:
		_jurnal("partitia nucleului: %s" % e)
	return ""


def _refuz_text(motiv, text):
	r = _refuz_loc(motiv)
	r["text"] = _t(text)
	return r


def _loc_fara_subdosar(cmdline, radacina, kernel, rad=None):
	"""Linia de comanda fara rootsubdir (LOCUL FARA SUBDOSAR): None = ca pana acum; altfel tinta chkroot sau refuzul."""
	montare = _montare_radacina(rad)
	if montare is None:
		return None
	dev, sub = montare
	if dev and dev not in (radacina, "/dev/root") and dev.startswith(("/dev/sd", "/dev/mmcblk1", "/dev/nvme")):
		# imaginea pornita sta pe un disc extern (rapoartele DM900/DM920: /dev/sda2 sau /dev/mmcblk1p1 montat peste /): ca
		# orice pornire de pe stick, fara scriere singura (textul T_LOC_STRAIN)
		return _refuz_loc("stick: radacina pornita pe %s %s" % (dev, sub))
	if sub == "/" and dev not in (radacina, "/dev/root"):
		return _refuz_text("radacina pornita pe alta partitie (%s)" % dev, T_LOC_NECLAR)
	if sub == "/":
		locuri = _locuri_alaturi(rad)
		if locuri == []:
			return None
		if locuri:
			return _refuz_text("alte locuri pe partitia sistemelor: %s" % locuri, T_LOCURI_ALATURI)
		return _refuz_text("radacina nu se poate citi", T_LOC_NECLAR)
	m = _RX_LOC_MONTAT.match(sub or "")
	if not m or dev != radacina or not _RX_MMC.match(radacina) or (_camp(cmdline, "rootfstype") or "ext4") != "ext4":
		return _refuz_text("locul pornit nu se poate stabili (%s %s)" % (dev, sub), T_LOC_NECLAR)
	nucleu = _nucleu_comun(cmdline, kernel, rad)
	if not nucleu:
		return _refuz_text("partitia nucleului comun nu se stie", T_LOC_NECLAR)
	n = m.group(1)
	return {"bun": True, "fel": "chkroot", "kernel": nucleu, "radacina": radacina, "subdosar": "linuxrootfs" + n,
		"loc": int(n), "argumente": ["-r" + radacina[len("/dev/"):], "-c" + n, "-m" + n]}


def _nucleu_la_fel(fisier, dispozitiv, rad=None):
	"""True cand partitia incepe exact cu octetii nucleului imaginii noi, False cand difera, None cand nu se pot citi.
	Numai citire, pe bucati de 1 MiB."""
	if not _RX_MMC.match(dispozitiv or ""):
		return None
	try:
		marime = os.path.getsize(fisier)
		if marime <= 0 or marime > _NUCLEU_MAXIM:
			return None
		with open(fisier, "rb") as a, open(os.path.join(rad or "/", dispozitiv.lstrip("/")), "rb") as b:
			ramas = marime
			while ramas > 0:
				bucata = min(ramas, 1024 * 1024)
				x, y = a.read(bucata), b.read(bucata)
				if len(x) != bucata or len(y) != bucata:
					return None
				if x != y:
					return False
				ramas -= bucata
		return True
	except (IOError, OSError, ValueError):
		return None


def tinta_de_scris(tinta, dosar, din_standby=False, rad=None):
	"""Tinta cu care se simuleaza si se scrie imaginea din `dosar` -> (tinta, textul refuzului). La locul chkroot nucleul
	comun (-k) se adauga numai cand al imaginii noi e altul, si niciodata singur din standby; altfel tinta neschimbata."""
	if tinta.get("fel") != "chkroot":
		return tinta, ""
	la_fel = _nucleu_la_fel(os.path.join(dosar, "kernel.bin"), tinta.get("kernel"), rad or RADACINA)
	if la_fel is None:
		return None, _t(T_NUCLEU_NECITIT)
	if la_fel:
		return tinta, ""
	if din_standby:
		return None, _t(T_NUCLEU_STANDBY)
	return dict(tinta, argumente=list(tinta["argumente"]) + ["-k" + tinta["kernel"][len("/dev/"):]], nucleu_scris=True), ""


def tinta_scriere(cmdline, reguli=None, rad=None):
	"""Locul din care ruleaza imaginea, din /proc/cmdline si partitiile date de bootloader:
	{"bun": True, "kernel", "radacina", "subdosar", "loc", "argumente"} sau {"bun": False, "motiv"}. Se scrie numai aici:
	nucleul si radacina se dau explicit programului de scriere, cu -m<N> numai cand sistemul sta in subdosarul
	linuxrootfs<N> (fara el programul refuza dispozitivul dat). Numai pe partitii cu numele asteptate; cu UUID sau cu alt
	nume de subdosar nu se scrie. Locul de pe stick al pornirii multiple si locurile kexec: _loc_pornire_multipla (si
	„fel”); de pe un disc USB fara pornire multipla nu se scrie."""
	H = _paza()
	reguli = reguli or {}
	if reguli.get("machinebuild") in getattr(H, "MODELE_SCRIERE_VUPLUS", ()):
		try:
			t = H.tintaVuplus(cmdline, reguli, rad)
		except (ValueError, OSError) as e:
			return _refuz_loc(str(e))
		rez = {"bun": True, "kernel": t["nucleu"], "radacina": t["radacina"], "subdosar": t["subdosar"],
			"loc": int(t["loc"] or 0), "argumente": t["argumente"].split(), "vuplus": True, "kernel_pornit": t["kernel_pornit"]}
		if t["fel"] in FELURI_PORNIRE_MULTIPLA:
			rez["fel"] = t["fel"]
		return rez
	if reguli.get("machine") in ("osmio4k", "osmio4kplus", "osmini4k"):
		from Tools.BlockDevices import nativeImagePair
		pereche = nativeImagePair(cmdline, reguli)
		if not pereche:
			return _refuz_loc("partitiile nu sunt ale imaginii pornite")
		nucleu, rad = pereche
		return {"bun": True, "kernel": nucleu, "radacina": rad, "subdosar": "", "loc": 0,
			"argumente": ["-k" + nucleu[5:], "-r" + rad[5:]]}
	radacina = _camp(cmdline, "root")
	kernel = _camp(cmdline, "kernel")
	subdosar = _camp(cmdline, "rootsubdir")
	chei = [c.split("=", 1)[0] for c in cmdline.split() if "=" in c]
	if any(chei.count(c) > 1 for c in ("root", "kernel", "rootsubdir", "blkdevparts", "kexec")):
		return _refuz_loc("parametri de pornire repetati")
	if _camp(cmdline, "kexec") == "1" or radacina.startswith("/dev/sd") or kernel.startswith("/dev/sd"):
		return _loc_pornire_multipla(cmdline)
	if not _RX_MMC.match(radacina):
		return _refuz_loc("radacina necunoscuta")
	if not subdosar:
		# MBW0912A: pornirea multipla chkroot (LOCUL FARA SUBDOSAR)
		loc_chk = _loc_fara_subdosar(cmdline, radacina, kernel, rad)
		if loc_chk is not None:
			return loc_chk
	if reguli.get("familie") == "broadcom" and subdosar and not H.partitiiDinCmdline(cmdline):
		from Components.HdsPornireMultipla import locGptPornit
		loc_gpt = locGptPornit(cmdline, rad)
		if not loc_gpt:
			return _refuz_loc("locul pornit nu este confirmat de partitiile GPT")
		loc, kernel, _marime, radacina, subdosar = loc_gpt
		return {"bun": True, "kernel": kernel, "radacina": radacina, "subdosar": subdosar, "loc": int(loc),
			"argumente": ["-k" + kernel[5:], "-r" + radacina[5:], "-m" + loc]}
	partitii = H.partitiiDinCmdline(cmdline) or []
	nume = dict((i + 1, p[0]) for i, p in enumerate(partitii))
	if reguli.get("familie") == "broadcom" and not partitii and not subdosar and not _camp(cmdline, "blkdevparts"):
		# DM900/920 si HD51 locul 1 fara subdosar: GPT, aceleasi nume reale ca la pornire.
		# Numerele din regulile modelului se verifica mai jos, dupa confirmarea numelor.
		gpt = _mediu().partitiiGptPeDisc("mmcblk0", os.path.join(rad or "/", "sys/class/block"))
		nume = dict((int(n.rsplit("p", 1)[1]), v) for n, v in gpt.items() if v)
		if len(set(nume.values())) != len(nume):
			return _refuz_loc("nume GPT repetate")

	def numele(dispozitiv):
		m = _RX_MMC.match(dispozitiv or "")
		return nume.get(int(m.group(1))) if m else None

	def locul(partitie):
		for i, p in nume.items():
			if p == partitie:
				return "/dev/mmcblk0p%d" % i
		return ""
	if subdosar:
		m = _RX_LOC.match(subdosar)
		if not m:
			return _refuz_loc("subdosar necunoscut")
		loc = int(m.group(1))
		if not _RX_MMC.match(kernel) or numele(kernel) != "linuxkernel%d" % loc or numele(radacina) != "userdata":
			return _refuz_loc("partitiile nu sunt ale locului %d" % loc)
	else:
		loc = 0
		n_kernel = reguli.get("kernel_name") or "kernel"
		n_rootfs = reguli.get("rootfs_name") or "rootfs"
		if not partitii and reguli.get("machine") == "hd51":
			n_kernel, n_rootfs = "linuxkernel", "linuxrootfs"
		if not _RX_NUME_PARTITIE.match(n_kernel) or not _RX_NUME_PARTITIE.match(n_rootfs):
			return _refuz_loc("nume de partitii ciudate")
		if numele(radacina) != n_rootfs:
			return _refuz_loc("radacina nu e pe partitia ei")
		dupa_nume = locul(n_kernel)
		if kernel and kernel != dupa_nume:
			return _refuz_loc("nucleul nu e pe partitia lui")
		kernel = dupa_nume
		if not kernel:
			return _refuz_loc("lipseste partitia nucleului")
		for cheie, valoare in (("kernel_part", kernel), ("rootfs_part", radacina)):
			din_reguli = reguli.get(cheie)
			if din_reguli and "/dev/" + din_reguli != valoare:
				return _refuz_loc("regulile modelului spun alt loc")
	argumente = ["-k" + kernel[len("/dev/"):], "-r" + radacina[len("/dev/"):]]
	if loc:
		argumente.append("-m%d" % loc)
	return {"bun": True, "kernel": kernel, "radacina": radacina, "subdosar": subdosar, "loc": loc, "argumente": argumente}


def radacina_e_aceea(tinta, stat=os.stat):
	"""True numai daca sistemul care ruleaza sta chiar pe dispozitivul din /proc/cmdline. O eroare inseamna nu."""
	try:
		return stat("/").st_dev == stat(tinta["radacina"]).st_rdev
	except (OSError, KeyError):
		return False


def citeste_tinta(rad=None, verifica_radacina=True):
	"""Locul de acum, pentru acest receptor."""
	rad = rad or _rad()
	try:
		with open(os.path.join(rad, "proc/cmdline")) as f:
			cmdline = f.read(8192)
	except (IOError, OSError, ValueError):
		return dict(_refuz_loc("/proc/cmdline"), pas="citeste_tinta/citire")
	tinta = tinta_scriere(cmdline, _paza().citesteReguli(rad), rad=rad)
	if not tinta.get("bun"):
		return dict(tinta, pas="citeste_tinta/tinta_scriere")
	if tinta.get("bun") and verifica_radacina and not radacina_e_aceea(tinta, _STAT):
		return dict(_refuz_loc("sistemul nu ruleaza de pe dispozitivul din /proc/cmdline"), pas="citeste_tinta/radacina")
	if tinta.get("bun") and tinta.get("vuplus") and verifica_radacina and not _paza().radacinaVuplusConfirmata(
			dict(tinta, nucleu=tinta["kernel"]), rad):
		return dict(_refuz_loc("radacina sau nucleul Vu+ nu sunt dispozitivele confirmate"), pas="citeste_tinta/vuplus")
	return tinta


_STAT = os.stat

# Numai prezentarea poate folosi o citire retinuta. Scrierea reciteste tinta pe lucrator.
_tinta_afisare = {"rad": None, "tinta": None, "cand": 0, "lucrare": None}


def citeste_tinta_afisare(fabrica=None):
	rad = _rad()
	if _tinta_afisare["rad"] != rad:
		_tinta_afisare.update(rad=rad, tinta=None, cand=0)
	if _tinta_afisare["lucrare"] is None and (not _tinta_afisare["cand"] or time.monotonic() - _tinta_afisare["cand"] >= 5):
		def gata(rez, eroare):
			_tinta_afisare["lucrare"] = None
			if _tinta_afisare["rad"] == rad:
				_tinta_afisare["tinta"] = rez if not eroare else _refuz_loc(str(eroare))
				_tinta_afisare["cand"] = time.monotonic()
		try:
			_tinta_afisare["lucrare"] = True
			lucrare = (fabrica or _paza().LucrareFundal)(lambda: citeste_tinta(rad), gata)
			if _tinta_afisare["lucrare"] is True:
				_tinta_afisare["lucrare"] = lucrare
		except Exception as e:
			_tinta_afisare["lucrare"] = None
			_tinta_afisare["tinta"] = _refuz_loc(str(e))
			_tinta_afisare["cand"] = time.monotonic()
	return _tinta_afisare["tinta"]


PREFIX_MONTARE_PROGRAM = "Found mountpoint for rootfs file:"


def montarea_programului(iesire):
	"""Punctul de montare al pachetului ales de programul de scriere, din iesirea simularii („Found mountpoint for rootfs
	file: X”, ultimul rand de felul acesta); "" cand nu apare."""
	montari = [r.strip()[len(PREFIX_MONTARE_PROGRAM):].strip() for r in (iesire or "").splitlines()
		if r.strip().startswith(PREFIX_MONTARE_PROGRAM)]
	return posixpath.normpath(montari[-1]) if montari and montari[-1] else ""


def _sub(cale, punct):
	cale, punct = posixpath.normpath(cale), posixpath.normpath(punct)
	return punct == "/" or cale == punct or cale.startswith(punct + "/")


def cale_sub_montarea_programului(iesire, dosar, text_montari=None, stat=os.stat, realpath=os.path.realpath):
	"""IMN0512A (de0095, Octagon SF8008 Supreme, 05.12.2026): calea pachetului asa cum o vede programul de scriere dupa ce
	isi muta radacina. Programul ia ca montare a pachetului ULTIMA montare din /proc/mounts a aceluiasi dispozitiv si muta
	in radacina noua numai /media si montarea aceea. Din 0.7.5 managerul de discuri monteaza stickul de doua ori
	(/run/media/<eticheta>-sdX1 si un bind pe /media/usb), iar lista mediilor (HdsImportSurse.medii) pastreaza prima
	montare: cu pachetul dat pe /run/media/..., dupa mutare programul nu-l mai vede, se opreste inainte de stergere
	(peticul oprire-fara-arhiva) si reporneste receptorul fara sa scrie nimic.
	Intoarce: `dosar` cand e deja sub montarea gasita de program (sau simularea n-o spune); calea sub montarea aceea cand
	e acelasi dosar (acelasi dispozitiv si inod; un bind al altui dosar al partitiei nu trece); None cand nu se poate."""
	punct = montarea_programului(iesire)
	if not punct:
		return dosar
	try:
		reala = posixpath.normpath(realpath(dosar))
	except (OSError, ValueError):
		return None
	if _sub(reala, punct) and punct != "/":
		return dosar
	try:
		montari = _mediu().citesteMontari(text_montari if text_montari is not None else _montari())
		montare = _mediu().montareaCaii(reala, montari)
		if montare is None or posixpath.normpath(montare[1]) == "/":
			return None
		rel = reala[len(posixpath.normpath(montare[1])):]
		nou = posixpath.normpath(punct + rel)
		a, b = stat(reala), stat(nou)
		if (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino):
			return None
		return nou
	except (OSError, ValueError, AttributeError):
		return None


def montarile_dispozitivului(dosar, text_montari=None, stat=os.stat):
	"""Toate punctele de montare ale dispozitivului pe care sta `dosar`, in ordinea din /proc/mounts (pentru jurnal)."""
	try:
		dev = stat(dosar).st_dev
		rez = []
		for _disp, punct, _tip in _mediu().citesteMontari(text_montari if text_montari is not None else _montari()):
			try:
				if posixpath.normpath(punct) != "/" and stat(punct).st_dev == dev:
					rez.append(punct)
			except OSError:
				pass
		return rez
	except (OSError, ValueError, AttributeError):
		return []


def simulare_buna(iesire, tinta, dosar, punct_intern=None):
	"""Verificarea proprie a simularii, din text (programul scrie „Successfully flashed” si cand nu scrie nimic): exact un
	nucleu si un sistem, cele din `dosar`, numai dispozitivele locului, subdosarul locului, nicio eroare si niciun semn ca ar
	scrie altundeva. Orice alta forma inseamna nu. punct_intern (MIG0312A, pachetul in locul intern sigur): programul
	trebuie sa fi gasit montarea pachetului chiar in acel punct (o ia pe ultima a dispozitivului) si sa nu scrie fara
	verificarea subdosarului (atunci ar sterge toata partitia)."""
	randuri = [r.strip() for r in (iesire or "").splitlines()]
	if tinta.get("vuplus"):
		t = dict(tinta, nucleu=tinta["kernel"], loc=str(tinta["loc"] or ""),
			fel=tinta.get("fel") or ("memorie" if tinta.get("loc") else "unic"))
		if not _paza().simulareVuplus(iesire, t):
			return False
	text = "\n".join(randuri).lower()
	if not randuri or "flashing currently not running image" in text:
		return False
	if punct_intern:
		montari = [r[len("Found mountpoint for rootfs file:"):].strip() for r in randuri
			if r.startswith("Found mountpoint for rootfs file:")]
		if montari != [posixpath.normpath(punct_intern)] or "Flashing without rootSubDir check" in randuri:
			return False
	if any(x in text for x in ("error", "not found", "missing", "no such file")):
		return False
	punct_program = montarea_programului(iesire)
	if punct_program and not punct_intern:
		# IMN0512A: altfel, dupa mutarea radacinii, programul nu mai vede pachetul si reporneste fara sa scrie
		try:
			reala_dosar = os.path.realpath(dosar)
		except (OSError, ValueError):
			reala_dosar = dosar
		if punct_program == "/" or not _sub(reala_dosar, punct_program):
			return False
	nuclee, sisteme, kernele, radacini = [], [], [], []
	for r in randuri:
		for inceput, lista in (("Found kernel file: ", nuclee), ("Found rootfs file: ", sisteme),
				("Found tar.xz rootfs file: ", sisteme), ("Found nfi file: ", sisteme)):
			if r.startswith(inceput):
				lista.append(r[len(inceput):].strip())
		m = re.match(r"^Using (\S+) as (kernel|rootfs) device$", r)
		if m:
			(kernele if m.group(2) == "kernel" else radacini).append(m.group(1))
		m = re.match(r"^(?:Using|Found) cmdLine (kernel|rootfs) device: (\S+)$", r)
		if m:
			(kernele if m.group(1) == "kernel" else radacini).append(m.group(2))
	try:
		baza = os.path.realpath(dosar)
	except (OSError, ValueError):
		baza = dosar
	if len(nuclee) != 1 or len(sisteme) != 1 or \
			os.path.normpath(nuclee[0]) != os.path.normpath(os.path.join(baza, "kernel.bin")) or \
			os.path.normpath(sisteme[0]) != os.path.normpath(os.path.join(baza, "rootfs.tar.bz2")):
		return False
	if not kernele or not radacini or set(kernele) != set([tinta["kernel"]]) or set(radacini) != set([tinta["radacina"]]):
		return False
	if tinta.get("fel") in FELURI_PORNIRE_MULTIPLA:
		# ca la „Imagine nouă de pe stick” (HdsSoftwareUpdate._simulareLocPornireMultipla): se scrie chiar locul pornit
		if ("Current rootfs is: %s" % tinta["radacina"]) not in randuri:
			return False
		if tinta["fel"] == "usb" and ("Flashing without rootSubDir check" not in randuri or
				any(r.startswith("Flashing multiboot partition") for r in randuri)):
			return False
		if tinta["fel"] != "usb" and "Kexec mode is: 1" not in randuri:
			return False
	if tinta.get("fel") == "chkroot" and ("Chkroot mode is: 1" not in randuri or "Force E2 stop: ENABLED" not in randuri or
			("Detected slot number from currentslotcode: %d" % tinta["loc"]) not in randuri):
		# MBW0912A: modul chkroot, cu locul de acum chiar locul scris (programul sterge numai linuxrootfsN)
		return False
	subdosare = [r[len("Current root sub dir is:"):].strip() for r in randuri if r.startswith("Current root sub dir is:")]
	if tinta["subdosar"]:
		return tinta["subdosar"] in subdosare and set(subdosare) == set([tinta["subdosar"]]) and \
			("Flashing multiboot partition %d" % tinta["loc"]) in randuri
	return not any(subdosare)


# ---------------------------------------------------------------- stickul

def _montari():
	"""Textul lui /proc/mounts; probele dau MONTARI."""
	if MONTARI is not None:
		return MONTARI
	with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
		return f.read()


MONTARI = None


def e_pe_stick(cale):
	"""True numai daca `cale` sta pe un stick USB: nici memoria interna, nici RAM-ul, nici ceva necunoscut."""
	M = _mediu()
	permis, motiv, _dispozitiv, _punct = M.verificaMediuScriere(cale, textMontari=_montari(), stat=_STAT)
	return bool(permis) and motiv == M.PERMIS_USB


# ---------------------------------------------------------------- locul intern (fara stick, MIG0312A)

def _cmdline_aici():
	try:
		with open(os.path.join(_rad(), "proc/cmdline")) as f:
			return f.read(8192)
	except (IOError, OSError, ValueError):
		return ""


def _sys_block():
	return os.path.join(_rad(), "sys/class/block")


def loc_intern():
	"""Locul intern sigur al receptorului (Tools/MediuImagine.locIntern), sau None. Puntea de pe imaginile vechi fara
	functie: None (fara stick nu se scrie, ca inainte)."""
	M = _mediu()
	if not hasattr(M, "locIntern"):
		return None
	return M.locIntern(_cmdline_aici(), _sys_block())


def punct_intern():
	return getattr(_mediu(), "PUNCT_LOC_INTERN", None) if RADACINA is None else os.path.join(RADACINA, "media",
		"hds-loc-intern")


def e_intern(punct):
	"""True cand `punct` e punctul locului intern (montat de aici)."""
	p = punct_intern()
	return bool(p) and bool(punct) and posixpath.normpath(punct) == posixpath.normpath(p)


def monteaza_intern(ruleaza=None):
	"""(punct, None) sau (None, motiv): partitia locului intern montata intreaga in punctul ei."""
	li = loc_intern()
	if not li:
		return None, "fara loc intern"
	M = _mediu()
	kw = {"punct": punct_intern(), "textMontari": _montari()}
	if ruleaza is not None:
		kw["ruleaza"] = ruleaza
	return M.monteazaLocIntern(li, **kw)


def demonteaza_intern(ruleaza=None):
	"""Scoate montarea locului intern (numai a noastra). Nu arunca."""
	try:
		M = _mediu()
		if not hasattr(M, "demonteazaLocIntern"):
			return
		kw = {"punct": punct_intern(), "textMontari": _montari()}
		if ruleaza is not None:
			kw["ruleaza"] = ruleaza
		if not M.demonteazaLocIntern(**kw):
			_jurnal("locul intern nu s-a demontat")
	except Exception as e:
		_jurnal("demontarea locului intern: %s" % e)


def e_loc_bun(cale):
	"""True cand `cale` sta pe un stick USB sau in locul intern sigur (MediuImagine, cuLocIntern)."""
	if e_pe_stick(cale):
		return True
	M = _mediu()
	try:
		permis, motiv, _d, _p = M.verificaMediuScriere(cale, textMontari=_montari(), stat=_STAT, cmdline=_cmdline_aici(),
			sysBlock=_sys_block(), cuLocIntern=True)
	except TypeError:
		# MediuImagine vechi (puntea): fara locul intern
		return False
	return bool(permis) and motiv == getattr(M, "PERMIS_INTERN", None)


def loc_liber(dosar):
	try:
		s = os.statvfs(dosar)
	except (AttributeError, OSError):
		return None
	return s.f_bavail * s.f_frsize


def loc_necesar(imagine):
	"""Arhiva, pachetul scos din ea (cat arhiva: fisierele sunt deja comprimate) si copia, cu rezerva."""
	return 2 * imagine["marime"] + REZERVA_LOC


def stickuri(rad=None):
	"""Mediile montate pentru imagine: stick sau HDD, cu aceeasi paza fata de sistemul care se rescrie."""
	C = _modul("HdsCopieSetari")
	rez = []
	for m in C.medii(rad or _rad()):
		if m.get("fel") in ("stick", "disc") and e_pe_stick(m["punct"]):
			rez.append((m["punct"], loc_liber(m["punct"])))
	# Montarile facute manual nu apar neaparat in lista gestionarului de discuri.
	if not os.environ.get("HDS_COPIE_MEDII") and "HDS_COPIE_MEDII" not in os.environ:
		for _dispozitiv, punct, _tip in _mediu().citesteMontari(_montari()):
			if punct not in [p for p, _liber in rez] and e_pe_stick(punct):
				rez.append((punct, loc_liber(punct)))
	return rez


def arhiva_locala(imagine, punct):
	"""Arhiva deja luata pe mediul ales, inclusiv din meniul vechi. Suma se cere oricum inainte de extragere."""
	for dosar in (DOSAR_PE_STICK, "", "images", "downloaded_images", "imagebackups"):
		cale = os.path.join(punct, dosar, imagine["fisier"])
		if os.path.isfile(cale) and os.path.getsize(cale) == imagine["marime"]:
			return cale
	return None


def arhiva_montata(imagine):
	"""Cauta aceeasi arhiva pe celelalte medii montate, inclusiv un loc din retea. Se copiaza pe mediul sigur."""
	for _dispozitiv, punct, tip in _mediu().citesteMontari(_montari()):
		if punct in ("/", "/boot") or tip in ("proc", "sysfs", "devtmpfs", "tmpfs", "cgroup", "cgroup2"):
			continue
		cale = arhiva_locala(imagine, punct)
		if cale:
			return cale
	return None


def dosar_imagine(punct):
	return os.path.join(punct, *DOSAR_PE_STICK.split("/"))


def curata_imaginile_vechi(punct, pastreaza=None):
	"""Scoate de pe stick arhivele luate de aici pentru alte versiuni si dosarul curat; lasa arhiva in lucru."""
	dosar = dosar_imagine(punct)
	try:
		for nume in os.listdir(dosar):
			if pastreaza and nume in (pastreaza, pastreaza + SUFIX_PARTIAL):
				continue
			if nume.endswith((".zip", ".zip" + SUFIX_PARTIAL)):
				os.remove(os.path.join(dosar, nume))
	except OSError:
		pass
	shutil.rmtree(os.path.join(punct, FOLDER_CURAT), ignore_errors=True)


# pe aceeasi partitie (forma „aceeasi”) sistemul nou se desface langa arhiva, pachetul scos si copie: rootfs-ul desfacut e
# socotit de cel mult atatea ori arhiva (bz2 pe sistemele imaginii: ~3x), fara locul eliberat de sistemul vechi
DESFACUT_ORI_ARHIVA = 4


def loc_necesar_intern(imagine, li=None):
	"""Locul cerut in memoria receptorului: ca pe stick, plus sistemul nou desfacut cand e chiar partitia scrisa."""
	n = loc_necesar(imagine)
	if (li or {}).get("fel") == "aceeasi":
		n += DESFACUT_ORI_ARHIVA * imagine["marime"]
	return n


def _alege_intern(imagine, text_fara):
	"""Locul intern sigur, cand nu e niciun stick bun (MIG0312A): (punct, None) sau (None, textul pentru om). Numai pentru o
	imagine din lista semnata care stie sa ia copia de acolo la prima pornire („loc_intern”: true): imaginea scrisa e cea
	care cauta copia si scriere.json; una mai veche le-ar lasa nefolosite si setarile s-ar pierde."""
	li = loc_intern() if not imagine.get("straina") and imagine.get("loc_intern") is True else None
	if not li:
		return None, text_fara
	punct, motiv = monteaza_intern()
	if not punct:
		_jurnal("locul intern: %s" % motiv)
		return None, _t(T_INTERN_STRICAT)
	n = 0
	for cale in (arhiva_locala(imagine, punct), os.path.join(dosar_imagine(punct), imagine["fisier"] + SUFIX_PARTIAL)):
		try:
			n = max(n, os.path.getsize(cale)) if cale else n
		except OSError:
			pass
	liber = loc_liber(punct)
	necesar = loc_necesar_intern(imagine, li)
	if liber is None or liber + n < necesar:
		demonteaza_intern()
		return None, _t(T_FARA_LOC_INTERN) % (necesar // (1024 * 1024) + 1)
	if not e_loc_bun(punct):
		_jurnal("locul intern nu trece de paza mediului")
		demonteaza_intern()
		return None, _t(T_INTERN_STRICAT)
	_jurnal("fara stick: locul intern %s" % punct)
	return punct, None


def alege_stick(imagine, rad=None, intern_voie=True):
	"""(punct, None) sau (None, textul pentru om): stickul cu cel mai mult loc; arhiva inceputa de pe el conteaza ca loc.
	Fara un stick bun, locul intern sigur (_alege_intern), numai cand intern_voie (la „Da”, nu din standby)."""
	lista = stickuri(rad)
	if not lista:
		return _alege_intern(imagine, _t(T_FARA_STICK)) if intern_voie else (None, _t(T_FARA_STICK))

	def loc_real(punct, liber):
		if liber is None:
			return 0
		n = 0
		cale = arhiva_locala(imagine, punct)
		if cale:
			n = os.path.getsize(cale)
		for sufix in ("", SUFIX_PARTIAL):
			try:
				n = max(n, os.path.getsize(os.path.join(dosar_imagine(punct), imagine["fisier"] + sufix)))
			except OSError:
				pass
		return liber + n
	lista.sort(key=lambda x: (bool(arhiva_locala(imagine, x[0])), loc_real(x[0], x[1])), reverse=True)
	punct, liber = lista[0]
	if loc_real(punct, liber) < loc_necesar(imagine):
		text = _t(T_FARA_LOC) % (loc_necesar(imagine) // (1024 * 1024) + 1)
		if intern_voie:
			intern, _text = _alege_intern(imagine, text)
			if intern:
				return intern, None
		return None, text
	motiv, punct = motiv_nume_stick(punct)
	if motiv:
		return None, _t(T_NUME_STICK)
	return punct, None


def motiv_nume_stick(cale, muta=True):
	"""(motiv, cale): muta montarea nesigura si pastreaza o cale buna, inclusiv cand lista mediilor da calea fizica."""
	M = _mediu()
	motiv, punct = M.verificaNumeStick(cale, textMontari=_montari())
	if muta and motiv in (M.REFUZ_SPATII, M.REFUZ_SEMNE) and punct:
		reala = posixpath.normpath(os.path.realpath(cale))
		try:
			if M.mutaMontarea(punct):
				nou = posixpath.join(posixpath.dirname(punct), re.sub(r"[^A-Za-z0-9._+,:@=-]", "", posixpath.basename(punct)))
				if posixpath.normpath(cale) == reala and (reala == punct or reala.startswith(punct + "/")):
					cale = nou + reala[len(punct):]
				motiv, _punct = M.verificaNumeStick(cale, textMontari=_montari())
		except (IOError, OSError) as e:
			_jurnal("montarea nu s-a mutat: %s" % e)
	return motiv, cale


# ---------------------------------------------------------------- descarcarea, cu reluare

def _sterge(cale):
	try:
		os.remove(cale)
	except OSError:
		pass


def _intreg(valoare, implicit=-1):
	try:
		return int(valoare)
	except (TypeError, ValueError):
		return implicit


def _start_range(antet):
	"""(inceput, total) din „bytes 100-199/1000”; (None, None) cand nu are forma."""
	m = re.match(r"^bytes ([0-9]+)-[0-9]+/([0-9]+)$", (antet or "").strip())
	return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def descarca(imagine, dosar, credentiale=None, progres=None, oprit=None, deschide=None, timp=TIMP_DESCARCARE,
		pauza=PAUZA_INCERCARE_S, dormi=time.sleep):
	"""Descarca arhiva in <dosar>/<fisier>.partial, reluand de unde a ramas. Intoarce (cale, None), cu fisierul gata, inca
	nerecitit, sau (None, cod): cod = retea (legatura cazuta de prea multe ori, .partial ramane), lipsa (404), loc,
	stick, marime sau oprit. La 200 pe o cerere cu Range se ia de la zero; la 416 fisierul inceput se sterge."""
	import base64
	marime = imagine["marime"]
	cale = os.path.join(dosar, imagine["fisier"])
	partial = cale + SUFIX_PARTIAL
	try:
		os.makedirs(dosar, exist_ok=True)
		if os.path.isfile(cale):
			if os.path.getsize(cale) == marime:
				return cale, None
			os.remove(cale)
		n = os.path.getsize(partial) if os.path.isfile(partial) else 0
	except OSError:
		return None, "stick"
	if n > marime:
		_sterge(partial)
		n = 0
	antete_baza = {"User-Agent": UA, "Accept": "application/octet-stream", "Cache-Control": "no-cache"}
	if credentiale and not imagine.get("straina"):
		antete_baza["Authorization"] = "Basic " + base64.b64encode(("%s:%s" % credentiale).encode("utf-8")).decode("ascii")
	adresa = imagine.get("url") or SERVER + imagine["adresa"]
	fara_progres = 0
	incercari = 0
	while n < marime:
		incercari += 1
		if oprit is not None and oprit():
			return None, "oprit"
		antete = dict(antete_baza)
		if n:
			antete["Range"] = "bytes=%d-" % n
		inainte = n
		try:
			cerere = Request(adresa, headers=antete)
			r = deschide(cerere, timeout=timp) if deschide else _deschide(cerere, timeout=timp, oficial=not imagine.get("straina"))
			try:
				cod = r.getcode()
				if n and cod == 206:
					inceput, total = _start_range(r.headers.get("Content-Range"))
					if inceput != n or total != marime:
						return None, "marime"
				elif cod == 200:
					if n:
						_jurnal("serverul a dat tot fisierul: descarcarea o ia de la zero")
					n = 0
				else:
					return None, "marime"
				mod = "ab" if n else "wb"
				try:
					f = open(partial, mod)
				except (IOError, OSError):
					return None, "stick"
				with f:
					din_sync = 0
					while n < marime:
						if oprit is not None and oprit():
							return None, "oprit"
						# socket.timeout si caderile de retea se prind mai jos; o scriere cazuta inseamna stickul
						bucata = r.read(min(BLOC, marime - n))
						if not bucata:
							break
						try:
							f.write(bucata)
							din_sync += len(bucata)
							n += len(bucata)
							if din_sync >= FSYNC_LA:
								f.flush()
								os.fsync(f.fileno())
								din_sync = 0
						except (IOError, OSError) as e:
							return None, "loc" if e.errno == errno.ENOSPC else "stick"
						if progres is not None:
							progres(n, marime)
					try:
						f.flush()
						os.fsync(f.fileno())
					except (IOError, OSError) as e:
						return None, "loc" if e.errno == errno.ENOSPC else "stick"
			finally:
				try:
					r.close()
				except Exception:
					pass
		except HTTPError as e:
			if e.code == 416:
				_sterge(partial)
				n = 0
			elif e.code in (401, 403, 404, 410):
				return None, "lipsa"
		except (URLError, HTTPException, socket.timeout, socket.error, OSError, ValueError, EOFError):
			pass
		if n >= marime:
			break
		fara_progres = fara_progres + 1 if n <= inainte else 0
		if fara_progres >= INCERCARI_FARA_PROGRES or incercari >= INCERCARI_DESCARCARE:
			return None, "retea"
		dormi(pauza)
	if n != marime:
		return None, "marime"
	try:
		os.rename(partial, cale)
	except OSError:
		return None, "stick"
	return cale, None


def goleste_cache(cale):
	"""Fisierul se scoate din memoria sistemului, ca urmatoarea citire sa vina chiar de pe stick."""
	fd = os.open(cale, os.O_RDONLY)
	try:
		os.fsync(fd)
		if hasattr(os, "posix_fadvise"):
			os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
	finally:
		os.close(fd)


_CITESTE_ARHIVA = """
import os, sys, hashlib
dest = None
if len(sys.argv) > 2:
 flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0)
 dest = os.fdopen(os.open(sys.argv[2], flags, 0o600), 'wb')
with open(sys.argv[1], 'rb') as f:
 print('0', flush=True)
 os.fsync(f.fileno())
 if hasattr(os, 'posix_fadvise'):
  os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
 h, n = hashlib.sha256(), 0
 while True:
  b = f.read(1024 * 1024)
  if not b: break
  if dest: dest.write(b)
  h.update(b)
  n += len(b)
  print(n, flush=True)
 if dest:
  dest.flush()
  os.fsync(dest.fileno())
  dest.close()
 print('sha256 ' + h.hexdigest(), flush=True)
"""


def suma_de_pe_stick(cale, oprit=None, progres=None, copie=None):
	"""Citire din mediu, cu progres si termen de inactivitate inclusiv pentru fsync/open/read blocate in nucleu.
	Procesul separat poate fi oprit fara sa tina ocupat lucratorul interfetei. Nu scrie pe receptor sau in arhiva."""
	# Enigma2 incorporeaza Python; sys.executable nu este neaparat interpretul Python.
	argumente = [PYTHON_CITIRE, "-u", "-c", _CITESTE_ARHIVA, cale] + ([copie] if copie else [])
	p = subprocess.Popen(argumente, stdout=subprocess.PIPE,
		stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
	n, suma, ramas, ultima = 0, None, b"", time.monotonic()
	try:
		with selectors.DefaultSelector() as selector:
			selector.register(p.stdout, selectors.EVENT_READ)
			while True:
				if oprit is not None and oprit():
					return None, n
				if time.monotonic() - ultima > TIMP_CITIRE_FARA_PROGRES:
					raise OSError(errno.ETIMEDOUT, "citirea arhivei fara progres, %d octeti" % n)
				if not selector.select(0.2):
					continue
				b = os.read(p.stdout.fileno(), 65536)
				if not b:
					break
				ultima = time.monotonic()
				randuri = (ramas + b).split(b"\n")
				ramas = randuri.pop()
				for rand in randuri:
					if rand.startswith(b"sha256 "):
						suma = rand[7:].decode("ascii")
					elif rand.isdigit():
						n = int(rand)
						if progres is not None:
							progres(n)
		if not suma or not _RX_SHA256.fullmatch(suma) or p.wait(timeout=1) != 0:
			raise OSError(errno.EIO, "citirea arhivei a esuat la %d octeti" % n)
		return suma, n
	finally:
		if p.poll() is None:
			p.kill()
		try:
			p.wait(timeout=1)
		except subprocess.TimeoutExpired:
			_jurnal("citirea discului asteapta nucleul; proces oprit, instalarea nu porneste")
		p.stdout.close()


def _nume_din_zip(z, cu_marcaj=True, masina=None):
	"""{nume din NUME_PACHET: numele adevarat din arhiva}: dosarul care are si nucleul, si sistemul, si marcajul. Arhivele
	publice il tin in dosarul pe care il cauta Maintenance Mode (amiko/viper4kv20, octagon/sf8008) sau in e2/update; cu mai
	multe dosare se ia primul, iar marcajul si sumele hotarasc oricum daca e cel bun. Imaginile altora n-au marcaj: acolo
	ajung nucleul si sistemul, cu e2/update intai. Arhivele Vu+ 4K (vuplus/<model>/kernel_auto.bin, fara kernel.bin in
	acelasi dosar): nucleul e kernel_auto.bin, dat sub cheia kernel.bin, iar cheia vuplus spune asta (scoate_pachetul)."""
	dosare = {}
	ordine = []
	for n in z.namelist():
		curat = n.replace("\\", "/")
		dosar, _bara, scurt = curat.rpartition("/")
		if scurt in NUME_PACHET or scurt in (NUME_NUCLEU_VUPLUS, NUME_NUCLEU_UIMAGE):
			if dosar not in dosare:
				dosare[dosar] = {}
				ordine.append(dosar)
			dosare[dosar].setdefault(scurt, n)
	for d in ordine:
		if "kernel.bin" not in dosare[d] and NUME_NUCLEU_VUPLUS in dosare[d]:
			dosare[d]["kernel.bin"] = dosare[d][NUME_NUCLEU_VUPLUS]
			dosare[d]["vuplus"] = True
		elif "kernel.bin" not in dosare[d] and NUME_NUCLEU_UIMAGE in dosare[d] and NUME_MARCAJ in dosare[d]:
			dosare[d]["kernel.bin"] = dosare[d][NUME_NUCLEU_UIMAGE]
	cerute = ("kernel.bin", "rootfs.tar.bz2") + ((NUME_MARCAJ,) if cu_marcaj else ())
	bune = [d for d in ordine if all(x in dosare[d] for x in cerute)]
	if not bune and cu_marcaj and any(n.replace("\\", "/").rpartition("/")[2] in NUME_FARA_MENIU for n in z.namelist()):
		# MIG0312A: arhiva unui receptor cu memorie NAND (Vu+ Solo SE si Duo2: kernel_cfe_auto.bin si root_cfe_auto.bin;
		# ZGEMMA H8.2H Plus si H8 SE: rootfs.ubi), pe care meniul nu o scrie: ramane pe stick, ca arhivele Vu+ 4K
		return {"fara_meniu": True}
	if masina and re.fullmatch(r"vu[a-z0-9]+", masina):
		# Arhivele pentru doua modele pot contine aceleasi nume de fisiere, inclusiv fara marcaj.
		# Forma Vu+ foloseste vuplus/<machinebuild fara prefixul vu>, ca exportul copiei proprii.
		bune = [d for d in bune if not dosare[d].get("vuplus") or
			[dpart for dpart in d.split("/") if dpart][-2:] == ["vuplus", masina[2:]]]
	if not cu_marcaj:
		bune.sort(key=lambda d: 0 if d == "/".join(SUBCALE_UPDATE) or d.endswith("/" + "/".join(SUBCALE_UPDATE)) else 1)
	return dosare[bune[0]] if bune else {}


class ArhivaVuplus(ValueError):
	"""Arhiva Vu+ cu model sau loc neconfirmat: nu se scoate si nu se sterge.
	nand=True (MIG0312A): arhiva unui receptor cu memorie NAND, pe care meniul n-o scrie deloc; la fel, ramane pe stick."""

	def __init__(self, text, nand=False):
		ValueError.__init__(self, text)
		self.nand = nand


def dosar_curat(punct):
	return os.path.join(punct, FOLDER_CURAT, *SUBCALE_UPDATE)


def scoate_pachetul(cale_zip, punct, oprit=None, cu_marcaj=True, masina=None):
	"""Numai cele patru fisiere ale pachetului in dosarul curat de pe stick (golit intai). Intoarce dosarul."""
	tinta = dosar_curat(punct)
	shutil.rmtree(tinta, ignore_errors=True)
	os.makedirs(tinta, exist_ok=True)
	with zipfile.ZipFile(cale_zip) as z:
		nume = _nume_din_zip(z, cu_marcaj, masina)
		if nume.get("fara_meniu"):
			raise ArhivaVuplus("arhiva NAND: instalarea din meniu nu exista", nand=True)
		if not nume:
			raise ValueError("arhiva nu are pachetul")
		if nume.get("vuplus"):
			text_marcaj = z.read(nume[NUME_MARCAJ]).decode("utf-8", "replace") if NUME_MARCAJ in nume and \
				z.getinfo(nume[NUME_MARCAJ]).file_size <= _paza().MARIME_MAXIMA_TEXT else None
			if not _paza().scriereVuplusPermisa(text_marcaj, _cmdline_aici(), RADACINA):
				raise ArhivaVuplus("arhiva Vu+: modelul sau locul nu sunt confirmate")
		for scurt in NUME_PACHET:
			if scurt not in nume:
				continue
			with z.open(nume[scurt]) as sursa, open(os.path.join(tinta, scurt), "wb") as dest:
				while True:
					if oprit is not None and oprit():
						raise ValueError("oprit")
					bucata = sursa.read(BLOC)
					if not bucata:
						break
					dest.write(bucata)
				dest.flush()
				os.fsync(dest.fileno())
	return tinta


def citeste_marcaj(dosar):
	H = _paza()
	try:
		cale = os.path.join(dosar, NUME_MARCAJ)
		if os.path.getsize(cale) > H.MARIME_MAXIMA_TEXT:
			return ""
		with open(cale, "rb") as f:
			return f.read().decode("utf-8", "replace")
	except OSError:
		return None


def _verifica_marcajul(H, text_marcaj, rad):
	"""Marcajul fata de receptor pentru locul care ruleaza (HdsPazaModel.verificaPachetLoc: pe Broadcom pornit din alt loc
	de multiboot, AX HD51 sau Duo 4K Lite, nucleul si radacina sunt ale locului pornit). O paza mai veche, fara ea (puntea),
	verifica strict."""
	verifica = getattr(H, "verificaPachetLoc", None) or H.verificaPachet
	return verifica(text_marcaj, radacina=rad)


def verifica_pachetul(dosar, imagine, rad=None, oprit=None):
	"""(semnul fisierelor, None) sau (None, textul pentru om): marcajul pentru acest receptor, versiunea si modelul cele din
	lista semnata, sumele din marcaj, citite de pe stick."""
	H = _paza()
	text_marcaj = citeste_marcaj(dosar)
	straina = imagine.get("straina")
	if straina and text_marcaj is None:
		return H.semnFisiere(dosar), None
	cod, _text, marcaj = _verifica_marcajul(H, text_marcaj, rad or RADACINA)
	if cod != H.PACHET_BUN:
		_jurnal("marcajul: %s" % cod)
		return None, _t(T_ALT_RECEPTOR)
	if not straina and (marcaj.get("machinebuild") != imagine.get("masina") or marcaj.get("version") != imagine.get("versiune")):
		_jurnal("marcajul e pentru %s %s, lista spune %s %s" % (marcaj.get("machinebuild"), marcaj.get("version"),
			imagine.get("masina"), imagine.get("versiune")))
		return None, _t(T_ALT_RECEPTOR)
	semn = H.semnFisiere(dosar)
	for nume in ("kernel.bin", "rootfs.tar.bz2"):
		goleste_cache(os.path.join(dosar, nume))
	sume = H.sumeSha256(dosar, oprit=oprit)
	if sume is None or H.sumeGresite(marcaj, sume) or H.semnFisiere(dosar) != semn:
		return None, _t(T_NEPOTRIVIT)
	return semn, None


# ---------------------------------------------------------------- copia completa

def pluginuri_de_om(rad=None):
	"""Numele pluginurilor puse de om (ca Components/HdsReinstalare.pluginuri_puse_de_om, si pe imaginile vechi)."""
	try:
		R = _modul("HdsReinstalare")
		if not hasattr(R, "pluginuri_puse_de_om"):
			raise ImportError("HdsReinstalare")
	except ImportError:
		R = _langa("HdsReinstalare")
	return R.pluginuri_puse_de_om(rad or _rad())


def completeaza_pluginurile(dosar_copie, rad=None):
	"""O copie facuta de o imagine veche nu are randul pluginuri=: il primeste aici, ca imaginea noua sa le puna la loc."""
	C = _modul("HdsCopieSetari")
	cale = os.path.join(dosar_copie, C.DESCRIERE)
	with open(cale, "rb") as f:
		text = f.read().decode("ascii", "replace")
	if re.search(r"^pluginuri=", text, re.M):
		return False
	rand = "pluginuri=%s" % ",".join(pluginuri_de_om(rad))
	parti = text.split("\nmd5 ", 1)
	nou = parti[0] + "\n" + rand + ("\nmd5 " + parti[1] if len(parti) > 1 else "\n")
	C._scrie_atomic(cale, nou.encode("ascii", "replace"))
	return True


def fa_copia_verificata(punct, text_setari, rad=None):
	"""(dosarul copiei, None) sau (None, motiv): copia completa pe stick, apoi recitita de acolo fisier cu fisier."""
	C = _modul("HdsCopieSetari")
	kw = {"fel": "automata"}
	if rad:
		kw["rad"] = rad
	# 0.7.4: pluginurile puse din fisiere, care nu sunt in feeduri, intra in copie cu pachetul lor refacut (dupa imaginea
	# noua se instaleaza din copie). Modulul copiei de pe imaginile vechi (puntea) nu stie parametrul.
	if getattr(C, "FA_COPIA_REFACE_PACHETE", False):
		kw["reface_pachete"] = True
	rez = C.fa_copia(punct, text_setari, **kw)
	if not rez.get("ok") or not rez.get("cale"):
		mesaje = " ".join(rez.get("mesaje") or [])
		return None, MotivCopie(mesaje) if mesaje else "copia"
	dosar = rez["cale"]
	completeaza_pluginurile(dosar, rad)
	for nume in os.listdir(dosar):
		goleste_cache(os.path.join(dosar, nume))
	# cu regulile punerii la loc, nu numai md5: o copie pe care prima pornire ar refuza-o opreste scrierea acum
	verifica = getattr(C, "verifica_punerea", None) or C.verifica_copia
	motiv = verifica(dosar)
	if motiv:
		sterge_copia_cazuta(punct, dosar, motiv)
		jurnal_dosare_mari(rad)
		return None, motiv
	return dosar, None


class MotivCopie(str):
	"""Motivul unei copii cazute care se arata omului (mesajele copiei, deja traduse)."""


def text_motiv_copie(motiv):
	"""Randul de sub T_FARA_COPIE: motivul, cand e un text pentru om (mesajele copiei sau o nota tradusa a verificarii,
	de pilda „setari.tar.gz e prea mare”); altfel nimic. AS556: Lanus a incercat de 5 ori fara sa stie de ce."""
	if isinstance(motiv, MotivCopie) or getattr(motiv, "forma", None) is not None:
		return "\n" + str(motiv)
	return ""


def sterge_copia_cazuta(punct, dosar, motiv):
	"""Copia facuta, dar refuzata de verificare, nu ramane pe stick (AS556: la Lanus ramasesera 5 copii de 272 MB). Numai un
	dosar din hdsatelit/copii-setari al mediului ales, niciodata altceva."""
	try:
		C = _modul("HdsCopieSetari")
		copii = os.path.realpath(os.path.join(punct, *getattr(C, "DOSAR_PE_MEDIU", "hdsatelit/copii-setari").split("/")))
		real = os.path.realpath(dosar)
		if os.path.dirname(real) != copii or os.path.islink(dosar) or not os.path.isdir(real):
			_jurnal("copia cazuta ramane (nu e in dosarul copiilor): %s" % dosar)
			return False
		shutil.rmtree(real)
		_jurnal("copia cazuta stearsa de pe mediu: %s (%s)" % (dosar, motiv))
		return True
	except Exception as e:
		_jurnal("copia cazuta nu s-a putut sterge: %s: %s" % (dosar, e))
		return False


def jurnal_dosare_mari(rad=None):
	"""In jurnal, cele mai mari trei dosare sau fisiere din /etc/enigma2, ca sa se vada ce a umplut copia."""
	try:
		e2 = os.path.join(rad or _rad(), "etc", "enigma2")
		marimi = []
		for nume in os.listdir(e2):
			cale = os.path.join(e2, nume)
			if os.path.islink(cale):
				continue
			if os.path.isdir(cale):
				total = 0
				for d, _s, fisiere in os.walk(cale):
					for f in fisiere:
						try:
							total += os.lstat(os.path.join(d, f)).st_size
						except OSError:
							pass
			else:
				total = os.lstat(cale).st_size
			marimi.append((total, nume))
		marimi.sort(reverse=True)
		_jurnal("copia: cele mai mari din /etc/enigma2: %s" % ", ".join("%s %d MB" % (n, t >> 20) for t, n in marimi[:3]))
	except Exception as e:
		_jurnal("copia: marimile din /etc/enigma2 nu s-au putut citi: %s" % e)


# ---------------------------------------------------------------- scrierea

def comanda_simulare(tinta, dosar):
	return [CALE_PROGRAM, "-n"] + tinta["argumente"] + [dosar]


def mediu_simulare():
	"""Mediul simularii cu textele ferestrei programului in limba omului (greseala 1201: si -n isi arata fereastra peste
	interfata, "Check only, nothing is written"). None cand textele nu se pot pregati (puntea fara modul, catalog lipsa):
	atunci simularea porneste ca inainte, in engleza."""
	try:
		mediu = _modul("HdsTexteOfgwrite").scrieTexteOfgwrite()
	except Exception as e:
		_jurnal("textele programului de instalare (simularea): %s" % e)
		return None
	return mediu if mediu and mediu.get("OFGWRITE_TEXTS") else None


def simuleaza(tinta, dosar, ruleaza=None):
	"""Iesirea simularii (-n: nu scrie nimic), cu aceleasi argumente ca scrierea. Textele ferestrei vin prin mediu, numai
	cand exista (iesirea pe consola ramane in engleza: simulare_buna o citeste)."""
	kw = {}
	mediu = mediu_simulare()
	if mediu:
		kw["env"] = mediu
	p = (ruleaza or subprocess.run)(comanda_simulare(tinta, dosar), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
		stderr=subprocess.STDOUT, timeout=120, **kw)
	iesire = p.stdout
	return iesire.decode("utf-8", "replace") if isinstance(iesire, bytes) else (iesire or "")


def comanda_scriere(tinta, dosar):
	"""Comanda shell a scrierii. init 4 opreste enigma2; daca programul se intoarce (n-a scris, n-a repornit), interfata
	revine singura, ca receptorul sa nu ramana cu ecranul negru."""
	return ("sync; echo '[hds] init 4'; init 4; sleep 3; echo '[hds] pornesc scrierea'; %s; cod=$?; "
		"echo \"[hds] programul s-a intors, cod: $cod\"; sync; sleep 5; init 3") % " ".join(
		[shlex.quote(CALE_PROGRAM)] + [shlex.quote(a) for a in tinta["argumente"]] + [shlex.quote(dosar)])


def lanseaza(comanda, cale_jurnal, env_ofgwrite=None):
	"""Comanda, detasata de acest proces, intr-o sesiune noua: init opreste la schimbarea nivelului tot grupul de procese al
	lui enigma2.sh, iar o comanda pornita simplu cu „&” moare odata cu enigma2 (receptorul ramane cu ecranul negru)."""
	with open(cale_jurnal, "wb") as jurnal:
		subprocess.Popen(["/bin/sh", "-c", comanda], stdin=subprocess.DEVNULL, stdout=jurnal, stderr=subprocess.STDOUT,
			close_fds=True, start_new_session=True, env=env_ofgwrite)


def scrie_semnul_scrierii(punct, imagine, tinta, din_standby=False, copie=None):
	"""Ce trebuie sa se vada la pornirea urmatoare; pe stick, fiindca radacina se rescrie."""
	identitate = None
	if copie:
		C = _modul("HdsCopieSetari")
		d = C.citeste_descriere(copie)
		if d is None:
			raise IOError("copie fara descriere")
		# Merge si cu modulul copiei de pe imaginile vechi, folosit de punte.
		identitate = {"nume": os.path.basename(copie.rstrip("/\\")), "descriere": C._md5(os.path.join(copie, C.DESCRIERE)),
			"amprenta": d["amprenta"], "model": d["model"]}
	cale = os.path.join(dosar_imagine(punct), FIS_SCRIERE)
	semn = {"versiune": imagine["versiune"], "sha256": imagine.get("sha256", ""), "kernel": tinta["kernel"],
		"radacina": tinta["radacina"], "subdosar": tinta["subdosar"], "cand": int(time.time()), "din_standby": bool(din_standby),
		"straina": bool(imagine.get("straina")), "copie": identitate, "fisier": imagine.get("fisier", "")}
	try:
		arhiva = arhiva_locala(imagine, punct)
		asteptata = os.path.join(dosar_imagine(punct), semn["fisier"])
		if arhiva and os.path.normpath(arhiva) == os.path.normpath(asteptata):
			# numele si marimea: ora fisierului se schimba pe stickurile FAT la remontare (pas de 2 s, fusul orar la pornire)
			semn["arhiva_marime"] = os.stat(arhiva).st_size
	except (OSError, KeyError, TypeError):
		pass
	if not imagine.get("straina"):
		# MIG0312A: baza scrisa asteptata dupa scriere (marcajul imaginii are version = versiunea din lista, verifica_pachetul)
		semn["baza"] = imagine["versiune"]
	with open(cale + ".nou", "w", encoding="utf-8") as f:
		json.dump(semn, f, sort_keys=True)
		f.flush()
		os.fsync(f.fileno())
	os.replace(cale + ".nou", cale)


def cheia_scrierii(imagine, tinta):
	return [imagine.get("versiune"), imagine.get("sha256", "")] + [tinta.get(c) for c in ("kernel", "radacina", "subdosar")]


def semn_oferta(oferta):
	return hashlib.sha256(json.dumps(oferta, sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()


def scrieri_esuate(punct):
	try:
		with open(os.path.join(dosar_imagine(punct), FIS_ESEC), encoding="utf-8") as f:
			return json.load(f)
	except (IOError, OSError, ValueError):
		return []


MAX_JURNAL_SCRIERE = 4096
RX_COD_PROGRAM = re.compile(r"\[hds\] programul s-a intors, cod: (-?[0-9]+)")


def jurnalul_scrierii(punct, maxim=MAX_JURNAL_SCRIERE):
	"""IMN0512A: (codul programului de scriere sau None cand nu s-a intors, coada iesirii lui) din jurnalul de pe stick
	(<stick>/hds-actualizare-jurnal.txt, scris de comanda scrierii); (None, "") cand fisierul lipseste. Programul isi tine
	iesirea in memorie cand o scrie intr-un fisier, deci la o repornire ceruta de el coada poate lipsi: atunci raman randurile
	„[hds]” ale comenzii si cele scrise inainte in hds-imagine-online.log."""
	try:
		with open(os.path.join(punct, NUME_JURNAL_STICK), "rb") as f:
			f.seek(0, 2)
			marime = f.tell()
			f.seek(max(0, marime - maxim))
			text = f.read().decode("utf-8", "replace")
	except (IOError, OSError):
		return None, ""
	coduri = RX_COD_PROGRAM.findall(text)
	text = "".join(c for c in text if c >= " " or c in "\n\t")
	return (int(coduri[-1]) if coduri else None), text.strip()


def verifica_dupa_scriere(punct, rad=None):
	"""Dupa pornire: None cand pe stick nu e nicio scriere de verificat; altfel {"bun", "scris", "din_standby", "acum"}.
	Bun = versiunea e cel putin cea scrisa si receptorul ruleaza din acelasi loc. Numai arhiva acestei scrieri confirmate
	se elimina; arhivele altor scrieri si cele necesare unei reluari raman pe mediu."""
	cale = os.path.join(dosar_imagine(punct), FIS_SCRIERE)
	try:
		with open(cale, "r", encoding="utf-8") as f:
			d = json.load(f)
	except (IOError, OSError, ValueError):
		return None
	if d.get("straina") and abs(time.time() - _intreg(d.get("cand"), 0)) > SEMN_STRAINA_VALABIL_S:
		# imaginea altora a pornit si acest cod n-a mai rulat de atunci: semnul e vechi, nu spune nimic despre imaginea de acum
		_sterge(cale)
		return None
	acum = versiunea_acum(rad)
	tinta = citeste_tinta(rad, verifica_radacina=False)
	aceeasi = bool(tinta.get("bun")) and all(tinta.get(c) == d.get(c) for c in ("kernel", "radacina", "subdosar"))
	if not aceeasi and tinta.get("bun") and tinta.get("fel") == "chkroot" and not d.get("subdosar") and \
			tinta.get("subdosar") == "linuxrootfs1" and all(tinta.get(c) == d.get(c) for c in ("kernel", "radacina")):
		# MBW0912A: dupa scrierea partitiei intregi (imaginea singura la radacina), initramfs-ul chkroot muta la prima pornire
		# imaginea in linuxrootfs1 (STARTUP cu rootsubdir, fara linuxrootfs1): acelasi loc, alta asezare
		aceeasi = True
	# dupa imaginea altora acest cod nu mai ruleaza: daca ruleaza, n-a scris
	bun = not d.get("straina") and aceeasi and bool(acum) and compara(acum, u"%s" % d.get("versiune")) >= 0
	# IMN0512A: ce i se spune omului ca a ramas; pe o punte e baza scrisa (meniurile arata deja versiunea noua)
	ramas = acum
	if bun and re.match(r"^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z", u"%s" % (d.get("baza") or "")):
		# MIG0312A: pe o punte enigma2 arata deja versiunea noua, deci numai baza scrisa (version= din /etc/hdsatelit-model)
		# spune ca imaginea s-a scris; un scriere.json fara camp (imagine mai veche) ramane la regula de mai sus
		baza = _baza_scrisa(rad)
		if baza != u"%s" % d.get("baza"):
			_jurnal("dupa scriere: baza scrisa %s, asteptata %s" % (baza or "?", d.get("baza")))
			bun = False
			ramas = baza or acum
	cod = None
	if not bun:
		cod, coada = jurnalul_scrierii(punct)
		if coada or cod is not None:
			_jurnal("dupa scriere: programul de scriere %s; jurnalul de pe stick (coada):\n%s" % (
				"s-a intors cu codul %d" % cod if cod is not None else "nu s-a intors (receptorul a repornit in timpul lui)",
				coada))
		else:
			_jurnal("dupa scriere: jurnalul programului de scriere lipseste de pe stick")
		esecuri = scrieri_esuate(punct)
		cheie = cheia_scrierii(d, d)
		if cheie not in esecuri:
			esecuri.append(cheie)
			_modul("HdsCopieSetari")._scrie_atomic(os.path.join(dosar_imagine(punct), FIS_ESEC),
				json.dumps(esecuri).encode("utf-8"))
	_jurnal("dupa scriere: scris %s, acum %s, acelasi loc: %s" % (d.get("versiune"), acum, aceeasi))
	_sterge(cale)
	shutil.rmtree(os.path.join(punct, FOLDER_CURAT), ignore_errors=True)
	if bun:
		nume = d.get("fisier")
		if isinstance(nume, str) and nume and os.path.basename(nume) == nume and "/" not in nume and "\\" not in nume:
			arhiva = os.path.join(dosar_imagine(punct), nume)
			try:
				marime = d.get("arhiva_marime")
				if type(marime) is int and os.stat(arhiva).st_size == marime:
					_sterge(arhiva)
			except OSError:
				pass
	if bun and e_intern(punct):
		# MIG0312A: in memoria receptorului arhiva nu ramane pana la urmatoarea actualizare (pe stick da); copia setarilor
		# ramane, e mica
		curata_imaginile_vechi(punct)
	copie = d.get("copie") if isinstance(d.get("copie"), dict) else None
	return {"bun": bun, "scris": d.get("versiune"), "din_standby": bool(d.get("din_standby")), "acum": acum, "copie": copie,
		"ramas": ramas, "cod": cod}


def copie_gresita_la_pornire(rez, copie):
	"""True cand punerea la loc automata de la prima pornire (rezultat.json, motivul "automat") a luat alta copie decat cea
	facuta chiar inainte de scriere (identitatea din scriere.json): de pilda o copie mai veche de pe un disc montat inaintea
	stickului. Atunci copia buna se cere si ea (restaurare_ramasa). Rezultatul unei cereri din meniu nu se atinge, nici
	unul fara numele copiei (nu se stie ce s-a pus)."""
	if not isinstance(rez, dict) or not isinstance(copie, dict) or rez.get("motiv") != "automat":
		return False
	pusa = rez.get("copie") if isinstance(rez.get("copie"), dict) else {}
	nume = u"%s" % (pusa.get("nume") or "")
	return bool(nume) and nume != u"%s" % (copie.get("nume") or "")


def restaurare_ramasa(copie, rad=None):
	"""Dupa o scriere buna, la pornirea sesiunii: copia facuta chiar inainte de scriere (identitatea din scriere.json) trebuia
	pusa la loc de HdsCopieSetari.pornire, din enigma2.sh, inainte de interfata. Daca acolo nu s-a pus nimic (stickul s-a
	montat abia dupa cele 20 de secunde de asteptare, de pilda), nu exista rezultat.json, nici semnul "gata": copia se cere
	acum (cererea o pune enigma2.sh la urmatoarea pornire a interfetei). La fel cand prima pornire a pus alta copie
	(copie_gresita_la_pornire: una mai veche, de pe un mediu montat inaintea stickului). ("ceruta", cale), ("lipsa", None)
	cand copia nu e pe niciun mediu, sau ("", None) cand nu e nimic de facut (copia buna a rulat, cu sau fara succes, sau
	asteapta deja)."""
	if not isinstance(copie, dict):
		return "", None
	C = _modul("HdsCopieSetari")
	r = rad or _rad()
	try:
		if C.cerere_in_asteptare(r):
			return "", None
		rez = C.citeste_rezultat(r)
		gresita = copie_gresita_la_pornire(rez, copie)
		if (rez is not None or os.path.exists(os.path.join(C.dosar_restaurare(r), C.SEMN_GATA))) and not gresita:
			return "", None
	except Exception as e:
		_jurnal("restaurarea de dupa scriere: %s" % e)
		return "", None
	asteptata = os.path.join(C.dosar_restaurare(r), FIS_COPIE_ASTEPTATA)
	for c in C.copii(rad=r):
		try:
			if C.identitate_copie(c["id"]) != copie:
				continue
		except (IOError, OSError, ValueError):
			continue
		ok, _mesaj = C.cere_punerea(c["id"], rad=r)
		_jurnal("dupa scriere: copia %s nu fusese pusa la loc la pornire%s; %s" % (os.path.basename(c["id"]),
			(" (pusa a fost %s)" % ((rez["copie"] if isinstance(rez.get("copie"), dict) else {}).get("nume") or "alta"))
				if gresita else "",
			"ceruta acum" if ok else "cererea nu s-a putut scrie"))
		if ok:
			_sterge(asteptata)
		return ("ceruta", c["id"]) if ok else ("", None)
	if not os.path.exists(asteptata):
		_jurnal("dupa scriere: copia facuta inainte de scriere nu e pe niciun mediu montat; o astept")
		try:
			os.makedirs(os.path.dirname(asteptata), exist_ok=True)
			C._scrie_atomic(asteptata, json.dumps(copie, sort_keys=True).encode("utf-8"), 0o600)
		except (IOError, OSError) as e:
			_jurnal("copia asteptata: %s" % e)
	return "lipsa", None


def copie_asteptata(rad=None):
	"""Identitatea copiei asteptate (restaurare_ramasa a gasit-o lipsa), sau None."""
	try:
		C = _modul("HdsCopieSetari")
		with open(os.path.join(C.dosar_restaurare(rad or _rad()), FIS_COPIE_ASTEPTATA), "r", encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else None
	except (IOError, OSError, ValueError, ImportError):
		return None


class _AsteptareCopie(object):
	"""Copia lipsa dupa o scriere buna: la fiecare VERIFICARE_COPIE_MS se cauta din nou pe stickurile montate. Cand apare
	stickul, copia se cere si interfata se reporneste singura cand receptorul e liber (nu sub o inregistrare, o lucrare sau
	o intrebare deschisa). Omul doar baga stickul."""

	def __init__(self):
		from enigma import eTimer
		self.ceas = eTimer()
		try:
			self._legatura = self.ceas.timeout.connect(self.verifica)
		except AttributeError:
			self.ceas.callback.append(self.verifica)
		self.repornesc = False

	def porneste(self):
		self.ceas.start(VERIFICARE_COPIE_MS, True)

	def verifica(self):
		if self.repornesc:
			return self._reporneste()
		copie = copie_asteptata()
		if copie is None:
			return
		fel, _cale = restaurare_ramasa(copie)
		if fel == "ceruta":
			self.repornesc = True
			_arata_restaurarea("ceruta")
			return self.ceas.start(VERIFICARE_COPIE_MS, True)
		if fel == "lipsa":
			return self.ceas.start(VERIFICARE_COPIE_MS, True)
		# punerea la loc a rulat altfel (din meniu): nu mai e nimic de asteptat
		try:
			_sterge(os.path.join(_modul("HdsCopieSetari").dosar_restaurare(_rad()), FIS_COPIE_ASTEPTATA))
		except Exception:
			pass

	def _reporneste(self):
		if _reporneste_cand_e_liber():
			self.repornesc = False
			return
		self.ceas.start(VERIFICARE_COPIE_MS, True)


_asteptare = []


def _asteapta_copia(repornesc=False):
	try:
		if not _asteptare:
			_asteptare.append(_AsteptareCopie())
		_asteptare[0].repornesc = _asteptare[0].repornesc or repornesc
		_asteptare[0].porneste()
	except Exception as e:
		_jurnal("asteptarea copiei: %s" % e)


def _reporneste_cand_e_liber():
	"""Repornirea interfetei pentru copia ceruta, ca la actualizarea rapida: numai cand TryQuitMainloop n-ar intreba nimic
	(fara inregistrare acum sau in 6 minute, fara lucrare in fundal, fara alta intrebare de repornire). True cand a pornit
	sau nu se mai poate face nimic de aici; False = se incearca din nou."""
	session = imagine_online.session
	if session is None:
		return True
	try:
		from Plugins.Extensions.HdsWebControl.actualizari_web import reporneste_rapid
		rez = reporneste_rapid(lambda: session)(lambda *a: None)
	except Exception as e:
		_jurnal("repornirea pentru copie: %s" % e)
		from Screens.Standby import TryQuitMainloop
		session.open(TryQuitMainloop, 3)
		return True
	return rez not in ("inregistrare", "lucrare", "intrebare")


# ---------------------------------------------------------------- setarea

def config_imagine():
	"""config.hds_imagine_online.standby: ce se pune singur in standby (imaginea completa, pachetele din feed, amandoua sau
	nimic); implicit amandoua."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigText
	if "hds_imagine_online" not in config.content.items:
		config.hds_imagine_online = ConfigSubsection()
		config.hds_imagine_online.standby = ConfigSelection(default="amandoua",
			choices=[(v, _t(t)) for v, t in VALORI_STANDBY])
	s = config.hds_imagine_online
	if "amanate" not in s.content.items:
		s.amanate = ConfigText(default="[]", fixed_size=False)
	return s


def oferta_amanata(oferta):
	"""Numai fereastra automata a imaginii, pe versiunile refuzate explicit."""
	if not oferta or oferta.get("fel") != "imagine":
		return False
	try:
		versiuni = json.loads(config_imagine().amanate.value)
		return isinstance(versiuni, list) and oferta.get("versiune") in versiuni
	except (ValueError, TypeError):
		return False


def amana_oferta(oferta):
	if not oferta or oferta.get("fel") != "imagine" or not oferta.get("versiune"):
		return
	try:
		s = config_imagine().amanate
		try:
			versiuni = json.loads(s.value)
		except (ValueError, TypeError):
			versiuni = []
		if not isinstance(versiuni, list):
			versiuni = []
		versiuni = [v for v in versiuni if isinstance(v, str)]
		if oferta["versiune"] not in versiuni:
			versiuni.append(oferta["versiune"])
		s.value = json.dumps(versiuni)
		s.save()
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("amanarea ferestrei: %s" % e)


def standby_voie(fel):
	"""fel: "imagine" sau "feed". Fara setare (o eroare): nu."""
	try:
		v = config_imagine().standby.value
	except Exception:
		return False
	return v == "amandoua" or (fel == "imagine" and v == "majore") or (fel == "feed" and v == "minore")


def seteaza_standby(valoare):
	c = config_imagine().standby
	if valoare not in [v for v, _x in VALORI_STANDBY]:
		return False
	c.value = valoare
	c.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception:
		pass
	return True


# ---------------------------------------------------------------- inregistrarile

def inregistrare_in_fereastra(session, secunde):
	"""True cand ceva se inregistreaza acum sau incepe in urmatoarele `secunde`. O eroare inseamna da: o scriere nu trebuie
	sa rupa o inregistrare."""
	try:
		nav = session.nav
		if nav.getRecordings():
			return True
		urm = nav.RecordTimer.getNextRecordingTime()
		return urm > 0 and urm - time.time() <= secunde
	except Exception as e:
		_jurnal("inregistrarile nu se pot citi: %s" % e)
		return True


def in_standby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


# ---------------------------------------------------------------- lucrarea (o singura data, pentru ecran si web)

class ImagineOnline(object):
	"""Starea comuna a ferestrei si a paginii web. Metodele ruleaza pe firul enigma2; reteaua si stickul pe fire separate,
	care scriu numai pas si progres (fereastra si pagina le citesc la rand)."""

	def __init__(self):
		self.faza = "liber"     # liber | caut | lucrez | astept | scriu
		self.pas = ""
		self.progres = (0, 0)
		self.mesaj = ""
		self.rezultat = NECAUTAT
		self.oferta = None
		self.din_standby = False
		self.session = None
		self.fabrica_lucrare = None
		self.fabrica_ceas = None
		self._lucrare = None
		self._opreste = False
		self._semn = None
		self._dosar = None
		# IMN0512A: calea pachetului sub montarea aleasa de programul de scriere (cale_sub_montarea_programului)
		self._dosar_program = None
		self._copie = None
		self._refa_copia = False
		self._punct = None
		self._tinta = None
		self._tinta_scris = None
		self._imagine = None
		self._ceas = None
		self._legatura = None
		# ultima cautare a citit stare.json al feedului si acolo nu era nimic mai nou (fara imagine_noua)
		self.feed_la_zi = False

	# ---- firele
	def _lucreaza(self, functie, gata):
		fabrica = self.fabrica_lucrare
		if fabrica is None:
			fabrica = _paza().LucrareFundal
		self._lucrare = fabrica(functie, gata)

	def _oprit(self):
		return self._opreste

	def ocupat(self):
		return self.faza != "liber"

	def _credentiale(self, canal, rad):
		return _modul("HdsActualizari").citeste_netrc(rad) if canal == "proba" else None

	# ---- cautarea
	def cauta(self, la_sfarsit=None):
		"""Citeste lista semnata si alege imaginea; pe imaginile cu feedul lor (CU_FEED) citeste si stare.json al feedului,
		iar cand feedul aduce aceeasi versiune oferta e actualizarea din feed (alege_oferta). la_sfarsit() dupa aceea, pe
		firul enigma2. False cand e alta lucrare."""
		if self.ocupat():
			return False
		rad = _rad()
		A = _modul("HdsActualizari")
		canal_feed, _surse, baza_feed = A.canalul(rad)
		canal = canal_feed if canal_feed in ("proba", "public") else "public"
		credentiale = self._credentiale(canal, rad)
		cu_feed = CU_FEED and canal_feed in ("proba", "public")
		self.faza, self.pas, self.progres, self.mesaj = "caut", _t(P_CAUT), (0, 0), ""

		def citeste():
			feed, feed_la_zi = None, False
			if cu_feed:
				try:
					img = A.imaginea(rad)
					if img.get("versiune"):
						stare, cod = A.descarca_stare(A.adresa_stare(canal_feed, baza_feed or img["baza"]),
							A.citeste_netrc(rad) if canal_feed == "proba" else None)
						if not cod:
							feed = oferta_din_feed(stare, img, canal_feed, rad, baza_feed)
							feed_la_zi = feed is None and not stare.get("imagine_noua")
				except Exception as e:
					_jurnal("starea feedului: %s" % e)
			return citeste_lista(canal, credentiale), A.fara_retea(rad), feed, feed_la_zi

		def gata(rez, eroare):
			self._lucrare = None
			self.faza, self.pas = "liber", ""
			self.feed_la_zi = False
			if eroare or rez is None:
				self.rezultat = EROARE
			else:
				(lista, cod), fara, feed, self.feed_la_zi = rez
				if cod and feed:
					# lista imaginilor nu s-a citit, dar feedul are o versiune noua: ea e oferta
					self.oferta, self.rezultat = feed, OFERTA
				elif cod == FARA_RASPUNS and fara:
					self.rezultat = FARA_RETEA
				elif cod:
					self.rezultat = cod
				else:
					self._din_lista(lista, canal, rad, feed)
			if self.rezultat != OFERTA:
				self.oferta = None
			if la_sfarsit is not None:
				la_sfarsit()
		self._lucreaza(citeste, gata)
		return True

	def _din_lista(self, lista, canal, rad, feed=None):
		masina = masina_acum(rad)
		acum = versiunea_acum(rad)
		baza = _baza_scrisa(rad)
		versiunea_noua = acum
		imagine = alege_imaginea(lista, masina, acum, canal, baza) if masina else None
		oferta_imagine = None
		date = lista.get("date_versiuni") or {}
		if imagine is not None:
			motiv = garda_imagine(imagine, baza, versiunea_noua, constructia_acum(rad), canal)
			if motiv:
				_jurnal("garda: nu ofer imaginea: %s" % motiv)
				imagine = None
		if imagine is not None:
			if imagine.get("treapta") and acum and baza and compara(acum, imagine["versiune"]) >= 0:
				# treapta pe o punte: omul vede baza scrisa („Acum ai 0.7.4”), nu versiunea pachetelor (tot 0.8.0)
				acum = baza
			oferta_imagine = {"fel": "imagine", "imagine": imagine, "canal": canal, "versiune": imagine["versiune"],
				"data": imagine.get("data") or "", "acum": acum, "data_acum": date.get(acum) or data_din_jurnal(acum, rad)}
			if imagine.get("treapta"):
				oferta_imagine["treapta"] = True
				if not versiunea_noua or compara(versiunea_noua, imagine["versiune"]) >= 0:
					# o punte (enigma2 arata deja versiunea oferita peste o baza veche) sau versiunea care ruleaza nu se
					# stie: atunci treapta nu se pune singura in standby (_incearca_standby)
					oferta_imagine["punte"] = True
					if versiunea_noua and baza and acum == baza and versiunea_noua != baza:
						# IMN0512A: ce arata meniurile (pachetele), ca fereastra sa spuna de ce „baza” difera de Despre
						oferta_imagine["meniu"] = versiunea_noua
		oferta = alege_oferta(oferta_imagine, feed)
		if oferta is None:
			self.rezultat = LA_ZI
			self.oferta = None
			return
		if oferta_imagine is not None and oferta is feed:
			_jurnal("oferta: actualizarea din feed %s, nu imaginea completa %s (aceeasi versiune, fara instalare de la zero)"
				% (feed["versiune"], imagine["versiune"]))
		self.oferta = oferta
		self.rezultat = OFERTA

	@staticmethod
	def _valori_punte(o):
		"""Versiunile pentru textele treptei de pe punte (IMN0512A), sau None cand oferta nu e treapta pe o punte cu meniurile
		stiute: acolo meniurile arata deja versiunea oferita si „Acum ai” singur ar parea o imagine mai veche."""
		if not o or o.get("fel") != "imagine" or not (o.get("treapta") and o.get("punte") and o.get("meniu")):
			return None
		return {"noua": versiune_cu_data(o["versiune"], o.get("data")), "baza": versiune_cu_data(o["acum"], o.get("data_acum")),
			"meniu": o["meniu"]}

	def text_oferta(self, oferta=None):
		"""Fraza ferestrei, cu versiunile si datele lor."""
		o = oferta or self.oferta
		if not o:
			return ""
		valori = self._valori_punte(o)
		if valori:
			return _t(T_IMAGINE_PUNTE) % valori
		noua, acum = versiune_cu_data(o["versiune"], o["data"]), versiune_cu_data(o["acum"], o["data_acum"])
		return _t(T_IMAGINE if o["fel"] == "imagine" else T_VERSIUNE) % (noua, acum)

	def explicatie_oferta(self, oferta=None):
		"""Randul de sub fraza ferestrei: numai pe punte, de ce meniurile arata deja versiunea oferita; "" altfel."""
		valori = self._valori_punte(oferta or self.oferta)
		return _t(T_PUNTE_EXPLICA) % valori if valori else ""

	# ---- „Da, actualizeaza”
	def poate_porni(self, oferta=None, din_standby=False, _pregatire=False):
		"""("", punctul stickului) sau (textul de ce nu, None); pregateste montarea stickului cand numele o cere. Fara stick,
		locul intern sigur (MIG0312A), numai cand nu e din standby: acolo scrierea fara stick nu porneste singura."""
		if self.ocupat() and not _pregatire:
			return _t(P_CAUT) if self.faza == "caut" else (self.pas or self.mesaj), None
		o = oferta or self.oferta
		if o and o.get("fel") == "feed":
			# actualizarea din feed: fara stick si fara loc de scriere; o opreste numai alta lucrare a actualizarilor
			return _modul("HdsActualizari").actualizari.poate_porni(), None
		if not o or o.get("fel") != "imagine":
			return _t(T_LA_ZI), None
		if not o["imagine"].get("straina"):
			motiv = motiv_forma()
			if motiv:
				return motiv, None
		tinta = citeste_tinta()
		if not tinta.get("bun"):
			_jurnal("locul nu e bun: %s" % tinta.get("motiv"))
			return text_loc(tinta), None
		punct, text = alege_stick(o["imagine"], intern_voie=not din_standby)
		if not punct:
			return text, None
		return "", punct

	def porneste(self, din_standby=False, versiune=None, oferta=None):
		"""Un singur „Da”: tot drumul, pana la scriere. `versiune` si `oferta`: ce a vazut omul inainte de Da. False, cu
		mesajul de ce, cand nu porneste; nu s-a schimbat nimic."""
		if (versiune is not None and (not self.oferta or self.oferta.get("versiune") != versiune)) or \
				(oferta is not None and oferta != semn_oferta(self.oferta)):
			self.mesaj = _t(T_LA_ZI)
			return False
		if self.ocupat() or not self.oferta:
			self.mesaj = self.pas or _t(T_LA_ZI)
			return False
		if self.oferta.get("fel") == "feed":
			motiv, _punct = self.poate_porni(din_standby=din_standby)
			if motiv:
				self.mesaj = motiv
				return False
			# "Da" la o versiune din feed (fereastra, meniul sau pagina web): actualizarea obisnuita, care cauta, instaleaza
			# si reporneste interfata cand receptorul e liber
			if not porneste_feed(self.session):
				self.mesaj = _modul("HdsActualizari").actualizari.mesaj or _t(T_FEED_OCUPAT)
				return False
			_jurnal("porneste: actualizarea din feed %s, %s" % (self.oferta.get("versiune"), "din standby" if din_standby else
				"cerut de om"))
			self.mesaj = _t(T_FEED_PORNIT)
			return True
		if self.oferta.get("fel") != "imagine":
			self.mesaj = _t(T_LA_ZI)
			return False
		return self._pregateste_pornirea(dict(self.oferta), din_standby)

	def porneste_straina(self, ident, confirmat=False):
		"""Imaginea altora (inregistreaza_imagini), numai dupa avertisment: `confirmat` spune ca omul a ales Da la el. Niciodata
		din standby. False, cu mesajul de ce, cand nu porneste; nu s-a schimbat nimic."""
		x = [i for i in imagini_straine() if i["id"] == ident]
		if not x or not confirmat:
			self.mesaj = _t(T_FARA_FISIER) if not x else _t(T_OPRIT)
			return False
		if self.ocupat():
			self.mesaj = self.pas or _t(P_CAUT)
			return False
		imagine = dict(x[0], masina=masina_acum())
		return self._pregateste_pornirea({"fel": "imagine", "imagine": imagine}, False, straina=True)

	def _pregateste_pornirea(self, oferta, din_standby, straina=False):
		"""Accepta un singur Da; discul, GPT si montarea se verifica pe lucrator."""
		imagine = dict(oferta["imagine"])
		self._punct, self._imagine = None, imagine
		self._opreste, self.din_standby = False, bool(din_standby)
		self.faza, self.pas, self.progres, self.mesaj = "lucrez", _t(P_INAINTE), (0, 0), ""
		pregatit = {"punct": None}

		def pregateste():
			if straina:
				tinta = citeste_tinta()
				if not tinta.get("bun"):
					return None, tinta, None, text_loc(tinta)
				punct, motiv = alege_stick(imagine)
			else:
				motiv, punct = self.poate_porni(oferta, din_standby=din_standby, _pregatire=True)
				pregatit["punct"] = punct
				tinta = citeste_tinta() if punct else None
			pregatit["punct"] = punct
			if motiv:
				return punct, tinta, None, motiv
			if not tinta or not tinta.get("bun"):
				return punct, tinta, None, text_loc(tinta or {})
			if din_standby and any(cheia_scrierii(imagine, tinta) in scrieri_esuate(p) for p, _liber in _stickuri_sigur()):
				return punct, tinta, None, _t(T_NESCRIS) % (versiunea_acum_sigur() or "?")
			return punct, tinta, self._credentiale(oferta.get("canal"), _rad()), None

		def gata(rez, eroare):
			self._lucrare = None
			if eroare or rez is None:
				self._punct = pregatit["punct"]
				return self._gata(_t(T_INTERN_STRICAT))
			punct, tinta, credentiale, motiv = rez
			self._punct = punct
			if self._opreste:
				return self._gata(_t(T_OPRIT))
			if motiv:
				return self._gata(motiv)
			self._incepe(imagine, punct, din_standby, credentiale, tinta=tinta)
		try:
			self._lucreaza(pregateste, gata)
		except Exception:
			self._gata(_t(T_INTERN_STRICAT))
		return self.faza != "liber" or not self.mesaj

	def _incepe(self, imagine, punct, din_standby, credentiale, tinta=None):
		self._copie, self._refa_copia = None, False
		self._imagine, self._punct, self.din_standby = imagine, punct, bool(din_standby)
		self._tinta = tinta if tinta is not None else citeste_tinta()
		self._tinta_scris = None
		self._opreste = False
		self.mesaj = ""
		self.faza, self.pas, self.progres = "lucrez", self._t_loc(P_DESCARC, P_DESCARC_INTERN) % (0, 0,
			imagine["marime"] // (1024 * 1024)), (0, imagine["marime"])
		_jurnal("locul: %s%s" % (self._tinta["argumente"], ", pachetul in locul intern" if e_intern(punct) else ""))
		self._lucreaza(lambda: self._drum_stick(imagine, punct, credentiale), self._dupa_stick)

	def text_lucrare(self, oferta=None):
		"""Fraza de sus cat merge lucrarea: imaginea altora spune ce este, altfel fraza ofertei."""
		i = self._imagine or {}
		if i.get("straina") and self.faza in ("lucrez", "astept", "scriu"):
			return _t(T_STRAINA) % numele_strainei(i)
		return self.text_oferta(oferta)

	def opreste(self):
		"""Rosu in fereastra, sau pagina web: se opreste la urmatoarea bucata; fisierul inceput ramane."""
		if self.faza in ("lucrez", "astept"):
			self._opreste = True
			if self.faza == "astept":
				self._gata(_t(T_OPRIT))
			return True
		return False

	def _t_loc(self, text_stick, text_intern):
		"""Textul pasului pentru locul ales: pe stick, sau in memoria receptorului (locul intern, MIG0312A)."""
		return _t(text_intern if e_intern(self._punct) else text_stick)

	def _progres(self, n, total):
		self.progres = (n, total)
		self.pas = self._t_loc(P_DESCARC, P_DESCARC_INTERN) % (n * 100 // max(total, 1), n // (1024 * 1024),
			total // (1024 * 1024))

	def _drum_stick(self, imagine, punct, credentiale):
		"""Pe firul separat: descarcarea, citirea de pe stick, pachetul, marcajul si sumele. Intoarce (dosar, semn, text)."""
		straina = imagine.get("straina")
		if straina and not imagine["marime"]:
			imagine["marime"] = marime_de_pe_server(imagine["url"]) or 0
			if not imagine["marime"]:
				return None, None, _t(T_FARA_FISIER)
			liber = loc_liber(punct)
			if liber is not None and liber < loc_necesar(imagine):
				return None, None, self._t_loc(T_FARA_LOC, T_FARA_LOC_INTERN) % (loc_necesar(imagine) // (1024 * 1024) + 1)
		curata_imaginile_vechi(punct, imagine["fisier"])
		dosar = dosar_imagine(punct)
		os.makedirs(dosar, exist_ok=True)
		cale = arhiva_locala(imagine, punct)
		cod = None
		if cale is None:
			sursa = arhiva_montata(imagine)
			if sursa:
				cale = os.path.join(dosar, imagine["fisier"])
				partial = cale + SUFIX_PARTIAL
				try:
					suma, marime = suma_de_pe_stick(sursa, self._oprit,
						lambda n: self._progres(n, imagine["marime"]), copie=partial)
					if suma is None:
						return None, None, _t(T_OPRIT)
					if marime != imagine["marime"] or (imagine.get("sha256") and suma != imagine["sha256"]):
						_sterge(partial)
						return None, None, _t(T_NEPOTRIVIT)
					os.replace(partial, cale)
					_jurnal("arhiva existenta copiata pe mediul instalarii: %s" % sursa)
				except OSError as e:
					_jurnal("copierea arhivei existente: %s" % e)
					return None, None, _t(T_MEDIU_LENT) if e.errno == errno.ETIMEDOUT else \
						self._t_loc(T_STICK_STRICAT, T_INTERN_STRICAT)
			else:
				cale, cod = descarca(imagine, dosar, credentiale, self._progres, self._oprit)
		if cod:
			_jurnal("descarcarea: %s" % cod)
			return None, None, {"retea": _t(T_FARA_RETEA), "lipsa": _t(T_FARA_FISIER), "oprit": _t(T_OPRIT),
				"marime": _t(T_NEPOTRIVIT), "loc": self._t_loc(T_FARA_LOC, T_FARA_LOC_INTERN) % (loc_necesar(imagine) // (1024 * 1024) + 1)}.get(cod,
				self._t_loc(T_STICK_STRICAT, T_INTERN_STRICAT))
		self.pas, self.progres = self._t_loc(P_VERIFIC, P_VERIFIC_INTERN), (0, 0)
		try:
			def progres(n):
				self.progres = (n, imagine["marime"])
				self.pas = _t(P_VERIFIC_PROGRES) % (n * 100 // max(1, imagine["marime"]),
					n // (1024 * 1024), imagine["marime"] // (1024 * 1024))
			suma, marime = suma_de_pe_stick(cale, self._oprit, progres)
		except (IOError, OSError) as e:
			_jurnal("verificarea arhivei %s: %s" % (cale, e))
			return None, None, _t(T_MEDIU_LENT) if e.errno == errno.ETIMEDOUT else \
				self._t_loc(T_STICK_STRICAT, T_INTERN_STRICAT)
		if suma is None:
			return None, None, _t(T_OPRIT)
		if marime != imagine["marime"] or (imagine.get("sha256") and suma != imagine["sha256"]) or (not straina and not imagine.get("sha256")):
			_jurnal("arhiva de pe stick: %d octeti, suma %s; lista: %d, %s" % (marime, suma, imagine["marime"], imagine.get("sha256")))
			_sterge(cale)
			return None, None, _t(T_NEPOTRIVIT)
		self.pas = self._t_loc(P_PREGATESC, P_PREGATESC_INTERN)
		try:
			pachet = scoate_pachetul(cale, punct, self._oprit, cu_marcaj=not straina, masina=imagine.get("masina"))
		except (IOError, OSError) as e:
			return None, None, self._t_loc(T_FARA_LOC, T_FARA_LOC_INTERN) % (loc_necesar(imagine) // (1024 * 1024) + 1) \
				if e.errno == errno.ENOSPC else self._t_loc(T_STICK_STRICAT, T_INTERN_STRICAT)
		except ArhivaVuplus as e:
			# arhiva e buna si ramane pe stick (nu se descarca din nou), dar nu se instaleaza din meniu
			_jurnal("arhiva: %s" % e)
			return None, None, (_t(T_VUPLUS_PE_STICK) % DOSAR_PE_STICK) + " " + _t(T_NAND if e.nand else T_VUPLUS)
		except (ValueError, KeyError, zipfile.BadZipFile, RuntimeError) as e:
			_jurnal("arhiva: %s" % e)
			if self._opreste:
				return None, None, _t(T_OPRIT)
			_sterge(cale)
			return None, None, _t(T_ALT_RECEPTOR if straina else T_NEPOTRIVIT)
		semn, text = verifica_pachetul(pachet, imagine, RADACINA, self._oprit)
		if text:
			return None, None, text
		return pachet, semn, None

	def _dupa_stick(self, rez, eroare):
		self._lucrare = None
		if eroare or rez is None:
			_jurnal("lucrarea: %s" % eroare)
			return self._gata(self._t_loc(T_STICK_STRICAT, T_INTERN_STRICAT))
		dosar, semn, text = rez
		if text:
			return self._gata(text)
		if self._opreste:
			return self._gata(_t(T_OPRIT))
		self._dosar, self._semn = dosar, semn
		self._dosar_program = None
		# copia chiar inainte de scriere, cu setarile de acum (config.pickle numai pe firul enigma2)
		self.pas, self.progres = self._t_loc(P_COPIE, P_COPIE_INTERN), (0, 0)
		try:
			text_setari = _modul("HdsCopieSetari").text_setari_acum()
		except Exception as e:
			_jurnal("setarile: %s" % e)
			return self._gata(self._t_loc(T_FARA_COPIE, T_FARA_COPIE_INTERN))
		if text_setari is None and "Components.config" in sys.modules:
			return self._gata(self._t_loc(T_FARA_COPIE, T_FARA_COPIE_INTERN))
		try:
			_modul("HdsCulegereCanale").inainte_de_copie()
		except Exception as e:
			_jurnal("baza canalelor: %s" % e)
		punct, tinta = self._punct, self._tinta

		din_standby = self.din_standby

		def copia_si_simularea():
			# MBW0912A: la locul chkroot nucleul comun numai cand al imaginii noi e altul (LOCUL FARA SUBDOSAR)
			tinta_scris, refuz = tinta_de_scris(tinta, dosar, din_standby)
			if refuz:
				return refuz, ""
			self._tinta_scris = tinta_scris
			if tinta_scris.get("nucleu_scris"):
				_jurnal("nucleul comun se scrie si el: %s" % tinta_scris["kernel"])
			dosar_copie, motiv = fa_copia_verificata(punct, text_setari, RADACINA)
			if motiv:
				_jurnal("copia: %s" % motiv)
				return self._t_loc(T_FARA_COPIE, T_FARA_COPIE_INTERN) + text_motiv_copie(motiv), ""
			self._copie = dosar_copie
			self.pas = _t(P_INAINTE)
			if tinta_scris.get("nucleu_scris"):
				self.pas = "%s %s" % (self.pas, _t(P_NUCLEU_COMUN))
			if self._opreste:
				return _t(T_OPRIT), ""
			iesire = simuleaza(tinta_scris, dosar)
			if e_intern(punct):
				return "", iesire
			program = cale_sub_montarea_programului(iesire, dosar)
			if program is None:
				_jurnal("simularea: programul ia pachetul din montarea %s, iar %s nu se gaseste acolo (montarile: %s)" % (
					montarea_programului(iesire) or "?", dosar, ", ".join(montarile_dispozitivului(dosar)) or "?"))
				return _t(T_SIMULARE), ""
			if program != dosar:
				_jurnal("simularea: programul ia pachetul din montarea %s; ii dau %s in loc de %s (montarile: %s)" % (
					montarea_programului(iesire), program, dosar, ", ".join(montarile_dispozitivului(dosar)) or "?"))
				iesire = simuleaza(tinta_scris, program)
			self._dosar_program = program
			return "", iesire

		self._lucreaza(copia_si_simularea, self._dupa_copie)

	def _dupa_copie(self, rez, eroare):
		self._lucrare = None
		if eroare or rez is None:
			_jurnal("copia sau simularea: %s" % eroare)
			return self._gata(_t(T_SIMULARE))
		text, iesire = rez
		if text:
			return self._gata(text)
		if not simulare_buna(iesire, self._tinta_scris or self._tinta, self._dosar_program or self._dosar,
				self._punct if e_intern(self._punct) else None):
			_jurnal("simularea nu e buna:\n%s" % iesire[-2000:])
			return self._gata(_t(T_SIMULARE))
		self._poarta()

	def _ceasul(self, ms):
		if self._ceas is None:
			fabrica = self.fabrica_ceas
			if fabrica is None:
				from enigma import eTimer as fabrica
			t = fabrica()
			try:
				self._legatura = t.timeout.connect(self._poarta)
			except AttributeError:
				t.callback.append(self._poarta)
			self._ceas = t
		self._ceas.stop()
		self._ceas.start(int(ms), True)

	def _poarta(self, _verificat=False):
		"""Ultima poarta, pe firul enigma2, chiar inainte de scriere."""
		if self.faza not in ("lucrez", "astept") or self._opreste:
			return self._gata(_t(T_OPRIT))
		if self.din_standby and not in_standby():
			_jurnal("omul a pornit receptorul: scrierea din standby ramane pentru data viitoare")
			return self._gata("")
		fereastra = FEREASTRA_STANDBY_S if self.din_standby else FEREASTRA_INREGISTRARE_S
		if inregistrare_in_fereastra(self.session, fereastra):
			if self.din_standby:
				_jurnal("o inregistrare in ora urmatoare: scrierea din standby ramane pentru data viitoare")
				return self._gata("")
			self.faza, self.pas = "astept", _t(P_ASTEPT)
			self._refa_copia = True
			return self._ceasul(ASTEPTARE_INREGISTRARE_MS)
		if self._refa_copia:
			self.faza = "lucrez"
			def gata_loc(bun, eroare):
				self._lucrare = None
				if eroare or not bun or self._opreste:
					return self._gata(_t(T_OPRIT) if self._opreste else self._t_loc(T_STICK_STRICAT, T_INTERN_STRICAT))
				self._refa_copia, self.faza = False, "lucrez"
				self._dupa_stick((self._dosar, self._semn, None), None)
			return self._lucreaza(lambda: e_loc_bun(self._punct) if e_intern(self._punct) else e_pe_stick(self._punct), gata_loc)
		if not _verificat:
			self.faza = "lucrez"
			self.pas = _t(P_INAINTE)
			return self._lucreaza(self._refuz_inainte_de_scriere, self._dupa_poarta)
		self._scrie()

	def _dupa_poarta(self, refuz, eroare):
		self._lucrare = None
		if eroare or refuz:
			return self._gata(refuz or self._t_loc(T_STICK_STRICAT, T_INTERN_STRICAT))
		# O inregistrare sau iesirea din standby poate aparea cat lucratorul citeste discul.
		self._poarta(_verificat=True)

	def _refuz_inainte_de_scriere(self):
		H = _paza()
		dosar = self._dosar
		M = _mediu()
		intern = e_intern(self._punct)
		if intern:
			# MIG0312A: locul intern sigur, verificat din nou chiar inainte de scriere (dosarul locului dupa inod)
			try:
				permis, motiv, _d, _p = M.verificaMediuScriere(dosar, textMontari=_montari(), stat=_STAT,
					cmdline=_cmdline_aici(), sysBlock=_sys_block(), cuLocIntern=True)
			except TypeError:
				permis, motiv, _d, _p = False, "fara loc intern", None, None
			bun = bool(permis) and motiv == getattr(M, "PERMIS_INTERN", None)
		else:
			permis, motiv, _d, _p = M.verificaMediuScriere(dosar, textMontari=_montari(), stat=_STAT)
			bun = bool(permis) and motiv == M.PERMIS_USB
		if not bun:
			_jurnal("mediul nu e bun: %s" % motiv)
			return _t(T_INTERN_STRICAT if intern else T_STICK_STRICAT)
		if pe_tinta(self._tinta or {}, _d, intern=intern):
			_jurnal("pachetul sta pe o partitie in care se scrie: %s" % _d)
			return _t(T_LOC_STRAIN)
		if motiv_nume_stick(dosar, muta=False)[0]:
			return _t(T_NUME_STICK)
		try:
			if not self._copie:
				return self._t_loc(T_FARA_COPIE, T_FARA_COPIE_INTERN)
			for nume in os.listdir(self._copie):
				goleste_cache(os.path.join(self._copie, nume))
			if _modul("HdsCopieSetari").verifica_copia(self._copie):
				return self._t_loc(T_FARA_COPIE, T_FARA_COPIE_INTERN)
		except (IOError, OSError, ValueError):
			return self._t_loc(T_FARA_COPIE, T_FARA_COPIE_INTERN)
		text_marcaj = citeste_marcaj(dosar)
		if (H.citesteReguli(RADACINA) or {}).get("machinebuild") in getattr(H, "MODELE_SCRIERE_VUPLUS", ()) and \
				not H.scriereVuplusPermisa(text_marcaj, _cmdline_aici(), RADACINA):
			return _t(T_VUPLUS)
		if not ((self._imagine or {}).get("straina") and text_marcaj is None):
			cod, _text, _marcaj = _verifica_marcajul(H, text_marcaj, RADACINA)
			if cod != H.PACHET_BUN:
				return _t(T_ALT_RECEPTOR)
		if H.semnFisiere(dosar) != self._semn:
			return _t(T_NEPOTRIVIT)
		tinta = citeste_tinta()
		if not tinta.get("bun") or tinta != self._tinta:
			return _t(T_LOC_STRAIN)
		return None

	def _scrie(self):
		env_ofgwrite = None
		try:
			env_ofgwrite = _modul("HdsTexteOfgwrite").scrieTexteOfgwrite()
		except Exception as e:
			_jurnal("textele programului de instalare: %s" % e)
		try:
			_modul("HdsCulegereCanale").opreste_scrierile()
		except Exception as e:
			_jurnal("baza canalelor: %s" % e)
		try:
			_modul("HdsAfisaj").actualizare(True)
		except Exception:
			pass
		try:
			scrie_semnul_scrierii(self._punct, self._imagine, self._tinta, self.din_standby, self._copie)
			if e_intern(self._punct):
				_semn_fara_stick(True)
			dosar_program = self._dosar_program or self._dosar
			comanda = comanda_scriere(self._tinta_scris or self._tinta, dosar_program)
			# IMN0512A: radacina nu se sterge cand programul se opreste devreme, deci randul ramane si dupa repornire
			_jurnal("scrierea: montarile pachetului: %s" % (", ".join(montarile_dispozitivului(dosar_program)) or "?"))
			_jurnal("scrierea: %s" % comanda)
			lanseaza(comanda, os.path.join(self._punct, NUME_JURNAL_STICK), env_ofgwrite=env_ofgwrite)
		except (IOError, OSError) as e:
			_jurnal("scrierea n-a pornit: %s" % e)
			try:
				_modul("HdsAfisaj").actualizare(False)
			except Exception:
				pass
			return self._gata(self._t_loc(T_STICK_STRICAT, T_INTERN_STRICAT))
		self.faza, self.pas, self.progres, self.mesaj = "scriu", _t(P_SCRIU), (0, 0), ""
		if (self._tinta_scris or {}).get("nucleu_scris"):
			# MBW0912A: nucleul comun tuturor locurilor se scrie si el; se spune pe ecran
			self.pas = "%s %s" % (self.pas, _t(P_NUCLEU_COMUN))

	def _gata(self, text):
		self.mesaj = text
		self._opreste = False
		if self._ceas is not None:
			self._ceas.stop()
		if text:
			_jurnal("oprit: %s" % text)
		if e_intern(self._punct):
			# MIG0312A: fara scriere, locul intern nu ramane montat (descarcarea inceputa ramane acolo, se reia la urmatorul Da)
			self.faza, self.pas, self.progres = "lucrez", _t(P_INAINTE), (0, 0)
			def gata_curatare(_rez, _eroare):
				self._lucrare, self._punct = None, None
				self.faza, self.pas, self.progres = "liber", "", (0, 0)
				self._opreste = False
			try:
				return self._lucreaza(demonteaza_intern, gata_curatare)
			except Exception as e:
				_jurnal("demontarea in fundal nu a pornit: %s" % e)
				return gata_curatare(None, str(e))
		self.faza, self.pas, self.progres = "liber", "", (0, 0)

	# ---- pentru fereastra si web
	def stare_publica(self):
		o = self.oferta or {}
		text = self.text_lucrare() if o or self._imagine else ""
		if text and self.faza == "liber" and o:
			# IMN0512A: pe punte pagina web pune explicatia dupa fraza ofertei, ca fereastra sub ea
			text = " ".join(x for x in (text, self.explicatie_oferta()) if x)
		return {"faza": self.faza, "pas": self.pas, "progres": list(self.progres), "mesaj": self.mesaj,
			"oferta": semn_oferta(self.oferta),
			"rezultat": self.rezultat, "text": text, "versiune": o.get("versiune") or "",
			"fel": o.get("fel") or "", "acum": versiunea_acum_sigur(), "standby": _standby_valoare(),
			"straine": _straine_publice()}


def _straine_publice():
	"""Imaginile altora pentru pagina web: fara adrese, cu starea si avertismentul."""
	try:
		return [{"id": x["id"], "sectiune": x["sectiune"], "nume": numele_strainei(x), "stare": _t(T_NEVERIFICATA),
			"avertisment": text_avertisment_strain(x)} for x in imagini_straine()]
	except Exception as e:
		_jurnal("imaginile altora: %s" % e)
		return []


# versiunea de acum, tinuta minte dupa data si marimea status-ului opkg (12.11.2026): pagina web o cere la 2 s, iar fiecare
# cerere citea si desfacea intreg /var/lib/opkg/status pe firul principal (sute de KB); se schimba numai cand opkg instaleaza
_versiune_tinuta = {"semn": None, "valoare": ""}


def _semn_status(rad):
	try:
		s = os.stat(os.path.join(rad, "var", "lib", "opkg", "status"))
		return (rad, s.st_mtime_ns, s.st_size)
	except OSError:
		return None


def versiunea_acum_sigur():
	try:
		rad = _rad()
		semn = _semn_status(rad)
		if semn is not None and semn == _versiune_tinuta["semn"]:
			return _versiune_tinuta["valoare"]
		v = versiunea_acum(rad)
		_versiune_tinuta["semn"], _versiune_tinuta["valoare"] = semn, v
		return v
	except Exception:
		return ""


def _standby_valoare():
	try:
		return config_imagine().standby.value
	except Exception:
		return "amandoua"


imagine_online = ImagineOnline()


# ---------------------------------------------------------------- verificarea (fereastra singura, standby)

def descrie_oferta(o):
	"""Oferta intr-un rand scurt de jurnal: felul, versiunea si data, ce are acum, treapta, puntea (meniurile peste baza)."""
	if not o:
		return "fara oferta"
	rand = "%s %s (%s), acum %s (%s)" % (o.get("fel") or "?", o.get("versiune") or "?", o.get("data") or "-",
		o.get("acum") or "?", o.get("data_acum") or "-")
	if o.get("treapta"):
		rand += ", treapta"
	if o.get("punte"):
		rand += ", punte" + (": meniurile %s peste baza %s" % (o["meniu"], o.get("acum")) if o.get("meniu") else "")
	return rand


def jurnal_fereastra(o, ce):
	"""IMN0512A: un rand in hds-imagine-online.log pentru fereastra (pusa in coada, deschisa, raspunsul omului). Nu arunca."""
	try:
		_jurnal("fereastra: %s: %s" % (ce, descrie_oferta(o)))
	except Exception:
		pass


def _dateFereastraFeed(rad):
	"""Configurarea si inventarul opkg, citite numai de lucratorul ferestrei."""
	A = _modul('HdsActualizari')
	canal, _surse, baza = A.canalul(rad)
	img = A.imaginea(rad)
	credentiale = A.citeste_netrc(rad) if canal == 'proba' else None
	adresa = A.adresa_stare(canal, baza or img['baza']) if canal in ('proba', 'public') else None
	return dict(canal=canal, baza=baza, imagine=img, credentiale=credentiale, adresa=adresa)


class Verificare(object):
	"""La 5 minute dupa pornire si apoi o data pe zi: lista semnata (si, pe imaginile cu feedul lor, starea feedului). O
	versiune noua da fereastra pe ecranul obisnuit; „Nu acum” tine minte versiunea intre porniri.
	In standby porneste singura, daca setarea o lasa si conditiile sunt bune. Nu arata nimic cat merge alta
	lucrare."""

	def __init__(self, session, io=None, cu_feed=True):
		from enigma import eTimer
		self.session = session
		self.io = io or imagine_online
		self.io.session = session
		self.cu_feed = cu_feed
		self.aratata = None
		self.oferta_feed = None
		self._feed = None
		self.ceas = eTimer()
		self.ceas_standby = eTimer()
		self.ceas_pornire = eTimer()
		try:
			self._l1 = self.ceas.timeout.connect(self.verifica)
			self._l2 = self.ceas_standby.timeout.connect(self._dupa_standby)
			self._l3 = self.ceas_pornire.timeout.connect(self._dupa_pornire)
		except AttributeError:
			self.ceas.callback.append(self.verifica)
			self.ceas_standby.callback.append(self._dupa_standby)
			self.ceas_pornire.callback.append(self._dupa_pornire)

	def porneste(self, intarziere=PRIMA_VERIFICARE):
		"""O singura data, de la pornire. Stickul se cauta dupa ce s-a montat."""
		self.programeaza(intarziere)
		self.ceas_pornire.start(ASTEPTARE_STICK_MS, True)
		try:
			from Components.config import config
			config.misc.standbyCounter.addNotifier(self._la_standby, initial_call=False)
		except Exception as e:
			_jurnal("standby: %s" % e)

	def programeaza(self, intarziere):
		self.ceas.stop()
		self.ceas.startLongTimer(int(intarziere))

	def _dupa_pornire(self):
		if getattr(self, "_dupaPornireInCurs", False) or getattr(self, "_dupaPornireOprit", False):
			return
		try:
			from twisted.internet import reactor
		except ImportError:
			return dupa_pornire()
		self._dupaPornireInCurs = True

		def lucru():
			rezultat = None
			try:
				rezultat = _pregateste_dupa_pornire()
			except Exception as e:
				_jurnal("dupa pornire: %s" % type(e).__name__)
			reactor.callFromThread(gata, rezultat)

		def gata(rezultat):
			self._dupaPornireInCurs = False
			if rezultat is not None and not getattr(self, "_dupaPornireOprit", False):
				try:
					_publica_dupa_pornire(rezultat)
				except Exception as e:
					_jurnal("dupa pornire: %s" % type(e).__name__)

		try:
			if not getattr(self, "_dupaPornireLegat", False):
				reactor.addSystemEventTrigger("before", "shutdown", lambda: setattr(self, "_dupaPornireOprit", True))
				self._dupaPornireLegat = True
			reactor.callInThread(lucru)
		except Exception as e:
			self._dupaPornireInCurs = False
			_jurnal("verificarea dupa pornire pe fir: %s" % type(e).__name__)

	def _zilnic(self):
		try:
			return _modul("HdsActualizari").zilnic_pornit()
		except Exception:
			return True

	def verifica(self):
		self.ceas.stop()
		if not self._zilnic():
			return self.programeaza(ZI)
		if not self.io.cauta(self._dupa_lista):
			self.programeaza(REINCERCARE)

	def _dupa_lista(self):
		if not self.cu_feed:
			return self._listaPregatita()
		fabrica = self.io.fabrica_lucrare
		if fabrica is not None:
			self._citireDateFeed = fabrica(lambda: _dateFereastraFeed(_rad()), self._dateFeedCitite)
			return
		if getattr(self, '_citireDateFeed', None) is None:
			from Components.HdsDateFundal import Citire
			self._citireDateFeed = Citire(_dateFereastraFeed, self._dateFeedCitite)
		self._citireDateFeed.cere(_rad())

	def _dateFeedCitite(self, date, eroare):
		if getattr(self, '_dupaPornireOprit', False):
			return
		if eroare is not None:
			_jurnal('datele feedului: %s' % eroare)
			self.programeaza(REINCERCARE)
			return
		self._dateFeed = date
		self._listaPregatita()

	def _listaPregatita(self):
		self._treapta_ascunsa = False
		if self.io.rezultat == OFERTA and self.cu_feed and treapta_fara_meniu(self.io.oferta):
			# MIG0312A: treapta nu se poate pune din meniu aici: fereastra singura arata versiunea din feed, ca inainte
			_jurnal("fereastra: treapta %s nu se pune din meniu pe acest receptor; arat feedul" % self.io.oferta.get("versiune"))
			self._treapta_ascunsa = True
			self.oferta_feed = None
			return self._citeste_feedul()
		if self.io.rezultat == OFERTA:
			self.oferta_feed = None
			if self.cu_feed and (self.io.oferta or {}).get("fel") == "imagine" and not self._versiune_stiuta():
				# pe o imagine cu feed versiunea vine din status-ul opkg: fara ea (o instalare neterminata, un status
				# stricat) "acum" ar fi baza, iar fereastra ar propune singura imaginea de la zero (09.11.2026, darog69)
				_jurnal("fereastra: versiunea de acum nu se stie din status-ul opkg; imaginea completa nu se propune singura")
				return self.programeaza(ZI)
			if self.cu_feed and (self.io.oferta or {}).get("fel") == "imagine" and self.io.feed_la_zi and \
					_baza(self.io.oferta.get("versiune")) and _baza(self.io.oferta.get("versiune")) == _baza(self._baza_acum()):
				# imaginea completa pe aceeasi baza (0.7.x peste 0.7.y), dar feedul bazei spune ca nu e nimic nou: un feed
				# ramas in urma (cache) sau o publicare numai ca imagine. Fereastra singura nu propune instalarea de la zero
				# (09.11.2026, darog69, a doua ipoteza: feed vechi din cache dupa prima actualizare); din meniu ramane.
				# Pretul: o versiune publicata numai ca imagine, pe aceeasi baza, nu mai apare singura.
				_jurnal("fereastra: imaginea %s e pe aceeasi baza, iar feedul nu are nimic nou; nu o propun singura"
					% self.io.oferta.get("versiune"))
				return self.programeaza(ZI)
			self._hotaraste()
			return self.programeaza(ZI)
		if not self.cu_feed:
			return self.programeaza(ZI if self.io.rezultat == LA_ZI else REINCERCARE)
		self._citeste_feedul()

	def _baza_acum(self):
		try:
			if getattr(self, '_dateFeed', None) is not None:
				return self._dateFeed['imagine'].get('baza') or ''
			return _modul("HdsActualizari").imaginea(_rad()).get("baza") or ""
		except Exception:
			return ""

	def _versiune_stiuta(self):
		try:
			if getattr(self, '_dateFeed', None) is not None:
				return bool(self._dateFeed['imagine'].get('versiune'))
			return bool(_modul("HdsActualizari").imaginea(_rad()).get("versiune"))
		except Exception:
			return False

	def _citeste_feedul(self):
		"""Feedul imaginii: o versiune noua (si cand vin numai pachete) are aceeasi fereastra; Da = actualizarea obisnuita."""
		A = _modul("HdsActualizari")
		rad = _rad()
		date = getattr(self, '_dateFeed', None)
		if date is None:
			return self._dupa_lista()
		canal, baza, img = date['canal'], date['baza'], date['imagine']
		if canal not in ("proba", "public") or not img.get("versiune"):
			return self.programeaza(ZI)
		credentiale, adresa = date['credentiale'], date['adresa']

		def gata(rez, eroare):
			stare, cod = rez if rez and not eroare else ({}, A.EROARE)
			self._feed = None
			o = None if cod else oferta_din_feed(stare, img, canal, rad, baza)
			if o:
				self.oferta_feed = o
				self._hotaraste()
			self.programeaza(ZI)
		fabrica = self.io.fabrica_lucrare or _paza().LucrareFundal
		self._feed = fabrica(lambda: A.descarca_stare(adresa, credentiale), gata)

	def oferta(self):
		if self.io.rezultat == OFERTA and self.io.oferta and not getattr(self, "_treapta_ascunsa", False):
			return self.io.oferta
		return self.oferta_feed

	def _hotaraste(self):
		o = self.oferta()
		if not o or self.io.ocupat():
			return
		if in_standby():
			return self._incearca_standby(o)
		if oferta_amanata(o):
			return
		# 0.8.0 (AUT1): cu Actualizari automate pornite o versiune din feed nu mai intreaba treaz: se instaleaza singura in
		# standby sau noaptea (HdsActualizari.VerificareZilnica); fereastra pentru o imagine noua ramane
		if o["fel"] == "feed" and getattr(_modul("HdsActualizari"), "fereastra_feed_ascunsa", lambda: False)():
			return
		cheie = (o["fel"], o["versiune"])
		if self.aratata != cheie:
			self.aratata = cheie
			# IMN0512A: un rand cand fereastra intra in coada (se deschide cand ecranul principal e in fata, deci poate
			# aparea mult mai tarziu, de pilda la iesirea dintr-un meniu); fara el nu se stia de unde a venit
			jurnal_fereastra(o, "pusa in coada (se deschide pe ecranul principal)")
			self._arata(o)

	def _arata(self, o):
		"""Pe ecranul obisnuit: notificarea o deschide cand ecranul principal e in fata."""
		try:
			from Tools import Notifications
			Notifications.AddNotification(ecranul(), o)
		except Exception as e:
			_jurnal("fereastra: %s" % e)

	def _la_standby(self, _element=None):
		"""La intrarea in standby: dupa doua minute se incearca singur; la iesire, fereastra."""
		self.ceas_standby.stop()
		self.ceas_standby.start(120000, True)
		try:
			from Screens import Standby
			if Standby.inStandby is not None and self._la_trezire not in Standby.inStandby.onClose:
				Standby.inStandby.onClose.append(self._la_trezire)
		except Exception as e:
			_jurnal("standby: %s" % e)

	def _dupa_standby(self):
		self._hotaraste()

	def _la_trezire(self):
		self.ceas_standby.stop()
		self.ceas_standby.start(60000, True)

	def _incearca_standby(self, o):
		"""Numai cu setarea pornita, cu stick cu loc (pentru imagine), fara inregistrare acum sau in ora urmatoare."""
		if not standby_voie(o["fel"]):
			return
		if inregistrare_in_fereastra(self.session, FEREASTRA_STANDBY_S):
			return
		if o["fel"] == "imagine":
			if o.get("treapta") and (o.get("punte") or not versiunea_acum_sigur() or
					compara(versiunea_acum_sigur(), o["versiune"]) >= 0):
				# MIG0312A: treapta de pe o punte (enigma2 arata deja versiunea oferita peste o baza veche) se pune numai la
				# „Da”, nu singura in standby, pe toate puntile deodata; o baza noua obisnuita (enigma2 mai vechi decat
				# imaginea) ramane ca inainte, dupa setarea „Actualizare singură în standby”
				return _jurnal("in standby nu pun singur treapta de pe punte %s" % o.get("versiune"))
			# MIG0312A: din standby numai cu stick; fara stick (locul intern) scrierea porneste numai la „Da”
			self.io.porneste(din_standby=True)
		elif getattr(_modul("HdsActualizari"), "automat_pornit", lambda: True)():
			# 0.8.0 (AUT1): pachetele din feed se pun singure numai cu Actualizari automate pornite
			self._feed_in_standby()

	def _feed_in_standby(self):
		try:
			with open(os.path.join(_rad(), STANDBY_DUPA_REPORNIRE.lstrip("/")), "w") as f:
				f.write("1\n")
		except (IOError, OSError):
			pass
		if not porneste_feed(self.session):
			_sterge(os.path.join(_rad(), STANDBY_DUPA_REPORNIRE.lstrip("/")))


def porneste_feed(session):
	"""„Da” la o versiune din feed: actualizarea obisnuita (cauta, instaleaza, reporneste interfata), fara stick."""
	A = _modul("HdsActualizari")
	if A.actualizari.ocupat():
		return False
	try:
		from Plugins.Extensions.HdsWebControl.actualizari_web import reporneste_rapid
	except ImportError:
		return False
	return bool(A.actualizari.actualizeazaRapid(reporneste_rapid(lambda: session)))


def ecranul():
	if ECRAN is not None:
		return ECRAN
	from Screens.HdsImagineOnline import HdsImagineOnline
	return HdsImagineOnline


_verificare = []


def dupa_pornire():
	"""Ce a ramas de la o scriere facuta de aici (pe stick) si intoarcerea in standby dupa o actualizare pornita de acolo."""
	return _publica_dupa_pornire(_pregateste_dupa_pornire())


def _pregateste_dupa_pornire():
	"""Citirile, verificarile si cererile pe disc, fara notificari sau ceasuri."""
	pune_standby = False
	r = None
	fel = ""
	asteapta = False
	cale = os.path.join(_rad(), STANDBY_DUPA_REPORNIRE.lstrip("/"))
	if os.path.exists(cale):
		_sterge(cale)
		pune_standby = True
	for punct, _liber in _intern_cu_scriere() + _stickuri_sigur():
		r = verifica_dupa_scriere(punct)
		if r is None:
			continue
		pune_standby = pune_standby or r["din_standby"]
		if r["bun"] and r.get("copie"):
			fel, _cale_copie = restaurare_ramasa(r["copie"])
			if fel:
				# setarile intai: fara standby pana nu revin; repornirea (ceruta) sau cautarea stickului (lipsa) o face
				# _AsteptareCopie
				pune_standby = False
		break
	else:
		# o copie asteptata de la o pornire de dinainte (stickul inca nebagat)
		if copie_asteptata() is not None:
			asteapta = True
	# MIG0312A: dupa verificare locul intern nu ramane montat (afara de o lucrare care il foloseste chiar acum); o copie ceruta
	# de acolo o monteaza iar HdsCopieSetari.pornire
	if not (imagine_online.ocupat() and e_intern(imagine_online._punct)):
		demonteaza_intern()
		# semnul scrierii fara stick se sterge numai dupa verificare (o cadere a interfetei inainte o lasa pentru data viitoare)
		_semn_fara_stick(False)
	return pune_standby, r, fel, asteapta


def text_nescris(r):
	"""Mesajul de dupa o scriere cazuta: pe o punte (baza ramasa alta decat versiunea pachetelor) spune si ce arata meniurile,
	ca sa nu contrazica Despre; altfel textul de pana acum."""
	ramas, acum = r.get("ramas") or "", r.get("acum") or ""
	if ramas and acum and ramas != acum:
		return _t(T_NESCRIS_PUNTE) % {"baza": ramas, "meniu": acum}
	return _t(T_NESCRIS) % (ramas or acum or "?")


def _publica_dupa_pornire(rezultat):
	pune_standby, r, fel, asteapta = rezultat
	if r is not None and not r["bun"]:
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(text_nescris(r), MessageBox.TYPE_INFO, 30, "HdsImagineOnline")
		except Exception as e:
			_jurnal("mesajul: %s" % e)
	if fel:
		_arata_restaurarea(fel)
		_asteapta_copia(repornesc=fel == "ceruta")
	elif asteapta:
		_asteapta_copia()
	if pune_standby:
		try:
			from Tools import Notifications
			from Screens.Standby import Standby
			if not in_standby():
				Notifications.AddNotification(Standby)
		except Exception as e:
			_jurnal("inapoi in standby: %s" % e)


def _arata_restaurarea(fel):
	""""ceruta": un mesaj scurt; repornirea o da apoi _AsteptareCopie, cand receptorul e liber (enigma2.sh pune copia la loc
	inainte de interfata). "lipsa": un mesaj care cere stickul; copia se cauta singura cand apare."""
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		# textul se alege inainte de _t: in argumentul lui _t, xgettext ar lua cheia "ceruta" drept text de tradus
		text = T_COPIE_CERUTA if fel == "ceruta" else T_COPIE_LIPSA
		Notifications.AddPopup(_t(text), MessageBox.TYPE_INFO, 10 if fel == "ceruta" else 30, "HdsImagineOnlineCopie")
	except Exception as e:
		_jurnal("mesajul restaurarii: %s" % e)


def _stickuri_sigur():
	try:
		return stickuri()
	except Exception as e:
		_jurnal("stickurile: %s" % e)
		return []


FIS_SEMN_FARA_STICK = "home/root/hds-restaurare/scriere-fara-stick"


def _semn_fara_stick(pune):
	"""Semnul din radacina de acum: o scriere fara stick a pornit de aici. Daca scrierea reuseste, radacina noua nu-l are
	(prima pornire monteaza oricum locul, HdsCopieSetari.pornire); daca scrierea cade, el spune sa se verifice locul."""
	cale = os.path.join(_rad(), FIS_SEMN_FARA_STICK)
	try:
		if pune:
			os.makedirs(os.path.dirname(cale), exist_ok=True)
			with open(cale, "w") as f:
				f.write("%d\n" % int(time.time()))
				f.flush()
				os.fsync(f.fileno())
		else:
			_sterge(cale)
	except (IOError, OSError) as e:
		_jurnal("semnul scrierii fara stick: %s" % e)


def _intern_cu_scriere():
	"""[(punctul locului intern, None)] cand acolo e un scriere.json de verificat (scrierea fara stick, MIG0312A); locul
	ramane montat pana dupa verificare (_pregateste_dupa_pornire il demonteaza). Altfel [] si locul nu ramane montat."""
	try:
		if not loc_intern() or (imagine_online.ocupat() and e_intern(imagine_online._punct)):
			return []
		semn = os.path.exists(os.path.join(_rad(), FIS_SEMN_FARA_STICK))
		montat = punct_intern() in [posixpath.normpath(p) for _d, p, _t in _mediu().citesteMontari(_montari())]
		if not semn and not montat:
			# nicio scriere fara stick pornita de aici si locul nemontat de prima pornire: nimic de verificat
			return []
		punct, motiv = monteaza_intern()
		if not punct:
			_jurnal("locul intern dupa pornire: %s" % motiv)
			return []
		if os.path.isfile(os.path.join(dosar_imagine(punct), FIS_SCRIERE)):
			return [(punct, None)]
		demonteaza_intern()
	except Exception as e:
		_jurnal("locul intern dupa pornire: %s" % e)
	return []


def porneste(session, cu_feed=True):
	"""Din mytest.py (sau din pluginul-punte), dupa ce s-a facut sesiunea. Pornirea nu depinde de el."""
	global CU_FEED
	config_imagine()
	imagine_online.session = session
	if cu_feed:
		CU_FEED = True
		_modul("HdsActualizari").FEREASTRA_ACTIVA = True
	if not _verificare:
		v = Verificare(session, cu_feed=cu_feed)
		_verificare.append(v)
		v.porneste()
