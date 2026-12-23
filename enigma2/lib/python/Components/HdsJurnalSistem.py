# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsJurnalSistem.py: network log (/home/root/logs/hds-retea.log) and disk log (/home/root/logs/hds-discuri.log), format
# from Components/HdsJurnal.py. porneste() from mytest.py (once, after interface startup): a clock of PAUZA_S
# seconds reads only files from /sys and /proc and writes only what has changed:
# - network: each interface (excluding lo): link up/down, speed and duplex on cable, if it has an IPv4 address
#   (yes/no, without address), for Wi-Fi signal level in dBm (written at new link and at a change of at least PRAG_DBM),
#   number of reconnects. NO IP or MAC addresses, NO Wi-Fi network name.
# - disks: mounting and unmounting under /media and /run/media (device, file system, size, free space), space
#   under PRAG_LIBER_PROCENTE (at most one row per hour per disk). Mount folder name is written only if it is a
#   standard one (hdd, usb, usb1, sdcard, mmc, net...), otherwise "label". Clock
# is on main thread, but reads run on a separate thread (FRD, packet 2186: listdir on /sys/class/net held interface
# for 3.7 s; network reads from /sys wait for kernel network lock while driver works, and statvfs a disk that is
# waking up). A new check does not start while the previous one is still working. HdsJurnal writes from any thread.

import os
from _thread import allocate_lock
import re
import time

from Components import HdsJurnal
from Components.HdsResursePC import pePC, discProgram, LIBER_MINIM_PC

PAUZA_S = 30
PRAG_DBM = 10
PRAG_LIBER_PROCENTE = 5
FS_LOCALE = ("ext2", "ext3", "ext4", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "xfs", "btrfs",
	"f2fs", "hfsplus", "jfs", "reiserfs", "iso9660", "udf")
NUME_OBISNUITE = re.compile(r"^(hdd|usb\d*|sd[a-z]\d*|sdcard|mmc\d*|mmcblk\d+p\d+|net|autofs|cf|hdd\d*|usb_\w{1,4})$")

_ceas = [None]
_lucreaza = [False]
_retea = {}
_reconectari = {}
_discuri = {}
_avertizat_liber = {}
_paza_cazuta = [False]
_citire_retea_cazuta = [False]


def _citeste(cale, implicit=""):
	try:
		with open(cale) as f:
			return f.read().strip()
	except (IOError, OSError):
		return implicit


def _wifi_dbm(iface, proc="/proc/net/wireless"):
	text = _citeste(proc)
	for rand in text.splitlines()[2:]:
		p = rand.replace(":", " ").split()
		if len(p) >= 4 and p[0] == iface:
			try:
				nivel = int(float(p[3].rstrip(".")))
				if 128 <= nivel <= 255:
					nivel -= 256
				return nivel if -120 <= nivel < 0 else None
			except ValueError:
				return None
	return None


def _wifi_calitate(iface, proc="/proc/net/wireless"):
	"""Quality given by driver, without assumed conversion to dBm."""
	for rand in _citeste(proc).splitlines()[2:]:
		p = rand.replace(":", " ").split()
		if len(p) >= 3 and p[0] == iface:
			try:
				v = int(float(p[2].rstrip(".")))
				return v if 0 <= v <= 100 else None
			except ValueError:
				return None
	return None


def _are_ipv4(iface):
	"""yes/no: interface has an IPv4 address (read from /proc/net/route: a route on it)."""
	text = _citeste("/proc/net/route")
	return any(r.split()[0] == iface for r in text.splitlines()[1:] if r.split())


def stareRetea(sys_net="/sys/class/net"):
	stare = {}
	try:
		ifaces = sorted(os.listdir(sys_net))
	except OSError as e:
		if not _citire_retea_cazuta[0]:
			HdsJurnal.avert("retea", "citire", "lista interfetelor necitita (errno %s); pastrez starea anterioara" % e.errno)
		_citire_retea_cazuta[0] = True
		return None
	_citire_retea_cazuta[0] = False
	from Components.HdsPazaWifi import wifiDinProc
	wext = wifiDinProc(_citeste("/proc/net/wireless"))
	for i in ifaces:
		if i == "lo" or i.startswith(("sit", "ip6tnl", "tun", "dummy")):
			continue
		d = os.path.join(sys_net, i)
		wifi = i in wext or os.path.isdir(os.path.join(d, "wireless")) or os.path.exists(os.path.join(d, "phy80211"))
		sus = _citeste(os.path.join(d, "operstate")) == "up" or _citeste(os.path.join(d, "carrier")) == "1"
		s = {"wifi": wifi, "sus": sus}
		if sus and not wifi:
			s["viteza"] = _citeste(os.path.join(d, "speed"))
			s["duplex"] = _citeste(os.path.join(d, "duplex"))
		if sus:
			s["ipv4"] = _are_ipv4(i)
		if wifi and sus:
			modul = os.path.basename(os.path.realpath(os.path.join(d, "device/driver/module"))).lower()
			if modul in ("mt7601usta", "mt7650u_sta"):
				s["calitate"] = _wifi_calitate(i)
			else:
				s["dbm"] = _wifi_dbm(i)
		stare[i] = s
	return stare


