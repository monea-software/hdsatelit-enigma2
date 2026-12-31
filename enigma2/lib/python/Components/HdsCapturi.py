# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCapturi.py: receiver screenshots (capture key, gallery, receiver forum, web page).
#
# Locations:
# - "stick": a partition mounted from external storage (stick, card reader, or USB disk), written and local:
#   not in RAM, not from network, not on internal memory (root disk). The stick has priority over a disk. Captures
#   stay in <point>/hds-capturi/;
# - "memory": receiver memory, DOSAR_MEMORIE, with a small limit (MEMORIE_MAX_CAPTURI and MEMORIE_MAX_OCTETI; the oldest
#   are deleted) and no writing when it would remain below LIBER_MINIM free bytes. Name:
# captura-AAAA-LL-ZZ-HHMMSS.jpg (local time; two captures in the same second receive -2, -3...). Pictures uploaded from
# the web can also be PNG: capture-...png. Only names of this type are read, shared, and deleted (whitelist).
#
# Capture (fa): grab, JPEG, full resolution. The channel image enters only when the decoder is ready, after guarding captures from
# the web interface (Plugins/Extensions/HdsWebControl/captura_sigura.py); otherwise, or without guarding, only menus (grab
# -o). Nothing in standby. fa() waits for the grab (at most TIMP_GRAB_S, then the process is stopped): it is called on a thread;
# LucrareCaptura (faPeFir) is the ready-made thread.
#
# Capture key (starts, from mytest.py): global key binding, like the HELP key (Components/HdsAjutor.py): KEY_CONTEXT_MENU
# (the third key with a screen icon on the Viper remote control) and KEY_SYSRQ (Print Screen on a USB keyboard), anywhere
# except standby. After capture, a small message at the top right (Screens/HdsForumReceptor.py, HdsCapturaSalvata),
# which does not intercept keys; the previous message is hidden before the capture so it does not appear in it.
#
# The file does not import anything from enigma2 on load: PC tests use it directly (_test changes sources).

import os
import re
import shutil
import stat
import subprocess
import threading
import time

NUME_DOSAR = "hds-capturi"
DOSAR_MEMORIE = "/home/root/hds-capturi"
MEMORIE_MAX_CAPTURI = 15
MEMORIE_MAX_OCTETI = 20 * 1024 * 1024
LIBER_MINIM = 50 * 1024 * 1024
# Free space required on stick above capture size.
LIBER_STICK = 1024 * 1024
# A picture added from web: how much the forum receives per picture (25 pieces of 160 KB).
ADAUGA_MAX = 25 * 160 * 1024
CALITATE_JPEG = 85
TIMP_GRAB_S = 10
OPRIRE_GRAB_S = 2
CAPTURA_MINIMA = 1024
PAUZA_RELUARE_VIDEO_S = 0.12

STICK = "stick"
MEMORIE = "memorie"

# Locations where external storage is mounted (stable names and udev mounts).
PREFIXE = ("/media/", "/run/media/", "/mnt/")
# Local storage devices (no network: share source does not start with /dev/).
_DISPOZITIV = re.compile(r"\A/dev/(sd[a-z]+|mmcblk[0-9]+|nvme[0-9]+n[0-9]+|hd[a-z]+|vd[a-z]+)p?[0-9]*\Z")
_NUME = re.compile(r"\Acaptura-[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6}(?:-[0-9]{1,3})?\.(?:jpg|png)\Z")
_JPEG = b"\xff\xd8\xff"
_PNG = b"\x89PNG\r\n\x1a\n"

# Sources read, changed by PC tests: mounts, /sys/block, /proc/cmdline, statvfs, realpath, root
# device, standby state, and capture command.
_proba = {}

