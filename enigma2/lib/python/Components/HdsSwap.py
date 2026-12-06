# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSwap.py: fisierul de swap (memorie virtuala) pe un disc montat. O singura logica pentru ecranul de pe televizor
# (Screens/SwapManager.py, Meniu > Setari > Inregistrari & Stocare > Swap File) si pentru pagina web /swap
# (Plugins/Extensions/HdsWebControl/disc_web.py).
#
# - discuriMontate(): discurile montate din harddiskmanager.getMountedPartitions(), fara / si /boot, numai cele al caror
#   punct de montare e un dosar; nimic detectat aici.
# - swapuriActive(): /proc/swaps, cu spatiile din cai decodate (\040, unescapeMountPath), altfel un swap activ de pe un
#   stick cu spatiu in eticheta ar parea inactiv.
# - activeaza(punct): pe discul ales, fisierul CALE_SWAPFILE de MARIME_MB_IMPLICITA MB: fallocate, iar daca nu merge (de
#   exemplu pe FAT) dd din /dev/zero; apoi drepturile 600, mkswap si swapon. opreste(punct): swapoff pe acel fisier.
#   Comenzile merg cu Components.Console, ca liste de argumente (program, argv0, argumente), fara shell, una dupa alta,
#   pe firul enigma2, fara sa-l opreasca. Cel mult o lucrare deodata (televizorul si pagina web impart aceeasi stare).
# - stareLucru(): ce se lucreaza acum sau ce s-a terminat ultima data (pagina web o arata, ecranul isi reincarca lista).
#
# 0.7.4 (Ozgur, Vu+ Solo SE pe stickul chkroot, 11.11.2026: celelalte imagini pornesc singure partitia swap de pe stick,
# la noi ecranul nu vedea nici stickul, fiindca Components/Harddisk.py tine tot discul sistemului deoparte):
# - porneste() (din mytest.py): la 20 s si la 90 s dupa pornire, pe un fir, daca nu e niciun swap pornit (zram nu
#   conteaza), pornesteSingur() da swapon pe prima partitie TYPE="swap" (blkid) de pe un disc extern /dev/sd*, intai cea
#   de pe discul imaginii; daca nu e niciuna, pe un swapfile.hds facut din ecran (pe discul imaginii sau pe o partitie
#   montata a unui disc extern). Numai swapon: fara mkswap, fara stergeri, fara scrieri in fstab. Aceeasi regula pentru
#   partitie si fisier, fara nicio setare: swap-ul gasit porneste singur la fiecare pornire a receptorului (o data,
#   semnul din /tmp: nu si la o repornire a interfetei); oprit din ecran, ramane oprit pana la urmatoarea pornire
#   (textPornire(), pe televizor si in web).
# - discul de pe care merge imaginea (radacina pe USB, Components/HdsRadacinaUsb.descrieRadacina) apare in lista ca loc
#   pentru swapfile.hds, cu nume propriu (harddiskmanager ii zice "Internal Flash"); memoria interna niciodata.
# - o partitie swap pornita apare in lista (fel="partitie") si se poate opri: altfel formatarea discului ar cere oprirea
#   ei (HdsDiscuri.folosire) dintr-un ecran care nu o vede.
# - activeaza() verifica intai locul liber (fisierul si o rezerva de MARJA_MB).
#
# Fisierul nu importa nimic din enigma2 la incarcare: probele de pe PC dau managerul de discuri si consola lor.

import os
import re
import time

CALE_SWAPFILE = "swapfile.hds"  # numele fisierului, facut in radacina discului ales
MARIME_MB_IMPLICITA = 512
MARJA_MB = 64  # ce ramane liber pe disc dupa fisierul de swap
CALE_SWAPS = "/proc/swaps"
CALE_MOUNTS = "/proc/mounts"
EXCLUSE = ("/", "/boot")
FEL_FISIER = "fisier"
FEL_PARTITIE = "partitie"
# partitiile (sau discurile intregi) de pe un disc extern USB/SATA; memoria interna (mmcblk, mtd), zram si loop nu
_PARTITIE_RX = re.compile(r"/dev/sd[a-z]+[0-9]*\Z")
_CAMP_BLKID_RX = re.compile(r'\b([A-Z0-9_]+)="([^"\n]*)"')
# sisteme de fisiere pe care nu se cauta swapfile.hds la pornire (in memorie, prin retea, prin fuse)
_FS_FARA_SWAP = ("tmpfs", "ramfs", "devtmpfs", "autofs", "nfs", "nfs4", "cifs", "smbfs", "smb3", "fuse", "fuseblk",
	"squashfs", "overlay", "proc", "sysfs")
INTARZIERI_PORNIRE_S = (20, 90)


LUCRU_IN_LUCRU = "in_lucru"
LUCRU_GATA = "gata"
LUCRU_EROARE = "eroare"
ACTIVEAZA = "activeaza"
OPRESTE = "opreste"

_OCTAL = re.compile(r"\\([0-7]{3})")

_stare = {"lucru": None}
_consola = [None]
_inventar = {"cauta": False, "discuri": [], "active": [], "semn": None, "eroare": False}
_citire = None
_revizie_inventar = 0


def semnDiscuri(hm=None):
	"""Lista managerului din memorie; nu verifica punctele de montare."""
	manager = _hm(hm)
	return (id(manager), tuple((id(p), p.mountpoint, getattr(p, "device", None))
		for p in manager.partitions), _revizie_inventar)


