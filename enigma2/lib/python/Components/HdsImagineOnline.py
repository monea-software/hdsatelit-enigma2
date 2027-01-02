# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImagineOnline.py: complete receiver image, taken from the internet directly to the stick, with a single press.
# The window is Screens/HdsImagineOnline.py, web page HdsWebControl/imagine_online_web.py; both read and start
# everything from here (one state, one job at a time). The same file works in the bridge package on old images
# (0.6.x), where it stays in a plugin, next to MediuImagine.py and HdsReinstalare.py (hence _module and _mediu).
#
# The path, only after "Yes" (or alone in standby):
#   1. image list: <server>/feed/<channel>/imagini.json, received only with imagini.json.sig next to it, verified on
#      received bytes with feed keys (Components/HdsSemnatura.py, purpose of imagini.json). Model is machinebuild=
#      from /etc/hdsatelit-model; chosen version is the highest, only newer than current;
#   2. location: tinta_scriere reads /proc/cmdline. Only the location from which the image runs is written, explicitly given
#      to the writing program. From 0.7.7 and the multi-boot stick location and kexec locations, as "New image from stick"
#      (HdsSoftwareUpdate.tintaScrierii). From a disk without multi-boot or from an unknown layout it is not written;
#   3. download to stick (hdsatelit/imagine-noua/<file>.partial), with resume (Range). Without stick (MIG0312A, 03.12.2026) only in
#      safe internal location (Tools/MediuImagine, INTERNAL LOCATION: entire userdata partition, outside written location), only
#      at "Yes" (never from standby) and only for an image that knows how to take the copy from there at first boot
#      ("loc_intern": true in signed list). Without either or with little space it does not start;
#   4. file is read back from stick (cache cleared), larger or with different sum = deleted and stop; then the
#      four package files in the clean folder, model mark and sums in it (Components/HdsPazaModel.py);
#   5. complete copy to stick (Components/HdsCopieSetari.fa_copia), re-read; a failed copy stops everything. At first
#      boot HdsCopieSetari.pornire puts it back from enigma2.sh, without questions;
#   6. simulation, with same arguments; result must name exactly the files and location. Just before
#      writing: recordings, environment, mark, unchanged files, location;
#   7. writing, in a new session: init 4 stops the entire enigma2.sh process group. Program restarts itself.
#   8. at the next startup, the version and location are compared with those written on the stick before (scriere.json); from MIG0312A
#      and the written base (version= from /etc/hdsatelit-model) with the version of the written image, so a write failed on a bridge
#      (where enigma2 already shows 0.8.0) does not pass as good. The identity of the copy made at step 5 also remains there, so the
#      first startup chooses it exactly.
# Any mismatch means stop without writing, with a simple message; the remaining download resumes from where it left off.
#
# STEP (MIG0312A, 03.12.2026): the new base is a mandatory step. The image is chosen against the WRITTEN BASE, not
# against the running version (on bridges enigma2 is already 0.8.0 over a 0.7.x base): an image from an x.y line newer than the written
# base is a step, the next line is chosen (the smallest newer one), and in it the newest version; the step beats the feed offer
# (packages do not change the base) and is applied only at "Yes", never alone from standby. On receivers with NAND memory (the menu does
# not write their archives) the refusal comes before the download (motiv_forma), with the path from the site; Vu+ 4K remains as before
# (archive is downloaded to the stick and stays there, with a message). Where the image cannot be installed from the menu
# (treapta_fara_meniu), the window alone does not propose the step, but the version from the feed, as before.
#
# KERNEL STEP (PUB2112A, 22.12.2026): packages do not change the kernel or the board driver. Where the whole image has newer ones (4 ZGEMMA
# builds: 4.4.35 -> 4.4.176), its entry in the signed list says "nucleu"; a receiver that already runs this version from packages, over
# another kernel, gets the image as a step of the same kind: the written base is brought up to date, only at "Yes". With NAND memory the
# window says so and shows the way by stick.
#
# The mark and sums remain even after the signed list: the list says what the server published, the mark says the package
# belongs to this receiver. The file imports nothing from enigma at load (PC tests: tests/test_imagine_online_*.py).
#
# Other teams' images: no name or address stays here. A plugin gives them with inregistreaza_imagini (see there) and removes them with
# scoate_imagini. They are shown only when the user enters the menu window or the web page, in a section of theirs, with the "Unverified"
# status; they do not appear alone and are never installed from standby. After OK comes the warning, with "No" chosen. From the guard
# remain: only on the stick, the running location, the complete copy, the strict simulation. What cannot be requested from them:
# the model mark and the sums in it; a sum given by the plugin is verified, and a mark found in the archive is respected.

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
except ImportError:  # Python 2 (old tests)
	from urllib2 import Request, urlopen, HTTPError, URLError, build_opener, HTTPRedirectHandler
	from urlparse import urlsplit
	from httplib import HTTPException


def N_(text):
	"""Mark a text for xgettext (--keyword=N_) without translating it now."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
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
# Vu+ 4K archives: kernel_auto.bin is normalized by model gate and location.
NUME_NUCLEU_VUPLUS = "kernel_auto.bin"
# Zgemma H9 family archives (h9se/, h9combo/, h9combose/) have kernel in uImage; received only with our mark in
# same folder, under kernel.bin key (PUB0512C, 05.12.2026)
NUME_NUCLEU_UIMAGE = "uImage"
# archives of receivers with NAND memory from site (MIG0312A): menu does not write them, they remain on stick (_nume_din_zip)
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

# what can be told to user; one line each, no technical words
T_DA = N_("Da, actualizează")
T_NU = N_("Nu acum")
T_IMAGINE = N_("Există o imagine nouă pentru receptorul tău: %s. Acum ai %s. O instalez acum? Canalele și setările tale rămân.")
T_VERSIUNE = N_("Există o versiune nouă pentru receptorul tău: %s. Acum ai %s. O instalez acum? Canalele și setările tale rămân.")
# IMN0512A (05.12.2026): step on a bridge. Menus (packages) already show offered version, and "Now you have 0.7.1" alone seemed
# an older image (that's what our support agent also thought). Top phrase says what new image writes; below, why menus
# show something else. On web page the two stand one after another.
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
# Vu+ archive refused by gate remains on stick, and user finds out what must be checked.
T_VUPLUS_PE_STICK = N_("Imaginea nouă este pe stick, în dosarul %s. Nu s-a instalat nimic.")
T_VUPLUS = N_("Modelul sau locul de instalare nu a putut fi confirmat. Pornește imaginea din locul pe care vrei să îl "
	"înlocuiești și verifică din nou. Pentru o copie completă veche, fă o copie nouă din Copia completă a imaginii.")
T_STICK_STRICAT = N_("Stickul a fost scos sau are o eroare. Nu s-a instalat nimic.")
T_FARA_COPIE = N_("Copia setărilor nu s-a putut face pe stick. Nu s-a instalat nimic.")
T_SIMULARE = N_("Verificarea de dinainte de instalare n-a ieșit bine. Nu s-a instalat nimic.")
T_OPRIT = N_("Oprit. Nu s-a instalat nimic. Dacă apeși din nou, descărcarea continuă de unde a rămas.")
T_NESCRIS = N_("Imaginea nouă nu s-a instalat. Receptorul a rămas pe %s.")
# IMN0512A (06.12.2026): on a bridge menus (About) already show new version, so "remained on 0.7.7" alone contradicts them
T_NESCRIS_PUNTE = N_("Imaginea nouă nu s-a instalat și nu s-a schimbat nimic: imaginea de bază a rămas %(baza)s, iar meniurile tot %(meniu)s.")
# MIG0312A: without stick, in safe internal location (receiver memory, outside written location)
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
# ID of the expected copy, when after a successful write the copy was not on any USB stick (in the restore folder, to persist
# after reboot); searched at every VERIFICARE_COPIE_MS until the stick appears.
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

# search results
NECAUTAT, LA_ZI, OFERTA, LOC_STRAIN, FARA_RETEA, FARA_RASPUNS, NESEMNATA, EROARE = (
	"necautat", "la-zi", "oferta", "loc-strain", "fara-retea", "fara-raspuns", "nesemnata", "eroare")

# Receiver root (probes return a fake receiver) and server address.
RADACINA = None
# Window (the plugin places it in the bridge, otherwise Screens/HdsImagineOnline.py).
ECRAN = None
PAZA_PROPRIE = False
# The image has its own feed (starts(session, cu_feed=True)): the search reads the feed's stare.json and chooses
# between the full image and the feed update (alege_oferta); remains False in the 0.6.x bridge.
CU_FEED = False


def _rad():
	return RADACINA or "/"


def _langa(nume):
	"""Module `nume`, from the file next to this one (bridge) or from the neighboring Tools folder (PC tests)."""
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
	"""Components/<name>; on PC, the module from the same folder."""
	try:
		return __import__("Components." + nume, fromlist=[nume])
	except ImportError:
		return __import__(nume)


def _paza():
	"""Components/HdsPazaModel; in the bridge, the copy brought by it: new image markers have fields that the old guard doesn't recognize,
	and an old guard would refuse them uselessly."""
	return _langa("HdsPazaModel") if PAZA_PROPRIE else _modul("HdsPazaModel")


def _mediu():
	"""Tools/MediuImagine; on images without stick name guard (the bridge), the copy next to this file."""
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
	"""A line in the log from the internal memory logs folder (short text only, no images). Do not discard."""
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


# ---------------------------------------------------------------- versions and dates

def compara(a, b):
	return _modul("HdsPachete").compara_versiuni(a, b)


def text_data(data):
	"""“2026-11-04” or “04.11.2026” -> “4 November 2026”, with the month in the receiver's language; "" when it has no format."""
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
	"""(year, month, day) from a date like “2026-11-27”, “27.11.2026” or “20261205” (imagebuild=), for comparison; None when it
	has no format."""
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
	"""Build date of the running packages: imagebuild= from /etc/image-version (the enigma2-hdsatelit package file, therefore
	of the running version, NOT the written base), as “2026-12-05”; "" when unknown."""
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
	"""IMN0512A (05.12.2026): "" when the chosen image can be offered, otherwise the reason (for the log). Last check after
	alege_imaginea, by version and, where possible, by build date:
	- never an image that is not newer than the written base image (version= from /etc/hdsatelit-model);
	- outside the step, never one that is not newer than the running version (enigma2-hdsatelit package);
	- the same version is only allowed if "forced" on the test channel, and even then, never an archive built before the
	  running packages (archive date from the list vs imagebuild= from /etc/image-version). The written
	base has no build date on the receiver (hdsatelit-model only has version=; date_versiuni is the publication date, and archives
	are made a day before: sf8008 0.8.0 from 27.11, version from 28.11), so only the version decides against the base.
	For a newer version, the date stops nothing: two versions often come out on the same day (0.7.1 and 0.7.2, 08.11). The bridge
	step (packages already show the version offered over an old base) remains: it writes the base up to date, so it compares only
	with the written base (coordinator's decision, 05.12.2026 23:06)."""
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
	"""Version date from the image log (/usr/share/enigma2/jurnal-versiuni.json); "" when not there."""
	try:
		with open(os.path.join(rad or _rad(), "usr/share/enigma2/jurnal-versiuni.json"), "r", encoding="utf-8") as f:
			for v in json.load(f).get("versiuni") or []:
				if v.get("versiune") == versiune:
					return v.get("data") or ""
	except (IOError, OSError, ValueError, AttributeError):
		pass
	return ""


