# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCaruselDemux.py: DSM-CC carousel of the played channel, read from the receiver demux on a separate thread.
# Components/HdsCarusel.py does the rest (modules, BIOP, tree on disk); here are only the filters and the loop.
#
# Filters: only SECTION filters (DMX_SET_FILTER, via HdsAnalizaFlux.SursaDemux, like stream analysis), one per track,
# without table_id (only 0x3B, 0x3C and 0x3D arrive on carousel tracks; anything else is discarded in Python),
# without DMX_CHECK_CRC (same shape as analysis measurement filters, used on the receiver; CRC is verified by
# HdsCarusel in Python, via zlib) and with a BUFFER byte buffer. Never PES or TS filters
# (DMX_OUT_TAP, dvr): on HiSilicon a filter on a PID used by the TV is linked to the channel found on that PID,
# and a different type of filter might leave the channel linked to it (see lib/dvb/hdspazademux.h). All filters
# are closed (DMX_STOP, close) in finally: on stop, on error, at the end of the thread.
#
# Tracks: first the DSI track (transport component_tag from AIT -> PID, HdsCarusel.pid_dsi) and additional tracks
# (e.g., stream events track); after DII, module tracks (taps BIOP_OBJECT_USE, HdsCarusel.piste_module),
# at most MAX_FILTRE filters at once (HbbTV requires at least 3 tracks on the carousel and one for
# events, ETSI TS 102 796 ch. 10.2.1).
#
# PMT (pmt = (PMT PID, SID, application from AIT), when the DSI track is not given): read entirely on the reader thread,
# before carousel tracks, with a single section filter (0x02, extension = SID, with DMX_CHECK_CRC: SarcinaTabel
# shape of stream analysis, used on the receiver), at most TERMEN_PMT_S, closed before the rest; from it the track
# map (HdsCarusel.harta_pmt) and the application DSI track (HdsCarusel.pid_dsi). Without PMT or without track: FAZA_FARA
# with "reason" ("pmt", "track"), without any other filter.
#
# The tree is written to `dosar` (HdsCarusel.scrie_arbore, with folder + ".json" alongside) when the carousel has changed: on the
# spot when complete, otherwise at most once every SCRIERE_MIN_S. la_schimbare(status) is called then FROM THE READER
# THREAD: whoever links it to enigma2 moves it to the main thread (eTimer), does not touch the screen from here.
#
# Status (status(), from any thread): "phase" (FAZA_PMT while PMT is read, FAZA_ASTEPT until DSI, FAZA_MODULE while
# modules are missing, FAZA_GATA when the tree is complete, FAZA_FARA when no DSI has arrived in TERMEN_DSI_S,
# FAZA_EROARE), modules ready out of total, files written, bytes held, sections received and those with bad CRC,
# "prea_mare" (a module or carousel over limits from HdsCarusel), buffer overflows, open filters, last errors.
#
# Not tested on receiver; on PC it is tested with a fake source and a fake clock (test_hbbtv_carusel.py).

from __future__ import absolute_import

import threading

try:
	from Components import HdsAnalizaFlux as A
	from Components import HdsCarusel as C
except ImportError:  # on PC: module folder is in sys.path
	import HdsAnalizaFlux as A
	import HdsCarusel as C

POLL_MS = 100              # one loop step; stop request is detected at latest after this
TAMPON = 1024 * 1024       # filter buffer (DMX_SET_BUFFER_SIZE)
MAX_FILTRE = 4             # filters open at once
MAX_CITIRI = 256           # reads per filter in one step
SCRIERE_MIN_S = 2.0        # an incomplete tree is written at most once every this
TERMEN_DSI_S = 20.0        # no DSI within this: carousel is not arriving (wrong track, encrypted, or weak signal)
TERMEN_PMT_S = 3.0         # Service PMT (one section), when DSI track is found here
TAMPON_PMT = 64 * 1024

FAZA_ASTEPT, FAZA_MODULE, FAZA_GATA, FAZA_FARA, FAZA_EROARE = "astept", "module", "gata", "fara_carusel", "eroare"
FAZA_PMT = "pmt"


def _jurnal(text):
	print("[HdsCaruselDemux] %s" % text)


