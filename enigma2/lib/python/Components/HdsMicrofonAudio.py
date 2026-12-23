# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Captură la cerere. Nicio intrare de decodor sau buclă de redare."""
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

RATA = 16000
DURATA = 5


def intrari(radacina="/proc/asound"):
	for info in sorted(Path(radacina).glob("card*/pcm*c/info")):
		card = info.parent.parent
		try:
			date = info.read_text(errors="replace")[:4096]
			nume = (card / "id").read_text().strip()
		except OSError:
			continue
		dev = re.search(r"^device:\s*(\d+)\s*$", date, re.M)
		if not dev or not re.search(r"^stream:\s*CAPTURE\s*$", date, re.M):
			continue
		if not ((card / "usbid").exists() or (card / "stream0").exists() or
				re.search(r"usb|jio|bluetooth|remote|voice|microphone|headset|pdm mic", nume + " " + date, re.I)):
			continue
		if re.fullmatch(r"[A-Za-z0-9_]+", nume):
			yield "plughw:CARD=%s,DEV=%s" % (nume, dev[1])


def proces(args, stop, termen, date=None):
	if stop.is_set():
		raise InterruptedError
	p = subprocess.Popen(args, stdin=subprocess.PIPE if date is not None else subprocess.DEVNULL,
		stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
	final = time.monotonic() + termen
	try:
		while not stop.is_set():
			if time.monotonic() >= final:
				raise TimeoutError
			try:
				out = p.communicate(date, timeout=.08)[0]
			except subprocess.TimeoutExpired:
				date = None
				continue
			if p.returncode:
				raise OSError("proces")
			return out
		raise InterruptedError
	finally:
		if p.poll() is None:
			p.kill()
			p.communicate()


def bluetooth(stop):
	# A2DP este ieșire. Pentru microfon folosim numai SCO (HFP/HSP).
	if not shutil.which("bluetoothctl"):
		return
	try:
		lista = proces(["bluetoothctl", "devices", "Connected"], stop, 2).decode(errors="replace")
		macuri = re.findall(r"^Device ((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}) ", lista, re.M)
		if not macuri:
			return
		from Components import HdsBluetoothSunet as bt
		if not os.path.exists(bt.BLUEALSA) and not bt.sunet._instaleaza():
			return
		if not stop.is_set() and bt._comanda(["pidof", "bluealsa"], timeout=2)[0] != 0:
			bt.sunet._pornesteStiva()
		for mac in macuri:
			yield "plug:'bluealsa:DEV=%s,PROFILE=sco'" % mac
	except (OSError, ImportError):
		return


def windows(stop, secunde):
	# WAVE_MAPPER selectează microfonul implicit inclusiv după reconectare.
	import ctypes as C
	class Format(C.Structure):
		_pack_ = 2
		_fields_ = [(k, C.c_uint16 if k not in ("rate", "bps") else C.c_uint32)
			for k in ("fmt", "channels", "rate", "bps", "align", "bits", "extra")]

	class Header(C.Structure):
		_fields_ = [("data", C.c_void_p), ("size", C.c_uint32), ("used", C.c_uint32),
			("user", C.c_size_t), ("flags", C.c_uint32), ("loops", C.c_uint32),
			("next", C.c_void_p), ("reserved", C.c_size_t)]

	win = C.windll.winmm
	h = C.c_void_p()
	buf = C.create_string_buffer(RATA * 2 * secunde)
	head = Header(C.addressof(buf), len(buf))
	fmt = Format(1, 1, RATA, RATA * 2, 2, 16, 0)
	if win.waveInOpen(C.byref(h), -1, C.byref(fmt), 0, 0, 0):
		raise OSError("waveInOpen")
	prepared = False
	try:
		args = h, C.byref(head), C.sizeof(head)
		if win.waveInPrepareHeader(*args):
			raise OSError("waveInPrepareHeader")
		prepared = True
		if win.waveInAddBuffer(*args) or win.waveInStart(h):
			raise OSError("waveInStart")
		end = time.monotonic() + secunde + 2
		while not head.flags & 1:
			if stop.wait(.04) or time.monotonic() > end:
				raise InterruptedError
		return buf.raw[:head.used]
	finally:
		win.waveInReset(h)
		if prepared:
			win.waveInUnprepareHeader(*args)
		win.waveInClose(h)


def surse(stop, secunde):
	from Components.HdsResursePC import pePC
	alsa = shutil.which("arecord")
	if alsa:
		yield from intrari()
	if pePC():
		if shutil.which("parec"):
			yield ["parec", "--raw", "--format=s16le", "--rate=16000", "--channels=1"]
		if alsa:
			yield "default"
	if alsa:
		yield from bluetooth(stop)


def captura(stop, secunde=DURATA):
	from Components.HdsVorbire import wavPcm
	if stop.is_set():
		raise InterruptedError
	if os.name == "nt":
		pcm = windows(stop, secunde)
	else:
		for sursa in surse(stop, secunde):
			if stop.is_set():
				raise InterruptedError
			try:
				if isinstance(sursa, list):
					# PulseAudio nu are durată de înregistrare. Limităm citirea în timp.
					pcm = pulse(sursa, stop, secunde)
				else:
					pcm = proces(["arecord", "-q", "-D", sursa, "-t", "raw", "-f", "S16_LE",
						"-c", "1", "-r", str(RATA), "-d", str(secunde)], stop, secunde + 2)
				if pcm:
					break
			except OSError:
				continue
		else:
			raise OSError("microfon")
	if stop.is_set():
		raise InterruptedError
	if len(pcm) < RATA or len(pcm) > 2 * RATA * secunde or len(pcm) % 2:
		raise OSError("pcm")
	if not any(abs(x) > 150 for x in memoryview(pcm).cast("h")):
		raise ValueError("liniste")
	return wavPcm(pcm, RATA, 1)


def pulse(args, stop, secunde):
	import select
	with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
		buf = bytearray()
		end = time.monotonic() + secunde + 2
		size = secunde * RATA * 2
		try:
			while len(buf) < size and not stop.is_set() and time.monotonic() < end:
				if select.select([p.stdout], [], [], .08)[0]:
					b = os.read(p.stdout.fileno(), min(size - len(buf), 8192))
					if not b:
						break
					buf.extend(b)
			return bytes(buf)
		finally:
			p.kill()