def cereInventar(hm=None, reface=False):
	"""Citeste o data la deschidere, dupa hotplug sau dupa comanda, pe fir separat."""
	global _citire
	semn = semnDiscuri(hm)
	if _inventar["cauta"] or inLucru():
		return _inventar
	if not reface and _inventar["semn"] == semn:
		return _inventar
	_inventar.update(cauta=True, eroare=False)

	def citeste():
		active = swapuriActive()
		return discuri(hm, active), active

	def gata(rez, eroare):
		global _citire
		_citire = None
		_inventar.update(cauta=False, semn=semn, eroare=bool(eroare))
		if not eroare and rez is not None:
			_inventar.update(discuri=rez[0], active=rez[1])

	try:
		from Components.HdsImportSurse import Lucrare
		_citire = Lucrare(citeste, gata)
	except Exception:
		_inventar["cauta"] = False
		raise
	return _inventar


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _decodeaza(cale):
	"""\\040 si celelalte coduri octale din /proc/swaps si /proc/mounts (ca Components/Harddisk.unescapeMountPath)."""
	return _OCTAL.sub(lambda m: chr(int(m.group(1), 8)), cale)


def swapuriActive(cale_swaps=None):
	"""Fisierele si partitiile de swap active acum, din /proc/swaps (fara nicio comanda)."""
	active = []
	try:
		with open(cale_swaps or CALE_SWAPS, encoding="utf-8", errors="surrogateescape") as f:
			for linie in f.readlines()[1:]:
				parti = linie.split()
				if parti:
					active.append(_decodeaza(parti[0]))
	except OSError:
		pass
	return active


def _hm(hm=None):
	if hm is not None:
		return hm
	from Components.Harddisk import harddiskmanager
	return harddiskmanager


_radacina = {}


def _radacinaUsb():
	"""Unde merge imaginea (Components/HdsRadacinaUsb.descrieRadacina: {"fel": "usb", "disc": "sda", ...}, "nand" sau
	"necunoscut"), citit o data: radacina nu se muta cat merge interfata. Numai /proc si /sys, fara comenzi."""
	if "rez" not in _radacina:
		try:
			from Components.HdsRadacinaUsb import descrieRadacina
			_radacina["rez"] = descrieRadacina()
		except Exception as eroare:
			print("[HdsSwap] radacina: %s" % eroare)
			_radacina["rez"] = {"fel": "necunoscut"}
	return _radacina["rez"]


def _dispozitiv(cale):
	return os.stat(cale).st_dev


def _liber(cale):
	"""Octetii liberi pe discul lui `cale`, sau None cand nu se pot citi (atunci hotaraste comanda)."""
	try:
		import shutil
		return shutil.disk_usage(cale).free
	except (OSError, ValueError, AttributeError):
		return None


class _DiscImagine(object):
	"""Randul discului de pe care merge imaginea (radacina pe USB), cu numele lui."""

	def __init__(self):
		self.mountpoint = "/"
		self.description = _("Discul USB al imaginii")


def _radacinaInLista(parti):
	"""Partitia imaginii e montata si in alt loc din lista (de pilda /media/hdd)? Atunci ramane numai acolo.
	HDD0312A: nu cand pe / sta un swapfile.hds (facut mai demult pe discul imaginii, si pe ZGEMMA de pe stick, al carui stick
	e acum montat si pe /media/hdd): randul "/" ramane, ca fisierul sa se poata opri si din ecran, si din pagina web."""
	try:
		radacina = _dispozitiv("/")
	except OSError:
		return False
	if os.path.lexists("/" + CALE_SWAPFILE):
		return False
	for p in parti:
		try:
			if _dispozitiv(p.mountpoint) == radacina:
				return True
		except OSError:
			continue
	return False


def discuriMontate(hm=None, radacina=None):
	"""Partitiile montate pe care se poate face swap: fara / si /boot, numai cu punctul de montare un dosar. Cand
	imaginea merge de pe un stick sau un disc USB (chkroot), si discul ei, primul, ca "/" (radacina, fisierul ajunge
	pe stick); memoria interna (NAND, eMMC) niciodata."""
	rezultat = []
	for partitie in _hm(hm).getMountedPartitions():
		if partitie.mountpoint and partitie.mountpoint not in EXCLUSE and os.path.isdir(partitie.mountpoint):
			rezultat.append(partitie)
	radacina = _radacinaUsb() if radacina is None else radacina
	if radacina.get("fel") == "usb" and not _radacinaInLista(rezultat):
		rezultat.insert(0, _DiscImagine())
	return rezultat


def estePartitie(punct):
	return bool(_PARTITIE_RX.match(punct or ""))


def caleSwap(punct):
	if estePartitie(punct):
		return punct
	return os.path.join(punct, CALE_SWAPFILE)


def numeDisc(partitie):
	return partitie.description or os.path.basename(partitie.mountpoint.rstrip("/")) or partitie.mountpoint


def _neluat(swap):
	"""Swap-ul din memorie (zram) nu tine locul unui swap pe disc."""
	return os.path.basename(swap).startswith("zram")


def partitiiActive(active=None):
	"""Partitiile de swap pornite acum de pe un disc extern (din /proc/swaps): se vad in lista si se pot opri."""
	active = swapuriActive() if active is None else active
	return [a for a in active if estePartitie(a)]


def discuri(hm=None, active=None):
	"""[{punct, nume, cale, activ, fel}] pentru discurile montate, in ordinea ecranului, apoi partitiile de swap
	pornite (punct = dispozitivul, de pilda /dev/sda3)."""
	active = swapuriActive() if active is None else active
	rez = []
	for p in discuriMontate(hm):
		cale = caleSwap(p.mountpoint)
		rez.append({"punct": p.mountpoint, "nume": numeDisc(p), "cale": cale, "activ": cale in active,
			"fel": FEL_FISIER})
	for dev in partitiiActive(active):
		rez.append({"punct": dev, "nume": _("Partiția de swap %s") % os.path.basename(dev), "cale": dev, "activ": True,
			"fel": FEL_PARTITIE})
	return rez


