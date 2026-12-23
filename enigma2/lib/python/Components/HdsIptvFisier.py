# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvFisier: M3U list addresses placed in a text file are picked up automatically in IPTV, with nothing written on the TV.
#
# HOW: the user copies via FTP (or any file program) a /etc/enigma2/iptv.txt file with one address per line, http:// or
# https://; a name can also be on the same line (before or after the address). Empty lines and those starting with are ignored.
# # The receiver checks the file once per minute (only size and time, no reading), and when it has changed, it adds the
# new sources via the same path as the screen and web page (HdsIptvClient.verificaDate, HdsIptvLucru.adaugaSiCere) and
# shows a short message on the TV. The /iptv web page sends the same text (file chosen in browser) to preiaText.
#
# The file remains in place (user's), but with 0600 permissions, because addresses may contain passwords. Fetched lines are remembered
# (address fingerprint, in /etc/enigma2/hds_iptv/fisier-preluat.json): a source deleted by the user from the list does not return the next
# minute; if they want it back, they add it from the screen or change the line. A file that is actually a channel list (#EXTM3U,
# #EXTINF) is not an address list: nothing is taken from it, and the message says what to do.
#
# Channel lists themselves (CRF, forum 1274, TODO 12.11 15:44): a .m3u / .m3u8 file copied via FTP directly to /etc/enigma2/, or placed
# in the root of a USB stick or disk, appears automatically in IPTV, with nothing to press (PaznicListe). The receiver checks
# only the file time once per minute (staying on the mount root, which is in memory anyway: the sleeping disk does not spin up) and
# reads the folder only when its time has changed. A file is taken only if it has #EXTINF and at least one stream address (a music list
# from a stick, with file paths, is not); each file is attempted only once (name, size, and time remembered as above): a source deleted by
# the user does not return, and a file uploaded again (different size or time) is taken again. /tmp is not scanned: that is where
# provider lists and third-party IPTV plugins download. iptv.txt which is actually a channel list and the file chosen in the web page
# are copied to /etc/enigma2/hds_iptv/liste/.. Network locations (NFS, SMB) are not scanned: a dropped share would block the thread.
#
# Automatic fetching can be stopped (space71, 19.11.2026): config.plugins.hds_iptv_fisiere.automat, Yes by default (behavior above, unchanged).
# On No, the interface thread no longer looks at folders: a background thread (only one at a time) looks at them, reads the start of the lists,
# and leaves the requests in memory; the TV and web page ask the user. The response is memory only; the file is checked again on the thread,
# and the source is added via the usual path (verificaDate, adaugaSiCere). The fetched list goes into fisier-preluat.json (written only by the
# interface thread, as with any fetched list), so it does not return. A rejected list goes into liste-refuzate.json, read and written only
# by the background thread: on No, it is not requested again; on Yes, it is taken, like a HEAD request. iptv.txt remains
# automatic: it is the file specifically placed by the user to be taken.
#
# The file imports nothing from enigma2 on load: PC tests provide their paths and functions.

import hashlib
import json
import os
import re
import shutil
import threading
from collections import deque

CALE = "/etc/enigma2/iptv.txt"
NUME_TINUTE = "fisier-preluat.json"
MAX_OCTETI = 256 * 1024
MAX_RANDURI = 500
MAX_TINUTE = 2000
PAS_S = 60
PRIMA_S = 20