def _text_iface(i, s):
	if not s["sus"]:
		return "%s legatura jos" % i
	parti = ["%s legatura sus" % i]
	if s.get("viteza") and s["viteza"] not in ("-1", ""):
		parti.append("%s Mb/s %s" % (s["viteza"], s.get("duplex") or ""))
	if s.get("dbm") is not None:
		parti.append("semnal %d dBm" % s["dbm"])
	if s.get("calitate") is not None:
		parti.append("calitate Wi-Fi %d%%" % s["calitate"])
	parti.append("adresa IPv4 %s" % ("da" if s.get("ipv4") else "nu"))
	return " ".join(p.strip() for p in parti)


def _jurnalPlacaWifi(iface):
	"""Identify each adapter on discovery, without logging its MAC, SSID or USB serial."""
	event = _citeste("/sys/class/net/%s/device/uevent" % iface)
	driver = re.search(r"^DRIVER=([\w.-]+)$", event, re.M)
	product = re.search(r"^PRODUCT=([0-9a-fA-F]{1,4})/([0-9a-fA-F]{1,4})/", event, re.M)
	if driver or product:
		usb = " USB %04x:%04x" % (int(product[1], 16), int(product[2], 16)) if product else ""
		HdsJurnal.info("retea", "wifi", "%s driver=%s%s" % (iface, driver[1] if driver else "?", usb))


def verificaReteaua(stare=None):
	stare = stareRetea() if stare is None else stare
	if stare is None:
		return
	for i, s in stare.items():
		v = _retea.get(i)
		if s.get("wifi") and not (v and v.get("wifi")):
			_jurnalPlacaWifi(i)
		if v is None:
			if i in _reconectari:
				_reconectari[i] += 1
				HdsJurnal.info("retea", "legatura", "%s (interfata reaparuta; reconectarea %d)" % (_text_iface(i, s), _reconectari[i]))
			else:
				HdsJurnal.info("retea", "legatura", _text_iface(i, s) + " (la pornire)")
		elif v["sus"] != s["sus"]:
			if s["sus"]:
				_reconectari[i] = _reconectari.get(i, 0) + 1
				HdsJurnal.info("retea", "legatura", "%s (reconectarea %d)" % (_text_iface(i, s), _reconectari[i]))
			else:
				HdsJurnal.avert("retea", "legatura", _text_iface(i, s))
		elif s["sus"] and (v.get("ipv4") != s.get("ipv4") or v.get("viteza") != s.get("viteza")):
			HdsJurnal.info("retea", "legatura", _text_iface(i, s))
		elif s.get("dbm") is not None and v.get("dbm") is not None and abs(s["dbm"] - v["dbm"]) >= PRAG_DBM:
			HdsJurnal.info("retea", "wifi", "%s semnal %d dBm (era %d dBm)" % (i, s["dbm"], v["dbm"]))
		elif s.get("calitate") is not None and v.get("calitate") is not None and abs(s["calitate"] - v["calitate"]) >= 10:
			HdsJurnal.info("retea", "wifi", "%s calitate Wi-Fi %d%% (era %d%%)" % (i, s["calitate"], v["calitate"]))
		else:
			if s.get("dbm") is not None and v.get("dbm") is not None:
				s["dbm"] = v["dbm"]  # compared with the last written
			if s.get("calitate") is not None and v.get("calitate") is not None:
				s["calitate"] = v["calitate"]
		_retea[i] = s
	for i in list(_retea):
		if i not in stare:
			if _retea[i]["sus"]:
				HdsJurnal.avert("retea", "legatura", "%s interfata disparuta" % i)
			else:
				HdsJurnal.info("retea", "legatura", "%s interfata disparuta (era fara legatura)" % i)
			_reconectari.setdefault(i, 0)
			del _retea[i]


def _nume_montare(punct):
	b = os.path.basename(punct.rstrip("/"))
	return punct if NUME_OBISNUITE.match(b) else os.path.dirname(punct.rstrip("/")) + "/eticheta"