def versiunea_acum(rad=None):
	"""The currently running version (of the enigma2-hdsatelit package), otherwise the written image."""
	i = _modul("HdsActualizari").imaginea(rad or _rad())
	return i.get("versiune") or i.get("baza") or ""


def _baza_scrisa(rad=None):
	"""Written base (version= from /etc/hdsatelit-model, HdsActualizari.imaginea), "" when unknown (bridge on 0.6.x without
	it: then the choice remains as before, against the running version)."""
	try:
		return _modul("HdsActualizari").imaginea(rad or _rad()).get("baza") or ""
	except Exception:
		return ""


def masina_acum(rad=None):
	"""machinebuild= from model rules: the only good source (/etc/hostname and SystemInfo fall back to old names)."""
	reguli = _paza().citesteReguli(rad or _rad()) or {}
	m = reguli.get("machinebuild") or ""
	return m if _RX_MASINA.match(m) else ""


# ---------------------------------------------------------------- signed list

def adresa_lista(canal):
	return "%s/feed/%s/%s" % (SERVER, canal if canal in ("proba", "public") else "public", NUME_LISTA)


def valideaza_lista(d):
	"""List of errors of a signed list (empty = good); same rules as unelte/stb/fa_lista_imagini.py."""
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
	"""(body, None) or (None, code): code = FARA_RASPUNS or EROARE. GET only; no passwords in messages."""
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
	"""(list, None) or (None, code). The list passes only with a good signature, verified on the received bytes. A signature
	that does not match is requested again, along with the list: publication can change between the two requests."""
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
	""""New version" offer from the feed's stare.json, or None: only a version that installs from the menu (without
	imagine_noua, on the receiver base, on its channel) and is newer than the running one. baza_feed: base from feed addresses
	(0.7.9, UNF9: different from the receiver's only on a unique feed, HdsActualizari.motiv_baza)."""
	if not isinstance(stare, dict) or not isinstance(img, dict) or not img.get("versiune"):
		return None
	if stare.get("imagine_noua") or \
			_modul("HdsActualizari").motiv_baza(stare, baza_feed or img.get("baza"), img.get("baza")) == "baza":
		return None
	if stare.get("canal") and stare.get("canal") != canal:
		return None
	A = _modul("HdsActualizari")
	# ZGO9 (0.8.0): version for the receiver architecture (a model left out does not receive the offer).
	pe_model = getattr(A, "versiunea_receptorului", None)
	v = pe_model(stare, img.get("arhitecturi")) if pe_model else A.versiunea_starii(stare)
	if not v or compara(v, img["versiune"]) <= 0:
		return None
	return {"fel": "feed", "versiune": v, "data": stare.get("data") or "", "acum": img["versiune"],
		"data_acum": data_din_jurnal(img["versiune"], rad)}


def _baza(versiune):
	"""Base of a version: first two parts ("0.7.2" -> "0.7"), like HdsCopieSetari.baza_versiunii; "" when it has no format."""
	parti = u"%s" % (versiune or "")
	parti = parti.split(".")
	return ".".join(parti[:2]) if len(parti) >= 3 and all(p.isdigit() for p in parti[:3]) else ""


def _linie(versiune):
	"""(x, y) of a version x.y.z (or x.y.z.w), as numbers; None when it has no format."""
	m = re.match(r"^([0-9]{1,3})\.([0-9]{1,3})\.[0-9]{1,3}(?:\.[0-9]{1,3})?\Z", u"%s" % (versiune or ""))
	return (int(m.group(1)), int(m.group(2))) if m else None


def nucleu_acum(rad=None):
	"""Version of the running kernel ("4.4.35"), "" when unknown."""
	try:
		with open(os.path.join(rad or _rad(), "proc/sys/kernel/osrelease"), "r", encoding="ascii", errors="replace") as f:
			return f.read(128).strip()
	except (IOError, OSError):
		return ""


def alege_oferta(imagine, feed):
	"""Between the full image and the feed update. The feed, when it brings at least the same version: puts only the
	packages, without a stick and without a clean install, so settings and plugins remain in place. Full image only when it
	is newer than what the feed provides (a new base) or when the feed has nothing. (09.11.2026, darog69: 0.7.2 was also in
	the feed, but the window performed a clean install and settings were lost.) The step (a new base compared to the written base,
	MIG0312A) beats the feed anyway: packages do not change the written base. The kernel step ("nucleu" in the offer) waits for the feed."""
	if imagine and imagine.get("treapta") and not (imagine.get("nucleu") and feed):
		return imagine
	if feed and (not imagine or compara(feed["versiune"], imagine["versiune"]) >= 0):
		return feed
	return imagine


def alege_imaginea(lista, masina, acum, canal="public", baza="", nucleu=""):
	"""Newest image of model `masina`, only newer than `acum`; None when there isn't one. "force" (a test on the test
	channel) also allows the same version; on the public channel it means nothing. STEP
	(MIG0312A): `baza` is the written base (version= from /etc/hdsatelit-model). When the list has images of the model on an x.y
	line newer than the written base, the next line is chosen (the smallest newer one), and in it the newest version,
	whatever the running version is (on bridges enigma2 already shows the new line); returns a copy of the entry, with "step":
	True. This way the intermediate base is not skipped when there will be two new bases in the list."""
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
				# at the same version, the entry that knows the internal location ("loc_intern": rebuilt image) beats the old one.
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
	if alese is None and acum and nucleu:
		for x in imagini:
			# written whole, the image already has its kernel: then the base is this version (garda_imagine refuses it anyway)
			if x.get("nucleu") and x["nucleu"] != nucleu and compara(x["versiune"], acum) == 0 and baza and compara(x["versiune"], baza) > 0:
				return dict(x, treapta="nucleu")
	return alese


# ---------------------------------------------------------------- other teams' images (provided by a plugin)

_STRAINE = {}


def motiv_forma(rad=None):
	"""Human-readable text, before download, when this receiver's archives are not written from the menu: NAND memory (Vu+ Solo SE and
	Duo2: kernel_cfe_auto.bin and root_cfe_auto.bin; ZGEMMA H8.2H Plus and H8 SE: rootfs.ubi). "" otherwise (and Vu+ 4K: there the
	archive is downloaded to the stick and remains, as before, MIG0312A)."""
	try:
		if (_paza().citesteReguli(rad or _rad()) or {}).get("stocare") == "nand":
			return _t(T_NAND)
	except Exception:
		pass
	return ""


def motiv_fara_buton(oferta, rad=None):
	"""The kernel step on a receiver whose archive the menu does not write: what the user can do, instead of the question."""
	return motiv_forma(rad) if (oferta or {}).get("nucleu") else ""


def treapta_fara_meniu(oferta, rad=None):
	"""True when the step does not have a verifiable plan on the receiver: NAND, model, or unknown location. Then the window alone does not
	propose it (it would remain at "Insert a stick" or a refusal), but the version from the feed, as before; from the menu the offer remains."""
	if not (oferta or {}).get("treapta"):
		return False
	if motiv_forma(rad):
		return not oferta.get("nucleu")			# the kernel step is shown there too, with the way by stick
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
	"""For plugins: list of images of a section, replaces what the section had. Called anytime, from the enigma2 thread;
	list remains until scoate_imagini or until interface restart, so the plugin provides it at every startup.
	`sectiune`: section title, already translated by the plugin (e.g., the one it shows).
	`imagini`: list of dicts: name
		the shown text, e.g., team and image name; mandatory version version text;
		mandatory address http:// or https://
		address of the .zip archive (with kernel.bin and rootfs.tar.bz2 in the same folder); mandatory model machinebuild,
		text or list (viper4kv20, sf8008); shown only on this model; mandatory sha256 archive checksum, 64
		hex digits; if provided, verified on stick; without it, nothing is verified size archive size in
		bytes; without it requested from server Returns how many
	entries it received; a bad one is set aside and written to the log. Empty list removes the section."""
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
	"""For plugins: removes a section (user stopped it); without section, all."""
	if sectiune is None:
		_STRAINE.clear()
	else:
		_STRAINE.pop(_curat(sectiune), None)


def imagini_straine(masina=None):
	"""Entries provided by plugins for this model, in the order of the sections."""
	masina = masina_acum() if masina is None else masina
	return [x for s in sorted(_STRAINE) for x in _STRAINE[s] if masina in x["modele"]]


def numele_strainei(x):
	return "%s %s" % (x["nume"], x["versiune"])