def textRand(d):
	"""Randul din lista ecranului: numele, punctul de montare, ACTIV sau inactiv."""
	return "%s (%s): %s" % (d["nume"], d["punct"], _("ACTIV") if d["activ"] else _("inactiv"))


def textActive(active=None):
	active = swapuriActive() if active is None else active
	return _("Swap-uri active în acest moment: %s") % (", ".join(active) if active else _("niciunul"))


def textPornire():
	"""Ce spun ecranul si pagina /swap despre pornirea singura (acelasi msgid in TEXTE_PAGINA din disc_web.py)."""
	return _("O partiție de swap de pe un stick sau un disc și fișierul de swap făcut aici pornesc singure la fiecare "
		"pornire a receptorului, dacă nu e alt swap pornit. Oprit de aici, swap-ul rămâne oprit până la următoarea "
		"pornire.")


# ------------------------------------------------------------------ lucrarea

def stareLucru():
	return _stare["lucru"]


def inLucru():
	l = _stare["lucru"]
	return l is not None and l["stare"] == LUCRU_IN_LUCRU


def textLucru(lucru):
	"""Fraza pentru o lucrare: in curs (aceeasi ca pe televizor), terminata bine sau cu eroare."""
	if lucru is None:
		return ""
	punct = lucru["punct"]
	if lucru["stare"] == LUCRU_IN_LUCRU:
		if lucru["fel"] == ACTIVEAZA:
			return _("Se creează fișierul de swap pe %s ...") % punct
		return _("Se oprește swap-ul de pe %s ...") % punct
	if lucru["fel"] == ACTIVEAZA:
		if lucru["stare"] == LUCRU_GATA:
			return _("Swap-ul de pe %s e pornit.") % punct
		return _("Swap-ul nu a pornit pe %s (%s, codul %d).") % (punct, lucru.get("pas") or "", lucru.get("cod") or 0)
	if lucru["stare"] == LUCRU_GATA:
		return _("Swap-ul de pe %s s-a oprit.") % punct
	return _("Swap-ul de pe %s nu s-a oprit (codul %d).") % (punct, lucru.get("cod") or 0)


def _cons(consola=None):
	if consola is not None:
		return consola
	if _consola[0] is None:
		from Components.Console import Console
		_consola[0] = Console()
	return _consola[0]


def _incepe(fel, punct, gata):
	_stare["lucru"] = {"fel": fel, "punct": punct, "stare": LUCRU_IN_LUCRU, "pas": "", "cod": 0, "timp": time.time()}
	_stare["gata"] = gata


def _termina(stare, pas="", cod=0):
	global _revizie_inventar
	lucru = dict(_stare["lucru"], stare=stare, pas=pas, cod=cod)
	_stare["lucru"] = lucru
	_inventar["semn"] = None
	_revizie_inventar += 1
	gata = _stare.pop("gata", None)
	if gata is not None:
		try:
			gata(lucru)
		except Exception as eroare:
			print("[HdsSwap] dupa lucrare: %s" % eroare)


def _discBun(punct, hm=None):
	return any(p.mountpoint == punct for p in discuriMontate(hm))


def _real(cale):
	try:
		return os.path.realpath(cale)
	except (OSError, ValueError):
		return cale


def esteActiv(cale, active=None):
	"""True cand fisierul de swap `cale` e pornit (in /proc/swaps), si sub alt nume al aceleiasi cai: punctul de montare
	din harddiskmanager poate fi un alias al locului scris in /proc/swaps."""
	active = swapuriActive() if active is None else active
	real = _real(cale)
	return any(x == cale or _real(x) == real for x in active)


def motivRefuz(cale, active=None, lstat=None):
	"""De ce nu se face fisierul de swap `cale` acum, sau None. Un swap pornit nu se rescrie: pe kernelul receptorului
	(4.4) fallocate da ETXTBSY, iar dd ar scrie zerouri peste swap-ul in folosinta. Un nume care exista si nu e un
	fisier obisnuit (dosar, legatura simbolica, dispozitiv) nu se atinge: dd ar scrie prin legatura in alta parte."""
	import stat
	if esteActiv(cale, active):
		return _("Swap-ul e deja pornit pe acest disc.")
	try:
		st = (lstat or os.lstat)(cale)
	except OSError:
		return None
	if not stat.S_ISREG(st.st_mode):
		return _("Pe disc există deja %s și nu e un fișier obișnuit. Swap-ul nu se pornește.") % CALE_SWAPFILE
	return None


