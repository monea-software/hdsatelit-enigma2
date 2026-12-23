# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Own XMLTV EPG: network, gzip, and parsing on a single separate thread.

Does not keep the XML document or a source's programs in RAM. SAX keeps only the current channel/program;
texts, dictionaries, groups, and C++ cache have limits. Does not write files and does not log URLs.
Channels keep the four historical columns, optionally followed by {'tvg_id', 'logo', 'headers', 'epg_ref'}.

The thread does not hold the interface GIL for minutes on end. On a Viper 4K (0.7.6, Python 3.14) the guide of a large subscription
(64 MB, 178.000 shows) held a core 130 s after each interface startup (125 s of processor), and screens and web pages requesting
the GIL ran several times slower. Analysis read 356.000 hours with datetime.strptime (which also requests the locale at each
call) and added the texts of all shows, including those without a channel in the list, from past days or too far ahead. Now: times
are read directly from digits and memorized (repeated from one channel to another), and shows that cannot enter (channel without
pair, full channel, finished, over ZILE days, bad times) are skipped from <programme>, without texts: 2,5 times less work (50 s of
processor at full clock for the same file). After every ~0,25 s of work the thread sleeps for the same amount (_Rhythm; pauses do not
enter TERMEN_TOTAL_S). With pauses the processor clock drops: the thread takes ~90 s of processor in ~210 s (instead of 125 s in ~130
s), and the interface responds much faster while running (main web page 455 ms instead of 1514; 320 at
rest). What reaches the C++ cache remains the same, show by show.
"""

import calendar
import datetime
import re
import queue
import threading
import time
import zlib
from collections import OrderedDict
from urllib.parse import urlencode
from xml.parsers import expat

from Components import HdsIptvSurse as I
from Components import HdsIptvClient as C
from Components import HdsEpgSalvare as S
from Components.HdsIptvSurse import N_
from Components.HdsListeText import repair_label

MAX_COMPRIMAT = 192 * 1024 * 1024  # entry is parsed on the fly (SAX), so size costs time, not memory; the term limits it.
MAX_XML = 384 * 1024 * 1024
# The C++ cache receives at most 40.000 IPTV shows and ~32 MB calculated (eEPGCache::importIptvRows): on a Viper 4K V20, 34.699 entered. A large
# subscription sends ~110.000 shows on ~5.500 channels (~20 per channel, one day): without splitting, the first ~1.700 channels had the
# guide for one day, and the rest nothing. The cap is split across linked channels, so each has the current show and the following ones.
MAX_EVENIMENTE = 32000             # per source and attempt, including copies for the same tvg-id.
MAX_PE_CANAL = 128
MIN_PE_CANAL = 4                   # now and the next three, even when there are many channels.
PE_CANAL_ALES = 48                 # internet channels added by the user to their bouquets (Favorites and others): guide for ~2 days.
MAX_ALESE = 300                    # at most this many chosen channels receive the large portion (the rest remain in the usual split).


def canaleAlese(director=None):
	"""Equivalent 4097 references of channels from the local relay, from user bouquets (userbouquet.*, excluding image IPTV
	ones): they receive the guide first, PE_CANAL_ALES shows, and the rest split what remains of MAX_EVENIMENTE."""
	import glob
	import os
	rez = set()
	for f in glob.glob(os.path.join(director or I.DIRECTOR, "userbouquet.*.tv")):
		if os.path.basename(f) == I.BUCHET_RADACINA:
			continue
		try:
			with open(f, encoding="utf-8", errors="replace") as fis:
				for r in fis:
					if r.startswith(("#SERVICE 4097:", "#SERVICE 5001:", "#SERVICE 5002:")) and "8897" in r:
						sid, cheie = I.desparteCale(r)
						if sid is not None:
							rez.add(I.refCanal(sid, cheie))
							if len(rez) >= MAX_ALESE:
								return rez
		except (IOError, OSError):
			continue
	return rez
MAX_CANALE_XML = 60000
MAX_TEXTE = 2048
MAX_ADANCIME = 32
ZILE = 7
TERMEN_TOTAL_S = 300               # only cumulative network opening and reads, including EOF.
TERMEN_CITIRE_S = 45               # server goes silent in the middle of the file (generates it on the fly).
TERMEN_LUCRU_S = 1800              # gzip, SAX, and consumer; without GUI/queue sleep, multiplied only here by CPU factor.
TERMEN_CACHE_S = 300               # a send/barrier without response; separate from network and parsing.
FACTOR_PROCESOR_LENT = 3           # ARM without NEON (Cortex-A7, ZGEMMA H8.2H Plus): same work takes 3x longer.
CPUINFO = "/proc/cpuinfo"
_factor_procesor = {}



def _randuriDirecte():
	import glob
	import os
	for model in ("userbouquet.*.tv", "subbouquet.*.tv"):
		for cale in glob.iglob(os.path.join(I.DIRECTOR, model)):
			if os.path.basename(cale).startswith(("userbouquet.hdsiptv.", "subbouquet.hdsiptv_")):
				continue
			_verificaOprire()
			try:
				with open(cale, encoding="utf-8", errors="replace") as fis:
					for rand in fis:
						if rand.startswith(("#SERVICE 4097:0:", "#SERVICE 5001:0:", "#SERVICE 5002:0:")):
							yield rand[9:].rstrip("\r\n")
			except OSError:
				continue


def _directeXtream(s):
	"""Key l<id> -> guide headers of same stream from user bouquets.
	Address and name not in map, disk copy, or log."""
	if s.get("fel") != "xtream" or not s.get("utilizator") or not s.get("parola"):
		return {}
	from urllib.parse import unquote, urlsplit

	def origine(u):
		return u.hostname, u.port if u.port is not None else (443 if u.scheme == "https" else 80)

	try:
		baza = urlsplit(s.get("baza") or C._baze(s.get("server") or "")[0])
		server = origine(baza)
	except (ValueError, C.EroareIptv):
		return {}
	prefix = baza.path.rstrip("/") + "/"
	fluxuri = {}
	for ref in _randuriDirecte():
		c = ref.split(":", 11)
		if len(c) < 11:
			continue
		try:
			u = urlsplit(unquote(c[10]))
			if u.scheme not in ("http", "https") or origine(u) != server or not u.path.startswith(prefix):
				continue
		except ValueError:
			continue
		parti = u.path[len(prefix):].split("/")
		if len(parti) == 4 and parti[0] == "live":
			parti = parti[1:]
		if len(parti) != 3 or unquote(parti[0]) != s["utilizator"] or unquote(parti[1]) != s["parola"]:
			continue
		m = re.fullmatch(r"([0-9]{1,12})(?:\.(?:ts|m3u8?|mpegts))?", parti[2], re.I)
		ident = I.identitateEpg(ref) if m else None
		if not ident or ident.startswith("1:0:0:"):
			continue
		# Identity assigned to multiple streams does not allow choosing one.
		cheie = "l" + m[1]
		if fluxuri.setdefault(ident, cheie) != cheie:
			fluxuri[ident] = None
		if len(fluxuri) >= I.MAX_CANALE:
			break
	rez = {}
	for ident, cheie in fluxuri.items():
		if cheie:
			# tryImportEvents uses 4097 for any player.
			rez.setdefault(cheie, []).append("4097" + ident[1:])
	return rez


def _factorProcesor(cpuinfo=None):
	"""1 on standard processors, FACTOR_PROCESOR_LENT on ARM without NEON. The guide of a large subscription required 300s
	of work and on ZGEMMA H8.2H Plus (Cortex-A7) it crashed with EroareEpg term at ~11 min after each start: no programs on
	channels. Processor is read only once."""
	cpuinfo = cpuinfo or CPUINFO
	if cpuinfo not in _factor_procesor:
		factor = 1
		try:
			with open(cpuinfo) as f:
				for rand in f:
					if rand.lower().startswith("features"):
						steaguri = rand.split(":", 1)[-1].split()
						if "vfp" in steaguri and "neon" not in steaguri and "asimd" not in steaguri:
							factor = FACTOR_PROCESOR_LENT
						break
		except (IOError, OSError, ValueError):
			factor = 1
		_factor_procesor[cpuinfo] = factor
	return _factor_procesor[cpuinfo]


def _termenTotal():
	# Compatibility for old callers; network uses TERMEN_TOTAL_S directly.
	return TERMEN_TOTAL_S * _factorProcesor()
INCERCARI = 3                      # network drops (term, broken link, 5xx) are retried; a corrupted file is not.
PAUZA_INCERCARE_S = 20
BUCATA = 65536
LOT = 16
MAX_LOTURI = 32                    # at most 512 events awaiting C++ import
MAX_SNAPSHOTURI = 2               # keys/names/tvg-id only, no stream addresses, logo, or headers.
PAS_LUCRU_S = 0.25                # thread works about this much (64 KB chunks aggregated), then sleeps.
PAUZA_RAPORT = 1.0                # sleep = this much of the aggregated work: GIL remains free for the interface half the time.
PAUZA_MAX_S = 0.5                 # a pause does not exceed this (a long chunk, e.g., when the interface held the GIL).
PAS_CANALE = 512                  # channel map of the list (up to I.MAX_CANALE) is done in chunks of this size, with pauses.
MAX_ORE = 4096                    # XMLTV hours already read (repeated from one channel to another); after this many, it starts over.
MAX_CID = 8192                    # channels from <programme> already searched by name (the result, even if empty).

E_NUCLEU = N_("Ghidul TV pentru canalele de internet cere actualizarea imaginii. Actualizează imaginea și încearcă din nou.")
E_ESUAT = N_("Ghidul TV nu s-a putut descărca. Verifică internetul și încearcă din nou.")
E_GATA = N_("Ghidul TV este actualizat.")
E_GOL = N_("Furnizorul nu a trimis programe pentru canalele din listă.")
E_SURSA = N_("Nu este configurată o sursă XMLTV pentru ghidul TV al acestei liste.")
E_CANALE = N_("Lista nu conține canale pentru asocierea ghidului TV.")
E_ASOCIERE = N_("Ghidul XMLTV nu are asocieri pentru canalele din listă.")

_DATA = re.compile(r"^(\d{14})(?:\s*(Z|[+-]\d{4}))?$")
_lacat = threading.Lock()
_coada = OrderedDict()
_ultimele = OrderedDict()
_generatii = OrderedDict()
_generatie = 0
_EXPIRATA = object()
_fir = None
_in_lucru = None
_de_notificat = False
_cereri_cache = queue.Queue(MAX_LOTURI)
_lot_ocupat = None
_stare_de_refacut = None
_lacat_trezire = threading.Lock()
_trezire_cache = False


class _Oprit(Exception):
	pass


def _verificaOprire():
	if S.inchis():
		raise _Oprit()


class _CachePrincipal:
	"""Worker sends limited batches; only notifica() touches the C++ cache."""
	def __init__(self):
		self.total = 0
		self.eroare = None
		self.pauze = 0.0

	def _executa(self, ref, lot, gata):
		try:
			_verificaOprire()
			if self.eroare is not None:
				raise self.eroare
			cache = S._cache()
			_verificaOprire()
			incearca = getattr(cache, "tryImportEvents", None)
			if not callable(incearca):
				raise EroareEpg(E_NUCLEU)
			if ref is not None:
				n = incearca(ref, lot)
				if n == -1:
					return False
				self.total += n
		except Exception as e:
			self.eroare = e
		gata.set()
		return True

	def _trimite(self, ref=None, lot=None, asteapta=False):
		_verificaOprire()
		if self.eroare is not None:
			raise self.eroare
		gata = threading.Event()
		inceput = time.monotonic()
		if threading.current_thread() is threading.main_thread():
			if not self._executa(ref, lot, gata):
				# The normal path is the worker; a synchronous call cannot wait for the UI.
				raise EroareEpg(E_NUCLEU)
		else:
			t = time.monotonic()
			while True:
				_verificaOprire()
				self._verificaAsteptare(inceput)
				try:
					_cereri_cache.put((self, ref, lot, gata), timeout=0.1)
					break
				except queue.Full:
					pass
			self._verificaAsteptare(inceput)
			self.pauze += time.monotonic() - t
			_trezesteCache()
		if asteapta:
			t = time.monotonic()
			while not gata.wait(0.1):
				_verificaOprire()
				self._verificaAsteptare(inceput)
			self._verificaAsteptare(inceput)
			self.pauze += time.monotonic() - t
		_verificaOprire()
		if self.eroare is not None:
			raise self.eroare

	def _verificaAsteptare(self, inceput):
		_verificaOprire()
		if time.monotonic() - inceput > TERMEN_CACHE_S:
			self.eroare = EroareEpg("cache")
			raise self.eroare

	def importEvents(self, ref, lot):
		self._trimite(ref, lot)
		return 0

	def gata(self):
		self._trimite(asteapta=True)
		return self.total


def _importaPePrincipal():
	global _lot_ocupat
	if threading.current_thread() is not threading.main_thread():
		return
	inceput = time.monotonic()
	for _i in range(MAX_LOTURI):
		if _lot_ocupat is None:
			try:
				_lot_ocupat = _cereri_cache.get_nowait()
			except queue.Empty:
				break
		cache, ref, lot, gata = _lot_ocupat
		if not cache._executa(ref, lot, gata):
			break
		_lot_ocupat = None
		if time.monotonic() - inceput >= 0.01:
			break


def areDeLucratPePrincipal():
	"""PRF0212C: HdsIptvLucru._laTic keeps the clock running while the guide has something to do on the enigma2 thread (announcing now/next
	after an import, batches to put in kernel); otherwise the clock stops."""
	return bool(_de_notificat) or _lot_ocupat is not None or not _cereri_cache.empty()


def _trezesteLucrul():
	"""From the guide thread: HdsIptvLucru._laTic (notifica, batches) runs soon on the enigma2 thread."""
	try:
		from Components import HdsIptvLucru
		HdsIptvLucru.trezeste()
	except (ImportError, AttributeError):
		pass


def _trezesteCache():
	global _trezire_cache
	with _lacat_trezire:
		if _trezire_cache or S.inchis():
			return
		_trezire_cache = True
	# a single wake-up per batch string: the _laTic clock starts and runs while batches wait (areDeLucratPePrincipal).
	_trezesteLucrul()
	try:
		from twisted.internet import reactor
		reactor.callFromThread(_ticCache)
	except (ImportError, AttributeError):
		with _lacat_trezire:
			_trezire_cache = False


def _ticCache():
	"""A single scheduled call, limited batches, no dependency on list clock."""
	global _trezire_cache
	_importaPePrincipal()
	with _lacat_trezire:
		if (_cereri_cache.empty() and _lot_ocupat is None) or S.inchis():
			_trezire_cache = False
			return
	try:
		from twisted.internet import reactor
		repeta = getattr(reactor, "callLater", None)
		if repeta is not None:
			repeta(0.05 if _lot_ocupat is not None else 0.001, _ticCache)
		else:
			reactor.callFromThread(_ticCache)
	except (ImportError, AttributeError):
		with _lacat_trezire:
			_trezire_cache = False


class EroareEpg(Exception):
	def __init__(self, mesaj):
		Exception.__init__(self, mesaj)
		self.mesaj = mesaj


class _FaraEpg(int):
	"""Keeps numeric contract 0, with diagnostics for worker and direct callers."""
	def __new__(cls, stare, mesaj):
		rez = int.__new__(cls, 0)
		rez.epg_stare, rez.epg_mesaj = stare, mesaj
		return rez


def adresaEpg(s):
	"""url-tvg of the playlist or account's xmltv.php. http(s) only, no local files."""
	adresa = s.get("epg_personal") or s.get("epg_url") or ""
	if not adresa and s.get("fel") == "xtream":
		baza = s.get("baza") or C._baze(s.get("server") or "")[0]
		adresa = "%s/xmltv.php?%s" % (baza.rstrip("/"), urlencode({
			"username": s.get("utilizator") or "", "password": s.get("parola") or ""}))
	if isinstance(adresa, str) and adresa.lower().startswith(("http://", "https://")):
		return I.adresaListaBuna(adresa)
	return None


