# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Cautarea si memoria siglelor imaginii raman aici, separat de rendererele temelor.
# Pentru sablonul picon se cauta numai picon, pe discurile montate si in locurile fixe.
# Un alt set se cauta numai cand rendererul lui cere explicit dosarul respectiv.
from collections import OrderedDict
from threading import Event, Lock, RLock
from Tools.Directories import fileExists, eEnv
import os
import time
import sys
import re


class _LucratorSigle:
	"""Pornire fara asteptarea GIL-ului noului fir; terminarea se poate astepta numai din afara desenarii."""
	def __init__(self, target, args=()):
		self._gata = Event()
		self._target, self._args = target, args

	def start(self):
		import _thread
		try:
			_thread.start_new_thread(self._ruleaza, ())
		except Exception:
			self._gata.set()
			raise

	def _ruleaza(self):
		try:
			self._target(*self._args)
		finally:
			self._gata.set()

	def is_alive(self):
		return not self._gata.is_set()

	def join(self, timeout=None):
		self._gata.wait(timeout)


def sigle_pornite():
	"""Setarea "Siglele canalelor (piconuri)"; fara setare (probele de pe PC, alt cod) sau la orice eroare: da."""
	try:
		import sys
		return bool(sys.modules["Components.config"].config.usage.hds_piconuri.value)
	except Exception:
		return True


# Dosarele de sigle in ordinea cautarii; %s este numele dosarului.
CAI_SIGLE = (eEnv.resolve('${datadir}/enigma2/%s/'),
	'/media/hdd/%s/',
	'/media/usb/%s/',
	'/media/mmc/%s/',
	'/media/cf/%s/',
	'/%s/',
	'/data/%s/')
# radacinile montarilor; in probe se pot inlocui cu dosare temporare
RADACINI_MEDIA = ("/media", "/run/media")
DOSARE_SIGLE = ("picon",)

# Pluginurile primesc aici cai complete, fara sablonul folosit de clasa Picon.
searchPaths = tuple(cale % "picon" for cale in CAI_SIGLE)
_cai_pluginuri = []


def adaugaCaleSigle(cale):
	"""Un plugin isi anunta dosarul de sigle, fara sa modifice dosarele imaginii."""
	cale = os.fspath(cale)
	if not isinstance(cale, str) or not cale or not os.path.isabs(cale):
		return False
	cale = os.path.join(os.path.normpath(cale), "")
	with _zavor:
		if cale in _cai_pluginuri:
			return False
		_cai_pluginuri.append(cale)
		resetPiconPath()
	return True

# tipurile de referinta ale fluxurilor care poarta si partea DVB (SID, TSID, ONID, namespace)
TIPURI_FLUX = ("4097", "5001", "5002", "5003", "8193", "8739")
# the players an IPTV source can use (Player si piconuri); the DVB part of the reference is the same for all three
TIPURI_PLAYER_IPTV = ("4097", "5001", "5002")
# tipurile de serviciu radio (ca lista de radio a imaginii)
TIPURI_RADIO = ("2", "a", "A")


def nume_sigle(sref):
	"""Numele de fisier (fara .png) incercate pentru o referinta, in ordine: exact, cu tipul serviciului 1, la fluxuri
	cu tipul referintei 1. Lista goala pentru o referinta fara campurile DVB."""
	campuri = str(sref or "").split(":")
	if len(campuri) < 10:
		return []
	baza = campuri[:10]
	nume = []

	def adauga(c):
		n = "_".join(c).rstrip("_")
		if n and n not in nume:
			nume.append(n)
	adauga(baza)
	if baza[2] not in ("1", "0"):
		c = list(baza)
		c[2] = "1"
		adauga(c)
	# Same IPTV channel under the other two players: logos saved for one player stay visible after a player switch.
	if baza[0] in TIPURI_PLAYER_IPTV:
		for tip in TIPURI_PLAYER_IPTV:
			if tip != baza[0]:
				c = list(baza)
				c[0] = tip
				adauga(c)
	if baza[0] in TIPURI_FLUX:
		c = list(baza)
		c[0] = "1"
		adauga(c)
		if c[2] not in ("1", "0"):
			c[2] = "1"
			adauga(c)
	# Unele liste au subreteaua in ultimele patru cifre ale namespace-ului.
	for c in list(nume):
		campuri = c.split("_")
		try:
			namespace = int(campuri[6], 16)
		except (ValueError, IndexError):
			continue
		if namespace & 0xffff:
			campuri[6] = "%X" % (namespace & 0xffff0000)
			adauga(campuri)
	return nume


def nume_dupa_canal(nume):
	"""Numele siglei dupa canal: ASCII fara diacritice, litere mici si cifre."""
	import unicodedata
	text = unicodedata.normalize("NFKD", str(nume or "")).encode("ascii", "ignore").decode("ascii")
	for semn, cuvant in (("&", "and"), ("+", "plus"), ("*", "star")):
		text = text.replace(semn, cuvant)
	return "".join(c for c in text.lower() if "a" <= c <= "z" or "0" <= c <= "9")


def nume_cautate_canal(nume):
	"""Numele complet, apoi fara terminatia de calitate, daca exista."""
	n = nume_dupa_canal(nume)
	rez = [n] if n else []
	for coada in ("fhd", "uhd", "hd", "sd", "4k"):
		if n.endswith(coada) and len(n) > len(coada):
			rez.append(n[:-len(coada)])
			break
	return rez


