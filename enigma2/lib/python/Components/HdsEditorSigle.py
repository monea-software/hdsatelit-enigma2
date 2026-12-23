# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEditorSigle.py: channel logos (picons) in the channel editor: logo set on a channel (a chosen PNG file or
# another channel's logo), logo removed, logos renamed by reference or by name, and logos that no longer belong to
# any channel in the list.
#
# HOW IT SEARCHES FOR THE IMAGE (Tools/PiconResolver.py, cauta_sigla): first by reference. The filename is made from
# the first ten fields of the reference joined with "_" (<name>.png); if missing, with the service type 1 (HD channels 0x19 often
# have the logo under 1_0_1_...), and for streams also with the DVB
# part. It also tries the namespace without subnet. Folders are the common
# ones from Tools/PiconResolver.py, from all mounted disks. The list is rebuilt at hotplug,
# when opening the channel list, or after one minute. For each name, it tries
# all folders. The reference comes from toString (type and flags in
# decimal, other fields in uppercase hex, without leading zeros), so the names here are made the same way, regardless of how the
# received reference is written. picon_default*.png from the same folders is the missing logo: it is never touched.
#
# BY NAME it searches only if all reference variants are missing: NFKD, ASCII, "&" -> "and", "+" -> "plus", "*"
# -> "star", lowercase and only a-z0-9; then without HD/FHD/UHD/SD/4K. Upon
# renaming, the ASCII form is written when it exists, then the UTF-8
# form. Logos with any of these names of a channel
# in the list are not considered unused.
#
# WRITING: <path>.new, fsync, os.replace (a half-written logo is never seen). The replaced or removed logo remains
# once next to it as <name>.png.old (the first one; it is not overwritten). A symbolic link (logo packages link many
# references to a single file) is replaced as a link: the common file remains untouched. A reference without DVB
# numbers (SID, TSID, ONID and namespace 0, for example a stream without them) gives the same name for all channels
# of its kind: no logo is set or removed on it.
#
# AFTER A CHANGE: uita_memoria() (called by every function that changes something on disk) clears the logos cached by the
# /channels page and the web editor (canale_web._MEMORY: found list, its time, read bytes) and the list of folders from
# Tools/PiconResolver.py (kept for one minute), so the new logo is seen at the next request.
#
# Functions work on disk (a stick or a sleeping disk responds in a few seconds): they are called from a worker thread,
# not from the enigma2 thread. Nothing from enigma2 on load. Tests on PC use FOLDERS (temporary folders).

import os
import re
import struct
import sys
import threading
import time
import unicodedata
import zlib

try:
	from Components import HdsEditorCanale as _E
except ImportError:  # on PC, in tests
	try:
		import HdsEditorCanale as _E
	except Exception:
		_E = None

# logo folders in search order; None = image defaults (Tools/PiconResolver.dosare_sigle)
DOSARE = None
DOSAR = "picon"
# like PiconResolver.CAI_SIGLE, when the common module cannot be loaded (${datadir} = /usr/share)
CAI_IMAGINE = ("/usr/share/enigma2/%s/", "/media/hdd/%s/", "/media/usb/%s/", "/media/mmc/%s/", "/media/cf/%s/", "/%s/")
# disk roots, when Tools/PiconResolver.py cannot be loaded; they can be replaced in tests
RADACINI_MEDIA = ("/media", "/run/media")
# like PiconResolver.TIPURI_FLUX: reference types of streams that also carry the DVB part
TIPURI_FLUX = ("4097", "5001", "5002", "5003", "8193", "8739")

# size: same limit as reading logos in the web interface (canale_web.MAX_SIGLA, aplicatii_web.MAX_SIGLA) and importing
# them (HdsImportExtra.MAX_PICON_OCTETI): a larger logo would not be seen on the page
MAX_OCTETI = 256 * 1024
MAX_LATURA = 1000
REZERVA_INTERNA = 32 * 1024 * 1024   # space left free in internal memory (as HdsImportExtra.REZERVA_PICON)
REZERVA = 1024 * 1024                # on disk, stick, card
MAX_NUME = 100                       # letters in the name by name
MAX_NUME_OCTETI = 200                # and bytes (UTF-8): the filename has at most 255
MAX_LEGATURI = 16

REFERINTA = "referinta"
NUME = "nume"
VECHI = ".vechi"
NOU = ".nou"
SEMNATURA_PNG = b"\x89PNG\r\n\x1a\n"

