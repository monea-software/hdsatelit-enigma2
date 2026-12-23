# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsBibliotecaLipsa.py: a third-party program (usually a manually installed access module, brought from a stick or from another image
# copy) that does not start because it lacks an old library that our feed has (OpenSSL 1.0, 1.1, 3, libcrypt.so.1, ARM
# loader /lib/ld-linux.so.3) receives the package alone, without asking (Eduard, 11.11.2026 21:55: "the human does nothing").
#
# What it does: reads the program's ELF header (interpreter PT_INTERP and libraries DT_NEEDED), searches for them in /lib and /usr/lib
# and, for missing ones that are in the library map (Components/HdsModuleLipsa.LIBRARIES), puts the package in its HdsModuleLipsa queue
# (same opkg work, same small message on screen, only from HD Satelit feeds). After installation, the module starts again by itself.
# When:
#   - an access module that failed to start (Components/HdsModuleAcces._dupa_operatie, reason nu_a_pornit): module screen, web page,
#     import from another image (HdsImportSurse chooses the module via the same Operation);
#   - at interface boot, for the chosen module of each type (verificaAlese, from HdsModuleLipsa.porneste): a chosen module
#     that crashes at receiver boot, before the user opens anything;
#   - 0.7.8: a plugin whose .so module does not start because it lacks a library (lipsaPlugin, from
#     HdsModuleLipsa.cereBibliotecilePluginului): all missing libraries of its modules, not just the first one reported by dlopen.
# A program for a different processor (different e_machine) requests nothing: no library would start it. Does not import enigma on
# load (PC tests); ROOT puts a folder in front of paths, only for tests. Does not throw.
#
# Foreign links: preinst of some third-party module packages (ncam, oscam) does, when it finds libssl3, `ln
# -s libssl.so.3 /usr/lib/libssl.so.1.0.0` and `ln -s /usr/lib/libssl.so.3 /lib/libssl.so.1.0.0` (same for .1.1 and libcrypto).
# The program loads via the link, but functions removed after OpenSSL 1.0 (EVP_MD_CTX_create) are not there. A link that belongs
# to no opkg package (not in /var/lib/opkg/info/*.list) and leads to a library with a different name and different SONAME is foreign.
# The library is missing when all its paths in /lib and /usr/lib are foreign links; our requested package deletes them (its
# preinst). AS571 (06.12.2026, Novaler 4K PRO f638dfdb, 0.8.0; same for Vu+ Duo 4K, forum 789 #6424): when the real file exists
# next to a foreign link, the loader does NOT always take it. The manufacturer's NovacamPro plugin puts real libssl.so.1.0.0
# and libcrypto.so.1.0.0 in /usr/lib (postinst, mv + ldconfig -X), but /etc/ld.so.cache did not have them (ldconfig -p: only
# 1.0.2, 3 and 4), so the loader searched in /lib first and took /lib/libssl.so.1.0.0 -> libssl.so.3 (LD_TRACE_LOADED_OBJECTS
# on ncam-emu, read on receiver); the novacampro module crashed. A foreign link in a folder searched BEFORE a real copy
# (legaturiUmbrite) is now deleted, then ldconfig (scoateUmbre): for a module that did not start (dupaCadereModul) and at
# interface startup for the chosen module, started or not (verificaAlese); the module starts again. The plugin's "Fix Me" button
# does the same, more broadly (all libssl/libcrypto links) and with receiver reboot. AS599
# (06.12.2026, Novaler Multibox 4K SE 6a56425d, 0.8.0): /usr/bin/novacampro (brought by Novacam Pro activation) is packed: the
# header read here has neither interpreter nor DT_NEEDED (citesteElf = (40, "", [])), and after unpacking the loader requests
# libcrypto.so.1.0.0 and took /lib/libcrypto.so.1.0.0 -> libcrypto.so.3 ("undefined symbol: EVP_CIPHER_block_size", code 127). To a
# program without interpreter and without libraries in the header (packed or static) umbrePentru takes all foreign links from
# the OpenSSL family (libssl.so.N, libcrypto.so.N) that shadow a real copy: a static program does not use them, and a link that
# shadows the real copy helps no program.
#
# Installing an .ipk from file (Extensions, on TV and in web, 0.7.8): third-party module packages are usually a single "all" .ipk
# with programs for all processors (ARM, MIPS, AARCH64, SH4 in separate folders), and some preinsts exit with 1 when they don't
# find OpenSSL 1.x on the receiver, before any program exists to be started. pentruIpk() reads from data.tar only the ELF programs
# of the receiver's processor (header first, without running anything) and says which libraries from the map are missing;
# pachetePentruIpk() keeps only those that opkg lists have from our feed. Components/HdsExtensiiLucru.Work puts them in a separate
# opkg run, before the file: in a single opkg command it runs the preinsts of all packages before unpacking anything, and
# a failed preinst stops everything (tested on Octagon 0.7.7, opkg 0.10.0, in both orders).
import io
import json
import os
import posixpath
import struct
import tarfile
import time
import tempfile
import threading
import zlib

