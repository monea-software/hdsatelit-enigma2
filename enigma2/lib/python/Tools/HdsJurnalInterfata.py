# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only

"""Small log of the interface output, with passwords (and account from IPTV stream addresses) hidden before reaching the disk, as
in 0.7.7: the log goes to the team or the user posts it on the forum. In 0.7.8 and 0.7.9 they were in clear text (RULE 0); put back
in 0.8.0 (Eduard, 24.11.2026 11:39).

Eduard, 12.11.2026 19:17 and 19:19 ("I said everything, everything, everything"; "NO PASSWORDS, THAT'S IT"): the log
on the receiver keeps everything (access module rows, ECM, users, addresses, MACs, paths), only passwords become ***
(Components/HdsAsistentaControl.mascheazaParole). Before, they passed here and clean() from HdsBetaTester
and faraDatePersonale() from HdsDiagnostic; they remain upon departure, on paths exiting the receiver (tester
packets, QR codes, forum reports), so what goes public does not change.

The cost remains low even when a plugin writes a lot (report 388460, 0.7.3: the thread took 16% of a core on SF8008
while JediMakerXtream refreshed bouquets). Each row passes through the password filter (up to 12.11.2026 there were four
filters, ~70-90 us per row on PC, several times more on the receiver), so:
- filter results are remembered for repeating rows (68-88% of real log rows);
- filters have a time budget (on average BUGET_PROCENT of a core, with a burst of BUGET_RAFALA seconds). Above it,
  ordinary rows are counted and skipped, and in their place "N rows skipped" is written; error rows (and Traceback
  block) continue to pass through all filters, with their own reserve (BUGET_REZERVA), so they cannot keep
  the thread busy indefinitely.

Rows written one by one per channel or event (EPG, 0.7.7, support 058499: EPGImport wrote one row per unknown channel
and per rejected event, and channel verification 2 x 10.431 of rows in 9 s, so 2 MB and rotated log, with previous
evidence lost) are gathered into a summary (RANDURI_REZUMATE): the first row of a burst is written as is, the
following are counted without filters and their values are remembered; at the end of the burst (REZUMAT_LINISTE
seconds without another row of the same type, an import row starting with HOTARE_REZUMAT, shutdown) a row is
written with the count, interval and ALL values (channel names, references; long list continues on following rows),
passed through the password filter. For types with examples (rejected event messages) the count is kept per
different message, the first REZUMAT_EXEMPLE. The plugin screen (its 8 KB ring) does not change.

THE TAIL IN RAM (FLH2112A): on a receiver doing nothing special the log was written on flash 39 times in 5 minutes, a few
hundred bytes each time. The groups now go to CALE_COADA (tmpfs) and reach the flash together: every COADA_VARSTA_S, over
COADA_MAX, at exit, on request (pe_disc(), before anyone reads the log), at once for a stack or a started command
(COADA_ACUM: what is looked for after a sudden stop) and within COADA_ERORI_S for a row with an error word. It is a file, not
process memory, so an interface that crashes or is killed loses nothing: enigma2.sh and the watchdog add it to the log. A
power cut loses at most the last COADA_VARSTA_S of rows without errors. The complete log = the flash file, then the tail.
"""

import _thread
import atexit
import errno
import os
import re
import stat
import threading
import time
from collections import deque
from functools import lru_cache