_DOSAR_REF = 1     # eServiceReference.isDirectory
_MARCAJ = 64       # eServiceReference.isMarker
_ZEC = re.compile(r"^[0-9]{1,5}$")
_HEX = re.compile(r"^[0-9A-Fa-f]{0,8}$")
_INLOCUIRI = (("&", "and"), ("+", "plus"), ("*", "star"))
# web interface modules that remember logos (_MEMORY)
MODULE_WEB = ("Plugins.Extensions.HdsWebControl.canale_web",)
MODUL_PICON = "Tools.PiconResolver"

_ZAVOR = threading.RLock()
_MEMORIE_DOSARE = {}


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsEditorSigle] %s" % text)


# ---------------------------------------------------------------- erorile

if _E is not None and hasattr(_E, "Eroare"):
	_Baza = _E.Eroare
else:
	class _Baza(Exception):
		def __init__(self, mesaj):
			Exception.__init__(self, mesaj)
			self.text = mesaj

		def mesaj(self):
			return self.text


class Eroare(_Baza):
	"""A logo change that cannot be performed; message() is the text for the human (translated). Same
	base as Components/HdsEditorCanale.Error, so editor pages show it like other errors."""


def _eroare_disc(dosar):
	return Eroare(_t("Nu s-a putut lucra cu siglele din %s.") % dosar)


# ---------------------------------------------------------------- names

def _campuri(ref):
	"""The first ten fields of the reference as written by toString, or None: fewer than ten fields, a field that is
	not a number, type 0, a folder, or a marker."""
	if isinstance(ref, bytes):
		ref = ref.decode("utf-8", "replace")
	if not isinstance(ref, str):
		return None
	parti = ref.split(":")
	if len(parti) < 10:
		return None
	p = parti[:10]
	if not _ZEC.match(p[0]) or not _ZEC.match(p[1]) or not all(_HEX.match(x) for x in p[2:]):
		return None
	tip, steaguri = int(p[0]), int(p[1])
	if tip == 0 or steaguri & (_DOSAR_REF | _MARCAJ):
		return None
	return [str(tip), str(steaguri)] + ["%X" % int(x or "0", 16) for x in p[2:]]


def _fara_dvb(campuri):
	"""SID, TSID, ONID and namespace 0: same logo name for all references of this kind."""
	return all(x == "0" for x in campuri[3:7])


def nume_incercate(ref):
	"""Filename (without .png) that the image tries for the reference, in order (Picon.nume_sigle): exact, with
	service type 1, for streams with reference type 1. Empty list for what is not a channel."""
	baza = _campuri(ref)
	if baza is None:
		return []
	p = _picon()
	if callable(getattr(p, "nume_sigle", None)):
		# Keep the relay URL for lookup, but use canonical outer fields for writes.
		if isinstance(ref, bytes):
			ref = ref.decode("utf-8", "replace")
		cale = ref.split(":", 11)
		return p.nume_sigle(":".join(baza) + ":" + (cale[10] if len(cale) > 10 else ""))
	nume = []

	def adauga(c):
		n = "_".join(c)
		if n not in nume:
			nume.append(n)
	adauga(baza)
	if baza[2] not in ("1", "0"):
		c = list(baza)
		c[2] = "1"
		adauga(c)
	# same order as Tools.PiconResolver.nume_sigle: the other two IPTV players before the DVB name
	if baza[0] in ("4097", "5001", "5002"):
		for tip in ("4097", "5001", "5002"):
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
	for n in list(nume):
		c = n.split("_")
		namespace = int(c[6], 16)
		if namespace & 0xffff:
			c[6] = "%X" % (namespace & 0xffff0000)
			adauga(c)
	return nume


def nume_dupa_referinta(ref):
	"""The filename (without .png) by reference, the first one the image searches for; "" for what is not a channel."""
	n = nume_incercate(ref)
	return n[0] if n else ""


