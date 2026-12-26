# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# osd_flux.py: the graphic layer of the receiver PUSHED to the browser, only what changed (page /ecran, ecran_web.py).
#
# WHY NOT /api/tv-osd (osd_strat.py): there the page asks every 300 ms, a check is made at most every 250 ms, any change
# sends the whole layer again (129-248 ms of encoding on Amiko Viper 4K V20) and the page shows it as late as the picture.
# That is fine beside a remote control; it is not fine when the page IS the screen and its remote moves the menu.
#
# HERE: one connection stays open (GET /api/ecran-strat) and one thread for all the pages reads the framebuffer:
# - a check reads one row out of RARE (24), others at every check, and compares them with what was sent; only when one differs (or
#   once every PLIN_S, for the small changes) one row out of FAZE (8) is read, then the rows around the changed ones, and only the changed rectangles leave (a step in a list:
#   two rows and the text beside them). What was sent stays in memory, as rows (8 MB for 1920x1080), while a page is open;
# - after a key (trezeste) the checks come one after another for FIERBINTE_S, then rarely (RAR_S). Something that moves
#   without stop gets at most 1 / (1 + BUGET) of one core;
# - the time goes into READING, not into comparing or packing (Amiko Viper 4K V20, processor time: the whole layer 59 ms,
#   135 rows of 1080 9.5 ms, their crc32 8 ms more, a compare under 0.5 ms; mmap is 3 times slower than pread, memcmp on it 6),
#   and a read costs ~45 us however short it is (the driver waits for the accelerator): pieces of rows were as dear as rows;
# - without a page open there is no thread, no reading, nothing (cost zero).
#
# A CHANGE IS SHOWN WHOLE (Eduard, 24.12.2026, on a TCL: the menus were seen drawn and wiped from the top down). The interface draws a
# whole menu in 7 ms, but read, packed and sent one strip after another it took 230 ms, and the page showed every strip as it came. Now the
# page keeps the pieces until the end mark {"gata"}, which leaves only after one more look over the whole screen has found nothing new (a
# reading begun in the middle of a drawing), with the window of the picture read again at that moment. The strips are read and packed on a
# few cores at once (FIRE), and rows equal to the one above are not packed again: the same menu, whole, in 70-80 ms.
#
# THE STREAM: HTTP answer without length, Content-Encoding: gzip. Every message is a piece of deflate ended with
# Z_FULL_FLUSH, so it does not depend on the ones before: the same bytes go to all the pages and a new page can start at
# any of them; the browser unpacks and gives the bytes to the page as they come. A message, unpacked (little endian):
#   type u8 (1 = pixels, 2 = json), form u8, 0 u16, x u16, y u16, w u16, h u16, length u32, then the bytes. Pixels, form 0: h bytes, one for
#   every row (1 = the same as the row above), filled up to a multiple of 4, then the other rows: B, G, R, A, as in the framebuffer.
#   Form 1: all the rows, without marks (a strip changed all over is packed as it was read: cutting it into rows holds Python's lock).
#   json: {"l", "h", "f"} the size (first; the page clears its layer) and FORMA, {"gata"} the change is complete, show it, and with it {"v"}, the window
#   of the picture in percentages (as x-hds-video), when it has changed, {"s"} 1 = the receiver is in standby, 0 = it is not
#   (Flux.standby, given by ecran_web.py), {"r"} the reference of the channel, at the start and when it changes, {"t"} seconds since the last key (a change without a key is a subtitle or a banner: the page shows it with its
#   picture, which comes about a second later), {"viu": 1} nothing new, every VIU_S (a page that left is noticed).
#
# A SLOW PAGE does not hold the others: while its socket is full it is skipped, then it gets the whole layer again.
#
# THREAD: everything runs on its own thread; ataseaza() and trezeste() may come from any. The file imports nothing from
# enigma2: PC tests give a framebuffer that is a file.

import json
import os
import select
import socket
import struct
import sys
import threading
import time
import zlib

