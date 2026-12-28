# -*- coding: utf-8 -*-
"""E2A2412A: plays the Android application for ecran.so, on a computer or in the virtual machine: gets the shared picture, writes when each part of it
arrives, presses keys and keeps the pictures (raw BGRA, brute_png.py makes them PNG).
  python3 aplicatia-proba.py SOCKET_NAME OUT_FOLDER KEY[,KEY...] [quiet seconds before each key]"""
import mmap
import select
import socket
import struct
import sys
import threading
import time

nume, iesire, taste, liniste = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",") if x], float((sys.argv + ["4"])[4])
s = socket.socket(socket.AF_UNIX)
s.bind("\0" + nume)
s.listen()
es = socket.socket(socket.AF_UNIX)
es.bind("\0" + nume + ".es")
es.listen()
t0 = time.time()


def flux(x):
	"""one stream of the decoder: counts the PES packets and says the last PTS back as the clock"""
	h = struct.unpack("<8i", x.recv(32, socket.MSG_WAITALL))
	ce, n, oct_, b, spus = "audio" if h[1] else "video", 0, 0, b"", 0
	print("%.2f STREAM %s type %d" % (time.time() - t0, ce, h[2]), flush=True)
	while True:
		d = x.recv(65536)
		if not d:
			break
		oct_ += len(d)
		b = b[-20:] + d
		k = b.find(b"\0\0\1" + (b"\xe0" if ce == "video" else b"\xc0"))
		if k >= 0 and len(b) > k + 14 and b[k + 7] & 0x80:
			p = b[k + 9:k + 14]
			pts = (p[0] >> 1 & 7) << 30 | p[1] << 22 | p[2] >> 1 << 15 | p[3] << 7 | p[4] >> 1
			n += 1
			if time.time() - spus > 0.5:
				spus = time.time()
				c.sendall(struct.pack("<8i", 21, h[1], pts & 0x7FFFFFFF, pts >> 32, 1, 0, 0, 0))
				print("%.2f %s: %d packets, %d kB, PTS %.2f s, starts %s" % (spus - t0, ce, n, oct_ >> 10, pts / 90000, b[k + 14:k + 22].hex()), flush=True)
	print("%.2f end of %s: %d packets, %d kB" % (time.time() - t0, ce, n, oct_ >> 10), flush=True)


def fluxuri():
	while True:
		threading.Thread(target=flux, args=(es.accept()[0],), daemon=True).start()


threading.Thread(target=fluxuri, daemon=True).start()
c, _ = s.accept()
print("%.2f connected" % (time.time() - t0), flush=True)
m, lat, inalt, ultimul, apasat, n = None, 0, 0, time.time(), 0, 0


def poza(ce):
	if m:
		with open("%s/%02d-%s-%dx%d.bgra" % (iesire, n, ce, lat, inalt), "wb") as f:
			f.write(m[:lat * inalt * 4])


while True:
	r, _, _ = select.select([c], [], [], 0.2)
	if r:
		d, fd, _, _ = socket.recv_fds(c, 32, 1)
		if len(d) < 32:
			print("%.2f closed" % (time.time() - t0), flush=True)
			break
		x = struct.unpack("<8i", d)
		if x[0] == 1:
			lat, inalt = x[1], x[2]
			if fd:
				m = mmap.mmap(fd[0], x[4], mmap.MAP_SHARED, mmap.PROT_READ)
			print("%.2f screen %dx%d" % (time.time() - t0, lat, inalt), flush=True)
		elif x[0] == 30:
			print("%.2f decoder %s request %d (%d)" % (time.time() - t0, "audio" if x[1] else "video", x[2], x[3]), flush=True)
		elif x[0] == 2:
			ultimul = time.time()
			print("%.2f frame %d rows %d-%d%s" % (ultimul - t0, x[1], x[2], x[3], " KEY TO PICTURE %.0f ms" % ((ultimul - apasat) * 1000) if apasat else ""), flush=True)
			apasat = 0
	elif m and time.time() - ultimul > liniste:
		poza("liniste")
		if n == len(taste):
			print("%.2f done" % (time.time() - t0), flush=True)
			break
		k, n = taste[n], n + 1
		print("%.2f key %d" % (time.time() - t0, k), flush=True)
		apasat = ultimul = time.time()
		for v in (1, 0):
			c.sendall(struct.pack("<8i", 10, k, v, 0, 0, 0, 0, 0))
			time.sleep(0.08)