_ADRESA = re.compile(r"https?://\S+", re.IGNORECASE)
# what separates the name from the URL on the same line.
_SEPARATORI = " \t|,;=:-"


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated on display."""
	return text


T_ADAUGATE = N_("Liste IPTV luate din fișierul %(fisier)s: %(n)d. Canalele apar în lista de canale, la Sateliți, pe rândul IPTV.")
T_GRESITE = N_("Rânduri fără o adresă bună în %(fisier)s: %(n)d. Pune câte o adresă pe rând, care începe cu http:// sau https://.")
# the file is a channel list, but without any stream URL (e.g., a music list from a stick).
T_PLAYLIST = N_("Fișierul %s e o listă de canale fără nicio adresă de internet, deci nu am ce pune în IPTV.")
T_LISTE_ADAUGATE = N_("Liste de canale găsite și puse în IPTV: %(nume)s. Canalele apar în lista de canale, la Sateliți, pe rândul IPTV.")
T_PLAYLIST_PREA_MARE = N_("Lista de canale %s e prea mare pentru memoria receptorului. Pune-o pe un stick.")

# Channel lists put via FTP or on a stick (CRF, forum 1274).
LOC_FTP = "/etc/enigma2"
# /tmp is not among locations: foreign IPTV plugins download provider lists there (it would appear a second time in IPTV).
EXTENSII_PLAYLIST = (".m3u", ".m3u8")
# file systems of sticks and disks connected to the receiver; network shares and memory are not searched.
FS_LOCALE = ("vfat", "msdos", "exfat", "ntfs", "ntfs3", "fuseblk", "ext2", "ext3", "ext4", "hfsplus", "btrfs", "xfs", "f2fs")
MAX_PLAYLIST_COPIAT = 16 * 1024 * 1024
LOC_LIBER_DUPA = 32 * 1024 * 1024    # after copying at least this many bytes remain in the receiver's memory.
CITIRE_PROBA = 64 * 1024
MAX_FISIERE_DOSAR = 50               # in a folder, the most lists taken at once.
_FLUX = re.compile(r"^[ \t]*(https?|rtsp|rtmp|mms|udp)://\S", re.IGNORECASE | re.MULTILINE)
T_NIMIC = N_("Fișierul nu are nicio adresă nouă.")
T_PREA_MARE = N_("Fișierul e prea mare pentru o listă de adrese.")


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def ePlaylist(text):
	"""A true M3U file (the channels themselves), not a list of list URLs."""
	inceput = text.lstrip("﻿ \t\r\n")[:16].upper()
	return inceput.startswith("#EXTM3U") or "#EXTINF" in text[:65536].upper()


def randuri(text):
	"""-> (list [(url, name)] in order from the file, without duplicates; number of lines without a good URL)."""
	rez, vazute, gresite = [], set(), 0
	for n, rand in enumerate(text.replace("\r", "\n").split("\n")):
		if n >= MAX_RANDURI:
			break
		rand = rand.strip().lstrip("﻿")
		if not rand or rand.startswith("#"):
			continue
		m = _ADRESA.search(rand)
		if m is None:
			gresite += 1
			continue
		adresa = m.group(0)
		nume = (rand[:m.start()] + " " + rand[m.end():]).strip(_SEPARATORI + " ")
		if adresa in vazute:
			continue
		vazute.add(adresa)
		rez.append((adresa, nume))
	return rez, gresite


def amprenta(adresa):
	return hashlib.sha256(adresa.encode("utf-8")).hexdigest()[:20]


def _caleTinute(dosar):
	return os.path.join(dosar, NUME_TINUTE)


def citesteTinute(dosar):
	try:
		with open(_caleTinute(dosar), "rb") as f:
			date = json.loads(f.read().decode("utf-8"))
		return [x for x in date if isinstance(x, str)] if isinstance(date, list) else []
	except (OSError, ValueError):
		return []


def scrieTinute(dosar, tinute):
	tinute = tinute[-MAX_TINUTE:]
	try:
		if not os.path.isdir(dosar):
			os.makedirs(dosar, 0o700)
		cale = _caleTinute(dosar)
		temp = cale + ".nou"
		fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(fd, "wb") as f:
			f.write(json.dumps(tinute).encode("utf-8"))
		os.replace(temp, cale)
	except OSError as e:
		print("[HdsIptvFisier] nu am putut tine minte randurile: %s" % type(e).__name__)


def _uneltele():
	from Components import HdsIptvClient as C, HdsIptvLucru as L, HdsIptvSurse as I
	return C.verificaDate, L.adaugaSiCere, I.DOSAR, lambda: I.textSursePline(_t)


def preiaText(text, fisier=CALE, verifica=None, adauga=None, dosar=None, e_plin=None, tine_minte=True):
	"""New sources from text. -> {"added": [name], "errors": n, "full": bool, "playlist": bool, "messages": [translated text]}.
	tine_minte=False (web page): rows are not noted, the user chose the file now."""
	if verifica is None:
		verifica, adauga, dosar, e_plin = _uneltele()
	rez = {"adaugate": [], "gresite": 0, "plin": False, "playlist": False, "mesaje": []}
	if ePlaylist(text):
		# the channel list itself (CRF, forum 1274): put in IPTV as is, from its copy in the lists folder.
		rez["playlist"] = True
		return preiaPlaylistText(text, fisier, verifica, adauga, dosar, e_plin, tine_minte, rez)
	lista, rez["gresite"] = randuri(text)
	tinute = citesteTinute(dosar) if tine_minte else []
	vechi = set(tinute)
	schimbat = False
	for adresa, nume in lista:
		a = amprenta(adresa)
		if a in vechi:
			continue
		sursa, eroare = verifica("m3u", {"adresa": adresa, "nume": nume})
		if eroare:
			rez["gresite"] += 1
		else:
			if adauga(sursa) is None:
				rez["plin"] = True
				break
			rez["adaugate"].append(sursa.get("nume") or "")
		if tine_minte:
			tinute.append(a)
			vechi.add(a)
			schimbat = True
	if schimbat:
		scrieTinute(dosar, tinute)
	if rez["adaugate"]:
		rez["mesaje"].append(_t(T_ADAUGATE) % {"fisier": fisier, "n": len(rez["adaugate"])})
	if rez["gresite"]:
		rez["mesaje"].append(_t(T_GRESITE) % {"fisier": fisier, "n": rez["gresite"]})
	if rez["plin"]:
		rez["mesaje"].append(_t(e_plin() if callable(e_plin) else e_plin))
	return rez


# ------------------------------------------------------------------ channel lists (CRF, forum 1274)

PROASPAT_S = 15     # a file newer than that may still be uploading via FTP: folder is looked at again the next minute.


def areFluxuri(text):
	"""A channel list (#EXTM3U / #EXTINF) with at least one internet stream URL; a music list with file paths no."""
	return ePlaylist(text) and _FLUX.search(text[:CITIRE_PROBA]) is not None


def numeFisierLista(nume):
	"""Name of the copy in the lists folder: only letters, numbers, dot, minus, and underscore, with .m3u / .m3u8 at the end."""
	baza = os.path.basename(str(nume or "").replace("\\", "/"))
	baza = re.sub(r"[^A-Za-z0-9_.\-]", "_", baza).lstrip(".")[:60]
	if not baza.lower().endswith(EXTENSII_PLAYLIST):
		baza = (os.path.splitext(baza)[0][:55] or "lista") + ".m3u"
	return baza


def numeLista(cale):
	"""Displayed name of the source: file name, without extension."""
	baza = os.path.basename(str(cale or "").replace("\\", "/"))
	return os.path.splitext(baza)[0] or baza


def semnLista(cale, st):
	"""Sign of a tried file: its name, size, and time (same on any mount location of the stick)."""
	return amprenta("lista:%s:%d:%d" % (os.path.basename(cale), st.st_size, int(st.st_mtime)))


def _scrieCopie(dosar, nume, octeti=None, sursa=None):
	"""Copy of a list in <folder>/liste/<name> (0600, atomic write). -> path, or None (too large, no space, error)."""
	temp = None
	try:
		marime = len(octeti) if octeti is not None else os.path.getsize(sursa)
		if marime > MAX_PLAYLIST_COPIAT:
			return None
		tinta = os.path.join(dosar, "liste")
		if not os.path.isdir(tinta):
			os.makedirs(tinta, 0o700)
		if shutil.disk_usage(tinta).free - marime < LOC_LIBER_DUPA:
			print("[HdsIptvFisier] prea putin loc pentru copia listei %s" % nume)
			return None
		cale = os.path.join(tinta, nume)
		temp = cale + ".nou"
		fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
		with os.fdopen(fd, "wb") as f:
			if octeti is not None:
				f.write(octeti)
			else:
				with open(sursa, "rb") as s:
					shutil.copyfileobj(s, f, 256 * 1024)
		os.replace(temp, cale)
		return cale
	except OSError as e:
		print("[HdsIptvFisier] copia listei %s: %s" % (nume, type(e).__name__))
		if temp is not None:
			try:
				os.unlink(temp)
			except OSError:
				pass
		return None


def _adaugaLista(cale, nume, verifica, adauga, rez):
	"""A channel list put in IPTV via the common path (like Add from screen and web). False when the source list is full."""
	sursa, eroare = verifica("m3u", {"adresa": cale, "nume": nume})
	if eroare:
		print("[HdsIptvFisier] %s: %s" % (cale, eroare))
		rez["gresite"] += 1
		return True
	if adauga(sursa) is None:
		rez["plin"] = True
		return False
	rez["adaugate"].append(sursa.get("nume") or nume)
	return True


def _mesajeLista(rez, e_plin):
	if rez["adaugate"]:
		nume = ", ".join(rez["adaugate"][:3]) + (", ..." if len(rez["adaugate"]) > 3 else "")
		rez["mesaje"].append(_t(T_LISTE_ADAUGATE) % {"nume": nume})
	if rez["plin"] and e_plin:
		rez["mesaje"].append(_t(e_plin() if callable(e_plin) else e_plin))


def preiaPlaylistText(text, fisier, verifica, adauga, dosar, e_plin, tine_minte=True, rez=None):
	"""A text that is actually a channel list (iptv.txt put via FTP or file chosen in web page): its copy in the lists folder,
	put in IPTV. The same text is not taken twice (tine_minte=False in web: user chose the file now)."""
	if rez is None:
		rez = {"adaugate": [], "gresite": 0, "plin": False, "playlist": True, "mesaje": []}
	nume_fisier = os.path.basename(str(fisier or "").replace("\\", "/")) or "iptv.txt"
	if not areFluxuri(text):
		rez["mesaje"].append(_t(T_PLAYLIST) % nume_fisier)
		return rez
	octeti = text.encode("utf-8", "replace")
	semn = amprenta("playlist:" + hashlib.sha256(octeti).hexdigest())
	tinute = citesteTinute(dosar) if tine_minte else []
	if semn in tinute:
		return rez
	cale = _scrieCopie(dosar, numeFisierLista(nume_fisier), octeti=octeti)
	if cale is None:
		rez["mesaje"].append(_t(T_PLAYLIST_PREA_MARE) % nume_fisier)
		return rez
	_adaugaLista(cale, numeLista(nume_fisier), verifica, adauga, rez)
	if tine_minte and not rez["plin"]:
		tinute.append(semn)
		scrieTinute(dosar, tinute)
	_mesajeLista(rez, e_plin)
	return rez


def preiaListe(fisiere, verifica=None, adauga=None, dosar=None, e_plin=None):
	""".m3u / .m3u8 files found by PaznicListe: [(path, copy, stat)]. Each is tried once (semnLista); a list without
	internet addresses is skipped without message. -> {"added", "errors", "full", "playlist", "messages"}."""
	if verifica is None:
		verifica, adauga, dosar, e_plin = _uneltele()
	rez = {"adaugate": [], "gresite": 0, "plin": False, "playlist": True, "mesaje": []}
	tinute = citesteTinute(dosar)
	vechi = set(tinute)
	schimbat = False
	for cale, copiaza, st in fisiere:
		semn = semnLista(cale, st)
		if semn in vechi:
			continue
		try:
			with open(cale, "rb") as f:
				inceput = f.read(CITIRE_PROBA)
		except OSError:
			continue
		tinute.append(semn)
		vechi.add(semn)
		schimbat = True
		if not areFluxuri(inceput.decode("utf-8", "replace")):
			print("[HdsIptvFisier] %s: nicio adresa de internet, sarit" % cale)
			continue
		tinta = cale
		if copiaza:
			tinta = _scrieCopie(dosar, numeFisierLista(cale), sursa=cale)
			if tinta is None:
				rez["mesaje"].append(_t(T_PLAYLIST_PREA_MARE) % os.path.basename(cale))
				continue
		if not _adaugaLista(tinta, numeLista(cale), verifica, adauga, rez):
			# source list is full: file remains untried, maybe a spot frees up until reboot.
			tinute.remove(semn)
			break
	if schimbat:
		scrieTinute(dosar, tinute)
	_mesajeLista(rez, e_plin)
	return rez


def montariLocale(text):
	"""Roots of sticks and disks from /proc/mounts: only under /media/, only local file systems (FS_LOCALE)."""
	rez = []
	for rand in (text or "").splitlines():
		parti = rand.split()
		if len(parti) < 3 or parti[2] not in FS_LOCALE:
			continue
		punct = parti[1].replace("\\040", " ").replace("\\011", "\t").replace("\\012", "\n").replace("\\134", "\\")
		if punct.startswith("/media/") and punct not in rez:
			rez.append(punct)
	return rez


def _citesteMontari():
	try:
		with open("/proc/mounts", "rb") as f:
			return f.read(256 * 1024).decode("utf-8", "replace")
	except OSError:
		return ""


class PaznicListe(object):
	"""Looks at folder time (LOC_FTP, stick roots) and reads them only when changed. copy=True (for a place in temporary
	memory) makes the copy in the lists folder."""

	def __init__(self, locuri=None, montari=None, preia=None, anunta=None, ceas=None):
		# locations: [(folder, copy)] fixed; mounts(): current stick roots.
		self.locuri = list(locuri) if locuri is not None else [(LOC_FTP, False)]
		self.montari = montari or (lambda: montariLocale(_citesteMontari()))
		self.preia = preia or preiaListe
		self.anunta = anunta
		self.ceas = ceas or __import__("time").time
		self.ore = {}

	def fisiereNoi(self):
		"""[(path, copy, stat)] from folders whose time has changed since the last look."""
		import stat as S
		acum = self.ceas()
		rez, ore, vazute = [], {}, set()
		for dosar, copiaza in self.locuri + [(m, False) for m in self.montari()]:
			if dosar in vazute:
				continue
			vazute.add(dosar)
			try:
				st = os.stat(dosar)
			except OSError:
				continue
			# another stick on the same mount location has another device: looked at again.
			ora = (st.st_mtime_ns, st.st_ino, st.st_dev)
			if self.ore.get(dosar) == ora:
				ore[dosar] = ora
				continue
			try:
				nume = sorted(os.listdir(dosar))
			except OSError:
				continue
			din_nou, luate = False, 0
			for n in nume:
				if n.startswith(".") or not n.lower().endswith(EXTENSII_PLAYLIST):
					continue
				cale = os.path.join(dosar, n)
				try:
					stf = os.stat(cale)
				except OSError:
					continue
				if not S.S_ISREG(stf.st_mode):
					continue
				# a file with a time in the future (receiver clock not yet set) is not counted as uploading.
				if 0 <= acum - stf.st_mtime < PROASPAT_S:
					din_nou = True
					continue
				if stf.st_size == 0:
					continue
				rez.append((cale, copiaza, stf))
				luate += 1
				if luate >= MAX_FISIERE_DOSAR:
					break
			if not din_nou:
				ore[dosar] = ora
		# folders missing now (stick removed) are forgotten: upon return they are looked at again.
		self.ore = ore
		return rez

	def verifica(self):
		fisiere = self.fisiereNoi()
		if not fisiere:
			return None
		try:
			rez = self.preia(fisiere)
		except Exception as e:
			print("[HdsIptvFisier] listele de canale: %r" % (e,))
			return None
		if self.anunta and rez["mesaje"]:
			self.anunta(" ".join(rez["mesaje"]))
		return rez


def citesteFisier(cale=CALE):
	"""-> file text (and permissions set to 0600), or None when missing or too large."""
	try:
		st = os.stat(cale)
	except OSError:
		return None
	if st.st_size > MAX_OCTETI:
		print("[HdsIptvFisier] %s are %d octeti, prea mult pentru o lista de adrese" % (cale, st.st_size))
		return None
	try:
		if st.st_mode & 0o077:
			os.chmod(cale, 0o600)
	except OSError:
		pass
	try:
		with open(cale, "rb") as f:
			return f.read(MAX_OCTETI).decode("utf-8", "replace")
	except OSError:
		return None


class Paznic(object):
	"""Looks at file (size and time); reads it only when it has changed."""

	def __init__(self, cale=CALE, preia=None, anunta=None):
		self.cale = cale
		self.preia = preia or (lambda text: preiaText(text, cale))
		self.anunta = anunta
		self.semn = None

	def verifica(self):
		try:
			st = os.stat(self.cale)
			semn = (st.st_size, int(st.st_mtime))
		except OSError:
			self.semn = None
			return None
		if semn == self.semn:
			return None
		self.semn = semn
		text = citesteFisier(self.cale)
		if text is None:
			return None
		try:
			rez = self.preia(text)
		except Exception as e:
			print("[HdsIptvFisier] %s: %r" % (self.cale, e))
			return None
		if rez["mesaje"] and (rez["adaugate"] or rez["gresite"] or rez["plin"] or rez["playlist"]) and self.anunta:
			self.anunta(" ".join(rez["mesaje"]))
		return rez


# ------------------------------------------------------------------ user agreement for found lists (space71, 19.11.2026) The
# interface thread touches only memory here: _requests, _inWork, _refused, _toDo and _done queues (deque, no lock). The disk
# (stat, listdir, start of lists on stick, liste-refuzate.json) is touched only by the background thread _work, one at a time,
# started without waiting. The only write left on the interface thread is fisier-preluat.json after adding an approved list
# (in /etc/enigma2, not on stick), like for every list taken on HEAD; so the file has a single writer.

T_AUTOMAT = N_("Preia automat listele M3U găsite")
T_NOTA_AUTOMAT = N_("Pe Nu, o listă de canale nouă găsită în /etc/enigma2 sau pe un stick așteaptă acordul tău pe televizor sau în pagina IPTV.")
T_ACORD = N_("Am găsit lista de canale %s. O pun în IPTV?")
T_DA = N_("Da, pune-o în IPTV")
T_NU = N_("Nu, las-o pe disc")
T_TARZIU = N_("Mai târziu")
T_TRIMIS = N_("Lista %s se verifică și se pune în IPTV.")
T_REFUZAT = N_("Lista %s rămâne pe disc, fără IPTV.")
T_REZOLVAT = N_("Cererea a fost deja rezolvată.")
T_SCHIMBATA = N_("Lista %s s-a schimbat sau nu mai e acolo. Dacă e tot acolo, o vezi din nou aici în cel mult un minut.")
T_GRESITA = N_("Lista %s nu s-a putut pune în IPTV.")

MAX_CERERI = 50
NUME_REFUZATE = "liste-refuzate.json"
PAS_FIR_MS = 500          # while the background thread works, results are collected at this rate.
PAS_FIR_LUNG_MS = 5000    # after PRIVIRI_REPEDE collections (a stick that does not respond), less often
PRIVIRI_REPEDE = 20

_cereri = {}              # token -> pending request (interface thread only).
_inLucru = {}             # token -> approved request, now verified by thread.
_intrebate = set()        # tokens already asked on TV.
_refuzate = set()         # signs refused in this session (thread writes them to liste-refuzate.json).
_luate = set()            # signs of approved and tried lists in this session (an old search does not request them again).
_uita = [True]            # thread must look at all folders again (switch to No, request set aside).
_intrebareDeschisa = [False]
_deFacut = deque()        # background thread tasks (put only by interface thread).
_gata = deque()           # its results (put by thread, taken only by interface thread).
_fir = [None]
_ceasFir = [None]
_priviri = [0]
_cautaFir = [None]        # PaznicListe of the background thread; the interface thread does not touch it


def optiuneAutomata():
	"""Yes/No setting, like any config.*: saved by the image's usual mechanism."""
	from Components.config import config, ConfigSubsection, ConfigYesNo
	if not hasattr(config, "plugins"):
		config.plugins = ConfigSubsection()
	if not hasattr(config.plugins, "hds_iptv_fisiere"):
		config.plugins.hds_iptv_fisiere = ConfigSubsection()
	if not hasattr(config.plugins.hds_iptv_fisiere, "automat"):
		config.plugins.hds_iptv_fisiere.automat = ConfigYesNo(default=True)
	return config.plugins.hds_iptv_fisiere.automat


def preluareAutomata():
	"""True = behavior from HEAD (and when setting cannot be read)."""
	try:
		return bool(optiuneAutomata().value)
	except Exception:
		return True


def seteazaPreluare(da):
	"""TV and web: value and save() of the element; settings file is written by the usual mechanism."""
	el = optiuneAutomata()
	if el.value != bool(da):
		el.value = bool(da)
	el.save()
	if el.value:
		_cereri.clear()
		_uita[0] = True
	else:
		_cereCautare()


def _idFisier(st):
	return (st.st_size, getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), st.st_ino, st.st_dev)