FAZE = 8
SEG = 8                       # parts of a row compared (and sent) separately
RARE = 24                     # the quick check reads one row out of so many (a line of text is higher)
GEOM_S = 1.0                  # the size of the framebuffer is read again after so long (its page, at every check)
FER_S = 0.06                  # and the window of the picture
PLIN_S = 1.0                  # the sampled rows are read whole at least this often
HOT_S = 0.02                  # between two checks after a key (their own time comes on top)
FIERBINTE_S = 1.5             # so long after a key, or after a change
LINISTE_S = 0.008             # a change is complete when nothing new has been drawn for so long (longest pause measured inside a menu: 4 ms)
CEL_MULT_S = 0.15             # but it is shown after so long anyway (something may move without stop)
FEREASTRA_S = 0.1             # the window of the picture has changed and no pixel with it: it is shown alone after so long
COMUTARE_S = 0.001            # Python's lock changes hands so often while a page is open (5 ms otherwise: 17 strips waited for the interface)
FIRE = 3                      # cores used to read and pack a large change, one always left free
RAR_S = 0.2                   # between two checks when nothing happens
BUGET = 3.0                   # outside the time after a key: a check that cost E s is followed by a pause of BUGET * E
VIU_S = 5.0
NIVEL = 1
FASIE = 64                    # rows of a message at the most (the page shows the first ones sooner)
COADA_MAX = 256 * 1024        # what may wait for a page; beyond it the page is "behind" and gets the whole layer later
PLECAT_S = 20.0               # a page whose socket takes nothing for so long is gone
ANTET_GZIP = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x04\xff"
CAP = struct.Struct("<BBHHHHHI")
PIXELI, JSON = 1, 2
FORMA = 2                     # the form of the messages: a page opened before the receiver was updated loads itself again (ecran.js)
ANTET_HTTP = (b"HTTP/1.1 200 OK\r\n"
	b"Content-Type: application/octet-stream\r\n"
	b"Content-Encoding: gzip\r\n"
	b"Cache-Control: no-store, no-transform\r\n"
	b"X-Content-Type-Options: nosniff\r\n"
	b"Connection: close\r\n"
	b"Server: HDSatelit\r\n\r\n")


def mesaj(tip, date, x=0, y=0, w=0, h=0):
	return CAP.pack(tip, 0, 0, x, y, w, h, len(date)) + date


def mesajPixeli(x, y, w, randuri):
	"""A rectangle, from its rows; a row equal to the one above it is only marked."""
	semne, altele, sus = bytearray(len(randuri)), [], None
	for i, r in enumerate(randuri):
		if r == sus:
			semne[i] = 1
		else:
			altele.append(r)
			sus = r
	return mesaj(PIXELI, bytes(semne) + b"\0" * (-len(semne) % 4) + b"".join(altele), x, y, w, len(randuri))


def mesajJson(d):
	date = json.dumps(d, separators=(",", ":")).encode("ascii")
	return mesaj(JSON, date + b" " * (-len(date) % 4))      # every message has a length multiple of 4: the page reads the pixels in place


class _Client(object):
	def __init__(self, fd, la_plecare):
		self.soclu = socket.socket(fileno=fd)
		self.soclu.setblocking(False)
		try:
			self.soclu.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
		except OSError:
			pass
		self.la_plecare = la_plecare
		self.coada = bytearray()
		self.intreg = True          # needs the whole layer
		self.pornit = False         # has the gzip header
		self.ultima = time.monotonic()