def stareDiscuri(mounts="/proc/mounts"):
	stare = {}
	for rand in _citeste(mounts).splitlines():
		p = rand.split()
		if len(p) < 3 or not p[1].startswith(("/media/", "/run/media/")):
			continue
		if p[2] in ("tmpfs", "autofs", "ramfs"):
			continue
		punct = p[1].replace("\\040", " ")
		total = liber = 0
		if p[2] not in FS_LOCALE:
			# a dead network disk would stop the main thread in statvfs: only its type
			stare[punct] = {"dispozitiv": "retea", "fs": p[2], "total": 0, "liber": 0}
			continue
		try:
			st = os.statvfs(punct)
			total = st.f_blocks * st.f_frsize
			liber = st.f_bavail * st.f_frsize
		except (OSError, AttributeError):
			total = liber = 0
		stare[punct] = {"dispozitiv": os.path.basename(p[0]), "fs": p[2], "total": total, "liber": liber}
	return stare


def _gb(octeti):
	return "%.1f GB" % (octeti / 1e9)


def verificaDiscurile(stare=None, acum=None):
	stare = stareDiscuri() if stare is None else stare
	acum = time.time() if acum is None else acum
	for punct, d in stare.items():
		nume = _nume_montare(punct)
		if punct not in _discuri:
			HdsJurnal.info("discuri", "montare", "%s montat: %s %s, %s, liber %s" % (nume, d["dispozitiv"], d["fs"],
				_gb(d["total"]), _gb(d["liber"])))
		# ISO has fixed content: zero space to add files does not mean a filled disk.
		if not pePC() and d["fs"] != "iso9660" and d["total"] and d["liber"] * 100 < d["total"] * PRAG_LIBER_PROCENTE:
			if punct not in _avertizat_liber or acum - _avertizat_liber[punct] >= 3600:
				_avertizat_liber[punct] = acum
				HdsJurnal.avert("discuri", "spatiu", "%s aproape plin: liber %s din %s" % (nume, _gb(d["liber"]),
					_gb(d["total"])) + " | %s %s" % (d["dispozitiv"], d["fs"]))
		_discuri[punct] = d
	for punct in list(_discuri):
		if punct not in stare:
			HdsJurnal.info("discuri", "montare", "%s demontat (%s)" % (_nume_montare(punct), _discuri[punct]["dispozitiv"]))
			del _discuri[punct]


# Embedded receivers show low space only on the memory page, after reclamation (MEM1612B). Small flash (under
# MARE_MB) keeps the 10 MB limit; larger root storage, often shared by multiboot slots, uses the 5% and 100 MB
# limits of FAO1612B. The status is shared by the TV and web. Nothing is deleted automatically.
LIBER_MINIM_MB = 100
LIBER_MINIM_MIC_MB = 10
MARE_MB = 1000
_urmatoareaCuratare = 0.0


def _pragLiber(total):
	"""Free-space limit in bytes for a root filesystem of the given size."""
	return (LIBER_MINIM_MB if total >= MARE_MB * 1000000 else LIBER_MINIM_MIC_MB) * 1000000


def _putinLoc(total, liber):
	if not total:
		return False
	if total >= MARE_MB * 1000000 and liber * 100 < total * PRAG_LIBER_PROCENTE:
		return True
	return liber < _pragLiber(total)


# FAQ1612J (AS1061): under this free space the memory pages (TV and web) point to the optional move to a card,
# stick or disk. Only a hint on pages the user opens; it does not change the status limits above (MEM1612B, FAO1612B).
LIBER_OFERTA_MB = 100


DURATA_ANUNT_MS = 15000


def N_(text):
	"""Only the marker for translations; text is translated at display (_t)."""
	return text