def text_avertisment_strain(x):
	"""The question at OK, with "No" chosen: same phrases as for others' images on the stick. The copy phrase stays after an empty line:
	there the question window has its own smaller lines, and the question remains visible even in languages with long phrases."""
	return "\n".join((_t(T_STRAINA) % numele_strainei(x), _t(T_STRAINA_MODEL), _t(T_STRAINA_INTREBARE))) + "\n\n" + _t(T_STRAINA_COPIE)


def marime_de_pe_server(adresa, deschide=None):
	"""Archive size reported by the server (HEAD), None when it doesn't report it."""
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


# ---------------------------------------------------------------- write location

def _camp(cmdline, cheie):
	for cuvant in (cmdline or "").split():
		if cuvant.startswith(cheie + "="):
			return cuvant[len(cheie) + 1:]
	return ""


def _refuz_loc(motiv):
	return {"bun": False, "motiv": motiv}


FELURI_PORNIRE_MULTIPLA = ("usb", "kexec", "kexec_usb")


def _loc_pornire_multipla(cmdline):
	"""Multi-boot location on the stick (STARTUP_5/6 on Ustym 4K PRO and SF8008: root=/dev/sda2 kernel=/dev/sda1) or a kexec
	location (Vu+ 4K, from memory or USB): same forms, same arguments, and same refusals as for "New image from stick"
	(Screens/HdsSoftwareUpdate.tintaScrierii, from 0.7.7; USI, 16.11.2026, space71 on SatFan). The kernel of the kexec
	location is the <location>/zImage file, as announced by the writing program. The 0.6.x bridge and probes without a screen
	do not have the function: then refusal, as before."""
	try:
		from Screens.HdsSoftwareUpdate import tintaScrierii
	except Exception as e:
		_jurnal("locul de pe stick sau kexec: fara tintaScrierii (%s)" % e)
		return _refuz_loc("stick")
	try:
		t = tintaScrierii(cmdline)
	except ValueError as e:
		r = _refuz_loc("stick sau kexec: %s" % e)
		# boot guard: at the kernel of a location booted with another's system, the user learns what happened (text) and the good location (help).
		d = getattr(e, "diagnostic", None) or {}
		if d.get("amestec"):
			r["text"], r["ajutor"] = d.get("motiv") or str(e), d.get("ajutor", "")
		return r
	if t.get("fel") not in FELURI_PORNIRE_MULTIPLA:
		return _refuz_loc("stick")
	return {"bun": True, "fel": t["fel"], "kernel": t["nucleu"], "radacina": t["radacina"], "subdosar": t["subdosar"],
		"loc": int(t["loc"] or 0), "argumente": t["argumente"].split()}


def text_loc(tinta=None):
	"""Text for the human when the writing location is not good: of the startup guard (kernel of a location started with another's system, then
	the good location), otherwise T_LOC_STRAIN, as before. Without `tinta` the current location is read."""
	t = citeste_tinta() if tinta is None else tinta
	text = " ".join(x for x in (t.get("text"), t.get("ajutor")) if x) or _t(T_LOC_STRAIN)
	if not t.get("bun") and t.get("motiv"):
		text += "\n" + _t("Etapa: %s. Motivul: %s.") % (t.get("pas") or "tinta_scriere", _curat(t["motiv"], 320))
	return text


def pe_tinta(tinta, dispozitiv, intern=False):
	"""True when `dispozitiv` (stick partition with package) is actually a partition being written to: kernel of the location on
	the stick (sda1 to STARTUP_5). Location root already refuses Tools/MediuImagine (same device as /). internal (MIG0312A):
	package stays in the safe internal location; on the userdata partition of a location in memory with subfolder only the location
	folder is written (-m<N>), and MediuImagine verified that the package is outside it."""
	def real(d):
		try:
			return os.path.normpath(os.path.realpath(d))
		except (OSError, ValueError):
			return d
	tinte = set(real(d) for d in (tinta.get("kernel"), tinta.get("radacina")) if d and d.startswith("/dev/"))
	if tinta.get("fel") == "kexec_usb" and tinta.get("subdosar"):
		# ASF0312A: the kexec location on the stick writes only the location folder; the package outside it, on the same partition, is
		# allowed by Tools/MediuImagine (KEXEC LOCATION ON STICK), and the one inside it is refused.
		tinte.discard(real(tinta.get("radacina") or ""))
	if intern and tinta.get("subdosar") and not tinta.get("fel") and tinta.get("loc"):
		tinte.discard(real(tinta.get("radacina") or ""))
	return bool(dispozitiv) and real(dispozitiv) in tinte


# LOCATION WITHOUT SUBFOLDER (MBW0912A, 09.12.2026; AS819, Amiko Viper 4K V40: on 08.12 the installation deleted images from other
# locations). On multi-boot chkroot (Viper 4K V20/V30/V40, Protek 4K X2, DM900/DM920, ET11000) /proc/cmdline has no rootsubdir;
# the initramfs mounts the system from <partition>/linuxrootfsN, and the location is seen only in /proc/self/mountinfo. Without -m,
# the writing program deletes the entire system partition. Here, as for "New image from stick"
# (Screens/HdsSoftwareUpdate, LOCATION WITHOUT rootsubdir), but without anything imported (the file also works in the bridge package):
#   - / from /linuxrootfsN of the partition in root=: only that location, -r<partition> -c<N> -m<N>; common kernel (-k) only when
#     the new image's is different (tinta_de_scris, after download) and never alone from standby;
#   - / at the root of the partition with other locations alongside, or unclear location: refusal (nothing written alone over the entire
#     partition; the "entire partition" choice is made only from Software Update, with its question);
#   - / at the root without other locations, or without mountinfo (PC probes): as before.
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
	"""(device, root field) of its / mount from <root>/proc/self/mountinfo (last one, without "rootfs": after switch_root the
	initial root remains under the real one); ("", "") when not understood; None when the file does not exist (not a receiver)."""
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
	"""Numbers of locations with an image (linuxrootfsN with etc) next to the image booted at the partition root; None on error."""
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
	"""Common kernel partition: kernel= (internal partition), "kernel" from blkdevparts or GPT partition "kernel"; "" otherwise."""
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
	"""Command line without rootsubdir (LOCATION WITHOUT SUBFOLDER): None = as before; otherwise chkroot target or refusal."""
	montare = _montare_radacina(rad)
	if montare is None:
		return None
	dev, sub = montare
	if dev and dev not in (radacina, "/dev/root") and dev.startswith(("/dev/sd", "/dev/mmcblk1", "/dev/nvme")):
		# the booted image sits on an external disk (DM900/DM920 reports: /dev/sda2 or /dev/mmcblk1p1 mounted over /):
		# like any boot from stick, without single write (text T_LOC_STRAIN).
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
	"""True when the partition starts exactly with the bytes of the new image kernel, False when it differs, None when they cannot
	be read. Read-only, in 1 MiB chunks."""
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
	"""Target with which the image from `dosar` is simulated and written -> (target, refusal text). At the chkroot location the
	common kernel (-k) is added only when the new image's is different, and never alone from standby; otherwise target unchanged."""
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
	"""Location from which the image runs, from /proc/cmdline and partitions given by the bootloader:
	{"good": True, "kernel", "root", "subdir", "location", "arguments"} or {"good": False, "reason"}. Written only here: kernel
	and root are given explicitly to the writing program, with -m<N> only when the system sits in the linuxrootfs<N>
	subfolder (without it the program refuses the given device). Only on partitions with expected names; with UUID or another
	subfolder name it is not written. Multi-boot location on the stick and kexec locations: _loc_pornire_multipla (and
	"type"); from a USB disk without multi-boot it is not written."""
	H = _paza()
	# XCB1712A: on the X-CYBER, a guest in the XC chain, the kernel and the slots are shared by every image: nothing is written
	if getattr(H, "oaspeteXC", None) and H.oaspeteXC(rad):
		_jurnal("oaspete in lantul XC (X-CYBER): scrierea imaginii oprita")
		return dict(_refuz_loc("oaspete XC"), text=H.textOaspeteXC())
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
		# MBW0912A: multi-boot chkroot (LOCATION WITHOUT SUBFOLDER).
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
		# DM900/920 and HD51 location 1 without subfolder: GPT, same real names as at
		# boot. Numbers from model rules are checked below, after confirming the names.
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
	"""True only if the running system sits exactly on the device from /proc/cmdline. An error means no."""
	try:
		return stat("/").st_dev == stat(tinta["radacina"]).st_rdev
	except (OSError, KeyError):
		return False


def citeste_tinta(rad=None, verifica_radacina=True):
	"""Current location, for this receiver."""
	rad = rad or _rad()
	try:
		with open(os.path.join(rad, "proc/cmdline")) as f:
			cmdline = f.read(8192)
	except (IOError, OSError, ValueError):
		return dict(_refuz_loc("/proc/cmdline"), pas="citeste_tinta/citire")
	tinta = tinta_scriere(cmdline, _paza().citesteReguli(rad), rad=rad)
	if not tinta.get("bun"):
		return dict(tinta, pas="citeste_tinta/tinta_scriere")
	if verifica_radacina:
		refuz = _paza().refuzLocScriere(tinta, rad)
		if refuz:
			return {"bun": False, "text": refuz, "loc_diferit": True}
	if tinta.get("bun") and verifica_radacina and not radacina_e_aceea(tinta, _STAT):
		return dict(_refuz_loc("sistemul nu ruleaza de pe dispozitivul din /proc/cmdline"), pas="citeste_tinta/radacina")
	if tinta.get("bun") and tinta.get("vuplus") and verifica_radacina and not _paza().radacinaVuplusConfirmata(
			dict(tinta, nucleu=tinta["kernel"]), rad):
		return dict(_refuz_loc("radacina sau nucleul Vu+ nu sunt dispozitivele confirmate"), pas="citeste_tinta/vuplus")
	return tinta


_STAT = os.stat

# Only the presentation can use a cached read. Writing re-reads the target on the worker.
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
	"""Mount point of the package chosen by the writing program, from the simulation output ("Found mountpoint for rootfs
	file: X", last line of this type); "" when it doesn't appear."""
	montari = [r.strip()[len(PREFIX_MONTARE_PROGRAM):].strip() for r in (iesire or "").splitlines()
		if r.strip().startswith(PREFIX_MONTARE_PROGRAM)]
	return posixpath.normpath(montari[-1]) if montari and montari[-1] else ""