RADACINA = ""
DOSARE = ("/lib", "/usr/lib")
OPKG_INFO = "/var/lib/opkg/info"
REPORNIRI = "/etc/enigma2/hds-biblioteci-reporniri.json"
_zavorUmbre = threading.Lock()
ELF_MAXIM = 64 * 1024 * 1024
ANTET_MAXIM = 1024 * 1024
NUME_MAXIM = 255
# limits of reading an .ipk (on the Extensions job thread); at any limit nothing is requested, the file installs as before
IPK_MAXIM = 64 * 1024 * 1024        # largest .ipk file read
DATE_MAXIM = 160 * 1024 * 1024      # how much is unpacked at most from data.tar
MEMBRI_MAXIM = 20000
PROGRAM_MAXIM = 32 * 1024 * 1024    # a larger program is not read into memory
TIMP_IPK_S = 20.0
_ERORI_IPK = (tarfile.TarError, OSError, IOError, EOFError, ValueError, zlib.error, struct.error, MemoryError)
try:
	import lzma
	_ERORI_IPK += (lzma.LZMAError,)
except ImportError:
	pass

# e_machine of the receiver processor, after os.uname().machine
_MASINI = {"arm": 40, "aarch64": 183, "mips": 8, "sh4": 42, "x86_64": 62, "i686": 3, "i386": 3}


def _jurnal(text):
	print("[HdsBibliotecaLipsa] %s" % text)


def _c(cale):
	return RADACINA + cale if RADACINA else cale


def masinaNoastra():
	"""e_machine expected on the receiver, or None when unknown"""
	try:
		m = os.uname()[4].lower()
	except (AttributeError, OSError):
		return None
	for prefix, cod in _MASINI.items():
		if m.startswith(prefix):
			return cod
	return None


def citesteElf(cale):
	"""(machine, interpreter, [DT_NEEDED libraries]) from a dynamic ELF, or None (not ELF, corrupted, cannot be read)."""
	r = _citesteElf(cale)
	return r[:3] if r else None


def _citesteElf(cale):
	"""(machine, interpreter, [DT_NEEDED libraries], SONAME or "") from a dynamic ELF, or None. `cale`: file path or an open
	file, with seek (a program read into memory from .ipk, pentruIpk)."""
	try:
		if isinstance(cale, str):
			cale = _c(cale)
			if not os.path.isfile(cale) or os.path.getsize(cale) > ELF_MAXIM:
				return None
			f = open(cale, "rb")
		else:
			f = cale
		with f:
			date = f.read(ANTET_MAXIM)
			if date[:4] != b"\x7fELF" or len(date) < 52:
				return None
			clasa, ordine = date[4], date[5]
			if clasa not in (1, 2) or ordine not in (1, 2):
				return None
			o = "<" if ordine == 1 else ">"
			if clasa == 1:
				machine, = struct.unpack_from(o + "H", date, 18)
				phoff, = struct.unpack_from(o + "I", date, 28)
				phentsize, phnum = struct.unpack_from(o + "HH", date, 42)
			else:
				if len(date) < 64:
					return None
				machine, = struct.unpack_from(o + "H", date, 18)
				phoff, = struct.unpack_from(o + "Q", date, 32)
				phentsize, phnum = struct.unpack_from(o + "HH", date, 54)
			if phnum > 128 or phentsize < (32 if clasa == 1 else 56):
				return None
			segmente = []
			for i in range(phnum):
				p = phoff + i * phentsize
				f.seek(p)
				h = f.read(phentsize)
				if len(h) < phentsize:
					return None
				if clasa == 1:
					tip, off, vaddr, _pa, filesz = struct.unpack_from(o + "IIIII", h, 0)
				else:
					tip, _fl, off, vaddr, _pa, filesz = struct.unpack_from(o + "IIQQQQ", h, 0)
				segmente.append((tip, off, vaddr, filesz))

			def citeste(off, n):
				f.seek(off)
				return f.read(n)

			interpretor = ""
			for tip, off, _v, filesz in segmente:
				if tip == 3 and 0 < filesz <= 4096:  # PT_INTERP
					interpretor = citeste(off, filesz).split(b"\0", 1)[0].decode("ascii", "replace")
			dinamic = [s for s in segmente if s[0] == 2]  # PT_DYNAMIC
			incarcate = [s for s in segmente if s[0] == 1]  # PT_LOAD
			biblioteci = []
			soname = ""
			if dinamic:
				_t, off, _v, filesz = dinamic[0]
				pas = 8 if clasa == 1 else 16
				brut = citeste(off, min(filesz, 64 * 1024))
				needed, strtab, so = [], None, None
				for j in range(0, len(brut) - pas + 1, pas):
					if clasa == 1:
						tag, val = struct.unpack_from(o + "iI", brut, j)
					else:
						tag, val = struct.unpack_from(o + "qQ", brut, j)
					if tag == 0:
						break
					if tag == 1:
						needed.append(val)
					elif tag == 5:
						strtab = val
					elif tag == 14:  # DT_SONAME
						so = val
				if strtab is not None:
					baza = None
					for _t2, off2, vaddr2, filesz2 in incarcate:
						if vaddr2 <= strtab < vaddr2 + filesz2:
							baza = off2 + (strtab - vaddr2)
							break
					if baza is not None:
						for n in needed[:64]:
							s = citeste(baza + n, NUME_MAXIM + 1).split(b"\0", 1)[0]
							if s:
								biblioteci.append(s.decode("ascii", "replace"))
						if so is not None:
							soname = citeste(baza + so, NUME_MAXIM + 1).split(b"\0", 1)[0].decode("ascii", "replace")
			return machine, interpretor, biblioteci, soname
	except (OSError, IOError, struct.error, ValueError) as e:
		_jurnal("%s: %r" % (cale, e))
		return None