_lacat = threading.RLock()


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon display."""
	return text


def _t(text):
	"""Translation enigma2, or the text itself (PC tests)."""
	if not text:
		return text or ""
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsCapturi] %s" % text)


def _stocare():
	from Components import HdsStocare
	return HdsStocare


# ------------------------------------------------------------------ locations

def _montari():
	m = _proba.get("montari")
	if m is not None:
		return m
	return _stocare()._montari()


def _discul(dispozitiv):
	"""/dev/sda1 -> sda, /dev/mmcblk1p1 -> mmcblk1; "" for anything else."""
	m = _DISPOZITIV.match(dispozitiv or "")
	return m.group(1) if m else ""


def discRadacina(montari=None):
	"""Internal memory disk (of root '/'): from mounts, then from root= in /proc/cmdline; "" if unknown."""
	disc = ""
	for punct, _fel, disp in (montari if montari is not None else _montari()):
		if punct == "/":
			d = disp
			if d == "/dev/root":
				try:
					d = (_proba.get("realpath") or os.path.realpath)(d)
				except (OSError, ValueError):
					pass
			disc = _discul(d) or disc
	if disc:
		return disc
	try:
		with open(_proba.get("cmdline", "/proc/cmdline"), "r", encoding="utf-8", errors="replace") as f:
			m = re.search(r"(?:^|\s)root=(\S+)", f.read())
		if m:
			return _discul(m.group(1))
	except (OSError, IOError):
		pass
	return ""


def _amovibil(disc):
	try:
		with open(os.path.join(_proba.get("sys_block", "/sys/block"), disc, "removable"), "r", encoding="utf-8",
				errors="replace") as f:
			return f.read().strip() == "1"
	except (OSError, IOError):
		return False


def _radacinaAltaImagine(punct):
	"""True when the mount is the root of another installed image (multiboot slot on a stick or card, as
	/run/media/rootfs2-sda2): its own enigma2 is there. Screenshots must not go into another image's system files
	(tfrc, SF8008 Supreme, LinuxSat 164215 #972716)."""
	exista = _proba.get("exista") or os.path.exists
	for parte in ("usr/bin/enigma2", "etc/enigma2/settings"):
		try:
			if exista(os.path.join(punct, parte)):
				return True
		except (OSError, ValueError):
			pass
	return False


def _stick():
	"""(point, removable) for the external storage currently used, or None. Stick (removable = 1) has priority; in case of
	a tie, the first one mounted under /media/. Root of another image (multiboot location on stick) is not taken."""
	montari = _montari()
	radacina = discRadacina(montari) or "mmcblk0"
	S = _stocare()
	vazute = set()
	gasite = []
	for punct, fel, disp in montari:
		if not (punct + "/").startswith(PREFIXE) or fel in S.FS_IN_MEMORIE:
			continue
		disc = _discul(disp)
		if not disc or disc == radacina or disp in vazute or _radacinaAltaImagine(punct):
			continue
		try:
			bun, _motiv = S.verificaDisc(punct, montari, _proba.get("dev_radacina"), _proba.get("statvfs"),
				_proba.get("realpath"))
		except Exception as e:
			_jurnal("locul %s: %s" % (punct, e))
			bun = False
		if not bun:
			continue
		vazute.add(disp)
		gasite.append((0 if _amovibil(disc) else 1, 0 if punct.startswith(PREFIXE[0]) else 1, len(gasite), punct))
	if not gasite:
		return None
	gasite.sort()
	return gasite[0][3], gasite[0][0] == 0


def _dosarAles():
	if "dosar_ales" in _proba:
		return _proba["dosar_ales"]
	try:
		from Components.config import config
		if config.usage.hds_capturi_dosar_ales.value:
			return str(config.usage.hds_capturi_dosar.value).strip()
	except (ImportError, AttributeError):
		pass
	return None


def _locAles(dosar):
	"""Keeps the choice even when the disk is missing, without writing to the flash in its place."""
	rez = {"cheie": STICK, "nume": _t("Screenshot folder"), "dosar": dosar,
		"disponibil": False, "amovibil": False, "personalizat": True}
	if not dosar or not os.path.isabs(dosar) or "\x00" in dosar:
		return rez
	from Components import HdsStocare as S
	montari = _montari()
	m = S.montarePentru(dosar, montari, _proba.get("realpath"))
	if not m or m[0] == "/" or _radacinaAltaImagine(m[0]):
		return rez
	parinte = dosar
	while not os.path.exists(parinte):
		sus = os.path.dirname(parinte)
		if sus == parinte:
			return rez
		parinte = sus
	bun, _motiv = S.verificaDisc(parinte, montari, _proba.get("dev_radacina"), _proba.get("statvfs"),
		_proba.get("realpath"))
	rez["disponibil"] = bun
	return rez


def locuri():
	"""[{key, name, folder, available}]: first stick (or USB disk), then receiver memory."""
	dosar = _dosarAles()
	s = _stick() if dosar is None else None
	if dosar is not None:
		stick = _locAles(dosar)
	elif s is None:
		stick = {"cheie": STICK, "nume": _t("Stick USB"), "dosar": "", "disponibil": False, "amovibil": True}
	else:
		stick = {"cheie": STICK, "nume": _t("Stick USB") if s[1] else _t("Disc USB"),
			"dosar": s[0].rstrip("/") + "/" + NUME_DOSAR, "disponibil": True, "amovibil": s[1]}
	if s is not None:
		try:
			from Components.Harddisk import storagePathName
			text = storagePathName(s[0])
			if text != s[0]:
				stick["nume"] = text
		except ImportError:
			pass
	memorie = {"cheie": MEMORIE, "nume": _t("Memoria receptorului"), "dosar": _proba.get("memorie", DOSAR_MEMORIE),
		"disponibil": True, "amovibil": False}
	return [stick, memorie]


def _loc(cheie, lista_locuri=None):
	for l in (lista_locuri if lista_locuri is not None else locuri()):
		if l["cheie"] == cheie:
			return l
	return None


def locImplicit(lista_locuri=None):
	"""Where a new capture goes: on stick when present, otherwise in receiver memory."""
	lista_locuri = lista_locuri if lista_locuri is not None else locuri()
	s = _loc(STICK, lista_locuri)
	if s and s.get("personalizat"):
		return s
	return s if s and s["disponibil"] else _loc(MEMORIE, lista_locuri)


# ------------------------------------------------------------------ list, path, deletion

def numeValid(nume):
	return isinstance(nume, str) and bool(_NUME.match(nume))


def _fisiere(dosar):
	"""[(name, path, when, size)] of captures in the folder (only regular files with names from the whitelist)."""
	rez = []
	try:
		nume = os.listdir(dosar)
	except (OSError, IOError):
		return rez
	for n in nume:
		if not numeValid(n):
			continue
		c = os.path.join(dosar, n)
		try:
			s = os.lstat(c)
		except OSError:
			continue
		if not stat.S_ISREG(s.st_mode):
			continue
		rez.append((n, c, int(s.st_mtime), int(s.st_size)))
	return rez


def lista(cheie=None):
	"""[{name, path, location, when (UNIX seconds), size}] from `cheie` location (or from both), newest first."""
	rez = []
	for l in locuri():
		if (cheie is not None and l["cheie"] != cheie) or not l["disponibil"] or not l["dosar"]:
			continue
		for n, c, cand, marime in _fisiere(l["dosar"]):
			rez.append({"nume": n, "cale": c, "loc": l["cheie"], "cand": cand, "marime": marime})
	rez.sort(key=lambda x: (x["cand"], x["nume"]), reverse=True)
	return rez


def cale(nume, loc):
	"""Safe path of capture `nume` from `loc` location, or None (name outside whitelist, missing location, missing
	file or not a regular file)."""
	if not numeValid(nume):
		return None
	l = _loc(loc)
	if l is None or not l["disponibil"] or not l["dosar"]:
		return None
	c = os.path.join(l["dosar"], nume)
	try:
		if not stat.S_ISREG(os.lstat(c).st_mode):
			return None
	except OSError:
		return None
	return c


def sterge(nume, loc):
	"""-> (success, message)."""
	c = cale(nume, loc)
	if c is None:
		return False, _t("Captura nu mai există.")
	with _lacat:
		try:
			os.remove(c)
		except OSError as e:
			_jurnal("stergerea %s: %s" % (nume, e))
			return False, _t("Captura nu s-a putut șterge.")
	return True, ""


# ------------------------------------------------------------------ writing

def _liber(dosar):
	f = _proba.get("liber")
	if f is not None:
		return f(dosar)
	try:
		return int(shutil.disk_usage(dosar).free)
	except (OSError, ValueError):
		return None


def _numeNou(dosar, extensie, acum=None):
	baza = time.strftime("captura-%Y-%m-%d-%H%M%S", time.localtime(time.time() if acum is None else acum))
	n = "%s.%s" % (baza, extensie)
	k = 2
	while os.path.lexists(os.path.join(dosar, n)) and k < 1000:
		n = "%s-%d.%s" % (baza, k, extensie)
		k += 1
	return n


def _scrie(cale_fisier, octeti):
	""".nou file next to the final one, fsync, os.replace (a crash does not leave a half-finished capture)."""
	nou = cale_fisier + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale_fisier)
	except BaseException:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def limiteazaMemoria(dosar=None):
	"""In receiver memory: at most MEMORIE_MAX_CAPTURI and MEMORIE_MAX_OCTETI; oldest are deleted."""
	dosar = dosar or _proba.get("memorie", DOSAR_MEMORIE)
	with _lacat:
		f = sorted(_fisiere(dosar), key=lambda x: (x[2], x[0]))
		total = sum(x[3] for x in f)
		while f and (len(f) > MEMORIE_MAX_CAPTURI or total > MEMORIE_MAX_OCTETI):
			n, c, _cand, marime = f.pop(0)
			try:
				os.remove(c)
			except OSError as e:
				_jurnal("limita memoriei, %s: %s" % (n, e))
			total -= marime