def nume_canal(sref):
	"""Numele din lista serviciilor; la fluxuri, si numele adaugat dupa adresa din referinta."""
	try:
		from enigma import eServiceCenter, eServiceReference
		ref = eServiceReference(sref)
		info = eServiceCenter.getInstance().info(ref)
		nume = info.getName(ref) if info else ""
		if nume:
			return nume
	except Exception:
		pass
	campuri = str(sref or "").split(":", 11)
	if campuri[0] in TIPURI_FLUX and len(campuri) > 11:
		from urllib.parse import unquote
		return unquote(campuri[11])
	return ""


_dosare = {}
_cautari = OrderedDict()
_zavor = RLock()
_generatie = 0
_manager_disc = None
# OPT1 (0.8.0, Eduard 28.11.2026 08:58): dosar -> lista de dosare de dinaintea lui resetPiconPath. Lista de canale cheama
# resetPiconPath la fiecare deschidere (ServiceList.onShow), deci prima sigla de dupa refacea lista pe firul interfetei
# (_cai_sigle: /proc/mounts, discurile, isdir pe fiecare montare): in jurnalele receptoarelor 0.7.9, 35 de receptoare cu
# „isdir <- _existente <- Screen.show/execBegin” si 9 in _montari_sigle. Acum, cat firul de fundal reface lista, se foloseste
# cea de dinainte (fara disc); daca lista noua iese alta, rezultatele cautarilor se uita (generatia creste), deci nicio sigla
# nu ramane gasita sau negasita dupa lista veche. Fara lista veche (prima pornire) ramane ca inainte.
_vechi = {}
MAX_CAUTARI = 2048
VIATA_CAUTARII = 60


def generatie_sigle():
	"""Numarul schimbarii discurilor sau siglelor; fara acces la disc."""
	return _generatie


def _disc_schimbat(fel, partitie):
	if fel in ("add", "remove", "change"):
		resetPiconPath()


def _leaga_discurile():
	global _manager_disc
	if _manager_disc is None:
		try:
			from Components.Harddisk import harddiskmanager
			if _disc_schimbat not in harddiskmanager.on_partition_list_change:
				harddiskmanager.on_partition_list_change.append(_disc_schimbat)
			_manager_disc = harddiskmanager
		except (ImportError, AttributeError):
			pass


def _montari_sigle():
	"""Montarile cunoscute si locurile obisnuite, fara parcurgerea discurilor."""
	_leaga_discurile()
	montari = set()
	if _manager_disc is not None:
		try:
			montari.update(p.mountpoint for p in
				_manager_disc.getMountedPartitions() if p.mountpoint)
		except (AttributeError, OSError):
			pass
	# Include si montarile facute manual, in afara managerului de discuri.
	try:
		with open("/proc/mounts", "r") as f:
			for linie in f:
				campuri = linie.split()
				if len(campuri) > 1:
					cale = campuri[1]
					for cod, semn in (("\\040", " "), ("\\011", "\t"),
						("\\134", "\\")):
						cale = cale.replace(cod, semn)
					montari.add(cale)
	except OSError:
		pass
	for radacina in RADACINI_MEDIA:
		try:
			intrari = os.listdir(radacina)
		except OSError:
			continue
		for intrare in intrari:
			cale = os.path.join(radacina, intrare)
			montari.add(cale)
			# Reteaua si montarile pe utilizator au inca un nivel.
			if intrare in ("net", "autofs") or radacina == "/run/media":
				try:
					montari.update(os.path.join(cale, n) for n in os.listdir(cale))
				except OSError:
					pass
	return sorted(montari)


# HDSatelit 0.7.6 (FRZ, raportul 2149, SF8008 0.7.5): firul interfetei a stat 12,2 s la pornire cu cadrul in isdir <- Screen.execBegin
# (prima sigla a barei). dosare_sigle facea isdir pe <montare>/picon pentru FIECARE montare din /proc/mounts, pe firul care cere
# sigla, si din nou la fiecare minut: o montare de retea moarta (cifs, nfs, autofs care incearca sa monteze) sau un disc adormit
# tin stat()-ul secunde intregi. Acum montarile de retea se verifica numai pe un fir de fundal, iar dupa prima lista (numai
# discurile locale) refacerea de la un minut merge tot pe firul de fundal: cine cere sigla primeste lista de pana atunci.
FS_RETEA = frozenset(("cifs", "smb3", "smbfs", "nfs", "nfs4", "autofs", "fuse.sshfs", "sshfs", "davfs", "fuse.davfs2",
	"fuse.rclone", "9p", "ncpfs", "afs", "ceph", "glusterfs", "fuse.glusterfs"))
DOSARE_RETEA = ("/media/net/", "/media/autofs/", "/autofs/", "/mnt/net/", "/mnt/autofs/")
_fire_sigle = {}        # dosar -> firul care reface lista lui


def _montari_retea():
	"""Caile montarilor de retea din /proc/mounts (dupa tipul sistemului de fisiere)."""
	rez = set()
	try:
		with open("/proc/mounts", "r") as f:
			for linie in f:
				campuri = linie.split()
				if len(campuri) > 2 and campuri[2] in FS_RETEA:
					cale = campuri[1]
					for cod, semn in (("\\040", " "), ("\\011", "\t"), ("\\134", "\\")):
						cale = cale.replace(cod, semn)
					rez.add(os.path.normpath(cale))
	except OSError:
		pass
	return rez