def activeaza(punct, gata=None, consola=None, hm=None, chmod=None, lstat=None):
	"""Porneste lucrarea pe discul `punct` (numai un disc din discuriMontate). (True, text) daca a pornit, altfel
	(False, motivul). `gata(lucru)` se cheama la sfarsit, pe firul enigma2. Nu porneste peste un swap deja pornit si
	nici peste un swapfile.hds care nu e un fisier obisnuit (motivRefuz)."""
	if inLucru():
		return False, _("Se lucrează deja la un fișier de swap. Așteaptă să se termine.")
	if estePartitie(punct):
		# o partitie nu se formateaza niciodata de aici; pornita, e deja in lista; oprita, porneste la pornire
		if punct in partitiiActive():
			return False, _("Swap-ul e deja pornit pe acest disc.")
		return False, _("Partiția de swap pornește singură la următoarea pornire a receptorului.")
	if not _discBun(punct, hm):
		return False, _("Discul ales nu mai este montat. Alege din nou.")
	cale = caleSwap(punct)
	motiv = motivRefuz(cale, lstat=lstat)
	if motiv:
		return False, motiv
	nevoie = (MARIME_MB_IMPLICITA + MARJA_MB) * 1024 * 1024
	liber = None if os.path.isfile(cale) else _liber(punct)
	if liber is not None and liber < nevoie:
		return False, _("Pe disc nu e destul loc pentru swap: trebuie %d MB liberi.") % (MARIME_MB_IMPLICITA + MARJA_MB)
	cons = _cons(consola)
	chmod = chmod or os.chmod
	_incepe(ACTIVEAZA, punct, gata)

	def dupaSwapon(_date, cod, _extra=None):
		if cod == 0:
			tine(cale)
		_termina(LUCRU_GATA if cod == 0 else LUCRU_EROARE, "swapon", cod)

	def dupaMkswap(_date, cod, _extra=None):
		if cod != 0:
			_termina(LUCRU_EROARE, "mkswap", cod)
			return
		cons.ePopen(("swapon", "swapon", cale), dupaSwapon)

	def drepturi():
		try:
			chmod(cale, 0o600)
		except OSError:
			_termina(LUCRU_EROARE, "chmod", 1)
			return
		cons.ePopen(("mkswap", "mkswap", cale), dupaMkswap)

	def dupaDd(_date, cod, _extra=None):
		# ca "fallocate ... || dd ...; chmod 600 ... && mkswap ... && swapon ...": drepturile se pun oricum
		drepturi()

	def dupaFallocate(_date, cod, _extra=None):
		if cod == 0:
			drepturi()
			return
		# fallocate lipseste sau nu merge pe acest sistem de fisiere (FAT): dd e mai lent, dar merge oriunde
		cons.ePopen(("dd", "dd", "if=/dev/zero", "of=" + cale, "bs=1M", "count=%d" % MARIME_MB_IMPLICITA), dupaDd)

	cons.ePopen(("fallocate", "fallocate", "-l", "%dM" % MARIME_MB_IMPLICITA, cale), dupaFallocate)
	return True, textLucru(_stare["lucru"])


def opreste(punct, gata=None, consola=None, hm=None):
	"""swapoff pe fisierul de swap al discului `punct` (numai un disc din discuriMontate) sau pe partitia de swap
	`punct` (/dev/sd..., numai una pornita acum). (True, text) sau (False, motivul)."""
	if inLucru():
		return False, _("Se lucrează deja la un fișier de swap. Așteaptă să se termine.")
	if estePartitie(punct):
		# numai o partitie de swap pornita acum (din /proc/swaps)
		if punct not in partitiiActive():
			return False, _("Swap-ul de pe acest disc nu mai e pornit.")
	elif not _discBun(punct, hm):
		return False, _("Discul ales nu mai este montat. Alege din nou.")
	cons = _cons(consola)
	_incepe(OPRESTE, punct, gata)

	def dupaSwapoff(_date, cod, _extra=None):
		if cod == 0:
			# STK0612A: descriptorul tinut deschis spre fisier se inchide, altfel ar opri demontarea curata a discului
			elibereaza(caleSwap(punct))
		_termina(LUCRU_GATA if cod == 0 else LUCRU_EROARE, "swapoff", cod)

	cons.ePopen(("swapoff", "swapoff", caleSwap(punct)), dupaSwapoff)
	return True, textLucru(_stare["lucru"])


# ------------------------------------------------------------------ pornirea singura (0.7.4, Ozgur)

def _ruleaza(args):
	"""Comanda ca lista de argumente, fara shell, cu termen (numai pe firul de lucru)."""
	import subprocess
	# dd de 512 MB pe un stick lent dureaza ~45 s (ZGEMMA H8.2H Plus, 11,5 MB/s)
	p = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
		timeout=600 if args[:1] == ["dd"] else 30, check=False)
	return p.returncode, p.stdout.decode("utf-8", "replace")


def partitiiSwap(text, disc_radacina=None):
	"""Din iesirea lui blkid: partitiile cu TYPE="swap" de pe un disc extern (/dev/sd*), intai cele de pe discul
	imaginii (disc_radacina, de pilda "sda"), apoi in ordinea numelor. O hibernare de PC (swsuspend), zram, loop, mtd si
	memoria interna (mmcblk) nu se iau."""
	gasite = []
	for linie in (text or "").splitlines():
		sursa, sep, date = linie.partition(":")
		sursa = sursa.strip()
		if not sep or not estePartitie(sursa):
			continue
		if dict(_CAMP_BLKID_RX.findall(date)).get("TYPE") != "swap" or sursa in gasite:
			continue
		gasite.append(sursa)
	return sorted(gasite, key=lambda dev: (re.match(r"/dev/(sd[a-z]+)", dev).group(1) != disc_radacina, dev))


def fisiereSwap(radacina=None, cale_mounts=None, lstat=None):
	"""swapfile.hds facute din ecran, de pornit la pornire: pe discul imaginii (radacina pe USB), apoi pe partitiile
	montate ale discurilor externe /dev/sd* (din /proc/mounts, oriunde ar fi montate: /media/..., /run/media/... al
	montarii de la pornire), fara / si /boot. Numai fisiere obisnuite (nu legaturi, nu dosare)."""
	import stat
	lstat = lstat or os.lstat
	puncte = []
	if (radacina or {}).get("fel") == "usb":
		puncte.append("/")
	try:
		with open(cale_mounts or CALE_MOUNTS, encoding="utf-8", errors="surrogateescape") as f:
			for linie in f:
				p = linie.split()
				if len(p) < 3 or p[2] in _FS_FARA_SWAP or p[2].startswith("fuse.") or not estePartitie(p[0]):
					continue
				punct = _decodeaza(p[1])
				if punct not in EXCLUSE:
					puncte.append(punct)
	except OSError:
		pass
	rez = []
	for punct in puncte:
		cale = caleSwap(punct)
		try:
			if stat.S_ISREG(lstat(cale).st_mode) and cale not in rez:
				rez.append(cale)
		except OSError:
			continue
	return rez


