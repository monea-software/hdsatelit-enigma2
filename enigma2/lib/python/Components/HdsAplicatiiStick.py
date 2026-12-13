# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# NAV8 (0.8.0, Eduard 26.11.2026 07:50: „Pai nu poate sa instaleze pe stick sau hdd extern?”): aplicatiile mari (acum navigatorul
# web) se instaleaza pe un stick sau pe un disc USB cand nu incap in memoria interna (ZGEMMA H8: rootfs-ul are ~173 MB liberi,
# navigatorul cere ~170). Cum fac si imaginile OE-Alliance la „install to USB”: opkg cu o destinatie a lui (opkg install -d),
# apoi legaturi din memoria interna spre fisierele de pe stick (ca ipkg-link / GNU stow), ca programul sa porneasca de unde il
# cauta (/usr/bin, /usr/lib, /usr/libexec, /usr/share). Stickul trebuie sa aiba un sistem de fisiere cu legaturi si drepturi
# (ext2/3/4 si celelalte de Linux); pe FAT32, exFAT sau NTFS pachetele nu se pot desface.
#
# Legaturile din /usr trec printr-o SINGURA legatura stabila in memoria interna, RADACINA (/etc/hds-stick/radacina ->
# <stick>/hds-aplicatii), deci un stick montat altundeva data viitoare (/media/usb in loc de /media/hdd) se leaga iar schimband
# numai acea legatura. Destinatia opkg NU mai trece prin ea (STK0612A, mai jos): e calea reala a stickului.
# Stickul e recunoscut dupa fisierul hds/id (acelasi numar si in /etc/hds-stick/id). Fara stick, legaturile raman fara tinta
# (Enigma2 nu le foloseste; navigatorul e un proces separat) si destinatia opkg se scoate, ca actualizarile sa nu scrie nimic.
# Separat de partea a doua a lui Vu+ Solo SE (Components/HdsParteaDoua: alta destinatie, alt inventar, alte fisiere).
import os
import posixpath
import re
import subprocess
import time



def _(text):
    """Traducerea mesajelor la folosire; uneltele PC pastreaza sursa."""
    try:
        from builtins import _ as translate
    except ImportError:
        return text
    return translate(text)