class CititorCarusel(object):
	"""Service carousel, read on a separate thread from the `demux` of adapter 0.

	pid_dsi: DSI track; map: HdsCarusel.harta_pmt(PMT) for module tracks (None: only DSI track); folder: where the
	tree is written; piste_in_plus: other tracks read from the beginning (stream events); pmt: (PMT PID, SID, application
	from AIT) when pid_dsi is None (PMT is read on thread, see header). source, clock and carousel are provided
	in tests (default: HdsAnalizaFlux.SursaDemux(demux), monotonic clock, a HdsCarusel.New carousel)."""

	def __init__(self, demux, pid_dsi, dosar, harta=None, la_schimbare=None, piste_in_plus=(), sursa=None, ceas=None,
			carusel=None, pmt=None):
		self.demux = demux
		self.pid_dsi = pid_dsi
		self.dosar = dosar
		self.harta = harta
		self.la_schimbare = la_schimbare
		self.piste_in_plus = [p for p in piste_in_plus if p != pid_dsi]
		self.pmt = pmt if pid_dsi is None else None
		self.sursa = sursa
		self.ceas = ceas or A._monoton
		self.carusel = carusel or C.Carusel()
		self.oprit = threading.Event()
		self.zavor = threading.Lock()
		self.fir = None
		self.fds = {}
		self._rest = {}
		self.scrisa = 0
		self.ultima_scriere = None
		self._incomplet_la = None
		self._stare = {"faza": FAZA_PMT if self.pmt else FAZA_ASTEPT, "pid_dsi": pid_dsi, "module_gata": 0, "module": 0,
			"fisiere": 0, "complet": False, "octeti": 0, "depasiri": 0, "filtre": 0, "sectiuni": 0, "crc": 0,
			"prea_mare": False, "motiv": "", "erori": [], "lipsa": [], "dosar": dosar, "ruleaza": False}

	# ------------------------------------------------ from thread enigma2

	def porneste(self):
		"""Starts the thread. False if already started."""
		if self.fir is not None:
			return False
		self.fir = threading.Thread(target=self.ruleaza, name="HdsCarusel")
		self.fir.daemon = True
		self.fir.start()
		return True

	def opreste(self, asteapta_s=1.0):
		"""Requests shutdown; waits for the thread at most asteapta_s (filters are closed in finally, at the latest after one step)."""
		self.oprit.set()
		f = self.fir
		if f is not None and f is not threading.current_thread():
			f.join(asteapta_s)

	def stare(self):
		with self.zavor:
			d = dict(self._stare)
			d["erori"] = list(d["erori"])
			d["lipsa"] = list(d["lipsa"])
			return d

	# ------------------------------------------------ on reader thread

	def _pune(self, **k):
		with self.zavor:
			self._stare.update(k)

	def _deschide(self, pid):
		if pid is None or pid in self.fds.values() or len(self.fds) >= MAX_FILTRE:
			return
		fd = self.sursa.sectiuni(pid, crc=False, tampon=TAMPON)
		self.fds[fd] = pid
		self._rest[fd] = b""
		self._pune(filtre=len(self.fds))

	def _citeste(self, fd):
		pid = self.fds.get(fd)
		rest = self._rest.get(fd, b"")
		depasiri = 0
		for _k in range(MAX_CITIRI):
			buf = self.sursa.citeste(fd)
			if buf is None:
				break
			if buf == b"":
				depasiri += 1
				rest = b""
				continue
			sectiuni, rest = A.imparte(buf, rest)
			for s in sectiuni:
				self.carusel.sectiune(s, pid)
		self._rest[fd] = rest
		if depasiri:
			with self.zavor:
				self._stare["depasiri"] += depasiri

	def _scrie(self, acum):
		car = self.carusel
		if car.versiune == self.scrisa:
			return
		if self.ultima_scriere is not None and acum - self.ultima_scriere < SCRIERE_MIN_S and \
				self._incomplet_la == car.versiune:
			return
		arb = car.arbore()
		if not arb["complet"] and self.ultima_scriere is not None and acum - self.ultima_scriere < SCRIERE_MIN_S:
			self._incomplet_la = car.versiune    # the same incomplete tree is not counted again until time passes
			return
		scrise, erori = C.scrie_arbore(arb, self.dosar)
		C.scrie_json(self.dosar + ".json", C.manifest(car, arb, {"pid_dsi": self.pid_dsi, "erori_disc": erori}))
		self.scrisa, self.ultima_scriere = car.versiune, acum
		self._pune(faza=FAZA_GATA if arb["complet"] else FAZA_MODULE, fisiere=scrise, complet=arb["complet"],
			lipsa=arb["lipsa"][:8])
		if self.la_schimbare is not None:
			try:
				self.la_schimbare(self.stare())
			except Exception as e:
				_jurnal("la_schimbare: %s" % e)

	def _progres(self, inceput, acum):
		car = self.carusel
		module = list(car.module.values())
		k = {"module": len(module), "module_gata": sum(1 for m in module if car.modul_gata(m.descarcare, m.id)),
			"octeti": car.tinuti, "sectiuni": car.contoare["sectiuni"], "crc": car.contoare["crc"], "erori": car.erori[-5:],
			"prea_mare": car.contoare["prea_mult"] > 0 or any((m.eroare or "").startswith("modul prea mare") for m in module)}
		if car.dsi is None:
			k["faza"] = FAZA_FARA if acum - inceput > TERMEN_DSI_S else FAZA_ASTEPT
		elif self.scrisa == 0:
			k["faza"] = FAZA_MODULE
		self._pune(**k)

	def _citestePmt(self, inceput, durata_s):
		"""Service PMT -> map and application DSI track (see header). -> True when track is found."""
		pid_pmt, sid, aplicatie = self.pmt
		harta, rest = None, b""
		fd = self.sursa.sectiuni(pid_pmt, tid=0x02, ext=sid, crc=True, tampon=TAMPON_PMT)
		self._pune(filtre=1)
		try:
			while harta is None and not self.oprit.is_set():
				acum = self.ceas()
				if acum - inceput >= TERMEN_PMT_S or (durata_s is not None and acum - inceput >= durata_s):
					break
				for _fd in self.sursa.asteapta([fd], POLL_MS):
					for _k in range(MAX_CITIRI):
						buf = self.sursa.citeste(fd)
						if buf is None:
							break
						if buf == b"":
							rest = b""
							continue
						sectiuni, rest = A.imparte(buf, rest)
						for s in sectiuni:
							h = C.harta_pmt(s)
							if h is not None and h["program"] == sid:
								harta = h
		finally:
			self.sursa.inchide(fd)
			self._pune(filtre=0)
		if harta is None:
			if not self.oprit.is_set():
				self._pune(faza=FAZA_FARA, motiv="pmt")
			return False
		pid, motiv = C.pid_dsi(harta, aplicatie)
		if pid is None:
			_jurnal("pista DSI-ului: %s" % motiv)
			self._pune(faza=FAZA_FARA, motiv="pista")
			return False
		self.pid_dsi, self.harta = pid, harta
		self.piste_in_plus = [p for p in self.piste_in_plus if p != pid]
		self._pune(faza=FAZA_ASTEPT, pid_dsi=pid)
		return True

	def ruleaza(self, durata_s=None):
		"""Reader loop, until stop() (or, in tests, until durata_s seconds pass on the given clock)."""
		inceput = self.ceas()
		self._pune(ruleaza=True)
		try:
			if self.sursa is None:
				self.sursa = A.SursaDemux(self.demux)
			if self.pid_dsi is None:
				if not self.pmt or not self._citestePmt(inceput, durata_s):
					return
				inceput = self.ceas()
			self._deschide(self.pid_dsi)
			for p in self.piste_in_plus:
				self._deschide(p)
			while not self.oprit.is_set():
				for fd in self.sursa.asteapta(list(self.fds), POLL_MS):
					self._citeste(fd)
				acum = self.ceas()
				for pid in C.piste_module(self.carusel, self.harta):
					self._deschide(pid)
				self._scrie(acum)
				self._progres(inceput, acum)
				if durata_s is not None and acum - inceput >= durata_s:
					break
		except Exception as e:
			_jurnal("oprit de o eroare: %s" % e)
			self._pune(faza=FAZA_EROARE, erori=[str(e)[:200]])
		finally:
			for fd in list(self.fds):
				try:
					self.sursa.inchide(fd)
				except Exception as e:
					_jurnal("inchiderea filtrului: %s" % e)
			self.fds.clear()
			self._rest.clear()
			self._pune(filtre=0, ruleaza=False)