def pornesteSingur(ruleaza=None, cale_swaps=None, radacina=None, cale_mounts=None, lstat=None):
	"""Pe firul de lucru: daca nu e niciun swap pornit, swapon pe prima partitie de swap care merge, apoi pe un
	swapfile.hds. {"stare": "deja" | "pornit" | "nimic", "swap": ..., "radacina": felul radacinii, "candidati": [...],
	"erori": [...]} (tot in jurnalul interfetei, ca un raport de la tester sa spuna ce a gasit). Numai swapon."""
	active = [a for a in swapuriActive(cale_swaps) if not _neluat(a)]
	if active:
		return {"stare": "deja", "swap": active[0]}
	ruleaza = ruleaza or _ruleaza
	radacina = _radacinaUsb() if radacina is None else radacina
	disc = radacina.get("disc") if radacina.get("fel") == "usb" else None
	try:
		# numai discurile externe: blkid fara argumente citeste si capatul lui romblock9 (flash-ul NAND al ZGEMMA H8, cu 2
		# blocuri rele marcate din fabrica) si umple dmesg de „I/O error, dev romblock9”
		discuri = discuriBlkid()
		cod, text = ruleaza(["blkid"] + (discuri or [])) if discuri != [] else (2, "")
	except Exception as eroare:
		cod, text = -1, str(eroare)
	erori = []
	# blkid da 2 cand nu gaseste nimic
	candidati = partitiiSwap(text, disc) if cod == 0 else []
	if cod not in (0, 2):
		erori.append("blkid %s" % cod)
	candidati += fisiereSwap(radacina, cale_mounts, lstat)
	urma = {"radacina": radacina.get("fel"), "candidati": list(candidati)}
	for swap in candidati:
		try:
			cod, text = ruleaza(["swapon", swap])
		except Exception as eroare:
			cod, text = -1, str(eroare)
		if cod == 0:
			tine(swap, cale_mounts)
			return dict(urma, stare="pornit", swap=swap, fel=FEL_PARTITIE if estePartitie(swap) else FEL_FISIER,
				erori=erori)
		erori.append("swapon %s: %s %s" % (swap, cod, (text or "").strip()[:120]))
	# 0.8.0 (Eduard, 26.11.2026 22:37, ZGEMMA H8.2H Plus cu 334 MB si fara swap: „să faci, nu accept eșec”): pe
	# receptoarele cu memorie putina, daca nu s-a gasit niciun swap, swapfile.hds se face singur pe primul disc extern
	# cu loc (ext2/3/4, xfs), apoi swapon; la urmatoarea pornire il gaseste fisiereSwap.
	if memorieTotalaMb() < PRAG_MEMORIE_SWAP_AUTOMAT_MB:
		facut = faSingur(ruleaza, cale_mounts, radacina)
		if facut.get("swap"):
			return dict(urma, stare="pornit", swap=facut["swap"], fel=FEL_FISIER, facut=True, erori=erori)
		erori += facut.get("erori", [])
	return dict(urma, stare="nimic", erori=erori)


PRAG_MEMORIE_SWAP_AUTOMAT_MB = 768
# NAV10 (0.8.0): si stickurile FAT32 asa cum vin din magazin (vfat are bmap, deci swapon merge pe un fisier facut cu dd),
# ca omul sa nu fie nevoit sa formateze nimic
_FS_SWAP_AUTOMAT = ("ext2", "ext3", "ext4", "xfs", "vfat")


def discuriBlkid():
	"""/dev/sd* pe receptor; None in afara lui (probele de pe PC: blkid fara argumente)."""
	import glob
	if not os.path.isfile("/proc/partitions"):
		return None
	return sorted(glob.glob("/dev/sd*"))


def memorieTotalaMb(cale="/proc/meminfo"):
	try:
		with open(cale) as f:
			for linie in f:
				if linie.startswith("MemTotal:"):
					return int(linie.split()[1]) // 1024
	except (OSError, ValueError, IndexError):
		pass
	return 1 << 30


def textStick():
	# NAV10: si pe FAT32 (_FS_SWAP_AUTOMAT), iar stickul pus dupa pornire e folosit pe loc (laStick)
	return _("The receiver has little memory (%d MB), so large applications (browser, HbbTV, YouTube) may run slowly or close. Insert a USB stick or disk with at least 1 GB free: the receiver will create swap memory on it automatically, with no buttons to press.") % memorieTotalaMb()


def anuntaStick():
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(textStick(), MessageBox.TYPE_INFO, 30, "HdsSwapStick")
	except Exception as e:
		print("[HdsSwap] anuntul pentru stick: %s" % e)


def _puncteSwapAutomat(linii, radacina=None):
	"""[(dispozitiv, punct)] unde se poate face swapfile.hds singur: intai radacina, cand imaginea merge de pe un stick
	(NAV10: Vu+ Solo SE din imaginea pentru USB are 559 MB si nu are alt disc; radacina e montata ca /dev/root), apoi
	partitiile externe /dev/sd* montate rw, cu un sistem de fisiere din _FS_SWAP_AUTOMAT, fara / si /boot."""
	rez = []
	for linie in linii:
		p = linie.split()
		if len(p) < 4 or p[2] not in _FS_SWAP_AUTOMAT or "ro" in p[3].split(","):
			continue
		punct = _decodeaza(p[1])
		if punct == "/":
			if (radacina or {}).get("fel") == "usb" and ("/", "/") not in rez:
				rez.insert(0, ("/", "/"))
			continue
		if not estePartitie(p[0]) or punct in EXCLUSE:
			continue
		rez.append((p[0], punct))
	return rez