class Flux(object):
	def __init__(self, fb=None, fereastra=None, ceas=time.monotonic):
		if fb is None or fereastra is None:
			from . import osd_strat
			fb = fb or osd_strat.Framebuffer()
			fereastra = fereastra or osd_strat.fereastraVideo
		self.fb = fb
		self._fereastra = fereastra
		self._ceas = ceas
		self.standby = lambda: False     # only reads a variable: called on this thread
		self.serviciu = lambda: ""       # the same: the reference of the channel the receiver is on
		self._r_serviciu = None
		self._s = None
		self._lacat = threading.Lock()
		self._clienti = []
		self._noi = []
		self._fir = None
		self._r = self._w = None
		self._tasta = -1e9           # the last key
		self._schimbare = -1e9       # the last change seen
		self._cheie = None
		self._randuri = []           # what was sent, row by row: bytes, or (block, place in it) for a strip kept as it was read
		self._gol = b""
		self._plin = -1e9
		self._tur = 0
		self._faza = 0
		self._fer = None
		self._fer_noua = None        # when the window of the picture was seen changed, not sent yet
		self._echipa = None
		self._cost_echipa = 0.0
		self._fer_la = self._geom_la = -1e9
		self._geom = None
		self._pagini_fb = False
		self.masuri = {"verificari": 0, "schimbari": 0, "octeti": 0, "cpu_s": 0.0, "randuri": 0}

	# ------------------------------------------------------------ from any thread
	def pagini(self):
		return len(self._clienti) + len(self._noi)

	def ataseaza(self, fd, la_plecare=None):
		"""A page: `fd` is its socket (ours from now on), with the HTTP header already written."""
		c = _Client(fd, la_plecare)
		with self._lacat:
			self._noi.append(c)
			if self._fir is None:
				self._r, self._w = os.pipe()
				os.set_blocking(self._r, False)
				os.set_blocking(self._w, False)
				self._fir = threading.Thread(target=self._ruleaza, name="HdsOsdFlux")
				self._fir.daemon = True
				self._fir.start()
		self._semn()

	def trezeste(self, tasta=True):
		"""A key has just been given to the interface: look now, and often for a while. Costs nothing without a page."""
		if self._fir is None:
			return
		if tasta:
			self._tasta = self._ceas()
		self._semn()

	def _semn(self):
		w = self._w
		if w is not None:
			try:
				os.write(w, b"x")
			except (OSError, TypeError):
				pass

	# ------------------------------------------------------------ the thread
	def _ruleaza(self):
		urm = 0.0
		viu = self._ceas()
		comutare = sys.getswitchinterval()
		sys.setswitchinterval(min(comutare, COMUTARE_S))
		try:
			while True:
				with self._lacat:
					self._clienti += self._noi
					self._noi = []
					if not self._clienti:
						self._inchide()
						return
				acum = self._ceas()
				if acum >= urm or any(c.intreg and not c.coada for c in self._clienti):
					t0, self._cost_echipa = time.thread_time(), 0.0
					trimis = self._verifica()
					cost = time.thread_time() - t0 + self._cost_echipa
					self.masuri["cpu_s"] += cost
					self.masuri["verificari"] += 1
					acum = self._ceas()
					if trimis:
						self._schimbare = viu = acum
						self.masuri["schimbari"] += 1
					if acum - self._tasta < FIERBINTE_S:
						urm = acum + max(HOT_S, cost)
					elif acum - self._schimbare < FIERBINTE_S:
						urm = acum + max(HOT_S, BUGET * cost)
					else:
						urm = acum + max(RAR_S, BUGET * cost)
				if acum - viu >= VIU_S:
					viu = acum
					self._trimite(self._impacheteaza(mesajJson({"viu": 1})))
				self._asteapta(max(0.0, urm - self._ceas()))
		except Exception as e:
			print("[osd_flux] firul s-a oprit: %r" % (e,))
			with self._lacat:
				self._clienti += self._noi
				self._noi = []
				for c in list(self._clienti):
					self._pleaca(c)
				self._inchide()
		finally:
			sys.setswitchinterval(comutare)

	def _inchide(self):
		"""Under the lock: nobody is looking any more."""
		self._fir = None
		for f in (self._r, self._w):
			try:
				os.close(f)
			except OSError:
				pass
		self._r = self._w = None
		self._cheie = self._geom = None
		self._randuri = []
		if self._echipa is not None:
			self._echipa.shutdown(wait=True)
			self._echipa = None
		self.fb.inchide()

	def _asteapta(self, secunde):
		"""Sleeps until the next check, a key, a page that left or one that can take what waits for it."""
		scriu = [c.soclu for c in self._clienti if c.coada]
		try:
			citesc, gata, _x = select.select([self._r] + [c.soclu for c in self._clienti], scriu, [], secunde)
		except (OSError, ValueError):
			citesc, gata = [self._r] + [c.soclu for c in self._clienti], []
		if self._r in citesc:
			try:
				os.read(self._r, 4096)
			except OSError:
				pass
		acum = self._ceas()
		for c in list(self._clienti):
			if c.soclu in citesc:
				try:
					if not c.soclu.recv(1024):
						self._pleaca(c)
						continue
				except (BlockingIOError, InterruptedError):
					pass
				except (OSError, ValueError):
					self._pleaca(c)
					continue
			if c.soclu in gata:
				self._scrie(c)
			if c.coada and acum - c.ultima > PLECAT_S:
				self._pleaca(c)

	def _pleaca(self, c):
		if c in self._clienti:
			self._clienti.remove(c)
		try:
			c.soclu.close()
		except OSError:
			pass
		if c.la_plecare is not None:
			try:
				c.la_plecare()
			except Exception as e:
				print("[osd_flux] inchiderea paginii: %r" % (e,))

	def _scrie(self, c):
		try:
			while c.coada:
				n = c.soclu.send(c.coada[:65536])
				if n <= 0:
					break
				del c.coada[:n]
				c.ultima = self._ceas()
		except (BlockingIOError, InterruptedError):
			pass
		except (OSError, ValueError):
			self._pleaca(c)

	def _trimite(self, bucati, numai=None):
		"""The same packed bytes to all the pages that are not behind (or only to `numai`)."""
		self.masuri["octeti"] += len(bucati)
		for c in ([numai] if numai is not None else list(self._clienti)):
			if numai is None and c.intreg:
				continue
			if numai is None and len(c.coada) > COADA_MAX:
				c.intreg = True       # behind: the whole layer when its socket is empty again
				continue
			if not c.coada:
				c.ultima = self._ceas()
			c.coada += bucati
			self._scrie(c)

	@staticmethod
	def _impacheteaza(brut):
		z = zlib.compressobj(NIVEL, zlib.DEFLATED, -15)
		return z.compress(brut) + z.flush(zlib.Z_FULL_FLUSH)

	# ------------------------------------------------------------ the framebuffer
	def _verifica(self):
		"""One check: -> True when something changed (and left)."""
		g = self._geometrie()
		if g is None or g[3] != 32:
			for c in self._clienti:
				if c.intreg and not c.coada:
					c.intreg = False
					self._trimite(ANTET_GZIP + self._impacheteaza(mesajJson({"fara": 1, "s": 1 if self.standby() else 0})), c)
			return False
		l, h, stride, _b, _y0 = g
		if self._cheie != (l, h, stride):
			self._cheie = (l, h, stride)
			self._randuri = []
			for c in self._clienti:
				c.intreg = True
		noi = [c for c in self._clienti if c.intreg and not c.coada]
		self._fereastraNoua()
		if noi or not self._randuri:
			self._intreg(g, noi)
			return True
		acum = self._ceas()
		gasit = self._repede(g)
		if gasit is None and acum - self._plin < PLIN_S:
			return self._fereastraSingura(acum)
		self._plin = acum
		randuri = self._faze(g)
		if gasit is not None and gasit not in randuri:
			randuri = sorted(randuri + [gasit])        # a thin line, between the rows of this phase
		if randuri:
			self._schimba(g, randuri)
			return True
		return self._fereastraSingura(acum)

	def _schimba(self, g, randuri):
		"""One change, until the screen stays as it was sent; then the page shows it, all at once."""
		cap = mesajJson({"t": self._deLaTasta()})
		inceput = vazut = self._ceas()
		while randuri:
			self._fasii(g, randuri, cap)
			cap = b""
			while True:
				randuri = self._faze(g)
				acum = self._ceas()
				if randuri or acum - vazut >= LINISTE_S:
					break
				time.sleep(0.002)
			vazut = acum
			if acum - inceput > CEL_MULT_S:
				break
		self._fereastraNoua(True)
		self._gata()

	def _gata(self, numai=None):
		d = {"gata": 1}
		if numai is None and self._fer_noua is not None:
			d["v"], d["t"] = self._fer, self._deLaTasta()
			self._fer_noua = None
		self._trimite(self._impacheteaza(mesajJson(d)), numai)

	def _fereastraSingura(self, acum):
		if self._fer_noua is None or acum - self._fer_noua < FEREASTRA_S:
			return False
		self._gata()
		return True

	def _geometrie(self):
		"""(width, height, stride, bits, first row of the page shown): the last one at every check, the others rarely."""
		acum = self._ceas()
		if self._geom is None or acum - self._geom_la > GEOM_S:
			self._geom, self._geom_la = self.fb.geometrie(), acum
		elif self._geom[4] or self._pagini_fb:
			y = self.fb.pagina()
			if y is not None:
				self._geom = self._geom[:4] + (y,)
		if self._geom is not None and self._geom[4]:
			self._pagini_fb = True         # this receiver draws on two pages in turn
		return self._geom

	def _fereastraNoua(self, acum_chiar=False):
		"""The window of the picture (it leaves with the end mark of the change it belongs to) and the standby (at once)."""
		acum = self._ceas()
		if acum - self._fer_la < FER_S and not acum_chiar:
			return
		self._fer_la = acum
		try:
			f = self._fereastra()
		except Exception:
			f = None
		if f != self._fer:
			self._fer = f
			self._fer_noua = acum
		s = 1 if self.standby() else 0
		if s != self._s:
			self._s = s
			self._trimite(self._impacheteaza(mesajJson({"s": s, "t": self._deLaTasta()})))
		r = self.serviciu()
		if r != self._r_serviciu:
			self._r_serviciu = r
			self._trimite(self._impacheteaza(mesajJson({"r": r})))

	def _deLaTasta(self):
		return round(min(99.0, self._ceas() - self._tasta), 2)

	def _trimis(self, y):
		"""The row y, as it was sent."""
		r = self._randuri[y]
		return r if type(r) is bytes else r[0][r[1]:r[1] + len(self._gol)]

	def _repede(self, g):
		"""The quick check: every row comes to its turn in RARE checks. -> the row that differs, or None."""
		l, h, stride, _b, y0 = g
		self._tur = (self._tur + 7) % RARE        # 7: the rows read one check after another are far apart
		rand, vechi = self.fb.rand, self._trimis
		for y in range(self._tur, h, RARE):
			if rand(y0 + y, stride, l * 4) != vechi(y):
				return y
		return None

	def _faze(self, g):
		"""One phase of whole rows: the sampled ones that differ from what was sent."""
		l, h, stride, _b, y0 = g
		k = self._faza
		self._faza = (k + 1) % FAZE
		rand, vechi = self.fb.rand, self._trimis
		parti = [range(a, min(h, a + 360), FAZE) for a in range(k, h, 360)]
		return [y for p in self._impreuna(lambda p: [y for y in p if rand(y0 + y, stride, l * 4) != vechi(y)], parti) for y in p]

	def _fasii(self, g, randuri, cap=b""):
		"""The rows around the sampled ones that changed: read, compared, and the changed rectangles sent, one zone after another."""
		h = g[1]
		zone = []
		for y in randuri:
			a, b = max(0, y - FAZE + 1), min(h, y + FAZE)
			if zone and a <= zone[-1][1]:
				zone[-1][1] = b
			else:
				zone.append([a, b])
		bucati = [(a + i, min(b, a + i + FASIE)) for a, b in zone for i in range(0, b - a, FASIE)]
		for corp in self._impreuna(lambda ab: self._fasie(g, *ab), bucati):
			if corp:
				self._trimite((self._impacheteaza(cap) if cap else b"") + corp)
				cap = b""

	def _fasie(self, g, a, b, tot=False):
		"""Rows a..b, at most FASIE, read and packed: what differs from what was sent (tot: all that is not empty)."""
		l, _h, stride, _b, y0 = g
		octeti, n = l * 4, b - a
		bloc = self.fb.rand(y0 + a, stride, (n - 1) * stride + octeti)
		self.masuri["randuri"] += n
		if len(bloc) < (n - 1) * stride + octeti:
			return b""
		if n >= FASIE // 2 and stride == octeti:
			proba = range(0, n, FAZE)
			if sum(bloc[i * stride:i * stride + octeti] != (self._gol if tot else self._trimis(a + i)) for i in proba) * 4 > len(proba) * 3:
				for i in range(n):
					self._randuri[a + i] = (bloc, i * stride)
				z = zlib.compressobj(NIVEL, zlib.DEFLATED, -15)
				return z.compress(CAP.pack(PIXELI, 1, 0, 0, a, l, n, len(bloc))) + z.compress(bloc) + z.flush(zlib.Z_FULL_FLUSH)
		corp = b"".join(self._dreptunghiuri(bloc, a, b, stride, octeti, tot))
		return self._impacheteaza(corp) if corp else b""

	def _impreuna(self, functie, bucati):
		"""functie(piece) for every piece, on several cores, the answers in order as they come: reading and packing leave Python's lock."""
		if len(bucati) < 3 or FIRE < 2 or (os.cpu_count() or 1) < 3:
			for x in bucati:
				yield functie(x)
			return
		if self._echipa is None:
			from concurrent.futures import ThreadPoolExecutor
			self._echipa = ThreadPoolExecutor(min(FIRE, os.cpu_count() - 1), "HdsOsdFlux")

		def lucru(x):
			t0 = time.thread_time()
			return functie(x), time.thread_time() - t0

		for f in [self._echipa.submit(lucru, x) for x in bucati]:
			corp, cost = f.result()
			self._cost_echipa += cost
			yield corp

	def _dreptunghiuri(self, bloc, a, b, stride, octeti, tot):
		"""-> the messages with the rectangles that changed."""
		lung = octeti // SEG
		gol = self._gol
		rez, curent = [], None
		for y in range(a, b):
			i = (y - a) * stride
			r = bloc[i:i + octeti]
			vechi = gol if tot else self._trimis(y)
			if r == vechi:
				curent = None
				continue
			self._randuri[y] = r
			s0 = 0
			while r[s0 * lung:(s0 + 1) * lung] == vechi[s0 * lung:(s0 + 1) * lung]:
				s0 += 1
			s1 = SEG - 1
			while r[s1 * lung:(s1 + 1) * lung] == vechi[s1 * lung:(s1 + 1) * lung]:
				s1 -= 1
			if curent is None:
				curent = [s0, s1, y, y]
				rez.append(curent)
			curent[0], curent[1], curent[3] = min(curent[0], s0), max(curent[1], s1), y
		return [mesajPixeli(s0 * lung // 4, y1, (s1 + 1 - s0) * lung // 4, [self._randuri[y][s0 * lung:(s1 + 1) * lung] for y in range(y1, y2 + 1)])
			for s0, s1, y1, y2 in rez]

	def _intreg(self, g, noi):
		"""The whole layer to the new pages (and to those that were behind). The others get what changed since the last check first,
		then the strips that change while the new ones are served."""
		l, h, _s, _b, _y0 = g
		self._gol = bytes(l * 4)
		altii = [c for c in self._clienti if c not in noi and not c.intreg]
		if altii and self._randuri:
			self._schimba(g, range(FAZE - 1, h, FAZE))
		vechi, self._randuri = self._randuri, [self._gol] * h
		self._plin = self._ceas()
		for c in noi:
			c.intreg = False
			prima = b"" if c.pornit else ANTET_GZIP
			c.pornit = True
			self._trimite(prima + self._impacheteaza(mesajJson({"l": l, "h": h, "f": FORMA, "r": self._r_serviciu or "", "s": self._s or 0, "t": self._deLaTasta()})), c)
		fasii = [(a, min(h, a + FASIE)) for a in range(0, h, FASIE)]
		for (a, b), corp in zip(fasii, self._impreuna(lambda ab: self._fasie(g, ab[0], ab[1], True), fasii)):
			if corp:
				for c in noi:
					if c in self._clienti:
						self._trimite(corp, c)
			if altii and vechi:
				acum, self._randuri = self._randuri, vechi
				inainte, self._randuri = [self._trimis(y) for y in range(a, b)], acum
				noua = [self._trimis(y) for y in range(a, b)]
				if noua == inainte:
					continue
				corp = self._impacheteaza(mesajPixeli(0, a, l, noua))
				for c in altii:
					if c in self._clienti:
						self._trimite(corp, c)
		sfarsit = self._impacheteaza(mesajJson({"gata": 1, "v": self._fer}))
		for c in noi + altii:
			if c in self._clienti:
				self._trimite(sfarsit, c)
		self._fer_noua = None


_FLUX = []


def flux():
	if not _FLUX:
		_FLUX.append(Flux())
	return _FLUX[0]


def trezeste(tasta=True):
	"""For the routes that give keys to the interface: nothing at all when no page has ever been open."""
	if _FLUX:
		_FLUX[0].trezeste(tasta)