CALE_JURNAL = "/home/root/logs/hds-interfata.log"
CALE_COADA = "/tmp/hds-interfata.coada"      # also in tools/enigma2.sh.in, tools/hds-raport.sh.in and hds-watchdog.py
COADA_MAX = 96 * 1024
COADA_VARSTA_S = 900.0
COADA_ERORI_S = 300.0
COADA_ACUM = (b"most recent call", b"] executing")
MAX_OCTETI = 2 * 1024 * 1024
MAX_RAND = 16 * 1024
GRUP_OCTETI = 64 * 1024
INTERVAL = 5.0
# Filter budget: how much filtering time accumulates per second (0.03 = 3% of a core), how much can accumulate
# when the log is quiet (a burst: startup, a zap, a short scan) and how much more error rows can take. Burst of
# 3 s: on receiver (Viper 4K V20, same chip as SF8008) a row costs ~3,6 ms, 40-50 times that of the PC (measured
# on the test receiver: old module took 36,5% of a core at 100 rows per second). Re-run with filters 50 times more expensive,
# real logs (and with a startup) pass with 3 s without any skipped row; with 2 s they skipped 12-280 rows.
BUGET_PROCENT = 0.03
BUGET_RAFALA = 3.0
BUGET_REZERVA = 0.5
# Filter result remembered: that many rows, only short ones (a 16 KiB row does not occupy memory).
CACHE_RANDURI = 1024
CACHE_LUNGIME = 512
# A Traceback block is kept until the first unindented row, but no more than that many rows.
BLOC_MAXIM = 200
_CITIRE = 64 * 1024
# Wait between reads when the pipe is empty: 0,25 s usually. After a large read (a wave: over a quarter of the pipe), reads are
# done at 20 ms while the wave lasts (and another 0,5 s after), otherwise the 64 KiB pipe fills up while waiting and
# writers lose rows, including error ones. The wave lasts as long as at least 4 KiB arrive between two reads (~200 KiB/s); a few
# rare rows after it do not keep it running, so in normal operation (a few KiB per second) it remains 0,25 s.
PAUZA = 0.25
VAL_OCTETI = 16 * 1024
VAL_TINE = 4 * 1024
VAL_PAUZA = 0.02
VAL_ASTEPTARI = 25
_ACTIV = None
_LACAT = threading.Lock()
_CONTROALE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f]")
# Beginning of a stack: Python Traceback and threads written by faulthandler ("Current thread 0x... (most recent call
# first):").
_STIVA = b"most recent call"
# Error words: same as in HdsBetaTester._ERROR_WORDS (who chooses logs to send), plus stack.
_EROARE_REZERVA = r"eroare|esec|eșec|error|fail|cazut|căzut|blocat|timeout|traceback|exception"
TEXT_SARITE = "[HdsJurnalInterfata] %d randuri sarite (prea multe pe secunda, erorile raman)"
# Some weather converters print their disabled state twice every second.
# Keep the first state and periodic counts; errors still pass immediately.
METEO_DEPANARE = (b"[TheWeather] DEBUG ", b"[TheWeather] current_dialog = ")
METEO_INTERVAL = 60.0
# Summary of lines written one per channel or event (see file header). Line start and type: "nume" = all values
# written in order (channel names, references); "exemple" = number per different message, first
# REZUMAT_EXEMPLE, and how many other messages followed. Texts are from EPGImport (OE-Alliance XMLTV-Import,
# plugin.py, EPGConfig.py, xmltvconverter.py) and the image (Navigation.py, lib/nav/core.cpp); if the plugin
# changes them, lines pass as before, one by one.
RANDURI_REZUMATE = (
	(METEO_DEPANARE[0], "exemple"),
	(METEO_DEPANARE[1], "exemple"),
	(b"[XMLTVConverter] Unknown channel: ", "nume"),
	(b"Serviceref not in bouquets: ", "nume"),
	(b"Serviceref is in ignore list:", "nume"),
	(b"Invalid serviceref string: ", "nume"),
	(b"record returned non-zero (simulat): ", "nume"),
	(b"[EPGImport] INFO : skipping ", "nume"),
	(b"[XMLTVConverter] Skipping event with invalid timing: ", "exemple"),
	(b"[XMLTVConverter] Skipping bad start/stop time: ", "exemple"),
	(b"[XMLTVConverter] Invalid duration format: ", "exemple"),
	(b"[XMLTVConverter] parsing event error: ", "exemple"),
	(b"[XMLTVConverter] get_time_utc error: ", "exemple"),
	(b"[XMLTVConverter] get_xml_string error", "exemple"),
	(b"[XMLTVConverter] get_xml_rating_string error", "exemple"),
	# channel verification via simulated recordings: from 0.7.7 C++ no longer writes the line for successful ones; it
	# remains here for any other burst (a real recording writes a single line, which passes as is)
	(b"record: ", "exemple"),
)
# A line starting like this (next source, end of source reading, end of import) first writes the collected summaries,
# so the summary stays next to its source, not after it.
HOTARE_REZUMAT = (b"[EPGImport]",)
REZUMAT_LINISTE = 2.0
REZUMAT_LUNGIME = 4000
REZUMAT_VALORI = 16 * 1024
REZUMAT_EXEMPLE = 20
TEXT_REZUMAT = "[HdsJurnalInterfata] \"%s\" inca %d (%s-%sZ): %s"
TEXT_REZUMAT_CONTINUARE = "[HdsJurnalInterfata] \"%s\" (continuare): %s"
TEXT_ALTE_MESAJE = "alte %d mesaje diferite"
# THREAD NO LONGER STOPS (assistance AS351, 02.12.2026, GigaBlue TRIO 4K, 0.8.0): log stopped at 21:52:38Z, with interface
# alive; enigma2 output was still going into the pipe, but no one was reading it anymore (an exception that wasn't OSError killed
# the thread silently, via the except in _run; or a failed disk write discarded the group of lines without a trace). Now:
# - a line that throws an exception is skipped by itself (the next line proceeds), with a log line stating the type and location
#   (only the exception name and the line in this file: nothing from the line text, so no password);
# - an error outside the lines (verification, pause) does not stop the loop; after CADERI_RAFALA crashes in CADERI_FEREASTRA_S
#   seconds the loop waits CADERI_PAUZA_S, so a repeating error doesn't hold the processor;
# - a failed write keeps lines in memory (at most PASTRATE_OCTETI) and writes them at the next successful write,
#   with a line about what happened; a log name that is no longer a regular file (link, other file type) is
#   moved aside (.strain) and a new log is started; missing folder is recreated;
# - watchdog (ensures, called by heartbeat, Components/HdsPaznic.py, at 10 s): dead thread is restarted on the same
#   pipe, and a thread stuck for FIR_BLOCAT_S in a call leaves in the watchdog log where it is stuck (file, line).
CADERI_RAFALA = 20
CADERI_FEREASTRA_S = 10.0
CADERI_PAUZA_S = 1.0
PASTRATE_OCTETI = 256 * 1024
FIR_BLOCAT_S = 60.0
TEXT_RAND_CAZUT = "[HdsJurnalInterfata] un rand nu s-a putut scrie (%s, %s); firul merge mai departe (%d de la pornire)"
TEXT_FIR_CAZUT = "[HdsJurnalInterfata] eroare in firul jurnalului (%s, %s); firul merge mai departe (%d de la pornire)"
TEXT_SCRIERI_ESUATE = "[HdsJurnalInterfata] jurnalul nu s-a putut scrie de la %sZ (%s, %d incercari); %s"
TEXT_PASTRATE = "randurile au fost pastrate si sunt scrise acum"
TEXT_PIERDUTE = "%d octeti mai vechi s-au pierdut (memoria de rezerva era plina), restul e scris acum"
TEXT_STRAIN = "[HdsJurnalInterfata] %s nu era un fisier obisnuit (%s): mutat in %s, jurnal nou"
TEXT_FIR_REPORNIT = "[HdsJurnalInterfata] firul jurnalului era oprit (%s): pornit din nou pe aceeasi teava"


