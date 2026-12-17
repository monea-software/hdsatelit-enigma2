# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPluginExtern.py: o eroare intr-un plugin extern nu mai reporneste interfata; omul vede cauza pe ecran, iar echipa
# primeste raportul erorii (din 0.7.0).
#
# lib/python/python.cpp (ePython::call) cheama trateaza(tip, valoare, stiva, apel, jurnal) cand o functie Python chemata
# din C++ (un ceas, o tasta, iesirea unui program pornit cu eConsoleAppContainer) se termina cu o exceptie; apel e randul
# "(PyObject_CallObject(...) failed)" pe care C++ il scrie in jurnal, jurnal sfarsitul jurnalului de dinaintea erorii
# (inelul de 16 KiB al lui main/bsod.cpp). Daca stiva trece printr-un plugin care nu a venit cu imaginea (un dosar
# Plugins/Extensions/<Nume>/ sau Plugins/SystemPlugins/<Nume>/ care nu e in PLUGINURI_IMAGINE), trateaza() intoarce
# numele lui: C++ tipareste stiva in jurnal ca pana acum si merge mai departe, fara ecranul de cadere si fara repornire.
# Exceptia iesita dintr-o mutare a cursorului unei liste (metoda selectionChanged chemata din C++, 0.7.8) primeste
# NUME_SELECTIE: tot fara repornire, dar fara raport si fara mesaj (sectiunea "mutarea cursorului unei liste").
# Altfel intoarce None si totul ramane ca inainte (bsodFatal). Nu arunca.
#
# Pluginurile imaginii: o lista fixa (PLUGINURI_IMAGINE), cu dosarele din lib/python/Plugins ale sursei si pluginul
# pachetului skinului; proba test_eroare_plugin_extern_070.py o tine la zi cu dosarele din sursa. Orice alt dosar de
# plugin e extern, si cele din feedul nostru de pluginuri externe. Pluginul ales: cadrul extern cel mai adanc din stiva
# (cel mai aproape de locul erorii); calea se cauta oriunde in numele fisierului (un .pyc are calea masinii pe care a
# fost compilat).
#
# Raportul (specificatia comuna cu serverul): antetul
# cheie=valoare in ordinea ANTET_CHEI, un rand gol, apoi sectiunile [stiva], [jurnal], [fisiere], [pluginuri_externe],
# [surse_opkg], [jurnal_cadere]. Trimis anonim (fara inscriere, fara acordul de beta tester) pe ruta raport-plugin, cu
# acelasi client ca Components/HdsBetaTester.py (urllib). Raspunsul {"ok", "cod", "vreau_fisierele"}; cu
# vreau_fisierele, pachetul cu fisierele pluginului (tar.gz, filtrat: PachetFisiere) pe ruta raport-plugin-fisiere.
# Un raport netrimis (fara internet, 5xx, 404, 408, 429) sta in DOSAR_COADA si se reincearca la 15 minute, de cel mult
# 20 de ori; un alt 4xx il sterge.
#
# Cat se face, intr-o sesiune a interfetei, pentru un plugin:
#   - la fiecare eroare: decizia (numele), randul in jurnal si, daca ecranul curent a cazut cand pornea, inchiderea lui;
#   - o semnatura noua (pluginul, tipul exceptiei, ultimul cadru din plugin, mesajul fara cifre si cai): jurnalul de
#     cadere (enigma2_crash_<ora>.log, formatul text al ecranelor cazute din mytest.py, cu antetul ANTET si randul
#     "Plugin extern: <Nume>") si raportul;
#   - prima eroare a pluginului: mesajul mic pe ecran (Screens/HdsAnuntRetea): titlul, cauza (CAUZE), "Receptorul merge
#     mai departe." si fraza echipei, dupa raspunsul serverului sau dupa cel mult ASTEPTARE_RASPUNS_S secunde;
#   - peste ERORI_PE_MINUT erori ale pluginului intr-un minut: numai un rand in jurnal.
#
# Ecranul deschis pe jumatate: Session.open (mytest.py) prinde deja eroarea din __init__ si din skin. O eroare dupa ce
# ecranul a devenit cel curent (onExecBegin, onShown, show) iese din Session.open, care pune semnul hdsDeschidereEsuata;
# cu el tastele nu mai ajung nicaieri. Dupa o eroare de plugin extern ecranul acela se inchide (session.close), iar omul
# ramane in ecranul de dinainte. Ce a schimbat pluginul inainte de eroare nu se desface.
#
# FIRUL: trateaza() ruleaza pe firul enigma2, in mijlocul unui apel din C++: numai decizia si compunerea ieftina (stiva,
# cauza, semnatura, antetul stiut). Jurnalul de cadere, id-ul, versiunile, opkg, lista fisierelor cu sha256, trimiterea,
# pachetul si coada merg pe un fir (Lucru, LucruCoada); nicio cerere HTTP pe firul enigma2. Inchiderea ecranului si
# mesajul vin dintr-un eTimer. Modulul nu importa nimic din enigma2 la incarcare (probele de pe PC); RADACINA pune un
# dosar in fata cailor de sistem, numai la probe.
#
# PluginComponent cheama raporteazaIncarcare pentru orice plugin care nu se incarca,
# inclusiv cele ale imaginii. Acelasi raport, cu cauza incarcare, fara mesaj nou
# si fara inchiderea vreunui ecran. Numele vine din lista, nu se ghiceste din stiva.

import atexit
import errno
import gzip
import hashlib
import io
import json
import os
import platform
import re
import stat
import sys
import tarfile
import tempfile
import threading
import time
import traceback

from Tools.HardwareInfo import getModelName
from Tools.HdsFirFundal import FirFundal

RADACINA = ""
SERVER = "https://stb.hdsatelit.com/api/testeri/"
RUTA_RAPORT = "raport-plugin"
RUTA_FISIERE = "raport-plugin-fisiere"
DOSAR_JURNALE = "/home/root/logs"
DOSAR_REZERVA = "/tmp"
DOSAR_COADA = "/home/root/logs/rapoarte-pluginuri"
FISIER_ID = "/etc/enigma2/hds-raport-plugin.id"
PREFIX_PLUGINURI = "/usr/lib/enigma2/python/Plugins/"
# temele externe (Components/HdsTemaExterna.py) folosesc acelasi canal: cale = Teme/<dosarul temei>
FEL_TEME = "Teme"
PREFIX_TEME = "/usr/share/enigma2/"
OPKG_STATUS = "/var/lib/opkg/status"
OPKG_INFO = "/var/lib/opkg/info"
OPKG_LISTE = "/var/lib/opkg/lists"
OPKG_CONF = "/etc/opkg"
IMAGE_VERSION = "/etc/image-version"
ENIGMA_INFO = "/usr/lib/enigma.info"

# acelasi inceput ca la ecranele cazute din mytest.py ("HD Satelit: raport de eroare, ecran protejat"), ca uneltele care
# citesc jurnalele sa-l stie; Components/HdsBetaTester.py si Components/HdsModSigur.py il deosebesc dupa el
ANTET = "HD Satelit: raport de eroare, plugin extern"

DURATA_MESAJ_MS = 15000
ASTEPTARE_RASPUNS_S = 8
PAS_CEAS_MS = 250
ERORI_PE_MINUT = 5
JURNAL_RANDURI = 300
MESAJ_MAX = 300
# un rand al stivei (randul sursei, sublinierea ^~~~ de sub el) mai lung de atat se taie: pluginurile cu codul ascuns
# intr-un singur rand (exec pe zeci de KB de base64) faceau din fiecare raport si jurnal de cadere ~65 KB
RAND_STIVA_MAX = 500
CORP_MAX = 1024 * 1024
FISIER_MAX = 5 * 1024 * 1024
FARA_EXTENSIE_MAX = 256 * 1024
PACHET_MAX = 20 * 1024 * 1024
FISIERE_MAX = 2048
INTRARI_MAX = 8192
COADA_MAX = 10
COADA_OCTETI = 5 * 1024 * 1024
COADA_INCERCARI = 20
COADA_PAS_MS = 15 * 60 * 1000
TIMP_CERERE_S = 30

ANTET_CHEI = ("format", "cheie", "receptor_anonim", "model", "imagine", "build", "enigma2", "python", "ora",
	"functionare_s", "plugin", "cale", "pachet", "pachet_versiune", "pachet_sursa", "plugin_versiune",
	"amprenta_fisiere", "semnatura", "cauza", "exceptie", "mesaj", "erori_sesiune")
SECTIUNI = ("stiva", "jurnal", "fisiere", "pluginuri_externe", "surse_opkg", "jurnal_cadere")
# numai cand au ceva, dupa SECTIUNI (MI9: fisierele insotitoare ale unor pluginuri, INSOTITOARE)
SECTIUNI_OPTIONALE = ("insotitoare",)

# dosarele Plugins/<fel>/<nume> ale imaginii: lib/python/Plugins din sursa si pachetul hdsatelit-skin (HdsSkinSetari)
PLUGINURI_IMAGINE = frozenset((
	"Extensions/HdsCutListEditor",
	"Extensions/HdsImportSetari",
	"Extensions/HdsNavigator",
	"Extensions/HdsSkinSetari",
	"Extensions/HdsWebControl",
	"Extensions/MediaPlayer",
	"Extensions/MediaScanner",
	"Extensions/PicturePlayer",
	"SystemPlugins/DiseqcTester",
	"SystemPlugins/HdsDvbI",
	"SystemPlugins/Hotplug",
	"SystemPlugins/Satfinder",
	"SystemPlugins/SkinSelector",
	"SystemPlugins/Videomode",
))
FELURI = ("Extensions", "SystemPlugins")

# cauzele (specificatia, sectiunea 4), in ordinea in care se incearca; nicio cauza inventata: altfel "interna"
CAUZE = ("octeti-text", "python2", "modul-lipsa", "tema", "internet", "fisier", "interna")
# La incarcare, motivul pentru om exista deja in lista de pluginuri.
CAUZA_INCARCARE = "incarcare"
_OCTETI_TEXT = re.compile(r"can't concat (?:str|bytes) to (?:bytes|str)|can only concatenate str \(not \"bytes\"\) to str"
	r"|'str' object has no attribute 'decode'|'bytes' object has no attribute 'encode'|a bytes-like object is required"
	r"|cannot use a (?:string|bytes) pattern on a (?:bytes|string)-like object")
# NB2 (0.7.6, raportul 266302): si file, cmp, coerce, apply, buffer, intern, reduce (aceleasi nume ca la traducator,
# Components/HdsPython2Traducere._NUME_PY2); NeoBoot v10 `open = file` iesea "interna"
_PYTHON2_NUME = re.compile(r"name '(?:unicode|basestring|xrange|raw_input|long|unichr|execfile|reload|file|cmp|coerce|apply|"
	r"buffer|intern|reduce)' is not defined")
_INTERNET = frozenset(("URLError", "HTTPError", "timeout", "TimeoutError", "ConnectionError", "gaierror", "SSLError"))
_FISIER = frozenset(("FileNotFoundError", "PermissionError", "IsADirectoryError"))

_CADRU = re.compile(r"/Plugins/(Extensions|SystemPlugins)/([^/]+)/")

# pachetul de fisiere (specificatia, sectiunea 5)
EXTENSII = frozenset((".py", ".pyc", ".pyo", ".so", ".xml", ".json", ".png", ".jpg", ".jpeg", ".svg", ".gif", ".po",
	".mo", ".txt", ".md", ".sh", ".conf", ".ini", ".cfg", ".html", ".css", ".js", ".ttf"))
# Imaginile si fonturile unei teme nu consuma bugetul pentru XML si codul diagnosticului.
EXTENSII_VIZUALE_TEMA = frozenset((".png", ".jpg", ".jpeg", ".svg", ".gif", ".ttf"))
# un rand cu o parola, un jeton sau o cheie cu valoare; cheia poate fi intre ghilimele (JSON)
_SECRET_RAND = re.compile(r"(?i)(?:pass|passwd|password|pwd|token|secret|apikey|api_key)[\"']?\s*[=:](.*)")

# MI9 (0.7.6, TODO NB2 15.11 11:27): fisierele din afara dosarului pluginului care spun de ce a cazut, puse in raport ca
# sectiunea [insotitoare] (in textul raportului: serverul primeste in pachetul de fisiere numai fisiere de sub dosarul
# pluginului, fara .log). NeoBoot: scriptul schimbarii de imagine (switch_image.py, in Extensions/NeoBootAurora sau pe
# discul imaginilor, /media/<loc>/.neoboot-aurora) si jurnalul lui (/tmp/neoboot-aurora-sync.log; jurnalul 2130, raportul
# 497094: schimbarea de imagine iese cu eroare pe Vu+ Solo 4K, iar scriptul si jurnalul nu veneau in raport).
# Cheia: pluginul (Extensions/<nume>); valorile: cai sau tipare glob. Un fisier .log se ia numai de la coada.
INSOTITOARE = {
	"Extensions/NeoBoot": (
		PREFIX_PLUGINURI + "Extensions/NeoBootAurora/switch_image.py",
		"/media/*/.neoboot-aurora/switch_image.py",
		"/tmp/neoboot-aurora-sync.log",
	),
}
INSOTITOR_MAX = 64 * 1024          # un script: cel mult atat, de la inceput
JURNAL_INSOTITOR_MAX = 20 * 1024   # un jurnal: ultimii atatia octeti
INSOTITOARE_MAX = 4                # fisiere pe raport (pot fi mai multe discuri cu .neoboot-aurora)

# masca datelor omului (ca tools/hds-raport.sh.in): adresele web intregi, IPv4 a.b.x.x, MAC cu producatorul, e-mail
_URL = re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]*://[^\s\"'<>]+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_MAC = re.compile(r"(?<![0-9A-Fa-f:])([0-9A-Fa-f]{2})[:-]([0-9A-Fa-f]{2})[:-]([0-9A-Fa-f]{2})(?:[:-][0-9A-Fa-f]{2}){3}"
	r"(?![0-9A-Fa-f:])")
_IP4 = re.compile(r"(?<![0-9.])([0-9]{1,3})\.([0-9]{1,3})\.[0-9]{1,3}\.[0-9]{1,3}(?![0-9.])")
_IP6 = re.compile(r"(?<![0-9A-Za-z:])(?:[0-9A-Fa-f]{1,4}:){5,7}[0-9A-Fa-f]{1,4}(?![0-9A-Za-z:])")
_PAROLA_IN_ADRESA = re.compile(r"(://)[^/@\s]*@")

