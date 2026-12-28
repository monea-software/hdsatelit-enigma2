# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The application and its decoder, played by this computer for a whole Enigma2 (proba-enigma2.sh): takes the picture of the menus, the marks of plugin-proba and the
streams, and "plays" them at their real speed: it reads no more than 1.5 s ahead, says the clock and the size, stands in a pause. Nothing is decoded; the
streams are checked as they pass.
  python3 televizor-proba.py SOCKET_NAME OUT_FOLDER [bits of the picture codecs,bits of the sound codecs, base 2]"""
import mmap
import os
import socket
import struct
import sys
import threading
import time

nume, iesire = sys.argv[1], sys.argv[2]
codecuri = [int(x, 2) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [0b1111111110, 0b1111111110]
CODEC = (("?", "h264", "hevc", "mpeg2", "mpeg4", "vp9", "av1", "vp8"), ("?", "mp2", "mp3", "aac", "latm", "ac3", "eac3", "pcm", "?", "dts"))
os.makedirs(iesire, exist_ok=True)
t0, L = time.time(), threading.RLock()


def spune(t):
	print("%7.2f %s" % (time.time() - t0, t), flush=True)


class Ceas:
	pts, la, sta, capat = None, 0, [False, False], 0

	def acum(self):
		if self.pts is None:
			return None
		return self.pts if any(self.sta) else min(self.pts + time.time() - self.la, max(self.capat, self.pts))

	def pauza(self, k, da):
		with L:
			p = self.acum()
			self.sta[k] = da
			if p is not None:
				self.pts, self.la = p, time.time()


ceas, principal, vii = Ceas(), [None], [None, None]


def catre(*m):
	if principal[0]:
		try:
			principal[0].sendall(struct.pack("<8i", *(list(m) + [0] * (8 - len(m)))))
		except OSError:
			pass


stare = [None, None]		# what each stream does now: for who looks for a channel that stands


def bate():
	n = 0
	while True:
		time.sleep(0.1)
		n += 1
		if os.environ.get("TOATE") and n % 20 == 0:
			spune("clock %s, paused %s, streams %s" % (ceas.acum(), ceas.sta, stare))
		with L:
			p = ceas.acum()
			if p is not None:
				x = int(p * 90000)
				for k in (0, 1):
					if vii[k]:
						catre(21, k, x & 0x7FFFFFFF, x >> 32, int(not any(ceas.sta) and p < ceas.capat))


def flux(x):
	h = struct.unpack("<8i", x.recv(32, socket.MSG_WAITALL))
	k, eu = h[1], object()
	ce = "%s %s" % ("sound" if k else "picture", CODEC[k][h[2]])
	with L:
		if k == 0 or not vii[0]:
			ceas.pts, ceas.capat = None, 0
		vii[k] = eu
	b, n, oct_, primul, p, sar = b"", 0, 0, None, 0, 0
	semn = b"\0\0\1" + (b"\xc0" if k else b"\xe0")
	while True:
		stare[k] = "waits for data after %d packets, %s" % (n, p)
		d = x.recv(16384 if k == 0 else 1024)
		stare[k] = "full, %d packets, %s" % (n, p)
		if not d:
			break
		oct_ += len(d)
		if sar >= len(d):		# still inside a packet that has said its length: its data may look like the start of another
			sar -= len(d)
			continue
		b += d[sar:]
		sar = 0
		while True:
			u = b.find(semn)
			if u < 0 or len(b) < u + 14:
				b = b[max(0, len(b) - 3):] if u < 0 else b[u:]
				break
			if b[u + 7] & 0x80:
				q = b[u + 9:u + 14]
				p = ((q[0] >> 1 & 7) << 30 | q[1] << 22 | q[2] >> 1 << 15 | q[3] << 7 | q[4] >> 1) / 90000
				n += 1
				if primul is None:
					primul = p
					spune("STREAM %s begins at %.2f s" % (ce, p))
					if k == 0:
						catre(22, 1280, 720, 1, 25000, 1)
				with L:
					if vii[k] is eu:		# not what is left of the channel before
						if ceas.pts is None:
							ceas.pts, ceas.la = p, time.time()
						ceas.capat = max(ceas.capat, p)
			z = b[u + 4] << 8 | b[u + 5]
			z = u + (6 + z if z else 14)
			sar = max(0, z - len(b))
			b = b[z:]
			if sar:
				break
		while vii[k] is eu:		# the buffer of a decoder: 1.5 s ahead, then who writes waits
			a = ceas.acum()
			if a is None or p - a < 1.5:
				break
			try:
				if x.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b"":
					break
			except BlockingIOError:
				pass
			time.sleep(0.02)
	with L:
		if vii[k] is eu:
			vii[k] = None
	if n:
		spune("end of %s: %d kB, %d packets, %.2f - %.2f s" % (ce, oct_ >> 10, n, primul, p))


NR = {(0, 21): "STOP", (0, 23): "FREEZE", (0, 24): "CONTINUE", (1, 1): "STOP", (1, 3): "PAUSE", (1, 4): "CONTINUE"}


def ecran(x):
	principal[0] = x
	catre(46, *codecuri)
	m, lat, inalt = None, 0, 0
	while True:
		d, fd, _f, _a = socket.recv_fds(x, 32, 1)
		if len(d) < 32:
			spune("Enigma2 has closed the screen")
			return
		v = struct.unpack("<8i", d)
		if v[0] == 1:
			lat, inalt = v[1], v[2]
			if fd:
				m = mmap.mmap(fd[0], v[4], mmap.MAP_SHARED, mmap.PROT_READ)
			poza.m = lambda: (m[:lat * inalt * 4], lat, inalt)
		elif v[0] == 2:
			desen(v[2], v[3])
		elif v[0] == 30 and (v[1], v[2]) in NR:
			if os.environ.get("TOATE"):
				spune("%s %s, clock %s" % ("sound" if v[1] else "picture", NR[v[1], v[2]], ceas.acum()))
			ceas.pauza(v[1], v[2] in ((23,) if v[1] == 0 else (3,)))


tasta = {"n": None}		# the last key pressed here: its name, when, how many drawings since, and the picture before this drawing


def apasa(n, cod):
	"""a key as the application sends it, and from now on every drawing is told: how long after the key, which rectangle has really changed, a picture of it"""
	b, lat, _i = poza.m()
	tasta.update(n=n, t=time.monotonic(), k=0, inainte=b, prima=None)
	catre(10, cod, 1)
	time.sleep(0.03)
	catre(10, cod, 0)


def desen(sus, jos):
	if tasta["n"] is None:
		return
	ms = (time.monotonic() - tasta["t"]) * 1000
	if ms > 3500:
		return
	b, lat, _i = poza.m()
	a, r = tasta["inainte"], [10 ** 6, 10 ** 6, 0, 0]
	for y in range(sus, jos):
		x, z = a[y * lat * 4:(y + 1) * lat * 4], b[y * lat * 4:(y + 1) * lat * 4]
		if x != z:
			de = next(i for i in range(0, lat * 4, 4) if x[i:i + 4] != z[i:i + 4]) // 4
			la = next(i for i in range(lat * 4 - 4, -1, -4) if x[i:i + 4] != z[i:i + 4]) // 4 + 1
			r = [min(r[0], de), min(r[1], y), max(r[2], la), max(r[3], y + 1)]
	tasta["inainte"], tasta["k"] = b, tasta["k"] + 1
	if r[2] == 0:
		return spune("   %-6s %5.0f ms  drawn, nothing changed (rows %d-%d)" % (tasta["n"], ms, sus, jos))
	spune("   %-6s %5.0f ms  %dx%d at %d,%d" % (tasta["n"], ms, r[2] - r[0], r[3] - r[1], r[0], r[1]))
	with open("%s/taste/%s-%02d-%04dms-%dx%d.bgra" % (iesire, tasta["n"], tasta["k"], ms, r[2] - r[0], r[3] - r[1]), "wb") as g:
		for y in range(r[1], r[3]):
			g.write(b[(y * lat + r[0]) * 4:(y * lat + r[2]) * 4])


def poza(n):
	b, lat, inalt = poza.m()
	open("%s/%s-%dx%d.bgra" % (iesire, n, lat, inalt), "wb").write(b)		# brute_png.py makes it a PNG


def plugin(x):
	x.sendall(b"")
	for l in x.makefile("r", encoding="utf-8"):
		spune("PLUGIN " + l.strip())


def asculta(n, f):
	s = socket.socket(socket.AF_UNIX)
	s.bind("\0" + n)
	s.listen()

	def primeste():
		while True:
			threading.Thread(target=f, args=(s.accept()[0],), daemon=True).start()
	threading.Thread(target=primeste, daemon=True).start()


asculta(nume, ecran)
asculta(nume + ".es", flux)
asculta(nume + ".redare", plugin)
threading.Thread(target=bate, daemon=True).start()
fer, d = None, os.environ.get("VMPEG", "")
for l in sys.stdin:		# what Enigma2 writes: kept, the lines of the test shown; a picture is taken where it asks
	print(l.rstrip()[:260] if "[canal]" in l or "[HdsAndroid]" in l or "[ecran]" in l or "raceback" in l or "eServiceMP3" in l and "rror" in l else "", end="\n" if "[canal]" in l or "[HdsAndroid]" in l or "[ecran]" in l or "raceback" in l or "eServiceMP3" in l and "rror" in l else "", flush=True)
	open(iesire + "/enigma2.log", "a", encoding="utf-8").write("%.2f %s" % (time.time() - t0, l))
	if "KEY " in l and "[canal]" in l:		# KEY name code
		os.makedirs(iesire + "/taste", exist_ok=True)
		apasa(*[f(x) for f, x in zip((str, int), l.split("KEY ")[1].split()[:2])])
	if "PHOTO " in l:
		time.sleep(0.5)
		poza(l.split("PHOTO ")[1].split()[0])
	try:
		x = " ".join(open(d + "/dst_" + n).read().strip().lstrip("0") or "0" for n in ("left", "top", "width", "height"))
		if x != fer:
			fer = x
			spune("WINDOW OF THE PICTURE (hexadecimal, 720x576): " + x)
	except OSError:
		pass
	if "[canal] DONE" in l:
		break
