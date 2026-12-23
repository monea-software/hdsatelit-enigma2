# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsOcrModele.py: language models of text recognition from DVB subtitles (tessdata_fast, Apache-2.0): those
# in the image, those downloaded, and those that can be downloaded on demand. A single logic for the TV screen
# (Screens/HdsOcrLimbi.py, from "Subtitle appearance"), web page /ocr-languages
# (Plugins/Extensions/HdsWebControl/ocr_limbi_web.py) and OCR client (Components/HdsOcrSubtitrari.py).
#
# LOCATIONS
#   - /usr/share/hds-ocr/tessdata: models in the image (hds-ocr-modele recipe, only languages with the most DVB
#     subtitles); not deleted from here;
#   - /usr/share/hds-ocr/modele.json: list of downloadable models (size and sha256 of each, fixed tessdata_fast
#     repository commit, address), plus /usr/share/hds-ocr/LICENSE (Apache-2.0 text); hds-ocr-modele-lista
#     package;
#   - a mounted stick or disk (not in RAM, not on internal memory, at least MINIM_MEDIU): <mount>/hds-ocr/tessdata,
#     with <mount>/hds-ocr/LICENSE next to it. This way, models persist after image updates;
#   - without stick or disk with space: /usr/share/hds-ocr/descarcate, only with human consent and only if at least
#     REZERVA_INTERN remain free after download (lost on image update);
#   - /etc/enigma2/hdsatelit/ocr-modele.json: index of models placed on stick or disk (path, size, sha256).
#     Written only on download, deletion, or when a manually copied model is found, never read;
#   - /tmp/hds-ocr-modele (RAM): one link to each model from a stick or disk. The hds-ocr service always receives the
#     same two extra folders (--tessdata-extra: the internal one and this one), so a new model is used without restarting
#     the service, and a removed stick gives "no model", not an error.
#
# THREAD ENIGMA2 does only short things: reads the image folder and the internal one (internal memory), the index and
# /proc/mounts (modeleInstalate) and puts the links in RAM (puneLegaturi). Everything that touches a stick or disk (statvfs,
# searching for manually copied models, writing, deleting) and downloading run on threads; the screen and web page read
# the state kept here (instant, jobs) and ask for it again when needed (cereStare).
#
# DOWNLOAD: from the address in the list (fix commit), one model at a time, to <folder>/.<model>.traineddata.part; the
# file must have the exact size and sha256 from the list, otherwise it is deleted; only then does it receive the real
# name (os.replace), so the service never sees a half-downloaded model. After a download or deletion, generation()
# increments: the OCR client sees the new model on the next page.
#
# PROPOSAL: when the chosen DVB track has a language without a model, but the model can be downloaded, the receiver asks once (proposes):
# "Yes" opens the language list with the download started, "Don't ask again" remembers the language
# (config.subtitles.hds_ocr_fara_intrebare). Remembered languages are visible in the language list and on the web page, from where
# they can be deleted (intreabaDinNou). For a track without a declared language, with the language guessed
# by channel (Components/HdsOcrLimbaGhicita.py), the question starts with "Guessed subtitle language" (propose(model, guessed=True)).
#
# The module imports nothing from enigma2 on load: PC tests provide their paths (Depozit(...)).

from __future__ import absolute_import

import errno
import hashlib
import json
import os
import re
import shutil
import threading
import time
import unicodedata

try:
	from urllib.request import Request, urlopen
except ImportError:
	from urllib2 import Request, urlopen

LISTA = "/usr/share/hds-ocr/modele.json"
LICENTA = "/usr/share/hds-ocr/LICENSE"
DOSAR_IMAGINE = "/usr/share/hds-ocr/tessdata"
DOSAR_INTERN = "/usr/share/hds-ocr/descarcate"
INDEX = "/etc/enigma2/hdsatelit/ocr-modele.json"
# links to models on sticks, in RAM (recreated after every change; service receives them as a folder)
DOSAR_LEGATURI = "/tmp/hds-ocr-modele"
MONTARI = "/proc/mounts"
SYS_BLOCK = "/sys/block"
DOSAR_MEDIU = "hds-ocr/tessdata"
LICENTA_MEDIU = "hds-ocr/LICENSE"
EXT = ".traineddata"

MB = 1000 * 1000                  # decimal units, as in screen texts (marimeText) in
# internal memory, at least this many bytes remain free after download (settings, lists, guide, logs)
REZERVA_INTERN = 250 * MB
# on a stick or disk
REZERVA_MEDIU = 16 * MB
# below this is not a real stick or disk (/media tmpfs has 64 KB), as in Components/HdsStocare.py
MINIM_MEDIU = 64 * MB
TIMP_RETEA_S = 30
BUCATA = 64 * 1024
VARSTA_STARE_S = 30.0
MAX_JSON = 512 * 1024
AGENT = "HDSatelit/1.0 (hds-ocr-modele)"

FS_IN_MEMORIE = ("tmpfs", "ramfs", "devtmpfs", "overlay", "squashfs", "rootfs")
FS_RETEA = ("nfs", "nfs4", "cifs", "smb3", "smbfs", "fuse.sshfs", "autofs", "9p")
# where the receiver mounts sticks and disks (/media/hdd, /media/usb, /run/media/<label>-sda1)
PREFIXE_MEDII = ("/media/", "/run/media/", "/mnt/")

# languages in the image, when the list is missing (hds-ocr-modele recipe, HDS_OCR_IMAGINE)
IMAGINE_IMPLICIT = ("ron", "fra", "pol", "deu", "ces", "hun", "spa", "ita", "eng", "ara")

# state of a model
S_IMAGINE = "imagine"
S_DESCARCAT = "descarcat"
S_LIPSESTE = "lipseste"          # in index, but its stick or disk is not mounted (or the file has disappeared)
S_DE_DESCARCAT = "de_descarcat"
S_ASTEAPTA = "asteapta"
S_MERGE = "se_descarca"
S_STERGE = "se_sterge"
S_EROARE = "eroare"

# type of location where a download goes
L_MEDIU = "mediu"
L_INTERN = "intern"
L_FARA = "fara_loc"


def N_(text):
	"""marker for xgettext (--keyword=N_), no effect; text is translated at use"""
	return text


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def _jurnal(text):
	print("[HdsOcrModele] %s" % text)