def _sub(cale, punct):
	cale, punct = posixpath.normpath(cale), posixpath.normpath(punct)
	return punct == "/" or cale == punct or cale.startswith(punct + "/")


def cale_sub_montarea_programului(iesire, dosar, text_montari=None, stat=os.stat, realpath=os.path.realpath):
	"""IMN0512A (de0095, Octagon SF8008 Supreme, 05.12.2026): package path as seen by the writing program after it moves its
	root. The program takes as package mount the LAST mount from /proc/mounts of the same device and moves to the new root
	only /media and that mount. From 0.7.5 the disk manager mounts the stick twice (/run/media/<label>-sdX1 and a
	bind on /media/usb), and the media list (HdsImportSurse.media) keeps the first mount: with the package given on
	/run/media/..., after moving the program no longer sees it, stops before deletion (stop-without-archive patch) and
	restarts the receiver without writing anything. Returns: `dosar` when it is
	already under the mount found by the program (or the simulation doesn't say so); path under that mount when it is the
	same folder (same device and inode; a bind of another folder of the partition does not pass); None when not possible."""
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
	"""All mount points of the device on which `dosar` resides, in the order from /proc/mounts (for log)."""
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
	"""Simulation's own verification, from text (program writes "Successfully flashed" even when it writes nothing): exactly
	one kernel and one system, those from `dosar`, only location devices, location subfolder, no error and no sign that it would
	write elsewhere. Any other form means no. punct_intern (MIG0312A, package in safe internal location): program must
	have found the package mount right at that point (it takes the last one of the device) and not write without subfolder
	verification (then it would erase the whole partition)."""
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
		# IMN0512A: otherwise, after moving the root, the program no longer sees the package and reboots without writing.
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
		# as in "New image from stick" (HdsSoftwareUpdate._simulareLocPornireMultipla): it writes to the actual booted location.
		if ("Current rootfs is: %s" % tinta["radacina"]) not in randuri:
			return False
		if tinta["fel"] == "usb" and ("Flashing without rootSubDir check" not in randuri or
				any(r.startswith("Flashing multiboot partition") for r in randuri)):
			return False
		if tinta["fel"] != "usb" and "Kexec mode is: 1" not in randuri:
			return False
	if tinta.get("fel") == "chkroot" and ("Chkroot mode is: 1" not in randuri or "Force E2 stop: ENABLED" not in randuri or
			("Detected slot number from currentslotcode: %d" % tinta["loc"]) not in randuri):
		# MBW0912A: chkroot mode, with the current location being the actual written location (the program only erases linuxrootfsN).
		return False
	subdosare = [r[len("Current root sub dir is:"):].strip() for r in randuri if r.startswith("Current root sub dir is:")]
	if tinta["subdosar"]:
		return tinta["subdosar"] in subdosare and set(subdosare) == set([tinta["subdosar"]]) and \
			("Flashing multiboot partition %d" % tinta["loc"]) in randuri
	return not any(subdosare)


# ---------------------------------------------------------------- stick

def _montari():
	"""The text of /proc/mounts; the probes yield MOUNTS."""
	if MONTARI is not None:
		return MONTARI
	with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
		return f.read()


MONTARI = None


def e_pe_stick(cale):
	"""True only if `cale` is on a USB stick: neither internal memory, nor RAM, nor something unknown."""
	M = _mediu()
	permis, motiv, _dispozitiv, _punct = M.verificaMediuScriere(cale, textMontari=_montari(), stat=_STAT)
	return bool(permis) and motiv == M.PERMIS_USB


# ---------------------------------------------------------------- internal location (no stick, MIG0312A)

def _cmdline_aici():
	try:
		with open(os.path.join(_rad(), "proc/cmdline")) as f:
			return f.read(8192)
	except (IOError, OSError, ValueError):
		return ""


def _sys_block():
	return os.path.join(_rad(), "sys/class/block")


def loc_intern():
	"""The receiver's safe internal location (Tools/MediuImagine.locIntern), or None. Bridge on old images without function:
	None (without a stick it does not write, as before)."""
	M = _mediu()
	if not hasattr(M, "locIntern"):
		return None
	return M.locIntern(_cmdline_aici(), _sys_block())


def punct_intern():
	return getattr(_mediu(), "PUNCT_LOC_INTERN", None) if RADACINA is None else os.path.join(RADACINA, "media",
		"hds-loc-intern")


def e_intern(punct):
	"""True when `punct` is the internal location point (mounted from here)."""
	p = punct_intern()
	return bool(p) and bool(punct) and posixpath.normpath(punct) == posixpath.normpath(p)


def monteaza_intern(ruleaza=None):
	"""(point, None) or (None, reason): internal location partition mounted entirely at its point."""
	li = loc_intern()
	if not li:
		return None, "fara loc intern"
	M = _mediu()
	kw = {"punct": punct_intern(), "textMontari": _montari()}
	if ruleaza is not None:
		kw["ruleaza"] = ruleaza
	return M.monteazaLocIntern(li, **kw)


def demonteaza_intern(ruleaza=None):
	"""Unmounts the internal location (only ours). Do not throw."""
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
	"""True when `cale` is on a USB stick or in the safe internal location (MediuImagine, cuLocIntern)."""
	if e_pe_stick(cale):
		return True
	M = _mediu()
	try:
		permis, motiv, _d, _p = M.verificaMediuScriere(cale, textMontari=_montari(), stat=_STAT, cmdline=_cmdline_aici(),
			sysBlock=_sys_block(), cuLocIntern=True)
	except TypeError:
		# Old MediuImagine (bridge): without the internal location.
		return False
	return bool(permis) and motiv == getattr(M, "PERMIS_INTERN", None)


def loc_liber(dosar):
	try:
		s = os.statvfs(dosar)
	except (AttributeError, OSError):
		return None
	return s.f_bavail * s.f_frsize


def loc_necesar(imagine):
	"""Archive, the package extracted from it (like the archive: files are already compressed) and the copy, with backup."""
	return 2 * imagine["marime"] + REZERVA_LOC


def stickuri(rad=None):
	"""Media mounted for the image: stick or HDD, with the same protection against the system being overwritten."""
	C = _modul("HdsCopieSetari")
	rez = []
	for m in C.medii(rad or _rad()):
		if m.get("fel") in ("stick", "disc") and e_pe_stick(m["punct"]):
			rez.append((m["punct"], loc_liber(m["punct"])))
	# Manually created mounts do not necessarily appear in the disk manager list.
	if not os.environ.get("HDS_COPIE_MEDII") and "HDS_COPIE_MEDII" not in os.environ:
		for _dispozitiv, punct, _tip in _mediu().citesteMontari(_montari()):
			if punct not in [p for p, _liber in rez] and e_pe_stick(punct):
				rez.append((punct, loc_liber(punct)))
	return rez


def arhiva_locala(imagine, punct):
	"""Archive already retrieved on the chosen medium, including from the old menu. The checksum is requested anyway before extraction."""
	for dosar in (DOSAR_PE_STICK, "", "images", "downloaded_images", "imagebackups"):
		cale = os.path.join(punct, dosar, imagine["fisier"])
		if os.path.isfile(cale) and os.path.getsize(cale) == imagine["marime"]:
			return cale
	return None


def arhiva_montata(imagine):
	"""Searches for the same archive on other mounted media, including a network location. It is copied to the safe medium."""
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
	"""Removes archives retrieved from here for other versions and the clean folder from the stick; leaves the working archive."""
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


# on the same partition ("same" form) the new system is unpacked next to the archive, the extracted package and copy: the unpacked rootfs
# is counted as at most that many times the archive (bz2 on image systems: ~3x), without the space freed by the old system.
DESFACUT_ORI_ARHIVA = 4


def loc_necesar_intern(imagine, li=None):
	"""Space required in the receiver's memory: like on the stick, plus the new system unpacked when it is the actual written partition."""
	n = loc_necesar(imagine)
	if (li or {}).get("fel") == "aceeasi":
		n += DESFACUT_ORI_ARHIVA * imagine["marime"]
	return n


def _alege_intern(imagine, text_fara):
	"""Safe internal location, when there is no good stick (MIG0312A): (point, None) or (None, human-readable text). Only for an image from
	the signed list that knows how to take the copy from there at the first boot ("loc_intern": true): the written image is the one that
	searches for the copy and scriere.json; an older one would leave them unused and settings would be lost."""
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
	"""(point, None) or (None, human-readable text): the stick with the most space; the archive started from it counts as space.
	Without a good stick, the safe internal location (_alege_intern), only when intern_voie (at "Yes", not from standby)."""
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
	"""(reason, path): moves the unsafe mount and keeps a good path, including when the media list provides the physical path."""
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


