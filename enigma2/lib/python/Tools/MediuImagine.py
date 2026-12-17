# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Unde stau fisierele unei imagini inainte de ofgwrite: se primeste doar un disc USB (/dev/sd*) sau RAM (tmpfs) si, numai
pentru „Imagine nouă” de pe internet, locul intern sigur (vezi LOCUL INTERN).
Fara importuri enigma, ca sa se poata testa pe PC.

ofgwrite -r a citit arhiva din /root, adica de pe mmcblk0p10, chiar partitia pe care o rescria;
radacina a iesit goala si receptorul nu a mai pornit ("No valid root found")."""
import os
import posixpath
import re
import subprocess
import sys

PERMIS_USB = "usb"
PERMIS_RAM = "ram"
REFUZ_INTERN = "intern"
REFUZ_NECUNOSCUT = "necunoscut"
REFUZ_LIPSA = "lipsa"

FISIERE_IMAGINE = ("kernel.bin", "rootfs.tar.bz2")

_ESCAPARE_RX = re.compile(r"\\([0-7]{3})")
_USB_RX = re.compile(r"^/dev/sd[a-z]+[0-9]*$")


def _decodeaza(camp):
	return _ESCAPARE_RX.sub(lambda m: chr(int(m.group(1), 8)), camp)


def citesteMontari(text):
	"""(dispozitiv, punct_montare, tip) pentru fiecare rand din /proc/mounts; \\040 devine spatiu"""
	montari = []
	for linie in text.splitlines():
		campuri = linie.split()
		if len(campuri) >= 3:
			montari.append((_decodeaza(campuri[0]), _decodeaza(campuri[1]), campuri[2]))
	return montari


def montareaCaii(cale, montari):
	"""montarea care tine calea: punctul cel mai lung care o contine; la lungimi egale castiga randul de mai jos"""
	aleasa = None
	for dispozitiv, punct, tip in montari:
		punct = posixpath.normpath(punct)
		if punct == "/" or cale == punct or cale.startswith(punct + "/"):
			if aleasa is None or len(punct) >= len(aleasa[1]):
				aleasa = (dispozitiv, punct, tip)
	return aleasa


# LOCUL KEXEC DE PE STICK (ASF0312A, 03.12.2026; un tester cu Vu+ Duo 4K SE): imaginea porneste din locul kexec de pe stick
# (root=/dev/sda1 rootsubdir=duo4kse/linuxrootfs4 kexec=1), iar copia completa sta pe ACEEASI partitie (montata si pe
# /media/hdd), in afara dosarului locului. Pana acum acelasi st_dev cu / insemna refuz, iar textul spunea „memoria
# interna”. ofgwrite 5.0.4 (reteta noastra, 9ef59e0) primeste aici -rsda1 -k -sduo4kse/linuxrootfs -m4
# (HdsSoftwareUpdate.tintaScrierii, „kexec_usb”): monteaza sda1 pe /oldroot_remount si sterge NUMAI
# /oldroot_remount/duo4kse/linuxrootfs4/ (flash_unpack_rootfs), apoi despacheteaza acolo si pune nucleul in
# .../linuxrootfs4/zImage; montarea stickului cu pachetul o muta neatinsa in radacina noua. Deci pe aceeasi partitie
# trec numai fisierele din afara dosarului locului pornit; cele din interiorul lui (sub /, sau sub
# /media/hdd/duo4kse/linuxrootfs4) raman refuzate: s-ar sterge inainte sa fie citite. Locul pornit se recunoaste dupa
# inod (dosarul cu acelasi st_dev si st_ino ca /), nu dupa nume, iar linia de comanda trebuie sa spuna chiar locul
# kexec de pe aceasta partitie a stickului. Orice nepotrivire sau eroare: refuz, ca inainte.
_SUBDOSAR_KEXEC_USB_RX = re.compile(r"^(?:[A-Za-z0-9_-]{1,40}/)?linuxrootfs[1-9][0-9]?$")


def _citesteCmdline():
	try:
		with open("/proc/cmdline", encoding="utf-8", errors="surrogateescape") as f:
			return f.read()
	except Exception:
		return ""


def locKexecStick(dispozitivReal, cmdline=None, realpath=os.path.realpath):
	"""rootsubdir-ul locului kexec de pe stick care ruleaza acum, cand radacina lui sta pe `dispozitivReal` (/dev/sdXN);
	"" altfel (alta pornire, alta partitie, linie de comanda neclara)."""
	try:
		campuri = [c.split("=", 1) for c in (_citesteCmdline() if cmdline is None else cmdline).split() if "=" in c]
		p = {}
		for cheie, valoare in campuri:
			if cheie in p and cheie in ("kexec", "root", "rootsubdir"):
				return ""
			p[cheie] = valoare
		sub, root = p.get("rootsubdir", ""), p.get("root", "")
		if p.get("kexec") != "1" or not _SUBDOSAR_KEXEC_USB_RX.match(sub) or not _USB_RX.match(root):
			return ""
		dispozitive = set([dispozitivReal])
		if dispozitivReal.startswith("/dev/"):
			# /proc/mounts poate da /dev/disk/by-uuid/... sau alta legatura spre aceeasi partitie
			dispozitive.add(posixpath.normpath(realpath(dispozitivReal)))
		if not any(_USB_RX.match(d) for d in dispozitive) or (root not in dispozitive and
				posixpath.normpath(realpath(root)) not in dispozitive):
			return ""
		return sub
	except Exception:
		return ""


def dispozitivUsb(dispozitiv, realpath=os.path.realpath):
	"""True cand `dispozitiv` (din /proc/mounts) e o partitie de stick sau disc USB (/dev/sdXN, si prin legatura)."""
	try:
		if not dispozitiv:
			return False
		if _USB_RX.match(dispozitiv):
			return True
		return dispozitiv.startswith("/dev/") and bool(_USB_RX.match(posixpath.normpath(realpath(dispozitiv))))
	except Exception:
		return False


def _cheie(s):
	return (s.st_dev, getattr(s, "st_ino", None))


def inLoculPornit(cale, punct, stat=os.stat):
	"""True cand `cale` (cale reala, sub punctul de montare `punct`) e radacina imaginii care ruleaza sau sta sub ea:
	ea sau un dosar parinte, pana la `punct` inclusiv, are acelasi st_dev si st_ino ca /. La orice eroare: True."""
	try:
		radacina = _cheie(stat("/"))
		if radacina[1] is None:
			return True
		c = posixpath.normpath(cale)
		punct = posixpath.normpath(punct)
		if c != punct and not c.startswith(punct.rstrip("/") + "/"):
			return True
		while True:
			if _cheie(stat(c)) == radacina:
				return True
			if c == punct or c == "/":
				return False
			c = posixpath.dirname(c)
	except Exception:
		return True


def _peLocKexecInAfara(reala, dispozitivReal, punct, cmdline, realpath, stat, montari=None, montare=None):
	"""True cand `reala` sta pe partitia locului kexec pornit de pe stick, dar in afara dosarului locului (vezi LOCUL
	KEXEC DE PE STICK): dosarul <punct>/<rootsubdir> e chiar / (inod), drumul pana la el nu trece prin legaturi sau prin
	alta montare (deci <punct> e partitia intreaga a stickului, nu un dosar legat din locul pornit), iar `reala` nu e in el."""
	sub = locKexecStick(dispozitivReal, cmdline, realpath)
	if not sub or punct == "/":
		return False
	loc = posixpath.join(punct, sub)
	try:
		if posixpath.normpath(realpath(loc)) != loc:
			return False
		if montari is not None and montareaCaii(loc, montari) != montare:
			return False
		if _cheie(stat(loc)) != _cheie(stat("/")) or _cheie(stat("/"))[1] is None:
			return False
	except Exception:
		return False
	return not inLoculPornit(reala, punct, stat)


# LOCUL INTERN (MIG0312A, 03.12.2026: „Imagine nouă” sa nu mai ceara obligatoriu un stick, unde se
# poate sigur). Pe memoriile eMMC cu pornire multipla, partitia numita „userdata” (in blkdevparts din /proc/cmdline sau in
# tabela GPT) tine locurile linuxrootfsN si loc liber care nu e al niciunui loc. ofgwrite 5.0.4 (9ef59e0, acelasi pe toate
# bazele de la 0.7.0; peticele noastre nu ating stergerea) scrie un loc cu subdosar stergand NUMAI
# /oldroot_remount/linuxrootfsN/ (flash_unpack_rootfs, cand /proc/cmdline are rootsubdir= si nu s-a cerut scrierea fara
# verificarea subdosarului), iar o partitie care nu e nici nucleul, nici sistemul locului scris nu o atinge deloc. Deci,
# fara stick, arhiva, copia setarilor si scriere.json pot sta in <userdata intreaga>/hdsatelit/, in doua forme:
#   „aceeasi”: userdata e chiar partitia sistemului pornit (SF8008 si inruditele, GB Trio 4K): root=<userdata>
#              rootsubdir=linuxrootfsN, fara kexec; folderul sta in afara dosarului locului pornit (dupa inod, ca la locul
#              kexec de pe stick), iar <punct>/linuxrootfsN e chiar / (punctul e partitia intreaga, nu un dosar legat);
#   „alta”:    userdata e alta partitie decat sistemul si nucleul pornite (AX HD51 / Mut@nt HD51 din locul 1), sau data
#              din schema GPT kernel/rootfs/data (DM900/DM920). Numele GPT se confirma pe discul pornit.
# Partitia se monteaza a doua oara, intreaga, in PUNCT_LOC_INTERN: sub /media, pe care ofgwrite o muta intreaga in radacina
# noua; dupa mutare peticul oprire-fara-arhiva opreste totul inainte de stergere daca arhiva nu se mai vede. Nu intra: o
# partitie fara rolul de date confirmat, kexec (Vu+ 4K), NAND, o singura partitie de sistem (Amiko Viper 4K V20). RAM-ul nu se
# foloseste pentru imagine: pe SF8008 (.134, 03.12) /var/volatile are 458 MiB si MemAvailable 326 MiB cu interfata
# pornita, iar arhiva si pachetul scos cer de doua ori ~257 MiB; copia si scriere.json trebuie oricum sa treaca de repornire.
PERMIS_INTERN = "intern-sigur"
PUNCT_LOC_INTERN = "/media/hds-loc-intern"
SYS_CLASS_BLOCK = "/sys/class/block"
_MMC_PARTITIE_RX = re.compile(r"^/dev/(mmcblk[0-9]{1,2})p([0-9]{1,3})$")
_SUBDOSAR_LOC_RX = re.compile(r"^linuxrootfs[1-9]$")
_NUME_BLK_RX = re.compile(r"\(([^)]*)\)")


def _campuriCmdline(text):
	"""{cheie: valoare} din /proc/cmdline; None cand o cheie a locului apare de doua ori (linie neclara)."""
	p = {}
	for cuvant in (text or "").split():
		if "=" not in cuvant:
			continue
		cheie, valoare = cuvant.split("=", 1)
		if cheie in p and cheie in ("kexec", "root", "rootsubdir", "kernel", "blkdevparts"):
			return None
		p[cheie] = valoare
	return p


def _numeDinBlkdevparts(blkdevparts, disc):
	"""[nume partitie 1, 2, ...] ale discului `disc` din blkdevparts=mmcblk0:1M(boot),...,-(userdata); [] fara el."""
	for parte in (blkdevparts or "").split(";"):
		if ":" not in parte:
			continue
		d, lista = parte.split(":", 1)
		if d == disc:
			return [m.group(1) for m in (_NUME_BLK_RX.search(x) for x in lista.split(",")) if m]
	return []


def _numeGpt(nume, sysBlock=SYS_CLASS_BLOCK):
	"""PARTNAME din /sys/class/block/<nume>/uevent (tabela GPT); "" cand lipseste."""
	try:
		with open(posixpath.join(sysBlock, nume, "uevent"), encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("PARTNAME="):
					return rand.strip().split("=", 1)[1]
	except Exception:
		pass
	return ""


def partitiiGptPeDisc(disc, sysBlock=SYS_CLASS_BLOCK):
	"""{nume dispozitiv: PARTNAME} numai de pe discul cerut; si sysfs vechi, fara class/block.
	Pe nucleele fara PARTNAME, blkid citeste numai aceste partitii, fara cache sau cautarea altor discuri.
	Probele cu sysfs propriu nu citesc dispozitivele calculatorului."""
	if not re.fullmatch(r"mmcblk[0-9]{1,2}", disc):
		return {}
	vechi = posixpath.join(posixpath.dirname(posixpath.dirname(sysBlock)), "block", disc)
	try:
		nume = os.listdir(sysBlock)
	except OSError:
		try:
			nume = os.listdir(vechi)
		except OSError:
			return {}
	rx = re.escape(disc) + r"p[1-9][0-9]{0,2}"
	intrare = dict((n, n) for n in nume if re.fullmatch(rx, n))
	sb = sysBlock.replace("\\", "/").rstrip("/")
	if not intrare and sb.endswith("sys/class/block"):
		# DAT1412A: nucleul Dreambox One/Two numeste partitiile in sysfs dupa eticheta; cheile raman <disc>pN (din
		# /proc/partitions dupa major:minor), eticheta se citeste din intrarea cu eticheta.
		try:
			for p in _blocuri().diskPartitions(disc, sb[:-len("sys/class/block")] or "/"):
				if re.fullmatch(rx, p["device"]):
					intrare[p["device"]] = p["sysfs"]
		except Exception:
			intrare = {}
	nume = sorted(intrare)
	if not nume or len(nume) > 64:
		return {}
	rez = {}
	for n in nume:
		eticheta = _numeGpt(intrare[n], sysBlock) or (intrare[n] if intrare[n] != n else "")
		if not eticheta:
			eticheta = _numeGpt(n, vechi)
		rez[n] = eticheta
	if sysBlock == SYS_CLASS_BLOCK and any(not n for n in rez.values()):
		try:
			date = subprocess.check_output(["blkid", "-c", "/dev/null", "-o", "export"] +
				["/dev/" + n for n in nume], stderr=subprocess.DEVNULL, timeout=5).decode("utf-8", "replace")
			for bloc in date.split("\n\n"):
				campuri = dict(r.split("=", 1) for r in bloc.splitlines() if "=" in r)
				n = campuri.get("DEVNAME", "")[5:] if campuri.get("DEVNAME", "").startswith("/dev/") else ""
				if n in rez and not rez[n]:
					rez[n] = campuri.get("PARTLABEL", "")
		except (OSError, ValueError, subprocess.SubprocessError):
			pass
	return rez


def _unicaGpt(partitii, eticheta):
	gasite = ["/dev/" + n for n, v in partitii.items() if v == eticheta]
	return gasite[0] if len(gasite) == 1 else ""


def _userdataPeDisc(campuri, disc, sysBlock=SYS_CLASS_BLOCK, gpt=None):
	"""/dev/<disc>pN pentru partitia numita exact „userdata” a discului, din blkdevparts sau din GPT; "" cand nu e una
	singura."""
	nume = _numeDinBlkdevparts(campuri.get("blkdevparts", ""), disc)
	gasite = ["/dev/%sp%d" % (disc, i + 1) for i, n in enumerate(nume) if n == "userdata"]
	if not nume:
		return _unicaGpt(partitiiGptPeDisc(disc, sysBlock) if gpt is None else gpt, "userdata")
	return gasite[0] if len(gasite) == 1 else ""


def locIntern(cmdline=None, sysBlock=SYS_CLASS_BLOCK):
	"""Locul intern sigur al receptorului (vezi LOCUL INTERN): {"dispozitiv": /dev/mmcblkXpN (userdata/data), "fel": "aceeasi" sau
	"alta", "subdosar": linuxrootfsN sau ""}; None cand nu exista (kexec, radacina in afara eMMC, fara userdata, userdata
	chiar nucleul, linie de comanda neclara) sau la orice eroare."""
	try:
		campuri = _campuriCmdline(_citesteCmdline() if cmdline is None else cmdline)
		if campuri is None or "kexec" in campuri:
			return None
		root, kernel, sub = campuri.get("root", ""), campuri.get("kernel", ""), campuri.get("rootsubdir", "")
		m = _MMC_PARTITIE_RX.match(root)
		if not m:
			return None
		if "blkdevparts" in campuri and not _numeDinBlkdevparts(campuri["blkdevparts"], m.group(1)):
			return None
		# O singura citire pe apel, fara cache: numele folosite provin din aceeasi tabela.
		gpt = partitiiGptPeDisc(m.group(1), sysBlock) if not campuri.get("blkdevparts") else {}
		userdata = _userdataPeDisc(campuri, m.group(1), sysBlock, gpt)
		if not userdata and not campuri.get("blkdevparts") and not sub:
			# DM900/DM920: librecovery creeaza kernel p1, rootfs p2, data p3.
			# Jurnalele confirma /data ext4 separat; nu presupunem rolul dupa numarul partitiei.
			prefix = "/dev/" + m.group(1) + "p"
			if (root == prefix + "2" and kernel in ("", prefix + "1") and
					_unicaGpt(gpt, "kernel") == prefix + "1" and _unicaGpt(gpt, "rootfs") == root and
					_unicaGpt(gpt, "data") == prefix + "3"):
				return {"dispozitiv": prefix + "3", "fel": "alta", "subdosar": ""}
		if not userdata or userdata == kernel:
			return None
		if userdata == root:
			if not _SUBDOSAR_LOC_RX.match(sub):
				return None
			return {"dispozitiv": userdata, "fel": "aceeasi", "subdosar": sub}
		if sub:
			# HD51 locul 1: linuxrootfs1 este in p3 linuxrootfs, userdata separata in p8.
			if (campuri.get("blkdevparts") or sub != "linuxrootfs1" or
					_unicaGpt(gpt, "linuxrootfs") != root or _unicaGpt(gpt, "linuxkernel") != kernel):
				return None
		return {"dispozitiv": userdata, "fel": "alta", "subdosar": ""}
	except Exception:
		return None


def _acelasiDispozitiv(a, b, realpath=os.path.realpath):
	try:
		return bool(a) and bool(b) and (a == b or posixpath.normpath(realpath(a)) == posixpath.normpath(realpath(b)))
	except Exception:
		return False


def _peLocIntern(reala, dispozitivReal, punct, peRadacina, cmdline, realpath, stat, montari, montare, sysBlock):
	"""True cand `reala` sta in locul intern sigur (vezi LOCUL INTERN). peRadacina: folderul are acelasi st_dev ca /."""
	li = locIntern(cmdline, sysBlock)
	if not li or punct == "/" or not _acelasiDispozitiv(dispozitivReal, li["dispozitiv"], realpath):
		return False
	if li["fel"] == "alta":
		# Partitia ext4 intreaga are inodul radacinii 2. Un bind al unui subdosar ar pune copia
		# in alt loc decat cel cautat la prima pornire, chiar daca dispozitivul este cel bun.
		try:
			return not peRadacina and montare[2] == "ext4" and stat(punct).st_ino == 2
		except (OSError, AttributeError):
			return False
	if not peRadacina:
		return False
	loc = posixpath.join(punct, li["subdosar"])
	try:
		if posixpath.normpath(realpath(loc)) != loc:
			return False
		if montari is not None and montareaCaii(loc, montari) != montare:
			return False
		if _cheie(stat(loc)) != _cheie(stat("/")) or _cheie(stat("/"))[1] is None:
			return False
	except Exception:
		return False
	return not inLoculPornit(reala, punct, stat)


def monteazaLocIntern(li, punct=PUNCT_LOC_INTERN, textMontari=None, ruleaza=subprocess.call, realpath=os.path.realpath):
	"""Monteaza partitia locului intern (intreaga) in `punct`, daca nu e deja acolo. (punct, None) sau (None, motiv). Nu
	monteaza peste altceva."""
	try:
		if not li:
			return None, "fara loc intern"
		if textMontari is None:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				textMontari = f.read()
		for dispozitiv, p, tip in citesteMontari(textMontari):
			if posixpath.normpath(p) == punct:
				if _acelasiDispozitiv(dispozitiv, li["dispozitiv"], realpath):
					if tip != "ext4" or os.stat(punct).st_ino != 2:
						return None, "montarea nu e partitia intreaga"
					return punct, None
				return None, "punctul e ocupat de %s" % dispozitiv
		os.makedirs(punct, exist_ok=True)
		if ruleaza(["/bin/mount", "-t", "ext4", "-o", "rw,noatime", li["dispozitiv"], punct], stdin=subprocess.DEVNULL,
				stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
			try:
				os.rmdir(punct)
			except OSError:
				pass
			return None, "montarea a cazut"
		return punct, None
	except Exception as e:
		return None, "montarea: %s" % e.__class__.__name__


def demonteazaLocIntern(punct=PUNCT_LOC_INTERN, textMontari=None, ruleaza=subprocess.call):
	"""Demonteaza locul intern (numai punctul nostru); True cand nu mai e montat."""
	try:
		if textMontari is None:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				textMontari = f.read()
		if not any(posixpath.normpath(p) == punct for _d, p, _t in citesteMontari(textMontari)):
			return True
		if ruleaza(["/bin/umount", punct], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
				stderr=subprocess.DEVNULL) != 0:
			return False
		try:
			os.rmdir(punct)
		except OSError:
			pass
		return True
	except Exception:
		return False


def verificaMediuScriere(cale, textMontari=None, realpath=os.path.realpath, stat=os.stat, cmdline=None,
		sysBlock=SYS_CLASS_BLOCK, cuLocIntern=False):
	"""(permis, motiv, dispozitiv, punct_montare) pentru folderul cu kernel.bin si rootfs.tar.bz2.
	Refuza tot ce sta pe eMMC, pe dispozitivul radacinii sau pe ceva necunoscut; orice eroare inseamna refuz.
	kernel.bin si rootfs.tar.bz2 trebuie sa stea pe aceeasi montare ca folderul: o legatura spre /root nu trece.
	Exceptiile: locul kexec de pe stick, cu folderul in afara dosarului locului (vezi LOCUL KEXEC DE PE STICK), si locul
	intern sigur (vezi LOCUL INTERN, PERMIS_INTERN), numai cand il cere apelantul (cuLocIntern: „Imagine nouă” de pe
	internet; ecranul „Imagine nouă de pe stick” ramane cum era); `cmdline` (/proc/cmdline) si `sysBlock` le dau probele."""
	try:
		reala = posixpath.normpath(realpath(cale))
		if not reala.startswith("/"):
			return False, REFUZ_LIPSA, None, None
		if textMontari is None:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				textMontari = f.read()
		montari = citesteMontari(textMontari)
		montare = montareaCaii(reala, montari)
		if montare is None:
			return False, REFUZ_NECUNOSCUT, None, None
		dispozitiv, punct, tip = montare
		devFolder = stat(reala).st_dev
		devRadacina = stat("/").st_dev
		dispozitivReal = dispozitiv
		if dispozitiv.startswith("/dev/"):
			dispozitivReal = posixpath.normpath(realpath(dispozitiv))
		peLocKexec = False
		peLocIntern = False
		if devFolder == devRadacina:
			if _peLocKexecInAfara(reala, dispozitivReal, punct, cmdline, realpath, stat, montari, montare):
				peLocKexec = True
			elif cuLocIntern and \
					_peLocIntern(reala, dispozitivReal, punct, True, cmdline, realpath, stat, montari, montare, sysBlock):
				peLocIntern = True
			else:
				return False, REFUZ_INTERN, dispozitiv, punct
		elif cuLocIntern and dispozitivReal.startswith("/dev/mmcblk") and \
				_peLocIntern(reala, dispozitivReal, punct, False, cmdline, realpath, stat, montari, montare, sysBlock):
			peLocIntern = True
		if punct == "/":
			return False, REFUZ_INTERN, dispozitiv, punct
		for d in (dispozitiv, dispozitivReal):
			if (d.startswith("/dev/mmcblk") and not peLocIntern) or d == "/dev/root":
				return False, REFUZ_INTERN, dispozitiv, punct
		for nume in FISIERE_IMAGINE:
			fisier = posixpath.join(reala, nume)
			fisierReal = posixpath.normpath(realpath(fisier))
			montareFisier = montareaCaii(fisierReal, montari)
			if (peLocKexec or peLocIntern) and fisierReal != fisier and montareFisier == montare and \
					inLoculPornit(fisierReal, punct, stat):
				# o legatura din folderul bun spre un fisier din dosarul locului pornit: acolo se sterge intai
				return False, REFUZ_INTERN, dispozitiv, punct
			if fisierReal == fisier and montareFisier == montare:
				continue
			devFisier = stat(fisierReal).st_dev
			if montareFisier != montare or devFisier != devFolder:
				motiv = REFUZ_INTERN if devFisier == devRadacina else REFUZ_NECUNOSCUT
				return False, motiv, montareFisier[0], montareFisier[1]
		if peLocIntern:
			return True, PERMIS_INTERN, dispozitiv, punct
		if tip == "tmpfs":
			return True, PERMIS_RAM, dispozitiv, punct
		if _USB_RX.match(dispozitivReal):
			return True, PERMIS_USB, dispozitiv, punct
		return False, REFUZ_NECUNOSCUT, dispozitiv, punct
	except Exception:
		return False, REFUZ_LIPSA, None, None


# NUMELE STICKULUI: ofgwrite pornit din sistem face "mkdir -p /newroot/<punctul de montare al stickului>" prin shell
# (ofgwrite.c, umount_rootfs). Fara ghilimele, pe un stick cu spatiu in eticheta (/run/media/HD SATELIT-sda1) dosarul nu
# se face, mutarea montarii cade fara sa opreasca nimic, radacina se sterge, iar tar nu mai gaseste arhiva: receptorul
# ramane fara sistem. Peticul imaginii pune ghilimele; in binar ramane sirul SIR_OFGWRITE_REPARAT. Cu programul reparat
# se refuza numai semnele care rup si ghilimelele; cu cel nereparat (sau necitit) numai litere, cifre si / . _ - + , : @ =.
# ofgwrite ia punctul de montare din ORICE montare a aceluiasi dispozitiv (castiga ultima), deci se verifica toate.
CALE_OFGWRITE_BIN = "/usr/bin/ofgwrite_bin"
SIR_OFGWRITE_REPARAT = b'mkdir -p "/newroot/%s"'
REFUZ_SPATII = "spatii"
REFUZ_SEMNE = "semne"

_PUNCT_SIGUR_RX = re.compile(r"^[A-Za-z0-9/._+,:@=-]+$")
_RUPE_GHILIMELE_RX = re.compile(r'["$`\\\r\n]')


def ofgwriteReparat(cale=CALE_OFGWRITE_BIN):
	"""True numai daca binarul lui ofgwrite cere dosarul de montare cu ghilimele; lipsa sau o eroare de citire: False."""
	try:
		with open(cale, "rb") as f:
			return SIR_OFGWRITE_REPARAT in f.read()
	except Exception:
		return False


def motivPunct(punct, reparat):
	"""None daca ofgwrite poate folosi punctul de montare; altfel REFUZ_SPATII sau REFUZ_SEMNE."""
	if reparat:
		if not _RUPE_GHILIMELE_RX.search(punct):
			return None
	elif _PUNCT_SIGUR_RX.fullmatch(punct):
		return None
	return REFUZ_SPATII if re.search(r"\s", punct) else REFUZ_SEMNE


def verificaNumeStick(cale, textMontari=None, reparat=None, realpath=os.path.realpath):
	"""(None, None) daca ofgwrite poate scrie de pe `cale`; altfel (REFUZ_SPATII / REFUZ_SEMNE / REFUZ_LIPSA, punctul de
	montare care nu merge). Se verifica montarea caii si toate celelalte montari ale aceluiasi dispozitiv."""
	try:
		if reparat is None:
			reparat = ofgwriteReparat()
		reala = posixpath.normpath(realpath(cale))
		if textMontari is None:
			with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
				textMontari = f.read()
		montari = citesteMontari(textMontari)
		montare = montareaCaii(reala, montari)
		if montare is None:
			return REFUZ_LIPSA, None
		puncte = [montare[1]] + [p for d, p, t in montari if d == montare[0] and p != montare[1]]
		for punct in puncte:
			motiv = motivPunct(punct, reparat)
			if motiv:
				return motiv, punct
		return None, None
	except Exception:
		return REFUZ_LIPSA, None


# Stickul cu spatii sau semne in eticheta nu se refuza si nu se redenumeste: montarea lui se muta intr-un dosar fara ele,
# iar legatura din /media duce mai departe la ea. Omul nu vede nimic. Eticheta de pe stick ramane aceeasi, deci la
# urmatoarea montare (repornire, stick scos si pus la loc) dosarul ii poarta iar numele, iar mutarea se face din nou
# inainte de scriere. Se poate numai cand calea trece printr-o legatura din /media: caile tinute de ecran raman bune.
DOSAR_MEDIA = "/media"
_FARA_SEMNE_RX = re.compile(r"[^A-Za-z0-9._+,:@=-]")


def mutaMontarea(punct, dosarMedia=DOSAR_MEDIA, dosarTmp="/tmp", ruleaza=subprocess.call):
	"""Muta montarea `punct` langa ea, intr-un dosar fara spatii si fara semne, si refac legaturile din /media. True daca
	s-a mutat; fara legatura sau cu locul ocupat nu se atinge nimic."""
	parinte, nume = posixpath.split(punct)
	nou = posixpath.join(parinte, _FARA_SEMNE_RX.sub("", nume))
	if nou == punct or not _PUNCT_SIGUR_RX.fullmatch(nou):
		return False
	legaturi = []
	for n in os.listdir(dosarMedia):
		loc = posixpath.join(dosarMedia, n)
		if os.path.islink(loc) and posixpath.normpath(os.path.realpath(loc)) == punct:
			legaturi.append(loc)
	if not legaturi:
		return False
	if os.path.ismount(nou) or os.path.islink(nou):
		return False
	os.makedirs(nou, exist_ok=True)
	if os.listdir(nou):
		return False
	temporare = []
	try:
		for loc in legaturi:
			temporar = "%s.hds%d" % (loc, os.getpid())
			if os.path.lexists(temporar):
				os.remove(temporar)
			os.symlink(nou, temporar)
			temporare.append((temporar, loc))
	except OSError:
		for temporar, _loc in temporare:
			os.remove(temporar)
		os.rmdir(nou)
		raise
	if ruleaza(["/bin/mount", "-o", "move", punct, nou], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
			stderr=subprocess.DEVNULL) != 0:
		for temporar, _loc in temporare:
			os.remove(temporar)
		os.rmdir(nou)
		return False
	for temporar, loc in temporare:
		os.replace(temporar, loc)
	# mount.sh sterge la scoaterea stickului dosarul scris in fisierul lui din /tmp
	fisier = posixpath.join(dosarTmp, ".automount-" + nume)
	if os.path.exists(fisier):
		with open(fisier, "w", encoding="utf-8") as f:
			f.write(posixpath.basename(nou) + "\n")
	os.rmdir(punct)
	return True


def pregatesteNumeStick(cale):
	"""(motiv, punct) ca verificaNumeStick, dupa ce montarea cu spatii sau semne a fost mutata. Refuzul ramane numai daca
	mutarea n-a mers: atunci ofgwrite nu porneste."""
	motiv, punct = verificaNumeStick(cale)
	if motiv not in (REFUZ_SPATII, REFUZ_SEMNE) or posixpath.normpath(os.path.realpath(cale)) == posixpath.normpath(cale):
		return motiv, punct
	try:
		mutaMontarea(punct)
	except Exception as eroare:
		print("[MediuImagine] montarea %s nu s-a mutat: %s" % (punct, eroare))
	return verificaNumeStick(cale)



def _blocuri():
	"""Tools.BlockDevices (0.8.0, MNT1), si cand fisierul ruleaza singur (python3 MediuImagine.py) sau e incarcat de
	probe fara pachetul Tools: BlockDevices.py de langa"""
	m = sys.modules.get("hds_block_devices")
	if m is not None:
		return m
	try:
		from Tools import BlockDevices as m
		if hasattr(m, "sysBlockPath"):
			return m
	except ImportError:
		pass
	import importlib.util
	baza = os.path.join(os.path.dirname(os.path.abspath(__file__)), "BlockDevices")
	spec = importlib.util.spec_from_file_location("hds_block_devices", baza + (".py" if os.path.exists(baza + ".py") else ".pyc"))
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	sys.modules["hds_block_devices"] = m
	return m


VITEZE_USB = ((20000, "USB 3.2"), (10000, "USB 3.1"), (5000, "USB 3.0"), (480, "USB 2.0"), (1, "USB 1.1"))


def versiuneUsb(cale, clasa="/sys/class/block", bloc="/sys/block"):
	"""„USB 3.0” sau „USB 2.0”: viteza la care lucreaza acum stickul, din sysfs. Un stick USB 3 pus intr-un port USB 2
	arata 2.0, adica exact ce conteaza pentru om. None cand nu e pe USB sau nu se poate citi."""
	try:
		with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as f:
			montare = montareaCaii(posixpath.normpath(os.path.realpath(cale)), citesteMontari(f.read()))
		# 0.8.0 (MNT1): si pe sysfs-ul vechi (Vu+ Duo2, fara /sys/class/block): locul stickului din /sys/block/<disc>/device
		loc = _blocuri().sysBlockDevicePath(posixpath.basename(montare[0]), None, None, clasa, bloc)
		while len(loc) > 1:
			fisier = posixpath.join(loc, "speed")
			if os.path.exists(fisier):
				with open(fisier) as f:
					viteza = float(f.read().strip())
				for prag, nume in VITEZE_USB:
					if viteza >= prag:
						return nume
				return None
			loc = posixpath.dirname(loc)
	except Exception:
		pass
	return None


if __name__ == "__main__":
	if len(sys.argv) != 2:
		print("folosire: python3 MediuImagine.py <folderul cu kernel.bin si rootfs.tar.bz2>")
		sys.exit(2)
	permis, motiv, dispozitiv, punct = verificaMediuScriere(sys.argv[1])
	if permis:
		motivNume, punctNume = verificaNumeStick(sys.argv[1])
		if motivNume:
			permis, motiv, punct = False, motivNume, punctNume
	print("%s: %s%s" % ("PERMIS" if permis else "REFUZAT", motiv, " (%s pe %s)" % (dispozitiv, punct) if dispozitiv else ""))
	sys.exit(0 if permis else 1)