# locations that the user can clean by themselves, with their names for the notice (the largest three go into the text)
LOCURI_MARI = (
	("/usr/lib/enigma2/python/Plugins/Extensions", N_("pluginurile")),
	("/usr/share/enigma2/picon", N_("siglele canalelor")),
	("/picon", N_("siglele canalelor")),
	("/home/root", N_("fișierele din /home/root")),
	("/var/cache/opkg", N_("pachetele descărcate")),
)
TEXT_ANUNT_SPATIU = N_("Memoria internă a receptorului e aproape plină: mai sunt liberi %s din %s.")
TEXT_ANUNT_OCUPA = N_("Ocupă cel mai mult: %s.")
TEXT_ANUNT_STERGE = N_("Șterge ce nu mai folosești (pluginurile din Meniu > Extensii, sigle sau fișiere vechi), ca receptorul să meargă bine.")
_spatiu_intern = {"zi": None, "de_aratat": None, "text": None, "avertizat": 0}
_spatiu_partajat = {"cand": None, "text": ""}
TEXT_PARTAJAT = N_("Storage on %s is shared with other multiboot slots and their userdata directories. The percentage includes all of them.")
TEXT_LOCURI_PARTAJATE = N_("Largest multiboot directories: %s.")
TEXT_MENIU_LOCURI = N_("Locurile de pornire împart același spațiu. În meniul Repornește în altă imagine vezi cât ocupă fiecare și poți șterge un loc nefolosit.")
# AS1033 (vuduo4klite 0.8.0): every image of the shared partition with its size, biggest first.
TEXT_LOCURI_IMAGINI = N_("Ce ocupă fiecare loc: %s.")
TEXT_LOC_PORNIT = N_("pornită")
TEXT_STERGE_LOC = N_("Alegi în meniu locul de care nu mai ai nevoie și apeși ALBASTRU (Șterge locul).")


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _mb(octeti):
	return ("%.0f MB" % (octeti / 1e6)) if octeti < 1e9 else ("%.1f GB" % (octeti / 1e9))


# Only the low-priority process traverses the disk; results live at most one day.
_marimi_dosare = {}
MARIMI_VALABILE_S = 24 * 3600


def _marimeDosar(cale, maxim=200000):
	"""Share slot sizes between background checks and the list, even across temporary mounts."""
	cheie = cale
	if re.fullmatch(r"linuxrootfs[0-9]+", os.path.basename(cale)):
		try:
			info = os.lstat(cale)
			cheie = (info.st_dev, info.st_ino, info.st_ctime_ns)
		except OSError:
			return 0
	acum = time.monotonic()
	vechi = _marimi_dosare.get(cheie)
	if vechi is not None and 0 <= acum - vechi[0] < MARIMI_VALABILE_S:
		return vechi[1]
	total = 0
	if not os.path.islink(cale) and os.path.isdir(cale) and not os.path.ismount(cale):
		import subprocess
		try:
			# Small images may ship du without one or both scheduling tools.
			for prefix in (['nice', '-n', '19', 'ionice', '-c3'], []):
				try:
					rez = subprocess.run(prefix + ['du', '-sxk', '--', cale],
						stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30, check=False)
				except FileNotFoundError:
					continue
				if rez.returncode == 0:
					total = max(0, int(rez.stdout.split(None, 1)[0])) * 1024
					break
		except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
			pass
	if total:
		_marimi_dosare[cheie] = (time.monotonic(), total)
	return total


def spatiuPartajat(mountinfo, marime=None):
	"""Read existing mounts only. Never mount, unmount or remove another image.

	The root field in mountinfo identifies rootsubdir even with /dev/root or
	UUID in the boot command. Only a whole-filesystem mount with the same
	major/minor number can expose the directories beside the running image.
	"""
	monturi = []
	for line in mountinfo.splitlines():
		parts = line.split()
		if len(parts) < 10 or '-' not in parts[6:]:
			continue
		sep = parts.index('-', 6)
		if sep + 2 >= len(parts) or parts[sep + 1] == 'rootfs':
			continue
		decode = lambda s: re.sub(r'\\([0-7]{3})', lambda m: chr(int(m.group(1), 8)), s)
		monturi.append((parts[2], decode(parts[3]), decode(parts[4]), decode(parts[sep + 2])))
	root = next((m for m in reversed(monturi) if m[2] == '/'), None)
	if not root or not re.fullmatch(r'/(?:[A-Za-z0-9_-]+/)?linuxrootfs[0-9]+', root[1]):
		return None
	rez = {'partitie': root[3], 'loc': root[1].lstrip('/'), 'locuri': []}
	whole = next((m[2] for m in monturi if m[0] == root[0] and m[1] == '/' and m[2] != '/'), None)
	if not whole:
		return rez
	base = os.path.join(whole, os.path.dirname(rez['loc']))
	if os.path.islink(base):
		return rez
	try:
		for name in os.listdir(base):
			if not re.fullmatch(r'(?:linuxrootfs[0-9]+|userdata[0-9]*)', name):
				continue
			path = os.path.join(base, name)
			if os.path.islink(path) or os.path.ismount(path) or not os.path.isdir(path):
				continue
			rez['locuri'].append((name, marime(path) if marime is not None else 0))
	except OSError:
		pass
	rez['locuri'].sort(key=lambda x: (-x[1], x[0]))
	return rez