def _e_retea(cale, retea):
	"""True cand dosarul e pe o montare de retea (sau sub dosarele obisnuite ale retelei)."""
	c = os.path.normpath(cale)
	if any((c.replace(os.sep, "/") + "/").startswith(d) for d in DOSARE_RETEA):
		return True
	while c:
		if c in retea:
			return True
		sus = os.path.dirname(c)
		if sus == c:
			break
		c = sus
	return False


def _cai_sigle(dosar):
	"""(cai locale, cai de retea) in ordinea cautarii: dosarele imaginii, apoi montarile."""
	montari = _montari_sigle()
	retea = _montari_retea()
	altele = [c % dosar for c in CAI_SIGLE]
	altele.extend(os.path.join(m, dosar, "") for m in montari)
	if dosar == "picon":
		with _zavor:
			altele.extend(_cai_pluginuri)
	locale, de_retea = [], []
	for cale in altele:
		# Datele interne pot aparea dupa init; prima lor verificare ramane pe lucrator.
		(de_retea if cale.replace(os.sep, "/").startswith("/data/") or _e_retea(cale, retea) else locale).append(cale)
	return locale, de_retea, altele


def _existente(cai):
	gasite, vazute = [], set()
	for cale in cai:
		cale = os.path.join(os.path.normpath(cale), "")
		if os.path.isdir(cale):
			cheie = os.path.normcase(os.path.realpath(cale))
			if cheie not in vazute:
				vazute.add(cheie)
				gasite.append(cale)
	return gasite


def _reface(dosar):
	"""Pe firul de fundal: lista intreaga (si montarile de retea), pusa in cache daca discurile nu s-au schimbat intre timp."""
	global _generatie
	try:
		acum = time.time()
		with _zavor:
			generatie = _generatie
		_locale, _retea, toate = _cai_sigle(dosar)
		gasite = _existente(toate)
		with _zavor:
			if generatie == _generatie:
				precedent = _dosare.get(dosar)
				vechi = _vechi.pop(dosar, precedent[1] if precedent is not None else None)
				_dosare[dosar] = (acum, gasite)
				if vechi is not None and list(vechi) != list(gasite):
					# OPT1: cautarile facute cu lista veche nu mai sunt bune
					_generatie += 1
					_cautari.clear()
					_index.clear()
					_index_cerut.clear()
				return True
	except Exception as e:
		print("[PiconResolver] dosarele de sigle: %s" % e)
	return False


def _reface_pregatit(dosar):
	"""Firul pregatirii de la pornire: un resetPiconPath venit cat lucra (ServiceList.onShow, plugin) arunca rezultatul,
	deci se reia, cel mult de 3 ori, pana ramane o lista pentru cine cere prima sigla."""
	for _ in range(3):
		if _reface(dosar):
			return
		with _zavor:
			if dosar in _dosare:
				return


def _porneste_refacerea(dosar, tinta=None):
	with _zavor:
		fir = _fire_sigle.get(dosar)
		if fir is not None and fir.is_alive():
			return False
		fir = _LucratorSigle(target=tinta or _reface, args=(dosar,))
		_fire_sigle[dosar] = fir
	fir.start()
	return True


def pregateste_sigle(dosar="picon"):
	"""JRZ0112D (e8bb06f6, 41aacdae; SF8008 si 12 modele, 0.8.0): prima lista a dosarelor de sigle se facea pe firul
	interfetei, la prima sigla ceruta din Screen.execBegin (isdir pe fiecare disc si montare, secunde pe un disc adormit sau
	cu usb lent). Pornita din mytest imediat dupa tema, lista se face pe firul de fundal; cine cere sigla gaseste lista gata
	(sau face ea lista, ca pana acum, daca firul nu a terminat). Nu asteapta si nu atinge discul pe firul apelantului."""
	with _zavor:
		if dosar in _dosare or dosar in _vechi:
			return False
	try:
		return _porneste_refacerea(dosar, _reface_pregatit)
	except Exception:
		return False


# SGL0712A (07.12.2026; forum 787, Vu+ Zero 4K, 0.8.0 cu Actualizarea 6): din 03edbbeb3 lista de canale nu mai cheama
# resetPiconPath la deschidere (AS399: indexul mare se recitea de fiecare data, ~10 s de procesor). Cu asta s-a dus si
# reverificarea dosarelor de la deschidere, pe care 0.7.9 o facea mereu: un dosar de sigle aparut dupa prima lista (stickul
# montat dupa vestea hotplug, sau dupa lista facuta la pornire) lipsea pana la refacerea de la un minut. Acum deschiderea
# listei reverifica NUMAI dosarele, pe firul de fundal, prin calea OPT1 (_vechi): lista de pana acum ramane de folosit, iar
# generatia creste numai daca lista iese alta (atunci lista de canale se redeseneaza singura). Indexul si rezultatele
# cautarilor raman neatinse, deci redeschiderea calda nu cauta si nu reciteste nimic in plus.
REVERIFICARE_DOSARE_S = 2.0