def _exista(nume):
	"""`nume` library is found in /lib or /usr/lib: a file or a link that is not foreign (legaturiStraine)."""
	cai = [d + "/" + nume for d in DOSARE if os.path.exists(_c(d + "/" + nume))]
	if not cai:
		return False
	straine = legaturiStraine(nume)
	return any(c not in straine for c in cai)


def _tinta(cale):
	"""Path (without ROOT) of the file to which the `cale` link leads, followed step by step, or None (missing, loop)."""
	for _i in range(8):
		p = _c(cale)
		if not os.path.islink(p):
			return cale if os.path.exists(p) else None
		t = os.readlink(p).replace("\\", "/")
		cale = os.path.normpath(t if t.startswith("/") else os.path.dirname(cale) + "/" + t).replace("\\", "/")
		cale = "/" + cale.lstrip("/")
	return None


def _aleUnuiPachet(cai):
	"""From `cai` (without ROOT), those written in the list of an installed opkg package (/var/lib/opkg/info/*.list, path TAB mode rows)."""
	cai = set(cai)
	gasite = set()
	try:
		d = _c(OPKG_INFO)
		for n in os.listdir(d):
			if not n.endswith(".list"):
				continue
			try:
				with open(os.path.join(d, n), "rb") as f:
					for r in f:
						c = r.split(b"\t", 1)[0].strip().decode("utf-8", "replace")
						if c in cai:
							gasite.add(c)
			except (IOError, OSError):
				pass
			if gasite == cai:
				break
	except (IOError, OSError):
		pass
	return gasite


def legaturiStraine(nume):
	"""Links named `nume` in /lib and /usr/lib placed by others (not in any opkg package list) that lead to a library with another
	name and another SONAME (for example libssl.so.1.0.0 -> libssl.so.3) or nowhere: [paths without ROOT]."""
	candidati = []
	for d in DOSARE:
		cale = d + "/" + nume
		if not os.path.islink(_c(cale)):
			continue
		tinta = _tinta(cale)
		if tinta is not None:
			if os.path.basename(tinta) == nume:
				continue
			r = _citesteElf(tinta)
			if r and r[3] == nume:
				continue
		candidati.append(cale)
	if not candidati:
		return []
	ale = _aleUnuiPachet(candidati)
	return [c for c in candidati if c not in ale]


def legaturiUmbrite(nume):
	"""Foreign links of `nume` (legaturiStraine) found in a folder searched by the loader BEFORE a true copy of `nume`
	(file or link that is not foreign) from a folder searched later: [paths without ROOT]. AS571, above."""
	straine = legaturiStraine(nume)
	if not straine:
		return []
	rez = []
	for i, d in enumerate(DOSARE):
		cale = d + "/" + nume
		if cale not in straine:
			continue
		for d2 in DOSARE[i + 1:]:
			c2 = d2 + "/" + nume
			if c2 not in straine and os.path.exists(_c(c2)):
				rez.append(cale)
				break
	return rez


def umbrePentru(cai):
	"""Foreign links shadowing a true copy (legaturiUmbrite) of libraries required by `cai` programs (ELF headers only,
	nothing run): [paths without ROOT], no duplicates, in order of discovery. A packed program (AS599, above: header without
	interpreter and without DT_NEEDED) adds the shadowed links from the OpenSSL family (numeOpenssl)."""
	rez = []
	impachetat = False
	noi = masinaNoastra()
	coada, vazute = list(cai), set()
	while coada:
		cale = coada.pop(0)
		if cale in vazute:
			continue
		vazute.add(cale)
		elf = citesteElf(cale)
		if not elf or noi is None or elf[0] != noi:
			continue
		if not elf[1] and not elf[2]:
			# A static ELF does not request OpenSSL. The packing sign is separate from e_machine.
			try:
				with open(_c(cale), "rb") as f:
					impachetat = impachetat or b"UPX!" in f.read(ANTET_MAXIM)
			except (OSError, IOError):
				pass
			continue
		for b in elf[2]:
			if "/" in b:
				continue
			for leg in legaturiUmbrite(b):
				if leg not in rez:
					rez.append(leg)
			straine = legaturiStraine(b)
			for d in DOSARE:
				c = d + "/" + b
				if c not in straine:
					tinta = _tinta(c)
					if tinta:
						coada.append(tinta)
						break
	if impachetat:
		for b in numeOpenssl():
			for leg in legaturiUmbrite(b):
				if leg not in rez:
					rez.append(leg)
	return rez


def numeOpenssl():
	"""Names of links in /lib and /usr/lib from the OpenSSL family with version (libssl.so.1.0.0, libcrypto.so.1.1, ...;
	not libssl.so without version), no duplicates, in order of folders. Links only: a real file cannot shadow anything."""
	rez = []
	for d in DOSARE:
		try:
			intrari = sorted(os.listdir(_c(d)))
		except (IOError, OSError):
			continue
		for n in intrari:
			for prefix in ("libssl.so.", "libcrypto.so."):
				rest = n[len(prefix):] if n.startswith(prefix) else ""
				if rest and rest[0].isdigit() and not rest.strip("0123456789.") and n not in rez \
						and os.path.islink(_c(d + "/" + n)):
					rez.append(n)
	return rez