# ---------------------------------------------------------------- download, with resume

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
	"""(start, total) from "bytes 100-199/1000"; (None, None) when it does not have the form."""
	m = re.match(r"^bytes ([0-9]+)-[0-9]+/([0-9]+)$", (antet or "").strip())
	return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def descarca(imagine, dosar, credentiale=None, progres=None, oprit=None, deschide=None, timp=TIMP_DESCARCARE,
		pauza=PAUZA_INCERCARE_S, dormi=time.sleep):
	"""Downloads the archive to <folder>/<file>.partial, resuming from where it left off. Returns (path, None), with the file ready,
	not yet re-read, or (None, code): code = network (connection dropped too many times, .partial remains), missing (404),
	location, stick, size or stopped. At 200 on a Range request it starts from zero; at 416 the started file is deleted."""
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
						# socket.timeout and network drops are caught below; a failed write means the stick.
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
	"""The file is removed from system memory so that the next read comes directly from the stick."""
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
	"""Read from medium, with progress and timeout including for fsync/open/read blocked in the kernel. The separate
	process can be stopped without keeping the interface worker busy. Does not write to the receiver or the archive."""
	# Enigma2 incorporates Python; sys.executable is not necessarily the Python interpreter.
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
	"""{name from NUME_PACHET: real name from archive}: folder that has both the kernel, and the system, and the marker. Public archives
	keep it in the folder that Maintenance Mode looks for (amiko/viper4kv20, octagon/sf8008) or in e2/update; with multiple folders
	the first one is taken, and the marker and checksums decide anyway if it is the right one. Others' images have no marker: kernel
	and system end up there, with e2/update first. Vu+ 4K archives (vuplus/<model>/kernel_auto.bin, without kernel.bin in the
	same folder): kernel is kernel_auto.bin, given under the kernel.bin key, and the vuplus key says this (scoate_pachetul)."""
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
		# MIG0312A: archive of a receiver with NAND memory (Vu+ Solo SE and Duo2: kernel_cfe_auto.bin and root_cfe_auto.bin; ZGEMMA
		# H8.2H Plus and H8 SE: rootfs.ubi), which the menu does not write: it remains on the stick, like Vu+ 4K archives.
		return {"fara_meniu": True}
	if masina and re.fullmatch(r"vu[a-z0-9]+", masina):
		# Archives for two models can contain the same file names, including without a marker. The
		# Vu+ form uses vuplus/<machinebuild without vu prefix>, like the export of its own copy.
		bune = [d for d in bune if not dosare[d].get("vuplus") or
			[dpart for dpart in d.split("/") if dpart][-2:] == ["vuplus", masina[2:]]]
	if not cu_marcaj:
		bune.sort(key=lambda d: 0 if d == "/".join(SUBCALE_UPDATE) or d.endswith("/" + "/".join(SUBCALE_UPDATE)) else 1)
	return dosare[bune[0]] if bune else {}


class ArhivaVuplus(ValueError):
	"""Vu+ archive with unconfirmed model or location: it is not extracted and not deleted.
	nand=True (MIG0312A): archive of a receiver with NAND memory, which the menu does not write at all; likewise, it remains on the stick."""

	def __init__(self, text, nand=False):
		ValueError.__init__(self, text)
		self.nand = nand


def dosar_curat(punct):
	return os.path.join(punct, FOLDER_CURAT, *SUBCALE_UPDATE)


def scoate_pachetul(cale_zip, punct, oprit=None, cu_marcaj=True, masina=None):
	"""Only the four package files in the clean folder on the stick (emptied first). Returns the folder."""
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
	"""Marker relative to the receiver for the running location (HdsPazaModel.verificaPachetLoc: on Broadcom booted from another multiboot
	location, AX HD51 or Duo 4K Lite, the kernel and root are those of the booted location). An older protection, without it (bridge),
	checks strictly."""
	verifica = getattr(H, "verificaPachetLoc", None) or H.verificaPachet
	return verifica(text_marcaj, radacina=rad)


def verifica_pachetul(dosar, imagine, rad=None, oprit=None):
	"""(file signature, None) or (None, human-readable text): the marker for this receiver, the version and model are those from the signed
	list, the checksums from the marker, read from the stick."""
	H = _paza()
	text_marcaj = citeste_marcaj(dosar)
	straina = imagine.get("straina")
	if straina and text_marcaj is None:
		return H.semnFisiere(dosar), None
	cod, _text, marcaj = _verifica_marcajul(H, text_marcaj, rad or RADACINA)
	if cod != H.PACHET_BUN:
		_jurnal("marcajul: %s" % cod)
		if (marcaj or {}).get("machinebuild") in ("sx88v2", "spiderx4k") and _text:
			return None, _text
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


# ---------------------------------------------------------------- complete copy

def pluginuri_de_om(rad=None):
	"""Names of plugins added by the user (like Components/HdsReinstalare.pluginuri_puse_de_om, and on old images)."""
	try:
		R = _modul("HdsReinstalare")
		if not hasattr(R, "pluginuri_puse_de_om"):
			raise ImportError("HdsReinstalare")
	except ImportError:
		R = _langa("HdsReinstalare")
	return R.pluginuri_puse_de_om(rad or _rad())


def completeaza_pluginurile(dosar_copie, rad=None):
	"""A copy made by an old image does not have the pluginuri= row: it receives it here, so the new image can restore them."""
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
	"""(copy folder, None) or (None, reason): complete copy on the stick, then re-read from there file by file."""
	C = _modul("HdsCopieSetari")
	kw = {"fel": "automata"}
	if rad:
		kw["rad"] = rad
	# 0.7.4: plugins added from files, which are not in feeds, enter the copy with their package rebuilt (after the new image
	# is installed from the copy). The copy module from old images (bridge) does not know the parameter.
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
	# with restoration rules, not just md5: a copy that the first boot would refuse stops the write now.
	verifica = getattr(C, "verifica_punerea", None) or C.verifica_copia
	motiv = verifica(dosar)
	if motiv:
		sterge_copia_cazuta(punct, dosar, motiv)
		jurnal_dosare_mari(rad)
		return None, motiv
	return dosar, None


class MotivCopie(str):
	"""The reason for a failed copy shown to the user (copy messages, already translated)."""


def text_motiv_copie(motiv):
	"""The row under T_FARA_COPIE: the reason, when it is human-readable text (copy messages or a translated verification
	note, e.g., "setari.tar.gz is too large"); otherwise nothing. AS556: Lanus tried 5 times without knowing why."""
	if isinstance(motiv, MotivCopie) or getattr(motiv, "forma", None) is not None:
		return "\n" + str(motiv)
	return ""


def sterge_copia_cazuta(punct, dosar, motiv):
	"""The copy made, but refused by verification, does not remain on the stick (AS556: at Lanus 5 copies of 272 MB remained). Only a
	folder from hdsatelit/copii-setari of the chosen medium, never anything else."""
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
	"""In the log, the three largest folders or files from /etc/enigma2, to see what filled the copy."""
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


# ---------------------------------------------------------------- writing

def comanda_simulare(tinta, dosar):
	return [CALE_PROGRAM, "-n"] + tinta["argumente"] + [dosar]


def mediu_simulare():
	"""Simulation environment with the program window texts in the human language (error 1201: -n also shows its window over the
	interface, "Check only, nothing is written"). None when texts cannot be prepared (bridge without module, missing catalog):
	then the simulation starts as before, in English."""
	try:
		mediu = _modul("HdsTexteOfgwrite").scrieTexteOfgwrite()
	except Exception as e:
		_jurnal("textele programului de instalare (simularea): %s" % e)
		return None
	return mediu if mediu and mediu.get("OFGWRITE_TEXTS") else None


def simuleaza(tinta, dosar, ruleaza=None):
	"""Simulation output (-n: writes nothing), with the same arguments as the write. Window texts come through the environment,
	only when they exist (console output remains in English: simulare_buna reads it)."""
	kw = {}
	mediu = mediu_simulare()
	if mediu:
		kw["env"] = mediu
	p = (ruleaza or subprocess.run)(comanda_simulare(tinta, dosar), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
		stderr=subprocess.STDOUT, timeout=120, **kw)
	iesire = p.stdout
	return iesire.decode("utf-8", "replace") if isinstance(iesire, bytes) else (iesire or "")


def comanda_scriere(tinta, dosar):
	"""Write shell command. init 4 stops enigma2; if the program returns (did not write, did not reboot), the interface returns
	by itself, so the receiver does not remain with a black screen. It returns also when it goes on in the background (it
	becomes a daemon, code 0): the interface then started for a moment over the image being written (SCR0712A), so it waits
	until no ofgwrite_bin runs; a successful write ends with a restart of the receiver."""
	return ("sync; echo '[hds] init 4'; init 4; sleep 3; echo '[hds] pornesc scrierea'; %s; cod=$?; "
		"echo \"[hds] programul s-a intors, cod: $cod\"; sync; sleep 5; n=0; "
		"while [ $n -lt 1800 ] && pidof ofgwrite_bin >/dev/null 2>&1; do sleep 1; n=$((n + 1)); done; init 3") % " ".join(
		[shlex.quote(CALE_PROGRAM)] + [shlex.quote(a) for a in tinta["argumente"]] + [shlex.quote(dosar)])


def lanseaza(comanda, cale_jurnal, env_ofgwrite=None):
	"""Command, detached from this process, in a new session: init stops the entire process group of enigma2.sh when changing the
	level, and a command started simply with "&" dies along with enigma2 (the receiver remains with a black screen)."""
	with open(cale_jurnal, "wb") as jurnal:
		subprocess.Popen(["/bin/sh", "-c", comanda], stdin=subprocess.DEVNULL, stdout=jurnal, stderr=subprocess.STDOUT,
			close_fds=True, start_new_session=True, env=env_ofgwrite)


def scrie_semnul_scrierii(punct, imagine, tinta, din_standby=False, copie=None):
	"""What must be seen at the next boot; on the stick, because the root is being overwritten."""
	identitate = None
	if copie:
		C = _modul("HdsCopieSetari")
		d = C.citeste_descriere(copie)
		if d is None:
			raise IOError("copie fara descriere")
		# Also works with the copy module from old images, used by the bridge.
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
			# name and size: file time changes on FAT sticks upon remounting (2s step, time zone at boot).
			semn["arhiva_marime"] = os.stat(arhiva).st_size
	except (OSError, KeyError, TypeError):
		pass
	if not imagine.get("straina"):
		# MIG0312A: expected written base after write (image marker has version = version from list, verifica_pachetul).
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


MAX_JURNAL_SCRIERE = 16 * 1024
RX_COD_PROGRAM = re.compile(rb"\[hds\] programul s-a intors, cod: (-?[0-9]{1,3})(?![0-9])")