def decalaj():
	"""Seconds added to internet TV guide hours (config.usage.hds_iptv_decalaj_epg, 0.7.5, IPI): for providers that write the time
	incorrectly in XMLTV (missing zone or other). 0 = no offset (factory); between -12 and +12 hours."""
	import sys
	cfg = sys.modules.get("Components.config")    # on receiver it is always loaded; nothing is imported here (EPG thread memory).
	try:
		ore = float(cfg.config.usage.hds_iptv_decalaj_epg.value)
	except (AttributeError, KeyError, TypeError, ValueError):
		return 0
	return int(max(-12.0, min(12.0, ore)) * 3600)


def _ora(text):
	m = _DATA.match((text or "").strip())
	if m is None:
		return None
	t = m.group(1)
	try:
		if t.isascii():
			# digits directly, without strptime (on receiver it was half the thread time); datetime refuses the same data as
			# strptime on 14 digits: month 0 or 13, day 31 in November, hour 24, minute 60, second 60 or 61, year 0000.
			d = datetime.datetime(int(t[:4]), int(t[4:6]), int(t[6:8]), int(t[8:10]), int(t[10:12]), int(t[12:]))
		else:
			d = datetime.datetime.strptime(t, "%Y%m%d%H%M%S")  # other Unicode digits: as before.
		secunde = calendar.timegm(d.timetuple())
		zona = m.group(2)
		if zona and zona != "Z":
			ore, minute = int(zona[1:3]), int(zona[3:5])
			if ore > 23 or minute > 59:
				return None
			secunde -= (ore * 3600 + minute * 60) * (1 if zona[0] == "+" else -1)
		return secunde
	except (ValueError, OverflowError):
		return None