def _salveaza(octeti, extensie, l, acum=None, valida=None):
	"""Write picture to `l` location -> (success, cale_sau_mesaj)."""
	dosar = l["dosar"]
	with _lacat:
		try:
			os.makedirs(dosar, exist_ok=True)
		except OSError as e:
			_jurnal("dosarul %s: %s" % (dosar, e))
			return False, _t("Captura nu s-a putut salva.")
		liber = _liber(dosar)
		if l["cheie"] == MEMORIE:
			if liber is not None and liber - len(octeti) < LIBER_MINIM:
				return False, _t("Nu mai e loc în memoria receptorului pentru capturi. Pune un stick USB.")
		elif liber is not None and liber < len(octeti) + LIBER_STICK:
			return False, _t("Nu mai e loc pe stick pentru capturi.")
		n = _numeNou(dosar, extensie, acum)
		c = os.path.join(dosar, n)
		try:
			_scrie(c, octeti)
		except (OSError, IOError) as e:
			_jurnal("scrierea %s: %s" % (c, e))
			return False, _t("Captura nu s-a putut salva.")
		if l["cheie"] == MEMORIE:
			limiteazaMemoria(dosar)
	return True, c


def inStandby():
	f = _proba.get("standby")
	if f is not None:
		return bool(f())
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