def reverifica_dosare(dosar="picon"):
	"""Deschiderea listei de canale: lista dosarelor se reface pe firul de fundal daca are cel putin
	REVERIFICARE_DOSARE_S secunde. Fara disc si fara asteptare pe firul apelantului."""
	with _zavor:
		e = _dosare.get(dosar)
		if e is None or 0 <= time.time() - e[0] < REVERIFICARE_DOSARE_S:
			return False
		fir = _fire_sigle.get(dosar)
		if fir is not None and fir.is_alive():
			return False
		_vechi[dosar] = list(e[1])
		del _dosare[dosar]
	try:
		return _porneste_refacerea(dosar, _reface_pregatit)
	except Exception:
		with _zavor:
			if dosar not in _dosare and dosar in _vechi:
				_dosare[dosar] = (time.time(), _vechi.pop(dosar))
		return False


def dosare_sigle(dosar="picon"):
	"""Dosare comune; refacute la hotplug, deschiderea listei sau dupa un minut (dupa prima lista: pe un fir de fundal)."""
	acum = time.time()
	with _zavor:
		e = _dosare.get(dosar)
		generatie = _generatie
		vechi = _vechi.get(dosar) if e is None else None
	if e is not None and 0 <= acum - e[0] < 60:
		return e[1]
	if e is not None:
		_porneste_refacerea(dosar)
		return e[1]
	if vechi is not None:
		# OPT1: dupa resetPiconPath, lista de dinainte cat o reface firul (sus, la _vechi)
		_porneste_refacerea(dosar)
		return list(vechi)
	locale, de_retea, _toate = _cai_sigle(dosar)
	gasite = _existente(locale)
	with _zavor:
		if generatie == _generatie:
			# cu montari de retea, lista locala tine pana o completeaza firul (fara asteptarea minutului)
			_dosare[dosar] = (acum - (60 if de_retea else 0), gasite)
	if de_retea:
		_porneste_refacerea(dosar)
	return gasite


def getPiconPath(context=None):
	"""Primul dosar de sigle existent sau text gol; imaginea foloseste aceleasi dosare in toate ecranele."""
	dosare = dosare_sigle()
	return dosare[0] if dosare else ""


# ASF0312A (03.12.2026; dupa Actualizarea 3, Vu+ Solo SE si Octagon SF8008, confirmat de doi testeri): siglele din lista de
# canale apareau la 1-2 s dupa FIECARE deschidere. Lista cheama resetPiconPath(lista_veche=True) la fiecare deschidere
# (ServiceList.onShow), iar generatia crestea de fiecare data: rezultatele lucratorului (cauta_sigla_fundal, din JR7) si
# indexul din memorie, legate de generatie, nu mai erau bune, deci lista se desena fara sigle pana la ticul urmator
# (1,5 s). Alte imagini OE-Alliance nu uita siglele la deschiderea listei (numai la schimbarea setarilor siglelor). Acum, la
# deschidere, generatia ramane: siglele stiute se arata pe loc, iar ce s-ar fi putut schimba se verifica din nou in fundal
# (dosarele, indexul si cautarile mai vechi decat deschiderea); generatia creste numai cand lista dosarelor iese alta
# (_reface) sau la un reset obisnuit (hotplug, pluginuri, instalarea siglelor). O sigla schimbata pe disc apare la ticul
# urmator, ca inainte; una neschimbata nu mai dispare deloc.
_reverifica = [0.0]     # ceasul (monotonic) ultimei deschideri a listei: cautarile si indexul mai vechi se reverifica
# numarul deschiderilor listei (scris numai de firul interfetei), intra in revizie_fundal: lista isi goleste cache-ul de
# imagini (ServiceList.hdsSigle -> invalidatePicons) si cere iar siglele, care vin pe loc din rezultatele de pana acum, iar
# cererile pornesc reverificarea; fara el o sigla pusa pe disc intre doua deschideri nu ar mai fi ceruta deloc
_deschideri = [0]


def resetPiconPath(lista_veche=False):
	"""Uita dosarele si rezultatele, inclusiv lipsurile, pentru toate ecranele. `lista_veche` (OPT1): dosarele de pana acum
	raman de folosit cat le reface firul de fundal (fara disc pe firul care cere sigla), iar rezultatele raman de aratat cat
	se reverifica (ASF0312A, mai sus)."""
	global _generatie
	with _zavor:
		if lista_veche:
			_reverifica[0] = time.monotonic()
			_deschideri[0] += 1
		else:
			_generatie += 1
		# OPT1: cu lista_veche (deschiderea listei de canale, fara schimbare de discuri) lista de acum ramane de folosit cat o
		# reface firul de fundal (sus, la _vechi); altfel (hotplug, pluginurile, instalarea siglelor) ca inainte
		_vechi.clear()
		if lista_veche:
			for d, e in _dosare.items():
				_vechi[d] = list(e[1])
		_dosare.clear()
		_cautari.clear()
		# indexul se reciteste la prima lipsa de dupa (fara pauza): discurile s-au schimbat. La deschiderea listei (ASF0312A)
		# indexul de acum ramane de folosit cat se reciteste in fundal (cere_index il vede mai vechi decat _reverifica)
		if not lista_veche:
			_index.clear()
		_index_cerut.clear()