DOSAR = "etc/hds-stick"
RADACINA = "etc/hds-stick/radacina"          # legatura stabila spre <stick>/hds-aplicatii
FISIER_ID = "etc/hds-stick/id"
FISIER_LEGATURI = "etc/hds-stick/legaturi"
FISIER_PACHETE = "etc/hds-stick/pachete"     # STK0512A: pachetele de pe stick, la ultima legare
# STK0512A (05.12.2026): opkg citeste /etc/opkg/*.conf in ordine alfabetica, iar PRIMA destinatie citita e cea implicita.
# „hds-stick.conf” venea inaintea lui opkg.conf (unde sta `dest root /`), deci cat stickul era legat orice `opkg install`
# fara -d (Extensii, drivere, limbi, actualizarea imaginii) punea pachetele noi pe stick, fara legaturi (dovedit cu opkg
# 0.10.0 din imagine: „Installing ... on hdsstick”). Numele de acum vine dupa opkg.conf; cel vechi se scoate la prima
# reparare (pornirea interfetei, stick pus sau scos).
OPKG_CONF = "etc/opkg/zz-hds-stick.conf"
OPKG_CONF_VECHI = "etc/opkg/hds-stick.conf"
DEST = "hdsstick"
DOSAR_STICK = "hds-aplicatii"
# STK0612A (06.12.2026, AS543 pe un Vu+ Solo2 0.8.0): destinatia opkg era legatura stabila. opkg 0.10.0 desface cu
# ARCHIVE_EXTRACT_UNLINK, iar pentru o intrare HARDLINK libarchive verifica tinta legaturii tari si STERGE orice legatura
# simbolica din mijlocul caii (check_symlinks_fsobj), apoi face dosarele lipsa: /etc/hds-stick/radacina devenea un dosar
# adevarat in memoria interna si restul pachetului (navigatorul, ~170 MB) s-ar fi desfacut acolo. Dovedit in receptorul
# virtual cu opkg-ul imaginii (R/STK0612A/proba_cauza_hardlink.py). Acum destinatia opkg e calea reala a stickului
# (<punct>/hds-aplicatii, fara nicio legatura in ea); listele pachetelor au deci in fata fie calea stabila (cele puse din
# 0.8.0), fie calea reala de atunci: relDinLista le citeste pe amandoua.
_PREFIX_LISTA = re.compile(r"^(?:/etc/hds-stick/radacina|/[^\t]*?/" + re.escape(DOSAR_STICK) + r")(?=/|$)")
# sistemele de fisiere pe care opkg poate desface pachetele (legaturile bibliotecilor, bitul de executie)
FS_BUNE = ("ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "jfs", "reiserfs", "nilfs2")
FS_FARA_LEGATURI = ("vfat", "msdos", "exfat", "fuseblk", "ntfs", "ntfs3")
DISPOZITIV_USB = r"^/dev/sd[a-z]+[0-9]*$"
# numai aceste radacini se leaga; /etc numai fisierele care nu exista (configurarea bazei ramane a bazei)
RADACINI = ("usr/", "etc/")
REZERVA_STICK_MIB = 64
# in memoria interna ramane loc pentru setari, lista de canale, ghid si actualizari (H8: „lasam loc pentru setari”)
REZERVA_INTERN_MIB = 64
# unde merge instalarea (planLoc)
INTERN, STICK, FARA_STICK, STICK_LIPSA = "intern", "stick", "fara-stick", "stick-lipsa"


def _c(rad, rel):
	return os.path.join(rad or "/", *rel.split("/"))


def _caleStabila():
	return "/" + RADACINA


def _decodeaza(text):
	return text.replace("\\040", " ").replace("\\011", "\t").replace("\\012", "\n").replace("\\134", "\\")


def montari(rad=None):
	rez = []
	try:
		with open(_c(rad, "proc/mounts"), encoding="utf-8", errors="replace") as f:
			for rand in f:
				p = rand.split()
				if len(p) >= 4:
					rez.append((_decodeaza(p[0]), _decodeaza(p[1]), p[2], p[3]))
	except (IOError, OSError):
		pass
	return rez


def liberMib(cale):
	try:
		s = os.statvfs(cale)
	except (OSError, AttributeError):
		return -1
	return s.f_bavail * s.f_frsize // (1024 * 1024)


def _stocari(rad=None):
	"""[(dispozitiv, punct, fs, rw)]: stickurile si discurile USB/SATA externe montate in /media sau /run/media, o data pe
	dispozitiv (punctul din /media intai: /media/hdd e numele vazut de om)"""
	pe_disp = {}
	for disp, punct, fs, opt in montari(rad):
		if not re.match(os.environ.get("HDS_STICK_DISPOZITIV") or DISPOZITIV_USB, disp):
			continue
		if not (punct.startswith("/media/") or punct.startswith("/run/media/")):
			continue
		rw = "ro" not in opt.split(",")
		vechi = pe_disp.get(disp)
		if vechi is None or (vechi[1].startswith("/run/") and punct.startswith("/media/")):
			pe_disp[disp] = (disp, punct, fs, rw)
	return sorted(pe_disp.values(), key=lambda x: x[1])


def locuri(rad=None, liber=None):
	"""Stocarile pe care se poate instala: [{punct, fs, liber_mib, dispozitiv}], cel mai mult loc intai. `liber` (teste)
	inlocuieste statvfs."""
	rez = []
	for disp, punct, fs, rw in _stocari(rad):
		if fs not in FS_BUNE or not rw:
			continue
		cale = _c(rad, punct.lstrip("/"))
		l = liber(cale) if liber else liberMib(cale)
		if l < 0:
			continue
		rez.append({"punct": punct, "fs": fs, "liber_mib": l, "dispozitiv": disp})
	rez.sort(key=lambda x: -x["liber_mib"])
	return rez


def numeFs(fs):
	"""numele sistemului de fisiere asa cum il stie omul"""
	return {"vfat": "FAT32", "msdos": "FAT", "exfat": "exFAT", "fuseblk": "NTFS", "ntfs": "NTFS", "ntfs3": "NTFS"}.get(fs, fs)


def stocariFaraLegaturi(rad=None):
	"""Stickurile puse care nu se pot folosi pentru aplicatii (FAT32, exFAT, NTFS): [{punct, fs}]"""
	return [{"punct": p, "fs": fs} for _d, p, fs, _rw in _stocari(rad) if fs in FS_FARA_LEGATURI]


def _citeste(cale):
	try:
		with open(cale, encoding="utf-8") as f:
			return f.read().strip()
	except (IOError, OSError):
		return ""


def idLegat(rad=None):
	v = _citeste(_c(rad, FISIER_ID))
	return v if re.match(r"^[A-Za-z0-9-]{8,64}$", v) else ""


def gasesteStick(rad=None):
	"""Punctul de montare al stickului legat (cel cu hds-aplicatii/hds/id = /etc/hds-stick/id), sau "" """
	ident = idLegat(rad)
	if not ident:
		return ""
	for _d, punct, _fs, _rw in _stocari(rad):
		if _citeste(os.path.join(_c(rad, punct.lstrip("/")), DOSAR_STICK, "hds", "id")) == ident:
			return punct
	return ""


def _scrieAtomic(cale, text):
	os.makedirs(os.path.dirname(cale), exist_ok=True)
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8", newline="\n") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _scrieDacaAltfel(cale, text):
	if _citeste(cale) == text.strip():
		return False
	_scrieAtomic(cale, text)
	return True


def _numaiDosare(cale):
	"""True cand sub `cale` nu e niciun fisier si nicio legatura (numai dosare goale)"""
	for _d, _ds, fisiere in os.walk(cale):
		if fisiere:
			return False
	for d, ds, _f in os.walk(cale):
		if any(os.path.islink(os.path.join(d, x)) for x in ds):
			return False
	return True


def _dosarDeoparte(rad):
	"""STK0612A: RADACINA e un dosar adevarat in memoria interna (lasat de opkg cand destinatia trecea prin legatura, vezi
	_PREFIX_LISTA). Numai cu dosare goale se sterge; cu fisiere se muta deoparte, intreg, langa ea
	(radacina.dosar-<data>), ca nimic sa nu se piarda si legatura sa poata fi refacuta. Intoarce noul nume sau ""."""
	cale = _c(rad, RADACINA)
	if not os.path.isdir(cale) or os.path.islink(cale):
		if os.path.lexists(cale) and not os.path.islink(cale):
			# un fisier obisnuit in locul legaturii: tot deoparte
			nou = cale + ".fisier-" + time.strftime("%Y%m%d-%H%M%S")
			os.replace(cale, nou)
			print("[HdsAplicatiiStick] %s era fisier, mutat la %s" % (cale, nou))
			return nou
		return ""
	if _numaiDosare(cale):
		import shutil
		shutil.rmtree(cale)
		print("[HdsAplicatiiStick] %s era dosar gol in memoria interna: sters" % cale)
		return ""
	nou = cale + ".dosar-" + time.strftime("%Y%m%d-%H%M%S")
	os.rename(cale, nou)
	print("[HdsAplicatiiStick] %s era dosar cu fisiere in memoria interna: mutat la %s" % (cale, nou))
	return nou


def _legaturaStabila(rad, punct):
	"""RADACINA -> <punct>/hds-aplicatii (schimbata numai cand e alta; atomic, prin rename). Un dosar adevarat gasit in
	locul ei (STK0612A) se scoate intai (_dosarDeoparte)."""
	cale = _c(rad, RADACINA)
	# relativa (../../media/hdd/hds-aplicatii): duce la acelasi loc si intr-o radacina de proba sau de copie
	tinta = posixpath.relpath(punct.rstrip("/") + "/" + DOSAR_STICK, "/" + posixpath.dirname(RADACINA))
	try:
		if os.readlink(cale) == tinta:
			return False
	except OSError:
		pass
	_dosarDeoparte(rad)
	os.makedirs(os.path.dirname(cale), exist_ok=True)
	nou = cale + ".nou"
	if os.path.lexists(nou):
		if os.path.isdir(nou) and not os.path.islink(nou):
			import shutil
			shutil.rmtree(nou)
		else:
			os.remove(nou)
	os.symlink(tinta, nou)
	os.replace(nou, cale)
	return True


def destinatieReala(rad, punct):
	"""STK0612A: calea reala (fara legaturi) a dosarului hds-aplicatii de pe stickul montat la `punct`, asa cum o vede
	receptorul ("/media/hdd/hds-aplicatii"), sau "" cand stickul nu e montat acolo acum, dosarul lipseste ori e o legatura,
	sau calea are spatii (opkg.conf nu le poate scrie). Asta e destinatia opkg: libarchive nu mai are nicio legatura de sters."""
	if not punct or not any(p == punct for _d, p, _fs, _rw in _stocari(rad)):
		return ""
	baza = os.path.realpath(_c(rad, ""))
	real = os.path.realpath(_c(rad, punct.lstrip("/")))
	d = os.path.join(real, DOSAR_STICK)
	if not os.path.isdir(d) or os.path.islink(d):
		return ""
	rel = os.path.relpath(real, baza).replace(os.sep, "/")
	if rel == "." or rel.startswith("../") or rel == "..":
		return ""
	cale = "/" + rel.strip("/") + "/" + DOSAR_STICK
	if re.search(r"\s", cale):
		return ""
	return cale


def puneDestinatiaOpkg(rad, pornita, punct=None):
	"""Scrie destinatia opkg a stickului (pornita) sau o scoate. STK0612A: destinatia e calea reala a stickului
	(destinatieReala), nu legatura stabila; cand stickul legat nu e montat sau dosarul lui lipseste, destinatia iese (o
	instalare spre un stick lipsa ar scrie in memoria interna, /media e pe radacina). Intoarce True cand s-a schimbat."""
	vechi = _c(rad, OPKG_CONF_VECHI)
	if os.path.lexists(vechi):
		# STK0512A: numele vechi facea din stick destinatia implicita a oricarui opkg install
		os.remove(vechi)
	cale = _c(rad, OPKG_CONF)
	scrisa = _destinatieScrisa(rad)
	real = ""
	if pornita:
		real = destinatieReala(rad, punct or gasesteStick(rad))
	if real:
		schimbat = _scrieDacaAltfel(cale, "# HD Satelit: aplicatiile instalate pe stick (numai cat stickul e pus)\n"
			"dest %s %s\n" % (DEST, real))
	else:
		schimbat = os.path.lexists(cale)
		if schimbat:
			os.remove(cale)
	if scrisa and scrisa != real:
		_curataUrmaInterna(rad, scrisa)
	return schimbat


def _prefixNou(cale, real):
	"""`cale` dintr-o lista sau din Conffiles, cu prefixul real `real` cand avea un prefix real VECHI (alt punct de
	montare); None cand ramane asa (legatura stabila, prefixul de acum, alta cale)"""
	m = _PREFIX_LISTA.match(cale)
	if not m or m.group(0) in (real, _caleStabila()):
		return None
	return real + cale[m.end():]


def aliniazaListe(rad, real):
	"""STK0612A: listele (.list) si Conffiles din baza opkg a stickului au in fata calea destinatiei de la instalare. Dupa
	ce stickul a fost montat altundeva (/media/usb in loc de /media/hdd), opkg ar sterge sau actualiza fisierele de la
	vechea cale (dovedit: o extensie stearsa ramanea pe stick). Inainte de opkg (destinatieGata) si la repara, prefixul real
	vechi devine cel de acum; cele cu legatura stabila (din 0.8.0) raman, merg prin ea. Semnul hds/prefix de pe stick sare
	citirea cand nu s-a schimbat nimic. Intoarce cate fisiere s-au rescris."""
	if not real or not real.startswith("/") or not real.rstrip("/").endswith("/" + DOSAR_STICK):
		return 0
	baza = _c(rad, real.strip("/"))
	semn = os.path.join(baza, "hds", "prefix")
	if _citeste(semn) == real:
		return 0
	dosar = os.path.join(baza, "var", "lib", "opkg")
	rescrise = 0
	fisiere = []
	try:
		fisiere = [os.path.join(dosar, "info", n) for n in sorted(os.listdir(os.path.join(dosar, "info"))) if n.endswith(".list")]
	except OSError:
		pass
	for cale in fisiere:
		try:
			with open(cale, encoding="utf-8", errors="surrogateescape") as f:
				randuri = f.read().split("\n")
		except (IOError, OSError):
			continue
		noi, schimbat = [], False
		for r in randuri:
			camp, sep, rest = r.partition("\t")
			nou = _prefixNou(camp, real)
			if nou is not None:
				r, schimbat = nou + sep + rest, True
			noi.append(r)
		if schimbat:
			_scrieAtomicOctet(cale, "\n".join(noi))
			rescrise += 1
	stare = os.path.join(dosar, "status")
	try:
		with open(stare, encoding="utf-8", errors="surrogateescape") as f:
			randuri = f.read().split("\n")
	except (IOError, OSError):
		randuri = None
	if randuri is not None:
		noi, schimbat = [], False
		for r in randuri:
			if r.startswith(" /"):
				camp, sep, rest = r[1:].partition(" ")
				nou = _prefixNou(camp, real)
				if nou is not None:
					r, schimbat = " " + nou + sep + rest, True
			noi.append(r)
		if schimbat:
			_scrieAtomicOctet(stare, "\n".join(noi))
			rescrise += 1
	if os.path.isdir(os.path.join(baza, "hds")):
		_scrieAtomic(semn, real + "\n")
	if rescrise:
		print("[HdsAplicatiiStick] listele de pe stick aduse la %s: %d fisiere" % (real, rescrise))
	return rescrise


def _scrieAtomicOctet(cale, text):
	"""ca _scrieAtomic, cu octetii pastrati (numele de fisiere din liste pot avea orice octeti)"""
	nou = cale + ".nou"
	with open(nou, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def _destinatieScrisa(rad):
	"""calea destinatiei hdsstick din fisierul opkg al stickului, sau "" """
	for rand in _citeste(_c(rad, OPKG_CONF)).splitlines():
		p = rand.split()
		if len(p) >= 3 and p[0] == "dest" and p[1] == DEST:
			return p[2]
	return ""


def _curataUrmaInterna(rad, cale):
	"""STK0612A: cu stickul scos si destinatia opkg inca scrisa, orice opkg (si `opkg update`) face
	<punct>/hds-aplicatii/var/lib/opkg cu o stare goala in memoria interna (/media e pe radacina; dovedit in receptorul
	virtual). Se sterge numai cand nu e pe nimic montat in afara radacinii si nu are niciun fisier cu continut (deci niciun
	pachet). Nu arunca."""
	try:
		if not cale.startswith("/") or not cale.rstrip("/").endswith("/" + DOSAR_STICK) or cale.startswith("/etc/"):
			return False
		for _d, p, _fs, _o in montari(rad):
			if p not in ("/", "") and (cale == p or cale.startswith(p.rstrip("/") + "/")):
				return False
		d = _c(rad, cale.strip("/"))
		if not os.path.isdir(d) or os.path.islink(d):
			return False
		for dd, ds, fs in os.walk(d):
			if any(os.path.islink(os.path.join(dd, x)) for x in ds):
				return False
			for f in fs:
				p = os.path.join(dd, f)
				if os.path.islink(p) or os.path.getsize(p) > 0:
					return False
		import shutil
		shutil.rmtree(d)
		print("[HdsAplicatiiStick] urma goala a destinatiei opkg din memoria interna stearsa: %s" % cale)
		return True
	except Exception as e:
		print("[HdsAplicatiiStick] urma destinatiei: %r" % (e,))
		return False


def destinatieGata(rad=None):
	"""STK0612A: chiar inainte de ORICE opkg spre hdsstick (instalare, actualizare, stergere; televizor, pagina web,
	navigatorul pus singur, calibrarea): stickul legat e montat, are dosarul hds-aplicatii, legatura stabila e legatura (un
	dosar gasit in locul ei se scoate) si destinatia opkg e calea reala a stickului. Altfel destinatia opkg iese, ca opkg sa
	nu scrie nimic in memoria interna. Garda de loc, nu de siguranta: apara memoria interna mica a receptorului.
	None = gata, altfel textul pentru om."""
	text = _("Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.")
	try:
		punct = gasesteStick(rad) if idLegat(rad) else ""
		real = destinatieReala(rad, punct) if punct else ""
		if not real:
			puneDestinatiaOpkg(rad, False)
			return text
		_legaturaStabila(rad, punct)
		puneDestinatiaOpkg(rad, True, punct)
		if not os.path.islink(_c(rad, RADACINA)) or not os.path.isfile(_c(rad, OPKG_CONF)):
			puneDestinatiaOpkg(rad, False)
			return text
		aliniazaListe(rad, real)
		return None
	except Exception as e:
		print("[HdsAplicatiiStick] destinatieGata: %r" % (e,))
		try:
			puneDestinatiaOpkg(rad, False)
		except Exception:
			pass
		return text


def _idNou():
	try:
		with open("/proc/sys/kernel/random/uuid") as f:
			return f.read().strip()
	except (IOError, OSError):
		import random
		return "%08x-%04x-%04x" % (random.getrandbits(32), random.getrandbits(16), random.getrandbits(16))


def leaga(punct, rad=None):
	"""Pregateste stickul de la `punct` (dosarul hds-aplicatii si numarul lui) si il leaga de receptor. Daca un stick e deja
	legat si e pus, il pastreaza pe acela. (bine, punct sau mesaj)"""
	vechi = gasesteStick(rad)
	if vechi:
		# STK0612A: destinatia opkg (calea reala) inaintea legaturii, apoi garda: fara destinatie nu se instaleaza nimic
		puneDestinatiaOpkg(rad, True, vechi)
		_legaturaStabila(rad, vechi)
		if destinatieGata(rad):
			return False, _("stocarea %s nu se poate folosi (lipseste, e numai pentru citire sau nu are legaturi)") % vechi
		return True, vechi
	if not any(l["punct"] == punct for l in locuri(rad)):
		return False, _("stocarea %s nu se poate folosi (lipseste, e numai pentru citire sau nu are legaturi)") % punct
	d = os.path.join(_c(rad, punct.lstrip("/")), DOSAR_STICK)
	ident = _citeste(os.path.join(d, "hds", "id"))
	if not re.match(r"^[A-Za-z0-9-]{8,64}$", ident):
		ident = _idNou()
		_scrieAtomic(os.path.join(d, "hds", "id"), ident + "\n")
	_scrieAtomic(_c(rad, FISIER_ID), ident + "\n")
	puneDestinatiaOpkg(rad, True, punct)
	_legaturaStabila(rad, punct)
	if destinatieGata(rad):
		return False, _("stocarea %s nu se poate folosi (lipseste, e numai pentru citire sau nu are legaturi)") % punct
	return True, punct


# ---------------------------------------------------------------- pachetele de pe stick si legaturile

def _dosarOpkg(rad):
	return os.path.join(_c(rad, RADACINA), "var", "lib", "opkg")


def instalate(rad=None):
	"""{nume: versiune} din status-ul destinatiei de pe stick (gol fara stick)"""
	rez = {}
	try:
		with open(os.path.join(_dosarOpkg(rad), "status"), encoding="utf-8", errors="replace") as f:
			strofe = f.read().split("\n\n")
	except (IOError, OSError):
		return rez
	for s in strofe:
		d = {}
		for rand in s.splitlines():
			k, _sep, v = rand.partition(":")
			if _sep and not rand.startswith(" "):
				d[k.strip().lower()] = v.strip()
		st = d.get("status", "").split()
		if d.get("package") and "installed" in st and "not-installed" not in st:
			rez[d["package"]] = d.get("version", "")
	return rez


def relDinLista(rand):
	"""Calea unui rand din lista (.list) unui pachet de pe stick fata de dosarul hds-aplicatii ("usr/bin/x"), fara prefixul
	destinatiei: legatura stabila (pachetele puse din 0.8.0) sau calea reala a stickului (din STK0612A, oricare punct de
	montare de atunci). "" pentru dosarul insusi, None pentru o cale care nu e a destinatiei."""
	cale = (rand or "").split("\t", 1)[0].strip()
	m = _PREFIX_LISTA.match(cale)
	if not m:
		return None
	return cale[m.end():].strip("/")


def fisiereDestinatie(rad=None):
	"""{cale relativa: pachet} pentru fisierele (si legaturile) pachetelor de pe stick, numai sub RADACINI"""
	info = os.path.join(_dosarOpkg(rad), "info")
	rez = {}
	try:
		nume = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		return rez
	baza = _c(rad, RADACINA)
	for n in nume:
		try:
			with open(os.path.join(info, n), encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError):
			continue
		for r in randuri:
			r = relDinLista(r)
			if not r or ".." in r.split("/") or not r.startswith(RADACINI):
				continue
			p = os.path.join(baza, *r.split("/"))
			if os.path.isdir(p) and not os.path.islink(p):
				continue
			rez.setdefault(r, n[:-5])
	return rez


def _tinta(rel):
	return _caleStabila().rstrip("/") + "/" + rel


def _aNoastra(cale, tinta):
	try:
		return os.path.islink(cale) and os.readlink(cale) == tinta
	except OSError:
		return False


def _peStick(cale, rad=None):
	"""True cand `cale` (o cale din memoria interna) duce, prin legaturi, in dosarul de pe stick"""
	try:
		r = os.path.realpath(cale)
		s = os.path.realpath(_c(rad, RADACINA))
	except OSError:
		return False
	return r == s or r.startswith(s.rstrip("/") + "/")


def citesteInventar(rad=None):
	rez = {}
	try:
		with open(_c(rad, FISIER_LEGATURI), encoding="utf-8") as f:
			for rand in f:
				p = rand.rstrip("\n").split("\t")
				if len(p) == 2 and p[0] and p[1]:
					rez[p[0]] = p[1]
	except (IOError, OSError):
		pass
	return rez


def _scrieInventar(rad, inv):
	_scrieDacaAltfel(_c(rad, FISIER_LEGATURI), "".join("%s\t%s\n" % (k, inv[k]) for k in sorted(inv)))


def legaturiDorite(rad=None, inventar=None):
	"""({cale: tinta}, [conflicte]): pentru fiecare fisier de pe stick, cel mai inalt dosar care nu exista in memoria interna
	(sau e deja legatura noastra); cand toti parintii exista ca dosare ale bazei, fisierul insusi. O cale ocupata de baza
	(fisier sau legatura straina) e conflict: fisierul bazei ramane, nu il acopar."""
	inventar = inventar or {}
	dorite, conflicte = {}, []
	for rel in sorted(fisiereDestinatie(rad)):
		parti = rel.split("/")
		for i in range(2, len(parti) + 1):
			p = "/".join(parti[:i])
			if p in dorite:
				break
			full = _c(rad, p)
			t = _tinta(p)
			if not os.path.lexists(full) or _aNoastra(full, t) or (p in inventar and _aNoastra(full, inventar[p])):
				dorite[p] = t
				break
			if i < len(parti) and os.path.isdir(full) and not _peStick(full, rad):
				continue
			conflicte.append(p)
			break
	return dorite, sorted(set(conflicte))


def reconciliaza(rad=None, numai_scoate=False):
	"""Aduce legaturile din memoria interna la listele pachetelor de pe stick. Scoate numai legaturile din inventar care
	sunt inca ale noastre. {"puse", "scoase", "conflicte"}"""
	inv = citesteInventar(rad)
	dorite, conflicte = ({}, []) if numai_scoate else legaturiDorite(rad, inv)
	puse, scoase = [], []
	for rel in sorted(inv, key=lambda x: -x.count("/")):
		if dorite.get(rel) == inv[rel]:
			continue
		full = _c(rad, rel)
		if _aNoastra(full, inv[rel]):
			os.remove(full)
			scoase.append(rel)
		del inv[rel]
	for rel in sorted(dorite, key=lambda x: x.count("/")):
		full = _c(rad, rel)
		if _aNoastra(full, dorite[rel]):
			inv[rel] = dorite[rel]
			continue
		parinte = os.path.dirname(full)
		if os.path.lexists(full) or not os.path.isdir(parinte) or _peStick(parinte, rad):
			conflicte.append(rel)
			continue
		os.symlink(dorite[rel], full)
		inv[rel] = dorite[rel]
		puse.append(rel)
	_scrieInventar(rad, inv)
	if not numai_scoate and gasesteStick(rad):
		# STK0512A: numele pachetelor de pe stick raman stiute in memoria interna si cand stickul e scos (pachetPeStickLipsa)
		_scrieDacaAltfel(_c(rad, FISIER_PACHETE), "".join("%s\n" % n for n in sorted(instalate(rad))))
	return {"puse": puse, "scoase": scoase, "conflicte": sorted(set(conflicte))}


def _ruleaza(argv, timp=120):
	try:
		return subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timp).returncode
	except (OSError, subprocess.SubprocessError):
		return -1


def dupaInstalare(rad=None):
	"""Dupa opkg install -d: legaturile, apoi cache-ul bibliotecilor si al fonturilor (scripturile pachetelor au rulat
	inainte ca legaturile sa existe)"""
	r = reconciliaza(rad)
	if not rad or rad == "/":
		if os.access("/sbin/ldconfig", os.X_OK):
			_ruleaza(["/sbin/ldconfig"], 120)
		if os.access("/usr/bin/fc-cache", os.X_OK):
			_ruleaza(["/usr/bin/fc-cache", "-s"], 300)
	return r


def repara(rad=None):
	"""La pornirea interfetei si la fiecare stick pus sau scos: leaga stickul cu aplicatii (oriunde e montat acum), pune
	destinatia opkg si legaturile; fara stick scoate destinatia opkg. Intoarce FARA (nimic pe stick), STICK sau STICK_LIPSA.
	Nu arunca."""
	try:
		if not idLegat(rad):
			puneDestinatiaOpkg(rad, False)
			return "fara"
		punct = gasesteStick(rad)
		if not punct:
			puneDestinatiaOpkg(rad, False)
			return STICK_LIPSA
		# STK0512A/STK0612A: destinatia opkg intai (numele vechi iese, calea reala intra) si apoi legatura: altfel o
		# legatura care nu se poate face (un dosar in locul ei) lasa numele vechi, adica stickul destinatie implicita
		puneDestinatiaOpkg(rad, True, punct)
		_legaturaStabila(rad, punct)
		try:
			# un opkg pornit acum ar rescrie la iesire starea cu caile vechi; destinatieGata le aliniaza inaintea
			# urmatorului opkg spre stick
			if not _opkgOcupat(rad):
				aliniazaListe(rad, destinatieReala(rad, punct) or _destinatieScrisa(rad))
		except Exception as e:
			print("[HdsAplicatiiStick] listele de pe stick: %r" % (e,))
		reconciliaza(rad)
		return STICK
	except Exception as e:
		print("[HdsAplicatiiStick] repara: %r" % (e,))
		try:
			puneDestinatiaOpkg(rad, False)
		except Exception:
			pass
		return "eroare"


def reparaRepede(rad=None):
	"""Ca repara, fara reconcilierea legaturilor (care citeste toate listele de pe stick): numai legatura stabila spre
	stickul legat, oriunde e montat acum, si destinatia opkg. Pentru prima citire a pluginurilor (PluginComponent), pe
	firul interfetei; reconcilierea intreaga ramane la pornirea sesiunii (HdsLimbaRestaurare). Nu arunca."""
	try:
		if not idLegat(rad):
			puneDestinatiaOpkg(rad, False)
			return "fara"
		punct = gasesteStick(rad)
		if not punct:
			puneDestinatiaOpkg(rad, False)
			return STICK_LIPSA
		puneDestinatiaOpkg(rad, True, punct)
		_legaturaStabila(rad, punct)
		return STICK
	except Exception as e:
		print("[HdsAplicatiiStick] reparaRepede: %r" % (e,))
		try:
			puneDestinatiaOpkg(rad, False)
		except Exception:
			pass
		return "eroare"


def peStickLipsa(pachet, rad=None):
	"""True cand `pachet` a fost instalat pe stickul legat, iar stickul nu e pus acum (legaturile lui duc nicaieri)"""
	if not idLegat(rad) or gasesteStick(rad):
		return False
	# inventarul legaturilor ramane in memoria interna: programul (usr/bin/<pachet>) e o legatura noastra spre stick
	rel = "usr/bin/" + pachet
	return citesteInventar(rad).get(rel, "").startswith(_caleStabila() + "/")


def gbNecesari(trebuie_octeti):
	"""Cati GB cel putin trebuie sa aiba stickul (rotunjit in sus, minim 1)"""
	mib = trebuie_octeti // (1024 * 1024) + REZERVA_STICK_MIB
	return max(1, (mib + 1023) // 1024)


def planLoc(trebuie_octeti, rad=None, liber_intern=None, liber=None):
	"""Unde se instaleaza o aplicatie de `trebuie_octeti` (desfacuta): {"unde": INTERN / STICK / FARA_STICK / STICK_LIPSA,
	"punct": stickul ales, "liber_intern_mib", "liber_stick_mib", "trebuie_mib", "gb": GB necesari pe stick, "fara_legaturi":
	stickurile FAT32/NTFS puse}. Acelasi raspuns pentru cardul de pe televizor, pagina web si instalare."""
	trebuie_mib = trebuie_octeti // (1024 * 1024) + 1
	if liber_intern is None:
		liber_intern = liberMib(_c(rad, ""))
	d = {"unde": FARA_STICK, "punct": "", "liber_intern_mib": liber_intern, "liber_stick_mib": -1,
		"trebuie_mib": trebuie_mib, "gb": gbNecesari(trebuie_octeti), "fara_legaturi": stocariFaraLegaturi(rad)}
	if idLegat(rad):
		# aplicatiile merg pe acelasi stick cu cele de dinainte (unul singur, ca legaturile sa ramana simple)
		punct = gasesteStick(rad)
		if not punct:
			d["unde"] = STICK_LIPSA
			return d
		l = liber(_c(rad, punct.lstrip("/"))) if liber else liberMib(_c(rad, punct.lstrip("/")))
		d.update(punct=punct, liber_stick_mib=l)
		d["unde"] = STICK if l >= trebuie_mib + REZERVA_STICK_MIB else FARA_STICK
		return d
	if liber_intern < 0 or liber_intern >= trebuie_mib + REZERVA_INTERN_MIB:
		d["unde"] = INTERN
		return d
	for l in locuri(rad, liber):
		if l["liber_mib"] >= trebuie_mib + REZERVA_STICK_MIB:
			d.update(unde=STICK, punct=l["punct"], liber_stick_mib=l["liber_mib"])
			return d
	return d


# ---------------------------------------------------------------- STK0512A: orice pachet din feed
# Eduard, 05.12.2026 08:47: „la toate receptoarele care au memorie de stocare mica in flash, iar imaginea noastra ocupa tot
# locul, cum ia ulterior din feed restul, unde il instaleaza? Merge pe stick?” Calea NAV8 (opkg -d hdsstick si legaturile
# din /usr si /etc) e acum a oricarui pachet pus de om din Extensii (televizor si pagina web): cand nu incape in memoria
# interna cu REZERVA_INTERN_MIB si e pus un stick bun, pachetul si dependentele lui noi merg pe acelasi stick. Pe un receptor
# cu loc nu se schimba nimic: memoria interna intai, iar un stick legat (navigatorul, calibrarea) nu trage pachetele mici
# (planLoc al aplicatiilor mari le-ar fi trimis acolo). Fara stick: intern, ca pana acum, cat incape cu REZERVA_MINIMA_MIB;
# altfel un mesaj, fara instalare pe jumatate.

# feedul nu are Installed-Size: marimea desfacuta = .ipk x FACTOR_DESFACUT. Masurat pe 05.12.2026 (R/STK0512A, toate
# pachetele feedului 0.8.0 a16 si ale feedului extern, ocuparea in blocuri de 4 KiB): mediana 1,95 (all) - 4,33 (mips32el),
# ponderat 1,9-3,1; pe UBIFS (memoria mica) fisierele sunt si comprimate, deci 4 nu ramane sub ce se scrie de fapt
FACTOR_DESFACUT = 4
# fara stick, sub atat nu se mai porneste opkg: starea si listele opkg cresc si ele, iar un ENOSPC la mijloc lasa pachetul pe
# jumatate (pana acum nu se verifica nimic: opkg nu stie marimea fara Installed-Size)
REZERVA_MINIMA_MIB = 4
# fisiere in /lib: nucleul le incarca la pornire sau la conectarea aparatului (inainte de stick) si au nevoie de depmod;
# legaturile se fac numai sub /usr si /etc (RADACINI). Raman in memoria interna.
PREFIXE_INTERNE = ("kernel-module-", "firmware-", "linux-firmware")
# cel putin un bloc pe pachet (fisierele de stare si listele opkg)
BLOC_MIN = 4096


def numaiIntern(nume):
	return (nume or "").startswith(PREFIXE_INTERNE)


def nevoiePachete(pachete):
	"""Octetii desfacuti estimati pentru pachetele care se instaleaza acum (obiecte cu .marime si .marime_instalat)"""
	total = 0
	for p in pachete:
		instalat = int(getattr(p, "marime_instalat", 0) or 0)
		ipk = int(getattr(p, "marime", 0) or 0)
		total += max(instalat, ipk * FACTOR_DESFACUT, BLOC_MIN)
	return total


def _locStick(punct, rad=None, liber=None):
	"""liber_mib al stickului de la `punct` cand e bun (sistem de fisiere cu legaturi, scriere), altfel None"""
	for l in locuri(rad, liber):
		if l["punct"] == punct:
			return l["liber_mib"]
	return None


def planPachet(trebuie_octeti, rad=None, liber_intern=None, liber=None, numai_intern=False):
	"""Unde merge un pachet oarecare din feed (STK0512A), desfacut `trebuie_octeti`. Acelasi dictionar ca planLoc, plus
	"lipsa" (stickul legat nu e pus) si "rezerva_mib". Ordinea: INTERN cand ramane REZERVA_INTERN_MIB (ca pana acum);
	altfel STICK pe stickul legat (pus si cu loc), iar fara stick legat pe primul stick bun cu loc; altfel INTERN daca
	incape cu REZERVA_MINIMA_MIB (purtarea de pana acum fara stick); altfel STICK_LIPSA (stickul legat nu e pus) sau
	FARA_STICK (fara loc nicaieri; "punct" = stickul legat plin). `numai_intern`: drivere si firmware."""
	trebuie_mib = trebuie_octeti // (1024 * 1024) + 1
	if liber_intern is None:
		liber_intern = liberMib(_c(rad, ""))
	d = {"unde": FARA_STICK, "punct": "", "liber_intern_mib": liber_intern, "liber_stick_mib": -1,
		"trebuie_mib": trebuie_mib, "gb": gbNecesari(trebuie_octeti), "fara_legaturi": stocariFaraLegaturi(rad),
		"lipsa": False, "rezerva_mib": REZERVA_STICK_MIB, "numai_intern": bool(numai_intern)}
	if liber_intern < 0 or liber_intern >= trebuie_mib + REZERVA_INTERN_MIB:
		d["unde"] = INTERN
		return d
	if not numai_intern:
		if idLegat(rad):
			# un singur stick pentru tot ce e pe stick, ca legaturile sa ramana simple (ca la aplicatiile NAV8)
			punct = gasesteStick(rad)
			if punct:
				l = _locStick(punct, rad, liber)
				d.update(punct=punct, liber_stick_mib=-1 if l is None else l)
				if l is not None and l >= trebuie_mib + REZERVA_STICK_MIB:
					d["unde"] = STICK
					return d
			else:
				d["lipsa"] = True
		else:
			for l in locuri(rad, liber):
				if l["liber_mib"] >= trebuie_mib + REZERVA_STICK_MIB:
					d.update(unde=STICK, punct=l["punct"], liber_stick_mib=l["liber_mib"])
					return d
	if liber_intern >= trebuie_mib + REZERVA_MINIMA_MIB:
		d["unde"] = INTERN
		return d
	d["unde"] = STICK_LIPSA if d["lipsa"] else FARA_STICK
	return d


def identitate(punct, rad=None):
	"""(dispozitivul, (st_dev, st_ino) al punctului, numarul stickului): acelasi stick inainte de opkg ca la confirmare"""
	cale = _c(rad, punct.lstrip("/"))
	try:
		st = os.stat(cale)
		inod = [st.st_dev, st.st_ino]
	except OSError:
		inod = None
	disp = next((d for d, p, _fs, _o in montari(rad) if p == punct), "")
	ident = _citeste(os.path.join(cale, DOSAR_STICK, "hds", "id"))
	return [disp, inod, ident if re.match(r"^[A-Za-z0-9-]{8,64}$", ident) else ""]


def acelasiStick(a, b):
	"""Doua identitati (identitate()) sunt ale aceluiasi stick: acelasi dispozitiv si acelasi punct (st_dev, st_ino), iar
	numarul stickului la fel cand amandoua il au (prima instalare il scrie abia dupa confirmare, in leaga)"""
	if not a or not b or list(a[:2]) != list(b[:2]):
		return False
	return not (a[2] and b[2]) or a[2] == b[2]


def locLaFel(a, b):
	"""Doua locuri confirmate (locConfirmat) sunt acelasi loc: acelasi fel, acelasi punct si acelasi stick"""
	a, b = a or {}, b or {}
	if a.get("unde") != b.get("unde") or a.get("punct") != b.get("punct"):
		return False
	return a.get("unde") != STICK or acelasiStick(a.get("identitate"), b.get("identitate"))


def locConfirmat(loc, trebuie_octeti, rad=None):
	"""Ce tine planul confirmat de om (se compara inainte de opkg si cand planul se reface din lista noua)"""
	return {"nevoie": int(trebuie_octeti), "unde": loc["unde"], "punct": loc["punct"],
		"identitate": identitate(loc["punct"], rad) if loc["unde"] == STICK else None}


def pregatestePachete(confirmat, rad=None, liber=None):
	"""Chiar inainte de opkg -d hdsstick: acelasi stick ca la confirmare, inca bun si cu loc; il leaga (dosarul
	hds-aplicatii, numarul, /etc/hds-stick/radacina, destinatia opkg). None = gata, altfel textul pentru om."""
	punct = confirmat.get("punct") or ""
	trebuie_mib = int(confirmat.get("nevoie") or 0) // (1024 * 1024) + 1
	l = _locStick(punct, rad, liber) if punct else None
	if l is None:
		return _("Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.")
	if l < trebuie_mib + REZERVA_STICK_MIB:
		return _("Pe stickul de la %s nu mai e loc: trebuie %d MB liberi.") % (punct, trebuie_mib + REZERVA_STICK_MIB)
	if not acelasiStick(identitate(punct, rad), confirmat.get("identitate")):
		return _("Locul instalării s-a schimbat (alt stick). Instalează din nou.")
	ok, ales = leaga(punct, rad)
	if not ok or ales != punct:
		return _("Stickul ales pentru instalare nu mai este pus sau nu mai poate fi scris. Pune-l la loc și instalează din nou.")
	return None


def _stari(rad=None):
	"""{pachet: lista cuvintelor din Status} din baza opkg a stickului"""
	rez = {}
	try:
		with open(os.path.join(_dosarOpkg(rad), "status"), encoding="utf-8", errors="replace") as f:
			strofe = f.read().split("\n\n")
	except (IOError, OSError):
		return rez
	for s in strofe:
		d = {}
		for rand in s.splitlines():
			k, _sep, v = rand.partition(":")
			if _sep and not rand.startswith(" "):
				d[k.strip().lower()] = v.strip()
		if d.get("package"):
			rez[d["package"]] = d.get("status", "").split()
	return rez


def nedesfacute(rad=None):
	"""Pachetele de pe stick ramase „unpacked” / „half-configured”: postinst-ul lor a rulat inainte de legaturi"""
	return sorted(n for n, st in _stari(rad).items() if st[-1:] and st[-1] in ("unpacked", "half-configured"))


def fisiereInAfara(nume=None, rad=None):
	"""[(pachet, cale)] fisierele pachetelor de pe stick care nu sunt sub /usr sau /etc (pentru ele nu se fac legaturi)"""
	info = os.path.join(_dosarOpkg(rad), "info")
	rez = []
	try:
		liste = sorted(n for n in os.listdir(info) if n.endswith(".list"))
	except OSError:
		return rez
	for n in liste:
		if nume is not None and n[:-5] not in nume:
			continue
		try:
			with open(os.path.join(info, n), encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError):
			continue
		for r in randuri:
			r = r.split("\t", 1)[0].strip()
			rel = relDinLista(r)
			if rel is None:
				rel = r.lstrip("/")
			p = os.path.join(_c(rad, RADACINA), *rel.split("/")) if rel else ""
			if rel and not rel.startswith(RADACINI) and not (os.path.isdir(p) and not os.path.islink(p)):
				rez.append((n[:-5], "/" + rel))
	return rez


def _opkg():
	for p in ("/usr/bin/opkg", "/bin/opkg"):
		if os.access(p, os.X_OK):
			return p
	return ""


def dupaPachete(rad=None, ruleaza=None):
	"""Dupa opkg pe stick (instalare sau actualizare): legaturile, ldconfig si fc-cache (dupaInstalare), apoi `opkg
	configure` pentru pachetele ramase nedesfacute (scripturile lor au rulat cand legaturile nu existau inca: un postinst
	care scrie in /usr/lib/enigma2/... cadea), iar la sfarsit fisierele fara legatura. Nu arunca.
	{"puse", "scoase", "conflicte", "configurate", "nereusite", "in_afara"}"""
	try:
		r = reconciliaza(rad)
	except Exception as e:  # noqa: BLE001  (rezultatul il da baza opkg a stickului)
		print("[HdsAplicatiiStick] legaturile dupa opkg: %r" % (e,))
		r = {"puse": [], "scoase": [], "conflicte": []}
	if (not rad or rad == "/") and r["puse"]:
		# ca dupaInstalare, dar fc-cache (poate tine minute pe receptor) numai cand au venit fonturi
		if os.access("/sbin/ldconfig", os.X_OK):
			_ruleaza(["/sbin/ldconfig"], 120)
		if any("/fonts" in "/" + p for p in r["puse"]) and os.access("/usr/bin/fc-cache", os.X_OK):
			_ruleaza(["/usr/bin/fc-cache", "-s"], 300)
	r["configurate"], r["nereusite"] = [], []
	ramase = nedesfacute(rad)
	program = _opkg()
	for n in ramase:
		if not program:
			r["nereusite"].append(n)
			continue
		cod = (ruleaza or _ruleaza)([program, "configure", n], 600)
		(r["configurate"] if cod == 0 else r["nereusite"]).append(n)
	r["in_afara"] = fisiereInAfara(rad=rad)
	return r


def pachetPeStickLipsa(nume, rad=None):
	"""True cand `nume` era pe stickul legat la ultima legare, iar stickul nu e pus acum (ca peStickLipsa, pentru orice
	pachet): o instalare din nou l-ar pune a doua oara, in memoria interna"""
	if not idLegat(rad) or gasesteStick(rad):
		return False
	try:
		with open(_c(rad, FISIER_PACHETE), encoding="utf-8") as f:
			return nume in set(r.strip() for r in f)
	except (IOError, OSError):
		return False


def textPeStickLipsa():
	return _("Extensia e pusă pe stick, iar stickul nu e pus acum. Pune stickul la loc: extensia merge din nou, fără "
		"instalare.")


def textLocPachet(loc):
	"""Valoarea randului „Locul instalării” din fereastra de confirmare (televizor si pagina web)"""
	ramas = max(0, loc["liber_stick_mib"] - loc["trebuie_mib"])
	return _("pe stick (%s), rămân %s liberi; extensia merge cât stickul e pus") % (loc["punct"], _mib(ramas))


def _mib(mib):
	if mib >= 1024:
		return ("%.1f GB" % (mib / 1024.0)).replace(".", ",")
	return "%d MB" % mib


def textNuIncapePachet(loc):
	"""Ce vede omul cand pachetul nu are unde merge (STK0512A): cat trebuie, cat e liber si ce sa faca, pe scurt"""
	if loc["unde"] == STICK_LIPSA:
		return _("Nu încape în memoria internă, iar stickul pe care receptorul pune extensiile nu e pus acum. Pune stickul la "
			"loc și instalează din nou.")
	text = _("Nu încape în memoria internă: trebuie %d MB, sunt %d MB liberi.") % (
		loc["trebuie_mib"] + REZERVA_MINIMA_MIB, max(0, loc["liber_intern_mib"]))
	if loc.get("numai_intern"):
		return text + " " + _("Driverele, modulele de acces și limbile rămân în memoria internă: șterge o extensie de care nu "
			"ai nevoie și încearcă din nou.")
	if loc["punct"]:
		return text + " " + _("Pe stickul de la %s nu mai e loc: trebuie %d MB liberi.") % (
			loc["punct"], loc["trebuie_mib"] + REZERVA_STICK_MIB)
	fat = loc.get("fara_legaturi") or []
	if fat:
		return text + " " + _("Stickul de la %s este %s: din Meniu > Setări > Înregistrări și discuri > Formatarea discului îl "
			"poți formata ext4 (se șterge tot de pe el), apoi instalează din nou și extensia se pune pe el.") % (fat[0]["punct"], numeFs(fat[0]["fs"]))
	return text + " " + _("Pune în receptor un stick sau un disc USB formatat ext4, cu cel puțin %d GB liberi, și instalează "
		"din nou: extensia se pune singură pe el.") % loc["gb"]


# ---------------------------------------------------------------- STK0612A: ce trebuie sa stea in memoria interna
# AS543 (06.12.2026, Vu+ Solo2 0.8.0): cat hds-stick.conf venea inaintea lui opkg.conf (reparat in STK0512A), orice opkg
# install fara -d punea pachetele pe stick: modulele de acces (OSCam, NCam) si bibliotecile lor, limbile, ajutorul, OCR-ul,
# pachetele noi ale actualizarilor. De pe stick ele nu merg (modulele pornesc inaintea stickului, limbile se cauta in
# memoria interna, pachetele imaginii nu au voie sa plece cu stickul). mutaInterne le muta singure in memoria interna, cu
# fisierele si intrarea lor din baza opkg, numai cand incap (rezerva REZERVA_MINIMA_MIB, ca la o instalare fara stick);
# aplicatiile puse pe stick cu voie (navigatorul, calibrarea, extensiile mari din Extensii) raman, legate. La fel pachetele
# dintr-un dosar radacina.dosar-* (mutat deoparte de _dosarDeoparte): fisierele lor sunt deja in memoria interna, deci
# trec in radacina prin redenumire, fara loc in plus.

PREFIXE_INTERNE_MUTARE = PREFIXE_INTERNE + ("enigma2-plugin-softcams-", "softcam-", "hdsatelit-ajutor", "hds-ocr",
	"enigma2-locale-")
_LIMBA_IMAGINII = re.compile(r"^enigma2-hdsatelit-po-[a-z]{2,3}$")
# aplicatiile puse pe stick cu voie (NAV8, CAL0312A): raman acolo, legate
CU_VOIE_PE_STICK = ("hds-navigator", "hds-calibration-assets")


def trebuieIntern(nume, imagine=(), pe_stick=()):
	"""Pachetul nu merge de pe stick: drivere si firmware, modulele de acces, limbile si ajutorul, OCR-ul, sau e o parte
	a imaginii (manifestul `imagine`)"""
	if not nume or nume in CU_VOIE_PE_STICK:
		return False
	if nume.startswith(PREFIXE_INTERNE + ("enigma2-plugin-softcams-", "softcam-")):
		return True
	if nume in pe_stick:
		return False
	return nume.startswith(PREFIXE_INTERNE_MUTARE) or bool(_LIMBA_IMAGINII.match(nume)) or nume in imagine


def _strofe(cale):
	"""[(nume, text)] din fisierul de stare opkg `cale` (textul strofei intocmai)"""
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape") as f:
			text = f.read()
	except (IOError, OSError):
		return []
	rez = []
	for s in text.split("\n\n"):
		s = s.strip("\n")
		m = re.search(r"^Package:\s*(\S+)", s, re.M)
		if m:
			rez.append((m.group(1), s))
	return rez


def _camp(strofa, cheie):
	m = re.search(r"^%s:[ \t]*(.*)$" % re.escape(cheie), strofa, re.M | re.I)
	return m.group(1).strip() if m else ""


def _depinde(strofa):
	"""numele din Depends (fara versiuni si alternative)"""
	rez = []
	for parte in _camp(strofa, "Depends").split(","):
		n = parte.split("|")[0].strip().split(" ")[0].split("(")[0].strip()
		if n:
			rez.append(n)
	return rez


def _optiuneOpkg(rad, nume, implicit):
	"""`option <nume>` din /etc/opkg/*.conf (ultima gasita), altfel `implicit`"""
	val = implicit
	d = _c(rad, "etc/opkg")
	try:
		fisiere = sorted(n for n in os.listdir(d) if n.endswith(".conf"))
	except OSError:
		return val
	for n in fisiere:
		for rand in _citeste(os.path.join(d, n)).splitlines():
			p = rand.split()
			if len(p) >= 3 and p[0] == "option" and p[1] == nume:
				val = p[2]
	return val


def _opkgOcupat(rad=None):
	"""Ruleaza un opkg (lacatul lui e tinut, dupa /proc/locks), fara sa ia lacatul; False cand nu se poate sti"""
	cale = _c(rad, _optiuneOpkg(rad, "lock_file", "/run/opkg.lock").lstrip("/"))
	try:
		st = os.stat(cale)
		cheie = "%02x:%02x:%d" % (os.major(st.st_dev), os.minor(st.st_dev), st.st_ino)
		with open(_c(rad, "proc/locks"), encoding="ascii", errors="replace") as f:
			text = f.read(1 << 16)
	except (OSError, AttributeError):
		return False
	for rand in text.splitlines():
		p = rand.split()
		for x in p:
			if x.count(":") == 2:
				a, b, ino = x.split(":")
				try:
					if "%02x:%02x:%d" % (int(a, 16), int(b, 16), int(ino)) == cheie:
						return True
				except ValueError:
					pass
	return False


def _lacatOpkg(rad):
	"""lockf pe lacatul lui opkg cat se schimba bazele (un opkg pornit atunci asteapta sau cade cu „Could not lock”, nu
	scrie peste); None cand ruleaza deja un opkg"""
	cale = _c(rad, _optiuneOpkg(rad, "lock_file", "/run/opkg.lock").lstrip("/"))
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		fd = os.open(cale, os.O_RDWR | os.O_CREAT, 0o644)
	except OSError:
		return None
	try:
		import fcntl
		fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
	except ImportError:
		pass
	except (IOError, OSError):
		os.close(fd)
		return None
	return fd


def _liberIntern(rad):
	return liberMib(_c(rad, ""))


def _marimeMib(fisiere):
	total = 0
	for cale in fisiere:
		try:
			st = os.lstat(cale)
		except OSError:
			continue
		total += max(BLOC_MIN, (st.st_size + BLOC_MIN - 1) // BLOC_MIN * BLOC_MIN)
	return total // (1024 * 1024) + 1


def _randuriLista(cale):
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape") as f:
			return [r for r in f.read().split("\n") if r.strip()]
	except (IOError, OSError):
		return []


def _scoateDinStare(cale, nume):
	strofe = _strofe(cale)
	ramase = [s for n, s in strofe if n not in nume]
	if len(ramase) != len(strofe):
		_scrieAtomicOctet(cale, "".join(s + "\n\n" for s in ramase))


def _mutaUnPachet(rad, sursa, db_sursa, nume, strofa, info_rad, stare_rad, inventar, redenumeste=False):
	"""Muta pachetul `nume` din destinatia `sursa` (dosarul real: stickul sau radacina.dosar-*) in radacina: fisierele (prin
	redenumire pe acelasi disc, altfel copie), intrarea din baza opkg (strofa, info/<nume>.*, lista cu caile radacinii).
	Intoarce "" sau motivul pentru care a ramas (nimic schimbat)."""
	import shutil
	info_sursa = os.path.join(db_sursa, "info")
	randuri = _randuriLista(os.path.join(info_sursa, nume + ".list"))
	intrari = []
	for r in randuri:
		camp, sep, rest = r.partition("\t")
		rel = relDinLista(camp)
		if rel is None:
			rel = camp.strip().lstrip("/")
		if not rel or ".." in rel.split("/"):
			continue
		intrari.append((rel, sep + rest))
	# intai verificarea: nicio cale a radacinii ocupata de altceva decat de legaturile noastre sau de dosare
	for rel, _x in intrari:
		src = os.path.join(sursa, *rel.split("/"))
		dst = _c(rad, rel)
		if _subLegaturaNoastra(rad, rel) or (os.path.islink(dst) and os.readlink(dst).startswith(_caleStabila() + "/")):
			# calea (sau un parinte) e legatura noastra spre stick: locul din memoria interna e liber
			continue
		if os.path.isdir(src) and not os.path.islink(src):
			if os.path.lexists(dst) and not os.path.isdir(dst):
				return "%s ocupat in memoria interna" % rel
			continue
		if not os.path.lexists(src):
			continue
		if not (os.path.islink(src) or os.path.isfile(src)):
			return "%s nu e fisier obisnuit" % rel
		if os.path.lexists(dst) and not (os.path.islink(dst) and inventar.get(rel) == os.readlink(dst)):
			if not (os.path.islink(dst) and os.readlink(dst).startswith(_caleStabila() + "/")):
				return "%s exista deja in memoria interna" % rel
	# fisierele, dosarele intai (scurte inaintea celor lungi); de pe stick copie (alt disc), din radacina.dosar-* redenumire
	acelasi = redenumeste
	for rel, _x in sorted(intrari, key=lambda x: x[0].count("/")):
		src = os.path.join(sursa, *rel.split("/"))
		dst = _c(rad, rel)
		# un parinte care e legatura noastra spre stick devine dosar adevarat (celelalte pachete primesc legaturi mai
		# adanci la reconciliere)
		parti = rel.split("/")
		for i in range(1, len(parti)):
			p = _c(rad, "/".join(parti[:i]))
			if os.path.islink(p) and os.readlink(p).startswith(_caleStabila() + "/"):
				os.remove(p)
			if not os.path.lexists(p):
				os.mkdir(p, 0o755)
		if os.path.isdir(src) and not os.path.islink(src):
			if os.path.islink(dst):
				os.remove(dst)
			if not os.path.lexists(dst):
				os.mkdir(dst, os.stat(src).st_mode & 0o7777)
			continue
		if not os.path.lexists(src):
			continue
		if os.path.islink(dst):
			os.remove(dst)
		if acelasi:
			os.rename(src, dst)
		elif os.path.islink(src):
			os.symlink(os.readlink(src), dst)
		else:
			nou = dst + ".hds-muta"
			shutil.copy2(src, nou)
			os.replace(nou, dst)
	# baza opkg a radacinii: info/<nume>.*, lista cu caile radacinii, strofa (Conffiles cu caile radacinii)
	os.makedirs(info_rad, exist_ok=True)
	for n in os.listdir(info_sursa):
		if n.startswith(nume + ".") and n[len(nume) + 1:] and "." not in n[len(nume) + 1:] and n != nume + ".list":
			shutil.copy2(os.path.join(info_sursa, n), os.path.join(info_rad, n))
	_scrieAtomicOctet(os.path.join(info_rad, nume + ".list"), "".join("/%s%s\n" % (rel, rest) for rel, rest in intrari))
	conf = []
	for r in strofa.split("\n"):
		if r.startswith(" /"):
			camp, sep, rest = r[1:].partition(" ")
			rel = relDinLista(camp)
			if rel is not None:
				r = " /" + rel + sep + rest
		conf.append(r)
	strofe = [s for n, s in _strofe(stare_rad) if n != nume] + ["\n".join(conf)]
	_scrieAtomicOctet(stare_rad, "".join(s + "\n\n" for s in strofe))
	# din destinatia veche: strofa, info, fisierele ramase (cele copiate de pe stick)
	_scoateDinStare(os.path.join(db_sursa, "status"), (nume,))
	for n in os.listdir(info_sursa):
		if n.startswith(nume + ".") and "." not in n[len(nume) + 1:]:
			try:
				os.remove(os.path.join(info_sursa, n))
			except OSError:
				pass
	if not acelasi:
		for rel, _x in sorted(intrari, key=lambda x: -x[0].count("/")):
			src = os.path.join(sursa, *rel.split("/"))
			try:
				if os.path.islink(src) or os.path.isfile(src):
					os.remove(src)
				elif os.path.isdir(src):
					os.rmdir(src)
			except OSError:
				pass
	return ""


def _subLegaturaNoastra(rad, rel):
	"""un dosar parinte al lui `rel` din memoria interna e o legatura noastra spre stick"""
	parti = rel.split("/")
	for i in range(1, len(parti)):
		p = _c(rad, "/".join(parti[:i]))
		try:
			if os.path.islink(p) and os.readlink(p).startswith(_caleStabila() + "/"):
				return True
		except OSError:
			return False
	return False


def _stergeDinSursa(sursa, db, nume, fisiere=True):
	"""Pachetul `nume` iese din destinatia `sursa`: strofa din status, info/<nume>.* si (fisiere) fisierele din lista lui,
	numai cele de sub `sursa`"""
	info = os.path.join(db, "info")
	randuri = _randuriLista(os.path.join(info, nume + ".list")) if fisiere else []
	_scoateDinStare(os.path.join(db, "status"), (nume,))
	try:
		for n in os.listdir(info):
			if n.startswith(nume + ".") and "." not in n[len(nume) + 1:]:
				try:
					os.remove(os.path.join(info, n))
				except OSError:
					pass
	except OSError:
		pass
	rels = []
	for r in randuri:
		rel = relDinLista(r.split("	", 1)[0])
		if rel and ".." not in rel.split("/"):
			rels.append(rel)
	for rel in sorted(rels, key=lambda x: -x.count("/")):
		p = os.path.join(sursa, *rel.split("/"))
		try:
			if os.path.islink(p) or os.path.isfile(p):
				os.remove(p)
			elif os.path.isdir(p):
				os.rmdir(p)
		except OSError:
			pass


def _stergeDeoparte(sursa, rez):
	"""radacina.dosar-* fara niciun pachet: resturile unei instalari cazute (fisiere fara lista, desfacute de opkg inainte
	sa cada) nu sunt ale nimanui; dosarul e al nostru (_dosarDeoparte), iese intreg, cu marimea in jurnal"""
	import shutil
	resturi = _marimeMib([os.path.join(d, f) for d, _ds, fs in os.walk(sursa) for f in fs]) - 1
	shutil.rmtree(sursa, ignore_errors=True)
	rez.setdefault("sterse", []).append("%s (%d MB)" % (os.path.basename(sursa), max(0, resturi)))


def _deMutat(strofe_sursa, inst_rad, imagine, in_afara=(), pe_stick=()):
	"""[(nume, esential)]: pachetele de mutat (trebuieIntern, sau cu fisiere in afara /usr si /etc) si dependintele lor
	aflate tot acolo, in ordinea dependintelor (intai ele). esential = fara el nu merge un modul, o limba, un driver (rezerva
	mica, ca la o instalare); altfel numai parte din manifestul imaginii (rezerva mare, memoria interna nu se umple)."""
	pe_loc = dict(strofe_sursa)
	alese, ordine = {}, []

	def adauga(n, esential, cale=()):
		if n not in pe_loc or n in cale:
			return
		if n in alese:
			alese[n] = alese[n] or esential
			return
		for d in _depinde(pe_loc[n]):
			if d not in inst_rad:
				adauga(d, esential, cale + (n,))
		alese[n] = esential
		ordine.append(n)
	for n, s in strofe_sursa:
		st = _camp(s, "Status").split()
		if "installed" in st and "not-installed" not in st and (trebuieIntern(n, imagine, pe_stick) or n in in_afara):
			adauga(n, trebuieIntern(n, pe_stick=pe_stick) or n in in_afara)
	return [(n, alese[n]) for n in ordine]


def mutaInterne(rad=None, imagine=(), liber=None):
	"""STK0612A: muta in memoria interna pachetele de pe stick (si din radacina.dosar-*) care nu merg de acolo, cand incap.
	Pe un fir, cu lacatul lui opkg. {"mutate": [...], "ramase": {nume: motiv}, "dublate": [...]} sau {"oprit": motiv}.
	`liber` (probe): functia care da MiB liberi in memoria interna."""
	rez = {"mutate": [], "ramase": {}, "dublate": []}
	# Completarile scoase din imagine pentru loc au o destinatie externa autorizata.
	# Nu sunt pachetele ajunse accidental pe stick in versiunile vechi.
	try:
		from Components.HdsCompletariAutomate import pachete
		pe_stick = pachete(rad or '/')
	except ImportError:
		pe_stick = ()
	surse = []
	punct = gasesteStick(rad) if idLegat(rad) else ""
	real = destinatieReala(rad, punct) if punct else ""
	if real:
		baza = _c(rad, real.strip("/"))
		surse.append((baza, os.path.join(baza, "var", "lib", "opkg")))
	d = _c(rad, DOSAR)
	try:
		for n in sorted(os.listdir(d)):
			if n.startswith("radacina.dosar-") and os.path.isdir(os.path.join(d, n)):
				surse.append((os.path.join(d, n), os.path.join(d, n, "var", "lib", "opkg")))
	except OSError:
		pass
	if not surse:
		return rez
	info_rad = _c(rad, _optiuneOpkg(rad, "info_dir", "/var/lib/opkg/info").lstrip("/"))
	stare_rad = _c(rad, _optiuneOpkg(rad, "status_file", "/var/lib/opkg/status").lstrip("/"))
	lacat = _lacatOpkg(rad)
	if lacat is None:
		return {"oprit": "opkg lucreaza acum"}
	try:
		for sursa, db in surse:
			strofe = _strofe(os.path.join(db, "status"))
			# stickul e alt disc (copie, cu locul socotit); radacina.dosar-* e deja in memoria interna (redenumire)
			acelasi = not (real and sursa == surse[0][0])
			if not strofe:
				if acelasi:
					_stergeDeoparte(sursa, rez)
				continue
			inst_rad = dict((n, s) for n, s in _strofe(stare_rad) if "installed" in _camp(s, "Status").split())
			inventar = citesteInventar(rad)
			pe_loc = dict(strofe)
			in_afara = set(x for x, _c in fisiereInAfara(rad=rad)) if real and sursa == surse[0][0] else set()
			for n, esential in _deMutat(strofe, inst_rad, imagine, in_afara, pe_stick=pe_stick):
				if n in inst_rad:
					# e si in radacina (pus a doua oara acolo): copia din sursa iese intreaga (strofa, info, fisierele ei),
					# cea din radacina ramane
					_stergeDinSursa(sursa, db, n)
					rez["dublate"].append(n)
					continue
				fisiere = []
				for r in _randuriLista(os.path.join(db, "info", n + ".list")):
					rel = relDinLista(r.split("\t", 1)[0])
					if rel:
						p = os.path.join(sursa, *rel.split("/"))
						if not os.path.isdir(p) or os.path.islink(p):
							fisiere.append(p)
				if not acelasi:
					trebuie = _marimeMib(fisiere) + (REZERVA_MINIMA_MIB if esential else REZERVA_INTERN_MIB)
					l = liber(rad) if liber else _liberIntern(rad)
					if l >= 0 and l < trebuie:
						rez["ramase"][n] = "trebuie %d MB, sunt %d MB liberi" % (trebuie, l)
						continue
				try:
					motiv = _mutaUnPachet(rad, sursa, db, n, pe_loc[n], info_rad, stare_rad, inventar, acelasi)
				except (IOError, OSError) as e:
					motiv = "%s" % e
				if motiv:
					rez["ramase"][n] = motiv
				else:
					rez["mutate"].append(n)
					inst_rad[n] = pe_loc[n]
			if acelasi and not _strofe(os.path.join(db, "status")):
				_stergeDeoparte(sursa, rez)
	finally:
		os.close(lacat)
	if rez["mutate"] or rez["dublate"] or rez.get("sterse"):
		try:
			reconciliaza(rad)
		except Exception as e:
			print("[HdsAplicatiiStick] legaturile dupa mutare: %r" % (e,))
		if (not rad or rad == "/") and os.access("/sbin/ldconfig", os.X_OK):
			_ruleaza(["/sbin/ldconfig"], 120)
		print("[HdsAplicatiiStick] mutate in memoria interna: %s; dublate scoase: %s; ramase: %s; dosare sterse: %s" % (
			", ".join(rez["mutate"]) or "-", ", ".join(rez["dublate"]) or "-", rez["ramase"] or "-",
			", ".join(rez.get("sterse") or []) or "-"))
	return rez