def _paza():
	"""Decoder guard (captura_sigura), or None (then only menus, without channel image)."""
	try:
		from Plugins.Extensions.HdsWebControl import captura_sigura
		return captura_sigura
	except Exception:
		return None


def motivRefuzCaptura():
	"""Capture is no longer refused for screens with secrets (shows what is
	on TV). Function remains, so callers (capture key, forum page) work unchanged."""
	return ""


def imagineaCanalului():
	"""True when capture can also take the channel image (decoder is ready, not in standby); otherwise only menus.
	On the enigma2 thread (reads receiver state)."""
	f = _proba.get("imagine")
	if f is not None:
		return bool(f())
	cs = _paza()
	if cs is None:
		return False
	try:
		ce, motiv = cs.decide("all")
	except Exception as e:
		_jurnal("paza capturii: %s" % e)
		return False
	if ce != "da":
		# CPT1: a capture without channel image (only menus, -o) comes out black when no menu is on screen: the
		# reason remains in the log.
		_jurnal("captura fara imaginea canalului (numai meniurile): %s %s" % (ce, motiv))
	return ce == "da"


def _comandaGrab(cu_imagine):
	return ["grab", "-q", "-s", "-j", str(CALITATE_JPEG)] + ([] if cu_imagine else ["-o"])


def _ruleaza(comanda):
	"""(code, bytes) of grab; (None, b"") when missing or does not end in TIMP_GRAB_S. After kill() waiting is
	bounded (a grab blocked in driver does not hold the thread)."""
	f = _proba.get("grab")
	if f is not None:
		return f(comanda)
	stare, cod, iesire = ruleazaGrab(comanda, TIMP_GRAB_S)
	return (cod, iesire) if stare == "ok" else (None, b"")


# grab processes stopped with kill() that did not exit (blocked in driver, D state): as long as one lives, ruleazaGrab does not start
# another (it would block the same way)
_grabRamase = []
_lacatGrab = threading.Lock()
_executieGrab = threading.Lock()


def grabRamasInViata():
	"""True as long as a grab stopped with kill() hasn't exited yet; poll() also collects it when it has exited."""
	with _lacatGrab:
		_grabRamase[:] = [p for p in _grabRamase if p.poll() is None]
		return bool(_grabRamase)


def ruleazaGrab(comanda, termen_s, oprire_s=OPRIRE_GRAB_S):
	"""(state, code, bytes), with common guard and bounded wait on worker."""
	stare, cod, iesire, _erori = ruleazaGrabDetaliat(comanda, termen_s, oprire_s)
	return stare, cod, iesire


def ruleazaGrabDetaliat(comanda, termen_s, oprire_s=OPRIRE_GRAB_S):
	"""Same guard for web, support, and local captures, including stderr for web diagnostics."""
	if not _executieGrab.acquire(False):
		return "ocupat", None, b"", b""
	try:
		return _grabCuReluareVideo(comanda, termen_s, oprire_s)
	finally:
		_executieGrab.release()


def _origineCaptura():
	"""Only Python attributes already published by navigation; no enigma2 calls on the worker."""
	import sys
	nav = getattr(sys.modules.get("NavigationInstance"), "instance", None)
	standby = getattr(sys.modules.get("Screens.Standby"), "inStandby", None)
	return (nav, getattr(nav, "hdsGeneratieZap", None), getattr(nav, "hdsServiciuPornitLa", None), standby)