def jurnalul_scrierii(punct, maxim=MAX_JURNAL_SCRIERE):
	"""Return the launcher status and bounded writer output, including mount selection and final errors."""
	try:
		with open(os.path.join(punct, NUME_JURNAL_STICK), "rb") as f:
			# The parent can exit before pivot_root. Its status precedes the child's output.
			marime = f.seek(0, 2)
			f.seek(0)
			date = f.read(min(marime, 64 * 1024))
			if marime > len(date) + maxim:
				f.seek(marime - maxim)
				date += b"\n" + f.read(maxim)
			elif marime > len(date):
				date += f.read(maxim)
	except (IOError, OSError):
		return None, ""
	coduri = RX_COD_PROGRAM.findall(date)
	if len(date) > maxim:
		date = date[:maxim // 2] + b"\n[...]\n" + date[len(date) - maxim // 2:]
	text = date.decode("utf-8", "replace")
	text = "".join(c for c in text if c >= " " or c in "\n\t")
	return (int(coduri[-1]) if coduri else None), text.strip()


def verifica_dupa_scriere(punct, rad=None):
	"""After boot: None when there is no write to verify on the stick; otherwise {"bun", "scris", "din_standby", "acum"}. Bun =
	version is at least the written one and the receiver runs from the same location. Only the archive of this confirmed write is
	removed; archives of other writes and those necessary for a resume remain on the medium."""
	cale = os.path.join(dosar_imagine(punct), FIS_SCRIERE)
	try:
		with open(cale, "r", encoding="utf-8") as f:
			d = json.load(f)
	except (IOError, OSError, ValueError):
		return None
	if d.get("straina") and abs(time.time() - _intreg(d.get("cand"), 0)) > SEMN_STRAINA_VALABIL_S:
		# others' image started and this code has not run since then: the sign is old, it says nothing about the current image.
		_sterge(cale)
		return None
	acum = versiunea_acum(rad)
	tinta = citeste_tinta(rad, verifica_radacina=False)
	aceeasi = bool(tinta.get("bun")) and all(tinta.get(c) == d.get(c) for c in ("kernel", "radacina", "subdosar"))
	if not aceeasi and tinta.get("bun") and tinta.get("fel") == "chkroot" and not d.get("subdosar") and \
			tinta.get("subdosar") == "linuxrootfs1" and all(tinta.get(c) == d.get(c) for c in ("kernel", "radacina")):
		# MBW0912A: after writing the entire partition (image alone at root), the chkroot initramfs moves the image to linuxrootfs1
		# at the first boot (STARTUP with rootsubdir, without linuxrootfs1): same location, different layout.
		aceeasi = True
	# after others' image this code no longer runs: if it runs, it did not write.
	bun = not d.get("straina") and aceeasi and bool(acum) and compara(acum, u"%s" % d.get("versiune")) >= 0
	# Report the running base even when a different slot booted or the packages are older.
	baza = ""
	if re.match(r"^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z", u"%s" % (d.get("baza") or "")):
		baza = _baza_scrisa(rad)
		if baza != u"%s" % d.get("baza"):
			_jurnal("dupa scriere: baza scrisa %s, asteptata %s" % (baza or "?", d.get("baza")))
			bun = False
	cod, iesire = jurnalul_scrierii(punct)
	if iesire:
		_jurnal("dupa scriere: ofgwrite %s; jurnalul de pe stick:\n%s" % (
			"s-a intors cu codul %d (proces initial)" % cod if cod is not None else
			"fara cod (nu s-a intors sau jurnal incomplet)", iesire))
	elif not bun:
		_jurnal("dupa scriere: jurnalul programului de scriere lipseste de pe stick")
	if not bun:
		esecuri = scrieri_esuate(punct)
		cheie = cheia_scrierii(d, d)
		if cheie not in esecuri:
			esecuri.append(cheie)
			_modul("HdsCopieSetari")._scrie_atomic(os.path.join(dosar_imagine(punct), FIS_ESEC),
				json.dumps(esecuri).encode("utf-8"))
	_jurnal("dupa scriere: %s, tinta %s, baza %s, meniuri %s, acelasi loc: %s" % (
		"confirmata" if bun else "neconfirmata", d.get("versiune"), baza or "?", acum, aceeasi))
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
		# MIG0312A: the archive does not remain in the receiver's memory until the next update (on the stick it does); the settings copy remains,
		# it is small.
		curata_imaginile_vechi(punct)
	copie = d.get("copie") if isinstance(d.get("copie"), dict) else None
	return {"bun": bun, "scris": d.get("versiune"), "din_standby": bool(d.get("din_standby")), "acum": acum, "copie": copie,
		"ramas": baza or acum, "cod": cod}


def copie_gresita_la_pornire(rez, copie):
	"""True when the automatic restoration at the first boot (rezultat.json, "automat" reason) took a different copy than the
	one made just before the write (identity from scriere.json): e.g., an older copy from a disk mounted before the stick. Then
	the good copy is also requested (restaurare_ramasa). The result of a menu request is not touched, nor one without the
	copy name (it is not known what was restored)."""
	if not isinstance(rez, dict) or not isinstance(copie, dict) or rez.get("motiv") != "automat":
		return False
	pusa = rez.get("copie") if isinstance(rez.get("copie"), dict) else {}
	nume = u"%s" % (pusa.get("nume") or "")
	# CCS2312A: that copy was tried first and is damaged; asking for it again would only end the good restore with an error
	if rez.get("copie_stricata") == copie.get("nume"):
		return False
	return bool(nume) and nume != u"%s" % (copie.get("nume") or "")


def restaurare_ramasa(copie, rad=None):
	"""After a good write, at session start: the copy made just before the write (identity from scriere.json) should have been restored
	by HdsCopieSetari.pornire, from enigma2.sh, before the interface. If nothing was restored there (the stick was mounted only
	after the 20-second wait, for example), there is no rezultat.json, nor the "gata" sign: the copy is requested now (the request
	is placed by enigma2.sh at the next interface start). Likewise when the first boot restored another copy
	(copie_gresita_la_pornire: an older one, from a medium mounted before the stick). ("ceruta", path), ("lipsa", None) when the
	copy is not on any medium, or ("", None) when there is nothing to do (the good copy ran, with or without success, or is
	already waiting)."""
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
	"""Identity of the expected copy (restaurare_ramasa found it missing), or None."""
	try:
		C = _modul("HdsCopieSetari")
		with open(os.path.join(C.dosar_restaurare(rad or _rad()), FIS_COPIE_ASTEPTATA), "r", encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else None
	except (IOError, OSError, ValueError, ImportError):
		return None


class _AsteptareCopie(object):
	"""Missing copy after a good write: at each VERIFICARE_COPIE_MS it is searched for again on the mounted sticks. When the stick
	appears, the copy is requested and the interface reboots itself when the receiver is free (not during a recording, a task, or an
	open question). The user just inserts the stick."""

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
		# restoration ran differently (from menu): there is nothing left to wait for.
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
	"""Interface reboot for the requested copy, like for fast update: only when TryQuitMainloop would not ask
	anything (no recording now or in 6 minutes, no background task, no other reboot question). True when it started
	or nothing more can be done from here; False = try again."""
	session = imagine_online.session
	if session is None:
		return True
	try:
		from Plugins.Extensions.HdsWebControl.actualizari_web import reporneste_rapid
		from Components.HdsRepornireHotarata import elibereaza
		rez = reporneste_rapid(lambda: session)(lambda *a: elibereaza())
	except Exception as e:
		_jurnal("repornirea pentru copie: %s" % e)
		from Screens.Standby import TryQuitMainloop
		session.open(TryQuitMainloop, 3)
		return True
	return rez not in ("inregistrare", "lucrare", "intrebare")


# ---------------------------------------------------------------- setting

def config_imagine():
	"""config.hds_imagine_online.standby: what puts itself in standby (full image, feed packages, both or
	nothing); default both."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigText
	if "hds_imagine_online" not in config.content.items:
		config.hds_imagine_online = ConfigSubsection()
		config.hds_imagine_online.standby = ConfigSelection(default="amandoua",
			choices=[(v, _t(t)) for v, t in VALORI_STANDBY])
	s = config.hds_imagine_online
	if "amanate" not in s.content.items:
		s.amanate = ConfigText(default="[]", fixed_size=False)
	return s


def _cheie_amanare(oferta):
	"""A No to the image of a version is not a No to its kernel step, seen only after the packages of that version."""
	return oferta["versiune"] + ("+nucleu" if oferta.get("nucleu") else "")


def oferta_amanata(oferta):
	"""Only the automatic image window, on explicitly refused versions."""
	if not oferta or oferta.get("fel") != "imagine" or not oferta.get("versiune"):
		return False
	try:
		versiuni = json.loads(config_imagine().amanate.value)
		return isinstance(versiuni, list) and _cheie_amanare(oferta) in versiuni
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
		if _cheie_amanare(oferta) not in versiuni:
			versiuni.append(_cheie_amanare(oferta))
		s.value = json.dumps(versiuni)
		s.save()
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("amanarea ferestrei: %s" % e)


def standby_voie(fel):
	"""type: "imagine" or "feed". Without setting (an error): no."""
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


# ---------------------------------------------------------------- recordings

def inregistrare_in_fereastra(session, secunde):
	"""True when something is recording now or starts in the next `secunde`. An error means yes: a write must not
	break a recording."""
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


# ---------------------------------------------------------------- task (once, for screen and web)

class ImagineOnline(object):
	"""Common state of the window and the web page. Methods run on the enigma2 thread; network and stick on separate threads,
	which write only step and progress (window and page read them in turn)."""

	def __init__(self):
		self.faza = "liber"     # liber | caut | lucrez | astept | model | scriu
		self.pas = ""
		self.progres = (0, 0)
		self.mesaj = ""
		self._mesaj_scriere = ""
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
		# IMN0512A: package path under the mount chosen by the write program (cale_sub_montarea_programului).
		self._dosar_program = None
		self._copie = None
		self._refa_copia = False
		self._punct = None
		self._tinta = None
		self._tinta_scris = None
		self._imagine = None
		self._modele = self._modele_acceptate = None
		self.intrebare_model = ""
		self._ceas = None
		self._legatura = None
		# the last search read the feed's stare.json and there was nothing newer there (no imagine_noua).
		self.feed_la_zi = False

	# ---- wires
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

	# ---- search
	def cauta(self, la_sfarsit=None):
		"""Reads the signed list and chooses the image; on images with their own feed (CU_FEED) it also reads the feed's stare.json, and
		when the feed brings the same version the offer is the update from the feed (alege_oferta). la_sfarsit() afterwards, on the
		enigma2 thread. False when it is another task."""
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
					# the image list was not read, but the feed has a new version: that is the offer.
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
		imagine = alege_imaginea(lista, masina, acum, canal, baza, nucleu_acum(rad)) if masina else None
		oferta_imagine = None
		date = lista.get("date_versiuni") or {}
		if imagine is not None:
			motiv = garda_imagine(imagine, baza, versiunea_noua, constructia_acum(rad), canal)
			if motiv:
				_jurnal("garda: nu ofer imaginea: %s" % motiv)
				imagine = None
		if imagine is not None:
			if imagine.get("treapta") and acum and baza and compara(acum, imagine["versiune"]) >= 0:
				# step on a bridge: the user sees the written base ("Now you have 0.7.4"), not the package version (still 0.8.0).
				acum = baza
			oferta_imagine = {"fel": "imagine", "imagine": imagine, "canal": canal, "versiune": imagine["versiune"],
				"data": imagine.get("data") or "", "acum": acum, "data_acum": date.get(acum) or data_din_jurnal(acum, rad)}
			if imagine.get("treapta"):
				oferta_imagine["treapta"] = True
				if imagine["treapta"] == "nucleu":
					oferta_imagine["nucleu"] = imagine["nucleu"]
				if not versiunea_noua or compara(versiunea_noua, imagine["versiune"]) >= 0:
					# a bridge (enigma2 already shows the offered version over an old base) or the running version is
					# unknown: then the step does not put itself in standby (_incearca_standby).
					oferta_imagine["punte"] = True
					if versiunea_noua and baza and acum == baza and versiunea_noua != baza:
						# IMN0512A: what the menus show (packages), so the window can say why the "base" differs from About.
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
		"""Versions for the step texts on the bridge (IMN0512A), or None when the offer is not a step on a bridge with known menus:
		there the menus already show the offered version and "Now you have" alone would seem like an older image."""
		if not o or o.get("fel") != "imagine" or not (o.get("treapta") and o.get("punte") and o.get("meniu")):
			return None
		return {"noua": versiune_cu_data(o["versiune"], o.get("data")), "baza": versiune_cu_data(o["acum"], o.get("data_acum")),
			"meniu": o["meniu"]}

	def text_oferta(self, oferta=None):
		"""Window phrase, with their versions and dates."""
		o = oferta or self.oferta
		if not o:
			return ""
		valori = self._valori_punte(o)
		if valori:
			return _t(T_IMAGINE_PUNTE) % valori
		noua, acum = versiune_cu_data(o["versiune"], o["data"]), versiune_cu_data(o["acum"], o["data_acum"])
		return _t(T_IMAGINE if o["fel"] == "imagine" else T_VERSIUNE) % (noua, acum)

	def explicatie_oferta(self, oferta=None):
		"""The line below the window phrase: only on bridge, why menus already show the offered version; "" otherwise."""
		valori = self._valori_punte(oferta or self.oferta)
		return _t(T_PUNTE_EXPLICA) % valori if valori else ""

	# ---- "Yes, update"
	def poate_porni(self, oferta=None, din_standby=False, _pregatire=False):
		"""("", stick point) or (reason text, None); prepares stick mounting when the name requires it. Without a stick, the safe
		internal location (MIG0312A), only when not in standby: writing without a stick does not start automatically there."""
		if self.ocupat() and not _pregatire:
			return _t(P_CAUT) if self.faza == "caut" else (self.pas or self.mesaj), None
		o = oferta or self.oferta
		if o and o.get("fel") == "feed":
			# feed update: without a stick and without a write location; only another update task stops it.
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
		"""A single "Yes": the whole way, until writing. `versiune` and `oferta`: what the human saw before Yes. False, with
		the message why, when it doesn't start; nothing changed."""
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
			# "Yes" to a version from the feed (window, menu, or web page): the usual update, which searches, installs, and
			# restarts the interface when the receiver is idle.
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
		"""Others' image (inregistreaza_imagini), only after warning: `confirmat` says the human chose Yes to it. Never from
		standby. False, with the message why, when it doesn't start; nothing changed."""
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
		"""Accepts a single Yes; disk, GPT, and mounting are checked on the worker."""
		imagine = dict(oferta["imagine"])
		self._mesaj_scriere = ""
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
		self._modele = self._modele_acceptate = None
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
		"""Top phrase while the task is running: others' image says what it is, otherwise the offer phrase."""
		i = self._imagine or {}
		if i.get("straina") and self.faza in ("lucrez", "astept", "scriu"):
			return _t(T_STRAINA) % numele_strainei(i)
		return self.text_oferta(oferta)

	def opreste(self):
		"""Red in the window, or web page: stops at the next chunk; the started file remains."""
		if self.faza == "model":
			return self.raspunde_model(self.intrebare_model, False)
		if self.faza in ("lucrez", "astept"):
			self._opreste = True
			if self.faza == "astept":
				self._gata(_t(T_OPRIT))
			return True
		return False

	def _t_loc(self, text_stick, text_intern):
		"""Step text for the chosen location: on stick, or in receiver memory (internal location, MIG0312A)."""
		return _t(text_intern if e_intern(self._punct) else text_stick)

	def _progres(self, n, total):
		self.progres = (n, total)
		self.pas = self._t_loc(P_DESCARC, P_DESCARC_INTERN) % (n * 100 // max(total, 1), n // (1024 * 1024),
			total // (1024 * 1024))

	def _drum_stick(self, imagine, punct, credentiale):
		"""On a separate thread: downloading, reading from stick, package, marker, and sums. Returns (folder, mark, text)."""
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
			# archive is good and remains on the stick (not downloaded again), but does not install from the menu.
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
		text = self._locul_sistemului(pachet, imagine)
		if text:
			return None, None, text
		return pachet, semn, None

	def _locul_sistemului(self, pachet, imagine):
		"""Room for the new system, asked before the one that runs is erased (VAL2712A, Components/HdsLocImagine.py): the text that
		stops the installation, or "". The sum of the archive was verified, so the sizes of the signed list are those of its system."""
		def progres(n, total):
			self.progres = (n, total)
			self.pas = _t(P_VERIFIC_PROGRES) % (n * 100 // max(1, total), n // (1024 * 1024), total // (1024 * 1024))
		try:
			L = _modul("HdsLocImagine")
			rez = L.verifica((self._tinta or {}).get("argumente"), pachet, None if imagine.get("straina") else imagine,
				self._oprit, progres, RADACINA or "/", _jurnal)
			return _t(T_OPRIT) if rez["fel"] == L.OPRIT else L.text(rez)
		except Exception as e:
			_jurnal("locul sistemului nou: %s: %s" % (type(e).__name__, e))
			return ""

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
		# copy just before writing, with current settings (config.pickle only on enigma2 thread).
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
			# MBW0912A: at chkroot location, common kernel only when the new image's is different (LOCATION WITHOUT SUBFOLDER).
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
		"""Last gate, on the enigma2 thread, just before writing."""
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
		if self._modele and not self._modele_acceptate and not self._opreste:
			text = _paza().textModeleInstalare(self._modele)
			if self.din_standby:
				return self._gata(text)
			self.faza, self.pas = "model", text + "\n" + _t(N_("Instalezi acum software-ul pe receptor?"))
			self.intrebare_model = str(time.monotonic_ns())
			# The timer re-enters _poarta. An unanswered question cannot authorize a write.
			return self._ceasul(300000)
		# A recording or exiting standby may occur while the worker reads the disk.
		self._poarta(_verificat=True)

	def raspunde_model(self, intrebare, da):
		if self.faza != "model" or not intrebare or intrebare != self.intrebare_model:
			return False
		self.intrebare_model = ""
		if self._ceas is not None:
			self._ceas.stop()
		if da is not True:
			self._gata(_t(T_OPRIT))
		else:
			self._modele_acceptate = self._modele
			self.faza = "lucrez"
			self._poarta()  # repeat all checks after the user took time to answer
		return True

	def _refuz_inainte_de_scriere(self):
		H = _paza()
		dosar = self._dosar
		M = _mediu()
		intern = e_intern(self._punct)
		if intern:
			# MIG0312A: safe internal location, re-verified just before writing (location folder after inod).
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
		modele = None
		if not ((self._imagine or {}).get("straina") and text_marcaj is None):
			cod, _text, _marcaj = _verifica_marcajul(H, text_marcaj, RADACINA)
			if cod != H.PACHET_BUN:
				if (_marcaj or {}).get("machinebuild") in ("sx88v2", "spiderx4k") and _text:
					return _text
				return _t(T_ALT_RECEPTOR)
			modele = H.modeleInstalare(_marcaj, RADACINA)
		if self._modele_acceptate and self._modele_acceptate != modele:
			return _t(T_NEPOTRIVIT)
		self._modele = modele
		if H.semnFisiere(dosar) != self._semn:
			return _t(T_NEPOTRIVIT)
		tinta = citeste_tinta()
		if not tinta.get("bun") or tinta != self._tinta:
			return tinta["text"] if tinta.get("loc_diferit") else _t(T_LOC_STRAIN)
		return None

	def _scrie(self):
		# Check the actual command target again after the worker, before leaving a pending-write marker.
		refuz = _paza().refuzLocScriere(self._tinta_scris or self._tinta, _rad())
		if refuz:
			return self._gata(refuz)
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
			# IMN0512A: root is not deleted when the program stops early, so the line remains even after reboot.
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
			# MBW0912A: the kernel common to all locations is also written; stated on screen.
			self.pas = "%s %s" % (self.pas, _t(P_NUCLEU_COMUN))

	def _gata(self, text):
		self.intrebare_model = ""
		self.mesaj = text
		self._opreste = False
		if self._ceas is not None:
			self._ceas.stop()
		if text:
			_jurnal("oprit: %s" % text)
		if e_intern(self._punct):
			# MIG0312A: without writing, the internal location does not remain mounted (the started download remains there, resumes at the next Yes).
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

	# ---- for window and web
	def stare_publica(self):
		o = self.oferta or {}
		text = self.text_lucrare() if o or self._imagine else ""
		if text and self.faza == "liber" and o:
			# IMN0512A: on bridge, the web page puts the explanation after the offer phrase, like the window below it.
			text = " ".join(x for x in (text, self.explicatie_oferta()) if x)
		# The web page searches on load, clearing the transient operation message.
		return {"faza": self.faza, "pas": self.pas, "progres": list(self.progres), "mesaj": self.mesaj or self._mesaj_scriere,
			"modele": self.intrebare_model,
			"oferta": semn_oferta(self.oferta),
			"rezultat": self.rezultat, "text": text, "versiune": o.get("versiune") or "",
			"fel": o.get("fel") or "", "acum": versiunea_acum_sigur(), "standby": _standby_valoare(),
			"straine": _straine_publice()}


def _straine_publice():
	"""Others' images for the web page: without addresses, with status and warning."""
	try:
		return [{"id": x["id"], "sectiune": x["sectiune"], "nume": numele_strainei(x), "stare": _t(T_NEVERIFICATA),
			"avertisment": text_avertisment_strain(x)} for x in imagini_straine()]
	except Exception as e:
		_jurnal("imaginile altora: %s" % e)
		return []


# current version, remembered by date and size of opkg status (12.11.2026): the web page requests it every 2s, and each
# request read and parsed the entire /var/lib/opkg/status on the main thread (hundreds of KB); changes only when opkg installs.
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


# ---------------------------------------------------------------- verification (standalone window, standby)

def descrie_oferta(o):
	"""Offer in a short log line: type, version and date, what it has now, step, bridge (menus over base)."""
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
	"""IMN0512A: a line in hds-imagine-online.log for the window (queued, opened, user response). Do not discard."""
	try:
		_jurnal("fereastra: %s: %s" % (ce, descrie_oferta(o)))
	except Exception:
		pass


def _dateFereastraFeed(rad):
	"""Opkg configuration and inventory, read only by the window worker."""
	A = _modul('HdsActualizari')
	canal, _surse, baza = A.canalul(rad)
	img = A.imaginea(rad)
	credentiale = A.citeste_netrc(rad) if canal == 'proba' else None
	adresa = A.adresa_stare(canal, baza or img['baza']) if canal in ('proba', 'public') else None
	return dict(canal=canal, baza=baza, imagine=img, credentiale=credentiale, adresa=adresa)


class Verificare(object):
	"""5 minutes after boot and then once a day: signed list (and, on images with their own feed, feed status). A new version
	puts the window on the normal screen; "Not now" remembers the version between boots. In standby it
	starts automatically, if the setting allows and conditions are good. Shows nothing while another task is
	running."""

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
		"""Once, from boot. The stick is searched for after it has been mounted."""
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
			# MIG0312A: step cannot be set from the menu here: the window alone shows the version from the feed, as before.
			_jurnal("fereastra: treapta %s nu se pune din meniu pe acest receptor; arat feedul" % self.io.oferta.get("versiune"))
			self._treapta_ascunsa = True
			self.oferta_feed = None
			return self._citeste_feedul()
		if self.io.rezultat == OFERTA:
			self.oferta_feed = None
			if self.cu_feed and (self.io.oferta or {}).get("fel") == "imagine" and not self._versiune_stiuta():
				# on an image with a feed, the version comes from the opkg status: without it (an unfinished installation, a
				# broken status) "now" would be the base, and the window would propose the image from scratch (09.11.2026, darog69).
				_jurnal("fereastra: versiunea de acum nu se stie din status-ul opkg; imaginea completa nu se propune singura")
				return self.programeaza(ZI)
			if self.cu_feed and (self.io.oferta or {}).get("fel") == "imagine" and self.io.feed_la_zi and \
					not self.io.oferta.get("nucleu") and _baza(self.io.oferta.get("versiune")) and \
					_baza(self.io.oferta.get("versiune")) == _baza(self._baza_acum()):
				# full image on the same base (0.7.x over 0.7.y), but the base feed says there is nothing new: a lagging feed
				# (cache) or a release only as an image. The window alone does not propose installation from scratch (09.11.2026,
				# darog69, second hypothesis: old feed from cache after the first update); from the menu it remains. The price:
				# a version released only as an image, on the same base, no longer appears automatically.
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
		"""Image feed: a new version (and when only packages arrive) has the same window; Yes = usual update."""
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
		# 0.8.0 (AUT1): with Automatic updates on, a version from the feed no longer asks while awake: it installs itself
		# in standby or at night (HdsActualizari.VerificareZilnica); the window for a new image remains
		if o["fel"] == "feed" and getattr(_modul("HdsActualizari"), "fereastra_feed_ascunsa", lambda: False)():
			return
		cheie = (o["fel"], o["versiune"])
		if self.aratata != cheie:
			self.aratata = cheie
			# IMN0512A: a line when the window enters the queue (opens when the main screen is in front, so it may appear
			# much later, e.g., upon exiting a menu); without it, it wouldn't be known where it came from.
			jurnal_fereastra(o, "pusa in coada (se deschide pe ecranul principal)")
			self._arata(o)

	def _arata(self, o):
		"""On the normal screen: the notification opens it when the main screen is in front."""
		try:
			from Tools import Notifications
			Notifications.AddNotification(ecranul(), o)
		except Exception as e:
			_jurnal("fereastra: %s" % e)

	def _la_standby(self, _element=None):
		"""Upon entering standby: after two minutes it tries itself; upon exit, the window."""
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
		"""Only with the setting on, with a stick with a location (for image), without recording now or in the next hour."""
		if not standby_voie(o["fel"]):
			return
		if inregistrare_in_fereastra(self.session, FEREASTRA_STANDBY_S):
			return
		if o["fel"] == "imagine":
			if o.get("treapta") and (o.get("punte") or not versiunea_acum_sigur() or
					compara(versiunea_acum_sigur(), o["versiune"]) >= 0):
				# MIG0312A: the step from a bridge (enigma2 already shows the offered version over an old base) is set only at
				# "Yes", not automatically in standby, on all bridges at once; a normal new base (enigma2 older than the
				# image) remains as before, after the "Automatic update in standby" setting.
				return _jurnal("in standby nu pun singur treapta de pe punte %s" % o.get("versiune"))
			# MIG0312A: from standby only with a stick; without a stick (internal location) writing starts only at "Yes".
			self.io.porneste(din_standby=True)
		elif getattr(_modul("HdsActualizari"), "automat_pornit", lambda: True)():
			# 0.8.0 (AUT1): packages from the feed are installed automatically only with Automatic updates on.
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
	""""Yes" to a version from the feed: usual update (searches, installs, restarts interface), without a stick."""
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
	"""What remained from a write done from here (on stick) and returning to standby after an update started from there."""
	return _publica_dupa_pornire(_pregateste_dupa_pornire())


def _pregateste_dupa_pornire():
	"""Reads, checks, and requests on disk, without notifications or clocks."""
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
				# settings first: no standby until I return; reboot (requested) or stick search (missing) is handled
				# by _WaitCopy.
				pune_standby = False
		break
	else:
		# a copy expected from a previous boot (stick not yet inserted).
		if copie_asteptata() is not None:
			asteapta = True
	# MIG0312A: after verification the internal location does not remain mounted (except for a task that is using it right now); a copy requested
	# from there mounts it again HdsCopieSetari.startup
	if not (imagine_online.ocupat() and e_intern(imagine_online._punct)):
		demonteaza_intern()
		# the write mark without a stick is deleted only after verification (an interface crash before leaves it for next time).
		_semn_fara_stick(False)
	return pune_standby, r, fel, asteapta


def text_nescris(r):
	"""Message after a failed write: on a bridge (base remained different from the package version) it also says what the menus show, so
	as not to contradict About; otherwise the text from before."""
	ramas, acum = r.get("ramas") or "", r.get("acum") or ""
	if ramas and acum and ramas != acum:
		return _t(T_NESCRIS_PUNTE) % {"baza": ramas, "meniu": acum}
	return _t(T_NESCRIS) % (ramas or acum or "?")


def _publica_dupa_pornire(rezultat):
	pune_standby, r, fel, asteapta = rezultat
	if r is not None and r["bun"]:
		imagine_online._mesaj_scriere = ""
	elif r is not None:
		try:
			imagine_online._mesaj_scriere = text_nescris(r)
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(imagine_online._mesaj_scriere, MessageBox.TYPE_INFO, 30, "HdsImagineOnline")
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
	""""requested": a short message; reboot is then given by _WaitCopy, when the receiver is idle (enigma2.sh puts the copy back before
	the interface). "missing": a message requesting the stick; the copy searches for itself when it appears."""
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		# text is chosen before _t: in its _t argument, xgettext would take the key "requested" as text to be translated.
		text = T_COPIE_CERUTA if fel == "ceruta" else T_COPIE_LIPSA
		if fel == "ceruta":
			from Components import HdsRepornireHotarata
			HdsRepornireHotarata.tine("copia de pe stick se pune la repornire")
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
	"""Marker from the current root: a write without a stick started from here. If the write succeeds, the new root does not have
	it (first startup mounts the location anyway, HdsCopieSetari.startup); if the write fails, it says to check the location."""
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
	"""[(internal location point, None)] when there is a scriere.json to verify (write without stick, MIG0312A); the location remains
	mounted until after verification (_prepare_after_boot unmounts it). Otherwise [] and the location does not remain mounted."""
	try:
		if not loc_intern() or (imagine_online.ocupat() and e_intern(imagine_online._punct)):
			return []
		semn = os.path.exists(os.path.join(_rad(), FIS_SEMN_FARA_STICK))
		montat = punct_intern() in [posixpath.normpath(p) for _d, p, _t in _mediu().citesteMontari(_montari())]
		if not semn and not montat:
			# no write without a stick started from here and the location not mounted by the first boot: nothing to verify.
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
	"""From mytest.py (or from the bridge-plugin), after the session has been made. Boot does not depend on it."""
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