# HDSatelit 0.7.8 (PCN6, raportul robiul, forum 1591 #3354): sigle numite dupa referinta, dar scrise altfel decat o cere
# cautarea exacta (litere mici in campurile hex, .PNG, zerouri in fata) nu se vedeau. Cautarea exacta de mai sus ramane
# neschimbata. In plus, un fir de fundal citeste dosarele de sigle locale (os.listdir; montarile de retea nu) si tine in
# memorie un index: numele normalizat -> calea fisierului. Firul interfetei NU face niciun acces la disc pentru index: il citeste numai cand cautarea
# exacta n-a gasit nimic, iar o potrivire din index nu intra in memoria rezultatelor (nicio verificare in plus la apelul
# urmator). Cat timp indexul nu e gata, rezultatul e exact cel vechi. Indexul nu goleste memoria si nu schimba generatia.
_index = {}             # dosar -> (generatie, ceas, [tabela nume normalizat -> cale, ...], toate dosarele aflate)
_fire_index = {}        # dosar -> firul care citeste indexul
_index_cerut = {}       # dosar -> ceasul ultimei porniri a firului
_citiri_index = {}      # ultima citire inceputa; una mai veche nu publica peste ea
_zavor_index = Lock()   # numai acquire(False): firul interfetei nu asteapta niciodata
_revizie_index = [0]    # creste cand un index publicat difera de cel dinainte
VIATA_INDEXULUI = 60    # secunde; dupa atat indexul se reciteste in fundal, la urmatoarea cerere
PAUZA_INDEXULUI = 1.5   # secunde intre doua porniri ale firului pentru acelasi dosar
_NUME_CANONIC = re.compile(r"(?:0|[1-9A-F][0-9A-F]*)(?:_(?:0|[1-9A-F][0-9A-F]*))+\Z")


def _normalizat(baza):
	"""Cheia de index a unui nume de fisier fara extensie: campurile hex fara zerouri in fata, cu litere mari;
	orice alt nume cu litere mici. Aceeasi functie pentru fisiere si pentru numele cautate."""
	campuri = baza.split("_")
	if len(campuri) > 1:
		try:
			return "_".join("%X" % int(c, 16) for c in campuri)
		except ValueError:
			pass
	return baza.lower()


def _cheie_index(baza):
	# Referintele deja canonice nu cer conversii int pentru fiecare camp.
	if _NUME_CANONIC.fullmatch(baza):
		return baza
	return _normalizat(baza)


def _semn_dosar(cale):
	s = os.stat(cale)
	return (s.st_dev, s.st_ino, s.st_mtime_ns, s.st_ctime_ns)


def revizie_index():
	"""Numarul schimbarilor indexului de sigle; numai memorie."""
	return _revizie_index[0]


def _citeste_index(dosar):
	"""Pe firul de fundal: listeaza dosarele de sigle LOCALE si publica indexul, daca discurile nu s-au schimbat intre timp.
	Dosarele de pe montari de retea nu intra in index: acolo ramane numai cautarea exacta de pe HEAD."""
	try:
		citire = _citiri_index.get(dosar, 0) + 1
		_citiri_index[dosar] = citire
		generatie = _generatie
		dosare = dosare_sigle(dosar)
		retea = _montari_retea()
		tabele = []
		precedent = _index.get(dosar)
		memorate = precedent[5] if precedent is not None and precedent[0] == generatie and len(precedent) > 5 else {}
		detalii = {}
		for cale in dosare:
			if _e_retea(cale, retea):
				continue
			# dosarul insusi poate fi o legatura spre o montare de retea: conteaza calea lui reala
			radacina = os.path.realpath(cale)
			if _e_retea(cale, retea) or _e_retea(radacina, retea):
				continue
			try:
				semn = _semn_dosar(cale)
				veche = memorate.get(cale)
				if veche is not None and veche[0] == semn:
					tabele.append(veche[1])
					detalii[cale] = veche
					continue
				with os.scandir(cale) as it:
					# numai fisiere obisnuite din dosar: o legatura simbolica (de pilda spre o sigla de pe NAS) nu intra
					# in index, fiindca firul interfetei ar deschide-o la incarcare
					intrari = sorted(e.name for e in it if not e.is_symlink() and e.is_file(follow_symlinks=False))
			except OSError:
				continue
			tabela = {}
			for n in intrari:
				baza, extensie = os.path.splitext(n)
				if extensie.lower() == ".png" and baza:
					tabela.setdefault(_cheie_index(baza), cale + n)
			tabele.append(tabela)
			# Un dosar schimbat in timpul citirii se reciteste la cererea urmatoare.
			try:
				if _semn_dosar(cale) == semn:
					detalii[cale] = (semn, tabela)
			except OSError:
				pass
		if generatie != _generatie or _citiri_index.get(dosar) != citire:
			return
		vechi = _index.get(dosar)
		fisiere = frozenset(cale for tabela in tabele for cale in tabela.values())
		_index[dosar] = (generatie, time.monotonic(), tabele, tuple(dosare), fisiere, detalii)
		if vechi is None or vechi[2] != tabele:
			_revizie_index[0] += 1
	except Exception as e:
		print("[PiconResolver] indexul siglelor: %s" % e)
	finally:
		_fire_index.pop(dosar, None)


