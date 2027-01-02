# -*- coding: utf-8 -*-
# Copyright (C) 2026-2027 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsProfilTehnic.py: the technical description of the board, for the virtual receiver on which the image is tested
# before it reaches people. Part of the "receiver" data of a beta tester (HdsBetaTester), once per model and version;
# also one command of the remote assistance: python3 /usr/lib/enigma2/python/Components/HdsProfilTehnic.py
#
# Only reads. Left out: serial numbers, MAC and IP addresses, network names, keys, OTP, conditional access, HDCP. From
# /proc/stb all the names, but values only where the driver also publishes the list of accepted values (<name>_choices)
# and the four files with the model: other files can block or start something when they are read. The start messages of
# the kernel go only with the "logs" type also ticked. Imports nothing from enigma2: runs by itself and in PC tests.

import gzip
import os
import re
import time

VERSIUNE = 1
BUGET_S = 20            # the whole collection; what does not fit in time is listed in "lipsa"
FISIER_MAX = 64 * 1024
COMPRIMAT_MAX = 200 * 1024
DT_VALOARE_MAX = 512
DT_TOTAL_MAX = 200 * 1024

_INTERZIS = re.compile(r"serial|mac[-_]?addr|local-mac|ethaddr|(^|[-_/])(mac|sn|uid|cid|otp|key|keys|secret|hash|cipher|hdcp|token|password|passwd|ssid|psk)([-_/.]|$)"
	r"|(^|[-_/])(ca|ci|cam|csa|descrambler)\d*([-_/.]|$)", re.I)
_MAC = re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I)
_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IP6 = re.compile(r"(?i)(?<![0-9a-f:])(?=[0-9a-f:]*::|(?:[0-9a-f]{1,4}:){7})(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{1,4}(?![0-9a-f:])")
_CMD = re.compile(r"(?i)\b([\w.-]*(?:serial|mac|ethaddr|chipid|cpuid|uuid|cid|key|hash|token|pass|psk|ssid|secret|user|login)[\w.-]*)\s*[=:]\s*[^\s,;]+")
_RAND = re.compile(r"(?i)serial|ssid|authenticat|associat|\bkey\b|otp|password|hostname")
PROC = ("cmdline", "version", "iomem", "interrupts", "misc", "devices", "modules", "filesystems", "cpuinfo", "partitions", "fb",
	"asound/cards", "asound/pcm", "asound/devices")
STB_INFO = ("info/model", "info/boxtype", "info/chipset", "info/vumodel")


def curata(text):
	"""No addresses and no identifiers in a text that stays readable."""
	text = _CMD.sub(lambda m: m.group(1) + "=<scos>", text)
	return _IP.sub("<ip>", _IP6.sub("<ip>", _MAC.sub("<mac>", text)))


def _citeste(cale, maxim=FISIER_MAX):
	"""Text of a small file, without waiting for a file that has nothing to say, or None."""
	try:
		fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
	except OSError:
		return None
	try:
		bucati = []
		while maxim > 0:
			b = os.read(fd, min(maxim, 16384))
			if not b:
				break
			bucati.append(b)
			maxim -= len(b)
		return b"".join(bucati)
	except OSError:
		return None
	finally:
		os.close(fd)


def _text(cale, maxim=FISIER_MAX):
	b = _citeste(cale, maxim)
	return None if b is None else b.decode("utf-8", "replace").replace("\0", " ").strip()


def _valoare(b):
	"""A device tree property: texts as they are, numbers in hex."""
	if b.endswith(b"\0") and len(b) > 1 and all(32 <= c < 127 or c == 0 for c in b) and b"\0\0" not in b:
		return curata(b[:-1].decode("ascii").replace("\0", "|"))
	return "0x" + b.hex()


def _arbore(baza, gata):
	"""{"/soc/uart@f8b00000:reg": "0x..."}; the names that may hold an identifier are not read at all."""
	d, total = {}, 0
	for dosar, dosare, fisiere in os.walk(baza):
		dosare[:] = sorted(x for x in dosare if not _INTERZIS.search(x))
		rel = dosar[len(baza):].replace(os.sep, "/") or "/"
		for nume in sorted(fisiere):
			if gata():
				return d, True
			if nume in ("name", "phandle", "linux,phandle") or _INTERZIS.search(nume):
				continue
			b = _citeste(os.path.join(dosar, nume), DT_VALOARE_MAX + 1)
			if b is None:
				continue
			v = _valoare(b) if len(b) <= DT_VALOARE_MAX else "<%d+>" % DT_VALOARE_MAX
			total += len(rel) + len(nume) + len(v)
			if total > DT_TOTAL_MAX:
				return d, True
			d["%s:%s" % (rel, nume)] = v
	return d, False


