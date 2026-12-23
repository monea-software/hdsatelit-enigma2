# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Paul, a Romanian man's voice made on the receiver itself, without internet (PRP2112A, Eduard 21.12 16:13).

The separate program hds-paul (RHVoice, its own licences) keeps the voice in memory, ~40 MB; a cue goes to it as text and
comes back as 48 kHz PCM, louder or softer already, so no ffmpeg is started for it. The package (16.5 MB) comes from the
feed when dubbing in Romanian is on, so that the voice is here when the internet is not. The voice: Paul Bogorin, Stefan Moisei,
Zvonimir Stanecic, CC-BY-SA 4.0."""
import json
import os
import select
import struct
import subprocess
import threading
import time

PROGRAM = "/usr/bin/hds-paul"
DATE = "/usr/share/hds-paul"
PACHET = "hds-paul"
VOCE = "ro-RO-Paul"
TERMEN_S = 12.0
PORNIRE_S = 15.0
LENT = 1.2				# seconds of work for a second of voice, over LENT_ORI cues: this processor is too slow for it
LENT_ORI = 3
AUTORI = "Paul Bogorin, Stefan Moisei, Zvonimir Stanecic; CC-BY-SA 4.0; RHVoice"

_zavor = threading.Lock()
_proces = [None]
_cerut = [-1e9]
_ritm = []				# work for a second of voice, the last cues


def _jurnal(text):
	print("[HdsDublajPaul] %s" % text)


def are():
	return os.access(PROGRAM, os.X_OK) and os.path.isdir(DATE)


def bun(limba):
	"""can this voice read in this language, here and now"""
	return limba == "ro" and are() and not (len(_ritm) >= LENT_ORI and min(_ritm[-LENT_ORI:]) > LENT)


def cerePachetul():
	"""Main loop: the package from the signed feed, asked again after 10 minutes at the earliest; True when asked now"""
	acum = time.monotonic()
	if are() or acum - _cerut[0] < 600:
		return False
	_cerut[0] = acum
	try:
		from Components import HdsLimbaRestaurare
		return HdsLimbaRestaurare.cereTraducereLocala([PACHET])
	except Exception as e:
		_jurnal("package: %s" % e.__class__.__name__)
		return False


def _linie(p, termen):
	"""one line of the program, or ValueError when it does not come in time"""
	b = b""
	sfarsit = time.monotonic() + termen
	while not b.endswith(b"\n"):
		ramas = sfarsit - time.monotonic()
		if ramas <= 0 or os.name != "nt" and not select.select([p.stdout], [], [], ramas)[0]:
			raise ValueError("local")
		c = p.stdout.read(1)
		if not c:
			raise ValueError("local")
		b += c
	return json.loads(b)


def _porneste():
	p = _proces[0]
	if p is not None and p.poll() is None:
		return p
	p = _proces[0] = subprocess.Popen([PROGRAM, DATE, "Paul"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
	r = _linie(p, PORNIRE_S)
	if not r.get("ready"):
		raise ValueError("local")
	_jurnal("voice in memory in %.2f s" % r.get("load_s", 0))
	return p


def _opreste():
	p, _proces[0] = _proces[0], None
	if p is not None:
		try:
			p.kill()
			p.wait()
		except OSError:
			pass


def pcm(text, viteza=100, volum=100):
	"""the cue as 48 kHz mono s16le; worker threads"""
	b = " ".join(text.split()).encode("utf-8")[:4000].decode("utf-8", "ignore").encode("utf-8")
	if not b:
		raise ValueError("text")
	with _zavor:
		z = time.monotonic()
		try:
			p = _porneste()
			pachet = memoryview(struct.pack("<III", len(b), int(viteza), int(volum)) + b)
			while pachet:
				pachet = pachet[p.stdin.write(pachet):]
			r = _linie(p, TERMEN_S)
			n, date = r["bytes"], bytearray()
			while len(date) < n:
				c = p.stdout.read(n - len(date))
				if not c:
					raise ValueError("local")
				date += c
		except Exception:
			_opreste()		# the next cue starts it again
			raise
	if not r.get("ok") or not date:
		raise ValueError("pcm")
	_ritm.append((time.monotonic() - z) / max(0.1, len(date) / 96000.0))
	del _ritm[:-8]
	return bytes(date)