_raspunsuri = deque()                  # answered questions whose row is not made yet
_raspunsuriInLucru = threading.Event()


def logDialog(dialog, action, question, answer):
	"""Log only displayed labels, never the objects passed to the callback.
	TAS2412A: this runs at OK and EXIT of every question and options list. Hiding the passwords of a text with a "/" reads the bouquets of the
	man (HdsAsistentaControl._listaSurse; all of them the first time and after a change: 150 internet groups, 3 s on a PC with a cold
	disk), or waits for the journal thread that reads them now with the lock taken: such a row is made on a thread. What was answered is
	often the last proof before a crash of what the answer started, so every other row is written now, and that one leaves now its time
	and the fact."""
	try:
		from Components import HdsDateFundal
		pornita = HdsDateFundal.interfataPornita
	except (ImportError, AttributeError):
		pornita = False
	if not pornita or not _raspunsuriInLucru.is_set() and not _raspunsuri and _raspunsIeftin(question) and _raspunsIeftin(answer):
		return _scrieRaspuns(dialog, action, question, answer)
	print("[%s] %s intrebare: raspuns dat, textul urmeaza" % (dialog, action))
	_raspunsuri.append((dialog, action, question, answer))
	if not _raspunsuriInLucru.is_set():
		_raspunsuriInLucru.set()
		try:
			_thread.start_new_thread(_scrieRaspunsurile, ())
		except (RuntimeError, MemoryError):
			_raspunsuriInLucru.clear()     # the row waits for the next one


def _raspunsIeftin(text):
	"""The filter of the passwords reads no file and takes no lock for this one: no "/", and not long (a long one checks the bouquets too)."""
	return not isinstance(text, (str, bytes)) or len(text) < 4096 and ("/" if isinstance(text, str) else b"/") not in text


def _scrieRaspunsurile():
	while True:
		try:
			raspuns = _raspunsuri.popleft()
		except IndexError:
			_raspunsuriInLucru.clear()
			if not _raspunsuri:
				return
			_raspunsuriInLucru.set()     # one more came between the look and the end
			continue
		try:
			_scrieRaspuns(*raspuns)
		except Exception as e:
			print("[HdsJurnalInterfata] raspunsul la o intrebare: %s" % type(e).__name__)


def _asteaptaRaspunsurile(secunde):
	"""At exit: the answer that asked for it ("Restart the interface?" Yes) is still in the journal."""
	pana = time.monotonic() + secunde
	while _raspunsuriInLucru.is_set() and time.monotonic() < pana:
		time.sleep(0.01)


def _scrieRaspuns(dialog, action, question, answer):
	from Components.HdsAsistentaControl import mascheazaParole

	def label(value, limit):
		if isinstance(value, bytes):
			value = value.decode("utf-8", "replace")
		if not isinstance(value, str):
			return "?"
		# Mask before truncation and before any console or crash log sees the text.
		text = mascheazaParole(" ".join(_CONTROALE.sub("", value).split()))
		return text if len(text) <= limit else text[:limit] + "..."

	print("[%s] %s question=%s answer=%s" % (dialog, action, label(question, 768), label(answer, 192)))


def _locul(e):
	"""Exception type and its location (file and line of the deepest frame), without its message (it might contain a line
	text, thus a password)."""
	tb = getattr(e, "__traceback__", None)
	loc = "?"
	while tb is not None:
		loc = "%s:%d" % (os.path.basename(tb.tb_frame.f_code.co_filename), tb.tb_lineno or 0)
		tb = tb.tb_next
	return type(e).__name__, loc


def _cuvinteEroare():
	"""Error words as lowercase bytes. Search is done on bytes, before filters, and must be very low
	cost: on lowercase text (bytes.lower) with find on each word, ~15 times faster than a re.I
	expression (measured on PC: 4,5 ms/MiB vs 65 ms/MiB)."""
	cuvinte = _EROARE_REZERVA.split("|")
	try:
		from Components.HdsBetaTester import _CUVINTE_EROARE
		alese = _CUVINTE_EROARE.pattern.split("|")
		# only if the expression is a simple sequence of words (otherwise the list above)
		if alese and all(c and re.escape(c) == c for c in alese):
			cuvinte = alese
	except Exception:
		pass
	return tuple(sorted(set(c.lower().encode("utf-8") for c in cuvinte) | {_STIVA}))


def _oraUtc(secunde):
	return time.strftime("%H:%M:%S", time.gmtime(secunde))


class JurnalStrain(OSError):
	"""Log name is not a regular file with a single link (empty moves it aside)."""