# 0.7.5 (IPI): broad matching by name, for channels without tvg-id (config.usage.hds_iptv_epg_larg): without quality signs (HD, FHD,
# 4K, HEVC...), without diacritics and signs, without country prefix. Two different countries under the same name (RO: Sport 1, HU: Sport
# 1) do not match at all; quality variants of the same channel (RO: PRO TV HD, RO: PRO TV FHD) receive the same guide (at most 8).
_CALITATE = re.compile(r"(?<![a-z0-9])(?:u?hd|fhd|sd|4k|8k|uhd|hevc|h\.?26[45]|hdr(?:10)?|raw|backup|multi(?:sub|audio)?|\d{2,3}\s?fps|1080[pi]?|720[pi]?|2160p?)(?![a-z0-9])")
_PREFIX = re.compile(r"^\s*(?:[\[(|]\s*)?([a-z]{2,3})\s*(?:[\])|:]|\s-\s|\s\|)\s*")
_SEMNE_NUME = re.compile(r"[^a-z0-9]+")
MAX_LARG = 8


def potrivireLarga():
	import sys
	cfg = sys.modules.get("Components.config")
	try:
		return bool(cfg.config.usage.hds_iptv_epg_larg.value)
	except (AttributeError, KeyError):
		return True


def _numeLarg(text):
	"""-> (country prefix or "", broad key); "" key when nothing remains."""
	t = (text or "")[:256]
	if not t.isascii():
		import unicodedata
		t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii")
	t = t.casefold()
	if t.isalnum():
		# After ASCII conversion, word boundaries are only its ends.
		return "", "" if _CALITATE.fullmatch(t) else t
	m = _PREFIX.match(t)
	prefix = ""
	if m:
		prefix, t = m.group(1), t[m.end():]
	t = _CALITATE.sub(" ", t)
	return prefix, _SEMNE_NUME.sub("", t)


def _nume(text):
	return " ".join((text or "").casefold().split())[:256]


def _dormi(secunde):
	time.sleep(secunde)


class _Ritm:
	"""EPG thread pauses. The interface thread takes the GIL only when the EPG thread lets it: during a network wait or a real
	sleep. Without pauses, the analysis held it almost all the time, and the interface thread waited for the GIL after every
	call that releases it (a file read, a poll), as many times as needed. after(t) adds the time worked since t; when it exceeds
	PAS_LUCRU_S, it sleeps PAUZA_RAPORT of it (at most PAUZA_MAX_S). The frequency governor sees a load of ~50% and lowers the
	clock (Viper 4K: more 400-600 than 1200 MHz), so work takes longer than at full clock; with a pause after every chunk of 64
	KB it was even worse (only 400 MHz, ~300 s); with chunks of 0,25 s and past shows skipped, ~210 s (the effect of single chunks
	was not measured separately). pauses = accumulated sleep, removed from the total download term."""

	def __init__(self, dormi=None):
		self.dormi = _dormi if dormi is None else dormi
		self.pauze = 0.0
		self.lucru = 0.0

	def dupa(self, t):
		self.lucru += time.monotonic() - t
		try:
			from Tools.HdsFereastraZap import cedeaza
		except ImportError:
			pass
		else:
			def continua():
				_verificaOprire()
				return True
			self.pauze += cedeaza(continua, dormi=self.dormi)
		from Tools.HdsRaspunsTaste import limita_s
		if self.lucru < limita_s(.002, .006):
			return
		p = min(PAUZA_MAX_S, self.lucru * PAUZA_RAPORT)
		self.lucru = 0.0
		if p > 0:
			self.dormi(p)
			self.pauze += p


class _BugetEpg:
	"""Network is charged only around open/read1, never between yields. Local
	work has its own ceiling, including the consumer, with existing pauses
	subtracted. Checks are after every call/chunk; socket keeps blocked read timeout."""
	def __init__(self, ritm=None):
		self.ritm = ritm
		self.retea = self.lucru = 0.0
		self.max_lucru = TERMEN_LUCRU_S * _factorProcesor()

	def citit(self, inceput):
		_verificaOprire()
		durata = max(0.0, time.monotonic() - inceput)
		self.retea += durata
		if durata > TERMEN_CITIRE_S or self.retea > TERMEN_TOTAL_S:
			raise EroareEpg("termen")

	def incepe(self):
		return time.monotonic(), self.ritm.pauze if self.ritm else 0.0

	def lucrat(self, reper):
		_verificaOprire()
		t, pauze = reper
		pauze = (self.ritm.pauze if self.ritm else 0.0) - pauze
		self.lucru += max(0.0, time.monotonic() - t - pauze)
		if self.lucru > self.max_lucru:
			raise EroareEpg("lucru")