def faSingur(ruleaza=None, cale_mounts=None, radacina=None):
	"""Pe firul de lucru: swapfile.hds de MARIME_MB_IMPLICITA MB pe discul imaginii (radacina pe USB) sau pe prima
	partitie externa montata (ext2/3/4, xfs, vfat) cu loc pentru fisier si MARJA_MB, cu dd, chmod 600, mkswap, swapon.
	{"swap": cale} sau {"erori": [...]}."""
	ruleaza = ruleaza or _ruleaza
	erori = []
	try:
		with open(cale_mounts or CALE_MOUNTS, encoding="utf-8", errors="surrogateescape") as f:
			linii = f.read().splitlines()
	except OSError as e:
		return {"erori": ["mounts: %s" % e]}
	vazute = set()
	for disp, punct in _puncteSwapAutomat(linii, radacina):
		if disp in vazute:
			continue
		vazute.add(disp)
		if (_liber(punct) or 0) < (MARIME_MB_IMPLICITA + MARJA_MB) * 1024 * 1024:
			erori.append("%s: loc putin" % punct)
			continue
		cale = caleSwap(punct)
		if os.path.lexists(cale):
			continue
		cod, text = ruleaza(["dd", "if=/dev/zero", "of=" + cale, "bs=1M", "count=%d" % MARIME_MB_IMPLICITA])
		if cod != 0:
			erori.append("dd %s: %s %s" % (cale, cod, (text or "").strip()[-120:]))
			try:
				os.remove(cale)
			except OSError:
				pass
			continue
		try:
			os.chmod(cale, 0o600)
		except OSError:
			pass
		for comanda in (["mkswap", cale], ["swapon", cale]):
			cod, text = ruleaza(comanda)
			if cod != 0:
				erori.append("%s: %s %s" % (comanda[0], cod, (text or "").strip()[:120]))
				# NAV10: fisierul care nu merge ca swap (de pilda un sistem de fisiere fara bmap) nu ramane pe stick
				try:
					os.remove(cale)
				except OSError:
					pass
				break
		else:
			print("[HdsSwap] swap facut singur: %s" % cale)
			tine(cale, cale_mounts)
			return {"swap": cale}
	return {"erori": erori or ["niciun disc extern cu loc"]}


_pornire = {"ceas": None, "lucru": None, "pas": 0}
# semnul din /tmp (in memorie, sters la repornirea receptorului): incercarile s-au facut la aceasta pornire, deci o
# repornire a interfetei nu mai porneste un swap oprit din ecran (ramane oprit pana la urmatoarea pornire)
CALE_SEMN_PORNIRE = "/tmp/hds-swap-pornire-facuta"


# NAV10 (0.8.0): stickul pus DUPA pornire (anuntul spune „fara nimic de apasat”): pe receptoarele cu memorie putina si fara
# swap, la STICK_ASTEPTARE_S dupa ce Hotplug il anunta (montarea vine dupa), aceeasi pornesteSingur pe un fir
STICK_ASTEPTARE_S = 15
_stick = {"ceas": None}


def _legaHotplug():
	try:
		from Plugins.SystemPlugins.Hotplug.plugin import hotplugNotifier
	except Exception as e:
		print("[HdsSwap] hotplug: %r" % (e,))
		return
	if laStick not in hotplugNotifier:
		hotplugNotifier.append(laStick)


def trebuieSwapAcum(cale_swaps=None):
	"""Receptor cu memorie putina si fara niciun swap pe disc pornit (zram nu conteaza)."""
	if memorieTotalaMb() >= PRAG_MEMORIE_SWAP_AUTOMAT_MB:
		return False
	return not [a for a in swapuriActive(cale_swaps) if not _neluat(a)]


def laStick(device, stare):
	"""hotplugNotifier: "1" = stick sau disc bagat, inainte de montare; altfel scos (STK0612A: swapoff pe swap-ul de pe el)"""
	if stare != "1":
		laScoatere(device)
		return
	if not trebuieSwapAcum():
		return
	try:
		from enigma import eTimer
		if _stick["ceas"] is None:
			_stick["ceas"] = eTimer()
			try:
				_stick["legatura"] = _stick["ceas"].timeout.connect(_dupaStick)
			except AttributeError:
				_stick["ceas"].callback.append(_dupaStick)
		_stick["ceas"].start(STICK_ASTEPTARE_S * 1000, True)
	except Exception as e:
		print("[HdsSwap] stick: %r" % (e,))


def _dupaStick():
	if inLucru() or _pornire["lucru"] is not None or not trebuieSwapAcum():
		return
	from Components.HdsImportSurse import Lucrare

	def gata(rez, eroare):
		global _revizie_inventar
		_pornire["lucru"] = None
		print("[HdsSwap] stick pus: %s" % (eroare or rez))
		if rez and rez.get("stare") == "pornit":
			_inventar["semn"] = None
			_revizie_inventar += 1
	_pornire["lucru"] = Lucrare(pornesteSingur, gata)