_lacat = threading.Lock()
_pluginuri = {}             # nume -> {"ore": [], "erori": 0, "semnaturi": set(), "aratat": False}
_asteptari = []             # mesajele care asteapta raspunsul serverului si firele care mai lucreaza
_deInchis = [False]
_ceas = [None]
# TRD6 (MI9): mesajele "l-a tradus" / "nu a putut traduce" dupa traducerea ceruta de o cadere python2 (anuntaTraducere)
_anunturiTraducere = []
_ceasCoada = [None]
_firCoada = [None]
_opkg = {}                  # ce s-a citit o data din opkg (pe fir): "status", "dosare"
_PORNIRE_MODUL = time.monotonic()


def _jurnal(text):
	print("[HdsPluginExtern] %s" % text)


def _r(cale):
	return RADACINA + cale if RADACINA else cale


# ------------------------------------------------------------------ programul imaginii schimbat sub interfata
# 0.7.7 (UPD, asistenta 683170, pachetul de testeri 2445, TODO 16.11 00:10): un opkg care a schimbat enigma2-hdsatelit
# cat interfata ruleaza (o extensie care il trage, asistenta, linia de comanda, reinstalarea dupa copia setarilor) lasa
# pe disc alt program decat cel pornit. Pluginurile C++ si modulele Python noi, incarcate atunci in procesul vechi, cad
# (ImportError "undefined symbol: _ZN7eThread4killEv", ServiceApp r11 facut pe 0.7.6 in enigma2 0.7.5): eroarea vine din
# amestec, nu din plugin, deci nu pleaca raportul de plugin extern, iar Extensii nu mai recitesc pluginurile si
# repornesc interfata (Components/HdsExtensiiLucru.reincarcaPluginuri).
EXECUTABIL_PORNIT = "/proc/self/exe"
_STERS = " (deleted)"


def imagineSchimbataPeDisc(exe=None, citesteLegatura=None, stare=None):
	"""True cand programul enigma2 de pe disc nu mai e cel care ruleaza in acest proces. Se ia din proces, nu din
	versiunea scrisa pe disc: opkg dezarhiveaza cu unlink, deci programul nou are alt inod, iar /proc/self/exe duce tot la
	cel pornit (cu " (deleted)" cand calea lui nu mai e a lui). Numai in procesul enigma2; in orice alt proces (probele de
	pe PC) si la orice eroare de citire: False. Nu arunca."""
	exe = exe or EXECUTABIL_PORNIT
	citesteLegatura = citesteLegatura or os.readlink
	stare = stare or os.stat
	try:
		cale = citesteLegatura(exe)
	except (OSError, ValueError, NotImplementedError):
		return False
	sters = cale.endswith(_STERS)
	if sters:
		cale = cale[:-len(_STERS)]
	if os.path.basename(cale) != "enigma2":
		return False
	if sters:
		return True
	try:
		pornit, pe_disc = stare(exe), stare(cale)
	except OSError:
		return True       # programul nu mai e la calea lui
	return (pornit.st_dev, pornit.st_ino) != (pe_disc.st_dev, pe_disc.st_ino)


# ------------------------------------------------------------------ decizia

def pluginDinCale(cale):
	"""(fel, nume) al pluginului extern din calea unui fisier, sau None (al imaginii sau nu e intr-un dosar de plugin)."""
	m = None
	for m in _CADRU.finditer((cale or "").replace("\\", "/")):
		pass
	if m is None or "%s/%s" % (m.group(1), m.group(2)) in PLUGINURI_IMAGINE:
		return None
	return m.group(1), m.group(2)


def cadre(stiva):
	"""(fisier, rand) pentru fiecare cadru al stivei, de la apelul din C++ la locul erorii."""
	rez = []
	while stiva is not None:
		rez.append((stiva.tb_frame.f_code.co_filename, stiva.tb_lineno))
		stiva = stiva.tb_next
	return rez


def pluginDinStiva(stiva):
	"""Numele pluginului extern al cadrului extern cel mai adanc din stiva, sau None."""
	p = _pluginSiCadru(stiva)
	return p[1] if p else None


def _pluginSiCadru(stiva):
	"""(fel, nume, fisierul relativ la Plugins/, randul) pentru cadrul extern cel mai adanc, sau None."""
	gasit = None
	while stiva is not None:
		cale, rand = stiva.tb_frame.f_code.co_filename, stiva.tb_lineno
		p = pluginDinCale(cale)
		# "<string>": cod rulat cu exec. Un nume fara dosar ("main.py"): un plugin compilat cu Cython (module .so, de
		# pilda NovalerStore: main.py:416, execute.py:246 pe Novaler 4K PRO, 04-05.12.2026); cadrul facut de Cython pentru
		# stiva are numele sursei de pe calculatorul autorului, dar variabilele globale sunt ale modulului, cu __file__ (calea
		# .so) si __name__. Inainte nu se recunostea pluginul, deci eroarea lui repornea interfata.
		if p is None and (cale == "<string>" or "/" not in cale.replace("\\", "/")):
			date = stiva.tb_frame.f_globals
			fisier, modul = date.get("__file__"), date.get("__name__")
			identitate = pluginDinCale(fisier) if isinstance(fisier, str) else None
			if identitate is not None and isinstance(modul, str):
				prefix = "Plugins.%s.%s" % identitate
				if modul == prefix or modul.startswith(prefix + "."):
					cale, p = fisier, identitate
		if p is not None:
			cale = cale.replace("\\", "/")
			gasit = (p[0], p[1], cale[cale.rindex("/Plugins/") + len("/Plugins/"):], rand)
		stiva = stiva.tb_next
	return gasit


# ------------------------------------------------------------------ convertoarele si randatoarele temelor externe (0.7.8)
# O tema externa aduce in pachetul ei si fisiere in Components/Converter, Renderer sau Sources (CobaltFHD:
# Converter/FhromaExtra). O exceptie din ele pe un apel din C++ (cronometrul Poll al convertorului, un eveniment) nu are
# niciun cadru in Plugins/, deci repornea interfata, iar tema era refuzata la pornirea urmatoare (Vu+ Duo 4K SE, 0.7.7,
# FhromaExtra.py:72 AttributeError). Ca la imaginile OE-Alliance (config.crash.bsodpython oprit), eroarea se scrie in jurnal
# si interfata merge mai departe: ramane gol numai elementul acela; raportul pleaca pe canalul temei (Teme/<dosarul ei>).
# Fisierul e al temei cand pachetul opkg care il are nu e pachetul lui Components/Element.py (imaginea); fisierele puse de
# mana, fara pachet, raman ca inainte. Potrivirea e pe nume, fara extensie: temele aduc des numai .pyc/.pyo, iar
# co_filename poate fi calea de pe calculatorul autorului.
_CADRU_COMPONENTA = re.compile(r"/Components/(Converter|Renderer|Sources)/([^/]+?)\.py[co]?$")
PREFIX_COMPONENTE = "/usr/lib/enigma2/python/Components/"
COMPONENTA_IMAGINE = "Element"
FELURI_COMPONENTE = ("Converter", "Renderer", "Sources")
# pachetele imaginii, si cand nu au Element.py (tema imaginii, compatibilitatea temelor)
PACHETE_IMAGINE = ("enigma2-hdsatelit", "hdsatelit-", "hds-")


def componenteTeme():
	"""{"Converter/X": (fel, nume)} pentru fisierele din Components/{Converter,Renderer,Sources} ale pachetelor opkg care
	nu sunt ale imaginii; (FEL_TEME, dosarul temei) cand pachetul are un dosar in /usr/share/enigma2, altfel
	(FEL_TEME, pachetul). O data pe proces."""
	with _lacat:
		if "componente" in _opkg:
			return _opkg["componente"]
	pe_pachet = {}
	imagine = set()
	try:
		liste = sorted(n for n in os.listdir(_r(OPKG_INFO)) if n.endswith(".list"))
	except OSError:
		liste = []
	for n in liste:
		text = _citeste(os.path.join(OPKG_INFO, n), 4 * 1024 * 1024)
		if PREFIX_COMPONENTE not in text:
			continue
		pachet = n[:-5]
		for rand in text.splitlines():
			cale = rand.split("\t", 1)[0].strip()
			if not cale.startswith(PREFIX_COMPONENTE):
				continue
			parti = os.path.splitext(cale[len(PREFIX_COMPONENTE):])[0].split("/")
			if parti == [COMPONENTA_IMAGINE]:
				imagine.add(pachet)
			elif len(parti) == 2 and parti[0] in FELURI_COMPONENTE and parti[1] and parti[1] != "__init__":
				pe_pachet.setdefault(pachet, set()).add(parti[0] + "/" + parti[1])
	teme = {}
	for cheie, pachet in dosarePachete().items():
		if cheie.startswith(FEL_TEME + "/"):
			teme.setdefault(pachet, cheie[len(FEL_TEME) + 1:])
	rez = {}
	for pachet in sorted(pe_pachet):
		if pachet in imagine or pachet.startswith(PACHETE_IMAGINE):
			continue
		for cheie in pe_pachet[pachet]:
			rez.setdefault(cheie, (FEL_TEME, teme.get(pachet) or pachet))
	if not imagine:
		# fara pachetul imaginii in liste (liste stricate): nu se poate deosebi, ramane ca inainte
		rez = {}
	with _lacat:
		_opkg["componente"] = rez
	return rez


def _temaSiCadru(stiva):
	"""(FEL_TEME, numele temei, "Components/<fel>/<fisier>", randul) pentru cel mai adanc cadru dintr-un convertor,
	randator sau sursa adusa de o tema externa, sau None."""
	gasit = None
	componente = None
	for cale, rand in cadre(stiva):
		m = _CADRU_COMPONENTA.search((cale or "").replace("\\", "/"))
		if m is None:
			continue
		if componente is None:
			componente = componenteTeme()
		t = componente.get(m.group(1) + "/" + m.group(2))
		if t is not None:
			gasit = (t[0], t[1], "Components/%s/%s.py" % (m.group(1), m.group(2)), rand)
	return gasit


# "Cls.metoda() missing 1 required positional argument", "f() takes 2 positional arguments but 3 were given": numele functiei chemate
_APEL_GRESIT = re.compile(r"^([\w.<>]+)\(\) (?:missing \d+ required|takes \d+|takes from|takes no |got an unexpected keyword|got multiple values)")


def _pluginDinApel(tip, valoare, stiva):
	"""TypeError chiar la chemarea unei functii a unui plugin extern (argumente gresite): stiva nu are niciun cadru din plugin, fiindca functia
	n-a apucat sa porneasca. De pilda imaginea inchide un ecran cazut cu close() fara valoare, iar callback-ul pluginului cere una (Session.processDelay
	-> callback(*retval)). Functia chemata se cauta, dupa numele din mesaj, printre variabilele cadrului cel mai adanc; daca e dintr-un plugin extern,
	intoarce (fel, nume, fisierul relativ, randul primei linii a functiei), altfel None."""
	if stiva is None or not issubclass(tip, TypeError):
		return None
	m = _APEL_GRESIT.match(_text(valoare))
	if m is None:
		return None
	cerut = m.group(1)
	while stiva.tb_next is not None:
		stiva = stiva.tb_next
	for x in list(stiva.tb_frame.f_locals.values()):
		f = getattr(x, "__func__", x)
		cod = getattr(f, "__code__", None)
		if cod is None or getattr(f, "__qualname__", None) not in (cerut, cerut.rsplit(".", 1)[-1]) and getattr(f, "__name__", None) != cerut:
			continue
		p = pluginDinCale(cod.co_filename)
		if p is not None:
			cale = cod.co_filename.replace("\\", "/")
			return (p[0], p[1], cale[cale.rindex("/Plugins/") + len("/Plugins/"):], cod.co_firstlineno)
	return None


def cauza(tip, valoare):
	"""Codul cauzei (CAUZE), dupa tipul exceptiei si mesaj."""
	clase = set(c.__name__ for c in getattr(tip, "__mro__", (tip,)))
	mesaj = _text(valoare)
	if clase & {"TypeError", "AttributeError"} and _OCTETI_TEXT.search(mesaj):
		return "octeti-text"
	if "SyntaxError" in clase and pluginDinCale(getattr(valoare, "filename", None) or ""):
		return "python2"
	if "NameError" in clase and _PYTHON2_NUME.search(mesaj):
		return "python2"
	if clase & {"ModuleNotFoundError", "ImportError"}:
		return "modul-lipsa"
	if "SkinError" in clase:
		return "tema"
	if clase & _INTERNET:
		return "internet"
	if clase & _FISIER or ("OSError" in clase and getattr(valoare, "errno", None) in (errno.ENOSPC, errno.EROFS)):
		return "fisier"
	return "interna"


def _text(valoare):
	try:
		return str(valoare)
	except Exception:
		return ""


def semnatura(nume, tip, cadru, mesaj):
	"""sha256 hex al: pluginul, tipul exceptiei, ultimul cadru din plugin (fisier relativ:rand), mesajul fara cai si cifre.
	Aceeasi eroare da aceeasi semnatura pe orice receptor."""
	curat = re.sub(r"\S*[/\\]\S*", "", mesaj or "")
	curat = " ".join(re.sub(r"[0-9]+", "", curat).split())
	text = "\n".join((nume, getattr(tip, "__name__", str(tip)), cadru, curat))
	return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