def _zonaVideoNeagra(date):
	"""True for black center area, False for details, None if raster cannot be read. The
	bottom channel bar and edge logos do not confirm the video layer. A night frame can be just as black:
	the result requires at most a retry, do not reject the image and do not use file size.
	"""
	try:
		from io import BytesIO
		from PIL import Image
		with Image.open(BytesIO(date)) as im:
			if im.format not in ("PNG", "JPEG") or im.width * im.height > 3840 * 2160:
				return None
			im.draft("RGB", (640, 360))
			w, h = im.size
			if min(w, h) < 16:
				return None
			with im.crop((w // 5, h // 5, w * 4 // 5, h * 3 // 5)) as zona:
				with zona.convert("RGB") as rgb:
					return all(maxim <= 12 for minim, maxim in rgb.getextrema())
	except Exception:
		return None


def _grabCuReluareVideo(comanda, termen_s, oprire_s):
	"""At most two reads under the same lock and timeout. Explicit OSD does not request video."""
	origine = _origineCaptura()
	termen = time.monotonic() + termen_s
	prima = _ruleazaGrabDetaliat(comanda, termen_s, oprire_s)
	if _origineCaptura() != origine:
		return "anulata", None, b"", b""
	if "-o" in comanda or prima[0] != "ok" or prima[1] != 0:
		return prima
	if _zonaVideoNeagra(prima[2]) is not True:
		return prima
	ramas = termen - time.monotonic()
	if ramas <= PAUZA_RELUARE_VIDEO_S:
		return prima
	time.sleep(PAUZA_RELUARE_VIDEO_S)
	if _origineCaptura() != origine:
		return "anulata", None, b"", b""
	ramas = termen - time.monotonic()
	if ramas <= 0:
		return prima
	_jurnal("grab: zona video neagra, o singura recitire in termenul ramas")
	a_doua = _ruleazaGrabDetaliat(comanda, ramas, oprire_s)
	if _origineCaptura() != origine:
		return "anulata", None, b"", b""
	if a_doua[0] == "ok" and a_doua[1] == 0 and _zonaVideoNeagra(a_doua[2]) is False:
		return a_doua
	# A real black or a failed retry does not lose the first valid capture.
	return prima


# HD Satelit on a computer (Windows, Linux, OS): the window itself saves its picture as a BMP at the path written in this file (lib/gdi/sdl.cpp)
CERERE_PC = "/tmp/hds-captura-cere"
CADRU_PC = "/tmp/hds-cadru-"


def _stergeCadre():
	import glob
	for f in glob.glob(CADRU_PC + "*.bmp"):
		try:
			os.unlink(f)
		except OSError:
			pass


def _pePC():
	try:
		from Components.HdsSetariAplicatie import pe_pc
		return pe_pc()
	except ImportError:
		return False


def _cadruPC(comanda, termen_s):
	"""The capture on a computer, with the options of `grab`: -j quality, -p PNG, -r width. grab.exe waited for a drawing that comes once a
	minute on a still menu (502, 503), and the grab of Linux reads /dev/fb0, where a window never is. None: Pillow is missing, use grab."""
	try:
		from io import BytesIO
		from PIL import Image
	except ImportError:
		return None
	from Components.HdsSetariAplicatie import redeseneaza
	optiune = lambda n, lipsa: int(comanda[comanda.index(n) + 1]) if n in comanda else lipsa
	sfarsit = time.monotonic() + termen_s
	_stergeCadre()     # one that came after its capture had given up
	cadru = "%s%d.bmp" % (CADRU_PC, time.monotonic_ns())
	try:
		with open(CERERE_PC + ".nou", "w") as f:
			f.write(cadru)
		os.replace(CERERE_PC + ".nou", CERERE_PC)     # the window never sees half of a path
		date = b""
		while time.monotonic() < sfarsit:
			if os.path.exists(CERERE_PC):
				redeseneaza()
			else:
				try:
					with open(cadru, "rb") as f:
						date = f.read()
				except OSError:     # not there yet; on Windows also: the window is still writing it
					date = b""
				# SDL_SaveBMP writes the size of the file in its header at the very end; until then it is 0
				if 54 < int.from_bytes(date[2:6], "little") <= len(date):
					break
				date = b""
			time.sleep(0.03)
		if not date:
			_jurnal("captura pe calculator: fereastra nu a dat cadrul in %d s" % termen_s)
			return "termen", None, b"", b""
		with Image.open(BytesIO(date)) as im:
			im = im.convert("RGB")
			latime = optiune("-r", 0)
			if 0 < latime != im.width:
				im = im.resize((latime, max(1, round(im.height * latime / im.width))), Image.LANCZOS)
			iesire = BytesIO()
			if "-p" in comanda:
				im.save(iesire, "PNG", compress_level=1)
			else:
				im.save(iesire, "JPEG", quality=max(1, min(95, optiune("-j", CALITATE_JPEG))))
		return "ok", 0, iesire.getvalue(), b""
	except Exception as e:
		_jurnal("captura pe calculator: %r" % (e,))
		return "ok", 1, b"", repr(e).encode("utf-8", "replace")
	finally:
		try:
			os.unlink(CERERE_PC)
		except OSError:
			pass
		_stergeCadre()


def _ruleazaGrabDetaliat(comanda, termen_s, oprire_s):
	"""grab with bounded waiting, on a separate thread (never on enigma2 thread: on HiSilicon grab started from there, with
	loop stopped while waiting, passes deadline). Returns (state, code, stdout, stderr). After
	deadline the process is killed and waited for at most oprire_s; if it still doesn't exit it remains in
	_grabRemaining. All capture paths use the same guard, including the beta tester report."""
	rez = _cadruPC(comanda, termen_s) if _pePC() else None
	if rez is not None:
		return rez
	if grabRamasInViata():
		_jurnal("grab: cel de dinainte, oprit dupa termen, n-a iesit inca")
		return "ramas", None, b"", b""
	try:
		p = subprocess.Popen(comanda, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
	except (OSError, ValueError) as e:
		_jurnal("grab: %s" % e)
		return "lipsa", None, b"", b""
	try:
		iesire, erori = p.communicate(timeout=termen_s)
		return "ok", p.returncode, iesire or b"", erori or b""
	except subprocess.TimeoutExpired:
		_jurnal("grab nu a terminat in %d s" % termen_s)
		try:
			p.kill()
		except OSError:
			pass
		try:
			p.communicate(timeout=oprire_s)
		except subprocess.TimeoutExpired:
			with _lacatGrab:
				_grabRamase.append(p)
			for flux in (p.stdout, p.stderr):
				try:
					flux.close()
				except Exception:
					pass
		return "termen", None, b"", b""


def _fa(cu_imagine=None, loc=None, paza=None, origine=None):
	"""fa(), plus if stick is removable (for message after capture) -> (success, cale_sau_mesaj, location, removable)."""
	origine = _origineCaptura() if origine is None else origine
	cs = paza if paza is not None else _paza()
	lista_locuri = locuri()
	l = _loc(loc, lista_locuri) if loc else locImplicit(lista_locuri)
	cheie = l["cheie"] if l else (loc or MEMORIE)
	amovibil = bool(l and l.get("amovibil"))
	if l is None or not l["disponibil"]:
		return False, _t("Stick-ul nu mai e conectat."), cheie, amovibil
	if inStandby():
		return False, _t("Receptorul e în standby: captura nu se face."), cheie, amovibil
	if _origineCaptura() != origine:
		return False, _t("Captura nu s-a putut face."), cheie, amovibil
	if cu_imagine is None:
		cu_imagine = imagineaCanalului()
	if cu_imagine:
		if cs is not None:
			try:
				cs.incepeVideo()
			except Exception:
				pass
	cod, date = _ruleaza(_comandaGrab(cu_imagine))
	if _origineCaptura() != origine:
		return False, _t("Captura nu s-a putut face."), cheie, amovibil
	fel = felPoza(date)
	if cod != 0 or not fel or len(date) < CAPTURA_MINIMA:
		_jurnal("grab: cod %s, %d octeti" % (cod, len(date or b"")))
		return False, _t("Captura nu s-a putut face."), cheie, amovibil
	ok, rez = _salveaza(date, fel, l)
	return ok, rez, cheie, amovibil


def fa(cu_imagine=None, loc=None):
	"""Current capture -> (success, cale_sau_mesaj, location). cu_imagine: True with channel image, False only menus,
	None after guard (imagineaCanalului, read here). location: "stick", "memory" or None (stick when it is). Waits
	for grab (at most TIMP_GRAB_S): called on a thread (or faPeFir)."""
	return _fa(cu_imagine, loc)[:3]


def felPoza(octeti):
	""""jpg", "png" or "" based on the first bytes."""
	if octeti[:3] == _JPEG:
		return "jpg"
	if octeti[:8] == _PNG:
		return "png"
	return ""


def adauga(octeti, loc=None):
	"""A picture uploaded from web put between captures -> (success, nume_sau_mesaj). Only JPEG or PNG (by first bytes),
	at most ADAUGA_MAX."""
	if not isinstance(octeti, (bytes, bytearray)) or not octeti:
		return False, _t("Poza trebuie să fie JPG sau PNG.")
	fel = felPoza(octeti)
	if not fel:
		return False, _t("Poza trebuie să fie JPG sau PNG.")
	if len(octeti) > ADAUGA_MAX:
		return False, _t("Poza e prea mare: cel mult %d MB.") % int(round(ADAUGA_MAX / 1000000.0))
	lista_locuri = locuri()
	l = _loc(loc, lista_locuri) if loc else locImplicit(lista_locuri)
	if l is None or not l["disponibil"]:
		return False, _t("Stick-ul nu mai e conectat.")
	ok, rez = _salveaza(bytes(octeti), fel, l)
	return (True, os.path.basename(rez)) if ok else (False, rez)


# ------------------------------------------------------------------ capture on a thread

class LucrareCaptura(threading.Thread):
	"""do() on a thread: .done, .success, .path (or ""), .message (human text on failure), .location, .removable."""

	def __init__(self, cu_imagine, loc=None):
		threading.Thread.__init__(self, name="hds-captura")
		self.daemon = True
		self.cu_imagine = cu_imagine
		self.origine = _origineCaptura()
		# decoder guard, taken on enigma2 thread (captura_sigura)
		self.paza = _paza()
		self.loc_cerut = loc
		self.gata = False
		self.reusit = False
		self.cale = ""
		self.mesaj = ""
		self.loc = loc or ""
		self.amovibil = True

	def run(self):
		try:
			ok, rez, self.loc, self.amovibil = _fa(self.cu_imagine, self.loc_cerut, self.paza, self.origine)
			self.reusit = ok
			if ok:
				self.cale = rez
			else:
				self.mesaj = rez
		except Exception as e:
			_jurnal("captura: %s" % e)
			self.mesaj = _t("Captura nu s-a putut face.")
		self.gata = True


class _CapturaCazuta(object):
	"""A capture that could not even start: finished, failed."""

	def __init__(self, loc):
		self.gata, self.reusit, self.cale, self.loc, self.amovibil = True, False, "", loc or "", True
		self.mesaj = _t("Captura nu s-a putut face.")

	def is_alive(self):
		return False


class LucrarePregatita(object):
	"""Capture started on enigma2 thread (decoder guard is read there), then grab on a thread. Same fields as LucrareCaptura
	(taken from its thread, once started); join() waits for the thread."""

	def __init__(self, cu_imagine=None, loc=None):
		self.cu_imagine = cu_imagine
		self.loc_cerut = loc
		self.fir = None

	def porneste(self):
		"""On the enigma2 thread: image guard is read now, then grab on a thread."""
		try:
			cu_imagine = imagineaCanalului() if self.cu_imagine is None else self.cu_imagine
			fir = LucrareCaptura(cu_imagine, self.loc_cerut)
			fir.start()
		except Exception as e:
			_jurnal("captura: %s" % e)
			fir = _CapturaCazuta(self.loc_cerut)
		self.fir = fir

	def _camp(self, nume, implicit):
		return getattr(self.fir, nume) if self.fir is not None else implicit

	gata = property(lambda self: self._camp("gata", False))
	reusit = property(lambda self: self._camp("reusit", False))
	cale = property(lambda self: self._camp("cale", ""))
	mesaj = property(lambda self: self._camp("mesaj", ""))
	loc = property(lambda self: self._camp("loc", self.loc_cerut or ""))
	amovibil = property(lambda self: self._camp("amovibil", True))

	def join(self, timp=None):
		if self.fir is not None and self.fir.is_alive():
			self.fir.join(timp)


def faPeFir(cu_imagine=None, loc=None):
	"""Starts capture on a thread and returns it (LucrarePregatita). Image guard is read on enigma2 thread, on the spot."""
	l = LucrarePregatita(cu_imagine, loc)
	l.porneste()
	return l


def textSalvata(loc, amovibil=True):
	"""First line of the post-capture message."""
	if loc == MEMORIE:
		return _t("Captură salvată în memoria receptorului")
	return _t("Captură salvată pe stick") if amovibil else _t("Captură salvată pe disc")


# ------------------------------------------------------------------ capture key

PRIORITATE_TASTE = -0x7FFFFFFE
KEY_CONTEXT_MENU = 438
KEY_SYSRQ = 99
TASTE = (KEY_CONTEXT_MENU, KEY_SYSRQ)
FLAG_MAKE = 0
PAS_MS = 200
# after hiding the previous message, a moment for screen redraw before grab
ASTEPTARE_ASCUNDERE_MS = 150
MESAJ_S = 3

_stare = {"sesiune": None, "lucru": None, "ceas": None, "mesaj": None, "ceas_mesaj": None, "pornire": None}
# who wants to know about a new capture made with a key (gallery open): function(path), on the enigma2 thread
_ascultatori = []


def asculta(functie):
	if functie not in _ascultatori:
		_ascultatori.append(functie)


def nuMaiAsculta(functie):
	if functie in _ascultatori:
		_ascultatori.remove(functie)


def _ceas(functie):
	from enigma import eTimer
	t = eTimer()
	t.callback.append(functie)
	return t


def captureaza(sesiune=None):
	"""Capture requested by human (key or a colored key held down): on the enigma2 thread, without waiting. -> True
	when started."""
	sesiune = sesiune or _stare.get("sesiune")
	if sesiune is None or _stare.get("lucru") is not None or _stare.get("pornire") is not None:
		return False
	if inStandby():
		return False
	_stare["sesiune"] = sesiune
	ascuns = _ascundeMesajul()
	# CPT1 (AS125): the center-screen announcement (Screens/HdsAnuntRetea, e.g., missing module) enters the capture, even if
	# the capture key just hid it; the capture is done precisely so the human knows what was written there. Hides it
	# after capture (_announcementAfterCapture); grab waits for redraw, like the message above
	if _anuntPentruCaptura():
		ascuns = True
	# reader label (Shows hops and reader, Components/HdsEcm) does not enter the capture: screens remove it immediately,
	# and grab waits for redraw like the message
	try:
		from Components import HdsEcm
		ascuns = HdsEcm.ascundeCititorul() or ascuns
	except Exception as e:
		_jurnal("eticheta cititorului: %s" % e)
	try:
		if ascuns:
			t = _stare.get("pornire") or _ceas(_pornesteLucrul)
			_stare["pornire"] = t
			t.start(ASTEPTARE_ASCUNDERE_MS, True)
		else:
			_pornesteLucrul()
	except Exception as e:
		_jurnal("pornirea capturii: %s" % e)
		_stare["pornire"] = None
		_anuntDupaCaptura()
		return False
	return True


def _modulAnunt():
	"""Screens.HdsAnuntRetea only if already loaded (without it there is no announcement; nothing read from disk here)."""
	import sys
	return sys.modules.get("Screens.HdsAnuntRetea")


def _anuntPentruCaptura():
	"""On-screen announcement held (or shown again) for capture -> True when it enters it."""
	try:
		A = _modulAnunt()
		return bool(A is not None and A.tinePentruCaptura())
	except Exception as e:
		_jurnal("anuntul pentru captura: %s" % e)
		return False


def _anuntDupaCaptura():
	try:
		A = _modulAnunt()
		if A is not None:
			A.dupaCaptura()
	except Exception as e:
		_jurnal("anuntul dupa captura: %s" % e)


def _pornesteLucrul():
	_stare["pornire"] = None
	try:
		_stare["lucru"] = faPeFir()
		c = _stare.get("ceas") or _ceas(_asteapta)
		_stare["ceas"] = c
		c.start(PAS_MS, False)
	except Exception as e:
		_jurnal("captura: %s" % e)
		_stare["lucru"] = None
		_anuntDupaCaptura()


def _asteapta():
	lucru = _stare.get("lucru")
	if lucru is None:
		_stare["ceas"].stop()
		return
	if not lucru.gata:
		return
	_stare["ceas"].stop()
	_stare["lucru"] = None
	_anuntDupaCaptura()
	if lucru.reusit:
		titlu = textSalvata(lucru.loc, lucru.amovibil)
		detaliu = os.path.basename(lucru.cale)
		if lucru.loc == STICK:
			detaliu = "%s · %s" % (NUME_DOSAR, detaliu)
		_arataMesajul(titlu, detaliu)
		for f in list(_ascultatori):
			try:
				f(lucru.cale)
			except Exception as e:
				_jurnal("dupa captura: %s" % e)
	else:
		_arataMesajul(lucru.mesaj or _t("Captura nu s-a putut face."), "")


def _arataMesajul(titlu, detaliu):
	sesiune = _stare.get("sesiune")
	try:
		m = _stare.get("mesaj")
		if m is None:
			from Screens.HdsForumReceptor import HdsCapturaSalvata
			m = sesiune.instantiateDialog(HdsCapturaSalvata)
			_stare["mesaj"] = m
		m.arata(titlu, detaliu)
		m.show()
		c = _stare.get("ceas_mesaj") or _ceas(_ascundeMesajul)
		_stare["ceas_mesaj"] = c
		c.start(MESAJ_S * 1000, True)
	except Exception as e:
		_jurnal("mesajul capturii: %s" % e)


def _ascundeMesajul():
	"""Hide post-capture message -> True if it was on screen."""
	m = _stare.get("mesaj")
	c = _stare.get("ceas_mesaj")
	if c is not None:
		c.stop()
	if m is None:
		return False
	try:
		vizibil = bool(m.shown)
		m.hide()
		return vizibil
	except Exception:
		return False


class _Tasta(object):
	"""Global capture key binding: press triggers capture; release and repeated key press no longer go to
	underlying screens."""

	def __init__(self, sesiune, taste=None):
		self.sesiune = sesiune
		self.taste = TASTE if taste is None else taste
		self.prinsa = False

	def __call__(self, cod, steag):
		if cod not in self.taste:
			return 0
		if steag != FLAG_MAKE:
			return 1 if self.prinsa else 0
		self.prinsa = False
		try:
			if inStandby():
				return 0
			captureaza(self.sesiune)
			self.prinsa = True
			return 1
		except Exception as e:
			_jurnal("tasta de captura: %s" % e)
			return 0


_legata = [None]


def porneste(sesiune):
	"""Bind capture keys once, from mytest.py; board profile is read only here."""
	if _legata[0] is not None:
		return
	from enigma import eActionMap
	taste = TASTE
	try:
		from Components import HdsPlatforma
		if (HdsPlatforma.masinaDinReguli() or HdsPlatforma.tipPlaca()) == "ustym4kpro":
			taste += (59, 60)  # KEY_F1 / KEY_F2 from remote control; USB keyboard is already translated by rcmapper.
	except ImportError:
		pass
	t = _Tasta(sesiune, taste=taste)
	eActionMap.getInstance().bindAction("", PRIORITATE_TASTE, t)
	_legata[0] = t
	_stare["sesiune"] = sesiune