def scoateUmbre(legaturi):
	"""Delete given links (from umbrePentru; only those that are still links), then ldconfig once, so the loader takes the
	real copy. -> [deleted paths]. On PC (ROOT set) it does not run ldconfig."""
	sterse = []
	for leg in legaturi or []:
		p = _c(leg)
		try:
			if not os.path.islink(p):
				continue
			tinta = os.readlink(p)
			os.remove(p)
			sterse.append(leg)
			_jurnal("legatura straina %s -> %s stearsa: umbrea biblioteca adevarata cu acelasi nume" % (leg, tinta))
		except OSError as e:
			_jurnal("legatura %s: %r" % (leg, e))
	# ldconfig can be left as an alias to the foreign name. We delete only un-packed
	# aliases that became empty due to the deletion now, including a chain of aliases.
	ramase = set(sterse)
	while ramase:
		urmatoare = set()
		for d in DOSARE:
			try:
				intrari = os.listdir(_c(d))
			except OSError:
				continue
			for nume in intrari:
				c = d + "/" + nume
				try:
					if not os.path.islink(_c(c)) or _tinta(c) is not None:
						continue
					t = os.readlink(_c(c)).replace("\\", "/")
					t = posixpath.normpath(t if t.startswith("/") else d + "/" + t)
					if t not in ramase or _aleUnuiPachet([c]):
						continue
					os.remove(_c(c))
					sterse.append(c)
					urmatoare.add(c)
				except OSError as e:
					_jurnal("alias %s: %r" % (c, e))
		ramase = urmatoare
	if sterse and not RADACINA:
		try:
			import subprocess
			for program in ("/sbin/ldconfig", "/usr/sbin/ldconfig"):
				if os.path.exists(program):
					subprocess.call([program], timeout=60)
					break
		except Exception as e:
			_jurnal("ldconfig: %r" % (e,))
	return sterse


def _reparaUmbreModul(fel, sufix, cai):
	"""An automatic correction on module and day, persistent between interface reboots."""
	with _zavorUmbre:
		legaturi = umbrePentru(cai)
		if not legaturi:
			return []
		cale = _c(REPORNIRI)
		try:
			with open(cale, encoding="utf-8") as f:
				stare = json.load(f)
			if not isinstance(stare, dict):
				stare = {}
		except (OSError, ValueError):
			stare = {}
		cheie, zi = "%s.%s" % (fel, sufix), time.strftime("%Y-%m-%d")
		if stare.get(cheie) == zi:
			_jurnal("%s: corectia automata a fost deja incercata astazi" % cheie)
			return []
		stare[cheie] = zi
		temporar = None
		try:
			os.makedirs(os.path.dirname(cale), exist_ok=True)
			fd, temporar = tempfile.mkstemp(prefix=".hds-biblioteci-", dir=os.path.dirname(cale))
			with os.fdopen(fd, "w", encoding="utf-8") as f:
				json.dump(stare, f, sort_keys=True)
				f.flush()
				os.fsync(f.fileno())
			os.replace(temporar, cale)
		except OSError as e:
			_jurnal("evidenta repornirilor: %r" % (e,))
			return []
		finally:
			if temporar and os.path.exists(temporar):
				os.unlink(temporar)
		return scoateUmbre(legaturi)


# The extension itself does not need these. Activation installs a separate ARM
# executable, sometimes packed with no visible interpreter or DT_NEEDED entries.
_NOVA_SHA256 = {
	"libcrypto.so.1.0.0": "fe6b2beb18fe1f6c02f372a69fdbb8a0eb1a6f1b385eba90cb5efea119d02ef9",
	"libssl.so.1.0.0": "e4766c383471758e430a497c8b3e6d778622f894c068c8290310b87a7a49f09f",
}
# The published filenames end in 1.0.0, but both SONAMEs and the dependency
# from libssl to libcrypto end in 1.0.2.
_NOVA_LINKS = {name.replace("1.0.0", "1.0.2"): name for name in _NOVA_SHA256}
_NOVA_NAMES = _NOVA_SHA256.keys() | _NOVA_LINKS.keys()
_nova_lock = threading.Lock()


def _bibliotecaNova(sistem, dosar, nume, digest):
	import hashlib
	limita = 2 * 1024 * 1024
	dest = os.path.join(dosar, nume)
	for baza in (dosar, sistem.cale("/usr/lib/novacampro-as1180"), sistem.cale("/usr/lib")):
		cale = os.path.join(baza, nume)
		if os.path.islink(cale) or not os.path.isfile(cale):
			continue
		with open(cale, "rb") as f:
			date = f.read(limita)
		if hashlib.sha256(date).hexdigest() == digest:
			if cale == dest:
				return
			break
	else:
		from urllib.request import urlopen
		with urlopen("https://raw.githubusercontent.com/novaler4k/cdn/main/" + nume, timeout=10) as f:
			date = f.read(limita)
		if hashlib.sha256(date).hexdigest() != digest:
			raise ValueError("SHA256 " + nume)
	# Never truncate a library mapped by the process being restarted.
	tmp = None
	try:
		with tempfile.NamedTemporaryFile(dir=os.path.dirname(dosar), delete=False) as f:
			tmp = f.name
			f.write(date)
		os.replace(tmp, dest)
	finally:
		if tmp and os.path.exists(tmp):
			os.unlink(tmp)