class _Rezumat(object):
	"""A burst of lines of the same type (a start from RANDURI_REZUMATE): number, interval, and values, until
	writing."""

	def __init__(self, inceput, fel, acum, perete):
		self.inceput = inceput
		self.fel = fel
		self.eticheta = inceput.decode("utf-8", "replace").strip()
		self.ultim = acum
		self.raportat = acum
		self.goleste(perete)

	def goleste(self, perete):
		self.n = 0
		self.de_la = self.pana_la = perete
		self.valori = []
		self.mesaje = {}
		self.alte = 0
		self.octeti = 0

	def adauga(self, valoare, acum, perete):
		if not self.n:
			self.de_la = perete
		self.n += 1
		self.ultim = acum
		self.pana_la = perete
		if self.fel == "nume":
			self.valori.append(valoare)
			self.octeti += len(valoare) + 2
		elif valoare in self.mesaje:
			self.mesaje[valoare] += 1
		elif len(self.mesaje) < REZUMAT_EXEMPLE:
			self.mesaje[valoare] = 1
			self.octeti += len(valoare) + 2
		else:
			self.alte += 1

	def randuri(self):
		"""Lines to be written for what was collected since the previous write ([] when nothing came after the first line)."""
		if not self.n:
			return []
		if self.fel == "nume":
			bucati = list(self.valori)
		else:
			bucati = [m if k == 1 else "%s (x%d)" % (m, k) for m, k in self.mesaje.items()]
			if self.alte:
				bucati.append(TEXT_ALTE_MESAJE % self.alte)
		rez = []
		curent = []
		lungime = 0
		for b in bucati:
			if curent and lungime + len(b) + 2 > REZUMAT_LUNGIME:
				rez.append(", ".join(curent))
				curent, lungime = [], 0
			curent.append(b)
			lungime += len(b) + 2
		if curent or not rez:
			rez.append(", ".join(curent))
		cap = TEXT_REZUMAT % (self.eticheta, self.n, _oraUtc(self.de_la), _oraUtc(self.pana_la), rez[0])
		return [cap] + [TEXT_REZUMAT_CONTINUARE % (self.eticheta, r) for r in rez[1:]]