def _locuriImagini(date):
	"""[(slot, image name, bytes, running)] of every slot on the shared partition, biggest first. Called only below the
	threshold, on the check worker. AS1033 (vuduo4klite): nothing mounted the whole partition, so the directory listing
	of spatiuPartajat stayed empty and the warning showed no sizes.
	1. With the boot directory already mounted: the same list as "Reboot to another image" (HdsPornireMultipla.locuri
	   + locuriCuSpatiu), which mounts the data partition only for the measurement.
	2. Otherwise (AS1033: /proc/mounts had only /), or when the list has no sizes: the partition of / is mounted a second
	   time (plain mount of an ext4 already mounted rw, nothing new is written), the linuxrootfsN directories beside the
	   running one are measured, then it is unmounted. A boot partition is never mounted from here."""
	try:
		from Components import HdsPornireMultipla as P
	except Exception as e:
		HdsJurnal.avert("discuri", "spatiu", "slot sizes for the warning: %r" % (e,))
		return []
	rez = []
	try:
		if P.dosarBoot() or P._dosarKexec():
			for l in P.locuriCuSpatiu(P.locuri()).get("locuri", []):
				octeti = int(l.get("mb") or 0) * 1000000
				if octeti:
					rez.append((str(l.get("loc", "")), l.get("imagine") or "", octeti, bool(l.get("acum"))))
	except Exception as e:
		HdsJurnal.avert("discuri", "spatiu", "slot list for the warning: %r" % (e,))
		rez = []
	if not rez:
		try:
			rez = _locuriDinPartitie(P, date)
		except Exception as e:
			HdsJurnal.avert("discuri", "spatiu", "slot directories for the warning: %r" % (e,))
			rez = []
	rez.sort(key=lambda x: (-x[2], x[0]))
	return rez


def _locuriDinPartitie(P, date):
	"""Fallback of _locuriImagini: measure the linuxrootfsN directories of the partition of / on a temporary mount."""
	dev = date.get('partitie', '')
	if dev == '/dev/root':
		dev = P.parametri(P.linieComanda()).get('root', '')
	if not re.fullmatch(r'/dev/(?:mmcblk[0-9]+p|sd[a-z]+)[0-9]+', dev or ''):
		return []
	dosar, inchide = P._monteazaReal(dev, 'ext4')
	if not dosar:
		return []
	rez = []
	try:
		prefix = os.path.dirname(date['loc'])
		baza = os.path.join(dosar, prefix) if prefix else dosar
		if os.path.islink(baza):
			return []
		for nume in os.listdir(baza):
			m = re.fullmatch(r'linuxrootfs([0-9]+)', nume)
			cale = os.path.join(baza, nume)
			if not m or os.path.islink(cale) or not os.path.isdir(cale) or os.path.ismount(cale):
				continue
			octeti = _marimeDosar(cale)
			if octeti:
				rez.append((m.group(1), P.numeImagine(cale), octeti, nume == os.path.basename(date['loc'])))
	finally:
		if inchide:
			inchide()
	return rez


def textSpatiuPartajat(date):
	if not date:
		return ''
	imagini = date.get('imagini')
	if imagini:
		pornit = _t(TEXT_LOC_PORNIT)
		parti = ['#%s %s%s %s' % (n, nume, ' (%s)' % pornit if acum else '', _mb(o)) for n, nume, o, acum in imagini]
		return _t(TEXT_LOCURI_IMAGINI) % ', '.join(parti) + ' ' + _t(TEXT_STERGE_LOC)
	text = _t(TEXT_PARTAJAT) % date['partitie']
	locuri = ['%s %s' % (n.replace('linuxrootfs', '#'), _mb(o)) for n, o in date['locuri'] if o >= 1000000]
	if locuri:
		text += ' ' + _t(TEXT_LOCURI_PARTAJATE) % ', '.join(locuri)
	return text


def verificaSpatiuPartajat(acum=None, cu_marimi=False):
	"""On worker: easy identification, sizes only under threshold, kept at most 24 h."""
	acum = time.time() if acum is None else acum
	if _spatiu_partajat['cand'] is not None and 0 <= acum - _spatiu_partajat['cand'] < MARIMI_VALABILE_S and _spatiu_partajat.get('cu_marimi') == cu_marimi:
		return _spatiu_partajat['text']
	try:
		with open('/proc/self/mountinfo', encoding='utf-8') as f:
			date = spatiuPartajat(f.read(), marime=_marimeDosar if cu_marimi else None)
	except OSError:
		date = None
	if date is not None and cu_marimi:
		date['imagini'] = _locuriImagini(date)
	text = textSpatiuPartajat(date)
	_spatiu_partajat.update(cand=acum, text=text, cu_marimi=cu_marimi)
	return text