def _dosar():
	return _uneltele()[2]


def _anunta(text):
	if text:
		_anuntaPeTelevizor(text)


# ---- background thread: does not touch eTimer, config, Notifications or _()

def _citesteRefuzate(dosar):
	try:
		with open(os.path.join(dosar, NUME_REFUZATE), "rb") as f:
			date = json.loads(f.read().decode("utf-8"))
		return [x for x in date if isinstance(x, str)] if isinstance(date, list) else []
	except (OSError, ValueError):
		return []


def _noteazaRefuzat(dosar, semn):
	"""Only on background thread (the only one that reads and writes liste-refuzate.json); atomic write, 0600."""
	refuzate = _citesteRefuzate(dosar)
	if semn in refuzate:
		return
	refuzate = (refuzate + [semn])[-MAX_TINUTE:]
	try:
		if not os.path.isdir(dosar):
			os.makedirs(dosar, 0o700)
		cale = os.path.join(dosar, NUME_REFUZATE)
		fd = os.open(cale + ".nou", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		with os.fdopen(fd, "wb") as f:
			f.write(json.dumps(refuzate).encode("utf-8"))
		os.replace(cale + ".nou", cale)
	except OSError as e:
		print("[HdsIptvFisier] nu am putut tine minte refuzul: %s" % type(e).__name__)


def _cautaInFir(dosar):
	"""New lists from changed folders: [("found", request)]. Writes only liste-refuzate.json (nothing here)."""
	p = _cautaFir[0]
	if p is None:
		p = _cautaFir[0] = PaznicListe()
	tinute = set(citesteTinute(dosar)) | set(_citesteRefuzate(dosar))
	rez = []
	for cale, _copiaza, st in p.fisiereNoi():
		semn = semnLista(cale, st)
		if semn in tinute:
			continue
		try:
			with open(cale, "rb") as f:
				inceput = f.read(CITIRE_PROBA)
		except OSError:
			continue
		if not areFluxuri(inceput.decode("utf-8", "replace")):
			continue
		rez.append(("gasit", {"cale": cale, "nume": numeLista(cale), "semn": semn, "id": _idFisier(st)}))
	return rez


def _verificaInFir(cerere):
	"""Is the approved file still the same (size, time, inode)? -> stat or None."""
	import stat as S
	try:
		st = os.stat(cerere["cale"])
	except OSError:
		return None
	if not S.S_ISREG(st.st_mode) or _idFisier(st) != cerere["id"]:
		return None
	return st


def _lucreaza():
	while True:
		try:
			sarcina = _deFacut.popleft()
		except IndexError:
			return
		try:
			if sarcina[0] == "tic":
				try:
					_paznic.verifica()
					if sarcina[1] and preluareAutomata():
						if _paznicListe is not None:
							_paznicListe.verifica()
					elif not preluareAutomata():
						_gata.extend(_cautaInFir(sarcina[2]))
				finally:
					_ticInCurs[0] = False
			elif sarcina[0] == "cauta":
				_gata.extend(_cautaInFir(sarcina[1]))
			elif sarcina[0] == "verifica":
				_gata.append(("verificat", sarcina[1], _verificaInFir(sarcina[1])))
			elif sarcina[0] == "uita" and _cautaFir[0] is not None:
				_cautaFir[0].ore = {}
			elif sarcina[0] == "refuz":
				_noteazaRefuzat(sarcina[1], sarcina[2])
		except Exception as e:
			print("[HdsIptvFisier] firul listelor: %r" % (e,))
			if sarcina[0] == "verifica":
				_gata.append(("verificat", sarcina[1], None))


# ---- interface thread: memory only (and fisier-preluat.json, as on HEAD)

def _pornesteFir():
	"""Starts the background thread if not alive and the clock that collects its results. Never waits for the thread."""
	f = _fir[0]
	if (f is None or not f.is_alive()) and _deFacut:
		f = threading.Thread(target=_lucreaza, name="HdsIptvListe")
		f.daemon = True
		try:
			f.start()
		except RuntimeError as e:
			print("[HdsIptvFisier] firul listelor nu porneste: %r" % (e,))
			return
		_fir[0] = f
	_priviri[0] = 0
	if _ceasFir[0] is not None:
		_ceasFir[0].start(PAS_FIR_MS, True)


def _culege():
	"""Interface thread clock: takes results; restarts thread if tasks remain."""
	f = _fir[0]
	viu = f is not None and f.is_alive()
	_aplica()
	if not viu:
		if _deFacut:
			_pornesteFir()
		return
	_priviri[0] += 1
	if _ceasFir[0] is not None:
		_ceasFir[0].start(PAS_FIR_MS if _priviri[0] < PRIVIRI_REPEDE else PAS_FIR_LUNG_MS, True)


def _cereCautare():
	"""No, on every tick: a look at the folders, on the thread. As long as the thread is still working (slow stick), another is not requested."""
	f = _fir[0]
	if f is not None and f.is_alive():
		return
	if not _deFacut:
		try:
			dosar = _dosar()
		except Exception as e:
			print("[HdsIptvFisier] dosarul listelor: %r" % (e,))
			return
		if _uita[0]:
			# After Yes or after a set-aside request, the thread is not allowed to skip "unchanged" folders.
			_uita[0] = False
			_deFacut.append(("uita",))
		_deFacut.append(("cauta", dosar))
	_pornesteFir()


def _aplica(unelte=None):
	# The lists approved from this call are noted in fisier-preluat.json only once, at the end (one read, one write, like HEAD).
	de_tinut = {}
	while True:
		try:
			r = _gata.popleft()
		except IndexError:
			break
		try:
			if r[0] == "mesaj":
				_anuntaPeTelevizor(r[1])
			elif r[0] == "gasit":
				_adaugaCerere(r[1])
			elif r[0] == "verificat":
				_dupaVerificare(r[1], r[2], unelte, de_tinut)
		except Exception as e:
			print("[HdsIptvFisier] cererea listei: %r" % (e,))
	for dosar, semne in de_tinut.items():
		_tine(dosar, semne)
	_intreaba()


def _adaugaCerere(c):
	if preluareAutomata():
		_uita[0] = True
		return
	if c["semn"] in _refuzate or c["semn"] in _luate:
		return
	for j, v in list(_cereri.items()) + list(_inLucru.items()):
		if v["semn"] == c["semn"] and v["cale"] != c["cale"]:
			# Same sign in another place (stick and /etc/enigma2): HEAD takes it only once, so the request is also one.
			return
		if v["cale"] == c["cale"]:
			if v["id"] == c["id"]:
				return
			# The changed file is a new request; the old one can no longer be approved.
			_cereri.pop(j, None)
	if len(_cereri) >= MAX_CERERI:
		_uita[0] = True
		return
	c = dict(c, jeton=os.urandom(8).hex())
	_cereri[c["jeton"]] = c


def _tine(dosar, semne):
	"""The signs of the taken lists, added to fisier-preluat.json all at once: one read and at most one write."""
	tinute = citesteTinute(dosar)
	noi = []
	for x in semne:
		# And repetitions from the same batch (same name, size and time in /etc/enigma2 and on the stick): once, in order.
		if x not in tinute and x not in noi:
			noi.append(x)
	if noi:
		scrieTinute(dosar, tinute + noi)


def _dupaVerificare(c, st, unelte=None, de_tinut=None):
	if _inLucru.get(c["jeton"]) is c:
		del _inLucru[c["jeton"]]
	if st is None:
		_anunta(_t(T_SCHIMBATA) % c["nume"])
		_deFacut.append(("uita",))
		_pornesteFir()
		return
	verifica, adauga, dosar, e_plin = unelte or _uneltele()
	rez = {"adaugate": [], "gresite": 0, "plin": False, "playlist": True, "mesaje": []}
	if not _adaugaLista(c["cale"], c["nume"], verifica, adauga, rez):
		# The source list is full: the request remains, as on HEAD the file remains untried.
		_cereri[c["jeton"]] = c
	else:
		_luate.add(c["semn"])
		if de_tinut is None:
			_tine(dosar, [c["semn"]])
		else:
			de_tinut.setdefault(dosar, []).append(c["semn"])
		if rez["gresite"]:
			rez["mesaje"].append(_t(T_GRESITA) % c["nume"])
	_mesajeLista(rez, e_plin)
	_anunta(" ".join(rez["mesaje"]))


def raspunde(jeton, da, unelte=None):
	"""TV and web, on the interface thread. The token is consumed only once (pop); the second response finds out it has been resolved."""
	c = _cereri.pop(jeton, None) if isinstance(jeton, str) else None
	if c is None:
		return {"result": False, "message": _t(T_REZOLVAT)}
	if not da:
		# Memory only here; the thread writes the refusal to liste-refuzate.json.
		_refuzate.add(c["semn"])
		_deFacut.append(("refuz", (unelte or _uneltele())[2], c["semn"]))
		_pornesteFir()
		return {"result": True, "message": _t(T_REFUZAT) % c["nume"]}
	_inLucru[c["jeton"]] = c
	_deFacut.append(("verifica", c))
	_pornesteFir()
	return {"result": True, "message": _t(T_TRIMIS) % c["nume"]}


def stareListe():
	"""What the TV and web page show: the setting and requests, from memory only (list name, without path or address)."""
	automat = preluareAutomata()
	cereri = [] if automat else [{"jeton": j, "nume": c["nume"], "text": _t(T_ACORD) % c["nume"]}
		for j, c in list(_cereri.items())]
	return {"automat": automat, "cereri": cereri, "in_lucru": len(_inLucru)}


def _intreaba():
	"""Only one open question on the TV; each request is asked once (then it remains on the IPTV screen and on the web)."""
	if _intrebareDeschisa[0] or not _cereri or preluareAutomata():
		return
	noi = [c for j, c in list(_cereri.items()) if j not in _intrebate]
	if not noi:
		return
	c = noi[0]
	_intrebate.add(c["jeton"])
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
	except ImportError:
		return

	def raspuns(ales=None):
		_intrebareDeschisa[0] = False
		if ales in ("da", "nu"):
			_anunta(raspunde(c["jeton"], ales == "da")["message"])
		_intreaba()
	_intrebareDeschisa[0] = True
	try:
		Notifications.AddNotificationWithCallback(raspuns, MessageBox, _t(T_ACORD) % c["nume"], type=MessageBox.TYPE_YESNO,
			list=[(_t(T_DA), "da"), (_t(T_NU), "nu"), (_t(T_TARZIU), "tarziu")])
	except Exception as e:
		_intrebareDeschisa[0] = False
		print("[HdsIptvFisier] intrebarea: %r" % (e,))


_paznic = None
_paznicListe = None
_ceas = None
_ticInCurs = [False]


def _anuntaPeTelevizor(text):
	if threading.current_thread() is not threading.main_thread():
		_gata.append(("mesaj", text))
		return
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text=text, type=MessageBox.TYPE_INFO, timeout=10, id="HdsIptvFisier")
	except Exception as e:
		print("[HdsIptvFisier] mesajul: %r" % (e,))