class Jurnal:

	def __init__(self, cale=CALE_JURNAL, maxim=MAX_OCTETI,
			interval=INTERVAL, grup=GRUP_OCTETI, procent=BUGET_PROCENT,
			rafala=BUGET_RAFALA, rezerva=BUGET_REZERVA, ceas=None, procesor=None, perete=None, coada=None):
		# Without the password filter, no raw text is kept (import fails, log does not start).
		from Components.HdsAsistentaControl import mascheazaParole
		self._filtre = (mascheazaParole,)
		# MSK0212B: mask also depends on IPTV sources in settings; their generation enters the cache key
		try:
			from Components.HdsAsistentaControl import generatieSurse
		except ImportError:
			generatieSurse = None
		self._generatie = generatieSurse or (lambda: 0)
		self._cuvinte = _cuvinteEroare()
		self._eroare = re.compile(b"|".join(re.escape(c) for c in self._cuvinte))
		# Filters are pure functions: the same line (and same source generation) gives the same result. An exception is not
		# remembered.
		self._filtreazaCache = lru_cache(maxsize=CACHE_RANDURI)(self._filtreazaPeGeneratie)
		self.cale = cale
		# tail in RAM (header): None = every group straight on disk, as before
		self.coada = coada
		self._pe_flash_la = self._coada_de_la = time.monotonic()
		self._grabit = False
		self.cerere, self.raspuns = threading.Event(), threading.Event()
		self.maxim = max(64, min(MAX_OCTETI, int(maxim)))
		self.grup = max(64, min(self.maxim, int(grup)))
		self.interval = max(0.01, float(interval))
		self.procent = max(0.001, float(procent))
		self.rafala = max(0.001, float(rafala))
		self.rezerva = max(0.0, float(rezerva))
		# Budget increases with elapsed time (clock) and decreases with thread processor time while filtering (processor). Not with
		# elapsed time: while the thread waits for the GIL after the interface thread, it consumes nothing from the core.
		self._ceas = ceas or time.monotonic
		self._procesor = procesor or getattr(time, "thread_time", None) or time.perf_counter
		self._buget = self.rafala
		self._ultim_buget = self._ceas()
		# line summaries per channel or event (RANDURI_REZUMATE): start -> _Summary; wall clock time
		self._perete = perete or time.time
		self._rezumate = {}
		self._prefixe = tuple(p for p, _fel in RANDURI_REZUMATE) + tuple(HOTARE_REZUMAT)
		self._sarite = 0
		self._sarite_de_la = None
		self._bloc = 0
		self._ora_sec = None
		self._ora = ""
		self._rand = bytearray()
		self._prea_lung = False
		self._grup = bytearray()
		self._ultima_scriere = time.monotonic()
		# THREAD NO LONGER STOPS (above): dropped lines, kept unwritten lines, and failed writes
		self.caderi = 0
		self._pastrate = bytearray()
		self._pierdute = 0
		self._esec = None                # (wall clock time of the first failed write, error type, attempts)
		os.makedirs(os.path.dirname(os.path.abspath(cale)), mode=0o700, exist_ok=True)
		for nume in (cale, cale + ".1", cale + ".2"):
			try:
				st = os.lstat(nume)
			except FileNotFoundError:
				continue
			if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
				raise OSError("jurnalul nu este un fisier obisnuit")
			if st.st_size > self.maxim:
				os.unlink(nume)
			else:
				os.chmod(nume, 0o600)
		fd = self._deschide()
		os.close(fd)
		self._ultima_scriere = time.monotonic()

	def _deschide(self):
		semne = (os.O_WRONLY | os.O_CREAT | os.O_APPEND
			| getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
		fd = os.open(self.cale, semne, 0o600)
		try:
			st = os.fstat(fd)
			if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
				raise JurnalStrain("nu e fisier obisnuit" if not stat.S_ISREG(st.st_mode) else
					"%d legaturi" % st.st_nlink)
			return fd
		except BaseException:
			# The caller owns the descriptor only after validation succeeds.
			os.close(fd)
			raise

	def _adauga(self, text):
		acum = int(time.time())
		if acum != self._ora_sec:
			self._ora_sec = acum
			self._ora = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(acum))
		for rand in text.splitlines():
			date = (self._ora + " " + rand + "\n").encode("utf-8", "replace")
			if len(date) > self.grup:
				# Truncation is done only after masking and at the UTF-8 boundary.
				date = date[:self.grup - 1].decode("utf-8", "ignore").encode("utf-8") + b"\n"
			if len(self._grup) + len(date) > self.grup:
				self.goleste()
			self._grup.extend(date)
			if len(self._grup) >= self.grup:
				self.goleste()

	def _filtreaza(self, text):
		# self._filtre is read at every call (probes change it after startup)
		for filtru in self._filtre:
			text = filtru(text)
		return text

	def _filtreazaPeGeneratie(self, text, _generatie):
		return self._filtreaza(text)

	def _reumple(self):
		acum = self._ceas()
		if acum > self._ultim_buget:
			self._buget = min(self.rafala, self._buget + (acum - self._ultim_buget) * self.procent)
		self._ultim_buget = acum

	def _faraBuget(self):
		"""Budget for regular lines is empty (error lines still have reserve)."""
		self._reumple()
		return self._buget <= 0

	def _scrieSarite(self):
		if self._sarite:
			n = self._sarite
			self._sarite = 0
			self._sarite_de_la = None
			self._adauga(TEXT_SARITE % n)

	def _sare(self, n=1):
		if not self._sarite:
			self._sarite_de_la = time.monotonic()
		self._sarite += n

	def _deStiva(self, rand):
		"""Line is from a stack (Traceback, faulthandler): its start, the indented lines after it, and the first
		non-indented line, which closes it (exception type, "ValueError: ..."). State is kept at each line, and when
		budget is reached, like a stack started to be kept whole if budget ends in the middle of it."""
		if self._bloc:
			if rand[:1] in (b" ", b"\t"):
				self._bloc -= 1
				return True
			self._bloc = BLOC_MAXIM if _STIVA in rand else 0
			return True
		if _STIVA in rand:
			self._bloc = BLOC_MAXIM
			return True
		return False

	def _rezuma(self, rand):
		"""True when the line was counted in a summary (not written now). The first line of a burst is written as is; a boundary
		line (HOTARE_REZUMAT) first writes the collected summaries and is written itself. In the middle of a stack nothing is
		summarized."""
		if self._bloc or not rand.startswith(self._prefixe):
			return False
		for inceput, fel in RANDURI_REZUMATE:
			if rand.startswith(inceput):
				break
		else:
			self._scrieRezumate()
			return False
		if inceput in METEO_DEPANARE and self._eroare.search(rand.lower()):
			return False
		acum = self._ceas()
		r = self._rezumate.get(inceput)
		if r is None:
			self._rezumate[inceput] = _Rezumat(inceput, fel, acum, self._perete())
			return False
		# integer value (line already has at most MAX_RAND): a truncation here, before the password filter, could break a
		# password in two and leave it on disk (truncation is done only after masking)
		valoare = _CONTROALE.sub("", bytes(rand[len(inceput):]).decode("utf-8", "replace")).strip()
		r.adauga(valoare, acum, self._perete())
		if r.octeti >= REZUMAT_VALORI or (inceput in METEO_DEPANARE and acum - r.raportat >= METEO_INTERVAL):
			# memory remains low even during a very long burst: what was collected is written now, burst continues
			self._scrieRezumat(r)
		return True

	def _scrieRezumat(self, r):
		randuri = r.randuri()
		r.goleste(self._perete())
		r.raportat = self._ceas()
		for text in randuri:
			try:
				text = self._filtreaza(text)
			except Exception:
				# A filter error does not allow saving the raw line.
				continue
			if text:
				self._adauga(text)

	def _scrieRezumate(self, liniste=None):
		"""Writes collected summaries: all, or (silence) only those without a new line for so many seconds."""
		if not self._rezumate:
			return
		acum = self._ceas()
		for inceput, r in list(self._rezumate.items()):
			if liniste is None or acum - r.ultim >= liniste:
				del self._rezumate[inceput]
				self._scrieRezumat(r)

	def _randIntreg(self):
		if self._prea_lung:
			self._adauga("[HdsJurnalInterfata] rand prea lung omis")
		elif self._rezuma(self._rand):
			pass
		else:
			de_eroare = self._deStiva(self._rand)
			self._reumple()
			if not de_eroare and self._buget <= 0:
				# error words are searched only when the regular budget is exhausted
				de_eroare = self._eroare.search(self._rand.lower()) is not None
			if self._buget > (-self.rezerva if de_eroare else 0):
				self._scrieSarite()
				# the channel lists read again after a change (seconds with a big IPTV list) are not the cost of this line
				generatie = self._generatie()
				inceput = self._procesor()
				text = _CONTROALE.sub("", self._rand.decode("utf-8", "replace"))
				try:
					if len(text) <= CACHE_LUNGIME:
						text = self._filtreazaCache(text, generatie)
					else:
						text = self._filtreaza(text)
					if text:
						self._adauga(text)
				except Exception:
					# A filter error does not allow saving the raw line.
					pass
				self._buget -= max(0.0, self._procesor() - inceput)
			else:
				self._sare()
		self._rand.clear()
		self._prea_lung = False

	def _litereMici(self, date):
		return date.lower()

	def _primaEroare(self, jos, urm, inceput, sfarsit):
		"""Position of the first error word from down[start:end] (lowercase chunk), or -1. `urm` keeps for each
		word its next position (-1: no longer appears until the end), so the chunk is searched only once even when
		each line has an error word (without this, each line would search the rest of the chunk again)."""
		prima = -1
		for c in self._cuvinte:
			p = urm.get(c)
			if p is None or 0 <= p < inceput:
				p = urm[c] = jos.find(c, inceput, sfarsit)
			if p >= 0 and (prima < 0 or p < prima):
				prima = p
		return prima

	def primeste(self, date):
		"""Byte chunks; a line too long is skipped to the end."""
		inceput = 0
		jos = urm = None
		while inceput < len(date):
			sfarsit = date.find(b"\n", inceput)
			capat = len(date) if sfarsit < 0 else sfarsit
			if not self._prea_lung:
				if len(self._rand) + capat - inceput > MAX_RAND:
					self._rand.clear()
					self._prea_lung = True
				else:
					self._rand.extend(date[inceput:capat])
			if sfarsit < 0:
				break
			try:
				self._randIntreg()
			except Exception as e:
				# THREAD NO LONGER STOPS (above): only this line is lost, with a line stating why
				self.randCazut(e)
			inceput = sfarsit + 1
			if inceput < len(date) and not self._bloc and self._faraBuget():
				# No budget: complete lines up to the first error word are skipped in a single search.
				ultim = date.rfind(b"\n", inceput)
				if ultim >= inceput:
					if self._buget <= -self.rezerva:
						# even error lines have no room: all complete lines are counted, without searching
						p = -1
					else:
						if jos is None:
							jos, urm = self._litereMici(date), {}
						p = self._primaEroare(jos, urm, inceput, ultim + 1)
					sari = ultim + 1 if p < 0 else date.rfind(b"\n", inceput, p) + 1
					if sari > inceput:
						self._sare(date.count(b"\n", inceput, sari))
						inceput = sari

	def reseteaza(self):
		"""Started line and stack state are forgotten (after an error): next line starts clean."""
		self._rand.clear()
		self._prea_lung = False
		self._bloc = 0

	def noteaza(self, text):
		"""A module line (no filters: text is ours), written like any line. Does not throw."""
		try:
			self._adauga(text)
		except Exception:
			pass

	def randCazut(self, e, text=TEXT_RAND_CAZUT):
		"""A line (or thread step) threw an exception: line state is forgotten, and the log retains the type and location
		(without the line text)."""
		self.caderi += 1
		self.reseteaza()
		fel, loc = _locul(e)
		self.noteaza(text % (fel, loc, self.caderi))

	def verifica(self):
		# A long wave of skipped lines is reported at least once per INTERVAL, not just at its end.
		if self._sarite and time.monotonic() - self._sarite_de_la >= self.interval:
			self._scrieSarite()
		# finished bursts (REZUMAT_LINISTE seconds without a new line of the same type) write their summary
		self._scrieRezumate(REZUMAT_LINISTE)
		if self.cerere.is_set():
			self.cerere.clear()
			self.goleste(pe_flash=True)
			self.raspuns.set()
		elif time.monotonic() - self._ultima_scriere >= self.interval:
			if self._grup or self._termenul_cozii():
				self.goleste()
			elif self.coada is not None:
				self._ultima_scriere = time.monotonic()     # the tail is looked at again after another interval

	def _randDirect(self, text):
		"""A module line as bytes, with current time (written directly, outside the group)."""
		ora = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(time.time())))
		return (ora + " " + text + "\n").encode("utf-8", "replace")

	def _deschideSauRepara(self):
		"""_open, and when it fails: missing folder is recreated; a name that is no longer a regular file (link,
		other file type) is moved aside (.strain), and the log starts again. -> (fd, line to report or None)."""
		try:
			return self._deschide(), None
		except JurnalStrain as e:
			motiv = str(e)
		except FileNotFoundError:
			os.makedirs(os.path.dirname(os.path.abspath(self.cale)), mode=0o700, exist_ok=True)
			return self._deschide(), None
		except OSError as e:
			if e.errno != getattr(errno, "ELOOP", None):
				raise
			motiv = "legatura simbolica"
		deoparte = self.cale + ".strain"
		os.replace(self.cale, deoparte)
		return self._deschide(), TEXT_STRAIN % (os.path.basename(self.cale), motiv, os.path.basename(deoparte))

	def _termenul_cozii(self):
		"""The tail (if any) must go on flash now?"""
		if self.coada is None:
			return False
		marime = self._marimea_cozii()
		if not marime:
			return False
		acum = time.monotonic()
		return marime + len(self._grup) > COADA_MAX or acum - self._coada_de_la >= COADA_VARSTA_S or (
			self._grabit and acum - self._pe_flash_la >= COADA_ERORI_S)

	def _marimea_cozii(self):
		try:
			return os.stat(self.coada).st_size
		except OSError:
			return 0

	def _in_coada(self):
		"""The group to the RAM file. -> False when it must be written on flash (stack, command, no room in RAM)."""
		if self._pastrate or any(x in self._grup for x in COADA_ACUM):
			return False
		if not self._grabit and self._eroare.search(bytes(self._grup).lower()) is not None:
			self._grabit = True
		if not self._marimea_cozii():
			self._coada_de_la = time.monotonic()
		if self._termenul_cozii():
			return False
		try:
			fd = os.open(self.coada, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) |
				getattr(os, "O_BINARY", 0), 0o600)
			try:
				n = os.write(fd, self._grup)
			finally:
				os.close(fd)
		except OSError:
			return False
		del self._grup[:n]
		self._ultima_scriere = time.monotonic()
		return not self._grup

	def goleste(self, pe_flash=False):
		"""What was collected leaves: to the tail in RAM, or (tail included) on flash."""
		if self.coada is None:
			return self._scrie()
		if not pe_flash and (not self._grup or self._in_coada()) and not self._termenul_cozii():
			return
		try:
			with open(self.coada, "rb") as f:
				self._grup[:0] = f.read(4 * COADA_MAX)
		except OSError:
			pass
		self._pe_flash_la = time.monotonic()
		self._grabit = False
		self._scrie()
		# only now: a process killed during the write leaves the rows twice, not missing
		try:
			os.unlink(self.coada)
		except OSError:
			pass

	def _scrie(self):
		if not self._grup and not self._pastrate:
			return
		date = bytes(self._pastrate) + bytes(self._grup)
		self._pastrate.clear()
		self._grup.clear()
		self._ultima_scriere = time.monotonic()
		inainte = b""
		fd = None
		try:
			fd, strain = self._deschideSauRepara()
			if strain:
				inainte += self._randDirect(strain)
			if self._esec is not None:
				# THREAD NO LONGER STOPS (above): what happened while it couldn't write, before the kept lines
				de_la, fel, incercari = self._esec
				ce = TEXT_PIERDUTE % self._pierdute if self._pierdute else TEXT_PASTRATE
				inainte += self._randDirect(TEXT_SCRIERI_ESUATE % (_oraUtc(de_la), fel, incercari, ce))
			date = inainte + date
			if os.fstat(fd).st_size + len(date) > self.maxim:
				os.close(fd)
				fd = None
				if os.path.lexists(self.cale + ".1"):
					os.replace(self.cale + ".1", self.cale + ".2")
				os.replace(self.cale, self.cale + ".1")
				fd = self._deschide()
			pozitie = 0
			while pozitie < len(date):
				n = os.write(fd, date[pozitie:])
				if n <= 0:
					break
				pozitie += n
			date = date[pozitie:]
			if not date:
				self._esec = None
				self._pierdute = 0
		except OSError as e:
			# Disk full (or other error) does not stop reading: lines remain in memory, at most PASTRATE_OCTETI (oldest
			# go first), and are written at the next successful write, with a line about the pause (THREAD NO LONGER
			# STOPS, above). The pause line is created again then, so it is not kept here.
			if inainte and date.startswith(inainte):
				date = date[len(inainte):]
			fel = errno.errorcode.get(e.errno, None) if e.errno is not None else None
			fel = fel or type(e).__name__
			if self._esec is None:
				self._esec = (time.time(), fel, 1)
			else:
				self._esec = (self._esec[0], fel, self._esec[2] + 1)
		finally:
			if fd is not None:
				try:
					os.close(fd)
				except OSError:
					pass
		if date:
			if len(date) > PASTRATE_OCTETI:
				taiat = len(date) - PASTRATE_OCTETI
				# at a line boundary, so the log doesn't start with half a line
				rand = date.find(b"\n", taiat)
				taiat = len(date) if rand < 0 else rand + 1
				self._pierdute += taiat
				date = date[taiat:]
			self._pastrate.extend(date)

	def incheie(self):
		if self._rand or self._prea_lung:
			self._randIntreg()
		self._scrieSarite()
		self._scrieRezumate()
		self.goleste(pe_flash=True)