def cere_index(dosar="picon"):
	"""Porneste citirea indexului in fundal cand lipseste sau e vechi. Fara disc si fara asteptare: numai memorie si,
	cel mult o data la PAUZA_INDEXULUI secunde, pornirea unui fir."""
	acum = time.monotonic()
	e = _index.get(dosar)
	# dosarele aflate intre timp (de pilda o montare de retea gasita in fundal) cer recitirea indexului
	d = _dosare.get(dosar)
	if (e is not None and e[0] == _generatie and 0 <= acum - e[1] < VIATA_INDEXULUI and e[1] > _reverifica[0]
			and (d is None or tuple(d[1]) == e[3])):
		return False
	ultima = _index_cerut.get(dosar)
	if ultima is not None and 0 <= acum - ultima < PAUZA_INDEXULUI:
		return False
	if not _zavor_index.acquire(False):
		return False
	try:
		if dosar in _fire_index and _fire_index[dosar].is_alive():
			return False
		fir = _LucratorSigle(target=_citeste_index, args=(dosar,))
		_fire_index[dosar] = fir
		_index_cerut[dosar] = acum
	finally:
		_zavor_index.release()
	try:
		fir.start()
	except Exception as e:
		_fire_index.pop(dosar, None)
		print("[PiconResolver] firul indexului: %s" % e)
		return False
	return True


ASTEPTARE_INDEX_S = 10.0


def pregateste_index(dosar="picon"):
	"""VDU1412A 15.12 (etapa pornirii, Components/HdsEtapaPornire.py): indexul se citeste PE LOC, pe firul apelantului,
	inaintea interfetei, cand nimeni nu apasa. Altfel il pornea abia prima lista de canale (cere_index), iar publicarea lui
	(prima data revizia creste mereu, chiar cu indexul gol) redesena lista deschisa: pe Viper .122 lista aparea la ~250 ms
	si se tot schimba pana la 0,6-1,1 s. Daca il citeste deja un fir (pornit de sigla barei), il asteapta cel mult
	ASTEPTARE_INDEX_S (in etapa nimeni nu apasa; vdu9: fara asteptare pasul nu facea nimic). -> True daca e gata."""
	if dosar in _index:
		return True
	fir = _fire_index.get(dosar)
	if fir is not None and fir.is_alive():
		fir.join(ASTEPTARE_INDEX_S)
		if dosar in _index or (_fire_index.get(dosar) is not None and _fire_index[dosar].is_alive()):
			return dosar in _index
	# vdu10 pe .122: firul pornit de sigla barei se termina fara sa publice cand lista dosarelor se reface intre timp
	# (generatia alta); atunci indexul se citeste aici, de cel mult doua ori
	for _i in range(2):
		_index_cerut[dosar] = time.monotonic()
		_citeste_index(dosar)
		if dosar in _index:
			return True
	return False


def sigla_din_index(sref, dosar="picon", nume=None):
	"""Calea siglei din indexul din memorie (numai dosare locale), sau "". Fara niciun acces la disc, fara zavor si fara
	servicii enigma: numele canalului se primeste deja aflat (nume), nu se cere aici; eServiceCenter.info() pe o
	inregistrare (/media/net/.../film.ts) citeste .meta de pe disc. Referintele cu cale de fisier nu folosesc indexul:
	pentru ele ramane numai ce gaseste cautarea HEAD."""
	e = _index.get(dosar)
	if e is None or e[0] != _generatie:
		return ""
	campuri = str(sref or "").split(":", 10)
	if len(campuri) > 10 and campuri[10].startswith("/"):
		return ""
	cautate = [_normalizat(n) for n in nume_sigle(sref)]
	cautate.extend(_normalizat(n) for n in nume_cautate_canal(nume or "") if n)
	for cheie in cautate:
		for tabela in e[2]:
			cale = tabela.get(cheie)
			if cale:
				return cale
	return ""


def fisier_memorat(cale, dosar="picon"):
	"""Numai un rezultat pozitiv recent; o cale necunoscuta ramane de verificat."""
	e = _index.get(dosar)
	return bool(e is not None and len(e) > 4 and e[0] == _generatie
		and 0 <= time.monotonic() - e[1] < 2.0 and cale in e[4])


def nume_memorat(sref, dosar="picon"):
	"""Numele canalului aflat de ultima cautare a acestei referinte (memoria rezultatelor), sau None. Numai memorie."""
	mem = _cautari.get((sref, dosar, None))
	return mem[2] if mem is not None and len(mem) > 2 else None


def _dosare_locuri():
	"""Dosarele de sigle ale locurilor adaugate de extensii (Components/HdsLocuriLista.py); acolo poate fi si JPEG."""
	try:
		from Components.HdsLocuriLista import dosareSigle
		return dosareSigle()
	except Exception:
		return []