def nume_dupa_nume(nume, utf8=True):
	"""The filename (without .png) by channel name: lowercase letters and digits, "&" -> "and", "+" -> "plus",
	"*" -> "star", the rest removed. utf8=False: ASCII form (diacritics removed; "" if the name has letters without
	ASCII form). "" for a name without letters and digits. Form used for writing and renaming (see header)."""
	if isinstance(nume, bytes):
		nume = nume.decode("utf-8", "replace")
	if not nume or not isinstance(nume, str):
		return ""
	text = unicodedata.normalize("NFC" if utf8 else "NFKD", nume).lower()
	for a, b in _INLOCUIRI:
		text = text.replace(a, b)
	litere = []
	for ch in text:
		if utf8:
			if ch.isalnum():
				litere.append(ch)
		elif not unicodedata.combining(ch) and ch.isalnum():
			if ord(ch) >= 128:
				return ""
			litere.append(ch)
	rez = "".join(litere)[:MAX_NUME]
	while len(rez.encode("utf-8")) > MAX_NUME_OCTETI:
		rez = rez[:-1]
	return rez


def _nume_posibile(nume):
	rez = []
	for n in (nume_dupa_nume(nume, False), nume_dupa_nume(nume, True)):
		if n and n not in rez:
			rez.append(n)
	return rez


def _picon():
	"""Image module, loaded only when needed; on PC, enigma2 may be missing."""
	try:
		return __import__(MODUL_PICON, fromlist=["dosare_sigle"])
	except Exception:
		return None


def _nume_cautate(nume):
	"""Common read names; do not change the names used for writing."""
	p = _picon()
	try:
		return p.nume_cautate_canal(nume)
	except Exception:
		n = unicodedata.normalize("NFKD", str(nume or "")).encode("ascii", "ignore").decode("ascii")
		for a, b in _INLOCUIRI:
			n = n.replace(a, b)
		n = re.sub("[^a-z0-9]", "", n.lower())
	rez = [n] if n else []
	for coada in ("fhd", "uhd", "hd", "sd", "4k"):
		if n.endswith(coada) and len(n) > len(coada):
			rez.append(n[:-len(coada)])
			break
	return rez


def _nume_canal(ref):
	"""Service name, without enigma2 at load; for a stream, it can also be found by URL."""
	p = _picon()
	try:
		return p.nume_canal(ref)
	except Exception:
		pass
	try:
		from enigma import eServiceCenter, eServiceReference
		r = eServiceReference(ref)
		info = eServiceCenter.getInstance().info(r)
		nume = info.getName(r) if info is not None else ""
		if nume:
			return nume
	except Exception:
		pass
	parti = str(ref or "").split(":", 11)
	if len(parti) > 11 and parti[0] in TIPURI_FLUX:
		from urllib.parse import unquote
		return unquote(parti[11])
	return ""


def _nume_de_scris(ref):
	"""The exact name for an assigned or removed logo; Error for what is not a channel or for a reference without DVB."""
	c = _campuri(ref)
	if c is None:
		raise Eroare(_t("Rândul ales nu e un canal, deci nu poate avea siglă."))
	if _fara_dvb(c):
		raise Eroare(_t("Referința canalului nu are numerele DVB: sigla s-ar vedea la mai multe canale."))
	return nume_incercate(ref)[0]


# ---------------------------------------------------------------- folders

def dosare():
	"""All logo folders (even those that do not exist), in the order of image search, each with a slash at the end."""
	if DOSARE is not None:
		return [os.path.join(d, "") for d in DOSARE]
	p = _picon()
	cai = getattr(p, "CAI_SIGLE", None) or CAI_IMAGINE
	rez = [os.path.join(c % DOSAR, "") for c in cai]
	vazute = set(_cheie(d) for d in rez)
	for d in _dosare_cautarii(p, cai):
		k = _cheie(d)
		if k not in vazute:
			vazute.add(k)
			rez.append(d)
	return rez


def _cheie(cale):
	return os.path.normcase(os.path.realpath(cale))


def _cheie_fisier(cale):
	"""The file (or link) from its true folder, without following the link itself."""
	cale = os.path.normpath(cale)
	return os.path.normcase(os.path.join(os.path.realpath(os.path.dirname(cale)), os.path.basename(cale)))


def _dosare_rezerva(cai):
	"""Same discovery as in Picon, when the image module is not available."""
	acum = time.time()
	cheie = (DOSAR, tuple(cai), tuple(RADACINI_MEDIA))
	mem = _MEMORIE_DOSARE.get(cheie)
	if mem is not None and 0 <= acum - mem[0] < 60:
		return list(mem[1])
	fixe = [c % DOSAR for c in cai]
	adaugate = []
	for radacina in RADACINI_MEDIA:
		try:
			intrari = os.listdir(radacina)
		except OSError:
			continue
		adaugate.extend(os.path.join(radacina, intrare, DOSAR, "") for intrare in intrari)
	rez, vazute = [], set()
	for d in fixe + sorted(adaugate):
		if os.path.isdir(d):
			k = _cheie(d)
			if k not in vazute:
				vazute.add(k)
				rez.append(os.path.join(d, ""))
	_MEMORIE_DOSARE[cheie] = (acum, rez)
	return list(rez)