def _bucati(f, inceput, ritm=None, buget=None):
	"""Gzip limited to one chunk. start remains for old callers, it is not a wall term."""
	buget = _BugetEpg(ritm) if buget is None else buget
	n = total = 0
	dec = None
	prima = True
	prefix = b""
	citeste = getattr(f, "read1", f.read)  # a single recv: a server that drips bytes does not hide the total term.
	while True:
		_verificaOprire()
		t = time.monotonic()
		b = citeste(BUCATA)
		buget.citit(t)
		if not b:
			break
		n += len(b)
		if n > MAX_COMPRIMAT:
			raise EroareEpg("intrare")
		reper = buget.incepe()
		if prima:
			b = prefix + b
			if len(b) < 2:
				prefix = b
				buget.lucrat(reper)
				continue
			# We make no assumptions about the URL extension; the first two bytes may arrive separately.
			prima = False
			if b.startswith(b"\x1f\x8b"):
				dec = zlib.decompressobj(31)
		if dec is None:
			total += len(b)
			if total > MAX_XML:
				raise EroareEpg("xml")
			yield b
			buget.lucrat(reper)
		else:
			while b:
				_verificaOprire()
				if dec.eof:
					dec = zlib.decompressobj(31)  # membri gzip concatenati
				x = dec.decompress(b, BUCATA)
				b = dec.unused_data if dec.eof else dec.unconsumed_tail
				total += len(x)
				if total > MAX_XML:
					raise EroareEpg("xml")
				if x:
					yield x
				buget.lucrat(reper)
				reper = buget.incepe()
	if dec is not None and not dec.eof:
		raise EroareEpg("gzip")
	if prima and prefix:
		reper = buget.incepe()
		yield prefix
		buget.lucrat(reper)