def cauta_sigla(sref, dosar="picon", nume=None):
	"""Calea siglei unui serviciu, sau "" cand nu e niciuna. Dupa referinta, apoi dupa numele explicit sau aflat."""
	if sref and not isinstance(sref, str) and hasattr(sref, "toString"):
		# eServiceReference primit direct: str() nu da referinta
		sref = sref.toString()
	sref = str(sref or "")
	cheie = (sref, dosar, nume)
	acum = time.monotonic()
	with _zavor:
		mem = _cautari.get(cheie)
		if mem is not None:
			_cautari.move_to_end(cheie)
	if mem is not None and 0 <= acum - mem[0] < VIATA_CAUTARII:
		if not mem[1]:
			return _din_index(sref, dosar, mem[2] if len(mem) > 2 else nume) or _sigla_extensiei(sref, dosar)
		if fileExists(mem[1]):
			return mem[1]
	g = generatie_sigle()
	png = _cauta_locala(sref, dosar, nume)
	# numele canalului aflat la o lipsa se tine langa ea: indexul nu-l mai cere o data
	canal = _canal_aflat.pop(sref, nume) if nume is None else nume
	with _zavor:
		if g == _generatie:
			_cautari[cheie] = (acum, png, canal)
			_cautari.move_to_end(cheie)
			while len(_cautari) > MAX_CAUTARI:
				_cautari.popitem(last=False)
	if png:
		return png
	return _din_index(sref, dosar, canal) or _sigla_extensiei(sref, dosar)


def _din_index(sref, dosar, nume):
	"""Dupa o lipsa a cautarii exacte: potrivirea din indexul din memorie (fara disc); cere recitirea lui in fundal
	cand e vechi (o sigla stearsa iese din index la urmatoarea citire)."""
	try:
		png = sigla_din_index(sref, dosar, nume)
		cere_index(dosar)
		return png
	except Exception as e:
		print("[PiconResolver] indexul siglelor: %s" % e)
		return ""


_canal_aflat = {}       # referinta -> numele canalului aflat de _cauta_locala, luat indata de cauta_sigla


def _cauta_locala(sref, dosar, nume):
	cai = dosare_sigle(dosar)
	locuri = _dosare_locuri() if dosar == "picon" else []
	def gaseste(nume):
		for cale in cai:
			png = cale + nume + ".png"
			if fileExists(png):
				return png
		for cale in locuri:
			for extensie in (".png", ".jpg"):
				if fileExists(cale + nume + extensie):
					return cale + nume + extensie
		return ""

	for candidat in nume_sigle(sref):
		png = gaseste(candidat)
		if png:
			return png
	if nume is None:
		nume = nume_canal(sref)
		_canal_aflat[sref] = nume
	for candidat in nume_cautate_canal(nume):
		if candidat:
			png = gaseste(candidat)
			if png:
				return png
	return ""


def _sigla_extensiei(sref, dosar):
	# Siglele aduse in fundal pot aparea intre doua cautari locale.
	if dosar == "picon":
		try:
			from Components import HdsIptvSigle
			return HdsIptvSigle.cautaFundal(sref)
		except Exception:
			pass
	return ""


_leaga_discurile()


def getPiconName(serviceRef):
	"""Numele cerut de pluginuri: calea siglei unui serviciu (text), "" cand nu e niciuna."""
	if not isinstance(serviceRef, str):
		serviceRef = serviceRef.toString() if hasattr(serviceRef, "toString") else str(serviceRef)
	return cauta_sigla(serviceRef) or ""


# Rezultatele pentru desen se cer fara niciun stat pe firul interfetei.
_cereri_fundal = OrderedDict()
_rezultate_fundal = OrderedDict()
_nume_fundal = OrderedDict()
_fir_fundal = False
_zavor_fundal = Lock()
_revizie_fundal = 0


# SGL0712A: o cerere care gaseste zavorul rezultatelor ocupat (lucratorul publica chiar atunci) nu se pune in coada; ca sa nu
# ramana lipsa tinuta de lista nativa pana la alt eveniment, numarul lor intra in revizie: lista cere iar la ticul urmator.
_pierdute = [0]


def revizie_fundal():
	return _revizie_fundal + _deschideri[0] + _pierdute[0]


def _generatie_fundal():
	sigle = sys.modules.get("Components.HdsIptvSigle")
	return (_generatie, sigle.generatie() if sigle is not None else 0)


def _lucreaza_fundal(semn):
	global _fir_fundal, _revizie_fundal
	try:
		while True:
			with _zavor_fundal:
				if not _cereri_fundal:
					_fir_fundal = False
					return
				cheie, ceruta = _cereri_fundal.popitem(last=False)
			# SGL0712A (recenzia V2): numai o schimbare a dosarelor (generatia siglelor) face cererea veche; o sigla IPTV adusa
			# intre timp (generatia lor) nu arunca cererea, se cauta cu generatia de acum
			generatie = _generatie_fundal()
			if ceruta[0] != generatie[0]:
				continue
			sref, dosar, nume, fisier = cheie
			try:
				if fisier:
					png = next((c + fisier + ".png" for c in dosare_sigle(dosar)
						if fileExists(c + fisier + ".png")), "")
				else:
					png = _cauta_locala(sref, dosar, nume)
					if not png:
						png = sigla_din_index(sref, dosar, nume)
						# ASF0312A: indexul poate fi cel de dinaintea redeschiderii listei, inca nerecitit; pe lucrator se
						# poate verifica discul, ca o sigla stearsa sa nu ramana gasita
						if png and not fileExists(png):
							png = ""
					png = png or _sigla_extensiei(sref, dosar)
				with _zavor_fundal:
					# cu aceleasi dosare rezultatul se publica si daca intre timp a venit o sigla IPTV (ramane de reverificat,
					# fiindca generatia lui e cea de la inceputul cautarii); revizia creste numai cand se schimba ce se arata
					if generatie[0] == _generatie_fundal()[0]:
						vechi = _rezultate_fundal.get(cheie)
						_rezultate_fundal[cheie] = (generatie, time.monotonic(), png)
						_rezultate_fundal.move_to_end(cheie)
						while len(_rezultate_fundal) > MAX_CAUTARI:
							_rezultate_fundal.popitem(last=False)
						if vechi is None or vechi[0][0] != generatie[0] or vechi[2] != png:
							_revizie_fundal += 1
			except Exception as e:
				print("[PiconResolver] cautarea in fundal: %s" % type(e).__name__)
	finally:
		with _zavor_fundal:
			if _fir_fundal is semn:
				_fir_fundal = False