def _dosare_cautarii(p, cai):
	try:
		return [os.path.join(d, "") for d in p.dosare_sigle(DOSAR)]
	except Exception:
		return _dosare_rezerva(cai)


def dosare_existente():
	"""Logo folders that exist now, in image order; a folder that is a link to another in the list appears
	only once."""
	if DOSARE is None:
		p = _picon()
		return _dosare_cautarii(p, getattr(p, "CAI_SIGLE", None) or CAI_IMAGINE)
	rez, vazute = [], set()
	for d in dosare():
		if os.path.isdir(d):
			k = _cheie(d)
			if k not in vazute:
				vazute.add(k)
				rez.append(d)
	return rez


def dosar_de_scris():
	"""The first logo folder that exists and is writable, in image order; if the internal memory folder (the first one) does
	not exist, it is created. Error when none exist."""
	toate = dosare()
	for d in toate:
		if os.path.isdir(d) and os.access(d, os.W_OK):
			return d
	if toate and not os.path.lexists(toate[0]):
		try:
			os.makedirs(toate[0], 0o755)
			return toate[0]
		except OSError as e:
			_jurnal("dosarul %s: %s" % (toate[0], e))
	raise Eroare(_t("Nu e niciun dosar de sigle în care să se poată scrie."))


def _gaseste(cai, nume, exista=os.path.lexists):
	for n in nume:
		for d in cai:
			p = os.path.join(d, n + ".png")
			if exista(p) and not os.path.isdir(p):
				return p
	return None


def sigla(ref, nume=""):
	"""Local PNG logo of the channel, or None: first all references, then the normalized name without final hd.
	Without `nume`, the service name is found as in Picon, only if a logo was not found by reference."""
	cai = dosare_existente()
	cale = _gaseste(cai, nume_incercate(ref), os.path.isfile)
	if cale is None:
		cale = _gaseste(cai, _nume_cautate(nume or _nume_canal(ref)), os.path.isfile)
	return cale


# ---------------------------------------------------------------- PNG

def _antet_png(octeti):
	"""(width, height) from PNG chunks: IHDR first (13 bytes), each chunk with good CRC, at least one IDAT, IEND at the end.
	None if the format is not that of a complete PNG."""
	n = len(octeti)
	poz = len(SEMNATURA_PNG)
	latime = inaltime = None
	idat = False
	while poz + 12 <= n:
		lung = struct.unpack(">I", octeti[poz:poz + 4])[0]
		fel = octeti[poz + 4:poz + 8]
		sf = poz + 12 + lung
		if sf > n:
			return None
		date = octeti[poz + 8:poz + 8 + lung]
		crc = struct.unpack(">I", octeti[sf - 4:sf])[0]
		if zlib.crc32(date, zlib.crc32(fel)) & 0xFFFFFFFF != crc:
			return None
		if latime is None:
			if fel != b"IHDR" or lung != 13:
				return None
			latime, inaltime, adancime, culoare = struct.unpack(">IIBB", date[:10])
			if adancime not in (1, 2, 4, 8, 16) or culoare not in (0, 2, 3, 4, 6) or not latime or not inaltime:
				return None
		elif fel == b"IDAT":
			idat = True
		elif fel == b"IEND":
			return (latime, inaltime) if idat else None
		poz = sf
	return None