# ------------------------------------------------------------------ mutarea cursorului unei liste (forum 1671, 0.7.8)
# Semnalul C++ eListbox.selectionChanged cheama metoda selectionChanged a componentei de lista (Renderer/Listbox,
# ConfigList, MenuList, ServiceList, EpgList, MovieList, HelpMenuList), iar ea ecranele, prin onSelectionChanged. O
# exceptie de acolo (indexul unei liste golite, un ecran inchis, un rand fara element, o sursa pierduta) ajungea aici fara
# plugin extern in stiva si repornea interfata, cu inregistrarile si timeshiftul pornite: peste 20 de reporniri din
# ConfigList.handleInputHelpers la testeri pe 0.7.4, Listbox fara sursa la un SF8008 pe 0.7.6. Acum C++ scrie stiva in
# jurnal si interfata merge mai departe (ca OE-Alliance, config.crash.bsodpython): mutarea aceea nu-si mai cheama
# callback-urile de dupa cel cazut, urmatoarea le cheama din nou. Fara raport, fara mesaj pe ecran si fara inchiderea
# ecranului (nu e un plugin); un plugin extern din stiva are intaietate (raportul lui). Un singur rand in jurnal pe
# semnatura (tipul si locul), fara fisiere scrise din firul interfetei: hds-caderi.log ramane al opririlor adevarate.
# Recunoasterea: prima rama a stivei (functia chemata din C++) e o metoda cu numele SELECTIE; toate componentele imaginii
# legate de semnal folosesc acest nume (proba test_sel_selectie_lista_078 le cauta in sursa).
SELECTIE = "selectionChanged"
# numele dat lui C++ (randul "error in the external plugin %s: no restart of the user interface"); cu spatii si paranteze,
# deci nu poate fi dosarul unui plugin
NUME_SELECTIE = "(no plugin: list selection change)"
SELECTIE_SCRISE_MAX = 64
_selectieScrise = set()


def selectieLista(tip, stiva):
	"""(locul erorii "Fisier.py:rand", clasa) cand exceptia a iesit dintr-o mutare a cursorului unei liste, altfel None.
	Clasa: ecranul cel mai adanc din stiva (o clasa cu Screen printre baze), altfel clasa celui mai adanc cadru cu self.
	Numai tipurile se citesc, nu atributele obiectelor (un __getattr__ strain nu se cheama)."""
	if stiva is None or tip is None or not issubclass(tip, Exception):
		return None
	if stiva.tb_frame.f_code.co_name != SELECTIE:
		return None
	loc, ecran, clasa = "", "", ""
	while stiva is not None:
		cadru = stiva.tb_frame
		cale = cadru.f_code.co_filename.replace("\\", "/")
		loc = "%s:%d" % (cale.rsplit("/python/", 1)[-1], stiva.tb_lineno)
		eu = cadru.f_locals.get("self")
		if eu is not None:
			t = type(eu)
			clasa = t.__name__
			if any(b.__name__ == "Screen" for b in t.__mro__):
				ecran = clasa
		stiva = stiva.tb_next
	return loc, ecran or clasa


def _dupaSelectie(tip, valoare, loc, ecran):
	"""Randul din jurnal, o data pe semnatura (tipul exceptiei si locul); stiva intreaga o scrie C++ dupa noi."""
	nume = getattr(tip, "__name__", str(tip))
	sem = (nume, loc)
	if sem in _selectieScrise:
		return
	if len(_selectieScrise) < SELECTIE_SCRISE_MAX:
		_selectieScrise.add(sem)
	_jurnal("eroare la mutarea cursorului unei liste (%s %s: %s; in %s): interfata merge mai departe, fara repornire"
		% (loc, nume, unRand(_text(valoare), MESAJ_MAX), ecran or "?"))


def _swapActiv(valoare):
	"""Refuzul nucleului la stergerea memoriei virtuale este o protectie asteptata."""
	if not isinstance(valoare, PermissionError) or valoare.errno != errno.EPERM or not valoare.filename:
		return False
	try:
		with open(_r('/proc/swaps'), 'r', encoding='utf-8', errors='replace') as f:
			randuri = f.read(65536).splitlines()[1:]
		for rand in randuri:
			parti = rand.split()
			if not parti:
				continue
			cale = parti[0].replace('\\040', ' ')
			if cale == valoare.filename:
				return True
			try:
				if os.path.samefile(cale, valoare.filename):
					return True
			except OSError:
				pass
	except OSError:
		pass
	return False


def trateaza(tip, valoare, stiva, apel=None, jurnal=None):
	"""Chemata din C++ (ePython::call) cu exceptia luata. Numele pluginului extern (interfata merge mai departe),
	NUME_SELECTIE pentru o eroare la mutarea cursorului unei liste (la fel, fara raport) sau None (ca inainte: ecranul de
	cadere si repornirea). Nu arunca."""
	try:
		# iesirea ceruta (sys.exit) nu e o eroare: ramane ca inainte
		if tip is None or issubclass(tip, (SystemExit, KeyboardInterrupt)):
			return None
		p = _pluginSiCadru(stiva) or _pluginDinApel(tip, valoare, stiva) or _temaSiCadru(stiva)
	except Exception as e:
		_jurnal("stiva nu se poate citi: %r" % (e,))
		return None
	if p is None:
		try:
			s = selectieLista(tip, stiva)
		except Exception as e:
			_jurnal("stiva mutarii cursorului nu se poate citi: %r" % (e,))
			return None
		if s is None:
			return None
		try:
			_dupaSelectie(tip, valoare, s[0], s[1])
		except Exception as e:
			# randul din jurnal nu are voie sa duca la repornire
			_jurnal("dupa eroarea la mutarea cursorului: %r" % (e,))
		return NUME_SELECTIE
	fel, nume, fisier, rand = p
	try:
		if nume == "FileCommander" and _swapActiv(valoare):
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(_("Fișierul este folosit ca memorie virtuală și a fost păstrat. Oprește memoria virtuală înainte de ștergere."),
				type=MessageBox.TYPE_INFO, timeout=12, id="HdsSwapActiv")
			_jurnal("FileCommander: fisierul de memorie virtuala activ a fost pastrat; ecranul ramane deschis")
			return nume
		_dupaDecizie(fel, nume, "%s:%d" % (fisier, rand), tip, valoare, stiva, apel, jurnal)
	except Exception as e:
		# ce urmeaza dupa decizie (jurnalul, raportul, mesajul) nu are voie sa duca la repornire
		_jurnal("dupa eroarea pluginului %s: %r" % (nume, e))
	return nume


def ascultatorCazut(apel):
	"""Din `except`-ul buclei care cheama ascultatorii serviciului (Navigation.dispatchEvent, ServiceEventTracker.event),
	cu exceptia luata. Cand stiva trece printr-un plugin extern: raportul ca din C++ (trateaza), stiva in jurnal, True, iar
	bucla merge mai departe cu ceilalti ascultatori. Inainte, eroarea urca pana in C++ si ascultatorii de dupa pluginul cazut
	nu mai primeau evenimentul: la zap, alegerea pistei de sunet, iesirea AC3 automata sau volumul canalului puteau lipsi
	(GigaBlue UHD TRIO 4K, sunetul pierdut la zap odata cu eroarea VFDControl, forumul 588). Altfel False: eroarea urca,
	ca inainte (ecranul de cadere pentru codul imaginii). Nu arunca."""
	try:
		tip, valoare, stiva = sys.exc_info()
		if tip is None:
			return False
		nume = trateaza(tip, valoare, stiva, apel, None)
		if not nume:
			return False
		stiva_text = "".join(traceback.format_exception(tip, valoare, stiva)).rstrip()
		print("[HdsPluginExtern] %s: eroare in pluginul extern %s, ceilalti ascultatori merg mai departe" % (apel, nume))
		print(stiva_text)
		return True
	except Exception as e:
		_jurnal("ascultatorul cazut: %r" % (e,))
		return False


def raporteazaIncarcare(fel, nume, tip, valoare, stiva, etapa="import"):
	"""Orice plugin cazut la incarcare: acelasi raport anonim, pe fir. Nu arunca."""
	try:
		if tip is None or issubclass(tip, (SystemExit, KeyboardInterrupt)):
			return
		if "%s/%s" % (fel, nume) not in PLUGINURI_IMAGINE and motivIncompatibil(valoare):
			return raporteazaRefuz(fel, nume, valoare, incarcare=True)
		# Importul nativ si descriptorul pot cadea fara cadru din plugin.
		# SyntaxError are fisierul si randul in exceptie, nu in stiva.
		baza = "%s/%s/" % (fel, nume)
		ultim = baza + "plugin.py:0"
		pozitii = cadre(stiva)
		if isinstance(valoare, SyntaxError):
			pozitii.append((valoare.filename or "", valoare.lineno or 0))
		for cale, rand in pozitii:
			cale = cale.replace("\\", "/")
			semn = "/Plugins/" + baza
			if semn in cale:
				ultim = "%s:%d" % (cale.rsplit("/Plugins/", 1)[1], rand)
		cadru = "incarcare/%s:%s" % (etapa, ultim)
		apel = "Incarcare %s/%s: %s" % (fel, nume, etapa)
		_dupaDecizie(fel, nume, cadru, tip, valoare, stiva, apel, None,
			incarcare=True)
	except Exception as e:
		_jurnal("raportul incarcarii pluginului %s: %r" % (nume, e))


def _dupaDecizie(fel, nume, cadru, tip, valoare, stiva, apel, jurnal,
		acum=None, mono=None, incarcare=False):
	acum = time.time() if acum is None else acum
	mono = time.monotonic() if mono is None else mono
	st = _pluginuri.setdefault(nume, {"ore": [], "erori": 0, "semnaturi": set(), "aratat": False})
	st["erori"] += 1
	st["ore"] = [t for t in st["ore"] if mono - t < 60] + [mono]
	if not incarcare:
		_deInchis[0] = True
	if len(st["ore"]) > ERORI_PE_MINUT:
		_jurnal("peste %d erori intr-un minut in pluginul extern %s: interfata merge mai departe" % (ERORI_PE_MINUT, nume))
		_programeaza()
		return
	mesaj = _text(valoare)
	sem = semnatura(nume, tip, cadru, mesaj)
	if sem in st["semnaturi"]:
		_jurnal("eroare din nou in pluginul extern %s: interfata merge mai departe" % nume)
		_programeaza()
		return
	st["semnaturi"].add(sem)
	if imagineSchimbataPeDisc():
		# 0.7.7 (UPD): procesul vechi cu programul imaginii nou pe disc; repornirea interfetei o repara, raportul ar minti
		_jurnal("eroare in pluginul extern %s dupa schimbarea programului imaginii pe disc (interfata trebuie repornita): "
			"raportul nu pleaca" % nume)
		_programeaza()
		return
	cod = CAUZA_INCARCARE if incarcare else cauza(tip, valoare)
	if cod == "modul-lipsa":
		# un modul Python din feedul nostru se instaleaza singur (Components/HdsModuleLipsa.py); raportul pleaca oricum
		try:
			from Components import HdsModuleLipsa
			HdsModuleLipsa.dinExceptie(valoare, (PREFIX_TEME if fel == FEL_TEME else PREFIX_PLUGINURI + fel + "/") + nume, nume)
		except Exception as e:
			_jurnal("modulul lipsa: %r" % (e,))
	ecran = cauzaEcran(cod, valoare)
	if cod == "python2" and fel in FELURI:
		# TRD6 (MI9): imaginea traduce tot pluginul pe un fir si citeste lista din nou; omul afla cand e gata (anuntaTraducere).
		# Raportul pastreaza cauza python2 (lista fixa a serverului).
		try:
			from Components import HdsPython2Traducere
			if HdsPython2Traducere.traduceDupaCadere(fel, nume, PREFIX_PLUGINURI + fel + "/" + nume, valoare):
				ecran = "python2-traducere"
		except Exception as e:
			_jurnal("traducerea dupa cadere: %r" % (e,))
	raport = compuneRaport(fel, nume, cod, sem, tip, valoare, stiva, apel, jurnal, st["erori"], acum, mono)
	_jurnal("eroare in pluginul extern %s (%s): interfata merge mai departe; jurnalul si raportul pe fir" % (nume, cod))
	lucru = Lucru(raport)
	lucru.start()
	arata = not incarcare and not st["aratat"]
	if arata:
		st["aratat"] = True
	_asteptari.append({"nume": nume, "cauza": ecran, "lucru": lucru, "termen": mono + ASTEPTARE_RASPUNS_S,
		"arata": arata})
	_programeaza()


def cauzaEcran(cod, valoare):
	"""Codul textului de pe ecran: ca in raport, afara de un modul legat de alt Python (Components/HdsAltPython), care
	in raport ramane modul-lipsa (lista fixa a serverului, sectiunea 4) si pe ecran are textul lui."""
	try:
		from Components import HdsAltPython
	except ImportError:
		HdsAltPython = None
	try:
		if HdsAltPython is not None and HdsAltPython.versiuneDinExceptie(valoare):
			return "alt-python"
	except Exception:
		pass
	return cod


def motivIncompatibil(valoare):
	"""Motiv scurt numai pentru incompatibilitatea dovedita de incarcator."""
	try:
		from Components import HdsAltPython
		e = HdsAltPython.exceptieDinLant(valoare)
		if e is not None:
			v = e.hdsAltPython
			if re.fullmatch(r"\d+\.\d+", v):
				return _("făcut pentru Python %s, imaginea are Python %s") % (v, HdsAltPython.textVersiune(HdsAltPython.ACUM))
			return _("făcut pentru altă versiune de Python")
	except Exception:
		pass
	vazute = set()
	for _i in range(16):
		if valoare is None or id(valoare) in vazute:
			break
		vazute.add(id(valoare))
		if isinstance(valoare, ImportError) and re.search(
				r"\.so(?:\.\d+)*: (?:ELF file data encoding not (?:little|big)-endian|wrong ELF class: ELFCLASS(?:32|64))", str(valoare)):
			return _("fișier binar făcut pentru altă arhitectură")
		valoare = getattr(valoare, "__cause__", None) or getattr(valoare, "__context__", None)
	return ""