def porneste():
	"""Chemat din mytest.py: la INTARZIERI_PORNIRE_S dupa pornire (a doua oara pentru discurile care apar mai tarziu),
	pornesteSingur pe un fir; o data pe pornirea receptorului (CALE_SEMN_PORNIRE), nu la fiecare repornire a
	interfetei. Pe firul enigma2 numai un ceas; nimic pe ecran, rezultatul in jurnal. NAV10: ascultatorul stickurilor
	(laStick) se pune la fiecare pornire a interfetei."""
	_legaHotplug()
	try:
		# STK0612A: swap-urile pe fisier deja pornite (inainte de o repornire a interfetei) au iar descriptorul lor
		tineActive()
	except Exception as e:
		print("[HdsSwap] descriptorii swap-urilor: %r" % (e,))
	if os.path.exists(CALE_SEMN_PORNIRE):
		print("[HdsSwap] pornirea singura s-a facut deja la aceasta pornire a receptorului")
		return
	from enigma import eTimer
	ceas = eTimer()
	try:
		_pornire["legatura"] = ceas.timeout.connect(_incearca)
	except AttributeError:
		ceas.callback.append(_incearca)
	_pornire.update(ceas=ceas, pas=0)
	ceas.start(INTARZIERI_PORNIRE_S[0] * 1000, True)


def _incearca():
	if inLucru() or _pornire["lucru"] is not None:
		_dupaIncercare({"stare": "amanat"}, None)
		return
	from Components.HdsImportSurse import Lucrare
	_pornire["lucru"] = Lucrare(pornesteSingur, _dupaIncercare)


def _dupaIncercare(rez, eroare):
	global _revizie_inventar
	_pornire["lucru"] = None
	print("[HdsSwap] pornirea singura: %s" % (eroare or rez))
	if rez and rez.get("stare") == "pornit":
		# ecranul si pagina recitesc lista
		_inventar["semn"] = None
		_revizie_inventar += 1
	_pornire["pas"] += 1
	pas = _pornire["pas"]
	if (eroare or not rez or rez.get("stare") not in ("pornit", "deja")) and pas < len(INTARZIERI_PORNIRE_S):
		_pornire["ceas"].start((INTARZIERI_PORNIRE_S[pas] - INTARZIERI_PORNIRE_S[pas - 1]) * 1000, True)
		return
	if (rez or {}).get("stare") == "nimic" and memorieTotalaMb() < PRAG_MEMORIE_SWAP_AUTOMAT_MB:
		# Eduard, 26.11.2026 22:41: „să anunțe utilizatorul să bage stick dacă nu are”
		anuntaStick()
	try:
		with open(CALE_SEMN_PORNIRE, "w") as f:
			f.write("%s\n" % (rez or {}).get("stare", "eroare"))
	except OSError as e:
		print("[HdsSwap] semnul pornirii: %s" % e)


# ------------------------------------------------------------------ STK0612A: stickul scos cu swap-ul pornit pe el
# AS543 (06.12.2026, Vu+ Solo2 0.8.0): swap-ul facut singur pe /run/media/<eticheta>-sda1/swapfile.hds a ramas pornit dupa
# ce omul a scos stickul, cu 258 de „Write-error on swap-device” (paginile scrise acolo se pierd, procesele lor cad). Sistemul
# demonteaza stickul lenes (umount -l, udev sau Harddisk), iar dupa aceea calea din /proc/swaps nu mai duce la fisier
# („/swapfile.hds”), deci swapoff pe ea nu mai merge. De aceea: dupa fiecare swapon pe un fisier, un descriptor deschis
# spre el (tine); la scoaterea discului (hotplug, laScoatere) swapoff pe /proc/self/fd/N, care duce la acelasi fisier si
# dupa demontare, pe un fir (interfata nu asteapta), apoi alt loc pentru swap, ca la pornire. O partitie de swap de pe un
# disc scos nu se mai poate opri (dispozitivul nu se mai deschide): se incearca, iar raspunsul ramane in jurnal.

_tinute = {}  # calea fisierului de swap -> {"fd": descriptor deschis, "disp": partitia pe care sta (sda1)}
_PARTITIE_NUME_RX = re.compile(r"^(sd[a-z]+)([0-9]*)$")
_scoatere = {"in_lucru": set(), "lucrari": []}


def _dispozitivPentru(cale, cale_mounts=None):
	"""Partitia (sda1) pe care sta fisierul `cale`: punctul de montare cel mai lung din /proc/mounts care il contine, numai
	pentru dispozitivele /dev/sd*; "" altfel."""
	ales, disp = "", ""
	cale = cale.replace(os.sep, "/")
	try:
		with open(cale_mounts or CALE_MOUNTS, encoding="utf-8", errors="surrogateescape") as f:
			for linie in f:
				p = linie.split()
				if len(p) < 2:
					continue
				punct = _decodeaza(p[1]).replace(os.sep, "/").rstrip("/") or "/"
				if (cale == punct or cale.startswith(punct.rstrip("/") + "/")) and len(punct) >= len(ales):
					ales, disp = punct, (p[0][5:] if estePartitie(p[0]) else "")
	except OSError:
		pass
	return disp


