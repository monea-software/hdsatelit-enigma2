# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""oscam.srvid2 made from the receiver's channel list, for the chosen access module. Only in the HDSatelit image.

Why (MGR/PLAN-078 point 5): OSCam family modules (OSCam, OSCam-emu, -smod, Retuned; NCam with ncam.srvid2) write the channel
name to the log, web interface, and decryption info screen only if they have the srvid2 (or srvid) file; otherwise, they
show unknown. Other module managers download it from the internet; here, we generate it from the receiver's channel list
(lamedb: SID, CAIDs kept during scan, name, provider), without any external source.

Rules:
  - Only in the ALES module configuration folder of each type (Components/HdsModuleAcces.dosare_configurare), only for OSCam
    family modules: the folder contains <x>.conf and <x>.server or <x>.user or <x>.dvbapi; the file is <x>.srvid2;
  - The user's file is never touched: an <x>.srvid2 with channel rows without our MARK or an <x>.srvid with channel rows
    (srvid2 takes precedence over srvid, so it would hide it). An <x>.srvid2 containing only comments (the empty one
    the module writes itself when it has none) is not the user's and is replaced;
  - Ours (with MARK) is regenerated only when the channel list or bouquets have changed (FINGERPRINT in its header) and
    only if the output differs; atomic write (new file next to it, then os.replace);
  - at most RANDURI_MAXIM rows (the module warns above 2000: higher processor and response times), first the channels
    from the user's bouquets, in their order, then the rest from lamedb; only channels with CAIDs (a row without CAID
    stops reading the file in mode); a SID + CAIDs pair only once (the first one wins);
  - Fields (name, type, position, provider) without | and control characters, truncated at a letter boundary, totaling
    under 128 bytes (the module's init_srvid buffer);
  - The module reads the file at startup, so names appear from the next module startup (we do not restart it);
  - Performed on a thread, at DELAY seconds after the interface starts (after heavy startup tasks), with short pauses during
    list reading; in the enigma2 log, only the folder and row count, no channel names. The
module does not import enigma: PC probes load it themselves, with test folders."""
import codecs
import contextlib
import heapq
import itertools
import hashlib
import io
import os
import posixpath
import re
import stat
import tempfile
import threading
import time

DOSAR_ENIGMA = "/etc/enigma2"
LAMEDB = ("lamedb", "lamedb5")          # in order of preference
FISIERE_BUCHETE = ("bouquets.tv", "bouquets.radio")
RANDURI_MAXIM = 2000
NUME_OCTETI = 60
FURNIZOR_OCTETI = 40
INTARZIERE = 300.0                      # seconds after the interface starts
PAUZA_LA = 64                           # small batches, so the interface frequently receives CPU time
PAUZA = 0.001
LAMEDB_MAXIM = 32 * 1024 * 1024
BUCHET_MAXIM = 4 * 1024 * 1024
SRVID_MAXIM = 8 * 1024 * 1024
TIPURI_RADIO = (2, 10)
SEMNE_FAMILIE = (".server", ".user", ".dvbapi")
MARCA = "# srvid2 facut de receptor din lista de canale; se reface singur cand se schimba lista"
_AMPRENTA = re.compile(r"^# amprenta: ([0-9a-f]{16})$", re.M)
_CONTROL = re.compile(u"[\u0000-\u001f\u007f-\u009f|]")
_BUCHET = re.compile(r'FROM BOUQUET "([^"/]+)"')
_SERVICIU = re.compile(r"^#SERVICE 1:0:([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9a-fA-F]+):([0-9a-fA-F]+):", re.M)
_SCRIERE = threading.RLock()  # Background callers only, never the interface.
_PUBLICA = threading.RLock()
_LOCAL = threading.local()
_PORNIRE = threading.Lock()
_fir = None
BUCATA = 16384
FELIE_S = .002
# FAX1612O: a channel list change during the batch is not an error; the background run retries a few times.
REINCERCARI = 3                         # extra full runs after a list change
REINCERCARE_S = 60.0                    # pause before each retry (background thread only)


class ListaSchimbata(ValueError):
	"""The channel list or the bouquets changed while the batch ran. Subclass of ValueError, so the old callers and
	the batch contract stay the same; asigura() logs it as postponed (not as a bare ValueError) and the background
	run (asigura_cu_reincercari) starts a fresh batch."""


def _pas(fortat=False):
	"""Checkpoint between units. Does not wait on GUI or under the publishing lock.
	A native call already in execution remains indivisible."""
	if threading.current_thread() is threading.main_thread() or getattr(_LOCAL, "fara", False):
		return
	acum = time.monotonic()
	n = getattr(_LOCAL, "unitati", 0) + 1
	_LOCAL.unitati = n
	if not fortat and n < PAUZA_LA and acum - getattr(_LOCAL, "inceput", 0.0) < FELIE_S:
		return
	_LOCAL.unitati = 0
	# Another synchronous call can advance as the batch yields. We do not resume the parser.
	adancime = getattr(_LOCAL, "serial", 0)
	for _ in range(adancime):
		_SCRIERE.release()
	try:
		from Tools.HdsFereastraZap import cedeaza
		cedeaza()
		# Yields GIL even between fast units; avoids 1ms per small disk
		# chunk. After the budget is consumed, we take a full pause.
		pauza = PAUZA if acum - getattr(_LOCAL, "dormi_la", 0.0) >= FELIE_S else 0
		time.sleep(pauza)
		if pauza:
			_LOCAL.dormi_la = time.monotonic()
	finally:
		for _ in range(adancime):
			_SCRIERE.acquire()
		_LOCAL.inceput = time.monotonic()


@contextlib.contextmanager
def _operatie(pauza):
	# The explicit callback contract remains at 64 valid services.
	vechi = getattr(_LOCAL, "fara", False)
	_LOCAL.fara = vechi or pauza is not None
	fundal = threading.current_thread() is not threading.main_thread()
	if fundal:
		_SCRIERE.acquire()
		_LOCAL.serial = getattr(_LOCAL, "serial", 0) + 1
	try:
		_pas(True)
		yield
	finally:
		if fundal:
			_LOCAL.serial -= 1
			_SCRIERE.release()
		_LOCAL.fara = vechi


def _sortate(valori):
	"""Limited native sorts, then cooperative merge, same order."""
	it = iter(valori)
	loturi = []
	while True:
		b = list(itertools.islice(it, 256))
		if not b:
			break
		_pas(True)
		loturi.append(sorted(b))
	for v in heapq.merge(*loturi):
		_pas()
		yield v


def _linii(text, simple=False, toate=False):
	"""No native split/replace over the entire database. We also keep the last empty row."""
	if isinstance(text, bytes):
		dec = codecs.getincrementaldecoder("utf-8")("replace")
	else:
		dec = None
	coada = []
	for i in range(0, len(text), BUCATA):
		_pas(True)
		b = text[i:i + BUCATA]
		if dec:
			b = dec.decode(b, final=i + BUCATA >= len(text))
		if simple:
			b = b.replace("\r", "")
		if toate:
			parti = re.split(r"[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]", b)
		else:
			parti = b.split("\n")
		if len(parti) == 1:
			coada.append(parti[0])
			continue
		_pas(True)
		yield "".join(coada + [parti[0]])
		for rand in parti[1:-1]:
			_pas()
			yield rand
		coada = [parti[-1]]
	_pas(True)
	yield "".join(coada)


def _potriviri(model, text):
	# Names in the index can also contain newline. Their regex remains identical;
	# a native search without match (at most BUCHET_MAXIM) is indivisible.
	if model is _BUCHET:
		it = model.finditer(text)
		while True:
			_pas()
			try:
				m = next(it)
			except StopIteration:
				return
			yield m.group(1)
	for rand in _linii(text):
		for m in model.finditer(rand):
			_pas()
			yield m.groups()[0] if len(m.groups()) == 1 else m.groups()


def _jurnal(text):
	print("[HdsSrvid] %s" % text)


def _taie(text, octeti):
	"""text without | and without control characters, at most `octeti` UTF-8 bytes, cut on a letter boundary"""
	rez = ""
	text = text or ""
	for i in range(0, len(text), BUCATA):
		_pas()
		bucata = re.sub(r"\s+", " ", _CONTROL.sub(" ", text[i:i + BUCATA]))
		if not rez:
			bucata = bucata.lstrip()
		elif rez.endswith(" ") and bucata.startswith(" "):
			bucata = bucata[1:]
		rez += bucata
		b = rez.encode("utf-8")
		if len(b) > octeti:
			return b[:octeti].decode("utf-8", "ignore").rstrip()
	return rez.rstrip()


def pozitia(ns):
	"""row description: satellite position from namespace (19.2E, 30.0W) or DVB-T / DVB-C"""
	p = (ns >> 16) & 0xFFFF
	if p == 0xEEEE:
		return "DVB-T"
	if p == 0xFFFF:
		return "DVB-C"
	if p > 1800:
		return "%.1fW" % ((3600 - p) / 10.0)
	return "%.1fE" % (p / 10.0)


def _caids(date):
	rez = []
	furnizor = ""
	for camp in date.split(","):
		_pas()
		if camp.startswith("p:"):
			furnizor = camp[2:]
		elif camp.startswith("C:"):
			try:
				c = int(camp[2:], 16)
			except ValueError:
				continue
			if 0 < c <= 0xFFFF and c not in rez:
				rez.append(c)
	return furnizor, rez


def servicii(text, pauza=None):
	"""Synchronous parser; explicit callback remains every 64 valid services."""
	with _operatie(pauza):
		return _servicii(text, pauza)


def _servicii(text, pauza=None):
	"""Services from a lamedb text (4 or 5 format): [(sid, ns, tsid, onid, type, name, provider, [caid])], in the order from
	the file. A corrupted row is skipped. `pauza()` is called every PAUZA_LA services."""
	randuri = iter(_linii(text, simple=True))
	m = re.match(r"^eDVB services /(\d+)/", next(randuri, ""))
	if not m:
		return []
	rez = []
	if m.group(1) == "5":
		for rand in randuri:
			_pas()
			if not rand.startswith("s:"):
				continue
			poz = rand.find(',"')
			sf = rand.find('"', poz + 2) if poz >= 0 else -1
			if sf < 0:
				continue
			parti = rand[2:poz].split(":")
			try:
				sid, ns, tsid, onid = (int(x, 16) for x in parti[:4])
				tip = int(parti[4])
			except (ValueError, IndexError):
				continue
			furnizor, caids = _caids(rand[sf + 1:].lstrip(","))
			rez.append((sid, ns, tsid, onid, tip, rand[poz + 2:sf], furnizor, caids))
			if pauza and len(rez) % PAUZA_LA == 0:
				pauza()
		return rez
	for rand in randuri:
		_pas()
		if rand == "services":
			break
	else:
		return []
	for cheie in randuri:
		_pas()
		if cheie == "end":
			break
		nume, date = next(randuri, None), next(randuri, None)
		if nume is None or date is None:
			break
		parti = cheie.split(":")
		try:
			sid, ns, tsid, onid = (int(x, 16) for x in parti[:4])
			tip = int(parti[4])
		except (ValueError, IndexError):
			continue
		furnizor, caids = _caids(date)
		rez.append((sid, ns, tsid, onid, tip, nume, furnizor, caids))
		if pauza and len(rez) % PAUZA_LA == 0:
			pauza()
	return rez


def _citeste(cale, maxim):
	dec = codecs.getincrementaldecoder("utf-8")("replace")
	bucati = []
	with io.open(cale, "rb") as f:
		ramas = maxim
		while ramas:
			_pas(True)
			b = f.read(min(BUCATA, ramas))
			if not b:
				break
			ramas -= len(b)
			bucati.append(dec.decode(b))
	bucati.append(dec.decode(b"", final=True))
	_pas(True)
	return "".join(bucati)


def fisiere_buchete(dosar=DOSAR_ENIGMA):
	"""User bouquet paths, in the order from bouquets.tv and bouquets.radio (files from the folder only, no paths)"""
	rez = []
	vazute = set()
	for nume in FISIERE_BUCHETE:
		try:
			text = _citeste(posixpath.join(dosar, nume), BUCHET_MAXIM)
		except (IOError, OSError):
			continue
		for b in _potriviri(_BUCHET, text):
			cale = posixpath.join(dosar, b)
			if cale not in vazute and os.path.isfile(cale):
				vazute.add(cale)
				rez.append(cale)
	return rez


def din_buchete(dosar=DOSAR_ENIGMA):
	"""(sid, tsid, onid) of channels in user bouquets, in their order, each once"""
	rez, vazute = [], set()
	for cale in fisiere_buchete(dosar):
		try:
			text = _citeste(cale, BUCHET_MAXIM)
		except (IOError, OSError):
			continue
		for _tip, sid, tsid, onid, _ns in _potriviri(_SERVICIU, text):
			cheie = (int(sid, 16), int(tsid, 16), int(onid, 16))
			if cheie not in vazute:
				vazute.add(cheie)
				rez.append(cheie)
	return rez


def randuri(lista, ordine=(), maxim=RANDURI_MAXIM):
	"""File rows (without header): first the channels from `ordine` ((sid, tsid, onid) of the bouquets), then the rest,
	only with CAIDs, a SID + CAIDs pair only once, at most `maxim`."""
	dupa_cheie = {}
	for s in lista:
		_pas()
		dupa_cheie.setdefault((s[0], s[2], s[3]), s)
	alese, vazute = [], set()
	def favorite():
		for k in ordine:
			_pas()
			if k in dupa_cheie:
				yield dupa_cheie[k]
	for s in itertools.chain(favorite(), lista):
		_pas()
		sid, ns, _tsid, _onid, tip, nume, furnizor, caids = s
		if not caids or not 0 < sid <= 0xFFFF:
			continue
		pereche = (sid, tuple(caids))
		if pereche in vazute:
			continue
		vazute.add(pereche)
		alese.append("%04X:%s|%s|%s|%s|%s" % (sid, ",".join("%04X" % c for c in caids),
			_taie(nume, NUME_OCTETI) or "%04X" % sid, "Radio" if tip in TIPURI_RADIO else "TV", pozitia(ns),
			_taie(furnizor, FURNIZOR_OCTETI) or "-"))
		if len(alese) >= maxim:
			break
	return alese


_BUCHETE_TINUTE = {}


def _numeBuchete(dosar):
	"""Bouquet names from bouquets.tv and bouquets.radio (and those still missing), read again only when one of the two
	files changes (inode, size, date): up to date, fingerprint remains on metadata only."""
	semn = []
	for n in FISIERE_BUCHETE:
		try:
			st = os.stat(posixpath.join(dosar, n))
			semn.append((n, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
		except OSError:
			semn.append((n, None))
	semn = tuple(semn)
	tinut = _BUCHETE_TINUTE.get(dosar)
	if tinut is not None and tinut[0] == semn:
		return tinut[1]
	nume = []
	vazute = set()
	for n in FISIERE_BUCHETE:
		try:
			text = _citeste(posixpath.join(dosar, n), BUCHET_MAXIM)
		except (IOError, OSError):
			continue
		for b in _potriviri(_BUCHET, text):
			b = posixpath.basename(b)
			if b and b not in vazute:
				vazute.add(b)
				nume.append(b)
	_BUCHETE_TINUTE[dosar] = (semn, tuple(nume))
	return tuple(nume)


def amprenta(dosar=DOSAR_ENIGMA, _produse=()):
	"""Precise metadata, without reading channel lists, of the files from which the content is made: lamedb, bouquets.tv,
	bouquets.radio and the bouquets named in them (din_buchete does not read others), except for the products of
	this batch. PRN0712A: before, all folder files entered, so any status file written in the meantime (settings, channel
	database, DVB-I status) made the list "changed": on ZGEMMA H8.2H Plus .132 (large list) the file was rebuilt at every
	interface startup (written 113, written 114; hds-srvid2 thread 4,7 s of processor in 30 s) and once the batch crashed with
	ValueError after all parsing."""
	h = hashlib.sha1()
	nume = set(LAMEDB + FISIERE_BUCHETE)
	nume.update(_numeBuchete(dosar))
	for nume_fisier in _sortate(nume):
		_pas()
		if any(nume_fisier == p or nume_fisier.startswith(p + ".hds-") for p in _produse):
			continue
		cale = posixpath.join(dosar, nume_fisier)
		try:
			st = os.stat(cale)
		except (OSError, ValueError):  # ValueError: bouquet name with an embedded NUL
			continue
		if not stat.S_ISREG(st.st_mode):
			continue
		h.update(repr((nume_fisier, st.st_dev, st.st_ino, st.st_mode, st.st_size,
			st.st_mtime_ns, st.st_ctime_ns)).encode("utf-8", "surrogateescape"))
	return h.hexdigest()[:16]


def continut(dosar=DOSAR_ENIGMA, pauza=None):
	"""(file text, row count) from the receiver's channel list; (None, 0) without lamedb"""
	with _operatie(pauza):
		return _Lot(dosar, pauza).continut()


def _continut(dosar, pauza, semn):
	for nume in LAMEDB:
		cale = posixpath.join(dosar, nume)
		if os.path.isfile(cale):
			try:
				text = _citeste(cale, LAMEDB_MAXIM)
			except (IOError, OSError):
				continue
			lista = servicii(text, pauza)
			if lista:
				break
	else:
		return None, 0
	r = randuri(lista, din_buchete(dosar))
	antet = [MARCA, "# amprenta: %s" % semn,
		"# SID:CAID-uri|nume|tip|pozitie|furnizor; cel mult %d canale, intai cele din buchete" % RANDURI_MAXIM, ""]
	return "\n".join(antet + r) + "\n", len(r)


class _Lot:
	"""One snapshot per operation; nothing kept between calls. Upon change, we stop
	the rest of the batch. What has already been published remains consistent with its
	fingerprint, and the next call will regenerate from the new list."""
	def __init__(self, dosar, pauza, destinatii=()):
		self.dosar, self.pauza = dosar, pauza
		self.produse = []
		for destinatie, modul in destinatii:
			if os.path.normcase(os.path.realpath(destinatie)) == os.path.normcase(os.path.realpath(dosar)):
				x = prefix_familie(destinatie, modul)
				if x:
					self.produse.append(x + ".srvid2")
		self.semn = None
		self.rezultat = None
		self.invalid = False

	def verifica(self):
		if self.invalid:
			raise ListaSchimbata("lista schimbata in timpul lotului srvid")
		semn = amprenta(self.dosar, self.produse)
		if self.semn is None:
			self.semn = semn
		elif semn != self.semn:
			self.invalid = True
			raise ListaSchimbata("lista schimbata in timpul lotului srvid")
		return semn

	def continut(self):
		self.verifica()
		if self.rezultat is None:
			self.rezultat = _continut(self.dosar, self.pauza, self.semn)
			self.verifica()
		return self.rezultat


def _randuri_date(text):
	# FAX1612O: a UTF-8 BOM before the first comment does not make a comment-only file "the user's file".
	rez = []
	for r in _linii(text, toate=True):
		t = r.lstrip("\ufeff").strip()
		if t and not t.startswith("#"):
			rez.append(r)
	return rez


def prefix_familie(dosar, modul=None):
	"""<x> for which the folder has <x>.conf and one of <x>.server / .user / .dvbapi (OSCam family), or None. In a folder shared
	by multiple modules (/etc/tuxbox/config with oscam.conf and ncam.conf), the <x> that the module name starts with is
	chosen (oscam-emu -> oscam, ncam -> ncam), the longest one; when it cannot be decided (multiple and none match), None."""
	try:
		nume = list(_sortate(os.listdir(dosar)))
	except OSError:
		return None
	insi = set(nume)
	candidati = []
	for n in nume:
		_pas()
		if n.endswith(".conf") and len(n) > 5 and any((n[:-5] + s) in insi for s in SEMNE_FAMILIE):
			candidati.append(n[:-5])
	if modul:
		potrivite = [x for x in candidati if modul.lower().startswith(x.lower())]
		if potrivite:
			return max(potrivite, key=len)
	return candidati[0] if len(candidati) == 1 else None


def al_omului(dosar, x):
	"""reason why we do not write (user file), or None"""
	for nume, al_nostru_permis in ((x + ".srvid2", True), (x + ".srvid", False)):
		cale = posixpath.join(dosar, nume)
		if not os.path.isfile(cale):
			continue
		try:
			text = _citeste(cale, SRVID_MAXIM)
		except (IOError, OSError):
			return nume
		if al_nostru_permis and text.startswith(MARCA):
			continue
		if _randuri_date(text):
			return nume
	return None


def scrie(dosar, dosar_enigma=DOSAR_ENIGMA, pauza=None, modul=None):
	"""Puts <x>.srvid2 in `dosar` (of the module with suffix `modul`) when appropriate. Returns ('written', n), ('la_zi',
	0), ('al_omului', file), ('alt_modul', '') or ('fara_lista', 0)."""
	with _operatie(pauza):
		return _scrie(dosar, modul, _Lot(dosar_enigma, pauza, [(dosar, modul)]))


def _ocroteste(dosar, x):
	"""Personal file has priority even if it appears during generation."""
	cale = posixpath.join(dosar, x + ".srvid2")
	motiv = al_omului(dosar, x)
	if motiv:
		# user added <x>.srvid with channels in the meantime: ours (srvid2, with priority in the module) would hide it, so it exits
		if motiv == x + ".srvid" and os.path.isfile(cale):
			try:
				if _citeste(cale, len(MARCA) + 1).startswith(MARCA):
					os.remove(cale)
			except (IOError, OSError):
				pass
	return motiv



def _semneDestinatie(cale):
	"""Detects another writer while our batch yielded during reading."""
	rez = []
	for p in (cale, cale[:-1]):  # srvid2 and srvid, personal file priority
		try:
			st = os.stat(p)
			rez.append((st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
		except FileNotFoundError:
			rez.append(None)
	return tuple(rez)

def _scrie(dosar, modul, lot):
	x = prefix_familie(dosar, modul)
	if x is None:
		return "alt_modul", ""
	cale = posixpath.join(dosar, x + ".srvid2")
	motiv = _ocroteste(dosar, x)
	if motiv:
		return "al_omului", motiv
	vechi = ""
	if os.path.isfile(cale):
		try:
			vechi = _citeste(cale, SRVID_MAXIM)
		except (IOError, OSError):
			vechi = ""
	m = _AMPRENTA.search(vechi)
	semn = lot.verifica()
	if vechi.startswith(MARCA) and m and m.group(1) == semn:
		motiv = _ocroteste(dosar, x)
		return ("al_omului", motiv) if motiv else ("la_zi", 0)
	try:
		text, n = lot.continut()
	except (IOError, OSError, ValueError):
		# Even an invalidated list must not leave the old product over a personal
		# srvid that appeared in the meantime, including in the source folder.
		motiv = _ocroteste(dosar, x)
		if motiv:
			return "al_omului", motiv
		raise
	# Even outputs without writing can follow a pause in fingerprint/generation.
	motiv = _ocroteste(dosar, x)
	if motiv:
		return "al_omului", motiv
	if text is None or not n:
		return "fara_lista", 0
	if text == vechi:
		return "la_zi", 0
	fd, nou = tempfile.mkstemp(prefix=x + ".srvid2.hds-", dir=dosar)
	try:
		os.close(fd)
		with io.open(nou, "w", encoding="utf-8", newline="\n") as f:
			for i in range(0, len(text), BUCATA):
				_pas(True)
				f.write(text[i:i + BUCATA])
		os.chmod(nou, 0o644)
		# Parsing can take time: personal file appearing in the meantime has priority.
		motiv = _ocroteste(dosar, x)
		if motiv:
			return "al_omului", motiv
		lot.verifica()
		while True:
			_pas(True)
			# Reading and fingerprint can yield; only stat+replace remain under lock.
			inainte = _semneDestinatie(cale)
			motiv = _ocroteste(dosar, x)
			if motiv:
				return "al_omului", motiv
			actual = _citeste(cale, SRVID_MAXIM) if os.path.isfile(cale) else None
			lot.verifica()
			with _PUBLICA:
				if inainte != _semneDestinatie(cale):
					continue
				if actual == text:
					return "la_zi", 0
				os.replace(nou, cale)
				break
	finally:
		try:
			os.remove(nou)
		except OSError:
			pass
	return "scris", n


def dosare_alese(H=None, sistem=None):
	"""[(folder, module suffix)] of chosen modules (one per type), with existing folder"""
	if H is None:
		from Components import HdsModuleAcces as H
	sistem = sistem or H.SistemAcces()
	stari = H.feluri_de_aratat(sistem)
	alese = set()
	for st in stari:
		e = st.ales_emulator()
		if e is not None:
			alese.add((st.fel, e.sufix))
	rez = []
	for d in H.dosare_configurare(sistem, stari):
		if (d.get("fel"), d.get("sufix")) in alese and d.get("exista") and d.get("dosar"):
			cale = sistem.cale(d["dosar"].rstrip("/") or "/")
			if cale not in [c for c, _s in rez]:
				rez.append((cale, d["sufix"]))
	return rez


def asigura(H=None, dosar_enigma=DOSAR_ENIGMA, pauza=None):
	"""srvid2 in the folder of each chosen module; [(folder, result)]"""
	with _operatie(pauza):
		return _asigura(H, dosar_enigma, pauza)


def _asigura(H, dosar_enigma, pauza):
	destinatii = dosare_alese(H)
	lot = _Lot(dosar_enigma, pauza, destinatii)
	rez = []
	for dosar, modul in destinatii:
		try:
			r = _scrie(dosar, modul, lot)
		except ListaSchimbata:
			# Still an "eroare" result for the batch contract; the second field and the log say what it means.
			r = ("eroare", "ListaSchimbata")
			rez.append((dosar, r))
			_jurnal("%s: amanat, lista de canale s-a schimbat in timpul generarii" % dosar)
			continue
		except (IOError, OSError, ValueError) as e:
			r = ("eroare", e.__class__.__name__)
			rez.append((dosar, r))
			_jurnal("%s: eroare %s: %s" % (dosar, e.__class__.__name__, e))
			continue
		rez.append((dosar, r))
		_jurnal("%s: %s %s" % (dosar, r[0], r[1]))
	return rez


def schimbata(rez):
	"""True when asigura() stopped on at least one destination because the list changed during the batch."""
	return any(r == ("eroare", "ListaSchimbata") for _d, r in rez or ())


def asigura_cu_reincercari(H=None, dosar_enigma=None, incercari=None, asteptare=None, dormi=None):
	"""asigura(), then up to `incercari` new full batches (fresh snapshot) while the list keeps changing. Waits only on
	a background thread; on the GUI thread it returns after the first run. Returns the last result.
	Defaults are read at call time (module values), so the PC tests can shorten them."""
	# Pass only what was given: asigura() keeps its own defaults (the tests replace it with plain callables).
	kw = {}
	if H is not None:
		kw["H"] = H
	if dosar_enigma is not None:
		kw["dosar_enigma"] = dosar_enigma
	incercari = REINCERCARI if incercari is None else incercari
	asteptare = REINCERCARE_S if asteptare is None else asteptare
	dormi = dormi or time.sleep
	rez = asigura(**kw)
	fundal = threading.current_thread() is not threading.main_thread()
	n = 0
	while fundal and n < incercari and schimbata(rez):
		n += 1
		dormi(asteptare)
		rez = asigura(**kw)
	if schimbata(rez) and n:
		_jurnal("lista de canale s-a tot schimbat; refac la urmatoarea pornire")
	return rez


def porneste(intarziere=INTARZIERE):
	"""From interface launch (HdsModuleLipsa.porneste): asigura_cu_reincercari() on a thread, after `intarziere` seconds. Do
	not throw."""
	global _fir
	def lucreaza():
		time.sleep(intarziere)
		try:
			from Components import HdsDateFundal
			HdsDateFundal.asteaptaPornirea()
			_pas(True)
			asigura_cu_reincercari()
		except Exception as e:
			_jurnal("eroare %s" % e.__class__.__name__)
	try:
		from Tools.HdsFirFundal import FirFundal
		with _PORNIRE:
			if _fir is not None and _fir.is_alive():
				return
			fir = FirFundal(target=lucreaza, name="hds-srvid2")
			_fir = fir
			fir.start()
	except Exception as e:
		_jurnal("firul nu a pornit: %s" % e.__class__.__name__)