class _Xmltv:
	def __init__(self, s, canale, cache, acum, ritm=None, harta=None, directe=None):
		"""map: (ids, names, broad) made by a previous _Xmltv for the same list (_hartaPastrata); then channels is
		not read again. Map does not change after it is made (only read), so it can be used for multiple imports."""
		self.sid, self.cache, self.acum = s["id"], cache, acum
		self.directe = _directeXtream(s) if directe is None else directe
		self.extinse = {}
		self._inceput_monoton = time.monotonic()
		self.iduri, self.nume, self.legate = {}, {}, {}
		self.numar, self.loturi = {}, OrderedDict()
		self.cu_canal = set()      # channels in the list that have a <channel> in the file (XMLTV writes them before shows).
		self.pe_canal = None       # each channel's share of MAX_EVENIMENTE, calculated at the first show.
		self.ore, self.dupa_nume = {}, {}   # memory of _ora and the channel name search from <programme>.
		try:
			self.alese = canaleAlese()
		except Exception:
			self.alese = set()
		self.total = self.importate = self.canale_xml = 0
		self.postere = None
		self.are_programe = self.are_asocieri = False
		self.octeti = 0
		self.copie = None          # PRF0112C: _Copie, which also writes to file each batch sent to the cache.
		self.decalaj = decalaj()
		self.stiva, self.canal, self.program, self.camp, self.text = [], None, None, None, ""
		if harta is not None:
			self.iduri, self.nume, self.larg = harta
		else:
			self._harta(canale, ritm)
		self.parser = expat.ParserCreate()
		self.parser.StartElementHandler = self._incepe
		self.parser.EndElementHandler = self._termina
		# text is requested only while a kept field is open (_incepe/_termina): without a callback for every space between
		# elements and for texts that are not kept (categories, actors, photos).
		self.parser.CharacterDataHandler = None
		self.parser.StartDoctypeDeclHandler = self._doctype
		self.parser.EntityDeclHandler = self._dtd
		self.parser.ExternalEntityRefHandler = self._dtd

	def harta(self):
		"""(ids, names, broad), for _hartaPastrata."""
		return self.iduri, self.nume, self.larg

	def _harta(self, canale, ritm):
		"""List map: tvg-id, exact name, and broad key -> list channel references."""
		self.larg = {} if potrivireLarga() else None   # broad key -> (country prefixes, channels without tvg-id).
		t = time.monotonic()
		for i, c in enumerate(canale[:I.MAX_CANALE]):
			_verificaOprire()
			if ritm is not None and i and not i % PAS_CANALE:
				ritm.dupa(t)
				t = time.monotonic()
			if not isinstance(c, (list, tuple)) or len(c) < 4 or not I.cheieBuna(c[0]):
				continue
			meta = c[4] if len(c) > 4 and isinstance(c[4], dict) else {}
			ref = I.refCanal(self.sid, c[0], meta=meta)
			tvg = meta.get("tvg_id")
			if isinstance(tvg, str) and tvg.strip():
				chei = self.iduri.setdefault(tvg.strip()[:256], [])
				if len(chei) < 8 and ref not in chei:
					chei.append(ref)
			nume = _nume(c[1])
			if nume:
				# Ambiguous name does not arbitrarily choose another channel; explicit identifier has priority.
				self.nume[nume] = ref if nume not in self.nume else None
			if self.larg is not None and not (isinstance(tvg, str) and tvg.strip()):
				prefix, cheie = _numeLarg(c[1])
				if cheie:
					tari, refs = self.larg.setdefault(cheie, (set(), []))
					tari.add(prefix)
					if len(refs) < MAX_LARG:
						refs.append(ref)


	def _largi(self, text):
		"""Channels without tvg-id with the same broad key, only from a single country. -> list (possibly empty)."""
		if not self.larg:
			return []
		exact = _nume(text)
		if exact in self.nume and self.nume[exact] is None:
			return []           # same name written exactly for two channels: old rule, no guessed guide.
		prefix, cheie = _numeLarg(text)
		tari, refs = self.larg.get(cheie, (None, None)) if cheie else (None, None)
		if not refs or len(tari) > 1 or (prefix and prefix not in tari and "" not in tari):
			return []
		return list(refs)

	def citeste(self, b, gata=False):
		self.octeti += len(b)
		self.parser.Parse(b, gata)
		# Expat waits for the end of an attribute/comment/token before the callback. We do not let a
		# single hostile token aggregate the entire document in its internal buffer.
		if self.octeti - self.parser.CurrentByteIndex > BUCATA:
			raise EroareEpg("jeton")


	def _doctype(self, nume, sistem, public, are_subset):
		# <!DOCTYPE tv SYSTEM "xmltv.dtd"> is the usual head of XMLTV files (external DTD is not read); an internal subset, the
		# place for entities that inflate, remains refused, as is any declared entity.
		if are_subset:
			raise EroareEpg("DTD")

	def _dtd(self, *args):
		raise EroareEpg("DTD")


	def _incepe(self, tag, attr):
		stiva = self.stiva
		stiva.append(tag)
		n = len(stiva)
		if n > MAX_ADANCIME:
			raise EroareEpg("adancime")
		if n == 1 and tag != "tv":
			raise EroareEpg("radacina")
		if attr and (len(attr) > 32 or max(map(len, attr)) > 128 or max(map(len, attr.values())) > 4096):
			raise EroareEpg("atribute")
		if n == 2:
			if tag == "channel":
				self.canale_xml += 1
				if self.canale_xml > MAX_CANALE_XML:
					raise EroareEpg("canale")
				self.canal = {"id": attr.get("id", "")[:256], "ref": None}
			elif tag == "programme":
				self.are_programe = True
				if self.pe_canal is None:
					self._imparte()      # at the first show, linked or not, as before.
				cid = attr.get("channel", "")[:256]
				refs = self._refs(cid)
				if refs:
					self.are_asocieri = True
				# without linked channel, with all its channels full, already finished, over ZILE days or with bad times: nothing
				# to import, so no texts to add (subscriptions also send past days: on receiver 160.000 of shows for 17.600)
				if refs and self.total < MAX_EVENIMENTE and any(
						self.numar.get(ref, 0) < (PE_CANAL_ALES if ref in self.alese else self.pe_canal) for ref in refs):
					start, stop = attr.get("start", "")[:40], attr.get("stop", "")[:40]
					if self._fereastra(start, stop) is not None:
						self.program = {"id": cid, "start": start, "stop": stop, "refs": refs}
		elif n == 3 and tag == "icon" and self.program is not None:
			# Channel icons and rating icons are unrelated to the programme.
			if self.postere is None:
				from Components import HdsPostere
				self.postere = HdsPostere if HdsPostere.activ() else False
			src = attr.get("src", "").strip()
			if self.postere and len(src) <= 1024 and src.startswith(("https://", "http://")):
				self.program.setdefault("icon", src)
		elif n == 3 and ((self.canal is not None and tag == "display-name") or
				(self.program is not None and tag in ("title", "sub-title", "desc"))):
			self.camp, self.text = tag, ""
			self.parser.CharacterDataHandler = self._text


	def _text(self, text):
		if self.camp is not None and len(self.text) < MAX_TEXTE:
			self.text += text[:MAX_TEXTE - len(self.text)]


	def _termina(self, tag):
		n = len(self.stiva)
		if n == 3 and self.camp == tag:
			# Wait for the complete XML field: Expat can split a damaged pair.
			self.text = repair_label(self.text)
			if self.canal is not None:
				ref = self.nume.get(_nume(self.text))
				if ref and self.canal["ref"] is None:
					self.canal["ref"] = ref
				elif self.canal["ref"] is None and self.canal.get("larg") is None:
					self.canal["larg"] = self._largi(self.text)
			elif self.program is not None and tag not in self.program:
				self.program[tag] = self.text.strip()
			self.camp, self.text = None, ""
			self.parser.CharacterDataHandler = None
		elif n == 2:
			if tag == "channel" and self.canal is not None:
				cid = self.canal["id"]
				if cid and cid not in self.iduri and self.canal["ref"]:
					self.legate[cid] = [self.canal["ref"]]
				elif cid and cid not in self.iduri and self.canal.get("larg"):
					self.legate[cid] = self.canal["larg"]
				if self.iduri.get(cid) or self.legate.get(cid):
					self.are_asocieri = True
				if self.cu_canal is not None and len(self.cu_canal) < I.MAX_CANALE:
					self.cu_canal.update(self._cuDirecte(cid, self.iduri.get(cid) or self.legate.get(cid) or ()))
				self.canal = None
			elif tag == "programme" and self.program is not None:
				self._eveniment(self.program)
				self.program = None
		self.stiva.pop()


	def _imparte(self):
		"""Each channel's share of MAX_EVENIMENTE, at the first show in the file (channels seen until then in <channel>)."""
		alese = len(self.alese & self.cu_canal) if self.cu_canal else 0
		rest = max(0, MAX_EVENIMENTE - alese * PE_CANAL_ALES)
		altele = len(self.cu_canal) - alese if self.cu_canal else 0
		self.pe_canal = max(MIN_PE_CANAL, min(MAX_PE_CANAL, rest // altele)) if altele > 0 else MAX_PE_CANAL
		self.cu_canal = None


	def _cuDirecte(self, cid, refs):
		# Reused map belongs to source list. Bouquets can change
		# independently, so only extend search result from this import.
		if not self.directe or not refs:
			return refs
		vechi = self.extinse.get(cid)
		if vechi and vechi[0] is refs:
			return vechi[1]
		rez = list(refs)
		for ref in refs:
			_, cheie = I.desparteCale(ref)
			for directa in self.directe.get(cheie, ()):
				if not ref.startswith(directa):
					rez.append(directa)
		if len(rez) > len(refs) and len(self.extinse) < I.MAX_CANALE:
			self.extinse[cid] = refs, rez
		return rez

	def _refs(self, cid):
		"""List channels by channel="cid": tvg-id, then <channel> with appropriate name, then cid itself as name (exact or
		broad). Name search is file-independent, so it is cached; links increase with each <channel>, so it is always read."""
		refs = self.iduri.get(cid) or self.legate.get(cid)
		if refs:
			return self._cuDirecte(cid, refs)
		try:
			return self.dupa_nume[cid]
		except KeyError:
			pass
		ref = self.nume.get(_nume(cid))
		refs = [ref] if ref else (self._largi(cid) or ())   # () common for those without a pair, usually the majority.
		if len(self.dupa_nume) >= MAX_CID:
			self.dupa_nume.clear()
		self.dupa_nume[cid] = self._cuDirecte(cid, refs)
		return self.dupa_nume[cid]


	def _ora(self, text):
		try:
			return self.ore[text]
		except KeyError:
			pass
		if len(self.ore) >= MAX_ORE:
			self.ore.clear()
		r = self.ore[text] = _ora(text)
		return r


	def _fereastra(self, start, stop):
		"""(start, end) in seconds, with offset, or None when the event does not fit: bad hours, zero/negative duration, over a
		day, already finished, or starting after DAYS days."""
		start, stop = self._ora(start), self._ora(stop)
		if start is None or stop is None:
			return None
		if self.decalaj:
			start, stop = start + self.decalaj, stop + self.decalaj
		# Events finished while the guide is being read do not consume the channel quota.
		acum = self.acum + max(0.0, time.monotonic() - self._inceput_monoton)
		if stop <= start or stop - start > 24 * 3600 or stop <= acum or start > self.acum + ZILE * 86400:
			return None
		return start, stop


	def _eveniment(self, p):
		if self.total >= MAX_EVENIMENTE:
			return
		if self.pe_canal is None:
			self._imparte()
		cid = p["id"]
		refs = p.get("refs")
		if refs is None:
			refs = self._refs(cid)
		ore = self._fereastra(p["start"], p["stop"])
		if not refs or ore is None or not p.get("title"):
			return
		start, stop = ore
		eid = zlib.crc32((cid + "/" + str(start)).encode("utf-8")) & 65535 or 1
		eveniment = (start, stop - start, p["title"][:240], p.get("sub-title", "")[:240], p.get("desc", "")[:1800], eid)
		if self.postere and p.get("icon"):
			self.postere.memoreazaEpg(start, stop - start, eid, p["icon"], self.acum)
		for ref in refs:
			if self.total >= MAX_EVENIMENTE or self.numar.get(ref, 0) >= (PE_CANAL_ALES if ref in self.alese else self.pe_canal):
				continue
			self.total += 1
			self.numar[ref] = self.numar.get(ref, 0) + 1
			if ref not in self.loturi and len(self.loturi) >= MAX_LOTURI:
				cheie, lot = self.loturi.popitem(last=False)
				self.importate += self._trimite(cheie, lot)
			lot = self.loturi.setdefault(ref, [])
			lot.append(eveniment)
			if len(lot) >= LOT:
				self.importate += self._trimite(ref, self.loturi.pop(ref))


	def _trimite(self, ref, lot):
		if self.copie is not None:
			self.copie.scrie(ref, lot)
		return self.cache.importEvents(ref, lot)

	def gata(self):
		for ref, lot in self.loturi.items():
			self.importate += self._trimite(ref, lot)
		self.loturi.clear()
		return self.importate


# 0.7.7 (EPG3): the list map (_Xmltv._map: tvg-id, exact names and broad keys of those ~29.000 channels of a large
# subscription) costs ~6,6 s of processor on a Viper 4K at each import, even when the list is the same: at each attempt
# retried after a network drop (_withRetries) and at the daily refresh of an unchanged list. The map of the last import
# is kept (only one: ~8 MB on receiver at 29.000 channels), with the key (source, broad match, file byte signature);
# another list or another source replaces it. The import after an interface restart does it again (memory is lost); there
# only less work helps (HdsIptvSurse._encode: 5,7 s -> 4,2 s on receiver at 29.000 channels).
_HARTA = [None]                    # (key, (ids, names, broad)) or None; only the EPG thread (_bucla) touches it.


def _cheieHarta(sid, octeti, larg):
	if octeti is None:
		return None
	import hashlib
	return (sid, bool(larg), hashlib.blake2b(octeti, digest_size=20).digest())


def _hartaPastrata(cheie):
	"""Map kept for key, or None; for a new key, the old one is forgotten before creating another (memory)."""
	p = _HARTA[0]
	if p is not None and cheie is not None and p[0] == cheie:
		return p[1]
	_HARTA[0] = None
	return None


def _pastreazaHarta(cheie, harta):
	_HARTA[0] = (cheie, harta)


# PRF0112C: copy of the guide already matched to channels. On ZGEMMA H8.2H Plus .129 (a large IPTV source) the HdsIptvEpg thread
# took 20-33% of a core from ~150 s to ~700 s after EVERY interface startup (XMLTV download and analysis, ~120 s of processor),
# because the internet guide stays only in the interface memory. Now the full import also writes a copy of the batches
# sent to the cache (gzip, marshal: only ref and shows, without addresses), next to epg.dat; the guide requested
# alone after startup (HdsIptvLucru._daily, "ghid_pornire") resumes it if it is from the last COPIE_VALABILA_S, for the same
# source, same guide address (as sum), same channel list, same match, same offset and same chosen channels. Daily refresh and
# any request from the page or screens download again, as before. Shows finished in the meantime are no longer imported.
COPIE_VALABILA_S = 24 * 3600
COPIE_PREFIX = "hds-iptv-ghid-"
COPIE_VERSIUNE = 1
COPIE_MIN_LIBER = 64 * 1024 * 1024    # copy is written only with that much free space (and stops below half of it).
COPIE_DOSAR = "/home/root"


def _dosarCopie():
	"""Guide file folder (epg.dat: config.misc.epgcache_filename, set by HdsEpgSalvare), otherwise COPIE_DOSAR."""
	import os
	import sys
	cfg = sys.modules.get("Components.config")
	try:
		d = os.path.dirname(cfg.config.misc.epgcache_filename.value)
		if d and os.path.isdir(d):
			return d
	except (AttributeError, KeyError, TypeError, ValueError):
		pass
	return COPIE_DOSAR


def _caleCopie(sid):
	import os
	return os.path.join(_dosarCopie(), COPIE_PREFIX + sid + ".gz")


def _liber(dosar):
	import os
	try:
		st = os.statvfs(dosar)
		return st.f_bavail * st.f_frsize
	except (OSError, AttributeError):
		return 0


def _semnCopie(s, cheie, directe=None):
	"""What must match copy: source, guide address (sum), map (wide match, list sum), offset, chosen
	channels, and direct stream headers (sum)."""
	import hashlib
	adresa = adresaEpg(s) or ""
	try:
		alese = sorted(canaleAlese())
	except Exception:
		alese = []
	if directe:
		alese.extend(k + "/" + r for k in sorted(directe) for r in sorted(directe[k]))
	return (COPIE_VERSIUNE, s["id"], hashlib.blake2b(adresa.encode("utf-8"), digest_size=16).digest(), bool(cheie[1]),
		cheie[2], decalaj(), hashlib.blake2b("\n".join(alese).encode("utf-8"), digest_size=16).digest())


class _Copie(object):
	"""Batches sent to the cache, also written to a .new file; renamed only at the end of the import (a full copy or
	nothing). A write error stops only the copy, not the import."""

	def __init__(self, cale, semn):
		import gzip
		import marshal
		import os
		self.cale, self.nou = cale, cale + ".nou"
		self.dosar = os.path.dirname(cale)
		self._marshal = marshal
		self.n = 0
		self.f = gzip.open(self.nou, "wb", compresslevel=3)
		marshal.dump((semn, time.time()), self.f)

	@classmethod
	def deschide(cls, sid, semn):
		try:
			cale = _caleCopie(sid)
			import os
			if _liber(os.path.dirname(cale)) < COPIE_MIN_LIBER:
				return None
			return cls(cale, semn)
		except Exception as e:
			print("[HdsIptvEpg] copia ghidului: %s" % type(e).__name__)
			return None

	def scrie(self, ref, lot):
		if self.f is None:
			return
		try:
			self._marshal.dump((ref, list(lot)), self.f)
			self.n += 1
			if self.n % 256 == 0 and _liber(self.dosar) < COPIE_MIN_LIBER // 2:
				raise IOError("loc")
		except Exception as e:
			print("[HdsIptvEpg] copia ghidului oprita: %s" % type(e).__name__)
			self.renunta()

	def termina(self):
		import os
		if self.f is None:
			return False
		try:
			self._marshal.dump(None, self.f)
			self.f.close()
			self.f = None
			os.replace(self.nou, self.cale)
			_curataCopii(self.dosar)
			return True
		except Exception as e:
			print("[HdsIptvEpg] copia ghidului: %s" % type(e).__name__)
			self.renunta()
			return False

	def renunta(self):
		import os
		f, self.f = self.f, None
		if f is not None:
			try:
				f.close()
			except Exception:
				pass
		try:
			os.remove(self.nou)
		except OSError:
			pass


def _curataCopii(dosar):
	"""Copies of sources no longer in the list (deleted by user) are removed from disk, as well as .new files left from a crash."""
	import os
	try:
		with I._LACAT:
			ids = set(s.get("id") for s in I.citesteSurse())
		for n in os.listdir(dosar):
			if not n.startswith(COPIE_PREFIX):
				continue
			sid = n[len(COPIE_PREFIX):].split(".", 1)[0]
			if sid not in ids or n.endswith(".nou"):
				try:
					os.remove(os.path.join(dosar, n))
				except OSError:
					pass
	except Exception as e:
		print("[HdsIptvEpg] curatenia copiilor ghidului: %s" % type(e).__name__)


def _reiaCopia(sid, semn, cache, acum=None):
	"""Events from the copy (those not finished), sent to the cache as in import. -> their number, or None when the
	copy is missing, different, old, unfinished, or has no events (then the guide is downloaded, as before)."""
	import gzip
	import marshal
	try:
		f = gzip.open(_caleCopie(sid), "rb")
	except (IOError, OSError):
		return None
	acum = time.time() if acum is None else acum
	n = 0
	ritm = _Ritm()
	try:
		with f:
			cap = marshal.load(f)
			if not (isinstance(cap, tuple) and len(cap) == 2 and cap[0] == semn and 0 <= acum - cap[1] < COPIE_VALABILA_S):
				return None
			while True:
				_verificaOprire()
				t = time.monotonic()
				rec = marshal.load(f)
				if rec is None:
					break
				ref, lot = rec
				lot = [e for e in lot if e[0] + e[1] > acum]
				if lot:
					cache.importEvents(ref, lot)
					n += len(lot)
				ritm.dupa(t)
	except (_Oprit, EroareEpg):
		# A good copy does not become invalid because the local import/queue did not respond.
		raise
	except Exception as e:
		# unfinished (EOFError) or corrupted: nothing to keep from here; what was already sent remains, download overwrites.
		print("[HdsIptvEpg] copia ghidului: %s" % type(e).__name__)
		return None
	if not n:
		return None
	print("[HdsIptvEpg] sursa %s: ghidul din copie, %d emisiuni" % (sid, n))
	return cache.gata() if isinstance(cache, _CachePrincipal) else n


def lucreaza(s, canale, cache=None):
	"""One source on the EPG thread. Result: number of imported events; errors remain without URL.
	PRF0112C: with s["_from_copy"] (guide requested alone after boot) it first resumes the guide copy (_reiaCopia)."""
	_verificaOprire()
	din_copie = bool(s.pop("_din_copie", False)) if isinstance(s, dict) else False
	adresa = adresaEpg(s)
	if adresa is None:
		return _FaraEpg("fara_sursa", E_SURSA)
	if cache is None:
		cache = _CachePrincipal()
	if cache is None or not hasattr(cache, "importEvents"):
		raise EroareEpg(E_NUCLEU)
	harta = cheie = None
	directe = _directeXtream(s)
	if canale is None:
		# map from the previous import, if the list file has the same bytes (then the list is not even read).
		octeti = I.octetiCanale(s["id"])
		cheie = _cheieHarta(s["id"], octeti, potrivireLarga())
		if din_copie and cheie is not None:
			if isinstance(cache, _CachePrincipal):
				cache._trimite(asteapta=True)
			n = _reiaCopia(s["id"], _semnCopie(s, cheie, directe), cache)
			if n is not None:
				if isinstance(cache, _CachePrincipal):
					cache.eroare = _Oprit()
				return n
		harta = _hartaPastrata(cheie)
		if harta is None:
			# without file, the (empty) list comes as before, from citesteCanale
			canale = I.canaleDinOcteti(octeti) if octeti is not None else I.citesteCanale(s["id"])
		octeti = None
		if harta is None and not canale:
			return _FaraEpg("fara_canale", E_CANALE)
	elif not canale:
		return _FaraEpg("fara_canale", E_CANALE)
	if isinstance(cache, _CachePrincipal):
		cache._trimite(asteapta=True)
	inceput = time.monotonic()
	ritm = _Ritm()
	buget = _BugetEpg(ritm)
	reper = buget.incepe()
	xml = _Xmltv(s, canale, cache, time.time(), ritm, harta, directe)
	canale = None  # after mapping we release the list read from JSON, including all stream URLs.
	if cheie is not None and harta is None:
		_pastreazaHarta((cheie[0], xml.larg is not None, cheie[2]), xml.harta())
	if cheie is not None:
		xml.copie = _Copie.deschide(s["id"], _semnCopie(s, cheie, directe))
	try:
		buget.lucrat(reper)
		t = time.monotonic()
		with C.deschide(adresa, C.anteteSursa(s), termen=TERMEN_CITIRE_S) as f:
			buget.citit(t)
			for b in _bucati(f, inceput, ritm, buget):
				_verificaOprire()
				t = time.monotonic()
				pauze = cache.pauze if isinstance(cache, _CachePrincipal) else 0
				xml.citeste(b)
				asteptare = cache.pauze - pauze if isinstance(cache, _CachePrincipal) else 0
				# Queue is not network or parsing and does not yet request a CPU pause.
				ritm.pauze += asteptare
				ritm.dupa(t + asteptare)
			reper = buget.incepe()
			pauze = cache.pauze if isinstance(cache, _CachePrincipal) else 0
			xml.citeste(b"", True)
		if xml.are_programe and not xml.are_asocieri:
			return _FaraEpg("fara_asociere", E_ASOCIERE)
		if not xml.total:
			return _FaraEpg("fara_evenimente", E_GOL)
		n = xml.gata()
		rez = cache.gata() if isinstance(cache, _CachePrincipal) else n
		ritm.pauze += cache.pauze - pauze if isinstance(cache, _CachePrincipal) else 0
		buget.lucrat(reper)
		# xml.total: events sent; cache importEvents on the receiver (_CachePrincipal) returns 0, so n does not tell.
		if xml.copie is not None and xml.total:
			reper = buget.incepe()
			xml.copie.termina()
			buget.lucrat(reper)
		return rez
	finally:
		if xml.copie is not None:
			xml.copie.renunta()
		# An interrupted document leaves no batches for an already finished import.
		if isinstance(cache, _CachePrincipal):
			cache.eroare = _Oprit()


def _deReluat(e):
	"""Network drops are retried: broken link, server silent TERMEN_CITIRE_S, not responding or giving 5xx. No: a corrupted or too
	slow file in total (EroareEpg), account refused (401/403), certificate, too many connections."""
	if isinstance(e, EroareEpg):
		return False
	if isinstance(e, C.EroareIptv):
		cod = getattr(e, "cod", 0) or 0
		return e.mesaj == C.E_NU_RASPUNDE and (cod == 0 or (cod >= 500 and cod not in C.COD_CONEXIUNI))
	import http.client
	return isinstance(e, (OSError, http.client.HTTPException))


def _cuIncercari(s, canale, asteapta=time.sleep):
	"""work() for at most RETRIES times. Events imported before the failure remain; the second pass overwrites them."""
	for i in range(INCERCARI):
		_verificaOprire()
		try:
			return lucreaza(s, canale)
		except Exception as e:
			_verificaOprire()
			if i + 1 >= INCERCARI or not _deReluat(e):
				raise
			print("[HdsIptvEpg] sursa %s: %s, din nou peste %d s" % (s.get("id"), type(e).__name__, PAUZA_INCERCARE_S))
			if asteapta is time.sleep:
				S._oprire.wait(PAUZA_INCERCARE_S)
			else:
				asteapta(PAUZA_INCERCARE_S)


_CAMPURI_CONFIG = ("fel", "adresa", "server", "baza", "utilizator", "parola", "portal", "mac",
	"epg_personal", "epg_url", "user_agent", "referer", "x_user_agent", "stb_type")


def _configuratie(s):
	return tuple(s.get(k) or "" for k in _CAMPURI_CONFIG)


def _actuala(s):
	"""Only in worker, under I._LOCK: no result of another configuration or request."""
	curenta = I.sursa(s["id"])
	if curenta is None or _configuratie(curenta) != _configuratie(s):
		return False
	with _lacat:
		return s.get("_epg_generatie") == _generatii.get(s["id"])


def _stare(sid, stare, n=0, mesaj="", sursa=None):
	try:
		with I._LACAT:
			if sursa is not None and not _actuala(sursa):
				return _EXPIRATA
			inainte = I.sursa(sid) if sursa is not None else None
			scris = I.actualizeazaSursa(sid, epg_stare=stare, epg_evenimente=n, epg_mesaj=mesaj, epg_ora=int(time.time()))
			# request() does not wait for disk. If another request came during writing,
			# we withdraw only our own fields before publishing the result.
			if sursa is not None and not _actuala(sursa):
				_refaceStarea(sid, inainte, scris)
				return _EXPIRATA
			return scris
	except Exception as e:
		print("[HdsIptvEpg] salvarea starii: %s" % type(e).__name__)


_CAMPURI_STARE = ("epg_stare", "epg_evenimente", "epg_mesaj", "epg_ora")


def _revine(sid, inainte, scris):
	try:
		_refaceStarea(sid, inainte, scris)
	except Exception as e:
		print("[HdsIptvEpg] refacerea starii: %s" % type(e).__name__)


def _refaceLaIesire():
	# Network may remain blocked. Recovery does not depend on its return.
	incercare = _stare_de_refacut
	if incercare is not None:
		threading.Thread(target=_revine, args=incercare, name="HdsEpgStare", daemon=True).start()


S._la_oprire.append(_refaceLaIesire)


def _refaceStarea(sid, inainte, scris):
	"""Restores only its own interrupted state, without rewriting someone else's changes."""
	if inainte is None or scris is None:
		return
	with I._LACAT:
		surse = I.citesteSurse()
		for s in surse:
			if s.get("id") != sid:
				continue
			if _configuratie(s) != _configuratie(scris):
				return
			if any(s.get(k) != scris.get(k) for k in _CAMPURI_STARE):
				return
			for k in _CAMPURI_STARE:
				if k in inainte:
					s[k] = inainte[k]
				else:
					s.pop(k, None)
			I.scrieSurse(surse)
			return


def _bucla():
	global _fir, _in_lucru
	try:
		_lucreazaCoada()
	finally:
		with _lacat:
			if _fir is threading.current_thread():
				_fir, _in_lucru = None, None


def _lucreazaCoada():
	global _fir, _in_lucru, _de_notificat, _stare_de_refacut
	while True:
		with _lacat:
			if S.inchis():
				_coada.clear()
				_de_notificat = False
			if not _coada:
				_fir, _in_lucru = None, None
				return
			_in_lucru, (s, canale) = _coada.popitem(last=False)
		with I._LACAT:
			if S.inchis():
				continue
			inainte = I.sursa(_in_lucru)
			scris = _stare(_in_lucru, "lucreaza", sursa=s)
			if scris is _EXPIRATA:
				continue
			_stare_de_refacut = (_in_lucru, inainte, scris)
		try:
			_verificaOprire()
			n = _cuIncercari(s, canale)
			_verificaOprire()
			mesaj = "" if n else getattr(n, "epg_mesaj", E_GOL)
			with I._LACAT:
				_verificaOprire()
				scris = _stare(_in_lucru, "gata" if n else getattr(n, "epg_stare", "fara_evenimente"), n, E_GATA if n else mesaj, sursa=s)
				if scris is _EXPIRATA:
					continue
				_stare_de_refacut = (_in_lucru, inainte, scris)
				_verificaOprire()
		except _Oprit:
			_revine(_in_lucru, inainte, scris)
			continue
		except Exception as e:
			if S.inchis():
				_revine(_in_lucru, inainte, scris)
				continue
			n, mesaj = 0, E_NUCLEU if isinstance(e, EroareEpg) and e.mesaj == E_NUCLEU else E_ESUAT
			print("[HdsIptvEpg] sursa %s: %s %s" % (_in_lucru, type(e).__name__, e.mesaj if isinstance(e, EroareEpg) else ""))
			with I._LACAT:
				if S.inchis():
					_revine(_in_lucru, inainte, scris)
					continue
				scris = _stare(_in_lucru, "eroare", n, mesaj, sursa=s)
				if scris is _EXPIRATA:
					continue
				_stare_de_refacut = (_in_lucru, inainte, scris)
				if S.inchis():
					_revine(_in_lucru, inainte, scris)
					continue
		finally:
			_stare_de_refacut = None
		canale = None  # we do not keep the finished source list while the next one starts.
		with I._LACAT:
			if not _actuala(s):
				continue
			with _lacat:
				if S.inchis() or s.get("_epg_generatie") != _generatii.get(_in_lucru):
					continue
				_ultimele[_in_lucru] = (n, mesaj)
				if n:
					_de_notificat = True
				_ultimele.move_to_end(_in_lucru)
				while len(_ultimele) > I.MAX_SURSE:
					_ultimele.popitem(last=False)
		if n:
			_trezesteLucrul()


def cere(s, canale=None, din_copie=False):
	"""Puts source in queue and returns immediately. Network and analysis do not hold
	the UI thread. din_copie (PRF0112C, only guide requested alone after startup; or s["_from_copy"]): first the guide copy (_resumeCopy),
	if it is good; a regular request already in the queue for the same source remains regular."""
	global _fir, _generatie
	if not isinstance(s, dict) or not I._ID_SURSA.match(s.get("id", "")):
		return False
	try:
		adresaEpg(s)  # Missing URL is diagnosed and saved only by the worker.
	except Exception:
		return False
	with _lacat:
		if S.inchis():
			return False
		if s["id"] not in _coada and len(_coada) >= I.MAX_SURSE:
			return False
		# Regular call gives None: list is read only in worker, a single large source in RAM.
		# Compatibility with callers providing the list keeps at most two compact copies, without URLs.
		meta = None
		if canale is not None and sum(1 for _s, cs in _coada.values() if cs is not None) < MAX_SNAPSHOTURI:
			meta = []
			for c in canale[:I.MAX_CANALE]:
				if not isinstance(c, (list, tuple)) or len(c) < 4:
					continue
				tvg = c[4].get("tvg_id", "") if len(c) > 4 and isinstance(c[4], dict) else ""
				date = {"tvg_id": tvg[:256] if isinstance(tvg, str) else ""}
				ident = I.identitateEpg(c[4].get("epg_ref")) if len(c) > 4 and isinstance(c[4], dict) else None
				if ident:
					date["epg_ref"] = ident
				meta.append((c[0], c[1], "", "", date))
		din_copie = din_copie or bool(s.get("_din_copie"))
		copie = dict(s)
		copie.pop("_din_copie", None)
		_generatie += 1
		copie["_epg_generatie"] = _generatie
		_generatii[s["id"]] = _generatie
		_generatii.move_to_end(s["id"])
		while len(_generatii) > I.MAX_SURSE:
			_generatii.popitem(last=False)
		_ultimele.pop(s["id"], None)
		if din_copie and s["id"] not in _coada:
			copie["_din_copie"] = True
		_coada[s["id"]] = (copie, meta)
		if _fir is None:
			_fir = threading.Thread(target=_bucla, name="HdsIptvEpg")
			_fir.daemon = True
			_fir.start()
	return True


def ultimul(sid):
	"""(imported events, message to translate or '') of the last finished attempt."""
	with _lacat:
		return _ultimele.get(sid, (0, ""))


def notifica():
	"""On UI thread, from HdsIptvLucru._onTick: refreshes now/next after a new import."""
	global _de_notificat
	if threading.current_thread() is not threading.main_thread():
		return False
	_importaPePrincipal()
	if _de_notificat:
		S._cache()
	if S.inchis():
		with _lacat:
			_de_notificat = False
		return False
	with _lacat:
		if not _de_notificat:
			return False
		_de_notificat = False
	try:
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		if bara is None:
			with _lacat:
				_de_notificat = True
			return False
		for cheie in ("Event_Now", "Event_Next"):
			sursa = bara.session.screen.get(cheie)
			if sursa is not None:
				sursa.changed((sursa.CHANGED_ALL,))
		lista = getattr(getattr(bara, "servicelist", None), "servicelist", None)
		instanta = getattr(lista, "instance", None)
		if instanta is not None:
			instanta.invalidate()
		return True
	except Exception as e:
		print("[HdsIptvEpg] afisarea ghidului: %s" % type(e).__name__)
		return False