def tine(cale, cale_mounts=None):
	"""Dupa swapon pe un fisier: un descriptor deschis spre el (fara mostenire in procesele copil), ca swapoff sa poata
	gasi fisierul si dupa ce discul a fost scos si demontat lenes. Partitiile nu (dispozitivul scos nu se mai deschide)."""
	if not cale or estePartitie(cale) or _neluat(cale) or cale in _tinute:
		return False
	try:
		fd = os.open(cale, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
	except OSError as e:
		print("[HdsSwap] descriptorul pentru %s: %s" % (cale, e))
		return False
	_tinute[cale] = {"fd": fd, "disp": _dispozitivPentru(cale, cale_mounts)}
	return True


def elibereaza(cale):
	info = _tinute.pop(cale, None)
	if info is not None:
		try:
			os.close(info["fd"])
		except OSError:
			pass


def tineActive(cale_swaps=None, cale_mounts=None):
	"""La pornirea interfetei: descriptorii pentru swap-urile pe fisier pornite deja (calea lor inca duce la fisier)"""
	for cale in swapuriActive(cale_swaps):
		if not estePartitie(cale) and not _neluat(cale) and os.path.isfile(cale):
			tine(cale, cale_mounts)


def _eDinDisc(nume, device):
	"""partitia `nume` (sda1) e chiar `device` sau o partitie a discului `device` (sda)"""
	if not nume or not device:
		return False
	if nume == device:
		return True
	m = _PARTITIE_NUME_RX.match(nume)
	return bool(m and m.group(1) == device and m.group(2))


def _exista(nume):
	return os.path.exists("/sys/class/block/" + nume)


def swapuriScoase(device, active=None, exista=None, cale_mounts=None):
	"""Swap-urile de oprit cand discul sau partitia `device` (sda, sda1) a fost scoasa: [{"cale", "swapoff"}], cu
	"swapoff" calea de dat lui swapoff (pentru fisierele tinute, /proc/self/fd/N). Si cele al caror disc nu mai exista."""
	exista = exista or _exista
	active = swapuriActive() if active is None else active
	rez, vazute = [], set()
	for cale, info in sorted(_tinute.items()):
		disp = info.get("disp") or ""
		if disp and (_eDinDisc(disp, device) or not exista(disp)):
			rez.append({"cale": cale, "swapoff": "/proc/self/fd/%d" % info["fd"]})
			vazute.add(cale)
	for cale in active:
		if cale in vazute or _neluat(cale):
			continue
		if estePartitie(cale):
			nume = cale[5:]
			if _eDinDisc(nume, device) or not exista(nume):
				rez.append({"cale": cale, "swapoff": cale})
		elif os.path.isfile(cale):
			disp = _dispozitivPentru(cale, cale_mounts)
			if disp and (_eDinDisc(disp, device) or not exista(disp)):
				rez.append({"cale": cale, "swapoff": cale})
	return rez


def _swapoff(cale):
	"""swapoff(2) chiar din procesul interfetei (/proc/self/fd/N e al ei), prin libc; fara ctypes, comanda swapoff cu
	/proc/<pid>/fd/N. (cod, text)"""
	try:
		import ctypes
		import ctypes.util
		libc = ctypes.CDLL(ctypes.util.find_library("c") or None, use_errno=True)
		if libc.swapoff(cale.encode("utf-8", "surrogateescape")) == 0:
			return 0, ""
		e = ctypes.get_errno()
		return e or -1, os.strerror(e) if e else "?"
	except (ImportError, OSError, AttributeError) as eroare:
		cale = cale.replace("/proc/self/", "/proc/%d/" % os.getpid())
		try:
			return _ruleaza(["swapoff", cale])
		except Exception as e:
			return -1, "%s; %s" % (eroare, e)


def opresteScoase(tinte, swapoff=None):
	"""Pe firul de lucru: swapoff pe fiecare (swapuriScoase), apoi descriptorul inchis. [{"cale", "cod", "text"}]"""
	swapoff = swapoff or _swapoff
	rez = []
	for t in tinte:
		try:
			cod, text = swapoff(t["swapoff"])
		except Exception as e:
			cod, text = -1, str(e)
		rez.append({"cale": t["cale"], "cod": cod, "text": (text or "").strip()[:120]})
		# descriptorul ramane cand swapoff a cazut altfel decat „nu e swap” (EINVAL): ramane calea de reincercare
		if t["cale"] in _tinute and cod in (0, 22):
			elibereaza(t["cale"])
	return rez


def _scoateSiAlege(tinte):
	rez = {"oprite": opresteScoase(tinte)}
	# ca la pornire: pe un receptor cu memorie putina, alt disc cu loc primeste swap-ul (sau nimic, fara mesaj nou)
	if trebuieSwapAcum():
		rez["nou"] = pornesteSingur()
	return rez


def laScoatere(device):
	"""hotplug: discul sau partitia `device` a fost scoasa. Swap-ul de pe ea se opreste imediat, pe un fir (fara sa
	astepte interfata), apoi swap-ul trece pe alt disc daca receptorul are nevoie."""
	try:
		# Hotplug anunta si partitia (sda1), si discul (sda): un swap se opreste o singura data
		tinte = [t for t in swapuriScoase(device) if t["cale"] not in _scoatere["in_lucru"]]
	except Exception as e:
		print("[HdsSwap] stick scos: %r" % (e,))
		return
	if not tinte:
		return
	print("[HdsSwap] %s scos: opresc swap-ul %s" % (device, ", ".join(t["cale"] for t in tinte)))
	_scoatere["in_lucru"].update(t["cale"] for t in tinte)
	lucru = {}

	def gata(rez, eroare):
		global _revizie_inventar
		print("[HdsSwap] stick scos, swap: %s" % (eroare or rez))
		for t in tinte:
			_scoatere["in_lucru"].discard(t["cale"])
		if lucru.get("l") in _scoatere["lucrari"]:
			_scoatere["lucrari"].remove(lucru["l"])
		_inventar["semn"] = None
		_revizie_inventar += 1
	try:
		from Components.HdsImportSurse import Lucrare
		# Lucrare cere sa fie tinuta in viata pana la sfarsit (eTimer-ul ei)
		lucru["l"] = Lucrare(lambda: _scoateSiAlege(tinte), gata)
		_scoatere["lucrari"].append(lucru["l"])
	except Exception as e:
		print("[HdsSwap] firul pentru swapoff: %r" % (e,))
		gata(_scoateSiAlege(tinte), None)
