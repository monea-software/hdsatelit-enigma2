# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Plays the decoder of the television for ecran.so, on a computer: keeps every stream as it came (OUT/NN-video-CODEC.pes, NN-audio-CODEC.pes), answers with the
clock of the last packet, and at the end says what is wrong in the packets: gaps, wrong starts, times that jump.
  python3 decodor-proba.py SOCKET_NAME OUT_FOLDER [seconds without anything until the end, 8]"""
import os
import socket
import struct
import sys
import threading
import time

nume, iesire, liniste = sys.argv[1], sys.argv[2], float((sys.argv + ["8"])[3])
CODEC = (("?", "h264", "hevc", "mpeg2", "mpeg4", "vp9", "av1", "vp8"), ("?", "mp2", "mp3", "aac", "latm", "ac3", "eac3", "pcm", "?", "dts"))
os.makedirs(iesire, exist_ok=True)
t0, viu, sir, fire = time.time(), [time.time()], [0], []
principal, gata = [None], [False]


def spune(t):
	print("%6.2f %s" % (time.time() - t0, t), flush=True)


def pts(b, k):
	p = b[k + 9:k + 14]
	return (p[0] >> 1 & 7) << 30 | p[1] << 22 | p[2] >> 1 << 15 | p[3] << 7 | p[4] >> 1


def pachete(b, video):
	"""[(PTS or None, first byte of the data, end)]: a length of 0 means until the next start of a packet"""
	r, k, semn = [], 0, b"\0\0\1" + (b"\xe0" if video else b"\xc0")
	while k + 9 <= len(b):
		if b[k:k + 4] != semn:
			u = b.find(semn, k)
			r.append(("WRONG", k, u if u >= 0 else len(b)))
			if u < 0:
				break
			k = u
		n = b[k + 4] << 8 | b[k + 5]
		z = k + 6 + n if n else b.find(semn, k + 9)
		z = len(b) if z < 0 else z
		r.append((pts(b, k) if b[k + 7] & 0x80 else None, k + 9 + b[k + 8], z))
		k = z
	return r


def flux(x):
	h = struct.unpack("<8i", x.recv(32, socket.MSG_WAITALL))
	k, nr = h[1], sir[0]
	sir[0] += 1
	ce = "%02d-%s-%s" % (nr, "audio" if k else "video", CODEC[k][h[2]])
	spune("STREAM %s (the receiver's type %d)" % (ce, h[3]))
	b, spus = bytearray(), 0
	while True:
		x.settimeout(1)
		try:
			d = x.recv(65536)
		except TimeoutError:
			if gata[0]:
				break
			continue
		if not d:
			break
		b += d
		viu[0] = time.time()
		if viu[0] - spus > 0.1 and principal[0]:
			spus = viu[0]
			u = b.rfind(b"\0\0\1" + (b"\xc0" if k else b"\xe0"))
			if u >= 0 and len(b) > u + 14 and b[u + 7] & 0x80:
				p = pts(b, u)
				principal[0].sendall(struct.pack("<8i", 21, k, p & 0x7FFFFFFF, p >> 32, 1, 0, 0, 0))
	if not b:
		spune("end of %s: empty" % ce)
		return
	with open("%s/%s.pes" % (iesire, ce), "wb") as f:
		f.write(b)
	p = pachete(b, not k)
	with open("%s/%s.es" % (iesire, ce), "wb") as f:
		for _t, a, z in p:
			f.write(b[a:z])
	t = [x[0] for x in p if isinstance(x[0], int)]
	spune("end of %s: %d kB, %d packets (%d with a time, %d wrong, %d empty), PTS %.3f - %.3f s, starts %s" % (ce, len(b) >> 10, len(p), len(t), sum(x[0] == "WRONG" for x in p),
		sum(x[1] == x[2] for x in p), t and min(t) / 90000, t and max(t) / 90000, bytes(b[p[0][1]:p[0][1] + 12]).hex()))


def asculta(n, f):
	s = socket.socket(socket.AF_UNIX)
	s.bind("\0" + n)
	s.listen()

	def primeste():
		while True:
			t = threading.Thread(target=f, args=(s.accept()[0],), daemon=True)
			fire.append(t)
			t.start()
	threading.Thread(target=primeste, daemon=True).start()


NR = ({21: "STOP", 22: "PLAY", 23: "FREEZE", 24: "CONTINUE", 25: "SELECT_SOURCE", 31: "FAST_FORWARD", 32: "SLOWMOTION", 34: "CLEAR_BUFFER", 36: "SET_STREAMTYPE"},
	{1: "STOP", 2: "PLAY", 3: "PAUSE", 4: "CONTINUE", 5: "SELECT_SOURCE", 6: "SET_MUTE", 7: "SET_AV_SYNC", 8: "SET_BYPASS_MODE", 9: "CHANNEL_SELECT", 12: "CLEAR_BUFFER"})


def comenzi(x):
	principal[0] = x
	if os.environ.get("CODECURI"):		# "bits of the picture,bits of the sound" in base 2: a television that does not have them all
		x.sendall(struct.pack("<8i", 46, *[int(v, 2) for v in os.environ["CODECURI"].split(",")], 0, 0, 0, 0, 0))
	while True:
		b = x.recv(32, socket.MSG_WAITALL)
		if len(b) < 32:
			spune("closed")
			return
		viu[0] = time.time()
		m = struct.unpack("<8i", b)
		if m[0] == 30:
			spune("%s %s %d" % ("audio" if m[1] else "video", NR[m[1] & 1].get(m[2], "request %d" % m[2]), m[3]))


asculta(nume, comenzi)
asculta(nume + ".es", flux)
while time.time() - viu[0] < liniste:
	time.sleep(0.2)
gata[0] = True		# what did not end by itself is kept too
for t in fire:
	t.join(1.5)