def biblioteciNova(sistem):
	"""Prepare the private pair on the launch worker. Never change the parent environment."""
	try:
		with open(sistem.cale("/usr/bin/novacampro"), "rb") as f:
			elf = citesteElf(f)
		if not elf or elf[0] != 40:
			return None
		if (elf[1] or elf[2]) and _NOVA_NAMES.isdisjoint(elf[2]):
			return None
		dosar = sistem.cale("/usr/lib/hdsatelit/novacampro")
		with _nova_lock:
			os.makedirs(dosar, mode=0o700, exist_ok=True)
			if os.path.islink(dosar) or set(os.listdir(dosar)) - _NOVA_NAMES:
				raise ValueError("unexpected private library directory")
			for nume, digest in _NOVA_SHA256.items():
				_bibliotecaNova(sistem, dosar, nume, digest)
			for nume, tinta in _NOVA_LINKS.items():
				cale = os.path.join(dosar, nume)
				if os.path.islink(cale) and os.readlink(cale) == tinta:
					continue
				if os.path.lexists(cale):
					os.unlink(cale)
				os.symlink(tinta, cale)
		return dosar
	except Exception as e:
		_jurnal("novacampro: %s" % type(e).__name__)
		return None


def lipsa(cale, harta=None):
	"""Libraries (and interpreter) of the program at `cale` that are missing and that our feed has: [(name, package)]. A
	library provided only by foreign links (legaturiStraine) is missing. `harta`: {name: package}, default HdsModuleLipsa.LIBRARIES."""
	if harta is None:
		try:
			from Components.HdsModuleLipsa import BIBLIOTECI as harta
		except ImportError:
			from HdsModuleLipsa import BIBLIOTECI as harta
	elf = citesteElf(cale)
	if elf is None:
		return []
	masina, interpretor, biblioteci = elf
	noi = masinaNoastra()
	if noi is not None and masina != noi:
		return []
	rez = []
	if interpretor.startswith("/") and not os.path.exists(_c(interpretor)):
		nume = interpretor.rsplit("/", 1)[-1]
		if nume in harta:
			rez.append((nume, harta[nume]))
	for b in biblioteci:
		if masina == 40 and cale == "/usr/bin/novacampro" and b in _NOVA_NAMES:
			continue  # Supplied privately at launch, never request a global package.
		if "/" in b or b in [r[0] for r in rez]:
			continue
		if b in harta and not _exista(b):
			rez.append((b, harta[b]))
	return rez


def lipsaPlugin(dosar, harta, maxim=64):
	"""0.7.8 (CM1): libraries from `harta` ({name: package}) missing from the native modules (.so) of the plugin at `dosar`: [(name,
	package)], no duplicates. dlopen reports only the first missing library; this is how they are all requested at once. Only ELF headers
	are read (missing()), at most `maxim` files, at most three folder levels; nothing run."""
	rez = []
	try:
		baza = _c(dosar)
		if not os.path.isdir(baza):
			return []
		vazute = 0
		for rad, dosare, fisiere in os.walk(baza):
			adancime = rad[len(baza):].count(os.sep)
			if adancime >= 3:
				del dosare[:]
			for f in sorted(fisiere):
				if not (f.endswith(".so") or ".so." in f):
					continue
				vazute += 1
				if vazute > maxim:
					return rez
				cale = os.path.join(rad, f)
				if RADACINA:
					cale = cale[len(RADACINA):].replace(os.sep, "/")
				for b, p in lipsa(cale, harta):
					if b not in [x[0] for x in rez]:
						rez.append((b, p))
	except Exception as e:
		_jurnal("lipsaPlugin %s: %r" % (dosar, e))
	return rez


def cerePentru(cai, nume, dupa=None):
	"""Packets queued for `cai` programs (a `nume` access module); `dupa()` is called after a successful installation."""
	try:
		try:
			from Components import HdsModuleLipsa
		except ImportError:
			import HdsModuleLipsa
		puse = []
		for cale in cai:
			for bib, _pachet in lipsa(cale):
				p = HdsModuleLipsa.cereBiblioteca(bib, cale, nume, dupa=dupa)
				if p and p not in puse:
					puse.append(p)
		return puse
	except Exception as e:
		_jurnal("cerePentru: %r" % (e,))
		return []


# ---------------------------------------------------------------- an .ipk installed from file

class _Felie(object):
	"""The data.tar.* member from the ar archive of an opened .ipk, read as a stream, up to `marime` bytes."""

	def __init__(self, fh, marime):
		self.fh = fh
		self.ramas = marime

	def read(self, n=-1):
		if self.ramas <= 0:
			return b""
		if n is None or n < 0 or n > self.ramas:
			n = self.ramas
		b = self.fh.read(n)
		self.ramas -= len(b)
		return b


class _Oprit(Exception):
	"""reading the .ipk stopped before the end (a limit, unknown archive): not everything the package requests is known"""