def verifica_png(octeti):
	"""(width, height) for a good logo; Error with text for the user: not a PNG or broken, over MAX_OCTETI,
	has a side over MAX_LATURA pixels."""
	if isinstance(octeti, (bytearray, memoryview)):
		octeti = bytes(octeti)
	if not isinstance(octeti, bytes) or not octeti.startswith(SEMNATURA_PNG):
		raise Eroare(_t("Fișierul nu e o imagine PNG bună. Alege o siglă în format PNG."))
	if len(octeti) > MAX_OCTETI:
		raise Eroare(_t("Fișierul are %d KB. O siglă poate avea cel mult %d KB.")
			% ((len(octeti) + 1023) // 1024, MAX_OCTETI // 1024))
	antet = _antet_png(octeti)
	if antet is None:
		raise Eroare(_t("Fișierul nu e o imagine PNG bună. Alege o siglă în format PNG."))
	latime, inaltime = antet
	if latime > MAX_LATURA or inaltime > MAX_LATURA:
		raise Eroare(_t("Imaginea are %d x %d pixeli. O siglă poate avea cel mult %d x %d pixeli.")
			% (latime, inaltime, MAX_LATURA, MAX_LATURA))
	return latime, inaltime


# ---------------------------------------------------------------- writing

def _scrie_sigur(cale, date):
	nou = cale + NOU
	try:
		with open(nou, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale)
	except Exception:
		try:
			os.remove(nou)
		except OSError:
			pass
		raise


def _loc_liber(dosar):
	try:
		st = os.statvfs(dosar)
		return st.f_bavail * st.f_frsize
	except (OSError, AttributeError):
		return None


def _verifica_locul(dosar, marime):
	toate = dosare()
	interna = bool(toate) and _cheie(dosar) == _cheie(toate[0])
	liber = _loc_liber(dosar)
	if liber is not None and liber < marime + (REZERVA_INTERNA if interna else REZERVA):
		raise Eroare(_t("Nu e destul loc liber pentru siglă în %s.") % dosar)


def _pastreaza_vechi(cale):
	"""Logo from `cale` remains next to it as <path>.old, only if there isn't one already (the first is kept)."""
	vechi = cale + VECHI
	if os.path.lexists(vechi):
		return
	if os.path.islink(cale):
		try:
			os.symlink(os.readlink(cale), vechi)
			return
		except (OSError, AttributeError, NotImplementedError):
			pass
	else:
		try:
			os.link(cale, vechi)
			return
		except (OSError, AttributeError, NotImplementedError):
			pass
	with open(cale, "rb") as f:
		date = f.read()
	_scrie_sigur(vechi, date)


def _tinta(nume):
	"""Where `nume` logo is written: over the existing one if its folder is writable, otherwise in dosar_de_scris().
	Error if a logo with the same name from a non-writable folder would be found by the image before the new one."""
	cai = dosare_existente()
	existenta = None
	for i, d in enumerate(cai):
		p = os.path.join(d, nume + ".png")
		if os.path.lexists(p) and not os.path.isdir(p):
			existenta = (i, d, p)
			break
	if existenta is not None and os.access(existenta[1], os.W_OK):
		return existenta[2]
	d = dosar_de_scris()
	if existenta is not None:
		chei = [_cheie(x) for x in cai]
		k = _cheie(d)
		if k in chei and chei.index(k) > existenta[0]:
			raise Eroare(_t("Canalul are deja o siglă într-un dosar în care nu se poate scrie: %s") % existenta[1])
	return os.path.join(d, nume + ".png")


def pune(ref, octeti_png, nume=""):
	"""`octeti_png` logo (PNG) on `ref` channel, under the name after reference. Previous logo with the same name
	remains as .old (only once). `nume`: channel name; does not change writing by reference. ->
	written path. Error with text for the user."""
	n = _nume_de_scris(ref)
	if isinstance(octeti_png, (bytearray, memoryview)):
		octeti_png = bytes(octeti_png)
	verifica_png(octeti_png)
	with _ZAVOR:
		tinta = _tinta(n)
		dosar = os.path.dirname(tinta)
		_verifica_locul(dosar, len(octeti_png))
		try:
			if os.path.lexists(tinta):
				_pastreaza_vechi(tinta)
			_scrie_sigur(tinta, octeti_png)
		except OSError as e:
			_jurnal("scrierea %s: %s" % (tinta, e))
			raise _eroare_disc(dosar)
	uita_memoria()
	return tinta


def copiaza(ref_din, ref_la, nume_la="", nume_din=""):
	"""Logo that the image shows for `ref_din` (with `nume_din`, and the one after its name) also put on `ref_la`, as
	it does put(). -> `ref_la` logo path."""
	n_la = _nume_de_scris(ref_la)
	sursa = sigla(ref_din, nume_din)
	if sursa is None:
		raise Eroare(_t("Canalul de la care copiezi nu are siglă."))
	if os.path.basename(sursa) == n_la + ".png":
		return sursa
	try:
		with open(sursa, "rb") as f:
			date = f.read(MAX_OCTETI + 1)
	except OSError as e:
		_jurnal("citirea %s: %s" % (sursa, e))
		raise _eroare_disc(os.path.dirname(sursa))
	return pune(ref_la, date, nume_la)


def sterge(ref):
	"""Removes the logo by reference of the channel from all folders (remains .old, if there isn't one already). A common logo found through
	the name with type 1 (see header) remains: it also belongs to other channels. -> how many were removed."""
	n = _nume_de_scris(ref)
	scoase, eroare = 0, None
	with _ZAVOR:
		for d in dosare_existente():
			p = os.path.join(d, n + ".png")
			if not os.path.lexists(p) or os.path.isdir(p):
				continue
			try:
				if os.path.lexists(p + VECHI):
					os.remove(p)
				else:
					os.rename(p, p + VECHI)
				scoase += 1
			except OSError as e:
				_jurnal("scoaterea %s: %s" % (p, e))
				eroare = eroare or d
	if scoase:
		uita_memoria()
	if eroare is not None:
		raise _eroare_disc(eroare)
	return scoase


# ---------------------------------------------------------------- unused logos

def _baza_buna(nume):
	return (nume.endswith(".png") and len(nume) > 4 and not nume.startswith(".")
		and not nume.lower().startswith("picon_default") and "/" not in nume and "\\" not in nume
		and "\x00" not in nume)


def _lant(cale):
	"""Keys of the files the `cale` link leads to (and of the links along the way)."""
	rez = set()
	cur = cale
	for _i in range(MAX_LEGATURI):
		try:
			urm = os.readlink(cur)
		except (OSError, AttributeError, NotImplementedError):
			break
		if urm.startswith("\\\\?\\"):  # tests on Windows: long paths
			urm = urm[4:]
		cur = os.path.join(os.path.dirname(cur), urm)
		rez.add(_cheie_fisier(cur))
		if not os.path.islink(cur):
			break
	return rez


def nefolosite(refs_existente, nume_existente=()):
	"""Logos (.png) from logo folders that do not belong to any service in the list: neither by reference (all
	names the image tries, so also the 1_0_1_... logo of an HD channel; uppercase or lowercase), nor by name
	(reading form, including without final hd, or UTF-8 and ASCII writing forms). picon_default*.png and files
	to which a used logo link leads also remain. -> [path], in the
	order of folders and names."""
	folosite = set()
	for r in refs_existente or ():
		for n in nume_incercate(r):
			folosite.add(n.lower())
	for nm in nume_existente or ():
		folosite.update(_nume_posibile(nm))
		folosite.update(_nume_cautate(nm))
	tinte = set()
	candidati = []
	for d in dosare_existente():
		try:
			with os.scandir(d) as it:
				intrari = sorted(it, key=lambda e: e.name)
		except OSError as e:
			_jurnal("dosarul %s: %s" % (d, e))
			continue
		real = os.path.realpath(d)
		for e in intrari:
			if not _baza_buna(e.name):
				continue
			try:
				if e.is_dir():
					continue
				leg = e.is_symlink()
			except OSError:
				continue
			if e.name[:-4].lower() in folosite:
				if leg:
					tinte.update(_lant(e.path))
				continue
			candidati.append((os.path.join(d, e.name), os.path.normcase(os.path.join(real, e.name))))
	return [cale for cale, k in candidati if k not in tinte]


def _cale_sigla(cale, chei_dosare, bune):
	"""Path of a logo from the logo folders (file or .png link directly in the folder, no ".."), otherwise None. `bune`:
	folder -> is it a logo folder or not (a single search for the true path on the folder)."""
	if not isinstance(cale, str) or not cale or "\x00" in cale:
		return None
	if ".." in re.split(r"[\\/]", cale):
		return None
	if not _baza_buna(os.path.basename(cale)):
		return None
	dosar = os.path.dirname(cale)
	if dosar not in bune:
		bune[dosar] = _cheie(dosar) in chei_dosare
	if not bune[dosar]:
		return None
	if not os.path.lexists(cale) or os.path.isdir(cale):
		return None
	if not (os.path.islink(cale) or os.path.isfile(cale)):
		return None
	return cale


def sterge_nefolosite(cai):
	"""Delete `cai` logos (usually unused ones()): only .png files or links located directly in a logo folder;
	any other path is left alone. -> how many were deleted."""
	chei = set(_cheie(d) for d in dosare_existente())
	bune = {}
	sterse, eroare = 0, None
	with _ZAVOR:
		for cale in cai or ():
			c = _cale_sigla(cale, chei, bune)
			if c is None:
				_jurnal("cale lasata: %r" % (cale,))
				continue
			try:
				os.remove(c)
				sterse += 1
			except OSError as e:
				_jurnal("stergerea %s: %s" % (c, e))
				eroare = eroare or os.path.dirname(c)
	if sterse:
		uita_memoria()
	if eroare is not None:
		raise _eroare_disc(eroare)
	return sterse


# ---------------------------------------------------------------- renaming

def avertisment_nume():
	"""Text to show before renaming by name."""
	return _t("Siglele se caută și după numele canalului. "
		"Canalele cu același nume pot folosi aceeași siglă.")


def redenumeste(fel, perechi):
	"""REFERENCE type: logos by name take the name from the reference (the TV shows them); NAME type: vice versa. `perechi`:
	(ref, name) of the channels. Only where the target does not exist (in any logo folder); the logo remains in its folder. Multiple
	channels with the same name each receive a logo (copies; the last one receives the file itself). -> how many were
	processed."""
	if fel not in (REFERINTA, NUME):
		raise Eroare(_t("Redenumirea se face după referință sau după nume."))
	facute, eroare = 0, None
	with _ZAVOR:
		cai = dosare_existente()
		plan, tinte = [], set()
		for pereche in perechi or ():
			try:
				ref, nume = pereche
			except (TypeError, ValueError):
				continue
			c = _campuri(ref)
			if c is None:
				continue
			if fel == REFERINTA:
				if _fara_dvb(c):
					continue
				n = nume_incercate(ref)[0]
				if _gaseste(cai, [n]) is not None:
					continue
				sursa = _gaseste(cai, _nume_posibile(nume))
			else:
				posibile = _nume_posibile(nume)
				if not posibile or _gaseste(cai, posibile) is not None:
					continue
				n = posibile[0]
				sursa = _gaseste(cai, nume_incercate(ref)[:1])
			if sursa is None:
				continue
			tinta = os.path.join(os.path.dirname(sursa), n + ".png")
			k = _cheie_fisier(tinta)
			if k in tinte:
				continue
			tinte.add(k)
			plan.append((sursa, tinta))
		ramase = {}
		for sursa, _tinta_ in plan:
			ks = _cheie_fisier(sursa)
			ramase[ks] = ramase.get(ks, 0) + 1
		for sursa, tinta in plan:
			ks = _cheie_fisier(sursa)
			ramase[ks] -= 1
			try:
				if os.path.lexists(tinta):
					continue
				if ramase[ks] == 0:
					os.rename(sursa, tinta)
				else:
					with open(sursa, "rb") as f:
						date = f.read()
					_scrie_sigur(tinta, date)
				facute += 1
			except OSError as e:
				_jurnal("redenumirea %s: %s" % (sursa, e))
				eroare = eroare or os.path.dirname(tinta)
	if facute:
		uita_memoria()
	if eroare is not None:
		raise _eroare_disc(eroare)
	return facute


# ---------------------------------------------------------------- memory of other modules

def uita_memoria():
	"""Forget logos remembered outside: list found by the /channels page (and the web editor, which uses it),
	bytes read, and folder lists from Tools/PiconResolver.py and the local reserve. Only modules already loaded."""
	_MEMORIE_DOSARE.clear()
	for nume in MODULE_WEB:
		try:
			m = sys.modules.get(nume)
			mem = getattr(m, "_MEMORIE", None) if m is not None else None
			if isinstance(mem, dict):
				# sigle_in_curs: a search started before the change no longer holds the place; the next request starts a new one,
				# which comes (on the same thread, in the queue) after it.
				mem.update({"sigle": None, "sigle_ora": 0.0, "sigle_octeti": {}, "sigle_in_curs": False})
		except Exception as e:
			_jurnal("memoria %s: %r" % (nume, e))
	try:
		p = sys.modules.get(MODUL_PICON)
		if p is not None:
			reset = getattr(p, "resetPiconPath", None)
			if reset is not None:
				reset()
			else:
				# Compatibility with small modules used by tests and extensions.
				getattr(p, "_dosare", {}).clear()
	except Exception as e:
		_jurnal("memoria dosarelor: %r" % (e,))