def _tic():
	global _ceas
	if _ceas is not None:
		_ceas.start(PAS_S * 1000, True)
	if _ticInCurs[0]:
		# If the system refused to start the thread, the task remains in the queue.
		if _deFacut and (_fir[0] is None or not _fir[0].is_alive()):
			_pornesteFir()
		return
	try:
		automat = preluareAutomata()
		if automat:
			_cereri.clear()
			_uita[0] = True
		elif _uita[0]:
			_uita[0] = False
			_deFacut.append(("uita",))
		_ticInCurs[0] = True
		_deFacut.append(("tic", automat, _dosar()))
		_pornesteFir()
	except Exception as e:
		_ticInCurs[0] = False
		print("[HdsIptvFisier] listele de canale: %s" % type(e).__name__)


def porneste():
	"""At receiver boot (HdsIptvLucru.porneste), and without sources: a look per minute at the file and the list folders."""
	global _paznic, _paznicListe, _ceas
	if _ceas is not None:
		return
	try:
		from enigma import eTimer
	except ImportError:
		return
	try:
		optiuneAutomata()
	except Exception as e:
		print("[HdsIptvFisier] setarea: %r" % (e,))
	_paznic = Paznic(anunta=_anuntaPeTelevizor)
	_paznicListe = PaznicListe(anunta=_anuntaPeTelevizor)
	_ceasFir[0] = eTimer()
	_ceasFir[0].callback.append(_culege)
	_ceas = eTimer()
	_ceas.callback.append(_tic)
	_ceas.start(PRIMA_S * 1000, True)