def _dateIpk(fh):
	"""stream of data.tar.* from an open .ipk: ar like Debian, or tar like old opkg-build"""
	if fh.read(8) == b"!<arch>\n":
		for _k in range(16):
			antet = fh.read(60)
			if len(antet) < 60:
				break
			nume = antet[:16].strip().rstrip(b"/").decode("ascii", "replace")
			try:
				marime = int(antet[48:58].strip() or b"0")
			except ValueError:
				break
			if nume.startswith("data.tar") and marime > 0:
				return _Felie(fh, marime)
			fh.seek(marime + (marime % 2), 1)
		raise _Oprit("fara data.tar")
	fh.seek(0)
	t = tarfile.open(fileobj=fh, mode="r:*")
	for _k, m in zip(range(16), t):
		if m.isfile() and m.name.lstrip("./").startswith("data.tar"):
			return t.extractfile(m)
	raise _Oprit("fara data.tar")


def _programeIpk(cale, masina, timp_maxim):
	"""([(interpreter, [DT_NEEDED libraries])] of ELF programs for `masina` from the .ipk `cale` data.tar, {names of
	files and links in the package}). Only one program in memory at a time. _Stopped at a limit."""
	inceput = time.time()
	programe, nume = [], set()
	with open(cale, "rb") as fh:
		with tarfile.open(fileobj=_dateIpk(fh), mode="r|*") as t:
			total = membri = 0
			for m in t:
				membri += 1
				total += max(0, m.size)
				if membri > MEMBRI_MAXIM or total > DATE_MAXIM or time.time() - inceput > timp_maxim:
					raise _Oprit("limita (%d fisiere, %d octeti, %.1f s)" % (membri, total, time.time() - inceput))
				if not (m.isfile() or m.issym() or m.islnk()):
					continue
				nume.add(posixpath.basename(m.name.rstrip("/")))
				if not m.isfile() or m.size < 52:
					continue
				f = t.extractfile(m)
				cap = f.read(20) if f is not None else b""
				if len(cap) < 20 or cap[:4] != b"\x7fELF" or cap[5] not in (1, 2):
					continue
				if struct.unpack_from("<H" if cap[5] == 1 else ">H", cap, 18)[0] != masina:
					continue
				if m.size > PROGRAM_MAXIM:
					raise _Oprit("program prea mare: %s" % m.name)
				r = _citesteElf(io.BytesIO(cap + f.read(m.size - len(cap))))
				if r:
					programe.append((r[1], r[2]))
	return programe, nume


def pentruIpk(cale, harta=None, masina=None, timp_maxim=TIMP_IPK_S):
	"""Libraries from the map (default HdsModuleLipsa.LIBRARIES) required by programs in the .ipk `cale` that are missing on the
	receiver (as in missing(): also those provided only by foreign links): [(name, package)], in order of discovery, no duplicates.
	Only ELF programs for the receiver's processor are read (`masina`, default masinaNoastra()); a library that the package provides
	itself (a file or link with the same name anywhere in data.tar) is not requested. Nothing unpacked to disk, nothing run. []
	when not everything can be read (unknown archive, a limit, unknown processor)."""
	if harta is None:
		try:
			from Components.HdsModuleLipsa import BIBLIOTECI as harta
		except ImportError:
			from HdsModuleLipsa import BIBLIOTECI as harta
	if masina is None:
		masina = masinaNoastra()
	if masina is None or not isinstance(cale, str):
		return []
	try:
		cale = _c(cale)
		if not os.path.isfile(cale) or os.path.getsize(cale) > IPK_MAXIM:
			return []
		programe, din_pachet = _programeIpk(cale, masina, timp_maxim)
	except _Oprit as e:
		_jurnal("%s: citirea oprita (%s), nu se cere nimic" % (cale, e))
		return []
	except _ERORI_IPK as e:
		_jurnal("%s: %r, nu se cere nimic" % (cale, e))
		return []
	rez = []
	for interpretor, biblioteci in programe:
		cerute = []
		if interpretor.startswith("/") and not os.path.exists(_c(interpretor)):
			cerute.append(interpretor.rsplit("/", 1)[-1])
		cerute += [b for b in biblioteci if "/" not in b and b in harta and not _exista(b)]
		for b in cerute:
			if b in harta and b not in din_pachet and b not in [x[0] for x in rez]:
				rez.append((b, harta[b]))
	return rez


def pachetePentruIpk(cale, harta=None, masina=None, timp_maxim=TIMP_IPK_S):
	"""What is taken from the feed BEFORE the .ipk `cale`: {"libraries": [(name, package)] from pentruIpk, "packages":
	[packages not installed that opkg lists have, the newest version from our feed], "not_found": [those that the lists do not
	have at all]}. A package whose newest version comes from a foreign source is not taken. {} on any error."""
	try:
		try:
			from Components import HdsModuleLipsa as ML
		except ImportError:
			import HdsModuleLipsa as ML
		biblioteci = pentruIpk(cale, harta, masina, timp_maxim)
		rez = {"biblioteci": biblioteci, "pachete": [], "negasite": []}
		for _b, pachet in biblioteci:
			if pachet in rez["pachete"] or pachet in rez["negasite"] or ML.instalat(pachet):
				continue
			versiune, motiv = ML.provenienta(pachet)
			if versiune is not None:
				rez["pachete"].append(pachet)
			elif motiv == "lipsa":
				rez["negasite"].append(pachet)
			else:
				_jurnal("%s nu se pune inaintea %s: %s" % (pachet, cale, motiv))
		return rez
	except Exception as e:
		_jurnal("pachetePentruIpk: %r" % (e,))
		return {}