class _Captura:

	def __init__(self, jurnal, citire, salvate):
		self.jurnal = jurnal
		self.citire = citire
		self.salvate = salvate
		self.stop = threading.Event()
		self._val = 0
		# watchdog (ensures): monotonic clock of the last loop step, recent crashes, and how many restarts
		self.bataie = time.monotonic()
		self._caderi = []
		self.reporniri = 0
		self.ultima_cadere = None        # (type, location) of the last exception caught in the loop
		self._blocat_spus = False
		self.fir = self._firNou()

	def _firNou(self):
		return threading.Thread(target=self._ruleaza, name="HdsJurnalInterfata", daemon=True)

	def _citeste(self):
		try:
			date = os.read(self.citire, _CITIRE)
		except (OSError, ValueError):
			return 0
		if date:
			# receive catches exceptions of each line individually (THREAD NO LONGER STOPS, above)
			self.jurnal.primeste(date)
		return len(date)

	def _cazut(self, e):
		"""An exception in the loop, outside the lines: a line in the log and the loop moves forward. -> pause to be made
		(CADERI_PAUZA_S when crashes come in a burst, otherwise PAUSE)."""
		acum = time.monotonic()
		self.ultima_cadere = _locul(e)
		self.jurnal.randCazut(e, TEXT_FIR_CAZUT)
		self._caderi = [t for t in self._caderi if acum - t < CADERI_FEREASTRA_S] + [acum]
		return CADERI_PAUZA_S if len(self._caderi) >= CADERI_RAFALA else PAUZA

	def asigura(self):
		"""Thread watchdog (heartbeat, on main thread, at ~10 s). Dead thread (any reason) starts again on the same
		pipe, with a line in the log; a thread stuck for FIR_BLOCAT_S in a call (disk write, for example) is not duplicated
		(two writers on the same log), but it is reported once where it is stuck. -> text for the watchdog log when
		there was something to do or say, otherwise None."""
		if self.stop.is_set():
			return None
		if not self.fir.is_alive():
			motiv = "%s, %s" % self.ultima_cadere if self.ultima_cadere else "fara exceptie prinsa"
			self.reporniri += 1
			self.jurnal.reseteaza()
			self.jurnal.noteaza(TEXT_FIR_REPORNIT % motiv)
			self.bataie = time.monotonic()
			self._blocat_spus = False
			self.fir = self._firNou()
			self.fir.start()
			return TEXT_FIR_REPORNIT % motiv
		trecut = time.monotonic() - self.bataie
		if trecut < FIR_BLOCAT_S:
			self._blocat_spus = False
			return None
		if self._blocat_spus:
			return None
		self._blocat_spus = True
		unde = "?"
		try:
			import sys
			cadru = sys._current_frames().get(self.fir.ident)
			if cadru is not None:
				unde = "%s:%d (%s)" % (os.path.basename(cadru.f_code.co_filename), cadru.f_lineno or 0, cadru.f_code.co_name)
		except Exception:
			pass
		return "[HdsJurnalInterfata] firul jurnalului sta de %d s in %s" % (int(trecut), unde)

	def _pauza(self, primit):
		"""How long to wait after reading `primit` bytes (0: read again immediately)."""
		if primit:
			if primit >= VAL_OCTETI or (self._val and primit >= VAL_TINE):
				self._val = VAL_ASTEPTARI
			return 0
		if self._val:
			self._val -= 1
			return VAL_PAUZA
		return PAUZA

	def _ruleaza(self):
		while not self.stop.is_set():
			self.bataie = time.monotonic()
			try:
				primit = self._citeste()
				self.jurnal.verifica()
				pauza = self._pauza(primit)
			except Exception as e:
				# THREAD NO LONGER STOPS (above): until 02.12.2026 an exception from here exited the loop, silently
				try:
					pauza = self._cazut(e)
				except Exception:
					pauza = CADERI_PAUZA_S
			if pauza:
				self.stop.wait(pauza)
		try:
			# Shutdown does not wait for writers that continue to talk.
			for _i in range(16):
				if not self._citeste():
					break
			self.jurnal.incheie()
		except Exception:
			# Descriptor remains open even if the thread can no longer work.
			# Writers are non-blocking and do not receive SIGPIPE.
			pass

	def opreste(self):
		if self.stop.is_set():
			return
		_asteaptaRaspunsurile(0.5)
		for tinta, vechi in zip((1, 2), self.salvate):
			try:
				os.dup2(vechi, tinta)
				os.close(vechi)
			except OSError:
				pass
		self.stop.set()
		self.fir.join(0.2)
		# Reading remains open until process exit.