def cauta_sigla_fundal(sref, dosar="picon", nume=None, fisier=None):
	"""Ultima potrivire, iar la prima cerere text gol pana la cautare. Numai octeti si cai pe lucrator.
	Numele canalului se afla aici, pe firul Enigma2, niciodata pe lucrator. `fisier` cere un nume fix, ca picon_default."""
	global _fir_fundal
	if hasattr(sref, "toString"):
		sref = sref.toString()
	if nume is None and not fisier:
		cheie_nume = (str(sref or ""), dosar)
		mem_nume = _nume_fundal.get(cheie_nume)
		if mem_nume is not None and 0 <= time.monotonic() - mem_nume[0] < VIATA_CAUTARII:
			nume = mem_nume[1]
		else:
			campuri = str(sref or "").split(":", 10)
			# info() al unei inregistrari ar citi .meta pe NAS; referinta DVB ramane in memorie.
			nume = "" if len(campuri) > 10 and campuri[10].startswith("/") else nume_canal(sref)
			_nume_fundal[cheie_nume] = (time.monotonic(), nume)
			_nume_fundal.move_to_end(cheie_nume)
			while len(_nume_fundal) > MAX_CAUTARI:
				_nume_fundal.popitem(last=False)
	cheie = (str(sref or ""), dosar, nume, fisier)
	acum, generatie = time.monotonic(), _generatie_fundal()
	# SGL0712A (recenzia V2): rezultatul cu aceleasi dosare (generatie[0]) se arata si dupa o sigla IPTV adusa intre timp
	# (generatie[1]); daca generatia intreaga e alta, se cere iar in fundal, dar sigla vazuta nu dispare pana atunci
	# Indexul local are propriul lucrator. Continua si cand cautarea exacta asteapta un NAS.
	if not fisier:
		cere_index(dosar)
	if not _zavor_fundal.acquire(False):
		# SGL0712A: rezultatul stiut se da si fara zavor (o citire din dictionar, sub GIL), ca sigla vazuta sa nu dispara;
		# numai o cerere care trebuia pusa in coada se numara ca pierduta
		mem = _rezultate_fundal.get(cheie)
		png = mem[2] if mem is not None and mem[0][0] == generatie[0] else ""
		if not png and not fisier:
			png = sigla_din_index(sref, dosar, nume)
		if not (mem is not None and mem[0] == generatie and 0 <= acum - mem[1] < VIATA_CAUTARII and mem[1] > _reverifica[0]):
			_pierdute[0] += 1
		return png
	try:
		mem = _rezultate_fundal.get(cheie)
		png = mem[2] if mem is not None and mem[0][0] == generatie[0] else ""
		if not png and not fisier:
			png = sigla_din_index(sref, dosar, nume)
		if mem is not None and mem[0] == generatie and 0 <= acum - mem[1] < VIATA_CAUTARII and mem[1] > _reverifica[0]:
			return png
		# SGL0712A: cea mai noua cerere fara rezultat se serveste prima (randurile desenate acum, nu cele cerute de alt ecran
		# inainte); o reverificare (rezultat deja aratat, numai vechi) merge la coada, ca sa nu treaca inaintea randurilor fara
		# sigla. Lucratorul ia din fata, iar cand coada e plina iese ce e in spate
		_cereri_fundal[cheie] = generatie
		_cereri_fundal.move_to_end(cheie, last=not (mem is None or mem[0][0] != generatie[0]))
		while len(_cereri_fundal) > MAX_CAUTARI:
			_cereri_fundal.popitem(last=True)
		if not _fir_fundal:
			# Thread.start asteapta prima executie a firului nou; aici nu asteptam GIL-ul lui.
			import _thread
			_fir_fundal = object()
			try:
				_thread.start_new_thread(_lucreaza_fundal, (_fir_fundal,))
			except Exception:
				_fir_fundal = False
		return png
	finally:
		_zavor_fundal.release()


class PiconResolver:
	@staticmethod
	def getPngName(sRef, nameCache, findPicon):
		cheie = sRef if isinstance(sRef, str) else sRef.toString() if hasattr(sRef, "toString") else str(sRef)
		png = nameCache.get(cheie, "")
		if png and fileExists(png):
			return png
		nameCache.pop(cheie, None)
		png = getPiconName(cheie)
		# Dosarul ales de plugin se verifica numai prin functia data de el.
		if not png and findPicon is not None:
			for nume in nume_sigle(cheie):
				png = findPicon(nume)
				if png:
					break
		if png:
			nameCache[cheie] = png
		# Lipsa nu se memoreaza: un disc sau o sigla poate aparea mai tarziu.
		return png or ""