def raporteazaRefuz(fel, nume, valoare, acum=None, mono=None, incarcare=False):
	"""Un plugin extern pe care incarcatorul (Components/PluginComponent.py) nu l-a pornit fiindca un modul al lui e
	facut pentru alt Python (valoare: exceptia, cu calea modulului in .path): jurnalul de cadere si raportul, ca la o
	eroare, o data pe semnatura in sesiune, fara mesajul pe ecran (il da lista pluginurilor care nu s-au incarcat).
	True daca a pornit un raport. Nu arunca."""
	try:
		if "%s/%s" % (fel, nume) in PLUGINURI_IMAGINE:
			return False
		acum = time.time() if acum is None else acum
		mono = time.monotonic() if mono is None else mono
		cale = (getattr(valoare, "path", None) or getattr(valoare, "filename", None) or "").replace("\\", "/")
		cadru = (cale[cale.rindex("/Plugins/") + len("/Plugins/"):] if "/Plugins/" in cale else cale.rsplit("/", 1)[-1]) \
			or "%s/%s" % (fel, nume)
		cadru += ":0"
		st = _pluginuri.setdefault(nume, {"ore": [], "erori": 0, "semnaturi": set(), "aratat": False})
		st["erori"] += 1
		tip = type(valoare)
		sem = semnatura(nume, tip, cadru, _text(valoare))
		if sem in st["semnaturi"]:
			return False
		st["semnaturi"].add(sem)
		cod = CAUZA_INCARCARE if incarcare else cauza(tip, valoare)
		raport = compuneRaport(fel, nume, cod, sem, tip, valoare, getattr(valoare, "__traceback__", None), None, None,
			st["erori"], acum, mono, neincarcat=True)
		_jurnal("pluginul extern %s nu s-a incarcat (%s): raportul pe fir" % (nume, cod))
		lucru = Lucru(raport)
		lucru.start()
		# fara mesaj, dar urmarit ca celelalte: un raport ramas in coada (de obicei reteaua nu e gata cand se citesc
		# pluginurile) porneste ceasul cozii, nu asteapta pornirea urmatoare
		_asteptari.append({"nume": nume, "cauza": cod, "lucru": lucru, "termen": mono + ASTEPTARE_RASPUNS_S, "arata": False})
		try:
			_programeaza()
		except Exception as e:
			_jurnal("ceasul raportului pluginului %s: %r" % (nume, e))
		return True
	except Exception as e:
		_jurnal("raportul pluginului %s care nu s-a incarcat: %r" % (nume, e))
		return False


# ------------------------------------------------------------------ pluginul care tine interfata (PZI0612A, 06.12.2026)
# Components/HdsPaznic.SupraveghetorPluginExtern vede un plugin extern care tine firul principal (sau procesorul, cu firele
# lui) de cel putin HdsPaznic.PRAG_RAPORT_PLUGIN_S secunde. Pana acum paznicul astepta cel mult 10 minute si oprea
# interfata, iar echipa nu primea nimic: la THAMER 7 Channels pe Novaler 4K PRO (05.12) pachetul pluginului a fost cautat de
# mana. Acum pleaca raportul pluginului cu cauza CAUZA_TINE: stiva firului principal (si a firelor pluginului, cand ele tin
# procesorul), cat a tinut, jurnalul paznicului si, la cererea serverului, pachetul de fisiere (aceleasi filtre ca la
# erori). Fara jurnal de cadere (nu e o cadere) si fara mesaj din acest modul: mesajul il da HdsPaznic.
# Un singur raport pe semnatura (pluginul si cadrul prin care firul a intrat in el) intr-o pornire a receptorului, si peste
# repornirile interfetei: starea sta in RAPORTATE (in RAM). Un raport pierdut (interfata oprita cat trimitea) nu se
# socoteste, deci pleaca din nou la urmatoarea blocare.
# FIRUL: raporteazaTineInterfata se cheama din firul de supraveghere al paznicului, cat firul principal e tinut: numai
# compunerea ieftina, fara importuri, fara eTimer, fara _pluginuri si _asteptari (sunt ale firului principal). Cadrele vin
# deja copiate, ca (fisier, rand, functie). Randurile sursei, jurnalul si restul merg pe firul Lucru (pe_fir).
CAUZA_TINE = "tine-interfata"
EXCEPTIE_TINE = "TineInterfata"
RAPORTATE = "/var/run/hds-plugin-tine.raportate"
RAPORTATE_MAX = 64
JURNAL_PAZNIC_MAX = 16000
_lacatRaportate = threading.Lock()


class _Raportat(object):
	"""In locul firului Lucru, cand aceeasi semnatura a plecat deja in aceasta pornire: aceeasi forma (.gata, .ok,
	.in_coada), plus .vechi."""

	def __init__(self, stare):
		self.gata = True
		self.ok = stare == TRIMIS
		self.in_coada = stare == "coada"
		self.vechi = True


def citesteRaportate(cale=None):
	"""{semnatura: stare} (stare: TRIMIS sau "coada"). Nu arunca."""
	rez = {}
	try:
		with open(cale or RAPORTATE, "r") as f:
			for rand in f.read(65536).splitlines():
				parti = rand.split("\t")
				if len(parti) == 2 and re.fullmatch(r"[0-9a-f]{64}", parti[0]) and parti[1] in (TRIMIS, "coada"):
					rez[parti[0]] = parti[1]
	except (IOError, OSError):
		pass
	return rez


def noteazaRaportat(sem, stare, cale=None):
	"""Starea unui raport al pluginului care tine interfata, pentru pornirile urmatoare ale interfetei. Nu arunca."""
	cale = cale or RAPORTATE
	with _lacatRaportate:
		toate = citesteRaportate(cale)
		toate.pop(sem, None)
		toate[sem] = stare
		randuri = ["%s\t%s" % kv for kv in list(toate.items())[-RAPORTATE_MAX:]]
		try:
			with open(cale + ".nou", "w") as f:
				f.write("\n".join(randuri) + "\n")
			os.replace(cale + ".nou", cale)
		except (IOError, OSError) as e:
			_jurnal("rapoartele pluginurilor care tin interfata: %s" % e)


def _cadruDeIntrare(fel, nume, cadre):
	"""'Fel/Nume/fisier.py:rand' pentru primul cadru (de la mytest.py spre locul de acum) din plugin: locul prin care
	firul a intrat in plugin, acelasi la fiecare privire (cel mai adanc se schimba la fiecare esantion)."""
	for fisier, rand, _functie in cadre or ():
		p = pluginDinCale(fisier)
		if p == (fel, nume):
			cale = fisier.replace("\\", "/")
			return "%s:%d" % (cale[cale.rindex("/Plugins/") + len("/Plugins/"):], rand)
	return "%s/%s/?:0" % (fel, nume)


def _textCadre(cadre, surse=False):
	"""Cadrele (fisier, rand, functie), de la mytest.py la locul de acum, ca in traceback; cu surse=True si randul din
	fisier (numai pe firul Lucru: citeste de pe disc)."""
	randuri = []
	for fisier, rand, functie in cadre or ():
		randuri.append('  File "%s", line %d, in %s' % (fisier, rand, functie))
		if surse:
			try:
				import linecache
				text = linecache.getline(fisier, rand).strip()
			except Exception:
				text = ""
			if text:
				randuri.append("    " + (text if len(text) <= RAND_STIVA_MAX else text[:RAND_STIVA_MAX] + " ..."))
	return randuri


def textTineInterfata(fel, nume, cadre, secunde, fire=None, surse=False):
	"""Textul stivei pentru raport: cat a tinut, stiva firului principal si a firelor pluginului (fire: [(nume, cadre)])."""
	randuri = ["Pluginul extern %s/%s tine firul principal al interfetei de %d s; paznicul asteapta." % (fel, nume,
		int(secunde)), "Firul principal, de la mytest.py la locul de acum:"]
	randuri += _textCadre(cadre, surse)
	for nume_fir, cadre_fir in fire or ():
		randuri.append("Firul %s:" % nume_fir)
		randuri += _textCadre(cadre_fir, surse)
	return "\n".join(randuri)


def _coadaJurnal(cale, maxim=JURNAL_PAZNIC_MAX):
	try:
		with open(cale, "rb") as f:
			try:
				f.seek(-maxim, os.SEEK_END)
			except (IOError, OSError):
				f.seek(0)
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError):
		return ""


def raporteazaTineInterfata(fel, nume, cadre, secunde, fire=None, jurnal=None, raportate=None, acum=None, mono=None,
		porneste=True):
	"""Raportul pluginului extern care tine interfata (sectiunea de mai sus), din firul de supraveghere al paznicului.
	cadre: [(fisier, rand, functie)] ale firului principal, de la mytest.py la locul de acum; fire: [(numele firului,
	cadre)] ale firelor pluginului care tin procesorul; jurnal: jurnalul paznicului (coada lui intra in [jurnal]).
	Intoarce firul Lucru pornit, un _Raportat cand semnatura a plecat deja, sau None. porneste=False: raportul compus,
	nepornit (probele). Nu arunca."""
	try:
		acum = time.time() if acum is None else acum
		mono = time.monotonic() if mono is None else mono
		if "%s/%s" % (fel, nume) in PLUGINURI_IMAGINE:
			return None
		mesaj = "firul principal tinut de pluginul extern %d s" % int(secunde)
		sem = semnatura(nume, EXCEPTIE_TINE, _cadruDeIntrare(fel, nume, cadre), mesaj)
		vechi = citesteRaportate(raportate).get(sem)
		if vechi is not None and porneste:
			_jurnal("pluginul extern %s tine interfata: raportul acestei semnaturi a plecat deja (%s)" % (nume, vechi))
			return _Raportat(vechi)
		antet = dict((k, "") for k in ANTET_CHEI)
		antet.update({"format": "1", "cheie": os.urandom(16).hex(), "python": platform.python_version(),
			"ora": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(acum)), "plugin": nume, "cale": "%s/%s" % (fel, nume),
			"semnatura": sem, "cauza": CAUZA_TINE, "exceptie": EXCEPTIE_TINE, "mesaj": unRand(mesaj, MESAJ_MAX),
			"erori_sesiune": "1"})
		stiva = textTineInterfata(fel, nume, cadre, secunde, fire)
		raport = {"antet": antet, "mono": mono, "acum": acum, "stiva": stiva, "jurnal_brut": "",
			"jurnal_cadere": "%s\nPlugin extern: %s\n%s" % (ANTET, nume, stiva), "fara_jurnal_cadere": True}

		def pe_fir(r):
			# pe firul Lucru: randurile sursei si coada jurnalului paznicului (numai citiri de pe disc)
			r["stiva"] = textTineInterfata(fel, nume, cadre, secunde, fire, surse=True)
			r["jurnal_cadere"] = "%s\nPlugin extern: %s\n%s" % (ANTET, nume, r["stiva"])
			if jurnal:
				r["jurnal_brut"] = _coadaJurnal(jurnal)

		def dupa(lucru):
			if lucru.ok is True:
				noteazaRaportat(sem, TRIMIS, raportate)
			elif lucru.in_coada:
				noteazaRaportat(sem, "coada", raportate)

		raport["pe_fir"] = pe_fir
		raport["dupa"] = dupa
		if not porneste:
			return raport
		_jurnal("pluginul extern %s tine interfata de %d s: raportul pe fir" % (nume, int(secunde)))
		lucru = Lucru(raport)
		lucru.start()
		return lucru
	except Exception as e:
		_jurnal("raportul pluginului %s care tine interfata: %r" % (nume, e))
		return None


def trimiteCoadaAcum(intarziere_s=0):
	"""Coada rapoartelor trimisa acum, pe un fir (dupa o repornire facuta din cauza unui plugin care tinea interfata, ca
	raportul ramas sa nu astepte ceasul de 15 minute). Nu arunca."""
	try:
		ciclu = _cicluCoada[0]

		def lucru():
			if intarziere_s:
				time.sleep(intarziere_s)
			if _firCoada[0] is not None and _firCoada[0].is_alive():
				return
			_lucruCoada(ciclu)

		fir = threading.Thread(target=lucru, name="hds-plugin-coada-acum")
		fir.daemon = True
		fir.start()
		return True
	except Exception as e:
		_jurnal("coada rapoartelor, acum: %r" % (e,))
		return False


# ------------------------------------------------------------------ raportul: compunerea (firul enigma2, ieftina)

def stivaText(tip, valoare, stiva):
	"""traceback.format_exception intr-un text, cu randurile mai lungi de RAND_STIVA_MAX taiate (ramane inceputul lor si
	cate semne s-au taiat); cadrele, fisierele, randurile si mesajul de la coada raman toate."""
	randuri = []
	try:
		from Components.HdsContextComponente import dinStiva
		for context in dinStiva(stiva):
			randuri.append("Componenta tema: " + context)
	except Exception:
		# Diagnosticul suplimentar nu poate inlocui exceptia initiala.
		pass
	for rand in "".join(traceback.format_exception(tip, valoare, stiva)).split("\n"):
		if len(rand) > RAND_STIVA_MAX:
			rand = "%s ... [%d semne taiate]" % (rand[:RAND_STIVA_MAX], len(rand) - RAND_STIVA_MAX)
		randuri.append(rand)
	return "\n".join(randuri)


def unRand(text, maxim=None):
	"""Valoarea unui rand din antet: fara sfarsituri de rand, fara = la inceput."""
	text = " ".join((text or "").replace("\r", " ").replace("\n", " ").split())
	text = text.lstrip("=").strip()
	return text[:maxim] if maxim else text


def masca(text):
	"""Datele omului ascunse (ca tools/hds-raport.sh.in): adresele web, e-mailurile, MAC-ul (ramane producatorul),
	IPv4 (ramane a.b), IPv6."""
	text = _URL.sub("<adresa ascunsa>", text or "")
	text = _EMAIL.sub("<ascuns>", text)
	text = _MAC.sub(lambda m: "%s:%s:%s:xx:xx:xx" % m.groups(), text)
	text = _IP4.sub(lambda m: "%s.%s.x.x" % m.groups(), text)
	return _IP6.sub("<ascuns>", text)


def textJurnalCadere(nume, tip, valoare, stiva, neincarcat=False):
	"""Textul jurnalului de cadere (si al sectiunii [jurnal_cadere]): antetul, pluginul, stiva."""
	stare = "Stare plugin: incompatibil (neincarcat)\n" if neincarcat else ""
	return "%s\nPlugin extern: %s\n%s%s" % (ANTET, nume, stare, stivaText(tip, valoare, stiva))