def _executabileModul(fel, sufix):
	try:
		from Components.HdsInterfeteCam import citeste_script
		from Components.HdsModuleAcces import SistemAcces
	except ImportError:
		from HdsInterfeteCam import citeste_script
		from HdsModuleAcces import SistemAcces
	s = citeste_script(SistemAcces(RADACINA or "/"), "%s.%s" % (fel, sufix))
	return sorted(set(s.cai.values()))


_ceasuri = []


def _pornesteDinNou(fel, sufix, incercari=2):
	"""Module restarted (Operation "start"); if another module operation is running right then ("busy"), another
	attempt in 10 s."""
	_operatieDinNou("porneste", fel, sufix, incercari)


def _operatieDinNou(cerere, fel, sufix, incercari):
	"""The operation result is returned via callback, including for asynchronous reader rejection."""
	try:
		from Components import HdsModuleAcces as M
		terminata = [False]

		def gata(rez):
			if terminata[0]:
				return
			terminata[0] = True
			if rez.get("motiv") != "ocupat" or incercari <= 1:
				return
			from enigma import eTimer
			t = eTimer()
			_ceasuri.append(t)
			inca_ales = _alegereRepornire(M, fel, sufix)

			def iar():
				if t in _ceasuri:
					_ceasuri.remove(t)
				if inca_ales():
					_operatieDinNou(cerere, fel, sufix, incercari - 1)
			t.callback.append(iar)
			t.start(10000, True)
		M.Operatie(cerere, fel, sufix, la_final=gata).porneste()
	except Exception as e:
		_jurnal("%s %s.%s: %r" % (cerere, fel, sufix, e))


def _alegereRepornire(M, fel, sufix):
	"""The completion of another operation changes the generation without altering the user's selection."""
	if hasattr(M, "_semn_alegere_profil") and hasattr(M, "_ales_pentru_profil"):
		sistem = M.SistemAcces(RADACINA or "/")
		semn = M._semn_alegere_profil(sistem, fel)
		admis = M._ales_pentru_profil(sistem, fel, sufix)
		return lambda: admis and semn == M._semn_alegere_profil(sistem, fel) and M._ales_pentru_profil(sistem, fel, sufix)
	# Test environments without /etc/init.d links.
	g = getattr(M, "generatie", lambda: None)
	semn = g()
	return lambda: g() == semn


_citiriCaderi = {}


def dupaCadereModul(fel, sufix, cititor=None):
	"""An access module that failed to start (HdsModuleAcces._dupa_operatie): foreign links shadowing a real library were deleted (AS571),
	missing libraries from the feed were added, then restarted (after installation; no package to install, immediately after a link
	was deleted)."""
	try:
		if not fel or not sufix:
			return []

		def din_nou():
			_pornesteDinNou(fel, sufix)
		def citeste():
			cai = _executabileModul(fel, sufix)
			sterse = _reparaUmbreModul(fel, sufix, cai)
			return sterse, [(cale, lipsa(cale)) for cale in cai]

		def cere(rez):
			try:
				from Components import HdsModuleLipsa as ML
			except ImportError:
				import HdsModuleLipsa as ML
			sterse, cai = rez
			puse = []
			for cale, biblioteci in cai:
				for bib, _pachet in biblioteci:
					p = ML.cereBiblioteca(bib, cale, sufix, dupa=din_nou)
					if p and p not in puse:
						puse.append(p)
			if sterse and not puse:
				din_nou()
			return puse

		if RADACINA and cititor is None:
			return cere(citeste())
		from Components import HdsModuleAcces as M
		cheie = (fel, sufix)
		if cheie in _citiriCaderi:
			return []
		c = cititor or M.CitirePeFir()
		_citiriCaderi[cheie] = c
		inca_ales = _alegereRepornire(M, fel, sufix)

		def gata(rezultat, eroare):
			if _citiriCaderi.get(cheie) is not c:
				return
			_citiriCaderi.pop(cheie, None)
			if eroare is not None:
				_jurnal("dupaCadereModul pe fir: %r" % (eroare,))
			elif inca_ales():
				cere(rezultat)
		try:
			if not c.porneste(citeste, gata):
				_citiriCaderi.pop(cheie, None)
		except Exception:
			_citiriCaderi.pop(cheie, None)
			raise
		return []
	except Exception as e:
		_jurnal("dupaCadereModul: %r" % (e,))
		return []


# OPT1 (0.8.0, Eduard 28.11.2026 08:58, "we also optimize from logs"): verificaAlese held the interface thread at every boot,
# measured in logs sent by receivers: 215 receivers, median 6 s, up to 53 s (bottom frame of all "main thread busy"
# rows with HdsInterfeteCam/HdsModuleAcces: HdsModuleLipsa.boot -> verificaAlese). It read on thread enigma2 /etc/init.d,
# module scripts (twice), all /proc (started), ELF headers and all info/*.list (legaturiStraine), while other boot threads
# worked (each system call waits for the Python lock). Now reads run on a thread (HdsModuleAcces.CitirePeFir);
# queuing (HdsModuleLipsa.cereBiblioteca, which changes the queue and starts a eTimer) remains on the enigma2 thread,
# in the callback. Same result: same packages, in the same order, with the same reboot after installation; the
# queue also started before at PAS_URMATOR_MS after request (_state["booted"] is set before verificaAlese). With ROOT
# set (PC tests) the read stays in place, so the result is seen immediately.
_citiriAlese = []   # CitirePeFir in progress, held until the callback (their clock has no other owner).