# language names (English msgids, as in Components/Language.py and HdsPisteLimbi.LIMBI_MENIU). "Persian (Farsi)" and not
# "Persian": that is an old entry (#~) in several po files, and msgfmt refuses the same msgid twice. Only
# languages whose letters are in the subtitle font (HdsRegular) or the skin's fallback font: Georgian, Armenian, Syriac,
# Azeri (ə), and Tatar (ә ө ү җ ң һ) are missing (the read text would be drawn without letters, worse than the
# channel image).
NUME = {
	"ron": N_("Romanian"), "fra": N_("French"), "pol": N_("Polish"), "deu": N_("German"), "ces": N_("Czech"),
	"hun": N_("Hungarian"), "spa": N_("Spanish"), "ita": N_("Italian"), "eng": N_("English"), "rus": N_("Russian"),
	"tur": N_("Turkish"), "por": N_("Portuguese"), "nld": N_("Dutch"), "slk": N_("Slovakian"),
	"bul": N_("Bulgarian"), "nor": N_("Norwegian"), "ell": N_("Greek"), "srp": N_("Serbian (Cyrillic)"),
	"srp_latn": N_("Serbian (Latin)"), "fin": N_("Finnish"), "swe": N_("Swedish"), "hrv": N_("Croatian"),
	"est": N_("Estonian"), "lit": N_("Lithuanian"), "slv": N_("Slovenian"), "lav": N_("Latvian"),
	"mkd": N_("Macedonian"), "dan": N_("Danish"), "ukr": N_("Ukrainian"), "sqi": N_("Albanian"),
	"cat": N_("Catalan"), "bel": N_("Belarusian"), "bos": N_("Bosnian"), "bre": N_("Breton"),
	"cos": N_("Corsican"), "cym": N_("Welsh"), "eus": N_("Basque"), "fao": N_("Faroese"), "fry": N_("Frisian"),
	"gla": N_("Scottish Gaelic"), "gle": N_("Irish"), "glg": N_("Galician"), "isl": N_("Icelandic"),
	"ltz": N_("Luxembourgish"), "mlt": N_("Maltese"), "oci": N_("Occitan"), "ara": N_("Arabic"),
	"heb": N_("Hebrew"), "fas": N_("Persian (Farsi)"), "kmr": N_("Kurdish"),
}

_TEXT_STARE = {
	S_IMAGINE: N_("în imagine"),
	S_DESCARCAT: N_("descărcat"),
	S_LIPSESTE: N_("lipsește, stickul nu e pus"),
	S_DE_DESCARCAT: N_("de descărcat"),
	S_ASTEAPTA: N_("așteaptă la rând"),
	S_MERGE: N_("se descarcă"),
	S_STERGE: N_("se șterge"),
	S_EROARE: N_("nu s-a descărcat"),
}

# list groups (screen and web page): in image, downloaded, to be downloaded. A language being downloaded remains in its place
# in "to be downloaded" (where OK or the button was pressed) until the download finishes.
GRUPA = {S_IMAGINE: 0, S_DESCARCAT: 1, S_STERGE: 1, S_LIPSESTE: 1, S_MERGE: 2, S_ASTEAPTA: 2, S_EROARE: 2,
	S_DE_DESCARCAT: 2}


def numeModel(model):
	return _t(NUME[model]) if model in NUME else model


def _cheieSortare(text):
	t = unicodedata.normalize("NFKD", u"%s" % text)
	return u"".join(c for c in t if not unicodedata.combining(c)).lower()


def marimeText(octeti):
	"""bytes -> "4.4 MB", "850 KB", "3.1 GB" (decimal units, as in the model list and on sticks; comma)"""
	if octeti is None:
		return u""
	if octeti >= 1000 ** 3:
		return (u"%.1f GB" % (octeti / 1e9)).replace(".", ",")
	if octeti >= 100 * 1000 ** 2:
		return u"%d MB" % int(round(octeti / 1e6))
	if octeti >= 1000 ** 2:
		return (u"%.1f MB" % (octeti / 1e6)).replace(".", ",")
	return u"%d KB" % max(1, int(round(octeti / 1000.0)))


_OCTAL = re.compile(br"\\([0-7]{3})")


def _decodeazaMontare(cale):
	"""path from /proc/mounts (bytes) with sequences \\ooo (space, tab, backslash, UTF-8 letters of a label
	with diacritics) replaced by bytes, then read as UTF-8"""
	return _OCTAL.sub(lambda m: bytes(bytearray((int(m.group(1), 8),))), cale).decode("utf-8", "replace")