def invalideazaSpatiu():
	"""Refresh both the cached banner and the measurements on the next check."""
	_marimi_dosare.clear()
	_spatiu_partajat.update(cand=None, text="")
	_spatiu_intern.update(text=None, de_aratat=None)


def anuntSpatiuPartajat():
	"""No filesystem access on the UI thread."""
	return _spatiu_partajat['text']


def textAnuntSpatiu(liber, total, locuri):
	"""locations = [(translated name, bytes)], largest first."""
	text = _t(TEXT_ANUNT_SPATIU) % (_mb(liber), _mb(total))
	mari = ["%s %s" % (nume, _mb(oct_)) for nume, oct_ in locuri[:3] if oct_ >= 1e6]
	if mari:
		text += " " + _t(TEXT_ANUNT_OCUPA) % ", ".join(mari)
	return text + " " + _t(TEXT_ANUNT_STERGE)


TEXT_ANUNT_PC = N_("Discul %s are puțin spațiu liber: mai sunt liberi %s din %s.")


def verificaDisculProgramului(acum=None):
	"""Fixed threshold of 5 GB, same status for screen notice and web banner."""
	acum = time.time() if acum is None else acum
	try:
		disc, total, liber = discProgram()
	except OSError:
		_spatiu_intern.update(text=None, de_aratat=None)
		return None
	if liber >= LIBER_MINIM_PC:
		_spatiu_intern.update(text=None, de_aratat=None)
		return None
	text = _t(TEXT_ANUNT_PC) % (disc, _gb(liber), _gb(total))
	_spatiu_intern["text"] = text
	if acum - _spatiu_intern["avertizat"] >= 3600:
		_spatiu_intern["avertizat"] = acum
		HdsJurnal.avert("discuri", "spatiu", text)
	zi = time.strftime("%Y-%m-%d", time.localtime(acum))
	if _spatiu_intern["zi"] == zi:
		return None
	_spatiu_intern.update(zi=zi, de_aratat=text)
	return text


def _curataIntern(liber):
	"""Retry abandoned installs without competing with an active package manager."""
	global _urmatoareaCuratare
	acum = time.monotonic()
	if acum < _urmatoareaCuratare:
		return False
	_urmatoareaCuratare = acum + (300 if liber < 50000000 else 3600)
	try:
		from Components import HdsPachete
		if HdsPachete.curata_cache() is None:
			_urmatoareaCuratare = acum + PAUZA_S
		if liber < 50000000:
			from Components import HdsCuratenieAutomata as A
			A.curataJurnale(["/home/root/logs"], None, rotite=True)
	except (OSError, ImportError, AttributeError) as e:
		HdsJurnal.avert("discuri", "spatiu", type(e).__name__)
	return True


def verificaMemoriaInterna(acum=None, statvfs=None, marime=None, punct="/"):
	"""Refresh the status on a worker without opening a dialog over live TV (MEM1612B); a critical shortage
	still refreshes the status once per day after an earlier 5% warning (FAO1612B)."""
	if pePC():
		_spatiu_intern["liber"] = None
		return verificaDisculProgramului(acum)
	acum = time.time() if acum is None else acum
	statvfs = statvfs or os.statvfs
	marime = marime or _marimeDosar
	try:
		st = statvfs(punct)
		if punct == "/" and statvfs is getattr(os, "statvfs", None) and _curataIntern(st.f_bavail * st.f_frsize):
			st = statvfs(punct)
		total = st.f_blocks * st.f_frsize
		liber = st.f_bavail * st.f_frsize
	except (OSError, AttributeError):
		_spatiu_intern["liber"] = None
		return None
	# Sample for the move hint and the cleanup offer, refreshed on every check, independent of the daily status.
	_tineLiber(total, liber)
	putin = _putinLoc(total, liber)
	partajat = verificaSpatiuPartajat(acum, cu_marimi=putin)
	if not putin:
		_spatiu_intern["text"] = None
		_spatiu_intern["de_aratat"] = None
		return None
	if acum - _spatiu_intern["avertizat"] >= 3600:
		_spatiu_intern["avertizat"] = acum
		HdsJurnal.avert("discuri", "spatiu", "memoria interna (/) aproape plina: liber %s din %s" % (_mb(liber), _mb(total)))
	zi = time.strftime("%Y-%m-%d", time.localtime(acum))
	# A 5% warning on a large partition must not hide a later critical shortage.
	critic = liber < _pragLiber(total)
	primaCritica = critic and _spatiu_intern.get("zi_critica") != zi
	if _spatiu_intern["zi"] == zi and _spatiu_intern["text"] and not primaCritica and not partajat:
		return None
	if partajat:
		text = _t(TEXT_ANUNT_SPATIU) % (_mb(liber), _mb(total)) + " " + _t(TEXT_MENIU_LOCURI) + " " + partajat
	else:
		locuri = {}
		for cale, nume in LOCURI_MARI:
			if marime is _marimeDosar:
				try:
					if os.stat(cale).st_dev != os.stat(punct).st_dev:
						continue
				except OSError:
					continue
			locuri[nume] = locuri.get(nume, 0) + marime(cale)
		ordonate = sorted(((_t(n), o) for n, o in locuri.items()), key=lambda x: -x[1])
		text = textAnuntSpatiu(liber, total, ordonate)
	if _spatiu_intern["zi"] == zi and not primaCritica:
		# Refresh the existing memory status after a second low-space event.
		_spatiu_intern["text"] = text
		if _spatiu_intern["de_aratat"]:
			_spatiu_intern["de_aratat"] = text
		return None
	if critic:
		_spatiu_intern["zi_critica"] = zi
	# Receivers never open a dialog for this (MEM1612B); the status page and the web banner show it.
	_spatiu_intern.update(zi=zi, text=text, de_aratat=None)
	return text