def _aleseFaraBiblioteci():
	"""Runs on a thread: [(type, suffix, [(program path, [(library, package)])], restart)] for the selected module of each
	type that is not running, with missing libraries from the map (lipsa()), and for the selected module that is running but had
	a foreign link deleted that was shadowing a library (AS571: softcam.NovaCam-OScam starts two programs; one runs, the other
	crashes on the library). Only write: scoateUmbre. `reporneste`: the module restarts (running) or starts (stopped) in
	_cereAlese. Throws on error (caught by the caller)."""
	try:
		from Components.HdsModuleAcces import SistemAcces, citeste, feluri
	except ImportError:
		from HdsModuleAcces import SistemAcces, citeste, feluri
	sistem = SistemAcces(RADACINA or "/")
	rez = []
	for fel in feluri(sistem):
		st = citeste(sistem, fel)
		e = st.ales_emulator()
		if e is None:
			continue
		try:
			programe = _executabileModul(fel, e.sufix)
			sterse = _reparaUmbreModul(fel, e.sufix, programe)
			if e.pids and not sterse:
				continue
			cai = [] if e.pids else [(cale, lipsa(cale)) for cale in programe]
		except Exception as eroare:
			_jurnal("dupaCadereModul: %r" % (eroare,))
			continue
		rez.append((fel, e.sufix, cai, bool(sterse)))
	return rez


def _cereAlese(alese):
	"""On thread enigma2: packages queued for `alese` (from _chosenWithoutLibraries), as dupaCadereModul: after a successful
	installation the module starts again. -> [queued packages]"""
	try:
		try:
			from Components import HdsModuleLipsa
		except ImportError:
			import HdsModuleLipsa
	except Exception as e:
		_jurnal("cerePentru: %r" % (e,))
		return []
	puse = []
	for ales in alese or []:
		fel, sufix, cai = ales[0], ales[1], ales[2]
		reporneste = len(ales) > 3 and ales[3]

		def din_nou(fel=fel, sufix=sufix):
			_pornesteDinNou(fel, sufix)
		try:
			ale_lui = []
			for cale, lipsuri in cai:
				for bib, _pachet in lipsuri:
					p = HdsModuleLipsa.cereBiblioteca(bib, cale, sufix, dupa=din_nou)
					if p and p not in puse:
						puse.append(p)
					if p:
						ale_lui.append(p)
			if reporneste and not ale_lui:
				_reporneste(fel, sufix)
		except Exception as e:
			_jurnal("cerePentru: %r" % (e,))
	return puse


def _reporneste(fel, sufix, incercari=4):
	"""AS571: after deleting a foreign link, the chosen module starts again ("restart" operation; a stopped module starts).
	HTN0712A: with fast boot (hds_acces_pornire_rapida, factory) HdsModuleAcces.dupa_pornirea_interfetei starts the chosen module
	at the same time as the read here; if that operation is running right now ("busy"), maybe it started the program with the
	old link and it crashes, and dupaCadereModul finds nothing to delete. So another attempt after 10 s, at most `incercari`
	times (a start takes the script plus CHECKS = 6 s), as in _startAgain."""
	_operatieDinNou("reporneste", fel, sufix, incercari)


def verificaAlese(cititor=None):
	"""At interface boot: the selected module of each type, if it is not running and is missing a library from the feed. On the receiver,
	the read runs on a thread (OPT1, above) and returns [] immediately; packages enter the queue when the read finishes. With RADACINA
	(tests) or without enigma: immediately, returns the queued packages. `cititor`: a test CitirePeFir class."""
	try:
		try:
			from Components import HdsModuleAcces as M
		except ImportError:
			import HdsModuleAcces as M
		if cititor is None and (RADACINA or not M.citire_pe_fir(M.SistemAcces(RADACINA or "/"))):
			return _cereAlese(_aleseFaraBiblioteci())
		try:
			c = (cititor or M.CitirePeFir)()
		except Exception:
			return _cereAlese(_aleseFaraBiblioteci())
		_citiriAlese.append(c)

		def gata(rezultat, eroare):
			if c in _citiriAlese:
				_citiriAlese.remove(c)
			if eroare is not None:
				_jurnal("verificaAlese: %r" % (eroare,))
				return
			_cereAlese(rezultat)
		try:
			c.porneste(_aleseFaraBiblioteci, gata)
		except Exception as e:
			# without eTimer (e.g., a test without enigma): immediately, as before.
			if c in _citiriAlese:
				_citiriAlese.remove(c)
			_jurnal("verificaAlese pe fir: %r" % (e,))
			return _cereAlese(_aleseFaraBiblioteci())
		return []
	except Exception as e:
		_jurnal("verificaAlese: %r" % (e,))
		return []