def _citesteJson(cale, maxim=MAX_JSON):
	try:
		with open(cale, "rb") as f:
			date = f.read(maxim + 1)
	except (IOError, OSError):
		return None
	if len(date) > maxim:
		return None
	try:
		return json.loads(date.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return None


def _scrieJson(cale, obiect):
	"""writing via .new + os.replace (a half-written file never remains)"""
	d = os.path.dirname(cale)
	if d and not os.path.isdir(d):
		os.makedirs(d)
	tmp = cale + ".nou"
	with open(tmp, "wb") as f:
		f.write(json.dumps(obiect, ensure_ascii=True, indent=1, sort_keys=True).encode("ascii"))
		f.flush()
		os.fsync(f.fileno())
	os.replace(tmp, cale)


def _semn(cale):
	try:
		st = os.stat(cale)
	except OSError:
		return None
	return (st.st_mtime, st.st_size)


def _modeleDinDosar(dosar):
	try:
		return [f[:-len(EXT)] for f in os.listdir(dosar) if f.endswith(EXT) and not f.startswith(".")]
	except OSError:
		return []


class Oprita(Exception):
	pass


class EroareDescarcare(Exception):
	pass


class _Lucrare(object):
	"""a download or a deletion (state read by screen and web page; written by the worker thread)"""

	def __init__(self, model, fel, intern=False):
		self.model = model
		self.fel = fel                  # "download" or "delete"
		self.intern = intern            # the user said yes to internal memory
		self.stare = "asteapta"         # waiting, running, done, error, stopped
		self.primiti = 0
		self.total = 0
		self.mesaj = u""
		self.loc = u""
		self.oprita = False
		self.cand = time.time()

	def dict(self):
		return {"model": self.model, "fel": self.fel, "stare": self.stare, "primiti": self.primiti,
			"total": self.total, "procent": int(self.primiti * 100 / self.total) if self.total else 0,
			"mesaj": self.mesaj, "loc": self.loc}


class Depozit(object):
	"""models on the receiver; paths can change for tests"""

	def __init__(self, lista=LISTA, licenta=LICENTA, dosar_imagine=DOSAR_IMAGINE, dosar_intern=DOSAR_INTERN,
			index=INDEX, montari=MONTARI, sys_block=SYS_BLOCK, dosar_legaturi=DOSAR_LEGATURI, deschide=None,
			ceas=time.time):
		self.cale_lista, self.licenta = lista, licenta
		self.dosar_imagine, self.dosar_intern = dosar_imagine, dosar_intern
		self.dosar_legaturi = dosar_legaturi
		# free space and root device (PC tests provide others)
		self.statvfs = getattr(os, "statvfs", None)
		self.devRadacina = lambda: os.stat("/").st_dev
		self.prefixe = PREFIXE_MEDII
		self.cale_index, self.cale_montari, self.sys_block = index, montari, sys_block
		self.deschide = deschide or self._deschide
		self.acum = ceas
		self.lacat = threading.RLock()
		self._lista = (None, None)             # (semn, date)
		self._index = (None, None)
		self._generatie = 0
		self._inst = None                       # last state read on the thread
		self._fir_stare = None
		self._lucrari = {}                      # model -> _Task (the newest)
		self._coada = []
		self._fir_lucru = None

	# ---------------------------------------------------------------- list and index (small files, internal memory)
	def lista(self):
		"""modele.json from the image (kept while unchanged), or {} if missing"""
		semn = _semn(self.cale_lista)
		with self.lacat:
			if self._lista[0] == semn and self._lista[1] is not None:
				return self._lista[1]
		d = _citesteJson(self.cale_lista) if semn else None
		if not isinstance(d, dict) or d.get("format") != 1 or not isinstance(d.get("modele"), dict):
			d = {}
		with self.lacat:
			self._lista = (semn, d)
		return d

	def descarcabile(self):
		"""{model: {"size", "sha256"}} from the list, only known languages"""
		return dict((m, v) for m, v in (self.lista().get("modele") or {}).items()
			if re.fullmatch(r"[a-z]{3}(?:_[a-z]{3,4}){0,2}", m) and isinstance(v, dict) and isinstance(v.get("marime"), int) and len(v.get("sha256") or "") == 64)

	def inImagineDupaLista(self):
		return tuple(self.lista().get("in_imagine") or IMAGINE_IMPLICIT)

	def adresa(self, model):
		a = (self.lista().get("modele", {}).get(model) or {}).get("adresa") or self.lista().get("adresa") or ""
		return a.replace("{model}", model) if "{model}" in a else ""

	def index(self):
		semn = _semn(self.cale_index)
		with self.lacat:
			if self._index[0] == semn and self._index[1] is not None:
				return self._index[1]
		d = _citesteJson(self.cale_index) if semn else None
		if not isinstance(d, dict) or not isinstance(d.get("modele"), dict):
			d = {"format": 1, "modele": {}}
		with self.lacat:
			self._index = (semn, d)
		return d

	def _scrieIndex(self, modele):
		with self.lacat:
			d = {"format": 1, "modele": modele}
			_scrieJson(self.cale_index, d)
			self._index = (_semn(self.cale_index), d)

	def generatie(self):
		"""increases after every model change (download, deletion, model found on a stick)"""
		return self._generatie

	def _schimbat(self):
		with self.lacat:
			self._generatie += 1

	# ---------------------------------------------------------------- mounts (only /proc/mounts)
	def montari(self):
		rez = []
		try:
			with open(self.cale_montari, "rb") as f:
				for linie in f.read(256 * 1024).splitlines():
					p = linie.split()
					if len(p) >= 3:
						rez.append((_decodeazaMontare(p[1]), p[2].decode("utf-8", "replace"),
							p[0].decode("utf-8", "replace")))
		except (IOError, OSError):
			pass
		return rez

	def candidate(self, montari=None):
		"""mounts that can be a stick or disk: a /dev/... device, under /media, /run/media or /mnt, not root,
		not in RAM, not on network"""
		montari = self.montari() if montari is None else montari
		radacina = [d for p, f, d in montari if p == "/"]
		rez = []
		for punct, fel, disp in montari:
			if not disp.startswith("/dev/") or fel in FS_IN_MEMORIE or fel in FS_RETEA:
				continue
			if not punct.startswith(self.prefixe):
				continue
			if disp in radacina:
				continue
			if punct not in [c[0] for c in rez]:
				rez.append((punct, fel, disp))
		return rez

	# ---------------------------------------------------------------- on thread enigma2: what models are, where
	def modeleInstalate(self):
		"""{model: (folder, location)} with location "image", "internal", or "media". Only the image folder and the internal one are
		read; models on stick or disk come from the index when their mount is present (without any access to the stick)."""
		rez = {}
		for m in _modeleDinDosar(self.dosar_imagine):
			rez[m] = (self.dosar_imagine, S_IMAGINE)
		for m in _modeleDinDosar(self.dosar_intern):
			rez.setdefault(m, (self.dosar_intern, L_INTERN))
		puncte = set(p for p, f, d in self.candidate())
		for m, e in (self.index().get("modele") or {}).items():
			if isinstance(e, dict) and e.get("punct") in puncte and e.get("cale"):
				rez.setdefault(m, (os.path.dirname(e["cale"]), L_MEDIU))
		return rez

	def dosareServiciu(self):
		"""folders given to the service with --tessdata-extra, always the same (service does not need to be restarted
		when a model appears): internal memory and the link folder in RAM to models on sticks (puneLegaturi)"""
		return [self.dosar_intern, self.dosar_legaturi]

	def puneLegaturi(self, instalate=None):
		"""In the link folder (RAM, /tmp): one link to each model on a stick or disk; old links are
		removed. A link to a removed stick leads nowhere, and the service responds "no model". Returns
		linked models."""
		instalate = self.modeleInstalate() if instalate is None else instalate
		dorite = dict((m + EXT, os.path.join(d, m + EXT)) for m, (d, loc) in instalate.items() if loc == L_MEDIU)
		d = self.dosar_legaturi
		try:
			if not os.path.isdir(d):
				os.makedirs(d)
			for nume in os.listdir(d):
				cale = os.path.join(d, nume)
				if nume not in dorite or not os.path.islink(cale) or os.readlink(cale) != dorite[nume]:
					try:
						os.remove(cale)
					except OSError:
						pass
			for nume, tinta in dorite.items():
				cale = os.path.join(d, nume)
				if not os.path.islink(cale):
					os.symlink(tinta, cale)
		except (OSError, NotImplementedError, AttributeError) as e:
			_jurnal("legaturile modelelor: %s" % e)
		return sorted(m[:-len(EXT)] for m in dorite)

	def textScurt(self):
		"""value of the row from "Subtitle appearance": "8 in image, 2 downloaded\""""
		inst = self.modeleInstalate()
		imagine = len([m for m, (d, l) in inst.items() if l == S_IMAGINE])
		desc = len(inst) - imagine
		if not desc:
			return _t("%d în imagine") % imagine
		if desc == 1:
			return _t("%d în imagine, una descărcată") % imagine
		return _t("%d în imagine, %d descărcate") % (imagine, desc)

	# ---------------------------------------------------------------- status (on thread)
	def cereStare(self, din_nou=False):
		"""(instant or None, se_citeste): last status of sticks and models; starts reading on thread when it is
		old, missing, or requested again. On thread enigma2 nothing is awaited."""
		with self.lacat:
			inst = self._inst
			proaspat = inst is not None and self.acum() - inst["cand"] < VARSTA_STARE_S
			if (din_nou or not proaspat) and self._fir_stare is None:
				self._fir_stare = threading.Thread(target=self._citesteStarea, name="HdsOcrModele-stare")
				self._fir_stare.daemon = True
				self._fir_stare.start()
			return inst, self._fir_stare is not None

	def instantaneu(self):
		with self.lacat:
			return self._inst

	def _citesteStarea(self):
		try:
			inst = self.scaneaza()
		except Exception as e:
			_jurnal("starea nu se poate citi: %s" % e)
			inst = None
		with self.lacat:
			if inst is not None:
				self._inst = inst
			self._fir_stare = None

	def _mediu(self, punct, fel, disp, dev_radacina):
		"""a stick or disk: free, total, writable, removable; None if not a real one"""
		try:
			if not os.path.isdir(punct) or os.stat(punct).st_dev == dev_radacina:
				return None
			s = self.statvfs(punct)
		except (OSError, AttributeError, TypeError):
			return None
		total = s.f_blocks * s.f_frsize
		if total < MINIM_MEDIU:
			return None
		baza = os.path.basename(disp)
		while baza and baza[-1].isdigit() and not os.path.isdir(os.path.join(self.sys_block, baza)):
			baza = baza[:-1]
		if baza.endswith("p") and not os.path.isdir(os.path.join(self.sys_block, baza)):
			baza = baza[:-1]
		stick = False
		try:
			with open(os.path.join(self.sys_block, baza, "removable"), encoding="ascii", errors="replace") as f:
				stick = f.read(4).strip() == "1"
		except (IOError, OSError):
			stick = disp.startswith("/dev/mmcblk")
		return {"punct": punct, "fel": fel, "dispozitiv": disp, "liber": s.f_bavail * s.f_frsize, "total": total,
			"scriere": os.access(punct, os.W_OK), "stick": stick,
			"dosar": os.path.join(punct, DOSAR_MEDIU), "are_modele": os.path.isdir(os.path.join(punct, DOSAR_MEDIU))}

	def scaneaza(self):
		"""On thread: sticks and disks, free space, models from the index (if any remain), and models manually copied to
		a stick (size and sha256 from the list; added to index). Returns the instant. A
		model already in the index on a mounted medium (with the file there) is not verified again and is not moved, even
		if a copy exists on another medium: the index on internal memory is not rewritten on every scan. When the
		scan changes something, its changes are applied over the re-read index under lock, so a download finished
		during the scan remains in it."""
		try:
			dev_radacina = self.devRadacina()
		except OSError:
			dev_radacina = None
		medii = []
		for punct, fel, disp in self.candidate():
			m = self._mediu(punct, fel, disp, dev_radacina)
			if m is not None and m["punct"] not in [x["punct"] for x in medii]:
				medii.append(m)
		try:
			s = self.statvfs(self.dosar_intern if os.path.isdir(self.dosar_intern) else os.path.dirname(self.dosar_intern))
			intern_liber = s.f_bavail * s.f_frsize
		except (OSError, AttributeError, TypeError):
			intern_liber = 0
		desc = self.descarcabile()
		idx = dict((m, dict(e)) for m, e in (self.index().get("modele") or {}).items() if isinstance(e, dict))
		puncte = set(x["punct"] for x in medii)
		lipsa = []
		scoase = {}             # model -> index entry whose file is no longer on the mounted medium
		gasite = {}             # model -> new entry (manually copied, or found on a medium other than the removed one)
		for m, e in idx.items():
			if e.get("punct") not in puncte:
				lipsa.append(m)
			elif not os.path.isfile(e.get("cale") or ""):
				scoase[m] = e
		self._curataParti([x["dosar"] for x in medii if x["are_modele"]] + [self.dosar_intern])
		for x in medii:
			if not x["are_modele"]:
				continue
			for m in _modeleDinDosar(x["dosar"]):
				if m not in desc or m in gasite:
					continue
				e = idx.get(m)
				if e is not None and m not in scoase and e.get("punct") in puncte:
					continue
				cale = os.path.join(x["dosar"], m + EXT)
				try:
					if os.path.getsize(cale) != desc[m]["marime"] or _sha256(cale) != desc[m]["sha256"]:
						continue
				except (IOError, OSError):
					continue
				gasite[m] = {"cale": cale, "punct": x["punct"], "marime": desc[m]["marime"], "sha256": desc[m]["sha256"],
					"cand": int(self.acum())}
		if scoase or gasite:
			with self.lacat:
				nou = dict((m, dict(e)) for m, e in (self.index().get("modele") or {}).items() if isinstance(e, dict))
				for m, e in scoase.items():
					if nou.get(m) == e:
						del nou[m]
				for m, e in gasite.items():
					if nou.get(m) is None or nou.get(m) == idx.get(m):
						nou[m] = e
				try:
					self._scrieIndex(nou)
				except (IOError, OSError) as e:
					_jurnal("indexul nu se poate scrie: %s" % e)
			self._schimbat()
		lipsa = [m for m in lipsa if m not in gasite]
		return {"cand": self.acum(), "medii": medii, "intern_liber": intern_liber, "lipsa": sorted(lipsa)}

	def _curataParti(self, dosare):
		"""deletes .<model>.traineddata.part left over from an interrupted download (power, stick removed), except for the
		current download"""
		with self.lacat:
			in_lucru = set("." + l.model + EXT + ".part" for l in self._lucrari.values() if l.stare in ("asteapta", "merge"))
		for d in dosare:
			try:
				nume = [f for f in os.listdir(d) if f.startswith(".") and f.endswith(EXT + ".part")]
			except OSError:
				continue
			for f in nume:
				if f not in in_lucru:
					try:
						os.remove(os.path.join(d, f))
					except OSError:
						pass

	# ---------------------------------------------------------------- where a download goes
	def plan(self, marime, inst=None):
		"""{"type": medium | internal | fara_loc, "folder", "point", "free", "stick", "text"} for a `marime` model.
		First the stick or disk that already has models, then the one with the most space; internal memory only if
		none is suitable (then the download asks for human consent)."""
		inst = inst if inst is not None else self.instantaneu()
		if inst is None:
			return None
		medii = sorted([x for x in inst["medii"] if x["scriere"]], key=lambda x: (not x["are_modele"], -x["liber"]))
		for x in medii:
			if x["liber"] >= marime + REZERVA_MEDIU:
				return {"fel": L_MEDIU, "dosar": x["dosar"], "punct": x["punct"], "liber": x["liber"], "stick": x["stick"],
					"text": textLoc(L_MEDIU, x["liber"], x["stick"])}
		if inst["intern_liber"] - marime >= REZERVA_INTERN:
			return {"fel": L_INTERN, "dosar": self.dosar_intern, "punct": "", "liber": inst["intern_liber"],
				"stick": False, "text": textLoc(L_INTERN, inst["intern_liber"]), "medii": len(inst["medii"])}
		return {"fel": L_FARA, "dosar": "", "punct": "", "liber": inst["intern_liber"], "stick": False,
			"text": _t("Nu e loc: niciun stick sau disc cu loc liber, iar în memoria internă ar rămâne sub %s.")
			% marimeText(REZERVA_INTERN), "medii": len(inst["medii"])}

	# ---------------------------------------------------------------- rows (screen and web page)
	def _felMediu(self, model, idx, inst):
		""""stick" or "disk" for a model on a medium (by /sys/block/<disk>/removable, read at scan); ""
		when not yet known"""
		punct = (idx.get(model) or {}).get("punct") if isinstance(idx.get(model), dict) else None
		for x in (inst or {}).get("medii") or []:
			if punct and x.get("punct") == punct:
				return "stick" if x.get("stick") else "disc"
		return ""

	def randuri(self, inst=None):
		"""All languages: those in the image, those downloaded, those being downloaded, then the others, each group by
		name. Each row: model, name, size, marime_text, status, stare_text, location, medium (stick, disk), percentage,
		detail."""
		inst = inst if inst is not None else self.instantaneu()
		instalate = self.modeleInstalate()
		desc = self.descarcabile()
		idx = self.index().get("modele") or {}
		lucrari = self.lucrari()
		lipsa = set(inst["lipsa"]) if inst else set()
		rez = []
		for m in set(desc) | set(instalate):
			marime = (desc.get(m) or {}).get("marime")
			if marime is None and m in instalate:
				try:
					marime = os.path.getsize(os.path.join(instalate[m][0], m + EXT)) if instalate[m][1] != L_MEDIU else None
				except OSError:
					marime = None
			l = lucrari.get(m)
			loc = u""
			mediu = u""
			procent = None
			if m in instalate and instalate[m][1] == S_IMAGINE:
				stare = S_IMAGINE
			elif l is not None and l["stare"] in ("asteapta", "merge"):
				stare = {("descarcare", "asteapta"): S_ASTEAPTA, ("descarcare", "merge"): S_MERGE}.get(
					(l["fel"], l["stare"]), S_STERGE)
				procent = l["procent"] if l["fel"] == "descarcare" else None
			elif m in instalate:
				stare = S_DESCARCAT
				loc = L_INTERN if instalate[m][1] == L_INTERN else L_MEDIU
				if loc == L_MEDIU:
					mediu = self._felMediu(m, idx, inst)
			elif m in idx and m in lipsa:
				stare = S_LIPSESTE
			elif l is not None and l["stare"] == "eroare" and l["fel"] == "descarcare":
				stare = S_EROARE
			else:
				stare = S_DE_DESCARCAT
			rez.append({"model": m, "nume": numeModel(m), "marime": marime, "marime_text": marimeText(marime),
				"stare": stare, "stare_text": textStare(stare, loc, procent, mediu), "loc": loc, "mediu": mediu,
				"procent": procent, "descarcabil": m in desc, "mesaj": (l or {}).get("mesaj") or u"",
				"detaliu": self.detaliu(m, stare, marime, loc, l, inst, mediu)})
		rez.sort(key=lambda r: (GRUPA.get(r["stare"], 3), _cheieSortare(r["nume"])))
		return rez

	def detaliu(self, m, stare, marime, loc, lucrare, inst, mediu=u""):
		"""text below the list for the chosen row (same on web page)"""
		nume = numeModel(m)
		if stare == S_IMAGINE:
			return _t("%s: modelul e în imagine și merge fără descărcare.") % nume
		if stare == S_DESCARCAT:
			if loc == L_MEDIU and mediu == "stick":
				return _t("%s: modelul (%s) e descărcat pe stick. OK îl șterge.") % (nume, marimeText(marime))
			if loc == L_MEDIU and mediu == "disc":
				return _t("%s: modelul (%s) e descărcat pe disc. OK îl șterge.") % (nume, marimeText(marime))
			if loc == L_MEDIU:
				return _t("%s: modelul (%s) e descărcat pe stick sau disc. OK îl șterge.") % (nume, marimeText(marime))
			return _t("%s: modelul (%s) e descărcat în memoria internă. OK îl șterge.") % (nume, marimeText(marime))
		if stare in (S_MERGE, S_ASTEAPTA):
			return _t("%s: se descarcă modelul (%s). OK oprește descărcarea.") % (nume, marimeText(marime))
		if stare == S_STERGE:
			return _t("%s: modelul se șterge.") % nume
		if stare == S_LIPSESTE:
			return _t("%s: modelul e pe un stick sau disc care nu e pus acum. Pune-l la loc, sau apasă OK: îl descarci "
				"din nou sau îl scoți din listă.") % nume
		p = self.plan(marime or 0, inst)
		inceput = u""
		if stare == S_EROARE and lucrare is not None and lucrare.get("mesaj"):
			inceput = lucrare["mesaj"] + u" "
		if p is None:
			return inceput + _t("%s: modelul are %s. Se caută locul pentru el.") % (nume, marimeText(marime))
		if p["fel"] == L_FARA:
			return inceput + p["text"]
		return inceput + _t("%s: modelul are %s. OK îl descarcă %s.") % (nume, marimeText(marime), p["text"])

	# ---------------------------------------------------------------- download and delete
	def lucrari(self):
		with self.lacat:
			return dict((m, l.dict()) for m, l in self._lucrari.items())

	def inLucru(self):
		with self.lacat:
			return any(l.stare in ("asteapta", "merge") for l in self._lucrari.values())

	def descarca(self, model, intern=False):
		"""Starts download (on thread). {"result", "message", "cere_intern", "question"}: when the only space is internal memory
		and the human hasn't said yes yet, it starts nothing and returns the question (with free space)."""
		desc = self.descarcabile()
		nume = numeModel(model)
		if model not in desc:
			return {"result": False, "message": _t("Limba aceasta nu se poate descărca.")}
		if model in self.modeleInstalate():
			return {"result": False, "message": _t("%s: modelul e deja pe receptor.") % nume}
		with self.lacat:
			l = self._lucrari.get(model)
			if l is not None and l.stare in ("asteapta", "merge"):
				return {"result": True, "message": _t("%s: modelul se descarcă deja.") % nume}
		inst, _se_citeste = self.cereStare()
		p = self.plan(desc[model]["marime"], inst)
		if p is None:
			return {"result": False, "asteapta": True, "message": _t("Se caută un stick sau un disc. Încearcă din nou "
				"peste o clipă.")}
		if p["fel"] == L_FARA:
			return {"result": False, "message": p["text"]}
		if p["fel"] == L_INTERN and not intern:
			return {"result": False, "cere_intern": True, "message": u"", "intrebare": textIntrebareIntern(model,
				desc[model]["marime"], p["liber"], p.get("medii", 0))}
		l = _Lucrare(model, "descarcare", intern=intern)
		l.total = desc[model]["marime"]
		l.loc = p["text"]
		self._pune(l)
		return {"result": True, "message": _t("%s: modelul se descarcă %s.") % (nume, p["text"])}

	def sterge(self, model):
		inst = self.modeleInstalate()
		nume = numeModel(model)
		if model not in inst:
			idx = self.index().get("modele") or {}
			if model in idx:
				m2 = dict(idx)
				del m2[model]
				try:
					self._scrieIndex(m2)
				except (IOError, OSError):
					pass
				self._schimbat()
				return {"result": True, "message": _t("%s: modelul a ieșit din listă.") % nume}
			return {"result": False, "message": _t("%s: modelul nu e descărcat.") % nume}
		if inst[model][1] == S_IMAGINE:
			return {"result": False, "message": _t("Modelele din imagine nu se șterg.")}
		with self.lacat:
			l = self._lucrari.get(model)
			if l is not None and l.stare in ("asteapta", "merge"):
				return {"result": False, "message": _t("%s: modelul e în lucru acum.") % nume}
		self._pune(_Lucrare(model, "stergere"))
		return {"result": True, "message": _t("%s: modelul se șterge.") % nume}

	def opreste(self, model):
		with self.lacat:
			l = self._lucrari.get(model)
			if l is not None and l.fel == "descarcare" and l.stare == "gata":
				# download finished while the prompt was open
				return {"result": False, "message": _t("%s: modelul s-a descărcat deja.") % numeModel(model)}
			if l is None or l.fel != "descarcare" or l.stare not in ("asteapta", "merge"):
				return {"result": False, "message": _t("%s: nicio descărcare nu merge.") % numeModel(model)}
			l.oprita = True
			if l.stare == "asteapta":
				l.stare = "oprita"
				if l in self._coada:
					self._coada.remove(l)
		return {"result": True, "message": _t("Descărcarea se oprește.")}

	def _pune(self, lucrare):
		with self.lacat:
			self._lucrari[lucrare.model] = lucrare
			self._coada.append(lucrare)
			if self._fir_lucru is None:
				self._fir_lucru = threading.Thread(target=self._lucreaza, name="HdsOcrModele-lucru")
				self._fir_lucru.daemon = True
				self._fir_lucru.start()

	def _lucreaza(self):
		while True:
			with self.lacat:
				if not self._coada:
					self._fir_lucru = None
					return
				l = self._coada.pop(0)
				if l.oprita:
					continue
				l.stare = "merge"
			try:
				if l.fel == "descarcare":
					self._descarca(l)
				else:
					self._sterge(l)
				l.stare = "gata"
			except Oprita:
				l.stare = "oprita"
				l.mesaj = _t("Descărcarea a fost oprită.")
			except Exception as e:
				l.stare = "eroare"
				l.mesaj = e.args[0] if isinstance(e, EroareDescarcare) else _t("Eroare: %s.") % e
				_jurnal("%s %s: %s" % (l.fel, l.model, e))
			self._schimbat()
			try:
				inst = self.scaneaza()
				with self.lacat:
					self._inst = inst
			except Exception as e:
				_jurnal("starea dupa %s: %s" % (l.fel, e))

	def _deschide(self, adresa):
		cerere = Request(adresa)
		cerere.add_header("User-Agent", AGENT)
		return urlopen(cerere, timeout=TIMP_RETEA_S)

	def _descarca(self, l):
		desc = self.descarcabile()[l.model]
		inst = self.scaneaza()
		with self.lacat:
			self._inst = inst
		if l.model in self.modeleInstalate():
			# the scan above found it on a stick (manually copied, or on a stick moved to another port)
			l.mesaj = _t("%s: modelul e deja pe receptor.") % numeModel(l.model)
			return
		p = self.plan(desc["marime"], inst)
		if p["fel"] == L_FARA or (p["fel"] == L_INTERN and not l.intern):
			raise EroareDescarcare(p["text"] if p["fel"] == L_FARA else _t("Stickul sau discul nu mai e pus."))
		adresa = self.adresa(l.model)
		if not adresa:
			raise EroareDescarcare(_t("Lista modelelor nu are adresa de descărcare."))
		l.loc = p["text"]
		dosar = p["dosar"]
		try:
			if not os.path.isdir(dosar):
				os.makedirs(dosar)
		except OSError as e:
			raise EroareDescarcare(_t("Nu pot crea dosarul modelelor: %s.") % (e.strerror or e))
		final = os.path.join(dosar, l.model + EXT)
		parte = os.path.join(dosar, "." + l.model + EXT + ".part")
		h = hashlib.sha256()
		l.primiti = 0
		try:
			try:
				r = self.deschide(adresa)
			except Exception as e:
				_jurnal("descarcarea %s, cererea: %r" % (l.model, e))
				raise EroareDescarcare(_ceasScurt(e) or _t("Modelul nu se poate descărca: %s.") % _scurtEroare(e))
			try:
				with open(parte, "wb") as f:
					while True:
						if l.oprita:
							raise Oprita()
						try:
							bucata = r.read(BUCATA)
						except Exception as e:
							_jurnal("descarcarea %s, citirea: %r" % (l.model, e))
							raise EroareDescarcare(_t("Descărcarea s-a întrerupt: %s.") % _scurtEroare(e))
						if not bucata:
							break
						l.primiti += len(bucata)
						if l.primiti > desc["marime"]:
							raise EroareDescarcare(_t("Fișierul primit e mai mare decât cel din listă. Nu a fost păstrat."))
						h.update(bucata)
						try:
							f.write(bucata)
						except (IOError, OSError) as e:
							raise EroareDescarcare(_t("Nu pot scrie %s: %s.") % (p["text"], e.strerror or e))
					f.flush()
					os.fsync(f.fileno())
			finally:
				try:
					r.close()
				except Exception:
					pass
			if l.primiti != desc["marime"] or h.hexdigest() != desc["sha256"]:
				raise EroareDescarcare(_t("Fișierul primit nu e cel din listă (sha256). Nu a fost păstrat."))
			os.replace(parte, final)
		except BaseException:
			try:
				os.remove(parte)
			except OSError:
				pass
			raise
		if p["fel"] == L_MEDIU:
			lic = os.path.join(p["punct"], LICENTA_MEDIU)
			if not os.path.exists(lic) and os.path.isfile(self.licenta):
				try:
					shutil.copyfile(self.licenta, lic)
				except (IOError, OSError) as e:
					_jurnal("licenta nu se poate copia: %s" % e)
			with self.lacat:
				idx = dict(self.index().get("modele") or {})
				idx[l.model] = {"cale": final, "punct": p["punct"], "marime": desc["marime"], "sha256": desc["sha256"],
					"cand": int(self.acum())}
				try:
					self._scrieIndex(idx)
				except (IOError, OSError) as e:
					_jurnal("indexul nu se poate scrie: %s" % e)
		l.mesaj = _t("%s: modelul e descărcat.") % numeModel(l.model)
		_jurnal("%s descarcat in %s (%d octeti)" % (l.model, dosar, l.primiti))

	def _sterge(self, l):
		inst = self.modeleInstalate()
		if l.model not in inst or inst[l.model][1] == S_IMAGINE:
			return
		cale = os.path.join(inst[l.model][0], l.model + EXT)
		try:
			os.remove(cale)
		except OSError as e:
			if e.errno != errno.ENOENT:
				raise EroareDescarcare(_t("Modelul nu se poate șterge: %s.") % (e.strerror or e))
		with self.lacat:
			idx = dict(self.index().get("modele") or {})
			if l.model in idx:
				del idx[l.model]
				try:
					self._scrieIndex(idx)
				except (IOError, OSError) as e:
					_jurnal("indexul nu se poate scrie: %s" % e)
		l.mesaj = _t("%s: modelul e șters.") % numeModel(l.model)

	# ---------------------------------------------------------------- the licenses
	def licenteDescarcate(self):
		"""Models downloaded after image construction, for the "Licenses" screen: name, file, license (Apache-2.0),
		source (fixed commit), and license text path."""
		lista = self.lista()
		rez = []
		for m, (d, loc) in sorted(self.modeleInstalate().items()):
			if loc == S_IMAGINE:
				continue
			rez.append({"model": m, "nume": numeModel(m), "fisier": os.path.join(d, m + EXT),
				"licenta": lista.get("licenta") or "Apache-2.0", "commit": lista.get("commit") or "",
				"sursa": self.adresa(m), "text": self.licenta})
		return rez


def _sha256(cale):
	h = hashlib.sha256()
	with open(cale, "rb") as f:
		for bucata in iter(lambda: f.read(1 << 20), b""):
			h.update(bucata)
	return h.hexdigest()


def _ceasScurt(e):
	"""A "clock is behind" row (Components/HdsCeasHttps.py) when the server certificate fails due to the receiver's
	clock, otherwise None (and the usual message remains, _scurtEroare)."""
	try:
		from Components import HdsCeasHttps
		return HdsCeasHttps.scurt(e)
	except Exception:
		return None


def _scurtEroare(e):
	"""a short phrase for the user based on the network error type; raw exception text goes only to the log. The function
	uses no module names (imports are here, and _ comes from builtins, as in all enigma2; xgettext takes texts
	from _())."""
	import errno as er
	import socket as so
	try:
		import ssl as sl
	except ImportError:
		sl = None
	try:
		_
	except NameError:
		return u"eroare de rețea"
	cod = getattr(e, "code", None)
	if isinstance(cod, int) and hasattr(e, "headers"):
		return _("serverul a refuzat cererea (HTTP %d)") % cod
	c = getattr(e, "reason", None)
	c = c if isinstance(c, BaseException) else e
	if isinstance(c, so.timeout) or "timed out" in (u"%s" % (c,)):
		return _("serverul modelelor nu răspunde la timp")
	if isinstance(c, so.gaierror):
		return _("nu găsesc serverul modelelor; verifică legătura la internet")
	if sl is not None and ("CERTIFICATE_VERIFY_FAILED" in (u"%s" % (c,)) or isinstance(c, getattr(sl,
			"SSLCertVerificationError", ()))):
		return _("certificatul serverului nu se poate verifica; verifică ora receptorului")
	if sl is not None and isinstance(c, sl.SSLError):
		return _("legătura sigură cu serverul nu merge")
	n = getattr(c, "errno", None)
	if isinstance(c, ConnectionRefusedError) or n == er.ECONNREFUSED:
		return _("serverul modelelor nu răspunde (legătura e refuzată)")
	if n in (er.ENETUNREACH, er.EHOSTUNREACH, getattr(er, "ENETDOWN", -1)):
		return _("receptorul nu are legătură la internet")
	if isinstance(c, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
		return _("legătura s-a întrerupt")
	return _("eroare de rețea")


def textStare(stare, loc=u"", procent=None, mediu=u""):
	if stare == S_DESCARCAT:
		if loc != L_MEDIU:
			return _t("descărcat, în memoria internă")
		if mediu == "stick":
			return _t("descărcat, pe stick")
		if mediu == "disc":
			return _t("descărcat, pe disc")
		return _t("descărcat, pe stick sau disc")
	if stare == S_MERGE and procent is not None:
		return _t("se descarcă, %d%%") % procent
	return _t(_TEXT_STARE.get(stare, stare))


def textLoc(fel, liber, stick=False):
	if fel == L_MEDIU:
		return (_t("pe stick (liber: %s)") if stick else _t("pe disc (liber: %s)")) % marimeText(liber)
	return _t("în memoria internă (liber: %s)") % marimeText(liber)


def textIntrebareIntern(model, marime, liber, medii=0):
	inceput = _t("Nu am găsit un stick sau un disc cu loc liber.") if medii else _t("Nu e pus niciun stick sau disc.")
	return inceput + u" " + _t("%s: modelul are %s. Îl pun în memoria internă a receptorului? Spațiul liber acolo: %s. "
		"La o actualizare a imaginii modelul se pierde; îl descarci din nou din lista limbilor.") % (numeModel(model),
		marimeText(marime), marimeText(liber))


def textLocSus(p):
	"""second phrase of the top list text (screen and web page): where a new model goes and how much space is there"""
	if p is None:
		return _t("Se caută stickurile și discurile...")
	if p["fel"] == L_FARA:
		return p["text"]
	if p["fel"] == L_INTERN:
		if p.get("medii"):
			return _t("Stickul sau discul nu are loc liber sau nu se poate scrie pe el: un model nou poate merge în "
				"memoria internă (liber: %s), numai dacă spui da.") % marimeText(p["liber"])
		return _t("Nu e pus niciun stick sau disc: un model nou poate merge în memoria internă (liber: %s), numai dacă "
			"spui da.") % marimeText(p["liber"])
	return _t("Modelele noi merg %s.") % p["text"]


# ------------------------------------------------------------------ receiver repository

_DEPOZIT = [None]


def depozit():
	if _DEPOZIT[0] is None:
		_DEPOZIT[0] = Depozit()
	return _DEPOZIT[0]


def modeleInstalate():
	return depozit().modeleInstalate()


def dosareServiciu():
	return depozit().dosareServiciu()


def generatie():
	return depozit().generatie()


def textScurt():
	return depozit().textScurt()


def licenteDescarcate():
	"""For Components/HdsLicente.py: models downloaded after construction (each with license and its text)."""
	try:
		return depozit().licenteDescarcate()
	except Exception as e:
		_jurnal("licentele modelelor: %s" % e)
		return []


# ------------------------------------------------------------------ download proposal

_INTREBATE = set()          # languages proposed from startup (each once)


def initConfig():
	"""config.subtitles.hds_ocr_fara_intrebare: models for which the user said "Don't ask again"
	(comma-separated)."""
	from Components.config import config, ConfigSubsection, ConfigText
	if "subtitles" not in config.content.items:
		config.subtitles = ConfigSubsection()
	s = config.subtitles
	if "hds_ocr_fara_intrebare" not in s.content.items:
		s.hds_ocr_fara_intrebare = ConfigText(default="", fixed_size=False)
	return s


def _faraIntrebare():
	try:
		return set(x for x in initConfig().hds_ocr_fara_intrebare.value.split(",") if x)
	except Exception:
		return set()


def _nuMaiIntreba(model):
	try:
		s = initConfig()
		v = _faraIntrebare() | set((model,))
		s.hds_ocr_fara_intrebare.value = ",".join(sorted(v))
		s.hds_ocr_fara_intrebare.save()
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("alegerea nu se poate salva: %s" % e)


def faraIntrebare():
	"""models for which the user said "Don't ask again for this language", by name"""
	return sorted(_faraIntrebare(), key=lambda m: _cheieSortare(numeModel(m)))


def textRandFaraIntrebare(modele=None, cel_mult=2):
	"""row from the language list (screen): "Ask again for: Bulgarian, Slovak", with at most `cel_mult` names
	(then "and 2 more"), to fit on one row; "" when there is none"""
	modele = faraIntrebare() if modele is None else modele
	if not modele:
		return u""
	nume = u", ".join(numeModel(m) for m in modele[:cel_mult])
	if len(modele) > cel_mult:
		nume += u" " + _t("și încă %d") % (len(modele) - cel_mult)
	return _t("Întreabă din nou pentru: %s") % nume


def intreabaDinNou():
	"""deletes "Don't ask again" for all languages: for a subtitle in a language without a model, the question comes again"""
	vechi = _faraIntrebare()
	try:
		s = initConfig()
		s.hds_ocr_fara_intrebare.value = ""
		s.hds_ocr_fara_intrebare.save()
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		_jurnal("alegerea nu se poate salva: %s" % e)
		return {"result": False, "message": _t("Alegerea nu se poate salva.")}
	_INTREBATE.difference_update(vechi)
	return {"result": True, "message": _t("Te întreb din nou pentru toate limbile.")}


def sePropune(model, dep=None):
	"""True if the question for a missing model can be asked now: it is being downloaded, it is not on the receiver, it has not
	been asked since boot, the user has not said "Don't ask again", and a download is not already in progress."""
	dep = dep or depozit()
	if not model or model in _INTREBATE or model in _faraIntrebare():
		return False
	if model not in dep.descarcabile() or model in dep.modeleInstalate():
		return False
	l = dep.lucrari().get(model)
	return not (l and l["stare"] in ("asteapta", "merge"))


def textPropunere(model, dep=None, ghicita=False):
	"""download prompt; guessed = track has no declared language, and the language is guessed based on the channel
	(Components/HdsOcrLimbaGhicita.py)"""
	dep = dep or depozit()
	marime = (dep.descarcabile().get(model) or {}).get("marime")
	if ghicita:
		return _t("Limba ghicită a subtitrării: %s. Ca să citesc subtitrarea ca text am nevoie de modelul acestei "
			"limbi (%s), care se descarcă de pe internet. Îl descarc?") % (numeModel(model), marimeText(marime))
	return _t("Limba subtitrării: %s. Ca să citesc subtitrarea ca text am nevoie de modelul acestei limbi (%s), care "
		"se descarcă de pe internet. Îl descarc?") % (numeModel(model), marimeText(marime))


def propune(model, ghicita=False):
	"""On the enigma2 thread, when the DVB track has a language without a model: the prompt appears over the screen (Tools.Notifications).
	guessed = language is guessed based on the channel (track has no declared language). Returns True if the prompt was displayed."""
	if not sePropune(model):
		return False
	_INTREBATE.add(model)
	depozit().cereStare()                      # the location is held until the user responds
	try:
		from Tools import Notifications
		from Screens.HdsOcrLimbi import HdsOcrIntrebare, HdsOcrLimbi
	except Exception as e:
		_jurnal("intrebarea nu se poate pune: %s" % e)
		return False

	def raspuns(ales=None):
		# no value (window closed by someone else, e.g., on standby) = "Not now"
		if ales == "da":
			Notifications.AddNotification(HdsOcrLimbi, alege=model, descarca=True)
		elif ales == "niciodata":
			_nuMaiIntreba(model)

	Notifications.AddNotificationWithCallback(raspuns, HdsOcrIntrebare, textPropunere(model, ghicita=ghicita), [
		(_t("Da, descarcă modelul"), "da"),
		(_t("Nu acum"), "nu"),
		(_t("Nu mai întreba pentru limba asta"), "niciodata"),
	])
	return True