def compuneRaport(fel, nume, cod, sem, tip, valoare, stiva, apel, jurnal, erori, acum, mono, neincarcat=False):
	"""Ce se stie fara sa se citeasca nimic de pe disc; restul il pune firul (completeaza)."""
	antet = dict((k, "") for k in ANTET_CHEI)
	antet.update({"format": "1", "cheie": os.urandom(16).hex(), "python": platform.python_version(),
		"ora": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(acum)), "plugin": nume, "cale": "%s/%s" % (fel, nume),
		"semnatura": sem, "cauza": cod, "exceptie": getattr(tip, "__name__", str(tip)),
		"mesaj": unRand(masca(_text(valoare)), MESAJ_MAX), "erori_sesiune": str(erori)})
	stiva_text = stivaText(tip, valoare, stiva).rstrip("\n")
	if neincarcat:
		stiva_text = "Stare plugin: incompatibil (neincarcat)\n" + stiva_text
		antet["mesaj"] = unRand("Stare plugin: incompatibil (neincarcat); %s; %s" % (
			motivIncompatibil(valoare), antet["mesaj"]), MESAJ_MAX)
	if apel:
		stiva_text += "\n" + apel
	cadere = textJurnalCadere(nume, tip, valoare, stiva, neincarcat)
	return {"antet": antet, "mono": mono, "acum": acum, "stiva": stiva_text, "jurnal_brut": jurnal or "",
		"jurnal_cadere": cadere}


# ------------------------------------------------------------------ raportul: ce citeste firul