def pe_disc(asteapta_s=1.0):
	"""Before the log is read by anyone (assistance, tester packets, QR, Logs pages): the rows from RAM are put in the file. Any
	thread but the log's own; does not throw."""
	c = _ACTIV
	if c is None or c.jurnal.coada is None or not c.fir.is_alive() or threading.current_thread() is c.fir:
		return False
	c.jurnal.raspuns.clear()
	c.jurnal.cerere.set()
	return c.jurnal.raspuns.wait(asteapta_s)


def asigura():
	"""Log thread watchdog (_Capture.ensure), called by heartbeat. -> text for watchdog log or None.
	Does not throw."""
	c = _ACTIV
	if c is None:
		return None
	try:
		return c.asigura()
	except Exception as e:
		return "[HdsJurnalInterfata] paza firului: %s" % type(e).__name__


def porneste(cale=CALE_JURNAL):
	"""Redirects stdout and stderr without waiting for disk write."""
	global _ACTIV
	with _LACAT:
		if _ACTIV is not None:
			return _ACTIV
		citire = scriere = None
		salvate = []
		captura = None
		try:
			jurnal = Jurnal(cale, coada=CALE_COADA if cale == CALE_JURNAL else None)
			citire, scriere = os.pipe()
			os.set_blocking(citire, False)
			os.set_blocking(scriere, False)
			salvate.append(os.dup(1))
			salvate.append(os.dup(2))
			captura = _Captura(jurnal, citire, salvate)
			captura.fir.start()
			os.dup2(scriere, 1)
			os.dup2(scriere, 2)
			atexit.register(captura.opreste)
			_ACTIV = captura
			return captura
		except Exception:
			for tinta, vechi in zip((1, 2), salvate):
				try:
					os.dup2(vechi, tinta)
				except OSError:
					pass
			if captura is not None:
				captura.stop.set()
				if captura.fir.ident is not None:
					captura.fir.join(0.2)
			for fd in salvate:
				try:
					os.close(fd)
				except OSError:
					pass
			if citire is not None and (captura is None or not captura.fir.is_alive()):
				os.close(citire)
			return None
		finally:
			if scriere is not None:
				os.close(scriere)