def _stb(baza, gata):
	"""(all names, {name: [value, accepted values]}) of /proc/stb."""
	nume = []
	for dosar, dosare, fisiere in os.walk(baza):
		dosare.sort()
		nume += [os.path.join(dosar, f)[len(baza) + 1:].replace(os.sep, "/") for f in sorted(fisiere)]
		if gata() or len(nume) > 4000:
			break
	stiute, valori = set(nume), {}
	for n in nume:
		if gata():
			break
		if n in STB_INFO:
			valori[n] = [curata(_text(os.path.join(baza, n), 128) or ""), None]
		elif n.endswith("_choices") and n[:-8] in stiute and not _INTERZIS.search(n):
			valori[n[:-8]] = [_text(os.path.join(baza, n[:-8]), 256), _text(os.path.join(baza, n), 2048)]
	return nume, valori


def _dispozitive(baza, fisiere):
	d = {}
	try:
		for x in sorted(os.listdir(baza))[:300]:
			d[x] = [curata(_text(os.path.join(baza, x, f), 128) or "") for f in fisiere]
	except OSError:
		pass
	return d


def culege(radacina="", cu_jurnal=False, ceas=time.monotonic):
	"""The whole description as a dictionary ready for JSON, never an exception for a missing file."""
	capat = ceas() + BUGET_S
	lipsa = []

	def gata():
		return ceas() > capat

	def cale(x):
		return radacina + x

	d = {"versiune": VERSIUNE, "nucleu": os.uname().release if hasattr(os, "uname") and not radacina else ""}
	d["proc"] = {}
	for n in PROC:
		t = _text(cale("/proc/" + n))
		if t is not None:
			d["proc"][n] = curata("\n".join(r for r in t.split("\n") if not r.lower().startswith("serial")))
	try:
		with gzip.open(cale("/proc/config.gz"), "rt", encoding="utf-8", errors="replace") as f:
			d["config"] = "\n".join(r.strip()[7:] for r in f if r.startswith("CONFIG_"))
	except (OSError, EOFError):
		lipsa.append("config")
	d["platforma"] = sorted(_dispozitive(cale("/sys/bus/platform/devices"), ()))
	d["i2c"] = _dispozitive(cale("/sys/bus/i2c/devices"), ("name",))
	d["fb"] = _dispozitive(cale("/sys/class/graphics"), ("name", "virtual_size", "bits_per_pixel", "stride"))
	d["stb"], d["stb_valori"] = _stb(cale("/proc/stb"), gata)
	d["dt"], taiat = _arbore(cale("/proc/device-tree"), gata)
	if taiat:
		lipsa.append("dt")
	if cu_jurnal:
		t = _text(cale("/var/log/dmesg"), 128 * 1024)
		if t:
			d["pornire"] = curata("\n".join(r for r in t.split("\n") if not _RAND.search(r)))
	if gata():
		lipsa.append("timp")
	d["lipsa"] = lipsa
	return incape(d)


def incape(d, maxim=COMPRIMAT_MAX):
	"""Under the size limit, giving up first what can be found in the public image."""
	import json
	for parte in ("config", "pornire", "dt", "stb_valori"):
		if len(gzip.compress(json.dumps(d).encode("utf-8"), 6)) <= maxim:
			break
		if d.pop(parte, None) is not None:
			d["lipsa"].append(parte)
	return d


def datorat(stare, model, versiune):
	"""The sign of what would be sent now, or None when this model and version has already gone."""
	semn = "%d|%s|%s" % (VERSIUNE, model, str(versiune or "").split("+")[0])
	return semn if model and stare.get("profil_tehnic") != semn else None


if __name__ == "__main__":
	import json
	import sys
	print(json.dumps(culege(cu_jurnal="--jurnal" in sys.argv), ensure_ascii=False, sort_keys=True))