def _citeste(cale, maxim=1024 * 1024):
	try:
		with open(_r(cale), "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError):
		return ""


def idAnonim():
	"""sha256 hex al jetonului facut o data pe instalare (FISIER_ID), nimic din aparat; jetonul se face la nevoie."""
	cale = _r(FISIER_ID)
	jeton = _citeste(FISIER_ID, 256).strip()
	if not re.match(r"\A[0-9a-f]{32}\Z", jeton):
		jeton = os.urandom(16).hex()
		try:
			with open(cale + ".nou", "w") as f:
				f.write(jeton + "\n")
			os.rename(cale + ".nou", cale)
		except (IOError, OSError) as e:
			_jurnal("jetonul raportului nu se poate scrie: %s" % e)
	return hashlib.sha256(jeton.encode("ascii")).hexdigest()


def _valoareInfo(text, cheie):
	m = re.search(r"(?m)^%s=(.*)$" % re.escape(cheie), text)
	return m.group(1).strip().strip("'\"") if m else ""


def model():
	return getModelName(RADACINA)


def buildSiVersiune():
	"""(build, versiune) din randul version= al lui /etc/image-version: 16 cifre = fel, x, y, z de o cifra + data; 19
	cifre = fel de o cifra, x, y, z de doua (ca Components/HdsJurnalVersiuni si tools/hds-raport.sh.in)."""
	build = re.sub(r"[^0-9]", "", _valoareInfo(_citeste(IMAGE_VERSION, 4096), "version"))
	versiune = ""
	if len(build) == 16 and build[0] == "0":
		versiune = "%d.%d.%d" % (int(build[1]), int(build[2]), int(build[3]))
	elif len(build) == 19 and build[0] == "0":
		versiune = "%d.%d.%d" % (int(build[1:3]), int(build[3:5]), int(build[5:7]))
	return build, versiune


def functionare(mono):
	"""Secundele de la pornirea procesului enigma2 pana la eroare (starttime din /proc/self/stat; ceasul monoton e cel
	de la pornirea sistemului)."""
	try:
		stat = _citeste("/proc/self/stat", 4096)
		campuri = stat[stat.rindex(")") + 2:].split()
		pornit = int(campuri[19]) / float(os.sysconf("SC_CLK_TCK"))
		if 0 <= mono - pornit < 10 * 365 * 86400:
			return str(int(mono - pornit))
	except (ValueError, IndexError, OSError, AttributeError):
		pass
	return str(int(max(0, mono - _PORNIRE_MODUL)))


def statusOpkg():
	"""{pachet: versiune} din status; o instalare noua invalideaza memoria versiunilor."""
	try:
		stampila = _stareFisier(os.stat(_r(OPKG_STATUS)))
	except OSError:
		stampila = None
	with _lacat:
		if "status" in _opkg and _opkg.get("status-stampila") == stampila:
			return _opkg["status"]
	rez = {}
	pachet = None
	for rand in _citeste(OPKG_STATUS, 16 * 1024 * 1024).splitlines():
		if rand.startswith("Package:"):
			pachet = rand[8:].strip()
		elif rand.startswith("Version:") and pachet:
			rez[pachet] = rand[8:].strip()
		elif not rand.strip():
			pachet = None
	with _lacat:
		_opkg["status"] = rez
		_opkg["status-stampila"] = stampila
	return rez


def dosarePachete():
	"""{"<fel>/<nume>": pachet} din listele opkg (o data pe proces)."""
	with _lacat:
		if "dosare" in _opkg:
			return _opkg["dosare"]
	rez = {}
	try:
		liste = sorted(n for n in os.listdir(_r(OPKG_INFO)) if n.endswith(".list"))
	except OSError:
		liste = []
	for n in liste:
		text = _citeste(os.path.join(OPKG_INFO, n), 4 * 1024 * 1024)
		if PREFIX_PLUGINURI not in text and PREFIX_TEME not in text:
			continue
		for rand in text.splitlines():
			cale = rand.split("\t", 1)[0].strip()
			if cale.startswith(PREFIX_PLUGINURI):
				parti = cale[len(PREFIX_PLUGINURI):].split("/")
				if len(parti) >= 3 and parti[0] in FELURI and parti[1]:
					rez.setdefault(parti[0] + "/" + parti[1], n[:-5])
			elif cale.startswith(PREFIX_TEME):
				parti = cale[len(PREFIX_TEME):].split("/")
				if len(parti) >= 2 and parti[0]:
					rez.setdefault(FEL_TEME + "/" + parti[0], n[:-5])
	with _lacat:
		_opkg["dosare"] = rez
	return rez


def sursaPachet(pachet):
	"""Numele sursei opkg (fisierul din /var/lib/opkg/lists) care are pachetul, sau ""."""
	if not pachet:
		return ""
	cauta = "Package: %s\n" % pachet
	try:
		liste = sorted(os.listdir(_r(OPKG_LISTE)))
	except OSError:
		return ""
	for n in liste:
		text = _citeste(os.path.join(OPKG_LISTE, n), 16 * 1024 * 1024)
		if text.startswith(cauta) or ("\n" + cauta) in text:
			return unRand(n, 60)
	return ""


_VERSIUNE_COD = re.compile(r"(?im)^[ \t]*(?:__version__|version|plugin_version|VERSION)[ \t]*=[ \t]*[\"']([^\"'\n]{1,40})[\"']")
_VERSIUNE_RAND = re.compile(r"(?im)^[ \t#]*version[ \t]*[:=][ \t]*[\"']?([0-9][0-9A-Za-z._+-]{0,39})")


def versiunePlugin(dosar):
	"""Versiunea scrisa de plugin: version.txt / VERSION, __version__ / VERSION in plugin.py, randul Version; sau ""."""
	for n in ("version.txt", "VERSION", "version", "Version.txt"):
		text = _citeste(os.path.join(dosar, n), 4096).strip()
		if text:
			return unRand(text.splitlines()[0], 40)
	for n in ("plugin.py", "__init__.py"):
		text = _citeste(os.path.join(dosar, n), 256 * 1024)
		m = _VERSIUNE_COD.search(text) or _VERSIUNE_RAND.search(text)
		if m:
			return unRand(m.group(1), 40)
	return ""


def motivOmis(nume, cale_disc, marime, date=None):
	"""De ce un fisier nu intra in pachet: "posibil secret", "prea mare", "alt fel"; None daca intra."""
	mic = nume.lower()
	# REGULA 0 (Eduard, 21.11.2026): fara filtre de secrete; fisierele pleaca asa cum sunt (FPR6 runda 2)
	if marime > FISIER_MAX:
		return "prea mare"
	ext = os.path.splitext(mic)[1]
	if not ext:
		if marime >= FARA_EXTENSIE_MAX:
			return "prea mare"
	elif ext not in EXTENSII:
		return "alt fel"
	return None


def _valoare(rest):
	"""Valoarea de dupa = sau : : sirul dintre ghilimele, altfel primul cuvant (pana la spatiu , ; } ] #)."""
	rest = rest.lstrip()
	if rest[:1] in ("\"", "'"):
		sfarsit = rest.find(rest[0], 1)
		return rest[1:sfarsit] if sfarsit > 0 else rest[1:]
	return re.split(r"[\s,;}\]#]", rest, 1)[0]


def sha256Fisier(cale_disc):
	h = hashlib.sha256()
	with open(cale_disc, "rb") as f:
		while True:
			b = f.read(65536)
			if not b:
				break
			h.update(b)
	return h.hexdigest()


def _legatura(stare):
	return stat.S_ISLNK(stare.st_mode) or bool(getattr(stare, "st_file_attributes", 0) & 0x400)


def _caleFaraLegaturi(cale):
	"""Verifica si parintii, inclusiv junction pe Windows."""
	cale = os.path.abspath(cale)
	parti = []
	while True:
		parti.append(cale)
		parinte = os.path.dirname(cale)
		if parinte == cale:
			break
		cale = parinte
	for cale in reversed(parti):
		if _legatura(os.lstat(cale)):
			raise OSError("legatura")
	return os.lstat(parti[0])


def _stareFisier(s):
	return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def _citesteSigur(cale, maxim):
	"""O singura citire limitata, fara legaturi; pe receptor fiecare parinte e deschis cu NOFOLLOW si dir_fd."""
	initial = _caleFaraLegaturi(cale)
	if not stat.S_ISREG(initial.st_mode) or initial.st_nlink != 1 or initial.st_size > maxim:
		raise OSError("fisier nepermis sau prea mare")
	fd = None
	try:
		if os.open in os.supports_dir_fd:
			parti = os.path.abspath(cale).split(os.sep)
			fd = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY)
			for parte in parti[1:-1]:
				nou = os.open(parte, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
				os.close(fd)
				fd = nou
			nou = os.open(parti[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
			os.close(fd)
			fd = nou
		else:
			fd = os.open(cale, os.O_RDONLY | getattr(os, "O_BINARY", 0))
		with os.fdopen(fd, "rb") as f:
			fd = None
			inainte = os.fstat(f.fileno())
			# NTFS poate tine in intrarea dosarului orele vechi pana se inchid toate manerele.
			verifica = 3 if os.name == "nt" else 5
			if not stat.S_ISREG(inainte.st_mode) or _stareFisier(initial)[:verifica] != _stareFisier(inainte)[:verifica]:
				raise OSError("fisier schimbat")
			date = f.read(maxim + 1)
			dupa = os.fstat(f.fileno())
		if len(date) > maxim or _stareFisier(inainte) != _stareFisier(dupa) or len(date) != dupa.st_size:
			raise OSError("fisier schimbat la citire")
		if _stareFisier(dupa)[:verifica] != _stareFisier(_caleFaraLegaturi(cale))[:verifica]:
			raise OSError("cale schimbata la citire")
		return date
	finally:
		if fd is not None:
			os.close(fd)


class _Fotografie(list):
	"""Metadatele raportului si octetii arhivei au aceeasi durata de viata."""
	def __init__(self):
		list.__init__(self)
		self.date = {}
		self.identitate = []
		self.completa = True


def _manifestSkin(cale_plugin, dosar):
	"""Identitatea skin.xml numai cu proprietar, versiune si suma instalata. Nu ghiceste dupa mtime."""
	if not cale_plugin.startswith(FEL_TEME + "/"):
		return None
	pachet = dosarePachete().get(cale_plugin, "")
	versiune = statusOpkg().get(pachet)
	if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", pachet) or not versiune:
		return None
	cale = (PREFIX_TEME + cale_plugin[len(FEL_TEME) + 1:] + "/skin.xml").lstrip("/")
	try:
		lista = _citesteSigur(_r(OPKG_INFO + "/" + pachet + ".list"), 4 * 1024 * 1024).decode("utf-8")
		sume = _citesteSigur(_r(OPKG_INFO + "/" + pachet + ".md5sums"), 4 * 1024 * 1024).decode("utf-8")
	except (OSError, UnicodeError):
		return None
	if cale not in [r.split("\t", 1)[0].strip().lstrip("/") for r in lista.splitlines()]:
		return None
	gasite = []
	for rand in sume.splitlines():
		m = re.fullmatch(r"([0-9a-fA-F]{32})\s+\*?(.+)", rand)
		if m and m.group(2).removeprefix("./").lstrip("/") == cale:
			gasite.append(m.group(1).lower())
	if len(gasite) != 1:
		return None
	return gasite[0], "manifest:%s:%s:%s" % (pachet, versiune, gasite[0])


# FPR6 (SRV): fisierele de date ale pachetului (orice afara de cod) pe care pluginul le poate rescrie singur pe fiecare receptor
# (setari, liste, xml, skin.xml al temelor). Identitatea lor in amprenta vine din lista pachetului (.list: pachet si versiune),
# fiindca pe receptoare .md5sums lipseste de obicei (SF8008: 0 fisiere .md5sums, 619 .list). Cand .md5sums exista, numai el
# hotaraste ca fisierul a fost rescris local (continutul nu pleaca in arhiva); fara el continutul pleaca ca pana acum. Codul schimbat ramane vizibil (amprenta si arhiva),
# si scripturile fara extensie (bin/unealta).
COD_PLUGIN = frozenset((".py", ".pyc", ".pyo", ".so", ".sh", ".js", ".pl", ".lua", ""))


def _manifestPachet(cale_plugin):
	"""(pachet, versiune, {cale de la radacina puse de pachet}, {cale: md5}) pentru pluginul sau tema din cale_plugin, din .list
	(obligatoriu) si .md5sums (cand exista: numai sumele unice ale fisierelor din .list), sau None fara proprietar, versiune
	sau .list."""
	pachet = dosarePachete().get(cale_plugin, "")
	versiune = statusOpkg().get(pachet)
	if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", pachet) or not versiune:
		return None
	try:
		lista = _citesteSigur(_r(OPKG_INFO + "/" + pachet + ".list"), 4 * 1024 * 1024).decode("utf-8")
	except (OSError, UnicodeError):
		return None
	try:
		sume = _citesteSigur(_r(OPKG_INFO + "/" + pachet + ".md5sums"), 4 * 1024 * 1024).decode("utf-8")
	except (OSError, UnicodeError):
		sume = ""
	puse = set(r.split("\t", 1)[0].strip().lstrip("/") for r in lista.splitlines())
	rez = {}
	dubluri = set()
	for rand in sume.splitlines():
		m = re.fullmatch(r"([0-9a-fA-F]{32})\s+\*?(.+)", rand)
		if not m:
			continue
		cale = m.group(2).removeprefix("./").lstrip("/")
		if cale in rez:
			dubluri.add(cale)
		rez[cale] = m.group(1).lower()
	return pachet, versiune, puse, dict((c, v) for c, v in rez.items() if c in puse and c not in dubluri)


def _componenteFotografiei(cale_plugin, manifest, rez):
	"""Codul detinut de pachetul temei, pastrat ca date pentru diagnostic, fara import."""
	if not cale_plugin.startswith(FEL_TEME + "/") or manifest is None or not rez.completa:
		return
	proprietari = componenteTeme()
	nume_tema = cale_plugin.split("/", 1)[1]
	existente = set(r[0] for r in rez)
	octeti = sum(len(date) for date in rez.date.values())
	numar = 0
	for cale in sorted(manifest[2]):
		prefix = PREFIX_COMPONENTE.lstrip("/")
		if not cale.startswith(prefix):
			continue
		rest = cale[len(prefix):]
		m = re.fullmatch(r"(Converter|Renderer|Sources)/([A-Za-z_][A-Za-z_0-9]*)\.(py|pyc|pyo|so)", rest)
		if m is None or m.group(2) == "__init__":
			continue
		cheie = m.group(1) + "/" + m.group(2)
		if proprietari.get(cheie) != (FEL_TEME, nume_tema):
			continue
		rel = cale_plugin + "/_hds_componente/" + rest
		if rel in existente:
			continue
		if numar >= 64 or len(rez) >= FISIERE_MAX:
			if len(rez) < FISIERE_MAX:
				limita = (cale_plugin + "/_hds_componente/<limita>", 0, "omis: limita componentelor", "")
				rez.append(limita)
				rez.identitate.append(limita[:3])
			break
		numar += 1
		disc = _r("/" + cale)
		try:
			s = _caleFaraLegaturi(disc)
			if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
				continue
			date = None
			motiv = motivOmis(rest, disc, s.st_size, b"")
			if not motiv and s.st_size > PACHET_MAX - octeti:
				motiv = "buget componente al temei"
			if not motiv:
				date = _citesteSigur(disc, min(FISIER_MAX, PACHET_MAX - octeti))
				motiv = motivOmis(rest, disc, len(date), date)
			semn = "omis: " + motiv if motiv else hashlib.sha256(date).hexdigest()
			marime = s.st_size
			if not motiv:
				rez.date[rel] = date
				octeti += len(date)
		except OSError:
			marime, semn = 0, "omis: componenta necitita"
		rez.append((rel, marime, semn, disc))
		rez.identitate.append((rel, marime, semn))


def fisierePlugin(cale_plugin):
	"""Fotografie limitata: lista compatibila cu raportul, octeti pastrati, identitate separata pentru skinul local."""
	rez = _Fotografie()
	parti = cale_plugin.split("/")
	if len(parti) != 2 or parti[0] not in FELURI + (FEL_TEME,) or not parti[1] or parti[1] in (".", ".."):
		return rez
	if any(c in cale_plugin for c in ("\\", "\0", "\n", "\r", "\t")):
		return rez
	baza = _r(PREFIX_TEME if parti[0] == FEL_TEME else PREFIX_PLUGINURI)
	dosar = os.path.join(baza, parti[1] if parti[0] == FEL_TEME else cale_plugin)
	try:
		if not stat.S_ISDIR(_caleFaraLegaturi(dosar).st_mode):
			return rez
	except OSError:
		return rez
	manifest = _manifestSkin(cale_plugin, dosar)
	sume_pachet = _manifestPachet(cale_plugin)
	# calea de la radacina receptorului a dosarului (ca in .md5sums)
	radacina_pachet = (PREFIX_TEME + parti[1] if parti[0] == FEL_TEME else PREFIX_PLUGINURI + cale_plugin).strip("/")
	de_vazut = [(dosar, 0)]
	intrari = octeti = octeti_vizuali = 0
	while de_vazut and rez.completa:
		radacina, adancime = de_vazut.pop()
		try:
			_caleFaraLegaturi(radacina)
			with os.scandir(radacina) as it:
				copii = []
				for e in it:
					intrari += 1
					if intrari > INTRARI_MAX:
						rez.completa = False
						break
					copii.append(e.name)
			for n in sorted(copii):
				if n == "__pycache__" or any(c in n for c in ("\n", "\r", "\t", "\\")):
					continue
				disc = os.path.join(radacina, n)
				try:
					s = _caleFaraLegaturi(disc)
					if stat.S_ISDIR(s.st_mode):
						if adancime >= 32:
							rez.completa = False
						else:
							de_vazut.append((disc, adancime + 1))
						continue
					if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
						continue
					if len(rez) >= FISIERE_MAX:
						rez.completa = False
						break
					rel = cale_plugin + "/" + os.path.relpath(disc, dosar).replace("\\", "/")
					marime, date = s.st_size, None
					# Filtrul de nume si marime nu are nevoie de continut.
					motiv = motivOmis(n, disc, marime, b"")
					vizual = parti[0] == FEL_TEME and os.path.splitext(n.lower())[1] in EXTENSII_VIZUALE_TEMA
					if not motiv and vizual and marime > PACHET_MAX // 3 - octeti_vizuali:
						motiv = "buget vizual al temei; pastrate XML si codul"
					if not motiv:
						if marime > PACHET_MAX - octeti:
							rez.completa = False
							break
						date = _citesteSigur(disc, min(FISIER_MAX, PACHET_MAX - octeti))
						octeti += len(date)
						if vizual:
							octeti_vizuali += len(date)
						motiv = motivOmis(n, disc, marime, date)
					sha = hashlib.sha256(date).hexdigest() if date is not None else ""
					semn = "omis: " + motiv if motiv else sha
					identitate = (rel, marime, sha or semn)
					if manifest and disc == os.path.join(dosar, "skin.xml"):
						identitate = (rel, 0, manifest[1])
						if date is not None and hashlib.md5(date).hexdigest() != manifest[0]:
							# Raportul pastreaza dovada schimbarii, arhiva nu ia textul local.
							semn = "omis: rescris local sha256 " + sha
					elif sume_pachet is not None and os.path.splitext(n.lower())[1] not in COD_PLUGIN and (radacina_pachet + "/"
							+ os.path.relpath(disc, dosar).replace("\\", "/")) in sume_pachet[2]:
						# FPR6: aceeasi versiune a pachetului da aceeasi amprenta pe orice receptor (identitatea din .list)
						identitate = (rel, 0, "manifest:%s:%s" % (sume_pachet[0], sume_pachet[1]))
						instalat = sume_pachet[3].get(radacina_pachet + "/" + os.path.relpath(disc, dosar).replace("\\", "/"))
						if instalat is not None and date is not None and hashlib.md5(date).hexdigest() != instalat:
							semn = "omis: rescris local sha256 " + sha
						elif instalat is None and parti[0] == FEL_TEME and disc == os.path.join(dosar, "skin.xml") and date is not None:
							# skin.xml al temei, fara suma de comparat: continutul nu pleaca (ca la PXR1)
							semn = "omis: sursa neverificata sha256 " + sha
					elif parti[0] == FEL_TEME and disc == os.path.join(dosar, "skin.xml") and date is not None:
						# Fara original verificabil, hashul ramane distinct, continutul nu pleaca.
						semn = "omis: sursa neverificata sha256 " + sha
					if not semn.startswith("omis:"):
						rez.date[rel] = date
					rez.append((rel, marime, semn, disc))
					rez.identitate.append(identitate)
				except OSError:
					rel = cale_plugin + "/" + os.path.relpath(disc, dosar).replace("\\", "/")
					# Nu se urmareste o legatura si nu se citeste tinta ei.
					if os.path.islink(disc):
						continue
					rez.append((rel, 0, "omis: necitit", disc))
					rez.identitate.append((rel, 0, "omis: necitit"))
		except OSError:
			rez.completa = False
	_componenteFotografiei(cale_plugin, sume_pachet, rez)
	if not rez.completa:
		rez.append((cale_plugin + "/<limita>", 0, "omis: limita fotografiei", ""))
		rez.identitate.append(rez[-1][:3])
	rez.sort(key=lambda x: x[0])
	rez.identitate.sort()
	return rez


# HdsDeschidereAmanata il foloseste pentru jurnal; insotitoarele raportului nu mai trec prin el (REGULA 0, FPR6)
def _faraSecrete(text):
	"""Randurile cu o parola, un jeton sau o cheie cu valoare inlocuite, apoi masca datelor omului."""
	randuri = []
	for rand in text.splitlines():
		m = _SECRET_RAND.search(rand)
		randuri.append("<rand ascuns: posibil secret>" if m and _valoare(m.group(1)) else rand)
	return masca("\n".join(randuri))


def fisiereInsotitoare(cale_plugin):
	"""[(calea pe receptor, marime, textul)] pentru INSOTITOARE[cale_plugin]: scriptul de la inceput (INSOTITOR_MAX),
	jurnalul de la coada (JURNAL_INSOTITOR_MAX), fara secrete si cu datele omului ascunse; fara legaturi, fara binare."""
	import glob
	rez = []
	for tipar in INSOTITOARE.get(cale_plugin, ()):
		cai = sorted(glob.glob(_r(tipar))) if "*" in tipar else [_r(tipar)]
		for disc in cai:
			if len(rez) >= INSOTITOARE_MAX:
				return rez
			try:
				if os.path.islink(disc) or not os.path.isfile(disc):
					continue
				marime = os.path.getsize(disc)
				with open(disc, "rb") as f:
					if disc.endswith(".log") and marime > JURNAL_INSOTITOR_MAX:
						f.seek(marime - JURNAL_INSOTITOR_MAX)
						date = f.read(JURNAL_INSOTITOR_MAX)
						date = date[date.find(b"\n") + 1:]
					else:
						date = f.read(INSOTITOR_MAX)
			except (IOError, OSError):
				continue
			if b"\0" in date[:8192]:
				continue
			cale = disc[len(RADACINA):] if RADACINA and disc.startswith(RADACINA) else disc
			rez.append((cale.replace("\\", "/"), marime, date.decode("utf-8", "replace")))
	return rez


def textInsotitoare(insotitoare):
	"""Textul sectiunii [insotitoare]: "== <cale> (<marime> octeti)" si continutul, pentru fiecare fisier."""
	return "\n\n".join("== %s (%d octeti)\n%s" % (cale, marime, text.rstrip("\n")) for cale, marime, text in insotitoare)


def amprenta(fisiere):
	"""sha256 al identitatii sortate: sursa reala, cu identitatea instalata pentru skin.xml din manifest."""
	identitate = getattr(fisiere, "identitate", fisiere)
	return hashlib.sha256("".join("%s %d %s\n" % f[:3] for f in identitate).encode("utf-8", "replace")).hexdigest()


def pluginuriExterne(fara, pachete, versiuni):
	"""Celelalte pluginuri externe instalate: "cale<TAB>pachet<TAB>versiune" (golurile de la sfarsit scoase)."""
	rez = []
	for fel in FELURI:
		try:
			nume = sorted(os.listdir(_r(PREFIX_PLUGINURI + fel)))
		except OSError:
			continue
		for n in nume:
			cheie = "%s/%s" % (fel, n)
			if cheie == fara or cheie in PLUGINURI_IMAGINE or n == "__pycache__":
				continue
			if not os.path.isdir(_r(PREFIX_PLUGINURI + cheie)):
				continue
			pachet = pachete.get(cheie, "")
			rez.append(("%s\t%s\t%s" % (cheie, pachet, versiuni.get(pachet, "") if pachet else "")).rstrip("\t"))
	return rez


def surseOpkg():
	"""Sursele din /etc/opkg/*.conf: "nume adresa", fara utilizator si parola in adresa."""
	rez = []
	try:
		nume = sorted(n for n in os.listdir(_r(OPKG_CONF)) if n.endswith(".conf"))
	except OSError:
		nume = []
	for n in nume:
		for rand in _citeste(os.path.join(OPKG_CONF, n), 64 * 1024).splitlines():
			m = re.match(r"\s*src(?:/gz)?\s+(\S+)\s+(\S+)", rand)
			if m:
				linie = "%s %s" % (m.group(1), _PAROLA_IN_ADRESA.sub(r"\1", m.group(2)))
				if linie not in rez:
					rez.append(linie)
	return rez


def jurnalCurat(brut):
	"""Ultimele JURNAL_RANDURI randuri ale jurnalului, fara randurile cu parole, chei si acces conditionat (regulile
	jurnalelor beta testerilor), cu datele omului ascunse."""
	randuri = (brut or "").replace("\r", "").split("\n")
	if len(brut or "") >= 16000 and len(randuri) > 1:
		randuri = randuri[1:]             # inelul plin: primul rand e taiat
	try:
		from Components import HdsBetaTester as B
		pastrat = [r for r in randuri if not (B.esteDeAcces(r) or B._SECRET.search(r))]
	except Exception:
		pastrat = [r for r in randuri if not re.search(r"(?i)pass|parol|token|secret|key|cheie|psk", r)]
	pastrat = [masca(r)[:1000] for r in pastrat if r.strip()]
	return pastrat[-JURNAL_RANDURI:]


def completeaza(raport):
	"""Pe fir: tot ce se citeste de pe disc (antetul, [fisiere], [pluginuri_externe], [surse_opkg], [jurnal])."""
	a = raport["antet"]
	a["receptor_anonim"] = idAnonim()
	a["model"] = model()
	a["build"], a["imagine"] = buildSiVersiune()
	versiuni = statusOpkg()
	a["enigma2"] = unRand(versiuni.get("enigma2-hdsatelit") or versiuni.get("enigma2", ""), 80)
	a["functionare_s"] = functionare(raport["mono"])
	pachete = dosarePachete()
	a["pachet"] = pachete.get(a["cale"], "")
	a["pachet_versiune"] = unRand(versiuni.get(a["pachet"], ""), 80) if a["pachet"] else ""
	a["pachet_sursa"] = sursaPachet(a["pachet"])
	a["plugin_versiune"] = versiunePlugin(PREFIX_PLUGINURI + a["cale"])
	fisiere = fisierePlugin(a["cale"])
	a["amprenta_fisiere"] = amprenta(fisiere)
	raport["fisiere"] = fisiere
	raport["sectiuni"] = {
		"stiva": masca(raport["stiva"]),
		"jurnal": "\n".join(jurnalCurat(raport["jurnal_brut"])),
		"fisiere": "\n".join("%s\t%d\t%s" % f[:3] for f in fisiere),
		"pluginuri_externe": "\n".join(pluginuriExterne(a["cale"], pachete, versiuni)),
		"surse_opkg": "\n".join(surseOpkg()),
		"jurnal_cadere": masca(raport["jurnal_cadere"]).rstrip("\n"),
	}
	insotitoare = fisiereInsotitoare(a["cale"])
	if insotitoare:
		raport["sectiuni"]["insotitoare"] = textInsotitoare(insotitoare)
	return raport


def textRaport(antet, sectiuni):
	"""Antetul (ANTET_CHEI), un rand gol, apoi [sectiune] cu continutul ei, despartite de un rand gol."""
	randuri = ["%s=%s" % (k, unRand(antet.get(k, ""))) for k in ANTET_CHEI]
	corp = "\n\n".join("[%s]\n%s" % (s, sectiuni.get(s, "").strip("\n")) if sectiuni.get(s, "").strip("\n")
		else "[%s]" % s for s in SECTIUNI)
	for s in SECTIUNI_OPTIONALE:
		if sectiuni.get(s, "").strip("\n"):
			corp += "\n\n[%s]\n%s" % (s, sectiuni[s].strip("\n"))
	return "\n".join(randuri) + "\n\n" + corp + "\n"


def construieste(raport):
	"""Textul raportului, cel mult CORP_MAX octeti: se taie intai [jurnal] (randurile vechi), apoi [fisiere]."""
	sectiuni = dict(raport["sectiuni"])
	text = textRaport(raport["antet"], sectiuni)
	for s in ("insotitoare", "jurnal", "fisiere", "pluginuri_externe", "stiva"):
		while len(text.encode("utf-8")) > CORP_MAX and sectiuni.get(s):
			randuri = sectiuni[s].split("\n")
			sectiuni[s] = "\n".join(randuri[len(randuri) // 2 + 1:]) if len(randuri) > 1 else ""
			text = textRaport(raport["antet"], sectiuni)
	date = text.encode("utf-8")
	if len(date) > CORP_MAX:
		text = date[:CORP_MAX].decode("utf-8", "ignore")
	return text


def pachetFisiere(fisiere):
	"""tar.gz cu fisierele care intra (caile relative la Plugins/), sau None peste PACHET_MAX."""
	alese = [f for f in fisiere if not f[2].startswith("omis:")]
	if not isinstance(fisiere, _Fotografie) or not fisiere.completa or sum(f[1] for f in alese) > PACHET_MAX:
		return None
	b = io.BytesIO()
	with tarfile.open(fileobj=b, mode="w:gz") as tar:
		for rel, marime, semn, _disc in alese:
			date = fisiere.date.get(rel)
			if date is None or len(date) != marime or hashlib.sha256(date).hexdigest() != semn:
				return None
			info = tarfile.TarInfo(rel)
			info.size = marime
			info.mode = 0o644
			tar.addfile(info, io.BytesIO(date))
	date = b.getvalue()
	return date if len(date) <= PACHET_MAX else None


# ------------------------------------------------------------------ trimiterea (pe fir)

def _posteazaHttp(url, date, antete, timp=TIMP_CERERE_S):
	"""POST cu clientul raportului beta testerilor (urllib, certificatul verificat). (cod HTTP, raspunsul); cod 0 =
	fara legatura."""
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
	h = {"User-Agent": "hdsatelit-receptor/1", "Accept": "application/json"}
	h.update(antete)
	try:
		r = urlopen(Request(url, data=date, method="POST", headers=h), timeout=timp)
		try:
			return r.getcode(), r.read(65536)
		finally:
			r.close()
	except HTTPError as e:
		try:
			corp = e.read(65536)
		except Exception:
			corp = b""
		return e.code, corp
	except Exception as e:
		_jurnal("trimiterea la %s: %s" % (url.rsplit("/", 1)[-1], e))
		return 0, b""


_posteaza = [_posteazaHttp]


def _json(octeti):
	try:
		o = json.loads(octeti.decode("utf-8"))
		return o if isinstance(o, dict) else {}
	except (ValueError, UnicodeDecodeError, AttributeError):
		return {}


TRIMIS, LASAT, MAI_TARZIU = "trimis", "lasat", "mai-tarziu"


def hotarare(cod, raspuns):
	"""TRIMIS (2xx cu ok), MAI_TARZIU (fara legatura, 5xx, 404, 408, 429: ramane in coada), LASAT (alt 4xx)."""
	if 200 <= cod < 300:
		return TRIMIS if raspuns.get("ok") is True else LASAT
	if cod == 0 or cod >= 500 or cod in (404, 408, 429):
		return MAI_TARZIU
	return LASAT


def trimiteText(text):
	"""(hotarare, raspunsul) pentru textul unui raport."""
	cod, octeti = _posteaza[0](SERVER + RUTA_RAPORT, gzip.compress(text.encode("utf-8")),
		{"Content-Type": "text/plain; charset=utf-8", "Content-Encoding": "gzip"})
	raspuns = _json(octeti)
	return hotarare(cod, raspuns), raspuns


def trimiteFisiere(cod_raport, cheie, fisiere, activ=None):
	activ = activ or (lambda: True)
	if not activ():
		return False
	date = pachetFisiere(fisiere)
	if not activ():
		return False
	if date is None:
		_jurnal("pachetul de fisiere trece de %d MB: se trimite numai raportul" % (PACHET_MAX // 1048576))
		return False
	cod, _octeti = _posteaza[0](SERVER + RUTA_FISIERE, date, {"Content-Type": "application/gzip",
		"X-HDS-Cod": str(cod_raport), "X-HDS-Cheie": cheie})
	return 200 <= cod < 300


def _valoareAntet(text, cheie):
	cap = text.split("\n\n", 1)[0]
	return _valoareInfo(cap, cheie)


def dupaRaspuns(text, ce, raspuns, fisiere=None, activ=None):
	"""Aceeasi fotografie cu raportul; la reincercare se verifica si lista, nu numai identitatea versiunii."""
	activ = activ or (lambda: True)
	if activ() and ce == TRIMIS and raspuns.get("vreau_fisierele") is True:
		cale = _valoareAntet(text, "cale")
		if fisiere is None:
			fisiere = fisierePlugin(cale)
			lista = "\n".join("%s\t%d\t%s" % f[:3] for f in fisiere)
			veche = text.split("\n[fisiere]\n", 1)
			if len(veche) != 2 or veche[1].split("\n\n[", 1)[0].rstrip("\n") != lista:
				return
		if amprenta(fisiere) == _valoareAntet(text, "amprenta_fisiere"):
			trimiteFisiere(raspuns.get("cod", ""), _valoareAntet(text, "cheie"), fisiere, activ)


class Lucru(object):
	"""Firul unui raport: jurnalul de cadere, completarea, trimiterea, pachetul, coada. .gata, .ok (True = serverul a
	raspuns ok), .in_coada."""

	def __init__(self, raport):
		self.raport = raport
		self.gata = False
		self.ok = None
		self.in_coada = False
		self.cale_jurnal = None
		self.text = ""
		self.ciclu = _cicluCoada[0]
		tinta = self.run
		def lucreaza():
			try:
				os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
			except (AttributeError, OSError):
				pass
			tinta()
		self.fir = FirFundal(target=lucreaza, name="hds-plugin-extern")

	def start(self):
		self.fir.start()

	def run(self):
		try:
			if not self.activ():
				return
			nume = self.raport["antet"]["plugin"]
			# PZI0612A: raportul pluginului care tine interfata isi termina pe fir stiva (randurile sursei) si jurnalul,
			# fara jurnal de cadere (nu e o cadere)
			pe_fir = self.raport.pop("pe_fir", None)
			if pe_fir is not None:
				pe_fir(self.raport)
			if not self.raport.get("fara_jurnal_cadere"):
				self.cale_jurnal = scrieJurnalText(self.raport["jurnal_cadere"], self.raport["acum"])
				_jurnal("jurnalul de cadere al pluginului %s: %s" % (nume, self.cale_jurnal or "nescris"))
			completeaza(self.raport)
			self.text = construieste(self.raport)
			if not self.activ():
				return
			ce, raspuns = trimiteText(self.text)
			if not self.activ():
				return
			_jurnal("raportul pluginului %s: %s%s" % (nume, ce, (", codul " + str(raspuns.get("cod"))) if ce == TRIMIS else ""))
			if ce == TRIMIS:
				self.ok = True
				dupaRaspuns(self.text, ce, raspuns, self.raport["fisiere"], self.activ)
			else:
				self.ok = False
				if ce == MAI_TARZIU:
					self.in_coada = puneInCoada(self.text, self.raport["antet"]["cheie"], self.raport["acum"])
		except Exception as e:
			_jurnal("raportul: %r" % (e,))
			self.ok = False
		finally:
			# Nu pastram pana la inchiderea interfetei octetii unei arhive deja trimise.
			self.raport.pop("fisiere", None)
			self.gata = True
			dupa = self.raport.pop("dupa", None)
			if dupa is not None:
				try:
					dupa(self)
				except Exception as e:
					_jurnal("dupa raport: %r" % (e,))

	def activ(self):
		return not _coadaOprita[0] and self.ciclu == _cicluCoada[0]


# ------------------------------------------------------------------ jurnalul de cadere (pe fir)

def scrieJurnalText(text, acum=None, dosare=None):
	"""enigma2_crash_<ora>.log (ca bsod.cpp si mytest.py), in primul dosar care se poate scrie. Calea, sau None."""
	acum = time.time() if acum is None else acum
	for dosar in (dosare or (_r(DOSAR_JURNALE), _r(DOSAR_REZERVA))):
		try:
			if not os.path.isdir(dosar):
				os.makedirs(dosar)
			ora = int(acum)
			for _i in range(10):
				cale = os.path.join(dosar, "enigma2_crash_%d.log" % ora)
				try:
					# "x": nu scrie peste jurnalul altei caderi din aceeasi secunda
					with open(cale, "x", encoding="utf-8", errors="backslashreplace") as f:
						f.write(text)
					return cale
				except FileExistsError:
					ora += 1
		except (IOError, OSError) as e:
			_jurnal("jurnalul nu se poate scrie in %s: %s" % (dosar, e))
	return None


# ------------------------------------------------------------------ coada (pe fir)

_NUME_COADA = re.compile(r"\A(\d{10,})-([0-9a-f]{32})-(\d+)\.txt\.gz\Z")
_lacatCoada = threading.RLock()
_cicluCoada = [0]
_versiuneCoada = [0]
_coadaOprita = [False]


def coada():
	"""[(nume, ora, cheie, incercari)] din DOSAR_COADA, cel mai vechi intai."""
	try:
		_caleFaraLegaturi(_r(DOSAR_COADA))
		nume = os.listdir(_r(DOSAR_COADA))
	except OSError:
		return []
	rez = []
	for n in nume:
		m = _NUME_COADA.match(n)
		if m:
			rez.append((n, int(m.group(1)), m.group(2), int(m.group(3))))
	rez.sort(key=lambda x: (x[1], x[0]))
	return rez


def puneInCoada(text, cheie, acum=None):
	"""Raportul netrimis in coada; cele mai vechi ies peste COADA_MAX rapoarte sau COADA_OCTETI. True daca a ramas."""
	dosar = _r(DOSAR_COADA)
	nume = "%d-%s-0.txt.gz" % (int(time.time() if acum is None else acum), cheie)
	if not re.fullmatch(r"[0-9a-f]{32}", cheie):
		return False
	nou = None
	with _lacatCoada:
		try:
			os.makedirs(dosar, exist_ok=True)
			_caleFaraLegaturi(dosar)
			fd, nou = tempfile.mkstemp(prefix=".hds-", suffix=".nou", dir=dosar)
			with os.fdopen(fd, "wb") as f:
				f.write(gzip.compress(text.encode("utf-8")))
			os.replace(nou, os.path.join(dosar, nume))
			with _lacat:
				_versiuneCoada[0] += 1
				_coadaGoala[0] = False
		except (IOError, OSError) as e:
			_jurnal("coada rapoartelor: %s" % e)
			return False
		finally:
			if nou is not None:
				try:
					os.remove(nou)
				except OSError:
					pass
		stricteCoada()
		return os.path.exists(os.path.join(dosar, nume))


def stricteCoada():
	with _lacatCoada:
		_stricteCoada()


def _stricteCoada():
	toate = coada()
	marimi = {}
	for n, _o, _c, _i in toate:
		try:
			marimi[n] = os.path.getsize(os.path.join(_r(DOSAR_COADA), n))
		except OSError:
			marimi[n] = 0
	while toate and (len(toate) > COADA_MAX or sum(marimi[x[0]] for x in toate) > COADA_OCTETI):
		_sterge(toate.pop(0)[0])


def _sterge(nume):
	try:
		if not _NUME_COADA.fullmatch(nume):
			return
		_caleFaraLegaturi(_r(DOSAR_COADA))
		os.remove(os.path.join(_r(DOSAR_COADA), nume))
	except OSError:
		pass


def trimiteCoada(activ=None):
	"""O trecere prin coada: trimis sau refuzat -> sters; altfel o incercare in plus (dupa COADA_INCERCARI, sters).
	(trimise, ramase)."""
	trimise = 0
	activ = activ or (lambda: True)
	for n, ora, cheie, incercari in coada():
		if not activ():
			break
		cale = os.path.join(_r(DOSAR_COADA), n)
		try:
			stare = _stareFisier(os.lstat(cale))
			date = _citesteSigur(cale, COADA_OCTETI)
			with gzip.GzipFile(fileobj=io.BytesIO(date)) as f:
				brut = f.read(CORP_MAX + 1)
			if len(brut) > CORP_MAX:
				raise ValueError("raport prea mare")
			text = brut.decode("utf-8", "replace")
		except (IOError, OSError, EOFError, ValueError):
			if activ():
				_sterge(n)
			continue
		if not activ():
			break
		ce, raspuns = trimiteText(text)
		if not activ():
			break
		with _lacatCoada:
			try:
				# Un raport inlocuit cat HTTP astepta ramane pentru trecerea urmatoare.
				if _stareFisier(os.lstat(cale)) != stare:
					continue
				if ce == MAI_TARZIU and incercari + 1 < COADA_INCERCARI:
					os.replace(cale, os.path.join(_r(DOSAR_COADA), "%d-%s-%d.txt.gz" % (ora, cheie, incercari + 1)))
					continue
				_sterge(n)
			except OSError:
				continue
		if ce == TRIMIS:
			trimise += 1
			dupaRaspuns(text, ce, raspuns, activ=activ)
	return trimise, len(coada())


# FRZ 0.7.7 (pachetul de testeri 2445, Vu+ Uno 4K SE 0.7.6: firul interfetei 5,1 s in os.listdir <- coada <- porneste, la 20 s
# dupa pornire, cand memoria interna e ocupata de pornirea tuturor): dosarul cozii nu se mai citeste pe firul interfetei. porneste
# pune ceasul fara sa citeasca nimic; la fiecare tic firul cozii trimite ce gaseste si spune cate au ramas, iar ceasul se opreste
# la ticul de dupa o coada goala.
_coadaGoala = [False]


def _lucruCoada(ciclu=None):
	ciclu = _cicluCoada[0] if ciclu is None else ciclu
	def activ():
		return not _coadaOprita[0] and ciclu == _cicluCoada[0]
	with _lacat:
		versiune = _versiuneCoada[0]
	try:
		trimise, ramase = trimiteCoada(activ)
		with _lacat:
			if activ() and versiune == _versiuneCoada[0]:
				_coadaGoala[0] = ramase == 0
		_jurnal("coada rapoartelor: %d trimise, %d raman" % (trimise, ramase))
	except Exception as e:
		_jurnal("coada rapoartelor: %r" % (e,))


def porneste():
	"""Din mytest.py, la pornirea interfetei: ceasul de COADA_PAS_MS, fara sa citeasca dosarul cozii aici (firul lui il
	citeste la primul tic si opreste ceasul daca e gol). Nu arunca."""
	try:
		_coadaOprita[0] = False
		_pornesteCeasCoada()
	except Exception as e:
		_jurnal("pornirea cozii: %r" % (e,))


def _opresteFirele():
	"""La iesirea interpretorului nu mai atingem obiectele interfetei."""
	_coadaOprita[0] = True
	_cicluCoada[0] += 1


def opreste():
	"""Pe firul interfetei: invalideaza lucrul si mesajele vechi, fara join sau citiri de pe disc."""
	_opresteFirele()
	for loc in (_ceasCoada, _ceas):
		if loc[0] is not None:
			loc[0].stop()
			loc[0] = None
	_asteptari[:] = []
	_deInchis[0] = False


atexit.register(_opresteFirele)


def _pornesteCeasCoada():
	if _coadaOprita[0]:
		return
	_coadaGoala[0] = False      # un raport nou in coada: ceasul nu se mai opreste dupa ce a vazut-o goala
	if _ceasCoada[0] is None:
		from enigma import eTimer
		t = eTimer()
		t.callback.append(_ticCoada)
		_ceasCoada[0] = t
		t.start(COADA_PAS_MS, False)


def _ticCoada():
	if _coadaOprita[0] or _ceasCoada[0] is None:
		return
	if _firCoada[0] is not None and _firCoada[0].is_alive():
		return
	if _coadaGoala[0]:
		# firul a gasit coada goala la ticul de dinainte (FRZ 0.7.7: fara os.listdir pe firul interfetei)
		_ceasCoada[0].stop()
		_ceasCoada[0] = None
		return
	from Tools.HdsFirFundal import FirFundal
	def lucreaza(ciclu=_cicluCoada[0]):
		try:
			os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
		except (AttributeError, OSError):
			pass
		_lucruCoada(ciclu)
	fir = FirFundal(target=lucreaza, name="hds-plugin-coada")
	_firCoada[0] = fir
	fir.start()


# ------------------------------------------------------------------ mesajul si ecranul ramas pe jumatate (firul enigma2)

def textCauza(cod):
	return {
		"octeti-text": _("Pluginul a fost scris pentru alt fel de imagine și nu înțelege încă un răspuns al receptorului."),
		# MI9 (TODO NB2 15.11 11:27): imaginea traduce singura pluginurile de Python 2 (la import si din sursa, la citirea
		# listei); cauza python2 la rulare inseamna o parte pe care traducerea n-a prins-o
		"python2": _("Pluginul are o parte scrisă pentru imaginile vechi (Python 2), pe care imaginea nu a putut-o traduce singură."),
		# TRD6: traducerea intregului plugin a pornit dupa eroare; mesajul de dupa vine din anuntaTraducere
		"python2-traducere": _("Pluginul are o parte scrisă pentru imaginile vechi (Python 2). Imaginea îl traduce acum și îți spune când îl poți deschide din nou."),
		"modul-lipsa": _("Pluginului îi lipsește o componentă de care are nevoie."),
		"tema": _("Pluginul cere un ecran pe care tema de acum nu îl are."),
		"internet": _("Pluginul nu a putut lua date de pe internet."),
		"fisier": _("Pluginul nu a găsit un fișier sau nu a putut scrie pe disc."),
		"alt-python": _("Pluginul are o parte făcută pentru altă versiune de Python și nu poate rula pe această imagine."),
	}.get(cod) or _("Pluginul a avut o eroare internă.")


def textMesaj(nume, cod, primit):
	"""Titlul, cauza, "Receptorul merge mai departe." si fraza echipei (primit: serverul a raspuns ok)."""
	echipa = _("Echipa HD Satelit a primit datele erorii și va încerca să o rezolve.") if primit else \
		_("Datele erorii ajung la echipa HD Satelit imediat ce receptorul are internet.")
	text = "%s\n%s %s %s" % (_("Pluginul extern %s a avut o eroare.") % nume, textCauza(cod),
		_("Receptorul merge mai departe."), echipa)
	vpn = sugestie(nume)
	return "%s\n%s" % (text, vpn) if vpn else text


# 0.8.1 (TODO 17.11 16:04, AS62, GigaBlue UHD Trio 4K): omul pusese pluginul extern Wireguard (facut pentru alt Python, nu
# porneste) ca sa aiba VPN, desi imaginea are VPN-ul ei. Un plugin al altora cu "vpn", "wireguard" sau "openvpn" in nume care
# nu merge primeste in motiv (lista pluginurilor care nu se pot deschide, pe televizor si in web) si in mesajul erorii drumul
# spre VPN-ul imaginii; numai cand imaginea chiar il are (SystemInfo["HdsVpn"]: programele openvpn sau wg).
_PLUGIN_VPN = re.compile(r"(?i)vpn|wireguard|openvpn|wg-quick")


def sugestieVpn(nume, cale=""):
	"""Randul care trimite la VPN-ul imaginii pentru un plugin VPN strain care nu merge; "" cand nu se potriveste
	(alt fel de plugin, plugin al imaginii, imagine fara programele VPN). Nu arunca."""
	try:
		if not _PLUGIN_VPN.search("%s %s" % (nume or "", cale or "")):
			return ""
		if (nume or "") in set(c.split("/")[-1] for c in PLUGINURI_IMAGINE):
			return ""
		from Components.SystemInfo import SystemInfo
		if not SystemInfo.get("HdsVpn"):
			return ""
		return _("VPN-ul imaginii merge și fără acest plugin: %s.") % " > ".join(
			(_("Settings"), _("Network & Internet"), "VPN"))
	except Exception:
		return ""


# TDN0112S (TODO 15.11 11:05, MCX, raportul de plugin 641467, SF8008 0.7.5): omul copiase din alta imagine pluginul de
# pornire Kodi (Extensions/Kodi, numai .pyc de Python 3.13), care nu poate rula aici, desi imaginea are Media Center (Kodi)
# in Aplicatii (regula 12.11 20:28: intai ce avem noi). Un plugin al altora cu "kodi" in nume sau in cale care nu se incarca
# sau cade primeste, langa motiv (lista pluginurilor care nu se pot deschide, pe televizor si in web) si in mesajul erorii,
# drumul spre Media Center; numai cand cardul Media Center se vede in Aplicatii (instalat sau in feedul modelului).
_PLUGIN_KODI = re.compile(r"(?i)kodi")


def sugestieMediaCenter(nume, cale=""):
	"""Randul care trimite la Media Center din Aplicatii pentru un plugin Kodi strain care nu merge; "" cand nu se
	potriveste (alt fel de plugin, Media Center al nostru, card nevazut pe acest model). Nu arunca."""
	try:
		text = "%s %s" % (nume or "", cale or "")
		if not _PLUGIN_KODI.search(text) or "HdsMediaCenter" in text:
			return ""
		if (nume or "") in set(c.split("/")[-1] for c in PLUGINURI_IMAGINE):
			return ""
		from Components import HdsAplicatii as A
		card = None
		for x in A.MAGAZIN_IMAGINE:
			if x.get("id") == "media-center":
				card = A.magazinBun(x)
				break
		if card is None:
			return ""
		catalog = None
		try:
			from Components import HdsExtensiiLucru as L
			catalog = L.catalogLaZi()   # numai catalogul tinut minte; listele opkg nu se citesc pe firul interfetei
		except Exception:
			pass
		if A.stareMagazin(card, catalog) not in (A.INSTALAT, A.ACTUALIZARE, A.DISPONIBIL):
			return ""
		return _("Media Center (Kodi) is already in the image: %s.") % " > ".join((_("Aplicații"), "Media Center"))
	except Exception:
		return ""


def sugestie(nume, cale=""):
	"""Drumul spre ce are imaginea in locul pluginului strain care nu merge (VPN-ul, Media Center); "" daca nu e cazul."""
	return sugestieVpn(nume, cale) or sugestieMediaCenter(nume, cale)


def textTraducere(nume, tradus):
	"""TRD6: mesajul de dupa traducerea ceruta de o eroare python2 la rulare."""
	if tradus:
		return _("Imaginea a tradus pluginul extern %s din Python 2. Deschide-l din nou.") % nume
	return _("Imaginea nu a putut traduce singură pluginul extern %s din Python 2. Echipa HD Satelit are datele erorii.") % nume


def anuntaTraducere(nume, tradus):
	"""TRD6: din Components/HdsPython2Traducere.py (pe firul interfetei, la citirea listei), dupa traducerea ceruta de o eroare
	python2 la rulare: mesajul pentru om, aratat de ceasul mesajelor (dupaEroare). Nu arunca."""
	try:
		_anunturiTraducere.append((nume, bool(tradus)))
		_jurnal("pluginul extern %s: %s" % (nume, "tradus din Python 2 dupa eroare" if tradus else "netradus dupa eroare"))
		_programeaza()
	except Exception as e:
		_jurnal("mesajul traducerii pentru %s: %r" % (nume, e))


def _sesiune():
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance.session if InfoBar.instance is not None else None
	except Exception:
		return None


def _programeaza():
	"""Dupa ce C++ termina apelul: ecranul ramas pe jumatate, apoi mesajele care asteapta raspunsul serverului."""
	if _coadaOprita[0]:
		return
	if _ceas[0] is None:
		from enigma import eTimer
		t = eTimer()
		t.callback.append(dupaEroare)
		_ceas[0] = t
	_ceas[0].start(0, True)


def dupaEroare(sesiune=None, mono=None):
	"""Ceasul de pe firul enigma2. True daca mai are de asteptat (ceasul porneste din nou)."""
	if _coadaOprita[0]:
		return False
	sesiune = sesiune or _sesiune()
	if _deInchis[0]:
		_deInchis[0] = False
		if sesiune is not None:
			try:
				inchideEcranPeJumatate(sesiune)
			except Exception as e:
				_jurnal("ecranul ramas pe jumatate: %r" % (e,))
	mono = time.monotonic() if mono is None else mono
	for a in list(_asteptari):
		lucru = a["lucru"]
		if a["arata"] and (lucru.gata or mono >= a["termen"]):
			a["arata"] = False
			primit = lucru.gata and lucru.ok is True
			try:
				if sesiune is not None:
					from Screens import HdsAnuntRetea
					HdsAnuntRetea.arata(sesiune, textMesaj(a["nume"], a["cauza"], primit), "", DURATA_MESAJ_MS)
					_jurnal("mesajul pentru %s pe ecran (%s)" % (a["nume"], "raportul primit" if primit else
						"fara raspuns de la server"))
			except Exception as e:
				_jurnal("mesajul pentru %s: %r" % (a["nume"], e))
		if not a["arata"] and lucru.gata:
			_asteptari.remove(a)
			if lucru.in_coada:
				try:
					_pornesteCeasCoada()
				except Exception as e:
					_jurnal("coada rapoartelor: %r" % (e,))
	# TRD6: mesajul de dupa traducere vine dupa mesajul erorii aceluiasi plugin, nu inaintea lui
	in_asteptare = set(a["nume"] for a in _asteptari if a["arata"])
	for anunt in list(_anunturiTraducere):
		nume, tradus = anunt
		if nume in in_asteptare:
			continue
		_anunturiTraducere.remove(anunt)
		try:
			if sesiune is not None:
				from Screens import HdsAnuntRetea
				HdsAnuntRetea.arata(sesiune, textTraducere(nume, tradus), "", DURATA_MESAJ_MS)
		except Exception as e:
			_jurnal("mesajul traducerii pentru %s: %r" % (nume, e))
	if (_asteptari or _anunturiTraducere) and _ceas[0] is not None:
		_ceas[0].start(PAS_CEAS_MS, True)
	return bool(_asteptari or _anunturiTraducere)


def inchideEcranPeJumatate(sesiune):
	"""Ecranul curent a cazut cand pornea (semnul pus de Session.open): se inchide, omul ramane in cel de dinainte.
	True daca s-a inchis."""
	ecran = getattr(sesiune, "current_dialog", None)
	if ecran is None or not getattr(ecran, "hdsDeschidereEsuata", False):
		return False
	ecran.hdsDeschidereEsuata = False
	if not getattr(sesiune, "in_exec", False):
		return False
	_jurnal("ecranul %s a cazut cand pornea: se inchide" % ecran.__class__.__name__)
	sesiune.close(ecran)
	return True