def _tineLiber(total, liber):
	_spatiu_intern["liber"] = liber if total > 0 and 0 <= liber < LIBER_OFERTA_MB * 1000000 else None


def _mbLiber(liber):
	"""Round down so a value below the limit never reads as 100 MB."""
	return "%d,%d MB" % (liber // 1000000, liber // 100000 % 10)


def ofertaSpatiu():
	"""(hint, Setup key) for the memory pages while / has under LIBER_OFERTA_MB free, else None. Reads the latest
	worker sample only, so the UI thread never touches the disks."""
	liber = _spatiu_intern.get("liber")
	if liber is None:
		return None
	from Components.config import config
	usage = config.usage
	if not hasattr(usage, "hds_spatiu_automat"):
		return None
	grupat = getattr(getattr(usage, "hds_preferinte_grupate", None), "value", False)
	text = _t(N_("Spațiu intern redus. Mai ai %s liberi.")) % _mbLiber(liber)
	return text, "hds_osd_sistem" if grupat else "usage"


def anuntSpatiu():
	"""Notice text while / is under threshold (web banner, without disk reads: check status from 30 s), otherwise ""."""
	return _spatiu_intern["text"] or ""


# FAS1612G (AS1117): under PRAG_CURATENIE free on /, the memory pages (TV: yellow in Informatii > Memorie; web:
# /information/memory) offer to delete optional translation sources (.po of other languages in extensions) and the
# downloaded packages in the opkg cache. Only on request from a page the user opened: no dialog over live TV (MEM1612B).
PRAG_CURATENIE = 50 * 1000000
CURATARE_VIZIBILA_S = 600
_curatare = allocate_lock()
_curatare_rezultat = {"cand": None, "text": ""}
TEXT_CURATENIE = N_("Ștergi fișierele sursă de traducere nefolosite ale extensiilor și pachetele din cache? Traducerile instalate se păstrează.")
TEXT_EROARE_CURATENIE = N_("Nu am putut curăța memoria internă.")


def intrebareCuratenie():
	"""The cleanup offer while the latest worker sample is under PRAG_CURATENIE, else "" (no disk access)."""
	liber = _spatiu_intern.get("liber")
	return _t(TEXT_CURATENIE) if liber is not None and liber < PRAG_CURATENIE else ""


def curatareInCurs():
	return _curatare.locked()


def mesajCuratenie(acum=None):
	"""Result of the last cleanup, shown for CURATARE_VIZIBILA_S on the TV and web memory pages."""
	cand = _curatare_rezultat["cand"]
	acum = time.monotonic() if acum is None else acum
	if cand is None or acum - cand > CURATARE_VIZIBILA_S:
		return ""
	return _curatare_rezultat["text"]


def curataMemoria():
	"""Shared TV/web worker. Recheck the actual free space even for an old page."""
	if not _curatare.acquire(False):
		return {"result": False, "message": _t("Curățarea este deja în curs.")}
	try:
		rezultat = _curataMemoria()
	except Exception as e:
		HdsJurnal.avert("discuri", "spatiu", "curatarea memoriei interne: %r" % (e,))
		rezultat = {"result": False, "message": _t(TEXT_EROARE_CURATENIE)}
	finally:
		_curatare.release()
	_curatare_rezultat.update(cand=time.monotonic(), text=rezultat["message"])
	return rezultat


def _curataMemoria():
	from Components import HdsCuratenie
	if pePC():
		return {"result": False, "message": _t(TEXT_EROARE_CURATENIE)}
	st = os.statvfs("/")
	if not st.f_blocks or not st.f_frsize or st.f_bavail * st.f_frsize >= PRAG_CURATENIE:
		# An old page: refresh the sample so the offer goes away at once, not at the next worker check.
		_tineLiber(st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize)
		return {"result": False, "message": _t("Curățarea nu mai este necesară.")}
	from Components.Language import language
	rezultat = HdsCuratenie.curataSurseSiCache(language.getLanguage())
	if rezultat is None:
		return {"result": False, "ocupat": True, "message": _t("Așteaptă să se încheie instalarea pachetelor și încearcă din nou.")}
	sterse, erori = rezultat
	st = os.statvfs("/")
	total = st.f_blocks * st.f_frsize
	liber = st.f_bavail * st.f_frsize
	# The next worker check measures again; until then the pages show the new figure.
	invalideazaSpatiu()
	_tineLiber(total, liber)
	text = _t("Fișiere șterse: %d. Spațiu liber acum: %s.") % (sterse, _mb(liber))
	if erori:
		text += " " + _t("Unele fișiere nu au putut fi șterse.")
	if liber < PRAG_CURATENIE:
		text += " " + _t(TEXT_ANUNT_STERGE)
	return {"result": not erori, "message": text, "sterse": sterse, "liber": liber}


def anuntSpatiuDeAratat():
	"""On interface thread: notice due today (only once), then None."""
	text = _spatiu_intern["de_aratat"]
	_spatiu_intern["de_aratat"] = None
	return text


def _arataAnuntSpatiu():
	"""From main thread clock: notice on screen, like network notices (Screens/HdsAnuntRetea), not in standby."""
	if not _spatiu_intern["de_aratat"]:
		return
	try:
		from Screens import Standby
		if Standby.inStandby is not None:
			return
		from Screens.InfoBar import InfoBar
		if InfoBar.instance is None:
			return
		text = anuntSpatiuDeAratat()
		from Screens import HdsAnuntRetea
		HdsAnuntRetea.arata(InfoBar.instance.session, text, "", DURATA_ANUNT_MS)
	except Exception as e:
		HdsJurnal.avert("discuri", "spatiu", "anuntul memoriei interne: %r" % (e,))


def _tic():
	stare = None
	try:
		stare = stareRetea()
		if stare is not None:
			verificaReteaua(stare)
	except Exception:
		pass
	# Wi-Fi watchdog (Components/HdsPazaWifi.py): a USB Wi-Fi card left without link starts its chip again; with status
	# already read here, on this thread
	if stare is not None:
		try:
			from Components import HdsPazaWifi
			HdsPazaWifi.tic(stare)
		except Exception as e:
			# once: a broken watchdog must not show in log like one that has nothing to do
			if not _paza_cazuta[0]:
				_paza_cazuta[0] = True
				HdsJurnal.avert("retea", "wifi", "paznicul Wi-Fi a cazut: %r" % (e,))
	try:
		verificaDiscurile()
	except Exception:
		pass
	try:
		verificaMemoriaInterna()
	except Exception:
		pass


def _porneste_fir(tinta):
	"""A new thread, without waiting for its start (like Hds/DabT2/fundal.py). Probes can replace it."""
	try:
		import _thread as fire
	except ImportError:  # Python 2.7
		import thread as fire
	fire.start_new_thread(tinta, ())


def _verificare():
	try:
		_tic()
	finally:
		_lucreaza[0] = False


def _tic_in_fundal():
	"""Schedule a single background check. Only the desktop application uses a popup."""
	if pePC():
		_arataAnuntSpatiu()
	import sys
	activitate = sys.modules.get('Components.HdsActualizari')
	if activitate is not None and activitate.fara_taste_de() < 3:
		return
	if _lucreaza[0]:
		return
	_lucreaza[0] = True
	try:
		_porneste_fir(_verificare)
	except Exception:
		_lucreaza[0] = False


def porneste():
	if _ceas[0] is not None:
		return
	try:
		from enigma import eTimer
	except ImportError:
		_ceas[0] = False
		return
	t = eTimer()
	t.callback.append(_tic_in_fundal)
	t.start(PAUZA_S * 1000, False)
	_ceas[0] = t
	_tic_in_fundal()
